"""Summarize recorded workload, excluding declared warmup trials. Pure Python."""
from pathlib import Path
import json, statistics, sys, math
from collections import defaultdict

def percentile(data,p):
    return sorted(data)[max(0,math.ceil(len(data)*p)-1)]
def summary(data):
    return dict(n=len(data),median=round(statistics.median(data),2),
                p95=round(percentile(data,.95),2) if len(data)>=20 else None,
                min=round(min(data),2),max=round(max(data),2))

def summarize(path):
    rows=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
    groups=defaultdict(list)
    for row in rows:
        if row['warmup']:continue
        condition=f"{row['n']}-"+('dense' if row['dense'] else 'sparse') if row['n'] else 'book'
        groups[condition,row['build']].append(row)
    results={}
    for (kind,v),runs in groups.items():
        entry=results.setdefault(kind,{})[v]={'rounds':len(runs)}
        for name in ['loadMs','bookMs','feedbackMs','savedMs','reopenMs','heapBytes']:
            if all(r.get(name)!=None for r in runs):
                entry[name]=summary([r[name] for r in runs])
        if kind!='book':
            for key in ['samples','oldest']:
                entry[key]=summary([s for r in runs for s in r[key]])
            entry['moves']=sum(r['moves'] for r in runs)
            entry['fps']=summary([(len(r['paints'])-1)*1000/(r['paints'][-1]-r['paints'][0]) for r in runs if len(r['paints'])>1])
            entry['roundP95']=[round(percentile(r['samples'],.95),2) for r in runs]
        else:
            entry['roundBookMs']=[round(r['bookMs'],2) for r in runs]
    for kind,versions in results.items():
        metric='bookMs' if kind=='book' else 'samples'
        print(kind,[(v,d[metric]['n'],d[metric]['median'],d[metric]['p95']) for v,d in versions.items()])
        for left,right in [('A','B'),('B','C'),('A','C')]:
            if left in versions and right in versions:
                versions[left+'-'+right]=round(versions[left][metric]['median']/versions[right][metric]['median'],3)
    path.with_name('summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':summarize(Path(sys.argv[1]))
