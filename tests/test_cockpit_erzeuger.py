"""E2: echte Dateihüllen und echte isolierte Python-Attrappen, niemals Netz/gh."""
import hashlib
import json
import shutil
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import cockpit_erzeuger as ce
import pytest
import start_hilfe
from fenster_pruefung import pruefe_quelle
from test_cockpit_realkosten_quelle import daten as daten
from test_cockpit_abo_dienst import welt as w16_welt

__all__ = ['daten', 'w16_welt']

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Prozess-Isolation, OS-Dateisperre und Freigabe bei Prozessende brauchen echte Kindprozesse",
    zustaendig="SYS-COCKPIT-01 / Ticket 2818")

ZEIT = "2026-11-29T12:00:00+01:00"


def test_w16_preishinweis_nur_bei_neuem_preis(w16_welt, monkeypatch):
    # Nachbar: test_w16_alter_lauf_schreibt_neuen_preisteil; hier KEINE Aenderung.
    import cockpit_realkosten_quelle as rq
    h = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    rq.preisteil_einsetzen(h['daten'], rq.preisteil(), nachrechnen=False)
    ce.json_schreiben(w16_welt.pfad, h)
    monkeypatch.setattr(ce, 'quellprozess', lambda b, **kw: subprocess.CompletedProcess(b, 1))
    aus = ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel)
    assert aus['zustand'] == 'ausgefallen'
    assert rq.PREIS_WARNUNG not in aus['daten']['kacheln']['rk_bringt']['pillen']
    # Ein bereits ausstehender Preis darf durch einen Ausfall nicht verschwinden.
    rq.preisteil_einsetzen(h['daten'], rq.preisteil(), nachrechnen=True)
    ce.json_schreiben(w16_welt.pfad, h)
    aus = ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel)
    assert rq.PREIS_WARNUNG in aus['daten']['kacheln']['rk_bringt']['pillen']


def test_w16_fehler_im_preisteil_nur_diese_quelle(w16_welt, monkeypatch):
    # Nachbar: test_w16_alter_lauf_schreibt_neuen_preisteil; Fehler beim Einsetzen.
    import ablage_zustand as az
    import cockpit_realkosten as rk
    import cockpit_realkosten_quelle as rq
    vorher = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-12-21', '25'])[0] == 0
    def alte_kennung(d):
        d['journal'][-1]['zeit'] = 'alt-1'
        return d
    assert az.aendere(rk.ABLAGE_NAME, alte_kennung, lambda t: pytest.fail(t))
    def prozess(b, **kw):
        if b == ['Preisteil']:
            kw['stdout'].write(json.dumps(vorher['daten']).encode())
        else:
            kw['stdout'].write(json.dumps({'offen': 0, 'liste': []}).encode())
        return subprocess.CompletedProcess(b, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    # Echter Sammler-Gesamteinstieg muss auch nach dem Preisteilfehler Index schreiben.
    ce.sammeln(w16_welt.ziel, {'realkosten': ['Preisteil']})
    h = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert h['zustand'] == 'ausgefallen'
    assert h['daten'] == vorher['daten']
    assert (w16_welt.ziel / 'assets/daten/index.json').is_file()
    assert rq.preisteil()['stand'] == 'alt-1'
QUELLE = Path(__file__).resolve().parents[1] / "scripts" / "cockpit_quellen.py"


@pytest.mark.parametrize('stoerung', ['import', 'erster_preisteil', 'sperre'])
def test_w16_preisschritt_kippt_nur_realkosten(w16_welt, monkeypatch, stoerung):
    # Nachbar: test_w16_fehler_im_preisteil_nur_diese_quelle trifft nur den zweiten Preisteil.
    import cockpit_realkosten_quelle as rq
    vorher = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    def prozess(b, **kw):
        d = vorher['daten'] if b == ['Preisteil'] else {'anzahl': 0, 'aelteste_tage': None, 'eintraege': []}
        kw['stdout'].write(json.dumps(d).encode())
        return subprocess.CompletedProcess(b, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    if stoerung == 'import':
        monkeypatch.setitem(sys.modules, 'cockpit_realkosten_quelle', None)
    elif stoerung == 'erster_preisteil':
        def kaputt(**kw):
            raise OSError('erfunden: Liste gesperrt')
        monkeypatch.setattr(rq, 'preisteil', kaputt)
    else:
        (w16_welt.ziel / 'realkosten.lock').mkdir()  # Sperrdatei laesst sich nicht oeffnen.
    index = ce.sammeln(w16_welt.ziel, {'realkosten': ['Preisteil'], 'wartende': ['Test-Quelle']})
    assert (w16_welt.ziel / 'assets/daten/index.json').is_file()
    h = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    andere = json.loads((w16_welt.ziel / 'assets/daten/wartende.json').read_text(encoding='utf-8'))
    assert andere['zustand'] == 'ok'
    if stoerung == 'sperre':
        assert h == vorher, 'ohne Sperre wird nichts geschrieben'
        assert list(index['schreibfehler']) == ['realkosten']
    else:
        assert h['zustand'] == 'ausgefallen' and h['daten'] == vorher['daten']


@pytest.mark.parametrize('wert', ['', 'falsch', '0', '65536'])
def test_w16_abo_port_ungueltig_legt_sammler_nicht_lahm(tmp_path, monkeypatch, wert):
    # Nachbar: test_w16_platzhalter_fuer_eingabe; neu: Fehler bleibt seitenlokal.
    import socket
    vorlagen = tmp_path / 'vorlagen'
    (vorlagen / 'assets').mkdir(parents=True)
    (vorlagen / 'glance.yml').write_text('abo: @@ABO_PORT@@\n', encoding='utf-8')
    monkeypatch.setenv('KS_ABO_PORT', wert)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        fehler = ce.vorlagen_kopieren(tmp_path / 'aus', vorlagen, port)
    assert bool(fehler) is bool(wert)
    if wert:
        assert 'seiten/glance/glance.yml' in fehler
    else:
        assert '@@' not in (tmp_path / 'aus/glance/glance.yml').read_text()
    # Der Sammler laeuft mit dem Seitenfehler weiter, keine Quelle faellt aus.
    aufrufe = []
    def quelle(q, b, z, **kw):
        aufrufe.append(q)
        return {'quelle': q, 'zustand': 'ok', 'erzeugt_um': ZEIT, 'versuch_um': ZEIT,
                'dauer_s': 0, 'fehler': None, 'daten': {}}
    monkeypatch.setattr(ce, 'sammeln_quelle', quelle)
    ce.sammeln(tmp_path / 'aus', {'wartende': ['test']}, schreibfehler=fehler)
    assert aufrufe == ['wartende']


@pytest.mark.parametrize('modus', ['ok', 'exit', 'liste_unlesbar', 'hand'])
def test_w16_alter_lauf_schreibt_neuen_preisteil(w16_welt, monkeypatch, modus):
    # Nachbar: test_w16_sammler_und_dienst_gleichzeitig prueft den Endpreis,
    # nicht den Hinweis auf einen noch mit altem Preis berechneten Ertrag.
    from concurrent.futures import ThreadPoolExecutor
    import cockpit_abo_dienst as ad
    import cockpit_realkosten as rk
    import cockpit_realkosten_quelle as rq
    from test_cockpit_claude_verbrauch import JETZT
    gelesen, frei = threading.Event(), threading.Event()
    folgelauf = False
    def prozess(befehl, **kw):
        d = rq.lesen(jetzt=JETZT)
        gelesen.set()
        assert frei.wait(10), 'Quelle nicht freigegeben'
        kw['stdout'].write(json.dumps(d).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 1 if modus == 'exit' and not folgelauf else 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(ce.sammeln_quelle, 'realkosten', ['Test-Quelle'], w16_welt.ziel)
        try:
            assert gelesen.wait(10)
            if modus == 'hand':
                # Auch ein legitimer externer Listen-Schreiber ohne Journal
                # darf nicht allein wegen stand=None als unveraendert gelten.
                import ablage_zustand as az
                def hand(d):
                    d['abos'][0]['betrag'] = 35
                    return d
                assert az.aendere(rk.ABLAGE_NAME, hand, lambda t: pytest.fail(t))
            else:
                assert rk.ausfuehren(['aufladung', 'Command Code', JETZT.date().isoformat(), '25'])[0] == 0
            gueltige_liste = w16_welt.liste.read_bytes()
            if modus == 'liste_unlesbar':
                w16_welt.liste.write_bytes(b'{kaputt')
        finally:
            frei.set()
        h = job.result(10)
    d = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))['daten']
    assert h['zustand'] == ('ausgefallen' if modus == 'exit' else 'ok') and h['daten'] == d
    if modus == 'liste_unlesbar':
        assert d['preisliste'] == rq.preisteil(jetzt=JETZT)
        assert d['preisliste']['kosten'] is None
        assert d['kacheln']['rk_zahlt']['text'] == 'noch nicht belastbar'
        assert d['kacheln']['rk_zahlt']['grund'] == 'Quelle nicht lesbar: Preisliste'
        assert d['verhaeltnisse'] == {} and d['annahme'] is None
        bringt = dict(d['kacheln']['rk_bringt'])
        bringt['pillen'] = [p for p in bringt['pillen'] if p != ad.PREIS_WARNUNG]
        bringt['detail'] = {**bringt['detail'], 'hinweise': [p for p in bringt['detail']['hinweise'] if p != ad.PREIS_WARNUNG]}
        assert bringt == rq.kacheln(d, jetzt=JETZT)['rk_bringt']
        w16_welt.liste.write_bytes(gueltige_liste)
    else:
        assert d['preisliste']['kosten']['bekannt_eur'] == 42
        assert d['kacheln']['rk_zahlt']['text'] == '42 €'
    assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['pillen']
    assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['detail']['hinweise']
    # Ein weiterer unveraenderter Lauf rechnet wirklich neu und entfernt ihn.
    folgelauf = True
    ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel)
    d = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))['daten']
    assert ad.PREIS_WARNUNG not in d['kacheln']['rk_bringt']['pillen']
    assert ad.PREIS_WARNUNG not in d['kacheln']['rk_bringt']['detail']['hinweise']


def test_w16_sperre_nur_beim_schreiben(w16_welt, monkeypatch):
    # Nachbar: test_e3_sperre_belegt_ohne_warten prueft nur die OS-Sperre.
    # Neu: freier Zugriff im Quellprozess, gesperrter Zugriff beim Austausch.
    import cockpit_realkosten_quelle as rq
    from test_cockpit_claude_verbrauch import JETZT
    phasen = []
    def prozess(befehl, **kw):
        with ce.lauf_sperre(w16_welt.ziel, 'realkosten.lock', warten=False):
            phasen.append('Quelle frei')
        kw['stdout'].write(json.dumps(rq.lesen(jetzt=JETZT)).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    echt = ce.json_schreiben
    def schreiben(pfad, h):
        with pytest.raises(BlockingIOError), ce.lauf_sperre(w16_welt.ziel, 'realkosten.lock', warten=False):
            pass
        phasen.append('Austausch gesperrt')
        return echt(pfad, h)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    monkeypatch.setattr(ce, 'json_schreiben', schreiben)
    h = ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel)
    assert h['zustand'] == 'ok'
    assert phasen == ['Quelle frei', 'Austausch gesperrt']


