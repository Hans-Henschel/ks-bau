"""W-TESTBAU-KRITERIUM-1 — Logik von `testgate_klassen.py schwer` und `schwer_messung.py`.

Alles im Prozess und in `tmp_path` (testbau.md H5, V1): kein Kindprozess, kein git, kein
Testlauf. Die Beispiele 5-8 der Welle prueft eine eigene Datei (WFB-BEISPIELE-01); hier steht
die Logik darunter: Marke lesen, Kindprozess erkennen, Messfenster, Stand lesen, Diff-Filter.
"""
from __future__ import annotations

import json
import sys
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import schwer_messung as sm  # noqa: E402
import testgate_klassen as tk  # noqa: E402
from _ort_hilfe import EIGEN_LABEL  # noqa: E402

JETZT = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def test_kombi_zaehlt_nicht_als_lokaler_messlauf():
    jobs = {"jobs": [{"name": f"ks-tests-teil {n}",
                       "labels": [EIGEN_LABEL] if n < 3 else ["windows-latest"]}
                      for n in range(1, 6)]}
    assert sm.teile_aus_jobs(jobs) == (False, 5)
GUT = 'warum_nicht_leichter="echter git-Ablauf ist der Pruefgegenstand", zustaendig="SYS-TESTBAU-01"'


def _datei(root: Path, rel: str, text: str, bom: bool = False) -> str:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(("﻿" if bom else "") + text, encoding="utf-8")
    return rel


def _stand(tests: dict, erstellt: datetime = JETZT) -> dict:
    return {"format": 1, "erstellt": erstellt.isoformat(), "status": "gemessen", "grund": "x",
            "grenze_s": 10.0, "fenster_groesse": 5, "laeufe": [str(i) for i in range(10)],
            "tests": tests}


# --------------------------------------------------------------------------- #
# Marke lesen
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("quelle,gueltig", [
    ("import pytest\npytestmark = pytest.mark.schwer(%s)\n" % GUT, True),
    ("import pytest\npytestmark = [pytest.mark.skipif(False, reason='x'), pytest.mark.schwer(%s)]\n"
     % GUT, True),
    ("from pytest import mark\npytestmark = (mark.schwer(%s),)\n" % GUT, True),
    ("import pytest\npytestmark = pytest.mark.schwer(warum_nicht_leichter='  ', zustaendig='X')\n",
     False),
    ("import pytest\npytestmark = pytest.mark.schwer(warum_nicht_leichter='x')\n", False),
    ("import pytest\nW = 'x'\npytestmark = pytest.mark.schwer(warum_nicht_leichter=W, zustaendig='X')\n",
     False),
    ("import pytest\npytestmark = pytest.mark.schwer\n", False),
    ("import pytest\npytestmark = pytest.mark.skipif(False, reason='x')\n", False),
], ids=["datei", "liste", "tupel-mark", "leer", "feld-fehlt", "variable", "ohne-aufruf", "keine"])
def test_datei_marke(quelle, gueltig):
    info = tk.lies_schwer_datei(quelle)
    assert (tk._marken_urteil(info.datei_marken) is None) is gueltig


def test_marke_am_test_mit_parametrize_und_an_der_klasse():
    quelle = (
        "import pytest\n"
        "@pytest.mark.parametrize('a', [1, 2])\n"
        "@pytest.mark.schwer(%s)\n"
        "def test_p(a):\n    pass\n"
        "@pytest.mark.schwer(%s)\n"
        "class TestK:\n    def test_m(self):\n        pass\n"
        "def test_ohne():\n    pass\n" % (GUT, GUT))
    info = tk.lies_schwer_datei(quelle)
    assert tk._marken_urteil(tk._test_marken(info, "test_p[1]")) is None
    assert tk._marken_urteil(tk._test_marken(info, "TestK::test_m")) is None
    assert "Marke fehlt" in tk._marken_urteil(tk._test_marken(info, "test_ohne"))
    assert tk._test_marken(info, "test_weg") is None


def test_mangel_nennt_das_feld():
    info = tk.lies_schwer_datei("import pytest\npytestmark = pytest.mark.schwer("
                                "warum_nicht_leichter='', zustaendig=1)\n")
    urteil = tk._marken_urteil(info.datei_marken)
    assert "warum_nicht_leichter ist leer" in urteil
    assert "zustaendig ist kein Text" in urteil


