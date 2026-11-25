"""Product suggestions across analytical pages, plus inventory filters and export."""
import os
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright, expect

OUT = Path('.artifacts/refinement/inventory-search')
OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username', exact=True).fill('admin')
    page.get_by_label('Password', exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button', name='Log in', exact=True).click()
    expect(page.get_by_text('Gross Revenue', exact=True)).to_be_visible(timeout=180000)
    for title, query in [('Inventory Risk', 'microwave'), ('Sales Performance', 'food'),
                         ('Restock Recommendations', 'microwave'), ('Product Priorities', 'microwave')]:
        page.get_by_test_id('stSidebar').get_by_text(title, exact=True).click()
        heading = 'Products to Focus On' if title == 'Product Priorities' else title
        expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible(timeout=180000)
        frame = page.frame_locator('iframe[title="components.product_search.tesph_product_search"]')
        search = frame.get_by_role('combobox', name='Search product')
        expect(search).to_be_visible(timeout=180000)
        before = page.locator('iframe[title="components.product_search.tesph_product_search"]').bounding_box()
        search.fill(query)
        expect(frame.get_by_role('option').first).to_be_visible()
        assert page.get_by_test_id('stException').count() == 0
        # Fixed slot must not stretch the options row when suggestions open.
        after = page.locator('iframe[title="components.product_search.tesph_product_search"]').bounding_box()
        assert abs(before['y'] - after['y']) < 3, (title, before, after)
        page.screenshot(path=str(OUT/(title.replace(' ', '-')+'-search.png')))
        frame.get_by_role('option').first.click()
        if title in ('Inventory Risk', 'Sales Performance'):
            page.get_by_role('button', name='Apply Filters', exact=False).click()
        expect(page.get_by_role('button', name='Stop', exact=True)).not_to_be_visible(timeout=180000)
        assert page.get_by_test_id('stException').count() == 0
        if title == 'Inventory Risk':
            expect(page.get_by_text('Showing 1 of 14 products. Scroll to see more.', exact=True)).to_be_visible(timeout=180000)
            with page.expect_download() as selected_download:
                page.get_by_role('button', name='Download full product details', exact=False).click()
            selected_download.value.save_as(OUT/'selected-risk.csv')
            selected_data = pd.read_csv(OUT/'selected-risk.csv', dtype={'SKU': str})
            assert len(selected_data) == 1 and selected_data.SKU.iloc[0] == '11035412'
            page.get_by_role('button', name='Reset', exact=False).click()
            expect(search).to_have_value('')
            expect(page.get_by_text('Historical input comparison:', exact=False)).to_be_visible()
            with page.expect_download() as download:
                page.get_by_role('button', name='Download full product details', exact=False).click()
            download.value.save_as(OUT/'risk.csv')
            data = pd.read_csv(OUT/'risk.csv', dtype={'SKU': str})
            assert len(data) == 14 and data.SKU.nunique() == 14
            assert data['Forecast Demand'].eq(0).all()
            assert data['Forecast Start'].eq('2026-04-25').all()
            assert data['Stock Snapshot Date'].eq('2026-09-09').all()
            search.fill('food storage')
            frame.get_by_role('option').first.click()
            page.get_by_role('button', name='Apply Filters', exact=False).click()
            expect(page.get_by_text('No assessed products match these filters.', exact=False)).to_be_visible(timeout=180000)
            expect(page.get_by_text('Missing risk evidence is not zero demand or low risk.', exact=False)).to_be_visible()
            page.screenshot(path=str(OUT/'unassessed-product.png'))
            page.get_by_role('button', name='Reset', exact=False).click()
            expect(search).to_have_value('')
        print('PASS suggestions, stable layout, and selected-product filtering: '+title, flush=True)
    browser.close()
