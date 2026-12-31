"""Exercise undo after book progress using an installed, isolated MV3 build."""
import json, sys, zipfile, tempfile
from pathlib import Path
from contextlib import contextmanager
from playwright.sync_api import sync_playwright
from browser_support import chrome_launch_options, open_backup_dialog, wait_for_book

ROOT = Path(__file__).resolve().parents[1]
ID = 'mfpdaiaepnhdnbcahabiafigihfcapjk'

@contextmanager
def installed(p, build, dpi=1):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        ctx = p.chromium.launch_persistent_context(profile, **chrome_launch_options(),
            headless=True, ignore_default_args=['--disable-extensions'],
            args=['--enable-unsafe-extension-debugging', '--enable-features=CanvasDrawElement'],
            viewport={'width':1600,'height':1000}, device_scale_factor=dpi)
        try:
            cdp = ctx.browser.new_browser_cdp_session()
            eid = cdp.send('Extensions.loadUnpacked', {'path':str(build.resolve())})['id']
            assert eid == ID
            page = ctx.new_page()
            page.set_default_timeout(15000)
            page.goto(f'chrome-extension://{eid}/index.html')
            page.locator('.board-surface').wait_for()
            yield page
        finally:
            ctx.close()

def roundtrip(page, path):
    def btn(label):
        return page.get_by_role('button',name=label,exact=True).first
    if btn('新增材料').is_visible():
        btn('新增材料').click()
        page.get_by_role('menuitem',name='新增筆記').click()
    else:
        btn('新增卡片').click()
    page.get_by_label('新卡片標題',exact=True).fill('閱讀進度測試')
    page.get_by_label('新卡片內容',exact=True).fill('復原此卡後閱讀進度不能懸空。')
    btn('加入卡片板 ↗').click()
    page.locator('.clip-card').first.wait_for(state='attached')
    page.get_by_role('button',name='書本閱讀').first.click()
    wait_for_book(page,15000)
    page.wait_for_function("""async()=>{const db=await new Promise(r=>indexedDB.open('canvas-clipper').onsuccess=e=>r(e.target.result));
      try{return await new Promise(r=>db.transaction('projects').objectStore('projects').getAll().onsuccess=e=>r(e.target.result.some(p=>p.readingProgress)))}finally{db.close()}}""")
    btn('關閉書本閱讀').click()
    btn('復原操作').click()
    page.locator('.clip-card').first.wait_for(state='detached')
    page.locator('.save-state.saved').wait_for(state='attached')
    open_backup_dialog(page)
    with page.expect_download() as download:
        btn('下載目前專案 ZIP').click()
    download.value.save_as(path)
    with zipfile.ZipFile(path) as z:
        project=json.loads(z.read('manifest.json'))['projects'][0]
    open_backup_dialog(page)
    page.locator('dialog[open] .backup-import input').set_input_files(path)
    page.locator('[data-import-phase=error],[data-import-phase=complete]').wait_for()
    result=page.locator('[data-import-phase]').inner_text()
    return dict(version=page.evaluate('chrome.runtime.getManifest().version'),cards=len(project['cards']),
                anchor=project.get('readingProgress'),result=result,passed=page.locator('[data-import-phase=complete]').count()==1 and not project.get('readingProgress') and not project['cards'])

if __name__=='__main__':
    build=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist'
    out=Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'output'/'v07'
    out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p, installed(p,build) as page:
        try:
            result=roundtrip(page,out/'undo.zip')
            print(result)
            (out/'undo.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
            assert result['passed'],result
        finally:
            page.screenshot(path=out/'undo.png')
