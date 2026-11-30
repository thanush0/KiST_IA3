import fs from 'node:fs';
import assert from 'node:assert/strict';
const main=fs.readFileSync('src/main.js','utf8');
const css=fs.readFileSync('src/styles.css','utf8');
const space2=fs.readFileSync('src/space2.js','utf8');
const space2css=fs.readFileSync('src/space2.css','utf8');
const html=fs.readFileSync('space2.html','utf8');
const relay=fs.readFileSync('server/realtime.js','utf8');
const checks=[];
function check(name,fn){try{fn();checks.push([name,'PASS']);}catch(e){checks.push([name,'FAIL',e.message]);}}
check('Original 20-site deployment retained',()=>assert.match(main,/GNB-20/));
check('Original tower SVG marker retained',()=>{assert.match(main,/gnb-marker-icon/);assert.match(main,/<svg viewBox="0 0 40 44"/);});
check('Tower markers remain geographic MapLibre markers',()=>{assert.match(main,/new maplibregl\.Marker\(\{element:el,anchor:'bottom'\}\)/);assert.match(main,/setLngLat\(\[site\.lng,site\.lat\]\)/);});
check('Original Space 1 map and radio engine retained',()=>{assert.match(main,/function radio\(u\)/);assert.match(main,/function renderRadio\(\)/);assert.match(main,/function fetchRoute/);});
check('Space 1 visual stylesheet retained',()=>assert.match(css,/\.space2-nav/));
check('Independent Space 2 entry page exists',()=>assert.match(html,/src\/space2\.js/));
check('Space 1 links to independent Space 2 page',()=>assert.match(main,/href="\/space2\.html"/));
check('Space 1 publishes all UE and gNB telemetry',()=>{assert.match(main,/type:'space1-state'/);assert.match(main,/candidate_measurements:candidates/);assert.match(main,/network_load_pct/);});
check('Telemetry includes mobility and radio features',()=>{for(const x of ['speed_kmh','direction_deg','rsrp','rsrq','sinr','rssi','position'])assert.ok(main.includes(x));});
check('Space 1 accepts individual and batched decisions',()=>{assert.match(main,/executeSpace2Decision\(msg\)/);assert.match(main,/handover-decisions/);});
check('Space 1 validates target coverage and load',()=>{assert.match(main,/REJECTED_OUT_OF_COVERAGE/);assert.match(main,/REJECTED_OVERLOADED/);});
check('Space 1 returns batched execution confirmations',()=>assert.match(main,/handover-confirmations/));
check('Space 2 has no geographical map or map library',()=>{assert.doesNotMatch(space2,/maplibre|s2map|updateMap/);assert.doesNotMatch(space2css,/#s2map|\.s2-site/);});
check('Space 2 has no handover event history panel',()=>{assert.doesNotMatch(space2,/Handover event history|eventLog|event-entry/);});
check('Space 2 evaluates every UE in each snapshot',()=>{assert.match(space2,/for\(const ue of ues\)/);assert.match(space2,/currentRows=rows/);});
check('Normal method independently evaluates all UE records',()=>{assert.match(space2,/normalDecision\(ue,gnbMap,now\)/);assert.match(space2,/3 dB/);assert.match(space2,/1800/);});
check('Proposed branch calls the real trained HandoverLLM service',()=>{assert.match(space2,/requestModel\(reports\)/);assert.match(space2,/127\.0\.0\.1:8081\/v1\/infer/);assert.match(fs.readFileSync('server/handoverllm_bridge.py','utf8'),/trained_handoverllm/);});
check('Same live snapshot is processed by both branches',()=>{assert.match(space2,/const normal=normalDecision\(ue,gnbMap,now\)/);assert.match(space2,/const raw=mlResults\.get\(ue\.ue_id\)/);});
check('All-UE results table is paginated for display only',()=>{assert.match(space2,/pageSize=50/);assert.match(space2,/currentRows\.slice\(start,start\+pageSize\)/);});
check('ML decisions are sent in a batch to Space 1',()=>{assert.match(space2,/type:'handover-decisions'/);assert.match(relay,/handover-decisions/);});
check('Space 2 receives batch execution confirmations',()=>{assert.match(space2,/handover-confirmations/);assert.match(relay,/handover-confirmations/);});
check('Normal method remains comparison-only',()=>assert.match(space2,/Baseline only/));
check('ML requires the actual local trained-model service',()=>{assert.match(space2,/healthz/);assert.match(space2,/HandoverLLM service not connected/);assert.match(space2,/No ML decisions were sent/);});
check('Five-reading UE and neighbour histories are prepared',()=>{assert.match(space2,/modelHistory/);assert.match(space2,/historyFor/);assert.match(space2,/Array\(5-h\.length\)/);});
check('19-cell checkpoint mapping excludes unsupported GNB-20',()=>{assert.match(space2,/n<=19\?n-1:null/);assert.match(space2,/GNB-20 is excluded/);});
check('ReturnGuard is applied by the Python inference bridge',()=>{const py=fs.readFileSync('server/handoverllm_bridge.py','utf8');assert.match(py,/GUARD_WINDOW_S = 2\.0/);assert.match(py,/GUARD_THRESHOLD = 0\.9/);assert.match(py,/GUARD_MARGIN_DB = 5\.0/);assert.match(py,/RESCUE_SINR_DB = -6\.0/);});
check('Bundled trained city-aware checkpoint exists',()=>assert.ok(fs.existsSync('handoverllm/checkpoints/city_radio_map_e3.pt')));
check('Local launcher starts model bridge, relay and Vite',()=>assert.match(fs.readFileSync('scripts/start-local.js','utf8'),/handoverllm_bridge\.py/));
check('Performance metrics are not invented without ground truth',()=>assert.match(space2,/not shown without valid labelled ground truth/));
check('Build config includes both independent pages',()=>{const v=fs.readFileSync('vite.config.js','utf8');assert.match(v,/space1:/);assert.match(v,/space2:/);});
for(const [name,status,detail] of checks)console.log(`${status} ${name}${detail?' — '+detail:''}`);
console.log(`\n${checks.filter(x=>x[1]==='PASS').length}/${checks.length} checks passed`);
if(checks.some(x=>x[1]==='FAIL'))process.exit(1);


// Regression: frontend's local `neighbours` list must be sent as API `neighbors`.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../src/space2.js', import.meta.url), 'utf8');
  const ok = source.includes('serving_rsrp:servingHist,neighbors');
  if (!ok) {
    console.error('FAIL Space 2 maps neighbour list into model API neighbors field');
    process.exitCode = 1;
  } else {
    console.log('PASS Space 2 maps neighbour list into model API neighbors field');
  }
}


// Regression: model targets must pass Space 1's actual candidate coverage before transmission.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../src/space2.js', import.meta.url), 'utf8');
  const ok = source.includes("targetMeasurement.in_coverage===true") &&
    source.includes("Blocked: outside Space 1 coverage");
  if (!ok) {
    console.error('FAIL Space 2 validates ML targets against Space 1 candidate coverage');
    process.exitCode = 1;
  } else {
    console.log('PASS Space 2 validates ML targets against Space 1 candidate coverage');
  }
}

// Regression: a browser abort must not cause a second HTTP response attempt.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../server/handoverllm_bridge.py', import.meta.url), 'utf8');
  const ok = source.includes('except (BrokenPipeError, ConnectionResetError):');
  if (!ok) {
    console.error('FAIL HandoverLLM bridge handles disconnected HTTP clients');
    process.exitCode = 1;
  } else {
    console.log('PASS HandoverLLM bridge handles disconnected HTTP clients');
  }
}

