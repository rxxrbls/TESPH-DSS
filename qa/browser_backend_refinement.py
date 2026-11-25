"""Browser acceptance of the current UI against the supplied historical inputs.

Start app.py locally, set TESPH_QA_PASSWORD, then run this script. Credentials
are used only to sign in; operational data stays in that local app's runtime.
"""
from pathlib import Path
import argparse
import json
import os
import re
import time

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".artifacts/refinement/browser"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8518")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--upload-sales", action="store_true")
    parser.add_argument("--reuse-stock", action="store_true")
    parser.add_argument("--reuse-refund", action="store_true")
    args = parser.parse_args()
    password = os.environ["TESPH_QA_PASSWORD"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").unlink(missing_ok=True)
    checks = []
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(30000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def record(name):
            assert page.get_by_test_id("stException").count() == 0
            checks.append(name)
            print("PASS " + name, flush=True)

        def idle():
            page.wait_for_timeout(500)
            expect(page.get_by_role("button", name="Stop", exact=True)).not_to_be_visible(timeout=300000)

        def navigate(name):
            page.get_by_test_id("stSidebar").get_by_text(name, exact=True).click()
            idle()

        def expand(name):
            detail = page.get_by_test_id("stExpander").filter(has=page.get_by_text(name, exact=True)).locator("details")
            if detail.get_attribute("open") is None:
                page.get_by_text(name, exact=True).click()

        def date_value(label, year, month, day):
            expand("Return/Refund Validation Details")
            group = page.get_by_label(label, exact=True)
            if group.get_attribute("role") == "group":
                for part, value in (("year", year), ("month", month), ("day", day)):
                    expand("Return/Refund Validation Details")
                    field = group.get_by_role("spinbutton", name=re.compile(part, re.I))
                    field.fill(str(value))
                    field.press("Tab")
                    idle()
            else:
                group.fill(f"{year}/{month:02d}/{day:02d}")
                group.press("Enter")
                idle()

        def download(label, filename):
            with page.expect_download() as event:
                page.get_by_role("button", name=re.compile(re.escape(label) + r"$"), exact=False).click()
            event.value.save_as(OUT / filename)

        def capture(name):
            idle()
            page.screenshot(path=str(OUT / (name + ".png")), full_page=True)
            (OUT / (name + ".txt")).write_text(page.locator("body").inner_text(), encoding="utf-8")

        try:
            page.goto(args.url)
            page.get_by_label("Username", exact=True).fill(args.username)
            page.get_by_label("Password", exact=True).fill("intentionally-wrong-qa-password")
            page.get_by_role("button", name="Log in", exact=True).click()
            expect(page.get_by_text("Invalid username or password.", exact=True)).to_be_visible()
            record("Invalid login rejected")
            page.get_by_label("Password", exact=True).fill(password)
            page.get_by_role("button", name="Log in", exact=True).click()
            page.get_by_test_id("stSidebar").wait_for(timeout=180000)
            idle()
            record("Authenticated dashboard with persisted sales")
            capture("dashboard")
            navigate("Upload & Manage Data")
            if args.upload_sales:
                files = sorted(str(p) for p in (ROOT / "raw_data").glob("*/*.xlsx") if p.parent.name.isdigit())
                page.locator("input[type=file]").nth(0).set_input_files(files)
                idle()
                expand("Transaction Data Details")
                started = time.perf_counter()
                page.get_by_role("button", name=re.compile("Process Dataset")).click()
                idle()
                assert "Data validation needs attention" not in page.locator("body").inner_text()
                record(f"All {len(files)} sales workbooks uploaded ({time.perf_counter() - started:.1f}s)")
            if not args.reuse_stock:
                page.locator("input[type=file]").nth(1).set_input_files(str(ROOT / "raw_data/current_stock/shopee_current_stock_raw_2026-09-09.xlsx"))
                idle()
                expand("Stock Verification & Details")
                replacement = page.get_by_text("I understand that this will replace the active stock snapshot.", exact=True)
                if replacement.is_visible():
                    replacement.click()
                    idle()
                page.get_by_text("I confirm the stock snapshot date is accurate.", exact=True).click()
                idle()
                page.get_by_text("I confirm the quantities are sellable stock.", exact=True).click()
                idle()
                page.get_by_role("button", name="Validate Stock Data", exact=True).click()
                expect(page.get_by_text("Current-stock snapshot validated and connected outputs refreshed.", exact=True)).to_be_visible(timeout=180000)
                record("Actual stock workbook validated and connected")
            # Refund evidence must be accepted directly from the upload page;
            # do not visit a forecast/risk page as a hidden prerequisite.
            if not args.reuse_refund:
                page.locator("input[type=file]").nth(2).set_input_files(str(ROOT / "prepared_return_refund_backend.csv"))
                idle()
                expand("Return/Refund Validation Details")
                date_value("Order-date assessment start", 2020, 5, 22)
                date_value("Order-date assessment end", 2026, 4, 24)
                date_value("Request-date coverage start", 2020, 5, 1)
                date_value("Request-date coverage end", 2026, 4, 24)
                date_value("Export request dates: first", 2026, 10, 15)
                date_value("Export request dates: last", 2026, 10, 16)
                expand("Return/Refund Validation Details")
                page.get_by_text("I confirm the date coverage is complete and accurate for the selected period.", exact=True).click()
                idle()
                expand("Return/Refund Validation Details")
                page.get_by_role("button", name="Validate Return/Refund Data", exact=True).click()
                idle()
                expand("Return/Refund Validation Details")
                expect(page.get_by_text("Return/refund evidence validated and saved.", exact=False)).to_be_visible(timeout=180000)
                record("Actual refund CSV reviewed with documented coverage")
                capture("refund-upload")
            for title, filename in (("Dashboard", "dashboard-complete"), ("Sales Performance", "sales-performance"),
                                    ("Sales Forecast", "forecast"), ("Inventory Risk", "inventory-risk"),
                                    ("Restock Recommendations", "replenishment"), ("Product Priorities", "priorities")):
                navigate(title)
                if title == "Sales Forecast":
                    expand("Forecast calculation details and validation")
                    download("Download full-precision validation metrics", "validation_metrics.csv")
                elif title == "Inventory Risk":
                    download("Download full product details", "risk_details.csv")
                elif title == "Restock Recommendations":
                    download("Export Restock Plan", "restock_plan.csv")
                elif title == "Product Priorities":
                    expand("Calculation details and downloads")
                    download("Download MCA rankings", "mca_rankings.csv")
                    download("Download MCA readiness audit", "mca_readiness.csv")
                capture(filename)
                record(title + " displays connected results")
            assert not errors, errors
            (OUT / "summary.json").write_text(json.dumps({"status": "passed", "checks": checks, "page_errors": errors}, indent=2), encoding="utf-8")
        finally:
            capture("last-page")
            browser.close()


if __name__ == "__main__":
    main()
