"""GL-17C: echte Ablaeufe, Systemgrenzen lokal ersetzt, nie Netz/Kommentare."""
from contextlib import nullcontext
from dataclasses import replace
import inspect
import io
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import urllib.error
import zlib

import psutil
import pytest

import lastwaechter as w
import lastsicht
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="gh-SystemExit/Timeout und C4 brauchen echte lokale Kindprozesse",
    zustaendig="ticket-3458")


@pytest.fixture(autouse=True)
def grenzen(tmp_path, monkeypatch):
    # Fail-closed fuer jeden Test: nie versehentlich das echte gh oder Ablage nutzen.
    monkeypatch.setenv("KS_START_DIR", str(tmp_path / "start"))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path / "textfile"))
    monkeypatch.setenv("KS_GH_BIN", str(tmp_path / "kein_echtes_gh"))
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    (tmp_path / "textfile").mkdir()
    def kein_netz(*args, **kwargs):
        raise AssertionError("Netzgrenze: kein echter Prometheus-Aufruf im Test")
    monkeypatch.setattr(lastsicht.urllib.request, "urlopen", kein_netz)


class Uhr:
    def __init__(self):
        self.zeit = 10000.0

    def __call__(self):
        return self.zeit

    def schlafen(self, sekunden):
        self.zeit += sekunden


class Prozess:
    def __init__(self, pid=10, name="python.exe", cmd=None, eltern=(), cpu=0, start=1):
        self.pid, self.info = pid, {"pid": pid, "name": name}
        self.cmd = cmd if cmd is not None else [name, "arbeit.py"]
        self.eltern, self.cpu, self.start = list(eltern), cpu, start
        self.unlesbar = False

    def name(self):
        return self.info["name"]

    def cmdline(self):
        return self.cmd

    def create_time(self):
        return self.start

    def cpu_times(self):
        return SimpleNamespace(user=self.cpu, system=0)

    def ppid(self):
        return self.eltern[0].pid if self.eltern else 0

    def parents(self):
        if self.unlesbar:
            raise psutil.AccessDenied(self.pid)
        return self.eltern

    def parent(self):
        if self.unlesbar:
            raise psutil.AccessDenied(self.pid)
        return self.eltern[0] if self.eltern else None

    def oneshot(self):
        return nullcontext()


def quelle(prozesse):
    def process_iter(attrs):
        assert attrs == ["pid", "name"]  # kein teurer Voll-Scan
        return iter(prozesse)
    return SimpleNamespace(Process=lambda: Prozess(999, "waechter.exe"),
                           process_iter=process_iter, Error=psutil.Error,
                           AccessDenied=psutil.AccessDenied)


def messen(prozesse, stellen=()):
    return w.scan(prozesse=quelle(prozesse), halter=lambda p: stellen, uhr=lambda: 10)


@pytest.mark.parametrize("name", [*w._MODELL_CLIS, "PYTHON3.EXE", "pytest.exe",
                                  "py.test.exe", "ffmpeg", "llama-server"])
def test_namen(name):
    assert w.kandidat(name)


@pytest.mark.parametrize("name", ["git.exe", "chrome.exe", "Code.exe", "explorer.exe"])
def test_nicht_kandidat(name):
    assert not w.kandidat(name)


@pytest.mark.parametrize("stelle", ["build", "cli_adapter", "helfer", "gegencheck"])
@pytest.mark.parametrize("cmd", [["pytest.exe", "-n", "8"], ["py.test.exe"],
                                 ["python.exe", "-u", "-c", w.EXECNET]])
def test_pytest_nur_enger_halter(stelle, cmd):
    p = Prozess(name=cmd[0], cmd=cmd)
    daten, fehler = messen([p], (stelle,))
    assert not fehler
    assert daten[(10, 1)].art == "pytest"
    assert not daten[(10, 1)].geregelt


@pytest.mark.parametrize("stelle", w.KIND_KREIS)
def test_pytest_enger_halter(stelle):
    p = Prozess(cmd=["python", "-u", "-c", w.EXECNET])
    daten, _ = messen([p], ("build", stelle))
    assert daten[(10, 1)].geregelt


