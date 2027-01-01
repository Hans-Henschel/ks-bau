#!/usr/bin/env python3
"""Beispiel-Tests der Welle SYS-GRAPH-PFLEGE-01-FGH (Ticket #1659) — vor dem Bau.

Quelle: Plan `<Vorhaben>/<Archiv>/BAUPLAN_SYS-GRAPH-PFLEGE-01-FGH.md`,
Abschnitt „Beispiele zur Abnahme“ (Beispiele 1-18 und 20-24; Beispiel 19 ist eine
Praxisprobe mit echten Modell-Laeufen und hier KEIN Test). Zuordnung:
F 1-6, 20, 22-24 · G 7-12 · H 13-18, 21. Geschrieben von einem Test-Schreiber,
nicht vom Bauer; die Datei aendert keinen Produktiv-Code und ist fuer den Bauer
schreibgeschuetzt.

Schnittstellen (Bau-Auftrag `plan/briefs/BAU_1659.md`):
  * `scripts/kontra.py`: `loese_hauptplan_auf(pfad, text=None) ->
    (status, hauptplan_pfad, hauptplan_text, grund)` mit den Status
    `kein_wellenplan | aufgeloest | link_nicht_aufloesbar |
    hauptplan_unvollstaendig | papier_nicht_lesbar`; Grund-Schluesselwoerter
    „Hauptplan nicht auflösbar“, „Nachreich-Pflicht am Hauptplan“,
    „Plan-Papier nicht lesbar“; `teile_treue_eingabe(dokumente, hauptplan=None)`;
    Warnsatz im Wellen-Fall beginnt „Grundlage: abgenommene Ziel-Karte des
    Hauptplans“; `treue()` legt `TREUE_GRUNDLAGE.md` auch bei echtem Konzept an,
    wenn ein Hauptplan aufgeloest wurde.
  * `scripts/graph_prototype_w_graph2.py`: `treue_node` mit den Meldungen
    „Hauptplan-Angabe widerspricht dem Kopf des Wellen-Plans“ und
    „mehrere Wellen-Pläne in plan_docs“; `test_path` als Text oder Liste;
    `run(..., state_out_path=...)` legt den Elternordner vor dem ersten Knoten an
    und schreibt die Zustandsdatei nach jedem Schritt.
  * `scripts/graph_starter.py`: `--test-path` wiederholbar (`action="append"`).

Attrappiert ist nur die Prozess-/Modell-Grenze (`subprocess.run`); Parser,
Starter, Graph und Hauptplan-Erkennung (`gate_vorflug.wellen_hauptplan`) laufen
echt. Keine Netz- und keine Modell-Aufrufe. Die Fixture-Papiere liegen in
`tmp_path` (Ausnahme Beispiel 16: unter `_runtime/_pytest/`, wegen der
Checkpoint-Schranke des echten Graphen).

Beispiel 8 und 11 sind zusaetzlich in der umgekehrten Reihenfolge gefasst: heute
gewinnt bei zwei `--test-path` der LETZTE Wert; eine Fassung, in der nur der
zweite Pfad fehlerhaft ist, bestaende heute zufaellig.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiele 15-18 fahren den echten Graphen mit SqliteSaver und `stream`; geprueft wird, was der Lauf zwischen den Knoten auf die Platte schreibt",
    zustaendig="#1659 SYS-GRAPH-PFLEGE-01-FGH",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import graph_prototype_w_graph2 as gp  # noqa: E402
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs  # noqa: E402
import kontra  # noqa: E402

# Fixtures und Hilfen des Treue-Beispiel-Musters (nur Hilfen, keine Tests).
from test_graph_treue_beispiele import (  # noqa: E402
    FakeCompletedProcess,
    _argv_gleich,
    _eins_von_zwei,
    _erwartete_treue_argv,
    _gc_finding,
    _graph_state,
    _ist_treue_aufruf,
    _runtime_dir,
)
import test_graph_treue_beispiele as _treue_muster  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

# pytest-Fixture aus dem Muster (raeumt Treue-Berichte unter `_runtime/` auf).
berichte = _treue_muster.berichte

# --------------------------------------------------------------------------- #
# Fixture-Papiere
# --------------------------------------------------------------------------- #

_PLAN_FENSTER = (_REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/"
                 "BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md")
K_REL = _REL_VORHABEN + "/konzepte/KONZEPT_X.md"
H_REL = _REL_VORHABEN + "/bauplaene/BAUPLAN_X.md"
W_REL = _REL_VORHABEN + "/bauplaene/BAUPLAN_X_W2.md"
P_REL = _REL_VORHABEN + "/bauplaene/BAUPLAN_P.md"
H2_REL = _REL_VORHABEN + "/bauplaene/BAUPLAN_Y.md"

# Kurzfelder, die der Bauplan-Waechter am Moment plan_pruefung verlangt
# (Muster `tests/test_kontra.py`, `_TREUE_KURZ`).
_KURZ = ("## Hans-Übersicht\n\n"
         "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n|---|---|---|---|\n"
         "| Probe (W1) | Sauber halten. | muss | 📋 |\n\n"
         "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · "
         "⭕ Lauf beendet, Ziel nicht erreicht\n\n"
         "**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
         "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
         "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")

# Pflicht-Abschnitt an jedem Bauplan (E2b 2.6), steht NACH der Ziel-Karte.
_VISION = ("## Vision-Anker\n\nIn einem Satz: Test.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
           "**Visuelle Karte:**\n```\nA → B → C\n```\n\n")

_PRUEFTERMIN_ZEILE = "| **Prüftermin** | 2026-12-15 |\n"

# Hauptplan in voller Form MIT Hans-Abnahme: `wellen_hauptplan` erkennt ihn als
# gueltigen Hauptplan, und `treue_ersatzgrundlage` kann aus ihm die Kernziele lesen.
_HAUPTPLAN_VOLL = (
    "# BAUPLAN — HAUPT\n\n## Hans-Übersicht\n\nWas die Initiative tut: Test.\n\n"
    "## Ziel-Karte\n\n**Von Hans abgenommen am 2026-10-09** (Hans antwortete „1“).\n\n"
    "| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
    "| **Woran gemessen (eine Messgröße)** | stiller Wegfall |\n"
    "| **Ausgangswert** | 4 |\n" + _PRUEFTERMIN_ZEILE +
    "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 unten |\n\n"
    "- **Z1 — Test:** *„Test.\"*\n\n"
    "## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n|---|---|---|\n"
    "| **Z1** Test | W1 | trägt |\n\n"
    "## Vision-Anker\n\nIn einem Satz: Test.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
    "**Visuelle Karte:**\n```\nA → B → C\n```\n")

_HAUPTPLAN_KLEIN = (
    "# BAUPLAN — HAUPT\n\n## Hans-Übersicht\n\nWas die Initiative tut: Test.\n\n"
    "## Ziel-Karte\n\nentfällt, Stufe klein, weil Probe.\n\n"
    "## Zuordnung Kernziel → Welle\n\n| Z1 | W1 |\n")

_KONZEPT = ("> Kopf\n\n# KONZEPT — X\n\n## Ziel-Karte\n\n| Feld | Wert |\n|---|---|\n"
            "| **Versuchsobjekt** | keins |\n\n## Kernziele\n\nZ1 Zusage eins.\n")

_PLAN_GEWOEHNLICH = ("# BAUPLAN — X P\n\n" + _KURZ
                     + "## Ziel-Karte\n\n| Feld | Wert |\n|---|---|\n| **Versuchsobjekt** | keins |\n"
                     "\n" + _VISION + "## Zuordnung Kernziel → Welle\n\n| Z1 | W1 |\n")


def _wellen_plan(link_text="[BAUPLAN_X](BAUPLAN_X.md)"):
    return ("# BAUPLAN — X W2\n\n**Stand:** 2026-11-10 · **Hauptplan:** " + link_text
            + "\n\n" + _KURZ + "## Ziel-Karte\n\nVerweis auf den Hauptplan (Kernziele Z1).\n\n" + _VISION)


def _schreibe(wurzel, rel, text):
    """Datei mit LF-Zeilenenden (write_bytes: keine Windows-Umwandlung)."""
    pfad = Path(wurzel) / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(text.encode("utf-8"))
    return pfad


def _baum(wurzel, *, haupt=_HAUPTPLAN_VOLL, welle=None, konzept=True, plan=True):
    """Legt die Papiere unter `wurzel/<Vorhaben>/...` an; liefert die Pfade."""
    pfade = {}
    if konzept:
        pfade["k"] = _schreibe(wurzel, K_REL, _KONZEPT)
    if haupt is not None:
        pfade["h"] = _schreibe(wurzel, H_REL, haupt)
    pfade["w"] = _schreibe(wurzel, W_REL, welle if welle is not None else _wellen_plan())
    if plan:
        pfade["p"] = _schreibe(wurzel, P_REL, _PLAN_GEWOEHNLICH)
    return pfade


def _gleich(a, b):
    return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))


# --------------------------------------------------------------------------- #
# kontra.py treue — Lauf mit gemocktem Motor
# --------------------------------------------------------------------------- #


def _finding(model, cli="opencode"):
    return {"cli": cli, "model": model, "run_status": "ok", "adapter_status": "ok",
            "raw_output": "| Aussage | Urteil |\n", "verdict": None,
            "raw_output_truncated": False, "abbruch_grund": None}


class _KontraLauf:
    """Ergebnis eines `kontra.treue`-Laufs."""

    def __init__(self):
        self.code = None
        self.befehle = []
        self.traeger = []     # je Motor-Aufruf: [(Dateiname, Bytes|None)] der --papier-datei
        self.ausgabe = None
        self.err = ""
        self.prompt = None


def _kontra_treue(monkeypatch, tmp_path, plan_docs):
    # Import-Git gehoert nicht zum Motor: vor Fake UND temporaerer Umgebung laden,
    # damit importierte Modul-Konstanten keinen spaeter entfernten tmp-Ort behalten.
    kontra._docwacht_kern_lokal()
    # Grundlagen-Traeger und Runtime nach tmp: sonst zaehlt der CLI-Fake
    # wurzeln.runtime_pfad(REPO_ROOT)s echte Ticket-Git-Lesung als Motor-Aufruf.
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    lauf = _KontraLauf()

    class Ergebnis:
        returncode = 0
        stdout = json.dumps({
            "findings": [_finding("claude-sonnet-5-5", cli="claude"), _finding("openai/gpt-6.1-sol")],
            "wechsel_historie": [], "blind_arbeitsordner": "C:/tmp/ks_treue_x"})

    def fake_run(befehl, **_kw):
        lauf.befehle.append([str(t) for t in befehl])
        paare = [str(befehl[i + 1]) for i, t in enumerate(befehl) if t == "--papier-datei"]
        # Der Grundlagen-Traeger liegt in einem TemporaryDirectory und ist nach
        # dem Lauf weg: Inhalt JETZT lesen.
        lauf.traeger.append([(Path(p).name, Path(p).read_bytes() if Path(p).is_file() else None)
                             for p in paare])
        return Ergebnis()

    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    out = tmp_path / ("prompt_%s.md" % uuid.uuid4().hex[:8])
    args = types.SimpleNamespace(
        native="claude", plan_doc=[str(d) for d in plan_docs],
        versuchsobjekt_konzept=None, out=str(out), force=False,
        effort=None, timeout=None, pruef_runde=None, set_id=None, welle_id=None,
        pruefer_override=[], effort_slot=[])
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        lauf.code = kontra.treue(args)
    lauf.ausgabe = json.loads(buf.getvalue()) if buf.getvalue().strip() else None
    lauf.err = err.getvalue()
    lauf.prompt = out.read_text(encoding="utf-8") if out.exists() else None
    return lauf


def _bauplan_zeile(prompt):
    treffer = re.search(r"^BAUPLAN — lies vollständig: (.*)$", prompt, re.MULTILINE)
    assert treffer, "keine BAUPLAN-Zeile im Prüf-Auftrag:\n%s" % prompt
    return treffer.group(1)


# =========================================================================== #
# F — Beispiele 1-3, 6 (Werkzeug), 22, 23 (Werkzeug)
# =========================================================================== #


def test_beispiel_1_wellen_plan_ist_pruefling_hauptplan_im_traeger(monkeypatch, tmp_path):
    """Beispiel 1: Gegeben Konzept `KONZEPT_X.md`, Wellen-Plan `BAUPLAN_X_W2.md` mit
    Kopfzeile `**Hauptplan:** [BAUPLAN_X](BAUPLAN_X.md)` und Ziel-Karte „Verweis auf
    den Hauptplan“ (ohne Versuchsobjekt-Zeile), Hauptplan mit `| **Versuchsobjekt** |
    keins |` · wenn `kontra.py treue --native N --plan-doc KONZEPT_X.md --plan-doc
    BAUPLAN_X_W2.md` (Motor gemockt) · dann Exit nicht 1; der Prüf-Auftrag nennt
    `BAUPLAN_X_W2.md` als BAUPLAN; der Grundlagen-Träger `TREUE_GRUNDLAGE.md` wird
    angelegt und enthält die Abschnitte „Quelle: Initiativenkonzept“ und „Quelle:
    Hauptplan“ mit dem vollen Wortlaut beider Dateien; `papier_datei` des Motors ist
    `[Träger, Wellen-Plan]`."""
    p = _baum(tmp_path)
    lauf = _kontra_treue(monkeypatch, tmp_path, [p["k"], p["w"]])

    assert lauf.code != 1, lauf.err
    assert len(lauf.befehle) == 1, "Motor muss genau einmal laufen: %s" % lauf.befehle
    assert _bauplan_zeile(lauf.prompt).endswith("BAUPLAN_X_W2.md"), lauf.prompt
    assert [name for name, _ in lauf.traeger[0]] == ["TREUE_GRUNDLAGE.md", "BAUPLAN_X_W2.md"], lauf.traeger
    traeger = lauf.traeger[0][0][1]
    assert traeger is not None, "Träger lag beim Motor-Aufruf nicht auf der Platte"
    text = traeger.decode("utf-8")
    assert "## Quelle: Initiativenkonzept" in text
    assert "## Quelle: Hauptplan" in text
    assert p["k"].read_bytes() in traeger, "Konzept nicht im vollen Wortlaut im Träger"
    assert p["h"].read_bytes() in traeger, "Hauptplan nicht im vollen Wortlaut im Träger"


def test_beispiel_1_loese_hauptplan_auf_liefert_den_hauptplan(tmp_path):
    """Beispiel 1 (Schnittstelle): Kopf-Link des Wellen-Plans zeigt auf einen vollen
    Hauptplan -> Status `aufgeloest`, Pfad und Text des Hauptplans, kein Grund."""
    p = _baum(tmp_path)
    status, pfad, text, grund = kontra.loese_hauptplan_auf(p["w"])
    assert status == "aufgeloest", (status, grund)
    assert _gleich(pfad, p["h"])
    assert text == p["h"].read_bytes().decode("utf-8")
    assert grund == ""


def test_beispiel_2_link_ins_leere_bricht_laut_ab_ohne_motor(monkeypatch, tmp_path):
    """Beispiel 2: Gegeben wie 1, aber der Hauptplan-Link zeigt auf eine nicht
    vorhandene Datei · wenn derselbe Aufruf · dann Exit 1, stderr `FEHLER: …` nennt
    den Link und „Hauptplan nicht auflösbar“; kein Motor-Aufruf."""
    p = _baum(tmp_path, welle=_wellen_plan("[BAUPLAN_FEHLT](BAUPLAN_FEHLT.md)"))
    lauf = _kontra_treue(monkeypatch, tmp_path, [p["k"], p["w"]])

    assert lauf.code == 1
    assert lauf.befehle == [], "bei nicht auflösbarem Hauptplan darf kein Motor laufen"
    assert "FEHLER:" in lauf.err
    assert "BAUPLAN_FEHLT.md" in lauf.err, lauf.err
    assert "Hauptplan nicht auflösbar" in lauf.err, lauf.err


def test_beispiel_2_loese_hauptplan_auf_link_nicht_aufloesbar(tmp_path):
    """Beispiel 2 (Schnittstelle): Link auf nicht vorhandene Datei -> Status
    `link_nicht_aufloesbar`, Grund „Hauptplan nicht auflösbar“ mit dem Link."""
    p = _baum(tmp_path, welle=_wellen_plan("[BAUPLAN_FEHLT](BAUPLAN_FEHLT.md)"))
    status, pfad, text, grund = kontra.loese_hauptplan_auf(p["w"])
    assert status == "link_nicht_aufloesbar", (status, grund)
    assert pfad is None and text is None
    assert "Hauptplan nicht auflösbar" in grund
    assert "BAUPLAN_FEHLT.md" in grund


def test_beispiel_3_gewoehnlicher_bauplan_laeuft_wie_heute(monkeypatch, tmp_path):
    """Beispiel 3: Gegeben Konzept und ein gewöhnlicher Bauplan ohne Kopfzeile
    `**Hauptplan:**` · wenn `kontra.py treue --plan-doc K --plan-doc P` · dann
    Verhalten und Prüf-Auftrag wie heute (kein Träger, Konzept und Bauplan gehen
    unmittelbar an den Motor)."""
    p = _baum(tmp_path)
    lauf = _kontra_treue(monkeypatch, tmp_path, [p["k"], p["p"]])

    assert lauf.code == 0, lauf.err
    assert len(lauf.befehle) == 1
    assert [name for name, _ in lauf.traeger[0]] == ["KONZEPT_X.md", "BAUPLAN_P.md"], lauf.traeger
    assert _bauplan_zeile(lauf.prompt).endswith("BAUPLAN_P.md")
    assert re.search(r"^KONZEPT — lies vollständig: .*KONZEPT_X\.md$", lauf.prompt, re.MULTILINE)
    assert "Wellen-Plan" not in lauf.prompt, "Zusatz für Wellen-Pläne darf hier nicht angehängt werden"
    assert lauf.ausgabe["konzept"] is not None
    assert lauf.ausgabe["grundlage"] == "Konzept"


def test_beispiel_3_loese_hauptplan_auf_kein_wellenplan(tmp_path):
    """Beispiel 3 (Schnittstelle): lesbares Papier ohne Kopf-Link (gewöhnlicher
    Bauplan, Konzept) -> Status `kein_wellenplan`, keine Meldung."""
    p = _baum(tmp_path)
    for papier in (p["p"], p["k"], p["h"]):
        status, pfad, text, grund = kontra.loese_hauptplan_auf(papier)
        assert status == "kein_wellenplan", (papier.name, status, grund)
        assert pfad is None and text is None
        assert grund == ""


def test_beispiel_6_konzept_keins_ersatzgrundlage_aus_dem_hauptplan(monkeypatch, tmp_path):
    """Beispiel 6 (Werkzeug-Teil): Gegeben `konzept_doc="keins"`, Hauptplan mit
    abgenommener Ziel-Karte, Wellen-Plan W (Ziel-Karte „Verweis auf den Hauptplan“
    ohne Hans-Abnahme) · wenn `kontra.py treue --plan-doc keins --plan-doc W` · dann
    löst die Auflösung vor `teile_treue_eingabe` den Hauptplan auf,
    `treue_ersatzgrundlage` läuft über den Text von H und bricht nicht ab; der Träger
    enthält die Ersatzgrundlage aus H (Kernziele im Wortlaut) und H als Quelle,
    Prüfling ist W."""
    p = _baum(tmp_path)
    lauf = _kontra_treue(monkeypatch, tmp_path, ["keins", p["w"]])

    assert lauf.code == 0, lauf.err
    assert len(lauf.befehle) == 1
    assert [name for name, _ in lauf.traeger[0]] == ["TREUE_GRUNDLAGE.md", "BAUPLAN_X_W2.md"], lauf.traeger
    assert _bauplan_zeile(lauf.prompt).endswith("BAUPLAN_X_W2.md")
    traeger = lauf.traeger[0][0][1]
    assert traeger is not None
    ersatz = kontra.treue_ersatzgrundlage(p["h"].read_bytes().decode("utf-8"))
    assert ersatz.encode("utf-8") in traeger, "Ersatzgrundlage (Kernziele im Wortlaut) aus H fehlt"
    assert "**Z1 — Test:**" in traeger.decode("utf-8")
    assert "## Quelle: Hauptplan" in traeger.decode("utf-8")
    assert p["h"].read_bytes() in traeger


def test_beispiel_6_teile_treue_eingabe_mit_hauptplan(tmp_path):
    """Beispiel 6 (Schnittstelle): `teile_treue_eingabe([(W, text)], hauptplan=(H,
    text))` — genau ein Plan, kein Konzept: Ersatzgrundlage aus dem Text des
    Hauptplans (nicht des Wellen-Plans), Prüfling bleibt W. Ohne `hauptplan` bricht
    derselbe Aufruf an der fehlenden Hans-Abnahme des Wellen-Plans ab (heutiges
    Verhalten)."""
    p = _baum(tmp_path)
    w_text = p["w"].read_bytes().decode("utf-8")
    h_text = p["h"].read_bytes().decode("utf-8")
    with pytest.raises(kontra.KontraFehler):
        kontra.teile_treue_eingabe([(p["w"], w_text)])
    grundlage, pruefling = kontra.teile_treue_eingabe([(p["w"], w_text)], (p["h"], h_text))
    assert grundlage == (p["h"], kontra.treue_ersatzgrundlage(h_text))
    assert pruefling == (p["w"], w_text)


def test_beispiel_22_neuer_warnsatz_im_wellen_fall(monkeypatch, tmp_path):
    """Beispiel 22: Gegeben wie Beispiel 6 · wenn `kontra.py treue` (Motor gemockt)
    läuft · dann stderr trägt den neuen Hinweis „Grundlage: abgenommene Ziel-Karte
    des Hauptplans <H>; geprüft wird der Wellen-Plan <W>“ und nicht den Satz „aus
    demselben Papier“; das Ausgabefeld `grundlage_vermerk` trägt denselben neuen
    Satz."""
    p = _baum(tmp_path)
    lauf = _kontra_treue(monkeypatch, tmp_path, ["keins", p["w"]])

    assert lauf.code == 0, lauf.err
    neu = re.compile(r"Grundlage: abgenommene Ziel-Karte des Hauptplans .*BAUPLAN_X\.md; "
                     r"geprüft wird der Wellen-Plan .*BAUPLAN_X_W2\.md")
    assert neu.search(lauf.err), lauf.err
    assert "aus demselben Papier" not in lauf.err
    vermerk = lauf.ausgabe["grundlage_vermerk"]
    assert neu.search(vermerk), vermerk
    assert "aus demselben Papier" not in vermerk


def test_beispiel_22_gegenprobe_einzelner_plan_alter_satz_unveraendert(monkeypatch, tmp_path):
    """Beispiel 22, Gegenprobe: Einzelner Plan ohne Kopf-Link (Ersatzfall von heute)
    -> alter Satz wörtlich unverändert."""
    alt = ("Grundlage und geprüfter Text aus demselben Papier — schwächere Prüfung: "
           "abgenommene Kernziele der Ziel-Karte, kein unabhängiges Konzept.")
    plan = _schreibe(tmp_path, _REL_VORHABEN + "/bauplaene/BAUPLAN_E.md", (
        "# BAUPLAN — E\n\n" + _KURZ + "## Ziel-Karte\n\n"
        "**Von Hans abgenommen am 2026-10-09** (Hans antwortete „1“).\n\n"
        "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 |\n\n"
        "**Kernziele Z1 (abgenommen, im Wortlaut):**\n\n"
        "- **Z1 — Zusage:** *„Die Maschine trägt die Zusage.“*\n\n" + _VISION +
        "## Wellen\nPlan-Volltext mit einer Welle\n"))
    lauf = _kontra_treue(monkeypatch, tmp_path, ["keins", plan])

    assert lauf.code == 0, lauf.err
    assert "HINWEIS: " + alt in lauf.err, lauf.err
    assert lauf.ausgabe["grundlage_vermerk"] == alt


@pytest.mark.parametrize("variante", ["stufe_klein", "pflichtfeld_fehlt"])
def test_beispiel_23_hauptplan_ohne_volle_ziel_karte_werkzeug(monkeypatch, tmp_path, variante):
    """Beispiel 23 (Werkzeug-Teil): Gegeben Wellen-Plan W mit `**Hauptplan:**
    [H](H.md)`, `H.md` ist eine vorhandene `BAUPLAN*.md` ohne volle Ziel-Karte
    (Ziel-Karte „entfällt, Stufe klein“ oder Pflichtfeld fehlt) · wenn `kontra.py
    treue --plan-doc K --plan-doc W` · dann Exit 1, stderr nennt „Nachreich-Pflicht
    am Hauptplan“ und den Pfad von H, nicht „nicht auflösbar“; kein Motor-Aufruf."""
    haupt = (_HAUPTPLAN_KLEIN if variante == "stufe_klein"
             else _HAUPTPLAN_VOLL.replace(_PRUEFTERMIN_ZEILE, ""))
    assert variante == "stufe_klein" or haupt != _HAUPTPLAN_VOLL
    p = _baum(tmp_path, haupt=haupt)
    lauf = _kontra_treue(monkeypatch, tmp_path, [p["k"], p["w"]])

    assert lauf.code == 1
    assert lauf.befehle == []
    assert "Nachreich-Pflicht am Hauptplan" in lauf.err, lauf.err
    assert "BAUPLAN_X.md" in lauf.err, lauf.err
    assert "nicht auflösbar" not in lauf.err, lauf.err


@pytest.mark.parametrize("variante", ["stufe_klein", "pflichtfeld_fehlt"])
def test_beispiel_23_loese_hauptplan_auf_hauptplan_unvollstaendig(tmp_path, variante):
    """Beispiel 23 (Schnittstelle): vorhandene lesbare `BAUPLAN*.md` ohne volle
    Ziel-Karte -> Status `hauptplan_unvollstaendig`, Grund „Nachreich-Pflicht am
    Hauptplan“ mit dem Pfad von H, nicht „nicht auflösbar“."""
    haupt = (_HAUPTPLAN_KLEIN if variante == "stufe_klein"
             else _HAUPTPLAN_VOLL.replace(_PRUEFTERMIN_ZEILE, ""))
    p = _baum(tmp_path, haupt=haupt)
    status, _pfad, _text, grund = kontra.loese_hauptplan_auf(p["w"])
    assert status == "hauptplan_unvollstaendig", (status, grund)
    assert "Nachreich-Pflicht am Hauptplan" in grund
    assert "BAUPLAN_X.md" in grund
    assert "nicht auflösbar" not in grund


# =========================================================================== #
# F — Beispiele 4, 5, 6 (Graph), 20, 23 (Graph), 24: treue_node
# =========================================================================== #


def _treue_state(wurzel, **over):
    st = {
        "welle_id": "TEST-pflege-fgh-treue", "set_id": "ticket-1659", "native": "claude",
        "vorfeld_tor_scharf": True, "vorfeld_block_grund": None,
        "workspace_root": str(wurzel),
        "plan_docs": [W_REL], "konzept_doc": K_REL, "hauptplan_doc": H_REL,
    }
    st.update(over)
    return st


def _treue_node(state):
    """`treue_node` am echten Einstieg. Die Prozessnaht liefert Exit 3
    (Geheimnis-Riegel): der Knoten bricht danach ohne Berichtsdatei ab, der erste
    Befehl ist aber vollstaendig aufgezeichnet. Wertung nur ueber Befehl und
    Block-Grund, nie ueber die Treue-Felder."""
    aufrufe = []

    def runner(cmd, *a, **k):
        aufrufe.append([str(c) for c in cmd])
        return FakeCompletedProcess(3, "", "")

    with patch.object(subprocess, "run", side_effect=runner):
        out = gp.treue_node(state)
    return out, aufrufe


def _plan_doc_werte(cmd):
    return [cmd[i + 1] for i, t in enumerate(cmd) if t == "--plan-doc"]


def test_beispiel_4_graph_gibt_den_wellen_plan_weiter_nicht_den_hauptplan(tmp_path):
    """Beispiel 4: Gegeben Graph-Zustand `konzept_doc=K`, `hauptplan_doc=H`,
    `plan_docs=[W]`, Kopf von W verlinkt H · wenn `treue_node` läuft (Subprozess
    gemockt) · dann der Befehl enthält `--plan-doc K --plan-doc W`, nicht H."""
    _baum(tmp_path)
    out, aufrufe = _treue_node(_treue_state(tmp_path))

    assert out.get("vorfeld_block_grund") is None or "Treue-Station" in out["vorfeld_block_grund"], out
    assert len(aufrufe) == 1, "der Knoten muss den Motor-Befehl absetzen: %s" % aufrufe
    werte = _plan_doc_werte(aufrufe[0])
    assert len(werte) == 2 and _gleich(werte[0], tmp_path / K_REL), werte
    assert _gleich(werte[1], tmp_path / W_REL), "Prüfling ist der Wellen-Plan, nicht der Hauptplan: %s" % werte
    assert not any(_gleich(w, tmp_path / H_REL) for w in werte)


def test_beispiel_5_widerspruch_hauptplan_angabe_zum_kopf_haelt_vor_dem_lauf(tmp_path):
    """Beispiel 5: Gegeben wie 4, aber `hauptplan_doc=H2` (anderes Papier als der Link
    im Kopf von W) · wenn `treue_node` läuft · dann `vorfeld_block_grund` nennt beide
    Pfade („Hauptplan-Angabe widerspricht dem Kopf des Wellen-Plans“); kein
    Subprozess."""
    _baum(tmp_path)
    _schreibe(tmp_path, H2_REL, _HAUPTPLAN_VOLL)
    out, aufrufe = _treue_node(_treue_state(tmp_path, hauptplan_doc=H2_REL))

    assert aufrufe == [], "bei widersprüchlicher Hauptplan-Angabe darf kein Subprozess laufen"
    grund = out.get("vorfeld_block_grund") or ""
    assert "Hauptplan-Angabe widerspricht dem Kopf des Wellen-Plans" in grund, out
    assert "BAUPLAN_X.md" in grund, "aufgelöster Hauptplan aus dem Kopf fehlt: " + grund
    assert "BAUPLAN_Y.md" in grund, "angegebener Hauptplan fehlt: " + grund


def test_beispiel_5_mehrere_wellen_plaene_sind_ein_benannter_halt(tmp_path):
    """Beispiel 5 (Ergänzung aus Bau-Auftrag F3): zwei Wellen-Pläne in `plan_docs` ->
    benannter Halt „mehrere Wellen-Pläne in plan_docs“, kein Subprozess."""
    _baum(tmp_path)
    w2_rel = _REL_VORHABEN + "/bauplaene/BAUPLAN_X_W3.md"
    _schreibe(tmp_path, w2_rel, _wellen_plan())
    out, aufrufe = _treue_node(_treue_state(tmp_path, plan_docs=[W_REL, w2_rel]))

    assert aufrufe == []
    assert "mehrere Wellen-Pläne in plan_docs" in (out.get("vorfeld_block_grund") or ""), out


def test_beispiel_6_graph_konzept_keins_gibt_den_wellen_plan_weiter(tmp_path):
    """Beispiel 6 (Graph-Teil): Gegeben `konzept_doc="keins"`, `hauptplan_doc=H` mit
    abgenommener Ziel-Karte, `plan_docs=[W]` · wenn `treue_node` läuft · dann Befehl
    `--plan-doc keins --plan-doc W`."""
    _baum(tmp_path)
    _out, aufrufe = _treue_node(_treue_state(tmp_path, konzept_doc="keins"))

    assert len(aufrufe) == 1, aufrufe
    werte = _plan_doc_werte(aufrufe[0])
    assert werte[0] == "keins", werte
    assert len(werte) == 2 and _gleich(werte[1], tmp_path / W_REL), werte


def test_beispiel_6_gegenprobe_ohne_hauptplan_kopf_wie_heute(tmp_path):
    """Beispiel 6, Gegenprobe: `plan_docs=[P]` ohne Hauptplan-Kopf -> Befehl
    `--plan-doc keins --plan-doc H` wie heute."""
    _baum(tmp_path)
    _out, aufrufe = _treue_node(_treue_state(tmp_path, konzept_doc="keins", plan_docs=[P_REL]))

    assert len(aufrufe) == 1, aufrufe
    werte = _plan_doc_werte(aufrufe[0])
    assert werte[0] == "keins", werte
    assert len(werte) == 2 and _gleich(werte[1], tmp_path / H_REL), werte


def test_beispiel_20_link_ins_leere_im_graph_kein_stiller_rueckfall(tmp_path):
    """Beispiel 20: Gegeben Graph-Zustand mit `plan_docs=[W]`, Kopf von W enthält
    `**Hauptplan:** [H](FEHLT.md)` (Datei nicht vorhanden), `hauptplan_doc=H`
    (vorhanden) · wenn `treue_node` läuft (Subprozess gemockt) · dann
    `vorfeld_block_grund` nennt W und den Link; es gibt keinen Subprozess-Aufruf und
    keinen Befehl mit H als Bauplan (kein stiller Rückfall)."""
    _baum(tmp_path, welle=_wellen_plan("[H](FEHLT.md)"))
    out, aufrufe = _treue_node(_treue_state(tmp_path))

    assert aufrufe == [], "stiller Rückfall auf --hauptplan-doc: %s" % aufrufe
    grund = out.get("vorfeld_block_grund") or ""
    assert "BAUPLAN_X_W2.md" in grund, grund
    assert "FEHLT.md" in grund, grund
    assert "Hauptplan nicht auflösbar" in grund, grund


@pytest.mark.parametrize("variante", ["stufe_klein", "pflichtfeld_fehlt"])
def test_beispiel_23_hauptplan_ohne_volle_ziel_karte_im_graph(tmp_path, variante):
    """Beispiel 23 (Graph-Teil): im Graph (`plan_docs=[W]`) dieselbe Meldung als
    `vorfeld_block_grund`, kein Subprozess, kein Rückfall auf `--hauptplan-doc`."""
    haupt = (_HAUPTPLAN_KLEIN if variante == "stufe_klein"
             else _HAUPTPLAN_VOLL.replace(_PRUEFTERMIN_ZEILE, ""))
    _baum(tmp_path, haupt=haupt)
    out, aufrufe = _treue_node(_treue_state(tmp_path))

    assert aufrufe == [], "Rückfall auf --hauptplan-doc: %s" % aufrufe
    grund = out.get("vorfeld_block_grund") or ""
    assert "Nachreich-Pflicht am Hauptplan" in grund, grund
    assert "BAUPLAN_X.md" in grund, grund
    assert "nicht auflösbar" not in grund, grund


@pytest.mark.parametrize("rel", [K_REL, H_REL], ids=["konzept", "bauplan"])
def test_beispiel_24_nicht_vorhandenes_plan_papier_haelt_laut(tmp_path, rel):
    """Beispiel 24: Gegeben Graph-Zustand wie `tests/test_graph_treue_beispiele.py:
    127-128` (`plan_docs=["<Vorhaben>/konzepte/KONZEPT_X.md"]`), die Datei ist nicht
    vorhanden; ebenso `plan_docs=["<Vorhaben>/bauplaene/BAUPLAN_X.md"]` (nicht
    vorhanden) · wenn `treue_node` läuft (Subprozess gemockt) · dann
    `vorfeld_block_grund` „Plan-Papier nicht lesbar: <pfad>“, kein Subprozess, kein
    stiller Rückfall auf `--hauptplan-doc`."""
    (tmp_path / "docs").mkdir()
    _schreibe(tmp_path, H2_REL, _HAUPTPLAN_VOLL)       # das Hauptplan-Papier der Angabe existiert
    out, aufrufe = _treue_node(_treue_state(tmp_path, plan_docs=[rel], hauptplan_doc=H2_REL))

    assert aufrufe == [], "stiller Rückfall auf --hauptplan-doc: %s" % aufrufe
    grund = out.get("vorfeld_block_grund") or ""
    assert "Plan-Papier nicht lesbar" in grund, out
    assert Path(rel).name in grund, grund


def test_beispiel_24_loese_hauptplan_auf_papier_nicht_lesbar(tmp_path):
    """Beispiel 24 (Schnittstelle): Datei fehlt -> Status `papier_nicht_lesbar`, Grund
    „Plan-Papier nicht lesbar: <pfad>“ (ob Wellen-Plan, ist dann nicht feststellbar)."""
    fehlt = tmp_path / "docs" / "BAUPLAN_GIBT_ES_NICHT.md"
    status, pfad, text, grund = kontra.loese_hauptplan_auf(fehlt)
    assert status == "papier_nicht_lesbar", (status, grund)
    assert pfad is None and text is None
    assert "Plan-Papier nicht lesbar" in grund
    assert "BAUPLAN_GIBT_ES_NICHT.md" in grund


@pytest.mark.parametrize("rel", [K_REL, P_REL], ids=["konzept", "bauplan"])
def test_beispiel_24_gegenprobe_lesbares_papier_ohne_kopf_link_heutiger_weg(tmp_path, rel):
    """Beispiel 24, Gegenprobe: dieselbe `plan_docs`-Angabe, aber die Datei existiert
    (Fixture, lesbar, kein Kopf-Link) -> heutiger Weg: Befehl `--plan-doc <Konzept|
    keins> --plan-doc <hauptplan_doc>`, keine Meldung „nicht lesbar“."""
    _baum(tmp_path)
    out, aufrufe = _treue_node(_treue_state(tmp_path, plan_docs=[rel]))

    assert "nicht lesbar" not in (out.get("vorfeld_block_grund") or ""), out
    assert len(aufrufe) == 1, aufrufe
    werte = _plan_doc_werte(aufrufe[0])
    assert len(werte) == 2 and _gleich(werte[0], tmp_path / K_REL), werte
    assert _gleich(werte[1], tmp_path / H_REL), werte


# =========================================================================== #
# G — Beispiele 7-12: mehrere Test-Pfade
# =========================================================================== #


@pytest.fixture
def _starter_umgebung(tmp_path, monkeypatch):
    """Wie `tests/test_graph_starter.py`: kein Anbieterabruf, Logs im Testordner,
    feste Ticket-Kennung."""
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    # Plan-Papier als Testdaten: der Vorflug liest es unter `gs.REPO_ROOT`.
    steuer = tmp_path / "steuer"
    (steuer / _PLAN_FENSTER).parent.mkdir(parents=True)
    (steuer / _PLAN_FENSTER).write_text("# Plan (Testdaten)\n", encoding="utf-8")
    monkeypatch.setattr(gs, "REPO_ROOT", str(steuer))


def _starter_argv(tmp_path, test_pfade):
    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True, exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = [
        # SYS-GRAPH-PFLEGE-01, Pruefung Runde 2: Papier ohne Regel-Pfad-Nennung
        # im vollen Text — der Vorflug (f) weist Papiere ab, die einen Listen-
        # Pfad nennen.
        "--plan-doc", _PLAN_FENSTER,
        "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--plan-modell", "claude-sonnet-5-5",
        "--build-task-file", str(task),
        "--prompt-file", str(prompt),
        "--build-out-dir", str(bau),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
    ]
    for pfad in test_pfade:
        argv += ["--test-path", str(pfad)]
    return argv


def _starter_lauf(monkeypatch, argv):
    aufrufe = []

    def lauf(cmd, python, log_pfad):
        aufrufe.append(list(cmd))
        return gs.LaufStart(4242, None)

    monkeypatch.setattr(gs, "_starte_lauf", lauf)
    return gs.main(argv), aufrufe


def _test_pfad_werte(cmd):
    return [cmd[i + 1] for i, t in enumerate(cmd) if t == "--test-path"]


def test_beispiel_7_starter_reicht_mehrere_test_pfade_in_reihenfolge_durch(
        tmp_path, monkeypatch, _starter_umgebung):
    """Beispiel 7: Gegeben Starter-Aufruf mit `--build-out-dir B --test-path
    B/tests/a.py --test-path B/tests/b.py` · wenn der Starter die Argumente an den
    Graphen reicht · dann der Graph-Aufruf enthält `--test-path B/tests/a.py
    --test-path B/tests/b.py` in dieser Reihenfolge."""
    bau = tmp_path / "baum"
    a, b = bau / "tests" / "a.py", bau / "tests" / "b.py"
    # #5342: der Starter prueft jeden --test-path auf Existenz im Bau-Ordner;
    # die beiden Dateien sind Eingaben des Beispiels, also hier anlegen.
    a.parent.mkdir(parents=True, exist_ok=True)
    a.write_text("def test_a():\n    assert True\n", encoding="utf-8")
    b.write_text("def test_b():\n    assert True\n", encoding="utf-8")
    argv = _starter_argv(tmp_path, [a, b])
    rc, aufrufe = _starter_lauf(monkeypatch, argv)

    assert rc == 0
    assert len(aufrufe) == 1
    assert _test_pfad_werte(aufrufe[0]) == [str(a), str(b)], aufrufe[0]


def test_beispiel_7_starter_parser_sammelt_test_pfade_als_liste(tmp_path):
    """Beispiel 7 (Parser): `--test-path` ist wiederholbar; `args.test_path` ist
    `None` oder eine Liste (`action="append"`)."""
    basis = _starter_argv(tmp_path, [])
    assert gs.build_parser().parse_args(basis).test_path is None
    zwei = gs.build_parser().parse_args(basis + ["--test-path", "x/a.py", "--test-path", "x/b.py"])
    assert zwei.test_path == ["x/a.py", "x/b.py"]
    eins = gs.build_parser().parse_args(basis + ["--test-path", "x/a.py"])
    assert eins.test_path == ["x/a.py"]


def test_beispiel_7_einzelner_test_pfad_bleibt_ein_paar(tmp_path, monkeypatch, _starter_umgebung):
    """Beispiel 7 (Rückwärts-Verträglichkeit): ein einzelner `--test-path` erscheint
    im Graph-Aufruf genau einmal, unverändert."""
    a = tmp_path / "baum" / "tests"
    rc, aufrufe = _starter_lauf(monkeypatch, _starter_argv(tmp_path, [a]))

    assert rc == 0
    assert _test_pfad_werte(aufrufe[0]) == [str(a)]


@pytest.mark.parametrize("ausserhalb_ist", ["zweiter", "erster"])
def test_beispiel_8_pfad_ausserhalb_des_bau_ordners_wird_genau_genannt(
        tmp_path, monkeypatch, capsys, _starter_umgebung, ausserhalb_ist):
    """Beispiel 8: Gegeben wie 7, aber `b.py` liegt außerhalb von B · wenn der Starter
    prüft (`_test_pfad_im_bau_ordner`) · dann `_fail` nennt genau diesen Pfad („liegt
    NICHT innerhalb --build-out-dir“); der erste Pfad allein hätte bestanden. (Zweite
    Fassung: der Pfad außerhalb steht zuerst — heute gewinnt der letzte Wert.)"""
    bau = tmp_path / "baum"
    innen = bau / "tests" / "a.py"
    aussen = tmp_path / "anderswo" / "b.py"
    reihenfolge = [innen, aussen] if ausserhalb_ist == "zweiter" else [aussen, innen]
    rc, aufrufe = _starter_lauf(monkeypatch, _starter_argv(tmp_path, reihenfolge))

    err = capsys.readouterr().err
    assert rc == 2, err
    assert aufrufe == [], "der Graph darf nicht gestartet werden"
    assert "liegt NICHT innerhalb --build-out-dir" in err, err
    assert os.path.realpath(str(aussen)) in err, err
    assert os.path.realpath(str(innen)) not in err, "gemeldet werden darf nur der falsche Pfad: " + err


@pytest.fixture
def _test_knoten(tmp_path, monkeypatch):
    """Hilfe fuer `test_node`: leerer Arbeitsbaum, fester Commit-Stempel."""
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    return tmp_path


def _test_state(arbeitsbaum, test_path, **over):
    st = {
        "welle_id": "TEST-pflege-fgh-g", "set_id": "ticket-1659",
        "build_out_dir": str(arbeitsbaum), "workspace_root": str(arbeitsbaum),
        "test_path": test_path, "test_returncode": None, "test_commit_sha": None,
    }
    st.update(over)
    return st


def _test_node_befehl(state):
    aufrufe = []

    def runner(cmd, *a, **k):
        aufrufe.append([str(c) for c in cmd])
        return FakeCompletedProcess(0, "1 passed", "")

    with patch.object(subprocess, "run", side_effect=runner):
        gp.test_node(state)
    assert len(aufrufe) == 1, aufrufe
    return aufrufe[0]


def test_beispiel_9_test_node_faehrt_alle_test_pfade(_test_knoten):
    """Beispiel 9: Gegeben Zustand `test_path=["tests/a.py","tests/b.py"]` (beide im
    Arbeitsbaum vorhanden) · wenn `test_node` läuft (Subprozess gemockt) · dann der
    Befehl ist `[python, -m, pytest, tests/a.py, tests/b.py]` (bei scharfem Tor
    gefolgt von `-o addopts= --junit-xml=…`)."""
    cmd = _test_node_befehl(_test_state(_test_knoten, ["tests/a.py", "tests/b.py"]))
    assert cmd == [sys.executable, "-m", "pytest", "tests/a.py", "tests/b.py"], cmd


def test_beispiel_9_scharfes_tor_haengt_die_optionen_hinter_alle_pfade(_test_knoten):
    """Beispiel 9 (scharfes Tor): `-o addopts= --junit-xml=…` folgt auf beide Pfade."""
    cmd = _test_node_befehl(_test_state(_test_knoten, ["tests/a.py", "tests/b.py"],
                                        uebernahme_tor_scharf=True))
    assert cmd[:5] == [sys.executable, "-m", "pytest", "tests/a.py", "tests/b.py"], cmd
    assert cmd[5:7] == ["-o", "addopts="], cmd
    assert cmd[7].startswith("--junit-xml="), cmd
    assert len(cmd) == 8, cmd


def test_beispiel_9_hilfsfunktion_test_pfade():
    """Beispiel 9 (Schnittstelle): `_test_pfade(state)` — Text -> `[Text]`, Liste ->
    Liste, sonst `[]`."""
    assert gp._test_pfade({"test_path": "tests/a.py"}) == ["tests/a.py"]
    assert gp._test_pfade({"test_path": ["tests/a.py", "tests/b.py"]}) == ["tests/a.py", "tests/b.py"]
    assert gp._test_pfade({"test_path": None}) == []
    assert gp._test_pfade({}) == []


def test_beispiel_10_alt_form_text_bleibt_ein_pfad(_test_knoten):
    """Beispiel 10: Gegeben Zustand `test_path="tests/a.py"` (Alt-Form, z. B. aus einem
    alten Faden) · wenn `test_node` läuft · dann Befehl `[python, -m, pytest,
    tests/a.py]` wie heute."""
    cmd = _test_node_befehl(_test_state(_test_knoten, "tests/a.py"))
    assert cmd == [sys.executable, "-m", "pytest", "tests/a.py"], cmd


def _e4_state(baum, test_path):
    return {"build_out_dir": str(baum), "workspace_root": str(baum), "test_path": test_path}


def test_beispiel_11_fehlender_pfad_in_der_liste_wird_genannt(tmp_path):
    """Beispiel 11: Gegeben `test_path=["tests/a.py","tests/gibt_es_nicht.py"]` · wenn
    `e4_uebernahme_pruefen` läuft · dann Block-Grund nennt den fehlenden Pfad. (Mit
    einer Liste aus vorhandenen Pfaden gibt es keinen Block.)"""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "a.py").write_text("def test_a(): pass\n", encoding="utf-8")
    (tmp_path / "tests" / "b.py").write_text("def test_b(): pass\n", encoding="utf-8")

    assert gp.e4_uebernahme_pruefen(_e4_state(tmp_path, ["tests/a.py", "tests/b.py"]),
                                    cwd=str(tmp_path)) is None
    grund = gp.e4_uebernahme_pruefen(_e4_state(tmp_path, ["tests/a.py", "tests/gibt_es_nicht.py"]),
                                     cwd=str(tmp_path))
    assert grund is not None
    assert "gibt_es_nicht.py" in grund, grund
    # Auch wenn der fehlende Pfad vorn steht (kein Zufallstreffer auf den letzten Wert).
    grund = gp.e4_uebernahme_pruefen(_e4_state(tmp_path, ["tests/gibt_es_nicht.py", "tests/a.py"]),
                                     cwd=str(tmp_path))
    assert grund is not None and "gibt_es_nicht.py" in grund, grund


def test_beispiel_11_option_statt_pfad_in_der_liste_blockt(tmp_path):
    """Beispiel 11: und `test_path=["tests/a.py","--version"]` -> Block-Grund „beginnt
    mit '-'“ (Option statt Pfad)."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "a.py").write_text("def test_a(): pass\n", encoding="utf-8")
    for pfade in (["tests/a.py", "--version"], ["--version", "tests/a.py"]):
        grund = gp.e4_uebernahme_pruefen(_e4_state(tmp_path, pfade), cwd=str(tmp_path))
        assert grund is not None
        assert "beginnt mit '-'" in grund, grund
        assert "--version" in grund, grund


