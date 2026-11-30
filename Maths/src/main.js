const RUN_ID=`RAN-${Date.now()}-${Math.random().toString(36).slice(2,9)}`;
const $ = (s) => document.querySelector(s);
const COLORS = ['#49d6a6','#ffb84d','#ff6f91','#66a7ff','#b68cff','#f28b52','#35c5d9','#d4d95c','#e58acb','#a6d982'];
// Synthetic overlapping urban-macro coverage scenario. The same configured radius
// drives the map circles, Space 1 radio eligibility, and Space 2 candidate checks.
const sites = [
['GNB-01','Gandhipuram Central','Gandhipuram',11.0183,76.9674,2500,62],
['GNB-02','Town Hall','Town Hall',10.9968,76.9618,2500,48],
['GNB-03','Ukkadam Junction','Ukkadam',10.9916,76.9592,2500,74],
['GNB-04','RS Puram North','RS Puram',11.0108,76.9517,2500,39],
['GNB-05','Saibaba Colony','Saibaba Colony',11.0251,76.9458,2500,55],
['GNB-06','Peelamedu West','Peelamedu',11.0264,77.0062,2500,68],
['GNB-07','Airport Approach','Airport area',11.0302,77.0432,2500,42],
['GNB-08','Singanallur Lake','Singanallur',10.9987,77.0328,2500,81],
['GNB-09','Railway Station','Coimbatore Junction',10.9975,76.9669,2500,59],
['GNB-10','Avinashi Road','Avinashi Road',11.0127,77.0014,2500,71],
['GNB-11','Vadavalli Link','Vadavalli',11.0258,76.9108,2500,33],
['GNB-12','Koundampalayam','Koundampalayam',11.0481,76.9514,2500,46],
['GNB-13','Kuniyamuthur','Kuniyamuthur',10.9548,76.9508,2500,51],
['GNB-14','Thudiyalur','Thudiyalur',11.0808,76.9388,2500,44],
['GNB-15','Saravanampatti','Saravanampatti',11.0792,77.0015,2500,66],
['GNB-16','Kalapatti','Kalapatti',11.0684,77.0350,2500,42],
['GNB-17','Ganapathy','Ganapathy',11.0390,76.9990,2500,72],
['GNB-18','Podanur','Podanur',10.9648,76.9855,2500,47],
['GNB-19','Kovaipudur','Kovaipudur',10.9418,76.9355,2500,36],
['GNB-20','Neelambur','Neelambur',11.0568,77.0790,2500,58]
].map((s,i)=>({id:s[0],name:s[1],area:s[2],lat:s[3],lng:s[4],radius:s[5],baseLoad:s[6],load:s[6],band:'3.5 GHz',bandwidth:i%4===0?'80 MHz':'100 MHz',color:COLORS[i%COLORS.length],ues:0}));

const cityRing = [[76.902,10.935],[76.925,10.923],[76.952,10.928],[76.974,10.918],[77.003,10.932],[77.026,10.944],[77.058,10.949],[77.083,10.971],[77.098,10.997],[77.105,11.024],[77.094,11.048],[77.102,11.072],[77.080,11.096],[77.052,11.105],[77.025,11.097],[76.997,11.112],[76.969,11.103],[76.945,11.112],[76.921,11.094],[76.905,11.068],[76.889,11.046],[76.895,11.019],[76.884,10.991],[76.891,10.965],[76.902,10.935]];
const origins = [
['Town Hall',10.9968,76.9618],['Saibaba Colony',11.0251,76.9458],['Peelamedu',11.0264,77.0062],['Vadavalli',11.0258,76.9108],['Ramanathapuram',10.998,77.015],['Singanallur',10.9987,77.0328],['Kuniyamuthur',10.9548,76.9508],['Ganapathy',11.039,76.999],['Saravanampatti',11.0792,77.0015],['RS Puram',11.0108,76.9517],['Podanur',10.9648,76.9855],['Kovaipudur',10.9418,76.9355]
].map(x=>({name:x[0],lat:x[1],lng:x[2]}));
const destinations = [
['Gandhipuram Bus Stand',11.0186,76.9672],['Coimbatore Junction',10.9975,76.9669],['Brookefields Mall',11.0068,76.995],['Ukkadam Bus Stand',10.9915,76.959],['PSG Tech',11.0247,77.012],['Singanallur Bus Stand',11.0003,77.032],['Coimbatore Airport',11.0302,77.0432],['RS Puram',11.0108,76.9517],['VOC Park',11.012,76.966],['Fun Mall',11.025,76.978],['Neelambur',11.0568,77.079],['Perur',10.976,76.91]
].map(x=>({name:x[0],lat:x[1],lng:x[2]}));

