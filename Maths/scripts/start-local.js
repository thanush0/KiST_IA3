import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const node = process.execPath;
const stamp = () => new Date().toLocaleTimeString();
const log = (message) => console.log(`[${stamp()}] [launcher] ${message}`);
console.log('\n============================================================');
console.log('  COIMBATORE 5G RAN DIGITAL TWIN — LOCAL RUNTIME');
console.log('  Space 1 + Space 2 + HandoverLLM (CPU)');
console.log('============================================================');
log(`Project directory: ${root}`);
log('Starting Python HandoverLLM bridge, WebSocket relay and Vite...');
const services = [
  ['HandoverLLM', process.env.PYTHON || 'python', ['server/handoverllm_bridge.py']],
  ['WebSocket relay', node, ['server/realtime.js']],
  ['Vite frontend', node, ['node_modules/vite/bin/vite.js', '--host', '0.0.0.0']]
];
const children = services.map(([name, command, args]) => {
  log(`Starting ${name}...`);
  const child = spawn(command, args, { cwd: root, stdio: 'inherit', env: { ...process.env, FORCE_COLOR: '1' } });
  child.once('spawn', () => log(`${name} process started (PID ${child.pid})`));
  return child;
});
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  log(`Stopping all services (exit code ${code})...`);
  for (const child of children) if (!child.killed) child.kill('SIGTERM');
  process.exitCode = code;
}
for (const child of children) {
  child.on('error', error => { console.error(`[${stamp()}] [launcher] Service error:`, error); stop(1); });
  child.on('exit', code => { log(`Child process exited with code ${code}`); if (!stopping && code !== 0) stop(code || 1); });
}
process.on('SIGINT', () => stop(0));
process.on('SIGTERM', () => stop(0));
