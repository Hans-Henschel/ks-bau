"""#3236 E22: echte Datei-Sperre und nur lauf-eigene Nachfahren aufraeumen.

V1: echte Prozesse sind hier das Pruefziel (OS-Dateisperre/Job-Vererbung).
Test-Kappe 10 s: H6/H2, nur Schutz gegen haengende Wegwerf-Prozesse; kein
neues Zeitlimit im Produkt. 0.01 s ist nur der Test-Puls fuer den Handshake.
"""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402

from _prozess import LEBT, TOT, griffe_bis_testende, halte, halte_kopie
from _warten import warte_bis

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Kindprozesse mit echter Windows-Dateisperre und Job-Vererbung "
                         "sind der Kern der Abnahme (E22: gesperrte Datei im Werkstueck ergibt "
                         "INFRA und nicht Inhalt); ohne echte Prozesse/Datei-Sperre nicht pruefbar",
    zustaendig="#3236",
)


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import build
    import eskalation
    import graph_prototype_w_graph2 as graph
    import ticket_sitzung as ts

    # Echte OS-Grenze, keine Attrappe: nur nichtinteraktiv, mit Test-Kappe und
    # ohne Fenster (letzte creationflags-Quelle beweisbar, scripts/start_hilfe.py).
    def begrenzt(*args, **kw):
        kw.setdefault("timeout", 10)
        kw.setdefault("stdin", subprocess.DEVNULL)
        # Vorhandene Flags erhalten, aber nur einmal und beweisbar verborgen weitergeben.
        flags = kw.pop("creationflags", 0)
        return subprocess.run(*args, **kw, **verborgen_kwargs(flags))

    def mitlaufend(*args, **kw):
        # Kurze Wegwerf-Skripte am echten E7-Startweg, ohne zusaetzliches Zeitlimit.
        kw.setdefault("stdin", subprocess.DEVNULL)
        flags = kw.pop("creationflags", 0)
        return subprocess.Popen(*args, **kw, **verborgen_kwargs(flags))

    monkeypatch.setattr(graph, "subprocess", SimpleNamespace(run=begrenzt))
    monkeypatch.setattr(ts, "subprocess", SimpleNamespace(
        run=begrenzt, Popen=mitlaufend,
        PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT, DEVNULL=subprocess.DEVNULL))
    # Maschinenlast ist nicht Gegenstand dieses Tests (sonst fremder Zustand).
    monkeypatch.setattr(graph.startkoordination, "einlass", lambda *a, **k: contextlib.nullcontext())
    return SimpleNamespace(build=build, esk=eskalation, graph=graph, ts=ts)


# Zweiter Prozess haelt eine echte Windows-Dateisperre ohne Freigaberechte.
SPERRER = r'''
import ctypes, sys
from ctypes import wintypes
k = ctypes.WinDLL("kernel32", use_last_error=True)
k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                         wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
k.CreateFileW.restype = wintypes.HANDLE
k.CloseHandle.argtypes = [wintypes.HANDLE]
# Win32 GENERIC_READ, share=0, OPEN_EXISTING; Befund 140: gesperrtes Werkstueck.
h = k.CreateFileW(sys.argv[1], 0x80000000, 0, None, 3, 0, None)
if h == wintypes.HANDLE(-1).value:
    raise ctypes.WinError(ctypes.get_last_error())
try:
    print("ready", flush=True)
    sys.stdin.buffer.read(1)
finally:
    k.CloseHandle(h)
'''


@pytest.fixture
def sperrprojekt(tmp_path):
    if os.name != "nt":
        pytest.skip("bewusst: Echte Windows-Dateisperre/ExitProcess-DWORD nur unter Windows")
    driver = tmp_path / "sperre.py"
    driver.write_text(
        "import ctypes, os, subprocess, sys\n"
        "from pathlib import Path\n"
        "p = Path('gesperrt.node')\np.write_bytes(b'werkstueck')\n"
        f"kind = subprocess.Popen([sys.executable, '-c', {SPERRER!r}, str(p.resolve())], "
        "stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)\n"
        "rc = 0\n"
        "try:\n"
        "    assert kind.stdout.readline().strip() == 'ready'\n"
        "    try:\n"
        "        os.unlink(p)\n"
        "    except PermissionError as exc:\n"
        "        print('EPERM: unlink file: ' + str(exc), flush=True)\n"
        "        rc = 4294963248  # libuv -4048, Befund 140\n"
        "    else:\n"
        "        raise AssertionError('Echte Windows-Dateisperre fehlt')\n"
        "finally:\n"
        "    kind.communicate(input='x', timeout=10)\n"
        "ctypes.windll.kernel32.ExitProcess(rc)\n", encoding="utf-8")
    (tmp_path / "ks-projekt.json").write_text(
        json.dumps({"test": ["python", str(driver)]}), encoding="utf-8")
    return tmp_path