$('#app').innerHTML = `
<div class="shell">
<header class="topbar"><div class="brand"><div class="brand-mark">5G</div><div><div class="eyebrow">RAN DIGITAL TWIN · LOCAL SIMULATOR</div><h1>Coimbatore Network Explorer</h1></div></div><div class="top-actions"><span class="sim-tag"><i></i> SIMULATED NETWORK</span><span class="relay-tag" id="space2RelayStatus"><i></i> SPACE 2 OFFLINE</span><a class="ghost-btn space2-nav" href="/space2.html">Open Space 2 ↗</a><a class="ghost-btn" href="/live-dashboard.html">Live Analytics ↗</a><button class="ghost-btn" id="resetView">Reset view</button></div></header>
<div class="workspace">
<section class="map-panel">
<div class="map-toolbar"><div><div class="eyebrow">GEOGRAPHIC VIEW · TAMIL NADU</div><h2>Coimbatore 5G RAN Digital Twin</h2></div>
<div class="map-actions"><div class="map-mode-switch"><button class="mode-btn active" id="view2d">2D</button><button class="mode-btn" id="view3d">3D</button></div>
<label class="toggle"><input id="buildingsToggle" type="checkbox" checked> Buildings</label><label class="toggle"><input id="coverageToggle" type="checkbox" checked> Coverage</label><label class="toggle"><input id="labelsToggle" type="checkbox" checked> Labels</label></div></div>
<div class="map-wrap"><div id="map"></div><div class="map-note"><span class="live-dot"></span> COIMBATORE CITY CUTOUT · OCEAN IS A VISUAL EFFECT · SIMULATED 5G SITES</div><div class="map-legend"><span><i class="dot blue"></i> gNB tower</span><span><i class="dot green"></i> UE</span><span><i class="dot amber"></i> Handover</span><span><i class="ring"></i> Coverage</span><span><i class="route-key"></i> UE road route</span></div></div>
<div class="map-footer"><div><strong id="siteCount">20</strong><span>Simulated gNB sites</span></div><div><strong id="ueCount">1000</strong><span>Illustrative connected UEs</span></div><div><strong id="avgLoad">55%</strong><span>Average cell load</span></div><div><strong>3.5 GHz</strong><span>Demo carrier band</span></div></div>
</section>
<aside class="side-panel"><div class="side-heading"><div><div class="eyebrow">NETWORK INVENTORY</div><h2>gNB sites</h2></div><span class="count-pill">20 SITES</span></div><input class="search" id="siteSearch" placeholder="Search site or area..."><div class="site-list" id="siteList"></div>
<section class="detail-card"><div class="eyebrow">SELECTED BASE STATION</div><h3 id="detailName">GNB-01 · Gandhipuram Central</h3><p id="detailArea">Gandhipuram · Coimbatore</p><div class="detail-grid"><div>Carrier<b>3.5 GHz</b></div><div>Bandwidth<b id="detailBw">100 MHz</b></div><div>Connected UEs<b id="detailUes">0</b></div><div>Cell load<b id="detailLoad">62%</b></div><div>Coverage radius<b id="detailRadius">1.05 km</b></div><div>Coordinates<b id="detailCoords">11.0183, 76.9674</b></div></div><p class="disclaimer">All sites, loads and UEs are simulated, not operator infrastructure or live telemetry.</p></section></aside></div>
<section class="mobility-panel"><div class="section-head"><div><div class="eyebrow">STAGE 02 · UE MOBILITY ENGINE</div><h2>Citywide UE movement and handover simulation</h2><p>UEs use varied road routes fetched from OpenStreetMap routing where available.</p></div><span class="sim-tag"><i></i> SIMULATION</span></div>
<div class="controls"><label>Mobility profile<select id="mobilityProfile"><option value="pedestrian">Pedestrian · 5 km/h</option><option value="bike">Bike · 25 km/h</option><option value="car" selected>Car · 45 km/h</option><option value="train">Train · 80 km/h</option><option value="stationary">Stationary · 0 km/h</option></select></label>
<label>UE population<select id="ueCountSelect"><option>100</option><option>250</option><option>500</option><option selected>1000</option></select></label><label>Simulation speed<select id="simulationSpeed"><option>0.5</option><option selected>1</option><option>2</option><option>4</option></select></label><button class="primary-btn" id="pauseBtn">Ⅱ Pause</button><button class="ghost-btn" id="resetUEs">↻ Reset UEs</button></div>
<div class="scheduler"><div class="section-head"><div><div class="eyebrow">DAILY JOURNEY SCHEDULER</div><h3>Scheduled travel workspace</h3><p>UEs travel to destinations, pause for activity, then return.</p></div><b id="clock">LOCAL TIME</b></div>
<div class="controls compact"><label>First departure<input type="time" id="startTime"></label><label>Departure gap<select id="gap"><option>1</option><option selected>2</option><option>5</option><option>10</option></select></label><label>Travel mode<select id="travelMode"><option value="driving">Car / road</option><option value="cycling">Bicycle</option><option value="walking">Walking</option></select></label><button class="primary-btn" id="applySchedule">Apply schedule</button></div><div class="trip-note" id="tripNote">Routes are requested from OSRM public routing service; fallback route is marked simulated if routing is unavailable.</div><div class="trip-table-wrap"><table><thead><tr><th>UE</th><th>Journey</th><th>Departure</th><th>Activity</th><th>Status</th></tr></thead><tbody id="tripRows"></tbody></table></div></div>
<div class="stats"><div><strong id="moving">1000</strong><span>Simulated UEs</span></div><div><strong id="handovers">0</strong><span>Handover events</span></div><div><strong id="cells">0</strong><span>Serving cells</span></div><div><strong id="speed">45 km/h</strong><span>Profile speed</span></div></div><div class="event-head"><b>Handover event log</b><button class="text-btn" id="clearLog">Clear log</button></div><div class="event-log" id="eventLog">Simulation initialized.</div>
</section>
<section class="signal-panel"><div class="section-head"><div><div class="eyebrow">STAGE 03 · RADIO ENVIRONMENT</div><h2>5G signal quality monitor</h2><p>Estimated indicators derived from UE-to-serving-gNB distance and cell load.</p></div><span class="sim-tag">SYNTHETIC RADIO MODEL</span></div>
<div class="signal-kpis"><div><span>Mean RSRP</span><strong id="rsrp">—</strong></div><div><span>Mean RSRQ</span><strong id="rsrq">—</strong></div><div><span>Mean SINR</span><strong id="sinr">—</strong></div><div><span>Mean RSSI</span><strong id="rssi">—</strong></div></div>
<div class="signal-table-wrap"><table><thead><tr><th>UE</th><th>Serving gNB</th><th>Distance</th><th>Path loss</th><th>RSRP</th><th>RSRQ</th><th>SINR</th><th>RSSI</th><th>Quality</th></tr></thead><tbody id="radioRows"></tbody></table></div><p class="disclaimer">Synthetic educational estimates only. Not measured RF data, calibrated 3GPP propagation, or live operator telemetry.</p></section>
<footer>5G RAN FEATURE-INDEPENDENCE VALIDATION & HANDOVER PREDICTION · LOCAL BUILD</footer>
</div>`;

