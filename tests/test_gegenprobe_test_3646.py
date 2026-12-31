"""#3646 E23 T2: `scripts/gegenprobe_test.py` (Gegenprobe gegen eine abweichende korrekte Umsetzung).

Testliste sind neue Test-IDs. Testgrenzen: faengt Verdacht auf einer gueltigen Alternative,
Verwerfen einer falschen Alternative und die laute Meldung ohne Alternative; faengt nicht
Ueberspezifikation, die keine Alternative beruehrt, und beweist nichts. Die Modell-Erzeugung
wird nie aufgerufen (Alternative immer per `--alternative`).
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# H6: Kindprozesse der Helfer laufen mit stdin=DEVNULL und timeout (Muster tests/test_rot_vor_gruen.py,
# CHILD_TIMEOUT_S = 60: ein lokaler git-Aufruf braucht Sekunden; 60 s fangen einen haengenden
# Kindprozess, ohne einen gesunden zu treffen).
CHILD_TIMEOUT_S = 60
sys.path.insert(0, str(ROOT / "scripts"))
import gegenprobe_test  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="das Werkzeug startet pytest- und git-Kindprozesse in Wegwerf-Repos; ohne echte Kindprozesse wuerde die Gegenprobe nicht geprueft",
    zustaendig="ticket-3646",
)

# Testmaterial: Kopie der Probe aus Beleg sys-test-reno-01 (Etappe 5.1b, #3547).
PROBE = ROOT / "tests" / "fixtures" / "ueberspezifiziert_probe_3646"
NEU = ["test_fair_eindeutig", "test_ueber_reihenfolge", "test_ueber_typ",
       "test_ueber_mock", "test_fair_summe", "test_unter_summe"]
VORHANDEN_TYP = ("import kern\n\ndef test_vorhanden():\n"
                 "    assert type(kern.eindeutige([1, 1])) is list\n")


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=probe", "-c", "user.email=probe@example.invalid",
                        "-C", str(repo), *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=CHILD_TIMEOUT_S, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _probe(tmp_path, vorhanden=None):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copy(PROBE / "orig" / "kern.py", repo / "kern.py")
    if vorhanden:
        (repo / "test_vorhanden.py").write_text(vorhanden, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "basis")
    basis = _git(repo, "rev-parse", "HEAD")
    shutil.copy(PROBE / "probe_tests.py", repo / "test_probe.py")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "kopf")
    return repo, basis, _git(repo, "rev-parse", "HEAD")


def _lauf(repo, basis, kopf, capsys, *extra, tests=NEU):
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 *[f"test_probe.py::{n}" for n in tests], *extra])
    return code, capsys.readouterr().out


def test_gegenprobe_meldet_ueberspezifizierten_test_auf_korrekter_alternative(tmp_path, capsys):
    repo, basis, kopf = _probe(tmp_path)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 2, out
    assert "test_ueber_reihenfolge" in out and "test_ueber_typ" in out


def test_gegenprobe_meldet_fairen_test_nicht(tmp_path, capsys):
    repo, basis, kopf = _probe(tmp_path)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 2, out
    for fair in ("test_fair_eindeutig", "test_fair_summe", "test_unter_summe", "test_ueber_mock"):
        assert fair not in out, out
    # nur faire Tests: kein Verdacht, Exit 0 (ein Fehlalarm waere hier Exit 2)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"),
                      tests=["test_fair_eindeutig", "test_fair_summe"])
    assert code == 0, out


def test_gegenprobe_verwirft_alternative_die_vorhandene_tests_bricht(tmp_path, capsys):
    # Der vorhandene Test (Kopf-Fassung, unveraendert) verlangt eine Liste; alt_b liefert ein Tupel.
    basis_repo, basis, kopf = _probe(tmp_path, vorhanden=VORHANDEN_TYP)
    code, out = _lauf(basis_repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "keine gültige Alternative" in out and "test_vorhanden" in out
    assert "test_ueber_typ" not in out.split("keine gültige Alternative")[0]


def test_gegenprobe_ohne_alternative_ist_laut(tmp_path, capsys):
    repo, basis, kopf = _probe(tmp_path)
    code, out = _lauf(repo, basis, kopf, capsys)
    assert code == 3, out
    assert "Alternative" in out and "nicht prüfbar" in out
    with pytest.raises(SystemExit):  # --tests ist Pflicht: nie ein stilles Grün ohne Tests
        gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo)])


def test_gegenprobe_pytest_internalerror_ist_nicht_pruefbar(tmp_path, capsys):
    # Exit 3 (pytest.exit mit returncode 3, wie bei INTERNALERROR) darf nie als gueltige Alternative
    # oder als Entwarnung zaehlen: nichts wurde gemessen. Exit 2/4/5 bleiben wie bisher (4/5 und
    # 2 ohne rote IDs: nicht ausfuehrbar; 2 mit roten IDs: Test rot).
    repo, basis, kopf = _probe(tmp_path)
    alt = tmp_path / "alt_abbruch"
    alt.mkdir()
    orig = (PROBE / "alt_b_tupel" / "kern.py").read_text(encoding="utf-8")
    # Plugin-Absturz im Lauf (wie der Audit-Fund): pytest endet mit Exit 3 (INTERNALERROR)
    abbruch = "def pytest_runtest_logreport(report):\n    raise RuntimeError('Plugin kaputt')\n"
    absturz = "import _pytest.runner as r\nr.call_and_report = lambda *a, **k: 1 / 0\n"
    (alt / "kern.py").write_text(absturz + orig, encoding="utf-8")
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(alt))
    assert code == 3, out
    assert "nicht prüfbar" in out and "Exit 3" in out and "kein Verdacht" not in out
    # Am Kopf: conftest, das pytest mit Exit 3 beendet
    (repo / "conftest.py").write_text(abbruch, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "conftest")
    kopf2 = _git(repo, "rev-parse", "HEAD")
    code, out = _lauf(repo, basis, kopf2, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "nicht prüfbar" in out and "Exit 3" in out and "kein Verdacht" not in out


# ------------------------------------------------------------------ Audit Runde 2 (#3646)
def _basis_mit(tmp_path, dateien):
    """Basis = kern.py plus `dateien` (Pfad -> Text); Rueckgabe (repo, basis)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copy(PROBE / "orig" / "kern.py", repo / "kern.py")
    for pfad, text in dateien.items():
        (repo / pfad).parent.mkdir(parents=True, exist_ok=True)
        (repo / pfad).write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "basis")
    return repo, _git(repo, "rev-parse", "HEAD")


