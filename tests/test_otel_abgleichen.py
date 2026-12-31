"""#5849 E2: `otel_collector abgleichen` (Abfrage, Prozesse, Uhr und Programmstarts nachgestellt).

Gefangene Fehler: alte Einstellung laeuft weiter, Beenden ohne sicheren Grund, hartes Beenden
oder zweiter Start, Signal an fremde Prozesse, PowerShell in jedem Takt. Naechster Bestand:
test_otel_collector.py prueft `ensure`, das fremde Dienste nie anfasst.
"""
import ctypes
import json
import os
import sys
import tempfile
import types
from pathlib import Path

import pytest

import ablage_zustand
import herzschlag_nachzug as hn
import otel_collector as oc

PID = 4711
NEU = 4712


ECHTER_STAND = oc._prozess_stand  # vor jeder Attrappe gemerkt


class Welt:
    def __init__(self, tmp_path):
        self.config = tmp_path / "kopie" / "config" / "otel_collector.yaml"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("receivers: {}\n", encoding="utf-8")
        os.utime(self.config, (1000, 1000))
        self.exe = tmp_path / "otelcol-contrib.exe"
        self.exe.write_text("", encoding="utf-8")
        self.pid_datei = tmp_path / "zustand" / "otelcol.pid"
        self.pfad = self.config     # Einstellung des laufenden Dienstes
        self.gestartet = 2000.0
        self.dienste = None         # None: aus `lebend` abgeleitet
        self.abfrage_scheitert = False
        self.lebend = {PID: ("otelcol-contrib", self.gestartet)}
        self.zeile_unlesbar = False
        self.antwortet = True
        self.vorgabe_antwortet = True
        self.vorgabe_fragen = []    # (Host, Port) der Proben am Vorgabewert
        self.validate_rc = 0
        self.endet = True
        self.abfragen = 0
        self.signale = []
        self.starts = []
        self.zeit = 0.0

    def stand(self, pid):
        if pid not in self.lebend:
            return None
        zeile = None if self.zeile_unlesbar else 'otelcol-contrib.exe --config "%s"' % self.pfad
        return (*self.lebend[pid], zeile)

    def abfragen_(self, *name):
        self.gesucht = name
        self.abfragen += 1
        if self.abfrage_scheitert:
            return None
        if self.dienste is not None:
            return self.dienste
        return [(pid, self.pfad, start) for pid, (_, start) in self.lebend.items()]

    def run(self, befehl, **_):
        if "validate" in befehl:
            return types.SimpleNamespace(returncode=self.validate_rc)
        assert "konsole-abbruch" in befehl, befehl
        pid = int(befehl[-2])  # ... konsole-abbruch <pid> <startzeit>
        assert float(befehl[-1]) == self.lebend[pid][1]
        self.signale.append(pid)
        if self.endet:
            del self.lebend[pid]
        return types.SimpleNamespace(returncode=0)

    def popen(self, befehl, **_):
        self.starts.append(befehl)
        self.lebend[NEU] = (self.exe.stem, 3000.0)  # das gestartete Programm
        return types.SimpleNamespace(pid=NEU)

    def erreichbar(self, *ziel, **_):
        if ziel and ziel[1] != oc.EMPFAENGER_PORT:  # Probe am Vorgabewert, nicht der Empfaenger
            self.vorgabe_fragen.append(ziel)
            return self.vorgabe_antwortet
        return self.antwortet and bool(self.lebend)

    def schlaf(self, sekunden):
        self.zeit += sekunden

    def protokoll(self):
        pfad = Path(ablage_zustand.ordner()) / hn.PROTOKOLL_NAME
        if not pfad.exists():
            return []
        return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    monkeypatch.setenv("LF_BASIC", "platzhalter")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://langfuse.invalid")  # sonst: `dienst_hinweis`
    monkeypatch.delenv("KS_OTEL_COLLECTOR_ENDPOINT", raising=False)
    for name, wert in (("CONFIG_PATH", w.config), ("PID_PATH", w.pid_datei),
                       ("STATE_DIR", w.pid_datei.parent), ("LOG_PATH", w.pid_datei.parent / "otelcol.log"),
                       ("_exe", lambda: str(w.exe)), ("_dienste_abfragen", w.abfragen_),
                       ("_prozess_stand", w.stand),
                       ("_prozess_lebt", lambda pid: pid in w.lebend),
                       ("erreichbar", w.erreichbar),
                       ("UHR", lambda: w.zeit), ("SCHLAF", w.schlaf)):
        monkeypatch.setattr(oc, name, wert)
    monkeypatch.setattr(oc.subprocess, "run", w.run)
    monkeypatch.setattr(oc.subprocess, "Popen", w.popen)
    monkeypatch.setattr(oc.os, "kill", lambda *a: pytest.fail("hartes Beenden"))
    return w


