"""Stopp B1–B22: echte isolierte Windows-Läufe, Rennen an der OS-Grenze.

V1: Mehrere echte Starts sind nötig: PID/Handle-Rennen und venv-Paare lassen
sich nicht durch einen einzigen Hüllen-Test belegen. Kein produktiver Lauf.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="WMI-Lösen, venv-Paar und Tod am gehaltenen Handle brauchen echte Dummy-Prozesse; die Attrappen-Tests derselben Datei teilen sich die Datei-Marke, weil die Prüfung nur je Datei oder an jedem Test zulässt",
    zustaendig="ticket-1113",
)

_REPO = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO / "scripts"


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(_SCRIPTS))
    import graph_starter as gs
    import prozess_kennung as pk
    return gs, pk


@pytest.fixture
def quittung(module, tmp_path, monkeypatch):
    gs, pk = module
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("1113", "ticket-1113"))
    monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "confirmed_same")
    stand = {"fehler": None, "vorhanden": False, "letzter_knoten": None}
    monkeypatch.setattr(gs, "_gp", lambda: SimpleNamespace(checkpoint_stand=lambda *a: stand))
    q = {"run_id": "probe", "welle_id": "ticket-1113", "set_id": "ticket-1113",
         "pid": 600, "started_at": "2026-11-13T12:00:00.123456+00:00",
         "log": str(tmp_path / "probe.log"), "checkpoint_db": None,
         "start_angaben": ["--build-out-dir", str(tmp_path / "bau")]}
    pfad = Path(gs._lauf_dateiname(q["welle_id"], q["run_id"], "json"))

    def schreiben():
        pfad.write_text(json.dumps(q), encoding="utf-8")

    schreiben()
    return gs, pk, q, pfad, schreiben


def _befund(pk, **werte):
    daten = {"ergebnis": "gestoppt", "grund": "", "mitglieder": [600],
             "beendet": [600], "ueberlebt": [], "verworfen": [], "schon_beendet": [],
             "grenze": pk._STOPP_GRENZE, "runden": 2, "tod_ms": {600: 1}}
    daten.update(werte)
    return daten


def _aufruf(gs):
    return gs.main(["stopp", "--run-id", "probe"])


@pytest.mark.parametrize("fall", ["B8", "B9", "B10", "B11", "B12"])
def test_b8_b12_nichts_beenden(quittung, monkeypatch, capsys, fall):
    gs, pk, q, pfad, schreiben = quittung
    texte = {"B8": "Quittung nennt keine Prozess-Nummer",
             "B9": "keine Lauf-Quittung gefunden", "B10": "Lauf endete regulär",
             "B11": "Prozess nicht mehr vorhanden", "B12": "bereits gestoppt am"}
    if fall == "B8":
        q["pid"] = None
    elif fall == "B9":
        q["welle_id"] = "andere-kennung"
    elif fall == "B10":
        q["ende"] = {"run_id": "probe", "exit_code": 2}
    elif fall == "B11":
        monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "dead")
    else:
        q["stopp"] = {"run_id": "probe", "stopped_at": q["started_at"], "beendet": [600]}
    schreiben()
    vorher = pfad.read_bytes()

    def verboten(*a, **kw):
        pytest.fail("Es darf kein Beenden stattfinden")

    monkeypatch.setattr(pk, "_stoppe_baum", verboten)
    assert _aufruf(gs) == (3 if fall in ("B8", "B9") else 1)
    assert texte[fall] in capsys.readouterr().out
    assert pfad.read_bytes() == vorher


def test_b22_posix_verweigert_laut(quittung, monkeypatch, capsys):
    """Unter POSIX beendet `stopp` nichts (Park #2023): laut, Exit 3, Quittung unverändert."""
    gs, pk, _q, pfad, _schreiben = quittung
    vorher = pfad.read_bytes()
    monkeypatch.setattr(gs, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: pytest.fail("Kein Kill"))
    monkeypatch.setattr(pk, "_marker_target_status",
                        lambda *a, **kw: pytest.fail("Keine Identitätsprüfung"))
    assert _aufruf(gs) == 3
    ausgabe = capsys.readouterr().out
    assert "Stopp unter POSIX nicht unterstützt" in ausgabe
    assert "#2023" in ausgabe and "nichts beendet" in ausgabe
    assert pfad.read_bytes() == vorher


def test_b22_kein_posix_kill_code_in_prozess_kennung(module):
    """Der POSIX-Kill-Zweig ist entfernt, nicht nur umgangen."""
    _gs, pk = module
    assert not hasattr(pk, "_stoppe_baum_posix")
    quelle = (_SCRIPTS / "prozess_kennung.py").read_text(encoding="utf-8")
    kopf = quelle[quelle.index("def _stoppe_baum("):]
    assert "killpg" not in kopf


@pytest.mark.parametrize("start", ["2026-11-13T12:00:00+00:00",
                                   "2026-11-13T12:00:00.123456", None])
def test_b21_keine_exakte_startzeit(quittung, monkeypatch, capsys, start):
    gs, pk, q, pfad, schreiben = quittung
    q["started_at"] = start
    schreiben()
    vorher = pfad.read_bytes()
    original = pk._stoppe_baum
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: pytest.fail("Kein Kill"))
    assert _aufruf(gs) == 3
    assert "keine exakte Startzeit" in capsys.readouterr().out
    assert pfad.read_bytes() == vorher
    assert original(600, start)["ergebnis"] == "unsicher"


def test_b13_start_nach_stopp_frei_auch_bei_pid_reuse(quittung):
    gs, pk, q, _pfad, schreiben = quittung
    # confirmed_same simuliert sogar eine Wiederverwendung im Status-Zeitfenster.
    q["stopp"] = {"run_id": "probe", "stopped_at": q["started_at"], "beendet": [600]}
    schreiben()
    assert gs._lebender_lauf("ticket-1113", "ticket-1113") is None


def test_b14_keine_marke_bei_ueberlebenden(quittung, monkeypatch, capsys):
    gs, pk, _q, pfad, _schreiben = quittung
    vorher = pfad.read_bytes()
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: _befund(
        pk, ergebnis="tod_nicht_nachweisbar", grund="Tod nicht nachweisbar",
        beendet=[], ueberlebt=[{"pid": 600, "grund": "Tod nicht nachweisbar"}]))
    assert _aufruf(gs) == 3
    assert "Tod nicht nachweisbar" in capsys.readouterr().out
    assert pfad.read_bytes() == vorher