const map = new maplibregl.Map({
 container:'map', style:'https://tiles.openfreemap.org/styles/liberty',
 center:[76.978,11.015],zoom:11.35,minZoom:10.2,maxZoom:18,
 maxBounds:[[76.78,10.82],[77.22,11.2]],renderWorldCopies:false,pitch:0,bearing:0
});
map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'bottom-right');
let selected=sites[0], coverageOn=true, labelsOn=true, paused=false, speed=1, handovers=0, seq=0;
const ueList=[], routeCache=new Map(), markerRefs=[], siteMarkers=[];
const speedMap={stationary:0,pedestrian:5,bike:25,car:45,train:80};
const fmt=(n,d=1)=>Number(n).toFixed(d);
function nearest(lat,lng){return sites.reduce((best,s)=>dist(lat,lng,s.lat,s.lng)<dist(lat,lng,best.lat,best.lng)?s:best,sites[0]);}
function dist(a,b,c,d){return Math.hypot((a-c)*111000,(b-d)*111000*Math.cos(a*Math.PI/180));}
function circleFeature(site){const coords=[];for(let i=0;i<=72;i++){const a=i*Math.PI/36;coords.push([site.lng+site.radius*Math.cos(a)/(111320*Math.cos(site.lat*Math.PI/180)),site.lat+site.radius*Math.sin(a)/110540]);}return {type:'Feature',properties:{id:site.id,color:site.color},geometry:{type:'Polygon',coordinates:[coords]}};}
function geoCollection(features){return {type:'FeatureCollection',features};}
function addSiteMarkers(){
 // Render gNBs as geographic GeoJSON layers, not DOM elements positioned over the viewport.
 // MapLibre projects these coordinates on every pan, zoom, bearing and pitch change.
 const features=sites.map(s=>({type:'Feature',properties:{id:s.id,name:s.name,color:s.color},geometry:{type:'Point',coordinates:[s.lng,s.lat]}}));
 map.addSource('gnb-sites',{type:'geojson',data:geoCollection(features)});
 map.addLayer({id:'gnb-site-glow',type:'circle',source:'gnb-sites',paint:{
  'circle-radius':['interpolate',['linear'],['zoom'],10,9,14,13,18,17],
  'circle-color':['get','color'],'circle-opacity':0.28,'circle-blur':0.65
 }});
 map.addLayer({id:'gnb-site-core',type:'circle',source:'gnb-sites',paint:{
  'circle-radius':['interpolate',['linear'],['zoom'],10,5.5,14,7.5,18,9],
  'circle-color':['get','color'],'circle-opacity':1,
  'circle-stroke-color':'#ffffff','circle-stroke-width':2.2
 }});

 // Use MapLibre's geographic DOM Marker API for the visible tower glyphs.
 // Marker.setLngLat() keeps each icon attached to its real map coordinate
 // during pan, zoom, pitch and bearing changes (unlike viewport-fixed HTML).
 sites.forEach(site=>{
  const el=document.createElement('div');
  el.className='gnb-marker';
  el.setAttribute('role','button');
  el.setAttribute('tabindex','0');
  el.setAttribute('aria-label',`${site.id} ${site.name}`);
  el.innerHTML=`
   <div class="gnb-marker-icon" style="--tower-color:${site.color}">
    <svg viewBox="0 0 40 44" aria-hidden="true">
     <path d="M20 7 L8 38 M20 7 L32 38 M13 25 H27 M10 33 H30 M20 7 V38" />
     <path d="M12 13 Q20 4 28 13 M7 9 Q20 -4 33 9" />
     <circle cx="20" cy="7" r="3.2" />
    </svg>
   </div>
   <span class="gnb-marker-label">${site.id}</span>`;
  const choose=ev=>{ev.preventDefault();ev.stopPropagation();selectSite(site);};
  el.addEventListener('click',choose);
  el.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){choose(ev);}});
  const marker=new maplibregl.Marker({element:el,anchor:'bottom'})
   .setLngLat([site.lng,site.lat]).addTo(map);
  siteMarkers.push(marker);
 });
 map.on('click','gnb-site-core',e=>{
  const id=e.features?.[0]?.properties?.id;
  const site=sites.find(s=>s.id===id);if(site)selectSite(site);
 });
 map.on('mouseenter','gnb-site-core',()=>map.getCanvas().style.cursor='pointer');
 map.on('mouseleave','gnb-site-core',()=>map.getCanvas().style.cursor='');
 setTowerLabels(labelsOn);
}
function setTowerLabels(on){
 document.querySelectorAll('.gnb-marker-label').forEach(el=>{el.style.display=on?'block':'none';});
}
function addSources(){
 map.addSource('coverage',{type:'geojson',data:geoCollection(sites.map(circleFeature))});
 map.addLayer({id:'coverage-fill',type:'fill',source:'coverage',paint:{'fill-color':['get','color'],'fill-opacity':0.08}});
 map.addLayer({id:'coverage-line',type:'line',source:'coverage',paint:{'line-color':['get','color'],'line-width':2,'line-opacity':0.82,'line-dasharray':[2,2]}});
 map.addSource('ue-points',{type:'geojson',data:geoCollection([])});
 map.addLayer({id:'ue-points-layer',type:'circle',source:'ue-points',paint:{'circle-radius':['interpolate',['linear'],['zoom'],10,1.6,13,2.8,17,4],'circle-color':['get','color'],'circle-opacity':0.95,'circle-stroke-color':'#fff','circle-stroke-width':0.5}});
 map.addSource('ue-routes',{type:'geojson',data:geoCollection([])});
 map.addLayer({id:'ue-routes-layer',type:'line',source:'ue-routes',paint:{'line-color':['get','color'],'line-width':1.6,'line-opacity':0.55,'line-dasharray':[2,2]}});
 map.addSource('city-outline',{type:'geojson',data:geoCollection([{type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[cityRing]}}])});
 map.addLayer({id:'city-outline-line',type:'line',source:'city-outline',paint:{'line-color':'#f0dba6','line-width':3,'line-opacity':0.95}});
 // Ocean mask leaves the actual geographic basemap and roads visible inside Coimbatore.
 const outer=[[75.7,9.8],[78.3,9.8],[78.3,12.2],[75.7,12.2],[75.7,9.8]];
 map.addSource('ocean-mask',{type:'geojson',data:geoCollection([{type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[outer,[...cityRing].reverse()]}}])});
 map.addLayer({id:'ocean-fill',type:'fill',source:'ocean-mask',paint:{'fill-color':'#075477','fill-opacity':0.98}});
 map.moveLayer('ocean-fill');
 // Put city boundary above mask, keep road labels in the underlying basemap.
 map.moveLayer('city-outline-line');
}
function setupBuildings(){
 const st=map.getStyle(); const src=map.getSource('openmaptiles'); if(!src)return;
 const label=st.layers.find(x=>x.type==='symbol'&&x.layout?.['text-field']);
 if(!map.getLayer('city-buildings-3d'))map.addLayer({id:'city-buildings-3d',source:'openmaptiles','source-layer':'building',type:'fill-extrusion',minzoom:12,paint:{'fill-extrusion-color':'#aabdc4','fill-extrusion-height':['max',4,['number',['get','render_height'],['number',['get','height'],8]]],'fill-extrusion-base':['number',['get','render_min_height'],0],'fill-extrusion-opacity':0.65}},label?.id);
 setBuildings($('#buildingsToggle').checked);
}
function setBuildings(on){if(map.getLayer('city-buildings-3d'))map.setLayoutProperty('city-buildings-3d','visibility',on&&map.getPitch()>15?'visible':'none');}
function selectSite(s){selected=s;$('#detailName').textContent=s.id+' · '+s.name;$('#detailArea').textContent=s.area+' · Coimbatore';$('#detailBw').textContent=s.bandwidth;$('#detailUes').textContent=s.ues;$('#detailLoad').textContent=s.load+'%';$('#detailRadius').textContent=(s.radius/1000).toFixed(2)+' km';$('#detailCoords').textContent=s.lat.toFixed(4)+', '+s.lng.toFixed(4);renderInventory();}
function renderInventory(){const q=$('#siteSearch').value.toLowerCase();$('#siteList').innerHTML=sites.filter(s=>(s.id+s.name+s.area).toLowerCase().includes(q)).map(s=>`<button class="site-row ${s===selected?'chosen':''}" data-id="${s.id}"><i style="background:${s.color}"></i><span><b>${s.id}</b><small>${s.area}</small></span><strong>${s.load}%<small>${s.ues} UEs</small></strong></button>`).join('');document.querySelectorAll('.site-row').forEach(b=>b.onclick=()=>selectSite(sites.find(s=>s.id===b.dataset.id)));}
function setCoverage(on){['coverage-fill','coverage-line'].forEach(id=>{if(map.getLayer(id))map.setLayoutProperty(id,'visibility',on?'visible':'none');});}
function updateUEData(){const pts=ueList.map(u=>({type:'Feature',properties:{color:u.site.color},geometry:{type:'Point',coordinates:[u.lng,u.lat]}}));const lines=ueList.filter(u=>u.route?.length>1).filter((u,i)=>i%8===0).map(u=>({type:'Feature',properties:{color:u.site.color},geometry:{type:'LineString',coordinates:u.route.map(p=>[p[1],p[0]])}}));map.getSource('ue-points')?.setData(geoCollection(pts));map.getSource('ue-routes')?.setData(geoCollection(lines));}
function fallbackRoute(a,b,seed){ // visually plausible fallback only; actual routes are requested first.
 const midLat=(a.lat+b.lat)/2,midLng=(a.lng+b.lng)/2;
 const bend=((seed%7)-3)*0.0018;
 return [[a.lat,a.lng],[a.lat+(midLat-a.lat)*.55,a.lng+bend],[midLat,b.lng-bend],[b.lat,b.lng]];
}
async function fetchRoute(a,b,mode){const profile=mode==='walking'?'foot':mode==='cycling'?'bike':'driving';const key=[profile,a.name,b.name].join('|');if(routeCache.has(key))return routeCache.get(key);if(routeCache.size>=24)throw Error('Route request budget reached; use varied cached corridors');
 const promise=(async()=>{const url=`https://router.project-osrm.org/route/v1/${profile}/${a.lng},${a.lat};${b.lng},${b.lat}?overview=full&geometries=geojson`;const res=await fetch(url);if(!res.ok)throw Error('OSRM unavailable');const j=await res.json();if(!j.routes?.[0]?.geometry?.coordinates?.length)throw Error('No route');return j.routes[0].geometry.coordinates.map(p=>[p[1],p[0]]);})();routeCache.set(key,promise);return promise;}
