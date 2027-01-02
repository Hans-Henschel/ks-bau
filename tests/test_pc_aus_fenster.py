"""Fenster-Kern und Systemgrenzen ohne Fenster und ohne echte Prozesse."""

import argparse
import heapq
import json
from types import SimpleNamespace

import pytest

from scripts import pc_aus_fenster as fenster

UNBESTAETIGT = (
    'Abbruch gesendet — Erfolg nicht bestätigbar. '
    'Erscheint eine Windows-Warnung: shutdown /a ausführen.')


@pytest.fixture(autouse=True)
def keine_echte_wirkung(monkeypatch):
    def verboten(*args, **kwargs):
        pytest.fail('Test versucht einen echten Prozess zu starten')
    monkeypatch.setattr(fenster.subprocess, 'run', verboten)
    monkeypatch.setattr(fenster.subprocess, 'Popen', verboten)


@pytest.mark.parametrize('name, mit_konsole, wechsel', [
    ('pythonw.exe', True, True),
    ('PyThOnW.ExE', True, True),
    ('pythonw.exe', False, False),
    ('python.exe', True, False),
])
def test_konsolen_python(tmp_path, name, mit_konsole, wechsel):
    exe = str(tmp_path / name)
    konsole = tmp_path / 'python.exe'
    if mit_konsole:
        konsole.touch()
    assert fenster.konsolen_python(exe) == (str(konsole) if wechsel else exe)


@pytest.mark.parametrize('werte, erwartet', [
    (('', '', ''), []),
    (('02:30', '', '2'), ['--spaetestens', '02:30', '--unter', '2']),
    (('', '240', ''), ['--nach-minuten', '240']),
    ((' 02:30 ', ' 12 ', ' 3 '), ['--spaetestens', '02:30', '--nach-minuten', '12', '--unter', '3']),
])
def test_wert_aufbereitung(werte, erwartet):
    assert fenster.schalter_aus_werten(*werte) == erwartet


@pytest.mark.parametrize('werte', [
    ('2:30', '', ''), ('24:00', '', ''), ('12:60', '', ''),
    ('', '0', ''), ('', '-2', ''), ('', '1.2', ''), ('', '', '0'), ('', '', 'nan'),
])
def test_ungueltige_werte(werte):
    with pytest.raises((ValueError, argparse.ArgumentTypeError)):
        fenster.schalter_aus_werten(*werte)


def test_keine_vorbelegte_frist_ohne_datei(tmp_path):
    assert fenster.werte_lesen(tmp_path / 'fehlt.json') == ['', '', '']


def test_gemerkte_werte_ohne_start(tmp_path, monkeypatch):
    monkeypatch.setattr(fenster.subprocess, 'Popen', lambda *a, **k: pytest.fail('kein Start beim Lesen'))
    pfad = tmp_path / 'werte.json'
    pfad.write_text(json.dumps(['02:30', '', '2']), encoding='utf-8')
    assert fenster.werte_lesen(pfad) == ['02:30', '', '2']


@pytest.mark.parametrize('daten', ['{}', '{', '["01:00"]', '[1, "", ""]', '["25:00", "", ""]'])
def test_defekte_werte_werden_gemeldet(tmp_path, daten):
    pfad = tmp_path / 'werte.json'
    pfad.write_text(daten, encoding='utf-8')
    with pytest.raises((ValueError, argparse.ArgumentTypeError)):
        fenster.werte_lesen(pfad)


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize('kommando, laeuft', [
    pytest.param('python "X:/eigener Ordner/pc_aus_wenn_fertig.py" --unter 2', True,
                 id='skriptpfad-mit-leerzeichen'),
    ('python scripts/pc_aus_fenster.py', False),
    ('python scripts/test_pc_aus_wenn_fertig.py', False),
])
def test_zweitstart_sperre(monkeypatch, kommando, laeuft):
    monkeypatch.setattr(fenster.pc, 'prozesse_holen', lambda: [dict(Name='python.exe', CommandLine=kommando)])
    assert fenster.skript_laeuft() is laeuft


@pytest.mark.parametrize('kommando', [None, ''])
def test_fremdes_python_ohne_kommandozeile_sperrt_nicht(monkeypatch, kommando, capsys):
    monkeypatch.setattr(fenster.pc, 'prozesse_holen', lambda: [
        dict(Name='python.exe', CommandLine=kommando)])
    assert fenster.skript_laeuft() is False
    if kommando is None:
        assert 'kein Nachweis eines Aus-Skripts' in capsys.readouterr().err


