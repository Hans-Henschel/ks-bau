#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""langstack_probe — Bibliothek fuer den Modell-Aufruf ueber cli_adapter.py.

WOFUER (Laien-Ebene):
  Frueher war das hier ein Probe-Werkzeug fuer einen Mess-Dienst (Datensatz
  anlegen, Experiment fahren, zwei Experimente nebeneinander stellen). Diese
  Befehle und der Dienst-Zugang sind stillgelegt; sie liegen unveraendert
  eingefroren im Archiv-Ordner von `scripts/` (Ordner `langstack_probe_*`,
  Eintrag in dessen `README.md`).
  Was bleibt, ist der Handwerkskasten, den andere Skripte wirklich brauchen:
  „rufe ein Modell ueber die vorhandene Kommandozeilen-Anbindung".

WOFUER (Tech-Ebene):
  Bibliothek fuer den Modell-Aufruf ueber `scripts/cli_adapter.py`:
  `rufe_modell` (ein Lauf, Rueckgabe `(antwort, huelle)`), `adapter_argv`
  (das argv an EINER Stelle) und `_zerlege_modell` (Form `cli:modellname`),
  dazu die Werte `CLI_ZEITGRENZE_S`, `STANDARD_MODELL` und die
  Mitschrift-Kennungen `TRACE_SET_ID`/`TRACE_WELLE_ID`/`TRACE_ANLASS`.
  Genutzt von der Urteils-Ernte (`scripts/langstack_ernte_urteil.py`, u. a.
  `cmd_run`, das `VoraussetzungFehlt` faengt) und der Go-Bias-Messung
  (`scripts/bench/gobias/gobias_messung.py`, Aufrufe von `rufe_modell`).

  Keine Befehle mehr: `main` meldet auf stderr, dass die alten Unterbefehle
  `pruefen`/`datensatz`/`experiment`/`vergleich` eingefroren im oben genannten
  Archiv liegen, und gibt 2 zurueck.

GRUNDSATZ „Nimm, was da ist" (`regeln/bei-konzept-und-planungsarbeit/regel_fremdloesung_vor_eigenbau_2026-11-15_ticket-1978.md` -> `WFB-FVE-01`):
  Es wird NICHTS nachgebaut, wofuer das Repo schon einen Weg hat — der
  Modell-Aufruf geht ueber `scripts/cli_adapter.py`, nicht ueber einen zweiten
  Adapter.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

# Konsolen-Ausgabe: die Ausgaben koennen Sonderzeichen tragen, die
# Windows-Konsole faehrt cp1252 und bricht daran ab. Kein eigener Weg gebaut —
# dasselbe Muster wie `scripts/adapter_puls.py:66-68` (und dort schon aus
# demselben Grund).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# --------------------------------------------------------------------------- #
# Pfade — CWD-unabhaengig auf __file__ geankert.
# --------------------------------------------------------------------------- #
_HIER = Path(__file__).resolve().parent
_CLI_ADAPTER = _HIER / "cli_adapter.py"

# --------------------------------------------------------------------------- #
# WERTE — jeder Zahlen-/Namenswert benannt, mit Wert · Quelle · Konsequenz.
# (P0 „keine stillen Limits": kein Wert steht unbegruendet im Code.)
# --------------------------------------------------------------------------- #

CLI_ZEITGRENZE_S = 900
# Wert: 900 s je CLI-Aufruf · Quelle: `cli_adapter.DEFAULT_TIMEOUT` ist 0 (= AUS,
# Hans-Entscheid D1, weil Bauten Stunden dauern duerfen); eine EINSTUFUNGS-Frage
# ist aber kein Bau, sie ist in Minuten beantwortet · Konsequenz: haengt ein
# Modell, endet der Lauf nach 15 min mit Exit 4 statt den Datensatz zu blockieren.

STANDARD_MODELL = "opencode:openai/gpt-5.6-sol"
# Wert: `cli:model` · Quelle: `scripts/gegencheck.py:159` — belegtes Pruefer-Paar
# der Router-Familie „claude" · Konsequenz: kein erfundener Modellname; wer ein
# anderes will, gibt `--modell` an (zweites belegtes: opencode:zai-coding-plan/glm-5.2,
# `scripts/gegencheck.py:160`).

TRACE_SET_ID = "ticket-langstack"
TRACE_WELLE_ID = "SYS-LANGSTACK-01-E2E3"
# Wert: Kennung fuer die Mitschrift · Quelle: `cli_adapter.py` (--set-id/
# --welle-id), Muster uebernommen von `scripts/gegencheck.py` · Konsequenz: der
# Lauf ist beim Anbieter zuordenbar, ruehrt aber die Sperrtafel NICHT an
# (der Absturz-Merker ist seit W-ABBAU-3 E5 gestrichen).

TRACE_ANLASS = "pruefung"
# Wert: "pruefung" · Quelle: `cli_adapter.TRACE_ANLAESSE` (cli_adapter.py:212);
# ein Fremdwert waere Exit 2 · Konsequenz: der Lauf erscheint beim Anbieter unter
# demselben Anlass wie Gegencheck/Audit, nicht als "unbekannt".


class VoraussetzungFehlt(RuntimeError):
    """Eine Voraussetzung fehlt (z. B. unzulaessiger Modellname).
    Fuehrt zu Exit 2, nie zu 1."""


# --------------------------------------------------------------------------- #
# Der Modell-Aufruf — ueber scripts/cli_adapter.py, nicht ueber einen zweiten Weg.
#
# Kein zweiter Weg: `cli_adapter.py run` ist der vorhandene, live belegte
# Aufrufweg (S1a-S1c). Das Argument-Muster ist 1:1 von `scripts/gegencheck.py`
# abgelesen (dort Zeilen 1191-1210: --cli/--model/--prompt-file/--timeout/
# --anlass, und --set-id/--welle-id als Paket).
# Die Antwort steht als `raw_output` in der JSON-Huelle auf stdout
# (`cli_adapter.py:1247-1250`, geschrieben in `cli_adapter.py:1305`).
# --------------------------------------------------------------------------- #