def test_w16_sammler_und_dienst_gleichzeitig(w16_welt, monkeypatch):
    # Altes Soll: Lesen bis Quellenende gesperrt, danach Preis-Nachzug.
    # Neues Soll (Router E8c-2): Quelle frei, sofort neue Datei und am Ende
    # Zusammenfuehren unter kurzer Sperre. Kein Schlafen.
    from concurrent.futures import ThreadPoolExecutor
    import cockpit_realkosten as rk
    import cockpit_realkosten_quelle as rq
    from test_cockpit_abo_dienst import anfrage, zahlung
    from test_cockpit_claude_verbrauch import JETZT
    gelesen, frei, gespeichert = threading.Event(), threading.Event(), threading.Event()
    echt = rk.ausfuehren
    def schreiben(*a, **k):
        ergebnis = echt(*a, **k)
        gespeichert.set()
        return ergebnis
    monkeypatch.setattr(rk, 'ausfuehren', schreiben)
    def prozess(befehl, **kw):
        d = rq.lesen(jetzt=JETZT)
        gelesen.set()
        assert frei.wait(10), 'Sammler nicht freigegeben'
        kw['stdout'].write(json.dumps(d).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    with ThreadPoolExecutor(max_workers=2) as pool:
        sammler = pool.submit(ce.sammeln_quelle, 'realkosten', ['Test-Quelle'], w16_welt.ziel)
        eingabe = None
        try:
            assert gelesen.wait(10)
            eingabe = pool.submit(anfrage, w16_welt, 'POST', '/eingabe', daten=zahlung())
            assert gespeichert.wait(10)
            antwort = eingabe.result(10)
            assert antwort[2]['art'] == 'gespeichert'
            assert antwort[2]['stand']['summe'] == 42
            d = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))['daten']
            assert d['preisliste']['kosten']['bekannt_eur'] == 42
            assert d['kacheln']['rk_zahlt']['text'] == '42 €'
            assert not sammler.done()
        finally:
            frei.set()
        assert sammler.result(10)['zustand'] == 'ok'
        assert eingabe.result(10)[2]['art'] == 'gespeichert'
    # Auch der zuletzt schreibende alte Quellenlauf behaelt den neuen Preis.
    w16_welt.dienst.nachzug.schliessen()
    d = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))['daten']
    assert d['preisliste']['kosten']['bekannt_eur'] == 42
    assert d['kacheln']['rk_zahlt']['text'] == '42 €'


def test_w16_platzhalter_fuer_eingabe(tmp_path, monkeypatch):
    # Nachbar: test_vorlagen_*; neu: optionale neue Assets, laute fehlende
    # referenzierte Datei und KS_ABO_PORT. Kein Glance/Browser erforderlich.
    import socket
    vorlagen = tmp_path / 'vorlagen'
    assets = vorlagen / 'assets'
    assets.mkdir(parents=True)
    ziel = tmp_path / 'ausgabe'
    config = vorlagen / 'glance.yml'
    config.write_text('port: @@PORT@@\nabo: @@ABO_PORT@@\n', encoding='utf-8')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        monkeypatch.setenv('KS_ABO_PORT', str(port))
        assert ce.vorlagen_kopieren(ziel, vorlagen, port) == {}
        assert 'abo: ' + str(port) in (ziel / 'glance/glance.yml').read_text()
        for name, marker in [('abo_eingabe.js', '@@ABO_JS_V@@'), ('abo_eingabe.css', '@@ABO_CSS_V@@'), ('idiomorph.min.js', '@@IDIO_JS_V@@'),
                             ('leitstand.js', '@@LS_JS_V@@'), ('leitstand.css', '@@LS_CSS_V@@')]:
            config.write_text('version: ' + marker, encoding='utf-8')
            assert ce.vorlagen_kopieren(ziel, vorlagen, port), 'Referenzierte fehlende Datei bleibt laut'
            (assets / name).write_bytes(b'/* erfunden */')
            assert ce.vorlagen_kopieren(ziel, vorlagen, port) == {}
            text = (ziel / 'glance/glance.yml').read_text()
            assert '@@' not in text
            assert hashlib.sha256(b'/* erfunden */').hexdigest()[:12] in text


def test_w16_messung_ersetzt_alle_platzhalter(tmp_path, monkeypatch):
    # Nachbar: test_w16_platzhalter_fuer_eingabe prueft nur den Erzeuger, nicht
    # das Messwerkzeug. Glance und Browser sind die ersetzten Systemgrenzen.
    import contextlib
    import runpy
    api = SimpleNamespace(sync_playwright=contextlib.nullcontext)
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', api)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.delenv('KS_ABO_PORT', raising=False)
    ausgabe = tmp_path / 'messung.md'
    monkeypatch.setattr(sys, 'argv', ['messung_detailseiten.py', str(ausgabe)])
    wurzel = Path(__file__).resolve().parents[1]
    main = runpy.run_path(str(wurzel / 'tools/cockpit/messung_detailseiten.py'))['main']
    live = tmp_path / 'live'
    live.mkdir()
    (live / 'halte.json').write_text('{}', encoding='utf-8')
    geladen = []

    class Glance:
        def __init__(self, befehl, **kw):
            geladen.append(Path(befehl[befehl.index('--config') + 1]).read_text(encoding='utf-8'))

        def terminate(self):
            pass

        def wait(self):
            return 0

    for name, ersatz in {
            'LIVE': live, 'STAENDE': [('live', None, None)], 'SEITEN': ('hg_tab-detail',), 'LAEUFE': 1,
            'daten_schreiben': lambda *a: (1, 1), 'bereit': lambda *a: None, 'frei': lambda: 1,
            'messen': lambda *a: dict(api=1, stehen=1, suche=1, umsortieren=1, cpu=None, eintraege=1, gruppen=1),
            'subprocess': SimpleNamespace(Popen=Glance, STDOUT=subprocess.STDOUT)}.items():
        monkeypatch.setitem(main.__globals__, name, ersatz)
    main()
    assert len(geladen) == 1 and '/assets/abo_eingabe.js?v=' in geladen[0]
    assert '@@' not in geladen[0]


@pytest.mark.parametrize('wert', [None, 0, 5, 'fehlt', True, -1, 1.5, '5', {}, []])
def test_w16_konten_orca_wahlfrei(daten, wert):
    # Nachbar: test_e4d_schema_ausgeschrieben; neu: additive Feldpruefung.
    d = daten[0]()
    d.pop('konten_orca')
    ce.schema_pruefen('realkosten', d)
    if wert == 'fehlt':
        return
    d['konten_orca'] = wert
    if wert is None or type(wert) is int and wert >= 0:
        ce.schema_pruefen('realkosten', d)
    else:
        with pytest.raises(ValueError):
            ce.schema_pruefen('realkosten', d)


def test_schema_herzschlag_ohne_wartende():
    # W11.1 Neu (2): echte gesunde Daten, ohne einen Pflichtblock aus dem Schema zu erzeugen.
    daten = {
        "dauer": {"status": "online", "alter_s": 1.5, "pid": 123, "letzter_kommentar_id": None},
        "empfang": {"geprueft": 0, "angekommen": 0, "gelesen": 0,
            "nicht_zugestellt_im_postfach": [], "offen_jung": 0, "ungelesen": 0,
            "nicht_im_postfach": 0, "an_lauf_adressiert": 0,
            "nicht_pruefbar": {"anzahl": 0, "grund": None},
            "nicht_zugestellt": {"anzahl": 0, "arten": {}, "juengstes_ticket": None},
            "ohne_sitzung_3h": 0},
        "protokoll": {"vorhanden": False, "pfad": "probe.jsonl", "zeilen": None,
            "unlesbar": None, "endzeile_unvollstaendig_seit_s": None, "letzter_eintrag": None,
            "letzte_zustellung": None, "zaehlung_24h": None, "verspaetet_24h": None},
    }
    ce.schema_pruefen("herzschlag", daten)
    assert "wartende" not in ce.SCHEMATA["herzschlag"]
    assert "vormerkung_" + "gescheitert_3h" not in ce.SCHEMATA["herzschlag"]["empfang"][0]


def test_g_langfuse_optionale_zahlen_schema():
    # Plan G: 'SCHEMATA["langfuse"] ... optionalen Block zahlen'.
    # Naechster Bestand: Quelltest test_langfuse_quelle_ohne_zugang_kein_zugriff
    # prueft nur W8-Pflichtfelder; neu: kaputter optionaler Block wird verworfen.
    # Faengt Sammler-Grenze / faengt nicht geaenderte Fremd-API oder Darstellung.
    d = dict(angeschlossen=False, hinweis='nicht angeschlossen', datenstand=None,
             alter_s=None, veraltet=False)
    ce.schema_pruefen('langfuse', d)
    d['zahlen'] = {'kosten_je_tag_14d': {'daten': 'keine Liste'}}
    with pytest.raises(ValueError, match='langfuse.*zahlen'):
        ce.schema_pruefen('langfuse', d)


@pytest.mark.parametrize('reihe', [
    {'fehler': '', 'punkte': [{'tag': '2026-12-12', 'wert': '75'}]},
    {'fehler': '', 'punkte': [{'tag': '2026-12-12', 'wert': float('nan')}]},
    {'fehler': '', 'punkte': [{'tag': 'ungueltig', 'wert': 75.0}]},
    {'fehler': 'ausgefallen', 'punkte': [{'tag': '2026-12-12', 'wert': 75.0}]},
    {'fehler': '', 'punkte': [{'tag': '2026-12-12', 'wert': True}]},
    {'fehler': '', 'punkte': [dict(tag='2026-12-12', wert=1.0)] * 2},
])
def test_schema_verlaufsreihen(reihe):
    # W12 E1: "stehen als Zahlenfelder im Schema" (W12-A2).
    # Naechster test_g_langfuse_optionale_zahlen_schema prueft nur rohe Bloecke.
    # Faengt ungueltige Tag/Zahl/Fehler-Kombination, nicht echte API-Antworten.
    d = dict(angeschlossen=True, hinweis='', datenstand=None, alter_s=None, veraltet=False,
             zahlen={}, kacheln={'lf3': dict(text='', fehler='', nicht_lieferbar=False,
                                           zeilen=[], verlauf=reihe)})
    with pytest.raises(ValueError, match='verlauf'):
        ce.schema_pruefen('langfuse', d)
    for gut in ({'fehler': '', 'punkte': []}, {'fehler': 'nicht abgerufen', 'punkte': []},
                {'fehler': '', 'punkte': [dict(tag='2026-12-12', wert=75.0)]}):
        d['kacheln']['lf3']['verlauf'] = gut
        ce.schema_pruefen('langfuse', d)


def _w9_tafel_prozess(monkeypatch, *, diagnose=None, stellung='aus', zeitgrenze=False):
    import cockpit_quellen as cq
    import halte_tafel as ht
    def run(args, **kw):
        assert kw['timeout'] == 20  # W9-A: 2 x 8 s gh plus 4 s Startreserve.
        if zeitgrenze:
            raise subprocess.TimeoutExpired(args, kw['timeout'])
        # Prozess-Grenze des Erzeugers: Quelle/Parser selbst laufen echt.
        def zeigen(cmd, **opts):
            text = '\n'.join(f'{s}: {stellung} (Ticket)' for s in ht.SCHLUESSEL)
            return subprocess.CompletedProcess(cmd, 0, text, '' if diagnose is None else diagnose)
        with monkeypatch.context() as m:
            m.setattr(cq.subprocess, 'run', zeigen)
            try:
                daten = cq.LESER['tafel']()
            except cq.TafelLesefehler as exc:
                kw['stdout'].write(json.dumps({'art': exc.art, 'text': str(exc)}).encode())
                return subprocess.CompletedProcess(args, 1)
        kw['stdout'].write(json.dumps(daten).encode())
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(ce, 'quellprozess', run)


