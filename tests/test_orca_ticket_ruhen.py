"""#4649 RV-7: `orca_ticket.py ruhen` und die Wiederaufnahme in `auf` (T1-T31, Plan BAUPLAN_ruhen.md).

Aufbau: der echte `ot.main(["ruhen", ...])`-Ablauf. Ersetzt sind nur gh und orca (`RWelt`, Erweiterung
der `Welt` aus test_orca_ticket_4467_beispiele.py); Git ist ECHT, aber nur in Temp-Repos unter `tmp_path`
(Bare-Remote, Klon als Hauptordner, Ticket-Worktree). Abweichung vom Plan (Rechnerlast): auch die
Reihenfolge-Tests laufen gegen echtes Git statt gegen einen Git-Fake, weil ein zweiter Git-Fake mehr
Fehlerquellen braeuchte als er spart; gemessen wird mit `pytest --durations`. Die `auf`-Tests (T23-T29)
laufen gegen `FakeAuf` (ohne Prozess-Aufruf). Kein Netz, kein echtes gh, kein echtes Orca, kein Push
ausserhalb der Temp-Repos.
"""

import json
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from subprocess import run as run_echt
from types import SimpleNamespace

import pytest
from test_orca_ticket import Fake, FakeAuf, FakeFremdEnde, Fern5329, ohne_kontogrund, unter_kind5329
from test_orca_ticket_4467_beispiele import NR, ZWEIG, Welt, _git

from scripts import orca_ticket as ot
from scripts.start_hilfe import flags_verborgen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Tests treiben echtes Git in Temp-Repos (Bare-Remote), damit Sicherung, "
                        "Vorfahr-Logik und Raeumen gegen echtes Git-Verhalten belegt sind.",
    zustaendig="ticket-4649",
)

RUHE_WORT = "ruhen"
SECHS = ot.SELBST_DONE_LESUNGEN          # E12: stabile `done`-Lesungen nach dem letzten `working`


class ErstBeimAbruf:
    """Prozess-Antwort, die erst beim Abruf berechnet wird (haengt vom Lesestand ab)."""

    def __init__(self, liefere):
        self.liefere = liefere

    def abrufen(self):
        return self.liefere()


class StartTerminals:
    """E13: nur die Orca-/Prozess-Grenzen ersetzen, keine Erkennungsregel."""

    def __init__(self, welt, monkeypatch):
        self.welt = welt
        self.prompt = f"PS {welt.target}>"
        self.start = 1_790_000_000.0
        self.eintraege = [{
            "handle": "start1", "connected": True, "orphaned": False, "verdict": "live",
            "ptyId": "pty1", "executionHostId": "local", "preview": self.prompt,
            "lastOutputAt": (self.start + 4) * 1000,
            "incarnationId": "incarnation1", "worktreeId": f"repo1::{welt.target}",
            "worktreePath": str(welt.target), "branch": "refs/heads/" + ZWEIG,
            "tabId": "tab1", "leafId": "leaf1", "title": "4649", "writable": True,
        }]
        # Orca 1.4.318, 2026-12-22: Naht.orca unwraps result, not terminal.
        self.bild = {"terminal": {
            "handle": "start1", "status": "running", "tail": [self.prompt],
            "truncated": False, "limited": False, "oldestCursor": "0", "nextCursor": "0",
            "latestCursor": "0", "returnedLineCount": 1, "source": "stream",
        }}
        self.memory = {"worktrees": [{"sessions": [{"sessionId": "pty1", "pid": 101}]}]}
        self.prozesse = {101: ("pwsh.exe", self.start, [])}
        self.schreibzahl = 100
        self.anfang_datei = welt.target.parent / "ks-start-terminal-test.json"
        self.log = []
        self.close_fehler = False
        self.close_bleibt = False
        self.lesungen = 0
        original = welt.orca

        def orca(*args):
            if args[:2] == ("diagnostics", "memory"):
                self.log.append(args)
                if isinstance(self.memory, BaseException):
                    raise self.memory
                return self.memory
            if args[:2] == ("terminal", "read"):
                self.log.append(args)
                self.lesungen += 1
                if isinstance(self.bild, BaseException):
                    raise self.bild
                return dict(self.bild)
            if args[:2] == ("terminal", "close"):
                self.log.append(args)
                assert args == ("terminal", "close", "--terminal", args[3])
                if hasattr(welt, "verlauf"):
                    welt.verlauf.append(("orca", *args))
                if self.close_fehler:
                    raise ot.Abbruch("close verweigert")
                if not self.close_bleibt:
                    self.eintraege[:] = [t for t in self.eintraege if t["handle"] != args[3]]
                return {}
            return original(*args)

        def terminale(ordner, **kwargs):
            self.log.append(("list", str(ordner)))
            if hasattr(welt, "verlauf"):
                welt.verlauf.append(("terminale", str(ordner)))
            # E12-Lebend-Regel bleibt echt, auch fuer die Gegenlesung nach close.
            return ot.Naht.terminale_im(
                SimpleNamespace(orca=lambda *a: {"terminals": list(self.eintraege)}), ordner)

        def prozess(pid):
            self.log.append(("prozess", pid))
            wert = self.prozesse[pid]
            if isinstance(wert, ErstBeimAbruf):
                wert = wert.abrufen()
            if isinstance(wert, BaseException):
                raise wert
            return wert

        monkeypatch.setattr(welt, "orca", orca)
        monkeypatch.setattr(welt, "terminale_im", terminale)
        monkeypatch.setattr(welt, "terminal_prozess", prozess, raising=False)
        monkeypatch.setattr(welt, "start_anfang_datei", lambda ordner: self.anfang_datei, raising=False)

        def schreibzahl(pid):
            wert = self.schreibzahl
            if isinstance(wert, ErstBeimAbruf):
                wert = wert.abrufen()
            if isinstance(wert, BaseException):
                raise wert
            return wert

        monkeypatch.setattr(welt, "terminal_schreibzahl", schreibzahl, raising=False)

    def anfang_setzen(self, *, gekuerzt=True):
        self.anfang_datei.write_text(json.dumps({
            "pty1": {"pid": 101, "start": self.start, "write_count": 100},
        }), encoding="utf-8")
        self.eintraege[0]["lastOutputAt"] = None
        if gekuerzt:
            self.eintraege[0]["preview"] = self.prompt[:12]
            self.bild["terminal"]["tail"] = [self.prompt[:12]]

    def geschlossen(self):
        return [a for a in self.log if a[:2] == ("terminal", "close")]