@pytest.mark.parametrize('umgekehrt', [False, True])
def test_unlesbares_python_verdeckt_keinen_belegten_zweitstart(monkeypatch, umgekehrt):
    prozesse = [dict(Name='python.exe', CommandLine=None),
                dict(Name='python.exe', CommandLine='python scripts/pc_aus_wenn_fertig.py')]
    monkeypatch.setattr(fenster.pc, 'prozesse_holen', lambda: prozesse[::-1] if umgekehrt else prozesse)
    assert fenster.skript_laeuft() is True


@pytest.mark.parametrize('code', [0, 1116, 5])
def test_abbruch_schreibt_utc_und_ruft_a_auch_ohne_lauf(tmp_path, monkeypatch, code):
    aufrufe = []
    pfad = tmp_path / 'runtime' / 'stopp.flag'
    def abbrechen():
        assert pfad.exists()  # Reihenfolge schließt den Shutdown-Wettlauf.
        aufrufe.append('/a')
        return SimpleNamespace(returncode=code, stdout='', stderr='fake')
    monkeypatch.setattr(fenster.pc, 'shutdown_abbrechen', abbrechen)
    if code == 5:
        with pytest.raises(OSError, match='shutdown /a'):
            fenster.abbrechen(pfad)
    else:
        fenster.abbrechen(pfad)
    assert aufrufe == ['/a']
    assert fenster.pc.stopp_lesen(pfad).utcoffset().total_seconds() == 0
    assert pfad.exists()


def test_abbruch_ruft_a_trotz_schreibfehler(tmp_path, monkeypatch):
    aufrufe = []
    pfad = tmp_path / 'kein_ordner'
    pfad.write_text('Datei statt Ordner', encoding='utf-8')
    monkeypatch.setattr(fenster.pc, 'shutdown_abbrechen', lambda: (
        aufrufe.append('/a'), SimpleNamespace(returncode=0, stdout='', stderr=''))[1])
    with pytest.raises(OSError, match='Stopp-Datei nicht geschrieben'):
        fenster.abbrechen(pfad / 'stopp.flag')
    assert aufrufe == ['/a']


class TkFake:
    """Tatsächliche main-Callbacks ohne Anzeige; virtuelle after-Uhr statt Schlaf."""

    def __init__(self):
        self.now = 0
        self.aufgaben = []
        self.nummer = 0
        self.buttons = {}
        self.entries = []
        self.status = None

    def title(self, *args):
        pass

    def mainloop(self):
        pass

    def after(self, ms, funktion):
        self.nummer += 1
        heapq.heappush(self.aufgaben, (self.now + ms, self.nummer, funktion))

    def bis(self, ms):
        while self.aufgaben and self.aufgaben[0][0] <= ms:
            self.now, _, funktion = heapq.heappop(self.aufgaben)
            funktion()
        self.now = ms

    def widget(self, parent=None, **kw):
        w = SimpleNamespace(grid=lambda **k: None, value=kw.get('value', ''))
        w.set = lambda value: setattr(w, 'value', value)
        w.get = lambda: w.value
        w.insert = lambda pos, value: w.set(value)
        if 'command' in kw:
            self.buttons[kw['text']] = kw['command']
        if 'value' in kw:
            self.status = w
        return w

    def entry(self, *args, **kwargs):
        w = self.widget(*args, **kwargs)
        self.entries.append(w)
        return w


@pytest.fixture
def ui(tmp_path, monkeypatch):
    root = TkFake()
    monkeypatch.setattr(fenster.tk, 'Tk', lambda: root)
    for name in ('Label', 'Button', 'StringVar'):
        monkeypatch.setattr(fenster.tk, name, root.widget)
    monkeypatch.setattr(fenster.tk, 'Entry', root.entry)
    monkeypatch.setattr(fenster.time, 'monotonic', lambda: root.now / 1000)
    monkeypatch.setattr(fenster.threading, 'Thread', lambda target, **kw: SimpleNamespace(start=target))
    monkeypatch.setattr(fenster, 'WERTE_DATEI', tmp_path / 'werte.json')
    monkeypatch.setattr(fenster, 'werte_lesen', lambda: ['', '', ''])
    root.skript_laeuft = fenster.skript_laeuft
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: False)
    monkeypatch.setattr(fenster, 'abbrechen', lambda: None)
    root.starts = []
    root.kinder = []
    def popen(args, **kwargs):
        root.starts.append((args, kwargs))
        kind = SimpleNamespace(poll=lambda: None)
        root.kinder.append(kind)
        return kind
    monkeypatch.setattr(fenster.subprocess, 'Popen', popen)
    # Auf Nicht-Windows ebenfalls reine Callback-Tests, kein echter Prozess.
    monkeypatch.setattr(fenster.subprocess, 'CREATE_NEW_CONSOLE', 16, raising=False)
    return root


