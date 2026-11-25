"""Capture local browser evidence with a private inventory of rendered controls."""
from __future__ import annotations

import argparse
import csv
from html import escape
import json
from pathlib import Path
import re
from time import monotonic

from playwright.sync_api import sync_playwright, expect

PAGES = (
    "Dashboard", "Upload & Manage Data", "Sales Performance", "Sales Forecast", "Inventory Risk",
    "Restock Recommendations", "Product Priorities", "Settings", "Help & Guide",
)
ROUTE_MARKERS = {
    "Dashboard": ".db-hero", "Upload & Manage Data": ".du-hero",
    "Sales Performance": ".sp-hero", "Sales Forecast": ".tesph-sf-hero-title",
    "Inventory Risk": ".ir-hero", "Restock Recommendations": ".rr-hero",
    "Product Priorities": ".pf-hero, .priority-card-title",
    "Settings": ".settings-header", "Help & Guide": ".guide-content",
}
SELECTORS = (
    ("Button", "button"), ("Field", "input:not([type=hidden]), textarea"),
    ("Selector", '[role=combobox], select'), ("Tab", '[role=tab]'), ("Disclosure", "summary"),
    ("Link", 'a[href]'),
)


def run_browser(home, mode, port, pages=PAGES, *, merge=False, regenerate=False, photos_only=False):
    auth = json.loads((home / "local-login.json").read_text(encoding="utf-8-sig"))
    out = home / "screenshots"
    out.mkdir(exist_ok=True)
    checks, controls, images, errors = [], [], [], []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(45000)
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.on("console", lambda entry: errors.append("Browser console error") if entry.type == "error" else None)
        page.add_init_script("window.showSaveFilePicker = async () => { throw new Error('Use browser download'); };")
        main = page.get_by_test_id("stMain")
        nav = page.get_by_test_id("stSidebar")
        section = "Login"

        def idle():
            page.wait_for_timeout(350)
            expect(page.get_by_role("button", name="Stop", exact=True)).not_to_be_visible(timeout=360000)
            assert page.get_by_test_id("stException").count() == 0, "Streamlit application exception"

        def evidence(label, *, full=True):
            size = page.viewport_size
            width, height = size["width"], size["height"]
            name = re.sub(r"[^a-z0-9]+", "-", f"{mode}-{section}-{label}-{width}".lower()).strip("-") + ".png"
            if full and main.count():
                document_height = main.evaluate("(element) => Math.ceil(element.scrollHeight)")
                page.set_viewport_size({"width": width, "height": min(max(height, document_height + 100), 9000)})
                main.evaluate("(element) => { element.scrollTop = 0; }")
            # Upload tables can expose order and buyer rows. Keep those off captures.
            masks = [page.locator('input[type="password"]:visible, [data-testid="stDataFrame"]:visible'),
                     page.get_by_text(re.compile(r"^(?:SKU\s*:|INTERNAL::)", re.I)).filter(visible=True)]
            if section in {"Upload & Manage Data", "Settings"}:
                if section == "Settings":
                    masks.append(page.get_by_role("dialog"))
            page.screenshot(path=out / name, full_page=True, animations="disabled", mask=masks, mask_color="#E2E8F0")
            if page.viewport_size != size:
                page.set_viewport_size(size)
            images.append({"page": section, "label": label, "name": name})
            return name

        def inventory():
            for kind, selector in SELECTORS:
                records = main.locator(selector).evaluate_all(r"""(elements) => elements
                  .filter(e => e.getClientRects().length)
                  .map(e => ({
                    label: e.getAttribute('aria-label') || e.labels?.[0]?.innerText ||
                           e.innerText || e.placeholder || e.title || e.type || '',
                    disabled: e.disabled || e.getAttribute('aria-disabled') === 'true',
                    key: e.closest('[class*="st-key-"]')?.className.match(/st-key-[\w-]+/)?.[0] || ''
                  }))""")
                for element in records:
                    label = " ".join(element["label"].split())
                    if label:
                        controls.append({"page": section, "type": kind, "name": label[:125],
                                         "key": element["key"], "disabled": bool(element["disabled"])})

        def check(name, expected, run, *, capture=False):
            started = monotonic()
            try:
                observed = run() or "Interaction and expected state verified"
                idle()
                image = evidence(name, full=capture != "viewport") if capture else ""
                result = "PASS"
            except Exception as exc:
                # Keep detailed browser locator output in the local artifact only.
                observed = str(exc)
                result = "FAIL"
                try:
                    image = evidence(name + "-failed", full=False)
                except Exception:
                    image = ""
            checks.append({"page": section, "control": name, "expected": expected, "observed": observed,
                           "result": result, "seconds": round(monotonic() - started, 2), "screenshot": image})
            print(f"{mode}: {section}: {result} {name}", flush=True)

        def button(name):
            return main.get_by_role("button", name=name).first

        def open_detail(pattern):
            detail = main.locator("details").filter(has=page.locator("summary").filter(has_text=pattern)).first
            if detail.get_attribute("open") is None:
                detail.locator("summary").click()
            expect(detail).to_have_attribute("open", "")
            return detail

        def action(name):
            button(name).click()

        def download(name, validate=None):
            with page.expect_download() as transfer:
                button(name).click()
            item = transfer.value
            assert item.failure() is None
            with open(item.path(), encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                columns = reader.fieldnames
                rows = list(reader) if validate else []
            assert columns
            if validate:
                return validate(rows)
            return f"CSV download succeeded ({len(columns)} columns)"

        def totals(lines, units):
            for label, count in (("Qualifying sales lines in selection", lines), ("Qualifying sold units in selection", units)):
                metric = main.get_by_test_id("stMetric").filter(has_text=label)
                expect(metric.get_by_test_id("stMetricValue")).to_have_text(f"{count:,}")
            return f"{lines:,} qualifying lines and {units:,} qualifying units displayed"

        def visible_text(text):
            expect(main.get_by_text(text, exact=False).first).to_be_visible(timeout=60000)

        def explore_selector(key):
            field = main.locator(f".st-key-{key}").get_by_role("combobox").first
            field.press("ArrowDown")
            options = page.get_by_role("option")
            expect(options.first).to_be_visible()
            count = options.count()
            if count > 1:
                choices = options.all()
                choice = next((item for item in choices if item.get_attribute("aria-selected") != "true"), choices[-1])
                label = choice.inner_text()
                choice.click()
                return f"Selected an available option ({count} visible options): {label}"
            page.keyboard.press("Escape")
            return "Opened available options; this selector has one choice"

        def click_disclosures():
            for element in main.locator("details").all():
                summary = element.locator("summary").first
                if not summary.is_visible():
                    continue
                label = " ".join(summary.inner_text().split()).removeprefix("keyboard_arrow_right ")
                if element.get_attribute("open") is not None:
                    continue
                def expand(e=element, s=summary):
                    s.click()
                    expect(e).to_have_attribute("open", "")
                    inventory()
                    s.click()
                    expect(e).not_to_have_attribute("open", "")
                    return "Opened, inventoried its controls, then collapsed"
                check(label, "Disclosure opens and collapses", expand)

        page.goto(f"http://127.0.0.1:{port}", timeout=90000)
        evidence("initial")
        inventory()
        page.get_by_label("Username", exact=True).fill(auth["username"])
        page.get_by_label("Password", exact=True).fill("invalid-review-password")
        def invalid_login():
            action("Log in")
            visible_text("Invalid username or password")
            assert not nav.is_visible()
        check("Log in with wrong password", "Reject the credentials without opening protected routes", invalid_login)
        page.get_by_label("Password", exact=True).fill(auth["password"])
        def correct_login():
            action("Log in")
            expect(nav.get_by_text("Dashboard", exact=True)).to_be_visible(timeout=120000)
            pending = "SYNTHETIC DATA" if mode == "synthetic" else "REAL CLIENT DATA"
            expect(main.get_by_text(re.compile("^" + pending)).first).to_be_visible(timeout=360000)
        check("Log in", "Open protected local routes with the disposable account", correct_login)

        for section in pages:
            def navigate():
                nav.get_by_text(section, exact=True).click()
                idle()
                expect(main.locator(ROUTE_MARKERS[section]).first).to_be_visible(timeout=420000)
                return "Authenticated route rendered without a Streamlit application exception"
            check("Navigation", f"Open {section} from the sidebar", navigate, capture=True)
            inventory()
            if photos_only:
                continue
            if section == "Dashboard":
                expected_totals = (196231, 637844) if mode == "synthetic" else (196013, 637356)
                check("Dashboard totals", "Match the prepared SQLite or governed baseline totals",
                      lambda: totals(*expected_totals), capture=True)
                if mode == "synthetic":
                    def gap():
                        main.get_by_role("button", name=re.compile("^Show simulated gap")).click()
                        idle()
                        return totals(218, 488)
                    check("Show simulated gap", "Show Apr 25–Sep 9 and 218 lines / 488 units", gap, capture=True)
                def reset():
                    action("Reset")
                    idle()
                    return totals(*expected_totals)
                check("Reset", "Restore the full date range and unfiltered totals", reset)
                check("Apply", "Apply the currently selected range without changing its totals",
                      lambda: (action("Apply"), idle(), totals(*expected_totals))[-1])
            elif section == "Upload & Manage Data":
                check("Processed Actual Sales", "Open the processed-sales view", lambda: open_detail("Processed Actual Sales") and "Expanded")
                inventory()
                # Never save buyer-bearing exports into screenshot evidence.
                download_name = "Download processed sales CSV"
                for candidate in main.get_by_role("button", name=re.compile("Download.*actual sales|Download.*processed sales", re.I)).all():
                    if candidate.is_visible():
                        download_name = candidate.inner_text()
                        check(download_name, "Download the current processed-sales CSV", lambda: download(download_name))
                        break
            elif section == "Sales Performance":
                for key in ("analytics_sales_status_draft", "analytics_category_draft"):
                    check(key, "Select a valid draft filter", lambda k=key: explore_selector(k))
                for key in ("analytics_apply_filters", "analytics_reset_filters"):
                    check(key, "Apply/reset the sales display scope",
                          lambda k=key: main.locator(f".st-key-{k}").locator("button").first.click(),
                          capture=key.endswith("reset_filters"))
            elif section == "Sales Forecast":
                def forecast_totals():
                    count = 482 if mode == "synthetic" else 480
                    visible_text(f"Inventory-linked coverage: {count} forecasted products")
                    date = "Sep 10, 2026 to Sep 16, 2026" if mode == "synthetic" else "Apr 25, 2026 to May 01, 2026"
                    visible_text(date)
                    return f"{count} products and the expected seven forecast dates visible"
                check("Forecast output count and dates", "Show the matching audited horizon and population", forecast_totals, capture=True)
                def forecast_audit():
                    open_detail("Forecast coverage and excluded products")
                    def validate(rows):
                        assert len(rows) >= (482 if mode == "synthetic" else 480)
                        return f"Downloaded {len(rows):,} eligibility rows"
                    return download("Download forecast eligibility", validate)
                check("Forecast eligibility download", "Read forecast eligibility CSV", forecast_audit)
                check("Eligibility Status", "Select one of the available eligibility filters",
                      lambda: explore_selector("forecast_eligibility_filter"))
                if mode == "synthetic":
                    check("Synthetic holdout", "Display simulated Sep 3–9 outcome and forecast with source label",
                          lambda: (open_detail("Synthetic holdout").get_by_test_id("stVegaLiteChart").first.scroll_into_view_if_needed(), visible_text("Models were fit through September 2")) and "Labeled holdout opened", capture="viewport")
                    inventory()
                    check("Synthetic comparison model", "Switch holdout prediction model",
                          lambda: explore_selector("local_synthetic_model"))
                else:
                    def history():
                        detail = open_detail("Historical forecast evaluation")
                        detail.get_by_text("Show historical results", exact=True).click()
                        main.get_by_role("button", name="Show positive-demand example").click()
                        visible_text("Seven-day model comparison")
                        detail.get_by_test_id("stVegaLiteChart").first.scroll_into_view_if_needed()
                    check("Historical positive example", "Show actual versus predicted and seven-day comparison", history, capture="viewport")
                    inventory()
                    check("Comparison model", "Switch historical comparison model", lambda: explore_selector("hist_eval_model"))
                    check("Show zero-actual example", "Load the reproducible zero-actual example", lambda: action("Show zero-actual example"))
                    check("Reset Historical Filters", "Restore the historical filter defaults", lambda: action("Reset Historical Filters"))
            elif section == "Inventory Risk":
                def risk_rows(rows):
                    actual = sum(float(row["Forecast Demand"].replace(",", "")) for row in rows)
                    assert len(rows) == (482 if mode == "synthetic" else 480)
                    assert (actual > 0) == (mode == "synthetic")
                    return f"{len(rows)} risk records and expected positive/zero demand scope"
                if button("Download full product details").count():
                    check("Download full product details", "Reconcile the unfiltered risk export population",
                          lambda: download("Download full product details", risk_rows))
                for key in ("ir_category_draft", "ir_risk_draft"):
                    if main.locator(f".st-key-{key}").count():
                        check(key, "Select a category or risk filter", lambda k=key: explore_selector(k))
                for label, key in (("Apply Filters", "ir_apply"), ("Reset", "ir_reset")):
                    control = main.locator(f".st-key-{key} button:visible").first
                    if control.count():
                        check(label, "Update or restore the displayed risk records", control.click)
            elif section == "Restock Recommendations":
                def check_restock_download(rows):
                    amounts = [row["Recommended Replenishment Quantity"] for row in rows]
                    assert amounts and all(float(amount.replace(",", "")) == 0 for amount in amounts)
                    return f"{len(rows)} exported rows with zero recommended units"
                if button("Export Restock Plan").count():
                    check("Export Restock Plan", "Read the zero-restock CSV",
                          lambda: download("Export Restock Plan", check_restock_download))
                if button("View Details").count():
                    dialog = page.get_by_role("dialog")
                    def details():
                        action("View Details")
                        expect(dialog).to_be_visible()
                    check("View Details", "Open the product decision explanation", details, capture="viewport")
                    if dialog.is_visible():
                        def close_details():
                            dialog.locator(".st-key-rr_detail_close button:visible").first.click()
                            expect(dialog).not_to_be_visible()
                        check("Close decision details", "Close the modal and return to the table", close_details)
                for key in ("rr_next", "rr_prev", "rr_reset_filters"):
                    control = main.locator(f".st-key-{key} button:visible").first
                    if control.count() and control.is_enabled():
                        check(key, "Navigate a recommendation page or restore filter defaults", control.click)
            elif section == "Product Priorities":
                def mca():
                    open_detail("Calculation details and downloads")
                    label = "Download MCA readiness audit" if mode == "synthetic" else "Download MCA rankings"
                    def validate(rows):
                        assert rows
                        if mode == "synthetic":
                            assert all(row.get("MCA Eligible", "").lower() == "false" for row in rows)
                        else:
                            ranks = [int(float(row["Priority Rank"])) for row in rows]
                            assert len(ranks) == len(set(ranks)) == 462
                        return f"{len(rows)} exported MCA records validated"
                    return download(label, validate)
                if main.get_by_text("Calculation details and downloads", exact=True).count():
                    check("MCA audit/download", "Read verified historical ranks or the synthetic readiness audit", mca)
            elif section == "Settings":
                for label in ("Edit Profile", "Change Password", "Set Up Two-Step Verification"):
                    if button(label).count() and button(label).is_visible():
                        def dialog(name=label):
                            action(name)
                            expect(page.get_by_role("dialog")).to_be_visible()
                            inventory()
                            page.get_by_role("dialog").get_by_role("button", name="Cancel", exact=True).click()
                            expect(page.get_by_role("dialog")).not_to_be_visible()
                        check(label, "Open and cancel the disposable-account dialog", dialog)
                for label in ("Inventory & Data", "System & Data Overview", "General"):
                    check(label, "Activate settings tab", lambda v=label: main.get_by_role("tab", name=v, exact=True).click(), capture=True)
            click_disclosures()

        section = "Dashboard"
        if not photos_only:
            nav.get_by_text("Dashboard", exact=True).click()
            idle()
            expect(main.locator(ROUTE_MARKERS[section])).to_be_visible(timeout=150000)
            for width, height in ((1366, 768), (390, 844)):
                page.set_viewport_size({"width": width, "height": height})
                evidence(f"viewport-{width}", full=False)
        page.set_viewport_size({"width": 1440, "height": 900})
        if regenerate and mode == "synthetic":
            section = "Sales Forecast"

            def refresh():
                nav.get_by_text(section, exact=True).click()
                expect(button("Generate Forecast")).to_be_visible(timeout=420000)
                action("Generate Forecast")
                expect(main.get_by_text(re.compile("Forecast regenerated"))).to_be_visible(timeout=600000)
                visible_text("Inventory-linked coverage: 482 forecasted products")
                return "Regenerated the same dated scenario product population"

            check("Generate Forecast", "Recalculate the isolated scenario", refresh, capture=True)
        section = "Login"
        def logout():
            profile = page.locator(".st-key-topbar_profile button:visible").first
            sign_out = page.locator(".st-key-logout_action button:visible").first
            profile.click()
            sign_out.click()
            dialog = page.get_by_role("dialog")
            expect(dialog).to_be_visible()
            dialog.get_by_role("button", name="Cancel", exact=True).click()
            expect(dialog).not_to_be_visible()
            idle()
            expect(sign_out).not_to_be_visible()
            profile.click()
            expect(sign_out).to_be_visible()
            sign_out.click()
            expect(dialog).to_be_visible()
            dialog.locator(".st-key-confirm_logout button:visible").first.click()
            expect(page.get_by_label("Username", exact=True)).to_be_visible()
            assert not nav.is_visible()
        if not photos_only:
            check("Profile menu, logout and cancellation", "Cancel once, then confirm and return to the sign-in screen", logout, capture=True)
        browser.close()

    result = {"mode": mode, "checks": checks, "controls": controls, "images": images, "browser_errors": errors}
    destination = home / f"{mode}-browser.json"
    if merge and destination.exists():
        earlier = json.loads(destination.read_text(encoding="utf-8"))
        touched = set(pages) | {"Login"}
        for key in ("checks", "controls", "images"):
            if photos_only:
                identity = "control" if key == "checks" else "name"
                new = {(row["page"], row[identity]) for row in result[key]}
                kept = [row for row in earlier[key] if (row["page"], row[identity]) not in new]
            else:
                kept = [row for row in earlier[key] if row["page"] not in touched]
            result[key] = kept + result[key]
        result["browser_errors"] = earlier["browser_errors"] + errors
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


def index(home):
    files = sorted(home.glob("*-browser.json"))
    results = [json.loads(file.read_text(encoding="utf-8")) for file in files]
    sections = []
    comparisons = [
        ("real-dashboard-navigation-1440.png", "Real client archive"),
        ("synthetic-dashboard-navigation-1440.png", "Combined local demonstration"),
        ("synthetic-dashboard-show-simulated-gap-1440.png", "April–September simulated gap"),
    ]
    preview = "".join(
        f'<figure><a href="screenshots/{name}"><img src="screenshots/{name}"></a><figcaption>{label}</figcaption></figure>'
        for name, label in comparisons if (home / "screenshots" / name).exists()
    )
    for result in results:
        checks = result["checks"]
        screenshots = {row["screenshot"]: row["result"] for row in checks if row["screenshot"]}
        cards = []
        for item in result["images"]:
            href = "screenshots/" + item["name"]
            status = screenshots.get(item["name"], "CAPTURE")
            cards.append(f'<figure><a href="{escape(href)}"><img loading="lazy" src="{escape(href)}"></a>'
                         f'<figcaption>{escape(item["page"])} · {escape(item["label"])} · {status}</figcaption></figure>')
        rows = "".join(f"<tr><td>{escape(row['page'])}</td><td>{escape(row['control'])}</td>"
                       f"<td>{escape(row['expected'])}</td><td>{escape(row['result'])}</td>"
                       f"<td>{escape(str(row['observed']))}</td><td>{row['seconds']}</td></tr>" for row in checks)
        inventory_rows = {}
        for row in result["controls"]:
            key = (row["page"], row["type"], row["name"], row["key"])
            inventory_rows[key] = row
        control_entries = "".join(
            f"<li>{escape(row['page'])} · {escape(row['type'])} · {escape(row['name'])} "
            f"{'(disabled)' if row['disabled'] else ''}</li>" for row in inventory_rows.values()
        )
        mode = escape(result["mode"])
        sections.append(f"<h2>{mode.title()} dataset</h2><div class='gallery'>{''.join(cards)}</div>"
                        f"<h3>Checked interactions</h3><table><tr><th>Page</th><th>Control</th><th>Expected</th>"
                        f"<th>Status</th><th>Observed</th><th>Seconds</th></tr>{rows}</table>"
                        f"<details><summary>Rendered control inventory ({len(inventory_rows)})</summary>"
                        f"<ul>{control_entries}</ul></details>")

    supplemental = []
    for name in ("supplemental-controls.json", "help-and-shell-controls.json", "visual-and-logout-controls.json"):
        source = home / name
        if source.is_file():
            for row in json.loads(source.read_text(encoding="utf-8")):
                supplemental.append((row[0], row[1], row[2] if len(row) > 2 else ""))
    for name, label in (("forecast-regeneration-review.json", "Generate Forecast"),
                        ("logout-confirmation.json", "Confirm logout"),
                        ("rank-filter-review.json", "Verify ranks after category filtering")):
        source = home / name
        if source.is_file():
            row = json.loads(source.read_text(encoding="utf-8"))
            supplemental.append((label, row["result"], row["observed"]))
    additional_images = [
        ("real-mobile-sidebar-corrected-390.png", "Narrow layout with the corrected sidebar"),
        ("synthetic-upload-rejected-fixture.png", "Rejected upload test"),
        ("synthetic-help-topic-9.png", "Help topic interaction"),
        ("synthetic-forecast-generated.png", "Forecast generation result"),
        ("real-login-confirmation-dialog.png", "Logout confirmation dialog"),
    ]
    if supplemental:
        items = "".join(
            f"<tr><td>{escape(str(control))}</td><td>{escape(str(status))}</td>"
            f"<td>{escape(str(observed))}</td></tr>" for control, status, observed in supplemental
        )
        evidence = "".join(
            f'<figure><a href="screenshots/{name}"><img loading="lazy" src="screenshots/{name}"></a>'
            f'<figcaption>{escape(label)}</figcaption></figure>'
            for name, label in additional_images if (home / "screenshots" / name).exists()
        )
        sections.append(f"<h2>Additional browser checks</h2><div class='gallery'>{evidence}</div>"
                        "<table><tr><th>Control</th><th>Status</th><th>Observed</th></tr>"
                        f"{items}</table>")
    style = """body{font:16px system-ui;margin:2rem auto;max-width:1350px;padding:0 1rem;color:#21324a}
    .gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:1rem}
    figure{margin:0;border:1px solid #cbd5e1;padding:.7rem;border-radius:6px}img{width:100%;height:190px;object-fit:contain}
    table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #cbd5e1;padding:.5rem;text-align:left;vertical-align:top}
    td{overflow-wrap:anywhere}summary{cursor:pointer}"""
    (home / "index.html").write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>TESPH-DSS local browser QA</title>"
        f"<style>{style}</style><h1>TESPH-DSS local browser QA</h1>"
        "<p>Private review evidence. The inventory lists controls discovered in rendered states. "
        "Only interactions in the results table were executed.</p>"
        + f"<h2>Dashboard comparison</h2><div class='gallery'>{preview}</div>"
        + "".join(sections) + "</html>", encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_folder", type=Path)
    parser.add_argument("--mode", choices=("real", "synthetic"))
    parser.add_argument("--port", type=int, default=8502)
    parser.add_argument("--pages", nargs="+", choices=PAGES)
    parser.add_argument("--regenerate", action="store_true")
    parser.add_argument("--photos-only", action="store_true")
    args = parser.parse_args()
    if args.mode:
        run_browser(args.run_folder, args.mode, args.port, args.pages or PAGES,
                    merge=bool(args.pages) or args.photos_only,
                    regenerate=args.regenerate, photos_only=args.photos_only)
    index(args.run_folder)
