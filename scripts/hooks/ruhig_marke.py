#!/usr/bin/env python3
"""Schreibt je Claude-Sitzung eine kleine Ruhig-Marke (Stop- und Notification-Hook).

Die Marke sagt einem spaeteren Waechter (W-AUTOAUS-1 Etappe A2), ob eine Sitzung
fertig ist ("stop" mit background_tasks=0), noch auf Helfer wartet (Zahl > 0) oder
auf Hans wartet ("wartet" bei offener Berechtigungsfrage). Ablage und Feldformen
folgen dem archivierten Bauplan W-AUTOAUS-1 (Etappe A1,
Hook-Entwurf und M1-Probe). Fail-open: jeder Fehler geht einzeilig nach stderr,
stdout bleibt leer, der Prozess endet immer mit Exit 0.
"""

import datetime
import hashlib
import json
import os
import sys

TEMP_UNTERORDNER = "Temp"
MARKEN_ORDNER = "ks_ruhig"


def _hinweis(text):
    """Einzeiliger Hinweis auf stderr; darf selbst nie stoeren."""
    try:
        sys.stderr.write("ruhig_marke: %s\n" % text.replace("\n", " "))
    except Exception:
        pass


def _ziel_ordner():
    """KS_RUHIG_DIR (Test-Naht), sonst %LOCALAPPDATA%\\Temp\\ks_ruhig; sonst None."""
    eigen = os.environ.get("KS_RUHIG_DIR")
    if eigen:
        return eigen
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return os.path.join(local, TEMP_UNTERORDNER, MARKEN_ORDNER)


def _zeit_utc():
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    return jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _hintergrund(aufgaben):
    """Nur type und status je Eintrag (keine Beschreibungen, keine Befehle)."""
    eintraege = []
    for eintrag in aufgaben:
        if isinstance(eintrag, dict):
            eintraege.append({"type": eintrag.get("type"), "status": eintrag.get("status")})
        else:
            eintraege.append({"type": None, "status": None})
    return eintraege


def _marke_bauen(daten):
    """Marke aus der Hook-Eingabe; None heisst 'nichts schreiben'."""
    ereignis = daten.get("hook_event_name")
    gemeinsam = {
        "session_id": daten.get("session_id"),
        "zeit_utc": _zeit_utc(),
        "transcript_path": daten.get("transcript_path"),
        "notification_type": daten.get("notification_type"),
    }

    if ereignis == "Stop":
        aufgaben = daten.get("background_tasks")
        if not isinstance(aufgaben, list):
            _hinweis("Stop ohne Liste background_tasks - keine Marke")
            return None
        marke = dict(gemeinsam)
        marke["ereignis"] = "stop"
        marke["background_tasks"] = len(aufgaben)
        marke["hintergrund"] = _hintergrund(aufgaben)
        marke["notification_type"] = None
        return marke

    if ereignis == "Notification":
        typ = daten.get("notification_type")
        # Nur Wartetypen schreiben; alles andere (idle_prompt, auth_success, ...)
        # darf die letzte Marke nicht ueberschreiben.
        if not isinstance(typ, str):
            return None
        if typ != "permission_prompt" and not typ.startswith("elicitation"):
            return None
        marke = dict(gemeinsam)
        marke["ereignis"] = "wartet"
        marke["background_tasks"] = None
        marke["hintergrund"] = []
        return marke

    return None


def _marken_name(session_id):
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16] + ".json"


def _vorige_marke(ordner, session_id):
    """Vorige Marke derselben Sitzung oder None; Lesefehler stoeren nie."""
    try:
        with open(os.path.join(ordner, _marken_name(session_id)), encoding="utf-8") as datei:
            vorige = json.load(datei)
        if isinstance(vorige, dict) and type(vorige.get("background_tasks")) is int:
            return vorige
    except Exception:
        pass
    return None


def _schreiben(ordner, session_id, marke):
    """Atomar schreiben: Temp-Datei im selben Ordner, dann os.replace."""
    os.makedirs(ordner, exist_ok=True)
    name = _marken_name(session_id)
    ziel = os.path.join(ordner, name)
    temp = ziel + ".%d.tmp" % os.getpid()
    try:
        with open(temp, "w", encoding="utf-8", newline="\n") as datei:
            json.dump(marke, datei, ensure_ascii=False, indent=2)
            datei.write("\n")
        os.replace(temp, ziel)
    finally:
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except Exception:
                pass


def _lauf():
    # Claude Code liefert UTF-8; `sys.stdin.read()` dekodiert unter Windows in cp1252 und macht aus Zeichen
    # wie "ā" Surrogate -> das Schreiben der Marke scheitert (#2477). Bytes lesen, selbst dekodieren.
    roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    daten = json.loads(roh)
    if not isinstance(daten, dict):
        _hinweis("Hook-Eingabe ist kein JSON-Objekt")
        return

    marke = _marke_bauen(daten)
    if marke is None:
        return

    session_id = marke.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        _hinweis("session_id fehlt oder ist kein Text - keine Marke")
        return

    ordner = _ziel_ordner()
    if not ordner:
        _hinweis("weder KS_RUHIG_DIR noch LOCALAPPDATA gesetzt - keine Marke")
        return

    if marke.get("ereignis") == "wartet":
        # W-AUTOAUS-4 Audit R1: die wartet-Marke ersetzt die Stop-Marke; Hintergrund-Zahl uebernehmen.
        vorige = _vorige_marke(ordner, session_id)
        if vorige is not None:
            marke["background_tasks"] = vorige["background_tasks"]
            hg = vorige.get("hintergrund")
            marke["hintergrund"] = hg if isinstance(hg, list) else []

    _schreiben(ordner, session_id, marke)


def main():
    try:
        _lauf()
    except Exception as fehler:
        _hinweis("%s: %s" % (type(fehler).__name__, fehler))


if __name__ == "__main__":
    main()
    sys.exit(0)
