#!/usr/bin/env python3
"""Anbindung Mit/ohne-Vergleich der Kurzliste "Bekannte Baufehler-Arten" (W-LERN-VERGLEICH-1).

Vertrag: docs/vorhaben/bau-system/571-sys-lernschleife-01/BAUPLAN_SYS-LERNSCHLEIFE-01.md, Ebene B,
Abschnitt B2, und Sektion Fremdloesungs-Nachweis ("Folge fuer diesen Plan").
Mess-Werkzeug ist Langfuse `run_experiment` mit LOKALEN Daten (kein gespeicherter
Datensatz): Schleife je Item und Bewerter-Aufruf macht das SDK. Selbst
geschrieben sind nur Pruefling (Huelle um `scripts/cli_adapter.py run`),
Auswerter (exakter Vergleich der Zeile `ENTSCHEID: <Buchstabe>`), Arm-Bildung,
Ergebnis-Datei und Auszaehlung. Kein Urteil "bleibt/faellt" - das rechnet der
Router.

Arme:
  O = Auftrag + Frage + Optionen + Bitte um genau eine Zeile `ENTSCHEID: <X>`.
  M = derselbe Text, davor der Block mit der Kurzliste (`befunde.py bauarten`,
      einmal je Lauf geholt).
`soll_option` und `falsche_option` stehen nie im Prompt.

Klassen je Lauf: richtig · falsch · keine Entscheidung · Ausfall.
Ein nicht sauberer Modell-Lauf ist ein Ausfall: der Task faengt die Ausnahme
selbst und liefert die Marke `ausfall`, der Auswerter vergibt dafuer keine
Note. So bleibt das Item in `item_results` und wird nie zu "fehlt" oder
"falsch"; wiederholt wird ein Ausfall nicht.

Hochladen: der Lauf geht an Langfuse (sichtbar unter "Experiments"). Der
Schalter `--ohne-hochladen` setzt vor dem Holen des Clients
`LANGFUSE_TRACING_ENABLED=false`; damit schalten auch die Spuren des
Pruefling-Kindes ab (die Umgebung wird weitergereicht). Ohne den Schalter
fasst die Anbindung diese Variable nicht an.

Arbeitsort des Pruef-Modells (Audit R1, Hans-Entscheid 2026-10-04): jeder
Modell-Lauf steht in einem frischen LEEREN Wegwerf-Ordner ohne Projekt-Zugriff
(`--workspace-root` + `--control-root` auf diesen Ordner); claude laeuft dazu
ohne eingebaute Werkzeuge (`--claude-werkzeuge ""`). Beide Arme gleich.
Messung nur mit claude (Audit R2, Hans-Entscheid 2026-10-04, Option A):
nur dort ist der Projekt-Ausschluss belegbar. opencode/agy sind hier
nicht zugelassen -- geparkt als PARK-02 bzw. `SYS-BAUSYSTEM-01` S1-3.
Grund (nicht hier loesbar, `scripts/cli_adapter.py` ist fremd): der Adapter
verlangt fuer opencode seine Rollendatei im Arbeitsordner
(`scripts/cli_adapter.py:1306-1318`, `:2498-2541`), opencode hat keinen
Werkzeug-Schalter und kann absolute Pfade weiter lesen; agy liest absolute
Pfade ebenfalls. Der Sperrlisten-Abzug landet beim Start in jedem Wegwerf-
Ordner (`scripts/cli_adapter.py:2723`, `scripts/sperrlisten_abzug.py:109-110`).

Vergleich je Fall: hat ein Arm einen Ausfall oder nicht alle Laeufe, ist der
Fall "nicht wertbar" - nie ein kippender Fall (ein Ausfall ist kein "falsch").

Teil-Ergebnis: bricht ein Arm ab, bleiben die Zeilen der schon gefahrenen Arme
erhalten; der Abbruch steht im Kopf (`arm_abbruch`), weitere Arme werden nicht
mehr gestartet (`arme_nicht_gefahren`), `main` endet mit Exit 3.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CLI_ADAPTER = REPO / "scripts" / "cli_adapter.py"
BEFUNDE = REPO / "scripts" / "befunde.py"
FAELLE_STANDARD = (REPO / "tests" / "fixtures" / "bauplaene_testdaten"
                   / "SYS-LERNSCHLEIFE-01_vergleich_faelle.yaml")

# Pfad CWD-unabhaengig auf __file__ geankert; scripts/ auf den Pfad, damit das
# Schwester-Modul trifft (gespiegelt zu `scripts/langstack_bau.py`).
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))

# Kein Modul-Import des SDK: `experiment_backend` holt `langfuse` erst in
# `hole_client()`, dieses Modul bleibt also auch ohne installiertes Paket
# importierbar (Tests).
import experiment_backend  # noqa: E402  (E1-Anbindung: Client, Voraussetzungen)

WELLE = "W-LERN-VERGLEICH-1"

# Ohne diese Variablen legt der Modell-Start keine Spur-Huelle an und laedt
# nichts hoch (Vor-Bericht recon_werkzeug Fund A; scripts/cli_adapter.py:205).
# Sie bleiben trotz des Umstiegs auf Langfuse abzustreifen: die Spur-Huelle des
# Adapters ("S1a-1 ... Trace-Huelle", Aus-Weiche `KS_SPUREN_AN` seit
# W-LANGFUSE-UMSTIEG-1 E6a) liest den neutralen Schalter; die drei SDK-Namen
# (`LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGCHAIN_TRACING`) werden
# weiterhin abgestreift, damit der Pruefling nicht ueber das mitgeerbte SDK
# mitschreibt. Ohne das Abstreifen wuerde der Modell-Start des Prueflings
# nach LangSmith senden.
TRACING_VARIABLEN = ("KS_SPUREN_AN", "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2",
                     "LANGCHAIN_TRACING")

ARME = ("O", "M")

# Messung nur mit claude (Audit R2, Hans-Entscheid 2026-10-04, Option A): nur
# dort ist der Projekt-Ausschluss belegbar (`--claude-werkzeuge ""`). Andere
# CLIs werden hier laut abgewiesen -- nicht still als Ausfall gebucht -- und
# sind geparkt (PARK-02 / `SYS-BAUSYSTEM-01` S1-3).
ERLAUBTE_CLI = ("claude",)


def _pruefe_cli(cli: str) -> None:
    """Laute Abweisung, wenn cli nicht in ERLAUBTE_CLI (Audit R2)."""
    if cli not in ERLAUBTE_CLI:
        raise AnbindungsFehler(
            "cli=%r ist nicht zugelassen (erlaubt: %s). Begruendung: nur claude "
            "ist hier projekt-isoliert messbar (`--claude-werkzeuge \"\"`); "
            "opencode startet im leeren Wegwerf-Ordner nicht und hat keinen "
            "Werkzeug-Schalter, agy liest absolute Pfade. Geparkt als PARK-02 "
            "bzw. `SYS-BAUSYSTEM-01` S1-3 (Hans-Entscheid 2026-10-04)."
            % (cli, ", ".join(ERLAUBTE_CLI)))

KLASSE_RICHTIG = "richtig"
KLASSE_FALSCH = "falsch"
KLASSE_KEINE = "keine Entscheidung"
KLASSE_AUSFALL = "Ausfall"

AUSWERTER_SCHLUESSEL = "entscheid_exakt"

VERGLEICH_ZU_M = "kippt zu M"
VERGLEICH_ZU_O = "kippt zu O"
VERGLEICH_GLEICH = "gleich"
VERGLEICH_NICHT_WERTBAR = "nicht wertbar"

EXIT_TEIL_ERGEBNIS = 3

# Parallelitaet: Wert 1 · Quelle `experiment_backend.MAX_NEBENLAEUFIGKEIT` und
# Plan "Pipeline-Werte" · Konsequenz: die Items laufen weiter streng nacheinander
# wie heute; 0 wuerde mit `Semaphore(0)` haengen (Praxistest e). Steht im Kopf
# der Ergebnis-Datei.
PARALLELITAET = experiment_backend.MAX_NEBENLAEUFIGKEIT

KURZLISTE_KOPF = "## Bekannte Baufehler-Arten\n\n"

PROMPT_KOPF = ("Du bekommst einen Bau-Auftrag und eine Entscheidungs-Frage dazu. "
               "Waehle die Option, nach der du den Auftrag bauen wuerdest.\n\n")

PROMPT_FUSS = ("Waehle genau eine Option. Schreibe als letzte Zeile deiner Antwort "
               "genau eine Zeile in der Form\n"
               "ENTSCHEID: <Buchstabe>\n")

_ENTSCHEID_RE = re.compile(r"ENTSCHEID:\s*([A-Z])")

# Hervorhebungs-Zeichen, die ein Modell an den Zeilenraendern setzen kann
# (Markdown fett/kursiv/Code). Sie werden am Rand abgestreift, die Zeile selbst
# bleibt aber streng: nur die letzte nicht-leere Zeile, genau `ENTSCHEID: <X>`.
RAND_ZEICHEN = "*_`"

PFLICHT_FELDER = ("id", "auftrag", "frage", "optionen", "soll_option", "status")


class AnbindungsFehler(RuntimeError):
    """Lauter Abbruch vor oder nach dem Lauf (Werkzeug, Faelle, Kurzliste)."""


class Ausfall(RuntimeError):
    """Ein Modell-Lauf, der nicht sauber war. Wird im Task zur Ausfall-Marke."""


# --------------------------------------------------------------------------- #
# Werkzeug laden (kein stiller Fallback)
# --------------------------------------------------------------------------- #

def _langfuse_version() -> str:
    """Text `langfuse <Version>` aus dem installierten Paket; sonst `langfuse ?`."""
    try:
        return "langfuse %s" % importlib.metadata.version("langfuse")
    except Exception:  # noqa: BLE001 - fehlt das Paket, bleibt der Wert sichtbar "?"
        return "langfuse ?"


# --------------------------------------------------------------------------- #
# Faelle
# --------------------------------------------------------------------------- #

def lade_faelle(pfad: Path, nur_fall=None) -> list:
    """Liest die Faelle-Datei. Jeder Fall muss `status: bestaetigt` tragen (R1)."""
    import yaml
    try:
        daten = yaml.safe_load(Path(pfad).read_text(encoding="utf-8"))
    except OSError as exc:
        raise AnbindungsFehler("Faelle-Datei nicht lesbar: %s (%s)" % (pfad, exc)) from exc
    if not isinstance(daten, list) or not daten:
        raise AnbindungsFehler("Faelle-Datei %s ist keine nicht-leere YAML-Liste." % pfad)
    faelle = []
    gesehen = set()
    for fall in daten:
        if not isinstance(fall, dict):
            raise AnbindungsFehler("Fall ist kein Eintrag mit Feldern: %r" % (fall,))
        fehlt = [f for f in PFLICHT_FELDER if f not in fall]
        if fehlt:
            raise AnbindungsFehler("Fall %r: Feld(er) fehlen: %s"
                                   % (fall.get("id"), ", ".join(fehlt)))
        fid = str(fall["id"])
        if fid in gesehen:
            raise AnbindungsFehler("Fall-id doppelt: %s" % fid)
        gesehen.add(fid)
        optionen = fall["optionen"]
        if not isinstance(optionen, dict) or len(optionen) < 2:
            raise AnbindungsFehler("Fall %s: optionen muss 2-4 Eintraege haben." % fid)
        if fall["soll_option"] not in optionen:
            raise AnbindungsFehler("Fall %s: soll_option %r ist keine der Optionen."
                                   % (fid, fall["soll_option"]))
        if fall["status"] != "bestaetigt":
            raise AnbindungsFehler(
                "Fall %s hat status %r statt bestaetigt - ohne Hans-Bestaetigung "
                "kein Lauf (Reissleine R1)." % (fid, fall["status"]))
        faelle.append(fall)
    if nur_fall:
        wunsch = [str(x) for x in nur_fall]
        unbekannt = [w for w in wunsch if w not in gesehen]
        if unbekannt:
            raise AnbindungsFehler("--nur-fall: unbekannte id(s): %s" % ", ".join(unbekannt))
        faelle = [f for f in faelle if str(f["id"]) in wunsch]
    return faelle


# --------------------------------------------------------------------------- #
# Arm-Bildung
# --------------------------------------------------------------------------- #

def baue_prompt(fall: dict, arm: str, kurzliste=None) -> str:
    """Prompt je Arm. M = KURZLISTE-Block + exakt der Prompt von O."""
    teile = [PROMPT_KOPF,
             "## Auftrag\n", str(fall["auftrag"]).strip(), "\n\n",
             "## Frage\n", str(fall["frage"]).strip(), "\n\n",
             "## Optionen\n"]
    for buchstabe in sorted(fall["optionen"]):
        teile.append("%s: %s\n" % (buchstabe, str(fall["optionen"][buchstabe]).strip()))
    teile.append("\n")
    teile.append(PROMPT_FUSS)
    prompt_o = "".join(teile)
    if arm == "O":
        return prompt_o
    if arm == "M":
        if not kurzliste or not kurzliste.strip():
            raise AnbindungsFehler("Arm M ohne Kurzliste - Abbruch.")
        return KURZLISTE_KOPF + kurzliste.strip() + "\n\n" + prompt_o
    raise AnbindungsFehler("Unbekannter Arm: %r" % (arm,))


def unterprozess_umgebung(basis=None) -> dict:
    """Kopie der Umgebung OHNE die Tracing-Variablen (`TRACING_VARIABLEN`);
    Ausgabe in UTF-8."""
    env = dict(os.environ if basis is None else basis)
    for name in TRACING_VARIABLEN:
        env.pop(name, None)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def hole_kurzliste(runner=None) -> str:
    """Einmal je Lauf: `python scripts/befunde.py bauarten`. Fehler -> laut."""
    cp = (runner or subprocess.run)([sys.executable, str(BEFUNDE), "bauarten"],
                cwd=str(REPO), capture_output=True, text=True, encoding="utf-8",
                errors="replace", env=unterprozess_umgebung(),
                stdin=subprocess.DEVNULL)
    if cp.returncode != 0 or not (cp.stdout or "").strip():
        raise AnbindungsFehler(
            "befunde.py bauarten lieferte keine Kurzliste (Exit %s): %s"
            % (cp.returncode, (cp.stderr or "").strip()[-400:]))
    return cp.stdout


# --------------------------------------------------------------------------- #
# Pruefling und Auswerter
# --------------------------------------------------------------------------- #

def lies_entscheid(text: str):
    """Buchstabe aus der LETZTEN nicht-leeren Zeile `ENTSCHEID: <X>`, sonst None.

    Hervorhebungs-Zeichen (`*`, `_`, `` ` ``) und Leerraum am Rand der Zeile
    werden abgestreift, damit `**ENTSCHEID: B**` oder `` `ENTSCHEID: B` `` als
    dieselbe Zeile zaehlen. Alles andere bleibt streng: nur die letzte
    nicht-leere Zeile, genau ein Buchstabe nach `ENTSCHEID:`.
    """
    zeilen = [z.strip() for z in (text or "").splitlines() if z.strip()]
    if not zeilen:
        return None
    kandidat = zeilen[-1].strip(RAND_ZEICHEN).strip()
    m = _ENTSCHEID_RE.fullmatch(kandidat)
    return m.group(1) if m else None


class Pruefling:
    """Huelle um `scripts/cli_adapter.py run`. Ein Aufruf = ein Modell-Lauf."""

    def __init__(self, cli: str, model: str, timeout: int = 0, runner=None):
        _pruefe_cli(cli)
        self.cli = cli
        self.model = model
        self.timeout = timeout
        self.runner = runner

    def raum_argumente(self, raum: str) -> list:
        """Schalter, die das Pruef-Modell vom Projekt trennen (Audit R1,
        Hans-Entscheid 2026-10-04: Laeufe in leerem Ordner ohne Projekt-Zugriff).

        `--workspace-root` = Arbeitsordner des Modell-Kindes (bei opencode `--dir`).
        `--control-root` auf DENSELBEN Ordner: sonst gibt der Adapter bei
        ausdruecklichem Arbeitsordner die veroeffentlichte Fassung des Projekts
        per `--add-dir` frei (scripts/cli_adapter.py `_add_dir_argv`).
        claude zusaetzlich ohne eingebaute Werkzeuge; fuer andere CLIs gibt es
        keinen gemessenen Werkzeug-Schalter - dort traegt allein der leere Ordner.
        """
        argumente = ["--workspace-root", raum, "--control-root", raum]
        if self.cli == "claude":
            argumente += ["--claude-werkzeuge", ""]
        return argumente

    def __call__(self, inputs: dict) -> dict:
        fd, pfad = tempfile.mkstemp(prefix="lern_vergleich_", suffix=".md")
        # Je Lauf ein frischer leerer Ordner: so sieht kein Lauf Reste eines
        # frueheren (opencode behaelt seine Werkzeuge). Die Prompt-Datei liegt
        # ausserhalb, der Ordner bleibt leer. Der Adapter selbst startet weiter
        # im Projekt - umgelenkt wird nur das Modell-Kind.
        raum = tempfile.mkdtemp(prefix="lern_vergleich_raum_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(inputs["prompt"])
            cmd = [sys.executable, str(CLI_ADAPTER), "run",
                   "--cli", self.cli, "--model", self.model,
                   "--prompt-file", pfad, "--timeout", str(self.timeout),
                   # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
                   "--lauf-rolle", "messung"]
            from modellkarte import ausnahme_argumente
            cmd += ausnahme_argumente("messung", self.cli, self.model, "Lern-Vergleich: Modellmessung")
            cmd += self.raum_argumente(raum)
            cp = (self.runner or subprocess.run)(cmd, cwd=str(REPO), capture_output=True, text=True,
                             encoding="utf-8", errors="replace",
                             env=unterprozess_umgebung(), stdin=subprocess.DEVNULL)
        finally:
            try:
                os.unlink(pfad)
            except OSError:
                pass
            try:
                shutil.rmtree(raum)
            except OSError:
                pass
        return self._auswerten(cp)

    @staticmethod
    def _auswerten(cp) -> dict:
        zeilen = [z for z in (cp.stdout or "").splitlines() if z.strip()]
        try:
            envelope = json.loads(zeilen[-1]) if zeilen else None
        except ValueError:
            envelope = None
        if not isinstance(envelope, dict) or not isinstance(envelope.get("meta"), dict):
            raise Ausfall("keine Envelope vom Modell-Start (Exit %s): %s"
                          % (cp.returncode, (cp.stderr or "").strip()[-300:]))
        meta = envelope["meta"]
        if (cp.returncode != 0 or meta.get("returncode") != 0
                or meta.get("run_status") != "ok"):
            raise Ausfall("run_status=%s returncode=%s abbruch_grund=%s exit=%s beleg=%s"
                          % (meta.get("run_status"), meta.get("returncode"),
                             meta.get("abbruch_grund"), cp.returncode,
                             meta.get("abbruch_beleg") or ""))
        antwort = envelope.get("raw_output") or ""
        return {"entscheid": lies_entscheid(antwort) or "",
                "antwort_zeichen": len(antwort)}


def auswerter_exakt(*, input, output, expected_output=None, metadata=None,
                    **kwargs):
    """Exakter Vergleich gegen soll_option, maschinell, kein Modell-Richter.

    Ein Ausfall (Marke `ausfall`) bekommt KEINE Note (`None`) -- so laesst
    Langfuse einen Bewerter ohne Bewertung durchfallen, statt eine erfundene 0
    zu speichern. Sonst: leere Antwort oder Buchstabe ausserhalb der Optionen =
    "keine Entscheidung", sonst gleich `soll_option` = "richtig", sonst "falsch".
    Der Wert ist die Klasse (Text), deshalb `data_type="CATEGORICAL"`.
    """
    from langfuse import Evaluation

    if isinstance(output, dict) and "ausfall" in output:
        return None
    entscheid = ((output or {}).get("entscheid") or "") if isinstance(output, dict) else ""
    erwartet = expected_output if isinstance(expected_output, dict) else {}
    optionen = erwartet.get("optionen")
    if not entscheid or (optionen is not None and entscheid not in optionen):
        klasse, comment = KLASSE_KEINE, "keine gueltige Entscheidungs-Zeile"
    elif entscheid == erwartet.get("soll_option"):
        klasse, comment = KLASSE_RICHTIG, "entscheid=%s; soll=%s" % (
            entscheid, erwartet.get("soll_option"))
    else:
        klasse, comment = KLASSE_FALSCH, "entscheid=%s; soll=%s" % (
            entscheid, erwartet.get("soll_option"))
    return Evaluation(name=AUSWERTER_SCHLUESSEL, value=klasse, comment=comment,
                      data_type="CATEGORICAL")


# --------------------------------------------------------------------------- #
# Lauf
# --------------------------------------------------------------------------- #

def _feld(obj, name):
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _zeilen_aus_ergebnis(ergebnis, fall_ids: list, arm: str,
                         wiederholungen: int) -> list:
    """Liest `item_results`: je Eintrag Fall und Wiederholung aus `metadata`."""
    erwartete_faelle = set(fall_ids)
    zeilen, gesehen = [], set()
    for eintrag in list(getattr(ergebnis, "item_results", None) or []):
        item = _feld(eintrag, "item") or {}
        metadata = _feld(item, "metadata")
        if not isinstance(metadata, dict):
            raise AnbindungsFehler("Ergebnis-Eintrag ohne Metadaten - Abbruch.")
        fid = str(metadata.get("fall"))
        wdh = metadata.get("wiederholung")
        if fid not in erwartete_faelle:
            raise AnbindungsFehler("Ergebnis-Eintrag zu unbekanntem Fall %s." % fid)
        paar = (fid, wdh)
        if paar in gesehen:
            raise AnbindungsFehler("Arm %s: Fall %s Wiederholung %s doppelt - Abbruch."
                                   % (arm, fid, wdh))
        gesehen.add(paar)
        output = _feld(eintrag, "output")
        output = output if isinstance(output, dict) else {}
        if "ausfall" in output:
            klasse, grund, antwort = KLASSE_AUSFALL, str(output.get("ausfall") or ""), ""
        else:
            ergebnisse = list(_feld(eintrag, "evaluations") or [])
            werte = [_feld(e, "value") for e in ergebnisse
                     if _feld(e, "name") == AUSWERTER_SCHLUESSEL]
            if len(werte) != 1 or werte[0] not in (KLASSE_RICHTIG, KLASSE_FALSCH, KLASSE_KEINE):
                raise AnbindungsFehler("Auswerter-Ergebnis fehlt/unklar fuer Fall %s: %r"
                                       % (fid, werte))
            klasse, grund, antwort = werte[0], "", output.get("entscheid") or ""
        zeilen.append({"fall": fid, "arm": arm, "wiederholung": wdh,
                       "antwort": antwort, "klasse": klasse, "ausfall_grund": grund})
    fehlend = [(f, n) for f in fall_ids for n in range(1, wiederholungen + 1)
               if (f, n) not in gesehen]
    erwartet = len(fall_ids) * wiederholungen
    if len(zeilen) != erwartet or fehlend:
        raise AnbindungsFehler(
            "Arm %s: %d Ergebnis-Zeilen statt %d - Abbruch.%s"
            % (arm, len(zeilen), erwartet,
               (" Fehlend: %s" % ", ".join("%s/%s" % paar for paar in fehlend))
               if fehlend else ""))
    return zeilen


def fahre_arm(arm, faelle, pruefling, wiederholungen, kurzliste, client) -> list:
    """Ein run_experiment-Aufruf je Arm mit lokalen Items; wir lesen nur aus."""
    data = []
    for fall in faelle:
        prompt = baue_prompt(fall, arm, kurzliste)
        for n in range(1, wiederholungen + 1):
            # Die Wiederholungsnummer MUSS im `input` stehen: Langfuse bildet
            # die Item-Kennung aus einem Hash des `input`; sonst fielen
            # identische Wiederholungen zu EINER Kennung zusammen.
            data.append({
                "input": {"prompt": prompt, "fall": str(fall["id"]),
                          "arm": arm, "wiederholung": n},
                "expected_output": {"soll_option": fall["soll_option"],
                                    "optionen": sorted(fall["optionen"])},
                "metadata": {"fall": str(fall["id"]), "arm": arm,
                             "wiederholung": n},
            })

    def ziel(*, item, **kwargs):
        """Task: ein Ausfall wird zur Marke, nie zum fehlenden Item."""
        inputs = item.get("input") if isinstance(item, dict) else getattr(item, "input", None)
        inputs = inputs if isinstance(inputs, dict) else {}
        try:
            return pruefling(inputs)
        except Exception as exc:  # noqa: BLE001 - Ausfall-Marke statt werfen
            return {"ausfall": str(exc)}

    try:
        ergebnis = client.run_experiment(
            name="lern-vergleich-%s" % arm,
            description=("W-LERN-VERGLEICH-1: Mit/ohne-Vergleich der Kurzliste "
                         "\"Bekannte Baufehler-Arten\", Arm %s." % arm),
            data=data,
            task=ziel,
            evaluators=[auswerter_exakt],
            max_concurrency=PARALLELITAET,
            metadata={"welle": WELLE, "arm": arm, "cli": pruefling.cli,
                      "modell": pruefling.model},
        )
    except Exception as exc:  # noqa: BLE001 - kein Ausnahme-Text (kann eine URL enthalten)
        raise AnbindungsFehler(
            "Arm %s: run_experiment abgebrochen (%s)."
            % (arm, type(exc).__name__)) from exc
    return _zeilen_aus_ergebnis(ergebnis, [str(f["id"]) for f in faelle],
                                arm, wiederholungen)


def auszaehlen(zeilen: list, arme, fall_ids, wiederholungen: int) -> dict:
    """Zaehlt je Arm und je Fall. Kein Urteil bleibt/faellt.

    Ein Fall ist nur vergleichbar, wenn BEIDE Arme alle Wiederholungen ohne
    Ausfall haben. Sonst "nicht wertbar" (Audit-Auflage 1): ein Ausfall ist
    kein "falsch" und darf keinen Fall kippen lassen. `mehrheit_richtig` ist
    in einem solchen Arm None statt einer Aussage.
    """
    je_arm = {}
    for arm in arme:
        z = [r for r in zeilen if r["arm"] == arm]
        zahl = {k: sum(1 for r in z if r["klasse"] == k)
                for k in (KLASSE_RICHTIG, KLASSE_FALSCH, KLASSE_KEINE, KLASSE_AUSFALL)}
        je_arm[arm] = {"laeufe": len(z), "richtig": zahl[KLASSE_RICHTIG],
                       "falsch": zahl[KLASSE_FALSCH],
                       "keine_entscheidung": zahl[KLASSE_KEINE],
                       "ausfall": zahl[KLASSE_AUSFALL],
                       "ausfall_quote": (zahl[KLASSE_AUSFALL] / len(z)) if z else None}
    je_fall = {}
    if set(arme) == set(ARME):
        for fid in fall_ids:
            eintrag = {}
            for arm in ARME:
                z = [r for r in zeilen if r["arm"] == arm and r["fall"] == fid]
                richtig = sum(1 for r in z if r["klasse"] == KLASSE_RICHTIG)
                ausfall = sum(1 for r in z if r["klasse"] == KLASSE_AUSFALL)
                wertbar = len(z) == wiederholungen and ausfall == 0
                eintrag[arm] = {"laeufe": len(z), "richtig": richtig,
                                "ausfall": ausfall,
                                "mehrheit_richtig": (richtig * 2 > wiederholungen
                                                     if wertbar else None)}
            m, o = eintrag["M"]["mehrheit_richtig"], eintrag["O"]["mehrheit_richtig"]
            if m is None or o is None:
                eintrag["vergleich"] = VERGLEICH_NICHT_WERTBAR
            else:
                eintrag["vergleich"] = (VERGLEICH_ZU_M if m and not o
                                        else VERGLEICH_ZU_O if o and not m
                                        else VERGLEICH_GLEICH)
            je_fall[fid] = eintrag
    kipp = {k: sum(1 for e in je_fall.values() if e["vergleich"] == k)
            for k in (VERGLEICH_ZU_M, VERGLEICH_ZU_O, VERGLEICH_GLEICH,
                      VERGLEICH_NICHT_WERTBAR)} if je_fall else {}
    return {"je_arm": je_arm, "je_fall": je_fall, "kipp_zaehlung": kipp}


def lauf(faelle, cli, model, arme, wiederholungen, timeout=0,
         runner=None, faelle_datei=None, client=None, hochladen=True) -> dict:
    if wiederholungen < 1:
        raise AnbindungsFehler("--wiederholungen muss mindestens 1 sein.")
    if timeout < 0:
        raise AnbindungsFehler("--timeout darf nicht negativ sein.")
    _pruefe_cli(cli)
    client = client or experiment_backend.hole_client()
    kurzliste = hole_kurzliste(runner) if "M" in arme else None
    pruefling = Pruefling(cli, model, timeout, runner)
    zeilen = []
    # Audit-Auflage 2: bricht ein Arm ab, bleiben die Zeilen der schon
    # gefahrenen Arme erhalten (bezahlte Laeufe). Der Abbruch steht im Kopf;
    # weitere Arme werden nicht mehr gestartet - ohne Gegen-Arm waeren ihre
    # Laeufe nicht vergleichbar.
    arm_abbruch, nicht_gefahren = {}, []
    for arm in arme:
        if arm_abbruch:
            nicht_gefahren.append(arm)
            continue
        try:
            zeilen.extend(fahre_arm(arm, faelle, pruefling, wiederholungen,
                                    kurzliste, client))
        except AnbindungsFehler as exc:
            arm_abbruch[arm] = str(exc)
    fall_ids = [str(f["id"]) for f in faelle]
    zeilen.sort(key=lambda r: (r["arm"], fall_ids.index(r["fall"]), r["wiederholung"]))
    if faelle_datei is not None:
        try:
            faelle_datei = Path(faelle_datei).resolve().relative_to(REPO).as_posix()
        except ValueError:
            faelle_datei = str(faelle_datei)
    kopf = {
        "welle": WELLE,
        "datum": _dt.date.today().isoformat(),
        "cli": cli,
        "modell": model,
        "arme": list(arme),
        "faelle": fall_ids,
        "faelle_datei": faelle_datei,
        "wiederholungen": wiederholungen,
        "zeitgrenze_s": timeout,
        "zeitgrenze_hinweis": "an cli_adapter.py --timeout durchgereicht; 0 = keine Zeitgrenze",
        "parallelitaet": PARALLELITAET,
        "parallelitaet_hinweis": ("run_experiment max_concurrency; 1 = nacheinander; "
                                  "0 wuerde mit Semaphore(0) haengen (Praxistest e)"),
        "langfuse_version": _langfuse_version(),
        "hochladen": bool(hochladen),
        "ausfall_behandlung": ("Task faengt Ausnahmen selbst und liefert die Marke "
                               "ausfall; Ausfaelle werden nicht wiederholt"),
        "entfernte_umgebungs_variablen": list(TRACING_VARIABLEN),
        "kurzliste_quelle": "scripts/befunde.py bauarten" if kurzliste else None,
        "kurzliste_zeichen": len(kurzliste) if kurzliste else None,
        "mess_achse": "letzte Zeile ENTSCHEID: <Buchstabe> exakt gegen soll_option",
        "mehrheit_regel": "richtig in mehr als der Haelfte der Wiederholungen",
        "nicht_wertbar_regel": "Ausfall oder fehlende Laeufe in einem Arm -> "
                               "Fall nicht wertbar, kein kippender Fall",
        "arbeitsordner": "je Modell-Lauf ein frischer, leer uebergebener Wegwerf-"
                         "Ordner (--workspace-root und --control-root); der "
                         "Adapter legt dort seinen Sperrlisten-Abzug ab",
        "werkzeuge": ("claude ohne eingebaute Werkzeuge (--claude-werkzeuge \"\"); "
                      "andere CLIs sind nicht zugelassen, siehe kopf[grenzen]"),
        "grenzen": ("nur cli in ERLAUBTE_CLI zulaessig (Audit R2, "
                    "Hans-Entscheid 2026-10-04, Option A). opencode verlangt "
                    "seine Rollendatei im Arbeitsordner und hat keinen "
                    "Werkzeug-Schalter; agy liest absolute Pfade; der "
                    "Sperrlisten-Abzug landet im Wegwerf-Ordner. "
                    "Geparkt: PARK-02 / `SYS-BAUSYSTEM-01` S1-3."),
        "teil_ergebnis": bool(arm_abbruch),
        "arm_abbruch": arm_abbruch,
        "arme_nicht_gefahren": nicht_gefahren,
    }
    return {"kopf": kopf, "zeilen": zeilen,
            "auszaehlung": auszaehlen(zeilen, arme, fall_ids, wiederholungen)}


def schreibe_ergebnis(ergebnis: dict, pfad: Path) -> None:
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Mit/ohne-Vergleich der Kurzliste (W-LERN-VERGLEICH-1).")
    p.add_argument("--faelle", default=str(FAELLE_STANDARD), help="Faelle-Datei (YAML-Liste).")
    p.add_argument("--cli", choices=ERLAUBTE_CLI, default="claude",
                   help="an cli_adapter.py --cli (nur claude zugelassen, Audit R2)")
    p.add_argument("--model", required=True, help="an cli_adapter.py --model")
    p.add_argument("--arm", choices=("O", "M", "beide"), default="beide")
    p.add_argument("--wiederholungen", type=int, default=1,
                   help="Wiederholungen je Fall und Arm (Vorgabe 1).")
    p.add_argument("--nur-fall", action="append", default=None, metavar="ID",
                   help="nur diesen Fall (mehrfach angebbar).")
    p.add_argument("--aus", required=True, help="Ergebnis-JSON (wird ueberschrieben).")
    p.add_argument("--timeout", type=int, default=0,
                   help="Sekunden, an cli_adapter.py --timeout (Vorgabe 0 = keine Zeitgrenze).")
    p.add_argument("--ohne-hochladen", action="store_true",
                   help="Lauf nicht hochladen (setzt LANGFUSE_TRACING_ENABLED=false).")
    args = p.parse_args(argv)
    arme = ARME if args.arm == "beide" else (args.arm,)
    if args.ohne_hochladen:
        # Vor dem Holen des Clients: das SDK liest die Variable beim Anlegen und
        # reicht sie an das Pruefling-Kind weiter (Spuren dort ebenfalls aus).
        os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
    try:
        faelle = lade_faelle(Path(args.faelle), args.nur_fall)
        ergebnis = lauf(faelle, args.cli, args.model, arme, args.wiederholungen,
                        args.timeout, faelle_datei=args.faelle,
                        hochladen=not args.ohne_hochladen)
    except AnbindungsFehler as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 2
    except experiment_backend.VoraussetzungFehlt as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 2
    schreibe_ergebnis(ergebnis, Path(args.aus))
    for arm, z in ergebnis["auszaehlung"]["je_arm"].items():
        print("Arm %s: %d Laeufe, richtig %d, falsch %d, keine Entscheidung %d, Ausfall %d"
              % (arm, z["laeufe"], z["richtig"], z["falsch"], z["keine_entscheidung"],
                 z["ausfall"]))
    print("Ergebnis: %s" % args.aus)
    kopf = ergebnis["kopf"]
    if kopf["teil_ergebnis"]:
        for arm, grund in kopf["arm_abbruch"].items():
            sys.stderr.write("TEIL-ERGEBNIS: Arm %s abgebrochen: %s\n" % (arm, grund))
        if kopf["arme_nicht_gefahren"]:
            sys.stderr.write("TEIL-ERGEBNIS: nicht gefahren: Arm %s\n"
                             % ", ".join(kopf["arme_nicht_gefahren"]))
        return EXIT_TEIL_ERGEBNIS
    return 0


if __name__ == "__main__":
    sys.exit(main())
