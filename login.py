from playwright.sync_api import sync_playwright
import pytesseract
import cv2
import re
import time


def solve_captcha(image_path):
    img = cv2.imread(image_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    thresh = cv2.threshold(gray, 0, 255,
                           cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]

    thresh = cv2.bitwise_not(thresh)
    thresh = cv2.medianBlur(thresh, 3)

    config = r'-c tessedit_char_whitelist=abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 --psm 8'
    text = pytesseract.image_to_string(thresh, config=config)

    text = re.sub(r'[^a-zA-Z0-9]', '', text)
    return text.strip()


def login(email, atl_code):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=200)
        context = browser.new_context()
        page = context.new_page()

        # Increase timeout to 3 minutes
        page.set_default_timeout(180000)

        print("Opening website...")
        page.goto(
            "https://aimapp2.aim.gov.in/atl_tranche_document2019/",
            wait_until="domcontentloaded",
            timeout=180000
        )

        # Wait until login fields appear
        page.wait_for_selector("input[name='email']", timeout=180000)

        # Scroll down slowly
        page.mouse.wheel(0, 2000)
        time.sleep(2)

        print("Filling details...")
        page.fill("input[name='email']", email)
        page.fill("input[name='uniqueCode']", atl_code)

        page.select_option("select[name='application']",
                           label="Tranche II Portal")

        # Wait for captcha image to fully load
        captcha = page.locator("xpath=//img[contains(@src,'captcha')]")
        captcha.wait_for(state="visible", timeout=180000)

        # Retry logic
        for attempt in range(3):
            print(f"Captcha attempt {attempt + 1}")

            captcha.screenshot(path="captcha.png")
            captcha_text = solve_captcha("captcha.png")

            print("OCR:", captcha_text)

            if len(captcha_text) < 4:
                print("Low OCR result, retrying...")
                continue

            page.fill("input[name='captcha']", captcha_text)

            page.click("button[type='submit']")

            # Wait for either error or success
            page.wait_for_load_state("networkidle", timeout=180000)
            time.sleep(5)

            if "Invalid Captcha" not in page.content():
                print("Login successful")
                return True
            else:
                print("Captcha failed, retrying...")
                page.reload(wait_until="domcontentloaded")
                page.wait_for_selector("input[name='email']", timeout=180000)

                # Re-fill data after reload
                page.fill("input[name='email']", email)
                page.fill("input[name='uniqueCode']", atl_code)
                page.select_option("select[name='application']",
                                   label="Tranche II Portal")

                captcha = page.locator("xpath=//img[contains(@src,'captcha')]")
                captcha.wait_for(state="visible", timeout=180000)

        print("Login failed after 3 attempts")
        return False


email_input = input("Enter Email: ")
atl_input = input("Enter ATL Code: ")

login(email_input, atl_input)
