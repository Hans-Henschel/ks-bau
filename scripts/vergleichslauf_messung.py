#!/usr/bin/env python3
"""G4a: Messung aus den in G2 belegten JSONL-Formaten, ohne Fremdpakete.

Abhaengigkeiten: nur die vier neuen vergleichslauf-Module; alle Bestandsdateien
bleiben unveraendert (weitere Schreibstellen: leer). Fehlende Werte sind keine
Nullen. Claude-Hauptkette entspricht result.usage; Hauptkette plus Subagents
entspricht den in Transkripten belegten Modellen (keine unsichtbaren Nebenaufrufe).
"""
import argparse
import datetime as dt
import json
from pathlib import Path

FEHLT = "fehlt"
CLAUDE_FELDER = {
    "input": "input_tokens", "output": "output_tokens",
    "cache_read": "cache_read_input_tokens",
    "cache_creation": "cache_creation_input_tokens",
}
AGY_FELDER = dict(CLAUDE_FELDER, cache_read="cache_read_tokens")


def lesen(pfad):
    """Liefert (Zeilennummer, Objekt) und explizite Hinweise auf defekte Zeilen."""
    zeilen, hinweise = [], []
    for nr, roh in enumerate(Path(pfad).read_bytes().splitlines(), 1):
        if not roh.strip():
            continue
        try:
            objekt = json.loads(roh)
            if not isinstance(objekt, dict):
                raise ValueError("Zeile ist kein JSON-Objekt")
            zeilen.append((nr, objekt))
        except (ValueError, UnicodeError) as exc:
            hinweise.append(f"unvollstaendige/ungueltige Zeile {nr}: {exc}")
    return zeilen, hinweise


def zeit(wert):
    try:
        return dt.datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except (ValueError, AttributeError, TypeError):
        return None


def _dauer(zeilen):
    zeiten = [zeit(d.get("timestamp", d.get("created_at"))) for _, d in zeilen]
    zeiten = [t for t in zeiten if t is not None]
    if len(zeiten) < 2:
        return FEHLT
    try:
        return (max(zeiten) - min(zeiten)).total_seconds()
    except TypeError:
        return FEHLT  # externe Zeitstempel mischen lokale und UTC-Zeit