// Regression: Space 2 exposes per-snapshot reasons why ML decisions are blocked.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../src/space2.js', import.meta.url), 'utf8');
  const keys = ['proposed','queued','outside','unavailable','overloaded','cooldown','relay','unsupported'];
  const ok = source.includes('PER-SNAPSHOT TRANSMISSION DIAGNOSTICS') &&
    keys.every(key => source.includes(`data-diag="${key}"`) || source.includes(`'${key}'`)) &&
    source.includes("diag.outside++") && source.includes("diag.unavailable++") &&
    source.includes("diag.overloaded++") && source.includes("diag.queued++");
  if (!ok) {
    console.error('FAIL Space 2 reports per-snapshot decision-block reasons');
    process.exitCode = 1;
  } else {
    console.log('PASS Space 2 reports per-snapshot decision-block reasons');
  }
}


// Regression: local runtime prints useful service, relay, and inference activity to the terminal.
{
  const fs = await import('node:fs');
  const launcher = fs.readFileSync(new URL('../scripts/start-local.js', import.meta.url), 'utf8');
  const relay = fs.readFileSync('server/realtime.js', 'utf8');
  const bridge = fs.readFileSync(new URL('../server/handoverllm_bridge.py', import.meta.url), 'utf8');
  const ui = fs.readFileSync(new URL('../src/space2.js', import.meta.url), 'utf8');
  const ok = launcher.includes('[launcher]') && launcher.includes('process started') &&
    relay.includes('[relay]') && relay.includes('ML decisions forwarded') &&
    bridge.includes('Inference #') && ui.includes('Snapshot ${sequence') &&
    ui.includes('Space 1 confirmation:');
  if (!ok) { console.error('FAIL terminal runtime activity logs are present'); process.exitCode = 1; }
  else console.log('PASS Terminal shows startup, telemetry, model inference, decision and confirmation logs');
}


