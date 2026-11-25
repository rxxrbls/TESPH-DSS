"""Live Sales Performance audit; requires TESPH_QA_PASSWORD and the supplied dataset."""
import os
from pathlib import Path
import numpy as np
import pandas as pd
from playwright.sync_api import sync_playwright,expect
OUT=Path('.artifacts/refinement/sales-browser');OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1920,'height':1080})
    page.add_init_script("window.showSaveFilePicker=async()=>{throw new Error('Use download fallback');};")
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username',exact=True).fill('admin')
    page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button',name='Log in',exact=True).click()
    expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
    page.locator('.st-key-view_all_recommendations').get_by_text('View all \u2192',exact=True).click()
    page.locator('.rr-review').wait_for(timeout=180000)
    print('PASS dashboard View all opens Restock Recommendations',flush=True)
    page.get_by_test_id('stSidebar').get_by_text('Sales Performance',exact=True).click()
    expect(page.get_by_text('0.035%',exact=True)).to_be_visible(timeout=180000)
    assert 'Jan 2026 - Mar 2026' in page.locator('.sp-highlights').inner_text()
    assert '3 product variations have no records' in page.locator('.st-key-sp_movement').inner_text()
    assert '19,657' in page.locator('.st-key-sp_cancellations').inner_text()
    assert '102,790' in page.locator('.st-key-sp_cancellations').inner_text()
    for index,name in [(0,'products'),(1,'sales')]:
        chart=page.get_by_test_id('stVegaLiteChart').nth(index)
        chart.hover();page.get_by_role('button',name='Show data',exact=True).nth(index).click()
        page.get_by_test_id('stDataFrame').last.hover()
        with page.expect_download() as d:page.get_by_role('button',name='Download as CSV',exact=True).last.click()
        d.value.save_as(OUT/f'{name}.csv')
        page.get_by_role('button',name='Show chart',exact=True).click()
    page.evaluate("window.salesChart=document.querySelector('[data-testid=stVegaLiteChart]')")
    page.locator('.st-key-sp_view_products button').click()
    table=page.locator('.st-key-sp_review').get_by_test_id('stDataFrame');table.wait_for()
    assert page.evaluate("window.salesChart===document.querySelector('[data-testid=stVegaLiteChart]')")
    table.hover()
    with page.expect_download() as d:page.get_by_role('button',name='Download as CSV',exact=True).last.click()
    d.value.save_as(OUT/'review.csv')
    review=pd.read_csv(OUT/'review.csv');assert len(review)==2096
    assert review.SKU.fillna('').ne('').all()
    products=pd.read_csv(OUT/'products.csv');assert products['Product / Variation'].nunique()==10
    assert len(pd.read_csv(OUT/'sales.csv'))==1094
    page.screenshot(path=str(OUT/'sales-complete.png'),full_page=True)
    print('PASS figures, movement window, all three downloads and partial review toggle',flush=True)
    page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox', name='Search product').fill('Food Storage Cover')
    page.locator('.st-key-analytics_apply_filters button:visible').click()
    expect(page.get_by_role('button',name='Stop',exact=True)).not_to_be_visible(timeout=180000)
    page.locator('.st-key-sp_review').get_by_test_id('stDataFrame').wait_for()
    page.locator('.st-key-analytics_reset_filters button:visible').click()
    expect(page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox', name='Search product')).to_have_value('')
    assert page.get_by_test_id('stException').count()==0
    print('PASS product filter and Reset',flush=True)
    browser.close()
