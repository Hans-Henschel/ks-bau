#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-5 - geteilter V4A-Patch-Parser (reine Struktur-Uebersetzung).

Herausgeloest aus codex_gate_adapter.py (Fix-Runde nach Codex-Gegencheck 2026-07-20): sowohl
Codex' `apply_patch`-Tool ALS AUCH OpenCodes `apply_patch`-Tool senden denselben V4A-Patch-Text
(verifiziert gegen den echten OpenCode-Quellcode `packages/core/src/patch.ts` - identische
Marker-Zeilen `*** Begin Patch` / `*** Update File:` / `*** Add File:` / `*** Delete File:` /
`*** End Patch`, Hunk-Praefixe ` `/`-`/`+`, optionale `@@`-Sprungmarken). Ein Parser fuer beide
Adapter statt einer zweiten, fast identischen Kopie (Ein-Werkzeug-Prinzip) - reine
STRUKTUR-Uebersetzung Patch-Text -> (kind, path, body_lines) je Datei-Sektion; das inhaltliche
Urteil faellt ausserhalb dieses Moduls (dieses Modul enthaelt KEIN Cut-/Header-Urteil; der frueher
zustaendige Persona-Kern ist mit W-SPERRABRISS-E3B1 entfernt).

EXPORTIERT:
  split_patch_sections(patch_text) -> [(kind, path, body_lines), ...]
  split_move_targets(patch_text) -> [(source_path, move_target), ...]  (`*** Move to:` je Update-Sektion)
  reconstruct_add(body_lines) -> str | None
  apply_update_hunks(body_lines, prior_text) -> str | None
"""
import re

_FILE_HDR = re.compile(
    r"^\*\*\*\s+(Update File|Add File|Delete File):\s*(.+?)\s*$")
_END_MARKERS = ("*** End Patch", "*** Update File:", "*** Add File:",
                 "*** Delete File:", "*** Begin Patch")


def split_patch_sections(patch_text):
    """Patch-Dokument in (kind, path, body_lines) je Datei-Sektion zerlegen."""
    if not isinstance(patch_text, str) or not patch_text.strip():
        return []
    lines = patch_text.splitlines()
    sections = []
    i, n = 0, len(lines)
    while i < n:
        mt = _FILE_HDR.match(lines[i])
        if not mt:
            i += 1
            continue
        kind, path = mt.group(1), mt.group(2)
        i += 1
        body = []
        while i < n and not lines[i].startswith(_END_MARKERS):
            body.append(lines[i])
            i += 1
        sections.append((kind, path, body))
    return sections


_MOVE_HDR = re.compile(r"^\*\*\*\s+Move to:\s*(.+?)\s*$")


def split_move_targets(patch_text):
    """`*** Move to: <ziel>`-Zeilen (Umbenennen/Verschieben) als (Quelle, Ziel) liefern.
    Ein Move-Ziel ist ein eigenes Schreib-Ziel und muss wie ein Add File geprueft werden.
    Aendert split_patch_sections bewusst nicht (andere Aufrufer unveraendert)."""
    if not isinstance(patch_text, str) or not patch_text.strip():
        return []
    out = []
    src = None
    for ln in patch_text.splitlines():
        mt = _FILE_HDR.match(ln)
        if mt:
            src = mt.group(2) if mt.group(1) == "Update File" else None
            continue
        mm = _MOVE_HDR.match(ln)
        if mm and src is not None:
            out.append((src, mm.group(1)))
            src = None
    return out


def reconstruct_add(body_lines):
    """Add File: Volltext = alle '+'-Zeilen (Praefix entfernt). Leerer Body -> leere Datei (gueltig)."""
    out = []
    for ln in body_lines:
        if ln.startswith("+"):
            out.append(ln[1:])
        elif ln.startswith("@@"):
            continue
        elif ln.strip() == "":
            continue
        else:
            return None  # unerwartetes Praefix in einer Add-Sektion -> nicht sicher ableitbar
    return "\n".join(out) + ("\n" if out else "")


def apply_update_hunks(body_lines, prior_text):
    """Update File-Hunks sequentiell auf prior_text anwenden. None = nicht eindeutig ableitbar."""
    if prior_text is None:
        return None
    hunks = []
    cur = []
    for ln in body_lines:
        if ln.startswith("@@"):
            if cur:
                hunks.append(cur)
            cur = []
            continue
        cur.append(ln)
    if cur:
        hunks.append(cur)
    if not hunks:
        return prior_text  # kein Hunk-Inhalt (leerer Patch-Body) -> unveraendert

    text = prior_text
    for hunk in hunks:
        old_parts, new_parts = [], []
        for ln in hunk:
            if ln.startswith(" "):
                old_parts.append(ln[1:])
                new_parts.append(ln[1:])
            elif ln.startswith("-"):
                old_parts.append(ln[1:])
            elif ln.startswith("+"):
                new_parts.append(ln[1:])
            elif ln.strip() == "":
                old_parts.append("")
                new_parts.append("")
            else:
                return None  # unbekanntes Praefix -> nicht sicher ableitbar
        old_snippet = "\n".join(old_parts)
        new_snippet = "\n".join(new_parts)
        if old_snippet == "":
            return None  # leerer Anker -> nicht eindeutig verankerbar
        if text.count(old_snippet) != 1:
            return None  # kein oder mehrdeutiger Treffer -> nicht sicher ableitbar (fail-closed)
        text = text.replace(old_snippet, new_snippet, 1)
    return text