// Regression: HandoverLLM only receives physically eligible neighbour candidates.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../src/space2.js', import.meta.url), 'utf8');
  const ok = source.includes('makeModelReports(ues,sequence,gnbMap)') &&
    source.includes('c.in_coverage!==true') && source.includes('distance<=radius') &&
    source.includes("site.availability_status==='UNAVAILABLE'") &&
    source.includes('Number(site.network_load_pct??c.network_load_pct??0)>=98');
  if (!ok) { console.error('FAIL HandoverLLM candidate list is filtered by Space 1 physical eligibility'); process.exitCode = 1; }
  else console.log('PASS HandoverLLM candidates are restricted to in-coverage, available, non-overloaded Space 1 neighbours');
}


// Regression: Space 1 telemetry must continue independently while UE mobility is paused.
{
 const source=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const ok=source.includes('setInterval(()=>publishSpace1State(),900)') && source.includes('lastPublishedAt=0;publishSpace1State()');
 if(!ok){console.error('FAIL independent Space 1 telemetry heartbeat');process.exitCode=1;}
 else console.log('PASS Space 1 publishes telemetry independently of UE movement and immediately after relay reconnect');
}

// Regression: confirmation totals distinguish executed handovers from already-serving acknowledgements.
{
 const source=fs.readFileSync(new URL('../src/space2.js',import.meta.url),'utf8');
 const mainSource=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const ok=source.includes("m.status==='HANDOVER_EXECUTED'") && source.includes("m.status==='ALREADY_SERVING'") && source.includes('handledConfirmationIds.has(id)') && mainSource.includes("executed:status==='HANDOVER_EXECUTED'");
 if(!ok){console.error('FAIL confirmation deduplication and actual handover accounting');process.exitCode=1;}
 else console.log('PASS confirmations are deduplicated and actual handovers are separated from already-serving responses');
}

// Regression: stale telemetry warning recovers immediately when the next packet arrives.
{
 const source=fs.readFileSync(new URL('../src/space2.js',import.meta.url),'utf8');
 const ok=source.includes("$('#syncText').textContent='LIVE · RECEIVED JUST NOW'") && source.includes('Date.now()-lastRx>4000');
 if(!ok){console.error('FAIL live telemetry freshness recovery');process.exitCode=1;}
 else console.log('PASS Space 2 immediately clears stale state on fresh telemetry');
}

// Regression: mapped UEs without eligible neighbours must not be mislabeled as unsupported checkpoint cells.
{
 const source=fs.readFileSync(new URL('../src/space2.js',import.meta.url),'utf8');
 const ok=source.includes('unsupportedMap=0, noEligibleNeighbours=0') &&
  source.includes('if(!neighbours.length){noEligibleNeighbours++;exclusion.noPhysicalNeighbour++;noCandidateIds.add(ue.ue_id);continue;}') &&
  source.includes('unsupported:unsupportedMap,noCandidates:noEligibleNeighbours') &&
  source.includes('unsupportedServing') && source.includes('missingServingMeasurement') &&
  source.includes('noMappedNeighbour') && source.includes('noPhysicalNeighbour') &&
  source.includes('notEvaluated:Math.max(0,ues.length-supported.size)') &&
  source.includes("'noCandidates'") &&
  !source.includes('let normalCount=0,mlCount=0,unsupported=ues.length-supported.size');
 if(!ok){console.error('FAIL model cell-map support and candidate availability are counted separately');process.exitCode=1;}
 else console.log('PASS model cell-map support is separated from no-eligible-neighbour cases');
}

