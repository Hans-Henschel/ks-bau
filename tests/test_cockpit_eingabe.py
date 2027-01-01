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
    return f.parser_bauen(rk.lade_preisliste()).parse_args(list(werte))


def test_w16_neue_eingabe_im_journal():
    # Nachbar: test_w16_zuruecknehmen; neu: altes Fenster nach Cockpit-Eingabe.
    grundlage()
    for befehl in (['preis', 'Command Code', 'A', '20', 'ab', '2027-01-01'],
                   ['keine-aufladung', 'Command Code', '2027-01'],
                   ['ende', 'Command Code', 'A', '2027-01-31'],
                   ['weiter', 'Command Code', 'A']):
        assert rk.ausfuehren(befehl)[0] == 0
        if befehl[0] != 'ende':
            assert f.befehl_anzeige(befehl) == 'Eingabe im Cockpit'
            assert 'Eingabe im Cockpit' in '\n'.join(f.lesbare_liste(rk.lade_preisliste()))
    zeit = rk.lade_preisliste()['journal'][-1]['zeit']
    assert rk.ausfuehren(['zuruecknehmen', zeit])[0] == 0
    assert 'Eingabe im Cockpit' in f.letzte_eingabe(rk.lade_preisliste())
    assert f.befehl_anzeige(['zukuenftige-aktion']) == 'Eingabe im Cockpit'
    assert args('zurueck').aktion == 'zurueck'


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
    e = args('ende', 'Claude · A', '31.01.2027')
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
        argv, wort = ['zurueck'], f.letzte_eingabe(vorher)
    texte = []
    assert f.aktion_ausfuehren(args(*argv), vorher, lambda t: (texte.append(t), False)[1]) == 0
    assert wort in texte[0]
    assert rk.lade_preisliste() == vorher
    assert 'Nichts gespeichert.' in capsys.readouterr().out


def test_w16_zuruecknehmen(monkeypatch, capsys):
    # Nachbar: Beispiel12; neu: dasselbe offene Formular, frische Frage und Schloss-Rennen.
    grundlage()
    vorher = rk.lade_preisliste()
    parser = f.parser_bauen(vorher)
    a = parser.parse_args(['zurueck'])
    assert f.aktion_ausfuehren(parser.parse_args(['aufladung', 'Command Code', '25']),
                             vorher, lambda t: True) == 0
    fragen = []
    assert f.aktion_ausfuehren(a, vorher, lambda t: (fragen.append(t), True)[1]) == 0
    assert '25,00 €' in fragen[0]
    assert rk.lade_preisliste() == vorher
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-01-05T12:00:00+00:00')
    assert rk.ausfuehren(['aufladung', 'Command Code', HEUTE.isoformat(), '30'])[0] == 0
    def fremde_eingabe(text):
        assert '30,00 €' in text
        monkeypatch.setattr(rk, '_jetzt', lambda: '2027-01-05T12:01:00+00:00')
        assert rk.ausfuehren(['aufladung', 'Command Code', HEUTE.isoformat(), '40'])[0] == 0
        return True
    monkeypatch.setattr(f, 'dialog', lambda text, **kw: fremde_eingabe(text))
    assert f.main(['--ignore-gooey', 'zurueck']) == 2
    assert [z['betrag'] for z in rk.lade_preisliste()['aufladungen']] == [30, 40]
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
    import wurzeln
    monkeypatch.setattr(wurzeln, 'systemorte', lambda: SimpleNamespace(fremd_ordner=str(fremd)))
    monkeypatch.setenv('LOCALAPPDATA', str(welt / 'lokal'))
    pythonw, skript = f.symbol_ziele()
    assert skript == fremd.joinpath(*wurzeln.KLON_PAAR, 'scripts', 'cockpit_eingabe.py')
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


