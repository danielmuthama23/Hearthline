import json, bisect, subprocess, wave, numpy as np, os
from concurrent.futures import ThreadPoolExecutor
F="/tmp/claude-0/-home-claude/8d7afa31-6112-5dcb-a946-52870b6c3302/scratchpad/film"
TL=json.load(open(F+"/timeline.json")); order=[s["id"] for s in TL["scenes"]]; tl={s["id"]:s for s in TL["scenes"]}
os.makedirs(F+"/out",exist_ok=True)
app=json.load(open(F+"/frames/app.json"))
def src(sid):
    if sid in app["off"]: return app["frames"], app["t0"]+app["off"][sid]
    d=json.load(open(f"{F}/frames/{sid}.json")); return d["frames"], d["t0"]
def encode(sid):
    fr,ts0=src(sid); D=tl[sid]["dur"]; ts=[f[0] for f in fr]; te=ts0+D
    i0=max(0,bisect.bisect_right(ts,ts0)-1); ent=[(ts0,fr[i0][1])]
    for t,fn in fr[i0+1:]:
        if t>=te: break
        if t>ts0: ent.append((t,fn))
    lines=[]
    for k,(t,fn) in enumerate(ent):
        nxt=ent[k+1][0] if k+1<len(ent) else te; lines+= [f"file '{fn}'",f"duration {max(nxt-t,0.001):.4f}"]
    lines.append(f"file '{ent[-1][1]}'")
    lst=f"{F}/out/{sid}.txt"; open(lst,"w").write("\n".join(lines))
    vf="scale=1920:1080:flags=lanczos,fps=30,format=yuv420p"
    if sid=="s4": vf+=",fade=t=in:st=0:d=0.35"
    if sid=="s7": vf+=f",fade=t=out:st={D-0.45:.2f}:d=0.45"
    tmp=f"{F}/out/{sid}.tmp.mp4"
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-vf",vf,"-t",f"{D}","-r","30","-c:v","libx264","-crf","19","-preset","veryfast","-pix_fmt","yuv420p","-an","-f","mp4",tmp],check=True)
    os.rename(tmp,f"{F}/out/{sid}.mp4"); return sid,len(ent)
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(encode,order): print("encoded",r,flush=True)
open(F+"/out/list.txt","w").write("\n".join(f"file '{F}/out/{s}.mp4'" for s in order))
subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",F+"/out/list.txt","-c","copy",F+"/out/video.tmp.mp4"],check=True); os.rename(F+"/out/video.tmp.mp4",F+"/out/video.mp4")
# audio
SR=16000; total=sum(tl[s]["dur"] for s in order); A=np.zeros(int(total*SR)+SR)
pos=0.0
for sid in order:
    s=tl[sid]
    for i,(a,b) in enumerate(s["times"]):
        with wave.open(f"{F}/wav/{sid}_{i}.wav") as w: x=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
        k=int((pos+a)*SR); A[k:k+len(x)]+=x
    pos+=s["dur"]
rng=np.random.default_rng(3); n=rng.standard_normal(int(tl["s1"]["dur"]*SR)); n=np.convolve(n,np.ones(160)/160,mode="same"); n/=np.abs(n).max()
env=np.minimum(1,np.arange(len(n))/(SR*1.5))*np.clip((len(n)-np.arange(len(n)))/(SR*3),0,1)*np.clip(1-np.maximum(0,np.arange(len(n))/SR-12)/8,0.25,1)
A[:len(n)]+=n*env*0.07
A=np.clip(A,-1,1);
with wave.open(F+"/out/voice.wav","wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((A*32767).astype(np.int16).tobytes())
OUT="/tmp/claude-0/-home-claude/8d7afa31-6112-5dcb-a946-52870b6c3302/scratchpad/Hearthline_Demo_Video.mp4"
subprocess.run(["ffmpeg","-y","-v","error","-i",F+"/out/video.mp4","-i",F+"/out/voice.wav","-map","0:v","-map","1:a","-af","aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11","-c:v","copy","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",OUT],check=True)
print("done",OUT)
