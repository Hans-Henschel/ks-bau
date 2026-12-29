"""E1-Vertraege: keine Sleeps, keine Lastgeneratoren, keine echten CI-Laeufe.

OS-Grenze im Unitlauf ersetzt; der Windows-Handlevergleich unten prueft echte
Prozesszeiten, aber garantiert keine vollstaendige Windows-Job-Endsumme.
"""
import json
from pathlib import Path
import site
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import testlast_erfassung as m

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Bestandsdatei enthaelt echten Windows-Kindprozessvergleich",
    zustaendig="SYS-PCLAST-01 W3-A4",
)


def help_type_vertrag(text):
    """Prueft echte Ausgabe, nicht nur das HELP-Dict des Erzeugers."""
    lines = text.splitlines()
    families = {line.split("{", 1)[0] for line in lines if not line.startswith("#")}
    headers = []
    for name in sorted(families):
        helps = [line for line in lines if line.startswith(f"# HELP {name} ")]
        types = [line for line in lines if line.startswith(f"# TYPE {name} ")]
        assert len(helps) == len(types) == 1
        description = helps[0].split(" ", 3)[3]
        assert description.strip() and description.isascii()
        assert not any(token in description for token in (*m.RUNNER, "/", "\\"))
        assert not any(char.isdigit() for char in description)
        assert lines.index(helps[0]) + 1 == lines.index(types[0])
        headers.extend((helps[0], types[0]))
    return headers


def test_render_help_je_familie_fest_und_runner_gleich(tmp_path):
    outputs = []
    for runner in m.RUNNER:
        s = store(tmp_path, runner)
        s.beginnen(ident(), 1000)
        s.abfragen(ident(), accounting(), 1001, root_ende=True)
        outputs.append(m.render(s.lesen()))
    assert help_type_vertrag(outputs[0]) == help_type_vertrag(outputs[1])
    assert len(help_type_vertrag(outputs[0])) == 10  # fuenf bekannte Familien
    # Mutation: exakt der L1-Fehler (nur HELP fehlt) muss die Pruefung brechen.
    ohne_help = "\n".join(line for line in outputs[0].splitlines()
                          if not line.startswith("# HELP ")) + "\n"
    with pytest.raises(AssertionError):
        help_type_vertrag(ohne_help)


def ident(creation="creation-A"):
    return dict(erfassung=creation, ci_lauf="lauf", versuch="versuch", teil="teil",
                root_pid=42, creation_time=creation)


def accounting(user=937500, kernel=2031250, active=0):
    # Pilotwerte, E1:67; Integer-100-ns, keine erfundene Messaufloesung.
    return dict(TotalUserTime=user, TotalKernelTime=kernel, TotalProcesses=2,
                ActiveProcesses=active, TotalTerminatedProcesses=0)


def store(tmp_path, runner="ks-mini-test-1"):
    return m.Speicher(tmp_path, runner, "host")


@pytest.mark.parametrize("scrapes", [0, 1])
def test_ende_cpu_auch_ohne_zwei_scrapes(tmp_path, scrapes):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    probes = [s.prom.read_text(encoding="utf-8") for _ in range(scrapes)]
    assert len(probes) == scrapes
    s.abfragen(ident(), accounting(), 1001, root_ende=True)
    assert s.lesen()["user_ticks"] == 937500
    assert s.lesen()["kernel_ticks"] == 2031250
    assert s.lesen()["final"] is True
    assert 'mode="user"} 0.0937500' in s.prom.read_text(encoding="utf-8")
    # Gegenprobe: ohne Exitaccounting waere der Startstand 0, Assert oben rot.
    assert m.render({**s.lesen(), "user_ticks": 0}) != m.render(s.lesen())