# #5326: Fehler vorab: null + gekuerzter Prompt sperrt trotz unveraenderter Shell.
@pytest.mark.parametrize("gekuerzt", [True, False])
def test_t81(w, monkeypatch, capsys, gekuerzt):
    """Naechster T64: neu null und gespeicherter Zaehler statt Ausgabezeit."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.anfang_setzen(gekuerzt=gekuerzt)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert "Leeres Start-Terminal geschlossen: start1" in out
    assert not w.target.exists()


@pytest.mark.parametrize("zweite", [False, True])
def test_t82(f13, zweite):
    """Naechster T79: neu Zaehler steigt, auch erst beim zweiten Vergleich."""
    fake, terminals = f13
    terminals.anfang_setzen()
    werte = iter([100, 101] if zweite else [101])
    terminals.schreibzahl = ErstBeimAbruf(lambda: next(werte))
    gesperrt13(fake, terminals, "L3")
    assert terminals.lesungen == (2 if zweite else 1)


@pytest.mark.parametrize("fall", [
    "fehlt", "kaputt", "liste", "eintrag-liste", "pty", "pid", "start", "bool-pid",
    "bool-start", "bool-count", "negativ-count", "text-count", "count-fehlt", "count-unlesbar",
    "schluessel-fehlt", "ausgabe-text", "powershell.exe",
])
def test_t83(f13, fall):
    """Naechster T68/T69: neu fehlende/falsche Anfangswerte und Zaehlerbelege."""
    fake, terminals = f13
    terminals.anfang_setzen(gekuerzt=False)
    datei = terminals.anfang_datei
    daten = json.loads(datei.read_text(encoding="utf-8"))
    if fall == "fehlt":
        datei.unlink()  # Eigene nie versionierte Wegwerf-Datei im tmp_path.
    elif fall == "kaputt":
        datei.write_text("{", encoding="utf-8")
    elif fall == "count-unlesbar":
        terminals.schreibzahl = ot.Abbruch("kein Zugriff")
    elif fall == "schluessel-fehlt":
        del terminals.eintraege[0]["lastOutputAt"]
    elif fall == "ausgabe-text":
        terminals.eintraege[0]["lastOutputAt"] = "null"
    elif fall == "powershell.exe":
        terminals.prozesse[101] = ("powershell.exe", terminals.start, [])
    else:
        if fall == "liste":
            daten = []
        elif fall == "eintrag-liste":
            daten["pty1"] = []
        elif fall == "pty":
            daten["pty2"] = daten.pop("pty1")
        elif fall == "count-fehlt":
            del daten["pty1"]["write_count"]
        else:
            feld, wert = {
                "pid": ("pid", 102), "start": ("start", terminals.start + 1),
                "bool-pid": ("pid", True), "bool-start": ("start", True),
                "bool-count": ("write_count", True), "negativ-count": ("write_count", -1),
                "text-count": ("write_count", "100"),
            }[fall]
            daten["pty1"][feld] = wert
            # Gleiche Zahlenwerte: nur die Datei-Typ-/Vorzeichenpruefung sperrt.
            if fall == "bool-pid":
                terminals.memory["worktrees"][0]["sessions"][0]["pid"] = 1
                terminals.prozesse[1] = terminals.prozesse.pop(101)
            elif fall == "bool-start":
                terminals.prozesse[101] = ("pwsh.exe", 1, [])
            elif fall == "bool-count":
                terminals.schreibzahl = 1
            elif fall == "negativ-count":
                terminals.schreibzahl = -1
        datei.write_text(json.dumps(daten), encoding="utf-8")
    gesperrt13(fake, terminals, "L3")


@pytest.mark.parametrize("gekuerzt", [True, False])
def test_t84(f13, gekuerzt):
    """Naechster T67/T68: Anfangswert darf Zahl-Zweig nicht ueberstimmen."""
    fake, terminals = f13
    terminals.anfang_setzen(gekuerzt=gekuerzt)
    terminals.eintraege[0]["lastOutputAt"] = (terminals.start + (4 if gekuerzt else 11)) * 1000
    gesperrt13(fake, terminals, "L2" if gekuerzt else "L3")


def test_t85(tmp_path, monkeypatch, capsys):
    """Naechster T65: neu ende --verworfen mit null/Zaehler."""
    from test_orca_ticket_4467_beispiele import verworfen
    welt = Welt(tmp_path / "ende-null", monkeypatch, gepusht=False)
    terminals = StartTerminals(welt, monkeypatch)
    terminals.anfang_setzen()
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    assert len(terminals.geschlossen()) == 1
    assert welt.state == "CLOSED" and not welt.target.exists()


@pytest.mark.parametrize("fall", [
    "leer", "vorhanden", "kind", "null", "zaehler", "powershell", "l0", "l2", "zeit",
])
def test_t86(f13, fall):
    """Naechster T64: neu Festhalten statt Schliessen, niemals Anfangswert anheben."""
    fake, terminals = f13
    if fall == "vorhanden":
        terminals.anfang_setzen(gekuerzt=False)
        terminals.eintraege[0]["lastOutputAt"] = (terminals.start + 4) * 1000
        terminals.schreibzahl = 101
    elif fall == "kind":
        terminals.prozesse[101] = ("pwsh.exe", terminals.start, [202])
    elif fall == "null":
        terminals.eintraege[0]["lastOutputAt"] = None
    elif fall == "zaehler":
        werte = iter([100, 101])
        terminals.schreibzahl = ErstBeimAbruf(lambda: next(werte))
    elif fall == "powershell":
        terminals.prozesse[101] = ("powershell.exe", terminals.start, [])
    elif fall == "l0":
        terminals.eintraege[0]["executionHostId"] = "fern"
    elif fall == "l2":
        terminals.bild["terminal"]["draft"] = "Arbeit"
    elif fall == "zeit":
        terminals.eintraege[0]["lastOutputAt"] = (terminals.start + 11) * 1000
    warnungen = ot._start_anfang_festhalten(fake, fake.target)
    assert not terminals.geschlossen()
    if fall in ("leer", "vorhanden"):
        assert not warnungen
        assert json.loads(terminals.anfang_datei.read_text(encoding="utf-8")) == {
            "pty1": {"pid": 101, "start": terminals.start, "write_count": 100}}
    else:
        assert warnungen
        assert not terminals.anfang_datei.exists()


@pytest.mark.parametrize("fall", ["liste", "diagnostics", "zaehler", "datei", "keines-leer", "keine-fenster"])
def test_t87(tmp_path, monkeypatch, capsys, fall):
    """Naechster T23: neu Fehler beim Festhalten darf auf/Launch nicht abbrechen."""
    welt = auf_welt(tmp_path, monkeypatch)
    terminals = StartTerminals(welt, monkeypatch)
    if fall == "liste":
        def unlesbar(ordner):
            raise RuntimeError("list offline")
        monkeypatch.setattr(welt, "terminale_im", unlesbar)
    elif fall == "diagnostics":
        terminals.memory = ot.Abbruch("memory offline")
    elif fall == "zaehler":
        terminals.schreibzahl = ot.Abbruch("Zaehler offline")
    elif fall == "datei":
        terminals.anfang_datei = tmp_path  # Verzeichnis statt Datei: Schreibfehler.
    elif fall == "keines-leer":
        terminals.bild["terminal"]["draft"] = "Arbeit"
    else:
        terminals.eintraege.clear()
    assert ot.main(["auf", "2700"], naht=welt) == 0
    out = capsys.readouterr()
    assert any(c[:3] == ("orca", "agent", "launch") for c in welt.log)
    if fall == "keine-fenster":
        # 4e: genau ein Kontogrund ist gewollt, jede weitere stderr-Zeile bleibt verboten.
        assert ohne_kontogrund(out.err) == ""
        assert "WARNUNG" not in out.out
    else:
        assert "WARNUNG" in out.out + out.err
        assert "Anfangswert" in out.out + out.err
        grund = {
            "liste": "list offline",
            "diagnostics": "memory offline",
            "zaehler": "Zaehler offline",
            "datei": str(tmp_path),
            "keines-leer": "L2: Bildschirm-Belege fehlen oder weichen ab",
        }[fall]
        assert grund in out.out + out.err
    assert not terminals.geschlossen()


def test_t88(w, monkeypatch):
    """Naechster T64: neu echtes Git prueft Ort, Status und worktree remove."""
    StartTerminals(w, monkeypatch)
    monkeypatch.setattr(w, "start_anfang_datei",
                        lambda ordner: ot.Naht.start_anfang_datei(w, ordner))
    assert not ot._start_anfang_festhalten(w, w.target)
    datei = w.start_anfang_datei(w.target)
    assert datei.exists() and not datei.is_relative_to(w.target)
    assert _git(w.target, "status", "--porcelain", "--ignored") == ""
    _git(w.haupt, "worktree", "remove", str(w.target))
    assert not datei.exists()


# Runde 3: T86 prueft bisher nur denselben Prozess, nicht wiederverwendete ptyId.
@pytest.mark.parametrize("abweichung", ["pid", "start"])
@pytest.mark.parametrize("leer", [True, False])
def test_t89(f13, abweichung, leer):
    """Veralteten Eintrag nur nach vollstaendigem neuen Leer-Beleg ersetzen."""
    fake, terminals = f13
    terminals.anfang_setzen(gekuerzt=False)
    terminals.eintraege[0]["lastOutputAt"] = (terminals.start + 4) * 1000
    daten = json.loads(terminals.anfang_datei.read_text(encoding="utf-8"))
    daten["pty1"][abweichung] += 1
    terminals.anfang_datei.write_text(json.dumps(daten), encoding="utf-8")
    vorher = terminals.anfang_datei.read_bytes()
    if not leer:
        terminals.schreibzahl = ErstBeimAbruf(lambda: 100 + terminals.lesungen)
    warnungen = ot._start_anfang_festhalten(fake, fake.target)
    assert bool(warnungen) is not leer
    if leer:
        assert json.loads(terminals.anfang_datei.read_text(encoding="utf-8")) == {
            "pty1": {"pid": 101, "start": terminals.start, "write_count": 100}}
        assert terminals.lesungen == 1
    else:
        assert terminals.anfang_datei.read_bytes() == vorher
    assert not terminals.geschlossen()


# T83 prueft Lesefehler nur beim Vergleich, T87 bisher nur Verzeichnis statt Datei.
@pytest.mark.parametrize("fall", ["json", "liste", "eintrag", "zugriff", "schreiben"])
def test_t90(f13, monkeypatch, fall):
    """Dateifehler duerfen keinen vorhandenen Inhalt durch einen Anfangswert ersetzen."""
    fake, terminals = f13
    datei = terminals.anfang_datei
    inhalt = {"json": "{", "liste": "[]", "eintrag": '{"pty1": {}}'}.get(fall, "{}")
    datei.write_text(inhalt, encoding="utf-8")
    klasse = type(datei)
    vorher = set(datei.parent.iterdir())
    if fall == "schreiben":
        def ersetzen_scheitert(quelle, ziel):
            assert ot.Path(quelle).parent == datei.parent
            assert ot.Path(ziel) == datei
            assert json.loads(ot.Path(quelle).read_text(encoding="utf-8"))["pty1"]
            raise PermissionError("Anfangswert Schreiben verweigert")
        monkeypatch.setattr(ot.os, "replace", ersetzen_scheitert)
    elif fall == "zugriff":
        original = klasse.read_text

        def unlesbar(pfad, *args, **kwargs):
            if pfad == datei:
                raise PermissionError("Anfangswert Zugriff verweigert")
            return original(pfad, *args, **kwargs)
        monkeypatch.setattr(klasse, "read_text", unlesbar)
    warnungen = ot._start_anfang_festhalten(fake, fake.target)
    assert warnungen and "Anfangswert" in "; ".join(warnungen)
    assert datei.read_bytes() == inhalt.encode("utf-8")
    assert set(datei.parent.iterdir()) == vorher
    assert not terminals.geschlossen()


# T86 hat nur ein Fenster: ein Werkzeug-Fenster darf keinen falschen Alarm ausloesen.
@pytest.mark.parametrize("vorhanden", [False, True])
@pytest.mark.parametrize("stufe", ["L0", "L1", "L2", "L3"])
@pytest.mark.parametrize("zuerst", [False, True])
def test_t91(f13, vorhanden, stufe, zuerst):
    """Ein neuer oder prozessgleicher Beleg unterdrueckt nur Nicht-leer-Warnungen."""
    fake, terminals = f13
    if vorhanden:
        terminals.anfang_setzen(gekuerzt=False)
        terminals.schreibzahl = 101  # Derselbe Prozess: Anfangswert nie anheben.
    benutzt = dict(terminals.eintraege[0], handle="werkzeug", ptyId="pty2",
                   lastOutputAt=(terminals.start + 4) * 1000)
    terminals.memory["worktrees"][0]["sessions"].append({"sessionId": "pty2", "pid": 202})
    terminals.prozesse[202] = ("pwsh.exe", terminals.start, [])
    if stufe == "L0":
        benutzt["executionHostId"] = "fern"
    elif stufe == "L1":
        terminals.prozesse[202] = ("pwsh.exe", terminals.start, [303])
    elif stufe == "L2":
        benutzt["preview"] = "Arbeit"
    else:
        benutzt["lastOutputAt"] = None
    terminals.eintraege.insert(0 if zuerst else 1, benutzt)
    assert ot._start_anfang_festhalten(fake, fake.target) == []
    assert json.loads(terminals.anfang_datei.read_text(encoding="utf-8")) == {
        "pty1": {"pid": 101, "start": terminals.start, "write_count": 100}}
    assert not terminals.geschlossen()


def test_t92(tmp_path, monkeypatch, capsys):
    """T87: Start-Fenster erscheint erst beim Launch; keine Vorab-Liste verwenden."""
    welt = auf_welt(tmp_path, monkeypatch)
    welt.target = welt.basis_dir / "2700"  # FakeAuf legt diesen Ordner erst bei create an.
    terminals = StartTerminals(welt, monkeypatch)
    original = welt.terminale_im

    def erst_nach_launch(ordner, **kwargs):
        assert any(c[:3] == ("orca", "agent", "launch") for c in welt.log)
        return original(ordner, **kwargs)

    monkeypatch.setattr(welt, "terminale_im", erst_nach_launch)
    assert ot.main(["auf", "2700"], naht=welt) == 0
    ausgabe = capsys.readouterr()
    assert "WARNUNG" not in ausgabe.out + ausgabe.err
    assert json.loads(terminals.anfang_datei.read_text(encoding="utf-8")) == {
        "pty1": {"pid": 101, "start": terminals.start, "write_count": 100}}
    assert not terminals.geschlossen()


GEMESSEN_READ_E13 = {
    "id": "be487ab7-cfd4-4293-9cb1-01839dbe957d",
    "ok": True,
    "result": {
        "terminal": {
            "handle": "term_fc99dc48-bb2c-4d59-b33e-4a01a8f943ef",
            "status": "running",
            "tail": [
                "PS D:\\00_AI_Projekte\\01_Bau_System\\Bau_System.worktrees\\4649>"
            ],
            "truncated": False,
            "limited": False,
            "oldestCursor": "0",
            "nextCursor": "0",
            "latestCursor": "0",
            "returnedLineCount": 1,
            "source": "stream",
        }
    },
    "_meta": {"runtimeId": "20610524-184c-4d86-bfe6-b01a4dd17d86"},
}
GEMESSEN_LIST_E13 = {
    "handle": "term_fc99dc48-bb2c-4d59-b33e-4a01a8f943ef",
    "ptyId": "2b6b55b1-83d9-44f3-ad92-2bb1efd9e5b3::D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/4649@@024c8db3",
    "incarnationId": "21e14aff-61fe-47a1-9499-1aefef03b16f",
    "orphaned": False,
    "worktreeId": "2b6b55b1-83d9-44f3-ad92-2bb1efd9e5b3::D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/4649",
    "worktreePath": "D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/4649",
    "branch": "refs/heads/ticket/4649-sys-rechnerverbund-01-rv-7",
    "tabId": "57239c18-edd2-43b8-b9d7-2ab107159d8a",
    "leafId": "e342fda5-d345-455f-8192-4f02208988e4",
    "title": "4649",
    "connected": True,
    "writable": True,
    "lastOutputAt": None,
    "preview": "PS D:\\00_AI_Projekte\\01_Bau_System\\Bau_System.worktrees\\4649>",
    "executionHostId": "local",
    "verdict": "live",
}


def test_t77(f13):
    """T64 uses the same fake; only T77 checks that fake against literal measurements.

    Dependencies: _start_terminal_bild -> verworfen_vorpruefung -> ruhen/ende;
    StartTerminals -> this file and test_orca_ticket_4649_beispiele. W3 unchanged;
    rules/configuration/external writers: empty.
    Trace: cr-006b0a95b94c-f3bacf7-1:
    "_start_terminal_bild liest status/tail ohne result.terminal, kein leeres Start-Terminal wird geschlossen"
    """
    fake, terminals = f13
    # Naht.orca removes result, but must leave the measured terminal envelope.
    erwartet = GEMESSEN_READ_E13["result"]
    gelesen = fake.orca("terminal", "read", "--terminal", "start1")
    assert set(gelesen) == set(erwartet)
    assert {k: type(v) for k, v in gelesen["terminal"].items()} == {
        k: type(v) for k, v in erwartet["terminal"].items()
    }
    assert [type(v) for v in gelesen["terminal"]["tail"]] == [str]
    eintrag, = fake.terminale_im(fake.target)
    assert set(eintrag) == set(GEMESSEN_LIST_E13)
    for key, wert in GEMESSEN_LIST_E13.items():
        if key == "lastOutputAt":
            # Measured old window has null (L3 blocks); fresh fake needs a timestamp.
            assert type(eintrag[key]) in (int, float)
        else:
            assert type(eintrag[key]) is type(wert), key
    ot._start_terminal_bild(
        SimpleNamespace(orca=lambda *args: GEMESSEN_READ_E13["result"]),
        GEMESSEN_LIST_E13,
        r"D:\00_AI_Projekte\01_Bau_System\Bau_System.worktrees\4649",
    )
    vorher = terminals.lesungen
    vorpruefung13(fake)
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert terminals.lesungen - vorher == 2


@pytest.mark.parametrize("wechsel", ["ausgabe", "preview", "bild"])
def test_t79(f13, monkeypatch, wechsel):
    """T74 rereads processes/screen, but never changes a fresh list snapshot."""
    fake, terminals = f13
    original = fake.terminale_im
    listen = 0

    def terminale(ordner, **kwargs):
        nonlocal listen
        listen += 1
        frisch = [dict(t) for t in original(ordner)]
        if listen == 2 and frisch:
            if wechsel == "ausgabe":
                frisch[0]["lastOutputAt"] = (terminals.start + 11) * 1000
            elif wechsel == "preview":
                frisch[0]["preview"] += " Start-Sleep 600"
        return frisch

    monkeypatch.setattr(fake, "terminale_im", terminale)
    if wechsel == "bild":
        orca_original = fake.orca

        def orca(*args):
            if args[:2] == ("terminal", "read") and terminals.lesungen == 1:
                terminals.bild["terminal"]["latestCursor"] = "1"
            return orca_original(*args)

        monkeypatch.setattr(fake, "orca", orca)
    gesperrt13(fake, terminals, "L3" if wechsel == "ausgabe" else "L2")
    if wechsel != "bild":
        assert listen == 2


def test_t64(w, monkeypatch, capsys):
    """T35 sieht nur tote Reiter; faengt neu: unbenutzte lebende Start-Shell sperrt ruhen."""
    terminals = StartTerminals(w, monkeypatch)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert "Leeres Start-Terminal geschlossen: start1" in out
    assert w.pos("orca", "terminal", "close") < w.pos("git", "push")
    assert not w.target.exists() and w.labels == set()
    assert [a[:2] for a in terminals.log] == [
        ("list", str(w.target)), ("diagnostics", "memory"), ("terminal", "read"),
        ("prozess", 101), ("list", str(w.target)), ("terminal", "read"), ("prozess", 101),
        ("terminal", "close"), ("list", str(w.target)), ("list", str(w.target)),
    ]


@pytest.mark.parametrize("fall", [
    "tail-text", "tail-null", "tail-objekt", "tail-zahl", "tail-zwei-zeilen",
    "draft-inhalt", "draft-typ", "draft-leer", "draft-null",
])
def test_t78(f13, fall):
    """T67 covers screen contents; only this test rejects tail type drift explicitly."""
    fake, terminals = f13
    bild = terminals.bild["terminal"]
    if fall.startswith("tail-"):
        bild["tail"] = {
            "tail-text": terminals.prompt, "tail-null": None,
            "tail-objekt": {"0": terminals.prompt}, "tail-zahl": [123],
            "tail-zwei-zeilen": [terminals.prompt, terminals.prompt],
        }[fall]
    else:
        bild["draft"] = {
            "draft-inhalt": "Start-Sleep 600", "draft-typ": [],
            "draft-leer": "", "draft-null": None,
        }[fall]
    if fall in ("draft-leer", "draft-null"):
        # Existing L2 contract permits an empty/null optional draft as well as omission.
        vorpruefung13(fake)
        assert len(terminals.geschlossen()) == 1
    else:
        gesperrt13(fake, terminals, "L2")


@pytest.mark.parametrize("fall", [
    "huelle-fehlt", "huelle-fehlt-zweitlesen", "huelle-null", "eintrag-fehlt",
    "eintrag-doppelt", "liste-fehler", "l0-wechsel", "pty-wechsel",
])
def test_t80(f13, monkeypatch, fall):
    """T69 covers initial missing evidence; new: envelope and second-list evidence loss."""
    fake, terminals = f13
    if fall.startswith("huelle-"):
        original = fake.orca

        def orca(*args):
            antwort = original(*args)
            if args[:2] == ("terminal", "read"):
                if fall == "huelle-null":
                    return {"terminal": None}
                if fall == "huelle-fehlt" or terminals.lesungen == 2:
                    return antwort["terminal"]
            return antwort

        monkeypatch.setattr(fake, "orca", orca)
    else:
        original = fake.terminale_im
        listen = 0

        def terminale(ordner, **kwargs):
            nonlocal listen
            listen += 1
            frisch = [dict(t) for t in original(ordner)]
            if listen == 2:
                if fall == "eintrag-fehlt":
                    return []
                if fall == "eintrag-doppelt":
                    return frisch * 2
                if fall == "liste-fehler":
                    raise ot.OrcaAusfall("list offline")
                if fall == "l0-wechsel":
                    frisch[0]["executionHostId"] = "anderer-host"
                elif fall == "pty-wechsel":
                    frisch[0]["ptyId"] = "pty2"
            return frisch

        monkeypatch.setattr(fake, "terminale_im", terminale)
        if fall == "pty-wechsel":
            # Same PID/start does not authorize a different PTY identity.
            terminals.memory["worktrees"][0]["sessions"].append({"sessionId": "pty2", "pid": 101})
    gesperrt13(fake, terminals,
               "L2" if fall.startswith("huelle-") else "L1" if fall == "pty-wechsel" else "L0")


def test_t65(tmp_path, monkeypatch, capsys):
    """T36 sieht beendete Reiter; faengt neu: auch ende --verworfen schliesst die Start-Shell."""
    from test_orca_ticket_4467_beispiele import verworfen
    welt = Welt(tmp_path / "ende-start", monkeypatch, gepusht=False)
    terminals = StartTerminals(welt, monkeypatch)
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert "Leeres Start-Terminal geschlossen: start1" in out
    assert welt.state == "CLOSED" and not welt.target.exists()


@pytest.fixture
def f13(tmp_path, monkeypatch):
    """Negative Vorpruefungen brauchen kein Git: alle Grenzen ueber Fake."""
    fake = Fake(tmp_path, monkeypatch)
    terminals = StartTerminals(fake, monkeypatch)
    return fake, terminals


def vorpruefung13(fake):
    return ot.verworfen_vorpruefung(fake, ot.Ziel(fake.target, fake.zweig), "2118", praxis=False)


def gesperrt13(fake, terminals, beleg):
    with pytest.raises(ot.Abbruch, match="Lebendes Terminal im Ordner; nichts geaendert") as exc:
        vorpruefung13(fake)
    assert beleg in str(exc.value)
    assert terminals.geschlossen() == []
    assert fake.effects == [] and fake.target.exists()


def test_t66(f13):
    """T36 kennt nur live/tot; faengt neu: Kindprozess trotz nacktem Prompt."""
    fake, terminals = f13
    terminals.prozesse[101] = ("pwsh.exe", terminals.start, [202])
    gesperrt13(fake, terminals, "L1")


@pytest.mark.parametrize("fall", [
    "zweite-zeile", "befehl", "verzeichnis", "cursor", "truncated", "limited", "draft",
    "read-fehler", "read-form", "leere-zeile", "leerer-tail", "preview-fehlt",
    "status-fehlt", "truncated-fehlt", "limited-fehlt", "tail-fehlt", "latestCursor-fehlt",
    "draft-fehlt", "schmal",
])
def test_t67(f13, fall):
    """T34 prueft list-Felder, nicht L2; neu: Verlauf/Eingabe/Lesefehler und schmaler Prompt."""
    fake, terminals = f13
    bild = terminals.bild["terminal"]
    if fall == "zweite-zeile":
        bild["tail"].append("Ausgabe")
    elif fall == "befehl":
        terminals.eintraege[0]["preview"] += " Start-Sleep 600"
    elif fall == "verzeichnis":
        terminals.eintraege[0]["preview"] = "PS D:\\anders>"
    elif fall == "cursor":
        bild["latestCursor"] = "1"
    elif fall in ("truncated", "limited"):
        bild[fall] = True
    elif fall == "draft":
        bild["draft"] = "Start-Sleep 600"
    elif fall == "read-fehler":
        terminals.bild = ot.OrcaAusfall("read offline")
    elif fall == "read-form":
        # Die Systemgrenze liefert eine Liste statt eines Bildschirm-Objekts.
        original = fake.orca
        fake.orca = lambda *a: [] if a[:2] == ("terminal", "read") else original(*a)
    elif fall == "leere-zeile":
        bild["tail"] = [" "]
    elif fall == "leerer-tail":
        bild["tail"] = []
    elif fall == "preview-fehlt":
        del terminals.eintraege[0]["preview"]
    elif fall == "draft-fehlt":
        # Plan E13: "kein draft"; Orca omits this optional field on an empty prompt.
        assert "draft" not in bild
    elif fall.endswith("-fehlt"):
        del bild[fall.removesuffix("-fehlt")]
    elif fall == "schmal":
        bild["tail"] = [terminals.prompt[:44]]
        terminals.eintraege[0]["preview"] = terminals.prompt.lower() + "  "
    if fall in ("schmal", "draft-fehlt"):
        vorpruefung13(fake)
        assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    else:
        gesperrt13(fake, terminals, "L2")


@pytest.mark.parametrize("ausgabe,leer", [(4, True), (10, True), (11, False),
                                        (None, False), ("fehlt", False),
                                        (float("nan"), False), (float("inf"), False)])
def test_t68(f13, ausgabe, leer):
    """T36 prueft keine Zeit; neu: nach 10 s/cls, null, fehlende oder unendliche Ausgabezeit."""
    fake, terminals = f13
    if ausgabe == "fehlt":
        del terminals.eintraege[0]["lastOutputAt"]
    else:
        terminals.eintraege[0]["lastOutputAt"] = (
            None if ausgabe is None else (terminals.start + ausgabe) * 1000)
    if leer:
        vorpruefung13(fake)
        assert len(terminals.geschlossen()) == 1
    else:
        gesperrt13(fake, terminals, "L3")


@pytest.mark.parametrize("fall", [
    "ptyId", "handle", "connected", "orphaned", "verdict", "executionHostId", "fremd",
    "diagnostics", "memory-form", "sessions-form", "session-form", "kein-treffer",
    "zwei-treffer", "pid-fehlt", "pid-bool", "prozess-weg", "zugriff", "psutil-fehlt", "cmd.exe",
])
def test_t69(f13, monkeypatch, fall):
    """T34 kennt list-Luecken, nicht L0/L1; neu: Identitaet, diagnostics, echte Prozess-Naht."""
    import sys
    fake, terminals = f13
    if fall in ("ptyId", "handle", "connected", "orphaned", "verdict", "executionHostId"):
        del terminals.eintraege[0][fall]
    elif fall == "fremd":
        terminals.eintraege[0]["executionHostId"] = "razer"
    elif fall == "diagnostics":
        terminals.memory = ot.OrcaAusfall("diagnostics offline")
    elif fall == "memory-form":
        terminals.memory = {}
    elif fall == "sessions-form":
        terminals.memory = {"worktrees": [{}]}
    elif fall == "session-form":
        terminals.memory = {"worktrees": [{"sessions": [None]}]}
    elif fall == "kein-treffer":
        terminals.memory["worktrees"][0]["sessions"] = []
    elif fall == "zwei-treffer":
        terminals.memory["worktrees"][0]["sessions"] *= 2
    elif fall == "pid-fehlt":
        del terminals.memory["worktrees"][0]["sessions"][0]["pid"]
    elif fall == "pid-bool":
        terminals.memory["worktrees"][0]["sessions"][0]["pid"] = True
    else:
        # Auch die reale Naht mit Attrappe der Bibliothek fahren: kein echter OS-Prozess.
        class ProzessFehler(Exception):
            pass

        def process(pid):
            assert pid == 101
            if fall in ("prozess-weg", "zugriff"):
                raise ProzessFehler(fall)
            return SimpleNamespace(name=lambda: "cmd.exe", create_time=lambda: terminals.start,
                                   children=lambda *, recursive: [])

        monkeypatch.setitem(sys.modules, "psutil", None if fall == "psutil-fehlt" else
                            SimpleNamespace(Process=process, Error=ProzessFehler))
        monkeypatch.setattr(fake, "terminal_prozess", ot.Naht.terminal_prozess)
    gesperrt13(fake, terminals, "L0" if fall in (
        "ptyId", "handle", "connected", "orphaned", "verdict", "executionHostId", "fremd") else "L1")


def test_t70(f13):
    """T66 hat nur ein Fenster; neu: kein Teil-Schliessen beim zweiten benutzten Terminal."""
    fake, terminals = f13
    terminals.eintraege.append({**terminals.eintraege[0], "handle": "start2", "ptyId": "pty2"})
    terminals.memory["worktrees"][0]["sessions"].append({"sessionId": "pty2", "pid": 102})
    terminals.prozesse[102] = ("powershell.exe", terminals.start, [303])
    gesperrt13(fake, terminals, "L1")
    assert ("prozess", 101) in terminals.log and ("prozess", 102) in terminals.log


@pytest.mark.parametrize("zustand", ["working", "blocked", "waiting"])
def test_t71(f13, zustand):
    """T40 prueft Sitzungen ohne leeres Fenster; neu: P6 prueft Sitzung VOR jedem close."""
    fake, terminals = f13
    fake.sitzungen[ot.norm(fake.target)] = sitzung(zustand)
    with pytest.raises(ot.KindArbeitet, match="Kind arbeitet wieder"):
        vorpruefung13(fake)
    assert terminals.log == [] and fake.effects == []


@pytest.mark.parametrize("fehler", ["close", "lebt-weiter"])
def test_t72(w, monkeypatch, capsys, fehler):
    """T10 sperrt bei Pushfehler; neu: close-Fehler/Rest-Terminal sperrt schon VOR Sicherung."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.close_fehler = fehler == "close"
    terminals.close_bleibt = fehler == "lebt-weiter"
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1, out
    assert ("Leeres Terminal nicht geschlossen (close verweigert); nichts geraeumt"
            if fehler == "close" else "Lebendes Terminal im Ordner; nichts geaendert") in out
    assert len(terminals.geschlossen()) == 1
    assert not w.hat("git", "push") and not w.hat("orca", "worktree", "rm")
    assert w.labels == {"laeuft"} and w.state == "OPEN" and w.target.exists()
    assert w.wirkungen() == []