def _kopf(repo, vorher=None):
    shutil.copy(PROBE / "probe_tests.py", repo / "test_probe.py")
    if vorher:
        vorher()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "kopf")
    return _git(repo, "rev-parse", "HEAD")


def test_filter_findet_alt_test_ueber_import(tmp_path, capsys):
    # Fehler: der Alt-Test nennt `kern` nirgends, ruft es nur ueber ein Hilfsmodul auf; der
    # Wort-Filter sah ihn nicht, eine ihn brechende Alternative galt als gueltig.
    # Grenze: faengt direkte und Paket-Importe (ast, ueber Hilfsmodule); nicht dynamische Importe.
    repo, basis = _basis_mit(tmp_path, {
        "helfer.py": "import kern\n\n\ndef hole():\n    return kern.eindeutige([1, 1])\n",
        "test_vorhanden.py": "import helfer\n\n\ndef test_vorhanden():\n"
                             "    assert type(helfer.hole()) is list\n"})
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "test_vorhanden" in out and "dynamische Importe" in out


def test_filter_folgt_umbenannter_testdatei(tmp_path, capsys):
    # Fehler: eine im PR umbenannte Alt-Testdatei fehlte am Basis-Stand unter dem neuen Namen und
    # galt als neu (aus dem Filter ausgenommen). Grenze: git-Rename-Erkennung, nicht grosser Umbau.
    repo, basis = _basis_mit(tmp_path, {"test_vorhanden.py": VORHANDEN_TYP})
    kopf = _kopf(repo, lambda: _git(repo, "mv", "test_vorhanden.py", "test_verschoben.py"))
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "test_vorhanden" in out and "keine gültige Alternative" in out


def test_kopf_roter_alt_test_ist_nicht_pruefbar(tmp_path, capsys):
    # Fehler: ein am Kopf schon roter Alt-Test wurde aus dem Filter gerechnet; die Alternative
    # galt trotz fehlender gruener Grundlage als gueltig.
    repo, basis = _basis_mit(tmp_path, {
        "test_vorhanden.py": "import kern\n\n\ndef test_vorhanden():\n    assert False\n"})
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "nicht prüfbar" in out and "am Kopf" in out and "test_vorhanden" in out
    # ebenso ein am Kopf roter Beispiel-Befehl
    (tmp_path / "zwei").mkdir()
    repo2, basis2 = _basis_mit(tmp_path / "zwei", {})
    kopf2 = _kopf(repo2)
    code, out = _lauf(repo2, basis2, kopf2, capsys, "--alternative", str(PROBE / "alt_b_tupel"),
                      "--beispiel-befehl", "python -c 'raise SystemExit(1)'")
    assert code == 3, out
    assert "nicht prüfbar" in out and "Beispiel-Befehl" in out


def test_alle_neuen_tests_uebersprungen_ist_nicht_pruefbar(tmp_path, capsys):
    # Fehler: pytest-Exit 0 bei lauter uebersprungenen Tests galt als "kein Verdacht".
    # Grenze: faengt "0 ausgefuehrt"; nicht teilweise uebersprungene Parametrisierungen.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo)
    alt = tmp_path / "alt_skip"
    alt.mkdir()
    orig = (PROBE / "alt_b_tupel" / "kern.py").read_text(encoding="utf-8")
    (alt / "kern.py").write_text(
        "import pytest\npytest.skip('Alternative ueberspringt', allow_module_level=True)\n" + orig,
        encoding="utf-8")
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(alt))
    assert code == 3, out
    assert "nicht prüfbar" in out and "kein Verdacht" not in out and "übersprungen" in out


def test_rueckverfolgung_je_voller_id_in_meldung(tmp_path, capsys):
    # Fehler: Saetze wurden nur nach dem letzten Namensteil gespeichert; gleichnamige Tests in
    # zwei Dateien ueberschrieben sich, die Meldung nannte den falschen Satz.
    repo, basis = _basis_mit(tmp_path, {})
    shutil.copy(PROBE / "probe_tests.py", repo / "test_probe_b.py")
    kopf = _kopf(repo)
    bericht = tmp_path / "bericht.md"
    bericht.write_text(
        "Rückverfolgung: test_probe.py::test_ueber_typ | Stelle A | „Satz fuer Datei A“\n"
        "Rückverfolgung: test_probe_b.py::test_ueber_typ | Stelle B | „Satz fuer Datei B“\n",
        encoding="utf-8")
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_probe.py::test_ueber_typ", "test_probe_b.py::test_ueber_typ",
                                 "--alternative", str(PROBE / "alt_b_tupel"),
                                 "--bericht-file", str(bericht)])
    out = capsys.readouterr().out
    assert code == 2, out
    zeilen = {z.split(" rot ")[0].strip(): z for z in out.splitlines() if " rot auf " in z}
    assert "Satz fuer Datei A" in zeilen["test_probe.py::test_ueber_typ"], out
    assert "Satz fuer Datei B" in zeilen["test_probe_b.py::test_ueber_typ"], out


def test_lebenszeichen_wird_weitergegeben(tmp_path, capsys):
    # Fehler: der pytest-Kindprozess lief blockierend, seine Ausgabe kam erst am Ende (oder nie).
    # Grenze: macht einen haengenden Lauf als "sichtbar still" erkennbar, beendet ihn nicht.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo)
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_probe.py::test_fair_eindeutig",
                                 "--alternative", str(PROBE / "alt_b_tupel")])
    erg = capsys.readouterr()
    assert code == 0, erg.out
    assert "passed" in erg.err, erg.err  # Zeilen des Kindprozesses kommen auf stderr durch
    assert "passed" not in erg.out


# ------------------------------------------------------------------ Audit Runde 3 (#3646)
SKIP_ALT = "\nSKIP_ALT = True\n"
ALT_TEST = ("import kern\nimport pytest\n\n\ndef test_vorhanden():\n"
            "    if getattr(kern, 'SKIP_ALT', False):\n        pytest.skip('auf Alternative')\n"
            "    assert kern.eindeutige([1, 1]) is not None\n")