def test_zwei_kurzlaeufe_selbe_generation_und_pid_reuse(tmp_path):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    s.abfragen(ident(), accounting(), 1001, root_ende=True)
    s.beginnen(ident("creation-B"), 1002)  # Gleiche PID, andere Identitaet.
    s.abfragen(ident("creation-B"), accounting(), 1003, root_ende=True)
    state = s.lesen()
    assert state["generation"] == 1000
    assert state["user_ticks"] == 1875000
    assert state["kernel_ticks"] == 4062500
    assert not list(tmp_path.glob("*.prev.prom"))
    assert len(list(tmp_path.glob("*.prom"))) == 1
    with pytest.raises(ValueError, match="Identitaetswechsel"):
        s.abfragen(ident(), accounting(), 1004, root_ende=True)


@pytest.mark.parametrize("defekt", ["negativ", "identitaet", "pflichtfeld"])
def test_falsches_accounting_keine_korrektur_oder_defaults(tmp_path, defekt):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    s.abfragen(ident(), accounting(active=1), 1001, root_ende=False)
    vorher = s.state.read_bytes()
    a, i = accounting(), ident()
    if defekt == "negativ":
        a["TotalUserTime"] = 0
    elif defekt == "identitaet":
        i["creation_time"] = "anders"
    else:
        del a["TotalTerminatedProcesses"]
    with pytest.raises((ValueError, KeyError)):
        s.abfragen(i, a, 1002, root_ende=True)
    assert s.state.read_bytes() == vorher


def test_root_vor_enkel_kein_final_und_gap_bleibt(tmp_path):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    s.abfragen(ident(), accounting(active=1), 1001, root_ende=True)
    assert s.lesen()["offen"] is False
    assert s.lesen()["final"] is False
    assert s.lesen()["ActiveProcesses"] == 1
    assert s.lesen()["grund"] == "aktive_kinder_beim_rootende"
    s.beginnen(ident("B"), 1002)
    s.abfragen(ident("B"), accounting(), 1003, root_ende=True)
    assert s.lesen()["gap"] is True
    assert "ks_testbaum_erfassung_vollstaendig{ursprung=\"ci\",runner=\"ks-mini-test-1\"} 0" in m.render(s.lesen())


def test_beobachterausfall_keine_pid_neuoeffnung_oder_doppelzaehlung(tmp_path):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    s.abfragen(ident(), accounting(active=1), 1001, root_ende=False)
    neuer = store(tmp_path)
    neuer.beginnen(ident("B"), 1002)
    assert neuer.lesen()["grund"] == "beobachter_oder_hostausfall"
    neuer.abfragen(ident("B"), accounting(), 1003, root_ende=True)
    assert neuer.lesen()["user_ticks"] == 1875000
    assert neuer.lesen()["gap"]


def test_crash_nach_commit_export_retry_ohne_delta(tmp_path, monkeypatch):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    original = m.os.replace
    def kaputt(src, dst):
        if Path(dst) == s.prom:
            raise PermissionError("Exportgrenze")
        return original(src, dst)
    monkeypatch.setattr(m.os, "replace", kaputt)
    with pytest.raises(PermissionError):
        s.abfragen(ident(), accounting(active=1), 1001, root_ende=False)
    assert s.lesen()["user_ticks"] == 937500
    monkeypatch.setattr(m.os, "replace", original)
    s.publizieren()
    s.abfragen(ident(), accounting(), 1002, root_ende=True)
    assert s.lesen()["user_ticks"] == 937500
    assert not list(tmp_path.glob("*.prev.prom"))


def test_snapshot_fehler_alten_commit_behalten_und_delta_nachtragen(tmp_path, monkeypatch):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    original = m.atomic_write_json
    def kaputt(*args, **kwargs):
        raise OSError("Platte")
    monkeypatch.setattr(m, "atomic_write_json", kaputt)
    with pytest.raises(OSError):
        s.abfragen(ident(), accounting(active=1), 1001, root_ende=False)
    assert s.lesen()["user_ticks"] == 0
    monkeypatch.setattr(m, "atomic_write_json", original)
    s.abfragen(ident(), accounting(), 1002, root_ende=True)
    assert s.lesen()["user_ticks"] == 937500


