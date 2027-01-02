"""E2: echte Wegwerf-Git-Projekte und pytest, keine Modell- oder Netz-Aufrufe.

V1/V4: der Prozess samt Ausgabe, XML und Herkunft ist das Gepruefte.
"""
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from tests import test_testzurechnung_beispiele as beispiele
from tests import test_testzurechnung_graph as graph
from tests import test_eskalation as bestehend

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Vergleich zweier echter pytest-Laeufe und Git-Checkouts ist das Gepruefte",
    zustaendig="SYS-TESTZURECHNUNG-01",
)
gp = beispiele.gp
ID = "tests/test_modul.py::test_wert"
TEST = "import modul\n\ndef test_wert():\n    assert modul.wert() == 2, 'Wert falsch'\n"
ROT = "def wert():\n    return 1\n"
GRUEN = "def wert():\n    return 2\n"


def _git(projekt, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=keine-hooks", *args],
        cwd=projekt, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)


@pytest.fixture(scope="session")
def _git_vorlage(tmp_path_factory):
    # V2: Git-Initialisierung und gleicher Ausgangsstand einmal je Sitzung.
    p = tmp_path_factory.mktemp("rot_vorlage")
    (p / "tests").mkdir()
    for rel, text in {"conftest.py": "", ".gitignore": "__pycache__/\n.pytest_cache/\n",
                      "modul.py": ROT, "tests/test_modul.py": TEST}.items():
        (p / rel).write_text(text, encoding="utf-8")
    _git(p, "init")
    _git(p, "add", "-A")
    _git(p, "commit", "-m", "Basis")
    _git(p, "update-ref", "refs/remotes/origin/main", "HEAD")
    return p


@pytest.fixture
def _projekt(_git_vorlage):
    def erzeugen(tmp_path, basis=ROT, kopf=ROT + "\n# Bau\n", test=TEST,
                 dateien=None, name="projekt"):
        # Vollstaendige Kopie inkl. .git: keine geteilten Refs oder Arbeitsdateien.
        p = tmp_path / name
        shutil.copytree(_git_vorlage, p)
        if basis != ROT or test != TEST or dateien:
            for rel, text in {"modul.py": basis, "tests/test_modul.py": test,
                              **(dateien or {})}.items():
                (p / rel).parent.mkdir(parents=True, exist_ok=True)
                (p / rel).write_text(text, encoding="utf-8")
            _git(p, "add", "-A")
            _git(p, "commit", "--amend", "--no-edit")
            _git(p, "update-ref", "refs/remotes/origin/main", "HEAD")
        (p / "modul.py").write_text(kopf, encoding="utf-8")
        _git(p, "add", "modul.py")
        _git(p, "commit", "-m", "Bau")
        return p

    return erzeugen


def _knoten(p, **over):
    return gp.test_node({"welle_id": "TEST-962", "set_id": "test-962",
                         "workspace_root": str(p), "test_path": "tests", **over})


def _vergleich(p, ausgabe=None, namen=None, rc=None):
    # H6-Abweichung: produktive Vergleichslaeufe haben laut Auftrag keine Stoppuhr.
    if ausgabe is None:
        lauf = subprocess.run([sys.executable, "-m", "pytest", "tests"], cwd=p,
                              capture_output=True, text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, timeout=120)
        ausgabe, rc = lauf.stdout, lauf.returncode
    if namen is None:
        namen = gp._test_rot_namen(ausgabe, "", obergrenze=None)
    modul = importlib.import_module("fremdes_rot")
    return modul.pruefe_fremdes_rot(p, rc, ausgabe, namen, "test-962")


def test_oertlicher_rotvergleich_holt_platz_bei_aktivem_verteiler(tmp_path, monkeypatch, _projekt):
    # Audit e: echter Vergleich und echter Einlass; nur die Lasttafel ist Attrappe.
    # Nachbar test_fremdes_rot_zaehlt_nicht prueft nicht die Platzvergabe.
    sk = importlib.import_module('startkoordination')
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'aktiv', lambda: True)
    anfragen, freigaben = [], []
    platz = object()
    monkeypatch.setattr(sk, 'ordner', lambda: tmp_path/'lasttafel')
    def anfragen_platz(stelle, set_id, **kwargs):
        anfragen.append((stelle, set_id))
        return platz
    monkeypatch.setattr(sk, 'anfragen', anfragen_platz)
    monkeypatch.setattr(sk, 'freigeben', lambda ticket, verz: freigaben.append((ticket, verz)))
    p = _projekt(tmp_path)
    result = _vergleich(p)
    assert result['fremd'] == [ID] and result['eigen'] == []
    assert anfragen == [('graph_pytest', 'test-962')]
    assert freigaben == [(platz, tmp_path/'lasttafel')]


