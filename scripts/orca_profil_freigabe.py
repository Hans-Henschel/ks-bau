"""Orca-Profil-Schalter anzeigen, mit Sicherung freigeben oder zuruecksetzen."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import flags_verborgen  # noqa: E402  (Fenster-Verbot)

SCHALTER = (
    'workspaceBoardAvailable', 'worktreeCardStyleInSettings',
    'floatingWorkspaceInSettings', 'nativeChatMarkNewMessages',
    'nativeChatQueueFollowUps', 'nativeChatComposerDetails',
    'orcaChatHistoryNoticeEligible',
)
DASHBOARD = 'experimentalAgentDashboardEverEnabled'


def orca_laeuft():
    """Prueffehler sind Fehler, niemals eine Freigabe zum Schreiben."""
    if os.name == 'nt':
        ergebnis = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Orca.exe', '/NH', '/FO', 'CSV'],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL, check=True,
                                  creationflags=flags_verborgen())
        return any(zeile.lower().startswith('"orca.exe",') for zeile in ergebnis.stdout.splitlines())
    for name in ('orca', 'Orca'):
        ergebnis = subprocess.run(['pgrep', '-x', name], capture_output=True,
                                  text=True, stdin=subprocess.DEVNULL,
                                  creationflags=flags_verborgen())
        if ergebnis.returncode == 0:
            return True
        if ergebnis.returncode != 1:
            raise RuntimeError('Prozesspruefung fehlgeschlagen: pgrep Exit ' + str(ergebnis.returncode))
    return False


def oeffnen(pfad, modus):
    return sqlite3.connect(pfad.resolve().as_uri() + '?mode=' + modus, uri=True)


def settings(con):
    zeile = con.execute("SELECT payload FROM profile_state_documents WHERE domain='settings'").fetchone()
    if zeile is None:
        raise ValueError('settings-Zeile fehlt')
    payload = json.loads(zeile[0])
    if not isinstance(payload, dict):
        raise ValueError('settings-Payload ist kein JSON-Objekt')
    return payload


def meta_revision(con):
    zeile = con.execute("SELECT value FROM profile_state_meta WHERE key='revision'").fetchone()
    if zeile is None:
        raise ValueError('profile_state_meta.revision fehlt; nichts geaendert')
    try:
        return int(str(zeile[0]))
    except ValueError:
        raise ValueError('profile_state_meta.revision ist keine Ganzzahl; nichts geaendert') from None


def anzeigen(pfad, payload):
    print(pfad)
    for schalter in (*SCHALTER, DASHBOARD):
        wert = payload.get(schalter)
        if schalter not in payload:
            text = 'fehlt (gilt als an bei altem Profil)'
        elif wert is True:
            text = 'an'
        elif wert is False:
            text = 'aus'
        else:
            raise ValueError('Schalter hat keinen Boolean-Wert: ' + schalter)
        print(f'{schalter}: {text}')


def profile(db):
    if db:
        return [Path(db)]
    appdata = os.environ.get('APPDATA')
    if not appdata:
        raise ValueError('APPDATA ist nicht gesetzt; bitte --db angeben')
    return sorted((Path(appdata) / 'orca' / 'profiles').glob('*/profile-state.db'))


def sicherung_anlegen(con, pfad):
    ziel = Path(str(pfad) + '.sicherung-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    with ziel.open('xb'):
        pass
    with sqlite3.connect(ziel) as backup:
        con.backup(backup)
    print('Sicherung:', ziel)


def main(argv=None, app_laeuft=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='befehl', required=True)
    zeigen = subs.add_parser('zeigen', help='Schalter nur lesend anzeigen')
    zeigen.add_argument('--db')
    setzen = subs.add_parser('setzen', help='Schalter mit Sicherung einschalten')
    setzen.add_argument('--db')
    setzen.add_argument('--mit-dashboard', action='store_true')
    zurueck = subs.add_parser('zurueck', help='Sicherung wiederherstellen')
    zurueck.add_argument('--db')
    zurueck.add_argument('--sicherung', required=True)
    args = parser.parse_args(argv)
    try:
        pfade = profile(args.db)
        if not pfade:
            raise ValueError('Keine Profil-Datenbank gefunden; bitte --db angeben')
        if args.befehl != 'zeigen' and len(pfade) != 1:
            print('Mehrere Profile gefunden; bitte --db angeben:', file=sys.stderr)
            for pfad in pfade:
                print(pfad, file=sys.stderr)
            return 2
        if args.befehl != 'zeigen' and (app_laeuft or orca_laeuft)():
            print('Orca laeuft; bitte die App vor dem Schreiben schliessen.', file=sys.stderr)
            return 3
        if args.befehl == 'zeigen':
            for pfad in pfade:
                with oeffnen(pfad, 'ro') as con:
                    anzeigen(pfad, settings(con))
        elif args.befehl == 'setzen':
            pfad = pfade[0]
            schalter = (*SCHALTER, DASHBOARD) if args.mit_dashboard else SCHALTER
            with oeffnen(pfad, 'rw') as con:
                daten = settings(con)
                if all(daten.get(k) is True for k in schalter):
                    print('Alle gewaehlten Schalter sind schon an.')
                    return 0
                meta_revision(con)
                sicherung_anlegen(con, pfad)
                con.execute('BEGIN IMMEDIATE')
                daten = settings(con)
                for key in schalter:
                    daten[key] = True
                payload = json.dumps(daten, separators=(',', ':'), ensure_ascii=False)
                digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
                con.execute("UPDATE profile_state_documents SET payload=?, content_hash=?, revision=revision+1, updated_at=? WHERE domain='settings'",
                            (payload, digest, time.time_ns() // 1_000_000))
                con.execute("UPDATE profile_state_meta SET value=? WHERE key='revision'",
                            (str(meta_revision(con) + 1),))
                con.commit()
                anzeigen(pfad, settings(con))
        else:
            pfad = pfade[0]
            quelle = Path(args.sicherung)
            if quelle.resolve() == pfad.resolve():
                raise ValueError('Sicherung und Ziel sind dieselbe Datei')
            with oeffnen(quelle, 'ro') as backup, oeffnen(pfad, 'rw') as ziel:
                # Nur die Sicherung pruefen: das Ziel darf beschaedigt sein.
                settings(backup)
                backup.backup(ziel)
                anzeigen(pfad, settings(ziel))
        return 0
    except (OSError, sqlite3.Error, ValueError, TypeError, subprocess.SubprocessError, RuntimeError) as exc:
        print('Fehler: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