def test_echte_sperre_graph_infra(module, sperrprojekt):
    erg = module.graph._test_node_projekt({}, sperrprojekt, "test-commit")
    assert erg["test_returncode"] == 4294963248
    assert any("EPERM" in z for z in erg["test_output_tail"])
    assert module.esk.classify(erg, quelle="test") is module.esk.Situation.TEST_INFRA
    entscheid = module.esk.entscheide(erg, quelle="test")
    assert entscheid.zaehler == "infra"
    assert entscheid.achse == "keine"
    assert entscheid.ziel == "testen"
    assert "TEST_INFRA" in module.graph._WERKZEUG_AUSFALL_SITUATIONEN
    erg["versuche_infra"] = module.esk.DEFAULT_POLICY["max_infra_versuche"]
    ende = module.esk.entscheide(erg, quelle="test")
    assert ende.abbruch and ende.zaehler == "infra"


def test_echte_sperre_landen_live(module, sperrprojekt, capfd):
    text = module.ts._fremd_tests(sperrprojekt)
    assert "ABBRUCH (INFRA)" in text
    assert "kein Code-Fehler" in text
    assert "uebrig gebliebene Prozesse pruefen" in text
    assert "EPERM" in capfd.readouterr().out  # nicht durch Erfassung verschluckt


def test_erste_inhaltspanne_nach_zwei_sperren_bleibt_stufe_eins(module, monkeypatch):
    # Nur die Git-Systemgrenze ersetzen; Knoten, Klassifikation, Fingerabdruck,
    # Entscheidung und Fortschreiben von Historie/Zaehlern bleiben echt.
    monkeypatch.setattr(module.graph, "_current_head_sha", lambda *_: "test-commit")
    state = {
        "welle_id": "TEST-E22-infra-stufe",
        "eskalation_aktiv": True,
        "build_cli": "test-cli",
        "build_model": "test-model",
        "letzte_quelle": "test",
        "test_commit_sha": "test-commit",
        "test_returncode": 4294963248,
        "test_output_tail": ["EPERM: operation not permitted, unlink file"],
    }
    for _ in range(2):
        state.update(module.graph.eskalation_node(state))
        assert state["eskalation_log"][-1]["situation"] == "TEST_INFRA"
        assert state["naechstes_ziel"] == "testen"
        assert not state.get("abbruch_grund")
    assert state["versuche_infra"] == 2
    assert len(state["fingerprint_historie"]) == 2

    state.update(test_returncode=1, test_output_tail=["AssertionError: 2 != 1"])
    state.update(module.graph.eskalation_node(state))
    entscheid = state["eskalation_log"][-1]
    assert entscheid["situation"] == "TEST_ROT"
    assert state["stufe"] == 1, entscheid
    assert state["naechstes_ziel"] == "bauen"
    assert entscheid["achse"] == "keine"
    assert not state.get("bau_wechsel_ausschluss")
    assert not state.get("modell_wechsel")
    assert state["versuche_inhalt"] == 1

    # Die Reparatur darf echte Inhalts-Wiederholungen nicht entwaffnen.
    state.update(module.graph.eskalation_node(state))
    assert state["stufe"] == 2
    assert state["eskalation_log"][-1]["achse"] == "modell"
    assert state["bau_wechsel_ausschluss"]["model"] == "test-model"


