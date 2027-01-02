"""Anbindung der Startstellen an die Einlass-Stelle (SYS-PCLAST-01 W7 E3/E3b, #1670).

Scharfer Modus: bei niedriger CPU sofortiger Einlass. Keine echten Modell-Laeufe,
keine festen Wartezeiten; Zustand nur in ``tmp_path`` (``KS_START_DIR``).
"""
import ast
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Datei-Marke: die Pruefung `testgate_klassen.py schwer` verlangt sie fuer jede Datei, die Kindprozesse startet.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="drei Tests brauchen einen echten pytest-Kindprozess (Einlass-Lauf, Fremd-xdist); die uebrigen laufen ohne Kind",
    zustaendig="GL-17B #3458")
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import startkoordination as sk  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "ks-tests-pc.yml"

# (Datei relativ zu scripts/, aeusserste Funktion, Stelle) -- genau diese Menge, nicht mehr, nicht weniger.
ERWARTET = {
    ("bench/build/build_bench.py", "run", "cli_adapter"),
    ("bench/review/review_bench.py", "run", "cli_adapter"),
    ("bench/review/review_bench2.py", "run", "cli_adapter"),
    ("bench/regelwirkung/claude_provider.py", "main", "cli_adapter"),
    ("ticket_sitzung.py", "_fremd_tests", "landen"),
    ("ticket_sitzung.py", "_nach_landen", "landen"),
    ("cli_adapter.py", "cmd_run", "cli_adapter"),
    ("cli_adapter.py", "cmd_run", "helfer"),  # E7.12e a: --helfer-lauf, Rang 2, quelle=cli_adapter
    # Worker: freier Test-Befehl sowie beide literalen Adapter-Zweige.
    ("verteiler_worker.py", "ausfuehren", "graph_pytest"),
    ("verteiler_worker.py", "ausfuehren", "helfer"),
    ("verteiler_worker.py", "ausfuehren", "cli_adapter"),
    ("build.py", "cmd_build", "build"),
    ("gegencheck.py", "cmd_check", "gegencheck"),
    ("fremdes_rot.py", "pruefe_fremdes_rot", "graph_pytest"),
    ("graph_prototype_w_graph2.py", "beispiel_node", "graph_pytest"),
    ("graph_prototype_w_graph2.py", "test_node", "graph_pytest"),
    ("graph_prototype_w_graph2.py", "_test_node_projekt", "graph_pytest"),
    ("ticket_sitzung.py", "_tests_laufen", "landen"),
    ("testlast_erfassung.py", "ausfuehren", "ci"),
    ("worker_start.py", "_echt_start", "wecker"),
    ("pytest_lastriegel.py", "Riegel", "ci"),  # GL-17: direkte lokale pytest-Laeufe
    ("mutations_start.py", "main", "ci"),
    ("hooks/helferstart_erinnerung.py", "einlass_helfer", "helfer"),  # E4b, #1671: nur Zaehlung
}


@pytest.fixture
def start_dir(tmp_path, monkeypatch):
    verz = tmp_path / "start"
    monkeypatch.setenv("KS_START_DIR", str(verz))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("RUNNER_NAME", raising=False)  # Tests, die den Runner pruefen, setzen ihn selbst
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "messen", lambda: 12.5)  # fester Wert, nie echtes Prometheus
    return verz


def _ereignisse(verz, ereignis="einlass"):
    pfad = verz / "ereignisse.jsonl"
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()] if pfad.exists() else []
    return [z for z in zeilen if z.get("ereignis", "einlass") == ereignis]


@pytest.mark.parametrize("kind_von", [None, ("ci", "landen")])
def test_kind_endet_vor_unlesbarem_fernen_vorfahren(kind_von, start_dir, monkeypatch):
    from types import SimpleNamespace

    def unlesbar():
        raise sk.psutil.AccessDenied(303)

    nah = SimpleNamespace(pid=202, create_time=lambda: 2.0)
    fern = SimpleNamespace(pid=303, create_time=unlesbar)
    prozess = SimpleNamespace(pid=101, create_time=lambda: 1.0, parents=lambda: [nah, fern])
    monkeypatch.setattr(sk.psutil, "Process", lambda: prozess)
    eintraege = [{"zustand": "eingelassen", "stelle": "landen", "pid": 202, "start": 2.0}]
    assert sk._kind_von_halter(start_dir, eintraege, kind_von) is True
    # Die oeffentliche Vollsicht muss dagegen weiterhin den Lesefehler melden.
    with pytest.raises(sk.psutil.AccessDenied):
        tuple(sk._halter_stellen(prozess, eintraege))


