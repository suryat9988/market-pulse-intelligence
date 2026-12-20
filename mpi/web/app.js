"use strict";
const $ = id => document.getElementById(id);
let state = null;
const fmt = (v, d=2) => v === null || v === undefined ? "—" : Number(v).toFixed(d);
const ms = v => v === null || v === undefined ? "—" : fmt(v,1)+" ms";
const stamp = v => v ? new Date(v).toISOString().slice(0,19).replace("T"," ")+" UTC" : "—";
function appendRow(body, cells, tones={}) {
  const tr=document.createElement("tr");
  for(let i=0;i<cells.length;i++){const td=document.createElement("td");td.textContent=cells[i];if(tones[i])td.className=tones[i];tr.append(td);}body.append(tr);
}
function emptyRow(body,n,msg){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=n;td.textContent=msg;tr.append(td);body.append(tr);}
const tone=v=>v>0?"positive":v<0?"negative":"";
function draw(id, rows, key, threshold) {
  const canvas=$(id),r=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,2),w=r.width,h=r.height;
  if(w<80||h<70)return;canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
  const c=canvas.getContext("2d");c.scale(ratio,ratio);c.clearRect(0,0,w,h);
  const pts=rows.map(x=>x[key]).filter(v=>v!==null),left=51,right=w-13,top=12,bottom=h-25;
  c.font="12px system-ui";c.fillStyle="#647487";
  if(!pts.length){c.textAlign="center";c.fillText(key==="score"?"Awaiting sufficient real observations":"No accepted one-minute bars yet",w/2,h/2);return;}
  let min=Math.min(...pts),max=Math.max(...pts);
  if(key==="score"){min=Math.min(min,-threshold);max=Math.max(max,threshold);}
  const pad=Math.max((max-min)*.08,key==="score"?.1:.01);min-=pad;max+=pad;
  const x=i=>left+i/Math.max(1,rows.length-1)*(right-left),y=v=>bottom-(v-min)/(max-min)*(bottom-top);
  c.font="11px system-ui";c.textAlign="right";
  for(let j=0;j<=4;j++){const v=min+(max-min)*j/4,py=y(v);c.strokeStyle="#ecf0f3";c.beginPath();c.moveTo(left,py);c.lineTo(right,py);c.stroke();c.fillText(fmt(v,key==="score"?1:2),left-6,py+4);}
  if(key==="score"){c.setLineDash([4,4]);c.strokeStyle="#9daab7";for(const v of [-threshold,0,threshold]){c.beginPath();c.moveTo(left,y(v));c.lineTo(right,y(v));c.stroke();}c.setLineDash([]);}
  c.textAlign="center";const labels=w<430?3:6;for(let j=0;j<labels;j++){const i=Math.round(j*(rows.length-1)/(labels-1));c.fillText(new Date(rows[i].time).toISOString().slice(11,16),x(i),h-5);}
  c.strokeStyle=key==="score"?"#087f7c":"#426f9a";c.lineWidth=1.7;c.beginPath();let active=false;
  rows.forEach((v,i)=>{if(v[key]===null){active=false;return;}if(!active){c.moveTo(x(i),y(v[key]));active=true;}else c.lineTo(x(i),y(v[key]));});c.stroke();
}
function renderCharts(){
  if(!state)return;const selected=state.symbols.find(s=>s.symbol===$("symbol").value)||state.symbols[0];
  if(!selected)return;
  draw("price",selected.rows,"close",state.config.threshold);draw("strength",selected.rows,"score",state.config.threshold);
  $("price-info").textContent=selected.bar?"Last accepted bar "+stamp(selected.bar.time)+" · close $"+fmt(selected.bar.close)+" · delivery age "+ms(selected.bar.age_ms):"No accepted bars yet.";
  $("warmup").textContent=selected.warmup_bars>0?selected.warmup_bars+" more contiguous bars to earliest possible confirmed pulse (threshold must also persist).":"Warm-up complete. Waiting for qualifying pulses.";
}
function render(data){
  state=data;
  $("coverage").textContent=data.provider+" · "+data.coverage+" · live observations only";
  const p=$("phase");p.textContent=data.phase.replaceAll("_"," ");p.className="status"+(data.phase==="streaming"?" live":data.phase==="quiet"||data.phase==="credentials_required"?" warning":"");
  $("detail").textContent=data.detail+(data.phase==="quiet"?" No recent observed event; market may be closed or feed inactive.":"");
  $("captured").textContent=(data.counts.observations||0).toLocaleString();
  $("last-receipt").textContent="Last receipt · "+stamp(data.last_received);
  $("processing").textContent=ms(data.processing_ms.p95);
  $("excluded").textContent=["stale_bar","duplicate_or_out_of_order","invalid","clock_skew"].reduce((a,k)=>a+(data.counts[k]||0),0);
  const events=data.symbols.flatMap(s=>s.pulses).sort((a,b)=>b.detected_at.localeCompare(a.detected_at));
  $("pulse-count").textContent=data.counts.confirmed_pulses||0;
  $("feed").textContent=data.feed.toUpperCase();$("span").textContent=data.config.span+" bars";$("lookback").textContent=data.config.lookback+" bars";$("threshold").textContent=data.config.threshold+" × RMS";$("confirmation").textContent=data.config.confirmation+" bars";
  const sel=$("symbol"),previous=sel.value;
  if(Array.from(sel.options).map(o=>o.value).join(",")!==data.symbols.map(s=>s.symbol).join(",")){sel.replaceChildren();for(const s of data.symbols){const o=document.createElement("option");o.value=s.symbol;o.textContent=s.symbol;sel.append(o);}if(data.symbols.some(s=>s.symbol===previous))sel.value=previous;}
  const watch=$("watchlist");watch.replaceChildren();
  for(const s of data.symbols)appendRow(watch,[s.symbol,s.trade?"$"+fmt(s.trade.price):"—",ms(s.trade_age_ms.p50),ms(s.trade_age_ms.p95),ms(s.bar_age_ms.p95),fmt(s.latest_score)],{5:tone(s.latest_score)});
  const body=$("pulses");body.replaceChildren();if(!events.length)emptyRow(body,6,"No confirmed pulses yet.");else for(const e of events.slice(0,100))appendRow(body,[stamp(e.detected_at),e.symbol,e.direction>0?"Positive":"Negative",e.shape,fmt(e.score),ms(e.delivery_age_ms)],{2:tone(e.direction),4:tone(e.score)});
  renderCharts();
}
$("symbol").addEventListener("change",renderCharts);window.addEventListener("resize",renderCharts);
async function poll(){try{const resp=await fetch("/api/live",{cache:"no-store"});if(!resp.ok)throw Error("API unavailable");render(await resp.json());}catch(e){$("phase").textContent="Local API unavailable";$("phase").className="status warning";$("detail").textContent="Unable to reach local collector. Any displayed values are previous observations, not live.";}finally{setTimeout(poll,1000);}}
poll();