def test_w16_formular_frisch(monkeypatch, capsys):
    # Nachbar: felder_zu_befehl; neu: Seed-Start nach Schreiben, ohne Fenster/Import.
    import builtins
    original = builtins.__import__
    def importieren(name, *a, **k):
        assert name != 'gooey', 'Seed-Start darf Gooey nicht importieren'
        return original(name, *a, **k)
    monkeypatch.setattr(builtins, '__import__', importieren)
    grundlage()
    assert f.main(['gooey-seed-ui', '--ignore-gooey']) == 0
    vorher = json.loads(capsys.readouterr().out)
    assert f.aktion_ausfuehren(args('abo', f.NEUER_ANBIETER, 'A · B', '15',
                                  '--neuer-anbieter', 'Beispiel', '--aufladbar'),
                             rk.lade_preisliste(), lambda t: True) == 0
    capsys.readouterr()
    assert f.main(['gooey-seed-ui', '--ignore-gooey']) == 0
    nachher = json.loads(capsys.readouterr().out)
    assert 'Beispiel' not in vorher['anbieter']
    assert 'Beispiel' in nachher['anbieter']
    assert 'Beispiel' in nachher['aufladbarer_anbieter']
    assert any('A · B' in wert for wert in nachher['abo'])
    assert 'Command Code' in nachher['aufladbarer_anbieter']
    assert f.NEUER_ANBIETER not in nachher['aufladbarer_anbieter']
    for wert in nachher['abo']:
        if 'Beispiel' in wert:
            assert f.felder_zu_befehl(args('ende', wert, '31.01.2027')) == [
                'ende', 'Beispiel', 'A · B', '2027-01-31']


def test_w16_leere_auswahl_bleibt_dynamisch(monkeypatch):
    # Nachbar: formular_frisch; neu: Gooey macht leere choices sonst zum Textfeld.
    # Nur die Bibliotheksgrenze ist ersetzt; der echte Fenster-Parser wird gebaut.
    import argparse
    import sys
    class WidgetGroup(argparse._ArgumentGroup):
        # Wie GooeyArgumentGroup: auch eigene Gruppen nehmen widget entgegen.
        def add_argument(self, *a, **kw):
            widget = kw.pop('widget', None)
            optionen = kw.pop('gooey_options', {})
            feld = super().add_argument(*a, **kw)
            feld.gooey_options = optionen
            feld.widget = widget
            return feld
    class GooeyParser(argparse.ArgumentParser):
        def add_argument_group(self, *a, **kw):
            gruppe = WidgetGroup(self, *a, **kw)
            self._action_groups.append(gruppe)
            return gruppe
    gebaut = []
    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', lambda p: gebaut.append(p))
    monkeypatch.setitem(sys.modules, 'gooey', SimpleNamespace(
        Gooey=lambda **kw: lambda fn: fn, GooeyParser=GooeyParser))
    assert f.fenster_starten(rk._leer()) == 0
    sub = next(a for a in gebaut[0]._actions if a.dest == 'aktion').choices
    for aktion, feld in [('ende', 'abo'), ('aufladung', 'aufladbarer_anbieter')]:
        auswahl = next(a for a in sub[aktion]._actions if a.dest == feld)
        assert auswahl.choices == []
        assert getattr(auswahl, 'widget', None) == 'Dropdown'


def test_w16_lesbare_texte(monkeypatch, capsys):
    # Nachbar: aufladung_heute; neu: lesbare Fragen, Auswahl, Journal und Ergebnisliste.
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-01-05T10:15:00+00:00')
    grundlage()
    assert rk.ausfuehren(['abo', 'Claude', 'A', '100'])[0] == 0
    assert rk.ausfuehren(['abo', 'Claude', 'A', '120', 'ab', '2027-02-01'])[0] == 0
    # Diese beiden Paare kollidieren bei blindem Verbinden/Splitten mit dem Trenner.
    for anbieter, name in [('Beispiel · X', 'Y'), ('Beispiel', 'X · Y')]:
        assert rk.ausfuehren(['abo', anbieter, name, '15', 'neu'])[0] == 0
    parser = f.parser_bauen(rk.lade_preisliste())
    ende = next(a for a in parser._actions if a.dest == 'aktion').choices['ende']
    auswahl = next(a.choices for a in ende._actions if a.dest == 'abo')
    assert 'Claude · A' in auswahl
    paare = [f.felder_zu_befehl(args('ende', w, '31.01.2027'))[1:3]
             for w in auswahl if 'Beispiel' in w]
    assert sorted(paare) == sorted([['Beispiel · X', 'Y'], ['Beispiel', 'X · Y']])
    texte = []
    def ja(text):
        texte.append(text)
        return True
    assert f.aktion_ausfuehren(args('aufladung', 'Command Code', '25'),
                             rk.lade_preisliste(), ja) == 0
    letzte = f.letzte_eingabe(rk.lade_preisliste())
    assert letzte == ('Aufladung Command Code, 25,00 €, Zahltag 05.01.2027, '
                      # W16 Fund 9: UTC-Speicherzeit wird als Ortszeit gezeigt.
                      'eingetragen am 05.01.2027 um 11:15')
    aus = capsys.readouterr().out
    assert 'Claude · A' in aus and '120,00 €' in aus and '01.02.2027' in aus
    assert '25,00 €' in aus and '05.01.2027' in aus
    assert f.aktion_ausfuehren(args('abo', 'Claude', 'A', '125', '--ab', '01.03.2027'),
                             rk.lade_preisliste(), ja) == 0
    assert '125,00 €' in texte[-1] and '01.03.2027' in texte[-1]
    assert f.aktion_ausfuehren(args('ende', 'Claude · A', '31.01.2027'),
                             rk.lade_preisliste(), ja) == 0
    assert '31.01.2027' in texte[-1]
    for text in [*texte, *auswahl, letzte, aus, capsys.readouterr().out]:
        assert not any(zeichen in text for zeichen in ('[', ']', '{', '}'))
        assert '2027-01-05' not in text


