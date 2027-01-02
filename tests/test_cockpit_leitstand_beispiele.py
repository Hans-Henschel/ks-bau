"""SYS-COCKPIT-01 W18 E2: Beispiele 1 bis 5 der Leitstand-Seite, echte Glance und Edge, erfundene Daten.

Die Zahlen entstehen durch `cockpit_leitstand.bauen()`. Benutzt werden nur die Merkmale des Seiten-Vertrags
(`#leitstand[data-bereit]`, `article[data-nr]`, Regler, Suchwort, `#ls-*`, `data-tag`, `data-woche`).
Eine Initiative wird per Klick auf ihre Karte geöffnet. Damit ein neuer Stand sicher aus dem Glance-Zwischenspeicher
heraus ist, wird er an einem Hinweistext in `daten` erkannt (Plan W18: `daten` steht als Text in der Seite).
Fängt: Verhalten der Seite. Fängt nicht: echte GitHub-Daten, Aussehen (Praxis-Abnahme E3).
"""
import html
import itertools
import os
import re
import urllib.error
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace

import cockpit_erzeuger as ce
import cockpit_leitstand as cl
import pytest
import test_cockpit_seite as bestand
from _cockpit_probe import probedaten

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Regler, Merken und Auffrischung laufen nur in echter Glance-Ausgabe im Browser.',
    zustaendig='Ticket #6288 / SYS-COCKPIT-01 W18 E2',
)

# Der vorhandene Takt der Seite ist 5 min (NEULADEN_MS in cockpit.js); eine Sekunde darüber.
TAKT = '05:01'
_STAND = itertools.count(1)


# ---------------------------------------------------------------- erfundene Rohdaten

def _heute():
    return datetime.now(cl.ZONE).date()


def _mittag(tage_zurueck=0):
    zeit = datetime.combine(_heute() - timedelta(days=tage_zurueck), time(12), cl.ZONE)
    return zeit.astimezone(timezone.utc).isoformat()


def _ticket(nr, eltern=None, kinder=0, titel=None, geaendert=20):
    return {'id': f'I{nr}', 'nr': nr, 'titel': titel or f'Vorhaben {nr}', 'text': '', 'angelegt': _mittag(30),
            'geaendert': _mittag(geaendert), 'eltern': eltern, 'kinder': kinder, 'marken': [],
            'blockiert_von': []}


def _familie(wurzeln):
    """{Initiative: [direkte Unter-Tickets]} -> (offene Tickets, Unter-Listen wie aus GraphQL)."""
    offen, unter = {}, {}
    for wurzel, kinder in wurzeln.items():
        offen[wurzel] = _ticket(wurzel, kinder=len(kinder))
        offen.update({k: _ticket(k, eltern=wurzel) for k in kinder})
        unter[wurzel] = [{'number': k, 'title': f'Teil {k}', 'state': 'OPEN', 'closedAt': None} for k in kinder]
    return offen, unter


def _pr(nr, ticket, tage_zurueck=0):
    zeit = _mittag(tage_zurueck)
    return {'number': nr, 'headRefName': f'ticket/{ticket}-probe', 'mergedAt': zeit, 'updatedAt': zeit}


def _datei(**gewichte):
    """`Name=(Gewicht, Initiative)` je Schwerpunkt."""
    return {'schema': 1, 'delegator': 1, 'bereiche': {}, 'ausblenden': [], 'zusaetzlich': [],
            'schwerpunkte': [{'name': n, 'gewicht': g, 'direkt': [nr], 'rand': []}
                             for n, (g, nr) in gewichte.items()]}


# ---------------------------------------------------------------- Seite

@pytest.fixture(scope='module')
def seite(tmp_path_factory):
    """Ein Glance- und ein Edge-Prozess für alle Beispiele; jedes Beispiel bekommt frische Browser-Speicher."""
    from playwright.sync_api import sync_playwright
    with bestand.glance_starten(tmp_path_factory.mktemp('ls-beispiele'), True) as (url, ziel), \
            sync_playwright() as pw:
        programm = os.environ.get('KS_COCKPIT_BROWSER')
        wahl = {'executable_path': programm} if programm else {'channel': 'msedge'}
        with pw.chromium.launch(headless=True, **wahl) as edge:
            yield SimpleNamespace(url=url, ziel=ziel, edge=edge)


@pytest.fixture
def blatt(seite):
    kontext = seite.edge.new_context(viewport={'width': 1440, 'height': 900})
    blatt = kontext.new_page()
    blatt.clock.install()
    fehler = []
    blatt.on('pageerror', lambda e: fehler.append(str(e)))
    yield blatt
    kontext.close()
    assert not fehler, f'Skript-Fehler auf der Seite: {fehler}'


def _huelle(seite, quelle, daten):
    jetzt = datetime.now(timezone.utc).isoformat()
    ce.schema_pruefen(quelle, daten)
    ce.json_schreiben(seite.ziel / 'assets/daten' / f'{quelle}.json', {
        'schema': 1, 'quelle': quelle, 'erzeugt_um': jetzt, 'versuch_um': jetzt, 'zustand': 'ok',
        'fehler': None, 'dauer_s': 0.1, 'daten': daten})
    return jetzt