@pytest.mark.parametrize("cmd,erwartet", [
    (["python.exe", r"G:\repo\worker_start.py", "--abgekoppelt"], "worker_start.py"),
    ([r"C:\Program Files\Python\python.exe", "-u", "-B", "-X", "utf8",
      "-W", "ignore", r"G:\Ordner mit Leerzeichen\go_nachpruefung.py", "privat"],
     "go_nachpruefung.py"),
    (["python3", "-IB", "-m", "paket.modul", "privat"], "paket.modul"),
    (["python", "-u", "-c", "print('GEHEIMER_CODE')"], ""),
    (["ffmpeg.exe", "arbeit.py"], ""),
    (["python", "ungueltig!.py"], ""),
    (["python", "-m", "ungueltig-modul"], ""),
    (["python", "-X"], ""),
    (["python", "--unbekannt", "arbeit.py"], ""),
])
def test_skript_etikett_scan_gruppe_kommentar(cmd, erwartet):
    """Naechster Bestandstest prueft Art/Halter, nicht das sichere Skript-Etikett."""
    daten, fehler = messen([Prozess(name=cmd[0], cmd=cmd)])
    assert not fehler
    g = w.gruppieren(daten, {})[(10, 1)]
    assert g["skript"] == erwartet
    assert g["herkunft"] == "unbekannt"
    g["dauer"] = 0
    text = w.kommentar(4101, [g])
    assert f"Art {g['art']}, Skript {erwartet}," in text
    assert "GEHEIMER_CODE" not in text and "privat" not in text
    assert "G:\\" not in json.dumps(g) and "C:\\" not in json.dumps(g)


def test_meldung_nennt_rechner(monkeypatch):
    """Faengt: Meldung ohne Rechnername; leerer/fehlerhafter Hostname wird `unbekannt`."""
    import socket
    monkeypatch.setattr(socket, "gethostname", lambda: "TESTRECHNER")
    assert "(Rechner TESTRECHNER)" in w.kommentar(4101, [])
    monkeypatch.setattr(socket, "gethostname", lambda: "")
    assert "(Rechner unbekannt)" in w.kommentar(4101, [])
    def werfen():
        raise OSError("kein Name")
    monkeypatch.setattr(socket, "gethostname", werfen)
    assert "(Rechner unbekannt)" in w.kommentar(4101, [])


def test_ziel_nur_sammelticket(tmp_path, monkeypatch):
    """Faengt: Meldung an ein anderes Ticket als #4101 (z. B. #1321/#867)."""
    assert w.ZIELE == (4101,)
    ziel = fake_gh(tmp_path, monkeypatch)
    u = Uhr()
    a = waechter(tmp_path, u)
    a.schritt()
    u.schlafen(60)
    a.schritt()
    u.schlafen(60)
    a.schritt()
    assert [args[2] for args in aufrufe(ziel)] == ["4101"]


