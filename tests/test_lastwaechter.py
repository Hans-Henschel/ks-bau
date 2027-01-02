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
import threading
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
    # Neue Plattengrenze stets lokal ersetzen, auch fuer die alten CPU-Tests.
    monkeypatch.setattr(w, "platz_lesen", lambda: SimpleNamespace(
        free=500 * 10**9, total=1024 * 10**9), raising=False)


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
        self.rss, self.vms, self.mem_unlesbar = 0, 0, False  # GL-45: Speicher-Attrappe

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

    def memory_info(self):
        if self.mem_unlesbar:
            raise psutil.AccessDenied(self.pid)
        return SimpleNamespace(rss=self.rss, vms=self.vms)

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


def _meldung(pid, zeit):
    return json.dumps({"ereignis": "gemeldet", "ticket": 4101, "zeit": zeit, "wurzeln": [[pid, 1]]})


NULLEN = "\0" * 64


@pytest.mark.parametrize("ende,erwartet", [
    (NULLEN, {10}),
    (NULLEN + _meldung(20, 6000.0) + "\n", {10, 20}),
    ('{"ereignis": "gemel' + NULLEN, {10}),
    (NULLEN + "\n" + NULLEN + _meldung(20, 6000.0) + "\n", {10, 20}),
], ids=["nullen_am_ende", "zeile_nach_nullen", "abgerissen_vor_nullen", "zwei_nullzeilen"])
def test_nachladen_uebersteht_nullzeichen_nach_absturz(tmp_path, capsys, ende, erwartet):
    """Faengt: kein Start mehr, weil Windows nach einem Absturz Nullzeichen hinterlaesst."""
    ordner = tmp_path / "start"
    ordner.mkdir()
    datei = ordner / "lastwaechter.jsonl"
    datei.write_text(_meldung(10, 5000.0) + "\n" + ende, encoding="utf-8")
    vorher = datei.read_bytes()
    b = w.Waechter(ordner=ordner, scanner=lambda: ({}, []))
    assert {pid for pid, _ in b.gemeldet[4101]} == erwartet
    assert b.letzte[4101] == (6000.0 if 20 in erwartet else 5000.0)
    meldungen = [z for z in capsys.readouterr().err.splitlines() if "Nullzeichen" in z]
    anzahl = 2 if ende.count("\n") == 2 else 1
    assert len(meldungen) == 1 and f"in {anzahl} Zeile(n)" in meldungen[0]
    assert datei.read_bytes() == vorher


@pytest.mark.parametrize("zeile", ['{"ereignis": "gemel\n', NULLEN + "kaputt\n"],
                         ids=["ohne_nullzeichen", "kaputt_hinter_nullen"])
def test_nachladen_bricht_bei_kaputter_zeile_weiter_laut_ab(tmp_path, zeile):
    """Faengt: die Nullzeichen-Ausnahme verschluckt auch andere kaputte Zeilen."""
    ordner = tmp_path / "start"
    ordner.mkdir()
    (ordner / "lastwaechter.jsonl").write_text(
        _meldung(10, 5000.0) + "\n" + zeile, encoding="utf-8")
    with pytest.raises(RuntimeError, match="Meldehistorie unlesbar"):
        w.Waechter(ordner=ordner, scanner=lambda: ({}, []))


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
    # #3236: _gh meldet HTTP-Fehler seit E9 als benannten GitHubAbfrageFehler;
    # #5423: Zeitablauf hat jetzt den genauen Typ GitHubZeitueberschreitung;
    # nur Startfehler behalten SystemExit. Geheimnis- und Retry-Pruefung bleibt.
    erwartet = {"fehler": "GitHubAbfrageFehler", "fehlt": "SystemExit",
                "timeout": "GitHubZeitueberschreitung"}[modus]
    assert f'"typ": "{erwartet}"' in log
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


# --- GL-45 (#4951) N3/N4: Engine-Prozesse und Speicher im Waechter ------------------------
# Rueckverfolgung (Test-ID | Plan-Abschnitt / Beispiel | "Satz woertlich" aus dem Plan):
# test_engine_kandidat_namen | T10 | "`kandidat()` ist wahr für `Unity.exe`, `UnrealEditor-Cmd.exe`, `ShaderCompileWorker.exe`, `cl.exe`, falsch für `UnityHub.exe`, `clang.exe`"
# test_engine_scan_speicher_und_marke | T11 | "`scan()` mit Attrappen: Engine-Prozess trägt `rss`, `vms` und `interaktiv`; Nicht-Engine-Prozess `None`"
# test_engine_gruppe_speichersumme | T12 | "`cl`+`link` unter einer Wurzel ergeben `rss_summe`/`vms_summe` als Summe; eine Python-Gruppe trägt die Felder nicht"
# test_editor_ohne_marke_still_mit_marke_gemeldet | T13, Beispiel 7 und 8 | "im Protokoll, nicht im Kommentar; Wurzel `UnrealEditor.exe -unattended`: im Kommentar mit Speicherangabe"
# test_ubt_ohne_marke_gemeldet | T13b, Beispiel 8b | "Gruppe mit Wurzel `cl.exe`/`link.exe` ohne jede Marke (UBT-Bau) mit 3 Kernen zwei Takte lang und ohne Halter, dann steht sie im Fund-Kommentar"
# test_geregelte_engine_gruppe_kein_fund | T14, Beispiel 9 | "Engine-Prozess unter Halter `engine`: `geregelt`, keine Meldung, kein Eintrag in `offen`"
# test_geregelte_engine_gruppe_im_protokoll_mit_speicher | T14b, Beispiel 9b | "steht im Protokoll `gruppe` eine Zeile mit `geregelt: true` und der Speichersumme, aber kein Fund-Kommentar"
# test_aufnahme_in_offen_nur_ungeregelt_nicht_interaktiv | T14c | "(a) und (b) erscheinen im Protokoll `gruppe`, aber `self.offen` bleibt leer und der Sender wird nicht gerufen, auch wenn `fund_gueltig()` ausgeschaltet ist"
# test_memory_info_verweigert | T15 | "`memory_info()` wirft `AccessDenied`: Prozess landet unter `unlesbar`, Takt läuft weiter"
# test_vorgemerkter_fund_wird_geregelt_oder_interaktiv | T17, Beispiel 9c | "wird beim nächsten Takt und beim Senden kein Kommentar an #4101 geschickt"
# test_identitaetswechsel_wurzel_erwirbt_platz | T17b, Beispiel 9d | "Takt mit Sendung: **kein** Kommentar, Fund aus `offen` entfernt, obwohl die alte Wurzel-Gruppe in `gruppieren()` nicht vorkommt"
# test_identitaetswechsel_gegenprobe_* | T17b (a), (a2), (b), (c), Beispiel 9d/9e | "Fund bleibt meldepflichtig (interaktiv zählt nur an der Gruppenwurzel)"
GIB = 1024 ** 3


