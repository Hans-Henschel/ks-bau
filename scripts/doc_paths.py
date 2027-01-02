#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Geteilte Doc-Pfad-Sicherheit (SYS-STATUS-001 / W-UI3.4).

Single-Source der Allowlist-Wurzeln + der Pfad-Validierung für den Doc-Viewer.
board_server (Live-/doc-Endpunkt) UND board_render (Welle-Karten-Reiter) nutzen
diese Funktionen, damit es genau EINE Definition der erlaubten Wurzeln gibt
(kein Zweit-Code, kein Drift).

ZIRKEL-FREI: dieses Modul importiert WEDER board_server NOCH board_render. Es
hängt nur an stdlib + der ENV `KS_MAIN_ROOT` (= dem Hauptordner-Stand, den
board_render:47 verdrahtet). Beide Konsumenten importieren doc_paths, nie umgekehrt.

SICHERHEIT (Codex-Auflage, identisch zu board_server._inside_allowed_roots):
- Wurzeln EINMAL per realpath normalisiert (kollabiert ../, Symlinks).
- Containment per `os.path.commonpath` auf normcase-Pfaden (NICHT startswith);
  ValueError (Laufwerk-Mismatch auf Windows) = nicht erlaubt.
- normcase ZWINGEND behalten (case-insensitive FS auf Windows).
- nur .md/.svg, NUL/leer raus, realpath, isfile.
"""
import os

# Hauptordner-Single-Source — EXAKT wie board_render:47 (NICHT der Repo-Root des
# aufrufenden Worktrees!). Über dieselbe ENV gespeist → garantierte Parität.
import sys  # noqa: E402
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wurzeln as _wurzeln  # noqa: E402 (W-BAUSYS-UMZUG-A: Ort aus der einen Quelle (Register-Zeile rolle=bau_system))
MAIN_ROOT = os.environ.get("KS_MAIN_ROOT", _wurzeln.DEFAULT_MAIN_ROOT)

# Feste Allowlist-Wurzeln, EINMAL per realpath normalisiert — IDENTISCH (gleiche
# Reihenfolge + Definition) zu board_server._DOC_ALLOWED_ROOTS. Nur unter diesen
# Wurzeln darf ein Doc-Reiter / der /doc-Endpunkt lesen.
ALLOWED_ROOTS = tuple(
    os.path.realpath(os.path.join(MAIN_ROOT, *parts))
    for parts in (
        ("docs", "vorhaben"),  # `plan/` ist abgeschafft (E5e): einzige Doc-Wurzel
    )
)

# Erlaubte Endungen (auf realpath, lowercased geprüft).
ALLOWED_EXT = (".md", ".svg")


def inside_allowed_roots(cand):
    """True, wenn `cand` (absoluter Pfad) unter MINDESTENS einer Allowlist-Wurzel
    liegt — Containment per commonpath auf normcase-Pfaden (nicht startswith;
    ValueError bei Laufwerk-Mismatch = nicht erlaubt).
    """
    cand_nc = os.path.normcase(cand)
    for root in ALLOWED_ROOTS:
        root_nc = os.path.normcase(root)
        try:
            if os.path.commonpath([root_nc, cand_nc]) == root_nc:
                return True
        except ValueError:
            # verschiedene Laufwerke (Windows) → commonpath wirft → nicht erlaubt.
            continue
    return False


def to_allowed_doc_rel(path):
    """Beliebiger (absoluter ODER MAIN_ROOT-relativer) Pfad → forward-slash-rel
    zu MAIN_ROOT, NUR wenn er eine real existierende erlaubte .md/.svg-Datei unter
    einer Allowlist-Wurzel ist. Sonst None.

    os.path.join(MAIN_ROOT, path) ergibt bei absolutem `path` den `path` selbst →
    absolute claimed_plan_docs funktionieren ebenso wie schon-relative.
    Schritte exakt wie _doc_resolve: NUL/leer → realpath(join) → Containment →
    Endung → isfile.
    """
    if not path or "\x00" in path:
        return None
    cand = os.path.realpath(os.path.join(MAIN_ROOT, path))
    if not inside_allowed_roots(cand):
        return None
    if os.path.splitext(cand)[1].lower() not in ALLOWED_EXT:
        return None
    if not os.path.isfile(cand):
        return None
    return os.path.relpath(cand, MAIN_ROOT).replace("\\", "/")