def test_nachladen_ignoriert_alte_ziele(tmp_path):
    """Faengt: Absturz beim Neustart, wenn das Alt-Protokoll Eintraege an #867/#1321 enthaelt."""
    ordner = tmp_path / "start"
    ordner.mkdir()
    zeilen = [{"ereignis": "gemeldet", "ticket": nr, "zeit": 5000.0, "wurzeln": [[10, 1]]}
              for nr in (867, 1321, 4101)]
    (ordner / "lastwaechter.jsonl").write_text(
        "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    b = w.Waechter(ordner=ordner, scanner=lambda: ({}, []))
    assert set(b.gemeldet) == {4101} and set(b.letzte) == {4101}
    assert (10, 1) in b.gemeldet[4101] and b.letzte[4101] == 5000.0


def test_gewoehnliches_python_unter_build():
    daten, _ = messen([Prozess(cmd=["python", "-c", "print(1)"])], ("build",))
    assert daten[(10, 1)].geregelt
    assert daten[(10, 1)].art == "python"
    assert w.gruppieren(daten, {}) == {}


def test_pytest_vorfahr_schaerft_arbeiter_nach():
    eltern = Prozess(20, "pytest.exe")
    p = Prozess(eltern=[eltern])
    daten, _ = messen([p, eltern], ("build",))
    assert daten[(10, 1)].art == "pytest"
    assert not daten[(10, 1)].geregelt
    assert len(w.gruppieren(daten, {})) == 1


def test_xdist_neun_prozesse_eine_gruppe():
    wurzel = Prozess(20, "pytest.exe")
    kinder = [Prozess(i, cmd=["python", "-u", "-c", w.EXECNET], eltern=[wurzel])
              for i in range(30, 38)]
    daten, _ = messen([wurzel, *kinder])
    alt = {i: replace(m, cpu=m.cpu - 2, zeit=m.zeit - 1) for i, m in daten.items()}
    gruppen = w.gruppieren(daten, alt)
    assert len(gruppen) == 1
    assert gruppen[(20, 1)]["kerne"] == 18


def test_claude_container_und_git_weg():
    claude = Prozess(20, "claude.exe", cpu=120)
    python = Prozess(30, eltern=[claude], cpu=120)
    git = Prozess(40, cmd=["git", "status"])
    daten, _ = messen([claude, python, git])
    assert set(daten) == {(30, 1)}
    g = w.gruppieren(daten, {(30, 1): replace(daten[(30, 1)], cpu=0, zeit=-90)})
    assert g[(30, 1)]["herkunft"] == "claude"
    assert g[(30, 1)]["kerne"] == 1.2


def test_unlesbare_kette_und_halterquelle():
    p = Prozess()
    p.unlesbar = True
    daten, fehler = messen([p])
    assert daten == {}
    assert fehler[0]["ereignis"] == "unlesbar"
    def kaputt(p):
        raise OSError("Nummern-Datei unlesbar")
    daten, fehler = w.scan(prozesse=quelle([Prozess()]), halter=kaputt)
    assert daten == {}
    assert fehler[0]["takt"] is True


def test_pid_wiedervergabe_kein_delta():
    daten, _ = messen([Prozess(start=2, cpu=100)])
    alt = {(10, 1): replace(next(iter(daten.values())), ident=(10, 1), cpu=0, zeit=0)}
    assert w.gruppieren(daten, alt)[(10, 2)]["kerne"] == 0


def test_schwere_muss_aufeinanderfolgen_claude_bleibt_container(tmp_path):
    u = Uhr()
    claude = Prozess(20, "claude.exe")
    kind = Prozess(30, eltern=[claude])
    versuche = []
    def sender(nr, text, **kwargs):
        versuche.append((nr, text))
        return True
    def scanner():
        return w.scan(prozesse=quelle([claude, kind]), halter=lambda p: (), uhr=u)
    a = w.Waechter(ordner=tmp_path, scanner=scanner, sender=sender, uhr=u)
    a.schritt()
    for delta in [120, 0, 120]:
        u.schlafen(100)
        claude.cpu += 120
        kind.cpu += delta
        a.schritt()
        assert not versuche
    u.schlafen(100)
    claude.cpu += 120
    kind.cpu += 120
    g = a.schritt()
    assert len(g) == 1 and g[0]["programm"] == "python"
    assert g[0]["kerne"] == 1.2 and g[0]["schwer"]
    assert len(versuche) == len(w.ZIELE)
    assert all("1 schwere Prozesse" in text and "Herkunft claude" in text
               for _, text in versuche)


def test_eigener_prozess_und_vorfahren_ausgenommen():
    gross = Prozess(40)
    eltern = Prozess(30, eltern=[gross])
    selbst = Prozess(20, eltern=[eltern, gross])
    q = quelle([selbst, eltern, gross])
    q.Process = lambda: selbst
    daten, fehler = w.scan(prozesse=q, halter=lambda p: ())
    assert not daten and not fehler


def fake_gh(tmp_path, monkeypatch, modus="ok"):
    # Echter gh-Aufrufweg, nur das Netzprogramm wird durch ein lokales Skript ersetzt.
    ziel = tmp_path / "gh_aufrufe.jsonl"
    skript = tmp_path / "gh_fake.py"
    skript.write_text(
        "import json,sys,time\nfrom pathlib import Path\n"
        f"with Path({str(ziel)!r}).open('a', encoding='utf-8') as f:\n"
        " f.write(json.dumps(sys.argv[1:])+'\\n')\n"
        + ("time.sleep(5)\n" if modus == "timeout" else "")
        + ("print('fremdes geheimnis', file=sys.stderr)\nsys.exit(1)\n"
           if modus == "fehler" else ""), encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(skript)]))
    return ziel


def aufrufe(ziel):
    return [json.loads(z) for z in ziel.read_text(encoding="utf-8").splitlines()]


def waechter(tmp_path, uhr, *, sender=w._kommentar_senden):
    p = Prozess()
    def scanner():
        p.cpu = 2 * uhr()
        return w.scan(prozesse=quelle([p]), halter=lambda p: (), uhr=uhr)
    return w.Waechter(ordner=tmp_path / "start", scanner=scanner, uhr=uhr,
                     monoton=uhr, eigen_cpu=lambda: 0, sender=sender)


def test_zwei_takte_sammeln_entprellen_und_neustart(tmp_path, monkeypatch):
    ziel = fake_gh(tmp_path, monkeypatch)
    u = Uhr()
    a = waechter(tmp_path, u)
    assert not a.schritt()[0]["schwer"]  # Baseline
    u.schlafen(60)
    assert not a.schritt()[0]["schwer"]  # erst ein CPU-Delta
    assert not ziel.exists()
    u.schlafen(60)
    assert a.schritt()[0]["schwer"]
    assert len(aufrufe(ziel)) == 1
    for args, nr in zip(aufrufe(ziel), w.ZIELE):
        assert args[:4] == ["issue", "comment", str(nr), "--body"]
        assert args[4].startswith(f"Übergabe von lastwaechter (#3458) an ticket-{nr} (Rechner ")
        # GL-17B B9 erlaubt das gepruefte Etikett, weiter nie den Befehl.
        assert "Skript arbeit.py," in args[4]
        assert "python.exe arbeit.py" not in args[4]
    # Neuer Fall innerhalb des Fensters bleibt bis zur naechsten Sammelmeldung offen.
    g = dict(next(iter(a.offen.values()))) if a.offen else {
        "programm": "ffmpeg", "art": "ffmpeg", "skript": "", "kerne": 2, "dauer": 120,
        "herkunft": "shell"}
    a.offen[(11, 2)] = g
    u.schlafen(60)
    a.schritt()
    assert len(aufrufe(ziel)) == 1
    u.schlafen(w.MELDE_ABSTAND)
    a.schritt()
    assert len(aufrufe(ziel)) == 2
    b = waechter(tmp_path, u)
    assert (10, 1) in b.gemeldet[4101]
    assert b.letzte[4101] == u()
    for _ in range(3):
        u.schlafen(60)
        b.schritt()
    assert len(aufrufe(ziel)) == 2