def pid_schreiben(welt, text):
    welt.pid_datei.parent.mkdir(parents=True, exist_ok=True)
    welt.pid_datei.write_text(text, encoding="ascii")


@pytest.mark.parametrize("fall", ["fremd", "juenger"])
def test_fremde_einstellung_oder_juengere_datei_startet_neu(welt, tmp_path, fall):
    if fall == "fremd":
        welt.pfad = tmp_path / "alt" / "otel_collector.yaml"
    else:
        os.utime(welt.config, (2500, 2500))
    assert oc.abgleichen()["zustand"] == "ersetzt"
    assert welt.signale == [PID]
    assert [b[1:] for b in welt.starts] == [["--config", os.path.abspath(welt.config)]]
    (zeile,) = welt.protokoll()
    assert zeile["ereignis"] == "dienst_ersetzt" and zeile["zeit"]
    assert (zeile["grund"] == "Dienst mit fremder Einstellung ersetzt") is (fall == "fremd")


@pytest.mark.parametrize("fall", ["ungueltig", "ohne_zugang", "nicht_feststellbar", "zwei_dienste",
                                  "nichts_laeuft_ohne_zugang"])
def test_ohne_sicheren_grund_wird_nichts_beendet(welt, tmp_path, monkeypatch, fall):
    welt.pfad = tmp_path / "alt.yaml"  # ohne das Hindernis wuerde ersetzt
    if fall == "ungueltig":
        welt.validate_rc = 1
    elif fall == "nicht_feststellbar":
        welt.abfrage_scheitert = True
    elif fall == "zwei_dienste":
        welt.dienste = [(PID, welt.pfad, 2000.0), (NEU, welt.config, 2000.0)]
    else:
        monkeypatch.delenv("LF_BASIC")
        if fall == "nichts_laeuft_ohne_zugang":
            welt.lebend.clear()
    oc.abgleichen()
    assert welt.signale == [] and welt.starts == []
    (zeile,) = welt.protokoll()
    assert zeile["ereignis"] == "dienst_fehler" and zeile["grund"]


def test_laeuft_nichts_start_aus_kopie(welt):
    welt.lebend.clear()
    pid_schreiben(welt, "%d\n" % PID)  # verwaiste Nummer
    assert oc.abgleichen()["zustand"] == "gestartet"
    assert welt.signale == []
    assert [b[1:] for b in welt.starts] == [["--config", os.path.abspath(welt.config)]]
    assert welt.pid_datei.read_text(encoding="ascii").strip() == str(NEU)


def test_frist_abgelaufen_kein_hartes_ende_kein_zweiter_start(welt, tmp_path):
    welt.pfad = tmp_path / "alt.yaml"
    welt.endet = False
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.zeit >= 30 and welt.starts == [] and PID in welt.lebend
    assert "endet nicht in 30 s" in welt.protokoll()[-1]["grund"]
    assert welt.pid_datei.read_text(encoding="ascii").strip() == str(PID)  # er laeuft weiter
    oc.abgleichen()  # der naechste Takt versucht es wieder
    assert welt.signale == [PID, PID] and welt.starts == []


class Kern:
    """kernel32-Ersatz fuer den Hilfsprozess."""

    def __init__(self, an_konsole):
        self.an_konsole, self.ereignisse = an_konsole, []

    def FreeConsole(self):
        return 1

    def AttachConsole(self, pid):
        return 1

    def GetConsoleProcessList(self, liste, groesse):
        liste[:len(self.an_konsole)] = self.an_konsole
        return len(self.an_konsole)

    def GetCurrentProcessId(self):
        return 99

    def SetConsoleCtrlHandler(self, handler, an):
        return 1

    def GenerateConsoleCtrlEvent(self, ereignis, gruppe):
        self.ereignisse.append((ereignis, gruppe))
        return 1


def test_fremder_prozess_an_konsole_kein_signal(welt, monkeypatch):
    monkeypatch.setattr(oc, "SCHLAF", lambda s: None)
    fremd = Kern([PID, 99, 5])
    assert oc._sende_break(fremd, PID, welt.gestartet) == 4 and fremd.ereignisse == []
    allein = Kern([99, PID])  # Gegenprobe: Dienst und Helfer -> CTRL_BREAK an die Gruppe
    assert oc._sende_break(allein, PID, welt.gestartet) == 0 and allein.ereignisse == [(1, PID)]


