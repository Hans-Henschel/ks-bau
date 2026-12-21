// Skripte der Attrappe. Der Tag [[S:name]] in der letzten Nutzer-Nachricht waehlt das Skript;
// der Schritt ist die Zahl der Werkzeug-Ergebnisse nach dieser Nachricht.
// Anfragen ohne Werkzeuge (Titel, Zusammenfassung) bekommen einen festen Text.
const path = require('path');
const txt = c => typeof c === 'string' ? c : (Array.isArray(c) ? c.map(x => x.text || '').join('\n') : JSON.stringify(c));
const tool = (name, args, extra) => Object.assign({ tool_calls: [{ name, args }] }, extra || {});
function scripts(base) {
  const B = path.win32.join(path.win32.normalize(base), 'ordnerB_set-b');
  return {
    plain: [() => ({ text: 'plain ok' })],
    minilong: [() => ({ delayMs: 30000, text: 'Mini lang fertig' })],       // M1: Mini laeuft gerade
    f13long: [() => ({ delayMs: 45000, text: 'Erweiterungs-Thread fertig' })], // M3
    // F13/M3: Eltern starten per Erweiterung einen Thread in Ordner B
    parentF13: [() => tool('probe_electron', { folder: B, prompt: '[[S:plain]] gestartet aus Erweiterung', model: 'mock-b' }), () => ({ text: 'Eltern fertig (F13)' })],
    parentM3a: [() => tool('probe_electron', { folder: B, prompt: '[[S:f13long]] M3a Thread aus Erweiterung', model: 'mock-a' }), () => ({ delayMs: 40000, text: 'Eltern laufen (M3a)' })],
    parentM3b: [() => tool('probe_electron', { folder: B, prompt: '[[S:f13long]] M3b Thread aus Erweiterung', model: 'mock-a' }), () => ({ text: 'Eltern fertig (M3b)' })],
    // W-DELEGATOR-PI-1 (ks_sitzung.js): Chef-Skripte rufen die Sitzungswerkzeuge; Rollen-Auftraege (siehe decide) bekommen Standard-Antworten
    chefB1: [() => tool('ks_sitzung_start', { ticket: 900, rolle: 'planer', modell: 'mock/mock-b' }), () => ({ text: 'Chef fertig B1' })],
    chefB2: [() => tool('ks_sitzung_start', { ticket: 900, rolle: 'planer', modell: 'mock/mock-b' }), () => ({ text: 'Chef fertig B2' })],
    chefB3: [() => tool('ks_sitzung_start', { ticket: 902, rolle: 'planer', modell: 'mock/nope' }), () => ({ text: 'Chef fertig B3' })],
    chefB5: [() => ({ tool_calls: [{ name: 'ks_sitzung_start', args: { ticket: 903, rolle: 'planer', modell: 'mock/mock-a' } }, { name: 'ks_sitzung_start', args: { ticket: 904, rolle: 'planer', modell: 'mock/mock-b' } }] }), () => ({ text: 'Chef fertig B5' })],
    chefB6: [() => tool('ks_sitzung_start', { ticket: 901, rolle: 'planer', modell: 'mock/mock-a' }), () => ({ delayMs: 40000, text: 'Chef fertig B6 (lang)' })],
    chefFassung: [() => tool('ks_pi_fassung', {}), () => ({ text: 'Chef fertig Fassung' })],
    chefZeit: [() => tool('ks_sitzung_start', { ticket: 909, rolle: 'planer', modell: 'mock/mock-a' }), () => ({ text: 'Chef fertig Zeit' })],
    chefB4: [() => tool('ks_sitzung_start', { ticket: 910, rolle: 'planer', modell: 'mock/mock-a' }), () => ({ text: 'Chef fertig B4' })],
    chefChild: [() => tool('ks_sitzung_start', { ticket: 901, rolle: 'ticket', modell: 'mock/mock-a' }), () => ({ text: 'Chef fertig Child' })],
    kindHelfer: [() => tool('create_child_thread', { prompt: '[[S:plain]] Helfer im Child-Ordner' }), () => ({ delayMs: 20000, text: 'Kind fertig nach Helfer' })],
    chefZeigen: [() => tool('ks_sitzung_zeigen', {}), () => ({ text: 'Chef fertig Zeigen' })],
    chefMelden: [() => tool('ks_sitzung_melden', { ticket: 900, text: 'Weitergabe vom Chef [[S:plain]]' }), () => ({ text: 'Chef fertig Melden' })],
    miniChild: [() => tool('ks_sitzung_start', { ticket: 908, rolle: 'ticket', modell: 'mock/mock-a' }), () => ({ text: 'Mini hat Child gestartet' })],
    fuellstand: [() => tool('ks_fuellstand', {}), () => ({ text: 'Fuellstand gefragt' })],
    // Die Attrappe meldet promptTokens selbst (README): hier ueber dem Fenster von mock-b (50000) bzw. normal in mock-a (100000)
    fuellstandHoch: [() => tool('ks_fuellstand', {}, { promptTokens: 120000 }), () => ({ text: 'Fuellstand hoch gefragt' })],
    fuellstandNormal: [() => tool('ks_fuellstand', {}, { promptTokens: 40000 }), () => ({ text: 'Fuellstand normal gefragt' })],
    // M6: Erweiterung ruft ctx.ui.notify
    parentM6: [() => tool('probe_notify', { text: 'MESSTEXT-M6' }), () => ({ text: 'Eltern fertig (M6)' })],
  };
}
module.exports.decide = function (body, _rec, base) {
  const msgs = body.messages || [];
  if (!body.tools || !body.tools.length) return { text: 'Titel/Zusammenfassung (ohne Werkzeuge)' };
  let li = -1;
  for (let i = msgs.length - 1; i >= 0; i--) { if (msgs[i].role === 'user') { li = i; break; } }
  const u = li >= 0 ? txt(msgs[li].content) : '';
  const tag = (/\[\[S:([a-zA-Z0-9_]+)\]\]/.exec(u) || [])[1];
  const results = msgs.slice(li + 1).filter(m => m.role === 'tool').map(m => txt(m.content));
  // Rollen-Auftraege von ks_sitzung_start tragen keinen Tag: Mini-Auftrag -> Standard- oder lange Antwort (Flagdatei), Child -> kurz.
  let tag2 = tag;
  if (!tag2 && /Delegator \(Rolle/.test(u)) tag2 = require('fs').existsSync(path.join(base, 'mini_long.flag')) ? 'minilong' : 'plain';
  if (!tag2 && /^Lies Auftrag\.md/.test(u)) tag2 = 'plain';
  const steps = scripts(base)[tag2];
  if (!steps) return { text: 'keine Regel fuer: ' + u.slice(0, 60) };
  const st = steps[results.length];
  return st ? st(results, u) : { text: 'Skript ' + tag + ' zu Ende' };
};
