import 'fake-indexeddb/auto';
import {afterEach,expect,it,vi} from 'vitest';
import * as fc from 'fast-check';
import {fromLayout,layouts} from '../src/vendor';
import {mergeDeck,SaveConflict} from '../src/mergeDeck';
import {clone,emptyNote,type Deck} from '../src/model';
import {saveDeck,loadDeck,removeDeck,saveTalk} from '../src/storage';
import {importHtml,safeHtml} from '../src/importer';
import {waitForPrint} from '../src/printing';
import {installPlaybackControls} from '../src/presentation';
const options={seed:310071,numRuns:50};

function build(n=3):Deck{
 return {id:crypto.randomUUID(),family:'generic',schema:1,width:1280,height:720,css:'',rootStyle:'',rootAttrs:{},original:'',
  warnings:[],bodyStyle:'',bodyClass:'',updated:0,title:'0',slides:Array.from({length:n},(_,i)=>({
   id:String(i),html:'<section class="slide" data-slide-id="'+i+'">page'+i+'</section>',
   note:{...emptyNote('page'+i),id:String(i),talk:['0']},hidden:false
  }))};
}

it('generated layout sequences retain every icon and each image through placement',async()=>{
 await fc.assert(fc.property(fc.array(fc.integer({min:0,max:layouts.length-1}),{minLength:2,maxLength:8}),indexes=>{
  const ids=new Set<string>();
  const parse=(html:string)=>new DOMParser().parseFromString(html,'text/html');
  for(const i of indexes){
   const spec=layouts[i],placed=fromLayout(spec);
   const input=parse(spec.html),output=parse(safeHtml(placed.html));
   expect(ids.has(placed.id)).toBe(false);
   ids.add(placed.id);
   const count=(d:Document)=>[...d.querySelectorAll('[data-lucide]')].map(e=>e.getAttribute('data-lucide'));
   expect(count(output)).toEqual(count(input));
   expect(output.images.length).toBe(input.images.length);
   expect([...output.images].every(img=>img.src.startsWith('data:image/'))).toBe(true);
   expect(output.querySelector('section')?.dataset.slideId).toBe(placed.id);
  }
 }),{...options,numRuns:18});
},20000);

it('enumerates all field equality patterns, including divergent choices',()=>{
 const values=['0','1','2'];
 for(const title of values)for(const l of values)for(const r of values){
  const b={...build(),title},left={...b,title:l},right={...b,title:r};
  const conflict=l!==r&&l!==title&&r!==title;
  if(conflict)expect(()=>mergeDeck(b,left,right)).toThrow(SaveConflict);
  else expect(mergeDeck(b,left,right).title).toBe(l===title?r:l);
  for(const choice of ['mine','saved'] as const){
   const expected=l===r||r===title?l:l===title?r:choice==='mine'?l:r;
   expect(mergeDeck(b,left,right,choice).title).toBe(expected);
  }
 }
});

it('deletion versus edits conflicts, and a resolution keeps valid membership and independent changes',async()=>{
 await fc.assert(fc.property(fc.integer({min:2,max:12}),fc.nat(),fc.boolean(),(n,k,reverse)=>{
  const b=build(n),l=clone(b),r=clone(b),at=k%n;
  l.slides.splice(at,1);
  if(reverse)l.slides.reverse();
  r.slides[at].note.talk=['later'];
  r.slides[(at+1)%n].hidden=true;
  expect(()=>mergeDeck(b,l,r)).toThrow(SaveConflict);
  for(const choice of ['mine','saved'] as const){
   const out=mergeDeck(b,l,r,choice);
   expect(out.slides.filter(s=>s.id!==String(at)).map(s=>s.id)).toEqual(l.slides.map(s=>s.id));
   expect(out.slides.find(s=>s.id===String(at))?.note.talk).toEqual(choice==='mine'?undefined:['later']);
   expect(out.slides.find(s=>s.id===String((at+1)%n))?.hidden).toBe(true);
   expect(new Set(out.slides.map(s=>s.id)).size).toBe(out.slides.length);
   for(const s of out.slides)expect(s.id).toBe(s.note.id);
  }
 }),options);
});

