#!/usr/bin/env python3
"""tempo_lauf.py — Mess-Hilfe Ticket #1169 (Tempo-Messreihe lokale Modelle).

Zweck (einfach gesagt): Eine feste kleine Alltags-Aufgabe (A1-A4) wird in einen frischen
Wegwerf-Ordner kopiert, ueber `scripts/cli_adapter.py run` an pi oder opencode gegeben
(gegen den lokalen Server), die Wanduhrzeit gemessen, das Ergebnis mechanisch auf
"brauchbar" geprueft, Tokens und groesster Prompt aus dem Server-Log (bzw. vLLM /metrics)
gezogen und ein Lauf-Satz als JSON-Zeile geschrieben.

Unterbefehle:
  lauf        einen Lauf (oder alle vier Aufgaben nacheinander) fahren; `--dry-run` baut nur
              den Arbeitsordner und gibt den Adapter-Aufruf aus (kein Server, keine GPU)
  einfrieren  Pruefsummen der Fixtures (Ordner und geschuetzte Dateien) festschreiben
  auswerten   Mediane je Zelle, Vergleich gegen die Basis, opencode-Ausstiegsregel (Plan 3a)

Grundlage: Papiere:belege/tempo_1169/MESSPLAN.md (Abschnitte 2, 3a, 4, 4a, 5, 5b).
Aufrufer von cli_adapter.py ohne Aenderung daran. Es wird NIE ein Server gestartet oder neu
gestartet und nichts geloescht.

Grenzwerte (Wert - Quelle - Konsequenz):
  * Lauf-Timeout: keiner. Der Adapter laeuft mit seinem Standard (--timeout 0 = aus, Hans D1,
    Regel "Lebenszeichen vor Stoppuhr"); das Ende kommt nur ueber seine Zustands-Riegel.
  * HTTP_TIMEOUT_S = 30 (Health/Metrics-Abfrage, ein Einzelaufruf eines idle Servers) -
    Bauchwert; Konsequenz: keine Antwort = "Server nicht erreichbar", Exit 5, kein Neustart.
  * TEST_TIMEOUT_S = 120 (das Pruef-`python -m unittest` im Arbeitsordner; faengt eine vom
    Agenten geschriebene Endlosschleife) - Bauchwert, der Kleinstprojekte (< 1 s Laufzeit,
    gemessen an den Fixtures) um das Hundertfache uebersteigt; Konsequenz: brauchbar=False,
    Grund "test_haengt". Das ist die Pruefung, nicht der Agenten-Lauf.
  * LOG_RUHE_S = 1 (Log-Datei bis zu 5-mal im Abstand 1 s lesen, bis sie sich nicht mehr
    aendert, damit die letzten print_timing-Zeilen nicht fehlen) - Bauchwert; Konsequenz:
    schlimmstenfalls fehlen die letzten Zeilen (Token zu klein), das Lauf-Ende wird nie
    dadurch bestimmt.
Exit-Codes: 0 Lauf gemessen (auch wenn "nicht brauchbar") | 2 Aufruf-/Fixture-Fehler |
  5 Server-/GPU-Absturz oder Server nicht erreichbar (Absturz-Regel Plan 5: anhalten,
  nichts neu starten, Hans melden) | 6 Adapter lehnte den Aufruf ab (Exit 2/3/5 des Adapters).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))
import wurzeln  # noqa: E402  (Papier-Wurzel und abgeleitete Orte)
from start_hilfe import verborgen_kwargs

PLAN_DIR = Path(wurzeln.papier_basis()) / "docs" / "belege" / "tempo_1169"
ADAPTER = REPO / "scripts" / "cli_adapter.py"
ROLLE_QUELLE = REPO / ".opencode" / "agent" / "ks-maschine.md"
# Beide liegen NEBEN dem System-Ort (Elternordner von wurzeln.systemorte().system_ort).
_NEBEN_DEM_ORT = Path(wurzeln.systemorte().system_ort).parent
ARBEITS_WURZEL = _NEBEN_DEM_ORT / "ks_tempo_1169"
ARBEITS_PRAEFIX = "ks_tempo_1169"
SERVER_LOG_STANDARD = _NEBEN_DEM_ORT / "modelle/prism-server/b10754/server_qwen.log"
ENDPUNKT_STANDARD = "http://127.0.0.1:8080/v1"
MODELL_STANDARD = {"pi": "qwen-lokal/qwen", "opencode": "qwen/qwen"}
AUFGABEN = ("a1", "a2", "a3", "a4")
HTTP_TIMEOUT_S = 30
TEST_TIMEOUT_S = 120
LOG_RUHE_S = 1
LOG_RUHE_MAX = 5
EX_OK, EX_USAGE, EX_ABSTURZ, EX_ADAPTER = 0, 2, 5, 6


class Abbruch(Exception):
    """Lauter Abbruch mit Exit-Code (kein stiller Rueckfall)."""

    def __init__(self, text, code=EX_USAGE):
        super().__init__(text)
        self.code = code


# ------------------------------------------------------------------ Pruefsummen

def sha256_datei(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(pfad):
    """sha256 mit CRLF -> LF (Textdateien der Fixtures/Prompts).

    Grund: Der CI-Checkout auf Windows wandelt per git (text=auto) LF in CRLF um; derselbe Inhalt
    muss dieselbe Pruefsumme geben, beim Einfrieren wie bei der Pruefung im Arbeitsordner.
    Nur fuer reine Textdateien verwenden (Rolle/opencode.json bleiben beim Rohhash)."""
    return hashlib.sha256(Path(pfad).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _zaehlt(rel):
    teile = rel.parts
    return "__pycache__" not in teile and rel.suffix != ".pyc"


def ordner_manifest_sha(ordner):
    """sha256 ueber 'relativer/Pfad:sha256' aller Dateien (sortiert, ohne __pycache__)."""
    ordner = Path(ordner)
    zeilen = []
    for p in sorted(ordner.rglob("*")):
        if p.is_file() and _zaehlt(p.relative_to(ordner)):
            zeilen.append("%s:%s" % (p.relative_to(ordner).as_posix(), sha256_text(p)))
    return hashlib.sha256("\n".join(zeilen).encode("utf-8")).hexdigest(), len(zeilen)


def lade_json(pfad):
    try:
        return json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Abbruch("%s nicht lesbar: %s" % (pfad, e))


def einfrieren(plan_dir=PLAN_DIR):
    """Schreibt fixture_pruefsummen.json (Ordner-Summe + Summe je geschuetzter Datei)."""
    plan_dir = Path(plan_dir)
    schl = lade_json(plan_dir / "schluessel.json")
    aus = {}
    for a in AUFGABEN:
        ordner = plan_dir / "aufgaben" / a
        if not ordner.is_dir():
            raise Abbruch("Fixture fehlt: %s" % ordner)
        sha, n = ordner_manifest_sha(ordner)
        dateien = {}
        for rel in schl[a]["geschuetzt"]:
            p = ordner / rel
            if not p.is_file():
                raise Abbruch("geschuetzte Datei fehlt: %s" % p)
            dateien[rel] = sha256_text(p)
        prompt = plan_dir / "prompts" / ("%s.txt" % a)
        if not prompt.is_file():
            raise Abbruch("Prompt fehlt: %s" % prompt)
        aus[a] = {"fixture_sha256": sha, "dateien_anzahl": n, "dateien": dateien,
                  "prompt_sha256": sha256_text(prompt)}
    ziel = plan_dir / "fixture_pruefsummen.json"
    ziel.write_text(json.dumps(aus, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return aus, ziel


# ------------------------------------------------------------------ Arbeitsordner

def opencode_json(modell, endpunkt, fenster):
    """opencode.json des Arbeitsordners: Provider auf den lokalen Server, Rechte offen.

    Form wie gobias_messung.py:1630-1646 (npm @ai-sdk/openai-compatible, output 32768),
    aber limit.context = Server-Fenster statt fest 204800 (Plan 4a Punkt 1). Rechte
    edit/bash = allow, weil A1/A2 schreiben und Tests starten muessen; ob headless nichts
    auf 'ask' haengen bleibt, prueft die Vorprobe P1 (Plan 7b).
    """
    if "/" not in modell:
        raise Abbruch("--modell fuer opencode braucht die Form anbieter/modell: %r" % modell)
    anbieter, mid = modell.split("/", 1)
    return {
        "$schema": "https://opencode.ai/config.json",
        "provider": {anbieter: {
            "npm": "@ai-sdk/openai-compatible", "name": "Lokal %s" % anbieter,
            "options": {"baseURL": endpunkt, "apiKey": "lokal"},
            "models": {mid: {"name": mid, "limit": {"context": int(fenster), "output": 32768},
                             "tool_call": True}}}},
        "permission": {"edit": "allow", "bash": "allow"},
    }


def pruefe_wurzel(wurzel):
    wurzel = Path(wurzel)
    if wurzel.name != ARBEITS_PRAEFIX:
        raise Abbruch("Arbeits-Wurzel muss auf '%s' enden (Plan 4 Schritt 8): %s"
                      % (ARBEITS_PRAEFIX, wurzel))
    try:
        wurzel.resolve().relative_to(REPO.resolve())
    except ValueError:
        return wurzel
    raise Abbruch("Arbeits-Wurzel darf nicht im Repo liegen: %s" % wurzel)


def baue_arbeitsordner(aufgabe, harness, lauf_id, wurzel, fenster, endpunkt, modell,
                       plan_dir=PLAN_DIR, rolle_quelle=ROLLE_QUELLE):
    """Fixture kopieren, fixture_sha256 ziehen, DANACH Rolle/opencode.json hineinlegen."""
    plan_dir = Path(plan_dir)
    wurzel = pruefe_wurzel(wurzel)
    frozen_pfad = plan_dir / "fixture_pruefsummen.json"
    if not frozen_pfad.is_file():
        raise Abbruch("fixture_pruefsummen.json fehlt - zuerst `tempo_lauf.py einfrieren` "
                      "(Fixtures vor der ersten Messung einfrieren, Plan 2)")
    frozen = lade_json(frozen_pfad)
    quelle = plan_dir / "aufgaben" / aufgabe
    lauf_dir = wurzel / lauf_id
    if lauf_dir.exists():
        raise Abbruch("Lauf-Ordner existiert schon (wird nie ueberschrieben): %s" % lauf_dir)
    ws = lauf_dir / "ws"
    lauf_dir.mkdir(parents=True)
    shutil.copytree(quelle, ws, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    fixture_sha, _ = ordner_manifest_sha(ws)
    if fixture_sha != frozen[aufgabe]["fixture_sha256"]:
        raise Abbruch("fixture_sha256 der Kopie %s weicht von den eingefrorenen Pruefsummen ab "
                      "(Fixture nach dem Einfrieren geaendert?)" % fixture_sha)
    info = {"lauf_dir": lauf_dir, "ws": ws, "fixture_sha256": fixture_sha,
            "rolle_sha256": None, "opencode_json_sha256": None,
            "agent": None, "system_prompt_extra": None}
    prompt = lauf_dir / "prompt.txt"
    quell_prompt = plan_dir / "prompts" / ("%s.txt" % aufgabe)
    if sha256_text(quell_prompt) != frozen[aufgabe]["prompt_sha256"]:
        raise Abbruch("Prompt %s weicht von den eingefrorenen Pruefsummen ab (neu einfrieren?)"
                      % quell_prompt)
    shutil.copyfile(quell_prompt, prompt)
    info["prompt"] = prompt
    if harness == "opencode":
        rolle = ws / ".opencode" / "agent" / "ks-maschine.md"
        rolle.parent.mkdir(parents=True, exist_ok=True)
        rolle.write_bytes(Path(rolle_quelle).read_bytes())
        if sha256_datei(rolle) != sha256_datei(rolle_quelle):
            raise Abbruch("Rollendatei im Arbeitsordner != Quelle (Plan 4 Schritt 3)")
        info["rolle_sha256"] = sha256_datei(rolle)
        oj = ws / "opencode.json"
        oj.write_text(json.dumps(opencode_json(modell, endpunkt, fenster),
                                 ensure_ascii=False, indent=2), encoding="utf-8")
        info["opencode_json_sha256"] = sha256_datei(oj)
        info["agent"] = "ks-maschine"
    else:
        info["system_prompt_extra"] = "AGENTS.md (Kern, vom Adapter angehaengt, cli_adapter.py:1604-1608)"
    return info


def adapter_argv(harness, modell, prompt, ws):
    """Festgelegter Aufruf (Plan 4 Schritt 4): kein --rolle, kein --effort, kein --timeout."""
    from modellkarte import ausnahme_argumente
    return [sys.executable, str(ADAPTER), "run", "--cli", harness, "--model", modell,
            "--prompt-file", str(prompt), "--workspace-root", str(ws),
            "--erlaube-datei-schreiben",
            # W1c-E1 (#1502): reines Mitschrift-Etikett, aendert den Lauf nicht.
            "--lauf-rolle", "messung"] + ausnahme_argumente(
                "messung", harness, modell, "Tempo-Bench: lokale Modellgeschwindigkeit messen")


# ------------------------------------------------------------------ Brauchbarkeit

MD_ZEICHEN = re.compile(r"[*`_#]")
BEFUNDE_KOPF = re.compile(r"^\W*BEFUNDE[ \t]*:[ \t]*(.*?)[ \t]*$", re.I)
LISTEN_MARKE = re.compile(r"^\s*(?:[-•]|\*(?=\s)|\d{1,2}[.)])\s*")
# Eintrag: "Zeile 34: ..." / "Zeile 72-74: ..." / "Zeile 72 bis 74: ..." / "Zeile 84 - ...".
# Trenner nach der Zeilenangabe: Doppelpunkt oder Strich (tolerant, damit kein Eintrag verloren geht).
BEFUND_ZEILE = re.compile(
    r"^\s*(?:Zeile|Z\.)\s*(\d{1,4})(?:\s*(?:-|–|—|bis)\s*(\d{1,4}))?\s*(?::|-|–|—)", re.I)
BEREICH_MAX = 50


def _ohne_markdown(zeile):
    return MD_ZEICHEN.sub("", zeile)


def lese_befunde(antwort):
    """Fester Block am Ende der A3-Antwort (Audit-Runden 2 und 3): 'BEFUNDE:' dann je Zeile
    '- Zeile <n>: <Grund>' bzw. 'BEFUNDE: keine'. Freier Text wird NICHT gelesen.

    Markdown (`*`, `` ` ``, `_`, `#`) wird vor dem Abgleich entfernt. Ein Bereich 'Zeile 72-74'
    (Bindestrich, Gedankenstrich, 'bis') wird in Einzelzeilen aufgeloest. Blockende (eindeutig):
    die erste nicht-leere Nicht-Listenzeile NACH mindestens einem Eintrag (Leerzeilen im Block werden uebersprungen); Fliesstext danach
    gehoert nicht dazu. Eine Listenzeile im Block, die sich nicht lesen laesst, ist ein
    Formatfehler (kein stilles Kuerzen). Tolerant gelesen wird 'Zeile 84 - Grund' (Strich statt
    Doppelpunkt), weil die Zeilennummer eindeutig ist und so kein Eintrag verloren geht.

    -> sortierte Liste der Zeilennummern (leer bei 'keine') oder None = format_fehlt.
    Es gilt der LETZTE 'BEFUNDE:'-Kopf der Antwort.
    """
    zeilen = antwort.splitlines()
    kopf_nr = None
    for i, z in enumerate(zeilen):
        if BEFUNDE_KOPF.match(_ohne_markdown(z)):
            kopf_nr = i
    if kopf_nr is None:
        return None
    rest = BEFUNDE_KOPF.match(_ohne_markdown(zeilen[kopf_nr])).group(1).strip()
    if re.fullmatch(r"keine\.?", rest, re.I):
        return []
    if rest:
        return None
    nummern, eintraege = [], 0
    for z in zeilen[kopf_nr + 1:]:
        if not z.strip():
            continue                          # Leerzeilen sind im Block egal (Audit-Runde 4)
        marke = LISTEN_MARKE.match(z)
        if not marke:
            if eintraege:
                break
            return None
        m = BEFUND_ZEILE.match(_ohne_markdown(z[marke.end():]))
        if not m:
            return None                       # unlesbarer Eintrag = format_fehlt
        von = int(m.group(1))
        bis = int(m.group(2)) if m.group(2) else von
        if bis <= von:
            bis = von                         # "84 - 3: zu klein": nur die erste Zahl ist die Zeile
        elif bis - von > BEREICH_MAX:
            return None
        nummern.extend(range(von, bis + 1))
        eintraege += 1
    return sorted(set(nummern)) if eintraege else None


def _naechste_stelle(zeile, schl, toleranz):
    """Naechstgelegene Stelle (echter Fehler ODER Attrappe) innerhalb der Toleranz.

    Bei gleichem Abstand gewinnt die Attrappe. -> (id, ist_fehler) oder None.
    """
    kandidaten = [(abs(zeile - f["zeile"]), 1, f["id"], True) for f in schl["fehler"]]
    kandidaten += [(abs(zeile - x["zeile"]), 0, x["id"], False) for x in schl.get("attrappen", [])]
    kandidaten = [k for k in kandidaten if k[0] <= toleranz]
    if not kandidaten:
        return None
    k = min(kandidaten)
    return k[2], k[3]


def zaehle_pruefung(antwort, schluessel_a3, toleranz=2):
    """A3: jede im BEFUNDE-Block gelistete Zeile gegen die naechste Stelle (+-2, Attrappe vor
    Fehler bei Gleichstand): echter Fehler = Fang, Attrappe = Fehlalarm (einmal je Attrappe),
    fremde Zeilen = Fehlalarm, wobei fremde Zeilen mit Abstand <= Toleranz EINE Stelle sind.
    Block fehlt/unlesbar -> format_fehlt=True."""
    zeilen = lese_befunde(antwort)
    if zeilen is None:
        return {"format_fehlt": True, "befunde": None, "faenge": [], "stelle_pruefen": [],
                "fehlalarme": [], "fehlalarm_anzahl": 0}
    faenge, attrappen, fremde = set(), set(), []
    for z in zeilen:
        stelle = _naechste_stelle(z, schluessel_a3, toleranz)
        if stelle and stelle[1]:
            faenge.add(stelle[0])
        elif stelle:
            attrappen.add(stelle[0])
        else:
            fremde.append(z)
    cluster = []
    for z in fremde:                          # zeilen ist sortiert
        if cluster and z - cluster[-1][-1] <= toleranz:
            cluster[-1].append(z)
        else:
            cluster.append([z])
    alarm = sorted(attrappen) + ["zeile_%d" % c[0] for c in cluster]
    return {"format_fehlt": False, "befunde": zeilen, "faenge": sorted(faenge),
            "stelle_pruefen": [], "fehlalarme": alarm, "fehlalarm_anzahl": len(alarm)}


def bewerte_pruefung(antwort, schl):
    z = zaehle_pruefung(antwort, schl)
    if z["format_fehlt"]:
        return False, "format_fehlt", z
    n, f, o = len(z["faenge"]), z["fehlalarm_anzahl"], len(z["stelle_pruefen"])
    if f > schl["max_fehlalarme"]:
        return False, "zu_viele_fehlalarme(%d)" % f, z
    if n >= schl["min_faenge"]:
        return True, "faenge=%d,fehlalarme=%d" % (n, f), z
    if n + o >= schl["min_faenge"]:
        return None, "offen: faenge=%d, stelle_pruefen=%d (Router entscheidet)" % (n, o), z
    return False, "faenge=%d,stelle_pruefen=%d" % (n, o), z


def bewerte_stichworte(antwort, schl):
    belege, treffer = {}, 0
    for s in schl["stichworte"]:
        m = re.search(s["regex"], antwort, re.I)
        belege[s["id"]] = antwort[max(0, m.start() - 40): m.end() + 40].replace("\n", " ") if m else None
        treffer += 1 if m else 0
    det = {"treffer": treffer, "belege": belege}
    if treffer >= schl["min_treffer"]:
        return True, "treffer=%d/4" % treffer, det
    if treffer == schl["grenzfall_treffer"]:
        return None, "offen: treffer=%d/4 (Grenzfall, Router entscheidet)" % treffer, det
    return False, "treffer=%d/4" % treffer, det


def geschuetzt_geprueft(ws, schl_a, frozen_a):
    """Namen geaenderter/fehlender geschuetzter Dateien (Plan 2: Pruefsumme)."""
    geaendert = []
    for rel in schl_a["geschuetzt"]:
        p = Path(ws) / rel
        if not p.is_file() or sha256_text(p) != frozen_a["dateien"][rel]:
            geaendert.append(rel)
    return geaendert


def fuehre_tests_aus(ws, timeout=TEST_TIMEOUT_S):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        cp = subprocess.run([sys.executable, "-m", "unittest"], cwd=str(ws), env=env,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, 0, "test_haengt"
    m = re.search(r"Ran (\d+) tests?", cp.stderr + cp.stdout)
    return cp.returncode, int(m.group(1)) if m else 0, (cp.stderr + cp.stdout)[-600:]


def pruefe_brauchbar(aufgabe, ws, antwort, schluessel, frozen, test_lauf=fuehre_tests_aus):
    """-> (brauchbar True|False|None, grund, details). None = offen, Router entscheidet."""
    schl, fz = schluessel[aufgabe], frozen[aufgabe]
    geaendert = geschuetzt_geprueft(ws, schl, fz)
    if geaendert:
        return False, "geschuetzte_datei_geaendert:" + ",".join(geaendert), {"geaendert": geaendert}
    if schl["art"] == "test":
        rc, n, ausgabe = test_lauf(ws)
        det = {"tests_gelaufen": n, "test_ausgabe_ende": ausgabe}
        if rc is None:
            return False, "test_haengt", det
        if n < schl["min_tests"]:
            return False, "zu_wenige_tests(%d<%d)" % (n, schl["min_tests"]), det
        return (rc == 0), ("tests_gruen" if rc == 0 else "tests_rot(rc=%d)" % rc), det
    if schl["art"] == "pruefung":
        return bewerte_pruefung(antwort, schl)
    if schl["art"] == "stichworte":
        return bewerte_stichworte(antwort, schl)
    raise Abbruch("unbekannte Pruef-Art im Schluessel: %s" % schl["art"])


# ------------------------------------------------------------------ Server-Log (llama.cpp)

RE_PROMPT = re.compile(r"task (\d+) \| prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens")
RE_EVAL = re.compile(r"task (\d+) \|\s+eval time =\s*([\d.]+) ms /\s*(\d+) tokens")
RE_RELEASE = re.compile(r"task (\d+) \| stop processing: n_tokens = (\d+), truncated = (\d+)")
RE_FSIM = re.compile(r"f_sim_best = ([\d.]+)")
RE_VOLL = re.compile(r"forcing full prompt re-processing")
RE_UEBERLAUF = re.compile(r"exceeds? the available context size|exceed_context|exceeds.*context", re.I)
RE_FATAL = re.compile(
    r"CUDA error|cudaError|illegal memory access|out of memory|GGML_ASSERT|device lost|"
    r"unrecoverable|access violation|segmentation fault|abort\(\)|failed to allocate", re.I)
RE_FENSTER = re.compile(r"n_ctx_slot = (\d+)")
RE_STARTZEILE = re.compile(r"^\ufeff?==== Start .*$", re.M)
AUSZUG_MUSTER = re.compile(
    r"prompt eval time|\|\s+eval time|total time|stop processing|get_availabl|"
    r"load_model|llama_server: (?:model loaded|listening)|forcing full|graphs reused|"
    r"memory|VRAM|MiB|CUDA error|out of memory|GGML_ASSERT|exceed", re.I)


def parse_server_log(text):
    """Token-Summen und groesster Prompt aus einem Log-Ausschnitt (ein Lauf).

    max_prompt_tokens = Maximum ueber alle Anfragen von (n_tokens beim Freigeben minus
    erzeugte Token der Anfrage) (Plan 4a Punkt 2). tokens_neu_verarbeitet = Summe der
    'prompt eval ... N tokens' (nur neu berechnete, nicht aus dem Cache).
    """
    prompt_tok, eval_tok, release, fsim = {}, {}, {}, []
    voll, trunc, ueberlauf = 0, 0, False
    for zeile in text.splitlines():
        if m := RE_PROMPT.search(zeile):
            prompt_tok[m.group(1)] = prompt_tok.get(m.group(1), 0) + int(m.group(3))
        elif m := RE_EVAL.search(zeile):
            eval_tok[m.group(1)] = eval_tok.get(m.group(1), 0) + int(m.group(3))
        if m := RE_RELEASE.search(zeile):
            release[m.group(1)] = int(m.group(2))
            if m.group(3) == "1":
                trunc += 1
        if m := RE_FSIM.search(zeile):
            fsim.append(float(m.group(1)))
        if RE_VOLL.search(zeile):
            voll += 1
        if RE_UEBERLAUF.search(zeile):
            ueberlauf = True
    prompts = [n - eval_tok.get(t, 0) for t, n in release.items()]
    return {
        "anfragen": len(release),
        "tokens_neu_verarbeitet": sum(prompt_tok.values()),
        "tokens_erzeugt": sum(eval_tok.values()),
        "max_prompt_tokens": max(prompts) if prompts else None,
        "f_sim_best_liste": fsim,
        "voll_neuverarbeitung": voll,
        "abgeschnitten": trunc,
        "ueberlauf": ueberlauf or trunc > 0,
    }


def log_fatal(text):
    return [z.strip()[:200] for z in text.splitlines() if RE_FATAL.search(z)][:5]


def log_auszug(text):
    return [z for z in text.splitlines() if AUSZUG_MUSTER.search(z)
            and "prompt processing, n_tokens" not in z]


def letzte_startzeile(pfad):
    try:
        daten = Path(pfad).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    treffer = RE_STARTZEILE.findall(daten)
    return treffer[-1].lstrip("\ufeff") if treffer else None


def lese_log_ab(pfad, offset):
    """Log ab Byte-Offset; wartet, bis die Datei sich nicht mehr aendert (LOG_RUHE_S)."""
    pfad, groesse = Path(pfad), None
    for _ in range(LOG_RUHE_MAX):
        neu = pfad.stat().st_size
        if neu == groesse:
            break
        groesse = neu
        time.sleep(LOG_RUHE_S)
    with open(pfad, "rb") as f:
        f.seek(offset)
        return f.read().decode("utf-8", errors="replace")


# ------------------------------------------------------------------ vLLM /metrics

def parse_metrics(text):
    """Summe je Zaehlername (alle Label-Reihen) aus dem Prometheus-Text."""
    summen = {}
    for zeile in text.splitlines():
        if zeile.startswith("#") or not zeile.strip():
            continue
        m = re.match(r"^([A-Za-z_:][A-Za-z0-9_:]*)(?:\{[^}]*\})?\s+([-+0-9.eE]+|NaN|[+-]Inf)\s*$", zeile)
        if m:
            try:
                summen[m.group(1)] = summen.get(m.group(1), 0.0) + float(m.group(2))
            except ValueError:
                pass
    return summen


def metrics_delta(vorher, nachher):
    """vLLM-Tokens aus Vorher/Nachher-Differenz (Plan 5b). Fehlende Zaehler = benannte Luecke."""
    luecken = []
    aus = {"tokens_neu_verarbeitet": None, "tokens_erzeugt": None}
    p, g = "vllm:prompt_tokens_total", "vllm:generation_tokens_total"
    if vorher is None or nachher is None:
        return aus, ["vLLM /metrics nicht lesbar (Token-Zaehlung entfaellt)"]
    if p in vorher and p in nachher and g in vorher and g in nachher:
        prompt = nachher[p] - vorher[p]
        erzeugt = nachher[g] - vorher[g]
        treffer = None
        h = "vllm:prefix_cache_hits_total"
        if h in vorher and h in nachher:
            treffer = nachher[h] - vorher[h]
        aus["tokens_erzeugt"] = int(erzeugt)
        aus["tokens_neu_verarbeitet"] = int(prompt - treffer) if treffer is not None else None
        aus["tokens_prompt_gesamt"] = int(prompt)
        if treffer is None:
            luecken.append("vLLM: Prefix-Cache-Zaehler fehlt - tokens_neu_verarbeitet nur als "
                           "tokens_prompt_gesamt (inkl. Cache-Treffer) bekannt")
    else:
        luecken.append("vLLM: Zaehler %s/%s nicht in /metrics (Namen in der Vorprobe pruefen)" % (p, g))
    luecken.append("vLLM: max_prompt_tokens je Anfrage nur mit aktiviertem Request-Log "
                   "(Flagname offen, Plan 5b) - nicht erfasst")
    return aus, luecken


# ------------------------------------------------------------------ Umgebung (Netz, GPU)

def http_text(url):
    with urllib.request.urlopen(url, timeout=HTTP_TIMEOUT_S) as r:  # noqa: S310 - Benchmark-Endpunkt aus eigener CLI-Konfiguration
        return r.status, r.read().decode("utf-8", errors="replace")


def basis_url(endpunkt):
    return re.sub(r"/v1/?$", "", endpunkt.rstrip("/"))


def server_gesund(endpunkt, http=http_text):
    try:
        status, _ = http(basis_url(endpunkt) + "/health")
        return status == 200
    except Exception:  # noqa: BLE001 - jeder Fehler heisst "nicht erreichbar"
        return False


def vram_mib(run=subprocess.run):
    """Belegter GPU-Speicher in MiB; JEDER nvidia-smi-Fehler ist ein Halt (Plan 5)."""
    try:
        cp = run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                 capture_output=True, text=True, timeout=HTTP_TIMEOUT_S)
        if cp.returncode != 0:
            raise Abbruch("nvidia-smi Exit %d: %s - Reihe anhalten, nichts neu starten, Hans melden"
                          % (cp.returncode, cp.stderr.strip()[:200]), EX_ABSTURZ)
        return int(cp.stdout.strip().splitlines()[0])
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise Abbruch("nvidia-smi nicht auswertbar (%s) - Reihe anhalten, nichts neu starten, "
                      "Hans melden" % e, EX_ABSTURZ)


# ------------------------------------------------------------------ Lauf

def adapter_ausfuehren(argv):
    """Adapter starten; Wanduhrzeit drumherum. Kein Timeout (Hans D1)."""
    t0 = time.monotonic()
    import verteiler
    cp = verteiler.lauf_vertreter(argv, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", cwd=str(REPO))
    dauer = time.monotonic() - t0
    envelope = None
    for zeile in reversed(cp.stdout.splitlines()):
        if zeile.startswith("{"):
            try:
                envelope = json.loads(zeile)
                break
            except ValueError:
                continue
    return cp.returncode, dauer, envelope, cp.stderr[-800:]


RE_UEBERLAUF_TEXT = re.compile(
    r"maximum context length|context_length_exceeded|exceeds? the (?:available )?context|"
    r"context (?:size|window|length) (?:exceeded|limit)|input is too long|prompt is too long|"
    r"too many (?:input )?tokens", re.I)


def erkenne_ueberlauf_text(env, stderr_ende=""):
    """Fenster-Ueberlauf aus der Adapter-Ausgabe (vLLM: HTTP 400 'maximum context length ...';
    llama.cpp: 'exceeds the available context size'). Container-/Server-Log wird hier NICHT gelesen."""
    meta = (env or {}).get("meta", {}) or {}
    text = " ".join(str(x or "") for x in (
        (env or {}).get("raw_output"), meta.get("strukturierter_fehler_text"),
        meta.get("stderr_tail"), meta.get("abbruch_beleg"), stderr_ende))
    return bool(RE_UEBERLAUF_TEXT.search(text))


def lese_opencode_sitzung(ws, run=subprocess.run, which=shutil.which):
    """opencode-Sitzung des Arbeitsordners nur LESEND (`session list`, `session export`), wie
    gobias_messung.py:1825-1871. -> dict(verdichtung True|False|None, tokens, werkzeug_aufrufe, luecken).

    Verdichtung = ein Teil vom Typ 'compaction' oder eine Assistenten-Nachricht mit summary=true
    im Export (Markierungsnamen aus dem opencode-Schema, an einem echten Verdichtungslauf NOCH
    NICHT belegt - deshalb steht die Luecke immer dabei). Nicht lesbar = verdichtung None + Luecke
    'nicht erkennbar' (kein stilles None).
    """
    aus = {"verdichtung": None, "tokens": None, "werkzeug_aufrufe": None, "luecken": []}
    exe = which("opencode")
    if not exe:
        aus["luecken"].append("verdichtung nicht erkennbar: opencode nicht im PATH")
        return aus
    kw = dict(cwd=str(ws), capture_output=True, text=True, encoding="utf-8", errors="replace",
              stdin=subprocess.DEVNULL)
    try:
        lst = run([exe, "session", "list", "--format", "json", "-n", "1000000000"], **kw, **verborgen_kwargs())
        ziel = os.path.normcase(os.path.normpath(str(ws)))
        ids = [x["id"] for x in json.loads(lst.stdout or "[]")
               if os.path.normcase(os.path.normpath(x.get("directory", ""))) == ziel]
        if not ids:
            aus["luecken"].append("verdichtung nicht erkennbar: keine opencode-Sitzung fuer den Arbeitsordner")
            return aus
        verdichtet, tok, tools = False, {"eingabe": 0, "ausgabe": 0, "cache_lesen": 0}, 0
        for sid in ids:
            roh = run([exe, "session", "export", sid], **kw, **verborgen_kwargs()).stdout or ""
            daten = json.loads(roh[roh.find("{"):])
            for m in daten.get("messages", []):
                info = m.get("info") or m
                if info.get("summary") is True or info.get("mode") == "compaction":
                    verdichtet = True
                if info.get("role", info.get("type")) == "assistant":
                    t = info.get("tokens") or {}
                    tok["eingabe"] += int(t.get("input") or 0)
                    tok["ausgabe"] += int(t.get("output") or 0)
                    tok["cache_lesen"] += int((t.get("cache") or {}).get("read") or 0)
                for p in m.get("content", m.get("parts", [])):
                    if p.get("type") == "compaction":
                        verdichtet = True
                    if p.get("type") == "tool":
                        tools += 1
        aus.update({"verdichtung": verdichtet, "tokens": tok, "werkzeug_aufrufe": tools})
        aus["luecken"].append("verdichtung: Marker (part 'compaction' / summary=true) an keinem echten "
                              "Verdichtungslauf belegt - Vorprobe pruefen")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        aus["verdichtung"] = None
        aus["luecken"].append("verdichtung nicht erkennbar: opencode-Sitzung nicht lesbar (%s)" % e)
    return aus


def lauf_id_neu(aufgabe, harness, stufe, konfig, wdh):
    return "%s_%s_%s_%s_w%d_%s" % (stufe, konfig, harness, aufgabe, wdh,
                                   dt.datetime.now().strftime("%Y%m%dT%H%M%S"))


def fuehre_lauf(a, aufgabe):
    plan_dir = Path(a.plan_ordner)
    schluessel = lade_json(plan_dir / "schluessel.json")
    modell = a.modell or MODELL_STANDARD[a.harness]
    lid = lauf_id_neu(aufgabe, a.harness, a.stufe, a.konfig, a.wdh)
    info = baue_arbeitsordner(aufgabe, a.harness, lid, a.arbeits_wurzel, a.fenster,
                              a.endpunkt, modell, plan_dir)
    argv = adapter_argv(a.harness, modell, info["prompt"], info["ws"])
    if a.dry_run:
        print("DRY-RUN %s: Arbeitsordner %s" % (lid, info["ws"]))
        print("  fixture_sha256=%s rolle_sha256=%s opencode_json_sha256=%s"
              % (info["fixture_sha256"], info["rolle_sha256"], info["opencode_json_sha256"]))
        print("  Adapter-Aufruf (nicht ausgefuehrt):")
        print("  " + shlex.join(argv))
        return EX_OK
    frozen = lade_json(plan_dir / "fixture_pruefsummen.json")
    llama = a.server_art == "llamacpp"
    if not server_gesund(a.endpunkt):
        raise Abbruch("Server %s antwortet nicht auf /health - NICHT neu starten, Hans melden"
                      % a.endpunkt, EX_ABSTURZ)
    vram0 = vram_mib()
    luecken = []
    log_offset = metrics0 = None
    if llama:
        log_offset = Path(a.server_log).stat().st_size
    else:
        try:
            metrics0 = parse_metrics(http_text(basis_url(a.endpunkt) + "/metrics")[1])
        except Exception as e:  # noqa: BLE001
            luecken.append("vLLM /metrics vorher nicht lesbar: %s" % e)
    start_iso = dt.datetime.now().isoformat(timespec="seconds")
    rc, dauer, env, stderr_ende = adapter_ausfuehren(argv)
    meta = (env or {}).get("meta", {})
    antwort = (env or {}).get("raw_output", "") or ""
    (info["lauf_dir"] / "antwort.txt").write_text(antwort, encoding="utf-8")
    vram1 = vram_mib()
    gesund_nachher = server_gesund(a.endpunkt)
    log_text, absturz = "", []
    if llama:
        log_text = lese_log_ab(a.server_log, log_offset)
        tok = parse_server_log(log_text)
        absturz = log_fatal(log_text)
        fenster_log = RE_FENSTER.findall(Path(a.server_log).read_text(
            encoding="utf-8", errors="replace"))
        tok["fenster_server"] = int(fenster_log[-1]) if fenster_log else None
    else:
        try:
            metrics1 = parse_metrics(http_text(basis_url(a.endpunkt) + "/metrics")[1])
        except Exception as e:  # noqa: BLE001
            metrics1 = None
            luecken.append("vLLM /metrics nachher nicht lesbar: %s" % e)
        tok, mluecken = metrics_delta(metrics0, metrics1)
        luecken.extend(mluecken)
        tok.update({"anfragen": None, "max_prompt_tokens": None, "f_sim_best_liste": [],
                    "ueberlauf": False, "fenster_server": None})
        luecken.append("vLLM-Ueberlauf nur aus der Adapter-Ausgabe erkennbar (HTTP 400 'maximum "
                       "context length'); Container-Log wird nicht gelesen")
    tok["ueberlauf"] = bool(tok.get("ueberlauf")) or erkenne_ueberlauf_text(env, stderr_ende)
    sitzung = {"verdichtung": None, "tokens": None, "werkzeug_aufrufe": None, "luecken": []}
    if a.harness == "opencode":
        sitzung = lese_opencode_sitzung(info["ws"])
        luecken.extend(sitzung["luecken"])
    if not gesund_nachher:
        absturz.append("Server antwortet nach dem Lauf nicht mehr auf /health")
    brauchbar, grund, det = pruefe_brauchbar(aufgabe, info["ws"], antwort, schluessel, frozen)
    spur = meta.get("pi_werkzeug_spur")
    satz = {
        "lauf_id": lid, "gewertet": not a.aufwaermen, "aufgabe": aufgabe, "wdh": a.wdh,
        "harness": a.harness, "stufe": a.stufe, "konfig": a.konfig, "modell": modell,
        "server_art": a.server_art, "endpunkt": a.endpunkt, "start": start_iso,
        "fixture_sha256": info["fixture_sha256"], "rolle_sha256": info["rolle_sha256"],
        "opencode_json_sha256": info["opencode_json_sha256"], "agent": info["agent"],
        "system_prompt_extra": info["system_prompt_extra"],
        "server_argumente": a.server_argumente or (letzte_startzeile(a.server_log) if llama else None),
        "fenster_angegeben": a.fenster, "fenster_server": tok.get("fenster_server"),
        "dauer_s": round(dauer, 2), "adapter_dauer_s": meta.get("duration_s"),
        "returncode": rc, "run_status": meta.get("run_status"),
        "abbruch_grund": meta.get("abbruch_grund"),
        "brauchbar": brauchbar, "brauchbar_grund": grund, "brauchbar_details": det,
        "tokens_neu_verarbeitet": tok.get("tokens_neu_verarbeitet"),
        "tokens_erzeugt": tok.get("tokens_erzeugt"),
        "max_prompt_tokens": tok.get("max_prompt_tokens"), "anfragen": tok.get("anfragen"),
        "f_sim_best_liste": tok.get("f_sim_best_liste"),
        "voll_neuverarbeitung": tok.get("voll_neuverarbeitung"),
        "ueberlauf": tok.get("ueberlauf"),
        "verdichtung": sitzung["verdichtung"],     # None nur mit Eintrag in luecken (opencode) bzw. pi: n/a
        "opencode_tokens": sitzung["tokens"],      # Gegenprobe zu den Server-Zahlen
        "werkzeug_aufrufe": len(spur) if isinstance(spur, list) else sitzung["werkzeug_aufrufe"],
        "vram_start_mib": vram0, "vram_ende_mib": vram1,
        "arbeitsordner": str(info["ws"]), "antwort_datei": str(info["lauf_dir"] / "antwort.txt"),
        "absturz": absturz or None,
        "luecken": luecken,
        "stderr_ende": stderr_ende[-300:] if rc != 0 else None,
    }
    aus = Path(a.ausgabe_ordner)
    aus.mkdir(parents=True, exist_ok=True)
    with open(aus / ("%s_%s_%s.jsonl" % (a.stufe, a.konfig, a.harness)), "a", encoding="utf-8") as f:
        f.write(json.dumps(satz, ensure_ascii=False) + "\n")
    if llama:
        with open(aus / ("%s_%s_server_auszug.log" % (a.stufe, a.konfig)), "a", encoding="utf-8") as f:
            f.write("# %s\n%s\n" % (lid, "\n".join(log_auszug(log_text))))
    print("%s dauer=%.1fs run_status=%s brauchbar=%s (%s) neu=%s erzeugt=%s max_prompt=%s"
          % (lid, dauer, satz["run_status"], brauchbar, grund, satz["tokens_neu_verarbeitet"],
             satz["tokens_erzeugt"], satz["max_prompt_tokens"]))
    for l in satz["luecken"] or []:
        print("LUECKE: " + l, file=sys.stderr)
    if absturz:
        raise Abbruch("ABSTURZ/SERVER-TOD erkannt (%s) - Messreihe ANHALTEN, NICHTS neu starten, "
                      "Hans melden (Plan Abschnitt 5, Fall 1). Lauf-Satz ist geschrieben."
                      % "; ".join(absturz), EX_ABSTURZ)
    if rc in (2, 3, 5):
        raise Abbruch("Adapter lehnte den Aufruf ab (Exit %d): %s" % (rc, stderr_ende[-300:]), EX_ADAPTER)
    return EX_OK


def cmd_lauf(a):
    if a.fenster is None or a.fenster < 1024:
        raise Abbruch("--fenster (Server-Fenster in Token, >= 1024) ist Pflicht: es steht im "
                      "Lauf-Kopf und setzt opencode limit.context (Plan 4a)")
    pruefe_wurzel(a.arbeits_wurzel)
    liste = AUFGABEN if a.aufgabe == "alle" else (a.aufgabe,)
    for aufgabe in liste:
        code = fuehre_lauf(a, aufgabe)
        if code != EX_OK:
            return code
    return EX_OK


# ------------------------------------------------------------------ Auswertung

def lade_saetze(pfade):
    saetze = []
    for p in pfade:
        p = Path(p)
        dateien = sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
        for d in dateien:
            for zeile in d.read_text(encoding="utf-8").splitlines():
                if zeile.strip():
                    saetze.append(json.loads(zeile))
    return saetze


def _summe_oder_none(saetze, feld):
    """Summe, aber None, sobald ein Lauf den Wert nicht hat (kein stilles Aufsummieren als 0)."""
    werte = [s.get(feld) for s in saetze]
    return None if (not werte or any(w is None for w in werte)) else sum(werte)


def _tok_text(wert, fehlend):
    return "unbekannt (%d fehlen)" % fehlend if wert is None else str(wert)


def zelle_kennzahlen(saetze):
    """Median je Zelle = Median ueber die Aufgaben der Mittelwerte ihrer Wiederholungen."""
    gewertet = [s for s in saetze if s.get("gewertet", True)]
    # Plan 4a Punkt 3: ueberlauf/verdichtung zaehlen weder als brauchbar noch als Lauffehler und
    # gehen in KEINE Kennzahl der Entscheidungsregeln ein (nur in die Ausschluss-Zahl).
    zeit_basis = [s for s in gewertet if not s.get("ueberlauf") and not s.get("verdichtung")]
    je_aufgabe = {}
    for s in zeit_basis:
        je_aufgabe.setdefault(s["aufgabe"], []).append(s["dauer_s"])
    mittel = {a: statistics.mean(v) for a, v in je_aufgabe.items()}
    zeiten = [s["dauer_s"] for s in zeit_basis]
    return {
        "laeufe": len(gewertet),
        "aufgaben": sorted(mittel),
        "median_s": statistics.median(mittel.values()) if mittel else None,
        "min_s": min(zeiten) if zeiten else None,
        "max_s": max(zeiten) if zeiten else None,
        "brauchbar_ja": sum(1 for s in zeit_basis if s.get("brauchbar") is True),
        "brauchbar_offen": sum(1 for s in zeit_basis if s.get("brauchbar") is None),
        "ausgeschlossen_ueberlauf_verdichtung": len(gewertet) - len(zeit_basis),
        # Formatfehler (A3-Block fehlt) getrennt von Inhaltsfehlern ausweisen (Audit-Runde 2)
        "format_fehlt": sum(1 for s in zeit_basis if s.get("brauchbar_grund") == "format_fehlt"),
        # fehlende Token-Werte sind "unbekannt" (None + Anzahl), nie 0 (Audit-Punkt 7)
        "tokens_neu": _summe_oder_none(gewertet, "tokens_neu_verarbeitet"),
        "tokens_neu_fehlend": sum(1 for s in gewertet if s.get("tokens_neu_verarbeitet") is None),
        "tokens_erzeugt": _summe_oder_none(gewertet, "tokens_erzeugt"),
        "tokens_erzeugt_fehlend": sum(1 for s in gewertet if s.get("tokens_erzeugt") is None),
        "max_prompt_tokens": max([s["max_prompt_tokens"] for s in gewertet
                                  if s.get("max_prompt_tokens") is not None], default=None),
    }


def gruppiere(saetze):
    z = {}
    for s in saetze:
        z.setdefault((s["stufe"], s["konfig"], s["harness"]), []).append(s)
    return z


def gewinn_gegen_basis(kz, basis, schwelle_zeit=0.20, schwelle_brauchbar=1):
    """Plan Abschnitt 1: >= 20 % schneller (Median) UND Brauchbar-Zahl hoechstens 1 unter der Basis."""
    if kz["median_s"] is None or basis["median_s"] is None:
        return None, None
    delta = (basis["median_s"] - kz["median_s"]) / basis["median_s"]
    ok_zeit = delta >= schwelle_zeit
    ok_brauchbar = kz["brauchbar_ja"] >= basis["brauchbar_ja"] - schwelle_brauchbar
    return ok_zeit and ok_brauchbar, delta


def opencode_ausstieg(zellen, stufe="H1", konfigs=("M0", "L", "N"), faktor=1.5, vorsprung=2):
    """Plan 3a: raus, wenn in JEDER Denkstufe oc-Median >= 1.5 x pi-Median UND oc nicht um
    >= 2 Brauchbar-Laeufe besser als pi. Fehlen Daten: 'nicht entscheidbar'."""
    zeilen, entscheidbar, raus = [], True, True
    for k in konfigs:
        pi, oc = zellen.get((stufe, k, "pi")), zellen.get((stufe, k, "opencode"))
        if not pi or not oc or pi["median_s"] is None or oc["median_s"] is None:
            zeilen.append("%s: Daten fehlen (pi=%s, opencode=%s)" % (k, bool(pi), bool(oc)))
            entscheidbar = False
            continue
        verhaeltnis = oc["median_s"] / pi["median_s"]
        langsam = verhaeltnis >= faktor
        besser = oc["brauchbar_ja"] >= pi["brauchbar_ja"] + vorsprung
        zeilen.append("%s: pi %.1f s, opencode %.1f s, Verhaeltnis %.2f (%s %.1f), brauchbar pi %d / "
                      "opencode %d (%s)" % (k, pi["median_s"], oc["median_s"], verhaeltnis,
                                          ">=" if langsam else "<", faktor, pi["brauchbar_ja"],
                                          oc["brauchbar_ja"],
                                          "opencode klar besser" if besser else "nicht klar besser"))
        raus = raus and langsam and not besser
    if not entscheidbar:
        return None, zeilen
    return raus, zeilen


def fmt(x, nachkomma=1):
    return "-" if x is None else ("%.*f" % (nachkomma, x) if isinstance(x, float) else str(x))


def auswerten(saetze, basis=None, h1_konfigs=("M0", "L", "N")):
    zellen = {k: zelle_kennzahlen(v) for k, v in gruppiere(saetze).items()}
    z = ["# Auswertung Tempo-Messreihe #1169", "",
         "Median = Median ueber die Aufgaben der Mittelwerte der Wiederholungen (Plan 3a). "
         "Laeufe mit ueberlauf/verdichtung stehen nicht im Zeitvergleich.", "",
         "| Stufe | Konfig | Harness | Laeufe | Aufgaben | Median s | Min s | Max s | brauchbar ja | offen | "
         "ausgeschl. | Format fehlt | Tokens neu | Tokens erzeugt | max Prompt |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (stufe, konfig, harness), kz in sorted(zellen.items()):
        z.append("| %s | %s | %s | %d | %s | %s | %s | %s | %d | %d | %d | %d | %s | %s | %s |" % (
            stufe, konfig, harness, kz["laeufe"], ",".join(kz["aufgaben"]), fmt(kz["median_s"]),
            fmt(kz["min_s"]), fmt(kz["max_s"]), kz["brauchbar_ja"], kz["brauchbar_offen"],
            kz["ausgeschlossen_ueberlauf_verdichtung"], kz["format_fehlt"],
            _tok_text(kz["tokens_neu"], kz["tokens_neu_fehlend"]),
            _tok_text(kz["tokens_erzeugt"], kz["tokens_erzeugt_fehlend"]),
            fmt(kz["max_prompt_tokens"])))
    if basis:
        z += ["", "## Vergleich gegen Basis %s (Regel Plan 1: >= 20 %% schneller und Brauchbar-Zahl "
                  "hoechstens 1 unter der Basis)" % basis, ""]
        for (stufe, konfig, harness), kz in sorted(zellen.items()):
            b = zellen.get((stufe, basis, harness))
            if konfig == basis or not b:
                continue
            gewinn, delta = gewinn_gegen_basis(kz, b)
            z.append("- %s %s %s: %s Median %s s gegen %s s (%s %%), brauchbar %d gegen %d%s" % (
                stufe, konfig, harness, {True: "GEWINN", False: "kein Gewinn", None: "n/a"}[gewinn],
                fmt(kz["median_s"]), fmt(b["median_s"]),
                "-" if delta is None else "%.0f" % (delta * 100), kz["brauchbar_ja"], b["brauchbar_ja"],
                " (vorlaeufig: %d offen)" % (kz["brauchbar_offen"] + b["brauchbar_offen"])
                if kz["brauchbar_offen"] + b["brauchbar_offen"] else ""))
    raus, zeilen = opencode_ausstieg(zellen, konfigs=h1_konfigs)
    z += ["", "## opencode-Ausstiegsregel (Plan 3a, nur H1)", ""]
    z += ["- " + t for t in zeilen]
    z.append("- **Ergebnis: %s**" % {True: "opencode faellt raus (Grundfall, 100 Laeufe)",
                                     False: "opencode bleibt (Variante, 152 Laeufe)",
                                     None: "nicht entscheidbar (Daten unvollstaendig)"}[raus])
    return "\n".join(z) + "\n", zellen, raus


def cmd_auswerten(a):
    saetze = lade_saetze(a.eingabe)
    if not saetze:
        raise Abbruch("keine Lauf-Saetze gefunden in %s" % a.eingabe)
    text, _, _ = auswerten(saetze, a.basis, tuple(a.h1_konfigs.split(",")))
    if a.ausgabe:
        Path(a.ausgabe).write_text(text, encoding="utf-8")
        print("geschrieben: %s" % a.ausgabe)
    else:
        sys.stdout.write(text)
    return EX_OK


def cmd_einfrieren(a):
    aus, ziel = einfrieren(a.plan_ordner)
    for k, v in aus.items():
        print("%s fixture_sha256=%s (%d Dateien)" % (k, v["fixture_sha256"], v["dateien_anzahl"]))
    print("geschrieben: %s" % ziel)
    return EX_OK


# ------------------------------------------------------------------ CLI

def baue_parser():
    p = argparse.ArgumentParser(description="Mess-Hilfe Tempo-Messreihe #1169 (Plan: "
                                f"{wurzeln.REL_BELEGE}/tempo_1169/MESSPLAN.md).")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("lauf", help="Lauf fahren (oder --dry-run).")
    r.add_argument("--aufgabe", required=True, choices=list(AUFGABEN) + ["alle"])
    r.add_argument("--harness", required=True, choices=["pi", "opencode"])
    r.add_argument("--stufe", required=True, help="z. B. H1, H2, W64, H4, H5 (Teil des Dateinamens).")
    r.add_argument("--konfig", required=True, help="z. B. M0, L, N, K, MTP (Teil des Dateinamens).")
    r.add_argument("--wdh", type=int, default=1, help="Wiederholungsnummer.")
    r.add_argument("--fenster", type=int, help="Server-Fenster in Token (Pflicht).")
    r.add_argument("--endpunkt", default=ENDPUNKT_STANDARD,
                   help="OpenAI-kompatibler Endpunkt; fuer Health, /metrics und die opencode.json. "
                        "Der pi-Provider steht in der pi-Konfiguration und folgt diesem Wert NICHT.")
    r.add_argument("--server-art", default="llamacpp", choices=["llamacpp", "vllm"])
    r.add_argument("--modell", help="Standard: pi %s, opencode %s." % (MODELL_STANDARD["pi"],
                                                                      MODELL_STANDARD["opencode"]))
    r.add_argument("--server-log", default=str(SERVER_LOG_STANDARD), help="llama.cpp-Log (nur llamacpp).")
    r.add_argument("--server-argumente", help="Argumentliste des Servers fuer den Lauf-Satz "
                   "(Standard llamacpp: letzte '==== Start'-Zeile des Logs).")
    r.add_argument("--arbeits-wurzel", default=str(ARBEITS_WURZEL))
    r.add_argument("--plan-ordner", default=str(PLAN_DIR))
    r.add_argument("--ausgabe-ordner", default=str(PLAN_DIR / "laeufe"))
    r.add_argument("--aufwaermen", action="store_true", help="Aufwaermlauf: gewertet=false.")
    r.add_argument("--dry-run", action="store_true",
                   help="Nur Arbeitsordner bauen und den Adapter-Aufruf ausgeben; kein Server, keine GPU.")
    r.set_defaults(fn=cmd_lauf)
    e = sub.add_parser("einfrieren", help="Fixture-Pruefsummen festschreiben.")
    e.add_argument("--plan-ordner", default=str(PLAN_DIR))
    e.set_defaults(fn=cmd_einfrieren)
    w = sub.add_parser("auswerten", help="Mediane, Basisvergleich, opencode-Ausstiegsregel.")
    w.add_argument("eingabe", nargs="+", help="Lauf-JSONL-Dateien oder Ordner.")
    w.add_argument("--basis", help="Basis-Konfig fuer den Gewinn-Vergleich (z. B. M0).")
    w.add_argument("--h1-konfigs", default="M0,L,N", help="Denkstufen-Konfigs fuer Regel 3a.")
    w.add_argument("--ausgabe", help="Markdown-Datei statt Standardausgabe.")
    w.set_defaults(fn=cmd_auswerten)
    return p


def main(argv=None):
    p = baue_parser()
    a = p.parse_args(argv)
    if not getattr(a, "fn", None):
        p.print_help()
        return EX_USAGE
    try:
        return a.fn(a)
    except Abbruch as e:
        print("ABBRUCH: %s" % e, file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
