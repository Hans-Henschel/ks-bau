#!/usr/bin/env python3
"""W11.3.2: fail-open Transport zum gemeinsamen Marken-Kern (kein Versand)."""
import json
import os
import sys
from pathlib import Path

import absender_vormerker as kern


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


def _absolut(wert):
    """Nur eine absolute Orts-Angabe zaehlt; leer oder relativ hinge am Arbeitsordner."""
    wert = (wert or '').strip()
    return wert if wert and Path(wert).is_absolute() else None


def _haupt_neben_klon(repo):
    """`<X>`, wenn `repo` unter `<X>.fremd/ks-bau/_haupt` liegt und `<X>` ein Repo ist; sonst None.
    Ist `<X>` `Bau_System`, genuegt auch die umbenannte Grundkopie `kalter-stern/_haupt` daneben."""
    teile = tuple(t.casefold() for t in repo.parts[-3:])
    if len(teile) != 3 or teile[1:] != ('ks-bau', '_haupt') or not teile[0].endswith('.fremd'):
        return None
    ablage = repo.parents[1]
    name = ablage.name[:-len('.fremd')]
    if not name:
        return None
    haupt = ablage.with_name(name)
    klone = [haupt]
    if name.casefold() == 'bau_system':
        klone.append(haupt.with_name('kalter-stern') / '_haupt')
    return haupt if any((k / '.git').exists() for k in klone) else None


def _steht(pfad):
    try:
        os.lstat(pfad)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def _grundkopie(alt, neu):
    """Wie `wurzeln.grundkopie_ort`: `neu` nur, wenn dort ein Klon steht (`.git`) und bei `alt` keiner."""
    try:
        return neu if _steht(neu / '.git') and not _steht(alt / '.git') else alt
    except OSError:
        return alt


def _gleicher_ort(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _ort_aus_lage(repo):
    """`<Ort>`, wenn `repo` die Grundkopie `<Ort>/Bau_System`, `<Ort>/ks-bau/_haupt` oder
    `<Ort>/kalter-stern/_haupt` ist (die letzten beiden nicht unter `*.fremd`); sonst None."""
    if repo.name.casefold() == 'bau_system':
        return repo.parent
    if tuple(t.casefold() for t in repo.parts[-2:]) not in (('ks-bau', '_haupt'), ('kalter-stern', '_haupt')):
        return None
    ort = repo.parents[1]
    return None if ort.name.casefold().endswith('.fremd') else ort


def _system_wurzeln():
    """Hauptordner und Werkzeug-Klon wie in `wurzeln.systemorte()`, ohne dessen git-Aufruf.
    Ohne `KS_SYSTEM_ORT` gilt die Lage der eigenen Grundkopie als Ort."""
    angabe = _absolut(os.environ.get('KS_SYSTEM_ORT'))
    ort = Path(angabe) if angabe else None
    if ort is None:
        gemeinsam = _git_gemeinsam(Path(__file__).resolve().parents[2])
        if gemeinsam is None:
            return ()
        vermerk = gemeinsam / 'ks_hauptordner'
        vermerkt = _absolut(vermerk.read_text(encoding='utf-8')) if vermerk.is_file() else None
        basis = Path(vermerkt) if vermerkt else gemeinsam.parent
        basis = vorgabe = _haupt_neben_klon(basis) or basis
        ort = _ort_aus_lage(basis)
    if ort:
        basis = ort / 'Bau_System'
        vorgabe = _grundkopie(basis, ort / 'kalter-stern' / '_haupt')
    haupt = (_absolut(os.environ.get('KS_MAIN_ROOT'))
             or _absolut(os.environ.get('MAIN_ROOT')) or vorgabe)
    abgeleitet = str(basis) + '.fremd'
    fremd = _absolut(os.environ.get('KS_FREMD_ABLAGE')) or abgeleitet
    klon = Path(fremd) / 'ks-bau' / '_haupt'
    # Neuer Ort nur mit bekanntem Ort und nur zur abgeleiteten Ablage (wie `wurzeln.code_grundkopie`).
    if ort and _gleicher_ort(fremd, abgeleitet):
        klon = _grundkopie(klon, ort / 'ks-bau' / '_haupt')
    return Path(haupt), klon


def _bau_system(cwd):
    """Dieselben Repos wie `_erlaubte_git_verzeichnisse()` im Codex-Einstieg: eigenes Repo,
    Hauptordner und Werkzeug-Klon (nur echte Repo-Wurzeln), je mit allen Arbeitsordnern."""
    ziel = _git_gemeinsam(cwd)
    if ziel is None:
        return False
    if ziel == _git_gemeinsam(Path(__file__).resolve().parents[2]):
        return True
    return any(_git_gemeinsam(ort) == ziel
               for ort in _system_wurzeln() if (ort / '.git').exists())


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
        neu = kern.marke_befehl(befehl, cwd, sitzung, powershell=powershell, werkzeug=werkzeug,
                                repo_erlaubt=_bau_system if bau_system else None)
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