async function prepareRoute(u){try{u.route=await fetchRoute(u.origin,u.destination,u.mode);u.routeSource='OSM road router';}catch{u.route=fallbackRoute(u.origin,u.destination,u.index);u.routeSource='illustrative fallback';}u.fullRoute=[...u.route,...u.route.slice(0,-1).reverse()];u.phase='Travelling';}
function interpolateRoute(route,t){const n=route.length;if(!n)return [0,0];const x=Math.max(0,Math.min(n-1,t*(n-1)));const i=Math.floor(x),f=x-i,p=route[i],q=route[Math.min(i+1,n-1)];return [p[0]+(q[0]-p[0])*f,p[1]+(q[1]-p[1])*f];}
function createUE(i){const origin=origins[i%origins.length],dest=destinations[(i*7+Math.floor(i/origins.length)*3)%destinations.length];const u={id:'UE-'+String(i+1).padStart(4,'0'),index:i,origin,destination:dest,lat:origin.lat,lng:origin.lng,route:[],fullRoute:[],routeSource:'loading',mode:$('#travelMode').value,departure:Date.now()-Math.random()*125000,phase:'Preparing route',site:nearest(origin.lat,origin.lng),lastHandover:0,directionDeg:0,speedKmh:0,forcedServingGnb:null};ueList.push(u);void prepareRoute(u);}
function initUEs(){ueList.length=0;seq=0;handovers=0;sites.forEach(s=>s.ues=0);const count=Number($('#ueCountSelect').value);for(let i=0;i<count;i++)createUE(i);$('#moving').textContent=count;$('#handovers').textContent='0';renderSchedule();updateSiteCounts();updateUEData();publishSpace1State();}
function updateSiteCounts(){ueList.forEach(u=>u.site=u.forcedServingGnb?(sites.find(s=>s.id===u.forcedServingGnb)||nearest(u.lat,u.lng)):nearest(u.lat,u.lng));sites.forEach(s=>{s.ues=ueList.filter(u=>u.site.id===s.id).length;s.load=Math.max(5,Math.min(98,Math.round(s.baseLoad+s.ues*0.18)));});$('#siteCount').textContent=sites.length;$('#ueCount').textContent=ueList.length.toLocaleString();$('#avgLoad').textContent=Math.round(sites.reduce((a,s)=>a+s.load,0)/sites.length)+'%';$('#cells').textContent=new Set(ueList.map(u=>u.site.id)).size;$('#moving').textContent=ueList.length.toLocaleString();$('#handovers').textContent=handovers.toLocaleString();$('#speed').textContent=speedMap[$('#mobilityProfile').value]+' km/h';if(selected)selectSite(selected);}
function tick(){if(paused)return;const now=Date.now(),profile=$('#mobilityProfile').value,base=speedMap[profile];if(base===0){renderRadio();return;}const cycle=150000;for(const u of ueList){if(!u.fullRoute.length)continue;const phase=((now-u.departure)*speed/1)%cycle;const travel=62000,stop=26000,back=cycle-travel-stop;let t=0;if(phase<travel){u.phase='Travelling';t=phase/travel*.48;}else if(phase<travel+stop){u.phase='At destination';t=.5;}else{u.phase='Returning';t=.5+(phase-travel-stop)/back*.5;}const prevLat=u.lat,prevLng=u.lng;const p=interpolateRoute(u.fullRoute,t);u.lat=p[0];u.lng=p[1];const dLat=u.lat-prevLat,dLng=(u.lng-prevLng)*Math.cos(u.lat*Math.PI/180);if(Math.abs(dLat)+Math.abs(dLng)>1e-8)u.directionDeg=(Math.atan2(dLng,dLat)*180/Math.PI+360)%360;u.speedKmh=u.phase==='At destination'?0:speedMap[profile]*speed;const next=u.forcedServingGnb?(sites.find(s=>s.id===u.forcedServingGnb)||nearest(u.lat,u.lng)):nearest(u.lat,u.lng);if(next.id!==u.site.id){const old=u.site;u.site=next;handovers++;if(handovers<100000){const row=document.createElement('div');row.className='event-row';row.textContent=`${new Date().toLocaleTimeString()} · ${u.id}: ${old.id} → ${next.id}`;$('#eventLog').prepend(row);while($('#eventLog').children.length>18)$('#eventLog').lastChild.remove();}}}updateUEData();updateSiteCounts();renderRadio();renderSchedule();publishSpace1State();}
function renderSchedule(){const shown=ueList.slice(0,35);$('#tripRows').innerHTML=shown.map(u=>`<tr><td>${u.id}</td><td>${u.origin.name} → ${u.destination.name}</td><td>${new Date(u.departure).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</td><td>5 min stop</td><td>${u.phase} <small>· ${u.routeSource}</small></td></tr>`).join('');$('#tripNote').textContent=`Showing ${shown.length} of ${ueList.length} scheduled journeys. Route lines are drawn for a representative sample to keep the map responsive.`;}
function radio(u){const d=Math.max(10,dist(u.lat,u.lng,u.site.lat,u.site.lng));const load=Number(u.site.load)||0,loss=30+20*Math.log10(d/10),rsrp=Math.max(-120,Math.min(-45,-40-loss-.08*load)),rsrq=Math.max(-20,Math.min(-3,-4-load*.06-Math.max(0,d-100)*.0025)),sinr=Math.max(-10,Math.min(30,28-8*Math.log10(d/10)-load*.1)),rssi=Math.max(-120,Math.min(-35,rsrp+15+load*.03));return {d,loss,rsrp,rsrq,sinr,rssi,q:rsrp>-85&&sinr>10?'Good':rsrp>-105&&sinr>0?'Fair':'Weak'};}

