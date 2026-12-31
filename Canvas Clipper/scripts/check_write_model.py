"""Bounded safety model for the two-project optimistic editor.

A committed version is a count of *user* edits. Captures are tracked separately.
Broadcast notifications eventually cause a new read. Liveness is not asserted.
This model assumes each indexedDB transaction is atomic, and the reducer of a
local edit preserves unrelated capture data. The real reducers and hooks have
separate tests. A negative control replays an unsafe stale read.
"""
import argparse, json
from typing import NamedTuple

class State(NamedTuple):
    active:int=0
    stored:tuple=(0,0)
    shown:tuple=(0,0)
    incoming:tuple=(0,0)
    queue:tuple=()
    batch:int=0
    failed:bool=False
    read:tuple=()
    epoch:int=0
    acknowledged:bool=True

def inc(t,i,delta=1):
    return tuple(x+(delta if j==i else 0) for j,x in enumerate(t))

def successors(s, mutant):
    a=s.active
    if len(s.queue)<2:
        yield 'edit',s._replace(shown=inc(s.shown,a),queue=s.queue+(a,),
                                 epoch=s.epoch+1,acknowledged=False,failed=False)
    # The workspace defers the actual snapshot read until the queue is empty.
    if not s.read and not s.queue:
        yield 'load',s._replace(read=(a,s.stored[a],s.epoch))
    if s.read:
        target,version,epoch=s.read
        shown=s.shown
        if mutant or (a==target and not s.queue and epoch==s.epoch):
            shown=tuple(version if i==target else n for i,n in enumerate(shown))
        yield 'read completes',s._replace(shown=shown,read=())
    if not s.queue:
        yield 'switch',s._replace(active=1-a,read=())
    if s.queue and not s.batch:
        yield 'retry' if s.failed else 'begin',s._replace(batch=len(s.queue),failed=False)
    if s.batch:
        yield 'reject',s._replace(batch=0,failed=True,acknowledged=False)
        yield 'commit',s._replace(batch=0,stored=inc(s.stored,s.queue[0],s.batch),
            queue=s.queue[s.batch:],acknowledged=len(s.queue)==s.batch)
    for i in [0,1]:
        if s.incoming[i]<1:
            yield 'capture '+str(i),s._replace(incoming=inc(s.incoming,i))

def check(depth,mutant=False):
    seen={State()}
    current={State():[]}
    edges=0
    for level in range(depth):
        following={}
        for source,trace in current.items():
            for action,s in successors(source,mutant):
                edges+=1
                valid=(all(s.shown[i]==s.stored[i]+s.queue.count(i) for i in [0,1])
                       and (not s.acknowledged or (not s.queue and not s.failed))
                       and (not s.failed or bool(s.queue))
                       and all(x==s.active for x in s.queue)
                       and (action!='commit' or s.incoming==source.incoming))
                if not valid:
                    return dict(counterexample=trace+[action],state=s._asdict(),edges=edges)
                if s not in seen:
                    seen.add(s)
                    following[s]=trace+[action]
        current=following
    return dict(states=len(seen),edges=edges,depth=depth,queueLimit=2,projects=2,
                capturesPerProject=1,pruning='identical states at same or smaller depth')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--depth',type=int,default=12)
    args=parser.parse_args()
    control=check(args.depth,True)
    result=check(args.depth)
    print(json.dumps(dict(model=result,stale_read_control=control),indent=2))
    if 'counterexample' in result or 'counterexample' not in control:raise SystemExit(1)
