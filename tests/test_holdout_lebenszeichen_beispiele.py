"""Abgenommene Beispiele 1–3, W-HOLDOUT-LEBENSZEICHEN-1 (2026-10-23).

Nur Fakes an Prozess-/Modellgrenzen; keine echten Modell-Läufe oder Wartezeiten.
Beispiel 1 simuliert >1800 s als Adapter-Metadatum, keinen Dauertest.
Beispiel 3: Der Messteil >5 min ist kein Unit-Test; E1 misst ihn real und
dokumentiert den Beleg in der Welle-Bilanz. Hier werden argv und Hinweis geprüft.
"""

import json
import os
import subprocess

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert die Probe-Helfer aus test_zielfaden_w3h_fest_beispiele, die git als Kindprozess in einem Mini-Repo starten; die Lebenszeichen-Beispiele laufen darueber",
    zustaendig="W-HOLDOUT-LEBENSZEICHEN-1",
)

from test_zielfaden_w3h_fest_beispiele import (  # noqa: F401  pytest registriert beide Fixtures per Import (auch indirekte Abhaengigkeit).
    probe, probe_aktiv,
)
import cli_adapter as ca
import holdout_probe as hp


def test_beispiel_1_ausfuehrer_ohne_zeitgrenzen(tmp_path, monkeypatch):
    aufrufe = []
    urteile = [{"nr": 1, "vorher": "falsch", "nachher": "richtig",
                "beleg_vorher": "wert=0", "beleg_nachher": "wert=1"}]

    def fake_adapter(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        huelle = {"raw_output": json.dumps({"urteile": urteile}),
                  "meta": {"duration_s": 1801, "abbruch_grund": None}}
        return subprocess.CompletedProcess(argv, 0, json.dumps(huelle), "")

    monkeypatch.setattr(hp, "_erster_kandidat",
                        lambda *a: {"cli": "agy", "model": "gemini-fake"})
    monkeypatch.setattr(hp.subprocess, "run", fake_adapter)
    ausfuehrer = hp._echter_ausfuehrer(tmp_path, ["anthropic"])
    ergebnis = ausfuehrer([], kopie_vorher=tmp_path / "vorher",
                         kopie_nachher=tmp_path / "nachher", fixture_root=tmp_path)
    assert len(aufrufe) == 1
    argv, optionen = aufrufe[0]
    assert argv[argv.index("--timeout") + 1] == "0"
    assert "timeout" not in optionen
    assert ergebnis["status"] == "ok"
    assert ergebnis["dauer_s"] > 1800
    assert ergebnis["urteile"] == urteile
    assert ergebnis["grund"] is None
    assert "zeitlimit" not in json.dumps(ergebnis).lower()


def test_beispiel_1_bestaetigung_ohne_frist_ausfall_und_anderes_urteil(
        probe, tmp_path, monkeypatch):
    kw, _, steuerung = probe
    steuerung.update(vorher="richtig", nachher="falsch")
    aufrufe = []

    def fake_gegencheck(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        text = ("=== Gegencheck-Befund ===\n"
                "[agy/gemini-fake] LAUF-FEHLER (abgebrochen): stille\n"
                "[opencode/openai/fake] Verdikt: NO-GO\n")
        return subprocess.CompletedProcess(argv, 2, text, "")

    # Git-/Fixture-Arbeit bleibt echt im Mini-Repo; nur der Prozess der
    # Bestätigung wird während ihres Aufrufs ersetzt.
    bestaetiger = hp._echter_bestaetiger(tmp_path, "claude")

    def bestaetigen(bericht, **laufoptionen):
        with monkeypatch.context() as m:
            m.setattr(hp.subprocess, "run", fake_gegencheck)
            return bestaetiger(bericht)

    kw["bestaetiger"] = bestaetigen
    ergebnis = hp.fuehre_probe(**kw)
    assert ergebnis["status"] == "ausgewertet", ergebnis
    assert len(aufrufe) == 1, ergebnis["bestaetigungen"]
    argv, optionen = aufrufe[0]
    assert argv[argv.index("--timeout") + 1] == "0"
    assert "timeout" not in optionen
    urteile = ergebnis["bestaetigungen"][0]["urteile"]
    assert [(u["modell"], u["verdikt"]) for u in urteile] == [
        ("agy/gemini-fake", "AUSFALL"), ("opencode/openai/fake", "NO-GO")]
    meldung = "\n".join(hp.meldezeilen(ergebnis))
    assert "agy/gemini-fake AUSFALL" in meldung
    assert "opencode/openai/fake NO-GO" in meldung
    assert "zeitlimit" not in json.dumps(ergebnis).lower()


@pytest.mark.parametrize("naht,stufe", [
    ("schreiber", "Fall-Schreiber"), ("ausfuehrer", "Ausführer"),
])
@pytest.mark.parametrize("grund", ["stille", "Anbieter-Absage"])
def test_beispiel_2_adapter_riegel_grund_laut_abschluss_unveraendert(
        probe, tmp_path, monkeypatch, naht, stufe, grund):
    kw, _, _ = probe
    aufrufe = []

    def fake_adapter(argv, **kwargs):
        aufrufe.append(argv)
        huelle = {"raw_output": "", "meta": {"abbruch_grund": grund,
                  "run_status": "abgebrochen", "duration_s": 1}}
        return subprocess.CompletedProcess(argv, 1, json.dumps(huelle), "")

    def riegel(*args, **kwargs):
        # Neuer Vertrag: kein timeout-Argument; Parser und Fehlerauswertung echt.
        with monkeypatch.context() as m:
            m.setattr(hp.subprocess, "run", fake_adapter)
            return hp._adapter_lauf(
                "Fake-Auftrag", kandidat={"cli": "agy", "model": "gemini-fake"},
                rolle="fake", arbeit=tmp_path / "adapter", schluessel="faelle")

    kw[naht] = riegel
    ergebnis = hp.fuehre_probe(**kw)
    # Der Teil „Abschluss läuft unverändert weiter" fiel mit dem alten Abschluss (W-ABBAU-4A).
    assert ergebnis["status"] == "nicht_beantwortet"
    meldung = "\n".join(hp.meldezeilen(ergebnis))
    assert f"Probe nicht beantwortet · Ausfall {stufe} ({grund})" in meldung
    assert len(aufrufe) == 1


def test_beispiel_3_agy_zeitgrenze_explizit_null():
    """Der >5-Minuten-Messteil gehört zu E1, nicht zum Unit-Test."""
    argv = ca._agy_argv("agy", "gemini-fake", prompt_text="Prüfe.", timeout=0)
    # #6530: Profil `lese` samt den Geheimnis-Sperren des Arbeitsordners.
    satz = ca._agy_inline_settings("lese")
    satz["permissions"]["deny"] += ca._agy_ort_sperren("lese", os.getcwd(), ca._REPO_ROOT)
    assert argv == ["agy", "--model", "gemini-fake", "--output-format",
                    "stream-json", "--settings", json.dumps(satz),
                    "--print-timeout", "0s", "-p", "Prüfe."]


def test_beispiel_3_agy_ohne_fuenf_minuten_hinweis(monkeypatch, capsys):
    # Erzwingt den ersten Aufruf, ohne einen inzwischen entfernten Merker zu
    # verlangen. Keine Abhängigkeit von der Reihenfolge anderer agy-Tests.
    monkeypatch.delattr(ca, "_AGY_TIMEOUT_HINWEIS_GEMELDET", raising=False)
    monkeypatch.setattr(ca, "_AGY_TIMEOUT_HINWEIS_GEMELDET", False, raising=False)
    ca._agy_argv("agy", "gemini-fake", prompt_text="Prüfe.", timeout=0)
    out = capsys.readouterr()
    assert "agy-Standard" not in out.err + out.out
    assert "ohne Adapter-Zeitgrenze" not in out.err + out.out
