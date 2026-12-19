"""Browser end-to-end test of the full DealPilot workflow, through the real UI.

Optional: needs Playwright and both servers running on a FRESH database.
    pip install pytest playwright && python -m playwright install chromium
    (terminal 1) cd backend && set DEALPILOT_DB=e2e.db && uvicorn main:app
    (terminal 2) cd frontend && npm run dev
    (terminal 3) python -m pytest e2e -q
Skips itself if Playwright isn't installed or the app isn't reachable.
"""
import os
import urllib.request

import pytest

pw = pytest.importorskip("playwright.sync_api")
APP = os.environ.get("DEALPILOT_APP_URL", "http://localhost:5173")


def _up() -> bool:
    try:
        with urllib.request.urlopen(f"{APP}/api/health", timeout=3) as r:  # local app only
            return r.status == 200
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason=f"DealPilot not running at {APP}")


@pytest.fixture
def page():
    with pw.sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH")
        browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1680, "height": 1000})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield pg
        browser.close()


def test_full_workflow_in_browser(page):
    page.goto(APP)
    page.wait_for_selector("aside >> text=API connected")

    # 1. load a synthetic email (compose form, fictional example)
    page.click("header button:has-text('New email')")
    page.click("button:has-text('Strong offer')")
    page.click("button:has-text('Analyze email')")

    # 2-7. analysis shown in the dashboard
    page.wait_for_selector("text=Email analyzed")
    page.wait_for_selector("text=AI response draft")
    detail = page.locator("section[aria-label='Email detail']")
    assert "Legitimate opportunity" in detail.inner_text()
    assert "$5,200" in detail.inner_text()
    page.click("[role=tab]:has-text('Deal')")
    assert "Aurora Bottles" in detail.inner_text()
    for tab, heading in [("AI reasoning", "Evidence quoted from the email"),
                         ("Fraud risk", "Fraud-risk assessment"), ("Checks", "Quality checks")]:
        page.click(f"[role=tab]:has-text('{tab}')")
        assert heading.lower() in detail.inner_text().lower()

    # 8. human review: regenerate as a friendly counteroffer, then edit
    page.select_option("select >> nth=-2", "counteroffer")
    page.select_option("select >> nth=-1", "friendly")
    page.click("button:has-text('Regenerate')")
    page.wait_for_selector("text=Draft v2 created")
    body = page.input_value("textarea")
    assert "[your rate]" in body
    page.fill("textarea", body.replace("[your rate]", "$6,500").replace("[Your name]", "Sam"))

    # 9. save the decision
    page.click("button:has-text('Approve draft')")
    page.wait_for_selector("text=Nothing was sent")
    page.wait_for_selector("button:has-text('Reopen (approved)')")
    page.click("[role=tab]:has-text('Checks')")
    page.wait_for_selector("text=pending review → approved")  # audit trail recorded

    # overview reflects the saved decision (numbers come from /api/metrics)
    page.click("aside button:has-text('Overview')")
    page.wait_for_selector("text=Top opportunities")
    kpis = page.locator("main .grid >> nth=0").inner_text()
    assert "1 approved" in kpis
    assert page.errors == []
