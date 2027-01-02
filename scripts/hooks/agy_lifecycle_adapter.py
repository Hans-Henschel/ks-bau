#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12d - Antigravity-Adapter fuer SessionStart und PreInvocation.

Duenne Uebersetzung auf bestehende Kerne (kein eigener Pruef- oder Nachzug-Code):
  --event session-start   wieder_melder.py --werkzeug antigravity (Wieder-Zeile),
                          nachzug.py --start (Chef/Mini; Ticket stumm),
                          die 6 Titel aus regeln/disziplin_kern_titel.txt (Disziplin-Kern).
  --event pre-invocation  nachzug.py (Weg UserPromptSubmit), nur bei invocationNum == 1
                          (erster Modellaufruf einer Nutzer-Eingabe, nicht je Werkzeug-Schleife).

stdout: {"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} oder {} - immer Exit 0, ASCII.
Unter-Agent (`parentConversationId` gesetzt): nur vorgemerkter Orts-Hinweis, sonst {}.
`conversationId` geht als `session_id` an nachzug.py: ohne sie fuehrt der Kern weder den
Start-Zustand noch den Nachzug (scripts/nachzug.py `_start`, `_lesen_und_melden`).
Fail-open je Teil-Lauf, jeder Ausfall als stderr-Zeile.
Fremd-CLI-Kindlauf (`KS_SELBSTLAUF_STILL=1`, gesetzt in scripts/cli_adapter.py): kein
Unterlauf und kein Disziplin-Block, aber Orts-Hinweise in PreInvocation (jede invocationNum).
KS_AGY_PRUEFER: kein Orts-Teil. Orts-Merker werden unter dem Bestandsschloss einmal abgeholt.

Aeussere Grenzen in .agents/hooks.json:
  SessionStart  15 s (Quelle .claude/settings.json / wieder_melder.py). Die zwei Start-Unterlaeufe
                laufen gleichzeitig, damit ihre Grenzen (12 s und 5 s) sich nicht addieren.
  PreInvocation 20 s (nachzug.ABRUF_SYNC_SEKUNDEN 15 s + 5 s Python-Reserve). Konsequenz: bei
                Ueberschreitung meldet agy einen Hook-Fehler, der Nachzug-Hinweis fehlt.
"""
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from start_hilfe import verborgen_kwargs  # noqa: E402

WIEDER_SKRIPT = REPO_ROOT / "scripts" / "hooks" / "wieder_melder.py"
NACHZUG_SKRIPT = REPO_ROOT / "scripts" / "nachzug.py"
TITEL_DATEI = REPO_ROOT / "regeln" / "disziplin_kern_titel.txt"
# Marke eines Fremd-CLI-Kindlaufs (Setzer: scripts/cli_adapter.py SELBSTLAUF_STILL_VAR).
STILL_ENV = "KS_SELBSTLAUF_STILL"
# Marke eines Antigravity-Pruefer-Laufs.
PRUEFER_ENV = "KS_AGY_PRUEFER"

# Wert 12 s; Quelle: Brief E7.12d (unter der Hook-Grenze 15 s, 3 s Reserve fuer den Python-Start).
# Konsequenz: laeuft `wieder --kurz` laenger, fehlt nur die Wieder-Zeile (stderr nennt es).
WIEDER_SEKUNDEN = 12
# Wert 5 s; Quelle: Brief E7.12d (`--start` liest nur Auftrag.md und schreibt eine Merk-Datei).
# Konsequenz: bei Ueberschreitung bleibt der Start-Zustand ungeschrieben (kein Zug im ersten Aufruf).
START_SEKUNDEN = 5
# Wert 16 s; Quelle: ABRUF_SYNC_SEKUNDEN = 15 (scripts/nachzug.py) + 1 s, unter der Hook-Grenze
# 20 s. Konsequenz: der Kern darf seinen Abruf voll auslaufen lassen; haengt er laenger als 16 s,
# wird er abgebrochen und das Modell laeuft ohne Nachzug-Hinweis weiter (stderr nennt es).
NACHZUG_SEKUNDEN = 16
# Dateivertrag SYS-06: genau 6 nummerierte Titel. Dieselbe Zahl: ksDisziplin()
# (.pi/extensions/ks_disziplin.js), DISZIPLIN_TITEL_ERWARTET (scripts/papier_check.py).
TITEL_ZAHL = 6
TITEL_KOPF = "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):"
_NUMMER = re.compile(r"^\d+\.\s+")


def _log(text):
    """Eine ASCII-Zeile auf stderr; wirft nie (auch das Umwandeln ist gekapselt)."""
    try:
        zeile = str(text).replace("\n", " ").encode("ascii", "backslashreplace").decode("ascii")
        sys.stderr.write("[agy_lifecycle_adapter] %s\n" % zeile)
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
    name = "%s %s" % (Path(skript).name, " ".join(argv))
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
        _log("%s stderr: %s" % (name, p.stderr.decode("utf-8", errors="replace").strip()))
    if p.returncode != 0:
        _log("%s endet mit %d" % (name, p.returncode))
        return None
    return p.stdout.decode("utf-8", errors="replace").strip()


def disziplin_block():
    """Der Titel-Block oder None (mit stderr-Hinweis) bei fehlender/defekter Quelle."""
    try:
        zeilen = [z.strip() for z in TITEL_DATEI.read_text(encoding="utf-8").splitlines()
                  if z.strip() and not z.lstrip().startswith("#")]
        if len(zeilen) != TITEL_ZAHL or not all(_NUMMER.match(z) for z in zeilen):
            raise ValueError("erwartet %d nummerierte Titel, erhalten %d Zeilen" % (TITEL_ZAHL, len(zeilen)))
    except (OSError, UnicodeError, ValueError) as exc:
        _log("Disziplin-Kern uebersprungen: %s: %s" % (type(exc).__name__, exc))
        return None
    return TITEL_KOPF + "\n" + "\n".join(zeilen)


def session_start(payload):
    """System-Nachricht (str) fuer den Sitzungsstart; leer, wenn kein Teil etwas liefert."""
    cwd = _agent_cwd(payload)
    start = {"cwd": cwd, "source": "startup", "session_id": payload.get("conversationId")}
    with ThreadPoolExecutor(max_workers=2) as pool:
        wieder = pool.submit(_lauf, WIEDER_SKRIPT, ["--werkzeug", "antigravity"], {"cwd": cwd},
                             WIEDER_SEKUNDEN)
        pool.submit(_lauf, NACHZUG_SKRIPT, ["--start"], start, START_SEKUNDEN)
    return "\n\n".join(t for t in (wieder.result(), disziplin_block()) if t)


def pre_invocation(payload):
    """Nachzug-Hinweis (str) beim ersten Modellaufruf einer Nutzer-Eingabe, sonst leer."""
    if payload.get("invocationNum") != 1:
        return ""
    daten = {"cwd": _agent_cwd(payload), "prompt": payload.get("lastUserInput", ""),
             "session_id": payload.get("conversationId")}
    if os.environ.get(PRUEFER_ENV):                       # wie agy_stop_adapter.py (#5594)
        daten["agy_pruefer"] = True
    aus = _lauf(NACHZUG_SKRIPT, [], daten, NACHZUG_SEKUNDEN)
    if not aus:
        return ""
    try:
        text = json.loads(aus)["hookSpecificOutput"]["additionalContext"]
    except (ValueError, KeyError, TypeError) as exc:
        _log("nachzug-Ausgabe nicht lesbar: %s: %s" % (type(exc).__name__, exc))
        return ""
    return text if isinstance(text, str) else ""


def _orte_abholen(payload):
    """Abholen UND Leeren in derselben Bestandsschloss-Transaktion, einmal je Text."""
    try:
        if os.environ.get(PRUEFER_ENV) or not payload.get("conversationId"):
            return ""
        import ablage_zustand
        from agy_gate_adapter import ORTE_ABLAGE, ORTE_ALTER_S
        texte = []

        def leeren(eintraege):
            if payload["conversationId"] not in eintraege:
                return None  # Kein Eintrag: unter dem Schloss nichts schreiben.
            eintrag = eintraege.pop(payload["conversationId"], None)
            if isinstance(eintrag, dict) and isinstance(eintrag.get("zeit"), (int, float)) \
                    and time.time() - eintrag["zeit"] <= ORTE_ALTER_S:
                werte = eintrag.get("texte")
                if isinstance(werte, list):
                    texte.extend(t for t in werte if isinstance(t, str) and t.strip())
            return eintraege

        # 0,5 s: Plan, Gemeinsame Schnittstellen. Mit 16 s Nachzug bleibt der
        # 20-s-Hook frei; bei belegtem Schloss bleibt der Text bis zur Folgeanfrage.
        if ablage_zustand.aendere(ORTE_ABLAGE, leeren, timeout=0.5):
            return "\n".join(dict.fromkeys(texte))
    except BaseException:
        pass
    return ""


EREIGNISSE = {"session-start": session_start, "pre-invocation": pre_invocation}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ergebnis = {}
    try:
        if len(argv) != 2 or argv[0] != "--event" or argv[1] not in EREIGNISSE:
            raise ValueError("Aufruf: --event session-start|pre-invocation, erhalten %r" % (argv,))
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(roh)
        if not isinstance(payload, dict):
            raise ValueError("Hook-Eingabe ist kein JSON-Objekt")
        schritte = []
        # Orts-Teil gilt fuer JEDE Modell-Anfrage, auch Unter-Agent und stiller Kindlauf.
        ort = _orte_abholen(payload) if argv[1] == "pre-invocation" else ""
        if ort:
            schritte.append({"systemMessage": {"systemMessage": ort}})
        if schritte:
            ergebnis = {"injectSteps": schritte}
        if not payload.get("parentConversationId") and os.environ.get(STILL_ENV) != "1":
            text = EREIGNISSE[argv[1]](payload)
            if text:
                # Nachzug bleibt exakt bei invocationNum == 1; Orts-Text ist ein weiterer Schritt.
                schritte.insert(0, {"systemMessage": {"systemMessage": text}})
                ergebnis = {"injectSteps": schritte}
    except Exception as exc:  # noqa: BLE001 - der Hook haelt nie an
        _log("interner Fehler %s: %s" % (type(exc).__name__, exc))
    sys.stdout.write(json.dumps(ergebnis, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