@pytest.mark.parametrize("variante", ["gleich", "nummer", "umgebung", "setup", "klasse", "lang"])
def test_fremdes_rot_zaehlt_nicht(tmp_path, monkeypatch, capsys, variante, _projekt):
    test, name, basis, kopf = TEST, "projekt", ROT, ROT + "\n# Bau\n"
    if variante == "nummer":
        name = "962"
        # Keine expandierte Pfad-Repr: pytest kuerzt sonst den JUnit-message-
        # Wert abhaengig von der Laenge des tmp_path; Kuerzung wird separat geprueft.
        test = "from pathlib import Path\n\ndef test_wert():\n    if Path.cwd().name.isdigit():\n        raise AssertionError('Nummer')\n"
    elif variante == "umgebung":
        monkeypatch.setenv("BELEG_WERT", "rot")
        test = "import os\n\ndef test_wert():\n    assert os.environ['BELEG_WERT'] != 'rot', 'Umgebung'\n"
    elif variante == "setup":
        test = "import pytest\n\n@pytest.fixture\ndef kaputt():\n    assert False, 'Setup'\n\ndef test_wert(kaputt):\n    pass\n"
    elif variante == "klasse":
        test = "class TestModul:\n    def test_wert(self):\n        assert False, 'Klasse'\n"
    elif variante == "lang":
        test = "def test_" + "wert" * 40 + "():\n    assert False, 'lang'\n"
    p = _projekt(tmp_path, basis, kopf, test, name=name)
    out = _knoten(p)
    err = capsys.readouterr().err
    assert out["test_returncode"] == 0, err
    assert len(out["test_fremd_rot"]) == 1
    assert out["test_fremd_rot"][0] in err
    assert out["test_rot_block"] == [] and out["test_rot_namen"] == []
    # V3: feste Uhr passend zum Lauf-Start der vorhandenen State-Fixture.
    ent = graph.es.entscheide(bestehend._state(**out), None, quelle="test", jetzt=1001.0)
    assert ent.ziel != "bauen" and not ent.abbruch


@pytest.mark.parametrize("variante", ["basis_gruen", "anderer_fehler", "test_geaendert", "umgebungspfad", "junit-kuerzung", "zeilenverschiebung"])
def test_eigenes_rot_zaehlt(tmp_path, monkeypatch, capsys, variante, _projekt):
    basis, kopf, test = GRUEN, ROT, TEST
    if variante == "anderer_fehler":
        basis = "def wert():\n    raise ValueError('eins')\n"
        kopf = "def wert():\n    raise ValueError('zwei')\n"
    if variante == "zeilenverschiebung":
        # Geschaerfter E2-Plan Nr. 5: Rahmen aus geaendertem Code bleibt
        # eigenes Rot, auch bei gleicher Meldung und reiner Verschiebung.
        basis = "def wert():\n    raise ValueError('gleich')\n"
        kopf = "\n\n" + basis
    if variante == "umgebungspfad":
        test = "import os, runpy\n\ndef test_wert():\n    assert runpy.run_path(os.environ['BELEG_MODUL'])['wert']() == 2\n"
    if variante == "junit-kuerzung":
        # Die Meldung traegt die Kuerzungs-Marke selbst: so wird der Schutz
        # unabhaengig von pytest 9.1.1/9.2.0 und deren JUnit-Kuerzung geprueft.
        basis, kopf = ROT, ROT + "\n# Bau\n"
        test = "def test_wert():\n    raise ValueError('full report in element text\\n' + 'x' * 600 + '\\nende')\n"
    p = _projekt(tmp_path, basis, kopf, test)
    if variante == "umgebungspfad":
        monkeypatch.setenv("BELEG_MODUL", str(p / "modul.py"))
    if variante == "test_geaendert":
        (p / "tests/test_modul.py").write_text(TEST + "\n# geaendert\n", encoding="utf-8")
    out = _knoten(p)
    assert out["test_returncode"] == 1, capsys.readouterr().err
    assert out.get("test_fremd_rot", []) == []
    ent = graph.es.entscheide(bestehend._state(**out), None, quelle="test", jetzt=1001.0)
    assert ent.ziel == "bauen" and not ent.abbruch


def test_teils_fremd_bleibt_rot_und_markiert(tmp_path, capsys, _projekt):
    test = TEST + "\ndef test_neu():\n    assert modul.neu() == 2, 'neu'\n"
    p = _projekt(tmp_path, ROT + "\ndef neu():\n    return 2\n",
                 ROT + "\ndef neu():\n    return 1\n", test)
    out = _knoten(p)
    assert out["test_returncode"] == 1
    assert out["test_fremd_rot"] == [ID]
    assert any("Fremd (schon auf dem Ausgangsstand gleich rot, nicht Teil dieses Auftrags): " + ID in z
               for z in out["test_rot_block"])
    assert ID in capsys.readouterr().err


