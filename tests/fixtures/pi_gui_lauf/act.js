// Bedienhelfer ueber cdp.js. Umgebung: PI_LAUF_BASE (Pflicht); der Port kommt aus <BASE>/logs/port.
// node act.js start <A|B|C|D> "<prompt>" [modelId]   neuen Thread starten, gibt die neue Sitzungs-ID aus
// node act.js double <anzahl> "<prompt>"              je Durchgang A und B im selben Takt (M2); gibt je Thread t0 und ID aus
// node act.js state                                   kompakte Zustandsuebersicht (JSON)
// node act.js js "<ausdruck>"                         beliebiger Ausdruck im Renderer
// node act.js tx <sitzungs-id-anfang>                 Sitzung auswaehlen und ihren Verlauf lesen
// node act.js worktree                                legt ordnerD_wt als Worktree von ordnerA_set-a an (M5, nur im Test-Repo)
// node act.js shot <name>                             Bildschirmfoto nach <BASE>/shots/<name>.png
const { execFileSync } = require('child_process'), fs = require('fs'), path = require('path');
const BASE = process.env.PI_LAUF_BASE;
if (!BASE) { console.error('PI_LAUF_BASE fehlt'); process.exit(2); }
const W = path.win32;
const P = { A: W.join(W.normalize(BASE), 'ordnerA_set-a'), B: W.join(W.normalize(BASE), 'ordnerB_set-b'), C: W.join(W.normalize(BASE), 'ordnerC_plain'), D: W.join(W.normalize(BASE), 'ordnerD_wt') };
// M5: node act.js worktree  -> legt ordnerD_wt als git-Worktree des Test-Repos ordnerA_set-a an (nur dort, nie im echten Repo)
const logs = path.join(BASE, 'logs');
if (!fs.existsSync(path.join(logs, 'port'))) { console.error('Keine Port-Datei in ' + logs + ' - App nicht gestartet; keine Steuerung.'); process.exit(4); } fs.mkdirSync(logs, { recursive: true });
function ev(js) {
  const f = path.join(logs, '_tmp.js'); fs.writeFileSync(f, js);
  try { return execFileSync('node', [path.join(__dirname, 'cdp.js'), 'evalfile', f], { encoding: 'utf8' }).trim(); }
  catch (e) { console.log(String(e.stdout || e.message).trim()); process.exit(e.status || 1); } // Fehler des Renderers laut weiterreichen
}
const [, , cmd, a, b, c] = process.argv;
if (cmd === 'start') {
  console.log(ev(`(async()=>{const s=await window.piApp.getState(); const w=s.workspaces.find(x=>x.path===${JSON.stringify(P[a])}); const before=new Set(w.sessions.map(x=>x.id));
   const r=await window.piApp.startThread({rootWorkspaceId:w.id, environment:'local', prompt:${JSON.stringify(b)}, provider:'mock', modelId:${JSON.stringify(c || 'mock-a')}});
   if(r&&r.lastError) throw new Error('startThread: '+r.lastError);
   const s2=await window.piApp.getState(); const w2=s2.workspaces.find(x=>x.path===${JSON.stringify(P[a])}); return w2.sessions.filter(x=>!before.has(x.id)).map(x=>x.id).join(',')})()`));
} else if (cmd === 'double') {
  console.log(ev(`(async()=>{
   const out=[]; const sleep=ms=>new Promise(r=>setTimeout(r,ms));
   for(let i=0;i<${Number(a)};i++){
     const s=await window.piApp.getState(); const wa=s.workspaces.find(x=>x.path===${JSON.stringify(P.A)}), wb=s.workspaces.find(x=>x.path===${JSON.stringify(P.B)});
     const before=new Set([...wa.sessions,...wb.sessions].map(x=>x.id));
     const t0=Date.now();
     const run=(w,side)=>window.piApp.startThread({rootWorkspaceId:w.id, environment:'local', prompt:${JSON.stringify(b || '')}.replace('@@',' M2 d'+i+side), provider:'mock', modelId:'mock-a'}).then(r=>{ if(r&&r.lastError) throw new Error('startThread '+side+': '+r.lastError); return Date.now()-t0; });
     const [da,db]=await Promise.all([run(wa,'A'),run(wb,'B')]);
     await sleep(1500);
     const s2=await window.piApp.getState();
     const nw=[...s2.workspaces.find(x=>x.path===${JSON.stringify(P.A)}).sessions.map(x=>['A',x]),...s2.workspaces.find(x=>x.path===${JSON.stringify(P.B)}).sessions.map(x=>['B',x])].filter(([,x])=>!before.has(x.id));
     out.push({i,t0:new Date(t0).toISOString(),callMs:{A:da,B:db},ids:nw.map(([k,x])=>k+':'+x.id)});
     await sleep(4000);
   }
   return JSON.stringify(out);})()`));
} else if (cmd === 'state') {
  console.log(ev(`(async()=>{const s=await window.piApp.getState(); return JSON.stringify({sel:s.selectedSessionId, err:s.lastError, diag:s.startupDiagnostics, ws:s.workspaces.map(w=>({n:w.name,kind:w.kind,s:w.sessions.map(x=>x.id.slice(0,13)+'|'+x.status+'|'+(x.archivedAt?'ARCH|':'')+x.title)})), orch:s.orchestrationChildren.map(o=>({parent:o.parentSessionId.slice(0,13),child:o.childSessionId.slice(0,13),status:o.status}))})})()`));
} else if (cmd === 'worktree') {
  execFileSync('git', ['-C', P.A, 'worktree', 'add', '-q', P.D, '-b', 'wt-d'], { stdio: 'inherit' });
  console.log('Worktree angelegt: ' + P.D);
} else if (cmd === 'shot') {
  fs.mkdirSync(path.join(BASE, 'shots'), { recursive: true });
  console.log(execFileSync('node', [path.join(__dirname, 'cdp.js'), 'shot', path.join(BASE, 'shots', a + '.png')], { encoding: 'utf8' }).trim());
} else if (cmd === 'js') {
  console.log(ev(a));
} else if (cmd === 'tx') {
  console.log(ev(`(async()=>{const s=await window.piApp.getState(); const o=s.workspaces.flatMap(w=>w.sessions.map(x=>({w:w.id,x}))).find(o=>o.x.id.startsWith(${JSON.stringify(a)})); await window.piApp.selectSession({workspaceId:o.w,sessionId:o.x.id}); await new Promise(r=>setTimeout(r,500)); const t=await window.piApp.getSelectedTranscript(); return JSON.stringify(t.transcript.map(m=>[m.kind,m.role||'',String(m.text||m.label||'').slice(0,300)]))})()`));
} else { console.error('unbekannter Befehl'); process.exit(2); }
