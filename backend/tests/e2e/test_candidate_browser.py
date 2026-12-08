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
    expect(page.get_by_role("heading", name="Create your workspace.")).to_be_visible()
    page.locator('input[autocomplete="name"]').fill("Browser Acceptance Candidate")
    email = f"browser-{uuid.uuid4().hex[:12]}@example.com"
    page.locator('input[type="email"]').fill(email)
    page.locator('input[type="password"]').fill("browser-acceptance-password")
    with page.expect_response(lambda response: response.url.endswith("/api/auth/register") and response.request.method == "POST") as registration:
        page.get_by_role("button", name="Create my account").click()
    response = registration.value
    assert response.status == 201, f"Registration failed ({response.status}): {response.text()}"
    expect(page).to_have_url(f"{BASE_URL}/", timeout=30_000)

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


@pytest.mark.parametrize("path", [
    "/",
    "/planner",
    "/study-log",
])
def test_core_routes_render_at_mobile_width(browser_page, path):
    page = browser_page
    page.set_viewport_size({"width": 390, "height": 844})
    # Route guards are expected to send an unauthenticated browser to login.
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    expect(page.get_by_role("heading", name="Create your workspace.")).to_be_visible()
    page.locator('input[autocomplete="name"]').fill("Mobile Candidate")
    page.locator('input[type="email"]').fill(f"mobile-{uuid.uuid4().hex[:10]}@example.com")
    page.locator('input[type="password"]').fill("mobile-acceptance-password")
    with page.expect_response(lambda response: response.url.endswith("/api/auth/register") and response.request.method == "POST") as registration:
        page.get_by_role("button", name="Create my account").click()
    response = registration.value
    assert response.status == 201, f"Mobile registration failed ({response.status}): {response.text()}"
    expect(page).to_have_url(f"{BASE_URL}/", timeout=30_000)

    page.goto(f"{BASE_URL}{path}", wait_until="networkidle")
    expect(page.locator("h1").first).to_be_visible()
    assert page.locator("body").inner_text().strip()



def test_candidate_completes_timed_pyq_mock_in_browser(browser_page):
    page = browser_page
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    expect(page.get_by_role("heading", name="Create your workspace.")).to_be_visible()
    page.locator('input[autocomplete="name"]').fill("Timed Mock Candidate")
    page.locator('input[type="email"]').fill(f"mock-{uuid.uuid4().hex[:12]}@example.com")
    page.locator('input[type="password"]').fill("timed-mock-acceptance-password")
    with page.expect_response(lambda response: response.url.endswith("/api/auth/register") and response.request.method == "POST") as registration:
        page.get_by_role("button", name="Create my account").click()
    assert registration.value.status == 201, f"Mock candidate registration failed: {registration.value.text()}"
    expect(page).to_have_url(f"{BASE_URL}/", timeout=30_000)

    page.evaluate("""async () => {
      const api = "http://localhost:8011";
      async function request(path, method, payload) {
        const response = await fetch(api + path, {
          method,
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const body = await response.json().catch(() => null);
        if (!response.ok) throw new Error(method + " " + path + " failed (" + response.status + "): " + JSON.stringify(body));
        return body;
      }
      const paper = await request("/api/resources/documents", "POST", {
        source_id: "upsc-pyq-current",
        exam_id: "upsc_cse",
        cycle_year: 2024,
        stage: "preliminary",
        paper_code: "GS1",
        title: "Synthetic browser acceptance GS Paper I",
        language: "en",
        document_url: "https://www.upsc.gov.in/example-paper.pdf",
        publisher: "UPSC",
        rights_status: "link_only"
      });
      for (let number = 1; number <= 3; number += 1) {
        const question = await request("/api/resources/documents/" + paper.id + "/questions", "POST", {
          question_number: String(number),
          question_text: number === 1
            ? "Which constitutional provision protects fundamental rights?"
            : "Synthetic acceptance question " + number + "?",
          options: ["A. Option A", "B. Option B", "C. Option C", "D. Option D"],
          question_type: "mcq",
          marks: 2,
          negative_marks: 0.66,
          answer: { option: "A" },
          answer_status: "official",
          topic_ids: ["gs.polity_governance"],
          record_origin: "official_paper"
        });
        await request("/api/resources/questions/" + question.id + "/review", "PATCH", {
          decision: "approve",
          reviewer_note: "Synthetic fixture for automated browser acceptance only."
        });
      }
      return paper.id;
    }""")

    page.goto(f"{BASE_URL}/assessments", wait_until="networkidle")
    expect(page.get_by_role("heading", name="Mock assessments")).to_be_visible()
    page.get_by_label("TEST TITLE").fill("Browser timed PYQ mock")
    page.get_by_label("DURATION (MINUTES)").fill("5")
    page.get_by_label("MAXIMUM QUESTIONS").fill("3")
    page.get_by_label("MINIMUM QUESTIONS REQUIRED").fill("3")
    page.get_by_label("PAPER CODE FILTER (OPTIONAL)").fill("GS1")
    page.get_by_role("button", name="Create PYQ test").click()
    expect(page).to_have_url(re.compile(r"/assessments/\d+$"), timeout=30_000)

    page.get_by_role("button", name="Start assessment").click()
    expect(page.get_by_text("Which constitutional provision protects fundamental rights?")).to_be_visible()
    page.get_by_role("button", name="A Option A").click()
    expect(page.get_by_text("Response saved")).to_be_visible()
    page.get_by_role("button", name="Submit test").click()
    expect(page.get_by_text("Your attempt is complete")).to_be_visible(timeout=30_000)
    expect(page.get_by_text("ASSESSMENT RESULT")).to_be_visible()
    expect(page.get_by_text("UNANSWERED")).to_be_visible()