# --------------------------------------------------------------------------- #
# Kindprozess erkennen
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("quelle,erwartet", [
    ("import subprocess\nsubprocess.run(['x'])\n", True),
    ("import subprocess as sp\ndef test_a():\n    sp.Popen(['x'])\n", True),
    ("from subprocess import check_output as co\nco(['x'])\n", True),
    ("import os\nos.system('x')\n", True),
    ("import multiprocessing\nmultiprocessing.Process(target=print)\n", True),
    ("import subprocess\ndef test_a(monkeypatch):\n    monkeypatch.setattr(subprocess, 'run', print)\n",
     False),
    ("import os\nos.path.join('a')\n", False),
], ids=["run", "alias", "from-alias", "os-system", "multiprocessing", "nur-ersetzt", "kein"])
def test_direkte_prozess_aufrufe(quelle, erwartet):
    assert bool(tk.lies_schwer_datei(quelle).prozess) is erwartet


def test_import_einer_anderen_testdatei_zaehlt_auch_ueber_zwei_stufen(tmp_path):
    _datei(tmp_path, "tests/test_welt.py", "import subprocess\ndef git():\n    subprocess.run(['git'])\n")
    _datei(tmp_path, "tests/test_mitte.py", "from test_welt import git\n")
    _datei(tmp_path, "tests/test_neu.py", "import test_mitte\ndef test_a():\n    pass\n")
    _datei(tmp_path, "tests/test_ring_a.py", "import test_ring_b\n")
    _datei(tmp_path, "tests/test_ring_b.py", "import test_ring_a\n")
    cache: dict = {}
    assert "tests/test_mitte.py" in tk._prozess_grund("tests/test_neu.py", tmp_path, cache)
    assert tk._prozess_grund("tests/test_ring_a.py", tmp_path, {}) is None   # Zyklus, kein Absturz


def test_zyklus_cached_kein_falsches_negativ(tmp_path):
    # Audit R1: A importiert B, dann C; B importiert A; C startet Prozesse. A markiert, B nicht.
    # Beim Pruefen von A darf der Zyklus B->A kein "B startet nichts" im geteilten Cache hinterlassen.
    a = _datei(tmp_path, "tests/test_a.py", "import pytest\nimport test_b\nimport test_c\n"
               "pytestmark = pytest.mark.schwer(%s)\n" % GUT)
    b = _datei(tmp_path, "tests/test_b.py", "import test_a\ndef test_x():\n    pass\n")
    _datei(tmp_path, "tests/test_c.py", "import subprocess\nsubprocess.run(['x'])\n")
    erg = tk.schwer_befunde(tmp_path, [a, b], None)
    assert [x["pfad"] for x in erg["befunde"]] == [b]
    assert "test_c.py" in erg["befunde"][0]["text"]
    cache: dict = {}
    assert tk._prozess_grund(a, tmp_path, cache) and tk._prozess_grund(b, tmp_path, cache)


def test_from_paket_import_untermodul(tmp_path):
    # Audit R1: `from tests.sub import test_kind` meint tests/sub/test_kind.py (allgemein, nicht nur `tests`).
    _datei(tmp_path, "tests/sub/test_kind.py", "import subprocess\nsubprocess.run(['x'])\n")
    _datei(tmp_path, "tests/sub/hilfe/test_tief.py", "import os\nos.system('x')\n")
    _datei(tmp_path, "tests/test_eltern.py", "from tests.sub import test_kind\n")
    _datei(tmp_path, "tests/test_ohne_praefix.py", "from sub.hilfe import test_tief\n")
    assert "tests/sub/test_kind.py" in tk._prozess_grund("tests/test_eltern.py", tmp_path, {})
    assert "tests/sub/hilfe/test_tief.py" in tk._prozess_grund("tests/test_ohne_praefix.py",
                                                                  tmp_path, {})


@pytest.mark.parametrize("zeile", ["import test_kind", "from test_kind import f"])
def test_nachbar_import_im_unterordner(tmp_path, zeile):
    # Audit R2: pytest (rootdir/prepend) haengt den Ordner des Testmoduls an sys.path.
    _datei(tmp_path, "tests/sub/test_kind.py",
           "import subprocess\ndef f():\n    subprocess.run(['x'])\n")
    neu = _datei(tmp_path, "tests/sub/test_neu.py", zeile + "\ndef test_a():\n    f\n")
    erg = tk.schwer_befunde(tmp_path, [neu], None)
    assert [b["pfad"] for b in erg["befunde"]] == [neu]
    assert "tests/sub/test_kind.py" in erg["befunde"][0]["text"]


