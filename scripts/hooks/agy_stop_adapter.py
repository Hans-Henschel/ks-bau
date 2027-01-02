#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12d - Antigravity-Stop-Adapter (duenne Uebersetzung auf die Stop-Kerne).

Reihenfolge je Zug-Ende:
  1. nachzug.py --stop                    (Chef/Mini; Ticket stumm)
  2. selbstanklage_waechter.py            meldet nur (systemMessage + stderr), kein Anhalten
  3. nachzug.py --bericht                 Marke/Beleg/Versand blocken einmal; fehlende FERTIG-Zeilen melden nur
Schritt 2 und 3 laufen nur bei terminationReason NO_TOOL_CALL (oder leer/fehlend).

stdout: {"decision": "continue", "reason": "..."} haelt die Sitzung offen, sonst {"decision": ""}.
Immer Exit 0. Unter-Agent (`parentConversationId` gesetzt): {"decision": ""}.
Fremd-CLI-Kindlauf (`KS_SELBSTLAUF_STILL=1`, gesetzt in scripts/cli_adapter.py): sofort
{"decision": ""}, keiner der drei Schritte - Pruefer- und Bau-Laeufe bleiben unbeeinflusst.

Schleifenschutz je Waechter (wie ks_bericht.js in OpenCode und Pi): Antigravity meldet nur
`continuationActive`, nicht welcher Waechter geblockt hat. Ein Merker je Gespraech haelt das fest
und geht als `stop_hook_active` an den jeweiligen Kern. `continuationActive` falsch = neuer
Nutzer-Zug, Merker zurueck. Ist der Merker nicht lesbar, gelten beide Waechter als schon
geblockt; ist er nicht schreibbar, wird nicht geblockt (sonst Endlosschleife) - beides laut auf stderr.

Aeussere Grenze: 30 s in .agents/hooks.json (Quelle: Antigravity-Default, hooks.md:132-133;
5 s Reserve ueber den drei Unterlaeufen 5 + 10 + 10 s fuer Python-Start und Transkript).
Konsequenz: bei Ueberschreitung erlaubt agy den Stopp.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NACHZUG_SKRIPT = REPO_ROOT / "scripts" / "nachzug.py"
SELBSTANKLAGE_SKRIPT = REPO_ROOT / "scripts" / "hooks" / "selbstanklage_waechter.py"
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from start_hilfe import verborgen_kwargs  # noqa: E402

# Marke eines Fremd-CLI-Kindlaufs (Setzer: scripts/cli_adapter.py SELBSTLAUF_STILL_VAR).
STILL_ENV = "KS_SELBSTLAUF_STILL"
# Marke eines Antigravity-Pruefer-Laufs (gleiche Bedingung wie `PRUEFER_ENV` in agy_gate_adapter.py): nur
# dieser Anschluss gibt sie als Feld `agy_pruefer` an den Kern (#5594).
PRUEFER_ENV = "KS_AGY_PRUEFER"
# Test-Naht und Ablage des Merkers (ausserhalb des Repos).
STATE_DIR_ENV = "KS_AGY_STOP_STATE_DIR"
STATE_DIR_NAME = "ks_agy_stop"
# Wert 5 s; Quelle: Brief E7.12d. Konsequenz: ein langsames `git merge --ff-only` wird abgebrochen,
# der Ordner bleibt auf dem alten Stand (stderr nennt es).
STOP_SEKUNDEN = 5
# Wert 10 s; Quelle: .claude/settings.json (Stop-Eintrag Selbstanklage). Konsequenz: Waechter entfaellt.
SELBSTANKLAGE_SEKUNDEN = 10
# Wert 10 s; Quelle: .claude/settings.json (Stop-Eintrag --bericht). Konsequenz: Meldung entfaellt.
BERICHT_SEKUNDEN = 10
# Nur diese Abbruch-Gruende sind ein regulaeres Zug-Ende; Fehler, Abbruch durch den Nutzer,
# Grenzen und fremde Hooks tragen keinen Bericht.
REGULAERE_ENDEN = ("NO_TOOL_CALL", "", None)


def _log(text):
    """Eine ASCII-Zeile auf stderr; wirft nie (auch das Umwandeln ist gekapselt)."""
    try:
        zeile = str(text).replace("\n", " ").encode("ascii", "backslashreplace").decode("ascii")
        sys.stderr.write("[agy_stop_adapter] %s\n" % zeile)
    except Exception:
        pass


def _agent_cwd(payload):
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd
    pfade = payload.get("workspacePaths")
    if isinstance(pfade, list) and pfade and isinstance(pfade[0], str) and pfade[0]:
        return pfade[0]
    return os.getcwd()


