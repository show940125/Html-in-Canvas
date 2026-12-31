// Boundary verification runs separately from the latency tests. Run with --expose-gc.
import {buildSync} from 'esbuild';
import {createRequire} from 'node:module';
import {readFileSync,appendFileSync,mkdirSync,existsSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {zipSync,strToU8} from 'fflate';
import {JSDOM} from 'jsdom';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const base=resolve(process.argv[2]), out=resolve(process.argv[3]||'output/limits.jsonl');
assert(!existsSync(out),'Use a new result file');
mkdirSync(resolve('output'),{recursive:true});
const {window}=new JSDOM('');
for(const key of ['window','document','DOMParser','Element','Node','HTMLElement','HTMLImageElement','NodeFilter'])globalThis[key]=window[key];
function load(root){
 const file=join(root,'src','importer.ts');
 const code=buildSync({entryPoints:[file],platform:'node',bundle:true,format:'cjs',write:false,packages:'external'}).outputFiles[0].text;
 const module={exports:{}};
 new Function('module','exports','require',code)(module,module.exports,createRequire(file));
 const source=readFileSync(join(root,'src','main.tsx'),'utf8');
 // Isolate the actual two image-policy guards. Decoder/chooser are tested in Chrome.
 const guards=source.split('\n').filter(x=>x.includes('file.size>20*')||x.includes('if(pixels>24_')).join('\n');
 assert.equal(guards.split('\n').length,2);
 return {...module.exports,image:new Function('file','pixels',guards)};
}
const builds={baseline:load(base),candidate:load(process.cwd())};
const MiB=1024**2, max=250*MiB, limit=16*MiB;
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
let failed=0;
async function check(name,delta,invoke,re,metadata={}){
 const variants=Object.keys(builds);
 if(round%2)variants.reverse();
 for(const variant of variants){
  global.gc?.();
  const api=builds[variant], start=performance.now();
  let error='';
  try{await invoke(api);}catch(e){error=String(e.message);}
  const ms=performance.now()-start;
  const ok=delta>0?re.test(error):!error;
  if(!ok){console.log(name,delta,variant,error);failed++;}
  appendFileSync(out,JSON.stringify({round,variant,name,delta,ms,error,ok,...metadata})+'\n');
 }
}
let round;
const seedDeck=builds.baseline.importHtml('<section class="slide" data-slide-id="start">old</section>');
for(round=0;round<Number(process.argv[4]||5);round++){
 for(const delta of [-1,0,1]){
  const count=200+delta;
  const original='<section class="slide">Test</section>'.repeat(count);
  await check('pages',delta,a=>assert.equal(a.importHtml(original).slides.length,count),/200/);
  const project={...seedDeck,slides:Array.from({length:count},(_,i)=>({...seedDeck.slides[0],id:'id'+i,html:'<section class="slide" data-slide-id="id'+i+'">'+i+'</section>'}))};
  const old=new File([zipSync({'project.json':strToU8(JSON.stringify(project))})],'old.zip');
  await check('v1-project',delta,async a=>assert.equal((await a.readFiles([old])).deck.slides.length,count),/無效/);
  for(const char of ['A','中','🍊']){
   const head='<section class="slide">End</section><!--', tail='-->';
   const n=limit+delta-head.length-tail.length;
   const source=head+char.repeat(Math.floor(n/char.length))+'x'.repeat(n%char.length)+tail;
   assert.equal(source.length,limit+delta);
   const bytes=strToU8(source),meta={hash:hash(bytes),bytes:bytes.length,units:source.length};
   const file=new File([bytes],'index.html');
   const zip=new File([zipSync({'dir/index.html':bytes},{level:1})],'file.zip');
   for(const [kind,f] of [['paste',null],['file',file],['zip',zip]]){
    await check(kind+'-'+char,delta,async a=>{
     const read=f?await a.readFiles([f]):{source};
     assert.equal(read.source,source);
     const deck=a.importHtml(read.source,read.files,read.entry);
     assert.equal(deck.slides.length,1);
     assert.equal(deck.original.length,source.length);
    },/16 MiB|16,777,216|16 MB/,meta);
   }
  }
  const zeros=new Uint8Array(64*MiB+1);
  const single=zipSync({'image.bin':zeros.subarray(0,64*MiB+delta)},{level:1});
  await check('zip-entry',delta,a=>assert.equal(a.readZip(single)['image.bin'].length,64*MiB+delta),/ZIP 解壓/);
  const part=zeros.subarray(0,64*MiB),end=zeros.subarray(0,58*MiB+delta);
  const total=zipSync({a:part,b:part,c:part,d:end},{level:1});
  await check('zip-expanded',delta,a=>assert.equal(Object.values(a.readZip(total)).reduce((n,b)=>n+b.length,0),max+delta),/ZIP 解壓/);
  const input=[part,part,part,end].map((bytes,i)=>new File([bytes],'part'+i));
  await check('folder',delta,async a=>assert.equal((await a.readAssets(input)).size,4),/匯入總量/);
  const existing=new Map([['a',part],['b',part.slice()],['c',part.slice()]]);
  await check('supplement',delta,a=>assert.equal(a.mergeAssets(existing,new Map([['d',end]]),'index.html').size,4),/250 MiB/);
  assert.equal(existing.size,3);
  await check('image-bytes',delta,a=>a.image({type:'image/png',size:20*MiB+delta},1),/20 MiB/);
  await check('image-pixels',delta,a=>a.image({type:'image/png',size:1024},24000000+delta),/2400/);
  console.log({round,delta,failed});
 }
}
if(failed)process.exitCode=1;
