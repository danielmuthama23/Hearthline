const Q=new URLSearchParams(location.search),FIX=Q.has('t')?parseFloat(Q.get('t')):null;
const cv=document.getElementById('c'),ctx=cv.getContext('2d'),W=1200,H=675;
const C={bg:'#0b1017',panel:'#141c26',raised:'#1a2430',ink:'#e7edf4',mute:'#8e9cae',line:'#26323f',acc:'#5aa2f5',safe:'#3ccf91',
  BREACHED:'#ff4d62',CRITICAL:'#ff8a3d',URGENT:'#f2c230',WATCH:'#58a6f0',STABLE:'#5f7084'};
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),seg=(t,a,b)=>clamp((t-a)/(b-a)),eo=x=>1-Math.pow(1-clamp(x),3),eio=x=>{x=clamp(x);return x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2};
const rnd=s=>()=>{s|=0;s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
function setup(){const d=1.6;cv.width=W*d;cv.height=H*d;cv.style.width=(W*d)+'px';cv.style.height=(H*d)+'px';ctx.setTransform(d,0,0,d,0,0)}
function loop(draw){setup();const f=()=>{const t=FIX!=null?FIX:(window.__t0?(Date.now()-window.__t0)/1000:0);ctx.globalAlpha=1;draw(t);if(FIX==null)requestAnimationFrame(f)};f()}
function T(s,x,y,o={}){ctx.save();ctx.globalAlpha=(o.a??1)*(ctx.globalAlpha);ctx.fillStyle=o.c||C.ink;ctx.font=`${o.w||500} ${o.s||20}px Inter,system-ui,sans-serif`;ctx.textAlign=o.al||'left';ctx.textBaseline=o.bl||'alphabetic';ctx.fillText(s,x,y);ctx.restore()}
function RR(x,y,w,h,r,fill,stroke,a=1){ctx.save();ctx.globalAlpha*=a;ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1.5;ctx.stroke()}ctx.restore()}
function chip(s,x,y,o={}){ctx.save();ctx.font=`600 ${o.s||17}px Inter,system-ui,sans-serif`;const w=ctx.measureText(s).width+28,h=(o.s||17)+16;ctx.restore();
  RR(x,y,w,h,h/2,o.fill||C.raised,o.stroke||C.line,o.a??1);T(s,x+14,y+h/2+(o.s||17)*.35,{s:o.s||17,w:600,c:o.c||C.ink,a:o.a??1});return w}
function phone(x,y,s,a,slash){ctx.save();ctx.globalAlpha*=a;ctx.strokeStyle=C.mute;ctx.lineWidth=3*s;ctx.beginPath();ctx.roundRect(x,y,34*s,60*s,6*s);ctx.stroke();
  ctx.beginPath();ctx.moveTo(x+12*s,y+52*s);ctx.lineTo(x+22*s,y+52*s);ctx.stroke();
  if(slash){ctx.strokeStyle=C.BREACHED;ctx.lineWidth=4*s;ctx.beginPath();ctx.moveTo(x-8*s,y+66*s);ctx.lineTo(x+42*s,y-6*s);ctx.stroke()}ctx.restore()}
function proj(lat,lon,b,x,y,w,h){const cx=Math.cos((b.la0+b.la1)/2*Math.PI/180),dx=(b.lo1-b.lo0)*cx,dy=b.la1-b.la0,sc=Math.min(w/dx,h/dy);
  return[x+w/2+(lon-(b.lo0+b.lo1)/2)*cx*sc,y+h/2-(lat-(b.la0+b.la1)/2)*sc]}