// Space 1 ↔ Space 2 local real-time telemetry bridge.
// The original Space 1 map, tower DOM markers, and visual styling remain untouched.
let relaySocket=null,relayRetry=null,space2PeerOnline=false,lastPublishedAt=0;
function setRelayStatus(online){
 space2PeerOnline=online;
 const el=$('#space2RelayStatus');
 if(el){el.classList.toggle('online',online);el.innerHTML=`<i></i> SPACE 2 ${online?'CONNECTED':'OFFLINE'}`;}
}
function connectSpace2Relay(){
 try{
  relaySocket=new WebSocket('ws://localhost:8787?role=space1');
  relaySocket.onopen=()=>{setRelayStatus(true);lastPublishedAt=0;publishSpace1State();};
  relaySocket.onclose=()=>{setRelayStatus(false);clearTimeout(relayRetry);relayRetry=setTimeout(connectSpace2Relay,1800);};
  relaySocket.onerror=()=>setRelayStatus(false);
  relaySocket.onmessage=ev=>{let msg;try{msg=JSON.parse(ev.data)}catch{return;}
   if(msg.type==='peer-status'&&msg.peer==='space2')setRelayStatus(msg.status==='connected');
   if(msg.type==='handover-decision'||msg.type==='space2-decision')executeSpace2Decision(msg);
   if(msg.type==='handover-decisions'&&Array.isArray(msg.decisions)){
    const confirmations=msg.decisions.slice(0,1200).map(decision=>executeSpace2Decision(decision,{deferUi:true,deferSend:true,deferPublish:true}));
    updateSiteCounts();updateUEData();renderRadio();
    if(relaySocket?.readyState===WebSocket.OPEN)relaySocket.send(JSON.stringify({type:'handover-confirmations',confirmations,timestamp:new Date().toISOString()}));
    publishSpace1State();
   }
  };
 }catch{setRelayStatus(false);relayRetry=setTimeout(connectSpace2Relay,1800);}
}
function radioForSite(u,site){
 const d=Math.max(10,dist(u.lat,u.lng,site.lat,site.lng));
 // Illustrative distance-based macro-cell model. The previous 32 dB/decade slope
 // saturated ordinary city distances at -125 dBm; this 20 dB/decade slope keeps
 // RSRP dynamic while remaining explicitly synthetic and uncalibrated.
 const load=Number(site.load)||0;
 const loss=30+20*Math.log10(d/10);
 const rsrp=Math.max(-120,Math.min(-45,-40-loss-.08*load));
 const rsrq=Math.max(-20,Math.min(-3,-4-load*.06-Math.max(0,d-100)*.0025));
 const sinr=Math.max(-10,Math.min(30,28-8*Math.log10(d/10)-load*.1));
 const rssi=Math.max(-120,Math.min(-35,rsrp+15+load*.03));
 return {d,loss,rsrp,rsrq,sinr,rssi,inCoverage:d<=site.radius};
}
function publishSpace1State(){
 if(!relaySocket||relaySocket.readyState!==WebSocket.OPEN||!ueList.length)return;
 const now=Date.now();
 // Keep the relay stream frequent enough for the comparison UI without flooding the browser.
 if(now-lastPublishedAt<850)return;lastPublishedAt=now;
 const gnbs=sites.map(site=>({gnb_id:site.id,name:site.name,area:site.area,position:{latitude:site.lat,longitude:site.lng},cell_id:'CELL-'+site.id.slice(-2),coverage_radius_m:site.radius,network_load_pct:site.load,availability_status:'AVAILABLE',band:site.band,bandwidth:site.bandwidth}));
 const ues=ueList.map(u=>{
  const measured=sites.map(site=>({site,radio:radioForSite(u,site)})).sort((a,b)=>b.radio.rsrp-a.radio.rsrp);
  const serving=measured.find(x=>x.site.id===u.site.id)||measured[0];
  const candidates=measured.map(x=>({gnb_id:x.site.id,rsrp_dbm:Number(x.radio.rsrp.toFixed(2)),rsrq_db:Number(x.radio.rsrq.toFixed(2)),sinr_db:Number(x.radio.sinr.toFixed(2)),rssi_dbm:Number(x.radio.rssi.toFixed(2)),distance_m:Math.round(x.radio.d),network_load_pct:x.site.load,in_coverage:x.radio.inCoverage}));
  return {ue_id:u.id,position:{latitude:u.lat,longitude:u.lng},speed_kmh:Number((u.speedKmh||0).toFixed(2)),direction_deg:Number((u.directionDeg||0).toFixed(1)),serving_gnb:u.site.id,neighbour_gnbs:measured.filter(x=>x.site.id!==u.site.id).slice(0,5).map(x=>x.site.id),signals:{rsrp:Number(serving.radio.rsrp.toFixed(2)),rsrq:Number(serving.radio.rsrq.toFixed(2)),sinr:Number(serving.radio.sinr.toFixed(2)),rssi:Number(serving.radio.rssi.toFixed(2))},connectivity_status:serving.radio.inCoverage?'CONNECTED':'OUT_OF_COVERAGE',mobility_state:u.phase,candidate_measurements:candidates};
 });
 relaySocket.send(JSON.stringify({type:'space1-state',run_id:RUN_ID,timestamp:new Date().toISOString(),sequence:Math.floor(now/850),source:'space1-original-maplibre',gnbs,ues}));
}
function executeSpace2Decision(msg,options={}){
 const ue=ueList.find(x=>x.id===msg.ue_id);
 const target=sites.find(x=>x.id===msg.target_gnb);
 const previous=ue?.site?.id||null;
 let success=false,status='REJECTED_INVALID_TARGET',reason='Unknown UE or target gNB';
 if(ue&&target){
  const measurement=radioForSite(ue,target);
  if(previous===target.id){success=true;status='ALREADY_SERVING';reason='UE is already connected to requested target';}
  else if(measurement.d>target.radius){status='REJECTED_OUT_OF_COVERAGE';reason='Target gNB is outside its configured coverage radius';}
  else if(target.load>=98){status='REJECTED_OVERLOADED';reason='Target gNB load is above the admission threshold';}
  else{
   ue.site=target;ue.forcedServingGnb=target.id;ue.lastHandover=Date.now();ue.phase=ue.phase||'Travelling';
   handovers++;success=true;status='HANDOVER_EXECUTED';reason='Target availability, coverage and load checks passed';
   const row=document.createElement('div');row.className='event-row';row.textContent=`${new Date().toLocaleTimeString()} · SPACE 2 ML: ${ue.id}: ${previous} → ${target.id}`;$('#eventLog').prepend(row);while($('#eventLog').children.length>18)$('#eventLog').lastChild.remove();
   if(!options.deferUi){updateSiteCounts();updateUEData();renderRadio();}
  }
 }
 const confirmation={type:'handover-confirmation',run_id:RUN_ID,decision_id:msg.decision_id||null,ue_id:msg.ue_id,target_gnb:msg.target_gnb,previous_serving_gnb:previous,updated_serving_gnb:ue?.site?.id||previous,success,executed:status==='HANDOVER_EXECUTED',already_serving:status==='ALREADY_SERVING',status,reason,timestamp:new Date().toISOString()};
 if(!options.deferSend&&relaySocket?.readyState===WebSocket.OPEN)relaySocket.send(JSON.stringify(confirmation));
 if(!options.deferPublish)publishSpace1State();
 return confirmation;
}

