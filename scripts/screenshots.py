"""Screenshots of the console for the README.

    python3 -m http.server 8765 --directory console &
    python3 scripts/screenshots.py [base-url] [chrome-path]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
CHROME = sys.argv[2] if len(sys.argv) > 2 else "/usr/bin/google-chrome"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME)
    page = b.new_page(viewport={"width": 1440, "height": 1000})
    page.goto(BASE + "/#estate")
    page.wait_for_selector(".row:not(.head)")
    page.locator(".row:not(.head)").nth(5).click()
    page.wait_for_selector(".panel")
    page.wait_for_timeout(1500)
    page.screenshot(path=str(OUT / "board.png"), full_page=True)
    page.goto(BASE + "/#results")
    page.wait_for_selector("table")
    page.wait_for_timeout(900)
    page.screenshot(path=str(OUT / "results.png"), full_page=True)
    dark = b.new_page(viewport={"width": 1440, "height": 900}, color_scheme="dark")
    dark.goto(BASE + "/#estate")
    dark.wait_for_selector(".row:not(.head)")
    dark.wait_for_timeout(1500)
    dark.screenshot(path=str(OUT / "board-dark.png"))
    err = b.new_page(viewport={"width": 1100, "height": 500})
    err.route("**/data/estate.json", lambda r: r.fulfill(status=404, body="not found"))
    err.goto(BASE + "/#estate")
    err.wait_for_selector(".state.error")
    err.screenshot(path=str(OUT / "error-state.png"))
    b.close()
print("wrote", ", ".join(sorted(x.name for x in OUT.glob("*.png"))))
