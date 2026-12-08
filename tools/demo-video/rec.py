import asyncio, json, sys, time, base64, os, shutil
from playwright.async_api import async_playwright
SP="/tmp/claude-0/-home-claude/8d7afa31-6112-5dcb-a946-52870b6c3302/scratchpad"; F=SP+"/film"
TL=json.load(open(F+"/timeline.json")); tl={s["id"]:s for s in TL["scenes"]}; DATA=json.load(open(F+"/data.json"))
OV=open(F+"/overlay.js").read()
VW,VH=1920,1080
def sched(s,off=0.0): return [[round(a+off,3),round(b+off,3),txt] for (a,b),txt in zip(s["times"],s["sent"])]

class Rec:
    def __init__(s,ctx,page,out): s.ctx,s.page,s.out,s.frames,s.n=ctx,page,out,[],0; shutil.rmtree(out,ignore_errors=True); os.makedirs(out)
    async def start(s):
        s.cdp=await s.ctx.new_cdp_session(s.page); s.cdp.on("Page.screencastFrame",s.on)
        await s.cdp.send("Page.startScreencast",{"format":"jpeg","quality":90,"maxWidth":1920,"maxHeight":1080,"everyNthFrame":2})
    def on(s,p):
        ts=p["metadata"]["timestamp"]; fn=f"{s.out}/{s.n:06d}.jpg"; s.n+=1
        open(fn,"wb").write(base64.b64decode(p["data"])); s.frames.append((ts,fn))
        asyncio.get_event_loop().create_task(s.cdp.send("Page.screencastFrameAck",{"sessionId":p["sessionId"]}))
    async def stop(s): await s.cdp.send("Page.stopScreencast")

async def newctx(b):
    c=await b.new_context(viewport={"width":VW,"height":VH},device_scale_factor=1,color_scheme="dark")
    await c.add_init_script(OV); await c.add_init_script("window.TL="+json.dumps(tl)+";window.DATA="+json.dumps(DATA)); return c

async def card(b,cid,html):
    s=tl[cid]; c=await newctx(b); pg=await c.new_page(); await pg.goto(f"file://{F}/{html}"); await pg.wait_for_timeout(500)
    r=Rec(c,pg,f"{F}/frames/{cid}"); await r.start(); await asyncio.sleep(.3)
    t0=await pg.evaluate("window.__begin("+json.dumps(sched(s))+")")
    await asyncio.sleep(s["dur"]+.3); await r.stop(); await asyncio.sleep(.2)
    json.dump({"t0":t0,"dur":s["dur"],"frames":r.frames},open(f"{F}/frames/{cid}.json","w")); await c.close(); print(cid,"frames",len(r.frames),flush=True)

