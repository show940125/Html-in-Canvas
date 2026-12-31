"""Cross-version user task timings and reflow checks on installed MV3."""
from pathlib import Path
from time import perf_counter
import json, sys
from mv3_roundtrip import installed, sync_playwright
from paired_workload import SEED
from browser_support import restore_project, wait_for_book, open_backup_dialog

def task(page, seed, v, width):
    btn=lambda name:page.get_by_role('button',name=name,exact=True).first
    dialog=page.locator('dialog[open]')
    dur={}
    page.emulate_media(reduced_motion='reduce')
    page.set_viewport_size(dict(width=width,height=850))
    page.evaluate("""()=>Object.defineProperty(CanvasRenderingContext2D.prototype,'drawElementImage',{value:undefined})""")
    page.add_init_script("""Object.defineProperty(CanvasRenderingContext2D.prototype,'drawElementImage',{value:undefined})""")
    page.reload()
    page.locator('.board-surface[data-mode=dom]').wait_for()
    restore_project(page,seed)
    page.locator('.clip-card').first.wait_for()
    page.evaluate(SEED,[0,False])
    page.reload()
    page.locator('.clip-card').first.wait_for()
    page.locator('.save-state.saved').wait_for(state='attached')
    # Read latency through requestAnimationFrame pairs, separately from native paint.
    box=page.locator('.card-handle').first.bounding_box()
    page.mouse.move(box['x']+35,box['y']+10)
    page.mouse.down()
    page.evaluate("""()=>{window.samples=[];document.addEventListener('pointermove',()=>{
        const start=performance.now();requestAnimationFrame(()=>requestAnimationFrame(()=>samples.push(performance.now()-start)));
        },{capture:true})}""")
    for i in range(20):
        page.mouse.move(box['x']+43+i,box['y']+16+i)
        page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    page.mouse.up()
    dur['htmlTwoFrames']=page.evaluate('samples')
    assert len(dur['htmlTwoFrames'])==20
    # Readable surface, page count and current anchor are externally observable.
    t=perf_counter()
    page.get_by_role('button',name='書本閱讀').first.click()
    wait_for_book(page)
    page.locator('.book-flat-spread .book-html-page').first.wait_for()
    dur['firstReadableMs']=(perf_counter()-t)*1000
    dur['pageCount']=page.get_by_label('閱讀頁碼',exact=True).inner_text()
    for _ in range(2):btn('下一頁').click()
    page.locator('.save-state.saved').wait_for(state='attached')
    anchor=page.locator('.book-flat-spread .book-page-body [data-node-index]').first.evaluate(
        'el=>[el.dataset.nodeIndex,Number(el.dataset.textStart)]')
    t=perf_counter()
    page.set_viewport_size(dict(width=960,height=765))
    page.wait_for_function("""([index,offset])=>document.querySelectorAll('.book-flat-spread .book-html-page').length===1
        && [...document.querySelectorAll('.book-flat-spread [data-node-index]')].some(el=>
          el.dataset.nodeIndex===index && Number(el.dataset.textStart)<=offset && Number(el.dataset.textEnd)>offset)""",arg=anchor)
    dur['reflowMs']=(perf_counter()-t)*1000
    dur['anchor']=anchor
    btn('關閉書本閱讀').click()
    page.set_viewport_size(dict(width=width,height=850))
    page.locator('.save-state.saved').wait_for(state='attached')
    t=perf_counter()
    if v=='C':btn('快速新增筆記').click()
    elif v=='A':btn('新增卡片').click()
    else:
        btn('新增材料').click()
        page.get_by_role('menuitem',name='新增筆記').click()
    dialog.get_by_label('新卡片內容').fill('新筆記驗收')
    btn('加入卡片板 ↗').click()
    page.locator('.clip-card').nth(1).wait_for(state='attached')
    page.locator('.save-state.saved').wait_for(state='attached')
    dur.update(noteTaskMs=(perf_counter()-t)*1000,noteSteps=4 if v=='B' else 3)
    page.locator('.card-list-select').first.click()
    page.locator('.card-list-select').nth(1).click(modifiers=['Control'])
    t=perf_counter()
    if v=='C':btn('連結選取的兩張卡片').click()
    elif v=='A':btn('建立關係').click()
    else:
        btn('更多操作').click()
        page.get_by_role('menuitem',name='建立關係').click()
    dialog.get_by_label('關係說明').fill('驗收')
    btn('建立 ↗').click()
    page.locator('.relation').first.wait_for(state='attached')
    page.locator('.save-state.saved').wait_for(state='attached')
    dur.update(relationTaskMs=(perf_counter()-t)*1000,relationSteps=4 if v=='B' else 3)
    page.reload()
    page.locator('.relation').first.wait_for(state='attached')
    assert page.locator('.clip-card').count()==2
    return dur

if __name__=='__main__':
    lab=Path(sys.argv[1]).resolve()
    out=lab/'results/direct'
    out.mkdir(exist_ok=True)
    with sync_playwright() as p, (out/'tasks.jsonl').open('w',encoding='utf8') as log:
        for i in range(5):
            for v in 'ABC'[i%3:]+'ABC'[:i%3]:
                with installed(p,lab/('Pack' if v=='C' else v)/'Canvas Clipper/dist',1.5 if i%2 else 1) as page:
                    try:
                        data=task(page,lab/'results/paired/seed.zip',v,1440 if i%2 else 1600)
                        log.write(json.dumps(dict(build=v,run=i,**data))+'\n')
                        log.flush()
                        print('PASS',v,i,'anchor',data['anchor'],'pages',data['pageCount'])
                    except Exception:
                        page.screenshot(path=out/f'{i}-{v}.png')
                        raise