def test_t73(w, monkeypatch, capsys):
    """T8/T41 pruefen Sitzungswechsel; neu: in W3 neu leeres Fenster bleibt offen, Marke zurueck."""
    terminals = StartTerminals(w, monkeypatch)
    start = dict(terminals.eintraege[0])
    terminals.eintraege.clear()
    original = w.gh

    def gh(*args):
        wert = original(*args)
        if args[:2] == ("issue", "edit") and "--remove-label" in args:
            terminals.eintraege.append(start)
        return wert

    monkeypatch.setattr(w, "gh", gh)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Lebendes Terminal" in out, out
    assert terminals.geschlossen() == [] and ("diagnostics", "memory") not in terminals.log
    assert w.labels == {"laeuft"} and w.hat("gh", "issue", "edit", NR, "--add-label", "laeuft")
    assert not w.hat("orca", "worktree", "rm") and w.target.exists()


@pytest.mark.parametrize("wechsel", ["keiner", "kind", "bild", "prozess"])
def test_t74(f13, monkeypatch, wechsel):
    """T64 prueft den Gluecksfall; neu: zweite Lesung von Bildschirm/Kindern/Prozess-Identitaet."""
    fake, terminals = f13
    if wechsel == "kind":
        terminals.prozesse[101] = ErstBeimAbruf(lambda: (
            "pwsh.exe", terminals.start, [202] if terminals.lesungen == 2 else []))
    elif wechsel == "prozess":
        terminals.prozesse[101] = ErstBeimAbruf(lambda: (
            "pwsh.exe", terminals.start + (1 if terminals.lesungen == 2 else 0), []))
    elif wechsel == "bild":
        original = fake.orca

        def orca(*args):
            if args[:2] == ("terminal", "read") and terminals.lesungen == 1:
                terminals.bild["terminal"]["tail"][0] += " Start-Sleep 600"
            return original(*args)

        monkeypatch.setattr(fake, "orca", orca)
    if wechsel == "keiner":
        vorpruefung13(fake)
        assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
        assert terminals.lesungen == 2
    else:
        gesperrt13(fake, terminals, "L2" if wechsel == "bild" else "L1")


@pytest.mark.parametrize("wert,leer", [(-1, True), (-2, False), ("sekunden", False)])
def test_t75(f13, wert, leer):
    """T68 prueft obere Grenze; neu: untere inklusive Grenze und falsche Einheit."""
    fake, terminals = f13
    terminals.eintraege[0]["lastOutputAt"] = (
        terminals.start + 4 if wert == "sekunden" else (terminals.start + wert) * 1000)
    if leer:
        vorpruefung13(fake)
        assert len(terminals.geschlossen()) == 1
    else:
        gesperrt13(fake, terminals, "L3")


@pytest.mark.parametrize("wert", [True, False, "1790000004000", []])
def test_t76(w, monkeypatch, capsys, wert):
    """T68 prueft null/fehlend; neu: bool/andere Typen sperren ohne TypeError aus main."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.eintraege[0]["lastOutputAt"] = wert
    if isinstance(wert, bool):
        # Bool wuerde ohne explizite Abweisung numerisch ins Startfenster passen.
        terminals.prozesse[101] = ("pwsh.exe", 0.0, [])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "L3" in out, out
    assert terminals.geschlossen() == [] and w.wirkungen() == []
    assert w.target.exists() and w.labels == {"laeuft"}

# Gemessene Orca-Formen (Orca 1.4.313, 2026-12-18, `orca terminal list --json`, Plan E12 (a)).
BEENDET = {"handle": "t1", "connected": False, "orphaned": False, "verdict": "exited", "ptyId": None,
           "writable": False, "lastOutputAt": None, "incarnationId": None}
LEBEND = {"handle": "t2", "connected": True, "orphaned": False, "verdict": "live", "ptyId": "pty1",
          "writable": True}


def iso(epoche):
    return datetime.fromtimestamp(epoche, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fernsicht5329(welt, monkeypatch, *, ordner=None, luecke=False):
    """Only the Orca list boundary; real lage_eintraege must discover the peer."""
    original = welt.orca

    def orca(*args):
        if args[:2] == ("worktree", "list"):
            if "--environment" in args:
                if luecke:
                    raise ot.OrcaAusfall("razer unerreichbar")
                return {"worktrees": ([{"id": "fern", "path": "D:/fern/2118",
                          "branch": "refs/heads/ticket/2118-test", "repoId": "f"}]
                                      if ordner else []),
                        "truncated": False, "hostScope": {"omittedHostIds": []}}
            daten = original(*args)
            daten["hostScope"] = {"omittedHostIds": ["peer"], "omittedHostSelectors": [
                {"hostId": "peer", "selector": "--environment " + ("razer" if luecke else "Hans02")}]}
            return daten
        return original(*args)
    monkeypatch.setattr(welt, "orca", orca)


@pytest.mark.parametrize("befehl,luecke", [("ruhen", False), ("ruhen", True), ("ende", False)])
def test_5329_t15_t16_t17_fernordner(tmp_path, monkeypatch, capsys, befehl, luecke):
    """E5 T15/T16/T17; closest test_t19: no remote folder or unreadable peer there.
    Catches caller effects without complete remote sight; not uncoupled machines.
    """
    w = Fake(tmp_path, monkeypatch)
    w.ziele, w.entry, w.branch = [], False, False
    fernsicht5329(w, monkeypatch, ordner=True, luecke=luecke)
    rc = ot.main([befehl, "--ticket", "2118", "--hans-wort", "ja"], naht=w)
    text = capsys.readouterr().err
    assert rc == 1, text
    assert ("nicht belegbar" if luecke else "--rechner Hans02") in text
    assert w.effects == []


@pytest.mark.parametrize("rest", [False, True])
def test_5329_t18_t18b_falsches_ziel(tmp_path, monkeypatch, capsys, rest):
    """E5 T18/T18b; closest T15 above never sends a remote command.
    Drives target rejection AND caller remote sight, with/without an old branch.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    target.ziele, target.entry, target.branch = [], False, rest
    caller.entry = False
    fernsicht5329(caller, monkeypatch, ordner=True)
    fern = Fern5329(caller, target, monkeypatch, umgebung="B")
    rc = ot.main(["ruhen", "--ticket", "2118", "--hans-wort", "ja", "--rechner", "B"], naht=caller)
    text = capsys.readouterr().err
    assert rc == 1 and "Ordner liegt am Rechner Hans02" in text, text
    assert any("KS_ENDE_FEHLER" in z and "kein Ordner zu #2118" in z for z in fern.output)
    assert target.effects == caller.effects == []


@pytest.mark.parametrize("befehl", ["ruhen", "ende"])
def test_5329_t18e_fernsicht_luecke(tmp_path, monkeypatch, capsys, befehl):
    """E5 T18e; closest T16: adds target miss and ensures no second, permitted run."""
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    target.ziele, target.entry = [], False
    caller.entry = False
    fernsicht5329(caller, monkeypatch, luecke=True)
    fern = Fern5329(caller, target, monkeypatch, umgebung="B")
    rc = ot.main([befehl, "--ticket", "2118", "--hans-wort", "ja", "--rechner", "B"], naht=caller)
    text = capsys.readouterr().err
    assert rc == 1 and "nicht belegbar" in text, text
    assert sum(a[:2] == ("terminal", "create") for a in fern.calls) == 1
    assert target.effects == caller.effects == []


def test_5329_t5_t6_fern_kindarbeitet(tmp_path, monkeypatch, capsys):
    """E2 T5/T6; closest test_t07 is local only. Remote KindArbeitet cannot become success."""
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    target.sitzungen[ot.norm(target.target)] = sitzung("blocked")
    fern = Fern5329(caller, target, monkeypatch)
    rc = ot.main(["ruhen", "--ticket", "2118", "--hans-wort", "ja", "--rechner", "Hans02"], naht=caller)
    text = capsys.readouterr().err
    assert rc == 1 and "KindArbeitet" in text and "Kind arbeitet" in text, text
    # #6080: Repo-Lesung zur Code-Wahl ist rein lesend; keine weitere Wirkung ist erlaubt.
    assert all(a[:2] in [("worktree", "list"), ("repo", "list"), ("agent", "list"),
                        ("terminal", "create"), ("terminal", "read"), ("terminal", "close")]
               for a in fern.calls)
    assert caller.effects == target.effects == []
    assert all(c[1] not in ("fetch", "push", "branch") for c in caller.calls if c[0] == "git")


class WerkRuhe5329(FakeFremdEnde):
    """Fast deterministic boundary world; the real ruhen and all guards run unchanged."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.verlauf, self.pausen = [], 0
        self.labels, self.marke_haftet, self.labels_roh = {"laeuft"}, False, None
        self.kommentare = [{"body": "## Stand\nsauber", "createdAt": "2099-01-01T00:00:00Z",
                            "url": "https://example.invalid/stand"}]

    def gh(self, *args):
        return RWelt.gh(self, *args)

    def marke_setzen(self, nr):
        self.gh("issue", "edit", nr, "--add-label", "laeuft")
        return ""

    def repo_id(self, pfad=None, *, anlegen=False):
        assert not anlegen
        return "repo-id"  # Fixed primary repository in Fake's Orca/Git boundary world.

    def git(self, *args, **kwargs):
        if args[:2] == ("-C", str(self.werk)):
            return super().git(*args[2:], cwd=self.werk, **kwargs)
        if args[0] == "ls-remote":
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout="", returncode=0)
        return super().git(*args, **kwargs)

    def pause(self):
        self.pausen += 1
        assert self.pausen <= SECHS * 3, "P2a must read the same workpiece as P6"

    def orca(self, *args):
        if args[:2] == ("worktree", "rm"):
            self.calls.append(("orca", *args))
            self.effects.append(("orca", *args))
            if args[3] == "id:fremd-id::" + str(self.werk):
                self.w_entry = False
            else:
                assert not self.werk.exists(), "workpiece must be removed before control folder"
                if self.target.exists():
                    self.target.rmdir()
                self.entry, self.ziele = False, []
            return {}
        daten = super().orca(*args)
        if args[:2] == ("worktree", "list"):
            for e in daten["worktrees"]:
                e["hostId"], e["isMainWorktree"] = "local", False
        return daten


def werk_lauf5329(w, capsys):
    rc = ot.main(["ruhen", "--ticket", "2118", "--hans-wort", "ja"], naht=w)
    out = capsys.readouterr()
    return rc, out.out + out.err


def test_5329_t19b_ruhen_laesst_unter_ticket_stehen(tmp_path, monkeypatch, capsys):
    """T19b | E6: T8 raeumt ein echtes Werkstueck; neu bleibt ein arbeitendes Unter-Ticket
    mit anderer repoId stehen und wird weder in P2a/P6 noch W3/W5 mitgelesen/geraeumt.
    Faengt nicht Orcas Eltern-Kaskade (EP nach der Landung).
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    w.werk.rmdir()  # Eigener leerer Temp-Ordner: dieser Test hat kein echtes Werkstueck.
    w.w_entry = False
    kind = unter_kind5329(w, monkeypatch)
    pfad = kind["path"]
    w.sitzungen[ot.norm(pfad)] = [{"state": "working", "orcaSessionId": "unter-arbeitet"}]
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 0, text
    assert not w.target.exists() and not w.entry and not w.branch
    assert w.state == "OPEN" and w.labels == set()
    assert ot.eintrag_finden(w.orca("worktree", "list")["worktrees"], pfad) == kind
    assert ot.Path(pfad).is_dir()
    assert not any(c[0] in ("sitzungen", "terminale") and c[1] == pfad for c in w.calls)
    assert not any(pfad in c or "id:unter-id" in c for c in w.effects)


@pytest.mark.parametrize("fehler", [False, True])
def test_t7_135_136_ruhen_protokoll(tmp_path, monkeypatch, capsys, handgriffe, fehler):
    """Teil 3; naechster E/F: bytegleiche Sicherung vor Steuer-/Werk-Entfernung.
    Grenze: Git/Orca/gh gefaelscht, Temp-Dateien echt; Race nach Kopie offen."""
    from test_orca_ticket import _b77_protokolle, _b77_vor_rm
    w = WerkRuhe5329(tmp_path, monkeypatch)
    name = "einordnung_waechter_protokoll.jsonl"
    w.ignored = w.w_ignored = [name]
    pfade = [(w.werk, "werkstueck"), (w.target, "steuer")]
    protokolle = _b77_protokolle(tmp_path, monkeypatch, pfade, fehler=fehler)
    gesehen = protokolle.gesehen
    git_alt, orca_alt = w.git, w.orca

    def git(*args, **kw):
        if args[:2] == ("worktree", "remove"):
            _b77_vor_rm(protokolle, ot.Path(args[-1]))
        return git_alt(*args, **kw)

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            _b77_vor_rm(protokolle, w.target)
        return orca_alt(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "orca", orca)
    rc, text = werk_lauf5329(w, capsys)
    if fehler:
        assert rc == 1 and "Sicherung absichtlich gesperrt" in text
        assert not gesehen and all((p / name).is_file() for p, _ in pfade)
    else:
        assert rc == 0, text
        assert gesehen == pfade and all(not p.exists() for p, _ in pfade)
    assert w.state == "OPEN" and not (w.haupt / name).exists()


@pytest.mark.parametrize("fehler", [False, True])
def test_t7_135_136_ruhen_ks_bau_protokoll(tmp_path, monkeypatch, capsys, handgriffe, fehler):
    """Teil 3; naechster D/E: Papier/Code-Kopien im wirklichen Zwei-Seiten-Ruheweg.
    Grenze: kleines echtes Temp-Git, Orca/gh gefaelscht; keine Rechnerprobe/Race-Garantie."""
    from test_wksbau6_b7_u3 import KWelt
    from test_orca_ticket import _b77_protokolle, _b77_vor_rm
    w = KWelt(tmp_path / "w", monkeypatch)
    name = "einordnung_waechter_protokoll.jsonl"
    for haupt in (w.haupt, w.klon):
        with (haupt / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
            f.write("\n" + name + "\n")
    pfade = [(w.target, "papier"), (w.code, "code")]
    protokolle = _b77_protokolle(tmp_path, monkeypatch, pfade, fehler=fehler, nr=NR)
    gesehen = protokolle.gesehen
    original = w.orca

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            _b77_vor_rm(protokolle, w.code if args[3].endswith(str(w.code)) else w.target)
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    rc, text = ruhen_lauf(w, capsys)
    if fehler:
        assert rc == 1 and "Sicherung absichtlich gesperrt" in text
        assert not gesehen and all((p / name).is_file() for p, _ in pfade)
    else:
        assert rc == 0, text
        assert gesehen == pfade and all(not p.exists() for p, _ in pfade)
    assert w.state == "OPEN"
    assert all(not (p / name).exists() for p in (w.haupt, w.klon))


def test_5329_t8_sauberes_werkstueck(tmp_path, monkeypatch, capsys):
    """T8 | E3. Closest test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer closes the ticket.
    Only this requires ruhen to remove both folders/branches/entries while keeping OPEN.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 0, text
    assert not w.werk.exists() and not w.target.exists()
    assert not w.w_branch and not w.branch and not w.entry and not w.w_entry
    assert w.state == "OPEN" and w.labels == set()


@pytest.mark.parametrize("fehler", ["ignoriert", "commit"])
def test_5329_t9_t10_werk_ungesichert(tmp_path, monkeypatch, capsys, handgriffe, fehler):
    """T9/T10 | E3. Closest test_t09 only checks unknown files in the control folder.
    Own work / unknown ignored files in the foreign repo must stop before W1.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    if fehler == "ignoriert":
        (w.werk / "fremd.txt").write_text("nicht wegwerfen", encoding="utf-8")
        w.w_ignored = ["fremd.txt"]
    else:
        w.w_ancestor = 1
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 1, text
    assert w.effects == [] and w.labels == {"laeuft"} and w.werk.exists() and w.target.exists()
    if fehler == "ignoriert":
        assert handgriffe and "Handgriff" in text and "fremd.txt" in text, text
    else:
        assert "ungelandete Arbeit" in text, text


def test_5329_t11b_werk_wartet(tmp_path, monkeypatch, capsys):
    """T11b | E3. Closest test_t38 waits only in the control folder; no P2a/P6 path mismatch.
    A deterministic pause guard detects endless loops without a wall-clock timeout.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    w.sitzungen_folge[ot.norm(w.werk)] = [sitzung("working")] + [sitzung("done")] * (SECHS + 6)
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 0 and "ruhen wartet" in text and w.pausen >= SECHS - 1, text
    assert not w.werk.exists() and not w.target.exists()


@pytest.mark.parametrize("stelle", ["W3", "W5", "remove"])
def test_5329_t11c_werk_beginnt_erneut(tmp_path, monkeypatch, capsys, stelle):
    """T11c | E3. Closest test_t40 sees a returning CONTROL session, never the workpiece.
    Here it starts after P6 at W3, W5 retry, or immediately before Git removal.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    original_gh, original_git = w.gh, w.git

    def gh(*args):
        result = original_gh(*args)
        if stelle == "W3" and args[:2] == ("issue", "edit") and "--remove-label" in args:
            w.sitzungen[ot.norm(w.werk)] = sitzung("blocked")
        return result

    def git(*args, **kwargs):
        if (stelle == "W5" and args[0] == "status" and kwargs.get("cwd") == w.werk
                and not w.labels):
            w.sitzungen[ot.norm(w.werk)] = sitzung("blocked")
            raise ot.Abbruch("Werkstueck belegt")
        result = original_git(*args, **kwargs)
        if stelle == "remove" and args[:2] == ("-C", str(w.werk)) and not w.labels:
            w.sitzungen[ot.norm(w.werk)] = sitzung("blocked")
        return result

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "git", git)
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 1 and "Kind arbeitet" in text, text
    assert not any(e[0] == "fremd-git" and e[2:4] == ("worktree", "remove") for e in w.effects)
    assert w.werk.exists() and w.target.exists()