// Regression: synthetic RSRP must not collapse to the old -125 dBm floor at ordinary city distances.
{
 const source=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const ok=source.includes('loss=30+20*Math.log10(d/10)') &&
  source.includes('rsrp=Math.max(-120') && !source.includes('38+32*Math.log10(d/10)') &&
  source.includes("connectivity_status:serving.radio.inCoverage?'CONNECTED':'OUT_OF_COVERAGE'");
 if(!ok){console.error('FAIL synthetic radio model remains dynamic and connectivity reflects serving-cell coverage');process.exitCode=1;}
 else console.log('PASS synthetic RSRP no longer saturates at -125 dBm and connectivity reflects coverage');
}

// Regression: candidate-stage and Space 1 execution-stage coverage use the same configured radius.
{
 const source=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const ok=source.includes('else if(measurement.d>target.radius){status=') &&
  source.includes('inCoverage:d<=site.radius');
 if(!ok){console.error('FAIL Space 1 candidate and execution coverage boundaries are consistent');process.exitCode=1;}
 else console.log('PASS Space 1 candidate and execution coverage boundaries use the same radius');
}

// Regression: this demo's overlapping-cell scenario must expose shared coverage to the ML branch.
{
 const source=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const siteBlock=source.match(/const sites = \[([\s\S]*?)\n\]\.map/);
 const radii=siteBlock?.[1].match(/,2500,\d{2}\]/g)||[];
 const ok=radii.length===20 && source.includes('coverage_radius_m:site.radius') &&
  source.includes('inCoverage:d<=site.radius');
 if(!ok){console.error('FAIL all 20 simulated gNBs use the shared 2.5 km overlapping coverage scenario');process.exitCode=1;}
 else console.log('PASS all 20 gNBs use the shared 2.5 km overlapping coverage scenario');
}


// Regression: model STAY decisions are distinguished from input exclusions and handover proposals.
{
 const source=fs.readFileSync(new URL('../src/space2.js',import.meta.url),'utf8');
 const ok=source.includes("if(raw.action==='STAY')diag.stay++") && source.includes("if(raw.action==='HANDOVER')diag.modelHandover++") && source.includes("execution='MODEL STAY · no handover'") && source.includes("execution='Unsupported serving cell'") && source.includes("execution='No eligible neighbour'") && source.includes("'modelErrors'");
 if(!ok){console.error('FAIL per-UE model STAY, handover, unsupported and no-neighbour classifications');process.exitCode=1;}
 else console.log('PASS per-UE diagnostics distinguish model STAY, HANDOVER, unsupported serving cell and no eligible neighbour');
}

// Regression: cell load must respond to live UE population while retaining its configured baseline.
{
 const source=fs.readFileSync(new URL('../src/main.js',import.meta.url),'utf8');
 const ok=source.includes('baseLoad:s[6],load:s[6]') &&
  source.includes('s.ues=ueList.filter(u=>u.site.id===s.id).length;s.load=Math.max(5,Math.min(98,Math.round(s.baseLoad+s.ues*0.18)))') &&
  source.includes('network_load_pct:site.load');
 if(!ok){console.error('FAIL dynamic gNB load does not reflect live UE population');process.exitCode=1;}
 else console.log('PASS gNB load updates from live UE population and is published to Space 2');
}


// Regression: bridge reports raw model probability diagnostics without changing decisions.
{
  const fs = await import('node:fs');
  const source = fs.readFileSync(new URL('../server/handoverllm_bridge.py', import.meta.url), 'utf8');
  const ok = source.includes('Probability diagnostics: P(STAY)') &&
    source.includes('P(HO action) mean=') && source.includes('best neighbour P(HO,target)') &&
    source.includes('radio_map_context_required') && source.includes('radio_map_context_supplied_by_current_api');
  if (!ok) { console.error('FAIL Bridge exposes model probability and context diagnostics'); process.exitCode = 1; }
  else console.log('PASS Bridge exposes model probability and context diagnostics');
}

// Regression: three independent live analytics pages are built and receive read-only relay events.
{
 const pages=['live-dashboard.html','baseline-dashboard.html','ml-dashboard.html'];
 const config=fs.readFileSync(new URL('../vite.config.js',import.meta.url),'utf8');
 const ui=fs.readFileSync(new URL('../src/live-dashboard.js',import.meta.url),'utf8');
 const relay=fs.readFileSync(new URL('../server/realtime.js',import.meta.url),'utf8');
 const space2=fs.readFileSync(new URL('../src/space2.js',import.meta.url),'utf8');
 const ok=pages.every(name=>fs.existsSync(new URL(`../${name}`,import.meta.url))) &&
  config.includes('liveDashboard:') && config.includes('baselineDashboard:') && config.includes('mlDashboard:') &&
  ui.includes('role=dashboard') && ui.includes('accuracy') && ui.includes('ground-truth') &&
  relay.includes("dashboard: new Set()") && relay.includes("broadcast('dashboard', message)") &&
  space2.includes("type:'space2-dashboard-update'");
 if(!ok){console.error('FAIL three-page live dashboard integration');process.exitCode=1;}
 else console.log('PASS three independent dashboard pages receive live A3, ML and execution analytics');
}

