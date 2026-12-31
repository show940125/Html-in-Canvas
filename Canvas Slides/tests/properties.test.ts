import 'fake-indexeddb/auto';
import {describe,expect,it} from 'vitest';
import * as fc from 'fast-check';
import {clone,duplicateSlide,emptyNote,History,type Deck} from '../src/model';
import {mergeDeck,playbackStart,SaveConflict} from '../src/mergeDeck';
import {importHtml,mergeAssets,readZip,sanitizeDeck,safeHtml,safePath} from '../src/importer';
import {exportHtml,projectZip} from '../src/exporter';
import {exportPrintHtml} from '../src/printing';
import {saveDeck,saveTalk,loadDeck} from '../src/storage';

const options={seed:310071,numRuns:100};
const unicode=fc.array(fc.constantFrom('日','a','é','🍊','Z','ㄓ','0'),{minLength:1,maxLength:10}).map(a=>a.join(''));
const masks=fc.array(fc.boolean(),{minLength:1,maxLength:16});
function deck(mask:boolean[]):Deck{
 return {id:crypto.randomUUID(),family:'generic',schema:1,width:1280,height:720,css:'',rootStyle:'',rootAttrs:{},original:'',
  warnings:[],bodyStyle:'',bodyClass:'',updated:0,title:'demo',slides:mask.map((hidden,i)=>({
   id:'s'+i,html:'<section class="slide" data-slide-id="s'+i+'"><h1>page-'+i+'!</h1></section>',
   note:{...emptyNote('n'+i),id:'s'+i,talk:['note'+i]},hidden
  }))};
}

