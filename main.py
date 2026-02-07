import time
import re
import pandas as pd
import pytesseract
import cv2

from playwright.sync_api import sync_playwright, TimeoutError

# ================= CONFIG =================

SHEET_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1oN4V0J3mhHMrIk3U2onybtyjXQQ41sTFo5w4oZY9-6U"
    "/export?format=csv"
)

LOGIN_URL = "https://aimapp2.aim.gov.in/atl_tranche_document2019/index.php"
ATL_DOC_URL = "https://aimapp2.aim.gov.in/atl_tranche_document2019/ATL_document.php"

APPROVED_KEYWORDS = [
    "submitted successfully",
    "reviewed with approval",
    "view and print your submitted application"
]

ERROR_KEYWORDS = ["please", "required", "mandatory"]

MAX_STEP_WAIT = 120

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# =========================================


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
    return df[["Email ID", "ATL Code"]].dropna()


# ---------- ERROR EXTRACTION ----------
def extract_error_messages(page):
    text = page.inner_text("body")
    errors = []

    for line in text.splitlines():
        clean = line.strip()
        if clean and any(k in clean.lower() for k in ERROR_KEYWORDS):
            errors.append(clean)

    return list(dict.fromkeys(errors))


# ---------- LOGOUT ----------
def logout_if_possible(page):
    try:
        if page.locator("text=Logout").count() > 0:
            page.locator("text=Logout").first.click()
            page.wait_for_timeout(5000)
    except:
        pass


# ---------- AUTO LOGIN ----------
def auto_login(page, email, atl_code):
    print(f"\n▶ Logging in: {email} | {atl_code}")
    page.goto(LOGIN_URL, wait_until="networkidle")

    page.wait_for_selector("#m__Email", timeout=120000)

    page.fill("#m__Email", email)
    page.locator(
        "input[name='uniqueCode'], input[id*='Unique'], input[id*='Code']"
    ).first.fill(str(atl_code))

    page.select_option("select", label="Tranche II Portal")

    for attempt in range(3):
        captcha_img = page.locator("#m__Captcha").locator("xpath=following::img[1]")
        captcha_img.screenshot(path="captcha.png")

        captcha_text = solve_captcha("captcha.png")
        if len(captcha_text) < 4:
            continue

        page.fill("#m__Captcha", captcha_text)
        page.locator("input[type='submit']").click(force=True)

        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except TimeoutError:
            pass

        if not page.locator("text=Invalid Captcha").is_visible():
            print("   ✅ Login success")
            return True

        page.fill("#m__Captcha", "")

    print("   ❌ Login failed")
    return False


# ---------- ATL DOCUMENT FLOW ----------
def process_atl_documents(page):
    page.goto(ATL_DOC_URL, timeout=120000)
    print("   ▶ ATL document flow started")

    last_url_before_click = None

    while True:
        step_start = time.time()
        body_text = page.inner_text("body").lower()

        # APPROVED
        if any(k in body_text for k in APPROVED_KEYWORDS):
            print("   ✅ RESULT → APPROVED")
            return

        # STUCK AFTER CLICK
        if last_url_before_click == page.url and any(k in body_text for k in ERROR_KEYWORDS):
            errors = extract_error_messages(page)
            print("   ❌ RESULT → STUCK")
            print(f"   URL → {page.url}")
            for e in errors:
                print(f"   - {e}")
            return

        submit_btn = page.locator(
            "xpath=//button[contains(text(),'Submit')] | "
            "//input[( @type='submit' or @type='button') and contains(@value,'Submit')]"
        )
        save_btn = page.locator(
            "xpath=//button[contains(text(),'Save')] | "
            "//input[( @type='submit' or @type='button') and contains(@value,'Save')]"
        )

        if submit_btn.count() == 0 and save_btn.count() == 0:
            if time.time() - step_start > MAX_STEP_WAIT:
                errors = extract_error_messages(page)
                print("   ❌ RESULT → STUCK (no buttons)")
                for e in errors:
                    print(f"   - {e}")
                return
            time.sleep(2)
            continue

        last_url_before_click = page.url

        if submit_btn.count() > 0:
            print("   Clicking SUBMIT")
            submit_btn.first.click()
        else:
            print("   Clicking SAVE")
            save_btn.first.click()

        time.sleep(3)


# ---------- MAIN ----------
def main():
    data = read_sheet()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            slow_mo=50,
            args=["--disable-blink-features=AutomationControlled"]
        )

        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.set_default_timeout(120000)

        for _, row in data.iterrows():
            success = auto_login(page, row["Email ID"], row["ATL Code"])
            if success:
                process_atl_documents(page)
                logout_if_possible(page)
            else:
                print("   Skipping to next account")

        browser.close()


if __name__ == "__main__":
    main()