@pytest.mark.parametrize("modus", ["fehler", "fehlt", "timeout"])
def test_gh_fehler_ueberlebt_und_wiederholung_uebernaechster_takt(
        tmp_path, monkeypatch, modus):
    import ticket_sitzung
    if modus != "fehlt":
        fake_gh(tmp_path, monkeypatch, modus)
    # 0,1 s testet die vorhandene Netzgrenze, keine Produktions-Stoppuhr.
    monkeypatch.setattr(ticket_sitzung, "GH_ZEITLIMIT", 0.1 if modus == "timeout" else 30)
    assert not w._kommentar_senden(4101, "NICHT_PROTOKOLLIEREN", ordner=tmp_path)
    log = (tmp_path / "lastwaechter.jsonl").read_text(encoding="utf-8")
    assert '"ereignis": "fehler"' in log
    assert '"typ": "SystemExit"' in log
    assert "NICHT_PROTOKOLLIEREN" not in log
    assert "fremdes geheimnis" not in log
    u = Uhr()
    a = waechter(tmp_path, u)
    w.schleife(a, takt=60, schlafen=u.schlafen, weiter=lambda: a.takt < 5)
    fehler = [json.loads(z) for z in (a.ordner / "lastwaechter.jsonl").read_text(
        encoding="utf-8").splitlines() if json.loads(z)["ereignis"] == "fehler"]
    assert len(fehler) == 2  # Takt 3 und 5, ein Ticket (#4101); Takt 4 bleibt ruhig.
    assert [f["zeit"] for f in fehler] == [10120, 10240]
    assert w.status(a.ordner, uhr=u) == 0


def test_guard_exception_auch_mit_kaputtem_str(tmp_path, monkeypatch):
    import absender_vormerkung
    class Kaputt(Exception):
        def __str__(self):
            raise ValueError("str kaputt")
    def werfen(*args):
        raise Kaputt()
    # W10.3: Guard weiter pruefen, jetzt an der verbliebenen Versandgrenze.
    monkeypatch.setattr(absender_vormerkung, "mit_sitzungsmarke", werfen)
    assert w._kommentar_senden(4101, "geheim", ordner=tmp_path) is False
    assert "Kaputt" in (tmp_path / "lastwaechter.jsonl").read_text()
    monkeypatch.setattr(Path, "mkdir", werfen)
    assert w._kommentar_senden(4101, "geheim", ordner=tmp_path) is False
    assert w._kommentar_senden(4101, "geheim", ordner=tmp_path, uhr=werfen) is False


def test_schleife_langsamer_scan_keine_ueberlappung_status(tmp_path, capsys):
    u = Uhr()
    a = waechter(tmp_path, u)
    scanner = a.scanner
    def langsam():
        u.schlafen(80)
        return scanner()
    a.scanner = langsam
    pausen = []
    w.schleife(a, schlafen=lambda s: pausen.append(s), weiter=lambda: a.takt < 2)
    assert a.takt == 2
    assert pausen == [0, 0]
    herz = json.loads((a.ordner / "lastwaechter_lauf.json").read_text())
    assert herz["scan_dauer"] == 80
    assert herz["eigen_cpu"] == 0
    assert w.status(a.ordner, uhr=u) == 0
    u.schlafen(301)
    assert w.status(a.ordner, uhr=u) == 1
    assert "veraltet" in capsys.readouterr().out
    assert w.status(tmp_path / "fehlt", uhr=u) == 2


def test_taktfehler_keine_alten_meldungen(tmp_path):
    u = Uhr()
    versuche = []
    a = waechter(tmp_path, u, sender=lambda *args, **kw: versuche.append(args))
    a.offen[(1, 1)] = {"programm": "python", "art": "python", "kerne": 2,
                       "dauer": 120, "herkunft": "shell"}
    a.scanner = lambda: ({}, [{"ereignis": "fehler", "takt": True}])
    a.schritt()
    assert not versuche
    assert w.status(a.ordner, uhr=u) == 1


def test_cli_lauf_status(tmp_path, monkeypatch, capsys):
    def schritt(self):
        self.messbar = True
        return []
    monkeypatch.setattr(w.Waechter, "schritt", schritt)
    assert w.main(["lauf"]) == 0
    assert json.loads(capsys.readouterr().out) == {"gruppen": []}
    assert w.main(["status"]) == 2