def _engine(pid, name, cmd=None, eltern=(), rss=0, vms=0, cpu=0):
    p = Prozess(pid, name, cmd if cmd is not None else [name], eltern, cpu=cpu)
    p.rss, p.vms = rss, vms
    return p


class Lauf:
    """Waechter mit Attrappen; ``halten`` = PIDs, die unter einem Platz der Stelle engine laufen."""

    def __init__(self, tmp_path, prozesse):
        self.u, self.prozesse, self.halten, self.gesendet = Uhr(), list(prozesse), set(), []
        self.w = w.Waechter(ordner=tmp_path / "start", scanner=self._scan, uhr=self.u,
                            monoton=self.u, eigen_cpu=lambda: 0, sender=self._sender)

    def _scan(self):
        return w.scan(prozesse=quelle(self.prozesse),
                      halter=lambda v: ("engine",) if v.pid in self.halten else (), uhr=self.u)

    def _sender(self, nr, text, **kwargs):
        self.gesendet.append((nr, text))
        return True

    def takt(self, n=1, kerne=3.0):
        for _ in range(n):
            self.u.schlafen(60)
            for p in self.prozesse:
                p.cpu += kerne * 60
            self.w.schritt()

    def gruppen(self):
        pfad = self.w.ordner / "lastwaechter.jsonl"
        zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
        return [z for z in zeilen if z.get("ereignis") == "gruppe"]


@pytest.mark.parametrize("name", ["Unity.exe", "UnrealEditor.exe", "UnrealEditor-Cmd.exe",
                                  "ShaderCompileWorker.exe", "UnrealPak.exe", "cl.exe", "link.exe",
                                  "lib.exe", "rc.exe", "mt.exe", "ispc.exe"])
def test_engine_kandidat_namen(name):
    """Faengt: Engine-Prozesse werden nie gemessen (alter Stand kennt nur python/pytest/CLIs)."""
    assert w.kandidat(name)


@pytest.mark.parametrize("name", ["UnityHub.exe", "clang.exe", "Unity Hub.exe", "linker.exe"])
def test_engine_kandidat_nicht(name):
    """Faengt: zu weite Namensregel (Praefix statt exakter Name). Faengt nicht: unbekannte Hilfsnamen."""
    assert not w.kandidat(name)


def test_engine_scan_speicher_und_marke():
    """Faengt: `Messung` kennt keine Speicherfelder / keine Editor-Marke."""
    cl = _engine(30, "cl.exe", rss=84 * 1024 ** 2, vms=int(2.36 * GIB))
    editor = _engine(31, "Unity.exe", ["Unity.exe", "-projectPath", "x"])
    batch = _engine(32, "Unity.exe", ["Unity.exe", "-batchmode", "-quit"])
    unreal = _engine(33, "UnrealEditor.exe", ["UnrealEditor.exe", "-unattended"])
    py = _engine(34, "python.exe")
    daten, fehler = messen([cl, editor, batch, unreal, py])
    assert not fehler
    m = {p: daten[(p, 1)] for p in (30, 31, 32, 33, 34)}
    assert (m[30].rss, m[30].vms, m[30].engine, m[30].interaktiv) == (84 * 1024 ** 2, int(2.36 * GIB), True, False)
    assert m[31].interaktiv and not m[32].interaktiv and not m[33].interaktiv
    assert (m[34].rss, m[34].vms, m[34].engine, m[34].interaktiv) == (None, None, False, False)


def test_engine_gruppe_speichersumme():
    """Faengt: Gruppen kennen keinen Speicher. Faengt nicht: Spitzenwerte (Momentwert je Takt)."""
    cl = _engine(30, "cl.exe", rss=1 * GIB, vms=3 * GIB)
    link = _engine(31, "link.exe", eltern=[cl], rss=2 * GIB, vms=4 * GIB)
    py = _engine(40, "python.exe")
    daten, _ = messen([cl, link, py])
    gruppen = w.gruppieren(daten, {})
    assert gruppen[(30, 1)]["rss_summe"] == 3 * GIB and gruppen[(30, 1)]["vms_summe"] == 7 * GIB
    assert "rss_summe" not in gruppen[(40, 1)] and "vms_summe" not in gruppen[(40, 1)]
    assert gruppen[(30, 1)]["geregelt"] is False and gruppen[(30, 1)]["interaktiv"] is False


@pytest.mark.parametrize("cmd,gemeldet", [
    (["UnrealEditor.exe", "MeinProjekt.uproject"], False),   # Hans im Editor
    (["UnrealEditor.exe", "-unattended"], True),
    (["UnrealEditor-Cmd.exe", "-unattended"], True),
    (["Unity.exe", "-projectPath", "x"], False),
    (["Unity.exe", "-batchmode", "-quit"], True),
])
def test_editor_ohne_marke_still_mit_marke_gemeldet(tmp_path, cmd, gemeldet):
    """Faengt: Hans' Editor wuerde gemeldet bzw. ein Batch-Lauf bliebe still."""
    name = cmd[0]
    p = _engine(30, name, cmd, rss=int(2.4 * GIB), vms=int(9.1 * GIB))
    lauf = Lauf(tmp_path, [p])
    lauf.takt(3, kerne=3.2)
    ziel = [g for g in lauf.gruppen() if g["pid"] == 30 and g["schwer"]]
    assert ziel and ziel[-1]["interaktiv"] is (not gemeldet)  # immer im Protokoll
    assert bool(lauf.gesendet) is gemeldet
    if gemeldet:
        text = lauf.gesendet[0][1]
        assert name.lower().removesuffix(".exe") in text
        assert "Speicher privat 9,1 GiB, Arbeitssatz 2,4 GiB" in text


def test_ubt_ohne_marke_gemeldet(tmp_path):
    """Faengt: ein ungeregelter UBT-Bau (cl/link ohne jede Marke) bliebe still (Kontra-Einwand)."""
    cl = _engine(30, "cl.exe", ["cl.exe", "/c", "x.cpp"], rss=GIB, vms=2 * GIB)
    link = _engine(31, "link.exe", ["link.exe"], eltern=[cl], rss=GIB, vms=2 * GIB)
    lauf = Lauf(tmp_path, [cl, link])
    lauf.takt(3)
    assert len(lauf.gesendet) == 1
    assert "Speicher privat 4,0 GiB, Arbeitssatz 2,0 GiB" in lauf.gesendet[0][1]


