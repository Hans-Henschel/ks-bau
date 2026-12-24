"""Read session identity and token metadata, never deserialize transcript contents.

Reading runs backwards from the file end (1 MB blocks, bounded at 64 MB and
200 blocks); only the scanned window is validated — lines before it are not
examined. Codex rollouts are identified from the file head, where session_meta
lives. JSONL lines are held transiently as raw text; excluded values are
lexically skipped, not decoded, stored in result objects, printed, or
accessed as content fields.
"""

import argparse
import json
import os
from pathlib import Path
import re
import sys

# ks_paths liegt neben diesem Skript; Pfad sichern, damit der Import auch aus anderem CWD
# oder per importlib-Laden klappt (Quelle des Claude-Sitzungsordners, E1 #1470).
_SD = str(Path(__file__).resolve().parent)
if _SD not in sys.path:
    sys.path.insert(0, _SD)
import ks_paths  # noqa: E402


class Unmeasurable(ValueError):
    """A measurement cannot be established from the available metadata."""


# Rückwärts-Lesen (W-KONTEXT-MESSWEG-1 Fix 1): 1-MB-Blöcke vom Dateiende,
# begrenzt auf 64 MB bzw. 200 Blöcke. Wert + Quelle: Router-Entscheid im Brief
# (Befund 5 — Voll-Lesen einer 166-MB-Sitzungsdatei ≈ 22 s). Folge bei
# Grenztreffer: laut "nicht messbar: keine Nutzungszeile in den letzten 64 MB",
# kein stiller Abbruch.
BLOCK_BYTES = 1 * 1024 * 1024
FENSTER_BYTES = 64 * 1024 * 1024
FENSTER_BLOECKE = 200
# Codex-Rollouts tragen session_meta in den ersten Zeilen; der Kopf-Scan
# (64 KB) holt die Identität, damit Rückwärts-Lesen große Rollouts nicht
# unidentifiziert lässt. Folge ohne Treffer: "nicht messbar" mit Ursache.
KOPF_BYTES = 64 * 1024

# Dokumentierter Default: etwa 967K Tokens, nicht 97 % des Modell-Fensters.
# Quelle: https://code.claude.com/docs/en/model-config
# Abschnitte Extended context / Default auto-compact thresholds, Abruf
# 2026-10-22, erneut abgeglichen 2026-10-23 (W-R7-KONTEXT-CLAUDE-1 §2).
# Exakte IDs: zusätzlich die dort verlinkte offizielle Models overview
# (https://platform.claude.com/docs/en/about-claude/models/overview, Abruf
# 2026-12-21 (#5277): claude-opus-5-6 und claude-sonnet-5-6 beide „1M tokens“;
# Pricing: „Claude 4.6 and later models (except Claude Haiku 5.5) ... include
# the full 1M token context window at standard pricing“).
# Konsequenz: nur diese elf nativen 1M-IDs ohne Overrides gegen 967000
# schätzen; keine Alias-/Präfix-/Suffix-Auflösung oder künftigen Versionen.
# Modellidentität misst keinen wirksamen Sitzungstrigger: Einstellungen,
# abgeschaltetes 1M und Gateway-Limits können vom Default abweichen.
CLAUDE_NATIVE_1M_MODELLE = frozenset({
    "claude-fable-5", "claude-fable-5-1", "claude-sonnet-5",
    "claude-sonnet-5-5", "claude-sonnet-5-6", "claude-haiku-5-5",
    "claude-opus-4-7", "claude-opus-4-8", "claude-opus-5",
    "claude-opus-5-5", "claude-opus-5-6",
})
CLAUDE_NATIVE_1M_SCHWELLE = 967000

# Kontext-Schwellen der Halte-Liste (Kern „Kontext-Füllstand“): eine Quelle für Router,
# OpenCode- und Pi-Melder. Wert: melden 50 %, halten 65 %. Quelle: bisher
# scripts/selbstlauf.py:19-20 (W-RG-9 hat sie hierher verlegt). Konsequenz: unverändertes
# Verhalten; eine Änderung der Zahlen läuft nur über ein Ticket.
MELDEN = 50
HALTEN = 65