_GRAPH_PFLICHT_OHNE_TEST_PFAD = [
    "--welle-id", "TEST-pflege-fgh", "--set-id", "ticket-1659",
    "--build-cli", "opencode", "--build-model", "m", "--build-task-file", "t.md",
    "--build-out-dir", "out", "--native", "claude", "--prompt-file", "p.md",
]


def test_beispiel_12_voll_lauf_ohne_test_pfad_bleibt_argparse_pflicht(capsys):
    """Beispiel 12: Gegeben Voll-Lauf ohne `--test-path` · wenn der Graph-Parser läuft
    · dann argparse-Fehler „required: test_path“ wie heute."""
    with pytest.raises(SystemExit) as exc:
        gp.main(list(_GRAPH_PFLICHT_OHNE_TEST_PFAD))
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "required" in err and "--test-path" in err, err


def test_beispiel_12_graph_parser_sammelt_wiederholte_test_pfade():
    """Beispiel 12 (Parser, Gegenstück zu 7): der Graph-Parser nimmt `--test-path`
    mehrfach, in der genannten Reihenfolge; fehlt es, bleibt der Wert `None`."""
    parser = gp._build_arg_parser()
    assert parser.parse_args(_GRAPH_PFLICHT_OHNE_TEST_PFAD).test_path is None
    args = parser.parse_args(_GRAPH_PFLICHT_OHNE_TEST_PFAD
                             + ["--test-path", "tests/a.py", "--test-path", "tests/b.py"])
    assert args.test_path == ["tests/a.py", "tests/b.py"]


