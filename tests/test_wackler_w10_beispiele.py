# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W10 (SYS-WACKLER-01, #2670): b6 reparieren, Beispiele 1 bis 22.

Bauplan: BAUPLAN_SYS-WACKLER-01.md, Ebene A "### W10" (Beispiele) und Ebene B "### W10".
Geschrieben VOR dem Code-Bau von einem Test-Schreiber, der nicht der Bauer ist.

Nachgestelltes Windows: die Attrappe `_Windows` aus tests/test_graph_stopp.py (unveraendert), hier
per Unterklasse `_Welt10` um getrennt einstellbare reine Lese-Oeffnungen (0x1000) ergaenzt. psutil wird
ueber `sys.modules["psutil"]` durch eine Attrappe ersetzt (kein Bezug auf eine bestimmte Naht-Signatur
wie `_win_prozesszeiten`); sie haelt `create_time` je Process-Objekt absichtlich gecacht und fuehrt
eine Konstruktor-/Aufrufspur. Kein echter Systemprozess wird geoeffnet oder beendet.

Bauteil 2 (Beispiele 6/7) laeuft an den echten Aufrufstellen von `_warte()` mit eigenen Dummy-Prozessen
(Fixture `dummy`, Skripte unter tmp_path) und einer verkuerzten Test-Kappe; es gilt keine Annahme ueber
die Signatur von `_warte()`.