def test_w16_gespeichert_trotz_listen_lesefehler(monkeypatch, capsys):
    # Beispiel 21; Nachbar: test_w16_unlesbare_liste_gesperrt (vor statt nach Schreiben).
    grundlage()
    liste = rk.lade_preisliste()
    a = args('aufladung', 'Command Code', '25')
    lesen = rk.lade_preisliste
    def unlesbar():
        raise rk.QuelleNichtLesbar('Quelle nicht lesbar: Preisliste')
    monkeypatch.setattr(rk, 'lade_preisliste', unlesbar)
    assert f.aktion_ausfuehren(a, liste, lambda t: True) == 0
    aus = capsys.readouterr()
    assert 'Gespeichert.' in aus.out
    assert 'Liste ist gerade nicht anzeigbar' in aus.out + aus.err
    assert 'Nicht gespeichert' not in aus.out + aus.err
    assert lesen()['aufladungen'] == [{'anbieter': 'Command Code', 'datum': HEUTE.isoformat(), 'betrag': 25}]


def test_w16_letzte_eingabe_ortszeit_datumswechsel(monkeypatch):
    # Beispiel 19/20; Nachbar: test_w16_lesbare_texte (nur Uhrzeit am selben Tag).
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-07-01T22:30:00+00:00')
    grundlage()
    assert 'eingetragen am 02.07.2027 um 00:30' in f.letzte_eingabe(rk.lade_preisliste())


def test_w16_neuer_anbieter_nicht_still_verworfen(capsys):
    # Beispiel 21; Nachbar: test_w16_felder_zu_befehl (beide Felder passend).
    liste = rk.lade_preisliste()
    fragen = []
    a = args('abo', 'Claude', 'Pro', '20', '--neuer-anbieter', 'Beispiel')
    assert f.aktion_ausfuehren(a, liste, lambda t: fragen.append(t) or True) == 2
    assert not fragen
    assert rk.lade_preisliste() == liste
    assert 'neuer Anbieter' in capsys.readouterr().err


def test_w16_import_ohne_wurzeln(monkeypatch, capsys):
    # Beispiel 29; Nachbar: test_w16_help_ohne_gooey_und_fehlendes_paket (Git-Import nicht gesperrt).
    import builtins
    import runpy
    original = builtins.__import__
    def importieren(name, *a, **kw):
        if name == 'wurzeln':
            raise RuntimeError('Ortsregister darf beim Fensterstart nicht geladen werden')
        return original(name, *a, **kw)
    monkeypatch.setattr(builtins, '__import__', importieren)
    modul = runpy.run_path(f.__file__, run_name='eingabe_import_probe')
    with pytest.raises(SystemExit) as exc:
        modul['main'](['--help'])
    assert exc.value.code == 0
    assert 'Abo-Preise' in capsys.readouterr().out
    with pytest.raises(RuntimeError, match='Ortsregister'):
        modul['symbol_ziele']()


@pytest.mark.parametrize('feld', ['name', 'neuer_anbieter'])
def test_w16_rueckstrich_name_vor_speichern_abgewiesen(feld, capsys):
    # Beispiel 15; Nachbar: test_w16_lesbare_texte (Trenner, kein Windows-Quoting).
    liste = rk.lade_preisliste()
    argv = ['abo', 'Claude', 'Plan', '20'] if feld == 'name' else [
        'abo', f.NEUER_ANBIETER, 'Plan', '20', '--neuer-anbieter', 'Beispiel']
    a = args(*argv)
    setattr(a, feld, getattr(a, feld) + chr(92))
    assert f.aktion_ausfuehren(a, liste, lambda t: True) == 2
    assert rk.lade_preisliste() == liste
    assert 'Rückstrich' in capsys.readouterr().err