def _alt_mit_skip(tmp_path):
    alt = tmp_path / "alt_skip_marke"
    alt.mkdir()
    orig = (PROBE / "alt_b_tupel" / "kern.py").read_text(encoding="utf-8")
    (alt / "kern.py").write_text(orig + SKIP_ALT, encoding="utf-8")
    return alt


def test_alt_test_uebersprungen_auf_alternative_verwirft_sie(tmp_path, capsys):
    # Fehler: ein Alt-Test, der am Kopf besteht, auf der Alternative aber uebersprungen wird, galt
    # als nicht gebrochen (Exit 0 von pytest); die Alternative zaehlte als gueltig.
    # Grenze: faengt Skip (auch modulweit); xfail zaehlt wie "nicht bestanden" (verwirft ebenso).
    repo, basis = _basis_mit(tmp_path, {"test_vorhanden.py": ALT_TEST})
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(_alt_mit_skip(tmp_path)))
    assert code == 3, out
    assert "test_vorhanden" in out and "keine gültige Alternative" in out


def test_einzelner_neuer_test_uebersprungen_ist_nicht_gemessen(tmp_path, capsys):
    # Fehler: die Ausfuehrung wurde nur ueber alle neuen Tests gezaehlt; ein einzelner
    # uebersprungener neuer Test blieb ohne Hinweis. Grenze: nennt ihn je Test-ID, xfail ebenso
    # "nicht gemessen"; beweist nichts ueber den Test selbst.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo, lambda: (repo / "test_extra.py").write_text(
        ALT_TEST.replace("test_vorhanden", "test_extra_skip"), encoding="utf-8"))
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_probe.py::test_fair_eindeutig",
                                 "test_extra.py::test_extra_skip",
                                 "--alternative", str(_alt_mit_skip(tmp_path))])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "nicht gemessen" in out and "test_extra.py::test_extra_skip" in out, out


def test_lebenszeichen_bei_modell_erzeugung_und_beispiel_befehl(tmp_path, capsys, monkeypatch):
    # Fehler: Modell-Aufruf und Beispiel-Befehl sammelten ihre Ausgabe still (capture_output).
    # Grenze: macht stille Laeufe als sichtbar erkennbar (stderr), beendet sie nicht.
    gegenprobe_test._befehl_ok("python -c \"import sys; print('lz-befehl', file=sys.stderr)\"",
                               tmp_path)
    assert "lz-befehl" in capsys.readouterr().err
    repo, basis = _basis_mit(tmp_path, {})
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    (adapter_dir / "cli_adapter.py").write_text(
        "import json, sys\nprint('lz-modell', file=sys.stderr)\n"
        "print(json.dumps({'meta': {'returncode': 0}, 'raw_output': 'x = 1'}))\n", encoding="utf-8")
    monkeypatch.setattr(gegenprobe_test, "SCRIPTS", adapter_dir)
    meldungen = []
    erg = gegenprobe_test._erzeuge(repo, basis, ["kern.py"], ["Satz"], 1, "claude", "haiku",
                                   str(tmp_path), meldungen)
    assert len(erg) == 1, meldungen
    assert "lz-modell" in capsys.readouterr().err


# ------------------------------------------------------------------ Audit Runde 4 (#3646)
def test_unveraenderte_kopie_ist_keine_alternative(tmp_path, capsys):
    # Fehler: eine unveraenderte Kopie der Quelle (Zeilenenden egal) zaehlte als gueltige
    # Alternative und ergab "kein Verdacht". Grenze: faengt inhaltsgleiche Kopien (je Datei gegen
    # den Kopfstand); rein kosmetische Abweichungen (Kommentar/Leerraum) fallen nicht auf.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo)
    kopie = tmp_path / "alt_kopie"
    kopie.mkdir()
    orig = (PROBE / "orig" / "kern.py").read_text(encoding="utf-8")
    (kopie / "kern.py").write_bytes(orig.replace("\n", "\r\n").encode("utf-8"))
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(kopie))
    assert code == 3, out
    assert "unveränderte Kopie" in out and "kein Verdacht" not in out, out
    assert "kosmetische" in out, out  # Grenze laut in der Ausgabe


def test_am_kopf_uebersprungener_neuer_test_ist_nicht_pruefbar(tmp_path, capsys):
    # Fehler: am Kopf zaehlte nur, ob irgendein neuer Test lief; ein dort uebersprungener Test,
    # der auf der Alternative rot war, wurde als Verdacht gemeldet. Grenze: faengt am Kopf
    # uebersprungene/xfail neue Tests je ID; beweist nichts ueber den Test selbst.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo, lambda: (repo / "test_extra.py").write_text(
        "import kern\nimport pytest\n\n\ndef test_kopf_skip():\n"
        "    if isinstance(kern.eindeutige([1, 1]), list):\n"
        "        pytest.skip('am Kopf')\n    assert False\n", encoding="utf-8"))
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_probe.py::test_fair_eindeutig",
                                 "test_extra.py::test_kopf_skip",
                                 "--alternative", str(PROBE / "alt_b_tupel")])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "nicht prüfbar" in out and "test_extra.py::test_kopf_skip" in out, out
    assert "rot auf" not in out, out


# ------------------------------------------------------------------ Audit Runde 5 (#3646)
def test_filter_findet_alt_test_ueber_conftest_fixture(tmp_path, capsys):
    # Fehler (R5 terra): der Alt-Test nutzt nur eine Fixture aus `conftest.py`, die `kern` importiert;
    # er nennt und importiert `kern` nicht, also erreichte der Filter nur conftest.py, nicht den
    # Test, und eine ihn brechende Alternative galt als gueltig.
    # Grenze: faengt Alt-Tests im Geltungsbereich (Ordner und darunter) eines conftest.py, das die
    # Quelle direkt oder ueber Importketten laedt; nicht Fixtures aus pytest-Plugins ausserhalb des
    # Repos (nicht sichtbar).
    repo, basis = _basis_mit(tmp_path, {
        "conftest.py": "import kern\nimport pytest\n\n\n@pytest.fixture\ndef ergebnis():\n"
                       "    return kern.eindeutige([1, 1])\n",
        "test_vorhanden.py": "def test_vorhanden(ergebnis):\n    assert type(ergebnis) is list\n"})
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "test_vorhanden" in out and "keine gültige Alternative" in out


