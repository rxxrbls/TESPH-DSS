"""Exercise real forecast regeneration, reset and exported display values."""
import os,sys
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from return_refund_store import load_upload_summary
from mca_refresh import review_path
OUT=ROOT/'.artifacts/refinement/forecast-browser';OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1920,'height':1080})
 page.goto('http://127.0.0.1:8520');page.get_by_label('Username',exact=True).fill('admin');page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD']);page.get_by_role('button',name='Log in',exact=True).click()
 expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
 page.get_by_test_id('stSidebar').get_by_text('Sales Forecast',exact=True).click()
 expect(page.get_by_text('Forecast Options',exact=True)).to_be_visible(timeout=180000)
 before=load_upload_summary(review_path())['last_run']['run_id']
 page.locator('.st-key-sf_generate_btn button:visible').click()
 expect(page.get_by_text('Forecast regenerated from the uploaded sales history. Unchanged data can produce the same results.',exact=True)).to_be_visible(timeout=180000)
 after=load_upload_summary(review_path())['last_run']['run_id'];assert before!=after
 assert page.get_by_test_id('stException').count()==0
 print('PASS Generate actually recalculates and publishes connected results',flush=True)
 page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True).fill('Microwave')
 page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True).press('Enter')
 expect(page.get_by_role('button',name='Stop',exact=True)).not_to_be_visible(timeout=180000)
 page.locator('.st-key-sf_reset_btn button:visible').click()
 expect(page.frame_locator('iframe[title="components.product_search.tesph_product_search"]').get_by_role('combobox',name='Search product',exact=True)).to_have_value('')
 expect(page.get_by_text('Filters reset: showing all eligible products.',exact=True)).to_be_visible()
 with page.expect_download() as download: page.get_by_role('button',name='Export Report',exact=False).click()
 download.value.save_as(OUT/'products.csv')
 data=pd.read_csv(OUT/'products.csv');assert len(data)==14
 assert data['Expected Sales (PHP)'].eq(0).all()
 assert data['Expected Demand (Units)'].eq(0).all()
 assert data['Reliability (%)'].isna().all()
 page.screenshot(path=str(OUT/'forecast.png'),full_page=True)
 print('PASS Reset and all 14 product-export sales/demand/reliability values',flush=True)
 browser.close()
