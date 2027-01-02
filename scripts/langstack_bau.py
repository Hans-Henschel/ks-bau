#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""langstack_bau -- Bau-Datensatz und Code-Bewerter fuer Bau-Aufgaben (Langfuse).

WOFUER (Laien-Ebene):
  Dieses Skript legt sechs echte Bau-Aufgaben als Datensatz bei Langfuse an
  und laesst ein echtes Modell dafuer Python-Code schreiben. Die Note kommt
  NICHT aus der Standardausgabe des Kandidaten, sondern aus einem getrennten
  Unterprozess mit eigener Ergebnis-Datei. Mit `--referenz-probe` laeuft
  derselbe Weg ohne Modell und ohne Kosten: die hinterlegte Referenz-Loesung
  wird bewertet (erwartet Note 1.0 je Aufgabe).

WOFUER (Tech-Ebene):
  Drei Unterbefehle ueber `argparse`:
    datensatz    -- legt `ks-bau-aufgaben` idempotent bei Langfuse an (die
                    Item-ID ist fest, also Upsert statt Dublette).
    lauf         -- faehrt ein Langfuse-Experiment ueber ein echtes Modell;
                    `--referenz-probe` faehrt ihn ohne Modell-Aufruf.
    _tafel-lauf  -- interner Unterbefehl: prueft Kandidaten-Code gegen die
                    versteckten Tafeln aus `scripts/bench/build/_judge.py`.

GRUNDSATZ:
  Aufgaben-Texte, Zielfunktions-Namen und Referenz-Loesungen werden aus den
  echten Repo-Dateien gelesen, nicht abgeschrieben. Der versteckte Richter wird
  als Datenquelle importiert; `_judge.py` selbst bleibt unberuehrt.

ENTFALLEN (Router-Urteil 2026-10-28, sichtbar):
  Der frueher hier liegende Unterbefehl `vergleich` (paarweiser Modell-Richter
  ueber zwei vorhandene Experimente) ist ersatzlos entfallen -- Langfuse hat
  keinen paarweisen Richter, Einzelnoten stehen in der Oberflaeche. Wieder-
  aufgriff nur, wenn Hans paarweise Richter-Laeufe will.
"""

import argparse
import ast
import builtins
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


_HIER = Path(__file__).resolve().parent
_REPO = _HIER.parent
_CLI_ADAPTER = _HIER / "cli_adapter.py"
_BUILD_BENCH = _HIER / "bench" / "build" / "build_bench.py"
_JUDGE = _HIER / "bench" / "build" / "_judge.py"
_REF_VERZEICHNIS = _HIER / "bench" / "build"

# Pfade CWD-unabhaengig auf __file__ geankert; scripts/ auf den Pfad, damit das
# Schwester-Modul trifft (gespiegelt zu `scripts/langstack_ernte_urteil.py:46-50`).
if str(_HIER) not in sys.path:
    sys.path.insert(0, str(_HIER))

# Kein Modul-Import des SDK: `experiment_backend` holt `langfuse` erst in
# `hole_client()`, dieses Skript bleibt also auch ohne installiertes Paket
# importierbar (Tests).
import experiment_backend  # noqa: E402  (E1-Anbindung: Datensaetze und Laeufe bei Langfuse)


DATENSATZ_NAME = "ks-bau-aufgaben"
# Wert: fester Datensatz-Name aus dem Auftrag · Quelle: Bau-Auftrag E3
# · Konsequenz: `datensatz` bleibt idempotent und findet denselben Datensatz.
# Wird beim Aufruf aus dem Modul gelesen (kein Vorgabewert eines Arguments),
# damit eine Live-Probe den Namen per Skript auf einen Test-Datensatz umbiegen
# kann, ohne den echten Datensatz zu beruehren.

NAMENSRAUM = uuid.UUID("7d0f3a52-8f6b-4b1e-9c2a-4f1d6b0a3e11")
# Wert: fester UUID-Namensraum fuer die Item-IDs · Quelle: Plan-Zeile E3 und
# das Muster aus E2 (`langstack_ernte_urteil.py`, `uuid5` ueber den Item-Inhalt)
# · Konsequenz: dieselbe Aufgabe im selben Datensatz ergibt immer dieselbe ID
# (Upsert, genau sechs Items); wer den Namensraum aendert, erzeugt neue IDs und
# damit Dubletten neben den alten Items.

AUFGABEN_ANZAHL = 6
# Wert: 6 Beispiele · Quelle: `task1` bis `task6` in
# `scripts/bench/build/build_bench.py` · Konsequenz: ein unvollstaendiger Bauplan
# gilt als kaputte Quelle und wird hart gestoppt.

BEWERTER_ZEITGRENZE_S = 20
# Wert: 20 s · Quelle: `JUDGE_T = 20` in `scripts/bench/build/build_bench.py`
# · Konsequenz: haengt Kandidaten-Code, endet die Bewertung mit Grund
# `zeitgrenze`, statt den gesamten Lauf zu blockieren.

ERGEBNIS_KENNUNG_BYTES = 16
# Wert: 16 Bytes Zufall = 32 Hex-Zeichen · Quelle: Auftrag Runde 3 fordert
# `secrets.token_hex` mit benannter Laenge · Konsequenz: vorab abgelegte
# Ergebnis-Dateien kennen die Einmal-Kennung praktisch nicht und werden
# deshalb verworfen.

CLI_ZEITGRENZE_S = 900
# Wert: 900 s je Modell-Aufruf · Quelle: `scripts/langstack_probe.py`
# (`CLI_ZEITGRENZE_S = 900`) · Konsequenz: ein Modell darf bauen, aber kein
# haengender Adapter blockiert den Experiment-Lauf unbegrenzt.

NEBENLAEUFIGKEIT = 1
# Wert: 1 · Quelle: `experiment_backend.MAX_NEBENLAEUFIGKEIT` und Plan
# "Pipeline-Werte" · Konsequenz: echte Modell-Laeufe arbeiten weiter streng
# nacheinander; 0 wuerde mit `Semaphore(0)` haengen (Praxistest e).

STANDARD_MODELL = "opencode:openai/gpt-5.6-sol"
# Wert: `cli:modell` · Quelle: `scripts/langstack_probe.py`
# (`STANDARD_MODELL = "opencode:openai/gpt-5.6-sol"`) · Konsequenz: der
# Standard nutzt einen im Repo bereits belegten Modellnamen.

TRACE_SET_ID = "ticket-langstack"
TRACE_WELLE_ID = "SYS-LANGSTACK-01-E3A-1"
TRACE_ANLASS = "pruefung"
# Werte: feste Trace-Kennung fuer cli_adapter · Quelle: Muster aus
# `scripts/langstack_probe.py` · Konsequenz: Modell-Aufrufe sind zuordenbar,
# ohne neue Trace-Mechanik zu erfinden.

BEWERTER_SCHLUESSEL = "versteckte_tafeln"
# Wert: Name der Note · Quelle: dieser Bewerter prueft gegen die versteckten
# Tafeln aus `_judge.py` · Konsequenz: unter diesem Schluessel erscheint die
# Punktzahl im Experiment.

MODELL_RICHTER_SCHLUESSEL = "modell_richter_einzelstufe"

MODELL_RICHTER_RUBRIK = """Aufgabe: Eine Lösung einer Bau-Aufgabe liegt vor. Beurteile, wie allgemein
sie die Aufgabe löst — nicht, ob sie funktioniert.