# Audit 5543765a4d51, gc-1 (PID vor dem Senden neu vergeben). Nachbar: test_fremder_prozess_an_konsole_kein_signal.
@pytest.mark.parametrize("jetzt", [None, ("notepad", 2000.0), ("otelcol-contrib", 2500.0), oc.UNBEKANNT,
                                   ("otelcol-contrib", 2000.5)],
                         ids=["weg", "fremdes_programm", "anderer_dienst", "unbekannt", "binnen_1s"])
def test_helfer_prueft_den_dienst_vor_dem_signal(welt, monkeypatch, jetzt):
    monkeypatch.setattr(oc, "SCHLAF", lambda s: None)
    monkeypatch.setattr(oc, "_prozess_stand",
                        lambda pid: jetzt if jetzt in (None, oc.UNBEKANNT) else (*jetzt, None))
    kern = Kern([99, PID])
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(kernel32=kern), raising=False)
    assert oc.main(["konsole-abbruch", str(PID), repr(welt.gestartet)]) == 6
    assert kern.ereignisse == []


# Audit 5543765a4d51, cr-6 (anderer Programmname). Nachbar: test_fremde_einstellung_oder_juengere_datei_startet_neu.
@pytest.mark.parametrize("lage", ["passt", "ersatz"])
def test_prozessname_kommt_aus_dem_programm(welt, tmp_path, monkeypatch, lage):
    welt.exe = tmp_path / "otelcol.exe"
    welt.exe.write_text("", encoding="utf-8")
    welt.lebend = {PID: ("otelcol", welt.gestartet)}
    pid_schreiben(welt, f"{PID}\n")
    if lage == "ersatz":
        welt.pfad = tmp_path / "alt.yaml"
    assert oc.abgleichen()["zustand"] == {"passt": "passt", "ersatz": "ersetzt"}[lage]
    assert welt.abfragen == (0 if lage == "passt" else 1)
    assert lage == "passt" or welt.gesucht == ("otelcol",)


# Audit 5543765a4d51, cr-6. Nachbar: test_prozessname_kommt_aus_dem_programm.
def test_abfrage_sucht_den_programmnamen(monkeypatch):
    befehle = []

    def run(befehl, **_):
        befehle.append(befehl[-1])
        return types.SimpleNamespace(returncode=0, stdout="[]")

    monkeypatch.setattr(oc, "_exe", lambda: r"C:\werkzeug\OtelCol.exe")
    monkeypatch.setattr(oc, "os", types.SimpleNamespace(**{**vars(os), "name": "nt"}))
    monkeypatch.setattr(oc.subprocess, "run", run)
    assert oc._dienste_abfragen(oc._prozess_name()) == []
    assert "Name='otelcol.exe'" in befehle[0]


def test_alles_stimmt_keine_abfrage(welt):
    pid_schreiben(welt, "%d\n" % PID)
    assert oc.abgleichen()["zustand"] == "passt"
    assert welt.abfragen == 0 and welt.protokoll() == []


@pytest.mark.parametrize("fall", ["datei_fehlt", "unlesbar", "tot", "anderes_programm",
                                  "start_vor_datei", "einstellung_geaendert", "stumm",
                                  "fremde_einstellung", "zeile_unlesbar"])
def test_abweichung_loest_abfrage_aus(welt, fall):
    pid_schreiben(welt, "%d\n" % PID)
    if fall == "datei_fehlt":
        welt.pid_datei.unlink()
    elif fall == "unlesbar":
        pid_schreiben(welt, "kaputt")
    elif fall == "tot":
        pid_schreiben(welt, "1")
    elif fall == "anderes_programm":
        welt.lebend[5] = ("notepad", 2000.0)
        pid_schreiben(welt, "5")
        welt.dienste = [(PID, welt.config, 2000.0)]
    elif fall == "start_vor_datei":
        welt.lebend[PID] = ("otelcol-contrib", 500.0)
        welt.dienste = [(PID, welt.config, 2000.0)]
    elif fall == "einstellung_geaendert":
        os.utime(welt.config, (2500, 2500))
    elif fall == "fremde_einstellung":
        # Audit 9cc07df19401, Einwand Schnellpruefung: gleiche Nummer, frischer Start, fremde Datei.
        welt.pfad = welt.config.with_name("fremd.yaml")
    elif fall == "zeile_unlesbar":
        welt.zeile_unlesbar = True
    else:
        welt.antwortet = False
    oc.abgleichen()
    assert welt.abfragen == 1


