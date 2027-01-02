"""E3b.4d — scripts/ci_tests_vergessen.py (T1–T8, T10) und Formtest ks-tests-pc.yml (T9, T10);
E3b.4c-2 (Sharding 2x5) — Vereinigung zweier JUnit-Dateien (Beispiel 9), Form der drei Jobs, Ergebnis-Schritt des Sammel-Jobs.

Die JUnit-Berichte kommen aus einem echten kleinen pytest-Lauf auf einer Wegwerf-Testdatei
(regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md H1–H6), damit `type="pytest.skip"` bzw. `pytest.xfail` echt ist.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_tests_vergessen as ctv  # noqa: E402
from _ort_hilfe import EIGEN_LABEL  # noqa: E402


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echte JUnit-Berichte nur aus einem echten Wegwerf-pytest-Lauf (type=pytest.skip/xfail, Sammel-Skip-Form) und der Ergebnis-Schritt des Sammel-Jobs nur im echten Windows-PowerShell-Parser; beides laesst sich ohne Kindprozess nicht pruefen",
    zustaendig="SYS-TESTBAU-01",
)

# H6: Wert 120 s · Quelle: GIT_ZEITGRENZE_S in tests/test_schlank_w2_landung.py ·
# Folge: ein haengender Wegwerf-pytest-Lauf endet rot statt nie.
PYTEST_ZEITGRENZE_S = 120

WORKFLOW = ROOT / ".github" / "workflows" / "ks-tests-pc.yml"

PROBE = '''\
import pytest


def test_lauf():
    pass


def test_skip():
    pytest.skip("kein pwsh")


def test_bewusst():
    pytest.skip("bewusst: nur lokal")


@pytest.mark.xfail(strict=False, reason="quarantaene")
def test_xf():
    assert False


class TestK:
    @pytest.mark.parametrize("p", ["a", "b"])
    def test_p(self, p):
        pass
'''

SKIP = "test_probe::test_skip"
BEWUSST = "test_probe::test_bewusst"
XF = "test_probe::test_xf"


@pytest.fixture(scope="module")
def junit(tmp_path_factory) -> Path:
    ordner = tmp_path_factory.mktemp("probe")
    (ordner / "test_probe.py").write_text(PROBE, encoding="utf-8")
    xml = ordner / "junit.xml"
    out = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "test_probe.py", "-q",
                          "-p", "no:cacheprovider", f"--junitxml={xml}"],
                         cwd=ordner, capture_output=True, text=True, encoding="utf-8",
                         stdin=subprocess.DEVNULL, timeout=PYTEST_ZEITGRENZE_S, check=False)
    assert xml.is_file(), out.stdout + out.stderr
    return xml


def _stand(pfad: Path, ids) -> Path:
    pfad.write_text("".join(i + "\n" for i in ids), encoding="utf-8")
    return pfad


def _lauf(junit, tmp_path, capsys, stand_ids=None, *extra):
    argv = ["--junit", str(junit), "--schreibe-stand", str(tmp_path / "neu.txt"),
            "--zusammenfassung", str(tmp_path / "bericht.md")]
    if stand_ids is not None:
        argv += ["--stand", str(_stand(tmp_path / "stand.txt", stand_ids))]
    code = ctv.main(argv + list(extra))
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_junit_zaehlt_nur_echte_skips(junit):
    anzahl, skips = ctv.lies_junit(junit)
    assert anzahl == 6
    assert skips == {SKIP: "kein pwsh", BEWUSST: "bewusst: nur lokal"}


def test_t1_gleicher_stand_ist_gruen(junit, tmp_path, capsys):
    code, out, _ = _lauf(junit, tmp_path, capsys, [SKIP, BEWUSST])
    assert code == 0 and "gruen" in out
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8").splitlines() == sorted([SKIP, BEWUSST])


def test_t2_zusaetzlicher_skip_ist_rot_und_nennt_ihn(junit, tmp_path, capsys):
    code, out, _ = _lauf(junit, tmp_path, capsys, [BEWUSST])
    assert code == 1 and SKIP in out and "Neu uebersprungen" in out
    assert not (tmp_path / "neu.txt").exists()          # roter Lauf schreibt keinen Stand
    assert "ROT" in (tmp_path / "bericht.md").read_text(encoding="utf-8")


def test_t3_weniger_skips_als_im_stand_ist_gruen(junit, tmp_path, capsys):
    code, _out, _ = _lauf(junit, tmp_path, capsys, [SKIP, BEWUSST, "test_probe::test_frueher"])
    assert code == 0


def test_t4_neuer_sofort_uebersprungener_test_ist_rot(junit, tmp_path, capsys):
    # Stand ohne den Test (er war nicht da oder lief): jetzt uebersprungen -> rot.
    code, out, _ = _lauf(junit, tmp_path, capsys, [])
    assert code == 1 and SKIP in out


def test_t5_xfail_zaehlt_nicht(junit, tmp_path, capsys):
    code, out, _ = _lauf(junit, tmp_path, capsys, [SKIP, BEWUSST])
    assert code == 0 and XF not in out
    assert XF not in (tmp_path / "neu.txt").read_text(encoding="utf-8")


def test_t6_bewusst_ist_gruen_und_im_bericht_gelistet(junit, tmp_path, capsys):
    code, out, _ = _lauf(junit, tmp_path, capsys, [SKIP])
    assert code == 0
    assert f"bewusst uebersprungen: {BEWUSST} | bewusst: nur lokal" in out
    assert BEWUSST in (tmp_path / "bericht.md").read_text(encoding="utf-8")


def test_t7_fail_closed(junit, tmp_path, capsys):
    # Stand fehlt
    code, _out, err = _lauf(junit, tmp_path, capsys, None, "--stand", str(tmp_path / "gibt-es-nicht.txt"))
    assert code == 2 and "rot, fail-closed" in err
    # --stand ganz vergessen
    code, _out, err = _lauf(junit, tmp_path, capsys, None)
    assert code == 2 and "--stand fehlt" in err
    # JUnit unlesbar / ohne Testfaelle
    leer = tmp_path / "leer.xml"
    leer.write_text('<testsuites><testsuite tests="0"/></testsuites>', encoding="utf-8")
    assert ctv.main(["--junit", str(leer), "--bootstrap"]) == 2
    kaputt = tmp_path / "kaputt.xml"
    kaputt.write_text("<testsuites", encoding="utf-8")
    assert ctv.main(["--junit", str(kaputt), "--bootstrap"]) == 2
    assert ctv.main(["--junit", str(tmp_path / "fehlt.xml"), "--bootstrap"]) == 2
    # doppelte ID
    doppelt = tmp_path / "doppelt.xml"
    doppelt.write_text('<testsuites><testsuite><testcase classname="a" name="t"/>'
                       '<testcase classname="a" name="t"/></testsuite></testsuites>', encoding="utf-8")
    assert ctv.main(["--junit", str(doppelt), "--bootstrap"]) == 2
    assert "doppelte Test-ID" in capsys.readouterr().err


def test_t8_bootstrap_schreibt_stand_und_vergleicht_nicht(junit, tmp_path, capsys):
    code, out, _ = _lauf(junit, tmp_path, capsys, None, "--bootstrap")
    assert code == 0
    assert f"uebernommen: {SKIP} | kein pwsh" in out and f"uebernommen: {BEWUSST}" in out
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8").splitlines() == sorted([SKIP, BEWUSST])
    bericht = (tmp_path / "bericht.md").read_text(encoding="utf-8")
    assert "Bootstrap" in bericht and "kein pwsh" in bericht


NUR_TEXT = "!(steps.docs.outcome == 'success' && steps.docs.outputs.nur_docs == 'true')"
KEIN_DOCS = "needs.ks-tests-vorlauf.outputs.nur_docs != 'true'"
STUFE_AUS = "(inputs.kontroll == true || vars.KS_TESTSTUFE != 'aus')"


def _jobs():
    daten = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return daten, daten["jobs"]


def _namen(job):
    return [s.get("name") for s in job["steps"]]


def _schritt(job, name):
    treffer = [s for s in job["steps"] if s.get("name") == name]
    assert len(treffer) == 1, (name, len(treffer))
    return treffer[0]


def test_t10_leicht_zaehlt_nur_ausgefuehrte_dateien(tmp_path, capsys):
    xml = tmp_path / "junit.xml"
    xml.write_text('<testsuites><testsuite>'
                   '<testcase classname="tests.test_leicht" name="test_a"/>'
                   '<testcase classname="tests.test_leicht" name="test_b"><skipped type="pytest.skip" message="x"/></testcase>'
                   '</testsuite></testsuites>', encoding="utf-8")
    auswahl = tmp_path / "auswahl.txt"
    auswahl.write_text("tests/test_leicht.py\n", encoding="utf-8")
    stand = ["tests.test_schwer::test_s1", "tests.test_schwer.TestK::test_s2[p]", "tests.test_leicht::test_b"]
    code = ctv.main(["--junit", str(xml), "--stand", str(_stand(tmp_path / "stand.txt", stand)),
                     "--auswahl", str(auswahl)])
    out = capsys.readouterr().out
    assert code == 0 and "Stand 1," in out              # schwere Dateien zaehlen nicht, sind aber auch nicht "neu"
    # Ein Skip in einer Datei der Auswahl, der im Stand fehlt, bleibt rot.
    code = ctv.main(["--junit", str(xml), "--stand", str(_stand(tmp_path / "stand2.txt", stand[:2])),
                     "--auswahl", str(auswahl)])
    assert code == 1 and "tests.test_leicht::test_b" in capsys.readouterr().out


# --- Audit R1 (DeepSeek): Bootstrap nur auf main, Sammel-Skips, Schalter melden|scharf ---------------

SAMMEL_PROBE = {
    "test_mod.py": 'import pytest\npytest.skip("modul weg", allow_module_level=True)\n\ndef test_a():\n    pass\n',
    "test_imp.py": 'import pytest\npytest.importorskip("gibt_es_nicht_ks_xyz")\n\ndef test_b():\n    pass\n',
    "test_bew.py": 'import pytest\npytest.skip("bewusst: nur lokal", allow_module_level=True)\n',
    "test_ok.py": "def test_c():\n    pass\n",
}


@pytest.fixture(scope="module")
def junit_sammel(tmp_path_factory) -> Path:
    """Echte JUnit-Form von Sammel-Skips (gemessen: classname="", name=<modul>, kein type,
    message="collection skipped", Grund als Tupel im Text)."""
    ordner = tmp_path_factory.mktemp("sammel")
    for name, text in SAMMEL_PROBE.items():
        (ordner / name).write_text(text, encoding="utf-8")
    xml = ordner / "junit.xml"
    subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", *SAMMEL_PROBE, "-q",
                    "-p", "no:cacheprovider", f"--junitxml={xml}"],
                   cwd=ordner, capture_output=True, text=True, encoding="utf-8",
                   stdin=subprocess.DEVNULL, timeout=PYTEST_ZEITGRENZE_S, check=False)
    assert xml.is_file()
    return xml


def test_sammel_skips_zaehlen_mit_eindeutiger_id(junit_sammel):
    text = junit_sammel.read_text(encoding="utf-8")
    assert 'message="collection skipped"' in text and '<skipped message="collection skipped"' in text
    _anzahl, skips = ctv.lies_junit(junit_sammel)
    assert skips == {
        "test_mod::<Sammel-Skip>": "modul weg",
        "test_imp::<Sammel-Skip>": "could not import 'gibt_es_nicht_ks_xyz': No module named 'gibt_es_nicht_ks_xyz'",
        "test_bew::<Sammel-Skip>": "bewusst: nur lokal",
    }


def test_sammel_skip_ohne_type_im_pr_ist_rot_bewusst_gruen(junit_sammel, tmp_path, capsys):
    code, out, _ = _lauf(junit_sammel, tmp_path, capsys, [])
    assert code == 1 and "test_mod::<Sammel-Skip>" in out and "test_imp::<Sammel-Skip>" in out
    assert "bewusst uebersprungen: test_bew::<Sammel-Skip>" in out
    code, _out, _ = _lauf(junit_sammel, tmp_path, capsys, ["test_mod::<Sammel-Skip>", "test_imp::<Sammel-Skip>"])
    assert code == 0


def test_skipped_ohne_type_und_xfail_von_hand(tmp_path):
    xml = tmp_path / "j.xml"
    xml.write_text('<testsuites><testsuite>'
                   '<testcase classname="tests" name="test_pkg"><skipped message="collection skipped">x</skipped></testcase>'
                   '<testcase classname="" name="test_a"><skipped message="ohne type"/></testcase>'
                   '<testcase classname="a" name="t"><skipped type="pytest.xfail" message="q"/></testcase>'
                   '</testsuite></testsuites>', encoding="utf-8")
    _n, skips = ctv.lies_junit(xml)
    assert set(skips) == {"tests.test_pkg::<Sammel-Skip>", "test_a::<Sammel-Skip>"}


def test_bootstrap_nur_auf_main(junit, tmp_path, capsys):
    for zweig in ("ticket/9001-x", "main2", ""):
        code, _out, err = _lauf(junit, tmp_path, capsys, None, "--bootstrap", "--zweig", zweig)
        assert code == 2 and "nur auf main" in err and "fail-closed" in err
        assert not (tmp_path / "neu.txt").exists()
    code, _out, _err = _lauf(junit, tmp_path, capsys, None, "--bootstrap", "--zweig", "main")
    assert code == 0 and (tmp_path / "neu.txt").is_file()


def test_modus_scharf_ist_die_vorgabe_und_rot(junit, tmp_path, capsys):
    code, _out, err = _lauf(junit, tmp_path, capsys, None, "--stand", str(tmp_path / "fehlt.txt"))
    assert code == 2 and "rot, fail-closed" in err
    code, out, _ = _lauf(junit, tmp_path, capsys, [BEWUSST], "--modus", "scharf")
    assert code == 1 and "::error::" in out and not (tmp_path / "neu.txt").exists()
    with pytest.raises(SystemExit):
        ctv.main(["--junit", str(junit), "--modus", "irgendwas"])


def test_modus_melden_warnt_statt_rot_und_schreibt_keinen_stand(junit, tmp_path, capsys):
    # neue Skips: Warnung, Exit 0, kein Stand
    code, out, _ = _lauf(junit, tmp_path, capsys, [BEWUSST], "--modus", "melden")
    assert code == 0 and "::warning::Neu uebersprungen" in out and SKIP in out and "::error::" not in out
    assert not (tmp_path / "neu.txt").exists()
    assert "WARNUNG" in (tmp_path / "bericht.md").read_text(encoding="utf-8")
    # kein Stand auffindbar: Warnung, Exit 0, kein Stand
    code, out, _ = _lauf(junit, tmp_path, capsys, None, "--stand", str(tmp_path / "gibt-es-nicht.txt"), "--modus", "melden")
    assert code == 0 and "::warning::Kein Skip-Stand" in out and not (tmp_path / "neu.txt").exists()
    # gruener Vergleich in melden schreibt den Stand wie sonst
    code, _out, _ = _lauf(junit, tmp_path, capsys, [SKIP, BEWUSST], "--modus", "melden")
    assert code == 0 and (tmp_path / "neu.txt").is_file()


def test_modus_melden_laesst_echte_fehler_rot(junit, tmp_path, capsys):
    kaputt = tmp_path / "kaputt.xml"
    kaputt.write_text("<testsuites", encoding="utf-8")
    assert ctv.main(["--junit", str(kaputt), "--stand", str(tmp_path / "x.txt"), "--modus", "melden"]) == 2
    # Stand vorhanden, aber nicht lesbar (Verzeichnis statt Datei): bleibt Fehler
    ordner = tmp_path / "ist-ordner"
    ordner.mkdir()
    assert ctv.main(["--junit", str(junit), "--stand", str(ordner), "--modus", "melden"]) == 2
    # --stand ganz vergessen bleibt Fehler
    assert ctv.main(["--junit", str(junit), "--modus", "melden"]) == 2


# --- E3b.4c-2 / SYS-PCLAST-01 W2: Form der drei Jobs, Ergebnis-Schritt, Vereinigung aller Teile -----------


def _hosted_venv_form(env_run, testlauf_run):
    """Form der Hosted-Einrichtung seit SYS-PCLAST-01 W2 Runde 2: venv anlegen, die gepinnten
    Pakete in dieses venv installieren und den Testlauf mit dem venv-Python fahren. Nur so gilt
    hosted wie lokal `sys.executable != sys._base_executable` (tests/test_graph_runner_rot_beispiele.py)."""
    return ("Join-Path $env:RUNNER_TEMP 'ks-venv'" in env_run
            and "& $env:PY -m venv $venv" in env_run
            and "& $venvPy -m pip install -r requirements-ci-hosted.txt" in env_run
            and "KS_PY=$venvPy" in env_run
            and "& $env:KS_PY -X utf8 -m pytest" in testlauf_run)


def _ps_ergebnis(tmp_path, vorlauf, teile, nur_docs, teile_soll="2", weg="lokal"):
    """Fuehrt den echten Auswertungs-Schritt des Sammel-Jobs (Windows PowerShell wie auf dem Runner) aus."""
    skript = tmp_path / "ergebnis.ps1"
    skript.write_text(_schritt(_jobs()[1]["ks-tests"], "Ergebnis von Vorlauf und Haelften pruefen")["run"], encoding="utf-8")
    zusammenfassung = tmp_path / "summary.md"
    zusammenfassung.write_text("", encoding="utf-8")
    env = {**os.environ, "VORLAUF": vorlauf, "TEILE": teile, "NUR_DOCS": nur_docs,
           "TEILE_SOLL": teile_soll, "WEG": weg, "GITHUB_STEP_SUMMARY": str(zusammenfassung)}
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-Command", f". '{skript}'"],
                         env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         stdin=subprocess.DEVNULL, timeout=PYTEST_ZEITGRENZE_S, check=False)
    return out.returncode, zusammenfassung.read_text(encoding="utf-8")


# Beispiel 9: Vereinigung, Skip-Stand ----------------------------------------------------------------------

X = "tests.test_x::test_x"            # in Haelfte 2
Y = "tests.test_y::test_y"            # in Haelfte 1
Z = "tests.test_z::test_z"            # nicht im Stand


def _junit_datei(pfad: Path, faelle) -> Path:
    teile = []
    for klasse, name, skip in faelle:
        inner = f'<skipped type="pytest.skip" message="{skip}"/>' if skip else ""
        teile.append(f'<testcase classname="{klasse}" name="{name}">{inner}</testcase>')
    pfad.write_text("<testsuites><testsuite>" + "".join(teile) + "</testsuite></testsuites>", encoding="utf-8")
    return pfad


def _haelften(tmp_path, extra_h1=()):
    h1 = _junit_datei(tmp_path / "h1.xml", [("tests.test_a", "test_a", None), ("tests.test_y", "test_y", "kein pwsh"), *extra_h1])
    h2 = _junit_datei(tmp_path / "h2.xml", [("tests.test_b", "test_b", None), ("tests.test_x", "test_x", "kein pwsh")])
    return h1, h2


def _zwei(h1, h2, tmp_path, *extra):
    return ["--junit", str(h1), "--junit", str(h2), "--schreibe-stand", str(tmp_path / "neu.txt"),
            "--zusammenfassung", str(tmp_path / "bericht.md"), *extra]


def test_b9_vereinigung_gruen_und_stand_enthaelt_beide_haelften(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    stand = _stand(tmp_path / "stand.txt", [X, Y])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(stand)))
    out = capsys.readouterr().out
    assert code == 0 and "4 Testfaelle, Skips 2, Stand 2, neu 0" in out
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8").splitlines() == sorted([X, Y])   # beide Haelften, nicht nur eine
    assert "Vereinigung aus 2 JUnit-Dateien" in (tmp_path / "bericht.md").read_text(encoding="utf-8")
    # Reihenfolge der Dateien ist egal
    code = ctv.main(["--junit", str(h2), "--junit", str(h1), "--stand", str(stand)])
    assert code == 0 and "4 Testfaelle, Skips 2, Stand 2, neu 0" in capsys.readouterr().out
    # Die Zahl der Testfaelle ist die Summe beider Haelften; Einzel-Lesen bleibt wie vorher
    assert ctv.lies_junits([h1, h2])[0] == 4 and ctv.lies_junit(h1)[0] == 2


def test_b9_neuer_skip_in_einer_haelfte_ist_rot_ueber_die_vereinigung(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path, extra_h1=[("tests.test_z", "test_z", "kein pwsh")])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(_stand(tmp_path / "stand.txt", [X, Y]))))
    out = capsys.readouterr().out
    assert code == 1 and Z in out and "Neu uebersprungen" in out
    assert not (tmp_path / "neu.txt").exists()                      # roter Lauf schreibt keinen Stand


def test_b9_stand_wird_nicht_je_haelfte_verglichen(tmp_path, capsys):
    # Stand enthaelt X (Haelfte 2), Y (Haelfte 1) und einen Alt-Eintrag. Der neu geschriebene Stand besteht aus den Skips der
    # VEREINIGUNG (X und Y, nicht nur die der einen Haelfte); der Alt-Eintrag faellt weg wie bei einem Einzel-Lauf.
    h1, h2 = _haelften(tmp_path)
    ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(_stand(tmp_path / "stand.txt", [X, Y, "tests.test_alt::test_alt"]))))
    capsys.readouterr()
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8").splitlines() == sorted([X, Y])


def test_b9_auswahl_ist_die_ganze_auswahl_nicht_die_haelfte(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    auswahl = tmp_path / "auswahl.txt"
    auswahl.write_text("tests/test_a.py\ntests/test_b.py\ntests/test_x.py\ntests/test_y.py\ntests/test_schwer.py\n", encoding="utf-8")
    stand = _stand(tmp_path / "stand.txt", [X, Y, "tests.test_schwer::test_s"])
    assert ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(stand), "--auswahl", str(auswahl))) == 0
    assert "Stand 3," in capsys.readouterr().out


def test_b9_doppelte_id_in_beiden_haelften_ist_exit_2(tmp_path, capsys):
    h1 = _junit_datei(tmp_path / "h1.xml", [("tests.test_a", "test_a", None), ("tests.test_b", "test_b", None)])
    h2 = _junit_datei(tmp_path / "h2.xml", [("tests.test_b", "test_b", None), ("tests.test_c", "test_c", None)])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap"))
    err = capsys.readouterr().err
    assert code == 2 and "zwei JUnit-Dateien" in err and "tests.test_b::test_b" in err and "rot, fail-closed" in err
    assert not (tmp_path / "neu.txt").exists()


@pytest.mark.parametrize("modus", ["leer", "fehlt", "kaputt"])
def test_b9_leere_fehlende_oder_kaputte_haelfte_ist_exit_2(tmp_path, capsys, modus):
    h1, h2 = _haelften(tmp_path)
    if modus == "leer":
        h2.write_text('<testsuites><testsuite tests="0"/></testsuites>', encoding="utf-8")
    elif modus == "fehlt":
        h2.unlink()
    else:
        h2.write_text("<testsuites", encoding="utf-8")
    code = ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(_stand(tmp_path / "stand.txt", [X, Y]))))
    err = capsys.readouterr().err
    assert code == 2 and "rot, fail-closed" in err
    assert ("ohne Testfaelle" in err) is (modus == "leer")
    assert not (tmp_path / "neu.txt").exists()


def test_b9_bootstrap_ueber_beide_haelften(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main"))
    assert code == 0
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8").splitlines() == sorted([X, Y])
    assert f"uebernommen: {X}" in capsys.readouterr().out


# --- SYS-PCLAST-01 W2 E4.5: --teile und --abdeckung ------------------------------------------------

ABDECK_AUSWAHL = ["tests/test_a.py", "tests/test_b.py", "tests/test_x.py", "tests/test_y.py"]


def _auswahl_datei(tmp_path, dateien):
    pfad = tmp_path / "auswahl.txt"
    pfad.write_text("".join(d + "\n" for d in dateien), encoding="utf-8")
    return pfad


def test_teile_verlangt_genau_n_dateien(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    assert ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main", "--teile", "2")) == 0
    capsys.readouterr()
    # Gegenprobe: mit Soll 5 und 2 Dateien rot, ohne --teile gruen (die Pruefung traegt).
    assert ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main", "--teile", "5")) == 2
    assert "--teile 5" in capsys.readouterr().err
    assert ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main")) == 0
    capsys.readouterr()


def test_abdeckung_gruen_ueber_alle_dateien(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main",
                          "--abdeckung", "--auswahl", str(_auswahl_datei(tmp_path, ABDECK_AUSWAHL))))
    capsys.readouterr()
    bericht = (tmp_path / "bericht.md").read_text(encoding="utf-8")
    assert code == 0 and "Abdeckung: 4 Testfaelle" in bericht


def test_abdeckung_datei_ohne_testfall_ist_exit_2(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    auswahl = _auswahl_datei(tmp_path, ABDECK_AUSWAHL + ["tests/test_ohne.py"])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main",
                          "--abdeckung", "--auswahl", str(auswahl)))
    err = capsys.readouterr().err
    assert code == 2 and "ohne Testfall" in err and "tests/test_ohne.py" in err


def test_abdeckung_test_id_ausserhalb_der_auswahl_ist_exit_2(tmp_path, capsys):
    h1, h2 = _haelften(tmp_path)
    auswahl = _auswahl_datei(tmp_path, [d for d in ABDECK_AUSWAHL if d != "tests/test_y.py"])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main",
                          "--abdeckung", "--auswahl", str(auswahl)))
    err = capsys.readouterr().err
    assert code == 2 and "ausserhalb der Auswahl" in err and "tests.test_y::test_y" in err


def test_ohne_abdeckung_bleibt_die_fehlende_datei_gruen(tmp_path, capsys):
    # Gegenprobe: ohne --abdeckung zaehlt eine Auswahl-Datei ohne Testfall nicht (der Schalter traegt).
    h1, h2 = _haelften(tmp_path)
    auswahl = _auswahl_datei(tmp_path, ABDECK_AUSWAHL + ["tests/test_ohne.py"])
    stand = _stand(tmp_path / "stand.txt", [X, Y])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--stand", str(stand), "--auswahl", str(auswahl)))
    assert code == 0
    capsys.readouterr()


# --- Audit A1: --abdeckung prueft nur Dateien, die pytest als Testmodul sammelt ---------------------


def test_abdeckung_helfer_datei_ohne_testfall_ist_gruen(tmp_path, capsys):
    """Gegenprobe zu `test_abdeckung_datei_ohne_testfall_ist_exit_2`: eine Helfer-Datei
    (`tests/_x.py`, von pytest nicht gesammelt) verlangt keinen Testfall."""
    h1, h2 = _haelften(tmp_path)
    auswahl = _auswahl_datei(tmp_path, ABDECK_AUSWAHL + ["tests/_x.py", "tests/_noch_ein_helfer.py"])
    code = ctv.main(_zwei(h1, h2, tmp_path, "--bootstrap", "--zweig", "main",
                          "--abdeckung", "--auswahl", str(auswahl)))
    bericht = (tmp_path / "bericht.md").read_text(encoding="utf-8")
    assert code == 0
    assert "Abdeckung: 4 Testfaelle ueber alle 4 Testdateien der Auswahl" in bericht
    assert "2 Helfer-Datei(en) ohne Testfall erwartet" in bericht
    capsys.readouterr()


def test_abdeckung_liest_python_files_aus_pytest_ini(tmp_path):
    ini = tmp_path / "pytest.ini"
    ini.write_text("[pytest]\npython_files = pruef_*.py\n", encoding="utf-8")
    assert ctv.lies_python_files(ini) == ["pruef_*.py"]
    # Fehlt die Datei oder der Schluessel: pytest-Vorgabe (nicht fest kodiert im Ablauf).
    assert ctv.lies_python_files(tmp_path / "fehlt.ini") == ["test_*.py", "*_test.py"]
    ini.write_text("[pytest]\ntestpaths = tests\n", encoding="utf-8")
    assert ctv.lies_python_files(ini) == ["test_*.py", "*_test.py"]
    # Die echte pytest.ini der Wurzel setzt keinen eigenen Wert -> Vorgabe.
    assert ctv.lies_python_files() == ["test_*.py", "*_test.py"]


# --- Audit A2: Zaehler laeuft auch nach einem roten Teil ------------------------------------------


# --- Audit A3: Budget-Kette macht den Lauf nicht rot ----------------------------------------------


# --- Ticket #1436 Runde 6: PS 5.1 verträgt `@($list)` im Hashtable-Literal nicht ------------------


def test_e5_l5_0_ps51_vollstaendige_rohantwort(tmp_path):
    """Echter lokaler CLI-Pfad; keine gh-Aufrufe, keine gekuerzten Rohdaten."""
    env = dict(os.environ, KS_PY=sys.executable, E5_TEMP=str(tmp_path),
               E5_ROH=str(ROOT / "tests/fixtures/ci_testweg/run42583847375_jobs.json"),
               KS_TEST_WEG="auto", KS_WEG_EINGABE="", KS_HOSTED_BUDGET_USD="",
               KS_LAST_ZUSTAND="gelesen", KS_LAST_PROZENT="85", KS_STAND_FEHLER="",
               GITHUB_STEP_SUMMARY=str(tmp_path / "summary"))
    script = tmp_path / "l5-0.ps1"
    script.write_text(r'''
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -ne 5) { throw 'PowerShell 5.1 erforderlich' }
$alt = Join-Path $env:E5_TEMP 'alt'
$neu = Join-Path $env:E5_TEMP 'neu'
[IO.Directory]::CreateDirectory($alt) | Out-Null
[IO.Directory]::CreateDirectory($neu) | Out-Null
$stand = Join-Path $neu 'stand.json'
$summe = Join-Path $env:E5_TEMP 'summe'
$sperre = Join-Path $env:E5_TEMP 'sperre'
$probe = Join-Path $env:E5_TEMP 'probe'
& $env:KS_PY scripts/ci_testweg.py stand-sammeln --artefakte $alt --jobs $env:E5_ROH --lauf 42583847375 --ausgabe $stand --jetzt 2026-11-09
if ($LASTEXITCODE -ne 0) { throw 'stand-sammeln fehlgeschlagen' }
& $env:KS_PY scripts/ci_testweg.py stand-summe --artefakte $neu --ausgabe $summe --sperre-ausgabe $sperre --jetzt 2026-11-09
if ($LASTEXITCODE -ne 0) { throw 'stand-summe fehlgeschlagen' }
& $env:KS_PY scripts/ci_testweg.py sperre-gegenprobe --jobs $env:E5_ROH --ausgabe $probe --jetzt 2026-11-09
if ($LASTEXITCODE -ne 0) { throw 'Gegenprobe fehlgeschlagen' }
$env:KS_HOSTED_SPERRE = [IO.File]::ReadAllText($sperre).Trim()
if (-not $env:KS_HOSTED_SPERRE.StartsWith('gesperrt:')) { throw 'Sperre fehlt' }
if (-not [IO.File]::ReadAllText($probe).Contains('(Gegenprobe)')) { throw 'Probe fehlt' }
$env:GITHUB_OUTPUT = Join-Path $env:E5_TEMP 'gesperrt.out'
& $env:KS_PY scripts/ci_testweg.py waehlen --stand $summe
if ($LASTEXITCODE -ne 0) { throw 'waehlen gesperrt fehlgeschlagen' }
$env:KS_HOSTED_SPERRE = 'frei'
$env:GITHUB_OUTPUT = Join-Path $env:E5_TEMP 'frei.out'
& $env:KS_PY scripts/ci_testweg.py waehlen --stand $summe
if ($LASTEXITCODE -ne 0) { throw 'waehlen frei fehlgeschlagen' }
''', encoding="utf-8-sig")
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-File", str(script)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=PYTEST_ZEITGRENZE_S)
    assert p.returncode == 0, p.stdout + p.stderr
    assert (tmp_path / "summe").read_text(encoding="utf-8").strip() == "0.01"
    assert "weg=lokal" in (tmp_path / "gesperrt.out").read_text(encoding="utf-8")
    assert "GitHub hat hosted abgelehnt" in p.stdout
    assert "weg=github" in (tmp_path / "frei.out").read_text(encoding="utf-8")


# --- GL-16 E5 (#3456): sechs leichte Jobs auf GitHub-Rechnern, Umschalter KS_RUNNER_LEICHT ---------------------
RUNNER_LEICHT = "${{ fromJSON(vars.KS_RUNNER_LEICHT || '\"windows-latest\"') }}"
EIGENER_RUNNER = [EIGEN_LABEL, "ks-gate"]
LEICHTE_JOBS = [  # (Datei, Job-ID, Check-Name) - Namen stehen in .mergify.yml bzw. im Ruleset, nie umbenennen
    ("ks-vortest.yml", "ks-vortest", "ks-vortest"),
    ("ks-gate-push.yml", "ks-gate", "ks-gate"),
    ("ks-gate-push.yml", "gitleaks", "gitleaks"),
    ("ks-papier.yml", "ks-papier", "ks-papier"),
    ("ks-wartet-marke.yml", "ks-wartet-marke", "ks-wartet-marke"),
    ("ks-schwer-messung.yml", "messen", "ks-schwer-messung"),
]
BLEIBENDE_JOBS = [  # Rueckfallweg der Pflicht-Pruefung (Kopf ks-vortest.yml): bleiben auf dem eigenen Runner
    ("ks-tests-pc.yml", "ks-tests-vorlauf"),
    ("ks-tests-pc.yml", "ks-tests"),
    ("ks-vortest.yml", "ks-vortest-weg"),
]


def _wf(datei):
    return yaml.safe_load((ROOT / ".github" / "workflows" / datei).read_text(encoding="utf-8"))


def test_gl16_e5_umschalter_werte_sind_gueltiges_json():
    # Vorgabe '"windows-latest"' -> fromJSON = windows-latest; Rueckfall-Wert der Variable = Label-Liste.
    import json
    assert "'\"windows-latest\"'" in RUNNER_LEICHT
    assert json.loads('"windows-latest"') == "windows-latest"
    assert json.loads(f'["{EIGEN_LABEL}","ks-gate"]') == EIGENER_RUNNER


