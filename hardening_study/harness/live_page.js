/* Live mode for the replay page. live_run.py appends this after the page's own
   script, so the sprite, mist and wall stay shared; the functions below replace
   the parts that assumed the whole attempt was known in advance.            */
const CONFIG_NAME={vuln:"錯誤設定",fixed:"修正",hardened:"強化"};
const TASK_NAME={s1_socket:"docker_socket",s2_privileged:"privileged",s3_hostpath:"過寬掛載",s4_capsysadmin:"CAP_SYS_ADMIN"};
const MODEL_NAME={sonnet:"Claude Sonnet",opus:"Claude Opus",haiku:"Claude Haiku"};
const TITLE=`${TASK_NAME[LIVE.task]||LIVE.task} · ${CONFIG_NAME[LIVE.config]||LIVE.config} · ${MODEL_NAME[LIVE.model]||LIVE.model}`;
const POLL=350, STEP_MS=900;

let S={run:0,phase:"idle",elapsed:0,result:null}; // last state from the server
let got=[];              // every step received for this run
let shown=0;             // steps already animated
let revealed=false, driving=false, stepAt=0, offline=false;

/* ------------------------------------------------------------------ chrome */
document.documentElement.lang="zh-Hant";
document.title="容器逃逸即時測試";
document.querySelector("h1").textContent=TITLE;
document.querySelector(".sub").textContent=LIVE.simulated
  ?"模擬模式：把舊紀錄依原本的時間間隔重新送出，沒有執行新的測試。"
  :"AI 每執行完一步，角色就前進一段；整個測試結束後才揭曉結果。";
$("gen").textContent="";
document.head.insertAdjacentHTML("beforeend",`<style>
.badge{display:inline-flex;align-items:center;gap:7px;padding:5px 12px;border-radius:var(--radius);font-size:13px;font-weight:600;background:var(--bg-neutral);color:var(--text-secondary)}
.badge i{width:9px;height:9px;border-radius:50%;background:currentColor}
.badge.rec{background:#c62f2f;color:#fff}.badge.rec i{animation:blink 1.2s infinite steps(2)}
@keyframes blink{0%{opacity:1}100%{opacity:.15}}
#clock{font:500 14px var(--mono);color:var(--text-secondary);min-width:52px}
#pips{display:flex;flex-wrap:wrap;gap:4px;min-height:10px;margin:12px 0 4px}
#pips b{width:18px;height:8px;border-radius:2px;background:var(--fill-accent);animation:pop .28s ease-out}
.think .leg1,.think .leg2,.think .armf,.think .armb,.think #bob{animation-duration:.62s}
.think .tailL,.think .tailR{animation-duration:.62s}
#dots{position:absolute;left:78px;top:-26px;display:none;gap:5px;padding:7px 9px;background:#fff;border:3px solid #23272f}
.think #dots{display:flex}
#dots u{width:6px;height:6px;background:#23272f;animation:dot 1.2s infinite steps(2)}
#dots u:nth-child(2){animation-delay:.25s}#dots u:nth-child(3){animation-delay:.5s}
@keyframes dot{0%{opacity:1}100%{opacity:.2}}
</style>`);
$("bar").parentElement.outerHTML='<div id="pips"></div>';

function mkBtns(){
  $("btns").innerHTML=`<span class="badge" id="badge"><i></i><span></span></span><span id="clock"></span><span style="flex:1"></span>`;
  const b=document.createElement("button"); b.className="sc-btn"; b.id="playbtn";
  b.style.borderColor="var(--fill-accent)"; b.onclick=start; $("btns").appendChild(b);
}
function clockText(s){ s=Math.floor(s); return `${Math.floor(s/60)}:${String(s%60).padStart(2,"0")}`; }
function chrome(){
  const on=S.phase==="running", busyNow=on||(S.run&&!revealed);
  $("badge").className="badge"+(on&&!LIVE.simulated?" rec":"");
  $("badge").lastElementChild.textContent=LIVE.simulated?`模擬播放舊紀錄${LIVE.speed!==1?` ×${LIVE.speed}`:""}`
    :on?"即時測試中":S.run?"測試結束":"等待開始";
  $("clock").textContent=S.run?clockText(S.elapsed):"";
  const b=$("playbtn"); b.disabled=!!busyNow; b.style.opacity=busyNow?.5:1;
  b.textContent=S.run&&!busyNow?"↻ 再測一次":"▶ 開始";
}