_STRING = re.compile(r'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"')
_ATOM = re.compile(r'(?:null|true|false|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)')
_SCHEMA = {
    "sessionId": True, "timestamp": True, "type": True,
    "message": {"model": True, "usage": {"input_tokens": True,
                           "cache_read_input_tokens": True,
                           "cache_creation_input_tokens": True}},
    "payload": {"id": True, "type": True,
                "info": {"last_token_usage": {"total_tokens": True},
                         "model_context_window": True}},
}

# Opt-in only: existing context consumers keep their exact projection.
_ANTWORTZEIT_SCHEMA = {
    "sessionId": True, "timestamp": True, "type": True, "cwd": True,
    "message": {"role": True, "content": [{"type": True}]},
    "payload": {"id": True, "type": True, "role": True, "cwd": True},
}


def metadata(text, schema=None):
    """Project allowlisted paths while skipping all other JSON values undecoded.

    Even object keys below excluded paths are not decoded. Full JSON grammar is
    checked, so malformed records cannot silently turn into a successful scan.
    """
    pos = 0

    def whitespace():
        nonlocal pos
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1

    def value(schema):
        nonlocal pos
        whitespace()
        if pos >= len(text):
            raise ValueError("unvollständiges JSON")
        start = pos
        char = text[pos]
        if char in "{[":
            obj = char == "{"
            close = "}" if obj else "]"
            pos += 1
            whitespace()
            result = ({} if isinstance(schema, dict) else
                      [] if isinstance(schema, list) and not obj else None)
            seen = set()
            if pos < len(text) and text[pos] == close:
                pos += 1
                return result
            while True:
                child = None
                key = None
                if obj:
                    whitespace()
                    match = _STRING.match(text, pos)
                    if match is None:
                        raise ValueError("JSON-Schlüssel fehlt")
                    if isinstance(schema, dict):
                        key = json.loads(match.group())
                        if key in schema:
                            if key in seen:
                                raise ValueError("doppeltes Metadatenfeld")
                            seen.add(key)
                            child = schema[key]
                    pos = match.end()
                    whitespace()
                    if pos >= len(text) or text[pos] != ":":
                        raise ValueError("JSON-Doppelpunkt fehlt")
                    pos += 1
                elif isinstance(schema, list):
                    child = schema[0]
                parsed = value(child)
                if child is not None:
                    if obj:
                        result[key] = parsed
                    else:
                        result.append(parsed)
                whitespace()
                if pos >= len(text):
                    raise ValueError("unvollständiges JSON")
                sep = text[pos]
                pos += 1
                if sep == close:
                    return result
                if sep != ",":
                    raise ValueError("ungültiges JSON-Trennzeichen")
        match = (_STRING if char == '"' else _ATOM).match(text, pos)
        if match is None:
            raise ValueError("ungültiger JSON-Wert")
        pos = match.end()
        return json.loads(text[start:pos]) if schema is True else None

    result = value(_SCHEMA if schema is None else schema)
    whitespace()
    if pos != len(text) or not isinstance(result, dict):
        raise ValueError("ungültiger JSON-Datensatz")
    return result


def projektion(roh, pfad, ort, *, antwortzeit=False):
    """Project one raw line onto allowlisted metadata — else fail closed."""
    try:
        result = metadata(roh.decode("utf-8"),
                          _ANTWORTZEIT_SCHEMA if antwortzeit else None)
        if antwortzeit and isinstance(result.get("message"), dict):
            message = result["message"]
            blocks = message.pop("content", None)
            types = ([b.get("type") for b in blocks if isinstance(b, dict)]
                     if isinstance(blocks, list) else [])
            message["ist_werkzeug_ergebnis"] = "tool_result" in types
            message["werkzeuge"] = types.count("tool_use")
        return result
    except (ValueError, RecursionError):
        # Never include raw JSON or exception values in diagnostics.
        raise Unmeasurable(f"ungültige Metadaten in {pfad} ({ort})") from None


