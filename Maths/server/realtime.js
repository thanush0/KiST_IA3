import { WebSocketServer, WebSocket } from 'ws';

const port = Number(process.env.REALTIME_PORT || 8787);
const wss = new WebSocketServer({ port, host: '0.0.0.0' });
const peers = { space1: new Set(), space2: new Set(), dashboard: new Set() };
// Keep the current simulation run's telemetry summaries and unique execution
// confirmations in relay memory so dashboard refresh/reconnect does not lose totals.
let activeRunId = null;
let latestSpace1State = null;
const dashboardUpdates = new Map();
const executionConfirmations = new Map();
const stamp = () => new Date().toLocaleTimeString();
const log = (message) => console.log(`[${stamp()}] [relay] ${message}`);

function send(socket, payload) {
  if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(payload));
}
function broadcast(role, payload) {
  for (const peer of peers[role]) send(peer, payload);
}
wss.on('connection', (socket, request) => {
  const url = new URL(request.url, `http://${request.headers.host || 'localhost'}`);
  const role = url.searchParams.get('role');
  if (!['space1', 'space2', 'dashboard'].includes(role)) {
    send(socket, { type: 'relay-error', error: 'Connect with ?role=space1 or ?role=space2' });
    socket.close(1008, 'Unknown role');
    return;
  }
  peers[role].add(socket);
  log(`${role.toUpperCase()} connected from ${request.socket.remoteAddress || 'unknown'} (Space 1: ${peers.space1.size}, Space 2: ${peers.space2.size})`);
  send(socket, { type: 'relay-status', status: 'connected', role, timestamp: new Date().toISOString() });
  if (role === 'dashboard') {
    // Replay one atomic run-scoped snapshot so metrics and confirmations cannot
    // be restored as unrelated partial sessions after a dashboard reconnect.
    send(socket, { type: 'dashboard-session-replay', run_id: activeRunId,
      space1_state: latestSpace1State, snapshots: [...dashboardUpdates.values()],
      confirmations: [...executionConfirmations.values()], replayed_at: new Date().toISOString() });
  }
  broadcast(role === 'space1' ? 'space2' : 'space1', {
    type: 'peer-status', peer: role, status: 'connected', timestamp: new Date().toISOString()
  });
  socket.on('message', raw => {
    let message;
    try { message = JSON.parse(raw.toString()); }
    catch { send(socket, { type: 'relay-error', error: 'Invalid JSON message' }); return; }
    if (role === 'space1') {
      if (message.type === 'space1-state') {
        if (message.run_id && message.run_id !== activeRunId) {
          activeRunId = message.run_id;
          latestSpace1State = null;
          dashboardUpdates.clear();
          executionConfirmations.clear();
        }
        latestSpace1State = message;
        broadcast('space2', message);
        broadcast('dashboard', message);
        if ((Number(message.sequence) || 0) % 10 === 0) log(`Telemetry forwarded Space 1 → Space 2: ${(message.ues || []).length} UEs, ${(message.gnbs || []).length} gNBs (seq ${message.sequence ?? 'n/a'})`);
      } else if (message.type === 'handover-confirmation' || message.type === 'handover-confirmations') {
        const confirmations = message.confirmations || [message];
        for (const item of confirmations) {
          const normalized = { ...item, run_id: item.run_id || message.run_id || activeRunId };
          const id = `${normalized.run_id || 'unknown'}|${normalized.decision_id || `${normalized.ue_id}|${normalized.target_gnb}|${normalized.timestamp || ''}`}`;
          executionConfirmations.set(id, normalized);
        }
        while (executionConfirmations.size > 20000) executionConfirmations.delete(executionConfirmations.keys().next().value);
        const normalizedMessage = message.type === 'handover-confirmations'
          ? { ...message, run_id: message.run_id || confirmations[0]?.run_id || activeRunId,
              confirmations: confirmations.map(item => ({ ...item, run_id: item.run_id || message.run_id || activeRunId })) }
          : { ...message, run_id: message.run_id || activeRunId };
        broadcast('space2', normalizedMessage);
        broadcast('dashboard', normalizedMessage);
        const items = normalizedMessage.confirmations || [normalizedMessage];
        log(`Execution confirmations Space 1 → Space 2: ${items.filter(x => x.success).length} successful, ${items.filter(x => !x.success).length} rejected`);
      }
    } else if (role === 'space2') {
      if (message.type === 'space2-dashboard-update') {
        // Space 1 is the authority for the active run ID. Space 2 snapshots can
        // arrive without it during reconnect/race windows; stamp them here so
        // the dashboard never discards valid A3/ML results as an unknown run.
        const normalized = {
          ...message,
          run_id: message.run_id || activeRunId || latestSpace1State?.run_id || null,
          snapshot: message.snapshot ?? latestSpace1State?.sequence ?? null,
        };
        const key = `${normalized.run_id || 'run'}|${normalized.snapshot ?? normalized.timestamp ?? Date.now()}`;
        dashboardUpdates.set(key, normalized);
        while (dashboardUpdates.size > 20000) dashboardUpdates.delete(dashboardUpdates.keys().next().value);
        broadcast('dashboard', normalized);
        if (dashboardUpdates.size === 1 || dashboardUpdates.size % 10 === 0) {
          log(`Dashboard analytics forwarded: run ${normalized.run_id || 'unknown'}, snapshot ${normalized.snapshot ?? 'n/a'}, ${normalized.ues || 0} UEs, ${normalized.modelEvaluated || 0} model evaluations, ${normalized.normalCandidates || 0} A3 candidates, ${normalized.diag?.modelHandover ?? normalized.mlTargets ?? 0} ML HANDOVER`);
        }
      }
      else if (message.type === 'space2-runtime-log') {
        // Runtime events originate in the browser; mirror them into the same terminal
        // that launched the relay, with a bounded single-line message.
        const detail = String(message.message || '').replace(/[\r\n\t]+/g, ' ').slice(0, 700);
        log(`[SPACE 2] ${detail}`);
      }
      else if (['handover-decision', 'space2-decision', 'handover-decisions'].includes(message.type)) {
        broadcast('space1', message);
        const items = message.decisions || [message];
        log(`ML decisions forwarded Space 2 → Space 1: ${items.length} decision(s), batch ${message.batch_id || 'single'}`);
      }
      else if (message.type === 'space2-heartbeat') broadcast('space1', message);
    }
  });
  socket.on('close', () => {
    peers[role].delete(socket);
    log(`${role.toUpperCase()} disconnected (Space 1: ${peers.space1.size}, Space 2: ${peers.space2.size})`);
    broadcast(role === 'space1' ? 'space2' : 'space1', {
      type: 'peer-status', peer: role, status: 'disconnected', timestamp: new Date().toISOString()
    });
  });
  socket.on('error', err => console.error(`[relay:${role}]`, err.message));
});
wss.on('listening', () => log(`Listening on ws://localhost:${port} — waiting for Space 1 and Space 2`));