def test_main_start_ohne_15_sekunden_verzug_und_kein_zweitstart(ui, monkeypatch):
    monkeypatch.setattr(fenster, 'konsolen_python', lambda: 'konsolen-python.exe')
    fenster.main()
    assert not ui.starts
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1
    args, kw = ui.starts[0]
    assert args[0] == 'konsolen-python.exe'
    assert '--start-zeit' in args
    assert fenster.pc.startzeit(args[-1]).utcoffset().total_seconds() == 0
    assert kw['creationflags'] == fenster.subprocess.CREATE_NEW_CONSOLE
    ui.buttons['Start']()
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1
    assert 'kein Zweitstart' in ui.status.get()


@pytest.mark.parametrize('laeuft', [False, True])
def test_main_gescheiterter_abbruch_wird_nicht_bestaetigt(ui, monkeypatch, capsys, laeuft):
    def defekt():
        raise OSError('shutdown /a: 5: Zugriff verweigert')
    monkeypatch.setattr(fenster, 'abbrechen', defekt)
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: laeuft)
    fenster.main()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert 'Abgebrochen' not in ui.status.get()
    assert 'shutdown /a: 5: Zugriff verweigert' in capsys.readouterr().err
    assert ui.status.get() == UNBESTAETIGT
    ui.bis(fenster.ABBRUCH_HINWEIS_MS)
    assert ui.status.get() == UNBESTAETIGT
    assert 'Abgebrochen' not in ui.status.get()
    # Ein neuer, erfolgreicher Versuch muss den alten Fehler zurücksetzen.
    monkeypatch.setattr(fenster, 'abbrechen', lambda: None)
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: False)
    ui.buttons['Abbrechen']()
    ui.bis(ui.now + fenster.ERGEBNIS_TAKT_MS)
    # Auch ein fehlerfreier Versuch hat ohne eigenes Kind keinen Exit-Beleg.
    assert ui.status.get() == UNBESTAETIGT


def test_main_abbruch_fragt_nach_einmaligem_fehler_erneut(ui, monkeypatch):
    antworten = iter([OSError('einmal defekt'), False, False])
    def lesen():
        wert = next(antworten)
        if isinstance(wert, Exception):
            raise wert
        return wert
    monkeypatch.setattr(fenster, 'skript_laeuft', lesen)
    fenster.main()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert 'unbekannt' in ui.status.get()
    ui.bis(fenster.FENSTER_TAKT_MS + 2 * fenster.ERGEBNIS_TAKT_MS)
    assert ui.status.get() == UNBESTAETIGT
    ui.buttons['Start']()
    ui.bis(ui.now + fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1


def test_main_abbruch_unbekannt_nach_30_s_kein_stiller_startverlust(ui, monkeypatch):
    def defekt():
        raise OSError('CIM fehlt')
    monkeypatch.setattr(fenster, 'skript_laeuft', defekt)
    fenster.main()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ABBRUCH_HINWEIS_MS)
    assert ui.status.get() == UNBESTAETIGT
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: False)
    ui.buttons['Start']()
    ui.bis(ui.now + fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1


def test_main_ungueltige_gemerkte_uhrzeit_oeffnet_leeres_fenster(ui, monkeypatch):
    def lesen():
        raise argparse.ArgumentTypeError('25:00')
    monkeypatch.setattr(fenster, 'werte_lesen', lesen)
    fenster.main()
    assert 'Werte nicht lesbar' in ui.status.get()
    assert [w.get() for w in ui.entries] == ['', '', '']
    assert not ui.starts


def test_main_abbruch_vor_start_ergebnis_startet_nichts(ui):
    fenster.main()
    ui.buttons['Start']()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert not ui.starts


def test_main_start_und_neustart_trotz_fremdem_unlesbarem_python(ui, monkeypatch):
    monkeypatch.setattr(fenster, 'skript_laeuft', ui.skript_laeuft)
    monkeypatch.setattr(fenster.pc, 'prozesse_holen', lambda: [
        dict(Name='python.exe', CommandLine=None)])
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1
    # Der gehaltene Kind-Griff sperrt auch bei fehlender CIM-Kommandozeile.
    ui.buttons['Start']()
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1
    assert 'kein Zweitstart' in ui.status.get()
    ui.kinder[0].poll = lambda: 0
    ui.buttons['Abbrechen']()
    ui.bis(3 * fenster.ERGEBNIS_TAKT_MS)
    assert ui.status.get() == UNBESTAETIGT
    ui.buttons['Start']()
    ui.bis(4 * fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 2


def test_main_abbruch_bestaetigt_nicht_vor_ende_des_gehaltenen_kindes(ui):
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    ui.buttons['Abbrechen']()
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    assert ui.status.get() == 'Abbruch läuft'
    ui.kinder[0].poll = lambda: 0
    ui.bis(fenster.FENSTER_TAKT_MS + 3 * fenster.ERGEBNIS_TAKT_MS)
    assert 'Neustart möglich' in ui.status.get()


@pytest.mark.parametrize('code', [0, 1])
@pytest.mark.parametrize('abbruch_fehler', [False, True])
def test_main_abbruch_erfolg_braucht_kind_exit_null(ui, monkeypatch, code, abbruch_fehler):
    if abbruch_fehler:
        def defekt():
            raise OSError('shutdown /a fehlgeschlagen')
        monkeypatch.setattr(fenster, 'abbrechen', defekt)
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    ui.buttons['Abbrechen']()
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    assert ui.status.get() == (UNBESTAETIGT if abbruch_fehler else 'Abbruch läuft')
    ui.kinder[0].poll = lambda: code
    ui.bis(fenster.FENSTER_TAKT_MS + 3 * fenster.ERGEBNIS_TAKT_MS)
    if code == 0 and not abbruch_fehler:
        assert ui.status.get() == 'Abgebrochen. Neustart möglich.'
    else:
        assert ui.status.get() == UNBESTAETIGT
        assert 'Abgebrochen' not in ui.status.get()


def test_main_fremdes_skript_ohne_exit_beleg_nicht_bestaetigt(ui, monkeypatch):
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: True)
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert not ui.starts
    ui.buttons['Abbrechen']()
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: False)
    ui.bis(fenster.FENSTER_TAKT_MS + 3 * fenster.ERGEBNIS_TAKT_MS)
    assert ui.status.get() == UNBESTAETIGT


