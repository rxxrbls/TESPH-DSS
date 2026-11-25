"""Live dashboard checks; run with TESPH_QA_PASSWORD and the app on port 8520."""
import os
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright, expect
OUT=Path('.artifacts/refinement/dashboard-acceptance'); OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1920,'height':1080})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    # Force the standard download fallback: headless browsers cannot use the OS save dialog.
    page.add_init_script("window.showSaveFilePicker = async () => { throw new Error('Use browser download'); };")
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username',exact=True).fill('admin')
    page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button',name='Log in',exact=True).click()
    expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
    expect(page.get_by_role('button',name='Stop',exact=True)).not_to_be_visible(timeout=180000)
    expect(page.get_by_text('Per completed order',exact=True)).to_be_visible()
    rows=page.locator('.priority-row')
    expect(rows).to_have_count(4)
    assert 'Urgent' not in page.locator('.priority-list').inner_text()
    assert page.locator('.priority-list').inner_text().count('Monitor')==4
    chart=page.get_by_test_id('stVegaLiteChart').last
    chart.scroll_into_view_if_needed(); chart.hover()
    page.screenshot(path=str(OUT/'dashboard.png'))
    page.get_by_role('button',name='Show data',exact=True).last.click()
    page.get_by_test_id('stDataFrame').last.hover()
    with page.expect_download() as download:
        page.get_by_role('button',name='Download as CSV',exact=True).last.click()
    download.value.save_as(OUT/'products.csv')
    data=pd.read_csv(OUT/'products.csv')
    assert len(data)==10 and data['Product / Variation'].nunique()==10
    assert data['Gross Revenue'].sum()==sum([3177373,1155853,461433,1313433,1042858,523331,511964,404874,384190,340965]), data['Gross Revenue'].sum()
    page.get_by_role('button',name='Show chart',exact=True).click()
    chart.hover()
    with page.expect_download() as download:
        page.get_by_role('button',name='Download as PNG',exact=True).last.click()
    download.value.save_as(OUT/'products.png')
    page.locator('.st-key-view_all_recommendations').get_by_text('View all \u2192',exact=True).click()
    page.wait_for_timeout(4000)
    page.screenshot(path=str(OUT/'view-all-after-click.png'))
    page.locator('.rr-review').wait_for(timeout=30000)
    assert page.get_by_test_id('stException').count()==0
    page.screenshot(path=str(OUT/'view-all.png'))
    assert not errors, errors
    print('PASS: corrected dashboard, distinct exported variations, chart restoration, PNG export, View all navigation',flush=True)
    browser.close()