# ------------------------------------------------------------------ Audit Runde 6 (#3646)
def test_deselect_trifft_keinen_alt_test_mit_gleichem_praefix(tmp_path, capsys):
    # Fehler (R6 terra): `--deselect=<neuer Test>` ist in pytest ein Praefixfilter; der neue Test
    # `test_typ` nahm den vorhandenen `test_typ_alt` derselben Datei mit aus dem Filter, eine ihn
    # brechende Alternative galt als gueltig (Exit 2/0 statt 3).
    # Grenze: neue Tests werden exakt per ID abgewaehlt; Parametrisierungen eines abgewaehlten
    # nackten Namens (`name[...]`) gehen mit; nicht gefangen: Kollisionen ueber Parametrisierung.
    alt_test = "import kern\n\n\ndef test_typ_alt():\n    assert type(kern.eindeutige([1, 1])) is list\n"
    repo, basis = _basis_mit(tmp_path, {"test_vorhanden.py": alt_test})
    kopf = _kopf(repo, lambda: (repo / "test_vorhanden.py").write_text(
        alt_test + "\n\ndef test_typ():\n    assert kern.eindeutige([1, 1]) is not None\n",
        encoding="utf-8"))
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_vorhanden.py::test_typ",
                                 "--alternative", str(PROBE / "alt_b_tupel")])
    out = capsys.readouterr().out
    assert code == 3, out
    assert "test_typ_alt" in out and "keine gültige Alternative" in out, out


PARAM_TEST = ("import pytest\nimport kern\n\n\n@pytest.mark.parametrize('x', ['a b', 'c'])\n"
              "def test_param(x):\n    assert kern.eindeutige([1, 1]) is not None\n"
              "    assert x != 'a b' or type(kern.eindeutige([1, 1])) is list\n")


def test_gegenprobe_nimmt_id_mit_leerzeichen(tmp_path, capsys):
    # Fehler (R6 terra): `test_param[a b]` wurde als ID abgelehnt, und die pytest-Ausgabe
    # (`FAILED ...[a b] - ...`) wurde an der Leerstelle abgeschnitten.
    # Grenze: Leerraum innerhalb `[...]` (eine gemeinsame Regel, `brief_preflight.ist_test_id`);
    # nicht gefangen: eine ID, die selbst ` - ` ausserhalb der Klammer traegt.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo, lambda: (repo / "test_param.py").write_text(PARAM_TEST, encoding="utf-8"))
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo), "--tests",
                                 "test_param.py::test_param[a b]",
                                 "--alternative", str(PROBE / "alt_b_tupel")])
    out = capsys.readouterr().out
    assert code == 2, out
    assert "test_param.py::test_param[a b] rot auf" in out, out


def test_aufruffehler_ist_nicht_exit_2(capsys):
    # Fehler (R6 deepseek): argparse beendet mit Exit 2 = derselbe Code wie "Verdacht".
    # Grenze: Aufruf-Fehler (fehlende/unbekannte Optionen) enden mit Exit 4 (frei: 0 kein Verdacht,
    # 2 Verdacht, 3 nicht pruefbar; 4 = Aufruf falsch, Wert 4 wie pytest "Aufruf-Fehler"); `--help`
    # bleibt Exit 0.
    with pytest.raises(SystemExit) as exc:
        gegenprobe_test.main(["--base", "x"])
    assert exc.value.code == 4
    assert "required" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        gegenprobe_test.main(["--help"])
    assert exc.value.code == 0


def test_testdatei_mit_bom_wird_gelesen(tmp_path, capsys):
    # Fehler (Messakte E23 T2, Werkzeug-Fehler 1): eine Alt-Testdatei mit UTF-8-BOM (4 von 10 PRs)
    # lehnte `ast.parse` ab ("Testdatei nicht lesbar", Exit 3); ebenso galt eine Alternative mit
    # BOM nicht als unveraenderte Kopie.
    # Grenze: faengt UTF-8-BOM in Test- und Quelldateien; andere Kodierungen bleiben laut.
    fair = "import kern\n\n\ndef test_vorhanden():\n    assert kern.eindeutige([1, 1]) is not None\n"
    repo, basis = _basis_mit(tmp_path, {})
    (repo / "test_vorhanden.py").write_bytes(b"\xef\xbb\xbf" + fair.encode("utf-8"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "alt-test mit bom")
    basis = _git(repo, "rev-parse", "HEAD")
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 2, out
    assert "nicht lesbar" not in out, out
    bom_kopie = tmp_path / "alt_bom_kopie"
    bom_kopie.mkdir()
    orig = (PROBE / "orig" / "kern.py").read_text(encoding="utf-8")
    (bom_kopie / "kern.py").write_bytes(b"\xef\xbb\xbf" + orig.encode("utf-8"))
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(bom_kopie))
    assert code == 3 and "unveränderte Kopie" in out, out


@pytest.mark.parametrize("pfad", ["tests/fixtures/test_beispiel.py", "_archive/tests/test_alt.py",
                                  "tests/helfer.py"])
def test_fixture_und_archiv_dateien_sind_keine_tests(tmp_path, capsys, pfad):
    # Fehler (Messakte E23 T2, Werkzeug-Fehler 2): jede `.py` unter `tests/` und `_archive/tests/`
    # zaehlte als Alt-Testdatei; Fixture-/Archiv-Dateien (nie von pytest gesammelt) brachen die
    # Alternative und machten den Lauf unpruefbar.
    # Grenze: Testdatei = pytest-Namensregel (`test_*.py`, `*_test.py`) ausserhalb von
    # `tests/fixtures/` und `_archive/`; nicht gefangen: eigene `python_files`-Einstellung (im
    # Repo nicht gesetzt).
    repo, basis = _basis_mit(tmp_path, {pfad: VORHANDEN_TYP})
    kopf = _kopf(repo)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 2, out
    assert pfad not in out and "keine gültige Alternative" not in out, out