def _w9_tafel_datei(ziel):
    return json.loads((ziel / 'assets/daten/tafel.json').read_text(encoding='utf-8'))


def test_tafel_nicht_lesbar_kein_alle_an(tmp_path, monkeypatch):
    _w9_tafel_prozess(monkeypatch, diagnose='Tafel nicht lesbar, alle an (X)')
    ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    h = _w9_tafel_datei(tmp_path)
    assert h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'tafel'
    assert h['fehler']['text'] == 'X' and h['erzeugt_um'] == ZEIT
    assert h['daten'] is None


def test_ticket_nicht_lesbar_bei_lesbarer_tafel(tmp_path, monkeypatch):
    _w9_tafel_prozess(monkeypatch, diagnose='Ticket nicht lesbar, alle an (X)')
    ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    h = _w9_tafel_datei(tmp_path)
    assert h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'ticket'
    assert h['daten'] is None


def test_tafel_frische_quelle_tafel(tmp_path, monkeypatch):
    assert 'tafel' not in ce.QUELLEN and 'tafel' in ce.SCHEMATA
    for stellung, zeit in [('aus', ZEIT), ('semi', '2026-11-29T12:01:00+01:00')]:
        _w9_tafel_prozess(monkeypatch, stellung=stellung)
        ce.tafel_lauf(tmp_path, uhr=lambda: zeit)
        h = _w9_tafel_datei(tmp_path)
        assert h['erzeugt_um'] == zeit and h['zustand'] == 'ok'
        assert all(r['stellung'] == stellung for r in h['daten']['stellungen'])


def test_tafel_lauf_laesst_index_unberuehrt(tmp_path, monkeypatch):
    _w9_tafel_prozess(monkeypatch)
    index = tmp_path / 'assets/daten/index.json'
    ce.json_schreiben(index, {'sammler_lauf_um': ZEIT})
    vorher = index.read_bytes()
    monkeypatch.setenv('KS_COCKPIT_ORDNER', str(tmp_path))
    assert ce.main(['--tafel']) == 0
    assert index.read_bytes() == vorher
    assert not list(tmp_path.glob('laeufe*'))
    assert (tmp_path / 'tafel.lock').is_file()
    assert len(list(tmp_path.glob('tafel_laeufe_*.jsonl'))) == 1
    assert _w9_tafel_datei(tmp_path)['zustand'] == 'ok'


def test_tafel_lauf_zeitgrenze(tmp_path, monkeypatch):
    _w9_tafel_prozess(monkeypatch)
    ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    _w9_tafel_prozess(monkeypatch, zeitgrenze=True)
    ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    h = _w9_tafel_datei(tmp_path)
    assert h['zustand'] == 'ausgefallen' and h['daten'] is None
    assert h['fehler']['art'] == 'zeitgrenze' and h['fehler']['text'] == 'Zeitgrenze 20 s'
    assert 'Zeitgrenze 20 s' in (tmp_path / 'tafel_laeufe_2026-11.jsonl').read_text(encoding='utf-8')


def test_gesamtlauf_schreibt_tafel_json_nie(tmp_path, monkeypatch):
    def run(args, **kw):
        kw['stdout'].write(json.dumps(muster(ce.SCHEMATA[args[-1]])).encode())
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(ce, 'quellprozess', run)
    monkeypatch.setenv('KS_COCKPIT_ORDNER', str(tmp_path))
    # Beide Faelle treiben main mit allen Quellen; kein isolierter Tupel-Test.
    pfad = tmp_path / 'assets/daten/tafel.json'
    assert ce.main([]) == 0
    assert not pfad.exists()
    ce.atomar(pfad, 'UNVERAENDERT')
    assert ce.main([]) == 0
    assert pfad.read_bytes() == b'UNVERAENDERT'


def test_ticket_offen_nullable_schema():
    import cockpit_quellen as cq
    d = muster(ce.SCHEMATA['halte'])
    d['offen_gesamt'] = 2
    d['nicht_lesbar'] = []
    for key in ('handgriffe', 'protokolle'):
        d[key][0]['ticket_offen'] = None
    cq.halte_auswahl(d)  # E22 F2: Projektion folgt den mutierten Rohzeilen.
    ce.schema_pruefen('halte', d)
    d['handgriffe'][0]['ticket_offen'] = 'x'
    with pytest.raises(ValueError):
        ce.schema_pruefen('halte', d)


@pytest.mark.parametrize('pfad', [
    'scripts/cockpit_uebersetzer.py',
    # Regel 2: chrome_lauf.py/surgite_lauf.py sind Papier-Skripte; deren
    # AST-Pruefung laeuft unveraendert in kalter-stern, nicht im ks-bau-Codeklon.
    'tests/test_cockpit_erzeuger.py'])
def test_r2_fenster_pruefer_neue_starts(pfad):
    # Bestand: test_adapter_starten_ohne_stoppuhr; neu: echte ks-gate-AST-Pruefung.
    from fenster_pruefung import pruefe_quelle
    text = (ce.ROOT / pfad).read_text(encoding='utf-8')
    assert pruefe_quelle(text, range(1, len(text.splitlines()) + 1)) == []


# W15 E2 (Testliste 12): Kurzfelder sind Pflichtfelder, nullable; bool bleibt bool.
@pytest.mark.parametrize('ort', ['handgriffe', 'protokolle', 'kurzliste', 'sicht'])
def test_schema_kurzfelder(ort):
    def schema_zeile(d):
        return (d['sicht']['handgriffe']['kurz'] if ort == 'sicht' else d[ort])[0]
    import cockpit_quellen as cq
    d = muster(ce.SCHEMATA['halte'])
    d['offen_gesamt'], d['nicht_lesbar'] = 2, []  # Fachregel wie test_ticket_offen_nullable_schema
    for key in ('handgriffe', 'protokolle'):
        d[key][0]['ticket_offen'] = None  # sonst bleiben die Projektionen leer
    cq.halte_auswahl(d)
    ce.schema_pruefen('halte', d)  # Ausgang gueltig, auch vor E2
    for feld, werte in (('kurz_text', [None, 'Kurz']), ('kurz_aktuell', [None, True, False])):
        for wert in werte:
            schema_zeile(d)[feld] = wert
            ce.schema_pruefen('halte', d)
    for feld, falsch in (('kurz_aktuell', 'x'), ('kurz_aktuell', 1), ('kurz_text', 5)):
        probe = json.loads(json.dumps(d))
        schema_zeile(probe)[feld] = falsch
        with pytest.raises(ValueError):
            ce.schema_pruefen('halte', probe)
    for feld in ('kurz_text', 'kurz_aktuell'):
        probe = json.loads(json.dumps(d))
        del schema_zeile(probe)[feld]
        with pytest.raises(ValueError):
            ce.schema_pruefen('halte', probe)


@pytest.mark.parametrize('fall', ['exit', 'schema', 'start'])
def test_tafel_lauf_fehler_ersetzt_alte_stellungen(tmp_path, monkeypatch, fall):
    # Naechster Bestand test_huelle_letzte_gute_zahl_und_seit behaelt absichtlich
    # Altwerte. Nur tafel muss sie bei JEDEM Fehler entfernen (W9-A Beispiel 3).
    _w9_tafel_prozess(monkeypatch)
    ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    def run(args, **kw):
        if fall == 'start':
            raise FileNotFoundError('Probe-Programm fehlt')
        kw['stdout'].write(b'{"stellungen":[],"fest_an":[]}')
        return subprocess.CompletedProcess(args, 2 if fall == 'exit' else 0)
    monkeypatch.setattr(ce, 'quellprozess', run)
    h = ce.tafel_lauf(tmp_path, uhr=lambda: ZEIT)
    assert h['zustand'] == 'ausgefallen' and h['daten'] is None
    assert h['fehler']['art'] == ('ungueltig' if fall == 'schema' else 'exit')
    assert _w9_tafel_datei(tmp_path) == h


def test_tafel_starter_waehlt_nur_teillauf(tmp_path, monkeypatch):
    # Naechster Bestand test_e16_main_ausloeser_standard_und_argument prueft
    # den Sammler, nicht den Aufruf aus der separaten Minuten-Aufgabe.
    import cockpit_takt_start as starter
    monkeypatch.setattr(starter.cockpit_erzeuger, 'ausgabeort', lambda: tmp_path)
    monkeypatch.setattr(starter, 'orca_fuer_kind', lambda env: None)
    befehle = []
    def run(args, **kw):
        befehle.append(args)
        assert kw['stdin'] == subprocess.DEVNULL
        assert kw['env']['KS_COCKPIT_ORDNER'] == str(tmp_path.resolve())
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(starter.subprocess, 'run', run)
    assert starter.main(['--tafel']) == 0
    assert befehle[0][-3:] == ['--ausloeser', 'takt', '--tafel']
    assert list(tmp_path.glob('tafel_takt_ausgabe_*.log'))
    assert not list(tmp_path.glob('takt_ausgabe_*.log'))
    # Bestehender programmatischer main()-Aufruf bleibt ohne CLI-Argumente.
    assert starter.main() == 0
    assert befehle[1][-2:] == ['--ausloeser', 'takt']
    assert '--tafel' not in befehle[1]