# Abstand zu Leerlauf 0,0 genuegt fuer die Zwei-Takt-Erkennung; Spinner rund 0,63 Kern (GL-17C Z. 89).
# 0,5 liesse unter -n 2 auf dem 2-Kern-Runner wenig Abstand (ungemessen, Vorsicht).
# Die fruehere CI-Schwellen-Hypothese erklaert nicht die 0,0-Messung: Ursache war der venv-Launcher.
PROBE_SCHWELLE = 0.2  # Kern; Produktions-Schwelle 1,0 bleibt unveraendert.


def test_c4_echte_probe(tmp_path, monkeypatch, capsys):
    """V1: echte CPU/Eltern/Einlass-Sicht ist hier gerade das gepruefte Ziel."""
    import startkoordination as sk
    ziel = fake_gh(tmp_path, monkeypatch)
    # Probe-Werte laut Auftrag: 0,2 Kern (PROBE_SCHWELLE), wenige Sekunden statt Produktion 60 s.
    # 90 s Poll-Deckel nur Test-Haengeschutz; keine Stoppuhr im Produkt.
    # Echter Interpreter statt venv-Launcher: sys.executable ist hosted ein Launcher-Prozess ohne CPU, die Schleife liefe im Kind (CI 47705106799: kerne 0,0).
    kind = subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c", "while True: pass"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, **verborgen_kwargs())
    try:
        ident = (kind.pid, psutil.Process(kind.pid).create_time())
        # Echte Prozess-API, nur das Inventar auf den eigenen Probe-Prozess begrenzt:
        # fremde Last und fremde Programme sind nicht Bestandteil dieser Zusicherung.
        echt = SimpleNamespace(Process=psutil.Process, Error=psutil.Error,
                               AccessDenied=psutil.AccessDenied,
                               process_iter=lambda attrs: iter([psutil.Process(kind.pid)]))
        def scanner():
            p = psutil.Process(kind.pid)
            p.info = {"pid": p.pid, "name": p.name()}
            echt.process_iter = lambda attrs: iter([p])
            return w.scan(prozesse=echt)
        a = w.Waechter(ordner=tmp_path / "start", scanner=scanner, schwelle=PROBE_SCHWELLE)
        start = time.monotonic()
        erstes = a.schritt()
        kerne = []
        assert not erstes[0]["schwer"]
        def gemeldet():
            return ziel.exists() and len(aufrufe(ziel)) == 1
        while not gemeldet() and time.monotonic() - start < 90:
            time.sleep(2)  # Poll-Intervall, kein Schlafen-dann-Assert.
            kerne.append(a.schritt()[0]["kerne"])
        assert gemeldet(), "Probe-Prozess wurde nicht in zwei schweren Takten erkannt; kerne je Takt: %r" % (kerne,)
        g = a.vorher[ident]
        assert ident in a.gemeldet[4101]
        frei_takte = a.takt
        # Neuer Wegwerf-Ordner, gleicher echte Prozess jetzt unter ci-Halter.
        gehalten = tmp_path / "gehalten"
        monkeypatch.setenv("KS_START_DIR", str(gehalten))
        with sk.einlass("ci", "3458", schwelle=1000, einschwing=0,
                        messer=lambda: 0, kind_von=sk.STELLEN):
            b = w.Waechter(ordner=gehalten, scanner=scanner, schwelle=PROBE_SCHWELLE)
            for _ in range(3):
                assert b.schritt() == []
            assert not b.offen
        assert len(aufrufe(ziel)) == 1
        print(json.dumps({"C4_pid": kind.pid, "frei_takte": frei_takte,
                          "frei_kommentare": 1, "ci_takte": b.takt,
                          "ci_kommentare": 0, "cpu_sekunden": g.cpu,
                          "freie_kerne_je_takt": kerne,
                          "dauer_s": time.monotonic() - start}))
    finally:
        kind.terminate()  # Nur der von diesem Test gehaltene eigene Prozessgriff.
        kind.wait(timeout=30)
    assert kind.poll() is not None
    # -s laesst den Zahlen-Beleg fuer den Bau-Bericht sichtbar.
    ausgabe = capsys.readouterr().out
    print(ausgabe)


# GL-43 V1-V6: Programmnamen, keine Aussage ueber den tatsaechlichen Starter.
# Naechste Bestandstests: Skript-Etikett/Claude-Container pruefen keine Kette.
def vorfahren_probe(namen=("bash", "claude", "orca")):
    eltern = None
    for pid, name in reversed(list(enumerate(namen, 100))):
        eltern = Prozess(pid, name, eltern=[eltern] if eltern else [])
    return Prozess(eltern=[eltern] if eltern else [])


def probe_gruppe(p):
    daten, fehler = messen([p])
    assert not fehler
    g = w.gruppieren(daten, {})[(p.pid, p.start)]
    g["dauer"] = 0
    return g