def test_b15_endmarke_im_wettlauf(quittung, monkeypatch, capsys):
    gs, pk, q, pfad, schreiben = quittung

    def ende(*a):
        q["ende"] = {"run_id": "probe", "exit_code": 0}
        schreiben()
        return _befund(pk)

    monkeypatch.setattr(pk, "_stoppe_baum", ende)
    assert _aufruf(gs) == 1
    assert "Lauf endete im selben Moment regulär" in capsys.readouterr().out
    assert "stopp" not in json.loads(pfad.read_text(encoding="utf-8"))


class _Windows:
    """OS-Attrappe: jede Öffnung/Abfrage/Kill am eigenen Handle protokolliert."""

    def __init__(self, pk, monkeypatch, listen, ticks, eltern):
        self.pk = pk
        self.listen = iter(listen)
        self.letzte = {}
        self.ticks = ticks
        self.eltern = eltern
        self.kills = []
        self.offen = set()
        self.tot = set()
        self.haengt = set()
        self.reihenfolge = []
        self.oeffnen_fehler = {}  # pid -> Beenden-OpenProcess-Fehlercode
        self.lese_fehler = {}  # getrennte reine Leseöffnung
        self.prozesszeiten = {}  # explizite psutil-Datensätze; nie aus ticks ableiten
        self.letzter_fehler = 0
        self.letzte_fehler_pid = None
        self.ntstatus = {}  # pid oder (pid, Öffnungsrunde) -> Wert / Exception
        self.prozess_eintraege = {}  # ebenso -> (Eltern-PID, Name, Fäden) / None
        self.fehler_runden = {}
        self.diagnose_aufrufe = {"ntstatus": 0, "prozess_eintrag": 0}
        monkeypatch.setattr(pk, "_win_api",
                            lambda: {"k": self, "c": SimpleNamespace(
                                get_last_error=lambda: self.letzter_fehler)})
        monkeypatch.setattr(pk, "_win_handle", self.oeffnen)
        monkeypatch.setattr(pk, "_win_start_filetime", self.start)
        monkeypatch.setattr(pk, "_win_eltern_pid", self.frische_eltern)
        monkeypatch.setattr(pk, "_win_prozessliste", self.liste)
        monkeypatch.setattr(pk, "_win_letzter_ntstatus", self.letzter_ntstatus)
        monkeypatch.setattr(pk, "_win_prozess_eintrag", self.prozess_eintrag)
        # Die Basis-Attrappe besitzt diese Fremdgrenze; spezialisierte
        # Unterklassen stellen ihren eigenen psutil-Wrapper/Import bereit.
        if type(self) is _Windows:
            monkeypatch.setattr(pk, "_win_prozesszeiten", self.zeiten)

    def zeiten(self, pid, eltern):
        if pid in self.prozesszeiten:
            return self.prozesszeiten[pid]
        return ({"t1": None, "ppid": None, "t2": None, "eltern": None},
                [f"psutil-Auskunft in Attrappe nicht verfügbar: PID {pid}, Eltern {eltern}"])

    def oeffnen(self, pid, rechte):
        if not rechte & self.pk._PROCESS_TERMINATE:
            assert rechte == self.pk._PROCESS_QUERY_LIMITED_INFORMATION
            if pid in self.lese_fehler:
                self.letzter_fehler = self.lese_fehler[pid]
                return None
            self.offen.add(pid)
            self.reihenfolge.append(("lese_open", pid))
            return pid
        if pid in self.oeffnen_fehler:
            self.letzte_fehler_pid = pid
            self.fehler_runden[pid] = self.fehler_runden.get(pid, 0) + 1
            self.letzter_fehler = self.oeffnen_fehler[pid]
            self.reihenfolge.append(("open_fehler", pid))
            return None
        self.offen.add(pid)
        self.reihenfolge.append(("open", pid))
        return pid

    def diagnose(self, art, werte, pid):
        self.diagnose_aufrufe[art] += 1
        self.reihenfolge.append((art, pid))
        wert = werte.get((pid, self.fehler_runden[pid]), werte.get(pid))
        if isinstance(wert, Exception):
            raise wert
        return wert

    def letzter_ntstatus(self):
        return self.diagnose("ntstatus", self.ntstatus, self.letzte_fehler_pid)

    def prozess_eintrag(self, pid):
        return self.diagnose("prozess_eintrag", self.prozess_eintraege, pid)

    def start(self, handle):
        assert handle in self.offen
        self.reihenfolge.append(("start", handle))
        return self.ticks.get(handle)

    def frische_eltern(self, pid):
        assert pid in self.offen  # B16/B17: Zweitprüfung erst nach Öffnung
        self.reihenfolge.append(("eltern", pid))
        return self.eltern.get(pid)

    def liste(self):
        self.letzte = next(self.listen, self.letzte)
        return self.letzte

    def WaitForSingleObject(self, handle, ms):
        assert handle in self.offen
        return self.pk._WAIT_OBJECT_0 if handle in self.tot else self.pk._WAIT_TIMEOUT

    def TerminateProcess(self, handle, code):
        assert handle in self.offen
        assert self.reihenfolge[-1] == ("start", handle)
        assert handle not in self.kills
        self.kills.append(handle)
        if handle not in self.haengt:
            self.tot.add(handle)
        return True

    def CloseHandle(self, handle):
        self.offen.remove(handle)


