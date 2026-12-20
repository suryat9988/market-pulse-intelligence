"use strict";
const $ = id => document.getElementById(id);
let state=null, activeView="monitor", selectedSymbol="", range=60, populatedRun="", actionPending=false, captureError="";
let runs=[], studyResult=null, reviewSequence=0, reviewedRun="", preferredRun="";
const fmt=(v,d=2)=>v===null||v===undefined||!Number.isFinite(Number(v))?"—":Number(v).toFixed(d);
const ms=v=>v===null||v===undefined?"—":fmt(v,1)+" ms";
const horizonName=h=>h==="close"?"16:00 ET":h==="utc_day_end"?"UTC day end":h==="24h"?"24h":h+"m";
const stamp=v=>v?new Date(v).toISOString().slice(0,19).replace("T"," "):"—";
const num=v=>Number(v||0).toLocaleString();
const tone=v=>v>0?"positive":v<0?"negative":"";
const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;};
function appendRow(body,cells,tones={}){
  const tr=el("tr");cells.forEach((v,i)=>tr.append(el("td",v,tones[i])));body.append(tr);
}
function emptyRow(body,n,msg){const tr=el("tr"),td=el("td",msg,"table-empty");td.colSpan=n;tr.append(td);body.append(tr);}
async function api(path,body){
  const response=await fetch(path,body===undefined?{cache:"no-store"}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw Error(data.error||"Local API request failed.");
  return data;
}
function showView(view){
  if(!["monitor","latency","research","settings"].includes(view))return;
  activeView=view;document.querySelectorAll(".view").forEach(node=>node.hidden=node.id!==view);
  document.querySelectorAll(".nav-item").forEach(node=>{const active=node.dataset.view===view;node.classList.toggle("active",active);if(active)node.setAttribute("aria-current","page");else node.removeAttribute("aria-current");});
  $("view-name").textContent=view[0].toUpperCase()+view.slice(1);
  if(view==="research")refreshResearch();
  requestAnimationFrame(renderCharts);
  window.scrollTo({top:0,behavior:"instant"});
}
document.querySelectorAll("[data-view]").forEach(node=>node.addEventListener("click",()=>showView(node.dataset.view)));
function selectSymbol(symbol){
  selectedSymbol=symbol;$("symbol").value=symbol;
  document.querySelectorAll(".watch-card").forEach(node=>{const active=node.dataset.symbol===symbol;node.classList.toggle("selected",active);node.setAttribute("aria-pressed",String(active));});
  renderCharts();
}
$("symbol").addEventListener("change",()=>selectSymbol($("symbol").value));
document.querySelectorAll("[data-range]").forEach(node=>node.addEventListener("click",()=>{
  range=Number(node.dataset.range);document.querySelectorAll("[data-range]").forEach(n=>{const active=Number(n.dataset.range)===range;n.classList.toggle("selected",active);n.setAttribute("aria-pressed",String(active));});renderCharts();
}));
function chart(id,rows,key,threshold,highlight=null){
  const canvas=$(id),r=canvas.getBoundingClientRect(),dpr=Math.min(window.devicePixelRatio||1,2),w=r.width,h=r.height;
  if(w<80||h<70)return;
  canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  const ctx=canvas.getContext("2d");ctx.scale(dpr,dpr);
  const left=55,right=w-13,top=13,bottom=h-26;
  const pts=rows.map(x=>x[key]).filter(v=>v!==null&&v!==undefined&&Number.isFinite(v));
  ctx.font="11px system-ui";ctx.fillStyle="#91a1b6";
  if(!pts.length){
    ctx.strokeStyle="#253346";for(let j=0;j<4;j++){const py=top+j*(bottom-top)/3;ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(right,py);ctx.stroke();}
    ctx.textAlign="center";ctx.fillStyle="#91a1b6";ctx.font="12px system-ui";
    ctx.fillText(key==="score"?"Awaiting a complete observation window":"Waiting for actual market bars",w/2,h/2);
    canvas.onpointermove=null;canvas.onpointerleave=null;return;
  }
  let min=Math.min(...pts),max=Math.max(...pts);
  if(key==="score"){min=Math.min(min,-threshold);max=Math.max(max,threshold);}
  const pad=Math.max((max-min)*.08,key==="score"?.1:.01);min-=pad;max+=pad;
  const x=i=>left+i/Math.max(1,rows.length-1)*(right-left),y=v=>bottom-(v-min)/(max-min)*(bottom-top);
  ctx.textAlign="right";ctx.fillStyle="#91a1b6";ctx.font="10px system-ui";
  for(let j=0;j<=4;j++){const v=min+(max-min)*j/4,py=y(v);ctx.strokeStyle="#263346";ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(right,py);ctx.stroke();ctx.fillText(fmt(v,key==="score"?1:2),left-6,py+3);}
  if(key==="score"){ctx.setLineDash([4,4]);ctx.strokeStyle="#768ba4";for(const v of [-threshold,0,threshold]){ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();}ctx.setLineDash([]);}
  ctx.textAlign="center";const ticks=Math.min(rows.length,w<440?3:6);
  for(let j=0;j<ticks;j++){const i=ticks===1?0:Math.round(j*(rows.length-1)/(ticks-1));ctx.fillText(new Date(rows[i].time).toISOString().slice(11,16),x(i),h-6);}
  ctx.strokeStyle=key==="score"?"#55d9bd":"#78b9f5";ctx.lineWidth=1.8;ctx.beginPath();let active=false;
  rows.forEach((v,i)=>{if(v[key]===null||v[key]===undefined){active=false;return;}if(!active){ctx.moveTo(x(i),y(v[key]));active=true;}else ctx.lineTo(x(i),y(v[key]));});ctx.stroke();
  for(const i of rows.keys()){if(rows[i][key]===null||rows[i][key]===undefined)continue;if(pts.length===1||i===rows.length-1){ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(x(i),y(rows[i][key]),3,0,Math.PI*2);ctx.fill();}}
  if(highlight!==null&&rows[highlight]&&rows[highlight][key]!==null){
    const px=x(highlight);ctx.strokeStyle="#92a7b7";ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(px,top);ctx.lineTo(px,bottom);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle=key==="score"?"#55d9bd":"#78b9f5";ctx.beginPath();ctx.arc(px,y(rows[highlight][key]),4,0,Math.PI*2);ctx.fill();
  }
  canvas.onpointermove=event=>{
    const i=Math.min(rows.length-1,Math.max(0,Math.round((event.clientX-canvas.getBoundingClientRect().left-left)/(right-left)*(rows.length-1))));
    const row=rows[i];const target=$(key==="score"?"warmup":"price-info");
    target.textContent=stamp(row.time)+" UTC · "+(key==="score"?"score "+fmt(row.score)+" · filter "+fmt(row.signal_bps)+" bp":"close $"+fmt(row.close)+" · volume "+num(row.volume));
    if(i!==highlight)chart(id,rows,key,threshold,i);
  };
  canvas.onpointerleave=()=>renderCharts();
}
function renderCharts(){
  if(!state||activeView!=="monitor")return;
  const selected=state.symbols.find(s=>s.symbol===selectedSymbol)||state.symbols[0];if(!selected)return;
  const rows=selected.rows.slice(-range);$("selected-ticker").textContent=selected.symbol;
  chart("price",rows,"close",state.config.threshold);chart("strength",rows,"score",state.config.threshold);
  $("price-info").textContent=selected.bar?"Last accepted bar "+stamp(selected.bar.time)+" UTC · close $"+fmt(selected.bar.close)+" · delivery "+ms(selected.bar.age_ms):"No accepted bars yet. Start capture and wait for market events.";
  $("warmup").textContent=selected.warmup_bars>0?selected.warmup_bars+" more contiguous bars to the earliest possible pulse; threshold persistence is also required.":"Warm-up complete. Waiting for a qualifying signed run.";
}
window.addEventListener("resize",renderCharts);
function renderWatch(){
  const symbols=state.symbols.map(s=>s.symbol),select=$("symbol");
  if(Array.from(select.options).map(o=>o.value).join(",")!==symbols.join(",")){
    select.replaceChildren();for(const s of symbols){const o=el("option",s);o.value=s;select.append(o);}
  }
  if(!symbols.includes(selectedSymbol))selectedSymbol=symbols[0]||"";select.value=selectedSymbol;
  const current=Array.from($("watchlist").querySelectorAll(".watch-card")).map(b=>b.dataset.symbol);
  if(current.join(",")!==symbols.join(",")){
    $("watchlist").replaceChildren();
    for(const symbol of symbols){
      const card=el("button",undefined,"watch-card");card.type="button";card.dataset.symbol=symbol;
      const top=el("div",undefined,"watch-top"),mid=el("div",undefined,"watch-mid"),bottom=el("div",undefined,"watch-bottom");
      top.append(el("strong",symbol),el("small","Last trade"));
      mid.append(el("span","—","watch-price"),el("span","Score —","watch-score"));
      bottom.append(el("span","Age —","watch-age"),el("span","No observation","watch-time"));
      card.append(top,mid,bottom);card.addEventListener("click",()=>selectSymbol(symbol));$("watchlist").append(card);
    }
  }
  for(const s of state.symbols){
    const card=Array.from($("watchlist").querySelectorAll(".watch-card")).find(b=>b.dataset.symbol===s.symbol);
    if(!card)continue;
    const active=selectedSymbol===s.symbol;card.classList.toggle("selected",active);card.setAttribute("aria-pressed",String(active));
    const observed=state.capture_trades?s.trade:s.bar;
    card.querySelector(".watch-top small").textContent=state.capture_trades?"Last trade":"Last bar close";
    card.querySelector(".watch-price").textContent=observed?"$"+fmt(state.capture_trades?observed.price:observed.close):"—";
    const score=card.querySelector(".watch-score");score.textContent="Score "+fmt(s.latest_score);score.className="watch-score "+tone(s.latest_score);
    card.querySelector(".watch-age").textContent=observed?"Delivery "+ms(observed.age_ms):"No data";
    card.querySelector(".watch-time").textContent=observed?stamp(observed.time).slice(11)+" UTC":"Awaiting feed";
  }
}
function renderLatency(){
  const p=state.processing_ms;$("process-50").textContent=ms(p.p50);$("process-95").textContent=ms(p.p95);$("process-99").textContent=ms(p.p99);
  const batches=state.counts.committed_batches||0, observations=state.counts.observations||0;
  $("capture-load").textContent=state.capture_trades?"Trades + minute bars · ":"Minute bars only · ";
  $("capture-load").textContent+=num(observations)+" events / "+num(batches)+" commits · "+(batches?fmt(observations/batches,1):"—")+" events per commit · SQLite commit P95 "+ms(state.commit_ms.p95);
  const rows=$("latency-rows"),quality=$("quality-rows");rows.replaceChildren();quality.replaceChildren();
  for(const s of state.symbols){
    for(const [label,d] of [...(state.capture_trades?[["Trades",s.trade_age_ms]]:[]),["Minute bars",s.bar_age_ms]])appendRow(rows,[s.symbol,label,num(d.n),ms(d.p50),ms(d.p95),ms(d.p99)]);
    const c=s.counts;appendRow(quality,[s.symbol,num(c.accepted_bar),num(c.stale_bar),num(c.duplicate_or_out_of_order),num(c.clock_skew),num(c.invalid),num(c.revision_audit_only),num(s.gaps)]);
  }
}
function renderQuality(){
  const metrics=[["Accepted minute bars","accepted_bar"],["Stale bars","stale_bar"],["Duplicate / out-of-order","duplicate_or_out_of_order"],["Clock suspect","clock_skew"],["Invalid observations","invalid"],["Bar revisions logged","revision_audit_only"]];
  const container=$("quality");container.replaceChildren();for(const [label,key] of metrics){const item=el("div",undefined,"quality-item");item.append(el("span",label),el("strong",num(state.counts[key])));container.append(item);}
  $("integrity-text").textContent=state.counts.observations?"All records retain their disposition. No fabricated gap-filling.":"Quality checks begin when actual data arrives.";
}
function renderSettings(){
  const ready=state.credentials_configured,credentials=$("credentials");credentials.replaceChildren();
  credentials.append(el("strong",ready?"Credentials loaded locally":"Data credentials required"),el("p",ready?"The API never returns your key or secret. Select your entitled feed.":"Copy .env.example to .env, add data credentials, then restart the server."));
  $("start-button").disabled=actionPending||state.capture_running||!ready;$("stop-button").disabled=actionPending||!state.capture_running;
  if(populatedRun!==state.run_id){
    populatedRun=state.run_id;const crypto=state.asset==="crypto";for(const o of $("config-feed").options){o.hidden=crypto?o.value!=="crypto_us":o.value==="crypto_us";o.disabled=o.hidden;} $("config-feed").disabled=crypto;$("config-symbols").value=state.symbols.map(s=>s.symbol).join(", ");$("config-feed").value=state.feed;$("config-capture").value=state.capture_trades?"trades":"bars";
    $("config-span").value=state.config.span;$("config-lookback").value=state.config.lookback;$("config-threshold").value=state.config.threshold;$("config-confirm").value=state.config.confirmation;$("config-age").value=state.bar_max_age_ms;
  }
  $("capture-status").textContent=captureError||state.detail;
  $("ai-read-status").textContent=state.ai_read_enabled?"Enabled for local AI clients on this machine.":"Disabled. Start MPI with --ai-read to opt in.";
}
function render(data){
  state=data;const crypto=data.asset==="crypto";
  $("asset-brand").textContent=crypto?"Crypto research":"Equity research";$("market-heading").textContent=crypto?"Crypto monitor":"Equity monitor";
  $("hypothesis-boundary").textContent=crypto?"UTC day end is a reporting boundary, not a market close. Crypto bars may include quote midpoints.":"16:00 ET is a standard-session endpoint, not a calendar-verified exchange close.";
  $("coverage").textContent=data.provider+" · "+data.coverage+" · real observations only";$("chart-feed").textContent=(crypto?"Crypto feed price":data.feed.toUpperCase())+" minute closes";
  const active=data.phase==="streaming",warn=["credentials_required","quiet","rejected","reconnecting","storage_error","capture_error","stopping"].includes(data.phase);
  $("phase").textContent=data.phase.replaceAll("_"," ");$("phase").className="status-pill"+(active?" live":warn?" warn":"");
  $("side-dot").className="dot"+(active?" live":"");$("side-phase").textContent=data.phase.replaceAll("_"," ");$("side-feed").textContent=data.provider+" · "+data.feed.toUpperCase();
  $("detail").textContent=data.detail+(data.phase==="quiet"?(crypto?" No recent crypto event; check the connection and feed.":" No recent event; the market may be closed or the feed inactive."):"");
  $("capture-action").disabled=actionPending;$("capture-action").textContent=data.capture_running?"Stop capture":data.credentials_configured?"Start capture →":"Configure capture →";
  $("captured").textContent=num(data.counts.observations);$("pulse-count").textContent=num(data.counts.confirmed_pulses);$("processing").textContent=ms(data.processing_ms.p95);
  $("excluded").textContent=num(["stale_bar","duplicate_or_out_of_order","invalid","clock_skew"].reduce((n,k)=>n+(data.counts[k]||0),0));$("last-receipt").textContent=stamp(data.last_received);
  $("feed").textContent=data.feed.toUpperCase();$("span").textContent=data.config.span+" bars";$("lookback").textContent=data.config.lookback+" bars";$("threshold").textContent=data.config.threshold+" × RMS";$("confirmation").textContent=data.config.confirmation+" bars";
  renderWatch();renderCharts();renderQuality();renderLatency();renderSettings();
  const events=data.symbols.flatMap(s=>s.pulses).sort((a,b)=>b.detected_at.localeCompare(a.detected_at));$("events-count").textContent=num(data.counts.confirmed_pulses)+" events";
  const body=$("pulses");body.replaceChildren();if(!events.length)emptyRow(body,6,"No confirmed pulse events yet.");else for(const e of events.slice(0,100))appendRow(body,[stamp(e.detected_at),e.symbol,e.direction>0?"Positive":"Negative",e.shape,fmt(e.score),ms(e.delivery_age_ms)],{2:tone(e.direction),4:tone(e.score)});
}
async function captureAction(path,payload){
  if(actionPending)return;
  actionPending=true;captureError="";$("capture-action").disabled=true;$("start-button").disabled=true;$("stop-button").disabled=true;$("capture-status").textContent=path.includes("stop")?"Stopping capture…":"Starting a new capture…";
  try{const data=await api(path,payload);actionPending=false;render(data);if(path.includes("start"))showView("monitor");else{preferredRun=data.run_id;showView("research");}}
  catch(e){actionPending=false;captureError=e.message;if(state)renderSettings();$("capture-status").textContent=e.message;$("detail").textContent=e.message;$("capture-action").disabled=false;}
}
$("capture-action").addEventListener("click",()=>{if(state?.capture_running)captureAction("/api/session/stop",{});else showView("settings");});
$("stop-button").addEventListener("click",()=>captureAction("/api/session/stop",{}));
$("capture-form").addEventListener("input",()=>{captureError="";});
$("capture-form").addEventListener("submit",event=>{
  event.preventDefault();
  const payload={symbols:$("config-symbols").value.split(",").map(s=>s.trim().toUpperCase()).filter(Boolean),feed:$("config-feed").value,capture_trades:$("config-capture").value==="trades",bar_max_age_ms:Number($("config-age").value),pulse:{span:Number($("config-span").value),lookback:Number($("config-lookback").value),threshold:Number($("config-threshold").value),confirmation:Number($("config-confirm").value)}};
  captureAction("/api/session/start",payload);
});
function option(text,value){const o=el("option",text);o.value=value;return o;}
function updateResearchSymbols(){
  const s=$("study-symbol"),previous=s.value,run=runs.find(r=>r.run_id===$("run-select").value);
  s.replaceChildren(option("All symbols",""));for(const symbol of run?.symbols||[])s.append(option(symbol,symbol));if(run?.symbols.includes(previous))s.value=previous;
}
$("run-select").addEventListener("change",()=>{updateResearchSymbols();studyResult=null;$("hypothesis-table-wrap").hidden=true;$("hypothesis-status").textContent="Evaluate the selected run.";$("export-study").disabled=true;$("study-status").textContent="Select Evaluate run.";$("study-metrics").replaceChildren();$("study-table-wrap").hidden=true;refreshReview();});
$("study-symbol").addEventListener("change",()=>{studyResult=null;$("hypothesis-table-wrap").hidden=true;$("hypothesis-status").textContent="Evaluate the selected run.";$("export-study").disabled=true;$("study-metrics").replaceChildren();$("study-table-wrap").hidden=true;$("study-status").textContent="Select Evaluate run.";});
async function refreshResearch(){
  $("refresh-runs").disabled=true;
  try{
    const [journal,notes]=await Promise.all([api("/api/runs"),api("/api/notes")]);runs=journal.runs;
    const run=$("run-select"),noteRun=$("note-run"),prev=preferredRun||run.value,prevNote=noteRun.value;preferredRun="";
    run.replaceChildren();noteRun.replaceChildren(option("General note",""));
    for(const r of runs){const label=stamp(r.started)+" · "+r.feed.toUpperCase()+" · "+num(r.bars)+" bars";run.append(option(label,r.run_id));noteRun.append(option(label,r.run_id));}
    if(runs.some(r=>r.run_id===prev))run.value=prev;if(runs.some(r=>r.run_id===prevNote))noteRun.value=prevNote;
    $("study-button").disabled=!runs.length;updateResearchSymbols();
    renderNotes(notes.notes);await refreshReview();
  }catch(e){$("study-status").textContent=e.message;}
  finally{$("refresh-runs").disabled=false;}
}
$("refresh-runs").addEventListener("click",refreshResearch);
async function refreshReview(){
  const run=$("run-select").value, sequence=++reviewSequence;
  reviewedRun="";$("review-content").hidden=true;$("review-status").textContent="Reading session review…";
  if(!run){$("review-status").textContent="No recorded run selected.";return;}
  try{
    const data=await api("/api/review?"+new URLSearchParams({run}));
    if(sequence!==reviewSequence)return;
    renderReview(data,run);
  }catch(err){if(sequence===reviewSequence)$("review-status").textContent=err.message;}
}
function renderReview(data,run){
  const r=data.report;
  if(!r){$("review-status").textContent="No completed review for this run. Use Stop capture to generate a report.";$("review-content").hidden=true;return;}
  reviewedRun=run;$("review-content").hidden=false;$("review-form").reset();
  $("review-status").textContent=stamp(r.created)+" UTC · "+r.feed.toUpperCase()+" · "+r.symbols.join(", ")+" · adaptation locked";
  const facts=$("review-facts");facts.replaceChildren();
  const quality=Object.entries(r.dispositions).filter(([key])=>!["accepted_bar","observed"].includes(key));
  const rows=[["Final capture status",r.final_phase.replaceAll("_"," ")],["Committed observations",num(r.observations)],["Accepted bars",num(r.accepted_bars)],["Confirmed pulses",num(r.pulses)],
    ...quality.map(([key,value])=>[key.replaceAll("_"," "),num(value)]),
    ...r.outcomes.map(o=>[o.horizon_bars+"m forward windows",num(o.usable)+" usable / "+num(o.missing)+" missing"])];
  if(r.intraday)for(const end of r.intraday.summary.filter(h=>["close","utc_day_end","24h"].includes(h.horizon))){rows.push([horizonName(end.horizon)+" matched outcomes",num(end.matched)+" / "+num(end.registered)],[horizonName(end.horizon)+" range samples",num(end.range_samples)]);}
  for(const [label,value] of rows){const item=el("div",undefined,"quality-item");item.append(el("span",label),el("strong",value));facts.append(item);}
  $("review-interpretation").textContent=r.interpretation;
  $("review-limitations").replaceChildren(...r.limitations.map(v=>el("li",v)));
  const history=$("review-history");history.replaceChildren();
  for(const d of data.decisions){const article=el("article",undefined,"note-item");article.append(el("strong",d.decision),el("small",stamp(d.created)+" UTC"));if(d.interpretation)article.append(el("p",d.interpretation));if(d.next_experiment)article.append(el("p","Next: "+d.next_experiment));history.append(article);}
}
$("review-form").addEventListener("submit",async event=>{
  event.preventDefault();const run=reviewedRun,sequence=reviewSequence;if(!run)return;
  $("review-save").disabled=true;
  try{
    const data=await api("/api/review/decision",{run_id:run,decision:$("review-decision").value,interpretation:$("review-correction").value,next_experiment:$("review-next").value});
    if(sequence===reviewSequence){renderReview(data,run);$("review-status").textContent+=" · decision saved";}
  }catch(err){if(sequence===reviewSequence)$("review-status").textContent=err.message;}
  finally{$("review-save").disabled=false;}
});
function renderNotes(notes){
  const box=$("notes");box.replaceChildren();
  if(!notes.length){box.append(el("div","No research notes yet.","empty-card"));return;}
  for(const n of notes){
    const article=el("article",undefined,"note-item");article.append(el("h3",n.title),el("small",stamp(n.created)+" UTC"+(n.run_id?" · Run "+n.run_id.slice(0,8):" · General")));
    for(const [label,value] of [["Hypothesis",n.hypothesis],["Evidence / counterevidence",n.evidence],["Next experiment",n.next_step]])
      if(value)article.append(el("strong",label),el("p",value));
    box.append(article);
  }
}
$("note-form").addEventListener("submit",async e=>{
  e.preventDefault();const form=e.target,button=form.querySelector("button[type=submit]");button.disabled=true;$("note-status").textContent="Saving locally…";
  try{
    const payload=Object.fromEntries(new FormData(form));payload.run_id=payload.run_id||null;
    await api("/api/notes",payload);form.reset();$("note-status").textContent="Research note saved.";const data=await api("/api/notes");renderNotes(data.notes);
  }catch(err){$("note-status").textContent=err.message;}finally{button.disabled=false;}
});
$("study-form").addEventListener("submit",async e=>{
  e.preventDefault();const run=$("run-select").value,symbol=$("study-symbol").value;if(!run)return;
  $("study-button").disabled=true;$("study-status").textContent="Evaluating recorded events…";$("export-study").disabled=true;
  try{
    studyResult=await api("/api/research?"+new URLSearchParams({run,symbol}));studyResult.run_id=run;studyResult.symbol=symbol||"all";
    renderStudy(studyResult);$("export-study").disabled=false;
  }catch(err){$("study-status").textContent=err.message;}finally{$("study-button").disabled=false;}
});
function renderStudy(data){
  const intraday=data.intraday;
  $("hypothesis-table-wrap").hidden=!intraday?.registered_events;
  $("hypothesis-status").textContent=intraday?.registered_events?num(intraday.registered_events)+" frozen pulse events; "+num(intraday.unregistered_events)+" not registered. Missing or flat outcomes and abstentions are excluded from matched scores.":"No registered hypotheses in this capture yet. Insufficient evidence.";
  const hbody=$("hypothesis-rows");hbody.replaceChildren();
  if(intraday)for(const h of intraday.summary){
    const accuracy=model=>h.models[model].accuracy===null?"—":fmt(100*h.models[model].accuracy,1)+"%";
    appendRow(hbody,[horizonName(h.horizon),num(h.matched)+" / "+num(h.registered),accuracy("continuation"),accuracy("reversal"),accuracy("raw_momentum"),num(h.range_samples),fmt(h.median_observed_downside_bps,1),fmt(h.median_observed_upside_bps,1)]);
  }
  $("study-status").textContent=data.events.length?data.events.length+" recorded detection(s); missing forward windows shown as —.":"No recorded pulse events in this run. Capture a qualifying real impulse first.";
  const metrics=$("study-metrics");metrics.replaceChildren();
  for(const s of data.summary){const card=el("article",undefined,"metric");card.append(el("span",s.horizon_bars+"m mean directional"),el("strong",s.mean_directional_bps===null?"—":fmt(s.mean_directional_bps)+" bp",tone(s.mean_directional_bps)),el("small",num(s.usable)+" usable observation(s)"));metrics.append(card);}
  const body=$("study-events");body.replaceChildren();$("study-table-wrap").hidden=!data.events.length;
  for(const event of data.events.slice(0,200)){
    const values=[5,15,30,60].map(h=>event.outcomes[String(h)]?.directional_log_return_bps??null);
    appendRow(body,[stamp(event.detected_at),event.symbol,event.shape,...values.map(v=>fmt(v,2))],{3:tone(values[0]),4:tone(values[1]),5:tone(values[2]),6:tone(values[3])});
  }
}
$("export-study").addEventListener("click",()=>{
  if(!studyResult)return;const url=URL.createObjectURL(new Blob([JSON.stringify(studyResult,null,2)],{type:"application/json"}));
  const a=el("a");a.href=url;a.download="mpi-research-"+studyResult.run_id.slice(0,8)+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
async function poll(){
  try{if(document.hidden)return;const data=await api("/api/live");if(!actionPending)render(data);}
  catch(e){$("phase").textContent="Local API unavailable";$("phase").className="status-pill warn";$("detail").textContent="Unable to reach collector. Values shown are previous observations, not live.";}
  finally{setTimeout(poll,document.hidden?5000:1000);}
}
poll();
