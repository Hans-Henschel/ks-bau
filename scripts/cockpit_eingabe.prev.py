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
from wurzeln import KLON_PAAR, systemorte

NEUER_ANBIETER = 'neuer Anbieter'
TAKT_TEXT = 'Die Seite rechnet beim nächsten Takt (etwa 15 Minuten).'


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


def letzte_eingabe(liste):
    if not liste['journal']:
        return 'Journal ist leer'
    letzte = liste['journal'][-1]
    return letzte['zeit'] + ' | ' + json.dumps(letzte['eingabe'], ensure_ascii=False)


def parser_bauen(liste):
    parser = argparse.ArgumentParser(description='Abo-Preise und Aufladungen pflegen')
    aktionen = parser.add_subparsers(dest='aktion', required=True)
    namen = list(dict.fromkeys([*rk.BEKANNTE_ANBIETER,
                              *(a['anbieter'] for a in liste['abos'])]))
    abo = aktionen.add_parser('abo', help='Abo-Preis')
    abo.add_argument('anbieter', choices=[*namen, NEUER_ANBIETER], help='Anbieter')
    abo.add_argument('name', help='Name des Abos')
    abo.add_argument('betrag', help='Euro je Monat, ohne Tausenderpunkt')
    abo.add_argument('--neuer-anbieter', default='', help='Name des neuen Anbieters')
    abo.add_argument('--ab', default='', help='Gilt ab (TT.MM.JJJJ), leer: laufenden Preis ändern')
    abo.add_argument('--aufladbar', action='store_true', help='Aufladbar')
    ende = aktionen.add_parser('ende', help='Abo beenden')
    heute = rk._heute().isoformat()
    laufend = list(dict.fromkeys(json.dumps([a['anbieter'], a['bezeichnung']], ensure_ascii=False)
                               for a in liste['abos']
                               if (a['ab'] is None or a['ab'] <= heute)
                               and (a['bis'] is None or a['bis'] >= heute)))
    ende.add_argument('abo', choices=laufend, help='Laufendes Abo (Anbieter, Name)')
    ende.add_argument('bis', help='Letzter Tag (TT.MM.JJJJ)')
    ladung = aktionen.add_parser('aufladung', help='Aufladung')
    ladung.add_argument('anbieter', choices=liste['aufladbar'], help='Aufladbarer Anbieter')
    ladung.add_argument('betrag', help='Gezahlter Betrag, nicht das Guthaben')
    ladung.add_argument('--zahltag', default=heute, help='Zahltag (TT.MM.JJJJ)')
    zurueck = aktionen.add_parser('zurueck', help='Zurücknehmen')
    # Pflicht-Auswahl reist ins Kind: kein Default aus einer neueren Liste.
    zurueck.add_argument('letzte', choices=[letzte_eingabe(liste)], help='Letzte Eingabe zurücknehmen')
    return parser


def felder_zu_befehl(args):
    if args.aktion == 'abo':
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
        anbieter, name = json.loads(args.abo)
        return ['ende', anbieter, name, datum(args.bis.strip())]
    if args.aktion == 'aufladung':
        return ['aufladung', args.anbieter, datum(args.zahltag.strip()), args.betrag.strip()]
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
