"""SYS-COCKPIT-01 W18 E2: Seite /leitstand, echte Glance und Edge, erfundene Daten.

Die Bauhelfer (Daten schreiben, Takt, Regler) kommen aus dem Beispiel-Test; hier stehen die Fehlerfälle des Baus.
Fängt: Verhalten und Darstellung. Fängt nicht: echte GitHub-Daten und das Urteil zum Aussehen (Praxis-Abnahme E3).
"""
import html
import json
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


def test_kein_querlaufen(seite, blatt, monkeypatch):
    offen, unter = b._familie({10: [11, 12], 20: [21], 30: [31]})
    lang = 'Erfundenwort' * 20
    url = 'https://github.com/Hans-Henschel/kalter-stern/issues/21'
    _einsetzen(monkeypatch, {20: {'kopf': lang, 'bereiche': [{'name': lang, 'text': lang, 'zeilen': [
        _zeile(21, 'neu', lang, 'teils · ' + lang, bilanz=_bilanz(lang, url))]}]}})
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
        blatt.locator('#ls-k-20').dispatch_event('click')
        zeile = blatt.locator('#ls-a-21')
        if zeile.get_attribute('aria-expanded') == 'false':
            zeile.locator('td').nth(2).click()
        blatt.locator('#ls-b-21').wait_for()
        assert _quer(blatt) == [0, 0], f'Bereichs-Ansicht mit Bilanz läuft bei {breite} px quer'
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
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py', 'cockpit_leitstand.py', 'cockpit_review_bot.py'):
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


def test_zurueck_nach_verschwundener_initiative(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21], 30: [31]})
    offen[10]['blockiert_von'] = [20]
    offen[20]['blockiert_von'] = [30]
    datei = b._datei(Alpha=(80, 10), Beta=(40, 20), Gamma=(20, 30))
    detail = blatt.locator('#ls-detail')

    def kette(*nrs):
        blatt.locator(f'#ls-k-{nrs[0]}').dispatch_event('click')
        for nr in nrs[1:]:
            blatt.locator(f'#ls-detail [data-ls="verbindung"][data-nr="{nr}"]').click()
        blatt.locator(f'#ls-detail[data-nr="{nrs[-1]}"]').wait_for()

    def ohne_20():
        rest = {k: dict(v, blockiert_von=[n for n in v['blockiert_von'] if n != 20])
                for k, v in offen.items() if k not in (20, 21)}
        b._ausgeliefert(seite, b._stand(seite, rest, {k: v for k, v in unter.items() if k != 20}, datei))
        b._takt(blatt)

    # Die offene Initiative verschwindet: der alte Weg darf in keiner fremden enden.
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, datei))
    kette(10, 20)
    ohne_20()
    assert detail.count() == 0
    kette(30)
    blatt.keyboard.press('Escape')
    assert detail.count() == 0, '„Zurück“ öffnet eine fremde Initiative'

    # Eine Initiative mitten im Weg verschwindet: „Zurück“ überspringt nur sie.
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, datei))
    kette(10, 20, 30)
    ohne_20()
    assert blatt.locator('#ls-detail[data-nr="30"]').count() == 1
    blatt.keyboard.press('Escape')
    assert blatt.locator('#ls-detail[data-nr="10"]').count() == 1, 'verschwundene Nummer bleibt im Weg'


