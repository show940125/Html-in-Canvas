import {__debug} from 'prettier';
import {format,version} from 'prettier';
import {readdirSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
const base=resolve(process.argv[2]),here=process.cwd();
const read=(root,f)=>readFileSync(join(root,f),'utf8');
const sha=s=>createHash('sha256').update(s).digest('hex');
function files(root){
 return [...readdirSync(join(root,'src'),{withFileTypes:true}).filter(x=>x.isFile()&&/\.(ts|tsx|css)$/.test(x.name)&&!x.name.endsWith('.d.ts')).map(x=>'src/'+x.name),
 'index.html','viewer.html','stage.html','public/background.js','../shared/html-in-canvas/canvas.ts'];
}
async function metrics(root){
 const totals={lines:0,bytes:0,formattedGzip:0,branches:0,repeatedWindows:0};
 const list={},seen=new Set();
 for(const file of files(root).sort()){
  const src=read(root,file);
  const formatted=await format(src,{filepath:file,printWidth:100,singleQuote:true,endOfLine:'lf'});
  const lines=formatted.split('\n').map(l=>l.trim()).filter(x=>x&&!/^(\/\/|\/\*|\* |\/?\*\/|<!--)/.test(x));
  let branches=0,repeatedWindows=0;
  if(/\.(ts|tsx|js)$/.test(file)){
   const {ast:node}=await __debug.parse(src,{filepath:file});
   function walk(n){
    if(!n||typeof n!=='object')return;
    if(['IfStatement','ConditionalExpression','SwitchCase','ForStatement','ForInStatement','ForOfStatement','WhileStatement','DoWhileStatement','CatchClause'].includes(n.type))branches++;
    for(const child of Object.values(n))walk(child);
   }
   walk(node);
  }
  for(let i=0;i+6<=lines.length;i++){
   const w=lines.slice(i,i+6).join('\n');
   if(seen.has(w))repeatedWindows++;
   seen.add(w);
  }
  const stats={lines:lines.length,bytes:Buffer.byteLength(src),formattedGzip:gzipSync(formatted).length,branches,repeatedWindows};
  list[file]={...stats,sha:sha(src)};
  for(const k in totals)totals[k]+=stats[k];
 }
 const tests=['tests','scripts'].flatMap(d=>readdirSync(join(root,d)).filter(s=>/\.test\.ts$|\.py$|measure\.mjs|limits\.mjs/.test(s)).map(f=>[d+'/'+f,read(root,d+'/'+f)]));
 return {totals,list,tests:tests.map(([f,s])=>({file:f,sha:sha(s),bytes:Buffer.byteLength(s)})),lock:sha(read(root,'package-lock.json'))};
}
const result={prettier:version,base:await metrics(base),candidate:await metrics(here)};
mkdirSync('output',{recursive:true});
writeFileSync('output/size.json',JSON.stringify(result,null,2));
console.log(result.base.totals,result.candidate.totals);