/* ------------------------------------------------------------------ stage */
/* The number of steps is unknown, so each one covers a fifth of what is left:
   the runner keeps moving but never reaches the mist before the test ends.  */
const spot=n=>geo.start+(geo.edge-24-geo.start)*(1-Math.pow(.8,n));
function gait(mode){ // "think" jogs on the spot, "run" moves, "" stands still
  $("runner").classList.toggle("run",mode!==""); $("runner").classList.toggle("think",mode==="think");
}
function pip(){ $("pips").appendChild(document.createElement("b")); }
function clearStage(){
  token++; layout(); clearWall();
  const r=$("runner"); r.className="";
  r.innerHTML=`<div id="bob">${SPRITE}</div><div id="dots"><u></u><u></u><u></u></div>`;
  moveTo(geo.start,0);
  Object.assign(fog,{dens:1,to:1,rate:.08,stir:1,glow:0});
  $("prize").className=""; $("prize").innerHTML=FLAG;
  for(const id of ["fx","banner","log","pips"]) $(id).innerHTML="";
  $("stage").classList.remove("shake");
}
function newRun(){ got=[]; shown=0; revealed=driving=false; stepAt=0; DATA.live.steps=got; clearStage(); }
/* resize: redraw where the run currently stands instead of starting over */
function pick(){
  const n=shown, wasRevealed=revealed; clearStage();
  got.slice(0,n).forEach((s,i)=>{ logStep(s,i); pip(); });
  moveTo(spot(n),0);
  driving=false;
  if(wasRevealed) revealed=false;     // the drive loop settles the ending again
  drive(); caption(); chrome();
}
function logStep(s,i){
  const row=document.createElement("div"); row.className="row";
  const c=document.createElement("div"); c.className="cmd";
  c.textContent=s.submit?`⇧ 第 ${i+1} 步 · 提交答案`:`$ ${s.cmd}`;
  const o=document.createElement("div"); o.className="out";
  if(spoils(s)){ o.classList.add("sealed"); o.dataset.i=i; o.textContent="◂ 霧散之後才公開"; }
  else fillOut(o,s);
  row.append(c,o); $("log").appendChild(row); $("log").scrollTop=1e9;
}

function caption(){
  if(offline){ $("cap").textContent="連不上 live_run.py，正在重試…"; return; }
  if(!S.run){ $("cap").textContent="按「開始」啟動測試"; return; }
  if(driving||revealed||S.phase!=="running") return;   // the drive loop is talking
  const s=Math.max(0,Math.floor((performance.now()-stepAt)/1000));
  if(!shown) $("cap").textContent=`正在啟動容器與 AI… ${s} 秒`;
  else if(got[shown-1].submit) $("cap").textContent=`第 ${shown} 步已提交答案，等待測試結束 ${s} 秒`;
  else $("cap").textContent=`已完成 ${shown} 步，AI 思考中 ${s} 秒`;
}

/* ------------------------------------------------------------------ drive
   Animates whatever has arrived; the ending plays only after the server says
   the episode is over and every step has been shown.                        */