def test_wartet_unbekannt_nirgends_null(seite, blatt, monkeypatch):
    echt = b.cl.bauen
    monkeypatch.setattr(b.cl, 'bauen', lambda *a: echt(*a[:5], (None, 'Erfundener Grund'), a[6]))
    offen, unter = b._familie({10: [11, 12, 13, 14], 20: [21]})
    unter[10][1].update(state='CLOSED', closedAt=b._mittag(0))
    del offen[12]
    offen[13]['marken'] = ['laeuft']
    offen[14]['marken'] = ['geparkt']
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))

    def pruefen(kaestchen):
        label = kaestchen.get_attribute('aria-label')
        assert 'wartet: unbekannt' in label and 'wartet auf Hans' not in label, label
        assert '1 läuft' in label and '1 geschlossen' in label

    pruefen(blatt.locator('#ls-k-10 .zellen'))
    titel = blatt.locator('#ls-k-10 .zellen span').evaluate_all('l => l.map(e => e.title)')
    assert all(('wartet: unbekannt' in t) != ('geschlossen' in t) for t in titel), titel
    blatt.locator('#ls-rest summary').click()
    assert 'wartet: unbekannt' in blatt.locator('#ls-z-20 .stack').get_attribute('title')

    blatt.locator('#ls-k-10').dispatch_event('click')
    blatt.locator('#ls-detail td.um').first.wait_for()
    staende = {int(z.locator('a').inner_text().split()[0][1:]): z.locator('td').nth(2).inner_text()
               for z in blatt.locator('#ls-detail tbody tr').all()}
    for nr, bekannt in ((11, 'offen'), (13, 'läuft'), (14, 'geparkt')):
        assert bekannt in staende[nr] and 'wartet: unbekannt' in staende[nr], staende
    assert staende[12] == 'geschlossen'
    pruefen(blatt.locator('#ls-detail .zellen'))


def test_ohne_kopfleiste_bleibt_eingabe(seite, blatt):
    # cockpit.js baut die feste Kopfleiste; ohne das Skript erscheint sie nie.
    blatt.route('**/assets/cockpit.js*', lambda r: r.fulfill(status=200, content_type='text/javascript', body=''))
    blatt.add_init_script("""(() => {
      window.__bilder = 0;
      const echt = window.requestAnimationFrame.bind(window);
      window.requestAnimationFrame = f => { window.__bilder++; return echt(f); };
    })()""")
    offen, unter = b._familie({10: [11], 20: [21]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))
    assert blatt.locator('.ks-kopf-platz').count() == 0
    feld = blatt.locator('#ls-suchwort')
    detail = blatt.locator('#ls-detail[data-nr="10"]')

    def neu_laden():
        blatt.reload()
        b._bereit(blatt)

    feld.fill('alt')
    neu_laden()
    feld.wait_for()
    blatt.clock.run_for(2000)
    bilder = blatt.evaluate('window.__bilder')
    blatt.clock.run_for(2000)
    assert blatt.evaluate('window.__bilder') == bilder, 'Schleife je Bild läuft weiter'

    feld.fill('neu')
    blatt.locator('#ls-k-10 .titelz').click()
    detail.wait_for()
    neu_laden()
    assert detail.is_visible(), 'offene Initiative verloren'
    assert feld.input_value() == 'neu', 'alter Merker überschreibt die neue Eingabe'

    # Fokus und Cursor kommen auch ohne Kopfleiste zurück.
    # Esc statt Knopf: die nie verschobene feste Leiste verdeckt ihn in diesem Aufbau.
    blatt.keyboard.press('Escape')
    detail.wait_for(state='detached')
    feld.focus()
    neu_laden()
    blatt.wait_for_function("document.activeElement.id === 'ls-suchwort'")


