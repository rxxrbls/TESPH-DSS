"""Regression checks for the user's expanded-row and partial-name screenshots."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT = Path('.artifacts/refinement/search-layout')
OUT.mkdir(parents=True, exist_ok=True)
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
    button = page.locator('.st-key-sf_generate_btn button:visible')
    before = button.bounding_box()
    search.fill('a')
    expect(frame.get_by_role('option').first).to_be_visible()
    expect(page.get_by_text('Choose a product variation from the search suggestions', exact=False)).to_be_visible(timeout=30000)
    after = button.bounding_box()
    assert abs(before['y']-after['y']) < 3, (before, after)
    assert page.get_by_text('Expected Demand', exact=True).count() == 0
    page.screenshot(path=str(OUT/'open-dropdown.png'))
    search.fill('1 dozen')
    expect(frame.get_by_role('option').first).to_be_visible()
    assert any('Spoon And Fork' in text for text in frame.get_by_role('option').all_text_contents())
    search.fill('12 pcs 1 dozen stainless steel spoon')
    expect(frame.get_by_role('option').first).to_be_visible()
    assert all('Spoon And Fork' in text for text in frame.get_by_role('option').all_text_contents())
    print('PASS stable filter row; partial/numeric word search; draft text never displays unrelated zero KPIs', flush=True)
    page.locator('.st-key-sf_reset_btn button:visible').click()
    expect(search).to_have_value('')
    # A different overview category must not hide global product search results.
    page.get_by_role('combobox', name='Product Category', exact=True).click()
    page.get_by_role('option', name='Electronics & Accessories', exact=True).click()
    search.fill('1 dozen')
    frame.get_by_role('option').filter(has_text='1 dozen spoon').first.click()
    expect(page.get_by_text('Recorded gross-demand units', exact=True)).to_be_visible(timeout=180000)
    assert page.get_by_test_id('stException').count() == 0
    page.screenshot(path=str(OUT/'selected-product.png'))
    print('PASS cross-category search selects actual spoon variation despite Electronics overview filter', flush=True)
    browser.close()
