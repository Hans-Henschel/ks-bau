# -*- coding: utf-8 -*-
"""Orts-Aufloesung von scripts/welle_stats_aggregator.py (#3544, Teilbaum 2.2-B2)."""
import json

import pytest

from _ort_hilfe import frisch, ohne_orte

_LIVE = ["--welle-id", "W-ORT", "--set-id", "set-x",
         "--started-at", "2026-12-05T10:00:00Z", "--ended-at", "2026-12-05T11:00:00Z"]


@pytest.fixture
def orte(tmp_path, monkeypatch):
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(tmp_path / "jsonl"))
    (tmp_path / "ort" / "Bau_System").mkdir(parents=True)
    (tmp_path / "papier").mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path / "ort"))
    return tmp_path


def _laden(monkeypatch):
    return frisch(monkeypatch, "scripts/welle_stats_aggregator.py")


def test_stats_landen_in_der_papier_wurzel(orte, monkeypatch):
    """Faengt: der Stats-Sammelort bleibt trotz `KS_PAPIER_ROOT` im festen Hauptordner."""
    monkeypatch.setenv("KS_PAPIER_ROOT", str(orte / "papier"))
    assert _laden(monkeypatch).main(list(_LIVE)) == 0
    ziel = orte / "papier" / "docs" / "belege" / "welle_stats" / "W-ORT.json"
    assert json.loads(ziel.read_text(encoding="utf-8"))["welle_id"] == "W-ORT"


def test_vorgabe_ist_der_hauptordner_des_systemorts_und_bleibt_gesperrt(orte, monkeypatch, capsys):
    """Faengt: Vorgabe oder Schreibsperre folgen `KS_SYSTEM_ORT` nicht (Schreiben in den main des Orts)."""
    modul = _laden(monkeypatch)
    haupt = orte / "ort" / "Bau_System"
    assert modul.standard_ausgabe_ordner() == haupt / "docs" / "belege" / "welle_stats"
    assert modul.main(list(_LIVE)) == 2
    assert "gesperrt" in capsys.readouterr().err
    assert not (haupt / "docs").exists()


def test_historik_liest_das_archiv_der_papier_wurzel(orte, monkeypatch, capsys):
    """Faengt: das Erledigt-Archiv wird relativ zum Arbeitsverzeichnis statt in der Papier-Wurzel gesucht."""
    monkeypatch.setenv("KS_PAPIER_ROOT", str(orte / "papier"))
    assert _laden(monkeypatch).main(["--historisch", "--historisch-output-dir", str(orte / "aus")]) == 2
    erwartet = orte / "papier" / "_archive" / "plan" / "fahrplan" / "Kalter_Stern_Erledigt_Archiv.md"
    assert str(erwartet) in capsys.readouterr().err


def test_fehlendes_ticket_dach_stoert_den_stats_lauf_nicht(orte, monkeypatch):
    """Faengt: der Stats-Lauf bricht an einem noch nicht angelegten Arbeitsordner-Dach, obwohl er nur den
    Hauptordner braucht."""
    monkeypatch.setenv("KS_PAPIER_ROOT", str(orte / "papier"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(orte / "fehlt_dach"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(orte / "fehlt_ablage"))
    assert _laden(monkeypatch).main(list(_LIVE)) == 0


def test_unbrauchbare_einstellung_endet_mit_exit_2(orte, monkeypatch, capsys):
    """Faengt: ein unbrauchbares `KS_SYSTEM_ORT` endet als Traceback statt als Meldung mit Exit 2."""
    monkeypatch.setenv("KS_SYSTEM_ORT", "relativ/kein_ort")
    assert _laden(monkeypatch).main(list(_LIVE)) == 2
    assert "KS_SYSTEM_ORT" in capsys.readouterr().err