def test_kind_filter_ueberspringt_unpassenden_halter(start_dir, monkeypatch):
    from types import SimpleNamespace

    nah = SimpleNamespace(pid=202, create_time=lambda: 2.0)
    fern = SimpleNamespace(pid=303, create_time=lambda: 3.0)
    prozess = SimpleNamespace(pid=101, create_time=lambda: 1.0, parents=lambda: [nah, fern])
    monkeypatch.setattr(sk.psutil, "Process", lambda: prozess)
    eintraege = [
        {"zustand": "eingelassen", "stelle": "build", "pid": 202, "start": 2.0},
        {"zustand": "eingelassen", "stelle": "landen", "pid": 303, "start": 3.0},
    ]
    assert sk._kind_von_halter(start_dir, eintraege, ("ci", "landen")) is True
    assert sk._kind_von_halter(start_dir, eintraege[:1], ("ci", "landen")) is False


@pytest.mark.parametrize("pfad", [
    "tests/test_startkoordination_anbindung.py",
])
def test_b1_b2_fensterschutz_statisch_beweisbar(pfad):
    from fenster_pruefung import pruefe_quelle

    quelle = (ROOT / pfad).read_text(encoding="utf-8-sig")
    assert pruefe_quelle(quelle, range(1, len(quelle.splitlines()) + 1)) == []


def _anfrage_fundstellen():
    funde = []
    for pfad in sorted(SCRIPTS.rglob("*.py")):
        if pfad.name == "startkoordination.py":
            continue
        try:
            baum = ast.parse(pfad.read_text(encoding="utf-8-sig"))
        except (SyntaxError, ValueError):
            continue
        for knoten in baum.body:
            if not isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            for n in ast.walk(knoten):
                if not isinstance(n, ast.Call):
                    continue
                f = n.func
                name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                if name not in ("einlass", "anfragen"):
                    continue
                if n.args and isinstance(n.args[0], ast.IfExp):  # E7.12e a: beide Zweige zaehlen
                    kandidaten = [n.args[0].body, n.args[0].orelse]
                else:
                    kandidaten = [n.args[0]] if n.args else [None]
                for k in kandidaten:
                    stelle = k.value if isinstance(k, ast.Constant) else None
                    funde.append((str(pfad.relative_to(SCRIPTS)).replace("\\", "/"), knoten.name, stelle))
    return funde


def test_fundstellen_genau_die_erwarteten():
    # Vorher test_fundstellen_genau_die_acht, dann ..._die_neun (Name ohne Zahl, damit er bei neuen Fundstellen nicht erneut bricht); E7.12e (a) fuegt die Helfer-Anfrage von cli_adapter hinzu.
    funde = _anfrage_fundstellen()
    assert set(funde) == ERWARTET
    assert len(funde) == len(ERWARTET), "keine Stelle darf doppelt anfragen"
    for _datei, _funktion, stelle in funde:
        assert isinstance(stelle, str) and stelle in sk.STELLEN  # festes Literal aus STELLEN


def test_keine_anfrage_in_lastsicht_und_nur_git_funktionen():
    assert not any(d == "lastsicht.py" for d, _f, _s in _anfrage_fundstellen())
    assert "startkoordination" not in (SCRIPTS / "lastsicht.py").read_text(encoding="utf-8-sig").replace(
        "Startkoordination", "")


@pytest.mark.schwer(
    warum_nicht_leichter="der Pflicht-Testlauf startet ein echtes pytest-Kind; nur so zeigt der Test, dass der Einlass um den echten Start liegt",
    zustaendig="SYS-PCLAST-01 W7 #1670",
)
def test_tests_laufen_haelt_einlass_landen(tmp_path, start_dir):
    import ticket_sitzung as ts
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_mini.py").write_text("def test_eins():\n    assert True\n", encoding="utf-8")
    ergebnis = ts._tests_laufen(tmp_path, ["tests/test_mini.py"])
    assert ergebnis.gruen is True
    zeilen = _ereignisse(start_dir)
    assert [z["stelle"] for z in zeilen] == ["landen"]
    assert zeilen[0]["wartezeit_sekunden"] < 1  # 12.5 %: unter Schwelle und Nah-Grenze
    assert zeilen[0]["grund"] == "frei"
    assert not list(start_dir.glob("nr_*.json"))


