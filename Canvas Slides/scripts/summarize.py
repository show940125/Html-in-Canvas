"""Summarize matched sessions, keeping failed operations and missing cells visible."""
import argparse
from pathlib import Path
import json
from statistics import median
from math import ceil,sqrt
from collections import defaultdict
from random import Random
import csv

def quantile(values,p):
    return sorted(values)[max(0,ceil(len(values)*p)-1)] if values else None


def rate(fail,n):
    if not n:
        return None
    z=1.96
    p=fail/n
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*sqrt((p*(1-p)+z*z/(4*n))/n)/(1+z*z/n)
    return [fail,n,0 if not fail else max(0,center-half),1 if fail==n else min(1,center+half)]


def group(rows):
    return {r['repeat']:r for r in rows}


def series(row,key):
    v=row.get(key)
    return v if isinstance(v,list) else [] if v is None else [v]


def summarize(rows,keys):
    cells=defaultdict(lambda:defaultdict(list))
    for row in rows:
        cells[(row['mode'],row['case'])][row['variant']].append(row)
    table=[]
    rng=Random(310071)
    for (mode,case),entries in cells.items():
        a,b=group(entries['baseline']),group(entries['candidate'])
        assert len(a)==len(entries['baseline']) and len(b)==len(entries['candidate'])
        assert a.keys()==b.keys() and a,(mode,case,a.keys(),b.keys())
        for i in a:
            for field in ['hash','seed','chrome','os','pages','bytes']:
                assert a[i].get(field)==b[i].get(field),(mode,case,i,field)
        ids=sorted(a)
        for key in keys:
            pairs=[(series(a[i],key),series(b[i],key)) for i in ids]
            pairs=[(l,r) for l,r in pairs if l and r and len(l)==len(r)]
            if not pairs:
                continue
            x,y=([v for pair in pairs for v in pair[k]] for k in [0,1])
            assert len(x)==len(y)
            # Paired bootstrap on independent session medians. Keep clusters intact.
            ratios=[]
            medians=[(median(l),median(r)) for l,r in pairs]
            if len(pairs)>=5 and all(l>0 and r>0 for l,r in medians):
                for _ in range(2000):
                    subset=rng.choices(medians,k=len(pairs))
                    l,r=map(median,zip(*subset))
                    if r>0:
                        ratios.append(l/r)
            lo,hi=quantile(ratios,.025),quantile(ratios,.975)
            row=dict(mode=mode,case=case,metric=key,sessions=len(pairs),n=len(x),
                     base=median(x),candidate=median(y),speed=median(x)/median(y) if median(y)>0 else None,
                     base95=quantile(x,.95) if len(x)>=100 else None,candidate95=quantile(y,.95) if len(y)>=100 else None,
                     low=lo,high=hi,raw_pair_medians=medians)
            table.append(row)
    return table


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('files',type=Path,nargs='+')
    parser.add_argument('--out',default='summary')
    args=parser.parse_args()
    rows=[json.loads(line) for path in args.files for line in path.read_text(encoding='utf8').splitlines() if line]
    for row in rows:
        if 'frames' in row:
            row.update(maxGap=row['frames']['max'],slowFrames=row['frames']['slow'],longTasks=len(row['frames']['long']))
    table=summarize(rows,('open','inspect','import','importSaved','switch','edit','titleInput','save','undo','redo','play',
                          'zipStart','zip','htmlStart','html','pngStart','png','printReady','pdf','heap','rssPeak','rssGrowth',
                          'maxGap','slowFrames','longTasks','text','zoom','drag','select','transaction','reopen'))
    out=args.files[0].parent/args.out
    with out.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    result={}
    for v in ['baseline','candidate']:
        group_rows=[r for r in rows if r['variant']==v]
        attempts=[r for r in group_rows if 'last' in r]
        result[v]={'failed':rate(sum(not r['ok'] for r in group_rows),len(group_rows)),
                   'burstFailed':rate(sum('burstFailure' in r for r in attempts),len(attempts)),
                   'burstMs':median([r['burst'] for r in attempts if 'burst' in r]) if any('burst' in r for r in attempts) else None}
    print(result)
    for t in table:
        if t['metric'] in ('switch','text','drag','zoom') and t['case'] in ('generic','vitamin','200-unique','200-text'):
            print(t['mode'],t['case'],t['metric'],*[round(t[k] or 0,2) for k in ['base','candidate','speed','low','high','base95','candidate95']])
    print('slower cells (>10%, 95% CI below 1):',[(t['mode'],t['case'],t['metric'],round(t['speed'],2)) for t in table if t['high'] and t['high']<1 and t['speed'] is not None and t['speed']<.9])
    out.with_suffix('.json').write_text(json.dumps(dict(result=result,table=table),indent=2),encoding='utf8')