def _fake_adapter(tmp_path, monkeypatch, roh):
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir(exist_ok=True)
    (adapter_dir / "cli_adapter.py").write_text(
        "import json\nprint(json.dumps({'meta': {'returncode': 0}, 'raw_output': %r}))\n" % roh,
        encoding="utf-8")
    monkeypatch.setattr(gegenprobe_test, "SCRIPTS", adapter_dir)


def test_alternative_ohne_gueltige_syntax_wird_verworfen(tmp_path, capsys, monkeypatch):
    # Fehler (Messakte E23 T2, Werkzeug-Fehler 3): die erzeugte Alternative begann mit
    # `<invoke name="Read">` (Werkzeug-Text statt Code) und wurde als Alternative benutzt: 18
    # Fehlalarme. Ebenso eine von Hand angegebene Alternative mit Syntaxfehler (Exit 2 statt 3).
    # Grenze: faengt nicht parsbare .py (ast.parse) als verworfen mit Grund; nicht gefangen:
    # parsbare, aber semantisch falsche Alternativen (dafuer der Korrektheits-Filter).
    repo, basis = _basis_mit(tmp_path, {})
    _fake_adapter(tmp_path, monkeypatch, '<invoke name="Read">\n<parameter name="file_path">x</parameter>')
    meldungen = []
    erg = gegenprobe_test._erzeuge(repo, basis, ["kern.py"], ["Satz"], 1, "claude", "haiku",
                                   str(tmp_path), meldungen, roh_ordner=tmp_path / "roh")
    assert erg == [], meldungen
    assert any("Syntax" in m for m in meldungen), meldungen
    kopf = _kopf(repo)
    kaputt = tmp_path / "alt_kaputt"
    kaputt.mkdir()
    (kaputt / "kern.py").write_text("def eindeutige(:\n", encoding="utf-8")
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(kaputt))
    assert code == 3 and "Syntax" in out and "VERDACHT" not in out, out


def test_rohausgabe_bleibt_bei_unerkannter_datei(tmp_path, monkeypatch):
    # Fehler (Messakte E23 T2, Werkzeug-Fehler 4): erkannte die Erzeugung keine Datei, ging die
    # Rohausgabe des Modells mit dem Temp-Ordner verloren; die Ursache war nicht nachpruefbar.
    # Grenze: unerkannte oder verworfene Modell-Ausgabe liegt als Datei im Roh-Ordner, die Meldung
    # nennt den Pfad; nicht gefangen: Ausgaben erfolgreich erkannter Alternativen (liegen im
    # Arbeits-Ordner und werden mit ihm geloescht).
    repo, basis = _basis_mit(tmp_path, {"zwei.py": "y = 2\n"})
    roh = "### DATEI: andere.py\nx = 1\n"
    _fake_adapter(tmp_path, monkeypatch, roh)
    meldungen = []
    erg = gegenprobe_test._erzeuge(repo, basis, ["kern.py", "zwei.py"], ["Satz"], 1, "claude",
                                   "haiku", str(tmp_path), meldungen, roh_ordner=tmp_path / "roh")
    assert erg == [], meldungen
    dateien = list((tmp_path / "roh").glob("*"))
    assert len(dateien) == 1 and dateien[0].read_text(encoding="utf-8") == roh
    assert any(str(dateien[0]) in m for m in meldungen), meldungen


# ------------------------------------------------------------------ Audit Runde 7 (#3646)
def test_stiller_kindprozess_endet_ueber_lebenszeichen():
    # Fehler (R7 terra): `_lauf_sichtbar()` wartete auf einen Kindprozess ohne jede Ausgabe
    # unbegrenzt (`proc.wait()`); der Lauf endete nie.
    # Grenze: faengt einen Kindprozess ohne ein Byte Ausgabe ueber die Stille-Schwelle aus
    # `adapter_puls.py` (hier per Parameter klein gesetzt; Standard = dortiger Wert) als "nicht
    # prüfbar: still seit ..." (NotCheckable, in `main` Exit 3); faengt nicht einen Prozess, der
    # weiter Ausgabe liefert, aber nie fertig wird (bewusst: Lebenszeichen = arbeitet).
    # H6/V7: das Kind hat selbst ein Ende (sleep 120 s); die kleine Schwelle ist ein Parameter
    # dieses Tests, kein erhoehter Wert.
    import time
    still = [sys.executable, "-c", "import time; time.sleep(120)"]
    start = time.monotonic()
    with pytest.raises(gegenprobe_test.NotCheckable, match="still seit"):
        gegenprobe_test._lauf_sichtbar(still, ROOT, stille_s=1.0)
    assert time.monotonic() - start < CHILD_TIMEOUT_S
    # Absicherung: ein Prozess mit laufender Ausgabe wird trotz kleiner Schwelle nicht beendet.
    redet = [sys.executable, "-u", "-c",
             "import time\nfor i in range(8):\n    print('lebt', flush=True)\n    time.sleep(0.4)"]
    rc, aus, _ = gegenprobe_test._lauf_sichtbar(redet, ROOT, stille_s=1.0)
    assert rc == 0 and aus.count("lebt") == 8
    # Die Standard-Schwelle kommt aus adapter_puls (Anlauf-Budget), kein eigener Wert.
    puls = gegenprobe_test.adapter_puls
    assert gegenprobe_test._standard_stille_s() == max(puls.ANLAUF_STILLE_MAX, puls.STILLE_MAX)


def _conftest_repo(tmp_path, conftest, dateien):
    """Basis-Repo mit kern.py, `conftest.py` und weiteren Dateien (Pfad -> Text); (repo, basis, kopf)."""
    repo, basis = _basis_mit(tmp_path, {"conftest.py": conftest, **dateien})
    return repo, basis, _kopf(repo)


FIXTURE_IMPORT = ("import pytest\n\n\n@pytest.fixture\ndef ergebnis():\n    import kern\n"
                  "    return kern.eindeutige([1, 1])\n")
FIXTURE_TESTS = {"test_nutzt.py": "def test_a(ergebnis):\n    assert ergebnis is not None\n",
                 "test_nutzt_nicht.py": "def test_b():\n    assert True\n"}


