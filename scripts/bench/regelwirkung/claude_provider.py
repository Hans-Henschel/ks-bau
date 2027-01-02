"""promptfoo exec-Provider: ein Regelstand, ein Aufruf von `claude -p` (Ticket #3073, Plan W1/W6).

Aufruf durch promptfoo: argv[1] = Prompt (die Aufgabe), argv[2] = Provider-Optionen als JSON
({"config": {"stand": "alle", "modell": "claude-haiku-5-5"}}), argv[3] = Kontext als JSON (vars.id = Fall-ID,
repeatIndex = Wiederholungs-Nr.). Schreibt die Antwort auf stdout.

Lauflog = Rohausgabe (`REGELWIRKUNG_LAUFLOG`, Pflicht): ein ORDNER, je Lauf eine JSON-Datei. Der Dateiname ist der
Schlüssel (Stand, Fall-ID, Wiederholung, Modell, SHA-256-Präfix des vollständigen Prompts aus Regeltext und Eingabe).
Jede Datei entsteht atomar (Temp-Datei, dann os.replace): parallele Schreiber verlieren nichts, es gibt keine halben
Zeilen. Direkt nach `subprocess.run`, vor jeder Auswertung, wird die Rohausgabe (Exit-Code, stdout, stderr) geschrieben;
danach die ausgewertete Fassung (Antwort, Fehler, Token, Kosten) über dieselbe Datei. Bricht die Auswertung ab, steht
die Rohausgabe schon da und der Fall wird beim Neustart ohne neues Modell ausgewertet.

Wiederaufnahme: Existiert die Datei zum Schlüssel, ruft der Provider kein Modell auf, sondern gibt die gespeicherte
Antwort wieder (bzw. meldet den gespeicherten Fehler wieder; fehlgeschlagene Läufe werden nicht wiederholt). Ändert
sich Modell oder Prompt-Inhalt, ändert sich der Schlüssel und der alte Eintrag passt nicht mehr.

Weg P (Plan W1): der Regeltext steht im Prompt-Kopf; der Lauf-Ort ist ein Wegwerf-Ordner außerhalb
der KS-Pfade (kein Hook, keine AGENTS.md). Kein Zeitlimit von uns (Plan, Pipeline-Werte "Timeout je
Lauf"): `subprocess.run` ohne Zeitlimit-Argument. Fehler werden laut (Exit 1 mit Meldung), nie als leere
Antwort weitergereicht; ein Abbruch zählt in promptfoo als Fehler, nicht als durchgefallen.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # scripts/ (Haus-Weg fuer verborgene Fenster)
import regelstaende
import startkoordination
import set_schalter
from start_hilfe import verborgen_kwargs

# 16 · SHA-256-Präfix in Hex-Zeichen (64 Bit) · Konsequenz: Kollision bei einigen hundert Prompts praktisch ausgeschlossen.
HASH_LAENGE = 16
ERLAUBT = re.compile(r"^[A-Za-z0-9._-]+$")  # Teile des Dateinamens


def werte_aus(returncode, stdout, stderr):
    """(Antwort, Fehler) aus dem Ergebnis von `claude -p`; genau einer von beiden ist None. Jeder Fehler und jede leere
    Antwort ist ein Fehler (nie ein durchgefallener Lauf), auch nicht lesbares JSON."""
    if returncode != 0:
        return None, f"claude -p Exit {returncode}: {stderr.strip()[:500]}"
    try:
        antwort = json.loads(stdout)
    except ValueError as e:
        return None, f"claude -p lieferte kein JSON ({e}): {stdout.strip()[:200]}"
    if not isinstance(antwort, dict):
        return None, f"claude -p lieferte kein JSON-Objekt: {stdout.strip()[:200]}"
    if antwort.get("is_error"):
        return None, f"claude -p meldet Fehler: {str(antwort.get('result'))[:500]}"
    text = antwort.get("result")
    if not isinstance(text, str) or not text.strip():
        return None, "claude -p lieferte eine leere Antwort (zählt als Fehler, nicht als durchgefallen)"
    return text, None


def antwort_aus_lauf(returncode, stdout, stderr):
    """Antwort-Text oder SystemExit (Exit 1 mit Meldung): promptfoo zählt das als Fehler."""
    text, fehler = werte_aus(returncode, stdout, stderr)
    if fehler:
        sys.exit(fehler)
    return text


def abgeleitet(roh):
    """Aus der Rohausgabe abgeleitete Felder (Antwort, Fehler, Token, Kosten, Dauer); Quelle der Wahrheit für Auswertung."""
    antwort, fehler = werte_aus(roh["returncode"], roh["stdout"], roh["stderr"])
    try:
        j = json.loads(roh["stdout"])
        j = j if isinstance(j, dict) else {}
    except ValueError:
        j = {}
    return {"antwort": antwort, "fehler": fehler, "antwort_zeichen": None if antwort is None else len(antwort),
            "usage": j.get("usage"), "total_cost_usd": j.get("total_cost_usd"), "duration_ms": j.get("duration_ms"),
            "duration_api_ms": j.get("duration_api_ms"), "num_turns": j.get("num_turns")}


def mit_ableitung(lauf):
    """Lauf-Datei plus aus der Rohausgabe abgeleitete Felder. Ein protokollierter `fehler` bleibt ein Fehler und wird nie von
    neu abgeleiteten Feldern überschrieben (z. B. Auswertungsfehler, der bei der Neuableitung nicht mehr auftritt)."""
    if "roh" not in lauf:
        raise ValueError(f"Lauflog-Datei ohne Schlüssel 'roh' (keine Rohausgabe): {sorted(lauf)}")
    neu = abgeleitet(lauf["roh"])
    if lauf.get("fehler"):
        neu["fehler"], neu["antwort"], neu["antwort_zeichen"] = lauf["fehler"], None, None
    return {**lauf, **neu}


def dekodiere(rohbytes):
    """Bytes zu Text; ungültiges UTF-8 wird ersetzt (die Rohbytes sind vorher als base64 gesichert)."""
    return rohbytes.decode("utf-8", errors="replace")


def pruefe_lauflog(protokoll):
    """Das Lauflog ist Pflicht und ein vorhandener Ordner, sonst laut vor dem (bezahlten) Lauf."""
    if not protokoll:
        sys.exit("REGELWIRKUNG_LAUFLOG nicht gesetzt: das Lauflog ist die Rohausgabe, ohne es läuft kein Lauf")
    if not Path(protokoll).is_dir():
        sys.exit(f"REGELWIRKUNG_LAUFLOG: Ordner {protokoll} existiert nicht (anlegen, dann starten)")


def prompt_hash(voller_prompt):
    return hashlib.sha256(voller_prompt.encode("utf-8")).hexdigest()[:HASH_LAENGE]


def datei_name(stand, fall_id, wdh, modell, hash_):
    teile = [stand, fall_id, f"w{wdh}", modell, hash_]
    if not all(ERLAUBT.match(t) for t in teile):
        sys.exit(f"Schlüssel enthält unzulässige Zeichen für den Dateinamen: {teile}")
    return "__".join(teile) + ".json"


def schreibe_atomar(pfad, inhalt):
    """Temp-Datei im selben Ordner, dann os.replace: die Zieldatei ist nie halb geschrieben."""
    pfad = Path(pfad)
    fd, tmp = tempfile.mkstemp(dir=pfad.parent, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(inhalt, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, pfad)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def lese_lauf(pfad):
    """Eine Lauf-Datei. Unlesbar kann sie durch das atomare Schreiben nicht sein: dann laut melden, nie überspringen."""
    try:
        return json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise RuntimeError(f"Lauflog-Datei {pfad} unlesbar (kann durch atomares Schreiben nicht entstehen): {e}") from e


def fall_aus_kontext(kontext):
    """(fall_id, aufgabe, fassung, wdh) aus dem promptfoo-Kontext. Fehlt etwas, ist das ein lauter Fehler."""
    return kontext["vars"]["id"], kontext["vars"]["aufgabe"], kontext["vars"]["fassung"], kontext["repeatIndex"]


def main():
    prompt = sys.argv[1]
    config = json.loads(sys.argv[2])["config"]
    stand, modell = config["stand"], config["modell"]  # beide Pflicht: kein stiller Standardwert
    fall = fall_aus_kontext(json.loads(sys.argv[3]))
    protokoll = os.environ.get("REGELWIRKUNG_LAUFLOG")
    pruefe_lauflog(protokoll)  # vor dem Lauf, damit kein bezahlter Lauf verloren geht
    sys.stdout.reconfigure(encoding="utf-8")
    voller_prompt = regelstaende.kopf(stand) + prompt
    hash_ = prompt_hash(voller_prompt)
    pfad = Path(protokoll) / datei_name(stand, fall[0], fall[3], modell, hash_)
    if pfad.exists():  # Wiederaufnahme: kein zweiter Modell-Lauf
        bekannt = lese_lauf(pfad)
        abg = mit_ableitung(bekannt)
        if abg["fehler"]:
            sys.exit(f"{abg['fehler']} (aus dem Lauflog, nicht wiederholt)")
        print(abg["antwort"])
        return
    claude = shutil.which("claude.cmd") or shutil.which("claude")
    if claude is None:
        sys.exit("claude-CLI nicht im PATH gefunden")
    with startkoordination.einlass(
            "cli_adapter", set_schalter.ticket_kennung_aus_cwd(os.getcwd()),
            set_ordner=os.getcwd(), quelle="bench"):
        lauf = subprocess.run(
            [claude, "-p", "--model", modell, "--tools", "", "--no-session-persistence",
             "--strict-mcp-config", "--output-format", "json"],
            input=voller_prompt.encode("utf-8"),
            capture_output=True, check=False,  # Exit-Code wird in werte_aus() laut geprüft
            cwd=tempfile.mkdtemp(prefix="regelwirkung_"), **verborgen_kwargs(),
        )
    # Restfenster: nur bis hierher (Prozess-Abbruch zwischen Antwort und Schreiben); der Fall wird dann einmal erneut bezahlt.
    schluessel = {"fall_id": fall[0], "aufgabe": fall[1], "fassung": fall[2], "stand": stand, "wdh": fall[3],
                  "modell": modell, "prompt_hash": hash_}
    # Rohbytes zuerst sichern (base64), dann dekodieren: ungültiges UTF-8 darf nichts vernichten.
    roh = {"returncode": lauf.returncode, "stdout_b64": base64.b64encode(lauf.stdout).decode("ascii"),
           "stderr_b64": base64.b64encode(lauf.stderr).decode("ascii"),
           "stdout": dekodiere(lauf.stdout), "stderr": dekodiere(lauf.stderr)}
    schreibe_atomar(pfad, {**schluessel, "status": "roh", "roh": roh})  # vor jeder Auswertung
    try:
        abg = abgeleitet(roh)
        schreibe_atomar(pfad, {**schluessel, "status": "fertig", "roh": roh, **abg})
    except Exception as e:  # jeder Fehler nach dem Aufruf: ins Lauflog, dann laut beenden
        schreibe_atomar(pfad, {**schluessel, "status": "fertig", "roh": roh, "antwort": None, "fehler": f"Auswertung: {e!r}"})
        raise
    if abg["fehler"]:
        sys.exit(abg["fehler"])
    print(abg["antwort"])


if __name__ == "__main__":
    main()