@pytest.mark.schwer(
    warum_nicht_leichter="der CI-Wrapper startet ein echtes Kind (python -c); der Einlass muss um diesen Start liegen",
    zustaendig="SYS-PCLAST-01 W7 #1670",
)
def test_testlast_erfassung_fragt_stelle_ci_mit_set_aus_zweig(tmp_path, start_dir, monkeypatch):
    from scripts import testlast_erfassung as m
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)  # ausserhalb des Runner-Vertrags: Kind laeuft trotzdem
    monkeypatch.setenv("GITHUB_HEAD_REF", "ticket/1670-x")
    monkeypatch.setenv("RUNNER_NAME", "ks-pc")
    assert m.ausfuehren(["-c", "raise SystemExit(0)"], "ks-pc", str(tmp_path)) == 0
    zeilen = _ereignisse(start_dir)
    assert [(z["stelle"], z["set"]) for z in zeilen] == [("ci", "ticket-1670")]
    assert zeilen[0]["runner"] == "ks-pc"  # Beispiel 11: Runner steht im Ereignis-Log
    assert not list(start_dir.glob("nr_*.json"))


def test_set_kennung_aus_zweig_oder_ci():
    from scripts import testlast_erfassung as m
    assert m.set_kennung({"GITHUB_HEAD_REF": "ticket/1670-sys-x"}) == "ticket-1670"
    assert m.set_kennung({"GITHUB_HEAD_REF": "feature/abc"}) == "ci"
    assert m.set_kennung({}) == "ci"


def test_einlass_fragt_unter_haltendem_eltern_prozess_nicht_erneut(start_dir):
    """Selbst-Stau-Schutz (Beispiel 9): ein Halter im Elternprozess -> Kind-Anfrage ist Grund kind."""
    import os
    import psutil
    verz = sk.ordner()
    verz.mkdir(parents=True)
    eltern = psutil.Process().parent()
    nr = {"nr": 1, "stelle": "build", "set": "ticket-1670", "zustand": "eingelassen",
          "eintritt": 1.0, "eingelassen": 1.0, "pid": eltern.pid, "start": eltern.create_time()}
    (verz / "nr_000001.json").write_text(json.dumps(nr), encoding="ascii")
    with sk.einlass("cli_adapter", "ticket-1670") as t:
        assert t.grund == sk.GRUND_KIND and t.nr is None
    assert os.path.exists(verz / "nr_000001.json")  # fremder Platz bleibt unberuehrt


def test_einlass_bestimmt_set_kennung_nicht_vor_dem_ausschalter(start_dir, monkeypatch, tmp_path):
    """Mit Ausschalter laeuft die Kennungs-Bestimmung (git) nie."""
    import set_schalter

    def _nie(*_a, **_k):
        pytest.fail("set_schalter.ticket_kennung_aus_cwd darf mit Ausschalter nicht laufen")

    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", _nie)
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    with sk.einlass("build", None, set_ordner=str(tmp_path)):
        pass


def test_einlass_bestimmt_set_kennung_aus_ordner_ohne_ausschalter(start_dir, monkeypatch, tmp_path):
    import set_schalter
    bekommen = []

    def _attrappe(ordner_arg):
        bekommen.append(ordner_arg)
        return "ticket-1670"

    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", _attrappe)
    ordner = str(tmp_path / "1670")
    with sk.einlass("build", None, set_ordner=ordner):
        pass
    assert bekommen == [ordner]
    assert [z["set"] for z in _ereignisse(start_dir)] == ["ticket-1670"]


def test_einlass_set_kennung_fehler_ergibt_unbekannt(start_dir, monkeypatch):
    import set_schalter

    def _kaputt(*_a, **_k):
        raise RuntimeError("git kaputt")

    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", _kaputt)
    with sk.einlass("build", None, set_ordner="irgendwo"):
        pass
    assert [z["set"] for z in _ereignisse(start_dir)] == ["unbekannt"]


def test_rechteprobe_alles_ok(start_dir, capsys):
    assert sk.main(["rechteprobe"]) == 0
    aus = json.loads(capsys.readouterr().out.strip())
    assert aus["alles_ok"] is True
    assert aus["ordner"] == str(start_dir)
    assert aus["schritte"] == {"ordner_anlegen": "ok", "schreiben": "ok", "sperre": "ok", "loeschen": "ok"}
    assert aus["konto"]
    assert not list(start_dir.glob("rechteprobe_*.tmp"))


def test_rechteprobe_nicht_beschreibbar_exit_0_und_laut(tmp_path, monkeypatch, capsys):
    datei = tmp_path / "ist_eine_datei"
    datei.write_text("x", encoding="ascii")
    monkeypatch.setenv("KS_START_DIR", str(datei))
    assert sk.main(["rechteprobe"]) == 0
    aufnahme = capsys.readouterr()
    aus = json.loads(aufnahme.out.strip())
    assert aus["alles_ok"] is False
    assert aus["schritte"]["ordner_anlegen"] != "ok" and aus["schritte"]["schreiben"] != "ok"
    assert "rechteprobe FEHLER" in aufnahme.err