@pytest.mark.parametrize("fern", [False, True])
@pytest.mark.parametrize("befehl", ["ruhen", "ende"])
def test_5329_r1_fremdhost_ist_keine_abwesenheit(tmp_path, monkeypatch, capsys, fern, befehl):
    """R1/E5: neighbour T18e has an omitted peer, not an inline foreign-host entry.
    Only this catches local lexists(False) being used as evidence about another host.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch) if fern else caller
    caller.ziele, caller.entry, caller.branch = [], False, False
    target.ziele, target.entry, target.branch = [], False, False
    original = target.orca

    def orca(*args, **kwargs):
        data = original(*args, **kwargs)
        if args[:2] == ("worktree", "list"):
            data["worktrees"].append({"id": "foreign", "path": str(tmp_path / "absent-here"),
                                      "branch": "refs/heads/ticket/2118-test", "hostId": "C",
                                      "repoId": "remote-repo"})
        return data

    monkeypatch.setattr(target, "orca", orca)
    transport = Fern5329(caller, target, monkeypatch, umgebung="B") if fern else None
    args = [befehl, "--ticket", "2118", "--hans-wort", "ja"]
    if fern:
        args += ["--rechner", "B"]
    rc = ot.main(args, naht=caller)
    text = capsys.readouterr().err
    assert rc == 1, text
    assert target.effects == caller.effects == []
    assert "nicht belegbar" in text, text
    if fern:
        assert sum(a[:2] == ("terminal", "create") for a in transport.calls) == 1


def test_5329_r1_werk_loeschung_vor_w1(tmp_path, monkeypatch, capsys):
    """R1/E3 P7; neighbour T9/T10 has ignored files/commits, not status ' D'.
    A tracked deletion must stop before the Ruhe-Vermerk and label removal.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    w.w_status = " D tracked.py\n"
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 1, text
    assert "Werkstueck ungesichert" in text, text
    assert w.effects == [] and w.labels == {"laeuft"}
    assert w.werk.exists() and w.target.exists()


@pytest.mark.parametrize("fehler", ["terminal", "status", "remove"])
def test_5329_r1_werk_w5_fehler_keinen_steuer_handgriff(
        tmp_path, monkeypatch, capsys, handgriffe, fehler):
    """R1/E3 W5; neighbour T11c has a returning session, not a quiet-session failure.
    Keep the control folder, report the workpiece cause, restore the label if nothing removed.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    original_git, original_terminale = w.git, w.terminale_im
    vor_remove = False

    def git(*args, **kwargs):
        nonlocal vor_remove
        if not w.labels and kwargs.get("cwd") == w.werk and args[0] == "status" and fehler == "status":
            w.w_status = " M tracked.py\n"
        if not w.labels and args[:2] == ("worktree", "remove") and fehler == "remove":
            raise ot.Abbruch("git remove verweigert")
        result = original_git(*args, **kwargs)
        if args[:2] == ("-C", str(w.werk)) and not w.labels:
            vor_remove = True
        return result

    def terminale(pfad, **kwargs):
        if fehler == "terminal" and ot.norm(pfad) == ot.norm(w.werk) and vor_remove:
            return True
        return original_terminale(pfad, **kwargs)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "terminale_im", terminale)
    rc, text = werk_lauf5329(w, capsys)
    assert rc == 1, text
    assert w.werk.exists() and w.target.exists()
    assert w.labels == {"laeuft"}, text
    assert "Orca verweigert rm" not in text and not handgriffe
    assert not any(e[:3] == ("orca", "worktree", "rm") for e in w.effects)
    assert {"terminal": "Lebendes Terminal", "status": "Werkstueck ungesichert",
            "remove": "git remove verweigert"}[fehler] in text, text


class RWelt(Welt):
    """`Welt` plus: Marke `laeuft`, Stand-Notiz, gh-Labels und ein Gesamt-Verlauf aller Aufrufe."""

    def __init__(self, tmp_path, monkeypatch, *, gepusht=False, marke=True, notiz=True):
        self.verlauf = []
        super().__init__(tmp_path, monkeypatch, gepusht=gepusht)
        self.labels = {"laeuft"} if marke else set()
        self.marke_haftet = False          # `--remove-label` wirkt nicht (Gegenlesung zeigt die Marke)
        self.labels_roh = None             # schemawidrige Label-Antwort (z. B. {}), sonst Liste
        self.pausen = 0                    # E12: Aufrufe von `pause()` (kein echtes Schlafen)
        self.bei_pause = None              # E12: Hook(pausen) fuer Strg+C-Faelle
        if notiz:
            self.stand_notiz(time.time() + 86400)

    def stand_notiz(self, epoche, kopf="## Stand"):
        self.kommentare.append({"body": f"{kopf}\nalles committet", "createdAt": iso(epoche),
                                "url": f"https://example.invalid/stand{len(self.kommentare)}"})

    def vermerk(self, paar=None):
        self.kommentare.append({"body": f"<!-- ks-ruht #{NR} {paar or f'{ZWEIG}@{self.kopf}'} -->\nRuhen",
                                "createdAt": iso(time.time() + 86400), "url": "https://example.invalid/vermerk"})

    def grundkopie_pfad(self, projekt):
        # V7 (#5280, Runde 2, cr-5): ein ordnerloses Ticket erkennt seinen Weg jetzt wie `ende`/`auf` ueber `weg_erkennen()`; das
        # Papier-Repo ist dort lesbar (in Produktion immer), hier der Temp-Klon `haupt`. Ein ks-bau-Klon bleibt nicht vorhanden.
        return self.haupt if projekt == "kalter-stern" else super().grundkopie_pfad(projekt)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.verlauf.append(("git", *args))
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        self.verlauf.append(("orca", *args))
        return super().orca(*args)

    def sitzungen_im(self, ordner, selektor=(), **kwargs):
        self.verlauf.append(("sitzungen", str(ordner)))
        return super().sitzungen_im(ordner, selektor, **kwargs)

    def terminale_im(self, ordner, **kwargs):
        self.verlauf.append(("terminale", str(ordner)))
        return super().terminale_im(ordner, **kwargs)

    def pause(self):
        self.verlauf.append(("pause",))
        self.pausen += 1
        if self.bei_pause is not None:
            self.bei_pause(self.pausen)

    def marke_setzen(self, nr):
        self.gh("issue", "edit", nr, "--add-label", "laeuft")
        return ""

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        self.verlauf.append(("gh", *args))
        self.calls.append(("gh", *args))
        if args[:2] == ("issue", "view"):
            feld = args[args.index("--json") + 1]
            antwort = {}
            if "state" in feld:
                antwort["state"] = self.state
            if "labels" in feld:
                antwort["labels"] = ([{"name": n} for n in sorted(self.labels)]
                                     if self.labels_roh is None else self.labels_roh)
            if "comments" in feld:
                antwort["comments"] = list(self.kommentare)
            return json.dumps(antwort)
        if self.gh_fehler:
            raise ot.Abbruch("gh kaputt")
        self.effects.append(("gh", *args))
        if args[:2] == ("issue", "comment"):
            self.kommentare.append({"body": args[args.index("--body") + 1], "createdAt": iso(time.time()),
                                    "url": f"https://example.invalid/c{len(self.kommentare)}"})
        if args[:2] == ("issue", "edit"):
            if "--remove-label" in args and not self.marke_haftet:
                self.labels.discard(args[args.index("--remove-label") + 1])
            if "--add-label" in args:
                self.labels.add(args[args.index("--add-label") + 1])
        if args[:2] == ("issue", "close"):
            self.state = "CLOSED"
        return ""

    # ---- Ablesen ----
    def wirkungen(self, push=True):
        """Schreibende gh-/orca-Aufrufe, Pushes (`push=False`: ohne, wenn der Push selbst scheitert) und
        `branch -D`, die ein Abbruch vor der Wirkung NICHT haben darf."""
        return ([e for e in self.effects if e[0] in ("gh", "orca")] + (self.git_aufrufe("push") if push else [])
                + [a for a in self.git_log if a[:2] == ("branch", "-D")])

    def pos(self, *teil, ab=0):
        return next(i for i, e in enumerate(self.verlauf) if i >= ab and e[:len(teil)] == teil)

    def hat(self, *teil):
        return any(e[:len(teil)] == teil for e in self.verlauf)

    def remote_zweige(self):
        return _git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads/").split()


def ruhen_lauf(welt, capsys, wort=RUHE_WORT, nr=NR):
    try:
        rc = ot.main(["ruhen", "--ticket", nr, "--hans-wort", wort], naht=welt)
    except SystemExit as exc:
        rc = exc.code
    erfasst = capsys.readouterr()
    return rc, erfasst.out + erfasst.err


def welt_neu(tmp_path, monkeypatch, name="w", **kw):
    return RWelt(tmp_path / name, monkeypatch, **kw)


def test_T_E2_26_schlusspruefung_nach_raeumen_nur_warnung(w, monkeypatch, capsys):
    """T-E2-23 prueft erneute Setzung; hier faellt nur die letzte Lesung aus."""
    original = w.gh
    def gh(*args):
        if args[:2] == ("issue", "view") and args[-1] == "labels" and not w.target.exists():
            raise ot.Abbruch("letzte Lesung offline")
        return original(*args)
    monkeypatch.setattr(w, "gh", gh)
    board = []
    monkeypatch.setattr(w, "board", lambda: board.append(True))
    rc, text = ruhen_lauf(w, capsys)
    assert rc == 0 and not w.target.exists()
    assert board
    assert "WARNUNG" in text and "Marken-Pruefung" in text
    assert "nichts geraeumt" not in text and "nichts geräumt" not in text


@pytest.mark.parametrize("fehler", ["edit", "gegenlesung"])
def test_T_E2_28_schlussabnahme_fehler_meldet_raeumerfolg(w, monkeypatch, capsys, fehler):
    """T-E2-26 faengt Ausfall der ersten Schluss-Lesung, nicht Edit/Gegenlesung danach."""
    original, schluss_edits, board = w.gh, [], []

    def gh(*args):
        if not w.target.exists():
            if args[:2] == ("issue", "view") and args[-1] == "labels" and not schluss_edits:
                w.labels.add("laeuft")  # fremde Setzung nach W2, nur Schluss-Abnahme betroffen.
            if args[:2] == ("issue", "edit") and "--remove-label" in args:
                schluss_edits.append(args)
                if fehler == "edit":
                    raise ot.Abbruch("Schluss-Edit offline")
            if (fehler == "gegenlesung" and schluss_edits
                    and args[:2] == ("issue", "view") and args[-1] == "labels"):
                raise ot.Abbruch("Schluss-Gegenlesung offline")
        return original(*args)

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "board", lambda: board.append(True))
    rc, text = ruhen_lauf(w, capsys)
    assert rc == 0 and not w.target.exists()
    assert schluss_edits and board
    assert "WARNUNG" in text and "Raeumen erfolgreich" in text
    assert ("Schluss-Edit offline" if fehler == "edit" else "Schluss-Gegenlesung offline") in text
    assert "nichts geräumt" not in text and "nichts geraeumt" not in text


@pytest.mark.parametrize("fehler, erwartet", [
    ("edit", "Marke laeuft noch am Ticket"),
    ("haftet", "Marke laeuft noch am Ticket"),
    ("erstlesung", "Marke laeuft ungeklärt"),
    ("gegenlesung", "Marke laeuft ungeklärt"),
    ("keiner", "Marke laeuft ab"),
])
def test_T_E2_29_schlusszeile_folgt_markenstand(w, monkeypatch, capsys, fehler, erwartet):
    """T-E2-28 prueft Warnung/Raeumerfolg, nicht die falsche Erfolgsbehauptung in der Ergebniszeile."""
    original, edits = w.gh, []

    def gh(*args):
        if not w.target.exists():
            if args[:2] == ("issue", "view") and args[-1] == "labels":
                if not edits:
                    w.labels.add("laeuft")  # Fremde Sitzung setzt zwischen W2 und Raeumen erneut.
                if fehler == "erstlesung" or (fehler == "gegenlesung" and edits):
                    raise ot.Abbruch("Schluss-Lesung offline")
            if args[:2] == ("issue", "edit") and "--remove-label" in args:
                edits.append(args)
                if fehler == "edit":
                    raise ot.Abbruch("Schluss-Edit offline")
                w.marke_haftet = fehler == "haftet"
        return original(*args)

    monkeypatch.setattr(w, "gh", gh)
    board = []
    monkeypatch.setattr(w, "board", lambda: board.append(True))
    rc, text = ruhen_lauf(w, capsys)
    assert rc == 0 and not w.target.exists() and board
    zeile = next(z for z in text.splitlines() if "ruht · Ticket offen" in z)
    assert erwartet in zeile
    assert ("WARNUNG" in text) == (fehler != "keiner")
    if fehler != "keiner":
        assert "Marke laeuft ab" not in zeile
    assert ("laeuft" in w.labels) == (fehler in {"edit", "haftet", "erstlesung"})


@pytest.fixture
def w(tmp_path, monkeypatch):
    return welt_neu(tmp_path, monkeypatch)


def handgriffe_abfangen(monkeypatch):
    """Faengt den `halte_tafel.py handgriff`-Aufruf ab (Liste der Aufrufe), alles andere laeuft echt."""
    liste = []

    def abfangen(argv, *a, **k):
        if any("halte_tafel" in str(x) for x in argv):
            liste.append([str(x) for x in argv])
            return subprocess.CompletedProcess(argv, 0, "", "")
        flags = flags_verborgen(k.pop("creationflags", 0))
        k.setdefault("check", False)
        return run_echt(argv, *a, **k, creationflags=flags)  # noqa: PLW1510 - check steht per setdefault in k

    monkeypatch.setattr(subprocess, "run", abfangen)
    return liste


@pytest.fixture
def handgriffe(monkeypatch):
    return handgriffe_abfangen(monkeypatch)


def sitzung(zustand):
    return [{"orcaSessionId": "s1", "state": zustand}]


def commit_mit_zeit(welt, epoche, monkeypatch):
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{int(epoche)} +0000")
    _git(welt.target, "commit", "--allow-empty", "-qm", "spaeter")
    monkeypatch.delenv("GIT_COMMITTER_DATE")


@pytest.mark.parametrize("host_aus", [False, True])
@pytest.mark.parametrize("ordnerlos", [False, True])
def test_T_E2_8_T_E2_23_w7_nachzug_nach_fremder_setzung(w, monkeypatch, capsys, host_aus, ordnerlos):
    """W-FD-4: echter ruhen-Ablauf, fremde Setzung zwischen W2 und W5, echter Naht.board.

    Faengt: eigene Nachlesung nach Raeum-Erfolg auch ohne Fremd-Rechner-Vollsicht, beide Raeumwege.
    Keine echte Parallelitaet. Naechster Bestandstest test_t01 prueft W2/W5, nicht die erneute Setzung.
    """
    from contextlib import nullcontext
    if ordnerlos:
        # V7: W7 prueft Nachlesung, nicht Weg-Erkennung; Alt-Befund wie T17 vorgeben.
        monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
        w.ordner_von_hand_loeschen()
        w.entry = True
    gh, orca = w.gh, w.orca
    board_aktiv = [False]
    listen = []

    def gh_mit_liste(*args):
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": int(NR), "labels": [{"name": n} for n in w.labels]}])
        return gh(*args)

    def orca_mit_wettlauf(*args, zeit=None):
        if args[:2] == ("worktree", "rm"):
            # Ein fremder Nachzug setzt nach W2, bevor W5 den Ordner entfernt.
            w.labels.add("laeuft")
        if board_aktiv[0] and args[:2] == ("worktree", "list"):
            listen.append(args)
            if "--environment" in args:
                if host_aus:
                    raise ot.OrcaAusfall("mini offline")
                return {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
            daten = orca(*args)
            daten["hostScope"].update(omittedHostIds=["mini"], omittedHostSelectors=[
                {"hostId": "mini", "selector": "--environment hans-mini"}])
            return daten
        return orca(*args)

    def board():
        board_aktiv[0] = True
        return ot.Naht.board(w)

    monkeypatch.setattr(w, "gh", gh_mit_liste)
    monkeypatch.setattr(w, "orca", orca_mit_wettlauf)
    monkeypatch.setattr(w, "board", board)
    monkeypatch.setattr(w, "gebunden", lambda *a: nullcontext(), raising=False)
    monkeypatch.setattr(w.legacy, "_board_abgleich", lambda: None, raising=False)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert not w.target.exists()
    # Runde 2 T-E2-23: eigener Raeum-Erfolg berechtigt wie W2 auch ohne Fremd-Rechner-Vollsicht.
    # Der Nachzug selbst behaelt seine unveraenderte Fremd-Rechner-Regel.
    assert "laeuft" not in w.labels
    assert sum(len(a) == 2 for a in listen) == 1
    assert "erneut abgenommen" in out
    rm = w.pos("orca", "worktree", "rm")
    ab = w.pos("gh", "issue", "edit", NR, "--remove-label", "laeuft", ab=rm)
    assert rm < ab
    assert w.verlauf[ab - 1] == ("gh", "issue", "view", NR, "--json", "labels")


# ---------------------------------------------------------------------------------------------- E2: Ordner-Weg
def test_t01(w, capsys):
    """Voller Lauf: Reihenfolge fetch -> Vorpruefung -> Sauberkeit -> Frische -> Sicherung -> Vermerk ->
    Marke ab -> Gegenlesung -> Sitzungslesung -> rm (ohne Gewalt) -> branch -D nach frischem ls-remote."""
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    fetch, vorpruefung = w.pos("git", "fetch", "origin"), w.pos("orca", "agent", "list")
    sauber, frische = w.pos("git", "status"), w.pos("git", "log")
    push, vermerk = w.pos("git", "push"), w.pos("gh", "issue", "comment")
    marke = w.pos("gh", "issue", "edit")
    gegenlesung = w.pos("gh", "issue", "view", NR, "--json", "labels")
    sitzungslesung = w.pos("sitzungen", ab=gegenlesung)
    rm = w.pos("orca", "worktree", "rm")
    frisch = w.pos("git", "ls-remote", ab=rm)
    loeschen = w.pos("git", "branch", "-D", ab=rm)
    assert (fetch < vorpruefung < sauber < frische < push < vermerk < marke < gegenlesung
            < sitzungslesung < rm < frisch < loeschen)
    assert not w.hat("gh", "issue", "close"), "ruhen schliesst nie"
    rm_aufruf = w.verlauf[rm]
    assert "--force" not in rm_aufruf and "--delete-branch" not in rm_aufruf, rm_aufruf
    assert w.state == "OPEN" and "ruht · Ticket offen" in out, out


def test_t02(w, capsys):
    """Ohne --hans-wort, leeres Wort, --ticket 0 -> Exit 2, null Aufrufe."""
    for argv in (["ruhen", "--ticket", NR], ["ruhen", "--ticket", NR, "--hans-wort", "  "],
                 ["ruhen", "--ticket", "0", "--hans-wort", "ruhen"]):
        with pytest.raises(SystemExit) as exc:
            ot.main(argv, naht=w)
        assert exc.value.code == 2, argv
    capsys.readouterr()
    assert w.verlauf == []


def test_t03(w, capsys):
    """Rolle `ticket` -> nur Chef oder Mini, null Aufrufe an Git/gh/Orca."""
    (w.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "nur Manager oder Planer" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()   # Wirkungsaufrufe, nicht Lesungen


def test_t04(w, capsys):
    """Ticket CLOSED -> Abbruch, null Wirkungsaufrufe."""
    w.state = "CLOSED"
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Ticket zu; ruhen nur für offene Tickets" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t05(w, capsys):
    """Keine Stand-Notiz: nur ein Kommentar OHNE Stand-Kopf in der ersten Zeile (auch wenn `## Stand` spaeter
    im Kommentar oder im Ticket-Text steht) -> Abbruch, nichts geaendert."""
    w.kommentare.clear()
    w.kommentare.append({"body": "Notiz\n## Stand\nvorn fehlt der Kopf", "createdAt": iso(time.time() + 99),
                         "url": "https://example.invalid/x"})
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "keine Stand-Notiz am Ticket" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"}


def test_t06(tmp_path, monkeypatch, capsys):
    """Stand-Notiz aelter als ein Commit des Zweigs -> `älter als 1 Commits`; Notiz juenger -> weiter."""
    jetzt = time.time()
    alt = welt_neu(tmp_path, monkeypatch, "alt", notiz=False)
    alt.stand_notiz(jetzt + 3600)
    commit_mit_zeit(alt, jetzt + 7200, monkeypatch)
    rc, out = ruhen_lauf(alt, capsys)
    assert rc == 1 and "älter als 1 Commits" in out, out
    assert alt.wirkungen() == [] and alt.target.exists()
    neu = welt_neu(tmp_path, monkeypatch, "neu", notiz=False)
    neu.stand_notiz(jetzt + 10800)
    commit_mit_zeit(neu, jetzt + 7200, monkeypatch)
    rc, out = ruhen_lauf(neu, capsys)
    assert rc == 0, out


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
def test_t07(w, capsys, zustand):
    """(Fassung 5, Wartevertrag) Sitzung wartet auf eine Person (`blocked`/`waiting`) bei der Vorpruefung ->
    KindArbeitet, null Schreibaufrufe, kein Warten. `working` wartet statt abzubrechen (Fall von T38).
    Abweichung zum Stand vor E12: der Parameter `working` ist raus, seine positive Erwartung steht in T38."""
    w.sitzungen[ot.norm(w.target)] = sitzung(zustand)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists() and w.pausen == 0


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
def test_t08(tmp_path, monkeypatch, capsys, zustand):
    """(Fassung 5, Wartevertrag) Sitzung geht zwischen Marke-ab und rm in `blocked`/`waiting` -> Marke wieder
    gesetzt, kein rm, Exit 1. Lesungen: P2a, P6 ruhig, W3 Person. `working` an dieser Stelle: T41."""
    w = welt_neu(tmp_path, monkeypatch, "person")
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], sitzung(zustand)]
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke wieder gesetzt" in out, out
    assert ("gh", "issue", "edit", NR, "--add-label", "laeuft") in w.effects
    assert w.labels == {"laeuft"} and w.pausen == 0
    assert not w.hat("orca", "worktree", "rm") and w.target.exists()

def test_t08_kopfbindung(w, capsys, monkeypatch):
    # Runde 1, Befund 2: Kopfbindung W4 auch bei SAUBEREM Ordner. Gefangener Fehler: ein Commit nach der
    # Sicherung (Sitzung bei W3 untaetig) wird nicht gegen den gesicherten Kopf geprueft -> Ordner geraeumt.
    b = welt_neu(w.target.parent.parent, monkeypatch, "kopf")
    echt = b.terminale_im

    def terminale_mit_commit(ordner, **kwargs):
        _git(b.target, "commit", "--allow-empty", "-qm", "nach-sicherung")
        return echt(ordner)
    b.terminale_im = terminale_mit_commit
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "HEAD seit der Sicherung bewegt" in out, out
    assert not b.hat("orca", "worktree", "rm") and b.target.exists()


def test_t09(tmp_path, monkeypatch, capsys, handgriffe):
    """`?? entwurf.md` -> Abbruch vor jedem Schreibaufruf, keine Handgriff-Zeile; unbekannte ignorierte Datei
    `plan/_runtime/x.json` -> Abbruch plus Handgriff-Zeile."""
    a = welt_neu(tmp_path, monkeypatch, "a")
    (a.target / "entwurf.md").write_text("offen\n", encoding="utf-8")
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 1 and "entwurf.md" in out and "erst einchecken und wiederholen" in out, out
    assert a.wirkungen() == [] and handgriffe == []
    b = welt_neu(tmp_path, monkeypatch, "b")
    with (b.haupt / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.write("plan/_runtime/\n")
    (b.target / "plan" / "_runtime").mkdir(parents=True)
    (b.target / "plan" / "_runtime" / "x.json").write_text("{}", encoding="utf-8")
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "x.json" in out, out
    assert b.wirkungen() == [] and (b.target / "plan" / "_runtime" / "x.json").exists()
    assert len(handgriffe) == 1 and "Löschen von" in " ".join(handgriffe[0])
    assert "Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig" in " ".join(handgriffe[0])
    assert handgriffe[0][-2:] == ["--fester-halt", "loeschung"]


def test_t10(w, capsys):
    """Push scheitert -> Sicherung nicht belegt; kein Kommentar, keine Marken-Aenderung, kein rm."""
    w.push_fehler = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Sicherung nicht belegt" in out, out
    assert w.wirkungen(push=False) == [] and w.labels == {"laeuft"} and w.target.exists()
    assert w.remote_kopf() is None
    assert not w.hat("gh", "issue", "comment") and not w.hat("gh", "issue", "edit")


def test_t11(w, capsys, monkeypatch):
    """Marke-Abnahme scheitert (Gegenlesung zeigt `laeuft`) -> Abbruch, kein rm."""
    w.marke_haftet = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke nicht abgenommen" in out, out
    assert not w.hat("orca", "worktree", "rm") and w.target.exists()
    # Runde 2: schemawidrige Gegenlesung (`labels` ist kein Array) gilt NICHT als belegte Abwesenheit.
    s = welt_neu(w.target.parent.parent, monkeypatch, "schema")
    orig = s.gh

    def gh(*args):
        if args[:2] == ("issue", "edit") and "--remove-label" in args:
            s.labels_roh = {}                 # ab jetzt liefert die Gegenlesung ein Objekt statt einer Liste
        return orig(*args)
    s.gh = gh
    rc, out = ruhen_lauf(s, capsys)
    assert rc == 1 and "Marke nicht abgenommen" in out and "unlesbar" in out, out
    assert not s.hat("orca", "worktree", "rm") and s.target.exists()


def test_t12(tmp_path, monkeypatch, capsys):
    """Marke fehlt schon (Altbestand) -> kein `issue edit`, Lauf geht weiter."""
    w = welt_neu(tmp_path, monkeypatch, marke=False)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert not w.hat("gh", "issue", "edit")
    assert not w.target.exists()


def test_t13(w, capsys, monkeypatch):
    """#5329 E3: unreadable workpiece discovery stops before any effect.
    V7: clean workpieces are now allowed; retain the no-unverified-removal assertion.
    """
    def unlesbar(*args, **kwargs):
        raise ot.Abbruch("Werkstueck nicht lesbar")
    monkeypatch.setattr(ot, "werkstuecke_finden", unlesbar)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Werkstueck nicht lesbar" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t14(w, capsys):
    """Orca-Eintrag fehlt bei vorhandenem Ordner -> Abbruch, nichts geaendert."""
    w.entry = False
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Orca-Eintrag fehlt" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t15(w, capsys):
    """Echtes Git: Zweig nur lokal -> Push, Remote-Kopf gleich lokal, danach lokaler Zweig weg."""
    assert w.remote_kopf() is None
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.remote_kopf() == w.kopf
    assert w.lokale_zweige() == "" and not w.target.exists()
    assert len(w.git_aufrufe("push")) == 1


def test_t16(w, capsys):
    """Plan-Widerspruch T16 <-> T31 (Fassung 3): `origin weiter als lokal` ist seit P9a KEIN Abbruch mehr
    (T31). Was bleibt: ein origin-Kopf, der vom lokalen abweicht (kein Vorfahr), bricht ab, nichts wird
    gepusht, nichts geraeumt. Gefangener Fehler: Vorfahr-Gleichheit nicht verlangen."""
    _git(w.target, "checkout", "-qb", "anders", "origin/main")
    _git(w.target, "commit", "--allow-empty", "-qm", "anders")
    _git(w.target, "push", "-q", "origin", f"anders:refs/heads/{ZWEIG}")
    _git(w.target, "checkout", "-q", ZWEIG)
    fremd = w.remote_kopf()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Sicherung nicht belegt" in out and "weicht ab" in out, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == fremd
    assert w.wirkungen() == [] and w.target.exists()


# ---------------------------------------------------------------------------------------------- E3: ordnerlos
def test_t17(w, capsys, monkeypatch):
    """Ordnerlos, lokaler Zweig, Ticket OPEN, Notiz da -> Sicherung, Vermerk, Marke ab, Zweig weg, Ticket offen."""
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): ein ordnerloses Ticket ohne jeden Weg-Beleg bricht jetzt laut ab;
    # dieser Test prueft den Alt-Weg des Parkens, nicht die Weg-Erkennung: Befund `alt` vorgegeben.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w.ordner_von_hand_loeschen()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.remote_kopf() == w.kopf and len(w.git_aufrufe("push")) == 1
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]) == 1
    assert w.labels == set() and w.lokale_zweige() == "" and w.state == "OPEN"
    assert not w.hat("gh", "issue", "close")
    # Runde 1, Befund 1: arbeitende Sitzung am Resteintrag -> Abbruch VOR Push, Vermerk und Marken-Aenderung.
    b = welt_neu(w.target.parent.parent, monkeypatch, "arbeit")
    b.ordner_von_hand_loeschen()
    b.entry = True                          # Orca listet den Resteintrag noch
    b.sitzungen[ot.norm(b.target)] = sitzung("blocked")     # E12: `working` wartet (T38/T41), `blocked` bricht ab
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out, out
    assert b.wirkungen() == [] and b.labels == {"laeuft"} and b.remote_kopf() is None


def test_t18(tmp_path, monkeypatch, capsys):
    """Fortsetzung: Vermerk da, Marke ab, Ordner weg, lokaler Zweig da -> kein zweiter Kommentar, frische
    Pruefung, `branch -D`, Zusatz `Fortsetzung`."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True, marke=False)
    w.vermerk()
    w.ordner_von_hand_loeschen()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "Fortsetzung" in out, out
    assert not w.hat("gh", "issue", "comment"), "kein zweiter Vermerk"
    assert w.hat("git", "ls-remote") and w.hat("git", "branch", "-D", ZWEIG)
    assert w.lokale_zweige() == ""


