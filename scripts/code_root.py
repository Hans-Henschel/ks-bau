#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Neutrale Single-Source für die REPO-WURZEL einer aufrufenden CODE-Datei
(SYS-SUITE-PFADLECK / PL-1a).

Zweck: Mehrere Workflow-Skripte schoben beim Start den geteilten Hauptordner
(System-Ort der App) vorn in `sys.path` und luden ihre Nachbar-Module (`utils`,
`ideen_lookup`, `fahrplan_lookup`, `bauplan_lookup`) damit aus einem FREMDEN
Worktree. Ein Set testete so nie den Code, den es gerade selbst geändert hatte.
Dieses Modul liefert EINE Auflösung: die Repo-Wurzel der *aufrufenden Datei*.

WARUM `__file__`-verankert (Henne-Ei-Vermeidung): die Wurzel wird ausschliesslich
aus dem eigenen Ort der aufrufenden Datei abgeleitet — nie aus `sys.path`, CWD,
ENV oder einer `MAIN_ROOT`-Konstante. Sonst hinge die Reparatur an genau dem
Mechanismus, den sie repariert. `code_root.py` wohnt deshalb in `scripts/`, neben
den aufrufenden Dateien, und wird über deren `os.path.dirname(__file__)` gefunden
— ohne Suchpfad-Trick.

WAS SICH NICHT ÄNDERT: nur der CODE-Ladeort. Die DATEN-Pfade (Sperrtafel,
Fahrplan, Erledigt-Archiv) stehen als Konstanten in den Modulen selbst
(`MAIN_ROOT`/`DEFAULT_MAIN_ROOT`) und bleiben unverändert auf dem Hauptordner.

ABGRENZUNG:
  * `scripts/ks_paths.py`  — BENUTZER-/PROFIL-abhängige Pfade (`~/.claude/…`,
                             Plugin-Skills, Codex-State). Nicht dieses Thema.
  * `scripts/doc_paths.py` — Allowlist der Doc-Viewer-WURZELN (board_server/
                             board_render). Nicht dieses Thema.
  * dieses Modul           — die REPO-Wurzel der aufrufenden Code-Datei.

ZIRKEL-FREI: hängt NUR an stdlib (`os`). Jeder Konsument importiert `code_root`,
nie umgekehrt.
"""
from __future__ import annotations

import os

# Marker-Verzeichnisse: ein Verzeichnis ist genau dann KS-Repo-Wurzel, wenn es
# BEIDE trägt. `scripts/` allein reicht nicht (das haben fremde Repos auch),
# `agents/` allein ebensowenig.
_MARKER_DIRS = ("scripts", "agents")


def repo_root(start_file: str) -> str:
    """Repo-Wurzel der Datei `start_file` — übergib immer `__file__`.

    Sucht ab dem Verzeichnis von `start_file` AUFWÄRTS das erste Verzeichnis,
    das SOWOHL `scripts/` ALS AUCH `agents/` als Unterverzeichnis enthält.

    Rückgabe: forward-slash-normalisierter Pfad (KS-Konvention),
    z.B. ein Arbeitsordner unter dem Arbeitsordner-Dach.

    KEIN FALLBACK: wird keine Wurzel gefunden, fliegt `RuntimeError` mit dem
    Startpfad und allen abgesuchten Verzeichnissen. Laut scheitern schlägt still
    falsch laden — ein geratener Root lädt fremden Code und fälscht jeden Test.
    """
    current = os.path.dirname(os.path.abspath(start_file))
    abgesucht: list[str] = []
    while True:
        abgesucht.append(current.replace("\\", "/"))
        if all(os.path.isdir(os.path.join(current, m)) for m in _MARKER_DIRS):
            return current.replace("\\", "/")
        parent = os.path.dirname(current)
        if parent == current:      # Laufwerks-/Dateisystem-Wurzel erreicht
            marker = ", ".join(f"{m}/" for m in _MARKER_DIRS)
            raise RuntimeError(
                f"code_root.repo_root: keine KS-Repo-Wurzel über "
                f"{start_file!r} gefunden (Marker: {marker}). "
                f"Abgesucht: {abgesucht}"
            )
        current = parent
