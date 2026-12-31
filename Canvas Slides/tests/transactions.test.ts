import 'fake-indexeddb/auto';
import {expect,it} from 'vitest';
import * as fc from 'fast-check';
import {clone} from '../src/model';
import {importHtml} from '../src/importer';
import {loadDeck,saveDeck,removeDeck} from '../src/storage';
import {SaveConflict} from '../src/mergeDeck';

const operations=fc.record({
 tab:fc.integer({min:0,max:1}),action:fc.constantFrom('write','write','edit','edit','edit','mine','saved','refresh'),
 field:fc.integer({min:0,max:3}),value:fc.integer({min:0,max:2})
});
it('replays generated two-tab sequences against an independent field and version model',async()=>{
 await fc.assert(fc.asyncProperty(fc.array(operations,{minLength:6,maxLength:18}),async actions=>{
  const initial=importHtml('<section class="slide">first</section>'.repeat(3));
  initial.title='0';
  for(const s of initial.slides)s.note.talk=['0'];
  const db=await saveDeck(initial);
  const tabs=[0,1].map(()=>({base:db,draft:clone(db),seen:-1}));
  const state=[0,0,0,0];
  let version=0;
  const clients=tabs.map(()=>({base:state.slice(),draft:state.slice(),review:-1}));
  let revision=db.updated;
  for(const {tab,action,field,value} of actions){
   const model=clients[tab],actual=tabs[tab];
   if(action==='edit'){
    model.draft[field]=value;
    if(!field)actual.draft.title=String(value);
    else actual.draft.slides[field-1].note.talk=[String(value)];
   }else if(action==='refresh'){
    model.base=state.slice();model.draft=state.slice();model.review=-1;
    actual.base=(await loadDeck(db.id))!;actual.draft=clone(actual.base);actual.seen=-1;
   }else{
    const choice=action==='mine'||action==='saved'?action:undefined;
    if(choice&&model.review<0)continue;
    const proposed=state.slice();
    let blocked=!!choice&&model.review!==version;
    for(let j=0;j<4;j++){
     const mine=model.draft[j],remote=state[j],base=model.base[j];
     if(mine===base)continue;
     if(remote===base||mine===remote||choice==='mine')proposed[j]=mine;
     else if(!choice)blocked=true;
    }
    const commit=saveDeck(actual.draft,actual.base,choice,choice?actual.seen:undefined);
    if(blocked){
     const error=await commit.catch(e=>e);
     expect(error).toBeInstanceOf(SaveConflict);
     expect(error.saved.updated).toBe(revision);
     actual.seen=error.saved.updated;
     model.review=version;
    }else{
     const saved=await commit;
     expect(saved.updated).toBeGreaterThan(revision);
     revision=saved.updated;
     version++;
     actual.base=saved;actual.draft=clone(saved);actual.seen=-1;
     state.splice(0,4,...proposed);
     model.base=state.slice();model.draft=state.slice();model.review=-1;
    }
   }
   const stored=(await loadDeck(db.id))!;
   expect(stored.updated).toBe(revision);
   expect([stored.title,...stored.slides.map(s=>s.note.talk[0])].map(Number)).toEqual(state);
   expect(stored.slides.map(s=>s.id)).toEqual(db.slides.map(s=>s.id));
  }
  await removeDeck(db.id);
 }),{seed:310071,numRuns:55});
},30000);
