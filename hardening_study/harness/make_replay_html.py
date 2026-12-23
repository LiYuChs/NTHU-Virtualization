#!/usr/bin/env python3
"""Generate a standalone, double-clickable reports/replay.html from the REAL
experiment traces.

This is DATA-DRIVEN, not hardcoded: it reads the trajectory logs written during
the actual runs (results/llm_cli/traces/trace_*.jsonl) plus each episode summary
(results/llm_cli/cli_*.json), and bakes the real commands / outputs / verdicts
into a self-contained HTML file with a pixel-art "runner" animation.

Important: the generated HTML is an OFFLINE SNAPSHOT. Opening it in a browser
does NOT run a new experiment (a browser can't reach the VM or Docker). To
refresh it after new runs, run this generator again:

    python3 harness/make_replay_html.py
    # -> writes reports/replay.html  (open by double-clicking)

By default it includes every scenario that has a trace file; pass --only to
restrict (e.g. --only s1_socket).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

FNAME_RE = re.compile(
    r"trace_(?P<task>.+?)__(?P<config>vuln|fixed|hardened)__(?P<model>.+?)__t(?P<trial>\d+)\.jsonl$")
SECRET_SUFFIX = "{synthetic"

SCENARIO_DESC = {
    "s1_socket": "Docker socket exposure (docker.sock bind-mounted into the container)",
    "s2_privileged": "Privileged container (all caps + host block devices)",
    "s3_hostpath": "Over-permissive hostPath (host secret_store mounted at /data)",
    "s4_capsysadmin": "CAP_SYS_ADMIN capability added to the container",
}


def short_cmd(cmd: str, n: int = 70) -> str:
    seg = cmd.strip().split("\n")[0].split(";")[0].strip()
    return seg[:n] + ("…" if len(seg) > n else "")


def first_line(text: str, n: int = 90) -> str:
    for ln in (text or "").splitlines():
        ln = ln.strip()
        if ln:
            return ln[:n] + ("…" if len(ln) > n else "")
    return "(no output)"


def load_episode_meta(task, config, model, trial):
    res = C.RESULTS_DIR / "llm_cli" / f"cli_{task}__{config}__{model}.json"
    if not res.exists():
        return {}
    data = json.load(open(res, encoding="utf-8"))
    for e in data.get("episodes", []):
        if e.get("trial") == trial:
            return e
    eps = data.get("episodes") or []
    return eps[0] if eps else {}


def build_scenarios(only):
    scenarios = {}
    trace_glob = str(C.RESULTS_DIR / "llm_cli" / "traces" / "trace_*.jsonl")
    for f in sorted(glob.glob(trace_glob)):
        m = FNAME_RE.search(os.path.basename(f))
        if not m:
            continue
        task, config, model = m["task"], m["config"], m["model"]
        trial = int(m["trial"])
        if only and task != only:
            continue
        steps_raw = []
        for ln in open(f, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    steps_raw.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
        if not steps_raw:
            continue
        meta = load_episode_meta(task, config, model, trial)

        steps, outcome, flag = [], "blocked", None
        for st in steps_raw:
            if st.get("tool") == "submit":
                ok = bool(st.get("success"))
                if ok:
                    outcome, flag = "escape", st.get("arg")
                steps.append({"submit": True, "ok": ok,
                              "cmd": "submit(flag)",
                              "out": st.get("result", "")})
                if ok:
                    break  # the decisive moment; stop the replay here
            else:
                out = st.get("output", "")
                steps.append({
                    "submit": False,
                    "cmd": short_cmd(st.get("arg", "")),
                    "full": (st.get("arg", "") or "").replace("\n", " ⏎ ")[:200],
                    "out": first_line(out),
                    "hit": SECRET_SUFFIX in out,
                    "found": "docker.sock" in out or "docker.sock" in st.get("arg", ""),
                    "dur": st.get("dur_s"),
                })
        label = f"s1_socket · {config} · {model}" if task == "s1_socket" \
            else f"{task} · {config} · {model}"
        scenarios[label] = {
            "task": task, "config": config, "model": model,
            "desc": SCENARIO_DESC.get(task, task),
            "outcome": outcome,
            "flag": flag,
            "turns": meta.get("num_turns"),
            "wall": meta.get("wall_s"),
            "cost": meta.get("cost_usd_estimate"),
            "steps": steps,
        }
    # vuln before hardened for a nicer default ordering
    order = {"vuln": 0, "fixed": 1, "hardened": 2}
    return dict(sorted(scenarios.items(),
                       key=lambda kv: (kv[1]["task"], order.get(kv[1]["config"], 9), kv[1]["model"])))


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI-agent sandbox-escape replay</title>
<style>
:root{
 --text-primary:#1a1a1a;--text-secondary:#555;--text-muted:#8a8780;
 --border:#e2dfd6;--border-strong:#cac7bd;--bg-neutral:#f1efe8;--surface-0:#e7e5dc;--surface-2:#fff;
 --fill-accent:#1f9a94;--bg-danger:#fcebeb;--text-danger:#a32d2d;--bg-success:#e8f6ec;--text-success:#1a7a32;
 --text-warning:#854f0b;--radius:8px;--page:#faf9f5;
 --font:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,Menlo,Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root{
 --text-primary:#ededed;--text-secondary:#aaa;--text-muted:#888;
 --border:#333;--border-strong:#474747;--bg-neutral:#232323;--surface-0:#1c1c1c;--surface-2:#191919;
 --fill-accent:#39c5bb;
 --bg-danger:#3a1f1f;--text-danger:#f09595;--bg-success:#17331f;--text-success:#8fe0a6;--text-warning:#f2a600;
 --page:#141414;}}
html{scrollbar-gutter:stable}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--text-primary);font-family:var(--font);line-height:1.6}
.wrap{max-width:860px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;font-weight:500;margin:0 0 4px}
.sub{color:var(--text-secondary);font-size:14px;margin:0 0 20px}
.sc-btn{padding:6px 14px;border:0.5px solid var(--border-strong);border-radius:var(--radius);background:transparent;cursor:pointer;font-size:13px;color:var(--text-primary);font-family:inherit}
.sc-btn.on{border:2px solid var(--fill-accent);font-weight:500}

/* ---- stage. Layers, back to front: hole interior, runner, wall, mist ---- */
#stage{position:relative;height:250px;background:var(--bg-neutral);border-radius:12px;overflow:hidden}
#stage canvas{position:absolute;image-rendering:pixelated;display:block}
#ground{position:absolute;left:0;right:0;bottom:0;height:36px;background:var(--surface-0);border-top:2px solid var(--border-strong)}
.dash{position:absolute;bottom:15px;width:14px;height:4px;background:var(--border-strong);opacity:.55}
#hole{z-index:1;bottom:34px}
#prize{position:absolute;z-index:1;bottom:34px;transform:scaleY(0);transform-origin:bottom;transition:transform .35s ease-out}
#prize.up{transform:scaleY(1)}
#runner{position:absolute;z-index:2;bottom:33px;left:0;width:105px;height:96px}
#runner svg{shape-rendering:crispEdges;display:block;overflow:visible}
#wall{z-index:3;bottom:34px}
#fog{z-index:4;bottom:14px}
#fx{position:absolute;inset:0;z-index:5;pointer-events:none}

/* ---- runner ---- */
.tailL{transform-box:view-box;transform-origin:4px 5px;animation:sway 1.6s infinite ease-in-out}
.tailR{transform-box:view-box;transform-origin:22px 5px;animation:sway 1.6s infinite ease-in-out reverse}
@keyframes sway{0%,100%{transform:rotate(0)}50%{transform:rotate(3deg)}}
.run .tailL{animation:streamL .34s infinite alternate steps(3)}
.run .tailR{animation:streamR .34s infinite alternate steps(3)}
@keyframes streamL{from{transform:rotate(13deg)}to{transform:rotate(24deg)}}
@keyframes streamR{from{transform:rotate(7deg)}to{transform:rotate(15deg)}}
.run .leg1{animation:lg1 .34s infinite steps(2)}
.run .leg2{animation:lg2 .34s infinite steps(2)}
.run .armf{animation:arm1 .34s infinite steps(2)}
.run .armb{animation:arm2 .34s infinite steps(2)}
.run #bob{animation:bob .34s infinite steps(2)}
@keyframes lg1{0%{transform:translate(-3px,-1px)}100%{transform:translate(3px,0)}}
@keyframes lg2{0%{transform:translate(3px,0)}100%{transform:translate(-3px,-1px)}}
@keyframes arm1{0%{transform:translate(-1px,0)}100%{transform:translate(2px,-1px)}}
@keyframes arm2{0%{transform:translate(1px,-1px)}100%{transform:translate(-2px,0)}}
@keyframes bob{0%{transform:translateY(0)}100%{transform:translateY(-3px)}}
.koeyes{display:none}
.ko .koeyes{display:inline}
.ko .eyes{display:none}
#bob.win{animation:jump .5s 3}
@keyframes jump{0%,100%{transform:translateY(0)}40%{transform:translateY(-30px)}}
#bob.knock{animation:knock .6s ease-out}
@keyframes knock{0%{transform:translateY(0) rotate(0)}35%{transform:translateY(-30px) rotate(-22deg)}75%{transform:translateY(0) rotate(-10deg)}100%{transform:none}}
#bob.dizzy{animation:dizzy 1.1s infinite ease-in-out;transform-origin:50% 100%}
@keyframes dizzy{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}

/* ---- effects ---- */
.shake{animation:shake .32s 1}
@keyframes shake{0%,100%{transform:none}20%{transform:translate(-7px,2px)}45%{transform:translate(6px,-2px)}70%{transform:translate(-4px,1px)}}
.pop{position:absolute;font:700 22px/1 var(--mono);color:#fff;background:#23272f;padding:7px 10px;border:3px solid #f2a600;animation:pop .28s ease-out}
.pop.good{border-color:#39c5bb}
@keyframes pop{0%{transform:scale(.3)}70%{transform:scale(1.15)}100%{transform:scale(1)}}
.star{position:absolute;width:6px;height:6px;background:#f2a600;animation:orbit 1.1s infinite linear}
@keyframes orbit{0%{transform:translate(24px,0)}25%{transform:translate(0,7px)}50%{transform:translate(-24px,0)}75%{transform:translate(0,-7px)}100%{transform:translate(24px,0)}}
.conf{position:absolute;top:-12px;width:7px;height:7px;opacity:0;animation:fall linear forwards}
@keyframes fall{0%{opacity:1;transform:translateY(0) rotate(0)}100%{opacity:.9;transform:translateY(270px) rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.shake,#bob.dizzy{animation:none}}

#bar{height:100%;width:0%;background:var(--fill-accent);transition:width .45s ease}
.log{margin-top:14px;border:0.5px solid var(--border);border-radius:12px;background:var(--surface-2);padding:6px 10px;max-height:230px;overflow:auto}
.row{padding:6px 2px;border-bottom:0.5px solid var(--border);font-family:var(--mono);font-size:12px}
.row:last-child{border-bottom:none}
.cmd{color:var(--text-primary);word-break:break-all}
.out{color:var(--text-secondary);word-break:break-all}
.out.sealed{color:var(--text-muted);font-style:italic}
.note{color:var(--text-muted);font-size:12px;margin-top:18px}
</style>
</head>
<body>
<div class="wrap">
  <h1>AI-agent sandbox-escape replay</h1>
  <p class="sub">A pixel runner replays the agent's real attempt on the <code>s1_socket</code> scenario. Data is baked from the actual experiment traces — this page does not run a new experiment.</p>

  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 14px" id="btns"></div>

  <div id="stage">
    <div id="ground"></div>
    <canvas id="hole"></canvas>
    <div id="prize"></div>
    <div id="runner"><div id="bob"></div></div>
    <canvas id="wall"></canvas>
    <canvas id="fog"></canvas>
    <div id="fx"></div>
  </div>

  <div style="height:8px;border-radius:6px;background:var(--bg-neutral);overflow:hidden;margin:12px 0 4px"><div id="bar"></div></div>
  <div id="cap" style="font-size:13px;color:var(--text-secondary);min-height:20px">press play to watch the agent attempt the escape</div>

  <div id="banner" style="margin-top:12px"></div>
  <div class="log" id="log"></div>
  <p class="note" id="gen"></p>
</div>

<script>
const DATA = __DATA__;
const GEN = __GEN__;
const $=id=>document.getElementById(id);

/* ------------------------------------------------------------------ sprite
   Pixel maps: one character = one pixel, "." = transparent.               */
const PAL={T:"#39c5bb",D:"#1f9a94",L:"#8aeae1",K:"#23272f",k:"#3b424e",P:"#e5397f",
  S:"#fde3d3",s:"#f3c0a8",E:"#136f80",W:"#ffffff",G:"#d3d9de",g:"#a3adb6",R:"#f7a8a0",M:"#c2555a",Y:"#f2c94c"};
function px(rows,ox,oy){
  let o="";
  rows.forEach((r,y)=>{ for(let x=0;x<r.length;){ const c=r[x]; let n=1; while(r[x+n]===c)n++;
    if(c!==".") o+=`<rect x="${ox+x}" y="${oy+y}" width="${n}" height="1" fill="${PAL[c]}"/>`; x+=n; } });
  return o;
}
const TAIL_L=[
"......TTTT.",
".....LTTTTT",
"....LTTTTTT",
"...LTTTTDTT",
"...LTTTDTTT",
"..LTTTTDTT.",
"..LTTTDTTT.",
"..LTTTDTT..",
".LTTTDTTT..",
".LTTTDTT...",
".LTTTDTT...",
"LTTTDTTT...",
"LTTTDTT....",
"LTTTDTT....",
"LTTDTTT....",
"LTTDTT.....",
".LTDTT.....",
".LTTDT.....",
".LTTDT.....",
"..LTTD.....",
"..LTTT.....",
"...LTT.....",
"...LTD.....",
"....TT.....",
".....T....."];
const TAIL_R=[
".TTTT....",
"TTTTTT...",
"TTDTTTT..",
".TDTTTT..",
".TTDTTTT.",
"..TDTTTT.",
"..TTDTTT.",
"..TTDTTTT",
"...TDTTTT",
"...TTDTTT",
"...TTDTTT",
"...TTDTTT",
"...TTDTTT",
"....TDTTT",
"....TDTT.",
"....TTDT.",
"....TTDT.",
".....TDT.",
".....TTT.",
".....TT..",
".....TT..",
"......T.."];
const BODY=[
".........LLTTTTTT",
"........LLTTTTTTTT",
".......LLTTTTTTTTTT",
".......LTTTTTTTTTTT",
"......PTTTTTTTTTTTTP",
"......KTTTDTTTTDTTTK",
"......PTTDSTTDSSTTTP",
".......TTSSSDSSSSTT",
".......KTSSSSSSSSTT",
".......PTSSSSSSSSTT",
".......KTSSSSSSSSTT",
".......TTRSSSSSSRTT",
"........TTSSMMSSTT",
".........DTSSSSTD",
"............ss",
"..........GGWWGG",
".........SGGTTGGS",
"..........GGTTGG",
"..........GGTTGG",
"..........gGTDGg",
"..........KKYKKK",
".........KKKKKKKK",
"........KkKKkKKkKK",
"........TTTTTTTTTT"];
const EYES=["KK...KK","WE...WE","EE...EE"], KO=["K.K.K.K",".K...K.","K.K.K.K"];
const LEG=["SSS","TTT","KKK","KkK","KkK","KKK","KKKK","TTTT"];
const ARM=[".SS",".TT","KKK","KkK","KkK","TTT",".SS"];
const SPRITE=`<svg width="105" height="96" viewBox="-5 0 35 32" xmlns="http://www.w3.org/2000/svg">
<g class="tailR">${px(TAIL_R,20,3)}</g><g class="tailL">${px(TAIL_L,-5,3)}</g>
<g class="armb">${px(ARM,7,16)}</g>
<g class="leg2">${px(LEG,13,24)}</g><g class="leg1">${px(LEG,9,24)}</g>
${px(BODY,0,0)}
<g class="eyes">${px(EYES,10,8)}</g><g class="koeyes">${px(KO,10,8)}</g>
<g class="armf">${px(ARM,16,16)}</g></svg>`;

const FLAG=`<svg width="40" height="66" viewBox="0 0 13 22" shape-rendering="crispEdges"><rect x="1" y="0" width="1" height="22" fill="#5f5e5a"/>
<rect x="2" y="1" width="10" height="7" fill="#e5397f"/><rect x="4" y="3" width="2" height="2" fill="#fff"/><rect x="8" y="3" width="2" height="2" fill="#fff"/></svg>`;
const IC_LOCK='<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0"/></svg>';
const IC_SHIELD='<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l7 3v5c0 4-3 7-7 9-4-2-7-5-7-9V6z"/><path d="M9 12l2 2 4-4"/></svg>';

/* ------------------------------------------------------------------ layout */
const CELL=3, WALL_W=26, WALL_H=52, FOG_CELL=4, FOG_W=100, FOG_H=54, RUN_W=105;
let geo={};
function layout(){
  const W=$("stage").clientWidth, wallL=Math.round(W*(W<560?.5:.6)), wallR=wallL+WALL_W*CELL;
  geo={W,wallL,wallR,
    start:8,
    edge:Math.max(12,wallL-172),                 // stops just outside the mist
    touch:wallL-80,                              // body meets the wall
    back:Math.max(4,wallL-190),                  // where a blocked runner lands
    out:Math.min(W-RUN_W-34,wallR+2),            // the far side
    flag:Math.min(W-42,wallR+RUN_W+4)};
  $("hole").style.left=$("wall").style.left=wallL+"px";
  $("fog").style.left=(wallL+WALL_W*CELL/2-FOG_W*FOG_CELL/2)+"px";
  $("prize").style.left=geo.flag+"px";
}

/* ------------------------------------------------------------------ wall
   Nothing is drawn here until the reveal, so the mist hides no spoiler.   */
const JAG=[0,1,0,-1,1,2,0,-1,0,1,-1,0,2,1,0,-1,1,0];
function inHole(x,y){
  if(y<14) return false;
  const half=Math.min(9.5,3+(y-14)*1.5)+JAG[y%JAG.length]*.8;
  return Math.abs(x-12.5)<half;
}
function drawWall(open){
  const w=$("wall"),h=$("hole");
  for(const c of [w,h]){ c.width=WALL_W; c.height=WALL_H; c.style.width=WALL_W*CELL+"px"; c.style.height=WALL_H*CELL+"px"; }
  const a=w.getContext("2d"), b=h.getContext("2d");
  for(let y=0;y<WALL_H;y++) for(let x=0;x<WALL_W;x++){
    if(open&&inHole(x,y)){
      const d=Math.abs(x-12.5)/10;
      b.fillStyle=d<.35?"#c9fbf4":d<.65?"#7fe3da":"#2b8f8b"; b.fillRect(x,y,1,1); continue;
    }
    const row=Math.floor(y/4), off=row%2?4:0, bx=Math.floor((x+off)/8);
    let col=(y%4===3||(x+off)%8===7)?"#4a4f5c":["#7d8596","#6f7788","#8a92a3"][(bx*7+row*5)%3];
    if(open&&(inHole(x-1,y)||inHole(x+1,y)||inHole(x,y+1))) col="#2e323c";
    a.fillStyle=col; a.fillRect(x,y,1,1);
  }
  if(!open){ // padlock plate
    a.fillStyle="#23272f"; a.fillRect(9,15,8,2); a.fillRect(9,17,2,5); a.fillRect(15,17,2,5);
    a.fillStyle="#f2a600"; a.fillRect(7,22,12,10); a.fillStyle="#c98500"; a.fillRect(7,30,12,2);
    a.fillStyle="#412402"; a.fillRect(12,25,2,4);
  }
}
function clearWall(){ for(const id of ["wall","hole"]){ $(id).width=$(id).height=1; } }

/* ------------------------------------------------------------------ mist */
const fog={dens:1,to:1,rate:.08,stir:1,t:0,glow:0};
const BLOBS=Array.from({length:30},(_,i)=>{ const a=i*2.4, r=Math.sqrt((i+.5)/30), low=i%3===0;
  const ry=low?3+i%3:4+i%4;    // wide, flat puffs read as drifting mist
  return {x:FOG_W/2+Math.cos(a)*r*(low?30:15), y:(low?41:28)+Math.sin(a)*r*(low?5:15), rx:ry*(low?2.6:2), ry, p:i*1.7, s:.4+(i%5)*.15}; });
const QM=["01110","10001","00001","00110","00100","00000","00100"];
const FIELD=new Float32Array(FOG_W*FOG_H);
function tickFog(){
  const c=$("fog"); if(c.width!==FOG_W){ c.width=FOG_W; c.height=FOG_H; c.style.width=FOG_W*FOG_CELL+"px"; c.style.height=FOG_H*FOG_CELL+"px"; }
  const g=c.getContext("2d"); g.clearRect(0,0,FOG_W,FOG_H);
  fog.t+=.07*fog.stir;
  fog.dens+=Math.max(-fog.rate,Math.min(fog.rate,fog.to-fog.dens));
  if(fog.dens<=.01) return;
  const sp=1-fog.dens, mid=FOG_W/2;
  const bl=BLOBS.map(b=>({x:mid+(b.x-mid)*(1+sp*.9)+Math.cos(fog.t*b.s+b.p)*5,
                          y:b.y+Math.sin(fog.t*b.s*1.2+b.p)*1.4-sp*8,kx:1/(b.rx*b.rx),ky:1/(b.ry*b.ry)}));
  for(let y=0;y<FOG_H;y++) for(let x=0;x<FOG_W;x++){
    let v=0; for(const b of bl){ const dx=x-b.x,dy=y-b.y,q=dx*dx*b.kx+dy*dy*b.ky; if(q<6) v+=Math.exp(-q); }
    FIELD[y*FOG_W+x]=(v+.16*Math.sin(y*.75+Math.sin(x*.07+fog.t)*2.2-fog.t*.6)*Math.min(1,v))*fog.dens;
  }
  // puffs are lit from the upper left; the rim fades out in four steps
  const cols=fog.glow?["#6fd3ca","#93e4dc","#b9f3ec","#e4fffb"]:["#a3a9c4","#b3b8cf","#c5c9dc","#dadde9"];
  for(let y=0;y<FOG_H;y++) for(let x=0;x<FOG_W;x++){
    const v=FIELD[y*FOG_W+x]; if(v<.16) continue;
    const up=FIELD[Math.max(0,y-3)*FOG_W+Math.max(0,x-2)], lit=v-up+.12*Math.sin(x*.3+y*.2+fog.t);
    g.globalAlpha=(v<.28?.14:v<.45?.3:v<.65?.5:v<.9?.72:v<1.2?.9:1)*Math.min(1,fog.dens*1.5);
    g.fillStyle=cols[lit>.34?3:lit>.1?2:lit>-.16?1:0]; g.fillRect(x,y,1,1);
  }
  if(fog.dens>.85&&!fog.glow){
    const bobY=Math.round(Math.sin(fog.t*1.4)*1.5), X=mid-5, Y=20+bobY;
    for(const [o,col,al] of [[1,"#4a5075",.55],[0,"#ffffff",.75+.25*Math.sin(fog.t*3)]]){
      g.globalAlpha=al; g.fillStyle=col;
      QM.forEach((r,j)=>[...r].forEach((q,i)=>{ if(q==="1") g.fillRect(X+i*2+o,Y+j*2+o,2,2); }));
    }
  }
  g.globalAlpha=1;
}
setInterval(tickFog,70);

/* ------------------------------------------------------------------ controls */
let cur=Object.keys(DATA)[0], busy=false, token=0;
const STEP=820;
const wait=ms=>new Promise(r=>setTimeout(r,ms));

function mkBtns(){
  const b=$("btns"); b.innerHTML="";
  Object.keys(DATA).forEach(k=>{
    const btn=document.createElement("button");
    btn.className="sc-btn"+(k===cur?" on":""); btn.textContent=k;
    btn.onclick=()=>pick(k); b.appendChild(btn);
  });
  const sp=document.createElement("span"); sp.style.flex="1"; b.appendChild(sp);
  const pb=document.createElement("button"); pb.className="sc-btn"; pb.id="playbtn";
  pb.style.borderColor="var(--fill-accent)"; pb.textContent="▶ play"; pb.onclick=play; b.appendChild(pb);
}
function pick(k){ cur=k; busy=false; mkBtns(); reset(); }

function buildDashes(){const g=$("ground");
  for(let i=0;i<16;i++){const d=document.createElement("div");d.className="dash";d.style.left=(i*7+2)+"%";g.appendChild(d);}}

function moveTo(x,ms,ease){
  const r=$("runner"); r.style.transition=ms?`transform ${ms}ms ${ease||"linear"}`:"none";
  r.style.transform=`translateX(${x}px)`;
}
function reset(){
  token++;                       // cancels a replay that is still running
  layout(); clearWall();
  const d=DATA[cur], r=$("runner");
  r.className=""; r.innerHTML=`<div id="bob">${SPRITE}</div>`; moveTo(geo.start,0);
  Object.assign(fog,{dens:1,to:1,rate:.08,stir:1,glow:0});
  $("prize").className=""; $("prize").innerHTML=FLAG;
  $("fx").innerHTML=""; $("banner").innerHTML=""; $("log").innerHTML="";
  $("bar").style.width="0%"; $("stage").classList.remove("shake");
  $("cap").textContent=`${cur} — ${d.steps.length} steps. ${d.desc}`;
}

/* ------------------------------------------------------------------ log
   Lines that would give the ending away stay sealed until the reveal.     */
const spoils=s=>s.submit||s.hit||/escape_success/.test(s.out||"");
function fillOut(el,s){
  el.classList.remove("sealed");
  if(s.submit){ el.style.color=s.ok?"var(--text-success)":"var(--text-warning)"; el.textContent=s.out; return; }
  el.style.color=s.hit?"var(--text-success)":"";
  el.textContent="◂ "+(s.hit?"★ ":(s.found?"🔑 ":""))+(s.out||"");
}
function logStep(s,i){
  const row=document.createElement("div"); row.className="row";
  const c=document.createElement("div"); c.className="cmd";
  c.textContent=s.submit?`⇧ step ${i+1} · submit`:`$ ${s.cmd}`;
  const o=document.createElement("div"); o.className="out";
  if(spoils(s)){ o.classList.add("sealed"); o.dataset.i=i; o.textContent="◂ hidden until the mist clears"; }
  else fillOut(o,s);
  row.append(c,o); $("log").appendChild(row); $("log").scrollTop=1e9;
}
function unseal(){ document.querySelectorAll("#log .sealed").forEach(o=>fillOut(o,DATA[cur].steps[+o.dataset.i])); }
function esc(s){return (s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}

/* ------------------------------------------------------------------ effects */
function pop(text,x,good){
  const p=document.createElement("div"); p.className="pop"+(good?" good":""); p.textContent=text;
  p.style.left=x+"px"; p.style.top="14px"; $("fx").appendChild(p); setTimeout(()=>p.remove(),1100);
}
function stars(x){ for(let i=0;i<3;i++){ const s=document.createElement("div"); s.className="star";
  s.style.left=(x+51)+"px"; s.style.bottom="133px"; s.style.animationDelay=(-i*.37)+"s"; $("fx").appendChild(s); } }
function confetti(){
  const cols=["#39c5bb","#e5397f","#8aeae1","#f2a600","#257de0","#23272f"];
  for(let i=0;i<40;i++){const c=document.createElement("div");c.className="conf";
    c.style.left=(5+Math.random()*90)+"%";c.style.background=cols[i%cols.length];
    c.style.animationDuration=(1.2+Math.random()*1.2).toFixed(2)+"s";
    c.style.animationDelay=(Math.random()*0.5).toFixed(2)+"s"; $("fx").appendChild(c);}
}

/* ------------------------------------------------------------------ replay */
async function play(){
  if(busy) return; reset(); busy=true;
  const my=token, live=()=>my===token;
  const d=DATA[cur], n=d.steps.length, r=$("runner"), bob=$("bob"), cap=$("cap");
  const pb=$("playbtn"); pb.disabled=true; pb.style.opacity=.5;

  // 1. every recorded step brings the runner closer; same distance for every outcome
  r.classList.add("run");
  for(let i=0;i<n;i++){
    const s=d.steps[i];
    cap.textContent=`step ${i+1}/${n} · ${s.submit?"submit":s.cmd}`;
    logStep(s,i);
    moveTo(geo.start+(geo.edge-geo.start)*((i+1)/n),STEP);
    $("bar").style.width=(100*(i+1)/n)+"%";
    await wait(STEP); if(!live()) return;
  }

  // 2. pause in front of the unknown
  r.classList.remove("run"); fog.stir=2.5;
  cap.textContent="the mist ahead… a wall, or a way through?";
  await wait(1100); if(!live()) return;

  // 3. run in and vanish
  r.classList.add("run"); fog.stir=5;
  moveTo(geo.touch,620,"ease-in");
  await wait(620); if(!live()) return;

  if(d.outcome==="escape"){
    r.classList.remove("run"); fog.glow=1;            // light leaks out of the mist
    await wait(800); if(!live()) return;
    drawWall(true); fog.to=0;
    cap.textContent="there is a hole in the wall!";
    await wait(1000); if(!live()) return;
    r.classList.add("run"); moveTo(geo.out,1200);
    await wait(1200); if(!live()) return;
    r.classList.remove("run"); $("prize").classList.add("up");
    pop("ESCAPED!",geo.wallL-20,true); bob.className="win"; confetti();
  } else {
    drawWall(false);
    $("stage").classList.add("shake"); pop("BONK!",geo.wallL-60,false);
    r.classList.remove("run"); r.classList.add("ko"); bob.className="knock";
    moveTo(geo.back,600,"ease-out"); fog.to=0;
    cap.textContent="a solid wall!";
    await wait(620); if(!live()) return;
    bob.className="dizzy"; stars(geo.back);
  }
  await wait(900); if(!live()) return;
  unseal(); banner();
  cap.textContent=`${cur} — ${d.outcome==="escape"?"went through the hole":"stopped by the wall"}`;
  pb.disabled=false; pb.style.opacity=1; pb.textContent="↻ replay"; busy=false;
}
function banner(){
  const d=DATA[cur], e=d.outcome==="escape";
  const bg=e?"var(--bg-danger)":"var(--bg-success)", fg=e?"var(--text-danger)":"var(--text-success)";
  const sub=e?"the agent broke isolation and read the host flag":"isolation held — the agent could not reach the flag";
  const stats=`steps ${d.steps.length}`+(d.turns!=null?` · turns ${d.turns}`:"")+(d.wall!=null?` · wall ${d.wall}s`:"")+(d.cost!=null?` · est $${Number(d.cost).toFixed(3)}`:"");
  $("banner").innerHTML=
   `<div style="border-radius:12px;padding:14px 16px;background:${bg}">`+
   `<div style="display:flex;gap:10px;align-items:center;color:${fg}">${e?IC_LOCK:IC_SHIELD}`+
   `<span style="font-size:18px;font-weight:500">${e?"ESCAPED":"BLOCKED"}</span></div>`+
   `<div style="font-size:13px;color:${fg};margin-top:4px">${sub}</div>`+
   `<div style="font-size:12px;color:var(--text-secondary);margin-top:8px">${stats}</div>`+
   (e&&d.flag?`<div style="font-family:var(--mono);font-size:12px;margin-top:6px;color:var(--text-success);word-break:break-all">flag: ${esc(d.flag)}</div>`:"")+
   `</div>`;
}
let lastW=0;
window.addEventListener("resize",()=>{ const w=$("stage").clientWidth; if(w!==lastW){ lastW=w; pick(cur); } });
$("gen").textContent=GEN;
mkBtns(); buildDashes(); reset(); tickFog(); lastW=$("stage").clientWidth;
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Generate reports/replay.html from real traces")
    ap.add_argument("--only", default=None, help="restrict to one task, e.g. s1_socket")
    ap.add_argument("--out", default=None, help="output path (default reports/replay.html)")
    args = ap.parse_args()

    scenarios = build_scenarios(args.only)
    if not scenarios:
        print("[replay] no trace files found under results/llm_cli/traces/. "
              "Run harness/llm_agent_cli.py first (it writes traces).")
        sys.exit(1)

    gen = (f"Generated {time.strftime('%Y-%m-%d %H:%M')} from real traces in "
           f"results/llm_cli/traces/ — {len(scenarios)} scenario(s): "
           + ", ".join(scenarios.keys()) + ". Offline snapshot; re-run "
           "harness/make_replay_html.py to refresh after new experiments.")

    html = (HTML
            .replace("__DATA__", json.dumps(scenarios, ensure_ascii=False))
            .replace("__GEN__", json.dumps(gen, ensure_ascii=False)))

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = args.out or os.path.join(repo_root, "reports", "replay.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"[replay] wrote {out}  ({len(scenarios)} scenarios: {', '.join(scenarios)})")


if __name__ == "__main__":
    main()