it('merging two inserts at the page cap requires a choice without losing unrelated edits',async()=>{
 await fc.assert(fc.property(fc.integer({min:0,max:197}),fc.nat(),(k,j)=>{
 const b=build(199),l=clone(b),r=clone(b);
 const more=(id:string)=>({...b.slides[0],id,note:{...emptyNote(),id},html:'<section data-slide-id="'+id+'"></section>'});
 l.slides.push(more('L'));r.slides.push(more('R'));
 l.slides[k].hidden=true;r.slides[k+1].note.talk=['latest'+j];
 expect(()=>mergeDeck(b,l,r)).toThrow(SaveConflict);
 for(const pick of ['mine','saved'] as const){
  const d=mergeDeck(b,l,r,pick);
  expect(d.slides).toHaveLength(200);
  expect(d.slides.at(-1)?.id).toBe(pick==='mine'?'L':'R');
  expect(d.slides[k].hidden).toBe(true);
  expect(d.slides[k+1].note.talk).toEqual(['latest'+j]);
 }
 }),{...options,numRuns:15});
});

it('version recheck protects conflict review and removed projects',async()=>{
 await fc.assert(fc.asyncProperty(fc.nat(),fc.constantFrom('mine' as const,'saved' as const),async(k,choice)=>{
  const base=await saveDeck(build()),local={...base,title:'L'};
  const remote=await saveDeck({...base,title:'R'},base);
  await expect(saveDeck(local,base)).rejects.toThrow(SaveConflict);
  await saveTalk(base.id,String(k%3),['0'],['remote']);
  await expect(saveDeck(local,base,choice,remote.updated)).rejects.toThrow(SaveConflict);
  const fresh=(await loadDeck(base.id))!;
  const d=await saveDeck(local,base,choice,fresh.updated);
  expect(d.updated).toBeGreaterThan(fresh.updated);
  expect(d.title).toBe(choice==='mine'?'L':'R');
  expect(d.slides[k%3].note.talk).toEqual(['remote']);
  await removeDeck(base.id);
  await expect(saveDeck(local,base)).rejects.toThrow();
  expect(await loadDeck(base.id)).toBeUndefined();
 }),{...options,numRuns:20});
});

it('snapshot rebasing cannot restore old remote titles or multiline notes on undo',async()=>{
 await fc.assert(fc.property(fc.nat(),fc.boolean(),(k,reverse)=>{
  const a=build(),draft=clone(a),saved=clone(a),at=k%3;
  draft.slides[at].hidden=true;
  if(reverse)draft.slides.reverse();
  saved.slides[at].note.talk=k%2?['a','b']:['a\nb'];
  saved.title='remote';
  const merged=mergeDeck(a,draft,saved);
  const undo=mergeDeck(draft,a,merged,'saved');
  expect(undo).toEqual(saved);
 }),options);
});

it('duplicate HTML page ids and active content do not leak through import',async()=>{
 await fc.assert(fc.property(fc.integer({min:2,max:10}),fc.constantFrom('script','iframe','object','form'),(count,tag)=>{
  const raw='<html class="retain" style="--paper:#efe"><body><main id="deck">'+
   ('<section class="slide" data-slide-id="p"><h1 onclick="bad()">ok</h1><'+tag+'>bad()</'+tag+'></section>').repeat(count)+'</main></body></html>';
  const d=importHtml(raw);
  expect(d.rootAttrs.class).toBe('retain');
  expect(d.rootStyle).toContain('#efe');
  expect(new Set(d.slides.map(s=>s.id)).size).toBe(count);
  for(const s of d.slides){
   expect(safeHtml(s.html)).not.toMatch(/onclick|<(script|iframe|object|form)/);
   expect(s.html).toContain('data-slide-id="'+s.id+'"');
  }
 }),{...options,numRuns:20});
});

