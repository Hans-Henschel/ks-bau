"""GL5-E2: Einzel-Job benutzt die bestehende Weiche und exklusive Messkanaele."""
import argparse
import json

import pytest

from scripts import ci_testweg as cw
from scripts import testlast_erfassung as te
from _ort_hilfe import EIGEN_LABEL


@pytest.mark.parametrize("schalter", ["auto", "kombi", "burst"])
@pytest.mark.parametrize("last,weg", [(44, "lokal"), (45, "github"), (None, "github")])
def test_lastschwelle(schalter, last, weg):
    wahl = cw.vortest_weg(schalter, "", last_zustand="gelesen", last_prozent=last,
                         sperre="frei")
    assert wahl["weg"] == weg
    assert wahl["runner"] == ([EIGEN_LABEL, "ks-vortest"] if weg == "lokal" else "windows-latest")
    if last is None:
        assert "Last unbekannt, als hohe Last behandelt" in wahl["grund"]
        assert "Last unbekannt" in wahl["warnung"]


@pytest.mark.parametrize("schalter,last,weg", [
    ("lokal", 90, "lokal"), ("github", 1, "github"), ("", 90, "lokal"),
    ("unbekannt", 90, "lokal"), (" AUTO ", 45, "github"),
])
def test_schalter(schalter, last, weg):
    assert cw.vortest_weg(schalter, None, last_zustand="gelesen", last_prozent=last,
                          sperre="frei")["weg"] == weg


@pytest.mark.parametrize("schalter", ["auto", "github", "kombi", "burst"])
def test_sperre(schalter):
    assert cw.vortest_weg(schalter, "", last_zustand="gelesen", last_prozent=90,
                          sperre="gesperrt:2026-11")["weg"] == "lokal"


def test_eingang_hat_vorrang_und_unbekannter_sperrstand_bleibt_lokal():
    assert cw.vortest_weg("github", "lokal", sperre="frei")["weg"] == "lokal"
    assert cw.vortest_weg("lokal", "github", sperre="frei")["weg"] == "github"
    assert cw.vortest_weg("auto", "", last_zustand="gelesen", last_prozent=90)["weg"] == "lokal"


def test_cli_ausgaben_und_keine_budgetgrenze(tmp_path, monkeypatch, capsys):
    for key, wert in {"KS_LAST_ZUSTAND": "gelesen", "KS_LAST_PROZENT": "45",
                      "KS_LAST_GRUND": "", "KS_HOSTED_SPERRE": "frei",
                      "KS_HOSTED_BUDGET_USD": "ungueltig"}.items():
        monkeypatch.setenv(key, wert)
    ziel = tmp_path / "output"
    args = argparse.Namespace(variable="auto", eingabe="", ausgabe=str(ziel), zusammenfassung=None)
    assert cw.cmd_vortest_waehlen(args) == 0
    daten = dict(z.split("=", 1) for z in ziel.read_text(encoding="utf-8").splitlines())
    assert daten["weg"] == "github"
    assert json.loads(daten["runner"]) == "windows-latest"
    assert daten["last_zustand"] == "gelesen" and daten["last_prozent"] == "45.0"
    assert "Vortest: github" in capsys.readouterr().out


@pytest.mark.parametrize("runner", [
    pytest.param("ks-mini-vortest-1", id="ks-vortest-1"),
    pytest.param("ks-mini-vortest-2", id="ks-vortest-2"),
])
def test_vortest_kanal_liefert_messreihe(tmp_path, runner):
    # E5b (#4648): die alten hans02-Vortest-Namen sind entfernt; Werte aus dem Namens-Katalog, IDs bleiben.
    env = dict(GITHUB_ACTIONS="true", RUNNER_NAME=runner, GITHUB_RUN_ID="123",
               GITHUB_RUN_ATTEMPT="1", TEIL="vortest")
    speicher = te._kanal(runner, str(tmp_path), env)
    ident = dict(erfassung="probe", ci_lauf="123", versuch="1", teil="vortest",
                 root_pid=7, creation_time="gesetzt")
    speicher.beginnen(ident, 1000)
    text = speicher.prom.read_text(encoding="utf-8")
    assert f'ks_testbaum_cpu_seconds_total{{ursprung="ci",runner="{runner}",mode="user"}}' in text
    assert speicher.lesen()["identitaet"]["teil"] == "vortest"


def test_unbekannter_runner_und_fehlendes_teil_rot(tmp_path):
    env = dict(GITHUB_ACTIONS="true", RUNNER_NAME="fremd", GITHUB_RUN_ID="123",
               GITHUB_RUN_ATTEMPT="1", TEIL="vortest")
    with pytest.raises(ValueError, match="Runner-Vertrags"):
        te._kanal("fremd", str(tmp_path), env)
    env.update(RUNNER_NAME="ks-mini-vortest-1", TEIL="")
    with pytest.raises(ValueError, match="TEIL"):
        te._kanal("ks-mini-vortest-1", str(tmp_path), env)

# GL-12 (#2986): test_lastschwelle None-Zeile: Erwartung lokal -> github; alte IDs [None-lokal-*] ersetzt durch [None-github-*].