def test_nachbar_vor_tests_ordner(tmp_path):
    # Reihenfolge: Ordner des Moduls, dann tests/, dann Wurzel — der erste Treffer ist der Import.
    _datei(tmp_path, "tests/sub/test_kind.py", "def f():\n    pass\n")
    _datei(tmp_path, "tests/test_kind.py", "import subprocess\nsubprocess.run(['x'])\n")
    _datei(tmp_path, "tests/sub/test_neu.py", "import test_kind\n")
    assert tk._prozess_grund("tests/sub/test_neu.py", tmp_path, {}) is None


def test_conftest_import_zaehlt_conftest_selbst_ohne_pflicht(tmp_path):
    # Audit R2: `from conftest import helper` bringt den Kindprozess des Helfers mit.
    _datei(tmp_path, "tests/conftest.py",
           "import subprocess\ndef helper():\n    subprocess.run(['x'])\n")
    neu = _datei(tmp_path, "tests/test_neu.py", "from conftest import helper\n")
    erg = tk.schwer_befunde(tmp_path, [neu], None)
    assert [b["pfad"] for b in erg["befunde"]] == [neu]
    assert "tests/conftest.py" in erg["befunde"][0]["text"]
    assert tk._schwer_geaenderte([("M", "tests/conftest.py", None)], tmp_path) == []


def test_bom_datei_wird_gelesen(tmp_path):
    rel = _datei(tmp_path, "tests/test_bom.py", "import subprocess\nsubprocess.run(['x'])\n", bom=True)
    erg = tk.schwer_befunde(tmp_path, [rel], None)
    assert [b["pfad"] for b in erg["befunde"]] == [rel]
    assert "nicht lesbar" not in erg["befunde"][0]["text"]


# --------------------------------------------------------------------------- #
# schwer_befunde: Rot nur fuer geaenderte Dateien
# --------------------------------------------------------------------------- #

def test_prozess_ohne_marke_rot_mit_marke_gruen(tmp_path):
    ohne = _datei(tmp_path, "tests/test_ohne.py", "import subprocess\nsubprocess.run(['x'])\n")
    mit = _datei(tmp_path, "tests/test_mit.py", "import pytest, subprocess\npytestmark = "
                 "pytest.mark.schwer(%s)\nsubprocess.run(['x'])\n" % GUT)
    erg = tk.schwer_befunde(tmp_path, [ohne, mit], None, "kein Messstand (Test)")
    assert [b["pfad"] for b in erg["befunde"]] == [ohne]
    assert "warum_nicht_leichter" in erg["befunde"][0]["text"]
    assert "zustaendig" in erg["befunde"][0]["text"]
    assert erg["messstand"] == "Zeit-Pruefung: kein Messstand (Test) — blockiert nichts"


def test_jeder_test_markiert_ersetzt_die_datei_marke(tmp_path):
    rel = _datei(tmp_path, "tests/test_je.py", "import pytest, subprocess\n"
                 "@pytest.mark.schwer(%s)\ndef test_a():\n    subprocess.run(['x'])\n" % GUT)
    assert tk.schwer_befunde(tmp_path, [rel], None)["befunde"] == []


def test_syntaxfehler_ist_befund(tmp_path):
    rel = _datei(tmp_path, "tests/test_kaputt.py", "def (\n")
    erg = tk.schwer_befunde(tmp_path, [rel], None)
    assert "nicht lesbar" in erg["befunde"][0]["text"]


def test_zeit_zwei_fenster_rot_ein_fenster_hinweis(tmp_path):
    rel = _datei(tmp_path, "tests/test_lang.py", "def test_zwei():\n    pass\ndef test_eins():\n    pass\n")
    stand = _stand({"tests/test_lang.py::test_zwei": [12.0, 11.0],
                    "tests/test_lang.py::test_eins": [12.0, 4.0]})
    erg = tk.schwer_befunde(tmp_path, [rel], stand, "Messstand vom x")
    assert len(erg["befunde"]) == 1 and "test_zwei" in erg["befunde"][0]["text"]
    assert any("test_eins" in h and "einem Messfenster" in h for h in erg["hinweise"])


