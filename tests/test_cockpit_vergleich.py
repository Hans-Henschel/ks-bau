"""W12 E7/A3: echte DOM-Fixtures; keine Live-Daten oder festen Entwurfszahlen.

Fängt Linkverlust, Zeilenverlust, Wort-/Tooltip-/Zahlenverlust, Bereich-1-Stile
und Verdeckung; fängt nicht Live-Quelldrift oder die Lesbarkeit als Eindruck.
Nächster Bestand: test_w12_bereich1_und_alle_details_gleich_auf_fixture
prüft HTML, nicht alle berechneten Stile und Hit-Tests des Vergleichswerkzeugs.
Rückverfolgung aller Tests: Plan E7 Werkzeug-Schritt, W12-A3/Beispiel 2+3.
"""
import importlib.util
import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

PFAD = Path(__file__).resolve().parents[1] / 'tools/cockpit/vergleich_alt_neu.py'
spec = importlib.util.spec_from_file_location('cockpit_vergleich', PFAD)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

HTML = """<!doctype html><style>body{margin:0}td{padding:4px}</style>
<details class="ber" id="g1" open><summary>Bereich 1</summary>
<div class="teil" id="p-w_tab" data-id="w_tab"><h3>Unverändert</h3>
<span id="sichtbar">Text 12</span><span style="display:none">verborgen</span>
<a href="/ziel">Detail</a></div></details>
<details class="ber" id="g5" open><summary>Graph</summary>
<div class="teil" id="p-gl_tab" data-id="gl_tab"><h3>Graph</h3>
<table><thead><tr><th>Name</th><th>Status</th></tr></thead><tbody>
<tr><td>Lauf A</td><td>laeuft</td></tr>
<tr><td>Lauf B</td><td>beendet</td></tr></tbody></table>
<a href="/eins">Eins</a><a href="/zwei">Zwei</a></div></details>"""
REGEL = {'bereich': 5, 'kachel': 'gl_tab', 'art': 'rohwert',
         'alt': 'laeuft', 'neu': 'läuft'}


@pytest.fixture(scope='module')
def page():
    exe = os.environ.get('KS_COCKPIT_BROWSER')
    # H8 / Lauf27: CI hat keinen Browser; nur echte DOM-Proben ausnehmen.
    # Mit explizitem Programm bleiben Startfehler und DOM-Fehler rot.
    if not exe:
        pytest.skip('bewusst: DOM-Vergleich braucht KS_COCKPIT_BROWSER')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe, headless=True)
        context = browser.new_context(viewport={'width': 1280, 'height': 900})
        yield context.new_page()
        context.close()
        browser.close()


def probe(page, alt, neu, regeln=()):
    page.set_content(alt)
    a = v.seite_messen(page)
    page.set_content(neu)
    b = v.seite_messen(page)
    return v.vergleichen(a, b, list(regeln))


def verboten(ergebnis):
    return [d for k in ergebnis for d in k['abweichungen'] if not d['erlaubt']]


@pytest.mark.parametrize('defekt', ['herkunft', 'plan', 'bereich', 'kachel', 'muster'])
def test_e4_zusatz_braucht_herkunft_und_engen_scope(defekt):
    """Lauf23(a): 'ein Eintrag ohne Herkunft wird abgewiesen'.

    Nächster: test_ausnahmen_bereich1_und_leerer_vergleich prüft keine E4-Herkunft.
    Fängt fehlenden Nachweis/pauschale Freigaben, nicht die Wahrheit des Commits.
    """
    regel = dict(bereich=5, kachel='gl_tab', art='E4-Zusatz', alt='',
                 neu='Konfiguration gelesen', herkunft='fa103ac091', plan='E4(4)')
    if defekt in ('herkunft', 'plan'):
        del regel[defekt]
    elif defekt in ('bereich', 'kachel'):
        regel[defekt] = '*'
    else:
        regel['neu'] = 're:.*'
    with pytest.raises(ValueError):
        v.ausnahmen_pruefen([regel])


def test_e4_zusatz_erlaubt_nur_exakte_ergaenzung(page):
    """Lauf23(a): 'passender Eintrag erlaubt genau diesen Fund'.

    Nächster: test_erlaubte_und_verbotene_abweichung betrifft nur E2-Rohwerte.
    Fängt andere Werte/Tooltip/Link/Zusatzmenge/anderen Scope; nicht Live-Daten.
    Verify RED auf 99245c7d7a: gültiger E4-Eintrag noch abgewiesen.
    """
    regel = dict(bereich=5, kachel='gl_tab', art='E4-Zusatz', alt='',
                 neu='Konfiguration gelesen', herkunft='fa103ac091', plan='E4(4)')
    zusatz = '<p class="ds e4-einordnung" title="Konfiguration gelesen">Konfiguration gelesen</p>'
    neu = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + zusatz)
    assert v.ausnahmen_pruefen([regel]) == [regel]
    assert not verboten(probe(page, HTML, neu, [regel]))
    assert not verboten(probe(page, neu, neu, [regel]))
    for falsch in [neu.replace('Konfiguration gelesen', 'Andere Aussage'),
                   neu.replace('title="Konfiguration gelesen"', 'title="fremder Titel"'),
                   neu.replace('Konfiguration gelesen</p>', 'Konfiguration gelesen<a href="/fremd"></a></p>'),
                   neu.replace(zusatz, zusatz + zusatz),
                   neu.replace('Lauf A', 'Lauf C')]:
        assert verboten(probe(page, HTML, falsch, [regel]))
    assert verboten(probe(page, HTML, neu, [dict(regel, kachel='anderes')]))
    assert verboten(probe(page, HTML, neu, [dict(regel, bereich=4)]))
    bereich1 = HTML.replace('<h3>Unverändert</h3>', '<h3>Unverändert</h3>' + zusatz)
    assert verboten(probe(page, HTML, bereich1, [regel]))
    assert verboten(probe(page, neu, HTML, [regel])), 'Entfernung ist keine Ergänzung'