def _stand(seite, offen, unter, datei, *, prs=(), wartet=None, datei_fehler=None):
    """Einen Sammler-Stand schreiben: `leitstand` aus `bauen()`, dazu die Wartende-Hülle desselben Laufs."""
    wartet = wartet or {}
    daten = cl.bauen(offen, {}, unter, list(prs), datei, (wartet, None), _heute())
    marke = f'Probe-Stand-{next(_STAND)}'
    daten['datei'] = {'fehler': datei_fehler, 'hinweise': [marke]}
    wartende = probedaten()['wartende']
    muster = wartende['eintraege'][0]
    wartende.update(anzahl=len(wartet), eintraege=[
        dict(muster, nr=nr, frage_echt='Erfundene Frage' if art == 'frage' else None)
        for nr, art in sorted(wartet.items())])
    zeit = _huelle(seite, 'wartende', wartende)
    _huelle(seite, 'leitstand', daten)
    return SimpleNamespace(marke=marke, wartende_zeit=zeit)


def _vorhanden(seite):
    try:
        bestand.http(seite.url + '/leitstand')
    except urllib.error.HTTPError as exc:
        pytest.fail(f'Seite /leitstand fehlt (HTTP {exc.code})')


def _ausgeliefert(seite, stand):
    _vorhanden(seite)
    bestand.warte_auf(lambda: stand.marke in bestand.http(seite.url + '/api/pages/leitstand/content/'),
                      'Glance liefert den neuen Leitstand-Stand nicht aus')


def _bereit(blatt):
    blatt.locator('#leitstand[data-bereit="1"]').wait_for()


def _oeffnen(seite, blatt, stand):
    _ausgeliefert(seite, stand)
    blatt.goto(seite.url + '/leitstand')
    _bereit(blatt)


def _takt(blatt):
    """Auffrischung über den vorhandenen Weg der Seite: Takt vorspulen und das neue Laden abwarten."""
    blatt.evaluate('window.__vorher = true')
    blatt.clock.fast_forward(TAKT)
    blatt.wait_for_function(
        """() => !window.__vorher && !!document.querySelector('#leitstand[data-bereit="1"]')""")


def _karten(blatt):
    return [int(k.get_attribute('data-nr')) for k in blatt.locator('#leitstand article[data-nr]').all()]


def _regler(blatt, name):
    return blatt.locator(f'#leitstand input[type=range][data-regler="{name}"]')


# ---------------------------------------------------------------- Beispiele

def test_beispiel_1_wartet_geteilt(seite, blatt):
    offen, unter = _familie({10: [11, 12, 13], 20: [21]})
    offen.update({nr: _ticket(nr) for nr in (90, 91)})
    wartet = {11: 'frage', 12: 'frage', 13: 'marke', 21: 'frage', 90: 'frage', 91: 'marke'}
    stand = _stand(seite, offen, unter, _datei(Alpha=(80, 10), Beta=(20, 20)), wartet=wartet)

    bestand.warte_auf(lambda: stand.wartende_zeit in html.unescape(bestand.http(seite.url + '/api/pages/uebersicht/content/')),
                      'Startseite zeigt den neuen Wartende-Stand nicht')
    blatt.goto(seite.url + '/uebersicht')
    zahl = blatt.locator('#p-w_kpi b.big')
    zahl.wait_for()
    startseite = int(zahl.inner_text())

    _oeffnen(seite, blatt, stand)
    frage, marke = blatt.locator('#ls-k-10 [data-wf]'), blatt.locator('#ls-k-10 [data-wm]')
    for feld, wert, attribut, wort in ((frage, 2, 'data-wf', 'Frage offen'), (marke, 1, 'data-wm', 'nur Marke')):
        assert feld.count() == 1 and feld.is_visible()
        assert feld.get_attribute(attribut) == str(wert)
        text = feld.inner_text()
        assert wort in text and re.findall(r'\d+', text) == [str(wert)], text
    assert blatt.locator('#ls-k-20 [data-wf="1"]').count() == 1
    assert blatt.locator('#ls-k-20 [data-wm]').count() == 0, 'bei 0 darf keine Marke stehen'

    assert sorted(_karten(blatt)) == [10, 20]
    teile = sum(int(feld.get_attribute(attribut))
                for attribut in ('data-wf', 'data-wm')
                for feld in blatt.locator(f'#leitstand article[data-nr] [{attribut}]').all())
    aussen = [int(blatt.locator(f'#leitstand [{a}]').get_attribute(a))
              for a in ('data-aussen-frage', 'data-aussen-marke')]
    assert aussen == [1, 1]
    summe = int(blatt.locator('#leitstand [data-wartet-summe]').get_attribute('data-wartet-summe'))
    assert teile + sum(aussen) == summe == startseite == 6