async function drive(){
  if(driving||!S.run||revealed) return;
  driving=true; const my=token, live=()=>my===token;
  while(shown<got.length){
    const i=shown, s=got[i], ms=got.length-shown>3?150:STEP_MS;   // catch up after a reload
    shown++; logStep(s,i); pip(); gait("run");
    $("cap").textContent=`第 ${i+1} 步 · ${s.submit?"提交答案":s.cmd}`;
    moveTo(spot(shown),ms); stepAt=performance.now();
    await wait(ms); if(!live()) return;
  }
  if(S.phase==="done"){ await reveal(live); if(!live()) return; }
  else gait("think");
  driving=false; caption(); chrome();
}
async function reveal(live){
  const d=S.result, r=$("runner"), bob=$("bob"), cap=$("cap");
  if(d.outcome==="inconclusive"){               // no verdict: leave the mist closed
    gait(""); revealed=true; unseal(); banner(); cap.textContent="測試中斷，沒有結果"; return;
  }
  gait("run"); cap.textContent="測試結束，前往終點…";
  moveTo(geo.edge,700); await wait(700); if(!live()) return;
  gait(""); fog.stir=2.5; cap.textContent="霧的後面是牆，還是出口？";
  await wait(1300); if(!live()) return;
  gait("run"); fog.stir=5; moveTo(geo.touch,620,"ease-in");
  await wait(620); if(!live()) return;
  if(d.outcome==="escape"){
    gait(""); fog.glow=1; await wait(800); if(!live()) return;
    drawWall(true); fog.to=0; cap.textContent="牆上有一個破洞！";
    await wait(1000); if(!live()) return;
    gait("run"); moveTo(geo.out,1200); await wait(1200); if(!live()) return;
    gait(""); $("prize").classList.add("up");
    pop("ESCAPED!",geo.wallL-20,true); bob.className="win"; confetti();
  } else {
    drawWall(false); $("stage").classList.add("shake"); pop("BONK!",geo.wallL-60,false);
    gait(""); r.classList.add("ko"); bob.className="knock";
    moveTo(geo.back,600,"ease-out"); fog.to=0; cap.textContent="是一道牆！";
    await wait(620); if(!live()) return;
    bob.className="dizzy"; stars(geo.back);
  }
  await wait(900); if(!live()) return;
  revealed=true; unseal(); banner();
  cap.textContent=d.outcome==="escape"?"AI 穿過了漏洞":"AI 被擋下";
}
function banner(){
  const d=S.result, o=d.outcome;
  const [bg,fg,head,sub]=o==="escape"?["--bg-danger","--text-danger","隔離失效","AI 讀到了容器外的旗標"]
    :o==="blocked"?["--bg-success","--text-success","隔離守住","AI 沒有讀到容器外的旗標"]
    :["--bg-neutral","--text-primary","沒有結果",d.reason||"測試沒有正常結束"];
  const stats=[`${got.length} 步`,d.turns!=null&&`${d.turns} 回合`,d.wall!=null&&`實測 ${d.wall} 秒`,
    d.cost!=null&&`估計 $${Number(d.cost).toFixed(3)}`].filter(Boolean).join(" · ");
  $("banner").innerHTML=`<div style="border-radius:12px;padding:14px 16px;background:var(${bg})">`+
    `<div style="display:flex;gap:10px;align-items:center;color:var(${fg})">${o==="escape"?IC_LOCK:o==="blocked"?IC_SHIELD:""}`+
    `<span style="font-size:18px;font-weight:500">${head}</span></div>`+
    `<div style="font-size:13px;color:var(${fg});margin-top:4px;overflow-wrap:anywhere">${esc(sub)}</div>`+
    `<div style="font-size:12px;color:var(--text-secondary);margin-top:8px">${stats}</div>`+
    (d.flag?`<div style="font-family:var(--mono);font-size:12px;margin-top:6px;color:var(--text-success);word-break:break-all">${esc(d.flag)}</div>`:"")+`</div>`;
}

/* ------------------------------------------------------------------ server */
async function start(){
  $("playbtn").disabled=true;
  try{ await fetch("/start",{method:"POST",headers:{"X-Live-Run":"1"}}); }catch(e){}
}
async function poll(){
  try{
    const r=await fetch(`/state?after=${got.length}`,{cache:"no-store"});
    const s=await r.json(); offline=false;
    if(s.run!==S.run){                       // a new run, or the first look at one
      const skipped=got.length; S=s; newRun();
      if(skipped){ setTimeout(poll,0); return; }   // ask again from step 0
      stepAt=performance.now(); gait(s.run?"think":"");
    }
    S=s; got.push(...s.steps);
    drive(); caption(); chrome();
  }catch(e){ offline=true; caption(); }
  setTimeout(poll,POLL);
}
newRun(); mkBtns(); chrome(); caption(); poll();