def test_t19(w, capsys):
    """Nichts mehr da -> Exit 0 `ruht schon`, null Schreibaufrufe."""
    assert ruhen_lauf(w, capsys)[0] == 0
    vorher = len(w.effects)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and f"#{NR}: ruht schon" in out, out
    assert len(w.effects) == vorher and len(w.git_aufrufe("push")) == 1
    # Runde 2: Remote-Zweig inzwischen gelandet und auf origin entfernt -> weiter `ruht schon`, kein zweiter Vermerk.
    _git(w.remote, "branch", "-D", ZWEIG)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and f"#{NR}: ruht schon" in out, out
    assert len(w.effects) == vorher


@pytest.mark.parametrize("meldung", ["Orca verweigert rm", "   ", "--Orca verweigert rm"])
def test_t20(tmp_path, monkeypatch, capsys, handgriffe, meldung):
    """Nur Orca-Eintrag ohne Ordner -> Nachweis erfuellt -> rm ohne Gewalt, Gegenlesung; Orca verweigert ->
    Handgriff-Zeile, Exit 1."""
    def nur_eintrag(name):
        s = welt_neu(tmp_path, monkeypatch, name, gepusht=True, marke=False)
        s.vermerk()
        s.ordner_von_hand_loeschen()
        _git(s.haupt, "branch", "-D", ZWEIG)
        s.entry = True                      # Orca listet den Eintrag noch (Pfad existiert nicht)
        return s
    ok = nur_eintrag("ok")
    rc, out = ruhen_lauf(ok, capsys)
    assert rc == 0, out
    rm = [e for e in ok.effects if e[0] == "orca"]
    assert len(rm) == 1 and "--force" not in rm[0] and "--delete-branch" not in rm[0] and ok.entry is False
    nein = nur_eintrag("nein")
    echt = nein.orca

    def verweigern(*args):
        if args[:2] == ("worktree", "rm"):
            raise ot.Abbruch(meldung)
        return echt(*args)

    monkeypatch.setattr(nein, "orca", verweigern)
    rc, out = ruhen_lauf(nein, capsys)
    assert rc == 1 and "Orca verweigert rm" in out, out
    assert len(handgriffe) == 1 and "orca worktree rm --worktree id:" in " ".join(handgriffe[0])
    args = handgriffe[0]
    assert "Arbeitsordner-Eintrag id:" in args[args.index("--handgriff") + 1]
    assert any(arg.startswith("--versuch=orca worktree rm --worktree id:") for arg in args)
    assert "--fehler=" + (meldung.strip() or "Abbruch") in args
    assert nein.entry is True


def test_t21(tmp_path, monkeypatch, capsys):
    """Registriert, Pfad fehlt -> `git worktree remove --force <pfad>` nur fuer diesen Pfad, nie `prune`."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True)
    import shutil
    shutil.rmtree(w.target)                 # Ordner von Hand weg, Git fuehrt ihn noch (prunable)
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): ohne Weg-Beleg bricht das ordnerlose `ruhen` jetzt laut ab;
    # dieser Teil prueft das Austragen des Alt-Weg-Ordners, nicht die Weg-Erkennung: Befund `alt` vorgegeben (nur fuer diesen Lauf).
    echter_weg = ot.weg_erkennen
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    rc, out = ruhen_lauf(w, capsys)
    monkeypatch.setattr(ot, "weg_erkennen", echter_weg)
    assert rc == 0, out
    entfernen = [a for a in w.git_log if a[:2] == ("worktree", "remove")]
    assert entfernen == [("worktree", "remove", "--force", str(w.target))], entfernen
    assert not [a for a in w.git_log if a[:2] == ("worktree", "prune")]
    assert w.labels == set() and w.entry is False
    # Runde 2 (P2): ks-bau-Eintrag mit fehlendem Pfad -> Abbruch VOR jeder Wirkung (kein Vermerk, keine Marken-Aenderung).
    import dataclasses
    k = welt_neu(tmp_path, monkeypatch, "ksbau")
    shutil.rmtree(k.target)                 # Git fuehrt den Eintrag noch (prunable)
    echt = ot.worktrees
    # V7 (#5280, Runde 2, cr-7): `worktrees()` nimmt jetzt `nr=` (Weg-Erkennung bei unlesbarem Klon); der Fake reicht es durch.
    monkeypatch.setattr(ot, "worktrees", lambda naht, **kw: [dataclasses.replace(z, repo="r") for z in echt(naht, **kw)])
    rc, out = ruhen_lauf(k, capsys)
    # V7 (B'7.3b (e), #5280): die Sperre "kommt mit B'5" entfaellt; der ks-bau-Weg bricht hier vor jeder Wirkung an
    # der fehlenden Papier-/Klon-Grundkopie dieser Test-Welt ab (Grund geaendert, Aussage "nichts geaendert" gleich).
    assert rc == 1 and "nichts geändert" in out, out
    assert k.wirkungen() == [] and k.labels == {"laeuft"}


def test_t22(tmp_path, monkeypatch, capsys):
    """Nur Remote-Zweig, kein lokaler -> Form `Remote-Zweig existiert`, kein Push."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True)
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): wie in test_t17: Befund `alt` vorgegeben, die Weg-Erkennung ist hier nicht der Gegenstand.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w.ordner_von_hand_loeschen()
    _git(w.haupt, "branch", "-D", ZWEIG)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == w.kopf
    assert f"{ZWEIG}@{w.kopf[:12]}" in out
    assert any(k["body"].startswith(f"<!-- ks-ruht #{NR} {ZWEIG}@{w.kopf} -->") for k in w.kommentare)