@pytest.mark.parametrize("stufe", [0, 1, 2])
def test_sperren_erhalten_vorhandene_stufe_und_infra_budget(module, stufe):
    state = {"stufe": stufe, "test_returncode": -4048}
    for _ in range(module.esk.DEFAULT_POLICY["max_infra_versuche"]):
        entscheid = module.esk.entscheide(state, quelle="test")
        assert entscheid.neue_stufe == stufe
        assert entscheid.ziel == "testen" and not entscheid.abbruch
        state["fingerprint_historie"] = [entscheid.fingerprint]
        state["stufe"] = entscheid.neue_stufe
        state["versuche_infra"] = state.get("versuche_infra", 0) + 1
    ende = module.esk.entscheide(state, quelle="test")
    assert ende.abbruch
    assert "max_infra_versuche" in ende.grund


def test_gewoehnlich_rot_bleibt_inhalt(module, tmp_path):
    (tmp_path / "ks-projekt.json").write_text(
        json.dumps({"test": ["python", "-c", "raise SystemExit(1)"]}), encoding="utf-8")
    erg = module.graph._test_node_projekt({}, tmp_path, "test-commit")
    assert erg["test_returncode"] == 1
    assert module.esk.classify(erg, quelle="test") is module.esk.Situation.TEST_ROT
    assert module.esk.entscheide(erg, quelle="test").zaehler == "inhalt"
    assert module.ts._fremd_tests(tmp_path) == (
        "ABBRUCH: Projekt-Testlauf ist rot (Exit 1) - nicht gelandet.")


@pytest.mark.parametrize("rc,tail,infra", [
    (-4048, [], True), (4294963248, [], True),
    (1, ["EPERM: unlink"], False), (1, ["EBUSY: resource busy"], False),
    (1, ["EPERM: operation not permitted, unlink 'C:/werk/gesperrt.node'"], False),
    (1, ["EBUSY: resource busy or locked, rename 'C:/werk/gesperrt.node'"], False),
    (1, ["npm error code EPERM"], False), (1, ["npm ERR! code EPERM"], False),
    (1, ["FAILED tests/test_permissions.py::test_error[EPERM] - AssertionError: 2 != 1"], False),
    (1, ["FAILED tests/test_permissions.py::test_error[EBUSY] - AssertionError: 2 != 1"], False),
    (1, ["AssertionError: expected EPERM or EBUSY for file"], False),
    (1, ["EPERM: operation not permitted", "unlink 'C:/werk/gesperrt.node'"], False),
    (1, ["EBUSY: resource busy or locked"], False),
    (1, ["errno -4048"], False), (1, ["operation not permitted, unlink file"], False),
    (1, ["AssertionError: EPERM: operation not permitted, unlink 'datei'"], False),
    (1, ["AssertionError: EBUSY: resource busy or locked, rename 'datei'"], False),
    (1, ["AssertionError: expected 'npm error code EPERM'"], False),
    (1, ["AssertionError: expected errno -4048"], False),
    (1, ["AssertionError: operation not permitted, unlink file"], False),
    (1, ["operation not permitted by assertion"], False),
    (0, ["EPERM in a passing test name"], False),
])
def test_sperr_belege_und_grenzen(module, rc, tail, infra):
    erg = {"test_returncode": rc, "test_output_tail": tail}
    erwartet = (module.esk.Situation.TEST_INFRA if infra else
                module.esk.Situation.GRUEN if rc == 0 else module.esk.Situation.TEST_ROT)
    assert module.esk.classify(erg, quelle="test") is erwartet


