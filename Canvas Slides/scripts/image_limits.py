"""Exercise image file validation and recovery through the actual extension inputs."""
from benchmark import sync_playwright,ROOT,OUT,button,ready,sample
from interaction import execute
from pathlib import Path
import sys

def dimensions():
    near=[]
    for x in range(3000,8001):
        for y in [23999999//x,24000000//x+1]:
            near.append((x*y-24000000,x,y))
    return [max(p for p in near if p[0]<0),(0,6000,4000),min(p for p in near if p[0]>0)]


def scenario(page,row):
    data,ids=sample('generic')
    page.set_default_timeout(45000)
    page.locator('input[type=file]').first.set_input_files({'name':'generic.zip','mimeType':'application/zip','buffer':data})
    button(page,'匯入並開始編輯').click()
    page.wait_for_function("()=>document.querySelector('[aria-label=播放]')?.disabled===false")
    frame=next(f for f in page.frames if 'stage.html' in f.url)
    ready(frame,ids[0],True)
    page.wait_for_function("()=>document.querySelector('.save-pill').dataset.phase==='saved'")
    row['checks']=[]
    for item in ['pixels','size']:
        for delta,w,h in reversed(dimensions() if item=='pixels' else [(n,16,16) for n in [-1,0,1]]):
            with page.expect_file_chooser():
                button(page,'圖片').click()
            result=page.evaluate("""async ([w,h,size])=>{
              const canvas=document.createElement('canvas');
              canvas.width=w;canvas.height=h;
              const blob=await new Promise(done=>canvas.toBlob(done,'image/png'));
              const file=new File(size?[blob,new Uint8Array(size-blob.size)]:[blob],'border.png',{type:'image/png'});
              const data=new DataTransfer();data.items.add(file);
              const picker=document.querySelector('input[accept^="image/png"]');
              picker.files=data.files;picker.dispatchEvent(new Event('change',{bubbles:true}));return file.size;
            }""",[w,h,20*1024*1024+delta if item=='size' else 0])
            node=frame.locator('img[data-cs-free=true]')
            if delta>0:
                page.locator('.toast').filter(has_text='2400' if item=='pixels' else '20 MiB').wait_for()
                assert node.count()==0
            else:
                node.wait_for(state='attached')
                assert node.evaluate('async n=>{await n.decode();return [n.naturalWidth,n.naturalHeight]}')==[w,h]
                page.wait_for_function("()=>document.querySelector('.save-pill').dataset.phase==='saved'")
                button(page,'復原 Ctrl+Z').click()
                node.wait_for(state='detached')
                page.wait_for_function("()=>document.querySelector('[aria-label=播放]').disabled===false")
            row['checks'].append([item,delta,w,h,result])
    assert page.locator('.slide-thumb').count()==5

if __name__=='__main__':
    out=OUT/(sys.argv[1]+'.jsonl')
    assert not out.exists()
    with sync_playwright() as p:
        assert execute(p,ROOT/'dist',True,0,'candidate',out,'image-limits',scenario)