function renderRadio(){const sample=ueList.filter((u,i)=>i%Math.max(1,Math.ceil(ueList.length/80))===0).slice(0,80).map(u=>({u,...radio(u)}));if(!sample.length)return;for(const [id,key,unit] of [['rsrp','rsrp','dBm'],['rsrq','rsrq','dB'],['sinr','sinr','dB'],['rssi','rssi','dBm']])$('#'+id).textContent=(sample.reduce((a,x)=>a+x[key],0)/sample.length).toFixed(1)+' '+unit;$('#radioRows').innerHTML=sample.slice(0,45).map(x=>`<tr><td>${x.u.id}</td><td>${x.u.site.id}</td><td>${Math.round(x.d)} m</td><td>${x.loss.toFixed(1)} dB</td><td>${x.rsrp.toFixed(1)}</td><td>${x.rsrq.toFixed(1)}</td><td>${x.sinr.toFixed(1)}</td><td>${x.rssi.toFixed(1)}</td><td>${x.q}</td></tr>`).join('');}
function applySchedule(){const [h,m]=$('#startTime').value.split(':').map(Number);const now=new Date();const start=new Date(now.getFullYear(),now.getMonth(),now.getDate(),h,m).getTime();const gap=Number($('#gap').value)*60000;ueList.forEach((u,i)=>{u.departure=start+i*gap;u.mode=$('#travelMode').value;});renderSchedule();}
function renderClock(){$('#clock').textContent='LOCAL TIME · '+new Date().toLocaleTimeString();}
function hideMapLabels(){const style=map.getStyle();for(const l of style.layers||[]){if(l.type==='symbol'&&l.layout?.['text-field']&&l.id!=='gnb-site-labels'){try{map.setLayoutProperty(l.id,'visibility','none')}catch{}}}}
connectSpace2Relay();
map.on('load',()=>{addSources();setupBuildings();addSiteMarkers();hideMapLabels();if(map.getLayer('road-primary'))map.setPaintProperty('road-primary','line-opacity',0.95);renderInventory();selectSite(sites[0]);setCoverage(true);initUEs();setInterval(()=>{renderClock();tick();},900);
 // Telemetry is independent of the mobility engine, so pausing UE movement never stops Space 1 → Space 2 data.
 setInterval(()=>publishSpace1State(),900);});
