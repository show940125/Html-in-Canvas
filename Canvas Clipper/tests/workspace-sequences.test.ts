import {act, createElement} from 'react';
import {createRoot} from 'react-dom/client';
import {expect,it,vi} from 'vitest';
import {createClip,newProject,type Project} from '../src/model';
import {useWorkspace,type ProjectEdit} from '../src/useWorkspace';
import * as db from '../src/storage';

vi.mock('../src/storage',()=>({
  currentProject:vi.fn(),getProject:vi.fn(),setCurrent:vi.fn(),listProjects:vi.fn(),
  watchProjects:vi.fn(),updateProject:vi.fn()
}));

it('002/003: stale loads, failed saves, retry, cross-project switching and 20-entry undo', async()=>{
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);
  const a=newProject('A'),b=newProject('B');
  const saved=new Map([[a.id,a],[b.id,b]]);
  const root=createRoot(document.createElement('div'));
  let workspace!:ReturnType<typeof useWorkspace>,notify!:()=>void;
  let fail=false;
  function App(){workspace=useWorkspace();return null;}
  vi.mocked(db.watchProjects).mockImplementation(fn=>{notify=fn;return ()=>{};});
  vi.mocked(db.currentProject).mockResolvedValue(a);
  vi.mocked(db.listProjects).mockImplementation(async()=>[...saved.values()]);
  vi.mocked(db.getProject).mockImplementation(async id=>saved.get(id));
  vi.mocked(db.updateProject).mockImplementation(async(id,edit)=>{
    if(fail)throw Error('storage unavailable');
    const next=edit(saved.get(id)!);
    saved.set(id,next);
    return next;
  });
  async function commit(edit:ProjectEdit,record=false){
    await act(async()=>{workspace.commit(edit,record);await workspace.flush();});
  }
  try{
    await act(async()=>root.render(createElement(App)));
    expect(workspace.project?.id).toBe(a.id);
    let release!:(p:Project)=>void;
    const stale=new Promise<Project>(r=>{release=r;});
    vi.mocked(db.getProject).mockReturnValueOnce(stale);
    await act(async()=>{notify();});
    await commit(p=>({...p,title:'latest'}));
    await act(async()=>{release(a);});
    expect(workspace.project?.title).toBe('latest');
    fail=true;
    await commit(p=>({...p,title:'retry'}));
    expect(workspace.saving).toBe('error');
    expect(saved.get(a.id)?.title).toBe('latest');
    await act(async()=>{await expect(workspace.switchProject(b.id)).rejects.toThrow();});
    expect(workspace.project?.title).toBe('retry');
    fail=false;
    const card=createClip({kind:'manual',title:'external',url:'',text:'外部擷取',capturedAt:new Date().toISOString()},0);
    saved.set(a.id,{...saved.get(a.id)!,cards:[card]});
    await act(async()=>{notify();await workspace.flush();});
    expect(workspace.project?.cards).toEqual([card]);
    expect(saved.get(a.id)?.title).toBe('retry');
    await act(async()=>{await workspace.switchProject(b.id);});
    expect(workspace.project?.id).toBe(b.id);
    await act(async()=>{
      for(let i=0;i<23;i++){
        const next={...card,id:'new-'+i};
        workspace.commit(p=>({...p,cards:[...p.cards,next],outline:{...p.outline,cardIds:[...p.outline.cardIds,next.id]}}),true);
      }
      await workspace.flush();
    });
    await commit(p=>({...p,cards:p.cards.map(c=>({...c,note:'編輯後的筆記'}))}));
    await act(async()=>{for(let i=0;i<23;i++)workspace.undo();await workspace.flush();});
    expect(workspace.project?.cards).toHaveLength(3);
    expect(workspace.canUndo).toBe(false);
    await act(async()=>{for(let i=0;i<20;i++)workspace.redo();await workspace.flush();});
    expect(workspace.project?.cards).toHaveLength(23);
    expect(workspace.project?.cards.every(c=>c.note==='編輯後的筆記')).toBe(true);
    expect(saved.get(a.id)?.cards).toHaveLength(1);
    expect(saved.get(b.id)).toEqual(workspace.project);
  }finally{
    await act(async()=>root.unmount());
    vi.unstubAllGlobals();
  }
});