def test_beispiel_12_projekt_datei_meldung_nennt_beide_pfade(tmp_path, monkeypatch, capsys):
    """Beispiel 12: und im Arbeitsbaum liegt `ks-projekt.json` -> stderr nennt beide
    Pfade („wirkt nicht auf den Befehl“)."""
    (tmp_path / "ks-projekt.json").write_text('{"test": ["python", "-c", "pass"]}', encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    def runner(cmd, *a, **k):
        return FakeCompletedProcess(0, "", "")

    with patch.object(subprocess, "run", side_effect=runner):
        gp.test_node(_test_state(tmp_path, ["tests/a.py", "tests/b.py"]))
    err = capsys.readouterr().err
    assert "wirkt nicht auf den Befehl" in err, err
    assert "tests/a.py" in err and "tests/b.py" in err, err


# =========================================================================== #
# H — Beispiele 13-18, 21: Zustandsdatei
# =========================================================================== #


@pytest.fixture
def cp_dir():
    """Wegwerf-Ordner INNERHALB des Worktrees (Checkpoint-Schranke des Graphen)."""
    basis = REPO_ROOT / "_runtime" / "_pytest"
    basis.mkdir(parents=True, exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=str(basis)))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _h_state(cp_dir):
    return {
        "welle_id": "TEST-fgh-h-%s" % uuid.uuid4().hex[:8],
        "set_id": "ticket-9002",
        "build_cli": "opencode", "build_model": "some-model",
        "build_task_file": "task.md", "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py", "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude", "prompt_file": "prompt.md",
        "pruefen_returncode": None, "pruefen_verdict": None,
        "checkpoint_db": str(cp_dir / "cp.sqlite"),
    }


