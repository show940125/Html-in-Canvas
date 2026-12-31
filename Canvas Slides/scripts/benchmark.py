"""Paired MV3 benchmark. Run with --baseline PATH_TO_DIST and --candidate PATH_TO_DIST."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import platform
import random
import struct
import tempfile
import threading
import time
import zipfile
import zlib

import psutil
import pymupdf
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CHROME = Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")
OUT = ROOT / 'output' / 'performance'
OUT.mkdir(parents=True, exist_ok=True)
SEED = 310071
CASES = ['vitamin', 'generic'] + [f'{n}-{kind}' for n in (50, 100, 200) for kind in ('text', 'shared', 'unique')]


def sample(name):
    if name == 'vitamin':
        example = ROOT / 'examples' / 'vitamin-c-style-a'
        return next(example.glob('*.zip')).read_bytes(), [
            'vitamin-c-cover', 'collagen-and-repair', 'four-benefits',
            'evidence-and-expectations', 'everyday-food-routine']
    count, kind = name.split('-') if name != 'generic' else ('5', 'unique')
    ids = [f'page-{i}' for i in range(int(count))]
    html = ['<meta charset="utf-8"><title>Benchmark</title><style>.slide{padding:48px;background:#fefcf9;color:#16221c}h1{font:52px Arial;margin:5px}p{font:20px Arial}img{width:320px}</style><main id="deck">']
    images = {}
    for i, key in enumerate(ids):
        html.append(f'<section class="slide" data-slide-id="{key}"><h1>Page {i+1}</h1>')
        html.extend(f'<p>繁體中文 · Sample {i+1} / {line}</p>' for line in range(4))
        if kind != 'text':
            # Identical encoded sizes across the shared and unique image cases.
            code = i if kind == 'unique' else 0
            path = f'img-{code}.png'
            images.setdefault(path, png(code))
            html.append(f'<img alt="sample" src="{path}">')
        html.append('</section>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        for path, body in {'index.html': ''.join(html) + '</main>', **images}.items():
            archive.writestr(zipfile.ZipInfo(path), body)
    return data.getvalue(), ids


def png(code):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rng = random.Random(SEED + code)
    rows = b''.join(b'\0' + rng.randbytes(3 * 48) for _ in range(32))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 48, 32, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 0)) + chunk(b'IEND', b''))


def ms(start):
    return round((time.perf_counter() - start) * 1000, 2)


def sample_rss(process, stop, samples):
    while not stop.is_set():
        try:
            children = process.children(recursive=True)
            samples.append(sum(p.memory_info().rss for p in [process, *children]))
        except psutil.NoSuchProcess:
            pass
        stop.wait(.1)


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


def ready(frame, key, native):
    frame.wait_for_function("""([key,native])=>{
        const slide=document.querySelector('#deck>.slide');
        return slide?.dataset.slideId===key && (!native || Number(document.querySelector('#cs-canvas')?.dataset.paints)>0)
            && [...document.images].every(i=>i.complete && i.naturalWidth>0);
    }""", arg=[key, native], polling=8, timeout=10000)


def scenario(ctx, url, name, native, count, row):
    data, ids = sample(name)
    row.update(hash=sha256(data).hexdigest(), pages=len(ids), bytes=len(data))
    page = ctx.new_page()
    page.set_default_timeout(12000)
    page.set_default_navigation_timeout(30000)
    page.on("pageerror", lambda e: row['errors'].append(str(e)[:300]))
    start = time.perf_counter()
    page.goto(url)
    button(page, '匯入').wait_for()
    row['open'] = ms(start)
    start = time.perf_counter()
    page.locator('input[type=file]').first.set_input_files({'name': name+'.zip', 'mimeType': 'application/zip', 'buffer': data})
    accept = button(page, '匯入並開始編輯')
    accept.wait_for()
    row['inspect'] = ms(start)
    accept.click()
    page.frame_locator('iframe').first.locator('#deck').wait_for(state='attached')
    frame = next(f for f in page.frames if 'stage.html' in f.url)
    ready(frame, ids[0], native)
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    row['import'] = ms(start)
    page.wait_for_function("()=>document.querySelector('.save-pill')?.dataset.phase==='saved'",polling=10)
    row['importSaved'] = ms(start)
    frame.evaluate("""() => {
      window.frameGaps=[];window.longTasks=[];
      new PerformanceObserver(list=>window.longTasks.push(...list.getEntries().map(e=>e.duration))).observe({type:'longtask'});
      let last=0;
      function tick(t){if(last)window.frameGaps.push(t-last);last=t;requestAnimationFrame(tick)}
      requestAnimationFrame(tick);
    }""")
    row['switch'] = []
    for i in range(count):
        index = ((i+1) * (len(ids)-1)) % len(ids)
        start = time.perf_counter()
        page.evaluate("i=>document.querySelectorAll('.slide-thumb')[i].click()", index)
        ready(frame, ids[index], native)
        page.wait_for_function("()=>!document.querySelector('[aria-label=播放]').disabled", polling=8)
        row['switch'].append(ms(start))
    row['frames'] = frame.evaluate("()=>({max:Math.max(0,...frameGaps),slow:frameGaps.filter(x=>x>34).length,long:longTasks})")
    # Timings include UI dispatch and the next render; the frame clock is local.
    row['edit'] = page.evaluate("""async () => {
        const input=document.querySelector('[aria-label=簡報名稱]');
        const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
        const edits=[];
        for(let i=0;i<20;i++){
            const start=performance.now();
            setter.call(input, 'Benchmark edit '+i);
            input.dispatchEvent(new Event('input',{bubbles:true}));
            await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
            if(input.value!=='Benchmark edit '+i)throw Error('Edit failed');
            edits.push(performance.now()-start);
        }
        return edits;
    }""")
    # A burst in the same event turn reproduces the pending flush race.
    start = time.perf_counter()
    page.evaluate("()=>{const t=document.querySelectorAll('.slide-thumb'); for(const i of [1,2,3])t[i].click()}")
    try:
        frame.wait_for_function("id=>document.querySelector('#deck>.slide')?.dataset.slideId===id",arg=ids[3],timeout=1200)
        ready(frame,ids[3],native)
        row['burst'] = ms(start)
    except Exception as error:
        row['burstFailure'] = str(error).splitlines()[0]
    row['last'] = frame.locator('#deck>.slide').first.get_attribute('data-slide-id')
    if row['last'] != ids[3]:
        page.locator('.slide-thumb').nth(3).click()
        ready(frame, ids[3], native)
    start = time.perf_counter()
    page.get_by_label('簡報名稱', exact=True).fill('編輯驗收 '+name)
    row['titleInput'] = ms(start)
    page.wait_for_function("()=>document.querySelector('.save-pill')?.dataset.phase==='saved'",polling=10)
    row['save'] = ms(start)
    for label, key in [('復原 Ctrl+Z','undo'),('重做 Ctrl+Shift+Z','redo')]:
        start = time.perf_counter()
        button(page,label).click()
        page.wait_for_function("redo=>document.querySelector('[aria-label=簡報名稱]').value.startsWith('編輯驗收')===redo && !document.querySelector('[aria-label=播放]').disabled",arg=key=='redo',polling=8)
        row[key] = ms(start)
    page.wait_for_function("()=>document.querySelector('.save-pill')?.dataset.phase==='saved'",polling=10)
    page.reload()
    page.wait_for_function("t=>document.querySelector('[aria-label=簡報名稱]')?.value===t && !document.querySelector('[aria-label=播放]').disabled",arg='編輯驗收 '+name)
    assert page.locator('.slide-thumb').count()==len(ids)
    start=time.perf_counter()
    with page.expect_popup() as popup:
        button(page,'播放').click()
    viewer=popup.value
    viewer.get_by_role('button',name='下一步').wait_for()
    viewer.frame_locator('iframe').first.locator('#deck>.slide').first.wait_for(state='attached')
    viewer.wait_for_function("()=>[...document.querySelectorAll('button')].some(b=>b.innerText==='下一步'&&!b.disabled)")
    row['play']=ms(start)
    viewer.close()
    button(page,'匯出').click()
    for key,label in [('zip','可再編輯專案 ZIP'), ('html','獨立 HTML 簡報'), ('png','目前投影片 PNG')]:
        control=page.get_by_role('button',name=label,exact=False)
        if key=='png' and not native:
            assert control.is_disabled()
            continue
        start=time.perf_counter()
        with page.expect_download(timeout=30000) as download:
            control.click()
        row[key+'Start']=ms(start)
        path=download.value.path()
        row[key]=ms(start)
        assert path.stat().st_size>0
        if key=='zip':
            with zipfile.ZipFile(path) as archive:
                deck=json.loads(archive.read('project.json'))
                assert [s['id'] for s in deck['slides']]==ids and deck['title']=='編輯驗收 '+name
        if key=='html':
            body=path.read_text(encoding='utf-8')
            assert all(f'data-slide-id="{key}"' in body for key in ids)
    start=time.perf_counter()
    with page.expect_popup() as popup:
        page.get_by_role('button',name='列印／另存 PDF',exact=False).click()
    printer=popup.value
    printer.wait_for_function("()=>document.documentElement.dataset.printCalled==='true'",timeout=35000)
    row['printReady']=ms(start)
    start=time.perf_counter()
    pdf=printer.pdf(prefer_css_page_size=True,print_background=True)
    row['pdf']=ms(start)
    with pymupdf.open(stream=pdf,filetype='pdf') as doc:
        assert len(doc)==len(ids)
        assert all((''.join(p.get_text().split()) and (name=='vitamin' or f'Page{i+1}' in ''.join(p.get_text().split()))) for i,p in enumerate(doc))
    printer.close()
    row['heap']=page.evaluate('()=>performance.memory?.usedJSHeapSize')
    row['ok']=not row['errors']


def run(p,dist,variant,mode,repeat,cases,count,output):
    native=mode=='native'
    options={'executable_path':str(CHROME)} if CHROME.exists() else {'channel':'chromium'}
    with tempfile.TemporaryDirectory(prefix='cs-perf-') as profile:
        ctx=p.chromium.launch_persistent_context(profile,**options,headless=True,ignore_default_args=['--disable-extensions'],
            args=['--enable-unsafe-extension-debugging','--enable-precise-memory-info',
                  '--'+('enable' if native else 'disable')+'-blink-features=CanvasDrawElement'],
            viewport={'width':1440,'height':900},device_scale_factor=1,accept_downloads=True)
        ctx.add_init_script("window.print=()=>{document.documentElement.dataset.printCalled='true'}")
        try:
            cdp=ctx.browser.new_browser_cdp_session()
            eid=cdp.send('Extensions.loadUnpacked',{'path':str(dist.resolve())})['id']
            pid=next(item['id'] for item in cdp.send('SystemInfo.getProcessInfo')['processInfo'] if item['type']=='browser')
            for name in cases:
                row=dict(variant=variant,mode=mode,repeat=repeat,case=name,seed=SEED,chrome=ctx.browser.version,os=platform.platform(),errors=[],ok=False)
                stop=threading.Event()
                samples=[]
                sampler=threading.Thread(target=sample_rss,args=(psutil.Process(pid),stop,samples))
                sampler.start()
                try:
                    scenario(ctx,f'chrome-extension://{eid}/index.html',name,native,count,row)
                except Exception as exc:
                    import traceback
                    row['errors'].append(traceback.format_exc()[-900:])
                finally:
                    stop.set()
                    sampler.join()
                    if samples:
                        row.update(rssPeak=max(samples),rssGrowth=max(samples)-samples[0])
                    with output.open('a',encoding='utf-8') as f:
                        f.write(json.dumps(row,ensure_ascii=False)+'\n')
                    print(variant,mode,repeat,name,row['ok'],row.get('last'),row['errors'][:1],flush=True)
                    for tab in ctx.pages[1:]:
                        tab.close()
        finally:
            ctx.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--candidate',type=Path)
    parser.add_argument('--cases',nargs='+',choices=CASES,default=CASES)
    parser.add_argument('--modes',nargs='+',default=['native','dom'])
    parser.add_argument('--sessions',type=int,default=5)
    parser.add_argument('--count',type=int,default=20)
    parser.add_argument('--out',required=True)
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--only-candidate',action='store_true')
    args=parser.parse_args()
    output=OUT/(args.out+'.jsonl')
    if output.exists():
        raise FileExistsError(output)
    variants=[('baseline',args.baseline)]
    if args.candidate:
        variants.append(('candidate',args.candidate))
    if args.only_candidate:
        assert args.candidate
        variants=variants[1:]
    with sync_playwright() as p:
        for i in range(args.start,args.start+args.sessions):
            for mode in args.modes:
                for variant,path in variants[::(-1 if i%2 else 1)]:
                    run(p,path,variant,mode,i,args.cases,args.count,output)
    results=[json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
    if any(not r['ok'] or (r['variant']=='candidate' and 'burstFailure' in r) for r in results):
        raise SystemExit(1)