# ---------------------------------------------------------------------------------------------- E4: `auf`
class _AufZweig(FakeAuf):
    """`FakeAuf` plus `git branch <name> <sha>` und die Lesung dazu."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.angelegte_zweige = {}          # (Repo, Name) -> Kopf

    def git(self, *args, **kwargs):
        repo = Path(kwargs.get("cwd", ot.ROOT))
        if args[0] == "branch" and len(args) == 3 and not args[1].startswith("-"):
            self.calls.append(("git", *args))
            self.angelegte_zweige[(repo, args[1])] = args[2]
            return SimpleNamespace(stdout="", returncode=0)
        if args[:3] == ("rev-parse", "--verify", "--quiet"):
            sha = self.angelegte_zweige.get((repo, args[3].removeprefix("refs/heads/")), "")
            return SimpleNamespace(stdout=sha, returncode=0 if sha else 1)
        return super().git(*args, **kwargs)


def auf_welt(tmp_path, monkeypatch):
    tmp_path.mkdir(parents=True, exist_ok=True)
    w = _AufZweig(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "alt")   # V7 (B′7.3 (c)): Alt-Weg ausdruecklich; die Vorgabe ist jetzt `ks-bau`
    return w


def creates(w):
    return [c for c in w.log if c[:3] == ("orca", "worktree", "create")]


def gestartet(w):
    return any(c[:3] == ("orca", "agent", "launch") for c in w.log) or any(c[0] == "marke" for c in w.log)


GESICHERT = "ticket/2700-x"
SHA = "d" * 40


def test_t23(tmp_path, monkeypatch):
    """`auf <nr>` ohne Ordner, genau ein origin/ticket/<nr>-x -> create mit --branch und --base-branch auf diesen Zweig."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA}
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = creates(w)
    assert create[create.index("--branch") + 1] == GESICHERT
    assert create[create.index("--base-branch") + 1] == "origin/" + GESICHERT
    assert any(c[:3] == ("orca", "agent", "launch") for c in w.log) and ("marke", "2700") in w.log
    # Runde 2: Worker (`--ohne-start`) nimmt denselben gesicherten Zweig als Basis (E4 (a)-(c) gelten auch dort).
    v = auf_welt(tmp_path / "worker", monkeypatch)
    v.remote_zweige = {GESICHERT: SHA}
    ot.main(["auf", "2700", "--starter", "orca_session_id:x", "--ohne-start"], naht=v)
    (create,) = creates(v)
    assert create[create.index("--branch") + 1] == GESICHERT
    assert create[create.index("--base-branch") + 1] == "origin/" + GESICHERT


def test_t24(tmp_path, monkeypatch, capsys):
    """Kopf oder Zweig-Name im neuen Ordner weicht ab (Suffix) -> Abbruch vor sitzung_starten, keine Marke, kein Launch."""
    for abweichung in ({"ist_zweig": GESICHERT + "-2"}, {"ist_kopf": "f" * 40}):
        w = auf_welt(tmp_path / ("w" + next(iter(abweichung))), monkeypatch)
        w.remote_zweige = {GESICHERT: SHA}
        for k, v in abweichung.items():
            setattr(w, k, v)
        assert ot.main(["auf", "2700"], naht=w) == 1
        assert "Zweig oder Kopf weicht ab" in capsys.readouterr().err
        assert not gestartet(w) and len(creates(w)) == 1


def test_t24b(tmp_path, monkeypatch, capsys):
    """T24, danach identischer Aufruf: der stehengebliebene Ordner (Zweig -2, Ruhe-Vermerk, ein Remote-Zweig)
    laeuft in den Vorhanden-Zweig -> Abbruch `weicht vom gesicherten Zweig ab`, kein Start; ebenso Zweig-Name
    gleich, Kopf enthaelt den Remote-Kopf nicht."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA}
    w.ist_zweig = GESICHERT + "-2"
    assert ot.main(["auf", "2700"], naht=w) == 1
    capsys.readouterr()
    w.ruhe_vermerk = True
    w.ist_zweig = None
    w.ziele = [(pfad, GESICHERT + "-2") for pfad, _ in w.ziele]      # der Ordner traegt den Suffix-Zweig
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "weicht vom gesicherten Zweig ab" in err and "ruhen --ticket 2700" in err, err
    assert not gestartet(w) and len(creates(w)) == 1
    # Zweig-Name gleich, aber der Kopf enthaelt den Remote-Kopf nicht (z. B. Kopf aus origin/main)
    w2 = auf_welt(tmp_path / "zwei", monkeypatch)
    w2.ruhe_vermerk = True
    w2.remote_zweige = {GESICHERT: SHA}
    ordner = w2.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w2.ziele = [(ordner, GESICHERT)]
    w2.ordner_enthaelt_remote = 1
    assert ot.main(["auf", "2700"], naht=w2) == 1
    assert "weicht vom gesicherten Zweig ab" in capsys.readouterr().err
    assert not gestartet(w2) and creates(w2) == []


def test_t24c(tmp_path, monkeypatch):
    """Regression (d): vorhandener Ordner mit Ruhe-Vermerk, Zweig gleich, Kopf VOR dem Remote-Kopf -> Start wie
    heute (Vergleich gegen den Remote-Kopf, nicht gegen die SHA im Vermerk); ohne Vermerk kein ls-remote."""
    w = auf_welt(tmp_path, monkeypatch)
    w.ruhe_vermerk = True
    w.remote_zweige = {GESICHERT: SHA}
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.ziele = [(ordner, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert any(c[:3] == ("orca", "agent", "launch") for c in w.log) and creates(w) == []
    ohne = auf_welt(tmp_path / "ohne", monkeypatch)
    ohne.remote_zweige = {GESICHERT: SHA}
    o2 = ohne.basis_dir / "2700"
    o2.mkdir(parents=True)
    ohne.ziele = [(o2, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=ohne) == 0
    assert not any(c[:3] == ("git", "ls-remote", "--heads") for c in ohne.calls)


def test_t25(tmp_path, monkeypatch, capsys):
    """Zwei Remote-Zweige -> Abbruch, kein create."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA, "ticket/2700-y": "e" * 40}
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "mehrere gesicherte Zweige" in capsys.readouterr().err
    assert creates(w) == []


def test_t26(tmp_path, monkeypatch, capsys):
    """Lokaler Ticket-Zweig ohne Ordner -> Abbruch mit Verweis auf `ruhen`, kein create."""
    w = auf_welt(tmp_path, monkeypatch)
    w.lokale_ticket_zweige = ["ticket/2700-lokal"]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "ruhen --ticket 2700" in err and "nichts angelegt" in err, err
    assert creates(w) == []


