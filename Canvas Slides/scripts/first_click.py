"""Check the first real pointer hit immediately after the editor reports readiness."""
from interaction import point,execute
from benchmark import ROOT,OUT,button,ready,sample,sync_playwright
import sys

def scenario(page,row):
    data,ids=sample('generic')
    row['hits']=[]
    page.evaluate("window.clicked=[];document.addEventListener(\x27pointerdown\x27,e=>clicked.push([e.target.tagName,e.clientX,e.clientY]),true)")
    page.add_init_script("""window.clicked=[];document.addEventListener('pointerdown',e=>clicked.push([e.target.tagName,e.target.className,e.clientX,e.clientY]),true)""")
    for i in range(20):
        if i<15:
            page.evaluate("localStorage.removeItem('canvas-slides-last')")
        if i:
            page.reload()
        if i<15:
            page.locator('input[type=file]').first.set_input_files({'name':'generic.zip','mimeType':'application/zip','buffer':data})
            button(page,'匯入並開始編輯').click()
        page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
        frame=next(f for f in page.frames if 'stage.html' in f.url)
        ready(frame,ids[0],row['mode']=='native')
        node=frame.locator('p').first
        x,y,k=point(page,frame,node)
        page.mouse.click(x,y)
        try:
            page.wait_for_function("()=>document.querySelector('.object-heading')?.textContent.includes('Sample 1 / 0')",timeout=750)
            row['hits'].append(True)
        except Exception:
            row['hits'].append(dict(i=i,x=x,y=y,k=k,parent=page.evaluate('window.clicked?.slice(-1)'),inner=frame.evaluate('clicked.slice(-1)')))
        page.wait_for_function("()=>document.querySelector('.save-pill')?.dataset.phase==='saved'")
    bad=[h for h in row['hits'] if h is not True]
    print('first pointer misses',len(bad),bad[:2])
    assert not bad

if __name__=='__main__':
    path=OUT/(sys.argv[1]+'.jsonl')
    assert not path.exists()
    with sync_playwright() as p:
        flags=[execute(p,ROOT/'dist',n,0,'candidate',path,'pointer',scenario) for n in (False,True)]
        assert all(flags)
