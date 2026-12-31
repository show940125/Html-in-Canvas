"""Generated interaction sequences on isolated MV3 profiles. No real user content."""
import json, random, sys
from pathlib import Path
from mv3_roundtrip import ROOT, installed, sync_playwright
from browser_support import open_backup_dialog

def check(page, dpi, out):
    rng=random.Random(7031)
    btn=lambda name:page.get_by_role('button',name=name,exact=True).first
    dialog=page.locator('dialog[open]')
    def settle():
        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        page.locator('.save-state.saved').wait_for(state='attached')
    manifest=page.evaluate('chrome.runtime.getManifest()')
    version=json.loads((ROOT/'package.json').read_text(encoding='utf8'))['version']
    assert version==manifest['version'] and not manifest.get('host_permissions')
    assert page.get_by_text('互動式閱讀桌 · '+version,exact=True).is_visible()
    btn('試用範例專案 ↗').click()
    page.locator('.clip-card').first.wait_for(state='attached')
    settle()
    if btn('關閉提示').is_visible():btn('關閉提示').click()
    for key in ['ArrowDown','ArrowUp','Enter']:
        trigger=btn('新增材料')
        trigger.press(key)
        page.locator('[role=menuitem]:focus').wait_for()
        page.wait_for_function("""()=>[...document.querySelectorAll('[role=menuitem]')].every(el=>{
          const r=el.getBoundingClientRect();
          return [r.top+4,r.bottom-4].every(y=>el.contains(document.elementFromPoint(r.left+r.width/2,y)));
        })""")
        page.keyboard.press('Escape')
        assert trigger.evaluate('el=>document.activeElement===el')
    for i in range(3):
        trigger.click()
        page.get_by_role('menuitem',name='新增筆記').click()
        dialog.get_by_label('新卡片內容').fill('保留編輯'+str(i))
        dialog.get_by_label('新卡片來源網址').fill(rng.choice(['javascript:alert(1)','file:///tmp','data:text/plain,t']))
        dialog.get_by_role('button',name='加入卡片板').click()
        dialog.get_by_role('alert').wait_for()
        assert dialog.get_by_label('新卡片內容').input_value()=='保留編輯'+str(i)
        page.keyboard.press('Control+k')
        assert dialog.count()==1
        page.keyboard.press('Escape')
    btn('篩選標籤 待查證').click()
    page.keyboard.press('Control+k')
    dialog.get_by_role('combobox').fill('比較材料')
    page.keyboard.press('Enter')
    page.locator('.clip-card.selected:not([hidden])').wait_for(state='attached')
    assert '比較材料' in page.locator('.clip-card.selected h2').text_content()
    for i in range(3):
        page.locator('.card-resize').nth(i).press('Enter')
        page.keyboard.press('Control+k')
        assert dialog.count()==1 and '調整卡片尺寸' in dialog.inner_text()
        page.keyboard.press('Escape')
        page.evaluate("document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'k',ctrlKey:true,isComposing:true,bubbles:true}))")
        assert dialog.count()==0
        page.locator('.card-resize').nth(i).press('Enter')
        page.keyboard.press('Escape')
    for width in [1280,1440]:
        page.set_viewport_size(dict(width=width,height=670))
        page.get_by_role('tab',name='文件檢視').click()
        assert btn('列印 / PDF').is_visible()
        page.get_by_role('tab',name='閱讀桌').click()
    page.set_viewport_size(dict(width=1600,height=1000))
    page.locator('.card-list-select').first.click()
    btn('閱讀全文').click()
    page.locator('.reader-panel[data-transition=idle]').wait_for()
    copy=btn('複製摘錄')
    copy.click()
    page.locator('[data-copy-state=copied]').wait_for()
    # Only the refusal case uses an injected rejection, never a simulated success.
    page.evaluate("""()=>Object.defineProperty(navigator.clipboard,'writeText',
      {configurable:true,value:()=>Promise.reject(new DOMException('denied','NotAllowedError'))})""")
    copy.click()
    fallback=page.locator('.motion-copy-fallback textarea')
    fallback.wait_for()
    assert '收集資訊' in fallback.input_value()
    assert fallback.evaluate('e=>e.selectionEnd-e.selectionStart===e.value.length')
    btn('關閉閱讀').click()
    dialog.wait_for(state='detached')
    open_backup_dialog(page)
    for n in [1,7,31]:
        payload=b'PK'+rng.randbytes(n)
        dialog.locator('input[type=file]').set_input_files(dict(name=f'bad{n}.zip',mimeType='application/zip',buffer=payload))
        dialog.locator('.import-result.error',has_text=f'bad{n}.zip').wait_for()
        assert dialog.count()==1
    page.keyboard.press('Escape')
    settle()
    page.screenshot(path=out/f'desk-{dpi}.png')
    for width in [390,600,899]:
        page.set_viewport_size(dict(width=1280,height=740))
        btn('專注畫布').click()
        page.set_viewport_size(dict(width=width,height=740))
        btn('恢復面板').click()
        for side in ['左','右','左']:
            btn('展開'+side+'側欄').click()
            assert page.locator('.app-v3[data-left=open][data-right=open]').count()==0
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=out/f'drawer-{dpi}.png')
    print('PASS menus, modal/IME guards, filter, print, copy and exclusive drawers',dpi)

if __name__=='__main__':
    out=ROOT/'output/v07/mv3'
    out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        for dpi in [1,1.5]:
            with installed(p,Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist',dpi) as page:
                try:check(page,dpi,out)
                except Exception:
                    page.screenshot(path=out/f'failure-{dpi}.png')
                    print(page.locator('body').inner_text()[-360:])
                    raise
