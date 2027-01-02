"""Sitzungs-Platz-Sperre je Rechner, SYS-BAUPLATZ-01 E1/E1b/E1c/E2/E8 (#4833).

Kein Ablaufdatum: PID UND Startzeit des obersten Agenten halten den Platz.
FileLock schuetzt nur die kurzen lokalen Transaktionen, nie den schweren Lauf.
E8: nur der erzwungene Eingriff schreibt eine Zeile an #1358; der Stand wird
mit zeigen abgefragt.
Exit 6: eigener Warteplatz eines laufenden belegen-Aufrufs ist weg (z. B. per
--warteplatz geloest oder vom anderen Helfer freigegeben); der Aufruf reiht
sich nie neu ein.
E9: `laufen`, `nachsehen`, `abbrechen` (Huelle in scripts/bauplatz_lauf.py):
der Platz haengt am Lauf und wird beim Ende des Befehls zurueckgegeben.
"""
import argparse
import json
import os
import socket
import sys
import time
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psutil
from filelock import FileLock

# Wert / Quelle / Konsequenz: Plan "Werte", Praxis #1358 seit 2026-12-16;
# bau bewusst 1 statt Papierwert 2; gui/mess laut Paketplan je 1, je Rechner.
STELLEN = {'bau': 1, 'gui': 1, 'mess': 1}
# 5 s / Plan: BAUCH, kuerzester schwerer Lauf 11.4 s / max. 5 s Leerlauf
# Start-zu-Start (Schlaf = Takt minus Verarbeitung), 12 Lesungen pro Minute und
# Wartendem; niemals eine Ablauf-Frist.
WARTETAKT_S = 5.0
# 300 s / startkoordination.LEBENSZEICHEN_S / max. 12 Pulse pro Stunde.
LEBENSZEICHEN_S = 300.0
# 0.01 s / startkoordination._lebt / PID-Wiedervergabe erkennen (OS-Aufloesung).
START_TOLERANZ = .01
# 1358 / Q1 "einen Leseort" / beide Rechner bleiben fuer den Planer sichtbar.
ZIEL_TICKET = 1358
# Nur Tests / Plan "Ablage" / Tests schreiben nie nach ProgramData.
TEST_DIR_ENV = 'KS_BAUPLATZ_TEST_DIR'


def _exit(code):
    # E9: Exit-Codes ueber 31 Bit (z. B. 0xC0000005) verfaelscht sys.exit unter
    # Windows (Probe e9_job_probe.log); ExitProcess nicht.
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == 'nt' and not 0 <= code <= 0x7FFFFFFF:
        import ctypes
        ctypes.windll.kernel32.ExitProcess(ctypes.c_uint(code & 0xFFFFFFFF))
    sys.exit(code)


def _ausgabe(text, *, fehler=False):
    print(str(text).encode('ascii', 'backslashreplace').decode('ascii'),
          file=sys.stderr if fehler else sys.stdout, flush=True)


def _ident(pid=None):
    p = psutil.Process(pid)
    return {'pid': p.pid, 'start': p.create_time()}


def _lebt(ident):
    # Muster startkoordination._lebt: nur PID plus create_time (Toleranz).
    # Kein status()-Aufruf: psutil.Process.status() kostet unter Windows
    # gemessen 15-47 ms je Aufruf (proc_is_suspended), create_time 0 ms;
    # unter der kurzen Ordner-Sperre wird _lebt je Transaktion mehrfach
    # gerufen. NoSuchProcess/ZombieProcess belegen den Tod.
    try:
        p = psutil.Process(ident['pid'])
        return abs(p.create_time() - ident['start']) < START_TOLERANZ
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
    except psutil.AccessDenied:
        return True  # Unlesbar ist kein Todesbeweis.


def _sitzung():
    agent = None
    # Nur Bildnamen, nie cmdline/Umgebung (kann Zugangsdaten enthalten).
    for p in psutil.Process().parents():
        try:
            if p.name().lower().removesuffix('.exe') in ('claude', 'codex', 'opencode'):
                agent = _ident(p.pid)
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied as exc:
            raise ValueError('Sitzungs-Prozesskette nicht lesbar') from exc
    if agent is None:
        raise ValueError('kein Sitzungs-Prozess gefunden')
    return agent


def ordner():
    if os.environ.get(TEST_DIR_ENV):
        return Path(os.environ[TEST_DIR_ENV])
    # ProgramData / Muster startkoordination.ordner / kontenuebergreifende Reihe.
    return Path(os.environ.get('ProgramData', r'C:\ProgramData')) / 'ks_bauplatz'


def _warteplatz_hinweis(stelle):
    # Cr-58ca36d6d069-ae5c26a-2: der Warteplatz bleibt der Sitzung und kann ihr
    # automatisch zugeteilt werden; die Meldung nennt Weg und Rueckgabe.
    return ('Warteplatz bleibt; der Platz kann dieser Sitzung automatisch zugeteilt '
            f'werden; mit "zeigen" oder erneutem "belegen" nachsehen; nicht mehr '
            f'gebraucht: "freigeben {stelle}"')


ABLAGE_HINWEIS = ('Ablage unlesbar in {ordner}; nicht neu angelegt. Vorgehen: '
                  'docs/tech/scripts/12f_bauplatz.md, Abschnitt '
                  '"Ablage nach einem Rechner-Absturz unlesbar"')


def _zeit():
    return datetime.now(UTC).isoformat()


def _lesen(p):
    return json.loads(p.read_text(encoding='utf-8'))


