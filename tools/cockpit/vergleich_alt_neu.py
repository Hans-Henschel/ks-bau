"""W12 E7/A3: fail-closed comparison of isolated Glance renderings.

Exception patterns use re: + fullmatch, otherwise literal strings.
Unknown changes are findings, never learned from the new page.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
import io
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
# Existing collector/test boundary: cockpit_erzeuger.ZEITGRENZE_S = 120 s.
# Only startup/HTTP/process teardown, never lifetime of a healthy run.
BUDGET_S = 120
# Existing browser-test viewport; identical for both renderings.
VIEWPORT = {'width': 1600, 'height': 1000}
SPEICHER = 'ks_w1_r5b_auswahl_v1'  # cockpit.js:18,505-512, Plan E7.
ARTEN = {'rohwert', 'spalte', 'spaltenfolge', 'kopfzahl', 'reihe',
         'zahlformat', 'doppelpunkt', 'tooltip_praefix', 'stand', 'pille', 'E4-Zusatz', 'E13-Link'}
# Hans' E13-Vertrag: ausschließlich diese vier Ersetzungen, keine neuen Links.
E13_LINKS = {'w_kpi': 'w_tab', 'h_kpi': 'hg_tab', 'wv_kpi': 'wv_tab', 'hp_kpi': 'hz_prot'}


def text(wert):
    return ' '.join(wert.split())


def passt(muster, wert):
    return bool(re.fullmatch(muster[3:], wert)) if muster.startswith('re:') else muster == wert


def ausnahmen_pruefen(regeln):
    if not isinstance(regeln, list):
        raise ValueError('Ausnahmen müssen eine Liste sein')
    for r in regeln:
        if not isinstance(r, dict):
            raise ValueError('Ausnahme muss ein Objekt sein')
        schluessel = {'bereich', 'kachel', 'art', 'alt', 'neu'}
        e4 = r.get('art') == 'E4-Zusatz'
        if e4:
            schluessel |= {'herkunft', 'plan'}
        if set(r) != schluessel:
            raise ValueError(f'Ungültige Ausnahmeschlüssel: {r}')
        if e4 and (type(r['bereich']) is not int or not 2 <= r['bereich'] <= 12
                   or not isinstance(r['kachel'], str)
                   or not re.fullmatch(r'[A-Za-z0-9_]+', r['kachel'])
                   or not isinstance(r['herkunft'], str)
                   or not re.fullmatch(r'[0-9a-f]{7,40}', r['herkunft'])
                   or not isinstance(r['plan'], str)
                   or not re.fullmatch(r'E3|E4\([1-5]\)', r['plan'])
                   or r['alt'] != '' or not isinstance(r['neu'], str)
                   or not r['neu'].strip() or r['neu'].startswith('re:')):
            # Lauf23(a): only exact, sourced additions; no wildcard/pattern
            # approval. Existing E2/E3 pattern semantics remain unchanged.
            raise ValueError('E4-Zusatz braucht Kachel, Bereich, Commit, Plan und exakten Zusatztext')
        e13 = r.get('art') == 'E13-Link'
        if e13 and (type(r['bereich']) is not int or r['bereich'] != 1
                    or r['kachel'] not in E13_LINKS
                    or r['alt'] != '/' + r['kachel'] + '-detail'
                    or r['neu'] != '/' + E13_LINKS[r['kachel']] + '-detail'):
            raise ValueError('E13-Link erlaubt nur die vier abgenommenen Ziel-Ersetzungen in Bereich 1')
        if not e13 and r['bereich'] != '*' and (type(r['bereich']) is not int or not 2 <= r['bereich'] <= 12):
            raise ValueError('Bereich 1 hat keine Ausnahme; Bereich muss 2..12 oder * sein')
        if r['art'] not in ARTEN or not all(isinstance(r[k], str) for k in ('kachel', 'alt', 'neu')):
            raise ValueError(f'Ungültige Ausnahme: {r}')
        for k in ('alt', 'neu'):
            if r[k].startswith('re:'):
                re.compile(r[k][3:])
    return regeln


# Actual rendered DOM including JS changes. No BeautifulSoup text proxy.
MESSEN_JS = r"""(selector) => Array.from(document.querySelectorAll(selector)).map(panel => {
  const bereich = panel.closest('details.ber');
  const clone = panel.cloneNode(true);
  const original = [panel, ...panel.querySelectorAll('*')];
  const kopie = [clone, ...clone.querySelectorAll('*')];
  original.forEach((el, i) => {
    const cs = getComputedStyle(el);
    const sichtbar = cs.display !== 'none' && cs.visibility !== 'hidden' &&
      el.getClientRects().length > 0;
    // Read direct text through the browser's innerText algorithm too. Reading
    // textContent here silently loses CSS text-transform outside tables (R8).
    // Temporary inline spans inherit the actual style; restore each text node
    // immediately, before measuring any other element or the area-1 styles.
    // Retain each text slot in DOM order. Concatenating all direct text on
    // its parent moves text across children and fabricates ordering changes
    // when an allowed template wrapper is introduced.
    Array.from(el.childNodes).forEach((n, slot) => {
      if (n.nodeType !== 3) return;
      let rendered = '';
      if (sichtbar) {
        const span = document.createElement('span');
        n.replaceWith(span);
        span.append(n);
        rendered = span.innerText;
        span.replaceWith(n);
      }
      const marker = document.createElement('span');
      marker.setAttribute('data-vergleich-eigen', rendered);
      marker.setAttribute('data-vergleich-inner', rendered);
      marker.textContent = n.textContent;
      kopie[i].childNodes[slot].replaceWith(marker);
    });
    kopie[i].setAttribute('data-vergleich-eigen', '');
    kopie[i].setAttribute('data-vergleich-inner', sichtbar ? (el.innerText ?? el.textContent) : '');
  });
  return {id: panel.dataset.id || panel.id.replace(/^p-/, ''),
    bereich: bereich ? Number(bereich.id.slice(1)) : Number(panel.dataset.bereich),
    html: clone.outerHTML, inner_text: panel.innerText, stile: []};
})"""

STILE_JS = r"""(panel) => [panel, ...panel.querySelectorAll('*')].map((el, index) => {
  const cs = getComputedStyle(el);
  const style = Object.fromEntries(Array.from(cs).map(k => [k, cs.getPropertyValue(k)]));
  // Bring each midpoint into viewport before hit-testing, also retaining hidden nodes.
  el.scrollIntoView({block:'center', inline:'center', behavior:'instant'});
  const b = el.getBoundingClientRect();
  const hit = document.elementFromPoint(b.x + b.width/2, b.y + b.height/2);
  return {pfad: String(index) + ':' + el.tagName, style,
    sichtbar: b.width > 0 && b.height > 0 && !!hit && (hit === el || el.contains(hit))};
})"""


def seite_messen(page, dashboard=False, bereiche=None):
    """Per-ID semantics and complete area-1 computed-style snapshots."""
    page.locator('details.ber').evaluate_all('ns => ns.forEach(n => n.open = true)')
    selector = '#dgrid [data-id]' if dashboard else 'details.ber [id^="p-"]'
    messung = page.evaluate(MESSEN_JS, selector)
    if not messung:
        raise ValueError(f'Keine Kacheln in {selector}; kein grüner Leer-Vergleich')
    if dashboard:
        if bereiche is None:
            raise ValueError('Dashboard braucht die Bereichszuordnung aus der Übersicht')
        for k in messung:
            k['bereich'] = bereiche[k['id']]
    for k in messung:
        if k['bereich'] == 1:
            sel = f'#dgrid [data-id="{k["id"]}"]' if dashboard else f'#p-{k["id"]}'
            k['stile'] = page.locator(sel).evaluate(STILE_JS)
    ids = [k['id'] for k in messung]
    if len(set(ids)) != len(ids):
        raise ValueError('Doppelte Kachel-ID')
    return {k['id']: k for k in messung}


def _regel(regeln, kachel, art, alt, neu):
    # Wildcards never apply to area 1, including its dashboard clones.
    if kachel['bereich'] == 1:
        return False
    return any(r['art'] == art and r['bereich'] in ('*', kachel['bereich'])
               and r['kachel'] in ('*', kachel['id']) and passt(r['alt'], alt)
               and passt(r['neu'], neu) for r in regeln)


def _rahmen_eigenschaft(name):
    # Exact positive list in Plan E7/A3, no font/background/visibility exemption.
    return name.startswith(('border', 'margin', 'padding', 'inset')) or name in {
        'gap', 'row-gap', 'column-gap', 'width', 'height', 'inline-size',
        'block-size', 'top', 'left', 'transform-origin', 'perspective-origin'}


def _inhalt(node):
    return text(node['data-vergleich-inner'])


def _eigen(node):
    return text(node['data-vergleich-eigen'])


def _titel(soup):
    return Counter(text(n['title']) for n in soup.select('[title]'))


def _kopf(node):
    # Hidden headers identify columns through their existing title. Visible text
    # remains independently measured (and strict in area 1).
    sichtbar = _inhalt(node)
    return sichtbar if sichtbar else text(node.get('title', ''))


def _tabelle(table):
    kopf = [_kopf(n) for n in table.select('thead th')]
    zeilen = []
    for tr in table.select('tbody tr'):
        cells = tr.find_all(['td', 'th'], recursive=False)
        werte = [{'text': _inhalt(n),
                  'title': [text(e['title']) for e in [n, *n.select('[title]')] if e.has_attr('title')],
                  'href': [e['href'] for e in n.select('a[href]')]} for n in cells]
        # Never zip away irregular/colspan or additional cells.
        zeilen.append(sorted(zip(kopf, werte)) if len(werte) == len(kopf)
                      and len(set(kopf)) == len(kopf) else ['sonderzeile', werte])
    # Captions, footers, and text outside formal rows still belong to inner_text.
    extra = [_eigen(n) for n in table.find_all(True) if _eigen(n)
             and not n.find_parent('thead') and n.name != 'thead'
             and not n.find_parent('tr') and n.name != 'tr']
    # tfoot rows are outside tbody and therefore not in the row projection above.
    extra += [_inhalt(n) for n in table.select('tfoot')]
    if extra:
        zeilen.append(['zusatztext', extra])
    return kopf, zeilen


def _listen(soup):
    return [[_inhalt(n) for n in liste.find_all('li', recursive=False)]
            for liste in soup.select('ul, ol')]


def _aussen(soup):
    # All text outside tables; table text compared separately by header name.
    return text(' '.join(_eigen(n) for n in soup.find_all(True)
                         if not n.find_parent('table') and n.name != 'table')).split()


def _original(title):
    return title[len('Original: '):] if title.startswith('Original: ') else title


def _meldungen_normalisieren(alt, neu, kachel, regeln, melden):
    """Validate the seven-cell projection plus full original, before restoring shape.

    This is not a blanket table exception: changed/missing cells, rows or original
    fields (including tooltip-only nr/stimmen/stufe/hinweis/seit) remain findings.
    """
    if kachel['bereich'] != 3 or kachel['id'] != 'ro_meld':
        return
    for a, b in zip(alt.select('table'), neu.select('table')):
        ha, hb = [_inhalt(n) for n in a.select('thead th')], [_inhalt(n) for n in b.select('thead th')]
        # W14 E7 / Beispiel 11: sieben Spalten bleiben gleich; nur die Zell-Tooltips
        # wechseln vom Zellentext zum bereits am selben Datensatz belegten Original.
        # Kein Freibrief für fremde Originale, vertauschte Zeilen oder sonstige Attribute.
        sieben = ['art', 'routine', 'grund', 'datei', 'funktion', 'zeile', 'vertrauen']
        if ([h.casefold() for h in ha] == [h.casefold() for h in hb] == sieben
                and a.has_attr('data-w12-meldungen') and b.has_attr('data-w12-meldungen')):
            ra, rb = a.select('tbody tr'), b.select('tbody tr')
            if len(ra) != len(rb):
                continue
            for x, y in zip(ra, rb):
                original = text(x.get('title', ''))
                if not original.startswith('Original: ') or text(y.get('title', '')) != original:
                    continue
                ca, cb = x.find_all('td', recursive=False), y.find_all('td', recursive=False)
                if len(ca) != 7 or len(cb) != 7:
                    continue
                for i, (z1, z2) in enumerate(zip(ca, cb)):
                    vorher = text(z1.get('title', ''))
                    art_originale = {_original(text(n['title'])) for n in z1.select('[title]')
                                     if text(n['title']).startswith('Original: ')}
                    roh = next(iter(art_originale)) if len(art_originale) == 1 else _original(vorher or _inhalt(z1))
                    erwartet = 'Original: ' + roh if i == 0 else original
                    nachher = text(z2.get('title', ''))
                    if (vorher != nachher and nachher == erwartet
                            and (not vorher or vorher in {_inhalt(z1), erwartet})
                            and _inhalt(z1) == _inhalt(z2)
                            and _regel(regeln, kachel, 'tooltip_praefix', vorher, nachher)):
                        if z1.has_attr('title'):
                            z2['title'] = z1['title']
                        else:
                            z2.attrs.pop('title', None)
                        melden('tooltip_praefix', vorher, nachher, True)
            continue
        if [h.casefold() for h in ha] != ['art', 'text']:
            continue
        if [h.casefold() for h in hb] != ['art', 'routine', 'grund', 'datei', 'funktion', 'zeile', 'vertrauen']:
            continue
        if not _regel(regeln, kachel, 'spalte', ' | '.join(ha), ' | '.join(hb)):
            continue
        ra, rb = a.select('tbody tr'), b.select('tbody tr')
        if len(ra) != len(rb):
            continue
        gueltig = True
        for x, y in zip(ra, rb):
            ca, cb = x.find_all('td', recursive=False), y.find_all('td', recursive=False)
            if len(ca) != 2 or len(cb) != 7:
                gueltig = False
                break
            quelle_sichtbar = _inhalt(ca[1])
            # Old JS shortens dates in visible text, but keeps the complete
            # original in the td tooltip. E2 moves that original to the row.
            quelle = text(ca[1]['title']) if ca[1].has_attr('title') else quelle_sichtbar
            kurz = re.sub(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',
                          r'\3.\2. \4:\5', quelle)
            kurz = re.sub(r'\b\d{4}-(\d{2})-(\d{2})\b', r'\2.\1.', kurz)
            # Exact existing cockpit.js kurzDatum(), not a general time/text
            # exemption: source and all projected cells still have to agree.
            if quelle_sichtbar not in {quelle, kurz}:
                gueltig = False
                break
            if 'title' not in y.attrs or text(y['title']) != 'Original: ' + quelle:
                gueltig = False
                break
            parts = quelle.split(' · ')
            kv = dict(p.split(': ', 1) for p in parts[1:] if ': ' in p)
            detail = kv['detail'] if 'detail' in kv else ''
            datei, _, funktion = detail.partition('::')
            art_alt, art_neu = _inhalt(ca[0]), _inhalt(cb[0])
            art_werte = {text(n['title']) for n in cb[0].select('[title]')}
            if cb[0].has_attr('title'):
                art_werte.add(text(cb[0]['title']))
            if art_alt != art_neu and not (_regel(regeln, kachel, 'rohwert', art_alt, art_neu)
                    and 'Original: ' + art_alt in art_werte):
                gueltig = False
                break
            werte = [art_neu, parts[0], kv['grund'] if 'grund' in kv else '—',
                     datei if datei else '—', funktion if funktion else '—',
                     kv['zeile'] if 'zeile' in kv else '—', kv['vertrauen'] if 'vertrauen' in kv else '—']
            if [_inhalt(n) for n in cb] != werte:
                gueltig = False
                break
            # Extra arbitrary tooltip content must not disappear during projection.
            if any(text(n['title']) not in {quelle, 'Original: ' + quelle,
                    _inhalt(ca[0]), 'Original: ' + _inhalt(ca[0])}
                    and not (n.name == 'td' and n.parent is y
                             and text(n['title']) == _inhalt(n))
                    for n in y.select('[title]')):
                gueltig = False
                break
        schema_titel = 'Original-Spalte: Text (in sechs Spalten zerlegt)'
        if b.select('thead th')[1].get('title') != schema_titel:
            gueltig = False
        if any(n['title'] != schema_titel for n in b.select('thead [title]')):
            gueltig = False
        erlaubte_titel = {id(n) for zeile in rb for n in [zeile, *zeile.select('[title]')]}
        erlaubte_titel.add(id(b.select('thead th')[1]))
        if b.has_attr('title') or any(id(n) not in erlaubte_titel for n in b.select('[title]')):
            gueltig = False
        if b.select('caption, tfoot') or _eigen(b):
            gueltig = False
        if gueltig:
            b.replace_with(BeautifulSoup(str(a), 'html.parser').select_one('table'))
            melden('spalte', ha, hb, True)


def _kurzdatum(wert):
    """The two replacements in cockpit.js kurzDatum(), retaining all other text."""
    wert = re.sub(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',
                  r'\3.\2. \4:\5', wert)
    return re.sub(r'\b\d{4}-(\d{2})-(\d{2})\b', r'\2.\1.', wert)


def _routine_pillen_normalisieren(alt, neu, kachel, regeln, melden):
    """Validate the entire rendered status cell, including JS-generated titles.

    Pair rows and named columns, never search another routine for a matching
    original. Copy the old cell only after raw witness, date projection, short
    text, Exit and every new tooltip have been checked. No title/text is dropped
    merely because it occurs somewhere else in the tile.
    """
    if kachel['bereich'] != 3 or kachel['id'] != 'ro_tab':
        return
    for ta, tb in zip(alt.select('table'), neu.select('table')):
        ha = [_inhalt(n) for n in ta.select('thead th')]
        hb = [_inhalt(n) for n in tb.select('thead th')]
        if len(set(ha)) != len(ha) or len(set(hb)) != len(hb):
            continue
        for ra, rb in zip(ta.select('tbody tr'), tb.select('tbody tr')):
            ca, cb = ra.find_all('td', recursive=False), rb.find_all('td', recursive=False)
            if len(ca) != len(ha) or len(cb) != len(hb):
                continue
            for kopf in set(ha) & set(hb):
                a, b = ca[ha.index(kopf)], cb[hb.index(kopf)]
                if _inhalt(a) == _inhalt(b):
                    continue
                for pill in b.select('[title^="Original: "]'):
                    original, sichtbar = _original(text(pill['title'])), _inhalt(pill)
                    if not _regel(regeln, kachel, 'pille', original, sichtbar):
                        continue
                    if _inhalt(a) not in {original, _kurzdatum(original)}:
                        continue
                    if _inhalt(a) != original and text(a.get('title', '')) != original:
                        continue  # Shortened date alone does not witness the year.
                    if any(n is not a or text(n['title']) != original
                           for n in [a, *a.select('[title]')] if n.has_attr('title')):
                        continue  # Do not restore an unrelated lost old tooltip.
                    if _inhalt(b) != sichtbar or original.rsplit(' · Exit ', 1)[-1] != sichtbar.rsplit(' · Exit ', 1)[-1]:
                        continue
                    if any(n is not pill and not (n is b and text(n['title']) == sichtbar)
                           for n in [b, *b.select('[title]')] if n.has_attr('title')):
                        continue
                    b.replace_with(BeautifulSoup(str(a), 'html.parser').select_one('td'))
                    melden('pille', original, sichtbar, True)
                    break


def _zahlformat_erlaubt(roh, sichtbar, kachel, regeln):
    """A3: round the numeric part; units are not part of the numeric rule.

    Callers must separately witness unchanged units/content against the old DOM.
    Precision comes from the displayed decimal places, not a new tolerance.
    """
    zahl = re.fullmatch(r'(-?[0-9]+(?:[.,][0-9]+)?)(?:\s+([^0-9\s][^\s]*))?', sichtbar)
    if not zahl or not re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', roh):
        return False
    dezimal = zahl[1].replace(',', '.')
    return (_regel(regeln, kachel, 'zahlformat', roh, dezimal)
            and float(dezimal) == round(float(roh), len(dezimal.partition('.')[2])))


def _zahl_tooltips_normalisieren(alt, neu, kachel, regeln, melden):
    """Pair unchanged displays, including SVG gauges, before restoring titles.

    Only the newly added raw-number tooltip is permitted. Preserve all child
    nodes, other attributes, link targets and unrelated tooltip differences.
    Consume witnesses once so duplicate additions cannot disappear.
    """
    zeugen = list(alt.find_all(True))
    for n in list(neu.select('[title]')):
        sichtbar = _inhalt(n)
        identisch = next((m for m in zeugen if m.name == n.name
                          and _inhalt(m) == sichtbar
                          and m.get('title') == n['title']), None)
        if identisch is not None:
            zeugen.remove(identisch)
            continue
        roh = _original(text(n['title']))
        if not _zahlformat_erlaubt(roh, sichtbar, kachel, regeln):
            continue
        for m in zeugen:
            if (m.name == n.name and _inhalt(m) == sichtbar
                    and (not m.has_attr('title') or text(m['title']) == sichtbar)):
                if m.has_attr('title'):
                    n['title'] = m['title']
                else:
                    del n['title']
                zeugen.remove(m)
                melden('zahlformat', roh, sichtbar, True)
                break


def _wort_zellen_normalisieren(alt, neu, kachel, regeln, melden):
    """Restore a translated cell only with its paired old raw-value witness.

    cockpit.js sets td.title to visible text and the template can nest multiple
    Original witnesses. Those are display-generated, not extra source tooltips.
    Validate the entire cell and every title before restoring the old shape;
    arbitrary additions, wrong originals and unrelated old tooltips stay red.
    """
    for ta, tb in zip(alt.select('table'), neu.select('table')):
        ha = [_kopf(n) for n in ta.select('thead th')]
        hb = [_kopf(n) for n in tb.select('thead th')]
        if len(set(ha)) != len(ha) or len(set(hb)) != len(hb):
            continue
        for ra, rb in zip(ta.select('tbody tr'), tb.select('tbody tr')):
            ca, cb = ra.find_all('td', recursive=False), rb.find_all('td', recursive=False)
            if len(ca) != len(ha) or len(cb) != len(hb):
                continue
            for kopf in set(ha) & set(hb):
                a, b = ca[ha.index(kopf)], cb[hb.index(kopf)]
                original, sichtbar = _inhalt(a), _inhalt(b)
                # E2's ticket marks may combine translated and unchanged pills.
                # Require the old complete text and every individual original;
                # the JS cell title must exactly repeat the displayed group.
                marken = b.select('[title]')
                if (kopf.casefold() == 'marken' and marken
                        and text(a.get('title', '')) == original
                        and not a.select('[title], a[href]')
                        and not b.select('a[href]')
                        and text(b.get('title', '')) == sichtbar
                        and text(' '.join(_original(text(n['title'])) for n in marken)) == original
                        and text(' '.join(_inhalt(n) for n in marken)) == sichtbar
                        and all((_original(text(n['title'])) == _inhalt(n)
                                 or (text(n['title']).startswith('Original: ')
                                     and _regel(regeln, kachel, 'rohwert',
                                                _original(text(n['title'])), _inhalt(n))))
                                for n in marken)):
                    b.replace_with(BeautifulSoup(str(a), 'html.parser').select_one('td'))
                    melden('rohwert', original, sichtbar, True)
                    continue
                # E3/A3: sy_top5 already displays the rounded value with a unit
                # on both sides; only the new td-title exposes its raw number.
                # Match by column and retain every unrelated title/link change.
                roh = _original(text(b.get('title', '')))
                if (original == sichtbar
                        and _zahlformat_erlaubt(roh, sichtbar, kachel, regeln)
                        and a.get('title') == original
                        and all(n.name == 'span'
                                and set(n.attrs) == {'data-vergleich-eigen', 'data-vergleich-inner'}
                                and not n.find(True)
                                for zelle in (a, b) for n in zelle.find_all(True))
                        ):
                    b.replace_with(BeautifulSoup(str(a), 'html.parser').select_one('td'))
                    melden('zahlformat', roh, sichtbar, True)
                    continue
                if not any(text(n['title']) == 'Original: ' + original
                           for n in b.select('[title]')):
                    continue
                if any(text(n['title']) != original for n in [a, *a.select('[title]')]
                       if n.has_attr('title')):
                    continue
                if any(not (text(n['title']) == 'Original: ' + original
                            or (n is b and text(n['title']) == sichtbar))
                       for n in [b, *b.select('[title]')] if n.has_attr('title')):
                    continue
                for art in ('rohwert', 'zahlformat', 'tooltip_praefix'):
                    ziel = 'Original: ' + original if art == 'tooltip_praefix' else sichtbar
                    if art == 'tooltip_praefix' and original != sichtbar:
                        continue
                    if not _regel(regeln, kachel, art, original, ziel):
                        continue
                    if art == 'zahlformat':
                        try:
                            stellen = len(sichtbar.partition('.')[2])
                            if float(sichtbar) != round(float(original), stellen):
                                continue
                        except ValueError:
                            continue
                    b.replace_with(BeautifulSoup(str(a), 'html.parser').select_one('td'))
                    melden(art, original, ziel, True)
                    break


def _e4_zusaetze_normalisieren(alt, neu, kachel, regeln, melden):
    """Lauf23(a): consume one exact planned addition, never a whole finding.

    Positive DOM scope: E4 category/account headings or explanatory paragraphs.
    No rows, links or unrelated tooltips may be hidden by this permission.
    Unchanged occurrences remain, extra duplicates remain findings.
    """
    selector = '.kopfzahl, .e4-einordnung'
    for r in regeln:
        if (r['art'] != 'E4-Zusatz' or r['bereich'] != kachel['bereich']
                or r['kachel'] != kachel['id']):
            continue
        bestehend = sum(_inhalt(n) == r['neu'] for n in alt.select(selector))
        for n in list(neu.select(selector)):
            if _inhalt(n) != r['neu']:
                continue
            if bestehend:
                bestehend -= 1
                continue
            if n.select('a, table, ul, ol, [href]'):
                continue
            if any(text(t['title']) != _inhalt(t)
                   for t in [n, *n.select('[title]')] if t.has_attr('title')):
                continue
            melden('E4-Zusatz', '', r['neu'], True)
            n.decompose()
            break
        # E3, abd9487bac (git blame, not E4/fa103ac091): category pills add a
        # tooltip repeating the existing symbol. Pair old pills one-to-one;
        # the historical category name E4-Zusatz does not replace plan and source.
        # Never discard their text,
        # rows, or unrelated titles. The exact symbol needs its own sourced rule.
        zeugen = list(alt.select('.vergessen .pill'))
        for n in neu.select('.vergessen .pill[title]'):
            if _inhalt(n) != r['neu'] or text(n['title']) != r['neu']:
                continue
            for m in zeugen:
                if _inhalt(m) != r['neu']:
                    continue
                if m.get('title') == n['title']:
                    zeugen.remove(m)
                    break
                if not m.has_attr('title'):
                    del n['title']
                    zeugen.remove(m)
                    melden('E4-Zusatz', '', r['neu'], True)
                    break


def _normalisieren(alt, neu, kachel, regeln, melden):
    """Only named plan transformations, with original data as witness."""
    if kachel['bereich'] == 1:
        return
    _e4_zusaetze_normalisieren(alt, neu, kachel, regeln, melden)
    _meldungen_normalisieren(alt, neu, kachel, regeln, melden)
    _routine_pillen_normalisieren(alt, neu, kachel, regeln, melden)
    _wort_zellen_normalisieren(alt, neu, kachel, regeln, melden)
    _zahl_tooltips_normalisieren(alt, neu, kachel, regeln, melden)
    alt_texte = {_inhalt(n) for n in alt.find_all(True)}
    alt_titel = _titel(alt)
    gleiche_anzeigen = Counter((_inhalt(n), text(n['title'])) for n in alt.select('[title]'))
    for n in list(neu.select('[title]')):
        schluessel = (_inhalt(n), text(n['title']))
        if gleiche_anzeigen[schluessel]:
            gleiche_anzeigen[schluessel] -= 1
            continue
        original = _original(text(n['title']))
        sichtbar = _inhalt(n)
        for art in ('rohwert', 'zahlformat'):
            if sichtbar != original and _regel(regeln, kachel, art, original, sichtbar):
                if original not in alt_texte:
                    continue
                if art == 'zahlformat':
                    try:
                        stellen = len(sichtbar.partition('.')[2])
                        if float(sichtbar) != round(float(original), stellen):
                            continue
                    except ValueError:
                        continue
                for kind in n.find_all(True):
                    kind['data-vergleich-eigen'] = ''
                    kind['data-vergleich-inner'] = ''
                n['data-vergleich-eigen'] = original
                n['data-vergleich-inner'] = original
                for parent in n.parents:
                    if parent.has_attr('data-vergleich-inner'):
                        parent['data-vergleich-inner'] = parent['data-vergleich-inner'].replace(sichtbar, original)
                melden(art, original, sichtbar, True)
                # E2's raw-to-word permission includes its original tooltip.
                if text(n['title']) == 'Original: ' + original:
                    if alt_titel[original]:
                        n['title'] = original
                    else:
                        del n['title']
                break
    # E3 moves an existing .ds into the header as .ds.kopfstand. Pair by
    # visible content and place BOTH nodes at the same canonical position.
    # Keep every tooltip intact: a relocation is not permission to lose titles.
    # Changed dates remain findings; matching is one-to-one, not set subtraction.
    staende_neu = list(neu.select('.ds, .kopfstand'))
    gepaarte_staende = set()
    for m in list(alt.select('.ds, .kopfstand')):
        wert = _inhalt(m)
        if not _regel(regeln, kachel, 'stand', '', wert):
            continue
        # Prefer an unchanged .ds over an additional .kopfstand with the same
        # text, so the existing tooltip cannot be consumed by the new header.
        kandidaten = sorted(staende_neu, key=lambda n: n.get('class') != m.get('class'))
        for n in kandidaten:
            if _inhalt(n) == wert:
                if m.get('class') != n.get('class'):
                    melden('stand', wert, wert, True)
                staende_neu.remove(n)
                gepaarte_staende.add(id(n))
                alt.append(m.extract())
                neu.append(n.extract())
                break
    # Generated additions require a positive selector AND a matching scoped rule.
    for art, selector in [('kopfzahl', '.kopfzahl'), ('stand', '.ds, .kopfstand'),
                           ('reihe', '.verlauf, .achse')]:
        alt_selector = '.ds, .kopfstand' if art == 'stand' else selector
        bestehend = Counter(_inhalt(n) for n in alt.select(alt_selector))
        # A permitted chart owns its nested axis; never visit detached children
        # after decompose, and never permit an axis independently inside a chart.
        kandidaten = [n for n in neu.select(selector)
                      if not (art == 'reihe' and n.find_parent(class_='verlauf'))]
        for n in kandidaten:
            wert = _inhalt(n)
            if art == 'stand':
                if id(n) in gepaarte_staende:
                    continue
            elif bestehend[wert]:
                bestehend[wert] -= 1
                continue
            if _regel(regeln, kachel, art, '', wert):
                melden(art, '', wert, True)
                n.decompose()
    neue_texte = {_eigen(n) for n in neu.find_all(True)}
    for n in alt.find_all(True):
        wert = _eigen(n)
        if wert.endswith(':') and wert[:-1] in neue_texte and _regel(regeln, kachel, 'doppelpunkt', wert, wert[:-1]):
            n['data-vergleich-eigen'] = wert[:-1]
            n['data-vergleich-inner'] = n['data-vergleich-inner'].replace(wert, wert[:-1])
            melden('doppelpunkt', wert, wert[:-1], True)
    # Keep unrelated titles; only original-value additions/prefixes can normalize.
    gleiche_titel = Counter((_inhalt(n), text(n['title'])) for n in alt.select('[title]'))
    for n in list(neu.select('[title]')):
        schluessel = (_inhalt(n), text(n['title']))
        if gleiche_titel[schluessel]:
            gleiche_titel[schluessel] -= 1
            continue
        wert = text(n['title'])
        original = _original(wert)
        if wert.startswith('Original: ') and _regel(regeln, kachel, 'tooltip_praefix', original, wert):
            if alt_titel[original]:
                n['title'] = original
            elif original in alt_texte:
                del n['title']
            else:
                continue
            melden('tooltip_praefix', original, wert, True)


def tiefenlinks_pruefen(eintraege):
    """Exact tile/URL pairs supplied AFTER E5/E6 checking, never a host wildcard.

    This is a separate CLI input, not a new exception type in the plan's table.
    The caller attests the destination check; we only validate its data form and
    dashboard route. No additional network request or implicit link approval.
    """
    for kachel, href in eintraege:
        ziel = urlsplit(href)
        if (not re.fullmatch(r'[a-zA-Z0-9_]+', kachel)
                or ziel.scheme not in ('', 'http', 'https')
                or ziel.username is not None or ziel.password is not None
                or (ziel.scheme and not ziel.hostname)
                or not re.fullmatch(r'/project/[^/]+/dashboards/[^/]+|/d/[^/]+/[^/]+', ziel.path)):
            raise ValueError(f'Ungültiger geprüfter Tiefen-Link: {kachel}={href}')
    return set(eintraege)


def vergleichen(alt, neu, regeln, tiefenlinks=()):
    """Return every tile with explicit allowed/forbidden old/new findings.

    Optional tiefenlinks are exact (tile ID, checked dashboard href) pairs.
    Without such evidence, ALL new destinations are findings, even dashboard
    shaped URLs. Area 1 never accepts an additional link.
    """
    ausnahmen_pruefen(regeln)
    geprueft = tiefenlinks_pruefen(tiefenlinks)
    if not alt or not neu:
        raise ValueError('Leerer Vergleich ist kein Nachweis')
    ergebnis = []
    for ident in sorted(set(alt) | set(neu)):
        differenzen = []
        def melden(art, vorher, nachher, erlaubt=False):
            differenzen.append({'art': art, 'alt': vorher, 'neu': nachher, 'erlaubt': erlaubt})
        if ident not in alt or ident not in neu:
            melden('kachel', ident if ident in alt else None, ident if ident in neu else None)
        else:
            a, b = alt[ident], neu[ident]
            if a['bereich'] != b['bereich']:
                melden('bereich', a['bereich'], b['bereich'])
            sa, sb = BeautifulSoup(a['html'], 'html.parser'), BeautifulSoup(b['html'], 'html.parser')
            # E13: nur href am alten DOM umsetzen. Anzahl, Text-Ziel-Zuordnung,
            # Attribute und alle übrigen Vergleiche bleiben danach unverändert streng.
            for regel in regeln:
                if (regel['art'] == 'E13-Link' and a['bereich'] == regel['bereich']
                        and ident == regel['kachel']):
                    for link in sa.select('a[href]'):
                        if link['href'] == regel['alt']:
                            link['href'] = regel['neu']
                            melden('E13-Link', regel['alt'], regel['neu'], True)
            links_a = Counter(n['href'] for n in sa.select('a[href]'))
            links_b = Counter(n['href'] for n in sb.select('a[href]'))
            if links_a - links_b:
                melden('href', dict(links_a), dict(links_b))
            # Preserve text-to-target association too: swapping two existing hrefs
            # leaves the href multiset intact but changes where each link leads.
            zuordnung_a = Counter((_inhalt(n), n['href']) for n in sa.select('a[href]'))
            zuordnung_b = Counter((_inhalt(n), n['href']) for n in sb.select('a[href]'))
            if zuordnung_a - zuordnung_b:
                melden('linkziel', list(zuordnung_a.elements()), list(zuordnung_b.elements()))
            for href, anzahl in (links_b - links_a).items():
                erlaubt = a['bereich'] != 1 and (ident, href) in geprueft
                melden('href', {'ziel': href, 'anzahl': links_a[href]},
                       {'ziel': href, 'anzahl': links_a[href] + anzahl}, erlaubt)
            # W12 Lauf24 / A3: the exact, caller-checked additional dashboard
            # link includes its prescribed visible label. Do not waive arbitrary
            # text, attributes, duplicates, existing links or area-1 content.
            for href, anzahl in (links_b - links_a).items():
                if (a['bereich'] == 1 or (ident, href) not in geprueft
                        or links_a[href] or anzahl != 1):
                    continue
                n = next(n for n in sb.select('a[href]') if n['href'] == href)
                marker = {'data-vergleich-eigen', 'data-vergleich-inner'}
                if (set(n.attrs) == {'href', 'class'} | marker
                        and n.get('class') == ['mehr']
                        and _inhalt(n) == 'mehr in Langfuse'
                        and all(x.name == 'span' and set(x.attrs) == marker
                                and not x.find(True) for x in n.find_all(True))):
                    n.decompose()
            _normalisieren(sa, sb, a, regeln, melden)
            ta, tb = sa.select('table'), sb.select('table')
            if len(ta) != len(tb):
                melden('tabellen', len(ta), len(tb))
            for nummer, (t1, t2) in enumerate(zip(ta, tb)):
                h1, z1 = _tabelle(t1)
                h2, z2 = _tabelle(t2)
                if h1 != h2:
                    erlaubt = sorted(h1) == sorted(h2) and _regel(
                        regeln, a, 'spaltenfolge', ' | '.join(h1), ' | '.join(h2))
                    melden('spaltenfolge', h1, h2, erlaubt)
                if z1 != z2:
                    melden(f'zeilen[{nummer}]', z1, z2)
            if _listen(sa) != _listen(sb):
                melden('listenzeilen', _listen(sa), _listen(sb))
            aussen_a, aussen_b = _aussen(sa), _aussen(sb)
            if aussen_a != aussen_b:
                melden('sichtbarer_text', aussen_a, aussen_b)
            titel_a, titel_b = _titel(sa), _titel(sb)
            if titel_a != titel_b:
                melden('title', dict(titel_a), dict(titel_b))
            titel_ort_a = Counter((_inhalt(n), text(n['title'])) for n in sa.select('[title]'))
            titel_ort_b = Counter((_inhalt(n), text(n['title'])) for n in sb.select('[title]'))
            if titel_ort_a != titel_ort_b:
                melden('title_zuordnung', list(titel_ort_a.elements()), list(titel_ort_b.elements()))
            zahlen_a = re.findall(r'[-+]?\d+(?:[.,]\d+)?', json.dumps([aussen_a, [_tabelle(t)[1] for t in ta]], ensure_ascii=False))
            zahlen_b = re.findall(r'[-+]?\d+(?:[.,]\d+)?', json.dumps([aussen_b, [_tabelle(t)[1] for t in tb]], ensure_ascii=False))
            if zahlen_a != zahlen_b:
                melden('zahlen', zahlen_a, zahlen_b)
            if a['bereich'] == 1:
                if a['inner_text'] != b['inner_text']:
                    melden('inner_text', a['inner_text'], b['inner_text'])
                ea = {n['pfad']: n for n in a['stile']}
                eb = {n['pfad']: n for n in b['stile']}
                if ea.keys() != eb.keys():
                    melden('elemente', list(ea), list(eb))
                for pfad in sorted(ea.keys() & eb.keys()):
                    x, y = ea[pfad], eb[pfad]
                    if x['sichtbar'] != y['sichtbar']:
                        melden('sichtbarkeit', [pfad, x['sichtbar']], [pfad, y['sichtbar']])
                    for eig in sorted(x['style'].keys() | y['style'].keys()):
                        if not _rahmen_eigenschaft(eig) and x['style'].get(eig) != y['style'].get(eig):
                            melden('stil', [pfad, eig, x['style'].get(eig)], [pfad, eig, y['style'].get(eig)])
        status = ('unerlaubte Abweichung' if any(not d['erlaubt'] for d in differenzen)
                  else 'erlaubte Abweichung' if differenzen else 'gleich')
        ergebnis.append({'kachel': ident, 'status': status, 'abweichungen': differenzen})
    return ergebnis


def _git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=BUDGET_S).stdout


def _export(root, revision, ziel):
    raw = _git(root, 'archive', revision, 'tools/cockpit')
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        archive.extractall(ziel, filter='data')
    return ziel / 'tools/cockpit'


def _port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    if port == 8080:
        return _port()
    return port


@contextmanager
def _glance(vorlage, daten, ziel, exe):
    sys.path.insert(0, str(ROOT / 'scripts'))
    try:
        from cockpit_erzeuger import vorlagen_kopieren
    finally:
        sys.path.pop(0)
    port = _port()
    fehler = vorlagen_kopieren(ziel, vorlage, port)
    if fehler:
        raise RuntimeError(f'Vorlagenkopie fehlgeschlagen: {fehler}')
    for f in daten.glob('*.json'):
        shutil.copyfile(f, ziel / 'assets/daten' / f.name)
    url = f'http://127.0.0.1:{port}'
    with (ziel / 'glance.log').open('w', encoding='utf-8') as log:
        prozess = subprocess.Popen([str(exe), '--config', str(ziel / 'glance/glance.yml')],
                                   creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                                   cwd=ziel, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        try:
            ende = time.monotonic() + BUDGET_S
            while True:
                if prozess.poll() is not None:
                    raise RuntimeError((ziel / 'glance.log').read_text(encoding='utf-8'))
                try:
                    with urllib.request.urlopen(url, timeout=BUDGET_S) as antwort:
                        if antwort.status == 200:
                            break
                except (urllib.error.URLError, ConnectionError):
                    if time.monotonic() >= ende:
                        raise RuntimeError(f'Probe-Glance nicht bereit: {url}') from None
                    threading.Event().wait(0.05)  # Existing test polling cadence.
            yield url
        finally:
            if prozess.poll() is None:
                prozess.terminate()
            prozess.wait(timeout=BUDGET_S)


def _render(browser, url, zeit_ms):
    context = browser.new_context(viewport=VIEWPORT)
    context.set_default_timeout(BUDGET_S * 1000)  # Same established 120 s boundary.
    try:
        # Same clock for all four pages: ages must not cross a minute boundary.
        context.add_init_script('Date.now = () => ' + str(zeit_ms) + ';')
        page = context.new_page()
        page.goto(url + '/uebersicht', wait_until='networkidle')
        page.wait_for_selector('details.ber [id^="p-"]')
        return seite_messen(page)
    finally:
        context.close()


def _dashboard(browser, url, ids, bereiche, zeit_ms):
    context = browser.new_context(viewport=VIEWPORT)
    context.set_default_timeout(BUDGET_S * 1000)  # Same established 120 s boundary.
    try:
        context.add_init_script('Date.now = () => ' + str(zeit_ms) + ';')
        context.add_init_script('localStorage.setItem(' + json.dumps(SPEICHER) + ', ' +
                                json.dumps(json.dumps(ids)) + ');')
        page = context.new_page()
        page.goto(url + '/mein-dashboard', wait_until='networkidle')
        page.wait_for_selector('#dgrid [data-id]')
        return seite_messen(page, dashboard=True, bereiche=bereiche)
    finally:
        context.close()


def markdown(ergebnisse, metadaten):
    zeilen = ['# W12 — Vergleich alt gegen neu', '', '```json',
              json.dumps(metadaten, ensure_ascii=False, indent=2), '```', '']
    for seite, kacheln in ergebnisse.items():
        zeilen += ['## ' + seite, '']
        for k in kacheln:
            zeilen.append('### ' + k['kachel'] + ': ' + k['status'])
            for d in k['abweichungen']:
                zeilen += ['```json', json.dumps(d, ensure_ascii=False), '```']
    return '\n'.join(zeilen) + '\n'


def laufen(root, daten, exe, browser_exe, regeln, alt_revision='18549beb25', tiefenlinks=()):
    """Freeze once, render two isolated instances, stop both in finally."""
    dateien = sorted(daten.glob('*.json'))
    if not dateien:
        raise ValueError(f'Keine Quell-JSONs: {daten}')
    for f in dateien:
        json.loads(f.read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='cockpit-w12-') as tmp:
        temp = Path(tmp)
        eingefroren = temp / 'daten'
        eingefroren.mkdir()
        for f in dateien:
            shutil.copyfile(f, eingefroren / f.name)
        alt = _export(root, alt_revision, temp / 'alt-export')
        with ExitStack() as stack:
            url_a = stack.enter_context(_glance(alt, eingefroren, temp / 'alt', exe))
            url_b = stack.enter_context(_glance(root / 'tools/cockpit', eingefroren, temp / 'neu', exe))
            pw = stack.enter_context(sync_playwright())
            browser = pw.chromium.launch(executable_path=str(browser_exe), headless=True)
            stack.callback(browser.close)
            zeit_ms = int(time.time() * 1000)
            ua, ub = _render(browser, url_a, zeit_ms), _render(browser, url_b, zeit_ms)
            ids = sorted(set(ua) | set(ub))
            bereiche = {k: v['bereich'] for k, v in (ua | ub).items()}
            da = _dashboard(browser, url_a, ids, bereiche, zeit_ms)
            db = _dashboard(browser, url_b, ids, bereiche, zeit_ms)
            ergebnisse = {'uebersicht': vergleichen(ua, ub, regeln, tiefenlinks),
                          'mein-dashboard': vergleichen(da, db, regeln, tiefenlinks)}
            for name, u, d in [('alt', ua, da), ('neu', ub, db)]:
                if u.keys() != d.keys():
                    ergebnisse['mein-dashboard'].append({'kachel': name + ':katalog',
                        'status': 'unerlaubte Abweichung', 'abweichungen': [{
                            'art': 'auswahl', 'alt': sorted(u), 'neu': sorted(d), 'erlaubt': False}]})
        basis = _git(root, 'rev-parse', 'HEAD').decode().strip()
        meta = {'alt': alt_revision, 'neu': basis, 'basis_commit': basis,
                'stand': 'Arbeitsstand vor Commit',
                'inhalt_sha256': {
                    'tools/cockpit/' + name: hashlib.sha256(
                        (root / 'tools/cockpit' / name).read_bytes()).hexdigest()
                    for name in ('vergleich_alt_neu.py', 'vergleich_ausnahmen.json')},
                'produkt_diff_sha256': hashlib.sha256(_git(
                    root, 'diff', 'HEAD', '--', 'tools/cockpit')).hexdigest(),
                'daten': str(daten), 'dateien': [f.name for f in dateien],
                'viewport': VIEWPORT, 'probe_ports': [url_a, url_b], 'browser_zeit_ms': zeit_ms,
                'sha256': {f.name: hashlib.sha256((eingefroren / f.name).read_bytes()).hexdigest()
                           for f in dateien},
                'quellkopie': 'einmal eingefroren, bytegleich in beiden Läufen',
                'gepruefte_tiefenlinks': sorted(tiefenlinks)}
        return ergebnisse, meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--daten', type=Path, required=True, help='Ordner assets/daten/*.json')
    parser.add_argument('--glance', type=Path, required=True)
    parser.add_argument('--browser', type=Path, required=True)
    # Lauf 20 router decision: branch foot includes the accepted E22/main work.
    parser.add_argument('--alt', default='18549beb25')
    parser.add_argument('--ausnahmen', type=Path, default=Path(__file__).with_name('vergleich_ausnahmen.json'))
    parser.add_argument('--bericht', type=Path, required=True)
    parser.add_argument('--tiefenlink', action='append', default=[], metavar='KACHEL=URL',
                        help='Nur nach E5/E6 geprüfte exakte Dashboard-Ziele, wiederholbar; kein Bereich 1')
    args = parser.parse_args(argv)
    regeln = ausnahmen_pruefen(json.loads(args.ausnahmen.read_text(encoding='utf-8')))
    tiefenlinks = tiefenlinks_pruefen([tuple(e.split('=', 1)) for e in args.tiefenlink])
    ergebnis, meta = laufen(ROOT, args.daten.resolve(), args.glance.resolve(),
                           args.browser.resolve(), regeln, args.alt, tiefenlinks)
    sys.path.insert(0, str(ROOT))
    try:
        from utils import atomic_write_text, validate_code_write
    finally:
        sys.path.pop(0)
    atomic_write_text(args.bericht, markdown(ergebnis, meta), caller_hint='cockpit-w12-vergleich')
    pruefung = validate_code_write(str(args.bericht))
    if not pruefung['ok']:
        raise RuntimeError(pruefung)
    print(json.dumps(ergebnis, ensure_ascii=True))
    return int(any(not d['erlaubt'] for ks in ergebnis.values() for k in ks for d in k['abweichungen']))


if __name__ == '__main__':
    raise SystemExit(main())