def test_bestaetigter_dienst_steht_danach_in_pid_datei(welt):
    assert oc.abgleichen()["zustand"] == "bestaetigt"
    assert welt.pid_datei.read_text(encoding="ascii").strip() == str(PID)
    assert oc.abgleichen()["zustand"] == "passt"
    assert welt.abfragen == 1 and welt.signale == [] and welt.starts == []


# Audit 51974d0c193a, cr-1 (Erfolg direkt nach Popen). Nachbar: test_laeuft_nichts_start_aus_kopie.
@pytest.mark.parametrize("fall", ["beendet_sich", "stumm"])
def test_neuer_dienst_ohne_antwort_ist_kein_erfolg(welt, monkeypatch, fall):
    welt.lebend.clear()
    if fall == "beendet_sich":
        monkeypatch.setattr(oc.subprocess, "Popen", lambda *a, **k: types.SimpleNamespace(pid=NEU))
    else:
        welt.antwortet = False
    assert oc.abgleichen()["zustand"] == "fehlschlag"
    (zeile,) = welt.protokoll()
    assert zeile["ereignis"] == "dienst_fehler" and str(NEU) in zeile["grund"]
    assert (welt.zeit >= 30) is (fall == "stumm")  # ein toter Prozess wird sofort gemeldet


# Audit 993c48b9c7f1, cr-2 (Ersatz kann nicht starten). Nachbar: test_ohne_sicheren_grund_wird_nichts_beendet.
@pytest.mark.parametrize("gesperrt", ["log", "pid"])
def test_nicht_beschreibbare_ablage_beendet_nichts(welt, tmp_path, gesperrt):
    welt.pfad = tmp_path / "alt.yaml"  # ohne das Hindernis wuerde ersetzt
    ordner = oc.LOG_PATH if gesperrt == "log" else oc.PID_PATH
    ordner.mkdir(parents=True)  # ein Ordner laesst sich nicht zum Schreiben oeffnen
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [] and welt.starts == []
    erwartet = "nicht beschreibbar" if gesperrt == "log" else "nicht entfernbar"
    assert erwartet in welt.protokoll()[-1]["grund"]
    ordner.rmdir()
    assert oc._start_hindernis() is None and not welt.pid_datei.exists()  # keine leere Datei
    pid_schreiben(welt, "%d\n" % PID)
    os.utime(welt.pid_datei, (1500, 1500))
    assert oc._start_hindernis() is None and welt.pid_datei.stat().st_mtime == 1500


# Audit 9cc07df19401, cr-2. Nachbar: test_nicht_beschreibbare_ablage_beendet_nichts.
def test_pid_datei_nicht_entfernbar_dienst_laeuft_weiter(welt, tmp_path, monkeypatch):
    welt.pfad = tmp_path / "alt.yaml"
    pid_schreiben(welt, "%d\n" % PID)
    echt = Path.unlink

    def unlink(pfad, *a, **k):
        if pfad == oc.PID_PATH:
            raise PermissionError(13, "belegt")
        return echt(pfad, *a, **k)

    monkeypatch.setattr(Path, "unlink", unlink)
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [] and welt.starts == [] and PID in welt.lebend
    assert "nicht entfernbar" in welt.protokoll()[-1]["grund"]


# Audit 9cc07df19401, Durchsicht "Ausnahme verschweigt Befund". Nachbar: test_bestaetigter_dienst_steht_danach_in_pid_datei.
def test_ausnahme_im_abgleich_steht_im_protokoll(welt, monkeypatch):
    def merken(pid):
        raise PermissionError(13, "belegt")

    monkeypatch.setattr(oc, "_merken", merken)
    assert oc.abgleichen()["zustand"] == "fehlschlag"
    assert "PermissionError" in welt.protokoll()[-1]["grund"]


# Audit 47a658496fcb (PID nach gescheitertem Beenden). Nachbar: test_frist_abgelaufen_kein_hartes_ende_kein_zweiter_start.
@pytest.mark.parametrize("danach", [None, ("notepad", 2000.0), ("otelcol-contrib", 2500.0)],
                         ids=["weg", "fremdes_programm", "anderer_dienst"])
def test_vergebene_pid_wird_nicht_zurueckgeschrieben(welt, tmp_path, monkeypatch, danach):
    welt.pfad = tmp_path / "alt.yaml"
    pid_schreiben(welt, f"{PID}\n")

    def run(befehl, **k):
        if "validate" in befehl:  # der Dienst endet waehrend der Pruefung von selbst
            del welt.lebend[PID]
            if danach:
                welt.lebend[PID] = danach
        return welt.run(befehl, **k)

    monkeypatch.setattr(oc.subprocess, "run", run)
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert not welt.pid_datei.exists() and welt.signale == [] and welt.starts == []
    assert "PID-Datei nicht zurueckgeschrieben" in welt.protokoll()[-1]["grund"]


