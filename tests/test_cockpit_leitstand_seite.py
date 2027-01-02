"""SYS-COCKPIT-01 W18 E2: Seite /leitstand, echte Glance und Edge, erfundene Daten.

Die Bauhelfer (Daten schreiben, Takt, Regler) kommen aus dem Beispiel-Test; hier stehen die Fehlerfälle des Baus.
Fängt: Verhalten und Darstellung. Fängt nicht: echte GitHub-Daten und das Urteil zum Aussehen (Praxis-Abnahme E3).
"""
import html
import shutil
from datetime import datetime, timezone

import cockpit_erzeuger as ce
import pytest
import test_cockpit_leitstand_beispiele as b
import test_cockpit_seite as bestand

from tools.cockpit import pruefen_e15

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Merken, Angleichen, Klicks und Breiten laufen nur in echter Glance-Ausgabe im Browser.',
    zustaendig='Ticket #6288 / SYS-COCKPIT-01 W18 E2',
)

seite = b.seite
blatt = b.blatt


def _fokus(blatt):
    return blatt.evaluate('document.activeElement.id')


def _ziehen(blatt, name, wert):
    """Regler verstellen, ohne den Fokus zu bewegen."""
    b._regler(blatt, name).evaluate(
        "(e, w) => { e.value = w; e.dispatchEvent(new Event('input', {bubbles: true})); }", wert)


def _quer(blatt):
    return blatt.evaluate("""() => {
      const w = document.documentElement, l = document.getElementById('leitstand');
      return [w.scrollWidth - w.clientWidth, l.scrollWidth - l.clientWidth];
    }""")


def test_auffrischen_behaelt_zustand(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21], 30: [31]})
    datei = b._datei(Alpha=(80, 10), Beta=(40, 20))
    blatt.set_viewport_size({'width': 1440, 'height': 400})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, datei))

    _ziehen(blatt, 'Alpha', '35')
    blatt.locator('#ls-rest summary').click()
    feld = blatt.locator('#ls-suchwort')
    feld.fill('halb getippt')
    feld.evaluate('e => e.setSelectionRange(2, 6)')
    blatt.evaluate("window.scrollTo({top: 150, behavior: 'instant'})")
    # Die Lage beim Verlassen selbst festhalten: die Kopfleiste kann sie vorher um wenige Pixel verschieben.
    blatt.evaluate("addEventListener('pagehide', () => sessionStorage.setItem('probe-lage', window.scrollY))")

    offen[20]['titel'] = 'Erfundener neuer Titel'
    neu = b._stand(seite, offen, unter, datei)
    b._ausgeliefert(seite, neu)
    b._takt(blatt)
    assert 'Erfundener neuer Titel' in blatt.locator('#ls-k-20').inner_text(), 'kein neuer Stand nach der Auffrischung'
    blatt.wait_for_function("document.activeElement.id === 'ls-suchwort'")
    assert feld.evaluate('e => [e.value, e.selectionStart, e.selectionEnd]') == ['halb getippt', 2, 6]
    blatt.wait_for_function("window.scrollY === Number(sessionStorage.getItem('probe-lage'))")
    assert blatt.evaluate('window.scrollY') > 100, 'Leseposition zurückgesprungen'
    assert b._regler(blatt, 'Alpha').input_value() == '35'
    assert blatt.locator('#ls-rest').evaluate('d => d.open')

    blatt.locator('#ls-k-10').dispatch_event('click')
    blatt.locator('#ls-detail[data-nr="10"]').wait_for()
    b._takt(blatt)
    assert blatt.locator('#ls-detail[data-nr="10"]').is_visible(), 'offene Initiative ist zu'


def test_gewicht_ordnet_und_neue_vorgabe_gilt(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(20, 20))))
    assert b._karten(blatt) == [10, 20]
    _ziehen(blatt, 'Beta', '100')
    assert b._karten(blatt) == [20, 10], 'Reihenfolge bleibt stehen'
    blatt.locator('#ls-suchwort').fill('Teil 11')
    blatt.locator('#ls-suchwort').press('Enter')
    blatt.locator('[data-regler-frei="Teil 11"]').wait_for()

    blatt.reload()
    b._bereit(blatt)
    assert b._regler(blatt, 'Beta').input_value() == '100', 'eigener Merker verloren'
    assert blatt.locator('[data-regler-frei="Teil 11"]').count() == 1

    neu = b._stand(seite, offen, unter, b._datei(Alpha=(90, 10), Beta=(30, 20)))
    b._ausgeliefert(seite, neu)
    b._takt(blatt)
    assert [b._regler(blatt, n).input_value() for n in ('Alpha', 'Beta')] == ['90', '30']
    assert blatt.locator('[data-regler-frei]').count() == 0, 'alte Merker überdecken die neuen Vorgaben'
    assert b._karten(blatt) == [10, 20]