@pytest.mark.parametrize("defekt", ["fehlt", "beschaedigt", "pflichtfeld"])
def test_nach_vorbetrieb_kein_nullreset(tmp_path, defekt):
    s = store(tmp_path)
    s.beginnen(ident(), 1000)
    if defekt == "fehlt":
        s.state.rename(tmp_path / "gesicherter-originalstand.json")
    elif defekt == "beschaedigt":
        m.atomic_write_text(s.state, "kaputt", caller_hint="test")
    else:
        data = s.lesen()
        del data["generation"]
        m.atomic_write_json(s.state, data, caller_hint="test")
    vorher = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises((ValueError, KeyError)):
        s.beginnen(ident("B"), 1002)
    assert vorher == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


def test_runner_getrennte_dateien_und_statusschema(tmp_path):
    headers = []
    for runner in m.RUNNER:
        s = store(tmp_path, runner)
        s.beginnen(ident(), 1000)
        s.abfragen(ident(), accounting(), 1001, root_ende=True)
        assert set(s.lesen()) == set(m.FELDER)
        text = s.prom.read_text(encoding="utf-8")
        assert text.endswith("\n")
        assert "process_id=" not in text and "erfassung=" not in text
        assert text.count("ks_testbaum_cpu_seconds_total{") == 2
        assert "ks_testbaum_aktiv{ursprung=\"ci\",runner=\"" + runner + "\"} 0" in text
        headers.append(help_type_vertrag(text))
    assert len(list(tmp_path.glob("*.prom"))) == len(m.RUNNER)
    assert headers == [headers[0]] * len(m.RUNNER)


