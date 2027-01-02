"""GL-17: Funktionen und echte Kleinlaeufe, nie die ganze Suite.

V1: Mehrere Prozess-Proben sind hier notwendig: xdist/ohne xdist/CI haben
verschiedene Import- und Hook-Wege. Test-Schutz 120 s (H6), kein Produktlimit.
V5: Auftrag begrenzt diese Welle auf -n 2; kein -n auto bei diesem Bau.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import zlib
from types import SimpleNamespace

import pytest

from scripts import pytest_lastriegel as r
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]

# Datei-Marke: die Pruefung `testgate_klassen.py schwer` verlangt sie fuer jede Datei, die Kindprozesse startet.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der echte Kleinlauf (xdist-Worker, Tor-Ereignis) ist nur mit einem pytest-Kindprozess beweisbar; die uebrigen Tests laufen ohne Kind",
    zustaendig="GL-17 #3458")


@pytest.fixture(autouse=True)
def modul_zurueckbauen(monkeypatch):
    # Riegel laedt eine eigene Instanz; die des Wurzel-conftest bleibt erhalten (H4).
    name = "startkoordination_riegel"
    if name in sys.modules:
        monkeypatch.setitem(sys.modules, name, sys.modules[name])
    else:
        monkeypatch.setitem(sys.modules, name, None)


def option(**werte):
    return SimpleNamespace(**dict(dict(numprocesses=None, tx=[], maxprocesses=None,
                                       collectonly=False, help=False, version=False), **werte))


@pytest.mark.parametrize("n,tx,erwartet", [(None, [], False), (0, [], False),
    (1, [], True), (2, [], True), ("auto", [], True), ("logical", [], True),
    (None, ["popen"], True)])
def test_erkennung(n, tx, erwartet):
    assert r.komplettlauf(option(numprocesses=n, tx=tx), {}) is erwartet


def test_dateischwelle_zaehlt_verschiedene_dateien():
    assert not r.komplettlauf(option(), {}, ["a.py"] * 21)
    assert not r.komplettlauf(option(), {}, range(20))
    assert r.komplettlauf(option(), {}, range(21))
    assert not r.komplettlauf(SimpleNamespace(), {})  # ohne xdist


@pytest.mark.parametrize("env", [{"GITHUB_ACTIONS": "true"}, {"PYTEST_XDIST_WORKER": "gw0"}])
def test_ci_und_worker_ohne_import_und_deckel(env, monkeypatch):
    def verboten():
        raise AssertionError("CI/Worker darf das Tor nicht importieren")
    monkeypatch.setattr(r, "koordination_laden", verboten)
    rie = r.Riegel(env)
    opt = option(numprocesses=8, tx=["6*popen"])
    r.deckeln(opt, rie.umgebung)
    rie.einlassen(opt)
    assert opt.maxprocesses is None and opt.tx == ["6*popen"] and rie.ticket is None


@pytest.mark.parametrize("flag", ["collectonly", "help", "version"])
def test_informative_aufrufe_frei(flag):
    assert not r.komplettlauf(option(numprocesses=2, **{flag: True}), {}, range(21))


@pytest.mark.parametrize("specs,erwartet,gekuerzt", [
    (["6*popen"], ["popen"] * 5, True),
    (["2*popen", "popen"], ["popen"] * 3, False),
    (["ssh=h"], ["ssh=h"], False),
    (["2*ssh=h", "6*popen//python=python"],
     ["2*ssh=h"] + ["popen//python=python"] * 5, True),
])
def test_tx_deckel(specs, erwartet, gekuerzt):
    assert r.tx_deckeln(specs) == (erwartet, gekuerzt)


@pytest.mark.parametrize("n", [1, 2, 8, "auto"])
def test_deckel_hook(n, capsys):
    opt = option(numprocesses=n)
    r.deckeln(opt, {})
    assert opt.maxprocesses == 5
    assert ("gedeckelt" in capsys.readouterr().err) == (n == 8)


def test_explizites_maximum_und_ohne_plugin():
    opt = option(tx=["6*popen"], maxprocesses=7)
    r.deckeln(opt, {})
    assert opt.maxprocesses == 7 and opt.tx == ["6*popen"]
    ohne = SimpleNamespace()
    r.deckeln(ohne, {})
    assert not hasattr(ohne, "maxprocesses")


def test_tx_hook():
    opt = option(tx=["6*popen"])
    r.deckeln(opt, {})
    assert opt.tx == ["popen"] * 5


def test_unlesbare_option_geht_laut_ans_tor(capsys):
    class Defekt:
        @property
        def numprocesses(self):
            raise RuntimeError("Option defekt")
    assert r.komplettlauf(Defekt(), {})
    assert "als Komplettlauf ans Tor" in capsys.readouterr().err


def log(verz):
    return [json.loads(z) for z in (verz / "ereignisse.jsonl").read_text().splitlines()]


def test_echtes_tor_schnappschuss_freigabe_und_doppel_gate(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    snapshot = {"KS_START_DIR": str(a)}
    rie = r.Riegel(snapshot, messer=lambda: 0.0)
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    monkeypatch.setenv("KS_START_DIR", str(b))
    rie.einlassen(option(numprocesses=1))  # configure: ein Worker, keine Dateiliste
    assert rie.ticket.nr is not None
    nr = rie.ticket.nr
    assert rie.koordination._nr_pfad(a, nr).exists()
    rie.einlassen(option(), range(21))  # collection darf nicht erneut anfragen
    assert len(log(a)) == 1 and log(a)[0]["quelle"] == "pytest_lokal"
    assert not b.exists()
    rie.freigeben()
    assert not rie.koordination._nr_pfad(a, nr).exists()
    assert log(a)[-1]["ereignis"] == "freigabe"
    assert not b.exists()
    # Gegenprobe: dieselbe echte Funktion ohne Snapshot sieht den Suite-Ausschalter.
    assert rie.koordination.anfragen("ci", "probe").nr is None
    assert log(b)[0]["grund"] == "aus"


def test_importfehler_ist_laut(monkeypatch, capsys):
    def defekt():
        raise ImportError("Probe")
    monkeypatch.setattr(r, "koordination_laden", defekt)
    rie = r.Riegel({})
    rie.einlassen(option(numprocesses=2))
    assert "NICHT gezaehlt" in capsys.readouterr().err


@pytest.mark.parametrize("stellen,abgewiesen", [((), True), (("build",), True),
    (("ci",), False), (("graph_pytest",), False), (("landen",), False)])
def test_poodle_halter_aus_schnappschuss(stellen, abgewiesen, monkeypatch):
    env = {"MUT_SOURCE_FILE": "None", "KS_START_DIR": "selbst-gesetzt"}
    rie = r.Riegel(env)
    gesehen = []

    def halter(*, umgebung):
        gesehen.append(umgebung)
        return stellen

    monkeypatch.setattr(rie.koordination, "vorfahr_halter_stellen", halter)
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    monkeypatch.setenv("KS_START_DIR", "falscher-ordner")
    text = rie.poodle_pruefen(option())
    assert bool(text) is abgewiesen
    assert gesehen == [env]
    if text:
        assert "poodle-Lauf ohne Einlass abgewiesen" in text and "mutations_start.py" in text


@pytest.mark.parametrize("env,opt", [({}, {}), ({"MUT_SOURCE_FILE": "m.py"}, {}),
    ({"MUT_SOURCE_FILE": "None", "GITHUB_ACTIONS": "true"}, {}),
    ({"MUT_SOURCE_FILE": "None", "PYTEST_XDIST_WORKER": "gw0"}, {}),
    *[({"MUT_SOURCE_FILE": "None"}, {flag: True}) for flag in ("help", "collectonly", "version")]])
def test_poodle_freie_wege(env, opt, monkeypatch):
    rie = r.Riegel(env)
    if rie.koordination:
        def verboten(**kw):
            pytest.fail("Freier Weg darf keine Halter abfragen")
        monkeypatch.setattr(rie.koordination, "vorfahr_halter_stellen", verboten)
    assert rie.poodle_pruefen(option(**opt)) is None


@pytest.mark.parametrize("fehler", ["aus", "import", "eltern"])
def test_poodle_fail_open_laut(fehler, monkeypatch, capsys):
    env = {"MUT_SOURCE_FILE": "None"}
    if fehler == "aus":
        env["KS_START_KOORDINATION"] = "aus"
    if fehler == "import":
        def kaputt():
            raise ImportError("Probe")
        monkeypatch.setattr(r, "koordination_laden", kaputt)
    rie = r.Riegel(env)
    if fehler == "eltern":
        def unlesbar(**kw):
            raise rie.koordination.psutil.AccessDenied()
        monkeypatch.setattr(rie.koordination, "vorfahr_halter_stellen", unlesbar)
    assert rie.poodle_pruefen(option()) is None
    assert "Clean-Run laeuft ohne Einlass" in capsys.readouterr().err


@pytest.mark.parametrize("halter", [False, True])
@pytest.mark.parametrize("echte_test_conftest", [False, True])
def test_poodle_echter_clean_run(tmp_path, halter, echte_test_conftest):
    import shutil

    tests = tmp_path / "tests"
    tests.mkdir()
    (tmp_path / "export").mkdir()
    # Gleiche Wurzel-Hooks; nur Importpfade fuer den Wegwerf-Ordner ergaenzen.
    (tmp_path / "conftest.py").write_text(
        f"import sys\nsys.path[:0] = {[str(ROOT), str(ROOT / 'scripts')]!r}\n"
        + (ROOT / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    if echte_test_conftest:
        for name in ("conftest.py", "_fenster_schutz.py", "_orca_sperre.py"):
            shutil.copy2(ROOT / "tests" / name, tests / name)
    (tests / "test_mini.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    env = dict(os.environ, KS_START_DIR=str(tmp_path / "tor"), MUT_SOURCE_FILE="None",
               KS_TOR_TEXTFILE_DIR=str(tmp_path / "export"))
    for k in ("KS_START_KOORDINATION", "KS_START_VORRANG", "PYTEST_XDIST_WORKER", "GITHUB_ACTIONS"):
        env.pop(k, None)
    befehl = [sys.executable, "-m", "pytest", "-q", "tests/test_mini.py"]
    if halter:
        code = (f"import sys, subprocess\nsys.path.insert(0, {str(ROOT)!r})\n"
                "from scripts import startkoordination as sk\n"
                "from scripts.start_hilfe import verborgen_kwargs\n"
                "with sk.einlass('ci', 'probe', messer=lambda: 0.0, kind_von=('ci',)):\n"
                f"    cp = subprocess.run({befehl!r}, stdin=subprocess.DEVNULL, timeout=110, **verborgen_kwargs())\n"
                "raise SystemExit(cp.returncode)\n")
        befehl = [sys.executable, "-c", code]
    cp = subprocess.run(befehl, cwd=tmp_path, env=env, stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=120, **verborgen_kwargs())
    assert cp.returncode == (0 if halter else 3), cp.stdout + cp.stderr
    if halter:
        assert "1 passed" in cp.stdout
    else:
        assert "poodle-Lauf ohne Einlass abgewiesen" in cp.stderr


@pytest.mark.schwer(
    warum_nicht_leichter="xdist-Worker-Import, Hook-Reihenfolge und echtes Tor erfordern pytest-Kindprozesse",
    zustaendig="GL-17 #3458")
@pytest.mark.parametrize("modus", ["xdist", "tx", "ohne", "ci"])
def test_echter_kleinlauf(tmp_path, modus):
    env = dict(os.environ)
    for k in ("KS_START_KOORDINATION", "KS_START_VORRANG", "PYTEST_XDIST_WORKER",
              "PYTEST_XDIST_WORKER_COUNT", "GITHUB_ACTIONS"):
        env.pop(k, None)
    verz = tmp_path / "tor"
    env["KS_START_DIR"] = str(verz)
    env["KS_TOR_TEXTFILE_DIR"] = str(tmp_path / "export")
    # Echt geladene Wurzel-Hooks; nur CPU-Systemgrenze ersetzt, damit keine Host-Last wartet.
    text = (ROOT / "conftest.py").read_text(encoding="utf-8")
    (tmp_path / "conftest.py").write_text(
        f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n" + text
        + "\nif _riegel.koordination is not None:\n    _riegel.messer = lambda: 0.0\n"
        + "def pytest_sessionstart(session):\n"
        + "    from pathlib import Path\n"
        + "    Path('option-' + __import__('os').environ.get('PYTEST_XDIST_WORKER', 'main'))"
        + ".write_text(str(getattr(session.config.option, 'maxprocesses', None)))\n"
        + "def pytest_collection_finish(session):\n"
        + "    from pathlib import Path\n"
        + "    if _riegel.verz is not None:\n"
        + "        p = _riegel.verz / 'pytest_laeufe.jsonl'\n"
        + "        if p.exists():\n"
        + "            Path('sammlung.jsonl').write_bytes(p.read_bytes())\n",
        encoding="utf-8")
    (tmp_path / "test_klein.py").write_text("def test_klein():\n    assert 1 + 1 == 2\n", encoding="utf-8")
    args = ["-n", "2"] if modus != "ohne" else ["-p", "no:xdist"]
    if modus == "tx":
        args = ["--tx", "6*popen", "--dist=load"]  # Hook begrenzt auf 5, nur eine Mini-Datei.
    if modus == "ci":
        env["GITHUB_ACTIONS"] = "true"
    ergebnis = subprocess.run([sys.executable, "-m", "pytest", "-q", "test_klein.py", *args],
        cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, timeout=120, **verborgen_kwargs())
    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert "1 passed" in ergebnis.stdout
    assert (tmp_path / "option-main").read_text() == ("5" if modus in ("xdist", "tx") else "None")
    if modus in ("xdist", "tx"):
        einlass = [e for e in log(verz) if e.get("quelle") == "pytest_lokal"]
        assert len(einlass) == 1
        assert not list(verz.glob("nr_*.json"))
        assert log(verz)[-1]["ereignis"] == "freigabe"
        assert len(list(tmp_path.glob("option-gw*"))) == (5 if modus == "tx" else 2)
    else:
        if modus == "ohne":
            # GL-43 R6: echte Sammlung und Fortbestand nach sessionfinish.
            daten = (tmp_path / "sammlung.jsonl").read_bytes()
            assert (verz / "pytest_laeufe.jsonl").read_bytes() == daten
            zeilen = [json.loads(z) for z in daten.splitlines()]
            assert len(zeilen) == 1 and zeilen[0]["dateien"] == 1
            pruefe_laufzeile(zeilen[0])
        else:
            assert not verz.exists()
        assert "[lastriegel]" not in ergebnis.stderr


# GL-43 R1-R9: naechster Bestandstest test_dateischwelle_zaehlt_verschiedene_dateien
# prueft die Entscheidung, nicht den append-only Messbeleg des regulaeren Kleinlaufs.
def laufzeilen(tmp_path):
    return [json.loads(z) for z in (tmp_path / "pytest_laeufe.jsonl").read_text().splitlines()]


def pruefe_laufzeile(zeile):
    assert set(zeile) == {"pid", "start", "dateien", "crc"}
    assert all(type(v) in (int, float) for v in zeile.values())
    assert zeile["crc"] == zlib.crc32(
        f"{zeile['pid']}:{zeile['start']!r}:{zeile['dateien']}".encode("ascii"))


def test_laufzeile_kleinlauf(tmp_path):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)}, messer=lambda: 0)
    rie.einlassen(option(), ("a.py", "b.py", "a.py"))
    zeilen = laufzeilen(tmp_path)
    assert len(zeilen) == 1 and zeilen[0]["dateien"] == 2
    assert zeilen[0]["pid"] == os.getpid()
    assert zeilen[0]["start"] == rie.koordination.psutil.Process().create_time()
    pruefe_laufzeile(zeilen[0])
    assert rie.ticket is None


def test_laufzeile_generator_einmal_gelesen(tmp_path):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    rie.einlassen(option(), (f"{i}.py" for i in range(3)))
    assert laufzeilen(tmp_path)[0]["dateien"] == 3


def test_laufzeile_komplettlauf_keine_zeile(tmp_path):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)}, messer=lambda: 0)
    try:
        rie.einlassen(option(), (f"{i}.py" for i in range(21)))
        assert rie.ticket is not None and rie.ticket.nr is not None
        assert not (tmp_path / "pytest_laeufe.jsonl").exists()
    finally:
        rie.freigeben()


def test_laufzeile_freigeben_loescht_nichts(tmp_path):
    pfad = tmp_path / "pytest_laeufe.jsonl"
    fremd = b'{"fremd":1}\n{"fremd":2}\n'
    pfad.write_bytes(fremd)
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    rie.einlassen(option(), ("a.py",))
    vorher = pfad.read_bytes()
    assert len(vorher.splitlines()) == 3 and vorher.startswith(fremd)
    assert json.loads(vorher.splitlines()[-1])["pid"] == os.getpid()
    rie.freigeben()
    assert pfad.read_bytes() == vorher


def test_laufzeile_haengt_nur_an(tmp_path):
    pfad = tmp_path / "pytest_laeufe.jsonl"
    fremd = b'{"pid":1}\n{"pid":2}\n'
    pfad.write_bytes(fremd)
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    rie.einlassen(option(), ("a.py",))
    nachher = pfad.read_bytes()
    assert nachher[:len(fremd)] == fremd
    assert len(nachher[len(fremd):].splitlines()) == 1
    pruefe_laufzeile(json.loads(nachher[len(fremd):]))


def test_laufzeile_einmal_je_prozess(tmp_path):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    for _ in range(2):
        rie.einlassen(option(), ("a.py",))
    assert len(laufzeilen(tmp_path)) == 1


def test_laufzeile_schreibfehler_laut(tmp_path, capsys):
    (tmp_path / "pytest_laeufe.jsonl").mkdir()
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    rie.einlassen(option(), ("a.py",))
    assert "[lastriegel]" in capsys.readouterr().err
    assert rie.ticket is None


def test_laufzeile_frei_und_xdist(tmp_path):
    for i, env in enumerate(({"GITHUB_ACTIONS": "true"}, {},
                             {"PYTEST_XDIST_WORKER": "gw0"})):
        ort = tmp_path / str(i)
        rie = r.Riegel(dict(env, KS_START_DIR=str(ort)), messer=lambda: 0)
        try:
            if env:
                rie.einlassen(option(), ("a.py",))
            else:
                rie.einlassen(option(numprocesses=1))
            assert not (ort / "pytest_laeufe.jsonl").exists()
        finally:
            rie.freigeben()


@pytest.mark.parametrize("wert", ["aus", " Aus "])
def test_laufzeile_nicht_bei_koordination_aus(tmp_path, wert):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path), "KS_START_KOORDINATION": wert})
    rie.einlassen(option(), ("a.py",))
    assert not (tmp_path / "pytest_laeufe.jsonl").exists()


def test_laufzeile_nicht_bei_tor_modul_fehlt(tmp_path, monkeypatch, capsys):
    def kaputt():
        raise ImportError("Probe")
    monkeypatch.setattr(r, "koordination_laden", kaputt)
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)})
    assert rie.importfehler
    rie.einlassen(option(), ("a.py",))
    assert not (tmp_path / "pytest_laeufe.jsonl").exists()
    assert "[lastriegel]" in capsys.readouterr().err


def test_laufzeile_nicht_bei_bestehendem_ticket(tmp_path):
    rie = r.Riegel({"KS_START_DIR": str(tmp_path)}, messer=lambda: 0)
    try:
        rie.einlassen(option(numprocesses=1))
        assert rie.ticket is not None and rie.ticket.nr is not None
        rie.einlassen(option(), ("a.py",))
        assert not (tmp_path / "pytest_laeufe.jsonl").exists()
    finally:
        rie.freigeben()