def test_e4_zusatz_symbol_tooltip_braucht_alten_zeugen(page):
    """Lauf23(a): 'geplante Änderung ... Pflichtfelder herkunft und plan'.

    Herkunft nachgemessen: Symbol-Titel aus E3/abd9487bac, nicht aus E4/fa103ac091.

    Nächster: test_e4_zusatz_erlaubt_nur_exakte_ergaenzung prüft neue Absätze,
    nicht neue Symbol-Titel auf alten Pillen. Fängt falschen Titel, falsches
    Symbol und zusätzliche Zeile; fängt nicht Darstellung/Live-Daten.
    """
    alt = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3><ul class="vergessen"><li><span class="pill">▲</span>Fund</li></ul>')
    neu = alt.replace('<span class="pill">▲</span>', '<span class="pill" title="▲">▲</span>')
    regel = dict(bereich=5, kachel='gl_tab', art='E4-Zusatz', alt='',
                 neu='▲', herkunft='abd9487bac', plan='E3')
    assert not verboten(probe(page, alt, neu, [regel]))
    assert verboten(probe(page, alt, neu.replace('title="▲"', 'title="fremd"'), [regel]))
    assert verboten(probe(page, alt, neu.replace('>▲</span>', '>○</span>'), [regel]))
    assert verboten(probe(page, alt, neu.replace('</ul>', '<li><span class="pill" title="▲">▲</span>Zusatz</li></ul>'), [regel]))


def test_gleiche_seite_keine_abweichung(page):
    """E7: 'gleiche Seite ergibt keine Abweichung'."""
    assert not verboten(probe(page, HTML, HTML))


@pytest.mark.parametrize('alt,neu', [('/eins', '/falsch'), ('Lauf B', 'Anderer Lauf'),
                                    ('Text 12', 'Text 13'), ('Text 12', 'anderes Wort')])
def test_verbotene_abweichung(page, alt, neu):
    """E7: 'vertauschtes Link-Ziel ... geänderter sichtbarer Text'."""
    assert verboten(probe(page, HTML, HTML.replace(alt, neu)))


def test_fehlende_zeile(page):
    """E7: 'eine fehlende Zeile ... werden gemeldet'."""
    assert verboten(probe(page, HTML, HTML.replace('<tr><td>Lauf B</td><td>beendet</td></tr>', '')))


def test_erlaubte_und_verbotene_abweichung(page):
    """E7: 'laeuft zu läuft in gl_tab, mit Eintrag'. Ohne Original: rot."""
    neu = HTML.replace('<td>laeuft</td>', '<td><span title="Original: laeuft">läuft</span></td>')
    assert not verboten(probe(page, HTML, neu, [REGEL]))
    assert verboten(probe(page, HTML, neu))
    assert verboten(probe(page, HTML, neu.replace('Original: laeuft', 'falsch'), [REGEL]))
    assert any(d['art'] == 'rohwert' and d['erlaubt'] for k in probe(page, HTML, neu, [REGEL]) for d in k['abweichungen'])


def test_gleiche_seite_mit_bereits_gebauten_ausnahmen(page):
    """E7: 'gleiche Seite ergibt keine Abweichung' auch auf dem neuen Stand."""
    import json
    html = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3><div class="kopfstand">Stand gestern</div><div class="kopfzahl">zeilen gesamt 2</div>').replace('<td>laeuft</td>', '<td><span title="Original: laeuft">läuft</span></td>')
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, html, html, regeln))


def test_spaltenzuordnung_nach_kopfzeilen_name(page):
    """E7: 'ordnet Spalten nach Kopfzeilen-Name zu, nicht nach Position'."""
    neu = HTML.replace('<th>Name</th><th>Status</th>', '<th>Status</th><th>Name</th>')
    for name, status in [('Lauf A', 'laeuft'), ('Lauf B', 'beendet')]:
        neu = neu.replace(f'<td>{name}</td><td>{status}</td>', f'<td>{status}</td><td>{name}</td>')
    regel = dict(REGEL, art='spaltenfolge', alt='Name | Status', neu='Status | Name')
    assert not verboten(probe(page, HTML, neu, [regel]))
    assert verboten(probe(page, HTML, neu))
    assert verboten(probe(page, HTML, neu.replace('<td>laeuft</td>', '<td>fehler</td>'), [regel]))


@pytest.mark.parametrize('stil', ['opacity:0', 'visibility:hidden', 'font-size:30px', 'display:none'])
def test_darstellung_bereich_1_opacity_visibility(page, stil):
    """E7: 'auch opacity, visibility, display ... font-* ... nie'."""
    assert verboten(probe(page, HTML, HTML.replace('id="sichtbar"', f'id="sichtbar" style="{stil}"')))


def test_neu_verdecktes_element(page):
    """E7: 'ein neu verdecktes Element' via elementFromPoint, nicht nur CSS."""
    neu = HTML + '<div style="position:fixed;inset:0;z-index:999;background:white"></div>'
    assert any(d['art'] == 'sichtbarkeit' for d in verboten(probe(page, HTML, neu)))


def test_alt_verborgenes_element_bleibt_verborgen(page):
    """E7: 'ein alt verborgenes Element ... wird nicht gemeldet'."""
    ergebnis = probe(page, HTML, HTML.replace('id="sichtbar"', 'id="sichtbar" style="padding:8px"'))
    assert not verboten(ergebnis)