def test_conftest_fixture_waehlt_nur_nutzende_testdateien(tmp_path):
    # Fehler (Messakte E23 T2 Lauf 2, PR 2): die conftest.py importierte die Quelle in EINER Fixture;
    # damit zaehlten alle Testdateien des Ordners als betroffen (474 Dateien je Alternative).
    # Grenze: Import auf Modulebene der conftest -> alle Testdateien im Geltungsbereich; Import nur
    # in einer benannten (nicht-autouse) Fixture -> nur Testdateien, die den Fixture-Namen als
    # Parameter nutzen (ast); nicht gefangen: indirekte Fixture-Ketten ueber mehrere Fixtures
    # (bleiben unerkannt, werden laut genannt).
    repo, basis, kopf = _conftest_repo(tmp_path, FIXTURE_IMPORT, FIXTURE_TESTS)
    meldungen = []
    dateien, _ = gegenprobe_test._vorhandene_tests(repo, basis, kopf, ["kern.py"], meldungen)
    assert dateien == ["test_nutzt.py"], dateien
    assert any("indirekte Fixture-Ketten" in m for m in meldungen), meldungen
    (tmp_path / "zwei").mkdir()
    modul = "import kern\n" + FIXTURE_IMPORT.replace("    import kern\n", "")
    repo2, basis2, kopf2 = _conftest_repo(tmp_path / "zwei", modul, FIXTURE_TESTS)
    dateien2, _ = gegenprobe_test._vorhandene_tests(repo2, basis2, kopf2, ["kern.py"], [])
    assert sorted(dateien2) == ["test_nutzt.py", "test_nutzt_nicht.py"], dateien2


def test_autouse_fixture_ausschluss_ist_laut(tmp_path):
    # Fehler (Messakte E23 T2 Lauf 2, PR 2): eine autouse-Fixture, die die Quelle nur per
    # monkeypatch abschirmt, wählte die ganze Suite je Alternative aus (Lauf > 1 h).
    # Grenze: Import nur in autouse-Fixtures oder pytest-Hooks waehlt NICHT aus, wird aber laut
    # gemeldet ("Filter-Ausschluss: autouse/Hook in <conftest>:<zeile>, <n> Testdateien nicht
    # geprüft"); nicht gefangen: ob der Ausschluss zu Recht erfolgt (Handpruefung).
    conftest = ("import pytest\n\n\n@pytest.fixture(autouse=True)\ndef _abschirmung(monkeypatch):\n"
                "    import kern\n    monkeypatch.setattr(kern, 'eindeutige', kern.eindeutige)\n\n\n"
                "def pytest_configure(config):\n    import kern\n")
    texte = {"test_a.py": "def test_a():\n    assert True\n",
             "test_b.py": "def test_b():\n    assert True\n"}
    repo, basis, kopf = _conftest_repo(tmp_path, conftest, texte)
    meldungen = []
    dateien, _ = gegenprobe_test._vorhandene_tests(repo, basis, kopf, ["kern.py"], meldungen)
    assert dateien == [], dateien
    zeilen = [m for m in meldungen if m.startswith("Filter-Ausschluss: autouse/Hook in conftest.py:")]
    assert len(zeilen) == 2, meldungen  # autouse-Fixture und Hook je eine Zeile
    assert all("2 Testdateien nicht geprüft" in z for z in zeilen), zeilen


def test_erzeugungsauftrag_verlangt_nur_code_ohne_werkzeuge(tmp_path, monkeypatch):
    # Fehler (Messakte E23 T2 Lauf 2, PR 1): zwei Alternativen bestanden aus einem Werkzeug-Aufruf
    # (Wegweiser lesen) statt aus `### DATEI:`-Bloecken; der Helfer-Startsatz des Adapters ("lies
    # regeln/_wegweiser/...") verleitete das Modell dazu. Begruendung der Wahl: der Startsatz haengt
    # NICHT an `--helfer-lauf` (das setzt nur den Warteschlangen-Rang), sondern entfaellt fuer
    # `--lauf-rolle worker` (`cli_adapter.auftrag_mit_startsatz`); die Erzeugung setzt darum
    # `--lauf-rolle worker` und fuer claude `--ohne-werkzeuge`.
    # Grenze: faengt einen Auftrag mit Lese-/Wegweiser-Anweisung oder ohne `--ohne-werkzeuge`/Rolle
    # worker; nicht gefangen: Modell-Verweigerung wegen duenner Anforderung (bleibt als verworfene
    # Alternative mit Rohausgabe).
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    (adapter_dir / "cli_adapter.py").write_text(
        "import json, sys\nopen(sys.argv[0] + '.argv', 'w', encoding='utf-8').write(json.dumps(sys.argv))\n"
        "print(json.dumps({'meta': {'returncode': 0}, 'raw_output': 'x = 1'}))\n", encoding="utf-8")
    monkeypatch.setattr(gegenprobe_test, "SCRIPTS", adapter_dir)
    repo, basis = _basis_mit(tmp_path, {})
    gegenprobe_test._erzeuge(repo, basis, ["kern.py"], ["Satz"], 1, "claude", "haiku",
                             str(tmp_path), [])
    argv = json.loads((adapter_dir / "cli_adapter.py.argv").read_text(encoding="utf-8"))
    assert "--ohne-werkzeuge" in argv, argv
    assert argv[argv.index("--lauf-rolle") + 1] == "worker", argv
    prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
    assert "Wegweiser" not in prompt and "lies " not in prompt.lower(), prompt[:300]
    import cli_adapter  # mit dieser Rolle fuegt der Adapter keinen Startsatz an
    assert cli_adapter.auftrag_mit_startsatz(prompt, None, "worker") == prompt