def test_beispiel_2_auffrischen_behaelt_zustand(seite, blatt):
    offen, unter = _familie({10: [11], 20: [21], 30: [31]})
    offen[20]['titel'] = 'Kompass bauen'
    stand = _stand(seite, offen, unter, _datei(Alpha=(80, 10), Beta=(40, 20)))
    _oeffnen(seite, blatt, stand)

    _regler(blatt, 'Alpha').fill('35')
    blatt.locator('#ls-suchwort').fill('Kompass')
    blatt.locator('#ls-dazu').click()
    frei = blatt.locator('#leitstand [data-regler-frei="Kompass"]')
    frei.wait_for()
    blatt.locator('#ls-suchwort').fill('halb getippt')
    rest = blatt.locator('details#ls-rest')
    rest.locator('summary').first.click()
    assert rest.evaluate('d => d.open')

    detail = blatt.locator('#ls-detail[data-nr="10"]')

    def initiative_oeffnen():
        blatt.locator('#ls-k-10').dispatch_event('click')
        detail.wait_for()

    initiative_oeffnen()
    for weg, auffrischen in (('Takt', lambda: _takt(blatt)),
                             ('Neuladen', lambda: (blatt.reload(), _bereit(blatt)))):
        auffrischen()
        assert detail.is_visible(), f'{weg}: geöffnete Initiative ist zu'
        blatt.locator('#ls-zurueck').click()
        detail.wait_for(state='hidden')
        assert _regler(blatt, 'Alpha').input_value() == '35', f'{weg}: Regler zurückgesprungen'
        assert _regler(blatt, 'Beta').input_value() == '40', weg
        assert frei.count() == 1, f'{weg}: Suchwort verloren'
        assert blatt.locator('#ls-suchwort').input_value() == 'halb getippt', f'{weg}: Eingabetext verloren'
        assert rest.evaluate('d => d.open'), f'{weg}: Aufgeklapptes ist zu'
        initiative_oeffnen()


def test_beispiel_3_gewicht_aus_datei(seite, blatt):
    offen, unter = _familie({10: [11], 20: [21]})
    prs = [_pr(1, 11)]
    _oeffnen(seite, blatt, _stand(seite, offen, unter, _datei(Alpha=(80, 10), Beta=(20, 20)), prs=prs))
    assert _karten(blatt) == [10, 20]
    # Ein eigener Merker liegt jetzt im Browser; er darf die neuen Vorgaben nicht überdecken.
    _regler(blatt, 'Alpha').fill('70')
    assert _karten(blatt) == [10, 20]

    neu = _stand(seite, offen, unter, _datei(Alpha=(10, 10), Beta=(90, 20)), prs=prs)
    _ausgeliefert(seite, neu)
    _takt(blatt)
    assert _karten(blatt) == [20, 10]
    assert [_regler(blatt, n).input_value() for n in ('Alpha', 'Beta')] == ['10', '90']


def test_beispiel_4_datei_kaputt(seite, blatt):
    offen, unter = _familie({10: [11], 20: [21, 22]})
    # Initiative 20 führt bei jedem Maß für Bewegung: geschlossen, geändert, gelandet.
    for kind in unter[20]:
        kind.update(state='CLOSED', closedAt=_mittag(1))
        del offen[kind['number']]
    offen[20]['geaendert'] = _mittag(0)
    prs = [_pr(1, 20)]
    _oeffnen(seite, blatt, _stand(seite, offen, unter, _datei(Alpha=(90, 10), Beta=(10, 20)), prs=prs))
    assert _karten(blatt) == [10, 20]
    assert blatt.locator('#ls-datei-fehler').count() == 0
    _regler(blatt, 'Alpha').fill('100')

    with pytest.raises(ValueError) as kaputt:
        cl.datei_pruefen('{"schema": 1,')
    fehler = f'{cl.DATEI}: {kaputt.value}'
    neu = _stand(seite, offen, unter, None, prs=prs, datei_fehler=fehler)
    _ausgeliefert(seite, neu)
    _takt(blatt)
    hinweis = blatt.locator('#ls-datei-fehler')
    assert hinweis.is_visible() and fehler in hinweis.inner_text()
    assert _karten(blatt) == [20, 10]
    assert blatt.locator('#leitstand input[type=range][data-regler]').count() == 0


def test_beispiel_5_tagesfeld(seite, blatt):
    offen, unter = _familie({10: [11]})
    offen[12] = _ticket(12, eltern=11)
    datei = _datei(Alpha=(80, 10))
    vorher = [_pr(1, 11)]
    tag = blatt.locator(f'#ls-k-10 [data-tag="{_heute().isoformat()}"]')
    woche = blatt.locator(f'#ls-k-10 [data-woche="{(_heute() - timedelta(days=6)).isoformat()}"]')
    _oeffnen(seite, blatt, _stand(seite, offen, unter, datei, prs=vorher))
    assert (tag.inner_text().strip(), woche.get_attribute('data-n')) == ('1', '1')

    neu = _stand(seite, offen, unter, datei, prs=vorher + [_pr(2, 12), _pr(3, 12)])
    _ausgeliefert(seite, neu)
    _takt(blatt)
    assert (tag.inner_text().strip(), woche.get_attribute('data-n')) == ('2', '2')