def test_kleines_gewicht_zahlt_ein(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    # Die Schwerpunkt-Datei erlaubt gebrochene Gewichte: 0,1 am Rand ergibt nur 0,04 Punkte.
    for gewicht in (1, 0.1):
        datei = b._datei(Alpha=(gewicht, 10))
        datei['schwerpunkte'][0].update(direkt=[], rand=[10])
        b._oeffnen(seite, blatt, b._stand(seite, offen, unter, datei, wartet={11: 'frage'}))
        assert b._karten(blatt) == [10], gewicht
        assert blatt.locator('#ls-rest [data-nr="10"]').count() == 0, f'{gewicht}: steht unter „keinen Schwerpunkt“'
        assert blatt.locator('#ls-lage').inner_text().startswith('1 von 2 '), gewicht
        assert blatt.locator('#leitstand .gross b').inner_text() == '1', f'{gewicht}: wartendes Ticket fehlt'


def test_hinweise_bleiben_offen(seite, blatt):
    offen, unter = b._familie({10: [11]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))
    hinweise = blatt.locator('#leitstand details', has_text='zu den Daten')
    assert not hinweise.evaluate('d => d.open')
    hinweise.locator('summary').click()
    b._takt(blatt)
    assert hinweise.evaluate('d => d.open'), 'Hinweise nach dem Auffrischen zu'
    hinweise.locator('summary').click()
    b._takt(blatt)
    assert not hinweise.evaluate('d => d.open'), 'zugeklappte Hinweise gehen wieder auf'


def test_detail_ohne_abnahme_seite(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))
    blatt.locator('#ls-k-20 .mehr', has_text='mehr → Detail').click()
    satz = blatt.locator('#ls-detail[data-nr="20"] .abnahme')
    satz.wait_for()
    assert 'noch keine Abnahme-Seite' in satz.inner_text()
    link = satz.locator('a')
    assert link.get_attribute('href').endswith('/issues/20')
    assert '#20' in link.inner_text()


def test_detail_datum_berliner_tag(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    # Kurz nach Mitternacht in Berlin ist in UTC noch der Vortag: Winter UTC+1, Sommer UTC+2.
    winter, sommer = '2026-01-14T23:30:00Z', '2026-07-14T22:30:00Z'
    offen[10].update(angelegt=winter, geaendert=sommer)
    offen[20].update(angelegt=sommer, geaendert=winter)
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))
    for nr, angelegt, geaendert in ((10, '15.01.', '15.07.'), (20, '15.07.', '15.01.')):
        blatt.locator(f'#ls-k-{nr}').dispatch_event('click')
        zeile = blatt.locator(f'#ls-detail[data-nr="{nr}"] h2.dtitel + p')
        zeile.wait_for()
        text = zeile.inner_text()
        assert f'angelegt {angelegt}' in text and f'geändert {geaendert}' in text, text
        blatt.locator('#ls-zurueck').click()


def test_aufbau_fehler_wird_gemeldet(seite, blatt):
    offen, unter = b._familie({10: [11]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))
    _ziehen(blatt, 'Alpha', '35')
    basis = blatt.evaluate("JSON.parse(localStorage.getItem('leitstand-regler')).basis")

    konsole = []
    blatt.on('console', lambda m: konsole.append(m.text) if m.type == 'error' and 'Leitstand' in m.text else None)
    stoerung = '**/assets/idiomorph.min.js*'
    blatt.route(stoerung, lambda r: r.fulfill(
        status=200, content_type='text/javascript',
        body="window.Idiomorph = {morph() { throw new Error('erfundener Aufbau-Fehler'); }};"))
    blatt.reload()
    meldung = blatt.locator('#leitstand .ks-fehler')
    meldung.wait_for()
    # Weitere Änderungen an der Seite starten keinen zweiten Versuch.
    blatt.evaluate("document.body.append(document.createElement('i'))")
    assert meldung.count() == 1 and 'erfundener Aufbau-Fehler' in meldung.inner_text()
    assert 'unbekannt' in meldung.inner_text()
    assert len(konsole) == 1, konsole
    assert blatt.locator('#leitstand').get_attribute('data-bereit') is None
    blatt.unroute(stoerung)

    # Merker in unerwarteter Form werden verworfen; der Aufbau läuft mit den Vorgaben durch.
    regler = [{'basis': basis, 'w': None, 'frei': []}, {'basis': basis, 'w': {}, 'frei': 5},
              {'basis': basis, 'w': {}, 'frei': [None]}, {'basis': basis, 'w': {}, 'frei': [{'name': '', 'val': 100}]}]
    ansicht = [5, {'pfad': 5}, {'offen': 10}]
    for art, schluessel, werte in (('localStorage', 'leitstand-regler', regler),
                                   ('sessionStorage', 'leitstand-ansicht', ansicht)):
        for wert in werte:
            # Auf einer Adresse ohne Skripte setzen: beim Verlassen schriebe die Seite den Merker neu.
            blatt.goto(seite.url + '/assets/daten/leitstand.json')
            blatt.evaluate('([a, k, w]) => { localStorage.clear(); sessionStorage.clear(); window[a].setItem(k, w); }',
                           [art, schluessel, json.dumps(wert)])
            blatt.goto(seite.url + '/leitstand')
            b._bereit(blatt)
            assert b._regler(blatt, 'Alpha').input_value() == '80', wert
            assert b._karten(blatt) == [10], wert