def test_w16_rueckstrich_validator_vor_gooey_kind(monkeypatch):
    # Beispiel 15; Nachbar: rueckstrich_name prueft erst den Kind-Lauf, nicht das Formular.
    import argparse
    erfasst = {}
    original = argparse._ActionsContainer.add_argument
    def add(container, *a, **kw):
        if 'gooey_options' in kw:
            erfasst[a[0]] = kw.pop('gooey_options')
        kw.pop('widget', None)
        return original(container, *a, **kw)
    class FormularParser(argparse.ArgumentParser):
        pass
    monkeypatch.setattr(argparse._ActionsContainer, 'add_argument', add)
    f.parser_bauen(rk._leer(), parser_klasse=FormularParser)
    assert {'name', '--neuer-anbieter'} <= erfasst.keys()
    for feld in ('name', '--neuer-anbieter'):
        v = erfasst[feld]['validator']
        assert 'Rückstrich' in v['message']
        assert not eval(v['test'], {}, {'user_input': 'Plan' + chr(92)})
        assert eval(v['test'], {}, {'user_input': 'Plan "Max"'})
    # Eigener Validator darf die Gooey-Pflichtfeldpruefung nicht verlieren.
    assert not eval(erfasst['name']['validator']['test'], {}, {'user_input': '  '})
    assert eval(erfasst['--neuer-anbieter']['validator']['test'], {}, {'user_input': ''})


def test_w16_formular_sprache(monkeypatch):
    # Nachbar: lesbare_texte; neu: Gruppen, Hilfen und Gooey-Konfiguration.
    import argparse
    import sys
    from pathlib import Path
    parser = f.parser_bauen(rk._leer())
    sub = next(a for a in parser._actions if a.dest == 'aktion').choices
    for p in sub.values():
        assert {g.title for g in p._action_groups} == {'Pflichtfelder', 'Zusätzlich'}
    felder = {a.dest: a for a in sub['abo']._actions}
    assert felder['anbieter'].help == 'Wer das Geld bekommt'
    assert 'nur bei Auswahl „neuer Anbieter“' in felder['neuer_anbieter'].help
    konfiguration = {}
    def gooey(**kw):
        konfiguration.update(kw)
        return lambda fn: fn
    monkeypatch.setitem(sys.modules, 'gooey', SimpleNamespace(Gooey=gooey, GooeyParser=argparse.ArgumentParser))
    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', lambda p: None)
    assert f.fenster_starten(rk._leer()) == 0
    assert konfiguration['default_size'] == (760, 720)
    assert konfiguration['clear_before_run'] is True
    pfad = Path(konfiguration['language_dir']) / 'german.json'
    assert pfad == Path(f.__file__).resolve().parents[1] / 'tools/cockpit/eingabe_sprache/german.json'
    sprache = json.loads(pfad.read_text(encoding='utf-8'))
    # Vollständige Schlüsselmenge der mit Gooey 1.0.8.2 gelieferten Kopie.
    assert set(sprache) == set('''browse cancel checkbox_label choose_colour choose_date choose_time choose_file choose_folder choose_folders_msg choose_folders_title choose_one close close_program edit enter_filename error_required_fields error_title execution_finished finished_error finished_forced_quit finished_msg finished_title dropdown.no_matches ok open_file open_files optional_args_msg required_args_msg restart running_msg running_title select_date select_time select_option settings_title simple_config start status stop stop_task success_message sure_you_want_to_exit sure_you_want_to_stop uh_oh validation_failed dialog_button_yes dialog_button_no dialog_button_ok'''.split())
    assert sprache['start'] == 'Weiter' and sprache['cancel'] == 'Schließen'
    assert sprache['finished_title'] == 'Erledigt'
    assert sprache['finished_msg'] == sprache['execution_finished'] == 'Das Ergebnis steht unten.'
    assert sprache['finished_error'] == 'Nicht gespeichert, der Grund steht unten.'
    assert 'Rückfrage' in sprache['running_msg']


def test_w16_ende_verworfener_preis(capsys):
    # Nachbar: lesbare_texte; neu: entfernter Zukunftspreis vor UND nach Schreiben.
    assert rk.ausfuehren(['abo', 'Claude', 'A', '100'])[0] == 0
    assert rk.ausfuehren(['abo', 'Claude', 'A', '120', 'ab', '2027-02-01'])[0] == 0
    fragen = []
    assert f.aktion_ausfuehren(args('ende', 'Claude · A', '31.01.2027'), rk.lade_preisliste(),
                             lambda t: (fragen.append(t), True)[1]) == 0
    aus = capsys.readouterr().out
    for text in [fragen[0], aus]:
        assert 'Verworfen:' in text and '120,00 €' in text and '01.02.2027' in text
        assert 'Claude · A' in text and '2027-02-01' not in text
    assert len(rk.lade_preisliste()['abos']) == 1