def _zerlege_modell(wert):
    cli, _, modell = wert.partition(":")
    if not cli or not modell:
        raise VoraussetzungFehlt(
            "--modell erwartet die Form 'cli:modellname' (z. B. %s), bekommen: %r"
            % (STANDARD_MODELL, wert))
    return cli, modell


def adapter_argv(cli, modell, prompt_datei, *, rolle=None, effort=None,
                 workspace_root=None, timeout_s=None, claude_werkzeuge=None,
                 kennung=None):
    """Das argv fuer cli_adapter.py — eine Stelle, nicht verstreut.

    Ohne Schluesselwort-Argumente ist das argv byte-gleich zum Stand vor
    W-PR2-MESSWEG (GOBIAS-Default, durch Test belegt). Die Zusaetze sind
    additiv und gehen 1:1 an Schalter, die der Adapter schon kennt
    (`scripts/cli_adapter.py` main: `--rolle`, `--effort`, `--workspace-root`,
    `--timeout`, `--claude-werkzeuge`, `--set-id`/`--welle-id`):

      rolle            -> `--rolle <name>` (nur opencode/pi; der Adapter weist
                          es fuer claude/agy fail-closed ab)
      effort           -> `--effort <stufe>`
      workspace_root   -> `--workspace-root <ordner>` (cwd des Kindes, `--dir`
                          bei opencode)
      timeout_s        -> ersetzt CLI_ZEITGRENZE_S; 0 = Notbremse AUS, der Lauf
                          endet ueber die Lebenszeichen-Riegel des Adapters
                          (Pruefreihen-Modus, Bauplan §B-2 „Laufende je Aufruf")
      claude_werkzeuge -> `--claude-werkzeuge <a,b,c>` (nur claude)
      kennung          -> (set_id, welle_id) statt TRACE_SET_ID/TRACE_WELLE_ID,
                          nur fuer die Mitschrift
    """
    set_id, welle_id = kennung if kennung is not None else (TRACE_SET_ID,
                                                             TRACE_WELLE_ID)
    from modellkarte import ausnahme_argumente
    argv = [
        sys.executable, str(_CLI_ADAPTER), "run",
        "--cli", cli,
        "--model", modell,
        "--prompt-file", str(prompt_datei),
        "--timeout", str(CLI_ZEITGRENZE_S if timeout_s is None else int(timeout_s)),
        "--anlass", TRACE_ANLASS,
        "--set-id", set_id,
        "--welle-id", welle_id,
        # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
        "--lauf-rolle", "messung",
    ] + ausnahme_argumente("messung", cli, modell, "Langstack-Probe")
    if rolle is not None:
        argv += ["--rolle", rolle]
    if effort is not None:
        argv += ["--effort", effort]
    if workspace_root is not None:
        argv += ["--workspace-root", str(workspace_root)]
    if claude_werkzeuge is not None:
        argv += ["--claude-werkzeuge", claude_werkzeuge]
    return argv


def rufe_modell(cli, modell, prompt_text, *, prompt_ordner=None, **adapter_optionen):
    """Ein Modell-Lauf ueber cli_adapter.py. Rueckgabe: (antwort, huelle).

    `adapter_optionen` gehen unveraendert an `adapter_argv` (rolle, effort,
    workspace_root, timeout_s, claude_werkzeuge, kennung). `prompt_ordner`
    legt die Prompt-Datei in einen bestimmten Ordner statt in den System-Temp
    (Pruefreihe: in den Lauf-Ordner NEBEN dem Arbeitsordner, damit kein
    paralleler Lauf sie im gemeinsamen Temp findet). Ohne beides: wie bisher.
    """
    fd, pfad = tempfile.mkstemp(prefix="langstack_probe_", suffix=".md",
                                dir=None if prompt_ordner is None else str(prompt_ordner))
    os.close(fd)
    try:
        Path(pfad).write_text(prompt_text, encoding="utf-8")
        import verteiler
        cp = verteiler.lauf_vertreter(
            adapter_argv(cli, modell, pfad, **adapter_optionen),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    finally:
        try:
            os.unlink(pfad)
        except OSError:
            pass
    huelle = {}
    for zeile in (cp.stdout or "").splitlines():
        zeile = zeile.strip()
        if zeile.startswith("{"):
            try:
                huelle = json.loads(zeile)
            except ValueError:
                continue
    antwort = huelle.get("raw_output") or ""
    huelle.setdefault("meta", {})
    huelle["meta"]["adapter_exit"] = cp.returncode
    if not antwort and cp.returncode != 0:
        huelle["meta"]["stderr_tail"] = (cp.stderr or "")[-500:]
    return antwort, huelle


# --------------------------------------------------------------------------- #

def main(argv=None):
    """Keine Befehle mehr. Laut auf stderr, Exit 2 — fuer jedes argv."""
    import wurzeln  # spaet: nur hier fuer den Archiv-Namen gebraucht
    archiv = "scripts/%s/" % wurzeln.ARCHIV_ORDNER
    sys.stderr.write(
        "langstack_probe hat keine Befehle mehr; die alten Befehle "
        "pruefen/datensatz/experiment/vergleich liegen eingefroren im Archiv "
        + archiv + " (Ordner langstack_probe_*, Eintrag in "
        + archiv + "README.md). "
        "Dieses Modul liefert nur noch die Modell-Aufruf-Helfer.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
