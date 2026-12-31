"""Replayable MV3 state-machine regressions, with controlled bridge delivery."""
import json
from random import Random
from tempfile import TemporaryDirectory
import zipfile
from benchmark import ROOT, CHROME, SEED, sample, ready, button, sync_playwright, time, ms

OUT=ROOT/'output'/'navigation'
OUT.mkdir(parents=True,exist_ok=True)
HOOK="""(()=>{
 window.trace=[];
 document.addEventListener('click',e=>{if(e.target.closest('.slide-thumb'))trace.push(['select',e.target.closest('.slide-thumb').ariaLabel])},true);
 window.csHeld=[];window.csTrace=[];
 const send=MessagePort.prototype.postMessage;
 MessagePort.prototype.postMessage=function(m,...rest){
   if(m?.protocol==='canvas-slides/1')trace.push([m.type,m.generation,m.payload?.slideId,m.type==='failure'?m.payload:null]);
   if(m?.protocol==='canvas-slides/1'&&m.type==='mounted'){
     csTrace.push([m.payload.slideId,m.generation]);
     if(window.csFault==='hold'){csHeld.push(()=>send.call(this,m,...rest));return;}
     if(window.csFault==='fail'){window.csFault=null;return send.call(this,{...m,type:'load-error',payload:'測試載入失敗'},...rest);}
   }
   return send.call(this,m,...rest);
 };
})()"""
IDB="""async()=>{const db=await new Promise((resolve,reject)=>{
 const r=indexedDB.open('canvas-slides');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
 const key=localStorage.getItem('canvas-slides-last');
 const d=await new Promise((resolve,reject)=>{
 const r=db.transaction('decks').objectStore('decks').get(key);r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
 db.close();return d.slides.map(s=>[s.id,s.hidden,s.note.talk,s.html.includes('已改第２頁')]);}"""
RUN="""list=>{const t=document.querySelectorAll('.slide-thumb');for(const i of list)t[i].click()}"""
IDLE="""()=>document.querySelector('.work-area')?.getAttribute('aria-busy')==='false'"""
SAVED="""()=>document.querySelector('.save-pill')?.dataset.phase==='saved'"""