def test_ausfall_und_datei_fehler_sichtbar(seite, blatt):
    offen, unter = b._familie({10: [11]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, None, datei_fehler='Erfundener Datei-Fehler'))
    assert 'Erfundener Datei-Fehler' in blatt.locator('#ls-datei-fehler').inner_text()
    assert blatt.locator('#ls-ausfall').count() == 0

    pfad = seite.ziel / 'assets/daten/leitstand.json'
    gut = pfad.read_text(encoding='utf-8')
    jetzt = datetime.now(timezone.utc).isoformat()

    def ausfall(text, erzeugt_um, daten):
        ce.json_schreiben(pfad, {'schema': 1, 'quelle': 'leitstand', 'erzeugt_um': erzeugt_um, 'versuch_um': jetzt,
                                 'zustand': 'ausgefallen', 'fehler': {'art': 'exit', 'text': text, 'seit': jetzt},
                                 'dauer_s': 0.1, 'daten': daten})
        bestand.warte_auf(lambda: text in html.unescape(bestand.http(seite.url + '/api/pages/leitstand/content/')),
                          'Glance liefert den Ausfall nicht aus')
        blatt.reload()
        b._bereit(blatt)

    import json
    huelle = json.loads(gut)
    ausfall('Erfundener Ausfall eins', huelle['erzeugt_um'], huelle['daten'])
    hinweis = blatt.locator('#ls-ausfall')
    assert hinweis.is_visible() and 'Erfundener Ausfall eins' in hinweis.inner_text()
    assert huelle['erzeugt_um'] in hinweis.inner_text()
    assert blatt.locator('#ls-k-10').count() == 1, 'letzter guter Stand fehlt'

    ausfall('Erfundener Ausfall zwei', None, None)
    assert 'Erfundener Ausfall zwei' in hinweis.inner_text()
    text = blatt.locator('#leitstand').inner_text()
    assert 'unbekannt' in text and blatt.locator('#leitstand [data-nr]').count() == 0

    blatt.goto(seite.url + '/uebersicht')
    blatt.locator('#p-w_kpi b.big').wait_for()
    assert blatt.locator('#ls-ausfall, #ls-datei-fehler').count() == 0


def test_titel_bleibt_text(seite, blatt):
    boese = '<script>window.__boese=1</script><img src=x onerror="window.__boese=2">'
    offen, unter = b._familie({10: [11]})
    offen[10]['titel'] = boese
    offen[11]['titel'] = unter[10][0]['title'] = boese
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10)), wartet={11: 'frage'}))
    for _ in ('Übersicht', 'Detail'):
        assert boese in blatt.locator('#leitstand').inner_text()
        assert blatt.locator('#leitstand script, #leitstand img').count() == 0
        assert blatt.evaluate('window.__boese') is None
        if not blatt.locator('#ls-detail').count():
            blatt.locator('#ls-k-10').dispatch_event('click')
            blatt.locator('#ls-detail td.um').wait_for()


def test_kein_querlaufen(seite, blatt):
    offen, unter = b._familie({10: [11, 12], 20: [21], 30: [31]})
    lang = 'Erfundenwort' * 20
    for nr in (10, 11, 30):
        offen[nr]['titel'] = lang
    unter[10][0]['title'] = lang
    stand = b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20)), wartet={11: 'frage', 12: 'marke'})
    b._ausgeliefert(seite, stand)
    for breite in (1440, 1000, 400):
        blatt.set_viewport_size({'width': breite, 'height': 900})
        blatt.goto(seite.url + '/leitstand')
        b._bereit(blatt)
        blatt.evaluate('sessionStorage.clear()')
        blatt.locator('#ls-k-10').wait_for()
        blatt.locator('#ls-rest summary').click()
        assert _quer(blatt) == [0, 0], f'Übersicht läuft bei {breite} px quer'
        blatt.locator('#ls-k-10').dispatch_event('click')
        blatt.locator('#ls-detail').wait_for()
        assert _quer(blatt) == [0, 0], f'Detail läuft bei {breite} px quer'
        blatt.locator('#ls-zurueck').click()


