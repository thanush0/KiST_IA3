import './live-dashboard.css';
const $=s=>document.querySelector(s),num=v=>(Number(v)||0).toLocaleString(),pct=(a,b)=>b?`${(100*a/b).toFixed(1)}%`:'—';
const page='overview';
const LOG='[RAN Dashboard]';
function logInfo(event,details={}){console.info(`${LOG} ${event}`,{time:new Date().toISOString(),...details});}
function logWarn(event,details={}){console.warn(`${LOG} ${event}`,{time:new Date().toISOString(),...details});}
function sessionLog(reason){logInfo('Session totals',{reason,runId:session.runId,snapshots:session.snapshots,ueSamples:session.ueSamples,a3Candidates:session.a3Candidates,a3Qualified:session.a3Qualified,a3SimulatedProposals:session.a3SimProposals,a3PendingTtt:session.a3PendingTtt,mlEvaluated:session.mlEvaluated,mlStay:session.stay,mlHandover:session.mlPredicted,decisionsSent:session.sent,executed:session.success,rejected:session.failed,alreadyServing:session.already,avgInferenceMs:avgInference(),avgExecutionMs:avgDuration()});}
const STORE='ran-dashboard-session-v7'; let session=loadSession(); function loadSession(){try{return JSON.parse(localStorage.getItem(STORE))||fresh()}catch{return fresh()}} function fresh(){return {startedAt:Date.now(),runId:null,snapshots:0,ueSamples:0,a3Candidates:0,a3Qualified:0,a3SimProposals:0,a3PendingTtt:0,mlEvaluated:0,mlPredicted:0,stay:0,sent:0,success:0,failed:0,already:0,events:[],latencies:[],confirmationIds:[],snapshotIds:[],telemetryIds:[],analyticsIds:[],lastSequence:null,a3Pending:{},a3TelemetryIds:[],a3AnalyticsIds:[]}} function persist(){try{session.telemetryIds ||= [];session.analyticsIds ||= [];session.a3AnalyticsIds ||= [];session.a3SimProposals ||= 0;session.a3PendingTtt ||= 0;localStorage.setItem(STORE,JSON.stringify(session))}catch{}}
function duration(m){return Number(m.duration_ms??m.handover_duration_ms??m.execution_ms)||null;}
const labels={overview:['Session Results · A3 vs HandoverLLM','One complete run summary comparing the conventional A3 method with the proposed HandoverLLM method']};
let ws,last=null,rx=0,success=0,failed=0,already=0,sent=0,history=[],latestRows=[],lastRx=0;
$('#dashboard').innerHTML=`<main class="wrap"><header class="top"><div class="brand"><div class="logo">5G</div><div><div class="eyebrow">COIMBATORE RAN DIGITAL TWIN · RUN SESSION SUMMARY</div><h1>Handover Operations Dashboard</h1></div></div><div class="status" id="status">● CONNECTING TO LIVE RELAY</div></header><div class="heading"><div><div class="eyebrow">${page.toUpperCase()} · COMPLETE SESSION</div><h2>${labels[page][0]}</h2><p>${labels[page][1]}</p></div><span class="pill" id="snapshot">WAITING FOR TELEMETRY</span></div><div id="content"><div class="empty card">Waiting for Space 1 telemetry and Space 2 model results…</div></div><footer class="footer"><span>LIVE SIMULATION · RELAY PORT 8787</span><span id="updated">No update received</span></footer></main>`;
function card(label,value,id,sub=''){return `<article class="card"><small>${label}</small><div class="value" id="${id}">${value}</div><div class="sub">${sub}</div></article>`}
function sessionTop(){return `<div class="grid">${card('Run duration',elapsed(),'duration','Since first dashboard data')}${card('Snapshots received',num(session.snapshots),'snaps','Updated every 5 seconds')}${card('A3 candidates observed',num(session.a3Candidates),'a3total','3 dB threshold detections')}${card('A3 TTT-qualified',num(session.a3Qualified),'a3qualified','After 1.8 s time-to-trigger')}${card('ML handover predictions',num(session.mlPredicted),'mltotal','Model outputs; at least the confirmed decision count')}</div>`}
function overview(){return `${sessionTop()}<section class="section"><h3>Method comparison · complete run session</h3><div class="two"><article class="card"><h3><span class="pill warn">A3 · Conventional</span></h3><div class="value">${num(session.a3Candidates)}</div><div class="sub">A3 candidate detections across all received snapshots</div><div class="metricline"><span>TTT-qualified observations</span><b>${num(session.a3Qualified)}</b></div><div class="metricline"><span>Simulated A3 target proposals</span><b>${num(session.a3SimProposals)}</b></div><div class="metricline"><span>Candidates still pending TTT</span><b>${num(session.a3PendingTtt)}</b></div><div class="metricline"><span>Candidate observations / snapshot</span><b>${session.snapshots?(session.a3Candidates/session.snapshots).toFixed(1):'—'}</b></div><div class="metricline"><span>Execution status</span><b>Simulation only · not sent to Space 1</b></div><p class="sub">The A3 branch runs independently on the same Space 1 snapshots and records hypothetical target proposals after 3 dB hysteresis + 1.8 s TTT. It never executes a handover or changes the HandoverLLM path. Success, failure and execution duration remain not measured.</p></article><article class="card"><h3><span class="pill purple">HandoverLLM · Proposed</span></h3><div class="value purpletext">${num(session.mlPredicted)}</div><div class="sub">Model HANDOVER outputs; confirmations provide a verified minimum if analytics are delayed</div><div class="metricline"><span>Decisions sent to Space 1</span><b>${num(session.sent)}</b></div><div class="metricline"><span>Successful executions</span><b class="good">${num(session.success)}</b></div><div class="metricline"><span>Failed / rejected</span><b class="bad">${num(session.failed)}</b></div><div class="metricline"><span>Already serving</span><b>${num(session.already)}</b></div><div class="metricline"><span>Execution success rate (resolved; excludes already-serving)</span><b>${pct(session.success,session.success+session.failed)}</b></div></article></div></section><section class="section"><h3>Handover outcomes · side-by-side</h3><div class="two"><article class="card"><h3>A3 · Conventional</h3><div class="metricline"><span>Simulated target proposals</span><b>${num(session.a3SimProposals)}</b></div><div class="metricline"><span>Still pending TTT</span><b>${num(session.a3PendingTtt)}</b></div><div class="metricline"><span>Actual execution</span><b>Not run · isolated baseline</b></div><div class="notice">A3 is evaluated as a non-executing baseline simulation. These are hypothetical target proposals, not successful handovers. No A3 commands are sent to Space 1, so execution success/failure and duration are not measured.</div></article><article class="card"><h3>HandoverLLM · Proposed</h3><div class="metricline"><span>Successful</span><b class="good">${num(session.success)}</b></div><div class="metricline"><span>Failed / rejected</span><b class="bad">${num(session.failed)}</b></div><div class="metricline"><span>Already serving</span><b>${num(session.already)}</b></div><div class="metricline"><span>Average execution time</span><b>${avgDuration()}</b></div><div class="metricline"><span>Execution success rate (resolved; excludes already-serving)</span><b>${pct(session.success,session.success+session.failed)}</b></div></article></div></section><section class="section"><h3>Proposed model · prediction and processing</h3><div class="grid">${card('STAY outputs',num(session.stay),'stay','Summed across received snapshots')}${card('HANDOVER outputs',num(session.mlPredicted),'ho','Summed across received snapshots')}${card('UE model evaluations',num(session.mlEvaluated),'evaluated','Across received snapshots')}${card('Average inference time',avgInference(),'infer','Only when reported by model')}</div></section><section class="section"><h3>A3 candidate details · latest snapshot</h3><div class="tablewrap"><table><thead><tr><th>UE</th><th>Serving gNB</th><th>A3 candidate (3 dB)</th><th>A3 qualified target (TTT)</th><th>ML target (same snapshot)</th></tr></thead><tbody>${latestRows.filter(r=>r.normalCandidate||r.normalTarget).slice(0,150).map(r=>`<tr><td>${r.ue}</td><td>${r.serving||'—'}</td><td class="good">${r.normalCandidate||'—'}</td><td>${r.normalTarget||'TTT pending'}</td><td>${r.mlTarget||'No ML target'}</td></tr>`).join('')||'<tr><td colspan="5" class="empty">No A3 candidates in latest snapshot.</td></tr>'}</tbody></table></div></section><section class="section card"><h3>Recent confirmed handover results · HandoverLLM</h3><div id="events">${eventRows()}</div></section><section class="section"><div class="notice">Model accuracy, precision, recall and F1-score are not calculated because labelled ground-truth handover outcomes are not available in this session. Execution success rate measures Space 1 command completion, not prediction accuracy.</div></section>`}
function elapsed(){let s=Math.max(0,Math.floor((Date.now()-session.startedAt)/1000));return `${Math.floor(s/60)}m ${s%60}s`} function avgDuration(){let a=session.events.map(x=>x.duration).filter(Number.isFinite);return a.length?`${(a.reduce((x,y)=>x+y,0)/a.length).toFixed(0)} ms`:'—'} function avgInference(){let a=session.latencies;return a.length?`${(a.reduce((x,y)=>x+y,0)/a.length).toFixed(0)} ms`:'—'}
function render(){$('#content').innerHTML=overview();$('#snapshot').textContent=`SESSION · ${num(session.snapshots)} snapshots`;$('#updated').textContent=`Updated ${new Date().toLocaleTimeString()} · refresh every 5 seconds`;$('#status').textContent=ws?.readyState===1?'● CONNECTED':'● RECONNECTING';}
function connect(){ws=new WebSocket(new URLSearchParams(location.search).get('relay')||'ws://localhost:8787?role=dashboard');ws.onopen=()=>{$('#status').textContent='● CONNECTED';logInfo('Relay connected',{url:ws.url,runId:session.runId});sessionLog('relay connected')};ws.onclose=()=>{$('#status').textContent='● RECONNECTING';logWarn('Relay disconnected; reconnect scheduled',{url:ws.url});setTimeout(connect,1800)};ws.onerror=()=>{$('#status').textContent='● CONNECTION ERROR';logWarn('WebSocket error',{url:ws?.url,readyState:ws?.readyState})};ws.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch{return;}
 if(m.type==='dashboard-session-replay'){
  const replayRun=m.run_id||m.space1_state?.run_id||null;
  if(replayRun && replayRun!==session.runId){const previousRun=session.runId;session=fresh();session.runId=replayRun;persist();logInfo('Restoring authoritative relay session',{previousRun,runId:replayRun,snapshots:m.snapshots?.length||0,confirmations:m.confirmations?.length||0});}
  else logInfo('Restoring relay session into existing run',{runId:session.runId,snapshots:m.snapshots?.length||0,confirmations:m.confirmations?.length||0});
  // Replay snapshots first, then confirmations. Each item is independently deduplicated.
  (m.snapshots||[]).filter(x=>!x.run_id||x.run_id===session.runId).sort((a,b)=>Number(a.snapshot||0)-Number(b.snapshot||0)).forEach(processSnapshot);
  (m.confirmations||[]).filter(x=>x.run_id===session.runId).forEach(confirmation);
  logInfo('Relay session restoration complete',{runId:session.runId,snapshots:session.snapshots,confirmations:session.success+session.failed+session.already});
  render();return;
 }
 if(m.type==='space1-state'){
  const runId=m.run_id||null,seq=Number(m.sequence);
  logInfo('Space 1 telemetry received by dashboard',{runId,sequence:Number.isFinite(seq)?seq:null,ues:Array.isArray(m.ues)?m.ues.length:0,gnbs:Array.isArray(m.gnbs)?m.gnbs.length:0});
  if(runId && runId !== session.runId){const previousRun=session.runId;session=fresh();session.runId=runId;persist();logInfo('New Space 1 run detected; dashboard counters reset',{previousRun,newRun:runId,sequence:Number.isFinite(seq)?seq:null,ueCount:Array.isArray(m.ues)?m.ues.length:null,gnbCount:Array.isArray(m.gnbs)?m.gnbs.length:null});}
  if(Number.isFinite(seq)){
   session.lastSequence=seq;
   const telemetryId=`${runId||session.runId}|${seq}`;
   if(!session.telemetryIds.includes(telemetryId)){
    session.telemetryIds.push(telemetryId);if(session.telemetryIds.length>20000)session.telemetryIds=session.telemetryIds.slice(-15000);
    session.snapshots++;session.ueSamples+=Array.isArray(m.ues)?m.ues.length:(Number(m.ues)||0);
    // Derive the conventional A3 baseline directly from authoritative Space 1
    // telemetry. This prevents blank A3 totals if Space 2 analytics packets are
    // delayed or unavailable; it uses the same 3 dB hysteresis and 1.8 s TTT.
    accumulateA3(m,telemetryId);
    persist();
    logInfo('Space 1 telemetry snapshot counted',{runId:runId||session.runId,sequence:seq,sessionSnapshots:session.snapshots,ueSamples:session.ueSamples,a3Candidates:session.a3Candidates,a3Qualified:session.a3Qualified});sessionLog('Space 1 telemetry snapshot');render();
   }
  }
 }
 if(m.type==='space2-dashboard-update'){processSnapshot(m);}
 if(m.type==='handover-confirmation'){confirmation(m);render();}
 if(m.type==='handover-confirmations'){logInfo('Confirmation batch received',{runId:m.run_id,count:Array.isArray(m.confirmations)?m.confirmations.length:0});(m.confirmations||[]).forEach(confirmation);sessionLog('confirmation batch');render();}
};}
function accumulateA3(m,telemetryId){
 const ues=Array.isArray(m.ues)?m.ues:[],gnbs=Array.isArray(m.gnbs)?m.gnbs:[];
 const gnbMap=new Map(gnbs.map(g=>[g.gnb_id,g]));
 const now=Date.now(),pending=session.a3Pending||(session.a3Pending={});
 let candidates=0,qualified=0; const rows=[];
 for(const ue of ues){
  const serving=Number(ue.signals?.rsrp??ue.rsrp_dbm);
  const eligible=(ue.candidate_measurements||[]).filter(c=>c.gnb_id!==ue.serving_gnb&&Number(c.rsrp_dbm)>=-110&&c.in_coverage!==false&&gnbMap.get(c.gnb_id)?.availability_status!=='UNAVAILABLE'&&Number(gnbMap.get(c.gnb_id)?.network_load_pct??0)<98);
  eligible.sort((a,b)=>Number(b.rsrp_dbm)-Number(a.rsrp_dbm));
  const best=eligible[0],trigger=!!best&&Number.isFinite(serving)&&Number(best.rsrp_dbm)>=serving+3;
  if(!trigger){delete pending[ue.ue_id];continue;}
  candidates++;
  const prev=pending[ue.ue_id];
  if(prev?.target===best.gnb_id&&now-prev.since>=1800){qualified++;rows.push({ue:ue.ue_id,serving:ue.serving_gnb,normalCandidate:best.gnb_id,normalTarget:best.gnb_id});}
  else{pending[ue.ue_id]={target:best.gnb_id,since:prev?.target===best.gnb_id?prev.since:now};rows.push({ue:ue.ue_id,serving:ue.serving_gnb,normalCandidate:best.gnb_id,normalTarget:null});}
 }
 session.a3Candidates+=candidates;session.a3Qualified+=qualified;session.a3Pending=pending;
 session.a3TelemetryIds ||= [];session.a3TelemetryIds.push(telemetryId);if(session.a3TelemetryIds.length>20000)session.a3TelemetryIds=session.a3TelemetryIds.slice(-15000);
 latestRows=rows;
 logInfo('A3 baseline derived from Space 1 telemetry',{snapshot:m.sequence,ues:ues.length,candidates,tttQualified:qualified,source:'Space 1 telemetry · 3 dB + 1.8 s TTT'});
}

