"""Abgenommene Beispiele 1, 2, 4 vor Produktbau (W3-H-FEST).

Vertrag: BAUPLAN_SYS-ZIELFADEN-01_W3-H-FEST.md, Schnittstellen-Vertrag
2026-10-22. Fehlendes Modul/fehlender Engine-Schritt sind absichtlich rot.
Keine Ersatzimplementierung, kein xfail, keine echten Modelle/Veröffentlichungen.
"""

from contextlib import contextmanager
import importlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die abgenommenen Beispiele legen ein Mini-Repo mit echtem git an (Probe unmittelbar nach Vergleich); eine Attrappe belegte den Git-Stand nicht",
    zustaendig="SYS-ZIELFADEN-01",
)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import gate_vorflug as gv  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

PAPIER = f"{_REL_VORHABEN}/bauplaene/BAUPLAN_Probe.md"
ZIEL = "Hans sieht jeden Fall vor und nach dem Bau."
SCHREIBER = "opencode/openai/schreiber-fake"
AUSFUEHRER = "opencode/zai/ausfuehrer-fake"
URTEILE = [
    {"modell": "opencode/openai/x", "verdikt": "GO", "grund": "belegt"},
    {"modell": "opencode/zai/y", "verdikt": "NO-GO", "grund": "strittig"},
]


@pytest.fixture(autouse=True)
def probe_aktiv(monkeypatch):
    # Auch nach Einbau der zentralen Test-Naht wirklich die Probe prüfen.
    monkeypatch.delenv("KS_HOLDOUT_PROBE", raising=False)