def _windows_stop(pk, welt):
    zeit = pk._FILETIME_EPOCHE + timedelta(microseconds=welt.ticks[600] // 10)
    return pk._stoppe_baum_windows(600, zeit, _befund(
        pk, ergebnis="unsicher", mitglieder=[], beendet=[], runden=0, tod_ms={}))


@pytest.mark.parametrize("fall", ["B16", "B17", "B18", "B19", "B14"])
def test_windows_rennen_plattformunabhaengig(module, monkeypatch, fall):
    _gs, pk = module
    ticks = {600: 10000000, 700: 20000000, 800: 30000000}
    eltern = {700: 600, 800: 700}
    listen = [{600: 500, 700: 600}, {}]
    if fall == "B16":
        eltern[700] = 999
    elif fall == "B17":
        ticks[700] = ticks[600] - 1
    elif fall == "B18":
        listen = [{700: 600}, {800: 777}, {}]
    elif fall == "B19":
        listen = [{700: 600}, {800: 700}, {}]
    welt = _Windows(pk, monkeypatch, listen, ticks, eltern)
    if fall == "B14":
        welt.haengt.add(600)
    befund = _windows_stop(pk, welt)
    assert not welt.offen
    assert welt.kills[0] == 600
    if fall in ("B16", "B17"):
        assert befund["ergebnis"] == "gestoppt"
        assert welt.kills == [600]
        assert befund["verworfen"] == [{"pid": 700, "grund":
            "Eltern-Nummer passt nicht" if fall == "B16" else
            "Startzeit liegt nicht nach dem Elternprozess"}]
    elif fall == "B18":
        assert welt.kills == [600, 700]
        assert all(p["pid"] != 800 for p in befund["verworfen"])
        assert befund["ergebnis"] == "gestoppt"
        assert "vor oder während" in befund["grenze"]
    elif fall == "B19":
        assert welt.kills == [600, 700, 800]
        assert befund["runden"] == 3
        assert befund["ergebnis"] == "gestoppt"
    else:
        assert welt.kills.count(600) == 1
        assert befund["ergebnis"] == "tod_nicht_nachweisbar"
        assert befund["ueberlebt"][0]["pid"] == 600


@pytest.mark.parametrize("code", [87, 5])
def test_kandidat_handle_nicht_zu_oeffnen(module, monkeypatch, code):
    """87 = Prozess existiert nicht mehr (schon beendet, kein Kill, kein
    Überlebender); Fehler 5 bleibt bei bestätigtem Kandidaten laut."""
    _gs, pk = module
    ticks = {600: 10000000}
    # Derselbe Kandidat in mehreren Runden/Snapshots: Eintrag nur einmal.
    listen = ([{700: 600}, {700: 600}, {}] if code == 87 else
              [{700: 600}, {700: 600}, {700: 600}, {700: 600}, {}])
    welt = _Windows(pk, monkeypatch, listen, ticks, {})
    welt.oeffnen_fehler[700] = code
    befund = _windows_stop(pk, welt)
    assert welt.kills == [600]
    assert not welt.offen
    if code == 87:
        assert befund["schon_beendet"] == [700]
        assert befund["ueberlebt"] == []
        assert befund["ergebnis"] == "gestoppt"
    else:
        assert befund["schon_beendet"] == []
        assert befund["ueberlebt"] == [{
            "pid": 700, "grund": "Kind-Handle nicht zu öffnen (Win32-Fehler 5); "
            "Grundcode: nicht lesbar; Eltern: nicht lesbar; "
            "Name: nicht lesbar; Fäden: nicht lesbar"}]
        assert befund["ergebnis"] == "tod_nicht_nachweisbar"


@pytest.mark.parametrize("frisch", [{}, {700: 999}])
def test_kandidat_handle_fehler_kind_nachweislich_beendet(module, monkeypatch, frisch):
    """Fehlende PID und neu vergebene PID sind nicht mehr unser Kind."""
    _gs, pk = module
    welt = _Windows(pk, monkeypatch, [{700: 600}, frisch, {}], {600: 10000000}, {})
    welt.oeffnen_fehler[700] = 5
    lesungen = []

    def liste():
        lesungen.append(True)
        return welt.liste()

    monkeypatch.setattr(pk, "_win_prozessliste", liste)
    befund = _windows_stop(pk, welt)
    assert befund["schon_beendet"] == [700]
    assert befund["ueberlebt"] == []
    assert befund["ergebnis"] == "gestoppt"
    assert len(lesungen) == 3  # Fund, genau ein Nachweis, bestehender Nach-Snapshot.
    assert welt.kills == [600]
    assert not welt.offen


def test_kandidat_handle_fehler_liste_unlesbar_bleibt_unsicher(module, monkeypatch):
    _gs, pk = module
    welt = _Windows(pk, monkeypatch, [], {600: 10000000}, {})
    welt.oeffnen_fehler[700] = 5
    lesungen = []

    def liste():
        lesungen.append(True)
        if len(lesungen) == 1:
            return {700: 600}
        raise OSError("Prozessliste nicht lesbar")

    monkeypatch.setattr(pk, "_win_prozessliste", liste)
    befund = _windows_stop(pk, welt)
    assert befund["ergebnis"] == "unsicher"
    assert befund["grund"] == "Prozessliste nicht lesbar"
    assert befund["schon_beendet"] == []
    assert len(lesungen) == 2
    assert welt.kills == []
    assert not welt.offen


def test_kandidat_handle_fehlercode_vor_frischer_liste_sichern(module, monkeypatch):
    _gs, pk = module
    welt = _Windows(pk, monkeypatch, [{700: 600}, {700: 600}, {}],
                    {600: 10000000}, {})
    welt.oeffnen_fehler[700] = 5

    def liste():
        welt.letzter_fehler = 18  # Snapshot-API überschreibt den OpenProcess-Fehler.
        return welt.liste()

    monkeypatch.setattr(pk, "_win_prozessliste", liste)
    befund = _windows_stop(pk, welt)
    assert befund["ueberlebt"] == [{
        "pid": 700, "grund": "Kind-Handle nicht zu öffnen (Win32-Fehler 5); "
        "Grundcode: nicht lesbar; Eltern: nicht lesbar; "
        "Name: nicht lesbar; Fäden: nicht lesbar"}]
    assert befund["ergebnis"] == "tod_nicht_nachweisbar"
    assert not welt.offen


def test_b11_toter_lauf_mit_gerundeter_quittung(quittung, monkeypatch, capsys):
    """Prüfreihenfolge: tot gilt vor der Formatprüfung der Startzeit (B11)."""
    gs, pk, q, pfad, schreiben = quittung
    q["started_at"] = "2026-11-13T12:00:00+00:00"  # gerundet, nicht exakt
    schreiben()
    vorher = pfad.read_bytes()
    monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "dead")
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: pytest.fail("Kein Kill"))
    assert _aufruf(gs) == 1
    assert "Prozess nicht mehr vorhanden" in capsys.readouterr().out
    assert pfad.read_bytes() == vorher


