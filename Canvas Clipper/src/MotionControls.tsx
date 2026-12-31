import {useEffect,useId,useRef,useState,type ReactNode} from 'react';

export function MotionMenu({label,items,primary=false}:{
 label:string;items:{label:string;detail?:string;disabled?:boolean;run:()=>void}[];primary?:boolean;
}){
 const [open,setOpen]=useState(false);
 const id=useId(),root=useRef<HTMLDivElement>(null),trigger=useRef<HTMLButtonElement>(null);
 const edge=useRef(0);
 function close(restore=false){setOpen(false);if(restore)trigger.current?.focus();}
 useEffect(()=>{
  if(!open)return;
  const buttons=root.current?.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)');
  if(buttons?.length)buttons[edge.current<0?buttons.length-1:0].focus();
  function outside(event:PointerEvent){if(!root.current?.contains(event.target as Node))setOpen(false);}
  document.addEventListener('pointerdown',outside);
  return()=>document.removeEventListener('pointerdown',outside);
 },[open]);
 return <div className="motion-menu" ref={root} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget as Node))setOpen(false);}} onKeyDown={e=>{
  if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();close(true);return;}
  if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return;
  if(!open){
   if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();edge.current=e.key==='ArrowUp'?-1:0;setOpen(true);}
   return;
  }
  e.preventDefault();
  const targets=[...e.currentTarget.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)')];
  if(!targets.length)return;
  const index=targets.indexOf(document.activeElement as HTMLButtonElement);
  targets[e.key==='Home'?0:e.key==='End'?targets.length-1:(index+(e.key==='ArrowDown'?1:-1)+targets.length)%targets.length]?.focus();
 }}>
  <button ref={trigger} type="button" className={'motion-menu-trigger '+(primary?'motion-menu-primary':'')} aria-haspopup="menu" aria-controls={open?id:undefined} aria-expanded={open} onClick={()=>{edge.current=0;setOpen(value=>!value);}}>
   {primary&&<span className="motion-plus" aria-hidden="true">+</span>}{label}<span aria-hidden="true" className="motion-caret">⌄</span>
  </button>
  {open&&<div role="menu" aria-label={label} id={id} className="motion-menu-list">
   {items.map(item=><button role="menuitem" tabIndex={-1} type="button" key={item.label} disabled={item.disabled} onClick={()=>{close(true);item.run();}}>
    <span>{item.label}</span>{item.detail&&<small>{item.detail}</small>}
   </button>)}
  </div>}
 </div>;
}

export function MotionHint({label,keys}:{label:string;keys?:string}){
 const hint=useRef<HTMLSpanElement>(null);
 const [dismissed,setDismissed]=useState(false);
 useEffect(()=>{
  const owner=hint.current?.parentElement;
  const reveal=()=>setDismissed(false);
  const hide=(event:KeyboardEvent)=>{if(event.key==='Escape')setDismissed(true);};
  owner?.addEventListener('focus',reveal);
  owner?.addEventListener('pointerenter',reveal);
  owner?.addEventListener('keydown',hide);
  return()=>{
   owner?.removeEventListener('focus',reveal);
   owner?.removeEventListener('pointerenter',reveal);
   owner?.removeEventListener('keydown',hide);
  };
 },[]);
 return <span ref={hint} className="motion-hint" data-dismissed={dismissed} aria-hidden="true">{label}{keys&&<kbd>{keys}</kbd>}</span>;
}

export function CopyAction({label,value}:{label:string;value:string}){
 const [state,setState]=useState<'idle'|'copying'|'copied'|'failed'>('idle');
 const area=useRef<HTMLTextAreaElement>(null);
 const id=useId();
 useEffect(()=>{setState('idle');},[value]);
 useEffect(()=>{
  if(state==='failed'){area.current?.focus();area.current?.select();}
  if(state!=='copied')return;
  const timer=setTimeout(()=>setState('idle'),1700);
  return()=>clearTimeout(timer);
 },[state]);
 async function copy(){
  setState('copying');
  try{
   await navigator.clipboard.writeText(value);
   setState('copied');
  }catch{setState('failed');}
 }
 return <div className="motion-copy" data-copy-state={state}>
  <button type="button" aria-label={label} disabled={!value||state==='copying'} onClick={()=>void copy()}>
   <span className="motion-copy-icon" aria-hidden="true">{state==='copied'?'✓':'▣'}</span>{state==='copied'?'已複製':label}
  </button>
  <span className="motion-sr" role="status">{state==='copied'?'已複製':state==='failed'?'無法寫入剪貼簿，可自行複製文字。':''}</span>
  {state==='failed'&&<div className="motion-copy-fallback">
   <label htmlFor={id}>選取文字後手動複製</label>
   <textarea id={id} ref={area} readOnly value={value} rows={2}/>
   <button type="button" onClick={()=>setState('idle')}>關閉複製提示</button>
  </div>}
 </div>;
}

export function MotionDetails({label,children}:{label:string;children:ReactNode}){
 return <details className="motion-details"><summary>{label}</summary><div>{children}</div></details>;
}
