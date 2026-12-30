"""W13 E8b: Gooey-Eingabe; nur argumentloser Start braucht Gooey/wxPython.

Abhaengigkeiten: cockpit_realkosten (einziger Schreiber), wurzeln (Symbol).
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date, datetime
import json
import os
from pathlib import Path
import subprocess
import sys

import cockpit_realkosten as rk

NEUER_ANBIETER = 'neuer Anbieter'
TAKT_TEXT = 'Die Seite rechnet beim nächsten Takt (etwa 15 Minuten).'
NAMEN_FEHLER = ('Bitte einen Namen ohne Rückstrich eingeben. '
                'Gooey kann diesen unter Windows verändert übergeben.')


def datum(wert):
    """Formular nimmt TT.MM.JJJJ oder den vorhandenen ISO-Vertrag an."""
    try:
        if '.' in wert:
            tag = datetime.strptime(wert, '%d.%m.%Y').date()
            if tag.strftime('%d.%m.%Y') != wert:
                raise ValueError('TT.MM.JJJJ erwartet')
            return tag.isoformat()
        return rk._datum(wert).isoformat()
    except ValueError as exc:
        raise rk.EingabeAbgewiesen('Datum braucht TT.MM.JJJJ oder JJJJ-MM-TT') from exc


def deutsches_datum(wert):
    return date.fromisoformat(wert).strftime('%d.%m.%Y')


def euro(wert):
    return f'{wert:.2f}'.replace('.', ',') + ' €'


def abo_anzeige(anbieter, name):
    # Komponenten mit Trenner/Anfuehrung werden zitiert; keine mehrdeutigen Paare.
    def teil(wert):
        if ' · ' in wert or '„' in wert or '“' in wert:
            return '„' + wert.replace('„', '„„').replace('“', '““') + '“'
        return wert
    return teil(anbieter) + ' · ' + teil(name)


def befehl_anzeige(befehl):
    if befehl[0] == 'aufladung':
        return (f'Aufladung {befehl[1]}, {euro(rk._eingabe_betrag(befehl[3]))}, '
                f'Zahltag {deutsches_datum(befehl[2])}')
    if befehl[0] == 'abo':
        text = f'Abo-Preis {abo_anzeige(befehl[1], befehl[2])}, {euro(rk._eingabe_betrag(befehl[3]))} je Monat'
        if 'ab' in befehl[4:]:
            text += ', gilt ab ' + deutsches_datum(befehl[befehl.index('ab', 4) + 1])
        else:
            text += ', laufender Preis'
        if 'aufladbar' in befehl[4:]:
            text += ', aufladbar'
        return text
    if befehl[0] == 'ende':
        return f'Abo beenden {abo_anzeige(befehl[1], befehl[2])}, letzter Tag {deutsches_datum(befehl[3])}'
    if befehl[0] == 'kurs':
        einheit = {'usd-je-eur': 'USD je EUR', 'eur-je-usd': 'EUR je USD'}[befehl[2]]
        return f'Wechselkurs {befehl[1].replace(".", ",")} {einheit}, vom {deutsches_datum(befehl[3])}'
    raise rk.EingabeAbgewiesen('Unbekannte Eingabe im Journal')


def letzte_eingabe(liste):
    if not liste['journal']:
        return 'Journal ist leer'
    letzte = liste['journal'][-1]
    zeit = datetime.fromisoformat(letzte['zeit']).astimezone(rk.ANZEIGE_ZONE)
    return befehl_anzeige(letzte['eingabe']) + zeit.strftime(', eingetragen am %d.%m.%Y um %H:%M')


def auswahlwerte(liste):
    heute = rk._heute().isoformat()
    return {
        'anbieter': list(dict.fromkeys([*rk.BEKANNTE_ANBIETER,
                                      *(a['anbieter'] for a in liste['abos']), NEUER_ANBIETER])),
        'abo': dict.fromkeys(abo_anzeige(a['anbieter'], a['bezeichnung']) for a in liste['abos']
                            if (a['ab'] is None or a['ab'] <= heute)
                            and (a['bis'] is None or a['bis'] >= heute)),
        'aufladbarer_anbieter': liste['aufladbar'],
    }


def lesbare_liste(liste):
    zeilen = ['Abos:']
    for abo in liste['abos']:
        preis = 'Preis fehlt' if abo['betrag'] is None else euro(abo['betrag']) + ' je Monat'
        ab = 'Beginn' if abo['ab'] is None else deutsches_datum(abo['ab'])
        bis = 'offen' if abo['bis'] is None else deutsches_datum(abo['bis'])
        zeilen.append(f"{abo_anzeige(abo['anbieter'], abo['bezeichnung'])}: {preis}, ab {ab}, bis {bis}")
    if not liste['abos']:
        zeilen.append('Keine Abos eingetragen.')
    zeilen.append('Aufladungen:')
    for zahlung in liste['aufladungen']:
        zeilen.append(f"{zahlung['anbieter']}: {euro(zahlung['betrag'])}, Zahltag {deutsches_datum(zahlung['datum'])}")
    if not liste['aufladungen']:
        zeilen.append('Keine Aufladungen eingetragen.')
    zeilen.append('Letzte Eingabe: ' + letzte_eingabe(liste))
    return zeilen


def formular_gruppen(parser):
    # argparse legt auch leere Standardgruppen an; keine fremden Überschriften.
    parser._positionals.title = 'Pflichtfelder'
    parser._optionals.title = 'Zusätzlich'
    return parser.add_argument_group('Pflichtfelder'), parser.add_argument_group('Zusätzlich')


def parser_bauen(liste, *, parser_klasse=argparse.ArgumentParser):
    parser = parser_klasse(description='Abo-Preise und Aufladungen pflegen')
    # Gooey waehlt bei leeren choices sonst TextField, das Seeds ignoriert.
    dropdown = {} if parser_klasse is argparse.ArgumentParser else {'widget': 'Dropdown'}
    # Gooey 1.0.8.2 quote() verdoppelt nur Anfuehrungszeichen, nicht die
    # Rueckstriche davor/am Ende. Deshalb schon VOR dem Kind-Aufruf pruefen.
    # Vertrag: offizielle README 1.0.8.2, Writing a validator.
    name_optionen = {} if parser_klasse is argparse.ArgumentParser else {'gooey_options': {
        'validator': {'test': 'bool(user_input.strip()) and chr(92) not in user_input',
                      'message': 'Bitte einen Abo-Namen eingeben. ' + NAMEN_FEHLER}}}
    anbieter_optionen = {} if parser_klasse is argparse.ArgumentParser else {'gooey_options': {
        'validator': {'test': 'chr(92) not in user_input', 'message': NAMEN_FEHLER}}}
    aktionen = parser.add_subparsers(dest='aktion', required=True)
    werte = auswahlwerte(liste)
    abo = aktionen.add_parser('abo', prog='Abo-Preis', help='Abo-Preis')
    pflicht, zusatz = formular_gruppen(abo)
    pflicht.add_argument('anbieter', choices=werte['anbieter'], metavar='Anbieter', help='Wer das Geld bekommt')
    pflicht.add_argument('name', metavar='Abo-Name', help='Name des Abos', **name_optionen)
    pflicht.add_argument('betrag', metavar='Monatspreis', help='Euro je Monat, ohne Tausenderpunkt')
    zusatz.add_argument('--neuer-anbieter', metavar='Neuer Anbieter', default='',
                       help='Name, nur bei Auswahl „neuer Anbieter“', **anbieter_optionen)
    zusatz.add_argument('--ab', metavar='Gilt ab', default='',
                       help='TT.MM.JJJJ; leer: laufenden Preis ändern; neues Abo gilt von Anfang an')
    zusatz.add_argument('--aufladbar', action='store_true', help='Aufladbar')
    ende = aktionen.add_parser('ende', prog='Abo beenden', help='Abo beenden')
    heute = rk._heute().isoformat()
    zuordnung = {abo_anzeige(a['anbieter'], a['bezeichnung']): (a['anbieter'], a['bezeichnung'])
                 for a in liste['abos']}
    ende.set_defaults(abo_zuordnung=zuordnung)
    pflicht, _ = formular_gruppen(ende)
    pflicht.add_argument('abo', choices=list(werte['abo']), metavar='Laufendes Abo', help='Anbieter · Name', **dropdown)
    pflicht.add_argument('bis', metavar='Letzter Tag', help='Letzter Tag (TT.MM.JJJJ)')
    ladung = aktionen.add_parser('aufladung', prog='Aufladung', help='Aufladung')
    # Eindeutige Gooey-ID: darf beim Seed nicht mit Abo-Anbietern kollidieren.
    pflicht, zusatz = formular_gruppen(ladung)
    pflicht.add_argument('aufladbarer_anbieter', choices=werte['aufladbarer_anbieter'],
                        metavar='Aufladbarer Anbieter', help='Aufladbarer Anbieter', **dropdown)
    pflicht.add_argument('betrag', metavar='Gezahlter Betrag', help='Gezahlter Betrag, nicht das Guthaben')
    zusatz.add_argument('--zahltag', metavar='Zahltag', default=deutsches_datum(heute), help='Zahltag (TT.MM.JJJJ)')
    zurueck = aktionen.add_parser('zurueck', prog='Zurücknehmen', help='Zurücknehmen', description=(
        'Die jetzt letzte Eingabe wird vor dem Zurücknehmen frisch gelesen und zur Bestätigung gezeigt.'))
    formular_gruppen(zurueck)
    return parser


def felder_zu_befehl(args):
    if args.aktion == 'abo':
        if args.neuer_anbieter.strip() and args.anbieter != NEUER_ANBIETER:
            raise rk.EingabeAbgewiesen(
                'Bitte „neuer Anbieter“ auswählen oder das Feld „Neuer Anbieter“ leeren.')
        if chr(92) in args.name or chr(92) in args.neuer_anbieter:
            raise rk.EingabeAbgewiesen(NAMEN_FEHLER)
        anbieter = args.neuer_anbieter.strip() if args.anbieter == NEUER_ANBIETER else args.anbieter
        befehl = ['abo', anbieter, args.name.strip(), args.betrag.strip()]
        if args.anbieter == NEUER_ANBIETER:
            befehl.append('neu')
        if args.ab.strip():
            befehl.extend(['ab', datum(args.ab.strip())])
        if args.aufladbar:
            befehl.append('aufladbar')
        return befehl
    if args.aktion == 'ende':
        anbieter, name = args.abo_zuordnung[args.abo]
        return ['ende', anbieter, name, datum(args.bis.strip())]
    if args.aktion == 'aufladung':
        return ['aufladung', args.aufladbarer_anbieter, datum(args.zahltag.strip()), args.betrag.strip()]
    if args.aktion == 'zurueck':
        return ['zurueck']
    raise rk.EingabeAbgewiesen('Unbekannte Aktion')


def wirkung_zahltag(zahltag, heute):
    von, bis = rk.fenster(heute)
    monat = ('in der Monats-Kachel nach dem nächsten Takt' if
             (zahltag.year, zahltag.month) == (heute.year, heute.month)
             else 'nicht in der Monats-Kachel des laufenden Monats')
    if zahltag == heute:
        verh = 'im Verhältnis ab morgen, nicht heute'
    elif zahltag > heute:
        verh = 'im Verhältnis erst ab dem Tag nach dem Zahltag'
    elif von <= zahltag <= bis:
        verh = 'im Verhältnis nur solange der Zahltag in den letzten 30 abgeschlossenen Tagen liegt'
    else:
        verh = 'nicht im Verhältnis: außerhalb der letzten 30 abgeschlossenen Tage'
    return 'Die Zahlung steht in der Liste der Detailseite; ' + monat + '; ' + verh + '.'


def dialog(text, frage=False):
    """Nur Ja/Nein und Meldungen; das Formular selbst ist Gooey."""
    import tkinter as tk
    from tkinter import messagebox
    wurzel = tk.Tk()
    wurzel.withdraw()
    try:
        wurzel.attributes('-topmost', True)
        if frage:
            return messagebox.askyesno('Preisliste', text, parent=wurzel)
        messagebox.showerror('Preisliste', text, parent=wurzel)
        return None
    finally:
        wurzel.destroy()


def _ausgeben(text, fehler=False):
    strom = sys.stderr if fehler else sys.stdout
    if strom is None:
        dialog(text)
    else:
        rk._klartext(text, strom)


def verworfen_anzeige(abo):
    preis = 'Preis fehlt' if abo['betrag'] is None else euro(abo['betrag']) + ' je Monat'
    return (f"Verworfen: {abo_anzeige(abo['anbieter'], abo['bezeichnung'])}, {preis}, "
            f"gilt ab {deutsches_datum(abo['ab'])}")


def formular_fehler(text):
    # Übersetzung nur an der Formular-Grenze; CLI-Texte bleiben unverändert.
    return {
        'Kein laufender Eintrag; nutze abo mit ab <Datum>':
            'Kein laufender Preis vorhanden. Bitte das Feld „Gilt ab“ ausfüllen.',
        'Unbekannter Anbieter braucht neu':
            'Bitte „neuer Anbieter“ auswählen und das Feld „Neuer Anbieter“ ausfüllen.',
        'Anbieter nicht aufladbar; nutze abo ... aufladbar':
            'Bitte zuerst unter „Abo-Preis“ für diesen Anbieter „Aufladbar“ anhaken und speichern.',
        'ab muss nach dem juengsten Eintrag liegen':
            'Das Datum in „Gilt ab“ muss nach dem letzten eingetragenen Zeitraum liegen.',
        'Name/Text muss nicht leer sein':
            'Bitte „Abo-Name“ und bei Auswahl „neuer Anbieter“ auch „Neuer Anbieter“ ausfüllen.',
        'bis liegt vor ab': '„Letzter Tag“ darf nicht vor „Gilt ab“ liegen.',
        'Journal ist leer': 'Es gibt keine Eingabe zum Zurücknehmen.',
    }.get(text, text)


def aktion_ausfuehren(args, liste, bestaetigen=None):
    if bestaetigen is None:
        bestaetigen = lambda text: dialog(text, frage=True)
    try:
        befehl = felder_zu_befehl(args)
        erwartete_zeit = None
        if args.aktion == 'zurueck':
            liste = rk.lade_preisliste()
            if not liste['journal']:
                raise rk.EingabeAbgewiesen('Journal ist leer')
            erwartete_zeit = liste['journal'][-1]['zeit']
            text = 'Zurücknehmen: ' + letzte_eingabe(liste) + '?'
        else:
            # Vor der Rueckfrage dieselbe Pruefung; beim Schreiben nochmals im Schloss.
            vorschau = deepcopy(liste)
            rk._anwenden(vorschau, befehl)
            if args.aktion == 'aufladung':
                zahlung = {'anbieter': befehl[1], 'datum': befehl[2],
                           'betrag': rk._eingabe_betrag(befehl[3])}
                text = befehl_anzeige(befehl) + '. '
                text += wirkung_zahltag(date.fromisoformat(befehl[2]), rk._heute())
                if zahlung in liste['aufladungen']:
                    text += ' Dieselbe Zahlung ist schon eingetragen. Wirklich eine zweite Zahlung?'
                if befehl[2] > rk._heute().isoformat():
                    text += ' Der Zahltag liegt in der Zukunft. Trotzdem eintragen?'
            elif args.aktion == 'abo':
                anzeige = befehl_anzeige(befehl)
                neu = not any((a['anbieter'], a['bezeichnung']) == (befehl[1], befehl[2])
                              for a in liste['abos'])
                if neu and 'ab' not in befehl[4:]:
                    anzeige = anzeige.removesuffix(', laufender Preis') + ', gilt von Anfang an, auch rückwirkend'
                text = 'Speichern: ' + anzeige + '?'
                if neu:
                    text += ' Neuer Abo-Name: ' + befehl[2] + '. Wirklich neu anlegen?'
            else:
                text = befehl_anzeige(befehl) + '?'
                for abo in liste['abos']:
                    if not any((a['anbieter'], a['bezeichnung'], a['ab']) ==
                               (abo['anbieter'], abo['bezeichnung'], abo['ab']) for a in vorschau['abos']):
                        text += '\n' + verworfen_anzeige(abo)
        if not bestaetigen(text):
            _ausgeben('Nichts gespeichert.')
            return 0
        meldungen = []
        verworfen = []
        code, _, fehler = rk.ausfuehren(befehl, erwartete_zeit=erwartete_zeit,
                                     ablage_meldungen=meldungen, verworfene_abos=verworfen)
        for zeile in meldungen:
            _ausgeben(zeile, fehler=True)
        for zeile in fehler:
            _ausgeben(formular_fehler(zeile), fehler=True)
        if code:
            _ausgeben('Nicht gespeichert.', fehler=True)
            if args.aktion == 'zurueck':
                _ausgeben('Neue letzte Eingabe: ' + letzte_eingabe(rk.lade_preisliste()), fehler=True)
        else:
            _ausgeben('Gespeichert. ' + TAKT_TEXT)
            for abo in verworfen:
                _ausgeben(verworfen_anzeige(abo))
            try:
                neue_liste = rk.lade_preisliste()
            except rk.QuelleNichtLesbar:
                # Der Schreib-Erfolg steht fest; keine zweite Buchung nahelegen.
                _ausgeben('Die Liste ist gerade nicht anzeigbar. Die Eingabe ist gespeichert.', fehler=True)
            else:
                for zeile in lesbare_liste(neue_liste):
                    _ausgeben(zeile)
        return code
    except (rk.EingabeAbgewiesen, rk.QuelleNichtLesbar) as exc:
        _ausgeben('Nicht gespeichert: ' + formular_fehler(str(exc)), fehler=True)
        return 2


def fenster_starten(liste):
    # Nicht am Modulkopf: --help und Kind-Lauf brauchen kein Gooey/wxPython.
    try:
        from gooey import Gooey, GooeyParser

        # Gooey 1.0.8.2: default_size geht direkt an wx.Frame. Mehr Höhe für
        # drei Pflichtfelder, drei Zusatzfelder und die Aktionsknöpfe als 610x530.
        # Ob 760x720 ohne Rollen reicht, bleibt die echte Bedienprobe E8b-5.
        @Gooey(language='german',
               language_dir=str(Path(__file__).resolve().parents[1] / 'tools/cockpit/eingabe_sprache'),
               default_size=(760, 720), program_name='Abo-Preise und Aufladungen', sidebar_title='Aktionen',
               requires_shell=False, show_success_modal=False, show_failure_modal=False,
               show_restart_button=False, disable_stop_button=True,
               clear_before_run=True, poll_external_updates=True)
        def formular():
            parser_bauen(liste, parser_klasse=GooeyParser).parse_args()
            return 0

        return formular()
    except ImportError as exc:
        dialog('Gooey fehlt oder ist nicht ladbar. Bitte requirements-eingabe.txt in der Eingabe-Umgebung installieren. ' + str(exc))
        return 2
    except Exception as exc:
        # Fremdbibliotheks-/GUI-Grenze: auch wx-Initialisierung und Dekorator
        # können scheitern; unter pythonw gibt es keine sichtbare Konsole.
        dialog('Das Fenster konnte nicht gestartet werden: ' + str(exc))
        return 2


def desktop_ordner():
    """Windows Known Folder, beruecksichtigt auch umgeleitete Desktops."""
    import ctypes
    import uuid
    guid = (ctypes.c_ubyte * 16).from_buffer_copy(
        uuid.UUID('B4BFCC3A-DB2C-424C-B029-7FE99A87C641').bytes_le)
    ziel = ctypes.c_wchar_p()
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    ole = ctypes.WinDLL('ole32', use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                          ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    code = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ziel))
    if code:
        raise OSError('Desktop nicht ermittelbar: ' + str(code))
    try:
        return Path(ziel.value)
    finally:
        ole.CoTaskMemFree(ctypes.cast(ziel, ctypes.c_void_p))


def symbol_ziele():
    from wurzeln import KLON_PAAR, systemorte

    skript = Path(systemorte().fremd_ordner).joinpath(*KLON_PAAR, 'scripts', 'cockpit_eingabe.py')
    pythonw = Path(os.environ['LOCALAPPDATA']) / 'ks-bau' / 'venv_eingabe' / 'Scripts' / 'pythonw.exe'
    return pythonw, skript


def symbol_anlegen():
    try:
        pythonw, skript = symbol_ziele()
        python = pythonw.with_name('python.exe')
        for pfad in (pythonw, python, skript):
            if not pfad.is_file():
                raise OSError('Ziel fehlt: ' + str(pfad))
        probe = subprocess.run([str(python), '-c', 'import gooey'],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if probe.returncode:
            raise OSError('Gooey im Ziel nicht importierbar: ' + probe.stderr)
        ziel = desktop_ordner() / 'Abo-Preise und Aufladungen.lnk'
        def ps(text):
            return "'" + str(text).replace("'", "''") + "'"
        befehl = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(" + ps(ziel) + ");"
                  "$s.TargetPath=" + ps(pythonw) + ";$s.Arguments=" + ps(subprocess.list2cmdline([str(skript)]))
                  + ";$s.WorkingDirectory=" + ps(skript.parent.parent) + ";$s.Save()")
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', befehl],
                       check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        _ausgeben('Symbol angelegt: ' + str(ziel))
        return 0
    except (OSError, KeyError, subprocess.CalledProcessError) as exc:
        _ausgeben('Kein Symbol angelegt: ' + str(exc), fehler=True)
        return 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ['symbol']:
        return symbol_anlegen()
    if argv in (['gooey-seed-ui'], ['gooey-seed-ui', '--ignore-gooey']):
        # Maschinenprotokoll ausschliesslich fuer Gooey, nie ein Formularstart.
        try:
            werte = auswahlwerte(rk.lade_preisliste())
        except rk.QuelleNichtLesbar as exc:
            # Gooey erwartet immer JSON. Leere Listen sperren die Auswahl;
            # der Kind-Lauf verweigert unabhaengig davon jedes Schreiben.
            _ausgeben(str(exc), fehler=True)
            werte = {'anbieter': [], 'abo': [], 'aufladbarer_anbieter': []}
        werte['abo'] = list(werte['abo'])
        _ausgeben(json.dumps(werte, ensure_ascii=True))
        return 0
    if not argv:
        try:
            liste = rk.lade_preisliste()
        except rk.QuelleNichtLesbar as exc:
            dialog('Preisliste nicht lesbar. Nichts wird überschrieben. ' + str(exc))
            return 2
        return fenster_starten(liste)
    kind = argv[0] == '--ignore-gooey'
    if kind:
        argv.pop(0)
    if '--help' in argv or '-h' in argv:
        parser_bauen(rk._leer()).parse_args(argv)
        return 0
    try:
        liste = rk.lade_preisliste()
    except rk.QuelleNichtLesbar as exc:
        _ausgeben(str(exc), fehler=True)
        return 2
    args = parser_bauen(liste).parse_args(argv)
    if kind:
        return aktion_ausfuehren(args, liste)
    _ausgeben('Zum Speichern das Fenster ohne Argumente öffnen.', fehler=True)
    return 2


if __name__ == '__main__':
    sys.exit(main())