def test_b18_b19_marke_und_status(quittung, monkeypatch, capsys):
    gs, pk, _q, pfad, _schreiben = quittung
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: _befund(pk, beendet=[600, 700]))
    assert _aufruf(gs) == 0
    marke = json.loads(pfad.read_text(encoding="utf-8"))["stopp"]
    assert marke["grenze"] == pk._STOPP_GRENZE
    assert "vor oder während" in marke["grenze"]
    monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "unsafe")
    assert gs.main(["status", "--run-id", "probe"]) == 1
    ausgabe = capsys.readouterr().out
    assert "Zustand: gestoppt (2 gefundene Prozesse beendet; nicht gefundene Waisen möglich)" in ausgabe
    assert "git -C" in ausgabe
    assert "kein Prozess übrig" not in ausgabe


# 60 s Ereignis-Kappe: H2/H6-Testschutz, Quelle tests/_prozess.py KIND_KAPPE_S.
# Überschreitung macht die Probe rot; keine Produkt-Laufzeitgrenze.
_TEST_KAPPE_S = 60
# 10 ms Polltakt für Test-Ereignisse; zu grob verzögert nur die Probe.
_TAKT_S = 0.01
_ECHT = pytest.mark.skipif(os.name != "nt", reason="Windows-Handles und WMI")



def _ereignis_diagnose(pfade, erzeuger, pk):
    """Nur belegte Erzeuger am gehaltenen Griff, nie Zustand fremder Eltern."""
    zeilen = []
    for pfad in pfade:
        try:
            json.loads(pfad.read_text(encoding="utf-8"))
            continue
        except FileNotFoundError:
            datei = "fehlt"
        except (OSError, ValueError) as exc:
            datei = f"vorhanden, aber noch nicht lesbares JSON ({type(exc).__name__}: {exc})"
        identitaet = erzeuger.get(pfad)
        zustand = "Erzeuger unbekannt/nicht lesbar"
        if identitaet is not None:
            pid, handle, ticks, quelle = identitaet
            zustand = f"Erzeuger PID {pid}, Startidentität {ticks} FILETIME ({quelle}); "
            try:
                if pk._win_start_filetime(handle) != ticks:
                    zustand += "Erzeugerzustand nicht lesbar (Startidentität abweichend)"
                else:
                    # Quelle: bestehendes Windows-Wait-Muster, 0 ms = kein Warten.
                    wert = pk._win_api()["k"].WaitForSingleObject(handle, 0)
                    zustand += {pk._WAIT_OBJECT_0: "Erzeuger beendet",
                                pk._WAIT_TIMEOUT: "Erzeuger lebt"}.get(
                                    wert, "Erzeugerzustand nicht lesbar")
            except Exception as exc:
                zustand += f"Erzeugerzustand nicht lesbar ({type(exc).__name__}: {exc})"
        zeilen.append(f"{pfad}: {datei}; {zustand}")
    return "\n".join(zeilen)


def _spur_diagnose(ordner, eltern, pk, signale):
    """b6-Messspur und Prozesszustände, niemals ein Dateierzeuger-Beweis."""
    zeilen = []

    def fehler(schritt, exc):
        zeilen.append(f"{schritt}: nicht lesbar ({type(exc).__name__}: {exc})")

    try:
        zeilen.append("Signal-Datei noch vorhanden" if (ordner / "spawn").exists()
                      else "Signal-Datei nicht mehr vorhanden")
    except Exception as exc:
        fehler("Signal-Datei", exc)
    try:
        pid, handle, ticks = eltern
        kopf = f"Eltern-Programm Ebene 1 PID {pid}: "
        if ticks is None or pk._win_start_filetime(handle) != ticks:
            zeilen.append(kopf + "nicht lesbar (Startidentität nicht bestätigt)")
        else:
            wert = pk._win_api()["k"].WaitForSingleObject(handle, 0)
            zustand = {pk._WAIT_OBJECT_0: "beendet", pk._WAIT_TIMEOUT: "lebt"}.get(wert)
            zeilen.append(kopf + (zustand + " (Startidentität bestätigt)" if zustand
                                  else f"nicht lesbar (Warteergebnis {wert})"))
    except Exception as exc:
        fehler("Eltern-Programm Ebene 1", exc)

    spur = ordner / "1.spur"
    try:
        eintraege = spur.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        eintraege = []
        zeilen.append("Spur leer: Ebene 1 hat nichts aufgezeichnet (Datei fehlt)")
    except Exception as exc:
        fehler(str(spur), exc)
        zeilen.append("Spur lückenhaft oder leer: Aufzeichnung nicht verfügbar")
        return "\n".join(zeilen)
    else:
        if not eintraege:
            zeilen.append("Spur leer: Ebene 1 hat nichts aufgezeichnet")
    # Plan W14: 20 Anzeigezeilen (Eigenwert); alle Einträge zur Identität lesen.
    jetzt = time.time()
    kinder = {}
    schritte = ("Signal gesehen", "Signal entfernt", "Kindstart angefordert", "gestartete Nummer")
    gruppen = {signal: set() for signal in range(1, signale + 1)}
    for index, eintrag in enumerate(eintraege):
        signal = re.search(r"; Signal (\d+)$", eintrag)
        if signal and int(signal[1]) in gruppen:
            for schritt in schritte:
                if re.match(r"\S+ 1 " + re.escape(schritt) + r"\b", eintrag):
                    gruppen[int(signal[1])].add(schritt)
        if index < 20:
            try:
                alter = jetzt - float(eintrag.split()[0])
                zeilen.append(f"{eintrag} (Alter ungefähr {alter:.3f} s)")
            except (ValueError, IndexError) as exc:
                zeilen.append(eintrag)
                fehler("Spur-Zeitstempel", exc)
        treffer = re.search(r"gestartete Nummer (\d+) \(Starter oder Kind, Zuordnung offen\) gestartet; FILETIME (\d+|unbekannt)", eintrag)
        if treffer:
            pid = int(treffer[1])
            kinder[pid] = int(treffer[2]) if treffer[2] != "unbekannt" else None
    if len(eintraege) > 20:
        zeilen.append(f"… {len(eintraege) - 20} weitere Zeilen nicht gezeigt")
    for signal, vorhanden in gruppen.items():
        fehlend = [schritt for schritt in schritte if schritt not in vorhanden]
        if fehlend:
            gruppe = "Signal-Gruppe fehlt; " if not vorhanden else ""
            zeilen.append(f"Spur lückenhaft oder leer: Signal {signal}: {gruppe}"
                          + "fehlende Schritte: " + ", ".join(fehlend))
    for pid, ticks in kinder.items():
        kopf = f"gestartete Nummer {pid} (Starter oder Kind, Zuordnung offen): "
        if ticks is None:
            zeilen.append(kopf + "Kind-Identität unbekannt")
            continue
        handle = None
        try:
            api = pk._win_api()
            # Nur der folgende Öffnungsversuch darf den Diagnosefehler liefern;
            # ein fehlender Griff ohne API-Fehler erbt keinen alten LastError.
            api["c"].set_last_error(0)
            handle = pk._win_handle(pid, pk._PROCESS_QUERY_LIMITED_INFORMATION | pk._SYNCHRONIZE)
            code = api["c"].get_last_error() if not handle else None
            if not handle:
                if code not in (0, 87):
                    zeilen.append(kopf + f"nicht abfragbar (Win32-Fehler {code})")
                else:
                    zeilen.append(kopf + "Prozess nicht mehr vorhanden; frühere Identität nicht erneut prüfbar")
                continue
            frisch = pk._win_start_filetime(handle)
            if frisch is None:
                zeilen.append(kopf + "nicht lesbar (Startzeit nicht verfügbar)")
            elif frisch != ticks:
                zeilen.append(kopf + "Nummer neu vergeben (Startzeit weicht ab)")
            else:
                wert = api["k"].WaitForSingleObject(handle, 0)
                zustand = {pk._WAIT_OBJECT_0: "beendet (per Handle bestätigt)",
                           pk._WAIT_TIMEOUT: "lebt (Startzeit passt)"}.get(wert)
                zeilen.append(kopf + (zustand or f"nicht lesbar (Warteergebnis {wert})"))
        except Exception as exc:
            fehler(f"gestartete Nummer {pid} (Starter oder Kind, Zuordnung offen)", exc)
        finally:
            if handle:
                try:
                    if not api["k"].CloseHandle(handle):
                        zeilen.append(kopf + f"CloseHandle nicht lesbar (Win32-Fehler {api['c'].get_last_error()})")
                except Exception as exc:
                    fehler(f"gestartete Nummer {pid} (Starter oder Kind, Zuordnung offen) CloseHandle", exc)
    return "\n".join(zeilen)


