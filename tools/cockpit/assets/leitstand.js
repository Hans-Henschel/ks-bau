/* SYS-COCKPIT-01 W18 E2: Seite /leitstand. Nur Ansicht: kein Netzaufruf, kein Schreibweg.
 * Daten stehen als Text im Attribut data-daten der Wurzel #leitstand (glance.yml).
 * Ticket-Texte nur als Textknoten. Auf jeder anderen Seite tut das Skript nichts.
 */
(function () {
  'use strict';
  const d = document;
  const ISSUE = 'https://github.com/Hans-Henschel/kalter-stern/issues/';
  // Rechenweg des gewählten Entwurfs: direkt 1, am Rand 0,4; sechs vordere Karten.
  const RAND = 0.4, KARTEN = 6;
  // Entwurf: ohne Gewichte stehen zehn Initiativen unter „Dahinter“, der Rest unter „Ruhiger“.
  const DAHINTER = 10;
  // Neun gleitende Wochen wie die Wochenbalken; das Tagesbild nennt seinen Zeitraum.
  const BILD_TAGE = 63;
  // Bestehende Warnschwelle des Cockpits für einen alten Datenstand (15 min).
  const ALT_MS = 15 * 60 * 1000;
  const MERKER = 'leitstand-regler', ANSICHT = 'leitstand-ansicht', MERKER_AB = 'leitstand-abnahme';
  // W18 E4: Zustände der Abnahme-Seite; der Link auf eine Datei wird nur hier fest gebaut.
  const ZUSTAENDE = ['neu', 'offen', 'abgenommen', 'geparkt'];
  const ZUSTAND_PILL = {neu: 'ok', offen: 'info', abgenommen: 'mute', geparkt: 'mute'};
  const ABNAHME_DATEI = 'https://github.com/Hans-Henschel/kalter-stern/blob/abnahme/';
  const WTAG = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
  const ORDER = {w: 0, l: 1, o: 2, p: 3, d: 4};
  const WORT = {w: 'wartet auf Hans', l: 'läuft', o: 'offen', p: 'geparkt', d: 'geschlossen'};
  const PILL = {w: 'warn', l: 'info', o: 'mute', p: 'mute', d: 'ok'};
  let z = null;

  // ------------------------------------------------------------ Helfer
  const low = s => (s || '').toLocaleLowerCase('de');
  const pl = (n, ein, mehr) => n + ' ' + (n === 1 ? ein : mehr);
  const dm = s => s ? s.slice(8, 10) + '.' + s.slice(5, 7) + '.' : '–';
  // Nur für UTC-Zeitstempel (angelegt, geändert); reine Tagesfelder gehen direkt durch dm().
  const BERLIN_TAG = new Intl.DateTimeFormat('de-DE', {timeZone: 'Europe/Berlin', day: '2-digit', month: '2-digit'});
  const dmBerlin = s => s ? BERLIN_TAG.format(new Date(s)) : '–';
  const tagZahl = s => Date.parse(s.slice(0, 10) + 'T00:00:00Z');
  const stufe = n => !n ? 0 : n < 3 ? 1 : n < 6 ? 2 : n < 12 ? 3 : 4;
  const summe = (liste, f) => liste.reduce((s, x) => s + f(x), 0);

  function element(tag, attrs, ...kinder) {
    const e = d.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : v);
    }
    for (const kind of kinder.flat()) {
      if (kind !== null && kind !== undefined && kind !== false) e.append(kind);
    }
    return e;
  }

  function sv(tag, attrs, ...kinder) {
    const e = d.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    e.append(...kinder);
    return e;
  }

  // Browser-Speicher ist eine Systemgrenze (Muster aus cockpit.js): Fehler sichtbar, nie still.
  function speicherFehler(e) {
    console.error('Leitstand: Ansicht nicht speicherbar', e);
    const n = d.getElementById('ls-speicherfehler');
    if (n) { n.hidden = false; n.textContent = 'Ansicht nicht dauerhaft speicherbar: ' + e.message; }
  }

  function lesen(art, key) {
    try { return JSON.parse(window[art].getItem(key)); }
    catch (e) { speicherFehler(e); return null; }
  }

  function schreiben(art, key, wert) {
    try { window[art].setItem(key, JSON.stringify(wert)); }
    catch (e) { speicherFehler(e); }
  }

  // Merker kommen aus dem Browser-Speicher (Systemgrenze): eine unerwartete Form wird verworfen.
  const objekt = x => x !== null && typeof x === 'object';
  const reglerForm = m => objekt(m) && objekt(m.w) && Array.isArray(m.frei) && m.frei.every(f =>
    objekt(f) && typeof f.name === 'string' && f.name.trim() !== '' && Number.isFinite(f.val));
  const ansichtForm = s => objekt(s) && typeof s.eingabe === 'string' && typeof s.fokus === 'string' &&
    typeof s.rest === 'boolean' && typeof s.hinweise === 'boolean' && (s.offen === null || Number.isInteger(s.offen)) &&
    Array.isArray(s.pfad) && Array.isArray(s.cursor) && Number.isFinite(s.scroll) && Number.isFinite(s.scrollVor) &&
    // W18 E4: ältere Merker haben die zwei Felder nicht.
    (s.auf === undefined || (Array.isArray(s.auf) && s.auf.every(a => typeof a === 'string'))) &&
    (s.suche === undefined || (objekt(s.suche) && Object.values(s.suche).every(a => typeof a === 'string')));
  const filterForm = f => objekt(f) && (f.o === 'bereich' || f.o === 'neueste') && Array.isArray(f.aus) &&
    f.aus.every(a => ZUSTAENDE.includes(a)) && typeof f.teils === 'boolean' && typeof f.w === 'boolean';
  const verlaufForm = s => objekt(s) && (s.offen === null || Number.isInteger(s.offen)) &&
    Array.isArray(s.pfad) && s.pfad.every(Number.isInteger);

  function merkerLesen(art, key, form) {
    const m = lesen(art, key);
    if (m === null || form(m)) return m;
    console.warn('Leitstand: Merker mit unerwarteter Form verworfen', key);
    return null;
  }

  // ------------------------------------------------------------ Regler und Reihenfolge
  const vorgabe = () => z.D.schwerpunkte.map(s => ({name: s.name, val: s.gewicht, frei: false}));
  // Vorgabe-Gewichte als Basis: ändert sich die Datei, gelten die neuen Vorgaben.
  const basis = () => JSON.stringify(z.D.schwerpunkte.map(s => [s.name, s.gewicht]));

  function reglerLaden() {
    z.regler = vorgabe();
    const m = merkerLesen('localStorage', MERKER, reglerForm);
    if (!m || m.basis !== basis()) return;
    for (const r of z.regler) if (typeof m.w[r.name] === 'number') r.val = m.w[r.name];
    for (const f of m.frei) z.regler.push({name: f.name, val: f.val, frei: true});
  }

  function merken() {
    schreiben('localStorage', MERKER, {basis: basis(),
      w: Object.fromEntries(z.regler.filter(r => !r.frei).map(r => [r.name, r.val])),
      frei: z.regler.filter(r => r.frei).map(r => ({name: r.name, val: r.val}))});
  }

  function treffer(i, r) {
    if (!r.frei) return i.fokus[r.name] === 'direkt' ? 1 : i.fokus[r.name] === 'rand' ? RAND : 0;
    const q = low(r.name), n = i.unter.filter(u => low(u.titel).includes(q)).length;
    return Math.max(low(i.titel).includes(q) ? 1 : 0, low(i.text).includes(q) ? 0.6 : 0,
      n ? Math.min(1, 0.3 + 0.1 * n) : 0);
  }

  const aktiv = () => z.regler.filter(r => r.val > 0);
  const woerter = () => aktiv().filter(r => r.frei).map(r => low(r.name));
  const prio = i => ({d1: 0, d2: 1, d3: 2})[i.dringlichkeit] ?? 3;
  const bewegung = (a, b) => b.geschlossen7 - a.geschlossen7 || b.geaendert.localeCompare(a.geaendert) ||
    prio(a) - prio(b) || b.fertig - a.fertig || a.nr - b.nr;

  // Ob eine Initiative einzahlt, sagt der Treffer, nie die Summe: gebrochene Gewichte ergeben beliebig kleine Werte.
  const zahltEin = i => aktiv().some(r => treffer(i, r) > 0);

  function rechnen() {
    const a = aktiv();
    // Nur Gleitkomma-Rauschen glätten, damit Gleichstand Gleichstand bleibt.
    z.sc = new Map(z.D.initiativen.map(i => [i.nr, Math.round(summe(a, r => r.val * treffer(i, r)) * 1e6) / 1e6]));
    z.ord = [...z.D.initiativen].sort((x, y) => z.sc.get(y.nr) - z.sc.get(x.nr) || bewegung(x, y));
  }

  // ------------------------------------------------------------ Bausteine
  function markiert(text) {
    const f = d.createDocumentFragment(), qs = woerter(), l = low(text);
    let p = 0;
    while (p < text.length) {
      let best = -1, lang = 0;
      for (const q of qs) {
        const k = l.indexOf(q, p);
        if (k >= 0 && (best < 0 || k < best)) { best = k; lang = q.length; }
      }
      if (best < 0) { f.append(text.slice(p)); break; }
      f.append(text.slice(p, best), element('mark', null, text.slice(best, best + lang)));
      p = best + lang;
    }
    return f;
  }

  const ticket = nr => element('a', {class: 'tk', href: ISSUE + nr, target: '_blank', rel: 'noopener'}, '#' + nr + ' ↗');

  function status(u) {
    if (u.zu) return 'd';
    if (z.D.wartet && z.D.wartet.alle[u.nr]) return 'w';
    return u.geparkt ? 'p' : u.laeuft ? 'l' : 'o';
  }

  // Ist „wartet“ unbekannt, kann jedes offene Ticket warten: das steht neben dem bekannten Zustand.
  const UNBEKANNT = 'wartet: unbekannt';
  const unklar = u => !z.D.wartet && !u.zu;

  function zellen(i) {
    const liste = [...i.unter].sort((a, b) => ORDER[status(a)] - ORDER[status(b)]);
    return element('div', {class: 'zellen', role: 'img', 'aria-label': Object.keys(WORT).map(k =>
      k === 'w' && !z.D.wartet ? UNBEKANNT : liste.filter(u => status(u) === k).length + ' ' + WORT[k]).join(', ')},
    liste.map(u => element('span', {class: 'z ' + status(u) + (woerter().some(q => low(u.titel).includes(q)) ? ' f' : ''),
      title: '#' + u.nr + ' · ' + WORT[status(u)] + (unklar(u) ? ' · ' + UNBEKANNT : '')})));
  }

  function marken(i) {
    const out = [];
    for (const r of aktiv()) {
      if (!treffer(i, r)) continue;
      if (r.frei) { out.push(element('span', {class: 'pill info', title: 'eigenes Suchwort'}, '„' + r.name + '“')); continue; }
      const direkt = i.fokus[r.name] === 'direkt';
      out.push(element('span', {class: 'pill ' + (direkt ? 'info' : 'mute'), title: direkt ? 'zahlt direkt ein' : 'zahlt am Rand ein'},
        r.name + (direkt ? '' : ' · Rand')));
    }
    return out;
  }

  const wartet = i => (i.wf || 0) + (i.wm || 0);

  function wartPillen(i, kurz) {
    if (i.wf === null || i.wm === null) {
      return element('span', {class: 'wp'}, element('span', {class: 'pill bad', 'data-wartet': 'unbekannt', title: z.D.wartet_grund},
        kurz ? 'unbekannt' : 'wartet: unbekannt'));
    }
    return element('span', {class: 'wp'},
      i.wf ? element('span', {class: 'pill warn', 'data-wf': i.wf, title: pl(i.wf, 'Ticket', 'Tickets') + ' mit offener Frage'},
        i.wf + (kurz ? ' Frage' : ' Frage offen')) : null,
      i.wm ? element('span', {class: 'pill marke', 'data-wm': i.wm, title: pl(i.wm, 'Ticket', 'Tickets') + ': nur Marke, keine Frage'},
        i.wm + (kurz ? ' Marke' : ' nur Marke')) : null);
  }

  function gearbeitet(i) {
    const max = Math.max(1, ...i.wochen9.map(w => w.n));
    const bild = sv('svg', {viewBox: '0 0 90 38', preserveAspectRatio: 'none', role: 'img',
      'aria-label': 'Tickets je Woche: ' + i.wochen9.map(w => w.n).join(', ')});
    i.wochen9.forEach((w, k) => {
      const h = w.n ? Math.max(3, w.n / max * 36) : 1;
      bild.append(sv('g', {'data-woche': w.von, 'data-n': w.n},
        sv('title', {}, dm(w.von) + ' bis ' + dm(w.bis) + ': ' + pl(w.n, 'Ticket', 'Tickets')),
        sv('rect', {x: k * 10, y: 0, width: 10, height: 38, fill: 'transparent'}),
        sv('rect', {x: k * 10 + 1, y: 38 - h, width: 8, height: h, fill: k === i.wochen9.length - 1 ? 'var(--info)' : 'var(--dash)'})));
    });
    return element('div', {class: 'gw'},
      element('div', null, element('h3', null, 'gearbeitet · 7 Tage'),
        element('div', {class: 't7'}, i.tage7.map(t => {
          const wt = WTAG[new Date(tagZahl(t.d)).getUTCDay()];
          return element('span', {title: wt + ' ' + dm(t.d) + ': ' + pl(t.n, 'Ticket', 'Tickets') + (t.n ? ' · ' + t.nrs.map(n => '#' + n).join(', ') : '')},
            wt, element('span', null, t.d.slice(8, 10) + '.'), element('b', {class: 'h' + stufe(t.n), 'data-tag': t.d}, String(t.n)));
        }))),
      element('div', {class: 'w9'}, element('h3', null, '9 Wochen'), bild,
        element('div', {class: 'von'}, element('span', null, dm(i.wochen9[0]?.von)),
          element('span', null, 'jetzt: ' + (i.wochen9.at(-1)?.n ?? '–')))));
  }

  // ------------------------------------------------------------ Übersicht
  function karte(i, platz) {
    return element('article', {id: 'ls-k-' + i.nr, class: 'panel karte', 'data-nr': i.nr, tabindex: 0,
      'aria-label': 'Details #' + i.nr + ' ' + i.titel},
    element('div', {class: 'ph'}, element('span', {class: 'nr', title: 'Platz'}, String(platz)), ticket(i.nr),
      element('span', {class: 'r'}, wartPillen(i))),
    element('div', {class: 'kb'},
      element('div', {class: 'titelz', title: i.titel}, markiert(i.titel)),
      element('div', {class: 'pills'}, marken(i)),
      element('div', {class: 'zahl'}, element('b', null, i.gesamt ? String(i.fertig) : '–'),
        element('span', null, i.gesamt ? 'von ' + i.gesamt + ' Unter-Tickets geschlossen · ' + i.geschlossen7 + ' in 7 Tagen'
          : 'noch keine Unter-Tickets')),
      i.unter.length ? zellen(i) : null,
      gearbeitet(i),
      element('span', {class: 'mehr'}, 'mehr → Detail')));
  }

  function balken(i) {
    if (!i.unter.length) return element('span', {class: 'muted'}, '–');
    const teile = ['d', 'l', 'w', 'o', 'p'].map(k => [k, i.unter.filter(u => status(u) === k).length]).filter(t => t[1]);
    return element('div', {class: 'stack', title: [...teile.map(([k, n]) => n + ' ' + WORT[k]), z.D.wartet ? null : UNBEKANNT]
      .filter(Boolean).join(', ')},
      teile.map(([k, n]) => element('i', {class: k, style: 'flex:' + n})));
  }

  function tabelle(liste, ab) {
    const breit = matchMedia('(min-width:700px)').matches;
    const spalten = breit ? [['Platz', '52px'], ['Ticket', '74px'], ['Titel', ''], ['Schwerpunkt', '23%'], ['Unter-Tickets', '120px'], ['Geschlossen', '92px'], ['Wartet', '150px']]
      : [['Platz', '42px'], ['Ticket', '66px'], ['Titel', ''], ['Zu', '44px'], ['Wartet', '84px']];
    return element('table', {class: 'tbl'},
      element('colgroup', null, spalten.map(([, w]) => element('col', w ? {style: 'width:' + w} : null))),
      element('thead', null, element('tr', null, spalten.map(([t]) =>
        element('th', t === 'Geschlossen' || t === 'Zu' || t === 'Wartet' ? {class: 're'} : null, t)))),
      element('tbody', null, liste.map((i, k) => element('tr', {id: 'ls-z-' + i.nr, class: 'klick', 'data-nr': i.nr},
        element('td', {class: 'muted'}, String(ab + k)), element('td', null, ticket(i.nr)),
        element('td', null,
          element('button', {type: 'button', 'data-ls': 'zeile', 'data-nr': i.nr, title: i.titel}, markiert(i.titel))),
        breit ? element('td', null, element('div', {class: 'pills'}, marken(i))) : null,
        breit ? element('td', null, balken(i)) : null,
        element('td', {class: 're'}, i.gesamt ? i.fertig + '/' + i.gesamt : '–'),
        element('td', {class: 're'}, i.wf === null || wartet(i) ? wartPillen(i, true) : element('span', {class: 'muted'}, '–'))))));
  }

  function links() {
    const a = aktiv().length, hits = a ? z.ord.filter(zahltEin) : z.ord;
    const vorn = hits.slice(0, KARTEN), auch = a ? hits.slice(KARTEN) : hits.slice(KARTEN, KARTEN + DAHINTER);
    const rest = a ? z.ord.filter(i => !zahltEin(i)) : hits.slice(KARTEN + DAHINTER);
    return element('div', {class: 'spalte'},
      element('section', {class: 'ber', 'aria-label': 'Vorn'},
        element('div', {class: 'bk'}, element('h2', null, element('span', {class: 'nr'}, '2'), a ? 'Vorn · stärkstes Gewicht' : 'Vorn · meiste Bewegung'),
          element('span', {class: 'muted'}, a ? '' : z.regler.length ? 'alle Regler stehen auf 0' : 'ohne Schwerpunkte')),
        vorn.length ? element('div', {class: 'karten'}, vorn.map((i, k) => karte(i, k + 1))) : element('div', {class: 'leer'}, 'Keine Initiative passt zu dieser Mischung.'),
        element('div', {class: 'legende'}, ['d', 'l', 'w', 'o', 'p'].map(k => element('span', null, element('i', {class: 'z ' + k}), WORT[k])),
          element('span', null, '1 Kästchen = 1 Unter-Ticket'))),
      auch.length ? element('section', {class: 'panel', 'aria-label': 'Zahlt auch ein'},
        element('div', {class: 'ph'}, element('span', {class: 'nr'}, '3'), element('h2', null, a ? 'Zahlt auch ein' : 'Dahinter'),
          element('span', {class: 'r muted'}, pl(auch.length, 'Initiative', 'Initiativen'))),
        tabelle(auch, vorn.length + 1)) : null,
      rest.length ? element('details', {id: 'ls-rest', class: 'panel', open: z.restOffen},
        element('summary', {class: 'ph'}, element('h2', null, a ? 'Zahlt auf keinen Schwerpunkt ein' : 'Ruhiger'),
          element('span', {class: 'r muted'}, pl(rest.length, 'Initiative', 'Initiativen'))),
        tabelle(rest, vorn.length + auch.length + 1)) : null);
  }

  function wartetKasten() {
    const w = z.D.wartet, kopf = element('div', {class: 'ph'}, element('h2', null, 'Wartet auf Hans'), element('span', {class: 'r muted'}, 'Schwerpunkte'));
    const weiter = element('a', {class: 'mehr', href: '/uebersicht'}, 'mehr → Hans-Übersicht');
    if (!w) {
      return element('section', {class: 'panel', 'aria-label': 'Wartet auf Hans'}, kopf,
        element('div', {class: 'gross'}, element('b', {'data-wartet': 'unbekannt'}, 'unbekannt'), element('span', null, z.D.wartet_grund || '')),
        element('div', {class: 'fuss'}, weiter));
    }
    const a = aktiv().length;
    const vorn = a ? z.ord.filter(i => wartet(i) && zahltEin(i))
      .sort((x, y) => z.sc.get(y.nr) - z.sc.get(x.nr) || y.wf - x.wf || prio(x) - prio(y)) : [];
    const f = summe(vorn, i => i.wf), m = summe(vorn, i => i.wm);
    return element('section', {class: 'panel', 'aria-label': 'Wartet auf Hans'}, kopf,
      element('div', {class: 'gross'}, element('b', null, String(f)),
        element('span', null, 'Frage offen · dazu ' + m + ' nur Marke, keine Frage · in ' + pl(vorn.length, 'Initiative', 'Initiativen') + ' der Schwerpunkte')),
      vorn.length ? element('div', {class: 'liste', tabindex: 0}, vorn.map(i => {
        const selbst = w.alle[i.nr];
        const uf = i.wf - (selbst === 'frage' ? 1 : 0), um = i.wm - (selbst === 'marke' ? 1 : 0);
        const text = [selbst ? 'Initiative: ' + (selbst === 'frage' ? 'Frage offen' : 'nur Marke') : null,
          uf || um ? 'darunter: ' + [uf ? uf + ' Frage offen' : null, um ? um + ' nur Marke' : null].filter(Boolean).join(' · ') : null];
        return element('button', {type: 'button', class: 'li', 'data-ls': 'liste', 'data-nr': i.nr, title: i.titel},
          element('span', null, element('span', {class: 'muted'}, '#' + i.nr), element('span', {class: 't'}, markiert(i.titel))),
          element('small', null, text.filter(Boolean).join(' — ')));
      })) : element('div', {class: 'leer'}, a ? 'In den Schwerpunkten wartet nichts.' : 'Kein Schwerpunkt gewählt.'),
      element('div', {class: 'zeile'}, 'andere Initiativen: ' + (w.frage - f - w.aussen_frage) + ' Frage offen · ' + (w.marke - m - w.aussen_marke) + ' nur Marke'),
      element('div', {class: 'zeile'}, 'außerhalb der ' + z.D.initiativen.length + ' Initiativen: ',
        element('span', {'data-aussen-frage': w.aussen_frage}, w.aussen_frage + ' Frage offen'), ' · ',
        element('span', {'data-aussen-marke': w.aussen_marke}, w.aussen_marke + ' nur Marke')),
      element('div', {class: 'fuss'}, element('span', {'data-wartet-summe': w.anzahl}, 'zusammen ' + pl(w.anzahl, 'wartendes Ticket', 'wartende Tickets')), weiter));
  }

  function tagesBild(werte, label) {
    const max = Math.max(1, ...werte.map(x => x.f + x.r));
    const bild = sv('svg', {viewBox: '0 0 ' + werte.length * 6 + ' 54', preserveAspectRatio: 'none', role: 'img', 'aria-label': label});
    werte.forEach((x, k) => {
      const g = sv('g', {}, sv('title', {}, dm(x.d) + ': ' + (x.f + x.r) + ' geschlossen'),
        sv('rect', {x: k * 6, y: 0, width: 5, height: 54, fill: 'transparent'}));
      const hf = x.f ? Math.max(2, x.f / max * 52) : 0, hr = x.r ? Math.max(2, x.r / max * 52) : 0;
      if (hf) g.append(sv('rect', {x: k * 6, y: 54 - hf, width: 4.5, height: hf, fill: 'var(--info)'}));
      if (hr) g.append(sv('rect', {x: k * 6, y: 54 - hf - hr, width: 4.5, height: hr, fill: 'var(--dash)'}));
      bild.append(g);
    });
    return bild;
  }

  function bildTage() {
    const ende = tagZahl(z.D.stand_tag);
    return Array.from({length: BILD_TAGE}, (_, k) => new Date(ende - (BILD_TAGE - 1 - k) * 86400000).toISOString().slice(0, 10));
  }

  function arbeit() {
    const alle = z.D.initiativen, a = aktiv().length, tage = bildTage();
    const rows = z.regler.filter(r => !r.frei).map(r => {
      const l = alle.filter(i => i.fokus[r.name]);
      return {r, o: summe(l, i => i.gesamt - i.fertig), g: summe(l, i => i.geschlossen7),
        f: z.D.wartet ? summe(l, i => i.wf) : null, m: z.D.wartet ? summe(l, i => i.wm) : null};
    });
    const max = Math.max(1, ...rows.map(x => x.g));
    const werte = tage.map(tag => {
      let f = 0, r = 0;
      for (const i of alle) {
        const n = i.unter.filter(u => u.zu && u.zu_am === tag).length;
        if (zahltEin(i)) f += n; else r += n;
      }
      return {d: tag, f, r};
    });
    return element('section', {class: 'panel arbeit', 'aria-label': 'Wohin die Arbeit fließt'},
      element('div', {class: 'ph'}, element('h2', null, 'Wohin die Arbeit fließt')),
      rows.length ? element('table', {class: 'tbl'},
        element('colgroup', null, element('col'), element('col', {style: 'width:46px'}), element('col', {style: 'width:92px'}), element('col', {style: 'width:66px'})),
        element('thead', null, element('tr', null, element('th', null, 'Schwerpunkt'), element('th', {class: 're'}, 'offen'),
          element('th', {title: 'in 7 Tagen geschlossene Unter-Tickets'}, 'zu · 7 T'), element('th', {class: 're', title: 'Frage offen + nur Marke, keine Frage'}, 'wartet'))),
        element('tbody', null, rows.map(x => element('tr', null,
          element('td', {class: x.r.val ? null : 'muted', title: x.r.name}, x.r.name), element('td', {class: 're'}, String(x.o)),
          element('td', null, element('span', {class: 'bar', style: 'width:' + Math.round(x.g / max * 44) + 'px'}), String(x.g)),
          x.f === null ? element('td', {class: 're', title: z.D.wartet_grund}, '?')
            : element('td', {class: 're', title: x.f + ' Frage offen · ' + x.m + ' nur Marke, keine Frage'}, String(x.f), element('span', {class: 'muted'}, ' + ' + x.m))))))
        : element('div', {class: 'leer'}, 'Keine Schwerpunkte in den Daten.'),
      element('div', {class: 'tage'}, 'Geschlossene Unter-Tickets je Tag, ' + dm(tage[0]) + ' bis ' + dm(tage.at(-1)) +
        (a ? ' · blau: in den Schwerpunkten' : '') + ' · Spalte wartet: Frage offen + nur Marke',
      tagesBild(werte, 'Geschlossene Unter-Tickets je Tag')));
  }

  // ------------------------------------------------------------ Detail
  function verbindungen(i) {
    const da = new Map(z.D.initiativen.map(x => [x.nr, x]));
    const rel = i.blockiert_von.map(nr => ['wird blockiert von', nr]);
    for (const x of z.D.initiativen) {
      if (x.blockiert_von.includes(i.nr)) rel.push(['blockiert', x.nr]);
      if (x.eltern === i.nr) rel.push(['Kind-Initiative', x.nr]);
    }
    if (i.eltern !== null) rel.push(['Eltern-Ticket', i.eltern]);
    return element('section', {class: 'panel'},
      element('div', {class: 'ph'}, element('h2', null, 'Verbindungen'), element('span', {class: 'r muted'}, String(rel.length))),
      rel.length ? rel.map(([art, nr]) => da.has(nr)
        ? element('button', {type: 'button', class: 'li', 'data-ls': 'verbindung', 'data-nr': nr, title: da.get(nr).titel},
          element('span', null, element('span', {class: 'muted'}, '#' + nr), element('span', {class: 't'}, da.get(nr).titel)),
          element('small', null, art))
        : element('div', {class: 'zeile'}, art + ' · ', ticket(nr)))
        : element('div', {class: 'leer'}, 'Keine Verbindung im Datenstand.'));
  }

  function unterListe(titel, unter, leer) {
    return element('section', {class: 'panel'},
      element('div', {class: 'ph'}, element('h2', null, titel), element('span', {class: 'r muted'}, String(unter.length))),
      unter.length ? element('table', {class: 'tbl'},
        element('colgroup', null, element('col', {style: 'width:76px'}), element('col'), element('col', {style: 'width:112px'}), element('col', {style: 'width:56px'})),
        element('thead', null, element('tr', null, ['Ticket', 'Titel', 'Stand', 'zu am'].map(t => element('th', null, t)))),
        element('tbody', null, unter.map(u => {
          const s = status(u);
          return element('tr', null, element('td', null, ticket(u.nr)), element('td', {class: 'um'}, markiert(u.titel)),
            element('td', {class: 'stand'}, element('span', {class: 'pill ' + PILL[s]}, s === 'w' ? (z.D.wartet.alle[u.nr] === 'frage' ? 'Frage offen' : 'nur Marke') : WORT[s]),
              unklar(u) ? element('small', null, UNBEKANNT) : null),
            element('td', {class: 'muted'}, u.zu ? dm(u.zu_am) : ''));
        }))) : element('div', {class: 'leer'}, leer));
  }

  // ------------------------------------------------------------ Abnahme-Seite (W18 E4)
  const teils = r => r.ziel.startsWith('teils');
  // Die Zeiten der Seite sind Europe/Berlin (Form-Vertrag): direkt aus dem Text, ohne Umrechnung.
  const standKurz = s => dm(s) + ' ' + s.slice(11, 16);

  // Ohne lesbare Abnahme-Seite: warum, und wo nachsehen.
  function abnahmeHinweis(i) {
    const a = i.abnahme;
    const zumTicket = element('a', {href: ISSUE + i.nr, target: '_blank', rel: 'noopener'}, 'Ticket #' + i.nr + ' auf GitHub öffnen ↗');
    if (a === null) return element('p', {class: 'abnahme'}, 'Für diese Initiative gibt es noch keine Abnahme-Seite. ', zumTicket);
    // Eine Hülle von vor E4 (Quelle ausgefallen oder noch nicht neu gesammelt) kennt das Feld nicht.
    if (a === undefined) return element('p', {class: 'abnahme'}, 'Abnahme-Seite: unbekannt, der Datenstand kennt sie noch nicht. ', zumTicket);
    return element('p', {class: 'abnahme ks-fehler'}, 'Die Abnahme-Seite ist nicht lesbar: ' + a.fehler + ' ',
      element('a', {href: ABNAHME_DATEI + i.nr + '.md', target: '_blank', rel: 'noopener'}, 'Datei ansehen ↗'));
  }

  function kennzahlen(zeilen) {
    const w = z.D.wartet;
    return element('div', {class: 'kz'}, [
      [zeilen.length, 'Tickets'], [zeilen.filter(r => r.zustand === 'neu').length, 'neu'],
      [zeilen.filter(r => r.zustand === 'abgenommen').length, 'abgenommen'],
      [w ? zeilen.filter(r => w.alle[r.nr]).length : 'unbekannt', 'warten auf Dich'],
      [zeilen.filter(teils).length, 'Ziel nur teils']]
      .map(([v, t]) => element('div', null, element('b', null, String(v)), element('span', null, t))));
  }

  // Ticket-Text nur als Textknoten; die Blöcke kommen aus der Quelle, nie als HTML.
  function block(k) {
    const teile = k.teile.map(t => t.art === 'fett' ? element('b', null, t.text) : t.art === 'code' ? element('code', null, t.text) : t.text);
    return element({titel: 'h4', code: 'pre', zitat: 'blockquote'}[k.art] || 'p', {class: 'b-' + k.art},
      Number.isInteger(k.nummer) ? k.nummer + '. ' : null, teile);
  }

  function bilanzText(r) {
    const b = r.bilanz;
    // Verlinkt wird der Herkunfts-Link nur, wenn er mit der festen Adresse dieses Tickets beginnt.
    const echt = b.url === ISSUE + r.nr || b.url.startsWith(ISSUE + r.nr + '#');
    return element('div', {class: 'orig'},
      element('p', {class: 'muted'}, 'Bilanz aus dem Ticket, ' + b.zeit + ' · ',
        echt ? element('a', {href: b.url, target: '_blank', rel: 'noopener'}, 'zum Original ↗') : 'Herkunft nicht verlinkt: ' + b.url),
      b.wort ? element('p', {class: 'wort'}, b.wort) : null,
      b.bloecke.map(block));
  }

  function abnahmeZeile(i, r) {
    const auf = Boolean(r.bilanz) && z.auf.has(i.nr + ':' + r.nr);
    const zeile = element('tr', {id: 'ls-a-' + r.nr, class: r.bilanz ? 'klick' : null, 'data-bil': r.bilanz ? r.nr : null,
      tabindex: r.bilanz ? 0 : null, 'aria-expanded': r.bilanz ? String(auf) : null},
    element('td', {class: 'a-z'}, element('span', {class: 'pill ' + ZUSTAND_PILL[r.zustand] + (r.zustand === 'geparkt' ? ' geparkt' : '')}, r.zustand)),
    element('td', {class: 'a-t'}, element('span', {class: 'pf', 'aria-hidden': 'true'}, r.bilanz ? (auf ? '▾' : '▸') : ''),
      ticket(r.nr), ' ' + r.titel),
    element('td', {class: 'a-s' + (z.D.wartet?.alle[r.nr] ? ' warte' : '')}, r.satz),
    element('td', {class: 'a-g' + (teils(r) ? ' warte' : r.ziel === 'ja' ? '' : ' muted')}, r.ziel),
    element('td', {class: 'a-d'}, standKurz(r.zeit)));
    return auf ? [zeile, element('tr', {id: 'ls-b-' + r.nr, class: 'bil'}, element('td', {colspan: 5}, bilanzText(r)))] : [zeile];
  }

  function abnahmeTafel(i) {
    const s = z.ab, w = z.D.wartet, bereiche = i.abnahme.bereiche, suche = z.suche[i.nr] || '', q = low(suche.trim());
    const nurWartet = s.w && Boolean(w);
    const passt = r => !s.aus.includes(r.zustand) && (!s.teils || teils(r)) && (!nurWartet || Boolean(w.alle[r.nr])) &&
      (!q || low('#' + r.nr + ' ' + r.titel + ' ' + r.satz + ' ' + r.ziel).includes(q));
    const ordnung = (wert, text) => element('button', {type: 'button', id: 'ls-ab-o-' + wert, class: 'btn', 'data-ls': 'ab-ordnung', 'data-wert': wert, 'aria-pressed': String(s.o === wert)}, text);
    const zeigen = wert => element('button', {type: 'button', id: 'ls-ab-z-' + wert, class: 'btn', 'data-ls': 'ab-zeigen', 'data-wert': wert, 'aria-pressed': String(!s.aus.includes(wert))}, wert);
    const nur = (wert, an, text, grund) => element('button', {type: 'button', id: 'ls-ab-n-' + wert, class: 'btn', 'data-ls': 'ab-nur', 'data-wert': wert, 'aria-pressed': String(an), 'aria-disabled': grund === null ? null : 'true', title: grund}, text);
    const rumpf = [];
    let treffer = 0;
    if (s.o === 'neueste') {
      const liste = bereiche.flatMap(b => b.zeilen).filter(passt)
        .sort((a, b) => Date.parse(b.zeit) - Date.parse(a.zeit) || b.nr - a.nr);
      treffer = liste.length;
      for (const r of liste) rumpf.push(...abnahmeZeile(i, r));
    } else {
      const gefiltert = s.aus.length > 0 || s.teils || nurWartet || q !== '';
      bereiche.forEach((b, k) => {
        const liste = b.zeilen.filter(passt);
        // Ein Bereich ohne Zeilen bleibt mit seiner Beschreibung stehen, solange nichts gefiltert ist.
        if (!liste.length && (b.zeilen.length || gefiltert)) return;
        treffer += liste.length;
        if (rumpf.length) rumpf.push(element('tr', {id: 'ls-ab-l-' + k, class: 'luecke'}, element('td', {colspan: 5})));
        rumpf.push(element('tr', {id: 'ls-ab-b-' + k, class: 'bereich'},
          element('td', {colspan: 5}, element('b', null, b.name), element('span', {class: 'muted'}, b.text))));
        for (const r of liste) rumpf.push(...abnahmeZeile(i, r));
      });
    }
    const gruppe = (titel, ...knoepfe) => element('div', {class: 'ls-grp'}, element('span', null, titel), knoepfe.flat());
    return element('section', {class: 'panel abt', 'aria-label': 'Abnahme-Seite'},
      element('div', {class: 'leiste'},
        gruppe('Ordnung', ordnung('bereich', 'nach Bereich'), ordnung('neueste', 'neueste oben')),
        gruppe('Zeigen', ZUSTAENDE.map(zeigen)),
        gruppe('Nur', nur('teils', s.teils, 'Ziel nicht ganz getroffen', null),
          nur('w', nurWartet, w ? 'wartet auf Hans' : 'wartet auf Hans: unbekannt', w ? null : z.D.wartet_grund || 'unbekannt')),
        element('input', {type: 'search', id: 'ls-ab-suche', value: suche, placeholder: 'Suchen: Nummer oder Wort', 'aria-label': 'Suchen in der Abnahme-Seite', autocomplete: 'off'})),
      element('p', {class: 'legende'}, 'neu = fertig, wartet auf Abnahme · offen = in Arbeit · abgenommen · geparkt'),
      element('table', {class: 'tbl ab'},
        element('colgroup', null, ['a-z', 'a-t', 'a-s', 'a-g', 'a-d'].map(c => element('col', {class: c}))),
        element('thead', null, element('tr', null, ['Zustand', 'Ticket', 'Was jetzt anders ist / woran es hängt', 'Ziel getroffen', 'Stand'].map(t => element('th', null, t)))),
        element('tbody', null, rumpf)),
      treffer ? null : element('div', {class: 'leer'}, bereiche.some(b => b.zeilen.length) ? 'Kein Ticket passt zu Filter und Suche.' : 'Die Abnahme-Seite hat noch keine Zeilen.'));
  }

  // ------------------------------------------------------------ Detail
  function detail(i) {
    const gelesen = Array.isArray(i.abnahme?.bereiche);
    const zeilen = gelesen ? i.abnahme.bereiche.flatMap(b => b.zeilen) : [];
    const aufSeite = new Set(zeilen.map(r => r.nr));
    const unter = [...i.unter].sort((a, b) => ORDER[status(a)] - ORDER[status(b)] || (b.zu_am || '').localeCompare(a.zu_am || '') || b.nr - a.nr);
    const werte = bildTage().map(tag => ({d: tag, f: i.unter.filter(u => u.zu && u.zu_am === tag).length, r: 0}));
    const kopf = element('section', {class: 'ber'},
      element('div', {class: 'bk'},
        element('button', {type: 'button', id: 'ls-zurueck', class: 'btn', 'data-ls': 'zurueck'}, '← zurück (Esc)'),
        ticket(i.nr), wartPillen(i), element('div', {class: 'r'}, marken(i))),
      element('div', {class: 'pad'},
        element('h2', {class: 'dtitel'}, markiert(i.titel)),
        element('p', {class: 'muted'}, [i.rolle, i.dringlichkeit || 'ohne Dringlichkeit', i.bereich, 'angelegt ' + dmBerlin(i.angelegt), 'geändert ' + dmBerlin(i.geaendert)].filter(Boolean).join(' · ')),
        gelesen ? [kennzahlen(zeilen), i.abnahme.kopf ? element('p', {class: 'akopf'}, i.abnahme.kopf) : null]
          : [abnahmeHinweis(i), element('p', {class: 'muted'}, 'Textanfang des Tickets'),
            element('p', {class: 'text'}, markiert(i.text || '(kein Text)'))]));
    const stand = element('section', {class: 'panel'}, element('div', {class: 'ph'}, element('h2', null, 'Stand')),
      element('div', {class: 'pad'}, element('div', {class: 'facts'}, [
        [i.gesamt ? i.fertig + '/' + i.gesamt : '–', 'geschlossen'], [i.geschlossen7, 'in 7 Tagen geschlossen'],
        [unter.filter(u => status(u) === 'l').length, 'läuft'], [unter.filter(u => status(u) === 'p').length, 'geparkt']]
        .map(([v, t]) => element('div', null, element('b', null, String(v)), element('span', null, t))))),
      element('div', {class: 'pad'}, zellen(i), gearbeitet(i)),
      element('div', {class: 'tage'}, 'geschlossen je Tag, ' + dm(werte[0].d) + ' bis ' + dm(werte.at(-1).d), tagesBild(werte, 'Geschlossen je Tag')));
    const huelle = (klasse, ...kinder) => element('div', {class: klasse, id: 'ls-detail', 'data-nr': i.nr, tabindex: -1}, kinder);
    // Mit Abnahme-Seite braucht die Tabelle die volle Breite; Stand und Verbindungen rücken darunter.
    if (gelesen) {
      return huelle('detail breit',
        element('div', {class: 'spalte'}, kopf, abnahmeTafel(i), unterListe('Nicht auf der Abnahme-Seite',
          unter.filter(u => !aufSeite.has(u.nr)), 'Keine: alle Unter-Tickets stehen auf der Abnahme-Seite.')),
        element('div', {class: 'unten'}, stand, verbindungen(i)));
    }
    return huelle('detail', element('div', {class: 'spalte'}, kopf, unterListe('Unter-Tickets', unter, 'Keine Unter-Tickets.')),
      element('div', {class: 'spalte'}, stand, verbindungen(i)));
  }

  // ------------------------------------------------------------ Zeichnen
  function kopfzahlen() {
    const ziel = d.getElementById('ks-kopfzahlen');
    if (!ziel) return;
    const l = z.D.initiativen, w = z.D.wartet;
    const k = (titel, zahl, unter) => element('div', {class: 'k'}, element('span', null, titel), element('b', null, String(zahl)), element('small', null, unter));
    ziel.replaceChildren(k('Initiativen', l.length, 'im Leitstand'),
      k('Unter-Tickets geschlossen', summe(l, i => i.fertig), 'von ' + summe(l, i => i.gesamt)),
      k('in 7 Tagen geschlossen', summe(l, i => i.geschlossen7), 'Unter-Tickets'),
      k('wartet auf Hans', w ? w.anzahl : 'unbekannt', w ? w.frage + ' Frage offen · ' + w.marke + ' nur Marke, keine Frage' : z.D.wartet_grund || ''));
  }

  function lage() {
    const a = aktiv().length, n = z.D.initiativen.filter(zahltEin).length;
    z.root.querySelector('#ls-lage').textContent = a ? n + ' von ' + z.D.initiativen.length + ' Initiativen ' + (n === 1 ? 'zahlt' : 'zahlen') + ' ein'
      : 'Reihenfolge nach Bewegung der letzten 7 Tage';
  }

  // Idiomorph gleicht an, statt zu ersetzen: Knoten mit fester Kennung behalten Fokus und Zustand.
  function angleichen(ziel, neu) {
    const fokus = ziel.contains(d.activeElement) ? d.activeElement.id : '';
    window.Idiomorph.morph(ziel, neu, {morphStyle: 'innerHTML'});
    if (fokus && d.activeElement?.id !== fokus) d.getElementById(fokus)?.focus({preventScroll: true});
  }

  const reglerId = r => 'ls-r-' + (r.frei ? 'f-' : 'd-') + encodeURIComponent(r.name);

  function zeichneRegler() {
    const ziel = z.root.querySelector('#ls-regler');
    angleichen(ziel, element('div', {class: 'regler'}, z.regler.map(r => {
      const n = z.D.initiativen.filter(i => treffer(i, r) > 0).length, name = r.frei ? '„' + r.name + '“' : r.name;
      const input = element('input', {id: reglerId(r), type: 'range', min: 0, max: 100, step: 'any', value: r.val,
        'aria-label': 'Gewicht ' + r.name, 'data-regler': r.frei ? null : r.name, 'data-regler-frei': r.frei ? r.name : null});
      return element('div', {id: reglerId(r) + '-kasten', class: 'reg' + (r.val ? ' on' : '')},
        element('div', {class: 'nm'},
          element('button', {type: 'button', class: 'name', 'data-ls': 'umschalten', 'data-id': reglerId(r), title: name + ': auf 100 oder 0'}, name),
          r.frei ? element('button', {type: 'button', 'data-ls': 'entfernen', 'data-id': reglerId(r), 'aria-label': 'Regler ' + r.name + ' entfernen'}, '✕') : null),
        element('div', {class: 'w'}, element('b', null, String(r.val)), element('span', null, pl(n, 'Initiative', 'Initiativen'))),
        input);
    })));
    // Der Zustand gilt, auch wenn der Browser-Wert eines bestehenden Reglers abweicht.
    for (const r of z.regler) d.getElementById(reglerId(r)).value = r.val;
  }

  function zeichne() {
    const ziel = z.root.querySelector('#ls-ansicht');
    const rest = ziel.querySelector('#ls-rest');
    if (rest) z.restOffen = rest.open;
    const i = z.D.initiativen.find(x => x.nr === z.offen);
    // Ohne offene Initiative gilt auch der Weg dorthin nicht mehr.
    if (!i) { z.offen = null; z.pfad = []; }
    z.root.querySelector('#ls-mix').hidden = Boolean(i);
    angleichen(ziel, element('div', {class: 'ls-inhalt'}, i ? detail(i)
      : [nichtEingeordnet(), element('div', {class: 'raster'}, links(), element('div', {class: 'spalte'}, wartetKasten(), arbeit()))]));
  }

  function nichtEingeordnet() {
    // Eine Hülle von vor E4 kennt das Feld nicht.
    const neu = z.D.nicht_eingeordnet || [];
    return neu.length ? element('section', {class: 'panel', id: 'ls-neu', 'aria-label': 'Neu, noch nicht eingeordnet'},
      element('div', {class: 'ph'}, element('h2', null, 'neu, noch nicht eingeordnet'),
        element('span', {class: 'r muted'}, pl(neu.length, 'Initiative', 'Initiativen'))),
      neu.map(x => element('div', {class: 'zeile'}, ticket(x.nr), ' ' + x.titel))) : null;
  }

  function anwenden(neuBauen) {
    merken();
    rechnen();
    if (neuBauen) zeichneRegler();
    lage();
    zeichne();
  }

  // ------------------------------------------------------------ Bedienung
  // Jede geöffnete Initiative ist ein Eintrag im Browser-Verlauf; `pfad` nennt die darunter liegenden.
  const gibt = nr => z.D.initiativen.some(i => i.nr === nr);
  const verlaufStand = () => ({ls: {offen: z.offen, pfad: [...z.pfad]}});
  const tiefe = s => s.offen === null ? 0 : s.pfad.length + 1;

  // Der eine Weg in eine Ansicht: Klick, „zurück“, Esc und Browser-Knopf gehen hier durch.
  function zeige(offen, pfad) {
    const vorher = z.offen;
    if (vorher === null) z.scrollVor = window.scrollY;
    z.offen = offen;
    z.pfad = pfad;
    zeichne();
    // Jede Initiative beginnt oben, auch über den Verlauf.
    if (z.offen !== null) {
      d.getElementById('ls-detail').focus({preventScroll: true});
      // `instant`: Glance scrollt sonst weich, und die Leseposition hinkt der Ansicht nach.
      window.scrollTo({top: 0, behavior: 'instant'});
      return;
    }
    if (vorher === null) return;
    window.scrollTo({top: z.scrollVor, behavior: 'instant'});
    (d.getElementById('ls-k-' + vorher) || z.root.querySelector('#ls-z-' + vorher + ' button'))?.focus({preventScroll: true});
  }

  // `history.go` wirkt erst mit dem späteren popstate. Bis dahin warten Öffnen und Zurück in `z.wartend`,
  // sonst liefen Ansicht und Verlauf auseinander.
  function oeffnen(nr) {
    if (z.unterwegs) { z.wartend.push(() => oeffnen(nr)); return; }
    if (!gibt(nr) || nr === z.offen) return;
    zeige(nr, z.offen === null ? [] : [...z.pfad, z.offen]);
    history.pushState(verlaufStand(), '');
  }

  // Sofort zeichnen, dann den Verlauf um ebenso viele Einträge nachziehen; verschwundene werden übersprungen.
  function zurueck() {
    if (z.unterwegs) { z.wartend.push(zurueck); return; }
    if (z.offen === null) return;
    const pfad = [...z.pfad];
    let ziel = null, schritte = 1;
    while (pfad.length) {
      const nr = pfad.pop();
      if (gibt(nr)) { ziel = nr; break; }
      schritte++;
    }
    zeige(ziel, pfad);
    // Der Browser behält nur begrenzt viele Einträge (Chromium: 50). Reicht der Verlauf nicht so weit,
    // käme kein popstate: dann gilt der jetzige Eintrag für die gezeigte Ansicht.
    if (window.navigation?.currentEntry && window.navigation.currentEntry.index < schritte) {
      history.replaceState(verlaufStand(), '');
      return;
    }
    z.unterwegs = true;
    history.go(-schritte);
  }

  function verlaufGewechselt(e) {
    const s = e.state?.ls;
    if (!z || !z.D || !z.root.isConnected || !verlaufForm(s)) return;
    z.gemerkt = null;
    z.unterwegs = false;
    verlaufZeigen(s);
    // Die zurückgestellten Eingaben der Reihe nach; ein neues „zurück“ lässt den Rest wieder warten.
    while (!z.unterwegs && z.wartend.length) z.wartend.shift()();
  }

  function verlaufZeigen(s) {
    if (s.offen === z.offen && s.pfad.join() === z.pfad.join()) return;
    if (s.offen !== null && !gibt(s.offen)) {
      // Eintrag einer verschwundenen Initiative: rückwärts überspringen, vorwärts auf die Übersicht.
      if (tiefe(s) < tiefe(verlaufStand().ls)) { z.unterwegs = true; history.back(); return; }
      zeige(null, []);
      history.replaceState(verlaufStand(), '');
      return;
    }
    zeige(s.offen, [...s.pfad]);
  }

  // ------------------------------------------------------------ Abnahme-Seite bedienen
  function filtern() {
    schreiben('localStorage', MERKER_AB, z.ab);
    zeichne();
  }

  function abOrdnung(wert) {
    z.ab.o = wert;
    filtern();
  }

  function abZeigen(wert) {
    z.ab.aus = z.ab.aus.includes(wert) ? z.ab.aus.filter(a => a !== wert) : [...z.ab.aus, wert];
    filtern();
  }

  function abNur(wert) {
    // Ist „wartet“ unbekannt, sagt der Knopf das und filtert nicht.
    if (wert === 'w' && !z.D.wartet) return;
    z.ab[wert] = !z.ab[wert];
    filtern();
  }

  function bilanzKlappen(nr) {
    const key = z.offen + ':' + nr;
    if (!z.auf.delete(key)) z.auf.add(key);
    zeichne();
  }

  function dazu() {
    const feld = z.root.querySelector('#ls-suchwort'), wort = feld.value.trim();
    if (!wort) return;
    const da = z.regler.find(r => r.frei && low(r.name) === low(wort));
    if (da) da.val = 100; else z.regler.push({name: wort, val: 100, frei: true});
    feld.value = '';
    anwenden(true);
  }

  function zurVorgabe() {
    z.regler = vorgabe();
    anwenden(true);
  }

  function umschalten(id) {
    const r = z.regler.find(x => reglerId(x) === id);
    r.val = r.val ? 0 : 100;
    anwenden(true);
  }

  function entfernen(id) {
    z.regler = z.regler.filter(x => reglerId(x) !== id);
    anwenden(true);
  }

  function klick(e) {
    if (e.target.closest('a')) return;
    const b = e.target.closest('[data-ls]');
    if (!b) {
      const bil = e.target.closest('tr[data-bil]');
      if (bil) { bilanzKlappen(Number(bil.dataset.bil)); return; }
      const eintrag = e.target.closest('article[data-nr], tr[data-nr]');
      if (eintrag) oeffnen(Number(eintrag.dataset.nr));
      return;
    }
    const aktion = b.dataset.ls;
    if (aktion === 'dazu') dazu();
    else if (aktion === 'vorgabe') zurVorgabe();
    else if (aktion === 'umschalten') umschalten(b.dataset.id);
    else if (aktion === 'entfernen') entfernen(b.dataset.id);
    else if (aktion === 'zeile') oeffnen(Number(b.dataset.nr));
    else if (aktion === 'liste') oeffnen(Number(b.dataset.nr));
    else if (aktion === 'verbindung') oeffnen(Number(b.dataset.nr));
    else if (aktion === 'zurueck') zurueck();
    else if (aktion === 'ab-ordnung') abOrdnung(b.dataset.wert);
    else if (aktion === 'ab-zeigen') abZeigen(b.dataset.wert);
    else if (aktion === 'ab-nur') abNur(b.dataset.wert);
  }

  function regeln(e) {
    if (e.target.id === 'ls-ab-suche') {
      z.suche[z.offen] = e.target.value;
      zeichne();
      return;
    }
    if (e.target.type !== 'range') return;
    const r = z.regler.find(x => reglerId(x) === e.target.id);
    r.val = Math.round(Number(e.target.value));
    // Nur den eigenen Kasten nachziehen: der gezogene Regler bleibt unangetastet.
    const kasten = e.target.closest('.reg');
    kasten.querySelector('.w b').textContent = r.val;
    kasten.classList.toggle('on', r.val > 0);
    anwenden(false);
  }

  function taste(e) {
    if (e.target.id === 'ls-suchwort' && e.key === 'Enter') { e.preventDefault(); dazu(); }
    else if (e.target.matches?.('article[data-nr]') && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      oeffnen(Number(e.target.dataset.nr));
    } else if (e.target.matches?.('tr[data-bil]') && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      bilanzKlappen(Number(e.target.dataset.bil));
    }
  }

  // ------------------------------------------------------------ Ansicht merken
  function ansichtMerken() {
    if (!z || !z.D || !z.root.isConnected) return;
    // Vor dem ersten sichtbaren Bild gehören Fokus und Leseposition noch zum alten Stand.
    if (z.gemerkt) { schreiben('sessionStorage', ANSICHT, z.gemerkt); return; }
    const feld = z.root.querySelector('#ls-suchwort'), rest = z.root.querySelector('#ls-rest');
    const hinweise = z.root.querySelector('#ls-hinweise');
    // Die Schreibmarke gehört zum Textfeld mit dem Fokus, sonst zum Suchwort.
    const marke = d.activeElement?.id === 'ls-ab-suche' ? d.activeElement : feld;
    schreiben('sessionStorage', ANSICHT, {eingabe: feld.value, cursor: [marke.selectionStart, marke.selectionEnd],
      fokus: z.root.contains(d.activeElement) ? d.activeElement.id : '', rest: rest ? rest.open : z.restOffen,
      hinweise: Boolean(hinweise?.open), offen: z.offen, pfad: z.pfad, scroll: window.scrollY, scrollVor: z.scrollVor,
      auf: [...z.auf], suche: z.suche});
  }

  // cockpit.js gibt der Lücke unter der festen Kopfleiste ihre Höhe erst nach; wächst sie nach dem
  // Setzen der Leseposition, rutscht die Seite um diese Höhe weiter.
  function kopfSteht() {
    const platz = d.querySelector('.ks-kopf-platz');
    return Boolean(platz?.nextElementSibling) && (getComputedStyle(platz).display === 'none' ||
      platz.offsetHeight === platz.nextElementSibling.offsetHeight);
  }

  // Die Kopfleiste kann später oder nie kommen: nicht auf sie warten, sondern die Leseposition
  // bei ihrem Erscheinen noch einmal setzen.
  function beiKopf(setzen) {
    const stand = z;
    stand.nachziehen = new MutationObserver(() => {
      if (!stand.root.isConnected) stand.nachziehen.disconnect();
      else if (kopfSteht()) { stand.nachziehen.disconnect(); setzen(); }
    });
    stand.nachziehen.observe(d.body, {childList: true, subtree: true, attributes: true, attributeFilter: ['style']});
  }

  // Erste Bedienung durch den Nutzer beendet das Wiederherstellen: ab da gilt, was auf der Seite steht.
  function bedient(e) {
    if (!e.isTrusted || !z) return;
    z.gemerkt = null;
    z.nachziehen?.disconnect();
  }

  // Glance fügt den Inhalt unsichtbar ein: Fokus und Leseposition erst bei sichtbarer Seite setzen.
  function fokusUndLage() {
    if (!z.gemerkt || !z.root.isConnected) return;
    if (!z.root.getClientRects().length || getComputedStyle(z.root).visibility !== 'visible') {
      requestAnimationFrame(fokusUndLage);
      return;
    }
    const s = z.gemerkt, ziel = s.fokus ? d.getElementById(s.fokus) : null;
    if (ziel) {
      ziel.focus({preventScroll: true});
      if ((ziel.id === 'ls-suchwort' || ziel.id === 'ls-ab-suche') && Array.isArray(s.cursor)) ziel.setSelectionRange(...s.cursor);
    }
    const setzen = () => window.scrollTo({top: s.scroll || 0, behavior: 'instant'});
    setzen();
    z.gemerkt = null;
    if (!kopfSteht()) beiKopf(setzen);
  }

  // ------------------------------------------------------------ Aufbau
  function standZeile() {
    const n = z.root.querySelector('#ls-stand');
    if (!n) return;
    const um = Date.parse(z.root.dataset.erzeugtUm);
    if (!Number.isFinite(um)) { n.textContent = 'Stand unbekannt'; n.className = 'ls-stand alt'; return; }
    const min = Math.floor(Math.max(0, Date.now() - um) / 60000);
    n.textContent = 'Stand ' + new Date(um).toLocaleString('de-DE', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}) +
      ' · vor ' + (min < 60 ? min + ' min' : Math.floor(min / 60) + ' h ' + (min % 60) + ' min');
    n.className = 'ls-stand' + (Date.now() - um >= ALT_MS ? ' alt' : '');
  }

  function geruest() {
    const D = z.D, hinweise = [...D.datei.hinweise, ...D.hinweise];
    return element('div', {class: 'wrap'},
      element('section', {class: 'ber', id: 'ls-mix', 'aria-label': 'Schwerpunkte'},
        element('div', {class: 'bk'}, element('h2', null, element('span', {class: 'nr'}, '1'), 'Schwerpunkte'),
          element('span', {class: 'muted', id: 'ls-lage'}),
          element('div', {class: 'r'},
            element('input', {type: 'text', id: 'ls-suchwort', placeholder: 'Eigenes Suchwort', 'aria-label': 'Eigenes Suchwort', autocomplete: 'off'}),
            element('button', {type: 'button', id: 'ls-dazu', class: 'btn', 'data-ls': 'dazu'}, 'als Regler dazu'),
            element('button', {type: 'button', id: 'ls-vorgabe', class: 'btn', 'data-ls': 'vorgabe'}, 'zurück auf Vorgabe'))),
        element('div', {id: 'ls-regler'})),
      element('div', {id: 'ls-ansicht'}),
      element('p', {class: 'zaehl'}, 'Gearbeitet = verschiedene Tickets mit gelandeter Änderung, über alle Unter-Ebenen. ' +
        'PRs ohne Ticketnummer (nicht mitgezählt): ' + D.ohne_nummer.tage7 + ' in 7 Tagen, ' + D.ohne_nummer.wochen9 + ' in 9 Wochen. ' +
        'Geschlossen = geschlossene direkte Unter-Tickets. Wartet zählt alle Unter-Ebenen.'),
      element('p', {class: 'zaehl'}, 'Platz: Summe aus Reglergewicht mal Treffer (direkt 1, am Rand 0,4; Suchwort: Titel 1, Textanfang 0,6, ' +
        'Unter-Tickets 0,3 plus 0,1 je Treffer). Ein Suchwort trifft vom Ticket-Text nur den Textanfang.'),
      hinweise.length ? element('details', {id: 'ls-hinweise', class: 'zaehl', open: z.hinweiseOffen},element('summary', null, pl(hinweise.length, 'Hinweis', 'Hinweise') + ' zu den Daten'),
        element('ul', null, hinweise.map(h => element('li', null, h)))) : null);
  }

  let gescheitert = null;

  // Der Aufbau ändert das DOM und weckt damit den Beobachter erneut: nach einem Fehler
  // bleibt es bei der Meldung, ein neuer Versuch braucht eine neue Wurzel.
  function aufbauen() {
    const root = d.getElementById('leitstand');
    if (!root || root.dataset.bereit || root === gescheitert) return;
    try { bauen(root); }
    catch (e) {
      gescheitert = root;
      z = null;
      console.error('Leitstand: Aufbau fehlgeschlagen', e);
      root.querySelector('#ls-app')?.replaceChildren();
      root.prepend(element('p', {class: 'ks-fehler'},
        'Die Seite ließ sich nicht aufbauen (' + e.message + '): Initiativen und Wartendes sind unbekannt.'));
    }
  }

  function bauen(root) {
    d.querySelector('.ks-seite[href="/leitstand"]')?.setAttribute('aria-current', 'page');
    const app = root.querySelector('#ls-app');
    z = {root, D: null, regler: [], sc: new Map(), ord: [], offen: null, pfad: [], scrollVor: 0, restOffen: false, hinweiseOffen: false, gemerkt: null,
      nachziehen: null, unterwegs: false, wartend: [], ab: {o: 'bereich', aus: [], teils: false, w: false}, auf: new Set(), suche: {}};
    let D = null;
    try { D = root.dataset.daten ? JSON.parse(root.dataset.daten) : null; }
    catch (e) { console.error('Leitstand: Daten nicht lesbar', e); }
    standZeile();
    if (!D) {
      app.replaceChildren(element('p', {class: 'ks-fehler'}, 'Keine lesbaren Daten: Initiativen und Wartendes sind unbekannt.'));
      root.dataset.bereit = '1';
      return;
    }
    z.D = D;
    const s = merkerLesen('sessionStorage', ANSICHT, ansichtForm);
    // Der Eintrag im Browser-Verlauf sagt, welche Ansicht gerade dran ist; ohne ihn gilt der Merker.
    const verlauf = verlaufForm(history.state?.ls) ? history.state.ls : null;
    if (s) {
      // Nummern, die es nicht mehr gibt, fallen aus dem Weg.
      z.offen = s.offen; z.pfad = s.pfad.filter(gibt);
      z.scrollVor = s.scrollVor; z.restOffen = s.rest; z.hinweiseOffen = s.hinweise; z.gemerkt = s;
      z.auf = new Set(s.auf); z.suche = {...s.suche};
    }
    if (verlauf) {
      z.offen = verlauf.offen; z.pfad = [...verlauf.pfad];
      // Leseposition und Fokus des Merkers gehören nur zur selben Ansicht.
      if (s && s.offen !== verlauf.offen) z.gemerkt = null;
    }
    z.ab = merkerLesen('localStorage', MERKER_AB, filterForm) || z.ab;
    history.scrollRestoration = 'manual';
    reglerLaden();
    rechnen();
    app.replaceChildren(geruest());
    if (s) app.querySelector('#ls-suchwort').value = s.eingabe;
    kopfzahlen();
    zeichneRegler();
    lage();
    zeichne();
    if (verlauf) history.replaceState(verlaufStand(), '');
    else {
      // Gemerkte offene Initiative ohne Verlauf: Einträge nachbauen, damit „zurück“ auf der Seite bleibt.
      const weg = z.offen === null ? [] : [...z.pfad, z.offen];
      history.replaceState({ls: {offen: null, pfad: []}}, '');
      weg.forEach((nr, k) => history.pushState({ls: {offen: nr, pfad: weg.slice(0, k)}}, ''));
    }
    root.addEventListener('click', klick);
    root.addEventListener('input', regeln);
    root.addEventListener('keydown', taste);
    root.dataset.bereit = '1';
    if (s) requestAnimationFrame(fokusUndLage);
  }

  d.addEventListener('keydown', e => {
    // Während einer Zeichen-Eingabe (IME) gehört Esc der Eingabe.
    if (e.key !== 'Escape' || e.isComposing || !z || !z.root.isConnected || (z.offen === null && !z.unterwegs)) return;
    e.preventDefault();
    if (e.target.id === 'ls-ab-suche' && e.target.value) {
      e.target.value = z.suche[z.offen] = '';
      zeichne();
    } else zurueck();
  });
  for (const art of ['pointerdown', 'keydown', 'input', 'wheel', 'touchstart']) d.addEventListener(art, bedient, true);
  window.addEventListener('pagehide', ansichtMerken);
  window.addEventListener('popstate', verlaufGewechselt);
  matchMedia('(min-width:700px)').addEventListener('change', () => { if (z && z.D) zeichne(); });
  new MutationObserver(aufbauen).observe(d.documentElement, {childList: true, subtree: true});
  aufbauen();
  setInterval(() => { if (z) standZeile(); }, 60 * 1000);
})();