def _workflow_schritt():
    import yaml
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return next(s for s in wf["jobs"]["ks-tests-teil"]["steps"] if s.get("name") == "Testlauf (Bau-Auswahl)")["run"]


def test_einlass_schreibt_runner_in_metrik_waehrend_des_laufs(tmp_path, start_dir, monkeypatch):
    """Beispiel 11: Stelle ci + Runner stehen in der Metrik-Textdatei, solange der Platz gehalten wird."""
    export = tmp_path / "prom"
    export.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    monkeypatch.setenv("RUNNER_NAME", "ks-pc")
    with sk.einlass("ci", "ticket-1670"):
        text = (export / "ks_start_queue.prom").read_text(encoding="utf-8")
    zeilen = [z for z in text.splitlines() if z.startswith("ks_start_eingelassen{") and 'stelle="ci"' in z]
    assert any('runner="ks-pc"' in z and z.endswith(" 1") for z in zeilen), zeilen


def test_rang_t17_anbindung_leser_trennt_freigabe(start_dir):
    with sk.einlass("landen", "log"):
        pass
    assert len(_ereignisse(start_dir)) == 1
    assert len(_ereignisse(start_dir, "freigabe")) == 1


@pytest.mark.parametrize("modul", [
    "bench.build.build_bench", "bench.review.review_bench", "bench.review.review_bench2",
    "bench.regelwirkung.claude_provider",
])
@pytest.mark.parametrize("kind", [False, True])
def test_bench_echter_einlass_bis_laufende(modul, kind, start_dir, monkeypatch, tmp_path):
    """Nur die Modellgrenze ist ersetzt; Tor und Freigabe laufen wirklich."""
    import importlib
    import psutil
    import set_schalter
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(SCRIPTS / "bench" / "regelwirkung"))
    m = importlib.import_module(modul)
    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", lambda cwd: "ticket-3458")
    if kind:
        start_dir.mkdir()
        eltern = psutil.Process().parent()
        halter = {"nr": 1, "stelle": "cli_adapter", "set": "ticket-3458",
                  "zustand": "eingelassen", "eintritt": 1.0, "eingelassen": 1.0,
                  "pid": eltern.pid, "start": eltern.create_time()}
        (start_dir / "nr_000001.json").write_text(json.dumps(halter), encoding="ascii")

    gesehen = []

    def pruefe():
        nummern = [json.loads(p.read_text()) for p in start_dir.glob("nr_*.json")]
        assert len(nummern) == 1
        assert nummern[0]["stelle"] == "cli_adapter"
        if not kind:
            assert nummern[0]["quelle"] == "bench"
        gesehen.append(True)

    class Prozess:
        returncode = 0

        def communicate(self, **kw):
            pruefe()  # Einlass gilt auch beim Warten, nicht nur beim Start.
            return "antwort", None

    def popen(*a, **kw):
        pruefe()
        return Prozess()

    if modul.endswith("claude_provider"):
        monkeypatch.setattr(m.shutil, "which", lambda exe: "fake-claude")
        monkeypatch.setattr(m.regelstaende, "kopf", lambda stand: "Regel\n")
        monkeypatch.setattr(m.tempfile, "mkdtemp", lambda **kw: str(tmp_path))
        monkeypatch.setattr(sys, "argv", ["provider", "Frage", json.dumps({"config": {
            "stand": "alle", "modell": "fake"}}), json.dumps({"vars": {
                "id": "probe", "aufgabe": "probe", "fassung": "probe"}, "repeatIndex": 0})])
        monkeypatch.setenv("REGELWIRKUNG_LAUFLOG", str(tmp_path))
        monkeypatch.setattr(m.sys, "stdout", __import__("io").TextIOWrapper(__import__("io").BytesIO()))

        def run(*a, **kw):
            pruefe()
            return SimpleNamespace(returncode=0, stdout=b'{"result":"antwort"}', stderr=b"")

        monkeypatch.setattr(m.subprocess, "run", run)
        m.main()
    else:
        monkeypatch.setattr(m.subprocess, "Popen", popen)
        args = (["fake"], "stdin", "task1", 1) if ".build." in modul else (["fake"], "stdin")
        assert m.run(*args)[:2] == (0, "antwort")
    assert gesehen
    assert len(_ereignisse(start_dir)) == (0 if kind else 1)
    assert len(list(start_dir.glob("nr_*.json"))) == (1 if kind else 0)
    if not kind:
        assert _ereignisse(start_dir)[0]["quelle"] == "bench"
        assert len(_ereignisse(start_dir, "freigabe")) == 1