def test_zeit_nicht_geaenderte_datei_nur_hinweis_mit_dateiname(tmp_path):
    _datei(tmp_path, "tests/test_alt.py", "def test_lang():\n    pass\n")
    neu = _datei(tmp_path, "tests/test_neu.py", "def test_kurz():\n    pass\n")
    erg = tk.schwer_befunde(tmp_path, [neu], _stand({"tests/test_alt.py::test_lang": [30.0, 31.0]}))
    assert erg["befunde"] == []
    assert any(h.startswith("tests/test_alt.py:") and "blockiert nicht" in h for h in erg["hinweise"])


def test_zeit_mit_marke_kein_befund(tmp_path):
    rel = _datei(tmp_path, "tests/test_lang.py", "import pytest\nclass TestK:\n"
                 "    @pytest.mark.schwer(%s)\n    def test_x(self):\n        pass\n" % GUT)
    stand = _stand({"tests/test_lang.py::TestK::test_x[a]": [20.0, 20.0]})
    assert tk.schwer_befunde(tmp_path, [rel], stand)["befunde"] == []


def test_h7_hinweis_nur_bei_neuen_pid_alive_aufrufen(tmp_path):
    rel = _datei(tmp_path, "tests/test_pid.py", "def test_a(wl):\n    wl._pid_alive(1)\n"
                 "    gs._wl()._pid_alive(2)\n")
    alt_eins = "def test_a(wl):\n    wl._pid_alive(1)\n"
    erg = tk.schwer_befunde(tmp_path, [rel], None, basis_text=lambda p: alt_eins)
    assert erg["befunde"] == [] and len(erg["hinweise"]) == 1 and "1 neue(r)" in erg["hinweise"][0]
    erg = tk.schwer_befunde(tmp_path, [rel], None, basis_text=lambda p: _lies(tmp_path / rel))
    assert erg["hinweise"] == []


