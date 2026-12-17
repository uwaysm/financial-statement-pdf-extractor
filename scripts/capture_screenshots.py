"""Capture the FY25 sample. Run python scripts/capture_screenshots.py [URL]."""

import argparse
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright

IMAGES = Path(__file__).resolve().parents[1] / "docs/img"
SIZE = {"width": 1600, "height": 1000}
ROW_HEIGHT = 35  # Streamlit's default data grid row in CSS pixels.


def visible_grids(page: Page) -> Locator:
    """Ignore the tables mounted in inactive tabs."""
    return page.locator('[data-testid="stDataFrame"]:visible')


def settle(page: Page) -> None:
    """Wait for Streamlit's rerun, fonts and the active canvas to paint."""
    # A rerun arrives over the existing WebSocket after the control updates.
    page.wait_for_timeout(350)
    page.locator('[data-testid="stSpinner"]:visible, [data-stale="true"]:visible').first.wait_for(
        state="hidden"
    )
    visible_grids(page).first.locator("canvas:visible").first.wait_for()
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(250)


def open_sample(page: Page, url: str) -> None:
    """Give the full sample names room in this browser session."""
    page.add_init_script("if (location.protocol.startsWith('http')) localStorage.setItem('sidebarWidth', '360')")
    page.goto(url, wait_until="domcontentloaded")
    page.get_by_test_id("stMain").get_by_role("heading", name="Income statement").wait_for()
    settle(page)


def capture(page: Page, url: str) -> None:
    """Use a fresh session, which opens the FY25 sample by default."""
    IMAGES.mkdir(parents=True, exist_ok=True)
    open_sample(page, url)
    main = page.get_by_test_id("stMain")

    def save(name: str) -> None:
        page.mouse.move(0, 0)
        page.wait_for_timeout(350)
        path = IMAGES / f"{name}.png"
        page.screenshot(path=path, animations="disabled")
        print(path)

    main.evaluate("el => el.scrollTop = 0")
    save("dashboard")
    for tab, name in [("Mapping", "detail"), ("Validation", "validation"), ("Raw tables", "tables")]:
        main.get_by_role("tab", name=tab, exact=True).click()
        settle(page)
        if tab != "Raw tables":
            # Centre the synonym match and the balance sheet check, both on row 12.
            visible_grids(page).first.locator(".dvn-scroller").evaluate(
                "(el, y) => el.scrollTop = y", 7 * ROW_HEIGHT
            )
        else:
            main.evaluate("""el => {
                const tabs = el.querySelector('[role="tablist"]');
                el.scrollBy({top: tabs.getBoundingClientRect().top - 75, behavior: 'instant'});
            }""")
        save(name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="Running app URL")
    parser.add_argument("--url", dest="app_url", help="Alternative to the positional URL")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=SIZE, device_scale_factor=1)
            capture(page, args.app_url or args.url or "http://localhost:8501")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