def _git(root, *args):
    # Ausschließlich Mini-Repo; keine Änderung einer Git-Konfiguration.
    proc = subprocess.run(
        ["git", "-c", f"core.hooksPath={root / 'leere_hooks'}",
         "-c", "user.name=Probe-Test", "-c", "user.email=probe@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return proc.stdout.strip()


@pytest.fixture
def probe(tmp_path, monkeypatch):
    # Auch vom Produkt angelegte Arbeits-/Versuchsordner bleiben in tmp_path.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    root = tmp_path / "welle"
    root.mkdir()
    main = tmp_path / "main_fixture"
    main.mkdir()
    papier = root / PAPIER
    papier.parent.mkdir(parents=True)
    text = (
        "# BAUPLAN — Probe\n\n## Hans-Übersicht\n\n" + ZIEL + "\n\n"
        "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
        "| **Wer tut danach was anders** | Hans sieht die Probe |\n"
        "| **Woran gemessen (eine Messgröße)** | sichtbare Fälle |\n"
        "| **Ausgangswert** | 0 |\n| **Prüftermin** | 2099-12-31 |\n"
        "| **Versuchsobjekt** | Mini-Repo |\n"
        "| **Kernziele** | Z1 |\n\n**Z1:** " + ZIEL + "\n\n"
        "### Beispiele zur Abnahme\n\n"
        "1. **Gegeben** ein Fall, **wenn** die Probe läuft, **dann** sieht Hans vorher und nachher.\n"
    )
    ziffer = gv.beispiel_bloecke(text, str(root))[0]["abnahme_ziffer"]
    text += f"**Abnahme:** Hans 2026-10-22 · 1 · Prüfziffer {ziffer}\n"
    assert gv.beispiel_block_klassifizieren(
        gv.beispiel_bloecke(text, str(root))[0]) == "gueltig"
    papier.write_text(text, encoding="utf-8")
    (root / "fall.py").write_text("wert = 0\n", encoding="utf-8")
    (root / ".gitignore").write_text("plan/_runtime/\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "vorher")
    basis = _git(root, "rev-parse", "HEAD")
    (root / "fall.py").write_text("wert = 1\n", encoding="utf-8")
    _git(root, "add", "fall.py")
    _git(root, "commit", "-qm", "nachher")
    kopf = _git(root, "rev-parse", "HEAD")
    calls = {"schreiber": [], "ausfuehrer": [], "bestaetiger": [], "kopien": []}
    steuerung = {"schreiber": "ok", "ausfuehrer": "ok", "ausnahme": None,
                 "vorher": "falsch", "nachher": "richtig", "grund": None}

    def schreiber(auftrag, *, ausschluss_familien, **laufoptionen):
        calls["schreiber"].append((auftrag, laufoptionen, ausschluss_familien))
        if steuerung["ausnahme"] == "schreiber":
            raise RuntimeError("Naht kaputt")
        return {"status": steuerung["schreiber"], "grund": steuerung["grund"],
                "modell": SCHREIBER, "dauer_s": 1,
                "faelle": [{"nr": 1, "gegeben": "ein Fall", "wenn": "Probe läuft",
                            "dann": ZIEL, "orakel": "wert ist 1", "ziel_bezug": ZIEL}]}

    def ausfuehrer(faelle, *, kopie_vorher, kopie_nachher, fixture_root, **laufoptionen):
        calls["ausfuehrer"].append((faelle, laufoptionen))
        for path in (kopie_vorher, kopie_nachher, fixture_root):
            assert Path(path).is_relative_to(tmp_path)
        if steuerung["ausnahme"] == "ausfuehrer":
            raise RuntimeError("Naht kaputt")
        return {"status": steuerung["ausfuehrer"], "grund": steuerung["grund"],
                "modell": AUSFUEHRER, "dauer_s": 2,
                "urteile": [{"nr": 1, "vorher": steuerung["vorher"],
                             "nachher": steuerung["nachher"],
                             "beleg_vorher": "python fall.py: wert=0",
                             "beleg_nachher": "python fall.py: wert=1"}]}

    def bestaetiger(fund_bericht, **laufoptionen):
        calls["bestaetiger"].append((fund_bericht, laufoptionen))
        return {"urteile": [dict(u) for u in URTEILE], "dauer_s": 3}

    @contextmanager
    def kopie_bauer(worktree, commit):
        assert Path(worktree) == root
        assert commit in (basis, kopf)
        calls["kopien"].append(commit)
        ziel = tmp_path / ("kopie_" + commit)
        ziel.mkdir(exist_ok=True)
        yield ziel

    def fixture_bauer(ziel):
        assert Path(ziel).is_relative_to(tmp_path)
        Path(ziel).mkdir(parents=True, exist_ok=True)
        return Path(ziel)

    kwargs = dict(worktree=root, main_root=main, ausgangs_commit=basis,
                  kopf_commit=kopf, papiere=[PAPIER], manifest=["fall.py", PAPIER],
                  klasse=2, welle_id="W-PROBE-TEST", set_id="ticket-9001",
                  bau_familien=["anthropic"], schreiber=schreiber,
                  ausfuehrer=ausfuehrer, bestaetiger=bestaetiger,
                  kopie_bauer=kopie_bauer, fixture_bauer=fixture_bauer)
    return kwargs, calls, steuerung


def _modul():
    # Kein importorskip: fehlendes Produktmodul muss jeden betroffenen Test röten.
    return importlib.import_module("holdout_probe")


@pytest.mark.parametrize("set_id", ["ticket-9001", "ticket-9002"])
def test_beispiel_1_auswertung_und_exakte_meldungen(probe, set_id):
    hp = _modul()
    kw, calls, _ = probe
    kw["set_id"] = set_id
    ergebnis = hp.fuehre_probe(**kw)
    assert ergebnis["status"] == "ausgewertet", ergebnis
    assert ergebnis["schema"] == "holdout_probe/1"
    assert ergebnis["absicht_quelle"] == "ausgangs_commit"
    assert ergebnis["unterscheidend"] == 1
    assert ergebnis["modelle"]["schreiber"] == SCHREIBER
    assert ergebnis["modelle"]["ausfuehrer"] == AUSFUEHRER
    assert ergebnis["faelle"][0]["ziel_der_welle"] is True
    assert ergebnis["zustand_beruehrt"] is False
    assert calls["schreiber"][0][1] == {}
    assert calls["ausfuehrer"][0][1] == {}
    assert sorted(calls["kopien"]) == sorted([kw["ausgangs_commit"], kw["kopf_commit"]])
    assert calls["bestaetiger"] == []
    zeilen = hp.meldezeilen(ergebnis)
    assert all(z.startswith("[holdout-probe] ") for z in zeilen)
    kopf = re.fullmatch(
        r"\[holdout-probe\] HOLDOUT-PROBE ausgewertet · 1 Fälle · 1 unterscheidend · "
        + re.escape(f"Schreiber {SCHREIBER} · Ausführer {AUSFUEHRER} · Zeit ")
        + r"([0-9]+(?:\.[0-9]+)?) s", zeilen[0])
    assert kopf, zeilen
    assert float(kopf.group(1)) == pytest.approx(ergebnis["zeiten_s"]["gesamt"], abs=0.1)
    assert "[holdout-probe] Fall 1: vorher falsch · nachher richtig · unterscheidend" in zeilen
    assert f"[holdout-probe] Ergebnis: {ergebnis['ergebnis_pfad']}" in zeilen


def test_beispiel_2_rueckschritt_zwei_familien_ohne_mehrheit(probe):
    hp = _modul()
    kw, calls, steuerung = probe
    steuerung.update(vorher="richtig", nachher="falsch")
    assert hp.klassifiziere("richtig", "falsch", True) == "Rückschritt"
    assert hp.klassifiziere("richtig", "falsch", False) == "Rückschritt"
    ergebnis = hp.fuehre_probe(**kw)
    assert ergebnis["status"] == "ausgewertet", ergebnis
    assert ergebnis["faelle"][0]["klasse"] == "Rückschritt"
    assert len(calls["bestaetiger"]) == 1
    bericht, laufoptionen = calls["bestaetiger"][0]
    assert "wert ist 1" in bericht
    assert "python fall.py: wert=0" in bericht
    assert "python fall.py: wert=1" in bericht
    assert laufoptionen == {}
    assert ergebnis["bestaetigungen"] == [{"nr": 1, "urteile": URTEILE}]
    assert len({u["modell"].split("/")[1] for u in URTEILE}) == 2
    assert ergebnis["modelle"]["bestaetiger"] == [u["modell"] for u in URTEILE]
    assert ("[holdout-probe] ⚠ FUND Rückschritt · Fall 1 · Urteile: "
            "opencode/openai/x GO; opencode/zai/y NO-GO") in hp.meldezeilen(ergebnis)


@pytest.mark.parametrize("naht,riegel,grund", [
    ("schreiber", "stille", "Ausfall Fall-Schreiber (stille)"),
    ("ausfuehrer", "Anbieter-Absage", "Ausfall Ausführer (Anbieter-Absage)"),
])
def test_beispiel_4_riegel_abbruch_und_ausfall_laut(probe, naht, riegel, grund):
    hp = _modul()
    kw, calls, steuerung = probe
    steuerung.update({naht: "ausfall", "grund": riegel})
    ergebnis = hp.fuehre_probe(**kw)
    assert ergebnis["status"] == "nicht_beantwortet", ergebnis
    assert ergebnis["grund"] == grund
    assert f"[holdout-probe] Probe nicht beantwortet · {grund}" in hp.meldezeilen(ergebnis)
    assert calls["bestaetiger"] == []
    if naht == "schreiber":
        assert calls["ausfuehrer"] == []


@pytest.mark.parametrize("naht", ["schreiber", "ausfuehrer"])
def test_beispiel_4_naht_ausnahme_wird_nicht_beantwortet(probe, naht):
    hp = _modul()
    kw, _, steuerung = probe
    steuerung["ausnahme"] = naht
    ergebnis = hp.fuehre_probe(**kw)  # Darf insbesondere nicht werfen.
    assert ergebnis["status"] == "nicht_beantwortet", ergebnis
    assert ergebnis["grund"] == "Ausnahme RuntimeError: Naht kaputt"
    assert ("[holdout-probe] Probe nicht beantwortet · Grund Ausnahme RuntimeError: Naht kaputt"
            in hp.meldezeilen(ergebnis))

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