def fake_windows(monkeypatch, tmp_path, *, assign_fehler=False, active=0):
    """Nur OS-Grenze; Accounting/Publikation laufen echt. Kein Schlafen."""
    events = []
    class Handle:
        def __init__(self, name):
            self.name = name
        def Close(self):
            events.append("close_" + self.name)
    root, thread, job = [Handle(n) for n in ("root", "thread", "job")]
    class WinError(Exception):
        pass
    def create(*args):
        events.append("create")
        assert args[0] == sys.executable
        assert args[1] == subprocess.list2cmdline([sys.executable, "-X", "utf8", "-m", "pytest", "@auswahl"])
        assert args[5] == 4 and args[6] is None and args[7] == m.os.getcwd()
        return root, thread, 42, 43
    def assign(j, p):
        assert (j, p) == (job, root)
        events.append("assign")
        if assign_fehler:
            raise WinError("Assign verweigert")
    def query(j, kind):
        assert j is job
        if kind == 9:
            return {"BasicLimitInformation": {"LimitFlags": 0}}
        events.append("accounting")
        return accounting(active=active)
    def resume(t):
        assert t is thread and events[:2] == ["create", "assign"]
        events.append("resume")
        return 1
    def wait(p, ms):
        assert p is root and ms == 15000
        events.append("root_ended")
        return 0
    def limits(j, kind, data):
        assert data["BasicLimitInformation"]["LimitFlags"] == 2048
    def create_job(attributes, name):
        assert attributes is None
        assert isinstance(name, str) and name.startswith("KS-testbaum-")
        assert name[len("KS-testbaum-"):]
        return job
    modules = {
        "pywintypes": SimpleNamespace(error=WinError),
        "win32api": SimpleNamespace(GetStdHandle=lambda kind: kind, STD_INPUT_HANDLE=-10,
                                    STD_OUTPUT_HANDLE=-11, STD_ERROR_HANDLE=-12),
        "win32con": SimpleNamespace(STARTF_USESTDHANDLES=256, CREATE_SUSPENDED=4),
        "win32event": SimpleNamespace(WaitForSingleObject=wait, WAIT_OBJECT_0=0),
        "win32job": SimpleNamespace(CreateJobObject=create_job,
                                    QueryInformationJobObject=query, SetInformationJobObject=limits,
                                    JobObjectExtendedLimitInformation=9, JobObjectBasicAccountingInformation=1,
                                    JOB_OBJECT_LIMIT_BREAKAWAY_OK=2048, AssignProcessToJobObject=assign,
                                    IsProcessInJob=lambda p, j: True),
        "win32process": SimpleNamespace(CreateProcess=create, ResumeThread=resume,
                                        STARTUPINFO=SimpleNamespace,
                                        GetProcessTimes=lambda p: {"CreationTime": SimpleNamespace(isoformat=lambda: "creation-A")},
                                        GetExitCodeProcess=lambda p: 7),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    for key, value in dict(GITHUB_ACTIONS="true", RUNNER_NAME="ks-mini-test-1", GITHUB_RUN_ID="lauf",
                           GITHUB_RUN_ATTEMPT="versuch", TEIL="teil").items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(m.socket, "gethostname", lambda: "host")
    return events


@pytest.mark.parametrize("active", [0, 1])
def test_root_lifecycle_exit_und_keine_nachlaeuferwartezeit(tmp_path, monkeypatch, active):
    events = fake_windows(monkeypatch, tmp_path, active=active)
    rc = m.main(["--runner", "ks-mini-test-1", "--textfile-dir", str(tmp_path), "--",
                 "-X", "utf8", "-m", "pytest", "@auswahl"])
    assert rc == 7
    assert events == ["create", "assign", "resume", "root_ended", "accounting",
                      "close_thread", "close_root", "close_job"]
    state = store(tmp_path).lesen()
    assert state["final"] == (active == 0)
    assert state["ActiveProcesses"] == active


def test_assign_fehler_resume_desselben_roots(tmp_path, monkeypatch, capsys):
    events = fake_windows(monkeypatch, tmp_path, assign_fehler=True)
    monkeypatch.setattr(m.subprocess, "call", lambda cmd: pytest.fail("Doppelstart"))
    assert m.ausfuehren(["-X", "utf8", "-m", "pytest", "@auswahl"], "ks-mini-test-1", str(tmp_path)) == 7
    assert events.count("create") == events.count("resume") == 1
    assert "Assign verweigert" in capsys.readouterr().err


@pytest.mark.parametrize("fehler", [TypeError("None is not a valid string in this context"),
                                  PermissionError("Job verweigert")])
def test_job_api_fehler_startet_test_genau_einmal(tmp_path, monkeypatch, capsys, fehler):
    events = fake_windows(monkeypatch, tmp_path)
    def kaputt(attributes, name):
        raise fehler
    monkeypatch.setattr(sys.modules["win32job"], "CreateJobObject", kaputt)
    calls = []
    monkeypatch.setattr(m.subprocess, "call", lambda cmd: calls.append(cmd) or 7)
    assert m.ausfuehren(["-m", "pytest", "@auswahl"], "ks-mini-test-1", str(tmp_path)) == 7
    assert calls == [[sys.executable, "-m", "pytest", "@auswahl"]]
    assert events == []  # Kein suspendierter Root, keine Messsperre vor dem Teststart.
    assert str(fehler) in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_importfehler_laut_und_test_unveraendert(tmp_path, monkeypatch, capsys):
    fake_windows(monkeypatch, tmp_path)
    monkeypatch.setitem(sys.modules, "win32job", None)
    calls = []
    monkeypatch.setattr(m.subprocess, "call", lambda cmd: calls.append(cmd) or 7)
    assert m.ausfuehren(["-X", "utf8", "-m", "pytest", "@auswahl"], "ks-mini-test-1", str(tmp_path)) == 7
    assert len(calls) == 1
    assert "unbekannt/unvollstaendig" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.prom"))


def test_kein_kanal_ausserhalb_ci(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    calls = []
    monkeypatch.setattr(m.subprocess, "call", lambda cmd: calls.append(cmd) or 7)
    assert m.ausfuehren(["-m", "pytest"], "fremd", str(tmp_path)) == 7
    assert calls == [[sys.executable, "-m", "pytest"]]
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Job-Accounting")
@pytest.mark.schwer(warum_nicht_leichter="Unabhaengige gehaltene Windows-Handles gegen Job-Endsumme",
                     zustaendig="SYS-PCLAST-01 E1")
@pytest.mark.parametrize("scrapes", [0, 1])
def test_windows_gehaltene_handles_nested_ende_cpu(tmp_path, monkeypatch, scrapes):
    # Das Kind importiert nichts, was Prozesse startet: Frueher startete utils
    # ueber platform unter Last cmd.exe als drittes Job-Mitglied
    # (Diagnose 2026-11-13). Die Untergrenze prueft: Kind immer enthalten.
    # Das Kind bekommt die venv-site-packages per site.addsitedir inklusive .pth:
    # hosted liegt pywin32 nur im venv (Lauf 43455586848).
    # Hans' Entscheid 2026-11-13: Obergrenzen bleiben draussen, bis der eine
    # rote Lauf aus 300 aufgeklaert ist.
    # Enkel rechnet 0,5 s eigene Prozesszeit (Auftrag SYS-FIXDIENST-01, Punkt 2),
    # nicht Wanduhr: fehlendes Kind bleibt trotz Accounting-Spielraum erkennbar.
    # Wert 156250 FILETIME-Ticks = 15,625 ms je Zaehler; Quelle: Windows-Messung
    # Lauf 52346896025 (8576 Proben). Job kann dauerhaft einen Schritt weniger
    # als GetProcessTimes melden; Warten hilft nicht. V7: nur diese Messabweichung
    # zulassen, nicht ein ganz fehlendes Kind (eigene Gesamt-CPU unten geprueft).
    ACCOUNTING_SPIELRAUM_TICKS = 156250
    # 30 s (2 x 15 s Plan-Frischefenster) ist nur Test-Haengeschutz, kein
    # Messbeleg, keine Accounting-Toleranz und kein Limit im Produktivadapter.
    import win32event
    import win32job
    import win32process
    from _warten import warte_bis

    warten = win32event.WaitForSingleObject
    abfragen = win32job.QueryInformationJobObject
    root_beendet = False

    def ende_abwarten(*args):
        nonlocal root_beendet
        status = warten(*args)
        if status == win32event.WAIT_OBJECT_0:
            root_beendet = True
        return status

    def endsumme(*args):
        if root_beendet and args[1] == win32job.JobObjectBasicAccountingInformation:
            # Lauf 52362889258: Prozessende kommt vor der Job-Abmeldung.
            # Gegenstand ist die CPU-Endsumme, nicht der Zeitpunkt der Abmeldung.
            # 30 s: vorhandener Haengeschutz, kein Warten im Produkt.
            return warte_bis(
                lambda: (wert if (wert := abfragen(*args))["ActiveProcesses"] == 0 else None),
                deckel_s=30, meldung="Job nach Root-Ende noch aktiv")
        return abfragen(*args)

    monkeypatch.setattr(win32event, "WaitForSingleObject", ende_abwarten)
    monkeypatch.setattr(win32job, "QueryInformationJobObject", endsumme)
    # Die Zwei-Prozess-Fixture braucht echte Interpreter, keine Windows-venv-
    # Redirectoren: deren Handles messen nur den Starter, nicht dessen Kind.
    # Nur Testkonfiguration; Produktiv-Interpreterwahl bleibt unveraendert.
    site_packages = json.dumps([p for p in site.getsitepackages() if Path(p).is_dir()])
    monkeypatch.setattr(sys, "executable", sys._base_executable)
    for key, value in dict(GITHUB_ACTIONS="true", RUNNER_NAME="ks-mini-test-1", GITHUB_RUN_ID="test",
                           GITHUB_RUN_ATTEMPT="test", TEIL="test").items():
        monkeypatch.setenv(key, value)
    evidence = tmp_path / "kind.json"
    imports = '''
import json, site, sys
for pfad in json.loads(sys.argv[2]):
    site.addsitedir(pfad)
import win32api, win32job, win32process
'''
    code = imports + '''
import os, subprocess
inner = win32job.CreateJobObject(None, 'KS-ticket1437-e1-probe-' + str(os.getpid()) + '-inner')
limits = win32job.QueryInformationJobObject(inner, win32job.JobObjectExtendedLimitInformation)
limits['BasicLimitInformation']['LimitFlags'] = win32job.JOB_OBJECT_LIMIT_BREAKAWAY_OK
win32job.SetInformationJobObject(inner, win32job.JobObjectExtendedLimitInformation, limits)
win32job.AssignProcessToJobObject(inner, win32api.GetCurrentProcess())
p = subprocess.Popen([sys.executable, '-c',
    'import time\\nwhile time.process_time() < 0.5:\\n    pass'], stdin=subprocess.DEVNULL)
assert win32job.IsProcessInJob(int(p._handle), inner)
assert p.wait(timeout=30) == 0
t = win32process.GetProcessTimes(int(p._handle))
with open(sys.argv[1], 'w', encoding='utf-8') as f:
    f.write(json.dumps(dict(user=t['UserTime'], kernel=t['KernelTime'])))
inner.Close()
'''
    original = win32process.GetExitCodeProcess
    held = {}
    def exitcode(handle):
        held.update(win32process.GetProcessTimes(handle))
        return original(handle)
    monkeypatch.setattr(win32process, "GetExitCodeProcess", exitcode)
    # Importprobe ausserhalb des Job-Objekts, daher kein drittes Job-Mitglied.
    # 30 s wie beim Enkel oben: nur Test-Haengeschutz, kein Messlimit.
    probe = subprocess.run(
        [sys._base_executable, "-c", imports, str(evidence), site_packages],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30,
    )
    if probe.returncode != 0:
        pytest.fail(f"Basis-Python kann pywin32 trotz site.addsitedir nicht importieren:\n{probe.stderr}")
    # 0/1 Exporter-Ablesungen werden nicht benoetigt: kein Exporter angesprochen.
    assert scrapes in (0, 1)
    assert m.ausfuehren(["-c", code, str(evidence), site_packages], "ks-mini-test-1", str(tmp_path)) == 0
    child = json.loads(evidence.read_text(encoding="utf-8"))
    state = json.loads((tmp_path / "ks_testbaum_ks-mini-test-1.state.json").read_text(encoding="utf-8"))
    # Das Kind ist immer enthalten (Untergrenze). Der fruehere utils-Import
    # startete ueber platform unter Last cmd.exe als drittes Job-Mitglied
    # (Diagnose 2026-11-13); diese Import-Ursache ist hier entfernt.
    # Das Kind bekommt die venv-site-packages per site.addsitedir inklusive .pth:
    # hosted liegt pywin32 nur im venv (Lauf 43455586848).
    # Hans' Entscheid 2026-11-13: Obergrenzen bleiben draussen, bis der eine
    # rote Lauf aus 300 aufgeklaert ist.
    # Lauf 52362889258: auch der Startprozess braucht unter Last mehr CPU.
    # Summen statt relativer Laufzeiten; je Prozess ein Accounting-Schritt
    # pro Zaehler. Keine Obergrenze (Hans' Entscheid oben unveraendert).
    assert child["user"] + child["kernel"] >= 5_000_000  # 0,5 s in FILETIME-Ticks
    assert state["user_ticks"] >= held["UserTime"] + child["user"] - 2 * ACCOUNTING_SPIELRAUM_TICKS
    assert state["kernel_ticks"] >= held["KernelTime"] + child["kernel"] - 2 * ACCOUNTING_SPIELRAUM_TICKS
    assert state["user_ticks"] + state["kernel_ticks"] >= (
        held["UserTime"] + held["KernelTime"] + child["user"] + child["kernel"]
        - 4 * ACCOUNTING_SPIELRAUM_TICKS)
    assert state["ActiveProcesses"] == 0 and state["TotalProcesses"] == 2