def protokoll(ziel, monat="2026-11"):
    return [json.loads(z) for z in (ziel / f"laeufe_{monat}.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("letzte_gute_daten", [False, True])
def test_laufprotokoll_traegt_dauer_je_quelle(tmp_path, monkeypatch, letzte_gute_daten):
    """W8 Beispiel 3: Projektion behält die Dauer jeder Hülle, auch im Ausfall.

    Die Messgenauigkeit von monotonic() ist nicht Gegenstand dieses Vertrags.
    Die Quellgrenze wird ersetzt; Sammlung, Projektion und Monatsdatei sind echt.
    """
    fehler = {"art": "zeitgrenze", "text": "Quellprobe", "seit": ZEIT}
    huellen = {
        "gesund": {"quelle": "gesund", "zustand": "ok", "fehler": None,
                   "dauer_s": 0.125, "daten": {"anzahl": 1}},
        "ausfall": {"quelle": "ausfall", "zustand": "ausgefallen", "fehler": fehler,
                    "dauer_s": 120.375,
                    "daten": {"anzahl": 2} if letzte_gute_daten else None},
    }
    monkeypatch.setattr(ce, "sammeln_quelle", lambda q, *a, **kw: huellen[q])
    for _ in range(2):
        ce.sammeln(tmp_path, {q: ["attrappe"] for q in huellen}, uhr=lambda: ZEIT)
    zeilen = protokoll(tmp_path)
    assert len(zeilen) == 2
    for zeile in zeilen:
        assert set(zeile["quellen"]) == set(huellen)
        for q, h in huellen.items():
            teil = zeile["quellen"][q]
            assert teil["dauer_s"] == h["dauer_s"]
            assert isinstance(teil["dauer_s"], (int, float))
            assert teil["zustand"] == h["zustand"]
            assert teil.get("fehler") == h["fehler"]
            assert ("fehler" in teil) is (h["fehler"] is not None)


@pytest.mark.parametrize("ausloeser,erwartet", [("takt", "takt"), ("hand", "hand"), ("unbekannt", "hand")])
def test_e16_protokoll_anhaengen_und_monatswechsel(tmp_path, monkeypatch, ausloeser, erwartet):
    def run(args, **kw):
        kw["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(ce, "quellprozess", run)
    for _ in range(2):
        index = ce.sammeln(tmp_path, {"test": ["attrappe"]}, uhr=lambda: ZEIT, ausloeser=ausloeser)
        assert index["hinweise"] == []
    zeilen = protokoll(tmp_path)
    assert len(zeilen) == 2
    # W8 C1: exakter Quellvertrag um die schon gemessene Dauer erweitert;
    # Monatswechsel, Auslöser, Zustand und Fehlerfreiheit bleiben Pflicht.
    assert all(z["ausloeser"] == erwartet and z["quellen"] == {
                   "test": {"zustand": "ok", "dauer_s": z["quellen"]["test"]["dauer_s"]}}
               and isinstance(z["quellen"]["test"]["dauer_s"], (int, float))
               and z["quellen"]["test"]["dauer_s"] >= 0
               and z["start"] == z["ende"] == ZEIT and z["dauer_s"] >= 0 for z in zeilen)
    assert zeilen[-1]["quellen"]["test"]["dauer_s"] == lesen(tmp_path)["dauer_s"]
    alt = (tmp_path / "laeufe_2026-11.jsonl").read_bytes()
    # Lokaler Startmonat, auch wenn das Ende bereits im nächsten Monat liegt.
    uhr = iter(["2026-11-30T23:59:59+01:00", "2026-12-01T00:00:01+01:00"])
    ce.sammeln(tmp_path, {}, uhr=lambda: next(uhr))
    assert len(protokoll(tmp_path)) == 3
    alt = (tmp_path / "laeufe_2026-11.jsonl").read_bytes()
    ce.sammeln(tmp_path, {}, uhr=lambda: "2026-12-01T00:01:00+01:00")
    assert (tmp_path / "laeufe_2026-11.jsonl").read_bytes() == alt
    assert len(protokoll(tmp_path, "2026-12")) == 1


def test_e16_main_ausloeser_standard_und_argument(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path))
    monkeypatch.delenv("KS_ABLAGE_ORDNER", raising=False)
    monkeypatch.setattr(ce, "vorlagen_kopieren", lambda *a: {})
    def run(args, **kw):
        kw["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(ce, "quellprozess", run)
    monkeypatch.setattr(ce, "jetzt_iso", lambda: ZEIT)
    # sammeln.uhr ist absichtlich übergebbar; CLI-Datum hier aus Dateiname lesen.
    for args, erwartet in [(["test"], "hand"), (["--ausloeser", "takt", "test"], "takt"),
                           (["--ausloeser", "fremd", "test"], "hand")]:
        assert ce.main(args) == 0
        zeilen = [json.loads(z) for p in tmp_path.glob("laeufe_*.jsonl")
                  for z in p.read_text(encoding="utf-8").splitlines()]
        assert zeilen[-1]["ausloeser"] == erwartet


@pytest.mark.parametrize("fehlerort", ["lock", "monatsdatei"])
def test_e16_schreibfehler_laut_index_bleibt_nutzbar(tmp_path, monkeypatch, capsys, fehlerort):
    # Reale Dateisystemgrenze: Verzeichnis statt zu öffnender Datei.
    (tmp_path / ("laeufe.lock" if fehlerort == "lock" else "laeufe_2026-11.jsonl")).mkdir()
    index = ce.sammeln(tmp_path, {}, uhr=lambda: ZEIT)
    assert index == lesen(tmp_path, "index")
    assert len(index["hinweise"]) == 1
    assert index["hinweise"][0] in capsys.readouterr().err


def _lauf_kind(ziel, code):
    # V1-Abweichung: echte OS-Sperre/Prozessende sind das Prüfziel.
    # 30 s Prüfdeckel (BAUCH): nur Test-Hänger begrenzen, kein Produktlimit.
    env = dict(os.environ, KS_COCKPIT_ORDNER=str(ziel), PYTHONIOENCODING="utf-8")
    env.pop("KS_ABLAGE_ORDNER", None)
    return subprocess.Popen([sys.executable, "-c", "import sys,os; sys.path.insert(0,'scripts'); "
        "import cockpit_erzeuger as ce; from pathlib import Path; " + code, str(ziel)],
        cwd=ce.ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env, **start_hilfe.verborgen_kwargs())


def _kind_ende(p, eingabe=None):
    try:
        aus, err = p.communicate(input=eingabe, timeout=30)
        assert p.returncode == 0, (aus, err)
        return aus, err
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=30)


def _kind_zeile(p, strom):
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor()
    f = pool.submit(strom.readline)
    try:
        return f.result(timeout=30)
    finally:
        # Bei Prüf-Timeout zuerst das Rohr schließen lassen, dann Thread joinen.
        # Sonst würde ThreadPoolExecutor.__exit__ den roten Test ewig blockieren.
        if not f.done() and p.poll() is None:
            p.kill()
            p.wait(timeout=30)
        pool.shutdown(wait=True)


def test_e16_zwei_prozesse_zwei_laufzeilen(tmp_path):
    # Beide Prozesse warten auf dieselbe Startfreigabe; keine sleep-Synchronisation.
    code = "sys.stdin.buffer.read(1); ce.sammeln(Path(sys.argv[1]),{},uhr=lambda:'" + ZEIT + "')"
    a = _lauf_kind(tmp_path, code)
    b = _lauf_kind(tmp_path, code)
    try:
        a.stdin.write(b"L"); a.stdin.flush()
        b.stdin.write(b"L"); b.stdin.flush()
        _kind_ende(a)
        _kind_ende(b)
        assert len(protokoll(tmp_path)) == 2
    finally:
        for p in (a, b):
            if p.poll() is None:
                p.kill()
                p.wait(timeout=30)


def test_e3_sperre_belegt_ohne_warten(tmp_path):
    # Plan E3 Sperre: Landung darf hinter dem Tageslauf nicht warten.
    # Naechster Test: test_e16_halter_ende_ohne_freigabe_und_lebenszeichen;
    # hier sofortiger Belegt-Befund statt Warten und Freigabe.
    halter = _lauf_kind(tmp_path, "s=ce.lauf_sperre(Path(sys.argv[1])); s.__enter__(); "
        "print('gesperrt',flush=True); sys.stdin.buffer.read(1); s.__exit__(None,None,None)")
    try:
        assert _kind_zeile(halter, halter.stdout).strip() == b"gesperrt"
        with pytest.raises(BlockingIOError, match="belegt"), ce.lauf_sperre(tmp_path, warten=False):
            pytest.fail("belegte Sperre erworben")
        _kind_ende(halter, b"E")
        with ce.lauf_sperre(tmp_path, warten=False):
            pass
    finally:
        if halter.poll() is None:
            halter.kill()
            halter.wait(timeout=30)


def test_e16_halter_ende_ohne_freigabe_und_lebenszeichen(tmp_path):
    # V1-Abweichung: OS muss die Sperre bei os._exit selbst freigeben.
    # Ereignis am stdout synchronisiert Halter, stderr des Wartenden die Freigabe.
    halter = _lauf_kind(tmp_path, "s=ce.lauf_sperre(Path(sys.argv[1])); s.__enter__(); "
        "print('gesperrt',flush=True); sys.stdin.buffer.read(1); os._exit(0)")
    wartender = None
    try:
        assert _kind_zeile(halter, halter.stdout).strip() == b"gesperrt"
        # V3: injizierte 0 s Lebenszeichen-Frist, kein 5-s-Echtzeit-Test.
        wartender = _lauf_kind(tmp_path, "ce.SPERR_MELDUNG_S=0; "
            "ce.sammeln(Path(sys.argv[1]),{},uhr=lambda:'" + ZEIT + "')")
        zeile = _kind_zeile(wartender, wartender.stderr)
        assert b"wartet auf Sperre" in zeile
        _kind_ende(halter, b"E")
        _kind_ende(wartender)
        assert len(protokoll(tmp_path)) == 1
        assert (tmp_path / "laeufe.lock").stat().st_size == 1
    finally:
        for p in (halter, wartender):
            if p is not None and p.poll() is None:
                p.kill()
                p.wait(timeout=30)


def befehl(fall):
    return [sys.executable, str(QUELLE), "test", "--fall", fall]


def lesen(ziel, quelle="test"):
    return json.loads((ziel / "assets" / "daten" / (quelle + ".json")).read_text(encoding="utf-8"))


def test_routinen_alte_huelle_alten_vertrags_ist_ein_takt_ausfall_dann_ok(tmp_path, monkeypatch):
    alt = dict(gesamt_ampel='gruen', anzahl_routinen=0, handlungsbedarf=[],
               ausgeblieben=[], verspaetet=[], offen_chats=[], laeuft=[], routinen=[], faelle=[])
    neu = {k: v for k, v in alt.items() if k not in ('verspaetet', 'offen_chats')}
    neu.update(verspaetet_offen=[], nachgeholt=[], orca_erreichbar=None,
               orca_grund='Karte: Probe', alle_routinen=[], nachholen_7d=None, drift=[])
    pfad = tmp_path / 'assets/daten/routinen.json'
    ce.json_schreiben(pfad, dict(schema=1, quelle='routinen', erzeugt_um=ZEIT,
        versuch_um=ZEIT, zustand='ok', dauer_s=0.1, fehler=None, daten=alt))
    aufrufe = []
    def run(args, **kw):
        aufrufe.append(args)
        kw['stdout'].write(json.dumps(neu).encode('utf-8'))
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(ce, 'quellprozess', run)
    eins = ce.sammeln_quelle('routinen', ['Karten-Attrappe'], tmp_path, uhr=lambda: ZEIT)
    assert eins['zustand'] == 'ausgefallen' and eins['fehler']['art'] == 'ungueltig'
    assert eins['fehler']['text'].startswith('Alte Hülle nicht lesbar')
    assert eins['daten'] is None and aufrufe == []
    zwei = ce.sammeln_quelle('routinen', ['Karten-Attrappe'], tmp_path, uhr=lambda: ZEIT)
    assert zwei['zustand'] == 'ok' and zwei['daten'] == neu and len(aufrufe) == 1
    # K7: Schemafehler behaelt den letzten belegten Stand, nie ein Gruen-Ersatz.
    neu['gesamt_ampel'] = 'gelb'
    drei = ce.sammeln_quelle('routinen', ['Karten-Attrappe'], tmp_path, uhr=lambda: ZEIT)
    assert drei['zustand'] == 'ausgefallen' and drei['fehler']['art'] == 'ungueltig'
    assert drei['daten'] == zwei['daten'] and drei['erzeugt_um'] == zwei['erzeugt_um']


def test_routinen_nicht_messbar_ist_pflichtfeld():
    daten = dict(gesamt_ampel='gruen', anzahl_routinen=0, handlungsbedarf=[],
        ausgeblieben=[], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[],
        faelle=[], orca_erreichbar=True, orca_grund=None, alle_routinen=[], drift=[],
        nachholen_7d=dict(puenktlich=0, nachgeholt=0, uebersprungen=0, fehlgeschlagen=0))
    with pytest.raises(ValueError):
        ce.schema_pruefen('routinen', daten)
    daten['nachholen_7d']['nicht_messbar'] = 7
    ce.schema_pruefen('routinen', daten)


@pytest.mark.parametrize('gelesen', [False, True])
def test_routinen_orca_falsch_verlangt_grund(gelesen):
    daten = dict(gesamt_ampel='gruen', anzahl_routinen=0, handlungsbedarf=[],
        ausgeblieben=[], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[],
        faelle=[], orca_erreichbar=False, orca_grund=None, alle_routinen=[], drift=[],
        nachholen_7d=dict(puenktlich=0, nachgeholt=0, uebersprungen=0,
                        fehlgeschlagen=0, nicht_messbar=7) if gelesen else None)
    with pytest.raises(ValueError, match='Karten-Zustand/Grund'):
        ce.schema_pruefen('routinen', daten)
    daten['orca_grund'] = 'Orca nicht erreichbar: runtime.reachable != true'
    if gelesen:
        with pytest.raises(ValueError, match='Karten-Zustand/Grund'):
            ce.schema_pruefen('routinen', daten)
    else:
        ce.schema_pruefen('routinen', daten)


def test_huelle_letzte_gute_zahl_und_seit(tmp_path):
    # Testbau V1-Abweichung: Prozess-Isolation und Abschuss sind hier das Prüfziel.
    gut = ce.sammeln_quelle("test", befehl("gut"), tmp_path, uhr=lambda: ZEIT)
    assert gut == lesen(tmp_path)
    assert gut["zustand"] == "ok" and gut["daten"] == {"anzahl": 1}
    assert gut["erzeugt_um"] == ZEIT and gut["fehler"] is None
    spaeter = "2026-11-29T13:00:00+01:00"
    kaputt = ce.sammeln_quelle("test", befehl("muell"), tmp_path, uhr=lambda: spaeter)
    assert kaputt["zustand"] == "ausgefallen" and kaputt["fehler"]["art"] == "ungueltig"
    assert kaputt["daten"] == gut["daten"] and kaputt["erzeugt_um"] == ZEIT
    assert kaputt["versuch_um"] == spaeter and kaputt["fehler"]["seit"] == spaeter
    wieder = ce.sammeln_quelle("test", befehl("muell"), tmp_path, uhr=lambda: "2026-11-29T14:00:00+01:00")
    assert wieder["fehler"]["seit"] == spaeter
    erholt = ce.sammeln_quelle("test", befehl("gut"), tmp_path, uhr=lambda: spaeter)
    assert erholt["zustand"] == "ok" and erholt["erzeugt_um"] == spaeter and erholt["fehler"] is None


@pytest.mark.parametrize("fall,art", [("muell", "ungueltig"), ("fehlt", "exit"), ("haengt", "zeitgrenze")])
def test_ausfall_ohne_guten_lauf_nur_eigene_quelle(tmp_path, fall, art):
    gesund = ce.sammeln_quelle("tests_quarantaene", [sys.executable, "-c",
        'print(\'{"liste_geaendert":null,"datei_zeilen":[],"test_zeilen":[]}\')'], tmp_path)
    vorher = (tmp_path / "assets/daten/tests_quarantaene.json").read_bytes()
    # V2 injizierte 0.1 s nur bei der absichtlich hängenden Attrappe, keine feste Synchronisationswartezeit.
    h = ce.sammeln_quelle("test", befehl(fall), tmp_path,
                         zeitgrenze=0.1 if fall == "haengt" else ce.ZEITGRENZE_S)
    assert h["fehler"]["art"] == art and h["zustand"] == "ausgefallen"
    assert h["daten"] is None and h["erzeugt_um"] is None
    assert gesund["zustand"] == "ok"
    assert (tmp_path / "assets/daten/tests_quarantaene.json").read_bytes() == vorher


def test_fehlendes_programm(tmp_path):
    h = ce.sammeln_quelle("test", [str(tmp_path / "gibt-es-nicht.exe")], tmp_path)
    assert h["fehler"]["art"] == "fehlt" and h["daten"] is None


def test_index_laufende_und_parallele_grenze(tmp_path, monkeypatch):
    sperre = threading.Lock()
    aktiv = 0
    maximum = 0
    alle_da = threading.Barrier(ce.PARALLEL)

    def run(args, **kwargs):
        nonlocal aktiv, maximum
        with sperre:
            aktiv += 1
            maximum = max(maximum, aktiv)
        # echte Gleichzeitigkeit über Ereignis, kein Schlafen auf Verdacht.
        alle_da.wait(timeout=ce.ZEITGRENZE_S)
        kwargs["stdout"].write(b'{"anzahl":1}')
        with sperre:
            aktiv -= 1
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", run)
    # Nur Prozess-Systemgrenze ersetzen; kompletter Sammler/Fachprüfer/Dateischreiber bleiben echt.
    # Acht Quellen im EINEN Lauf: prüft tatsächlich V3 des Sammlers, nicht eines Test-Pools.
    befehle = {f"probe{i}": ["attrappe"] for i in range(ce.PARALLEL * 2)}
    for q in befehle:
        monkeypatch.setitem(ce.SCHEMATA, q, ce.SCHEMATA["test"])
    index = ce.sammeln(tmp_path, befehle, uhr=lambda: ZEIT)
    assert index["sammler_lauf_um"] == ZEIT and index["quellen"] == list(befehle)
    assert index == lesen(tmp_path, "index")
    assert all(lesen(tmp_path, q)["zustand"] == "ok" for q in befehle)
    assert maximum == ce.PARALLEL


@pytest.mark.parametrize("quelle,daten", [
    ("test", {"anzahl": True}), ("test", {}),
    ("halte", {"offen_gesamt": 1, "handgriffe": [], "protokolle": [], "nicht_lesbar": []}),
    ("halte", {"offen_gesamt": 0, "handgriffe": [], "protokolle": [], "nicht_lesbar": ["Müll"]}),
    ("wartende", {"anzahl": 1, "aelteste_tage": None, "eintraege": []}),
])
def test_schema_und_pruefregeln(quelle, daten):
    with pytest.raises(ValueError):
        ce.schema_pruefen(quelle, daten)


def test_nullable_system_und_prometheus_ausfall(tmp_path):
    daten = {"cpu_je_tag_14d": {"fehler": "", "punkte": []},
        "cpu_prozent": None, "zeit_ueber_90_24h_prozent": 2.0,
        "cpu_ohne_zuordnung_prozent": None, "zeit_ueber_90_7t_prozent": None,
        "freier_ram_gb": None, "wartende_starts": None, "prometheus_serien": None,
        "laufwerke": [], "prometheus_jobs": [],
        "speicher_commit_prozent": None, "ruhe_cpu_24h_prozent": None,
        "top_cpu": [], "top_ram": [], "dienste": []}
    befehl_gut = [sys.executable, "-c", "print(" + repr(json.dumps(daten)) + ")"]
    h = ce.sammeln_quelle("system", befehl_gut, tmp_path)
    assert h["zustand"] == "ok" and h["daten"]["cpu_prozent"] is None
    h = ce.sammeln_quelle("system", [sys.executable, "-c", "raise SystemExit(1)"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["daten"] == daten


def test_schema_alle_quellen_und_tiefe():
    # W9-A: tafel hat ein Schema, aber genau einen separaten Schreiber.
    assert set(ce.QUELLEN) == set(ce.SCHEMATA) - {"test", "tafel"}
    with pytest.raises(ValueError, match="Zeitzone"):
        ce.pruefe("2026-11-29T12:00:00", ce.ISO)
    with pytest.raises(ValueError):
        ce.pruefe(float("nan"), ce.ZAHL)
    with pytest.raises(ValueError):
        ce.pruefe({"a": "keine Zahl"}, {str: int})


def test_vorlage_versioniert_assets_mit_inhalts_hash(tmp_path):
    """Fehler: unveränderte Asset-URL lässt alte Browser-Kopien zu.

    test_probe_v9_vorlagen prüft Port/Pfade, nicht die Inhalts-Versionierung.
    Echte Vorlage und Kopierweg; kein Nachweis des Edge-Zwischenspeichers.
    """
    vorlage = tmp_path / "vorlage"
    shutil.copytree(ce.ROOT / "tools/cockpit", vorlage)
    ziel = tmp_path / "ausgabe"

    def kopie():
        assert ce.vorlagen_kopieren(ziel, vorlage, 8081) == {}
        config = (ziel / "glance/glance.yml").read_text(encoding="utf-8")
        assert "@@" not in config
        versionen = {}
        for name in ("cockpit.js", "cockpit.css"):
            inhalt = (ziel / "assets" / name).read_bytes()
            assert inhalt == (vorlage / "assets" / name).read_bytes()
            versionen[name] = hashlib.sha256(inhalt).hexdigest()[:12]
            assert f"/assets/{name}?v={versionen[name]}" in config
        return versionen

    alt = kopie()
    assert kopie() == alt
    for name in ("cockpit.js", "cockpit.css"):
        pfad = vorlage / "assets" / name
        pfad.write_bytes(pfad.read_bytes() + b"\n/* geaendert */\n")
        neu = kopie()
        assert neu[name] != alt[name]
        anderer = "cockpit.css" if name == "cockpit.js" else "cockpit.js"
        assert neu[anderer] == alt[anderer]
        assert kopie() == neu
        alt = neu


def test_probe_v9_vorlagen(tmp_path, monkeypatch):
    vorlage = tmp_path / "vorlage"
    (vorlage / "assets").mkdir(parents=True)
    (vorlage / "assets/cockpit.js").write_text("// Probe", encoding="utf-8")
    (vorlage / "glance.yml").write_text(
        'server:\n  port: @@PORT@@\n  assets-path: "@@ASSETS@@"\nurl: http://127.0.0.1:@@PORT@@/assets/daten/test.json', encoding="utf-8")
    ziel = tmp_path / "probe"
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "worker_unberuehrt"))
    assert ce.ausgabeort() == ziel.resolve()
    ce.vorlagen_kopieren(ziel, vorlage, 8081)
    config = (ziel / "glance/glance.yml").read_text(encoding="utf-8")
    assert "8080" not in config and "@@" not in config
    assert "127.0.0.1:8081" in config and (ziel / "assets").resolve().as_posix() in config
    assert (ziel / "assets/cockpit.js").read_text(encoding="utf-8") == "// Probe"
    assert not (tmp_path / "worker_unberuehrt").exists()


@pytest.mark.parametrize("zeilenende", [b"\n", b"\r\n"], ids=["LF", "CRLF"])
def test_vorlagen_kopie_erhaelt_bytes_und_zeilenenden(tmp_path, zeilenende):
    """V9: echte Dateikopie; nur die beiden Konfigurations-Platzhalter ändern."""
    vorlage = tmp_path / "vorlage"
    (vorlage / "assets/unterordner").mkdir(parents=True)
    dateien = {
        "cockpit.js": b"// Gr\xc3\xbc\xc3\x9fe" + zeilenende + b"// @@PORT@@ bleibt im Asset" + zeilenende,
        "unterordner/cockpit.css": b"/* Probe */" + zeilenende + b"body {}" + zeilenende,
        "unterordner/bild.bin": b"\x00\xff\x80" + zeilenende,
    }
    for name, inhalt in dateien.items():
        (vorlage / "assets" / name).write_bytes(inhalt)
    config = zeilenende.join([
        b"server:", b"  port: @@PORT@@", b'  assets-path: "@@ASSETS@@"',
        b"url: http://127.0.0.1:@@PORT@@/assets/daten/test.json", b"",
    ])
    (vorlage / "glance.yml").write_bytes(config)
    ziel = tmp_path / "probe"

    ce.vorlagen_kopieren(ziel, vorlage, 8081)

    for name, inhalt in dateien.items():
        assert (ziel / "assets" / name).read_bytes() == inhalt
        assert (vorlage / "assets" / name).read_bytes() == inhalt
    erwartet = config.replace(b"@@PORT@@", b"8081").replace(
        b"@@ASSETS@@", (ziel / "assets").resolve().as_posix().encode("utf-8"))
    assert (ziel / "glance/glance.yml").read_bytes() == erwartet
    assert (vorlage / "glance.yml").read_bytes() == config


def test_atomare_datei_ersetzung(tmp_path, monkeypatch):
    ziel = tmp_path / "datei.json"
    ce.json_schreiben(ziel, {"alt": 1})
    original = ce.os.replace

    def ersetzen(quelle, zielpfad):
        assert json.loads(ziel.read_text(encoding="utf-8")) == {"alt": 1}
        assert json.loads(Path(quelle).read_text(encoding="utf-8")) == {"neu": 2}
        original(quelle, zielpfad)

    monkeypatch.setattr(ce.os, "replace", ersetzen)
    ce.json_schreiben(ziel, {"neu": 2})
    assert json.loads(ziel.read_text(encoding="utf-8")) == {"neu": 2}
    assert list(tmp_path.glob("*.tmp")) == []


@pytest.mark.parametrize("datei", ["assets/cockpit.js", "glance/glance.yml"])
@pytest.mark.parametrize("fehler", ["kurz_gesperrt", "gesperrt", "kopierfehler"])
def test_seiten_kopie_atomar_fehler_isoliert_im_main(tmp_path, monkeypatch, capsys, datei, fehler):
    """Echter main-/Index-Pfad, nur Dateisystemfehler und Quellprozess ersetzt."""
    vorlage = tmp_path / "tools/cockpit"
    (vorlage / "assets").mkdir(parents=True)
    neu = b"// neu\r\n// vollstaendig\r\n"
    (vorlage / "assets/cockpit.js").write_bytes(neu)
    (vorlage / "assets/cockpit.css").write_bytes(b"/* gut */\r\n")
    config = b"port: @@PORT@@\r\nassets: @@ASSETS@@\r\n"
    (vorlage / "glance.yml").write_bytes(config)
    ziel = tmp_path / "probe"
    betroffen = ziel / datei
    betroffen.parent.mkdir(parents=True, exist_ok=True)
    alt = b"alte vollstaendige Datei\r\n"
    betroffen.write_bytes(alt)
    erwartet = neu if datei.startswith("assets/") else config.replace(
        b"@@PORT@@", b"8081").replace(b"@@ASSETS@@", (ziel / "assets").resolve().as_posix().encode())
    replace, copy = ce.os.replace, ce.shutil.copyfile
    versuche, pausen = [], []

    def ersetzen(src, dst):
        if Path(dst) == betroffen:
            assert betroffen.read_bytes() == alt
            assert Path(src).parent == betroffen.parent
            assert Path(src).read_bytes() == erwartet
            versuche.append(dst)
            if fehler == "gesperrt" or (fehler == "kurz_gesperrt" and len(versuche) < 3):
                raise PermissionError("Glance liest")
        return replace(src, dst)

    def kopieren(src, dst):
        if fehler == "kopierfehler" and Path(src).name == "cockpit.js":
            assert Path(dst) != betroffen
            Path(dst).write_bytes(b"halb")
            raise OSError("Kopie unterbrochen")
        return copy(src, dst)

    def run(args, **kwargs):
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "ROOT", tmp_path)
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))
    monkeypatch.setenv("KS_COCKPIT_PORT", "8081")
    monkeypatch.setattr(ce.os, "replace", ersetzen)
    monkeypatch.setattr(ce.shutil, "copyfile", kopieren)
    monkeypatch.setattr(ce.time, "sleep", pausen.append)
    monkeypatch.setattr(ce, "quellprozess", run)
    assert ce.main(["test"]) == 0
    index = lesen(ziel, "index")
    assert lesen(ziel)["zustand"] == "ok"
    assert (ziel / "assets/cockpit.css").read_bytes() == b"/* gut */\r\n"
    if fehler == "kurz_gesperrt":
        assert betroffen.read_bytes() == erwartet
        assert len(versuche) == 3 and pausen == [ce.ERSETZEN_PAUSE_S] * 2
        assert "schreibfehler" not in index
    else:
        name = datei if fehler == "gesperrt" else "assets/cockpit.js"
        assert index["schreibfehler"]["seiten/" + name]["art"] == "exit"
        assert "seiten/" + name in capsys.readouterr().err
        if fehler == "gesperrt":
            assert betroffen.read_bytes() == alt
            assert len(versuche) == ce.ERSETZEN_WIEDERHOLUNGEN + 1
            assert pausen == [ce.ERSETZEN_PAUSE_S] * ce.ERSETZEN_WIEDERHOLUNGEN
        elif datei.startswith("assets/"):
            assert betroffen.read_bytes() == alt
    assert not list(ziel.rglob("*.tmp"))