def test_geregelte_engine_gruppe_kein_fund(tmp_path):
    """Faengt: ein angeschlossener Lauf (Halter engine) wuerde gemeldet bzw. landete in offen."""
    cl = _engine(30, "cl.exe", rss=GIB, vms=GIB)
    lauf = Lauf(tmp_path, [cl])
    lauf.halten = {30}
    daten, _ = lauf._scan()
    assert daten[(30, 1)].geregelt
    lauf.takt(4)
    assert lauf.gesendet == [] and lauf.w.offen == {}


def test_geregelte_engine_gruppe_im_protokoll_mit_speicher(tmp_path):
    """Faengt: geregelte Engine-Gruppen fallen an `if m.geregelt: continue` aus dem Protokoll;
    ein geregelter Nicht-Engine-Prozess (Python-Helfer) bleibt weiter ausgespart."""
    cl = _engine(30, "cl.exe", rss=int(2.4 * GIB), vms=int(9.1 * GIB))
    link = _engine(31, "link.exe", eltern=[cl], rss=0, vms=0)
    helfer = _engine(40, "python.exe")
    lauf = Lauf(tmp_path, [cl, link, helfer])
    lauf.halten = {30, 31, 40}
    lauf.takt(3)
    gruppen = lauf.gruppen()
    ziel = [g for g in gruppen if g["pid"] == 30]
    assert ziel and ziel[-1]["geregelt"] is True
    assert ziel[-1]["vms_summe"] == int(9.1 * GIB) and ziel[-1]["rss_summe"] == int(2.4 * GIB)
    assert not [g for g in gruppen if g["pid"] == 40]
    assert lauf.gesendet == []
    assert all("mitglieder" not in g for g in gruppen)  # nur im Speicher von offen


def test_aufnahme_in_offen_nur_ungeregelt_nicht_interaktiv(tmp_path, monkeypatch):
    """Faengt: gebaut nur mit `if g["schwer"]` landen geregelte und interaktive Gruppen in `offen`
    und haengen allein an der zweiten Sicherung fund_gueltig() (hier ausgeschaltet)."""
    monkeypatch.setattr(w, "fund_gueltig", lambda *a, **k: True, raising=False)
    a = _engine(30, "cl.exe", rss=GIB, vms=11 * GIB)                                  # geregelt
    b = _engine(31, "Unity.exe", ["Unity.exe", "-projectPath", "x"], vms=12 * GIB)    # interaktiv
    c = _engine(32, "Unity.exe", ["Unity.exe", "-batchmode"], vms=5 * GIB)            # ungeregelt, Batch
    lauf = Lauf(tmp_path, [a, b, c])
    lauf.halten = {30}
    lauf.takt(3)
    protokoll = {g["pid"]: g for g in lauf.gruppen() if g["schwer"]}
    assert set(protokoll) == {30, 31, 32}
    assert len(lauf.gesendet) == 1
    text = lauf.gesendet[0][1]
    assert "1 schwere Prozesse" in text and "Speicher privat 5,0 GiB" in text
    assert "11,0 GiB" not in text and "12,0 GiB" not in text


def test_memory_info_verweigert():
    """Faengt: ein Zugriffsfehler bei memory_info() bricht den Takt ab. Der Prozess landet unter
    `unlesbar`, die anderen bleiben gemessen."""
    schlecht = _engine(30, "cl.exe")
    schlecht.mem_unlesbar = True
    gut = _engine(31, "link.exe", rss=5, vms=6)
    daten, fehler = messen([schlecht, gut])
    assert [f["pid"] for f in fehler] == [30] and fehler[0]["ereignis"] == "unlesbar"
    assert (31, 1) in daten and (30, 1) not in daten


@pytest.mark.parametrize("wechsel", ["halter", "interaktiv"])
@pytest.mark.parametrize("aenderung", [True, False])
def test_vorgemerkter_fund_wird_geregelt_oder_interaktiv(tmp_path, wechsel, aenderung):
    """Faengt: `_melden()` sendet den vorgemerkten Fund ohne Neuprüfung (lastwaechter.py:449-458).
    Gegenprobe (aenderung=False): bleibt die Gruppe ungeregelt, geht der Kommentar raus."""
    cl = _engine(30, "UnrealEditor.exe", ["UnrealEditor.exe", "-unattended"], vms=GIB)
    link = _engine(31, "link.exe", eltern=[cl], vms=GIB)
    lauf = Lauf(tmp_path, [cl, link])
    lauf.w.letzte[4101] = lauf.u()  # Meldeabstand: Fund wird vorgemerkt, aber nicht gesendet
    lauf.takt(3)
    assert lauf.gesendet == [] and (30, 1) in lauf.w.offen
    if aenderung:
        if wechsel == "halter":
            lauf.halten = {30, 31}
        else:
            cl.cmd = ["UnrealEditor.exe"]
    lauf.u.schlafen(w.MELDE_ABSTAND)
    lauf.takt(1)
    if aenderung:
        assert lauf.gesendet == [] and (30, 1) not in lauf.w.offen
        lauf.takt(2)
        assert lauf.gesendet == []
    else:
        assert len(lauf.gesendet) == 1


def _w0_lauf(tmp_path, mit_editor_kind=False):
    root = _engine(50, "python.exe", ["python.exe", "w0.py"])
    cl = _engine(51, "cl.exe", eltern=[root], rss=GIB, vms=2 * GIB)
    link = _engine(52, "link.exe", eltern=[root], rss=GIB, vms=2 * GIB)
    prozesse = [root, cl, link]
    if mit_editor_kind:
        prozesse.append(_engine(53, "Unity.exe", ["Unity.exe", "-projectPath", "x"], eltern=[root]))
    lauf = Lauf(tmp_path, prozesse)
    lauf.w.letzte[4101] = lauf.u()  # Fund nur vormerken
    lauf.takt(3)
    assert lauf.gesendet == [] and (50, 1) in lauf.w.offen
    lauf.u.schlafen(w.MELDE_ABSTAND)
    return lauf, root, cl, link


def test_identitaetswechsel_wurzel_erwirbt_platz(tmp_path):
    """Faengt: der Fund haengt nur an der Wurzel-Identitaet; erwirbt die Wurzel (w0.py) den Platz,
    verschwindet ihre Gruppe aus gruppieren() und der alte Fund bliebe versandfaehig."""
    lauf, *_ = _w0_lauf(tmp_path)
    lauf.halten = {50, 51, 52}
    lauf.takt(1)
    assert lauf.gesendet == [] and lauf.w.offen == {}


def test_identitaetswechsel_gegenprobe_alle_beendet(tmp_path):
    """T17b (a): alle gespeicherten Prozesse beendet -> der Fund bleibt versandfaehig."""
    lauf, *_ = _w0_lauf(tmp_path)
    lauf.prozesse = []
    lauf.takt(1)
    assert len(lauf.gesendet) == 1