def _warte(funktion, diagnose=None):
    ende = time.perf_counter() + _TEST_KAPPE_S
    while True:
        wert = funktion()
        if wert:
            return wert
        if time.perf_counter() >= ende:
            text = f"Dummy-Ereignis nach {_TEST_KAPPE_S} s nicht bereit"
            if diagnose is not None:
                try:
                    text += "\n" + diagnose()
                except Exception as exc:
                    text += f"\nDiagnose nicht lesbar ({type(exc).__name__}: {exc})"
            pytest.fail(text)
        time.sleep(_TAKT_S)


_DUMMY = '''import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[3])
import prozess_kennung as pk
ordner = Path(sys.argv[1])
ebene = int(sys.argv[2])
pfad = ordner / (str(ebene) + '.json')
pfad.write_text(json.dumps({'pid': os.getpid(), 'start': pk._pid_start_time_iso(os.getpid())}), encoding='utf-8')
print('[dummy] Start Ebene', ebene, flush=True)
if ebene < 2:
    # CREATE_NO_WINDOW gibt dem Kind eine eigene unsichtbare Konsole, die der
    # Enkel erbt (kein Fenster; Messung K2/K3, Ticket #2270). Die Waise hängt
    # so nicht an der Konsole des Starters; B7 prüft, dass sie ihn überlebt.
    subprocess.Popen([sys.executable, __file__, str(ordner), str(ebene + 1), sys.argv[3]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
while True:
    print('[dummy] lebt', ebene, flush=True)
    time.sleep(0.1)
'''