class _Prozesse:
    """Attrappe der Prozessgrenze fuer den 3-Knoten-Lauf (Bau, Test, Pruefen)."""

    def __init__(self, beobachter=None, wirft_bei=None):
        self.aufrufe = []
        self.beobachter = beobachter
        self.wirft_bei = wirft_bei

    def __call__(self, cmd, capture_output=True, text=True, **_kw):
        self.aufrufe.append([str(c) for c in cmd])
        nummer = len(self.aufrufe)
        if self.beobachter is not None:
            self.beobachter(nummer)
        if self.wirft_bei == nummer:
            raise RuntimeError("Knoten %d bricht ab" % nummer)
        return FakeCompletedProcess(0, "GO")


def _lauf(monkeypatch, state, prozesse, **run_kw):
    # Papier liegt in dieser Testwelt bewusst im ignorierten Wegwerf-Checkpoint-Baum.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(Path(state["checkpoint_db"]).parent))
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    with patch.object(subprocess, "run", side_effect=prozesse):
        return gp.run(state, **run_kw)


def _lies_json(pfad):
    """Inhalt als JSON, oder None, wenn die Datei fehlt; ungueltig -> Marker."""
    pfad = Path(pfad)
    if not pfad.is_file():
        return None
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except ValueError:
        return "UNGUELTIGES-JSON"