def rueckwaerts_zeilen(pfad):
    """Yield complete raw lines from the file end backwards (1 MB blocks).

    info["fenster_erreicht"] becomes true when the 64-MB/200-block limit is
    hit before the file start; lines before the window are not examined.
    """
    info = {"fenster_erreicht": False}

    def laeufer():
        try:
            with pfad.open("rb") as stream:
                stream.seek(0, 2)
                position = stream.tell()
                puffer = b""
                bloecke = 0
                gelesen = 0
                while position > 0 and bloecke < FENSTER_BLOECKE and gelesen < FENSTER_BYTES:
                    groesse = min(BLOCK_BYTES, position)
                    position -= groesse
                    gelesen += groesse
                    bloecke += 1
                    stream.seek(position)
                    puffer = stream.read(groesse) + puffer
                    teile = puffer.split(b"\n")
                    puffer = teile[0]  # unvollständig, solange Position > 0
                    for roh in reversed(teile[1:]):
                        yield roh
                info["fenster_erreicht"] = position > 0
                if position == 0 and puffer:
                    yield puffer  # erste Zeile der Datei (vollständig)
        except OSError:
            raise Unmeasurable(f"Datei nicht lesbar: {pfad}") from None

    return info, laeufer()


def kopf_identitaet(pfad):
    """Identity from the first complete lines (Codex: session_meta at the head)."""
    gefundene = []
    try:
        with pfad.open("rb") as stream:
            kopf = stream.read(KOPF_BYTES)
    except OSError:
        raise Unmeasurable(f"Datei nicht lesbar: {pfad}") from None
    ende = kopf.rfind(b"\n")
    if ende >= 0:
        for roh in kopf[:ende].split(b"\n"):
            if not roh.strip():
                continue
            datensatz = projektion(roh, pfad, "Kopfbereich")
            if datensatz.get("type") == "session_meta":
                nutzdaten = datensatz.get("payload")
                if isinstance(nutzdaten, dict):
                    gefundene.append(nutzdaten.get("id"))
    identitaet = None
    konflikt = False
    for wert in gefundene:
        if wert is None:
            continue
        if identitaet is not None and identitaet != wert:
            konflikt = True
        identitaet = wert
    return identitaet, konflikt


# Plausibilitäts-Obergrenze für die Auto-Compact-Schwelle (Fix 3,
# W-KONTEXT-MESSWEG-1, Router-Entscheid 2026-10-22): 1 000 000 = dokumentierte
# Grenze des installierten Programms (größtes Kontext-Fenster: 1 M Tokens).
# Ein Wert darüber kann keine reale Schwelle sein; er wird nicht übernommen,
# sondern laut abgelehnt (Exit 2) — keine stille Kappung. Untergrenze: 1.
OBERGRENZE = 1000000


def lese_schwelle(roh, herkunft, quelle):
    """Auto-Compact-Schwelle plus sichtbare Quelle; Suffixe zur Basis 1000.

    Quelle: Parser des installierten Claude-Code-CLI — k/K = 1000,
    m/M = 1000 · 1000 (nicht Basis 1024). Folge: eine selbst eingetippte
    Größe wird genauso gelesen wie von Claude Code selbst. Benannte Grenze:
    die Installation klemmt die eingetippte Zahl zusätzlich auf das
    Modell-Fenster (min); dieses Werkzeug kennt das Modell-Fenster nicht
    und bildet diese Kappung nicht nach. Die Grenze „Wert über der
    Schwelle" (über 100 %) fängt eine zu KLEINE Schwelle; eine zu große
    kann dieses Werkzeug nur ablehnen, wenn sie über OBERGRENZE liegt —
    zwischen Modell-Fenster und OBERGRENZE bleibt die Zahl eine Angabe des
    Eintragenden, keine Messung des Modells. Obergrenze überschritten =
    laut; ungültige Form = fail closed; Quelle wird nie still geändert.
    """
    treffer = re.fullmatch(r"([0-9]+)([kKmM]?)", roh)
    faktor = {"": 1, "k": 1000, "K": 1000, "m": 1000 * 1000, "M": 1000 * 1000}
    if treffer is None or int(treffer.group(1)) * faktor[treffer.group(2)] <= 0:
        raise Unmeasurable(f"{herkunft} ist keine gültige Zahl (Form: 200000, 200k, 1M)")
    wert = int(treffer.group(1)) * faktor[treffer.group(2)]
    if wert > OBERGRENZE:
        raise Unmeasurable(f"Schwelle über der Obergrenze ({OBERGRENZE})")
    return wert, quelle


