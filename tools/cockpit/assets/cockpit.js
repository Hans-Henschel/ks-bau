/* SYS-COCKPIT-01: Entwurf Runde 5 a/b, Ereignisweitergabe wegen Glance-AJAX.
 * Nur Ansicht: keinerlei eigener Netzaufruf. notwendigkeit: muss.
 */
(function () {
  'use strict';
  const d = document;
  d.documentElement.classList.add('js');
  // V5: 5 min, Plan §2 (BAUCH). Bezug ist die letzte Dokument-Ladung.
  const GELADEN_UM = performance.timeOrigin;
  const NEULADEN_MS = 5 * 60 * 1000;
  // V15: 60 s (BAUCH), Uhr/Farbe laufen auch im offenen Fenster ohne Netz.
  const UHR_MS = 60 * 1000;
  // V6: 2/4 × V1 (15 min): gelb 30 min, rot 60 min (BAUCH).
  const GELB_MS = 30 * 60 * 1000, ROT_MS = 60 * 60 * 1000;
  // E13: Schlüssel wörtlich aus dem abgenommenen Entwurf 5 b.
  const SPEICHERPLATZ = 'ks_w1_r5b_auswahl_v1';
  const KAT = 'ks_w1_r5b_katalog_zu_v1';
  // Z5: nur eigene Ansicht, keine Wirkung auf Quellen oder andere Browser.
  const BEREICHSPEICHER = 'ks_w3_bereiche_v1';
  const BEREICHE = ['liegt bei Dir', 'Halte-Tafel', 'Worker und Routinen',
    'Modelle und Einteilung', 'Graph-Läufe', 'Tests', 'Token und Kosten',
    'System', 'Hooks und Skripte', 'Tickets', 'Vielleicht vergessen', 'Leistung und Kosten'];
  // §5: Seitenstruktur ist unabhängig vom Erfolg der Glance-Datenabrufe.
  // Keine Ersatzwerte: fehlende Teile werden ausdrücklich als solche gezeigt.
  const TEILE = [
    'w_kpi h_kpi wv_kpi hp_kpi w_tab hg_tab hz_halt hz_alter hz_prot wv_tab wv_art',
    'ht_tafel', 'ro_tab ro_faelle ro_meld ro_herz', 'mo_kenn mo_matrix mo_prog mo_konto mo_kz',
    'gl_tab gl_zahlen gl_aus', 'te_quar te_ci te_mut', 'to_summe to_tag to_archiv to_top to_nl',
    'sy_tacho sy_top5 sy_kenn sy_dienste', 'ho_kenn ho_tab ho_ev sk_tab',
    'ti_zahlen ti_zuletzt ti_marken ti_notw', 'vg_liste vg_ideen',
    'le_tacho le_kenn le_dienste le_tor lf0 lf1 lf2 lf3 lf4 lf5 lf_weg'
  ];
  let cur = null, last = null, dashboard = null;

  function alterText(ms) {
    // V19: ganze Minuten, ab 60 min Stunden + Rest; kein relativer Glance-Text.
    const n = Math.floor(Math.max(0, ms) / 60000);
    return n < 60 ? 'vor ' + n + ' min' : 'vor ' + Math.floor(n / 60) + ' h ' + (n % 60) + ' min';
  }

  function uhr() {
    const jetzt = Date.now();
    // V9-R1: index.schreibfehler über das Kopf-Template; nie die gesperrte,
    // noch gute Hülle als aktuellen Erfolg zeigen. Keine eigenen Netzaufrufe.
    const schreibfehler = new Set(Array.from(d.querySelectorAll('[data-schreibquelle]'),
      function (n) { return n.dataset.schreibquelle; }));
    // Listenalter: volle Tage seit dem Quell-Zeitstempel, nicht seit
    // dem Sammeln (V19). V15 aktualisiert beides auch bei offenem Fenster.
    d.querySelectorAll('[data-listenstand]').forEach(function (n) {
      const tage = Math.floor(Math.max(0, jetzt - Date.parse(n.dataset.listenstand)) / (24 * 60 * 60 * 1000));
      n.parentElement.querySelector('.ks-listenalter').textContent = 'Alter ' + tage + ' Tage';
    });
    // V12/E80: Alter des letzten aussagekräftigen CI-Laufs, nicht des Sammlers.
    // V15/V19: dieselbe Uhr/Textrechnung, ohne zusätzliche Timer oder Netz.
    d.querySelectorAll('[data-laufzeit]').forEach(function (n) {
      n.textContent = alterText(jetzt - Date.parse(n.dataset.laufzeit));
    });
    d.querySelectorAll('[data-erzeugt]').forEach(function (n) {
      const ms = jetzt - Date.parse(n.dataset.erzeugt);
      // §4 system.dienste[].lage / leistung.ziele[].oben: auch eine gesunde
      // Quelle meldet tote Dienste; beide Templates liefern dasselbe Attribut.
      // Mit V6 gemeinsam auswerten, damit jeder Uhr-Takt Dienst-Rot erhält.
      const ausfall = n.dataset.zustand === 'ausgefallen' || n.dataset.dienstAusfall === 'true' || schreibfehler.has(n.dataset.quelle);
      n.classList.toggle('ks-alt', !ausfall && ms >= GELB_MS && ms < ROT_MS);
      n.classList.toggle('ks-rot', ausfall || ms >= ROT_MS);
      n.querySelectorAll('.ks-alter').forEach(function (a) { a.textContent = alterText(ms); });
    });
    // V19: nie erfolgreich gelaufene Quellen sind rot, aber ohne Alter.
    d.querySelectorAll('[data-zustand="ausgefallen"]:not([data-erzeugt])').forEach(function (n) {
      n.classList.add('ks-rot');
    });
    d.querySelectorAll('[data-quelle]:not([data-erzeugt])').forEach(function (n) {
      if (schreibfehler.has(n.dataset.quelle)) n.classList.add('ks-rot');
    });
    d.querySelectorAll('.ks-sammler').forEach(function (n) {
      const text = n.querySelector('.ks-sammler-text');
      const zeit = n.hasAttribute('data-sammler') ? Date.parse(n.dataset.sammler) : NaN;
      // §4: 404 ist der Erststart; andere HTTP-/Schemafehler sind Lesefehler.
      const fehlt = n.dataset.indexStatus === '404';
      const lesefehler = !fehlt && (n.dataset.indexStatus !== '200' || !Number.isFinite(zeit));
      if (!lesefehler && !fehlt) {
        const ms = jetzt - Date.parse(n.dataset.sammler);
        // V6: Kopf-Reißleine ausschließlich aus index.sammler_lauf_um.
        text.textContent = (ms >= ROT_MS ? 'Daten veraltet · ' : 'Sammler · ') + alterText(ms);
        n.classList.toggle('ks-rot', ms >= ROT_MS);
      } else {
        text.textContent = fehlt ? 'Sammler nie gelaufen' : 'Sammlerstand nicht lesbar (HTTP ' + n.dataset.indexStatus + ' · Zeitstempel fehlt oder ungültig)';
        n.classList.toggle('ks-rot', lesefehler);
      }
      n.querySelector('.ks-pause').textContent = cur ? 'Anzeige pausiert (Fenster offen)' : '';
    });
  }

  function erneuern() {
    if (!cur) window.location.reload();
  }

  function closeM(keep) {
    if (cur) { cur.classList.remove('open'); cur = null; }
    d.documentElement.classList.remove('mo-open');
    if (/^#m-/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search);
    if (!keep && last && last.isConnected) last.focus();
    uhr();
    // V5: auch ein nur kurz geöffnetes Fenster löst nach >5 min seit LADEN aus.
    if (!keep && Date.now() - GELADEN_UM > NEULADEN_MS) erneuern();
  }

  function openM(id, ausloeser) {
    const m = d.getElementById(id);
    if (!m || !m.classList.contains('mdl')) return false;
    closeM(true);
    last = ausloeser;
    cur = m;
    m.classList.add('open');
    d.documentElement.classList.add('mo-open');
    m.querySelector('.mdl-x').focus();
    uhr();
    return true;
  }

  function speicherLesen(key) {
    try { return window.localStorage.getItem(key); }
    catch (e) { speicherFehler(e); return null; }
  }

  function speicherSchreiben(key, value) {
    try { window.localStorage.setItem(key, value); }
    catch (e) { speicherFehler(e); }
  }

  function speicherFehler(e) {
    // Browser-Systemgrenze, kein stilles Verwerfen wie im Entwurf.
    console.error('Cockpit: Auswahl nicht speicherbar', e);
    const n = d.getElementById('ks-speicherfehler');
    if (n) { n.hidden = false; n.textContent = 'Auswahl nicht dauerhaft speicherbar: ' + e.message; }
  }

  function element(tag, klasse, text) {
    const n = d.createElement(tag);
    n.className = klasse;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function baueDashboard(teile, gastgeber) {
    const valid = new Map(teile.map(function (n) { return [n.dataset.id, n]; }));
    const dash = element('section', 'dashwrap'); dash.id = 'dash';
    const kopf = element('div', 'dash-h');
    kopf.appendChild(element('h2', '', 'Mein Dashboard'));
    const count = element('span', ''); count.id = 'dcount'; kopf.appendChild(count);
    const presets = element('div', 'presets');
    const voreinstellungen = [
      ['Wartende + Token', 'w_kpi,w_tab,to_summe,to_tag,to_top,lf0'],
      ['Modelle + Graph-Läufe', 'mo_kenn,mo_matrix,gl_tab,gl_zahlen'],
      ['Morgens', 'w_kpi,h_kpi,wv_kpi,hp_kpi,ro_tab,te_ci,le_tacho,le_dienste'],
      ['Alles leeren', '']
    ];
    voreinstellungen.forEach(function (p) {
      const b = element('button', 'pre', p[0]); b.type = 'button'; b.dataset.set = p[1];
      b.setAttribute('aria-pressed', 'false'); presets.appendChild(b);
    });
    kopf.appendChild(presets);
    const katbtn = element('button', 'btn'); katbtn.type = 'button'; katbtn.id = 'katbtn';
    kopf.appendChild(katbtn); dash.appendChild(kopf);
    const fehler = element('p', 'nolese'); fehler.id = 'ks-speicherfehler'; fehler.hidden = true; dash.appendChild(fehler);
    const leer = element('p', 'dleer', 'Noch keine Teile gewählt. Wähle sie im Katalog.'); leer.id = 'dleer';
    const grid = element('div', 'dgrid'); grid.id = 'dgrid'; dash.append(leer, grid);
    const katalog = element('details', 'katalog'); katalog.id = 'katalog'; katalog.open = true;
    katalog.appendChild(element('summary', '', 'Katalog · 57 Teile'));
    const kgrid = element('div', 'kgrid'); katalog.appendChild(kgrid);
    BEREICHE.forEach(function (name, i) {
      const gruppe = element('div', 'grp'); gruppe.id = 'g' + (i + 1);
      gruppe.appendChild(element('h3', '', (i + 1) + ' · ' + name));
      teile.filter(function (n) { return Number(n.dataset.area) === i + 1; }).forEach(function (n) {
        const chip = element('button', 'chip'); chip.type = 'button';
        chip.dataset.id = n.dataset.id; chip.dataset.area = n.dataset.area;
        chip.setAttribute('aria-pressed', 'false');
        chip.append(element('span', 'ck'), element('span', 'ct', n.querySelector('h2').textContent));
        gruppe.appendChild(chip);
      }); kgrid.appendChild(gruppe);
    });
    const store = element('div', ''); store.id = 'store';
    teile.forEach(function (n) { store.appendChild(n); });
    gastgeber.append(dash, katalog, store);
    // Entwurf: Auswahl filtern, Duplikate vermeiden; fremder Browser-Speicher ist eine Systemgrenze.
    let sel = [];
    const gespeichert = speicherLesen(SPEICHERPLATZ);
    if (gespeichert !== null) {
      try {
        const gelesen = JSON.parse(gespeichert);
        if (!Array.isArray(gelesen)) throw new TypeError('Auswahl ist keine Liste');
        sel = gelesen.filter(function (id, k, a) { return typeof id === 'string' && valid.has(id) && a.indexOf(id) === k; });
      } catch (e) { speicherFehler(e); }
    }
    function render() {
      grid.replaceChildren();
      sel.forEach(function (id) {
        const c = valid.get(id).cloneNode(true); c.removeAttribute('id'); grid.appendChild(c);
      });
      leer.hidden = sel.length > 0; count.textContent = sel.length + (sel.length === 1 ? ' Teil' : ' Teile');
      katalog.querySelectorAll('.chip').forEach(function (c) { c.setAttribute('aria-pressed', String(sel.includes(c.dataset.id))); });
      presets.querySelectorAll('.pre').forEach(function (p) {
        const ids = p.dataset.set === '' ? [] : p.dataset.set.split(',');
        p.setAttribute('aria-pressed', String(ids.length === sel.length && ids.every(function (id) { return sel.includes(id); })));
      });
      uhr();
    }
    function save() { speicherSchreiben(SPEICHERPLATZ, JSON.stringify(sel)); render(); }
    function toggle(id) { const i = sel.indexOf(id); if (i > -1) sel.splice(i, 1); else sel.push(id); save(); }
    function katText() { katbtn.textContent = katalog.open ? 'Katalog einklappen ▴' : 'Katalog ausklappen ▾'; }
    if (speicherLesen(KAT) === '1') katalog.open = false;
    katalog.addEventListener('toggle', function () { katText(); speicherSchreiben(KAT, katalog.open ? '0' : '1'); });
    katbtn.addEventListener('click', function () { katalog.open = !katalog.open; });
    katText(); render();
    return {toggle: toggle, preset: function (value) { sel = value === '' ? [] : value.split(','); save(); }};
  }

  function kopfFuellen(teile) {
    const zahlen = d.getElementById('ks-kopfzahlen');
    [['w_kpi', 'Wartende'], ['h_kpi', 'Handgriffe'],
      ['wv_kpi', 'Fällige Wiedervorlagen'], ['hp_kpi', 'Halte-Protokolle']].forEach(function (eintrag) {
      const id = eintrag[0];
      const original = teile.find(function (n) { return n.dataset.id === id; });
      const k = element('a', 'k'); k.href = '#g1';
      k.appendChild(element('span', '', eintrag[1]));
      if (!original || original.dataset.fehlt === 'true') {
        k.dataset.zustand = 'ausgefallen';
        k.appendChild(element('b', '', 'noch keine Daten · Teil fehlt: ' + id));
      } else {
        k.dataset.zustand = original.dataset.zustand;
        k.dataset.quelle = original.dataset.quelle;
        if (original.hasAttribute('data-erzeugt')) k.dataset.erzeugt = original.dataset.erzeugt;
        const num = original.querySelector('.num');
        k.appendChild(element('b', '', num ? num.textContent : 'noch keine Daten'));
        if (original.hasAttribute('data-erzeugt')) k.appendChild(element('span', 'ks-alter'));
      }
      zahlen.appendChild(k);
    });
    const ro = teile.find(function (n) { return n.dataset.id === 'ro_meld'; });
    const ampel = d.getElementById('ks-ampel');
    if (!ro || ro.dataset.fehlt === 'true') {
      ampel.className = 'amp ampel-unbekannt';
      ampel.textContent = 'Gesamt-Ampel: unbekannt (noch keine Daten · Teil fehlt: ro_meld)';
    } else {
      const num = ro.querySelector('.num');
      const wert = num ? num.textContent : 'unbekannt';
      const bekannt = ro.dataset.zustand === 'ok' && num !== null;
      ampel.className = 'amp ampel-' + (bekannt ? wert : 'unbekannt');
      ampel.textContent = 'Gesamt-Ampel: ' + (bekannt ? wert.toUpperCase() : 'unbekannt (Quelle ausgefallen)');
      ampel.dataset.zustand = ro.dataset.zustand;
      ampel.dataset.quelle = ro.dataset.quelle;
      // V19/V6: auch die Gesamt-Ampel gehört zur Routinen-Quelle; ihr Alter
      // ist nicht das Laufende des Sammlers und darf kein altes Grün verdecken.
      if (ro.hasAttribute('data-erzeugt')) {
        ampel.dataset.erzeugt = ro.dataset.erzeugt;
        ampel.append(' · ', element('span', 'ks-alter'));
      }
    }
  }

  function initialisieren() {
    const host = d.querySelector('.ks-kopf-widget');
    if (!host || !host.querySelector('.cmd') || host.dataset.ksFertig) return;
    const widgets = Array.from(d.querySelectorAll('.ks-widget'));
    host.dataset.ksFertig = '1';
    // Glance begrenzt auch body auf die Viewport-Höhe. Daher am Viewport
    // befestigen, mit gemessenem Platzhalter statt einer zweiten Höhen-Konstante.
    const kommandoleiste = host.querySelector('.cmd');
    kommandoleiste.appendChild(host.querySelector('.ks-schreibfehler'));
    const kopfPlatz = element('div', 'ks-kopf-platz');
    kopfPlatz.setAttribute('aria-hidden', 'true');
    d.body.prepend(kopfPlatz, kommandoleiste);
    new ResizeObserver(function () {
      kopfPlatz.style.height = kommandoleiste.offsetHeight + 'px';
      d.documentElement.style.setProperty('--sm', (kommandoleiste.offsetHeight + 10) + 'px');
    }).observe(kommandoleiste);
    const gastgeber = element('div', 'ks-inhalt');
    if (widgets.length) widgets[0].parentNode.insertBefore(gastgeber, widgets[0]);
    else host.after(gastgeber);
    // Glance rendert bei fehlender Datei seine Fehleranzeige statt des Templates.
    // Originaldiagnosen erhalten, aber Kopf, Bereiche und Katalog trotzdem bauen.
    const fehler = element('details', 'ks-transportfehler');
    fehler.appendChild(element('summary', '', 'Glance: Teile nicht geladen (noch keine Daten)'));
    widgets.filter(function (w) { return !w.querySelector('.teil'); }).forEach(function (w) {
      w.classList.remove('ks-widget'); fehler.appendChild(w);
    });
    if (fehler.children.length > 1) host.appendChild(fehler);
    TEILE.forEach(function (gruppe, i) {
      gruppe.split(' ').forEach(function (id) {
        if (widgets.some(function (w) { const n = w.querySelector('.teil'); return n && n.dataset.id === id; })) return;
        const w = element('div', 'ks-widget');
        const n = element('section', 'panel teil'); n.id = 'p-' + id;
        n.dataset.id = id; n.dataset.area = String(i + 1); n.dataset.fehlt = 'true';
        n.dataset.zustand = 'ausgefallen';
        n.appendChild(element('h2', 'ph', 'Teil fehlt: ' + id));
        n.appendChild(element('p', 'nolese', 'noch keine Daten · Teil fehlt: ' + id));
        w.appendChild(n); widgets.push(w); gastgeber.appendChild(w);
      });
    });
    const teile = widgets.flatMap(function (w) { return Array.from(w.querySelectorAll('.teil')); });
    const modale = element('div', ''); modale.id = 'modale';
    d.querySelectorAll('.ks-widget .mdl').forEach(function (n) { modale.appendChild(n); });
    d.body.appendChild(modale); // Fenster nie klonen, kein unsichtbarer Besitzer im Baukasten.
    // §4 liefert nur offene Tickets, Halte-/Graph-Zeilen können aber auf ein
    // geschlossenes Ticket zeigen. Keine erfundene Ticket-Hülle und kein toter
    // Fenster-Anker: die konkrete Datenlücke bleibt am Verweis sichtbar.
    d.querySelectorAll('a[href^="#m-t"]').forEach(function (a) {
      if (d.getElementById(a.hash.slice(1))) return;
      const hinweis = element('span', 'ks-ticket-fehlt', a.textContent + ' · Ticket-Inhalt nicht im Schnappschuss');
      hinweis.dataset.ticketFehlt = a.hash.slice(1);
      a.replaceWith(hinweis);
    });
    kopfFuellen(teile);
    const nav = kommandoleiste.querySelector('.r2');
    BEREICHE.forEach(function (name, i) {
      const a = element('a', 'tab', (i + 1) + ' · ' + name); a.href = '#g' + (i + 1); nav.appendChild(a);
    });
    if (location.pathname.replace(/\/$/, '') === '/mein-dashboard') {
      dashboard = baueDashboard(teile, gastgeber);
    } else {
      let offen = ['g1']; // Erstbesuch entspricht dem Entwurf, kein Quelldaten-Ersatz.
      const gespeichert = speicherLesen(BEREICHSPEICHER);
      if (gespeichert !== null) {
        try {
          const wert = JSON.parse(gespeichert);
          if (!Array.isArray(wert) || !wert.every(id => /^g([1-9]|1[0-2])$/.test(id))) {
            throw new TypeError('Bereichsauswahl ist ungültig');
          }
          offen = wert;
        } catch (e) { speicherFehler(e); }
      }
      BEREICHE.forEach(function (name, i) {
        const gruppe = element('details', 'ber'); gruppe.id = 'g' + (i + 1);
        gruppe.open = offen.includes(gruppe.id) || location.hash === '#' + gruppe.id;
        gruppe.addEventListener('toggle', function () {
          speicherSchreiben(BEREICHSPEICHER, JSON.stringify(
            Array.from(d.querySelectorAll('.ber[open]'), n => n.id)));
        });
        const summary = element('summary', '', (i + 1) + ' · ' + name);
        const grid = element('div', 'grid'); gruppe.append(summary, grid);
        widgets.filter(function (w) {
          const n = w.querySelector('.teil'); return n && Number(n.dataset.area) === i + 1;
        }).forEach(function (w) { grid.appendChild(w); });
        gastgeber.appendChild(gruppe);
      });
    }
    uhr();
    bereichAnker();
    if (/^#m-/.test(location.hash)) openM(location.hash.slice(1), d.activeElement);
  }

  function bereichAnker() {
    if (!/^#g([1-9]|1[0-2])$/.test(location.hash)) return;
    const ziel = d.getElementById(location.hash.slice(1));
    if (!ziel) return; // Glance-Inhalte sind vor ihrem Abruf noch nicht im DOM.
    if (dashboard) d.getElementById('katalog').open = true;
    else ziel.open = true;
    ziel.scrollIntoView();
  }
  window.addEventListener('hashchange', bereichAnker);

  d.addEventListener('click', function (e) {
    if (e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || !(e.target instanceof Element)) return;
    const a = e.target.closest('a');
    if (a) {
      const h = a.getAttribute('href');
      if (a.classList.contains('mdl-x') || a.classList.contains('mdl-bg')) { e.preventDefault(); closeM(false); return; }
      if (h && h.indexOf('#m-') === 0 && openM(h.slice(1), a)) { e.preventDefault(); return; }
      if (h && /^#g\d+$/.test(h)) {
        const ziel = d.getElementById(h.slice(1));
        if (ziel) {
          if (dashboard) d.getElementById('katalog').open = true; else ziel.open = true;
        }
      }
    }
    if (!dashboard) return;
    const chip = e.target.closest('.chip');
    if (chip) { dashboard.toggle(chip.dataset.id); return; }
    const x = e.target.closest('#dgrid .x');
    if (x) { dashboard.toggle(x.closest('.teil').dataset.id); return; }
    const pre = e.target.closest('.pre');
    if (pre) dashboard.preset(pre.dataset.set);
  });
  d.addEventListener('keydown', function (e) {
    if (!cur) return;
    if (e.key === 'Escape') { e.preventDefault(); closeM(false); }
    if (e.key === 'Tab') {
      const fokus = Array.from(cur.querySelectorAll('a[href]:not([tabindex="-1"]),button:not([disabled]),[tabindex="0"]'));
      const erster = fokus[0], letzter = fokus[fokus.length - 1];
      if (e.shiftKey && d.activeElement === erster) { e.preventDefault(); letzter.focus(); }
      else if (!e.shiftKey && d.activeElement === letzter) { e.preventDefault(); erster.focus(); }
    }
  });
  new MutationObserver(function (ereignisse) {
    if (ereignisse.some(function (e) { return e.addedNodes.length > 0; })) initialisieren();
  }).observe(d.documentElement, {childList: true, subtree: true});
  initialisieren();
  setInterval(uhr, UHR_MS);
  setInterval(erneuern, NEULADEN_MS);
})();