def test_identitaetswechsel_gegenprobe_interaktiv_nur_an_der_wurzel(tmp_path):
    """T17b (a2): ein interaktives Unity-Kind unter ungeregelter Python-Wurzel verwirft den Fund
    nicht (Faengt: `interaktiv` wuerde an jedem Mitglied statt nur an der Gruppenwurzel gelten)."""
    lauf, *_ = _w0_lauf(tmp_path, mit_editor_kind=True)
    lauf.takt(1)
    assert len(lauf.gesendet) == 1


def test_identitaetswechsel_gegenprobe_leben_ungeregelt_unter_anderer_wurzel(tmp_path):
    """T17b (b): die Wurzel endet, cl/link leben ungeregelt unter neuer Gruppen-Wurzel -> gesendet."""
    lauf, root, cl, link = _w0_lauf(tmp_path)
    lauf.prozesse = [cl, link]
    lauf.takt(1)
    assert len(lauf.gesendet) == 1


def test_identitaetswechsel_gegenprobe_pid_wiederverwendet(tmp_path):
    """T17b (c): gleiche PIDs mit anderer create_time sind nicht dieselbe Identitaet; die alten
    Prozesse sind beendet, der Fund bleibt versandfaehig (auch wenn die neuen unter Platz laufen)."""
    lauf, *_ = _w0_lauf(tmp_path)
    neu = [_engine(50, "python.exe", ["python.exe", "w0.py"]),
           _engine(51, "cl.exe"), _engine(52, "link.exe")]
    for p in neu:
        p.start = 2
    lauf.prozesse = neu
    lauf.halten = {50, 51, 52}
    lauf.takt(1)
    assert len(lauf.gesendet) == 1


# B10-E1: Jeder Fall nennt Fehler, Bestandsnachbar und woertlichen Plansatz.
# Testgrenzen: faengt Stufen, Entprellung/Neustart, Sendefehler, Messfehler,
# asynchronen Nachtrag und Links; faengt nicht echte GitHub-Zustellung,
# einen haengenden Waechter oder Verbraucher ausserhalb */*/messprotokoll.
B10_SATZ_1 = ("steht innerhalb von zwei Minuten genau eine Warnung mit dem freien Platz am "
              "Manager-Ticket, und danach genau ein kurzer Nachtrag mit den größten drei "
              "Messordnern (Ort mit Ticket-Nummer, GB).")
B10_SATZ_2 = ("kommt keine zweite Warnung; erst nach mindestens 400 GB frei kann die nächste kommen.")
B10_SATZ_3 = ("kommt genau eine Meldung „dringend“; die nächste erst nach mindestens 250 GB frei.")
B10_SATZ_4 = ("versucht der Wächter es erneut, und die Stufe gilt bis dahin als nicht gemeldet.")


def platte_probe(tmp_path, frei=320, *, zaehler=lambda wurzel: [], sender=None):
    versand = []
    def senden(nr, text, **kwargs):
        versand.append((nr, text))
        return True if sender is None else sender(nr, text, **kwargs)
    a = w.Waechter(ordner=tmp_path, scanner=lambda: ({}, []), sender=senden)
    # Absichtlich nach Konstruktion: Verify RED erreicht auf altem Stand schritt(),
    # statt bloss an einer noch fehlenden Konstruktor-Signatur zu scheitern.
    a.platz = lambda: SimpleNamespace(free=a.frei * 10**9, total=1024 * 10**9)
    a.frei = frei
    a.zaehler = zaehler
    a.messwurzel = tmp_path / "fremd"
    return a, versand


def platte_fertig(a):
    # Nur Test-Haengeschutz (5 s), kein Produkt-Limit, kein Schlafen-dann-Assert.
    if a._platte_faden is not None:
        a._platte_faden.join(timeout=5)
        assert not a._platte_faden.is_alive(), "lokale Zaehler-Probe beendet sich nicht"


def warnungen(versand):
    return [text for nr, text in versand if nr == 867 and "Nachtrag" not in text]


def nachtraege(versand):
    return [text for nr, text in versand if nr == 867 and "Nachtrag" in text]


@pytest.mark.parametrize("stufe,grenze,wort", [(300, 400, "Warnung"), (150, 250, "dringend")])
def test_platte_stufe_einmal(tmp_path, stufe, grenze, wort):
    """Beispiel 1/3 | B10_SATZ_1/3. Nachbar test_zwei_takte_sammeln_entprellen_und_neustart:
    faengt CPU-Doppler, nicht fehlende Plattenwarnung oder falsche Byte-Grenzen.
    """
    a, versand = platte_probe(tmp_path, frei=stufe)
    if stufe == 150:
        # V7-Begruendung: bei exakt 150 ist die 300er-Warnung faellig, aber
        # nicht dringend. Erst die echte Warnung abarbeiten, dann Dringend-Grenze pruefen.
        a.frei = 290
        a.schritt()
        platte_fertig(a)
        a.schritt()
        assert len(warnungen(versand)) == 1 and "Warnung" in warnungen(versand)[0]
        versand.clear()
        a.frei = stufe
    a.schritt()
    assert not warnungen(versand)  # strikt unter, GB = 1e9 Byte
    a.frei = stufe - 1
    a.schritt()
    assert len(warnungen(versand)) == 1  # Verify RED: alter Stand sendet nichts.
    text = warnungen(versand)[0]
    assert wort in text and f"{stufe - 1:.1f} GB frei" in text
    assert "1024.0 GB gesamt" in text and "vor dem nächsten großen Messlauf räumen" in text
    assert text.startswith("Übergabe von lastwaechter (#3458) an ticket-867 (Rechner ")
    platte_fertig(a)
    for frei in (stufe - 1, stufe + 10, grenze - 1, stufe - 1):
        a.frei = frei
        a.schritt()
    assert len(warnungen(versand)) == 1
    a.frei = grenze
    a.schritt()
    a.frei = stufe - 1
    a.schritt()
    platte_fertig(a)
    assert len(warnungen(versand)) == 2


@pytest.mark.parametrize("stufe,erholung", [(300, 400), (150, 250)])
def test_platte_erholung_und_neustart(tmp_path, stufe, erholung):
    """Beispiel 2/3 | B10_SATZ_2/3. Nachbar test_nachladen_ignoriert_alte_ziele:
    faengt CPU-Historie, nicht vergessene Plattenstufe oder Erholung beim Neustart.
    """
    a, _ = platte_probe(tmp_path, frei=stufe - 1)
    a.schritt()
    platte_fertig(a)
    # Neustart vor dem Nachtrag: genau ein nachgeholter Nachtrag, keine Warnung.
    b, versand = platte_probe(tmp_path, frei=stufe - 1)
    b.schritt()
    platte_fertig(b)
    b.schritt()
    assert not warnungen(versand) and len(nachtraege(versand)) == 1
    for frei in (erholung - 1, stufe - 1, erholung, stufe - 1):
        b.frei = frei
        b.schritt()
    platte_fertig(b)
    assert len(warnungen(versand)) == 1
    b.frei = erholung
    b.schritt()
    c, neu = platte_probe(tmp_path, frei=stufe - 1)
    c.schritt()
    platte_fertig(c)
    assert len(warnungen(neu)) == 1  # auch Erholung wird nachgeladen


