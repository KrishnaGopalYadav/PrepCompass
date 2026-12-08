import os
import re
import uuid

import pytest

playwright_api = pytest.importorskip("playwright.sync_api", reason="Install Playwright to run browser acceptance tests")
sync_playwright = playwright_api.sync_playwright
expect = playwright_api.expect


BASE_URL = os.getenv("PREPCOMPASS_BASE_URL", "http://127.0.0.1:3011").rstrip("/")


@pytest.fixture
def browser_page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(15_000)
        yield page
        context.close()
        browser.close()


def test_candidate_registers_logs_study_and_sees_persisted_dashboard(browser_page):
    page = browser_page
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))

    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    page.get_by_placeholder("Your name").fill("Browser Acceptance Candidate")
    email = f"browser-{uuid.uuid4().hex[:12]}@example.test"
    page.get_by_placeholder("you@example.com").fill(email)
    page.get_by_placeholder("At least 10 characters").fill("browser-acceptance-password")
    page.get_by_role("button", name="Create my account").click()

    expect(page.get_by_role("heading", name=re.compile("Welcome back"))).to_be_visible(timeout=30_000)

    page.goto(f"{BASE_URL}/study-log", wait_until="networkidle")
    expect(page.get_by_role("heading", name="Study log")).to_be_visible()
    page.get_by_label("TOPIC").fill("Fundamental Rights")
    page.get_by_label("DURATION").select_option("60")
    page.get_by_label("NOTES (OPTIONAL)").fill("Real browser acceptance journey")
    page.get_by_role("button", name="Save study session").click()
    expect(page.get_by_text("Study session saved.")).to_be_visible()
    expect(page.get_by_text("Fundamental Rights")).to_be_visible()

    page.goto(BASE_URL, wait_until="networkidle")
    expect(page.get_by_text("Fundamental Rights")).to_be_visible()
    expect(page.get_by_text("SESSIONS RECORDED")).to_be_visible()

    page.goto(f"{BASE_URL}/planner", wait_until="networkidle")
    expect(page.locator("h1").first).to_be_visible()
    expect(page.get_by_text("Which exams are you targeting?")).to_be_visible()

    assert not page_errors, "Browser JavaScript errors: " + "; ".join(page_errors)


@pytest.mark.parametrize("path,heading", [
    ("/", "Overview"),
    ("/planner", "Exam planner"),
    ("/study-log", "Study log"),
])
def test_core_routes_render_at_mobile_width(browser_page, path, heading):
    page = browser_page
    page.set_viewport_size({"width": 390, "height": 844})
    # Route guards are expected to send an unauthenticated browser to login.
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    page.get_by_placeholder("Your name").fill("Mobile Candidate")
    page.get_by_placeholder("you@example.com").fill(f"mobile-{uuid.uuid4().hex[:10]}@example.test")
    page.get_by_placeholder("At least 10 characters").fill("mobile-acceptance-password")
    page.get_by_role("button", name="Create my account").click()
    expect(page.get_by_role("heading", name=re.compile("Welcome back"))).to_be_visible(timeout=30_000)

    page.goto(f"{BASE_URL}{path}", wait_until="networkidle")
    expect(page.locator("h1").first).to_be_visible()
    assert page.locator("body").inner_text().strip()