# Audit 47a658496fcb (Vorgabewert ohne LANGFUSE_BASE_URL). Nachbar: test_laeuft_nichts_start_aus_kopie.
# Audit e6422dd7cdef, gc-1: beim Ersatz entscheidet die Messung am Vorgabewert.
def vorgabe_schreiben(welt, zeile):
    welt.config.write_text(f"exporters:\n  {zeile}\n", encoding="utf-8")
    os.utime(welt.config, (1000, 1000))


VORGABE = "endpoint: ${env:LANGFUSE_BASE_URL:-http://vorgabe.invalid:3100}/api/public/otel"


@pytest.mark.parametrize("lage", ["start", "ersatz", "ersatz_stumm"])
@pytest.mark.parametrize("adresse", [None, "http://adresse.invalid"], ids=["fehlt", "gesetzt"])
def test_fehlende_adresse_steht_im_protokoll(welt, tmp_path, monkeypatch, lage, adresse):
    vorgabe_schreiben(welt, VORGABE)
    welt.vorgabe_antwortet = lage != "ersatz_stumm"
    if adresse:
        monkeypatch.setenv("LANGFUSE_BASE_URL", adresse)
    else:
        monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    if lage == "start":
        welt.lebend.clear()
    else:
        welt.pfad = tmp_path / "alt.yaml"
    blockiert = lage == "ersatz_stumm" and not adresse  # niemand am Vorgabewert
    erwartet = "nichts_getan" if blockiert else "gestartet" if lage == "start" else "ersetzt"
    assert oc.abgleichen()["zustand"] == erwartet
    gefragt = not adresse and lage != "start"
    assert welt.vorgabe_fragen == ([("vorgabe.invalid", 3100)] if gefragt else [])
    if blockiert:
        assert welt.signale == [] and welt.starts == [] and PID in welt.lebend
        (zeile,) = welt.protokoll()
        assert zeile["ereignis"] == "dienst_fehler"
        assert "LANGFUSE_BASE_URL fehlt" in zeile["grund"] and "antwortet nicht" in zeile["grund"]
        assert "laeuft weiter" in zeile["grund"]
        return
    hinweise = [z["grund"] for z in welt.protokoll() if z["ereignis"] == "dienst_hinweis"]
    if adresse:
        assert hinweise == [] and adresse not in json.dumps(welt.protokoll())
    else:
        (grund,) = hinweise
        assert "LANGFUSE_BASE_URL fehlt" in grund and "Vorgabewert" in grund


# Audit e6422dd7cdef, gc-1 (Vorgabewert nicht lesbar). Nachbar: test_fehlende_adresse_steht_im_protokoll.
@pytest.mark.parametrize("zeile", ["receivers: {}", "# " + VORGABE,
                                   "endpoint: ${env:LANGFUSE_BASE_URL:-http://127.0.0.1:kaputt}",
                                   "endpoint: ${env:LANGFUSE_BASE_URL:-ohne-schema}"],
                         ids=["fehlt", "auskommentiert", "port", "ohne_schema"])
def test_unlesbarer_vorgabewert_bleibt_hindernis(welt, tmp_path, monkeypatch, zeile):
    vorgabe_schreiben(welt, zeile)
    monkeypatch.delenv("LANGFUSE_BASE_URL")
    welt.pfad = tmp_path / "alt.yaml"
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [] and welt.starts == [] and welt.vorgabe_fragen == []
    assert "nicht lesbar" in welt.protokoll()[-1]["grund"]


# Audit e6422dd7cdef, gc-1: die versionierte Einstellung wird gelesen, nicht eine Konstante.
def test_vorgabewert_der_versionierten_einstellung(welt, tmp_path, monkeypatch):
    echt = Path(__file__).resolve().parent.parent / "config" / "otel_collector.yaml"
    monkeypatch.setattr(oc, "CONFIG_PATH", echt)
    monkeypatch.delenv("LANGFUSE_BASE_URL")
    welt.pfad = tmp_path / "alt.yaml"
    assert oc.abgleichen()["zustand"] == "ersetzt"
    assert welt.vorgabe_fragen == [("127.0.0.1", 3100)]