# ---------------------------------------------------------------- W18 E4: Abnahme-Seite im Detail

def _zeile(nr, zustand, satz, ziel='ja', stunde=10, bilanz=None):
    return {'nr': nr, 'titel': f'Teil {nr}', 'zustand': zustand, 'satz': satz, 'ziel': ziel,
            'zeit': f'2026-11-28T{stunde:02d}:00:00+01:00', 'bilanz': bilanz}


def _bilanz(text, url):
    return {'bloecke': [{'art': 'titel', 'teile': [{'art': 'text', 'text': 'Erfundene Überschrift'}]},
                        {'art': 'punkt', 'teile': [{'art': 'fett', 'text': 'fett'}, {'art': 'text', 'text': text}]}],
            'zeit': '28.11.2026, 09:00 Uhr', 'url': url, 'wort': ''}


def _einsetzen(monkeypatch, abnahme, **felder):
    """Die Daten-Form der Quelle (Seiten-Vertrag E4) in die echte Auswertung einsetzen."""
    echt = b.cl.bauen

    def bauen(*a, **kw):
        daten = echt(*a, **kw)
        for i in daten['initiativen']:
            i['abnahme'] = abnahme.get(i['nr'])
        daten.update(felder)
        return daten

    monkeypatch.setattr(b.cl, 'bauen', bauen)


def _zeilen(blatt):
    return [int(z.get_attribute('id').split('-')[-1]) for z in blatt.locator('#leitstand tr[id^="ls-a-"]').all()]


def _wahl(blatt, aktion, wert):
    blatt.locator(f'#leitstand [data-ls="{aktion}"][data-wert="{wert}"]').click()