def test_kopfzahl_bereich1_nie_erlaubt(page):
    """W12-A3: 'Für Bereich 1 gilt Gleichheit ohne Ausnahme'."""
    neu = HTML.replace('<h3>Unverändert</h3>', '<h3>Unverändert</h3><span class="kopfzahl">zeilen gesamt 2</span>')
    regel = {'bereich': '*', 'kachel': '*', 'art': 'kopfzahl', 'alt': '', 'neu': 're:zeilen gesamt [0-9]+'}
    assert verboten(probe(page, HTML, neu, [regel]))


def test_vertauschte_vorhandene_linkziele(page):
    """E7: 'ein vertauschtes Link-Ziel' auch bei identischer href-Multimenge."""
    neu = HTML.replace('href="/eins"', 'href="/temp"').replace('href="/zwei"', 'href="/eins"').replace('href="/temp"', 'href="/zwei"')
    assert verboten(probe(page, HTML, neu))


def test_tooltip_und_link_multimenge(page):
    """A3: 'Tooltip-Texte zählen mit'; alte Links alle erhalten, auch doppelte."""
    alt = HTML.replace('>Eins</a>', ' title="Beleg 41">Eins</a>')
    assert verboten(probe(page, alt, alt.replace('Beleg 41', 'Beleg 42')))
    alt = HTML.replace('<a href="/zwei">Zwei</a>', '<a href="/eins">Zwei</a>')
    assert verboten(probe(page, alt, alt.replace('<a href="/eins">Zwei</a>', '')))


@pytest.mark.parametrize('zell_tooltips', [False, True])
@pytest.mark.parametrize('original_datum', [False, True])
def test_meldungen_sieben_spalten_mit_original(page, zell_tooltips, original_datum):
    """E7: 'Zerlegung Meldungen je Routine in sieben Spalten' ohne Datenverlust."""
    quelle = 'Bot · grund: Defekt · detail: a.py::fn · zeile: 8 · vertrauen: 0.9 · nr: 4'
    alt_t = '<table><thead><tr><th>art</th><th>Text</th></tr></thead><tbody><tr><td>info</td><td>' + quelle + '</td></tr></tbody></table>'
    vals = ['info', 'Bot', 'Defekt', 'a.py', 'fn', '8', '0.9']
    kopf = ['art', 'Routine', 'Grund', 'Datei', 'Funktion', 'Zeile', 'Vertrauen']
    neu_t = '<table><thead><tr>' + ''.join('<th' + (' title="Original-Spalte: Text (in sechs Spalten zerlegt)"' if h == 'Routine' else '') + '>' + h + '</th>' for h in kopf) + '</tr></thead><tbody><tr title="Original: ' + quelle + '">' + ''.join('<td>' + w + '</td>' for w in vals) + '</tr></tbody></table>'
    if original_datum:
        # Real old JS kurzDatum keeps the year only in the original tooltip.
        original = quelle + ' · seit 2026-11-19 02:21'
        alt_t = alt_t.replace('<td>' + quelle + '</td>', '<td title="' + original + '">' + quelle + ' · seit 19.11. 02:21</td>')
        neu_t = neu_t.replace('Original: ' + quelle, 'Original: ' + original)
    alt = (HTML[:HTML.index('<table>')] + alt_t + '</div></details>').replace('g5', 'g3').replace('gl_tab', 'ro_meld')
    # Real table headers use uppercase innerText; exceptions are header-based.
    style = '<style>th{text-transform:uppercase}</style>'
    alt += style
    # cockpit.js:306-307 sets each projected td title to its own text.
    # The existing fixture omitted this real post-render state (audit R6).
    if zell_tooltips:
        for w in vals:
            neu_t = neu_t.replace('<td>' + w + '</td>', '<td title="' + w + '">' + w + '</td>')
    neu = alt.replace(alt_t, neu_t)
    regel = dict(REGEL, bereich=3, kachel='ro_meld', art='spalte', alt='ART | TEXT', neu=' | '.join(k.upper() for k in kopf))
    assert not verboten(probe(page, alt, neu, [regel]))
    assert verboten(probe(page, alt, neu.replace('>8</td>', '>9</td>'), [regel]))
    assert verboten(probe(page, alt, neu.replace('nr: 4', 'nr: 5'), [regel]))
    assert verboten(probe(page, alt, neu.replace(' title="Original-Spalte: Text (in sechs Spalten zerlegt)"', ''), [regel]))
    if original_datum:
        assert verboten(probe(page, alt, neu.replace('seit 2026-11-19', 'seit 2027-11-19'), [regel]))
    if zell_tooltips:
        assert verboten(probe(page, alt, neu.replace('title="8"', 'title="9"'), [regel]))
        assert verboten(probe(page, alt, neu.replace('title="Bot"', 'title="Defekt"'), [regel]))
    # W14 E7: vorhandenen Meldungs-Test um dieselben sieben Zellen vor/nach Beispiel 11 ergänzen.
    # Kein neuer Testname; voller Originaltext, Inhalte, Zeilen und fremde Tooltip-Änderungen bleiben rot.
    from bs4 import BeautifulSoup
    sieben_alt = BeautifulSoup(neu_t, 'html.parser')
    sieben_alt.table['data-w12-meldungen'] = ''
    sieben_neu = BeautifulSoup(str(sieben_alt), 'html.parser')
    for i, zelle in enumerate(sieben_neu.select('td')):
        zelle['title'] = 'Original: info' if i == 0 else sieben_neu.tr.find_next('tr')['title']
    a7, n7 = alt.replace(alt_t, str(sieben_alt)), alt.replace(alt_t, str(sieben_neu))
    tooltip = dict(regel, art='tooltip_praefix', alt='re:[\\s\\S]*', neu='re:Original: [\\s\\S]+')
    assert not verboten(probe(page, a7, n7, [tooltip]))
    assert verboten(probe(page, a7, n7.replace('>8</td>', '>9</td>'), [tooltip]))
    assert verboten(probe(page, a7, n7.replace('nr: 4', 'nr: 5'), [tooltip]))
    falsch = BeautifulSoup(str(sieben_neu), 'html.parser')
    falsch.select('td')[1]['title'] += ' fremd'
    assert verboten(probe(page, a7, alt.replace(alt_t, str(falsch)), [tooltip]))


