import { Fragment,memo,useEffect,useLayoutEffect,useRef,useState,type PointerEvent as PEvent } from 'react';
import { prepareCanvas,supportsCanvas,syncGeometry,type DrawableCanvas,type DrawableContext } from '../../shared/html-in-canvas/canvas';
import { sourceLabel,walkImages,type Clip,type Group,type Project } from './model';
import { useAssetUrl } from './assets';
import {cardRect,groupRect,computeDropPreview,applyDrop,type DropPreview,type Rect} from './layout';
import {cardAppearance,frameInsets,framePath,contrastingText} from './appearance';
import {Frame} from './Frame';
import {GroupGlass} from './GroupGlass';
import {glassBackdrop} from './glass';
import {sceneOrder,sceneUnit} from './scene';
import {useSceneMotion} from './useSceneMotion';
export const CARD_W=308,CARD_H=374;
export function fitBoardView(rects:readonly Pick<Rect,'x'|'y'|'width'|'height'>[],width:number,height:number,maximumZoom=1):Project['view']|undefined{
  if(!rects.length||width<=0||height<=0)return undefined;
  const left=Math.min(...rects.map(r=>r.x)),top=Math.min(...rects.map(r=>r.y)),right=Math.max(...rects.map(r=>r.x+r.width)),bottom=Math.max(...rects.map(r=>r.y+r.height));
  const zoom=Math.max(.3,Math.min(2,maximumZoom,(width-48)/(right-left),(height-48)/(bottom-top)));
  return{zoom,x:width/2-(left+right)/2*zoom,y:height/2-(top+bottom)/2*zoom};
}
export function boardViewAtZoom(view:Project['view'],width:number,height:number,zoom:number):Project['view']{
  const next=Math.max(.3,Math.min(2,zoom)),ratio=next/view.zoom;
  return{zoom:next,x:width/2-(width/2-view.x)*ratio,y:height/2-(height/2-view.y)*ratio};
}
interface Position{id:string;x:number;y:number;}
interface Props{
  project:Project;selectedIds:string[];activeTags:string[];forceDOM:boolean;
  onSelect:(id:string,multi?:boolean)=>void;onOpen:(id:string)=>void;
  onCard:(id:string,fields:Partial<Clip>)=>void;onView:(view:Project['view'])=>void;
  onMove:(id:string,dx:number,dy:number)=>void;
  onGroup:(id:string,fields:Partial<Group>)=>void;onLink:(from:string,to:string)=>void;
  onRelationSelect:(id:string)=>void;onMode:(mode:string)=>void;
  locateRequest?:{ids:string[];nonce:number};onRequestRelation?:(id:string)=>void;
  onDrop:(preview:DropPreview)=>void;onDemo?:()=>void;onStart?:(kind:'article'|'excerpt'|'note')=>void;focusGroupId?:string;traceIds?:string[];onFocusGroup?:(id?:string)=>void;onExportGroup?:(id:string)=>void;motionEnabled?:boolean;diagnostics?:boolean;
}
interface Drag{kind:'cards'|'resize'|'group'|'pan'|'link';sourceId?:string;snapshot:Project;pointerId:number;preview?:DropPreview;target?:string;expanded?:string;last?:{x:number;y:number;dx:number;dy:number;alt:boolean};px:number;py:number;cards:Position[];groups:Position[];from?:string;view:Project['view'];}
interface Motion{cards:Position[];groups:Position[];preview?:DropPreview;link?:{from:string;x:number;y:number};}
function CardThumbnail({card}:{card:Clip}){const image=walkImages(card.editedDoc)[0],url=useAssetUrl(image?.attrs?.assetId);return url?<img className="card-thumbnail" src={url} alt={String(image?.attrs?.alt||'文章圖片')}/>:image?<div className="card-image-pending">▧ 圖片待載入</div>:null;}
export function Board(props:Props){
  const{project,selectedIds,activeTags,forceDOM,onSelect,onOpen,onCard,onView,onMove,onGroup,onLink,onRelationSelect,onMode,onDrop,onDemo,onStart,focusGroupId,traceIds=[],onFocusGroup,onExportGroup,motionEnabled=true,diagnostics=false,locateRequest,onRequestRelation}=props;
  const root=useRef<HTMLDivElement>(null),canvas=useRef<DrawableCanvas>(null);
  const[failed,setFailed]=useState(''),[view,setView]=useState(project.view),[motion,setMotion]=useState<Motion>({cards:[],groups:[]});
  const[front,setFront]=useState<string[]>([]),[reduced,setReduced]=useState(matchMedia('(prefers-reduced-motion: reduce)').matches);
  const[resizeDraft,setResizeDraft]=useState<{id:string;width:string;height:string}>(),[resizeError,setResizeError]=useState('');
  const resizeDialog=useRef<HTMLDialogElement>(null),resizeTrigger=useRef<HTMLElement|null>(null);
  useEffect(()=>{const media=matchMedia('(prefers-reduced-motion: reduce)'),change=()=>setReduced(media.matches);media.addEventListener('change',change);return()=>media.removeEventListener('change',change);},[]);
  const hoverTimer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined),diagnosticOutput=useRef<HTMLOutputElement>(null);
  const native=supportsCanvas()&&!forceDOM&&!failed;
  const drag=useRef<Drag|undefined>(undefined),viewRef=useRef(view);viewRef.current=view;
  const layoutTarget=motion.preview?applyDrop(project,motion.preview):project;
  const targetScene=!motion.cards.length&&!motion.groups.length?layoutTarget:{...layoutTarget,cards:layoutTarget.cards.map(c=>({...c,...motion.cards.find(p=>p.id===c.id)})),groups:layoutTarget.groups.map(g=>({...g,...motion.groups.find(p=>p.id===g.id)}))};
  const direct=drag.current?drag.current.kind==='group'?[...drag.current.cards.map(c=>'c:'+c.id),...drag.current.groups.map(g=>'g:'+g.id)]:drag.current.kind==='resize'||drag.current.kind==='cards'?drag.current.cards.map(c=>'c:'+c.id):[]:[];
  const{scene:sceneProject,moving:layoutMoving}=useSceneMotion(targetScene,direct,motionEnabled&&!reduced);
  const order=sceneOrder(sceneProject,front,selectedIds),layers=new Map(order.map((id,i)=>[id,i+1]));
  const drawState=useRef({project:sceneProject,view,motion,selectedIds,activeTags,focusGroupId,traceIds,motionEnabled,order});drawState.current={project:sceneProject,view,motion,selectedIds,activeTags,focusGroupId,traceIds,motionEnabled,order};
  const glassBuffer=useRef<HTMLCanvasElement|null>(null);
  const lastTap=useRef<string|undefined>(undefined);
  function raiseUnit(unit:string){setFront(ids=>ids.at(-1)===unit?ids:[...ids.filter(x=>x!==unit),unit]);}
  function lift(id:string){raiseUnit(sceneUnit(project,id));}

  const arrivals=useRef(new Map<string,number>());
  const viewportSize=useRef<{width:number;height:number}|undefined>(undefined),viewProject=useRef(project.id);
  useLayoutEffect(()=>{const el=root.current;if(!el)return;const observer=new ResizeObserver(([e])=>{const next={width:e.contentRect.width,height:e.contentRect.height},old=viewportSize.current;viewportSize.current=next;if(old&&(old.width!==next.width||old.height!==next.height)){const v={...viewRef.current,x:viewRef.current.x+(next.width-old.width)/2,y:viewRef.current.y+(next.height-old.height)/2};viewRef.current=v;setView(v);onView(v);}});observer.observe(el);return()=>observer.disconnect();},[onView]);
  useLayoutEffect(()=>{if(viewProject.current!==project.id){viewProject.current=project.id;viewportSize.current=undefined;setFront([]);arrivals.current.clear();clearTimeout(hoverTimer.current);const d=drag.current;if(d&&root.current?.hasPointerCapture(d.pointerId))root.current.releasePointerCapture(d.pointerId);drag.current=undefined;setMotion({cards:[],groups:[]});}viewRef.current=project.view;setView(project.view);},[project.id,project.view.x,project.view.y,project.view.zoom]);
  useEffect(()=>onMode(native?'原生 Canvas':failed?'HTML 模式 · Canvas 錯誤':'HTML 模式'),[native,failed,onMode]);
  useEffect(()=>{if(locateRequest)locateCards(locateRequest.ids);},[locateRequest?.nonce,project.id]);
  useEffect(()=>{if(!resizeDraft)return;const dialog=resizeDialog.current;if(!dialog)return;dialog.showModal();return()=>{dialog.close();requestAnimationFrame(()=>{if(resizeTrigger.current?.isConnected)resizeTrigger.current.focus({preventScroll:true});});};},[resizeDraft?.id]);
  useEffect(()=>setResizeDraft(undefined),[project.id]);
  const matches=(c:Clip)=>!activeTags.length||c.tagIds.some(id=>activeTags.includes(id));
  const visibleCard=(c:Clip)=>matches(c)&&!sceneProject.groups.find(g=>g.id===c.groupId)?.collapsed;
  const filtered=sceneProject.cards.filter(visibleCard);
  const pos=(card:Clip|Group,_kind:'cards'|'groups')=>card;
  useLayoutEffect(()=>{
    const cv=canvas.current;if(!native||!cv)return;
    prepareCanvas(cv);const ctx=cv.getContext('2d') as DrawableContext|null;
    if(!ctx){setFailed('無法建立畫布');return;}
    const paint=()=>{
      try{
        const s=drawState.current,v=s.view,dpr=cv.width/Math.max(1,cv.clientWidth);ctx.reset();
        ctx.fillStyle=getComputedStyle(root.current!).backgroundColor;ctx.fillRect(0,0,cv.width,cv.height);ctx.fillStyle=getComputedStyle(cv).getPropertyValue('--line')||'#d8e0d0';const grid=24*dpr;for(let x=((v.x*dpr)%grid+grid)%grid;x<cv.width;x+=grid)for(let y=((v.y*dpr)%grid+grid)%grid;y<cv.height;y+=grid)ctx.fillRect(x,y,dpr*.7,dpr*.7);
        let animate=false;
        const visible=s.project.cards.filter(c=>(!s.activeTags.length||c.tagIds.some(t=>s.activeTags.includes(t)))&&!s.project.groups.find(g=>g.id===c.groupId)?.collapsed);
        const eligible=new Set(visible.map(c=>c.id));
        const groups=s.project.groups.filter(g=>!s.activeTags.length||s.project.cards.some(c=>c.groupId===g.id&&c.tagIds.some(t=>s.activeTags.includes(t))));
        groups.forEach(g=>{eligible.add(g.id);eligible.add(g.id+'-header');});
        const elements=new Map<string,HTMLElement>();
        for(const el of cv.querySelectorAll<HTMLElement>('[data-scene-id]')){
          const id=el.dataset.sceneId!;
          if(eligible.has(id))elements.set(id,el);
          else cv.clearElementGeometry(el);
        }
        const viewportWidth=cv.clientWidth,viewportHeight=cv.clientHeight;
        const nodes=new Map<string,{item:Clip|Group;kind:'groups'|'cards';header:boolean}>([...groups.map(g=>[g.id,{item:g,kind:'groups' as const,header:false}] as const),...visible.map(c=>[c.id,{item:c,kind:'cards' as const,header:false}] as const),...groups.map(g=>[g.id+'-header',{item:g,kind:'groups' as const,header:true}] as const)]);const ordered=s.order.flatMap(id=>{const node=nodes.get(id);return node?[node]:[];});
        for(const{item,kind,header}of ordered){
          const el=elements.get(header?item.id+"-header":item.id);if(!el)continue;
          const p={x:item.x,y:item.y+(header?((item as Group).frame==='folder'&&!(item as Group).collapsed?22:6):0)};
          const w=kind==='cards'?(item as Clip).width||CARD_W:(item as Group).width,h=kind==='cards'?(item as Clip).height||CARD_H:(item as Group).height;
          if((p.x+w)*v.zoom+v.x<0||p.x*v.zoom+v.x>viewportWidth||(p.y+h)*v.zoom+v.y<0||p.y*v.zoom+v.y>viewportHeight){cv.clearElementGeometry(el);continue;}
          if(!arrivals.current.has(item.id))arrivals.current.set(item.id,performance.now()+220);
          const progress=Math.min(1,1-((arrivals.current.get(item.id)||0)-performance.now())/220);
          const reduced=!s.motionEnabled||matchMedia('(prefers-reduced-motion: reduce)').matches;
          if(progress<1&&!reduced)animate=true;
          ctx.setTransform(dpr*v.zoom,0,0,dpr*v.zoom,dpr*v.x,dpr*v.y);
          ctx.globalAlpha=reduced?1:.5+.5*progress;const inactive=kind==='cards'&&((s.focusGroupId&&(item as Clip).groupId!==s.focusGroupId)||(s.traceIds.length&&!s.traceIds.includes(item.id)));ctx.filter=inactive?'blur(2px)':'none';if(inactive)ctx.globalAlpha*=.25;
          // Explicit CSS dimensions avoid Chrome 156's default device-pixel
          // snapshot size multiplying the card a second time at high DPI.
          if(kind==='groups'&&!header){const buffer=glassBuffer.current??=document.createElement('canvas');glassBackdrop(ctx,cv,buffer,{...p,width:w,height:h},v,(item as Group).frame||'rounded',dpr);}
          const matrix=ctx.drawElementImage(el,p.x,p.y,el.offsetWidth,el.offsetHeight);syncGeometry(cv,el,matrix);
        }
        cv.dataset.paints=String(Number(cv.dataset.paints||0)+1);if(diagnosticOutput.current)diagnosticOutput.current.textContent=`2D / ${s.project.cards.length} DOM · DPI ${dpr.toFixed(2)} · paint ${cv.dataset.paints} · ${cv.querySelector('[data-card-id]')?.getAttribute('style')?.match(/matrix[^;]+/)?.[0]||'geometry auto'}`;if(animate)cv.requestPaint();
      }catch(error){setFailed(error instanceof Error?error.message:String(error));}
    };
    cv.addEventListener('paint',paint);
    const resize=new ResizeObserver(([entry])=>{const w=Math.round(entry.contentRect.width*devicePixelRatio),h=Math.round(entry.contentRect.height*devicePixelRatio);if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;}cv.requestPaint();});
    resize.observe(cv,{box:'device-pixel-content-box'});cv.requestPaint();return()=>{resize.disconnect();cv.removeEventListener('paint',paint);};
  },[native]);
  useLayoutEffect(()=>{if(native)canvas.current?.requestPaint();},[sceneProject,view,motion,selectedIds,activeTags,native,focusGroupId,traceIds,motionEnabled,diagnostics,front]);
  function begin(e:PEvent,kind:Drag['kind'],id?:string){
    if(e.button!==0)return;
    if(kind==='pan'&&e.target!==e.currentTarget&&e.target!==canvas.current)return;
    e.preventDefault();e.stopPropagation();if(id)lift(id);
    let cards:Position[]=[],groups:Position[]=[];
    if(kind==='cards'||kind==='resize'){
      const ids=kind==='resize'?[id!]:selectedIds.includes(id!)?selectedIds:[id!];if(!selectedIds.includes(id!))onSelect(id!,e.ctrlKey||e.metaKey||e.shiftKey);
      cards=project.cards.filter(c=>ids.includes(c.id)).map(({id,x,y})=>({id,x,y}));
    }
    if(kind==='group'){const g=project.groups.find(g=>g.id===id)!;groups=[{id:g.id,x:g.x,y:g.y}];cards=project.cards.filter(c=>c.groupId===id).map(({id,x,y})=>({id,x,y}));}
    drag.current={kind,sourceId:id,snapshot:project,pointerId:e.pointerId,px:e.clientX,py:e.clientY,cards,groups,from:kind==='link'?id:undefined,view:{...view}};
    root.current?.setPointerCapture(e.pointerId);
  }
  function world(e:PEvent){const r=root.current!.getBoundingClientRect();return{x:(e.clientX-r.x-view.x)/view.zoom,y:(e.clientY-r.y-view.y)/view.zoom};}
  function moved(e:PEvent){const d=drag.current;if(!d)return;const dx=(e.clientX-d.px)/d.view.zoom,dy=(e.clientY-d.py)/d.view.zoom;
    if(d.kind==='pan')setView({...d.view,x:d.view.x+e.clientX-d.px,y:d.view.y+e.clientY-d.py});
    else if(d.kind==='link'){const p=world(e);setMotion({cards:[],groups:[],link:{from:d.from!,...p}});}
    else if(d.kind==='group')setMotion({cards:d.cards.map(p=>({...p,x:p.x+dx,y:p.y+dy})),groups:d.groups.map(p=>({...p,x:p.x+dx,y:p.y+dy}))});
    else{const point=world(e);d.last={...point,dx,dy,alt:e.altKey};previewDrag(d);}
  }
  function previewDrag(d:Drag){if(!d.last)return;const l=d.last,c=d.snapshot.cards.find(c=>c.id===d.cards[0]?.id);const preview=computeDropPreview(d.snapshot,{ids:d.cards.map(c=>c.id),dx:l.dx,dy:l.dy,pointer:l,zoom:d.view.zoom,previousTarget:d.target,alt:l.alt,expandedGroup:d.expanded,...(d.kind==='resize'&&c?{resize:{width:Math.round(Math.max(260,Math.min(640,(c.width||CARD_W)+l.dx))),height:Math.round(Math.max(240,Math.min(760,(c.height||CARD_H)+l.dy)))}}:{})});
    if(d.target!==preview.targetGroupId){clearTimeout(hoverTimer.current);d.expanded=undefined;d.target=preview.targetGroupId;const g=d.snapshot.groups.find(g=>g.id===d.target);if(g?.collapsed)hoverTimer.current=setTimeout(()=>{if(drag.current===d){d.expanded=g.id;previewDrag(d);}},400);}
    d.preview=preview;raiseUnit(preview.targetGroupId?'g:'+preview.targetGroupId:'c:'+d.cards[0]?.id);setMotion({cards:[],groups:[],preview});
  }
  function finish(e:PEvent,cancel=false){
    const d=drag.current;if(!d)return;drag.current=undefined;clearTimeout(hoverTimer.current);
    if(root.current?.hasPointerCapture(e.pointerId))root.current.releasePointerCapture(e.pointerId);
    if(!cancel){
      const dx=(e.clientX-d.px)/d.view.zoom,dy=(e.clientY-d.py)/d.view.zoom;
      lastTap.current=d.kind==='cards'&&Math.abs(dx)+Math.abs(dy)<4?d.sourceId:undefined;
      if(d.kind==='pan')onView(viewRef.current);
      else if(d.kind==='link'){if(Math.abs(dx)+Math.abs(dy)<4)onRequestRelation?.(d.from!);else{const w=world(e);const target=[...filtered].sort((a,b)=>(layers.get(b.id)||0)-(layers.get(a.id)||0)).find(c=>{const p=pos(c,'cards');return c.id!==d.from&&w.x>=p.x&&w.x<=p.x+(c.width||CARD_W)&&w.y>=p.y&&w.y<=p.y+(c.height||CARD_H);});if(target)onLink(d.from!,target.id);}}
      else if((d.kind==='cards'||d.kind==='resize')&&d.preview){onDrop(d.preview);}
      else if(d.kind==='resize'&&Math.abs(dx)+Math.abs(dy)<4)openResize(d.sourceId!);
      else if(d.kind==='group'&&d.sourceId&&Math.abs(dx)+Math.abs(dy)>2)onMove(d.sourceId,dx,dy);
    }else if(d.kind==='pan')setView(d.view);
    setMotion({cards:[],groups:[]});
  }
  useEffect(()=>{const cancel=(e:KeyboardEvent)=>{const d=drag.current;if(e.key!=='Escape'||!d)return;e.preventDefault();drag.current=undefined;clearTimeout(hoverTimer.current);if(root.current?.hasPointerCapture(d.pointerId))root.current.releasePointerCapture(d.pointerId);setView(d.view);setMotion({cards:[],groups:[]});};window.addEventListener('keydown',cancel);return()=>{window.removeEventListener('keydown',cancel);clearTimeout(hoverTimer.current);};},[]);
  function setBoardView(next:Project['view']|undefined){if(!next)return;viewRef.current=next;setView(next);onView(next);}
  function zoom(delta:number){setBoardView(boardViewAtZoom(viewRef.current,root.current?.clientWidth||600,root.current?.clientHeight||500,Math.round((viewRef.current.zoom+delta)*10)/10));}
  function locateCards(ids:string[]){
    const cards=project.cards.filter(c=>ids.includes(c.id));if(!cards.length)return;
    const groups=new Set(cards.map(c=>c.groupId));project.groups.filter(g=>groups.has(g.id)&&g.collapsed).forEach(g=>onGroup(g.id,{collapsed:false}));
    setBoardView(fitBoardView(cards.map(cardRect),root.current?.clientWidth||900,root.current?.clientHeight||600,viewRef.current.zoom));
  }
  function fitAll(){
    const cards=project.cards.filter(c=>matches(c)&&!project.groups.find(g=>g.id===c.groupId)?.collapsed);
    const groups=project.groups.filter(g=>!activeTags.length||project.cards.some(c=>c.groupId===g.id&&matches(c)));
    setBoardView(fitBoardView([...cards.map(cardRect),...groups.map(groupRect)],root.current?.clientWidth||900,root.current?.clientHeight||600));
  }
  function openResize(id:string){const card=project.cards.find(c=>c.id===id);if(!card)return;resizeTrigger.current=document.activeElement instanceof HTMLElement?document.activeElement:null;setResizeError('');setResizeDraft({id,width:String(card.width||CARD_W),height:String(card.height||CARD_H)});}
  function applySize(e:React.FormEvent){
    e.preventDefault();if(!resizeDraft)return;const width=Number(resizeDraft.width),height=Number(resizeDraft.height),card=project.cards.find(c=>c.id===resizeDraft.id);
    if(!Number.isInteger(width)||width<260||width>640||!Number.isInteger(height)||height<240||height>760){setResizeError('寬度請輸入 260–640，高度請輸入 240–760 的整數。');return;}
    if(!card)return;onDrop(computeDropPreview(project,{ids:[card.id],dx:0,dy:0,pointer:{x:card.x,y:card.y},zoom:viewRef.current.zoom,resize:{width,height}}));setResizeDraft(undefined);
  }
  const sceneStyle=(p:{x:number;y:number})=>native?undefined:{transform:`translate(${view.x+p.x*view.zoom}px,${view.y+p.y*view.zoom}px) scale(${view.zoom})`};
  const groups=sceneProject.groups.filter(g=>!activeTags.length||sceneProject.cards.some(c=>c.groupId===g.id&&matches(c))).map(g=>{
    const p=pos(g,'groups'),members=sceneProject.cards.filter(c=>c.groupId===g.id),internal=project.relations.filter(r=>members.some(c=>c.id===r.from)&&members.some(c=>c.id===r.to)).length;
    return <Fragment key={g.id}><section data-scene-id={g.id} data-group-id={g.id} drawable={native?'':undefined} className={'group-frame '+(g.collapsed?'collapsed':'')} style={{...sceneStyle(p),width:g.width,height:g.height,zIndex:layers.get(g.id),clipPath:`path('${framePath(g.frame||'rounded',g.width,g.height)}')`}} onPointerDown={e=>{if(!(e.target as Element).closest('button'))begin(e,'group',g.id);}}><GroupGlass shape={g.frame} width={g.width} height={g.height} color={g.color}/>{!g.collapsed&&!members.length&&<p className="group-drop-hint">把材料拖進這個主題框</p>}</section>
      <header data-scene-id={g.id+'-header'} drawable={native?'':undefined} className="group-handle group-topbar" style={{...sceneStyle({x:p.x,y:p.y+(g.frame==='folder'&&!g.collapsed?22:6)}),width:g.width,zIndex:layers.get(g.id+'-header'),paddingLeft:Math.max(20,frameInsets(g.frame||'rounded').left),paddingRight:Math.max(20,frameInsets(g.frame||'rounded').right)}} onPointerDown={e=>begin(e,'group',g.id)} onPointerDownCapture={()=>lift(g.id)}><button className="group-focus" aria-label={`聚焦主題 ${g.title}`} onPointerDown={e=>e.stopPropagation()} onClick={()=>onFocusGroup?.(focusGroupId===g.id?undefined:g.id)}>◎</button><span className="group-title">{g.title}</span><small>{members.filter(matches).length}/{members.length}{g.collapsed&&internal?` · ${internal} 條內部關係`:''}</small><button aria-label={`輸出主題圖片 ${g.title}`} onPointerDown={e=>e.stopPropagation()} onClick={()=>onExportGroup?.(g.id)}>▧</button><button aria-label={`編輯主題 ${g.title}`} onPointerDown={e=>e.stopPropagation()} onClick={()=>onGroup(g.id,{})} title="主題設定">⚙</button><button aria-label={`${g.collapsed?'展開':'收合'}主題 ${g.title}`} onPointerDown={e=>e.stopPropagation()} onClick={()=>onGroup(g.id,{collapsed:!g.collapsed})}>{g.collapsed?'＋':'−'}</button></header></Fragment>;
  });
  // Card handlers need current selection and drag state even on a memoized card.
  const actions=useRef({begin,lift,onOpen,onCard,onSelect,onRequestRelation,openResize});
  useLayoutEffect(()=>{actions.current={begin,lift,onOpen,onCard,onSelect,onRequestRelation,openResize};});
  const movingIds=new Set([...motion.cards,...(motion.preview?.assignments||[])].map(r=>r.id));
  const cards=sceneProject.cards.map((card,index)=>
    <BoardCard key={card.id} card={project.cards[index]} index={index} actions={actions}
      tags={project.tags} native={native} visible={visibleCard(card)} selected={selectedIds.includes(card.id)}
      inactive={!!((focusGroupId&&card.groupId!==focusGroupId)||(traceIds.length&&!traceIds.includes(card.id)))}
      moving={movingIds.has(card.id)} layer={layers.get(card.id)} transform={sceneStyle(card)?.transform}
      width={card.width||CARD_W} height={card.height||CARD_H} {...cardAppearance(card,sceneProject.groups)}/>);
  const byId=new Map(sceneProject.cards.map(c=>[c.id,c]));
  function endpoint(id:string){const c=byId.get(id);if(!c||!matches(c))return undefined;const g=sceneProject.groups.find(g=>g.id===c.groupId);if(g?.collapsed){const p=pos(g,'groups');return{id:g.id,x:p.x,y:p.y,width:g.width,height:48};}const p=pos(c,'cards');return{id:c.id,x:p.x,y:p.y,width:c.width||CARD_W,height:c.height||CARD_H};}
  const edges=new Map<string,{id:string;from:NonNullable<ReturnType<typeof endpoint>>;to:NonNullable<ReturnType<typeof endpoint>>;label:string;kind:string;count:number}>();
  for(const r of project.relations){const a=endpoint(r.from),b=endpoint(r.to);if(!a||!b||a.id===b.id)continue;const key=[a.id,b.id,r.kind].join(':');const existing=edges.get(key);if(existing)existing.count++;else edges.set(key,{id:r.id,from:a,to:b,label:r.label||r.kind,kind:r.kind,count:1});}
  const edgeGeometry=(a:{x:number;y:number;width:number;height:number},b:{x:number;y:number;width:number;height:number})=>{const right=b.x>=a.x,x1=a.x+(right?a.width:0),x2=b.x+(right?0:b.width),y1=a.y+a.height/2,y2=b.y+b.height/2,bend=Math.max(60,Math.abs(x2-x1)/2),sign=right?1:-1;return{d:`M ${x1} ${y1} C ${x1+sign*bend} ${y1},${x2-sign*bend} ${y2},${x2} ${y2}`,x:(x1+x2)/2,y:(y1+y2)/2};};
  return <div className="board-shell" data-screen-label="互動閱讀桌"><div className="board-surface" ref={root} data-mode={native?'native':'dom'} data-layout-motion={layoutMoving?'running':'idle'} onDoubleClick={e=>{if(e.target===e.currentTarget&&lastTap.current)onOpen(lastTap.current);}} onPointerDown={e=>begin(e,'pan')} onPointerMove={moved} onPointerUp={e=>finish(e)} onPointerCancel={e=>finish(e,true)}>
    {native?<canvas ref={canvas} className="native-canvas" aria-label="可互動摘錄卡片板">{groups}{cards}</canvas>:<>{groups}{cards}</>}
    <svg className="relations-layer" aria-label="材料關係線"><defs><marker id="relation-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#708167"/></marker></defs><g transform={`translate(${view.x},${view.y}) scale(${view.zoom})`}>{[...edges.values()].map(edge=>{const g=edgeGeometry(edge.from,edge.to);return <g key={edge.id} className={'relation '+(edge.kind==='質疑'?'question':'')}><path className="relation-hit" d={g.d} tabIndex={0} role="button" aria-label={`${edge.label}關係`} onPointerDown={e=>e.stopPropagation()} onClick={()=>onRelationSelect(edge.id)} onKeyDown={e=>{if(e.key==='Enter')onRelationSelect(edge.id);}}/><path className="relation-line" d={g.d} markerEnd="url(#relation-arrow)"/><text x={g.x} y={g.y-7} textAnchor="middle" onPointerDown={e=>e.stopPropagation()} onClick={()=>onRelationSelect(edge.id)}>{edge.label}{edge.count>1?' · '+edge.count:''}</text></g>;})}{motion.link&&(()=>{const a=endpoint(motion.link.from);if(!a)return null;const g=edgeGeometry(a,{...motion.link,width:0,height:0});return <path className="relation-preview" d={g.d}/>;})()}</g></svg>
    {diagnostics&&<svg className="geometry-debug" aria-hidden="true">{sceneProject.cards.filter(visibleCard).map(c=><rect key={c.id} x={c.x*view.zoom+view.x} y={c.y*view.zoom+view.y} width={(c.width||CARD_W)*view.zoom} height={(c.height||CARD_H)*view.zoom}/>)}</svg>}
    {motion.preview&&<div className="drop-hint" role="status">{motion.preview.insertionHint} · 放開套用，Esc 取消</div>}
    {!project.cards.length&&<section className="empty-board onboarding-empty" aria-labelledby="onboarding-empty-title">
      <h2 id="onboarding-empty-title">加入第一份材料</h2>
      <p>留下一篇文章、一段摘錄，或先寫下自己的想法。</p>
      <div className="onboarding-choices">
        <button className="button-light" onClick={()=>onStart?.('article')}><strong>收集整篇</strong><span>保留文章、來源與圖文</span></button>
        <button className="button-light" onClick={()=>onStart?.('excerpt')}><strong>摘錄一段</strong><span>留下網頁上選取的文字</span></button>
        <button className="button-primary" onClick={()=>onStart?.('note')}><strong>新增筆記</strong><span>從自己的觀點開始</span></button>
      </div>
      <button className="button-light demo-launch" onClick={onDemo}>試用範例專案 ↗</button>
    </section>}
    {activeTags.length>0&&project.cards.length>0&&!filtered.length&&<div className="empty-filter">目前標籤沒有可見卡片；主題框可能已收合。</div>}
  </div><div className="board-bottom">{diagnostics?<output ref={diagnosticOutput} className="technical-output">DOM 模式 · {sceneProject.cards.length} 個文章節點</output>:<span>{failed||'拖曳卡片或主題空白處 · 空白畫布平移 · Ctrl / Shift 多選'}</span>}<div className="zoom-controls"><button aria-label="符合全部材料" disabled={!project.cards.length&&!project.groups.length} onClick={fitAll}>符合全部</button><button aria-label="找回選取材料" title="符合選取材料" disabled={!selectedIds.length} onClick={()=>locateCards(selectedIds)}>符合選取</button><button aria-label="縮小" disabled={view.zoom<=.3} onClick={()=>zoom(-.1)}>−</button><output>{Math.round(view.zoom*100)}%</output><button aria-label="放大" disabled={view.zoom>=2} onClick={()=>zoom(.1)}>＋</button><button className="reset-view" aria-label="恢復 100%" onClick={()=>setBoardView(boardViewAtZoom(viewRef.current,root.current?.clientWidth||900,root.current?.clientHeight||600,1))}>100%</button></div></div>
  {resizeDraft&&<dialog ref={resizeDialog} className="app-dialog" aria-labelledby="card-size-title" onCancel={e=>{e.preventDefault();setResizeDraft(undefined);}} onClick={e=>{if(e.target===e.currentTarget)setResizeDraft(undefined);}}><section className="modal"><button className="modal-close" aria-label="關閉卡片尺寸設定" onClick={()=>setResizeDraft(undefined)}>×</button><h2 id="card-size-title">調整卡片尺寸</h2><p>主題框與鄰近材料會沿用拖曳調整的自適應規則，套用後可一次復原。</p><form onSubmit={applySize} noValidate><label>寬度（260–640 px）<input autoFocus type="number" min="260" max="640" step="1" aria-label="卡片寬度" value={resizeDraft.width} onChange={e=>{setResizeError('');setResizeDraft({...resizeDraft,width:e.target.value});}}/></label><label>高度（240–760 px）<input type="number" min="240" max="760" step="1" aria-label="卡片高度" value={resizeDraft.height} onChange={e=>{setResizeError('');setResizeDraft({...resizeDraft,height:e.target.value});}}/></label>{resizeError&&<p className="form-error" role="alert">{resizeError}</p>}<div className="modal-actions"><button className="button-light" type="button" onClick={()=>setResizeDraft(undefined)}>取消</button><button className="button-primary" type="submit">套用尺寸</button></div></form></section></dialog>}
  </div>;
}

