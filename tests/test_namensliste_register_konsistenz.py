#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W-BAUSYS-UMZUG-A (A1/A3, Hans-Entscheid H1 + H2) — Konsistenz-Test.

Die Namens-Erkenner fuer den Hauptordner fuehren FESTE Namenslisten (alt + neu),
bewusst nicht aus einer Tabelle gelesen: der Sicherheits-Kern soll nicht davon
abhaengen, dass eine Datei lesbar ist. Die Quelle der Namen ist seit W-ABBAU-11
die Liste des Kerns selbst (`mainfolder.MAIN_SEGMENTE`); dieser Test prueft die
uebrigen Erkenner (`session_label`; `session_viewer` ist mit E7.11d archiviert) gegen sie:

  * Hauptordner-Sperre (scripts/hooks/checks/mainfolder.py, is_main_path):
    jeder Name der Liste ist ein Hauptordner-Segment, sein `_set-r`-Ableger nicht.
  * Bau-System-Erkenner (`session_label`): jeder Name der Liste
    steht in der festen Liste des Erkenners.

Plus die eine Quelle selbst: wurzeln leitet DEFAULT_MAIN_ROOT/VEROEFFENTLICHTE_FASSUNG/
STATE_ROOT_VORGABE aus dem gefundenen Ort ab (W-ZIELBILD-ORT-1).
"""

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO, "scripts"))
sys.path.insert(0, os.path.join(_REPO, "scripts", "hooks"))

import wurzeln                          # noqa: E402
import session_label                    # noqa: E402
from checks import mainfolder           # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_HAUPT, PROBE_ORT  # noqa: E402



def _hauptordner_namen():
    return set(mainfolder.MAIN_SEGMENTE)


# --- die eine Quelle (W-ZIELBILD-ORT-1; H2 gilt weiter) -----------------------

def test_hauptordner_namen_sind_alt_und_neu():
    assert _hauptordner_namen() == {"01_agent", "bau_system"}


def test_grundkopie_paar_namen_gleich_den_konstanten(tmp_path, monkeypatch):
    """B′6 Test 45: B′8.1 muss beide Listen beim Hauptordner-Umzug gleichzeitig umstellen."""
    import ticket_sitzung
    assert (ticket_sitzung.WERKZEUG_PROJEKT.casefold(),
            ticket_sitzung.GRUNDKOPIE) in mainfolder.GRUNDKOPIE_PAARE
    assert wurzeln.KLON_PAAR == (ticket_sitzung.WERKZEUG_PROJEKT.casefold(),
                                ticket_sitzung.GRUNDKOPIE)
    import codex_user_einstieg
    # Der Codex-Einstieg fuehrt keine eigene Namens-Kopie: er erlaubt, was `wurzeln.code_grundkopie()` nennt.
    klon = tmp_path / "woanders" / "klon"
    subprocess.run(["git", "init", "-q", str(klon)], check=True, capture_output=True, timeout=60,
                   stdin=subprocess.DEVNULL, **verborgen_kwargs())
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        hauptordner=str(tmp_path / "haupt"), fremd_ordner=str(tmp_path / "ablage")))
    monkeypatch.setattr(wurzeln, "code_grundkopie", lambda ablage: str(klon))
    assert (klon / ".git").resolve() in codex_user_einstieg._erlaubte_git_verzeichnisse()
    assert ticket_sitzung.PAPIER_PROJEKT == wurzeln.PAPIER_ORDNERNAME
    # B′8.1: genau zwei Grundkopien - Werkzeug-Projekt und kuenftige Papier-Grundkopie.
    assert set(mainfolder.GRUNDKOPIE_PAARE) == {
        (ticket_sitzung.WERKZEUG_PROJEKT.casefold(), ticket_sitzung.GRUNDKOPIE),
        (ticket_sitzung.PAPIER_PROJEKT.casefold(), ticket_sitzung.GRUNDKOPIE)}
    assert set(mainfolder.MAIN_SEGMENTE) == {"01_agent", "bau_system"}


def test_wurzeln_findet_den_ort_und_liest_ihn_nicht_aus_der_tabelle():
    ort = wurzeln._finde_bau_system_standort()[0]
    assert wurzeln.DEFAULT_MAIN_ROOT == ort
    assert wurzeln.VEROEFFENTLICHTE_FASSUNG == ort
    assert wurzeln.STATE_ROOT_VORGABE == ort
    assert wurzeln.ist_produktions_main_root(ort) == ort
    # Die Tabellen-Lesung des Bau-System-Orts gibt es nicht mehr.
    assert not hasattr(wurzeln, "_lese_bau_system_standort")
    assert not hasattr(wurzeln, "BAU_SYSTEM_ROLLE")


def test_der_beschlossene_neue_ort_ist_nicht_vorab_produktions_standort():
    # Bewusste Folge des Wegfalls der standort-Bloecke — gilt, solange das
    # Bau-System nicht selbst dort liegt (dann faende es sich dort).
    neu = "G:/00_AI_Projekte/01_Bau_System/Bau_System"
    if os.path.normcase(wurzeln.DEFAULT_MAIN_ROOT) == os.path.normcase(neu):
        pytest.skip("das Bau-System liegt am neuen Ort - er ist der gefundene")
    assert neu not in wurzeln._PRODUKTIONS_MAIN_ROOTS
    assert wurzeln.ist_produktions_main_root(neu) is None


# --- feste Namenslisten gegen das Register (A3 / H1) -------------------------

def test_jeder_hauptordner_name_ist_gesperrt():
    for name in sorted(_hauptordner_namen()):
        assert mainfolder.is_main_path("X:/irgendwo/%s/x.py" % name), (
            "Name %r fehlt in der Hauptordner-Namensliste von "
            "scripts/hooks/checks/mainfolder.py" % name)
        assert not mainfolder.is_main_path("X:/irgendwo/%s_set-r/x.py" % name)


@pytest.mark.parametrize("liste_name, liste", [
    ("session_label.BAU_SYSTEM_NAMEN", lambda: set(session_label.BAU_SYSTEM_NAMEN)),
])
def test_bau_system_erkenner_kennen_jeden_bau_system_standort(liste_name, liste):
    fehlend = _hauptordner_namen() - liste()
    assert not fehlend, "%s kennt %s nicht" % (liste_name, sorted(fehlend))


@pytest.mark.parametrize("liste", [
    lambda: set(session_label.BAU_SYSTEM_NAMEN),
])
def test_bau_system_erkenner_fuehren_alt_und_neu(liste):
    # H1: feste Liste alt + neu, damit der Erkenner vor UND nach dem Umzug greift.
    assert {"01_agent", "bau_system"} <= liste()


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("cwd, erwartet", [
    pytest.param("X:/01_Agent", "main", id="alt-haupt"),
    pytest.param(PROBE_HAUPT, "main", id="haupt"),
    pytest.param(PROBE_DACH + "/1009", "??", id="ticket-ordner"),
    pytest.param(PROBE_ORT + "/01_Bau_System", "??", id="behaelter"),
])
def test_session_label_erkennt_alt_und_neu(cwd, erwartet):
    assert session_label.set_from_cwd(cwd) == erwartet

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