def _lauf(skript, argv, daten, sekunden):
    """stdout (str) eines Kern-Laufs oder None bei Ausfall; stderr des Kindes wird durchgereicht."""
    name = " ".join([Path(skript).name, *argv])
    try:
        p = subprocess.run([sys.executable, str(skript), *argv],
                           input=json.dumps(daten, ensure_ascii=True).encode("ascii"),
                           capture_output=True, cwd=str(REPO_ROOT), timeout=sekunden,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                           **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        _log("%s ausgefallen: %s: %s" % (name, type(exc).__name__, exc))
        return None
    if p.stderr.strip():
        _log("%s: %s" % (name, p.stderr.decode("utf-8", errors="replace").strip()))
    if p.returncode != 0:
        _log("%s endet mit %d" % (name, p.returncode))
        return None
    return p.stdout.decode("utf-8", errors="replace").strip()


def _block_grund(aus):
    """Der `reason` eines Kern-Blocks `{"decision": "block", ...}`, sonst None."""
    if not aus:
        return None
    try:
        daten = json.loads(aus)
        if daten.get("decision") != "block":
            return None
        grund = daten.get("reason")
    except (ValueError, AttributeError) as exc:
        _log("Kern-Ausgabe nicht lesbar: %s: %s" % (type(exc).__name__, exc))
        return None
    return grund if isinstance(grund, str) and grund else None


def _text_aus_transkript(pfad):
    """`content` der letzten PLANNER_RESPONSE mit Text seit dem letzten USER_INPUT, sonst leer.

    Rueckwaerts ueber den gemeinsamen Leser (1-MB-Bloecke, hoechstens 64 MB, kontext_fuellstand)."""
    import kontext_fuellstand
    for roh in kontext_fuellstand.rueckwaerts_zeilen(Path(pfad))[1]:
        if not roh.strip():
            continue
        try:
            eintrag = json.loads(roh.decode("utf-8"))
        except ValueError:
            continue  # Systemgrenze: halb geschriebene Zeile des fremden Werkzeugs
        if not isinstance(eintrag, dict):
            continue
        if eintrag.get("type") == "USER_INPUT":
            return ""
        inhalt = eintrag.get("content")
        if eintrag.get("type") == "PLANNER_RESPONSE" and isinstance(inhalt, str) and inhalt.strip():
            return inhalt
    return ""


def _letzte_antwort(payload):
    direkt = payload.get("finalModelOutput")
    if isinstance(direkt, str) and direkt.strip():
        return direkt
    pfad = payload.get("transcriptPath")
    if not isinstance(pfad, str) or not pfad:
        _log("kein finalModelOutput und kein transcriptPath - Bericht und Selbstanklage entfallen")
        return ""
    try:
        text = _text_aus_transkript(pfad)
    except (OSError, ValueError, ImportError) as exc:
        _log("Transkript nicht lesbar: %s: %s" % (type(exc).__name__, exc))
        return ""
    if not text:
        _log("keine Antwort mit Text im Transkript - Bericht und Selbstanklage entfallen")
    return text


def _merker_pfad(gespraech):
    ordner = os.environ.get(STATE_DIR_ENV) or os.path.join(tempfile.gettempdir(), STATE_DIR_NAME)
    return Path(ordner) / (hashlib.sha256(gespraech.encode("utf-8")).hexdigest()[:16] + ".json")


def _merker_schreiben(pfad, merker):
    """Atomar; True nur bei vollem Erfolg."""
    tmp = pfad.with_suffix(".tmp")
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(merker), encoding="ascii")
        os.replace(tmp, pfad)
        return True
    except OSError as exc:
        _log("Schleifen-Merker nicht geschrieben: %s: %s" % (type(exc).__name__, exc))
        return False


def _merker_laden(pfad, fortsetzung):
    neu = {"selbstanklage": False, "bericht": False}
    if not fortsetzung:
        _merker_schreiben(pfad, neu)
        return neu
    try:
        daten = json.loads(pfad.read_text(encoding="ascii"))
        return {name: bool(daten[name]) for name in neu}
    except FileNotFoundError:
        return neu  # Fortsetzung ohne eigenen Block (z. B. fremder Hook)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _log("Schleifen-Merker nicht lesbar (%s: %s) - beide Waechter gelten als schon geblockt"
             % (type(exc).__name__, exc))
        return {"selbstanklage": True, "bericht": True}


def entscheide(payload):
    """Grund (str) fuer ein Weiterlaufen, sonst None."""
    if payload.get("parentConversationId"):
        return None
    gespraech = payload.get("conversationId")
    if not isinstance(gespraech, str) or not gespraech:
        _log("conversationId fehlt - Stop-Waechter nicht ausfuehrbar")
        return None
    cwd = _agent_cwd(payload)
    _lauf(NACHZUG_SKRIPT, ["--stop"],
          {"cwd": cwd, "session_id": gespraech,
           "background_tasks": [] if payload.get("fullyIdle") else ["running"]}, STOP_SEKUNDEN)
    if payload.get("terminationReason") not in REGULAERE_ENDEN:
        return None
    pfad = _merker_pfad(gespraech)
    merker = _merker_laden(pfad, bool(payload.get("continuationActive")))
    text = _letzte_antwort(payload)
    if not text:
        return None
    waechter = (
        ("selbstanklage", SELBSTANKLAGE_SKRIPT, [], SELBSTANKLAGE_SEKUNDEN),
        ("bericht", NACHZUG_SKRIPT, ["--bericht"], BERICHT_SEKUNDEN),
    )
    for name, skript, argv, sekunden in waechter:
        daten = {"cwd": cwd, "session_id": gespraech, "last_assistant_message": text,
                 "stop_hook_active": merker[name]}
        if os.environ.get(PRUEFER_ENV):
            daten["agy_pruefer"] = True
        grund = _block_grund(_lauf(skript, argv, daten, sekunden))
        if grund:
            merker[name] = True
            if not _merker_schreiben(pfad, merker):
                _log("Block nicht durchgesetzt (Merker fehlt, sonst Schleife): %s" % grund)
                return None
            return grund
    return None


def main():
    grund = None
    if os.environ.get(STILL_ENV) == "1":
        sys.stdout.write(json.dumps({"decision": ""}) + "\n")
        sys.stdout.flush()
        return 0
    try:
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(roh)
        if not isinstance(payload, dict):
            raise ValueError("Hook-Eingabe ist kein JSON-Objekt")
        grund = entscheide(payload)
    except Exception as exc:  # noqa: BLE001 - ein Hook-Defekt haelt die Sitzung nie fest
        _log("interner Fehler %s: %s" % (type(exc).__name__, exc))
    ergebnis = {"decision": "continue", "reason": grund} if grund else {"decision": ""}
    sys.stdout.write(json.dumps(ergebnis, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