$('#siteSearch').addEventListener('input',renderInventory);
$('#coverageToggle').addEventListener('change',e=>{coverageOn=e.target.checked;setCoverage(coverageOn);});
$('#labelsToggle').addEventListener('change',e=>{labelsOn=e.target.checked;setTowerLabels(labelsOn);});
$('#buildingsToggle').addEventListener('change',e=>setBuildings(e.target.checked));
$('#view2d').onclick=()=>{map.easeTo({pitch:0,bearing:0,zoom:11.35,duration:700});$('#view2d').classList.add('active');$('#view3d').classList.remove('active');setTimeout(()=>setBuildings($('#buildingsToggle').checked),750);};
$('#view3d').onclick=()=>{map.easeTo({pitch:52,bearing:-18,zoom:12,duration:800});$('#view3d').classList.add('active');$('#view2d').classList.remove('active');setTimeout(()=>setBuildings($('#buildingsToggle').checked),850);};
$('#resetView').onclick=()=>map.flyTo({center:[76.978,11.015],zoom:11.35,pitch:0,bearing:0,duration:900});
$('#pauseBtn').onclick=()=>{paused=!paused;$('#pauseBtn').textContent=paused?'▶ Resume':'Ⅱ Pause';};
$('#resetUEs').onclick=initUEs;$('#ueCountSelect').onchange=initUEs;$('#simulationSpeed').onchange=e=>speed=Number(e.target.value);
$('#mobilityProfile').onchange=()=>$('#speed').textContent=speedMap[$('#mobilityProfile').value]+' km/h';
$('#applySchedule').onclick=applySchedule;$('#clearLog').onclick=()=>$('#eventLog').textContent='Event log cleared.';
$('#startTime').value=new Date().toTimeString().slice(0,5);
window.addEventListener('resize',()=>map.resize());