def test_t27(tmp_path, monkeypatch):
    """Regression: kein Remote-Zweig -> `auf` wie heute (kurzname, origin/main); vorhandener Ordner -> unveraendert."""
    w = auf_welt(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = creates(w)
    assert create[create.index("--branch") + 1] == "ticket/2700-neuer-bau-test"
    assert create[create.index("--base-branch") + 1] == "origin/main"
    assert ot.main(["auf", "2700"], naht=w) == 0           # Ordner steht jetzt: unveraendert
    assert len(creates(w)) == 1
    # V7 (B′7.3b (b), Ticket #5280): der erste Lauf (ohne Ordner) fragt origin zweimal, einmal fuer die Weg-Erkennung
    # (`weg_von()`, Papier-Repo) und einmal fuer den gesicherten Zweig (`ruhe_zweig_suchen()`); der zweite Lauf
    # (Ordner steht) liest nur die Herkunft des Ordners und fragt origin nicht. Die Aussage "nur der erste Lauf sucht"
    # bleibt, die Zahl ist von 1 auf 2 gestiegen.
    assert sum(c[:4] == ("git", "ls-remote", "--heads", "origin") for c in w.calls) == 2, "nur der erste Lauf sucht"


def test_t28(tmp_path, monkeypatch):
    """Regression: `verworfen_vorpruefung()` ohne Schalter ruft das Praxis-Tor wie heute; mit `praxis=False` nicht."""
    f = Fake(tmp_path, monkeypatch)
    aufrufe = []
    monkeypatch.setattr(ot, "praxis_freigabe", lambda *a, **k: aufrufe.append(a) or (True, "Tor"))
    ziel = ot.Ziel(f.target, f.zweig)
    assert ot.verworfen_vorpruefung(f, ziel, "2118") == "Tor" and len(aufrufe) == 1
    ot.verworfen_vorpruefung(f, ziel, "2118", praxis=False)
    assert len(aufrufe) == 1


def test_t29(tmp_path, monkeypatch, capsys):
    """`auf <nr>`: Git fuehrt den Ordner noch, Pfad fehlt -> Abbruch `Git führt den Ordner ... noch` mit Verweis
    auf `ruhen`; kein create, kein `worktree remove`, kein `prune`, kein `rev-parse` im fehlenden Pfad."""
    w = auf_welt(tmp_path, monkeypatch)
    fehlt = w.basis_dir / "2700"
    w.ziele = [(fehlt, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Git führt den Ordner" in err and "ruhen --ticket 2700" in err, err
    assert creates(w) == [] and not gestartet(w)
    assert not [c for c in w.calls if c[:3] in (("git", "worktree", "remove"), ("git", "worktree", "prune"))]
    assert not any(c[0] == "git" and str(fehlt) in str(c) for c in w.calls)


# ---------------------------------------------------------------------------------------------- Nachtrag T30/T31
def test_t30(tmp_path, monkeypatch, capsys):
    """`ruhen` am von T24 abgewiesenen Ordner (Zweig `-2` auf dem gesicherten Kopf, Vermerk da, keine Marke):
    kein Push, kein zweiter Remote-Zweig, kein zweiter Vermerk, kein issue edit, rm, `branch -D` erst nach
    frischem Beleg gegen den gesicherten Zweig, Exit 0."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True, marke=False)
    zwei = ZWEIG + "-2"
    _git(w.target, "branch", "-m", ZWEIG, zwei)
    w.zweig = zwei
    w.vermerk()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.git_aufrufe("push") == []
    assert [z for z in w.remote_zweige() if z.startswith("ticket/")] == [ZWEIG]
    assert not w.hat("gh", "issue", "comment") and not w.hat("gh", "issue", "edit")
    rm = w.pos("orca", "worktree", "rm")
    assert w.pos("git", "ls-remote", ab=rm) < w.pos("git", "branch", "-D", zwei, ab=rm)
    assert _git(w.haupt, "branch", "--list", zwei) == ""
    assert not w.target.exists()


def test_t31(w, capsys):
    """Echtes Git: lokaler Ticket-Zweig ist Vorfahr des Remote-Kopfs gleichen Namens -> kein Push, kein Abbruch
    `origin ist weiter als lokal`, lokaler Zweig nach Beleg weg, Remote-Kopf unveraendert."""
    _git(w.target, "push", "-q", "origin", ZWEIG)
    _git(w.target, "commit", "--allow-empty", "-qm", "weiter")
    _git(w.target, "push", "-q", "origin", ZWEIG)
    weiter = w.remote_kopf()
    _git(w.target, "reset", "-q", "--hard", "HEAD~1")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "weiter als lokal" not in out, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == weiter
    assert w.lokale_zweige() == "" and not w.target.exists()


# ---------------------------------------------------------------------------------------------- E12 (a): Lebend-Regel
def echte_lesung(welt, eintraege):
    """Die ECHTE `Naht.terminale_im` (Lebend-Regel) gegen eine Orca-Antwort-Attrappe; der Fake der Welt liefert
    sonst fertige Listen und geht nicht durch die Regel."""
    attrappe = SimpleNamespace(orca=lambda *a: {"terminals": [dict(e) for e in eintraege]})

    def lesen(ordner, **kwargs):
        if hasattr(welt, "verlauf"):
            welt.verlauf.append(("terminale", str(ordner)))
        return ot.Naht.terminale_im(attrappe, ordner)

    welt.terminale_im = lesen


def lesen_echt(*eintraege):
    return ot.Naht.terminale_im(SimpleNamespace(orca=lambda *a: {"terminals": list(eintraege)}), "x")


def test_t32():
    """Probefall-Form (beendeter Reiter) -> leere Liste. Auf altem Stand rot: der Reiter galt als lebend."""
    assert lesen_echt(dict(BEENDET)) == []


def test_t33():
    """Regression: lebende Formen bleiben lebend, tote Form (`connected: false, orphaned: true`) bleibt tot."""
    assert len(lesen_echt(dict(LEBEND))) == 1
    assert len(lesen_echt({"handle": "a", "connected": True, "orphaned": True})) == 1     # Form 2026-12-02
    assert lesen_echt({"handle": "a", "connected": False, "orphaned": True}) == []


def test_t34():
    """Fail-closed: `exited` mit gesetztem Pty, unbekanntes `verdict`, fehlendes `connected` -> lebend."""
    assert len(lesen_echt({**BEENDET, "ptyId": "pty9"})) == 1
    assert len(lesen_echt({**BEENDET, "verdict": "stale"})) == 1
    ohne_connected = dict(BEENDET)
    del ohne_connected["connected"]
    assert len(lesen_echt(ohne_connected)) == 1
    assert len(lesen_echt({"handle": "a", "connected": False, "verdict": "exited"})) == 1   # `ptyId` fehlt: nicht belegt tot


def test_t35(w, capsys):
    """`ruhen` voller Lauf: einziges Terminal im Ordner beendet -> Exit 0, `rm` aufgerufen.
    Auf altem Stand rot: Probefall Lauf 2 `Lebendes Terminal im Ordner`."""
    echte_lesung(w, [BEENDET])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.hat("terminale", str(w.target)) and w.hat("orca", "worktree", "rm") and not w.target.exists()


def test_t36(tmp_path, monkeypatch, capsys):
    """Regression `ende --verworfen`: beendeter Reiter -> Vorpruefung besteht; lebender -> Abbruch wie heute."""
    from test_orca_ticket_4467_beispiele import verworfen
    a = Welt(tmp_path / "a", monkeypatch)
    echte_lesung(a, [BEENDET])
    rc, out = verworfen(a, capsys)
    assert rc == 0 and "Lebendes Terminal" not in out, out
    b = Welt(tmp_path / "b", monkeypatch)
    echte_lesung(b, [LEBEND])
    rc, out = verworfen(b, capsys)
    assert rc == 1 and "Lebendes Terminal im Ordner; nichts geaendert" in out, out
    assert b.effects == [] and b.target.exists()


def test_t37(w):
    """`_ordner_ohne_sitzung()` (Rest/Verknuepfung): beendeter Reiter -> kein Terminal-Grund; lebender -> 1."""
    echte_lesung(w, [BEENDET])
    assert ot._ordner_ohne_sitzung(w, w.target) is None
    echte_lesung(w, [LEBEND, BEENDET])
    assert ot._ordner_ohne_sitzung(w, w.target) == "1 lebendes Terminal im Ordner"


# ---------------------------------------------------------------------------------------------- E12 (b): Warten
def zeilen_warten(out):
    return [z for z in out.splitlines() if z.startswith("ruhen wartet:")]


def test_t38(w, capsys):
    """P2a: erst `working`, dann sechs `done` mit gleichem updatedAt -> Lauf geht weiter bis Exit 0, genau eine
    Zeile `ruhen wartet`, Ergebnis mit `gewartet auf Sitzung s1`. Auf altem Stand rot: `Kind arbeitet wieder`."""
    w.sitzungen_folge[ot.norm(w.target)] = [sitzung("working")] + [sitzung("done")] * SECHS
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert len(zeilen_warten(out)) == 1 and "Sitzung s1 arbeitet (working)" in out, out
    ergebnis = [z for z in out.splitlines() if z.startswith(f"#{NR}:")]
    assert len(ergebnis) == 1 and ergebnis[0].endswith(" · gewartet auf Sitzung s1"), out
    assert w.pausen == SECHS and w.hat("orca", "worktree", "rm") and w.labels == set()


def mit_update(zustand, update=None):
    return [{"orcaSessionId": "s1", "state": zustand, "updatedAt": update}]


def test_t39(tmp_path, monkeypatch, capsys):
    """Flackern: working, done, working, dann sechs done -> Weiterlauf erst nach der sechsten stabilen Lesung;
    ein updatedAt-Wechsel setzt den Zaehler zurueck."""
    w = welt_neu(tmp_path, monkeypatch, "flackern")
    ablauf = [mit_update("working"), mit_update("done", 1), mit_update("working")] + [mit_update("done", 2)] * SECHS
    w.sitzungen_folge[ot.norm(w.target)] = list(ablauf)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.pausen == len(ablauf) - 1, "Weiterlauf erst nach der sechsten stabilen Lesung"
    assert len(zeilen_warten(out)) == 1
    # updatedAt-Wechsel mitten in der Ruhe: Zaehler beginnt neu (fuenf gleiche, ein Wechsel, sechs gleiche)
    b = welt_neu(tmp_path, monkeypatch, "wechsel")
    folge = [mit_update("working")] + [mit_update("done", 1)] * (SECHS - 1) + [mit_update("done", 2)] * SECHS
    b.sitzungen_folge[ot.norm(b.target)] = list(folge)
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 0, out
    assert b.pausen == len(folge) - 1


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
@pytest.mark.parametrize("stelle", ["p2a", "p6"])
def test_t40(tmp_path, monkeypatch, capsys, zustand, stelle):
    """`blocked`/`waiting` bei P2a oder P6 -> sofort Exit 1 `Kind arbeitet wieder`, kein pause(), keine Wirkung."""
    w = welt_neu(tmp_path, monkeypatch, "person")
    if stelle == "p2a":
        w.sitzungen[ot.norm(w.target)] = sitzung(zustand)
    else:
        w.sitzungen_folge[ot.norm(w.target)] = [[], sitzung(zustand)]
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder; nichts geschlossen, nichts ge" in out, out
    assert w.pausen == 0 and w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def abbrechen(n):
    raise KeyboardInterrupt


def test_t41(tmp_path, monkeypatch, capsys):
    """W3: Sitzung wird nach W2 `working`, dann ruhig -> keine Marken-Ruecksetzung, W4, rm, Exit 0.
    Strg+C in W3 -> Marke wieder gesetzt, kein rm, Exit 1; Strg+C in P2a -> null Schreibaufrufe, Exit 1."""
    def w3_arbeitet(welt):          # Lesungen: P2a, P6 ruhig; W3 working; Warten: working, dann sechs done
        welt.sitzungen_folge[ot.norm(welt.target)] = ([[], [], sitzung("working"), sitzung("working")]
                                                      + [sitzung("done")] * SECHS)
    a = welt_neu(tmp_path, monkeypatch, "a")
    w3_arbeitet(a)
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 0 and "gewartet auf Sitzung s1" in out, out
    assert ("gh", "issue", "edit", NR, "--add-label", "laeuft") not in a.effects
    assert a.hat("orca", "worktree", "rm") and a.labels == set() and a.pausen == SECHS

    b = welt_neu(tmp_path, monkeypatch, "b")
    w3_arbeitet(b)
    b.bei_pause = abbrechen
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts ger" in out, out
    assert ("gh", "issue", "edit", NR, "--add-label", "laeuft") in b.effects and b.labels == {"laeuft"}
    assert not b.hat("orca", "worktree", "rm") and b.target.exists()

    c = welt_neu(tmp_path, monkeypatch, "c")
    c.sitzungen[ot.norm(c.target)] = sitzung("working")
    c.bei_pause = abbrechen
    rc, out = ruhen_lauf(c, capsys)
    assert rc == 1 and "ruhen beim Warten abgebrochen; nichts ge" in out, out
    assert c.wirkungen() == [] and c.labels == {"laeuft"} and c.target.exists()


def rm_verweigern_einmal(welt):
    """Orca verweigert den ersten `worktree rm`, der zweite laeuft durch; Rueckgabe: Liste der rm-Aufrufe."""
    echt, aufrufe = welt.orca, []

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            if len(aufrufe) == 1:
                raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)
    welt.orca = orca
    return aufrufe


@pytest.mark.parametrize("meldung", ["Orca verweigert (Test)", "   ", "--Orca verweigert rm"])
def test_t42(tmp_path, monkeypatch, capsys, handgriffe, meldung):
    """W5: Orca verweigert `rm`, frische Lesung `working` -> Warten, zweiter `rm` mit Exit 0, keine Handgriff-Zeile;
    ohne `working` -> Handgriff-Zeile wie heute, genau ein `rm`."""
    a = welt_neu(tmp_path, monkeypatch, "a")
    aufrufe = rm_verweigern_einmal(a)
    # Lesungen: P2a, P6, W3 ruhig; nach der Verweigerung: frische Lesung working, W3 working, Warten working + sechs done
    a.sitzungen_folge[ot.norm(a.target)] = ([[], [], [], sitzung("working"), sitzung("working"), sitzung("working")]
                                            + [sitzung("done")] * SECHS)
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 0 and len(aufrufe) == 2 and handgriffe == [], out
    assert not a.target.exists()
    b = welt_neu(tmp_path, monkeypatch, "b")
    echt, aufrufe = b.orca, []

    def verweigern(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            raise ot.Abbruch(meldung)
        return echt(*args)

    monkeypatch.setattr(b, "orca", verweigern)
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "Handgriff: Arbeitsordner-Eintrag id:" in out and len(aufrufe) == 1, out
    assert len(handgriffe) == 1 and b.pausen == 0 and b.target.exists()
    assert any(arg.startswith("--versuch=orca worktree rm --worktree id:") for arg in handgriffe[0])
    assert "--fehler=" + (meldung.strip() or "Abbruch") in handgriffe[0]


def test_t43(w, capsys):
    """Ohne `working` kein Zusatzwarten: alle Sitzungen beim ersten Lesen `done` -> null pause(); genau die eine
    zusaetzliche Lesung in P2a gegenueber T1 (P2a, P6, W3)."""
    w.sitzungen[ot.norm(w.target)] = sitzung("done")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "gewartet" not in out, out
    assert w.pausen == 0 and len([e for e in w.verlauf if e[0] == "sitzungen"]) == 3


# ---------------------------------------------------------------------------------------------- E12 Runde 1 (Nachbesserung)
@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
def test_t44(tmp_path, monkeypatch, capsys, zustand):
    """Runde 1, Einwand 1: liest P2a `blocked`/`waiting` und ist die Sitzung bei P6 schon `done`, bricht `ruhen`
    trotzdem mit `Kind arbeitet wieder` ab. Gefangener Fehler: `person` aus P2a wurde ignoriert, Lauf raeumte."""
    w = welt_neu(tmp_path, monkeypatch, "p2a_person")
    w.sitzungen_folge[ot.norm(w.target)] = [sitzung(zustand)]       # danach leer (= ruhig)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder; nichts geschlossen, nichts ge" in out, out
    assert w.pausen == 0 and w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def test_t45(tmp_path, monkeypatch, capsys):
    """Runde 1, Einwand 2: die `working`-Lesung von W3 zaehlt fuer das Warten; ist die Sitzung danach sofort `done`,
    folgen trotzdem sechs stabile Lesungen (fuenf Pausen) vor `rm`. Gefangener Fehler: Rueckkehr nach einer Lesung."""
    w = welt_neu(tmp_path, monkeypatch, "w3_vorab")
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], sitzung("working")] + [sitzung("done")] * SECHS
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "gewartet auf Sitzung s1" in out, out
    assert w.pausen == SECHS - 1 and w.hat("orca", "worktree", "rm")


def test_t46(tmp_path, monkeypatch, capsys):
    """Runde 1, Einwand 3: ist die Terminal-Lesung nach W2 unlesbar, wird die Marke wieder gesetzt und nichts
    geraeumt. Gefangener Fehler: Ausnahme umging die Marken-Ruecksetzung (Meldung `Marke ab`, Marke fehlt)."""
    w = welt_neu(tmp_path, monkeypatch, "terminal_fehler")
    echt = w.terminale_im

    def terminale(ordner, **kwargs):
        if any(e[:3] == ("gh", "issue", "edit") for e in w.verlauf):
            raise ot.Abbruch("Orca-Terminal-Lesung ausgefallen (Test)")
        return echt(ordner)
    w.terminale_im = terminale
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke wieder gesetzt" in out and "nichts ger" in out, out
    assert w.labels == {"laeuft"} and not w.hat("orca", "worktree", "rm") and w.target.exists()


def test_t47(tmp_path, monkeypatch, capsys, handgriffe):
    """Runde 1, Einwand 4: ordnerloser Weg, Orca verweigert `rm`, Sitzung arbeitet wieder -> Warten, zweiter `rm`
    mit Exit 0, keine Handgriff-Zeile. Gefangener Fehler: sofortiger Handgriff statt Rueckkehr zu W3."""
    # V7: Alt-Weg wie T17 vorgeben; unklare Wege bleiben im Produkt gesperrt.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w = welt_neu(tmp_path, monkeypatch, "ordnerlos_w5")
    w.ordner_von_hand_loeschen()
    w.entry = True
    schluessel = ot.norm(w.target)
    w.sitzungen[schluessel] = sitzung("done")
    aufrufe, echt = [], w.orca

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            if len(aufrufe) == 1:
                w.sitzungen[schluessel] = sitzung("working")
                raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)
    w.orca = orca
    w.bei_pause = lambda n: w.sitzungen.__setitem__(schluessel, sitzung("done"))
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and len(aufrufe) == 2 and handgriffe == [], out
    assert w.pausen >= SECHS - 1 and "gewartet auf Sitzung s1" in out and w.entry is False


def test_t49(w, capsys):
    """Runde 2, Einwand 2: kehrt der Ablauf von P6 zu P2a zurueck und es ist dieselbe Sitzung-Id, steht die Zeile
    `ruhen wartet` nur einmal (Plan E12 (b) Schritt 3). Gefangener Fehler: Zeile bei jedem `_ruhe_abwarten`-Aufruf."""
    w.sitzungen_folge[ot.norm(w.target)] = ([sitzung("working")] + [sitzung("done")] * SECHS
                                            + [sitzung("working")] * 2 + [sitzung("done")] * SECHS)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.pausen > SECHS, "Rueckkehr zu P2a wurde nicht erreicht"
    assert len(zeilen_warten(out)) == 1, out


def test_t48(w, capsys):
    """Runde 1, Einwand 5: eine `working`-Sitzung ohne `orcaSessionId` loest dasselbe Warten aus (sechs stabile
    Lesungen, Zusatz `gewartet auf Sitzung ohne Id`). Gefangener Fehler: Sitzungs-Id diente als Merker."""
    ohne_id = [{"state": "working"}]
    fertig = [{"state": "done"}]
    w.sitzungen_folge[ot.norm(w.target)] = [ohne_id] + [fertig] * SECHS
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "gewartet auf Sitzung ohne Id" in out, out
    assert w.pausen == SECHS and w.hat("orca", "worktree", "rm")


def test_t50(tmp_path, monkeypatch, capsys, handgriffe):
    """Runde 3, Audit f6623de9baa1 Einwand 1: W5 sieht `working` (Rueckkehr zu W3 mit `vorab`), die naechste
    W3-Lesung scheitert, spaetere waeren ruhig -> sofort Abbruch ohne Warten, Marke zurueck, kein zweiter `rm`.
    Gefangener Fehler: Lesefehler bei gesetztem `vorab` wurde uebergangen, `_ruhe_abwarten` las ruhig, Lauf raeumte."""
    # V7: wie T17 Alt-Befund vorgeben; Gegenstand ist die W5-Nachlesung.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w = welt_neu(tmp_path, monkeypatch, "vorab_lesefehler")
    w.ordner_von_hand_loeschen()
    w.entry = True
    schluessel = ot.norm(w.target)
    w.sitzungen[schluessel] = sitzung("done")
    aufrufe, echt, echt_lesen = [], w.orca, w.sitzungen_im
    zust = {"verweigert": False, "w5_gelesen": False, "geworfen": False}

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            if len(aufrufe) == 1:
                zust["verweigert"] = True
                w.sitzungen[schluessel] = sitzung("working")
                raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)

    def lesen(ordner, selektor=(), **kwargs):
        if zust["verweigert"] and not zust["w5_gelesen"]:
            zust["w5_gelesen"] = True                      # erste Lesung nach der Verweigerung = W5 selbst
        elif zust["verweigert"] and not zust["geworfen"]:
            zust["geworfen"] = True                        # naechste Lesung = W3 mit `vorab`: scheitert einmal
            w.sitzungen[schluessel] = sitzung("done")      # spaetere Lesungen waeren ruhig
            raise ot.Abbruch("Orca-Lesung ausgefallen (Test)")
        return echt_lesen(ordner, selektor, **kwargs)
    w.orca = orca
    w.sitzungen_im = lesen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and zust["geworfen"], out
    assert "Orca-Zustand nicht bestimmbar" in out and "Marke wieder gesetzt" in out, out
    assert len(aufrufe) == 1 and handgriffe == [] and w.pausen == 0, out


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
def test_t51(tmp_path, monkeypatch, capsys, handgriffe, zustand):
    """Runde 4, Audit Runde 3 Einwand A (Plan Z.349): W5 sieht `working` (Rueckkehr zu W3 mit `vorab`), die naechste
    W3-Lesung meldet `blocked`/`waiting`, spaetere `done` -> sofort Abbruch `Kind arbeitet wieder`, Marke zurueck,
    kein Warten, kein zweiter `rm`. Gefangener Fehler: bereits gelesene Person-Sitzung wurde mit `vorab` uebergangen,
    `_ruhe_abwarten` las ruhig und der Lauf raeumte."""
    # V7: wie T17 Alt-Befund vorgeben; Person-Sperre bleibt echt.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w = welt_neu(tmp_path, monkeypatch, "vorab_person_" + zustand)
    w.ordner_von_hand_loeschen()
    w.entry = True
    schluessel = ot.norm(w.target)
    w.sitzungen[schluessel] = sitzung("done")
    aufrufe, echt, echt_lesen = [], w.orca, w.sitzungen_im
    zust = {"verweigert": False, "w5_gelesen": False, "person": False}

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            if len(aufrufe) == 1:
                zust["verweigert"] = True
                w.sitzungen[schluessel] = sitzung("working")
                raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)

    def lesen(ordner, selektor=(), **kwargs):
        if zust["verweigert"] and not zust["w5_gelesen"]:
            zust["w5_gelesen"] = True                      # W5 selbst
        elif zust["verweigert"] and not zust["person"]:
            zust["person"] = True                          # W3 mit `vorab`: Person; danach waeren alle ruhig
            w.sitzungen[schluessel] = sitzung(zustand)
            gelesen = echt_lesen(ordner, selektor, **kwargs)
            w.sitzungen[schluessel] = sitzung("done")
            return gelesen
        return echt_lesen(ordner, selektor, **kwargs)
    w.orca = orca
    w.sitzungen_im = lesen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and zust["person"], out
    assert "Kind arbeitet wieder" in out and "Marke wieder gesetzt" in out, out
    assert len(aufrufe) == 1 and handgriffe == [] and w.pausen == 0, out
    assert w.labels == {"laeuft"}


@pytest.mark.parametrize("weg", ["ordner", "ordnerlos"])
def test_t52(tmp_path, monkeypatch, capsys, handgriffe, weg):
    """Runde 5, Audit Runde 4 (R5-1): `_ruhe_arbeitet()` verschluckt einen Lesefehler. Orca verweigert bei W5 das
    Raeumen und die frische Sitzungslesung ist unlesbar -> Abbruch `Orca-Zustand nicht bestimmbar`, Marke zurueck,
    keine Handgriff-Zeile, nichts weiter geraeumt. Gefangener Fehler: Handgriff-Weg mit abgenommener Marke."""
    # V7: wie T17 Alt-Befund vorgeben; die Weg-Erkennung ist nicht Gegenstand.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w = welt_neu(tmp_path, monkeypatch, "w5_lesefehler_" + weg)
    if weg == "ordnerlos":
        w.ordner_von_hand_loeschen()
        w.entry = True
        w.sitzungen[ot.norm(w.target)] = sitzung("done")
    aufrufe, echt, echt_lesen = [], w.orca, w.sitzungen_im
    zust = {"verweigert": False, "geworfen": False}

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            zust["verweigert"] = True
            raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)

    def lesen(ordner, selektor=(), **kwargs):
        if zust["verweigert"]:
            zust["geworfen"] = True                        # W5-Lesung nach der Verweigerung scheitert
            raise ot.Abbruch("Orca-Lesung ausgefallen (Test)")
        return echt_lesen(ordner, selektor, **kwargs)
    w.orca = orca
    w.sitzungen_im = lesen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and zust["geworfen"], out
    assert "Orca-Zustand nicht bestimmbar" in out and "Marke wieder gesetzt" in out, out
    assert handgriffe == [] and len(aufrufe) == 1 and w.labels == {"laeuft"} and w.pausen == 0, out


def test_t53(tmp_path, monkeypatch, capsys):
    """Runde 5, Audit Runde 4 (R5-2): `_stand_im_ordner()` gab nur den ersten Treffer zurueck. Steht in einer Lesung
    `working` vor `blocked` -> `blocked` gewinnt: `Kind arbeitet wieder`, Marke zurueck, kein `rm`, kein Warten.
    Gefangener Fehler: `working` zuerst -> Warten statt Abbruch, die Person-Sitzung wurde nie ausgewertet."""
    w = welt_neu(tmp_path, monkeypatch, "vorrang_person")
    zwei = [{"orcaSessionId": "s1", "state": "working"}, {"orcaSessionId": "s2", "state": "blocked"}]
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], zwei]            # P2a, P6, W3
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out and "Marke wieder gesetzt" in out, out
    assert not w.hat("orca", "worktree", "rm") and w.pausen == 0 and w.labels == {"laeuft"}


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
@pytest.mark.parametrize("weg", ["ordner", "ordnerlos"])
def test_t54(tmp_path, monkeypatch, capsys, handgriffe, weg, zustand):
    """Runde 6, Hand-Audit nach Runde 5 (R6-1, Regeltext D5): Orca verweigert bei W5 das Raeumen und die frische
    Lesung zeigt `blocked`/`waiting` -> `Kind arbeitet wieder`, Marke zurueck (nicht `Marke ab`), keine Handgriff-Zeile,
    genau ein `rm`, kein Warten. Gefangener Fehler: Person-Zustand wurde als `None` weitergereicht (Handgriff mit
    abgenommener Marke; im ordnerlosen Weg machte das umschliessende except daraus `Marke ab`)."""
    # V7: wie T17 Alt-Befund vorgeben; die Weg-Erkennung ist nicht Gegenstand.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w = welt_neu(tmp_path, monkeypatch, f"w5_person_{weg}_{zustand}")
    schluessel = ot.norm(w.target)
    if weg == "ordnerlos":
        w.ordner_von_hand_loeschen()
        w.entry = True
        w.sitzungen[schluessel] = sitzung("done")
    aufrufe, echt = [], w.orca

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            aufrufe.append(args)
            w.sitzungen[schluessel] = sitzung(zustand)     # frische Lesung nach der Verweigerung: Person
            raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)
    w.orca = orca
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1, out
    assert "Kind arbeitet wieder" in out and "Marke wieder gesetzt" in out and "Marke ab" not in out, out
    assert handgriffe == [] and len(aufrufe) == 1 and w.labels == {"laeuft"} and w.pausen == 0, out


def test_t55(tmp_path, monkeypatch, capsys):
    """Runde 6, Hand-Audit nach Runde 5 (R6-2, Plan Z.346): der Merker der zuletzt gemeldeten Sitzung gilt ueber den
    ganzen Lauf. Dieselbe Sitzung arbeitet in P2a, dann in W3 und nach der W5-Rueckkehr -> genau eine Zeile
    `ruhen wartet`; mit anderer Id in W3 -> zwei Zeilen. Gefangener Fehler: W3 rief `_ruhe_abwarten` ohne Merker auf,
    die Zeile erschien in jeder Wartephase erneut."""
    a = welt_neu(tmp_path, monkeypatch, "merker_gleich")
    aufrufe = rm_verweigern_einmal(a)
    a.sitzungen_folge[ot.norm(a.target)] = (
        [sitzung("working")] + [sitzung("done")] * SECHS                     # P2a
        + [sitzung("done")]                                                  # P6
        + [sitzung("working")] * 2 + [sitzung("done")] * (SECHS + 1)         # W3: Lesung, Warten, Nachlesung
        + [sitzung("working")] * 3 + [sitzung("done")] * (SECHS + 1))        # W5-Lesung, W3-Lesung, Warten, Nachlesung
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 0 and len(aufrufe) == 2, out
    assert len(zeilen_warten(out)) == 1, out
    b = welt_neu(tmp_path, monkeypatch, "merker_andere_id")
    s2 = [{"orcaSessionId": "s2", "state": "working"}]
    b.sitzungen_folge[ot.norm(b.target)] = (
        [sitzung("working")] + [sitzung("done")] * SECHS + [sitzung("done")]
        + [s2] * 2 + [sitzung("done")] * (SECHS + 1))
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 0, out
    zeilen = zeilen_warten(out)
    assert len(zeilen) == 2 and "s1" in zeilen[0] and "s2" in zeilen[1], out


def nach_w2(welt):
    """W2 hat die Marke abgenommen (`--remove-label` im Verlauf)."""
    return any(e[:2] == ("gh", "issue") and "--remove-label" in e for e in welt.verlauf)


def ordnerlos_vorbereiten(welt, monkeypatch):
    # V7: wie T17 Alt-Befund vorgeben; Gegenstand ist Warten/Nachlesen, nicht Weg-Erkennung.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    welt.ordner_von_hand_loeschen()
    welt.entry = True
    welt.sitzungen[ot.norm(welt.target)] = sitzung("done")


@pytest.mark.parametrize("fall", ["ordner_sitzung", "ordnerlos_sitzung", "ordner_terminal_unlesbar",
                                  "ordner_terminal_lebend"])
def test_t56(tmp_path, monkeypatch, capsys, fall):
    """Runde 7, Audit Runde 6 (R7-1): jeder Abbruch in W3, der die Marke schon zurueckgesetzt hat, laeuft unveraendert
    nach aussen: Ausgabe `Marke wieder gesetzt`, nie `Marke ab`; Marke `laeuft`, kein `rm`. Gefangener Fehler: das
    umschliessende `except` wickelte den Abbruch in `Marke ab · ...; derselbe Befehl setzt fort`."""
    w = welt_neu(tmp_path, monkeypatch, "marke_" + fall)
    if fall == "ordnerlos_sitzung":
        ordnerlos_vorbereiten(w, monkeypatch)
    echt_lesen, echt_term = w.sitzungen_im, w.terminale_im

    def lesen(ordner, selektor=(), **kwargs):
        if fall.endswith("_sitzung") and nach_w2(w):
            raise ot.Abbruch("Orca-Lesung ausgefallen (Test)")
        return echt_lesen(ordner, selektor, **kwargs)

    def terminale(ordner, **kwargs):
        if nach_w2(w) and fall == "ordner_terminal_unlesbar":
            raise ot.Abbruch("Orca-Terminal-Lesung ausgefallen (Test)")
        if nach_w2(w) and fall == "ordner_terminal_lebend":
            return [{"connected": True, "verdict": "live"}]
        return echt_term(ordner)
    w.sitzungen_im, w.terminale_im = lesen, terminale
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke wieder gesetzt" in out and "Marke ab" not in out, out
    assert w.labels == {"laeuft"} and not w.hat("orca", "worktree", "rm") and w.pausen == 0


@pytest.mark.parametrize("fall", ["working_unlesbar", "unlesbar_blocked"])
def test_t57(tmp_path, monkeypatch, capsys, fall):
    """Runde 7, Audit Runde 6 (R7-2): Rangfolge `_stand_im_ordner()` ueber alle Pfade: `blocked`/`waiting` > unlesbar >
    `working`. Zwei Pfade in W3: (working, unlesbar) -> Abbruch `Orca-Zustand nicht bestimmbar`, Marke zurueck, kein
    Warten; (unlesbar, blocked) -> `Kind arbeitet wieder`. Gefangener Fehler: Lesefehler eines Pfads wurde von einer
    `working`-Sitzung verdeckt bzw. verdeckte seinerseits die Person-Sitzung eines spaeteren Pfads."""
    w = welt_neu(tmp_path, monkeypatch, "rang_" + fall)
    echt_stand, echt_lesen = ot._stand_im_ordner, w.sitzungen_im
    zaehler = {"n": 0}
    reihe = ([sitzung("working"), ot.Abbruch("Orca-Lesung ausgefallen (Test)")] if fall == "working_unlesbar"
             else [ot.Abbruch("Orca-Lesung ausgefallen (Test)"), sitzung("blocked")])

    def stand(naht, ordner_liste, rang=False, **kwargs):   # #5329: forward local proofs, unchanged assertions
        if nach_w2(w):
            ordner_liste = list(ordner_liste) * 2          # zwei Pfade in W3
        return echt_stand(naht, ordner_liste, rang, **kwargs)

    def lesen(ordner, selektor=(), **kwargs):
        if nach_w2(w):
            wert = reihe[zaehler["n"] % 2]
            zaehler["n"] += 1
            if isinstance(wert, BaseException):
                raise wert
            return wert
        return echt_lesen(ordner, selektor, **kwargs)
    monkeypatch.setattr(ot, "_stand_im_ordner", stand)
    w.sitzungen_im = lesen
    rc, out = ruhen_lauf(w, capsys)
    erwartet = "Orca-Zustand nicht bestimmbar" if fall == "working_unlesbar" else "Kind arbeitet wieder"
    assert rc == 1 and erwartet in out and "Marke wieder gesetzt" in out and "Marke ab" not in out, out
    assert w.pausen == 0 and w.labels == {"laeuft"} and not w.hat("orca", "worktree", "rm")


@pytest.mark.parametrize("stelle", ["sitzung", "terminal"])
def test_t58(tmp_path, monkeypatch, capsys, stelle):
    """Runde 7, Audit Runde 6 (R7-4, Plan Z.352): Strg+C waehrend der Sitzungs- oder Terminal-Lesung in W3 -> Exit 1
    `ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts geraeumt`, Marke `laeuft`. Gefangener Fehler: nur das
    Warten faengt Strg+C; die Lesungen endeten als Traceback mit abgenommener Marke."""
    w = welt_neu(tmp_path, monkeypatch, "strgc_" + stelle)
    echt_lesen, echt_term = w.sitzungen_im, w.terminale_im

    def lesen(ordner, selektor=(), **kwargs):
        if stelle == "sitzung" and nach_w2(w):
            raise KeyboardInterrupt
        return echt_lesen(ordner, selektor, **kwargs)

    def terminale(ordner, **kwargs):
        if stelle == "terminal" and nach_w2(w):
            raise KeyboardInterrupt
        return echt_term(ordner)
    w.sitzungen_im, w.terminale_im = lesen, terminale
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts ger" in out, out
    assert w.labels == {"laeuft"} and not w.hat("orca", "worktree", "rm") and w.target.exists()


@pytest.mark.parametrize("p6", ["working", "blocked", "waiting"])
def test_t59(tmp_path, monkeypatch, capsys, p6):
    """Runde 8, Audit Runde 7 (R8-1, Plan Z.348): die P6-Lesung selbst entscheidet, keine zweite Lesung.
    `P2a: ruhig -> P6: working -> danach nur done` -> zurueck zu P2a, sechs stabile Ruhe-Lesungen (SECHS - 1 Pausen: die
    P6-Lesung ist das `working`), Exit 0, `gewartet auf Sitzung s1`, `rm` erfolgt. `P6: blocked/waiting` (danach
    wuerde eine Nachlesung `working`, dann `done` liefern) -> sofort Exit 1 `Kind arbeitet wieder`, `pausen == 0`,
    keine Wirkung, Marke `laeuft`. Gefangener Fehler: die Nachlesung nach `KindArbeitet` sah `done`, lieferte keine
    Kennung und brach ab; bzw. sie kehrte den Person-Zustand um und der Lauf raeumte."""
    w = welt_neu(tmp_path, monkeypatch, "p6_" + p6)
    if p6 == "working":
        w.sitzungen_folge[ot.norm(w.target)] = [sitzung("done"), sitzung("working")] + [sitzung("done")] * SECHS
        rc, out = ruhen_lauf(w, capsys)
        assert rc == 0, out
        assert len(zeilen_warten(out)) == 1 and out.count(" · gewartet auf Sitzung s1") == 1, out
        # SECHS - 1: das `working` kam aus der P6-Lesung (kein Pausenschritt dafuer); sechs stabile `done`-Lesungen
        # haben fuenf Pausen zwischen sich
        assert w.pausen == SECHS - 1 and w.hat("orca", "worktree", "rm") and w.labels == set(), out
        return
    w.sitzungen_folge[ot.norm(w.target)] = (
        [sitzung("done"), sitzung(p6), sitzung("working")] + [sitzung("done")] * SECHS)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder; nichts geschlossen, nichts ge" in out, out
    assert w.pausen == 0 and w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def test_t60(tmp_path, monkeypatch, capsys):
    """Runde 9, R9-1: die Rangfolge von `_stand_im_ordner()` gilt nur fuer `ruhen`. `ende` im Sammel-Lauf
    (`beenden(..., sammel=True)`, Lesen 1): Steuer-Ordner `working`, Werkstueck-Lesung scheitert -> `KindArbeitet`
    (`main()` meldet `uebersprungen` und macht mit dem naechsten Ticket weiter; Vorgabe (b)), nicht `Abbruch` (der
    Exit 1 und liegengebliebene Tickets braechte). Wie 3ecfa0e717: erster Treffer gewinnt. Grenze: ueber
    `main(["ende", "--alle-pruefen", ...])` erreicht ein Ticket mit Werkstueck Lesen 1 nie (`Werkstuecke (nur
    Einzel-Lauf)`), deshalb der Aufruf von `beenden` mit einem Befund wie in test_e712f_sammel_lesen2_bleibt_kindarbeitet.
    Gefangener Fehler: die Rangfolge stellte den Lesefehler ueber `working`; der Sammel-Lauf fiel in den aeusseren
    Fang von `main()`."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    b = ot.Befund(ot.Ziel(w.target, w.zweig), "raeumbar", "CLOSED", "aus", "Test",
                  werkstuecke=[ot.Werkstueck(ot.Ziel(w.werk, w.zweig), w.haupt, None)])
    w.sitzungen[ot.norm(w.target)] = [{"orcaSessionId": "kind-1", "state": "working"}]
    w.sitzungen[ot.norm(w.werk)] = ot.OrcaAusfall("Werkstueck-Lesung scheitert (Test)")
    with pytest.raises(ot.KindArbeitet) as exc:
        ot.beenden(w, b, "ja", sammel=True)
    assert "Kind arbeitet wieder" in str(exc.value) and "kind-1" in str(exc.value)
    assert w.effects == [] and w.target.is_dir() and w.werk.is_dir()


@pytest.mark.parametrize("fall", ["ticket_zu", "neue_daten"])
def test_t61(tmp_path, monkeypatch, capsys, fall):
    """Runde 9, R9-2 (Plan Z.348/Z.351): wurde im ordnerlosen Weg in P6 gewartet, werden P3-P6 neu gelesen.
    (a) das Ticket wird waehrend des Wartens geschlossen -> Exit 1 `Ticket zu`, keine Wirkung; (b) waehrend des
    Wartens kommen ein neuer Commit auf den Zweig und eine neue Stand-Notiz -> der Lauf nutzt die neuen Daten
    (neuer Kopf auf origin, neue Notiz im Ergebnis). Gefangener Fehler: P3-P5 liefen vor dem Warten und danach mit
    alten Daten weiter (ein inzwischen geschlossenes Ticket wurde geraeumt, die neue Notiz blieb unbeachtet)."""
    w = welt_neu(tmp_path, monkeypatch, "neu_lesen_" + fall)
    ordnerlos_vorbereiten(w, monkeypatch)
    w.sitzungen_folge[ot.norm(w.target)] = [sitzung("working")] + [sitzung("done")] * SECHS
    neu = {}

    def hook(n):
        if n != 1:
            return
        if fall == "ticket_zu":
            w.state = "CLOSED"
            return
        baum = _git(w.haupt, "rev-parse", ZWEIG + "^{tree}")
        neu["kopf"] = _git(w.haupt, "commit-tree", baum, "-p", ZWEIG, "-m", "waehrend des Wartens")
        _git(w.haupt, "update-ref", "refs/heads/" + ZWEIG, neu["kopf"])
        w.stand_notiz(time.time() + 2 * 86400)
        neu["url"] = w.kommentare[-1]["url"]
    w.bei_pause = hook
    rc, out = ruhen_lauf(w, capsys)
    if fall == "ticket_zu":
        assert rc == 1 and "Ticket zu; ruhen nur für offene Tickets" in out, out
        assert w.wirkungen() == [] and w.labels == {"laeuft"}
        return
    assert rc == 0, out
    assert neu["url"] in out and neu["kopf"][:12] in out, out
    assert _git(w.remote, "rev-parse", "refs/heads/" + ZWEIG) == neu["kopf"]


@pytest.mark.parametrize("fall", ["ordnerlos_person", "ordner_weg_lesung_scheitert"])
def test_t62(tmp_path, monkeypatch, capsys, handgriffe, fall):
    """Runde 9, R9-3 (Regeltext D5: Grund und zuletzt belegter Stand): die Meldung sagt `nichts geraeumt` nur, wenn
    es belegt ist. (a) ordnerlos, `git worktree remove` lief schon, Orca verweigert `rm`, W5-Lesung zeigt eine Person
    -> Text nennt `Git-Eintrag ausgetragen` und `derselbe Befehl setzt fort`, Marke zurueck; (b) Ordner-Weg, `rm` wirft
    einen Fehler, der Ordner ist aber weg, die Lesung scheitert -> Text nennt `Ordner weg`, Marke bleibt ab (kein
    Widerspruch `Marke ab` plus `Marke wieder gesetzt`). Gefangener Fehler: `nichts geraeumt` trotz geraeumtem Ordner
    bzw. ausgetragenem Git-Eintrag; Marke zurueck trotz fehlendem Ordner."""
    w = welt_neu(tmp_path, monkeypatch, "stand_" + fall)
    schluessel = ot.norm(w.target)
    echt, echt_lesen = w.orca, w.sitzungen_im
    zust = {"rm": False}
    if fall == "ordnerlos_person":
        # V7: wie T21 Alt-Befund vorgeben; Git-Austrag und W5 bleiben echt.
        monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
        shutil.rmtree(w.target)                       # Git fuehrt den Eintrag weiter (kein prune)
        w.entry = True
        w.sitzungen[schluessel] = sitzung("done")

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            zust["rm"] = True
            if fall == "ordnerlos_person":
                w.sitzungen[schluessel] = sitzung("blocked")
            else:
                shutil.rmtree(w.target)
            raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)

    def lesen(ordner, selektor=(), **kwargs):
        if zust["rm"] and fall != "ordnerlos_person":
            raise ot.Abbruch("Orca-Lesung ausgefallen (Test)")
        return echt_lesen(ordner, selektor, **kwargs)
    w.orca, w.sitzungen_im = orca, lesen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and zust["rm"] and handgriffe == [], out
    assert "nichts ger" not in out and "derselbe Befehl setzt fort" in out, out
    if fall == "ordnerlos_person":
        assert "Kind arbeitet wieder" in out and "Git-Eintrag ausgetragen" in out, out
        assert "Marke wieder gesetzt" in out and "Marke ab" not in out and w.labels == {"laeuft"}, out
    else:
        assert "Orca-Zustand nicht bestimmbar" in out and "Ordner weg" in out and "Marke bleibt ab" in out, out
        assert "Marke wieder gesetzt" not in out and w.labels == set(), out


@pytest.mark.parametrize("weg", ["ordner", "ordnerlos"])
def test_t63(tmp_path, monkeypatch, capsys, handgriffe, weg):
    """Runde 9, R9-4 (Plan Z.352): Strg+C in der W5-Lesung (nach verweigertem `rm`), beide Wege -> Exit 1 ohne
    Traceback, `ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts geraeumt`, Marke `laeuft`, keine
    Handgriff-Zeile. Gefangener Fehler: der Hinweis `Abbruch mit Strg+C` galt nur in W3; in W4/W5 endete Strg+C als
    Traceback mit abgenommener Marke."""
    w = welt_neu(tmp_path, monkeypatch, "strgc_w5_" + weg)
    if weg == "ordnerlos":
        ordnerlos_vorbereiten(w, monkeypatch)
    echt, echt_lesen = w.orca, w.sitzungen_im
    zust = {"rm": False}

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            zust["rm"] = True
            raise ot.Abbruch("Orca verweigert (Test)")
        return echt(*args)

    def lesen(ordner, selektor=(), **kwargs):
        if zust["rm"]:
            raise KeyboardInterrupt
        return echt_lesen(ordner, selektor, **kwargs)
    w.orca, w.sitzungen_im = orca, lesen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and zust["rm"] and handgriffe == [], out
    assert "ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts ger" in out and "Traceback" not in out, out
    assert w.labels == {"laeuft"}