def test_abnahme_ordnung_filter_suche(seite, blatt, monkeypatch):
    seiten = {10: {'kopf': 'Erfundener Kopf', 'bereiche': [
        {'name': 'Eins', 'text': 'Erster Bereich', 'zeilen': [
            _zeile(11, 'neu', 'Lampe brennt', 'teils · Rest', 8), _zeile(12, 'offen', 'Kompass fehlt', '–', 12)]},
        {'name': 'Zwei', 'text': 'Zweiter Bereich', 'zeilen': [
            _zeile(13, 'abgenommen', 'Segel gesetzt', 'ja', 11), _zeile(14, 'geparkt', 'Anker ruht', '–', 9)]},
        {'name': 'Drei', 'text': 'Bereich ohne Zeilen', 'zeilen': []}]}}
    _einsetzen(monkeypatch, seiten, nicht_eingeordnet=[{'nr': 20, 'titel': 'Erfunden Uneingeordnet'}])
    offen, unter = b._familie({10: [11, 12, 13, 14, 15], 20: [21]})
    stand = b._stand(seite, offen, unter, b._datei(Alpha=(80, 10)), wartet={12: 'frage'})
    b._oeffnen(seite, blatt, stand)
    hinweis = blatt.locator('#ls-neu')
    assert 'neu, noch nicht eingeordnet' in hinweis.inner_text().lower()
    assert '#20' in hinweis.inner_text() and 'Erfunden Uneingeordnet' in hinweis.inner_text()

    blatt.locator('#ls-k-10 .titelz').click()
    detail = blatt.locator('#ls-detail[data-nr="10"]')
    detail.wait_for()
    assert _zeilen(blatt) == [11, 12, 13, 14]
    text = detail.inner_text()
    assert 'Erfundener Kopf' in text and 'Zweiter Bereich' in text
    assert detail.locator('.kz b').all_inner_texts() == ['4', '1', '1', '1', '1']
    assert detail.locator('td.um').all_inner_texts() == ['Teil 15'], 'fehlendes Unter-Ticket'

    # Der Bereich ohne Zeilen steht nur da, solange weder Filter noch Suche aktiv sind.
    leer = detail.locator('tr.bereich', has_text='Bereich ohne Zeilen')
    assert leer.count() == 1
    for an, aus in ((lambda: _wahl(blatt, 'ab-zeigen', 'neu'), lambda: _wahl(blatt, 'ab-zeigen', 'neu')),
                    (lambda: _wahl(blatt, 'ab-nur', 'teils'), lambda: _wahl(blatt, 'ab-nur', 'teils')),
                    (lambda: _wahl(blatt, 'ab-nur', 'w'), lambda: _wahl(blatt, 'ab-nur', 'w')),
                    (lambda: blatt.locator('#ls-ab-suche').fill('lampe'), lambda: blatt.locator('#ls-ab-suche').fill(''))):
        an()
        assert leer.count() == 0
        aus()
        assert leer.count() == 1

    for zustand, rest in (('neu', [12, 13, 14]), ('offen', [11, 13, 14]), ('abgenommen', [11, 12, 14]),
                          ('geparkt', [11, 12, 13])):
        _wahl(blatt, 'ab-zeigen', zustand)
        assert _zeilen(blatt) == rest, zustand
        _wahl(blatt, 'ab-zeigen', zustand)
    for nur, rest in (('teils', [11]), ('w', [12])):
        _wahl(blatt, 'ab-nur', nur)
        assert _zeilen(blatt) == rest, nur
        _wahl(blatt, 'ab-nur', nur)
    suche = blatt.locator('#ls-ab-suche')
    for wort, rest in (('#13', [13]), ('Teil 14', [14]), ('kompass', [12]), ('teils · rest', [11])):
        suche.fill(wort)
        assert _zeilen(blatt) == rest, wort

    suche.fill('')
    _wahl(blatt, 'ab-ordnung', 'neueste')
    assert _zeilen(blatt) == [12, 13, 14, 11]
    _wahl(blatt, 'ab-zeigen', 'geparkt')
    suche.fill('e')
    vorher = _zeilen(blatt)
    assert vorher == [12, 13, 11]

    # Tippen in der Suche hält das fällige Auffrischen auf.
    blatt.clock.fast_forward('04:50')
    blatt.evaluate('window.__vorher = true')
    suche.press('End')
    blatt.clock.fast_forward('00:15')
    assert blatt.evaluate('window.__vorher') is True, 'Seite lädt beim Tippen neu'
    b._takt(blatt)
    blatt.wait_for_function("document.activeElement.id === 'ls-ab-suche'")
    assert suche.input_value() == 'e' and _zeilen(blatt) == vorher, 'Auswahl nach dem Auffrischen zurückgesetzt'

    # Unbekannte Merker-Form wird verworfen, ein älterer Ansichts-Merker ohne neue Felder trägt.
    blatt.goto(seite.url + '/assets/daten/leitstand.json')
    blatt.evaluate("""() => {
      localStorage.setItem('leitstand-abnahme', JSON.stringify({o: 'quer', aus: 5}));
      sessionStorage.setItem('leitstand-ansicht', JSON.stringify({eingabe: '', cursor: [0, 0], fokus: '',
        rest: false, hinweise: false, offen: 10, pfad: [], scroll: 0, scrollVor: 0}));
    }""")
    blatt.goto(seite.url + '/leitstand')
    b._bereit(blatt)
    assert _zeilen(blatt) == [11, 12, 13, 14]


