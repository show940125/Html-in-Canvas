import 'fake-indexeddb/auto';
import {describe,expect,it} from 'vitest';
import fc from 'fast-check';
import {addRelation,createClip,exportProject,importProject,newProject,removeCard,type Project} from '../src/model';
import {applyDrop,cardRect,computeDropPreview,fitGroup} from '../src/layout';
import {applyHistory,difference} from '../src/useWorkspace';
import {sceneOrder} from '../src/scene';
import {boardViewAtZoom} from '../src/Board';
import {restoreBackup, makeBackup} from '../src/backup';
import {getProject,saveProject,updateProject} from '../src/storage';
import {findPage} from '../src/pagination';

const config={seed:702026,numRuns:150,verbose:true};
const coord=fc.integer({min:-5000,max:5000});
const words=fc.array(fc.constantFrom('資','料','é','👩🏽‍💻','。','ß','字','\n'),{minLength:1,maxLength:12}).map(a=>a.join(''));
function project(count=3){
  const p=newProject('測試');
  p.cards=Array.from({length:count},(_,i)=>({...createClip({kind:'manual',title:'同名',text:'內容',url:'',capturedAt:'2026-01-01T00:00:00Z'},i),id:'c'+i,x:400*i,y:i*10}));
  p.outline.cardIds=p.cards.map(c=>c.id);
  return p;
}

