"""Real prefix suggestions, exact variation selection, and leakage-free replay export."""
import os
import re
import sys
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime_data_store import load_active_state
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import load_bundle, dependency_version
from utils.product_history_forecast import search_catalog, forecast_product_history
from category_scope import build_category_eligibility, selected_categories

OUT = ROOT / '.artifacts/refinement/fork-forecast'
OUT.mkdir(parents=True, exist_ok=True)
s = load_active_state()
inventory = load_active_inventory_snapshot('admin', s.dataset_id)
def bundle():
    return load_bundle('admin', s.dataset_id, inventory['metadata']['snapshot_id'], dependency_version())
before = bundle()
catalog = search_catalog(s.transactions, before['forecast_results']['eligibility'])
key = 'prd_6a190178504a4d2fcff12c42a7a2e2bd352cfab19275b1765f2bd14e96e2653b'
record = next(r for r in catalog if r['key'] == key)
with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username', exact=True).fill('admin')
    page.get_by_label('Password', exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button', name='Log in', exact=True).click()
    expect(page.get_by_text('Gross Revenue', exact=True)).to_be_visible(timeout=180000)
    page.get_by_test_id('stSidebar').get_by_text('Sales Forecast', exact=True).click()
    frame = page.frame_locator('iframe[title="components.product_search.tesph_product_search"]')
    search = frame.get_by_role('combobox', name='Search product')
    expect(search).to_be_visible(timeout=180000)
    search.fill('f')
    count = frame.get_by_role('option').count()
    assert count > 0
    assert all(x.lower().startswith('f') for x in frame.get_by_role('option').all_text_contents())
    search.fill('food storage')
    smaller = frame.get_by_role('option').count()
    assert 0 < smaller < count
    page.screenshot(path=str(OUT/'suggestions.png'))
    frame.get_by_role('option').first.click()
    expect(page.get_by_text('Recorded gross-demand units', exact=True)).to_be_visible(timeout=180000)
    assert page.get_by_test_id('stException').count() == 0
    print(f'PASS prefix filtering: {count} f matches -> {smaller} food storage matches; unmapped history visible', flush=True)
    page.locator('.st-key-sf_reset_btn button:visible').click()
    expect(search).to_have_value('')
    search.fill(record['product'])
    frame.get_by_role('option').filter(has_text=record['label']).first.click()
    cutoff = page.get_by_label('History cutoff (historical replay)', exact=True)
    expect(cutoff).to_be_visible(timeout=180000)
    for part, value in (('year', 2026), ('month', 1), ('day', 1)):
        field = cutoff.get_by_role('spinbutton', name=re.compile(part, re.I))
        field.fill(str(value)); field.press('Tab')
        expect(page.get_by_role('button', name='Stop', exact=True)).not_to_be_visible(timeout=180000)
    expect(page.get_by_text('Historical replay through Jan 01, 2026;', exact=False)).to_be_visible(timeout=180000)
    expect(page.get_by_text('0.00 units', exact=True)).to_be_visible(timeout=180000)
    expect(page.get_by_text('Historical estimate: Jan 02, 2026', exact=False)).to_be_visible(timeout=180000)
    expect(page.get_by_role('button', name='Stop', exact=True)).not_to_be_visible(timeout=180000)
    with page.expect_download() as download:
        page.get_by_role('button', name='Export sales-history forecast', exact=True).click()
    download.value.save_as(OUT/'replay.csv')
    tx = s.transactions
    past = tx.loc[pd.to_datetime(tx.order_date).le(pd.Timestamp('2026-01-01'))]
    categories = selected_categories(build_category_eligibility(past, coverage_end='2026-01-01'))
    expected = forecast_product_history(tx, key, '2026-01-01', categories)['forecast']
    exported = pd.read_csv(OUT/'replay.csv', parse_dates=['Time'])
    pd.testing.assert_frame_equal(exported, expected.reset_index(drop=True), check_dtype=False, check_exact=False)
    expect(page.get_by_text('Last recorded positive demand: Nov 15, 2025.', exact=False)).to_be_visible()
    chart = page.get_by_test_id('stVegaLiteChart').first
    chart.hover()
    with page.expect_download() as png:
        page.get_by_role('button', name='Download as PNG', exact=True).first.click()
    png.value.save_as(OUT/'export-chart.png')
    page.screenshot(path=str(OUT/'replay.png'), full_page=True)
    page.locator('.st-key-sf_generate_btn button:visible').click()
    expect(page.get_by_text('Sales-history estimate recalculated for the selected variation and cutoff.', exact=True)).to_be_visible(timeout=180000)
    expect(page.get_by_text('0.00 units', exact=True)).to_be_visible(timeout=180000)
    page.locator('.st-key-sf_reset_btn button:visible').click()
    expect(search).to_have_value('')
    search.fill(record['product'])
    frame.get_by_role('option').filter(has_text=record['label']).first.click()
    expect(page.get_by_text('Historical estimate: Apr 25, 2026', exact=False)).to_be_visible(timeout=180000)
    after = bundle()
    for name in ('risk_results', 'mca_results', 'recommendation_results'):
        pd.testing.assert_frame_equal(before[name], after[name])
    pd.testing.assert_frame_equal(before['forecast_results']['forecast_output'], after['forecast_results']['forecast_output'])
    assert page.get_by_test_id('stException').count() == 0
    print('PASS replay: zero fork units; CSV reconciles; operational forecasts/risk/MCA/replenishment unchanged', flush=True)
    browser.close()