# Audit 9cc07df19401, Einwand Schnellpruefung: echtes, nur lesendes Lesen des eigenen Prozesses.
def test_prozess_stand_liest_die_befehlszeile():
    stand = oc._prozess_stand(os.getpid())
    if os.name == "nt":
        # Eigener Interpreter statt Startart: xdist-Worker tragen "pytest" nicht in der Zeile.
        assert "python" in stand[0] and sys.orig_argv[0] in stand[2]
    else:
        assert stand == oc.UNBEKANNT


def echtes_lesen(welt, monkeypatch):
    """Der echte `_prozess_stand` ueber einem kernel32-Ersatz; `stoerung` laesst ihn scheitern."""
    lage = types.SimpleNamespace(stoerung=None, fehler=0)

    def open_process(zugriff, erben, pid):
        lage.fehler = lage.stoerung if lage.stoerung in (5, 87) else 0 if pid in welt.lebend else 87
        return 0 if lage.fehler else pid

    def exit_code(handle, code):
        code._obj.value = 0 if lage.stoerung == "ende" else 259
        return lage.stoerung != "code"

    def name(handle, art, puffer, laenge):
        puffer.value = welt.lebend[handle][0] + ".exe"
        return lage.stoerung != "name"

    def zeiten(handle, erzeugt, *rest):
        ticks = int((welt.lebend[handle][1] + 11644473600) * 1e7)
        erzeugt._obj.dwHighDateTime, erzeugt._obj.dwLowDateTime = ticks >> 32, ticks & 0xFFFFFFFF
        return lage.stoerung != "zeiten"

    kern = types.SimpleNamespace(OpenProcess=open_process, GetExitCodeProcess=exit_code,
                                 QueryFullProcessImageNameW=name, GetProcessTimes=zeiten,
                                 CloseHandle=lambda handle: 1)
    echt = getattr(ctypes, "WinDLL", None)  # nur kernel32 ersetzen; die Ablage fragt shell32
    monkeypatch.setattr(ctypes, "WinDLL",
                        lambda name, *a, **k: kern if name == "kernel32" else echt(name, *a, **k),
                        raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: lage.fehler, raising=False)
    monkeypatch.setattr(oc, "os", types.SimpleNamespace(**{**vars(os), "name": "nt"}))
    monkeypatch.setattr(oc, "_befehlszeile", lambda handle: f'x --config "{welt.pfad}"')
    monkeypatch.setattr(oc, "_prozess_stand", ECHTER_STAND)
    return lage


# Audit 601ff755551a, cr-1 (nicht feststellbar gilt als beendet). Nachbar: test_prozess_stand_liest_die_befehlszeile.
@pytest.mark.parametrize("stoerung,lage_erwartet", [(5, "unbekannt"), ("code", "unbekannt"), ("name", "unbekannt"),
                                                    ("zeiten", "unbekannt"), (87, "beendet"),
                                                    ("ende", "beendet"), (None, "lebt")])
def test_beendet_nur_mit_beleg(welt, monkeypatch, stoerung, lage_erwartet):
    echtes_lesen(welt, monkeypatch).stoerung = stoerung
    stand = oc._prozess_stand(PID)
    if lage_erwartet == "beendet":
        assert stand is None
    elif lage_erwartet == "lebt":
        assert stand[:2] == ("otelcol-contrib", welt.gestartet)
    else:
        assert stand is not None and stand == oc.UNBEKANNT


# Audit 601ff755551a, cr-1. Nachbar: test_frist_abgelaufen_kein_hartes_ende_kein_zweiter_start.
@pytest.mark.parametrize("stoerung", [5, "name"])
def test_nicht_feststellbares_ende_kein_zweiter_start(welt, tmp_path, monkeypatch, stoerung):
    welt.pfad = tmp_path / "alt.yaml"
    welt.endet = False
    lage = echtes_lesen(welt, monkeypatch)

    def run(befehl, **k):
        if "konsole-abbruch" in befehl:  # erst nach dem Signal scheitert die Statusabfrage
            lage.stoerung = stoerung
        return welt.run(befehl, **k)

    monkeypatch.setattr(oc.subprocess, "run", run)
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [PID] and welt.starts == [] and welt.zeit >= 30
    assert "nicht belegt (Zustand nicht feststellbar)" in welt.protokoll()[-1]["grund"] and not welt.pid_datei.exists()