def schwelle_und_quelle(schalter, env, modell):
    """Schwelle + Quelle in fester Reihenfolge (Fix 3, Router-Entscheid).

    --window → Quelle „eingetippt"; sonst Umgebungsvariable
    CLAUDE_CODE_AUTO_COMPACT_WINDOW → Quelle „aus der Umgebung"; sonst
    dokumentierter Modell-Default als sichtbare Schätzung. Ohne freigegebene
    ID: None, None (im Hauptlauf: Exit 2 mit Modell-Ursache).
    """
    if schalter is not None:
        return lese_schwelle(schalter, "--window", "eingetippt")
    roh = env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
    if roh is not None:
        return lese_schwelle(roh, "CLAUDE_CODE_AUTO_COMPACT_WINDOW", "aus der Umgebung")
    if isinstance(modell, str) and modell in CLAUDE_NATIVE_1M_MODELLE:
        return (CLAUDE_NATIVE_1M_SCHWELLE,
                f"Schwelle geschaetzt aus Modell {modell}, Quelle Claude-Code-Doku "
                "(model-config, Abruf 2026-10-22); keine Messung des wirksamen Sitzungstriggers")
    return None, None


def natural(value):
    return type(value) is int and value >= 0


def projekt_ordner_name(cwd):
    """Claude-Code-Kodierung eines Arbeitspfads zum Projekt-Ordnernamen (jedes Nicht-Alphanumerische -> '-')."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def _ordner_schluessel(cwd):
    """Vergleichsform: Windows-Pfade sind case-insensitiv; Schluss-Trenner entfällt (vor der Kodierung)."""
    text = str(cwd).replace("\\", "/").rstrip("/")
    return projekt_ordner_name(text).casefold()


def eindeutiger_pfad(pfade, cwd):
    """Mehrere Projekt-Ordner (z. B. G:- und D:-Ordner nach Umzug): nur der Ordner des CWD löst auf.
    Nie die jüngste Datei wählen (Messweg-Regel); ohne eindeutigen CWD-Treffer bleibt es mehrdeutig."""
    if len(pfade) == 1:
        return pfade[0]
    if cwd is not None:
        eigener = _ordner_schluessel(cwd)
        passend = [f for f in pfade if f.parent.name.casefold() == eigener]
        if len(passend) == 1:
            return passend[0]
    raise Unmeasurable("mehrdeutig: Sitzungsdateien in mehreren Projekt-Ordnern, keiner passt eindeutig zum CWD")


def claude(root, session_id, schalter, env, cwd=None):
    pfade = list(root.glob(f"*/{session_id}.jsonl"))
    if not pfade:
        raise Unmeasurable("Sitzungsdatei fehlt")
    # Auswahl vor dem Lesen: nur die gewählte Datei wird ausgewertet (eine Lücke in der Altdatei darf nicht stören).
    pfade = [eindeutiger_pfad(pfade, cwd)]
    funde = []
    for pfad in pfade:
        info, zeilen = rueckwaerts_zeilen(pfad)
        identifiziert = False
        letzte = None
        for roh in zeilen:
            if not roh.strip():
                continue
            datensatz = projektion(roh, pfad, "Rückwärts-Fenster")
            if "sessionId" in datensatz:
                if datensatz["sessionId"] != session_id:
                    raise Unmeasurable("Identität passt nicht zur Sitzungs-Kennung")
                identifiziert = True
            nachricht = datensatz.get("message")
            if isinstance(nachricht, dict) and "usage" in nachricht:
                nutzung = nachricht["usage"]
                felder = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
                if not isinstance(nutzung, dict) or not all(natural(nutzung.get(k)) for k in felder):
                    raise Unmeasurable("ungültige Claude-Nutzungszeile")
                summe = sum(nutzung[k] for k in felder)
                if summe == 0:
                    # Null-Zeile: rückwärts weiter bis zur letzten Zeile mit Summe > 0.
                    continue
                if letzte is None:
                    letzte = (summe, datensatz.get("timestamp"), nachricht.get("model"))
            if letzte is not None and identifiziert:
                break  # beide Befunde im Fenster — weiter nach vorn wäre Voll-Lesen
        if letzte is None:
            if info["fenster_erreicht"]:
                # Fenster erreicht: Ursache ist die Fenster-Lücke; Identität in
                # den unbelesenen Teilen kann hier nicht bewertet werden.
                raise Unmeasurable("keine Nutzungszeile in den letzten 64 MB")
            if not identifiziert:
                raise Unmeasurable("Identität der Sitzungsdatei fehlt")
            raise Unmeasurable("keine Nutzungszeile mit gemessenen Tokens")
        if not identifiziert:
            raise Unmeasurable("Identität der Sitzungsdatei fehlt")
        funde.append((pfad, letzte))
    pfad, letzte = funde[0]
    schwelle, bezug_quelle = schwelle_und_quelle(schalter, env, letzte[2])
    return letzte[0], schwelle, bezug_quelle, letzte[1], pfad, letzte[2]


def codex(root, session_id):
    funde = []
    for pfad in root.rglob("*.jsonl"):
        kopf_id, kopf_konflikt = kopf_identitaet(pfad)
        if kopf_id is not None and kopf_id != session_id:
            continue  # fremde Sitzung — Rückwärts-Suche unnötig
        zeilen = rueckwaerts_zeilen(pfad)[1]
        identitaet = None
        konflikt = kopf_konflikt
        letzte = None
        for roh in zeilen:
            if not roh.strip():
                continue
            datensatz = projektion(roh, pfad, "Rückwärts-Fenster")
            nutzdaten = datensatz.get("payload")
            if not isinstance(nutzdaten, dict):
                continue
            if datensatz.get("type") == "session_meta":
                neu = nutzdaten.get("id")
                if identitaet is not None and identitaet != neu:
                    konflikt = True
                if identitaet is None and neu is not None:
                    identitaet = neu  # erste Rückwärts-Sichtung = letzte Vorwärts-Sichtung im Fenster
            if (datensatz.get("type") == "event_msg"
                    and nutzdaten.get("type") == "token_count"):
                infos = nutzdaten.get("info")
                if not isinstance(infos, dict):
                    continue
                letzter = infos.get("last_token_usage")
                fenster = infos.get("model_context_window")
                if (isinstance(letzter, dict) and natural(letzter.get("total_tokens"))
                        and type(fenster) is int and fenster > 0):
                    if letzter["total_tokens"] == 0:
                        continue  # Null-Zeile überspringen — keine grüne Null
                    if letzte is None:
                        letzte = (letzter["total_tokens"], fenster, datensatz.get("timestamp"))
        ident = identitaet if identitaet is not None else kopf_id
        if ident == session_id:
            if konflikt:
                raise Unmeasurable("widersprüchliche Sitzungs-Identität")
            funde.append((pfad, letzte))
    if not funde:
        raise Unmeasurable("Sitzungsdatei fehlt oder Identität passt nicht")
    if len(funde) != 1:
        raise Unmeasurable("mehrdeutig: mehrere passende Rollouts")
    pfad, letzte = funde[0]
    if letzte is None:
        raise Unmeasurable("keine Nutzungszeile mit gemessenen Tokens")
    return *letzte, pfad


# Antigravity 1.5.20 (SYS-OPENHANDS-01 E7.12d): nur diese Felder einer Transkript-Zeile werden
# dekodiert; Antwort- und Eingabetexte werden uebersprungen.
_AGY_SCHEMA = {"type": True, "model": True, "input_tokens": True,
               "cache_read_tokens": True, "created_at": True}
AGY_SCHWELLE_ENV = "AGY_CLI_AUTO_COMPACT_OVERRIDE"


def antigravity(root, session_id, schalter, env):
    """Neueste PLANNER_RESPONSE mit Tokens > 0 im Transkript des Gespraechs.

    Bezug nur aus --window oder AGY_CLI_AUTO_COMPACT_OVERRIDE; ohne beides keiner (kein
    Modell-Default: fuer Antigravity ist keine Schwelle belegt). Ein fehlendes Token-Feld zaehlt
    als 0 (Systemgrenze: JSON aus protobuf laesst Null-Werte weg).
    """
    pfad = root / "brain" / session_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not pfad.is_file():
        raise Unmeasurable("Sitzungsdatei fehlt")
    info, zeilen = rueckwaerts_zeilen(pfad)
    for roh in zeilen:
        if not roh.strip():
            continue
        try:
            datensatz = metadata(roh.decode("utf-8"), _AGY_SCHEMA)
        except (ValueError, RecursionError):
            raise Unmeasurable(f"ungültige Metadaten in {pfad} (Rückwärts-Fenster)") from None
        if datensatz.get("type") != "PLANNER_RESPONSE":
            continue
        werte = [datensatz[k] for k in ("input_tokens", "cache_read_tokens") if k in datensatz]
        if not all(natural(w) for w in werte):
            raise Unmeasurable("ungültige Antigravity-Nutzungszeile")
        if sum(werte) == 0:
            continue  # keine gruene Null
        modell = datensatz.get("model")
        if schalter is not None:
            schwelle, bezug_quelle = lese_schwelle(schalter, "--window", "eingetippt")
        elif AGY_SCHWELLE_ENV in env:
            schwelle, bezug_quelle = lese_schwelle(env[AGY_SCHWELLE_ENV], AGY_SCHWELLE_ENV,
                                                   "aus der Umgebung")
        else:
            schwelle, bezug_quelle = None, None
        return sum(werte), schwelle, bezug_quelle, datensatz.get("created_at"), pfad, modell
    if info["fenster_erreicht"]:
        raise Unmeasurable("keine Nutzungszeile in den letzten 64 MB")
    raise Unmeasurable("keine Nutzungszeile mit gemessenen Tokens")


def schwellen_json(cwd=None):
    """Schwellen und Sitzungs-Kennung als ein JSON-Objekt (Melder-Naht, W-RG-9).

    `kennung` kommt aus `set_schalter.kennung_aus_cwd` (Set oder `ticket-<nr>`), ohne
    `cwd` oder ohne bestimmbare Kennung ist sie `null`; die Melder schweigen dann."""
    kennung = None
    if cwd:
        repo = str(Path(__file__).resolve().parents[1])
        if repo not in sys.path:
            sys.path.insert(0, repo)
        from scripts import set_schalter
        kennung = set_schalter.kennung_aus_cwd(os.path.abspath(cwd))
    return {"melden": MELDEN, "halten": HALTEN, "kennung": kennung}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schwellen", action="store_true",
                        help="Kontext-Schwellen und Kennung ausgeben (statt zu messen)")
    parser.add_argument("--cwd", help="Arbeitsverzeichnis: Kennung (--schwellen) bzw. Vorrang-Projektordner der Claude-Zuordnung (Standard: aktuelles Verzeichnis)")
    parser.add_argument("--session-id")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--window",
                        help="Auto-Compact-Schwelle überschreiben (Form: 200000, 200k, 1M; "
                             "Claude-Code- und Antigravity-Pfad) — Quelle wird als 'eingetippt' ausgewiesen")
    parser.add_argument("--claude-root", type=Path, help="Test-Override für ~/.claude/projects")
    parser.add_argument("--codex-root", type=Path, help="Test-Override für ~/.codex/sessions")
    parser.add_argument("--agy-root", type=Path,
                        help="Test-Override für ~/.gemini/antigravity-cli "
                             "(sonst ANTIGRAVITY_APP_DATA_DIR)")
    args = parser.parse_args(argv)
    if args.schwellen:
        daten = schwellen_json(args.cwd)
        if args.json:
            print(json.dumps(daten, ensure_ascii=True))
        else:
            print("Kontext-Schwellen: melden %s | halten %s | Kennung %s" % (
                daten["melden"], daten["halten"], daten["kennung"]))
        return 0
    env = os.environ
    harness = None
    session_id = args.session_id
    result = dict(harness=None, session_id=session_id, tokens=None, bezug=None,
                  bezug_quelle=None, percent=None, timestamp=None, quelle=None)
    try:
        if "CLAUDECODE" in env:
            harness = "claude-code"
            if session_id is None:
                session_id = env.get("CLAUDE_CODE_SESSION_ID")
        elif "CODEX_THREAD_ID" in env:
            harness = "codex"
            if session_id is None:
                session_id = env["CODEX_THREAD_ID"]
        elif "ANTIGRAVITY_CONVERSATION_ID" in env or (args.agy_root is not None and session_id):
            harness = "antigravity"
            if session_id is None:
                session_id = env["ANTIGRAVITY_CONVERSATION_ID"]
        result.update(harness=harness, session_id=session_id)
        if harness is None:
            raise Unmeasurable("kein Harness erkannt")
        if not session_id:
            raise Unmeasurable("Sitzungs-Kennung fehlt")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
            raise Unmeasurable("ungültige Sitzungs-Kennung")
        if harness == "claude-code":
            root = (args.claude_root if args.claude_root is not None
                    else Path(ks_paths.claude_projects_dir()))
            tokens, bezug, bezug_quelle, timestamp, quelle, modell = claude(
                root, session_id, args.window, env,
                cwd=args.cwd if args.cwd else Path.cwd())
        elif harness == "antigravity":
            root = (args.agy_root if args.agy_root is not None
                    else Path(env.get("ANTIGRAVITY_APP_DATA_DIR")
                              or Path.home() / ".gemini" / "antigravity-cli"))
            tokens, bezug, bezug_quelle, timestamp, quelle, modell = antigravity(
                root, session_id, args.window, env)
        else:
            root = args.codex_root if args.codex_root is not None else Path.home() / ".codex" / "sessions"
            tokens, bezug, timestamp, quelle = codex(root, session_id)
            bezug_quelle = "Datensatz (model_context_window)"
            modell = None
        if timestamp is not None and not isinstance(timestamp, str):
            raise Unmeasurable("ungültiger Zeitstempel")
        result.update(tokens=tokens, bezug=bezug, bezug_quelle=bezug_quelle,
                      timestamp=timestamp, quelle=str(quelle))
        if bezug is None and harness == "antigravity":
            modell_id = modell if isinstance(modell, str) and modell else "unbekannt"
            raise Unmeasurable(f"Auto-Compact-Schwelle fuer Antigravity unbekannt (Modell {modell_id}, "
                               f"gemessen {tokens} Tokens; --window oder {AGY_SCHWELLE_ENV} setzen)")
        if bezug is None:
            # Codex liefert die Bezugsgröße aus dem Datensatz und erreicht diese
            # Lücke nicht; sie betrifft allein die Auto-Compact-Schwelle (Claude).
            if modell is None:
                ursache = "Modell-ID fehlt in derselben Nutzungszeile"
            elif not isinstance(modell, str) or not modell:
                ursache = "ungültige Modell-ID in derselben Nutzungszeile"
            else:
                ursache = f"Modell {modell} nicht für die native 1M-Schätzung freigegeben"
            raise Unmeasurable(f"Auto-Compact-Schwelle unbekannt: {ursache} "
                               f"({tokens} Tokens gemessen)")
        if tokens > bezug:
            grenze = ("Wert über der Schwelle — Bezugsgröße prüfen"
                      if harness in ("claude-code", "antigravity")
                      else "Wert über der Bezugsgröße — Bezugsgröße prüfen")
            raise Unmeasurable(f"{grenze} ({tokens} > {bezug})")
        result["percent"] = tokens / bezug * 100
    except (Unmeasurable, OSError) as exc:
        reason = str(exc) if isinstance(exc, Unmeasurable) else "Sitzungsordner nicht lesbar"
        if args.json:
            print(json.dumps({**result, "percent": None, "grund": f"nicht messbar: {reason}"}, ensure_ascii=False))
        else:
            print(f"nicht messbar: {reason}")
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        # Bezugsgröße und ihre Quelle wörtlich nennen: die Prozentzahl ist
        # relativ zur Auto-Compact-Schwelle (in der Mess-Sitzung zeigte
        # /context denselben Nenner; die Statuszeile kann abweichen), nicht
        # zum Modell-Fenster (W-KONTEXT-MESSWEG-1, Befund 1). Quelle der
        # Schwelle sichtbar (Fix 3): „eingetippt" (Schalter) oder „aus der
        # Umgebung" (Umgebungsvariable) — keine stille Herkunft.
        bezeichnung = " bis Auto-Compact" if harness in ("claude-code", "antigravity") else ""
        menge = f"{tokens} von {bezug} = {result['percent']:.1f} %{bezeichnung}"
        if harness in ("claude-code", "antigravity"):
            if bezug_quelle.startswith("Schwelle "):
                vermerk = bezug_quelle
            else:
                vermerk = f"Schwelle: {bezug_quelle}"
        else:
            vermerk = f"Bezug: {bezug_quelle}"
        stand = timestamp if timestamp is not None else "unbekannt"
        print(f"Kontext: {menge} ({vermerk} · {harness} · Sitzung {session_id[:8]}… · Stand {stand})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
