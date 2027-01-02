#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Neutrale Single-Source für BENUTZER-/PROFIL-abhängige Pfade (SYS-NEUTRAL-01 / W-NEU-1b).

Zweck: KS lief bisher an mehreren Stellen mit **fest auf `C:/Users/<Name>` verdrahteten**
Profil-Pfaden. Für einen anderen Benutzer (der neutrale „Bau-User" aus 1b, oder Codex/
OpenCode/Antigravity als eigener OS-User) zeigen diese Pfade ins Leere — teils **still**
(„0 gefunden" + Erfolg). Dieses Modul liefert EINE profil-relative Auflösung mit optionalem
`KS_*`-ENV-Override, sodass jedes CLI denselben neutralen Weg nutzt.

ABGRENZUNG: NICHT zu verwechseln mit `scripts/doc_paths.py` (das ist die Allowlist der
Doc-Viewer-WURZELN für board_server/board_render). Dieses Modul hier betrifft die
`~`-/`%USERPROFILE%`-abhängigen Harness-Pfade (`.claude/…`, Codex-State) sowie den
Repo-Ort der Claude-Skills (`claude_skill_root`).

ZIRKEL-FREI: hängt NUR an stdlib (os). Jeder Konsument importiert `ks_paths`, nie umgekehrt.
"""
from __future__ import annotations

import os


def user_home_fs() -> str:
    """`~`/`%USERPROFILE%` als forward-slash-Pfad (KS normalisiert Pfade auf `/`)."""
    return os.path.expanduser("~").replace("\\", "/")


def _env_or(env_name: str, default: str) -> str:
    """ENV-Override (falls gesetzt + nicht-leer), sonst Default. Beide forward-slash."""
    v = os.environ.get(env_name)
    return v.replace("\\", "/") if v else default


# --------------------------------------------------------------------------- #
# Profil-relative Pfade (jede mit KS_*-ENV-Override; Default = benutzerlokal)  #
# --------------------------------------------------------------------------- #

def claude_projects_dir() -> str:
    """Wurzel der Claude-Session-JSONL (Token-/Kosten-Telemetrie). Reihenfolge:
    1. KS_CLAUDE_PROJECTS_DIR (Override, wenn gesetzt + nicht leer)
    2. `$CLAUDE_CONFIG_DIR/projects` (Claudes eigene Konfig-Variable, wenn gesetzt + nicht leer;
       z. B. Aufgaben mit eigenem Konfig-Ordner)
    3. `<HOME der Umgebung>/.claude/projects` (Standard, unverändert)
    Kein stiller Fallback: Existiert der gewählte Ordner nicht, meldet der Konsument das."""
    ks = os.environ.get("KS_CLAUDE_PROJECTS_DIR")
    if ks:
        return ks.replace("\\", "/")
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    if cfg:
        return cfg.replace("\\", "/").rstrip("/") + "/projects"
    return f"{user_home_fs()}/.claude/projects"


def codex_inline_state_dir() -> str:
    """`~/.claude/plugins/data/codex-inline/state` — Codex-inline Job-State (Zombie-Reap).
    Override: KS_CODEX_INLINE_STATE_DIR."""
    return _env_or("KS_CODEX_INLINE_STATE_DIR",
                   f"{user_home_fs()}/.claude/plugins/data/codex-inline/state")


def claude_skill_root() -> str:
    """Repo-`.claude/skills` — Ort der Claude-Projekt-Skills (in Git, kommt mit jedem
    Ticket-Ordner mit). Abgeleitet vom Ort dieses Moduls (`scripts/` → Repo-Stamm).
    Override: KS_CLAUDE_SKILL_ROOT."""
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return _env_or(
        "KS_CLAUDE_SKILL_ROOT",
        os.path.join(repo_root, ".claude", "skills").replace("\\", "/"),
    )


def langfuse_sicherung_ablage() -> str:
    """Ablage der Langfuse-Sicherungsstände (forward-slash).
    Wert: fest `G:/Sicherungen/langfuse`. Quelle: Hans' Ziel G: (Ticket #4402; vorher Laufwerk der Werkstatt,
    Hans-Entscheid 2026-12-10, #3698 -- das verschob die Stände still auf D:, als die Werkstatt dorthin zog).
    Konsequenz: ist G: im Lauf nicht erreichbar, meldet `sicherung.ps1` das laut (Exit 1, Log "FEHLER").
    Override: KS_LANGFUSE_ABLAGE."""
    override = os.environ.get("KS_LANGFUSE_ABLAGE")
    if override:
        return override.replace("\\", "/")
    return "G:/Sicherungen/langfuse"


def disziplin_live_hook() -> str:
    """`~/.claude/disziplin_hook_ks.sh` — der aktive Disziplin-Reminder-Hook (Claude-Harness).
    Override: KS_DISZIPLIN_HOOK. (Fehlt er, ist das laut Konsument nur ein sichtbarer Skip.)"""
    return _env_or("KS_DISZIPLIN_HOOK", f"{user_home_fs()}/.claude/disziplin_hook_ks.sh")
