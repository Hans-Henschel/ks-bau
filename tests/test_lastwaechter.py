"""GL-17C: echte Ablaeufe, Systemgrenzen lokal ersetzt, nie Netz/Kommentare."""
from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import psutil
import pytest

import lastwaechter as w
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
    text = w.kommentar(1321, [g])
    assert f"Art {g['art']}, Skript {erwartet}," in text
    assert "GEHEIMER_CODE" not in text and "privat" not in text
    assert "G:\\" not in json.dumps(g) and "C:\\" not in json.dumps(g)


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
    assert len(versuche) == 2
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
    assert len(aufrufe(ziel)) == 2
    for args, nr in zip(aufrufe(ziel), w.ZIELE):
        assert args[:4] == ["issue", "comment", str(nr), "--body"]
        assert args[4].startswith(f"Übergabe von lastwaechter (#3458) an ticket-{nr}:")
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
    assert len(aufrufe(ziel)) == 2
    u.schlafen(w.MELDE_ABSTAND)
    a.schritt()
    assert len(aufrufe(ziel)) == 4
    b = waechter(tmp_path, u)
    assert (10, 1) in b.gemeldet[1321]
    assert b.letzte[1321] == u()
    for _ in range(3):
        u.schlafen(60)
        b.schritt()
    assert len(aufrufe(ziel)) == 4


@pytest.mark.parametrize("modus", ["fehler", "fehlt", "timeout"])
def test_gh_fehler_ueberlebt_und_wiederholung_uebernaechster_takt(
        tmp_path, monkeypatch, modus):
    import ticket_sitzung
    if modus != "fehlt":
        fake_gh(tmp_path, monkeypatch, modus)
    # 0,1 s testet die vorhandene Netzgrenze, keine Produktions-Stoppuhr.
    monkeypatch.setattr(ticket_sitzung, "GH_ZEITLIMIT", 0.1 if modus == "timeout" else 30)
    assert not w._kommentar_senden(1321, "NICHT_PROTOKOLLIEREN", ordner=tmp_path)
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
    assert len(fehler) == 4  # Takt 3 und 5, je zwei Tickets; Takt 4 bleibt ruhig.
    assert [f["zeit"] for f in fehler] == [10120, 10120, 10240, 10240]
    assert w.status(a.ordner, uhr=u) == 0


def test_guard_exception_auch_mit_kaputtem_str(tmp_path, monkeypatch):
    import absender_vormerkung
    class Kaputt(Exception):
        def __str__(self):
            raise ValueError("str kaputt")
    def werfen(*args):
        raise Kaputt()
    monkeypatch.setattr(absender_vormerkung, "vormerken", werfen)
    assert w._kommentar_senden(1321, "geheim", ordner=tmp_path) is False
    assert "Kaputt" in (tmp_path / "lastwaechter.jsonl").read_text()
    monkeypatch.setattr(Path, "mkdir", werfen)
    assert w._kommentar_senden(1321, "geheim", ordner=tmp_path) is False
    assert w._kommentar_senden(1321, "geheim", ordner=tmp_path, uhr=werfen) is False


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
            return ziel.exists() and len(aufrufe(ziel)) == 2
        while not gemeldet() and time.monotonic() - start < 90:
            time.sleep(2)  # Poll-Intervall, kein Schlafen-dann-Assert.
            kerne.append(a.schritt()[0]["kerne"])
        assert gemeldet(), "Probe-Prozess wurde nicht in zwei schweren Takten erkannt; kerne je Takt: %r" % (kerne,)
        g = a.vorher[ident]
        assert ident in a.gemeldet[1321] and ident in a.gemeldet[867]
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
        assert len(aufrufe(ziel)) == 2
        print(json.dumps({"C4_pid": kind.pid, "frei_takte": frei_takte,
                          "frei_kommentare": 2, "ci_takte": b.takt,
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