# ------------------------------------------------------------------ Messlauf 3 (#3646)
def test_verschachtelte_pytest_ausgabe_zaehlt_nicht_als_rot(tmp_path):
    # Fehler (Messakte E23 Lauf 3, W-A): `_pytest()` las jede Zeile `FAILED|ERROR <id>` der
    # Gesamtausgabe als roten Test; ein Test, der selbst pytest startet, druckt solche Zeilen (und
    # `PASSED <id>`-Zeilen) fuer Tests, die nicht zum aeusseren Lauf gehoeren. Ergebnis je ID kommt
    # jetzt nur aus dem eigenen Lauf (Plugin-Datei).
    # Grenze: faengt FAILED/ERROR/PASSED-Zeilen aus Kindprozess-pytest-Laeufen; nicht gefangen:
    # Tests, die selbst falsche Ergebnisse melden.
    # #6286: --rootdir/--confcutdir binden den Kindlauf an sein tmp_path; sonst nimmt
    # pytest einen gemeinsamen Oberordner als Wurzel und listet ihn waehrend des Sammelns auf.
    baum = tmp_path / "baum"
    baum.mkdir()
    (baum / "test_aussen.py").write_text(
        "import subprocess, sys, pathlib\n"
        f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
        "from start_hilfe import verborgen_kwargs\n\n"
        "def test_aussen(tmp_path):\n"
        "    (tmp_path / 'test_innen.py').write_text("
        "'def test_rot():\\n    assert 0\\n\\ndef test_gruen():\\n    pass\\n')\n"
        "    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', "
        "'-rA', '--rootdir', str(tmp_path), '--confcutdir', str(tmp_path), "
        "str(tmp_path / 'test_innen.py')], capture_output=True, text=True, "
        "stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())\n"
        "    assert r.returncode == 1\n"
        "    print(r.stdout)\n"
        "    assert 'FAILED' in r.stdout\n"
        "    assert False, r.stdout\n", encoding="utf-8")
    rc, rot, rot_dateien, aus = gegenprobe_test._pytest(baum, ["test_aussen.py"])
    assert "FAILED " in aus  # Vorbedingung: die verschachtelte Zeile steht in der Gesamtausgabe
    assert rc == 1
    assert rot == {"test_aussen.py::test_aussen"}, rot
    assert rot_dateien == set(), rot_dateien
    assert not any("test_innen" in i or "test_rot" in i or "test_gruen" in i
                   for i in gegenprobe_test._bestanden(aus)), aus
    assert gegenprobe_test._ausgefuehrt(aus) == 1, aus


def test_meldung_unterscheidet_verweigerung_von_aufruffehler(tmp_path, capsys, monkeypatch):
    # Fehler (Messakte E23 Lauf 3, W-B): alle Modell-Aufrufe endeten mit Exit 0, das Modell
    # verweigerte (Text statt Code); gemeldet wurde "Modell-Aufruf fehlgeschlagen".
    # Grenze: faengt "alle Aufrufe Exit 0, keine Datei erkannt" als Verweigerung mit Pfad der
    # Rohausgabe, getrennt vom echten Aufruffehler (Exit != 0); nicht gefangen: Verweigerung, die
    # trotzdem parsbaren Code enthaelt.
    repo, basis = _basis_mit(tmp_path, {})
    kopf = _kopf(repo)
    (repo / "kern.py").write_text((repo / "kern.py").read_text(encoding="utf-8") + "\n# neu\n",
                                  encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "aendert quelle")
    kopf = _git(repo, "rev-parse", "HEAD")
    bericht = tmp_path / "bericht.md"
    bericht.write_text("Rückverfolgung: test_probe.py::test_fair_summe | Fundstelle | \"Satz\"\n",
                       encoding="utf-8")
    roh_ordner = tmp_path / "roh"

    def lauf(adapter_text):
        adapter_dir = tmp_path / "adapter"
        adapter_dir.mkdir(exist_ok=True)
        (adapter_dir / "cli_adapter.py").write_text(adapter_text, encoding="utf-8")
        monkeypatch.setattr(gegenprobe_test, "SCRIPTS", adapter_dir)
        code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo),
                                     "--tests", "test_probe.py::test_fair_summe",
                                     "--bericht-file", str(bericht), "--anzahl", "1",
                                     "--roh-ordner", str(roh_ordner)])
        return code, capsys.readouterr().out

    code, out = lauf("import json\nprint(json.dumps({'meta': {'returncode': 0}, "
                     "'raw_output': 'Das kann ich leider nicht tun.'}))\n")
    assert code == 3, out
    assert "Modell lieferte keinen Code (Verweigerung/Text), Rohausgabe:" in out, out
    assert "Modell-Aufruf fehlgeschlagen" not in out.split("Hinweis:")[0], out
    assert str(roh_ordner) in out, out
    code, out = lauf("import sys\nsys.exit(1)\n")
    assert code == 3, out
    assert "Modell-Aufruf fehlgeschlagen (Exit" in out.split("Hinweis:")[0], out
    assert "Verweigerung" not in out.split("Hinweis:")[0], out


def test_ursache_trennt_syntaxfehler_von_verweigerung(tmp_path, capsys, monkeypatch):
    # Fehler (Audit R12 deepseek, gegenprobe_test.py:793): derselbe Zaehler `ohne_code` fuellte sich
    # auch bei Code mit Syntaxfehler; die Kopfzeile nannte dann "keinen Code (Verweigerung/Text)".
    # Grenze: faengt die getrennte Kopfzeile "Modell lieferte Code mit Syntaxfehler" gegen "kein
    # Code"; nicht gefangen: gemischte Faelle ueber die Zaehlung hinaus (beide Zahlen werden genannt).
    repo, basis = _basis_mit(tmp_path, {})
    (repo / "kern.py").write_text((repo / "kern.py").read_text(encoding="utf-8") + "\n# neu\n",
                                  encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "aendert quelle")
    kopf = _git(repo, "rev-parse", "HEAD")
    bericht = tmp_path / "bericht.md"
    bericht.write_text("Rückverfolgung: test_probe.py::test_fair_summe | Fundstelle | \"Satz\"\n",
                       encoding="utf-8")
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    (adapter_dir / "cli_adapter.py").write_text(
        "import json\nprint(json.dumps({'meta': {'returncode': 0}, "
        "'raw_output': '### DATEI: kern.py\\ndef kaputt(:\\n    pass\\n'}))\n", encoding="utf-8")
    monkeypatch.setattr(gegenprobe_test, "SCRIPTS", adapter_dir)
    code = gegenprobe_test.main(["--base", basis, "--head", kopf, "--repo", str(repo),
                                 "--tests", "test_probe.py::test_fair_summe",
                                 "--bericht-file", str(bericht), "--anzahl", "1"])
    out = capsys.readouterr().out
    assert code == 3, out
    kopfzeile = out.split("Hinweis:")[0]
    assert "Modell lieferte Code mit Syntaxfehler" in kopfzeile, out
    assert "keinen Code (Verweigerung/Text)" not in kopfzeile, out


