"""Ort-Einstellung fuer scripts/main_read.py (#3544, W-KSBAU-2 Etappe 2.2-A)."""
import subprocess

import pytest
from _ort_hilfe import frisch, ohne_orte
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Test legt ein echtes Git-Repo im Wegwerf-Ordner an und startet git als Kindprozess; main_read liest aus echtem Git, eine Attrappe belegte die Git-Grenze nicht",
    zustaendig="ticket-3544",
)


def _git(wurzel, *args):
    # 60 s · H6: Zeitgrenze fuer ein haengendes git im Wegwerf-Repo (lokal, ohne Netz).
    subprocess.run(["git", "-C", str(wurzel), *args], check=True, capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())


def test_ort_main_read_liest_aus_hauptordner_der_einstellung(tmp_path, monkeypatch):
    """Faengt: main_read liest ohne --main-root weiter aus dem gefundenen Hauptordner."""
    ohne_orte(monkeypatch)
    haupt = tmp_path / "Bau_System"
    (haupt / "regeln").mkdir(parents=True)
    (haupt / "regeln" / "ort.md").write_text("aus dem Ort\n", encoding="utf-8")
    _git(haupt, "init", "-q", "-b", "main")
    _git(haupt, "add", "regeln/ort.md")
    _git(haupt, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", "commit", "-q", "-m", "ort")
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/main_read.py")
    assert modul.main_read("regeln/ort.md", None, str(haupt)) == "aus dem Ort\n"