def test_vertauschte_tooltips_je_zelle(page):
    """W12-A3: 'je Element-Kennung ... Tooltip-Texte zählen mit'."""
    alt = HTML.replace('<td>Lauf A</td>', '<td title="Quelle A">Lauf A</td>').replace('<td>Lauf B</td>', '<td title="Quelle B">Lauf B</td>')
    neu = alt.replace('title="Quelle A"', 'title="Zwischen"').replace('title="Quelle B"', 'title="Quelle A"').replace('title="Zwischen"', 'title="Quelle B"')
    assert verboten(probe(page, alt, neu))


def test_routine_pille_exit_bleibt_gleich(page):
    """E7: 'Kürzung der Routine-Status-Pille' darf den Exit-Wert nicht ändern."""
    original = 'runner · letzter Lauf gestern · fehler · Exit 1'
    alt = HTML.replace('g5', 'g3').replace('gl_tab', 'ro_tab').replace('<td>laeuft</td>', '<td>' + original + '</td>')
    neu = alt.replace('<td>' + original + '</td>', '<td><span title="Original: ' + original + '">Fehler · Exit 1</span></td>')
    import json
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, alt, neu, regeln))
    assert verboten(probe(page, alt, neu.replace('>Fehler · Exit 1<', '>Fehler · Exit 2<'), regeln))


def test_sichtbarer_text_auch_im_tabellenfuss(page):
    """E7: 'alle sichtbaren Texte der Kachel (inner_text)', nicht nur tbody."""
    alt = HTML.replace('</table>', '<tfoot><tr><td>Belegtext</td></tr></tfoot></table>')
    assert verboten(probe(page, alt, alt.replace('Belegtext', 'Falschertext')))
    # Text slots must keep their actual visible order across inline wrappers.
    alt = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3><p>Label <b>Wert</b> Ende</p>')
    neu = alt.replace('<p>Label ', '<p><span>Label </span>')
    assert not verboten(probe(page, alt, neu))
    assert verboten(probe(page, alt, neu.replace('Ende</p>', 'Anfang</p>')))


def test_leere_listenzeile_bleibt_erhalten(page):
    """W12-A3: 'je Kachel-ID dieselben Zeilen', auch eine leere Listenzeile."""
    alt = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3><ul><li></li><li>Eintrag</li></ul>')
    assert verboten(probe(page, alt, alt.replace('<li></li>', '')))


def test_verlauf_mit_verschachtelter_achse(page):
    """E7: 'neue Verlaufsreihen samt Achsen und Datumsbeschriftung'."""
    import json
    alt = HTML.replace('g5', 'g7').replace('gl_tab', 'ke_woche')
    chart = '<div class="verlauf"><span>Verlauf · Tag (UTC)</span><svg></svg><div class="achse"><span>01.01.</span><span>14 Tage</span><span>14.01.</span></div></div>'
    neu = alt.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + chart)
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, alt, neu, regeln))
    assert verboten(probe(page, alt, neu))
    assert not verboten(probe(page, neu, neu, regeln))
    assert verboten(probe(page, alt, neu.replace('14 Tage', 'beliebiger Zusatztext'), regeln))


def test_gerundete_zahl_nur_mit_richtigem_original(page):
    """E7: 'Zahlformat (gerundete Dezimalzahl, Originalwert im Tooltip; E3)'."""
    import json
    alt = HTML.replace('<td>laeuft</td>', '<td>1.234</td>')
    neu = alt.replace('<td>1.234</td>', '<td><span title="Original: 1.234">1.23</span></td>')
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, alt, neu, regeln))
    assert verboten(probe(page, alt, neu.replace('>1.23<', '>1.24<'), regeln))


def test_kopfzahl_mit_echter_uppercase_css(page):
    """Plan E7/A3: 'Kopfzahlen „Zeilen gesamt“ in Bereich 2 bis 12 (E3)'.

    Nächster Test: test_gleiche_seite_mit_bereits_gebauten_ausnahmen.
    Nur dieser fängt die zusätzliche Kopfzahl nach echter CSS-Transformation.
    RED: uppercase innerText trifft das bisher case-sensitive Muster nicht.
    """
    import json
    css = PFAD.parent.joinpath('assets/cockpit.css').read_text(encoding='utf-8')
    alt = HTML + '<style>' + css + '</style>'
    neu = alt.replace('<h3>Graph</h3>', '<h3>Graph</h3><div class="kopfzahl"><span>zeilen gesamt</span> <b>2</b></div>')
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    ergebnis = probe(page, alt, neu, regeln)
    assert not verboten(ergebnis)
    assert any(d['art'] == 'kopfzahl' and d['erlaubt'] for k in ergebnis for d in k['abweichungen'])
    assert verboten(probe(page, alt, neu.replace('zeilen gesamt', 'beliebiger Zusatz'), regeln))


