#!/usr/bin/env python3
"""W11.3.2: fail-open Transport zum gemeinsamen Marken-Kern (kein Versand)."""
import json
import os
import sys
from pathlib import Path

import absender_vormerker as kern

# Form ausschliesslich aus der kanonischen Funktion, kein zweites Markenformat.
_MARKEN_ANFANG = kern.absender_vormerkung.sitzungsmarke('x').split(' x', 1)[0].lstrip('\n')


def _git_gemeinsam(cwd):
    """Git-Ablage aus .git/commondir lesen, ohne drei git-Kindprozesse.

    Nur lokale normale Repos/Worktrees; unlesbare/fehlende Zuordnung laesst
    unveraendert durch. Kein Vertrauen in einen blossen Ordnernamen.
    """
    cwd = Path(cwd).resolve()
    for basis in (cwd, *cwd.parents):
        git = basis / '.git'
        if git.is_file():
            zeile = git.read_text(encoding='utf-8').strip()
            if not zeile.startswith('gitdir: '):
                return None
            git = (basis / zeile[len('gitdir: '):]).resolve()
        if git.is_dir():
            common = git / 'commondir'
            return ((git / common.read_text(encoding='utf-8').strip()).resolve()
                    if common.is_file() else git.resolve())
    return None


def _bau_system(cwd):
    eigen = _git_gemeinsam(Path(__file__).resolve().parents[2])
    return eigen is not None and _git_gemeinsam(cwd) == eigen


def main(argv=None):
    """Codex-Hook-JSON lesen; nur bei Aenderung die werkzeugspezifische Antwort."""
    try:
        args = sys.argv[1:] if argv is None else argv
        bau_system = args[-1:] == ['--bau-system']
        if bau_system:
            args = args[:-1]
        if len(args) != 2 or args[0] != '--werkzeug' or args[1] not in (
                'codex', 'opencode', 'pi'):
            raise ValueError('ungueltiges Werkzeug')
        werkzeug = args[1]
        daten = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        tool = daten['tool_name']
        eingabe = daten['tool_input']
        befehl = eingabe['command']
        cwd = daten['cwd']
        if not isinstance(tool, str) or not isinstance(befehl, str) or not isinstance(cwd, str):
            raise TypeError('ungueltige Felder')
        if bau_system and not _bau_system(cwd):
            return 0
        shell = daten.get('shell')
        if shell is not None and shell not in ('powershell', 'bash'):
            raise ValueError('ungueltige Shell')
        powershell = shell == 'powershell' if shell is not None else werkzeug == 'codex'
        sitzung = (daten['sitzung'] if 'sitzung' in daten else
                   os.environ.get(kern.absender_vormerkung.SESSION_ENV))
        if sitzung is not None and not kern.absender_vormerkung.sitzungsmarke(sitzung):
            kern._fehler('sitzungskennung_unlesbar')
            return 0
        # Der bestehende Claude-Kern markiert nicht idempotent. Nur der neue
        # Transport schuetzt bereits markierte Texte, ohne Claude zu aendern.
        if any(_MARKEN_ANFANG in text for _, text in kern.kommentare(befehl, cwd)):
            return 0
        neu = kern.marke_befehl(befehl, cwd, sitzung, powershell=powershell, werkzeug=werkzeug)
        if neu != befehl:
            ausgabe = ({'hookSpecificOutput': {
                'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                'updatedInput': {**eingabe, 'command': neu}}}
                if werkzeug == 'codex' else {'command': neu})
            sys.stdout.buffer.write(json.dumps(ausgabe, ensure_ascii=False).encode('utf-8'))
    except Exception:  # noqa: BLE001 - ausdrueckliche fail-open Systemgrenze
        # Unvertrauenswuerdiges stdin/Prozessgrenze: feste Meldung, nie Inhalte.
        kern._fehler()
    return 0


if __name__ == '__main__':
    sys.exit(main())
