// CDP-Steuerung des Renderers. Umgebung: PI_LAUF_BASE (Pflicht). Der Port kommt nur aus <BASE>/logs/port (schreibt launch_app.js
// nach erfolgreichem Start); ohne die Datei Abbruch, damit nie eine fremde Instanz gesteuert wird.
// node cdp.js targets | eval "<js>" | evalfile <datei> | shot <png-datei>
const fs = require('fs');
const BASE = process.env.PI_LAUF_BASE;
if (!BASE) { console.error('PI_LAUF_BASE fehlt'); process.exit(2); }
const portFile = require('path').join(BASE, 'logs', 'port');
if (!fs.existsSync(portFile)) { console.error('Keine Port-Datei ' + portFile + ' - App nicht von launch_app.js gestartet oder gescheitert; keine Steuerung.'); process.exit(4); }
const PORT = fs.readFileSync(portFile, 'utf8').trim();
async function targets() { return (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json(); }
async function session() {
  const t = (await targets()).find(x => x.type === 'page');
  if (!t) throw new Error('kein page-target');
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0; const pend = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  return { send, close: () => ws.close() };
}
async function run(s, expression) {
  const r = await s.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.result.exceptionDetails) { process.exitCode = 1; return 'EXC ' + JSON.stringify(r.result.exceptionDetails.exception || r.result.exceptionDetails).slice(0, 2000); }
  return JSON.stringify(r.result.result.value === undefined ? r.result.result : r.result.result.value);
}
(async () => {
  const [, , cmd, arg] = process.argv;
  if (cmd === 'targets') { console.log(JSON.stringify((await targets()).map(t => ({ type: t.type, title: t.title, url: t.url })), null, 1)); return; }
  const s = await session();
  if (cmd === 'eval') console.log(await run(s, arg));
  else if (cmd === 'evalfile') console.log(await run(s, fs.readFileSync(arg, 'utf8')));
  else if (cmd === 'shot') {
    // ohne bringToFront haengt captureScreenshot bei verdecktem Fenster; Zeitgrenze, damit kein Haenger entsteht
    await s.send('Page.bringToFront');
    const r = await Promise.race([s.send('Page.captureScreenshot', { format: 'png' }), new Promise(x => setTimeout(() => x({ timeout: true }), 15000))]);
    if (r.timeout) { console.log('SHOT-TIMEOUT'); process.exit(2); }
    fs.writeFileSync(arg, Buffer.from(r.result.data, 'base64')); console.log('saved', arg);
  }
  s.close();
})().catch(e => { console.log('ERR', e.message); process.exit(1); });