function processSnapshot(m){
 const runId=m.run_id||session.runId||null,snapshotId=String(m.snapshot??m.sequence??m.timestamp??'');
 if(runId && runId!==session.runId){logWarn('Snapshot ignored because run ID does not match active session',{activeRunId:session.runId,snapshotRunId:runId,snapshotId});return;}
 if(!session.runId && runId)session.runId=runId;
 if(!session.runId){logWarn('Snapshot ignored until Space 1 establishes a run ID',{snapshotId,receivedRunId:m.run_id});return;}
 const key=`${runId||session.runId}|${snapshotId}`;
 // Space 1 telemetry is the authoritative source for snapshot/UE totals. Space 2
 // contributes A3/ML analytics for the same snapshot; count each stream once.
 if(!session.telemetryIds.includes(key)){
  session.telemetryIds.push(key);if(session.telemetryIds.length>20000)session.telemetryIds=session.telemetryIds.slice(-15000);
  session.snapshots++;session.ueSamples+=Number(m.ues)||0;
 }
 // Keep the A3 simulation ledger independently versioned so an existing v7
 // browser session can rebuild these new counters from the relay's snapshot replay.
 if(!session.a3AnalyticsIds.includes(key)){
  const a3CandidatesThis=Number(m.normalCandidates)||0,a3TargetsThis=Number(m.normalTargets??m.normal_targets??0)||0;
  session.a3SimProposals+=a3TargetsThis;session.a3PendingTtt+=Math.max(0,a3CandidatesThis-a3TargetsThis);
  session.a3AnalyticsIds.push(key);if(session.a3AnalyticsIds.length>20000)session.a3AnalyticsIds=session.a3AnalyticsIds.slice(-15000);
 }
 if(session.analyticsIds.includes(key)){logInfo('Duplicate analytics snapshot ignored',{snapshotId,runId});persist();render();return;}
 session.analyticsIds.push(key);if(session.analyticsIds.length>20000)session.analyticsIds=session.analyticsIds.slice(-15000);
 session.snapshotIds.push(key);if(session.snapshotIds.length>20000)session.snapshotIds=session.snapshotIds.slice(-15000);
 last={...m,timestamp:m.timestamp};latestRows=m.rows||[];
 const diag=m.diag||m.diagnostics||m.modelDiagnostics||{};
 session.mlEvaluated+=Number(m.modelEvaluated??m.supportedCount??diag.evaluated)||0;session.mlPredicted+=Number(diag.modelHandover??diag.handover??m.modelHandover??m.mlTargets??m.handoverPredictions)||0;session.stay+=Number(diag.stay??m.modelStay??m.stayOutputs)||0;
 session.sent+=Number(m.latestBatch??m.decisionsSent)||0;let latency=Number(diag.inferenceMs??diag.latencyMs??m.inferenceMs??m.latencyMs);if(latency>0){session.latencies.push(latency);if(session.latencies.length>5000)session.latencies.shift()}
 persist();logInfo('Snapshot analytics processed',{runId,snapshotId,sessionSnapshots:session.snapshots,ueSamples:session.ueSamples,uesInSnapshot:Number(m.ues)||0,gnbsReceived:Number(m.gnbs)||0,a3CandidatesFromSpace2:a3CandidatesThis,a3QualifiedFromSpace2:a3TargetsThis,a3SimulatedProposals:a3TargetsThis,a3PendingTttThisSnapshot:Math.max(0,a3CandidatesThis-a3TargetsThis),modelEvaluated:Number(m.modelEvaluated??m.supportedCount??diag.evaluated)||0,modelStay:Number(diag.stay??m.modelStay??m.stayOutputs)||0,modelHandover:Number(diag.modelHandover??diag.handover??m.modelHandover??m.mlTargets??m.handoverPredictions)||0,decisionsSentThisSnapshot:Number(m.latestBatch??m.decisionsSent)||0,inferenceMs:latency>0?latency:null});sessionLog('snapshot analytics received');render();
}

