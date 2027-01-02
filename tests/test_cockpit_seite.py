"""E1/E10–E14: feste Konfiguration und optional echte Glance-/Browser-Verträge.

Runtime: KS_COCKPIT_GLANCE_EXE und KS_COCKPIT_BROWSER auf eigene Programme setzen.
Keine Downloads im Test, keine echte Ablage; alle Dateien/Browserprofile in tmp_path.
"""
from contextlib import contextmanager
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

import pytest
import yaml

import cockpit_erzeuger as ce
from start_hilfe import verborgen_kwargs
from _cockpit_probe import schema_probe as _schema_probe, probedaten
from test_cockpit_realkosten_quelle import daten as _e5b_quellen
from test_cockpit_orca_limits import welt as _e5b_limits
from cockpit_orca_limits import _kommando as _e5b_limits_kommando

# Wiederverwendung echter Quellen-Fixtures, keine zweite Datenform.
e5b_quellen, e5b_limits = _e5b_quellen, _e5b_limits
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

# Bestehender Import-Pfad fuer andere Testmodule bleibt erhalten.
schema_probe = _schema_probe

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Startet Glance und Edge sowie den Node-CDP-Leser für den echten Seiten-Test; Attrappen prüfen weder Glance-Rendering noch Browser-Verhalten.",
    zustaendig="Ticket #2818 / SYS-COCKPIT-01",
)

ROOT = Path(__file__).resolve().parents[1]
# Papier-Basis (Bestands-Tests): KS_PAPIER_ROOT bzw. Arbeitsbaum, nicht der Code-Ort.
PAPIER = Path(_ort_wurzeln.papier_basis())
VORLAGE = ROOT / "tools/cockpit"
CONFIG = VORLAGE / "glance.yml"
JS = VORLAGE / "assets/cockpit.js"
# V2: großzügiges Test-/Prozessbudget wie Quellgrenze, kein Produkt-Limit.
BUDGET = ce.ZEITGRENZE_S
# V2: 120 s auch für lokale Inhalts-Abrufe unter Testlast. Die 10 s von
# P-Bindung gelten ausschließlich der separaten LAN-Probe, nicht diesem Test.
HTTP_ZEIT = BUDGET
# E18 (Hans' Wort 2026-12-01, Übergabe #3119) und E20 (Mini #2799, Hans-Wort 2026-12-04): Teile nach dem abgenommenen Entwurf; der Entwurf (55 Teile,
# ENTWURF_W1_runde5_b.html) ist ein festes Papier und bleibt unverändert.
NACH_ENTWURF = ("ro_herz", "te_mut", "ro_alle", "ro_nachholen", "mo_hinweis",
                "ke_woche", "ke_modelle", "ke_nein", "ke_merge", "ke_runden",
                # W13 E5j: neue W13-Kacheln existieren nicht im W1-Entwurf.
                "rk_zahlt", "rk_voll", "rk_bringt",
                # SYS-REVIEWBOT-01 B6: Kachel Review-Bot nach dem W1-Entwurf.
                "rb_bot")
# Hans' Entwurf Bereich 1 vom 2026-12-17 ersetzt für diese Kacheln den W1-Entwurf.
NEU_ENTWORFEN_E22 = frozenset({
    "w_kpi", "h_kpi", "wv_kpi", "hp_kpi", "w_tab", "hg_tab",
    "hz_halt", "hz_alter", "hz_prot", "wv_tab", "wv_art",
})
# W10: alte Kachel-IDs (to_*, lf2/lf4/lf5) durch ke_* ersetzt; Abmeldung im Commit-Trailer.
IDS = (
    "w_kpi h_kpi wv_kpi hp_kpi w_tab hg_tab hz_halt hz_alter hz_prot wv_tab wv_art",
    "ht_tafel rb_bot", "ro_tab ro_faelle ro_meld ro_herz ro_alle ro_nachholen", "mo_kenn mo_matrix mo_prog mo_konto mo_kz mo_hinweis",
    # W13 E5b: drei neue Kacheln vor der unveraenderten alten Reihe.
    "gl_tab gl_zahlen gl_aus", "te_quar te_ci te_mut", "rk_zahlt rk_voll rk_bringt ke_woche ke_modelle ke_nein ke_merge ke_runden",
    "sy_tacho sy_top5 sy_kenn sy_dienste", "ho_kenn ho_tab ho_ev sk_tab",
    "ti_zahlen ti_zuletzt ti_marken ti_notw", "vg_liste vg_ideen",
    "le_tacho le_kenn le_dienste le_tor lf0 lf1 lf3 lf_weg",
)


KE_IDS = ('ke_woche', 'ke_modelle', 'ke_nein', 'ke_merge', 'ke_runden')
RK_IDS = ('rk_zahlt', 'rk_voll', 'rk_bringt')
# W13 E5b2: unabhaengige Soll-Menge oben, eine Quelle fuer alle Anzahl-Proben.
TEILZAHL = sum(len(gruppe.split()) for gruppe in IDS)

# W12 E5 / Lauf24: Zuordnung aus MEMO_SYS-COCKPIT-01_W12_Tiefe.md „Kachel → Ziel“;
# IDs aus dem Beleg lf_dashboards.md unter REL_BELEGE/cockpit_w12,
# unabhängig vom Template (Papier-Ort über wurzeln, kein fester Ablagepfad).
W12_LF_BASIS = 'http://localhost:3100/project/cmvf6w9t60007qs66rx8unwdz/dashboards/'
W12_LF_ZIELE = {
    'ke_woche': W12_LF_BASIS + 'cmxvoktki00ofqs67iysbhtjp',
    'ke_modelle': W12_LF_BASIS + 'cmxvoktki00ofqs67iysbhtjp',
    'lf0': W12_LF_BASIS + 'cmxvoktki00ofqs67iysbhtjp',
    'lf1': W12_LF_BASIS + 'cmxvoktki00ofqs67iysbhtjp',
    'ke_nein': W12_LF_BASIS + 'cmxvoktn900opqs67sp5llpef',
    'lf3': W12_LF_BASIS + 'cmxvoktn900opqs67sp5llpef',
    'ke_merge': W12_LF_BASIS + 'cmxvoktrm00p1qs67c0mucepr',
}


def wmw3_referenz_mit_sechster_rolle(rel, referenz):
    # V7 / #5536: nur die sechste Rolle in mo_matrix auf die alte Vorlage
    # projizieren, samt ihrem sechsten Rasterplatz. Alle Inhalte/Stile bleiben
    # danach streng verglichen; keine ganzen Panels/Knoten ausnehmen.
    if rel == 'glance.yml':
        treffer = re.search(r'(options: &o_mo_matrix [^\n]*rollen_satz: )(\[[^\n]*?\])', referenz)
        assert treffer is not None, 'Historische Matrix-Option fehlt'
        rollen = yaml.safe_load(treffer[2])
        aktuell = next(w['options']['rollen_satz'] for w in teile(config_lesen())
                       if w.get('options', {}).get('teil') == 'mo_matrix')
        assert len(aktuell) == 6 and aktuell[-1]['name'] == 'code-review'
        assert rollen == aktuell[:5], 'Nur die sechste Rolle darf abweichen'
        zusatz = yaml.safe_dump(aktuell[-1], default_flow_style=True, allow_unicode=True).strip()
        return referenz[:treffer.start(2)] + treffer[2][:-1] + ', ' + zusatz + ']' + referenz[treffer.end(2):]
    if rel == 'assets/cockpit.css':
        alt = '.matrix-rollen{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))'
        assert referenz.count(alt) == 1, 'Historisches Fünfer-Raster fehlt'
        return referenz.replace(alt, alt.replace('repeat(5,', 'repeat(6,'), 1)
    return referenz


# E13: nur die vier abgenommenen Link-Ziele in historischen Referenzen nachziehen.
E13_ZIELE = {'w_kpi': 'w_tab', 'h_kpi': 'hg_tab', 'wv_kpi': 'wv_tab', 'hp_kpi': 'hz_prot'}
# E16 / V7: genau dieser beauftragte CI-Link wechselt; alle anderen hrefs bleiben streng.
E16_CI_ALT = 'https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-tests-pc.yml'
E16_CI_NEU = 'https://github.com/Hans-Henschel/ks-bau/actions/workflows/ks-bau-pruefung.yml'


# #5795 / V7: genau dieser neue Link in der Kachel vg_ideen fehlt den historischen Staenden.
IDEEN_LINK = 'http://127.0.0.1:47931/'
IDEEN_ZEILE = ('{{ if eq $id "vg_ideen" }}<a href="' + IDEEN_LINK + '" target="_blank" '
               'rel="noopener">Ideen-Eingang ↗</a>{{ end }}')


def ideen_zeile_in_referenz(vorlage):
    # Die neue Vorlagenzeile hinterlaesst in jeder Kachel eine Leerzeile (der Link selbst nur in
    # vg_ideen): allein diese Zeile in die alte Vorlage nachziehen, der Vergleich bleibt streng.
    treffer = list(re.finditer(
        r'\n([ \t]*)\{\{ if eq \$id "vg_ideen" \}\}<a href="[^"\n]*issues/2618">[^\r\n]*', vorlage))
    assert len(treffer) == 1, 'Historische #2618-Zeile fehlt'
    t = treffer[0]
    return vorlage[:t.end()] + '\n' + t[1] + IDEEN_ZEILE + vorlage[t.end():]


def _e13_alte_linkziele(html):
    for alt, neu in E13_ZIELE.items():
        html = html.replace(f'href="/{alt}-detail"', f'href="/{neu}-detail"')
    return html


def w12_e5_bestand_ohne_zusatzlinks(dom):
    # V7 / Lauf24: nur die separat gegen e1bbdbc1a7 bewiesenen E5-Zusaetze
    # aus historischen Gleichheits-Proben nehmen; alte hrefs bleiben geprueft.
    # W13 E5b2: nur additive rk_*-Panels fehlen der historischen Referenz;
    # deren Inhalt wird separat vollstaendig in test_e5b* geprueft.
    for ident in RK_IDS:
        for panel in dom.select('#p-' + ident):
            panel.find_parent(class_='ks-widget').decompose()
    # W13 E5c: allein der beauftragte lf1-Preis-Hinweis ist im Altvergleich neu.
    for node in dom.select('#p-lf1'):
        for text in list(node.find_all(string=True)):
            if ' Langfuse-Preis, Claude-Cache zu 5 Minuten gerechnet' in text:
                text.replace_with(text.replace(' Langfuse-Preis, Claude-Cache zu 5 Minuten gerechnet', ''))
    for ident, href in W12_LF_ZIELE.items():
        for a in dom.select('#p-' + ident + ' a.mehr'):
            if a.get('href') == href and a.get_text() == 'mehr in Langfuse':
                assert set(a.attrs) == {'class', 'href'}
                a.decompose()


def w12_e5_browser_ohne_zusatzlinks(page):
    # Gleiche additive Panel-Ausnahme, keine CSS-/Bestands-Ausnahme.
    # W13 E5c: historische Stilgleichheit gilt nicht fuer den beauftragten Quellenwechsel;
    # deren neue Quellenwerte/DOM werden in den E5c-Tests unverkuerzt geprueft.
    page.evaluate('ids=>ids.forEach(id=>document.querySelector("#p-"+id)?.closest(".ks-widget").remove())',
                  (*RK_IDS, 'ke_woche', 'ke_modelle', 'lf0'))
    # W13 E5c: nur den separat geprueften neuen lf1-Hinweis aus historischen Stilen nehmen.
    page.evaluate('''()=>{const p=document.querySelector('#p-lf1');if(!p)return;
      const walker=document.createTreeWalker(p,NodeFilter.SHOW_TEXT);
      while(walker.nextNode())walker.currentNode.textContent=walker.currentNode.textContent.replace(' Langfuse-Preis, Claude-Cache zu 5 Minuten gerechnet','');}''')
    page.evaluate('''ziele=>Object.entries(ziele).forEach(([id,href])=>{
        document.querySelectorAll('#p-'+id+' a.mehr').forEach(a=>{
            if(a.getAttribute('href')===href && a.textContent==='mehr in Langfuse') a.remove();
        });
    })''', W12_LF_ZIELE)


@pytest.mark.parametrize('slug', ['uebersicht', 'mein-dashboard'])
def test_w12_e5_dashboard_links_und_alte_href(w12_glance, tmp_path, slug):
    """Lauf24 / Plan E5: „danach Links in den Kacheln ... setzen“.

    Nächster: test_w12_mein_dashboard_gleiche_bausteine_auf_fixture vergleicht
    zwei neue Seiten, nicht die Ziel-IDs oder alte hrefs gegen e1bbdbc1a7.
    RED: zugeordnete Kacheln haben keinen zusätzlichen Dashboard-Link.
    Fängt falsche/fehlende/doppelte Links und Alt-Linkverlust auf Fixture-Daten;
    fängt nicht Anmeldung, Live-Erreichbarkeit oder Widget-Zeichnung (E6).
    """
    from playwright.sync_api import sync_playwright
    from test_cockpit_vergleich import v
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Lauf24 verlangt den benannten Browser, kein Skip'
    basis = v._export(ROOT, 'e1bbdbc1a7', tmp_path / 'alt-export')
    # W13: nur gemeinsame Alt-Link-Menge; neue RK-Links separat in E5b.
    ids = [t['options']['teil'] for t in teile(config_lesen()) if t['options']['teil'] not in RK_IDS]
    with v._glance(basis, w12_glance[1] / 'assets/daten', tmp_path / 'alt',
                   Path(os.environ['KS_COCKPIT_GLANCE_EXE'])) as alt_url, sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.add_init_script('localStorage.setItem("ks_w1_r5b_auswahl_v1", ' + json.dumps(json.dumps(ids)) + ')')
            selector = ('#dgrid > [data-id]' if slug == 'mein-dashboard' else '.ber .teil') + ''.join(':not([data-id="' + i + '"])' for i in RK_IDS)
            messungen = []
            for url in (alt_url, w12_glance[0]):
                page.goto(url + '/' + slug)
                page.wait_for_function('(s)=>document.querySelectorAll(s).length===' + str(len(ids)), arg=selector)
                messungen.append(page.locator(selector).evaluate_all('''ns=>Object.fromEntries(ns.map(n=>[n.dataset.id,{
                    links:Array.from(n.querySelectorAll('a[href]'),a=>a.getAttribute('href')),
                    neu:Array.from(n.querySelectorAll('a.mehr'),a=>({text:a.textContent.trim(),href:a.getAttribute('href')}))
                        .filter(a=>a.text==='mehr in Langfuse')
                }]))'''))
            alt, neu = messungen
            assert set(alt) == set(neu) == set(ids)
            for ident in ids:
                # E13: gleiche Multimenge, nur die vier festen Ziele der alten Kacheln ersetzen.
                alte_links = Counter('/' + E13_ZIELE[ident] + '-detail'
                                     if ident in E13_ZIELE and h == '/' + ident + '-detail' else h
                                     for h in alt[ident]['links'])
                # E16 / V7: nur das exakte CI-Ziel in te_ci und sy_dienste ersetzen,
                # mit unveraenderter Vielfachheit; kein Freibrief fuer andere Links.
                if ident in ('te_ci', 'sy_dienste') and E16_CI_ALT in alte_links:
                    alte_links[E16_CI_NEU] += alte_links.pop(E16_CI_ALT)
                if ident == 'vg_ideen':
                    alte_links[IDEEN_LINK] += 1  # #5795 / V7: genau einmal, nur in dieser Kachel.
                links = Counter(neu[ident]['links'])
                # W13 E6: „Details ▸“ der Bereich-7-Kacheln und die lf0-Ziele fuehren auf Seiten.
                seiten = KE_IDS if ident in KE_IDS else ('ke_nein', 'ke_merge', 'ke_modelle') if ident == 'lf0' else ()
                for k in seiten:
                    if alte_links.get('#m-' + k):
                        alte_links['/' + k + '-detail'] += alte_links.pop('#m-' + k)
                assert not alte_links - links, (slug, ident, alte_links, links)
                if ident in W12_LF_ZIELE:
                    assert neu[ident]['neu'] == [{'text': 'mehr in Langfuse', 'href': W12_LF_ZIELE[ident]}], (slug, ident)
                    assert links - alte_links == Counter([W12_LF_ZIELE[ident]])
                else:
                    assert neu[ident]['neu'] == [], (slug, ident)
                    assert links == alte_links, (slug, ident)
        finally:
            br.close()


# W12 Lauf 3, E1: echter Glance mit eingefrorenen Quell-JSONs.
# Nächster Bestand: test_echter_quellausfall_bleibt_lokal_und_alter_ehrlich
# prüft nur die Hülle wartende, nicht Teilfehler/Leerstand neuer Reihen.
W12_REIHEN = ('ke_woche', 'ke_merge', 'lf3', 'sy_tacho')


@pytest.fixture(scope='module')
def w12_glance(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp('cockpit-w12'), True) as instanz:
        yield instanz


# W12 E4 / Lauf17: jeder Test treibt Glance mit Fixture-JSON, keine Live-Quelle.
# Betroffene Stellen: gemeinsames Kacheltemplate + CSS, Dashboard-Klone,
# Herzschlag-Konsument. Sammler/Schema/JS/Slugs/Bereich1/Details: leer.
@pytest.mark.parametrize('status,wort', [('online', 'läuft'), ('veraltet', 'veraltet'),
                                         ('fehlt', 'fehlt'), ('unlesbar', 'unlesbar')])
def test_w12_e4_herz_wort_original_und_drei_quellbloecke(glance_herz, status, wort):
    """Plan E4: „Herzschlag-Kärtchen zeigt Rohtext“ (Beispiel5).

    Nächster: test_ro_herz_dauerprozess_anzeige_und_ausfall prüft Ausfall,
    nicht Wort/Original/lesbare Karten. Fängt nicht Live-Quelle/Leseeindruck.
    RED: Status ist bislang eine rohe Textzeile ohne Original-Tooltip.
    """
    from bs4 import BeautifulSoup
    panel = BeautifulSoup(herz_kachel(glance_herz, herz_daten(dauer__status=status)), 'html.parser')
    pill = panel.select_one('[data-herz-status]')
    assert pill is not None, 'Dauerprozess braucht Wort-Pille mit Original'
    assert pill.text.strip() == wort and pill['title'] == 'Original: ' + status
    assert pill['data-herz-status'] == status
    assert len(panel.select('.herz-fakten > .herz-block')) == 3
    assert not panel.select('.herz-block.runner'), 'Runner ist kein Feld im aktuellen Schema'
    assert ('ks-fehler' in panel.select_one('.herz-dauer')['class']) == (status != 'online')
    assert '120' in panel.text and 'angekommen 5 von 5' in panel.text


def test_w12_e4_tafel_abzuhaken_volltext_statt_abschneiden(ke_browser, glance):
    """Plan E4: „Bereich 2 (Halte-Tafel, ht_tafel)“; Foto02 Befehle abgeschnitten.

    Nächster: test_w12_bereich2_kopfzahl_spalten_und_breiten schützt nur
    Schaltersäulen, nicht Abhaktexte. Fängt nicht Hans' Eindruck/Live-Daten.
    RED: kurztext besitzt weder Tooltip noch umbrechenden Darstellungsvertrag.
    """
    page, _ = ke_browser
    page.goto(glance[0] + '/uebersicht', wait_until='networkidle')
    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
    rows = page.locator('#p-ht_tafel .ks-abhaken')
    daten = json.loads((glance[1] / 'assets/daten/halte.json').read_text(encoding='utf-8'))['daten']
    assert rows.count() == len(daten['kurzliste'])
    for i, quellzeile in enumerate(daten['kurzliste']):
        row = rows.nth(i)
        # cockpit.js setzt den vollständigen Zeilentext als Tooltip, samt Ticket/Art.
        assert quellzeile['kurztext'] in row.get_attribute('title')
        assert quellzeile['kurztext'] in row.inner_text()
        stil = row.evaluate('n=>({wrap:getComputedStyle(n).whiteSpace,overflow:getComputedStyle(n).overflow})')
        assert stil['wrap'] == 'normal' and stil['overflow'] == 'visible', stil
        assert row.locator('a').get_attribute('href') == quellzeile['url']
    assert page.locator('#p-ht_tafel .ks-feste').inner_text().startswith('fest an, kein Schalter')


def test_w12_e4_vergessen_kategorien_mit_zahl_und_grund(w12_glance):
    """Plan E4: „Bereich 11 („Vielleicht vergessen“)“; Foto11 dünne Textliste.

    Nächster: test_d2_vergessen_ampelzeilen_mit_grund schützt Ampeln/Gründe,
    nicht Zahlkarten/Kategorienkopf. Fängt nicht Lesbarkeit/Live-Zahlen.
    RED: keine Kopfzahl und kein kennzahlen-Kartenraster.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    panel = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser').select_one('#p-vg_liste')
    felder = next(w['options']['felder'] for w in teile(config_lesen()) if w['options']['teil'] == 'vg_liste')
    felder = [f for f in felder if f.get('typ') != 'liste']
    assert panel.select_one('.kopfzahl b'), 'Kategorienkopf fehlt'
    assert int(panel.select_one('.kopfzahl b').text) == len(felder)
    rows = panel.select('.vergessen.kennzahlen > li')
    assert len(rows) == len(felder)
    daten = json.loads((ziel / 'assets/daten/vergessen.json').read_text(encoding='utf-8'))['daten']
    for row, feld in zip(rows, felder):
        wert = daten[feld['pfad'].split('.')[-1]]
        assert row.select_one('.num').text == ('nicht erhoben' if wert is None else str(wert))
        assert feld['grund'] in row.select_one('.fund-grund').text
    assert panel.select('.fund-hinweis'), 'Messlücken dürfen nicht verschwinden'


@pytest.mark.parametrize('ident', ['mo_konto', 'ho_kenn'])
def test_w12_e4_duenne_kacheln_mehr_aussage_aus_eigener_quelle(w12_glance, ident):
    """Plan E4: „dünne Kacheln „Konto-Zustand“ … und „Hooks – Kennzahlen““.

    Nächster: test_w12_bereich4_kopfzahl_spalten_und_breiten prüft Matrix,
    test_w12_bereich9_kopfzahlen_spaltenfolge_und_breiten nur Tabellen.
    Fängt fehlende Zählung/Einordnung; nicht Kontingente oder Hook-Wirkung.
    RED: Konto ohne Kontenzahl, Hooks ohne sichtbaren Messvorbehalt.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    panel = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser').select_one('#p-' + ident)
    assert panel.select_one('.kopfstand'), 'Stand bleibt sichtbar'
    assert panel.select_one('.e4-einordnung'), 'Aussagegrenze muss sichtbar sein'
    if ident == 'mo_konto':
        daten = json.loads((ziel / 'assets/daten/modelle.json').read_text(encoding='utf-8'))['daten']['je_zugang']
        assert int(panel.select_one('.kopfzahl b').text) == len(daten)
        assert 'kein Kontingent' in panel.select_one('.e4-einordnung').text
        assert [x.text for x in panel.select('dt')] == list(daten)[:5]
        assert [x.text for x in panel.select('dd')] == list(map(str, daten.values()))[:5]
    else:
        daten = json.loads((ziel / 'assets/daten/hooks_skripte.json').read_text(encoding='utf-8'))['daten']
        werte = [x.text for x in panel.select('.facts.kennzahlen b.num')]
        assert werte == [str(daten['hook_eintraege']), str(daten['huellen'])]
        assert 'ob die Hooks feuern, ist nicht gemessen' in panel.select_one('.e4-einordnung').text


def test_w12_bereich2_kopfzahl_spalten_und_breiten(w12_glance):
    """Lauf 5(b): fehlende Kopfzahl, Rangfolge und feste Inhaltsbreiten.

    Nächster Bestand: Tafel-DOM-Tests prüfen Stellung/Abhaken, nicht Layout.
    Fängt nicht den Leseeindruck oder Live-Daten (Fixture-JSON).
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
    panel = dom.select_one('#p-ht_tafel')
    tabelle = panel.select_one('table')
    daten = json.loads((ziel / 'assets/daten/tafel.json').read_text(encoding='utf-8'))
    assert int(panel.select_one('.kopfzahl b').text) == len(daten['daten']['stellungen'])
    assert [th.text for th in tabelle.select('th')] == ['Schalter', 'Stellung', 'Wofür', 'Herkunft']
    assert 'fest' in tabelle['class']
    assert all(c.get('style', '').startswith('width:') for c in tabelle.select('col'))
    assert all(set(c.get('class', [])) & {'kurz', 'lang'} for c in tabelle.select('th, td'))
    assert not dom.select('#g1 .kopfzahl')


def test_w12_bereich3_kopfzahlen_spalten_und_ergebnis_zuletzt(w12_glance):
    """Lauf 5(b): Ergebnis statisch zuletzt, Kopfzahlen aus Fixture-Zeilen.

    Nächster Bestand: E2-Meldungstest prüft sieben Zellen, nicht deren Breite;
    Bereich-1/Detail-Vergleich schützt andere Inhalte, nicht Bereich-3-Layout.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
    daten = json.loads((ziel / 'assets/daten/routinen.json').read_text(encoding='utf-8'))['daten']
    for ident, pfad in [('ro_tab', 'routinen'), ('ro_alle', 'alle_routinen'),
                        ('ro_meld', 'handlungsbedarf')]:
        panel = dom.select_one('#p-' + ident)
        table = panel.select_one('table')
        assert int(table.find_previous_sibling(class_='kopfzahl').select_one('b').text) == len(daten[pfad])
        assert 'fest' in table['class']
        assert all(set(c.get('class', [])) & {'kurz', 'lang', 'leer'} for c in table.select('th, td'))
        assert len(table.select('col')) == len(table.select('th'))
    alle = dom.select_one('#p-ro_alle table')
    assert [t.text for t in alle.select('th')] == [
        'Ort', 'Name', 'Zustand', 'Takt', 'Nächster Lauf', 'Letzter Lauf',
        'Dauer', 'Bot', 'Grund', 'Ergebnis']
    assert 'leer' in alle.select('th')[-1]['class']
    assert '64px' in alle.select('col')[-1]['style']
    assert all('leer' in tr.select('td')[-1]['class'] for tr in alle.select('tbody tr'))
    assert not dom.select('#g1 .kopfzahl')


def test_matrix_rollen_kopf_passt_in_spalte():
    """#5536 / W-MW-3, Beispiel 2: Review bleibt in der Modell-Liste.

    Fängt zu lange Kurz-Titel ohne Browser/Glance; fängt nicht das Rendering.
    Nächster: test_d2_spaltenkoepfe_ohne_abschnitt_browser misst echtes DOM,
    entfällt aber ohne die externen Programme. RED: „Review“ hat sechs Zeichen.
    """
    optionen = next(w['options'] for w in teile(config_lesen())
                    if w.get('options', {}).get('teil') == 'mo_matrix')
    rollen = optionen['rollen_satz']
    assert len(rollen) == 6
    assert rollen[-1]['name'] == 'code-review'
    # Bestehender Kurz-Titelrahmen: Recon/Route haben fünf Zeichen;
    # die sechsteilige Matrix darf keinen längeren Kopf einführen.
    assert all(0 < len(r['titel']) <= 5 for r in rollen), rollen
    css = (VORLAGE / 'assets/cockpit.css').read_text(encoding='utf-8')
    assert '.matrix-rollen{display:grid;grid-template-columns:repeat(6,minmax(0,1fr))' in css
    assert '<span title="{{ .name }}">{{ .titel }}</span>' in CONFIG.read_text(encoding='utf-8')


def test_w12_bereich4_kopfzahl_spalten_und_breiten(w12_glance):
    """Lauf 9(b), Plan E3: „je Tabelle Kopfzahl“, feste Spalten.

    Naechster Test: Bereich2-Kopfzahl; faengt keine fehlende Matrix-Kopfzahl
    oder verlorene Rollen-Kopfzeilen. Nicht: Live-Daten/Leseeindruck.
    Verify RED: alte Matrix hat weder Kopfzahl noch table.fest.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
    daten = json.loads((ziel / 'assets/daten/modelle.json').read_text(encoding='utf-8'))['daten']
    panel = dom.select_one('#p-mo_matrix')
    table = panel.select_one('table')
    assert panel.select_one('.kopfzahl b'), 'Matrix: Kopfzahl fehlt'
    assert int(panel.select_one('.kopfzahl b').text) == len(daten['matrix'])
    assert 'fest' in table['class']
    # Rollen stammen aus der Baustein-Option, nicht aus Entwurfs-Zahlen.
    optionen = next(w['options'] for w in teile(config_lesen())
                    if w.get('options', {}).get('teil') == 'mo_matrix')
    rollen = [r['titel'] for r in optionen['rollen_satz']]
    assert [t.get_text(' ', strip=True) for t in table.select('th')] == [
        'Modell', 'Hersteller', 'Stärke', ' '.join(rollen), 'Details']
    assert len(table.select('col')) == len(table.select('th'))
    assert all(set(c.get('class', [])) & {'kurz', 'lang', 'leer'} for c in table.select('th, td'))
    for col in table.select('col[style]'):
        breite = float(col['style'].removeprefix('width:').removesuffix('px'))
        assert 70 <= breite <= 230
    assert not dom.select('#g1 .kopfzahl')


def test_w12_bereich5_kopfzahlen_spalten_und_status(w12_glance):
    """Lauf 9(b), E3: „läuft/Fehler als Pille“, Kopfzahl aus Fixture.

    Naechster Test: E2 graph_ungeprueft prueft nur einen Status, nicht
    Graph-Kopfzahl/Spaltenfolge/Gruppentabelle. Nicht: Live/Lesbarkeit.
    Verify RED: Graph-Tabellen haben keine Kopfzahl/festen Spalten.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
    daten = json.loads((ziel / 'assets/daten/graph.json').read_text(encoding='utf-8'))['daten']
    for ident, gesamt in [('gl_tab', len(daten['laeufe'])),
                           ('gl_aus', len({r['stand'] for r in daten['laeufe']}))]:
        panel = dom.select_one('#p-' + ident)
        table = panel.select_one('table')
        assert panel.select_one('.kopfzahl b'), ident + ': Kopfzahl fehlt'
        assert int(panel.select_one('.kopfzahl b').text) == gesamt
        assert 'fest' in table['class']
        assert len(table.select('col')) == len(table.select('th'))
        assert all(set(c.get('class', [])) & {'kurz', 'lang', 'leer'} for c in table.select('th, td'))
    table = dom.select_one('#p-gl_tab table')
    assert [t.text for t in table.select('th')] == [
        'Welle', 'Ticket', 'Stand', 'Jüngster Start', 'Details', 'Beleg']
    for zelle in table.select('tbody tr td:nth-child(3)'):
        pill = zelle.select_one('.pill[data-z]')
        assert pill, zelle
        rohwert = zelle.select_one('[data-stand]')['data-stand']
        assert rohwert in {r['stand'] for r in daten['laeufe']}
        assert pill['data-z'] == {'laeuft': 'info', 'fehler': 'bad', 'beendet': 'ok'}.get(rohwert, 'mute')
        assert pill['title'] == 'Original: ' + rohwert


def test_w12_bereich2_3_bestand_und_css_scope_auf_fixture(w12_glance, tmp_path, monkeypatch):
    """Lauf 5(b): gleiche Zellen/Links trotz Rangfolge, CSS bleibt lokal.

    Nächster Test test_w12_bereich1_und_alle_details_gleich_auf_fixture schützt
    HTML, nicht berechnete Stile oder nach Kopfname zugeordnete Spalten.
    Absicherung: kein neuer Rotlauf beansprucht. Nicht: Live-Daten/Lesbarkeit.
    """
    from bs4 import BeautifulSoup
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W12 CSS-Scope-Probe braucht KS_COCKPIT_BROWSER')
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(VORLAGE, alt)
    # Letzter Stand vor Lauf 5; kein Checkout und kein weiterer Worktree.
    for rel in ('glance.yml', 'assets/cockpit.css'):
        cp = subprocess.run(['git', 'show', 'fc29f53efc:tools/cockpit/' + rel],
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=BUDGET)
        ce.atomar(alt / rel, cp.stdout.decode('utf-8'))
    with monkeypatch.context() as m:
        # contextmanager.__globals__ ist contextlib, nicht der Generator.
        # Die echte Generator-Naht setzen, sonst liefen beide Seiten neu.
        m.setitem(glance_starten.__wrapped__.__globals__, 'VORLAGE', alt)
        with glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
            for quelle in (w12_glance[1] / 'assets/daten').glob('*.json'):
                ce.atomar(alt_ziel / 'assets/daten' / quelle.name, quelle.read_text(encoding='utf-8'))
            quellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                       for p in (w12_glance[1] / 'assets/daten').glob('*.json') if p.stem != 'index'}
            def gleicher_stand():
                content = http(alt_url + '/api/pages/uebersicht/content/')
                panels = Seite(content).teile
                return content if panels and all(p.get('data-erzeugt') == quellen[p['data-quelle']]
                    for p in panels if p['data-quelle']) else None
            basis = BeautifulSoup(warte_auf(gleicher_stand, 'Lauf-5-Basis wartet auf Fixture'), 'html.parser')
            neu = BeautifulSoup(http(w12_glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
            # Kontroll-Mutation der Vergleichsnaht: alt muss wirklich alt sein.
            assert not basis.select('#p-ro_tab .kopfzahl')
            assert neu.select('#p-ro_tab .kopfzahl')
            for ident in IDS[1].split() + IDS[2].split():
                a, n = basis.select_one('#p-' + ident), neu.select_one('#p-' + ident)
                assert Counter(x['href'] for x in a.select('a[href]')) == Counter(x['href'] for x in n.select('a[href]')), ident
                at, nt = a.select('table'), n.select('table')
                assert len(at) == len(nt), ident
                for ta, tn in zip(at, nt, strict=True):
                    def zeilen(t):
                        kopf = [h.get_text(' ', strip=True) for h in t.select('thead th')]
                        return [dict(zip(kopf, [c.get_text(' ', strip=True) for c in r.select('td')], strict=True))
                                for r in t.select('tbody tr')]
                    assert zeilen(ta) == zeilen(tn), ident
                # Vorhandene Tooltips bleiben, zusaetzliche Volltexte sind erlaubt.
                assert not (Counter(x['title'] for x in a.select('[title]')) -
                            Counter(x['title'] for x in n.select('[title]'))), ident
            with sync_playwright() as pw:
                with pw.chromium.launch(executable_path=browser, headless=True) as br:
                    snapshots = []
                    for label, url in [('alt', alt_url), ('neu', w12_glance[0])]:
                        # 1600 px: bestehende W9-Leseprobe, kein Produkt-Limit.
                        page = br.new_page(viewport={'width': 1600, 'height': 1000})
                        # Gleiche Date-Uhr fuer Alters-Texte beider Renderings;
                        # sonst kann ein Minutenwechsel Spaltenbreiten aendern.
                        page.clock.set_fixed_time(datetime.fromisoformat(quellen['system']))
                        page.goto(url + '/uebersicht', wait_until='networkidle', timeout=BUDGET * 1000)
                        page.wait_for_selector('#g3', timeout=BUDGET * 1000)
                        page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
                        snapshots.append(page.locator('details.ber:not(#g2):not(#g3):not(#g4):not(#g5):not(#g6):not(#g7):not(#g8):not(#g9):not(#g10):not(#g11):not(#g12) .panel, details.ber:not(#g2):not(#g3):not(#g4):not(#g5):not(#g6):not(#g7):not(#g8):not(#g9):not(#g10):not(#g11):not(#g12) .panel *').evaluate_all(
                            'ns=>ns.map(n=>{const s=getComputedStyle(n);return Object.fromEntries([...s].map(k=>[k,s.getPropertyValue(k)]))})'))
                        for bereich in (2, 3):
                            page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_{label}.png'))
                        if label == 'neu':
                            assert page.locator('#g2 table').evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
                            assert page.locator('#g3 #p-ro_alle table').evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
                        page.close()
                    # V7: spaetere E3-Etappen nicht als Regression werten.
                    # Lauf15-Parameter schuetzt 1..11 gegen 4b1c43b1ed;
                    # historische g12-Scope-Erwartung wird dadurch ersetzt.
                    assert snapshots[0] == snapshots[1], 'Ausserhalb Bereich 2..7: berechnete Stile veraendert'


def test_w12_bereich4_5_bestand_und_css_scope_auf_fixture(w12_glance, tmp_path, monkeypatch):
    """Lauf 9(a/b): Inhalte erhalten, Stile nur in 4/5 veraendern.

    Naechster Test: Bereich2_3_bestand hat eine aeltere Basis und schuetzt
    die damals gebauten Bereiche nicht. Faengt nicht Live-Daten/Lesbarkeit.
    Absicherung auf demselben Fixture; Rotlaeufe der Kopfzahl-Tests separat.
    """
    from bs4 import BeautifulSoup
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W12 Lauf-9-Scope-Probe braucht KS_COCKPIT_BROWSER')
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(VORLAGE, alt)
    for rel in ('glance.yml', 'assets/cockpit.css'):
        cp = subprocess.run(['git', 'show', '219a711a64:tools/cockpit/' + rel],
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=BUDGET)
        # V7 / #5536: ausschließlich die sechste Matrix-Rolle ausnehmen.
        ce.atomar(alt / rel, wmw3_referenz_mit_sechster_rolle(rel, cp.stdout.decode('utf-8')))
    with monkeypatch.context() as m:
        m.setitem(glance_starten.__wrapped__.__globals__, 'VORLAGE', alt)
        with glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
            for quelle in (w12_glance[1] / 'assets/daten').glob('*.json'):
                ce.atomar(alt_ziel / 'assets/daten' / quelle.name, quelle.read_text(encoding='utf-8'))
            quellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                       for p in (w12_glance[1] / 'assets/daten').glob('*.json') if p.stem != 'index'}
            def gleicher_stand():
                content = http(alt_url + '/api/pages/uebersicht/content/')
                panels = Seite(content).teile
                return content if panels and all(p.get('data-erzeugt') == quellen[p['data-quelle']]
                    for p in panels if p['data-quelle']) else None
            basis = BeautifulSoup(warte_auf(gleicher_stand, 'Lauf-9-Basis wartet auf Fixture'), 'html.parser')
            neu = BeautifulSoup(http(w12_glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
            assert not basis.select('#p-mo_matrix .kopfzahl')
            assert neu.select('#p-mo_matrix .kopfzahl')
            for ident in IDS[3].split() + IDS[4].split():
                a, n = basis.select_one('#p-' + ident), neu.select_one('#p-' + ident)
                assert Counter(x['href'] for x in a.select('a[href]')) == Counter(x['href'] for x in n.select('a[href]')), ident
                at, nt = a.select('table'), n.select('table')
                assert len(at) == len(nt), ident
                for ta, tn in zip(at, nt, strict=True):
                    def zeilen(t):
                        kopf = [h.get_text(' ', strip=True) for h in t.select('thead th')]
                        return [dict(zip(kopf, [c.get('title', c.get_text(' ', strip=True))
                                               for c in r.select('td')], strict=True))
                                for r in t.select('tbody tr')]
                    assert zeilen(ta) == zeilen(tn), ident
                assert not (Counter(x['title'] for x in a.select('[title]')) -
                            Counter(x['title'] for x in n.select('[title]'))), ident
            with sync_playwright() as pw:
                with pw.chromium.launch(executable_path=browser, headless=True) as br:
                    snapshots = []
                    for label, url in [('alt', alt_url), ('neu', w12_glance[0])]:
                        # 1600 px: bestehende W9-Leseprobe, kein Produkt-Limit.
                        page = br.new_page(viewport={'width': 1600, 'height': 1000})
                        page.clock.set_fixed_time(datetime.fromisoformat(quellen['system']))
                        page.goto(url + '/uebersicht', wait_until='networkidle', timeout=BUDGET * 1000)
                        page.wait_for_selector('#g5', timeout=BUDGET * 1000)
                        page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
                        snapshots.append(# V7 E4: Bereiche2/3 sind nun absichtlich geändert; der zusätzliche
                        # 3f0930f881-Parameter unten schützt den aktuellen E4-Scope.
                        page.locator('details.ber:not(#g2):not(#g3):not(#g4):not(#g5):not(#g6):not(#g7):not(#g8):not(#g9):not(#g10):not(#g11):not(#g12) .panel, details.ber:not(#g2):not(#g3):not(#g4):not(#g5):not(#g6):not(#g7):not(#g8):not(#g9):not(#g10):not(#g11):not(#g12) .panel *').evaluate_all(
                            'ns=>ns.map(n=>{const s=getComputedStyle(n);return {__node:n.closest(".panel").id+" "+n.tagName+" "+n.className,...Object.fromEntries([...s].map(k=>[k,s.getPropertyValue(k)]))}})'))
                        ce.json_schreiben(tmp_path / f'snapshot_{label}.json', snapshots[-1])
                        for bereich in (4, 5):
                            page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_{label}.png'))
                        if label == 'neu':
                            for ident in ('mo_matrix', 'gl_tab'):
                                assert page.locator('#p-' + ident + ' table').evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
                            # Bestehender JS-Verbraucher verteilungen() ersetzt
                            # die Ausgangstabelle durch Balken, kein Weglassen.
                            assert page.locator('#p-gl_aus .verteilung .balken').count() == len(basis.select('#p-gl_aus tbody tr'))
                            # Lauf 10: nicht CSS-Deklarationen als Ziel festschreiben,
                            # sondern das gerenderte 2:1-Raster ohne Leerflaechen.
                            _w12_bereich4_5_raster_pruefen(page)
                        page.close()
                    unterschiede = [(i, k, a[k], n[k]) for i, (a, n) in
                        enumerate(zip(snapshots[0], snapshots[1], strict=True))
                        for k in a if a[k] != n[k]]
                    # V7: neue 6/7- und 8/9-Stile haben eigene Scope-Tests;
                    # Lauf12 schuetzt auch gebaute 4/5 gegen 51c0fad89f.
                    assert not unterschiede, ('Ausserhalb Bereich 4..7: berechnete Stile veraendert', unterschiede)


def _w12_bereich4_5_raster_pruefen(page):
    # Zuschnitt Lauf 10: relative Geometrie, 2:1 mit +/-10 %, Luecke <5 %.
    # Keine Entwurfs-Pixelwerte: die aktuelle Rasterbreite ist der Massstab.
    for bereich, links, rechts in [(4, 'mo_matrix', 'mo_prog'),
                                    (4, 'mo_konto', 'mo_kz'),
                                    (5, 'gl_tab', 'gl_aus')]:
        masse = page.locator('#g' + str(bereich) + '>.grid').evaluate('''(grid, ids) => {
            const box = n => {const r=n.getBoundingClientRect();
                return {x:r.x, y:r.y, width:r.width, right:r.right};};
            const a=grid.querySelector('#p-'+ids[0]).closest('.ks-widget');
            const b=grid.querySelector('#p-'+ids[1]).closest('.ks-widget');
            return {grid:box(grid), a:box(a), b:box(b),
                gap:parseFloat(getComputedStyle(a.parentElement).columnGap)};
        }''', [links, rechts])
        a, b, grid = masse['a'], masse['b'], masse['grid']
        assert a['width'] > 0 and b['width'] > 0, (links, rechts, masse)
        # 1 CSS-Pixel fuer Subpixel-Rundung, kein Produkt-Limit.
        assert abs(a['y'] - b['y']) <= 1, (links, rechts, 'nicht nebeneinander', masse)
        assert a['right'] <= b['x'] + 1, (links, rechts, 'ueberlappen', masse)
        assert 2 * .9 <= a['width'] / b['width'] <= 2 * 1.1, (links, rechts, masse)
        assert abs(a['x'] - grid['x']) / grid['width'] < .05, masse
        assert abs(b['right'] - grid['right']) / grid['width'] < .05, masse
        assert abs(grid['width'] - a['width'] - b['width'] - masse['gap']) / grid['width'] < .05, masse
    # Auch alle uebrigen Reihen pruefen: ein einzelnes schmales Konto oder
    # eine verrutschte Kachel darf nicht neben sich eine halbe Reihe lassen.
    for bereich in (4, 5):
        reihen = page.locator('#g' + str(bereich) + '>.grid').evaluate('''grid => {
            const rect=n=>n.getBoundingClientRect();
            const g=rect(grid), rows=[];
            for(const n of grid.querySelectorAll('.ks-widget')) {
                const r=rect(n);
                let row=rows.find(row=>Math.abs(row.top-r.top)<=1);
                if(!row){row={top:r.top, widths:[], left:r.left, right:r.right};rows.push(row);}
                row.widths.push(r.width);row.left=Math.min(row.left,r.left);row.right=Math.max(row.right,r.right);
                row.gap=parseFloat(getComputedStyle(n.parentElement).columnGap);
            }
            return rows.map(row=>({...row, gridWidth:g.width, gridLeft:g.left, gridRight:g.right}));
        }''')
        assert reihen, bereich
        for row in reihen:
            belegt = sum(row['widths']) + (len(row['widths']) - 1) * row['gap']
            assert abs(belegt - row['gridWidth']) / row['gridWidth'] < .05, (bereich, row)
            assert abs(row['left'] - row['gridLeft']) / row['gridWidth'] < .05, (bereich, row)
            assert abs(row['right'] - row['gridRight']) / row['gridWidth'] < .05, (bereich, row)


def test_w12_bereich4_5_raster_ohne_leerflaechen_browser(w12_glance):
    """Faengt deaktivierte Paar-Unterraster und unvollstaendige Konto-Reihen.

    Naechster Bestand: test_w12_bereich4_5_bestand_und_css_scope_auf_fixture
    pruefte nur CSS-Spannen und konnte trotz Leerflaechen gruen bleiben.
    Faengt nicht: Lesbarkeit als Eindruck, Live-Daten oder andere Viewports.
    Rückverfolgung: tests/test_cockpit_seite.py::test_w12_bereich4_5_raster_ohne_leerflaechen_browser | Zuschnitt Lauf 10, Test | „die Paare stehen nebeneinander (gleiche Oberkante, Breitenverhältnis etwa 2:1, Toleranz ±10 %)“.
    """
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Lauf 10 verlangt den echten Browser, kein Ueberspringen'
    with sync_playwright() as pw:
        with pw.chromium.launch(executable_path=browser, headless=True) as br:
            # 1600 px: ausdrueckliche Lauf-10-Vorgabe; kein Produkt-Limit.
            page = br.new_page(viewport={'width': 1600, 'height': 1000})
            page.goto(w12_glance[0] + '/uebersicht', wait_until='networkidle', timeout=BUDGET * 1000)
            page.wait_for_selector('#g5', timeout=BUDGET * 1000)
            page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
            _w12_bereich4_5_raster_pruefen(page)


def test_w12_herz_fehlender_status_ohne_leeren_original_tooltip(w12_glance):
    """Lauf23(a): 'wenn ja, an der Seite beheben (kein leerer Tooltip)'.

    Nächster: test_w12_e4_herz_wort_original_und_drei_quellbloecke prüft
    benannte Statuswerte, nicht den alten Fixture-Stand ohne dauer.status.
    Fängt leeren Original:-Tooltip im echten Template; nicht Live-Daten.
    Verify RED auf 99245c7d7a: output hat title='Original: '.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    pfad = ziel / 'assets/daten/herzschlag.json'
    original = pfad.read_text(encoding='utf-8')
    huelle = json.loads(original)
    huelle['daten']['dauer'].pop('status', None)
    huelle['erzeugt_um'] = datetime.now(timezone.utc).isoformat()
    try:
        ce.json_schreiben(pfad, huelle)
        def ohne_status():
            dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
            p = dom.select_one('#p-ro_herz')
            return p if p and p.get('data-erzeugt') == huelle['erzeugt_um'] else None
        panel = warte_auf(ohne_status, 'Herz-Fixture ohne Status fehlt')
        output = panel.select_one('[data-herz-status]')
        assert output is not None
        assert not output.has_attr('title'), str(output)
        assert not output.get_text(strip=True), 'kein erfundener Status'
    finally:
        ce.atomar(pfad, original)


def w12_e19_referenz_css(css):
    """Lauf27/V7: historische Referenz auf den unveraenderten E19-Vertrag bringen.

    S16 in test_cockpit_modell_hinweise verlangt dieselben Balkenmasse wie
    te_ci; der W12-Zusatzrahmen verletzte das. Nur diese eine fehlerhafte
    Regel entfernen, keine Stil-Eigenschaft aus dem Vollvergleich nehmen.
    """
    regel = 'body :is(#g2,#g3,#g4,#g5,#g6,#g7,#g8,#g9,#g10,#g11,#g12,#dgrid) .mh-zeile{border-bottom:1px solid var(--zeile)}'
    assert css.count(regel) == 1, 'historische Referenzregel muss exakt belegt sein'
    return css.replace(regel, '')


def w14_e11_fenster_rueckprojektion(basis, neu):
    """E11/V7: gewollt neue Fenster erst vollständig prüfen, dann alte Form projizieren.

    Keine Kachel oder Stil-Eigenschaft ausnehmen. Der eigenständige E11-Feldvertrag
    sichert zusätzlich die neue Form; hier bleibt der historische Außenschutz exakt.
    """
    from bs4 import BeautifulSoup
    from test_cockpit_detail_w14 import _e11_verlust, _e11_rahmen_verlust, _e11_text
    referenz = {}
    for altes in basis.select('.mdl'):
        ident = altes['id']
        if ident.startswith(('m-h-', 'm-ke_', 'm-rk_')):
            continue
        neues = neu.find(id=ident)
        assert neues is not None, ident
        if ident.startswith('m-t'):
            assert not _e11_rahmen_verlust(ident, altes, neues)
            for text in altes.select('p.txt'):
                assert text.text in [p.text for p in neues.select('p.txt')], ident
            assert [(n['data-kid'], n['data-zeit']) for n in altes.select('li[data-kid]')] == [
                (n['data-kid'], n['data-zeit']) for n in neues.select('li[data-kid]')], ident
            for kommentar in altes.select('li[data-kid] .cd'):
                zeit, autor = kommentar.text.split(' · ', 1)
                assert autor in _e11_text(neues), ident
                assert zeit in _e11_text(neues) or neues.find(title='Original: ' + zeit), ident
        elif ident == 'm-lf0':
            # W13 E5c änderte bereits Quelle/Sätze; diese historische Referenz kennt sie nicht.
            # Wie im Bestandstest: aktuelle E5c-Quelldaten separat prüfen, Links weiter exakt.
            assert not _e11_rahmen_verlust(ident, altes, neues)
        else:
            assert not (verlust := _e11_verlust(ident, altes, neues)), verlust
        referenz[ident] = str(altes)
        neues.replace_with(BeautifulSoup(str(altes), 'html.parser').select_one('.mdl'))
    return referenz


def test_w12_bereich6_7_bestand_und_css_scope_auf_fixture(ke_browser, glance, tmp_path, monkeypatch):
    """Lauf23: Inhalte/Links 6/7 behalten, Referenz 99245c7d7a.

    V7: 99245c7d7a korrigiert Stand-Tooltips/Fakten-Reihenfolge (Lauf22),
    3f0930f881/fa103ac091 bauen Dashboard/E4. f60bece642 enthielt das noch
    nicht: sein Stil-Snapshot verglich in gl_zahlen am Index449 einen
    versteckten kopfsatz-SPAN mit dem nun vorgezogenen facts-DIV.
    Neuer Referenzstand, gleicher vollständiger Stil-/Link-/Inhaltsschutz;
    auch die jetzt bereits vorhandene Kopfzahl wird ausdrücklich geprüft.

    V7: 8/9 sind jetzt ein ausdruecklicher E3-Bau, keine Regression; der
    eigene neue Scope-Test schuetzt dafuer auch 6/7 vollstaendig.

    Naechster Bestand test_w12_bereich4_5_bestand_und_css_scope_auf_fixture
    nutzt eine aeltere Basis; dieser schuetzt auch gebaute Bereiche 2..5.
    Faengt nicht: Live-Daten, Leseeindruck oder E7-Gesamtabnahme.
    """
    from bs4 import BeautifulSoup
    page_neu, _ = ke_browser
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(VORLAGE, alt)
    for rel in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        cp = subprocess.run(['git', 'show', '99245c7d7a:tools/cockpit/' + rel],
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=BUDGET)
        referenz = cp.stdout.decode('utf-8')
        # V7 / #5536: ausschließlich die sechste Matrix-Rolle ausnehmen.
        referenz = wmw3_referenz_mit_sechster_rolle(rel, referenz)
        # V7 Lauf27: E19-Balkenvertrag auch fuer diese historische Referenz.
        if rel == 'assets/cockpit.css':
            referenz = w12_e19_referenz_css(referenz)
        ce.atomar(alt / rel, referenz)
    with monkeypatch.context() as m:
        m.setitem(glance_starten.__wrapped__.__globals__, 'VORLAGE', alt)
        with glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
            for quelle in (glance[1] / 'assets/daten').glob('*.json'):
                ce.atomar(alt_ziel / 'assets/daten' / quelle.name, quelle.read_text(encoding='utf-8'))
            quellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                       for p in (glance[1] / 'assets/daten').glob('*.json') if p.stem != 'index'}
            def gleicher_stand():
                content = http(alt_url + '/api/pages/uebersicht/content/')
                panels = Seite(content).teile
                return content if panels and all(p.get('data-erzeugt') == quellen[p['data-quelle']]
                    for p in panels if p['data-quelle']) else None
            # E13: historische Linkziele nachziehen, sonst unverändertes Voll-HTML.
            basis = BeautifulSoup(_e13_alte_linkziele(warte_auf(gleicher_stand, 'Lauf-11-Basis wartet auf Fixture')), 'html.parser')
            neu = BeautifulSoup(http(glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
            w12_e5_bestand_ohne_zusatzlinks(neu)
            # E11/V7: dieselben Felder/Links geprüft, nur Fenster für Alt-Stile rückprojizieren.
            fenster_referenz = w14_e11_fenster_rueckprojektion(basis, neu)
            assert basis.select('#p-te_quar .kopfzahl'), 'Referenz enthält E3-Kopfzahl'
            assert neu.select('#p-te_quar .kopfzahl')
            # W13 E5c: umgestellte Zahlen gegen ihre neue Quelle statt gegen
            # die historische Langfuse-Rechnung; uebrige Kacheln unveraendert.
            for ident in ('ke_woche', 'ke_modelle'):
                k = ke_browser[1]['daten']['kacheln'][ident]
                assert neu.select_one('#p-' + ident + ' .ks-lf-text').get_text() == k['text']
            for ident in IDS[5].split() + list(KE_IDS[2:]):
                a, n = basis.select_one('#p-' + ident), neu.select_one('#p-' + ident)
                # W13 E6: das Fenster der ke_*-Kachel ist eine Detailseite; dessen Inhalt
                # (Links samt Schliessen) pruefen die test_e6_* auf der Seite.
                if ident.startswith('ke_'):
                    for fenster in a.select('.mdl'):
                        fenster.decompose()
                alt_links = Counter(x['href'].replace('#m-' + ident, '/' + ident + '-detail')
                                    if ident.startswith('ke_') else x['href'] for x in a.select('a[href]'))
                assert alt_links == Counter(x['href'] for x in n.select('a[href]')), ident
                assert len(a.select('table')) == len(n.select('table')), ident
                if ident.startswith('ke_'):
                    def werte(p):
                        return [' '.join(x.get_text(' ', strip=True).replace(': ', ' ', 1).split())
                                for x in p.select('.ks-lf-werte>li')]
                    assert werte(a) == werte(n), ident
                else:
                    assert [x.get_text(' ', strip=True) for x in a.select('.top5')] == [
                        x.get_text(' ', strip=True) for x in n.select('.top5')], ident
                assert not (Counter(x['title'] for x in a.select('[title]')) -
                            Counter(x['title'] for x in n.select('[title]'))), ident
            # Die Fixture besitzt bereits den Sync-Playwright-Kontext.
            # Keinen zweiten Eventloop ineinander starten; eigenen Page-Griff
            # am vorhandenen Browser nutzen, nicht den Fixture-Browser schliessen.
            br = page_neu.context.browser
            snapshots = []
            for label, url in [('alt', alt_url), ('neu', glance[0])]:
                page = br.new_page(viewport={'width': 1600, 'height': 1000})
                try:
                    page.clock.set_fixed_time(datetime.fromisoformat(quellen['system']))
                    page.goto(url + '/uebersicht', wait_until='networkidle', timeout=BUDGET * 1000)
                    page.wait_for_selector('#g7', timeout=BUDGET * 1000)
                    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
                    w12_e5_browser_ohne_zusatzlinks(page)
                    if label == 'neu':
                        page.evaluate('ref => {for (const [id, html] of Object.entries(ref)) document.getElementById(id).outerHTML = html}', fenster_referenz)
                    # Lauf23: Referenz enthält E3/E4, daher kein historischer
                    # Ausschluss anderer Bereiche mehr nötig.
                    snapshots.append(page.locator('details.ber:not(#g6):not(#g7) .panel, details.ber:not(#g6):not(#g7) .panel *').evaluate_all(
                        'ns=>ns.map(n=>{const s=getComputedStyle(n);return Object.fromEntries([...s].map(k=>[k,s.getPropertyValue(k)]))})'))
                    for bereich in (6, 7):
                        page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_{label}.png'))
                finally:
                    page.close()
            unterschiede = [(i, k, a[k], n[k]) for i, (a, n) in
                enumerate(zip(snapshots[0], snapshots[1], strict=True))
                for k in a if a[k] != n[k]]
            assert not unterschiede, ('Ausserhalb 6..9 berechnete Stile veraendert', unterschiede)
            # Lauf12: eigener 8/9-Scope-Test schuetzt nun auch 6/7;
            # alle anderen bisherigen Inhaltszusicherungen bleiben bestehen.
            # Lauf13: 10/11 jetzt eigener f470e2bb26-Vergleich (8/9-Scope-Parameter).
            # V7 Lauf15: g12 wird nun gegen 4b1c43b1ed verglichen;
            # dessen neuer Scope-Parameter schuetzt alle Bereiche 1..11.
            # V7 E4: aktueller vollständiger Scope-Schutz gegen 3f0930f881
            # im parametrisierten Bestandstest; historische Bereiche2..4 geändert.
            for bereich in (1, 5):
                a = basis.select(f'.panel[data-area="{bereich}"]')
                n = neu.select(f'.panel[data-area="{bereich}"]')
                assert a and n, bereich
                assert list(map(str, a)) == list(map(str, n)), bereich
            assert page_neu.locator('#g7').count() == 1


def test_w12_bereich6_kopfzahlen_und_bestand(w12_glance):
    """Lauf 11: fehlende Gruppen-Kopfzahlen/Stand im Kopf der Test-Kacheln.

    Naechster Bestand: test_te_mut_gesund_zeigt_kopf_tabelle_je_ziel_text_fuer_text_und_ist_nicht_rot
    schuetzt Details, nicht die Quarantaene-Gruppen oder den Uebersichtskopf.
    Faengt nicht: Live-Daten oder Leseeindruck.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
    daten = json.loads((ziel / 'assets/daten/tests_quarantaene.json').read_text(encoding='utf-8'))['daten']
    for ident in IDS[5].split():
        panel = dom.select_one('#p-' + ident)
        assert panel.select_one('.ph .kopfstand'), ident + ': Stand fehlt im Kopf'
        assert panel.select_one('.ph .ks-alter')
    panel = dom.select_one('#p-te_quar')
    assert [int(n.text) for n in panel.select('.kopfzahl b')] == [
        len(daten['datei_zeilen']), len(daten['test_zeilen'])]
    # Der Entwurf hat hier Listen, keine zusaetzlich erfundenen Tabellen.
    assert not panel.select('table')
    assert not dom.select('#g1 .kopfzahl')


def test_w12_bereich7_label_wert_original_und_merge_zeile(ke_browser):
    """Lauf 11: Label/Wert getrennt; Je Lauf gerechnet bleibt voll erhalten.

    Naechster Bestand test_ke_hauptzahlen_kurz_und_nicht_doppelt schuetzt
    Zahlen, nicht Label-Spannen/Original-Tooltips. Nicht: Live/Lesbarkeit.
    """
    page, h = ke_browser
    for ident in KE_IDS:
        # W13 E5c: alte Urteils-/Merge-Kacheln bleiben auf Langfuse.
        k = (h if ident in ('ke_woche', 'ke_modelle') else h['langfuse'])['daten']['kacheln'][ident]
        panel = page.locator('#p-' + ident)
        assert panel.locator('.ks-lf-text').get_attribute('title') == k['text']
        rows = panel.locator('.ks-lf-werte>li')
        assert rows.count() == len(k['zeilen'])
        for row, quelle in zip(rows.all(), k['zeilen'], strict=True):
            assert row.locator('.lw-l').inner_text() == quelle['name']
            assert row.locator('b').inner_text() == str(quelle['wert'])
            assert row.get_attribute('title') == quelle['name'] + ': ' + str(quelle['wert'])
    assert 'Je Lauf gerechnet' in page.locator('#p-ke_merge .ks-lf-werte').inner_text()
    # Der angepasste Konsument muss echte DOM-Manipulationen weiter melden,
    # statt den Tooltip oder die Quelle selbst als Ist-Wert zu lesen.
    from tools.cockpit.pruefen_e15 import langfuse_zahlen_vergleich
    assert all(v['ok'] for v in langfuse_zahlen_vergleich(page, h['langfuse'], h).values())
    for selector in ('.lw-l', 'b'):
        zelle = page.locator('#p-ke_merge .ks-lf-werte>li').first.locator(selector)
        original = zelle.text_content()
        try:
            zelle.evaluate('(n)=>n.textContent="verfaelscht"')
            assert not langfuse_zahlen_vergleich(page, h['langfuse'], h)['ke_merge']['ok']
        finally:
            zelle.evaluate('(n,t)=>n.textContent=t', original)
    assert langfuse_zahlen_vergleich(page, h['langfuse'], h)['ke_merge']['ok']


@pytest.mark.parametrize('punkte', [
    [{'tag': '2026-12-10', 'wert': 2.5}, {'tag': '2026-12-11', 'wert': 3.0}, {'tag': '2026-12-13', 'wert': 7.25}],
    [{'tag': '2026-12-10', 'wert': 0.0}],
])
def test_w12_bereich7_verlauf_aus_fixture_ohne_nulltage(w12_glance, punkte):
    """Lauf 11: rohe Punkteliste statt Linie, erfundene Lueckentage/Nullen.

    Naechster Bestand test_w12_reihe_leer_kein_erfundener_nullwert prueft
    nur leere Reihen, nicht gezeichnete Originalpunkte oder Einpunkt/Null.
    Faengt nicht: echte Quellantworten oder optische Abnahme.
    """
    from bs4 import BeautifulSoup
    with w12_reihenstand(w12_glance, dict(fehler='', punkte=punkte)) as (content, _):
        dom = BeautifulSoup(content, 'html.parser')
        for ident in ('ke_woche', 'ke_merge'):
            verlauf = dom.select_one('#p-' + ident + ' .ks-verlauf.verlauf')
            assert verlauf, ident + ': gezeichneter Verlauf fehlt'
            svg = verlauf.select_one('svg')
            assert svg and svg.get('role') == 'img'
            circles = svg.select('circle[data-tag][data-wert]')
            assert [(n['data-tag'], float(n['data-wert'])) for n in circles] == [
                (p['tag'], p['wert']) for p in punkte]
            assert all(p['tag'] in n.select_one('title').text and
                       float(n.select_one('title').text.split(': ', 1)[1]) == p['wert']
                       for n, p in zip(circles, punkte, strict=True))
            coords = [tuple(map(float, s.split(','))) for s in svg.select_one('polyline')['points'].split()]
            assert len(coords) == len(punkte)
            assert all(0 <= x <= 300 and 0 <= y <= 56 for x, y in coords)
            if len(punkte) > 1:
                assert coords[0][0] < coords[-1][0]
                assert coords[0][1] > coords[-1][1]
                # Datumsabstaende, nicht gleiche Luecken zwischen Beobachtungen.
                tage = [datetime.fromisoformat(p['tag']) for p in punkte]
                spanne = (tage[-1] - tage[0]).days
                for (x, _), tag in zip(coords, tage, strict=True):
                    assert abs((x - coords[0][0]) / (coords[-1][0] - coords[0][0]) -
                               (tag - tage[0]).days / spanne) < .001  # SVG-Rundung auf 2 Dezimalstellen.
            assert 'nan' not in str(svg).lower() and 'inf' not in str(svg).lower()
            achse = verlauf.select_one('.achse').get_text(' ', strip=True)
            assert '14 Tage' in achse
            assert all(datetime.fromisoformat(p['tag']).strftime('%d.%m.') in achse
                       for p in (punkte[0], punkte[-1]))
            assert not verlauf.select('.ks-verlauf-punkte')


def test_w12_bereich6_7_raster_ohne_leerflaechen_browser(ke_browser, tmp_path):
    """Lauf 11: Tests 4+4+4, Kosten 4+4+4 / Merge+Runden 6+6.

    Naechster Bestand test_w12_bereich4_5_raster_ohne_leerflaechen_browser
    sieht keine Kachel in 6/7. Faengt nicht: Leseeindruck/andere Viewports.
    """
    page, _ = ke_browser
    page.set_viewport_size({'width': 1600, 'height': 1000})
    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
    for bereich, gruppen in [(6, [('te_quar', 'te_ci', 'te_mut')]),
                              (7, [('ke_woche', 'ke_modelle', 'ke_nein'), ('ke_merge', 'ke_runden')])]:
        for ids in gruppen:
            masse = page.locator('#g' + str(bereich) + '>.grid').evaluate('''(grid, ids)=>{
                const box=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,width:r.width};};
                return {grid:box(grid),gap:parseFloat(getComputedStyle(grid).columnGap),
                    cards:ids.map(id=>box(grid.querySelector('#p-'+id).closest('.ks-widget')))};
            }''', list(ids))
            cards, grid = masse['cards'], masse['grid']
            # Lauf-10-Geometrievertrag: 1px Rundung, relative Luecke <5%,
            # gleich breite Spannen +/-10%; keine Entwurfs-Pixelwerte.
            assert max(c['y'] for c in cards) - min(c['y'] for c in cards) <= 1, (ids, masse)
            assert max(c['width'] for c in cards) / min(c['width'] for c in cards) <= 1.1, masse
            assert all(a['right'] <= b['x'] + 1 for a, b in zip(cards, cards[1:])), masse
            belegt = sum(c['width'] for c in cards) + (len(cards) - 1) * masse['gap']
            assert abs(belegt - grid['width']) / grid['width'] < .05, masse
            assert abs(cards[0]['x'] - grid['x']) / grid['width'] < .05, masse
            assert abs(cards[-1]['right'] - grid['right']) / grid['width'] < .05, masse
        page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_neu.png'))
    # Volltexte trotz einzeiliger Gestaltung: jede gekuerzte Textzelle hat
    # ihren Originalwert; keine sichtbare Ellipse ohne Zugriff auf Volltext.
    assert page.locator('#g6 .karte-text, #g6 .karte-meta, #g7 .ks-lf-werte>li').evaluate_all(
        'ns=>ns.every(n=>n.title || n.querySelector("[title]"))')


@pytest.fixture
def w12_system_dienste(ke_browser, glance):
    """Eingefrorene up/down-Jobs: echte Template- und Pruefer-Konsumenten."""
    page, _ = ke_browser
    pfad = glance[1] / 'assets/daten/system.json'
    original = pfad.read_text(encoding='utf-8')
    huelle = json.loads(original)
    zeit = datetime.now(timezone.utc).isoformat()
    huelle['erzeugt_um'] = zeit
    huelle['daten']['prometheus_jobs'] = [
        dict(job='Fixture-' + lage, lage=lage, intervall='15s', scrape_s=.125, info='Fixture')
        for lage in ('up', 'down')]
    from bs4 import BeautifulSoup
    def stand():
        dom = BeautifulSoup(http(glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
        return dom.select_one('#p-sy_dienste').get('data-erzeugt')
    try:
        ce.json_schreiben(pfad, huelle)
        warte_auf(lambda: stand() == zeit, 'System-Fixture fehlt')
        page.reload(wait_until='networkidle')
        page.wait_for_selector('#p-sy_dienste[data-erzeugt="' + zeit + '"]', state='attached')
        yield huelle
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: stand() != zeit, 'System-Fixture nicht zurueckgebaut')


def test_w12_bereich8_tabellen_kopfzahlen_spalten_und_pillen(ke_browser, glance, w12_system_dienste):
    """Lauf 12: fehlende Kopfzahlen/Fixspalten und Lage ohne Farbpunkt.

    Naechster Bestand test_w12_bereich7_label_wert_original_und_merge_zeile
    sieht keine Systemtabelle. Faengt Fixture-Struktur, nicht Live/Lesbarkeit.
    Rueckverfolgung: Plan E3 | „Kopfzahl „zeilen gesamt N“ über jeder Tabelle der Bereiche 2 bis 12“.
    """
    page, _ = ke_browser
    page.locator('#g8').evaluate('n=>n.open=true')
    daten = json.loads((glance[1] / 'assets/daten/system.json').read_text(encoding='utf-8'))['daten']
    table = page.locator('#p-sy_dienste table').first
    assert table.locator('thead th').all_text_contents() == ['Dienst', 'Lage', 'Info']
    assert page.locator('#p-sy_dienste .kopfzahl b').first.inner_text() == str(len(daten['dienste']))
    for ident in IDS[7].split():
        for table in page.locator('#p-' + ident + ' table').all():
            assert 'fest' in table.get_attribute('class')
            assert table.evaluate('n=>n.previousElementSibling.classList.contains("kopfzahl")')
            assert table.locator('col').count() == table.locator('th').count()
            assert table.locator('th,td').evaluate_all('ns=>ns.every(n=>n.matches(".kurz,.lang,.leer"))')
    # Die alten Header-Tooltips sind Teil von A3, nicht durch lesbare
    # Beschriftungen ersetzen; CPU-Tabellen hatten bereits Gruppe/Wert.
    assert page.locator('#p-sy_kenn table th').all_text_contents() == ['Laufwerk', 'Frei in GB']
    assert page.locator('#p-sy_kenn table th').evaluate_all('ns=>ns.map(n=>n.title)') == ['laufwerk', 'frei_gb']
    assert page.locator('#p-sy_dienste table').nth(1).locator('th').evaluate_all('ns=>ns.map(n=>n.title)') == list(w12_system_dienste['daten']['prometheus_jobs'][0])
    assert page.locator('#p-sy_top5 table th').evaluate_all('ns=>ns.map(n=>n.title)') == ['Gruppe', 'Wert']
    # Keine schein-gruene leere Pillen-Schleife: jede Dienst-Zeile hat Lage.
    assert page.locator('#p-sy_dienste table').first.locator('tbody .pill[data-z]').count() == len(daten['dienste'])
    for pill in page.locator('#p-sy_dienste tbody .pill').all():
        assert pill.get_attribute('data-z') in ('ok', 'bad')
        assert pill.get_attribute('title').startswith('Original: ')
        assert pill.inner_text() in ('oben', 'unten')
    # E2 betrifft nun auch die als Template-Tabelle gebauten Prometheus-Jobs.
    # Der unabhaengige bestehende Seiten-Pruefer muss denselben DOM-Vertrag
    # lesen; nicht seine alte Rohwert-Erwartung stillschweigend stehenlassen.
    from tools.cockpit.pruefen_e15 import w8_g1_zeilen_soll
    widget = next(w for w in teile(config_lesen()) if w['options']['teil'] == 'sy_dienste')
    soll, _ = w8_g1_zeilen_soll(widget, {'system': w12_system_dienste})
    ist = [[' '.join(c.inner_text().split()) for c in r.locator('td').all()]
           for r in page.locator('#p-sy_dienste tbody tr').all()]
    assert ist == soll
    assert not page.locator('#g1 .kopfzahl').count()


def test_w12_bereich9_kopfzahlen_spaltenfolge_und_breiten(ke_browser, glance):
    """Lauf 12: Details muss vor Ausloeser/Huelle/Zweck, keine freie Tabelle.

    Naechster Bestand test_w12_bereich5_kopfzahlen_spalten_und_status
    schuetzt nur Graph. Faengt nicht Live-Daten oder E4 duenne Kennzahlen.
    Rueckverfolgung: Plan E3 | „Spaltenreihenfolge, feste Spalten (Breite aus Inhalt, `breite()` in `umbau3.py`: min 70, max 230 px)“.
    """
    page, _ = ke_browser
    page.locator('#g9').evaluate('n=>n.open=true')
    daten = json.loads((glance[1] / 'assets/daten/hooks_skripte.json').read_text(encoding='utf-8'))['daten']
    assert page.locator('#p-ho_tab th').all_text_contents() == ['Ereignis', 'Details', 'Auslöser', 'Hülle', 'Zweck']
    for ident, gesamt in [('ho_tab', len(daten['hooks'])), ('sk_tab', len(daten['skripte'])),
                           ('ho_ev', len({r['ereignis'] for r in daten['hooks']}))]:
        assert page.locator('#p-' + ident + ' .kopfzahl b').inner_text() == str(gesamt)
    for ident in ('ho_tab', 'sk_tab'):
        table = page.locator('#p-' + ident + ' table')
        assert table.evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
        assert table.locator('col').count() == table.locator('th').count()
        assert table.locator('th,td').evaluate_all('ns=>ns.every(n=>n.matches(".kurz,.lang,.leer"))')
        for col in table.locator('col[style]').all():
            assert 70 <= col.evaluate('n=>parseFloat(n.style.width)') <= 230


@pytest.mark.parametrize('punkte', [
    [{'tag': '2026-12-10', 'wert': 12.5}, {'tag': '2026-12-13', 'wert': 37.25}],
    [{'tag': '2026-12-10', 'wert': 0.0}],
])
def test_w12_bereich8_cpu_verlauf_aus_fixture(w12_glance, punkte):
    """CPU bleibt sonst eine rohe Liste statt des E1-Verlaufs.

    Naechster Bestand test_w12_reihe_leer_kein_erfundener_nullwert deckt
    nur Leerstand ab; nicht gezeichnete CPU-Originalpunkte. Nicht: Live-API.
    Rueckverfolgung: Zuschnitt Lauf12(b) | „CPU-Verlauf aus der in E1 gebauten Reihe“.
    """
    from bs4 import BeautifulSoup
    with w12_reihenstand(w12_glance, dict(fehler='', punkte=punkte)) as (content, _):
        panel = BeautifulSoup(content, 'html.parser').select_one('#p-sy_tacho')
        reihe = panel.select_one('.ks-verlauf.verlauf')
        assert reihe, 'CPU: gezeichneter Verlauf fehlt'
        assert [(n['data-tag'], float(n['data-wert'])) for n in reihe.select('circle[data-tag]')] == [
            (p['tag'], p['wert']) for p in punkte]
        assert not reihe.select('.ks-verlauf-punkte')
        assert '14 Tage' in reihe.select_one('.achse').text
        assert 'nan' not in str(reihe).lower() and 'inf' not in str(reihe).lower()


def test_w12_bereich8_9_raster_und_einzeilige_zellen_browser(ke_browser, tmp_path):
    """Lauf12: System 5+7, Hooks-Paar 2:1 wie neu3.html.

    Die halbe Kennzahlen-Kachel in g9 ist im Zielentwurf selbst duenn;
    E4 ist explizit ausgeschlossen. Kein falsches 6+6-Ziel fuer ho_ev
    festschreiben (das ist ein Paar-Kind, wie der Lauf10-Fix klarstellt).

    Naechster Bestand Bereich6_7_raster misst andere Raster. Faengt nicht
    Leseeindruck/andere Viewports. Toleranzen wie Lauf10, keine Ziel-Pixel.
    Rueckverfolgung: Plan E3 | „Raster ohne Leerflächen“; Zuschnitt Lauf12(b) | „Alle Zellen einzeilig, kein sichtbares Abschneiden ohne Tooltip.“
    """
    page, _ = ke_browser
    page.set_viewport_size({'width': 1600, 'height': 1000})
    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
    for bereich, gruppen in [(8, [('sy_tacho', 'sy_top5'), ('sy_kenn',), ('sy_dienste',)]),
                              (9, [('ho_tab', 'ho_ev'), ('sk_tab',)])]:
        for ids in gruppen:
            masse = page.locator('#g' + str(bereich) + '>.grid').evaluate('''(grid,ids)=>{
                const box=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,width:r.width};};
                return {grid:box(grid),gap:parseFloat(getComputedStyle(grid).columnGap),
                    cards:ids.map(id=>box(grid.querySelector('#p-'+id).closest('.ks-widget')))};
            }''', list(ids))
            cards, grid = masse['cards'], masse['grid']
            assert max(c['y'] for c in cards) - min(c['y'] for c in cards) <= 1, (ids, masse)
            assert all(a['right'] <= b['x'] + 1 for a, b in zip(cards, cards[1:])), masse
            assert abs(sum(c['width'] for c in cards) + (len(cards)-1)*masse['gap'] - grid['width']) / grid['width'] < .05, masse
            assert abs(cards[0]['x'] - grid['x']) / grid['width'] < .05, masse
            assert abs(cards[-1]['right'] - grid['right']) / grid['width'] < .05, masse
            if len(cards) == 2:
                soll = 5/7 if bereich == 8 else 2  # lesbar3.css:127-128,192-194.
                assert soll*.9 <= cards[0]['width']/cards[1]['width'] <= soll*1.1, masse
        schlecht = page.locator('#g' + str(bereich) + ' td').evaluate_all('''ns=>ns.filter(n=>{
            const s=getComputedStyle(n); return s.whiteSpace!=="nowrap" ||
                (n.scrollWidth>n.clientWidth && !(n.title || n.querySelector('[title]')));
        }).map(n=>n.outerHTML)''')
        assert not schlecht, schlecht
        page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_neu.png'))


@pytest.mark.parametrize('bereiche,basis_commit', [((8, 9), '51c0fad89f'), ((10, 11), 'f470e2bb26'), ((12,), '4b1c43b1ed'), ((2, 3, 4, 9, 11), '3f0930f881')])
def test_w12_bereich8_9_bestand_und_css_scope_auf_fixture(ke_browser, glance, tmp_path, monkeypatch, bereiche, basis_commit):
    """Lauf23: Strukturvergleich derselben JSONs gegen 99245c7d7a.

    V7: historische Parameter benennen die ursprünglichen Bau-Etappen.
    Ihre Referenz ist jetzt 99245c7d7a, weil dessen geprüfte Stand-Tooltip-
    Korrektur (Lauf22) die volle HTML-Gleichheit in g5 bewusst ändert;
    E4/Dashboard (fa103ac091/3f0930f881) sind ebenfalls gebaut. Kein
    Normalisieren/Weglassen: ganze unveränderte Panels und ALLE Stile
    außerhalb des jeweiligen Bereichs werden weiter exakt verglichen.

    Lauf13 parametrisierte den vorhandenen Ablauf statt ihn zu kopieren:
    10/11 damals gegen f470e2bb26; Scope-Farbmutation in g1 muss rot werden.
    Rueckverfolgung Lauf13: Plan E3 | „Gleichheit der Elemente je Bereich (Kacheln, Tabellen, Links) **alt gegen neu auf Fixture-Daten (eingefrorener Stand)**“.

    Naechster Bestand Bereich6_7_bestand hat eine aeltere Basis und schuetzt
    6/7 nicht. Faengt nicht Live/A3-Gesamtvergleich/Sichtbarkeit nach E7.
    Verify RED: Probe-Stoerung an Bereich1-Text oder -Farbe muss scheitern.
    Rueckverfolgung: Plan E3 | „Gleichheit der Elemente je Bereich (Kacheln, Tabellen, Links) **alt gegen neu auf Fixture-Daten (eingefrorener Stand)**“.
    """
    from bs4 import BeautifulSoup
    page_neu, _ = ke_browser
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(VORLAGE, alt)
    for rel in ('glance.yml', 'assets/cockpit.css'):
        cp = subprocess.run(['git', 'show', '99245c7d7a:tools/cockpit/' + rel],
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=BUDGET)
        referenz = cp.stdout.decode('utf-8')
        # V7 / #5536: ausschließlich die sechste Matrix-Rolle ausnehmen.
        referenz = wmw3_referenz_mit_sechster_rolle(rel, referenz)
        # V7 Lauf27: exakte Referenzkorrektur, weiterhin ALLE Stile vergleichen.
        if rel == 'assets/cockpit.css':
            referenz = w12_e19_referenz_css(referenz)
        ce.atomar(alt / rel, referenz)
    with monkeypatch.context() as m:
        m.setitem(glance_starten.__wrapped__.__globals__, 'VORLAGE', alt)
        with glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
            for quelle in (glance[1] / 'assets/daten').glob('*.json'):
                ce.atomar(alt_ziel / 'assets/daten' / quelle.name, quelle.read_text(encoding='utf-8'))
            zeiten = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                      for p in (glance[1] / 'assets/daten').glob('*.json') if p.stem != 'index'}
            def gleicher_stand():
                content = http(alt_url + '/api/pages/uebersicht/content/')
                return content if all(p.get('data-erzeugt') == zeiten[p['data-quelle']]
                    for p in Seite(content).teile if p['data-quelle']) else None
            # E13: historische Linkziele nachziehen, sonst unverändertes Voll-HTML.
            basis = BeautifulSoup(_e13_alte_linkziele(warte_auf(gleicher_stand, 'Lauf12: Fixture fehlt')), 'html.parser')
            neu = BeautifulSoup(http(glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
            w12_e5_bestand_ohne_zusatzlinks(neu)
            # W13 E6b: nur den geprueften Seiten-Link und das ersetzte Fenster
            # herausnehmen; restliche Kachel und ALLE uebrigen Stile exakt lassen.
            for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
                for dom, ziel in ((basis, '#m-' + ident), (neu, '/' + ident + '-detail')):
                    panel = dom.select_one('#p-' + ident)
                    links = panel.select('a.mo')
                    assert len(links) == 1 and links[0]['href'] == ziel
                    links[0].decompose()
                    fenster = panel.select('#m-' + ident)
                    assert len(fenster) == (1 if dom is basis else 0)
                    for f in fenster:
                        # W13 E6b: die zum entfallenen Fenster gehoerende Leerzeile
                        # mit entfernen; sonst bleibt allein dieser Huelle-Whitespace.
                        nachlauf = f.next_sibling
                        assert nachlauf is not None and not str(nachlauf).strip()
                        nachlauf.extract()
                        f.decompose()
            # W14 E7 / Beispiel 11: ausschließlich Original-Präfix an Meldungszellen erlaubt;
            # jede Zelle exakt prüfen, dann nur dieses Attribut der Referenz nachziehen.
            alte_zellen = basis.select('[data-w12-meldungen] td')
            neue_zellen = neu.select('[data-w12-meldungen] td')
            assert len(alte_zellen) == len(neue_zellen)
            for altes, neues in zip(alte_zellen, neue_zellen, strict=True):
                original = 'Original: ' + altes['title'].removeprefix('Original: ')
                assert neues['title'] == original
                altes['title'] = original
            # E11/V7: erst alle alten Felder/Links sichern, dann Fenster für den alten Scope rückprojizieren.
            fenster_referenz = w14_e11_fenster_rueckprojektion(basis, neu)
            # W14 E1: nur Hook-Fenster ändern gewollt Kopf/Kernzeile/Zweck.
            # Erst den exakten neuen Feldvertrag prüfen, dann für den alten
            # Panel-/Stilvergleich ausschließlich diese Hüllen zurückprojizieren.
            # Bereich 9 selbst und alle anderen Fenster bleiben im Vergleich.
            hook_referenz = {}
            alte_hooks = basis.select('#p-ho_tab .mdl')
            neue_hooks = neu.select('#p-ho_tab .mdl')
            assert [n['id'] for n in alte_hooks] == [n['id'] for n in neue_hooks]
            for altes, neues in zip(alte_hooks, neue_hooks, strict=True):
                assert altes.attrs == neues.attrs
                felder = {dt.text: dt.find_next_sibling('dd').text
                          for dt in altes.select('dl.kv > dt')}
                assert neues.select_one('.mdl-kind').text == 'Hook'
                name = re.search(r'scripts/hooks/([\w.-]+)', felder['Hülle'])
                assert neues.select_one('h3').text == (name[1] if name else felder['Hülle'])
                assert neues.select_one('.mdl-kernzeile').text == (
                    f'Ereignis: {felder["Ereignis"]} · Auslöser: {felder["Auslöser"]}')
                langtext = neues.select_one('details.mdl-langtext')
                assert langtext is not None and not langtext.has_attr('open')
                assert langtext.select_one('summary').text == 'Zweck'
                assert langtext.select_one('.txt').text == felder['Zweck']
                assert [n.text for n in neues.select('dl.kv > dt, dl.kv > dd')] == ['Hülle', felder['Hülle']]
                assert Counter(a.get('href') for a in altes.select('a')) == Counter(a.get('href') for a in neues.select('a'))
                hook_referenz[altes['id']] = str(altes)
                neues.replace_with(BeautifulSoup(str(altes), 'html.parser').select_one('.mdl'))
            # Lauf23: neue Referenz enthält auch Stand-Tooltip-Korrektur/E4.
            # Die alten Parameter-IDs bleiben als Zuordnung zu den Etappen.
            ausnahmen = bereiche  # Lauf23: auch alle später gebauten Bereiche schützen.
            for bereich in (b for b in range(1, 13) if b not in ausnahmen):
                # W13 E5c: diese drei Rechnungen haben einen neuen Quellvertrag;
                # E5c-Tests pruefen sie, alle anderen Kacheln bleiben bytegleich.
                auswahl = f'.panel[data-area="{bereich}"]:not(#p-ke_woche):not(#p-ke_modelle):not(#p-lf0)'
                # W13 E6b: exakter Vergleich bleibt; bei Rot den echten Rest-Diff nennen.
                import difflib
                a, n = list(map(str, basis.select(auswahl))), list(map(str, neu.select(auswahl)))
                assert a == n, '\n'.join(difflib.unified_diff(
                    '\n'.join(a).splitlines(), '\n'.join(n).splitlines(), fromfile='alt', tofile='neu'))
            br = page_neu.context.browser
            pages = [br.new_page(viewport={'width': 1600, 'height': 1000}) for _ in range(2)]
            try:
                for page, url in zip(pages, (alt_url, glance[0]), strict=True):
                    page.clock.set_fixed_time(datetime.fromisoformat(zeiten['system']))
                    page.goto(url + '/uebersicht', wait_until='networkidle', timeout=BUDGET*1000)
                    page.wait_for_selector('#g9', timeout=BUDGET*1000)
                    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
                    w12_e5_browser_ohne_zusatzlinks(page)
                # E1-Hook-Feldvertrag oben geprüft; alte Stile nur außerhalb
                # dieser gewollten Umgestaltung, ohne Bereich 9 auszunehmen.
                pages[1].evaluate('referenz => {for (const [id, html] of Object.entries(referenz)) document.getElementById(id).outerHTML = html}', {**fenster_referenz, **hook_referenz})
                # W13 E6b: dieselben zwei Teile auch aus dem Stil-Abgleich entfernen.
                for page, altstand in zip(pages, (True, False), strict=True):
                    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
                        link = page.locator('#p-' + ident + ' a.mo')
                        assert link.count() == 1
                        assert link.get_attribute('href') == (
                            '#m-' + ident if altstand else '/' + ident + '-detail')
                        link.evaluate('n=>n.remove()')
                        fenster = page.locator('#m-' + ident)
                        assert fenster.count() == int(altstand)
                        fenster.evaluate_all('ns=>ns.forEach(n=>n.remove())')
                for bereich in bereiche:
                    for ident in IDS[bereich-1].split():
                        a, n = [p.locator('#p-'+ident) for p in pages]
                        assert Counter(a.locator('a[href]').evaluate_all('ns=>ns.map(n=>n.getAttribute("href"))')) == Counter(n.locator('a[href]').evaluate_all('ns=>ns.map(n=>n.getAttribute("href"))')), ident
                        at, nt = a.locator('table').all(), n.locator('table').all()
                        assert len(at) == len(nt), ident
                        for ta, tn in zip(at, nt, strict=True):
                            def zeilen(t):
                                kopf = t.locator('th').all_text_contents()
                                # A3 vergleicht sichtbare Texte, nicht Template-Einrueckung.
                                return [dict(zip(kopf, [' '.join(c.inner_text().split()) for c in r.locator('td').all()], strict=True)) for r in t.locator('tbody tr').all()]
                            assert zeilen(ta) == zeilen(tn), ident
                    for label, page in zip(('alt', 'neu'), pages, strict=True):
                        page.locator('#g'+str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_{label}.png'))
                # V7 Lauf15: g12 hat einen eigenen Vergleich gegen 4b1c43b1ed;
                # 1..11 bleiben darin unveraendert. Alte Basen bleiben.
                selector = 'details.ber' + ''.join(f':not(#g{b})' for b in ausnahmen) + ' .panel'
                styles = [p.locator(selector + ', ' + selector + ' *').evaluate_all(
                    'ns=>ns.map(n=>{const s=getComputedStyle(n);return Object.fromEntries([...s].map(k=>[k,s.getPropertyValue(k)]))})') for p in pages]
                assert styles[0] == styles[1], 'Ausserhalb 8/9 berechnete Stile veraendert'
            finally:
                for page in pages:
                    page.close()


@pytest.fixture
def w12_ticket_marken(ke_browser, glance):
    """Nicht-vakuose E2-Probe in Tickets, rueckgebaut am Quellenrand."""
    page, _ = ke_browser
    pfad = glance[1] / 'assets/daten/tickets.json'
    original = pfad.read_text(encoding='utf-8')
    huelle = json.loads(original)
    zeit = datetime.now(timezone.utc).isoformat()
    huelle['erzeugt_um'] = zeit
    huelle['daten']['zuletzt'][0]['marken'] = ['laeuft', 'notwendigkeit:muss']
    def stand():
        from bs4 import BeautifulSoup
        dom = BeautifulSoup(http(glance[0] + '/api/pages/uebersicht/content/'), 'html.parser')
        return dom.select_one('#p-ti_zuletzt').get('data-erzeugt')
    try:
        ce.json_schreiben(pfad, huelle)
        warte_auf(lambda: stand() == zeit, 'Ticket-Fixture fehlt')
        page.reload(wait_until='networkidle')
        page.wait_for_selector('#p-ti_zuletzt[data-erzeugt="' + zeit + '"]', state='attached')
        yield huelle
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: stand() != zeit, 'Ticket-Fixture nicht zurueckgebaut')


def test_w12_bereich10_kopfzahl_spalten_pillen(ke_browser, glance, w12_ticket_marken):
    """E3: Tickets brauchen Kopfzahl, Rangfolge und feste Inhaltsbreiten.

    Naechster Test Bereich9_kopfzahlen prueft keine Tickets/Marken.
    Faengt Fixture-DOM, nicht Live-Daten oder Leseeindruck.
    Rueckverfolgung: Zuschnitt Lauf13(b) | „Kopfzahl „zeilen gesamt N“, feste Spalten“.
    """
    page, _ = ke_browser
    page.locator('#g10').evaluate('n=>n.open=true')
    daten = json.loads((glance[1] / 'assets/daten/tickets.json').read_text(encoding='utf-8'))['daten']
    panel = page.locator('#p-ti_zuletzt')
    assert panel.locator('.kopfzahl b').inner_text() == str(len(daten['zuletzt']))
    table = panel.locator('table').first
    assert table.locator('th').all_text_contents() == ['Ticket', 'Zuletzt aktiv', 'Titel', 'Marken']
    assert table.evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
    assert table.locator('col').count() == table.locator('th').count()
    assert table.locator('th,td').evaluate_all('ns=>ns.every(n=>n.matches(".kurz,.lang,.leer"))')
    for col in table.locator('col[style]').all():
        assert 70 <= col.evaluate('n=>parseFloat(n.style.width)') <= 230
    rows = sorted(daten['zuletzt'], key=lambda r: r['zuletzt_aktiv'], reverse=True)[:5]
    assert table.locator('tbody tr').count() == len(rows)
    for row, tr in zip(rows, table.locator('tbody tr').all(), strict=True):
        assert tr.locator('td').first.get_attribute('title') == f"#{row['nr']} GitHub ↗"
        assert tr.locator('a.gh').get_attribute('href') == row['url']
        for raw, pill in zip(row['marken'], tr.locator('td').nth(3).locator('.pill').all(), strict=True):
            if raw == 'laeuft':
                assert pill.inner_text() == 'läuft'
                assert pill.get_attribute('data-z') == 'info'
                assert pill.get_attribute('title') == 'Original: laeuft'
            else:
                assert pill.inner_text() == raw  # Marken-Kennungen nicht uebersetzen.


def test_w12_bereich11_kopfzahl_spalten_und_fundpillen(ke_browser, glance):
    """E3: Ideen Rang Nr/Alter/Titel, Original-Links und Symbolpillen.

    Naechster Test Bereich10 prueft keine Ideen/Fundsymbole.
    Faengt nicht E4-Maengel, Live-Quellen oder Hans' Lesbarkeitsurteil.
    Rueckverfolgung: Zuschnitt Lauf13(b) | „Pillen mit `data-z`“.
    """
    page, _ = ke_browser
    page.locator('#g11').evaluate('n=>n.open=true')
    daten = json.loads((glance[1] / 'assets/daten/vergessen.json').read_text(encoding='utf-8'))['daten']
    panel = page.locator('#p-vg_ideen')
    assert panel.locator('.kopfzahl b').inner_text() == str(len(daten['ideen']))
    table = panel.locator('table').first
    assert table.locator('th').all_text_contents() == ['Nr', 'Alter', 'Titel']
    assert table.evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
    assert table.locator('col').count() == table.locator('th').count()
    assert table.locator('th,td').evaluate_all('ns=>ns.every(n=>n.matches(".kurz,.lang,.leer"))')
    for col in table.locator('col[style]').all():
        assert 70 <= col.evaluate('n=>parseFloat(n.style.width)') <= 230
    # W8-Budget zaehlt nur Listenzeilen, nicht Kennzahlen.
    rows = daten['ideen'][:5]
    assert table.locator('tbody tr').count() == len(rows)
    for row, tr in zip(rows, table.locator('tbody tr').all(), strict=True):
        assert tr.locator('a').get_attribute('href') == row['url']
        assert tr.locator('td').nth(1).get_attribute('title') == str(row['alter_tage'])
        assert tr.locator('td').nth(2).get_attribute('title') == row['titel']
    pills = page.locator('#p-vg_liste .vergessen .pill')
    assert pills.count() > 0
    assert pills.evaluate_all('ns=>ns.every(n=>n.dataset.z && n.title && n.classList.contains("sym"))')


def test_w12_bereich10_11_raster_einzeilig_browser(ke_browser, tmp_path):
    """E3 Raster aus lesbar3.css: Tickets 8/4 im Paar, Notw 8/Zahlen 4.

    Naechster Test Bereich8_9_raster prueft andere Raster.
    Faengt relative Geometrie/Tooltips, nicht andere Viewports/Leseeindruck.
    Rueckverfolgung: Plan E3 | „Raster ohne Leerflächen“.
    """
    page, _ = ke_browser
    page.set_viewport_size({'width': 1600, 'height': 1000})
    page.eval_on_selector_all('details.ber', 'ns=>ns.forEach(n=>n.open=true)')
    for bereich, gruppen in [(10, [('ti_zahlen', 'ti_notw'), ('ti_zuletzt', 'ti_marken')]),
                              (11, [('vg_liste', 'vg_ideen')])]:
        for ids in gruppen:
            masse = page.locator('#g' + str(bereich) + '>.grid').evaluate('''(grid,ids)=>{
                const box=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,width:r.width};};
                return {grid:box(grid),gap:parseFloat(getComputedStyle(grid).columnGap),
                    cards:ids.map(id=>box(grid.querySelector('#p-'+id).closest('.ks-widget')))};
            }''', list(ids))
            cards, grid = masse['cards'], masse['grid']
            assert max(c['y'] for c in cards) - min(c['y'] for c in cards) <= 1, (ids, masse)
            assert all(a['right'] <= b['x'] + 1 for a, b in zip(cards, cards[1:])), masse
            assert abs(sum(c['width'] for c in cards) + masse['gap'] - grid['width']) / grid['width'] < .05, masse
            soll = .5 if ids[0] == 'ti_zahlen' else 2 if bereich == 10 else 1
            assert soll*.9 <= cards[0]['width']/cards[1]['width'] <= soll*1.1, masse
        schlecht = page.locator('#g' + str(bereich) + ' td').evaluate_all('''ns=>ns.filter(n=>{
            const s=getComputedStyle(n); return s.whiteSpace!=="nowrap" ||
                (n.scrollWidth>n.clientWidth && !(n.title || n.querySelector('[title]')));
        }).map(n=>n.outerHTML)''')
        assert not schlecht, schlecht
        page.locator('#g' + str(bereich)).screenshot(path=str(tmp_path / f'bereich_{bereich:02d}_neu.png'))


def test_w12_bereich12_kopfzahl_spalten_original_und_datenstand(ke_browser, glance):
    """Plan E3: „Originalwert im Tooltip, Datenstand“ (Bereich 12).

    Naechster Test Bereich10_kopfzahl prueft keine Leistungswerte/Dienste.
    Faengt fehlende Kopfzahl, feste Spalten, Original und Farbpunkt auf Fixture;
    faengt nicht Live-Daten oder Lesbarkeit durch Hans.
    """
    page, _ = ke_browser
    page.locator('#g12').evaluate('n=>n.open=true')
    daten = json.loads((glance[1] / 'assets/daten/leistung.json').read_text(encoding='utf-8'))
    panel = page.locator('#p-le_dienste')
    assert panel.locator('.kopfzahl b').inner_text() == str(len(daten['daten']['ziele']))
    table = panel.locator('table').first
    assert table.locator('th').all_text_contents() == ['Dienst', 'Oben']
    assert table.evaluate('n=>getComputedStyle(n).tableLayout') == 'fixed'
    assert table.locator('col').count() == table.locator('th').count()
    for col in table.locator('col[style]').all():
        assert 70 <= col.evaluate('n=>parseFloat(n.style.width)') <= 230
    for row, tr in zip(daten['daten']['ziele'][:5], table.locator('tbody tr').all(), strict=True):
        assert tr.locator('td').first.get_attribute('title') == row['dienst']
        pill = tr.locator('.pill')
        assert pill.inner_text() == ('ja' if row['oben'] else 'nein')
        assert pill.get_attribute('title') == 'Original: ' + str(row['oben']).lower()
        assert pill.get_attribute('data-z') == ('ok' if row['oben'] else 'mute')
    for ident in ('le_tacho', 'le_kenn', 'le_dienste'):
        assert page.locator('#p-' + ident + ' .kopfstand').get_attribute('title')
    kenn = page.locator('#p-le_kenn .facts b.num')
    assert kenn.count() == len(daten['daten'].keys() & {'freier_ram_gb', 'wartende_starts', 'aeltester_wartender_s', 'stelle', 'testlaeufe_aktiv'})
    for z in kenn.all():
        assert z.get_attribute('title') is not None
    assert page.locator('#p-le_tacho svg.gauge').evaluate_all('ns=>ns.every(n=>n.getAttribute("title")===n.dataset.original)')


@pytest.mark.parametrize('punkte', [[], [{'tag': '2026-12-01', 'wert': 0}],
    [{'tag': '2026-12-01', 'wert': .25}, {'tag': '2026-12-04', 'wert': .75}]])
def test_w12_bereich12_fund_verlauf_aus_fixture(w12_glance, punkte):
    """Plan E1/E3: „Prüfer-Tagesreihe nur für `fund_bestaetigt`“.

    Naechster Test Bereich8_cpu_verlauf prueft CPU, nicht lf3.
    Faengt fehlende/falsche Punkte und erfundene Nulltage, nicht API-Formen.
    """
    from bs4 import BeautifulSoup
    with w12_reihenstand(w12_glance, dict(fehler='', punkte=punkte)) as (content, _):
        panel = BeautifulSoup(content, 'html.parser').select_one('#p-lf3')
        assert panel.select_one('.verlauf'), 'lf3 braucht den lesbaren Verlauf-Baustein'
        circles = panel.select('.verlauf circle[data-tag]')
        assert [(c['data-tag'], float(c['data-wert'])) for c in circles] == [(p['tag'], p['wert']) for p in punkte]
        if punkte:
            assert panel.select_one('.verlauf svg[role="img"]')
            assert all(c['title'] == str(p['wert']) for c, p in zip(circles, punkte, strict=True))
        else:
            assert 'keine Daten im Zeitraum' in panel.get_text()
            assert not panel.select('.verlauf svg')
        assert len(panel.select('.verlauf')) == 1
        assert 'urteil_stimmt_mit_zweitpruefer' not in str(panel.select('.verlauf'))


def test_w12_bereich12_raster_einzeilig_browser(ke_browser, tmp_path):
    """Plan E3: „Raster ohne Leerflächen“; lesbar3.css:143-150,199.

    Naechster Test Bereich10_11_raster prueft weder g12 noch lf0 rowspan3.
    Faengt Halbbreiten/Zeilen/Tooltips bei 1600px, nicht den Leseeindruck.
    """
    page, _ = ke_browser
    page.set_viewport_size({'width': 1600, 'height': 1000})
    page.locator('#g12').evaluate('n=>n.open=true')
    ids = IDS[11].split()
    masse = page.locator('#g12>.grid').evaluate('''(grid,ids)=>{
        const box=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,width:r.width};};
        return {grid:box(grid),gap:parseFloat(getComputedStyle(grid).columnGap),
            cards:ids.map(id=>box(grid.querySelector('#p-'+id).closest('.ks-widget')))};
    }''', ids)
    cards, grid = masse['cards'], masse['grid']
    for c in cards:
        assert abs(2*c['width'] + masse['gap'] - grid['width']) / grid['width'] < .05, masse
    for a, b in ((cards[0], cards[1]), (cards[2], cards[3]), (cards[4], cards[5])):
        assert abs(a['y']-b['y']) <= 1 and a['right'] <= b['x']+1, masse
    assert page.locator('#p-lf0').evaluate('n=>getComputedStyle(n.closest(".ks-widget")).gridRowStart') == 'span 3'
    assert not page.locator('#g12 td').evaluate_all('''ns=>ns.filter(n=>{
        const s=getComputedStyle(n);return s.whiteSpace!=="nowrap" ||
            (n.scrollWidth>n.clientWidth && !(n.title || n.querySelector('[title]')));
    }).map(n=>n.outerHTML)''')
    page.locator('#g12').screenshot(path=str(tmp_path / 'bereich_12_neu.png'))


@contextmanager
def w12_reihenstand(instanz, reihe):
    url, ziel = instanz
    # W13 E5c: ke_woche liest jetzt realkosten; andere Reihen unveraendert.
    pfade = [ziel / 'assets/daten' / (q + '.json') for q in ('langfuse', 'system', 'realkosten')]
    originale = [p.read_text(encoding='utf-8') for p in pfade]
    zeit = datetime.now(timezone.utc).isoformat()
    try:
        for p, original in zip(pfade, originale, strict=True):
            h = json.loads(original)
            h['erzeugt_um'] = zeit
            if h['quelle'] == 'langfuse':
                h['daten'].update(angeschlossen=True, datenstand=zeit, alter_s=0,
                                  veraltet=False, hinweis='W12 Fixture')
                h['daten']['kacheln'] = {ident: dict(text='Fixture', zeilen=[],
                    fehler='', nicht_lieferbar=False, verlauf=reihe)
                    for ident in W12_REIHEN if ident != 'sy_tacho'}
            elif h['quelle'] == 'realkosten':
                # W13 E5c: vorhandene echte Realkosten-Daten, nur Tagesreihe variieren.
                h['daten']['kacheln']['ke_woche']['verlauf'] = reihe
            else:
                h['daten']['cpu_je_tag_14d'] = reihe
            ce.json_schreiben(p, h)
        def bereit():
            from bs4 import BeautifulSoup
            content = http(url + '/api/pages/uebersicht/content/')
            dom = BeautifulSoup(content, 'html.parser')
            return content if all(dom.select_one('#p-' + ident).get('data-erzeugt') == zeit
                                  for ident in W12_REIHEN) else None
        yield warte_auf(bereit, 'W12 Quellstand nicht übernommen'), zeit
    finally:
        for p, original in zip(pfade, originale, strict=True):
            ce.atomar(p, original)


@pytest.mark.parametrize('ident', W12_REIHEN)
def test_w12_reihe_fehler_ohne_verlauf_und_null(w12_glance, ident):
    """E1: „Fehler … nicht abgerufen: <Grund> … kein Verlauf, nie ‚0‘“."""
    from bs4 import BeautifulSoup
    with w12_reihenstand(w12_glance, dict(fehler='Fixture-Quellausfall', punkte=[])) as (content, _):
        panel = BeautifulSoup(kachel_html(content, ident), 'html.parser')
        reihe = panel.select_one('.ks-verlauf')
        assert reihe is not None, ident
        assert reihe.select_one('.nolese').get_text(strip=True) == 'nicht abgerufen: Fixture-Quellausfall'
        assert not reihe.select('.ks-verlauf-punkte, svg, .num')
        assert '0' not in reihe.get_text()


@pytest.mark.parametrize('ident', W12_REIHEN)
def test_w12_reihe_leer_kein_erfundener_nullwert(w12_glance, ident):
    """E1: „keine Daten im Zeitraum“, Wert „—“ (nicht Null)."""
    from bs4 import BeautifulSoup
    with w12_reihenstand(w12_glance, dict(fehler='', punkte=[])) as (content, _):
        reihe = BeautifulSoup(kachel_html(content, ident), 'html.parser').select_one('.ks-verlauf')
        assert reihe is not None, ident
        assert 'keine Daten im Zeitraum' in reihe.get_text()
        assert reihe.select_one('.num').get_text(strip=True) == '—'
        assert not reihe.select('.ks-verlauf-punkte, svg')


@pytest.mark.parametrize('ident', W12_REIHEN)
@pytest.mark.parametrize('minuten', [35, 65])
def test_w12_reihe_veraltet_mit_stand_und_altersmarke(w12_glance, ident, minuten):
    """E1: „Stand <Zeit> · <Alter>“, vorhandene Altersanzeige statt Ampel."""
    from datetime import timedelta
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W12 Altersanzeige braucht KS_COCKPIT_BROWSER')
    punkte = [dict(tag='2026-12-17', wert=12.5)]
    with w12_reihenstand(w12_glance, dict(fehler='', punkte=punkte)) as (_, zeit):
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.clock.install(time=datetime.fromisoformat(zeit) + timedelta(minutes=minuten))
                page.goto(w12_glance[0] + '/uebersicht')
                # Page.goto endet vor dem asynchronen Glance-Inhaltsabruf.
                page.wait_for_selector('#p-' + ident + '[data-erzeugt="' + zeit + '"]', state='attached')
                panel = page.locator('#p-' + ident)
                # E3 Lauf15: auch lf3 zeichnet nun denselben SVG-Vertrag.
                selektor = 'circle[data-tag][data-wert]'
                assert panel.locator(selektor).count() == len(punkte)
                if ident in W12_REIHEN:
                    assert panel.locator(selektor).first.get_attribute('data-tag') == punkte[0]['tag']
                    assert float(panel.locator(selektor).first.get_attribute('data-wert')) == punkte[0]['wert']
                # V7: bestehendes kurzDatum() formatiert Browser-Daten; das
                # vollständige Original bleibt zusätzlich im Tooltip geprüft.
                assert '17.12.' in panel.locator('.verlauf .achse').text_content()
                assert punkte[0]['tag'] in panel.locator('circle[data-tag] title').text_content()
                stand = panel.locator('.ds').filter(has=page.locator('.ks-alter')).first
                assert 'Stand' in stand.text_content() and zeit in stand.get_attribute('title')
                assert stand.locator('.ks-alter').text_content() == ('vor 35 min' if minuten == 35 else 'vor 1 h 5 min')
                assert 'warn' in stand.get_attribute('class')
                assert 'ks-rot' not in panel.get_attribute('class')
            finally:
                br.close()


# W12 E2: nur semantische Zustände übersetzen; Namen bleiben Rohdaten.
W12_WOERTER = [
    ('true', 'ja', 'ok'), ('false', 'nein', 'mute'), ('laeuft', 'läuft', 'info'),
    ('fehler', 'Fehler', 'bad'), ('beendet', 'beendet', 'ok'),
    ('kein_termin_im_fenster', 'kein Termin', 'mute'),
    ('nicht_messbar', 'nicht messbar', 'warn'), ('uebersprungen', 'übersprungen', 'mute'),
    ('unbekannt', 'unbekannt', 'mute'), ('up', 'oben', 'ok'), ('down', 'unten', 'bad'),
]


@contextmanager
def w12_routinenstand(instanz, **felder):
    url, ziel = instanz
    pfad = ziel / 'assets/daten/routinen.json'
    original = pfad.read_text(encoding='utf-8')
    h = json.loads(original)
    h['erzeugt_um'] = datetime.now(timezone.utc).isoformat()
    h['daten'].update(felder)
    try:
        ce.json_schreiben(pfad, h)
        def bereit():
            from bs4 import BeautifulSoup
            content = http(url + '/api/pages/uebersicht/content/')
            dom = BeautifulSoup(content, 'html.parser')
            return content if all(dom.select_one('#p-' + ident).get('data-erzeugt') == h['erzeugt_um']
                                  for ident in ('ro_tab', 'ro_alle', 'ro_meld')) else None
        yield warte_auf(bereit, 'W12 Routinenstand nicht übernommen'), h
    finally:
        ce.atomar(pfad, original)


@pytest.mark.parametrize('roh,wort,farbe', W12_WOERTER)
def test_w12_wort_elf_rohwerte_farbe_tooltip_und_name(w12_glance, roh, wort, farbe):
    """E2 „elf Rohwerte“; Bestand ro_alle prüft keine Übersetzung/Tooltip."""
    from bs4 import BeautifulSoup
    row = {**probedaten()['routinen']['alle_routinen'][0], 'zustand': roh, 'name': roh}
    with w12_routinenstand(w12_glance, alle_routinen=[row]) as (content, h):
        panel = BeautifulSoup(kachel_html(content, 'ro_alle'), 'html.parser')
        heads = [n.get_text(strip=True) for n in panel.select('thead th')]
        cells = panel.select('tbody tr')[0].select('td')
        pille = cells[heads.index('Zustand')].select_one('.pill')
        assert pille is not None, roh
        assert pille.get_text(strip=True) == wort
        assert farbe in pille['class']
        assert pille['title'] == 'Original: ' + roh
        name = cells[heads.index('Name')]
        assert name.get_text(strip=True) == roh and not name.select('.pill')
        assert h['daten']['alle_routinen'][0]['zustand'] == roh
        # W14 E7: gleicher Datenstand jetzt in der Liste, Wort plus Original statt alter Rohwert-Zelle.
        def detailstand():
            detail = BeautifulSoup(kachel_html(http(w12_glance[0] + '/api/pages/ro_alle-detail/content/'), 'ro_alle'), 'html.parser')
            return detail if detail.select_one('section').get('data-erzeugt') == h['erzeugt_um'] else None
        # Übersicht und Detail sind getrennte 1-s-Caches (Glance-Vertrag).
        detail = warte_auf(detailstand, 'Detail hat noch den vorigen Fixture-Stand')
        zelle = detail.select_one('.dl-eintrag summary .dl-status')
        assert zelle.get_text(strip=True) == wort and zelle['title'] == 'Original: ' + roh
        assert farbe in zelle.select_one('.pill')['class']
        assert detail.select_one('.dl-eintrag summary .dl-titel').get_text(strip=True) == roh


@pytest.mark.parametrize('art,wort,farbe', [('fehler', 'Fehler', 'bad'), ('bericht', 'ok', 'ok'),
                                          ('eingeschränkt', 'eingeschränkt', 'warn')])
def test_w12_routine_status_kurz_mit_original_und_farbpunkt(w12_glance, art, wort, farbe):
    """E2 „Status-Pille Routinen“; Bestand prüft Farbe, nicht Kürzung/Original."""
    from bs4 import BeautifulSoup
    roh = 'runner · letzter Lauf 18.12. 14:41 · ' + art + ' · Exit 1'
    row = dict(routine='runner', status=roh, letzter_lauf='2026-12-18T14:41:00Z',
               art=art, exit=1, eingeschraenkt=art == 'eingeschränkt')
    with w12_routinenstand(w12_glance, routinen=[row]) as (content, _):
        panel = BeautifulSoup(kachel_html(content, 'ro_tab'), 'html.parser')
        pille = panel.select_one('tbody .pill')
        assert pille['title'] == 'Original: ' + roh
        assert pille.select_one('[aria-hidden="true"]').get_text(strip=True) == '●'
        assert pille.get_text(' ', strip=True) == '● ' + wort + ' · Exit 1'
        assert farbe in pille['class']
        heads = [n.get_text(strip=True) for n in panel.select('thead th')]
        flag = panel.select('tbody tr')[0].select('td')[heads.index('Eingeschränkt')].select_one('.pill')
        assert flag.get_text(strip=True) == ('ja' if row['eingeschraenkt'] else 'nein')
        assert flag['title'] == 'Original: ' + str(row['eingeschraenkt']).lower()


@pytest.mark.parametrize('code', [-1, None])
@pytest.mark.parametrize('art,wort,farbe', [('fehler', 'Fehler', 'bad'),
                                          ('bericht', 'ok', 'ok'),
                                          ('eingeschränkt', 'eingeschränkt', 'warn')])
def test_w12_routine_status_negativer_oder_fehlender_exit(w12_glance, code, art, wort, farbe):
    """Lauf 4 Rand-Fix: „Der Fix lässt negative Codes und ‚None‘ zu“.

    Nächster Test: test_w12_routine_status_kurz_mit_original_und_farbpunkt
    verwendet nur Exit 1; er erkennt den zu engen Regex nicht.
    """
    from bs4 import BeautifulSoup
    roh = f'runner · letzter Lauf 18.12. 14:41 · {art} · Exit {code}'
    row = dict(routine='runner', status=roh, letzter_lauf='2026-12-18T14:41:00Z',
               art=art, exit=code, eingeschraenkt=art == 'eingeschränkt')
    with w12_routinenstand(w12_glance, routinen=[row]) as (content, h):
        panel = BeautifulSoup(kachel_html(content, 'ro_tab'), 'html.parser')
        heads = [n.get_text(strip=True) for n in panel.select('thead th')]
        pille = panel.select('tbody tr')[0].select('td')[heads.index('Status')].select_one('.pill')
        assert pille is not None, 'Status verliert seine Pille'
        assert pille.get_text(' ', strip=True) == f'● {wort} · Exit {code}'
        assert pille['title'] == 'Original: ' + roh
        assert farbe in pille['class']
        assert h['daten']['routinen'][0]['exit'] == code


def test_w12_unbekannte_statuswerte_behalten_pille(w12_glance):
    """Runde 2: „Status-Pillen verschwinden stillschweigend“ verhindern.

    Nächster Test: test_w12_routine_status_kurz_mit_original_und_farbpunkt
    prüft nur das übersetzbare Status-Muster, nicht „noch nie gelaufen“.
    """
    from bs4 import BeautifulSoup
    roh = 'runner · noch nie gelaufen'
    row = dict(routine='runner', status=roh, letzter_lauf=None,
               art=None, exit=None, eingeschraenkt=False)
    with w12_routinenstand(w12_glance, routinen=[row]) as (content, _):
        panel = BeautifulSoup(kachel_html(content, 'ro_tab'), 'html.parser')
        heads = [n.get_text(strip=True) for n in panel.select('thead th')]
        pille = panel.select('tbody tr')[0].select('td')[heads.index('Status')].select_one('.pill')
        assert pille is not None, 'Unübersetzter Routine-Status muss Pille bleiben'
        assert pille.get_text(strip=True) == roh
        assert 'mute' in pille['class']
        assert pille['title'] == 'Original: ' + roh


def test_w12_graph_ungeprueft_behaelt_pille(w12_glance):
    """Runde 2: auch „ohne_ende_ungeprueft“ behält die bestehende Pille.

    Nächster Test: test_w12_unbekannte_statuswerte_behalten_pille prüft nur
    die Routine-Quelle; Graph benutzt einen eigenen Zellenzweig.
    """
    from bs4 import BeautifulSoup
    url, ziel = w12_glance
    pfad = ziel / 'assets/daten/graph.json'
    original = pfad.read_text(encoding='utf-8')
    h = json.loads(original)
    zeit = datetime.now(timezone.utc).isoformat()
    h['erzeugt_um'] = zeit
    row = dict(h['daten']['laeufe'][0])
    row['stand'] = 'ohne_ende_ungeprueft'
    h['daten']['laeufe'] = [row]
    try:
        ce.json_schreiben(pfad, h)
        def bereit():
            panel = BeautifulSoup(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'gl_tab'), 'html.parser')
            return panel if panel.select_one('section').get('data-erzeugt') == zeit else None
        panel = warte_auf(bereit, 'Graph-Fixture noch nicht übernommen')
        zustand = panel.select_one('.ks-laufzustand[data-stand="ohne_ende_ungeprueft"]')
        assert zustand is not None
        assert 'pill' in zustand.get('class', []) or zustand.select_one('.pill') is not None
        assert zustand.get_text(strip=True) == row['stand']
        assert zustand.get('title') == 'Original: ' + row['stand'] or zustand.select_one('[title="Original: ohne_ende_ungeprueft"]') is not None
    finally:
        ce.atomar(pfad, original)


def test_w12_meldungen_sieben_spalten_original_im_zeilentooltip(w12_glance):
    """E2 „art plus sechs aus text“; alter Top-5-Test zählt nur Zeilen."""
    from bs4 import BeautifulSoup
    text = ('deadcode · nr: 0 · grund: name-in-tests · detail: scripts/x.py::funktion '
            '· zeile: 811 · vertrauen: 60 · art: function · stimmen: 2 '
            '· stufe: bestaetigt · hinweis: <script>kein HTML</script> · seit 2026-12-18')
    rows = [dict(art='fehler', text=text)]
    with w12_routinenstand(w12_glance, handlungsbedarf=rows) as (content, _):
        panel = BeautifulSoup(kachel_html(content, 'ro_meld'), 'html.parser')
        table = panel.select_one('table')
        assert table is not None
        heads = table.select('thead th')
        assert [n.get_text(strip=True) for n in heads] == ['art', 'Routine', 'Grund', 'Datei', 'Funktion', 'Zeile', 'Vertrauen']
        assert 'Text' in heads[1]['title']
        tr = table.select_one('tbody tr')
        assert [n.get_text(strip=True) for n in tr.select('td')] == ['Fehler', 'deadcode', 'name-in-tests', 'scripts/x.py', 'funktion', '811', '60']
        assert text in tr['title']
        assert not tr.select('script')


@pytest.mark.parametrize('slug', ['uebersicht', 'mein-dashboard'])
def test_w12_e2_browser_tooltips_spalten_und_dashboard(w12_glance, slug):
    """E2 Verbraucherprobe: JS darf Original und sieben Köpfe nicht zerstören."""
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W12 Verbraucherprobe braucht KS_COCKPIT_BROWSER')
    text = ('deadcode · nr: 0 · grund: name-in-tests · detail: scripts/x.py::funktion '
            '· zeile: 811 · vertrauen: 60 · art: function · stimmen: 2 '
            '· stufe: bestaetigt · hinweis: Probe · seit 2026-12-18')
    roh = 'runner · letzter Lauf 18.12. 14:41 · fehler · Exit 1'
    row = dict(routine='runner', status=roh, letzter_lauf='2026-12-18T14:41:00Z',
               art='fehler', exit=1, eingeschraenkt=False)
    with w12_routinenstand(w12_glance, routinen=[row], handlungsbedarf=[dict(art='fehler', text=text)]) as (content, h):
        ids = [t['data-id'] for t in Seite(content).teile]
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.add_init_script('localStorage.setItem("ks_w1_r5b_auswahl_v1", ' + json.dumps(json.dumps(ids)) + ')')
                page.goto(w12_glance[0] + '/' + slug)
                root = '#dgrid ' if slug == 'mein-dashboard' else ''
                page.wait_for_selector(root + '[data-id="ro_tab"][data-erzeugt="' + h['erzeugt_um'] + '"]', state='attached')
                panel = page.locator(root + '[data-id="ro_tab"]')
                status = panel.locator('.ks-wort').filter(has_text='Exit')
                assert status.get_attribute('title') == 'Original: ' + roh
                assert status.inner_text() == '● Fehler · Exit 1'
                table = page.locator(root + '[data-w12-meldungen]')
                assert table.locator('thead th').all_text_contents() == ['art', 'Routine', 'Grund', 'Datei', 'Funktion', 'Zeile', 'Vertrauen']
                assert 'Text' in table.locator('thead th').nth(1).get_attribute('title')
                assert text in table.locator('tbody tr').get_attribute('title')
                assert table.locator('tbody td').all_text_contents()[1:] == ['deadcode', 'name-in-tests', 'scripts/x.py', 'funktion', '811', '60']
                if slug == 'mein-dashboard':
                    assert page.locator('#dgrid > [data-id]').count() == len(ids)
            finally:
                br.close()


def test_w12_mein_dashboard_gleiche_bausteine_auf_fixture(ke_browser, glance, tmp_path):
    """E3: „Mein Dashboard“ nutzt dieselben CSS-Klassen und Template-Zweige.

    Rückverfolgung: W12 E3 und Beispiel 6: „gleiche Pillen, Spalten, Wörter“.
    Nächster Test: test_w12_e2_browser_tooltips_spalten_und_dashboard prüft
    nur ro_tab/ro_meld, nicht alle Teile oder die berechneten W12-Stile.
    Fängt fehlenden Dashboard-CSS-Scope; nicht Hans' Leseeindruck/Live-Daten.
    Uhr: fängt unterschiedliche Altersangaben durch eine laufende Uhr zwischen
    den Ladungen; fängt nicht falsch gerechnete Alterswerte, die auf beiden
    Seiten gleich sind.
    """
    page, _ = ke_browser
    page.set_viewport_size({'width': 1600, 'height': 1000})
    # #5496: uhr() rechnet jedes Alter aus Date.now(); beide Seiten laden unter
    # derselben festen Uhr, sonst wird ein Minutensprung zwischen den Ladungen
    # zum Altersunterschied („Daten vor 601 h 3 min“ gegen „… 601 h 4 min“).
    # Der Minutensprung wird vor der festen Uhr angemeldet, damit er auf
    # /mein-dashboard dauerhaft erzwungen bleibt, auch ohne feste Uhr.
    page.context.add_init_script('''
        (() => {
            if (location.pathname !== '/mein-dashboard') return;
            const echt = Date.now;
            Date.now = () => echt() + 60000;
        })()
    ''')
    page.clock.set_fixed_time(datetime.fromisoformat(
        json.loads((glance[1] / 'assets/daten/system.json').read_text(encoding='utf-8'))['erzeugt_um']))
    page.reload(wait_until='networkidle', timeout=BUDGET * 1000)
    page.wait_for_selector('#p-ke_woche', timeout=BUDGET * 1000)
    page.locator('.ber').evaluate_all('ns=>ns.forEach(n=>n.open=true)')
    messen = '''ns=>Object.fromEntries(ns.map(n=>{
        const texts=s=>Array.from(n.querySelectorAll(s),x=>x.textContent.trim());
        const styles=(selector,keys)=>Array.from(n.querySelectorAll(selector),x=>{
            const s=getComputedStyle(x);return keys.map(k=>s.getPropertyValue(k));
        });
        return [n.dataset.id,{
            area:n.dataset.area,
            heads:texts('thead th'), counts:texts('.kopfzahl'), pills:texts('.pill'),
            links:Array.from(n.querySelectorAll('a[href]'),x=>x.getAttribute('href')),
            titles:Array.from(n.querySelectorAll('[title]'),x=>x.title),
            columns:Array.from(n.querySelectorAll('col'),x=>x.getAttribute('style')),
            table:styles('table',['table-layout','border-collapse','font-variant-numeric']),
            header:styles('.ph',['padding-top','padding-left','background-color']),
            th:styles('th',['font-size','letter-spacing','text-transform']),
            td:styles('td',['font-size','white-space','text-overflow']),
            pill:styles('.pill',['font-size','border-radius','color']),
            count:styles('.kopfzahl b',['font-size','font-weight']),
            series:styles('.verlauf',['color','margin-top']),
        }];
    }))'''
    alt = page.locator('.ber .teil').evaluate_all(messen)
    ids = [ident for gruppe in IDS for ident in gruppe.split()]
    assert set(alt) == set(ids)
    # IDS ist der bestehende Teile-Vertrag, keine Zahl aus dem Entwurfsfoto.
    assert len(ids) == len(teile(config_lesen()))
    # #5496: die Altersangabe bleibt im Vergleich (uhr() setzt sie aus Date.now()).
    assert any('Daten vor' in text for text in alt['mo_hinweis']['pills']), alt['mo_hinweis']['pills']
    page.add_init_script('localStorage.setItem("ks_w1_r5b_auswahl_v1", ' + json.dumps(json.dumps(ids)) + ')')
    page.goto(glance[0] + '/mein-dashboard')
    page.wait_for_function('(ids)=>document.querySelectorAll("#dgrid > [data-id]").length===ids.length', arg=ids)
    neu = page.locator('#dgrid > [data-id]').evaluate_all(messen)
    assert set(neu) == set(alt)
    inhalt = ('area', 'heads', 'counts', 'pills', 'links', 'titles', 'columns')
    for ident, vorher in alt.items():
        for feld in inhalt:
            assert neu[ident][feld] == vorher[feld], (ident, feld, vorher, neu[ident])
        if vorher['area'] != '1':
            for feld in ('table', 'header', 'th', 'td', 'pill', 'count', 'series'):
                assert neu[ident][feld] == vorher[feld], (ident, feld, vorher[feld], neu[ident][feld])
    # Lauf22(b)/A3: nowrap ist nur E3 fuer Bereich 2–12. Bereich 1 muss
    # seine alten Umbrueche behalten; der neue Vollstil-Vergleich prueft das.
    assert not page.locator('#dgrid [data-area]:not([data-area="1"]) td').evaluate_all('''ns=>ns.filter(n=>{
        const s=getComputedStyle(n);return s.whiteSpace!=="nowrap" ||
            (n.scrollWidth>n.clientWidth && !(n.title || n.querySelector('[title]')));
    }).map(n=>n.outerHTML)''')
    page.locator('#dgrid').screenshot(path=str(tmp_path / 'mein_dashboard_neu.png'))


@pytest.fixture(scope='module')
def w12_lauf22_vergleich(w12_glance):
    """Lauf22: derselbe eingefrorene Fixture-Stand in beiden Probe-Glances."""
    from test_cockpit_vergleich import v
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    exe = os.environ.get('KS_COCKPIT_GLANCE_EXE')
    assert browser and exe, 'Lauf22 braucht die im Brief benannten Programme'
    regeln = v.ausnahmen_pruefen(json.loads(
        (VORLAGE / 'vergleich_ausnahmen.json').read_text(encoding='utf-8')))
    ergebnis, _ = v.laufen(ROOT, w12_glance[1] / 'assets/daten',
                           Path(exe), Path(browser), regeln, '18549beb25',
                           list(W12_LF_ZIELE.items()))  # Lauf24: exakt separat getestete E5-Ziele.
    return ergebnis


def test_w12_lauf22_dashboard_bereich1_unveraendert(w12_lauf22_vergleich):
    """Brief Lauf22(b): „auch als Teil auf Mein Dashboard“ unverändert.

    Nächster Test: test_w12_mein_dashboard_gleiche_bausteine_auf_fixture
    nimmt Bereich 1 von der Stilprüfung aus. Hier treiben echte Renderings
    den vollständigen A3-Vergleich (Stile, Sichtbarkeit, Texte und Zeilen).
    Fängt Dashboard-Übergriff; fängt nicht Live-Quelldrift oder Leseeindruck.
    """
    ids = set(IDS[0].split())
    for seite, kacheln in w12_lauf22_vergleich.items():
        bereich1 = [k for k in kacheln if k['kachel'] in ids]
        assert {k['kachel'] for k in bereich1} == ids
        # E13: ausschließlich die vier exakten Ziel-Ersetzungen; alle anderen
        # Inhalts-, Stil-, Anzahl- und Sichtbarkeits-Abweichungen bleiben verboten.
        for k in bereich1:
            for d in k['abweichungen']:
                assert k['kachel'] in E13_ZIELE and d == {
                    'art': 'E13-Link', 'alt': '/' + k['kachel'] + '-detail',
                    'neu': '/' + E13_ZIELE[k['kachel']] + '-detail', 'erlaubt': True}, (seite, k)


def test_w12_lauf22_fakten_reihenfolge_erhalten(w12_lauf22_vergleich):
    """Lauf22(c): ungeplante Verschiebung von Fakten ist echte Seitenabweichung.

    Nächster Test: test_w12_bereich4_5_bestand_und_css_scope_auf_fixture
    vergleicht Tabellenspalten, nicht den sichtbaren Text außerhalb der Tabelle.
    Fängt veränderte Text-/Zahlenreihenfolge durch den verschobenen Kopfstand;
    fängt nicht subjektive Lesbarkeit oder Live-Daten.
    """
    ids = {'mo_prog', 'ro_meld', 'sk_tab', 'sy_kenn', 'vg_ideen'}
    for seite, kacheln in w12_lauf22_vergleich.items():
        for k in kacheln:
            if k['kachel'] in ids:
                assert not [d for d in k['abweichungen'] if not d['erlaubt']], (seite, k)


def test_w12_lauf22_stand_tooltip_vollstaendig(w12_lauf22_vergleich):
    """Brief Lauf22(a): „vollständigen Stand-Zeitstempel ... wiederherstellen“.

    Nächster Test: test_stand_verschoben_mit_text_und_tooltip_erhalten
    in test_cockpit_vergleich prüft nur eine HTML-Attrappe, nicht das Template.
    Fängt verlorene Stand-Titel im echten Glance/JS; keine Live-Datenprüfung.
    """
    for seite, kacheln in w12_lauf22_vergleich.items():
        for k in kacheln:
            for d in k['abweichungen']:
                if d['art'] == 'title' and not d['erlaubt']:
                    alt = {t: n for t, n in d['alt'].items() if t.startswith('Stand ')}
                    neu = {t: n for t, n in d['neu'].items() if t.startswith('Stand ')}
                    assert alt == neu, (seite, k['kachel'], alt, neu)


def test_w12_bereich1_und_alle_details_gleich_auf_fixture(w12_glance, tmp_path, monkeypatch):
    """Absicherung: gleicher Quellstand gegen E1, kein Entwurfs-Zahlenwert.

    Nächster Bestand test_w8_detailseite_vollstaendig zählt nur einige Details;
    hier wird weiterhin der vollständige Kachel-Inhalt von Bereich 1 verglichen.
    W14 E2 laut Bauplan: historischer Detail-HTML-Vergleich wird durch den
    vollständigen Datenvertrag in test_cockpit_detail_w14 und E15 ersetzt.
    """
    # Plan-Basis des Laufs: E1 e989a38815. Nur git show, kein Checkout/Worktree.
    cp = subprocess.run(['git', 'show', 'e989a38815:tools/cockpit/glance.yml'],
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=BUDGET)
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(VORLAGE, alt)
    ce.atomar(alt / 'glance.yml', ideen_zeile_in_referenz(cp.stdout.decode('utf-8')))
    with monkeypatch.context() as m:
        # Echte Generator-Naht, nicht die contextlib-Decorator-Huelle.
        m.setitem(glance_starten.__wrapped__.__globals__, 'VORLAGE', alt)
        with glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
            for quelle in (w12_glance[1] / 'assets/daten').glob('*.json'):
                ce.atomar(alt_ziel / 'assets/daten' / quelle.name, quelle.read_text(encoding='utf-8'))
            erwartete_zeiten = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                               for p in (w12_glance[1] / 'assets/daten').glob('*.json') if p.stem != 'index'}
            def auf_quellstand(url, slug):
                def lesen():
                    s = http(url + '/api/pages/' + slug + '/content/')
                    ts = Seite(s).teile
                    return s if ts and all(t.get('data-erzeugt') == erwartete_zeiten[t['data-quelle']]
                        for t in ts if t['data-quelle']) else None
                return warte_auf(lesen, 'Vergleich wartet auf identische Quell-JSONs: ' + slug)
            neu = auf_quellstand(w12_glance[0], 'uebersicht')
            basis = _e13_alte_linkziele(auf_quellstand(alt_url, 'uebersicht'))  # E13: nur vier Ziele.
            for t in Seite(neu).teile:
                if t['data-area'] == '1':
                    assert kachel_html(neu, t['data-id']) == kachel_html(basis, t['data-id']), t['data-id']
            # W14 E2: Detail-Kopf ist neu; Roh-HTML-Gleichheit mit e989a38815
            # wäre ein Verbot des beauftragten Umbaus. Feld-/Zeilenverlust prüfen
            # weiterhin E15 (alle 37 Seiten) und die Detailseiten-Tests.


def test_abschnitt_7_hat_fuenf_ke_kacheln_und_titel():
    widgets = teile(config_lesen())
    assert [w['options']['teil'] for w in widgets if w['options']['bereich'] == 7] == [*RK_IDS, *KE_IDS]
    assert "'Kosten und Ertrag'" in JS.read_text(encoding='utf-8')


def test_abschnitt_12_ohne_lf2_lf4_lf5():
    ids = [w['options']['teil'] for w in teile(config_lesen()) if w['options']['bereich'] == 12]
    assert ids == 'le_tacho le_kenn le_dienste le_tor lf0 lf1 lf3 lf_weg'.split()


def test_ke_dollar_kacheln_tragen_fusshinweis():
    for ident in KE_IDS[:2]:
        w = next(w for w in teile(config_lesen()) if w['options']['teil'] == ident)
        assert 'Wert zum Listenpreis, keine Rechnung' in w['options']['hinweis']


@pytest.fixture
def ke_browser(glance, e5b_quellen):
    """W10 H3: reale Glance/Browser-Ausgabe aus Fixture-Zahlen, kein Live-Netz."""
    from datetime import timedelta
    import cockpit_quellen as cq
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W10 Fenster-/Kachelprobe braucht KS_COCKPIT_BROWSER')
    url, ziel = glance
    pfad = ziel / 'assets/daten/langfuse.json'
    original = pfad.read_text(encoding='utf-8')
    jetzt = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
    tage = [dict(time_dimension=(jetzt-timedelta(days=i)).isoformat(),
                 sum_totalCost=float(16-i), sum_totalTokens=100, count_count=1)
            for i in range(14, -1, -1)]
    zahlen = dict(kosten_je_tag_14d={'daten': tage},
        gesamtkosten_7d={'daten': [{'sum_totalCost': sum(r['sum_totalCost'] for r in tage[7:14])}]},
        kosten_je_modell_7d={'daten': [dict(providedModelName=f'pfad/m{i}',
            sum_totalTokens=(i+1)*1000000, sum_totalCost=0) for i in range(7)] + [
            dict(providedModelName='pfad/bezahlt_a', sum_totalTokens=100, sum_totalCost=3.0),
            dict(providedModelName='pfad/bezahlt_b', sum_totalTokens=200, sum_totalCost=1.0)]},
        kosten_je_tagkombination_7d={'daten': []}, pruef_urteil_30d={'daten': [
            dict(stringValue='GO', count_count=3), dict(stringValue='NO-GO', count_count=2)]},
        fund_bestaetigt_30d={'daten': []}, fund_bestaetigt_je_tag_14d={'daten': []},
        urteil_stimmt_mit_zweitpruefer_30d={'daten': []},
        landen_tests_gruen_30d={'daten': []}, merge_scores={'daten': [
            dict(id=f'ticket-{i}-merge-{i}-1', value=gruen, timestamp='2026-12-12T12:00:00Z')
            for i, gruen in [(1, True), (2, False)]]},
        pruef_runden={'daten': [dict(mittel=2.5, median=2.5, freigegeben=2, offen=1,
                                   beginn='2026-11-19T00:00:00Z')]})
    h = json.loads(original)
    h['daten'] = dict(angeschlossen=True, hinweis='W10 Fixture', datenstand=jetzt.isoformat(),
        alter_s=0, veraltet=False, zahlen=zahlen, kacheln=cq._lf_kacheln(zahlen, jetzt))
    import cockpit_realkosten_quelle as rq
    rq.langfuse_details(h['daten'])  # W13 E6: derselbe Schritt wie im Erzeuger.
    # W13 E5c: echte Realkosten-Projektion aus den Leser-Fixtures, keine
    # durchgereichten Langfuse-Kacheln. Alte ke_nein/merge/runden bleiben separat.
    lauf, c, u, _ = e5b_quellen
    for n, tag in enumerate(sorted(c['tage']), 1):
        c['tage'][tag] = {'claude-opus-5-6': dict(usd=3.0*n, tokens=100),
                          'claude-sonnet-5-6': dict(usd=float(n), tokens=100)}
        u['tage'][tag] = {**{f'pfad/m{i}': dict(usd=None, tokens=100, ohne_preis=1,
                             anbieter='ohne Zuordnung') for i in range(7)},
                         'openai/bezahlt': dict(usd=2.0, tokens=100, ohne_preis=0, anbieter='ChatGPT/Codex')}
    c['heute']['modelle'] = {'claude-opus-5-6': dict(usd=12., tokens=100),
                            'claude-sonnet-5-6': dict(usd=4., tokens=100)}
    realpfad = ziel / 'assets/daten/realkosten.json'
    realoriginal = realpfad.read_text(encoding='utf-8')
    realh = dict(schema=1, quelle='realkosten', zustand='ok', fehler=None,
                 erzeugt_um=datetime.now(timezone.utc).isoformat(), daten=lauf())
    try:
        ce.json_schreiben(pfad, h)
        ce.json_schreiben(realpfad, realh)
        warte_auf(lambda: realh['erzeugt_um'].replace('+', '&#43;') in kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'ke_woche'), 'W13 Fixture fehlt')
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht#g7')
                page.wait_for_selector('#p-ke_woche')
                realh['langfuse'] = h
                yield page, realh
            finally:
                br.close()
    finally:
        ce.atomar(pfad, original)
        ce.atomar(realpfad, realoriginal)
        warte_auf(lambda: json.loads(realoriginal)['erzeugt_um'].replace('+', '&#43;') in kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'lf0'), 'W13 Fixture nicht zurückgebaut')


# W13 E6: die Fenster der Bereich-7-Kacheln sind Detailseiten (BAUPLAN W13, Etappe E6).
def _e6_oeffnen(page, ident, stand):
    basis = '/'.join(page.url.split('/')[:3])
    marke = 'data-erzeugt="' + stand.replace('+', '&#43;') + '"'
    warte_auf(lambda: marke in http(basis + '/api/pages/' + ident + '-detail/content/'),
              'Detailseite ohne Fixture-Stand: ' + ident)
    page.goto(basis + '/' + ident + '-detail')
    page.wait_for_selector('#p-' + ident + ' .detail-liste, #p-' + ident + ' .nolese', state='attached')
    return page


def _e6_stand(h, ident):
    return h['langfuse']['erzeugt_um'] if ident in ('ke_nein', 'ke_merge', 'ke_runden') else h['erzeugt_um']


def _e6_reihen(page, ident):
    return page.locator('#p-' + ident + ' .detail-liste .dl-eintrag').evaluate_all(
        'ns=>ns.map(n=>n.querySelector(".dl-name").textContent+": "+n.querySelector(".dl-wert").textContent)')


# Rückverfolgung: Foto-Sichtung W10 Runde 5, Punkte 1 bis 6.
# Nächste Tests: test_ke_woche_fenster_zeigt_tagesbalken prüft Anzahl/Quelle,
# test_ke_fenster_zeigt_drei_saetze nur die Sätze, nicht Lesbarkeit/Zeichnung.
def test_ke_woche_fenster_deutsche_tageswerte(ke_browser):
    page, h = ke_browser
    # W13 E6: Tageswerte stehen auf der Seite statt im Fenster.
    _e6_oeffnen(page, 'ke_woche', h['erzeugt_um'])
    rows = _e6_reihen(page, 'ke_woche')
    # W13 E5c: Tageswerte getrennt Claude/uebrige, weiterhin deutsch formatiert.
    assert rows == [r['name'] + ': ' + r['wert'] for r in h['daten']['kacheln']['ke_woche']['fenster_tage']]
    assert all(re.match(r'^\d{2}\.\d{2}\.(?: · heute \(angebrochen\))?: Claude [\d.,]+ \$ · übrige [\d.,]+ \$$', r.strip()) for r in rows)


def test_ke_woche_fenster_balken_sichtbar_gefuellt(ke_browser):
    page, h = ke_browser
    # W13 E6: je Tag zwei Balken auf der Seite; die Claude-Balken sind alle gefuellt.
    _e6_oeffnen(page, 'ke_woche', h['erzeugt_um'])
    fills = page.locator('#p-ke_woche .dl-balkenzeile:first-child .dk-balken').evaluate_all(
        "ns=>ns.map(n=>{const s=getComputedStyle(n,'::before');return {w:parseFloat(s.width),h:n.getBoundingClientRect().height,bg:s.backgroundColor}})")
    assert len(fills) == 15
    assert all(f['w'] > 0 and f['h'] > 0 and f['bg'] != 'rgba(0, 0, 0, 0)' for f in fills)


def test_ke_bereichskopf_wochenwert_ohne_ampel(ke_browser):
    page, h = ke_browser
    kopf = page.locator('#g7 > summary')
    assert kopf.locator('.kz b').inner_text() == h['daten']['kacheln']['ke_woche']['text']
    # W13 E5c: Quellen-Pille und erfasst-Kennzeichnung im Kopf; Zahl bleibt quelltreu.
    # W13 E5d: Quellenpille sitzt in derselben Wochen-Gruppe; Satz wieder Pflicht.
    assert kopf.locator('.kz > span:not(.rk-wochenpille)').inner_text() == 'erfasst · Kosten der Woche'
    assert kopf.locator('.satz').text_content() == h['daten']['kacheln']['ke_woche']['kopfsatz']
    assert kopf.locator('.rk-wochenpille').text_content() == h['daten']['woche']['pille']
    # E3 lesbar3.css setzt text-transform:uppercase; Quellwort bleibt info.
    assert kopf.locator('.pill').first.text_content() == 'info'  # W13 E5c: weitere Quellen-Pille daneben.
    assert kopf.locator('.pill').first.inner_text() == 'INFO'


def test_ke_hauptzahlen_kurz_und_nicht_doppelt(ke_browser):
    page, h = ke_browser
    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
        panel = page.locator('#p-' + ident)
        haupt = panel.locator('.ks-lf-text').inner_text()
        assert haupt == h['langfuse']['daten']['kacheln'][ident]['text']  # W13 E5c: diese Kacheln bleiben Langfuse.
        # Runde 5: keine zweite Hauptzahl-Zeile. Ein gleicher Median oder
        # eine gleiche Nebenquote ist dagegen ein eigener, gültiger Messwert.
        rows = panel.locator('.ks-lf-werte>li')
        assert haupt not in rows.first.inner_text()
        assert not any(t.startswith(('Nein-Quote:', 'Merge auf Anhieb grün:'))
                       for t in rows.all_text_contents())
    assert page.locator('#p-ke_runden .ks-lf-text').inner_text() == '2,5'
    assert 'Runden bis zur Freigabe laut Buch (Plan-Prüfung)' in page.locator('#p-ke_runden .ks-lf-werte').inner_text()


def test_ke_fenster_einheitlicher_kopf_ohne_technikfuss(ke_browser):
    page, h = ke_browser
    # W13 E6: derselbe Vertrag auf den Seiten: Titel, Quellhinweis, kein Technikfuss.
    for ident in KE_IDS:
        _e6_oeffnen(page, ident, _e6_stand(h, ident))
        options = next(w['options'] for w in teile(config_lesen()) if w['options']['teil'] == ident)
        assert page.locator('.detail-kopf h1').inner_text() == options['titel']
        if options['hinweis']:
            assert page.locator('#p-' + ident + ' .rk-seite > p.ds').inner_text() == options['hinweis']
        assert 'Der Anschluss nutzt den vorhandenen Leser' not in page.locator('#p-' + ident).inner_text()


def test_lf0_blendet_reserve_ohne_anschluss_aus(w9_d2_seite):
    page = w9_d2_seite
    # W13 E5c: lf0 bleibt als Realkosten-Kachel sichtbar; nur Langfuse-Reserve fehlt.
    assert page.locator('#p-lf0').get_attribute('data-quelle') == 'realkosten'
    assert 'Orca-Scan' in page.locator('#p-lf0').inner_text()
    for ident in ('lf1', 'lf3', 'lf_weg'):
        assert not page.locator('#p-' + ident).is_visible()


def test_lf0_anker_zeigen_auf_vorhandene_fenster(ke_browser):
    page, _ = ke_browser
    # W13 E6: Urteile/Bau/Modelle fuehren auf die Seiten, die uebrigen weiter auf Fenster.
    anker = page.locator('#p-lf0 .mo').evaluate_all("ns => ns.map(n=>n.getAttribute('href'))")
    assert {'/ke_nein-detail', '/ke_merge-detail', '/ke_modelle-detail'} <= set(anker)
    assert all(page.locator(z).count() == 1 for z in anker if z.startswith('#'))
    slugs = {p.get('slug') for p in config_lesen()['pages']}
    assert all(z[1:] in slugs for z in anker if z.startswith('/'))
    page.evaluate("document.querySelector('#g12').open=true")
    assert all(page.locator('#p-' + i).is_visible() for i in ('lf0', 'lf1', 'lf3', 'lf_weg'))


def test_lf0_und_ke_woche_gleiche_summe(ke_browser):
    page, h = ke_browser
    k = h['daten']['kacheln']
    assert k['lf0']['sieben_tage'] == k['ke_woche']['sieben_tage']
    assert k['ke_woche']['text'] in page.locator('#p-ke_woche').text_content()


def test_ke_woche_fenster_zeigt_tagesbalken(ke_browser):
    from tools.cockpit.pruefen_e15 import fenster_werte_vergleich
    page, h = ke_browser
    # W13 E6: Seite statt Fenster; lf0 behaelt sein Fenster auf der Startseite.
    vergleich = fenster_werte_vergleich(page, h['langfuse'], h)
    assert vergleich['ke_woche']['ok'], vergleich
    _e6_oeffnen(page, 'ke_woche', h['erzeugt_um'])
    rows = page.locator('#p-ke_woche .detail-liste .dl-eintrag')
    assert rows.count() == 15 and rows.last.is_visible()
    assert 'heute (angebrochen)' in rows.last.inner_text()
    anteile = page.locator('#p-ke_woche .detail-liste [data-breite]')
    assert anteile.count() == 30
    assert anteile.evaluate_all('ns=>Math.max(...ns.map(n=>Number(n.dataset.breite)))') == 100
    assert page.locator('#p-ke_woche a[href="http://localhost:3100"]').inner_text().startswith('Langfuse öffnen')


# Rückverfolgung: Audit Runde 3, „Der Kreis wird weiterhin nur für die
# entfernten Kennungen ... erzeugt“. Nächster Test: test_d2_vier_kpi_mit_balken_und_kreisen
# prüft andere Kacheln; nur dieser fährt ke_modelle vom Sammler bis zum SVG.
def test_ke_modelle_kreis_zeigt_kostenanteile(ke_browser):
    page, h = ke_browser
    kreis = page.locator('#p-ke_modelle .donut')
    assert kreis.count() == 1 and kreis.is_visible()
    segmente = h['daten']['kacheln']['ke_modelle']['segmente']
    anteile = kreis.locator('[data-anteil]')
    assert anteile.count() == len(segmente) == 2
    assert list(map(int, anteile.evaluate_all('ns=>ns.map(n=>n.dataset.anteil)'))) == [75, 25]
    assert kreis.locator('title').all_text_contents() == [
        s['name'] + ': ' + str(int(s['wert'])) + ' USD' for s in segmente]
    assert page.locator('#p-ke_modelle .ks-lf-werte>li').count() <= 5


def test_ke_modelle_fenster_nennt_alle_ungepreisten_namen(ke_browser):
    page, h = ke_browser
    # W13 E5d: alle drei bepreisten Modelle in der Kachel sichtbar; unbepreister Rest ist keine Nullsumme.
    assert 'weitere Modelle' not in page.locator('#p-ke_modelle .ks-lf-werte').text_content()
    assert 'ohne Preis 7 Modelle' in page.locator('#p-ke_modelle .ks-lf-werte').text_content()
    # W13 E5c/E6: alle Modelle, jetzt auf der Seite.
    _e6_oeffnen(page, 'ke_modelle', h['erzeugt_um'])
    rows = page.locator('#p-ke_modelle .detail-liste .dl-eintrag')
    assert rows.count() == len(h['daten']['modelle']) and all(r.is_visible() for r in rows.all())
    werte = page.locator('#p-ke_modelle .detail-liste summary .dl-wert').all_text_contents()
    assert werte == [r['wert'] for r in h['daten']['kacheln']['ke_modelle']['fenster_modelle']]
    assert sum('ohne Preis' in w for w in werte) == 7  # W13 E5c: unbepreiste explizit.


def test_ke_fenster_liste_kollidiert_nicht_mit_kachel_vergleich(ke_browser):
    from tools.cockpit.pruefen_e15 import langfuse_zahlen_vergleich
    page, h = ke_browser
    # W13 E5d: beide Quellen getrennt nach ihrem Vertrag.
    befunde = langfuse_zahlen_vergleich(page, h['langfuse'], h)
    assert befunde['ke_woche']['ok'] and befunde['ke_modelle']['ok'], befunde
    # W13 E5c: sechs Pflichtzeilen plus Ohne-Preis, keine Fenstertage in der Kachel.
    assert page.locator('#p-ke_woche .ks-lf-werte>li').count() == 7
    assert page.locator('#p-ke_woche [data-anteil]').count() == 0
    # W13 E6: kein Fenster mehr, das kollidieren koennte; eine zusaetzliche Zeile bleibt rot.
    page.locator('#p-ke_woche .ks-lf-werte').evaluate('n=>n.append(n.firstElementChild.cloneNode(true))')
    assert page.locator('#p-ke_woche .ks-lf-werte>li').count() == 8
    assert not langfuse_zahlen_vergleich(page, h['langfuse'], h)['ke_woche']['ok']


def test_ke_fenster_werte_vergleich_faengt_verfaelschte_zahl(ke_browser):
    from tools.cockpit.pruefen_e15 import fenster_werte_vergleich
    page, h = ke_browser
    # W13 E5d: Quellen nicht mehr anhand einer einzigen Huelle verwechseln.
    vergleich = fenster_werte_vergleich(page, h['langfuse'], h)
    assert all(r['ok'] for r in vergleich.values()), vergleich
    # W13 E6: Verfaelschung auf der Seite, dort liegt jetzt die Liste.
    seite = _e6_oeffnen(page, 'ke_woche', h['erzeugt_um'])
    seite.locator('#p-ke_woche .detail-liste .dl-wert').first.evaluate("n=>n.textContent='999999'")
    assert not fenster_werte_vergleich(seite, h['langfuse'], h, seiten={'ke_woche': seite})['ke_woche']['ok']


def test_ke_woche_kachelflaeche_hoechstens_fuenf_zeilen_trotz_15_fenstertagen(ke_browser):
    page, _ = ke_browser  # W13 E6: _ liefert den Fixture-Stand der Seite.
    # W13 E5c: sechs Zeilen plus Ohne-Preis sind beschlossen, Tage nur im Fenster.
    assert page.locator('#p-ke_woche .ks-lf-werte>li').count() == 7
    assert page.locator('#p-ke_woche .ks-lf-werte').get_by_text('2026-').count() == 0
    # W13 E6: die 15 Tage stehen auf der Seite.
    _e6_oeffnen(page, 'ke_woche', _['erzeugt_um'])
    assert page.locator('#p-ke_woche .detail-liste .dl-eintrag').count() == 15


def test_ke_fenster_zeigt_drei_saetze(ke_browser):
    page, h = ke_browser
    # W13 E6: die drei Saetze stehen auf den Seiten.
    for ident in KE_IDS:
        _e6_oeffnen(page, ident, _e6_stand(h, ident))
        o = next(w['options'] for w in teile(config_lesen()) if w['options']['teil'] == ident)
        for satz in o['saetze'].values():
            assert satz in page.locator('#p-' + ident + ' .ks-saetze').inner_text()


def test_ke_teilzahl_57_und_chips_57(ke_browser):
    page, _ = ke_browser
    assert page.locator('.teil').count() == TEILZAHL and page.locator('.ber').count() == 12
    page.goto(page.url.split('/uebersicht')[0] + '/mein-dashboard')
    page.wait_for_selector('.chip')
    assert page.locator('.chip').count() == TEILZAHL


def test_ke_kachel_hoechstens_fuenf_zeilen(ke_browser):
    page, _ = ke_browser
    for ident in KE_IDS:
        # W13 E5c: ke_woche sechs Pflichtzeilen plus optional Ohne-Preis, Rest wie zuvor.
        assert page.locator('#p-' + ident + ' .ks-lf-werte>li').count() <= (7 if ident == 'ke_woche' else 5)
        # E3 umbau.py/lesbar3.css: kurze Hauptzahl gross, langer Satz klein.
        zahl = page.locator('#p-' + ident + ' .ks-lf-text')
        kurz = len(zahl.inner_text()) <= 14
        assert ('kurz' if kurz else 'lang') in zahl.get_attribute('class').split()
        assert zahl.evaluate('n=>parseFloat(getComputedStyle(n).fontSize)') == (34 if kurz else 12.5)
        assert zahl.get_attribute('title') == zahl.inner_text()


def test_quell_zeile_fuer_ke_kacheln(ke_browser):
    page, _ = ke_browser
    for ident in KE_IDS:
        p = page.locator('#p-' + ident)
        assert p.get_attribute('data-erzeugt')
        assert p.locator('.ks-alter').count() > 0
        # E3 setzt davor den Kopfstand; Datenstand/Abruf bleiben im Inhalt.
        text = p.locator('.pb > .ds').filter(has_text='Datenstand').first.text_content()  # W13 E5c: Kopfzusatz davor.
        assert 'Datenstand' in text and 'Abruf' in text
        assert p.locator('.ph .kopfstand .ks-alter').count() == 1
        assert 'rechnerisch' not in text and 'Tag (UTC)' not in text


def config_lesen():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8").replace("@@PORT@@", "8081"))


def teile(config):
    return config["pages"][0]["columns"][0]["widgets"]


def entwurf_teile():
    """Abgenommene Kennungen/Titel/Typen unmittelbar aus dem HTML, keine Kopie."""
    text = (PAPIER / (_REL_VORHABEN + "/bau-system/2799-sys-cockpit-01/ENTWURF_W1_runde5_b.html")).read_text(encoding="utf-8")
    result = {}
    for html in re.findall(r'<(?:section|div)\b[^>]*\bdata-id="[^"]+".*?(?=<(?:section|div)\b[^>]*\bdata-id=|<div id="modale">)', text, re.S):
        ident = re.search(r'data-id="([^"]+)"', html)[1]
        titel = re.search(r'<h2[^>]*>(.*?)</h2>', html, re.S)
        if titel is None:
            titel = re.search(r'<div class="lab">(.*?)</div>', html, re.S)
        assert titel, ident
        result[ident] = {"titel": re.sub(r'<[^>]+>', '', titel[1]), "html": html}
    assert len(result) == 55
    # W10 ersetzt genau diese acht Entwurf-Kacheln; HTML bleibt unverändert.
    for ident in ('to_summe', 'to_tag', 'to_archiv', 'to_top', 'to_nl', 'lf2', 'lf4', 'lf5'):
        del result[ident]
    assert len(result) == 47
    return result


def test_konfiguration_12_bereiche_60_teile_und_zweite_seite():
    cfg = config_lesen()
    # W8-Vertragsmigration: zwei Baukasten-Seiten plus vollständige Details.
    assert [p["slug"] for p in cfg["pages"][:2]] == ["uebersicht", "mein-dashboard"]
    details = [p for p in cfg['pages'] if p['slug'].endswith('-detail')]
    assert set(W8_DETAILS) <= {p['slug'].removesuffix('-detail') for p in details}
    for p in details:
        w = p['columns'][0]['widgets'][0]
        assert p['slug'] == w['options']['teil'] + '-detail'
        assert w['options']['alle'] is True
    widgets = teile(cfg)
    assert len(widgets) == TEILZAHL
    assert len({w["options"]["teil"] for w in widgets}) == TEILZAHL
    for nr, erwartete in enumerate(IDS, 1):
        assert [w["options"]["teil"] for w in widgets if w["options"]["bereich"] == nr] == erwartete.split()
    assert cfg["pages"][1]["columns"][0]["widgets"] == widgets
    assert cfg["server"]["host"] == "127.0.0.1"
    assert "auth" not in cfg
    assert cfg["document"]["head"] == (
        '<script src="/assets/cockpit.js?v=@@JS_V@@" defer></script>\n'
        '<link rel="stylesheet" href="/assets/cockpit.css?v=@@CSS_V@@">\n'
        '<script src="/assets/idiomorph.min.js?v=@@IDIO_JS_V@@" defer></script>\n'
        '<script src="/assets/abo_eingabe.js?v=@@ABO_JS_V@@" data-dienst="http://127.0.0.1:@@ABO_PORT@@" defer></script>\n'
        '<link rel="stylesheet" href="/assets/abo_eingabe.css?v=@@ABO_CSS_V@@">\n'
        '<script src="/assets/leitstand.js?v=@@LS_JS_V@@" defer></script>\n'
        '<link rel="stylesheet" href="/assets/leitstand.css?v=@@LS_CSS_V@@">\n')
    assert "custom-css-file" not in cfg["theme"]
    assert cfg["theme"]["disable-picker"] is True


# Unabhängiger Feldvertrag einschließlich additiver Entwurf-Größen.
# Abgeleitete Auswertungen und ausdrückliche Quellenlücken folgen darunter.
ERWARTETE_FELDER = {
    "w_kpi": "daten.anzahl daten.aelteste_tage",
    "h_kpi": "daten.handgriffe.#",
    "wv_kpi": "daten.faellig daten.laengste_ueberfaelligkeit_tage daten.stichtag daten.gesamt daten.messweg_fehlt",
    "hp_kpi": "daten.protokolle.#",
    "w_tab": "nr titel frage stand_notiz marken alter_tage",
    "hg_tab": "nr text warum_nur_hans alter_tage befehl",
    "hz_halt": "daten.protokolle halt",
    "hz_alter": "[daten.protokolle,daten.handgriffe]|@flatten alter_tage",
    "hz_prot": "nr halt stellung alter_tage frage wahl rueckholweg",
    "wv_tab": "id review tage_ueber ausloeser quelle datei zeile daten.gesamt daten.parks_nach_quelle daten.quellen_gelesen",
    "wv_art": "daten.nach_quelle.bauplan daten.nach_quelle.ticket daten.nach_quelle.register daten.messweg_fehlt daten.nach_art daten.gesamt",
    "ht_tafel": "",
    "rb_bot": "",
    "ro_tab": "routine status letzter_lauf eingeschraenkt art exit",
    "ro_faelle": "daten.faelle routine",
    "ro_meld": "daten.gesamt_ampel daten.handlungsbedarf daten.ausgeblieben daten.nachgeholt daten.verspaetet_offen daten.laeuft daten.faelle",
    "ro_alle": "welt name bot takt zustand ergebnis naechster_lauf letzter_lauf dauer_ms grund",
    "ro_nachholen": "",
    "ro_herz": "",
    "te_mut": "daten.zeilen_gesamt",
    "mo_hinweis": "daten.anzahl_paare",
    "mo_kenn": "daten.basismodelle daten.abrufnamen daten.mit_freigabe daten.bauer_kandidaten daten.pruefer_kandidaten",
    "mo_matrix": "modell hersteller staerke rollen",
    "mo_prog": "daten.je_programm daten.abrufnamen", "mo_konto": "daten.je_zugang", "mo_kz": "",
    "gl_tab": "welle ticket stand juengster_start text quittungen",
    "gl_zahlen": "daten.worktrees daten.quittungen",
    "gl_aus": "daten.laeufe stand",
    "te_quar": "daten.datei_zeilen daten.test_zeilen daten.liste_geaendert",
    "te_ci": "daten.zaehlung daten.letzter_aussagekraeftiger daten.laeufe",
    "ke_woche": "", "ke_modelle": "", "ke_nein": "", "ke_merge": "", "ke_runden": "",
    "sy_tacho": "daten.cpu_prozent daten.speicher_commit_prozent daten.cpu_ohne_zuordnung_prozent daten.ruhe_cpu_24h_prozent",
    "sy_top5": "daten.top_cpu daten.top_ram",
    "sy_kenn": "daten.zeit_ueber_90_24h_prozent daten.ruhe_cpu_24h_prozent daten.zeit_ueber_90_7t_prozent daten.freier_ram_gb daten.wartende_starts daten.laufwerke",
    "sy_dienste": "name lage info daten.prometheus_serien daten.prometheus_jobs",
    "ho_kenn": "daten.hook_eintraege daten.huellen",
    "ho_tab": "ereignis ausloeser huelle zweck",
    "ho_ev": "daten.hooks ereignis",
    "sk_tab": "name zweck daten.skripte_gesamt daten.python_dateien daten.eintraege_gesamt daten.hook_dateien",
    "ti_zahlen": "daten.offen daten.wartend daten.laeuft daten.geparkt",
    "ti_zuletzt": "daten.zuletzt nr titel marken zuletzt_aktiv url text kommentare id zeit autor",
    "ti_marken": "daten.marken_zaehlung",
    "ti_notw": "daten.marken_zaehlung",
    "vg_liste": "daten.worker_vorschlaege daten.faellige_wiedervorlagen daten.geparkte_tickets daten.aufraeum_faelle daten.alte_handgriffe daten.hinweise",
    "vg_ideen": "daten.ideen_offen daten.hinweise daten.ideen daten.aelteste_idee_tage",
    "le_tacho": "daten.cpu_prozent daten.zeit_ueber_90_24h_prozent",
    "le_kenn": "daten.freier_ram_gb daten.wartende_starts daten.aeltester_wartender_s daten.stelle daten.testlaeufe_aktiv",
    "le_dienste": "dienst oben", "le_tor": "",
    "lf0": "", "lf1": "", "lf3": "", "lf_weg": "",
}


@pytest.mark.parametrize("kennung", [i for gruppe in IDS for i in gruppe.split()])
def test_feldvertrag_je_kennung(kennung):
    # W13: rk_* benutzen ausgeschriebene Schema-Projektionen statt o.felder.
    assert set(ERWARTETE_FELDER) | set(RK_IDS) == {i for gruppe in IDS for i in gruppe.split()}
    if kennung in RK_IDS:
        w = next(w for w in teile(config_lesen()) if w['options']['teil'] == kennung)
        schema = ce.SCHEMATA['limits']['kachel'] if kennung == 'rk_voll' else ce.SCHEMATA['realkosten']['kacheln'][kennung]
        assert {'text', 'grund', 'zeilen', 'datenalter', 'details'} <= set(schema)
        assert 'concat $pfad ".zeilen"' in w['template']
        return
    w = next(w for w in teile(config_lesen()) if w["options"]["teil"] == kennung)
    o = w["options"]
    felder = {f["pfad"] for f in o["felder"]}
    felder.update(f["pfad"] for f in o["zusatz"])
    if "details" in o:
        felder.update(f["pfad"] for f in o["details"])
    if o["art"] == "gruppen":
        felder.update((o["reihe"], o["gruppe"]))
    elif o["art"] == "quarantaene":
        felder.update(g["pfad"] for g in o["gruppen"])
        felder.add("daten.liste_geaendert")
        assert '.JSON.String "daten.liste_geaendert"' in w["template"]
    elif o["art"] == "tickets":
        felder.update(ERWARTETE_FELDER[kennung].split())
        for feld in felder:
            assert f'"{feld}"' in w["template"], (kennung, feld)
    elif o["art"] == "einordnung":
        felder.add("daten.marken_zaehlung")
        assert 'daten.marken_zaehlung|@values' in w["template"]
    if kennung == "sk_tab":
        # W14 E9: dieselbe Pflichtzahl im konfigurierten Detail-Kopf statt unerreichbarem Tabellen-Nachtrag.
        felder.add("daten.skripte_gesamt")
        detail = next(p for p in config_lesen()['pages'] if p.get('slug') == 'sk_tab-detail')
        karten = detail['columns'][0]['widgets'][0]['options']['zahlkarten']
        assert any(k['pfad'] == 'daten.skripte_gesamt' and k['einheit'] == 'Skripte' for k in karten)
    assert felder == set(ERWARTETE_FELDER[kennung].split()), kennung


def test_ro_alle_dauer_und_grund_werden_aus_details_gespeist():
    widget = next(w for w in teile(config_lesen()) if w['options']['teil'] == 'ro_alle')
    assert widget['options']['details'] == [
        {'pfad': 'dauer_ms', 'titel': 'Dauer', 'typ': 'dauer'},
        {'pfad': 'grund', 'titel': 'Grund'}]
    # W14 E7: dieser weiterhin geprüfte Tabellenzweig gehört nur noch zur Startseite.
    zweig = widget['template'].split('{{ if eq $id "ro_alle" }}', 1)[1].split(
        '{{ if eq $id "ro_nachholen" }}', 1)[0]
    assert 'range index $o "details"' in zweig
    assert '$row.String .pfad' in zweig and '$row.Float .pfad' in zweig
    assert '.String "dauer_ms"' not in zweig and '.String "grund"' not in zweig


def test_z5_nur_get_und_kein_browser_schreibweg():
    from tools.cockpit.pruefen_e15 import z5_abo_ausnahme
    # E8c: dieselbe fail-closed Regel wie der Pruefer, keine zweite Erlaubnisliste.
    assert z5_abo_ausnahme(VORLAGE.parents[1])
    for pfad in VORLAGE.rglob("*"):
        if pfad == VORLAGE / 'assets/abo_eingabe.js':
            continue
        # §8 P-Z5(a): Browser-/Konfiguration, nicht Python-Messskripte.
        if pfad.is_file() and pfad.suffix in ('.js', '.css', '.yml', '.yaml', '.html'):
            text = pfad.read_text(encoding="utf-8")
            assert not re.search(r"fetch\s*\(|XMLHttpRequest|sendBeacon|<form\b|\bmethod\s*:", text, re.I), pfad
    for w in teile(config_lesen()):
        assert w["type"] == "custom-api"
        assert w["cache"] == "1s"  # V8
        _w9_nur_lese_widget(w)
        if w["options"]["art"] != "hinweis":
            assert re.fullmatch(r"http://127\.0\.0\.1:8081/assets/daten/[a-z_]+\.json", w["url"])
        elif w["options"]["teil"] == "ht_tafel":
            assert w["url"] == "http://127.0.0.1:8081/assets/daten/halte.json"
        elif w['options']['teil'] in RK_IDS:
            quelle = 'limits' if w['options']['teil'] == 'rk_voll' else 'realkosten'
            assert w['url'] == 'http://127.0.0.1:8081/assets/daten/' + quelle + '.json'
        elif w["options"]["teil"] in {'lf0', 'lf1', 'lf3', 'lf_weg', *KE_IDS}:
            # V7-Begruendung W9-G: dieselbe lesende Quelle fuer neue Zahlen;
            # GET-/Schreibweg-Sicherung wird unveraendert fuer ALLE gefahren.
            # W13 E5c: nur diese drei wechseln Quelle, weiterhin lokales GET.
            q = 'realkosten' if w['options']['teil'] in ('ke_woche', 'ke_modelle', 'lf0') else 'langfuse'
            assert w['url'] == 'http://127.0.0.1:8081/assets/daten/' + q + '.json'
        else:
            assert "url" not in w


def _w9_nur_lese_widget(w):
    # V7-Begruendung: W9-A verbindet zwei unabhaengige Dateien per Glance-GET.
    # Keine Abschwaechung von Z5: genau EIN festes lokales GET, keine Bodies,
    # keine beliebigen Subrequests; alle anderen Widgets behalten das Verbot.
    assert not {'method', 'body'}.intersection(w)
    if w['options']['teil'] == 'ht_tafel' and w['options']['alle']:
        # W14 E5: genau der benannte umgekehrte Leseabruf; kein Freibrief.
        assert w['url'] == 'http://127.0.0.1:8081/assets/daten/halte.json'
        assert w['subrequests'] == {'tafel': {
            'url': 'http://127.0.0.1:8081/assets/daten/tafel.json', 'skip-json-validation': True}}
    elif w['options']['teil'] == 'ht_tafel' and not w['options']['alle']:
        assert w['url'].endswith('/tafel.json')
        assert w['subrequests'] == {'halte': {
            'url': 'http://127.0.0.1:8081/assets/daten/halte.json', 'skip-json-validation': True}}
    elif w['options']['teil'] == 'lf0':
        # W13 E5e: nur der optionale lokale Langfuse-Leseabruf; kein Schreibweg.
        assert w['url'].endswith('/realkosten.json')
        assert w['subrequests'] == {'langfuse': {'url':
            'http://127.0.0.1:8081/assets/daten/langfuse.json', 'skip-json-validation': True}}
    elif w['options']['teil'] == 'rk_bringt':
        # W13 E5b2: ausschliesslich zweiter lokaler Lese-Aufruf, kein Schreibweg.
        assert w['subrequests'] == {'limits': {'url':
            'http://127.0.0.1:8081/assets/daten/limits.json', 'skip-json-validation': True}}
    else:
        assert 'subrequests' not in w


def test_tafel_seitenvertrag_quellen_und_frische():
    w = next(w for w in teile(config_lesen()) if w['options']['teil'] == 'ht_tafel')
    assert w['url'].endswith('/tafel.json')
    assert w['options']['warn_ab_s'] == 180  # W9-A: drei Minuten ohne Lauf.
    assert w['subrequests'] == {'halte': {'url': 'http://127.0.0.1:8081/assets/daten/halte.json',
                                         'skip-json-validation': True}}
    assert 'Tafel-Lauf nicht eingerichtet · Aufgabe fehlt' in w['template']


@pytest.mark.parametrize('ausfall', [None, 'tafel', 'ticket', 'zeitgrenze'])
def test_tafel_bereich2_gerendert_und_z2(glance, ausfall):
    from html import unescape
    import halte_tafel as ht
    url, ziel = glance
    pfad = ziel / 'assets/daten/tafel.json'
    original = pfad.read_bytes() if pfad.exists() else None
    zeit = '2026-12-12T12:34:56+00:00'
    h = {'schema': 1, 'quelle': 'tafel', 'erzeugt_um': zeit, 'zustand': 'ok', 'fehler': None,
         'daten': {'stellungen': [{'schluessel': s, 'stellung': 'aus', 'herkunft': 'Tafel',
                                  'bezeichnung': s} for s in ht.SCHLUESSEL],
                   'fest_an': list(ht.FESTE_SCHLUESSEL)}}
    if ausfall:
        h.update(zustand='ausgefallen', daten=None, fehler={'art': ausfall, 'text': 'Probe-Grund'})
    try:
        ce.json_schreiben(pfad, h)
        def aktuell():
            teil = kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel')
            return (zeit in unescape(teil) and Seite(teil).teile[0]['data-zustand'] == h['zustand']
                    and ('Tafel nicht lesbar: Probe-Grund' in unescape(teil)) == bool(ausfall))
        warte_auf(aktuell, 'neuer Tafel-Stand fehlt')
        html = unescape(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel'))
        assert 'data-warn-ab-s="180"' in html and 'class="ds"' in html
        if ausfall:
            assert 'Tafel nicht lesbar: Probe-Grund' in html and 'class="nolese"' in html
            assert 'ks-stellung' not in html and 'class="tz"' not in html
        else:
            # V7 Lauf27: main ergaenzt vertretung; jede Fixture-Stellung muss bleiben.
            assert html.count('class="ks-schalter"') == len(h['daten']['stellungen'])
            assert html.count('class="tz"') == len(h['daten']['stellungen'])
            assert 'fest an, kein Schalter' in html
            assert 'mehrdeutig' in html and 'zielkarte' in html and 'Halt 2' in html
        halte = json.loads((ziel / 'assets/daten/halte.json').read_text(encoding='utf-8'))['daten']
        assert html.count('class="ks-abhaken"') == len(halte['kurzliste']) <= 5
        # V7: R3 aendert den Vertrag ausdruecklich: Rest 0 hat keinen Link;
        # positive Restzahlen bleiben exakt an halte.json gebunden (Z2).
        if halte['weitere'] > 0:
            assert f"weitere {halte['weitere']} · mehr" in html
        else:
            assert 'class="mehr"' not in html
        assert (f"an geschlossenen Tickets: {halte['geschlossen_tickets']['handgriffe']} Handgriffe, "
                f"{halte['geschlossen_tickets']['protokolle']} Protokolle") in html
    finally:
        # Eigene Probe-Datei bleibt als ehrliche Fehlerhuelle, wenn sie vorher fehlte.
        if original is not None:
            ce.atomar(pfad, original.decode('utf-8'))
            rueckbau = json.loads(original)
        else:
            rueckbau = dict(h, zustand='ausgefallen', daten=None,
                            fehler={'art': 'probe', 'text': 'Probe beendet'})
            ce.json_schreiben(pfad, rueckbau)

        def zurueckgebaut():
            html = unescape(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel'))
            panel = Seite(html).teile[0]
            return (panel['data-erzeugt'] == rueckbau['erzeugt_um']
                    and panel['data-zustand'] == rueckbau['zustand']
                    and (original is not None or 'Tafel nicht lesbar: Probe beendet' in html))
        warte_auf(zurueckgebaut, 'Tafel-Rueckbau nicht gelesen')


@pytest.mark.parametrize('anzahl', [0, 3, 5, 12])
def test_tafel_weitere_nur_bei_rest(glance, anzahl):
    """W9-A2/R3: kein Link 'weitere 0', Z2 bleibt fuer positive Reste exakt."""
    # Naechster Bestand test_tafel_bereich2_gerendert_und_z2 verwendet nur
    # einen festen positiven Rest und faengt den leeren mehr-Link nicht.
    from html import unescape
    url, ziel = glance
    pfad = ziel / 'assets/daten/halte.json'
    original = pfad.read_text(encoding='utf-8')
    h = json.loads(original)
    zeile = h['daten']['kurzliste'][0]
    h['daten']['kurzliste'] = [dict(zeile, kurztext=f'R3 Zeile {i}') for i in range(min(5, anzahl))]
    h['daten']['weitere'] = max(0, anzahl - 5)  # Plan W9-A: maximal fuenf Kurzzeilen.
    h['erzeugt_um'] = f'2026-12-12T13:00:{anzahl:02d}+00:00'
    try:
        ce.json_schreiben(pfad, h)
        warte_auf(lambda: h['erzeugt_um'] in unescape(kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'ht_tafel')), 'R3 halte-Stand fehlt')
        html = unescape(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel'))
        assert html.count('class="ks-abhaken"') == min(5, anzahl)
        if anzahl > 5:
            assert f'weitere {anzahl - 5} · mehr' in html
            assert 'class="mehr"' in html
        else:
            assert 'class="mehr"' not in html
            assert 'weitere 0' not in html
    finally:
        ce.atomar(pfad, original)
        zeit_original = json.loads(original)['erzeugt_um']

        def zurueckgebaut():
            html = unescape(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel'))
            # Die Panel-Marke gehoert zu tafel.json; nur diese Unterquelle
            # belegt, dass Glance auch halte.json wieder eingelesen hat.
            zaehler = re.search(r'<div class="ks-tafel-zaehler"[^>]*>', html)
            return zaehler is not None and f'data-erzeugt="{zeit_original}"' in zaehler.group()
        warte_auf(zurueckgebaut, 'Halte-Rueckbau nicht gelesen')


def test_tafel_halte_ausfall_e15_echter_dom(glance):
    """R3: der echte E15-Pruefer erreicht Gruen am neuen nolese-Vertrag."""
    # Naechster Bestand test_konto_hinweis_bleibt_ohne_heuristische_handgriffe
    # prueft HTML, faehrt aber nicht Probe.ausfall_halte mit echtem Browser.
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: E15-Tafel-Ausfall braucht KS_COCKPIT_BROWSER')
    from playwright.sync_api import sync_playwright
    import importlib.util
    spec = importlib.util.spec_from_file_location('w9_e15', ROOT / 'tools/cockpit/pruefen_e15.py')
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    url, ziel = glance
    pfad = ziel / 'assets/daten/halte.json'
    original = pfad.read_bytes()
    tafel = (ziel / 'assets/daten/tafel.json').read_bytes()
    p = modul.Probe.__new__(modul.Probe)
    p.ziel, p.ce = ziel, ce
    p.speichern = lambda *args: None  # Nur Belegablage ersetzt, Pruefung echt.
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.goto(url + '/uebersicht#g2')
            # Z2 am echten Pruefer: alle Fixture-Stellungen plus separate Kurzliste,
            # nicht die generische Top-5-Projektion auf die ganze Kachel.
            page.locator('#p-ht_tafel .ks-schalter').first.wait_for(timeout=BUDGET*1000)
            huellen = {f.stem: json.loads(f.read_text(encoding='utf-8'))
                       for f in (ziel / 'assets/daten').glob('*.json') if f.stem != 'index'}
            abgleich = p.startseite_top5(page, huellen)['ht_tafel']
            assert abgleich['ok'], abgleich
            page.locator('#p-ht_tafel .ks-schalter td').first.evaluate("n=>n.textContent='falsch'")
            assert not p.startseite_top5(page, huellen)['ht_tafel']['ok']
            # Gleicher Lade-Weg wie Probe.laden, URL der isolierten Fixture.
            p.laden = lambda page: page.reload(wait_until='networkidle')
            r = p.ausfall_halte(page)
            assert r['ok']
            assert 'Zum Abhaken nicht lesbar' in r['tafel']['hinweis']
            # V7 Lauf27: nicht sieben fest, sondern die gesamte unabhaengige Quelle.
            assert page.locator('#p-ht_tafel .ks-schalter').count() == len(huellen['tafel']['daten']['stellungen'])
            assert page.locator('#p-ht_tafel').get_attribute('data-zustand') == 'ok'
            assert (ziel / 'assets/daten/tafel.json').read_bytes() == tafel
            assert json.loads(pfad.read_text(encoding='utf-8')) == json.loads(original)
        finally:
            br.close()


def test_tafel_fehlende_aufgabe_und_detail_lesend(glance):
    # Naechster Bestand test_probe_kopiert_echte_seite_port_und_assets_isoliert
    # faengt weder die 404-Anzeige noch die neue vollstaendige Detail-Seite.
    from html import unescape
    url, ziel = glance
    pfad = ziel / 'assets/daten/tafel.json'
    ablage = pfad.with_suffix('.probe')
    pfad.replace(ablage)  # Verschieben statt Loeschen, eigener tmp_path.
    try:
        warte_auf(lambda: 'Tafel-Lauf nicht eingerichtet · Aufgabe fehlt' in unescape(
            kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel')),
            'fehlende Aufgabe wird nicht angezeigt')
        panel = kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ht_tafel')
        assert 'ks-stellung' not in panel
        detail = unescape(http(url + '/api/pages/ht_tafel-detail/content/'))
        assert 'offene Tickets und Zustand unbekannt' in detail and 'geschlossene Tickets' in detail
        d = json.loads((ziel / 'assets/daten/halte.json').read_text(encoding='utf-8'))['daten']
        assert detail.count('python scripts/halte_tafel.py abhaken --ticket') == len(d['handgriffe']) + len(d['protokolle'])
        assert '--zeile' in detail and '--wortlaut "…"' in detail
        assert '<form' not in detail
    finally:
        ablage.replace(pfad)
        # E5/H2: Die gemeinsame Fixture erst mit wieder eingelesener Tafel freigeben;
        # der lesende Subrequest cached den Ausfall 1 s (glance.yml), auch nach Dateirueckbau.
        warte_auf(lambda: 'data-quelle="tafel"' in http(
            url + '/api/pages/ht_tafel-detail/content/'),
            'Tafel-Detail liest die wiederhergestellte Quelle nicht ein')


def test_tafel_detail_panel_identitaet_und_quellstand(glance):
    """W9-A: Detail-Zeilen behalten Panel-Vertrag und ihren eigenen halte-Stand."""
    # Naechster Bestand: test_tafel_fehlende_aufgabe_und_detail_lesend prueft
    # Inhalte, nicht data-id/Quellmetadaten fuer kachel_html und cockpit.js.
    from html import unescape
    from bs4 import BeautifulSoup
    url, ziel = glance
    huelle = json.loads((ziel / 'assets/daten/halte.json').read_text(encoding='utf-8'))
    seiten_html = http(url + '/api/pages/ht_tafel-detail/content/')
    html = unescape(kachel_html(seiten_html, 'ht_tafel'))
    panel = Seite(html).teile[0]
    assert panel['id'] == 'p-ht_tafel'
    assert panel['data-quelle'] == 'halte'  # Detail zeigt Zeilen, nicht Stellungen.
    assert panel['data-zustand'] == huelle['zustand']
    assert panel['data-erzeugt'] == huelle['erzeugt_um']
    assert panel['data-warn-ab-s'] == '900'  # Bestehender 15-Minuten-Zeilen-Takt.
    # W14 E2b: Stand/Alter genau einmal im gemeinsamen Kopf statt doppelt im Körper;
    # Quellidentität und voller Zeitstempel bleiben oben am Kopf und am Panel erhalten.
    kopf = BeautifulSoup(seiten_html, 'html.parser').select_one('.detail-kopf')
    assert kopf['data-erzeugt'] == huelle['erzeugt_um']
    assert kopf['data-quelle'] == panel['data-quelle']
    assert kopf['data-warn-ab-s'] == panel['data-warn-ab-s']
    assert kopf.select_one('.ds .ks-alter') is not None
    # E5: nur tafel hat als unabhängige Quelle ein eigenes Alter im Panel.
    alter = BeautifulSoup(html, 'html.parser').select('.ks-alter')
    assert len(alter) == 1
    assert alter[0].find_parent(attrs={'data-quelle': 'tafel'}) is not None
    assert huelle['erzeugt_um'] in html
    # E5 Audit: Wahl ist ein Protokollfeld, kein leeres Handgriff-Feld.
    # Gleiche Zeilenzahl und echte Inhalte; zusätzlich den Protokoll-Lückensatz sichern.
    def wahl_pruefen(inhalt, daten):
        rows = BeautifulSoup(inhalt, 'html.parser').select('#p-ht_tafel .dl-eintrag')
        assert len(rows) == len(daten['handgriffe']) + len(daten['protokolle'])
        for row, quelle in zip(rows, daten['handgriffe'] + daten['protokolle'], strict=True):
            titel = row.find('h3', string='Gewählt (vorläufig)')
            if int(row['data-pos']) < len(daten['handgriffe']):
                assert titel is None, row
            else:
                assert titel is not None, row
                assert titel.find_next_sibling('p').get_text(strip=True) == (
                    quelle.get('wahl') or 'Quelle liefert dazu nichts')
    wahl_pruefen(seiten_html, huelle['daten'])
    pfad = ziel / 'assets/daten/halte.json'
    original = pfad.read_text(encoding='utf-8')
    assert huelle['daten']['protokolle'], 'Fixture muss den Protokoll-Lückensatz prüfen'
    huelle['daten']['protokolle'][0]['wahl'] = ''
    try:
        ce.json_schreiben(pfad, huelle)
        warte_auf(lambda: 'Gewählt (vorläufig)</h3><p>Quelle liefert dazu nichts' in http(
            url + '/api/pages/ht_tafel-detail/content/'), 'Protokoll-Lückensatz fehlt')
        wahl_pruefen(http(url + '/api/pages/ht_tafel-detail/content/'), huelle['daten'])
    finally:
        ce.atomar(pfad, original)
        # Den gemeinsamen Cache erst nach Rückkehr des Originalfelds freigeben.
        vorher = json.loads(original)['daten']['protokolle'][0]['wahl']
        warte_auf(lambda: BeautifulSoup(http(url + '/api/pages/ht_tafel-detail/content/'),
            'html.parser').find('h3', string='Gewählt (vorläufig)').find_next_sibling(
                'p').get_text(strip=True) == vorher, 'Originalwahl nicht wieder eingelesen')


def test_tafel_browser_alterspille_und_getrennter_kopf(glance):
    # Naechster Bestand test_w8_alterspille_wird_live_gelb prueft nur Langfuse.
    # Fehler: tafel erbt 900 s statt 180 s oder frischt den Gesamtstand auf.
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Tafel-Uhrtest braucht KS_COCKPIT_BROWSER')
    from playwright.sync_api import sync_playwright
    url, ziel = glance
    pfad = ziel / 'assets/daten/tafel.json'
    original = pfad.read_text(encoding='utf-8')
    index = (ziel / 'assets/daten/index.json').read_bytes()
    h = json.loads(original)
    zeit = datetime.now(timezone.utc).isoformat()
    h['erzeugt_um'] = zeit
    try:
        ce.json_schreiben(pfad, h)
        warte_auf(lambda: zeit.replace('+', '&#43;') in kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'ht_tafel'), 'Tafel-Uhrstand fehlt')
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.add_init_script('''window.__clock=Date.now();Date.now=()=>window.__clock;
                  window.__takte=[];const interval=window.setInterval;
                  window.setInterval=(fn,ms,...a)=>{if(ms===60000){window.__takte.push(()=>fn(...a));return ms;}return interval(fn,ms,...a);};''')
                page.goto(url + '/uebersicht#g2')
                page.locator('#p-ht_tafel .ks-schalter').first.wait_for(timeout=BUDGET*1000)
                kopf = page.locator('.ks-sammler').get_attribute('data-sammler')
                assert kopf == json.loads(index)['sammler_lauf_um']
                stand = datetime.fromisoformat(zeit).timestamp() * 1000
                for sekunden, warn in [(179, False), (180, True)]:
                    page.evaluate('(t)=>{window.__clock=t;window.__takte.forEach(fn=>fn());}', stand+sekunden*1000)
                    assert page.locator('#p-ht_tafel .ds').first.evaluate('(n)=>n.classList.contains("warn")') is warn
                    assert page.locator('.ks-sammler').get_attribute('data-sammler') == kopf
                # V7 Lauf27: inklusive der auf main ergaenzten Stellung vertretung.
                assert page.locator('#p-ht_tafel .ks-schalter').count() == len(h['daten']['stellungen'])
            finally:
                br.close()
        assert (ziel / 'assets/daten/index.json').read_bytes() == index
    finally:
        ce.atomar(pfad, original)


def test_halte_grundstellung_gegen_bestandskonstanten(monkeypatch):
    """Konstanten lesen ohne Import-/Netz-Nebenwirkungen des Bestandsskripts."""
    baum = ast.parse((ROOT / "scripts/halte_tafel.py").read_text(encoding="utf-8"))
    namen = {"SCHLUESSEL", "FESTE_SCHLUESSEL", "GRUND_STELLUNG"}
    konstanten = {node.targets[0].id: ast.literal_eval(node.value)
                 for node in baum.body if isinstance(node, ast.Assign)
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in namen}
    import cockpit_quellen as cq
    monkeypatch.setattr(cq, "aufruf", lambda args: "Offen in der Abhak-Ansicht: 0\n")
    assert cq.halte()["grundstellung"] == {
        "schalter": list(konstanten["SCHLUESSEL"]),
        "fest_an": list(konstanten["FESTE_SCHLUESSEL"]),
        "stellung": konstanten["GRUND_STELLUNG"],
    }
    template = teile(config_lesen())[0]["template"]
    # W9-A: feste Halte kommen jetzt aus derselben live-Tafel wie Stellungen.
    assert '.JSON.Array "daten.fest_an"' in template
    assert "kontowechsel" not in template


def test_z5_python_ohne_system_schreibaufrufe():
    """P-Z5(b): Aufrufmuster separat vom Browser prüfen, keine Wortverbote."""
    muster = (
        r"\bgh[\s\"',]+issue[\s\"',]+(?:comment|edit|close|create|label)\b",
        r"\bgh[\s\"',]+api[^\n]*(?:-X|--method)[\s\"',]+(?:POST|PUT|PATCH|DELETE)\b",
        r"(?:urlopen|Request|requests\.(?:post|put|patch|delete))\([^\n]*(?:data\s*=|method\s*=\s*['\"](?:POST|PUT|PATCH|DELETE))",
    )
    for name in ("cockpit_erzeuger.py", "cockpit_quellen.py", "cockpit_leitstand.py", "cockpit_review_bot.py"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        for pattern in muster:
            assert not re.search(pattern, text, re.I), (name, pattern)


def test_probe_kopiert_echte_seite_port_und_assets_isoliert(tmp_path):
    ce.vorlagen_kopieren(tmp_path, VORLAGE, 8081)
    text = (tmp_path / "glance/glance.yml").read_text(encoding="utf-8")
    assert "@@" not in text and "8080" not in text
    cfg = yaml.safe_load(text)
    assert cfg["server"]["port"] == 8081
    assert cfg["server"]["assets-path"] == (tmp_path / "assets").resolve().as_posix()
    for name in ("cockpit.js", "cockpit.css"):
        assert (tmp_path / "assets" / name).read_bytes() == (VORLAGE / "assets" / name).read_bytes()


@pytest.fixture
def e5b_seite(tmp_path, monkeypatch, e5b_quellen, e5b_limits):
    # Fehler vor RED: alle drei W13-Kacheln fehlen in der gerenderten Seite.
    # Nachbarn: ke_*-Tests pruefen weder Realkosten noch Limits (andere Quelle).
    from copy import deepcopy
    import cockpit_realkosten as rk
    import cockpit_realkosten_quelle as rq
    lauf, c, u, _ = e5b_quellen
    # Auch e5b_quellen ersetzt _kommando. Limits braucht den echten Helfer;
    # seine eigene Fixture ersetzt die Prozessgrenze vor jedem Lesen.
    monkeypatch.setattr('cockpit_orca_limits._kommando', _e5b_limits_kommando)
    liste = {'abos': [dict(anbieter='Claude', bezeichnung=k, betrag=137, ab=None, bis=None)
                     for k in ('A', 'B', 'C')] + [dict(anbieter=a, bezeichnung=a, betrag=b,
                     ab=None, bis=None) for a, b in [('Agy', 17), ('opencode-go', 29), ('Command Code', 7)]],
             'aufladungen': [], 'aufladbar': ['Command Code'], 'kurs': None,
             'journal': [{'zeit': '2026-12-21T04:24:00+01:00'}]}
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    for tag in c['tage']:
        c['tage'][tag] = {'claude-opus-5-6': {'usd': 29044.67 / 30, 'tokens': 100}}
    with glance_starten(tmp_path / 'e5b', True) as (url, ziel):
        def render(*, limits_aus=False, preis_aus=False, lf_aus=False, reset=False, rohtext=False, maengel=False,
                   vorbereiten=None, sammler_aus=False, langfuse_status=None, langfuse_fehlt=False,
                   limits_altdaten=False, limits_schema=1):
            cc, uu = deepcopy(c), deepcopy(u)
            if lf_aus:
                uu.update(lesbar=False, hinweis='Quelle nicht lesbar: übrige Anbieter', tage={}, heute={})
            if vorbereiten is not None:
                vorbereiten(liste, cc, uu)
            monkeypatch.setattr(rq.cv, 'lesen', lambda **kw: deepcopy(cc))
            monkeypatch.setattr(rq.nv, 'lesen', lambda **kw: deepcopy(uu))
            if preis_aus:
                def kaputt():
                    raise rk.QuelleNichtLesbar('Fixture')
                monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', kaputt)
            else:
                monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
            # Drei erfundene Konten passend zu den drei Claude-Abos gelten
            # nur fuer diese Quelle, nie fuer die nachfolgende Limit-Antwort.
            with monkeypatch.context() as konten_patch:
                konten_patch.setattr('cockpit_orca_limits._kommando', lambda **kw: json.dumps({
                    'result': {'rateLimits': {}, 'claude': {'accounts': [
                        {'id': 'fixture-a'}, {'id': 'fixture-b'}, {'id': 'fixture-c'}]}}}))
                r = lauf()
            if maengel:
                w = r['verhaeltnisse']['opencode-go']
                gruende = ['Indiz auffällig 18.–20.12.', 'ohne Preis: opencode-go/x, opencode-go/y']
                w.update(wert=None, gruende=gruende, pillen=[gruende[-1]],
                         text='noch nicht belastbar, ' + ', '.join(gruende))
                r['kacheln'] = rq.kacheln(r)
            _, _, limits_lesen, _ = e5b_limits
            l = limits_lesen(daten={'version': 2, 'series': {}}) if limits_aus else limits_lesen()
            if reset:
                # Echter Leser, Reset vergangen, kein Template-Ersatz fuer unbekannt.
                l = limits_lesen(jetzt=datetime.fromisoformat('2027-01-21T12:00:00+01:00'))
            if rohtext:
                r['preisliste']['kosten']['gruende'].append('<img src=x onerror=alert(1)>')
                # Projektion wird im Leser erzeugt; dieselbe Funktion nach Fixture-Aenderung.
                r['kacheln'] = rq.kacheln(r)
            zeit = datetime.now(timezone.utc).isoformat()
            if langfuse_fehlt:
                (ziel / 'assets/daten/langfuse.json').rename(ziel / 'langfuse-fixture.json')
            if langfuse_status is not None:
                ce.json_schreiben(ziel / 'assets/daten/langfuse.json', dict(schema=1, quelle='langfuse',
                    erzeugt_um=zeit, **langfuse_status))
            for name, obj in [('realkosten', r), ('limits', l)]:
                ce.json_schreiben(ziel / 'assets/daten' / (name + '.json'),
                    dict(schema=limits_schema if name == 'limits' else 1, quelle=name,
                         zustand='ausgefallen' if sammler_aus or (limits_altdaten and name == 'limits') else 'ok',
                         fehler={'art': 'exit', 'text': 'Fixture-Sammlerfehler <kaputt>'}
                         if sammler_aus or (limits_altdaten and name == 'limits') else None,
                         erzeugt_um=zeit, daten=None if sammler_aus else obj))
            # Jeder Inhalt hat ein eigenes Merkmal; keine feste Synchronisationswartezeit.
            from bs4 import BeautifulSoup
            def geladen():
                html = http(url + '/api/pages/uebersicht/content/')
                dom = BeautifulSoup(html, 'html.parser')
                k = dom.select_one('#p-rk_zahlt')
                l = dom.select_one('#p-rk_voll')
                # W13 E5j: ungueltiges Schema hat absichtlich keinen vertrauten
                # Stand; auf den Fehlerzustand warten, nicht auf einen verbotenen Zeitstempel.
                def aktuell(ident):
                    panel = dom.select_one('#p-' + ident)
                    if panel is None:
                        return False
                    if ident == 'rk_voll' and limits_schema != 1:
                        return (panel.get('data-zustand') == 'ausgefallen'
                                and not panel.has_attr('data-erzeugt'))
                    return panel.get('data-erzeugt') == zeit
                return dom if k and l and all(aktuell(ident)
                    for ident in (*RK_IDS, 'ke_woche', 'ke_modelle', *(() if langfuse_fehlt else ('lf0',)))) else None
            dom = warte_auf(geladen, 'W13-Kacheln fehlen') if any(
                w['options']['teil'] == 'rk_zahlt' for w in teile(config_lesen())) else BeautifulSoup(
                    http(url + '/api/pages/uebersicht/content/'), 'html.parser')
            stand.update(zeit=zeit, schema=limits_schema)
            return dom, r, l

        # W13 E6: Detailseiten desselben Laufs lesen; fehlende Seite sofort rot statt Zeitgrenze.
        stand = {}
        def seite(ident):
            from bs4 import BeautifulSoup
            slugs = [p.get('slug') for p in config_lesen()['pages']]
            assert ident + '-detail' in slugs, 'Detailseite fehlt: ' + ident + '-detail'
            def geladen():
                dom = BeautifulSoup(http(url + '/api/pages/' + ident + '-detail/content/'), 'html.parser')
                kopf = dom.select_one('.detail-kopf')
                if kopf is None:
                    return None
                if ident == 'rk_voll' and stand['schema'] != 1:
                    return dom
                return dom if kopf.get('data-erzeugt') == stand['zeit'] else None
            return warte_auf(geladen, 'Detailseite ohne aktuellen Stand: ' + ident)
        render.seite, render.url, render.ziel = seite, url, ziel
        yield render


# W13 E5d notwendigkeit: muss. Beruehrte Dateien/Abhaengigkeiten:
# cockpit_realkosten_quelle -> cockpit_erzeuger-Schema -> glance.yml -> CSS/JS;
# nichtclaude_verbrauch -> Tagesablage; pruefen_e15 -> beide Quellhuellen.
# Tests: diese Datei, test_cockpit_nichtclaude_verbrauch/test_cockpit_pruefen.
# Weitere Aenderungsstellen: leer. RED: fehlend als Preisfehler, Wochen-Teilsumme,
# falsche Restmodelle/Null, fehlender lf0-Status, leerer Kopf, unbekannter Anbieter.

@pytest.mark.parametrize('modus', ['ausgefallen', 'schema', 'unlesbar'])
def test_e5i_limits_details_nur_wenn_ok(e5b_seite, modus):
    # RED: isolierter Limits-Ausfall zeigt Altdaten statt Fehler im Fenster.
    # Nachbar: test_e5h_fenster_bei_ausfall_mit_grund hat keine Altdaten.
    _, _, limits = e5b_seite()  # W13 E6: Fenster -> Detailseite.
    details = limits['kachel']['details']
    gesund = e5b_seite.seite('rk_bringt').select_one('#p-rk_bringt').get_text()
    # W13 E6b: Konto/letzte Woche nicht wiederholen; Zusatzbeleg bleibt separat.
    assert details
    for z in details:
        beleg = z.split(': ', 1)[1]
        assert beleg.removesuffix(' · danach nicht gemessen') in gesund
        if beleg.endswith(' · danach nicht gemessen'):
            assert 'danach nicht gemessen' in gesund
    dom, _, _ = e5b_seite(limits_altdaten=modus == 'ausgefallen',
                         limits_schema=2 if modus == 'schema' else 1,
                         limits_aus=modus == 'unlesbar')
    fenster = e5b_seite.seite('rk_bringt').select_one('#p-rk_bringt')
    text = fenster.get_text(' ', strip=True)
    assert 'Quelle nicht lesbar: Limits' in text
    assert 'Stand' in text
    if modus == 'ausgefallen':
        assert 'exit' in text and 'Fixture-Sammlerfehler <kaputt>' in text
    assert all(z not in text for z in details)
    assert not fenster.select('kaputt')
    dom, _, _ = e5b_seite()
    for ident in ('ke_woche', 'ke_modelle'):
        assert all(p.get_text(strip=True) for p in e5b_seite.seite(ident).select('.nolese'))
    assert all(p.get_text(strip=True) for p in dom.select('#m-lf0 .nolese'))


@pytest.mark.parametrize('teil', ['claude', 'uebrige'])
def test_e5h_modelle_keine_teilsumme(e5b_seite, teil):
    # RED: Modell-Teilsumme und Fenster verschweigen einen fehlenden Wochentag.
    # Naechster: test_e5d_uebrige_teilsumme_gesperrt (nur Wochen-Kachel).
    def luecke(liste, c, u):
        quelle = c if teil == 'claude' else u
        del quelle['tage'][max(quelle['tage'])]
    dom, daten, _ = e5b_seite(vorbereiten=luecke)
    grund = 'Orca-Tag fehlt' if teil == 'claude' else 'Tage der übrigen Anbieter fehlen'
    modelle = daten['modelle']
    for modell, wert in modelle.items():
        betroffen = (wert['anbieter'] == 'Claude') == (teil == 'claude')
        if betroffen:
            assert wert['usd'] is None and wert['anteil'] is None
            zeile = next(z for z in daten['kacheln']['ke_modelle']['fenster_modelle']
                         if z['name'].startswith(modell + ' · '))
            assert grund in zeile['wert'] and '$' not in zeile['wert'] and '%' not in zeile['wert']
            fensterzeile = next(z for z in e5b_seite.seite('ke_modelle').select('.detail-liste .dl-eintrag')
                               if z.select_one('.dl-name').get_text() == modell)
            wert_text = fensterzeile.select_one('summary .dl-wert').get_text()
            assert grund in wert_text and '$' not in wert_text
        else:
            assert wert['usd'] is not None
    if teil == 'claude':
        assert daten['kacheln']['ke_modelle']['segmente'] == []
    for ident in ('ke_modelle', 'ke_woche', 'lf0'):
        # W13 E6: zweite Ansicht ist die Detailseite; lf0 behaelt sein Fenster.
        ansicht = (dom.select_one('#m-lf0') if ident == 'lf0' else
                   e5b_seite.seite(ident).select_one('#p-' + ident))
        for knoten in (dom.select_one('#p-' + ident), ansicht):
            text = knoten.get_text(' ', strip=True)
            assert grund in text and '20.12.' in text
    assert grund in daten['kacheln']['ke_modelle']['grund']


def test_e5h_fenster_bei_ausfall_mit_grund(e5b_seite):
    # RED: Detailfenster haben bei ausgefallener Huelle keine Fehlerwarnung.
    # Naechster: test_e5c_ausfallgrund_sichtbar (nur Kachel).
    dom, _, _ = e5b_seite(sammler_aus=True)
    for ident in (*RK_IDS, 'ke_woche', 'ke_modelle', 'lf0'):
        # W13 E6: Fenster -> Detailseite; lf0 behaelt sein Fenster.
        fenster = (dom.select_one('#m-lf0') if ident == 'lf0' else
                   e5b_seite.seite(ident).select_one('#p-' + ident))
        text = fenster.get_text(' ', strip=True)
        assert 'Quelle ausgefallen' in text and 'exit' in text
        assert 'Fixture-Sammlerfehler <kaputt>' in text and 'Stand' in text
        assert not fenster.select('kaputt')


def test_e5e_lf0_ohne_langfuse_datei(e5b_seite):
    # RED: Fehlende optionale Langfuse-Datei verwirft die ganze Orca-Kachel.
    # Naechster: test_e5d_lf0_ohne_preis_und_langfuse_stand (Fehler-Huelle vorhanden).
    dom, _, _ = e5b_seite(langfuse_fehlt=True)
    panel = dom.select_one('#p-lf0')
    assert panel is not None
    assert '40,00 $' in panel.get_text()
    status = panel.select_one('.ks-langfuse-status')
    # W13 E5e: der vorhandene Transporthinweis nennt den konkreten HTTP-Grund.
    assert status is not None and 'Langfuse-Quelle ausgefallen' in status.get_text()
    assert 'HTTP 404' in status.get_text()


def test_e5d_fehlend_ist_nicht_ohne_preis(e5b_seite):
    # Naechster: test_e5c_langfuse_ausfall_claude_bleibt; kein Verbot falscher Preisgruende.
    from datetime import timedelta
    def gestern(liste, c, u):
        c['stand'] = '2026-12-20T23:00:00+01:00'
        del c['tage'][max(c['tage']) - timedelta(days=3)]
    dom, _, _ = e5b_seite(vorbereiten=gestern)
    for ident in ('ke_woche', 'lf0'):
        text = dom.select_one('#p-' + ident).get_text(' ', strip=True)
        assert 'ohne Preis' not in text
        assert 'Orca-Tag fehlt' in text and 'heute noch nicht gezählt' in text
    assert 'ohne Preis' not in e5b_seite.seite('ke_woche').select_one('#p-ke_woche').get_text()
    dom, _, _ = e5b_seite(lf_aus=True)
    assert 'übrige ohne Preis' not in e5b_seite.seite('ke_woche').select_one('#p-ke_woche').get_text()


def test_e5d_uebrige_teilsumme_gesperrt(e5b_seite):
    # Naechster: test_e5a2_fehlender_tag_uebrige_sperrt_summe; dort keine Anzeige der Teilzahl.
    from datetime import timedelta
    for anzahl in (1, 7):
        def luecke(liste, c, u):
            bis = max(u['tage'])
            for n in range(anzahl):
                u['tage'].pop(bis - timedelta(days=n))
        dom, _, _ = e5b_seite(vorbereiten=luecke)
        row = next(r for r in dom.select('#p-ke_woche .ks-lf-werte li')
                   if 'davon übrige' in r.get_text())
        wert = row.select_one('b').get_text()
        assert 'noch nicht belastbar' in wert and 'fehlen' in wert
        assert '$' not in wert


def test_e5d_weitere_modelle_nie_null(e5b_seite):
    # Naechster: test_e5c_modelle_anteile_nur_claude; prueft weder Restzahl noch Rundung.
    def modelle(liste, c, u):
        for tag in c['tage']:
            c['tage'][tag] = {f'claude-m{i}': dict(usd=1., tokens=100) for i in range(3)}
        for tag in u['tage']:
            u['tage'][tag] = {'agy/x': dict(usd=None, tokens=100, ohne_preis=1, anbieter='Agy')}
    dom, _, _ = e5b_seite(vorbereiten=modelle)
    assert 'weitere Modelle' not in dom.select_one('#p-ke_modelle').get_text()
    assert sum(int(s['data-anteil']) for s in dom.select('#p-ke_modelle .donut [data-anteil]')) == 100
    def vier(liste, c, u):
        modelle(liste, c, u)
        for tag in c['tage']:
            c['tage'][tag]['claude-m3'] = dict(usd=1., tokens=100)
    dom, _, _ = e5b_seite(vorbereiten=vier)
    row = next(r for r in dom.select('#p-ke_modelle .ks-lf-werte li') if 'weitere Modelle' in r.get_text())
    assert '1 Modell · Details' in row.get_text() and '0,00 $' not in row.get_text()


def test_e5d_lf0_ohne_preis_und_langfuse_stand(e5b_seite):
    # Naechster: test_e5c_lf0_heute_und_sieben_tage; ohne-Preis/zweite Quelle fehlten.
    dom, _, _ = e5b_seite(vorbereiten=e5c_beispiel4)
    for ident in ('p-lf0', 'm-lf0'):
        assert 'ohne Preis' in dom.select_one('#' + ident).get_text()
    assert dom.select_one('#p-lf0 .ks-langfuse-status') is not None
    # Die vom echten Template gelesene Zweitquelle ist konfiguriert.
    w = next(w for w in teile(config_lesen()) if w['options']['teil'] == 'lf0')
    assert w['subrequests']['langfuse']['url'].endswith('/langfuse.json')
    for status, erwartet in (
        (dict(zustand='ok', fehler=None, daten=dict(angeschlossen=False)), 'Handgriff bei Hans'),
        (dict(zustand='ausgefallen', fehler=dict(art='exit', text='Fixture LF-Ausfall'), daten=None), 'Fixture LF-Ausfall'),
        (dict(zustand='ok', fehler=None, daten=dict(angeschlossen=True, datenstand='2026-12-21T00:00:00Z',
             alter_s=900, veraltet=True)), 'Langfuse Datenalter')):
        dom, _, _ = e5b_seite(langfuse_status=status)
        stand = dom.select_one('#p-lf0 .ks-langfuse-status')
        assert erwartet in stand.get_text()
        assert '40,00 $' in dom.select_one('#p-lf0').get_text()
        if erwartet == 'Handgriff bei Hans':
            assert 'LANGFUSE_BASE_URL' in stand.get_text() and 'LANGFUSE_SECRET_KEY' in stand.get_text()
        if erwartet == 'Langfuse Datenalter':
            assert stand.select_one('.pill.warn .ks-laufalter')['data-warn-ab-s'] == '900'


def test_e5d_bereichskopf_satz_und_pille(ke_browser):
    # Naechster: test_ke_bereichskopf_wochenwert_ohne_ampel; Satz und Geometrie fehlten.
    page, _ = ke_browser
    page.set_viewport_size(dict(width=1600, height=1000))
    summary = page.locator('#g7 > summary')
    assert re.fullmatch(r'Claude lokal gezählt: [\d.,]+ \$ · [−+][\d,]+ % zur Vorwoche',
                        summary.locator('.satz').text_content())
    assert summary.locator('.kz .rk-wochenpille').count() == 1
    assert summary.locator('.rk-wochenpille').evaluate('n=>n.clientWidth>=n.scrollWidth')
    assert summary.locator('.kz span').first.evaluate('n=>n.clientWidth>=n.scrollWidth')
    for ident in ('ke_woche', 'ke_modelle'):
        assert page.locator('#p-' + ident + ' .rk-quellpille').evaluate(
            'n=>getComputedStyle(n).alignSelf!=="stretch" && n.scrollWidth<=n.clientWidth')


def test_e5d_neuer_anbieter_in_bringt(e5b_seite):
    # Naechster: test_e5c_zahlt_cent_und_kein_abo; kein neuer Listen-Anbieter/Doppelgrund.
    def neu(liste, c, u):
        liste['abos'].append(dict(anbieter='Neu', bezeichnung='Neu', betrag=15, ab=None, bis=None))
        for a in liste['abos']:
            if a['anbieter'] == 'Agy':
                a['bis'] = '2026-10-31'
    dom, _, _ = e5b_seite(vorbereiten=neu)
    rows = dom.select('#p-rk_bringt .rk-zeilen li')
    row = next((r for r in rows if r.select_one('.lw-l').get_text() == 'Neu'), None)
    assert row is not None and 'Gegenwert nicht zuordenbar' in row.get_text()
    # W13 E5d: 30 abgeschlossene Tage / mittlerer Kalendermonat, kein Monatspauschalpreis.
    assert '14,79 €' in row.get_text()
    fenster = e5b_seite.seite('rk_bringt').select_one('#p-rk_bringt').get_text()
    assert 'Neu' in fenster and 'Gegenwert nicht zuordenbar' in fenster and '14,79 €' in fenster
    agy = next(r for r in rows if r.select_one('.lw-l').get_text() == 'Agy')
    assert agy.get_text().count('kein aktives Abo') == 1


# W13 E5c notwendigkeit: muss. Abhaengigkeiten vor Aenderung:
# Quellen-Projektion -> SCHEMATA -> Glance lf-zahlen -> JS Bereichskopf -> E15;
# Limits-Projektion -> rk_voll/Tatsache; weitere Schreibstellen: leer.
# RED-Fehler je neuem Test: Cent/kein Abo; verdeckter HTTP-200-Ausfall;
# widerspruechlicher Voll-Status; verschluckte Fremdanbieter-Anmeldung;
# Langfuse-Woche statt Orca; gemischte Modellanteile; falscher Heute/Woche-Wert;
# Langfuse-Ausfall loescht Claude; fehlender lf1-Cache-Hinweis.

def test_e5c_zahlt_cent_und_kein_abo(e5b_seite):
    # Naechster: test_e5b_zahlt_beispiel1; dort nur ganze Euro/aktive Abos.
    def cent(liste, c, u):
        liste['aufladungen'] = [dict(anbieter='Command Code', datum='2026-12-15', betrag=12.5)]
    dom, _, _ = e5b_seite(vorbereiten=cent)
    assert dom.select_one('#p-rk_zahlt .rk-kopf b').get_text(strip=True) == '476,50 €'
    def leer(liste, c, u):
        for abo in liste['abos']:
            abo['bis'] = '2026-10-31'
        liste['aufladungen'] = []
    dom, _, _ = e5b_seite(vorbereiten=leer)
    kopf = dom.select_one('#p-rk_zahlt .rk-kopf')
    assert kopf.get_text(strip=True) == 'kein aktives Abo'
    assert not kopf.select('small')
    for row in dom.select_one('#p-rk_bringt .rk-zeilen').select('li'):
        if row.select_one('.lw-l').get_text() != 'ChatGPT/Codex':
            assert row.select_one('b').get_text() == 'kein aktives Abo'  # nie ein fehlender Tarif erfunden.


def test_e5c_ausfallgrund_sichtbar(e5b_seite):
    # Naechster: test_e5b_ausfall_limits_nur_eigene_kachel; HTTP-200-Sammlerhuelle neu.
    dom, _, _ = e5b_seite(sammler_aus=True)
    for ident in (*RK_IDS, 'ke_woche', 'ke_modelle', 'lf0'):
        text = dom.select_one('#p-' + ident).get_text(' ', strip=True)
        assert 'exit' in text and 'Fixture-Sammlerfehler <kaputt>' in text, ident
    assert 'Fixture-Sammlerfehler <kaputt>' in dom.select_one('#p-rk_bringt .rk-tatsache').get_text()
    assert not dom.select('kaputt')


def test_e5c_voll_status_widerspruchsfrei(e5b_seite, e5b_limits):
    # Naechster: test_e5b_voll_konten_und_anbieter; live voll ohne seit-Zeit und Messluecke neu.
    from test_cockpit_orca_limits import punkt
    roh, _, _, _ = e5b_limits
    for key, row in roh['series'].items():
        if '|936dce7b-anonym|' in key:
            row['points'] = [punkt('12-10T01:00', 60, '12-17T08:00'),
                             punkt('12-21T01:30', 80, '12-24T08:00')]
        if '|default|' in key and '|claude|' in key:
            row['points'] = []
    dom, _, _ = e5b_seite()
    konto = dom.select('#p-rk_voll .rk-konto')[0].get_text(' ', strip=True)
    assert '100 %' in konto and 'voll, seit wann unbekannt' in konto
    tatsache = dom.select('#p-rk_bringt .rk-tatsache .rk-zeilen li')[0].get_text()
    assert 'nicht bis zum Ende gemessen' in tatsache and 'nicht ausgeschöpft' not in tatsache


def test_e5c_anmeldung_uebrige_anbieter(e5b_seite, e5b_limits):
    # Naechster: test_e5b_voll_konten_und_anbieter; abgelaufene Anmeldung nur Claude.
    _, antwort, _, _ = e5b_limits
    for name in ('codex', 'opencodeGo', 'antigravity'):
        antwort['result']['rateLimits'][name].update(status='error', error='Sign in again to use this account.')
    dom, _, _ = e5b_seite()
    rows = dom.select('#p-rk_voll .rk-zeilen li')
    assert len(rows) == 5
    for row in rows[:-1]:
        assert 'Anmeldung abgelaufen' in [p.get_text() for p in row.select('.pill')]


def e5c_beispiel4(liste, c, u):
    # W13 Beispiel 4, unabhaengige Betrags-Fixture fuer die umgestellten Kacheln.
    for tag in sorted(c['tage'])[-7:]:
        c['tage'][tag] = {m: dict(usd=usd / 7, tokens=100) for m, usd in (
            ('claude-opus-5-6', 6314.64), ('claude-sonnet-5-6', 1629.67), ('claude-haiku-5-5', 9.72))}
    u['tage'][max(u['tage'])]['agy/gemini-neu'] = dict(usd=None, tokens=100, ohne_preis=1, anbieter='Agy')
    u['stand'] = '2026-12-21T04:20:00+00:00'


def test_e5c_woche_erfasst_und_claude(e5b_seite):
    # Naechster: test_lf0_und_ke_woche_gleiche_summe; nur Gleichheit, nicht Orca-Quelle.
    dom, r, _ = e5b_seite(vorbereiten=e5c_beispiel4)
    k = dom.select_one('#p-ke_woche')
    assert '7.954,03 $' in k.get_text() and '8.585 $' in k.get_text()
    import cockpit_realkosten_quelle as rq
    text = k.get_text(' ', strip=True)
    assert rq.deutsch(r['woche']['claude_usd'], 2) + ' $' in text
    assert rq.deutsch(r['woche']['erfasst_usd']) + ' $' in text and 'erfasst' in text
    assert 'nicht belastbar' in text and r['woche']['pille'] in text
    assert len(k.select('.ks-lf-werte > li')) in (6, 7)
    assert k.get('data-quelle') == 'realkosten'
    assert 'nur Claude, lokal gezählt (Ortszeit)' in text
    # Fehlender Ortszeit-Tag: weder Nullpunkt noch verbindende Linie ueber die Luecke.
    from datetime import timedelta
    fehlt = {}
    def luecke(liste, c, u):
        tag = max(c['tage']) - timedelta(days=3)
        fehlt['tag'] = tag.isoformat()
        del c['tage'][tag]
    dom, _, _ = e5b_seite(vorbereiten=luecke)
    kurve = dom.select_one('#p-ke_woche .verlauf')
    assert not kurve.select('[data-tag="' + fehlt['tag'] + '"]')
    assert len(kurve.select('[data-tag]')) == 13
    assert kurve.select_one('path')['d'].count('M ') == 2


def test_e5c_modelle_anteile_nur_claude(e5b_seite):
    # Naechster: test_ke_modelle_kreis_zeigt_kostenanteile; dort gemischte Langfuse-Anteile.
    dom, r, _ = e5b_seite(vorbereiten=e5c_beispiel4)
    k = dom.select_one('#p-ke_modelle')
    assert '6.314,64 $' in k.get_text()
    assert 'Anteile nur unter Claude' in k.get_text()
    assert k.get('data-quelle') == 'realkosten'
    segmente = k.select('.donut [data-anteil]')
    assert segmente and all('claude-' in s.get_text() for s in segmente)
    fenster = e5b_seite.seite('ke_modelle').select_one('#p-ke_modelle').get_text(' ', strip=True)
    for m, w in r['modelle'].items():
        assert m in fenster and w['anbieter'] in fenster
        if w['usd'] is None:
            assert 'ohne Preis' in fenster


def test_e5c_lf0_heute_und_sieben_tage(e5b_seite):
    # Naechster: test_lf0_und_ke_woche_gleiche_summe; heute/Orca-Scan nicht geprueft.
    import cockpit_realkosten_quelle as rq
    dom, r, _ = e5b_seite(vorbereiten=e5c_beispiel4)
    k = dom.select_one('#p-lf0')
    assert '7.954,03 $' in k.get_text() and '40,00 $' in k.get_text()
    text = k.get_text(' ', strip=True)
    for s in (r['woche'], r['woche']['heute']):
        assert rq.deutsch(s['claude_usd'], 2) + ' $' in text
        assert rq.deutsch(s['erfasst_usd']) + ' $' in text
    assert 'heute bisher' in text and 'Orca-Scan' in text and r['claude']['stand'] in text
    assert 'Verbrauchsstand 2026-12-21T04:20:00+00:00' in text
    assert k.get('data-quelle') == 'realkosten'


def test_e5c_langfuse_ausfall_claude_bleibt(e5b_seite):
    # Naechster: test_e5b_ausfall_preisliste_und_langfuse; prueft nur rk_bringt.
    import cockpit_realkosten_quelle as rq
    dom, r, _ = e5b_seite(lf_aus=True)
    for ident in ('ke_woche', 'ke_modelle', 'lf0'):
        text = dom.select_one('#p-' + ident).get_text(' ', strip=True)
        assert 'noch nicht belastbar' in text and 'Quelle nicht lesbar: übrige Anbieter' in text
        if ident != 'ke_modelle':
            assert rq.deutsch(r['woche']['claude_usd'], 2) + ' $' in text
        else:
            assert 'claude-opus-5-6' in text
    def orca_aus(liste, c, u):
        c.update(lesbar=False, hinweis='Quelle nicht lesbar: Claude-Verbrauch',
                 stand=None, tage={}, heute={}, fehlende_tage=[])
    dom, _, _ = e5b_seite(vorbereiten=orca_aus)
    for ident in ('ke_woche', 'ke_modelle', 'lf0'):
        assert 'Quelle nicht lesbar: Claude-Verbrauch' in dom.select_one('#p-' + ident).get_text()


def test_e5c_lf1_hinweis(e5b_seite):
    # Naechster: test_ke_dollar_kacheln_tragen_fusshinweis; lf1-Cache-Ausnahme neu.
    dom, _, _ = e5b_seite()
    assert 'Langfuse-Preis, Claude-Cache zu 5 Minuten gerechnet' in dom.select_one('#p-lf1').get_text()
    from tools.cockpit.pruefen_e15 import TEILZAHL as pruefer_teile, HINWEISFENSTER
    # W13 E6: acht Fenster sind Seiten, es bleiben lf0, lf1 und lf3.
    assert pruefer_teile == TEILZAHL == 61 and HINWEISFENSTER == 3
    ausnahmen = json.loads((VORLAGE / 'vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert set(RK_IDS) | {'ke_woche', 'ke_modelle', 'lf0'} <= {a['kachel'] for a in ausnahmen}


# E5b2 notwendigkeit: muss. Render-Regressionen gegen W13/E1; keine E7-Abnahme.
# Vor RED: Kopf wiederholt Messdatum/Status; Gruende/Fenster mehrfach;
# feste Stichtage in saetze; Balken ohne farbige Anbieter-Legende.
# Naechster: test_e5b_voll_konten_und_anbieter; nur neu: kurzer Kopf,
# Alters-Pille erst nach einem Tag und kompakte letzte-Woche-Zeile.
def test_e5b2_konto_kopf_kurz(e5b_seite):
    dom, _, _ = e5b_seite()
    konten = dom.select('#p-rk_voll .rk-konto')
    assert len(konten) == 3
    for konto in konten:
        kopf = konto.select_one('.rk-kontokopf')
        assert re.fullmatch(r'\d+(?:[,.]\d+)? %', kopf.select('b')[-1].get_text(strip=True))
        assert 'danach nicht gemessen' not in konto.get_text()
        assert len(konto.select('.rk-letzte [data-breite]')) == 1
        info = konto.select(':scope > .ds')
        assert len(info) == 3  # voll/noch nicht voll, Reset+Stand, letzte volle Woche.
        assert 'Reset ' in info[1].get_text() and ' · Stand ' in info[1].get_text()
    assert 'letzter Messpunkt' in konten[1].get_text()
    assert not any('Stand vom' in p.get_text() for p in konten[0].select('.pill'))
    assert any('Stand vom' in p.get_text() for p in konten[1].select('.pill'))
    assert 'Anmeldung abgelaufen' in konten[1].get_text()
    command = next(n for n in dom.select('#p-rk_voll .rk-zeilen li') if 'Command Code' in n.get_text())
    assert 'Reset unbekannt' not in command.get_text()


# Naechster: test_e5b_bringt_verhaeltnis_und_gruende; nur neu: Mehrfachgruende,
# gemeinsames Fenster und Modelllisten nur in Details, gesperrter Gegenwert.
def test_e5b2_gruende_nur_einmal(e5b_seite):
    dom, r, _ = e5b_seite(maengel=True)
    k = dom.select_one('#p-rk_bringt')
    details = e5b_seite.seite('rk_bringt')  # W13 E6: volle Liste steht auf der Seite.
    assert 'ohne Preis: opencode-go/x, opencode-go/y' in details.get_text()
    zeilen = k.select('.rk-zeilen')[0].select(':scope > li')
    assert len(zeilen) == len(r['verhaeltnisse'])
    for zeile, w in zip(zeilen, r['verhaeltnisse'].values()):
        text = zeile.get_text(' ', strip=True)
        for grund in w['gruende']:
            if not grund.startswith('ohne Preis:'):
                assert text.count(grund) == 1, (grund, text)
        assert 'Fenster ' not in text
        assert text.count('API-Gegenwert:') <= (1 if w['wert'] is not None else 0)
        assert len(zeile.select('.ds')) <= 1
    assert k.get_text(' ', strip=True).count('Fenster ') == 1
    assert 'danach nicht gemessen' not in k.get_text()
    assert '2 Modelle ohne Preis' in k.get_text()
    assert 'opencode-go/x' not in k.get_text()


# Naechster: test_e5b_datenalter_und_saetze; nur neu: feste Stichtage/Zahlen
# und Konto-Buchstaben in den drei Saetzen.
def test_e5b2_saetze_ohne_stichtag(e5b_seite):
    e5b_seite()
    for ident in ('rk_zahlt', 'rk_voll', 'rk_bringt'):
        saetze = e5b_seite.seite(ident).select('.ks-saetze dd')  # W13 E6: Seite statt Fenster.
        assert len(saetze) == 3
        text = ' '.join(s.get_text() for s in saetze)
        assert not re.search(r'\d|Dezember|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Konto [A-Z]\b', text)


# Naechster: test_e5b_zahlt_beispiel1; nur neu: fehlende farbige Legende
# trotz richtiger Preis-Zahlen und fehlende Trennung von Kopfzahl/Zusatz.
def test_e5b2_legende_je_anbieter(e5b_seite):
    dom, r, _ = e5b_seite()
    k = dom.select_one('#p-rk_zahlt')
    legende = k.select('.rk-legende li')
    assert len(legende) == len(r['preisliste']['kosten']['anbieter'])
    for zeile, (name, wert) in zip(legende, r['preisliste']['kosten']['anbieter'].items()):
        assert name in zeile.get_text() and wert['text'] in zeile.get_text()
        assert zeile.select_one('.rk-farbe') is not None
    assert k.select_one('.rk-kopf small').get_text(strip=True) == 'bekannte Posten'


def test_e5b_zahlt_beispiel1(e5b_seite):
    dom, _, _ = e5b_seite()
    k = dom.select_one('#p-rk_zahlt')
    assert k is not None, 'Was Du zahlst fehlt'
    text = k.get_text(' ', strip=True)
    for s in ('464 € bekannte Posten', '7 € plus Aufladungen unbekannt', 'Preis fehlt',
              'Monatspreise laut Deiner Liste, nicht aus Rechnungen', 'noch nicht belastbar',
              'Was noch fehlt, damit die Summe stimmt'):
        assert s in text
    # W13 E5c: Legende statt weggefallener Zeilen; niemals leer schein-gruen.
    werte = k.select('.rk-legende b')
    assert werte
    assert not any(b.get_text(strip=True) == '0 €' for b in werte)


def test_e5b_voll_konten_und_anbieter(e5b_seite):
    dom, _, _ = e5b_seite()
    k = dom.select_one('#p-rk_voll')
    assert k is not None, 'Wie voll die Abos sind fehlt'
    text = k.get_text(' ', strip=True)
    for s in ('2 von 3 voll', 'Claude-Konto A', 'Claude-Konto B', 'Claude-Konto C',
              'Anmeldung abgelaufen', '18.12. 19:05', '24.12.', 'ChatGPT/Codex',
              'opencode-go', 'Monat', 'Agy', 'Command Code', 'keine Limit-Quelle', 'letzte volle Woche'):
        assert s in text
    assert 'default' not in text
    assert len(k.select('.rk-konto')) == 3
    assert all(0 <= float(n['data-breite']) <= 100 for n in k.select('[data-breite]'))


def test_e5b_voll_nach_reset_unbekannt(e5b_seite):
    dom, _, _ = e5b_seite(reset=True)
    k = dom.select_one('#p-rk_voll')
    assert k is not None
    assert len(k.select('.rk-konto')) == 3
    for konto in k.select('.rk-konto'):
        assert 'unbekannt' in konto.get_text() and '0 %' not in konto.get_text()


def test_e5b_bringt_verhaeltnis_und_gruende(e5b_seite):
    dom, r, _ = e5b_seite()
    k = dom.select_one('#p-rk_bringt')
    assert k is not None
    text = k.get_text(' ', strip=True)
    # E5b2: doppelte Erklaer-Kopfzeile entfaellt zugunsten einer Kennzahl.
    for s in ('1 € = 66,9 €', 'Preis fehlt',
              'Aufladungen unbekannt', '21.11.2026', '20.12.2026', '405,37 €', '27.134,41 €'):
        assert s in text
    assert r['verhaeltnisse']['Claude']['wert'] == pytest.approx(66.937, abs=.01)


def test_w16_seitenfixture_kontenliste(e5b_quellen, e5b_limits, monkeypatch, request):
    # Nachbar: test_e5b_bringt_tatsache_und_annahme; hier muessen Realkosten
    # UND Limits in wiederholten Render-Laeufen ihre eigene CLI-Antwort behalten.
    import cockpit_orca_limits as limits
    antwort = limits._antwort
    listen = []
    def erfassen(roh):
        listen.append(roh['result']['claude']['accounts'])
        return antwort(roh)
    monkeypatch.setattr(limits, '_antwort', erfassen)
    lauf, _, _, _ = e5b_quellen
    lauf()
    lauf()  # Auch wiederholte Quelllaeufe bleiben an der Fixture-Grenze.
    assert listen == [[{'id': 'fixture-konto'}]] * 2
    render = request.getfixturevalue('e5b_seite')
    _, limit_antwort, _, _ = e5b_limits
    def kein_echtes_orca():
        pytest.fail('Realkosten-Quelle darf das echte Orca nicht erreichen')
    for _ in range(2):
        # Die Limit-Fixture ersetzt diese Grenze selbst, bevor sie liest.
        monkeypatch.setattr(limits, '_orca_weg', kein_echtes_orca)
        listen.clear()
        _, aus, limit_aus = render()
        assert listen == [
            [{'id': 'fixture-a'}, {'id': 'fixture-b'}, {'id': 'fixture-c'}],
            limit_antwort['result']['claude']['accounts']]
        assert aus['annahme']['preis_eur'] is not None
        assert 'ein viertes Konto' in aus['annahme']['text']
        assert any(k['prozent'] == 21 for k in limit_aus['konten'])
        assert any('Anmeldung abgelaufen' in k['text'] for k in limit_aus['konten'])


def test_e5b_bringt_tatsache_und_annahme(e5b_seite):
    dom, _, _ = e5b_seite()
    k = dom.select_one('#p-rk_bringt')
    assert k is not None
    text = k.get_text(' ', strip=True)
    for s in ('Tatsache zur Entscheidung', '3 von 3 Claude-Konten', '3,4 Tage', '4,1 Tage',
              '2,6 Tage', 'Annahmerechnung', '9.045 €', '135,12 €', 'vorläufig'):
        assert s in text
    assert not re.search(r'\breicht\b', text)


def test_e5b_ausfall_limits_nur_eigene_kachel(e5b_seite):
    dom, _, _ = e5b_seite(limits_aus=True)
    assert dom.select_one('#p-rk_zahlt') and dom.select_one('#p-rk_bringt')
    assert '464 €' in dom.select_one('#p-rk_zahlt').get_text()
    assert '66,9' in dom.select_one('#p-rk_bringt').get_text()
    assert 'Quelle nicht lesbar' in dom.select_one('#p-rk_voll').get_text()
    assert 'Quelle nicht lesbar' in dom.select_one('#p-rk_bringt .rk-tatsache').get_text()


def test_e5b_ausfall_preisliste_und_langfuse(e5b_seite):
    dom, _, _ = e5b_seite(preis_aus=True, lf_aus=True)
    assert dom.select_one('#p-rk_zahlt') and dom.select_one('#p-rk_voll')
    assert 'Quelle nicht lesbar' in dom.select_one('#p-rk_zahlt').get_text()
    assert '2 von 3 voll' in dom.select_one('#p-rk_voll').get_text()
    dom, _, _ = e5b_seite(lf_aus=True)
    assert '66,9' in dom.select_one('#p-rk_bringt').get_text()
    assert 'Quelle nicht lesbar' in dom.select_one('#p-rk_bringt').get_text()


def test_e5b_datenalter_und_saetze(e5b_seite):
    dom, _, _ = e5b_seite()
    assert dom.select_one('#p-rk_zahlt') is not None, 'Neue Kachel samt Datenalter/Details fehlt'
    dom, _, _ = e5b_seite(rohtext=True)
    for ident in ('rk_zahlt', 'rk_voll', 'rk_bringt'):
        k = dom.select_one('#p-' + ident)
        assert k is not None
        assert 'Datenalter:' in k.get_text()
        assert len(e5b_seite.seite(ident).select('.ks-saetze dd')) == 3  # W13 E6: Seite.
    k = dom.select_one('#p-rk_zahlt')
    assert '<img src=x onerror=alert(1)>' in k.get_text()
    assert not k.select('img')


def test_alle_13_quellen_und_hinweise_sind_abgedeckt():
    widgets = teile(config_lesen())
    quellen = {Path(w["url"]).stem for w in widgets if "url" in w}
    # W9-A eigene Quelle ausserhalb des Gesamtlaufs ist absichtlich sichtbar.
    # W13 E5b: beide Quellen sind jetzt an die drei neuen Kacheln angeschlossen.
    # W18 E1: `leitstand` hat absichtlich keine Startseiten-Kachel (eigener Reiter, Welle E2).
    assert quellen == set(ce.QUELLEN) - {'leitstand'} | {'tafel'}
    # W18 E2: die Quelle speist ihren eigenen Reiter.
    seite = next(p for p in config_lesen()['pages'] if p['slug'] == 'leitstand')
    assert [Path(w['url']).stem for w in seite['columns'][0]['widgets']] == ['leitstand']
    hints = {w["options"]["teil"] for w in widgets if w["options"]["art"] == "hinweis"}
    # W9-A ht_tafel ist eine echte Datenquelle, kein Quellenluecken-Hinweis.
    # W13 E5b: echte Quellen, im bestehenden Hinweis-/Fenster-Rahmen.
    assert hints == set("mo_kz rk_zahlt rk_voll rk_bringt ke_woche ke_modelle ke_nein ke_merge ke_runden le_tor lf0 lf1 lf3 lf_weg".split())
    template = widgets[0]["template"]
    assert 'data-erzeugt="{{ $zeit }}"' in template
    assert 'eq $zeit ""' in template and "noch keine Daten" in template
    assert 'data-kid="{{ .String "id" }}"' in template
    assert 'data-zeit="{{ .String "zeit" }}"' in template
    assert 'sortByTime "zeit" "RFC3339" "desc"' in template
    assert "kommentare_eingeschraenkt" in template and "kommentare_hinweis" in template
    assert "daten.nicht_lesbar" in template


def test_wiedervorlagen_herkunft_hat_quelle_und_alle_schemafelder():
    """Audit Runde 1: wv_art muss echte Herkunftszahlen statt Hinweis rendern.

    Abhängigkeiten: glance.yml -> YAML-Merges -> custom-api-Template -> §4
    wiedervorlagen.nach_quelle/messweg_fehlt. Produktdateien bleiben unverändert.
    """
    for page in config_lesen()["pages"][:2]:
        widget = next(w for w in page["columns"][0]["widgets"]
                      if w["options"]["teil"] == "wv_art")
        assert widget["url"] == "http://127.0.0.1:8081/assets/daten/wiedervorlagen.json"
        assert widget["options"]["art"] == "werte"
        assert [f["pfad"] for f in widget["options"]["felder"]] == [
            "daten.nach_quelle.bauplan", "daten.nach_quelle.ticket",
            "daten.nach_quelle.register", "daten.messweg_fehlt",
        ]


def test_seitenstruktur_ist_auch_ohne_quelltemplates_vollstaendig():
    """§5-Strukturvertrag ist kein Erfolgszähler der externen Glance-Abrufe."""
    js = JS.read_text(encoding="utf-8")
    katalog = re.search(r"const TEILE = \[(.*?)\];", js, re.S)
    assert katalog
    assert re.findall(r"'([^']+)'", katalog[1]) == list(IDS)
    # allgemein: kein fester Vergleich der Teile-Zahl im Skript, bei jeder Teile-Zahl
    assert not re.search(r"widgets\.length\s*[!=]==?\s*\d", js)


class Seite(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.teile, self.fenster, self.kommentare = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and "data-id" in a:
            self.teile.append(a)
        if "mdl" in a.get("class", "").split():
            self.fenster.append(a["id"])
        if "data-kid" in a:
            self.kommentare.append((a["data-kid"], a["data-zeit"]))


# W9-C/D: Plan-Testliste; bestehende W8-Tests pruefen weder colgroup noch
# Kreis-Prozente. Browser-Grenze bleibt 1600 px, keine Optik-Abnahme.
def test_tabelle_spaltenbreiten_colgroup(glance):
    """Verify RED: gleich breite Spalten ohne colgroup (W9 C(1))."""
    html = http(glance[0] + '/api/pages/uebersicht/content/')
    for w in teile(config_lesen()):
        o = w['options']
        # E22: Bereich 1 hat eigene Entwurfs-Spalten (T-LB-S3).
        if o['art'] == 'tabelle' and o['teil'] not in ('w_tab', 'hg_tab', 'hz_prot', 'wv_tab'):
            assert len(o['breiten']) == len(o['felder']), o['teil']
            assert '55%' in o['breiten'], o['teil']
            # Audit R3: der gemeinsame &teil-Text beweist nichts je Kachel;
            # massgeblich ist deren tatsaechlich gerendertes colgroup.
            gruppe = re.search(r'<colgroup>(.*?)</colgroup>', kachel_html(html, o['teil']), re.S)
            assert gruppe, o['teil']
            breiten = re.findall(r'width:([^";]+)', gruppe[1])
            if o['bereich'] in (3, 4, 5, 8, 9, 12):
                # V7 Lauf15: auch Bereich12 erfuellt den Inhaltsbreitenvertrag.
                # V7: W12 E3 baut nun auch 8/9 mit demselben Fixspalten-
                # Vertrag; keine alte Prozentbreite als falsches Ziel behalten.
                # W12 E3 ersetzt Prozent/ch durch Inhaltsbreiten und eine
                # flexible Langtextspalte; gleicher echter DOM-Nachweis.
                from bs4 import BeautifulSoup
                table = BeautifulSoup(kachel_html(html, o['teil']), 'html.parser').select_one('table')
                assert 'fest' in table['class']
                assert len(table.select('col')) == len(table.select('th'))
                for col, th in zip(table.select('col'), table.select('th'), strict=True):
                    if 'lang' in th['class']:
                        assert 'style' not in col
                    else:
                        assert re.fullmatch(r'width:\d+px', col['style'])
                        assert 70 <= int(col['style'][6:-2]) <= 230  # umbau3.py breite()
            else:
                assert breiten[:len(o['breiten'])] == o['breiten'], (o['teil'], breiten)
            for f, breite in zip(o['felder'], o['breiten']):
                if f['pfad'] in ('nr', 'ticket', 'id', 'name', 'huelle', 'ereignis', 'welle', 'datei'):
                    assert breite == '55%' or breite.endswith('ch') and float(breite[:-2]) <= 9


@pytest.fixture
def w9_g1_seite(request):
    if not os.environ.get('KS_COCKPIT_BROWSER'):
        pytest.skip('bewusst: W9-1600px-Messung braucht KS_COCKPIT_BROWSER')
    return request.getfixturevalue('g1_seite')


@pytest.fixture
def w9_g2_seite(request):
    if not os.environ.get('KS_COCKPIT_BROWSER'):
        pytest.skip('bewusst: W9-Alterprobe braucht KS_COCKPIT_BROWSER')
    return request.getfixturevalue('g2_seite')


def test_tabelle_keine_zelle_mehrzeilig_browser(w9_g1_seite):
    """W9 C(2): echte Text-/Zellhoehe, nicht nur nowrap im Quelltext."""
    g1_seite = w9_g1_seite
    from tools.cockpit.pruefen_e15 import tabellensatz_messen
    messung = tabellensatz_messen(g1_seite)
    assert messung['zellen'] > 0
    assert not messung['mehrzeilig'], messung
    assert not messung['ueberlauf'], messung
    # Verify RED als Mutation der frueheren G1-Lage am echten DOM.
    style = g1_seite.add_style_tag(content='.ks-kompakt .tbl td{white-space:normal!important;overflow-wrap:anywhere!important}')
    try:
        assert tabellensatz_messen(g1_seite)['mehrzeilig']
    finally:
        style.evaluate('(n) => n.remove()')


def test_karte_form_span3(w9_g1_seite):
    """W9 C(3): schmale Kacheln brauchen zwei Kartenzeilen."""
    cfg = {w['options']['teil']: w for w in teile(config_lesen())}
    for ident in ('te_quar', 'ti_zuletzt', 'vg_liste', 'vg_ideen'):
        assert cfg[ident]['options']['form'] == 'karte', ident
    # Audit R3: &teil ist fuer alle Kacheln derselbe Template-Text. Deshalb
    # C(3) am echten DOM pruefen, nicht Klassen irgendwo im Template suchen.
    # D2(6) ersetzt vg_liste ausdruecklich durch Ampel-Zeilen; deren Inhalt
    # prueft test_d2_vergessen_ampelzeilen_mit_grund statt erfundener Metadaten.
    def pruefe_kartenzeilen():
        for ident in ('ti_zuletzt', 'vg_ideen'):
            rows = w9_g1_seite.locator(f'#p-{ident} .pb table.karte tbody tr')
            assert rows.count() > 0, ident
            for row in rows.all():
                assert row.locator(':scope > .karte-text').count() == 1, ident
                assert row.locator(':scope > .karte-meta').count() > 0, ident
        quar = w9_g1_seite.locator('#p-te_quar .pb .karte-eintrag:has(.karte-text)')
        assert quar.count() > 0
        for row in quar.all():
            assert row.locator(':scope > .karte-text').count() == 1
            assert row.locator(':scope > .karte-meta').count() == 1

    pruefe_kartenzeilen()
    # Verify RED der bisherigen Belegluecke: Klasse nur an einer konkreten
    # gerenderten Kachel entfernen. Gemeinsamer Template-Text bleibt identisch.
    text = w9_g1_seite.locator('#p-ti_zuletzt .pb table.karte .karte-text').first.element_handle()
    assert text is not None
    text.evaluate("n => n.classList.remove('karte-text')")
    try:
        with pytest.raises(AssertionError, match='ti_zuletzt'):
            pruefe_kartenzeilen()
    finally:
        text.evaluate("n => n.classList.add('karte-text')")
    pruefe_kartenzeilen()
    # E22 Router-Entscheid B3 / V7: ti_zuletzt liegt im inneren Paar-Raster.
    # E3 Lauf 11/lesbar3.css:154: te_quar bleibt direkt im Raster,
    # jetzt 4 statt 3 Spalten fuer die volle Dreierreihe; Inhalte unveraendert.
    assert w9_g1_seite.locator('#p-te_quar').evaluate('''n => {
        const widget = n.closest('.ks-widget');
        return n.dataset.form === 'karte' &&
            widget.parentElement.matches('.ber > .grid') &&
            getComputedStyle(widget).gridColumnStart === 'span 4';
    }''')


def test_top5_und_mehr_bleiben(w8_glance):
    """W9 C(4): W8-A1 bleibt unveraendert streng."""
    test_w8_top5_und_weitere_n_je_kachel(w8_glance)


def test_kreis_anteile_summe_100(glance, monkeypatch, capsys):
    """W9 D(1a): fehlender Kreis muss rot sein, nicht leere Allquantifikation."""
    import cockpit_quellen as cq
    # Treibt den echten CLI-Einstieg, ersetzt nur die externe Modell-Lesung.
    # Drei gleiche Werte pruefen den groessten Rest (einmal 34, zweimal 33), grosse Zahlen
    # ausschliesslich ganzzahlig; Nullsumme bleibt ohne erfundene Segmente.
    for zahlen in ({'A': 1, 'B': 1, 'C': 1}, {'A': 0, 'B': 11},
                   {'A': 10**18, 'B': 1}, {'A': 0, 'B': 0}):
        daten = {'je_programm': dict(zahlen), 'je_zugang': dict(zahlen)}
        monkeypatch.setitem(cq.LESER, 'modelle', lambda: daten)
        assert cq.main(['modelle']) == 0
        ausgabe = json.loads(capsys.readouterr().out)
        segmente = ausgabe['anteil']['mo_prog']
        assert sum(s['anteil'] for s in segmente) == (100 if sum(zahlen.values()) else 0)
        assert ausgabe['je_programm'] == zahlen
        if zahlen == {'A': 1, 'B': 1, 'C': 1}:
            # V7: keine festgelegte Tie-Break-Reihenfolge im Plan D(1a).
            # Jede Permutation bleibt erlaubt; Summe und Restverfahren bleiben streng.
            assert sorted(s['anteil'] for s in segmente) == [33, 33, 34]
    html = http(glance[0] + '/api/pages/uebersicht/content/')
    for ident in ('mo_prog', 'gl_aus', 'ho_ev', 'ti_marken'):
        kachel = kachel_html(html, ident)
        werte = re.findall(r'data-anteil="(\d+)"', kachel)
        assert werte, ident
        assert sum(map(int, werte)) == 100, (ident, werte)


def test_kreis_absolute_zahlen_gleich_quelle(glance):
    """W9 D(1b): absolute Zahlen unabhaengig von Prozenten vergleichen."""
    from html import unescape
    html = http(glance[0] + '/api/pages/uebersicht/content/')
    kachel = kachel_html(html, 'mo_prog')
    segmente = re.findall(r'data-name="([^"]*)" data-anzahl="(\d+)"', kachel)
    quelle = json.loads((glance[1] / 'assets/daten/modelle.json').read_text(encoding='utf-8'))
    assert {unescape(k): int(v) for k, v in segmente} == quelle['daten']['je_programm']
    mitte = re.search(r'<text class="c1"[^>]*>(\d+)</text>', kachel)
    assert mitte and int(mitte[1]) == sum(quelle['daten']['je_programm'].values())


def test_tafel_wofuer_lesbar_browser(tmp_path):
    """W12 Lauf 8: Wofuer bleibt einzeilig und vollstaendig sichtbar.

    Naechster Bestand test_tafel_bereich2_gerendert_und_z2 vergleicht nur
    textContent; faengt nicht die visuelle Kuerzung der Wofuer-Beschriftung.
    Rueckverfolgung: Auftrag Lauf 8(a): 'keine Wofür-Zelle mit
    scrollWidth > clientWidth oder scrollHeight > clientHeight' und
    'jede Wofür-Zelle ist einzeilig'.
    V7: Stilvorschriften aus Lauf 6 entfallen laut Router; Abschneiden wird
    weiterhin direkt gemessen. Die einzeilige Zeilenhoehe beruecksichtigt
    die vorhandene Status-Pille der Nachbarzelle wie der unveraenderte
    test_w8_g1_keine_textzelle_ueber_grenze (kein mehrzeiliger Inhalt).
    Verify RED fuer nowrap: vorhandener W8-Test auf Stand vor CSS-Fix;
    Nicht-Abschneiden ist bei dieser Fixture bereits vorher gruen.
    """
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Tafel-Textbreite braucht KS_COCKPIT_BROWSER')
    from playwright.sync_api import sync_playwright
    import cockpit_quellen as cq
    import halte_tafel as ht
    with glance_starten(tmp_path / 'tafel-breiten', True) as (url, ziel):
        h = {'schema': 1, 'quelle': 'tafel', 'zustand': 'ok', 'fehler': None,
             'erzeugt_um': datetime.now(timezone.utc).isoformat(),
             'daten': {'stellungen': [dict(schluessel=s, stellung='aus',
                         herkunft='Tafel', bezeichnung=cq.HALT_BEZEICHNUNG[s])
                         for s in ht.SCHLUESSEL], 'fest_an': list(ht.FESTE_SCHLUESSEL)}}
        ce.json_schreiben(ziel / 'assets/daten/tafel.json', h)
        warte_auf(lambda: 'ks-schalter' in http(url + '/api/pages/uebersicht/content/'),
                  'Tafel-Probe fehlt')
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page(viewport={'width': 1600, 'height': 1100})
                page.goto(url + '/uebersicht')
                page.wait_for_selector('#p-ht_tafel.ks-kompakt', state='attached')
                page.evaluate("document.querySelectorAll('.ber').forEach(n => n.open = true)")
                messung = page.locator('#p-ht_tafel .ks-tafel').evaluate('''table => {
                    const cols = Array.from(table.querySelectorAll('col'));
                    const index = [...table.rows[0].cells].findIndex(n => n.textContent === 'Wofür');
                    return {breiten: cols.map(c => c.style.width), index,
                        texte: [...table.tBodies[0].rows].map(r => ({
                            text:r.cells[index].textContent, title:r.cells[index].title,
                            breite:r.cells[index].getBoundingClientRect().width,
                            scrollWidth:r.cells[index].scrollWidth,
                            clientWidth:r.cells[index].clientWidth,
                            scrollHeight:r.cells[index].scrollHeight,
                            clientHeight:r.cells[index].clientHeight,
                            // Lauf 8: Eine Zeile einschliesslich einzeiliger
                            // Nachbar-Pillen, nicht die echte (ggf. umgebrochene)
                            // Zeilenhoehe. clientHeight ist ganzzahlig.
                            einzeiligMax:Math.ceil(Math.max(
                                ...[...r.cells].map(c => parseFloat(getComputedStyle(c).lineHeight)),
                                ...[...r.querySelectorAll('.pill')].map(p => {
                                    const s=getComputedStyle(p);
                                    return parseFloat(s.lineHeight)+parseFloat(s.paddingTop)
                                        +parseFloat(s.paddingBottom)+parseFloat(s.borderTopWidth)
                                        +parseFloat(s.borderBottomWidth);
                                })) + parseFloat(getComputedStyle(r.cells[index]).paddingTop)
                                + parseFloat(getComputedStyle(r.cells[index]).paddingBottom))}))};
                }''')
                # W12 Lauf 8 / Router-Entscheid (a): Stilwerte sind kein
                # Beweis gegen Abschneiden; echte Groessen und Einzeiligkeit
                # pruefen. Tooltip bleibt nur eine zusaetzliche Absicherung.
                assert messung['index'] == 2, messung
                assert 70 <= int(messung['breiten'][2][:-2]) <= 230, messung
                assert [z['text'] for z in messung['texte']] == [r['bezeichnung'] for r in h['daten']['stellungen']]
                assert all(z['title'] == z['text'] and z['breite'] > 0 for z in messung['texte']), messung
                gekuerzt = [z for z in messung['texte']
                            if z['scrollWidth'] > z['clientWidth']
                            or z['scrollHeight'] > z['clientHeight']]
                assert not gekuerzt, gekuerzt
                assert all(z['clientHeight'] <= z['einzeiligMax']
                           for z in messung['texte']), messung
            finally:
                br.close()


def test_kreis_legende_vollstaendig(tmp_path):
    """W9 D/Runde 2: kein Segment ohne sichtbare Beschriftung.

    Naechster Bestand test_kreis_absolute_zahlen_gleich_quelle prueft nur
    SVG-Datenattribute, nicht die Legende jenseits der ersten fuenf Segmente.
    Rueckverfolgung: Plan D, Soll nach Entwurf Runde 5 a:
    'Panel mit Tabelle und Kreis nebeneinander' / '.dl: Donut + Legende'.
    Audit Runde 2 konkretisiert: Legende fuer jedes gezeichnete Segment.
    Verify RED: acht Kreissegmente, aber nur fuenf Legendenzeilen.
    """
    from html import unescape
    import cockpit_quellen as cq
    with glance_starten(tmp_path / 'kreis-legende', True) as (url, ziel):
        pfad = ziel / 'assets/daten/modelle.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        h['daten']['anteil']['mo_prog'] = cq.kreis_segmente({f'Probe-{i}': i + 1 for i in range(8)})
        ce.json_schreiben(pfad, h)
        warte_auf(lambda: 'Probe-7' in http(url + '/api/pages/uebersicht/content/'),
                  'Diagramm-Probe fehlt')
        html = unescape(kachel_html(http(url + '/api/pages/uebersicht/content/'), 'mo_prog'))
        legende = re.search(r'<div class="legend">(.*?)</div></div>', html, re.S)
        assert legende
        assert re.findall(r'<span>(.*?)</span><b>(\d+)</b>', legende[1]) == [
            (s['name'], str(s['anzahl'])) for s in h['daten']['anteil']['mo_prog']]


def test_ampel_pille_aus_zustand(w9_g2_seite):
    """W9 D(2): Datenalter veraendert niemals eine Zustands-Pille."""
    g2_seite = w9_g2_seite
    pille = g2_seite.locator('#p-ro_tab .ks-quellzustand')
    assert pille.count() == 1
    assert 'ok' in pille.get_attribute('class').split()
    g2_seite.evaluate("document.querySelector('#p-ro_tab').dataset.erzeugt = new Date(Date.now()-7200000).toISOString()")
    g2_seite.clock.fast_forward(60000)
    assert 'ok' in pille.get_attribute('class').split()
    assert g2_seite.locator('#p-ro_tab .ds.warn').count() > 0


def test_kopf_kennzahl_22px_browser(w9_g1_seite):
    """W9 D(3): Entwurf Runde 5a, .ber>summary .kz b = 22 px."""
    g1_seite = w9_g1_seite
    # W12 E3: lesbar3.css setzt die gebauten Bereiche g2..g11 auf 30 px.
    werte = g1_seite.locator('.ber > summary .kz b').evaluate_all(
        'ns => ns.map(n => [n.closest(".ber").id, getComputedStyle(n).fontSize])')
    assert all(wert == ('30px' if ident in ('g2', 'g3', 'g4', 'g5', 'g6', 'g7', 'g8', 'g9', 'g10', 'g11', 'g12') else '22px') for ident, wert in werte)
    assert len(werte) == len(IDS)


def test_z5_keine_schreibwege():
    """W9 D(4): alle Vorlagen und Detail-Seiten, keine neuen Schreibwege."""
    test_z5_nur_get_und_kein_browser_schreibweg()
    test_w8_keine_schreibwege()


# Nachbesserung D Runde 2: jeder Test bindet einen Foto-Befund an echtes DOM.
# Naechste Tests: G1 misst Zellhoehe, nicht display:table-row bei fehlenden
# Routinen; C-colgroup misst Optionen, nicht lesbare Kopftexte; D-Kreis misst
# nur alte Diagramme, nicht KPI/Missing-Quelle/Kopf/Tacho-Doppelungen.
@pytest.fixture(scope='module')
def w9_d2_instanz(tmp_path_factory):
    import cockpit_quellen as cq
    with glance_starten(tmp_path_factory.mktemp('cockpit-w9-d2'), True) as instanz:
        _, ziel = instanz
        for q in ('routinen', 'graph', 'system', 'vergessen'):
            pfad = ziel / 'assets/daten' / (q + '.json')
            h = json.loads(pfad.read_text(encoding='utf-8'))
            daten = h['daten']
            if q == 'routinen':
                muster = daten['alle_routinen'][0]
                daten['alle_routinen'] = [dict(muster, id=f'r-{i}', name=f'Routine-{i}',
                    zustand='nicht_messbar', grund='Orca nicht erreichbar') for i in range(8)]
            if q == 'graph':
                muster = daten['laeufe'][0]
                daten['laeufe'] = [dict(muster, stand=s) for s in ('laeuft', 'fehler', 'beendet')]
            if q == 'system':
                daten['cpu_prozent'] = 27.0
            if q == 'vergessen':
                daten['alte_handgriffe'] = None
            cq.diagramm_anteile(q, daten)
            ce.json_schreiben(pfad, h)
        yield instanz


@pytest.fixture
def w9_d2_seite(w9_d2_instanz):
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: W9-D2 Foto-Vertrag braucht echten Browser')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page(viewport={'width': 1600, 'height': 1100})
            page.goto(w9_d2_instanz[0] + '/uebersicht')
            page.wait_for_selector('.ber')
            page.evaluate("document.querySelectorAll('.ber').forEach(n => n.open = true)")
            yield page
        finally:
            br.close()


def test_d2_routinen_bleiben_tabellenzeilen(w9_d2_seite):
    """D2(1): 'wieder eine Tabelle ... hoechstens 5 Zeilen + weitere N'."""
    page = w9_d2_seite
    rows = page.locator('#p-ro_alle tbody tr')
    assert rows.count() == 5
    assert rows.evaluate_all("ns => ns.every(n => getComputedStyle(n).display === 'table-row')")
    assert rows.locator('td').evaluate_all("ns => ns.every(n => getComputedStyle(n).display === 'table-cell')")
    assert 'weitere 3' in page.locator('#p-ro_alle .mehr').inner_text()
    # D2(1)/C(1): Name ist der Lesetext, nicht das kurze Quell-Ort-Kuerzel.
    # W12 E3: Inhalt bestimmt Typ und Breite, keine feste 55%-Verteilung.
    namen = rows.locator('td:nth-child(2)').all_text_contents()
    mx = max([len('Name')] + [len(n.strip()) for n in namen])
    typ = 'lang' if mx > 30 else 'kurz'  # umbau3.py Spaltentyp
    assert typ in page.locator('#p-ro_alle th').nth(1).get_attribute('class').split()
    soll = '' if typ == 'lang' else str(min(max(int(mx * 7.4 + 26), 70), 230)) + 'px'
    assert page.locator('#p-ro_alle col').nth(1).evaluate('n => n.style.width') == soll
    from tools.cockpit.pruefen_e15 import tabellensatz_messen
    assert not [m for m in tabellensatz_messen(page)['mehrzeilig'] if m['id'] == 'ro_alle']


def test_d2_spaltenkoepfe_ohne_abschnitt_browser(w9_d2_seite):
    """D2(2): 'Spaltenkoepfe nie abgeschnitten oder ineinander'."""
    fehler = w9_d2_seite.locator('.ber .tbl th').evaluate_all('''ns => ns.filter(n => n.getClientRects().length).flatMap(n => {
        const r = n.getBoundingClientRect(), s = getComputedStyle(n);
        const links = r.left + parseFloat(s.paddingLeft), rechts = r.right - parseFloat(s.paddingRight);
        const texte = document.createTreeWalker(n, NodeFilter.SHOW_TEXT); const schlecht = [];
        while (texte.nextNode()) { const t = texte.currentNode; if (!t.textContent.trim()) continue;
          const range = document.createRange(); range.selectNodeContents(t); const b = range.getBoundingClientRect();
          if (b.left < links - 1 || b.right > rechts + 1) schlecht.push(t.textContent); }
        return schlecht.map(text => ({teil:n.closest('.teil').dataset.id, text, breite:r.width}));
    })''')
    assert not fehler, fehler


def test_d2_vier_kpi_hauptzahl_und_quelle(w9_d2_seite):
    """E22 11.15.8: Hauptzahl/Quelle bleiben, Mini-Balken und Ringe entfallen.

    Vormals test_d2_vier_kpi_mit_balken_und_kreisen (umbenannt mit E22)."""
    page = w9_d2_seite
    for ident in ('w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi'):
        k = page.locator('#p-' + ident)
        assert k.locator('.big.num').count() == 1, ident
        assert k.locator('.kpi-quelle').inner_text().strip(), ident
        assert k.locator('.big').evaluate('n => getComputedStyle(n).fontSize') == '52px'
        assert k.locator('.big').get_attribute('data-zustand') == k.get_attribute('data-zustand')


def test_d2_tafel_kopf_zaehlt_stellungen(w9_d2_seite, w9_d2_instanz):
    """D2(4): 'Kennzahl ... 6 Schalter aus · 1 an statt Noch keine ...'."""
    page = w9_d2_seite
    # V7 Lauf27: exakte Kopfzahl aus der Fixture, nicht historische Schalterzahl.
    tafel = json.loads((w9_d2_instanz[1] / 'assets/daten/tafel.json').read_text(encoding='utf-8'))
    assert page.locator('#g2 > summary .kz b').inner_text() == str(len(tafel['daten']['stellungen']))
    assert 'Schalter aus' in page.locator('#g2 > summary .kz span').inner_text()
    assert 'Noch keine' not in page.locator('#g2 > summary .satz').inner_text()


def test_d2_graph_pillen_ticket_kreise(w9_d2_seite):
    """D2(5): 'Zustands-Pillen ... Kreis ... Notwendigkeit/Dringlichkeit'."""
    page = w9_d2_seite
    pillen = page.locator('#p-gl_tab tbody .ks-laufzustand')
    assert pillen.count() == 3
    assert set(pillen.evaluate_all("ns => ns.map(n => n.dataset.stand)")) == {'laeuft', 'fehler', 'beendet'}
    for stand, farbe in [('laeuft', 'info'), ('fehler', 'bad'), ('beendet', 'ok')]:
        assert page.locator(f'#p-gl_tab .ks-laufzustand[data-stand="{stand}"]').evaluate('(n,c) => n.classList.contains(c)', farbe)
    for ident, anzahl in [('gl_aus', 1), ('ti_notw', 2)]:
        kreise = page.locator('#p-' + ident + ' .donut')
        assert kreise.count() == anzahl
        for kreis in kreise.all():
            assert sum(map(int, kreis.locator('[data-anteil]').evaluate_all('ns => ns.map(n => n.dataset.anteil)'))) == 100


def test_d2_vergessen_ampelzeilen_mit_grund(w9_d2_seite, w9_d2_instanz):
    """D2(6): 'Ampel-Zeilen mit Begruendung je Fund ... statt ... Kennzahl'."""
    k = w9_d2_seite.locator('#p-vg_liste')
    assert k.locator('.facts.kennzahlen').count() == 0
    rows = k.locator('.vergessen > li')
    assert rows.count() == 5
    quelle = json.loads((w9_d2_instanz[1] / 'assets/daten/vergessen.json').read_text(encoding='utf-8'))['daten']
    felder = ('worker_vorschlaege', 'faellige_wiedervorlagen', 'geparkte_tickets', 'aufraeum_faelle', 'alte_handgriffe')
    for row, feld in zip(rows.all(), felder):
        assert row.locator('.pill').count() == 1
        assert row.locator('.fund-grund').inner_text().strip()
        assert row.locator('.num').inner_text() == ('nicht erhoben' if quelle[feld] is None else str(quelle[feld]))
    assert 'nicht erhoben' in rows.nth(4).inner_text()
    assert rows.nth(4).locator('.pill.mute').count() == 1


def test_ke_kacheln_sichtbar_in_abschnitt_7(w9_d2_seite):
    """W10 H3 ersetzt D2(7): fünf sichtbare Datenkacheln statt versteckter Reserve."""
    assert w9_d2_seite.locator('#g7 .ks-widget:visible').count() == len(RK_IDS) + len(KE_IDS)
    assert w9_d2_seite.locator('#g7 .teil').evaluate_all('ns=>ns.map(n=>n.dataset.id)') == [*RK_IDS, *KE_IDS]


def test_d2_tacho_einzelzahl_volle_beschriftung(w9_d2_seite):
    """D2(8): 'Tacho-Beschriftung nicht abschneiden, Zahl nicht doppelt'."""
    for ident in ('sy_tacho', 'le_tacho'):
        k = w9_d2_seite.locator('#p-' + ident)
        assert k.locator('.gauge').count() > 0
        assert k.locator('.gauge text.c2').count() == 0  # lange Texte ausserhalb SVG
        assert k.locator('.facts .num').count() == k.locator('.gauge').count()
        labels = k.locator('.gauge-label')
        assert labels.count() == k.locator('.gauge').count()
        assert labels.evaluate_all('ns => ns.every(n => n.scrollWidth <= n.clientWidth && n.scrollHeight <= n.clientHeight)')


def fensterzahl(daten):
    # W10 Messung: acht feste Hinweisfenster, keine feste 145er-Kappe.
    listen = [("routinen", "routinen"), ("graph", "laeufe"),
        ("tests_quarantaene", "datei_zeilen"), ("tests_quarantaene", "test_zeilen"),
        ("modelle", "matrix"), ("hooks_skripte", "hooks"),
        ("tickets", "zuletzt")]
    # W8: sichtbare Zeilen, Quarantäne gemeinsam höchstens fünf; die
    # vollständigen Quellverträge werden auf Detail-Seiten geprüft.
    quar = daten['tests_quarantaene']
    # W13 E5b2: drei additive Hinweisfenster, alte Zeilenfenster unveraendert.
    # W13 E6: die acht Fenster in Bereich 7 sind Detailseiten; es bleiben lf0, lf1, lf3.
    return (3 + min(5, len(quar['datei_zeilen']) + len(quar['test_zeilen']))
            + sum(min(5, len(daten[q][feld])) for q, feld in listen
                  if q != 'tests_quarantaene'))


def warte_auf(fn, meldung):
    ende = time.monotonic() + BUDGET
    zuletzt = None
    while time.monotonic() < ende:
        try:
            wert = fn()
            if wert:
                return wert
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
            zuletzt = str(exc)
        threading.Event().wait(0.05)  # H2: Zustands-Polling, keine Synchronisationswartezeit.
    pytest.fail(f"{meldung}: {zuletzt}")


def http(url):
    with urllib.request.urlopen(url, timeout=HTTP_ZEIT) as antwort:
        assert antwort.status == 200
        return antwort.read().decode("utf-8")


@contextmanager
def glance_starten(ziel, mit_daten, *, port=None):
    exe = os.environ.get("KS_COCKPIT_GLANCE_EXE")
    if not exe:
        pytest.skip("bewusst: Echter Glance-Lauf nur mit ausdrücklich benanntem KS_COCKPIT_GLANCE_EXE (Prüfrechner ohne Glance)")
    # V7/V9: automatischer Test erhält freien Loopback-Port; Hand-Probe benutzt 8081.
    if port is None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
    ce.vorlagen_kopieren(ziel, VORLAGE, port)
    if mit_daten:
        daten = probedaten()
        zeit = datetime.now(timezone.utc).isoformat()
        for q, obj in daten.items():
            ce.json_schreiben(ziel / "assets/daten" / (q + ".json"), {"schema": 1, "quelle": q,
                "erzeugt_um": zeit, "versuch_um": zeit, "zustand": "ok", "fehler": None,
                "dauer_s": 0.1, "daten": obj})
        ce.json_schreiben(ziel / "assets/daten/index.json", {"schema": 1,
            "sammler_lauf_um": zeit, "quellen": list(ce.QUELLEN), "dauer_s": 1.0})
    with (ziel / "glance.log").open("w", encoding="utf-8") as log:
        p = subprocess.Popen([exe, "--config", str(ziel / "glance/glance.yml")],
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=ziel, **verborgen_kwargs())
        try:
            url = f"http://127.0.0.1:{port}"
            def bereit():
                if p.poll() is not None:
                    pytest.fail((ziel / "glance.log").read_text(encoding="utf-8"))
                return http(url + "/")
            warte_auf(bereit, "Glance startet nicht")
            yield url, ziel
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=BUDGET)


@pytest.fixture(scope="module")
def glance(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp("cockpit-seite"), True) as instanz:
        yield instanz


def test_glance_liefert_inhaltsversionierte_assets_ohne_doppeltes_css(glance):
    """Echter Glance-Pfad: keine zweite CSS-Query und kein doppeltes Laden."""
    url, ziel = glance
    html = http(url + "/")
    assert "@@" not in html

    class Assets(HTMLParser):
        def __init__(self):
            super().__init__()
            self.urls = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "script":
                self.urls.append(attrs.get("src", ""))
            elif tag == "link" and attrs.get("rel") == "stylesheet":
                self.urls.append(attrs.get("href", ""))

    parser = Assets()
    parser.feed(html)
    for name in ("cockpit.js", "cockpit.css"):
        inhalt = (ziel / "assets" / name).read_bytes()
        version = hashlib.sha256(inhalt).hexdigest()[:12]
        erwartet = f"/assets/{name}?v={version}"
        assert [u for u in parser.urls if u.startswith(f"/assets/{name}")] == [erwartet]
        with urllib.request.urlopen(url + erwartet, timeout=HTTP_ZEIT) as antwort:
            assert antwort.status == 200
            assert antwort.read() == inhalt


# W8: Acht unterscheidbare Zeilen überschreiten die vom Auftrag gesetzte
# Startseiten-Grenze 5; die Detail-Seite muss dieselben acht erhalten.
W8_DETAILS = 'hz_prot hg_tab w_tab wv_tab ti_zuletzt ro_meld ro_tab sk_tab gl_tab ho_tab'.split()


@pytest.fixture(scope="module")
def w8_glance(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp("cockpit-w8"), True) as instanz:
        url, ziel = instanz
        for q, key in [('halte', 'protokolle'), ('halte', 'handgriffe'),
                       ('wartende', 'eintraege'), ('wiedervorlagen', 'eintraege'),
                       ('tickets', 'zuletzt'), ('routinen', 'routinen'),
                       ('hooks_skripte', 'skripte'), ('hooks_skripte', 'hooks'),
                       ('graph', 'laeufe')]:
            pfad = ziel / 'assets/daten' / (q + '.json')
            huelle = json.loads(pfad.read_text(encoding='utf-8'))
            muster = huelle['daten'][key][0]
            huelle['daten'][key] = [dict(muster) for _ in range(8)]
            for i, row in enumerate(huelle['daten'][key]):
                if 'nr' in row:
                    row['nr'] = 8000 + i
                if 'alter_tage' in row:
                    row['alter_tage'] = i
            if q == 'halte':
                import cockpit_quellen as cq
                cq.halte_auswahl(huelle['daten'])
            ce.json_schreiben(pfad, huelle)
        # Auch Gruppierung, Mehrfachlisten und Quarantäne über beide Gruppen
        # überfüllen: ein Tabellen-Test allein fängt deren Grenzfehler nicht.
        for q, key, feld in [('halte', 'protokolle', 'halt'),
                             ('graph', 'laeufe', 'stand'),
                             ('hooks_skripte', 'hooks', 'ereignis'),
                             ('routinen', 'faelle', 'routine'),
                             ('tests_quarantaene', 'datei_zeilen', 'pfad'),
                             ('tests_quarantaene', 'test_zeilen', 'pfad')]:
            pfad = ziel / 'assets/daten' / (q + '.json')
            huelle = json.loads(pfad.read_text(encoding='utf-8'))
            muster = huelle['daten'][key][0]
            huelle['daten'][key] = [dict(muster, **{feld: f'W8-{i}'}) for i in range(8)]
            if q == 'halte':
                import cockpit_quellen as cq
                cq.halte_auswahl(huelle['daten'])
            ce.json_schreiben(pfad, huelle)
        yield instanz


@pytest.fixture(scope='module')
def g1_instanz(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp('cockpit-g1'), True) as instanz:
        _, ziel = instanz
        for quelle, liste, feld in [('wartende', 'eintraege', 'stand_notiz'), ('hooks_skripte', 'hooks', 'zweck')]:
            pfad = ziel / 'assets/daten' / (quelle + '.json')
            h = json.loads(pfad.read_text(encoding='utf-8'))
            h['daten'][liste][0][feld] = 'Langer belegter Quelltext ' * 60
            ce.json_schreiben(pfad, h)
        yield instanz


@pytest.fixture
def g1_seite(g1_instanz):
    """Echte Anzeige; isolierte W8-Daten und Browserprofil, kein CSS-Mock."""
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Echte Browser-Probe verlangt KS_COCKPIT_BROWSER'
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=browser, headless=True)
        try:
            page = b.new_page(viewport={'width': 1600, 'height': 1100})
            page.goto(g1_instanz[0] + '/uebersicht')
            page.wait_for_selector('.ber')
            page.evaluate("document.querySelectorAll('.ber').forEach(n => n.open = true)")
            yield page
        finally:
            b.close()


def test_w8_ideen_links_und_null_alter(tmp_path):
    """K8/K9: echter Glance/JS-Pfad; Links und Null-Alter, keine Optik.

    Nächster Bestand test_w8_g1_keine_schluessel_wert_rohliste prüft nur
    die drei Spalten, nicht Original-Links oder die leere Ideenquelle.
    """
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'ideen', True) as (url, ziel):
        pfad = ziel / 'assets/daten/vergessen.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        muster = h['daten']['ideen'][0]
        fehler = []
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                # 0/1/5/8 prüfen leer, unter/am/über der bestehenden W8-Grenze 5.
                for anzahl in (0, 1, 5, 8):
                    h['daten'].update(ideen=[dict(muster, nr=8700+i, titel=f'K8-{anzahl}-{i}',
                        url=f'https://github.com/Hans-Henschel/kalter-stern/issues/{8700+i}')
                        for i in range(anzahl)], ideen_offen=anzahl,
                        aelteste_idee_tage=10 if anzahl else None)
                    ce.json_schreiben(pfad, h)
                    def uebernommen():
                        html = http(url + '/api/pages/uebersicht/content/')
                        kachel = kachel_html(html, 'vg_ideen')
                        return html if (f'K8-{anzahl}-0' in kachel if anzahl else
                                        'keine offenen Ideen' in kachel or '0 Ideen offen' in kachel) else None
                    html = warte_auf(uebernommen, 'Ideen-Probe nicht übernommen')
                    assert 'template: ' not in html
                    page.goto(url + '/uebersicht')
                    page.wait_for_selector('#p-vg_ideen.ks-kompakt', state='attached')
                    kachel = page.locator('#p-vg_ideen')
                    rows = kachel.locator('tbody tr')
                    assert rows.count() == min(5, anzahl)
                    for i, row in enumerate(rows.all()):
                        link = row.locator('a[href]')
                        if link.count() != 1 or link.first.get_attribute('href') != h['daten']['ideen'][i]['url']:
                            fehler.append(f'{anzahl}: Original-Link fehlt/falsch in Zeile {i}')
                    if not kachel.locator('a[href="/vg_ideen-detail"], a[href$="/issues/2618"]').count():
                        fehler.append(f'{anzahl}: Detail-/Sammelstellen-Link fehlt')
                    if not anzahl:
                        text = kachel.locator('.kopfsatz').text_content()
                        if 'keine offenen Ideen' not in text or '0 Tage' in text:
                            fehler.append('Null-Alter wird als Alterswert behauptet: ' + text)
                    assert len(html.encode('utf-8')) < 400_000  # bestehendes W8-Gewichtsziel
                assert not fehler, fehler
            finally:
                br.close()


def test_w8_g1_bereichskopf_vollstaendig(g1_seite):
    """Design-Konzept Rangfolge; Strukturtest zaehlt nur Bereiche, nicht Kopf-Felder."""
    assert g1_seite.locator('.ber > summary').count() == 12
    for kopf in g1_seite.locator('.ber > summary').all():
        for selector in ('.nr', 'h2', '.pill', '.kz b', '.satz', '.stand'):
            # W13 E5c: in Bereich 7 steht die Quellen-Pille neben der Bereichs-Pille.
            erwartet = 2 if selector == '.pill' and kopf.locator('.rk-wochenpille').count() else 1
            assert kopf.locator(selector).count() == erwartet, selector
            assert all(t.strip() for t in kopf.locator(selector).all_inner_texts())  # W13 E5c: beide Pillen nicht leer.
        # W13 E5c: Bereichs- und Quellen-Pille getrennt.
        assert re.search(r'\b(ok|warn|bad|info)\b', kopf.locator('.pill').first.get_attribute('class'))
    # Vorhandene Gesamt-Ampel rot darf trotz frischer gesunder Quellhuelle
    # nicht zu einem gruenen Bereichskopf werden.
    assert g1_seite.locator('#g3 > summary .pill.bad').count() == 1


def test_w8_g1_keine_textzelle_ueber_grenze(g1_seite):
    """Beispiel 5: Top5 zaehlt Datensaetze, nicht Bildschirmzeilen oder Volltext-title."""
    fehler = g1_seite.evaluate("""() => Array.from(document.querySelectorAll('.ber .tbl td'))
          .filter(n => n.getBoundingClientRect().width > 0).filter(n => {
            const s = getComputedStyle(n), r = n.getBoundingClientRect();
            // W12 E3: Pillen haben eigene einzeilige Inline-Boxen.
            // Keine tatsaechliche Blockhoehe verwenden: Umbruch bleibt Fehler.
            const pillen = [...n.parentElement.querySelectorAll('.pill')].map(p => {
              const ps=getComputedStyle(p);return parseFloat(ps.lineHeight)+parseFloat(ps.paddingTop)+parseFloat(ps.paddingBottom)+parseFloat(ps.borderTopWidth)+parseFloat(ps.borderBottomWidth);
            });
            const zeilen = [...n.parentElement.cells].map(c => parseFloat(getComputedStyle(c).lineHeight));
            return s.whiteSpace !== 'nowrap' || s.textOverflow !== 'ellipsis' ||
              r.height > Math.max(...zeilen, ...pillen) + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) + 2;
          }).map(n => [n.closest('.teil').dataset.id, n.textContent.slice(0, 50), n.getBoundingClientRect().height, getComputedStyle(n).lineHeight, getComputedStyle(n).whiteSpace, getComputedStyle(n).textOverflow])""")
    assert not fehler, fehler
    assert g1_seite.locator('.ber .tbl td:not([title])').count() == 0
    assert g1_seite.locator('#p-w_tab td[title*="Langer belegter Quelltext"]').count() > 0


def test_w8_g1_keine_schluessel_wert_rohliste(g1_seite):
    """Beispiel 5: Zielform prueft Felder, nicht Rohlisten-Darstellung."""
    assert g1_seite.locator('.ber .pb dl, .ber .pb li:has(dt)').count() == 0
    # G2 R13 verlangt jetzt Balken statt Tabelle/Kasten; gleicher Kategorie-/Zahlvertrag.
    assert g1_seite.locator('#p-ti_notw .balken .num').count() > 0
    assert g1_seite.locator('#p-sy_kenn table thead th').count() > 0
    assert g1_seite.locator('#p-sy_top5 table thead th').count() > 0
    for text in g1_seite.locator('.ber .pb li').all_text_contents():
        assert not re.fullmatch(r'[^:]+:\s*\d+(?:[.,]\d+)?(?:\s+(?:GB|Kerne))?', text.strip()), text
    # W12 E3: umbau2.py Rang 2 Alter vor Rang 4 Titel; gleicher Felder-Vertrag.
    assert [t.strip() for t in g1_seite.locator('#p-vg_ideen .g1-tabelle th').all_text_contents()] == ['Nr', 'Alter', 'Titel']


def test_w8_g1_datenstand_lesbar(g1_seite):
    """W8-A1b: vorhandener Stand-Test erkennt Anwesenheit, nicht ISO/Lesbarkeit."""
    text = g1_seite.locator('.ks-inhalt').inner_text()
    assert not re.search(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', text)
    for ident in ('ht_tafel', 'mo_kz', 'le_tor'):
        assert re.search(r'Stand.*(?:nie|\d{2}\.\d{2}\.)',
                         g1_seite.locator('#p-' + ident + ' .ds').first.inner_text())


@pytest.fixture(scope='module')
def g2_instanz(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp('cockpit-g2'), True) as instanz:
        _, ziel = instanz
        pfad = ziel / 'assets/daten/hooks_skripte.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        h['daten']['hooks'][0]['zweck'] = '## **Prüfung** mit `code()` und [Beleg](https://example.org)'
        ce.json_schreiben(pfad, h)
        yield instanz


@pytest.fixture
def g2_seite(g2_instanz):
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Echte Browser-Probe verlangt KS_COCKPIT_BROWSER'
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=browser, headless=True)
        try:
            page = b.new_page(viewport={'width': 1600, 'height': 1100})
            page.clock.install()
            page.goto(g2_instanz[0] + '/uebersicht')
            page.wait_for_selector('.ber')
            page.evaluate("document.querySelectorAll('.ber').forEach(n => n.open = true)")
            yield page
        finally:
            b.close()


def test_w8_g2_alter_nur_pille(g2_seite):
    """R8 / W8 §2: Alter warnt nur am Datenstand, Ausfall bleibt rot."""
    g2_seite.evaluate("""() => {
      document.querySelectorAll('[data-erzeugt]').forEach(n => {
        n.dataset.erzeugt = new Date(Date.now() - 2*60*60*1000).toISOString();
      });
    }""")
    g2_seite.clock.fast_forward(60000)
    assert g2_seite.locator('#p-w_kpi.ks-rot, #p-w_kpi.ks-alt').count() == 0
    assert g2_seite.locator('#p-w_kpi .ds.pill.warn').count() == 1
    assert g2_seite.locator('#g1 > summary .pill.bad').count() == 0
    g2_seite.evaluate("document.querySelector('#p-w_kpi').dataset.zustand = 'ausgefallen'")
    g2_seite.clock.fast_forward(60000)
    assert g2_seite.locator('#p-w_kpi.ks-rot').count() == 1
    assert g2_seite.locator('#g1 > summary .pill.bad').count() == 1


def test_w8_g2_kein_markdown_in_zellen(g2_seite):
    """R10: sichtbare Texte, nicht HTML/Tooltip, dürfen keine Markdown-Syntax zeigen."""
    text = g2_seite.locator('.ks-inhalt').inner_text()
    assert not re.search(r'\*\*|`|\]\(|(?:^|\s)##', text), text
    assert 'Prüfung mit code() und Beleg' in g2_seite.locator('#p-ho_tab').inner_text()


def test_w8_g2_verteilung_als_balken(g2_seite):
    """R13: echte Kategorienwerte, höchstens fünf Balken; Rest bleibt Detail-Link."""
    for ident in ('ho_ev', 'ti_marken', 'ti_notw', 'ro_faelle', 'gl_aus', 'hz_halt', 'hz_alter', 'wv_art'):
        kachel = g2_seite.locator('#p-' + ident)
        # E22: Bereich 1 zeigt alle Arten/Stufen, die anderen weiter Top 5.
        zahl = kachel.locator('.balken').count()
        assert zahl >= 1, ident
        if ident not in ('hz_halt', 'hz_alter', 'wv_art'):
            assert zahl <= 5, ident
        assert kachel.locator('.balken .spur .fuellung').count() == kachel.locator('.balken').count()
        assert kachel.locator('table').count() == 0, ident
        for row in kachel.locator('.balken').all():
            assert row.locator('.num').inner_text().strip()
    assert g2_seite.locator('#p-wv_art a.mehr[href="/wv_art-detail"]').count() == 1


def test_w8_g2_keine_doppelte_beschriftung(g2_seite):
    """R9/R11: keine Zusatz-Überschrift über demselben Kasten, keine rohen Schlüssel."""
    fehler = g2_seite.evaluate("""() => Array.from(document.querySelectorAll('.ber .facts')).flatMap(f => {
      const prev = f.previousElementSibling;
      return prev && prev.tagName === 'H3' &&
        Array.from(f.querySelectorAll('span')).some(s => s.textContent === prev.textContent)
        ? [f.closest('.teil').dataset.id + ': ' + prev.textContent] : [];
    })""")
    assert not fehler, fehler
    text = g2_seite.locator('.ks-inhalt').inner_text()
    assert not re.search(r'\b(?:review_faellig|messweg_fehlt|ausloeser_fehlt|review_unlesbar)\b', text)
    assert 'Skripte gesamt:' not in g2_seite.locator('#p-sk_tab').inner_text()
    # R9: mehrere Kennzahlen stehen nebeneinander, nie ein voller Kachelstreifen.
    boxen = g2_seite.locator('#p-sk_tab .facts > div').evaluate_all(
        'ns => ns.map(n => ({w:n.getBoundingClientRect().width, p:n.closest(".pb").getBoundingClientRect().width,y:n.getBoundingClientRect().y}))')
    assert len(boxen) == 3
    assert all(n['w'] < n['p'] / 2 for n in boxen)
    assert len({n['y'] for n in boxen}) == 1


def test_w8_top5_und_weitere_n_je_kachel(w8_glance):
    """W8 Beispiel 1: Zeilenlimit UND dynamisches N, nicht Optik."""
    url, _ = w8_glance
    for slug in ('uebersicht', 'mein-dashboard'):
        content = http(url + f'/api/pages/{slug}/content/')
        assert 'template:' not in content.lower()
        for ident in W8_DETAILS:
            if ident == 'ro_meld':
                continue  # Feldlisten haben einen eigenen gemeinsamen Zeilenzähler.
            kachel = kachel_html(content, ident)
            tbody = re.search(r'<tbody>(.*?)</tbody>', kachel, re.S)[1]
            assert len(re.findall(r'<tr\b', tbody)) == 5, ident
            assert re.search(r'weitere\s+3\s*·\s*mehr', kachel), ident
            assert f'href="/{ident}-detail"' in kachel, ident
            assert len(Seite(kachel).fenster) <= 5, ident
        for ident, gesamt in [('ro_faelle', 8),
                              ('gl_aus', 8), ('ho_ev', 8)]:
            kachel = kachel_html(content, ident)
            tbody = re.search(r'<tbody>(.*?)</tbody>', kachel, re.S)[1]
            assert len(re.findall(r'<tr>', tbody)) == 5, ident
            assert f'weitere {gesamt - 5} · mehr' in kachel, ident
        quar = kachel_html(content, 'te_quar')
        assert len(re.findall(r'<li>', quar)) == 5
        assert len(Seite(quar).fenster) == 5
        assert 'weitere 11 · mehr' in quar
        # Feldlisten: Handlungsbedarf/Ausgeblieben/Verspätet/Läuft/Chats je 1,
        # plus die acht Fälle. Insgesamt 13 statt nur fünf je Unterliste.
        meld = kachel_html(content, 'ro_meld')
        # W12 E2: Handlungsbedarf ist jetzt eine sieben-spaltige Tabelle;
        # dasselbe Top-5-Budget umfasst Tabellenzeilen UND übrige Listen.
        from bs4 import BeautifulSoup
        meld_dom = BeautifulSoup(meld, 'html.parser')
        assert len(meld_dom.select('tbody tr, li')) == 5
        assert len(meld_dom.select('[data-w12-meldungen] thead th')) == 7
        assert 'weitere 8 · mehr' in meld
        # V7 / Lauf24: a.mehr umfasst jetzt auch die separat geprueften
        # Langfuse-Ziele. Hier bleibt ausschliesslich der W8-Detail-Vertrag.
        for link in re.findall(r'class="mehr" href="(/[^"]+-detail)"', content):
            detail = http(url + '/api/pages' + link + '/content/')
            assert 'template:' not in detail.lower(), link


def _w10_probe_zahlen(probe):
    keys = ['kosten_je_tag_14d', 'kosten_je_modell_7d', 'kosten_je_tagkombination_7d',
            'pruef_urteil_30d', 'fund_bestaetigt_30d', 'urteil_stimmt_mit_zweitpruefer_30d',
            'landen_tests_gruen_30d']
    zahlen = {key: {'daten': probe[key]['daten']} for key in keys}
    tage = zahlen['kosten_je_tag_14d']['daten']
    zahlen['gesamtkosten_7d'] = {'daten': [{'sum_totalCost': sum(r['sum_totalCost'] for r in tage[-8:-1])}]}
    # W12 E1: neue Pflichtreihe auch in den älteren W9/W10-Fixtures.
    zahlen['fund_bestaetigt_je_tag_14d'] = {'daten': []}
    zahlen['merge_scores'] = {'daten': []}
    zahlen['pruef_runden'] = {'daten': [dict(mittel=None, median=None, freigegeben=0, offen=0, beginn=None)]}
    return zahlen


def test_g_langfuse_zahlen_auf_seite(glance, e5b_quellen):
    """G/Z2: echte Glance-Ausgabe aus API-Form-Beleg; kein Optik-Nachweis.

    Naechster Bestand: test_w8_langfuse_angeschlossen_datenalter (nur Pille).
    Neu: Kacheln zeigen Quelle statt Quelle-fehlt, Diagramme 100, Teilfehler
    nie Null. Rueckverfolgung: Plan G '(7) Seiten-Test: Kacheln to_* und
    W10: ke_* und die verbliebenen lf-Kacheln zeigen Zahlen gleich der Quelle (Z2)'.
    """
    from datetime import UTC
    import cockpit_quellen as cq
    from html import unescape
    url, ziel = glance
    pfad = ziel / 'assets/daten/langfuse.json'
    original = pfad.read_text(encoding='utf-8')
    probe = json.loads((ROOT / 'tests/fixtures/cockpit_w9/langfuse_probe.json').read_text(encoding='utf-8'))['abfragen']
    zahlen = _w10_probe_zahlen(probe)
    jetzt = datetime(2026, 12, 13, 13, 32, tzinfo=UTC)
    daten = dict(angeschlossen=True, hinweis='Langfuse', datenstand=jetzt.isoformat(),
                 alter_s=0, veraltet=False, zahlen=zahlen, kacheln=cq._lf_kacheln(zahlen, jetzt))
    huelle = json.loads(original)
    huelle['daten'] = daten
    # H2: mehrere Fixtures zeigen „Verbrauch ohne Preis“. Ein solches Wort
    # beweist keinen Standwechsel nach ke_browser. Auf die eigene Generation
    # aller Langfuse-Kacheln warten, nicht auf Cachezeit oder fremden Text.
    huelle['erzeugt_um'] = datetime.now(UTC).isoformat()
    # W13 E5c: Quelle je Kachel; keine alten Langfuse-Bloecke als Realkosten.
    realpfad = ziel / 'assets/daten/realkosten.json'
    realoriginal = realpfad.read_text(encoding='utf-8')
    real = dict(schema=1, quelle='realkosten', zustand='ok', fehler=None,
                erzeugt_um=huelle['erzeugt_um'], daten=e5b_quellen[0]())
    anzeige = {k: v for k, v in daten['kacheln'].items() if k not in ('ke_woche', 'ke_modelle', 'lf0')}
    anzeige.update({k: real['daten']['kacheln'][k] for k in ('ke_woche', 'ke_modelle', 'lf0')})
    try:
        ce.json_schreiben(pfad, huelle)
        ce.json_schreiben(realpfad, real)
        def eigener_stand():
            from bs4 import BeautifulSoup
            content = http(url + '/api/pages/uebersicht/content/')
            panels = BeautifulSoup(content, 'html.parser').select('.panel[data-quelle="langfuse"], .panel[data-quelle="realkosten"]')
            return content if panels and all(p.get('data-erzeugt') == huelle['erzeugt_um'] for p in panels) else None
        content = warte_auf(eigener_stand, 'G-Zahlen auf eigenem Quellstand fehlen')
        for ident in (*KE_IDS, 'lf0', 'lf1', 'lf3', 'lf_weg'):
            panel = kachel_html(content, ident)
            assert anzeige[ident]['text'] in unescape(panel), ident  # W13 E5c: jeweilige Quelle.
            assert 'Quelle fehlt' not in panel and 'template:' not in panel.lower(), ident
        assert 'Wert zum Listenpreis, keine Rechnung' in kachel_html(content, 'ke_woche')
        assert 'Orca-Scan' in kachel_html(content, 'lf0')  # W13 E5c.
        assert '9.814' in kachel_html(content, 'ke_nein')
        # W13 E5c: keine Prozent-Anteile an gemischten Summen; Modellkreis nur Claude.
        assert 'data-anteil=' not in kachel_html(content, 'lf0')
        assert sum(int(n) for n in re.findall(r'data-anteil="(\d+)"', kachel_html(content, 'ke_modelle'))) == 100
        from playwright.sync_api import sync_playwright
        from tools.cockpit.pruefen_e15 import langfuse_zahlen_vergleich
        browser = os.environ.get('KS_COCKPIT_BROWSER')
        if not browser:
            pytest.skip('bewusst: G-Z2-DOM-Abgleich braucht KS_COCKPIT_BROWSER')
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht#g12')
                page.locator('#p-ke_modelle .ks-lf-text').wait_for(state='attached')
                befunde = langfuse_zahlen_vergleich(page, huelle, real)  # W13 E5c: beide Quellen.
                assert all(b['ok'] for b in befunde.values()), befunde
                # G: Formregeln duerfen die typisierten Tagesbalken nicht
                # durch eine generische Tabelle ohne anteil ersetzen.
                for ident in ('lf0',):
                    panel = page.locator('#p-' + ident)
                    assert panel.locator('.ks-lf-werte>li').count() == len(anzeige[ident]['zeilen'])
                    assert panel.locator('[data-anteil]').count() == 0  # W13 E5c: Mischsumme ohne Prozent.
                for ident in ('lf0', 'lf1', 'lf3', 'lf_weg'):
                    assert page.locator('#p-' + ident).is_visible(), ident
                # Negativkontrolle: der echte Pruefer faengt eine falsche DOM-Zahl.
                page.locator('#p-ke_nein .ks-lf-text').evaluate("n => n.textContent='falsch'")
                # Auch Zeilen zeigen die Hauptzahl; beide verfälschen für echten Gegenbeweis.
                page.locator('#p-ke_nein .ks-lf-werte').evaluate("n=>n.textContent='falsch'")
                assert not langfuse_zahlen_vergleich(page, huelle, real)['ke_nein']['ok']
            finally:
                br.close()
        zahlen['kosten_je_tag_14d'] = {'fehler': 'Attrappe HTTP 503'}
        daten['kacheln'] = cq._lf_kacheln(zahlen, jetzt)
        ce.json_schreiben(pfad, huelle)
        # W13 E5c: Fehler der alten Kosten-API darf die umgestellte Woche nicht treffen.
        content = http(url + '/api/pages/uebersicht/content/')
        assert real['daten']['kacheln']['ke_woche']['text'] in kachel_html(content, 'ke_woche')
        assert '9.814' in kachel_html(content, 'ke_nein')
    finally:
        ce.atomar(pfad, original)
        ce.atomar(realpfad, realoriginal)
        warte_auf(lambda: json.loads(realoriginal)['erzeugt_um'].replace('+', '&#43;') in kachel_html(http(url + '/api/pages/uebersicht/content/'), 'lf0'), 'G-Probe nicht zurückgebaut')


def test_w8_langfuse_ohne_zugang_kasten(w8_glance):
    """W8 Beispiel 4: kein Zahlenersatz, genau ein gemeinsamer Fehlkasten."""
    content = http(w8_glance[0] + '/api/pages/uebersicht/content/')
    panels = [kachel_html(content, ident) for ident in ('lf0', 'lf1', 'lf3', 'lf_weg')]
    # W13 E5c: lf0 ist nicht mehr Langfuse-Fehlkasten; die eigene Quelle bleibt
    # sichtbar. Die nicht angeschlossenen Reserve-Kacheln erfinden keine Zahlen.
    assert 'data-quelle="realkosten"' in panels[0] and 'Orca-Scan' in panels[0]
    assert all('nicht angeschlossen' in p for p in panels[1:])
    assert not any(re.search(r'class="(?:num|facts)"|<meter', p) for p in panels[1:])
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Echte Sichtbarkeitsprobe braucht KS_COCKPIT_BROWSER'
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.goto(w8_glance[0] + '/uebersicht#g12')
            page.locator('#g12[open]').wait_for(state='attached', timeout=BUDGET * 1000)
            assert page.locator('#p-lf0').is_visible()
            for ident in ('lf1', 'lf3', 'lf_weg'):
                assert not page.locator('#p-' + ident).is_visible(), ident
            # Alte Baukasten-Kennungen bleiben auswählbar und nicht leer.
            page.goto(w8_glance[0] + '/mein-dashboard')
            page.locator('.chip[data-id="lf1"]').click()
            assert page.locator('#dgrid [data-id="lf1"]').is_visible()
            assert 'Anschluss und Datenstand' in page.locator('#dgrid [data-id="lf1"]').inner_text()
        finally:
            br.close()


@pytest.mark.parametrize('alter_s,gelb', [(899, False), (900, True)])
def test_w8_langfuse_angeschlossen_datenalter(glance, alter_s, gelb, e5b_quellen):
    """W8 E: echte Glance-Pille genau an der W5-Grenze; kein Live-Zugang."""
    from datetime import UTC, timedelta
    url, ziel = glance
    # W13 E5c: lf0 zeigt Orca-Scan, nicht Langfuses Minuten-Bucket.
    import cockpit_realkosten_quelle as rq
    pfad = ziel / 'assets/daten/realkosten.json'
    original = pfad.read_text(encoding='utf-8')
    jetzt = datetime.now(UTC)
    stand = (jetzt - timedelta(seconds=alter_s)).isoformat()
    lauf, c, _, _ = e5b_quellen
    c['stand'] = stand
    r = lauf()
    r['kacheln'] = rq.kacheln(r, jetzt=jetzt)
    huelle = dict(schema=1, quelle='realkosten', zustand='ok', fehler=None, erzeugt_um=jetzt.isoformat(), daten=r)
    try:
        ce.json_schreiben(pfad, huelle)
        # Eigener 1-s-Cache je Kachel: auf die gelesene warten; Budget/Takt unveraendert.
        content = warte_kachel(url, 'lf0', stand.replace('+', '&#43;'), 'Orca-Scan fehlt')
        panel = kachel_html(content, 'lf0')
        assert ('class="pill warn"' in panel) is gelb
        assert 'Datenalter:' in panel and 'Orca-Scan' in panel  # W13 E5c.
        # W13 E5d: zweite Quelle meldet ihren fehlenden Anschluss unabhaengig
        # vom hier gesunden Orca-Scan; der Kostenblock selbst bleibt lesbar.
        from bs4 import BeautifulSoup
        dom = BeautifulSoup(panel, 'html.parser')
        status = dom.select_one('.ks-langfuse-status')
        assert status and 'Handgriff bei Hans' in status.get_text()
        status.decompose()
        assert not dom.select('.nolese')
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: json.loads(original)['erzeugt_um'].replace('+', '&#43;') in kachel_html(http(url + '/api/pages/uebersicht/content/'), 'lf0'), 'Realkosten-Probe nicht zurückgebaut')


def test_w21_langfuse_wartet_auf_lf0(tmp_path, monkeypatch, e5b_quellen):
    """W21-A1: echter W8-Ablauf, aber lf0 kommt einen HTTP-Abruf spaeter.

    Der benachbarte W8-Test erzwingt keinen Kachelversatz; hier fehlt auf
    altem Stand die gelbe Pille. Kein Glance-/Rendering-Nachweis.
    """
    # W13 E5c: derselbe Cacheversatz-Schutz mit der neuen lf0-Quelle.
    pfad = tmp_path / 'assets/daten/realkosten.json'
    pfad.parent.mkdir(parents=True)
    original = json.dumps({'erzeugt_um': 'alt', 'daten': {'claude': {'stand': None}}})
    pfad.write_text(original, encoding='utf-8')
    abrufe = []

    def antwort(url):
        assert url == 'http://attrappe/api/pages/uebersicht/content/'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        if not huelle['daten']['claude']['stand']:
            return '<section data-id="lf0">alt</section>'
        abrufe.append(url)
        stand = huelle['daten']['claude']['stand'].replace('+', '&#43;')
        panel = ('alter Stand' if len(abrufe) == 1 else
                 # W13 E5d: W8-Konsument sieht daneben den getrennten LF-Status.
                 stand + ' <span class="pill warn">Datenalter: Orca-Scan</span>'
                 '<div class="ks-langfuse-status"><div class="nolese">Handgriff bei Hans</div></div>')
        return (f'<section data-id="ke_nein">{stand}</section>'
                f'<section data-id="lf0">{panel}</section>')

    monkeypatch.setitem(globals(), 'http', antwort)
    test_w8_langfuse_angeschlossen_datenalter(('http://attrappe', tmp_path), 900, True, e5b_quellen)
    assert len(abrufe) == 2
    assert pfad.read_text(encoding='utf-8') == original


def test_w8_alterspille_wird_live_gelb(glance, e5b_quellen):
    """K5: Rendern reicht nicht; bestehender Uhr-Takt muss warn nachziehen.

    Nächster Bestand: test_w8_langfuse_angeschlossen_datenalter prüft nur
    den Renderzeitpunkt. Hier echte Glance/JS mit gesteuerter Browser-Uhr.
    """
    from playwright.sync_api import sync_playwright
    from datetime import UTC
    url, ziel = glance
    # W13 E5c: weiterhin echte Live-Uhr, nun mit Orcas Scan aus echten Quellen-Fixtures.
    import cockpit_realkosten_quelle as rq
    pfad = ziel / 'assets/daten/realkosten.json'
    original = pfad.read_text(encoding='utf-8')
    jetzt = datetime.now(UTC)
    stand = jetzt.isoformat()
    lauf, c, _, _ = e5b_quellen
    c['stand'] = stand
    r = lauf()
    r['kacheln'] = rq.kacheln(r, jetzt=jetzt)
    huelle = dict(schema=1, quelle='realkosten', zustand='ok', fehler=None, erzeugt_um=stand, daten=r)
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Echte Uhr-Probe braucht KS_COCKPIT_BROWSER'
    try:
        ce.json_schreiben(pfad, huelle)
        warte_auf(lambda: stand.replace('+', '&#43;') in http(url + '/api/pages/uebersicht/content/'), 'Datenstand fehlt')
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.add_init_script("""window.__clock=Date.now(); Date.now=()=>window.__clock;
                  window.__uhrTakte=[];
                  window.__uhr=()=>window.__uhrTakte.forEach(fn=>fn());
                  const interval=window.setInterval;
                  window.setInterval=(fn,ms,...args)=>{
                    if(ms===60000){window.__uhrTakte.push(()=>fn(...args));return ms;}
                    return interval(fn,ms,...args);
                  };""")
                page.goto(url + '/uebersicht')
                # Glance hat ebenfalls Minutentimer: alle Takte behalten,
                # statt den Cockpit-Takt lastabhängig überschreiben zu lassen.
                page.wait_for_function("window.__uhrTakte.length && document.querySelector('#p-lf0 [data-laufzeit]') && document.documentElement.classList.contains('js')")
                # 899/900 s: bestehende W5-Grenze; kein Warten auf Echtzeit.
                for sekunden, warn in [(899, False), (900, True), (960, True)]:
                    result = page.evaluate("""s=>{
                      const n=document.querySelector('#p-lf0 [data-laufzeit]');
                      window.__clock=Date.parse(n.dataset.laufzeit)+s*1000;
                      window.__uhr();
                      return {text:n.textContent,warn:n.parentElement.classList.contains('warn')};
                    }""", sekunden)
                    assert result == {'text': f'vor {sekunden // 60} min', 'warn': warn}
                # Attribut ist die Quelle, keine im JS duplizierte 15-min-Grenze.
                assert page.evaluate("""()=>{
                  const n=document.querySelector('#p-lf0 [data-laufzeit]');
                  n.dataset.warnAbS='1800'; window.__uhr();
                  return n.parentElement.classList.contains('warn');
                }""") is False
            finally:
                br.close()
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: json.loads(original)['erzeugt_um'].replace('+', '&#43;') in kachel_html(http(url + '/api/pages/uebersicht/content/'), 'lf0'), 'Realkosten-Probe nicht zurückgebaut')


def test_w8_ticket_detail_kommentare_hinweis(w8_glance):
    """K4: Einschränkung bleibt direkt beim betroffenen Ticket sichtbar."""
    url, ziel = w8_glance
    pfad = ziel / 'assets/daten/tickets.json'
    original = json.loads(pfad.read_text(encoding='utf-8'))
    huelle = json.loads(json.dumps(original))
    hinweis = 'W8-Probe: Kommentare dieses Tickets nicht vollständig gelesen'
    huelle['daten']['zuletzt'][0]['kommentare_hinweis'] = hinweis
    try:
        ce.json_schreiben(pfad, huelle)
        warte_auf(lambda: hinweis in http(url + '/api/pages/uebersicht/content/'), 'Fenster-Hinweis fehlt')
        # Glance cached jede Detailseite unabhängig (bestehender V8: 1 s).
        content = warte_auf(lambda: (s if hinweis in (s := http(url + '/api/pages/ti_zuletzt-detail/content/')) else None), 'Detail-Hinweis fehlt')
        assert hinweis in kachel_html(content, 'ti_zuletzt')
    finally:
        ce.json_schreiben(pfad, original)


def test_w8_ticketlinks_haben_ziel(w8_glance):
    """K1: Link-Ziele, nicht die fachliche Identität des Tickets."""
    content = http(w8_glance[0] + '/api/pages/uebersicht/content/')
    ids = set(re.findall(r'\bid="([^"]+)"', content))
    links = re.findall(r'<a\b[^>]*class="[^"]*\btk\b[^"]*"[^>]*>', content)
    assert links
    for tag in links:
        href = re.search(r'href="([^"]+)"', tag)
        assert href, tag
        ziel = href[1]
        if ziel.startswith('#'):
            assert ziel[1:] in ids, ziel
        else:
            assert re.fullmatch(r'https://github\.com/Hans-Henschel/kalter-stern/issues/\d+', ziel), ziel


# Parametrisiert: test_w8_zielform_je_kachel laeuft als [zahlen] und [blockfehler] (alte ID ohne Parameter abgemeldet).
@pytest.fixture(params=['zahlen', 'blockfehler'])
def g_zielform(request, w8_glance, e5b_quellen):
    """G-Vertrag mit belegter API-Form; Quelle nach jeder Variante zurückbauen."""
    import cockpit_quellen as cq
    from html import unescape
    url, ziel = w8_glance
    pfad = ziel / 'assets/daten/langfuse.json'
    original = pfad.read_text(encoding='utf-8')
    probe = json.loads((ROOT / 'tests/fixtures/cockpit_w9/langfuse_probe.json').read_text(encoding='utf-8'))['abfragen']
    zahlen = _w10_probe_zahlen(probe)
    jetzt = datetime(2026, 12, 13, 13, 32, tzinfo=timezone.utc)
    if request.param == 'blockfehler':
        # Eigener gesetzter Takt: Polling darf keine gecachte Zahlen-Variante akzeptieren.
        jetzt = jetzt.replace(second=1)
        zahlen['kosten_je_tag_14d'] = {'fehler': 'Zielform-Probe HTTP 503'}
        zahlen['fund_bestaetigt_30d'] = {'fehler': 'Zielform-Probe Score HTTP 503'}
    # W13 E5c: drei Kacheln gegen echte Realkosten-Fixtures statt Langfuse.
    if request.param == 'blockfehler':
        e5b_quellen[2].update(lesbar=False, hinweis='Zielform-Probe HTTP 503', tage={}, heute={})
    realpfad = ziel / 'assets/daten/realkosten.json'
    realoriginal = realpfad.read_text(encoding='utf-8')
    real = dict(schema=1, quelle='realkosten', zustand='ok', fehler=None,
                erzeugt_um=jetzt.isoformat(), daten=e5b_quellen[0]())
    kacheln = cq._lf_kacheln(zahlen, jetzt)
    altkacheln = dict(kacheln)
    kacheln.update({k: real['daten']['kacheln'][k] for k in ('ke_woche', 'ke_modelle', 'lf0')})
    huelle = json.loads(original)
    huelle.update(erzeugt_um=jetzt.isoformat(), versuch_um=jetzt.isoformat())
    huelle['daten'] = dict(angeschlossen=True, hinweis='Langfuse',
                          datenstand=jetzt.isoformat(), alter_s=0, veraltet=False,
                          zahlen=zahlen, kacheln=altkacheln)
    try:
        ce.json_schreiben(pfad, huelle)
        ce.json_schreiben(realpfad, real)
        def bereit():
            content = http(url + '/api/pages/uebersicht/content/')
            # Jeder G-Block muss denselben Takt tragen, nicht nur der erste.
            return content if all(jetzt.isoformat() in unescape(kachel_html(content, ident))
                                  for ident in kacheln) else None
        content = warte_auf(bereit, 'G-Zielform-Takt fehlt')
        yield content, kacheln, jetzt.isoformat()
    finally:
        ce.atomar(pfad, original)
        ce.atomar(realpfad, realoriginal)
        warte_auf(lambda: json.loads(realoriginal)['erzeugt_um'].replace('+', '&#43;') in kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'lf0'), 'G-Zielform nicht zurückgebaut')


def test_w8_zielform_je_kachel(w8_glance, g_zielform):
    """W8 B / G: Zielformen, Quellzahlen und Fehlergründe, keine Optik-Abnahme.

    V7: Achsenwechsel Etappe G ersetzt Quelle-fehlt für to_*/lf*, nicht
    Stand-/Zahlen-/Fehler-Zusicherung; W10 ersetzt die acht entfallenen Entwurf-IDs.
    Rückverfolgung: Nachbesserung Runde 3: 'mit gleich starker Prüfung
    (Daten sichtbar, Stand, „nicht abgerufen: <Grund>“ bei Blockfehler,
    Grund-Text bei Nicht-Lieferbarem)'.
    """
    from html import unescape
    content, g_kacheln, stand = g_zielform
    css = (VORLAGE / 'assets/cockpit.css').read_text(encoding='utf-8')
    assert re.search(r'\.facts b\{[^}]*font-size:22px', css)
    assert re.search(r'\.ph h2\{[^}]*font-size:13\.5px', css)
    assert re.search(r'\.ds\{[^}]*font-size:10\.5px', css)
    for w in teile(config_lesen()):
        o = w['options']
        ident = o['teil']
        if ident == 'ht_tafel':
            continue  # Auftrag: A separat, allgemeine Grenze bereits geprüft.
        html = kachel_html(content, ident)
        # Modale sind Details, keine sichtbaren Startseiten-Zeilen.
        html = re.sub(r'<div class="mdl".*?</div></div></div>', '', html, flags=re.S)
        if ident in g_kacheln:
            karte = g_kacheln[ident]
            assert 'class="ds"' in html, ident
            # W13 E5c: eigener Orca-Scan/Preisstand statt Langfuse-Minuten-Bucket.
            if ident in ('ke_woche', 'ke_modelle', 'lf0'):
                assert karte['datenalter'] in unescape(html) and f'Abruf {stand}' in unescape(html), ident
            else:
                assert f'Datenstand {stand}' in unescape(html) and f'Abruf {stand}' in unescape(html), ident
            assert 'Quelle fehlt seit' not in html, ident
            if karte['fehler']:
                assert 'class="nolese"' in html, ident
                assert 'nicht abgerufen: ' + karte['fehler'] in unescape(html), ident
                assert 'ks-lf-text' not in html and 'ks-lf-werte' not in html, ident
            else:
                assert karte['text'] and karte['text'] in unescape(html), ident
                if karte['nicht_lieferbar']:
                    assert 'class="nolese"' in html and not karte['zeilen'], ident
                else:
                    # E3 Bereich 7: gleiche Hauptzahl plus kurz/lang aus Entwurf.
                    from bs4 import BeautifulSoup
                    zahl = BeautifulSoup(html, 'html.parser').select_one('.ks-lf-text')
                    assert zahl and zahl.get_text(strip=True) == karte['text'], ident
                    if o['bereich'] == 7:
                        assert ('kurz' if len(karte['text']) <= 14 else 'lang') in zahl['class'], ident
                        assert zahl['title'] == karte['text'], ident
                zeilen = re.findall(r'<li\b[^>]*>(.*?)</li>', html, re.S)
                assert len(zeilen) == len(karte['zeilen']), ident
                for zeile, erwartet in zip(zeilen, karte['zeilen'], strict=True):
                    assert erwartet['name'] in unescape(zeile), (ident, erwartet)
                    if 'fehler' in erwartet:
                        assert 'class="nolese"' in zeile, ident
                        assert 'nicht abgerufen: ' + erwartet['fehler'] in unescape(zeile), ident
                        assert '<b>' not in zeile, ident
                    else:
                        wert = erwartet['wert'] if 'wert' in erwartet else erwartet['anzahl']
                        # Glance escaped '+' in W10-Trends/Restnamen; Vergleich des Textes bleibt exakt.
                        assert f'<b>{wert}</b>' in unescape(zeile), (ident, erwartet)
                        if 'n' in erwartet:
                            assert f'(n {erwartet["n"]})' in zeile, ident
            if ident == 'lf_weg':
                assert 'Nicht lieferbar:' in html, ident
        elif ident in RK_IDS:
            # W13 E5c/A: Konten/Tatsache sind eigene Bloecke, keine Eintragsliste;
            # nur die direkten Anbieterzeilen unterliegen der Top-5-Grenze.
            from bs4 import BeautifulSoup
            panel = BeautifulSoup(html, 'html.parser')
            assert len(panel.select('.pb > .rk-zeilen > li')) <= 5, ident
            assert panel.select_one('.rk-kopf'), ident
        elif ident in {'w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi'}:
            # V7: W9 D2(3) ersetzt kleine facts durch Entwurf-KPI, nicht die
            # Zahlen/Stand-Zusicherung; neue Form strenger separat im Browser.
            assert 'class="kpi-inhalt"' in html and 'class="big num"' in html, ident
            assert 'class="ds"' in html and 'class="mini-balken"' not in html, ident
            assert not re.search(r'<(?:ul|ol|table)\b', html), ident
        elif ident in {'te_ci', 'te_mut'}:
            # E3 Bereich 6: Stand wurde nur in den Kopf verschoben.
            assert 'class="facts"' in html and 'class="ds kopfstand"' in html, ident
            assert 'title="Stand ' in html and 'class="ks-alter"' in html, ident
            assert not re.search(r'<(?:ul|ol|table)\b', html), ident
        else:
            # V7: D2(6) aendert nur die fuenf Kennzahl-Kaesten zu Ampel-Zeilen.
            # Sie sind keine Eintragsliste; Zahl/Grund/Pille separat gegen Quelle
            # in test_d2_vergessen_ampelzeilen_mit_grund, Top-5 fuer Hinweise bleibt.
            if ident == 'vg_liste':
                assert html.count('class="fund-grund"') == 5
                # V7 E4: kennzahlen ist eine zusätzliche Layoutklasse; nur die
                # separat quellgeprüften Fund-Kategorien aus dem Top5-Budget nehmen.
                html = re.sub(r'<ul class="vergessen(?: [^"]*)?">.*?</ul>', '', html, flags=re.S)
            rows = len(re.findall(r'<tbody>.*?</tbody>', html, re.S))
            if rows:
                rows = sum(len(re.findall(r'<tr\b', body)) for body in re.findall(r'<tbody>(.*?)</tbody>', html, re.S))
            rows += len(re.findall(r'<li\b', html))
            # kv innerhalb einer Zeile ist deren Felddarstellung, keine weitere Zeile.
            assert rows <= 5, (ident, rows)


def test_w8_datenstand_je_kachel(w8_glance):
    """W8-A1b: jedes Daten-Panel hat .ds samt Alter; Quellalter nicht bewertet."""
    content = http(w8_glance[0] + '/api/pages/uebersicht/content/')
    for widget in teile(config_lesen()):
        if widget['options']['art'] == 'hinweis':
            continue  # Hinweis-Kacheln sind erst Gegenstand von Teil 2.
        ident = widget['options']['teil']
        # W12 E3: Stand darf im Kachelkopf die zweite Klasse kopfstand tragen.
        assert re.search(r'class="ds(?: kopfstand)?"[^>]*>.*?class="ks-alter"',
                         kachel_html(content, ident), re.S), ident


def test_w8_keine_schreibwege():
    """W8-A2b: alle Seiten, auch neue Details; keine externen Schreibwege geprüft."""
    for page in config_lesen()['pages']:
        for w in page['columns'][0]['widgets']:
            _w9_nur_lese_widget(w)
            assert not re.search(r'<form\b|fetch\s*\(|XMLHttpRequest|sendBeacon|\bPOST\b',
                                 w['template'], re.I)


def test_w8_detailseite_vollstaendig(w8_glance):
    """W8 Etappe B: echte Detail-Endpunkte, alle Zeilen statt Startseiten-Soll."""
    url, _ = w8_glance
    for ident in W8_DETAILS:
        content = http(url + f'/api/pages/{ident}-detail/content/')
        kachel = kachel_html(content, ident)
        assert 'template:' not in content.lower()
        assert Seite(kachel).fenster == [], ident
        assert 'class="mehr"' not in kachel, ident
        if ident in {'hg_tab', 'w_tab', 'wv_tab', 'hz_prot', 'ti_zuletzt', 'ro_tab', 'gl_tab', 'ro_meld', 'ho_tab', 'sk_tab'}:
            # W14 E9: auch Hooks/Skripte am neuen Listen-Ort; dieselben acht Quellzeilen und alle Quellplätze.
            from bs4 import BeautifulSoup
            dom = BeautifulSoup(kachel, 'html.parser')
            assert len(dom.select('.detail-liste .dl-eintrag')) == 8
            assert sorted(int(e['data-pos']) for e in dom.select('.dl-eintrag')) == list(range(8))
        else:
            tbody = re.search(r'<tbody>(.*?)</tbody>', kachel, re.S)[1]
            # Ergänzungszeilen enthalten weitere Felder desselben Datensatzes,
            # keine zusätzlichen Quell-Datensätze; sie bleiben sichtbar geprüft.
            assert len(re.findall(r'<tr>', tbody)) == 8, ident
        if ident == 'ro_meld':
            # E7: Text und Ortszeit jeder Quellzeile müssen im selben Volltext stehen, nicht bloß irgendwo gezählt.
            from bs4 import BeautifulSoup
            eintraege = BeautifulSoup(kachel, 'html.parser').select('.dl-eintrag')
            for i, eintrag in enumerate(eintraege):
                assert 'Vollständiger Falltext' in eintrag.select_one('.dl-volltext').get_text(), i
    # W14 E8: dieselben 16 Quarantäne-Zeilen (Dateien + Einzeltests) jetzt als native Details mit allen Quellplätzen.
    from bs4 import BeautifulSoup
    quar = kachel_html(http(url + '/api/pages/te_quar-detail/content/'), 'te_quar')
    quar_dom = BeautifulSoup(quar, 'html.parser')
    assert len(quar_dom.select('.detail-liste .dl-eintrag')) == 16
    assert sorted(int(e['data-pos']) for e in quar_dom.select('.dl-eintrag')) == list(range(16))
    assert Seite(quar).fenster == []


def test_echte_glance_templates_escape_kommentare_und_fenster(glance):
    url, _ = glance
    content = http(url + "/api/pages/uebersicht/content/")
    seite = Seite(content)
    assert len(seite.teile) == TEILZAHL
    assert "alert('kein HTML')" not in content  # HTML-Entitäten, nie ein ausführbares Script.
    assert "&lt;script&gt;" in content
    assert "Quelle liefert dazu nichts" in content
    assert "error parsing" not in content.lower() and "template:" not in content.lower()
    assert len(seite.fenster) == fensterzahl(probedaten())
    assert len(set(seite.fenster)) == fensterzahl(probedaten())
    assert [k for k, _ in seite.kommentare] == ["K3", "K2", "K1"]
    assert "m-t2818" in seite.fenster
    for t in seite.teile:
        if t["data-quelle"]:
            assert "data-erzeugt" in t
        else:
            assert "data-erzeugt" not in t


def kachel_html(content, ident):
    # W14 E2: Volltext enthält eigene <section>; das erste </section> ist
    # nicht mehr das Panel-Ende. Exakten Quelltext behalten (Vorher/Nachher),
    # aber verschachtelte Sections auszählen statt den Rest still abzuschneiden.
    start = re.search(r'<section\b[^>]*\bdata-id="' + re.escape(ident) + r'"[^>]*>', content)
    if start is None:
        raise StopIteration(ident)
    tiefe = 1
    for tag in re.finditer(r'</?section\b[^>]*>', content[start.end():]):
        tiefe += -1 if tag.group().startswith('</') else 1
        if tiefe == 0:
            return content[start.start():start.end() + tag.end()]
    raise AssertionError('Panel-Ende fehlt: ' + ident)


def warte_kachel(url, ident, marke, meldung):
    """Fehlende oder noch alte Kacheln sind noch kein lesbarer Stand."""
    def lesen():
        content = http(url + '/api/pages/uebersicht/content/')
        try:
            panel = kachel_html(content, ident)
        except StopIteration:
            return None
        return content if marke in panel else None
    return warte_auf(lesen, meldung)


@pytest.fixture
def glance_routinen(glance):
    pfad = glance[1] / 'assets/daten/routinen.json'
    original = pfad.read_text(encoding='utf-8')
    yield glance
    pfad.write_text(original, encoding='utf-8')
    zeit = json.loads(original)['erzeugt_um'].replace('+', '&#43;')
    warte_auf(lambda: f'data-erzeugt="{zeit}"' in kachel_html(
        http(glance[0] + '/api/pages/uebersicht/content/'), 'ro_alle'), 'E21-Rueckbau nicht gelesen')


def e21_kacheln(glance, daten, *, ohne_daten=False):
    zeit = datetime.now(timezone.utc).isoformat()
    if not ohne_daten:
        ce.schema_pruefen('routinen', daten)
    ce.json_schreiben(glance[1] / 'assets/daten/routinen.json', dict(
        schema=1, quelle='routinen', erzeugt_um=None if ohne_daten else zeit,
        versuch_um=zeit, zustand='ausgefallen' if ohne_daten else 'ok', dauer_s=0.1,
        fehler=dict(art='ungueltig', text='Probe fehlt', seit=zeit) if ohne_daten else None,
        daten=None if ohne_daten else daten))
    def lesen():
        content = http(glance[0] + '/api/pages/uebersicht/content/')
        a, b = [kachel_html(content, k) for k in ('ro_alle', 'ro_nachholen')]
        marke = 'noch keine Daten' if ohne_daten else f'data-erzeugt="{zeit.replace("+", "&#43;")}"'
        return (a, b) if marke in a and marke in b else None
    return warte_auf(lesen, 'E21-Kacheln lesen neue Huelle nicht')


def test_ro_alle_und_ro_nachholen_lesen_vorhandene_felder_oder_quelle_fehlt(glance_routinen):
    for k in ('ro_alle', 'ro_nachholen'):
        widget = next(w for w in teile(config_lesen()) if w['options']['teil'] == k)
        assert widget['url'].endswith('/routinen.json')
    a, b = e21_kacheln(glance_routinen, None, ohne_daten=True)
    assert all('Quelle ausgefallen' in k and 'noch keine Daten' in k for k in (a, b))
    assert '7 Tage: 0' not in b


@pytest.mark.parametrize('zustand,ergebnis,klasse', [
    ('fehlgeschlagen', 'gescheitert', 'ks-fehler'), ('gestoppt', 'unbekannt', 'ks-fehler'),
    ('fehlt', 'unbekannt', 'ks-fehler'), ('unbekannte Aufgabe', 'unbekannt', 'ks-fehler'),
    ('nicht_messbar', 'unbekannt', 'nolese'), ('wartet_auf_orca', 'unbekannt', 'nolese'),
    ('ausgeschaltet', 'unbekannt', 'nolese'), ('kein_termin_im_fenster', 'unbekannt', 'nolese'),
    ('nachgeholt', 'gelungen', None)])
def test_ro_alle_zeilenfarbe_rot_grau_und_strich_statt_null(glance_routinen, zustand, ergebnis, klasse):
    daten = probedaten()['routinen']
    r = daten['alle_routinen'][0]
    r.update(zustand=zustand, ergebnis=ergebnis, bot=None, takt=None, dauer_ms=None,
             naechster_lauf=None, letzter_lauf=None, grund=None)
    a, _ = e21_kacheln(glance_routinen, daten)
    tr = re.findall(r'<tbody>\s*(<tr.*?</tr>)', a, re.S)[0]
    assert ('class="' + klasse + '"' in tr.split('>')[0]) if klasse else 'class=' not in tr.split('>')[0]
    assert '<span class="nolese">–</span>' in tr and '<td>0' not in tr
    assert 'href="#m-' not in a


def test_ro_alle_dauer_und_grund_aus_details_gerendert(glance_routinen):
    daten = probedaten()['routinen']
    daten['alle_routinen'][0].update(dauer_ms=4000, grund='Messgrund aus der Karte')
    a, _ = e21_kacheln(glance_routinen, daten)
    # W12 E3: Ergebnis zuletzt, Dauer/Grund nach ihren Kopf-Namen zuordnen.
    from bs4 import BeautifulSoup
    table = BeautifulSoup(a, 'html.parser').select_one('table')
    kopf = [h.get_text(strip=True) for h in table.select('th')]
    zellen = [c.get_text(' ', strip=True) for c in table.select('tbody tr')[0].select('td')]
    assert len(zellen) == len(kopf)
    assert dict(zip(kopf, zellen, strict=True))['Dauer'] == '4 s'
    assert dict(zip(kopf, zellen, strict=True))['Grund'] == 'Messgrund aus der Karte'
    optionen = next(w['options'] for w in teile(config_lesen()) if w['options']['teil'] == 'ro_alle')
    assert len(zellen) == len(optionen['lesbar_spalten'])


def test_ro_nachholen_positive_siebentagezeile_mit_allen_zaehlwerten(glance_routinen):
    """M22: echte Glance-Objektabfrage darf keinen Zaehler verlieren/tauschen."""
    from html import unescape
    daten = probedaten()['routinen']
    daten.update(orca_erreichbar=True, orca_grund=None,
                 nachholen_7d=dict(puenktlich=2, nachgeholt=3, uebersprungen=5,
                                  fehlgeschlagen=7, nicht_messbar=11))
    _, b = e21_kacheln(glance_routinen, daten)
    zeilen = [unescape(re.sub(r'<[^>]+>', '', p)).strip()
              for p in re.findall(r'<p\b[^>]*>(.*?)</p>', b, re.S)]
    assert 'Orca: offen' in zeilen
    assert ('7 Tage: 2 pünktlich · 3 nachgeholt · 5 übersprungen · 7 fehlgeschlagen '
            '(ohne ausstehende, laufende, ausgebliebene und 11 nicht messbare Termine)') in zeilen
    assert '7 Tage: nicht messbar' not in b


def test_ro_nachholen_nicht_erreichbar_ist_nicht_messbar_nie_null(glance_routinen):
    daten = probedaten()['routinen']
    daten.update(orca_erreichbar=False, orca_grund='Orca nicht erreichbar: runtime.reachable != true', nachholen_7d=None)
    _, b = e21_kacheln(glance_routinen, daten)
    assert 'Orca: nicht erreichbar' in b and '7 Tage: nicht messbar' in b
    assert '7 Tage: 0' not in b and 'class="ks-fehler"' not in b


@pytest.mark.parametrize('erreichbar', [True, None])
@pytest.mark.parametrize('praefixe', [1, 2])
def test_ro_nachholen_karte_nicht_lesbar_ist_neutral_und_sagt_nur_bei_belegtem_check_nicht_erreichbar(glance_routinen, erreichbar, praefixe):
    # M23: auch das historische doppelte Fehlerformat von _orca_json -> karte_lesen.
    daten = probedaten()['routinen']
    daten.update(orca_erreichbar=erreichbar,
                 orca_grund='Orca nicht erreichbar: ' * praefixe + 'automations ist keine Objektliste',
                 nachholen_7d=None)
    _, b = e21_kacheln(glance_routinen, daten)
    assert 'Karte nicht lesbar · automations ist keine Objektliste' in b
    assert 'Orca nicht erreichbar:' not in b and 'Orca: nicht erreichbar' not in b
    assert '7 Tage: nicht messbar' in b and 'class="ks-fehler"' not in b


def test_ro_nachholen_unvollstaendige_zaehlung_nennt_nicht_karte_unlesbar(glance_routinen):
    """M17: gelesene Karte mit unbewertbarer Einzelzeile bleibt als solche erkennbar."""
    daten = probedaten()['routinen']
    daten.update(orca_erreichbar=True, nachholen_7d=None,
                 orca_grund='7-Tage-Zählung unvollständig: probe: Historie fehlt')
    _, b = e21_kacheln(glance_routinen, daten)
    assert '7-Tage-Zählung unvollständig · probe: Historie fehlt' in b
    assert 'Karte nicht lesbar' not in b and 'Orca: nicht erreichbar' not in b
    assert '7 Tage: nicht messbar' in b and '7 Tage: 0' not in b


def test_audit_fest_an_exakt_und_quarantaene_hinweis_gerendert(glance, monkeypatch):
    """Echter Konsument: keine Teilzeichenketten-Zusicherung für Fest an."""
    from html import unescape
    import cockpit_quellen as cq
    url, ziel = glance
    pfade = [ziel / "assets/daten/halte.json", ziel / "assets/daten/tests_quarantaene.json"]
    originale = {p: p.read_text(encoding="utf-8") for p in pfade}
    monkeypatch.setattr(cq, "aufruf", lambda args: "Offen in der Abhak-Ansicht: 0\n")
    daten = cq.halte()
    erwartet = "Fest an: " + ", ".join(daten["grundstellung"]["fest_an"])
    try:
        halte = json.loads(originale[pfade[0]])
        halte["daten"].update(daten)
        ce.json_schreiben(pfade[0], halte)
        quar = json.loads(originale[pfade[1]])
        quar.update(defekte_anzahl=2, defekte_zeilen=[3, 7],
                    hinweise=["Quarantäne Zeile 3: kaputt", "Quarantäne Zeile 7: doppelt"])
        ce.json_schreiben(pfade[1], quar)

        def aktuell():
            content = http(url + "/api/pages/uebersicht/content/")
            fest = re.search(r'<span class="ks-fest-an">(.*?)</span>', kachel_html(content, "ht_tafel"), re.S)
            q = kachel_html(content, "te_quar")
            return (fest is not None and unescape(fest[1]) == erwartet
                    and "2 defekte Zeilen" in q and all(h in q for h in quar["hinweise"]))

        from _warten import warte_bis
        # V2/V8: bis zum großzügigen Quellbudget auf den 1-s-Cache warten.
        warte_bis(aktuell, deckel_s=BUDGET, meldung="Halte-Liste oder Quarantäne-Hinweise nicht übernommen")
        assert aktuell()
    finally:
        for p, text in originale.items():
            ce.atomar(p, text)


@pytest.mark.parametrize("listenstand", ["2026-10-22T12:00:00+00:00", None])
def test_audit_messgroesse_listenstand_und_links_echt(glance, tmp_path, listenstand):
    """Unterscheidbare Werte: der falsche Speicher-Tacho kann nicht grün werden.

    V8: 1 s Widget-Cache, Quelle W2-Messung; zustandsabhängig bis V2=120 s
    pollen, damit alle betroffenen Kacheln frisch sind, nie starr schlafen.
    """
    from html import unescape
    url, ziel = glance
    originale = {}
    try:
        for quelle in ("system", "tests_quarantaene", "hooks_skripte"):
            pfad = ziel / "assets/daten" / (quelle + ".json")
            originale[pfad] = pfad.read_text(encoding="utf-8")
            huelle = json.loads(originale[pfad])
            if quelle == "system":
                huelle["daten"].update(cpu_prozent=12.34,
                    speicher_commit_prozent=98.76, zeit_ueber_90_24h_prozent=6.78)
            elif quelle == "tests_quarantaene":
                huelle["daten"]["liste_geaendert"] = listenstand
            else:
                # G2 R9: derselbe Katalog-Gesamtwert steht jetzt einmal im
                # Einträge-Kasten, nicht zusätzlich im alten Skripte-Absatz.
                huelle["daten"]["eintraege_gesamt"] = 432
            ce.json_schreiben(pfad, huelle)

        def uebernommen():
            text = http(url + "/api/pages/uebersicht/content/")
            le = kachel_html(text, "le_tacho")
            sy = kachel_html(text, "sy_tacho")
            quar = kachel_html(text, "te_quar")
            stand_ok = ('datetime="' + listenstand + '"' in unescape(quar)
                        if listenstand is not None else
                        'Stand der Liste: Quelle liefert dazu nichts' in quar)
            # V7 / D2(8): die Zahl steht nur noch einmal (gerundet im SVG).
            # Unterscheidbare Rohwerte direkt am jeweiligen echten Tacho halten
            # den Messgroessen-Test streng; kein zweites unsichtbares b als Pflaster.
            return text if all(('data-wert="6.78"' in le, 'data-wert="12.34"' in le,
                'data-wert="98.76"' in sy, bool(re.search(r'class="[^"]*\bks-skripte-gesamt\b[^"]*">432<', text)),
                stand_ok)) else None
        content = warte_auf(uebernommen, "Audit-Feldprobe nicht vollständig übernommen (V8)")
        for slug in ("uebersicht", "mein-dashboard"):
            html = http(url + f"/api/pages/{slug}/content/")
            le = kachel_html(html, "le_tacho")
            assert 'data-wert="6.78"' in le and 'data-wert="98.76"' not in le
            assert '>7 %</text>' in le and '>12 %</text>' in le
            assert "Zeit über 90 % CPU, Anteil in 24 h" in unescape(le)
            quar = kachel_html(html, "te_quar")
            assert ('data-listenstand=' in quar) is (listenstand is not None)
            assert ('class="ks-listenalter"' in quar) is (listenstand is not None)
            assert 'class="ks-alter"' in quar  # Sammler-Alter weiterhin separat.
            for uid in ("ks-last-tor", "ks-langfuse-laeufe"):
                assert f'href="http://localhost:3000/d/{uid}"' in kachel_html(html, "sy_dienste")
            for ziel_link in ("http://localhost:3000", "http://localhost:3100",
                # E16: Werkzeug-CI ist nach ks-bau umgezogen, Mutation bleibt unveraendert.
                "https://github.com/Hans-Henschel/ks-bau/actions/workflows/ks-bau-pruefung.yml",
                "https://github.com/Hans-Henschel/kalter-stern/issues/2618"):
                assert f'href="{ziel_link}"' in kachel_html(html, "sy_dienste")
            assert 'ks-bau/actions/workflows/ks-bau-pruefung.yml' in kachel_html(html, "te_ci")
            assert 'issues/2618' in kachel_html(html, "vg_ideen")
            for uid in ("ks-last-tor", "ks-langfuse-laeufe"):
                assert f'href="http://localhost:3000/d/{uid}"' in kachel_html(html, "lf_weg")
        assert "Dateien in Quarantäne: 1 · Einzeltests: 1" in content
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="te_quar"]').click()`);
  const sel=slug==='uebersicht'?'#p-te_quar':'#dgrid [data-id="te_quar"]';
  if(__HAT_STAND__){
    assert.equal(await ev(`(()=>{const n=document.querySelector('${sel}');const stand=n.querySelector('[data-listenstand]');return n.querySelector('.ks-listenalter').textContent==='Alter '+Math.floor(Math.max(0,__clock-Date.parse(stand.dataset.listenstand))/86400000)+' Tage';})()`),true);
    // V15: Liste altert weiter, auch während ein Fenster offen ist.
    await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a[href="#m-q-datei-0"]').click();__clock+=86400000;__timers[60000]();`);
    assert.equal(await ev(`(()=>{const n=document.querySelector('${sel}');return n.querySelector('.ks-listenalter').textContent==='Alter '+Math.floor(Math.max(0,__clock-Date.parse(n.querySelector('[data-listenstand]').dataset.listenstand))/86400000)+' Tage';})()`),true);
  }else{
    assert.equal(await ev(`document.querySelector('${sel} [data-listenstand],${sel} .ks-listenalter')===null`),true);
    assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Stand der Liste: Quelle liefert dazu nichts')`),true);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({listenstand:__HAT_STAND__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace("__HAT_STAND__", json.dumps(listenstand is not None)))
    finally:
        for pfad, original in originale.items():
            ce.atomar(pfad, original)
        warte_auf(lambda: all(
            'data-wert="98.76"' not in kachel_html(http(url + "/api/pages/uebersicht/content/"), ident)
            and 'data-wert="6.78"' not in kachel_html(http(url + "/api/pages/uebersicht/content/"), ident)
            for ident in ("sy_tacho", "le_tacho")), "Audit-Messquelle nicht wiederhergestellt")


@pytest.mark.parametrize("laufzeit", ["2026-10-22T12:00:00+00:00", None])
def test_ci_laufalter_vorlage_und_browser_wachsen_ohne_netz(glance, tmp_path, laufzeit):
    """E80/V12: Laufalter ist nicht das frische Sammler-Alter (V19)."""
    from html import unescape
    url, ziel = glance
    pfad = ziel / "assets/daten/tests_ci.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    lauf = {"zeit": laufzeit, "titel": "Alter-Probe", "ergebnis": "success",
            "url": "https://example.test/run/alter"}
    huelle["daten"]["letzter_aussagekraeftiger"] = lauf if laufzeit else None
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            # Beide Seiten haben unabhängige 1-s-Caches (V8); nicht nach dem
            # ersten Treffer die zweite noch mit dem alten Schnappschuss lesen.
            kacheln = [unescape(kachel_html(http(url + f'/api/pages/{slug}/content/'), 'te_ci'))
                       for slug in ('uebersicht', 'mein-dashboard')]
            return all(('data-laufzeit="' + laufzeit + '"' in html if laufzeit else
                        'Noch kein aussagekräftiger Lauf' in html and 'data-laufzeit=' not in html)
                       for html in kacheln)
        warte_auf(uebernommen, "CI-Laufzeit nicht übernommen")
        for slug in ("uebersicht", "mein-dashboard"):
            html = unescape(kachel_html(http(url + f"/api/pages/{slug}/content/"), "te_ci"))
            assert ('data-laufzeit=' in html) is (laufzeit is not None)
            assert 'class="ks-alter"' in html  # V19 weiterhin nur Sammler-Alter.
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="te_ci"]').click()`);
  const sel=slug==='uebersicht'?'#p-te_ci':'#dgrid [data-id="te_ci"]';
  if(__HAT_LAUF__){
    // V19: ganze Minuten, Stunden ab 60 min; gezielte Uhr statt Echtzeit-Warten.
    await ev(`__clock=Date.parse(__LAUFZEIT__)+59*60000;__timers[60000]();`);
    assert.equal(await ev(`document.querySelector('${sel} .ks-laufalter').textContent`),'vor 59 min');
    assert.equal(await ev(`document.querySelector('${sel} .ks-alter').textContent`),'vor 0 min');
    // V15: derselbe Uhr-Takt während eines offenen Fensters, kein Reload.
    const origin=await ev('performance.timeOrigin');
    await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a[href="#m-t2818"]').click();__clock+=2*60000;__timers[60000]();`);
    assert.equal(await ev(`document.querySelector('${sel} .ks-laufalter').textContent`),'vor 1 h 1 min');
    assert.equal(await ev('performance.timeOrigin'),origin);
  }else{
    assert.equal(await ev(`document.querySelector('${sel} [data-laufzeit]')===null`),true);
    assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Noch kein aussagekräftiger Lauf')`),true);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({laufalter:__HAT_LAUF__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace("__HAT_LAUF__", json.dumps(laufzeit is not None)).replace(
            "__LAUFZEIT__", json.dumps(laufzeit)))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Alter-Probe" not in kachel_html(http(
            url + "/api/pages/uebersicht/content/"), "te_ci"), "CI-Lauf nicht wiederhergestellt")


def test_echte_auswertungen_listen_und_ticket_links(glance):
    """Keine Wiederholung des Template-Ausdrucks: unabhängige Fachzählung."""
    url, _ = glance
    daten = probedaten()
    content = http(url + "/api/pages/uebersicht/content/")
    for ident, zeilen, feld in (
        ("ro_faelle", daten["routinen"]["faelle"], "routine"),
        ("gl_aus", daten["graph"]["laeufe"], "stand"),
        ("ho_ev", daten["hooks_skripte"]["hooks"], "ereignis"),
    ):
        html = kachel_html(content, ident)
        erwartet = Counter(str(z[feld]) for z in zeilen)
        from bs4 import BeautifulSoup
        # W12: Klassen/Tooltips aendern sich, die unabhaengige Fachzaehlung
        # bleibt exakt; DOM statt Regex auf attributlose td-Start-Tags.
        rows = BeautifulSoup(html, 'html.parser').select('table tbody tr')
        erhalten = {r.select('td')[0].get_text(strip=True): int(r.select('td')[1].get_text(strip=True))
                    for r in rows}
        assert erhalten == erwartet, ident
    # E22: unabhaengige Fachzaehlung aus Rohzeilen, nicht aus sicht.
    from html import unescape
    offen = {k: [z for z in daten['halte'][k] if z['ticket_offen'] is not False]
             for k in ('handgriffe', 'protokolle')}
    halt = Counter(z['halt'] for z in offen['protokolle'])
    halt['Handgriffe'] = len(offen['handgriffe'])
    baender = [('heute', 0, 0), ('1 Tag', 1, 1), ('2–3 Tage', 2, 3),
               ('4–7 Tage', 4, 7), ('8–14 Tage', 8, 14), ('15–21 Tage', 15, 21),
               ('22 Tage und älter', 22, float('inf'))]
    alter_soll = {name: sum(z['alter_tage'] is not None and lo <= z['alter_tage'] <= hi
                            for z in offen['handgriffe'] + offen['protokolle'])
                  for name, lo, hi in baender}
    for ident, erwartet in [('hz_halt', halt), ('hz_alter', alter_soll)]:
        html = kachel_html(content, ident)
        paare = re.findall(r'<span class="balken-label">(.*?)</span>.*?<b class="num">(\d+)</b>', html, re.DOTALL)
        erhalten = {(unescape(k).split(' · ')[0] if ident == 'hz_halt' else unescape(k)): int(v)
                    for k, v in paare}
        assert erhalten == erwartet, ident
    for ident in ("w_tab", "hg_tab", "hz_prot", "ti_zuletzt"):
        html = kachel_html(content, ident)
        # K1: Tabellen linken direkt; nur die jüngsten Tickets haben Fenster.
        if ident == "ti_zuletzt":
            assert 'href="#m-t2818"' in html, ident
        assert 'href="https://github.com/Hans-Henschel/kalter-stern/issues/2818"' in html, ident
    for ident in ("te_ci", "ro_meld", "sy_top5", "mo_prog", "mo_konto", "ti_marken", "vg_liste", "mo_matrix", "ti_zuletzt"):
        html = kachel_html(content, ident)
        text = re.sub(r'<[^>]+>', '', html)
        assert not re.search(r'\{\s*["&]|\[\s*["&{]', text), (ident, text)
    assert '<a href=' in kachel_html(content, "te_ci")
    notw = kachel_html(content, "ti_notw")
    assert "notwendigkeit:muss" in notw and "dringlichkeit:d2" in notw
    assert "laeuft" not in notw and '>99<' not in notw
    assert 'data-quelle="modelle"' in kachel_html(content, "mo_konto")
    assert "Quelle fehlt" in kachel_html(content, "mo_kz")
    # Audit-Randbefunde: lesbare Zahlen, Top-5 je Liste und älteste Gruppe zuerst.
    # V7 / D2(8): Zahl einmal im SVG (26 %), Quell-Praezision separat am
    # Tacho; derselbe unterscheidbare Speicherwert, keine zweite b-Anzeige.
    assert 'data-wert="25.89"' in kachel_html(content, "sy_tacho")
    assert '>26 %</text>' in kachel_html(content, "sy_tacho")
    top = kachel_html(content, "sy_top5")
    # V7 / W12 E3: dieselben fuenf Quellzeilen jetzt als feste Template-
    # Tabelle statt li; Identitaet, Einheit und Praezision bleiben geprueft.
    # Beide vollstaendigen Listen auf der Detail-Seite bleiben unveraendert.
    top_rows = BeautifulSoup(top, 'html.parser').select('table tbody tr')
    assert len(top_rows) == 5
    assert [r.select('td')[0].get_text(strip=True) for r in top_rows] == [
        r['gruppe'] for r in daten['system']['top_cpu'][:5]]
    assert top_rows[-1].select('td')[1].get_text(strip=True) == '3.75 Kerne'
    assert 'RAM-4' not in top
    assert "CPU-5" not in top and "RAM-5" not in top
    detail = kachel_html(http(url + '/api/pages/sy_top5-detail/content/'), 'sy_top5')
    # W14 E10: dieselben 14 vollständigen Gruppen jetzt als Balkenzeilen statt li;
    # Schlüssel, Wert, Einheit und Präzision je Block bleiben vollständig geprüft.
    detail_dom = BeautifulSoup(detail, 'html.parser')
    assert len(detail_dom.select('.zb-zeile')) == 14
    for block, feld, einheit in [('cpu', 'kerne', 'Kerne'), ('ram', 'gb', 'GB')]:
        rows = detail_dom.select(f'.zb-block[data-block="{block}"] .zb-zeile')
        assert [(r['data-schluessel'], r.select_one('.zb-zahl').get_text(strip=True)) for r in rows] == [
            (r['gruppe'], f'{r[feld]:.2f} {einheit}') for r in daten['system']['top_' + block]]
    assert 'CPU-6' in detail and 'RAM-6' in detail
    assert '25.891403802137713' not in kachel_html(content, "sy_tacho").split('<meter')[0]
    alter = kachel_html(content, "hz_alter")
    assert [alter.index(name) for name, _, _ in baender] == sorted(alter.index(name) for name, _, _ in baender)
    assert '>Alter</th>' in kachel_html(content, "hz_prot")
    # W14 E4: unveränderte Quelle im aufgeklappten Listeneintrag statt Tabellen-Zusatzzeile.
    wv_detail = kachel_html(http(url + '/api/pages/wv_tab-detail/content/'), 'wv_tab')
    from html import unescape
    quelle = probedaten()['wiedervorlagen']['eintraege'][0]['quelle']
    wv_dom = BeautifulSoup(wv_detail, 'html.parser')
    assert wv_dom.select_one('.dl-volltext h3:-soup-contains("Quelle") + p').get_text(strip=True) == quelle
    for ident, titel in (("gl_tab", "Quittungen"),
                         ("ro_tab", "Exit-Code")):
        # E11/V7: gleicher Feldtitel und Wert, nun dt/dd im gegliederten Körper.
        dom = BeautifulSoup(kachel_html(content, ident), 'html.parser')
        feld = dom.find('dt', string=titel)
        assert feld is not None and feld.find_next_sibling('dd').get_text(strip=True)
    # Modelle/Hooks: alle im §4-Schema vorhandenen Zeilenfelder stehen bereits
    # im Fenster; keine erfundene Vertiefung ohne zusätzliche Quelle.
    for ident, keys in (("mo_matrix", ce.SCHEMATA["modelle"]["matrix"][0]),
                        ("ho_tab", ce.SCHEMATA["hooks_skripte"]["hooks"][0])):
        widget = next(w for w in teile(config_lesen()) if w["options"]["teil"] == ident)
        # W15 E5: Anzeige der Kurzsaetze ist #5201; tools/cockpit bleibt unveraendert.
        # Nur die zwei neuen Hook-Kurzfelder ausnehmen, alle anderen exakt pruefen.
        erwartet = set(keys) - ({"kurz_text", "kurz_aktuell"} if ident == "ho_tab" else set())
        assert {f["pfad"] for f in widget["options"]["felder"]} == erwartet


def test_echte_glance_wiedervorlagen_herkunft_zeigt_quellzahlen(glance):
    """Echter Glance-Aufruf belegt Auflösung und Darstellung, nicht nur YAML."""
    url, ziel = glance
    huelle = json.loads((ziel / "assets/daten/wiedervorlagen.json").read_text(encoding="utf-8"))
    daten = huelle["daten"]
    erwartet = [daten["nach_quelle"][k] for k in ("bauplan", "ticket", "register")]
    for slug in ("uebersicht", "mein-dashboard"):
        content = http(url + f"/api/pages/{slug}/content/")
        kachel = next(t for t in re.findall(r"<section\b.*?</section>", content, re.S)
                      if 'data-id="wv_art"' in t)
        assert 'data-quelle="wiedervorlagen"' in kachel
        assert Seite(kachel).teile[0]["data-erzeugt"] == huelle["erzeugt_um"]
        assert 'class="ks-alter"' in kachel
        zahlen = [int(n) for n in re.findall(r'<b class="num">(\d+)</b>', kachel)]
        assert zahlen[:3] == erwartet
        assert zahlen[3:] == list(daten['nach_art'].values())
        assert len(zahlen[3:]) == 7
        assert "noch keine Daten" not in kachel
        assert "Quelle fehlt" not in kachel


@pytest.fixture
def glance_herz(glance):
    """Die gemeinsame Glance-Instanz; herzschlag.json wird nach jedem Fall wieder gesund hergestellt."""
    pfad = glance[1] / "assets/daten/herzschlag.json"
    original = pfad.read_text(encoding="utf-8")
    yield glance
    pfad.write_text(original, encoding="utf-8")
    # Glance hält Widgets 1 s im Zwischenspeicher: erst weiterlaufen, wenn die gesunde Hülle ausgeliefert wird
    # (sonst hängt das Ergebnis des Folgetests von der Reihenfolge ab).
    marke = 'data-erzeugt="%s"' % json.loads(original)["erzeugt_um"].replace("+", "&#43;")
    warte_auf(lambda: marke in kachel_html(http(glance[0] + "/api/pages/uebersicht/content/"), "ro_herz"),
              "Glance liefert die gesunde herzschlag.json nach dem Fall nicht wieder aus")


def herz_daten(**aenderungen):
    """Gesunde Herzschlag-Daten in der Form des Schemas `herzschlag` (Plan E18, Abschnitt 4)."""
    jetzt = datetime.now(timezone.utc)
    daten = {
        # W9.9: Der lokale Dauerprozess ist ein Pflichtblock; das Schema bleibt streng.
        "dauer": {"status": "online", "alter_s": 0, "pid": 1234, "letzter_kommentar_id": 5678},
        "empfang": {"geprueft": 5, "angekommen": 5, "gelesen": 5, "nicht_zugestellt_im_postfach": [],
            "offen_jung": 0, "ungelesen": 0, "nicht_im_postfach": 0, "an_lauf_adressiert": 0,
            "nicht_pruefbar": {"anzahl": 0, "grund": None},
            "nicht_zugestellt": {"anzahl": 0, "arten": {}, "juengstes_ticket": None},
            "ohne_sitzung_3h": 0},
        "protokoll": {"vorhanden": True, "pfad": "C:/Probe/herzschlag.jsonl", "zeilen": 120, "unlesbar": 0,
            "endzeile_unvollstaendig_seit_s": None, "letzter_eintrag": jetzt.isoformat(),
            "letzte_zustellung": {"zeit": jetzt.isoformat(), "ticket": "2818", "verzug_s": 12.3},
            "zaehlung_24h": {"gesendet": 10, "eigen": 4, "gefiltert": 3, "keine_sitzung": 2,
                "unzugestellt": 0, "fehler": 0, "abgelegt": 0, "sonstige": 0}, "verspaetet_24h": 1},
    }
    for pfad, wert in aenderungen.items():
        ziel = daten
        *kopf, letzt = pfad.split("__")
        for k in kopf:
            ziel = ziel[k]
        ziel[letzt] = wert
    ce.schema_pruefen("herzschlag", daten)
    return daten


def herz_kachel(glance, daten, *, zustand="ok", fehler=None, alter_min=0):
    """Schreibt eine echte Hülle `herzschlag.json`, wartet auf die Übernahme durch Glance, liefert die Kachel."""
    url, ziel = glance
    zeit = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - alter_min * 60, timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/herzschlag.json", {"schema": 1, "quelle": "herzschlag",
        "erzeugt_um": zeit, "versuch_um": zeit, "zustand": zustand, "fehler": fehler, "dauer_s": 0.1, "daten": daten})
    def uebernommen():
        content = http(url + "/api/pages/uebersicht/content/")
        kachel = kachel_html(content, "ro_herz")
        return kachel if f'data-erzeugt="{zeit.replace("+", "&#43;")}"' in kachel else None  # Glance schreibt + als &#43;
    return warte_auf(uebernommen, "Glance übernimmt herzschlag.json nicht")


def herz_text(kachel):
    from html import unescape
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", kachel)).split())


def herz_rot_zeilen(kachel):
    """Texte aller Zeilen in der Ausfall-Farbe (Klassentoken ks-fehler).

    W12 E4: zusätzliche Layoutklasse darf rote Zeilen nicht unsichtbar
    für die Prüfung machen; CSS-Klassentoken statt exakter class-Zeichenfolge.
    """
    from bs4 import BeautifulSoup
    return [' '.join(n.get_text(' ', strip=True).split())
            for n in BeautifulSoup(kachel, 'html.parser').select('p.ks-fehler, li.ks-fehler')]


def test_ro_herz_kachel_stand_in_bereich_3_mit_eigener_quelle():
    widgets = {w["options"]["teil"]: w for w in teile(config_lesen())}
    w = widgets["ro_herz"]
    assert w["url"] == "http://127.0.0.1:8081/assets/daten/herzschlag.json"
    assert w["options"]["bereich"] == 3 and w["options"]["titel"] == "Herzschlag"
    assert w["options"]["art"] == "werte"
    assert "herzschlag" in ce.QUELLEN and "herzschlag" in ce.SCHEMATA
    template = w["template"]
    # Rot über dasselbe Attribut wie sy_dienste/le_dienste (glance.yml data-dienst-ausfall).
    assert '(eq $id "ro_herz")' in template and "data-dienst-ausfall" in template
    for pfad in ("daten.dauer.status", "daten.dauer.alter_s",
                 "daten.protokoll.vorhanden", "daten.protokoll.unlesbar",
                 "daten.protokoll.endzeile_unvollstaendig_seit_s", "daten.empfang.geprueft",
                 "daten.empfang.nicht_zugestellt.anzahl"):
        assert f'"{pfad}' in template, pfad


def test_ro_herz_vorlage_ohne_altfelder_und_mit_gerundetem_stempel():
    # W11.1 Neu (4): bestehender Stand-Test pruefte nur erforderliche Pfade.
    template = {w["options"]["teil"]: w for w in teile(config_lesen())}["ro_herz"]["template"]
    # Die gemeinsame Vorlage enthaelt auch fremde Kacheln: wartende_starts
    # bleibt erhalten. Nur das Herzschlag-Feld selbst und seine Unterpfade verbieten.
    assert re.search(r'"daten\.wartende[."]', template) is None
    assert "Wartende Läufe" not in template
    assert "vormerkung_" + "gescheitert_3h" not in template
    assert '{{ printf "%.0f" (.JSON.Float "daten.dauer.alter_s") }}' in template


def test_ro_herz_schema_nimmt_gesunde_und_protokoll_fehlt_form_an_und_weist_fehlformen_ab():
    herz_daten()
    herz_daten(protokoll__vorhanden=False, protokoll__zeilen=None, protokoll__unlesbar=None,
               protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
               protokoll__zaehlung_24h=None, protokoll__verspaetet_24h=None, empfang=None)
    with pytest.raises(ValueError):
        herz_daten(dauer__status="kaputt")
    with pytest.raises(ValueError):
        herz_daten(protokoll__unlesbar="1")


def test_ro_herz_gesund_zeigt_alle_bloecke_und_ist_nicht_rot(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten())
    text = herz_text(kachel)
    assert 'data-dienst-ausfall="false"' in kachel and 'data-quelle="herzschlag"' in kachel
    # W12 E4: Anzeige übersetzt online, Rohstatus bleibt im Original-Tooltip.
    for erwartet in ("Dauerprozess: läuft , Stempel vor 0 s", "Zeilen: 120", "letzter Eintrag:",
                     "letzter Versand:", "Ticket #2818", "Verzug 12.3 s", "10 versendet", "4 eigen",
                     "3 gefiltert", "2 ohne Sitzung", "0 abgelegt", "davon verspätet: 1", "angekommen 5 von 5 · gelesen 5"):
        assert erwartet in text, (erwartet, text)
    assert herz_rot_zeilen(kachel) == []
    assert kachel.count('class="ks-laufalter"') == 2
    assert 'actions/workflows/ks-herzschlag.yml' not in kachel
    assert 'Wartende Läufe' not in text and 'keine wartenden' not in text


@pytest.mark.parametrize("status,alter", [("online", 10), ("veraltet", 61),
                                         ("fehlt", None), ("unlesbar", None)])
def test_ro_herz_dauerprozess_anzeige_und_ausfall(glance_herz, status, alter):
    # Router-Entscheid (4), Nachtrag Runde 3: echten Konsumenten rendern;
    # die vorhandenen Runner-Faelle prüfen den Dauerprozess nicht.
    kachel = herz_kachel(glance_herz, herz_daten(dauer__status=status, dauer__alter_s=alter))
    assert f'data-dienst-ausfall="{str(status != "online").lower()}"' in kachel
    stempel = "–" if alter is None else str(alter)
    # W12 E4: derselbe Status-/Ausfallvertrag, nur online wird ein Wort.
    wort = 'läuft' if status == 'online' else status
    assert f'title="Original: {status}"' in kachel
    # HTMLParser-Textprojektion trennt Inline-Pille und Komma mit Leerraum.
    zeile = f"Dauerprozess: {wort} , Stempel vor {stempel} s"
    assert zeile in herz_text(kachel)
    assert (zeile in herz_rot_zeilen(kachel)) == (status != "online")


@pytest.mark.parametrize("status", ["online", "veraltet", "fehlt", "unlesbar"])
def test_w112b_kachel_ohne_runner_dauer_bestimmt_rot(glance_herz, status):
    daten = herz_daten(dauer__status=status)
    daten.pop("runner", None)  # Alte Form bewusst entfernen: echter Konsumentenpfad.
    kachel = herz_kachel(glance_herz, daten)
    assert f'data-dienst-ausfall="{str(status != "online").lower()}"' in kachel
    assert "Runner" not in herz_text(kachel)
    # W12 E4: kein neuer Runner; Dauerstatus mit Original bleibt belegt.
    assert f'title="Original: {status}"' in kachel
    assert f"Dauerprozess: {'läuft' if status == 'online' else status}" in herz_text(kachel)


def test_ro_herz_alter_des_letzten_eintrags_ohne_schwelle(glance_herz):
    """Ein Eintrag von 30 h bei online-Runner färbt nichts (Plan E18 (c), Färbung)."""
    alt = (datetime.now(timezone.utc).timestamp() - 30 * 3600)
    iso = datetime.fromtimestamp(alt, timezone.utc).isoformat()
    kachel = herz_kachel(glance_herz, herz_daten(protokoll__letzter_eintrag=iso,
                                            protokoll__letzte_zustellung={"zeit": iso, "ticket": "9", "verzug_s": None}))
    assert 'data-dienst-ausfall="false"' in kachel and herz_rot_zeilen(kachel) == []
    assert f'data-laufzeit="{iso.replace("+", "&#43;")}"' in kachel and "Verzug" not in herz_text(kachel)


def test_ro_herz_protokoll_fehlt_zeigt_runner_weiter_und_laesst_protokollwerte_weg(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__vorhanden=False, protokoll__zeilen=None, protokoll__unlesbar=None,
        protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None, protokoll__zaehlung_24h=None,
        protokoll__verspaetet_24h=None, empfang=None))
    text = herz_text(kachel)
    assert herz_rot_zeilen(kachel) == ["Protokoll fehlt (C:/Probe/herzschlag.jsonl)"]
    # W12 E4: sichtbares Wort statt Rohstatus, kein Wegfall der Prozessanzeige.
    assert "Dauerprozess: läuft , Stempel vor 0 s" in text
    assert 'title="Original: online"' in kachel
    for weg in ("Zeilen:", "letzter Versand", "versendet", "noch keine Zeilen", "Empfang", "unlesbar"):
        assert weg not in text, weg
    assert 'data-zustand="ok"' in kachel and "Quelle ausgefallen" not in text


def test_ro_herz_vorhandene_leere_datei_sagt_noch_keine_zeilen_nicht_fehlt(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "abgelegt": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    text = herz_text(kachel)
    assert "noch keine Zeilen" in text and "Protokoll fehlt" not in text
    assert herz_rot_zeilen(kachel) == []
    assert "keine Zustellung in 24 h – Empfang nicht geprüft" in text


def test_ro_herz_unlesbare_zeilen_und_liegengebliebene_endzeile_sind_rot_beim_namen(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(protokoll__unlesbar=2, protokoll__endzeile_unvollstaendig_seit_s=300.0))
    assert herz_rot_zeilen(kachel) == ["unlesbare Protokollzeilen: 2",
                                       "letzte Protokollzeile unvollständig seit 5.0 min – nicht prüfbar"]
    # Die übrigen Zahlen bleiben gültig und sichtbar.
    assert "Zeilen: 120" in herz_text(kachel) and "angekommen 5 von 5" in herz_text(kachel)
    assert 'data-dienst-ausfall="false"' in kachel and 'data-zustand="ok"' in kachel


@pytest.mark.parametrize("name,aenderung,rot_zeilen,grau_oder_neutral", [
    ("angekommen", {}, [], "angekommen 5 von 5"),
    ("nicht_im_postfach", {"empfang__geprueft": 5, "empfang__angekommen": 4, "empfang__gelesen": 4,
                           "empfang__nicht_im_postfach": 1}, [], "nicht prüfbar (nicht im Postfach): 1"),
    ("an_lauf_adressiert", {"empfang__angekommen": 4, "empfang__gelesen": 4, "empfang__an_lauf_adressiert": 1},
     [], "nicht prüfbar (an Lauf adressiert): 1"),
    ("ungelesen", {"empfang__gelesen": 4, "empfang__ungelesen": 1}, [], "zugestellt, ungelesen: 1"),
    ("noch_offen", {"empfang__angekommen": 4, "empfang__gelesen": 4, "empfang__offen_jung": 1}, [], "noch offen: 1"),
    ("im_postfach_nicht_zugestellt", {"empfang__angekommen": 4, "empfang__gelesen": 4,
        "empfang__nicht_zugestellt_im_postfach": [{"ticket": "77", "kommentar_id": "555"}]},
     ["im Postfach, nicht zugestellt: #77 (Kommentar 555)"], "angekommen 4 von 5"),
    ("keine_zustellung", {"empfang__geprueft": 0, "empfang__angekommen": 0, "empfang__gelesen": 0}, [],
     "keine Zustellung in 24 h – Empfang nicht geprüft"),
    ("orca_fehlt", {"empfang__geprueft": 0, "empfang__angekommen": 0, "empfang__gelesen": 0,
                    "empfang__nicht_pruefbar": {"anzahl": 5, "grund": "orca scheitert: FileNotFoundError"}}, [],
     "Empfang nicht prüfbar: orca scheitert: FileNotFoundError"),
    ("nicht_zugestellt_unzugestellt", {"empfang__nicht_zugestellt": {"anzahl": 1, "arten": {"unzugestellt": 1},
        "juengstes_ticket": "123"}}, ["nicht zugestellt: 1 (unzugestellt) · jüngstes Ticket #123"], "angekommen 5 von 5"),
    ("nicht_zugestellt_fehler", {"empfang__nicht_zugestellt": {"anzahl": 1, "arten": {"fehler": 1},
        "juengstes_ticket": "124"}}, ["nicht zugestellt: 1 (fehler) · jüngstes Ticket #124"], "angekommen 5 von 5"),
    ("ohne_sitzung_neutral", {"empfang__ohne_sitzung_3h": 1}, [], "ohne Sitzung: 1 (3 h)"),
])
def test_ro_herz_empfang_faelle_rot_nur_bei_belegter_nichtzustellung(glance_herz, name, aenderung, rot_zeilen, grau_oder_neutral):
    kachel = herz_kachel(glance_herz, herz_daten(**aenderung))
    assert herz_rot_zeilen(kachel) == rot_zeilen, (name, herz_rot_zeilen(kachel))
    assert grau_oder_neutral in herz_text(kachel), (name, herz_text(kachel))


def test_ro_herz_protokoll_nur_aus_beschaedigten_zeilen_ist_rot_mit_zaehler_nicht_nur_noch_keine_zeilen(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__unlesbar=3, protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "abgelegt": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    assert herz_rot_zeilen(kachel) == ["unlesbare Protokollzeilen: 3"]
    assert "keine lesbaren Zeilen" in herz_text(kachel) and "noch keine Zeilen" not in herz_text(kachel)


def test_ro_herz_protokoll_nur_mit_alter_unvollstaendiger_endzeile_ist_rot_sichtbar(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__unlesbar=0, protokoll__endzeile_unvollstaendig_seit_s=600.0,
        protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "abgelegt": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    assert herz_rot_zeilen(kachel) == ["letzte Protokollzeile unvollständig seit 10.0 min – nicht prüfbar"]
    assert "noch keine Zeilen" in herz_text(kachel)


def test_ro_herz_ausgefallene_quelle_zeigt_art_text_und_letzte_gute_zahl(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(), zustand="ausgefallen",
        fehler={"art": "exit", "text": "Exit 1: FEHLER: gh run list ohne Antwort nach 30 s", "seit": datetime.now(timezone.utc).isoformat()})
    text = herz_text(kachel)
    assert "Quelle ausgefallen: exit · Exit 1: FEHLER: gh run list ohne Antwort nach 30 s" in text
    assert "Zeilen: 120" in text and 'data-zustand="ausgefallen"' in kachel


def test_ro_herz_quelle_ohne_guten_lauf_zeigt_noch_keine_daten(glance_herz):
    url, ziel = glance_herz
    pfad = ziel / "assets/daten/herzschlag.json"
    zeit = datetime.now(timezone.utc).isoformat()
    ce.json_schreiben(pfad, {"schema": 1, "quelle": "herzschlag", "erzeugt_um": None, "versuch_um": zeit,
        "zustand": "ausgefallen", "fehler": {"art": "exit", "text": "Exit 1: kein gh", "seit": zeit},
        "dauer_s": 0.1, "daten": None})
    kachel = warte_auf(lambda: (k if "noch keine Daten" in (k := kachel_html(
        http(url + "/api/pages/uebersicht/content/"), "ro_herz")) else None), "Glance übernimmt den Erstausfall nicht")
    assert "Quelle ausgefallen: exit · Exit 1: kein gh" in herz_text(kachel)
    assert "ks-herzschlag" not in herz_text(kachel) and "data-erzeugt" not in kachel


# ---------------------------------------------------------------- E20: Kachel `te_mut`
# Gefangener Fehler: die Kachel fehlt oder zeigt für Nicht-ok-Zeilen Nullen/Farben, ein Verlaufsfehler wird zur Zahl.

def mut_eintrag(datum="2026-12-01T00:00:00Z", status="ok", quote_text="50.00 %", delta_text="–", dauer=60.0, commit="aaaaaaaaaa"):
    ok = status == "ok"
    return {"datum": datum, "commit": commit, "status": status, "mutanten": 100 if ok else None,
            "getoetet": 50 if ok else None, "ueberlebt": 50 if ok else None, "zeitueberschreitung": 0 if ok else None,
            "fehler": 0 if ok else None, "quote_text": quote_text if ok else "–", "delta_text": delta_text, "dauer_s": dauer}


def mut_daten(ziele=None, **aenderungen):
    import cockpit_quellen as cq
    ziele = ziele if ziele is not None else [("z1", [mut_eintrag(), mut_eintrag("2026-12-08T00:00:00Z", quote_text="55.00 %", delta_text="+5.00 pp")], 0)]
    ziele_obj = [{"ziel": z, "im_fenster": len(e), "aelter": a, "eintraege": e} for z, e, a in ziele]
    # W14 E8: additive Verlaufsliste samt Gruppen wie vom Sammler erzeugt.
    verlauf, gruppen = cq.mutation_verlauf(ziele_obj)
    daten = {"artefakt": {"lauf": 47633136908, "id": 15984807794, "erstellt": "2026-12-06T11:25:57Z",
                          "laeuft_ab": "2027-03-06T09:26:36Z"},
             "zeilen_gesamt": sum(len(e) + a for _, e, a in ziele),
             "juengste_zeile": max((x["datum"] for _, e, _ in ziele for x in e), default=None),
             "ziele": ziele_obj, "verlauf": verlauf, "gruppen": gruppen}
    daten.update(aenderungen)
    ce.schema_pruefen("mutation_trend", daten)
    return daten


@pytest.fixture
def glance_mut(glance):
    pfad = glance[1] / "assets/daten/mutation_trend.json"
    original = pfad.read_text(encoding="utf-8")
    yield glance
    pfad.write_text(original, encoding="utf-8")
    marke = 'data-erzeugt="%s"' % json.loads(original)["erzeugt_um"].replace("+", "&#43;")
    warte_auf(lambda: marke in kachel_html(http(glance[0] + "/api/pages/uebersicht/content/"), "te_mut"),
              "Glance liefert die gesunde mutation_trend.json nach dem Fall nicht wieder aus")


def mut_kachel(glance, daten, *, zustand="ok", fehler=None, alter_min=0, seite="te_mut-detail"):
    url, ziel = glance
    zeit = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - alter_min * 60, timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/mutation_trend.json", {"schema": 1, "quelle": "mutation_trend",
        "erzeugt_um": zeit, "versuch_um": zeit, "zustand": zustand, "fehler": fehler, "dauer_s": 0.1, "daten": daten})

    def uebernommen():
        kachel = kachel_html(http(url + "/api/pages/%s/content/" % seite), "te_mut")
        return kachel if f'data-erzeugt="{zeit.replace("+", "&#43;")}"' in kachel else None
    return warte_auf(uebernommen, "Glance übernimmt mutation_trend.json nicht")


def mut_tabellen(kachel):
    """{ziel: ([Zeilen als Zelltexte], [Zeilen-Klassen])} aus dem HTML der Detail-Kachel (W14 E8: native Gruppen)."""
    from bs4 import BeautifulSoup
    dom = BeautifulSoup(kachel, "html.parser")
    norm = lambda n: " ".join(n.get_text().split()) if n is not None else ""

    def feld(eintrag, titel):
        for h in eintrag.select(".dl-volltext h3"):
            if h.get_text(strip=True) == titel:
                return norm(h.find_next_sibling())
        return ""

    erg = {}
    for g in dom.select(".detail-liste details.dl-gruppe"):
        eintraege = sorted(g.select("details.dl-eintrag"), key=lambda e: int(e["data-pos"]))
        zeilen = [[norm(e.select_one(".dl-zeit")), feld(e, "Commit"),
                   # E8 Nachtrag: derselbe Rohstatus steht jetzt im Tooltip der deutschen Zustandspille.
                   e.select_one('.dl-status [title^="Original: "]')["title"].removeprefix("Original: "),
                   feld(e, "Mutanten"), feld(e, "getötet"), feld(e, "überlebt"),
                   feld(e, "Zeitüberschreitung"), feld(e, "Fehler"), norm(e.select_one(".dl-quote")),
                   feld(e, "Δ Quote"), feld(e, "Dauer (s)")] for e in eintraege]
        klassen = ["nolese-zeile" if "nolese-zeile" in (e.get("class") or []) else "" for e in eintraege]
        erg[g["data-nr"]] = (zeilen, klassen)
    return erg


def test_te_mut_kachel_stand_in_bereich_6_hinter_te_ci_mit_eigener_quelle():
    widgets = teile(config_lesen())
    w = {x["options"]["teil"]: x for x in widgets}["te_mut"]
    assert w["url"] == "http://127.0.0.1:8081/assets/daten/mutation_trend.json"
    assert w["options"]["bereich"] == 6 and w["options"]["titel"] == "Mutations-Trend" and w["options"]["art"] == "werte"
    ids6 = [x["options"]["teil"] for x in widgets if x["options"]["bereich"] == 6]
    assert ids6.index("te_mut") == ids6.index("te_ci") + 1
    assert "mutation_trend" in ce.QUELLEN and "mutation_trend" in ce.SCHEMATA
    assert 'eq $id "te_mut"' in w["template"]


def test_te_mut_schema_nimmt_gesunde_und_leere_form_an_und_weist_fehlformen_ab():
    mut_daten()
    mut_daten(ziele=[], zeilen_gesamt=0, juengste_zeile=None)
    with pytest.raises(ValueError):
        mut_daten(zeilen_gesamt=7)
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [mut_eintrag(status="neu")], 0)])
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [mut_eintrag(datum="gestern")], 0)])
    nicht_ok = mut_eintrag(status="kein_bericht")
    nicht_ok["mutanten"] = 0
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [nicht_ok], 0)])


def test_te_mut_gesund_zeigt_kopf_tabelle_je_ziel_text_fuer_text_und_ist_nicht_rot(glance_mut):
    # W14 E8: dieselben Daten und Kopfzahlen, jetzt im Detail-Kopf und als native Gruppen mit Ortszeit.
    def ortszeit(iso):
        return datetime.fromisoformat(iso).astimezone().strftime("%d.%m.%Y %H:%M")

    kachel = mut_kachel(glance_mut, mut_daten(ziele=[
        ("a_ziel", [mut_eintrag(), mut_eintrag("2026-12-08T00:00:00Z", quote_text="55.00 %", delta_text="+5.00 pp", dauer=3968.4)], 3),
        ("b_ziel", [mut_eintrag("2026-12-03T00:00:00Z", dauer=None)], 0)]))
    seite = http(glance_mut[0] + "/api/pages/te_mut-detail/content/")
    text = herz_text(seite)
    assert 'data-quelle="mutation_trend"' in kachel and 'data-zustand="ok"' in kachel and "ks-fehler" not in kachel
    assert f"Artefakt erstellt {ortszeit('2026-12-06T11:25:57Z')}" in text
    assert f"Artefakt läuft ab {ortszeit('2027-03-06T09:26:36Z')}" in text
    assert f"Jüngste Verlaufszeile {ortszeit('2026-12-08T00:00:00Z')}" in text
    assert 'data-listenstand="2026-12-08T00:00:00Z"' in seite and 'class="ks-listenalter"' in seite
    for kopf in ("Datum", "Commit", "Status", "Mutanten", "getötet", "überlebt", "Zeitüberschreitung", "Fehler", "Quote",
                 "Δ Quote", "Dauer (s)"):
        assert kopf in text, kopf
    t = mut_tabellen(kachel)
    assert list(t) == ["a_ziel", "b_ziel"]
    assert t["a_ziel"][0] == [[ortszeit("2026-12-01T00:00:00Z"), "aaaaaaaaaa", "ok", "100", "50", "50", "0", "0", "50.00 %", "–", "60"],
                              [ortszeit("2026-12-08T00:00:00Z"), "aaaaaaaaaa", "ok", "100", "50", "50", "0", "0", "55.00 %", "+5.00 pp", "3968"]]
    assert t["b_ziel"][0][0][-1] == "–"  # Dauer null
    assert "3 ältere Einträge im Verlauf, hier nicht gezeigt." in text
    assert "Kein Tor, kein Zielwert" in text
    assert 'href="https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-mutation-trend.yml"' in kachel
    assert 'data-dienst-ausfall="true"' not in kachel


def test_te_mut_nicht_ok_zeilen_sind_grau_mit_strich_nie_null_zweites_ziel_unberuehrt(glance_mut):
    status = ("kein_bericht", "unlesbar", "budget_gesperrt", "job_ausgefallen")
    zeilen = [mut_eintrag("2026-11-0%dT00:00:00Z" % (i + 1), s, dauer=None) for i, s in enumerate(status)]
    kachel = mut_kachel(glance_mut, mut_daten(ziele=[("a", [mut_eintrag("2026-10-01T00:00:00Z")] + zeilen, 0),
                                                   ("b", [mut_eintrag("2026-11-09T00:00:00Z")], 0)]))
    t = mut_tabellen(kachel)
    for s, zeile, klasse in zip(status, t["a"][0][1:], t["a"][1][1:]):
        assert zeile[2] == s and zeile[3:10] == ["–"] * 7 and zeile[10] == "–", zeile
        # W14 E8: dieselbe gedämpfte Klasse nolese-zeile am nativen Listeneintrag statt <tr>.
        assert klasse == "nolese-zeile"
    assert not re.search(r"(?<![\d.])0(\.00)? %", herz_text(kachel))
    assert "nolese" not in t["a"][1][0] and "nolese" not in t["b"][1][0] and t["b"][0][0][8] == "50.00 %"
    assert herz_rot_zeilen(kachel) == [] and 'class="ks-rot' not in kachel


def test_te_mut_leerer_verlauf_ist_grau_ohne_ausfall_und_kopf_sagt_noch_keine_verlaufszeile(glance_mut):
    kachel = mut_kachel(glance_mut, mut_daten(ziele=[], zeilen_gesamt=0, juengste_zeile=None))
    seite = http(glance_mut[0] + "/api/pages/te_mut-detail/content/")
    text = herz_text(kachel)
    assert "Verlauf leer" in text and "noch keine Verlaufszeile" in text and "Quelle ausgefallen" not in text
    # W14 E8: kein Listenstand/-alter im Kopf bei leerem Verlauf (die Ansicht-Schaltfläche heißt „alle nach Alter“).
    assert "data-listenstand" not in seite and "ks-listenalter" not in seite and not re.search(r"Alter \d+ Tage", text) and herz_rot_zeilen(kachel) == []
    assert 'class="nolese"' in kachel


def test_te_mut_ausgefallene_quelle_zeigt_art_text_und_letzte_gute_zahl_nur_eigene_kachel(glance_mut):
    kachel = mut_kachel(glance_mut, mut_daten(), zustand="ausgefallen",
        fehler={"art": "exit", "text": "Exit 1: FEHLER: Liste unvollständig: total_count 5, geliefert 2", "seit": datetime.now(timezone.utc).isoformat()})
    text = herz_text(kachel)
    assert "Quelle ausgefallen: exit · Exit 1: FEHLER: Liste unvollständig: total_count 5, geliefert 2" in text
    assert "55.00 %" in text and 'data-zustand="ausgefallen"' in kachel
    url = glance_mut[0]
    assert 'data-zustand="ok"' in kachel_html(http(url + "/api/pages/uebersicht/content/"), "te_ci")


def test_te_mut_quelle_ohne_guten_lauf_zeigt_noch_keine_daten_ohne_zahl(glance_mut):
    url, ziel = glance_mut
    zeit = datetime.now(timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/mutation_trend.json", {"schema": 1, "quelle": "mutation_trend", "erzeugt_um": None,
        "versuch_um": zeit, "zustand": "ausgefallen", "fehler": {"art": "exit", "text": "Exit 1: kein Artefakt mutation-trend vorhanden", "seit": zeit},
        "dauer_s": 0.1, "daten": None})
    kachel = warte_auf(lambda: (k if "noch keine Daten" in (k := kachel_html(
        http(url + "/api/pages/uebersicht/content/"), "te_mut")) else None), "Glance übernimmt den Erstausfall nicht")
    assert "Quelle ausgefallen: exit · Exit 1: kein Artefakt mutation-trend vorhanden" in herz_text(kachel)
    assert "%" not in herz_text(kachel) and "data-erzeugt" not in kachel


def test_te_mut_hat_keine_schwelle_und_keine_faerbung_nach_quote_oder_alter_im_baustein():
    # W14 E8: der te_mut-Baustein liegt in detail-e8-zahlen (art "mut") und im Seitenanker &o_te_mut_d; gleiche Prüfung.
    yml = (VORLAGE / "glance.yml").read_text(encoding="utf-8")
    a1 = yml.find('{{ else if eq $art "mut" }}')
    e1 = yml.find('{{ else if eq $art "quar" }}', a1)
    a2 = yml.find("x-options: &o_te_mut_d")
    e2 = yml.find("\n  - name:", a2)
    baustein = yml[a1:e1] + "\n" + yml[a2:e2]
    assert a1 >= 0 and e1 > a1 and a2 >= 0 and e2 > a2
    assert "ks-fehler" not in baustein and "ks-rot" not in baustein and "ks-alt" not in baustein
    assert not re.search(r"\b(gt|lt|ge|le)\b[^}]*(quote|alter|delta|tage)", baustein, re.I)
    assert not re.search(r"\(\s*(gt|lt|ge|le)\s+\(\.JSON\.(Int|Float)", baustein)


def test_te_mut_graue_zeile_hat_eine_eigene_klasse_ohne_flex_und_bleibt_im_tabellenraster_im_browser(glance_mut, tmp_path):
    """Audit R3 / W14 E8: `nolese-zeile` trägt nur Farbe (kein display); alle Listenzeilen bleiben im Spaltenraster."""
    css = (VORLAGE / "assets/cockpit.css").read_text(encoding="utf-8")
    regel = re.search(r"\.nolese-zeile\s*\{([^}]*)\}", css)
    assert regel and "display" not in regel[1] and "color" in regel[1]
    mut_kachel(glance_mut, mut_daten(ziele=[("z", [mut_eintrag("2026-12-01T00:00:00Z"), mut_eintrag("2026-12-02T00:00:00Z", "kein_bericht", dauer=None),
                                                  mut_eintrag("2026-12-03T00:00:00Z", "job_ausgefallen", dauer=None)], 0)]))
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
// W14 E8: vollständiger Listenvertrag auf der Detail-Seite; dieselbe graue Klasse und Rasterbreite.
await send('Page.navigate',{url:url+'/te_mut-detail'});
await wait(`document.querySelectorAll('#p-te_mut .detail-liste details.dl-eintrag').length===3`);
const zeilen=await ev(`[...document.querySelectorAll('#p-te_mut .detail-liste details.dl-eintrag')].sort((a,b)=>Number(a.dataset.pos)-Number(b.dataset.pos)).map(r=>{const s=r.querySelector('summary');return {klasse:r.classList.contains('nolese-zeile')?'nolese-zeile':'',anzeige:getComputedStyle(s).display,zellen:s.children.length,breite:Math.round(s.getBoundingClientRect().width)};})`);
const kopf=await ev(`getComputedStyle(document.querySelector('#p-te_mut .dl-spalten')).display`);
assert.equal(kopf,'grid');
for(const z of zeilen){assert.equal(z.anzeige,'grid');assert.equal(z.zellen,4);}
assert.deepEqual(zeilen.map(z=>z.klasse),['','nolese-zeile','nolese-zeile']);
assert.equal(new Set(zeilen.map(z=>z.breite)).size,1);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({zeilen,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    browser_pruefen(glance_mut, tmp_path, probe)


@pytest.mark.parametrize("name,stunden,tage", [("vor_23h50", 23 + 50 / 60, 0), ("vor_24h10", 24 + 10 / 60, 1), ("vor_72h", 72, 3)])
def test_te_mut_alter_volle_tage_an_der_tagesgrenze_im_browser(glance_mut, tmp_path, name, stunden, tage):
    """Alter N Tage = ⌊(jetzt − jüngstes datum) ÷ 1 Tag⌋ (V19); echte Browser-Uhr, nur ein Zeitstempel verschoben."""
    jetzt = datetime.now(timezone.utc)
    datum = datetime.fromtimestamp(jetzt.timestamp() - stunden * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mut_kachel(glance_mut, mut_daten(ziele=[("z", [mut_eintrag(datum)], 0)]))
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
// W14 E8: Verlaufsalter steht jetzt in der Kopfkarte (.detail-kopf), gleiche Uhr-Rechnung.
await send('Page.navigate',{url:url+'/te_mut-detail'});
await wait(`document.querySelector('.detail-kopf .ks-listenalter')!==null&&document.querySelector('.detail-kopf .ks-listenalter').textContent!==''`);
const text=await ev(`document.querySelector('.detail-kopf .ks-listenalter').textContent`);
const roh=await ev(`document.querySelector('.detail-kopf [data-listenstand]').dataset.listenstand`);
const erwartet='Alter '+Math.floor(Math.max(0,Date.now()-Date.parse(roh))/86400000)+' Tage';
assert.equal(text,erwartet);
assert.equal(text,'Alter __TAGE__ Tage');  // genau ein Text: 10 min Abstand zur Tagesgrenze, Toleranz 120 s trennt eindeutig
assert.deepEqual(errors,[]);
console.log(JSON.stringify({alter:text,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    browser_pruefen(glance_mut, tmp_path, probe.replace("__TAGE__", str(tage)))


@pytest.mark.parametrize("art,guter_lauf", [("fehlt", False), ("ungueltig", False), ("exit", True)])
def test_echter_quellausfall_bleibt_lokal_und_alter_ehrlich(glance, art, guter_lauf):
    url, ziel = glance
    pfad = ziel / "assets/daten/wartende.json"
    original = pfad.read_text(encoding="utf-8")
    vorher = {t["data-id"]: t for t in Seite(http(url + "/api/pages/uebersicht/content/")).teile}
    kaputt = json.loads(original)
    kaputt["zustand"] = "ausgefallen"
    kaputt["fehler"] = {"art": art, "text": "Probe-Ausfall-" + art, "seit": kaputt["versuch_um"]}
    if not guter_lauf:
        kaputt["daten"] = None
        kaputt["erzeugt_um"] = None
    try:
        ce.json_schreiben(pfad, kaputt)
        def neu():
            text = http(url + "/api/pages/uebersicht/content/")
            # V8: jedes Widget cached 1 s unabhängig. Bis BUDGET (V2: 120 s)
            # pollen, nicht 1 s schlafen: erst weiter, wenn ALLE Quellkacheln
            # den neuen Stand tragen; sonst ist ein Mischstand kein Testfehler.
            kacheln = [kachel_html(text, ident) for ident, t in vorher.items()
                       if t["data-quelle"] == "wartende"]
            return text if kacheln and all(
                "Probe-Ausfall-" + art in html
                and Seite(html).teile[0]["data-zustand"] == "ausgefallen"
                and ("data-erzeugt" in Seite(html).teile[0]) is guter_lauf
                for html in kacheln) else None
        content = warte_auf(neu, "Glance übernimmt geänderte Hülle nicht (V8)")
        nachher = Seite(content)
        assert len(nachher.teile) == TEILZAHL
        for t in nachher.teile:
            if t["data-quelle"] == "wartende":
                assert t["data-zustand"] == "ausgefallen"
                assert ("data-erzeugt" in t) is guter_lauf
            else:
                assert t == vorher[t["data-id"]]
        for html in re.findall(r"<section\b.*?</section>", content, re.S):
            if 'data-quelle="wartende"' in html:
                assert ('class="ks-alter"' in html) is guter_lauf
                assert ("noch keine Daten" in html) is not guter_lauf
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Probe-Ausfall-" not in http(url + "/api/pages/uebersicht/content/"),
                   "Wiederhergestellte Test-Hülle noch nicht sichtbar")


@pytest.mark.parametrize("inhalt,art", [(None, "fehlt"), ("kein JSON", "ungueltig")])
def test_echte_quell_datei_fehlt_oder_ist_ungueltig(glance, inhalt, art):
    """Echter HTTP-Dateipfad statt vorgefertigter Fehler-Hülle (W2 f1)."""
    # E2c: derselbe Ausfallvertrag gilt auch für beide Handgriffe-Köpfe;
    # gültig leer bleibt 0, unbekannt darf weder Kopf noch Liste als 0 ausgeben.
    from bs4 import BeautifulSoup
    url, ziel = glance
    halte_pfad = ziel / "assets/daten/halte.json"
    halte_original = halte_pfad.read_text(encoding="utf-8")
    try:
        leer = json.loads(halte_original)
        leer["daten"]["handgriffe"] = []
        leer["daten"]["geschlossen_tickets"]["handgriffe"] = 0
        # W14 E3: gültig leer benötigt auch leere Sammler-Gruppen, sonst
        # verweist die Fixture auf entfernte Zeilen. Alle Ausfall-Assertions bleiben.
        import cockpit_quellen as cq
        cq.halte_auswahl(leer['daten'])
        ausgefallen = json.loads(halte_original)
        ausgefallen.update(zustand="ausgefallen", daten=None, erzeugt_um=None)
        alt = json.loads(halte_original)
        alt.update(zustand="ausgefallen")
        for zustand in ("leer", "defekt", "ausgefallen", "alter_bestand"):
            if zustand == "defekt" and inhalt is None:
                halte_pfad.unlink()  # eigene nie versionierte Fixture
            else:
                ce.atomar(halte_pfad, inhalt if zustand == "defekt" else json.dumps(
                    leer if zustand == "leer" else ausgefallen if zustand == "ausgefallen" else alt))
            # E13: gleicher Ausfallvertrag auf der einzigen Handgriffe-Seite.
            for slug in ("hg_tab",):
                def handgriff_stand():
                    dom = BeautifulSoup(http(url + f"/api/pages/{slug}-detail/content/"), "html.parser")
                    kopf = dom.select_one(".dk-zahlen")
                    zaehler = dom.select_one(".dl-zaehler")
                    if not kopf or not zaehler:
                        return None
                    if zustand == "leer":
                        return dom if (kopf.select_one("b").get_text(strip=True) == "0"
                            and zaehler.get_text(strip=True) == "0 von 0 Handgriffen") else None
                    erwartet = len(alt["daten"]["handgriffe"]) if zustand == "alter_bestand" else 0
                    return dom if ("Bestand nicht ermittelt" in kopf.get_text()
                        and "Bestand nicht ermittelt" in zaehler.get_text()
                        and len(dom.select(".dl-eintrag")) == erwartet) else None
                dom = warte_auf(handgriff_stand, f"Handgriffe {slug}: {zustand} nicht übernommen")
                if zustand != "leer":
                    assert not re.search(r"\d", dom.select_one(".dk-zahlen").get_text())
                    assert not re.search(r"\d", dom.select_one(".dl-zaehler").get_text())
                    assert not dom.select(".dk-altersbalken")
                    assert len(dom.select(".dl-eintrag")) == (len(alt["daten"]["handgriffe"])
                        if zustand == "alter_bestand" else 0)
        # Runde 3: der JSON-String "true" ist keine boolesche Freigabe.
        kurz = json.loads(halte_original)
        kurz["daten"]["handgriffe"][0].update(kurz_text="Ungepruefte Fixture-Kurzfassung", kurz_aktuell="true")
        ce.json_schreiben(halte_pfad, kurz)
        # E13: typfalsche Freigabe weiterhin am bleibenden Leser prüfen.
        for slug in ("hg_tab",):
            def ungeprueft():
                dom = BeautifulSoup(http(url + f"/api/pages/{slug}-detail/content/"), "html.parser")
                return dom if 'Ungepruefte Fixture-Kurzfassung' not in dom.get_text() and dom.select_one(".dl-marke") and "Kurzfassung veraltet" in dom.get_text() else None
            warte_auf(ungeprueft, "Typfalsche Kurzfreigabe muss Rohtext zeigen")
    finally:
        ce.atomar(halte_pfad, halte_original)
    pfad = ziel / "assets/daten/wartende.json"
    original = pfad.read_text(encoding="utf-8")
    vorher = {t["data-id"]: t for t in Seite(http(url + "/api/pages/uebersicht/content/")).teile}
    try:
        if inhalt is None:
            pfad.unlink()  # eigene nie versionierte tmp_path-Datei
        else:
            ce.atomar(pfad, inhalt)
        def neu():
            text = http(url + "/api/pages/uebersicht/content/")
            eigene = [kachel_html(text, i) for i, t in vorher.items() if t["data-quelle"] == "wartende"]
            return text if eigene and all("Quelle ausgefallen: " + art + " · HTTP" in h for h in eigene) else None
        content = warte_auf(neu, "Dateifehler nicht in allen eigenen Kacheln sichtbar (V8)")
        assert len(Seite(content).teile) == TEILZAHL
        for t in Seite(content).teile:
            if vorher[t["data-id"]]["data-quelle"] == "wartende":
                assert t["data-quelle"] == "wartende"
                assert t["data-zustand"] == "ausgefallen"
                assert "data-erzeugt" not in t
                html = kachel_html(content, t["data-id"])
                assert "noch keine Daten" in html
                assert 'class="ks-alter"' not in html
            else:
                assert t == vorher[t["data-id"]]
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: all(t["data-zustand"] == "ok" for t in
            Seite(http(url + "/api/pages/uebersicht/content/")).teile if t["data-quelle"] == "wartende"),
            "Wiederhergestellte Quelle noch nicht sichtbar (V8)")


def test_echter_kopf_ohne_index_bleibt_sichtbar(glance):
    url, ziel = glance
    pfad = ziel / "assets/daten/index.json"
    verschoben = ziel / "index-probe.json"
    pfad.rename(verschoben)
    try:
        def fehlt():
            text = http(url + "/api/pages/uebersicht/content/")
            return text if 'data-sammler=' not in text else None
        content = warte_auf(fehlt, "Fehlender Index noch nicht sichtbar")
        assert '<header class="cmd">' in content
        assert "Sammler nie gelaufen" in content
        assert len(Seite(content).teile) == TEILZAHL
    finally:
        verschoben.rename(pfad)
        warte_auf(lambda: 'data-sammler=' in http(url + "/api/pages/uebersicht/content/"),
                   "Wiederhergestellter Index noch nicht sichtbar")


# V3-Testnaht: echte Browser-API, nur Uhr und Intervall-Auslösung kontrolliert.
# V1-Abweichung: Fremdprogramm-/DOM-Vertrag ist hier ausdrücklich das Prüfziel.
CDP_PROBE = r"""
const assert = require('node:assert/strict');
const [wsurl, url] = process.argv.slice(1);
const ws = new WebSocket(wsurl);
await new Promise((ok, no) => { ws.onopen=ok; ws.onerror=no; });
let seq=0; const pending=new Map(); const errors=[];
ws.onmessage = e => { const m=JSON.parse(e.data); if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.no(m.error):p.ok(m.result);}
  if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails); };
// W13 E5c: CDP kann Browser.close durch Verbindungsschluss quittieren.
// Nur dieser Befehl gilt dann als beendet; jeder andere bleibt ein Fehler.
ws.onclose=()=>{for(const p of pending.values()){if(p.method==='Browser.close')p.ok({});else p.no(Error('CDP-Verbindung vor Antwort geschlossen: '+p.method));}pending.clear();};
function cmd(method,params={},sessionId){return new Promise((ok,no)=>{const id=++seq;pending.set(id,{ok,no,method});ws.send(JSON.stringify({id,method,params,sessionId}));});}
const {targetId}=await cmd('Target.createTarget',{url:'about:blank'});
const {sessionId}=await cmd('Target.attachToTarget',{targetId,flatten:true});
function send(m,p={}){return cmd(m,p,sessionId);}
async function ev(expression){const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
async function wait(expression){const deadline=Date.now()+120000;while(Date.now()<deadline){try{if(await ev(expression))return;}catch(e){if(!String(e).includes('context'))throw e;}await new Promise(r=>setTimeout(r,25));}throw Error('DOM-Bedingung nicht erreicht: '+expression);}
await send('Runtime.enable');await send('Page.enable');
await send('Page.addScriptToEvaluateOnNewDocument',{source:`window.__clock=performance.timeOrigin; Date.now=()=>window.__clock;
window.__timers={};window.__timerLists={};const realInterval=window.setInterval;window.setInterval=(fn,ms,...args)=>{if(ms===60000||ms===300000){if(!window.__timerLists[ms])window.__timerLists[ms]=[];window.__timerLists[ms].push(()=>fn(...args));window.__timers[ms]=()=>window.__timerLists[ms].forEach(f=>f());return ms;}return realInterval(fn,ms,...args);};`});
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
assert.equal(await ev(`document.querySelectorAll('.teil').length`),__TEILZAHL__);
// Z5: auch Glances eigene Oberfläche prüfen, nicht nur unsere Quelldateien.
assert.equal(await ev(`document.querySelectorAll('.theme-picker,.theme-preset').length`),0);
assert.deepEqual((await send('Network.getCookies')).cookies,[]);
assert.equal(await ev(`document.querySelectorAll('.mdl').length`),__FENSTER__);
assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen .k').length`),4);
assert.equal(await ev(`document.querySelectorAll('a[href="#m-t1"]').length`),0);
// K1: auch ein Ticket außerhalb der jüngsten fünf hat jetzt ein echtes URL-Ziel.
assert.equal(await ev(`document.querySelector('#p-gl_tab a.tk').getAttribute('href')`),'https://github.com/Hans-Henschel/kalter-stern/issues/1');
assert.match(await ev(`document.querySelector('#ks-ampel').textContent`),/^Gesamt-Ampel: ROT · vor /);
await send('Emulation.setDeviceMetricsOverride',{width:1400,height:700,deviceScaleFactor:1,mobile:false});
const kopfMessung=await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);window.scrollTo({top:3000,behavior:'instant'});const r=document.querySelector('.cmd').getBoundingClientRect();return {scroll:scrollY,top:r.top,bottom:r.bottom,hoehe:innerHeight};})()`);
assert.ok(kopfMessung.scroll>0&&kopfMessung.top>=0&&kopfMessung.bottom<=kopfMessung.hoehe,JSON.stringify(kopfMessung));
await ev(`window.scrollTo(0,0)`);
assert.equal(await ev(`(()=>{const a=document.querySelector('#ks-ampel');a.dataset.erzeugt=new Date(__clock-65*60000).toISOString();__timers[60000]();return !a.classList.contains('ks-rot')&&a.querySelector('.ks-alter').textContent==='vor 1 h 5 min';})()`),true);
await ev(`document.querySelector('#ks-ampel').dataset.erzeugt=new Date(__clock).toISOString();__timers[60000]();`);
// Jedes reale Fenster: Anker-Klick, Fokus im Fenster, Esc, Fokus zurück.
assert.equal(await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);let count=0;
for(const m of document.querySelectorAll('.mdl')){const a=document.querySelector('a[href="#'+m.id+'"]');if(!a)throw Error('fehlender Anker '+m.id);a.focus();a.click();if(!m.classList.contains('open'))throw Error('nicht offen');if(document.activeElement!==m.querySelector('.mdl-x'))throw Error('Fokus nicht im Fenster');document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));if(document.querySelector('.mdl.open')||document.activeElement!==a)throw Error('Esc/Fokus');count++;}return count;})()`),__FENSTER__);
assert.equal(await ev(`(()=>{const a=document.querySelector('a[href="#m-t2818"]');a.click();const pause=document.querySelector('.ks-pause').textContent;document.querySelector('#m-t2818 .mdl-bg').click();return pause;})()`),'Anzeige pausiert (Fenster offen)');
// G2 R8 ersetzt V6-Kachelfarben: nur Datenstand gelb, auch nach 65 min.
// Sammler-Kopf liest weiterhin ausschließlich index-Zeit.
assert.deepEqual(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock-35*60000).toISOString();__timers[60000]();return {gelb:!!n.querySelector('.ds.pill.warn'),rot:n.classList.contains('ks-rot'),alter:n.querySelector('.ks-alter').textContent,anzahl:document.querySelectorAll('.teil.ks-alt').length,kopf:document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet')};})()`),{gelb:true,rot:false,alter:'vor 35 min',anzahl:0,kopf:false});
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock-65*60000).toISOString();__timers[60000]();return !n.classList.contains('ks-rot')&&!!n.querySelector('.ds.pill.warn')&&!document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet');})()`),true);
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock).toISOString();document.querySelector('.ks-sammler').dataset.sammler=new Date(__clock-65*60000).toISOString();__timers[60000]();return document.querySelectorAll('.teil.ks-rot,.teil.ks-alt').length===0&&document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet');})()`),true);
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_tab');n.dataset.zustand='ausgefallen';n.dataset.erzeugt=new Date(__clock-60000).toISOString();__timers[60000]();return n.classList.contains('ks-rot')&&n.querySelector('.ks-alter').textContent==='vor 1 min'&&document.querySelectorAll('.teil.ks-rot').length===1;})()`),true);
await ev(`document.querySelector('#p-w_tab').dataset.zustand='ok';__timers[60000]();`);
// V5 c2: letzter Load <=5 min, Schließen lädt NICHT; Uhr wächst trotz offenem Fenster.
let origin=await ev('performance.timeOrigin');
await ev(`document.querySelector('a[href="#m-t2818"]').click();window.__clock=performance.timeOrigin+3*60000;__timers[60000]();__timers[300000]();`);
assert.equal(await ev('performance.timeOrigin'),origin);
assert.equal(await ev(`document.querySelectorAll('.mdl.open').length`),1);
assert.equal(await ev(`document.querySelector('#p-w_kpi .ks-alter').textContent`),'vor 3 min');
await ev(`document.querySelector('#m-t2818 .mdl-x').click()`);
assert.equal(await ev('performance.timeOrigin'),origin);
// V5 c1: kurz geöffnet, aber letzter Load >5 min: Schließen lädt sofort.
await ev(`window.__clock=performance.timeOrigin+4*60000;document.querySelector('a[href="#m-t2818"]').click();window.__clock=performance.timeOrigin+5.5*60000;document.querySelector('#m-t2818 .mdl-x').click()`);
await wait('performance.timeOrigin!=='+origin+' && document.querySelectorAll(".ber").length===12');
await send('Page.navigate',{url:url+'/mein-dashboard'});
await wait(`document.querySelectorAll('.chip').length===__TEILZAHL__`);
assert.equal(await ev(`(()=>{for(const c of document.querySelectorAll('.chip')){c.click();if(c.getAttribute('aria-pressed')!=='true'||!document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]'))throw Error('Chip an');c.click();if(c.getAttribute('aria-pressed')!=='false'||document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]'))throw Error('Chip aus');}return document.querySelectorAll('.chip').length;})()`),__TEILZAHL__);
// W10 Runde 4 stellt 'Wartende + Token' vor 'Morgens' wieder her.
// Der Reload-Vertrag prüft weiterhin die acht Morgens-Kacheln, nicht die Listenposition.
await ev(`document.querySelector('.pre[data-set="w_kpi,h_kpi,wv_kpi,hp_kpi,ro_tab,te_ci,le_tacho,le_dienste"]').click();document.querySelector('#katalog').open=false;`);
const auswahl=await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),8);
await send('Page.reload');
await wait(`document.querySelectorAll('.chip').length===__TEILZAHL__`);
assert.equal(await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`),auswahl);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),8);
assert.equal(await ev(`document.querySelector('#katalog').open`),false);
origin=await ev('performance.timeOrigin');
await ev(`window.__clock=performance.timeOrigin+300001;__timers[300000]();`);
await wait('performance.timeOrigin!=='+origin+' && document.querySelectorAll(".chip").length===__TEILZAHL__');
assert.equal(await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`),auswahl);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),8);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({bereiche:12,teile:__TEILZAHL__,fenster:__FENSTER__,chips:__TEILZAHL__,reload:'c1/c2/Intervall',auswahl:'Neuladen und Auto-Erneuern',fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""


def browser_pruefen(glance, tmp_path, probe):
    """Echte Browser-Grenze; eigener Prozess/Profil mit garantiertem Rückbau."""
    # W13 E5c: expliziter Platzhalter, Messwerte und Zeitstempel bleiben unberuehrt.
    probe = probe.replace('__TEILZAHL__', str(TEILZAHL))
    browser = os.environ.get("KS_COCKPIT_BROWSER")
    if not browser:
        pytest.skip("bewusst: Browser-Probe nur mit ausdrücklich benanntem KS_COCKPIT_BROWSER")
    node = shutil.which("node")
    assert node, "Node mit eingebautem WebSocket für CDP benötigt"
    profil = tmp_path / "browserprofil"
    with (tmp_path / "browser.log").open("w", encoding="utf-8") as log:
        p = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--remote-debugging-port=0", f"--user-data-dir={profil}",
            "about:blank"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **verborgen_kwargs())
        try:
            active = profil / "DevToolsActivePort"
            warte_auf(lambda: active.exists() and len(active.read_text().splitlines()) >= 2,
                       "Browser-CDP startet nicht")
            port, pfad = active.read_text().splitlines()[:2]
            run = subprocess.run([node, "--input-type=module", "-e",
                probe.replace("const assert = require('node:assert/strict');", "import assert from 'node:assert/strict';").replace("__FENSTER__", str(fensterzahl(probedaten()))),
                "ws://127.0.0.1:" + port + pfad, glance[0]],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=BUDGET,
                **verborgen_kwargs())
            assert run.returncode == 0, run.stdout + run.stderr
            print(run.stdout)
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=BUDGET)


def test_echter_browser_fenster_chips_uhr_reload(glance, tmp_path):
    browser_pruefen(glance, tmp_path, CDP_PROBE)


@pytest.mark.parametrize('quellname', ['wartende', 'halte', 'wiedervorlagen', 'routinen'])
def test_echter_browser_schreibfehler_aus_index_und_erholung(glance, tmp_path, quellname):
    """V9-R1: alte ok-Hülle darf einen gesperrten Schreibweg nicht verdecken."""
    url, ziel = glance
    pfad = ziel / 'assets/daten/index.json'
    original = pfad.read_text(encoding='utf-8')
    index = json.loads(original)
    quelle = ziel / ('assets/daten/' + quellname + '.json')
    vorher = quelle.read_bytes()
    index['schreibfehler'] = {quellname: {'art': 'exit', 'text': 'Datei gesperrt',
                                         'seit': index['sammler_lauf_um']}}
    try:
        for fehler in (True, False):
            ce.json_schreiben(pfad, index if fehler else json.loads(original))
            # Beide Glance-Seiten haben eigene V8-Caches; erst deren Zustand
            # prüfen, sonst kann die zweite Seite noch den vorigen Index zeigen.
            for slug in ('uebersicht', 'mein-dashboard'):
                warte_auf(lambda: (('data-schreibquelle="' + quellname + '"') in
                    http(url + '/api/pages/' + slug + '/content/')) == fehler,
                    'Glance übernimmt Schreibfehler-Index nicht: ' + slug)
            probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="w_kpi"]').click()`);
  for(let tick=0;tick<2;tick++){
    const zustand=await ev(`(()=>{__timers[60000]();return {
      hinweis:document.querySelector('.cmd').textContent.includes('Schreibfehler: __QUELLE__'),
      eigene:Array.from(document.querySelectorAll('.teil[data-quelle="__QUELLE__"]')).every(n=>n.classList.contains('ks-rot')),
      kopf:Array.from(document.querySelectorAll('.cmd [data-quelle="__QUELLE__"]')).map(n=>n.classList.contains('ks-rot')),
      andere:document.querySelectorAll('.teil.ks-rot:not([data-quelle="__QUELLE__"]),.teil.ks-alt,.cmd .ks-rot[data-quelle]:not([data-quelle="__QUELLE__"])').length};})()`);
    assert.equal(zustand.hinweis,__FEHLER__);
    assert.equal(zustand.eigene,__FEHLER__);
    assert.deepEqual(zustand.kopf,Array(__KOPFZAHL__).fill(__FEHLER__));
    assert.equal(zustand.andere,0);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({schreibfehler:__FEHLER__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
            # Eigenes Profil je Start: kein DevToolsActivePort des beendeten Browsers.
            lauf = tmp_path / str(fehler)
            lauf.mkdir()
            browser_pruefen(glance, lauf, probe.replace('__FEHLER__', json.dumps(fehler))
                .replace('__QUELLE__', quellname).replace('__KOPFZAHL__', '2' if quellname == 'halte' else '1'))
            assert quelle.read_bytes() == vorher
    finally:
        ce.atomar(pfad, original)


# Unabhängige Soll-Größen aus dem Entwurf, insbesondere die 19 Audit-Lücken.
# Nicht aus den Optionen erzeugt: Entfernen einer Auswertung muss rot werden.
ENTWURF_AUSWERTUNGEN = {
    "w_kpi": ["Älteste Tage", "älteste Tickets", "Markensummen", "Altersverteilung", "#2818"],
    # W14 E2b: verständliche Beschriftung, dieselbe Alterszahl und Ticket-Zuordnung.
    "h_kpi": ["Ältester wartet seit", "9 Tage", "älteste Tickets", "Älter als 5 Tage: 1", "9 Tage: 1", "#2818"],
    "wv_kpi": ["Stichtag", "Park-Einträge gesamt", "Messweg fehlt", "Befunde gesamt: 2", "Sonstige: 0"],
    # W14 E5: dieselbe vollständige Halt-Verteilung jetzt in der Kopfkarte.
    "hp_kpi": ["Älteste Tage", "Offene Zeilen: 2", "Handgriffe: 1", "Wofür das Set angehalten hat"],
    "hz_halt": ["Offene Zeilen gesamt: 2", "Handgriffe"],
    "hz_alter": ["Offene Zeilen gesamt: 2", "Ältestes Alter: 9 Tage"],
    "wv_tab": ["Datei", "Zeile", "Herkunft aller Einträge", "Quellen gelesen", "Einträge gesamt"],
    "wv_art": ["review fällig", "Messweg fehlt", "Review fehlt", "Auslöser fehlt", "Messweg unlesbar", "Messweg ungemessen", "Park-Einträge gesamt", "Befunde gesamt: 2", "Sonstige: 0"],
    "ro_tab": ["Fälligkeit", "Letzte Meldung", "Fälle: 2"],
    # W14 E7: dieselben drei Fallfelder jetzt mit lesbaren Spaltennamen.
    "ro_meld": ["Fälle", "Routine", "Text", "Seit"],
    "mo_prog": ["Abrufnamen gesamt"],
    "gl_zahlen": ["Quelle fehlt: Test-Quittungen"],
    "gl_aus": ["Ohne Ende heißt nicht läuft", "Quelle fehlt: zentrale Lauf-Liste"],
    "sy_tacho": ["CPU ohne Zuordnung", "Ruhe-CPU Mittel 24 h"],
    # W14 E8: dieselben Kennzahlen im Detail-Kopf und Laufwerke/Aufträge mit lesbaren Spalten- und Feldnamen.
    "sy_kenn": ["24 h", "7 Tage", "Freier RAM", "Wartende Starts", "Laufwerk", "Frei in GB"],
    "sy_dienste": ["Prometheus-Serien", "Intervall", "Scrape-Dauer (s)", "Prometheus-Auftrag"],
    "sk_tab": [".py-Dateien in scripts/", "Einträge gesamt", "Dateien in scripts/hooks/"],
    "ti_zahlen": ["Quelle fehlt: geschlossen seit Stichtag"],
    "ti_notw": ["notwendigkeit gesamt: 13", "dringlichkeit gesamt: 8"],
    # W14 E6: gleiche Angaben als Kopfzahl und beschriftete Volltextfelder statt JSON-Schlüssel.
    "vg_ideen": ["Älteste Idee in Tagen", "Angelegt", "Alter", "Quelle fehlt: dokumentierter Sichtungsstand", "#2618"],
}


@pytest.mark.parametrize("kennung", [i for gruppe in IDS for i in gruppe.split()])
def test_entwurf_alle_groessen_je_kennung_echt(glance, kennung):
    """Fährt den echten Renderer, nicht nur eine Sammlung von Pfad-Zeichenketten."""
    from html import unescape
    # W8: ungekürzter Feld-/Inhaltsvertrag wandert auf die Detail-Seite;
    # Startseiten-Limit und N werden separat am echten Renderer geprüft.
    # E13: dieselben ursprünglichen Feld-/Auswertungsansprüche am bleibenden Leser.
    ursprung = kennung
    kennung = {'w_kpi': 'w_tab', 'h_kpi': 'hg_tab', 'wv_kpi': 'wv_tab', 'hp_kpi': 'hz_prot'}.get(kennung, kennung)
    detail_slugs = {p['slug'] for p in config_lesen()['pages'] if p['slug'].endswith('-detail')}
    slug = kennung + '-detail' if kennung + '-detail' in detail_slugs else 'uebersicht'
    content = http(glance[0] + f'/api/pages/{slug}/content/')
    html = kachel_html(content, kennung)
    # W14 E9: dieselben Kopfzahlen auch für die vier neuen Seiten außerhalb des Panels lesen.
    text = unescape(re.sub(r"<[^>]+>", " ", content if kennung in {'hg_tab', 'h_kpi', 'w_kpi', 'w_tab', 'wv_kpi', 'wv_tab', 'hp_kpi', 'hz_prot', 'vg_ideen', 'ro_tab', 'ro_meld', 'ro_alle', 'gl_tab', 'te_mut', 'te_quar', 'te_ci', 'sy_kenn', 'sy_dienste', 'ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste'} else html))
    widget = next(w for w in teile(config_lesen()) if w["options"]["teil"] == ursprung)
    o = widget["options"]
    for feld in o["felder"] + o["zusatz"]:
        # W14 E2: Datenpfade unverändert; laienlesbare Namen im gewählten Bild.
        titel = ({'Befehl': 'Was bisher geschah', 'Warum nur Hans': 'Warum nur Du',
                  'Handgriff': 'Der Handgriff im Wortlaut', 'Tage': 'Wartet seit',
                  'Alle Handgriffe': 'Handgriffe'}.get(feld['titel'], feld['titel'])
                 if kennung in {'hg_tab', 'h_kpi'} else feld['titel'])
        # W14 E4: Quellpfade bleiben; Beschriftungen folgen dem abgenommenen Seitenvertrag.
        if kennung in {'w_kpi', 'w_tab', 'wv_kpi', 'wv_tab'}:
            titel = {'Wartende': 'Tickets warten auf Deine Antwort', 'Älteste in Tagen': 'Das älteste ruht seit',
                     'Frage': 'Frage an Dich', 'Stand': 'Stand laut Ticket', 'Tage seit Änderung': 'Ruht seit',
                     'Fällig': 'Fällige Wiedervorlagen', 'Review': 'Prüfdatum',
                     'Tage überfällig': 'Fällig seit', 'Einträge gesamt': 'Park-Einträge gesamt'}.get(titel, titel)
        # W14 E5: gleiche Felder unter lesbaren Vertragsüberschriften, Zahlen im Kopf.
        if kennung in {'hp_kpi', 'hz_prot'}:
            titel = {'Ticket': 'Ticket', 'Halt': 'Halt und Stellung', 'Stellung': 'Halt und Stellung',
                     'Alter in Tagen': 'Alter', 'Frage': 'Frage, bei der das Set angehalten hat',
                     'Vorläufige Wahl': 'Gewählt (vorläufig)', 'Rückholweg': 'So holst Du es zurück'}.get(titel, titel)
        # W14 E6: Anzahl/ältestes Alter im Kopf, Ideen vollständig in der Liste.
        if kennung == 'vg_ideen':
            titel = {'Ideen mit Angelegt / Alter / Titel / Link': 'Angelegt'}.get(titel, titel)
        # W14 E7: dieselben Felder unter Vertragsnamen, Kopfzahlen außerhalb des Panels.
        if kennung == 'ro_alle':
            titel = {'Ort': 'Welt'}.get(titel, titel)
        if kennung == 'ro_meld':
            titel = {'Handlungsbedarf': 'Meldungen ohne Fall', 'Vollständige Fälle je Routine (Text und seit)': 'Fälle'}.get(titel, titel)
        # W14 E8: dieselben Felder unter Vertragsnamen, Kopfzahlen im Detail-Kopf.
        if kennung == 'te_ci':
            # E8 Nachtrag: dieselbe Zählkarte heißt jetzt deutsch „bestanden“; Rohwert bleibt im Tooltip.
            titel = {'Zehn Läufe (V12)': 'bestanden', 'Jüngster abgeschlossener nicht übersprungener Lauf': 'Letzter aussagekräftiger Lauf',
                     'Läufe und Links': 'Titel'}.get(titel, titel)
        if kennung == 'sy_kenn':
            titel = {'Ruhe-CPU Prozent': 'Ruhe-CPU 24 h', 'Freie Laufwerke in GB': 'Frei in GB'}.get(titel, titel)
        if kennung == 'sy_dienste':
            titel = {'Dienst': 'Art', 'Prometheus Serien im Kopf-Block': 'Prometheus-Serien',
                     'Prometheus Jobs / Lage / Scrape-Intervall / Scrape-Dauer (s)': 'Scrape-Dauer (s)'}.get(titel, titel)
        # E13: nur der Blocktitel nennt jetzt die tatsächliche Gruppenzahl.
        if kennung == 'sy_top5':
            n = len(probedaten()['system']['top_cpu' if 'CPU' in titel else 'top_ram'])
            titel = titel.replace('(Top 5)', '(1 Gruppe)' if n == 1 else f'(alle {n} Gruppen)')
        assert titel in text, (kennung, feld)
    for erwartung in ENTWURF_AUSWERTUNGEN.get(ursprung, []):
        assert erwartung in text, (kennung, erwartung, text)
    if o["art"] == "hinweis":
        assert o["hinweis"] in text
    # W13 E6: Bereich-7-Seiten tragen ihre Frische wie alle Detailseiten im Kopf.
    if o["art"] == "hinweis" and slug not in detail_slugs:
        # Feste Kennungen: derselbe Datenvertrag, kein pauschaler Freibrief für neue IDs.
        if kennung in {'lf0', 'lf1', 'lf3', 'lf_weg', *KE_IDS, *RK_IDS}:
            # V7-Begruendung W9 G: alle neuen Leser tragen jetzt Quellstand;
            # vorher nur lf0. Keine Ausnahme fuer einen fehlenden Stand.
            assert 'data-erzeugt=' in html and 'class="ks-alter"' in html
        else:
            assert 'data-erzeugt=' not in html and 'class="ks-alter"' not in html
    else:
        assert 'data-erzeugt=' in html
        if slug in detail_slugs:
            # W14 E2b: dieselbe Frischeanzeige einmal im Kopf, nicht nochmals im Körper.
            from bs4 import BeautifulSoup
            dom = BeautifulSoup(content, 'html.parser')
            kopf = dom.select_one('.detail-kopf')
            panel = dom.select_one('#p-' + kennung)
            assert kopf['data-erzeugt'] == panel['data-erzeugt']
            assert kopf['data-quelle'] == panel['data-quelle']
            assert kopf['data-warn-ab-s'] == panel['data-warn-ab-s']
            assert len(kopf.select('.ds .ks-alter')) == 1
            # E5: ausschließlich der eigene Tafel-Quellstand darf im Panel altern;
            # halte bleibt im gemeinsamen Kopf, alle anderen Seiten ohne Ausnahme.
            alter = panel.select('.ks-alter')
            assert len(alter) == (1 if kennung == 'ht_tafel' else 0)
            if kennung == 'ht_tafel':
                assert alter[0].find_parent(attrs={'data-quelle': 'tafel'}) is not None
        else:
            assert 'class="ks-alter"' in html
    if kennung == "ro_meld":
        # W14 E7: vollständiger Text und derselbe Zeitpunkt als Ortszeit statt ISO, keine Zusammenfassung.
        for fall in probedaten()["routinen"]["faelle"]:
            zeit = datetime.fromisoformat(fall['seit']).astimezone().strftime('%d.%m.%Y %H:%M')
            assert fall["text"] in text and zeit in text
    if kennung == "vg_ideen":
        for idee in probedaten()["vergessen"]["ideen"]:
            # W14 E6: derselbe Zeitpunkt in Ortszeit statt ISO; URL und Titel bleiben Pflicht.
            zeit = datetime.fromisoformat(idee['angelegt']).astimezone().strftime('%d.%m.%Y %H:%M')
            assert idee["titel"] in text and zeit in text
            assert idee["url"] in unescape(html)


@pytest.mark.parametrize("quelle,kennung,liste", [
    # E13: volle Altersprüfung ohne verlorene Assertions auf den bleibenden Seiten.
    ("wartende", "w_tab", "eintraege"), ("halte", "hg_tab", "handgriffe"),
    ("halte", "hz_prot", "protokolle"),
])
def test_alterauswertung_rechnet_alle_zeilen_echt(glance, quelle, kennung, liste):
    """Verschiedene Alter samt unbekannt: Max, Verteilung, Links und >5-Zahl."""
    from copy import deepcopy
    from html import unescape
    url, ziel = glance
    pfad = ziel / "assets/daten" / (quelle + ".json")
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    rows = []
    for nr, tage in enumerate((0, 3, 3, 6, None), 41):
        row = deepcopy(huelle["daten"][liste][0])
        row.update(nr=nr, alter_tage=tage, url=f"https://example.test/{nr}")
        if quelle == "wartende":
            row["marken"] = ["wartet-auf-hans", "grund:ziel"]
        rows.append(row)
    huelle["daten"][liste] = rows
    if quelle == "wartende":
        huelle["daten"].update(anzahl=5, aelteste_tage=6)
    else:
        huelle["daten"]["offen_gesamt"] = len(huelle["daten"]["handgriffe"]) + len(huelle["daten"]["protokolle"])
        import cockpit_quellen as cq
        cq.halte_auswahl(huelle['daten'])
    ce.schema_pruefen(quelle, huelle["daten"])
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            # W8: Altersverteilung vollständig auf Details, Kennzahl separat.
            content = http(url + f"/api/pages/{kennung}-detail/content/")
            # W14 E2: Altersverteilung im Kopf, weiter aus der echten Quelländerung prüfen.
            # W14 E4: Wartenden-Altersverteilung liegt wie Handgriffe im Kopf.
            # W14 E5: auch Protokoll-Alter im Kopf, alle Alterszahlen bleiben Pflicht.
            html = content  # E13: alle drei Kopf-Auswertungen gehören zur bleibenden Seite.
            return html if "3 Tage: 2" in html else None
        html = warte_auf(neu, "Altersverteilung nicht übernommen (V8)")
        text = ' '.join(unescape(re.sub(r"<[^>]+>", " ", html)).split())
        # W14 E2b: nur der Handgriff-Kopf nennt das Alter jetzt mit Einheit;
        # Wartende und Protokolle behalten den bisherigen Wortlaut.
        aelteste = "Ältester wartet seit 6 Tage" if kennung == 'hg_tab' else "Älteste Tage: 6"
        for erwartung in (aelteste, "0 Tage: 1", "3 Tage: 2", "6 Tage: 1", "Alter unbekannt: 1"):
            assert erwartung in text
        assert 'href="https://example.test/44">#44</a>' in html
        if kennung == "hg_tab":  # E13: gleicher Altersvertrag.
            assert "Älter als 5 Tage: 1" in text
            # W14 E2: null und 0 dürfen trotz gleichem numerischen Sortierwert
            # keinen Datensatz verdoppeln oder verlieren; keine neue Test-ID.
            from bs4 import BeautifulSoup
            dom = BeautifulSoup(html, 'html.parser')
            eintraege = dom.select('.dl-eintrag')
            assert len(eintraege) == len(rows)
            assert sorted(int(e['data-pos']) for e in eintraege) == list(range(len(rows)))
            # E2b Audit: unbekannt ist kein bekanntes Alter von null Tagen.
            assert dom.select_one('.dl-gruppe[data-nr="45"] > summary small').get_text(' ', strip=True) == '1 Handgriff · Alter unbekannt'
            assert dom.select_one('.dl-gruppe[data-nr="41"] > summary small').get_text(' ', strip=True) == '1 Handgriff · ältester heute'
            # E2d ersetzt Rang 0: null bleibt als leeres Attribut erkennbar, auch für den JS-Sortierer.
            assert dom.select_one('.dl-gruppe[data-nr="45"] .dl-eintrag')['data-alter'] == ''
            assert dom.select_one('.dl-gruppe[data-nr="41"] .dl-alter').get_text(strip=True) == 'heute'
            # Dieselbe Test-ID deckt zusätzlich gemischte Gruppen, fehlende Felder
            # und die Einzahl ab; die vollständigen Auswertungen oben bleiben bestehen.
            for nr, tage in ((45, 1), (44, None), (46, None)):
                row = deepcopy(rows[0])
                row.update(nr=nr, alter_tage=tage)
                if nr == 46:
                    del row['alter_tage']
                rows.append(row)
            # W14 E3: auch nach dieser Rohzeilen-Erweiterung Gruppen neu liefern;
            # das fehlende Altersfeld bleibt im tatsächlichen Test-JSON fehlend.
            ableitung = dict(huelle['daten'], handgriffe=[dict(r, alter_tage=r.get('alter_tage')) for r in rows])
            cq.halte_auswahl(ableitung)
            huelle['daten']['gruppen'] = ableitung['gruppen']
            ce.json_schreiben(pfad, huelle)
            def gruppen_neu():
                content = http(url + f'/api/pages/{kennung}-detail/content/')
                dom = BeautifulSoup(content, 'html.parser')
                return dom if len(dom.select('.dl-eintrag')) == len(rows) else None
            dom = warte_auf(gruppen_neu, 'Gemischte Altersgruppen nicht übernommen')
            for nr, erwartung in ((45, '2 Handgriffe · ältester 1 Tag'),
                                  (44, '2 Handgriffe · ältester 6 Tage'),
                                  (46, '1 Handgriff · Alter unbekannt')):
                assert dom.select_one(f'.dl-gruppe[data-nr="{nr}"] > summary small').get_text(' ', strip=True) == erwartung
            assert sorted(int(e['data-pos']) for e in dom.select('.dl-eintrag')) == list(range(len(rows)))
            # W14 E3 Audit (cr-f0b2cb727875-0a45064-1): an das <li> der „Altersverteilung (Tage)“ gebunden, weil die
            # Zahl auch in der Balken-Zeile darüber steht; erst ab zwei Unbekannten (hier null, null, fehlend) fällt
            # der GJSON-Filter auf, der null nicht zählt.
            verteilung = [li.get_text(' ', strip=True) for block in dom.select('details')
                          if block.summary.get_text(strip=True) == 'Altersverteilung (Tage)' for li in block.select('li')]
            assert 'Alter unbekannt: 3' in verteilung, verteilung
            bekannt = dom.select('.dl-gruppe[data-nr="45"] .dl-eintrag[data-alter="1"]')[0]
            assert bekannt.select_one('.dl-alter').get_text(strip=True) == '1 Tag'
            assert bekannt.select_one('.dl-tage').get_text(strip=True) == '1 Tag'
        if kennung == "w_tab":  # E13: Markensummen bleiben vollständig geprüft.
            assert "wartet-auf-hans: 5" in text and "grund:ziel: 5" in text
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "3 Tage: 2" not in http(url + f"/api/pages/{kennung}-detail/content/"),
                  "Ursprüngliche Altersquelle nicht wiederhergestellt")


@pytest.mark.parametrize("parkzahl,arten,sonstige", [
    (1, ["review_faellig", "messweg_fehlt"], 0),
    (3, ["review_faellig", "messweg_fehlt", "ausloeser_fehlt", "review_fehlt"], 2),
    (2, [], 0),
])
def test_wiedervorlagen_befunde_nicht_von_parks_abziehen_echt(glance, monkeypatch, tmp_path, parkzahl, arten, sonstige):
    """CLI-Grenze ersetzt, Leser/Schema/Glance echt: Überlappung und Parks ohne Befund."""
    # E16: Papier-Ort ist eine Eingabe, nicht die produktive Werkstatt.
    for rel in ('docs/vorhaben', 'docs/worker'):
        (tmp_path / rel).mkdir(parents=True)
    monkeypatch.setenv('KS_PAPIER_ROOT', str(tmp_path))
    import cockpit_quellen as cq
    from html import unescape
    eintrag = {"quelle": "github_ticket", "id": "#7", "review": "2026-11-25",
        "tage_ueber": 4, "ausloeser": None, "datei": "https://example.test/7", "zeile": None}
    roh = {"stichtag": "2026-11-29", "quellen": [{"status": "gelesen"}],
        "parks": [{"quelle": "github_ticket"} for _ in range(parkzahl)],
        "eintraege": [dict(eintrag, art=art) for art in arten]}
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(roh))
    daten = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", daten)
    url, ziel = glance
    pfad = ziel / "assets/daten/wiedervorlagen.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["daten"] = daten
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            html = http(url + "/api/pages/uebersicht/content/")
            # W8: keine Zusatzabsätze an der Kennzahl; voller Vertrag auf Details.
            detail = http(url + "/api/pages/wv_tab-detail/content/")  # E13: bleibende Seite.
            art_detail = http(url + '/api/pages/wv_art-detail/content/')
            # W14 E4: Befundsumme steht für wv_kpi im Kopf, wv_art bleibt gleich.
            kacheln = [detail, kachel_html(art_detail, "wv_art")]
            kopf = f'Befund-Art ({len(arten)} Befunde bei {parkzahl} geparkten Einträgen)'
            tabelle = kachel_html(html, "wv_tab")
            # V8: jedes Widget hat einen eigenen Cache. Gleiche Summen können
            # noch aus der alten Probe stammen; auch den konkreten Eintrag lesen.
            tabelle_neu = ("Quelle fehlt: Auslöser" in tabelle if "review_faellig" in arten
                           else "Keine Einträge im Schnappschuss." in tabelle)
            # Die verlegte Quellenprüfung liest einen weiteren Widget-Cache:
            # auch dessen konkreten Eintrag abwarten, keine längere Zeitgrenze.
            tab_detail = unescape(kachel_html(http(url + '/api/pages/wv_tab-detail/content/'), 'wv_tab'))
            # E4: gleicher Quellwert/Dateipfad im Volltext statt Tabellen-Zusatzzeile.
            detail_neu = (('<h3>Quelle</h3><p>ticket</p>' in tab_detail and eintrag['datei'] in tab_detail)
                          if 'review_faellig' in arten else 'Keine Einträge.' in tab_detail)
            return html if tabelle_neu and detail_neu and kopf in kachel_html(html, 'wv_art') and all(f"Befunde gesamt: {len(arten)} · Sonstige: {sonstige}" in k for k in kacheln) else None
        html = warte_auf(neu, "Befund-Zahlen nicht korrekt übernommen (V8)")
        assert f'Befund-Art ({len(arten)} Befunde bei {parkzahl} geparkten Einträgen)' in kachel_html(html, 'wv_art')
        # E13: dieselben Befund-/Parkzahlen auf wv_tab statt der Dublette.
        for kennung in ("wv_tab", "wv_art"):
            content = http(url + f'/api/pages/{kennung}-detail/content/')
            kachel = content if kennung == 'wv_tab' else kachel_html(content, kennung)
            if kennung == "wv_tab":
                # E4: exakte Parkzahl am benannten Kopf-Feld statt im alten Facts-Block.
                from bs4 import BeautifulSoup
                assert BeautifulSoup(content, 'html.parser').select_one('[data-feld="daten.gesamt"]').get_text(strip=True) == f'Park-Einträge gesamt: {parkzahl}'
            else:
                # W14 E10: dieselbe exakte Parkzahl in der benannten Kopfkarte,
                # nicht mehr im alten Zusatz-Kasten; Befundsumme bleibt separat im Panel geprüft.
                from bs4 import BeautifulSoup
                karte = BeautifulSoup(content, 'html.parser').select_one(
                    '.detail-kopf .dk-kennzahl[data-feld="daten.gesamt"] > b')
                assert karte is not None and karte.get_text(strip=True) == str(parkzahl)
            assert "Sonstige: -" not in kachel
        if "review_faellig" in arten:
            kachel = unescape(kachel_html(http(url + '/api/pages/wv_tab-detail/content/'), "wv_tab"))
            assert "Quelle fehlt: Auslöser" in kachel
            # W14 E4: dieselben sechs Quellfelder und Quelle im nativen Aufklapper;
            # E4 Code-Review 2fb4ec16057a: fehlende Zeile erhält wieder den
            # bisherigen Lückenhinweis statt Leerraum/None/null; dieselbe Feldprüfung.
            from bs4 import BeautifulSoup
            rows = BeautifulSoup(kachel, 'html.parser').select('.dl-eintrag')
            assert len(rows) == 1
            row = rows[0]
            for titel, wert in [('Kennung', eintrag['id']), ('Prüfdatum', eintrag['review']),
                                ('Datei', eintrag['datei']), ('Zeile', 'Quelle liefert dazu nichts'),
                                ('Auslöser', 'Quelle fehlt: Auslöser'), ('Quelle', 'ticket')]:
                assert row.select_one(f'h3:-soup-contains("{titel}") + p, h3:-soup-contains("{titel}") + pre').get_text(strip=True) == wert
            assert row.select_one('.dl-alter').get_text(strip=True) == '4 Tage'
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Quelle fehlt: Auslöser" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), "wv_tab")
                  and "Befunde gesamt: 2 · Sonstige: 0" in http(url + "/api/pages/wv_tab-detail/content/"),  # E13: Rückprüfung bleibt.
                  "Wiedervorlagen-Probe nicht wiederhergestellt")


@pytest.mark.parametrize("art,exitcode", [(None, None), ("erfolg", 0)])
def test_routinen_null_als_hinweis_exit_null_nicht_nullnummer(glance, art, exitcode):
    """Nullable Felder in Meldung und Fenster; echte Exit-0 bleibt sichtbar."""
    url, ziel = glance
    pfad = ziel / "assets/daten/routinen.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["daten"]["routinen"][0].update(art=art, exit=exitcode, letzter_lauf=None)
    ce.schema_pruefen("routinen", huelle["daten"])
    meldung = "Quelle liefert dazu nichts" if art is None else art
    exittext = "Quelle liefert dazu nichts" if exitcode is None else str(exitcode)
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            kachel = kachel_html(http(url + "/api/pages/ro_tab-detail/content/"), "ro_tab")
            return kachel if f"Letzte Meldung: {meldung} · Exit {exittext}" in kachel else None
        detail = warte_auf(neu, "Nullable Routinen-Felder nicht übernommen (V8)")
        assert f"Letzte Meldung: {meldung} · Exit {exittext}" in detail
        def start_neu():
            html = kachel_html(http(url + '/api/pages/uebersicht/content/'), 'ro_tab')
            # E11/V7: gleiche Nullable-/Exit-0-Prüfung, Feldpaare jetzt als dt/dd.
            return html if f'<dt>Art</dt><dd>{meldung}</dd>' in html and f'<dt>Exit-Code</dt><dd>{exittext}</dd>' in html else None
        html = warte_auf(start_neu, 'Routinen-Startseiten-Cache noch nicht übernommen (V8)')
        assert f'<dt>Art</dt><dd>{meldung}</dd>' in html
        assert f'<dt>Exit-Code</dt><dd>{exittext}</dd>' in html
        assert '<dt>Letzter Lauf</dt><dd>Quelle liefert dazu nichts</dd>' in html
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: f"Letzte Meldung: {meldung} · Exit {exittext}" not in kachel_html(http(url + "/api/pages/ro_tab-detail/content/"), "ro_tab"),
                  "Routinen-Probe nicht wiederhergestellt")


def test_browser_bereichsspeicher_anker_und_belege_8081(tmp_path):
    """Opt-in Hand-Nachprobe: V9-Port 8081, eigener Ausgabeort, kein Dauerprozess.

    H5: KS_COCKPIT_BELEGE benennt ausschließlich den eigenen Wegwerf-Belegort.
    V1-Abweichung: echter Browser und echte Glance-Templates sind das Prüfziel.
    """
    belege = os.environ.get("KS_COCKPIT_BELEGE")
    if not belege:
        pytest.skip("bewusst: Screenshots nur im ausdrücklich benannten eigenen Belegort")
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
import fs from 'node:fs';
const belege=__BELEGE__;
fs.mkdirSync(belege,{recursive:true});
await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1100,deviceScaleFactor:1,mobile:false});
await send('Page.navigate',{url:url+'/uebersicht#g8'});
await wait(`document.querySelectorAll('.ber').length===12&&document.querySelector('#g8').open`);
await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=['g8','g10'].includes(n.id));`);
await wait(`localStorage.getItem('ks_w3_bereiche_v1')==='["g8","g10"]'`);
let origin=await ev('performance.timeOrigin');
await ev(`__clock=performance.timeOrigin+300001;__timers[300000]();`);
await wait('performance.timeOrigin!=='+origin+'&&document.querySelectorAll(".ber").length===12');
assert.deepEqual(await ev(`Array.from(document.querySelectorAll('.ber[open]'),n=>n.id)`),['g8','g10']);
// Bereits gespeichertes Zuklappen wird vom expliziten Anker überstimmt.
await ev(`location.hash='#g3'`);
await wait(`document.querySelector('#g3').open`);
assert.equal(await ev(`document.querySelectorAll('.teil').length`),__TEILZAHL__);
await ev(`document.querySelector('#g8').scrollIntoView()`);
await ev(`Promise.all(document.getAnimations().map(a=>a.finished))`);
fs.writeFileSync(belege+'/nachbesserung_uebersicht.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
await send('Page.navigate',{url:url+'/mein-dashboard'});
await wait(`document.querySelectorAll('.chip').length===__TEILZAHL__`);
await ev(`document.querySelector('.pre[data-set="mo_kenn,mo_matrix,gl_tab,gl_zahlen"]').click()`);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),4);
await ev(`Promise.all(document.getAnimations().map(a=>a.finished))`);
fs.writeFileSync(belege+'/nachbesserung_dashboard.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
assert.deepEqual(errors,[]);
console.log(JSON.stringify({port:8081,bereiche:12,teile:__TEILZAHL__,bereichsspeicher:'Auto-Erneuern',anker:'g8 Start / g3 hashchange',screenshots:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    with glance_starten(tmp_path / "probe8081", True, port=8081) as instanz:
        browser_pruefen(instanz, tmp_path, probe.replace("__BELEGE__", json.dumps(belege)))


def test_teile_abgleich_neu_erzeugen(glance):
    """Opt-in Beleg aus geprüften Render-Ergebnissen, nie aus alten Ja/Nein-Werten.

    Der bisherige Abgleich liefert ausschließlich seine unveränderte Soll-Spalte.
    H5: nur der ausdrücklich gesetzte eigene Wegwerf-Belegort wird beschrieben.
    """
    belege = os.environ.get("KS_COCKPIT_BELEGE")
    if not belege:
        pytest.skip("bewusst: Abgleich nur im ausdrücklich benannten eigenen Belegort")
    pfad = Path(belege) / "teile_abgleich.md"
    soll = {}
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        spalten = zeile.split(" | ")
        if len(spalten) >= 5:
            kennung = spalten[0].removeprefix("| ")
            if kennung in ERWARTETE_FELDER:
                soll[kennung] = spalten[1]
    assert set(soll) | set(NACH_ENTWURF) == set(ERWARTETE_FELDER), "Soll-Spalte für alle 47 verbliebenen Entwurf-Teile erforderlich"
    zeilen = ["# SYS-COCKPIT-01 W3 – vollständiger Teile-Abgleich nach Nachbesserung", "",
        "CWD: `" + ROOT.as_posix() + "`.",
        "Soll: unveränderte Entwurf-Spalte aus ENTWURF_W1_runde5_b.html; Wellen-Papier nicht geöffnet.",
        "Ist: echte Glance-v0.8.8-Ausgabe; alle 57 Feldverträge nach W10 und alle verbliebenen Entwurf-Auswertungen geprüft.",
        "Ergebnis: 57 Teile, 12 Bereiche; **0 offene Nein-Zeilen**. Ja schließt die ausdrücklich verlangte sichtbare Quellenlücke ein, nicht einen erfundenen Wert.",
        "Gemeinsam: Datenstand/Alter nach V19; bei fehlender Quelle Hinweis ohne Alter. Listenstand bleibt separat vom Sammler-Alter.", "",
        "| Kennung | Entwurf zeigt (neben dem identischen Titel) | Kachel zeigt nach Korrektur | Feld der Quelle | gleich ja/nein |",
        "|---|---|---|---|---|"]
    widgets = {w["options"]["teil"]: w for w in teile(config_lesen())}
    for kennung, felder in ERWARTETE_FELDER.items():
        test_feldvertrag_je_kennung(kennung)
        test_entwurf_alle_groessen_je_kennung_echt(glance, kennung)
        o = widgets[kennung]["options"]
        sichtbar = [f["titel"] for f in o["felder"] + o["zusatz"]]
        sichtbar.extend(ENTWURF_AUSWERTUNGEN.get(kennung, []))
        if o["art"] == "gruppen":
            sichtbar.append(o["gruppentitel"] + " gruppiert und gezählt")
        elif o["art"] == "quarantaene":
            sichtbar.append("Datei-/Testzahlen, Listenstand/Listenalter, Pfad/Grund und vollständige Fensterdetails")
        elif o["art"] == "tickets":
            sichtbar.append("Alle offenen Tickets mit Marken/Links und Fenstern; Text und drei jüngste Kommentare mit id/zeit")
        nachher = "; ".join(dict.fromkeys(sichtbar))
        if o["hinweis"]:
            nachher = (nachher + "; " if nachher else "") + o["hinweis"]
        zeilen.append("| " + " | ".join((kennung, soll.get(kennung, "nicht im Entwurf (E18)"), nachher.replace("|", "/"),
            felder.replace("|", "/") if felder else "Hinweis gemäß §5", "ja")) + " |")
    zeilen.extend(["", "## Grenzen und echte Nachprobe", "",
        "Test-Quittungen: kein verlässliches Merkmal der Quittungen; sichtbarer Hinweis statt ticket-42-Heuristik.",
        "Geschlossen seit Stichtag: kein aktueller Stichtag im bindenden Schema; historisches 2026-11-17 wird nicht still zur heutigen Festlegung. Sichtbarer Hinweis.",
        "Ideen-Sichtungsstand: kein belegtes strukturiertes Feld; sichtbarer Hinweis samt Sichtungsregel, Liste/Angelegt/Alter/Links hingegen echt erhoben.",
        "Routinen ohne offenen Fälligkeitseintrag: ausdrücklich Quelle fehlt; vorhandene Fälligkeits-/Meldungszeilen vollständig angezeigt.",
        "Edge headless auf 8081: Bereichszustand nach Auto-Erneuern, Anker beim Laden und hashchange; 57 Teile und zwei Screenshots. Fenster/Chips/Uhr/Reload über die bestehenden echten Browserfälle.",
        "Screenshots: nachbesserung_uebersicht.png und nachbesserung_dashboard.png. Alle Probe-Prozesse über finally beendet; keine Aufgaben, kein Push/Landen.",
        "Keine neue Abnahme der Welle E15–E17 oder P-Bindung behauptet."])
    ce.atomar(pfad, "\n".join(zeilen) + "\n")
    from utils import validate_code_write
    validierung = validate_code_write(str(pfad))
    assert validierung["ok"], validierung
    print(validierung)


@pytest.mark.parametrize("quelle,kennung,listenfeld", [
    ("leistung", "le_dienste", "ziele"),
    ("system", "sy_dienste", "dienste"),
])
@pytest.mark.parametrize("ziele,alter_min,quellausfall,rot,gelb", [
    ([True, False], 0, False, True, False),
    ([True, True], 0, False, False, False),
    ([], 0, False, False, False),
    ([False], 35, False, True, False),
    ([True], 35, False, False, True),
    # G2 R8: auch alte gesunde Quellen bleiben neutral, nur Stand gelb.
    # W8 G2 R8 (#4052): 65 min alte Daten färben die Kachel nicht mehr rot; nur die Datenstand-Pille wird gelb (vorher Fall 65, False, True, False).
    ([True], 65, False, False, True),
    ([True], 0, True, True, False),
])
def test_echter_browser_dienstausfall_und_erholung(glance, tmp_path, ziele,
                                                alter_min, quellausfall, rot, gelb,
                                                quelle, kennung, listenfeld):
    """Audit: echte Quelle -> Glance -> Uhr/Farbe -> beide Seiten, kein DOM-Stub.

    Auch eine gesunde Messquelle kann einen ausgefallenen Dienst melden.
    Die Standard-Fixture ist allseits oben; hier bleibt jeder Eingriff lokal.
    """
    url, ziel = glance
    pfad = ziel / "assets/daten" / (quelle + ".json")
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    zeit = datetime.now(timezone.utc).timestamp() - alter_min * 60
    huelle["erzeugt_um"] = datetime.fromtimestamp(zeit, timezone.utc).isoformat()
    huelle["daten"][listenfeld] = [
        {"dienst": f"Dienst-{i}", "oben": oben} if quelle == "leistung" else
        {"name": f"Dienst-{i}", "lage": "oben" if oben else "unten", "info": "Probe"}
        for i, oben in enumerate(ziele)]
    if quellausfall:
        huelle["zustand"] = "ausgefallen"
        huelle["fehler"] = {"art": "exit", "text": "Dienste-Probe", "seit": huelle["versuch_um"]}
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            html = kachel_html(http(url + "/api/pages/uebersicht/content/"), kennung)
            return Seite(html).teile[0]["data-erzeugt"] == huelle["erzeugt_um"]
        warte_auf(uebernommen, "Glance übernimmt Dienste-Probe nicht")
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="le_dienste"]').click()`);
  const selector=slug==='uebersicht'?'#p-le_dienste':'#dgrid [data-id="le_dienste"]';
  for(let tick=0;tick<2;tick++){
    const farben=await ev(`(()=>{__timers[60000]();const n=document.querySelector('${selector}');return {rot:n.classList.contains('ks-rot'),gelb:!!n.querySelector('.ds.pill.warn'),andere:Array.from(document.querySelectorAll('.teil.ks-rot,.teil.ks-alt')).filter(n=>n.dataset.id!=='le_dienste').length};})()`);
    assert.deepEqual(farben,__FARBEN__);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({dienste:__FARBEN__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        andere = sum("url" in w and w["url"].endswith("/" + quelle + ".json")
                     and w["options"]["teil"] != kennung for w in teile(config_lesen()))
        browser_pruefen(glance, tmp_path, probe.replace("le_dienste", kennung).replace(
            "__FARBEN__", json.dumps(
                # G2 R8: nur Quellausfall färbt alle Teile rot;
                # Alter warnt am Stand, fachlicher Ausfall an der Dienstkachel.
                {"rot": rot, "gelb": gelb,
                 "andere": andere if quellausfall else 0})))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: Seite(kachel_html(
            http(url + "/api/pages/uebersicht/content/"), kennung)).teile[0]["data-erzeugt"] == json.loads(original)["erzeugt_um"],
            "Wiederhergestellte Dienstquelle noch nicht sichtbar")


# V1-Abweichung: Erststart und verlorene Widgets müssen am echten Glance/DOM
# sichtbar bleiben. Gleiches CDP-Protokoll wie oben, keine Produkt-Attrappe.
CDP_LUECKEN = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
const entfernen=__ENTFERNEN__;
await send('Page.addScriptToEvaluateOnNewDocument',{source:`
  const fehlen=${JSON.stringify(entfernen)};
  // Vor dem Produkt-Observer registriert: echter Transportverlust vor Montage.
  const observer=new MutationObserver(()=>{
    if(!fehlen.length)return;
    const treffer=fehlen.map(id=>document.querySelector('.ks-widget:has(.teil[data-id="'+id+'"])'));
    if(treffer.every(Boolean)){observer.disconnect();treffer.forEach(n=>n.remove());}
  });observer.observe(document,{childList:true,subtree:true});`});
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  assert.equal(await ev(`document.querySelectorAll('.teil').length`),__TEILZAHL__);
  assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen .k').length`),4);
  const erste=__ERSTSTART__;
  if(erste){
    assert.equal(await ev(`document.querySelector('.ks-sammler-text').textContent`),'Sammler nie gelaufen');
    assert.equal(await ev(`document.querySelector('#ks-ampel').textContent`),'Gesamt-Ampel: unbekannt (Quelle ausgefallen)');
    assert.equal(await ev(`Array.from(document.querySelectorAll('#ks-kopfzahlen .k b')).every(n=>n.textContent.includes('noch keine Daten'))`),true);
    assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen [data-erzeugt],#ks-kopfzahlen .ks-alter').length`),0);
    assert.equal(await ev(`document.querySelectorAll('.teil[data-fehlt="true"]').length`),0);
    assert.equal(await ev(`document.querySelectorAll('.teil[data-zustand="ausgefallen"]').length`),__DATENTEILE__);
    // W9-A/V7: ht_tafel ist jetzt Datenquelle mit eigenem, exakt geprueftem
    // Aufgabe-fehlt-Vertrag; alle bisherigen Quellen behalten die 404-Pruefung.
    assert.equal(await ev(`Array.from(document.querySelectorAll('.teil[data-zustand="ausgefallen"]')).every(n=>n.classList.contains('ks-rot')&&(n.dataset.id==='ht_tafel'?n.textContent.includes('Tafel-Lauf nicht eingerichtet · Aufgabe fehlt')&&n.querySelectorAll('.ks-stellung').length===0:n.textContent.includes('Quelle ausgefallen: fehlt')&&n.textContent.includes('HTTP 404')))`),true);
  }
  for(const id of entfernen){
    assert.equal(await ev(`document.querySelector('#p-${id}').textContent.includes('Teil fehlt: ${id}')`),true);
    assert.equal(await ev(`document.querySelector('#p-${id}').hasAttribute('data-erzeugt')`),false);
    if(id==='w_kpi')assert.equal(await ev(`document.querySelector('#ks-kopfzahlen').textContent.includes('Teil fehlt: w_kpi')`),true);
    if(id==='ro_meld')assert.equal(await ev(`document.querySelector('#ks-ampel').textContent.includes('Teil fehlt: ro_meld')`),true);
  }
  if(!erste){
    // Ein fehlendes Teil darf die übrigen Werte/Fenster nicht beschädigen.
    assert.equal(await ev(`document.querySelectorAll('.mdl').length`),__FENSTER__);
    assert.equal(await ev(`document.querySelector('#p-wv_art').textContent.includes('Bauplan')`),true);
    if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="ti_zuletzt"]').click()`);
    assert.equal(await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);const a=document.querySelector('a[href="#m-t2818"]');a.focus();a.click();const offen=document.querySelector('#m-t2818').classList.contains('open');document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return offen&&!document.querySelector('.mdl.open')&&document.activeElement===a;})()`),true);
  }
  if(slug==='mein-dashboard'){
    assert.equal(await ev(`(()=>{const c=document.querySelector('.chip[data-id="w_kpi"]');c.click();return c.getAttribute('aria-pressed')==='true'&&document.querySelector('#dgrid [data-id="w_kpi"]').textContent.includes(${erste?JSON.stringify('Quelle ausgefallen: fehlt'):JSON.stringify('Teil fehlt: w_kpi')});})()`),erste||entfernen.includes('w_kpi'));
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({erststart:__ERSTSTART__,entfernt:entfernen,bereiche:12,teile:__TEILZAHL__,kopfzahlen:4,chips:__TEILZAHL__,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""


def test_echter_erststart_ohne_alle_json_dateien(tmp_path):
    """Runde 2: nicht bloß index.json, sondern ALLE 13 Quellen fehlen."""
    if not os.environ.get("KS_COCKPIT_BROWSER"):
        pytest.skip("bewusst: Erststart-DOM-Probe benötigt ausdrücklich benannten KS_COCKPIT_BROWSER")
    # Wirklicher Kaltstart: Glance behält nach Quellausfällen zuvor gerenderte
    # Templates. Dateien eines warmen Prozesses zu verschieben ist kein Erststart.
    with glance_starten(tmp_path / "glance", False) as instanz:
        url, ziel = instanz
        assert not list((ziel / "assets/daten").glob("*.json"))
        # D13/V19: eine Lese-Adresse macht einen Hinweis nicht zur Daten-Kachel.
        # V7-Begruendung W9-G: elf Hinweise sind jetzt lesende Zahlenkacheln;
        # zaehle exakt nur die drei weiterhin quellenlosen Hinweise.
        hinweise = sum(w["options"]["art"] == "hinweis" and 'url' not in w
                       for w in teile(config_lesen()))
        # W9-A/V7: ht_tafel kommt als echte Quelle zu den bisherigen 45 hinzu;
        # keine geringere Pruefung, weiterhin alle Daten-Panels im DOM zaehlen.
        # E19: mo_hinweis ist Daten-Kachel, die drei Hinweise bleiben (#4052 W9-G).
        assert hinweise == 2 and TEILZAHL - hinweise == 59
        content = http(url + "/api/pages/uebersicht/content/")
        assert len(Seite(content).teile) == TEILZAHL, content
        assert 'data-sammler=' not in content
        probe = CDP_LUECKEN.replace("__ENTFERNEN__", "[]").replace("__ERSTSTART__", "true")
        browser_pruefen(instanz, tmp_path, probe.replace("__DATENTEILE__", str(TEILZAHL - hinweise)))


@pytest.mark.parametrize("fehlend", ["w_kpi", "ro_meld"])
def test_echter_browser_mit_54_widgets_baut_trotzdem_auf(glance, tmp_path, fehlend):
    probe = CDP_LUECKEN.replace("__ENTFERNEN__", json.dumps([fehlend])).replace("__ERSTSTART__", "false").replace("__DATENTEILE__", "0")
    browser_pruefen(glance, tmp_path, probe)


@pytest.mark.parametrize("alter_min,ausfall,guter_lauf", [
    (0, False, True), (35, False, True), (65, False, True),
    (5, True, True), (0, True, False),
])
def test_konto_hinweis_bleibt_ohne_heuristische_handgriffe(glance, tmp_path,
                                                     alter_min, ausfall, guter_lauf):
    """§5/V19: Konto-Zustand hat keine Quelle, auch nicht vermeintliche Indizien.

    Abhängigkeiten: halte.json darf mo_kz auf keiner Seite beeinflussen.
    Schema/Leser/CSS/Bestandsskripte: unverändert, neue Felder: leer.
    """
    url, ziel = glance
    pfad = ziel / "assets/daten/halte.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["erzeugt_um"] = datetime.fromtimestamp(
        time.time() - alter_min * 60, timezone.utc).isoformat() if guter_lauf else None
    if ausfall:
        huelle["zustand"] = "ausgefallen"
        huelle["fehler"] = {"art": "exit", "text": "Konto-Probe", "seit": huelle["versuch_um"]}
    if guter_lauf:
        huelle["daten"]["handgriffe"][0]["text"] = "Grafana anmelden, Konto Guthaben, C:/Temp/claude/Probe.py"
    else:
        huelle["daten"] = None
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            text = http(url + "/api/pages/uebersicht/content/")
            kacheln = [kachel_html(text, w["options"]["teil"]) for w in teile(config_lesen())
                       if w["options"]["art"] != "hinweis"
                       and w["url"].endswith("/halte.json")]
            return all(Seite(html).teile[0].get("data-erzeugt") == huelle["erzeugt_um"]
                       and Seite(html).teile[0]["data-zustand"] == huelle["zustand"]
                       for html in kacheln)
        warte_auf(uebernommen, "Konto-Handgriffe nicht übernommen")
        # W9-A Vertragswechsel: halte-Ausfall betrifft nur Zahlen/Kurzliste,
        # niemals die unabhaengig gelesenen Tafel-Stellungen (keine Abschwaechung).
        hinweis = kachel_html(http(url + "/api/pages/uebersicht/content/"), "ht_tafel")
        assert 'data-quelle="tafel"' in hinweis and 'data-zustand="ok"' in hinweis
        assert 'data-erzeugt=' in hinweis and 'ks-alter' in hinweis
        # V7 Lauf27: halte-Ausfall darf keine der eigenen Tafel-Stellungen entfernen.
        tafel = json.loads((ziel / 'assets/daten/tafel.json').read_text(encoding='utf-8'))
        assert hinweis.count('class="ks-schalter"') == len(tafel['daten']['stellungen'])
        warte_auf(lambda: ('Zum Abhaken nicht lesbar' in kachel_html(
            http(url + '/api/pages/uebersicht/content/'), 'ht_tafel')) == ausfall,
            'Halte-Subrequest nicht uebernommen')
        html = kachel_html(http(url + "/api/pages/uebersicht/content/"), "mo_kz")
        assert 'data-quelle=""' in html and 'data-zustand=""' in html
        assert "Quelle fehlt" in html
        assert "ks-alter" not in html and "data-erzeugt=" not in html
        assert "Konto-Probe" not in html and "Grafana anmelden" not in html
        assert 'href="#m-t2818"' not in html
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:__TEILZAHL__}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="mo_kz"]').click()`);
  const sel=slug==='uebersicht'?'#p-mo_kz':'#dgrid [data-id="mo_kz"]';
  const state=await ev(`(()=>{__timers[60000]();const n=document.querySelector('${sel}');return {rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt'),alter:!!n.querySelector('.ks-alter')};})()`);
  assert.deepEqual(state,__ZUSTAND__);
  assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Quelle fehlt')`),true);
  assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Grafana anmelden')`),false);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="ht_tafel"]').click()`);
  const hs=slug==='uebersicht'?'#p-ht_tafel':'#dgrid [data-id="ht_tafel"]';
  assert.equal(await ev(`document.querySelector('${hs}').textContent.includes('Zum Abhaken nicht lesbar')`),__AUSFALL__);
  assert.equal(await ev(`document.querySelectorAll('${hs} .ks-schalter').length`),__STELLUNGEN__);
  assert.equal(await ev(`document.querySelector('${hs}').dataset.quelle`),'tafel');
  assert.equal(await ev(`document.querySelector('${hs}').dataset.zustand`),'ok');
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({konto:__ZUSTAND__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace(
            "__ZUSTAND__", json.dumps({"rot": False, "gelb": False, "alter": False})).replace(
                "__AUSFALL__", json.dumps(ausfall)).replace(
                    "__STELLUNGEN__", str(len(tafel['daten']['stellungen']))))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: all(t.get("data-erzeugt") == json.loads(original)["erzeugt_um"]
            and t["data-zustand"] == "ok" for t in Seite(http(
                url + "/api/pages/uebersicht/content/")).teile if t["data-quelle"] == "halte"),
            "Halte-Quelle nicht wiederhergestellt")


@pytest.mark.parametrize("inhalt", [{}, {"sammler_lauf_um": "kaputt"}, "kein JSON"])
def test_sammlerstand_lesefehler_ist_nicht_erststart(glance, tmp_path, inhalt):
    """HTTP 200 ohne gültiges index-Schema ist kein fehlender erster Lauf."""
    url, ziel = glance
    pfad = ziel / "assets/daten/index.json"
    original = pfad.read_text(encoding="utf-8")
    try:
        ce.atomar(pfad, inhalt if isinstance(inhalt, str) else json.dumps(inhalt))
        from html import unescape
        warte_auf(lambda: 'data-sammler="' + json.loads(original)["sammler_lauf_um"] + '"'
            not in unescape(http(url + "/api/pages/uebersicht/content/")), "Indexänderung nicht übernommen")
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
assert.equal(await ev(`document.querySelector('.ks-sammler-text').textContent.includes('Sammlerstand nicht lesbar')`),true);
assert.equal(await ev(`document.querySelector('.ks-sammler').classList.contains('ks-rot')`),true);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({index:'Lesefehler sichtbar',fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe)
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: json.loads(original)["sammler_lauf_um"] in unescape(http(
            url + "/api/pages/uebersicht/content/")), "Index nicht wiederhergestellt")


# W13 E6 notwendigkeit: muss. Detailseiten Bereich 7. Beruehrt: glance.yml, CSS,
# Quellen-/Limit-Projektion, Erzeuger-Schema, pruefen_e15. Nachbarn: e5b*/e5c*/ke_*
# pruefen Kacheln und Fenster, keine eigene Seite.
E6_IDS = (*RK_IDS, *KE_IDS)


def _e6_zeilen(dom):
    """Name -> ganzer Text je Listeneintrag der Detailseite."""
    return {e.select_one('.dl-name').get_text(strip=True): e.get_text(' ', strip=True)
            for e in dom.select('.detail-liste .dl-eintrag')}


def _e6_lf_daten():
    """W13 E6c: Langfuse-Fixture auch ohne Glance nutzbar."""
    from datetime import timedelta
    import cockpit_quellen as cq
    jetzt = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
    tage = [dict(time_dimension=(jetzt - timedelta(days=i)).isoformat(), sum_totalCost=1.0,
                 sum_totalTokens=100, count_count=1) for i in range(14, -1, -1)]
    zahlen = dict(kosten_je_tag_14d={'daten': tage}, gesamtkosten_7d={'daten': [{'sum_totalCost': 7.0}]},
        kosten_je_modell_7d={'daten': []}, kosten_je_tagkombination_7d={'daten': []},
        pruef_urteil_30d={'daten': [dict(stringValue='GO', count_count=3),
            dict(stringValue='NO-GO', count_count=2), dict(stringValue='FEHLER', count_count=1)]},
        fund_bestaetigt_30d={'daten': []}, fund_bestaetigt_je_tag_14d={'daten': []},
        urteil_stimmt_mit_zweitpruefer_30d={'daten': []}, landen_tests_gruen_30d={'daten': []},
        merge_scores={'daten': [dict(id=f'ticket-{i}-merge-{i}-1', value=i % 2 == 0,
            timestamp=f'2026-12-{i:02d}T12:00:00Z') for i in (8, 9, 10, 11)]},
        pruef_runden={'daten': [dict(mittel=2.5, median=3.0, freigegeben=2, offen=1,
                                     beginn='2026-11-19T00:00:00Z')]})
    daten = dict(angeschlossen=True, hinweis='E6 Fixture', datenstand=jetzt.isoformat(),
                 alter_s=0, veraltet=False, zahlen=zahlen, kacheln=cq._lf_kacheln(zahlen, jetzt))
    return daten


def _e6_langfuse(render, tmp_path, *, fehler=False):
    """Echter Erzeuger-Weg (sammeln_quelle) mit den echten Langfuse-Kacheln."""
    import sys
    daten = _e6_lf_daten()
    roh = tmp_path / 'lf-roh.json'
    roh.write_text(json.dumps(daten), encoding='utf-8')
    skript = 'import sys;sys.stdout.buffer.write(open(sys.argv[1],"rb").read())'
    if fehler:
        skript = 'import sys;sys.exit(1)'
    ce.sammeln_quelle('langfuse', [sys.executable, '-c', skript, str(roh)], render.ziel)
    huelle = json.loads((render.ziel / 'assets/daten/langfuse.json').read_text(encoding='utf-8'))
    assert huelle['zustand'] == ('ausgefallen' if fehler else 'ok'), huelle['fehler']
    return huelle


def _e6_lf_seite(render, ident, huelle):
    from bs4 import BeautifulSoup
    assert ident + '-detail' in [p.get('slug') for p in config_lesen()['pages']], 'Detailseite fehlt: ' + ident
    # W13 E6b: Detailfehler sind ein eigener Seitenzustand, die Quelle bleibt ok.
    zustand = huelle['zustand']
    if huelle['daten'] and huelle['daten'].get('kacheln', {}).get(ident, {}).get('detail_fehler'):
        zustand = 'ausgefallen'
    def geladen():
        dom = BeautifulSoup(http(render.url + '/api/pages/' + ident + '-detail/content/'), 'html.parser')
        kopf = dom.select_one('.detail-kopf')
        return dom if (kopf and kopf.get('data-erzeugt') == huelle['erzeugt_um']
                       and kopf.get('data-zustand') == zustand) else None
    return warte_auf(geladen, 'Langfuse-Detailseite ohne Stand: ' + ident)


def test_e6_acht_seiten_mit_kopf_und_nachbarn(e5b_seite, tmp_path):
    dom, _, _ = e5b_seite()
    assert not [i for i in E6_IDS if dom.select('#m-' + i)], 'alte Fenster noch da'
    huelle = _e6_langfuse(e5b_seite, tmp_path)
    for ident in E6_IDS:
        lf = ident in ('ke_nein', 'ke_merge', 'ke_runden')
        seite = _e6_lf_seite(e5b_seite, ident, huelle) if lf else e5b_seite.seite(ident)
        kopf = seite.select_one('.detail-kopf')
        assert kopf.select_one('a[href="/uebersicht"]').get_text(strip=True) == '← Zur Übersicht'
        assert 'Bereich 7 · Kosten und Ertrag' in kopf.get_text(' ', strip=True)
        assert [a['href'] for a in kopf.select('nav.dk-nachbarn a')] == ['/' + i + '-detail' for i in E6_IDS]
        o = next(w['options'] for w in teile(config_lesen()) if w['options']['teil'] == ident)
        assert kopf.select_one('h1').get_text(strip=True) == o['titel']
        assert 'Stand' in kopf.select_one('.dk-stand').get_text()
        assert 'nur Fenster' not in kopf.get_text()
        assert kopf.select('.dk-zahlen .dk-kennzahl'), ident
        assert [d.get_text() for d in seite.select('.ks-saetze dd')] == list(o['saetze'].values())
        for href in ('http://localhost:3100', 'http://localhost:3000/d/ks-langfuse-laeufe'):
            assert seite.select_one('a[href="' + href + '"]'), (ident, href)


def test_e6_modelle_kernzahlen_balken_liste(e5b_seite):
    def modelle(liste, c, u):
        for tag in c['tage']:
            c['tage'][tag] = {'claude-opus-5-6': dict(usd=60., tokens=2_000_000),
                              'claude-sonnet-5-6': dict(usd=20., tokens=100)}
        for tag in u['tage']:
            u['tage'][tag] = {
                'openai/gpt-x': dict(usd=30., tokens=100, ohne_preis=0, anbieter='ChatGPT/Codex'),
                'agy/neon': dict(usd=None, tokens=100, ohne_preis=1, anbieter='Agy')}
    _, daten, _ = e5b_seite(vorbereiten=modelle)
    seite = e5b_seite.seite('ke_modelle')
    zahlen = {k.select_one('span').get_text(strip=True): k.get_text(' ', strip=True)
              for k in seite.select('.detail-kopf .dk-kennzahl')}
    assert 'erfasst' in zahlen['Kosten der Woche'] and daten['woche']['pille'] in zahlen['Kosten der Woche']
    assert 'claude-opus-5-6' in zahlen['Größter Posten'] and '420,00 $' in zahlen['Größter Posten']
    balken = seite.select_one('.detail-kopf .dk-verteilung')
    assert 'Wer trägt die Kosten' in balken.get_text()
    reihen = balken.select('.dk-halt')
    assert [r.select_one('span').get_text() for r in reihen] == ['Claude', 'ChatGPT/Codex', 'Agy']
    assert 'ohne Preis' in reihen[2].get_text()
    zeilen = _e6_zeilen(seite)
    assert set(zeilen) == {'claude-opus-5-6', 'claude-sonnet-5-6', 'openai/gpt-x', 'agy/neon'}
    opus = zeilen['claude-opus-5-6']
    assert 'Claude · lokal gezählt' in opus and '14,0 Mio' in opus and '420,00 $' in opus and '75,0 %' in opus
    assert 'ChatGPT/Codex · Langfuse' in zeilen['openai/gpt-x'] and '%' not in zeilen['openai/gpt-x']
    assert 'ohne Preis' in zeilen['agy/neon'] and '$' not in zeilen['agy/neon']
    breiten = [float(b['data-breite']) for b in seite.select('.detail-liste [data-breite]')]
    assert len(breiten) == 3 and max(breiten) == 100
    assert '4 Modelle, davon 1 ohne Preis' in seite.get_text(' ', strip=True)


def test_e6_woche_tage_getrennt(e5b_seite):
    def luecke(liste, c, u):
        del u['tage'][sorted(u['tage'])[-3]]
    _, daten, _ = e5b_seite(vorbereiten=luecke)
    seite = e5b_seite.seite('ke_woche')
    titel = [k.select_one('span').get_text(strip=True) for k in seite.select('.detail-kopf .dk-kennzahl')]
    assert titel == ['Kosten der Woche', 'Claude', 'Übrige Anbieter', 'Nur Claude zur Vorwoche', 'Heute bisher']
    zeilen = seite.select('.detail-liste .dl-eintrag')
    soll = daten['kacheln']['ke_woche']['fenster_tage']
    assert len(zeilen) == len(soll) == 15
    for zeile, tag in zip(zeilen, soll):
        assert zeile.select_one('.dl-name').get_text(strip=True) == tag['name']
        assert zeile.select_one('.dl-wert').get_text(strip=True) == tag['wert']
        assert 'Claude ' in tag['wert'] and 'übrige ' in tag['wert']
        assert '%' not in zeile.get_text()
        assert len(zeile.select('summary .dk-balken')) == 2
    assert sum('übrige Tag fehlt' in z.get_text(' ', strip=True) for z in zeilen) == 1


def test_e6_abo_seiten_vollstaendig(e5b_seite):
    def posten(liste, c, u):
        liste['aufladungen'] = [dict(anbieter='Command Code', datum='2026-12-15', betrag=30)]
        liste['abos'].append(dict(anbieter='Claude', bezeichnung='Alt', betrag=90,
                                  ab='2026-01-01', bis='2026-02-28'))
    _, daten, limits = e5b_seite(vorbereiten=posten, maengel=True)
    zahlt = _e6_zeilen(e5b_seite.seite('rk_zahlt'))
    for anbieter, w in daten['preisliste']['kosten']['anbieter'].items():
        assert w['text'] in zahlt[anbieter]
        assert all(p in zahlt[anbieter] for p in w['pillen'])
    assert '01.01.2026' in zahlt['Claude · Alt'] and '28.02.2026' in zahlt['Claude · Alt']
    assert '137 €' in zahlt['Claude · A'] and 'offen' in zahlt['Claude · A']
    aufladung = zahlt['Command Code · Aufladung']
    assert '15.12.2026' in aufladung and '30 €' in aufladung
    voll_seite = e5b_seite.seite('rk_voll')
    voll = _e6_zeilen(voll_seite)
    for konto in limits['kachel']['konten']:
        text = voll[konto['name']]
        assert 'laufende Woche' in text and 'letzte volle Woche' in text
        assert all(i in text for i in konto['info'])
    text = voll_seite.get_text(' ', strip=True)
    # W13 E6b: der letzte Wochenwert und sein Zusatzbeleg stehen nicht mehr doppelt.
    assert limits['kachel']['details'] and all(
        d.split(': ', 1)[1].removesuffix(' · danach nicht gemessen') in text
        for d in limits['kachel']['details'])
    assert 'danach nicht gemessen' in text
    assert all(w['name'] in voll and w['wert'] in voll[w['name']] for w in limits['kachel']['zeilen'])
    bringt_seite = e5b_seite.seite('rk_bringt')
    bringt = _e6_zeilen(bringt_seite)
    for anbieter, w in daten['verhaeltnisse'].items():
        text = bringt[anbieter]
        assert 'Preis im Fenster' in text and 'API-Gegenwert' in text
        assert all(g in text for g in w['gruende']), (anbieter, w['gruende'], text)
    assert 'opencode-go/x, opencode-go/y' in bringt['opencode-go']
    text = bringt_seite.get_text(' ', strip=True)
    assert limits['kachel']['tatsache']['text'] in text and daten['kacheln']['rk_bringt']['annahme'] in text


def test_e6_langfuse_seiten_kein_feld_fehlt(e5b_seite, tmp_path):
    e5b_seite()
    huelle = _e6_langfuse(e5b_seite, tmp_path)
    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
        kachel = huelle['daten']['kacheln'][ident]
        seite = _e6_lf_seite(e5b_seite, ident, huelle)
        text = seite.get_text(' ', strip=True)
        assert kachel['text'] in seite.select_one('.detail-kopf .dk-kennzahl b').get_text()
        for z in kachel['zeilen']:
            assert z['name'] in text and str(z['wert']) in text, (ident, z)
        assert seite.select('.detail-liste .dl-eintrag')
    nein = _e6_zeilen(_e6_lf_seite(e5b_seite, 'ke_nein', huelle))
    assert set(nein) == {'Ja', 'Nein', 'FEHLER'} and '2' in nein['Nein']
    merge = _e6_lf_seite(e5b_seite, 'ke_merge', huelle)
    punkte = huelle['daten']['kacheln']['ke_merge']['verlauf']['punkte']
    assert len(punkte) == 4 == len(merge.select('.detail-liste .dl-eintrag'))
    assert [float(b['data-breite']) for b in merge.select('.detail-liste [data-breite]')] == [p['wert'] for p in punkte]
    assert '11.12.2026' in _e6_zeilen(merge)


def test_w16_neue_felder_im_schema(e5b_seite):
    # Nachbar: test_e4d_schema_ausgeschrieben (Quelltest) prueft Pflichtfelder;
    # nur hier additive Felder + echter Sammler/Glance/Browser-Konsument.
    from copy import deepcopy
    cache = 'Cache-Angabe fehlt bei 12 Aufrufen (20.12.), Betrag ungenau'
    aufschlag = ('Lange Läufe zum Grundtarif gerechnet; Aufschlag nicht geprüft, '
                 'mindestens teilweise unbekannt, bezifferbar höchstens 536 $ mehr')
    def vorbereiten(liste, c, u):
        u['tage'][datetime.fromisoformat('2026-12-20').date()][
            'openai/gpt-test'].update(cache_fehlt=12, aufschlag_offen_usd=536,
                                    aufschlag_unbekannt=1,
                                    unbekannte_token_arten={'test_art': 1})
    dom, daten, _ = e5b_seite(vorbereiten=vorbereiten)
    assert daten['uebrige']['token_arten_tage'] == {'2026-12-20': ['test_art']}
    assert 'cache_fehlt' not in ce.SCHEMATA['realkosten']['uebrige']
    assert 'aufschlag_offen_usd' not in ce.SCHEMATA['realkosten']['uebrige']
    ce.schema_pruefen('realkosten', daten)
    for feld, kaputtwerte in [('token_arten_tage', [None, [], {'2026-12-20': 1},
                                                   {'2026-12-20': [1]}]),
                              ('cache_fehlt', [None, [], {'2026-12-20': True},
                                             {'2026-12-20': 1.5}]),
                              ('aufschlag_unbekannt', [None, [], {'2026-12-20': True},
                                                     {'2026-12-20': 1.5}]),
                              ('aufschlag_offen_usd', [None, [], {'2026-12-20': True},
                                                       {'2026-12-20': '1'},
                                                       {'2026-12-20': float('nan')}])]:
        for wert in kaputtwerte:
            kaputt = deepcopy(daten)
            kaputt['uebrige'][feld] = wert
            with pytest.raises(ValueError):
                ce.schema_pruefen('realkosten', kaputt)
    alt = deepcopy(daten)
    for feld in ('cache_fehlt', 'aufschlag_offen_usd', 'aufschlag_unbekannt', 'token_arten_tage'):
        del alt['uebrige'][feld]
    ce.schema_pruefen('realkosten', alt)
    for ident in ('ke_woche', 'ke_modelle', 'rk_bringt', 'lf0'):
        panel = dom.select_one('#p-' + ident)
        assert panel['data-zustand'] == 'ok'
        assert cache in panel.get_text(' ', strip=True)
        assert aufschlag in panel.get_text(' ', strip=True)
        assert 'Token-Art nicht eingerechnet: test_art' in panel.get_text(' ', strip=True)
        if ident != 'lf0':
            text = e5b_seite.seite(ident).get_text(' ', strip=True)
            assert cache in text and aufschlag in text
    lf0 = deepcopy(dom.select_one('#p-lf0'))
    modal = lf0.select_one('#m-lf0').extract()
    # Das Modal liegt im Kachel-DOM: getrennte sichtbare Flaechen pruefen,
    # nicht den beabsichtigten Hinweis einmal je Flaeche als Doppelung zaehlen.
    for element in (lf0, modal):
        text = element.get_text(' ', strip=True)
        assert text.count(cache) == 1 and text.count(aufschlag) == 1
    claude = e5b_seite.seite('rk_bringt').select_one('.detail-kopf .dk-kennzahl')
    assert claude is not None
    assert cache not in claude.get_text() and aufschlag not in claude.get_text()
    seite = e5b_seite.seite('ke_woche')
    tag = next(e for e in seite.select('.dl-rk details')
               if e['data-schluessel'] == '2026-12-20')
    assert cache in tag.get_text(' ', strip=True)
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'E8b-6 braucht den benannten Browser, kein Skip'
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.goto(e5b_seite.url + '/ke_woche-detail')
            page.wait_for_selector('.dl-rk details')
            kopf = page.locator('.detail-kopf')
            assert cache in kopf.inner_text() and aufschlag in kopf.inner_text()
            zeile = page.locator('.dl-rk details[data-schluessel="2026-12-20"]')
            zeile.locator('summary').click()
            assert cache in zeile.inner_text()
        finally:
            br.close()


def test_w16_eintrag_bleibt_offen(e5b_seite):
    # Nachbar: test_e7_eintrag_bleibt_offen_wenn_sich_der_status_aendert
    # in test_cockpit_detail_w14.py; neu: Kostenbetrag und Quellenstand wechseln.
    e5b_seite()
    e5b_seite.seite('ke_modelle')
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'W16 verlangt den benannten Browser, kein Skip'
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.clock.install()
            page.goto(e5b_seite.url + '/ke_modelle-detail')
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            zeile = page.locator('.dl-rk details.dl-eintrag').filter(has_text='claude-opus-5-6').first
            key = zeile.get_attribute('data-schluessel')
            assert key, 'Kosten-Eintrag hat keinen festen Schluessel'
            alter_wert = zeile.locator('.dl-wert').inner_text()
            zeile.locator('summary').click()
            assert zeile.get_attribute('open') is not None
            def neu(liste, c, u):
                for modelle in c['tage'].values():
                    for w in modelle.values():
                        w['usd'] *= 2
            e5b_seite(vorbereiten=neu)
            e5b_seite.seite('ke_modelle')
            # Gleicher Echtweg/Test-Uhr wie W14, keine feste Schlafzeit.
            page.evaluate('() => { window.__vor_neuladen = true; document.activeElement.blur(); }')
            page.clock.fast_forward(5 * 60 * 1000 + 5000)  # cockpit.js NEULADEN_MS + W14-Abstand
            page.wait_for_function('() => window.__vor_neuladen === undefined')
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            offen = page.locator('.dl-rk details.dl-eintrag[open]')
            assert offen.count() == 1
            assert offen.get_attribute('data-schluessel') == key
            assert offen.locator('.dl-wert').inner_text() != alter_wert
        finally:
            br.close()


def test_e6_suche_und_reihenfolge(e5b_seite):
    def modelle(liste, c, u):
        for tag in c['tage']:
            c['tage'][tag] = {'claude-opus-5-6': dict(usd=60., tokens=100),
                              'claude-sonnet-5-6': dict(usd=20., tokens=900)}
    e5b_seite(vorbereiten=modelle)
    e5b_seite.seite('ke_modelle')
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'E6 verlangt den benannten Browser, kein Skip'
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            namen = '.detail-liste .dl-eintrag:not([hidden]) .dl-name'
            claude = lambda: [n for n in page.locator(namen).all_inner_texts() if n.startswith('claude')]
            page.goto(e5b_seite.url + '/ke_modelle-detail')
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            page.select_option('select.dl-reihenfolge', 'zweit')
            assert claude() == ['claude-sonnet-5-6', 'claude-opus-5-6']
            page.select_option('select.dl-reihenfolge', 'wert')
            assert claude() == ['claude-opus-5-6', 'claude-sonnet-5-6']
            page.fill('.dl-bedienung input[type=search]', 'sonnet')
            assert page.locator(namen).all_inner_texts() == ['claude-sonnet-5-6']
            eintrag = page.locator('.detail-liste .dl-eintrag:not([hidden])')
            assert not eintrag.locator('.dl-volltext').is_visible()
            eintrag.locator('summary').click()
            assert eintrag.locator('.dl-volltext').is_visible()
            page.goto(e5b_seite.url + '/rk_zahlt-detail')
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            page.select_option('select.dl-reihenfolge', 'wert')
            werte = page.locator('.detail-liste .dl-sortwert[data-wert="wert"]').evaluate_all(
                'ns=>ns.map(n=>n.dataset.inhalt)')
            zahlen = [float(w) for w in werte if w]
            assert zahlen[:2] == [411, 137] and zahlen == sorted(zahlen, reverse=True)
            page.set_viewport_size(dict(width=700, height=900))
            for ident in E6_IDS:
                page.goto(e5b_seite.url + '/' + ident + '-detail')
                page.wait_for_selector('.detail-kopf')
                page.evaluate("document.querySelectorAll('.dl-eintrag').forEach(e=>e.open=true)")
                assert page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth'), ident
                assert not page.locator('form, input[type=submit], button[type=submit]').count()
        finally:
            br.close()


def test_e6_details_fuehrt_auf_seite(e5b_seite):
    dom, _, _ = e5b_seite()
    for ident in E6_IDS:
        links = [a['href'] for a in dom.select('#p-' + ident + ' a.mo')]
        assert links == ['/' + ident + '-detail'], (ident, links)
    assert not dom.select('[href^="#m-ke_"], [href^="#m-rk_"]')
    lf0 = [a['href'] for a in dom.select('#p-lf0 a.mo')]
    assert {'/ke_nein-detail', '/ke_merge-detail', '/ke_modelle-detail'} <= set(lf0)
    slugs = {p.get('slug') for p in config_lesen()['pages']}
    assert {i + '-detail' for i in E6_IDS} <= slugs


def test_e6_ausfall_auf_detailseite(e5b_seite, tmp_path):
    e5b_seite(sammler_aus=True)
    for ident in (*RK_IDS, 'ke_woche', 'ke_modelle'):
        seite = e5b_seite.seite(ident)
        text = seite.get_text(' ', strip=True)
        for teil in ('Quelle ausgefallen', 'exit', 'Fixture-Sammlerfehler <kaputt>', 'Stand'):
            assert teil in text, (ident, teil)
        assert not seite.select('.detail-liste .dl-eintrag, kaputt')
    e5b_seite(limits_altdaten=True)
    assert not e5b_seite.seite('rk_voll').select('.detail-liste .dl-eintrag')
    bringt = e5b_seite.seite('rk_bringt')
    assert bringt.select('.detail-liste .dl-eintrag')
    assert 'Quelle nicht lesbar: Limits' in bringt.get_text() and 'Fixture-Sammlerfehler' in bringt.get_text()
    e5b_seite(lf_aus=True)
    woche = e5b_seite.seite('ke_woche')
    zeilen = woche.select('.detail-liste .dl-eintrag')
    assert zeilen and '$' in zeilen[0].get_text()
    assert 'Quelle nicht lesbar: übrige Anbieter' in woche.get_text(' ', strip=True)
    huelle = _e6_langfuse(e5b_seite, tmp_path)
    assert _e6_lf_seite(e5b_seite, 'ke_runden', huelle).select('.detail-liste .dl-eintrag')
    aus = _e6_langfuse(e5b_seite, tmp_path, fehler=True)
    seite = _e6_lf_seite(e5b_seite, 'ke_runden', aus)
    text = seite.get_text(' ', strip=True)
    assert 'Quelle ausgefallen' in text and aus['fehler']['art'] in text and 'Stand' in text
    assert not seite.select('.detail-liste .dl-eintrag')


def test_e6_randfaelle_quelle(request, e5b_limits, e6_nc):
    from datetime import timedelta
    from test_cockpit_nichtclaude_verbrauch import JETZT as NC_JETZT, MODELL as NC_MODELL, zeile as nc_zeile
    from test_cockpit_claude_verbrauch import JETZT as C_JETZT
    from test_cockpit_orca_limits import zeit
    import cockpit_nichtclaude_verbrauch as nv
    tag = NC_JETZT.date()
    # a) Drei kaputte Seiten brechen nicht ab; aeltere Tage werden gelesen.
    for n in range(3):
        e6_nc.daten[(tag - timedelta(days=n), None)] = {'data': 'kaputt', 'meta': {}}
    e6_nc.setze(tag - timedelta(days=3), [nc_zeile()])
    assert tag - timedelta(days=3) in e6_nc.lauf()['tage']
    # b) input_cache_creation_5m ist der 5-Minuten-Preis.
    info = {'stufen': [{'bedingung': None, 'preise': {'eingabe': 1, 'ausgabe': 1, 'cache_lesen': 1,
        'input_cache_creation_5m': 3, 'input_cache_creation_1h': 6}}]}
    assert nv._kosten([0, 0, 0, 1_000_000, 0], info) == 3
    # h) Nullmenge plus Aufruf ohne Menge ist keine Null.
    e6_nc.daten.clear()
    e6_nc.leer()
    gestern = tag - timedelta(days=1)
    e6_nc.setze(gestern, [nc_zeile(input=0), {'model': NC_MODELL}])
    wert = e6_nc.lauf()['tage'][gestern][NC_MODELL]
    assert wert['usd'] is None and wert['ohne_menge'] == 1
    # c) Modellzeile nennt den eigenen Grund, d) Anbieter nur einmal.
    # Erst jetzt: diese Fixture ersetzt den Nicht-Claude-Leser der Teile a) und h).
    lauf, c, u, _ = request.getfixturevalue('e5b_quellen')

    def modell(menge, preis, anbieter='ChatGPT/Codex'):
        return dict(usd=None, tokens=100, ohne_preis=preis, ohne_menge=menge, beobachtungen=1,
                    anbieter=anbieter)
    for t in u['tage']:
        u['tage'][t] = {'openai/menge': modell(1, 0), 'openai/preis': modell(0, 1),
                        'unbekanntes Modell': modell(0, 1, 'Agy')}
        c['tage'][t]['unbekanntes Modell'] = dict(usd=None, tokens=5)
    zeilen = {z['name']: z['wert'] for z in lauf()['kacheln']['ke_modelle']['fenster_modelle']}
    assert zeilen['openai/menge · ChatGPT/Codex'] == 'ohne Mengenangabe'
    assert zeilen['openai/preis · ChatGPT/Codex'] == 'ohne Preis'
    assert {n for n in zeilen if n.startswith('unbekanntes')} == {
        'unbekanntes Modell · Claude', 'unbekanntes Modell · Agy'}
    # e) Alter Scan: Grund statt fester aktueller Zahl.
    c['stand'] = (C_JETZT - timedelta(days=3)).isoformat()
    k = lauf()['kacheln']
    grund = 'Scan veraltet, Stand ' + (C_JETZT - timedelta(days=3)).strftime('%d.%m.%Y')
    assert k['ke_woche']['text'] == grund and k['ke_woche']['kopfsatz'] == grund
    assert k['lf0']['text'] == grund and k['rk_bringt']['text'] == grund
    # W13 E6d: alter Orca-Scan sperrt nur Claude, nicht fremde Anbieter.
    assert next(z['wert'] for z in k['rk_bringt']['zeilen'] if z['name'] == 'Claude') == grund
    assert all(z['wert'] != grund for z in k['rk_bringt']['zeilen'] if z['name'] != 'Claude')
    # W13 E6b f): sichtbarer Umbruch auf Mein Dashboard, kein CSS-Schreibweisen-Test.
    render = request.getfixturevalue('e5b_seite')
    render()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True)
        try:
            page = br.new_page(viewport=dict(width=700, height=1000))
            page.goto(render.url + '/mein-dashboard')
            for ident in ('ke_woche', 'ke_modelle'):
                page.locator('.chip[data-id="' + ident + '"]').click()
                panel = page.locator('#dgrid [data-id="' + ident + '"]')
                panel.wait_for(state='visible')
                for selector in ('.rk-quellpille', '.ks-lf-werte li b'):
                    feld = panel.locator(selector).first
                    feld.evaluate("n=>n.textContent='commandcode/deepseek/'+'Modellname'.repeat(18)")
                    mass = feld.evaluate("""n=>{const r=n.getBoundingClientRect(),p=n.closest('.panel').getBoundingClientRect();
                        return {links:r.left,rechts:r.right,panel:p.right,breite:n.clientWidth,
                            inhalt:n.scrollWidth,hoehe:r.height,schrift:parseFloat(getComputedStyle(n).fontSize)}}""")
                    assert mass['inhalt'] <= mass['breite'] + 1
                    assert mass['rechts'] <= mass['panel'] + 1
                    assert mass['hoehe'] > 2 * mass['schrift']
        finally:
            br.close()
    # g) Reset aus gueltigem aelterem Kommandostand begrenzt den juengeren Punkt.
    roh, antwort, lesen, _ = e5b_limits
    for row in roh['series'].values():
        row['points'] = [[zeit('12-19T04:00'), 100, None]]
    rates = antwort['result']['rateLimits']
    rates['claude']['weekly'].update(resetsAt=zeit('12-20T08:00') * 1000, usedPercent=100)
    rates['claude']['updatedAt'] = zeit('12-18T04:00') * 1000
    rates['inactiveClaudeAccounts'] = []
    konto = next(k for k in lesen()['konten'] if k['konto'] == 'C')
    assert konto['prozent'] is None and 'unbekannt' in konto['text']


def test_e6_balken_reiner_auflade_anbieter(e5b_seite):
    def nur_aufladung(liste, c, u):
        for abo in liste['abos']:
            if abo['anbieter'] == 'Command Code':
                abo['betrag'] = None
        liste['aufladungen'] = [dict(anbieter='Command Code', datum='2026-12-15', betrag=30)]
    dom, daten, _ = e5b_seite(vorbereiten=nur_aufladung)
    segmente = {s['title'].split(':')[0]: float(s['data-breite']) for s in dom.select('#p-rk_zahlt .rk-balken span')}
    kopf = daten['preisliste']['kosten']['bekannt_eur']
    assert segmente['Command Code'] == pytest.approx(30 / kopf * 100)
    assert sum(segmente.values()) == pytest.approx(100)
    seite = e5b_seite.seite('rk_zahlt')
    breiten = [float(b['data-breite']) for b in seite.select('.detail-kopf [data-breite]')]
    assert sum(breiten) == pytest.approx(100)


from test_cockpit_nichtclaude_verbrauch import welt as _e6_nc_welt  # noqa: E402
e6_nc = _e6_nc_welt


# W13 E6b notwendigkeit: muss. Abhaengigkeiten: Quellenprojektion -> DETAIL-
# Schema/Sammler -> glance.yml -> CSS/JS -> Browser und pruefen_e15.
# Persistenz, Quellabfragen und Zahlen: unveraendert. Weitere Stellen: leer.
# RED-Fehler: zweite Navigation; ungepruefte LF-Details; erster Anbietergrund;
# leerer Limits-Fehler; rohe Worte/UTC; versetzte Schienen; doppelte Hinweise.
def test_e6b_seiten_ohne_zweite_navigation():
    seiten = {p.get('slug'): p for p in config_lesen()['pages']}
    assert all(seiten[i + '-detail'].get('hide-desktop-navigation') is True for i in E6_IDS)


def test_e6b_langfuse_detail_im_schema_geprueft(e5b_seite, tmp_path, monkeypatch):
    import cockpit_realkosten_quelle as rq
    e5b_seite()
    original = rq.langfuse_details

    def kaputt(daten):
        original(daten)
        daten['kacheln']['ke_nein']['detail']['eintraege'][0]['wert'] = ['falsche Form']

    monkeypatch.setattr(rq, 'langfuse_details', kaputt)
    huelle = _e6_langfuse(e5b_seite, tmp_path)
    # Der Sammler bleibt gesund, nur die drei Detailprojektionen fallen aus.
    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
        k = huelle['daten']['kacheln'][ident]
        assert k.get('detail_fehler') and 'detail' not in k
        assert not k['fehler']
        dom = _e6_lf_seite(e5b_seite, ident, huelle)
        assert 'Quelle nicht lesbar: Detaildaten' in dom.get_text()
        assert not dom.select('.dl-eintrag')
        assert dom.select_one('.detail-kopf')['data-zustand'] == 'ausgefallen'
        assert dom.select_one('.teil')['data-zustand'] == 'ausgefallen'
    from bs4 import BeautifulSoup
    # W13 E6e: Glance cached die Kacheln 1 s; auf den neuen Quellstand warten.
    def neuer_stand():
        dom = BeautifulSoup(http(e5b_seite.url + '/api/pages/uebersicht/content/'), 'html.parser')
        return dom if all(dom.select_one('#p-' + ident).get('data-erzeugt') == huelle['erzeugt_um']
                          for ident in ('ke_nein', 'ke_merge', 'ke_runden')) else None
    dom = warte_auf(neuer_stand, 'Langfuse-Startseite hat noch den vorigen Quellstand')
    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
        assert huelle['daten']['kacheln'][ident]['text'] in dom.select_one('#p-' + ident).get_text()
        assert dom.select_one('#p-' + ident)['data-zustand'] == 'ok'


def test_e6b_anbieter_grund_aus_allen_modellen(e5b_quellen):
    lauf, _, u, _ = e5b_quellen
    for namen in (('preis', 'menge'), ('menge', 'preis')):
        for tag in u['tage']:
            u['tage'][tag] = {'openai/' + n: dict(usd=None, tokens=10, anbieter='ChatGPT/Codex',
                ohne_preis=int(n == 'preis'), ohne_menge=int(n == 'menge'), beobachtungen=1)
                for n in namen}
        reihen = lauf()['kacheln']['ke_modelle']['detail']['balken']
        wert = next(z['wert'] for z in reihen if z['name'] == 'ChatGPT/Codex')
        assert 'ohne Preis' in wert and 'ohne Mengenangabe' in wert
        assert '$' not in wert


def test_e6b_limits_unlesbar_nennt_grund(e5b_seite):
    dom, _, limits = e5b_seite(limits_aus=True)
    for teil in (dom.select_one('#p-rk_bringt'), e5b_seite.seite('rk_bringt')):
        text = teil.get_text(' ', strip=True)
        assert limits['hinweis'] in text
        assert '·  ·' not in text


def test_e6b_lesbare_worte_und_zeiten(e5b_seite, tmp_path):
    import cockpit_realkosten_quelle as rq
    from html import unescape
    e5b_seite()
    huelle = _e6_langfuse(e5b_seite, tmp_path)
    urteile = huelle['daten']['zahlen']['pruef_urteil_30d']['daten']
    urteile[:] = [dict(stringValue=w, count_count=1) for w in
                  ('LAUF-FEHLER', 'UNPARSBAR', 'BEFUND', 'NEU-UNBEKANNT')]
    rq.langfuse_details(huelle['daten'])
    stamp = '2026-12-24T19:19:28.768522+00:00'
    # Gesunde, ausgefallene und nicht abgerufene Ansicht derselben Fixture.
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True)
        try:
            page = br.new_page(timezone_id='Europe/Berlin')
            for name in ('realkosten', 'limits', 'langfuse'):
                pfad = e5b_seite.ziel / ('assets/daten/' + name + '.json')
                obj = huelle if name == 'langfuse' else json.loads(pfad.read_text(encoding='utf-8'))
                obj['erzeugt_um'] = stamp
                ce.json_schreiben(pfad, obj)
            for ident in E6_IDS:
                warte_auf(lambda: 'data-erzeugt="' + stamp + '"' in unescape(http(
                    e5b_seite.url + '/api/pages/' + ident + '-detail/content/')),
                    'Zeit-Fixture nicht uebernommen')
                page.goto(e5b_seite.url + '/' + ident + '-detail')
                page.wait_for_selector('.teil[data-ks-fertig]')
                text = page.locator('.detail-kopf').inner_text() + page.locator('.teil').inner_text()
                assert '24.12. 20:19' in text and stamp not in text, ident
                assert 'letzte_woche' not in text and 'laufende_woche' not in text
                if ident == 'ke_modelle':
                    assert 'Anteile nur unter Claude' in text
                if ident == 'ke_nein':
                    for wort in ('Lauf abgebrochen', 'Antwort nicht lesbar', 'nur Befund, kein Urteil',
                                 'NEU-UNBEKANNT'):
                        assert wort in text
            pfad = e5b_seite.ziel / 'assets/daten/langfuse.json'
            from copy import deepcopy
            for modus in ('ausfall', 'nicht abgerufen'):
                obj = deepcopy(huelle)
                if modus == 'ausfall':
                    obj.update(zustand='ausgefallen', daten=None,
                               fehler=dict(art='exit', text='Fixture ' + stamp))
                else:
                    obj['daten']['angeschlossen'] = False
                    obj['daten']['hinweis'] = 'nicht abgerufen ' + stamp
                ce.json_schreiben(pfad, obj)
                warte_auf(lambda: modus in http(e5b_seite.url +
                    '/api/pages/ke_nein-detail/content/').lower().replace('ausgefallen', 'ausfall'),
                    'Fehler-Fixture nicht uebernommen')
                page.reload()
                page.wait_for_selector('.teil[data-ks-fertig]')
                text = page.locator('.teil').inner_text()
                assert '24.12. 20:19' in text and stamp not in text
        finally:
            br.close()


def test_e6b_balken_buendig(e5b_seite):
    e5b_seite()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True)
        try:
            page = br.new_page()
            for breite in (1600, 700):
                page.set_viewport_size(dict(width=breite, height=1000))
                for ident in ('rk_zahlt', 'ke_modelle'):
                    page.goto(e5b_seite.url + '/' + ident + '-detail')
                    page.wait_for_selector('.dk-verteilung .dk-halt')
                    lagen = page.locator('.dk-verteilung .dk-halt').evaluate_all("""ns=>ns.map(n=>{
                      const [name,schiene,wert]=[...n.children].map(c=>c.getBoundingClientRect());
                      const text=document.createRange();text.selectNodeContents(n.firstElementChild);
                      return {x:schiene.x,w:schiene.width,nameEnd:text.getBoundingClientRect().right,
                        valueWidth:wert.width,valueHeight:wert.height,line:parseFloat(getComputedStyle(n.lastElementChild).lineHeight)};
                    })""")
                    assert max(z['x'] for z in lagen) - min(z['x'] for z in lagen) <= 1
                    assert max(z['w'] for z in lagen) - min(z['w'] for z in lagen) <= 1
                    assert all(0 <= z['x'] - z['nameEnd'] <= 16 for z in lagen)
                    if breite == 700 and ident == 'rk_zahlt':
                        i = page.locator('.dk-verteilung .dk-halt').all_inner_texts()
                        index = next(j for j, t in enumerate(i) if 'plus Aufladungen unbekannt' in t)
                        assert lagen[index]['valueHeight'] > lagen[index]['line']
                    assert page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth')
        finally:
            br.close()


def test_e6b_nichts_doppelt_nichts_verloren(e5b_seite):
    def luecken(liste, c, u):
        for tag in u['tage']:
            u['tage'][tag].update({
                'agy/ohne-preis': dict(usd=None, tokens=10, anbieter='Agy', ohne_preis=1,
                                      ohne_menge=0, beobachtungen=1),
                'agy/ohne-menge': dict(usd=None, tokens=0, anbieter='Agy', ohne_preis=0,
                                      ohne_menge=1, beobachtungen=1)})
    _, daten, limits = e5b_seite(maengel=True, vorbereiten=luecken)
    woche = e5b_seite.seite('ke_woche')
    hinweise = [p.get_text(' ', strip=True) for p in woche.select('.rk-seite > p')]
    for z in daten['kacheln']['ke_woche']['zeilen'][:6]:
        assert z['name'] + ': ' + z['wert'] not in hinweise
    # W13 E6b: Preis-Luecke nennt den Namen; Mengen-Luecke liefert eine Modellzahl.
    assert 'agy/ohne-preis' in woche.get_text()
    assert 'ohne Mengenangabe: ' + daten['woche']['ohne_menge_text'] in woche.get_text()
    bringt = e5b_seite.seite('rk_bringt')
    tatsache = bringt.select_one('.rk-tatsache')
    for z in limits['kachel']['tatsache']['zeilen']:
        assert tatsache.get_text(' ', strip=True).count(z['name']) == 1
        konto = z['name'].removeprefix('Konto ')
        letzte = limits['tatsache']['konten'][konto]['letzte_woche']
        if letzte and letzte['seit_text']:
            assert tatsache.get_text(' ', strip=True).count(
                letzte['seit_text'].removesuffix(' · danach nicht gemessen')) == 1
    text = bringt.get_text(' ', strip=True)
    assert 'danach nicht gemessen' in text and 'opencode-go/x, opencode-go/y' in text
    assert limits['kachel']['datenalter'] in text


# W13 E6c notwendigkeit: muss. Audit 4fb73ade6d81. Beruehrt: cockpit_realkosten_quelle
# (kacheln, verbrauchskacheln, langfuse_details) -> Glance-Seiten; weitere Stellen: leer.
def _e6c_alter_stand(c):
    from datetime import timedelta
    from test_cockpit_claude_verbrauch import JETZT as C_JETZT
    stand = C_JETZT - timedelta(days=3)
    c['stand'] = stand.isoformat()
    return 'Scan veraltet, Stand ' + stand.strftime('%d.%m.%Y')


def test_e6d_pruefer_bei_doppeltem_modellnamen(e5b_seite):
    # RED: Seitenpruefer deutet lokal gezaehlt/Langfuse als Anbieter.
    # Nachbar: test_e6c_nichts_doppelt_langfuse_seiten prueft nur Quelldaten.
    def modelle(liste, c, u):
        for tag in c['tage']:
            c['tage'][tag] = {'gleich': dict(usd=1., tokens=5)}
        for tag in u['tage']:
            u['tage'][tag] = {'gleich': dict(usd=2., tokens=5, ohne_preis=0, anbieter='Agy')}
    _, daten, _ = e5b_seite(vorbereiten=modelle)
    from tools.cockpit import pruefen_e15 as pr
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True)
        try:
            page = br.new_page()
            page.goto(e5b_seite.url + '/ke_modelle-detail')
            page.wait_for_selector('.dl-eintrag')
            ist = pr.seitenzeilen(page, 'ke_modelle', seite=page)
            soll = [pr.dom_text(z['name'] + ': ' + z['wert'])
                    for z in daten['kacheln']['ke_modelle']['fenster_modelle']]
            assert len(ist) == 2 and ist == soll
        finally:
            br.close()


def test_e6d_uebrige_anbieter_bei_veraltetem_scan(e5b_quellen):
    # RED: alter Claude-Scan ueberschreibt unabhaengige Anbieter und uebrige Summe.
    # Nachbar: test_e6c_gegenwert_bei_veraltetem_scan prueft nur Claude-Sperre.
    lauf, c, _, _ = e5b_quellen
    aktuell = lauf()['kacheln']
    grund = _e6c_alter_stand(c)
    alt = lauf()['kacheln']
    vorher = {z['name']: z for z in aktuell['rk_bringt']['zeilen']}
    nachher = {z['name']: z for z in alt['rk_bringt']['zeilen']}
    assert nachher['Claude']['wert'] == grund
    assert {a: z for a, z in nachher.items() if a != 'Claude'} == {
        a: z for a, z in vorher.items() if a != 'Claude'}
    assert alt['rk_bringt']['detail']['eintraege'][1:] == aktuell['rk_bringt']['detail']['eintraege'][1:]
    for ident in ('ke_woche', 'lf0'):
        for z in aktuell[ident]['zeilen']:
            if 'übrige' in z['name']:
                assert next(n['wert'] for n in alt[ident]['zeilen']
                            if n['name'].startswith(z['name'])) == z['wert']
        assert alt[ident]['text'] == grund
    assert alt['ke_woche']['detail']['zahlen'][2]['wert'] == aktuell['ke_woche']['detail']['zahlen'][2]['wert']
    assert alt['ke_woche']['detail']['zahlen'][0]['info'][0].removesuffix(' · erfasst') in alt['ke_woche']['detail']['zahlen'][2]['info']
    assert alt['ke_woche']['zeilen'][0]['name'].split('(', 1)[1].rstrip(')') in alt['ke_woche']['zeilen'][2]['name']


def test_e6c_modelle_bei_veraltetem_scan(e5b_quellen):
    # RED: ke_modelle zeigt trotz altem Scan Claude-Betraege und Anteile.
    lauf, c, u, _ = e5b_quellen
    for tag in c['tage']:
        c['tage'][tag] = {'claude-opus-5-6': dict(usd=60., tokens=2_000_000)}
    for tag in u['tage']:
        u['tage'][tag] = {'openai/gpt-x': dict(usd=30., tokens=100, ohne_preis=0, anbieter='ChatGPT/Codex')}
    grund = _e6c_alter_stand(c)
    k = lauf()['kacheln']['ke_modelle']
    # W13 E6e: jeder Modellvergleich ohne Claude nennt Ausschluss und Grund.
    assert k['text'] == 'openai/gpt-x · 210,00 $ · ohne Claude · ' + grund and not k['segmente']
    assert k['kopf_zusatz'] == 'ohne Claude · ' + grund
    zeilen = {z['name']: z['wert'] for z in k['zeilen']}
    assert zeilen['Claude-Modelle'] == grund and zeilen['openai/gpt-x · ChatGPT/Codex'] == '210,00 $'
    fenster = {z['name']: z['wert'] for z in k['fenster_modelle']}
    assert fenster['claude-opus-5-6 · Claude'] == grund
    d = k['detail']
    eintraege = {e['name']: e for e in d['eintraege']}
    opus = eintraege['claude-opus-5-6']
    assert opus['wert'] == grund
    assert not (opus['token'] or opus['balken'] or opus['sort_wert'] or opus['sort_zweit'])
    assert eintraege['openai/gpt-x']['wert'] == '210,00 $'
    posten = d['zahlen'][1]
    assert posten['titel'] == 'Größter Posten ohne Claude' and posten['wert'] == 'openai/gpt-x'
    # W13 E6e: auch die Liste nennt den Grund des Claude-Ausschlusses.
    assert d['liste_titel'] == 'Alle Modelle (Balken: Anteil am größten Posten ohne Claude) · ' + grund
    reihe = next(r for r in d['balken'] if r['name'] == 'Claude')
    assert reihe['wert'] == grund and reihe['breite'] == 0
    anzeige = json.dumps(k, ensure_ascii=False)
    assert '420,00' not in anzeige and '%' not in anzeige


def test_e6c_gegenwert_bei_veraltetem_scan(e5b_quellen):
    # RED: Info-Zeile der rk_bringt-Kachel nennt den Gegenwert eines alten Scans.
    lauf, c, _, _ = e5b_quellen

    def texte():
        k = lauf()['kacheln']['rk_bringt']
        return k, ' '.join([*(i for z in k['zeilen'] for i in z['info']), *k['details']])

    k, text = texte()
    assert re.search(r'API-Gegenwert: \d', text) and k['annahme']
    grund = _e6c_alter_stand(c)
    k, text = texte()
    assert k['text'] == grund and k['annahme'] == ''
    # W13 E6d: nur Claude sperren; fremde API-Gegenwerte bleiben belastbar.
    claude = next(z for z in k['zeilen'] if z['name'] == 'Claude')
    assert not re.search(r'API-Gegenwert: \d', ' '.join(claude['info']))
    assert 'API-Gegenwert: noch nicht belastbar' in ' '.join(claude['info'])
    assert re.search(r'API-Gegenwert: \d', ' '.join(
        i for z in k['zeilen'] if z['name'] != 'Claude' for i in z['info']))


def test_e6c_nichts_doppelt_langfuse_seiten(e5b_quellen):
    # RED: erster Hinweis steht in Kernzahl und unter der Liste; Anbieter doppelt je Zeile.
    import cockpit_realkosten_quelle as rq
    lauf, c, u, _ = e5b_quellen
    for tag in c['tage']:
        c['tage'][tag]['gleich'] = dict(usd=1., tokens=5)
    for tag in u['tage']:
        u['tage'][tag] = {'gleich': dict(usd=2., tokens=5, ohne_preis=0, anbieter='Agy')}
    eintraege = {e['name']: e for e in lauf()['kacheln']['ke_modelle']['detail']['eintraege']}
    for anbieter in ('Claude', 'Agy'):
        e = eintraege['gleich · ' + anbieter]
        assert (e['name'] + ' ' + e['neben']).count(anbieter) == 1, e
    daten = rq.langfuse_details(_e6_lf_daten())
    for ident in ('ke_nein', 'ke_merge'):
        k = daten['kacheln'][ident]
        texte = [z['name'] + ': ' + str(z['wert']) for z in k['zeilen']]
        assert k['detail']['zahlen'][0]['info'] == texte[:1]
        assert k['detail']['hinweise'] == texte[1:], ident
