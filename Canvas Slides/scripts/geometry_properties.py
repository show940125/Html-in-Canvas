"""Geometry properties. Check browser coordinates rather than internal style strings."""
from interaction import RECT,execute
from benchmark import sync_playwright,button,ready,sample,ROOT,OUT,SEED
from pathlib import Path
from random import Random
import sys

def check(page,row):
    data,ids=sample('generic')
    page.locator('input[type=file]').first.set_input_files({'name':'generated.zip','mimeType':'application/zip','buffer':data})
    button(page,'匯入並開始編輯').click()
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    frame=next(f for f in page.frames if 'stage.html' in f.url)
    ready(frame,ids[0],row['mode']=='native')
    rng=Random(SEED)
    row['traces']=[]
    def field(name,n):
        row['last']=[i,name,n]
        page.get_by_label(name,exact=True).fill(str(n))
        if name.startswith('物件'):
            prop={'X':'x','Y':'y','W':'width','H':'height'}[name[-1]]
            frame.wait_for_function('''([prop,n])=>{
                 const e=[...document.querySelectorAll('[data-cs-free=true]')].at(-1);
                 return e && Math.abs(e.getBoundingClientRect()[prop]-n)<1.1;
                }''',arg=[prop,n])
    def select(key,shift=False):
        page.get_by_role('tab',name='圖層',exact=True).click()
        page.locator(f'[data-layer-id="{key}"]').click(modifiers=['Shift'] if shift else [])
        page.get_by_role('tab',name='屬性',exact=True).click()
    def close(a,b):
        return max(abs(x-y) for x,y in zip(a,b))<1.3
    def keypress(key,shift=False):
        frame.evaluate("([key,shift])=>window.dispatchEvent(new KeyboardEvent('keydown',{key,shiftKey:shift,bubbles:true}))",[key,shift])
    for i in range(5):
        if i:
            page.locator('.slide-thumb').nth(i).click()
            ready(frame,ids[i],row['mode']=='native')
            page.wait_for_function("()=>document.querySelector('[aria-label=播放]').disabled===false")
        config=dict(x=rng.randrange(90,180),y=rng.randrange(90,160),a=rng.randrange(-28,28),b=rng.randrange(-35,36))
        row['traces'].append(config)
        button(page,'文字').click()
        first=frame.locator('p[data-cs-free=true]')
        first.wait_for(state='attached')
        first_id=first.get_attribute('data-cs-id')
        field('物件 X',config['x'])
        field('物件 Y',config['y'])
        field('旋轉角度',config['a'])
        frame.wait_for_function("a=>parseFloat(document.querySelector('p[data-cs-free]').style.rotate)===a",arg=config['a'])
        button(page,'形狀').click()
        button(page,'新增圓形').click()
        second=frame.locator('div[data-cs-free=true]').last
        second.wait_for(state='attached')
        second_id=second.get_attribute('data-cs-id')
        page.wait_for_function("()=>document.querySelector('.object-heading')?.textContent==='區塊'")
        field('物件 X',530)
        field('物件 Y',220)
        field('物件 W',rng.randint(65,145))
        field('物件 H',rng.randint(70,148))
        second=frame.locator(f'[data-cs-id="{second_id}"]')
        select(first_id,True)
        before=[n.evaluate(RECT) for n in (first,second)]
        button(page,'群組').click()
        group=frame.locator('[data-cs-group=true]')
        group.wait_for(state='attached',timeout=1800)
        assert all(close(n.evaluate(RECT),v) for n,v in zip((first,second),before))
        field('旋轉角度',config['b'])
        frame.wait_for_function("b=>parseFloat(document.querySelector('[data-cs-group]').style.rotate)===b",arg=config['b'])
        before=[n.evaluate(RECT) for n in (first,second)]
        button(page,'解散群組').click()
        group.wait_for(state='detached')
        assert all(close(n.evaluate(RECT),v) for n,v in zip((first,second),before))
        select(first_id)
        initial=first.evaluate(RECT)
        dx=dy=0
        for _ in range(8):
            key=rng.choice(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'])
            d=rng.choice([1,10])
            keypress(key,d==10)
            dx+=d*((key=='ArrowRight')-(key=='ArrowLeft'))
            dy+=d*((key=='ArrowDown')-(key=='ArrowUp'))
            x,y,*_=first.evaluate(RECT)
            assert abs(x-initial[0]-dx)<.1 and abs(y-initial[1]-dy)<.1,(initial,x,y,dx,dy)
        button(page,'鎖定或解鎖物件').click()
        frame.wait_for_function("()=>document.querySelector('p[data-cs-free]')?.dataset.csLocked==='true'")
        old=first.evaluate('n=>n.outerHTML')
        for key in ['Delete','Backspace','ArrowUp','ArrowRight']:
            keypress(key,True)
            assert first.evaluate('n=>n.outerHTML')==old
        button(page,'復原 Ctrl+Z').click()
        frame.wait_for_function("()=>document.querySelector('p[data-cs-free]')?.dataset.csLocked!=='true'")
        button(page,'重做 Ctrl+Shift+Z').click()
        frame.wait_for_function("()=>document.querySelector('p[data-cs-free]')?.dataset.csLocked==='true'")
        assert first.evaluate('n=>n.outerHTML')==old

if __name__=='__main__':
    dist=Path(sys.argv[1])
    out=OUT/(sys.argv[2]+'.jsonl')
    assert not out.exists()
    with sync_playwright() as p:
        flags=[execute(p,dist,n,0,sys.argv[2],out,'objects',check) for n in (True,False)]
        assert all(flags)