@pytest.mark.parametrize('tooltip', ['', ' title="Stand 2026-12-13T01:09:00Z"'])
def test_stand_verschoben_mit_text_und_tooltip_erhalten(page, tooltip):
    """Plan E7/A3: 'zusätzliche Stand- und Datenstand-Angaben je Kachel (E3)'.

    Nächster Test: test_gleiche_seite_mit_bereits_gebauten_ausnahmen.
    Nur dieser fängt das Umplatzieren von .ds nach .ds.kopfstand; RED:
    neuer Stand entfernt, alter Stand fälschlich als verlorener Text gemeldet.
    Tooltip-/Zahländerungen sowie Verlust bleiben rot.
    """
    import json
    stand = '<div class="ds"' + tooltip + '>Stand 13.12. 01:09 · <span>vor 170 h 10 min</span></div>'
    alt = HTML.replace('</table>', '</table>' + stand)
    neu = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + stand.replace('class="ds"', 'class="ds kopfstand"'))
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, alt, neu, regeln))
    assert not verboten(probe(page, neu, neu, regeln))
    assert verboten(probe(page, alt, HTML, regeln))
    if tooltip:
        assert verboten(probe(page, alt, neu.replace('title="Stand 2026-12-13T01:09:00Z"', 'title="falsch"'), regeln))
        # Actual gl_aus loses the old tooltip when moving to the header.
        # Preserve that real finding, but do not claim the visible Stand is lost.
        differenzen = verboten(probe(page, alt, neu.replace(tooltip, ''), regeln))
        assert any(d['art'] == 'title' for d in differenzen)
        assert not any(d['art'] in {'sichtbarer_text', 'zahlen'} for d in differenzen)
    assert verboten(probe(page, alt, neu.replace('vor 170 h', 'vor 171 h'), regeln))


@pytest.mark.parametrize('href', ['https://fremd.invalid/werbung', '/project/fremd/dashboards/ungeprueft'])
def test_zusaetzlicher_link_braucht_geprueftes_ziel(page, href):
    """E7/A3: 'zusätzliche, geprüfte Tiefen-Links ... sind ausdrücklich erlaubt'.

    Nächster Test: test_vertauschte_vorhandene_linkziele (nur alte Links).
    RED: ein neuer fremder oder ungeprüfter Dashboard-Link wurde gleich gemeldet.
    Fängt neue Ziele; fängt nicht die fachliche Abnahme eines E5-Dashboards.
    """
    neu = HTML.replace('<a href="/eins">Eins</a>', '<a href="/eins">Eins</a><a href="' + href + '"></a>')
    assert any(d['art'] == 'href' for d in verboten(probe(page, HTML, neu)))


def test_gepruefter_tiefenlink_exakt_und_nie_bereich1(page):
    """E7/A3: 'zusätzliche, geprüfte Tiefen-Links ... Bereich 1 erlaubt keine'.

    Nächster Test: test_zusaetzlicher_link_braucht_geprueftes_ziel (nur Negativfall).
    Fängt Freigabe auf falscher Kachel/URL und Bereich 1; nicht Zielprüfung E6.
    Die exakte Freigabe ist Eingabe nach E6, niemals aus dem neuen DOM gelernt.
    """
    href = '/project/probe/dashboards/geprueft'
    page.set_content(HTML)
    alt = v.seite_messen(page)
    neu_html = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3><a href="' + href + '"></a>')
    page.set_content(neu_html)
    neu = v.seite_messen(page)
    assert not verboten(v.vergleichen(alt, neu, [], [('gl_tab', href)]))
    assert verboten(v.vergleichen(alt, neu, [], [('andere_kachel', href)]))
    assert verboten(v.vergleichen(alt, neu, [], [('gl_tab', href + '-falsch')]))
    page.set_content(HTML.replace('<h3>Unverändert</h3>', '<h3>Unverändert</h3><a href="' + href + '"></a>'))
    assert verboten(v.vergleichen(alt, v.seite_messen(page), [], [('w_tab', href)]))
    with pytest.raises(ValueError):
        v.vergleichen(alt, neu, [], [('gl_tab', 'https://fremd.invalid/werbung')])


def test_gepruefter_tiefenlink_mit_sichtbarer_beschriftung(page):
    """Lauf24 / A3: zusätzliche geprüfte Tiefen-Links sind erlaubt.

    Nächster: test_gepruefter_tiefenlink_exakt_und_nie_bereich1 verwendet
    leere a-Elemente. RED: der erlaubte Linktext bleibt ein unerlaubter Textfund.
    Fängt die echte a.mehr-Form plus Duplikat/fremde Titel/Innenknoten;
    fängt nicht Anmeldung oder Widget-Zeichnung (E6).
    """
    href = '/project/probe/dashboards/geprueft'
    link = '<a class="mehr" href="' + href + '">mehr in Langfuse</a>'
    page.set_content(HTML)
    alt = v.seite_messen(page)

    def messen(zusatz):
        page.set_content(HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + zusatz))
        return v.vergleichen(alt, v.seite_messen(page), [], [('gl_tab', href)])

    assert not verboten(messen(link))
    for falsch in (link + link, link.replace('mehr in Langfuse', 'fremder Text'),
                   link.replace('class="mehr"', 'class="mehr" title="verlorene Information"'),
                   link.replace('mehr in Langfuse', '<span>mehr in Langfuse</span>'),
                   link.replace('class="mehr"', 'class="mehr" data-fremd="neu"')):
        assert verboten(messen(falsch)), falsch
    page.set_content(HTML.replace('<h3>Unverändert</h3>', '<h3>Unverändert</h3>' + link))
    assert verboten(v.vergleichen(alt, v.seite_messen(page), [], [('w_tab', href)]))


@pytest.mark.parametrize('art,wort,exitcode', [('bericht', 'ok', '0'), ('fehler', 'Fehler', '-1'),
                                             ('eingeschränkt', 'eingeschränkt', 'None')])