def test_fehlende_seitenvorlage_verhindert_keinen_sammlerlauf(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ce, "ROOT", tmp_path)
    ziel = tmp_path / "probe"
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))

    def run(args, **kwargs):
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", run)
    assert ce.main(["test"]) == 0
    assert lesen(ziel)["zustand"] == "ok"
    assert lesen(ziel, "index")["schreibfehler"]["seiten"]["art"] == "exit"
    assert "Cockpit-Assets fehlen" in capsys.readouterr().err


@pytest.mark.parametrize("dauerhaft", [False, True])
def test_windows_lesesperre_wiederholung_und_quellisolation(tmp_path, monkeypatch, capsys, dauerhaft):
    """Echter Sammelablauf; nur Windows-Ersetzen und Quellprozess sind Attrappen."""
    ziel = tmp_path / "probe"
    original = ce.os.replace
    versuche, pausen = [], []

    def ersetzen(src, dst):
        if Path(dst).name == "test.json":
            versuche.append(dst)
            if dauerhaft or len(versuche) < 3:
                raise PermissionError("Glance liest")
        return original(src, dst)

    def run(args, **kwargs):
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce.os, "replace", ersetzen)
    monkeypatch.setattr(ce.time, "sleep", pausen.append)
    monkeypatch.setattr(ce, "quellprozess", run)
    index = ce.sammeln(ziel, {"test": ["probe"]})
    assert lesen(ziel, "index")["sammler_lauf_um"] == index["sammler_lauf_um"]
    assert len(versuche) == (4 if dauerhaft else 3)
    assert pausen == [ce.ERSETZEN_PAUSE_S] * (3 if dauerhaft else 2)
    if dauerhaft:
        assert index["schreibfehler"]["test"]["art"] == "exit"
        assert not (ziel / "assets/daten/test.json").exists()
    else:
        assert lesen(ziel)["zustand"] == "ok"
        assert "schreibfehler" not in index
    assert "V9-R1" in capsys.readouterr().err
    assert not list(ziel.rglob("*.tmp"))