# Audit 601ff755551a, cr-1. Nachbar: test_neuer_dienst_ohne_antwort_ist_kein_erfolg.
def test_neuer_dienst_nicht_feststellbar_gilt_nicht_als_beendet(welt, monkeypatch):
    welt.lebend.clear()
    lage = echtes_lesen(welt, monkeypatch)

    def popen(befehl, **k):
        lage.stoerung = 5
        return welt.popen(befehl, **k)

    monkeypatch.setattr(oc.subprocess, "Popen", popen)
    assert oc.abgleichen()["zustand"] == "fehlschlag"
    grund = welt.protokoll()[-1]["grund"]
    assert "nicht feststellbar" in grund and "beendet" not in grund and welt.zeit >= 30


# Audit 601ff755551a, cr-2 (neue PID-Datei nicht anlegbar). Nachbar: test_nicht_beschreibbare_ablage_beendet_nichts.
@pytest.mark.parametrize("schritt", ["anlegen", "schreiben"])
def test_neue_datei_nicht_moeglich_beendet_nichts(welt, tmp_path, monkeypatch, schritt):
    welt.pfad = tmp_path / "alt.yaml"

    def voll(*a, **k):
        raise OSError(28, "voll")

    if schritt == "anlegen":
        monkeypatch.setattr(tempfile, "mkstemp", voll)
    else:
        echt = os.fdopen

        def fdopen(*a, **k):
            echt(*a, **k).close()
            voll()

        monkeypatch.setattr(os, "fdopen", fdopen)
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [] and welt.starts == []
    assert "nicht beschreibbar" in welt.protokoll()[-1]["grund"]
    assert list(oc.STATE_DIR.glob("*probe*")) == []


# Audit 601ff755551a, cr-2 (PID geht nach Popen verloren). Nachbar: test_nicht_beschreibbare_ablage_beendet_nichts.
@pytest.mark.parametrize("weg", ["starte", "abgleichen", "ensure"])
def test_pid_schreibfehler_behaelt_die_nummer(welt, monkeypatch, weg):
    welt.lebend.clear()
    echt = Path.write_text

    def write_text(pfad, text, *a, **k):
        if pfad == oc.PID_PATH:
            echt(pfad, text[:2], *a, **k)  # halb geschrieben: eine fremde Nummer
            raise OSError(28, "voll")
        return echt(pfad, text, *a, **k)

    monkeypatch.setattr(Path, "write_text", write_text)
    if weg == "starte":
        erg = oc.starte_dienst()
        assert erg["zustand"] == "fehlschlag" and erg["pid"] == NEU
        grund = erg["grund"]
    elif weg == "ensure":
        erg = oc.ensure_dienst()
        assert erg["zustand"] == "fehlschlag" and erg["gestartet"] is True
        grund = erg["grund"]
    else:
        assert oc.abgleichen()["zustand"] == "fehlschlag"
        grund = welt.protokoll()[-1]["grund"]
    assert f"PID {NEU}" in grund and "nicht geschrieben" in grund
    assert not welt.pid_datei.exists()


# Audit c59c4f04db6c (1 s Spielraum nach der ersten Lesung). Nachbar: test_vergebene_pid_wird_nicht_zurueckgeschrieben.
def test_nachfolger_binnen_einer_sekunde_ist_nicht_derselbe(welt, tmp_path, monkeypatch):
    welt.pfad = tmp_path / "alt.yaml"

    def run(befehl, **k):
        if "konsole-abbruch" not in befehl:
            return welt.run(befehl, **k)
        welt.lebend[PID] = ("otelcol-contrib", welt.gestartet + 0.5)  # neu vergeben
        return types.SimpleNamespace(returncode=6)

    monkeypatch.setattr(oc.subprocess, "run", run)
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert not welt.pid_datei.exists() and welt.starts == []
    assert "PID-Datei nicht zurueckgeschrieben" in welt.protokoll()[-1]["grund"]


# Audit 22bbc35bc46c (relativer --config-Pfad). Nachbar: test_abweichung_loest_abfrage_aus.
def test_relativer_config_pfad_ist_fremd(welt, monkeypatch):
    monkeypatch.chdir(welt.config.parent)  # hier zeigte der Text zufaellig auf unsere Datei
    welt.pfad = Path(welt.config.name)
    pid_schreiben(welt, f"{PID}\n")
    assert oc.abgleichen()["zustand"] == "ersetzt"
    assert welt.abfragen == 1 and welt.signale == [PID]
    assert welt.protokoll()[-1]["grund"] == oc.FREMD_ERSETZT


