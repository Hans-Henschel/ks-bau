#!/usr/bin/env python3
"""PC-Aus einstellen; ohne Start keine Wirkung. tkinter ist Standardbibliothek."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk

if __package__:
    from . import pc_aus_wenn_fertig as pc
else:
    import pc_aus_wenn_fertig as pc

WERTE_DATEI = Path(__file__).resolve().parents[1] / '_runtime' / 'pc_aus_letzte_werte.json'
SKRIPT = Path(__file__).resolve().with_name('pc_aus_wenn_fertig.py')
# 15 s · Auftrag #3111/TAKT · UI liest Worker-Ergebnisse, ohne CIM im UI-Thread.
FENSTER_TAKT_MS = pc.TAKT * 1000
# 30 s · Auftrag #3111, 2 x TAKT · danach ausdrücklich Terminal-Hinweis.
ABBRUCH_HINWEIS_MS = 2 * FENSTER_TAKT_MS
# 50 ms · UI-Entscheid #3111/B4 · fertige Start-Prüfung sofort anzeigen,
# ohne Tk aus dem Worker aufzurufen; keine zusätzliche Prozessabfrage.
ERGEBNIS_TAKT_MS = 50
SKRIPT_NAME = re.compile(r'(?<![\w.-])pc_aus_wenn_fertig\.py(?![\w.-])', re.I)
ABBRUCH_UNBESTAETIGT = (
    'Abbruch gesendet — Erfolg nicht bestätigbar. '
    'Erscheint eine Windows-Warnung: shutdown /a ausführen.')


def konsolen_python(exe=sys.executable):
    """Für das Aus-Skript die Konsolenvariante neben pythonw verwenden."""
    pfad = Path(exe)
    if pfad.name.lower().endswith('pythonw.exe'):
        konsole = pfad.with_name('python.exe')
        if konsole.is_file():
            return str(konsole)
    return exe


def schalter_aus_werten(uhrzeit, minuten, n):
    """Reiner Kern: leere Felder sind aus; keine Vorgabe für eine Frist."""
    args = []
    uhrzeit, minuten, n = (wert.strip() for wert in (uhrzeit, minuten, n))
    if uhrzeit:
        pc.uhrzeit(uhrzeit)
        args += ['--spaetestens', uhrzeit]
    for text, schalter in ((minuten, '--nach-minuten'), (n, '--unter')):
        if text:
            args += [schalter, str(pc.positiv(text))]
    return args


def werte_lesen(pfad=WERTE_DATEI):
    try:
        daten = json.loads(pfad.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return ['', '', '']
    if not isinstance(daten, list) or len(daten) != 3 or not all(isinstance(v, str) for v in daten):
        raise ValueError('Gespeicherte Werte sind keine drei Eingabetexte')
    schalter_aus_werten(*daten)
    return daten


def skript_laeuft():
    for p in pc.prozesse_holen():
        name, cmd = p.get('Name'), p.get('CommandLine')
        if not isinstance(name, str):
            raise ValueError('Prozessname nicht lesbar')
        if not pc.PYTHON.fullmatch(name):
            continue
        if not isinstance(cmd, str):
            # CIM liefert auch fremde/gerade endende Python-Prozesse ohne
            # Kommandozeile. Das belegt kein Aus-Skript: nur dessen gelesener
            # Name (oder der im Fenster gehaltene Kind-Griff) sperrt den Start.
            print('Python-Kommandozeile nicht lesbar; kein Nachweis eines Aus-Skripts',
                  file=sys.stderr)
            continue
        if SKRIPT_NAME.search(cmd):
            return True
    return False


def abbrechen(pfad=pc.STOPP_DATEI):
    fehler = []
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(datetime.now(timezone.utc).isoformat(), encoding='utf-8')
    except OSError as exc:
        fehler.append(f'Stopp-Datei nicht geschrieben: {exc}')
    # Unabhängige Sicherungen: ein Schreibfehler darf /a niemals verhindern.
    try:
        ergebnis = pc.shutdown_abbrechen()
        if ergebnis.returncode not in (0, 1116):  # ERROR_NO_SHUTDOWN_IN_PROGRESS
            fehler.append(f'shutdown /a: {ergebnis.returncode}: {ergebnis.stderr.strip()}')
    except (OSError, subprocess.SubprocessError) as exc:
        fehler.append(f'shutdown /a: {exc}')
    if fehler:
        raise OSError('; '.join(fehler))


def main():
    fenster = tk.Tk()
    fenster.title('PC aus, wenn fertig')
    status = tk.StringVar(value='Ohne Start läuft nichts.')
    try:
        vorlage = werte_lesen()
    except (OSError, ValueError, argparse.ArgumentTypeError) as fehler:
        vorlage = ['', '', '']
        status.set(f'Werte nicht lesbar: {fehler}')
    felder = []
    for zeile, (label, wert) in enumerate(zip(('Uhrzeit (HH:MM)', 'Dauer (Minuten)', 'Weniger als n'), vorlage)):
        tk.Label(fenster, text=label).grid(row=zeile, column=0)
        feld = tk.Entry(fenster)
        feld.insert(0, wert)
        feld.grid(row=zeile, column=1)
        felder.append(feld)
    tk.Label(fenster, text='Leer = Bedingung aus; ruhig gilt immer.').grid(row=3, columnspan=2)
    tk.Label(fenster, text=f'Vorwarnung {pc.VORWARNUNG} s, Abbruch mit dem Knopf').grid(row=4, columnspan=2)
    tk.Label(fenster, textvariable=status, wraplength=500).grid(row=6, columnspan=2)
    ergebnisse = queue.Queue()
    zustand = {'wartet': False, 'abbruch': False, 'abbruch_fehler': None,
               'kind': None, 'abbruch_kind': None, 'werte': None, 'args': None}

    def abfragen():
        def lesen():
            try:
                ergebnisse.put((skript_laeuft(), None))
            except (OSError, ValueError, subprocess.SubprocessError) as fehler:
                ergebnisse.put((None, str(fehler)))
        threading.Thread(target=lesen, daemon=True).start()

    def start():
        if zustand['wartet'] or zustand['abbruch']:
            status.set('Prüfung läuft noch; Start erst nach Bestätigung oder Abbruch-Hinweis.')
            return
        try:
            werte = [feld.get() for feld in felder]
            zustand['args'] = schalter_aus_werten(*werte)
            zustand['werte'] = werte
            zustand['wartet'] = True
            status.set('Prüfe auf laufendes Aus-Skript …')
            abfragen()
        except (ValueError, argparse.ArgumentTypeError) as fehler:
            # argparse.ArgumentTypeError ist kein ValueError; Eingabefehler im Fenster zeigen.
            status.set(f'Eingabe nicht gültig: {fehler}')

    def stopp():
        kind = zustand['kind']
        zustand['abbruch_kind'] = None
        if kind is not None:
            if kind.poll() is None:
                zustand['abbruch_kind'] = kind
            else:
                zustand['kind'] = None
        zustand['abbruch'] = True
        zustand['wartet'] = False
        zustand['abbruch_fehler'] = None
        try:
            abbrechen()
            status.set('Abbruch läuft')
        except (OSError, ValueError, subprocess.SubprocessError) as fehler:
            zustand['abbruch_fehler'] = str(fehler)
            print(f'Abbruch: {fehler}', file=sys.stderr)
            status.set(ABBRUCH_UNBESTAETIGT)
        abfragen()
        zustand['abbruch_ende'] = time.monotonic() + ABBRUCH_HINWEIS_MS / 1000

        def hinweis():
            if zustand['abbruch'] and time.monotonic() >= zustand['abbruch_ende']:
                zustand['abbruch'] = False
                zustand['abbruch_kind'] = None
                status.set(ABBRUCH_UNBESTAETIGT)
        fenster.after(ABBRUCH_HINWEIS_MS, hinweis)

    def ergebnisse_pruefen():
        kind = zustand['kind']
        if kind is not None and kind.poll() is not None:
            zustand['kind'] = None
        try:
            while True:
                laeuft, fehler = ergebnisse.get_nowait()
                kind = zustand['kind']
                if kind is not None and kind.poll() is None:
                    laeuft = True
                if fehler:
                    status.set(f'Prozesszustand unbekannt: {fehler}')
                    zustand['wartet'] = False
                    if zustand['abbruch']:
                        fenster.after(FENSTER_TAKT_MS, abfragen)
                elif zustand['abbruch']:
                    if not laeuft:
                        zustand['abbruch'] = False
                        abbruch_kind = zustand['abbruch_kind']
                        if (abbruch_kind is not None and abbruch_kind.poll() == 0
                                and zustand['abbruch_fehler'] is None):
                            status.set('Abgebrochen. Neustart möglich.')
                        else:
                            status.set(ABBRUCH_UNBESTAETIGT)
                        zustand['abbruch_kind'] = None
                    else:
                        fenster.after(FENSTER_TAKT_MS, abfragen)
                elif zustand['wartet']:
                    zustand['wartet'] = False
                    if laeuft:
                        status.set('Aus-Skript läuft schon; kein Zweitstart.')
                    else:
                        try:
                            WERTE_DATEI.parent.mkdir(parents=True, exist_ok=True)
                            WERTE_DATEI.write_text(json.dumps(zustand['werte']), encoding='utf-8')
                            startzeit = datetime.now(timezone.utc).isoformat()
                            zustand['kind'] = subprocess.Popen(
                                [konsolen_python(), str(SKRIPT), *zustand['args'], '--start-zeit', startzeit],
                                creationflags=subprocess.CREATE_NEW_CONSOLE)
                            status.set('Gestartet. Ablauf im Konsolenfenster.')
                        except OSError as exc:
                            status.set(f'Start fehlgeschlagen: {exc}')
        except queue.Empty:
            pass
        fenster.after(ERGEBNIS_TAKT_MS, ergebnisse_pruefen)

    tk.Button(fenster, text='Start', command=start).grid(row=5, column=0)
    tk.Button(fenster, text='Abbrechen', command=stopp).grid(row=5, column=1)
    fenster.after(ERGEBNIS_TAKT_MS, ergebnisse_pruefen)
    fenster.mainloop()


if __name__ == '__main__':
    main()
