"""W13 E8b-3/4: echter Formular-Kern, Systemgrenzen ohne Fenster/COM.

V5: Auftrag erlaubt getrennte Dateiprozesse statt xdist-Lastprobe; kein -n.
Kein echter Orca-/Langfuse-Aufruf, alle Zahlungen sind erfunden.
"""
from datetime import date
import json
from types import SimpleNamespace

import pytest

import ablage_zustand as az
import cockpit_eingabe as f
import cockpit_realkosten as rk

HEUTE = date(2027, 1, 5)


@pytest.fixture(autouse=True)
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setattr(rk, '_heute', lambda: HEUTE)
    def verboten(*a, **k):
        pytest.fail('Echte Fenster oder Prozesse sind im Test gesperrt')
    monkeypatch.setattr(f, 'dialog', verboten)
    monkeypatch.setattr(f.subprocess, 'run', verboten)
    return tmp_path


def args(*werte):
    return f.parser_bauen(rk.lade_preisliste(), kind=True).parse_args(list(werte))


def grundlage():
    assert rk.ausfuehren(['abo', 'Command Code', 'A', '10', 'aufladbar'])[0] == 0


@pytest.mark.parametrize('ab', ['01.01.2027', '2027-01-01'])
def test_w16_felder_zu_befehl(ab):
    # Nachbar: test_beispiel13_daten_preiswechsel_und_abweisung; neu: echte Formularfelder.
    assert rk.ausfuehren(['abo', 'Claude', 'A', '100'])[0] == 0
    a = args('abo', 'Claude', 'A', '120', '--ab', ab)
    assert f.felder_zu_befehl(a) == ['abo', 'Claude', 'A', '120', 'ab', '2027-01-01']
    assert f.aktion_ausfuehren(a, rk.lade_preisliste(), lambda t: True) == 0
    liste = rk.lade_preisliste()
    assert [(a['betrag'], a['ab'], a['bis']) for a in liste['abos']] == [
        (100, None, '2026-12-31'), (120, '2027-01-01', None)]
    e = args('ende', json.dumps(['Claude', 'A']), '31.01.2027')
    assert f.felder_zu_befehl(e) == ['ende', 'Claude', 'A', '2027-01-31']
    n = args('abo', f.NEUER_ANBIETER, 'B', '15', '--neuer-anbieter', 'Beispiel', '--aufladbar')
    assert f.felder_zu_befehl(n) == ['abo', 'Beispiel', 'B', '15', 'neu', 'aufladbar']
    with pytest.raises(rk.EingabeAbgewiesen):
        f.datum('31.02.2027')


def test_w16_aufladung_heute(capsys):
    # Nachbar: test_beispiel12_daten_aufladung_und_zurueck; neu: Vorab-Satz im Fensterweg.
    grundlage()
    texte = []
    a = args('aufladung', 'Command Code', '25')
    assert f.aktion_ausfuehren(a, rk.lade_preisliste(), lambda t: (texte.append(t), True)[1]) == 0
    liste = rk.lade_preisliste()
    assert liste['aufladungen'] == [{'anbieter': 'Command Code', 'datum': HEUTE.isoformat(), 'betrag': 25}]
    assert 'ab morgen, nicht heute' in texte[0]
    assert 'nach dem nächsten Takt' in texte[0]
    assert rk.monatskosten(liste, 2027, 1)['anbieter']['Command Code']['aufladungen_eur'] == 25
    assert rk._aufladungen(liste, 'Command Code', rk.fenster(HEUTE)) == []
    assert rk._aufladungen(liste, 'Command Code', rk.fenster(date(2027, 1, 6))) == [25]
    assert f.TAKT_TEXT in capsys.readouterr().out


def test_w16_rueckfrage_doppelte_zahlung(capsys):
    # Nachbar: Beispiel12; neu: Nein ist Erfolg und byte-identische Liste.
    grundlage()
    assert rk.ausfuehren(['aufladung', 'Command Code', HEUTE.isoformat(), '25'])[0] == 0
    pfad = az.pfad(rk.ABLAGE_NAME)
    from pathlib import Path
    vorher = Path(pfad).read_bytes()
    texte = []
    assert f.aktion_ausfuehren(args('aufladung', 'Command Code', '25'), rk.lade_preisliste(),
                             lambda t: (texte.append(t), False)[1]) == 0
    assert 'Wirklich eine zweite Zahlung?' in texte[0]
    assert Path(pfad).read_bytes() == vorher
    assert 'Nichts gespeichert.' in capsys.readouterr().out
    assert f.aktion_ausfuehren(args('aufladung', 'Command Code', '25'), rk.lade_preisliste(), lambda t: True) == 0
    assert len(rk.lade_preisliste()['aufladungen']) == 2