def _lies(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_diff_filter_nur_testmodule(tmp_path):
    for rel in ("tests/test_a.py", "tests/conftest.py", "tests/_helfer.py", "tests/test_r.py",
                "scripts/test_x.py", "tests/sub/test_tief.py"):
        _datei(tmp_path, rel, "")
    entries = [("M", "tests/test_a.py", None), ("M", "tests/conftest.py", None),
               ("A", "tests/_helfer.py", None), ("D", "tests/test_weg.py", None),
               ("R100", "tests/test_alt.py", "tests/test_r.py"), ("M", "scripts/test_x.py", None),
               ("A", "tests/sub/test_tief.py", None)]
    assert tk._schwer_geaenderte(entries, tmp_path) == [
        "tests/sub/test_tief.py", "tests/test_a.py", "tests/test_r.py"]


def test_cli_exit_codes_und_meldung(tmp_path, capsys):
    rel = _datei(tmp_path, "tests/test_p.py", "import subprocess\nsubprocess.run(['x'])\n")
    assert tk.main(["schwer", "--repo", str(tmp_path), "--geaendert", rel]) == tk.EX_BEFUND
    aus = capsys.readouterr().out
    assert "! tests/test_p.py" in aus and "kein Messstand" in aus and "Exit 2" in aus
    _datei(tmp_path, rel, "import pytest, subprocess\npytestmark = pytest.mark.schwer(%s)\n" % GUT)
    assert tk.main(["schwer", "--repo", str(tmp_path), "--geaendert", rel]) == tk.EX_SAUBER


def test_schwer_ausfall_hat_eigenen_code(tmp_path, monkeypatch, capsys):
    import subprocess
    import verschiebung_erkennen as ve

    def git(repo, args, **kw):
        if args[0] == "merge-base":
            return subprocess.CompletedProcess(args, 1, "", "keine Basis")
        raise AssertionError(args)
    monkeypatch.setattr(tk, "_git", git)
    with pytest.raises(SystemExit) as exc:
        tk.main(["schwer", "--repo", str(tmp_path), "--gegen", "basis"])
    assert exc.value.code == 3
    monkeypatch.setattr(tk, "_git", lambda repo, args, **kw:
                        subprocess.CompletedProcess(args, 0, "B", ""))
    def diff(*a):
        raise tk.ListenFehler("Diff nicht lesbar")
    monkeypatch.setattr(tk, "_diff_entries_arbeitsbaum", diff)
    with pytest.raises(SystemExit) as exc:
        tk.main(["schwer", "--repo", str(tmp_path), "--gegen", "basis"])
    assert exc.value.code == 3
    def verschoben(*a, **kw):
        raise ve.VerschiebungsFehler("Merkmal kaputt")
    monkeypatch.setattr(ve, "verschoben_stand", verschoben)
    with pytest.raises(SystemExit) as exc:
        tk._schwer_verschiebung(tmp_path, "B", [("M", "tests/test_x.py", None)])
    assert exc.value.code == 3
    from types import SimpleNamespace
    monkeypatch.setattr(ve, "verschoben_stand", lambda *a, **kw: SimpleNamespace(umzuege={}))
    monkeypatch.setattr(tk, "_git", lambda repo, args, **kw:
                        subprocess.CompletedProcess(args, 1, "", "Dateiliste kaputt"))
    with pytest.raises(SystemExit) as exc:
        tk._schwer_verschiebung(tmp_path, "B", [("M", "tests/test_x.py", None)])
    assert exc.value.code == 3
    rel = _datei(tmp_path, "tests/test_x.py", "import subprocess\nsubprocess.run(['x'])\n")
    assert tk.main(["schwer", "--repo", str(tmp_path), "--geaendert", rel]) == 2
    # W13-C1b E1: auch ein nicht startbares Git ist ein benannter Lese-Ausfall.
    for grenze in ("merge-base", "diff", "ls-tree"):
        with monkeypatch.context() as m:
            def git_start(repo, args, **kw):
                if args[0] == grenze:
                    raise OSError("Git nicht startbar")
                return subprocess.CompletedProcess(args, 0, "B", "")
            def diff_start(*a):
                if grenze == "diff":
                    raise OSError("Diff nicht startbar")
                return [("M", rel, None)]
            m.setattr(tk, "_git", git_start)
            m.setattr(tk, "_diff_entries_arbeitsbaum", diff_start)
            with pytest.raises(SystemExit) as exc:
                tk.main(["schwer", "--repo", str(tmp_path), "--gegen", "basis"])
            assert exc.value.code == 3, grenze
    capsys.readouterr()


def test_rot_meldung_nennt_ausweg_und_regel(tmp_path, capsys):
    rel = _datei(tmp_path, "tests/test_p.py", "import subprocess\nsubprocess.run(['x'])\n")
    assert tk.main(["schwer", "--repo", str(tmp_path), "--geaendert", rel]) == tk.EX_BEFUND
    aus = capsys.readouterr().out
    assert "oder den Test leichter machen" in aus and "regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md (d)" in aus


# --------------------------------------------------------------------------- #
# Messstand: rechnen, lesen
# --------------------------------------------------------------------------- #

def _junit(ordner: Path, faelle: dict[str, float], skip: str | None = None) -> None:
    ordner.mkdir(parents=True, exist_ok=True)
    zeilen = []
    for kennung, sek in faelle.items():
        cls, name = kennung.rsplit("::", 1)
        kind = "<skipped/>" if kennung == skip else ""
        zeilen.append('<testcase classname="%s" name="%s" time="%s">%s</testcase>'
                      % (cls, name, sek, kind))
    (ordner / "junit.xml").write_text("<testsuites><testsuite>%s</testsuite></testsuites>"
                                      % "".join(zeilen), encoding="utf-8")


def test_kennung_aus_junit():
    assert sm.test_kennung("tests.test_x", "test_y[a.b]") == "tests/test_x.py::test_y[a.b]"
    assert sm.test_kennung("tests.sub.test_x.TestK", "test_y") == "tests/sub/test_x.py::TestK::test_y"
    assert sm.test_kennung("", "test_y") is None


def test_stand_zwei_fenster_aus_ordner(tmp_path):
    # Laeufe 1..10 (10 = neuester); test_lang immer 12 s, test_wechsel nur in den neuesten 5 ueber 10 s.
    for nr in range(1, 11):
        _junit(tmp_path / "laeufe" / str(nr) / "junit-teil-1",
               {"tests.test_a::test_lang": 12.0, "tests.test_a::test_wechsel": 15.0 if nr > 5 else 1.0,
                "tests.test_a::test_kurz": 0.1, "tests.test_a::test_skip": 99.0},
               skip="tests.test_a::test_skip")
    (tmp_path / "laeufe" / "11").mkdir()                       # Lauf ohne JUnit zaehlt nicht
    laeufe, ohne = sm.laeufe_aus_ordner(tmp_path / "laeufe")
    assert [nr for nr, _z in laeufe][:2] == ["10", "9"] and ohne == 1
    stand = sm.berechne_stand(laeufe, jetzt=JETZT)
    assert stand["status"] == "gemessen"
    assert stand["tests"] == {"tests/test_a.py::test_lang": [12.0, 12.0],
                              "tests/test_a.py::test_wechsel": [15.0, 1.0]}
    ziel = tmp_path / "stand.json"
    sm.schreibe_stand(stand, ziel)
    gelesen, text = sm.lies_stand(ziel, jetzt=JETZT)
    assert gelesen == stand and text.startswith("Messstand vom")


def test_unter_zehn_laeufen_nicht_gemessen(tmp_path):
    stand = sm.berechne_stand([(str(i), {"tests/test_a.py::t": 50.0}) for i in range(9)], jetzt=JETZT)
    assert stand["status"] == "nicht gemessen" and stand["tests"] == {}
    sm.schreibe_stand(stand, tmp_path / "s.json")
    gelesen, text = sm.lies_stand(tmp_path / "s.json", jetzt=JETZT)
    assert gelesen is None and text.startswith("kein Messstand (Stand nicht gemessen")


@pytest.mark.parametrize("inhalt,teil", [
    (None, "fehlt"),
    ("{kaputt", "unlesbar"),
    (json.dumps({"format": 9}), "Format"),
    (json.dumps(_stand({}, erstellt=JETZT - timedelta(days=31))), "abgelaufen"),
    (json.dumps(_stand({"t": [1]})), "unlesbar"),
], ids=["fehlt", "json", "format", "alt", "eintrag"])
def test_stand_kein_messstand(tmp_path, inhalt, teil):
    pfad = tmp_path / "s.json"
    if inhalt is not None:
        pfad.write_text(inhalt, encoding="utf-8")
    stand, text = sm.lies_stand(pfad, jetzt=JETZT)
    assert stand is None and text.startswith("kein Messstand") and teil in text
    assert sm.lies_stand(None)[1].startswith("kein Messstand")


def test_messung_cli_mit_ordner(tmp_path, capsys):
    for nr in range(1, 4):
        _junit(tmp_path / "l" / str(nr), {"tests.test_a::t": 1.0})
    assert sm.main(["--junit-ordner", str(tmp_path / "l"), "--ausgabe", str(tmp_path / "s.json")]) == 0
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["status"] == "nicht gemessen"
    assert sm.main(["--junit-ordner", str(tmp_path / "fehlt"), "--ausgabe", str(tmp_path / "x")]) == 2
    capsys.readouterr()


# --- #5658: Zeitwerte je Testdatei (--je-datei), gelesen von ci_teststufe.lies_dauern -----------------


def _je_datei(ordner: Path, ziel: Path) -> int:
    return sm.main(["--junit-ordner", str(ordner), "--je-datei", "--ausgabe", str(ziel)])


def test_je_datei_summiert_je_testdatei(tmp_path):
    # Aelterer Lauf 7 darf nicht einfliessen; 8 ist der neueste, 9 hat keinen auswertbaren Fall.
    _junit(tmp_path / "l" / "7" / "teil", {"tests.test_a::t1": 100.0})
    _junit(tmp_path / "l" / "8" / "junit-teil-1",
           {"tests.test_a::t1": 1.21, "tests.test_a.TestK::t2": 2.0, "tests.test_a::weg": 50.0},
           skip="tests.test_a::weg")
    _junit(tmp_path / "l" / "8" / "junit-teil-2", {"tests.sub.test_b::t": 0.34})
    _junit(tmp_path / "l" / "9", {})
    assert _je_datei(tmp_path / "l", tmp_path / "d.json") == 0
    daten = json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))
    assert daten["sekunden"] == {"tests/test_a.py": 3.2, "tests/sub/test_b.py": 0.3}
    assert daten["quelle"]["laeufe"] == ["8"]