describe('generated regression contracts',()=>{
  it('001/010/011: zoom preserves the world point under the centre and the backup accepts every legal zoom',()=>{
    fc.assert(fc.property(coord,coord,fc.integer({min:30,max:200}),fc.integer({min:30,max:200}), (x,y,from,to)=>{
      const p=project(1),v={x,y,zoom:from/100};
      p.view=boardViewAtZoom(v,923,671,to/100);
      expect((461.5-p.view.x)/p.view.zoom).toBeCloseTo((461.5-x)/v.zoom);
      expect((335.5-p.view.y)/p.view.zoom).toBeCloseTo((335.5-y)/v.zoom);
      expect(importProject(exportProject(p)).view).toEqual(p.view);
    }),config);
  });
  it('009/011: preview is pure, displacement carries neighbours, undo restores layout',()=>{
    fc.assert(fc.property(coord,coord,fc.boolean(),fc.boolean(),fc.integer({min:260,max:640}),(dx,dy,alt,multi,width)=>{
      const p=project(5);
      p.cards[0].groupId='g'; p.cards[1].groupId='h';p.cards[0].width=width;
      p.groups=['g','h'].map((id,i)=>fitGroup({id,title:id,color:'#dde8cb',collapsed:false,x:0,y:0,width:360,height:160},[cardRect(p.cards[i])]));
      const before=structuredClone(p);
      const ids=multi?['c2','c3']:['c2'];
      const preview=computeDropPreview(p,{ids,dx,dy,alt,pointer:{x:width-5,y:100},zoom:1,previousTarget:'g'});
      expect(p).toEqual(before);
      const next=applyDrop(p,preview);
      expect(next.cards.map(cardRect)).toEqual(preview.cardRects);
      expect(next.cards[2].groupId).toBe(alt?undefined:'g');
      if(multi)expect(next.cards[3].x-next.cards[2].x).toBe(400);
      expect(next.cards[1].x-next.groups[1].x).toBe(24);
      const back=applyHistory(next,difference(p,next),true);
      expect(back.cards.map(cardRect)).toEqual(before.cards.map(cardRect));
      expect(back.groups).toEqual(before.groups);
      expect(back.outline).toEqual(p.outline);
    }),config);
  });
  it('009: every group stays contiguous under arbitrary front and selection orders',()=>{
    fc.assert(fc.property(fc.array(fc.integer({min:0,max:3}),{minLength:1,maxLength:30}),fc.boolean(),(groups,flip)=>{
      const p=project(groups.length);
      p.groups=['g0','g1','g2'].map(id=>({id,title:id,x:0,y:0,width:400,height:500,color:'#dde8cb',collapsed:false}));
      groups.forEach((g,i)=>{if(g<3)p.cards[i].groupId='g'+g;});
      const order=sceneOrder(p,flip?['g:g0','g:g2']:['g:g1'],p.outline.cardIds.filter((_,i)=>i%2));
      expect(new Set(order).size).toBe(p.cards.length+6);
      for(const g of p.groups){
        const span=order.slice(order.indexOf(g.id)+1,order.indexOf(g.id+'-header'));
        expect(span.sort()).toEqual(p.cards.filter(c=>c.groupId===g.id).map(c=>c.id).sort());
      }
    }),config);
  });
  it('002: concurrent transactions keep independent edits and project identity',async()=>{
    await fc.assert(fc.asyncProperty(fc.array(fc.tuple(fc.boolean(),words),{minLength:1,maxLength:16}),async ops=>{
      const projects=[project(),project()];
      await Promise.all(projects.map(saveProject));
      await Promise.all(ops.map(([side,text])=>updateProject(projects[+side].id,p=>({...p,title:p.title+text}))));
      for(const [i,p] of projects.entries()){
        const stored=await getProject(p.id);
        expect(stored?.title).toBe('測試'+ops.filter(([side])=>+side===i).map(([,text])=>text).join(''));
      }
    }),{...config,numRuns:25});
  });
  it('003: edits to unrelated fields survive undo/redo, removed anchors never survive',()=>{
    fc.assert(fc.property(words,words,(note,title)=>{
      const p=project(),after={...p,cards:p.cards.map(c=>({...c,title}))};
      const history=difference(p,after);
      after.cards=after.cards.map(c=>({...c,note}));
      const undone=applyHistory(after,history,true);
      expect(undone.cards.map(c=>c.note)).toEqual([note,note,note]);
      expect(applyHistory(undone,history,false).cards).toEqual(after.cards);
      const withReading={...after,readingProgress:{cardId:'c0',nodePath:[0],offset:0}};
      const empty=applyHistory(withReading,difference(project(0),after),true);
      expect(empty.readingProgress).toBeUndefined();
      expect(importProject(exportProject(empty)).cards).toEqual([]);
    }),config);
  });
  it('018: every offset maps to its half-open page interval',()=>{
    fc.assert(fc.property(fc.array(fc.integer({min:1,max:80}),{minLength:1,maxLength:12}),fc.nat(),(sizes,n)=>{
      let position=0;
      const pages=sizes.map(length=>({cardId:'a',text:'',title:'',html:'',segments:[{nodePath:[4,0],start:position,end:position+=length}]}));
      const offset=n%position;
      expect(findPage(pages,{cardId:'a',nodePath:[4,0],offset})).toBe(pages.findIndex(p=>p.segments[0].end>offset));
    }),config);
  });
  it('019: recover stale bookmarks in legacy workspace ZIPs but reject malformed relations',async()=>{
    await fc.assert(fc.asyncProperty(fc.integer({min:2,max:12}),words,async(n,note)=>{
      const p=addRelation(project(n),'c0','c1');
      p.cards[0].note=note;
      p.readingProgress={cardId:'gone',nodePath:[0],offset:0};
      let skipped=0;
      const [copy]=await restoreBackup(await makeBackup([p]),()=>skipped++);
      expect(skipped).toBe(1);
      expect(copy.cards[0].note).toBe(note);
      expect(copy.readingProgress).toBeUndefined();
      expect(copy.relations[0].from).toBe(copy.cards[0].id);
      p.relations[0].to='missing';
      await expect(restoreBackup(await makeBackup([p]))).rejects.toThrow(/關係/);
    }),{...config,numRuns:18});
  });
});

it('all bounded add, read, remove and undo histories preserve reference integrity',()=>{
  // Project states are evaluated through the real history reducer; no state pruning.
  let visited=0;
  function walk(p:Project,stack:ReturnType<typeof difference>[],depth:number){
    visited++;
    const ids=new Set(p.cards.map(c=>c.id));
    if(p.readingProgress&&!ids.has(p.readingProgress.cardId))throw Error('dangling anchor');
    expect(new Set(p.outline.cardIds)).toEqual(ids);
    if(depth===0)return;
    for(const card of project(2).cards){
      const next=ids.has(card.id)?removeCard(p,card.id):{...p,cards:[...p.cards,card],outline:{...p.outline,cardIds:[...p.outline.cardIds,card.id]}};
      walk(next,[...stack,difference(p,next)],depth-1);
      if(ids.has(card.id))walk({...p,readingProgress:{cardId:card.id,nodePath:[0],offset:0}},stack,depth-1);
    }
    if(stack.length)walk(applyHistory(p,stack.at(-1)!,true),stack.slice(0,-1),depth-1);
  }
  walk(project(0),[],6);
  console.log('history prefixes checked',visited);
  expect(visited).toBeGreaterThan(1000);
});