def _ersetzen(p, text):
    # Pannenhilfe #5899 (Absturz-Fund 2026-12-30): ohne erzwungenes Schreiben auf
    # die Platte kann ein Rechner-Absturz die ersetzte Datei als Nullen hinterlassen.
    # Reihenfolge: Zwischendatei schreiben, flush, fsync, erst danach ersetzen.
    # Ein Fehler (auch beim fsync) ist ein Schreibfehler; die alte Datei bleibt.
    tmp = p.with_suffix('.tmp')
    try:
        with tmp.open('w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        # Nach dem Anlegen darf keine Zwischendatei liegen bleiben; ein Fehler
        # beim Entfernen verdeckt den urspruenglichen Fehler nicht.
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class _ZustandKaputt(ValueError):
    """zustand.json selbst ist nicht lesbar oder nicht gueltig (nur dann der Hinweis)."""


def _zustand_lesen(path):
    # Begruendung: nur unlesbarer INHALT (ValueError) ist _ZustandKaputt und bekommt den
    # Wegraeum-Hinweis. Ein Lesefehler (OSError, z. B. gesperrte Datei) heisst: die Datei
    # ist heil; Wegraeumen liesse laufende Belegungen verschwinden. Also kein Hinweis.
    try:
        return _lesen(path)
    except ValueError as exc:
        raise _ZustandKaputt(f'{type(exc).__name__}: {exc}') from exc


def _schreiben(p, value):
    _ersetzen(p, json.dumps(value, ensure_ascii=True))


def _log(root, name, event):
    with (root / name).open('a', encoding='utf-8') as f:
        f.write(json.dumps(event, ensure_ascii=True) + '\n')


def _protokoll_fehler(root, exc):
    # Nach festgeschriebenem Zustand: laut melden + zaehlen, aber der
    # Exit-Code spiegelt den wirklichen Sperrzustand (kein Exit 1).
    _ausgabe(f'Ereignis-Protokoll nicht geschrieben: {type(exc).__name__}: {exc}; '
             'Zustand gilt trotzdem', fehler=True)
    try:
        _log(root, 'fehler.jsonl', {'zeit': _zeit(), 'ereignis': 'protokoll-fehler',
                                    'typ': type(exc).__name__})
    except OSError:
        _ausgabe('Protokollfehler NICHT gezaehlt: Fehlerprotokoll unlesbar', fehler=True)


@contextmanager
def _transaktion(root, pending=None, ohne=False):
    root.mkdir(parents=True, exist_ok=True)
    # Ohne Frist / filelock Vergleich S1,S2 / toter Lock-Halter gibt frei;
    # nur Lesen/Schreiben lokal, kein Warten/Netz innerhalb der Sperre.
    with FileLock(str(root / 'kurz.lock')):
        path = root / 'zustand.json'
        if path.exists():
            state = _zustand_lesen(path)
            # Eigene persistente Form muss vollstaendig sein, kein leerer Ersatz.
            try:
                if (not isinstance(state, dict)
                        or set(state) != {'nummern', 'eintraege', 'ereignisse'}
                        or set(state['nummern']) != set(STELLEN)
                        or not isinstance(state['eintraege'], list)
                        or not isinstance(state['ereignisse'], list)):
                    raise ValueError('ungueltiges Zustandsformat')
                for e in state['eintraege']:
                    if (e['stelle'] not in STELLEN or e['zustand'] not in ('belegt', 'wartet')
                            or not isinstance(e['halter']['start'], (int, float))):
                        raise ValueError('ungueltiger Eintrag')
            except (ValueError, KeyError, TypeError) as exc:
                if isinstance(exc, _ZustandKaputt):
                    raise
                raise _ZustandKaputt(f'{type(exc).__name__}: {exc}') from exc
        else:
            # Fail-closed: zustand.json fehlt, aber andere Ablage-Dateien liegen
            # (z. B. ereignisse.jsonl): niemals ueberschreiben, Exit 1.
            # Nur eine ganz leere Ablage (ggf. mit eigenem kurz.lock) neu anlegen.
            # Cr-e58d21c31e09-8e81144-2: auch fehler.jsonl ist eine vorhandene
            # Ablage; ein protokoll- oder versand-fehler darin beweist, dass es
            # schon einen Zustand gab (auswerten auf leerer Ablage schreibt
            # darum keinen fehler.jsonl-Eintrag mehr).
            andere = [p.name for p in root.iterdir() if p.name != 'kurz.lock']
            if andere:
                raise _ZustandKaputt('zustand.json fehlt bei vorhandenen Ablage-Dateien: '
                                     + ', '.join(sorted(andere)))
            state = {'nummern': dict.fromkeys(STELLEN, 0), 'eintraege': [], 'ereignisse': []}
        vorher = json.dumps(state, ensure_ascii=True)
        # Zustand UND Ereignisse haben genau einen Commit-Punkt (os.replace).
        # JSONL ist nur die atomar erneuerbare Sicht; kein Vorab-Anhaengen.
        if path.exists():
            _protokoll_exportieren(root, state)
        yield state
        for event in pending or []:
            if ohne:
                event.pop('zeile', None)
            state['ereignisse'].append(event)
        # Unveraenderter Wartetakt-Zyklus schreibt nichts: kein Leerlauf-I/O und
        # keine langen Lock-Haltezeiten, die andere Aufrufe aushungern koennten.
        if json.dumps(state, ensure_ascii=True) == vorher:
            return
        _schreiben(path, state)
        try:
            _protokoll_exportieren(root, state)
        except OSError as exc:
            _protokoll_fehler(root, exc)


def _protokoll_exportieren(root, state):
    path = root / 'ereignisse.jsonl'
    text = ''.join(json.dumps(e, ensure_ascii=True) + '\n' for e in state['ereignisse'])
    if path.exists() and path.read_text(encoding='utf-8') == text:
        return
    _ersetzen(path, text)


def _kommentar_senden(nr, text):
    # Versandmuster lastwaechter; Imports erst an der echten Netz-Grenze.
    import absender_vormerkung
    import ticket_sitzung
    ticket_sitzung._gh('issue', 'comment', str(nr), '--body',
                      absender_vormerkung.mit_sitzungsmarke(text))


def _ereignis(root, pending, entry, kind, *, warteplatz_schalter=False, **extra):
    event = {**entry, 'zeit': _zeit(), 'ereignis': kind,
             'rechner': socket.gethostname(), **extra}
    pending.append(event)
    if kind != 'erzwungen':
        # E8 (#4833, Auftrag #1358, Hans' "ja" 2026-12-24): belegt (auch
        # Uebergabe), wartet, frei, fremd-frei und tot-frei schreiben keinen
        # Kommentar mehr an #1358; der Planer liest den Stand mit zeigen.
        # Das Ablage-Format bleibt unveraendert (alte Ereignisse mit `zeile`
        # bleiben lesbar und werden nie nachgesendet).
        return
    if extra.get('von_warteplatz'):
        # Cr-2: ein geloester Warteplatz gibt keine Stelle frei; die Zeile
        # nennt ausdruecklich "Warteplatz geloest" statt "frei". Ohne den
        # Schalter --warteplatz bleibt nur der tote Fall (lebende fremde
        # Sitzungen sind mit Exit 2 abgewiesen): Protokoll ja, keine Zeile.
        if warteplatz_schalter:
            event['zeile'] = (
                f"Rechner {event['rechner']} Stelle {entry['stelle']} "
                f"Warteplatz geloest (#{entry['ticket']}, erzwungen: {extra['grund']}) "
                f"\u2014 bauplatz")
        return
    paket = f", {entry['paket']}" if entry['paket'] else ''
    event['zeile'] = (f"Rechner {event['rechner']} Stelle {entry['stelle']} "
                      f"frei (erzwungen: {extra['grund']}) "
                      f"(#{entry['ticket']}{paket}) \u2014 bauplatz")


def _versenden(root, pending, ohne):
    # E2: synchron im ausloesenden Aufruf, aber erst NACH festgeschriebenem
    # Zustand und Protokoll. Ein Fehler wird laut gemeldet und gezaehlt; der
    # Exit-Code folgt dem Sperrzustand, nicht dem Netz.
    if ohne or not pending:
        return
    for event in pending:
        line = event.get('zeile')
        if not line:
            continue
        try:
            _kommentar_senden(ZIEL_TICKET, line)
        except (Exception, SystemExit):  # noqa: BLE001 - nur Versandgrenze
            _ausgabe('Zeile an #1358 nicht geschrieben; Sperre wirkt trotzdem', fehler=True)
            try:
                with FileLock(str(root / 'kurz.lock')):
                    _log(root, 'fehler.jsonl', {'zeit': _zeit(),
                                              'ereignis': 'versand-fehler',
                                              'ticket': ZIEL_TICKET})
            except OSError:
                _ausgabe('Versandfehler NICHT gezaehlt: Fehlerprotokoll unlesbar', fehler=True)


def _abbruch_wartet(root, e):
    import bauplatz_lauf  # erst hier: bauplatz_lauf importiert dieses Modul
    return bauplatz_lauf.abbruch_wartet(root, e.get('lauf'))


def _bereinigen(root, state, pending, ausnahme=None):
    for e in list(state['eintraege']):
        if e is ausnahme:
            continue
        if not _lebt(e['halter']):
            if e.get('art') == 'lauf' and _abbruch_wartet(root, e):
                # E9 Runde 3 cr-2: ein laufendes `abbrechen` wartet noch auf die Prozesse des
                # Jobs; der Platz geht erst mit seinem Ende weiter (es faellt mit abbrechen).
                continue
            if e['zustand'] == 'belegt':
                _ereignis(root, pending, e, 'tot-frei', grund='Sitzung beendet')
            else:
                _ereignis(root, pending, e, 'warte-ende', grund='Sitzung beendet')
            state['eintraege'].remove(e)


def _aktiv(e):
    # E1b (Befund 184): Warteplatz gehoert der Sitzung, nicht dem einzelnen
    # Warte-Aufruf; auch ein beendeter Aufruf zaehlt, solange die Sitzung lebt.
    return e['zustand'] == 'wartet' and _lebt(e['halter'])


def _vorn(entries, stelle):
    active = [e for e in entries if e['stelle'] == stelle and _aktiv(e)]
    return min(active, key=lambda e: e['nr']) if active else None


def _einlass(entries, own):
    if _vorn(entries, own['stelle']) is not own:
        return False
    if sum(e['stelle'] == own['stelle'] and e['zustand'] == 'belegt'
           for e in entries) >= STELLEN[own['stelle']]:
        return False
    # mess / K-mess Paketplan / Maschine exklusiv, beide Richtungen;
    # aktive mess-Spitze sperrt auch neue bau/gui-Anfragen (kein Verhungern).
    if own['stelle'] == 'mess':
        return not any(e['zustand'] == 'belegt' for e in entries)
    return (not any(e['stelle'] == 'mess' and e['zustand'] == 'belegt' for e in entries)
            and _vorn(entries, 'mess') is None)


def _vergeben(root, entries, pending, ausnahme=None):
    # E1b: Wird eine Stelle frei (Freigabe, Planer-Freigabe, Tot-Bereinigung),
    # erhaelt sie der aelteste Wartende mit lebender Sitzung, auch wenn sein
    # Warte-Aufruf nicht laeuft; der vergebende Aufruf setzt den Eintrag auf
    # belegt und schreibt Ereignis belegt mit Vermerk uebergeben. Tote Sitze
    # sind vorher durch _bereinigen entfernt; _vorn prueft _lebt(halter).
    for stelle in STELLEN:
        while True:
            front = _vorn(entries, stelle)
            if front is None or front is ausnahme or not _einlass(entries, front):
                break
            front['zustand'] = 'belegt'
            front['seit'] = _zeit()
            _ereignis(root, pending, front, 'belegt', uebergeben=True)


def _belegen(root, args, halter):
    last_pulse = time.monotonic()
    new = False
    aufruf = _ident()
    meine_nr = None
    while True:
        zyklus_start = time.monotonic()
        pending = []
        with _transaktion(root, pending, args.ohne_zeile) as state:
            _bereinigen(root, state, pending)
            entries = state['eintraege']
            own = next((e for e in entries if e['stelle'] == args.stelle
                        and e['halter'] == halter), None)
            if own is not None:
                meine_nr = own['nr']
            # Jeder bereinigende Aufruf vergibt eine freie Stelle an aeltere
            # Wartende mit lebender Sitzung; own uebernimmt seine Stelle unten
            # selbst (laufender Warte-Aufruf endet mit Exit 0, nicht 4).
            _vergeben(root, entries, pending, ausnahme=own)
            # Cr-3: wurde der eigene Warteplatz per --warteplatz geloest (Eintrag
            # weg, Ereignis erzwungen/von_warteplatz fuer diese Nummer), darf
            # dieser laufende Aufruf sich nicht neu einreihen: Exit 6.
            geloest = None
            weg = None
            if own is None and meine_nr is not None:
                geloest = next((ev for ev in state['ereignisse']
                                if ev['ereignis'] == 'erzwungen'
                                and ev.get('von_warteplatz')
                                and ev.get('nr') == meine_nr
                                and ev.get('stelle') == args.stelle), None)
                weg = next((ev for ev in reversed(state['ereignisse'])
                            if ev.get('nr') == meine_nr and ev.get('stelle') == args.stelle
                            and ev['ereignis'] in ('warte-ende', 'fremd-frei', 'frei', 'tot-frei')),
                           None)
            if geloest is not None:
                result = 6
                message = (f"Warteplatz wurde von #{geloest['aufrufer_ticket']} "
                           f"geloest: {geloest['grund']}")
            elif own is None and meine_nr is not None:
                # E9 Punkt 14: der eigene Eintrag eines laufenden Aufrufs ist weg
                # (z. B. vom anderen Helfer derselben Sitzung freigegeben): nie neu
                # einreihen, sondern mit Exit 6 und dem Grund enden.
                result = 6
                message = (f"Warteplatz nr {meine_nr} ist nicht mehr da "
                           f"({(weg or {}).get('grund', 'freigegeben')}); nicht neu eingereiht")
            elif own and own['zustand'] == 'belegt':
                if own.get('aufruf') == aufruf:
                    # Uebergabe an diesen noch laufenden Warte-Aufruf: belegt,
                    # Exit 0; Exit 4 gilt nur einem spaeteren neuen Aufruf.
                    result = 0
                    message = f"belegt {args.stelle} Platz {own['nr']}"
                else:
                    _ereignis(root, pending, own, 'schon-belegt')
                    result = 4
                    message = (f"schon von dieser Sitzung belegt (seit {own['seit']}, "
                               f"Paket {own['paket']})")
            elif any(e['halter'] == halter and e['zustand'] == 'belegt'
                     and (args.stelle == 'mess' or e['stelle'] == 'mess') for e in entries):
                # Eigene inkompatible Plaetze koennen nie von selbst frei werden:
                # Eingabefehler statt eines unendlich auf sich selbst Wartenden.
                result = 2
                message = 'eigene Belegung zuerst freigeben (mess schliesst bau/gui aus)'
            elif (args.stelle in ('bau', 'gui')
                  and any(e['halter'] == halter and e['zustand'] == 'belegt' for e in entries)
                  and _vorn(entries, 'mess') is not None):
                # Pruefrunde 1: eigene Belegung blockiert die aktive mess-Spitze,
                # die ihrerseits jede neue bau/gui-Anfrage sperrt. Ein weiteres
                # belegen wartete endlos auf sich selbst: Eingabefehler statt Stau.
                result = 2
                message = 'eigene Belegung zuerst freigeben (mess wartet)'
            else:
                new = own is None
                if new:
                    state['nummern'][args.stelle] += 1
                    own = {'nr': state['nummern'][args.stelle], 'stelle': args.stelle,
                           'ticket': args.ticket, 'paket': args.paket, 'halter': halter,
                           'aufruf': aufruf, 'seit': _zeit(), 'zustand': 'wartet'}
                    entries.append(own)
                    meine_nr = own['nr']
                own['aufruf'] = aufruf
                if _einlass(entries, own):
                    own['zustand'] = 'belegt'
                    own['seit'] = _zeit()
                    _ereignis(root, pending, own, 'belegt')
                    result, message = 0, f"belegt {args.stelle} Platz {own['nr']}"
                else:
                    if new:
                        _ereignis(root, pending, own, 'wartet')
                    holders = [f"#{e['ticket']} Sitzung {e['halter']['pid']}"
                               for e in entries if e['zustand'] == 'belegt']
                    result = 3
                    message = f"wartet {args.stelle} Platz {own['nr']}; Halter: {', '.join(holders)}"
        # Reihenfolge je Takt (Audit Runde 3): (1) Sperre, bereinigen,
        # Uebernahme pruefen und Zustand festschreiben, (2) Sperre loesen,
        # (3) erst dann alle anstehenden Zeilen synchron senden. Keine Zeile
        # wird bis zum Verlassen der Warteschleife zurueckgehalten; "wartet"
        # entsteht nur beim ersten Anstellen (new), nie im Takt. Der
        # Exit-Entscheid steht vor dem Versand fest; ein Versandfehler wird
        # laut gemeldet und gezaehlt, aendert den Exit-Code nicht.
        _versenden(root, pending, args.ohne_zeile)
        if result != 3 or args.nicht_warten:
            if result == 3 and args.nicht_warten:
                message = f'{message}; {_warteplatz_hinweis(args.stelle)}'
            _ausgabe(message)
            return result
        now = time.monotonic()
        if new:
            _ausgabe(message, fehler=True)
        if now - last_pulse >= LEBENSZEICHEN_S:
            _ausgabe('Lebenszeichen: ' + message, fehler=True)
            # Abstand ab ausgegebener Zeile: langsame Ausgabe darf nicht zu
            # zwei kurz aufeinanderfolgenden Lebenszeichen fuehren.
            last_pulse = time.monotonic()
        # Zyklus Start-zu-Start hoechstens WARTETAKT_S: Schlaf = Takt minus
        # bisheriger Verarbeitungszeit in diesem Zyklus.
        rest = WARTETAKT_S - (time.monotonic() - zyklus_start)
        if rest > 0:
            time.sleep(rest)


def _freigeben(root, args, halter):
    pending = []
    with _transaktion(root, pending, args.ohne_zeile) as state:
        candidates = [e for e in state['eintraege'] if e['stelle'] == args.stelle
                      and (e['ticket'] == args.fuer if args.fuer is not None
                           else e['halter'] == halter)]
        if args.warteplatz:
            # Audit E1c Runde 2 (cr-e24889576e8a): --warteplatz meint den
            # Warteplatz, nie den belegten Eintrag desselben Tickets/Stelle.
            candidates = [e for e in candidates if e['zustand'] == 'wartet']
        # --fuer bezeichnet zuerst den gehaltenen Platz, nicht eine aeltere
        # ruhende Nummer einer anderen Sitzung desselben Tickets.
        target = min(candidates, key=lambda e: (e['zustand'] != 'belegt', e['nr']), default=None)
        # Fremde Tot-Freigabe muss vor automatischem Bereinigen belegt werden.
        _bereinigen(root, state, pending, ausnahme=target)
        if target is None:
            if args.warteplatz and any(
                    e['stelle'] == args.stelle and e['ticket'] == args.fuer
                    and e['zustand'] == 'belegt' for e in state['eintraege']):
                # Cr-1: kein wartet-Kandidat bleibt, aber ein belegter Eintrag
                # desselben Tickets/Stelle: Uebergabe im Sekundenfenster, keine
                # stille Umdeutung in eine Zwangs-Freigabe der Belegung.
                result = 2
                message = ('Eintrag ist inzwischen belegt \u2014 ohne --warteplatz '
                           'erneut aufrufen, wenn die Belegung geloest werden soll')
            else:
                result, message = 2, 'kein eigener/fremder Eintrag gefunden'
        else:
            alive = _lebt(target['halter'])
            # E9 Runde 6: ein Lauf mit toter Huelle, auf dessen Prozesse `abbrechen` noch wartet,
            # gilt als noch gehalten (nicht als tot): ohne --erzwingen Exit 5, nichts wird
            # uebergeben; mit --erzwingen zaehlt es als Doppelbelegung (halter_lebte).
            gehalten = (not alive and target.get('art') == 'lauf'
                        and _abbruch_wartet(root, target))
            if args.fuer is not None and gehalten and not args.erzwingen:
                result = 5
                message = (f"Platz noch gehalten: `abbrechen` wartet auf die Prozesse des Laufs "
                           f"{target['lauf']} (Huelle tot); Zwangs-Freigabe: "
                           '--erzwingen --grund "<Text>"')
            elif args.fuer is not None and alive and not args.erzwingen:
                result = 5
                message = (f"Halter lebt (Sitzung {target['halter']['pid']}, "
                           f"seit {target['seit']}); Zwangs-Freigabe: "
                           '--erzwingen --grund "<Text>"')
            elif (args.erzwingen and args.fuer is not None and target['zustand'] == 'wartet'
                  and alive and target['halter'] != halter and not args.warteplatz):
                # E1c (Befund 196): --fuer meint den Eintrag DIESES Tickets, nicht
                # "zugunsten von"; ein lebender fremder Warteplatz wird ohne
                # ausdruecklichen Schalter --warteplatz nicht per Zwang geloescht.
                eigener = next((e for e in state['eintraege'] if e['zustand'] == 'belegt'
                                and e['halter'] == halter), None)
                gemeint = eigener['ticket'] if eigener else args.ticket
                result = 2
                message = (f"Warteplatz nr {target['nr']} von #{target['ticket']} \u2014 "
                           f"gemeint ist vermutlich die Belegung von #{gemeint}? "
                           "(fremden Warteplatz loesen: --warteplatz)")
            else:
                kind, extra = 'frei', {}
                if target['zustand'] == 'wartet':
                    if args.fuer is not None and args.erzwingen:
                        # Pruefrunde 1: der bewusste Eingriff gegen einen
                        # Warteplatz bleibt im Protokoll (Aufrufer, erzwungen,
                        # Grund) und zaehlt in auswerten als erzwungen; kein
                        # Halter, also kein Doppelbelegungs-Fall und keine
                        # falsche "frei"-Zeile an #1358.
                        kind = 'erzwungen'
                        extra = {'aufrufer_ticket': args.ticket, 'halter_lebte': alive or gehalten,
                                 'grund': args.grund, 'von_warteplatz': True}
                    elif args.fuer is not None:
                        kind = 'warte-ende'
                        extra = {'aufrufer_ticket': args.ticket,
                                 'grund': 'Halter tot' if not alive else 'freigegeben'}
                    else:
                        # Eigener Warteplatz: warte-ende, keine falsche "frei"-Zeile
                        # an #1358 (die Stelle bleibt ggf. von anderer Sitzung belegt).
                        kind, extra = 'warte-ende', {'grund': 'freigegeben'}
                elif args.fuer is not None:
                    kind = 'erzwungen' if args.erzwingen else 'fremd-frei'
                    extra = {'aufrufer_ticket': args.ticket, 'halter_lebte': alive or gehalten,
                             'grund': args.grund if args.erzwingen else 'Halter tot'}
                _ereignis(root, pending, target, kind,
                          warteplatz_schalter=bool(args.warteplatz), **extra)
                state['eintraege'].remove(target)
                result, message = 0, ('Warteplatz freigegeben'
                                      if kind == 'warte-ende' or extra.get('von_warteplatz')
                                      else 'frei')
            # Auch eine beim Bereinigen frei gewordene Stelle geht an den
            # aeltesten Wartenden mit lebender Sitzung (E1b).
            _vergeben(root, state['eintraege'], pending)
    _versenden(root, pending, args.ohne_zeile)
    _ausgabe(message)
    return result


def _frueherer_versandfehler(root):
    # E9 Punkt 19: die Meldung ueber frueher gezaehlte Versandfehler kommt nur noch
    # bei zeigen (Bitte des Planers #1358), mit Zahl und Zeitpunkt des letzten.
    errors = root / 'fehler.jsonl'
    if not errors.exists():
        return
    with FileLock(str(root / 'kurz.lock')):
        zeilen = [json.loads(line) for line in errors.read_text(encoding='utf-8').splitlines()]
    fehler = [e for e in zeilen if e['ereignis'] in ('versand-fehler', 'versandstart-fehler')]
    if fehler:
        _ausgabe(f"{len(fehler)} protokollierte Versandfehler, zuletzt {fehler[-1]['zeit']}; "
                 f'siehe {errors}', fehler=True)


def _zeigen(root, args):
    _frueherer_versandfehler(root)
    pending = []
    with _transaktion(root, pending, args.ohne_zeile) as state:
        _bereinigen(root, state, pending)
        _vergeben(root, state['eintraege'], pending)
        out = {s: {'halter': None, 'wartende': []} for s in STELLEN}
        for e in sorted(state['eintraege'], key=lambda e: e['nr']):
            view = {**e, 'alter_s': max(0, time.time() - datetime.fromisoformat(e['seit']).timestamp()),
                    'lebt': _lebt(e['halter']), 'aktiv': _aktiv(e)}
            if e['zustand'] == 'belegt':
                out[e['stelle']]['halter'] = view
            else:
                out[e['stelle']]['wartende'].append(view)
    _versenden(root, pending, args.ohne_zeile)
    if args.json:
        _ausgabe(json.dumps(out))
    else:
        for s, group in out.items():
            _ausgabe(f"{s}: Halter {json.dumps(group['halter'])}; Wartende {json.dumps(group['wartende'])}")
    return 0


def _datum(iso):
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        raise ValueError('Zeitstempel ohne Zeitzone')
    return dt.astimezone(UTC)


def _auswerten(root, args):
    # Cr-e58d21c31e09-8e81144-2: eine leere Ablage (kein zustand.json, kein
    # ereignisse.jsonl) meldet laut Exit 1, legt aber nichts an (kein
    # kurz.lock, kein fehler.jsonl): es gab nie einen Zustand, dessen Fehler zu
    # zaehlen waere. fehler.jsonl allein ist darum wieder ein Grund fuer Exit 1
    # in _transaktion (ein protokoll-/versand-fehler beweist einen Zustand).
    if not (root / 'zustand.json').exists() and not (root / 'ereignisse.jsonl').exists():
        raise _LeereAblage('leer: kein zustand.json und kein ereignisse.jsonl vorhanden; '
                           'nichts angelegt, nichts gezaehlt')
    since = datetime.combine(date.fromisoformat(args.seit), datetime.min.time(), UTC)
    now = datetime.now(UTC)
    rows, intervals, opened = {}, [], {}

    def row(machine, station, dt):
        year, week, _ = dt.isocalendar()
        key = (machine, station, f'{year}-W{week:02}')
        if key not in rows:
            rows[key] = {'rechner': machine, 'stelle': station, 'woche': key[2],
                         'ueberlappungen': 0, 'exit4': 0, 'erzwungen': 0, 'doppelbelegungen': 0}
        return rows[key]

    # Fehlendes/unlesbares Protokoll ist Fehler 1, niemals erfundene Null.
    with FileLock(str(root / 'kurz.lock')):
        if (root / 'zustand.json').exists():
            _protokoll_exportieren(root, _zustand_lesen(root / 'zustand.json'))
        events = [json.loads(line) for line in (root / 'ereignisse.jsonl').read_text(encoding='utf-8').splitlines()]
    for event in sorted(events, key=lambda e: _datum(e['zeit'])):
        dt = _datum(event['zeit'])
        machine, station = event['rechner'], event['stelle']
        key = (machine, station, event['nr'])
        kind = event['ereignis']
        if kind == 'belegt':
            if key in opened:
                raise ValueError('doppelter Intervall-Anfang')
            opened[key] = dt
        elif kind in ('frei', 'tot-frei', 'fremd-frei', 'erzwungen') and key in opened:
            intervals.append((key, opened.pop(key), dt))
        if since <= dt <= now:
            r = row(machine, station, dt)
            if kind == 'schon-belegt':
                r['exit4'] += 1
            if kind == 'erzwungen':
                r['erzwungen'] += 1
                # Ein erzwungener Eingriff gegen einen Warteplatz hatte keinen
                # Halter (kein Lauf kann weiterlaufen): zaehlt als erzwungen,
                # nicht als Doppelbelegung.
                if event.get('halter_lebte') and not event.get('von_warteplatz'):
                    r['doppelbelegungen'] += 1
    intervals.extend((key, start, now) for key, start in opened.items())

    def weeks(start, end):
        cursor = max(start, since)
        end = min(end, now)
        while cursor < end:
            yield cursor
            monday = cursor.date() - timedelta(days=cursor.weekday())
            cursor = datetime.combine(monday + timedelta(days=7), datetime.min.time(), UTC)

    for key, start, end in intervals:
        for dt in weeks(start, end):
            row(key[0], key[1], dt)
    # Paarweise Schnittmenge je Stelle/Rechner; halboffene Intervalle [belegt,frei).
    for i, (key, start, end) in enumerate(intervals):
        for other, start2, end2 in intervals[i+1:]:
            if key[:2] == other[:2]:
                for dt in weeks(max(start, start2), min(end, end2)):
                    r = row(key[0], key[1], dt)
                    r['ueberlappungen'] += 1
                    r['doppelbelegungen'] += 1
    result = [rows[k] for k in sorted(rows)]
    _ausgabe(json.dumps(result) if args.json else '\n'.join(str(r) for r in result))
    return 0


class _LeereAblage(ValueError):
    """auswerten auf leerer Ablage: laut Exit 1, aber kein fehler.jsonl."""


def _parser():
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog='Exit-Codes: 0 ok, 1 Ablage gestoert, 2 Eingabe-/Halter-Fehler, '
               '3 wartet (--nicht-warten), 4 schon von dieser Sitzung belegt, '
               '5 Halter lebt, 6 Warteplatz per --warteplatz geloest')
    sub = p.add_subparsers(dest='befehl', required=True)
    hilfe = {
        'zeigen': 'Halter und Wartende je Stelle. aktiv = wartet und die Sitzung lebt; '
                  'sagt nicht, ob etwas laeuft.',
        'laufen': 'laufen <stelle> [--ticket NR] [--paket ID] [--env NAME]... -- <befehl ...>: '
                  'Platz holen, Befehl laufen lassen, Platz beim Ende zurueckgeben. '
                  'Die Huelle erbt die Umgebung (auch PATH) nicht: --env NAME einzeln oder '
                  'volle Pfade; keine Zugangsdaten in Befehl oder --env (Lauf-Ordner unter '
                  'ProgramData). Unreal ungemessen, im Zweifel Handpaar.',
        'nachsehen': 'Ausgabe und Exit-Code eines Laufs ansehen (liest nur)',
        'abbrechen': 'Lauf beenden (nur aus dessen Sitzung oder Ticket)',
    }
    for name in ('belegen', 'freigeben', 'zeigen', 'auswerten', 'laufen', 'nachsehen', 'abbrechen'):
        q = sub.add_parser(name, description=hilfe.get(name), help=hilfe.get(name))
        q.add_argument('--ticket', type=int)
        q.add_argument('--ohne-zeile', action='store_true', help='nur fuer Tests')
        if name in ('belegen', 'freigeben', 'laufen'):
            q.add_argument('stelle', choices=STELLEN)
        if name in ('nachsehen', 'abbrechen'):
            q.add_argument('lauf', help='Lauf-Nummer (steht in der ersten Zeile von laufen)')
        if name == 'laufen':
            q.add_argument('--paket', default='')
            q.add_argument('--env', action='append', metavar='NAME',
                           help='Umgebungsvariable des Aufrufers einzeln an den Befehl geben')
        if name == 'belegen':
            q.add_argument('--paket', default='')
            q.add_argument('--nicht-warten', action='store_true')
        if name == 'freigeben':
            q.add_argument('--fuer', type=int,
                           help='Eintrag DIESES Tickets loesen (Ticket-Nummer des Eintrags, '
                                'nicht "zugunsten von"); fremder Platz nur bei totem Halter'
                                ' oder mit --erzwingen')
            q.add_argument('--erzwingen', action='store_true')
            q.add_argument('--grund')
            q.add_argument('--warteplatz', action='store_true',
                           help='ausdruecklich den Warteplatz einer fremden lebenden '
                                'Sitzung loesen (Planer-Weg)')
        if name in ('zeigen', 'auswerten'):
            q.add_argument('--json', action='store_true')
        if name == 'auswerten':
            q.add_argument('--seit', required=True)
    return p