@pytest.mark.parametrize('aktion', ['neu', 'zukunft', 'zurueck'])
def test_w16_rueckfragen_nein(aktion, capsys):
    # Nachbar: doppelte_zahlung; neu: andere Pflicht-Rueckfragen und Kind-Einstieg.
    grundlage()
    vorher = rk.lade_preisliste()
    if aktion == 'neu':
        argv, wort = ['abo', 'Claude', 'Neu', '100'], 'Neuer Abo-Name'
    elif aktion == 'zukunft':
        argv, wort = ['aufladung', 'Command Code', '25', '--zahltag', '06.01.2027'], 'Zukunft'
    else:
        argv, wort = ['zurueck', f.letzte_eingabe(vorher)], f.letzte_eingabe(vorher)
    texte = []
    assert f.aktion_ausfuehren(args(*argv), vorher, lambda t: (texte.append(t), False)[1]) == 0
    assert wort in texte[0]
    assert rk.lade_preisliste() == vorher
    assert 'Nichts gespeichert.' in capsys.readouterr().out


def test_w16_zuruecknehmen(monkeypatch, capsys):
    # Nachbar: Beispiel12; neu: Formular reicht den gesehenen Zeitstempel durch.
    grundlage()
    vorher = rk.lade_preisliste()
    assert rk.ausfuehren(['aufladung', 'Command Code', HEUTE.isoformat(), '25'])[0] == 0
    liste = rk.lade_preisliste()
    a = args('zurueck', f.letzte_eingabe(liste))
    assert f.aktion_ausfuehren(a, liste, lambda t: True) == 0
    assert rk.lade_preisliste() == vorher
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-01-05T12:00:00+00:00')
    assert rk.ausfuehren(['aufladung', 'Command Code', HEUTE.isoformat(), '30'])[0] == 0
    monkeypatch.setattr(f, 'dialog', lambda *a, **k: pytest.fail('Veraltete Ruecknahme darf nicht bestaetigt werden'))
    assert f.main(['--ignore-gooey', 'zurueck', a.letzte]) == 2
    assert rk.lade_preisliste()['aufladungen'][0]['betrag'] == 30
    assert 'Neue letzte Eingabe' in capsys.readouterr().err


def test_w16_unlesbare_liste_gesperrt(monkeypatch):
    # Nachbar: test_preisliste_fehlt_oder_unlesbar; neu: kein Gooey bei Start.
    pfad = az.pfad(rk.ABLAGE_NAME)
    from pathlib import Path
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(pfad).write_text('{kaputt', encoding='utf-8')
    meldungen = []
    monkeypatch.setattr(f, 'dialog', lambda t: meldungen.append(t))
    monkeypatch.setattr(f, 'fenster_starten', lambda l: pytest.fail('Gooey trotz unlesbarer Liste'))
    assert f.main([]) == 2
    assert 'nicht lesbar' in meldungen[0]
    assert Path(pfad).read_text(encoding='utf-8') == '{kaputt'


@pytest.mark.parametrize('tag, monat, verhaeltnis', [
    ('2026-12-20', 'nicht in der Monats-Kachel', 'nur solange'),
    ('2027-01-02', 'in der Monats-Kachel nach', 'nur solange'),
    ('2027-01-05', 'in der Monats-Kachel nach', 'ab morgen, nicht heute'),
    ('2027-01-06', 'in der Monats-Kachel nach', 'erst ab dem Tag nach'),
    ('2027-02-01', 'nicht in der Monats-Kachel', 'erst ab dem Tag nach'),
    ('2026-11-01', 'nicht in der Monats-Kachel', 'nicht im Verhältnis'),
])
def test_w16_wirkung_zahltag(tag, monat, verhaeltnis):
    # Nachbar: Aufladung heute; neu: Monat/Fenster getrennt, kein Rueckdatierungsversprechen.
    grundlage()
    texte = []
    a = args('aufladung', 'Command Code', '30', '--zahltag', tag)
    assert f.aktion_ausfuehren(a, rk.lade_preisliste(), lambda t: (texte.append(t), True)[1]) == 0
    assert monat in texte[0] and verhaeltnis in texte[0]
    assert 'Liste der Detailseite' in texte[0]
    assert rk.lade_preisliste()['aufladungen'][0]['datum'] == tag