def test_je_datei_ohne_berichte_exit_2(tmp_path, capsys):
    (tmp_path / "l").mkdir()
    assert _je_datei(tmp_path / "l", tmp_path / "d.json") == 2
    assert not (tmp_path / "d.json").exists()
    assert "kein auswertbarer Lauf" in capsys.readouterr().err
    assert sm.main(["--holen", "--je-datei", "--gh-repo", "o/r", "--ausgabe", str(tmp_path / "d.json")]) == 2
    assert "--je-datei" in capsys.readouterr().err


def test_je_datei_form_liest_ci_teststufe(tmp_path):
    import ci_teststufe
    _junit(tmp_path / "l" / "1", {"tests.test_a::t": 4.0})
    assert _je_datei(tmp_path / "l", tmp_path / "d.json") == 0
    assert ci_teststufe.lies_dauern(tmp_path / "d.json") == {"tests/test_a.py": 4.0}


def test_je_datei_lehnt_unbrauchbare_zeiten_ab(tmp_path, capsys):
    # Faengt: nan/inf/negativ landet in der Zeitwert-Datei und macht spaeter alle Testteile rot.
    for nr, wert in enumerate((float("nan"), float("inf"), -1.0)):
        ordner, ziel = tmp_path / str(nr), tmp_path / ("d%d.json" % nr)
        _junit(ordner / "1", {"tests.test_a::gut": 1.0, "tests.test_a::schlecht": wert})
        assert _je_datei(ordner, ziel) == 2, wert
        assert not ziel.exists(), wert
        assert "tests/test_a.py::schlecht" in capsys.readouterr().err


