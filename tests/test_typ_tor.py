"""Typ-Tor: Fremdprozesse werden nur an der Start-Grenze ersetzt.

Gefangener Fehler: mypy fehlt oder stuerzt ab, aber das Tor meldet gruen.
Naechster vorhandener Test: test_vortest_hook prueft nur den bisherigen Kleber.
V5: Lastprobe erfolgt beim Landen durch den Router; hier nur kleine Unit-Tests.
"""
import importlib
from pathlib import Path
import re
import subprocess

import pytest
import yaml


@pytest.mark.parametrize("nachzug", [None, "1", "alles"])
def test_mypy_absturz_ist_rot(monkeypatch, capsys, tmp_path, nachzug):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    liste.write_text("Altfehler\n", encoding="utf-8")
    vorher = liste.read_bytes()
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    if nachzug is None:
        monkeypatch.delenv("KS_TYP_NACHZIEHEN", raising=False)
    else:
        monkeypatch.setenv("KS_TYP_NACHZIEHEN", nachzug)
    for fehler in (1, 2, FileNotFoundError("mypy fehlt"), subprocess.TimeoutExpired("mypy", 60)):
        aufrufe = []

        def run(argv, **kwargs):
            aufrufe.append((argv, kwargs))
            if len(aufrufe) > 1:
                # Ein unzulaessig erreichter Vergleich kann trotz Werkzeugausfall gruen sein.
                return subprocess.CompletedProcess(argv, 0, "", "")
            if isinstance(fehler, Exception):
                raise fehler
            return subprocess.CompletedProcess(argv, fehler, "", "kaputt")

        monkeypatch.setattr(tor.subprocess, "run", run)
        assert tor.main() != 0
        assert len(aufrufe) == 1  # Ein Absturz darf nie zum Filter gelangen.
        argv, kw = aufrufe[0]
        # Audit-Nachzug: nur die fachlich benoetigte Import-Grenze festlegen.
        assert "--follow-imports=silent" in argv
        assert argv[-2:] == ["gegencheck.py", "ticket_sitzung.py"]
        assert kw["cwd"] == tor.WURZEL / "scripts"
        # V7/H6: Auftrag verbietet eine Stoppuhr; Start ist hier ohnehin ersetzt.
        assert "timeout" not in kw
        assert liste.read_bytes() == vorher
        assert "Typpruefung" in capsys.readouterr().err


