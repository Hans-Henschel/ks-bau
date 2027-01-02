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
  // G2 R8: 15 min Ersatzwert aus W8 / Auftrag, nur Datenstand gelb.
  const ALTER_WARN_MS = 15 * 60 * 1000;
  // Bestehende Sammler-Kopf-Reißleine V6 (60 min), kein Kachelzustand.
  const ROT_MS = 60 * 60 * 1000;
  // E13: Schlüssel wörtlich aus dem abgenommenen Entwurf 5 b.
  const SPEICHERPLATZ = 'ks_w1_r5b_auswahl_v1';
  const KAT = 'ks_w1_r5b_katalog_zu_v1';
  // Z5: nur eigene Ansicht, keine Wirkung auf Quellen oder andere Browser.
  const BEREICHSPEICHER = 'ks_w3_bereiche_v1';
  const BEREICHE = ['liegt bei Dir', 'Halte-Tafel', 'Worker und Routinen',
    'Modelle und Einteilung', 'Graph-Läufe', 'Tests', 'Kosten und Ertrag',
    'System', 'Hooks und Skripte', 'Tickets', 'Vielleicht vergessen', 'Leistung und Kosten'];
  // §5: Seitenstruktur ist unabhängig vom Erfolg der Glance-Datenabrufe.
  // Keine Ersatzwerte: fehlende Teile werden ausdrücklich als solche gezeigt.
  const TEILE = [
    'w_kpi h_kpi wv_kpi hp_kpi w_tab hg_tab hz_halt hz_alter hz_prot wv_tab wv_art',
    'ht_tafel rb_bot', 'ro_tab ro_faelle ro_meld ro_herz ro_alle ro_nachholen', 'mo_kenn mo_matrix mo_prog mo_konto mo_kz mo_hinweis',
    'gl_tab gl_zahlen gl_aus', 'te_quar te_ci te_mut', 'rk_zahlt rk_voll rk_bringt ke_woche ke_modelle ke_nein ke_merge ke_runden',
    'sy_tacho sy_top5 sy_kenn sy_dienste', 'ho_kenn ho_tab ho_ev sk_tab',
    'ti_zahlen ti_zuletzt ti_marken ti_notw', 'vg_liste vg_ideen',
    'le_tacho le_kenn le_dienste le_tor lf0 lf1 lf3 lf_weg'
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
      const ms = jetzt - Date.parse(n.dataset.laufzeit);
      n.textContent = alterText(ms);
      // W8/K5: optionale Warnschwelle aus dem Template (W5-Park),
      // auch beim offenen Fenster im bestehenden V15-Takt nachziehen.
      if (n.hasAttribute('data-warn-ab-s')) {
        n.parentElement.classList.toggle('warn', ms >= Number(n.dataset.warnAbS) * 1000);
      }
    });
    d.querySelectorAll('[data-erzeugt]').forEach(function (n) {
      const ms = jetzt - Date.parse(n.dataset.erzeugt);
      // §4 system.dienste[].lage / leistung.ziele[].oben: auch eine gesunde
      // Quelle meldet tote Dienste; beide Templates liefern dasselbe Attribut.
      // Mit V6 gemeinsam auswerten, damit jeder Uhr-Takt Dienst-Rot erhält.
      const ausfall = n.dataset.zustand === 'ausgefallen' || n.dataset.dienstAusfall === 'true' || schreibfehler.has(n.dataset.quelle);
      const warnAb = n.hasAttribute('data-warn-ab-s') ? Number(n.dataset.warnAbS) * 1000 : ALTER_WARN_MS;
      n.classList.remove('ks-alt');
      n.classList.toggle('ks-rot', ausfall);
      n.querySelectorAll('.ds').forEach(function (stand) {
        stand.classList.toggle('pill', !ausfall && ms >= warnAb);
        stand.classList.toggle('warn', !ausfall && ms >= warnAb);
      });
      n.querySelectorAll('.ks-alter').forEach(function (a) { a.textContent = alterText(ms); });
    });
    // W18 E2: die Abschnitte der Leitstand-Seite sind keine Startseiten-Bereiche (kein Bereichs-Kopf).
    if (!istLeitstand()) bereichKoepfe();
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

  // W8 G1 R1-R7: ausschließlich Anzeige, Quell-JSON und Fenster bleiben vollständig.
  function kurzDatum(text) {
    return text.replace(/(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?/g,
      function (_, jahr, monat, tag, stunde, minute) { return tag + '.' + monat + '. ' + stunde + ':' + minute; })
      .replace(/\b\d{4}-(\d{2})-(\d{2})\b/g, function (_, monat, tag) { return tag + '.' + monat + '.'; });
  }

  function formatiereZahl(text, label) {
    if (/^(nr|ticket)$/i.test(label.trim()) || !/^-?\d+(?:\.\d+)?$/.test(text.trim())) return text;
    const n = Number(text);
    // R3: Prozent ganzzahlig, GB eine Nachkommastelle (Auftrag G1).
    const stellen = /gb/i.test(label) ? 1 : /prozent|percent|%|cpu|gesamt-last/i.test(label) ? 0 : Number.isInteger(n) ? 0 : 1;
    return n.toLocaleString('de-DE', {minimumFractionDigits: stellen, maximumFractionDigits: stellen})
      .replace(/\./g, '\u202f');
  }

  function tabellieren(dlListe, elternteil) {
    const zeilen = dlListe.map(function (dl) {
      return Array.from(dl.querySelectorAll(':scope > dt'), function (dt) {
        return [dt.textContent.trim(), dt.nextElementSibling];
      });
    });
    let keys = Array.from(new Set(zeilen.flatMap(row => row.map(paar => paar[0]))));
    if (elternteil.dataset.id === 'vg_ideen') keys = ['nr', 'titel', 'alter_tage'];
    const table = element('table', 'tbl dense g1-tabelle');
    const head = element('thead', ''), tr = element('tr', '');
    keys.forEach(key => tr.appendChild(element('th', '', key === 'alter_tage' ? 'Alter' : key === 'nr' ? 'Nr' : key === 'titel' ? 'Titel' : key)));
    head.appendChild(tr); table.appendChild(head);
    const body = element('tbody', '');
    zeilen.forEach(function (row) {
      const tr = element('tr', '');
      keys.forEach(function (key) {
        const td = element('td', '');
        const paar = row.find(p => p[0] === key);
        if (paar) Array.from(paar[1].childNodes).forEach(n => td.appendChild(n.cloneNode(true)));
        else td.textContent = '—';
        // K8: Die kompakte Ideen-Tabelle behält den Original-Link aus der Quelle.
        if (elternteil.dataset.id === 'vg_ideen' && key === 'nr') {
          const url = row.find(p => p[0] === 'url');
          const original = url && url[1].querySelector('a[href]');
          if (original) {
            const link = original.cloneNode(false);
            while (td.firstChild) link.appendChild(td.firstChild);
            td.appendChild(link);
          }
        }
        tr.appendChild(td);
      }); body.appendChild(tr);
    });
    table.appendChild(body); return table;
  }

  // G2 R10: Plaintext-Ausgabe, niemals Quelltext als HTML interpretieren.
  function lesetext(text) {
    return text.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      .replace(/\*\*/g, '').replace(/`+/g, '').replace(/(^|\s)#{2,6}\s*/g, '$1');
  }

  function beschriftung(text) {
    const namen = {review_faellig: 'Review fällig', messweg_fehlt: 'Messweg fehlt',
      review_fehlt: 'Review fehlt', review_unlesbar: 'Review unlesbar',
      ohne_ende_ungeprueft: 'Ohne Ende (ungeprüft)',
      ausloeser_fehlt: 'Auslöser fehlt', messweg_unlesbar: 'Messweg unlesbar',
      messweg_ungemessen: 'Messweg ungemessen', alter_tage: 'Alter in Tagen',
      frei_gb: 'Frei in GB', laufwerk: 'Laufwerk', job: 'Job', lage: 'Lage',
      intervall: 'Intervall', scrape_s: 'Abruf (s)', info: 'Info',
      // D2(2), kurze Tabellenkoepfe nach Entwurf; Volltitel bleibt im title.
      'Kennung': 'ID', 'Tage überfällig': 'Überf.', 'Zeile': 'Z.',
      'Hersteller': 'Firma', 'Letzter Lauf': 'Zuletzt', 'Nächster Lauf': 'Nächster',
      'Eingeschränkt': 'Eingeschr.', 'Jüngster Start': 'Start'};
    if (namen[text]) return namen[text];
    if (/^[a-zäöü]+(?:_[a-zäöü0-9]+)+$/.test(text)) {
      const lesbar = text.replace(/_/g, ' ');
      return lesbar.charAt(0).toUpperCase() + lesbar.slice(1);
    }
    return text;
  }

  function verteilungen(teil) {
    const verteilt = teil.dataset.art === 'gruppen' || teil.dataset.art === 'einordnung';
    const objekte = ['wv_art', 'ti_marken', 'mo_prog', 'mo_konto'].includes(teil.dataset.id);
    const quellen = verteilt ? teil.querySelectorAll('.pb table') : objekte ? teil.querySelectorAll('.g1-objekt') : [];
    quellen.forEach(function (quelle) {
      const rows = quelle.matches('table') ? Array.from(quelle.querySelectorAll('tbody tr'), tr =>
        [tr.cells[0]?.textContent.trim(), tr.cells[1]?.textContent.trim()]) :
        Array.from(quelle.children, n => [n.querySelector('span').textContent.trim(), n.querySelector('b').textContent.trim()]);
      const werte = rows.filter(r => /^\d[\d\s\u202f]*$/.test(r[1] || '') && !/^Keine Einträge/.test(r[0]));
      if (!werte.length) return;
      // R13: 0–100 % relativ zum größten sichtbaren Wert, keine Mindestlänge.
      // Top 5 wird schon im gemeinsamen Template begrenzt (W8 §2), nie hier.
      const max = Math.max(...werte.map(r => Number(r[1].replace(/\s/g, ''))));
      const chart = element('div', 'verteilung');
      chart.setAttribute('role', 'list');
      werte.forEach(function (r) {
        const row = element('div', 'balken'); row.setAttribute('role', 'listitem');
        const label = element('span', 'balken-label', beschriftung(r[0])); label.title = r[0];
        const spur = element('span', 'spur'), fill = element('span', 'fuellung');
        fill.style.width = (max ? 100 * Number(r[1].replace(/\s/g, '')) / max : 0) + '%';
        spur.appendChild(fill); spur.setAttribute('aria-hidden', 'true');
        row.append(label, spur, element('b', 'num', r[1])); chart.appendChild(row);
      });
      quelle.replaceWith(chart);
    });
  }

  function kompakteFakten(teil) {
    const pb = teil.querySelector('.pb');
    if (!pb) return;
    // Datentabellen/-listen sind kein Kennzahl-Kasten. Leere, nach dem globalen
    // Top-5-Budget nicht mehr ausgegebene Gruppen erhalten keinen leeren Rahmen.
    pb.querySelectorAll('.facts > .ks-listendaten').forEach(function (block) {
      const label = block.querySelector(':scope > span');
      // W14 E8 (Beispiel 12): ein Block, der nur „Keine Einträge." trägt, bleibt stehen;
      // Blöcke mit „Quelle liefert dazu nichts" verhalten sich wie bisher (kein Rahmen).
      const leerzeile = block.querySelector('.nolese');
      const leer = leerzeile && leerzeile.textContent.trim() === 'Keine Einträge.';
      if (!block.querySelector('td, li, .verteilung, .num') && !leer) { block.remove(); return; }
      block.className = 'datenblock';
      if (label) { label.className = 'mini'; label.title = label.textContent; }
      block.parentElement.before(block);
    });
    const gruppen = Array.from(pb.querySelectorAll(':scope > .facts'));
    if (gruppen.length) {
      const facts = gruppen[0];
      gruppen.slice(1).forEach(function (g) {
        Array.from(g.children).forEach(n => facts.appendChild(n)); g.remove();
      });
      if (facts.children.length) {
        facts.classList.add('kennzahlen');
        Array.from(facts.children).forEach(n => n.classList.add('k'));
        const stand = pb.querySelector(':scope > .ds');
        if (stand) stand.after(facts);
        // W12 Lauf22(c): der Stand zog in den Kopf. Die Fakten behalten
        // ihre alte Position vor Datenbloecken, nicht hinter der Tabelle.
        else if (teil.querySelector('.ph > .kopfstand')) pb.prepend(facts);
      } else facts.remove();
    }
    teil.querySelectorAll('.pb p, .pb > h3, .datenblock > .mini').forEach(function (n) {
      if (n.classList.contains('ks-fehler')) return;
      n.classList.add('erklaerung'); n.title = n.textContent.trim();
    });
  }

  function formregeln(teile) {
    teile.forEach(function (teil) {
      teil.classList.add('ks-kompakt');
      // Homogene Datensätze werden eine Tabelle, nicht fünf Tabellen pro Idee.
      teil.querySelectorAll('.pb ul, .pb ol').forEach(function (liste) {
        if (liste.closest('.mdl')) return;
        const dls = Array.from(liste.querySelectorAll(':scope > li > dl'));
        if (dls.length) liste.replaceWith(tabellieren(dls, teil));
      });
      teil.querySelectorAll('.pb dl').forEach(function (dl) {
        if (dl.closest('.mdl')) return;
        const paare = Array.from(dl.querySelectorAll(':scope > dt'));
        if (paare.every(dt => /^-?\d+(?:\.\d+)?$/.test(dt.nextElementSibling.textContent.trim()))) {
          const facts = element('div', 'facts g1-objekt');
          paare.forEach(function (dt) {
            const k = element('div', '');
            k.append(element('span', '', dt.textContent), element('b', 'num', dt.nextElementSibling.textContent));
            facts.appendChild(k);
          }); dl.replaceWith(facts);
        } else dl.replaceWith(tabellieren([dl], teil));
      });
      // CPU/RAM-Ranglisten sind ebenso echte Tabellen, keine 'Name: Wert'-Liste.
      if (teil.dataset.id === 'sy_top5') teil.querySelectorAll('.pb ol').forEach(function (liste) {
        const table = element('table', 'tbl dense'), head = element('thead', ''), body = element('tbody', '');
        head.innerHTML = '<tr><th>Gruppe</th><th>Wert</th></tr>';
        Array.from(liste.children).forEach(function (li) {
          const m = li.textContent.match(/^(.+):\s*([\d.]+)\s+(Kerne|GB)$/);
          const row = element('tr', '');
          if (m) row.append(element('td', '', m[1]), element('td', '', formatiereZahl(m[2], m[3]) + ' ' + m[3]));
          else row.appendChild(element('td', '', li.textContent));
          body.appendChild(row);
        }); table.append(head, body); liste.replaceWith(table);
      });
      // Einordnung hatte 'Marke: Zahl'-Listen: echte Spalten statt Rohtext.
      // W9 G: ks-lf-werte ist bereits die typisierte Zahlen-/Balkenanzeige
      // (Plan G: anteil, SVG V1/CSS V2). Ein erneutes Tabellieren verliert
      // Balken und den Z2-Konsumentenvertrag .ks-lf-werte>li.
      // B6: .rb-liste trägt Uhrzeiten (HH:MM) am Zeilenende, keine 'Marke: Zahl'-Liste.
      teil.querySelectorAll('.pb ul:not(.ks-lf-werte):not(.rb-liste)').forEach(function (liste) {
        if (liste.closest('.mdl')) return;
        const rows = Array.from(liste.children);
        if (!rows.length || !rows.every(li => /^.+:\s*\d+\s*$/.test(li.textContent))) return;
        const dl = element('dl', '');
        rows.forEach(function (li) {
          const m = li.textContent.match(/^(.+):\s*(\d+)\s*$/);
          dl.append(element('dt', '', m[1]), element('dd', '', m[2]));
        });
        // Marken sind Zeilen, nicht eine extrem breite Zeile pro Marke.
        const table = element('table', 'tbl dense');
        const head = element('thead', ''); head.innerHTML = '<tr><th>Marke</th><th>Anzahl</th></tr>';
        const body = element('tbody', '');
        Array.from(dl.querySelectorAll('dt')).forEach(function (dt) {
          const row = element('tr', ''); row.append(element('td', '', dt.textContent), element('td', 'num', dt.nextElementSibling.textContent)); body.appendChild(row);
        }); table.append(head, body); liste.replaceWith(table);
      });
      if (!teil.querySelector('.ds')) {
        teil.querySelector('.pb, .nolese')?.appendChild(element('div', 'ds', 'Stand nie'));
      }
      teil.querySelectorAll('.pb td, .pb th, .pb p, .pb li, .pb .facts span, .pb .facts b, .pb .ds, .pb .nolese > span, .pb .nolese > b').forEach(function (n) {
        if (n.closest('.mdl')) return;
        // W12 E2: strukturierte Meldungen und Original-Tooltips stammen aus
        // dem Template. Nicht erneut beschriften, als Pfad kürzen oder glätten.
        if (n.closest('[data-w12-meldungen]')) {
          // W14 E7: Original stammt aus der Vorlage, nicht aus dem gekürzten Zellentext.
          // Kein Ersatztext: eine fehlende Originalangabe muss sichtbar prüfbar bleiben.
          return;
        }
        // W12 Lauf 11: Bereich-7-Label/Wert und Original-title kommen
        // aus dem Template; kein erneutes Zusammenziehen ohne Doppelpunkt.
        if (n.closest('[data-w12-werte]')) return;
        // Template-Koepfe behalten den bisherigen Quellschluessel im Tooltip.
        if (n.matches('th') && n.closest('[data-w12-listen]')) return;
        // Lauf 12: System-Ranglisten sind Template-Tabellen. Dieselbe
        // Anzeige wie die bisherige ol-Umwandlung, Original bleibt im title.
        if (n.matches('td[data-w12-zahl]')) {
          n.textContent = formatiereZahl(n.dataset.w12Zahl, n.dataset.w12Einheit) + ' ' + n.dataset.w12Einheit;
          return;
        }
        if (n.closest('.b1-tab, .b1-bal')) {
          // E22/LB9: nur Markdown entfernen, Volltext-title und Köpfe behalten.
          const walker = d.createTreeWalker(n, NodeFilter.SHOW_TEXT);
          const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
          nodes.forEach(function (text) { text.textContent = lesetext(text.textContent); });
          return;
        }
        const voll = n.textContent.trim();
        n.title = voll;
        const walker = d.createTreeWalker(n, NodeFilter.SHOW_TEXT);
        const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
        nodes.forEach(function (text) { text.textContent = kurzDatum(lesetext(text.textContent)); });
        // D2(2): strukturierte Kopfzellen (Rollen-Raster) niemals mit
        // textContent plattdruecken: sonst laufen fuenf Titel ineinander.
        if (n.matches('th, .facts span') && !n.children.length) n.textContent = beschriftung(n.textContent.trim());
        if (/^(Zweck nicht dokumentiert|Quelle liefert dazu nichts)$/.test(voll)) {
          n.textContent = '—'; n.classList.add('muted');
        }
        if (n.matches('td')) {
          const th = n.closest('table').querySelectorAll('thead th')[n.cellIndex];
          const label = th ? th.textContent : '';
          // Nur Dateispalten kürzen; niemals einen beliebigen Satz als Pfad deuten.
          if (/hülle|skript|pfad|datei|beleg/i.test(label) && !n.querySelector('a')) {
            const m = voll.match(/([^/\\\s"']+\.(?:sh|py|md|json|jsonl|yml))(?=["'\s:]|$)/);
            if (m) { n.textContent = m[1]; n.classList.add('mono'); }
          }
          if (!n.children.length) n.textContent = formatiereZahl(n.textContent, label);
        } else if (n.matches('.facts b')) {
          n.textContent = formatiereZahl(n.textContent, n.parentElement.querySelector('span')?.textContent || '');
        }
      });
      teil.querySelectorAll('.tbl').forEach(function (table) {
        // W9 C: Template-colgroup ist massgeblich, niemals mit TH-Gewichten
        // ueberschreiben. JS-erzeugte Quelllisten folgen demselben Vertrag:
        // Text 55 %, Kennung <=9ch / Alter <=7ch / Pille <=10ch (Plan C).
        const heads = Array.from(table.querySelectorAll('thead th'));
        let text = heads.findIndex(th => /zweck|titel|frage|info|text|handgriff|auslöser|^name$/i.test(th.textContent));
        if (text < 0) text = 0;
        if (!table.querySelector('colgroup')) {
          const cols = element('colgroup', '');
          heads.forEach(function (th, i) {
            const col = element('col', '');
            col.style.width = i === text ? '55%' : /alter|tage/i.test(th.textContent) ? '7ch' : /lage|status|stellung/i.test(th.textContent) ? '10ch' : '9ch';
            cols.appendChild(col);
          });
          table.prepend(cols);
        }
        if (teil.dataset.form === 'karte') {
          table.classList.add('karte');
          Array.from(table.tBodies).forEach(body => Array.from(body.rows).forEach(function (row) {
            const haupt = Array.from(row.cells).findIndex(n => n.classList.contains('karte-text'));
            Array.from(row.cells).forEach(function (td, i) {
              td.classList.add(i === (haupt < 0 ? text : haupt) ? 'karte-text' : 'karte-meta');
            });
          }));
        }
      });
      teil.querySelectorAll('.legend span').forEach(function (n) {
        n.title = n.textContent; n.textContent = beschriftung(n.textContent);
      });
      verteilungen(teil);
      kompakteFakten(teil);
      if (teil.dataset.form === 'karte') {
        teil.querySelectorAll('.top5 > li').forEach(n => n.classList.add('karte-eintrag'));
        if (teil.dataset.id === 'vg_liste') teil.querySelectorAll('.facts > div').forEach(function (n) {
          n.classList.add('karte-eintrag');
          n.querySelector('span')?.classList.add('karte-text');
          n.querySelector('b')?.classList.add('karte-meta');
        });
      }
      // R6: dokumentierte Skripte vor undokumentierten, stabiler Quellrang.
      if (teil.dataset.id === 'sk_tab') {
        const body = teil.querySelector('tbody');
        if (body) Array.from(body.rows).sort((a, b) => Number(a.textContent.includes('—')) - Number(b.textContent.includes('—'))).forEach(row => body.appendChild(row));
      }
    });
  }

  function bereichKoepfe() {
    d.querySelectorAll('.ber').forEach(function (gruppe) {
      const teile = Array.from(gruppe.querySelectorAll('.teil'));
      const kopf = gruppe.querySelector('summary');
      const quelle = teile.find(n => n.querySelector('.num') && n.dataset.erzeugt);
      // W10 Runde 5: Wochenwert statt leerer generischer Kennzahl.
      // Ohne beschlossene Schwellen bleibt dieser Bereich neutral (info).
      const woche = teile.find(n => n.dataset.id === 'ke_woche');
      // W13 E5b: zusaetzliche Kopfzahl, die bestehende Wochenzahl bleibt.
      if (gruppe.id === 'g7') {
        let bekannt = kopf.querySelector('.rk-bekannt');
        if (!bekannt) {
          bekannt = element('span', 'rk-bekannt');
          kopf.insertBefore(bekannt, kopf.querySelector('.kz'));
        }
        const zahlkopf = gruppe.querySelector('#p-rk_zahlt .rk-kopf');
        bekannt.replaceChildren();
        if (zahlkopf) {
          for (const kind of zahlkopf.childNodes) bekannt.appendChild(kind.cloneNode(true));
        } else bekannt.textContent = 'Quelle nicht lesbar: Preisliste';
      }
      const zahl = woche ? woche.querySelector('.ks-lf-text') : quelle?.querySelector('.num');
      const routinenAmpel = teile.find(n => n.dataset.id === 'ro_meld')?.querySelector('.num')?.textContent.trim();
      const zustand = routinenAmpel === 'rot' || teile.some(n => n.classList.contains('ks-rot') || n.dataset.zustand === 'ausgefallen') ? 'bad' : routinenAmpel === 'gelb' || teile.some(n => n.classList.contains('ks-alt')) ? 'warn' : teile.some(n => n.dataset.zustand === 'ok') && !woche ? 'ok' : 'info';
      kopf.querySelector('.pill').className = 'pill ' + zustand;
      kopf.querySelector('.pill').textContent = zustand;
      kopf.querySelector('.kz b').textContent = zahl ? zahl.textContent : '—';
      // B7: Bereich 1 hat ein kurzes Kopfetikett; der KPI-Langtext bleibt in der Kachel.
      const label = gruppe.id === 'g1' ? 'Wartende' : woche && zahl ? 'erfasst · Kosten der Woche' : zahl?.parentElement.querySelector('span')?.textContent;
      if (woche) {
        let pille = kopf.querySelector('.rk-wochenpille');
        if (!pille) { pille = element('span', 'pill mute rk-wochenpille'); }
        kopf.querySelector('.kz').appendChild(pille);
        pille.textContent = woche.querySelector('.rk-quellpille')?.dataset.kopfPille || 'Quelle nicht lesbar';
      }
      kopf.querySelector('.kz span').textContent = label || '';
      // D2(4): aus den sieben echten Stellungszeilen, keine neue Quelle und
      // keine Aenderung der ht_tafel-Logik. Fehler => weiterhin kein Zaehler.
      const tafel = gruppe.querySelector('#p-ht_tafel[data-zustand="ok"]');
      const schalter = tafel ? Array.from(tafel.querySelectorAll('.ks-schalter .ks-stellung')) : [];
      if (schalter.length) {
        const aus = schalter.filter(n => n.classList.contains('ks-stellung-aus')).length;
        const an = schalter.filter(n => n.classList.contains('ks-stellung-an')).length;
        const semi = schalter.filter(n => n.classList.contains('ks-stellung-semi')).length;
        kopf.querySelector('.kz b').textContent = String(aus);
        kopf.querySelector('.kz span').textContent = 'Schalter aus · ' + an + ' an' + (semi ? ' · ' + semi + ' semi' : '');
      }
      const hinweis = teile.flatMap(n => Array.from(n.querySelectorAll('.ks-fehler, .nolese > span:not(.ds)'))).find(n => n.textContent.trim());
      const quellSatz = teile.find(n => n.querySelector('.kopfsatz') && n.dataset.zustand === 'ok')?.querySelector('.kopfsatz');
      const satz = schalter.length ? 'Wirksame Halte-Tafel · sieben Schalter, feste Halte bleiben fest an' : lesetext(quellSatz ? quellSatz.textContent.trim() : hinweis ? hinweis.textContent.trim() : 'Noch keine auswertbaren Daten');
      kopf.querySelector('.satz').textContent = satz;
      kopf.querySelector('.satz').title = satz;
      const zeiten = teile.filter(n => n.dataset.erzeugt).map(n => n.dataset.erzeugt).sort();
      // Ältester Teilstand: der Bereich darf keine jüngere Gesamtfrische vortäuschen.
      kopf.querySelector('.stand').textContent = zeiten.length ? 'Stand ' + kurzDatum(zeiten[0]) + ' · ' + alterText(Date.now() - Date.parse(zeiten[0])) : 'Stand nie';
    });
  }

  let detailMerken = null;
  let letzteDetailEingabe = -Infinity;
  // W14 E3(b): 30 s = ⚠ BAUCH laut Bauplan W14; danach verhindert ein
  // liegengebliebener Cursor das reguläre Neuladen nicht mehr. Kein Datenschnitt.
  const EINGABERUHE_MS = 30_000;
  const LEITSTAND_TEXTFELD = '#leitstand input[type="text"], #leitstand input[type="search"]';
  let nachholenTimer = null;
  let nachholenOffen = false;
  function detailEingabe() {
    letzteDetailEingabe = Date.now();
    if (nachholenOffen) nachholenPlanen();
  }
  function nachholenPlanen() {
    clearTimeout(nachholenTimer);
    // E4: dieselben 30 s Eingaberuhe wie E3; kein zusätzlicher Takt/Timeout.
    nachholenTimer = setTimeout(erneuern, Math.max(0, EINGABERUHE_MS - (Date.now() - letzteDetailEingabe)));
  }
  function erneuern() {
    // E8c: dieser eine Einstieg deckt Takt, Sichtbarwerden und Fenster zu ab.
    // Auch beim Dienstausfall schuetzen offene Felder ihren ungespeicherten Text.
    if (location.pathname.replace(/\/$/, '') === '/rk_zahlt-detail' &&
        d.documentElement.dataset.aboEingabe) return;
    // Verdeckte Detailseiten behalten ihr DOM: requestAnimationFrame kann dort
    // ruhen, sodass weitere Takte sonst die noch ausstehende Leseposition samt
    // Fokus/Cursor überschreiben würden. Die Rückkehr holt einen alten Stand nach.
    // W18 E2: der Leitstand merkt seine Ansicht ebenso und verhält sich gleich.
    if (merktAnsicht() && d.hidden) return;
    if (merktAnsicht() &&
        d.activeElement?.matches('.dl-bedienung input[type="search"], .dl-bedienung select, ' + LEITSTAND_TEXTFELD) &&
        Date.now() - letzteDetailEingabe < EINGABERUHE_MS) {
      if (nachholenOffen) nachholenPlanen();
      return;
    }
    if (!cur) {
      nachholenOffen = false;
      clearTimeout(nachholenTimer);
      if (detailMerken) detailMerken();
      window.location.reload();
    }
  }

  function istLeitstand() {
    return location.pathname.replace(/\/$/, '') === '/leitstand';
  }

  function merktAnsicht() {
    return istLeitstand() || location.pathname.replace(/\/$/, '').endsWith('-detail');
  }

  // W18 E2/E4: Tippen in einem Textfeld des Leitstands zählt wie Tippen auf den Detailseiten.
  ['focusin', 'pointerdown', 'keydown', 'input'].forEach(ereignis => {
    d.addEventListener(ereignis, e => { if (e.target.matches?.(LEITSTAND_TEXTFELD)) detailEingabe(); });
  });

  // E3e: dieselbe Altersgrenze wie der bestehende Takt (NEULADEN_MS, 5 min).
  // Detailseiten und Leitstand holen beim Sichtbarwerden nach; Fenster/Eingaberuhe gelten weiter.
  d.addEventListener('visibilitychange', () => {
    if (!d.hidden && merktAnsicht() &&
        Date.now() - GELADEN_UM > NEULADEN_MS) {
      nachholenOffen = true;
      erneuern();
    }
  });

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
      ['Wartende + Token', 'w_kpi,w_tab,ke_woche,ke_modelle,lf0'],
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
    katalog.appendChild(element('summary', '', 'Katalog · ' + TEILE.join(' ').split(' ').length + ' Teile'));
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
    // E13: nur die Kostenfenster, kein Netz und keine Änderung der Startkacheln.
    // Erst Textknoten sammeln: beim Ersetzen wird der TreeWalker nicht erweitert.
    d.querySelectorAll('#m-lf0, #m-lf1, #m-lf3').forEach(function (fenster) {
      const walker = d.createTreeWalker(fenster, NodeFilter.SHOW_TEXT);
      const texte = [];
      while (walker.nextNode()) texte.push(walker.currentNode);
      texte.forEach(function (text) {
        if (text.parentElement.closest('[data-e13-zeit]')) return;
        const muster = /\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})/g;
        const teile = d.createDocumentFragment();
        let ende = 0, ersetzt = false;
        for (const treffer of text.textContent.matchAll(muster)) {
          const zeit = new Date(treffer[0]);
          if (!Number.isFinite(zeit.getTime())) continue;
          // Date normalisiert z. B. den 31. Februar. Solche Rohwerte nicht umdeuten.
          const tag = treffer[0].slice(0, 10);
          const kalender = new Date(tag + 'T00:00:00Z');
          if (!Number.isFinite(kalender.getTime()) || kalender.toISOString().slice(0, 10) !== tag) continue;
          teile.append(text.textContent.slice(ende, treffer.index));
          const span = d.createElement('span');
          const zwei = n => String(n).padStart(2, '0');
          span.textContent = zwei(zeit.getDate()) + '.' + zwei(zeit.getMonth() + 1) + '. ' +
            zwei(zeit.getHours()) + ':' + zwei(zeit.getMinutes());
          span.title = 'Original: ' + treffer[0];
          span.dataset.e13Zeit = '1';
          teile.append(span);
          ende = treffer.index + treffer[0].length;
          ersetzt = true;
        }
        if (ersetzt) {
          teile.append(text.textContent.slice(ende));
          text.replaceWith(teile);
        }
      });
    });
    // W8: Detail-Seiten sind vollständige Leseansichten, kein Baukasten.
    if (location.pathname.replace(/\/$/, '').endsWith('-detail')) {
      const teil = d.querySelector('.teil');
      if (teil && !teil.dataset.ksFertig) {
        // W13 E6b: nur die acht Bereich-7-Seiten, Textknoten statt innerHTML.
        // Browser-Ortszeit samt Sommerzeit; Rohattribute/Sortierwerte bleiben erhalten.
        if (TEILE[6].split(' ').includes(teil.dataset.id)) {
          d.querySelectorAll('.detail-kopf, .rk-seite').forEach(function (wurzel) {
            const walker = d.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const text = walker.currentNode;
              text.textContent = text.textContent.replace(
                /\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})/g,
                function (iso) {
                  const zeit = new Date(iso);
                  if (!Number.isFinite(zeit.getTime())) return iso;
                  const zwei = n => String(n).padStart(2, '0');
                  return zwei(zeit.getDate()) + '.' + zwei(zeit.getMonth() + 1) + '. ' +
                    zwei(zeit.getHours()) + ':' + zwei(zeit.getMinutes());
                });
            }
          });
        }
        teil.dataset.ksFertig = '1';
        const speicherplatz = 'ks-detail:' + location.pathname;
        let stand = null;
        try {
          const gemerkt = window.sessionStorage.getItem(speicherplatz);
          // Auch ohne Liste (z. B. Quellausfall) den einmaligen Zustand verbrauchen.
          window.sessionStorage.removeItem(speicherplatz);
          stand = JSON.parse(gemerkt);
        } catch (e) { console.warn('Cockpit: Detailansicht nicht lesbar', e); }
        const liste = teil.querySelector('.detail-liste');
        const bedienung = teil.querySelector('.dl-bedienung');
        // Quellausfall ohne Listenbedienung: nur den Listen-Zweig auslassen,
        // nicht die übrige Initialisierung und die Altersanzeige unten.
        if (liste && bedienung) {
          // W14 E2: nur Ansicht; feste Quellposition bricht jeden Gleichstand.
          // Dieselben Knoten wandern, open/hidden und laufende Suche bleiben erhalten.
          const gruppen = Array.from(liste.querySelectorAll('.dl-gruppe'));
          const eintraege = Array.from(liste.querySelectorAll('.dl-eintrag'));
          // W14 E7 (Nachbesserung): aufgeklappte Meldungen ohne Fall (außerhalb der Liste)
          // überstehen das Neuladen; Kennung ist Art, Volltext ohne laufende „seit N min“
          // und das wievielte Vorkommen — nicht der Platz, und der laufende Minutenzähler
          // (worker_tafel.py) schließt die Meldung nicht.
          const meldungen = Array.from(teil.querySelectorAll('.rm-meldung'));
          const meldungsArt = e => (e.querySelector('.rm-art')?.getAttribute('title') || '').replace(/^Original: /, '');
          const meldungsText = e => (e.querySelector('.rm-kurz')?.textContent ?? '').replace(/\bseit\s+\d+\s+min\b/g, 'seit min');
          const meldungenMitNummer = () => {
            const gesehen = new Map();
            return meldungen.map(e => {
              const k = JSON.stringify([meldungsArt(e), meldungsText(e)]);
              const n = gesehen.get(k) || 0;
              gesehen.set(k, n + 1);
              return [k, n];
            });
          };
          const jeGruppe = new Map(gruppen.map(g => [g, Array.from(g.querySelectorAll('.dl-eintrag'))]));
          // E6: Marken-Wörter kommen aus der Vorlage "wort", nicht aus einer zweiten Wortliste.
          const suchwerte = new Map(eintraege.map(e => [e, Array.from(e.querySelectorAll('.dl-suchwert'), f =>
            (f.dataset.inhalt + (f.dataset.wortAusText ? ' ' + f.textContent : '')).toLocaleLowerCase('de'))]));
          const sortwerte = new Map(eintraege.map(e => [e, new Map(Array.from(e.querySelectorAll('.dl-sortwert'), f => [f.dataset.wert, f.dataset.inhalt]))]));
          const suche = bedienung.querySelector('input[type="search"]');
          const auswahl = bedienung.querySelector('.dl-reihenfolge');
          const filter = Array.from(bedienung.querySelectorAll('.dl-filter'));
          const filterId = f => f.dataset.auswahl || '';
          // E5: je Auswahl getrennte Wertmengen, UND über alle Auswahlen.
          // Der bisherige Markenfilter (ohne Kennung) bleibt unverändert dynamisch.
          const filterwerte = new Map(filter.map(f => [f, new Map(eintraege.map(e => [e,
            Array.from(e.querySelectorAll('.dl-filterwert')).filter(w => (w.dataset.auswahl || '') === filterId(f)).map(w => w.dataset.inhalt)]))]));
          filter.filter(f => !f.dataset.auswahl || f.dataset.dynamisch === 'true').forEach(f => {
            const woerter = new Map();
            eintraege.forEach(e => e.querySelectorAll('.dl-filterwert').forEach(w => {
              // Leer ist bereits die Alle-Option, kein eigener Filterwert.
              if (w.dataset.inhalt && (w.dataset.auswahl || '') === filterId(f)) woerter.set(w.dataset.inhalt, w.dataset.wortAusText ? w.textContent.trim() : w.dataset.wort || w.dataset.inhalt);
            }));
            Array.from(woerter).sort((a, b) => a[1].localeCompare(b[1], 'de')).forEach(([wert, wort]) => {
              const o = d.createElement('option'); o.value = wert; o.textContent = wort;
              if (teil.dataset.id === 'ti_zuletzt') o.title = 'Original: ' + wert;
              f.appendChild(o);
            });
          });
          const pos = n => Number(n.dataset.pos);
          // W14 E7/E8: E7-/E8-Einträge tragen ihren festen Schlüssel aus der
          // Vorlage (u. a. lauf_id für Graph-Läufe, merkfelder für E8) als
          // Daten-Attribut; Sonderfälle ohne Ordner-Angabe entfallen.
          const identitaet = e => e.dataset.schluessel !== undefined
            ? JSON.stringify(['e7', e.dataset.schluessel])
            : JSON.stringify([
              e.dataset.nr, e.querySelector('.dl-roh')?.textContent,
              e.querySelector('.dl-original')?.getAttribute('href') || suchwerte.get(e)
            ]);
          const textvergleich = new Intl.Collator('de', {sensitivity: 'base'});
          const sortfeld = () => auswahl.selectedOptions[0];
          function wert(e) {
            const roh = sortwerte.get(e).get(auswahl.value);
            if (roh === undefined || roh === '') return null;
            const art = sortfeld().dataset.art;
            const v = art === 'zahl' ? Number(roh) : art === 'zeit' ? Date.parse(roh) : roh;
            return typeof v === 'number' && !Number.isFinite(v) ? null : v;
          }
          let vorSuche = null;
          let wiederherstellungOffen = Boolean(stand);
          detailMerken = () => {
            try {
              // E3e: vor dem ersten sichtbaren Bild gehört Fokus/Scroll noch zum
              // alten Stand. Beim sofortigen Nachladen diesen unverändert weiterreichen.
              window.sessionStorage.setItem(speicherplatz, JSON.stringify(wiederherstellungOffen ? stand : {
                suche: suche.value, reihenfolge: auswahl.value,
                filter: Object.fromEntries(filter.map(f => [filterId(f), f.value])), ansicht: liste.dataset.ansicht,
                scroll: [window.scrollX, window.scrollY],
                fokus: d.activeElement === suche ? 'suche' : d.activeElement === auswahl ? 'auswahl' : filter.includes(d.activeElement) ? 'filter' : null,
                fokusFilter: filter.includes(d.activeElement) ? filterId(d.activeElement) : null,
                cursor: [suche.selectionStart, suche.selectionEnd, suche.selectionDirection],
                offen: eintraege.filter(e => e.open).map(identitaet),
                meldungenOffen: (() => { const nr = meldungenMitNummer(); return meldungen.flatMap((e, i) => e.open ? [nr[i]] : []); })(),
                zu: gruppen.filter(g => !(vorSuche ? vorSuche.get(g) : g.open)).map(g => g.dataset.nr)
              }));
            } catch (e) { console.warn('Cockpit: Detailansicht nicht merkbar', e); }
          };
          function wertvergleich(a, b) {
            // Fehlend bleibt unabhängig von der Richtung hinten; Quelle bricht Gleichstand.
            if (a === null || b === null) return Number(a === null) - Number(b === null);
            const v = sortfeld().dataset.art === 'text' ? textvergleich.compare(a, b) : a - b;
            return sortfeld().dataset.richtung === 'ab' ? -v : v;
          }
          function vergleichen(a, b) {
            return wertvergleich(wert(a), wert(b)) || pos(a) - pos(b);
          }
          function filtern() {
            const q = suche.value.trim().toLocaleLowerCase('de').replace(/^#(?=\d+$)/, '');
            if (q && !vorSuche) vorSuche = new Map(gruppen.map(g => [g, g.open]));
            if (!q && vorSuche) {
              gruppen.forEach(g => { g.open = vorSuche.get(g); });
              vorSuche = null;
            }
            eintraege.forEach(e => {
              // Nur die Suchfelder dieser Seite, keine Linktexte oder Beschriftungen.
              // Fehlende Quellfelder ergeben leere Werte, auch bei flachen Listen.
              e.hidden = Boolean(q && !suchwerte.get(e).some(text => text.includes(q))) ||
                filter.some(f => f.value && !filterwerte.get(f).get(e).includes(f.value));
            });
            gruppen.forEach(g => {
              const treffer = jeGruppe.get(g).some(e => !e.hidden);
              g.hidden = liste.dataset.ansicht === 'alter' || !treffer;
              if (q && treffer) g.open = true;
            });
            const zaehler = bedienung.querySelector('output.dl-zaehler');
            zaehler.textContent = eintraege.filter(e => !e.hidden).length + ' von ' + eintraege.length + ' ' + zaehler.dataset.wort;
          }
          function ordnen() {
            if (!gruppen.length || liste.dataset.ansicht === 'alter') {
              eintraege.slice().sort(vergleichen).forEach(e => liste.appendChild(e));
            } else {
              // Handgriffe/Ticket-Nummer behält wie bisher die Quellfolge im Ticket;
              // alle anderen Optionen ordnen auch innerhalb der Gruppe.
              gruppen.forEach(g => jeGruppe.get(g).slice().sort((a, b) =>
                sortfeld().dataset.gruppeNur === 'true' ? pos(a) - pos(b) : vergleichen(a, b)).forEach(e => g.appendChild(e)));
              const raenge = new Map(gruppen.map(g => [g, jeGruppe.get(g).reduce((bester, e) => {
                const v = wert(e);
                return wertvergleich(v, bester) < 0 ? v : bester;
              }, null)]));
              gruppen.slice().sort((a, b) => wertvergleich(raenge.get(a), raenge.get(b)) || pos(a) - pos(b))
                .forEach(g => liste.appendChild(g));
            }
            filtern();
          }
          // Auch vor einer Wertänderung ist der Nutzer aktiv: Fokus, geöffnete
          // Auswahl und Tastaturbedienung dürfen nicht vom nächsten Takt verschwinden.
          [suche, auswahl, ...filter].forEach(feld => {
            ['focus', 'pointerdown', 'keydown'].forEach(ereignis => {
              feld.addEventListener(ereignis, detailEingabe);
            });
          });
          suche.addEventListener('input', () => { detailEingabe(); filtern(); });
          auswahl.addEventListener('change', () => { detailEingabe(); ordnen(); });
          filter.forEach(f => f.addEventListener('change', () => { detailEingabe(); filtern(); }));
          bedienung.querySelectorAll('.dl-ansicht').forEach(b => b.addEventListener('click', () => {
            liste.dataset.ansicht = b.dataset.ansicht;
            bedienung.querySelectorAll('.dl-ansicht').forEach(k => k.setAttribute('aria-pressed', String(k === b)));
            ordnen();
          }));
          bedienung.querySelectorAll('.dl-alle').forEach(b => b.addEventListener('click', () => {
            eintraege.forEach(e => { e.open = b.dataset.alle === 'auf'; });
            if (b.dataset.alle === 'auf') gruppen.forEach(g => {
              g.open = true;
              if (vorSuche) vorSuche.set(g, true);
            });
          }));
          try {
            if (stand) {
              suche.value = typeof stand.suche === 'string' ? stand.suche : '';
              if (Array.from(auswahl.options).some(o => o.value === stand.reihenfolge)) auswahl.value = stand.reihenfolge;
              filter.forEach(f => {
                // E5: alte Sitzungsstände des einzelnen Markenfilters bleiben lesbar.
                const w = typeof stand.filter === 'string' ? stand.filter : stand.filter?.[filterId(f)];
                if (Array.from(f.options).some(o => o.value === w)) f.value = w;
              });
              if (gruppen.length && ['ticket', 'alter'].includes(stand.ansicht)) liste.dataset.ansicht = stand.ansicht;
              bedienung.querySelectorAll('.dl-ansicht').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.ansicht === liste.dataset.ansicht)));
              if (Array.isArray(stand.offen)) {
                eintraege.forEach(e => { e.open = stand.offen.includes(identitaet(e)); });
              }
              if (Array.isArray(stand.meldungenOffen)) {
                const gewuenscht = new Set(stand.meldungenOffen.map(p => JSON.stringify(p)));
                const meldungsNummern = meldungenMitNummer();
                meldungen.forEach((e, i) => { e.open = gewuenscht.has(JSON.stringify(meldungsNummern[i])); });
              }
              if (Array.isArray(stand.zu)) gruppen.forEach(g => { g.open = !stand.zu.includes(g.dataset.nr); });
            }
          } catch (e) { console.warn('Cockpit: Detailansicht nicht lesbar', e); }
          // Auch beim ersten Laden die Options-Vorgabe anwenden.
          ordnen();
          // Erst nach gebundenen Ereignissen zeigen: ohne JS keine wirkungslosen Schalter.
          bedienung.hidden = false;
          if (stand) {
            // Glance fügt den Inhalt unsichtbar ein. Erst nach Filter, Reihenfolge,
            // open-Zuständen und tatsächlicher Sichtbarkeit Fokus/Leseposition setzen.
            // requestAnimationFrame folgt dem Layout, keine feste Wartezeit/Frist.
            const ansichtZurueck = () => {
              if (!liste.isConnected) return;
              // E8c: In einem geschlossenen Bereich wird die Liste nie sichtbar.
              if (liste.closest('details:not([open])')) { wiederherstellungOffen = false; return; }
              if (!liste.getClientRects().length || getComputedStyle(liste).visibility !== 'visible') {
                requestAnimationFrame(ansichtZurueck); return;
              }
              const ziel = stand.fokus === 'suche' ? suche : stand.fokus === 'auswahl' ? auswahl : stand.fokus === 'filter' ? filter.find(f => filterId(f) === (stand.fokusFilter || '')) : null;
              if (ziel) {
                ziel.focus({preventScroll: true});
                if (ziel === suche && Array.isArray(stand.cursor)) suche.setSelectionRange(...stand.cursor);
              }
              if (Array.isArray(stand.scroll) && stand.scroll.length === 2 && stand.scroll.every(Number.isFinite)) {
                window.scrollTo({left: stand.scroll[0], top: stand.scroll[1], behavior: 'instant'});
              }
              wiederherstellungOffen = false;
            };
            requestAnimationFrame(ansichtZurueck);
          }
        }
        uhr();
      }
      return;
    }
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
    // W18 E2: der Leitstand behält nur die feste Kopfleiste. Kacheln, Bereichs-Reiter und
    // Kopfzahlen der Startseite entfallen; Zahlen und Inhalt liefert leitstand.js.
    if (istLeitstand()) { uhr(); return; }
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
    formregeln(teile);
    kopfFuellen(teile);
    const nav = kommandoleiste.querySelector('.r2');
    BEREICHE.forEach(function (name, i) {
      const a = element('a', 'tab', (i + 1) + ' · ' + name); a.href = '#g' + (i + 1); nav.appendChild(a);
    });
    if (location.pathname.replace(/\/$/, '') === '/mein-dashboard') {
      dashboard = baueDashboard(teile, gastgeber);
    } else {
      let offen = ['g1', 'g3']; // W8 Design-Tabelle / Entwurf 5a: Bereiche 1 und 3 offen.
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
        const summary = element('summary', '');
        summary.appendChild(element('span', 'chev', '▸'));
        const titel = element('h2', ''); titel.append(element('span', 'nr', String(i + 1)), d.createTextNode(name));
        const kz = element('span', 'kz'); kz.append(element('b', '', '—'), element('span', ''));
        summary.append(titel, element('span', 'pill info', 'info'), kz, element('span', 'satz', '—'), element('span', 'stand', 'Stand nie'));
        const grid = element('div', 'grid'); gruppe.append(summary, grid);
        widgets.filter(function (w) {
          const n = w.querySelector('.teil'); return n && Number(n.dataset.area) === i + 1;
        }).forEach(function (w) { grid.appendChild(w); });
        gastgeber.appendChild(gruppe);
      });
    }
    // W9 D: Paarung ist nur Layout, keine Kennung verschwindet und kein
    // Panel wird geklont. Baukasten behaelt unabhaengig waehlbare Teile.
    if (!dashboard) {
      // D2(3): gleiche Breite fuer die vier KPI wie b1; das bestehende
      // Sechserraster fuer Tabellen/Karten bleibt davon unberuehrt.
      const kpis = ['w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi'].map(id => d.querySelector('#p-' + id)?.closest('.ks-widget'));
      if (kpis.every(n => n)) {
        const reihe = element('div', 'ks-kpi-reihe');
        kpis[0].before(reihe); kpis.forEach(n => reihe.appendChild(n));
      }
      [['wv_tab', 'wv_art'], ['ro_tab', 'ro_faelle'],
        ['mo_matrix', 'mo_prog'], ['gl_tab', 'gl_aus'], ['ho_tab', 'ho_ev'],
        ['ti_zuletzt', 'ti_marken']].forEach(function (ids) {
        const links = d.querySelector('#p-' + ids[0])?.closest('.ks-widget');
        const rechts = d.querySelector('#p-' + ids[1])?.closest('.ks-widget');
        if (!links || !rechts || links.parentElement !== rechts.parentElement) return;
        const paar = element('div', 'ks-paar');
        links.before(paar); paar.append(links, rechts);
      });
    }
    // Glance fügt Widgets vor dem endgültigen Layout ein. Erst die echte
    // Tabellen-Geometrie (auch nach Aufklappen/Resize) bestimmt den Verlauf.
    const b1Verlauf = new ResizeObserver(function (eintraege) {
      eintraege.forEach(function (eintrag) {
        eintrag.target.querySelectorAll('.b1-zelle').forEach(function (zelle) {
          zelle.classList.toggle('b1-kurz', zelle.scrollHeight > zelle.clientHeight + 1);
        });
      });
    });
    d.querySelectorAll('.b1-tab').forEach(function (tabelle) { b1Verlauf.observe(tabelle); });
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