def test_beispiel_13_fehlender_ordner_wird_angelegt_datei_ist_json(tmp_path, monkeypatch, cp_dir):
    """Beispiel 13: Gegeben `state_out_path=<tmp>/neu/tief/state.json` (Ordner fehlt) ·
    wenn `run(state, state_out_path=…)` mit Test-Doppeln · dann kein
    `FileNotFoundError`; die Datei existiert und ist gültiges JSON."""
    state_out = tmp_path / "neu" / "tief" / "state.json"
    assert not state_out.parent.exists()
    final = _lauf(monkeypatch, _h_state(cp_dir), _Prozesse(), state_out_path=str(state_out))

    assert final["build_returncode"] == 0
    persistiert = _lies_json(state_out)
    assert isinstance(persistiert, dict), persistiert
    assert persistiert["pruefen_returncode"] == 0


def test_beispiel_14_ordner_existiert_vor_dem_ersten_knoten(tmp_path, monkeypatch, cp_dir):
    """Beispiel 14: Gegeben wie 13 · wenn der erste Knoten-Subprozess (gemockt)
    startet · dann der Ordner existiert schon (er wird vor dem ersten Knoten angelegt,
    nicht erst am Ende)."""
    state_out = tmp_path / "neu" / "tief" / "state.json"
    beim_ersten_aufruf = []

    def beobachte(nummer):
        if nummer == 1:
            beim_ersten_aufruf.append(state_out.parent.is_dir())

    try:
        _lauf(monkeypatch, _h_state(cp_dir), _Prozesse(beobachte), state_out_path=str(state_out))
    except OSError:
        pass   # heutiger Stand: Schreibfehler am Ende; die Aussage unten ist der Beleg
    assert beim_ersten_aufruf == [True], "Ordner lag beim ersten Knoten-Aufruf noch nicht vor"