def test_routine_pille_echtes_datum_farbpunkt_und_td_title(page, art, wort, exitcode):
    """E7/A3: 'Kürzung der Routine-Status-Pille ... der ganze Text im Tooltip'.

    Nächster Test: test_routine_pille_exit_bleibt_gleich; dort kein Datum/Dot/td-title.
    RED: kurzDatum und JS-td-title verhindern die erlaubte pille-Ausnahme.
    Fängt echte DOM-Form und manipulierte Originale/Exits; nicht Live-Daten.
    """
    import json
    original = 'runner · letzter Lauf 2026-12-13 00:45 · ' + art + ' · Exit ' + exitcode
    sichtbar_alt = original.replace('2026-12-13', '13.12.')
    sichtbar_neu = '● ' + wort + ' · Exit ' + exitcode
    zelle_alt = '<td title="' + original + '"><span class="pill">' + sichtbar_alt + '</span></td>'
    zelle_neu = '<td title="' + sichtbar_neu + '"><span class="pill sym" title="Original: ' + original + '"><i>●</i> ' + wort + ' · Exit ' + exitcode + '</span></td>'
    alt = HTML.replace('g5', 'g3').replace('gl_tab', 'ro_tab').replace('<td>laeuft</td>', zelle_alt)
    neu = alt.replace(zelle_alt, zelle_neu)
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    ergebnis = probe(page, alt, neu, regeln)
    assert not verboten(ergebnis)
    assert any(d['art'] == 'pille' and d['erlaubt'] for k in ergebnis for d in k['abweichungen'])
    assert not verboten(probe(page, neu, neu, regeln))
    assert verboten(probe(page, alt, neu.replace('Original: ' + original, 'Original: ' + original.replace('2026', '2027')), regeln))
    assert verboten(probe(page, alt, neu.replace('title="' + sichtbar_neu + '"', 'title="fremder Text"'), regeln))
    assert verboten(probe(page, alt, neu.replace('>●</i> ' + wort + ' · Exit ' + exitcode, '>●</i> ' + wort + ' · Exit 9'), regeln))
    alt_mit_zusatztitel = alt.replace('<span class="pill">', '<span class="pill" title="weiterer Beleg">')
    assert verboten(probe(page, alt_mit_zusatztitel, neu, regeln))


@pytest.mark.parametrize('tooltip', ['', ' title="Stand 2026-12-13T01:09:00Z"'])
def test_stand_zusatz_neben_erhaltenem_stand(page, tooltip):
    """E7/A3: 'zusätzliche Stand- und Datenstand-Angaben je Kachel (E3)'.

    Nächster Test: test_stand_verschoben_mit_text_und_tooltip_erhalten (nur Verschiebung).
    RED: ein neuer Kopfstand neben unverändertem .ds wurde als Textverlust gemeldet.
    Fängt Ergänzung ohne Verlust bestehender Titel; nicht Live-Altersberechnung.
    """
    import json
    stand = '<div class="ds"' + tooltip + '>Stand 13.12. 01:09 · <span>vor 170 h 10 min</span></div>'
    alt = HTML.replace('</table>', '</table>' + stand)
    zusatz = stand.replace('class="ds"', 'class="ds kopfstand"').replace(tooltip, '') if tooltip else stand.replace('class="ds"', 'class="ds kopfstand"')
    neu = alt.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + zusatz)
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    ergebnis = probe(page, alt, neu, regeln)
    assert not verboten(ergebnis)
    assert any(d['art'] == 'stand' and d['erlaubt'] for k in ergebnis for d in k['abweichungen'])
    assert not verboten(probe(page, neu, neu, regeln))
    if tooltip:
        assert verboten(probe(page, alt, neu.replace(tooltip, ' title="falscher Stand"'), regeln))
    assert verboten(probe(page, alt, neu.replace(zusatz, zusatz.replace('Stand', 'Fremder Text')), regeln))


@pytest.fixture(scope='module')
def echte_renderings(tmp_path_factory, page):
    """Lauf 19: beide Probe-Glance, eingefrorene JSONs, echtes cockpit.js.

    Teurer Aufbau einmal je Modul (V2); keine Produktionsports/-Datenzugriffe.
    Die Quellkopie ist die schon vorhandene W12-Fixture, keine Live-Abfrage.
    """
    from contextlib import ExitStack
    import shutil
    root = PFAD.parents[2]
    tmp = tmp_path_factory.mktemp('w12-echt')
    daten = tmp / 'daten'
    shutil.copytree(root / '_runtime/4052/d2_foto/assets/daten', daten)
    exe = os.environ.get('KS_COCKPIT_GLANCE_EXE')
    assert exe, 'Probe-Glance explizit setzen; kein Skip'
    alt = v._export(root, '7439f18ba6', tmp / 'export')
    with ExitStack() as stack:
        a = stack.enter_context(v._glance(alt, daten, tmp / 'alt', Path(exe)))
        b = stack.enter_context(v._glance(root / 'tools/cockpit', daten, tmp / 'neu', Path(exe)))
        browser = page.context.browser
        # Fixture clock, identical on both sides; no environment-time assertion.
        zeit = 1797638400000
        yield browser, a, b, zeit