def test_abnahme_bilanz_bleibt_text(seite, blatt, monkeypatch):
    boese = ' <script>window.__boese=1</script> [Link](https://example.invalid/x) https://example.invalid/y'
    ticket = 'https://github.com/Hans-Henschel/kalter-stern/issues/'
    seiten = {10: {'kopf': '', 'bereiche': [{'name': 'Eins', 'text': '', 'zeilen': [
        _zeile(11, 'neu', boese, bilanz=_bilanz(boese, ticket + '11#issuecomment-1')),
        _zeile(12, 'neu', 'fremde Herkunft', bilanz=_bilanz('b', 'https://example.invalid/z')),
        _zeile(13, 'offen', 'ohne Bilanz', '–')]}]},
        20: {'fehler': '20.md: erfundener Lesefehler'}}
    _einsetzen(monkeypatch, seiten)
    offen, unter = b._familie({10: [11, 12, 13], 20: [21]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))
    blatt.locator('#ls-k-10 .titelz').click()
    zeile = blatt.locator('#ls-a-11')
    zeile.wait_for()
    assert zeile.get_attribute('aria-expanded') == 'false' and '▸' in zeile.inner_text()
    assert '▸' not in blatt.locator('#ls-a-13').inner_text()
    assert blatt.locator('#ls-a-13').get_attribute('tabindex') is None

    zeile.locator('td').nth(2).click()
    bilanz = blatt.locator('#ls-b-11')
    bilanz.wait_for()
    assert boese.strip() in bilanz.inner_text() and 'Erfundene Überschrift' in bilanz.inner_text()
    assert bilanz.locator('a').evaluate_all('l => l.map(e => e.href)') == [ticket + '11#issuecomment-1']
    assert blatt.locator('#leitstand script, #leitstand img, #leitstand a[href*="example"]').count() == 0
    assert blatt.evaluate('window.__boese') is None

    blatt.locator('#ls-a-12').focus()
    blatt.keyboard.press('Enter')
    assert blatt.locator('#ls-b-12').count() == 1
    assert blatt.locator('#ls-b-12 a').count() == 0, 'fremder Herkunfts-Link ist verlinkt'
    b._takt(blatt)
    assert bilanz.is_visible() and blatt.locator('#ls-b-12').is_visible(), 'Bilanz nach dem Auffrischen zu'
    zeile.focus()
    blatt.keyboard.press('Enter')
    assert bilanz.count() == 0

    blatt.locator('#ls-zurueck').click()
    blatt.locator('#ls-k-20 .titelz').click()
    detail = blatt.locator('#ls-detail[data-nr="20"]')
    detail.wait_for()
    assert '20.md: erfundener Lesefehler' in detail.locator('.abnahme').inner_text()
    assert detail.locator('.abnahme a').get_attribute('href').endswith('/blob/abnahme/20.md')
    assert detail.locator('td.um').count() == 1 and detail.locator('tr[id^="ls-a-"]').count() == 0