def _stand_nach_unterbrechung(args, halter):
    # E9 Punkt 13: die Meldung folgt dem Stand. Nicht lesbar -> alter Hinweis.
    try:
        with FileLock(str(ordner() / 'kurz.lock')):
            state = _lesen(ordner() / 'zustand.json')
        eigene = [e for e in state['eintraege'] if e['stelle'] == args.stelle
                  and e['halter'] == halter]
    except BaseException:  # noqa: BLE001 - Unterbrechung darf nie an der Meldung scheitern
        return None
    return eigene[0] if eigene else {}


def _eigener_fehler(args):
    # E9 Runde 2 (cr-5): eigene Fehler von laufen/nachsehen enden mit 125 (wie die Huelle),
    # damit sie nie mit dem Exit 1 eines Befehls verwechselt werden.
    return 125 if getattr(args, 'befehl', None) in ('laufen', 'nachsehen') else 1


def main(argv=None):
    args = None
    halter = None
    try:
        argv = list(sys.argv[1:] if argv is None else argv)
        lauf_befehl = None
        if argv and argv[0] == 'laufen' and '--' in argv:
            i = argv.index('--')
            argv, lauf_befehl = argv[:i], argv[i + 1:]
        args = _parser().parse_args(argv)
        args.lauf_befehl = lauf_befehl
        if args.befehl in ('laufen', 'nachsehen', 'abbrechen'):
            import bauplatz_lauf
            return getattr(bauplatz_lauf, args.befehl)(args)
        if args.befehl in ('belegen', 'freigeben'):
            import bauplatz_lauf
            lid = bauplatz_lauf.aus_lauf()
            if lid:
                rc, text = bauplatz_lauf.lauf_abweisung(args.befehl, args.stelle, lid)
                _ausgabe(text, fehler=True)
                return rc
        if args.befehl == 'auswerten':
            try:
                date.fromisoformat(args.seit)
            except ValueError:
                _ausgabe('Datum ungueltig: JJJJ-MM-TT erwartet', fehler=True)
                return 2
        if args.befehl == 'freigeben':
            if args.erzwingen and (args.fuer is None or not args.grund or not args.grund.strip()):
                _ausgabe('--erzwingen braucht --fuer und --grund', fehler=True)
                return 2
            if args.grund and not args.erzwingen:
                _ausgabe('--grund braucht --erzwingen', fehler=True)
                return 2
            if args.warteplatz and args.fuer is None:
                _ausgabe('--warteplatz braucht --fuer', fehler=True)
                return 2
        if args.befehl in ('belegen', 'freigeben'):
            try:
                halter = _sitzung()
                if args.ticket is None:
                    from set_schalter import ticket_kennung_aus_cwd
                    ticket = ticket_kennung_aus_cwd(str(Path.cwd()))
                    if ticket is None:
                        raise ValueError('Ticket nicht erkannt; --ticket angeben')
                    args.ticket = int(ticket.removeprefix('ticket-'))
                if args.ticket <= 0 or (args.befehl == 'freigeben' and args.fuer is not None and args.fuer <= 0):
                    raise ValueError('Ticket muss positiv sein')
            except (ValueError, psutil.Error) as exc:
                _ausgabe(str(exc), fehler=True)
                return 2
        root = ordner()
        if args.befehl == 'belegen':
            return _belegen(root, args, halter)
        if args.befehl == 'freigeben':
            return _freigeben(root, args, halter)
        if args.befehl == 'zeigen':
            return _zeigen(root, args)
        return _auswerten(root, args)
    except _LeereAblage as exc:
        # Leere Ablage: laut melden, aber keinen fehler.jsonl-Eintrag anlegen
        # (der machte die Ablage nach cr-e58d21c31e09-8e81144-2 selbst kaputt).
        _ausgabe(f'Ablage gestoert: {exc}', fehler=True)
        return _eigener_fehler(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _ausgabe(f'Ablage gestoert: {type(exc).__name__}: {exc}', fehler=True)
        if isinstance(exc, _ZustandKaputt):
            # Beispiel 11: nie stillschweigend neu anlegen; der Weg steht in der Doku.
            # Nur bei kaputter zustand.json: der Hinweis fuehrt zum Wegraeumen, bei
            # gesunder Ablage entstuende eine Doppelbelegung.
            _ausgabe(ABLAGE_HINWEIS.format(ordner=ordner()), fehler=True)
        try:
            root = ordner()
            if (getattr(args, 'befehl', None) in ('laufen', 'nachsehen', 'abbrechen')
                    and not (root / 'zustand.json').exists()):
                # E9 Runde 3 cr-10: ohne Zustand gibt es nichts zu zaehlen; ein
                # fehler.jsonl allein machte die Ablage fuer alle Sitzungen unbenutzbar
                # (gleiches Muster wie auswerten aus E8).
                _ausgabe('Ablagefehler nicht gezaehlt: noch keine Ablage (kein Zustand)',
                         fehler=True)
            else:
                with FileLock(str(root / 'kurz.lock')):
                    _log(root, 'fehler.jsonl', {'zeit': _zeit(), 'ereignis': 'ablage-fehler',
                                              'typ': type(exc).__name__})
        except OSError:
            _ausgabe('Ablagefehler NICHT gezaehlt: Fehlerprotokoll unlesbar', fehler=True)
        return _eigener_fehler(args)
    except KeyboardInterrupt:
        # Cr-58ca36d6d069-ae5c26a-2: Warteplatz bleibt der Sitzung und kann ihr
        # automatisch zugeteilt werden; kein stilles Zuteilen an beendete Aufrufe.
        # Cr-e58d21c31e09-8e81144-1: diesen Hinweis bekommt nur belegen, das
        # ueberhaupt einen Warteplatz halten kann; jeder andere Befehl meldet
        # neutral und empfiehlt kein "freigeben".
        if getattr(args, 'befehl', None) == 'belegen':
            stelle = getattr(args, 'stelle', None) or '<stelle>'
            eigene = _stand_nach_unterbrechung(args, halter) if halter else None
            if eigene and eigene['zustand'] == 'belegt':
                # E9 Punkt 13: belegt ist kein Warteplatz; kein Rat zum Freigeben.
                _ausgabe(f"Aufruf beendet; {stelle} ist von dieser Sitzung belegt "
                         f"(seit {eigene['seit']}, Paket {eigene['paket']}); Stand mit zeigen pruefen",
                         fehler=True)
            elif eigene == {}:
                _ausgabe('Aufruf beendet; kein eigener Eintrag; Stand mit zeigen pruefen', fehler=True)
            else:
                _ausgabe('Aufruf beendet; ' + _warteplatz_hinweis(stelle), fehler=True)
        else:
            _ausgabe('Aufruf beendet; Stand mit zeigen pruefen', fehler=True)
        return 2


if __name__ == '__main__':
    _exit(main())