describe('Generated regressions (seed 310071)',()=>{
 it('copy assigns independent slide, object and note identity',async()=>{
  await fc.assert(fc.property(unicode,title=>{
   const s=deck([false]).slides[0];
   s.note.title=title;
   s.html=s.html.replace('<h1>','<h1 data-cs-id="o1">');
   const copy=duplicateSlide(s);
   expect(copy.id).not.toBe(s.id);
   expect(copy.note.id).toBe(copy.id);
   expect(copy.html).toContain('data-slide-id="'+copy.id+'"');
   expect(copy.html).not.toContain('data-cs-id="o1"');
   copy.note.talk.push('other');
   expect(s.note.talk).toEqual(['note0']);
  }),options);
 });
 it('independent edits merge symmetrically, conflicting fields keep both versions',async()=>{
  await fc.assert(fc.property(masks,unicode,unicode,(mask,title,talk)=>{
   const base=deck(mask),local=clone(base),remote=clone(base);
   local.slides.reverse();
   local.title=title;
   remote.slides[0].note.talk=[talk];
   const result=mergeDeck(base,local,remote);
   expect(result).toEqual(mergeDeck(base,remote,local));
   expect(result.slides.at(-1)?.note.talk).toEqual([talk]);
   expect(result.slides.map(s=>s.id)).toEqual(local.slides.map(s=>s.id));
   remote.title=title+'!';
   expect(()=>mergeDeck(base,local,remote)).toThrow(SaveConflict);
   expect(mergeDeck(base,local,remote,'saved').title).toBe(remote.title);
   expect(mergeDeck(base,local,remote,'mine').title).toBe(title);
  }),options);
 });
 it('presenter updates never restore a stale title or create an absent slide',async()=>{
  await fc.assert(fc.asyncProperty(unicode,unicode,fc.boolean(),async(title,note,first)=>{
   const base=await saveDeck(deck([false]));
   const editor=()=>saveDeck({...base,title},base);
   const presenter=()=>saveTalk(base.id,'s0',['note0'],[note]);
   await Promise.all(first?[editor(),presenter()]:[presenter(),editor()]);
   const saved=await loadDeck(base.id);
   expect(saved?.title).toBe(title);
   expect(saved?.slides[0].note.talk).toEqual([note]);
   await expect(saveTalk(base.id,'missing',[],[note])).rejects.toThrow();
   expect(await loadDeck(base.id)).toEqual(saved);
  }),{...options,numRuns:30});
 });
 it('history matches an independent cursor, including eviction and divergent redo',async()=>{
  await fc.assert(fc.property(fc.array(fc.integer({min:0,max:6}),{minLength:80,maxLength:180}),actions=>{
   const h=new History();
   let current=deck([false]),cursor=0;
   const timeline=[current.title];
   actions.forEach((action,step)=>{
    if(action<5){
     h.push(current);
     current={...current,title:String(step)};
     timeline.splice(cursor+1,Infinity,current.title);
     if(timeline.length>61)timeline.shift();
     cursor=timeline.length-1;
    }else if(action===5){
     current=h.undo(current)??current;
     cursor=Math.max(0,cursor-1);
    }else{
     current=h.redo(current)??current;
     cursor=Math.min(timeline.length-1,cursor+1);
    }
    if(current.title!==timeline[cursor])throw Error('history diverged at '+step);
   });
  }),options);
 });
 it('hidden pages skip forward, then backward; backups keep all pages',async()=>{
  await fc.assert(fc.property(masks,fc.nat(),(mask,n)=>{
   const d=deck(mask),at=n%mask.length;
   const visible=d.slides.filter(s=>!s.hidden);
   const expected=visible.find(s=>d.slides.indexOf(s)>=at)??visible.at(-1);
   expect(playbackStart(d,d.slides[at].id)).toBe(expected?.id);
   const zip=readZip(projectZip(d));
   expect(JSON.parse(new TextDecoder().decode(zip['project.json']))).toEqual(d);
   if(!visible.length){
    expect(zip['presentation.html']).toBeUndefined();
    expect(()=>exportPrintHtml(d)).toThrow();
   }else{
    const html=exportHtml(d);
    const doc=new DOMParser().parseFromString(exportPrintHtml(d),'text/html');
    const frames=Array.from(doc.querySelectorAll('iframe'));
    expect(frames).toHaveLength(visible.length);
    visible.forEach((s,i)=>expect(frames[i].srcdoc).toContain(s.html));
    d.slides.forEach(s=>expect(html.includes(s.html)).toBe(!s.hidden));
   }
  }),{...options,numRuns:35});
 });
 it('supplemental files resolve relative to the entry; conflicting paths fail atomically',async()=>{
  await fc.assert(fc.property(unicode,fc.integer({min:0,max:254}),(folder,n)=>{
   const added=new Map([['images/fruit.png',Uint8Array.of(n)]]);
   const path=folder+'/index.html';
   const files=mergeAssets(new Map(),added,path);
   const html='<section class="slide"><img src="images/fruit.png"></section>';
   expect(importHtml(html,files,path).slides[0].html).toContain('data:image/png;base64,');
   expect(()=>mergeAssets(files,new Map([['images/fruit.png',Uint8Array.of(n+1)]]),path)).toThrow();
   expect(files.get(folder+'/images/fruit.png')?.[0]).toBe(n);
   expect(()=>safePath('../'+folder)).toThrow();
   expect(()=>importHtml(html,files,path,'[')).toThrow();
  }),{...options,numRuns:35});
 });
 it('declared family and theme survive import, sanitizing and print generation',async()=>{
  await fc.assert(fc.property(fc.constantFrom('swiss','magazine'),unicode,fc.boolean(),(family,label,dark)=>{
   const html='<html data-family="'+family+'" data-theme="forest-ink"><style>:root{--accent-on:white}</style><section class="slide '+(dark?'dark':'light')+'" data-cs-background="solid" style="background:#2a543b"><h1>'+label+'</h1><script>throw 7</script><img onerror="bad()"></section></html>';
   const d=importHtml(html);
   expect(d.family).toBe(family);
   expect(sanitizeDeck(d).slides[0].html).toEqual(d.slides[0].html);
   expect(safeHtml(d.slides[0].html)).not.toMatch(/onerror|<script/i);
   const printed=new DOMParser().parseFromString(exportPrintHtml(d),'text/html');
   const inner=printed.querySelector('iframe')!.srcdoc;
   expect(inner).toContain('forest-ink');
   expect(inner).toContain('#2a543b');
   expect(inner).toContain(label);
  }),{...options,numRuns:40});
 });
});
