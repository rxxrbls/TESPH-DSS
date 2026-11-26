"""Check persisted upload summaries and review downloads in fresh browser sessions."""
import os
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright, expect
OUT=Path('.artifacts/refinement/upload-acceptance');OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    guard_context=browser.new_context()
    guard_page=guard_context.new_page()
    guard_page.goto('http://127.0.0.1:8520/data_upload')
    expect(guard_page.get_by_label('Username',exact=True)).to_be_visible(timeout=60000)
    assert guard_page.get_by_text('133,586 orders',exact=True).count()==0
    assert guard_page.get_by_text('2,839 requests',exact=True).count()==0
    guard_context.close()
    print('PASS protected deep link requires login',flush=True)
    for attempt in range(2):
        context=browser.new_context(viewport={'width':1920,'height':1080})
        page=context.new_page()
        page.goto('http://127.0.0.1:8520')
        page.get_by_label('Username',exact=True).fill('admin')
        page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
        page.get_by_text('Remember Me',exact=True).click()
        page.get_by_role('button',name='Log in',exact=True).click()
        expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
        expect(page.get_by_role('button',name='Stop',exact=True)).not_to_be_visible(timeout=60000)
        page.get_by_test_id('stSidebar').get_by_text('Upload & Manage Data',exact=True).click()
        print('upload page reached',flush=True)
        expect(page.get_by_text('2,839 requests',exact=True)).to_be_visible(timeout=60000)
        expect(page.get_by_text('7,451 units',exact=True)).to_be_visible()
        expect(page.get_by_text('133,586 orders',exact=True)).to_be_visible()
        expect(page.get_by_text('2,116',exact=True)).to_be_visible()
        assert page.get_by_text('Not Uploaded',exact=True).count()==0
        card = page.locator('.data-prep-card').filter(has=page.get_by_role('heading', name='Dataset Status', exact=True))
        for label, status in [('Transaction Data', '✓ Ready'), ('Current Stock Inventory', '✓ Ready'), ('Return/Refund Data', 'Needs Review')]:
            row = card.locator('.data-prep-status').filter(has=page.get_by_text(label, exact=True))
            expect(row.locator('b')).to_have_text(status)
        expect(page.get_by_text('Stock inventory is ready for historical analysis (September 9, 2026 snapshot). Actual sellability remains subject to client confirmation; historical results are not current purchasing advice.', exact=True)).to_be_visible()
        print('PASS initial persisted counts',flush=True)
        page.reload()
        expect(page.get_by_text('2,839 requests',exact=True)).to_be_visible(timeout=60000)
        print('PASS refresh persisted counts',flush=True)
        page.get_by_text('Return/Refund Validation Details',exact=True).click()
        expect(page.get_by_text('Persisted evidence: 2,839 distinct return/refund requests.',exact=True)).to_be_visible()
        with page.expect_download() as download:
            page.get_by_role('button',name='Download return/refund request review',exact=True).click()
        download.value.save_as(OUT/'request-review.csv')
        review=pd.read_csv(OUT/'request-review.csv')
        assert review['Return ID'].nunique()==2839
        assert review.loc[review['Review Decision'].eq('Counted'),'Recorded Units'].sum()==7451
        assert review['Review Decision'].eq('Unresolved').sum()==48
        assert page.get_by_test_id('stException').count()==0
        page.screenshot(path=str(OUT/f'fresh-session-{attempt}.png'),full_page=True)
        print(f'PASS fresh session {attempt+1}, refresh, counts, review status and download',flush=True)
        context.close()
    browser.close()