# --- SYS-PCLAST-01 W2 E6: nur Laeufe der eigenen Runner, N Teile aus den Job-Namen -------------------


def test_teile_aus_jobs_lokal_und_hosted():
    lokal = {"jobs": [{"name": "ks-tests-teil 1", "labels": [EIGEN_LABEL, "Windows", "ks-test"]},
                      {"name": "ks-tests-teil 2", "labels": [EIGEN_LABEL, "Windows", "ks-test"]}]}
    assert sm.teile_aus_jobs(lokal) == (True, 2)
    hosted = {"jobs": [{"name": "ks-tests-teil 1", "labels": ["windows-latest"]}]}
    assert sm.teile_aus_jobs(hosted) == (False, 1)
    assert sm.teile_aus_jobs({"jobs": []}) == (False, 0)


def test_hole_laeufe_nimmt_nur_eigene_runner(tmp_path, monkeypatch):
    """Hosted Lauf (Jobs ohne das Eigen-Runner-Label): nicht geladen, gehostet gezaehlt; lokaler Lauf: alle Teile geladen."""
    aufrufe = []

    def fake_gh(args):
        aufrufe.append(list(args))
        text = " ".join(args)
        if "workflows/ks-tests-pc.yml/runs" in text:
            return json.dumps({"workflow_runs": [{"id": 100, "created_at": "2026-11-02T10:00:00Z"},
                                                 {"id": 99, "created_at": "2026-11-02T09:00:00Z"}]})
        if "/runs/100/artifacts" in text:
            return json.dumps({"artifacts": [{"name": "skip-stand", "expired": False}] + [
                {"name": "junit-teil-%d" % i, "expired": False} for i in range(1, 6)]})
        if "/runs/99/artifacts" in text:
            return json.dumps({"artifacts": [{"name": "skip-stand", "expired": False},
                                             {"name": "junit-teil-1", "expired": False},
                                             {"name": "junit-teil-2", "expired": False}]})
        if "/runs/100/jobs" in text:
            return json.dumps({"jobs": [{"name": "ks-tests-teil %d" % i, "labels": ["windows-latest"],
                                         "conclusion": "success"} for i in range(1, 6)]})
        if "/runs/99/jobs" in text:
            return json.dumps({"jobs": [
                {"name": "ks-tests-teil %d" % i, "labels": [EIGEN_LABEL, "Windows", "ks-test"],
                 "conclusion": "success"} for i in (1, 2)]})
        if args[:2] == ["run", "download"]:
            ziel = Path(args[args.index("--dir") + 1])
            ziel.mkdir(parents=True, exist_ok=True)
            (ziel / "junit.xml").write_text(
                '<testsuites><testsuite><testcase classname="tests.test_a" name="t" time="1"/>'
                '</testsuite></testsuites>', encoding="utf-8")
            return ""
        raise AssertionError("unerwarteter gh-Aufruf: " + text)

    monkeypatch.setattr(sm, "_gh", fake_gh)
    ohne, gehostet = sm.hole_laeufe("o/r", tmp_path)
    assert (ohne, gehostet) == (0, 1)
    downloads = [a for a in aufrufe if a[:2] == ["run", "download"]]
    assert downloads and all(a[2] == "99" for a in downloads)        # der hosted Lauf wird nie geladen
    geladen = sorted(a[a.index("--name") + 1] for a in downloads)
    assert geladen == ["junit-teil-1", "junit-teil-2"]
    laeufe, kaputt = sm.laeufe_aus_ordner(tmp_path)
    assert [nr for nr, _z in laeufe] == ["99"] and kaputt == 0


