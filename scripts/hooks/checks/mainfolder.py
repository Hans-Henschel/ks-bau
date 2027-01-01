#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-2 - Hauptordner- und Papier-Schreibschutz (kontext-explizit).

Herausgelöst aus mainfolder_protect_block.py. KERN-REGEL 1:1: ein Schreib-Ziel ist "Hauptordner",
wenn der aufgelöste Pfad ein Verzeichnis-Segment EXAKT '01_Agent' ODER 'Bau_System' (Bau-System-`main`;
case-insensitiv) hat. `Bau_System.worktrees` (Ticket-Ordner) ist ein ANDERES Segment -> NICHT betroffen.
Neben diesen Segmenten sind auch die direkten Segmentpaare aus `GRUNDKOPIE_PAARE` (Grundkopien) gesperrt.
(Container ≠ main bleibt Regel für jeden Standort.)
Verschachtelte Ticket-Ordner (Orca nestWorkspaces, #3202): `<X>.worktrees/<Repo>/<nr>` - ein Hauptordner-Segment
direkt hinter einem `*.worktrees`-Segment ist der Repo-Behälter und zählt NICHT als Hauptordner.

WAS SICH GEGENÜBER FRÜHER ÄNDERT (nur die base-HERKUNFT, nicht das Ergebnis): der Kern rät NICHT
mehr über `os.getcwd()`/`os.environ CLAUDE_PROJECT_DIR`. Der Basis-Pfad für relative Ziele wird als
`base`-Argument HEREINGEREICHT. Grund (Design §1/§7): ein Aufrufer mit ANDEREM cwd als der
Claude-Hook bekäme bei einem getcwd im Kern ein anderes Verdikt (false-neg/pos).
Kontext-explizit -> derselbe Kern, dasselbe Verdikt überall.
Die base-Präzedenz `tool_input.cwd -> CLAUDE_PROJECT_DIR -> getcwd` ist Sache des ADAPTERS
(mainfolder_protect_block.main()); jeder Abnehmer reicht seinen eigenen Basis-Pfad herein.

EIN PRUEF-KERN, ZWEI EINSTIEGE (SYS-SPERRABRISS-01 E4, 2026-10-23): `pruefe_edit(pfad, base)` und
`pruefe_shell(befehl, base)` sind seit dieser Welle die EINZIGEN Pruef-Einstiege des Hauptordners;
alle Kanaele rufen sie (Claude Edit|Write|MultiEdit + Bash|PowerShell, OpenCode-, Codex- und
pi-Adapter). Nach dem Hauptordner-Riegel folgt der Papier-Schreibschutz aus KS_NUR_LESEN_ORDNER.
Die frueheren Set-Teile (zweite Stufe, Tabelle,
Freigabe-Datei) sind mit W-ABBAU-11 entfallen. Die Kanäle liefern nur noch ihre Nutzlast und ihre
Fehler-Politik (`pruefe_edit`/`pruefe_shell` werfen bei einem echten Eigenfehler NICHT still:
sie geben ein Urteil zurueck; ein Aufrufer, der einen Ausfall anders behandeln will, faengt die
Exception selbst).
Die Bedeutung von is_main_path/is_main_target ist dabei NICHT gedreht: sie bleiben das reine
Ziel-Praedikat der Stufe 1 (auch fuer scripts/build.py:134 und scripts/bench_live_record.py:69,
die nur diese Funktionen nutzen).

`realpath` best-effort bleibt erhalten (K2=a, Verhalten 1:1 für absolute + base-versorgte Pfade:
Symlink/Junction-Auflösung). NUR der degenerierte Fall "relativ OHNE base" verzichtet bewusst auf
realpath (das würde intern doch getcwd ziehen) und normpatht roh - Adapter MÜSSEN base liefern.
"""
import importlib
import os
import re
import posixpath
import sys
from typing import NamedTuple

MAIN_SEGMENT = "01_agent"  # case-insensitiv; der nackte main-Worktree-Ordnername (Bau-System, ALT)
BAU_SYSTEM_MAIN_SEGMENT = "bau_system"  # Bau-System-main am NEUEN Ort (W-BAUSYS-UMZUG-A, H1)
# W-BAUSYS-UMZUG-A (Hans-Entscheid H1, 2026-10-01): FESTE Namensliste alt + neu, bewusst NICHT
# aus dem Register gelesen — der Sicherheits-Kern schliesst so vor, waehrend und nach dem Umzug,
# auch wenn die Tabelle unlesbar ist. Dass jeder Register-main_root hier steht, prueft
# tests/test_namensliste_register_konsistenz.py (ein vergessener Standort faellt im Test auf).
MAIN_SEGMENTE = (MAIN_SEGMENT, BAU_SYSTEM_MAIN_SEGMENT)
# B′6 E14: Quelle der ks-bau-Ticket-Baeume, deshalb wie der bisherige Hauptordner geschuetzt.
# B′8.1: kalter-stern/_haupt ist die kuenftige Grundkopie (Umbenennung B′8.2b) und vorab geschuetzt.
GRUNDKOPIE_PAARE = (("ks-bau", "_haupt"), ("kalter-stern", "_haupt"))


def is_main_path(path):
    """True, wenn 'path' ein Verzeichnis-Segment EXAKT '01_Agent', 'Bau_System' hat (Liste MAIN_SEGMENTE) (case-insensitiv). Segment-basiert (keine FS-Aufloesung) - fuer roh-Argumente (Shell-Kanal) +
    als Kern der aufgeloesten Pruefung. `Bau_System.worktrees` -> Segment
    'bau_system.worktrees' != 'bau_system' -> False. Ein Segment direkt hinter einem Segment, das auf
    '.worktrees' endet, zaehlt nicht (Orca nestWorkspaces: `<X>.worktrees/<Repo>/<nr>`, #3202).
    Zusaetzlich schuetzt GRUNDKOPIE_PAARE die Grundkopien von ks-bau und kalter-stern:
    direkte Segmentpaare, roh und normiert, damit auch Umwege gesperrt bleiben."""
    if not path:
        return False
    norm = str(path).replace("\\", "/")
    for form in (norm, posixpath.normpath(norm)):
        teile = [p.casefold() for p in form.split("/") if p]
        if any(paar in GRUNDKOPIE_PAARE for paar in zip(teile, teile[1:])):
            return True
    segs = [p.lower() for p in norm.split("/") if p and p not in (".", "..")]
    if not any(seg in MAIN_SEGMENTE for seg in segs):
        return False
    # Orca nestWorkspaces (#3202): Ticket-Ordner liegen verschachtelt unter `<X>.worktrees/<Repo>/<nr>`.
    # Ein Hauptordner-Segment direkt hinter einem `*.worktrees`-Segment ist der Repo-Behaelter, kein main -
    # aber NUR nach lexikalischer Normalisierung (`..` aufgeloest) und wenn dann kein `..` bleibt und
    # JEDES verbliebene Hauptordner-Segment so ausgenommen ist. Sonst gilt unveraendert das Altverhalten (True).
    nsegs = [p for p in posixpath.normpath(norm).split("/") if p and p != "."]
    if any(p == ".." for p in nsegs):
        return True
    nsegs = [p.lower() for p in nsegs]
    treffer = [i for i, seg in enumerate(nsegs) if seg in MAIN_SEGMENTE]
    return not (treffer and all(i and nsegs[i - 1].endswith(".worktrees") for i in treffer))


def _resolve(file_path, base):
    """Relativen file_path gegen den EXPLIZITEN base aufloesen (kein getcwd/environ im Kern).
    Absolute Pfade unveraendert. realpath best-effort (Symlink/Junction), sonst normpath."""
    if os.path.isabs(file_path):
        p = file_path
    elif base:
        p = os.path.join(base, file_path)
    else:
        # relativ OHNE base: der Kern raet NICHT ueber getcwd/environ (Adapter-Aufgabe). Kein
        # realpath (das zoege intern getcwd) -> roh normpathen, vollstaendig kontext-frei.
        return os.path.normpath(file_path)
    try:
        return os.path.realpath(p)
    except OSError:
        return os.path.normpath(p)


def is_main_target(file_path, base=None):
    """True, wenn der (gegen base) aufgeloeste Schreib-Pfad in den Hauptordner-Worktree zeigt.
    base = expliziter Basis-Pfad fuer relative file_path (Adapter reicht cwd/env/root herein);
    fuer absolute file_path ohne Bedeutung."""
    if not file_path:
        return False
    return is_main_path(_resolve(file_path, base))


# ---------------------------------------------------------------------------
# Die zwei Pruef-Einstiege (SYS-SPERRABRISS-01 E4).
#
# Rueckgabe ist ein PruefUrteil statt eines nackten Tupels, weil jeder Kanal seine Meldung selbst baut.
# ---------------------------------------------------------------------------
HAUPTORDNER_GRUND = (
    "Ziel liegt im Hauptordner eines Projekts -> BLOCKIERT. Der Hauptordner wird NIE mit der Hand "
    "editiert; arbeite im Ticket-Ordner (<Hauptordner>.worktrees/<nr>) und lande per "
    "ticket_sitzung.py landen <nr>. (P0 AGENTS.md.)")

SHELL_GRUND = (
    "Shell-Befehl wuerde direkt in den Hauptordner eines Projekts schreiben/loeschen/anlegen -> "
    "BLOCKIERT. Der Hauptordner wird NIE mit der Hand editiert; arbeite im Ticket-Ordner "
    "(<Hauptordner>.worktrees/<nr>) und lande per ticket_sitzung.py landen <nr>. "
    "(git-Transport ist ausgenommen.)")


class PruefUrteil(NamedTuple):
    blockiert: bool
    grund: str = None
    art: str = None           # "hauptordner" | "nur_lesen" | None


def _hooks_modul(name):
    """Ein Nachbarmodul aus scripts/hooks/ laden, ohne dass jeder Aufrufer den Pfad kennt.
    `checks/` liegt direkt darunter -> der Ordner ist aus __file__ ableitbar; `scripts/` kommt
    mit auf den Pfad, weil das Paket `hooks` an `scripts/` haengt."""
    hooks = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for ordner in (os.path.dirname(hooks), hooks):
        if ordner not in sys.path:
            sys.path.insert(0, ordner)
    return importlib.import_module(name)


NUR_LESEN_GRUND = "Ziel liegt im Papier-Ordner dieses Helfer-Laufs -> nur Lesen erlaubt."


def _nur_lesen_ziel(pfad, base):
    """Scanner gegen Versehen, keine Sandbox; Papier-Pfade wie Datei-Ziele aufloesen."""
    ordner = os.environ.get("KS_NUR_LESEN_ORDNER")
    if not ordner:
        return False
    formen = []
    for wert in (pfad, ordner):
        wert = str(wert).replace("\\", "/")
        if len(wert) >= 3 and wert[0] == "/" and wert[1].isalpha() and wert[2] == "/":
            wert = wert[1] + ":" + wert[2:]
        if os.name != "nt" and len(wert) > 1 and wert[1] == ":":
            wert = "/" + wert[0] + wert[2:]
        formen.append(_resolve(wert, base).replace("\\", "/").casefold().rstrip("/") + "/")
    return formen[0].startswith(formen[1])


def pruefe_edit(file_path, base=None):
    """Das Datei-Edit-Urteil: Hauptordner-Riegel (P0), dann Papier-Schreibschutz.

    `base` loest relative Ziele auf (Adapter-Aufgabe, Kern raet nicht ueber getcwd/environ).
    """
    if not file_path or not isinstance(file_path, str):
        return PruefUrteil(False)
    try:
        haupt = is_main_target(file_path, base)
    except Exception as exc:
        return PruefUrteil(
            True,
            "Hauptordner-Pruefung fuer %r ist fehlgeschlagen (%s: %s) -> BLOCKIERT. Ein "
            "unsicheres Urteil wird nicht still durchgelassen (W-BAUSYS-S2-3)."
            % (file_path, type(exc).__name__, exc),
            "hauptordner")
    if haupt:
        return PruefUrteil(True, HAUPTORDNER_GRUND, "hauptordner")
    if _nur_lesen_ziel(file_path, base):
        return PruefUrteil(True, NUR_LESEN_GRUND, "nur_lesen")
    return PruefUrteil(False)


_SCANNER = None


def _shell_scanner():
    """Der geteilte Shell-Schreib-Scanner mit dem Hauptordner-Zielpraedikat (ein Werkzeug:
    `_shell_write_scan.ShellWriteScan`, kein zweiter Scanner hier). Lazy, weil build.py und
    bench_live_record nur `is_main_target` brauchen."""
    global _SCANNER
    if _SCANNER is None:
        _SCANNER = _hooks_modul("_shell_write_scan").ShellWriteScan(
            is_file_target=is_main_path, is_path_target=is_main_path)
    return _SCANNER


def pruefe_shell(befehl, base=None):
    """Scanner gegen Versehen, keine Sandbox: Papier-Schutz nur fuer absolute Ziele.
    Relative Ziele nach cd/Arbeitsordner-Wechsel und Loeschen eines Elternordners erkennt er nicht.
    """
    if not isinstance(befehl, str) or not befehl.strip():
        return PruefUrteil(False)
    if _shell_scanner().writes(befehl):
        return PruefUrteil(True, SHELL_GRUND, "hauptordner")
    if os.environ.get("KS_NUR_LESEN_ORDNER"):
        ziel = lambda pfad: bool(re.match(r"^(?:[A-Za-z]:[\\/\\\\]|/)", str(pfad))) and _nur_lesen_ziel(pfad, base)
        scanner = _hooks_modul("_shell_write_scan").ShellWriteScan(
            is_file_target=ziel, is_path_target=ziel)
        if scanner.writes(befehl):
            return PruefUrteil(True, NUR_LESEN_GRUND, "nur_lesen")
    return PruefUrteil(False)
