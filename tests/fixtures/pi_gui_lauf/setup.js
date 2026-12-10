// Baut die Test-Ordner im Basis-Ordner. Aufruf: node setup.js [repo-wurzel]
// Umgebung: PI_LAUF_BASE (Pflicht; kurz halten, siehe README), PI_LAUF_MOCK_PORT (Vorgabe 18081).
// Ergebnis: ordnerA_set-a, ordnerB_set-b (Kopien von .pi, AGENTS.md, Wurzel-*.py, scripts, je eigenes git-Repo),
//           ordnerC_plain (leer), agentdir (models.json, settings.json), userdata (leer). Fasst die Repo-Wurzel nur lesend an.
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
const BASE = process.env.PI_LAUF_BASE;
if (!BASE) { console.error('PI_LAUF_BASE fehlt'); process.exit(2); }
if (path.resolve(BASE).length > 40) console.error('WARNUNG: Basis-Ordner ist lang (' + path.resolve(BASE).length + ' Zeichen); ab ca. 260 Zeichen im Anhaenge-Cache bricht jeder Lauf, siehe README.');
const repo = path.resolve(process.argv[2] || path.join(__dirname, '..', '..', '..'));
const port = process.env.PI_LAUF_MOCK_PORT || '18081';
const skip = s => !/[\\/](tests|__pycache__|node_modules)([\\/]|$)/.test(s);
const jwrite = (f, o) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, JSON.stringify(o, null, 1)); };
for (const name of ['ordnerA_set-a', 'ordnerB_set-b']) {
  const d = path.join(BASE, name);
  fs.mkdirSync(d, { recursive: true });
  fs.cpSync(path.join(repo, '.pi'), path.join(d, '.pi'), { recursive: true });
  fs.copyFileSync(path.join(repo, 'AGENTS.md'), path.join(d, 'AGENTS.md'));
  for (const f of fs.readdirSync(repo)) if (f.endsWith('.py')) fs.copyFileSync(path.join(repo, f), path.join(d, f));
  fs.cpSync(path.join(repo, 'scripts'), path.join(d, 'scripts'), { recursive: true, filter: skip });
  fs.mkdirSync(path.join(d, 'agents'), { recursive: true }); fs.writeFileSync(path.join(d, 'agents', '.keep'), '');
  for (const e of ['probe_ext.js', 'reg_ext.js']) fs.copyFileSync(path.join(__dirname, e), path.join(d, '.pi', 'extensions', e));
  const git = (...a) => execFileSync('git', ['-c', 'user.email=t@t', '-c', 'user.name=t', ...a], { cwd: d, stdio: 'pipe' });
  git('init', '-q'); git('add', '-A'); git('commit', '-qm', 'init');
}
fs.mkdirSync(path.join(BASE, 'ordnerC_plain'), { recursive: true });
jwrite(path.join(BASE, 'agentdir', 'models.json'), { providers: { mock: { baseUrl: `http://127.0.0.1:${port}/v1`, api: 'openai-completions', apiKey: 'unused', piGuiCustomEndpoint: true, models: [{ id: 'mock-a', contextWindow: 100000 }, { id: 'mock-b', contextWindow: 50000 }] } } });
jwrite(path.join(BASE, 'agentdir', 'settings.json'), { defaultProvider: 'mock', defaultModel: 'mock-a', defaultThinkingLevel: 'off' });
fs.writeFileSync(path.join(BASE, 'mini_target.txt'), 'none'); // reg_ext.js: Ziel-Sitzung fuer M1/M9, vor dem Lauf mit der Mini-ID ueberschreiben
fs.mkdirSync(path.join(BASE, 'userdata'), { recursive: true });
fs.mkdirSync(path.join(BASE, 'logs'), { recursive: true });
console.log('Test-Ordner angelegt in ' + path.resolve(BASE));