@pytest.mark.parametrize("variante", ["origin_fehlt", "sammelfehler", "schlusszahl", "checkout", "halb_checkout", "abhaengigkeit", "keine_schlusszeile"])
def test_ausfall_des_vergleichs_zaehlt(tmp_path, monkeypatch, variante, _projekt):
    p = _projekt(tmp_path)
    if variante == "origin_fehlt":
        _git(p, "update-ref", "-d", "refs/remotes/origin/main")
    if variante == "sammelfehler":
        (p / "tests/test_modul.py").write_text("def kaputt(:\n", encoding="utf-8")
    if variante == "abhaengigkeit":
        (p / "requirements-test.txt").write_text("pytest\n", encoding="utf-8")
        _git(p, "add", "requirements-test.txt")
    if variante in ("checkout", "halb_checkout"):
        modul = importlib.import_module("fremdes_rot")
        echt = modul.subprocess.run

        def lauf(cmd, **kwargs):
            if "worktree" in cmd and "add" in cmd:
                if variante == "halb_checkout":
                    echt(cmd, **kwargs)
                return subprocess.CompletedProcess(cmd, 128, "", "Checkout abgelehnt")
            return echt(cmd, **kwargs)

        monkeypatch.setattr(modul.subprocess, "run", lauf)
    if variante in ("schlusszahl", "keine_schlusszeile"):
        text = "FAILED " + ID + " - Fehler\n"
        if variante == "schlusszahl":
            text += "2 failed in 0.1s\n"

        def kein_prozess(*args, **kwargs):
            raise AssertionError("Prozess trotz fehlender Schlusszeile")

        modul = importlib.import_module("fremdes_rot")
        monkeypatch.setattr(modul.subprocess, "run", kein_prozess)
        out = _vergleich(p, text, [ID], 1)
    else:
        out = _vergleich(p)
    assert out["grund"] and out["fremd"] == []
    if variante == "halb_checkout":
        assert _git(p, "worktree", "list", "--porcelain").stdout.count(b"worktree ") == 1