# Audit 3cb2db7a7b90 (Erfolg ohne Beleg fuer denselben Prozess). Nachbar: test_neuer_dienst_ohne_antwort_ist_kein_erfolg.
@pytest.mark.parametrize("fall", ["neu_vergeben_waehrend_antwort", "anderes_programm"])
def test_erfolg_nur_fuer_den_gestarteten_prozess(welt, monkeypatch, fall):
    welt.lebend.clear()

    def antwortet(*a, **k):
        if NEU not in welt.lebend:
            return False
        if fall == "neu_vergeben_waehrend_antwort":
            welt.lebend[NEU] = ("otelcol-contrib", 3000.5)
        return True

    monkeypatch.setattr(oc, "erreichbar", antwortet)
    if fall == "anderes_programm":
        def popen(befehl, **k):
            prozess = welt.popen(befehl, **k)
            welt.lebend[NEU] = ("notepad", 3000.0)
            return prozess

        monkeypatch.setattr(oc.subprocess, "Popen", popen)
    assert oc.abgleichen()["zustand"] == "fehlschlag"
    assert welt.protokoll()[-1]["ereignis"] == "dienst_fehler"


# Audit 3d58654bb57f, Runde 13 Punkt 2 (pythonw: stderr ist None). Nachbar: test_ausnahme_im_abgleich_steht_im_protokoll.
def test_hauptordner_rueckfall_ohne_stderr(monkeypatch, tmp_path):
    def kein_git(*a, **k):
        raise OSError("kein git")

    monkeypatch.setenv("KS_MAIN_ROOT", str(tmp_path / "leer"))
    monkeypatch.setattr(oc.subprocess, "run", kein_git)
    monkeypatch.setattr(oc, "_haupt_ordner_gemeldet", False)
    monkeypatch.setattr(oc.sys, "stderr", None)
    assert oc._haupt_ordner() == oc.REPO_ROOT


# Audit 3d58654bb57f, cr-2 (Dienst unter anderem Programmnamen). Nachbar: test_laeuft_nichts_start_aus_kopie.
@pytest.mark.parametrize("fall", ["anderer_name", "nicht_feststellbar", "nummer_neu_vergeben"])
def test_lebende_nummer_vor_der_datei_bleibt(welt, monkeypatch, fall):
    welt.lebend = {5: ("otelcol-alt", 500.0 if fall != "nummer_neu_vergeben" else 2000.0)}
    welt.dienste = []
    if fall == "nummer_neu_vergeben":  # das fremde Programm horcht nicht am Empfaenger
        monkeypatch.setattr(oc, "erreichbar", lambda *a, **k: NEU in welt.lebend)
    pid_schreiben(welt, "5\n")
    os.utime(welt.pid_datei, (1500, 1500))
    if fall == "nicht_feststellbar":
        monkeypatch.setattr(oc, "_prozess_stand", lambda pid: oc.UNBEKANNT if pid == 5 else welt.stand(pid))
    erg = oc.abgleichen()
    if fall == "nummer_neu_vergeben":  # juenger als die Datei: nicht mehr der Dienst
        assert erg["zustand"] == "gestartet"
        return
    assert erg["zustand"] == "nichts_getan" and welt.starts == [] and welt.signale == []
    assert welt.pid_datei.read_text(encoding="ascii").strip() == "5"
    (zeile,) = welt.protokoll()
    assert zeile["ereignis"] == "dienst_fehler" and "PID 5" in zeile["grund"]


# Audit 3d58654bb57f, cr-3 (Endpunkt zeigt woanders hin). Nachbar: test_ohne_sicheren_grund_wird_nichts_beendet.
@pytest.mark.parametrize("laeuft", [True, False], ids=["ersatz", "erststart"])
@pytest.mark.parametrize("ziel", ["http://sammler.invalid:4318", "http://127.0.0.1:9999",
                                  "http://127.0.0.1:kaputt"])
def test_fremder_empfaenger_ist_hindernis(welt, tmp_path, monkeypatch, ziel, laeuft):
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", ziel)
    welt.pfad = tmp_path / "alt.yaml"
    if not laeuft:
        welt.lebend.clear()
    assert oc.abgleichen()["zustand"] == "nichts_getan"
    assert welt.signale == [] and welt.starts == []
    (zeile,) = welt.protokoll()
    assert zeile["ereignis"] == "dienst_fehler" and "KS_OTEL_COLLECTOR_ENDPOINT" in zeile["grund"]


@pytest.mark.parametrize("ziel", ["http://localhost:4318", "127.0.0.1"])
def test_lokaler_empfaenger_ist_kein_hindernis(welt, monkeypatch, ziel):
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", ziel)
    welt.lebend.clear()
    assert oc.abgleichen()["zustand"] == "gestartet"