@pytest.mark.parametrize("plattform", ["nt", "posix"])
def test_echter_baustart_raeumt_nur_eigenen_enkel(module, tmp_path, monkeypatch, capsys, plattform):
    if os.name != plattform:
        pytest.skip("bewusst: Windows-Job nur unter Windows" if plattform == "nt" else "bewusst: POSIX-Session nur auf POSIX")
    build = module.build
    pid_datei = tmp_path / "enkel.json"
    ack = tmp_path / "ack"
    adapter = tmp_path / "adapter.py"
    adapter.write_text(
        "import json, subprocess, sys, time\nfrom pathlib import Path\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], "
        "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        f"Path({str(pid_datei)!r}).write_text(json.dumps(p.pid))\n"
        "grenze = time.monotonic() + 10\n"
        f"while not Path({str(ack)!r}).exists():\n"
        "    if time.monotonic() > grenze: raise RuntimeError('Handshake fehlt')\n"
        "    time.sleep(0.01)\n"
        "print(json.dumps({'raw_output': 'fertig', 'meta': {'returncode': 0}}))\n",
        encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("kein Modell-Aufruf", encoding="utf-8")
    monkeypatch.setattr(build, "_CLI_ADAPTER", adapter)
    # Reale Warte-/Start-/Aufraeum-Kette; nur Test-Takt und Handshake injizieren.
    warte = build.adapter_puls.warte_beobachtet
    griffe = []

    def tick(_):
        if not griffe and pid_datei.exists():
            pid = json.loads(pid_datei.read_text())
            if os.name == "nt":
                import _winapi
                # Eigener Enkel; SYNCHRONIZE|PROCESS_TERMINATE fuer Fehler-Teardown.
                handle = _winapi.OpenProcess(0x100001, False, pid)
                try:
                    griff = halte_kopie(handle)
                finally:
                    _winapi.CloseHandle(handle)
            else:
                griff = halte(pid)
            assert griff.zustand() == LEBT, griff.meldung()
            griffe.append(griff)
            ack.touch()

    def schnell(*a, **kw):
        kw.update(on_tick=tick, intervall=0.01)
        return warte(*a, **kw)

    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", schnell)
    with griffe_bis_testende():
        fremd = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, **verborgen_kwargs())
        try:
            fremd_griff = halte(fremd.pid)
            erg = build.run_adapter("test", "test", prompt, 10)
            assert erg["adapter_exit"] == 0, erg
            assert erg["raw_output"] == "fertig"
            assert len(griffe) == 1
            warte_bis(lambda: griffe[0].zustand() == TOT, 10, griffe[0].meldung())
            assert fremd_griff.zustand() == LEBT, fremd_griff.meldung()
            ausgabe = capsys.readouterr().err
            assert "Restprozesse" in ausgabe
            assert "INFRA:" not in ausgabe, ausgabe
        finally:
            # Nur der vor dem Lauf selbst gestartete Fremd-Prozess am Popen-Griff.
            fremd.kill()
            fremd.wait(timeout=10)
            for griff in griffe:
                if griff.zustand() == LEBT:
                    assert griff.beenden(10000) == TOT, griff.meldung()


def test_job_grenzenfehler_wird_laut(module, capsys):
    class DefekterJob:
        geschlossen = False

        def aktive(self):
            raise OSError("Query kaputt")

        def beenden(self):
            raise OSError("Terminate kaputt")

        def schliessen(self):
            self.geschlossen = True

    job = DefekterJob()
    module.build._bau_aufraeumen(None, job)
    assert job.geschlossen
    text = capsys.readouterr().err
    assert "Job-Zaehlung fehlgeschlagen" in text
    assert "Job-Beenden fehlgeschlagen" in text


@pytest.mark.skipif(os.name != "nt", reason="Job-Anlegen/Zuweisen ist Windows-OS-Grenze")
@pytest.mark.parametrize("fehler", ["Anlegen", "Zuweisen"])
def test_job_startfehler_bau_faehrt_laut_weiter(module, tmp_path, monkeypatch, capsys, fehler):
    build = module.build
    original = build._bau_job

    def kaputt(*a):
        raise OSError("absichtlicher OS-Grenzfehler")

    def job_bauen():
        if fehler == "Anlegen":
            return kaputt()
        job = original()
        monkeypatch.setattr(job, "zuweisen", kaputt)
        return job

    adapter = tmp_path / "adapter.py"
    adapter.write_text(
        "import json\nprint(json.dumps({'raw_output':'weiter', 'meta':{'returncode':0}}))\n",
        encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("OS-Grenztest", encoding="utf-8")
    monkeypatch.setattr(build, "_CLI_ADAPTER", adapter)
    monkeypatch.setattr(build, "_bau_job", job_bauen)
    warte = build.adapter_puls.warte_beobachtet

    def schnell(*a, **kw):
        return warte(*a, **dict(kw, intervall=0.01))

    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", schnell)
    erg = build.run_adapter("test", "test", prompt, 10)
    assert erg["adapter_exit"] == 0, erg
    assert erg["raw_output"] == "weiter"
    text = capsys.readouterr().err
    assert "INFRA: Job-" + fehler + " fehlgeschlagen" in text
    assert "Bau ohne Job-Schutz" in text