def test_platte_beide_stufen_eine_meldung(tmp_path):
    """Beispiel 3 | B10_SATZ_3. Nachbar test_ziel_nur_sammelticket:
    faengt CPU-Ziel, nicht zwei gleichzeitige Plattenmeldungen statt einer dringenden.
    """
    a, versand = platte_probe(tmp_path, frei=140)
    a.schritt()
    platte_fertig(a)
    a.schritt()
    assert len(warnungen(versand)) == 1 and "dringend" in warnungen(versand)[0]
    assert a.platte_gemeldet == {150, 300}
    assert len(nachtraege(versand)) == 1
    a.frei = 290
    a.schritt()
    a.frei = 140
    a.schritt()
    platte_fertig(a)
    assert len(warnungen(versand)) == 2 and "dringend" in warnungen(versand)[1]


@pytest.mark.parametrize("nachtrag", [False, True])
def test_platte_sendefehler_erneut(tmp_path, nachtrag):
    """Beispiel 4 | B10_SATZ_4. Nachbar test_gh_fehler_ueberlebt_und_wiederholung_uebernaechster_takt:
    faengt CPU-Retry, nicht eine vor erfolgreichem Versand gespeicherte Plattenstufe/Nachtrag.
    """
    fehlversuche = []
    def senden(nr, text, **kwargs):
        if ("Nachtrag" in text) == nachtrag and not fehlversuche:
            fehlversuche.append(text)
            return False
        return True
    a, versand = platte_probe(tmp_path, frei=290, sender=senden)
    a.schritt()
    if not nachtrag:
        assert a.platte_gemeldet == set()
        assert not [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "platte_gemeldet"]
        a.schritt()  # vorhandene Retry-Art: uebernaechster Takt
        assert len(warnungen(versand)) == 1
        a.schritt()
        assert a.platte_gemeldet == {300} and len(warnungen(versand)) == 2
    platte_fertig(a)
    a.schritt()
    if nachtrag:
        assert len(nachtraege(versand)) == 1
        assert not [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "platte_nachtrag"]
        a.schritt()
        assert len(nachtraege(versand)) == 1
        a.schritt()
        assert len(nachtraege(versand)) == 2
    assert len([z for z in protokollzeilen(tmp_path) if z["ereignis"] == "platte_nachtrag"]) == 1


def test_platte_unlesbar_kein_absturz(tmp_path):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_unlesbare_kette_und_halterquelle:
    faengt CPU-Quelle, nicht eine Platte, deren Lesefehler die CPU-Schleife beendet.
    """
    a, u = fund_probe(tmp_path)
    a.zaehler = lambda wurzel: []
    a.messwurzel = tmp_path / "fremd"
    def kaputt():
        raise OSError("NICHT_PROTOKOLLIEREN")
    a.platz = kaputt
    a.schritt()
    u.schlafen(60)
    assert a.schritt()[0]["schwer"]
    assert a.gemeldet[4101]  # CPU wird trotz Plattenfehler weiter gemeldet
    zeilen = protokollzeilen(tmp_path)
    assert len([z for z in zeilen if z.get("quelle") == "platte"]) == 2
    assert "NICHT_PROTOKOLLIEREN" not in (tmp_path / "lastwaechter.jsonl").read_text()
    a.platz = lambda: SimpleNamespace(free=290 * 10**9, total=1024 * 10**9)
    a.scanner = lambda: ({}, [{"ereignis": "fehler", "takt": True}])
    a.schritt()
    platte_fertig(a)
    assert a.platte_gemeldet == {300}  # unabhaengig von messbarer CPU


def test_platte_warnung_wartet_nicht_auf_zaehlung(tmp_path):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_schleife_langsamer_scan_keine_ueberlappung_status:
    faengt CPU-Taktdauer, nicht eine durch Ordnerzaehlung blockierte Warnung/Schleife.
    """
    begonnen, freigabe = threading.Event(), threading.Event()
    def zaehlen(wurzel):
        begonnen.set()
        assert freigabe.wait(5), "Test hat Zaehler nicht freigegeben"
        return []
    a, versand = platte_probe(tmp_path, frei=290, zaehler=zaehlen)
    try:
        a.schritt()
        assert begonnen.wait(5), "Hintergrundzaehlung nicht gestartet"
        assert len(warnungen(versand)) == 1 and not nachtraege(versand)
        a.schritt()
        assert a.takt == 2 and not nachtraege(versand)
    finally:
        freigabe.set()
        platte_fertig(a)
    a.schritt()
    assert len(nachtraege(versand)) == 1


def test_platte_nachtrag_genau_einmal(tmp_path, monkeypatch):
    """Beispiel 1/2 | B10_SATZ_1/2. Nachbar test_zwei_takte_sammeln_entprellen_und_neustart:
    faengt CPU-Entprellung, nicht doppelte Nachtraege oder Versand aus dem Zaehlerfaden.
    """
    zaehlungen, sender_faeden = [], []
    def zaehlen(wurzel):
        zaehlungen.append(wurzel)
        return [("rts-br/5273/messprotokoll", 349 * 10**9)]
    def senden(*args, **kwargs):
        sender_faeden.append(threading.get_ident())
        return True
    a, versand = platte_probe(tmp_path, frei=290, zaehler=zaehlen, sender=senden)
    a.schritt()
    platte_fertig(a)
    assert not nachtraege(versand)  # Faden versendet nie selbst
    for _ in range(3):
        a.schritt()
    assert len(nachtraege(versand)) == 1 and "5273/messprotokoll: 349.0 GB belegt" in nachtraege(versand)[0]
    assert sender_faeden == [threading.get_ident()] * 2
    assert zaehlungen == [a.messwurzel]
    b, neu = platte_probe(tmp_path, frei=290, zaehler=zaehlen)
    b.schritt()
    assert not neu and zaehlungen == [a.messwurzel]
    # Versandgrenze echt bis zur lokalen gh-Attrappe: Disk-Uebergabe ohne
    # Sitzungsmarke, damit der Herzschlag sie der Manager-Sitzung zustellt.
    import absender_vormerkung
    def keine_marke(text):
        raise AssertionError("Plattenwarnung darf keine Sitzungsmarke erhalten")
    monkeypatch.setattr(absender_vormerkung, "mit_sitzungsmarke", keine_marke)
    ziel = fake_gh(tmp_path, monkeypatch)
    assert w._kommentar_senden(867, versand[0][1], ordner=tmp_path)
    assert aufrufe(ziel)[0][4] == versand[0][1]