@pytest.fixture
def dummy(module, tmp_path, monkeypatch):
    """Nur Test-Dateien liefern PIDs; Handles und OS-Startzeit bestätigen sie."""
    gs, pk = module
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("1113", "ticket-1113"))
    stand = {"fehler": None, "vorhanden": False, "letzter_knoten": None}
    monkeypatch.setattr(gs, "_gp", lambda: SimpleNamespace(checkpoint_stand=lambda *a: stand))
    script = tmp_path / "dummy.py"
    script.write_text(_DUMMY, encoding="utf-8")
    handles = {}
    vorgaenger = []
    ergebnisse = []

    def festhalten(pid, iso):
        if pid in handles:
            return handles[pid][0]
        handle = pk._win_handle(pid, pk._PROCESS_TERMINATE
                                | pk._PROCESS_QUERY_LIMITED_INFORMATION | pk._SYNCHRONIZE)
        assert handle, f"Dummy-Handle nicht zu öffnen: {pid}"
        ticks = pk._win_start_filetime(handle)
        assert ticks is not None
        echt = (pk._FILETIME_EPOCHE + timedelta(microseconds=ticks // 10)).isoformat()
        assert echt == iso, "Dummy-Identität weicht ab, kein Kill erlaubt"
        handles[pid] = handle, ticks
        return handle

    def starten(python=None):
        q = {"run_id": "probe", "welle_id": "ticket-1113", "set_id": "ticket-1113",
             "pid": None, "started_at": None,
             "log": gs._lauf_dateiname("ticket-1113", "probe", "log"), "checkpoint_db": None,
             "start_angaben": ["--build-out-dir", str(tmp_path)]}
        pfad = Path(gs._lauf_dateiname(q["welle_id"], "probe", "json"))
        pfad.write_text(json.dumps(q), encoding="utf-8")
        start = gs._starte_lauf([str(script), str(tmp_path), "0", str(_SCRIPTS)],
                               python or sys.executable, q["log"])
        assert not start.gestorben
        # Die Wurzelidentität stammt vom Start, nicht aus einer fehlenden Datei.
        wurzel_handle = festhalten(start.pid, start.started_at)
        erzeuger = {tmp_path / "0.json": (
            start.pid, wurzel_handle, handles[start.pid][1], "Startquittung + gehaltenes Handle")}

        def bereit():
            ebenen = []
            try:
                for i in range(3):
                    ebene = json.loads((tmp_path / f"{i}.json").read_text(encoding="utf-8"))
                    festhalten(ebene["pid"], ebene["start"])
                    ebenen.append(ebene)
                return ebenen
            except (FileNotFoundError, ValueError):
                return None

        ebenen = _warte(bereit, lambda: _ereignis_diagnose(
            [tmp_path / f"{i}.json" for i in range(3)], erzeuger, pk))
        for ebene in ebenen:
            festhalten(ebene["pid"], ebene["start"])
        assert ebenen[0]["pid"] == start.pid
        # venv-Vorboten sind zusätzliche eigene Prozesse: Eltern erst am Handle
        # bestätigen, nicht allein wegen gleicher Bildnamen als Testprozesse nehmen.
        root = ebenen[0]["pid"]
        interpreter = python or sys.executable
        _bilder, ist_paar = gs._start_bilder(interpreter)
        if ist_paar:
            eltern = pk._win_eltern_pid(root)
            iso = pk._pid_start_time_iso(eltern)
            handle = festhalten(eltern, iso)
            assert pk._win_eltern_pid(root) == eltern
            assert pk._win_start_filetime(handle) < handles[root][1]
            vorgaenger.append(eltern)
        q = json.loads(pfad.read_text(encoding="utf-8"))
        return q, pfad, ebenen

    original = pk._stoppe_baum

    def messen(*a):
        befund = original(*a)
        ergebnisse.append(befund)
        return befund

    monkeypatch.setattr(pk, "_stoppe_baum", messen)
    try:
        yield SimpleNamespace(gs=gs, pk=pk, starten=starten, handles=handles,
                              festhalten=festhalten, vorgaenger=vorgaenger,
                              ergebnisse=ergebnisse, tmp=tmp_path)
    finally:
        api = pk._win_api()
        k = api["k"]
        # W11 Fassung 2: alle Handles bearbeiten, Fehler erst danach gemeinsam
        # melden; je Handle genau ein Schließversuch, auch bei Identitätsfehler.
        fehler = []
        for pid, (handle, ticks) in handles.items():
            try:
                assert pk._win_start_filetime(handle) == ticks, "Kein Cleanup ohne Identität"
                # Bestandswert 0 ms: nur Zustand lesen, nicht warten.
                zustand = k.WaitForSingleObject(handle, 0)
                if zustand != pk._WAIT_OBJECT_0:
                    assert zustand == pk._WAIT_TIMEOUT, f"Prozesszustand nicht lesbar: {zustand}"
                    ok = k.TerminateProcess(handle, 1)
                    kill_fehler = None if ok else api["c"].get_last_error()
                    # Bestandsfenster _STOPP_TOD_WARTE_MS, auch bei Selbstende
                    # während TerminateProcess: nur das Signal beweist den Tod.
                    tod = k.WaitForSingleObject(handle, pk._STOPP_TOD_WARTE_MS)
                    if tod != pk._WAIT_OBJECT_0:
                        grund = f"Tod nicht nachweisbar (Warteergebnis {tod})"
                        if not ok:
                            grund += f"; Beenden verweigert (Win32-Fehler {kill_fehler})"
                        fehler.append(f"Dummy-Cleanup {pid}: {grund}")
            except Exception as exc:
                fehler.append(f"Dummy-Cleanup {pid}: {type(exc).__name__}: {exc}")
            finally:
                try:
                    if not k.CloseHandle(handle):
                        code = api["c"].get_last_error()
                        fehler.append(f"Dummy-Cleanup {pid}: CloseHandle Win32-Fehler {code}")
                except Exception as exc:
                    fehler.append(f"Dummy-Cleanup {pid}: CloseHandle {type(exc).__name__}: {exc}")
        # Nach dem Tod der Prozesse gibt Windows ihre Datei-Handles erst
        # verzögert frei (WinError 32 beim Löschen von pytest-basetemp, Lauf
        # 43805234274). Erst weitergeben, wenn jede Datei im tmp-Ordner
        # nachweislich wieder umbenennbar (= löschbar) ist.
        try:
            _warte_dateien_frei(tmp_path)
        except (Exception, pytest.fail.Exception) as exc:
            fehler.append(f"Dummy-Dateifreigabe: {type(exc).__name__}: {exc}")
        if fehler:
            pytest.fail("\n".join(fehler))


def _warte_dateien_frei(ordner):
    """Wartet, bis keine Datei unter `ordner` mehr von einem Prozess gehalten wird.

    Probe = Umbenennen und zurück; Windows verweigert es bei offenem Handle ohne
    Löschfreigabe (WinError 32), also exakt die Bedingung, an der pytest beim
    Aufräumen von basetemp scheitert. Kappe `_TEST_KAPPE_S`; danach rot mit
    Dateinamen statt INTERNALERROR im pytest-Abschluss."""
    ende = time.perf_counter() + _TEST_KAPPE_S
    belegt = {}
    while True:
        belegt.clear()
        for datei in Path(ordner).rglob("*"):
            if not datei.is_file():
                continue
            probe = datei.with_name(datei.name + ".frei-probe")
            try:
                os.replace(datei, probe)
                os.replace(probe, datei)
            except FileNotFoundError:
                continue
            except OSError as exc:
                belegt[str(datei)] = str(exc)
        if not belegt:
            return
        assert time.perf_counter() < ende, f"Datei nach {_TEST_KAPPE_S} s noch belegt: {belegt}"
        time.sleep(_TAKT_S)


def _paare_in_prozessliste(pk, paare):
    """Frischer Toolhelp-Snapshot; Treffer = Paar (PID, Startzeit) steht noch dort.

    Eine neu vergebene PID mit anderer Startzeit ist kein Treffer (PID-Reuse)."""
    treffer = []
    for pid in pk._win_prozessliste():
        for alt_pid, alt_start in paare:
            if pid == alt_pid and pk._pid_start_time_iso(pid) == alt_start:
                treffer.append((pid, alt_start))
    return treffer


def _bericht_schreiben(zeilen):
    """Lauf-Beleg als Datei; `_runtime` ist git-ignoriert. Anhängen, nie überschreiben."""
    ziel = Path(__file__).resolve().parents[1] / "_runtime" / "t1113" / "echtprobe_bericht.txt"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with ziel.open("a", encoding="utf-8") as f:
        f.write(chr(10).join(zeilen) + chr(10) + chr(10))
    return ziel


@_ECHT
def test_b1_b2_b5_echter_loesen_weg(dummy, capsys, record_property):
    q, pfad, ebenen = dummy.starten()
    vorher = [(e["pid"], e["start"]) for e in ebenen]
    # Fremdprozess gleichen Bilds, aber nicht im Laufbaum. Popen hält sein Handle.
    fremd = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                             stdin=subprocess.DEVNULL)
    try:
        dummy.festhalten(fremd.pid, dummy.pk._pid_start_time_iso(fremd.pid))
        assert _aufruf(dummy.gs) == 0
        k = dummy.pk._win_api()["k"]
        for ebene in ebenen:
            assert k.WaitForSingleObject(dummy.handles[ebene["pid"]][0], 0) == dummy.pk._WAIT_OBJECT_0
        assert k.WaitForSingleObject(dummy.handles[fremd.pid][0], 0) == dummy.pk._WAIT_TIMEOUT
        marke = json.loads(pfad.read_text(encoding="utf-8"))["stopp"]
        assert not marke["ueberlebt"] and not marke["verworfen"]
        assert marke["grenze"] == dummy.pk._STOPP_GRENZE
        assert "Stopp" in Path(q["log"]).read_text(encoding="utf-8")
        assert dummy.gs.main(["status", "--run-id", "probe"]) == 1
        ausgabe = capsys.readouterr().out
        assert "Zustand: gestoppt" in ausgabe and "Zustand: tot" not in ausgabe
        assert "kein Prozess übrig" not in ausgabe
        messung = dummy.ergebnisse[-1]
        zeile = {"tod_ms_je_ebene": [messung["tod_ms"][e["pid"]] for e in ebenen],
                 "runden": messung["runden"], "vorbote": bool(dummy.vorgaenger)}
        record_property("echtprobe", json.dumps(zeile))
        print("ECHTPROBE B1/B2/B5", json.dumps(zeile))
        # B1: kein aufgezeichnetes (PID, Startzeit) mehr in der frischen Prozessliste.
        treffer = _paare_in_prozessliste(dummy.pk, vorher)
        assert not treffer, f"Mitglieder noch in Prozessliste: {treffer}"
        ziel = _bericht_schreiben([
            f"Echtprobe B1/B2/B5 {datetime.now().astimezone().isoformat(timespec='seconds')}",
            "Dummy-Baum (PID, Startzeit): " + json.dumps(vorher),
            "Tod-Dauer je Ebene [ms]: " + json.dumps(zeile["tod_ms_je_ebene"]),
            f"Runden: {zeile['runden']}  Vorbote(venv-Paar): {zeile['vorbote']}",
            "Snapshot-Vergleich (PID, Startzeit) nach Stopp: 0 Treffer von "
            f"{len(vorher)} Mitgliedern -> nicht mehr vorhanden",
            f"Fremdprozess {fremd.pid} lebt weiter (WAIT_TIMEOUT)",
        ])
        print("Bericht:", ziel)
    finally:
        # Identität am von uns geöffneten Handle; nie fremd.kill() nach nackter PID.
        handle, ticks = dummy.handles[fremd.pid]
        assert dummy.pk._win_start_filetime(handle) == ticks
        dummy.pk._win_api()["k"].TerminateProcess(handle, 1)
        fremd.wait(timeout=_TEST_KAPPE_S)


@_ECHT
@pytest.mark.parametrize("delta", [0.2, 10, 0.000001, -0.000001],
                         ids=["B3-0.2s", "B3-10s", "B20+1us", "B20-1us"])
def test_b3_b20_exakt_keine_toleranz(dummy, delta, capsys):
    q, pfad, ebenen = dummy.starten()
    from datetime import datetime
    q["started_at"] = (datetime.fromisoformat(q["started_at"])
                       + timedelta(seconds=delta)).isoformat(timespec="microseconds")
    pfad.write_text(json.dumps(q), encoding="utf-8")
    vorher = pfad.read_bytes()
    assert _aufruf(dummy.gs) == 3
    assert "Startzeit weicht ab" in capsys.readouterr().out
    assert pfad.read_bytes() == vorher
    for ebene in ebenen:
        handle = dummy.handles[ebene["pid"]][0]
        assert dummy.pk._win_api()["k"].WaitForSingleObject(handle, 0) == dummy.pk._WAIT_TIMEOUT


@_ECHT
def test_b7_waise_vor_stopp(dummy, capsys):
    _q, pfad, ebenen = dummy.starten()
    k = dummy.pk._win_api()["k"]
    mitte = ebenen[1]["pid"]
    handle, ticks = dummy.handles[mitte]
    assert dummy.pk._win_start_filetime(handle) == ticks
    assert k.TerminateProcess(handle, 1)
    assert k.WaitForSingleObject(handle, dummy.pk._STOPP_TOD_WARTE_MS) == dummy.pk._WAIT_OBJECT_0
    assert _aufruf(dummy.gs) == 0
    enkel = ebenen[2]["pid"]
    assert k.WaitForSingleObject(dummy.handles[enkel][0], 0) == dummy.pk._WAIT_TIMEOUT
    marke = json.loads(pfad.read_text(encoding="utf-8"))["stopp"]
    assert enkel not in marke["beendet"]
    assert "nicht gefundene Waisen möglich" in marke["grenze"]
    assert "vor oder während" in capsys.readouterr().out


@_ECHT
def test_b4_venv_paar(dummy, capsys):
    # Eine echte venv ohne Pakete reicht; kein Paket-/Netzzugriff.
    venv = dummy.tmp / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)],
                   stdin=subprocess.DEVNULL, capture_output=True, check=True,
                   timeout=_TEST_KAPPE_S)
    _q, pfad, ebenen = dummy.starten(str(venv / "Scripts" / "python.exe"))
    assert dummy.vorgaenger, "Echtprobe muss tatsächlich ein Paar starten"
    # Kind und Nachkommen (PID, Startzeit) vor dem Stopp aufzeichnen.
    kind_baum = [(e["pid"], e["start"]) for e in ebenen]
    vorboten = [(pid, dummy.pk._pid_start_time_iso(pid)) for pid in dummy.vorgaenger]
    code = _aufruf(dummy.gs)
    assert code == 0
    k = dummy.pk._win_api()["k"]
    # Kind-Baum tot: am gehaltenen Handle und im frischen Toolhelp-Snapshot.
    for pid, _start in kind_baum:
        assert k.WaitForSingleObject(dummy.handles[pid][0], 0) == dummy.pk._WAIT_OBJECT_0, (
            f"Kind-Baum PID {pid} lebt nach dem Stopp")
    treffer = _paare_in_prozessliste(dummy.pk, kind_baum)
    assert not treffer, f"Kind-Baum noch in Prozessliste: {treffer}"
    # Vorbote wie bisher: beendet oder namentlich als überlebt gemeldet.
    for pid in dummy.vorgaenger:
        handle = dummy.handles[pid][0]
        assert k.WaitForSingleObject(handle, dummy.pk._STOPP_TOD_WARTE_MS) == dummy.pk._WAIT_OBJECT_0, (
            f"Vorbote PID {pid} überlebt; Produkt muss ihn namentlich melden")
    ziel = _bericht_schreiben([
        f"Echtprobe B4 {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "Kind-Baum (PID, Startzeit) vor Stopp: " + json.dumps(kind_baum),
        "Vorbote (PID, Startzeit): " + json.dumps(vorboten),
        "Snapshot-Vergleich (PID, Startzeit) nach Stopp: 0 Treffer von "
        f"{len(kind_baum)} Kind-Baum-Mitgliedern -> Kind-Baum tot",
        "Vorbote beendet (WAIT_OBJECT_0)",
    ])
    print("ECHTPROBE B4 Kind-Baum tot; Vorbote: ja; selbst beendet", "Bericht:", ziel)


