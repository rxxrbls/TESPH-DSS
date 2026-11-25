"""Browser regression: session refresh, partial updates, native chart toolbar.
Run the local app on 8520 and provide TESPH_QA_PASSWORD in the environment.
"""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT = Path(__file__).resolve().parents[1] / ".artifacts/refinement/interactions"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    context = browser.new_context(viewport={"width":1440,"height":1000})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:8520")
    page.get_by_label("Username", exact=True).fill("admin")
    page.get_by_label("Password", exact=True).fill(os.environ["TESPH_QA_PASSWORD"])
    page.get_by_text("Remember Me", exact=True).click()
    page.get_by_role("button", name="Log in", exact=True).click()
    page.get_by_test_id("stSidebar").wait_for(timeout=180000)
    expect(page.get_by_text("Gross Revenue", exact=True)).to_be_visible(timeout=180000)
    print("PASS login", flush=True)
    page.reload()
    expect(page.get_by_text("Gross Revenue", exact=True)).to_be_visible(timeout=180000)
    expect(page.get_by_role("button", name="Stop", exact=True)).not_to_be_visible(timeout=180000)
    expect(page.locator(".st-key-topbar_notifications button:visible")).to_have_count(1, timeout=30000)
    print("PASS refresh retains sign-in", flush=True)
    page.get_by_test_id("stVegaLiteChart").last.wait_for(timeout=180000)
    page.evaluate("window.originalChart = document.querySelector('[data-testid=stVegaLiteChart]')")
    for selector in (".st-key-topbar_notifications button:visible", ".st-key-topbar_profile button:visible"):
        page.locator(selector).click()
        page.wait_for_timeout(1000)
        assert page.evaluate("window.originalChart === document.querySelector('[data-testid=stVegaLiteChart]')")
    page.locator(".st-key-topbar_profile button:visible").click()
    print("PASS menus preserve dashboard chart DOM", flush=True)
    chart = page.get_by_test_id("stVegaLiteChart").last
    chart.hover()
    page.get_by_role("button", name="Show data", exact=True).last.click()
    page.get_by_test_id("stDataFrame").last.hover()
    page.get_by_role("button", name="Show chart", exact=True).click()
    chart.hover()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download as PNG", exact=True).last.click()
    download.value.save_as(OUT / "products.png")
    page.screenshot(path=str(OUT / "chart-restored.png"))
    print("PASS Show data -> Show chart -> PNG download", flush=True)
    for name, marker, action in (("Product Priorities", ".pf-kpi", ".st-key-pf_next button"),
                                ("Restock Recommendations", ".rr-review", ".st-key-rr_next button:visible")):
        page.get_by_test_id("stSidebar").get_by_text(name, exact=True).click()
        page.locator(action).wait_for(timeout=180000)
        page.evaluate("selector => window.unchangedSummary = document.querySelector(selector)", marker)
        if page.locator(action).is_enabled():
            page.locator(action).click()
            page.wait_for_timeout(1000)
            assert page.evaluate("selector => window.unchangedSummary === document.querySelector(selector)", marker)
        assert page.get_by_test_id("stException").count() == 0
        print("PASS " + name + " pagination", flush=True)
    page.get_by_test_id("stSidebar").get_by_text("Sales Forecast", exact=True).click()
    expect(page.get_by_text("Forecast Options", exact=True)).to_be_visible(timeout=180000)
    page.evaluate("window.forecastHeading = document.querySelector('.tesph-sf-hero')")
    page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True).fill("Food")
    page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True).press("Enter")
    page.wait_for_timeout(1000)
    assert page.evaluate("window.forecastHeading === document.querySelector('.tesph-sf-hero')")
    page.locator(".st-key-sf_reset_btn button:visible").click()
    expect(page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True)).to_have_value("")
    assert page.get_by_test_id("stException").count() == 0
    print("PASS forecast filters and reset update their section", flush=True)
    # A second tab shares remembered storage, but a revoked token cannot restore login.
    other = context.new_page()
    other.goto("http://127.0.0.1:8520")
    other.get_by_test_id("stSidebar").wait_for(timeout=180000)
    print("PASS remembered session in second tab", flush=True)
    page.locator(".st-key-topbar_profile button:visible").click()
    page.locator(".st-key-logout_action button").click()
    page.locator(".st-key-confirm_logout button").click()
    expect(page.get_by_label("Username", exact=True)).to_be_visible(timeout=30000)
    page.reload()
    expect(page.get_by_label("Username", exact=True)).to_be_visible(timeout=30000)
    other.reload()
    expect(other.get_by_label("Username", exact=True)).to_be_visible(timeout=30000)
    print("PASS logout revokes refresh and second-tab access", flush=True)
    assert not errors, errors
    (OUT / "summary.json").write_text(json.dumps({"status":"passed", "page_errors":errors}), encoding="utf-8")
    browser.close()
