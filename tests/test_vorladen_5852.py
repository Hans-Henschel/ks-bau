"""Import-Waechter fuer SYS-FIXDIENST-01 (#5852).

Faengt Erstimporte unter beiden Namen, nicht Laufzeit-Aufrufe oder eigene
spec_from_file_location-Kopien. V1/V2: ein frischer Prozess ist hier das
Pruefobjekt; die gemeinsame Bestandsprobe laeuft einmal je Testsitzung.
V5: Auftrag verlangt ausdruecklich sequenzielle Laeufe, keine Lastprobe.
H6: kein Stoppuhr-Abbruch: Import-Fortschritt ist das Lebenszeichen.
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import signal
from pathlib import Path
import subprocess
import sys
import time
import threading
import traceback
import warnings

import pytest

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Erstimporte und der echte conftest-Start brauchen frische Kindprozesse ohne Modulcache",
    zustaendig="#5852",
)

# Unabhaengig von der Vorladeliste: diese nackten Namen haben echte Konsumenten.
BENCH_NACKT = ("bench.pruefreihe2.pruefgut_bau", "bench.gobias.gobias_messung")

# Keine allgemeinen Importfehler ausnehmen: nur diese nicht eigenstaendig
# ladbaren Vorlagen/Adapter, mit dem heute belegten Grund.
LADE_AUSNAHMEN = {
    "tier1_smoke_template": "Vorlage: benoetigt das Platzhalter-Modul scripts.MODUL",
    "scripts.tier1_smoke_template": "Vorlage: benoetigt das Platzhalter-Modul scripts.MODUL",
    "scripts.hooks.absender_marke_adapter": "Hook-Adapter: absender_marke liegt nur im Hook-Skriptpfad",
}


def _waechter(zusatz=None):
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT), str(ROOT / "scripts")]
    from _vorladen import MODULE, vorladen

    def zustand():
        logger = logging.getLogger()
        return {
            "stroeme": [(s, s.encoding, s.errors) for s in (sys.stdout, sys.stderr)],
            "warnfilter": list(warnings.filters),
            "signale": {s: signal.getsignal(s) for s in signal.valid_signals()},
            "logger": (logger.level, list(logger.handlers), list(logger.filters), logger.disabled),
            "faeden": set(threading.enumerate()),
        }

    for strom in (sys.stdout, sys.stderr):
        strom.reconfigure(errors="replace")
    prozess_vorher = zustand()
    vorher = (dict(os.environ), os.getcwd(), list(sys.path))
    beginn = time.perf_counter()
    diagnosezeilen = vorladen()
    dauer = time.perf_counter() - beginn
    prozess_nachher = zustand()
    nebenwirkungen = [k for k in prozess_vorher if prozess_vorher[k] != prozess_nachher[k]]
    # Auch ein Import, der erst Zustand veraendert und dann scheitert, muss
    # denselben Rueckbau durchlaufen. Kein weiterer Kindprozess dafuer.
    import _vorladen
    echtes_laden, module = _vorladen.importlib.import_module, _vorladen.MODULE

    def ladeausfall(name):
        if name == "vorlade_nebenwirkung_5852":
            sys.stdout.reconfigure(encoding="utf-8", errors="strict")
            sys.stderr.reconfigure(encoding="utf-8", errors="strict")
            warnings.simplefilter("ignore", ResourceWarning)
            raise ValueError("absichtlicher Ladeausfall")
        return echtes_laden(name)

    try:
        _vorladen.MODULE = ("vorlade_nebenwirkung_5852",)
        _vorladen.importlib.import_module = ladeausfall
        for strom in (sys.stdout, sys.stderr):
            strom.reconfigure(errors="replace")
        fehler_vorher = zustand()
        ausfaelle = vorladen()
        assert len(ausfaelle) == 1 and "absichtlicher Ladeausfall" in ausfaelle[0], ausfaelle
        fehler_nachher = zustand()
        nebenwirkungen.extend("Ladeausfall." + k for k in fehler_vorher
                              if fehler_vorher[k] != fehler_nachher[k])
    finally:
        _vorladen.importlib.import_module, _vorladen.MODULE = echtes_laden, module

    # Nur die Merker lesen: ein pruefender Methodenaufruf wuerde die Luecke heilen.
    kern = sys.modules["scripts.bench.pruefreihe2.pruefgut_kern"]
    vergleich = sys.modules["scripts.bench.qwen_1292.gegenueberstellung"]
    kopien = {
        "pruefgut_kern.P._GM": "m" in kern.P._GM,
        "gegenueberstellung.gm._PR2_PG": "m" in vergleich.gm._PR2_PG,
    }
    if kopien["pruefgut_kern.P._GM"]:
        kopien["P._GM.m._PR2_PG"] = "m" in kern.P._GM["m"]._PR2_PG
    if kopien["gegenueberstellung.gm._PR2_PG"]:
        kopien["gm._PR2_PG.m._GM"] = "m" in vergleich.gm._PR2_PG["m"]._GM
    nachher = dict(os.environ)
    geaendert = {n for n in vorher[0].keys() | nachher.keys()
                 if vorher[0].get(n) != nachher.get(n)}
    assert geaendert <= {"PYTHONIOENCODING"}, geaendert
    assert vorher[1:] == (os.getcwd(), list(sys.path)), "Vorladen veraendert cwd/sys.path"
    wurzeln = [importlib.import_module(n) for n in ("wurzeln", "scripts.wurzeln")]
    befunde = [{"modul": "Vorladen", "datei": "Import", "zeile": 0, "abfrage": zeile}
               for zeile in diagnosezeilen]
    # Transitive Imports koennen einen gestrichenen Eintrag bereits geladen haben.
    # Auch dann muss der geforderte Listeneintrag als fehlend gemeldet werden.
    befunde.extend({"modul": name, "datei": "_vorladen.MODULE", "zeile": 0,
                    "abfrage": "Vorlade-Eintrag fehlt"}
                   for name in BENCH_NACKT if name not in MODULE)
    # #5852, Lauf 52366406560 Teil 7: runner_namen liest beim Erstimport
    # config/rechner.json. Nur diese Datei pruefen, kein allgemeines Dateitor.
    rechner_nachimporte = []
    rechner_datei = (ROOT / "config" / "rechner.json").resolve()
    read_text = Path.read_text

    def rechner_lesen(pfad, *args, **kwargs):
        if pfad.resolve() == rechner_datei:
            rechner_nachimporte.append("Erneutes Lesen: " + runner_name)
        return read_text(pfad, *args, **kwargs)

    try:
        Path.read_text = rechner_lesen
        for runner_name in ("runner_namen", "scripts.runner_namen"):
            if runner_name not in MODULE:
                rechner_nachimporte.append("Vorlade-Eintrag fehlt: " + runner_name)
            importlib.import_module(runner_name)
    finally:
        Path.read_text = read_text
    aktuell = ""

    class Abfrage(BaseException):
        pass

    def melden(abfrage):
        frames = traceback.extract_stack()[:-1]
        eigene = [f for f in frames if f.name == "<module>"
                   and Path(f.filename).resolve() != Path(__file__).resolve()
                   and "importlib" not in f.filename]
        ort = eigene[-1] if eigene else frames[-1]
        befunde.append({"modul": aktuell, "datei": ort.filename,
                        "zeile": ort.lineno, "abfrage": abfrage})
        raise Abfrage()

    original = subprocess.Popen.__init__

    def popen(self, args, *a, **k):
        melden("Popen: " + str(args))

    originale = []
    subprocess.Popen.__init__ = popen
    for w in wurzeln:
        for name in ("systemorte", "papier_basis", "arbeitsbaum", "hauptordner_ort"):
            originale.append((w, name, getattr(w, name)))

            def ort(*a, _name=name, **k):
                melden(_name)

            setattr(w, name, ort)
    namen = []
    # Nur Skript-Einstiege plus Bench/Hooks: andere Unterordner enthalten
    # Einmal-Analysen (po_auszaehlung), die beim Import fremde Daten schreiben.
    dateien = (sorted((ROOT / "scripts").glob("*.py"))
               + sorted((ROOT / "scripts" / "bench").rglob("*.py"))
               + sorted((ROOT / "scripts" / "hooks").rglob("*.py")))
    for datei in (dateien if zusatz is None else []):
        teile = list(datei.relative_to(ROOT / "scripts").with_suffix("").parts)
        if teile[-1] == "__init__":
            teile.pop()
        if teile and all(t.isidentifier() for t in teile):
            name = ".".join(teile)
            if datei.parent == ROOT / "scripts":
                namen.extend((name, "scripts." + name))
            else:
                namen.append("scripts." + name)
                if name in BENCH_NACKT:
                    # Unabhaengig von MODULE: gestrichene Eintraege muessen rot werden.
                    # Nur diese beiden Bench-Module haben nackte Konsumenten.
                    namen.append(name)
    if zusatz is not None:
        datei = Path(zusatz)
        sys.path.insert(0, str(datei.parent))
        import scripts
        scripts.__path__ = [*scripts.__path__, str(datei.parent)]
        namen.extend((datei.stem, "scripts." + datei.stem))
    try:
        for aktuell in dict.fromkeys(namen):
            print("IMPORT " + aktuell, file=sys.stderr, flush=True)
            try:
                importlib.import_module(aktuell)
            except Abfrage:
                pass
            except (Exception, SystemExit) as exc:
                if aktuell not in LADE_AUSNAHMEN:
                    befunde.append({"modul": aktuell, "datei": "Import",
                                    "zeile": 0, "abfrage": type(exc).__name__ + ": " + str(exc)})
    finally:
        subprocess.Popen.__init__ = original
        for w, name, funktion in originale:
            setattr(w, name, funktion)
    return {"befunde": befunde, "vorladen_s": dauer,
            "nebenwirkungen": nebenwirkungen, "kopien": kopien,
            "rechner_nachimporte": rechner_nachimporte}


def _kind(zusatz=None, *, voll=False):
    # Ohne Timeout: der Auftrag verlangt Lebenszeichen statt stiller Limits.
    args = [sys.executable, str(Path(__file__).resolve()), "--waechter"]
    if zusatz is not None:
        args.append(str(zusatz))
    beginn = time.perf_counter()
    lauf = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8",
                          **verborgen_kwargs())
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    daten = json.loads(lauf.stdout.split("KS_WAECHTER_JSON=", 1)[1])
    print(f"Waechter-Kindprozess: {time.perf_counter() - beginn:.3f}s; "
          f"vorladen(): {daten['vorladen_s']:.3f}s")
    return daten if voll else daten["befunde"]


@pytest.fixture(scope="session")
def bestandsprobe():
    return _kind(voll=True)


def test_kein_modul_fragt_nach_dem_vorladen_git_oder_orte_ab(bestandsprobe):
    assert bestandsprobe["befunde"] == [], json.dumps(bestandsprobe, indent=2, ensure_ascii=False)


def test_runner_namen_nach_vorladen_liest_keine_rechnerdatei(bestandsprobe):
    assert bestandsprobe["rechner_nachimporte"] == []


def test_vorladen_hinterlaesst_keine_nebenwirkung(bestandsprobe):
    assert bestandsprobe["nebenwirkungen"] == []


def test_nackte_kopien_sind_vorbereitet(bestandsprobe):
    assert bestandsprobe["kopien"] == {
        "pruefgut_kern.P._GM": True,
        "gegenueberstellung.gm._PR2_PG": True,
        "P._GM.m._PR2_PG": True,
        "gm._PR2_PG.m._GM": True,
    }


@pytest.mark.parametrize("abfrage", [
    "import subprocess; subprocess.run(['git', '--version'])",
    "from scripts.wurzeln import systemorte; systemorte()",
])
def test_waechter_meldet_ein_neues_modul(tmp_path, abfrage):
    datei = tmp_path / "vorlade_probe_5852.py"
    datei.write_text(abfrage + "\n", encoding="utf-8")
    befunde = _kind(datei)
    for name in (datei.stem, "scripts." + datei.stem):
        treffer = [b for b in befunde if b["modul"] == name]
        assert treffer, befunde
        assert Path(treffer[0]["datei"]) == datei
        assert treffer[0]["zeile"] == 1
        assert ("Popen:" if "subprocess" in abfrage else "systemorte") in treffer[0]["abfrage"]


def test_conftest_laedt_im_repo_vor():
    # V1: Nur ein frischer Interpreter kann den echten Erstimport belegen.
    code = """