def muster(schema):
    """Datengenerator nur für Typprüfung; Fachregeln werden separat echt geprüft."""
    if isinstance(schema, tuple):
        return muster(schema[0])
    if isinstance(schema, dict):
        if str in schema:
            return {"Probe": muster(schema[str])}
        return {k: muster(v) for k, v in schema.items()}
    if isinstance(schema, list):
        return [muster(schema[0])]
    if schema == ce.ISO:
        return ZEIT
    if schema == ce.TAG:
        return "2026-11-29"
    if isinstance(schema, type):
        return {int: 0, float: 0.0, str: "Probe", bool: False, type(None): None}[schema]
    return schema


@pytest.mark.parametrize("quelle", ce.QUELLEN)
def test_jedes_schema_pflichtfelder_und_listenelemente(quelle):
    schema = ce.SCHEMATA[quelle]
    d = muster(schema)
    ce.pruefe(d, schema)
    for feld in schema:
        ohne = dict(d)
        del ohne[feld]
        with pytest.raises(ValueError, match="Pflichtfeld"):
            ce.pruefe(ohne, schema)
    for feld, typ in schema.items():
        if isinstance(typ, list) and isinstance(typ[0], dict):
            falsch = dict(d, **{feld: [{}]})
            with pytest.raises(ValueError, match="Pflichtfeld"):
                ce.pruefe(falsch, schema)


def test_main_port_und_echter_sammler(tmp_path, monkeypatch):
    vorlage = tmp_path / "repo/tools/cockpit"
    (vorlage / "assets").mkdir(parents=True)
    (vorlage / "assets/cockpit.css").write_text("/* Probe */", encoding="utf-8")
    (vorlage / "glance.yml").write_text("port: @@PORT@@\nassets: @@ASSETS@@", encoding="utf-8")
    ziel = tmp_path / "ausgabe"
    monkeypatch.setattr(ce, "ROOT", tmp_path / "repo")
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))
    monkeypatch.setenv("KS_COCKPIT_PORT", "8081")

    def run(args, **kwargs):
        assert args[-1] == "test"
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", run)
    assert ce.main(["test"]) == 0
    assert lesen(ziel)["zustand"] == "ok"
    assert lesen(ziel, "index")["quellen"] == ["test"]
    assert "8081" in (ziel / "glance/glance.yml").read_text(encoding="utf-8")


def test_main_fehlende_voraussetzung_laut(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ce, "ROOT", tmp_path / "gibt_es_nicht")
    ziel = tmp_path / "probe"
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))
    # Seitenfehler isolieren; auch der nicht startbare Quellprozess bleibt laut.
    assert ce.main(["test"]) == 0
    assert lesen(ziel)["zustand"] == "ausgefallen"
    assert lesen(ziel, "index")["schreibfehler"]["seiten"]["art"] == "exit"
    assert "Cockpit-Assets fehlen" in capsys.readouterr().err


@pytest.mark.parametrize("windows", [True, False])
def test_quellprozess_start_ohne_fenster(monkeypatch, windows):
    monkeypatch.setattr(start_hilfe, "_NT", windows)
    aufrufe = []

    class Prozess:
        returncode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def wait(self, *, timeout):
            assert timeout == ce.ZEITGRENZE_S

    def starten(args, **kwargs):
        aufrufe.append(kwargs)
        return Prozess()

    monkeypatch.setattr(ce.subprocess, "Popen", starten)
    assert ce.quellprozess(["attrappe"], stdout=None, stderr=None,
                           timeout=ce.ZEITGRENZE_S).returncode == 0
    assert aufrufe[0]["stdin"] == subprocess.DEVNULL
    if windows:
        assert aufrufe[0]["creationflags"] == start_hilfe.CREATE_NO_WINDOW
    else:
        assert "creationflags" not in aufrufe[0]


