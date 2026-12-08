(()=>{ if(window.__ov)return; window.__ov=1;
 const boot=()=>{
  const Z=parseFloat(getComputedStyle(document.documentElement).zoom)||1;const st=document.createElement('style');st.textContent=`#__cur,#__rip,#__cap{zoom:${1/Z}}
  #__cur{position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;transform:translate(-200px,-200px)}
  #__cur svg{display:block;filter:drop-shadow(0 2px 3px rgba(0,0,0,.6))}
  #__rip{position:fixed;left:0;top:0;z-index:2147483646;pointer-events:none;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:3px solid #5aa2f5;opacity:0}
  #__cap{position:fixed;left:50%;bottom:38px;transform:translateX(-50%);max-width:min(1720px,90vw);z-index:2147483645;pointer-events:none;background:rgba(6,10,16,.86);color:#f1f5fa;font:500 30px/1.36 Inter,system-ui,sans-serif;padding:12px 32px;border-radius:14px;text-align:center;opacity:0;transition:opacity .2s}`;
  document.head.appendChild(st);
  const cur=document.createElement('div');cur.id='__cur';cur.innerHTML='<svg width="40" height="40" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.7-7.8L21 10.5z" fill="#fff" stroke="#0b1017" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  const rip=document.createElement('div');rip.id='__rip';const cap=document.createElement('div');cap.id='__cap';
  document.body.append(cur,rip,cap);
  addEventListener('mousemove',e=>{cur.style.transform=`translate(${e.clientX-4}px,${e.clientY-2}px)`;window.__mx=e.clientX;window.__my=e.clientY},true);
  addEventListener('mousedown',e=>{rip.style.left=e.clientX+'px';rip.style.top=e.clientY+'px';rip.animate([{opacity:.95,transform:'scale(.5)'},{opacity:0,transform:'scale(2.6)'}],{duration:520,easing:'ease-out'})},true);
  let cid=0;
  window.__showCap=txt=>{const id=++cid;cap.textContent=txt;cap.style.opacity=1;return id};
  window.__hideCap=id=>{if(id===cid)cap.style.opacity=0};
  window.__begin=(sched,quiet)=>{const t0=Date.now();window.__t0=t0;
    if(!quiet)sched.forEach(([a,b,txt])=>{let id;setTimeout(()=>{id=window.__showCap(txt)},a*1000);setTimeout(()=>window.__hideCap(id),b*1000+200)});
    return t0/1000};
 };
 if(document.body)boot();else addEventListener('DOMContentLoaded',boot);
})();