def test_vorfahren_scan_gruppe_kommentar():
    g = probe_gruppe(vorfahren_probe())
    assert g["vorfahren"] == ["bash", "claude", "orca"]
    assert g["herkunft"] == "bash"
    assert "Herkunft bash, Vorfahren bash>claude>orca" in w.kommentar(4101, [g])


def test_vorfahren_tiefe():
    assert probe_gruppe(vorfahren_probe([f"p{i}" for i in range(9)]))["vorfahren"] == [
        f"p{i}" for i in range(6)]


@pytest.mark.parametrize("name,erwartet", [
    ("mit leer", "?"), ("tool;", "?"), ("x" * 25, "?"), ("C:\\pfad\\", "?"),
    ("TOOL.EXE", "tool"), (r"C:\pfad\Tool.EXE", "tool"),
    ("C:/pfad/Tool.EXE", "tool"), ("a_b-1.2", "a_b-1.2")])
def test_vorfahren_namensregel(name, erwartet):
    assert probe_gruppe(vorfahren_probe([name]))["vorfahren"] == [erwartet]


def fund_probe(tmp_path, *, p=None, **kwargs):
    u = Uhr()
    p = vorfahren_probe() if p is None else p
    def scanner():
        p.cpu = 2 * u()
        return w.scan(prozesse=quelle([p]), halter=lambda p: (), uhr=u)
    a = w.Waechter(ordner=tmp_path, scanner=scanner, uhr=u, monoton=u,
                   eigen_cpu=lambda: 0, sender=lambda *args, **kw: True, **kwargs)
    daten, fehler = scanner()
    assert not fehler
    a.vorher = {i: replace(m, cpu=m.cpu - 120, zeit=m.zeit - 60)
                for i, m in daten.items()}
    return a, u


def protokollzeilen(tmp_path):
    return [json.loads(z) for z in (tmp_path / "lastwaechter.jsonl").read_text(
        encoding="utf-8").splitlines()]


def test_vorfahren_nur_im_fund_protokoll(tmp_path):
    a, u = fund_probe(tmp_path)
    assert a.schritt()[0]["vorfahren"] == ["bash", "claude", "orca"]
    u.schlafen(60)
    assert a.schritt()[0]["vorfahren"] == ["bash", "claude", "orca"]
    gruppen = [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "gruppe"]
    assert not gruppen[0]["schwer"] and "vorfahren" not in gruppen[0]
    assert gruppen[1]["schwer"] and gruppen[1]["vorfahren"] == ["bash", "claude", "orca"]
    assert "Vorfahren bash>claude>orca" in w.kommentar(4101, [gruppen[1]])


def test_vorfahren_ohne_eltern():
    g = probe_gruppe(Prozess())
    assert g["vorfahren"] == [] and g["herkunft"] == "unbekannt"
    assert "Vorfahren -" in w.kommentar(4101, [g])


def test_vorfahren_keine_befehle(tmp_path):
    p = vorfahren_probe()
    p.eltern[0].cmd = ["bash.exe", "-c", "GEHEIMER_CODE", "G:\\geheim\\"]
    a, u = fund_probe(tmp_path, p=p)
    a.schritt()
    u.schlafen(60)
    g = a.schritt()[0]
    text = (tmp_path / "lastwaechter.jsonl").read_text() + w.kommentar(4101, [g])
    for verboten in ("GEHEIMER_CODE", "geheim", "bash.exe", '"-c"'):
        assert verboten not in text


# GL-43 W1-W6: faengt Zuordnungs-/Messfehler, nicht verlorene Zeilen ausserhalb
# des Fensters oder zufaellige CRC-Kollisionen (~2^-32 je Mischzeile).
def laufzeile(pid=10, start=1, dateien=4, **extra):
    crc = zlib.crc32(f"{pid}:{start!r}:{dateien}".encode("ascii"))
    return dict(pid=pid, start=start, dateien=dateien, crc=crc, **extra)


def schreibe_laeufe(tmp_path, zeilen):
    (tmp_path / "pytest_laeufe.jsonl").write_bytes(
        b"".join((z if isinstance(z, bytes) else json.dumps(z).encode()) + b"\n"
                 for z in zeilen))


def test_laufzeile_lesen(tmp_path):
    """W1; naechster test_unlesbare_kette_und_halterquelle kennt keine Laufdatei."""
    gut = [laufzeile(), laufzeile(11, 2, 7)]
    schlecht = [b"kaputt", dict(gut[0], pid="text"), dict(gut[0], dateien=True),
                dict(gut[0], text="privat"), dict(gut[0], crc=0),
                {k: v for k, v in gut[0].items() if k != "crc"}]
    schreibe_laeufe(tmp_path, gut + schlecht)
    assert w.laeufe_lesen(tmp_path) == ({(10, 1): 4, (11, 2): 7}, 6)
    a, _ = fund_probe(tmp_path, p=Prozess(name="pytest.exe"))
    a.schritt()
    meldungen = [z for z in protokollzeilen(tmp_path) if z.get("quelle") == "pytest_laeufe"]
    assert len(meldungen) == 1 and meldungen[0]["anzahl"] == 6
    assert "takt" not in meldungen[0]