def test_platte_groesste_drei_ohne_verknuepfung(tmp_path):
    """Beispiel 1 | B10_SATZ_1. Keiner: rg 'platte|disk_usage|is_junction'
    tests/test_lastwaechter.py (vor Bau: 0 Treffer); faengt falsche Top-3 und Link-Verfolgung.
    """
    import os
    fremd = tmp_path / "fremd"
    for nr, groesse in ((5273, 40), (5316, 30), (5146, 20), (4137, 10)):
        ort = fremd / "rts-br" / str(nr) / "messprotokoll"
        ort.mkdir(parents=True)
        (ort / "probe.bin").write_bytes(b"x" * groesse)
    aussen = tmp_path / "aussen"
    aussen.mkdir()
    (aussen / "riesig.bin").write_bytes(b"x" * 1000)
    # Echte Windows-Junctions, auf POSIX echte Symlinks; kein skip/xfail.
    def verknuepfen(ziel, link):
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(ziel), str(link))
        else:
            os.symlink(ziel, link, target_is_directory=True)
    verknuepfen(aussen, fremd / "rts-br" / "5273" / "messprotokoll" / "link")
    verknuepfen(fremd / "rts-br", fremd / "projekt-link")
    verknuepfen(fremd / "rts-br" / "5273", fremd / "rts-br" / "ticket-link")
    (fremd / "rts-br" / "8888").mkdir()
    verknuepfen(aussen, fremd / "rts-br" / "8888" / "messprotokoll")
    assert w.messordner_zaehlen(fremd) == [
        ("rts-br/5273/messprotokoll", 40), ("rts-br/5316/messprotokoll", 30),
        ("rts-br/5146/messprotokoll", 20)]
    assert (aussen / "riesig.bin").stat().st_size == 1000
    verknuepfen(fremd, tmp_path / "wurzel-link")
    assert w.messordner_zaehlen(tmp_path / "wurzel-link") == []


@pytest.mark.parametrize("eintrag", ["verzeichnis", "datei"])
@pytest.mark.parametrize("fehlerklasse", [FileNotFoundError, PermissionError])
def test_platte_zaehlung_eintrag_verschwindet(tmp_path, monkeypatch, eintrag, fehlerklasse):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_platte_zaehlung_scheitert_nur_protokoll:
    ersetzt den ganzen Zaehler; nur neu: Rennen bei scandir/stat im echten Zaehler.
    Runde 3: Auch PermissionError darf den Nachtrag nicht verlieren; er wird gezaehlt.
    """
    ort = tmp_path / "fremd" / "rts-br" / "5273" / "messprotokoll"
    ort.mkdir(parents=True)
    (ort / "bleibt.bin").write_bytes(b"abc")
    weg = ort / ("weg" if eintrag == "verzeichnis" else "weg.bin")
    if eintrag == "verzeichnis":
        weg.mkdir()
    else:
        weg.write_bytes(b"x")
    scandir = w.os.scandir
    stat = w.os.stat
    getroffen = []

    def lesen(pfad):
        if eintrag == "verzeichnis" and Path(pfad) == weg:
            getroffen.append("scandir")
            raise fehlerklasse("NICHT_PROTOKOLLIEREN")
        return scandir(pfad)

    def statist(pfad, *args, **kwargs):
        if eintrag == "datei" and Path(pfad) == weg:
            getroffen.append("stat")
            raise fehlerklasse("NICHT_PROTOKOLLIEREN")
        return stat(pfad, *args, **kwargs)

    monkeypatch.setattr(w.os, "scandir", lesen)
    # R6: _ordner_bytes nutzt os.stat statt DirEntry.stat (Windows-st_nlink).
    monkeypatch.setattr(w.os, "stat", statist)
    ergebnisse = []

    def zaehler(wurzel):
        ergebnis = w.messordner_zaehlen(wurzel)
        ergebnisse.append(ergebnis)
        return ergebnis

    a, versand = platte_probe(tmp_path, frei=290, zaehler=zaehler)
    a.schritt()
    platte_fertig(a)
    a.schritt()
    assert getroffen == ["scandir" if eintrag == "verzeichnis" else "stat"]
    assert len(warnungen(versand)) == 1
    zaehlfehler = [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "platte_zaehlfehler"]
    # V7: geaenderte Zusicherung aus bindendem Runde-3-Auftrag, keine Gruen-Reparatur:
    # PermissionError muss nun ebenso Teilbytes liefern, zusaetzlich mit Fehlerzahl.
    assert ergebnisse == [[("rts-br/5273/messprotokoll", 3)]]
    assert len(nachtraege(versand)) == 1
    assert "rts-br/5273/messprotokoll: 0.0 GB" in nachtraege(versand)[0]
    assert not zaehlfehler
    if fehlerklasse is PermissionError:
        assert "unvollständig, 1 Stellen nicht lesbar" in nachtraege(versand)[0]
    else:
        assert "unvollständig" not in nachtraege(versand)[0]
    assert "NICHT_PROTOKOLLIEREN" not in (tmp_path / "lastwaechter.jsonl").read_text()


def test_cli_lauf_keine_plattenwarnung(tmp_path, monkeypatch, capsys):
    """Beispiel 1/2 | B10_SATZ_1/2. Nachbar test_cli_lauf_status ersetzt schritt:
    nur neu: echter CLI-Schritt bei 140 GB sendet/zaehlt nicht und verbraucht keine Stufe.
    """
    echt = w.Waechter
    versand, zaehlungen, platzabrufe = [], [], []

    def platz():
        platzabrufe.append(True)
        return SimpleNamespace(free=140 * w.GB, total=1024 * w.GB)

    def zaehler(wurzel):
        zaehlungen.append(wurzel)
        return []

    def waechter(**kwargs):
        return echt(ordner=tmp_path, scanner=lambda: ({}, []),
                    sender=lambda *args, **kw: versand.append(args) or True,
                    platz=platz, zaehler=zaehler, **kwargs)

    dauer = waechter()  # bereits laufender Waechter kennt noch keine Plattenmeldung
    monkeypatch.setattr(w, "Waechter", waechter)
    assert w.main(["lauf"]) == 0
    assert json.loads(capsys.readouterr().out) == {"gruppen": []}
    assert not versand and not zaehlungen and not platzabrufe
    assert not (tmp_path / "lastwaechter.jsonl").exists()
    dauer.schritt()
    platte_fertig(dauer)
    dauer.schritt()
    assert len(warnungen(versand)) == 1 and len(nachtraege(versand)) == 1


def test_platte_zaehlung_scheitert_nur_protokoll(tmp_path):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_gesamtlast_aufruf_und_fehler:
    faengt Lastquellenfehler, nicht einen Zaehlerfehler mit verlorener Warnung/Absturz.
    """
    def kaputt(wurzel):
        raise PermissionError("NICHT_PROTOKOLLIEREN")
    a, versand = platte_probe(tmp_path, frei=290, zaehler=kaputt)
    a.schritt()
    platte_fertig(a)
    a.schritt()
    assert len(warnungen(versand)) == 1 and not nachtraege(versand)
    fehler = [z for z in protokollzeilen(tmp_path) if z["ereignis"] == "platte_zaehlfehler"]
    assert len(fehler) == 1 and fehler[0]["typ"] == "PermissionError"
    assert "NICHT_PROTOKOLLIEREN" not in (tmp_path / "lastwaechter.jsonl").read_text()
    b, neu = platte_probe(tmp_path, frei=290, zaehler=kaputt)
    b.schritt()
    assert not neu and b._platte_faden is None  # kein Neustart-Retry nach Zaehlfehler


