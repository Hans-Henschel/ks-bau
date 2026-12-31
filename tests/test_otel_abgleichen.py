"""#5849 E2: `otel_collector abgleichen` (Abfrage, Prozesse, Uhr und Programmstarts nachgestellt).

Gefangene Fehler: alte Einstellung laeuft weiter, Beenden ohne sicheren Grund, hartes Beenden
oder zweiter Start, Signal an fremde Prozesse, PowerShell in jedem Takt. Naechster Bestand:
test_otel_collector.py prueft `ensure`, das fremde Dienste nie anfasst.
"""
import json
import os
import sys
import types
from pathlib import Path

import pytest

import ablage_zustand
import herzschlag_nachzug as hn
import otel_collector as oc

PID = 4711
NEU = 4712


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

    def abfragen_(self):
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
        pid = int(befehl[-1])
        self.signale.append(pid)
        if self.endet:
            del self.lebend[pid]
        return types.SimpleNamespace(returncode=0)

    def popen(self, befehl, **_):
        self.starts.append(befehl)
        self.lebend[NEU] = ("otelcol-contrib", 3000.0)
        return types.SimpleNamespace(pid=NEU)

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
    for name, wert in (("CONFIG_PATH", w.config), ("PID_PATH", w.pid_datei),
                       ("STATE_DIR", w.pid_datei.parent), ("LOG_PATH", w.pid_datei.parent / "otelcol.log"),
                       ("_exe", lambda: str(w.exe)), ("_dienste_abfragen", w.abfragen_),
                       ("_prozess_stand", w.stand),
                       ("_prozess_lebt", lambda pid: pid in w.lebend),
                       ("erreichbar", lambda *a, **k: w.antwortet and bool(w.lebend)),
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


def test_fremder_prozess_an_konsole_kein_signal(monkeypatch):
    monkeypatch.setattr(oc, "SCHLAF", lambda s: None)
    fremd = Kern([PID, 99, 5])
    assert oc._sende_break(fremd, PID) == 4 and fremd.ereignisse == []
    allein = Kern([99, PID])  # Gegenprobe: Dienst und Helfer -> CTRL_BREAK an die Gruppe
    assert oc._sende_break(allein, PID) == 0 and allein.ereignisse == [(1, PID)]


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
@pytest.mark.parametrize("lage", ["start", "ersatz"])
@pytest.mark.parametrize("adresse", [None, "http://adresse.invalid"], ids=["fehlt", "gesetzt"])
def test_fehlende_adresse_steht_im_protokoll(welt, tmp_path, monkeypatch, lage, adresse):
    if adresse:
        monkeypatch.setenv("LANGFUSE_BASE_URL", adresse)
    else:
        monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    if lage == "start":
        welt.lebend.clear()
    else:
        welt.pfad = tmp_path / "alt.yaml"
    assert oc.abgleichen()["zustand"] == {"start": "gestartet", "ersatz": "ersetzt"}[lage]
    hinweise = [z["grund"] for z in welt.protokoll() if z["ereignis"] == "dienst_hinweis"]
    if adresse:
        assert hinweise == [] and adresse not in json.dumps(welt.protokoll())
    else:
        (grund,) = hinweise
        assert "LANGFUSE_BASE_URL fehlt" in grund and "Vorgabewert" in grund


# Audit 9cc07df19401, Einwand Schnellpruefung: echtes, nur lesendes Lesen des eigenen Prozesses.
def test_prozess_stand_liest_die_befehlszeile():
    stand = oc._prozess_stand(os.getpid())
    if os.name == "nt":
        # Eigener Interpreter statt Startart: xdist-Worker tragen "pytest" nicht in der Zeile.
        assert "python" in stand[0] and sys.orig_argv[0] in stand[2]
    else:
        assert stand is None