@pytest.mark.parametrize("mypy_exit", [0, 1])
@pytest.mark.parametrize("filter_exit", [0, 1, 100, 2, "fehlt"])
@pytest.mark.parametrize("leere_liste", [False, True])
def test_ergebnis_des_altfehler_vergleichs_wird_durchgereicht(monkeypatch, capsys, tmp_path, mypy_exit, filter_exit, leere_liste):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    liste.write_text("" if leere_liste else "gegencheck.py:0: error: alter Fehler  [operator]\n", encoding="utf-8")
    monkeypatch.delenv("KS_TYP_NACHZIEHEN", raising=False)
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        if len(aufrufe) == 1:
            ausgabe = "Found 1 error in 1 file (checked 2 source files)\n" if mypy_exit else "Success: no issues found in 2 source files\n"
            return subprocess.CompletedProcess(argv, mypy_exit, ausgabe, "")
        if filter_exit == "fehlt":
            raise FileNotFoundError("mypy-baseline fehlt")
        meldung = "  new: 1\n  fixed: 0\n" if leere_liste and mypy_exit else "  new: 0\n  fixed: 1\n"
        return subprocess.CompletedProcess(argv, filter_exit, meldung, "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    ergebnis = tor.main()
    assert ergebnis == (2 if filter_exit == "fehlt" else filter_exit)
    assert len(aufrufe) == 2
    argv, kw = aufrufe[1]
    assert "filter" in argv
    assert str(tor.WURZEL / "config" / "typ_altfehler.txt") in argv
    assert ("Found 1 error" if mypy_exit else "Success:") in kw["input"]
    aus = capsys.readouterr()
    if filter_exit != 0:
        assert "Typpruefung" in aus.err
        if filter_exit == 1:
            assert ("KS_TYP_NACHZIEHEN=1" in aus.err) == (not leere_liste or not mypy_exit)


@pytest.mark.parametrize("modus", ["1", "alles"])
@pytest.mark.parametrize("zusaetzlich", [True, False])
def test_nachzug_nimmt_keine_neuen_fehler_auf(monkeypatch, tmp_path, capsys, modus, zusaetzlich):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    monkeypatch.setenv("KS_TYP_NACHZIEHEN", modus)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    alt = 'gegencheck.py:0: error: alter Fehler  [operator]\n'
    neuer = 'gegencheck.py:0: error: neuer Fehler  [operator]\n'
    liste.write_text(alt + alt, encoding="utf-8")
    vorher = liste.read_bytes()
    # Auch mehrfach vorhandene Meldungen muessen als einzelne Vorkommen zaehlen.
    kandidat = alt + alt + neuer if zusaetzlich else alt

    def run(argv, **kwargs):
        if "mypy" in argv:
            return subprocess.CompletedProcess(argv, 1, "Found 1 error in 1 file (checked 2 source files)\n", "")
        ziel = Path(argv[argv.index("--baseline-path") + 1])
        assert ziel != liste
        assert liste.read_bytes() == vorher
        ziel.write_text(kandidat, encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    ergebnis = tor.main()
    aus = capsys.readouterr()
    if zusaetzlich and modus == "1":
        assert ergebnis != 0
        assert liste.read_bytes() == vorher
        assert neuer.strip() in aus.err
    else:
        assert ergebnis == 0
        assert liste.read_text(encoding="utf-8") == kandidat
        assert list(liste.parent.iterdir()) == [liste]
        assert "Liste nachgezogen" in aus.out
        assert 'pre-commit zeigt hier "Failed"' in aus.out
        assert "ohne Variable erneut laufen lassen" in aus.out
        if zusaetzlich:
            assert neuer.strip() in aus.err


@pytest.mark.parametrize("fehler", [1, 2, 100, "fehlt"])
def test_nachzug_werkzeugfehler_laesst_liste_unberuehrt(monkeypatch, tmp_path, fehler):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    monkeypatch.setenv("KS_TYP_NACHZIEHEN", "1")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    liste.write_text("gegencheck.py:0: error: alter Fehler  [operator]\n", encoding="utf-8")
    vorher = liste.read_bytes()

    def run(argv, **kwargs):
        if "mypy" in argv:
            return subprocess.CompletedProcess(argv, 1, "Found 1 error in 1 file\n", "")
        if fehler == "fehlt":
            raise FileNotFoundError("mypy-baseline fehlt")
        return subprocess.CompletedProcess(argv, fehler, "", "kaputt")

    monkeypatch.setattr(tor.subprocess, "run", run)
    assert tor.main() != 0
    assert liste.read_bytes() == vorher


def test_fehlende_liste_ist_werkzeugfehler(monkeypatch, tmp_path):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    monkeypatch.delenv("KS_TYP_NACHZIEHEN", raising=False)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, 1, "Found 1 error in 1 file\n", "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    assert tor.main() == 2
    assert len(aufrufe) == 1


@pytest.mark.parametrize("modus", ["", "0", "ja", "ALL", "2"])
def test_unbekannter_nachzug_ist_aufruffehler(monkeypatch, modus):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setenv("KS_TYP_NACHZIEHEN", modus)
    assert tor.main() == 2


@pytest.mark.parametrize("modus", ["1", "alles"])
@pytest.mark.parametrize("ci", ["CI", "GITHUB_ACTIONS"])
def test_nachzug_im_ci_ist_verboten(monkeypatch, modus, ci):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setenv("KS_TYP_NACHZIEHEN", modus)
    monkeypatch.setenv(ci, "true")
    assert tor.main() == 2


@pytest.mark.parametrize("neue", [0, 1])
def test_rote_meldung_empfiehlt_nachzug_nur_bei_behobenem(monkeypatch, capsys, neue):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.delenv("KS_TYP_NACHZIEHEN", raising=False)

    def run(argv, **kwargs):
        if "mypy" in argv:
            return subprocess.CompletedProcess(argv, 1, "Found 1 error in 1 file\n", "")
        return subprocess.CompletedProcess(argv, 1, f"  new: {neue}\n  fixed: 1\n", "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    assert tor.main() == 1
    assert ("KS_TYP_NACHZIEHEN=1" in capsys.readouterr().err) == (neue == 0)


def test_nachzug_ignoriert_leerzeilen(monkeypatch, tmp_path):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    monkeypatch.setenv("KS_TYP_NACHZIEHEN", "1")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    liste.write_text("gegencheck.py:1: error: alter Fehler  [operator]\n", encoding="utf-8")

    def run(argv, **kwargs):
        if "mypy" in argv:
            return subprocess.CompletedProcess(argv, 0, "Success: no issues found in 2 source files\n", "")
        assert "sync" in argv
        ziel = Path(argv[argv.index("--baseline-path") + 1])
        ziel.write_text("\n", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    assert tor.main() == 0
    assert not liste.read_text(encoding="utf-8").strip()


def test_mypy_laeuft_ohne_farben(monkeypatch, tmp_path):
    tor = importlib.import_module("scripts.typ_tor")
    monkeypatch.setattr(tor, "WURZEL", tmp_path)
    monkeypatch.delenv("KS_TYP_NACHZIEHEN", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    liste = tmp_path / "config" / "typ_altfehler.txt"
    liste.parent.mkdir()
    liste.write_text("", encoding="utf-8")
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append(argv)
        if "mypy" in argv:
            schluss = "Success: no issues found in 2 source files"
            if "--no-color-output" not in argv:
                schluss = "\x1b[32m" + schluss + "\x1b[0m"
            return subprocess.CompletedProcess(argv, 0, schluss + "\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(tor.subprocess, "run", run)
    assert tor.main() == 0
    assert len(aufrufe) == 2
    assert "--no-color-output" in aufrufe[0]


def test_hook_laeuft_nur_fuer_die_kernskripte():
    wurzel = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((wurzel / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [(repo, hook) for repo in config["repos"] for hook in repo["hooks"] if hook["id"] == "typ-tor"]
    assert len(hooks) == 1, "Der Typ-Hook fehlt oder ist doppelt"
    repo, hook = hooks[0]
    assert repo["repo"] == "local"
    assert hook["language"] == "python"
    assert (wurzel / "scripts" / "typ_tor.py").is_file()
    # Eine leere Liste ist gueltig, sobald alle Altfehler behoben sind.
    assert (wurzel / "config" / "typ_altfehler.txt").is_file()
    assert hook["stages"] == ["manual"]
    assert hook["pass_filenames"] is False
    assert not hook.get("always_run", False)
    # Audit-Nachzug: feste Versionen, aber keine unveraenderliche Paketmenge.
    pins = hook["additional_dependencies"]
    assert all(re.fullmatch(r"[\w-]+==[\d.]+", pin) for pin in pins)
    assert {"mypy", "mypy-baseline"} <= {pin.split("==")[0] for pin in pins}
    for pfad in ("scripts/gegencheck.py", "scripts/ticket_sitzung.py", "scripts/typ_tor.py", "config/typ_altfehler.txt", ".pre-commit-config.yaml", "scripts/start_hilfe.py"):
        assert re.search(hook["files"], pfad), pfad
    for pfad in ("scripts/build.py", "tests/test_typ_tor.py", "x/scripts/gegencheck.py", "scripts/gegencheck.py.bak", "config/typ_altfehler.txt.bak"):
        assert not re.search(hook["files"], pfad), pfad
