#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-5 - Codex PreToolUse-Gate-Adapter (duenne Uebersetzungsschicht).

Ruft AUSSCHLIESSLICH bestehende Pruef-Kerne auf (kein eigenes Ziel-Muster hier):
  - checks.git_verwerfen.verwerfen_grund                     -> Verlust ungesicherter Arbeit
    (lazy bei git+Verb; eigener Ausfall laeuft laut per additionalContext durch)
  - checks.mainfolder.pruefe_edit / pruefe_shell              -> Hauptordner-Schreib-Sperre
    (beide Stufen: Hauptordner-Riegel + fremde Set-Arbeitskopie; SYS-SPERRABRISS-01 E4)
  - checks.git_stash.uses_git_stash                           -> Stash-Riegel am Shell-Kanal
    (SYS-OPENHANDS-01 E7.12a: Paritaet zum Claude-Hook stash_block.py und zum
    OpenCode-Adapter, gleicher Grund-Text; der Stash-Stapel ist repo-weit geteilt)
  - checks.prozess_ende.beendet_nach_namen                    -> direkte Namens-Beendigung
    (Lade-/Prueffehler lassen durch, wie beim OpenCode-Adapter)
Der Geheimnis-Lese-/Such-Riegel (checks.secret.evaluate, Bash) ist entfernt (W-SPERRABRISS-E1A,
Hans-Entscheid 2026-10-24: Suchen sind frei).
Der Persona-Schutz (checks.persona + Shell-Scan auf prompts/*.md) ist entfernt
(W-SPERRABRISS-E3A1, Hans-Massstab 2026-10-23: mechanische Sperre ohne Nutzen).

STDIN-PAYLOAD-FORMAT (verifiziert 2026-07-19 per WebFetch developers.openai.com/codex/hooks,
redirectet auf learn.chatgpt.com/docs/hooks - Zitat-Felder unten woertlich uebernommen):
  session_id, turn_id, tool_name ("Bash" | "apply_patch" | MCP-Pfad), tool_use_id,
  tool_input (JSON; Bash/apply_patch -> "command"-Feld bei Bash bzw. das Patch-Dokument bei
  apply_patch), cwd, hook_event_name ("PreToolUse"), permission_mode.
Codex spiegelt damit fast 1:1 das Claude-PreToolUse-JSON (tool_name/tool_input/cwd) - dieselben
Feldnamen, praktischer Nebenbefund der Verifikation (keine eigene Neu-Erfindung noetig).

FIX 2026-07-20 (Codex-Gegencheck-Fund #2, Hans-verifiziert): der zuvor gesuchte Feld-Katalog
("input"/"patch"/"diff"/"content") enthielt NICHT das tatsaechliche Feld. Re-verifiziert per
WebFetch learn.chatgpt.com/docs/hooks (2026-07-20) - woertliches Zitat: "Bash and apply_patch use
tool_input.command" / "For Bash commands and apply_patch, updatedInput must include a string
command field." Codex liefert das Patch-Dokument bei apply_patch also GENAUSO wie den Shell-Befehl
bei Bash im Feld "command" (kein separates "patch"/"diff"-Feld). "command" steht deshalb ZUERST in
der Such-Liste unten; die alten Kandidaten bleiben als reiner Vorwaerts-Kompatibilitaets-Fallback
stehen (schadet nicht, falls ein kuenftiges Codex-Release zusaetzliche Feldnamen einfuehrt), sind
aber NICHT die dokumentierte Quelle.

INTERZEPTIERTE TOOLS lt. derselben Quelle: Bash, apply_patch (Matcher-Aliase "Edit"/"Write" in
der hooks.PreToolUse-Matcher-Konfiguration), MCP-Tools, lokale Funktions-Tools. NICHT
interzeptiert: gehostete Tools wie WebSearch, sowie (Referenz CLI-Landkarte
SYS-NEUTRAL-01) "komplexe Shell-Ketten .. nur die simplen".

APPLY_PATCH-ZIELE: Codex' apply_patch nutzt das V4A-Patch-Format (`*** Begin Patch` /
  `*** Update File: <pfad>` / `*** Add File: <pfad>` / `*** Delete File: <pfad>` /
  `*** End Patch`, optional `*** Move to: <pfad>`). Der geteilte Parser (_v4a_patch.py) liefert
  die Datei-Pfade je Sektion plus Move-Ziele; jeder davon geht an checks.mainfolder.pruefe_edit.
  Patch-Text nicht extrahierbar oder Parser nicht ladbar -> fail-closed BLOCK (Ziel unbestimmbar).

EXIT-KONVENTION (gemessen, Codex 0.144.1 Windows; die fruehere Doku-Lesart "exit 2 = Deny" ist
fuer diese Version WIDERLEGT): Allow = exit 0, stdout ohne Orts-/Ausfall-Hinweis leer. W-F (#5431,
Messung 2026-12-27 mit 0.179.0): erlaubendes PreToolUse kann hookSpecificOutput mit
hookEventName und additionalContext liefern, ohne permissionDecision. Deny = exit 0 + stdout genau
`{"decision":"block","reason":...}`. Exit 2, stderr-Text und die Mischform mit `hookSpecificOutput`
werden nicht durchgesetzt (Aufruf laeuft durch). Beleg: plan/_runtime/R6_REST3_messungen.md
(Abschnitt "CW-Praxistest 2026-10-16", M1/Weg c). Das Claude-Verhalten (Exit 2) ist davon unberuehrt.
"""
import json
import os
import sys
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

try:
    from checks import mainfolder as _mainfolder
except Exception:
    _mainfolder = None

# Stash-Riegel-Kern (dieselbe Erkennung wie Claude stash_block.py und der OpenCode-Adapter).
# fail-open, solange der Kern nicht ladbar ist (Verfuegbarkeit > Haerte, wie die Geschwister).
try:
    from checks.git_stash import uses_git_stash as _uses_git_stash
except Exception:
    _uses_git_stash = None

try:
    from checks.prozess_ende import beendet_nach_namen as _beendet_nach_namen
except Exception:
    _beendet_nach_namen = None  # fail-open wie die Stash-Pruefung

# Geteilter V4A-Patch-Parser (scripts/hooks/_v4a_patch.py) - dieselbe Struktur-Uebersetzung wird
# jetzt auch vom OpenCode-Adapter gebraucht (dessen apply_patch-Tool sendet denselben V4A-Text,
# WebFetch-verifiziert gegen packages/core/src/patch.ts). EIN Parser statt zweier Kopien.
try:
    from _v4a_patch import (split_patch_sections as _split_patch_sections,
                             split_move_targets as _split_move_targets)
except Exception:
    _split_move_targets = None
    _split_patch_sections = None


def _emit_block(reason):
    # Gemessen (Codex 0.144.1, Windows, plan/_runtime/R6_REST3_messungen.md "CW-Praxistest"): nur
    # reines {"decision":"block","reason":...} mit Exit 0 wirkt. Mischform mit hookSpecificOutput
    # ohne Reason, Exit 2 und stderr-Text gelten als ungueltiges Hook-Ergebnis (Failed -> Aufruf
    # laeuft durch). Darum genau dieses eine JSON auf stdout, Exit 0, nichts auf stderr.
    try:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))
    except Exception:
        pass
    return 0


def _patch_ziele(tool_input):
    """Schreib-Ziele eines apply_patch-Aufrufs (Sektions-Pfade + Move-Ziele). Returns
    (paths, reason) - reason (str) = fail-closed-Block, dann paths None."""
    if _split_patch_sections is None or _split_move_targets is None:
        return None, ("V4A-Patch-Parser (_v4a_patch) nicht ladbar -> apply_patch im Zweifel "
                      "blockiert (fail-closed).")
    patch_text = None
    if isinstance(tool_input, dict):
        # "command" ZUERST: das ist das dokumentierte Feld (WebFetch learn.chatgpt.com/docs/hooks,
        # 2026-07-20 - "Bash and apply_patch use tool_input.command"). Die uebrigen Kandidaten sind
        # reiner Vorwaerts-Kompatibilitaets-Fallback, keine belegte Quelle.
        for key in ("command", "input", "patch", "diff", "content"):
            v = tool_input.get(key)
            if isinstance(v, str) and v.strip():
                patch_text = v
                break
    if patch_text is None:
        # FIX 2026-07-20 (GLM-5.2-Gegencheck M1): tool_name == "apply_patch" ist bereits erkannt,
        # aber kein bekanntes Feld (command/input/patch/diff/content) liefert Text (Schema-Drift,
        # z.B. Codex aendert kuenftig das Feld). Silent-ALLOW ist hier gefaehrlicher als ein False-
        # Positive-Block: das Tool steht fest, nur das Ziel ist unbestimmbar - genau der Fall, in
        # dem ein Schreib-Zugriff auf eine Hauptordner-Datei sonst lautlos durchginge.
        return None, ("apply_patch: Patch-Inhalt nicht extrahierbar, Ziel koennte Hauptordner-"
                      "Datei sein -> fail-closed.")
    paths = [p for _k, p, _b in _split_patch_sections(patch_text)]
    paths += [t for _s, t in _split_move_targets(patch_text)]   # Move-Ziele sind Schreib-Ziele
    return paths, None


def _check_apply_patch_mainfolder(paths, cwd):
    if _mainfolder is None:
        return None
    for path in paths:
        urteil = _mainfolder.pruefe_edit(path, cwd)
        if urteil.blockiert:
            return "%s (%s)" % (urteil.grund, path)
    return None


def _check_bash(tool_input, cwd=None, hinweise=None):
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str) or not command:
        return None
    # Hauptordner am Shell-Kanal: derselbe Pruef-Kern wie der Claude-Hook (pruefe_shell),
    # kein zweiter Scanner (SYS-SPERRABRISS-01 E4). fail-open (Zusatzgurt).
    if _mainfolder is not None:
        try:
            urteil = _mainfolder.pruefe_shell(command, cwd)
            if urteil.blockiert:
                return urteil.grund
        except Exception:
            pass
    # SYS-OPENHANDS-01 E7.12a: git-stash-Paritaet zu Claude (stash_block.py) und OpenCode.
    # uses_git_stash(command) ist eine reine Text-Pruefung ohne Datei-Ziel-Praedikat.
    if _uses_git_stash is not None:
        try:
            if _uses_git_stash(command):
                return ("Shell-Befehl wuerde eine Git-Stash-Operation ausfuehren (push/save/pop/"
                        "apply/drop/clear/branch/create/store/export/import o.ae.) -> blockiert. "
                        "Kein git stash in keiner Form (Hans-Direktive, checks/git_stash.py).")
        except Exception:
            pass  # fail-open pro Scanner: ein Crash blockt nicht die Session
    if _beendet_nach_namen is not None:
        try:
            grund = _beendet_nach_namen(command)
            if grund:
                return grund
        except Exception:
            pass  # fail-open wie Stash: nur positiv erkannte Treffer blockieren
    lower = command.lower()
    if "git" in lower and any(verb in lower for verb in (
        "reset", "clean", "checkout", "switch", "restore", "worktree",
    )):
        try:
            from checks.git_verwerfen import verwerfen_grund
            return verwerfen_grund(command, cwd,
                                   "powershell" if sys.platform == "win32" else "bash")
        except Exception:  # noqa: BLE001 - Zusatzkern: fail-open, aber nie still.
            text = ("Verwerfen-Pruefung ausgefallen: Verlust ungesicherter Arbeit blieb "
                    "ungeprueft, Aktion laeuft durch. Waechter reparieren.")
            if hinweise is not None:
                hinweise.append(text)
            else:
                sys.stderr.write(text + "\n")
    return None


# 5 s; Quelle: W-F-Brief / ks_gate.js (5000 ms). Folge: nur schon fertige Texte bei Ablauf,
# das bereits gefaellte Gate-Urteil bleibt bestehen. Daemon wartet beim Prozessende nicht.
ORTE_SEKUNDEN = 5
# OpenCode: 5000 ms aussen minus Python-Start/Import und Ausgabe (S1 #5431).
# 3 s innen: bereits fertige Texte verlassen den Prozess vor dessen Abschuss.
ORTE_DIREKT_SEKUNDEN = 3


def _orte_aufrufe(payload, shell=None):
    """Nur Uebersetzung; EIN V4A-Parser auch fuer den OpenCode-Hinweis."""
    tool = payload.get("tool_name")
    args = payload.get("tool_input")
    if not isinstance(args, dict):
        return []
    if tool == "apply_patch":
        text = next((args[k] for k in ("command", "input", "patch", "diff", "content")
                     if isinstance(args.get(k), str) and args[k].strip()), "")
        paths = [p for kind, p, _ in _split_patch_sections(text) if kind != "Delete File"]
        paths += [ziel for _, ziel in _split_move_targets(text)]
        return [("Write", {"file_path": p}) for p in dict.fromkeys(paths)]
    if tool == "Bash":
        # Codex meldet Bash, fuehrt unter Windows aber pwsh aus (Abnahme #5431).
        # Der Direktstart fuer OpenCode bekommt dessen bereits ermittelte Shell.
        tool = shell or ("PowerShell" if sys.platform == "win32" else "Bash")
    if tool in ("Bash", "PowerShell", "Write", "Edit", "MultiEdit"):
        return [(tool, args)]
    return []


def _orte_hinweis(payload, shell=None, sekunden=None):
    """Getrennter fail-open-Teil; auch Import, SystemExit und falsche Formen sind still.

    Im Gate-Prozess, aber mit begrenztem Warten. Ein defekter haengender Kern darf
    dessen Erlauben nicht aufhalten; fertige Teiltexte bleiben bei Ablauf erhalten.
    Spaete Ergebnisse und weitere Dateien nach Ablauf werden nicht mehr angenommen.
    """
    sekunden = ORTE_SEKUNDEN if sekunden is None else sekunden
    texte = []
    schloss = threading.Lock()
    beendet = threading.Event()

    def pruefen():
        try:
            from checks.orte_hinweis import hinweis
            for tool, args in _orte_aufrufe(payload, shell=shell):
                if beendet.is_set():
                    break
                text = hinweis(tool, args, payload.get("cwd"),
                               session_id=payload.get("session_id"),
                               agent_id=payload.get("agent_id"))
                with schloss:
                    if beendet.is_set():
                        break
                    if isinstance(text, str) and text.strip() and text not in texte:
                        texte.append(text)
        except BaseException:
            pass

    try:
        # Lesen/Suchen starten weder Thread noch Pruefung.
        if payload.get("tool_name") not in ("Bash", "PowerShell", "Write", "Edit", "MultiEdit", "apply_patch"):
            return None
        lauf = threading.Thread(target=pruefen, daemon=True)
        lauf.start()
        lauf.join(sekunden)
        with schloss:
            beendet.set()
            abgelaufen = lauf.is_alive()
            if not texte and not (abgelaufen and payload.get("tool_name") == "apply_patch"):
                return None
            text = "\n".join(texte)
            if abgelaufen:
                meldung = ("Orts-Pruefung nach %s s unvollstaendig; nur bereits gefundene "
                           "Hinweise ausgegeben." % sekunden)
                text = text + "\n" + meldung if text else meldung
            return text
    except BaseException:
        return None


def _emit_orte(payload, hinweise=()):
    try:
        ort = _orte_hinweis(payload)
        text = "\n".join([*hinweise, *([ort] if ort else [])])
        if text:
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=True))
    except BaseException:
        pass
    return 0


def main():
    try:
        # Hook-JSON ist UTF-8; sys.stdin.read() nutzt unter Windows cp1252 und verfaelscht Nicht-ASCII (#2477). Bytes selbst dekodieren.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0  # fail-open: kein lesbares Payload

    tool_name = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or None

    if tool_name == "apply_patch":
        try:
            paths, reason = _patch_ziele(tool_input)
        except Exception:
            return _emit_block("apply_patch-Struktur intern nicht zerlegbar -> blockiert "
                                "(fail-closed).")
        if reason:
            return _emit_block(reason)
        try:
            reason = _check_apply_patch_mainfolder(paths, cwd)
        except Exception:
            reason = None  # fail-open (Zusatzgurt)
        if reason:
            return _emit_block(reason)
        return _emit_orte(payload)

    if tool_name == "Bash":
        hinweise = []
        try:
            reason = _check_bash(tool_input, cwd, hinweise)
        except Exception:
            reason = None
        if reason:
            return _emit_block(reason)
        return _emit_orte(payload, hinweise)

    return 0  # MCP/andere Tools -> ausserhalb des Pflichtumfangs, durchlassen


def _orte_direkt():
    """OpenCode: reiner Text, keine Gate-Ausfuehrung und kein zweiter JS-Patch-Parser."""
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        # OpenCode hat die Shell am Start ermittelt: Bash bleibt auch auf Windows Bash.
        shell = payload.get("tool_name")
        text = _orte_hinweis(payload, shell=shell if shell in ("Bash", "PowerShell") else None,
                             sekunden=ORTE_DIREKT_SEKUNDEN)
        if text:
            sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    except BaseException:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(_orte_direkt() if sys.argv[1:] == ["--orte-hinweis"] else main())
