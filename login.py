import pandas as pd
import pytesseract
import cv2
import re
from playwright.sync_api import sync_playwright, TimeoutError

# ================= CONFIG =================

SHEET_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1oN4V0J3mhHMrIk3U2onybtyjXQQ41sTFo5w4oZY9-6U"
    "/export?format=csv"
)

AIM_URL = "https://aimapp2.aim.gov.in/atl_tranche_document2019/"

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# ==========================================


# ---------- CAPTCHA OCR ----------
def solve_captcha(image_path):
    img = cv2.imread(image_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    gray = cv2.resize(gray, None, fx=1.8, fy=1.8, interpolation=cv2.INTER_LINEAR)
    _, thresh = cv2.threshold(gray, 120, 255, cv2.THRESH_BINARY)

    config = r"--oem 3 --psm 7 -c tessedit_char_whitelist=abcdefghijklmnopqrstuvwxyz0123456789"
    text = pytesseract.image_to_string(thresh, config=config)

    return re.sub(r"[^a-zA-Z0-9]", "", text)


# ---------- READ GOOGLE SHEET ----------
def read_sheet():
    df = pd.read_csv(SHEET_CSV_URL)
    df = df[["Email ID", "ATL Code"]].dropna()
    return df


# ---------- LOGIN PROCESS ----------
def login_and_process(page, email, atl_code):
    print(f"\n▶ Processing: {email} | {atl_code}")

    page.goto(AIM_URL, wait_until="networkidle")

    # ensure full page load before interaction
    page.wait_for_selector("#m__Email", timeout=120000)
    page.evaluate("window.scrollBy(0, 2000)")

    # Email
    page.fill("#m__Email", email)

    # ATL Code (robust selector)
    page.locator(
        "input[name='uniqueCode'], input[id*='Unique'], input[id*='Code']"
    ).first.fill(str(atl_code))

    # Dropdown
    page.select_option("select", label="Tranche II Portal")

    for attempt in range(3):
        print(f"   Captcha attempt {attempt + 1}")

        # Correct captcha image
        captcha_img = page.locator("#m__Captcha").locator("xpath=following::img[1]")
        captcha_img.wait_for(state="visible")
        captcha_img.screenshot(path="captcha.png")

        captcha_text = solve_captcha("captcha.png")
        print("   OCR:", captcha_text)

        if len(captcha_text) < 4:
            continue

        page.fill("#m__Captcha", captcha_text)

        # Submit (correct element)
        page.locator("input[type='submit']").click(force=True)

        try:
            # wait for navigation or response
            page.wait_for_load_state("networkidle", timeout=20000)
        except TimeoutError:
            pass  # site is slow, continue safely

        # SAFE captcha failure detection
        if not page.locator("text=Invalid Captcha").is_visible():
            print("   ✅ Login success")
            return True

        print("   ❌ Captcha failed, retrying")
        page.fill("#m__Captcha", "")

    print("   ❌ Failed after retries")
    return False


# ---------- MAIN ----------
def main():
    data = read_sheet()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            slow_mo=50,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--start-maximized"
            ]
        )

        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.set_default_timeout(120000)

        for _, row in data.iterrows():
            login_and_process(
                page,
                email=row["Email ID"],
                atl_code=row["ATL Code"]
            )

        browser.close()


if __name__ == "__main__":
    main()