def test_windows_zeitgrenze_taskkill_ohne_fenster(monkeypatch):
    monkeypatch.setattr(start_hilfe, "_NT", True)
    # Nur die Betriebssystem-Grenze ersetzen, nicht das globale os.name umlegen.
    monkeypatch.setattr(ce, "os", SimpleNamespace(name="nt"))
    aufrufe = []

    class Prozess:
        pid = 123  # Selbst gesetzte Attrappen-Identität; kein echter Abschuss.

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def wait(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired(["attrappe"], timeout)

    def starten(args, **kwargs):
        assert kwargs["creationflags"] == start_hilfe.CREATE_NO_WINDOW
        return Prozess()

    def beenden(args, **kwargs):
        aufrufe.append(args)
        assert kwargs["creationflags"] == start_hilfe.CREATE_NO_WINDOW
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["timeout"] == ce.ZEITGRENZE_S
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce.subprocess, "Popen", starten)
    monkeypatch.setattr(ce.subprocess, "run", beenden)
    with pytest.raises(subprocess.TimeoutExpired):
        ce.quellprozess(["attrappe"], stdout=None, stderr=None, timeout=ce.ZEITGRENZE_S)
    assert aufrufe == [["taskkill", "/PID", "123", "/T", "/F"]]


@pytest.mark.parametrize("name", ["cockpit_erzeuger.py", "cockpit_quellen.py", "cockpit_leitstand.py", "cockpit_review_bot.py"])
def test_fenster_gate_gesamte_neue_skripte(name):
    quelle = (QUELLE.parent / name).read_text(encoding="utf-8")
    # Neue Dateien werden im PR vollständig geprüft, nicht nur der Reparatur-Diff.
    assert pruefe_quelle(quelle, range(1, len(quelle.splitlines()) + 1)) == []


# ---------------------------------------------------------------- E20 Audit R1: Zusatzprüfung `mutation_trend`
# Gefangener Fehler: ein Fenster über FENSTER oder eine `juengste_zeile` neben dem größten gezeigten `datum` wird als gültig durchgelassen.

def _mut_daten(zeilen=2, juengste=None, aelter=0):
    eintraege = [{"datum": "2026-12-%02dT00:00:00Z" % (i + 1), "commit": "a" * 10, "status": "ok", "mutanten": 10,
                  "getoetet": 5, "ueberlebt": 5, "zeitueberschreitung": 0, "fehler": 0, "quote_text": "50.00 %",
                  "delta_text": "–", "dauer_s": 1.0} for i in range(zeilen)]
    return {"artefakt": {"lauf": 1, "id": 2, "erstellt": "2026-12-06T11:25:57Z", "laeuft_ab": None},
            "zeilen_gesamt": zeilen + aelter, "juengste_zeile": juengste or eintraege[-1]["datum"],
            "ziele": [{"ziel": "z", "im_fenster": zeilen, "aelter": aelter, "eintraege": eintraege}]}


def test_mutation_trend_schema_nimmt_das_volle_fenster_an_und_weist_ein_groesseres_ab():
    from mutation_trend import FENSTER
    ce.schema_pruefen("mutation_trend", _mut_daten(FENSTER))
    with pytest.raises(ValueError, match="Fenster"):
        ce.schema_pruefen("mutation_trend", _mut_daten(FENSTER + 1))


@pytest.mark.parametrize("juengste", ["2026-12-09T00:00:00Z", "2026-11-01T00:00:00Z"])
def test_mutation_trend_schema_juengste_zeile_muss_das_groesste_gezeigte_datum_sein(juengste):
    ce.schema_pruefen("mutation_trend", _mut_daten(2))
    with pytest.raises(ValueError, match="juengste_zeile"):
        ce.schema_pruefen("mutation_trend", _mut_daten(2, juengste=juengste))


# ---------------------------------------------------------------------------
# W14 E3: Datenvertrag (ausführlich im Kommentar „W14 E3: Datenvertrag“ in tests/test_cockpit_detail_w14.py).
# ---------------------------------------------------------------------------
def test_halte_schema_kurzfelder_nullable(monkeypatch):
    """W14-A3: ticket_titel, kurz_text, kurz_aktuell sind Pflichtfelder und nullable; ebenso die Gruppen.

    Nächster: test_ticket_offen_nullable_schema (nur ticket_offen);
    nur neu: ein Schema, das die Hülle ohne Titel ablehnt, ein Feld nicht verlangt (alte Hülle ginge als gut
    durch) oder jeden Typ annimmt. Grenze: Typprüfung auf Attrappen-Daten, kein echtes gh.
    """
    import cockpit_quellen as cq
    text = ('Offen in der Abhak-Ansicht: 2\n'
            '- #11 · Handgriff: H · Befehl: `x` · Warum nur Hans: Konto · 2 Tage alt · [Link](https://example.test/1)\n'
            '- #13 · Halt h4 · Stellung aus · 1 Tage alt · Frage: Q · Wahl: W · Rückholweg: R · [Link](https://example.test/2)')
    # #13 fehlt in der gh-Antwort: Protokoll ohne Titel muss durch das Schema gehen.
    tickets = json.dumps([{'number': 11, 'state': 'OPEN', 'title': 'Titel elf'}])
    monkeypatch.setattr(cq, 'aufruf', lambda args: tickets if args[0] == 'gh' else text)
    roh = json.dumps(cq.halte())
    ce.schema_pruefen('halte', json.loads(roh))
    # W14 E5: alte Hülle ohne Wortfelder bleibt gültig, vorhandene dürfen
    # aber weder null noch Zahl/Objekt sein. Gleiche Test-ID, keine Lücke.
    for feld in ('halt_wort', 'halt_tipp', 'stellung_wort'):
        alt = json.loads(roh)
        del alt['protokolle'][0][feld]
        ce.schema_pruefen('halte', alt)
        for falsch in (None, 42, {}):
            neu = json.loads(roh)
            neu['protokolle'][0][feld] = falsch
            with pytest.raises(ValueError):
                ce.schema_pruefen('halte', neu)

    def fundstelle(d, pfad):
        for schritt in pfad:
            d = d[schritt]
        return d

    stellen = {'handgriffe': ('handgriffe', 0), 'protokolle': ('protokolle', 0),
               'sicht.handgriffe.kurz': ('sicht', 'handgriffe', 'kurz', 0)}
    faelle = [(ort, stelle, feld, gut, falsch) for ort, stelle in stellen.items()
              for feld, gut, falsch in (('ticket_titel', 'Titel', 5), ('kurz_text', 'Kurz', 5),
                                        ('kurz_aktuell', True, 'ja'))]
    for name in ('handgriffe', 'protokolle'):
        stelle = ('gruppen', name, 0)
        faelle += [(f'gruppen.{name}', stelle, feld, gut, falsch) for feld, gut, falsch in (
            ('titel', 'Titel', 5), ('aeltestes_alter', 3, 'alt'), ('nr', 7, None), ('anzahl', 1, None),
            ('pos', 0, None), ('eintraege', [0], ['0']))]

    def abgelehnt(d):
        try:
            ce.schema_pruefen('halte', d)
        except ValueError:
            return True
        return False

    for ort, stelle, feld, gut, falsch in faelle:
        d = json.loads(roh)
        assert feld in fundstelle(d, stelle), f'{ort}: Sammler liefert {feld} nicht'
        fundstelle(d, stelle)[feld] = gut
        assert not abgelehnt(d), f'{ort}.{feld}={gut!r} abgelehnt'
        if feld in ('ticket_titel', 'kurz_text', 'kurz_aktuell', 'titel', 'aeltestes_alter'):
            fundstelle(d, stelle)[feld] = None
            assert not abgelehnt(d), f'{ort}.{feld}=null abgelehnt'
        fundstelle(d, stelle)[feld] = falsch
        assert abgelehnt(d), f'{ort}.{feld}={falsch!r} nicht abgelehnt'
        del fundstelle(d, stelle)[feld]
        assert abgelehnt(d), f'{ort}: fehlendes Feld {feld} nicht abgelehnt'
    d = json.loads(roh)
    del d['gruppen']
    assert abgelehnt(d), 'fehlende Gruppierung nicht abgelehnt'


def test_faelle_gleich_im_schema_nullable():
    """W14 E7, Beispiel 10: faelle_gleich ist true, false oder null; alte Hüllen ohne Feld bleiben gültig.

    Nächster: test_schema_kurzfelder (andere Quelle);
    nur neu: Schema kennt das Feld nicht (Text oder Zahl rutschen durch) oder lässt false/null nicht zu.
    Ohne Feld gültig, weil die vorhandenen Routinen-Tests Daten ohne das Feld bauen (additiv wie W14 E5).
    """
    daten = dict(gesamt_ampel='gruen', anzahl_routinen=0, handlungsbedarf=[],
        ausgeblieben=[], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[],
        faelle=[], orca_erreichbar=True, orca_grund=None, alle_routinen=[], drift=[],
        nachholen_7d=dict(puenktlich=0, nachgeholt=0, uebersprungen=0, fehlgeschlagen=0, nicht_messbar=0))
    ce.schema_pruefen('routinen', daten)
    for wert in (True, False, None):
        ce.schema_pruefen('routinen', dict(daten, faelle_gleich=wert))
    for falsch in ('true', 1, 0, []):
        with pytest.raises(ValueError):
            ce.schema_pruefen('routinen', dict(daten, faelle_gleich=falsch))


# ---------------------------------------------------------------------------
# W14 E8 (Vertrag in tests/test_cockpit_detail_w14.py): `graph` je Lauf `lauf_id`, im Schema optional.

def test_graph_lauf_kennung_im_schema_optional():
    """W14 E8 Punkt 1.2: alte Hüllen ohne `lauf_id` bleiben gültig; ein vorhandenes `lauf_id` ist Text.

    Nächster: test_faelle_gleich_im_schema_nullable (andere Quelle);
    nur neu: das Feld ist Pflicht (alte Hülle ungültig) oder dem Schema unbekannt (Zahl, null rutschen durch).
    """
    lauf = {"welle": "ticket-7", "quittungen": 1, "juengster_start": "2026-12-01T00:00:00+00:00", "stand": "laeuft",
            "text": "D:/x: läuft", "ticket": 7}
    daten = {"worktrees": 1, "quittungen": 1, "laeufe": [lauf]}
    ce.schema_pruefen("graph", daten)
    ce.schema_pruefen("graph", dict(daten, laeufe=[dict(lauf, lauf_id="abc")]))
    for falsch in (5, None, ["abc"]):
        with pytest.raises(ValueError):
            ce.schema_pruefen("graph", dict(daten, laeufe=[dict(lauf, lauf_id=falsch)]))


