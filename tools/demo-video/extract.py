import asyncio, json
from playwright.async_api import async_playwright
SP="/tmp/claude-0/-home-claude/8d7afa31-6112-5dcb-a946-52870b6c3302/scratchpad"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); c=await b.new_context(viewport={"width":1200,"height":675},color_scheme="dark")
        pg=await c.new_page(); await pg.goto(f"file://{SP}/hearthline_live.html"); await pg.wait_for_timeout(1200)
        d=await pg.evaluate("""()=>{
          const pts=S.ass.map(a=>({lat:a.b.lat,lon:a.b.lon,tier:a.tier,pri:+a.pri.toFixed(2),comms:a.b.res.some(r=>r.comms)}));
          const top=S.ass[0],b=top.b,ex=extraHeat(b),H=30;
          const med=simulate(b,1,ex,H),pes=simulate(b,1.25,ex,H),samp=T=>Array.from({length:61},(_,i)=>+tempAt(T,i*.5).toFixed(2));
          const tiers=Object.fromEntries(['BREACHED','CRITICAL','URGENT','WATCH','STABLE'].map(t=>[t,S.ass.filter(a=>a.tier===t).length]));
          return {pts,tiers,top:{id:b.id,thr:top.thr,med:samp(med),pes:samp(pes),tMed:crossing(med,top.thr),tPes:crossing(pes,top.thr)},
            bounds:{la0:Math.min(...CITY.map(x=>x.lat)),la1:Math.max(...CITY.map(x=>x.lat)),lo0:Math.min(...CITY.map(x=>x.lon)),lo1:Math.max(...CITY.map(x=>x.lon))},
            pseud:pseud(b.id)}}""")
        json.dump(d,open("data.json","w")); print(len(d["pts"]),d["tiers"],d["top"]["id"],d["top"]["thr"],d["top"]["tMed"],d["top"]["tPes"],d["pseud"])
        await b.close()
asyncio.run(main())