def test_wort_geschlossen(seite, blatt):
    offen, unter = b._familie({10: [11, 12, 13]})
    for kind in unter[10][:2]:
        kind.update(state='CLOSED', closedAt=b._mittag(0))
        del offen[kind['number']]
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))
    karte = blatt.locator('#ls-k-10')
    assert 'von 3 Unter-Tickets geschlossen · 2 in 7 Tagen' in karte.locator('.zahl').inner_text()
    assert karte.locator('[data-tag]').all_text_contents() == ['0'] * 7
    assert 'erledigt' not in blatt.locator('#leitstand').inner_text().lower()


def test_keine_fehlt_kacheln(seite, blatt):
    offen, unter = b._familie({10: [11]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))
    # Über die Wartezeit von cockpit.js hinaus: erst dann entstünden Ersatz-Kacheln.
    blatt.clock.fast_forward('01:00')
    assert 'Teil fehlt' not in blatt.locator('body').inner_text()
    assert blatt.locator('a.tab[href^="#"]').count() == 0, 'Bereichs-Reiter auf /leitstand'
    assert blatt.locator('a.ks-seite[href="/leitstand"]').get_attribute('aria-current') == 'page'


def test_z5_ausnahme_bleibt_eng(tmp_path):
    assets = tmp_path / 'tools/cockpit/assets'
    assets.mkdir(parents=True)
    (tmp_path / 'scripts').mkdir()
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py', 'cockpit_leitstand.py'):
        (tmp_path / 'scripts' / name).write_text('', encoding='utf-8')
    for name in ('cockpit.js', 'leitstand.js'):
        shutil.copyfile(pruefen_e15.ROOT / 'tools/cockpit/assets' / name, assets / name)
    js = assets / 'leitstand.js'
    original = js.read_text(encoding='utf-8')

    funde = pruefen_e15.z5_funde(tmp_path)
    assert not funde['schaltflaechen_mit_wirkung'] and not funde['browser_konfiguration']

    bekannt = next(z for z in original.splitlines() if "id: 'ls-dazu'" in z)
    for zusatz in ("element('button', {type: 'button', 'data-ls': 'neu'}, 'x');",
                   "d.createElement('button');", "root.addEventListener('click', senden);", bekannt):
        js.write_text(original + zusatz + '\n', encoding='utf-8')
        assert pruefen_e15.z5_funde(tmp_path)['schaltflaechen_mit_wirkung'], zusatz
    js.write_text(original.replace("if (aktion === 'dazu') dazu();", "if (aktion === 'dazu') senden();"),
                  encoding='utf-8')
    assert pruefen_e15.z5_funde(tmp_path)['schaltflaechen_mit_wirkung'], 'geänderter Handler bleibt ungeprüft'
    js.write_text(original + "fetch('x');\n", encoding='utf-8')
    assert pruefen_e15.z5_funde(tmp_path)['browser_konfiguration']


def test_fokus_und_klick_nach_umsortieren(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(20, 20))))
    blatt.locator('#ls-k-10').focus()
    _ziehen(blatt, 'Beta', '100')
    assert b._karten(blatt) == [20, 10]
    assert _fokus(blatt) == 'ls-k-10', 'Fokus nach dem Umsortieren verloren'
    for nr in (10, 20):
        blatt.locator(f'#ls-k-{nr} .titelz').click()
        blatt.locator(f'#ls-detail[data-nr="{nr}"]').wait_for(timeout=5000)
        blatt.keyboard.press('Escape')
        blatt.locator('#ls-detail').wait_for(state='detached')
        assert _fokus(blatt) == f'ls-k-{nr}'


def test_startseite_unveraendert(seite, blatt):
    b._stand(seite, *b._familie({10: [11]}), b._datei(Alpha=(80, 10)))

    def bild():
        blatt.goto(seite.url + '/uebersicht')
        blatt.locator('#p-w_kpi b.big').wait_for()
        blatt.wait_for_function("!!document.getElementById('ks-kopfzahlen').children.length")
        return blatt.evaluate("""() => [...document.body.querySelectorAll('*')].map(e => {
          const s = getComputedStyle(e);
          return [e.tagName, e.getAttribute('class'), s.color, s.backgroundColor, s.borderColor, s.display,
                  s.position, s.fontSize, s.margin, s.padding].join('|');
        })""")

    mit = bild()
    regeln = blatt.evaluate("""() => [...document.styleSheets].filter(s => (s.href || '').includes('leitstand.css'))
        .reduce((n, s) => n + s.cssRules.length, 0)""")
    assert regeln > 0, 'leitstand.css ist nicht geladen'
    blatt.route('**/assets/leitstand.css*', lambda r: r.fulfill(status=200, content_type='text/css', body=''))
    assert bild() == mit