@pytest.mark.parametrize('ident,spalte,werte', [
    ('gl_tab', 'stand', {'laeuft', 'läuft'}),
    ('ro_alle', 'ergebnis', {'unbekannt'}),
    ('sy_dienste', 'lage', {'oben'}),
])
def test_echt_rohwert_js_zelltitle(echte_renderings, ident, spalte, werte):
    """E7/A3: 'Rohwert zu Wort mit Original im Tooltip (E2)'.

    Nächster: test_erlaubte_und_verbotene_abweichung (kein cockpit.js).
    RED: realer td-title plus verschachtelte Original-Tooltips bleiben übrig.
    Fängt echte JS-Tooltip-Umschrift; nicht andere Kachel-Inhaltsänderungen.
    """
    import json
    browser, a, b, zeit = echte_renderings
    alt, neu = v._render(browser, a, zeit), v._render(browser, b, zeit)
    # Keep one real rendered status column/row, not handwritten replacement DOM.
    # Other genuine W12 content drift is intentionally not an assertion here.
    def status(kachel):
        dom = v.BeautifulSoup(kachel['html'], 'html.parser')
        tabelle = dom.select_one('table')
        koepfe = tabelle.select('thead th')
        index = next(i for i, n in enumerate(koepfe) if v._inhalt(n).casefold() == spalte)
        zeile = tabelle.select_one('tbody tr')
        zelle = zeile.find_all('td', recursive=False)[index]
        assert v._inhalt(zelle) in werte
        html = '<div><table><thead><tr>' + str(koepfe[index]) + '</tr></thead><tbody><tr>' + str(zelle) + '</tr></tbody></table></div>'
        fragment = v.BeautifulSoup(html, 'html.parser')
        for n in fragment.find_all(True):
            if not n.has_attr('data-vergleich-inner'):
                n['data-vergleich-inner'] = ''
                n['data-vergleich-eigen'] = ''
        return dict(kachel, html=str(fragment))
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    vorher, nachher = status(alt[ident]), status(neu[ident])
    assert not verboten(v.vergleichen({ident: vorher}, {ident: nachher}, regeln))
    dom = v.BeautifulSoup(nachher['html'], 'html.parser')
    dom.select_one('[title^="Original: "]')['title'] = 'Original: falscher Wert'
    manipuliert = dict(nachher, html=str(dom))
    assert verboten(v.vergleichen({ident: vorher}, {ident: manipuliert}, regeln))


def test_echt_css_inner_text_stoerung(echte_renderings):
    """E7/A3: 'alle sichtbaren Texte der Kachel (`inner_text`)'.

    Nächster: test_verbotene_abweichung (nur DOM-Textänderung).
    RED: CSS-uppercase ändert innerText, nicht textContent; bisher still gleich.
    Fängt CSS-Texttransformation auf echter Seite; nicht Live-Quelldrift.
    """
    browser, _, url, zeit = echte_renderings
    context = browser.new_context(viewport=v.VIEWPORT)
    try:
        context.add_init_script('Date.now = () => ' + str(zeit))
        page = context.new_page()
        page.goto(url + '/uebersicht', wait_until='networkidle')
        alt = v.seite_messen(page)
        page.add_style_tag(content='#p-gl_tab .ph {text-transform:uppercase!important}')
        neu = v.seite_messen(page)
        assert alt['gl_tab']['inner_text'] != neu['gl_tab']['inner_text']
        assert verboten(v.vergleichen({'gl_tab': alt['gl_tab']}, {'gl_tab': neu['gl_tab']}, []))
    finally:
        context.close()


def test_beleg_arbeitsstand_inhaltshashes():
    """Lauf 19 Einwand 3: 'Basis-Commit und einen Inhalts-Hash ... Arbeitsstand vor Commit'.

    Nächster Bestand: keiner; rg auf Tests: Metadaten bislang ungeprüft.
    RED: Beleg nennt nur HEAD; Werkzeug-/Ausnahmen-Arbeitsstand nicht belegbar.
    Fängt falsche Provenienz; nicht fachliche A3-Gleichheit.
    """
    import hashlib
    import json
    # H8 / Lauf27: der echte Vergleich startet beide Fremdprogramme;
    # reine Ausnahmen-/Metadaten-Unit-Tests bleiben ohne sie aktiv.
    if not (os.environ.get('KS_COCKPIT_GLANCE_EXE') and os.environ.get('KS_COCKPIT_BROWSER')):
        pytest.skip('bewusst: Inhalts-Hash-Lauf braucht KS_COCKPIT_GLANCE_EXE und KS_COCKPIT_BROWSER')
    root = PFAD.parents[2]
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    # The module browser owns a sync-Playwright loop in this thread. Drive the
    # independent production entry point in its own thread, not a nested loop.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        _, meta = pool.submit(v.laufen, root, root / '_runtime/4052/d2_foto/assets/daten',
                              Path(os.environ['KS_COCKPIT_GLANCE_EXE']),
                              Path(os.environ['KS_COCKPIT_BROWSER']), regeln).result()
    assert meta['basis_commit'] == v._git(root, 'rev-parse', 'HEAD').decode().strip()
    assert meta['stand'] == 'Arbeitsstand vor Commit'
    for name in ('vergleich_alt_neu.py', 'vergleich_ausnahmen.json'):
        assert meta['inhalt_sha256']['tools/cockpit/' + name] == hashlib.sha256(PFAD.with_name(name).read_bytes()).hexdigest()
    assert json.loads(json.dumps(meta)) == meta  # persisted report metadata


@pytest.mark.parametrize('anzeige,original', [
    ('2,3 Kerne', '2.311111111111111'),
    ('2.3 Kerne', '2.311111111111111'),
    ('-1,3 Kerne', '-1.2559027777777776'),
    ('1,0 Kerne', '1.034722222222222'),
])
def test_zahlformat_komma_einheit_original_tooltip(page, anzeige, original):
    """Lauf 20 / A3: 'Zahlformat (gerundete Dezimalzahl, Originalwert im Tooltip; E3)'.

    Nächster: test_gerundete_zahl_nur_mit_richtigem_original (nur reine Zahl).
    RED: gleicher sichtbarer Wert mit Komma/Einheit und präzisem td-title wird rot.
    Fängt die echte sy_top5-Zellform; nicht Live-Daten oder fachliche Messgenauigkeit.
    """
    import json
    zelle = '<td title="' + anzeige + '">' + anzeige + '</td>'
    alt = HTML.replace('<td>laeuft</td>', zelle)
    neu = alt.replace(zelle, '<td title="' + original + '">' + anzeige + '</td>')
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    ergebnis = probe(page, alt, neu, regeln)
    assert not verboten(ergebnis)
    assert any(d['art'] == 'zahlformat' and d['erlaubt']
               for k in ergebnis for d in k['abweichungen'])
    assert not verboten(probe(page, neu, neu, regeln))
    # No permission without the numeric rule, valid rounding and unchanged unit.
    assert verboten(probe(page, alt, neu, []))
    assert verboten(probe(page, alt, neu.replace(original, '9.876'), regeln))
    assert verboten(probe(page, alt, neu.replace(anzeige + '</td>', '9,9 Kerne</td>'), regeln))
    assert verboten(probe(page, alt, neu.replace('Kerne</td>', 'GB</td>'), regeln))
    assert verboten(probe(page, alt, neu.replace('title="' + original + '"', ''), regeln))
    assert verboten(probe(page, alt, neu.replace('</td>', '<a href="/fremd">neu</a></td>', 1), regeln))