@pytest.mark.parametrize("fehlerklasse", [OSError, PermissionError, FileNotFoundError])
@pytest.mark.parametrize("stelle", [
    "wurzel_oeffnen", "projekt_oeffnen", "ticket_oeffnen", "unterordner_oeffnen",
    "wurzel_iterieren", "projekt_iterieren", "ticket_iterieren", "unterordner_iterieren",
    "projekt_metadaten", "ticket_metadaten", "messordner_metadaten", "datei_metadaten",
])
def test_platte_zaehlung_lesefehler_nachtrag(tmp_path, monkeypatch, stelle, fehlerklasse):
    """Beispiel 1 | B10_SATZ_1 (woertlich oben).
    Nachbar test_platte_zaehlung_eintrag_verschwindet: prueft nur scandir/stat
    innerhalb eines Messordners und nur FileNotFoundError/PermissionError.
    Faengt neu: ein OSError an jeder Ebene verwirft alle anderen Ordner und den
    Nachtrag; Fehlerzahl fehlt oder verschwundene Stellen zaehlen als unlesbar.
    """
    wurzel = tmp_path / "fremd"
    ticket = wurzel / "rts-br" / "5273"
    ort = ticket / "messprotokoll"
    unterordner = ort / "unterordner"
    unterordner.mkdir(parents=True)
    datei = unterordner / "probe.bin"
    datei.write_bytes(b"abc")
    gut = wurzel / "weiter" / "5316" / "messprotokoll"
    gut.mkdir(parents=True)
    (gut / "bleibt.bin").write_bytes(b"12345")
    ebene, operation = stelle.split("_")
    ziel = {"wurzel": wurzel, "projekt": ticket.parent, "ticket": ort,
            "unterordner": unterordner, "messordner": ort, "datei": datei}[ebene]
    if operation == "metadaten":
        ziel = {"projekt": ticket.parent, "ticket": ticket,
                "messordner": ort, "datei": datei}[ebene]
    getroffen = []
    scandir, is_junction = w.os.scandir, Path.is_junction

    def werfen():
        getroffen.append(stelle)
        raise fehlerklasse("NICHT_PROTOKOLLIEREN")

    class Inhalt:
        def __init__(self, pfad):
            self.pfad = Path(pfad)
            self.echt = scandir(pfad)
            self.gestoert = False

        def __enter__(self):
            self.echt.__enter__()
            return self

        def __iter__(self):
            return self

        def __next__(self):
            if operation == "iterieren" and self.pfad == ziel and not self.gestoert:
                self.gestoert = True
                werfen()
            return next(self.echt)

        def __exit__(self, *args):
            return self.echt.__exit__(*args)

    def lesen(pfad):
        if operation == "oeffnen" and Path(pfad) == ziel:
            werfen()
        return Inhalt(pfad)

    def junction(pfad):
        if operation == "metadaten" and pfad == ziel:
            werfen()
        return is_junction(pfad)

    monkeypatch.setattr(w.os, "scandir", lesen)
    monkeypatch.setattr(Path, "is_junction", junction)
    a, versand = platte_probe(tmp_path, frei=290, zaehler=w.messordner_zaehlen)
    # CPU-Nachbar laeuft im selben echten Schritt trotz gestoerter Ordnerzaehlung.
    scans = []
    a.scanner = lambda: (scans.append(True) or {}, [])
    a.schritt()
    platte_fertig(a)
    a.schritt()
    assert getroffen == [stelle]
    assert len(warnungen(versand)) == 1 and len(nachtraege(versand)) == 1
    text = nachtraege(versand)[0]
    if ebene != "wurzel":
        assert "weiter/5316/messprotokoll: 0.0 GB" in text
    assert scans == [True, True] and w.status(tmp_path) == 0
    zeilen = protokollzeilen(tmp_path)
    unlesbar = [z for z in zeilen if z.get("quelle") == "messordner"]
    if fehlerklasse is FileNotFoundError:
        assert "unvollständig" not in text and not unlesbar
    else:
        assert "unvollständig, 1 Stellen nicht lesbar" in text
        assert len(unlesbar) == 1 and unlesbar[0]["anzahl"] == 1
    assert not [z for z in zeilen if z["ereignis"] == "platte_zaehlfehler"]
    assert "NICHT_PROTOKOLLIEREN" not in text + (tmp_path / "lastwaechter.jsonl").read_text()
    a.schritt()
    assert len(nachtraege(versand)) == 1


