"""Finite safety checks. Equal states reached earlier subsume all shorter suffixes."""
from typing import NamedTuple
from pathlib import Path
import json

PAGES = range(3)
DEPTH = 6


def explore(start, successors):
    reached = {start: ()}
    frontier = [start]
    edges = 0
    counts = []
    for depth in range(DEPTH):
        new = []
        for state in frontier:
            try:
                for label, successor in successors(state):
                    edges += 1
                    if successor not in reached:
                        reached[successor] = reached[state]+(label,)
                        new.append(successor)
            except AssertionError as error:
                raise AssertionError((reached[state], state, error)) from error
        counts.append(len(new))
        frontier = new
    return dict(states=len(reached), transitions=edges, new_at_depth=counts)


class Stage(NamedTuple):
    active: int = 0
    ready: bool = True
    pending: int = -1
    requested: int = 0
    loads: tuple = (0,)
    dirty: bool = False
    committed: int = 0
    accepted: int = 0
    hidden: int = 0


def navigation(s):
    idle = s.pending < 0 and s.ready
    assert not idle or s.active == s.requested == s.loads[-1]
    assert s.committed + int(s.dirty) == s.accepted
    assert s.ready or not s.dirty
    for i in PAGES:
        yield f'choose{i}', s._replace(pending=i, requested=i)
    if idle and not s.dirty:
        yield 'edit', s._replace(dirty=True, accepted=s.accepted+1)
    if s.pending >= 0:
        dest = s.pending
        n = s._replace(pending=-1, dirty=False, committed=s.accepted, active=dest)
        if dest != s.active:
            n = n._replace(ready=False, loads=s.loads+(dest,))
        assert n.active == s.requested and n.committed == s.accepted
        yield 'flushOK', n
        yield 'flushError', s._replace(pending=-1, requested=s.active)
    for generation, page in enumerate(s.loads):
        valid = generation == len(s.loads)-1 and page == s.active
        n = s._replace(ready=True) if valid else s
        if not valid:
            assert n == s
        yield f'ack({generation},{page})', n
    if not s.ready:
        yield 'fail/retry', s._replace(loads=s.loads+(s.active,))
    action = s._replace(hidden=s.hidden ^ (1 << s.active)) if idle else s
    assert idle or action == s
    yield 'change visibility', action


# Fields are title, note0, note1, note2. Value 0 = initial, 1 and 2 are
# independent tab-local values. DB writes are serialized transactions.
class Tab(NamedTuple):
    base: tuple = (0,0,0,0)
    mine: tuple = (0,0,0,0)
    review: int = -1


class Store(NamedTuple):
    version: int = 0
    data: tuple = (0,0,0,0)
    tabs: tuple = (Tab(),Tab())


def storage(s):
    for i,tab in enumerate(s.tabs):
        def update(t, db=s.data, v=s.version):
            return Store(v, db, (t,s.tabs[1]) if not i else (s.tabs[0],t))
        for j in range(4):
            value = list(tab.mine)
            value[j] = i+1 if value[j] != i+1 else 0
            yield f'edit{i}.{j}', update(tab._replace(mine=tuple(value)))
        yield f'refresh{i}', update(Tab(s.data,s.data))
        yield f'abort{i}', s
        fields = list(zip(tab.base,tab.mine,s.data))
        conflict = {j for j,f in enumerate(fields) if len(set(f)) == 3}
        for resolution in ('none','mine','saved'):
            if resolution!='none' and tab.review<0:
                continue
            stale = resolution!='none' and tab.review != s.version
            if stale or (resolution=='none' and conflict):
                n=update(tab._replace(review=s.version))
                assert n.data == s.data and n.version == s.version and n.tabs[i].mine == tab.mine
            else:
                merged=tuple(r if l==b or (j in conflict and resolution=='saved') else l
                             for j,(b,l,r) in enumerate(fields))
                n=update(Tab(merged,merged), merged,s.version+1)
                assert n.version>s.version
                for j,(b,l,r) in enumerate(fields):
                    assert merged[j] == (l if r==b or l==r else r if l==b else {'saved':r,'mine':l}[resolution])
            yield f'write{i}:{resolution}',n


def history(state):
    order,past,future,talk=state
    assert len(order)==len(set(order)) and 1<=len(order)<=3
    for i in PAGES:
        # Presenter updates belong to IDs, independent of array position.
        if i in order:
            yield f'talk{i}',(order,past,future,talk ^ (1<<i))
        if i in order and len(order)==1:
            continue
        new=tuple(j for j in order if j!=i) if i in order else order+(i,)
        yield f'toggle{i}',(new,(past+(order,))[-60:],(),talk)
    yield 'reverse',(order[::-1],(past+(order,))[-60:],(),talk)
    if past:
        prev=(past[-1],past[:-1],future+(order,),talk)
        assert (prev[2][-1],prev[1]+(prev[0],),prev[2][:-1],prev[3])==state
        yield 'undo',prev
    if future:
        yield 'redo',(future[-1],past+(order,),future[:-1],talk)


if __name__=='__main__':
    assert __debug__, 'Assertions are required'
    result={'depth':DEPTH,'pages':3,'tabs':2,
            'navigation':explore(Stage(),navigation),
            'storage':explore(Store(),storage),
            'history':explore(((0,1,2),(),(),0),history)}
    print(result)
    Path('output').mkdir(exist_ok=True)
    Path('output/model.json').write_text(json.dumps(result,indent=2),encoding='utf8')