def test_esc_in_suche_leert_nur_die_suche(seite, blatt, monkeypatch):
    _einsetzen(monkeypatch, {10: {'kopf': '', 'bereiche': [{'name': 'Eins', 'text': '', 'zeilen': [
        _zeile(11, 'neu', 'Lampe brennt'), _zeile(12, 'offen', 'Kompass fehlt')]}]}})
    offen, unter = b._familie({10: [11, 12]})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10))))
    blatt.locator('#ls-k-10').focus()
    blatt.keyboard.press('Enter')
    detail = blatt.locator('#ls-detail[data-nr="10"]')
    detail.wait_for()
    assert detail.evaluate('e => e === document.activeElement')

    suche = blatt.locator('#ls-ab-suche')
    suche.fill('kompass')
    assert _zeilen(blatt) == [12]
    # Während einer Zeichen-Eingabe (IME) gehört Esc der Eingabe.
    suche.evaluate("e => e.dispatchEvent(new KeyboardEvent('keydown', "
                   "{key: 'Escape', isComposing: true, bubbles: true}))")
    assert detail.count() == 1 and suche.input_value() == 'kompass'
    suche.press('Escape')
    assert detail.count() == 1, 'Esc im Suchfeld schließt das Detail'
    assert suche.input_value() == '' and _zeilen(blatt) == [11, 12]
    assert _fokus(blatt) == 'ls-ab-suche' and blatt.evaluate('history.state.ls.offen') == 10
    # Kein Rahmen um die ganze Ansicht, wenn das Skript ihr den Fokus gibt; Knöpfe behalten ihren.
    rahmen = 'e => { e.focus(); return getComputedStyle(e).outlineStyle; }'
    assert detail.evaluate(rahmen) == 'none'
    assert blatt.locator('#ls-zurueck').evaluate(rahmen) == 'solid'
    suche.focus()
    suche.press('Escape')
    detail.wait_for(state='detached')
    blatt.wait_for_function('history.state.ls.offen === null')


def test_vorwaerts_zeigt_den_anfang(seite, blatt):
    offen, unter = b._familie({10: list(range(100, 140)), 20: list(range(200, 240)),
                              **{nr: [nr + 1] for nr in range(30, 90, 10)}})
    offen[10]['blockiert_von'] = [20]
    blatt.set_viewport_size({'width': 1440, 'height': 400})
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))

    def steht(nr, lage):
        if nr is None:
            blatt.locator('#ls-detail').wait_for(state='detached')
        else:
            blatt.locator(f'#ls-detail[data-nr="{nr}"]').wait_for(timeout=5000)
        assert blatt.evaluate('window.scrollY') == lage, (nr, blatt.evaluate('window.scrollY'))

    def scrollen(lage):
        blatt.evaluate("y => window.scrollTo({top: y, behavior: 'instant'})", lage)
        assert blatt.evaluate('window.scrollY') == lage, 'Seite ist für den Test zu kurz'

    blatt.locator('#ls-k-10').dispatch_event('click')
    steht(10, 0)
    blatt.go_back()
    steht(None, 0)
    scrollen(200)
    blatt.go_forward()
    steht(10, 0)
    blatt.locator('#ls-detail [data-ls="verbindung"][data-nr="20"]').dispatch_event('click')
    steht(20, 0)
    scrollen(300)
    blatt.go_back()
    steht(10, 0)
    scrollen(250)
    blatt.go_forward()
    steht(20, 0)
    blatt.go_back()
    steht(10, 0)
    blatt.go_back()
    steht(None, 200)

    # Das Auffrischen behält die Leseposition im Detail.
    blatt.go_forward()
    steht(10, 0)
    scrollen(250)
    b._takt(blatt)
    blatt.wait_for_function('window.scrollY === 250')