def run(p, native, case):
    mode=('native' if native else 'dom')+'-'+case
    options={'executable_path':str(CHROME)} if CHROME.exists() else {'channel':'chromium'}
    data,ids=sample(case)
    actions=[]
    rng=Random(SEED)
    with TemporaryDirectory(prefix='cs-nav-') as profile:
        ctx=p.chromium.launch_persistent_context(profile,**options,headless=True,ignore_default_args=['--disable-extensions'],
            args=['--enable-unsafe-extension-debugging','--'+('enable' if native else 'disable')+'-blink-features=CanvasDrawElement'],
            viewport={'width':1440,'height':900},accept_downloads=True)
        try:
            eid=ctx.browser.new_browser_cdp_session().send('Extensions.loadUnpacked',{'path':str(ROOT/'dist')})['id']
            ctx.add_init_script(HOOK)
            page=ctx.new_page()
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_default_timeout(8000)
            page.goto(f'chrome-extension://{eid}/index.html')
            page.locator('input[type=file]').first.set_input_files({'name':case+'.zip','mimeType':'application/zip','buffer':data})
            button(page,'匯入並開始編輯').click()
            page.wait_for_function(IDLE)
            def frame():
                return next(f for f in page.frames if 'stage.html' in f.url)
            def at(i):
                ready(frame(),ids[i],native)
                page.wait_for_function(IDLE)
                assert page.locator('.slide-thumb').nth(i).get_attribute('aria-current')=='page'
                assert page.locator('.slide-thumb.active').count()==1
            def burst(seq):
                n=frame().evaluate('csTrace.length')
                start=time.perf_counter()
                page.evaluate(RUN,seq)
                at(seq[-1])
                actions.append(dict(seq=seq,total_ms=ms(start),mounts=frame().evaluate('csTrace.length')-n))
            at(0)
            burst([1])
            page.locator('.notes-toggle').click()
            page.get_by_label('講者提詞',exact=True).fill('第二頁專屬提詞')
            # Exercise flush while text is still inside the debounce window.
            frame().evaluate("""()=>{
              const e=[...document.querySelectorAll('#deck h1,#deck h2,#deck h3,#deck p,#deck span')].find(n=>n.textContent.trim()&&!n.children.length);
              e.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));
              const editor=document.querySelector('[contenteditable=true]');
              editor.textContent='已改第２頁';
              editor.dispatchEvent(new InputEvent('input',{bubbles:true,data:'已改第２頁'}));
            }""")
            burst([2,3,4])
            page.wait_for_function(SAVED)
            before=page.evaluate(IDB)
            assert before[1][-2:]==[['第二頁專屬提詞'],True] and sum(s[3] for s in before)==1,before
            assert page.get_by_label('講者提詞',exact=True).input_value()=='\n'.join(before[4][2])
            # B -> C -> B: a late ack for the same ID must not unlock B.
            frame().evaluate("window.csFault='hold'")
            for k,i in enumerate([2,3,2],1):
                page.evaluate(RUN,[i])
                frame().wait_for_function('k=>csHeld.length===k',arg=k)
                assert button(page,'投影片動作 ▾').is_disabled()
                assert button(page,'復原 Ctrl+Z').is_disabled()
                page.locator('.slide-thumb').nth(i).press('Alt+ArrowUp')
                page.keyboard.press('Control+z')
                page.keyboard.press('Delete')
                assert page.locator('.slide-thumb').count()==len(ids)
            frame().evaluate('csHeld.shift()();csHeld.shift()()')
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
            assert not page.evaluate(IDLE)
            frame().evaluate('window.csFault=null;csHeld.shift()()')
            at(2)
            assert page.evaluate(IDB)==before
            frame().evaluate("window.csFault='fail'")
            page.evaluate(RUN,[4])
            button(page,'重試載入').wait_for()
            assert button(page,'投影片動作 ▾').is_disabled()
            button(page,'重試載入').click()
            at(4)
            assert page.evaluate(IDB)==before
            for _ in range(20):
                seq=[rng.randrange(len(ids)) for _ in range(rng.randint(2,8))]
                burst(seq)
                assert page.get_by_label('講者提詞',exact=True).input_value()=='\n'.join(before[seq[-1]][2])
            burst([4])
            button(page,'投影片動作 ▾').click()
            button(page,'播放及輸出時隱藏').click()
            page.locator('.slide-thumb.active.hidden-slide').wait_for()
            page.wait_for_function(SAVED)
            before[4][1]=True
            assert page.evaluate(IDB)==before
            button(page,'復原 Ctrl+Z').click()
            page.locator('.slide-thumb.hidden-slide').wait_for(state='detached')
            page.wait_for_function(IDLE)
            page.wait_for_function(SAVED)
            before[4][1]=False
            assert page.evaluate(IDB)==before
            button(page,'匯出').click()
            with page.expect_download() as dl:
                page.get_by_role('button',name='可再編輯專案',exact=False).click()
            with zipfile.ZipFile(dl.value.path()) as archive:
                slides=json.loads(archive.read('project.json'))['slides']
                assert [[s['id'],s['hidden'],s['note']['talk'],'已改第２頁' in s['html']] for s in slides]==before
            page.keyboard.press('Escape')
            page.reload()
            page.wait_for_function(IDLE)
            at(0)
            burst([1])
            assert '已改第２頁' in frame().locator('#deck').text_content()
            assert page.evaluate(IDB)==before
            assert not errors,errors
            page.screenshot(path=str(OUT/(mode+'.png')))
            print(mode,'passed',len(actions),'bursts',flush=True)
        except Exception:
            print(errors,page.evaluate('trace.slice(-20)'),[f.evaluate('trace.slice(-20)') for f in page.frames if 'stage.html' in f.url],flush=True)
            page.screenshot(path=str(OUT/(mode+'-error.png')))
            raise
        finally:
            (OUT/(mode+'.json')).write_text(json.dumps(actions,indent=2),encoding='utf8')
            ctx.close()


if __name__=='__main__':
    with sync_playwright() as p:
        for native in [True,False]:
            for case in ['generic','vitamin']:
                run(p,native,case)