import runpy
import sys
from pathlib import Path
root = Path.cwd()
assert (root / 'scripts/wurzeln.py').is_file()
assert 'scripts.set_schalter' not in sys.modules
assert 'gate_vorflug' not in sys.modules
runpy.run_path(str(root / 'tests/conftest.py'))
assert 'scripts.set_schalter' in sys.modules, 'conftest hat scripts.set_schalter nicht vorgeladen'
assert 'gate_vorflug' in sys.modules, 'conftest hat gate_vorflug nicht vorgeladen'
"""
    beginn = time.perf_counter()
    lauf = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8", **verborgen_kwargs())
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    print(f"Echter conftest-Kindprozess: {time.perf_counter() - beginn:.3f}s")


def _ausgabelauf(testordner, startordner, probe_text, conftest_text, *,
                 fehlendes_modul="vorlade_absichtlich_fehlend_5852"):
    """Startet einen pytest-Kindlauf ueber `testordner/test_vorlade_ausgabe.py`.

    `startordner` ist das cwd des Kindes; `conftest_text` steht in `testordner`.
    `_vorladen` kommt ueber den festen Pfad `ROOT / 'tests'`, damit der Start
    aus einem fremden Ordner denselben Modulzustand trifft. `fehlendes_modul`
    None laesst die Vorladeliste unveraendert.
    """
    testordner, startordner = Path(testordner), Path(startordner)
    testordner.mkdir(parents=True, exist_ok=True)
    startordner.mkdir(parents=True, exist_ok=True)
    probe = testordner / "test_vorlade_ausgabe.py"
    probe.write_text(probe_text, encoding="utf-8")
    (testordner / "conftest.py").write_text(conftest_text, encoding="utf-8")
    vorgabe = ("" if fehlendes_modul is None
               else f"_vorladen.MODULE = ({fehlendes_modul!r},)\n")
    # #6286: Beide Grenzen verhindern das Auflisten gemeinsamer Oberordner.
    code = (
        "import sys\n"
        "import pytest\n"
        f"sys.path.insert(0, {str(ROOT / 'tests')!r})\n"
        "import _vorladen\n"
        + vorgabe
        + f"raise SystemExit(pytest.main(['-q', '--rootdir', {str(testordner)!r}, "
        f"'--confcutdir', {str(testordner)!r}, sys.argv[1]]))\n"
    )
    return subprocess.run([sys.executable, "-c", code, str(probe)], cwd=startordner,
                          stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8", **verborgen_kwargs())


def test_ausfall_steht_in_der_pytest_ausgabe(tmp_path):
    # V1: Die Ausgabe-Erfassung eines normalen pytest-Laufs ist das Pruefobjekt.
    lauf = _ausgabelauf(
        tmp_path, ROOT,
        "def test_laeuft_trotzdem():\n    assert True\n",
        "import runpy\n"
        f"daten = runpy.run_path({str(ROOT / 'tests/conftest.py')!r})\n"
        "globals().update({k: v for k, v in daten.items() if not k.startswith('__')})\n")
    ausgabe = lauf.stdout + lauf.stderr
    assert lauf.returncode == 0, ausgabe
    assert "1 passed" in ausgabe
    assert ("Vorladen: vorlade_absichtlich_fehlend_5852: ModuleNotFoundError: "
            "No module named 'vorlade_absichtlich_fehlend_5852'") in ausgabe


def test_ausgabelauf_liest_keinen_fremden_ordner(tmp_path):
    # #6286: Startordner und Testordner teilen sich tmp_path als Oberordner.
    # --rootdir/--confcutdir binden die Wurzel an den Testordner; sonst nimmt
    # pytest tmp_path als Wurzel und listet es auf.
    testordner, startordner = tmp_path / "kind", tmp_path / "arbeit"
    protokoll = startordner / "scandir.log"
    conftest = (
        "import os\n"
        "import sys\n"
        "def _scandir_melden(event, args):\n"
        "    if event != 'os.scandir':\n"
        "        return\n"
        "    pfad = args[0]\n"
        "    if isinstance(pfad, int) or pfad is None:\n"
        "        return\n"
        "    with open(" + repr(str(protokoll)) + ", 'a', encoding='utf-8') as datei:\n"
        "        datei.write(os.fsdecode(pfad) + chr(10))\n"
        "sys.addaudithook(_scandir_melden)\n"
    )
    lauf = _ausgabelauf(
        testordner, startordner,
        "def test_laeuft_trotzdem():\n    assert True\n",
        conftest,
        fehlendes_modul=None)
    ausgabe = lauf.stdout + lauf.stderr
    assert lauf.returncode == 0, ausgabe
    assert "1 passed" in ausgabe
    gelesen = {Path(p).resolve() for p in
               protokoll.read_text(encoding="utf-8").splitlines()}
    assert testordner.resolve() in gelesen, gelesen
    assert tmp_path.resolve() not in gelesen, gelesen


@pytest.mark.parametrize("fehlerart", ["ort", "anderer", "exit"])
@pytest.mark.parametrize("ziel", [
    "modul", "wurzeln", "scripts.wurzeln", "git-attribut",
    "scripts-git-attribut", "pr2-attribut", "gobias-attribut",
])
def test_ladefehler_hindert_den_start_nicht(tmp_path, monkeypatch, ziel, fehlerart):
    import _vorladen

    fehler = tmp_path / "vorlade_fehler_5852.py"
    weiter = tmp_path / "vorlade_weiter_5852.py"
    weiter.write_text("geladen = True\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in (fehler.stem, weiter.stem):
        monkeypatch.delitem(sys.modules, name, raising=False)
    wurzeln = list(map(importlib.import_module, ("wurzeln", "scripts.wurzeln")))
    originale = [(w, n, getattr(w, n)) for w in wurzeln
                 for n in ("_git_toplevel", "_ticket_git")]
    klassen = {"ort": wurzeln[0].WurzelFehler, "anderer": ValueError, "exit": SystemExit}
    klasse = klassen[fehlerart]
    grund = "Testort nicht bestimmbar" if fehlerart == "ort" else "anderer Ladefehler"
    attribut_ziele = {
        "git-attribut": ("wurzeln", "_git_toplevel"),
        "scripts-git-attribut": ("scripts.wurzeln", "_ticket_git"),
        "pr2-attribut": ("scripts.bench.gobias.gobias_messung", "pr2_pruefgut_modul"),
        "gobias-attribut": ("scripts.bench.pruefreihe2.pruefgut_bau", "_gobias"),
    }
    if ziel in attribut_ziele:
        ziel_name, attribut = attribut_ziele[ziel]
        diagnose_name = ziel_name + "." + attribut
        if not ziel.endswith("git-attribut"):
            diagnose_name += "()"
    else:
        ziel_name = fehler.stem if ziel == "modul" else ziel
        diagnose_name = ziel_name

    class DefektesAttribut:
        def __getattr__(self, name):
            if name == attribut:
                raise klasse(grund)
            return getattr(echtes_importieren(ziel_name), name)

    # Nur die Import-Grenze faelschen: vorladen selbst und der Folgeimport sind echt.
    echtes_importieren = importlib.import_module
    versucht = []

    def importieren(name, *args, **kwargs):
        versucht.append(name)
        if name == ziel_name:
            if ziel in attribut_ziele:
                return DefektesAttribut()
            raise klasse(grund)
        return echtes_importieren(name, *args, **kwargs)

    monkeypatch.setattr(_vorladen.importlib, "import_module", importieren)
    module = (weiter.stem,) if ziel_name in ("wurzeln", "scripts.wurzeln") else (ziel_name, weiter.stem)
    monkeypatch.setattr(_vorladen, "MODULE", module)
    try:
        ausfaelle = _vorladen.vorladen()
        assert sys.modules[weiter.stem].geladen is True
        assert versucht.index(ziel_name) < versucht.index(weiter.stem)
        assert ausfaelle == [
            f"Vorladen: {diagnose_name}: {klasse.__name__}: {grund}"]
        assert all(getattr(w, n) is f for w, n, f in originale)
    finally:
        for name in (fehler.stem, weiter.stem):
            sys.modules.pop(name, None)


@pytest.mark.parametrize("funktion,erster_fehler", [
    ("_git_toplevel", "none"),
    ("_ticket_git", "none"),
    ("_ticket_git", "exception"),
])
def test_fehlgeschlagene_git_antwort_wird_nicht_gemerkt(
        tmp_path, monkeypatch, funktion, erster_fehler):
    import _vorladen

    wurzeln = list(map(importlib.import_module, ("wurzeln", "scripts.wurzeln")))
    antwort = str(tmp_path / "echter_git_baum")
    aufrufe = []

    def git(ort, *argumente):
        aufrufe.append((ort, argumente))
        if len(aufrufe) == 1:
            if erster_fehler == "exception":
                raise wurzeln[0].WurzelFehler("Git-Start fehlgeschlagen")
            return None
        return antwort

    for w in wurzeln:
        monkeypatch.setattr(w, funktion, git)
    namen = tuple(f"vorlade_git_probe_5852_{i}" for i in range(3))
    for i, name in enumerate(namen):
        wurzel_name = "wurzeln" if i == 0 else "scripts.wurzeln"
        argumente = (str(tmp_path),) if funktion == "_git_toplevel" else (
            str(tmp_path), "rev-parse", "--show-toplevel")
        (tmp_path / (name + ".py")).write_text(
            f"from {wurzel_name} import {funktion}\n"
            f"antwort = {funktion}(*{argumente!r})\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(_vorladen, "MODULE", namen)
    try:
        ausfaelle = _vorladen.vorladen()
        if erster_fehler == "exception":
            assert ausfaelle == [
                f"Vorladen: {namen[0]}: WurzelFehler: Git-Start fehlgeschlagen"]
        else:
            assert ausfaelle == []
            assert sys.modules[namen[0]].antwort is None
        assert sys.modules[namen[1]].antwort == antwort
        assert sys.modules[namen[2]].antwort == antwort
        assert aufrufe == [(str(tmp_path), argumente[1:])] * 2
        assert all(getattr(w, funktion) is git for w in wurzeln)
    finally:
        for name in namen:
            sys.modules.pop(name, None)


if __name__ == "__main__":
    print("KS_WAECHTER_JSON=" + json.dumps(_waechter(sys.argv[2] if len(sys.argv) > 2 else None)))