def test_schnell_zurueck_bleibt_im_tritt(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21], 30: [31]})
    offen[10]['blockiert_von'] = [20]
    offen[20]['blockiert_von'] = [30]
    b._oeffnen(seite, blatt, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20), Gamma=(20, 30))))
    blatt.evaluate("addEventListener('popstate', () => { window.__schritte = (window.__schritte || 0) + 1; })")
    knopf = '#ls-detail [data-ls="verbindung"][data-nr="{}"]'

    def kette():
        blatt.locator('#ls-k-10').dispatch_event('click')
        for nr in (20, 30):
            blatt.locator(knopf.format(nr)).click()
        blatt.locator('#ls-detail[data-nr="30"]').wait_for()

    def bedienen(*folge):
        """Alle Eingaben in einem Zug: kein Verlaufs-Ereignis kommt dazwischen."""
        blatt.evaluate("""folge => {
          window.__schritte = 0;
          for (const was of folge) {
            if (was === 'esc') document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
            else document.querySelector(was).click();
          }
        }""", list(folge))

    def steht(schritte, nr, pfad):
        # Nach allen Verlaufs-Ereignissen müssen Ansicht und Eintrag dasselbe sagen.
        blatt.wait_for_function('n => window.__schritte === n', arg=schritte)
        gezeigt = blatt.evaluate("Number(document.getElementById('ls-detail')?.dataset.nr) || null")
        assert (gezeigt, blatt.evaluate('history.state.ls')) == (nr, {'offen': nr, 'pfad': pfad})

    def zur_uebersicht():
        while blatt.locator('#ls-detail').count():
            tiefe = blatt.evaluate('history.state.ls.pfad.length')
            blatt.keyboard.press('Escape')
            blatt.wait_for_function('t => history.state.ls.offen === null || history.state.ls.pfad.length < t', arg=tiefe)

    kette()
    bedienen('esc', 'esc')
    steht(2, 10, [])
    zur_uebersicht()

    # Öffnen direkt nach Esc: die Eingabe geht nicht verloren.
    kette()
    bedienen('esc', knopf.format(30))
    steht(1, 30, [10, 20])
    zur_uebersicht()

    # Öffnen und Zurück, während der erste Schritt noch aussteht.
    blatt.locator('#ls-k-10').dispatch_event('click')
    blatt.locator('#ls-detail[data-nr="10"]').wait_for()
    bedienen('esc', '#ls-k-20', 'esc')
    steht(2, None, [])
    assert blatt.url.endswith('/leitstand')


def test_browser_zurueck_und_vorwaerts(seite, blatt):
    offen, unter = b._familie({10: [11], 20: [21]})
    offen[10]['blockiert_von'] = [20]
    b._ausgeliefert(seite, b._stand(seite, offen, unter, b._datei(Alpha=(80, 10), Beta=(40, 20))))
    blatt.goto(seite.url + '/uebersicht')
    blatt.goto(seite.url + '/leitstand')
    b._bereit(blatt)

    def steht(nr):
        if nr is None:
            blatt.locator('#ls-k-10').wait_for(timeout=5000)
            assert blatt.locator('#ls-detail').count() == 0 and blatt.locator('#ls-mix').is_visible()
        else:
            blatt.locator(f'#ls-detail[data-nr="{nr}"]').wait_for(timeout=5000)
        assert blatt.url.endswith('/leitstand'), blatt.url

    blatt.locator('#ls-k-10 .titelz').click()
    blatt.locator('#ls-detail [data-ls="verbindung"][data-nr="20"]').click()
    steht(20)
    for schritt, nr in ((blatt.go_back, 10), (blatt.go_back, None), (blatt.go_forward, 10),
                        (blatt.go_forward, 20)):
        schritt()
        steht(nr)

    # Nach dem Neuladen gilt derselbe Verlauf; Esc und „zurück“ gehen ihn wie der Browser-Knopf.
    blatt.reload()
    b._bereit(blatt)
    steht(20)
    blatt.keyboard.press('Escape')
    steht(10)
    blatt.wait_for_function('history.state.ls.offen === 10')
    blatt.locator('#ls-zurueck').click()
    steht(None)
    blatt.wait_for_function('history.state.ls.offen === null')
    blatt.go_forward()
    steht(10)
    blatt.go_back()
    steht(None)
    blatt.go_back()
    blatt.wait_for_url('**/uebersicht')

    # Frischer Besuch mit gemerkter offener Initiative: „zurück“ bleibt auf der Seite.
    blatt.goto(seite.url + '/leitstand')
    b._bereit(blatt)
    blatt.locator('#ls-k-20 .titelz').click()
    blatt.goto(seite.url + '/uebersicht')
    blatt.goto(seite.url + '/leitstand')
    b._bereit(blatt)
    steht(20)
    blatt.locator('#ls-zurueck').click()
    steht(None)