afterEach(()=>vi.restoreAllMocks());
it('no pipeline auto-advance, one step per action, interactive targets excluded, print is reversible',async()=>{
 const listeners:[string,EventListenerOrEventListenerObject,boolean|AddEventListenerOptions|undefined][]=[];
 const register=window.addEventListener.bind(window);
 vi.spyOn(window,'addEventListener').mockImplementation((type,fn,opts)=>{
  listeners.push([type,fn,opts]);register(type,fn,opts);
 });
 const w=window as any;
 const original=Element.prototype.getAnimations;
 Element.prototype.getAnimations=()=>[];
 try{
  await fc.assert(fc.property(fc.integer({min:1,max:10}),fc.array(fc.constantFrom('action','ignore','print','keyboard'),{minLength:4,maxLength:30}),(n,actions)=>{
   document.body.innerHTML='<div id="deck"><section class="slide" data-animate="pipeline"><button>test</button>'+
    '<div data-anim="step">step</div>'.repeat(n)+'</section></div>';
   Object.assign(w,{__csControlsInstalled:false,__lowPowerMode:true,__currentSlideIndex:0,__playSlide:undefined});
   installPlaybackControls();
   const page=document.querySelector<HTMLElement>('.slide')!;
   let step=0;
   for(const event of actions){
    if(event==='print'){
     window.dispatchEvent(new Event('beforeprint'));
     expect([...page.querySelectorAll<HTMLElement>('[data-anim]')].every(e=>e.style.opacity==='1')).toBe(true);
     window.dispatchEvent(new Event('afterprint'));
    }else if(event==='ignore')page.querySelector('button')!.click();
    else{
     if(event==='keyboard')window.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}));else page.click();
     step=Math.min(n,step+1);
    }
    expect(Number(page.dataset.csStep)).toBe(step);
    expect([...page.querySelectorAll<HTMLElement>('[data-anim]')].filter(e=>e.style.opacity==='1')).toHaveLength(step);
   }
   for(const [k,f,o] of listeners.splice(0))window.removeEventListener(k,f,o);
  }),options);
 }finally{
  for(const [k,f,o] of listeners)window.removeEventListener(k,f,o);
  Element.prototype.getAnimations=original;
  document.body.innerHTML='';
 }
});

it('print readiness is gated by every font, decoded image and both paint turns',async()=>{
 await fc.assert(fc.asyncProperty(fc.shuffledSubarray([0,1,2,3],{minLength:4}),fc.boolean(),async(order,fail)=>{
  const tasks=Array.from({length:4},()=>{
   let resolve!:()=>void;
   const promise=new Promise<void>(done=>{resolve=done;});
   return {promise,resolve};
  });
  const frames=[0,1].map(i=>({contentDocument:{readyState:'complete',fonts:{ready:tasks[i].promise},
    images:[{decode:()=>tasks[i+2].promise}],querySelectorAll:()=>[]}}));
  const dataset:Record<string,string>={},paints:FrameRequestCallback[]=[];
  const view={document:{querySelectorAll:()=>frames,documentElement:{dataset}},requestAnimationFrame:(fn:FrameRequestCallback)=>paints.push(fn)};
  const job=waitForPrint(view as unknown as Window);
  for(const i of order){
   expect(dataset.csPrintReady).toBeUndefined();
   tasks[i].resolve();await Promise.resolve();
  }
  if(fail){
   // Decode failures have a separate view and must never inherit readiness.
   const failed={document:{querySelectorAll:()=>[{contentDocument:{readyState:'complete',fonts:{ready:Promise.resolve()},images:[{decode:async()=>{throw Error('decode')}}]}}],documentElement:{dataset:{}}}};
   await expect(waitForPrint(failed as unknown as Window)).rejects.toThrow('decode');
   expect(failed.document.documentElement.dataset).toEqual({});
  }
  await vi.waitFor(()=>expect(paints).toHaveLength(1),{interval:1});
  paints.shift()!(0);
  expect(dataset.csPrintReady).toBeUndefined();
  paints.shift()!(1);
  await job;
  expect(dataset.csPrintReady).toBe('true');
 }),{...options,numRuns:25});
});