function confirmation(m){
 // Confirmations are valid only when they belong to the currently established Space 1 run.
 // This prevents late/replayed confirmations from being mixed into a fresh dashboard session.
 if(!session.runId || !m.run_id || m.run_id!==session.runId){logWarn('Confirmation ignored because run ID is missing or mismatched',{activeRunId:session.runId,confirmationRunId:m.run_id,ue:m.ue_id,status:m.status});return;}
 const status=String(m.status||'');
 // A Space 1 batch may be replayed after reconnect. Count each decision once.
 const id=String(m.decision_id||`${m.ue_id||'UE'}|${m.previous_serving_gnb||''}|${m.target_gnb||m.updated_serving_gnb||''}|${m.timestamp||''}`);
 if(session.confirmationIds.includes(id)){return;}
 session.confirmationIds.push(id);if(session.confirmationIds.length>20000)session.confirmationIds=session.confirmationIds.slice(-15000);
 // Every execution confirmation proves that one ML handover decision was sent.
 // Use it as a verified lower bound when Space 2 analytics packets are missing.
 session.sent=Math.max(Number(session.sent)||0,session.confirmationIds.length);
 session.mlPredicted=Math.max(Number(session.mlPredicted)||0,session.confirmationIds.length);
 const isAlready=status==='ALREADY_SERVING'||m.already_serving===true;
 const ok=status==='HANDOVER_EXECUTED'||m.executed===true;
 // ALREADY_SERVING is not a new successful handover, even though Space 1 marks it success=true.
 if(isAlready)session.already++;else if(ok)session.success++;else session.failed++;
 const d=duration(m);session.events.push({id,ue:m.ue_id,from:m.previous_serving_gnb,to:m.updated_serving_gnb||m.target_gnb,status:status|| (ok?'SUCCESS':'REJECTED'),ok,duration:d,time:new Date(m.timestamp||Date.now()).toLocaleTimeString()});
 if(session.events.length>1000)session.events.shift();persist();logInfo('Handover execution confirmation',{runId:m.run_id,decisionId:id,ue:m.ue_id,from:m.previous_serving_gnb||null,to:m.updated_serving_gnb||m.target_gnb||null,status:status|| (ok?'SUCCESS':'REJECTED'),classification:isAlready?'already-serving':ok?'executed':'rejected',durationMs:d});
}
function eventRows(){return session.events.slice(-15).reverse().map(e=>`<div class="event"><span><b>${e.ue||'UE'}</b> · ${e.from||'—'} → ${e.to||'—'}</span><span class="${e.ok?'good':'bad'}">${e.status}</span><span class="muted">${e.duration?`${e.duration} ms · `:''}${e.time}</span></div>`).join('')||'<div class="empty">No confirmed handovers in this session yet.</div>'}
render();logInfo('Dashboard initialized',{storageKey:STORE,restoredRunId:session.runId,restoredSnapshots:session.snapshots});sessionLog('initial load');connect();setInterval(()=>{render();sessionLog('5-second UI refresh')},5000);
