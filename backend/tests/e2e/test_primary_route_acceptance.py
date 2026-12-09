"""Authenticated route smoke coverage for every primary candidate-facing screen.

This intentionally accepts honest empty states (for accounts without content) but
rejects blank pages, auth loops, unhandled JS exceptions and failed server responses.
"""
import os
import re
import uuid

import pytest

playwright_api = pytest.importorskip("playwright.sync_api", reason="Install Playwright to run browser acceptance tests")
sync_playwright = playwright_api.sync_playwright
expect = playwright_api.expect

BASE_URL = os.getenv("PREPCOMPASS_BASE_URL", "http://localhost:3011").rstrip("/")
PRIMARY_ROUTES = [
    "/", "/planner", "/planner/daily", "/planner/roadmap",
    "/study-log", "/syllabus", "/pyq-library", "/pyq-coverage",
    "/pyq-review", "/resources", "/study-materials", "/current-affairs",
    "/assessments", "/learning", "/intelligence", "/exam-intelligence",
    "/study-assistant", "/diagnostics", "/notifications", "/settings",
]


def _register_candidate(page):
    page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Create your workspace.")).to_be_visible()
    page.locator('input[autocomplete="name"]').fill("Route Acceptance Candidate")
    page.locator('input[type="email"]').fill(f"routes-{uuid.uuid4().hex[:12]}@example.com")
    page.locator('input[type="password"]').fill("route-acceptance-password")
    with page.expect_response(
        lambda response: response.url.endswith("/api/auth/register")
        and response.request.method == "POST"
    ) as registration:
        page.get_by_role("button", name="Create my account").click()
    assert registration.value.status == 201, registration.value.text()
    expect(page).to_have_url(f"{BASE_URL}/", timeout=30_000)


@pytest.mark.parametrize("viewport", [
    {"width": 1440, "height": 1000},
    {"width": 390, "height": 844},
])
def test_all_primary_candidate_routes_render_without_server_or_runtime_errors(viewport):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.set_default_timeout(15_000)
        page_errors = []
        server_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "response",
            lambda response: server_errors.append(f"{response.status} {response.url}")
            if response.status >= 500 else None,
        )
        try:
            _register_candidate(page)
            for route in PRIMARY_ROUTES:
                response = page.goto(f"{BASE_URL}{route}", wait_until="domcontentloaded")
                assert response is not None and response.status < 400, (
                    f"{route} returned {response.status if response else 'no response'}"
                )
                expect(page).not_to_have_url(re.compile(r"/login(?:\\?|$)"))
                expect(page.locator("body")).not_to_be_empty()
                body_text = page.locator("body").inner_text().strip()
                assert len(body_text) >= 20, f"{route} rendered an effectively blank screen"
                # Next.js client routes may finish hydration after DOMContentLoaded.
                # Wait for the semantic heading instead of sampling the DOM too early.
                expect(page.locator("h1").first).to_be_visible(timeout=15_000)
            assert not page_errors, "Unhandled browser errors: " + "; ".join(page_errors)
            assert not server_errors, "Server errors while loading routes: " + "; ".join(server_errors)
        finally:
            context.close()
            browser.close()
