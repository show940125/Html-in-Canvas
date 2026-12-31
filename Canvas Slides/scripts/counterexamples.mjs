// Differential probes. Only import checked-in model functions, never imported slide scripts.
import {buildSync} from 'esbuild';
import {join,resolve} from 'node:path';
import {writeFileSync,mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
function load(root,file){
 const code=buildSync({entryPoints:[join(root,'src',file+'.ts')],platform:'node',bundle:true,format:'cjs',write:false}).outputFiles[0].text;
 const module={exports:{}};
 new Function('module','exports',code)(module,module.exports);
 return module.exports;
}
const roots=[resolve(process.argv[2]),process.cwd()];
const models=roots.map(r=>load(r,'model')),merges=roots.map(r=>load(r,'mergeDeck'));
function run(i){
 const {duplicateSlide,emptyNote}=models[i],{mergeDeck}=merges[i];
 const page=id=>({id,html:'<section class="slide" data-slide-id="'+id+'">日</section>',note:{...emptyNote('日'),id},hidden:false});
 const b={title:'a',id:'a',rootAttrs:{},updated:0,slides:Array.from({length:199},(_,k)=>page(String(k)))};
 const c=duplicateSlide(b.slides[0]);
 const left=structuredClone(b),right=structuredClone(b);
 left.slides.push(page('left'));right.slides.push(page('right'));
 left.slides[0].hidden=true;right.slides[1].note.talk=['talk'];
 assert.throws(()=>mergeDeck(b,left,right),/另一個分頁/);
 const local=mergeDeck(b,left,right,'mine'),saved=mergeDeck(b,left,right,'saved');
 return {copyNote:c.id===c.note.id,capacityLocal:local.slides[1].note.talk[0]==='talk',capacitySaved:saved.slides[0].hidden};
}
const baseline=run(0),candidate=run(1);
assert(Object.values(baseline).every(v=>v===false));
assert(Object.values(candidate).every(Boolean));
// Diagnostic only. Isolate immutable snapshot costs from React, IDB and browser scheduling.
const history=[];
for(const count of [5,50,100,200]){
 const deck={title:'',slides:Array.from({length:count},(_,i)=>({id:String(i),html:'a'.repeat(4096),hidden:false,note:{title:'one',talk:['a','b']}}))};
 for(let repeat=0;repeat<5;repeat++){
  for(const i of repeat%2?[1,0]:[0,1]){
   const h=new models[i].History();
   global.gc?.();
   const before=process.memoryUsage().heapUsed,start=performance.now();
   for(let n=0;n<100;n++)h.push({...deck,title:String(n)});
   const elapsed=performance.now()-start;
   const heap=process.memoryUsage().heapUsed-before;
   assert.equal(h.past.length,60);
   assert.equal(h.undo(deck).title,'99');
   history.push({count,repeat,variant:i?'candidate':'baseline',ms:elapsed,heap});
  }
 }
}
mkdirSync('output',{recursive:true});
writeFileSync('output/counterexamples.json',JSON.stringify({baseline,candidate,history},null,2));
console.log({baseline,candidate});