@pytest.mark.parametrize('fehlt', ['nein', 'skript', 'pythonw', 'gooey'])
def test_w16_symbol_ziel(welt, monkeypatch, capsys, fehlt):
    # Nachbar: keiner: rg symbol in test_cockpit_realkosten.py ohne Treffer.
    # Neu: kanonischer Hauptklon, Zielpruefung und umgeleiteter Desktop ohne COM.
    fremd = welt / 'fremd'
    monkeypatch.setattr(f, 'systemorte', lambda: SimpleNamespace(fremd_ordner=str(fremd)))
    monkeypatch.setenv('LOCALAPPDATA', str(welt / 'lokal'))
    pythonw, skript = f.symbol_ziele()
    assert skript == fremd.joinpath(*f.KLON_PAAR, 'scripts', 'cockpit_eingabe.py')
    assert pythonw == welt / 'lokal' / 'ks-bau' / 'venv_eingabe' / 'Scripts' / 'pythonw.exe'
    for pfad in (pythonw, pythonw.with_name('python.exe'), skript):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        if pfad != {'skript': skript, 'pythonw': pythonw}.get(fehlt):
            pfad.touch()
    desktop = welt / 'umgeleiteter Desktop'
    monkeypatch.setattr(f, 'desktop_ordner', lambda: desktop)
    aufrufe = []
    def run(argv, **kwargs):
        assert kwargs['stdin'] == f.subprocess.DEVNULL
        aufrufe.append(argv)
        return SimpleNamespace(returncode=1 if fehlt == 'gooey' else 0, stderr='Importfehler')
    monkeypatch.setattr(f.subprocess, 'run', run)
    assert f.main(['symbol']) == (0 if fehlt == 'nein' else 2)
    if fehlt == 'nein':
        assert len(aufrufe) == 2
        command = aufrufe[1][-1]
        assert str(desktop / 'Abo-Preise und Aufladungen.lnk') in command
        assert str(skript) in command and str(pythonw) in command
        assert 'CreateShortcut' in command
    else:
        assert all('powershell.exe' != a[0] for a in aufrufe)
        assert 'Kein Symbol angelegt' in capsys.readouterr().err


def test_w16_help_ohne_gooey_und_fehlendes_paket(monkeypatch, capsys):
    # Nachbar: unlesbare_liste; neu: --help ohne Import, fehlendes Paket laut.
    import builtins
    original = builtins.__import__
    importe = []
    def importieren(name, *a, **k):
        if name == 'gooey':
            importe.append(name)
            raise ModuleNotFoundError('Gooey fehlt')
        return original(name, *a, **k)
    monkeypatch.setattr(builtins, '__import__', importieren)
    with pytest.raises(SystemExit) as exc:
        f.main(['--help'])
    assert exc.value.code == 0 and not importe
    assert 'Abo-Preise' in capsys.readouterr().out
    meldungen = []
    monkeypatch.setattr(f, 'dialog', lambda t: meldungen.append(t))
    assert f.main([]) == 2
    assert importe == ['gooey'] and 'Gooey fehlt' in meldungen[0]


def test_w16_dialog_versteckte_wurzel(monkeypatch):
    # Nachbar: rueckfragen_nein; neu: echte Dialog-Huelle, kein sichtbares Tk-Hauptfenster.
    import tkinter as tk
    from tkinter import messagebox
    aufrufe = []
    root = SimpleNamespace(withdraw=lambda: aufrufe.append('withdraw'),
                           attributes=lambda *a: aufrufe.append('topmost'),
                           destroy=lambda: aufrufe.append('destroy'))
    monkeypatch.setattr(tk, 'Tk', lambda: root)
    def fragen(titel, text, parent):
        assert aufrufe == ['withdraw', 'topmost'] and parent is root
        return False
    monkeypatch.setattr(messagebox, 'askyesno', fragen)
    # Fixture sperrt f.dialog; hier gezielt die echte Funktion wieder binden.
    assert DIALOG('Speichern?', frage=True) is False
    assert aufrufe[-1] == 'destroy'


DIALOG = f.dialog
