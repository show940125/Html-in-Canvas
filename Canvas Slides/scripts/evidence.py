"""Collect the local run inventory. Only read the specified runs."""
from pathlib import Path
import json
from collections import defaultdict
from statistics import median
import hashlib
import csv
import sys

out=Path('output')
perf=out/'performance'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
lines=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines()]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory(dir):
    return {str(p.relative_to(dir)):sha(p) for p in sorted(dir.rglob('*')) if p.is_file()}
base=Path(sys.argv[1])
result=dict(matrix=read(perf/'summary.json')['result'], model=read(out/'model.json'),
            locks={'base':sha(base/'package-lock.json'),'candidate':sha(Path('package-lock.json'))},
            builds={'base':inventory(base/'dist'),'trial':inventory(out/'trial'),'candidate':inventory(Path('dist'))},
            runs={name:read(out/name/'results.json') for name in sys.argv[2:]})
for run in result['runs'].values():
    assert all(s['code']==0 for s in run.values())
rows=[r for f in ['first-base','first-candidate','paired'] for r in lines(perf/(f+'.jsonl'))]
assert len(rows)==220 and all(r['ok'] for r in rows)
assert all(len(r['switch'])==len(r['edit'])==20 for r in rows)
assert len({(r['variant'],r['case'],r['mode'],r['repeat']) for r in rows})==len(rows)
result['samples']={r['case']:dict(sha256=r['hash'],pages=r['pages'],bytes=r['bytes']) for r in rows}
result['environment']={k:rows[0][k] for k in ('chrome','os','seed')}
result['scripts']={str(p):sha(p) for dir in ['scripts','tests'] for p in sorted(Path(dir).iterdir()) if p.is_file()}
checks=lines(out/'limits.jsonl')
assert len(checks)==510 and all(r['ok'] for r in checks)
bounds=defaultdict(list)
for row in checks:
    bounds[row['name'],row['delta'],row['variant']].append(row['ms'])
with (out/'limits.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.writer(fp)
    w.writerow(['name','delta','variant','medianMs','ms1','ms2','ms3','ms4','ms5'])
    for k,t in bounds.items():
        assert len(t)==5
        w.writerow([*k,median(t),*t])
result['limits']=len(checks)
matrix=lines(perf/'final-matrix.jsonl')
assert len(matrix)==22 and all(r['ok'] and 'burstFailure' not in r for r in matrix)
assert all(r['hash']==result['samples'][r['case']]['sha256'] for r in matrix)
result['finalRows']=len(matrix)
gesture=lines(perf/'gestures3.jsonl')
assert len(gesture)==20 and all(r['ok'] for r in gesture if r['variant']=='candidate')
assert all(len(r[k])==20 for r in gesture for k in ('text','select','drag','zoom'))
result['interactionErrors']={v:sum(not r['ok'] for r in gesture if r['variant']==v) for v in ('baseline','candidate')}
for name in ['retest-html','retest-memory']:
    follow=lines(perf/(name+'.jsonl'))
    assert len(follow)==10 and all(r['ok'] for r in follow)
    assert all('burstFailure' not in r for r in follow if r['variant']=='candidate')
    result[name]=len(follow)
result['history']={}
c=read(out/'counterexamples.json')
for n in [5,50,100,200]:
    result['history'][n]=[round(median(t['ms'] for t in c['history'] if t['variant']==v and t['count']==n),4) for v in ['baseline','candidate']]
nav=[item for path in sorted((out/'navigation').glob('*.json')) for item in read(path)]
result['navigation']={'runs':len(nav),'bursts':sum(len(a['seq'])>1 for a in nav),'requests':sum(len(a['seq']) for a in nav),'mounts':sum(a['mounts'] for a in nav)}
assert result['navigation']['runs']==96
pdf=read(out/'fidelity'/'results.json')['results']
result['pdf']=[r['details'] for r in pdf if 'visually' in r['name']]
assert len(result['pdf'])==5 and max(result['pdf'])<5
result['images']=lines(perf/(sys.argv[2]+'-images.jsonl'))[0]['checks']
assert len(result['images'])==6
for test in ['styles','pointer','images','geometry']:
    records=lines(perf/(sys.argv[2]+'-'+test+'.jsonl'))
    assert records and all(r['ok'] for r in records)
    result[test+'Passed']=len(records)
result['samplesSha']={name:sha(perf/name) for name in ['first-base.jsonl','first-candidate.jsonl','paired.jsonl']}
print(result['history'],result['navigation'],result['pdf'])
(out/'evidence.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