async def app(b):
    c=await newctx(b); pg=await c.new_page(); await pg.goto(f"file://{SP}/hearthline_film.html"); await pg.wait_for_timeout(1500)
    ids=["s4","s5","s6","s7"]; off={}; acc=0.0
    for i in ids: off[i]=acc; acc+=tl[i]["dur"]
    total=acc; allsched=[]
    for i in ids: allsched+=sched(tl[i],off[i])
    r=Rec(c,pg,f"{F}/frames/app"); await r.start(); await asyncio.sleep(.3)
    t0=await pg.evaluate("window.__begin("+json.dumps(allsched)+")")
    pos=[640.0,360.0]
    async def until(rel): await asyncio.sleep(max(0,rel-(time.time()-t0)))
    async def move(x,y,dur=.7):
        x0,y0=pos; n=max(2,int(dur*28))
        for k in range(1,n+1):
            e=k/n; e=e*e*(3-2*e); await pg.mouse.move(x0+(x-x0)*e,y0+(y-y0)*e); await asyncio.sleep(dur/n)
        pos[0],pos[1]=x,y
    async def ctr(sel,nth=0):
        bb=await pg.locator(sel).nth(nth).bounding_box(); return bb["x"]+bb["width"]/2,bb["y"]+bb["height"]/2
    async def click():
        await pg.mouse.down(); await asyncio.sleep(.09); await pg.mouse.up()
    async def scroll_to(js,wait=.75): await pg.evaluate(js); await asyncio.sleep(wait)
    async def thumb(v): bb=await pg.locator("#hours").bounding_box(); return bb["x"]+13+(v-1)/29*(bb["width"]-26),bb["y"]+bb["height"]/2
    async def drag(v0,v1,dur):
        x0,y=await thumb(v0); x1,_=await thumb(v1); await move(x0,y,.35); await pg.mouse.down(); n=int(dur*14)
        for k in range(1,n+1):
            e=k/n; e=e*e*(3-2*e); await pg.mouse.move(x0+(x1-x0)*e,y); pos[0]=x0+(x1-x0)*e; pos[1]=y; await asyncio.sleep(dur/n)
        await pg.mouse.up()
    # ---- S4
    S=tl["s4"]; T=S["times"]; await move(700,330,.4)
    await until(T[1][0]); x,y=await ctr("#tiers"); await move(x,y,.8)
    await until(T[1][0]+3.2); x,y=await ctr("#list .row",0); await move(x,y,.7)
    await until(T[1][0]+5.4); x,y=await ctr("#list .row",1); await move(x,y,.6)
    await until(T[2][0]); xy=await pg.evaluate("(()=>{const l=pts.filter(q=>q.a.tier==='BREACHED').sort((a,b)=>b.a.pri-a.a.pri),r=cv.getBoundingClientRect();return l.slice(0,3).map(p=>[r.left+p.x*1.6,r.top+p.y*1.6])})()")
    await move(xy[0][0],xy[0][1],.9); await until(T[2][0]+1.9); await move(xy[2][0],xy[2][1],.7)
    await until(T[3][0]); x,y=await ctr("#routes"); await move(x,y,.6); await until(T[3][0]+.9); await click(); await until(T[3][0]+1.9); await click()
    await until(T[4][0]+.1); await drag(4,11,3.5); await asyncio.sleep(.1)
    # ---- S5
    b5=off["s5"]; S=tl["s5"]; T=S["times"]; await until(b5+.05); await drag(11,4,.9)
    await until(b5+T[0][0]); x,y=await ctr("#list .row",0); await move(x,y,.6)
    await until(b5+T[1][0]+.2); await click()
    await until(b5+T[1][0]+1.0); await scroll_to("document.getElementById('detail').scrollIntoView({behavior:'smooth',block:'start'})",.9)
    x,y=await ctr("#chart"); await move(x,y-20,.9)
    await until(b5+T[1][0]+5.2); x,y=await ctr("#detail .why"); await move(x,y,.8)
    await until(b5+T[2][0]-.4); await scroll_to("document.querySelector('.loop').scrollIntoView({behavior:'smooth',block:'center'})",.8); x,y=await ctr("#simRd"); await move(x,y,.9); await until(b5+T[2][0]+1.6); await click()
    await until(b5+T[3][0]+.4); x,y=await ctr("#loopMsg"); await move(x+60,y,.8)
    # ---- S6
    b6=off["s6"]; S=tl["s6"]; T=S["times"]; await until(b6+.05); await scroll_to("scrollTo({top:0,behavior:'smooth'})",.8)
    x,y=await ctr("#t-h2h"); await move(x,y,.45); await until(b6+T[0][0]+.3); await click()
    await until(b6+T[1][0]); await asyncio.sleep(.2); x,y=await ctr("#p-h2h .bar .track",0); await move(x+80,y,.9)
    await until(b6+T[2][0]+.2); await move(x+170,y,.5)
    await until(b6+T[2][0]+3.0); x2,y2=await ctr("#p-h2h .bar .track",1); await move(x2+170,y2,.7)
    await until(b6+T[2][0]+6.0); x2,y2=await ctr("#p-h2h .bar .track",2); await move(x2+120,y2,.7)
    await until(b6+T[3][0]); await scroll_to("document.querySelector('#p-h2h table').scrollIntoView({behavior:'smooth',block:'center'})",.9)
    x,y=await ctr("#p-h2h tbody tr",0); await move(x+150,y,.7); await until(b6+T[3][0]+3.2); x,y=await ctr("#p-h2h tbody tr",2); await move(x+330,y,.8)
    await until(b6+T[4][0]); x,y=await ctr("#p-h2h .note",1); await move(x,y,.8)
    # ---- S7
    b7=off["s7"]; S=tl["s7"]; T=S["times"]; await until(b7+.05); await scroll_to("scrollTo({top:0,behavior:'smooth'})",.8)
    x,y=await ctr("#t-comms"); await move(x,y,.45); await until(b7+T[0][0]+.2); await click()
    await until(b7+T[1][0]-.1); x,y=await ctr(".comms .mock",0); await move(x,y-60,.8)
    await until(b7+T[2][0]-.2); await pg.evaluate("document.querySelectorAll('.comms .mock')[1].scrollIntoView({behavior:'smooth',block:'center'})"); await asyncio.sleep(.8)
    x,y=await ctr(".comms .mock",1); await move(x,y-40,.7)
    await until(b7+T[3][0]-.2); await pg.evaluate("document.querySelectorAll('.comms .mock')[2].scrollIntoView({behavior:'smooth',block:'center'})"); await asyncio.sleep(.8)
    x,y=await ctr(".comms .mock",2); await move(x,y-40,.7)
    await until(total+.3); await r.stop(); await asyncio.sleep(.2)
    json.dump({"t0":t0,"off":off,"frames":r.frames},open(f"{F}/frames/app.json","w")); await c.close(); print("app frames",len(r.frames),flush=True)

async def main():
    mode=sys.argv[1]
    async with async_playwright() as p:
        b=await p.chromium.launch()
        if mode=="cards":
            for cid,html in (("s1","card1.html"),("s2","card2.html"),("s3","card3.html"),("s8","card8.html")): await card(b,cid,html)
        else: await app(b)
        await b.close()
asyncio.run(main())