@pytest.mark.parametrize('anzeige,original', [
    ('54 %', '54.19704861111112'),
    ('2 %', '2.100525131282821'),
    ('2,3 Kerne', '2.311111111111111'),
])
@pytest.mark.parametrize('tag', ['svg', 'span'])
def test_zahlformat_ausserhalb_zelle_original_tooltip(page, anzeige, original, tag):
    """E7/A3: 'Zahlformat (gerundete Dezimalzahl, Originalwert im Tooltip; E3)'.

    Nächster: test_zahlformat_komma_einheit_original_tooltip (nur td).
    RED: Tacho-SVG mit unverändertem Prozentwert und neuem Rohwert-title
    bleibt unerlaubt. Fängt auch falsches Original/Einheit/Zusatztitle/Link;
    fängt nicht Live-Quelldrift oder die fachliche Richtigkeit des Rohwerts.
    """
    import json
    inhalt = '<text x="0" y="20">' + anzeige + '</text>' if tag == 'svg' else anzeige
    knoten = '<' + tag + '>' + inhalt + '</' + tag + '>'
    alt = HTML.replace('<h3>Graph</h3>', '<h3>Graph</h3>' + knoten)
    neu = alt.replace('<' + tag + '>', '<' + tag + ' title="' + original + '">', 1)
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    ergebnis = probe(page, alt, neu, regeln)
    assert not verboten(ergebnis)
    assert any(d['art'] == 'zahlformat' and d['erlaubt']
               for k in ergebnis for d in k['abweichungen'])
    assert not verboten(probe(page, neu, neu, regeln))
    assert verboten(probe(page, alt, neu, []))
    assert verboten(probe(page, alt, neu.replace(original, '9.876'), regeln))
    assert verboten(probe(page, alt, neu.replace(anzeige, anzeige.replace('%', 'GB').replace('Kerne', 'GB')), regeln))
    assert verboten(probe(page, alt, neu.replace('</h3>', '</h3><span title="fremd">Zusatz</span>', 1), regeln))
    assert verboten(probe(page, alt, neu.replace('</h3>', '</h3><a href="/fremd">neu</a>', 1), regeln))


def test_marken_mehrteilig_verdeckte_koepfe_spaltenfolge(page):
    """Lauf 20/A3: 'Rohwert zu Wort mit Original im Tooltip (E2)' und
    'der Vergleich ordnet Spalten nach Kopfzeilen-Name zu, nicht nach Position'.

    Nächster: test_echt_rohwert_js_zelltitle (nur ein Rohwert pro sichtbarer Spalte).
    RED: ti_zuletzt mit verdeckten Köpfen, Spaltenwechsel und mehreren Marken.
    Fängt fehlerhafte Zuordnung/JS-Titel; nicht echte Ticket-Quelldrift.
    """
    import json
    original = 'laeuft dringlichkeit:d2 halte-offen'
    alt = HTML.replace('<table>', '<table style="table-layout:fixed">').replace(
        '<thead><tr><th>Name</th><th>Status</th></tr></thead>',
        '<thead style="display:none"><tr><th title="Name">Name</th><th title="Marken">Marken</th></tr></thead>')
    alt = alt.replace('<td>laeuft</td>', '<td title="' + original + '">' + original + '</td>')
    neu = alt.replace('<th title="Name">Name</th><th title="Marken">Marken</th>',
                      '<th title="Marken">Marken</th><th title="Name">Name</th>')
    alt_zelle = '<td title="' + original + '">' + original + '</td>'
    neu_zelle = '<td title="läuft dringlichkeit:d2 halte-offen"><span title="Original: laeuft">läuft</span> <span title="Original: dringlichkeit:d2">dringlichkeit:d2</span> <span title="Original: halte-offen">halte-offen</span></td>'
    neu = neu.replace('<td>Lauf A</td>' + alt_zelle, neu_zelle + '<td>Lauf A</td>')
    neu = neu.replace('<td>Lauf B</td><td>beendet</td>', '<td>beendet</td><td>Lauf B</td>')
    regeln = json.loads(PFAD.with_name('vergleich_ausnahmen.json').read_text(encoding='utf-8'))
    assert not verboten(probe(page, alt, neu, regeln))
    assert verboten(probe(page, alt, neu.replace('Original: halte-offen', 'Original: fremde-marke'), regeln))
    assert verboten(probe(page, alt, neu.replace('title="läuft dringlichkeit:d2 halte-offen"', 'title="fremder Titel"'), regeln))
    assert verboten(probe(page, alt, neu.replace('>halte-offen</span>', '>fremd</span>'), regeln))


def test_ausnahmen_bereich1_und_leerer_vergleich():
    """A3: 'Für Bereich 1 gilt Gleichheit ohne Ausnahme'; keine Leermessung grün."""
    with pytest.raises(ValueError):
        v.ausnahmen_pruefen([dict(REGEL, bereich=1)])
    with pytest.raises(ValueError):
        v.vergleichen({}, {}, [])
