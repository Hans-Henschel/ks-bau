// Attrappen-Server (openai-completions, SSE) fuer den Pi-GUI-Messlauf. Keine echten Anbieter.
// Umgebung: PI_LAUF_BASE (Pflicht, Basis-Ordner), PI_LAUF_MOCK_PORT (Vorgabe 18081).
// Skript je Anfrage: rules.js neben dieser Datei (wird je Anfrage neu geladen).
// Protokoll: <BASE>/logs/requests.jsonl (jede Anfrage komplett, inkl. Systemprompt) und logs/server.log.
const http = require('http'), fs = require('fs'), path = require('path');
const BASE = process.env.PI_LAUF_BASE;
if (!BASE) { console.error('PI_LAUF_BASE fehlt'); process.exit(2); }
const PORT = Number(process.env.PI_LAUF_MOCK_PORT || 18081);
const LOGD = path.join(BASE, 'logs');
fs.mkdirSync(LOGD, { recursive: true });
let n = 0;
function log(s) { fs.appendFileSync(path.join(LOGD, 'server.log'), new Date().toISOString() + ' ' + s + '\n'); }
function load() { const p = path.join(__dirname, 'rules.js'); delete require.cache[require.resolve(p)]; return require(p); }
function sse(res, obj) { res.write('data: ' + JSON.stringify(obj) + '\n\n'); }
http.createServer((req, res) => {
  const chunks = [];
  req.on('data', d => chunks.push(d));
  req.on('end', () => {
    if (req.method === 'GET') { res.writeHead(200, { 'content-type': 'application/json' }); return res.end(JSON.stringify({ data: [{ id: 'mock-a' }, { id: 'mock-b' }] })); }
    const raw = Buffer.concat(chunks).toString('utf8');
    let body = {}; try { body = JSON.parse(raw); } catch (_e) { /* leerer Rumpf bleibt {} */ }
    n++; const myN = n;
    res.on('close', () => { log(`#${myN} connection closed; response ended=${res.writableEnded}`); });
    const msgs = body.messages || [];
    const sys = msgs.filter(m => m.role === 'system' || m.role === 'developer').map(m => typeof m.content === 'string' ? m.content : JSON.stringify(m.content)).join('\n---\n');
    const last = msgs[msgs.length - 1] || {};
    const rec = { n: myN, ts: new Date().toISOString(), url: req.url, model: body.model, stream: body.stream, tools: (body.tools || []).map(t => t.function && t.function.name), nmsg: msgs.length, lastRole: last.role, last: typeof last.content === 'string' ? last.content : JSON.stringify(last.content), system: sys, messages: msgs };
    fs.appendFileSync(path.join(LOGD, 'requests.jsonl'), JSON.stringify(rec) + '\n');
    let spec;
    try { spec = load().decide(body, rec, BASE); } catch (e) { spec = { text: 'RULES-FEHLER ' + e.message }; }
    if (!spec) spec = { text: '(keine Regel)' };
    log(`#${myN} model=${body.model} last=${last.role} spec=${JSON.stringify(spec).slice(0, 200)}`);
    setTimeout(() => {
      const id = 'chatcmpl-' + myN, created = Math.floor(Date.now() / 1000), model = body.model || 'mock-a';
      res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache', connection: 'keep-alive' });
      const base = (delta, fin) => ({ id, object: 'chat.completion.chunk', created, model, choices: [{ index: 0, delta, finish_reason: fin || null }] });
      sse(res, base({ role: 'assistant', content: '' }));
      let comp = 0;
      if (spec.text) { for (const part of spec.text.match(/.{1,40}/gs) || []) sse(res, base({ content: part })); comp += Math.ceil(spec.text.length / 4); }
      if (spec.tool_calls) {
        spec.tool_calls.forEach((tc, i) => {
          sse(res, base({ tool_calls: [{ index: i, id: 'call_' + myN + '_' + i, type: 'function', function: { name: tc.name, arguments: '' } }] }));
          sse(res, base({ tool_calls: [{ index: i, function: { arguments: JSON.stringify(tc.args || {}) } }] }));
        });
        comp += 20;
      }
      sse(res, base({}, spec.tool_calls ? 'tool_calls' : 'stop'));
      const chars = JSON.stringify(msgs).length + JSON.stringify(body.tools || []).length;
      const pt = spec.promptTokens || Math.ceil(chars / 4);
      sse(res, { id, object: 'chat.completion.chunk', created, model, choices: [], usage: { prompt_tokens: pt, completion_tokens: comp, total_tokens: pt + comp } });
      res.write('data: [DONE]\n\n'); res.end();
    }, spec.delayMs || 0);
  });
}).listen(PORT, '127.0.0.1', () => log('listening ' + PORT));
