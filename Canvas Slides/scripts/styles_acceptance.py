"""Compare the same live DOM with the two source cascades; ignore animations."""
import argparse
from pathlib import Path
import json
from benchmark import sync_playwright,button,sample,ROOT,OUT
from interaction import execute

def sheets(root,viewer):
    names=['style','viewer','graphite-viewer'] if viewer else ['style','workbench','graphite']
    return [(root/'src'/(name+'.css')).read_text(encoding='utf8') for name in names+['appearance']]

COMPARE="""async ([base,candidate])=>{
 const active=[...document.styleSheets].filter(s=>s.href);
 const rules=active.map(s=>s.disabled);
 const sheet=document.createElement('style');
 document.head.append(sheet);
 active.forEach(s=>s.disabled=true);
 const els=[...document.querySelectorAll('#root *,#app *')];
 if(!els.length)els.push(...document.body.querySelectorAll('*'));
 const delta=[];
 const read=css=>{
  sheet.textContent=css.join('\\n')+'\\n*,*::after,*::before{transition:none!important;animation:none!important}';
  return els.map(e=>{
    const s=getComputedStyle(e),o={};
    for(const k of s)if(!k.startsWith('--')&&!k.startsWith('-webkit-'))o[k]=s.getPropertyValue(k);
    return o;
  });
 };
 try{
  const a=read(base),b=read(candidate);
  if(a.length===0)throw Error('no elements');
  for(let i=0;i<a.length;i++)for(const key of Object.keys(a[i]))if(a[i][key]!==b[i][key])
   delta.push([els[i].tagName,els[i].getAttribute('class'),key,a[i][key],b[i][key]]);
  return {elements:els.length,delta};
 }finally{sheet.remove();active.forEach((s,i)=>s.disabled=rules[i]);}
}"""

def scenario(page,row):
    row['screens']={}
    def inspect(name,p=page,viewer=False):
        result=p.evaluate(COMPARE,[sheets(args.base,viewer),sheets(ROOT,viewer)])
        row['screens'][name]=result
        print(name,result['elements'],len(result['delta']),result['delta'][:2])
    button(page,'開啟範例').wait_for()
    inspect('empty')
    data,_=sample('generic')
    page.locator('input[type=file]').first.set_input_files({'name':'generic.zip','mimeType':'application/zip','buffer':data})
    button(page,'匯入並開始編輯').wait_for()
    inspect('import')
    button(page,'匯入並開始編輯').click()
    button(page,'播放').wait_for()
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    close=button(page,'關閉提示')
    close.wait_for()
    from random import Random
    rng=Random(310071)
    points=[[rng.uniform(.1,.9),rng.uniform(.1,.9)] for _ in range(25)]
    assert page.locator('.toast').evaluate('''(n,points)=>{
        const r=n.querySelector('span').getBoundingClientRect();
        return getComputedStyle(n).pointerEvents==='none' &&
          getComputedStyle(n.querySelector('button')).pointerEvents==='auto' &&
          points.every(([x,y])=>{
            const hit=document.elementFromPoint(r.x+r.width*x,r.y+r.height*y);
            return hit && !n.contains(hit);
          });
    }''',points)
    close.click()
    close.wait_for(state='hidden')
    page.locator('.notes-toggle').click()
    inspect('editor')
    button(page,'形狀').click()
    inspect('shapes')
    page.keyboard.press('Escape')
    button(page,'匯出').click()
    inspect('export')
    page.keyboard.press('Escape')
    with page.expect_popup() as info:
        button(page,'播放').click()
    player=info.value
    player.get_by_role('button',name='P 講者模式').wait_for()
    inspect('player',player,True)
    for _ in range(9):
        player.set_viewport_size({'width':rng.randrange(980,1850),'height':rng.randrange(700,1100)})
        player.wait_for_function('''()=>{const f=document.querySelector('.current-slide iframe');
          const v=f?.closest('.canvas-viewport');
          if(!v)return false;
          const r=f.getBoundingClientRect(),s=getComputedStyle(v);
          const w=v.clientWidth-parseFloat(s.paddingLeft)-parseFloat(s.paddingRight);
          const h=v.clientHeight-parseFloat(s.paddingTop)-parseFloat(s.paddingBottom);
          const k=Math.min(w/1280,h/720);
          return Math.abs(r.width-1280*k)<2&&Math.abs(r.height-720*k)<2;
        }''')
    player.get_by_role('button',name='P 講者模式').click()
    inspect('presenter',player,True)
    player.close()
    for width in [1099,820,680,390,rng.randint(400,670),rng.randint(760,1080)]:
        page.set_viewport_size({'width':width,'height':850})
        page.wait_for_function("()=>document.querySelector('.toggle-panel[aria-controls=slide-inspector]')")
        inspect(str(width))
        button(page,'屬性與圖層').click()
        inspect(str(width)+'-inspector')
        page.keyboard.press('Escape')
    assert all(not s['delta'] for s in row['screens'].values())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('out')
    args=parser.parse_args()
    path=OUT/(args.out+'.jsonl')
    assert not path.exists()
    with sync_playwright() as p:
        assert execute(p,ROOT/'dist',True,0,'candidate',path,'styles',scenario)