type CardActions=Pick<Props,'onOpen'|'onSelect'|'onCard'|'onRequestRelation'>&{
  begin:(event:PEvent,kind:Drag['kind'],id:string)=>void;
  lift:(id:string)=>void;
  openResize:(id:string)=>void;
};
type BoardCardProps=ReturnType<typeof cardAppearance>&{
  card:Clip;index:number;actions:{current:CardActions};tags:Project['tags'];
  native:boolean;visible:boolean;selected:boolean;inactive:boolean;moving:boolean;
  layer?:number;transform?:string;width:number;height:number;
};
const BoardCard=memo(function BoardCard({card,index,actions,tags,native,visible,selected,inactive,moving,layer,transform,width,height,frame,color}:BoardCardProps){
    const insets=frameInsets(frame),image=walkImages(card.editedDoc).length>0;
    return <article key={card.id} data-scene-id={card.id} data-card-id={card.id} drawable={native?'':undefined} hidden={!visible} className={`clip-card frame-${frame} ${inactive?'focus-muted':''} ${selected?'selected':''} ${moving?'moving':''} ${image?'has-image':''}`} style={{transform,zIndex:layer,width:width,height:height,clipPath:`path('${framePath(frame,width,height)}')`,'--material-ink':contrastingText(color),'--material-note-bg':contrastingText(color)==='#ffffff'?'#00000022':'#ffffff99','--frame-left':insets.left+'px','--frame-right':insets.right+'px','--frame-top':insets.top+'px','--frame-bottom':insets.bottom+'px'} as React.CSSProperties} onPointerDownCapture={()=>actions.current.lift(card.id)} onPointerDown={e=>{if((e.target as Element).closest('button,input,textarea,select,a,label,[contenteditable=true]'))actions.current.onSelect(card.id,e.ctrlKey||e.metaKey||e.shiftKey);else actions.current.begin(e,'cards',card.id);}} onDoubleClick={e=>{if(!(e.target instanceof HTMLTextAreaElement)&&!(e.target instanceof HTMLButtonElement))actions.current.onOpen(card.id);}}>
      <Frame shape={frame} width={width} height={height} color={color}/><header className="card-handle" onPointerDown={e=>actions.current.begin(e,'cards',card.id)}><span className="card-kind">{card.kind==='article'?'文章':card.kind==='manual'?'筆記':'摘錄'}</span><div className="card-tag-dots">{card.tagIds.slice(0,4).map(id=>{const t=tags.find(t=>t.id===id);return t?<span key={id} style={{background:t.color}} title={t.title}/>:null;})}</div><button className="link-handle" aria-label={`從卡片 ${index+1} 建立關係`} onPointerDown={e=>actions.current.begin(e,'link',card.id)} onClick={e=>{if(e.detail===0)actions.current.onRequestRelation?.(card.id);}} title="拖曳連結；按 Enter 或空白鍵選擇關係">↗</button><span className="grip" aria-hidden="true">⠿</span></header>
      <div className="card-content"><h2>{card.title}</h2>{image&&<CardThumbnail card={card}/>}<p className="card-excerpt">{card.workingText.slice(0,220)||'圖片材料'}</p><label className="card-note-label">我的筆記<textarea aria-label={`卡片筆記 ${index+1}`} value={card.note} placeholder="留下觀點與待查問題…" maxLength={500000} onChange={e=>actions.current.onCard(card.id,{note:e.target.value})}/></label></div>
      <footer className="card-source"><span className="source-dot"/><span>{sourceLabel(card.url)}</span><button onClick={()=>actions.current.onOpen(card.id)} aria-label={`閱讀卡片 ${index+1}`}>閱讀全文 →</button></footer>
      <button className="card-resize" aria-label={`調整卡片 ${index+1} 尺寸`} onPointerDown={e=>actions.current.begin(e,'resize',card.id)} onClick={e=>{if(e.detail===0)actions.current.openResize(card.id);}} title="拖曳調整，或按 Enter 輸入尺寸">◢</button>
    </article>;
});