def test_stand_grund_nennt_hosted():
    stand = sm.berechne_stand([(str(i), {"tests/test_a.py::t": 50.0}) for i in range(9)],
                              jetzt=JETZT, gehostet=3)
    assert stand["status"] == "nicht gemessen"
    assert "3 hosted Läufe nicht gezählt" in stand["grund"] and "Grenze 10.0 s" in stand["grund"]


def test_stand_grund_ohne_gehostete_laeufe_nennt_den_grund():
    """Seit GL-16 tragen auch hosted Vollläufe den Skip-Stand; sie fallen an der Jobs-Pruefung
    (`schwer_messung.teile_aus_jobs`) heraus, `gehostet` > 0 ist im Betrieb also moeglich. Ist es 0,
    keine irrefuehrende Zeile "0 hosted ...", sondern der Grund."""
    stand = sm.berechne_stand([(str(i), {"tests/test_a.py::t": 50.0}) for i in range(9)],
                              jetzt=JETZT)
    assert stand["status"] == "nicht gemessen"
    assert "0 hosted" not in stand["grund"]
    assert "keine hosted Läufe gesichtet" in stand["grund"] and "Grenze 10.0 s" in stand["grund"]


# --------------------------------------------------------------------------- #
# Bestand: die freien Dateien tragen die Marke (Erst-Nachzug; eine der zehn fiel mit W-ABBAU-4B)
# --------------------------------------------------------------------------- #

ERST_NACHZUG = ("test_ticket_sitzung_nurpruefen", "test_schlank_w3_landen", "test_schlank_w2b",
                "test_schlank_w2_landung", "test_ticket_sitzung", "test_schlank_w2c",
                "test_w_graph3_crash", "test_doc_tor_exitcode",
                "test_kontra")


def test_fehlende_datei_marke_meldet_ohne_rot(tmp_path, monkeypatch, capsys):
    _datei(tmp_path, "tests/test_probe.py", "def test_ok(): pass\n")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    # W13-C1b Runde 6: pytest zeigt bei gruenen Tests nur die Warnliste, nicht print.
    with pytest.warns(UserWarning, match="test_probe") as warnungen:
        test_erst_nachzug_traegt_gueltige_datei_marke("test_probe")
    assert len(warnungen) == 1
    assert any(z.startswith("::warning::") for z in str(warnungen[0].message).splitlines())
    assert "::warning::" not in capsys.readouterr().out
    assert "test_probe" in summary.read_text(encoding="utf-8")
    _datei(tmp_path, "tests/test_probe.py", "def (\n")
    with pytest.raises(SyntaxError):
        test_erst_nachzug_traegt_gueltige_datei_marke("test_probe")
    (tmp_path / "tests/test_probe.py").write_bytes(b"\xff")
    with pytest.raises(UnicodeError):
        test_erst_nachzug_traegt_gueltige_datei_marke("test_probe")


@pytest.mark.parametrize("name", ERST_NACHZUG)
def test_erst_nachzug_traegt_gueltige_datei_marke(name):
    pfad = ROOT / "tests" / ("%s.py" % name)
    if not pfad.is_file():
        pytest.skip("Datei steht nicht mehr (Abbau)")
    info = tk.lies_schwer_datei(tk._lies_quelle(pfad))
    # W13-C1b E1, C23: fehlende Marke meldet; Lese- und Parsefehler bleiben rot.
    urteil = tk._marken_urteil(info.datei_marken)
    if urteil is not None:
        from vortest_hook import ausfall_warnung
        text = "%s: %s; haelt nicht an" % (pfad.name, urteil)
        # W13-C1b Runde 6: eigene Befehlszeile in der sichtbaren pytest-Warnliste.
        meldung = ausfall_warnung(text, annotation=False)
        warnings.warn(text + "\n" + meldung, UserWarning, stacklevel=2)
