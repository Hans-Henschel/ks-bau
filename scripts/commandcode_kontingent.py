"""Command Code per pi /commandcode-quota lesen; nur Zahlen und Zeiten.

Der Befehl rundet: ab 99,5 Prozent gilt das Guthaben als voll (100).
Keine Login-Dateien, kein Cache; unbekannte Textzeilen werden verworfen.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import queue
import re
import subprocess
import threading
import time

import cli_adapter

# QUOTA_TIMEOUT_MS des Herstellers: 15 s Netz + 15 s pi-Startreserve.
# Ohne diese 30-s-Grenze koennte jede Modellwahl unbegrenzt haengen.
WARTEZEIT_S = 30
FEHLER = "Command Code nicht lesbar"
MONATE = dict(zip('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(), range(1, 13)))


def _reset(text, jetzt, *, dauer=None, unbenutzt=False):
    if text in (None, 'soon'):
        return jetzt + dauer if unbenutzt and dauer is not None else None
    tage = re.fullmatch(r'in (\d+) days?', text)
    if tage:
        return jetzt + timedelta(days=int(tage[1]) + 1)
    zeit = re.fullmatch(r'in (?:(\d+)h(?: )?)?(?:(\d+)m)?', text)
    if zeit and any(zeit.groups()):
        return jetzt + timedelta(hours=int(zeit[1] or 0), minutes=int(zeit[2] or 0))
    return None


def _zeile(fenster, prozent, jetzt, reset):
    return dict(anbieter='Command Code', fenster=fenster,
                prozent=100 if prozent is not None and prozent >= 99.5 else prozent,
                stand=jetzt.isoformat(), reset=None if reset is None else reset.isoformat())


def _parse(text, jetzt):
    monat, wochen, kurz = None, [], []
    reset = None
    fehlend = set()
    credits = usage = False
    bereich = None
    for zeile in text.splitlines():
        if zeile == 'Credits':
            bereich = 'credits'
            credits = True
        elif zeile in ('Usage', 'Usage (billing period)'):
            bereich = 'usage'
            usage = True
        elif zeile == 'Account':
            bereich = 'account'
        elif zeile == 'Usage windows:':
            bereich = 'windows'
        if zeile.startswith('Unavailable: '):
            fehlend.update(zeile.removeprefix('Unavailable: ').split(', '))
        p = re.fullmatch(r'  (\d+(?:\.\d+)?)% used', zeile)
        if p and bereich == 'credits':
            monat = float(p[1])
        erneuert = re.fullmatch(r'Plan: .* · renews ([A-Z][a-z]{2}) (\d{1,2}) \((?:\d+d|today)\)', zeile)
        if erneuert and erneuert[1] in MONATE:
            tag = datetime(jetzt.year, MONATE[erneuert[1]], int(erneuert[2]), tzinfo=timezone.utc)
            if tag.date() < jetzt.date():
                tag = tag.replace(year=tag.year + 1)
            reset = tag + timedelta(days=1) - timedelta(microseconds=1)
        w = re.fullmatch(r'  (5-hour|Weekly): (\d+(?:\.\d+)?) / \d+(?:\.\d+)? credits \((\d+(?:\.\d+)?)% used\)(?: \(resets ([^()]*)\))?', zeile)
        if w and bereich == 'windows':
            kurzzeit = w[1] == '5-hour'
            dauer = timedelta(hours=5) if kurzzeit else timedelta(days=7)
            r = _reset(w[4], jetzt, dauer=dauer, unbenutzt=float(w[2]) == 0)
            z = _zeile('5 Stunden' if kurzzeit else 'Woche', float(w[3]), jetzt, r)
            (kurz if kurzzeit else wochen).append(z)
    if not credits or not usage or fehlend.intersection({'credits', 'usage'}):
        monat = None
    if 'credits' in fehlend:
        wochen, kurz = [], []
    zeilen = [_zeile('Monat', monat, jetzt, reset)] + wochen
    gelesen = any(z['prozent'] is not None for z in zeilen + kurz)
    return dict(anbieter=zeilen, kurze_fenster=kurz, hinweis='' if gelesen else FEHLER)


def _rpc():
    anfang = time.monotonic()
    exe = cli_adapter._resolve_bin('pi')
    if not exe:
        raise OSError()
    argv = list(exe) if isinstance(exe, (tuple, list)) else [exe]
    argv += ['--mode', 'rpc', '--no-session', '--no-context-files', '--no-extensions',
             '--no-mcp', '--extension', cli_adapter.PI_COMMANDCODE_ERWEITERUNG]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
                            start_new_session=os.name != 'nt')
    ereignisse = queue.Queue()
    def pump():
        try:
            for zeile in proc.stdout:
                ereignisse.put(zeile)
        except Exception:  # Dekodier-/Rohrfehler nie als Thread-Traceback ausgeben.
            pass
        finally:
            ereignisse.put(None)
    worker = threading.Thread(target=pump, daemon=True)
    try:
        worker.start()
        proc.stdin.write(json.dumps(dict(id='q', type='prompt', message='/commandcode-quota')) + '\n')
        proc.stdin.flush()
        while True:
            rest = WARTEZEIT_S - (time.monotonic() - anfang)
            if rest <= 0:
                raise TimeoutError()
            zeile = ereignisse.get(timeout=rest)
            if zeile is None:
                raise OSError()
            try:
                event = json.loads(zeile)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get('type') == 'extension_ui_request' and event.get('method') == 'notify':
                if event.get('notifyType') in ('error', 'warning'):
                    raise OSError()
                if event.get('notifyType') == 'info' and isinstance(event.get('message'), str):
                    return event['message']
    finally:
        cli_adapter._kill_tree(proc)
        worker.join()
        proc.stdin.close()
        proc.stdout.close()


def lesen(jetzt=None):
    try:
        text = _rpc()
        jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt.astimezone(timezone.utc)
        return _parse(text, jetzt)
    except Exception:  # Systemgrenze: niemals Rohtext/Exception weitergeben.
        jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt.astimezone(timezone.utc)
        return dict(anbieter=[_zeile('Monat', None, jetzt, None)], kurze_fenster=[], hinweis=FEHLER)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    stand = lesen()
    if args.json:
        print(json.dumps(stand, ensure_ascii=True))
    else:
        for z in stand['anbieter'] + stand['kurze_fenster']:
            print('{fenster}: {prozent}; Stand {stand}; Reset {reset}'.format(**z))
        if stand['hinweis']:
            print(stand['hinweis'])
    return int(bool(stand['hinweis']))


if __name__ == '__main__':
    raise SystemExit(main())