def test_platte_zaehlung_teilbytes_und_fehlerzahl(tmp_path, monkeypatch):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_platte_zaehlung_lesefehler_nachtrag:
    nur neu: mehrere Fehler im selben Ordner duerfen weder restliche Eintraege
    noch Teilbytes verlieren; FileNotFoundError erhoeht die Fehlerzahl nicht.
    """
    ort = tmp_path / "fremd" / "rts-br" / "5273" / "messprotokoll"
    ort.mkdir(parents=True)
    for name in ("zugriff.bin", "io.bin", "weg.bin", "gut.bin"):
        (ort / name).write_bytes(b"abcde")
    fehler = {"zugriff.bin": PermissionError, "io.bin": OSError,
              "weg.bin": FileNotFoundError}
    stat = w.os.stat

    def statist(pfad, *args, **kwargs):
        if Path(pfad).parent == ort and Path(pfad).name in fehler:
            raise fehler[Path(pfad).name]("NICHT_PROTOKOLLIEREN")
        return stat(pfad, *args, **kwargs)

    # R6: _ordner_bytes nutzt os.stat statt DirEntry.stat (Windows-st_nlink).
    monkeypatch.setattr(w.os, "stat", statist)
    ergebnisse = []

    def zaehler(wurzel):
        ergebnis = w.messordner_zaehlen(wurzel)
        ergebnisse.append(ergebnis)
        return ergebnis

    a, versand = platte_probe(tmp_path, frei=290, zaehler=zaehler)
    a.schritt()
    platte_fertig(a)
    a.schritt()
    assert ergebnisse == [[("rts-br/5273/messprotokoll", 5)]]
    assert len(nachtraege(versand)) == 1
    assert "unvollständig, 2 Stellen nicht lesbar" in nachtraege(versand)[0]
    unlesbar = [z for z in protokollzeilen(tmp_path) if z.get("quelle") == "messordner"]
    assert len(unlesbar) == 1 and unlesbar[0]["anzahl"] == 2


# R6: notwendigkeit muss. Betroffen: lastwaechter.py, tests/test_lastwaechter.py,
# 11s-Doku; ticket_sitzung.py nutzt dieselbe Messfunktion. Keine neuen Abhaengigkeiten.
def test_belegter_platz_grundzweige(tmp_path, monkeypatch):
    """Beispiel 1/5 | B10_SATZ_1. Nachbar: keiner (Suche `GetCompressedFileSizeW` in
    tests/ vor Bau: 0 Treffer). Faengt: Windows-API-Fehler wird als Riesenzahl
    statt als OSError geliefert oder der POSIX-Zweig nutzt st_size.
    """
    import os
    datei = tmp_path / "da.bin"
    datei.write_bytes(b"x" * 10)
    with pytest.raises(OSError):
        w.belegter_platz(tmp_path / "fehlt.bin")
    monkeypatch.setattr(w, "_NT", False)
    monkeypatch.setattr(os, "stat", lambda pfad, *a, **k: SimpleNamespace(st_blocks=3))
    assert w.belegter_platz(datei) == 3 * 512


def test_platte_belegter_platz_komprimiert(tmp_path, monkeypatch):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_platte_groesste_drei_ohne_verknuepfung:
    nur neu: komprimierte Datei zaehlt belegten Platz statt st_size; echte NTFS-
    Komprimierung, sonst hineingereichte Messfunktion (kein skip).
    """
    import os
    ort = tmp_path / "fremd" / "rts-br" / "5273" / "messprotokoll"
    ort.mkdir(parents=True)
    datei = ort / "gross.bin"
    datei.write_bytes(b"A" * 1_000_000)
    groesse = datei.stat().st_size
    belegt = None
    if os.name == "nt":
        try:
            rc = subprocess.run(["compact", "/c", "/q", str(datei)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **verborgen_kwargs()).returncode
        except OSError:
            rc = 1
        if rc == 0:
            wert = w.belegter_platz(datei)
            if 0 <= wert < groesse:
                belegt = wert
    if belegt is None:
        monkeypatch.setattr(w, "belegter_platz", lambda pfad, info=None: 4321)
        belegt = 4321
    assert belegt < groesse
    assert w.messordner_zaehlen(tmp_path / "fremd") == [
        ("rts-br/5273/messprotokoll", belegt)]


def test_platte_hardlink_einmal(tmp_path):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_platte_belegter_platz_komprimiert:
    nur neu: zwei Namen derselben Datei im Messordner zaehlen einmal; mit
    DirEntry.stat (Windows st_nlink/st_ino = 0) waeren es zwei.
    """
    import os
    ort = tmp_path / "fremd" / "rts-br" / "5273" / "messprotokoll"
    ort.mkdir(parents=True)
    datei = ort / "a.bin"
    datei.write_bytes(b"x" * 1000)
    os.link(datei, ort / "b.bin")
    assert datei.stat().st_nlink > 1
    belegt = w.belegter_platz(datei)
    assert w.messordner_zaehlen(tmp_path / "fremd") == [
        ("rts-br/5273/messprotokoll", belegt)]


@pytest.mark.parametrize("fehlerklasse", [FileNotFoundError, PermissionError])
def test_platte_belegter_platz_unlesbar(tmp_path, monkeypatch, fehlerklasse):
    """Beispiel 1 | B10_SATZ_1. Nachbar test_platte_zaehlung_teilbytes_und_fehlerzahl:
    nur neu: Fehler der Messfunktion folgt der Regel fuer unlesbare Stellen
    (FileNotFound zaehlt nicht, andere OSError schon) und Restbytes bleiben.
    """
    import os
    ort = tmp_path / "messprotokoll"
    ort.mkdir()
    (ort / "kaputt.bin").write_bytes(b"abc")
    (ort / "gut.bin").write_bytes(b"defg")
    stat = os.stat

    def messen(pfad, info=None):
        if Path(pfad).name == "kaputt.bin":
            raise fehlerklasse("NICHT_PROTOKOLLIEREN")
        return stat(pfad).st_size

    monkeypatch.setattr(w, "belegter_platz", messen, raising=False)
    ergebnis = w.MessordnerGroessen()
    assert w._ordner_bytes(ort, ergebnis) == 4
    assert ergebnis.unlesbar == (0 if fehlerklasse is FileNotFoundError else 1)


def test_platte_r7_verschwundener_elternordner(tmp_path, monkeypatch):
    """R7.1: WinError 3 ist verschwunden, nicht unlesbar (Beispiel 1/5).

    Nachbar: test_platte_belegter_platz_unlesbar reicht FileNotFoundError
    schon fertig hinein; nur hier muss die Windows-API ihn selbst erzeugen.
    """
    import ctypes
    from ctypes import wintypes

    # Systemgrenze Windows: deterministischer Fehler auch ohne Timing-Rennen.
    # Auf POSIX bildet nur der API-Adapter die Windows-Fehlerklasse nach.
    api_ctypes = SimpleNamespace(
        set_last_error=lambda _: None, get_last_error=lambda: 3,
        byref=ctypes.byref,
        WinError=getattr(ctypes, "WinError", lambda code: FileNotFoundError(code, "weg")),
    )
    monkeypatch.setattr(w, "_NT", True)
    monkeypatch.setattr(w, "_WIN_GROESSE", (
        api_ctypes, wintypes.DWORD, lambda *_: 0xFFFFFFFF))
    with pytest.raises(FileNotFoundError) as fehler:
        w.belegter_platz(tmp_path / "weg" / "datei.bin")
    ergebnis = w.MessordnerGroessen()
    ergebnis.lesefehler(fehler.value)
    assert ergebnis.unlesbar == 0