@pytest.mark.parametrize("nachlauf", [False, True])
@pytest.mark.parametrize("fehler", [False, True])
@pytest.mark.parametrize("kind", [False, True])
def test_fremd_landen_echter_einlass(nachlauf, fehler, kind, start_dir, monkeypatch, tmp_path):
    import ticket_sitzung as ts
    import set_schalter
    import psutil
    from types import SimpleNamespace

    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", lambda cwd: "ticket-3458")
    (tmp_path / ts.PROJEKT_DATEI).write_text(json.dumps({
        "test": ["fake-tests"], "nach_landen": ["fake-nachlauf"]}), encoding="utf-8")
    if kind:
        start_dir.mkdir()
        eltern = psutil.Process().parent()
        # Auch build befreit diesen Verbraucher: B2 nutzt absichtlich kein kind_von.
        halter = {"nr": 1, "stelle": "build", "set": "ticket-3458",
                  "zustand": "eingelassen", "eintritt": 1.0, "eingelassen": 1.0,
                  "pid": eltern.pid, "start": eltern.create_time()}
        (start_dir / "nr_000001.json").write_text(json.dumps(halter), encoding="ascii")

    def pruefe(cwd):
        nummern = [json.loads(p.read_text()) for p in start_dir.glob("nr_*.json")]
        assert len(nummern) == 1 and nummern[0]["stelle"] == ("build" if kind else "landen")
        assert cwd == str(tmp_path / "haupt" if nachlauf else tmp_path)
        if fehler:
            raise OSError("Attrappen-Startfehler")

    def run(argv, **kw):
        pruefe(kw["cwd"])
        return SimpleNamespace(returncode=0)

    def mitlaufend(befehl, ordner):
        pruefe(str(ordner))
        return 0, "1 passed in 0.01s\n"

    if nachlauf:
        monkeypatch.setattr(ts.subprocess, "run", run)
        assert ts._nach_landen(tmp_path, tmp_path / "haupt", SimpleNamespace(status="LANDED")) == (
            ts.EXIT_NACHZUG_OFFEN if fehler else 0)
    else:
        monkeypatch.setattr(ts, "_fremd_mitlaufend", mitlaufend)
        mangel = ts._fremd_tests(tmp_path)
        assert ("nicht startbar" in mangel) if fehler else mangel is None
    assert [z["stelle"] for z in _ereignisse(start_dir)] == ([] if kind else ["landen"])
    assert len(list(start_dir.glob("nr_*.json"))) == (1 if kind else 0)


@pytest.mark.schwer(
    warum_nicht_leichter="Nur ein echter pytest-xdist-Lauf ausserhalb des Repos belegt die conftest-Grenze",
    zustaendig="GL-17B #3458",
)
def test_fremd_pytest_n2_ohne_lastriegel(tmp_path, start_dir, monkeypatch):
    import subprocess
    import ticket_sitzung as ts
    import set_schalter

    monkeypatch.setattr(set_schalter, "ticket_kennung_aus_cwd", lambda cwd: "ticket-3458")
    # 120 s: H6-Testdeckel fuer haengendes Kind, keine Produkt-Zeitgrenze.
    def begrenzt(*a, **kw):
        return subprocess.run(*a, **{**kw, "timeout": 120, "stdin": subprocess.DEVNULL,
                                    "capture_output": True, "text": True, **verborgen_kwargs()})

    ausgaben = []

    def beobachtet(befehl, ordner):
        cp = begrenzt(befehl, cwd=str(ordner))
        ausgaben.append(cp.stdout + cp.stderr)
        return cp.returncode, cp.stdout + cp.stderr

    monkeypatch.setattr(ts, "_fremd_mitlaufend", beobachtet)
    (tmp_path / "test_mini.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (tmp_path / ts.PROJEKT_DATEI).write_text(json.dumps({
        "test": ["python", "-m", "pytest", "-n", "2", "-q"]}), encoding="utf-8")
    assert not (tmp_path / "conftest.py").exists()
    assert ts._fremd_tests(tmp_path) is None
    assert len(ausgaben) == 1
    assert "1 passed" in ausgaben[0]
    assert "[lastriegel]" not in ausgaben[0]
    assert [z["stelle"] for z in _ereignisse(start_dir)] == ["landen"]
    assert not list(start_dir.glob("nr_*.json"))