@pytest.mark.parametrize('aelterer', ['zeitgrenze', 'erfolg'])
def test_w16_aelterer_lauf_ueberschreibt_neueren_nicht(w16_welt, monkeypatch, aelterer):
    # Nachbar: test_w16_alter_lauf_schreibt_neuen_preisteil; dort endet kein
    # spaeter begonnener Quellenlauf vor dem alten.
    from concurrent.futures import ThreadPoolExecutor
    import cockpit_realkosten as rk
    import cockpit_realkosten_quelle as rq
    from test_cockpit_claude_verbrauch import JETZT
    gelesen, frei = threading.Event(), threading.Event()
    def prozess(befehl, **kw):
        d = rq.lesen(jetzt=JETZT)
        d['indiz']['hinweis'] = befehl[0]
        if befehl == ['alter Lauf']:
            gelesen.set()
            assert frei.wait(10), 'Quelle nicht freigegeben'
            if aelterer == 'zeitgrenze':
                raise subprocess.TimeoutExpired(befehl, ce.ZEITGRENZE_S)
        kw['stdout'].write(json.dumps(d).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    frueh, spaet = '2026-12-21T12:00:00+01:00', '2026-12-21T12:00:30+01:00'
    # Die Uhr des alten Laufs geht weiter: beim Schreiben ist `spaet` vorbei.
    alte_uhr = iter([frueh])
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(ce.sammeln_quelle, 'realkosten', ['alter Lauf'], w16_welt.ziel,
                          uhr=lambda: next(alte_uhr, '2026-12-21T12:01:00+01:00'))
        try:
            assert gelesen.wait(10)
            ce.sammeln_quelle('realkosten', ['neuer Lauf'], w16_welt.ziel, uhr=lambda: spaet)
            assert rk.ausfuehren(['aufladung', 'Command Code', JETZT.date().isoformat(), '25'])[0] == 0
        finally:
            frei.set()
        aus = job.result(10)
    h = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert aus == h
    assert (h['versuch_um'], h['zustand'], h['fehler']) == (spaet, 'ok', None)
    assert h['daten']['indiz']['hinweis'] == 'neuer Lauf'
    assert h['daten']['preisliste']['kosten']['bekannt_eur'] == 42
    assert rq.PREIS_WARNUNG in h['daten']['kacheln']['rk_bringt']['pillen']


def test_w16_guter_lauf_schlaegt_spaeteren_ausfall(w16_welt, monkeypatch):
    # Nachbar: test_w16_aelterer_lauf_ueberschreibt_neueren_nicht; dort ist der
    # spaeter begonnene Lauf gegluckt, hier scheitert er.
    import cockpit_realkosten_quelle as rq
    from test_cockpit_claude_verbrauch import JETZT
    frueh, spaet = '2026-12-21T12:00:00+01:00', '2026-12-21T12:00:30+01:00'
    daten = rq.lesen(jetzt=JETZT)
    def prozess(befehl, **kw):
        if befehl == ['Ausfall']:
            raise subprocess.TimeoutExpired(befehl, ce.ZEITGRENZE_S)
        daten['indiz']['hinweis'] = befehl[0]
        kw['stdout'].write(json.dumps(daten).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    def lauf(befehl, zeit):
        beginn = iter([zeit])  # Danach geht die Uhr weiter, wie eine echte.
        return ce.sammeln_quelle('realkosten', [befehl], w16_welt.ziel,
                                 uhr=lambda: next(beginn, '2026-12-21T12:01:00+01:00'))
    assert lauf('Ausfall', spaet)['zustand'] == 'ausgefallen'
    h = lauf('guter Lauf', frueh)
    assert h == json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert (h['versuch_um'], h['zustand'], h['fehler']) == (frueh, 'ok', None)
    assert h['daten']['indiz']['hinweis'] == 'guter Lauf'
    # Scheitert beim ueberholten Lauf der Preisschritt, ist der Ausfall nicht
    # aelter als der Versuch, den die Huelle nennt.
    assert lauf('neuer Lauf', spaet)['zustand'] == 'ok'
    def kaputt(*a, **kw):
        raise ValueError('Preisteil kaputt')
    monkeypatch.setattr(rq, 'preisteil_einsetzen', kaputt)
    h = lauf('alter Lauf', frueh)
    assert (h['versuch_um'], h['zustand'], h['fehler']['seit']) == (spaet, 'ausgefallen', spaet)


def test_w16_zukunfts_zeit_friert_kosten_nicht_ein(w16_welt, monkeypatch):
    # Nachbar: test_w16_aelterer_lauf_ueberschreibt_neueren_nicht; dort liegt der
    # spaetere Versuch vor „jetzt“, hier danach (Uhr wurde zurueckgestellt).
    import cockpit_realkosten_quelle as rq
    from test_cockpit_claude_verbrauch import JETZT
    alt = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    ce.json_schreiben(w16_welt.pfad, {**alt, 'versuch_um': '2026-12-21T18:00:00+01:00'})
    neu = rq.lesen(jetzt=JETZT)
    neu['indiz']['hinweis'] = 'neuer Lauf'
    def prozess(befehl, **kw):
        kw['stdout'].write(json.dumps(neu).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    jetzt = '2026-12-21T12:00:00+01:00'
    h = ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel, uhr=lambda: jetzt)
    assert h == json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert (h['versuch_um'], h['zustand'], h['daten']['indiz']['hinweis']) == (jetzt, 'ok', 'neuer Lauf')


def test_w16_preisfehler_startet_quelle_nicht(w16_welt, monkeypatch):
    # Nachbar: test_w16_preisschritt_kippt_nur_realkosten prueft nur den Ausfall,
    # nicht, ob die Quelle trotzdem laeuft.
    import cockpit_realkosten_quelle as rq
    vorher = json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    laeufe = []
    def prozess(befehl, **kw):
        laeufe.append(befehl)
        kw['stdout'].write(json.dumps(vorher['daten']).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    def kaputt(**kw):
        raise OSError('erfunden: Liste gesperrt')
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    monkeypatch.setattr(rq, 'preisteil', kaputt)
    h = ce.sammeln_quelle('realkosten', ['Test-Quelle'], w16_welt.ziel)
    assert laeufe == []
    assert h == json.loads(w16_welt.pfad.read_text(encoding='utf-8'))
    assert (h['zustand'], h['erzeugt_um'], h['daten']) == ('ausgefallen', vorher['erzeugt_um'], vorher['daten'])
    assert h['fehler']['text'] == 'Preisteil: erfunden: Liste gesperrt'


def test_leitstand_alte_huelle_ohne_neue_felder(tmp_path, monkeypatch):
    """Nachbar: test_routinen_alte_huelle_alten_vertrags_ist_ein_takt_ausfall_dann_ok (anderer Vertrag,
    dort ist ein Takt Ausfall gewollt); nur neu: die Hülle von vor E4 verwirft den letzten guten Stand
    und die Quelle wird nicht abgefragt.
    """
    woche = {"tage7": [], "wochen9": []}
    neu = {"stand_tag": "2026-11-29", "offen_gesamt": 1, "datei": {"fehler": None, "hinweise": []},
           "schwerpunkte": [], "wartet": None, "wartet_grund": "Probe", "ausserhalb": woche,
           "ohne_nummer": {"tage7": 0, "wochen9": 0}, "hinweise": [], "nicht_eingeordnet": [],
           "initiativen": [{"nr": 10, "titel": "Vorhaben 10", "text": "", "rolle": "Ticket", "eltern": None,
               "bereich": None, "dringlichkeit": None, "fokus": {}, "angelegt": ZEIT, "geaendert": ZEIT,
               "blockiert_von": [], "fertig": 0, "gesamt": 0, "geschlossen7": 0, "abnahme": None,
               "unter": [], "wf": None, "wm": None, **woche}]}
    alt = json.loads(json.dumps(neu))
    del alt["nicht_eingeordnet"], alt["initiativen"][0]["abnahme"]
    pfad = tmp_path / "assets/daten/leitstand.json"
    antwort, aufrufe = [None], []

    def prozess(befehl, **kw):
        aufrufe.append(befehl)
        if antwort[0] is None:
            return subprocess.CompletedProcess(befehl, 1)
        kw["stdout"].write(json.dumps(antwort[0]).encode("utf-8"))
        return subprocess.CompletedProcess(befehl, 0)

    def lauf(bestand=None):
        if bestand is not None:
            ce.json_schreiben(pfad, dict(schema=1, quelle="leitstand", erzeugt_um=ZEIT, versuch_um=ZEIT,
                                         zustand="ok", dauer_s=0.1, fehler=None, daten=bestand))
        return ce.sammeln_quelle("leitstand", ["Quelle"], tmp_path, uhr=lambda: ZEIT)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    # Zwei Ausfälle hintereinander: der alte Stand bleibt, unverändert und ohne erfundene Felder.
    for h in (lauf(alt), lauf()):
        assert (h["zustand"], h["fehler"]["art"], h["erzeugt_um"]) == ("ausgefallen", "exit", ZEIT), h["fehler"]
        assert h["daten"] == alt
    assert len(aufrufe) == 2
    # Frisch gesammelte Daten brauchen beide Felder; der alte Stand bleibt.
    antwort[0] = alt
    h = lauf()
    assert (h["zustand"], h["fehler"]["art"], h["daten"]) == ("ausgefallen", "ungueltig", alt)
    antwort[0] = neu
    h = lauf()
    assert (h["zustand"], h["daten"]) == ("ok", neu)
    # Jeder andere Formfehler der alten Hülle bleibt ein Fehler: auch nur eines der Felder zu wenig.
    ohne_abnahme = dict(neu, initiativen=alt["initiativen"])
    ohne_hinweis = {k: v for k, v in neu.items() if k != "nicht_eingeordnet"}
    for kaputt in (ohne_abnahme, ohne_hinweis, dict(alt, offen_gesamt="1")):
        vorher = len(aufrufe)
        h = lauf(kaputt)
        assert h["fehler"]["text"].startswith("Alte Hülle nicht lesbar"), h["fehler"]
        assert h["daten"] is None and len(aufrufe) == vorher


def test_leitstand_startet_nach_wartende(tmp_path, monkeypatch):
    """W18: `leitstand` liest die fertige Wartende-Hülle desselben Laufs, auch bei Einzelauswahl."""
    gestartet = []

    def prozess(befehl, **kwargs):
        if befehl[0] != "leitstand":
            gestartet.append(("wartende", None))
        else:
            pfad = Path(befehl[befehl.index("--wartende-datei") + 1]) if "--wartende-datei" in befehl else None
            gestartet.append(("leitstand", pfad and json.loads(pfad.read_text(encoding="utf-8"))["versuch_um"]))
        return subprocess.CompletedProcess(befehl, 1)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    # Alte Hülle eines früheren Laufs: sie darf nicht gelesen werden, bevor `wartende` neu geschrieben hat.
    (tmp_path / "assets/daten").mkdir(parents=True)
    alt = "2026-01-01T00:00:00+00:00"
    ce.json_schreiben(tmp_path / "assets/daten/wartende.json", {"schema": 1, "quelle": "wartende",
        "erzeugt_um": None, "versuch_um": alt, "zustand": "ausgefallen", "dauer_s": 0.0, "daten": None,
        "fehler": {"art": "exit", "text": "Probe", "seit": alt}})
    index = ce.sammeln(tmp_path, {"leitstand": ["leitstand"]}, uhr=lambda: ZEIT)
    assert gestartet == [("wartende", None), ("leitstand", ZEIT)]
    assert index["quellen"] == ["leitstand", "wartende"]
    # Nicht ersetzbare Wartende-Hülle: die alte Datei wird nicht weitergereicht.
    gestartet.clear()
    echt = ce.json_schreiben

    def gesperrt(pfad, daten):
        if Path(pfad).name == "wartende.json":
            raise PermissionError("Probe")
        echt(pfad, daten)

    monkeypatch.setattr(ce, "json_schreiben", gesperrt)
    ce.sammeln(tmp_path, {"leitstand": ["leitstand"], "wartende": ["wartende"]}, uhr=lambda: ZEIT)
    assert gestartet == [("wartende", None), ("leitstand", None)]