def test_beispiel_15_datei_ist_nach_jedem_knoten_aktuell(tmp_path, monkeypatch, cp_dir):
    """Beispiel 15: Gegeben Lauf mit drei Knoten-Subprozessen · wenn der zweite und
    dritte Aufruf (gemockt) startet · dann die Datei existiert, ist gültiges JSON und
    trägt das Ergebnis des Vorknotens (`build_returncode == 0` beim Test-Aufruf,
    `test_returncode == 0` beim Prüf-Aufruf). Das ersetzt die bisherige Aussage „erst
    nach Lauf-Ende“ in `tests/test_graph_prototype_w_graph2.py:502`."""
    state_out = tmp_path / "state.json"
    gesehen = {}

    def beobachte(nummer):
        gesehen[nummer] = _lies_json(state_out)

    prozesse = _Prozesse(beobachte)
    final = _lauf(monkeypatch, _h_state(cp_dir), prozesse, state_out_path=str(state_out))

    assert len(prozesse.aufrufe) == 3
    assert isinstance(gesehen[2], dict), "beim Test-Aufruf gibt es keine gültige Zustandsdatei: %r" % (gesehen[2],)
    assert gesehen[2]["build_returncode"] == 0
    assert gesehen[2].get("test_returncode") is None
    assert isinstance(gesehen[3], dict), "beim Prüf-Aufruf gibt es keine gültige Zustandsdatei: %r" % (gesehen[3],)
    assert gesehen[3]["test_returncode"] == 0
    # Am Ende steht der Endzustand wie heute.
    end = _lies_json(state_out)
    assert end["pruefen_returncode"] == 0 == final["pruefen_returncode"]
    assert end["test_commit_sha"] == "deadbeef"


