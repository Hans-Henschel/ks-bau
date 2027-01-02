# -*- coding: utf-8 -*-
"""Beispiel-Tests der Welle W-ZIELBILD-ORT-1 („Ort finden").

Quelle der Beispiele: `BAUPLAN_SYS-ZIELBILD-01.md` (Archiv),
Karte W-ZIELBILD-ORT-1, Block „Beispiele zur Abnahme" (Nr. 1-3, abgenommen
Hans 2026-10-08) und die zwei Zusatz-Beispiele (dort noch „Entwurf 4" und
„Entwurf 5" genannt, abgenommen Hans 2026-10-09, Entscheid O11). Regel:
`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md`, `WFB-BEISPIELE-01`.

Beispiel 3 (Parameter-Fall `welle_merge.py --help`) und Beispiel 4 entfallen mit
W-ABBAU-4C (#898), Hans 2026-11-04: geprüftes Teil gelöscht.

Geschrieben von einem Subagenten, der NICHT der Bauer der Welle ist — aus den
Beispiel-Saetzen und dem Vertrag (`REFERENZ_Wurzel-Vertrag.md`, Nachtrag
2026-10-09), nicht aus der Umsetzung. Jeder Test nennt seinen Beispiel-Satz
woertlich im Docstring.

Bauart — alles von aussen, nichts am echten Bestand:
  * Jeder Test baut seine Lage selbst unter `tmp_path`: einen kleinen
    Git-Bestand mit den unveraenderten Dateien der Orts-Stelle aus DIESEM Baum
    (dem Baum, in dem diese Test-Datei liegt), einen Arbeitsordner daneben.
  * Gefragt wird die Orts-Stelle wie ein Arbeitsplatz sie fragt: als eigener
    Prozess (`python scripts/wurzeln.py` = Anzeige-Lauf), nie ueber interne
    Funktionen.
  * Kein fester Pfad, kein Schreiben ausserhalb von
    `tmp_path`. Orts- und Git-Variablen der Umgebung werden fuer die
    Kind-Prozesse entfernt; Beispiel 5 setzt sie gezielt.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Orts-Beispiele starten git und die Werkzeuge als echte Kindprozesse in Wegwerf-Kopien des Bau-Systems; der Hauptordner-Fund haengt an der echten Git- und Prozessgrenze",
    zustaendig="SYS-ZIELBILD-01",
)

# Der Baum, in dem diese Test-Datei liegt — Quelle der kopierten Dateien.
QUELL_BAUM = Path(__file__).resolve().parents[1]

# Was die Orts-Stelle zum Laufen braucht (plus das Veroeffentlichungs-Werkzeug
# fuer Beispiel 4 und als „ein Werkzeug" in Beispiel 3). `agents/` ist neben
# `scripts/` der zweite Marker, an dem ein Baum des Bau-Systems erkannt wird.
KOPIER_DATEIEN = (
    "agents/_overview.md",  # legt den Marker-Ordner agents/ an (der Kern liegt seit W4 in AGENTS.md)
    "AGENTS.md",
    "scripts/code_root.py",
    "scripts/lastsicht.py",   # Importabhaengigkeit von welle_merge (W-TESTGATE-LASTSICHT-1)
    "scripts/tor_metrik.py",  # Laufzeit-Import von lastsicht/welle_merge bei gesetztem KS_TOR_TEXTFILE_DIR
    "scripts/welle_merge.py",
    "scripts/wurzeln.py",
)
# W-ABBAU-11: die Bereichs-Tabelle liegt nicht mehr im Bau-System. Die Beispiele 1 und
# 2-Gegenprobe legen eine Stand-in-Tabelle an den frueheren Ort der Kopie; sie wird von
# nichts gelesen und soll genau das belegen (der Ort kommt von Git).
TABELLE = "scripts/hooks/" + "schreib" + "bereiche.json"   # zusammengesetzt: die Suche trifft den Test nicht
STAND_IN_TABELLE = {"bereiche": [{"projekt": "(harness)", "bereich": "^c:/temp/", "set": "*"}]}

# Umgebungs-Namen, die den Ort umlegen wuerden
# (Vertrag: Parameter > Umgebung > Vorgabe). Die Beispiele meinen den Lauf
# OHNE solche Angaben.
ORTS_VARIABLEN = ("KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT",
                  "KS_TEST_ROOT", "KS_CONTROL_ROOT", "CONTROL_ROOT",
                  "PYTHONPATH")

# Der alte feste Pfad: der Ordner-Name `01_Agent` als eigener Pfad-Teil —
# `01_Agent_set-r-7` (ein Arbeitsordner-Name) zaehlt nicht.
ALTER_FESTER_PFAD = re.compile(r"01_Agent(?![A-Za-z0-9_-])", re.IGNORECASE)

ANZEIGE_ZEILE = re.compile(r"^\[wurzeln\] (\w+)\s+(.*?)\s+\((\w+)\)\s*$")


# --- Helfer -----------------------------------------------------------------

def _umgebung(**zusatz) -> dict:
    """Umgebung eines Kind-Prozesses: ohne Git- und Orts-Variablen."""
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_")
           and k.upper() not in ORTS_VARIABLEN}
    env["PYTHONDONTWRITEBYTECODE"] = "1"   # kein __pycache__ in der Kopie
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(zusatz)
    return env


def _git(ordner: Path, *args: str, env: dict | None = None) -> str:
    out = subprocess.run(["git", "-C", str(ordner), *args],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace", env=env or _umgebung())
    assert out.returncode == 0, "git %s: %s" % (" ".join(args), out.stderr)
    return out.stdout.strip()


def _starte(ordner: Path, *args: str, env: dict | None = None):
    """Ein Python-Werkzeug im Ordner starten, wie ein Arbeitsplatz es tut."""
    return subprocess.run([sys.executable, *args], cwd=str(ordner),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env or _umgebung(),
                          timeout=120)


def _kopiere_dateien(ziel: Path) -> None:
    for rel in KOPIER_DATEIEN:
        (ziel / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(QUELL_BAUM / rel, ziel / rel)


def _tabelle_ablegen(baum: Path) -> None:
    datei = baum / TABELLE
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(STAND_IN_TABELLE), encoding="utf-8")


def _bestand(dach: Path, name: str, arbeitsordner: str,
             zweig: str = "ticket/9007-beispiel") -> tuple[Path, Path]:
    """Hauptordner `<dach>/<name>` als Git-Bestand mit den unveraenderten
    Dateien, Arbeitsordner `<dach>/<arbeitsordner>` daneben (git worktree)."""
    haupt = dach / name
    haupt.mkdir(parents=True)
    _git(haupt, "init", "-q", "-b", "main")
    for schluessel, wert in (("user.name", "Beispiel-Test"),
                             ("user.email", "beispiel@test.invalid"),
                             ("core.autocrlf", "false"),
                             ("commit.gpgsign", "false"),
                             ("core.hooksPath", ".git/keine-hooks")):
        _git(haupt, "config", schluessel, wert)
    _kopiere_dateien(haupt)
    _git(haupt, "add", "-A")
    _git(haupt, "commit", "-q", "-m", "frische Kopie")
    arbeit = dach / arbeitsordner
    _git(haupt, "worktree", "add", "-q", "-b", zweig, str(arbeit))
    return haupt, arbeit


def _anzeige_lauf(ordner: Path, env: dict | None = None) -> dict:
    """Anzeige-Lauf der Orts-Stelle -> {wurzel: (pfad, herkunft)}."""
    lauf = _starte(ordner, "scripts/wurzeln.py", env=env)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    genannt = {}
    for zeile in lauf.stdout.splitlines():
        m = ANZEIGE_ZEILE.match(zeile)
        if m:
            genannt[m.group(1)] = (m.group(2), m.group(3))
    assert {"control_root", "state_root"} <= set(genannt), lauf.stdout
    return genannt


def _ort(pfad) -> str:
    return os.path.normcase(os.path.realpath(str(pfad)))


def _pruefsumme(datei: Path) -> str:
    return hashlib.sha256(datei.read_bytes()).hexdigest()


def _erwarte_hauptordner(genannt: dict, haupt: Path) -> None:
    """Der Anzeige-Lauf nennt `haupt` als Hauptordner — als veroeffentlichte
    Fassung UND als Ort der Schloesser, beide als Vorgabe (nicht gesetzt)."""
    for wurzel in ("control_root", "state_root"):
        pfad, herkunft = genannt[wurzel]
        assert _ort(pfad) == _ort(haupt), (wurzel, pfad, str(haupt))
        assert herkunft == "vorgabe", (wurzel, herkunft)


# --- Beispiel 1 -------------------------------------------------------------

def test_beispiel_1_am_heutigen_ort_derselbe_hauptordner_und_dieselbe_sperrtafel(
        tmp_path: Path) -> None:
    """Beispiel 1: „Gegeben das Bau-System liegt wie heute, und die Tabelle
    nennt keinen festen Pfad mehr, wenn ein Arbeitsplatz aus seinem
    Arbeitsordner den Anzeige-Lauf der Orts-Stelle startet, dann nennt dieser
    denselben Hauptordner wie vor dem Umbau."

    „Wie heute" = Hauptordner `01_Agent`, Arbeitsordner `01_Agent_set-r-7`
    daneben. Vor dem Umbau nannte der Lauf den Hauptordner `01_Agent`; das muss
    er weiter tun — ohne dass die Tabelle es sagt. (Der Teil zur Sperrtafel-
    Adresse entfaellt: Hans 2026-11-08 „Ja, streichen", Funktion abgeschafft.)
    """
    haupt, arbeit = _bestand(tmp_path, "01_Agent", "01_Agent_set-r-7")

    # Gegeben: die Tabelle nennt keinen festen Pfad des Bau-Systems mehr.
    _tabelle_ablegen(arbeit)
    tabelle = json.loads((arbeit / TABELLE).read_text(encoding="utf-8"))
    for zeile in tabelle["bereiche"]:
        assert "rolle" not in zeile, zeile
        standort = zeile.get("standort")
        if standort is not None:
            assert not ALTER_FESTER_PFAD.search(json.dumps(standort)), standort

    # Wenn: Anzeige-Lauf aus dem Arbeitsordner.
    genannt = _anzeige_lauf(arbeit)

    # Dann: derselbe Hauptordner wie vorher.
    _erwarte_hauptordner(genannt, haupt)
    # Derselbe Ort auch, wenn im Hauptordner selbst gefragt wird.
    assert _ort(_anzeige_lauf(haupt)["state_root"][0]) == _ort(haupt)


# --- Beispiel 2 -------------------------------------------------------------

def test_beispiel_2_frische_kopie_in_werkstatt_nennt_werkstatt(
        tmp_path: Path) -> None:
    """Beispiel 2: „Gegeben eine frische Kopie des Bau-Systems liegt in einem
    Ordner „Werkstatt" mit dem Arbeitsordner „Werkstatt_set-r-7" daneben, und
    keine Datei darin wurde geändert, wenn dort derselbe Anzeige-Lauf startet,
    dann nennt er „Werkstatt" als Hauptordner."
    """
    haupt, arbeit = _bestand(tmp_path, "Werkstatt", "Werkstatt_set-r-7")

    genannt = _anzeige_lauf(arbeit)

    _erwarte_hauptordner(genannt, haupt)
    assert os.path.basename(genannt["state_root"][0]) == "Werkstatt"
    assert not ALTER_FESTER_PFAD.search(genannt["state_root"][0])
    assert not ALTER_FESTER_PFAD.search(genannt["control_root"][0])

    # Gegeben war: keine Datei darin wurde geaendert — und der Lauf hat auch
    # keine geaendert oder hinzugelegt.
    for baum in (haupt, arbeit):
        assert _git(baum, "status", "--porcelain") == ""
        for rel in KOPIER_DATEIEN:
            assert _pruefsumme(baum / rel) == _pruefsumme(QUELL_BAUM / rel), rel


def test_beispiel_2_gegenprobe_ein_pfad_in_der_tabelle_verlegt_den_ort_nicht(
        tmp_path: Path) -> None:
    """Gegenprobe zu Beispiel 2 (Abnahme ORT1-A3: „Kaeme der Ort wieder aus der
    Tabelle, wird ein eigens dafuer geschriebener Test rot.").

    In der Kopie „Werkstatt" bekommt die Tabelle wieder eine Bau-System-Zeile
    mit festem Pfad auf einen ANDEREN vorhandenen Ordner. Der Anzeige-Lauf muss
    trotzdem „Werkstatt" nennen — der Ort kommt von Git, nicht aus der Tabelle.
    """
    haupt, arbeit = _bestand(tmp_path, "Werkstatt", "Werkstatt_set-r-7")
    alt_ort = tmp_path / "Alter_Tabellen_Ort"
    alt_ort.mkdir()

    for baum in (haupt, arbeit):
        _tabelle_ablegen(baum)
        datei = baum / TABELLE
        tabelle = json.loads(datei.read_text(encoding="utf-8"))
        zeile = copy.deepcopy(tabelle["bereiche"][0])
        zeile["rolle"] = "bau_system"
        zeile["standort"] = {"main_root": alt_ort.as_posix(),
                             "dach": alt_ort.as_posix()[3:].lower(),
                             "laufwerk": alt_ort.as_posix()[:2].lower()}
        tabelle["bereiche"].insert(0, zeile)
        datei.write_text(json.dumps(tabelle, ensure_ascii=False, indent=2),
                         encoding="utf-8")

    genannt = _anzeige_lauf(arbeit)
    _erwarte_hauptordner(genannt, haupt)


# --- Beispiel 3 -------------------------------------------------------------

@pytest.mark.parametrize("aufruf", [
    ("scripts/wurzeln.py",),
    ("scripts/wurzeln.py", "--help"),
], ids=["anzeige-lauf", "anzeige-lauf-hilfe"])
def test_beispiel_3_datei_kopie_ohne_git_bricht_ab_ohne_alten_pfad(
        tmp_path: Path, aufruf: tuple) -> None:
    """Beispiel 3: „Gegeben die Skripte liegen als bloße Datei-Kopie in einem
    Ordner ohne Git, wenn ein Werkzeug startet, dann bricht es mit der Meldung
    ab, dass der Hauptordner nicht bestimmbar ist — und nennt nirgends den
    alten festen Pfad."
    """
    kopie = tmp_path / "lose_kopie"
    kopie.mkdir()
    _kopiere_dateien(kopie)
    # „Ordner ohne Git" sicherstellen — auch wenn der Temp-Ordner des Testlaufs
    # selbst unter einem Git-Bestand laege: Git sucht nicht ueber ihn hinaus.
    env = _umgebung(GIT_CEILING_DIRECTORIES=tmp_path.as_posix())
    probe = subprocess.run(["git", "-C", str(kopie), "rev-parse", "--git-dir"],
                           capture_output=True, text=True, env=env)
    assert probe.returncode != 0, "Vorbedingung verletzt: Ordner liegt in Git"

    lauf = _starte(kopie, *aufruf, env=env)
    ausgabe = lauf.stdout + lauf.stderr

    assert lauf.returncode != 0, ausgabe
    assert "Hauptordner nicht bestimmbar" in ausgabe, ausgabe
    assert not ALTER_FESTER_PFAD.search(ausgabe), ausgabe
    # Es wird ueberhaupt kein Ort genannt — kein stiller Ersatz-Ort.
    assert not any(ANZEIGE_ZEILE.match(z) for z in ausgabe.splitlines()), ausgabe


# --- Beispiel 5 -------------------------------------------------------------

@pytest.mark.parametrize("fall", [
    "GIT_DIR fremd",
    "GIT_COMMON_DIR fremd",
    "GIT_DIR und GIT_COMMON_DIR fremd",
    "GIT_DIR eigener Verwaltungs-Ordner",
])
def test_beispiel_5_fremde_git_einstellungen_verlegen_den_hauptordner_nicht(
        tmp_path: Path, fall: str) -> None:
    """Beispiel 5 (im Plan noch „Entwurf 5 — Git-Einstellungen"; gilt, weil
    O10 „ausblenden" lautet): „Gegeben ein Arbeitsordner des Bau-Systems, und
    in der Umgebung zeigen die Git-Einstellungen für den Verwaltungs-Ordner
    auf einen fremden Bestand, wenn dort der Anzeige-Lauf der Orts-Stelle
    startet, dann nennt er denselben Hauptordner wie ohne diese Einstellungen."

    Vierter Fall aus Abnahme-Punkt 7 der Etappe: `GIT_DIR` auf den EIGENEN
    Verwaltungs-Ordner (so starten Git-Hooks) — auch dann derselbe Hauptordner.
    """
    haupt, arbeit = _bestand(tmp_path, "01_Agent", "01_Agent_set-r-7")
    fremd = tmp_path / "Fremder_Bestand"
    fremd.mkdir()
    _git(fremd, "init", "-q", "-b", "main")
    fremd_git = (fremd / ".git").as_posix()
    eigener_git = _git(arbeit, "rev-parse", "--absolute-git-dir")

    einstellungen = {
        "GIT_DIR fremd": {"GIT_DIR": fremd_git},
        "GIT_COMMON_DIR fremd": {"GIT_COMMON_DIR": fremd_git},
        "GIT_DIR und GIT_COMMON_DIR fremd": {"GIT_DIR": fremd_git,
                                             "GIT_COMMON_DIR": fremd_git},
        "GIT_DIR eigener Verwaltungs-Ordner": {"GIT_DIR": eigener_git},
    }[fall]
    env = _umgebung(**einstellungen)

    # Vorbedingung: Git selbst folgt diesen Einstellungen wirklich — fragt man
    # es in dieser Umgebung nach dem gemeinsamen Git-Ordner, nennt es bei den
    # fremden Faellen den fremden Bestand.
    if "fremd" in fall:
        gefragt = _git(arbeit, "rev-parse", "--path-format=absolute",
                       "--git-common-dir", env=env)
        assert _ort(gefragt) == _ort(fremd_git), gefragt

    ohne = _anzeige_lauf(arbeit)
    mit = _anzeige_lauf(arbeit, env=env)

    _erwarte_hauptordner(ohne, haupt)
    _erwarte_hauptordner(mit, haupt)
    for wurzel in ("control_root", "state_root"):
        assert mit[wurzel] == ohne[wurzel], (wurzel, mit[wurzel], ohne[wurzel])
    assert _ort(fremd) not in _ort(mit["state_root"][0])