def argument(wert):
    """agy liefert Argumentwerte teils als JSON-in-String (G2-Beleg)."""
    if isinstance(wert, dict):
        return {k: argument(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [argument(v) for v in wert]
    if isinstance(wert, str):
        try:
            return json.loads(wert)
        except ValueError:
            return wert
    return wert


def _zahl(wert):
    return isinstance(wert, (int, float)) and not isinstance(wert, bool)


def _summiere(gruppen):
    """Ein fehlender Beitrag macht die jeweilige Gesamtsumme unmessbar."""
    return {k: sum(g[k] for g in gruppen)
            if gruppen and all(_zahl(g.get(k)) for g in gruppen) else FEHLT
            for k in CLAUDE_FELDER}


def messe_datei(pfad):
    zeilen, hinweise = lesen(pfad)
    typen = {d.get("type") for _, d in zeilen}
    if "PLANNER_RESPONSE" in typen or "USER_INPUT" in typen:
        fmt = "agy_transkript"
    elif any("event" in d for _, d in zeilen):
        fmt = "agy_stream"
    elif "assistant" in typen or "user" in typen:
        fmt = "claude"
    else:
        fmt = "unbekannt"
    gruppen, tools, gesehen = {}, [], set()
    dauer = _dauer(zeilen)
    for nr, d in zeilen:
        if fmt == "claude":
            if d.get("type") != "assistant":
                continue
            m = d.get("message", {})
            ident = m.get("id", ("ohne_id", nr))
            u = m.get("usage", {})
            felder = CLAUDE_FELDER
            aufrufe = [c for c in m.get("content", [])
                       if isinstance(c, dict) and c.get("type") == "tool_use"]
        elif fmt == "agy_transkript":
            if d.get("type") != "PLANNER_RESPONSE":
                continue
            ident, u, felder = nr, d, AGY_FELDER
            aufrufe = d.get("tool_calls", [])
        elif fmt == "agy_stream":
            if d.get("event") == "result":
                dauer = d.get("result", {}).get("duration_seconds", FEHLT)
            su = d.get("step_update", {})
            if su.get("step_type") == "tool" and su.get("state") == "ACTIVE":
                ti = su.get("tool_info", {})
                tools.append({"zeile": nr, "name": ti.get("name", FEHLT),
                              "argument": argument(ti.get("parameters", FEHLT))})
            if su.get("state") != "DONE" or "usage" not in su:
                continue
            ident = su.get("step_index", d.get("step_index", nr))
            u, felder, aufrufe = su["usage"], AGY_FELDER, []
        else:
            continue
        gruppe = gruppen.setdefault(ident, {})
        for k, quelle in felder.items():
            v = u.get(quelle)
            if _zahl(v):
                gruppe[k] = max(gruppe[k], v) if k in gruppe else v
        for c in aufrufe:
            tool_id = c.get("id", (ident, json.dumps(c, sort_keys=True)))
            if tool_id in gesehen:
                continue
            gesehen.add(tool_id)
            tools.append({"zeile": nr, "name": c.get("name", FEHLT),
                          "argument": argument(c.get("input", c.get("args", FEHLT)))})
    tokens = _summiere(list(gruppen.values()))
    fehlend = [k for k, v in tokens.items() if v == FEHLT]
    if dauer == FEHLT:
        fehlend.append("dauer_s")
    if fmt == "unbekannt":
        fehlend.append("format")
    return {"format": fmt, "dauer_s": dauer, "tokens": tokens,
            "nachrichten": len(gruppen), "tool_aufrufe": tools,
            "fehlend": fehlend, "hinweise": hinweise}


def messe_claude_sitzung(pfad):
    pfad = Path(pfad)
    haupt = messe_datei(pfad)
    if haupt["format"] != "claude":
        raise ValueError("Kein Claude-Sitzungs-Transkript")
    dateien = sorted((pfad.with_suffix("") / "subagents").glob("*.jsonl"))
    subs = [messe_datei(p)["tokens"] for p in dateien]
    # Ein vorhandener, leerer Subagent-Ordner ist eine gemessene leere Menge;
    # ein fehlender Ordner belegt dagegen nicht die Abwesenheit von Subagents.
    if not dateien and (pfad.with_suffix("") / "subagents").is_dir():
        sub_tokens = dict.fromkeys(CLAUDE_FELDER, 0)
    else:
        sub_tokens = _summiere(subs)
    return {"haupt": haupt,
            "subagents": {"dateien": len(dateien), "tokens": sub_tokens},
            "gesamt": {"tokens": _summiere([haupt["tokens"], sub_tokens])}}


def messe_modelusage(pfad):
    """Letzter kumulativer Claude-result-Snapshot, getrennt je Modell.

    Nicht zu Transkript-Tokens addieren: Hauptmodell ist darin schon enthalten.
    Modellnamen bleiben erhalten, die Zuordnung zum Schiedsrichter erfolgt
    nach dem Versuchsaufbau, nicht durch eine fest eingebaute Haiku-Heuristik.
    """
    zeilen, hinweise = lesen(pfad)
    snapshot = {}
    felder = {"input": "inputTokens", "output": "outputTokens",
              "cache_read": "cacheReadInputTokens",
              "cache_creation": "cacheCreationInputTokens"}
    for _, d in zeilen:
        if d.get("type") == "result":
            snapshot = d.get("modelUsage", {})
    modelle = {}
    if isinstance(snapshot, dict):
        for name, usage in snapshot.items():
            modelle[name] = {k: usage[q] if isinstance(usage, dict)
                            and _zahl(usage.get(q)) else FEHLT
                            for k, q in felder.items()}
    messbar = bool(modelle) and not hinweise and all(
        _zahl(v) for tokens in modelle.values() for v in tokens.values())
    return {"modelle": modelle, "status": "gemessen" if messbar else "Messweg fehlt",
            "hinweise": hinweise}


def _mensch(d):
    """User-Text ohne die im Lauf belegten Meta-/System-Ursprungsmarker."""
    return (d.get("type") == "user"
            and isinstance(d.get("message", {}).get("content"), str)
            and not d.get("isMeta", False)
            and d.get("promptSource") != "system"
            and d.get("turnOrigin") != "task_notification"
            and d.get("origin", {}).get("kind") != "task-notification")


def messe_eingriffe_wartezeit(pfad):
    zeilen, hinweise = lesen(pfad)
    hans = [(nr, d) for nr, d in zeilen if _mensch(d)]
    liste, fundstellen, frage = [], [], None
    messbar = bool(hans) and not hinweise
    warte_messbar = messbar
    erste = hans[0][0] if hans else None
    for nr, d in zeilen:
        inhalt = d.get("message", {}).get("content")
        if d.get("type") == "assistant" and isinstance(inhalt, list):
            texte = [c.get("text", "") for c in inhalt if c.get("type") == "text"]
            if "\n".join(texte).rstrip().endswith("?") and frage is None:
                frage = (nr, zeit(d.get("timestamp")))
        if not _mensch(d):
            continue
        if nr != erste:
            grund = "Halt" if "halt" in inhalt.lower() else (
                "Freigabe" if "freigabe" in inhalt.lower() else "Eingriff")
            liste.append({"zeile": nr, "zeit": d.get("timestamp", FEHLT),
                          "grund": grund, "text": inhalt})
        if frage is not None:
            antwort = zeit(d.get("timestamp"))
            try:
                sekunden = (antwort - frage[1]).total_seconds()
                if sekunden < 0:
                    raise ValueError("Antwort vor Frage")
                fundstellen.append({"frage_zeile": frage[0], "antwort_zeile": nr,
                                    "sekunden": sekunden})
            except (TypeError, ValueError):
                warte_messbar = False
            frage = None
    if frage is not None:
        warte_messbar = False
    return {"eingriffe": {"anzahl": len(liste) if messbar else FEHLT,
                          "liste": liste, "status": "gemessen" if messbar else "Messweg fehlt"},
            "wartezeit_hans": {"sekunden": sum(f["sekunden"] for f in fundstellen)
                               if warte_messbar else FEHLT,
                               "fundstellen": fundstellen,
                               "status": "gemessen" if warte_messbar else "Messweg fehlt"},
            "wanduhr_s": _dauer(zeilen)}


def bericht_text(messung):
    text = json.dumps(messung, ensure_ascii=True, indent=2)
    return text + "\n" + "\n".join(f"{feld}: Messweg fehlt" for feld in messung.get("fehlend", []))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transkript")
    args = parser.parse_args(argv)
    try:
        m = messe_datei(args.transkript)
        print(bericht_text(m))
        return 1 if m["format"] == "unbekannt" else 0
    except (OSError, ValueError) as exc:
        print(f"FEHLER: {exc}".encode("ascii", "backslashreplace").decode("ascii"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
