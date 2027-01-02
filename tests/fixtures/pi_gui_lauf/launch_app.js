// Startet pi-gui isoliert. Aufruf: node launch_app.js [initial-workspaces, mit ; getrennt]
// Umgebung: PI_LAUF_BASE (Pflicht), PI_LAUF_CDP_PORT (Vorgabe 19222, gilt nur fuer den Start; die Steuerung liest <BASE>/logs/port), PI_GUI_EXE (Vorgabe: %LOCALAPPDATA%\Programs\@pi-guidesktop\pi-gui.exe).
// Setzt PI_APP_USER_DATA_DIR=<BASE>/userdata, PI_CODING_AGENT_DIR=<BASE>/agentdir; schreibt <BASE>/logs/app.pid.
// Beenden nur mit: taskkill /PID <app.pid> /T /F   (nie andere pi-gui-Prozesse).
const { spawn } = require('child_process'), fs = require('fs'), path = require('path');
const BASE = process.env.PI_LAUF_BASE;
if (!BASE) { console.error('PI_LAUF_BASE fehlt'); process.exit(2); }
const exe = process.env.PI_GUI_EXE || path.join(process.env.LOCALAPPDATA || '', 'Programs', '@pi-guidesktop', 'pi-gui.exe');
if (!fs.existsSync(exe)) { console.error('pi-gui.exe nicht gefunden: ' + exe); process.exit(2); }
const port = process.env.PI_LAUF_CDP_PORT || '19222';
const ud = path.join(BASE, 'userdata');
fs.mkdirSync(ud, { recursive: true });
fs.mkdirSync(path.join(BASE, 'logs'), { recursive: true });
const env = Object.assign({}, process.env, {
  PI_APP_USER_DATA_DIR: ud,
  PI_CODING_AGENT_DIR: path.join(BASE, 'agentdir'),
  PI_LAUF_BASE: BASE,
});
for (const k of ['ELECTRON_RUN_AS_NODE', 'ELECTRON_RENDERER_URL', 'NODE_OPTIONS']) delete env[k];
if (process.argv[2]) env.PI_APP_INITIAL_WORKSPACES = process.argv[2];
// Port-Pruefung: ist der Debug-Port belegt, antwortet dort schon jemand (z. B. eine fremde Instanz); dann nicht starten,
// damit act.js/cdp.js nie eine fremde App steuern.
const net = require('net');
const portFile = path.join(BASE, 'logs', 'port');
fs.rmSync(portFile, { force: true }); // alte Port-Datei weg: ohne erfolgreichen Start gibt es keine Steuerung
const probe = net.connect({ host: '127.0.0.1', port: Number(port) });
probe.once('connect', () => { probe.destroy(); console.error('Debug-Port ' + port + ' ist belegt - App nicht gestartet (anderen Port per PI_LAUF_CDP_PORT waehlen).'); process.exit(3); });
probe.once('error', () => {
  probe.destroy();
  const out = fs.openSync(path.join(BASE, 'logs', 'app_stdout.txt'), 'a');
  const c = spawn(exe, ['--remote-debugging-port=' + port], { env, detached: true, stdio: ['ignore', out, out] });
  fs.writeFileSync(path.join(BASE, 'logs', 'app.pid'), String(c.pid));
  fs.writeFileSync(portFile, String(port)); // cdp.js/act.js lesen den Port nur hieraus
  console.log('PID', c.pid);
  c.unref();
});
