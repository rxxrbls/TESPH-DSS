"""Read-only browser acceptance for priorities, settings/help and header geometry."""
import os
from pathlib import Path
import pandas as pd
from playwright.sync_api import sync_playwright,expect
OUT=Path('.artifacts/refinement/priority-browser');OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1920,'height':1080})
    page.goto('http://127.0.0.1:8520')
    page.get_by_label('Username',exact=True).fill('admin')
    page.get_by_label('Password',exact=True).fill(os.environ['TESPH_QA_PASSWORD'])
    page.get_by_role('button',name='Log in',exact=True).click()
    expect(page.get_by_text('Gross Revenue',exact=True)).to_be_visible(timeout=180000)
    page.get_by_test_id('stSidebar').get_by_text('Product Priorities',exact=True).click()
    expect(page.locator('.pf-hero')).to_be_visible(timeout=180000)
    assert page.locator('.pf-hero').bounding_box()['y'] < page.get_by_text('Calculation details and downloads',exact=True).bounding_box()['y']
    expect(page.get_by_text('SKU: 1102351352',exact=True)).to_be_visible()
    assert '4 High, 7 Medium, 3 Low' in page.locator('body').inner_text()
    page.get_by_role('combobox',name='Select product',exact=True).click()
    page.get_by_role('option',name='Microwave Food Cover / SKU: 1102351352',exact=True).click()
    expect(page.locator('.pf-reason-box')).to_contain_text('no positive normalized contribution')
    assert 'neutral 0.5' in page.locator('.pf-reason-box').inner_text()
    page.screenshot(path=str(OUT/'priorities.png'),full_page=True)
    page.get_by_text('Calculation details and downloads',exact=True).click()
    for label,filename in [('Download MCA rankings','mca_rankings.csv'),('Download MCA readiness audit','mca_readiness.csv')]:
        with page.expect_download() as d:page.get_by_role('button',name=label,exact=True).click()
        d.value.save_as(OUT/filename)
        actual=pd.read_csv(OUT/filename,dtype={'SKU':str})
        original=pd.read_csv(Path(r'C:\B\College\4TH YEAR\CAPSTONE')/filename,dtype={'SKU':str})
        pd.testing.assert_frame_equal(actual,original,check_exact=False,rtol=1e-9)
    print('PASS overview order, tied score explanation, SKU identity, unchanged full-precision MCA downloads',flush=True)
    page.get_by_test_id('stSidebar').get_by_text('Settings',exact=True).click()
    expect(page.get_by_role('tab',name='General',exact=True)).to_be_visible()
    for tab in ['Inventory & Data','System & Data Overview','General']:
        page.get_by_role('tab',name=tab,exact=True).click()
        assert page.get_by_test_id('stException').count()==0
    page.screenshot(path=str(OUT/'settings.png'),full_page=True)
    page.get_by_test_id('stSidebar').get_by_text('Help & Guide',exact=True).click()
    expect(page.locator('.guide-content h2')).to_be_visible()
    for i in range(1,10):
        page.locator(f'.st-key-guide_topic_{i} button:visible').click()
        expect(page.locator('.guide-content h2')).to_contain_text(str(i)+'.')
        assert page.get_by_test_id('stException').count()==0
    page.locator('.st-key-guide_topic_4 button:visible').click()
    expect(page.locator('.guide-content')).to_contain_text('Generate Forecast recalculates')
    assert 'method buttons' not in page.locator('.guide-content').inner_text()
    page.screenshot(path=str(OUT/'help.png'),full_page=True)
    for width in [1920,1280]:
        page.set_viewport_size({'width':width,'height':1080})
        page.locator('.st-key-tesph_sidebar_toggle_expanded button:visible').click()
        expect(page.locator('.tesph-topbar-collapsed')).to_be_visible()
        logo=page.locator('.topbar-brand img').bounding_box()
        toggle=page.locator('.st-key-tesph_sidebar_toggle_collapsed button:visible').bounding_box()
        assert logo['x']+logo['width'] <= toggle['x'],(width,logo,toggle)
        page.screenshot(path=str(OUT/f'header-collapsed-{width}.png'))
        page.locator('.st-key-tesph_sidebar_toggle_collapsed button:visible').click()
        expect(page.locator('.st-key-tesph_sidebar_toggle_expanded button:visible')).to_be_visible()
        assert page.locator('.topbar-brand-name').evaluate('(el) => el.scrollWidth <= el.clientWidth'), 'Brand name is clipped'
        brand=page.locator('.topbar-brand > div').bounding_box()
        toggle=page.locator('.st-key-tesph_sidebar_toggle_expanded button:visible').bounding_box()
        assert brand['x']+brand['width'] <= toggle['x'],(width,brand,toggle)
    print('PASS Settings tabs, all nine Help topics, and non-overlapping collapsed/expanded header at 1920 and 1280 pixels',flush=True)
    browser.close()