def test_kopflose_einzeldatei_mit_syntaxfehler_zaehlt_als_syntaxfehler(tmp_path, monkeypatch):
    # Fehler (Audit R13 terra, gegenprobe_test.py:700): eine Antwort ohne `### DATEI:`-Kopf mit
    # Syntaxfehler wurde bei einer einzelnen Quelldatei auf Syntax geprueft und trotzdem als "kein
    # Code (Verweigerung/Text)" gezaehlt; die Meldungen widersprachen sich.
    # Grenze: faengt Syntaxfehler in kopfloser Einzeldatei-Antwort als `syntax`; faengt nicht
    # Mehrdatei-Antworten ohne Kopf (bleiben `ohne_code`, laut).
    repo, basis = _basis_mit(tmp_path, {"zwei.py": "y = 2\n"})
    _fake_adapter(tmp_path, monkeypatch, "def kaputt(:\n    pass\n")
    stand = {}
    erg = gegenprobe_test._erzeuge(repo, basis, ["kern.py"], ["Satz"], 1, "claude", "haiku",
                                   str(tmp_path), [], roh_ordner=tmp_path / "roh1", stand=stand)
    assert erg == [] and stand["syntax"] == 1 and stand["ohne_code"] == 0, stand
    stand = {}
    erg = gegenprobe_test._erzeuge(repo, basis, ["kern.py", "zwei.py"], ["Satz"], 1, "claude",
                                   "haiku", str(tmp_path), [], roh_ordner=tmp_path / "roh2",
                                   stand=stand)
    assert erg == [] and stand["syntax"] == 0 and stand["ohne_code"] == 1, stand


# ------------------------------------------------------------------ Audit Runde 8 (#3646)
def test_sammelfehler_auf_alternative_ist_nicht_gemessen(tmp_path, capsys, monkeypatch):
    # Fehler (Audit R8 terra): meldet pytest auf der Alternative einen Sammelfehler als Exit 2 mit
    # Fehlerzeile `ERROR <datei>` ohne ID, galten alle neuen Tests dieser Datei als rot -> Verdacht
    # statt Exit 3. Mit reinen `datei::test`-Argumenten endet echtes pytest bei einem Importfehler
    # zwar mit Exit 4 (schon verworfen); darum liefert der Test die Exit-2-Ausgabe auf der
    # Alternative nach (Werkzeug-Ausgabe von `pytest datei.py`, siehe Messlauf), alles andere echt.
    # Grenze: faengt Sammel-/Importfehler der Testdatei (Fehlerzeile ohne `::`); nicht Fixture-Fehler
    # zur Laufzeit (die sind je Test "error" mit ID und zaehlen als rot).
    repo, basis, kopf = _probe(tmp_path)
    echt = gegenprobe_test._pytest

    def pytest_mit_sammelfehler(baum, argumente, abwahl=None):
        if Path(baum).name == "alt1" and not abwahl and all("::" in a for a in argumente):
            return 2, set(), {"test_probe.py"}, ("ERROR test_probe.py\n!!! Interrupted: 1 error "
                                                 "during collection !!!\n1 error in 0.1s\n")
        return echt(baum, argumente, abwahl)

    monkeypatch.setattr(gegenprobe_test, "_pytest", pytest_mit_sammelfehler)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 3, out
    assert "VERDACHT" not in out and "Sammelfehler" in out and "nicht gemessen" in out, out


def test_leerer_korrektheitsfilter_ist_laut(tmp_path, capsys):
    # Fehler (Audit R8 deepseek): ohne vorhandene Tests der Quelle lief die Gegenprobe still ohne
    # Korrektheitsfilter; ein Verdacht trug keinen Hinweis (Fehlalarm-Quelle, Messakte PR #3543).
    # Grenze: faengt "keine vorhandenen Tests fuer die Quelle" (Meldung + Hinweis am Verdacht);
    # nicht gefangen: semantisch falsche Alternativen.
    repo, basis, kopf = _probe(tmp_path)
    code, out = _lauf(repo, basis, kopf, capsys, "--alternative", str(PROBE / "alt_b_tupel"))
    assert code == 2, out
    assert "Korrektheitsfilter leer: keine vorhandenen Tests für kern.py" in out, out
    assert "ohne Korrektheitsfilter" in out.splitlines()[0], out


def test_filter_ausschluss_nennt_tatsaechlich_ungepruefte_zahl(tmp_path):
    # Fehler (Audit R8 deepseek): die Zahl nannte alle Testdateien des conftest-Ordners, auch die,
    # die ohnehin ausgewaehlt sind (direkter Import).
    # Grenze: gezaehlt werden Testdateien im Ordner, die nicht anderweitig ausgewaehlt sind.
    conftest = ("import pytest\n\n\n@pytest.fixture(autouse=True)\ndef _abschirmung(monkeypatch):\n"
                "    import kern\n")
    texte = {"test_direkt.py": "import kern\n\n\ndef test_a():\n    assert kern\n",
             "test_b.py": "def test_b():\n    assert True\n",
             "test_c.py": "def test_c():\n    assert True\n"}
    repo, basis, kopf = _conftest_repo(tmp_path, conftest, texte)
    meldungen = []
    dateien, _ = gegenprobe_test._vorhandene_tests(repo, basis, kopf, ["kern.py"], meldungen)
    assert dateien == ["test_direkt.py"], dateien
    zeilen = [m for m in meldungen if m.startswith("Filter-Ausschluss:")]
    assert len(zeilen) == 1 and "2 Testdateien nicht geprüft" in zeilen[0], zeilen


def test_satz_zu_bei_doppelpunkten_in_parameter_id():
    # Audit R9: `::` innerhalb `[...]` trennt nicht (wie _kurzname in brief_preflight).
    voll = "tests/test_x.py::test_x[a::b]"
    saetze = {"test_x[a::b]": ("Bauplan E23", "Satz")}
    assert gegenprobe_test._satz_zu(saetze, voll, [voll]) == ("Bauplan E23", "Satz")
    # zwei Tests mit gleichem Kurznamen bleiben mehrdeutig
    assert gegenprobe_test._satz_zu(saetze, voll, [voll, "tests/test_y.py::test_x[a::b]"]) is None
