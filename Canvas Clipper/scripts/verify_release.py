"""Run the release gate serially; preserve logs and exact built-file hashes."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,os,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];version=json.loads((ROOT/'package.json').read_text(encoding='utf8'))['version']
OUT=ROOT/'output'/('v'+''.join(version.split('.')[:2]));LOG=OUT/'verification';LOG.mkdir(parents=True,exist_ok=True)
steps=[]
def run(name,args):
 print('\nVERIFY '+name,flush=True)
 with (LOG/(name+'.log')).open('w',encoding='utf-8') as log:
  process=subprocess.Popen(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
  for line in process.stdout:log.write(line);print(line,end='',flush=True)
  code=process.wait()
 steps.append(dict(name=name,passed=code==0,exitCode=code));write()
 if code:raise SystemExit(code)
def write():
 (OUT/'verification.json').write_text(json.dumps(dict(version=version,separate=['extension_acceptance.py --live'],manual=['native origin consent','native IME','screen reader'],verifiedAt=datetime.now(timezone(timedelta(hours=8))).isoformat(),steps=steps),ensure_ascii=False,indent=2),encoding='utf-8')
npm=['cmd.exe','/c','npm'] if os.name=='nt' else ['npm']
run('check',npm+['run','check'])
run('unit',npm+['test','--','--reporter=json','--outputFile='+str(OUT/'unit-tests.json')])
run('build',npm+['run','build'])
manifest=json.loads((ROOT/'dist/manifest.json').read_text(encoding='utf8'))
if manifest['version']!=version:raise SystemExit('manifest and package version mismatch')
for name in ['workbench_acceptance','workflow_acceptance','v04_acceptance','mv3_roundtrip','mv3_properties','v03_acceptance','v03_deep_acceptance','compatibility_acceptance','examples_acceptance','migration_acceptance','extension_acceptance','image_permission_acceptance','workload_acceptance']:
 run(name,[sys.executable,str(ROOT/'scripts'/(name+'.py'))])
hashes={p.relative_to(ROOT/'dist').as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'dist').rglob('*')) if p.is_file()}
(OUT/'build-hashes.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
run('package', [sys.executable,str(ROOT/'scripts/package_release.py')])
print('AUTOMATED CHECKS PASSED. See verification.json for manual checks.',flush=True)
