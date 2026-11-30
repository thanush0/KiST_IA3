import './space2.css';

const $ = s => document.querySelector(s);
const fmt = (v, n=1) => Number.isFinite(Number(v)) ? Number(v).toFixed(n) : '—';
const esc = s => String(s ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let socket=null, retryTimer=null, lastState=null, lastRx=0, rxCount=0, txCount=0;
let model=null, modelRetryTimer=null, normalPending=new Map(), sentKeys=new Map(), currentRows=[];
const modelHistory=new Map(); let lastHistorySequence=null, processing=false, processAgain=false;
const modelCellId=gnbId=>{const m=/^GNB-(\d{2})$/.exec(String(gnbId||''));if(!m)return null;const n=Number(m[1]);return n>=1&&n<=19?n-1:null;};
let page=0, pageSize=50, confirmed=0, rejected=0, alreadyServing=0, lastConfirmation='—';
const handledConfirmationIds=new Set();
const runtimeLog=(message)=>{
 const timestamp=new Date().toISOString();
 const line=`[Space 2 ${new Date().toLocaleTimeString()}] ${message}`;
 console.info(line);
 // Browser logs do not appear in the launcher terminal. Forward concise runtime events
 // through the existing relay so the launcher terminal can display them.
 if(socket?.readyState===WebSocket.OPEN){
  try{socket.send(JSON.stringify({type:'space2-runtime-log',timestamp,message:String(message)}));}catch{}
 }
};

$('#app').innerHTML = `
<div class="s2-shell">
 <header class="s2-top">
  <a class="s2-brand" href="/"><span class="s2-logo">5G</span><span><small>RAN DIGITAL TWIN · SPACE 2</small><b>Handover Intelligence</b></span></a>
  <div class="s2-status"><i id="linkDot"></i><span id="linkText">CONNECTING TO SPACE 1</span><span class="s2-divider"></span><span id="syncText">NO DATA RECEIVED</span><a href="/live-dashboard.html" class="s2-back">LIVE DASHBOARD ↗</a><a href="/" class="s2-back">← SPACE 1</a></div>
 </header>

 <section class="s2-overview">
  <div><small>LIVE UE POPULATION</small><b id="ueTotal">Waiting for data</b><span id="ueSub">All received UEs are classified automatically</span></div>
  <div><small>LIVE gNB SITES</small><b id="gnbTotal">—</b><span>Received from Space 1</span></div>
  <div><small>LAST DATA SYNC</small><b id="lastSync">—</b><span id="rxTotal">0 snapshots received</span></div>
  <div><small>PROJECT MODEL</small><b id="modelTop">Not configured</b><span id="modelHint">Waiting for trained model file</span></div>
 </section>

 <section class="s2-pipeline">
  <div class="s2-section-title"><div><small>LIVE PROCESSING ARCHITECTURE</small><h2>One shared Space 1 input · two independent handover methods</h2></div><span class="pipeline-live" id="pipelineState">WAITING FOR DATA</span></div>
  <div class="shared-input">
   <div class="pipe-node active"><em>01</em><b>SPACE 1 LIVE DATA</b><small>All UE records + all gNB records</small></div><span class="pipe-arrow">→</span>
   <div class="pipe-node"><em>02</em><b>RECEIVE & VALIDATE</b><small>Timestamp · IDs · connection state</small></div><span class="pipe-arrow">→</span>
   <div class="pipe-node"><em>03</em><b>FEATURE EXTRACTION</b><small>Mobility · radio · network · candidate cells</small></div><span class="pipe-arrow">→</span>
   <div class="pipe-node"><em>04</em><b>SHARED PREPROCESSING</b><small>Same input snapshot for both methods</small></div>
  </div>
  <div class="branch-split"><span>↙</span><span>↘</span></div>
  <div class="pipeline-branches">
   <article class="branch branch-normal">
    <div class="branch-title"><span class="branch-line normal"></span><b>BRANCH A · NORMAL HANDOVER</b><span class="branch-tag">CONVENTIONAL</span></div>
    <div class="branch-steps"><div><em>A1</em><b>Signal evaluation</b><small>Serving vs all neighbour RSRP</small></div><span>→</span><div><em>A2</em><b>Hysteresis + TTT</b><small>3 dB · 1.8 seconds</small></div><span>→</span><div><em>A3</em><b>Normal target</b><small>Baseline decision per UE</small></div></div>
   </article>
   <article class="branch branch-ml">
    <div class="branch-title"><span class="branch-line ml"></span><b>BRANCH B · PROPOSED PROJECT MODEL</b><span class="branch-tag">ML INFERENCE</span></div>
    <div class="branch-steps"><div><em>B1</em><b>5-reading history</b><small>Serving + four neighbours</small></div><span>→</span><div><em>B2</em><b>Trained HandoverLLM</b><small>Trained 19-cell synthetic checkpoint</small></div><span>→</span><div><em>B3</em><b>ReturnGuard</b><small>2 s · 5 dB · rescue SINR</small></div></div>
   </article>
  </div>
 </section>

 <section class="s2-comparison">
  <article class="method-card normal-card">
   <div class="method-head"><div><small>BRANCH A · BASELINE METHOD</small><h2>Normal Handover Method</h2></div><span class="method-chip">RULE-BASED</span></div>
   <p class="method-intro">Every received UE is evaluated against its serving gNB and all available neighbouring gNBs using the same Space 1 measurements.</p>
   <div class="method-kpis">
    <div><small>UEs evaluated</small><b id="normalEvaluated">—</b></div>
    <div><small>A3 candidates detected</small><b id="normalCandidates">—</b></div>
    <div><small>TTT-qualified targets</small><b id="normalTargets">—</b></div>
    <div><small>Hysteresis</small><b>3 dB</b></div>
    <div><small>Time-to-trigger</small><b>1.8 s</b></div>
   </div>
   <div class="decision-box"><small>NORMAL METHOD OUTPUT</small><b id="normalSummary">Waiting for Space 1 data</b><span id="normalDetail">No UE records received yet.</span></div>
   <div class="method-foot">Baseline only: normal-method targets are calculated for comparison and do not control UE handovers.</div>
  </article>

  <article class="method-card ml-card">
   <div class="method-head"><div><small>BRANCH B · PROPOSED PROJECT METHOD</small><h2>ML-Based Handover Prediction</h2></div><span class="method-chip ml-chip">PROJECT MODEL</span></div>
   <p class="method-intro">Each supported UE is evaluated by the bundled trained PyTorch HandoverLLM using five RSRP samples for its serving cell and up to four physically eligible mapped neighbours. The 19-cell ID-order mapping is provisional, not geographically calibrated. ReturnGuard is applied before decisions are sent.</p>
   <div class="model-state" id="modelState"><b>Connecting to trained HandoverLLM service</b><span>Actual PyTorch inference is required; no linear-ranker substitute is used.</span></div>
   <div class="method-kpis">
    <div><small>UEs evaluated</small><b id="mlEvaluated">—</b></div>
    <div><small>Valid ML targets</small><b id="mlTargets">—</b></div>
    <div><small>Decisions sent</small><b id="mlSent">0</b></div>
    <div><small>Model status</small><b id="mlStatus">Unavailable</b></div>
   </div>
   <div class="decision-box ml-decision"><small>PROPOSED METHOD OUTPUT</small><b id="mlSummary">Waiting for trained model</b><span id="mlDetail">No model predictions are available.</span></div>
   <div class="method-foot">Only the proposed ML branch has execution authority. Targets must pass Space 1 availability, coverage and load validation.</div>
  </article>
 </section>

 <section class="s2-results">
  <div class="s2-section-title"><div><small>ALL-UE SIDE-BY-SIDE RESULTS</small><h2>Live handover comparison for the complete UE population</h2></div><span class="result-stamp" id="resultStamp">NO DATA</span></div>
  <div class="result-kpis">
   <div><small>UEs in current snapshot</small><b id="rTotal">0</b></div>
   <div><small>Normal targets</small><b id="rNormal">0</b></div>
   <div><small>ML proposed targets</small><b id="rML">0</b></div>
   <div><small>ML decisions transmitted · total</small><b id="rSent">0</b></div>
   <div><small>Executed handovers</small><b id="rConfirmed">0</b></div>
   <div><small>Rejected decisions</small><b id="rRejected">0</b></div>
   <div><small>Already serving target</small><b id="rAlready">0</b></div>
  </div>
  <div class="table-toolbar"><span id="tableSummary">Waiting for all UE data…</span><div><button id="prevPage" class="page-btn" disabled>← Previous</button><span id="pageInfo">Page 0 / 0</span><button id="nextPage" class="page-btn" disabled>Next →</button></div></div>
  <div class="table-wrap">
   <table class="ue-table"><thead><tr><th>UE ID</th><th>Serving gNB</th><th>Serving RSRP</th><th>Normal target</th><th>Proposed ML target</th><th>ML confidence / P(stay)</th><th>Execution state</th></tr></thead><tbody id="ueRows"><tr><td colspan="7" class="empty">Waiting for Space 1 telemetry…</td></tr></tbody></table>
  </div>
  <p class="metric-note">Every received UE is classified on each snapshot; only mapped UEs with a physically eligible mapped neighbour enter HandoverLLM inference. Excluded UEs are counted by reason. All gNB records are received, while the trained 19-cell checkpoint can use at most four neighbours per UE. The table is paginated for readability; pagination does not limit processing. Prediction accuracy, precision, recall and F1 are not shown without valid labelled ground truth.</p>
 </section>

 <section class="s2-execution">
  <div class="s2-section-title"><div><small>PER-SNAPSHOT TRANSMISSION DIAGNOSTICS</small><h2>Why ML proposals are or are not sent</h2></div><span class="pipeline-live">LIVE BREAKDOWN</span></div>
  <div class="execution-grid">
   <div><small>PROPOSED TARGETS</small><b data-diag="proposed">0</b></div>
   <div><small>ELIGIBLE / QUEUED</small><b data-diag="queued">0</b></div>
   <div><small>OUTSIDE COVERAGE</small><b data-diag="outside">0</b></div>
   <div><small>UNAVAILABLE</small><b data-diag="unavailable">0</b></div>
   <div><small>OVERLOADED</small><b data-diag="overloaded">0</b></div>
   <div><small>COOLDOWN</small><b data-diag="cooldown">0</b></div>
   <div><small>RELAY OFFLINE</small><b data-diag="relay">0</b></div>
   <div><small>NO HANDOVER ACTION</small><b data-diag="noHandover">0</b></div>
   <div><small>UNSUPPORTED SERVING CELLS</small><b data-diag="unsupported">0</b></div>
   <div><small>NO ELIGIBLE NEIGHBOURS</small><b data-diag="noCandidates">0</b></div>
   <div><small>MODEL EVALUATED</small><b data-diag="evaluated">0</b></div>
   <div><small>MODEL CHOSE STAY</small><b data-diag="stay">0</b></div>
   <div><small>MODEL CHOSE HANDOVER</small><b data-diag="modelHandover">0</b></div>
   <div><small>MODEL INFERENCE ERRORS</small><b data-diag="modelErrors">0</b></div>
   <div><small>UE RECORDS RECEIVED</small><b data-diag="received">0</b></div>
   <div><small>UE RECORDS CLASSIFIED</small><b data-diag="classified">0</b></div>
   <div><small>NOT MODEL-EVALUATED</small><b data-diag="notEvaluated">0</b></div>
   <div><small>UNSUPPORTED SERVING CELL</small><b data-diag="unsupportedServing">0</b></div>
   <div><small>MISSING SERVING MEASUREMENT</small><b data-diag="missingServingMeasurement">0</b></div>
   <div><small>NO MAPPED NEIGHBOUR</small><b data-diag="noMappedNeighbour">0</b></div>
   <div><small>NO PHYSICALLY ELIGIBLE NEIGHBOUR</small><b data-diag="noPhysicalNeighbour">0</b></div>
  </div>
  <p class="metric-note">Every UE record is classified. Only mapped UEs with a physically eligible mapped neighbour enter model inference. Exclusion reasons are counted separately. All gNB records are received, but this checkpoint supports 19 mapped cells and at most four neighbour inputs per UE. Space 1 remains the final execution authority.</p>
 </section>
<section class="s2-execution">
  <div class="s2-section-title"><div><small>TWO-WAY HANDOVER CONTROL</small><h2>Space 2 → Space 1 execution feedback</h2></div><span class="pipeline-live" id="executionLive">WAITING</span></div>
  <div class="execution-grid">
   <div><small>LAST BATCH SENT</small><b id="batchSent">0 decisions</b></div>
   <div><small>SPACE 1 EXECUTION RESULTS</small><b id="confirmSummary">0 executed · 0 rejected · 0 already serving</b></div>
   <div><small>LAST CONFIRMATION</small><b id="lastConfirm">—</b></div>
   <div><small>EXECUTION AUTHORITY</small><b>Proposed ML branch only</b></div>
  </div>
  <p class="metric-note">The normal method is a comparison baseline only. The proposed ML branch sends validated target recommendations to Space 1, which executes or rejects each UE handover and returns confirmation.</p>
 </section>
 <footer class="s2-footer"><span>SPACE 2 · INDEPENDENT APPLICATION PAGE</span><span>All-UE evaluation · shared live input · local simulation</span></footer>
</div>`;

function setLink(text,ok=false){$('#linkText').textContent=text;$('#linkDot').classList.toggle('ok',ok);}
function connect(){
 clearTimeout(retryTimer);
 try{
  socket=new WebSocket(new URLSearchParams(location.search).get('relay')||'ws://localhost:8787?role=space2');
  setLink('CONNECTING TO SPACE 1');
  socket.onopen=()=>setLink('RELAY CONNECTED · WAITING FOR SPACE 1',true);
  socket.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch{return}handleMessage(m)};
  socket.onclose=()=>{setLink('RELAY DISCONNECTED · RETRYING');retryTimer=setTimeout(connect,1800)};
  socket.onerror=()=>setLink('RELAY CONNECTION ERROR');
 }catch{setLink('INVALID RELAY URL');retryTimer=setTimeout(connect,1800)}
}
function handleMessage(m){
 if(m.type==='relay-status')return;
 if(m.type==='peer-status'&&m.peer==='space1'){setLink(m.status==='connected'?'SPACE 1 CONNECTED · SYNCING':'SPACE 1 DISCONNECTED',m.status==='connected');return;}
 if(m.type==='space1-state'){lastState=m;lastRx=Date.now();rxCount++;$('#syncText').textContent='LIVE · RECEIVED JUST NOW';$('#pipelineState').textContent='LIVE SPACE 1 DATA RECEIVED';if(rxCount===1||rxCount%10===0)runtimeLog(`Telemetry received: ${(m.ues||[]).length} UEs, ${(m.gnbs||[]).length} gNBs (snapshot ${m.sequence??'n/a'})`);processSnapshot();}
 if(m.type==='handover-confirmation')handleConfirmation(m);
 if(m.type==='handover-confirmations'&&Array.isArray(m.confirmations))m.confirmations.forEach(handleConfirmation);
}
function normalDecision(ue,gnbs,now){
 const cs=ue.candidate_measurements||[];
 const eligible=cs.filter(c=>c.gnb_id!==ue.serving_gnb&&Number(c.rsrp_dbm)>=-110&&c.in_coverage!==false&&gnbs.get(c.gnb_id)?.availability_status!=='UNAVAILABLE'&&Number(gnbs.get(c.gnb_id)?.network_load_pct??0)<98);
 eligible.sort((a,b)=>Number(b.rsrp_dbm)-Number(a.rsrp_dbm));
 const best=eligible[0], serving=Number(ue.signals?.rsrp);
 const key=ue.ue_id, trigger=!!best&&Number(best.rsrp_dbm)>=serving+3;
 if(!trigger){normalPending.delete(key);return {target:null,candidate:null,reason:'No neighbour exceeds serving RSRP by 3 dB'};}
 let pending=normalPending.get(key);
 if(!pending||pending.target!==best.gnb_id){normalPending.set(key,{target:best.gnb_id,since:now});return {target:null,candidate:best,reason:'A3 threshold met · TTT started'};}
 const elapsed=now-pending.since;
 return {target:elapsed>=1800?best.gnb_id:null,candidate:best,reason:elapsed>=1800?'3 dB hysteresis + 1.8 s TTT satisfied':`TTT ${Math.min(1.8,elapsed/1000).toFixed(1)} / 1.8 s`};
}
function historyFor(ueId, gnbId, value, sequence){
 const key=`${ueId}|${gnbId}`;
 let h=modelHistory.get(key)||[];
 if(lastHistorySequence!==sequence){h=[...h,Number(value)];if(h.length>5)h=h.slice(-5);modelHistory.set(key,h);}
 if(!h.length)h=[Number(value)];
 return Array(5-h.length).fill(h[0]).concat(h).slice(-5);
}
function makeModelReports(ues, sequence, gnbMap){
 const reports=[], supported=new Set(), unsupportedIds=new Set(), noCandidateIds=new Set();
 const exclusion={unsupportedServing:0,missingServingMeasurement:0,noMappedNeighbour:0,noPhysicalNeighbour:0};
 let unsupportedMap=0, noEligibleNeighbours=0;
 for(const ue of ues){
  const servingId=modelCellId(ue.serving_gnb);
  if(servingId===null){unsupportedMap++;exclusion.unsupportedServing++;unsupportedIds.add(ue.ue_id);continue;}
  const all=(ue.candidate_measurements||[]).filter(c=>modelCellId(c.gnb_id)!==null);
  const serving=all.find(c=>c.gnb_id===ue.serving_gnb);
  if(!serving){unsupportedMap++;exclusion.missingServingMeasurement++;unsupportedIds.add(ue.ue_id);continue;}
  const servingHist=historyFor(ue.ue_id,ue.serving_gnb,serving.rsrp_dbm,sequence);
  // Model supports at most four neighbours. Keep the strongest physically eligible,
  // mapped neighbours; all remaining gNB records remain available to the A3 baseline.
  const mappedNeighbours=all.filter(c=>c.gnb_id!==ue.serving_gnb);
  if(!mappedNeighbours.length){noEligibleNeighbours++;exclusion.noMappedNeighbour++;noCandidateIds.add(ue.ue_id);continue;}
  const neighbours=mappedNeighbours.filter(c=>{
    if(c.in_coverage!==true)return false;
    const site=gnbMap.get(c.gnb_id);
    if(!site||site.availability_status==='UNAVAILABLE'||Number(site.network_load_pct??c.network_load_pct??0)>=98)return false;
    const radius=Number(site.coverage_radius_m||0),distance=Number(c.distance_m);
    return Number.isFinite(distance)&&(!radius||distance<=radius);
  }).sort((a,b)=>Number(b.rsrp_dbm)-Number(a.rsrp_dbm)).slice(0,4)
    .map(c=>({cell_id:modelCellId(c.gnb_id),gnb_id:c.gnb_id,
      rsrp:historyFor(ue.ue_id,c.gnb_id,c.rsrp_dbm,sequence)}));
  if(!neighbours.length){noEligibleNeighbours++;exclusion.noPhysicalNeighbour++;noCandidateIds.add(ue.ue_id);continue;}
  reports.push({ue_id:ue.ue_id,serving_cell:servingId,speed_kmh:Number(ue.speed_kmh||0),
    sinr_db:Number(ue.signals?.sinr||0),serving_rsrp:servingHist,neighbors:neighbours});
  supported.add(ue.ue_id);
 }
 lastHistorySequence=sequence;
 return {reports,supported,unsupportedMap,noEligibleNeighbours,unsupportedIds,noCandidateIds,exclusion};
}
async function requestModel(reports){
 if(!model||!reports.length)return new Map();
 const response=await fetch('http://127.0.0.1:8081/v1/infer',{
  method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({reports})
 });
 if(!response.ok)throw new Error(`HandoverLLM service HTTP ${response.status}`);
 const payload=await response.json();
 return new Map((payload.results||[]).map(x=>[x.ue_id,x]));
}
async function processSnapshot(){
 if(processing){processAgain=true;return;}
 if(!lastState)return;
 processing=true;
 const snapshot=lastState, sequence=snapshot.sequence??snapshot.timestamp;
 const ues=snapshot.ues||[],gnbs=snapshot.gnbs||[];
 try{
  const gnbMap=new Map(gnbs.map(g=>[g.gnb_id,g]));
  const {reports,supported,unsupportedMap,noEligibleNeighbours,unsupportedIds,noCandidateIds,exclusion}=makeModelReports(ues,sequence,gnbMap);
  const mlResults=await requestModel(reports);
  // Do not execute decisions from an obsolete snapshot if a newer one arrived during inference.
  if(lastState!==snapshot){processAgain=true;return;}
  const now=Date.now(),rows=[],decisions=[];
  let normalCount=0,normalCandidateCount=0,mlCount=0;
  const diag={proposed:0,eligible:0,outside:0,unavailable:0,overloaded:0,cooldown:0,relay:0,queued:0,noHandover:0,unsupported:unsupportedMap,noCandidates:noEligibleNeighbours,evaluated:0,stay:0,modelHandover:0,modelErrors:0,...exclusion,received:ues.length,classified:ues.length,notEvaluated:Math.max(0,ues.length-supported.size)};
  for(const ue of ues){
   const normal=normalDecision(ue,gnbMap,now);
   const raw=mlResults.get(ue.ue_id);
   let ml=null;
   if(raw?.status==='OK'){
    diag.evaluated++;
    if(raw.action==='STAY')diag.stay++;
    if(raw.action==='HANDOVER')diag.modelHandover++;
    const targetGnb=raw.target_cell===null?null:`GNB-${String(Number(raw.target_cell)+1).padStart(2,'0')}`;
    ml={target:targetGnb,score:Number(raw.confidence),margin:Number(raw.p_stay),
      confidence:Number(raw.confidence),pStay:Number(raw.p_stay),reason:raw.action,
      source:raw.source,returnGuard:raw.return_guard};
   }
   if(normal.candidate)normalCandidateCount++;
   if(normal.target)normalCount++;
   if(ml?.target){mlCount++;diag.proposed++}
   if(raw && raw.status!=='OK')diag.modelErrors++;
   let execution='Not recommended';
   if(ml?.target){
    const prev=sentKeys.get(ue.ue_id),cooldown=prev&&now-prev.at<6000;
    const targetAvailable=gnbMap.get(ml.target);
    const targetMeasurement=(ue.candidate_measurements||[]).find(c=>c.gnb_id===ml.target);
    const targetRadius=Number(targetAvailable?.coverage_radius_m||0);
    const physicallyEligible=!!targetMeasurement&&targetMeasurement.in_coverage===true&&
      (!targetRadius||Number(targetMeasurement.distance_m)<=targetRadius*1.2);
    if(!targetAvailable||targetAvailable.availability_status==='UNAVAILABLE'){
     execution='Blocked: target unavailable';diag.unavailable++;
    }else if(!physicallyEligible){
     execution='Blocked: outside Space 1 coverage';diag.outside++;
    }else if(Number(targetAvailable.network_load_pct)>=98){
     execution='Blocked: target overloaded';diag.overloaded++;
    }else if(!cooldown&&socket?.readyState===WebSocket.OPEN){
     decisions.push({type:'handover-decision',source:'space2',run_id:snapshot.run_id||null,decision_id:`S2-${now}-${ue.ue_id}`,
      ue_id:ue.ue_id,target_gnb:ml.target,timestamp:new Date().toISOString(),
      model:{type:'HandoverLLM',version:'city_radio_map_e3',confidence:ml.confidence,
       p_stay:ml.pStay,return_guard:true}});
     sentKeys.set(ue.ue_id,{target:ml.target,at:now});execution='Decision queued';diag.eligible++;diag.queued++;
    }else if(cooldown){execution='Cooldown';diag.cooldown++;}else{execution='Relay offline';diag.relay++;}
   }else if(ml){execution='MODEL STAY · no handover';diag.noHandover++;}
   else if(unsupportedIds.has(ue.ue_id))execution='Unsupported serving cell';
   else if(noCandidateIds.has(ue.ue_id))execution='No eligible neighbour';
   else if(raw?.status==='UNSUPPORTED')execution='Unsupported model input';
   else if(raw && raw.status!=='OK')execution='Model inference error';
   else execution=model?'No model result':'Model unavailable';
   rows.push({ue,normal,ml,execution});
  }
  currentRows=rows;
  runtimeLog(`Snapshot ${sequence??'n/a'} processed: ${ues.length} UEs | ${diag.evaluated} model evaluated | ${diag.stay} STAY | ${diag.modelHandover} HANDOVER | ${mlCount} ML targets | queued ${decisions.length} | physically eligible neighbours were pre-filtered | blocked coverage ${diag.outside}, unavailable ${diag.unavailable}, overloaded ${diag.overloaded}, cooldown ${diag.cooldown}, relay ${diag.relay}`);
  if(decisions.length)sendBatch(decisions);
  renderSnapshot({ues,gnbs,normalCount,normalCandidateCount,mlCount,decisionsSent:decisions.length,
   supportedCount:supported.size,unsupportedCount:unsupportedMap,noCandidateCount:noEligibleNeighbours,diag});
 }catch(error){
  model=null;
  clearTimeout(modelRetryTimer);modelRetryTimer=setTimeout(loadModel,5000);
  $('#modelTop').textContent='Inference error';
  $('#modelHint').textContent=String(error.message||error);
  $('#modelState').innerHTML=`<b>HandoverLLM inference unavailable</b><span>${esc(error.message||error)}. No ML decisions were sent.</span>`;
  $('#mlStatus').textContent='Error';
 }finally{
  processing=false;
  if(processAgain){processAgain=false;processSnapshot();}
 }
}
function sendBatch(decisions){
 if(!socket||socket.readyState!==WebSocket.OPEN||!decisions.length)return;
 socket.send(JSON.stringify({type:'handover-decisions',source:'space2',batch_id:`S2-BATCH-${Date.now()}`,timestamp:new Date().toISOString(),decisions}));
 txCount+=decisions.length;
 $('#batchSent').textContent=`${decisions.length} decisions`;
 $('#mlSent').textContent=txCount.toLocaleString();
 $('#rSent').textContent=txCount.toLocaleString();
 $('#executionLive').textContent='ML DECISION BATCH SENT';
 runtimeLog(`Sent ${decisions.length} ML handover decision(s) to Space 1`);
}
function renderSnapshot({ues,gnbs,normalCount,normalCandidateCount=0,mlCount,decisionsSent,supportedCount=0,unsupportedCount=0,noCandidateCount=0,diag={}}){
 const stamp=lastState.timestamp||new Date().toISOString();
 $('#ueTotal').textContent=ues.length.toLocaleString();
 $('#ueSub').textContent=`${ues.length.toLocaleString()} UE records received · ${gnbs.length.toLocaleString()} gNB records received`;
 $('#gnbTotal').textContent=gnbs.length.toLocaleString();
 $('#lastSync').textContent=new Date(stamp).toLocaleTimeString();
 $('#rxTotal').textContent=`${rxCount.toLocaleString()} snapshots received`;
 $('#syncText').textContent=`SYNCED ${Math.max(0,(Date.now()-lastRx)/1000).toFixed(1)}s AGO`;
 $('#pipelineState').textContent='ALL UE RECORDS PROCESSED';
 $('#resultStamp').textContent=`SNAPSHOT ${lastState.sequence??'—'} · ${new Date(stamp).toLocaleTimeString()}`;
 $('#normalEvaluated').textContent=ues.length.toLocaleString();
 $('#normalCandidates').textContent=normalCandidateCount.toLocaleString();
 $('#normalTargets').textContent=normalCount.toLocaleString();
 $('#normalSummary').textContent=`${normalCandidateCount.toLocaleString()} A3 candidates · ${normalCount.toLocaleString()} TTT-qualified targets`;
 $('#normalDetail').textContent=`Candidates meet the 3 dB neighbour threshold; qualified targets additionally complete the 1.8 s TTT. ${ues.length.toLocaleString()} UEs evaluated across ${gnbs.length.toLocaleString()} gNBs.`;
 $('#mlEvaluated').textContent=supportedCount.toLocaleString();
 $('#mlTargets').textContent=mlCount.toLocaleString();
 $('#mlStatus').textContent=model?'Active':'Unavailable';
 $('#modelTop').textContent=model?'HandoverLLM active':'Not connected';
 $('#modelHint').textContent=model?`PyTorch CPU · ${supportedCount.toLocaleString()} supported UEs`:'Waiting for local inference service';
 $('#modelState').innerHTML=model?`<b>Trained HandoverLLM active · ReturnGuard enabled</b><span>${supportedCount.toLocaleString()} of ${ues.length.toLocaleString()} received UEs submitted for inference. ${unsupportedCount.toLocaleString()} were excluded by serving-cell mapping/measurement; ${noCandidateCount.toLocaleString()} had no eligible mapped neighbour. All ${gnbs.length.toLocaleString()} gNB records were received, but the checkpoint supports only the provisional GNB-01–GNB-19 ID mapping and accepts up to four neighbours per UE. GNB-20 is excluded from model inference. The exclusions are itemized below; no unsupported UE is silently counted as model-evaluated. The mapping is not geographically calibrated and radio-map context is unknown.</span>`:'<b>HandoverLLM service not connected</b><span>Start the local model service to enable real inference.</span>';
 $('#mlSummary').textContent=`${mlCount.toLocaleString()} proposed ML targets`;
 $('#mlDetail').textContent=`${supportedCount.toLocaleString()} UEs evaluated by the trained model · ${decisionsSent.toLocaleString()} target decisions sent in this snapshot`;
 $('#rTotal').textContent=ues.length.toLocaleString();
 $('#rNormal').textContent=normalCount.toLocaleString();
 $('#rML').textContent=mlCount.toLocaleString();
 $('#rSent').textContent=txCount.toLocaleString();
 $('#rConfirmed').textContent=confirmed.toLocaleString();
 $('#rRejected').textContent=rejected.toLocaleString();
 $('#batchSent').textContent=`${decisionsSent.toLocaleString()} decisions`;
 const diagKeys=['proposed','eligible','outside','unavailable','overloaded','cooldown','relay','noHandover','unsupported','noCandidates','evaluated','stay','modelHandover','modelErrors','unsupportedServing','missingServingMeasurement','noMappedNeighbour','noPhysicalNeighbour','received','classified','notEvaluated'];
 for(const key of diagKeys){const node=document.querySelector(`[data-diag=\"${key}\"]`);if(node)node.textContent=Number(diag[key]||0).toLocaleString();}
  if(socket?.readyState===WebSocket.OPEN){
   try{socket.send(JSON.stringify({type:'space2-dashboard-update',run_id:lastState?.run_id||null,source_run_id:lastState?.run_id||null,timestamp:new Date().toISOString(),snapshot:lastState?.sequence??null,ues:ues.length,gnbs:gnbs.length,normalTargets:normalCount,normalCandidates:normalCandidateCount,mlTargets:mlCount,modelEvaluated:supportedCount,unsupported:unsupportedCount,noCandidates:noCandidateCount,exclusion,decisionsSent:txCount,latestBatch:decisionsSent,diag,rows:currentRows.map(({ue,normal,ml,execution})=>({ue:ue.ue_id,serving:ue.serving_gnb,normalTarget:normal?.target||null,normalCandidate:normal?.candidate?.gnb_id||null,normalReason:normal?.reason||null,mlTarget:ml?.target||null,confidence:ml?.confidence??null,pStay:ml?.pStay??null,execution}))}));}catch{}
  }
 $('#confirmSummary').textContent=`${confirmed} executed · ${rejected} rejected · ${alreadyServing} already serving`;
 $('#tableSummary').textContent=`Showing all ${ues.length.toLocaleString()} processed UEs · ${gnbs.length} gNB sites`;
 page=Math.min(page,Math.max(0,Math.ceil(currentRows.length/pageSize)-1));
 renderTable();
}
function renderTable(){
 const pages=Math.ceil(currentRows.length/pageSize),start=page*pageSize,items=currentRows.slice(start,start+pageSize);
 $('#ueRows').innerHTML=items.map(({ue,normal,ml,execution})=>`<tr>
  <td><b>${esc(ue.ue_id)}</b></td><td>${esc(ue.serving_gnb)}</td><td>${fmt(ue.signals?.rsrp)} dBm</td>
  <td>${normal?.target?`<span class="target normal-target">${esc(normal.target)}</span>`:'—'}</td>
  <td>${ml?.target?`<span class="target ml-target">${esc(ml.target)}</span>`:model?'—':'<span class="muted">Model unavailable</span>'}</td>
  <td>${ml?`${fmt(ml.confidence,3)} / ${fmt(ml.pStay,3)}`:'—'}</td><td><span class="state-pill ${execution==='Decision queued'?'queued':execution.startsWith('Blocked:')?'blocked':execution.startsWith('MODEL STAY')?'stay':execution.startsWith('Unsupported')||execution.startsWith('No eligible')?'muted-state':''}">${esc(execution)}</span></td>
 </tr>`).join('')||'<tr><td colspan="7" class="empty">Waiting for Space 1 telemetry…</td></tr>';
 $('#pageInfo').textContent=`Page ${pages? page+1:0} / ${pages}`;
 $('#prevPage').disabled=page<=0;$('#nextPage').disabled=page>=pages-1;
}
function handleConfirmation(m){
 const id=m.decision_id||`${m.ue_id}|${m.target_gnb}|${m.timestamp||''}`;
 if(handledConfirmationIds.has(id))return;
 handledConfirmationIds.add(id);
 if(handledConfirmationIds.size>10000)handledConfirmationIds.clear();
 if(m.status==='HANDOVER_EXECUTED'||m.executed===true){
  confirmed++;
  lastConfirmation=`${m.ue_id}: ${m.previous_serving_gnb||'—'} → ${m.updated_serving_gnb||'—'}`;
 }else if(m.status==='ALREADY_SERVING'||m.already_serving===true){
  alreadyServing++;
 }else if(!m.success){
  rejected++;
 }
 $('#rConfirmed').textContent=confirmed.toLocaleString();
 $('#rRejected').textContent=rejected.toLocaleString();
 $('#rAlready').textContent=alreadyServing.toLocaleString();
 $('#confirmSummary').textContent=`${confirmed} executed · ${rejected} rejected · ${alreadyServing} already serving`;
 $('#lastConfirm').textContent=lastConfirmation;
 $('#executionLive').textContent=m.status==='HANDOVER_EXECUTED'?'SPACE 1 EXECUTED':m.status==='ALREADY_SERVING'?'TARGET ALREADY SERVING':'SPACE 1 REJECTED';
 runtimeLog(`Space 1 confirmation: ${m.ue_id||'UE'} ${m.status|| (m.success?'SUCCESS':'REJECTED')}${m.reason?` — ${m.reason}`:''}`);
 const sent=sentKeys.get(m.ue_id);if(sent)sent.at=Date.now();
}
async function loadModel(){
 try{
  const r=await fetch('http://127.0.0.1:8081/healthz',{cache:'no-store'});
  if(!r.ok)throw new Error('HandoverLLM service is not responding');
  const status=await r.json();
  if(status.status!=='ok'||status.model!=='city_radio_map_e3.pt')throw new Error('Unexpected HandoverLLM service');
  model=status;
  $('#modelTop').textContent='HandoverLLM active';
  $('#modelHint').textContent='Trained city-aware PyTorch checkpoint · CPU';
  if(lastState)processSnapshot();
 }catch{
  model=null;
  clearTimeout(modelRetryTimer);modelRetryTimer=setTimeout(loadModel,3000);
  $('#modelTop').textContent='Not connected';
  $('#modelHint').textContent='Start the HandoverLLM bridge from the project launcher';
  $('#modelState').innerHTML='<b>HandoverLLM service not connected</b><span>Run npm run dev after activating the ai Conda environment. The launcher starts the trained model bridge.</span>';
 }
}
$('#prevPage').onclick=()=>{page=Math.max(0,page-1);renderTable()};
$('#nextPage').onclick=()=>{page=Math.min(Math.ceil(currentRows.length/pageSize)-1,page+1);renderTable()};
connect();
loadModel().then(()=>{if(lastState)processSnapshot()});
setInterval(()=>{if(lastState&&Date.now()-lastRx>4000){$('#syncText').textContent=`STALE · LAST PACKET ${Math.floor((Date.now()-lastRx)/1000)}s AGO`;$('#pipelineState').textContent='SPACE 1 DATA STREAM STALE';}},1000);
window.addEventListener('beforeunload',()=>{clearTimeout(retryTimer);clearTimeout(modelRetryTimer);socket?.close()});