def test_laufzeile_lesen_nur_ende(tmp_path, monkeypatch):
    """W1b; naechster test_nachladen_ignoriert_alte_ziele liest Meldehistorie."""
    assert w.laeufe_lesen(tmp_path) == ({}, 0)
    assert not (tmp_path / "lastwaechter.jsonl").exists()
    schreibe_laeufe(tmp_path, [laufzeile(1), laufzeile(2), laufzeile(3), laufzeile(3, dateien=8)])
    rest = (tmp_path / "pytest_laeufe.jsonl").read_bytes().splitlines(keepends=True)
    # Fenster beginnt mitten in Zeile 2: keine unlesbar-Zaehlerhoehung dafuer.
    monkeypatch.setattr(w, "LAEUFE_FENSTER", len(b"".join(rest[2:])) + 5)
    assert w.laeufe_lesen(tmp_path) == ({(3, 1): 8}, 0)
    ort = tmp_path / "lesefehler"
    ort.mkdir()
    (ort / "pytest_laeufe.jsonl").mkdir()
    assert w.laeufe_lesen(ort) == ({}, 0)
    fehler = protokollzeilen(ort)
    assert len(fehler) == 1
    assert fehler[0]["ereignis"] == "fehler" and fehler[0]["quelle"] == "pytest_laeufe"


def test_laufzeile_mischzeile_verworfen(tmp_path):
    """W1c: falsche CRC wird gefangen, nicht der 32-Bit-Kollisionsrestfall."""
    a, b = laufzeile(11, 1, 4), laufzeile(12, 2, 7)
    misch = dict(a, dateien=7)
    schreibe_laeufe(tmp_path, [a, b, misch])
    assert w.laeufe_lesen(tmp_path) == ({(11, 1): 4, (12, 2): 7}, 1)
    schreibe_laeufe(tmp_path, [misch])
    laeufe, unlesbar = w.laeufe_lesen(tmp_path)
    assert laeufe == {} and unlesbar == 1
    daten, _ = messen([Prozess(11, name="pytest.exe")])
    g = w.gruppieren(daten, {}, laeufe)[(11, 1)]
    assert "testdateien" not in g
    assert "Testdateien ?" in w.kommentar(4101, [dict(g, dauer=0)])


def test_testdateien_je_gruppenmitglied():
    """W2; naechster test_xdist_neun_prozesse_eine_gruppe summiert nur CPU."""
    p = Prozess(10, name="pytest.exe")
    kinder = [Prozess(i, eltern=[p]) for i in (11, 12)]
    daten, _ = messen([p, *kinder])
    def gruppe(laeufe):
        return w.gruppieren(daten, {}, laeufe)[(10, 1)]
    assert gruppe({(11, 1): 4})["testdateien"] == 4
    assert "testdateien" not in gruppe({(11, 2): 4})
    assert gruppe({(11, 1 + w.startkoordination.START_TOLERANZ / 2): 4})["testdateien"] == 4
    assert gruppe({(11, 1): 4, (12, 1): 7})["testdateien"] == 7


def test_gesamtlast_testdateien_nur_im_fund_protokoll(tmp_path):
    """W3; naechster test_vorfahren_nur_im_fund_protokoll kennt keine Messfelder."""
    schreibe_laeufe(tmp_path, [laufzeile()])
    a, u = fund_probe(tmp_path, p=Prozess(name="pytest.exe"), last=lambda: 91.2)
    g1 = a.schritt()[0]
    u.schlafen(60)
    g2 = a.schritt()[0]
    assert "gesamtlast" not in g1 and g1["testdateien"] == 4
    assert g2["gesamtlast"] == 91.2 and g2["testdateien"] == 4
    zeilen = [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "gruppe"]
    assert not ({"vorfahren", "gesamtlast", "testdateien"} & zeilen[0].keys())
    assert zeilen[1]["gesamtlast"] == 91.2 and zeilen[1]["testdateien"] == 4


def test_gesamtlast_nur_bei_schwerer_gruppe(tmp_path):
    """W3b; naechster test_schwere_muss_aufeinanderfolgen prueft nur Meldefreigabe."""
    aufrufe = []
    a, u = fund_probe(tmp_path, last=lambda: aufrufe.append(1) or 91.2)
    scan = a.scanner
    def zwei():
        daten, fehler = scan()
        m = next(iter(daten.values()))
        daten[(11, 1)] = replace(m, ident=(11, 1))
        return daten, fehler
    a.scanner = zwei
    m = next(iter(a.vorher.values()))
    a.vorher[(11, 1)] = replace(m, ident=(11, 1))
    assert all("gesamtlast" not in g for g in a.schritt()) and not aufrufe
    u.schlafen(60)
    gruppen = a.schritt()
    assert len(gruppen) == 2 and all(g["schwer"] for g in gruppen)
    assert aufrufe == [1] and all(g["gesamtlast"] == 91.2 for g in gruppen)
    a.scanner = lambda: ({}, [])
    assert a.schritt() == [] and aufrufe == [1]