def test_w16_neues_aufladbares_abo_rueckfrage():
    # Auftrag Punkt 3: Rueckwirkend-Nachbar setzt kein aufladbar-Suffix.
    fragen = []
    vorher = rk.lade_preisliste()
    assert f.aktion_ausfuehren(args('abo', 'Command Code', 'Neu', '25', '--aufladbar'),
                             vorher, lambda t: (fragen.append(t), False)[1]) == 0
    assert 'gilt von Anfang an, auch rückwirkend, aufladbar' in fragen[0]
    assert 'laufender Preis' not in fragen[0]
    assert rk.lade_preisliste() == vorher


def test_w16_neues_abo_rueckwirkend():
    # Nachbar: rueckfragen_nein[neu]; neu: Wirkung ohne Gilt-ab ausdrücklich genannt.
    fragen = []
    assert f.aktion_ausfuehren(args('abo', 'Claude', 'Neu', '100'), rk.lade_preisliste(),
                             lambda t: (fragen.append(t), False)[1]) == 0
    assert 'gilt von Anfang an, auch rückwirkend' in fragen[0]
    assert 'laufender Preis' not in fragen[0]
    assert not rk.lade_preisliste()['abos']


@pytest.mark.parametrize('spaet', [False, True])
@pytest.mark.parametrize('fall', ['kein_laufender', 'anbieter', 'aufladbar', 'datum'])
def test_w16_fehler_formular_sprache(fall, spaet, monkeypatch, capsys):
    # Nachbar: felder_zu_befehl; neu: CLI-Hinweise vor und unter dem Schreibschloss.
    assert rk.ausfuehren(['abo', 'Claude', 'A', '100', 'ab', '2027-02-01'])[0] == 0
    liste = rk.lade_preisliste()
    a = args('abo', 'Claude', 'A', '110')
    original, erwartet = {
        'kein_laufender': ('Kein laufender Eintrag; nutze abo mit ab <Datum>', 'Gilt ab'),
        'anbieter': ('Unbekannter Anbieter braucht neu', 'Neuer Anbieter'),
        'aufladbar': ('Anbieter nicht aufladbar; nutze abo ... aufladbar', 'Aufladbar'),
        'datum': ('ab muss nach dem juengsten Eintrag liegen', 'Gilt ab'),
    }[fall]
    if spaet:
        monkeypatch.setattr(rk, '_anwenden', lambda *a: None)
        monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **k: (2, [], [original]))
    else:
        def abweisen(*a):
            raise rk.EingabeAbgewiesen(original)
        monkeypatch.setattr(rk, '_anwenden', abweisen)
    assert f.aktion_ausfuehren(a, liste, lambda t: True) == 2
    text = capsys.readouterr().err
    assert erwartet in text and original not in text
    assert 'nutze abo' not in text and '<Datum>' not in text
    assert rk.lade_preisliste() == liste


@pytest.mark.parametrize('stelle', ['import', 'dekorator', 'formular'])
def test_w16_startfehler_meldungsfenster(stelle, monkeypatch):
    # Nachbar: help_ohne_gooey_und_fehlendes_paket; neu: wx-Fehler nach Import.
    import argparse
    import builtins
    import sys
    meldungen = []
    monkeypatch.setattr(f, 'dialog', lambda t: meldungen.append(t))
    def kaputt(*a, **k):
        raise RuntimeError('wx-Testfehler')
    def gooey(**kw):
        if stelle == 'dekorator':
            kaputt()
        return lambda fn: kaputt
    monkeypatch.setitem(sys.modules, 'gooey', SimpleNamespace(Gooey=gooey, GooeyParser=argparse.ArgumentParser))
    if stelle == 'import':
        original = builtins.__import__
        def importieren(name, *a, **k):
            if name == 'gooey':
                kaputt()
            return original(name, *a, **k)
        monkeypatch.setattr(builtins, '__import__', importieren)
    assert f.main([]) == 2
    assert len(meldungen) == 1
    assert 'Fenster' in meldungen[0] and 'wx-Testfehler' in meldungen[0]


DIALOG = f.dialog
