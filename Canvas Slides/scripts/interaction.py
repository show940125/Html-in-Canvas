"""Real editor interaction timings, seeded movement and an independent geometry oracle."""
import json
import argparse
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from random import Random
from hashlib import sha256
from benchmark import sync_playwright, CHROME, OUT, SEED, ROOT, sample, ready, button, ms

INIT="""()=>{
 const begin=performance.now();
 const old=IDBDatabase.prototype.transaction;
 window.csTransactions=[];
 IDBDatabase.prototype.transaction=function(...args){
  const start=performance.now(),tx=old.apply(this,args);
  if(args[1]==='readwrite')tx.addEventListener('complete',()=>csTransactions.push(performance.now()-start));
  return tx;
 };
}"""
RECT="""n=>{const r=n.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}"""


def point(page,frame,node):
    x,y,w,h=node.evaluate(RECT)
    left,top,width,_=page.locator('iframe').first.evaluate(RECT)
    k=width/frame.evaluate('innerWidth')
    return left+(x+w/2)*k,top+(y+h/2)*k,k


def scenario(page,row):
    data,ids=sample('generic')
    row['hash']=sha256(data).hexdigest()
    native=row['mode']=='native'
    rng=Random(SEED+row['repeat'])
    page.locator('input[type=file]').first.set_input_files({'name':'interaction.zip','mimeType':'application/zip','buffer':data})
    button(page,'匯入並開始編輯').click()
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    frame=next(f for f in page.frames if 'stage.html' in f.url)
    ready(frame,ids[0],native)
    row.update(select=[],drag=[],zoom=[],text=[])
    frame.evaluate("window.clicks=[];document.addEventListener('pointerdown',e=>clicks.push([e.target.tagName,e.target.className,e.clientX,e.clientY]),true)")
    page.evaluate("window.clicks=[];document.addEventListener('pointerdown',e=>clicks.push([e.target.tagName,e.target.className,e.clientX,e.clientY]),true)")
    heading=frame.locator('h1')
    for i in range(20):
        node=heading if i%2 else frame.locator('p').first
        x,y,k=point(page,frame,node)
        value=node.text_content()
        start=time.perf_counter()
        row['point']=[i,x,y,k]
        page.mouse.click(x,y)
        page.wait_for_function("text=>document.querySelector('.object-heading')?.textContent.includes(text)",arg=value,polling=5)
        row['select'].append(ms(start))
    x,y,k=point(page,frame,heading)
    page.mouse.dblclick(x,y)
    editor=frame.locator('[contenteditable=true]')
    editor.wait_for(state='attached')
    for i in range(20):
        text=f'切頁前編輯 {i}'
        start=time.perf_counter()
        page.keyboard.press('Control+a')
        page.keyboard.insert_text(text)
        editor.evaluate("e=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        assert editor.text_content().endswith(text)
        row['text'].append(ms(start))
    page.keyboard.press('Escape')
    page.mouse.click(*point(page,frame,heading)[:2])
    button(page,'轉成自由物件').click()
    frame.locator('h1[data-cs-free]').wait_for(state='attached')
    for i in range(20):
        x,y,k=point(page,frame,heading)
        dx,dy=(rng.randrange(22,35),rng.randrange(19,30))
        if i%2:
            dx,dy=-dx,-dy
        before=heading.evaluate(RECT)
        start=time.perf_counter()
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+dx*k,y+dy*k,steps=3)
        page.mouse.up()
        after=heading.evaluate(RECT)
        row['drag'].append(ms(start))
        assert max(abs(after[0]-before[0]-dx),abs(after[1]-before[1]-dy))<9,(dx,dy,before,after)
    for i in range(20):
        label='放大' if i%2==0 else '縮小'
        before=page.locator('iframe').first.evaluate(RECT)[2]
        start=time.perf_counter()
        page.evaluate("s=>document.querySelector('[aria-label='+s+']').click()",label)
        page.wait_for_function("b=>Math.abs(document.querySelector('iframe').getBoundingClientRect().width-b)>1",arg=before,polling=5)
        after=page.locator('iframe').first.evaluate(RECT)[2]
        row['zoom'].append(ms(start))
        assert abs(abs(after-before)/frame.evaluate('innerWidth')-.10)<.011
    page.wait_for_function("()=>document.querySelector('.save-pill').dataset.phase==='saved'")
    row['transaction']=page.evaluate("csTransactions.at(-1)")
    original=heading.text_content()
    start=time.perf_counter()
    page.reload()
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    frame=next(f for f in page.frames if 'stage.html' in f.url)
    ready(frame,ids[0],native)
    assert frame.locator('h1').text_content()==original
    row['reopen']=ms(start)


def execute(p,dist,native,repeat,variant,path,case,fn):
    options={'executable_path':str(CHROME)} if CHROME.exists() else {'channel':'chromium'}
    row=dict(case=case,variant=variant,repeat=repeat,seed=SEED,mode='native' if native else 'dom',errors=[],ok=False)
    with TemporaryDirectory(prefix='cs-interaction-') as profile:
        ctx=p.chromium.launch_persistent_context(profile,**options,headless=True,ignore_default_args=['--disable-extensions'],
            args=['--enable-unsafe-extension-debugging','--'+('enable' if native else 'disable')+'-blink-features=CanvasDrawElement'],
            viewport={'width':1440,'height':900},accept_downloads=True)
        try:
            ctx.add_init_script('('+INIT+')()')
            eid=ctx.browser.new_browser_cdp_session().send('Extensions.loadUnpacked',{'path':str(dist.resolve())})['id']
            page=ctx.new_page()
            page.on('pageerror',lambda e:row['errors'].append(str(e)))
            page.set_default_timeout(5000)
            row['chrome']=ctx.browser.version
            page.goto(f'chrome-extension://{eid}/index.html')
            fn(page,row)
            row['ok']=not row['errors']
        except Exception:
            import traceback
            row['clicks']=[f.evaluate('window.clicks?.slice(-1)') for f in page.frames]
            row['errors'].append(traceback.format_exc()[:490]+traceback.format_exc()[-500:])
            page.screenshot(path=str(OUT/f"{case}-{variant}-{row['mode']}-{repeat}.png"))
        finally:
            print(variant,native,repeat,row['ok'],row['errors'],flush=True)
            with path.open('a',encoding='utf8') as f:
                f.write(json.dumps(row,ensure_ascii=False)+'\n')
            ctx.close()
    return row['ok']


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('output')
    parser.add_argument('--sessions',type=int,default=5)
    args=parser.parse_args()
    path=OUT/(args.output+'.jsonl')
    assert not path.exists()
    failed=False
    with sync_playwright() as p:
        for i in range(args.sessions):
            for native in [True,False]:
                for variant,dist in [('baseline',args.base),('candidate',ROOT/'dist')][::(-1 if i%2 else 1)]:
                    if not execute(p,dist,native,i,variant,path,'generic',scenario):
                        failed=True
    if failed:
        # Store all rows, including page errors on the baseline.
        raise SystemExit(1)