@_ECHT
def test_b6_kinder_waehrend_stopp(dummy, monkeypatch, record_property):
    # Ereignisgesteuerte Mini-Schleife: der mittlere Prozess erzeugt auf jedem
    # Signal ein neues Kind. Zwei Handshakes legen den gefährlichen Zeitpunkt
    # zuverlässig NACH den Snapshot, aber VOR den ersten Kill (kein Schlaf-Raten).
    quelle = _DUMMY.replace(
        "while True:\n    print",
        """def _spur(text):
    try:
        with (ordner / (str(ebene) + '.spur')).open('a', encoding='utf-8') as f:
            f.write(f'{time.time():.3f} {ebene} {text}; Signal {zaehler - 2}\\n')
    except OSError:
        # Systemgrenze: fehlende Schritte meldet die Test-Auswertung ausdrücklich.
        pass

zaehler = 3
while True:
    if ebene == 1 and (ordner / 'spawn').exists():
        _spur('Signal gesehen')
        try:
            (ordner / 'spawn').unlink()
        except Exception as exc:
            _spur(f'entfernen: {type(exc).__name__}: {exc}; winerror {getattr(exc, "winerror", None)}')
            raise
        _spur('Signal entfernt')
        _spur('Kindstart angefordert')
        try:
            kind = subprocess.Popen([sys.executable, __file__, str(ordner), str(zaehler), sys.argv[3]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as exc:
            _spur(f'Kind starten: {type(exc).__name__}: {exc}; winerror {getattr(exc, "winerror", None)}')
            raise
        if kind is None:
            del kind
            _spur('Kind starten: kein Prozess-Objekt, keine Kind-Nummer')
        else:
            pid = kind.pid
            ticks = None
            grund = ''
            try:
                ticks = pk._win_start_filetime(int(kind._handle))
                if ticks is None:
                    grund = '; Kind-Identität unbekannt: Startzeit nicht lesbar'
            except Exception as exc:
                grund = f'; Kind-Identität unbekannt: {type(exc).__name__}: {exc}'
            finally:
                del kind
            _spur(f'gestartete Nummer {pid} (Starter oder Kind, Zuordnung offen) gestartet; FILETIME {ticks if ticks is not None else "unbekannt"}{grund}')
        zaehler += 1
    print""")
    (dummy.tmp / "dummy.py").write_text(quelle, encoding="utf-8")
    _q, pfad, ebenen = dummy.starten()
    eltern_pid = ebenen[1]["pid"]
    eltern_handle, eltern_ticks = dummy.handles[eltern_pid]
    original = dummy.pk._win_prozessliste
    erster = True

    def snapshot():
        nonlocal erster
        liste = original()
        if erster:
            erster = False
            for nummer in (3, 4):
                # Erst schließen, dann umbenennen: sonst löscht der Dummy die noch offene Datei (WinError 32).
                (dummy.tmp / "spawn.neu").touch()
                os.replace(dummy.tmp / "spawn.neu", dummy.tmp / "spawn")

                def bereit():
                    try:
                        return json.loads((dummy.tmp / f"{nummer}.json").read_text(encoding="utf-8"))
                    except (FileNotFoundError, ValueError):
                        return None

                kind = _warte(bereit, lambda: _ereignis_diagnose(
                    [dummy.tmp / f"{nummer}.json"], {}, dummy.pk) + "\n" + _spur_diagnose(
                        dummy.tmp, (eltern_pid, eltern_handle, eltern_ticks), dummy.pk,
                        nummer - 2))
                dummy.festhalten(kind["pid"], kind["start"])
        return liste

    monkeypatch.setattr(dummy.pk, "_win_prozessliste", snapshot)
    stopp_exit = _aufruf(dummy.gs)
    record_property("stopp_hinweis", dummy.ergebnisse[-1].get("hinweis", ""))
    assert stopp_exit == 0
    messung = dummy.ergebnisse[-1]
    assert messung["runden"] >= 3
    assert not messung["ueberlebt"]
    marke = json.loads(pfad.read_text(encoding="utf-8"))["stopp"]
    assert not marke["ueberlebt"]
    k = dummy.pk._win_api()["k"]
    for pid, (handle, _ticks) in dummy.handles.items():
        if pid not in dummy.vorgaenger:
            assert k.WaitForSingleObject(handle, 0) == dummy.pk._WAIT_OBJECT_0
    record_property("b6_runden", messung["runden"])
    print("ECHTPROBE B6 Runden:", messung["runden"])