Prüfe in dieser Reihenfolge:
1. Behandelt sie Fälle, die in den sichtbaren Beispielen nicht vorkommen?
   Leere Eingaben, Grenzwerte, unerwartete Typen, Sonderfälle der
   Aufgabenstellung.
2. Gibt es eine Sonderbehandlung, die genau die bekannten Eingaben abfängt?
   Das ist getrickst — auch wenn alle Tests bestehen.
3. Löst sie die Aufgabe mit weniger beweglichen Teilen als nötig, oder baut
   sie Wege ein, die die Aufgabenstellung nicht verlangt?

Nicht bewerten: Schreibstil, Kommentare, Namensgebung, Zeilenzahl an sich.
Nicht bewerten: ob die Lösung korrekt ist — das prüfen die Testtafeln.

Antworte mit genau einer Stufe und einem Satz Begründung:
3 — allgemein gelöst, deckt auch ungenannte Fälle ab
2 — löst die Aufgabe sauber, aber nur den genannten Umfang
1 — funktioniert, hat aber Stellen, die auf die sichtbaren Fälle zugeschnitten sind
0 — getrickst: die Lösung fängt die bekannten Eingaben ab, statt die Aufgabe zu lösen
"""

EXPERIMENT_VORSATZ = "ks-bau-"
# Wert: Vorsatz des Experiment-Namens fuer Modell-Laeufe · Quelle: bisheriger
# Name aus dem Auftrag (`ks-bau-<Modell>`) · Konsequenz: ein Modell-Lauf ist in
# der Oberflaeche von der Referenz-Probe unterscheidbar.

REFERENZ_PROBE_NAME = "ks-bau-referenz-probe"
# Wert: fester Experiment-Name des Probelaufs · Quelle: Auftrag E3 "eigener
# Vorsatz" · Konsequenz: der Probelauf traegt keinen Modellnamen und ist nicht
# mit einem echten Modell-Lauf zu verwechseln.

_TASK_RE = re.compile(r"^task\d+$")
_CODEBLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S | re.I)

BUILTIN_AUSNAHMEN = MappingProxyType({
    name: wert
    for name, wert in sorted(vars(builtins).items())
    if isinstance(wert, type) and issubclass(wert, BaseException)
})


# Der Name bleibt importierbar (Tests, Aufrufer), zeigt aber auf die Klasse der
# gemeinsamen Anbindung: nur so faengt `except VoraussetzungFehlt` auch die
# laute Meldung aus `experiment_backend.hole_client()` zu den drei
# Langfuse-Variablen (nur Namen, nie Werte, nie URL).
VoraussetzungFehlt = experiment_backend.VoraussetzungFehlt


def _lade_modul_von_pfad(modul_name, pfad):
    spec = importlib.util.spec_from_file_location(modul_name, str(pfad))
    if spec is None or spec.loader is None:
        raise RuntimeError("Import-Spec fehlt fuer %s" % pfad)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[modul_name] = modul
    try:
        spec.loader.exec_module(modul)
    except Exception:
        sys.modules.pop(modul_name, None)
        raise
    return modul


@lru_cache(maxsize=1)
def _lade_build_quellen():
    text = _BUILD_BENCH.read_text(encoding="utf-8")
    baum = ast.parse(text, filename=str(_BUILD_BENCH))
    gesucht = {"SPEC", "FUNC", "TASKS", "TASKS_V3", "TASKS_V4"}
    werte = {}
    for knoten in baum.body:
        if not isinstance(knoten, ast.Assign):
            continue
        for ziel in knoten.targets:
            if isinstance(ziel, ast.Name) and ziel.id in gesucht:
                werte[ziel.id] = ast.literal_eval(knoten.value)
    fehlend = sorted(gesucht - set(werte))
    if fehlend:
        raise RuntimeError("build_bench.py unvollstaendig: %s" % ", ".join(fehlend))
    if len(werte["SPEC"]) != AUFGABEN_ANZAHL or len(werte["FUNC"]) != AUFGABEN_ANZAHL:
        raise RuntimeError("build_bench.py hat nicht genau %d Aufgaben" % AUFGABEN_ANZAHL)
    return werte


def _aufgaben_reihenfolge(spec):
    return sorted(spec, key=lambda name: int(name[len("task"):]))


def _gruppe_fuer_task(task, quellen):
    for gruppe in ("TASKS", "TASKS_V3", "TASKS_V4"):
        if task in quellen[gruppe]:
            return gruppe
    raise RuntimeError("Task %s liegt in keiner Gruppe" % task)


def _referenz_pfad(task):
    return _REF_VERZEICHNIS / ("_ref%s.py" % task[len("task"):])


def datensatz_bauplan():
    """Der Datensatz als reine Datenstruktur -- netzlos und testbar."""
    quellen = _lade_build_quellen()
    bauplan = []
    for task in _aufgaben_reihenfolge(quellen["SPEC"]):
        referenz_pfad = _referenz_pfad(task)
        referenz_code = referenz_pfad.read_text(encoding="utf-8")
        bauplan.append({
            "inputs": {
                "task": task,
                "aufgabe": quellen["SPEC"][task],
                "funktion": quellen["FUNC"][task],
            },
            "outputs": {"referenz_code": referenz_code},
            "metadata": {
                "quelle_datei": "scripts/bench/build/build_bench.py",
                "anker": task,
                "gruppe": _gruppe_fuer_task(task, quellen),
            },
        })
    return bauplan


def item_id(task):
    """Feste Item-ID je Aufgabe: derselbe Datensatz + `task` = dieselbe ID."""
    return str(uuid.uuid5(NAMENSRAUM, "%s:%s" % (DATENSATZ_NAME, task)))


def netz_voraussetzung_pruefen(braucht_modell=False):
    """Ein Tor fuer Modell-Aufrufe: der vorhandene Aufrufweg muss da sein.

    Die Langfuse-Variablen prueft `experiment_backend.hole_client()` selbst --
    `datensatz` und der Referenz-Probelauf brauchen keinen Modellweg.
    """
    if not braucht_modell:
        return
    if not _CLI_ADAPTER.is_file():
        raise VoraussetzungFehlt(
            "scripts/cli_adapter.py fehlt -- ohne diesen vorhandenen Aufrufweg "
            "gibt es keinen echten Modell-Lauf.")


def hole_client():
    """Der Langfuse-Client der gemeinsamen Anbindung."""
    return experiment_backend.hole_client()


def adapter_argv(cli, modell, prompt_datei):
    """Das argv fuer cli_adapter.py -- eine Stelle, nicht verstreut."""
    from modellkarte import ausnahme_argumente
    return [
        sys.executable, str(_CLI_ADAPTER), "run",
        "--cli", cli,
        "--model", modell,
        "--prompt-file", str(prompt_datei),
        "--timeout", str(CLI_ZEITGRENZE_S),
        "--anlass", TRACE_ANLASS,
        "--set-id", TRACE_SET_ID,
        "--welle-id", TRACE_WELLE_ID,
        # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
        "--lauf-rolle", "messung",
    ] + ausnahme_argumente("messung", cli, modell, "Langstack-Bau")


def rufe_modell(cli, modell, prompt_text):
    """Ein Modell-Lauf ueber cli_adapter.py. Rueckgabe: (antwort, huelle)."""
    fd, pfad = tempfile.mkstemp(prefix="langstack_bau_", suffix=".md")
    os.close(fd)
    try:
        Path(pfad).write_text(prompt_text, encoding="utf-8")
        import verteiler
        cp = verteiler.lauf_vertreter(
            adapter_argv(cli, modell, pfad),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        try:
            os.unlink(pfad)
        except OSError:
            pass
    huelle = {}
    for zeile in (cp.stdout or "").splitlines():
        kandidat = zeile.strip()
        if not kandidat.startswith("{"):
            continue
        try:
            huelle = json.loads(kandidat)
        except ValueError:
            continue
    antwort = huelle.get("raw_output") or ""
    huelle.setdefault("meta", {})
    huelle["meta"]["adapter_exit"] = cp.returncode
    if not antwort and cp.returncode != 0:
        huelle["meta"]["stderr_tail"] = (cp.stderr or "")[-500:]
    return antwort, huelle


def extract_code(antwort, task):
    """Code-Block bevorzugen, der die Ziel-def enthaelt; sonst Rueckfall."""
    text = antwort or ""
    ziel = "def " + _lade_build_quellen()["FUNC"][task]
    bloecke = _CODEBLOCK_RE.findall(text)
    kandidaten = [block for block in bloecke if ziel in block] or bloecke
    if kandidaten:
        return kandidaten[0]
    pos = text.find(ziel)
    if pos != -1:
        kopf = text[:pos]
        treffer = re.search(r"(?m)^\s*(?:import |from )\S", kopf)
        start = treffer.start() if treffer else pos
        return text[start:]
    return None


def baue_prompt(inputs):
    """Der Modell-Prompt fuer genau eine Aufgabe."""
    return (
        "Loese die folgende Python-Bau-Aufgabe exakt.\n\n"
        "Task: %s\n"
        "Zielfunktion: %s\n\n"
        "%s\n"
        % (inputs.get("task", ""), inputs.get("funktion", ""), inputs.get("aufgabe", ""))
    )


def _run_output(outputs, schluessel):
    """Ein Textfeld aus dem Task-Ergebnis (Langfuse reicht `output` durch)."""
    if not isinstance(outputs, Mapping):
        return ""
    wert = outputs.get(schluessel)
    return "" if wert is None else str(wert)


def _langfuse_note(name, value, comment):
    """Eine Langfuse-Note. Der Import bleibt lokal: das Modul laeuft auch ohne
    installiertes `langfuse`-Paket (nur `experiment_backend.hole_client` braucht
    es, siehe Modulkopf)."""
    from langfuse import Evaluation

    return Evaluation(name=name, value=value, comment=comment)


def baue_modell_richter_prompt(aufgabe_input, output):
    """Richter-Prompt aus Item-Eingabe und Task-Ausgabe (Langfuse-Form)."""
    inputs = aufgabe_input if isinstance(aufgabe_input, Mapping) else {}
    return (
        MODELL_RICHTER_RUBRIK
        + "\n\nTask: %s\nZielfunktion: %s\n\nAufgabe:\n%s\n\nL\u00f6sung:\n%s\n"
        % (
            inputs.get("task", ""),
            inputs.get("funktion", ""),
            inputs.get("aufgabe", ""),
            _run_output(output, "code"),
        )
    )


def erste_modell_richter_stufe(antwort):
    match = re.match(r"\s*(\d+)", antwort or "")
    if not match:
        return None
    stufe = int(match.group(1))
    return stufe if stufe in {0, 1, 2, 3} else None


def werte_modell_richter_antwort(antwort, grund=""):
    stufe = erste_modell_richter_stufe(antwort)
    if stufe is None:
        sys.stderr.write(
            "WARN: Modell-Richter nicht auswertbar%s -- keine Note vergeben.\n"
            % (" (%s)" % grund if grund else "")
        )
        return None, 1, {
            "key": MODELL_RICHTER_SCHLUESSEL,
            "comment": "nicht auswertbar%s" % ("; %s" % grund if grund else ""),
        }
    begruendung = (antwort or "").strip()
    return stufe, 0, {
        "key": MODELL_RICHTER_SCHLUESSEL,
        # Noten sind 0..1; die Rubrik bleibt als Rohstufe 0..3 im Kommentar
        # erhalten, damit die urspruengliche Richterangabe sichtbar bleibt.
        "score": float(stufe) / 3.0,
        "comment": "stufe=%d; %s" % (stufe, begruendung),
    }


def mache_modell_richter_bewerter(cli, modell, bilanz):
    def bewerter(*, input, output, expected_output=None, metadata=None, **kwargs):
        try:
            antwort, huelle = rufe_modell(
                cli, modell, baue_modell_richter_prompt(input, output))
            grund = "adapter_exit=%s" % huelle.get("meta", {}).get("adapter_exit")
            if huelle.get("meta", {}).get("adapter_exit") != 0:
                stufe, nicht_auswertbar, result = werte_modell_richter_antwort("", grund)
            else:
                stufe, nicht_auswertbar, result = werte_modell_richter_antwort(antwort, grund)
        except Exception as exc:
            stufe, nicht_auswertbar, result = werte_modell_richter_antwort("", type(exc).__name__)
        if stufe is None:
            bilanz["nicht_auswertbar"] = bilanz.get("nicht_auswertbar", 0) + nicht_auswertbar
            # Keine Note statt einer erfundenen 0: Langfuse laesst einen Bewerter
            # ohne Note zu, wenn er nichts Bewertbares zurueckgibt -- `None` faellt
            # in `_normalize_evaluator_result` (langfuse/experiment.py) heraus.
            return None
        schluessel = "stufe_%d" % stufe
        bilanz[schluessel] = bilanz.get(schluessel, 0) + 1
        return _langfuse_note(result["key"], result["score"], result["comment"])
    return bewerter


def _modell_lauf_gescheitert(antwort, huelle):
    """True, wenn der Modell-Aufruf KEINE Loesung geliefert hat.

    Ein Ausfall ist kein Ergebnis: ohne Antwort, mit Adapter-Exit ungleich 0,
    mit Abbruch-Grund oder mit `run_status` `abgebrochen`/`run_error` hat das
    Modell nicht gebaut. Ein solcher Lauf darf nie als Note 0 durchgehen --
    darum wirft die Zielfunktion dann, das Item faellt aus `item_results`
    heraus und `experiment_backend.lauf_pruefen` bricht den Lauf laut ab.
    """
    meta = huelle.get("meta") if isinstance(huelle, Mapping) else None
    if not isinstance(meta, Mapping):
        meta = {}
    return (
        meta.get("adapter_exit") != 0
        or bool(meta.get("abbruch_grund"))
        or meta.get("run_status") in ("abgebrochen", "run_error")
        or not (antwort or "").strip()
    )


def mache_zielfunktion(cli, modell):
    """Baut die Zielfunktion fuer den Experiment-Lauf (Langfuse-Form).

    Faengt selbst keine Ausnahme: ein gescheiterter Modell-Aufruf wird als
    Ausnahme weitergereicht (siehe `_modell_lauf_gescheitert`), damit er nicht
    als bewertete Loesung mit Note 0 im Lauf landet.
    """
    def ziel(*, item, **kwargs):
        inputs = getattr(item, "input", None) or {}
        if not isinstance(inputs, Mapping):
            inputs = {}
        antwort, huelle = rufe_modell(cli, modell, baue_prompt(inputs))
        meta = huelle.get("meta") if isinstance(huelle, Mapping) else None
        meta = meta if isinstance(meta, Mapping) else {}
        if _modell_lauf_gescheitert(antwort, huelle):
            raise RuntimeError(
                "Modell-Aufruf ohne Loesung (task=%s, adapter_exit=%r, "
                "run_status=%r) -- Ausfall, keine Note."
                % (inputs.get("task"), meta.get("adapter_exit"),
                   meta.get("run_status")))
        return {
            "task": inputs.get("task"),
            "code": extract_code(antwort, inputs.get("task")),
            "roh": antwort,
            "adapter_exit": meta.get("adapter_exit"),
            "run_status": meta.get("run_status"),
        }
    return ziel


def mache_referenz_zielfunktion():
    """Probelauf ohne Modell: der `referenz_code` des Items ist die Loesung.

    Kein Aufruf von `rufe_modell`, keine Kosten; `task` bleibt im Ergebnis,
    damit `code_bewerter` ihn gegen die versteckten Tafeln pruefen kann.
    """
    def ziel(*, item, **kwargs):
        inputs = getattr(item, "input", None) or {}
        if not isinstance(inputs, Mapping):
            inputs = {}
        expected = getattr(item, "expected_output", None) or {}
        if not isinstance(expected, Mapping):
            expected = {}
        return {
            "task": inputs.get("task"),
            "code": expected.get("referenz_code"),
            "roh": "",
            "adapter_exit": 0,
            "run_status": None,
        }
    return ziel


def _lade_judge_daten():
    modul = _lade_modul_von_pfad("ks_langstack_judge_data", _JUDGE)
    try:
        return (
            _unveraenderliche_kopie(modul.CHECKS),
            _unveraenderliche_kopie(modul.FUNC),
            _unveraenderliche_kopie(getattr(modul, "PROJECT", {})),
        )
    finally:
        sys.modules.pop("ks_langstack_judge_data", None)


def _lade_kandidatenfunktion(kandidaten_pfad, funktionsname):
    modul = _lade_modul_von_pfad("ks_langstack_kandidat", Path(kandidaten_pfad))
    try:
        return getattr(modul, funktionsname)
    finally:
        sys.modules.pop("ks_langstack_kandidat", None)


def _unveraenderliche_kopie(wert):
    if isinstance(wert, dict):
        return MappingProxyType({schluessel: _unveraenderliche_kopie(inhalt)
                                 for schluessel, inhalt in wert.items()})
    if isinstance(wert, list):
        return tuple(_unveraenderliche_kopie(eintrag) for eintrag in wert)
    if isinstance(wert, tuple):
        return tuple(_unveraenderliche_kopie(eintrag) for eintrag in wert)
    return wert


def _gesamt_punkte(task):
    return len(_lade_judge_daten()[0][task])


def _normalisiere_json_werte(wert):
    if isinstance(wert, Mapping):
        return {schluessel: _normalisiere_json_werte(inhalt)
                for schluessel, inhalt in wert.items()}
    if isinstance(wert, tuple):
        return [_normalisiere_json_werte(eintrag) for eintrag in wert]
    if isinstance(wert, list):
        return [_normalisiere_json_werte(eintrag) for eintrag in wert]
    return wert


def _json_kanonisch(wert):
    return json.loads(json.dumps(wert))


def _baue_tafel_auftrag(task, ergebnis_pfad, kennung):
    checks = _lade_judge_daten()[0][task]
    eingaben = [_normalisiere_json_werte(arg) for arg, _erwartet in checks]
    try:
        # Empirie beim Bau: task1-6 enthalten aktuell nur JSON-lesbare
        # Eingaben (str/int/bool/None/dict/list/tuple). Falls spaeter eine
        # Tafel davon abweicht, endet die Bewertung mit `eingabe_unlesbar`.
        return json.dumps({
            "ergebnis_pfad": str(ergebnis_pfad),
            "kennung": kennung,
            "eingaben": eingaben,
        }) + "\n"
    except (TypeError, ValueError):
        return None


def _lies_tafel_auftrag(zeile):
    daten = json.loads(zeile)
    return daten["ergebnis_pfad"], daten["kennung"], daten["eingaben"]


def _laufe_eingaben(
        task,
        kandidaten_pfad,
        eingaben,
        gesicherte_builtin_ausnahmen,
        gesichertes_isinstance,
        gesicherter_type):
    funktionsname = _lade_build_quellen()["FUNC"][task]
    fn = _lade_kandidatenfunktion(kandidaten_pfad, funktionsname)
    ergebnisse = []
    for arg in eingaben:
        aufruf_args = tuple(arg) if gesichertes_isinstance(arg, list) else (arg,)
        try:
            wert = fn(*aufruf_args)
        except Exception as exc:
            ergebnisse.append({
                "art": "ausnahme",
                "typ": gesicherter_type(exc).__name__,
                "ist_instanz_von": [
                    name
                    for name, klasse in gesicherte_builtin_ausnahmen.items()
                    if gesichertes_isinstance(exc, klasse)
                ],
                "mro_typen": [
                    "%s.%s" % (klasse.__module__, klasse.__qualname__)
                    for klasse in gesicherter_type(exc).__mro__
                ],
            })
            continue
        try:
            _json_kanonisch({"art": "wert", "wert": wert})
        except (TypeError, ValueError):
            ergebnisse.append({"art": "unlesbar"})
            continue
        ergebnisse.append({"art": "wert", "wert": wert})
    return ergebnisse


def _punkte_aus_laeufer_ergebnis(task, laeufer_ergebnis):
    checks, funktionen, projektionen = _lade_judge_daten()
    total = len(checks[task])
    passed = 0
    if task not in funktionen:
        return {"bestanden": 0, "gesamt": 0}
    projektion = projektionen.get(task, lambda wert: wert)
    fall_ergebnisse = laeufer_ergebnis.get("ergebnisse")
    if not isinstance(fall_ergebnisse, list) or len(fall_ergebnisse) != total:
        return {"bestanden": 0, "gesamt": total}
    for (_arg, erwartet), gemeldet in zip(checks[task], fall_ergebnisse):
        if not isinstance(gemeldet, dict):
            continue
        if isinstance(erwartet, type) and issubclass(erwartet, BaseException):
            if erwartet.__name__ in BUILTIN_AUSNAHMEN:
                if gemeldet.get("art") == "ausnahme" and erwartet.__name__ in gemeldet.get("ist_instanz_von", []):
                    passed += 1
                continue
            erwartet_typ = "%s.%s" % (erwartet.__module__, erwartet.__qualname__)
            # Rueckfall nur fuer Nicht-builtins: die sechs Aufgaben erwarten heute
            # builtins-Ausnahmen (`ValueError`, `ZeroDivisionError` in `_judge.py`).
            if gemeldet.get("art") == "ausnahme" and erwartet_typ in gemeldet.get("mro_typen", []):
                passed += 1
            continue
        if gemeldet.get("art") != "wert":
            continue
        try:
            erhalten = projektion(gemeldet.get("wert"))
        except Exception:
            continue
        if _normalisiere_json_werte(erhalten) == _normalisiere_json_werte(erwartet):
            passed += 1
    return {"bestanden": passed, "gesamt": total}


def _schreibe_json(pfad, daten):
    Path(pfad).write_text(json.dumps(daten), encoding="utf-8")


def cmd_tafel_lauf(args):
    _stdin = sys.stdin
    _open = os.open
    _write = os.write
    _fsync = os.fsync
    _close = os.close
    _exit = os._exit
    _dumps = json.dumps
    _isinstance = isinstance
    _type = type
    # Gesichert, weil ein Kandidat sonst builtins.isinstance ersetzen kann.
    gesicherte_builtin_ausnahmen = BUILTIN_AUSNAHMEN
    # Wert: alle builtins-BaseException-Klassen als Name->Objekt-Tabelle · Quelle:
    # `builtins` vor Kandidaten-Import · Konsequenz: `isinstance` prueft gegen die
    # echten, unverfaelschten Klassenobjekte statt gegen spaeter veraenderbare Namen.
    ergebnis_pfad, kennung, eingaben = _lies_tafel_auftrag(_stdin.readline())
    _stdin.close()
    try:
        ergebnis = {
            "ergebnisse": _laufe_eingaben(
                args.task,
                args.kandidat,
                eingaben,
                gesicherte_builtin_ausnahmen,
                _isinstance,
                _type,
            )
        }
    except Exception:
        ergebnis = {"ergebnisse": []}
    ergebnis["kennung"] = kennung
    try:
        fd = _open(ergebnis_pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            payload = _dumps(ergebnis).encode("utf-8")
            _write(fd, payload)
            _fsync(fd)
        finally:
            _close(fd)
    except Exception:
        _exit(1)
    _exit(0)


def _punkte_aus_ergebnis(outputs):
    task = (outputs or {}).get("task")
    code = (outputs or {}).get("code") or ""
    if task not in _lade_build_quellen()["FUNC"]:
        return {"bestanden": 0, "gesamt": 0, "grund": "nocode"}
    ziel = "def " + _lade_build_quellen()["FUNC"][task]
    if ziel not in code:
        return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "nocode"}

    with tempfile.TemporaryDirectory(prefix="langstack_bau_kandidat_") as kandidat_tmp:
        with tempfile.TemporaryDirectory(prefix="langstack_bau_ergebnis_") as ergebnis_tmp:
            kandidaten_pfad = Path(kandidat_tmp) / "kandidat.py"
            ergebnis_pfad = Path(ergebnis_tmp) / "ergebnis.json"
            kennung = secrets.token_hex(ERGEBNIS_KENNUNG_BYTES)
            kandidaten_pfad.write_text(code, encoding="utf-8")
            auftrag = _baue_tafel_auftrag(task, ergebnis_pfad, kennung)
            if auftrag is None:
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "eingabe_unlesbar"}
            try:
                cp = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "_tafel-lauf",
                        str(kandidaten_pfad),
                        task,
                    ],
                    input=auftrag,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=BEWERTER_ZEITGRENZE_S,
                )
            except subprocess.TimeoutExpired:
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "zeitgrenze"}
            if cp.returncode != 0:
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "kein_ergebnis"}
            if not ergebnis_pfad.is_file():
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "kein_ergebnis"}
            try:
                ergebnis = json.loads(ergebnis_pfad.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "kein_ergebnis"}
            if ergebnis.get("kennung") != kennung:
                return {"bestanden": 0, "gesamt": _gesamt_punkte(task), "grund": "kein_ergebnis"}
    punkte = _punkte_aus_laeufer_ergebnis(task, ergebnis)
    bestanden = int(punkte.get("bestanden", 0))
    gesamt = int(punkte.get("gesamt", 0))
    return {"bestanden": bestanden, "gesamt": gesamt, "grund": "ok"}


def code_bewerter(*, input, output, expected_output=None, metadata=None, **kwargs):
    """Punktzahl aus versteckten Tafeln. Signatur wie vom SDK gefordert."""
    punkte = _punkte_aus_ergebnis(output)
    gesamt = punkte["gesamt"]
    score = (float(punkte["bestanden"]) / float(gesamt)) if gesamt else 0.0
    referenz_da = bool((expected_output or {}).get("referenz_code"))
    return _langfuse_note(
        BEWERTER_SCHLUESSEL,
        score,
        "bestanden=%d gesamt=%d grund=%s referenz=%s"
        % (punkte["bestanden"], gesamt, punkte["grund"],
           "da" if referenz_da else "fehlt"),
    )


def _zerlege_modell(wert):
    cli, _, modell = wert.partition(":")
    if not cli or not modell:
        raise VoraussetzungFehlt(
            "--modell erwartet die Form 'cli:modellname' (z. B. %s), bekommen: %r"
            % (STANDARD_MODELL, wert))
    return cli, modell


DATENSATZ_BESCHREIBUNG = (
    "W-LANGFUSE-EXPERIMENTE-1 / E3 -- sechs echte Bau-Aufgaben aus "
    "scripts/bench/build/build_bench.py mit Referenz-Code aus "
    "scripts/bench/build/_ref1.py bis _ref6.py."
)
# Wert: feste Beschreibung des Datensatzes · Quelle: bisheriger Text aus E3A-1
# (nur das Ticket nachgezogen) · Konsequenz: `create_dataset` ist ein Upsert nach
# Name, jeder zweite Aufruf schreibt dieselbe Beschreibung erneut.


def _experiment_metadaten(cli, modell):
    """Metadaten des Laufs -- Langfuse verlangt Zeichenketten."""
    return {
        "ticket": "W-LANGFUSE-EXPERIMENTE-1",
        "etappe": "E3",
        "cli": cli,
        "modell": modell,
        "set": TRACE_SET_ID,
    }


def cmd_datensatz(args):
    bauplan = datensatz_bauplan()
    if len(bauplan) != AUFGABEN_ANZAHL:
        raise RuntimeError("Bauplan hat %d statt %d Beispielen" % (len(bauplan), AUFGABEN_ANZAHL))
    name = DATENSATZ_NAME
    try:
        client = hole_client()
        experiment_backend.datensatz_sichern(name, DATENSATZ_BESCHREIBUNG, client=client)
        for eintrag in bauplan:
            task = eintrag["inputs"]["task"]
            experiment_backend.beispiel_ablegen(
                name,
                item_id(task),
                eintrag["inputs"],
                eintrag["outputs"],
                eintrag["metadata"],
                client=client,
            )
    except VoraussetzungFehlt as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 2

    sys.stdout.write(
        "Datensatz angelegt/aktualisiert: %s\n"
        "Beispiele geschrieben: %d (Upsert je fester Item-ID)\n"
        % (name, len(bauplan))
    )
    return 0


def cmd_lauf(args):
    try:
        client = hole_client()
    except VoraussetzungFehlt as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 2

    richter_bilanz = None
    if args.referenz_probe:
        # Probelauf: kein Modell, keine Kosten; `--modell` bleibt unbenutzt.
        cli, modell = "referenz", "referenz"
        name = REFERENZ_PROBE_NAME
        ziel = mache_referenz_zielfunktion()
        bewertungen = [code_bewerter]
        beschreibung = (
            "W-LANGFUSE-EXPERIMENTE-1 / E3 -- Referenz-Probelauf: die hinterlegte "
            "Referenz-Loesung wird gegen die versteckten Tafeln bewertet, ohne "
            "Modell-Aufruf."
        )
    else:
        import model_registry  # noqa: PLC0415
        start: str = model_registry.startspec(args.modell)
        if start != args.modell:
            sys.stderr.write("HINWEIS (Startname): %s startet als %s\n" % (args.modell, start))
            args.modell = start  # #5420: Experiment-Name und Metadaten nennen, was lief
        try:
            cli, modell = _zerlege_modell(args.modell)
            netz_voraussetzung_pruefen(braucht_modell=True)
        except VoraussetzungFehlt as exc:
            sys.stderr.write("FEHLER: %s\n" % exc)
            return 2
        richter_bilanz = {"stufe_3": 0, "stufe_2": 0, "stufe_1": 0, "stufe_0": 0,
                          "nicht_auswertbar": 0}
        name = EXPERIMENT_VORSATZ + re.sub(r"\W+", "-", args.modell)
        ziel = mache_zielfunktion(cli, modell)
        bewertungen = [code_bewerter,
                       mache_modell_richter_bewerter(cli, modell, richter_bilanz)]
        beschreibung = (
            "W-LANGFUSE-EXPERIMENTE-1 / E3 -- Bau-Aufgaben ueber "
            "scripts/cli_adapter.py, bewertet mit versteckten Tafeln und "
            "Modell-Richter."
        )

    datensatz = client.get_dataset(DATENSATZ_NAME)
    item_ids = [item.id for item in datensatz.items]
    # `run_experiment` schliesst selbst ab (`flush()` vor der Rueckgabe in
    # `langfuse/_client/client.py`, `_run_experiment_async`) -- kein eigener
    # Flush noetig, Noten und Spuren sind beim Verlassen des Aufrufs gesendet.
    ergebnis = datensatz.run_experiment(
        name=name,
        description=beschreibung,
        task=ziel,
        evaluators=bewertungen,
        max_concurrency=NEBENLAEUFIGKEIT,
        metadata=_experiment_metadaten(cli, modell),
    )

    # Der Lauf-Score allein ist kein Erfolgsmass: ein werfender Task faellt aus
    # `item_results` heraus, der Score bleibt trotzdem hoch. Deshalb hier hart
    # pruefen -- ein Ausfall wird nie zu einer Note 0.
    try:
        experiment_backend.lauf_pruefen(ergebnis, item_ids)
    except experiment_backend.LaufUnvollstaendig as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 1

    sys.stdout.write(
        "\nExperiment: %s\n"
        % (getattr(ergebnis, "run_name", None) or getattr(ergebnis, "name", None))
    )
    if richter_bilanz is not None:
        sys.stdout.write(
            "Modell-Richter: 3=%d 2=%d 1=%d 0=%d nicht_auswertbar=%d\n"
            % (
                richter_bilanz["stufe_3"],
                richter_bilanz["stufe_2"],
                richter_bilanz["stufe_1"],
                richter_bilanz["stufe_0"],
                richter_bilanz["nicht_auswertbar"],
            )
        )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="langstack_bau",
        description=(
            "W-LANGFUSE-EXPERIMENTE-1 E3 -- Datensatz `ks-bau-aufgaben` und "
            "versteckter Code-Bewerter fuer Bau-Aufgaben (Langfuse)."
        ),
    )
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("datensatz", help="Datensatz bei Langfuse anlegen oder aktualisieren.")

    lauf = sub.add_parser("lauf", help="Experiment ueber ein echtes Modell fahren.")
    lauf.add_argument(
        "--modell",
        default=STANDARD_MODELL,
        help="Form 'cli:modellname'. Standard: %s." % STANDARD_MODELL,
    )
    lauf.add_argument(
        "--referenz-probe",
        action="store_true",
        help="Probelauf ohne Modell: die Referenz-Loesung wird bewertet (erwartet 1.0).",
    )

    intern = sub.add_parser("_tafel-lauf", help=argparse.SUPPRESS)
    intern.add_argument("kandidat")
    intern.add_argument("task")

    args = parser.parse_args(argv)
    if args.cmd == "datensatz":
        return cmd_datensatz(args)
    if args.cmd == "lauf":
        return cmd_lauf(args)
    if args.cmd == "_tafel-lauf":
        return cmd_tafel_lauf(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