def test_main_abbruch_ohne_je_gesehenes_eigenes_kind_nicht_bestaetigt(ui):
    fenster.main()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    assert not ui.starts
    assert ui.status.get() == UNBESTAETIGT


@pytest.mark.parametrize('vorher_abgebrochen', [False, True])
@pytest.mark.parametrize('fremd_gesehen', [False, True])
def test_main_alter_exit_null_bestaetigt_keinen_neuen_abbruch(
        ui, monkeypatch, vorher_abgebrochen, fremd_gesehen):
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    if vorher_abgebrochen:
        ui.buttons['Abbrechen']()
    ui.kinder[0].poll = lambda: 0
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    if vorher_abgebrochen:
        assert ui.status.get() == 'Abgebrochen. Neustart möglich.'
    if fremd_gesehen:
        monkeypatch.setattr(fenster, 'skript_laeuft', lambda: True)
        ui.buttons['Start']()
        ui.bis(ui.now + fenster.ERGEBNIS_TAKT_MS)
        assert 'kein Zweitstart' in ui.status.get()
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: False)
    ui.buttons['Abbrechen']()
    ui.bis(ui.now + fenster.ERGEBNIS_TAKT_MS)
    assert len(ui.starts) == 1
    assert ui.status.get() == UNBESTAETIGT


def test_main_beendetes_kind_wird_auch_ohne_abfrage_zurueckgesetzt(ui):
    fenster.main()
    ui.buttons['Start']()
    ui.bis(fenster.ERGEBNIS_TAKT_MS)
    poll_aufrufe = []
    def beendet():
        poll_aufrufe.append(0)
        return 0
    ui.kinder[0].poll = beendet
    ui.bis(2 * fenster.ERGEBNIS_TAKT_MS)
    assert poll_aufrufe == [0]
    ui.buttons['Abbrechen']()
    ui.bis(3 * fenster.ERGEBNIS_TAKT_MS)
    assert poll_aufrufe == [0]  # Kein alter Kind-Bezug im Abbruch oder im nächsten UI-Takt.
    assert ui.status.get() == UNBESTAETIGT


def test_main_stoppdatei_fehler_hinweis_nennt_shutdown_a(ui, monkeypatch, capsys):
    def defekt():
        raise OSError('Stopp-Datei nicht geschrieben')
    monkeypatch.setattr(fenster, 'abbrechen', defekt)
    monkeypatch.setattr(fenster, 'skript_laeuft', lambda: True)
    fenster.main()
    ui.buttons['Abbrechen']()
    ui.bis(fenster.ABBRUCH_HINWEIS_MS)
    assert ui.status.get() == UNBESTAETIGT
    assert 'Stopp-Datei nicht geschrieben' in capsys.readouterr().err
    assert 'Abgebrochen' not in ui.status.get()
