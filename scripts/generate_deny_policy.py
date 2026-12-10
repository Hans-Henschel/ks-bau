#!/usr/bin/env python3
"""W-NEU-PERM-PROJ (SYS-NEUTRAL-01): Generator/Checker fuer die neutrale Deny-Policy-Quelle.

scripts/hooks/deny_policy.json ist die einzige Wahrheits-Quelle fuer Secret-/
Mainfolder-/Persona-Schutzmuster (siehe checks/secret.py, das dieselbe Datei
laedt). Dieses Skript projiziert sie in .claude/settings.json
(permissions.deny) und opencode.json (permission.read/bash/edit) -- beide
Dateien werden ab jetzt NICHT mehr von Hand gepflegt, sondern generiert.

--check (Default): vergleicht den generierten Soll-Zustand gegen den IST-Zustand
beider Dateien. Exit 0 = synchron, Exit 1 = Drift (Meldung auf stderr).
Claude-`permissions.deny` ist eine reine Deny-Liste ohne Allow/Ask-Gegenstueck
-> Vergleich als Menge (Reihenfolge irrelevant). OpenCode-`permission.{read,
bash,edit}` dagegen wertet Regeln DER REIHE NACH aus (letzte passende Regel
gewinnt, offizielle Doku https://opencode.ai/docs/permissions/) -> ein
reihenfolge-blinder Vergleich wuerde einen gefaehrlichen Fund verpassen (z.B.
"*": "allow" ans Ende verschoben haebelt alle Deny-Regeln davor aus, meldet
sich aber inhaltlich als "gleiche Menge"). Codex-Gegencheck W-NEU-PERM-PROJ
Blockfund 1 -- deshalb REIHENFOLGE-SENSITIVER Vergleich fuer OpenCode.
--write: schreibt jede Datei fuer sich atomar (Temp-Datei + os.replace im
selben Ordner) -- nur die verwalteten Schluessel; alles andere (hooks,
plugins, tools, instructions, ...) bleibt unangetastet. Die zwei Writes
(Claude, dann OpenCode) sind KEINE gemeinsame Transaktion -- ein Absturz
zwischen beiden hinterlaesst hoechstens eine bereits aktualisierte Datei;
der naechste --check (auch via integrity_check.py) macht das sofort sichtbar.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = REPO_ROOT / "scripts" / "hooks" / "deny_policy.json"
CLAUDE_SETTINGS_PATH = REPO_ROOT / ".claude" / "settings.json"
OPENCODE_CONFIG_PATH = REPO_ROOT / "opencode.json"


def load_policy() -> dict:
    return json.loads(POLICY_PATH.read_text(encoding="utf-8"))


def build_claude_deny(policy: dict) -> list[str]:
    out: list[str] = []
    for res in policy["resources"]:
        out.extend(res.get("claude_deny", []))
    return out


def build_opencode_permission(policy: dict) -> dict:
    read: dict[str, str] = {"*": "allow"}
    bash_by_cmd: dict[str, list[str]] = {}
    edit: dict[str, str] = {"*": "allow"}
    for res in policy["resources"]:
        for pat in res.get("opencode_read_deny", []):
            read[pat] = "deny"
        for pat in res.get("opencode_read_allow", []):
            read[pat] = "allow"
        for pat in res.get("opencode_bash_deny", []):
            bash_by_cmd.setdefault(pat.split(" ", 1)[0], []).append(pat)
        for pat in res.get("opencode_edit_deny", []):
            edit[pat] = "deny"
        for pat in res.get("opencode_edit_ask", []):
            edit[pat] = "ask"
        for pat in res.get("opencode_edit_allow", []):
            edit[pat] = "allow"
    bash: dict[str, str] = {"*": "allow"}
    for cmd in bash_by_cmd.keys():
        for pat in bash_by_cmd.get(cmd, []):
            bash[pat] = "deny"
    return {"read": read, "bash": bash, "edit": edit}


def _struct_eq(a: dict, b: dict) -> bool:
    """Inhaltsgleich, Reihenfolge irrelevant (fuer Claudes reine Deny-Liste ok)."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _ordered_eq(a: dict, b: dict) -> bool:
    """Inhalt UND Einfuegereihenfolge identisch -- fuer OpenCodes Regel-Praezedenz Pflicht."""
    return list(a.items()) == list(b.items())


def check(policy: dict) -> list[str]:
    """Liste von Drift-Meldungen; leer = synchron."""
    problems: list[str] = []

    claude_soll = build_claude_deny(policy)
    claude_data = json.loads(CLAUDE_SETTINGS_PATH.read_text(encoding="utf-8"))
    claude_ist = claude_data.get("permissions", {}).get("deny", [])
    if sorted(claude_ist) != sorted(claude_soll):
        problems.append(
            ".claude/settings.json: permissions.deny weicht von deny_policy.json ab "
            f"(Soll {len(claude_soll)} Eintraege, Ist {len(claude_ist)})."
        )

    oc_soll = build_opencode_permission(policy)
    oc_data = json.loads(OPENCODE_CONFIG_PATH.read_text(encoding="utf-8"))
    oc_ist = oc_data.get("permission", {})
    for key in ("read", "bash", "edit"):
        ist = oc_ist.get(key, {})
        soll = oc_soll[key]
        if _ordered_eq(ist, soll):
            continue
        if _struct_eq(ist, soll):
            problems.append(
                f"opencode.json: permission.{key} hat dieselben Eintraege wie deny_policy.json, "
                "aber in ANDERER REIHENFOLGE -- OpenCode wertet Regeln der Reihe nach aus "
                "(letzte passende gewinnt), eine Umordnung kann Schutz aufheben."
            )
        else:
            problems.append(f"opencode.json: permission.{key} weicht von deny_policy.json ab.")

    return problems


def _atomic_write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def write(policy: dict) -> None:
    claude_data = json.loads(CLAUDE_SETTINGS_PATH.read_text(encoding="utf-8"))
    claude_data.setdefault("permissions", {})["deny"] = build_claude_deny(policy)
    _atomic_write_json(CLAUDE_SETTINGS_PATH, claude_data)

    oc_data = json.loads(OPENCODE_CONFIG_PATH.read_text(encoding="utf-8"))
    oc_data.setdefault("permission", {}).update(build_opencode_permission(policy))
    _atomic_write_json(OPENCODE_CONFIG_PATH, oc_data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true",
                         help="Schreibt beide Zieldateien (Default: nur pruefen, keine Aenderung).")
    args = parser.parse_args()

    policy = load_policy()

    if args.write:
        write(policy)
        problems = check(policy)
        if problems:
            print("FEHLER: nach --write besteht weiterhin Drift (Bug im Generator):", file=sys.stderr)
            for p in problems:
                print(f"  - {p}", file=sys.stderr)
            return 1
        print("OK -- .claude/settings.json + opencode.json aus deny_policy.json geschrieben.")
        return 0

    problems = check(policy)
    if problems:
        print("DRIFT gegen scripts/hooks/deny_policy.json:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        print("-> Nicht blind --write ausfuehren: --write ersetzt die permission-Schluessel "
              "vollstaendig und entfernt dabei Hand-Zusatzzeilen in opencode.json / "
              ".claude/settings.json. Zuerst die Quelle scripts/hooks/deny_policy.json um die "
              "fehlenden Eintraege erweitern (SSOT), dann erst --write.", file=sys.stderr)
        return 1
    print("OK -- .claude/settings.json + opencode.json synchron mit deny_policy.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
