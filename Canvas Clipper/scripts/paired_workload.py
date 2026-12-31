"""Compare unpacked builds under the same installed Chrome. Synthetic data only."""
import json, time, statistics, zipfile, hashlib, argparse, traceback
from pathlib import Path
from mv3_roundtrip import installed, ROOT, sync_playwright
from browser_support import synthetic_png,restore_project,wait_for_book

def fixture(path):
    base=json.loads((ROOT/'tests/fixtures/acceptance-fixture.json').read_text(encoding='utf8'))['project']
    base.update(groups=[],tags=[],relations=[],view=dict(x=0,y=0,zoom=.5))
    cards=base['cards']
    base['outline']=dict(groupIds=[],cardIds=[c['id'] for c in cards])
    assets=[]
    with zipfile.ZipFile(path,'w') as z:
        for i,c in enumerate(cards):
            c.update(x=40+350*(i%5),y=40+410*(i//5),tagIds=[],title=f'材料 {i}')
            c.pop('groupId',None)
            c['originalDoc']={'type':'doc','content':[{'type':'paragraph','content':[{'type':'text','text':c['originalText']}]}]}
            c['editedDoc']=json.loads(json.dumps(c['originalDoc']))
            base['relations'].append({'id':f'edge-{i}','from':c['id'],'to':cards[(i+1)%20]['id'],'kind':'相關','label':'比較'})
            if i<6:
                data=synthetic_png(i)
                key=hashlib.sha256(data).hexdigest()
                z.writestr('assets/'+key,data)
                assets.append(dict(id=key,mime='image/png',width=320,height=140,sourceUrl='',createdAt=c['capturedAt']))
                c['editedDoc']['content'].insert(0,dict(type='image',attrs=dict(assetId=key,alt='圖片',caption='比較',width=320,status='ready')))
        z.writestr('manifest.json',json.dumps(dict(format='canvas-clipper-workspace',version=3,projects=[base],assets=assets)))

# Seed once per condition via real IndexedDB, then run only normal user actions.
SEED="""async ([n,dense])=>{
const db=await new Promise(r=>indexedDB.open('canvas-clipper').onsuccess=e=>r(e.target.result));
const tx=db.transaction('projects','readwrite'),store=tx.objectStore('projects');
const p=await new Promise(r=>store.getAll().onsuccess=e=>r(e.target.result.find(p=>p.cards.length)));
const seed=p.cards[12]; p.cards=p.cards.slice(0,20);
if(!n){
 p.cards=[structuredClone(seed)];p.relations=[];
 const texts=Array.from({length:80},(_,i)=>i+' 中文長文 é 👨‍👩‍👦 測試。'.repeat(18));
 const doc={type:'doc',content:texts.map(text=>({type:'paragraph',content:[{type:'text',text}]}))};
 Object.assign(p.cards[0],{editedDoc:doc,originalDoc:doc,workingText:texts.join('\\n\\n'),originalText:texts.join('\\n\\n')});
}else{
 while(p.cards.length<n)p.cards.push({...seed,id:'card-'+p.cards.length});
 p.cards.forEach((c,i)=>{c.x=40+i%5*(dense?334:688);c.y=40+Math.floor(i/5)*(dense?400:800)});
}
p.outline.cardIds=p.cards.map(c=>c.id);p.view={x:0,y:0,zoom:.5};delete p.readingProgress;
store.put(p);await new Promise((r,j)=>{tx.oncomplete=r;tx.onabort=j});db.close();
}"""
LISTEN="""()=>{const canvas=document.querySelector('.native-canvas');
let start,last;window.stats={samples:[],oldest:[],paints:[],moves:0};
document.querySelector('.board-surface').addEventListener('pointermove',e=>{
 if(!e.buttons)return; stats.moves++;last=performance.now();start??=last;
},{capture:true});
canvas.addEventListener('paint',()=>{if(start!=null){
const now=performance.now();stats.paints.push(now);stats.samples.push(now-last);stats.oldest.push(now-start);start=null;
}})}"""
def run(p,build,out,conditions,steps,pace):
    with installed(p,build) as page:
        page.set_default_timeout(60000)
        env=page.evaluate("""()=>({version:chrome.runtime.getManifest().version,chrome:navigator.userAgent,dpr:devicePixelRatio,
        viewport:[innerWidth,innerHeight],mode:document.querySelector('.board-surface').dataset.mode,
        gpu:(gl=>gl?.getParameter(gl.getExtension('WEBGL_debug_renderer_info')?.UNMASKED_RENDERER_WEBGL))(document.createElement('canvas').getContext('webgl'))})""")
        assert env['mode']=='native',env
        restore_project(page,out/'seed.zip')
        page.locator('.clip-card').first.wait_for(state='attached')
        for n,dense in conditions:
            page.evaluate(SEED,[n,dense])
            t=time.perf_counter()
            page.reload(wait_until='domcontentloaded')
            page.wait_for_function('n=>document.querySelectorAll(".clip-card").length===n',arg=n or 1)
            page.locator('.save-state.saved').wait_for(state='attached')
            row=dict(env=env,n=n,dense=dense,loadMs=(time.perf_counter()-t)*1000)
            page.wait_for_timeout(350)
            if n:
                r=page.locator('.card-handle').first.bounding_box()
                x,y=r['x']+35,r['y']+10
                page.mouse.move(x,y)
                page.evaluate(LISTEN)
                page.mouse.down()
                for i in range(steps):
                    page.mouse.move(x+8+i%38,y+5+i%23)
                    if pace:
                        page.evaluate("""()=>new Promise((resolve,reject)=>{
                            if(stats.samples.length===stats.moves)return resolve();
                            const timeout=setTimeout(()=>reject(Error('missing paint')),3000);
                            document.querySelector('.native-canvas').addEventListener('paint',()=>{
                                clearTimeout(timeout);resolve();
                            },{once:true});
                        })""")
                page.mouse.up()
                page.locator('.save-state.saved').wait_for(state='attached')
                row.update(page.evaluate('stats'))
                row['coalesced']=row['moves']-len(row['samples'])
                row['frames']=page.locator('.native-canvas').get_attribute('data-paints')
                assert row['samples'],row
            else:
                book=page.get_by_role('button',name='書本閱讀').first
                t=time.perf_counter()
                book.click()
                wait_for_book(page)
                row['bookMs']=(time.perf_counter()-t)*1000
                page.get_by_role('button',name='關閉書本閱讀',exact=True).click()
                page.locator('.save-state.saved').wait_for(state='attached')
                field=page.locator('.project-title').first
                t=time.perf_counter()
                field.fill('連續編輯')
                row['feedbackMs']=(time.perf_counter()-t)*1000
                page.locator('.save-state.saved').wait_for(state='attached')
                row['savedMs']=(time.perf_counter()-t)*1000
                page.reload()
                page.wait_for_function("""()=>document.querySelector('.project-title')?.value==='連續編輯'""")
                row['reopenMs']=(time.perf_counter()-t)*1000
            row['heapBytes']=page.evaluate('performance.memory?.usedJSHeapSize')
            yield row

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('lab',type=Path)
    ap.add_argument('name')
    ap.add_argument('--versions',default='ABC')
    ap.add_argument('--small',action='store_true',help='Only 20 and 100 card workloads')
    ap.add_argument('--candidate',default='C',help='Folder for the candidate compared as C')
    ap.add_argument('--rounds',type=int,default=7)
    ap.add_argument('--paced',action='store_true',help='Wait for each paint before sending another move')
    ap.add_argument('--steps',type=int,default=52)
    args=ap.parse_args()
    out=args.lab/'results'/args.name
    out.mkdir(parents=True,exist_ok=False)
    fixture(out/'seed.zip')
    conditions=[(n,d) for n in (20,100,500,1000) for d in (False,True)]+[(0,False)]
    if args.small:conditions=[c for c in conditions if c[0] in (20,100)]
    with sync_playwright() as p,(out/'runs.jsonl').open('w',encoding='utf8') as f:
        for i in range(args.rounds):
            versions=args.versions
            offset=i%len(versions)
            for v in versions[offset:]+versions[:offset]:
                try:
                    build=args.lab/(args.candidate if v=='C' else v)/'Canvas Clipper'/'dist'
                    fingerprint=hashlib.sha256()
                    for file in sorted(build.rglob('*')):
                        if file.is_file():
                            fingerprint.update(file.relative_to(build).as_posix().encode())
                            fingerprint.update(file.read_bytes())
                    for row in run(p,build,out,conditions,args.steps,args.paced):
                        row.update(build=v,run=i,warmup=i<2,paced=args.paced,sha256=fingerprint.hexdigest())
                        f.write(json.dumps(row)+'\n');f.flush()
                        print(v,i,row['n'],row['dense'],len(row.get('samples',[])),round(statistics.median(row.get('samples',[row.get('bookMs')])) ,2))
                except Exception:
                    (out/f'{v}-{i}.error.txt').write_text(traceback.format_exc(),encoding='utf8')
                    traceback.print_exc()
                    raise
