"""Browser acceptance for dated restock evidence, details, filters, and export."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import pandas as pd
OUT=Path('.artifacts/refinement/restock-browser'); OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1920,'height':1080})
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username',exact=True).fill('admin')
    page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button',name='Log in',exact=True).click()
    page.wait_for_timeout(10000)
    page.screenshot(path=str(OUT/'login-state.png'))
    expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
    page.get_by_test_id('stSidebar').get_by_text('Restock Recommendations',exact=True).click()
    page.wait_for_timeout(5000)
    page.screenshot(path=str(OUT/'restock-state.png'))
    expect(page.get_by_text('Historical input comparison:',exact=False)).to_be_visible(timeout=180000)
    expect(page.get_by_text('SKU: 1102351352',exact=True)).to_be_visible()
    with page.expect_download() as download:
        page.locator('.st-key-rr_export button:visible').click()
    download.value.save_as(OUT/'plan.csv')
    plan=pd.read_csv(OUT/'plan.csv',dtype={'SKU':str})
    assert len(plan)==14 and plan['Recommended Replenishment Quantity'].sum()==0
    assert plan['Stock Snapshot Date'].eq('2026-09-09').all()
    assert plan['Forecast Start'].eq('2026-04-25').all()
    assert plan['Forecast End'].eq('2026-05-01').all()
    assert plan['Input Date Assessment'].str.contains('not a current purchase plan').all()
    page.screenshot(path=str(OUT/'page.png'),full_page=True)
    page.get_by_role('button',name='View Details',exact=True).first.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    expect(page.get_by_role('dialog').get_by_text('SKU: 1102351352',exact=True)).to_be_visible()
    page.get_by_role('button',name='Close',exact=True).click()
    expect(page.get_by_role('dialog')).not_to_be_visible()
    page.get_by_role('combobox',name='Product Category',exact=True).click()
    page.get_by_role('option',name='Toys',exact=True).click()
    expect(page.get_by_text('SKU: 1102351352',exact=True)).not_to_be_visible()
    with page.expect_download() as download:
        page.locator('.st-key-rr_export button:visible').click()
    download.value.save_as(OUT/'toys.csv')
    toys=pd.read_csv(OUT/'toys.csv'); assert len(toys)==2 and toys.Category.eq('Toys').all()
    assert page.get_by_test_id('stException').count()==0
    print('PASS dated warning, SKU identity, 14-row export, details dialog, and two-row Toys export')
    browser.close()