Bewusste Luecken (siehe Bericht): Beispiel 20 prueft nur den Quelltext des b6-Konsumenten (AST), nicht
das CI-Artefakt `junit-teil-*`; Beispiel 6 "Erzeuger lebt" fuer `1.json`/`2.json` ist ohne Bau-Naht
(Kind-Identitaet aus Eltern-Datei/Schnappschuss) nicht erzeugbar.
"""
import ast
import builtins
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import time
import types
from datetime import timedelta
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import test_graph_stopp as graph  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from test_graph_stopp import _Windows, _aufruf, dummy, module, quittung  # noqa: E402,F401

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiele 6/7 starten eigene Dummy-Prozesse (Fixture dummy), Beispiel 11 ein eigenes Kind mit stdin-EOF-Ende; der Rest nutzt die Windows-Attrappe aus tests/test_graph_stopp.py",
    zustaendig="Ticket-Sitzung #2670",
)

_E = 116444736000000000  # FILETIME-Epoche 1601 -> Unix, in 100-ns-Schritten
_LESE = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
_ECHT = graph._ECHT
_GRUND_VERWORFEN = "Startzeit liegt mehr als 1 s vor dem Elternprozess"


# --------------------------------------------------------------------------- Attrappen


class _Welt10(_Windows):
    """`_Windows` plus reine Lese-Oeffnungen (ohne TERMINATE), getrennt einstellbar."""

    def __init__(self, *args, **kwargs):
        self.lese_fehler = {}     # pid -> Win32-Fehler des reinen Lese-Oeffnens
        self.lese_ticks = {}      # pid -> rohe FILETIME | None | Liste je Oeffnung | Exception
        self.lese_oeffnungen = []  # (pid, rechte)
        self.lese_zaehler = {}
        self.lese_geoeffnet = []
        self.lese_geschlossen = []
        self.lese_fehlgeschlagen = False
        self.importe = []
        super().__init__(*args, **kwargs)

    def oeffnen(self, pid, rechte):
        if rechte & self.pk._PROCESS_TERMINATE:
            return super().oeffnen(pid, rechte)
        self.lese_oeffnungen.append((pid, rechte))
        self.reihenfolge.append(("lese_open", pid))
        if pid in self.lese_fehler:
            self.letzter_fehler = self.lese_fehler[pid]  # wie Windows: GetLastError ueberschrieben
            self.lese_fehlgeschlagen = True
            return None
        n = self.lese_zaehler.get(pid, 0)
        self.lese_zaehler[pid] = n + 1
        handle = ("lese", pid, n)
        self.offen.add(handle)
        self.lese_geoeffnet.append(handle)
        return handle

    def start(self, handle):
        if not isinstance(handle, tuple):
            return super().start(handle)
        assert handle in self.offen
        self.reihenfolge.append(("lese_start", handle[1]))
        wert = self.lese_ticks.get(handle[1])
        if isinstance(wert, list):
            wert = wert[min(handle[2], len(wert) - 1)]
        if isinstance(wert, BaseException):
            raise wert
        return wert

    def WaitForSingleObject(self, handle, ms):
        assert not isinstance(handle, tuple), "Lesegriff hat kein SYNCHRONIZE-Recht"
        return super().WaitForSingleObject(handle, ms)

    def TerminateProcess(self, handle, code):
        assert not isinstance(handle, tuple), "Kill ueber den Lesegriff verboten"
        return super().TerminateProcess(handle, code)

    def CloseHandle(self, handle):
        if isinstance(handle, tuple):
            self.lese_geschlossen.append(handle)
        return super().CloseHandle(handle)  # KeyError bei doppeltem Schliessen


class _Fehler:
    """Auskunftsfehler der psutil-Attrappe: Klassenname (aus der Attrappe oder builtins) + Text."""

    def __init__(self, name, text):
        self.name, self.text = name, text


class _FalschPsutil(types.ModuleType):
    """psutil-Attrappe. Daten: {(runde|None, pid): {"create_time": Wert|Liste|_Fehler,
    "ppid": ...}}. Eine Liste wird je Abfrage der Reihe nach verbraucht (letzter Wert bleibt).
    `Process.create_time()` ist je Objekt gecacht wie in echtem psutil."""

    class Error(Exception):
        pass

    class NoSuchProcess(Error):
        pass

    class AccessDenied(Error):
        pass

    def __init__(self, runde, daten):
        super().__init__("psutil")
        self.__version__ = "7.2.2"
        self._runde = runde
        self.daten = daten
        self.konstruktionen = []  # (runde, pid, objekt_nr)
        self.aufrufe = []         # (runde, methode, pid, objekt_nr)
        self._zaehler = {}
        fake = self

        class Process:
            def __init__(self, pid=None):
                self.pid = pid
                self.nr = len(fake.konstruktionen)
                fake.konstruktionen.append((fake._runde(), pid, self.nr))
                self._create = None

            def create_time(self):
                fake.aufrufe.append((fake._runde(), "create_time", self.pid, self.nr))
                if self._create is None:
                    self._create = fake._auskunft(self.pid, "create_time")
                return self._create

            def ppid(self):
                fake.aufrufe.append((fake._runde(), "ppid", self.pid, self.nr))
                return fake._auskunft(self.pid, "ppid")

        self.Process = Process

    def _auskunft(self, pid, methode):
        runde = self._runde()
        spez = self.daten.get((runde, pid), self.daten.get((None, pid)))
        if spez is None or methode not in spez:
            raise self.NoSuchProcess(f"keine Attrappen-Daten fuer PID {pid}")
        wert = spez[methode]
        if isinstance(wert, list):
            schluessel = (runde, pid, methode)
            n = self._zaehler.get(schluessel, 0)
            self._zaehler[schluessel] = n + 1
            wert = wert[min(n, len(wert) - 1)]
        if isinstance(wert, _Fehler):
            klasse = getattr(self, wert.name, None) or getattr(builtins, wert.name)
            raise klasse(wert.text)
        return wert

    def klammer(self, pid, runde=1):
        """[(methode, objekt_nr)] der Abfragen auf `pid` in Aufrufreihenfolge."""
        return [(m, nr) for r, m, p, nr in self.aufrufe if p == pid and r == runde]


# --------------------------------------------------------------------------- Hilfen


def _pd(ep, alter=5.0, kind_ppid=600, versatz=0.0, kind=None, eltern=None):
    """psutil-Daten: Kandidat 700 `alter` Sekunden aelter als der Elternprozess 600
    (negativ = juenger); Elternzeit = gehaltene Zeit + `versatz`."""
    return {
        (None, 700): kind if kind is not None else {"create_time": ep - alter, "ppid": kind_ppid},
        (None, 600): eltern if eltern is not None else {"create_time": ep + versatz},
    }


def _grund(status=0xC0000022, eltern=600, name="python.exe", faeden=2, fehler=5):
    """Der bisherige (W2/W5) Ueberlebenden-Text, bytegleich."""
    if status is None:
        st = "nicht lesbar"
    else:
        st = f"0x{status:08X}"
        klartext = {0xC000010A: "Prozess endet gerade", 0xC0000022: "Zugriff verweigert"}.get(status)
        if klartext:
            st += f" ({klartext})"
    return (f"Kind-Handle nicht zu öffnen (Win32-Fehler {fehler}); Grundcode: {st}; "
            f"Eltern: {eltern}; Name: {name}; Fäden: {faeden}")


def _zahl_in(text, wert, toleranz=1.0):
    for treffer in re.findall(r"-?\d+(?:[.,]\d+)?", text):
        if abs(float(treffer.replace(",", ".")) - wert) <= toleranz:
            return True
    return False


def _kern_dict(vorab=None):
    ergebnis = {"mitglieder": [], "beendet": [], "ueberlebt": [], "verworfen": [],
                "schon_beendet": [], "ergebnis": "unsicher", "grund": "",
                "grenze": None, "runden": 0, "tod_ms": {}}
    if vorab:
        ergebnis.update(vorab)
    return ergebnis


def _psutil_daten(quelle, ep):
    """Liefert die psutil-Attrappendaten: feste Tabelle oder aus der Epoche berechnet."""
    return quelle(ep) if callable(quelle) else quelle


def _lauf(qfix, monkeypatch, *, daten=_pd, psutil="fake", listen=None, fehler=5,
          lese_fehler=None, lese_ticks=None, status=0xC0000022, eintrag=(600, "python.exe", 2),
          vorab=None, regulaer=False, kind_offset=100):
    """Stellt Windows nach: Wurzel 600 laesst sich oeffnen, Kind 700 (Eltern 600) scheitert beim
    Beenden-Oeffnen mit `fehler` (int | dict pid->Fehler | None = Erfolg). `psutil`: "fake"
    (Attrappe aus `daten`), "fehlt" (nicht installiert) oder eine Exception (Import schlaegt so fehl).
    Rueckgabe: Namensraum mit rc, befund, welt, fake, quittung, ep, tick."""
    gs, pk, q, pfad, _schreiben = qfix
    qfix[4]()
    start = pk._exakte_stopp_startzeit(q["started_at"])
    tick = int((start - pk._FILETIME_EPOCHE) / timedelta(microseconds=1)) * 10
    welt = _Welt10(pk, monkeypatch, listen if listen is not None else [{700: 600}] * 8,
                   {600: tick, 700: tick + kind_offset, 800: tick + 200}, {700: 600, 800: 600})
    welt.ep = (tick - _E) / 10000000
    if isinstance(fehler, int):
        welt.oeffnen_fehler[700] = fehler
    elif isinstance(fehler, dict):
        welt.oeffnen_fehler.update(fehler)
    welt.lese_fehler.update(lese_fehler or {})
    welt.lese_ticks.update(lese_ticks or {})

    def status_fn():
        if status is None or welt.lese_fehlgeschlagen:
            return None if status is None else 0xC0000034
        return status

    monkeypatch.setattr(pk, "_win_letzter_ntstatus", status_fn, raising=False)
    monkeypatch.setattr(pk, "_win_prozess_eintrag", lambda pid: eintrag, raising=False)

    original_import = builtins.__import__

    def spion(name, *args, **kwargs):
        if name == "psutil" or name.startswith("psutil."):
            welt.importe.append(name)
            if isinstance(psutil, BaseException):
                raise psutil
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", spion)
    fake = None
    if psutil == "fake":
        fake = _FalschPsutil(lambda: welt.fehler_runden.get(700, 0),
                             _psutil_daten(daten, welt.ep))
        monkeypatch.setitem(sys.modules, "psutil", fake)
    elif psutil == "fehlt" or isinstance(psutil, BaseException):
        monkeypatch.setitem(sys.modules, "psutil", None)
    befunde = []
    if regulaer:
        original = pk._stoppe_baum

        def messen(*args):
            befund = original(*args)
            befunde.append(befund)
            return befund

        monkeypatch.setattr(pk, "_stoppe_baum", messen)
    else:
        def kern(pid, _started):
            befund = pk._stoppe_baum_windows(pid, start, _kern_dict(vorab))
            befunde.append(befund)
            return befund

        monkeypatch.setattr(pk, "_stoppe_baum", kern)
    rc = _aufruf(gs)
    return types.SimpleNamespace(rc=rc, befund=befunde[0], welt=welt, fake=fake, ep=welt.ep,
                                 tick=tick, quittung=json.loads(pfad.read_text(encoding="utf-8")))


def _hinweis(r):
    hinweis = r.befund.get("hinweis", "")
    assert isinstance(hinweis, str)
    return hinweis


def _unsicher(r, capsys=None, *, grund=None, pids=(700,)):
    """Gemeinsamer Rahmen: ueberlebt, Exit 3, kein Kill, keine Stopp-Marke, Text bytegleich."""
    assert r.rc == 3
    assert r.befund["ergebnis"] == "tod_nicht_nachweisbar"
    assert [e["pid"] for e in r.befund["ueberlebt"]] == list(pids)
    if 700 in pids:
        assert r.befund["ueberlebt"][0] == {"pid": 700, "grund": grund or _grund()}
    assert not set(pids) & set(r.welt.kills)
    assert "stopp" not in r.quittung
    assert not r.welt.offen
    if capsys is not None:
        assert "Tod nicht nachweisbar" in capsys.readouterr().out


def _verworfen(r):
    assert r.rc == 0, r.befund
    assert r.befund["ergebnis"] == "gestoppt"
    assert r.befund["verworfen"] == [{"pid": 700, "grund": _GRUND_VERWORFEN}]
    assert r.befund["ueberlebt"] == []
    assert 700 not in r.welt.kills and 600 in r.welt.kills
    assert not r.welt.offen
    assert "stopp" in r.quittung


def _hinweis_zeilen(hinweis):
    return [z for z in hinweis.splitlines() if z.strip()]


def _grenze_1ms(ep, vorzeichen=1):
    """Groesster Float mit |p - ep| <= 0.001 fuer beide ueblichen Umrechnungen von ep."""
    eps = {ep}
    p = ep + vorzeichen * 0.001
    while not all(abs(p - e) <= 0.001 for e in eps):
        p = math.nextafter(p, -vorzeichen * math.inf)
    while all(abs(math.nextafter(p, vorzeichen * math.inf) - e) <= 0.001 for e in eps):
        p = math.nextafter(p, vorzeichen * math.inf)
    return p


# --------------------------------------------------------------------------- Beispiele 1 bis 5


def test_beispiel_1_aelterer_kandidat_bei_bestaetigter_bindung_wird_verworfen(quittung, monkeypatch):
    """Fehler 5, psutil: Kandidat > 1 s vor dem Elternprozess, Eltern-PID passt, Elternzeit <= 1 ms
    von der gehaltenen: verworfen mit dem festen Grund, nie beendet, Exit 0."""
    r = _lauf(quittung, monkeypatch, daten=lambda ep: _pd(ep, alter=5.0, versatz=0.0005))
    _verworfen(r)
    assert r.welt.kills == [600]


@pytest.mark.parametrize("alter", [0.0, 0.5, 1.0], ids=["gleich", "halbe-sekunde", "genau-1s"])
def test_beispiel_2_gleich_oder_bis_1s_frueher_bleibt_ueberlebt(quittung, monkeypatch, capsys, alter):
    """Gleichstand und Abstand bis einschliesslich 1 s: ueberlebt, Exit 3."""
    r = _lauf(quittung, monkeypatch, daten=lambda ep: _pd(ep, alter=alter))
    _unsicher(r, capsys)
    assert r.befund["verworfen"] == []
    assert _hinweis(r), "Zeit-/Bindungsdiagnose fehlt im Hinweis-Kanal"


def test_beispiel_2_gegenfall_ueber_1s_erlaubt_verwerfen(quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, daten=lambda ep: _pd(ep, alter=1.001))
    _verworfen(r)


def test_beispiel_3_juengerer_kandidat_bleibt_ueberlebt_mit_getrenntem_hinweis(
        quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=lambda ep: _pd(ep, alter=-3.0, versatz=0.0004),
              lese_ticks={700: 123456789})
    _unsicher(r, capsys)
    hinweis = _hinweis(r)
    assert hinweis, "Kein Hinweis angelegt"
    assert _zahl_in(hinweis, r.ep + 3.0), "Kandidatenzeit (psutil) fehlt im Hinweis"
    assert _zahl_in(hinweis, r.ep), "Elternzeit (gehalten/psutil) fehlt im Hinweis"
    kleintext = hinweis.lower()
    for wort in ("psutil", "gehalten", "abstand", "bestätigt"):
        assert wort in kleintext, f"'{wort}' fehlt im Hinweis: {hinweis!r}"
    assert re.search(r"\b1(?:[.,]0+)?\s*s\b", hinweis), "Grenze 1 s fehlt"
    assert re.search(r"\b1\s*ms\b|0[.,]001\s*s\b", hinweis), "Grenze 1 ms fehlt"
    assert "psutil" not in r.befund["ueberlebt"][0]["grund"]


def test_beispiel_4_doppelter_fehler_5_wird_ohne_kill_verworfen_hinweis_getrennt(
        quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=0xC0000022,
              daten=lambda ep: _pd(ep, alter=5.0, versatz=0.0))
    _verworfen(r)
    assert r.welt.lese_oeffnungen and all(rechte == _LESE for _p, rechte in r.welt.lese_oeffnungen)
    hinweis = _hinweis(r)
    zeilen = _hinweis_zeilen(hinweis)
    windows = [z for z in zeilen if "0xC0000022" in z]
    lese = [z for z in zeilen if "lese" in z.lower()]
    zeit = [z for z in zeilen if "psutil" in z.lower()]
    assert windows and lese and zeit, f"Hinweis nicht getrennt nach Quelle: {hinweis!r}"
    assert set(windows).isdisjoint(zeit), "Windows-Diagnose und psutil-Diagnose nicht getrennt"


@pytest.mark.parametrize("fall", ["erfolg", "fehler87", "fehlt-in-frischer-liste", "anders-zugeordnet"])
def test_beispiel_5_bestandsentscheidungen_ohne_zusaetzlichen_leseversuch(quittung, monkeypatch, fall):
    """Erfolgreiches Oeffnen, Fehler 87, fehlendes oder anders zugeordnetes Kind: wie bisher,
    kein Lese-Oeffnen, kein psutil."""
    fehler = {"erfolg": None, "fehler87": 87}.get(fall, 5)
    listen = {"erfolg": [{700: 600}, {}],
              "fehler87": [{700: 600}, {}],
              "fehlt-in-frischer-liste": [{700: 600}, {}, {}],
              "anders-zugeordnet": [{700: 600}, {700: 999}, {700: 999}]}[fall]
    r = _lauf(quittung, monkeypatch, fehler=fehler, listen=listen)
    assert r.rc == 0 and r.befund["ergebnis"] == "gestoppt"
    assert r.befund["ueberlebt"] == []
    assert r.welt.lese_oeffnungen == []
    assert r.fake.konstruktionen == [] and r.welt.importe == []
    assert r.welt.kills == ([600, 700] if fall == "erfolg" else [600])
    assert r.befund["schon_beendet"] == ([] if fall == "erfolg" else [700])
    assert not r.befund.get("hinweis")


# --------------------------------------------------------------------------- Beispiele 6 und 7 (Bauteil 2)

_GRENZE_S = 6.0  # verkuerzte Test-Kappe fuer die Fehlerpfad-Tests (Quelle: nur Testlaufzeit)


def _skript(grenze_kinder=None, ohne_schreiben=False, kaputt=False):
    """Dummy-Skript-Varianten auf Basis von `_DUMMY`; endet auf Datei `ende` (nie ewig)."""
    text = graph._DUMMY.replace("ebene = int(sys.argv[2])",
                                "ebene = int(sys.argv[2]); _lim = time.time() + 90")
    text = text.replace("while True:\n    print",
                        "while not (ordner / 'ende').exists() and time.time() < _lim:\n    print")
    if grenze_kinder is not None:
        text = text.replace(
            "import prozess_kennung as pk",
            "import prozess_kennung as pk\n_popen = subprocess.Popen\n"
            "def _begrenzt(args, *a, **k):\n"
            f"    if int(args[3]) >= {grenze_kinder}:\n        return None\n"
            "    return _popen(args, *a, **k)\nsubprocess.Popen = _begrenzt")
    if kaputt:
        text = text.replace("pfad.write_text(json.dumps({'pid': os.getpid(), 'start': pk._pid_start_time_iso(os.getpid())}), encoding='utf-8')",
                            "pfad.write_text('{kaputt', encoding='utf-8')")
    if ohne_schreiben:
        text = ("import sys, time\nfrom pathlib import Path\nordner = Path(sys.argv[1])\n"
                "_ende = time.time() + 90\n"
                "while time.time() < _ende and not (ordner / 'ende').exists():\n    time.sleep(0.05)\n")
    return text


def _scheitern(dummy, monkeypatch, skript, erzeuger_vor_dem_warten_beenden=False):
    """Startet `dummy` mit `skript`; die Kappe ist verkuerzt, der Ablauf der ersten fehlschlagenden
    `_warte`-Lesung wird gemessen (keine zusaetzliche Wartezeit), danach `ende` fuer alle Dummys."""
    monkeypatch.setattr(graph, "_TEST_KAPPE_S", _GRENZE_S)
    (dummy.tmp / "dummy.py").write_text(skript, encoding="utf-8")
    original = graph._warte
    dauern = []

    def messen(*args, **kwargs):
        if erzeuger_vor_dem_warten_beenden and not dauern:
            (dummy.tmp / "ende").touch()
            time.sleep(0.5)
        vor = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            dauern.append(time.perf_counter() - vor)

    monkeypatch.setattr(graph, "_warte", messen)
    try:
        with pytest.raises((AssertionError, pytest.fail.Exception)) as exc:
            dummy.starten()
    finally:
        (dummy.tmp / "ende").touch()
    assert dauern and dauern[-1] < _GRENZE_S + 2.0, f"zusaetzliche Wartezeit: {dauern}"
    assert graph._TAKT_S == 0.01
    return str(exc.value)


def _abschnitt(text, pfad, alle):
    """Textstueck ab `pfad` bis zum naechsten genannten Ereignis-Pfad."""
    start = text.find(str(pfad))
    assert start >= 0, f"Pfad {pfad} fehlt in der Meldung: {text!r}"
    folgende = [text.find(str(p), start + 1) for p in alle if str(p) != str(pfad)]
    ende = min([i for i in folgende if i > start] or [len(text)])
    return text[start:ende]


def _wurzel_pid(dummy):
    q = json.loads(Path(dummy.gs._lauf_dateiname("ticket-1113", "probe", "json")).read_text(encoding="utf-8"))
    return q.get("pid")


@_ECHT
def test_beispiel_6_fehlende_datei_nennt_pfad_fehlt_und_lebende_wurzel(dummy, monkeypatch):
    text = _scheitern(dummy, monkeypatch, _skript(ohne_schreiben=True))
    pfad = dummy.tmp / "0.json"
    teil = _abschnitt(text, pfad, [dummy.tmp / f"{i}.json" for i in range(5)])
    assert "fehlt" in teil
    assert "Erzeuger lebt" in teil
    wurzel = _wurzel_pid(dummy)
    assert wurzel and str(wurzel) in teil, "belegte Erzeugeridentität (PID) fehlt"
    assert "nach 60 s" not in text, "feste 60-s-Meldung ohne Pfad/Erzeuger"


@_ECHT
def test_beispiel_6_vorhandene_unlesbare_datei_ist_nicht_fehlend(dummy, monkeypatch):
    text = _scheitern(dummy, monkeypatch, _skript(kaputt=True))
    pfad = dummy.tmp / "0.json"
    assert pfad.exists()
    teil = _abschnitt(text, pfad, [dummy.tmp / f"{i}.json" for i in range(5)])
    assert "fehlt" not in teil
    assert "vorhanden" in teil


@_ECHT
def test_beispiel_7_beendeter_erzeuger_wird_als_beendet_gemeldet(dummy, monkeypatch):
    text = _scheitern(dummy, monkeypatch, _skript(ohne_schreiben=True), erzeuger_vor_dem_warten_beenden=True)
    teil = _abschnitt(text, dummy.tmp / "0.json", [dummy.tmp / f"{i}.json" for i in range(5)])
    assert "Erzeuger beendet" in teil
    assert "Erzeuger lebt" not in teil


@_ECHT
@pytest.mark.parametrize("nummer", [1, 2])
def test_beispiel_7_kind_dateien_ohne_erzeugeridentitaet_bleiben_unbekannt(dummy, monkeypatch, nummer):
    """1.json/2.json fehlen bei lebender Wurzel/lebendem Eltern-Dummy: der Zustand eines anderen
    Prozesses wird der fehlenden Datei nicht zugeschrieben."""
    text = _scheitern(dummy, monkeypatch, _skript(grenze_kinder=nummer))
    teil = _abschnitt(text, dummy.tmp / f"{nummer}.json", [dummy.tmp / f"{i}.json" for i in range(5)])
    assert "fehlt" in teil
    assert "Erzeuger unbekannt/nicht lesbar" in teil
    assert "Erzeuger lebt" not in teil and "Erzeuger beendet" not in teil


@_ECHT
def test_beispiel_7_b6_handshake_ohne_kindidentitaet_ist_erzeuger_unbekannt(dummy, monkeypatch, record_property):
    """3.json/4.json fehlen im b6-Handshake bei lebendem Eltern-Dummy Ebene 1."""
    quelle = _skript(grenze_kinder=3).replace("while not (ordner / 'ende').exists() and time.time() < _lim:\n    print",
                                              "while True:\n    print")
    monkeypatch.setattr(graph, "_DUMMY", quelle)
    original = dummy.starten

    def starten(*args, **kwargs):
        ergebnis = original(*args, **kwargs)
        monkeypatch.setattr(graph, "_TEST_KAPPE_S", _GRENZE_S)  # erst nach dem Start verkuerzen
        return ergebnis

    dummy.starten = starten
    with pytest.raises((AssertionError, pytest.fail.Exception)) as exc:
        graph.test_b6_kinder_waehrend_stopp(dummy, monkeypatch, record_property)
    text = str(exc.value)
    teil = _abschnitt(text, dummy.tmp / "3.json", [dummy.tmp / f"{i}.json" for i in range(5)])
    assert "Erzeuger unbekannt/nicht lesbar" in teil
    assert "Erzeuger lebt" not in teil


# --------------------------------------------------------------------------- Beispiele 8 bis 15


def test_beispiel_8_anderer_lesefehler_bleibt_ueberlebt_und_wird_benannt(quittung, monkeypatch, capsys):
    """Lese-Oeffnen scheitert mit anderem Fehler als 5; kein Altersbeweis: ueberlebt mit der
    urspruenglichen Windows-Diagnose (das gescheiterte Lese-Oeffnen ueberschreibt sie nicht)."""
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 1314},
              daten=lambda ep: _pd(ep, kind={"create_time": _Fehler("AccessDenied", "sperre-8"),
                                             "ppid": 600}))
    _unsicher(r, capsys)
    hinweis = _hinweis(r)
    assert "1314" in hinweis, "zusätzlicher Lese-Fehler nicht benannt"
    assert "sperre-8" in hinweis
    assert r.welt.lese_geoeffnet == []


def test_beispiel_8_lesegriff_mit_unlesbarer_startzeit_wird_genau_einmal_geschlossen(
        quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, lese_ticks={700: None},
              daten=lambda ep: _pd(ep, kind={"create_time": _Fehler("AccessDenied", "sperre-8b"),
                                             "ppid": 600}))
    _unsicher(r, capsys)
    assert r.welt.lese_geoeffnet, "Lesegriff wurde nicht geöffnet"
    assert sorted(r.welt.lese_geschlossen) == sorted(r.welt.lese_geoeffnet)
    assert len(set(r.welt.lese_geschlossen)) == len(r.welt.lese_geschlossen)
    assert all(rechte == _LESE for _p, rechte in r.welt.lese_oeffnungen)
    assert "sperre-8b" in _hinweis(r)


def test_beispiel_9_juengeres_kind_mit_0xc000010a_bleibt_ueberlebt(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=0xC000010A,
              daten=lambda ep: _pd(ep, alter=-2.0))
    _unsicher(r, capsys, grund=_grund(status=0xC000010A))
    grund = r.befund["ueberlebt"][0]["grund"]
    assert "psutil" not in grund and "Bindung" not in grund
    hinweis = _hinweis(r)
    assert "psutil" in hinweis.lower() and "bestätigt" in hinweis


_AUSFAELLE = {
    "kind-create_time-AccessDenied": (lambda ep: _pd(ep, kind={"create_time": _Fehler("AccessDenied", "sperre-k1"), "ppid": 600}), 700, "create_time", "sperre-k1"),
    "kind-create_time-NoSuchProcess": (lambda ep: _pd(ep, kind={"create_time": _Fehler("NoSuchProcess", "weg-k2"), "ppid": 600}), 700, "create_time", "weg-k2"),
    "kind-ppid-OSError": (lambda ep: _pd(ep, kind={"create_time": ep - 5.0, "ppid": _Fehler("OSError", "os-k3")}), 700, "ppid", "os-k3"),
    "kind-ppid-RuntimeError": (lambda ep: _pd(ep, kind={"create_time": ep - 5.0, "ppid": _Fehler("RuntimeError", "rt-k4")}), 700, "ppid", "rt-k4"),
    "eltern-create_time-AccessDenied": (lambda ep: _pd(ep, eltern={"create_time": _Fehler("AccessDenied", "sperre-e1")}), 600, "create_time", "sperre-e1"),
    "eltern-create_time-NoSuchProcess": (lambda ep: _pd(ep, eltern={"create_time": _Fehler("NoSuchProcess", "weg-e2")}), 600, "create_time", "weg-e2"),
}


@pytest.mark.parametrize("fall", sorted(_AUSFAELLE))
def test_beispiel_10_psutil_auskunftsfehler_bleibt_ueberlebt_mit_konkretem_hinweis(
        quittung, monkeypatch, capsys, fall):
    daten, pid, methode, text = _AUSFAELLE[fall]
    r = _lauf(quittung, monkeypatch, status=None, daten=daten)
    _unsicher(r, capsys, grund=_grund(status=None))
    assert r.befund["schon_beendet"] == [], "NoSuchProcess ist kein neuer Todesnachweis"
    hinweis = _hinweis(r)
    assert text in hinweis, "Fehlergrund fehlt"
    assert str(pid) in hinweis, "betroffene PID fehlt"
    assert methode in hinweis, "betroffener Aufruf fehlt"
    assert "nicht prüfbar" in hinweis, "Bindung nicht als nicht prüfbar benannt"


def test_beispiel_11_juengeres_dacl_kind_derselben_sitzung_bleibt_ueberlebt(quittung, monkeypatch, capsys):
    """Fassung 3 haette ein lebendes eigenes Kind mit zweimal Fehler 5 / 0xC0000022 verworfen."""
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=0xC0000022,
              daten=lambda ep: _pd(ep, alter=-0.7, versatz=0.0002))
    _unsicher(r, capsys)
    assert r.befund["verworfen"] == []


def test_beispiel_11_reale_eigene_gegenprobe_endet_per_stdin_eof(monkeypatch):
    """Echtes eigenes Kind (lebt, ohne Kill) gegen die echte psutil-Auskunft: juenger als der
    gehaltene Elternprozess (dieser Test-Prozess) bleibt es ueberlebt. Ende nur per stdin-EOF."""
    psutil = pytest.importorskip("psutil")
    pk = sys.modules.get("prozess_kennung") or __import__("prozess_kennung")
    kind = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, **verborgen_kwargs())
    try:
        eigene = os.getpid()
        tick = (_E + int(round(psutil.Process(eigene).create_time() * 10000000))) // 10 * 10
        start = pk._FILETIME_EPOCHE + timedelta(microseconds=tick // 10)
        welt = _Welt10(pk, monkeypatch, [{kind.pid: eigene}] * 8, {eigene: tick}, {})
        welt.oeffnen_fehler[kind.pid] = 5
        welt.lese_fehler[kind.pid] = 5
        monkeypatch.setattr(pk, "_win_letzter_ntstatus", lambda: 0xC0000022, raising=False)
        monkeypatch.setattr(pk, "_win_prozess_eintrag", lambda pid: (eigene, "python.exe", 1),
                            raising=False)
        befund = pk._stoppe_baum_windows(eigene, start, _kern_dict())
        assert befund["ergebnis"] == "tod_nicht_nachweisbar"
        assert [e["pid"] for e in befund["ueberlebt"]] == [kind.pid]
        assert befund["verworfen"] == []
        assert welt.kills == [eigene]  # nur die Attrappen-Wurzel, nie das echte Kind
        assert "psutil" in (befund.get("hinweis") or "").lower()
        assert kind.poll() is None, "eigenes Kind lebt weiter"
    finally:
        try:
            kind.stdin.close()
        except OSError:
            pass
        try:
            kind.wait(timeout=60)
        except subprocess.TimeoutExpired:
            kind.kill()
            kind.wait()
            raise
    assert kind.returncode == 0


def test_beispiel_12_andere_sitzung_name_und_grundcode_sind_kein_fremdbeweis(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=0xC0000022,
              eintrag=(600, "csrss.exe", 2), daten=lambda ep: _pd(ep, alter=-4.0))
    _unsicher(r, capsys, grund=_grund(name="csrss.exe"))
    hinweis = _hinweis(r)
    assert hinweis and _zahl_in(hinweis, r.ep + 4.0)
    for zeile in _hinweis_zeilen(hinweis):
        if "sitzung" in zeile.lower():
            assert "nicht erhoben" in zeile, f"Sitzung ohne Erhebung behauptet: {zeile!r}"


@pytest.mark.parametrize("fall", ["zeit-2ms-spaeter", "zeit-2ms-frueher", "eltern-pid-passt-nicht"])
def test_beispiel_13_ohne_bindung_bleibt_der_aeltere_kandidat_ueberlebt(quittung, monkeypatch, capsys, fall):
    if fall == "eltern-pid-passt-nicht":
        daten = lambda ep: _pd(ep, alter=5.0, kind_ppid=999)  # noqa: E731
    else:
        versatz = 0.002 if fall.endswith("spaeter") else -0.002
        daten = lambda ep: _pd(ep, alter=5.0, versatz=versatz)  # noqa: E731
    r = _lauf(quittung, monkeypatch, daten=daten)
    _unsicher(r, capsys)
    assert r.befund["verworfen"] == []
    assert "abweichend" in _hinweis(r)


@pytest.mark.parametrize("richtung", [1, -1], ids=["spaeter", "frueher"])
@pytest.mark.parametrize("fall", ["genau-1ms", "knapp-darunter"])
def test_beispiel_13_gegenfall_bis_1ms_gilt_noch_als_gebunden(quittung, monkeypatch, fall, richtung):
    def daten(ep):
        parent = (_grenze_1ms(ep, richtung) if fall == "genau-1ms" else ep + richtung * 0.0009)
        return _pd(ep, alter=5.0, versatz=0.0) | {(None, 600): {"create_time": parent},
                                                  (None, 700): {"create_time": parent - 5.0, "ppid": 600}}
    r = _lauf(quittung, monkeypatch, daten=daten)
    _verworfen(r)


_UNVOLLSTAENDIG = {
    "kind-zeit-fehlt": lambda ep: _pd(ep, kind={"create_time": None, "ppid": 600}),
    "kind-zeit-null": lambda ep: _pd(ep, kind={"create_time": 0.0, "ppid": 600}),
    "kind-zeit-negativ": lambda ep: _pd(ep, kind={"create_time": -5.0, "ppid": 600}),
    "kind-zeit-nan": lambda ep: _pd(ep, kind={"create_time": float("nan"), "ppid": 600}),
    "kind-ppid-fehlt": lambda ep: _pd(ep, kind={"create_time": ep - 5.0, "ppid": None}),
    "kind-ppid-null": lambda ep: _pd(ep, kind={"create_time": ep - 5.0, "ppid": 0}),
    "eltern-zeit-fehlt": lambda ep: _pd(ep, eltern={"create_time": None}),
    "eltern-zeit-null": lambda ep: _pd(ep, eltern={"create_time": 0.0}),
    "eltern-zeit-unendlich": lambda ep: _pd(ep, eltern={"create_time": float("inf")}),
}


@pytest.mark.parametrize("fall", sorted(_UNVOLLSTAENDIG))
def test_beispiel_14_fehlende_oder_nichtpositive_auskunft_verwirft_nie(quittung, monkeypatch, capsys, fall):
    r = _lauf(quittung, monkeypatch, daten=_UNVOLLSTAENDIG[fall])
    _unsicher(r, capsys)
    assert r.befund["verworfen"] == []
    hinweis = _hinweis(r)
    assert hinweis, "kein Hinweis zum konkreten Grund"
    assert re.search(r"fehlt|fehlend|nicht lesbar|nicht erhoben|nicht positiv|ungültig|unvollständig",
                     hinweis), f"kein konkreter Grund im Hinweis: {hinweis!r}"


@pytest.mark.parametrize("status", [0xC0000022, 0xC000010A, None])
@pytest.mark.parametrize("alter", [0.0, 0.25, 1.0])
def test_beispiel_15_gleichstand_und_bis_1s_bleiben_ueberlebt_unabhaengig_vom_ntstatus(
        quittung, monkeypatch, capsys, status, alter):
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=status,
              daten=lambda ep: _pd(ep, alter=alter))
    _unsicher(r, capsys, grund=_grund(status=status))
    assert r.befund["verworfen"] == []


@pytest.mark.parametrize("status", [0xC0000022, 0xC000010A, None])
def test_beispiel_15_strikte_grenze_erst_ueber_1s_verwirft(quittung, monkeypatch, status):
    r = _lauf(quittung, monkeypatch, lese_fehler={700: 5}, status=status,
              daten=lambda ep: _pd(ep, alter=1.001))
    _verworfen(r)


# --------------------------------------------------------------------------- Beispiel 16


def _runden(ep):
    erste = {"create_time": _Fehler("AccessDenied", "runde1-sperre"), "ppid": 600}
    return {(1, 700): erste, (1, 600): {"create_time": ep},
            (2, 700): {"create_time": ep - 5.0, "ppid": 600}, (2, 600): {"create_time": ep},
            (None, 800): {"create_time": _Fehler("AccessDenied", "dauer-sperre"), "ppid": 600}}


def test_beispiel_16_runde2_bereinigt_nur_den_in_runde1_gesicherten_kandidaten(quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, daten=_runden, lese_ticks={700: 130000000000000000})
    _verworfen(r)
    assert len(r.welt.lese_geoeffnet) == 2


def test_beispiel_16_ohne_startzeit_in_runde1_bleibt_der_eintrag_stehen(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_runden, lese_ticks={700: [None, 130000000000000000]})
    _unsicher(r, capsys)


def test_beispiel_16_andere_startidentitaet_wird_nicht_bereinigt(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_runden,
              lese_ticks={700: [130000000000000000, 130000000000000999]})
    _unsicher(r, capsys)


def test_beispiel_16_weiterer_ueberlebender_bleibt_und_exit_3(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_runden, fehler={700: 5, 800: 5},
              lese_ticks={700: 130000000000000000}, listen=[{700: 600, 800: 600}] * 12)
    assert r.rc == 3 and r.befund["ergebnis"] == "tod_nicht_nachweisbar"
    assert r.befund["ueberlebt"] == [{"pid": 800, "grund": _grund()}]
    assert r.befund["verworfen"] == [{"pid": 700, "grund": _GRUND_VERWORFEN}]
    assert not ({700, 800} & set(r.welt.kills))
    assert "stopp" not in r.quittung
    assert "Tod nicht nachweisbar" in capsys.readouterr().out


# --------------------------------------------------------------------------- Beispiel 17


def _klammer_daten(t1, t2, ppid=600, ep_override=None):
    def daten(ep):
        eltern = {"create_time": ep} if ep_override is None else ep_override
        return {(None, 700): {"create_time": [t1(ep) if callable(t1) else t1,
                                              t2(ep) if callable(t2) else t2],
                              "ppid": ppid},
                (None, 600): eltern}
    return daten


def test_beispiel_17_pid_wechsel_zwischen_den_abfragen_verhindert_verwerfen(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_klammer_daten(lambda ep: ep - 5.0, lambda ep: ep + 9.0))
    _unsicher(r, capsys)
    hinweis = _hinweis(r)
    for wort in ("700", "t1", "t2", "ppid"):
        assert wort in hinweis, f"'{wort}' fehlt im Hinweis: {hinweis!r}"
    assert "PID-Wechsel" in hinweis or "instabil" in hinweis
    assert _zahl_in(hinweis, r.ep - 5.0) and _zahl_in(hinweis, r.ep + 9.0)


def test_beispiel_17_drei_frische_process_objekte_in_reihenfolge_t1_ppid_t2(quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, daten=_klammer_daten(lambda ep: ep - 5.0, lambda ep: ep - 5.0))
    _verworfen(r)  # stabile Klammer, > 1 s, Bindung: verworfen
    spur = r.fake.klammer(700, runde=1)
    assert [m for m, _nr in spur] == ["create_time", "ppid", "create_time"], spur
    assert len({nr for _m, nr in spur}) == 3, f"Process-Objekt wiederverwendet: {spur}"
    konstruiert = [nr for runde, pid, nr in r.fake.konstruktionen if pid == 700 and runde == 1]
    assert len(konstruiert) == 3, r.fake.konstruktionen


@pytest.mark.parametrize("ausfall", ["t1", "ppid", "t2"])
def test_beispiel_17_fehler_in_jeder_einzelnen_abfrage_verhindert_verwerfen(
        quittung, monkeypatch, capsys, ausfall):
    fehler = _Fehler("AccessDenied", f"sperre-{ausfall}")

    def daten(ep):
        create = [ep - 5.0, ep - 5.0]
        if ausfall == "t1":
            create[0] = fehler
        if ausfall == "t2":
            create[1] = fehler
        return {(None, 700): {"create_time": create, "ppid": fehler if ausfall == "ppid" else 600},
                (None, 600): {"create_time": ep}}
    r = _lauf(quittung, monkeypatch, daten=daten)
    _unsicher(r, capsys)
    hinweis = _hinweis(r)
    assert f"sperre-{ausfall}" in hinweis and "700" in hinweis
    assert ("ppid" if ausfall == "ppid" else "create_time") in hinweis


def test_beispiel_17_mehrteilige_elternlesung_muss_stabil_und_frisch_sein(quittung, monkeypatch):
    """Liest der Bau die Elternzeit mehrmals, muss jede Lesung ein frisches Process-Objekt sein, und
    eine Abweichung zwischen den Lesungen verhindert das Verwerfen; bei nur einer Lesung entfaellt
    die Klammer und der stabil gelesene Kandidat wird verworfen."""
    def daten(ep):
        return {(None, 700): {"create_time": ep - 5.0, "ppid": 600},
                (None, 600): {"create_time": [ep, ep + 3600.0, ep + 7200.0]}}
    r = _lauf(quittung, monkeypatch, daten=daten)
    eltern = r.fake.klammer(600, runde=1)
    assert len({nr for _m, nr in eltern}) == len(eltern), f"Elternobjekt wiederverwendet: {eltern}"
    if len(eltern) >= 2:
        assert r.rc == 3 and r.befund["verworfen"] == []
        assert "600" in _hinweis(r)
    else:
        _verworfen(r)


def test_beispiel_17_wiederverwendetes_objekt_wuerde_den_wechsel_verdecken():
    """Gegenprobe der Attrappe selbst: gecachtes create_time je Objekt, frisches Objekt liest neu."""
    fake = _FalschPsutil(lambda: 1, {(None, 5): {"create_time": [100.0, 200.0]}})
    objekt = fake.Process(5)
    assert objekt.create_time() == 100.0 and objekt.create_time() == 100.0
    assert fake.Process(5).create_time() == 200.0
    assert len({nr for _r, _m, _p, nr in fake.aufrufe}) == 2


# --------------------------------------------------------------------------- Beispiel 18


_ALT = lambda ep: _pd(ep, alter=-1.0)  # noqa: E731  Kandidat juenger: kein Alterswiderspruch


def test_beispiel_18_direkter_kernaufruf_ohne_hinweisfeld_legt_es_selbst_an(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_ALT)
    assert "hinweis" not in _kern_dict()
    _unsicher(r, capsys)
    assert isinstance(r.befund.get("hinweis"), str) and r.befund["hinweis"]
    assert "psutil" in r.befund["hinweis"].lower()


@pytest.mark.skipif(os.name != "nt", reason="_stoppe_baum() nutzt den Windows-Kern nur unter Windows")
def test_beispiel_18_regulaerer_aufruf_ueber_stoppe_baum(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_ALT, regulaer=True)
    _unsicher(r, capsys)
    assert isinstance(r.befund.get("hinweis"), str) and r.befund["hinweis"]


def test_beispiel_18_vorhandener_hinweis_bleibt_praefix(quittung, monkeypatch, capsys):
    r = _lauf(quittung, monkeypatch, daten=_ALT, vorab={"hinweis": "VORHER-HINWEIS-W10"})
    _unsicher(r, capsys)
    hinweis = r.befund["hinweis"]
    assert hinweis.startswith("VORHER-HINWEIS-W10")
    assert len(hinweis) > len("VORHER-HINWEIS-W10") + 10


# --------------------------------------------------------------------------- Beispiel 19


def test_beispiel_19_modulimport_ohne_psutil_und_ohne_psutil_import(monkeypatch):
    importe = []
    original = builtins.__import__

    def spion(name, *args, **kwargs):
        if name == "psutil" or name.startswith("psutil."):
            importe.append(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", spion)
    monkeypatch.setitem(sys.modules, "psutil", None)
    spec = importlib.util.spec_from_file_location("prozess_kennung_w10_ohne_psutil",
                                                  _REPO / "scripts" / "prozess_kennung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert importe == [], "psutil darf nicht auf Modulebene importiert werden"
    assert hasattr(modul, "_stoppe_baum_windows")


def test_beispiel_19_bestandszweig_ohne_fehler_5_kandidat_importiert_psutil_nie(quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, fehler=None, psutil="fehlt", listen=[{700: 600}, {}])
    assert r.rc == 0 and r.befund["ergebnis"] == "gestoppt"
    assert r.welt.importe == []
    assert not r.befund.get("hinweis")


_IMPORTFEHLER = {
    "nicht-installiert": ("fehlt", None),
    "anderer-importfehler": (RuntimeError("kaputt-import-w10"), "kaputt-import-w10"),
    "psutil-fehler-im-aufruf": ("fake", "beliebig-w10"),
}


@pytest.mark.parametrize("fall", sorted(_IMPORTFEHLER))
def test_beispiel_19_fehler_5_kandidat_ohne_nutzbares_psutil_bleibt_ueberlebt(
        quittung, monkeypatch, capsys, fall):
    modus, text = _IMPORTFEHLER[fall]
    daten = (lambda ep: _pd(ep, kind={"create_time": _Fehler("RuntimeError", "beliebig-w10"),
                                      "ppid": 600})) if modus == "fake" else _pd
    r = _lauf(quittung, monkeypatch, psutil=modus, daten=daten, vorab={"hinweis": "VORHANDEN-W10"})
    _unsicher(r, capsys)
    hinweis = _hinweis(r)
    assert hinweis.startswith("VORHANDEN-W10")
    assert "700" in hinweis
    if modus != "fake":
        assert "psutil nicht verfügbar" in hinweis
        assert r.welt.importe, "Import wurde erst an der Naht erwartet"
    if text:
        assert text in hinweis


def test_beispiel_19_keine_nachinstallation_und_kein_ersatzleser(quittung, monkeypatch):
    gesehen = []

    def verboten(*args, **kwargs):
        gesehen.append(args)
        raise AssertionError("keine Nachinstallation / kein Ersatzleser")

    for name in ("run", "Popen", "check_call", "check_output", "call"):
        monkeypatch.setattr(subprocess, name, verboten)
    r = _lauf(quittung, monkeypatch, psutil="fehlt")
    assert r.befund["ergebnis"] == "tod_nicht_nachweisbar" and r.rc == 3
    assert gesehen == []
    assert "psutil nicht verfügbar" in _hinweis(r)


# --------------------------------------------------------------------------- Beispiel 20


def test_beispiel_20_b6_haelt_den_hinweis_per_record_property_vor_der_exit_assertion():
    """Statische Pruefung des echten b6-Konsumenten (CI-Artefakt `junit-teil-*` nicht pruefbar)."""
    quelle = Path(graph.__file__).read_text(encoding="utf-8")
    funktion = next(n for n in ast.walk(ast.parse(quelle))
                    if isinstance(n, ast.FunctionDef) and n.name == "test_b6_kinder_waehrend_stopp")
    aufrufe = [n for n in ast.walk(funktion) if isinstance(n, ast.Call)
               and getattr(n.func, "id", None) == "_aufruf"]
    assert aufrufe, "Stopp-Aufruf fehlt im b6-Test"
    zeile_aufruf = min(n.lineno for n in aufrufe)
    props = [n for n in ast.walk(funktion) if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "record_property"
             and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == "stopp_hinweis"]
    assert props, 'record_property("stopp_hinweis", …) fehlt im b6-Test'
    asserts = [n.lineno for n in ast.walk(funktion)
               if isinstance(n, ast.Assert) and n.end_lineno >= zeile_aufruf]
    assert asserts
    zeile_prop = min(n.lineno for n in props)
    assert zeile_aufruf < zeile_prop < min(asserts), (
        "Property muss nach dem gemerkten Stopp-Aufruf und vor der ersten Exit-/Überlebenden-Assertion stehen")
    segment = ast.get_source_segment(quelle, props[0])
    assert "hinweis" in segment and "ergebnisse" in segment, segment


def test_beispiel_20_ohne_fehler_5_kandidat_bleibt_der_lauf_gruen_ohne_hinweis(quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, fehler=None, listen=[{700: 600}, {}])
    assert r.rc == 0 and r.befund["ergebnis"] == "gestoppt"
    assert not r.befund.get("hinweis"), "ohne Kandidat entsteht keine Diagnose, der Lauf bleibt gruen"


# --------------------------------------------------------------------------- Beispiele 21 und 22


@pytest.mark.parametrize("abstand_ticks", [20000000, 0], ids=["2s-frueher", "gleich"])
def test_beispiel_21_lesbarer_kandidat_entscheidet_der_bestands_erfolgszweig(
        quittung, monkeypatch, abstand_ticks):
    """Kandidat 700 laesst sich im Bestands-Oeffnen lesen, seine rohe Startzeit liegt nicht nach
    der des Elternprozesses (nachgestellter Uhrsprung). psutil sagt "5 s aelter" und waere gueltig
    gewesen; es darf aber nicht gefragt werden."""
    r = _lauf(quittung, monkeypatch, fehler=None, listen=[{700: 600}, {}], kind_offset=-abstand_ticks,
              daten=lambda ep: _pd(ep, alter=5.0))
    assert r.befund["verworfen"] == [{"pid": 700, "grund": "Startzeit liegt nicht nach dem Elternprozess"}]
    assert r.befund["ueberlebt"] == [] and r.befund["ergebnis"] == "gestoppt" and r.rc == 0
    assert r.welt.kills == [600]
    assert r.welt.lese_oeffnungen == [], "Zusatz-Lesegriff gehoert nicht zum Bestands-Erfolgszweig"
    assert r.fake.konstruktionen == [] and r.fake.aufrufe == [], "psutil darf hier nicht gefragt werden"
    assert not r.befund.get("hinweis")


def test_beispiel_22_gelungener_lesegriff_stabile_klammer_verwerfen_mit_zeitbasis_wanduhr(
        quittung, monkeypatch):
    r = _lauf(quittung, monkeypatch, lese_ticks={700: 130000000000000000},
              daten=lambda ep: _pd(ep, alter=5.0))
    _verworfen(r)
    assert r.welt.lese_oeffnungen and all(rechte == _LESE for _p, rechte in r.welt.lese_oeffnungen)
    assert sorted(r.welt.lese_geschlossen) == sorted(r.welt.lese_geoeffnet)
    spur = r.fake.klammer(700, runde=1)
    assert [m for m, _nr in spur] == ["create_time", "ppid", "create_time"]
    assert "Wanduhr" in _hinweis(r)