def _antwort_halt_lauf(berichte, cp_dir, state_out, monkeypatch):
    """Echter Graph bis zum Antwort-Halt nach der Treue (1 von 2 -> offener Punkt).
    Muster `_voller_lauf` aus `tests/test_graph_treue_beispiele.py`, mit
    Zustandsdatei. Die Plan-Papiere liegen (vorhanden, lesbar) unter
    `_runtime/_pytest/` im Worktree."""
    # Diese vorhandenen Wegwerf-Papiere liegen im eigenen Worktree, nicht im Partner-Ticket.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(REPO_ROOT))
    papier_rel = "_runtime/_pytest/%s" % berichte.welle_id
    konzept_rel, haupt_rel = papier_rel + "/KONZEPT_X.md", papier_rel + "/BAUPLAN_X.md"
    _schreibe(REPO_ROOT, konzept_rel, _KONZEPT)
    _schreibe(REPO_ROOT, haupt_rel, _HAUPTPLAN_VOLL)
    state = _graph_state(
        cp_dir, welle_id=berichte.welle_id, bau_go_tor_scharf=True,
        steuer_profil_name="vor_bau", vorfeld_tor_scharf=True,
        plan_docs=[konzept_rel], konzept_doc=konzept_rel, hauptplan_doc=haupt_rel)
    erwartet = _erwartete_treue_argv(state)
    stdout = _eins_von_zwei()

    def runner(cmd, *a, **k):
        cmd = [str(c) for c in cmd]
        if _ist_treue_aufruf(cmd):
            if _argv_gleich(cmd, erwartet):
                return FakeCompletedProcess(2, stdout)
            return FakeCompletedProcess(99, "", "Stub: falscher Treue-Befehl")
        if str(gp.KONTRA_SCRIPT) in cmd:
            return FakeCompletedProcess(0, json.dumps({
                "angriffs_datei": "C:/tmp/ks_kontra_x.md", "auswertbar": 1,
                "gegencheck": {"findings": []}}))
        if str(gp.GEGENCHECK_SCRIPT) in cmd:
            return FakeCompletedProcess(0, json.dumps({
                "native": "claude", "native_key": "claude",
                "findings": [_gc_finding("claude", "claude-sonnet-5-5"),
                             _gc_finding("opencode", "openai/gpt-6.1-sol")],
                "exit_verdict": "GO"}))
        return FakeCompletedProcess(0, "")

    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    try:
        with patch.object(subprocess, "run", side_effect=runner):
            final = gp.run(state, state_out_path=str(state_out))
    finally:
        shutil.rmtree(REPO_ROOT / papier_rel, ignore_errors=True)
    berichte.merke(final.get("treue_berichte"))
    return final