def test_kommentar_gesamtlast_testdateien():
    """W4; naechster test_skript_etikett_scan_gruppe_kommentar prueft nur Etikett."""
    g = dict(probe_gruppe(vorfahren_probe()), art="pytest", gesamtlast=91.2, testdateien=4)
    assert w.kommentar(4101, [g]).endswith(", Gesamtlast 91.2 %, Testdateien 4")
    assert w.kommentar(4101, [dict(g, art="python")]).endswith(", Gesamtlast 91.2 %")
    assert "Testdateien" not in w.kommentar(4101, [dict(g, art="python")])
    del g["testdateien"]
    g["gesamtlast"] = None
    assert w.kommentar(4101, [g]).endswith(", Gesamtlast ?, Testdateien ?")


@pytest.mark.parametrize("fehlerklasse", [OSError, ValueError])
def test_gesamtlast_aufruf_und_fehler(tmp_path, fehlerklasse):
    """W5; naechster test_gh_fehler_ueberlebt prueft Versand statt Lastquelle."""
    ereignisse = []
    def last():
        ereignisse.append("last")
        raise fehlerklasse("GEHEIMER_QUELLTEXT")
    a, u = fund_probe(tmp_path, last=last)
    scanner = a.scanner
    def scan():
        ereignisse.append("scan")
        return scanner()
    a.scanner = scan
    assert not ereignisse
    assert "gesamtlast" not in a.schritt()[0] and ereignisse == ["scan"]
    u.schlafen(60)
    g = a.schritt()[0]
    assert ereignisse == ["scan", "scan", "last"]
    assert g["gesamtlast"] is None and "Gesamtlast ?" in w.kommentar(4101, [g])
    fehler = [z for z in protokollzeilen(tmp_path) if z.get("quelle") == "gesamtlast"]
    assert len(fehler) == 1 and fehler[0]["typ"] == fehlerklasse.__name__
    assert "GEHEIMER_QUELLTEXT" not in (tmp_path / "lastwaechter.jsonl").read_text()


def test_gesamtlast_lesen_prometheus():
    """W5b; kein vorhandener Test fuer diesen Wrapper (rg gesamtlast tests/)."""
    aufrufe = []
    def antwort(wert="91.2", name="host_cpu_prozent"):
        def oeffner(url, *, timeout):
            aufrufe.append(timeout)
            daten = {"status": "success", "data": {"result": [
                {"metric": {"ks_wert": name}, "value": [1, wert]}]}}
            return io.BytesIO(json.dumps(daten).encode())
        return oeffner
    assert w.gesamtlast_lesen(oeffner=antwort()) == 91.2
    assert aufrufe == [lastsicht.HTTP_TIMEOUT_SEKUNDEN]
    def kaputt(*args, **kwargs):
        raise urllib.error.URLError("Probe")
    for oeffner in (kaputt, antwort(name="andere"), antwort("nan"), antwort("101")):
        with pytest.raises(OSError):
            w.gesamtlast_lesen(oeffner=oeffner)


def test_waechter_standard_ohne_last_kein_netz(tmp_path):
    """W5c; naechster test_cli_lauf_status ersetzt schritt, erreicht Quelle nicht."""
    a, u = fund_probe(tmp_path)
    for _ in range(2):
        g = a.schritt()[0]
        assert "gesamtlast" not in g
        u.schlafen(60)
    assert not any(z.get("quelle") == "gesamtlast" for z in protokollzeilen(tmp_path))
    assert "Gesamtlast ?" in w.kommentar(4101, [g])
    assert inspect.getsource(w.schleife).count("last=gesamtlast_lesen") == 1
    assert inspect.getsource(w.main).count("last=gesamtlast_lesen") == 1


def test_netz_wache_greift():
    """W5d; naechster test_waechter_standard_ohne_last_kein_netz faengt kein Versehen."""
    with pytest.raises(AssertionError, match="Netzgrenze"):
        w.gesamtlast_lesen()


def test_laufzeile_nur_zahlen_im_protokoll(tmp_path):
    """W6; naechster test_vorfahren_keine_befehle schuetzt eine andere Quelle."""
    schreibe_laeufe(tmp_path, [laufzeile(text="GEHEIMER_PFAD_UND_BEFEHL")])
    a, u = fund_probe(tmp_path, p=Prozess(name="pytest.exe"))
    a.schritt()
    u.schlafen(60)
    g = a.schritt()[0]
    assert "GEHEIMER_PFAD_UND_BEFEHL" not in (
        (tmp_path / "lastwaechter.jsonl").read_text() + w.kommentar(4101, [g]))
    assert "testdateien" not in g