def test_pruefauftrag_nennt_fremdes_rot(tmp_path, monkeypatch):
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefen", encoding="utf-8")
    st = bestehend._state(workspace_root=str(tmp_path), prompt_file=str(prompt), test_fremd_rot=[ID])
    texte = []

    def lauf(cmd, **kwargs):
        if cmd[0] == "git":
            return graph.bk._Fertig(0, b"abc123\n" if any(x in cmd for x in ("merge-base", "rev-parse")) else b"", b"")
        texte.append(Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
        return graph.bk._Fertig(0, '{"findings": []}')

    monkeypatch.setattr(gp, "_auftrag_mit_diff", graph._ECHTER_AUFTRAG)
    monkeypatch.setattr(gp.subprocess, "run", lauf)
    gp.pruefen_node(st)
    assert ID in texte[0]
    assert "Diese Tests waren schon auf dem Ausgangsstand mit demselben Fehler rot und zählen nicht gegen den Bau. Sollte dieser Auftrag gerade einen davon grün machen, ist das ein Einwand." in texte[0]


@pytest.mark.parametrize("meldung", ["x" * 300, "erste\\nzweite"])
def test_anderer_fehler_im_gesamtlauf_zaehlt(tmp_path, meldung, _projekt):
    test = ("import modul\n\ndef test_vorher():\n    modul.meldung = '" + meldung + "'\n"
            "\ndef test_wert():\n    raise ValueError(modul.meldung)\n")
    p = _projekt(tmp_path, "meldung = 'isoliert'\n", "meldung = 'isoliert'\n# Bau\n", test)
    out = _knoten(p)
    assert out["test_returncode"] == 1 and out["test_fremd_rot"] == []
    ent = graph.es.entscheide(bestehend._state(**out), None, quelle="test", jetzt=1001.0)
    assert ent.ziel == "bauen"


@pytest.mark.parametrize("zugriff", ["import", "open", "sys_path", "pth"])
def test_basislauf_mit_arbeitsbaum_code_zaehlt(tmp_path, zugriff, _projekt):
    p = _projekt(tmp_path)
    pfad = str(p).replace("\\", "/")
    if zugriff == "pth":
        site = tmp_path / "wegwerf_site"
        site.mkdir()
        (site / "beleg.pth").write_text(pfad + "\n", encoding="utf-8")
        code = "import site\nsite.addsitedir(" + repr(str(site)) + ")\n"
    elif zugriff == "sys_path":
        code = "import sys\nsys.path.append(" + repr(pfad) + ")\n"
    elif zugriff == "open":
        code = "open(" + repr(pfad + "/modul.py") + ").read()\n"
    else:
        code = ("import importlib.util, sys\nspec = importlib.util.spec_from_file_location('verboten', "
                + repr(pfad + "/modul.py") + ")\nm = importlib.util.module_from_spec(spec)\n"
                "sys.modules['verboten'] = m\nspec.loader.exec_module(m)\n")
    conftest = "from pathlib import Path\nif not (Path.cwd() / 'kopf').exists():\n" + "".join("    " + z + "\n" for z in code.splitlines())
    (p / "conftest.py").write_text(conftest, encoding="utf-8")
    _git(p, "add", "conftest.py")
    _git(p, "commit", "-m", "Basis mit Herkunftsprobe")
    _git(p, "update-ref", "refs/remotes/origin/main", "HEAD")
    (p / "kopf").write_text("nur Kopf", encoding="utf-8")
    _git(p, "add", "kopf")
    _git(p, "commit", "-m", "Kopfmarke")
    out = _vergleich(p)
    assert out["fremd"] == [] and out["grund"]


def test_auslassung_im_fehlertext_zaehlt():
    # Reiner Textschutz direkt; test_eigenes_rot_zaehlt belegt die Verdrahtung
    # bis zur Nachbau-Entscheidung mit echten pytest-Laeufen.
    modul = importlib.import_module("fremdes_rot")
    text = ("___ test_wert ___\n>   raise ValueError('gleich...aber nicht belegt')\n"
            "E   ValueError: gleich...aber nicht belegt\ntests/test_modul.py:2: ValueError\n")
    assert modul._abschnitt(text, ID, ()) is None


@pytest.mark.parametrize("start", ["python", "multiprocessing", "shell", "git"])
def test_kindprozess_im_basislauf_ist_ungeklaert(tmp_path, start, _projekt):
    code = {
        "python": "subprocess.run([sys.executable, '-c', 'pass'], check=True)",
        "multiprocessing": "p = multiprocessing.Process(target=print); p.start(); p.join()",
        "shell": "subprocess.run('echo probe', shell=True, check=True)",
        "git": "subprocess.run(['git', 'status', '--porcelain'], check=True)",
    }[start]
    test = "import subprocess, sys, multiprocessing\n\ndef test_wert():\n    " + code + "\n    assert False, 'rot'\n"
    p = _projekt(tmp_path, test=test)
    out = _vergleich(p)
    if start == "git":
        assert out["grund"] == "" and out["fremd"] == [ID]
    else:
        assert out["grund"] and out["fremd"] == []


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe und die WMI-Abfrage gibt es nur auf Windows")
@pytest.mark.parametrize("fall", ["ohne_wmi", "anhang", "rest", "ordner"])
def test_versionsabfrage_ohne_wmi_bleibt_isoliert(tmp_path, fall, _projekt):
    if fall == "ohne_wmi":
        # platform.node() im JUnit-Bericht ersetzt WMI dann durch cmd.exe /c "ver".
        dateien = {"conftest.py": "import platform\n\ndef _aus(*args):\n    raise OSError('WMI aus')\n\n"
                                  "platform._wmi_query = _aus\nplatform._uname_cache = None\n"}
        p = _projekt(tmp_path, dateien=dateien)
    else:
        ordner = ("    monkeypatch.setenv('ComSpec', shutil.copy(os.environ['ComSpec'], tmp_path))\n"
                  if fall == "ordner" else "")
        befehl = {"anhang": "ver & echo x", "rest": '"ver" x', "ordner": "ver"}[fall]
        test = ("import os, shutil, subprocess\n\ndef test_wert(tmp_path, monkeypatch):\n" + ordner
                + "    subprocess.run(" + repr(befehl) + ", shell=True)\n    assert False, 'rot'\n")
        p = _projekt(tmp_path, test=test)
    out = _vergleich(p)
    if fall == "ohne_wmi":
        assert out["grund"] == "" and out["fremd"] == [ID], out["grund"]
    else:
        assert "Basislauf nicht isoliert" in out["grund"] and "subprocess.Popen" in out["grund"]
        assert out["fremd"] == []


def test_andere_aufrufstelle_zaehlt():
    # Reiner Abschnittvergleich; Integration und Nachbau bleiben in
    # test_eigenes_rot_zaehlt[anderer_fehler] echt geprueft.
    modul = importlib.import_module("fremdes_rot")
    basis = ("___ test_wert ___\n>   assert modul.wert() == 2\n"
             ">   raise ValueError('gleich')\nE   ValueError: gleich\nmodul.py:2: ValueError\n")
    kopf = basis.replace(">   raise ValueError('gleich')",
                         ">   return anders()\n>   raise ValueError('gleich')")
    alt = modul._abschnitt(basis, ID, ())
    neu = modul._abschnitt(kopf, ID, ())
    assert alt and neu and alt != neu


def test_sitzungsfund_haelt_rot(tmp_path):
    modul = importlib.import_module("fremdes_rot")
    out = modul.pruefe_fremdes_rot(tmp_path, 1, "1 failed in 0.1s\n", [ID], "test", stderr="ORCA-SPERRE: Collection-Fund")
    assert out["grund"] and out["eigen"] == [ID] and not out["fremd"]


@pytest.mark.parametrize("ignoriert", [False, True])
def test_unversionierte_abhaengigkeit_ist_ungeklaert(tmp_path, _projekt, ignoriert):
    p = _projekt(tmp_path)
    if ignoriert:
        (p / ".gitignore").write_text("requirements*.txt\n", encoding="utf-8")
    (p / "requirements-neu.txt").write_text("pytest\n", encoding="utf-8")
    out = _vergleich(p, "1 failed in 0.1s\n", [ID], 1)
    assert out["grund"] and not out["fremd"]


def test_hex_zahl_unterscheidet_fehler():
    modul = importlib.import_module("fremdes_rot")
    assert modul._normal("status 0x1", ()) != modul._normal("status 0x5", ())
    assert modul._normal("object at 0x123>", ()) == modul._normal("object at 0x456>", ())


def test_rahmen_in_geaenderter_datei_zaehlt(tmp_path, _projekt):
    modul = importlib.import_module("fremdes_rot")
    p = _projekt(tmp_path)
    text = "___ test_wert ___\n>   raise ValueError('gleich')\nE   ValueError: gleich\nmodul.py:2: ValueError\n"
    abschnitt = modul._abschnitt(text, ID, (p,))
    assert modul._rahmen_geaendert(p, "origin/main", abschnitt)
    assert modul._abschnitt(text.replace(":2:", ":5:"), ID, ()) != modul._abschnitt(text, ID, ())


def test_captured_im_fehlertext_beendet_abschnitt_nicht():
    modul = importlib.import_module("fremdes_rot")
    text = "___ test_wert ___\nE   ValueError: Fehler\nE   Captured value: 5\ntests/test_modul.py:2: ValueError\n---- Captured stdout call ----\nignoriert\n"
    assert modul._abschnitt(text, ID, ()) != modul._abschnitt(text.replace("value: 5", "value: 3"), ID, ())


@pytest.mark.parametrize("ereignis", ["os.listdir", "os.scandir", "sqlite3.connect"])
def test_basislauf_listet_arbeitsbaum(tmp_path, monkeypatch, ereignis):
    # Audit-Haken lassen sich nicht entfernen: Registrierung abfangen und den
    # echten Callback direkt treiben, ohne den Elternprozess zu veraendern.
    modul = importlib.import_module("fremdes_rot")
    monkeypatch.setenv("KS_ROT_ARBEITSBAUM", str(tmp_path))
    hooks = []
    monkeypatch.setattr(sys, "addaudithook", hooks.append)
    namespace = {}
    exec(modul.HERKUNFT_PLUGIN, namespace)
    hooks[0](ereignis, (str(tmp_path),))
    assert namespace["_treffer"]
    namespace["_treffer"].clear()
    hooks[0](ereignis, (str(tmp_path / ".git"),))
    assert not namespace["_treffer"]


def test_error_log_verfaelscht_namen_nicht():
    text = "ERROR root:modul.py:3 x\n==== short test summary info ====\nFAILED " + ID + " - rot\n==== 1 failed in 0.1s ====\n"
    assert gp._test_vergleich_namen(text, "") == [ID]
    assert len(gp._test_rot_namen(text, "")) == 2
    innen = "==== short test summary info ====\nFAILED tests/test_innen.py::test_rot - innen\n==== 1 failed in 0.1s ====\n"
    assert gp._test_vergleich_namen(innen + text, "") == [ID]


def test_gleichnamige_tests_werden_zugeordnet():
    modul = importlib.import_module("fremdes_rot")
    text = ("___ test_wert ___\nE   ValueError: eins\ntests/test_modul.py:2: ValueError\n"
            "___ test_wert ___\nE   ValueError: zwei\ntests/test_anders.py:3: ValueError\n")
    assert modul._abschnitt(text, ID, ()) == ["E   ValueError: eins", "tests/test_modul.py:2: ValueError"]
    assert modul._abschnitt(text + text, ID, ()) is None


def test_code_vor_pytest_start_wird_bemerkt(tmp_path, monkeypatch, _projekt):
    import os
    import venv

    p = _projekt(tmp_path)
    env = tmp_path / "umgebung"
    venv.EnvBuilder(with_pip=False, system_site_packages=False).create(env)
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    probe = subprocess.run([str(python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                           check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    site = Path(probe.stdout.strip())
    # Auch ein virtualisierter Eltern-Interpreter: pytest samt Abhaengigkeiten
    # aus dessen vorhandenen site-packages erreichbar machen, ohne echte .pth.
    import site as site_modul
    eltern = [str(Path(pytest.__file__).parent.parent), *site_modul.getsitepackages()]
    code = "import runpy; runpy.run_path(" + repr(str(p / "modul.py")) + ")\n"
    (site / "herkunft_probe.pth").write_text("\n".join(dict.fromkeys(eltern)) + "\n" + code, encoding="utf-8")
    modul = importlib.import_module("fremdes_rot")
    monkeypatch.setattr(modul.sys, "executable", str(python))
    out = _vergleich(p)
    assert out["fremd"] == [] and "Basislauf nicht isoliert" in out["grund"]


def test_abhaengigkeit_im_ignorierten_ordner_zaehlt_nicht(tmp_path, _projekt):
    p = _projekt(tmp_path, dateien={".gitignore": "node_modules/\n"})
    paket = p / "node_modules" / "paket"
    paket.mkdir(parents=True)
    (paket / "package.json").write_text("{}\n", encoding="utf-8")
    out = _vergleich(p)
    assert out["fremd"] == [ID] and not out["grund"]


def test_viele_ignorierte_abhaengigkeiten_brauchen_einen_aufruf(tmp_path, monkeypatch, _projekt):
    p = _projekt(tmp_path, dateien={".gitignore": "node_modules/\n"})
    ordner = ["node_modules/paket %d" % i for i in range(12)]
    for rel in ordner:
        paket = p / rel
        paket.mkdir(parents=True)
        for datei in ("package.json", "package-lock.json"):
            (paket / datei).write_text("{}\n", encoding="utf-8")
    modul = importlib.import_module("fremdes_rot")
    echt = modul.subprocess.run
    aufrufe = []

    def lauf(cmd, **kwargs):
        if "check-ignore" in cmd:
            aufrufe.append((cmd, kwargs))
        return echt(cmd, **kwargs)

    monkeypatch.setattr(modul.subprocess, "run", lauf)
    assert not modul._ignorierte_abhaengigkeit(p)
    assert len(aufrufe) == 1
    cmd, kwargs = aufrufe[0]
    assert "--stdin" in cmd and "-z" in cmd
    assert set(kwargs["input"].split("\0")[:-1]) == {rel + "/" for rel in ordner}
    assert kwargs["input"].endswith("\0")


def test_externer_rahmen_wird_gleich_erkannt(tmp_path):
    modul = importlib.import_module("fremdes_rot")
    repo, checkout = tmp_path / "repo", tmp_path / "temp" / "repo"
    extern = tmp_path / "pakete" / "fehler.py"
    text = "___ test_wert ___\nE   ValueError: rot\n%s:12: ValueError\n"
    kopf = modul._abschnitt(text % extern, ID, (repo, checkout))
    alt = modul._abschnitt(text % "../../pakete/fehler.py", ID, (checkout, repo))
    assert kopf and kopf == alt
    assert modul._abschnitt(text.replace(":12:", ":13:") % extern, ID, (repo, checkout)) != kopf


def test_externer_relativer_rahmen_bricht_vergleich_nicht_ab(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")

    def kein_git(*args):
        raise AssertionError("Externer Rahmen darf Git nicht erreichen")

    monkeypatch.setattr(modul, "_git", kein_git)
    assert not modul._rahmen_geaendert(tmp_path, "basis", ["../pakete/fehler.py:12: ValueError"])


def test_doppelpunkte_im_fehlertext_sind_kein_rahmen(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")

    def kein_git(*args):
        raise AssertionError("Fehlertext ist kein Dateipfad")

    monkeypatch.setattr(modul, "_git", kein_git)
    text = "___ test_wert ___\n>   meldung = '12:30:00'\nE   ValueError: 12:30:00\n"
    abschnitt = modul._abschnitt(text, ID, (tmp_path,))
    assert abschnitt == [">   meldung = '12:30:00'", "E   ValueError: 12:30:00"]
    assert not modul._rahmen_geaendert(tmp_path, "basis", abschnitt)


def test_eingerueckte_quellzeile_ist_kein_rahmen(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")

    def kein_git(*args):
        raise AssertionError("Eingerueckter Quelltext ist kein Dateipfad")

    monkeypatch.setattr(modul, "_git", kein_git)
    for einzug in ("    ", "\t"):
        quelle = einzug + "meldung = 'host:12:wert'"
        text = "___ test_wert ___\n" + quelle + "\n>   assert False\nE   AssertionError\n"
        assert modul._ortszeile(quelle) is None
        abschnitt = modul._abschnitt(text, ID, (tmp_path,))
        assert abschnitt == [">   assert False", "E   AssertionError"]
        assert not modul._rahmen_geaendert(tmp_path, "basis", abschnitt)
    assert modul._ortszeile("tests/test_modul.py:12: AssertionError") is not None


def test_nachbarordner_mit_gleichem_anfang_bleibt(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")
    wurzel = tmp_path / "96"
    monkeypatch.setenv("KS_ROT_ARBEITSBAUM", str(wurzel))
    monkeypatch.setattr(sys, "addaudithook", lambda hook: None)
    namespace = {}
    exec(modul.HERKUNFT_PLUGIN, namespace)
    for pfad in (wurzel.as_posix(), str(wurzel).replace("/", "\\")):
        for suffix in ("2", ".fremd", "_nachbar", "-nachbar"):
            text = pfad + suffix
            assert modul._wurzel_ersetzen(text, wurzel, "<basis>") == text
            assert not namespace["_zeigt"](text)
        for davor, danach in (("", ""), ("", "/datei.py"), ("", "\\datei.py"),
                               ("(", ")"), ("[", "]"), ('"', '"'), ("'", "'"),
                               (" ", " "), ("pfad;", ";weiter"), ("pfad:", ":weiter"),
                               ("", ":12: Fehler"), ("", "\n")):
            text = davor + pfad + danach
            assert modul._wurzel_ersetzen(text, wurzel, "<basis>") == davor + "<basis>" + danach
            assert namespace["_zeigt"](text)
        for davor in ("name", ".", "-", "/", "\\"):
            text = davor + pfad
            assert modul._wurzel_ersetzen(text, wurzel, "<basis>") == text
            assert not namespace["_zeigt"](text)


def test_parameter_mit_bindestrich_bleibt_ganze_id():
    for parameter in ("a - b", "a[b]-c", "a::b - c"):
        nodeid = ID + "[" + parameter + "]"
        text = ("==== short test summary info ====\nFAILED " + nodeid
                + " - ValueError: rot - weiter\nFAILED " + ID
                + " - rot\n==== 2 failed in 0.1s ====\n")
        assert gp._test_vergleich_namen(text, "") == [nodeid, ID]
        # Der Log-Aufrufer behaelt seine bisherige Kuerzung.
        assert gp._test_rot_namen(text, "")[0] == nodeid.split(" - ", 1)[0]
    unklar = "==== short test summary info ====\nFAILED " + ID + "[offen - rot\n"
    assert gp._test_vergleich_namen(unklar, "") == []
    mehrdeutig = ("==== short test summary info ====\nFAILED " + ID
                  + "[a] - b] - rot\n==== 1 failed in 0.1s ====\n")
    assert gp._test_vergleich_namen(mehrdeutig, "") == []


def test_parameter_mit_doppel_doppelpunkt_wird_gefunden(tmp_path):
    modul = importlib.import_module("fremdes_rot")
    xml = tmp_path / "bericht.xml"
    parameter = "[tests/test_anders.py::test_rot]"
    for klasse in ("", "TestModul::"):
        nodeid = "tests/test_modul.py::" + klasse + "test_wert" + parameter
        classname = "tests.test_modul" + (".TestModul" if klasse else "")
        xml.write_text('<testsuite><testcase classname="' + classname
                       + '" name="test_wert' + parameter
                       + '"><failure message="rot"/></testcase></testsuite>', encoding="utf-8")
        assert modul._junit(xml, [nodeid]) == {nodeid: ("failure", "rot")}
        name = klasse.replace("::", ".") + "test_wert" + parameter
        for prefix in ("", "ERROR at setup of ", "ERROR at teardown of "):
            text = ("___ " + prefix + name + " ___\nE   ValueError: rot\n"
                    "tests/test_modul.py:12: ValueError\n")
            assert modul._abschnitt(text, nodeid, ()) == [
                "E   ValueError: rot", "tests/test_modul.py:12: ValueError"]


def test_startabhaengiges_rot_zaehlt(tmp_path, _projekt):
    test = "import modul\n\ndef test_wert():\n    if modul.wert():\n        raise ValueError('rot')\n"
    p = _projekt(tmp_path, "import sys\ndef wert():\n    return sys.flags.no_site\n",
                 "def wert():\n    return 1\n", test)
    out = _vergleich(p)
    assert out["fremd"] == [] and out["eigen"] == [ID]


def test_arbeitsbaum_code_nur_beim_normalen_start_zaehlt(tmp_path, monkeypatch, _projekt):
    # V1/V4: nur der echte normale Start kann den Unterschied zu -S belegen.
    test = "import modul\n\ndef test_wert():\n    modul.wert()\n    raise ValueError('rot')\n"
    code = ("import os, runpy, sys\ndef wert():\n"
            "    if not sys.flags.no_site:\n"
            "        runpy.run_path(os.environ['BELEG_EXTERN'])\n")
    p = _projekt(tmp_path, code, code + "\n# Bau\n", test)
    # Der Pfad wird erst im Test zusammengesetzt, damit die Umgebungs-Umschreibung
    # ihn nicht auf die Basis umleitet. Die geladene Datei liegt im Arbeitsbaum.
    (p / "probe.py").write_text("wert = 1\n", encoding="utf-8")
    extern = tmp_path / "extern.py"
    extern.write_text("import runpy\nrunpy.run_path(" + repr(str(p / "probe.py")) + ")\n", encoding="utf-8")
    monkeypatch.setenv("BELEG_EXTERN", str(extern))
    out = _vergleich(p)
    assert out["fremd"] == [] and "Basislauf nicht isoliert" in out["grund"]


def test_ungekuerzte_namen_und_zustand_leeren(tmp_path, _projekt):
    text = "\n".join("FAILED tests/test_modul.py::test_%d - rot" % i for i in range(60))
    assert len(gp._test_rot_namen(text, "", obergrenze=None)) == 60
    assert len(gp._test_rot_namen(text, "")) == 51
    p = _projekt(tmp_path, GRUEN, GRUEN + "\n# Bau\n")
    out = _knoten(p, test_fremd_rot=[ID])
    assert out["test_fremd_rot"] == []


def test_sqlite_adresse_auf_arbeitsbaum_wird_bemerkt(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")
    wurzel = tmp_path / "96"
    wurzel.mkdir()
    monkeypatch.setenv("KS_ROT_ARBEITSBAUM", str(wurzel))
    hooks = []
    monkeypatch.setattr(sys, "addaudithook", hooks.append)
    namespace = {}
    exec(modul.HERKUNFT_PLUGIN, namespace)
    datenbank = wurzel / "daten bank.db"
    adressen = [
        datenbank.as_uri() + "?mode=ro",
        "file:" + str(datenbank).replace("\\", "/") + "?cache=shared",
        "file://localhost/" + datenbank.as_posix().lstrip("/") + "#anhang",
    ]
    for adresse in adressen:
        namespace["_treffer"].clear()
        hooks[0]("sqlite3.connect", (adresse,))
        assert namespace["_treffer"], adresse
    for adresse in (":memory:", "file::memory:", "file::memory:?cache=shared"):
        namespace["_treffer"].clear()
        hooks[0]("sqlite3.connect", (adresse,))
        assert not namespace["_treffer"], adresse
    namespace["_treffer"].clear()
    hooks[0]("sqlite3.connect", ("file://fremder-rechner/pfad.db",))
    assert namespace["_treffer"]


def test_git_umgebung_auf_arbeitsbaum_wird_bemerkt(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")
    wurzel = tmp_path / "96"
    wurzel.mkdir()
    aussen = tmp_path / "aussen"
    aussen.mkdir()
    nachbar = tmp_path / "962"
    nachbar.mkdir()
    monkeypatch.setenv("KS_ROT_ARBEITSBAUM", str(wurzel))
    hooks = []
    monkeypatch.setattr(sys, "addaudithook", hooks.append)
    namespace = {}
    exec(modul.HERKUNFT_PLUGIN, namespace)
    assert namespace["_zeigt"](wurzel.as_uri())
    assert not namespace["_zeigt"](nachbar.as_uri())
    faelle = [
        ("GIT_DIR", str(wurzel / ".git")),
        ("GIT_WORK_TREE", str(wurzel)),
        ("GIT_INDEX_FILE", str(wurzel / "index")),
        ("GIT_COMMON_DIR", str(wurzel / ".git")),
        ("GIT_OBJECT_DIRECTORY", str(wurzel / "objekte")),
        ("GIT_ALTERNATE_OBJECT_DIRECTORIES",
         str(tmp_path / "fremd") + os.pathsep + str(wurzel / "objekte")),
        ("GIT_CONFIG_GLOBAL", str(wurzel / "gitconfig")),
        ("GIT_WORK_TREE", wurzel.as_uri()),
    ]
    for name, wert in faelle:
        namespace["_prozesse"].clear()
        namespace["_folge"].git = False
        hooks[0]("subprocess.Popen",
                 (None, ["git", "status", "--porcelain"], str(aussen), {name: wert}))
        assert namespace["_prozesse"], name
    namespace["_prozesse"].clear()
    hooks[0]("subprocess.Popen", (
        None, ["git", "status", "--porcelain"], str(aussen), {"GIT_WORK_TREE": str(nachbar)}))
    assert not namespace["_prozesse"]
    namespace["_prozesse"].clear()
    hooks[0]("subprocess.Popen", (
        None, ["git", "status", "--porcelain"], str(aussen), None))
    assert not namespace["_prozesse"]
    namespace["_prozesse"].clear()
    hooks[0]("subprocess.Popen", (
        None, ["git", "clone", wurzel.as_uri()], str(aussen), None))
    assert namespace["_prozesse"]


def test_erzeugter_code_ist_kein_geaenderter_rahmen(tmp_path, monkeypatch):
    modul = importlib.import_module("fremdes_rot")

    def kein_git(*args):
        raise AssertionError("Erzeugter Code ist kein Dateipfad")

    monkeypatch.setattr(modul, "_git", kein_git)
    for rahmen in ("<frozen importlib._bootstrap>", "<string>"):
        text = ("___ test_wert ___\nE   ImportError: fehlt\n"
                + rahmen + ":1387: ImportError\n")
        abschnitt = modul._abschnitt(text, ID, (tmp_path,))
        assert abschnitt == ["E   ImportError: fehlt", rahmen + ":1387: ImportError"]
        assert not modul._rahmen_geaendert(tmp_path, "basis", abschnitt)
        verschoben = modul._abschnitt(text.replace(":1387:", ":1388:"), ID, (tmp_path,))
        assert verschoben != abschnitt