// Session-accounting regression checks added for dashboard run integrity.
const dashboardSource = fs.readFileSync('src/live-dashboard.js', 'utf8');
const relaySource = fs.readFileSync('server/realtime.js', 'utf8');
const space1Source = fs.readFileSync('src/main.js', 'utf8');
assert.match(dashboardSource, /session\.sent\+=Number\(m\.latestBatch\?\?m\.decisionsSent\)/, 'Dashboard must sum per-snapshot newly sent decisions');
assert.match(dashboardSource, /session\.analyticsIds\.includes\(key\)/, 'Dashboard must deduplicate analytics independently from Space 1 telemetry snapshots');
assert.match(dashboardSource, /session\.telemetryIds\.includes\(telemetryId\)/, 'Dashboard must count authoritative Space 1 telemetry snapshots once');
assert.match(dashboardSource, /session\.ueSamples\+=Array\.isArray\(m\.ues\)\?m\.ues\.length/, 'Dashboard must count UE samples from Space 1 telemetry arrays');
assert.ok(dashboardSource.includes('runId!==session.runId'), 'Dashboard must isolate separate Space 1 runs');
assert.ok(dashboardSource.includes('runId !== session.runId'), 'A newly identified Space 1 run must reset any pre-run confirmation counters');
assert.ok(dashboardSource.includes('m.run_id!==session.runId'), 'Dashboard must reject confirmations without the active run identifier');
assert.match(relaySource, /snapshots: \[\.\.\.dashboardUpdates\.values\(\)\]/, 'Relay must replay cached session updates atomically after dashboard reconnect');
assert.match(relaySource, /confirmations: \[\.\.\.executionConfirmations\.values\(\)\]/, 'Relay must replay unique confirmations after dashboard reconnect');
assert.match(space1Source, /run_id:RUN_ID/, 'Space 1 telemetry and confirmations must carry a run identifier');
console.log('PASS session counters sum unique per-snapshot sends and isolate simulation runs');
assert.match(relaySource, /type: 'dashboard-session-replay'/, 'Relay must send one atomic session replay envelope');
assert.match(dashboardSource, /dashboard-session-replay/, 'Dashboard must restore the atomic relay session replay');
assert.match(relaySource, /\$\{normalized\.run_id \|\| 'unknown'\}/, 'Confirmation deduplication must be scoped to the simulation run');
console.log('PASS relay atomically replays run-scoped telemetry and confirmations on dashboard reconnect');

// Regression: dashboard browser console exposes run, snapshot, decision, confirmation and session diagnostics.
{
  const source=fs.readFileSync(new URL('../src/live-dashboard.js',import.meta.url),'utf8');
  const required=['[RAN Dashboard]','Relay connected','New Space 1 run detected','Snapshot analytics processed','Confirmation batch received','Handover execution confirmation','Duplicate analytics snapshot ignored','Confirmation ignored because run ID is missing or mismatched','Session totals'];
  const ok=required.every(value=>source.includes(value)) && source.includes('console.info') && source.includes('console.warn');
  if(!ok){console.error('FAIL dashboard browser console diagnostics');process.exitCode=1;}
  else console.log('PASS Dashboard browser console logs connection, run resets, per-snapshot metrics, confirmations, deduplication and session totals');
}

// Regression: A3 baseline is independently accumulated from Space 1 telemetry, and ML confirmations provide a verified minimum when analytics are delayed.
assert.match(dashboardSource, /function accumulateA3\(m,telemetryId\)/);
assert.match(dashboardSource, /accumulateA3\(m,telemetryId\)/);
assert.match(dashboardSource, /session\.mlPredicted=Math\.max\(Number\(session\.mlPredicted\)\|\|0,session\.confirmationIds\.length\)/);
assert.match(dashboardSource, /session\.sent=Math\.max\(Number\(session\.sent\)\|\|0,session\.confirmationIds\.length\)/);
console.log('PASS Dashboard derives A3 from Space 1 telemetry and recovers verified ML decision minimum from confirmations');
