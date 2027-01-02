/* E8c: Abo-Eingabe (Entwurf A) auf /rk_zahlt-detail. Einziger Schreibweg des Cockpits (Z5-Ausnahme). */
(function () {
  'use strict';
  if (location.pathname.replace(/\/$/, '') !== '/rk_zahlt-detail') return;
  const DIENST = document.currentScript.dataset.dienst;
  const d = document, wurzel = d.documentElement, FRIST_MS = 8000;
  let st = null, host = null, uhr = 0, altSumme = null, verlaufAuf = false, laeuft = false, folge = 0;
  let gebremst = null, letztesZiel = [];
  // Stelle und Auftrag, die gerade gespeichert werden: Beides noch einmal (Doppelklick) ist keine
  // zweite Eingabe. Gleicher Auftrag aus einem anderen Formular ist eine.
  let unterwegs = null;
  const NOCH = 'Speichern läuft noch.';
  const NEUE_BLEIBT = 'Speichern läuft noch. Deine neue Eingabe bleibt stehen; bitte danach nochmals speichern.';
  const ZWEITE = 'Deine zweite Eingabe ist noch nicht gespeichert.';
  // Gezeigter Monat JJJJ-MM, null = laufender. `gesucht` ist nur waehrend eines
  // Wechsels gesetzt: erst die Antwort entscheidet, was gezeigt wird.
  let gezeigt = null, gesucht, rueckfall = '';
  const WECHSELT = 'Der Monat wechselt gerade. Bitte danach nochmals versuchen.';
  const e = new Map(), altBalken = {};
  // Warum der Rechenweg alt ist; leer = aktuell.
  let rechenwegStand = '';
  // Nach „unklar“, Merkmal oder Monatswechsel: kein Schreiben ohne neu gelesenen Stand.
  let ohneStand = false;
  const SPERRSATZ = 'Speichern ist gesperrt, bis der neue Stand gelesen ist.';
  let verbunden = false;
  // Bestaetigt gespeichert, der neue Stand aber noch nicht gelesen: {satz}. Das
  // abgeschickte Formular bleibt so lange gesperrt in `e` (x.gespeichert).
  let nachher = null;
  // Hinweis beim zweiten Klick, je Art des angefangenen Formulars.
  const BLEIBT = {neu: 'Dein angefangenes Abo', laden: 'Deine angefangene Aufladung', ende: 'Deine Eingabe zum Ende'};
  const bleibt = art => BLEIBT[art] + ' bleibt stehen. Bitte erst speichern oder verwerfen.';
  function schutz() {
    if (verbunden || e.size || laeuft || nachher) wurzel.dataset.aboEingabe = 'geschuetzt';
    else delete wurzel.dataset.aboEingabe;
  }
  const berlinTag = zeit => {
    const teile = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(zeit);
    return ['year', 'month', 'day'].map(k => teile.find(t => t.type === k).value).join('-');
  };
  const heute = () => berlinTag(new Date());
  const erstKey = a => K('erstpreis', a.anbieter, a.name, a.ab);
  const esc = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
  const geld = n => n === null ? 'noch offen' : new Intl.NumberFormat('de-DE', {minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2}).format(n) + '\u00a0€';
  const iso = t => t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0');
  const tage = (y, m, t) => iso(new Date(y, m, t));
  const H = () => { const [y, m, t] = st.heute.split('-').map(Number); return {y, m: m - 1, t}; };
  const K = (...a) => JSON.stringify(a);
  const fehl = (x, n) => x?.err?.feld === n;
  const fid = k => 'f' + Array.from(k, c => c.charCodeAt(0).toString(36)).join('-');
  // Feste Kennung aus Schluessel und Rolle: daran erkennt Idiomorph ein Element wieder.
  const aid = (...teile) => `id="${fid(K(...teile))}"`;
  const f = (k, n, w = '') => `${aid(k, n, w)} data-k="${esc(k)}" data-f="${n}"`;
  const geldfeld = (k, x, label, wert, platz = '') => `<span class="ae-geld${fehl(x, 'betrag') ? ' ae-falsch' : ''}"><input ${f(k, 'betrag')} inputmode="decimal" autocomplete="off" maxlength="80" aria-label="${esc(label)}" ${fehl(x, 'betrag') ? `aria-invalid="true" aria-describedby="${fid(k)}"` : ''} placeholder="${platz}" value="${esc(wert)}"><i>€</i></span>`;
  const fehlertext = (k, x) => x?.err ? `<p class="ae-fehler" role="alert" id="${fid(k)}">${esc(x.err.text)}</p>` : '';
  const auswahl = (k, x, titel, liste) => `<fieldset><legend>${titel}</legend><div class="ae-chips">${liste.map(([w, t]) => `<label class="ae-chip"><input type="radio" name="${esc(k)}" ${f(k, 'wahl', w)} value="${w}" ${x.wahl === w ? 'checked' : ''}><span>${t}</span></label>`).join('')}${x.wahl === 'anders' ? `<input class="ae-text${fehl(x, 'tag') ? ' ae-falsch' : ''}" type="date" ${f(k, 'tag')} aria-label="Tag" value="${esc(x.tag || '')}">` : ''}</div></fieldset>`;
  const wahlLaden = [['heute', 'Heute'], ['gestern', 'Gestern'], ['anders', 'Anderer Tag']];
  const tagText = t => new Date(t + 'T12:00:00').toLocaleDateString('de-DE', {day: 'numeric', month: 'long'});
  // Ein erst geplanter Abschnitt wird ab seinem Beginn geaendert, nicht ab dem Monatsersten.
  const geplantAb = a => a?.ab > st.heute ? a.ab : null;
  const beendet = a => !!a?.bis && a.bis < st.heute;
  // Der Tag, den die Wahl „monat“ meint, eine Regel für alle Abos: der Erste des
  // laufenden Monats (beendet: des Endmonats), nie vor dem Beginn des gezeigten
  // Abschnitts. So liegt er immer darin, nie davor oder in einer Lücke.
  const monatTag = a => {
    const erster = (beendet(a) ? a.bis : st.heute).slice(0, 8) + '01';
    return a?.ab > erster ? a.ab : erster;
  };
  const monatName = t => new Date(t + 'T12:00:00').toLocaleDateString('de-DE', {month: 'long', ...(t.slice(0, 4) === st.heute.slice(0, 4) ? {} : {year: 'numeric'})});
  // Monate nach dem Ende der ganzen Reihe werden nicht angeboten.
  const wahlAb = a => {
    const t = monatTag(a), monat = geplantAb(a) || !t.endsWith('-01') ? `Ab Beginn (${tagText(t)})` : 'Ab ' + monatName(t);
    const {y, m} = H(), spaeter = !beendet(a) && (!a?.ende || a.ende >= tage(y, m + 1, 1));
    return [['monat', monat], ...(spaeter ? [['naechster', 'Ab ' + esc(st.naechster)]] : []), ['anders', 'Anderer Tag']];
  };
  const wahlEnde = () => [['ja', `Ja, Ende ${esc(st.monat)} ist Schluss`], ['nein', 'Nein, schon vorher beendet'], ['anders', 'Anderer Tag']];
  const rueckfrage = (k, x) => `<span class="ae-frage" role="alert">${esc(x.doppel || x.hoch)}</span><span class="ae-tun"><button type="button" class="ae-knopf ae-haupt" ${aid('doppelja', k)} data-act="doppelja" data-k="${esc(k)}">${x.doppel ? 'Ja, zweite Aufladung' : 'Ja, stimmt'}</button><button type="button" class="ae-knopf" ${aid('zu', k)} data-act="zu" data-k="${esc(k)}" ${x.doppel ? '' : 'data-nur-frage'}>Nein</button></span>`;
  const offen = x => x?.geaendert ? '<span class="ae-ungespeichert">noch nicht gespeichert</span>' : '';
  const GESPEICHERT = '<span class="ae-gespeichert">gespeichert</span>';
  const tun = (k, t = 'Speichern') => e.get(k)?.gespeichert ? GESPEICHERT : e.get(k)?.hoch ? rueckfrage(k, e.get(k)) : `${offen(e.get(k))}<span class="ae-tun"><button type="button" class="ae-knopf ae-haupt" ${aid('sichern', k)} data-act="sichern" data-k="${esc(k)}">${t}</button><button type="button" class="ae-leise" ${aid('zu', k)} data-act="zu" data-k="${esc(k)}">Verwerfen</button></span>`;
  const auf = (k, text, klasse, label) => `<button type="button" class="${klasse}" ${aid('auf', k)} data-act="auf" data-k="${esc(k)}" ${label ? `aria-label="${esc(label)}"` : ''} aria-expanded="${!!da(k)}">${text}</button>`;
  const panel = (k, inhalt) => `<div class="ae-form" role="group" data-panel="${esc(k)}">${inhalt}</div>`;
  const letzterTag = monat => { const [y, m] = monat.split('-').map(Number); return tage(y, m, 0); };
  const tagImMonat = (k, x) => `<label class="ae-f">Wann?<input class="ae-text${fehl(x, 'tag') ? ' ae-falsch' : ''}" type="date" ${f(k, 'tag')} aria-label="Tag" min="${gezeigt}-01" max="${letzterTag(gezeigt)}" value="${esc(x.tag || '')}"></label>`;
  const ladenPanel = (k, p) => { const x = e.get(k); return panel(k, x.doppel || x.hoch ? rueckfrage(k, x) : `<label class="ae-f">Aufgeladen mit${geldfeld(k, x, p + ' aufgeladen mit', x.betrag)}</label>${gezeigt ? tagImMonat(k, x) : auswahl(k, x, 'Wann?', wahlLaden)}${tun(k)}${fehlertext(k, x)}`); };
  const kontoname = a => `${a.name} ${a.abos.length + 1}`;
  const bekannt = n => st.anbieter.find(a => a.abos.length && a.name.toLowerCase() === n.trim().toLowerCase());
  const formstand = x => { if (!x) return null; const {err, doppel, hoch, ...werte} = x; return JSON.stringify(werte); };
  function verlaufZeit(v) {
    if (v.anzeigezeit === null) return 'Zeit unbekannt';
    const z = new Date(v.anzeigezeit);
    if (!Number.isFinite(z.getTime())) return 'Zeit unbekannt';
    const tag = berlinTag(z), gestern = iso(new Date(new Date(heute() + 'T12:00:00').getTime() - 86400000));
    return (tag === heute() ? 'heute' : tag === gestern ? 'gestern' : z.toLocaleDateString('de-DE', {timeZone: 'Europe/Berlin', day: 'numeric', month: 'long'})) + ' um ' + z.toLocaleTimeString('de-DE', {timeZone: 'Europe/Berlin', hour: '2-digit', minute: '2-digit'}) + ' Uhr';
  }
  // Rechenweg und Uebersicht bleiben beim laufenden Monat; die Zeile sagt es.
  function beschrifte() {
    const s = d.querySelector('.ae-alt > summary');
    if (s) s.textContent = 'Alle Einträge und Rechenweg' + (gezeigt ? ' – zeigt den laufenden Monat' : '') + (rechenwegStand ? ' – ' + rechenwegStand : '');
  }
  // Eine Eingabe geht vor: Ein spaeterer Monatswechsel der Uhr aendert ihren Satz nicht.
  function rechenwegAlt(uhrWechsel) {
    if (!uhrWechsel) rechenwegStand = 'Stand vor Deiner letzten Eingabe'; else rechenwegStand ||= 'Stand vom Vormonat';
    beschrifte();
  }
  // Entwurf A: der direkt folgende Januar braucht keine Jahreszahl.
  function ohneJahr(text) {
    const jahr = Number(st.heute.slice(0, 4));
    return st.heute.slice(5, 7) === '12' ? text.replace(new RegExp('(ab \\d+\\. Januar) ' + (jahr + 1) + ' ', 'g'), '$1 ') : text;
  }
  // Anderer Monat: Abos und Preise nur als Text, geaendert wird im laufenden.
  function leseZeile(p, a, kopf, balken) {
    const notiz = ohneJahr(a.notiz);
    const preis = a.preis === null ? '<span class="ae-fehlpreis">Preis fehlt</span>' : geld(Number(a.preis.replace(',', '.')));
    return `<div><div class="ae-zeile${kopf ? '' : ' ae-unter'}">${kopf ? `<h3>${esc(p.name)}</h3>${balken}` : `<span class="ae-name">${esc(a.name)}</span><span class="ae-notiz">${esc(notiz)}</span>`}<span class="ae-aktion"></span><span class="ae-gesamt">${preis}</span></div>${kopf && notiz ? `<p class="ae-notiz" style="padding-bottom:8px">${esc(notiz)}</p>` : ''}</div>`;
  }
  // Am Rand bleibt der Pfeil stehen (aria-disabled) und behaelt so den Fokus.
  const pfeil = (rolle, zeichen, text, ziel, name) => `<button type="button" class="ae-pfeil" ${aid('monat', rolle)} data-act="monat" data-k="${esc(K('monat', rolle))}" data-ziel="${esc(ziel ?? '')}" aria-label="${esc(ziel ? text + ': ' + name : text)}" ${ziel ? '' : 'aria-disabled="true"'}>${zeichen}</button>`;
  function kopfzeile() {
    const titel = {laufend: 'Du zahlst im ' + st.monat, vergangen: 'Deine Kosten im ' + st.gezeigt_name, kommend: 'Voraussichtlich im ' + st.gezeigt_name}[st.lage];
    const zurHeute = st.lage === 'laufend' ? '' : `<button type="button" class="ae-leise" ${aid('monat', 'heute')} data-act="monat" data-k="${esc(K('monat', 'heute'))}" data-ziel="heute">Heute</button>`;
    return `<div class="ae-monat">${pfeil('zurueck', '‹', 'Monat zurück', st.zurueck, st.zurueck_name)}<h2 tabindex="-1" data-titel>${esc(titel)}</h2>${pfeil('vor', '›', 'Monat vor', st.vor, st.vor_name)}${zurHeute}</div>`;
  }

  function aboZeile(p, a, kopf, balken) {
    const notiz = ohneJahr(a.notiz);
    const k = K('preis', p.name, a.name), x = da(k), ke = K('ende', p.name, a.name), n = a.preis;
    const akt = a.absage_bis ? `<button type="button" class="ae-leise" ${aid('absagen', ke)} data-act="absagen" data-k="${esc(ke)}" data-bis="${esc(a.absage_bis)}" aria-label="${esc(a.titel)} doch nicht">Doch nicht</button>` : n === null ? '' : a.endet ? `<button type="button" class="ae-leise" ${aid('weiter', ke)} data-act="weiter" data-k="${esc(ke)}">Doch behalten</button>` : auf(ke, 'Beenden', 'ae-leise', a.titel + ' beenden');
    return `<div><div class="ae-zeile${kopf ? '' : ' ae-unter'}">${kopf ? `<h3>${esc(p.name)}</h3>${balken}` : `<span class="ae-name">${esc(a.name)}</span><span class="ae-notiz">${esc(notiz)}</span>`}<span class="ae-aktion">${akt}</span>${geldfeld(k, x, a.titel + ', Preis im Monat', x?.betrag ?? n ?? '', n === null ? 'offen' : '')}</div>${kopf && notiz ? `<p class="ae-notiz" style="padding-bottom:8px">${esc(notiz)}</p>` : ''}${x ? panel(k, (n === null ? '' : auswahl(k, x, 'Ab wann gilt der neue Preis?', wahlAb(a))) + tun(k) + fehlertext(k, x)) : ''}${da(ke) ? panel(ke, auswahl(ke, da(ke), `${esc(a.titel)}: Hast Du ${esc(st.monat)} noch bezahlt?`, wahlEnde()) + tun(ke, 'Abo beenden') + fehlertext(ke, da(ke))) : ''}</div>`;
  }
  const lageText = () => st.uebersicht.meldung;
  // Jede Eingabe gehoert zu dem Monat, in dem sie begonnen wurde (x.monat, null
  // = laufender; der laufende wandert mit der Uhr mit).
  const fremd = x => !!x && x.monat !== gezeigt;
  // Das Formular an seiner Stelle; ohne Stelle zeigt es nur waise().
  const da = k => e.has(k) && hatOrt(k) ? e.get(k) : undefined;
  // Hat der aktuelle Stand noch eine Stelle, an der dieses Formular erscheint?
  function hatOrt(k) {
    const [art, p, n] = JSON.parse(k);
    if (fremd(e.get(k))) return false;
    if (art === 'neu') return true;
    if (art !== 'laden') return !!abschnitt(p, n);
    const anb = st.anbieter.find(a => a.name === p);
    return !!anb?.aufladbar && (n === 'oben' || anb.abos.length > 0 || anb.aufladungen.zahl > 0 || anb.nachtragbar);
  }
  // Getipptes ohne Stelle bleibt lesbar; speichern laesst es sich nicht mehr.
  function waise(k) {
    const x = e.get(k), [art, p, n] = JSON.parse(k);
    const titel = art === 'neu' ? 'Neues Abo' : art === 'laden' ? p + ' Aufladung' : n === 'Abo' ? p : n.startsWith(p) ? n : p + ' ' + n;
    const grund = fremd(x) ? 'Diese Eingabe gehört zu ' + monatName((x.monat ?? st.heute.slice(0, 7)) + '-01') + '.' : 'Dieses Abo gibt es nicht mehr';
    const betrag = x.betrag === undefined ? '' : `<label class="ae-f">Betrag${geldfeld(k, x, titel + ', getippter Betrag', x.betrag).replace('<input ', '<input readonly ')}</label>`;
    const tag = x.tag ? `<label class="ae-f">Tag<input class="ae-text" type="date" readonly ${f(k, 'tag')} value="${esc(x.tag)}"></label>` : '';
    return panel(k, `<span class="ae-name">${esc(titel)}</span>${betrag}${tag}<p class="ae-fehler" role="alert">${esc(grund)}</p><span class="ae-tun"><button type="button" class="ae-knopf" ${aid('zu', k)} data-act="zu" data-k="${esc(k)}">Verwerfen</button></span>`);
  }
  function zeichnen() {
    // Entwurf A: die bekannten Anbieter haben einen festen Platz; neue stehen
    // danach in Dienstreihenfolge. Keine Umordnung nach veraenderten Preisen.
    const reihe = ['Command Code', 'Claude', 'ChatGPT/Codex', 'opencode-go', 'Agy'];
    const rang = p => reihe.includes(p.name) ? reihe.indexOf(p.name) : reihe.length;
    const aufg = [], sichtbar = st.anbieter.filter(p => p.abos.length || p.aufladungen.zahl || p.nachtragbar).sort((a, b) => rang(a) - rang(b));
    const aufgaben = [...st.aufgaben];
    // Eine Antwort kann die Aufgabe erledigt haben, waehrend ihr Formular noch
    // offen ist (unklarer Ausgang / inzwischen geaenderter Text). Nicht verstecken.
    const waisen = [...e.keys()].filter(k => !hatOrt(k)).map(waise).join('');
    for (const [k] of e) {
      if (!hatOrt(k)) continue;
      const [art, p, n, ab] = JSON.parse(k);
      if (art === 'erstpreis' && !aufgaben.some(a => a.art === 'erstpreis' && erstKey(a) === k))
        aufgaben.push({art: 'erstpreis', anbieter: p, name: n, ab, text: 'Deine noch offene Eingabe für ' + p + ' ' + n});
      if (art === 'laden' && n === 'oben' && !aufgaben.some(a => a.art === 'aufladung' && a.anbieter === p))
        aufgaben.push({art: 'aufladung', anbieter: p, offen: true});
    }
    aufgaben.sort((a, b) => Number(a.art !== 'aufladung') - Number(b.art !== 'aufladung'));
    for (const a of aufgaben) {
      if (a.art === 'aufladung') {
        const k = K('laden', a.anbieter, 'oben');
        aufg.push(`<li><span class="ae-frage">${a.offen ? 'Deine noch offene Eingabe für ' + esc(a.anbieter) : esc(a.anbieter) + ': noch keine Aufladung eingetragen'}</span>${da(k) ? ladenPanel(k, a.anbieter) : `<span class="ae-tun">${auf(k, 'Jetzt eintragen', 'ae-knopf ae-haupt')}<button type="button" class="ae-knopf" ${aid('keine', k)} data-act="keine" data-k="${esc(k)}">Es gab keine</button></span>`}</li>`);
      } else if (a.art === 'erstpreis') {
        const k = erstKey(a), x = da(k);
        aufg.push(`<li><span class="ae-frage">${esc(a.text)}</span><span class="ae-tun" data-panel="${esc(k)}">${geldfeld(k, x, a.text + ', Preis im Monat', x?.betrag ?? '')}${x?.gespeichert ? GESPEICHERT : x?.hoch ? rueckfrage(k, x) : `<button type="button" class="ae-knopf" ${aid('sichern', k)} data-act="sichern" data-k="${esc(k)}">Speichern</button>${offen(x)}${x && angefangen(x) ? `<button type="button" class="ae-leise" ${aid('zu', k)} data-act="zu" data-k="${esc(k)}">Verwerfen</button>` : ''}`}${fehlertext(k, x)}</span></li>`);
      } else if (a.art === 'neu') {
        aufg.push(`<li><span class="ae-frage">${esc(a.text)}</span><button type="button" class="ae-knopf" ${aid('neu', a.anbieter)} data-act="neu" data-anbieter="${esc(a.anbieter)}">Jetzt eintragen</button></li>`);
      }
    }
    const zeile = st.lage === 'laufend' ? aboZeile : leseZeile;
    const liste = sichtbar.map(p => {
      const balken = `<span class="ae-balken"><u><i data-balken="${esc(p.name)}" data-w="${p.anteil}"></i></u><span>${Math.round(p.anteil)} %</span></span>`;
      if (p.abos.length === 1 && !p.aufladbar) return `<section class="ae-anb">${zeile(p, p.abos[0], true, balken)}</section>`;
      const l = p.aufladungen, k = K('laden', p.name, 'liste'), off = !l.zahl && !l.keine;
      const ohneErwartung = off && st.lage === 'vergangen' && !l.erwartet;
      return `<section class="ae-anb"><div class="ae-zeile"><h3>${esc(p.name)}</h3>${balken}<span class="ae-aktion"></span><span class="ae-gesamt">${esc(p.summe)}</span></div>${p.aufladbar && st.lage !== 'kommend' ? `<div class="ae-zeile ae-unter"><span class="ae-name">Aufladungen</span><span class="ae-notiz${off && !ohneErwartung ? ' ae-offen' : ''}">${l.zahl ? (l.zahl > 1 ? `${l.zahl} im ${esc(st.gezeigt_name)}, zuletzt ` : '') + (['heute', 'gestern'].includes(l.zuletzt) ? '' : 'am ') + esc(l.zuletzt) : ohneErwartung ? 'keine eingetragen' : off ? 'noch offen' : 'keine im ' + esc(st.gezeigt_name)}</span><span class="ae-aktion">${auf(k, 'Aufgeladen', 'ae-knopf', p.name + ' aufgeladen')}</span><span class="ae-gesamt">${off ? '' : esc(l.summe)}</span></div>${da(k) ? ladenPanel(k, p.name) : ''}` : ''}${p.abos.map(a => zeile(p, a, false)).join('')}</section>`;
    }).join('');
    const kn = K('neu'), xn = da(kn), bp = xn && bekannt(xn.name), off = aufg.length;
    const laufend = st.lage === 'laufend';
    const ausblick = laufend && st.abos_jetzt !== st.abos_naechst ? ` Abos ab ${esc(st.naechster)}: ${geld(st.abos_naechst)} statt ${geld(st.abos_jetzt)}.` : '';
    // Ein anderer Monat hat nicht fuer jede Luecke eine Frage: Vollstaendig ist er
    // nur, wenn auch der Rechenkern keine meldet (kommend: ohne Aufladungen).
    const luecke = st.lage === 'vergangen' ? !st.kosten.belastbar : st.lage === 'kommend' && Object.values(st.kosten.anbieter).some(w => w.abo_eur === null);
    const fehlt = off || luecke;
    const mindestens = 'Mindestens, bis alles eingetragen ist.';
    // Vergangen: Ein gezaehlter Abschnitt ohne Beginn ist fuer diesen Monat nur vermutet.
    const vermutet = st.lage === 'vergangen' ? sichtbar.flatMap(p => p.abos).filter(a => a.preis !== null && !a.ab).map(a => a.titel) : [];
    const ohneBeginn = vermutet.length ? `Ohne eingetragenen Beginn mitgezählt: ${esc(vermutet.join(', '))}.` : '';
    // Mehr Konten als laufende Abos, aber durch nicht laufende erklaerbar: Satz statt Preis-Frage.
    const konten = st.konten_hinweis ? esc(st.konten_hinweis) : '';
    const standsatz = st.lage === 'kommend' ? 'Nur Abos, noch ohne Aufladungen.' + (fehlt ? ' ' + mindestens : '') : ([fehlt ? mindestens : '', ohneBeginn, konten].filter(Boolean).join(' ') || 'Alles eingetragen.') + ausblick;
    return `<div class="ae-a-oben${off ? '' : ' ae-voll'}"><div>${kopfzeile()}<div class="ae-summe"><b data-summe>${geld(st.summe)}</b><span data-delta></span></div><p class="ae-stand">${nachher ? `${esc(nachher.satz)}. Summe und übrige Zahlen sind noch der letzte Stand.` : standsatz}</p></div>${off ? `<section class="ae-tafel ae-fehlt" aria-label="Das fehlt noch"><ul>${aufg.join('')}</ul></section>` : ''}</div>
      <div class="ae-a-listenkopf"><h2>Anbieter und Abos</h2>${laufend ? auf(kn, 'Neues Abo', 'ae-knopf') : ''}</div>
      ${xn ? panel(kn, `<label class="ae-f">Anbieter<input class="ae-text${fehl(xn, 'name') ? ' ae-falsch' : ''}" ${f(kn, 'name')} ${fehl(xn, 'name') ? `aria-invalid="true" aria-describedby="${fid(kn)}"` : ''} maxlength="80" autocomplete="off" value="${esc(xn.name)}"></label>${bp ? `<label class="ae-f">Name des Kontos<input class="ae-text${fehl(xn, 'konto') ? ' ae-falsch' : ''}" ${f(kn, 'konto')} ${fehl(xn, 'konto') ? `aria-invalid="true" aria-describedby="${fid(kn)}"` : ''} maxlength="80" autocomplete="off" value="${esc(xn.konto ?? kontoname(bp))}"></label>` : ''}<label class="ae-f">Preis im Monat${geldfeld(kn, xn, 'Preis im Monat', xn.betrag)}</label>${auswahl(kn, xn, 'Seit wann?', wahlAb())}<label class="ae-haken"><input type="checkbox" ${f(kn, 'auflad')} ${xn.auflad ? 'checked' : ''}>Dort lade ich auch Guthaben auf</label>${tun(kn)}${fehlertext(kn, xn)}`) : ''}
      ${waisen ? `<div class="ae-tafel ae-anb">${waisen}</div>` : ''}<div class="ae-tafel">${liste}</div>${laufend ? '' : '<p class="ae-stand ae-nurlesen">Abos und Preise änderst Du im laufenden Monat.</p>'}<div class="ae-a-fuss"><p class="ae-stand" data-uebersicht>${esc(lageText())}</p><details class="ae-verlauf" ${verlaufAuf ? 'open' : ''}><summary ${aid('verlauf')} data-act="verlauf">Letzte Eingaben</summary><p class="ae-stand">Die letzten acht Eingaben.</p>${st.verlauf.length ? `<ol>${st.verlauf.map(v => { return `<li><time>${esc(verlaufZeit(v))}</time><span>${esc(v.text)}</span>${v.ruecknehmbar ? `<button type="button" class="ae-leise" ${aid('undo', '', v.zeit)} data-act="undo" data-zeit="${esc(v.zeit)}">Rückgängig</button>` : v.zurueckgenommen ? '<span>zurückgenommen</span>' : ''}</li>`; }).join('')}</ol>` : '<p class="ae-stand">Noch nichts eingetragen.</p>'}</details></div>`;
  }
  function kennung(n) { return n?.dataset ? K(n.dataset.k || '', n.dataset.f || n.dataset.act || '', n.type === 'radio' ? n.value : '', n.dataset.zeit || '') : ''; }
  function male(ziel) {
    // Kein unsichtbares Formular: ohne Stelle bleibt nur Getipptes (siehe waise).
    for (const [k, x] of e) {
      if (hatOrt(k)) continue;
      if (x.geaendert) { x.err = null; delete x.hoch; delete x.doppel; } else e.delete(k);
    }
    const war = kennung(d.activeElement), pos = d.activeElement?.type === 'text' ? [d.activeElement.selectionStart, d.activeElement.selectionEnd] : null;
    // Wer seit dem Absenden in ein anderes Feld gewechselt ist, behaelt es.
    if (ziel?.von !== undefined && ziel.von !== war && d.activeElement?.matches('input')) ziel = undefined;
    schutz();
    // Angleichen statt austauschen: gedrueckte Knoepfe, Felder und Fokus bleiben
    // dieselben Elemente, Klick, Tipp und Auswahl ueberleben jeden neuen Stand.
    Idiomorph.morph(host.firstElementChild, zeichnen(), {morphStyle: 'innerHTML'});
    // Gespeichert ohne neuen Stand: Das Gesendete bleibt lesbar, aber gesperrt.
    for (const n of host.querySelectorAll('input[data-k]')) {
      if (!e.get(n.dataset.k)?.gespeichert) continue;
      if (n.type === 'radio' || n.type === 'checkbox') n.disabled = true; else n.readOnly = true;
    }
    const alle = [...host.querySelectorAll('[data-k],[data-act]')];
    if (ziel) { const n = ziel.map(z => alle.find(a => z(a))).find(Boolean) || host.querySelector('[data-titel]'); n.focus({preventScroll: true}); if (n.type === 'text') n.select(); n.closest('.ae-form')?.scrollIntoView({block: 'nearest'}); }
    else { const n = alle.find(a => kennung(a) === war); if (n && n !== d.activeElement && war !== K('', '', '', '')) { n.focus({preventScroll: true}); if (pos) n.setSelectionRange(...pos); } }
    host.querySelectorAll('[data-balken]').forEach(b => { const p = b.dataset.balken, neu = b.dataset.w + '%'; b.style.width = altBalken[p] ?? neu; void b.offsetWidth; b.style.width = neu; altBalken[p] = neu; });
    if (altSumme !== null && st.summe !== null && altSumme !== st.summe) { const x = host.querySelector('[data-delta]'); x.className = 'ae-delta' + (st.summe < altSumme ? ' ae-runter' : ''); x.textContent = (st.summe > altSumme ? '+' : '−') + geld(Math.abs(st.summe - altSumme)); }
    altSumme = st.summe;
    beschrifte();
  }
  const feld = (k, n) => a => a.dataset.k === k && a.dataset.f === n;
  const knopf = (k, n) => a => a.dataset.k === k && a.dataset.act === n;
  // Angefangen: getippt, gewaehlt oder mit offener Rueckfrage.
  const angefangen = x => x.geaendert || x.gewaehlt || x.doppel || x.hoch;
  // Mit angefangener Eingabe wechselt der Monat nicht. Wer schon darin steht (die
  // Antwort trifft beim Tippen ein), behaelt Feld, Cursor und Markierung; sonst
  // geht der Fokus dorthin.
  function bleibtOffen() {
    const k = [...e.keys()].find(k => angefangen(e.get(k)));
    if (k === undefined) return false;
    melde('Bitte erst speichern oder verwerfen, dann den Monat wechseln.');
    const x = e.get(k), dort = e.get(d.activeElement?.dataset.k);
    if (dort && angefangen(dort)) male();
    else male(x.doppel || x.hoch ? [knopf(k, 'zu')] : [feld(k, 'betrag'), feld(k, 'name'), feld(k, 'tag'), a => a.dataset.k === k && a.dataset.f === 'wahl', knopf(k, 'sichern'), knopf(k, 'zu')]);
    return true;
  }
  async function wechsle(ziel, von) {
    if (gesucht !== undefined) return;
    if (laeuft) { melde('Speichern läuft noch. Bitte danach den Monat wechseln.'); return; }
    if (nachher || ohneStand) { melde(SPERRSATZ); return; }
    if (bleibtOffen()) return;
    const fokus = [knopf(K('monat', von), 'monat')];
    fokus.von = kennung(d.activeElement);
    // Welcher Monat laeuft, entscheidet der Dienst: st.heute kann vom Vormonat sein.
    gesucht = ziel === 'heute' ? null : ziel;
    // Ohne Antwort bleibt `gezeigt`, also der alte Monat, samt Hinweis stehen.
    try { await laden(fokus); } finally { gesucht = undefined; }
  }
  function melde(text, zeit) {
    const m = d.getElementById('ae-meldung'); m.firstElementChild.textContent = text; m.lastElementChild.hidden = !zeit; m.lastElementChild.dataset.zeit = zeit || ''; m.hidden = false;
    d.getElementById('ae-ansage').textContent = text; clearTimeout(uhr);
    const weg = () => { if (m.matches(':hover,:focus-within')) uhr = setTimeout(weg, 2000); else m.hidden = true; }; uhr = setTimeout(weg, zeit ? 10000 : 4000);
  }
  async function ruf(pfad, koerper) {
    // Plan: nach 8 s unbekannter Ausgang, niemals automatisch nochmals schreiben.
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(), FRIST_MS);
    // Mit geht der gezeigte andere oder der gerade angeklickte Monat; im laufenden
    // entsteht so beim Lesen keine Vorabfrage.
    const monat = gesucht === undefined ? gezeigt : gesucht, kopf = monat ? {'X-KS-Monat': monat} : {};
    try {
      const antwort = await fetch(DIENST + pfad, {cache: 'no-store', credentials: 'omit', signal: controller.signal, headers: kopf, ...(koerper ? {method: 'POST', headers: {...kopf, 'Content-Type': 'application/json', 'X-KS-Merkmal': st.merkmal}, body: JSON.stringify(koerper)} : {})});
      return {code: antwort.status, daten: await antwort.json()};
    } finally { clearTimeout(timer); }
  }
  function getrennt(text) {
    verbunden = false; schutz();
    let n = d.querySelector('.ae-aus'); if (!n) { n = d.createElement('p'); n.className = 'ae-aus'; n.setAttribute('role', 'status'); d.querySelector('.dk-navigation').after(n); }
    n.textContent = text;
  }
  async function laden(fokus) {
    const nr = ++folge;
    const aus = text => getrennt(ohneStand ? text + ' ' + SPERRSATZ : text);
    let r; try { r = await ruf('/stand'); } catch (x) { if (nr === folge) aus('Eintragen geht gerade nicht, das Eingabe-Programm antwortet nicht. ' + (st ? 'Was Du siehst, ist der letzte Stand.' : 'Es startet von selbst binnen etwa einer Minute, die Seite lädt dann nach. Wenn nicht: den Rechner neu anmelden.')); return; }
    if (nr !== folge) return;
    if (r.code !== 200) { aus('Eintragen geht gerade nicht: ' + r.daten.meldung); return; }
    if (gesucht !== undefined) {
      // Waehrend der Abfrage Angefangenes bleibt beim alten Monat.
      if (bleibtOffen()) return;
      e.clear();
    }
    const war = nachher; nachher = null;
    if (war) for (const [k, x] of e) if (x.gespeichert) e.delete(k);
    verbunden = true; ohneStand = false; schutz(); d.querySelector('.ae-aus')?.remove();
    const gezeichnet = uebernehmen(r.daten, fokus);
    // Die gefallene Sperre muss auch ohne neuen Inhalt sichtbar werden. Ein
    // zweites Zeichnen nähme die eben gezeigte Summen-Änderung wieder weg.
    if (war && host && !gezeichnet) male();
  }
  const ohne = s => s && JSON.stringify({...s, uebersicht: 0, merkmal: 0});
  function uebernehmen(neu, ziel) {
    const gleich = !ziel && host?.isConnected && ohne(st) === ohne(neu);
    const verlangt = gesucht === undefined ? gezeigt : gesucht;
    const anderer = !!st && st.gezeigt !== neu.gezeigt;
    // Ein neuer laufender Monat (Uhr) macht den Rechenweg ebenfalls alt.
    const eingegeben = !!st && st.liste_stand !== neu.liste_stand;
    const uhrWechsel = !!st && !eingegeben && st.heute.slice(0, 7) !== neu.heute.slice(0, 7);
    const geaendert = eingegeben || uhrWechsel || (!!st && !anderer && JSON.stringify(st.kosten) !== JSON.stringify(neu.kosten));
    if (anderer) altSumme = null; // Zwei Monate sind keine Aenderung der Summe.
    st = neu; gezeigt = neu.lage === 'laufend' ? null : neu.gezeigt;
    aufbauen(); if (!host) return;
    if (geaendert) rechenwegAlt(uhrWechsel);
    // Ohne Neues nicht zeichnen. Rückgabe: wurde gezeichnet?
    if (gleich) host.querySelector('[data-uebersicht]').textContent = lageText(); else male(ziel); schutz();
    // Der verlangte Monat ist aus der Reichweite gefallen.
    if (verlangt && verlangt !== neu.gezeigt) { rueckfall = 'Du siehst wieder ' + neu.gezeigt_name + '.'; melde(rueckfall); }
    return !gleich;
  }
  function aufbauen() {
    if (host?.isConnected) return; host = null;
    const seite = d.querySelector('.rk-seite'); if (!seite) return;
    host = d.createElement('section'); host.className = 'ae'; host.innerHTML = '<div></div><div id="ae-meldung" hidden><span></span><button type="button" id="ae-meldung-undo" data-act="undo">Rückgängig</button></div><div id="ae-ansage" class="ae-sr" role="status"></div>';
    const alt = d.createElement('details'); alt.className = 'ae-alt'; alt.innerHTML = '<summary>Alle Einträge und Rechenweg</summary>'; while (seite.firstChild) alt.append(seite.firstChild);
    seite.append(host, alt); schutz();
    host.addEventListener('input', eingabe); host.addEventListener('change', wechsel); host.addEventListener('click', klick); host.addEventListener('keydown', taste);
    host.addEventListener('focusin', ev => { if (ev.target.dataset.f === 'betrag' && !e.has(ev.target.dataset.k)) ev.target.select(); });
    // Edge setzt nach einem Mausklick den Cursor auch in schon markierten Text.
    // Die Standard-Auswahl verhindern, statt einen zeitabhaengigen Nachlauf zu bauen.
    host.addEventListener('mousedown', ev => {
      const n = ev.target;
      if (n.dataset.f === 'betrag' && !e.has(n.dataset.k)) { ev.preventDefault(); n.focus(); n.select(); }
    });
    host.addEventListener('toggle', ev => { if (ev.target.matches('.ae-verlauf')) verlaufAuf = ev.target.open; }, true);
  }
  const start = k => ({monat: gezeigt, ...({preis: () => ({wahl: 'monat'}), erstpreis: () => ({}), laden: () => ({...(gezeigt ? {wahl: 'anders', tag: ''} : {wahl: 'heute'}), betrag: st.anbieter.find(a => a.name === JSON.parse(k)[1]).aufladungen.letzter_betrag ?? ''}), ende: () => ({wahl: 'ja'}), neu: () => ({wahl: 'monat', name: '', betrag: ''})})[JSON.parse(k)[0]]()});
  const abschnitt = (p, n) => st.anbieter.find(a => a.name === p)?.abos.find(a => a.name === n);
  const wertAlt = k => { const [, p, n] = JSON.parse(k); return abschnitt(p, n)?.preis ?? ''; };
  function eingabe(ev) {
    const n = ev.target, k = n.dataset.k, feldname = n.dataset.f; if (!k || n.type === 'radio' || n.type === 'checkbox') return;
    // Nur die Preisfelder stehen ohne Formular da und oeffnen es beim Tippen.
    if (!e.has(k) && !(feldname === 'betrag' && ['preis', 'erstpreis'].includes(JSON.parse(k)[0]))) return;
    const vor = e.has(k); if (!vor) e.set(k, start(k)); const x = e.get(k), hatte = !!(x.err || x.hoch), erstmals = !x.geaendert, [art, p, name] = JSON.parse(k), war = art === 'neu' && bekannt(x.name);
    x[feldname] = n.value; x.err = null; x.geaendert = true; delete x.hoch; delete x.hochJa; delete x.doppelJa;
    // Gleicher Betrag ist nur dann keine Eingabe, wenn auch kein anderer Tag gemeint sein kann.
    if (art === 'preis' && n.value === String(wertAlt(k)) && !laeuft && x.wahl === 'monat' && !abschnitt(p, name).geplant.length) e.delete(k);
    // Die Preis-Frage hat nur dieses Feld: geleert ist nichts angefangen.
    if (art === 'erstpreis' && n.value === '' && !laeuft) e.delete(k);
    // Ein Datumsfeld wird beim Tippen nicht ersetzt, sonst verliert es seine Teilfelder.
    if (vor !== e.has(k) || hatte || (erstmals && n.type !== 'date') || (art === 'neu' && war !== bekannt(x.name))) male();
  }
  function wechsel(ev) { const n = ev.target, x = e.get(n.dataset.k); if (!x) return; if (n.type === 'radio') { x.wahl = n.value; x.gewaehlt = true; x.err = null; male(); } if (n.type === 'checkbox') { x.auflad = n.checked; x.gewaehlt = true; } }
  function klick(ev) {
    // Ein Klick auf schon markierten Betrag hebt die Markierung erst nach dem Klick auf; Tippen ergäbe 190200.
    const n = ev.target; if (n.dataset.f === 'betrag' && !e.has(n.dataset.k)) n.select();
    const b = ev.target.closest('button'); if (!b) return; const {act, k, zeit} = b.dataset;
    if (e.get(act === 'neu' ? K('neu') : k)?.gespeichert) { melde(SPERRSATZ); return; }
    if (act === 'monat') { if (b.dataset.ziel) wechsle(b.dataset.ziel, JSON.parse(k)[1]); }
    else if (act === 'neu') { const kn = K('neu'); if (!e.has(kn)) e.set(kn, {...start(kn), name: b.dataset.anbieter}); else melde(bleibt('neu')); male([feld(kn, 'betrag')]); }
    else if (act === 'auf') { if (!e.has(k)) e.set(k, start(k)); else if (e.get(k).geaendert) melde(bleibt(JSON.parse(k)[0])); else e.delete(k); const art = JSON.parse(k)[0]; male([a => a.dataset.k === k && (art === 'ende' ? a.dataset.f === 'wahl' : a.dataset.f === (art === 'neu' ? 'name' : 'betrag')), knopf(k, 'auf')]); }
    else if (act === 'zu') { if (b.dataset.nurFrage === undefined) schliesse(k); else frageZu(k); }
    else if (act === 'sichern') sichern(k); else if (act === 'doppelja') sichern(k, true);
    else if (act === 'keine') { const [, p] = JSON.parse(k); senden({aktion: 'keine', anbieter: p, monat: st.gezeigt}, null, [knopf(K('laden', p, 'liste'), 'auf')]); }
    else if (act === 'weiter') { const [, p, n] = JSON.parse(k); senden({aktion: 'weiter', anbieter: p, name: n}, null, [knopf(k, 'auf')]); }
    else if (act === 'absagen') { const [, p, n] = JSON.parse(k); senden({aktion: 'absagen', anbieter: p, name: n, bis: b.dataset.bis}, null, [knopf(K('neu'), 'auf'), a => a.dataset.act === 'verlauf']); }
    else if (act === 'undo') {
      // Aus der Meldung zurueck zur letzten Stelle, aus der Liste zum neuen Eintrag.
      const ziele = b.closest('#ae-meldung') ? letztesZiel : [a => a.dataset.act === 'undo' && a.closest('.ae-verlauf')];
      senden({aktion: 'zuruecknehmen', zeit}, null, [...ziele, a => a.dataset.act === 'verlauf'], true, st.verlauf.find(v => v.zeit === zeit)?.text);
    }
  }
  function schliesse(k) { e.delete(k); const [art, p] = JSON.parse(k); male([knopf(k, 'auf'), feld(k, 'betrag'), ...(art === 'laden' ? [knopf(K('laden', p, 'liste'), 'auf')] : [])]); }
  // „Nein“ auf die Rueckfrage zum Betrag: nur die Frage geht, Getipptes bleibt.
  function frageZu(k) { const x = e.get(k); delete x.hoch; delete x.hochJa; male([feld(k, 'betrag')]); }
  function taste(ev) {
    const n = ev.target, k = n.closest('[data-panel]')?.dataset.panel || n.dataset.k;
    // Eine gehaltene Taste loest nichts Neues aus: der Fokus kann inzwischen woanders stehen.
    if (ev.key === 'Enter' && ev.repeat) { ev.preventDefault(); return; }
    if (ev.key === 'Enter' && n.matches('input') && k) { ev.preventDefault(); sichern(k); }
    if (ev.key === 'Escape' && k && e.has(k)) { ev.preventDefault(); if (e.get(k).gespeichert) melde(SPERRSATZ); else schliesse(k); }
  }
  function sichern(k, ja) {
    if (!hatOrt(k)) return;
    // Enter im gespeicherten Formular oder vor dem neuen Stand: nur die Sperre nennen.
    if (e.get(k)?.gespeichert || (nachher && !e.has(k))) { melde(SPERRSATZ); return; }
    if (!e.has(k)) {
      // Nur die offene Erstpreis-Aufgabe speichert ohne Formular. Enter in einem
      // unveraenderten Preisfeld darf nichts mit Vorgabewerten buchen.
      if (!st.aufgaben.some(a => a.art === 'erstpreis' && erstKey(a) === k)) return;
      e.set(k, start(k));
    }
    const x = e.get(k), [art, p, n, ab] = JSON.parse(k), {y, m} = H();
    // Ein „Ja“ gilt nur fuer die laufende Rueckfrage-Folge, nie fuer ein spaeteres Enter.
    if (!ja) { delete x.doppelJa; delete x.hochJa; } else if (x.doppel) x.doppelJa = true; else if (x.hoch) x.hochJa = true;
    const falsch = (was, text) => { x.err = {feld: was, text}; male([feld(k, was)]); }; x.err = null;
    if (art === 'neu' && !x.name.trim()) return falsch('name', 'Wie heißt der Anbieter?');
    const bp = art === 'neu' && bekannt(x.name);
    if (bp && !(x.konto ?? kontoname(bp)).trim()) return falsch('konto', 'Wie soll das Konto heißen?');
    const b = (x.betrag ?? '').replace(/€|euro/gi, '').trim(); if (art !== 'ende') {
      if (!b) return falsch('betrag', 'Der Betrag fehlt noch.');
      if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(b)) return falsch('betrag', 'Bitte ohne Punkt: ' + b.replace(/\./g, '') + ' statt ' + b);
      if (!/^\d+([.,]\d{1,2})?$/.test(b)) return falsch('betrag', 'Bitte nur eine Zahl, zum Beispiel 20 oder 19,90');
      if (Number(b.replace(',', '.')) <= 0) return falsch('betrag', 'Der Betrag muss über 0 liegen.');
    }
    if (x.wahl === 'anders' && !x.tag) return falsch('tag', 'Welcher Tag war es?');
    if (art === 'laden' && x.wahl === 'anders' && x.tag > heute()) return falsch('tag', 'Dieser Tag kommt erst noch.');
    if (art === 'laden' && gezeigt && x.tag.slice(0, 7) !== gezeigt) return falsch('tag', 'Bitte einen Tag im ' + st.gezeigt_name + '.');
    const tag = {heute: heute(), gestern: iso(new Date(new Date(heute() + 'T12:00:00').getTime() - 86400000)), monat: monatTag(art === 'preis' ? abschnitt(p, n) : undefined), naechster: tage(y, m + 1, 1), ja: tage(y, m + 1, 0), nein: tage(y, m, 0), anders: x.tag}[x.wahl];
    const koerper = {laden: () => ({aktion: 'aufladung', anbieter: p, betrag: b, datum: tag, bestaetigt: x.doppelJa ? 'ja' : 'nein'}), ende: () => ({aktion: 'ende', anbieter: p, name: n, bis: tag}), erstpreis: () => ({aktion: 'erstpreis', anbieter: p, name: n, betrag: b, ab: ab ?? ''}),
      preis: () => wertAlt(k) === '' ? {aktion: 'erstpreis', anbieter: p, name: n, betrag: b, ab: st.anbieter.find(a => a.name === p).abos.find(a => a.name === n).ab ?? ''} : {aktion: 'preis', anbieter: p, name: n, betrag: b, ab: tag},
      neu: () => ({aktion: 'neu', anbieter: bp ? bp.name : x.name.trim(), name: bp ? (x.konto ?? kontoname(bp)).trim() : 'Abo', betrag: b, ab: tag, aufladbar: x.auflad ? 'ja' : 'nein'})}[art]();
    // Verschwindet die Stelle durch das Speichern, ist das hier die naechste sinnvolle.
    const weiter = {laden: () => knopf(K('laden', p, 'liste'), 'auf'), erstpreis: () => feld(K('preis', p, n), 'betrag'),
      neu: () => feld(K('preis', koerper.anbieter, koerper.name), 'betrag'), ende: () => knopf(k, 'weiter')}[art];
    senden(x.hochJa ? {...koerper, betrag_bestaetigt: 'ja'} : koerper, k, [feld(k, 'betrag'), knopf(k, 'auf'), ...(weiter ? [weiter()] : [])]);
  }
  function freigeben() {
    laeuft = false; unterwegs = null; schutz(); host.removeAttribute('aria-busy');
    // Ab hier stimmt NOCH nicht mehr; nicht jeder Ausgang meldet danach etwas Neues.
    const m = d.getElementById('ae-meldung');
    if (m.firstElementChild.textContent === NOCH) { m.hidden = true; d.getElementById('ae-ansage').textContent = ''; }
  }
  // laeuft bleibt waehrend des Lesens gesetzt: weder Takt noch Sichtbarwerden
  // brechen es ab, und nichts schreibt dazwischen. Ohne Stand bleibt ohneStand.
  async function nachlesen() {
    ohneStand = true;
    await laden();
    freigeben();
    return !ohneStand;
  }
  async function senden(koerper, k, ziel = [], nochmal = true, ruecktext = null) {
    const auftrag = JSON.stringify([k, koerper]);
    // Ist schon eine zweite Eingabe vorgemerkt, behaelt auch der Doppelklick deren Meldung.
    if (laeuft && auftrag === unterwegs) { melde(gebremst === null ? NOCH : NEUE_BLEIBT); return; }
    if (laeuft) { gebremst = k ?? ''; melde(NEUE_BLEIBT); return; }
    if (ohneStand) { melde(SPERRSATZ); return; }
    if (gesucht !== undefined) { melde(WECHSELT); return; }
    rueckfall = '';
    const gesendet = k ? e.get(k) : null, vor = formstand(gesendet);
    const ort = [...ziel]; ort.von = kennung(d.activeElement);
    if (gesendet) { delete gesendet.doppel; delete gesendet.hoch; gesendet.err = null; }
    laeuft = true; unterwegs = auftrag; schutz(); folge++; host.setAttribute('aria-busy', 'true');
    if (gesendet) male();
    // Erst lesen: Kommt keine Verbindung zustande, ist sicher nichts gesendet. Das
    // liefert zugleich das Merkmal eines inzwischen neu gestarteten Dienstes.
    let da = null, r = null; try { da = await ruf('/stand'); } catch (x) { /* unten gemeldet */ }
    if (da) {
      if (da.code === 200) { verbunden = true; st.merkmal = da.daten.merkmal; d.querySelector('.ae-aus')?.remove(); }
      try { r = await ruf('/eingabe', koerper); } catch (x) { /* unten verständlich gemeldet */ }
    }
    const art = !da ? 'kein_dienst' : !r ? 'unklar' : r.daten.art;
    const fehlerfeld = k && JSON.parse(k)[0] === 'ende' ? 'tag' : 'betrag';
    // Ein waehrend des Speicherns abgewiesenes Enter bleibt am Ende sichtbar: in der
    // Ergebnis-Meldung, bei Feldfehler und Rueckfrage allein. Jeder Ausgang verbraucht die Vormerkung.
    const vorgemerkt = () => { const liegt = gebremst !== null && (gebremst === '' || e.has(gebremst)); gebremst = null; return liegt; };
    const sag = (text, zeit) => {
      if (rueckfall) { text = text.replace(/\.$/, '') + '. ' + rueckfall; rueckfall = ''; }
      melde(vorgemerkt() ? text.replace(/\.$/, '') + '. ' + ZWEITE : text, zeit);
    };
    const feldfehler = text => { const y = k ? e.get(k) : null; if (y) { delete y.doppel; y.err = {feld: fehlerfeld, text}; } };
    if (art === 'kein_dienst') {
      freigeben();
      const text = 'Nicht gespeichert, das Eingabe-Programm läuft gerade nicht';
      getrennt('Eintragen geht gerade nicht, das Eingabe-Programm antwortet nicht. Was Du siehst, ist der letzte Stand.');
      feldfehler(text); male(); sag(text); return;
    }
    if (art === 'unklar') {
      const text = 'Unklar, ob gespeichert, bitte unter Letzte Eingaben nachsehen';
      verlaufAuf = true; feldfehler(text);
      await nachlesen(); male(); sag(text); return;
    }
    let gelesen = false;
    // Gespeichert ohne neuen Stand: der alte darf weder stehen bleiben noch beschrieben werden.
    if (art === 'merkmal' || art === 'monat' || (r.code === 200 && !r.daten.stand)) gelesen = await nachlesen(); else freigeben();
    const x = k ? e.get(k) : null, unveraendert = x === gesendet && formstand(x) === vor;
    if (r.code === 200) {
      const zurueck = koerper.aktion === 'zuruecknehmen';
      // Auch das Nachlesen scheiterte: Das Abgeschickte bleibt stehen, der Rest ist letzter Stand.
      const ohneAnzeige = !r.daten.stand && !gelesen;
      if (k && unveraendert) { if (ohneAnzeige) Object.assign(x, {gespeichert: true, geaendert: false}); else e.delete(k); }
      if (!zurueck) letztesZiel = ziel;
      const g = r.daten.gespeichert;
      // Ruecknahme und Absage nennen sich selbst, ohne „Gespeichert:“ davor.
      const eigen = g && (zurueck || (['ende', 'absagen'].includes(koerper.aktion) && g.text.startsWith('Abgesagt: ')));
      if (ohneAnzeige) {
        const satz = g ? (eigen ? g.text : 'Gespeichert: ' + g.text) : 'Gespeichert';
        nachher = {satz: satz.replace(/\.$/, '')}; schutz();
      }
      rechenwegAlt();
      if (r.daten.stand) uebernehmen({...r.daten.stand, merkmal: st.merkmal}, unveraendert ? ort : undefined); else male(unveraendert ? ort : undefined);
      // Die Ruecknahme einer Ruecknahme benennt der Dienst selbst („Wiederhergestellt: …“).
      const selbst = !ruecktext || /^(Zurückgenommen|Wiederhergestellt): /.test(ruecktext);
      const text = r.daten.art === 'anzeige' ? r.daten.meldung : zurueck ? (selbst ? r.daten.meldung : 'Zurückgenommen: ' + ruecktext) : g ? (eigen ? g.text : 'Gespeichert: ' + g.text) : r.daten.meldung;
      sag(text, zurueck ? null : g?.zeit); schutz(); return;
    }
    if (art === 'merkmal' && nochmal) { if (gelesen && unveraendert) return senden(koerper, k, ziel, false, ruecktext); sag(r.daten.meldung); return; }
    if (art === 'monat') { sag(r.daten.meldung); return; }
    if ((r.daten.art === 'doppelt' || r.daten.art === 'hoch') && x && unveraendert) {
      d.getElementById('ae-meldung').hidden = true;
      if (r.daten.art === 'hoch') x.hoch = r.daten.meldung;
      else {
        const gestern = iso(new Date(new Date(heute() + 'T12:00:00').getTime() - 86400000));
        const wann = koerper.datum === heute() ? 'heute' : koerper.datum === gestern ? 'gestern' : 'am ' + tagText(koerper.datum);
        x.doppel = geld(Number(koerper.betrag.replace(',', '.'))) + ' für ' + koerper.anbieter + ' ' + wann + ' stehen schon da. Noch einmal gezahlt?';
      }
      const frage = [a => a.dataset.act === 'zu' && a.dataset.k === k]; frage.von = ort.von;
      male(frage); if (vorgemerkt()) melde(ZWEITE); return;
    }
    if (x && unveraendert) {
      delete x.doppel; x.err = {feld: fehlerfeld, text: r.daten.meldung};
      const stelle = [feld(k, fehlerfeld), knopf(k, 'sichern')]; stelle.von = ort.von;
      male(stelle); if (vorgemerkt()) melde(ZWEITE);
    } else sag(r.daten.meldung);
  }
  let begonnen = false;
  const versuch = () => { if (!begonnen && d.querySelector('.rk-seite')) { begonnen = true; laden(); } };
  new MutationObserver(versuch).observe(wurzel, {childList: true, subtree: true}); versuch();
  // Takt und Sichtbarwerden brechen weder Speichern noch Monatswechsel ab.
  const takt = () => { if (!d.hidden && begonnen && !laeuft && gesucht === undefined) laden(); };
  d.addEventListener('visibilitychange', takt);
  setInterval(takt, 60000);
})();