@pytest.mark.parametrize("ordner_vorhanden", [True, False], ids=["ordner_da", "ordner_fehlt"])
def test_beispiel_16_antwort_halt_schreibt_treue_felder_und_interrupt(
        tmp_path, monkeypatch, berichte, ordner_vorhanden):
    """Beispiel 16: Gegeben der Lauf hält am Antwort-Halt nach Treue (`__interrupt__`)
    · wenn `run` zurückkehrt · dann die Datei trägt die Treue-Felder und den
    `__interrupt__`-Eintrag; Exit 2 wie heute (Exit 2 ist `main()` bei offenem
    `__interrupt__`; hier: `bau_go_wartet`). Mit vorhandenem Ordner ist das heute
    schon so (Gegenprobe), mit fehlendem Ordner nicht."""
    cp = _runtime_dir()
    try:
        state_out = (tmp_path / "state.json") if ordner_vorhanden else (tmp_path / "fehlt" / "state.json")
        final = _antwort_halt_lauf(berichte, cp, state_out, monkeypatch)
    finally:
        shutil.rmtree(cp, ignore_errors=True)

    assert gp.bau_go_wartet(final), "der Lauf sollte am Antwort-Halt stehen"
    persistiert = _lies_json(state_out)
    assert isinstance(persistiert, dict), persistiert
    assert persistiert["treue_geprueft_von"] == "1 von 2"
    assert persistiert["treue_returncode"] == 2
    assert persistiert.get("treue_berichte")
    assert persistiert.get("__interrupt__"), "der __interrupt__-Eintrag fehlt in der Zustandsdatei"


def test_beispiel_17_ausnahme_im_knoten_datei_zeigt_letzten_gelungenen_stand(
        tmp_path, monkeypatch, cp_dir):
    """Beispiel 17: Gegeben ein Knoten wirft `RuntimeError` · wenn `run` die Ausnahme
    weitergibt (unverändert) · dann die Datei zeigt den Zustand nach dem letzten
    gelungenen Knoten; im Ordner liegt keine `*.tmp`-Datei."""
    ordner = tmp_path / "lauf"
    state_out = ordner / "state.json"
    prozesse = _Prozesse(wirft_bei=2)       # der Test-Knoten wirft
    with pytest.raises(RuntimeError):
        _lauf(monkeypatch, _h_state(cp_dir), prozesse, state_out_path=str(state_out))

    persistiert = _lies_json(state_out)
    assert isinstance(persistiert, dict), "keine Zustandsdatei nach dem Absturz: %r" % (persistiert,)
    assert persistiert["build_returncode"] == 0, "Stand nach dem letzten gelungenen Knoten (Bau) fehlt"
    assert persistiert.get("test_returncode") is None
    uebrig = sorted(p.name for p in ordner.iterdir())
    assert uebrig == ["state.json"], "unerwartete Dateien (Temp-Rest?): %s" % uebrig


def test_beispiel_18_nicht_anlegbarer_ordner_ist_ein_lauter_fehler_vor_dem_ersten_knoten(
        tmp_path, monkeypatch, cp_dir):
    """Beispiel 18: Gegeben `state_out_path` liegt unter einer Datei statt einem
    Ordner (nicht anlegbar) · wenn `run` beginnt · dann ein lauter, benannter Fehler
    vor dem ersten Knoten (nicht nach der Treue)."""
    datei = tmp_path / "ist_eine_datei.txt"
    datei.write_text("kein Ordner", encoding="utf-8")
    state_out = datei / "unter" / "state.json"
    prozesse = _Prozesse()
    fehler = None
    try:
        _lauf(monkeypatch, _h_state(cp_dir), prozesse, state_out_path=str(state_out))
    except OSError as exc:
        fehler = exc

    assert prozesse.aufrufe == [], "der Fehler kam erst nach %d Knoten-Aufruf(en)" % len(prozesse.aufrufe)
    assert fehler is not None, "kein Fehler für den nicht anlegbaren Ordner"
    assert "ist_eine_datei.txt" in str(fehler), "Fehler nennt den Pfad nicht: %s" % fehler


@pytest.mark.parametrize("uebergabe", ["weggelassen", "ausdruecklich_none"])
def test_beispiel_21_ohne_zustandsdatei_nichts_angelegt_ergebnis_wie_heute(
        tmp_path, monkeypatch, cp_dir, uebergabe):
    """Beispiel 21: Gegeben `gp.run(state)` ohne `state_out_path` (`None`, wie
    `tests/test_graph_prototype_w_graph2.py:1164`) · wenn der Lauf mit Test-Doppeln
    läuft · dann kein `TypeError`, kein Anlegen eines Ordners, keine Datei; Ergebnis
    unverändert zu heute."""
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    monkeypatch.chdir(arbeit)
    kw = {} if uebergabe == "weggelassen" else {"state_out_path": None}
    prozesse = _Prozesse()
    final = _lauf(monkeypatch, _h_state(cp_dir), prozesse, **kw)

    assert len(prozesse.aufrufe) == 3
    assert final["build_returncode"] == 0
    assert final["test_returncode"] == 0
    assert final["pruefen_returncode"] == 0
    assert final["test_commit_sha"] == "deadbeef"
    assert list(arbeit.iterdir()) == [], "es wurde etwas im Arbeitsordner angelegt"
    assert not (tmp_path / "state.json").exists()
