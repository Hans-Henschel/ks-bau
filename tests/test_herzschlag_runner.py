"""Tests fuer scripts/herzschlag_runner.py (SYS-WORKER-01 #3119, W1).

Kein echtes Orca, kein echter Runner: `orca` ist ueber `--orca-bin` durch einen Aufzeichner
ersetzt; Status- und Terminal-Form stammen aus tests/fixtures/herzschlag_3119 (Kopie Beleg 3119-praxistest).
"""
import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import herzschlag_runner as hr  # noqa: E402

# Testmaterial: Kopie der Status-/Terminal-Form aus Beleg 3119-praxistest (Etappe 5.1b, #3547).
BELEGE = REPO / "tests" / "fixtures" / "herzschlag_3119"
TITEL = "Fremdes Terminal"
VORLAGE = REPO / "docs" / "worker" / "herzschlag_anmeldung.task.xml"
TASK_NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}

# Zeichnet jeden Aufruf auf. `status` liefert die Eintraege aus FAKE_STATUS nacheinander (der
# letzte bleibt), `terminal list` die Datei FAKE_TERMINALS; FAKE_FEHLER=<befehl> endet mit 1.
ORCA_FAKE = """\
import json, os, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_MARKER"], "a", encoding="utf-8") as f:
    f.write(json.dumps(argv) + "\\n")
if os.environ.get("FAKE_FEHLER") == " ".join(argv[:2]).replace(" --json", ""):
    sys.stderr.write("orca kaputt\\n")
    sys.exit(1)
if argv[0] == "status":
    antworten = json.load(open(os.environ["FAKE_STATUS"], encoding="utf-8"))
    with open(os.environ["FAKE_MARKER"], encoding="utf-8") as f:
        n = sum(1 for z in f if json.loads(z)[0] == "status")
    print(json.dumps(antworten[min(n, len(antworten)) - 1]))
elif argv[:2] == ["terminal", "list"]:
    sys.stdout.write(open(os.environ["FAKE_TERMINALS"], encoding="utf-8").read())
elif argv[:2] == ["terminal", "create"]:
    print(json.dumps({"ok": True, "result": {}}))
"""


def _beleg(name):
    return json.loads((BELEGE / name).read_text(encoding="utf-8"))


def _status(running=True, reachable=True):
    daten = _beleg("orca_status.json")
    daten["result"]["app"]["running"] = running
    daten["result"]["runtime"]["reachable"] = reachable
    return daten


def _terminal(**felder):
    return {"handle": "term_x", "title": TITEL, "connected": True, "orphaned": False, **felder}


class Welt:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.mp = monkeypatch
        self.marker = tmp_path / "orca_aufrufe.jsonl"
        skript = tmp_path / "fake_orca.py"
        skript.write_text(ORCA_FAKE, encoding="utf-8")
        self.orca_bin = json.dumps([sys.executable, str(skript)])
        self.warten = []
        monkeypatch.setenv("FAKE_MARKER", str(self.marker))
        monkeypatch.setenv("FAKE_STATUS", str(tmp_path / "status.json"))
        monkeypatch.setenv("FAKE_TERMINALS", str(tmp_path / "terminals.json"))
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
        monkeypatch.delenv("FAKE_FEHLER", raising=False)
        monkeypatch.setattr(hr, "_warte", self.warten.append)
        # W11.2b: gemeinsame Anmelde-/Startsperren-Tests treiben den Dauerzweig.
        import herzschlag_dauer as hd
        assert hd.sperre_setzen(False)
        self.echter_dauer_zweig = hr._dauer_zweig
        self.echte_lastsperre = hr._lastsperre
        monkeypatch.setattr(hr, "_lastsperre", lambda args: True)
        self.status([_status()])
        self.terminals([])

    def status(self, folge):
        (self.tmp / "status.json").write_text(json.dumps(folge), encoding="utf-8")

    def terminals(self, liste):
        (self.tmp / "terminals.json").write_text(
            json.dumps({"ok": True, "result": {"terminals": liste}}), encoding="utf-8")

    def anmelden(self, *zusatz):
        return hr.main(["anmelden", "--orca-bin", self.orca_bin, *zusatz])

    def aufrufe(self):
        if not self.marker.exists():
            return []
        return [json.loads(z) for z in self.marker.read_text(encoding="utf-8").splitlines()]

    def angelegt(self):
        return [a for a in self.aufrufe() if a[:2] == ["terminal", "create"]]

    def zeilen(self):
        pfad = self.tmp / "ablage_zustand" / "herzschlag_runner.jsonl"
        if not pfad.exists():
            return []
        return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]

    def ereignisse(self):
        return [z["ereignis"] for z in self.zeilen()]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


# W11.2b Neu (1)/(2): keine Runner-Anlage/Dateilesung, Parser der Aufgabe bleibt gueltig.
def test_w112b_anmelden_ohne_runner_dateilesung(welt, monkeypatch):
    is_file = Path.is_file

    def pruefen(pfad):
        assert pfad.name != "run.cmd", "anmelden liest weiter die Runner-Startdatei"
        return is_file(pfad)

    monkeypatch.setattr(Path, "is_file", pruefen)
    assert hr.main(["anmelden", "--orca-bin", welt.orca_bin]) == 0
    assert all(a[a.index("--title") + 1] == hr.TITEL_DAUER for a in welt.angelegt())


def test_w112b_run_cmd_ist_unbekannt(welt):
    with pytest.raises(SystemExit) as exc:
        hr._parser().parse_args(["anmelden", "--orca-bin", welt.orca_bin,
                                 "--run-cmd", "nicht-lesen.cmd"])
    assert exc.value.code == 2
    assert welt.aufrufe() == []


def test_w112b_aufgaben_vorlage_argumente(welt):
    import re
    import xml.etree.ElementTree as ET
    text = ET.parse(VORLAGE).find("t:Actions/t:Exec/t:Arguments", TASK_NS).text
    teile = [t.strip('"') for t in re.findall(r'"[^"\r\n]*"|\S+', text)]
    args = hr._parser().parse_args(teile[2:])
    assert args.befehl == "anmelden" and args.orca_bin == teile[-1]


# ---------------------------------------------------------------- Statusform


def test_status_aus_beleg_ist_bereit():
    assert hr._status_bereit(_beleg("orca_status.json")) is True


@pytest.mark.parametrize("running, reachable", [(False, True), (True, False), (False, False)])
def test_status_nicht_bereit(running, reachable):
    assert hr._status_bereit(_status(running, reachable)) is False


@pytest.mark.parametrize("daten", [
    {"result": {"appRunning": True, "runtimeReachable": True}},      # alte, ungemessene Form
    {"result": {"app": {"running": True}}},
    {"result": {"app": {"running": "true"}, "runtime": {"reachable": True}}},
    {"result": {"app": True, "runtime": {"reachable": True}}},
    [],
])
def test_status_abweichende_form_ist_laut(daten):
    with pytest.raises(hr.RunnerFehler, match="orca status"):
        hr._status_bereit(daten)


def test_anmelden_wartet_bis_bereit_dann_anlegen(welt):
    welt.status([_status(reachable=False), _status(reachable=False), _status()])
    assert welt.anmelden("--takt", "2") == 0
    befehle = [a[0] if a[0] != "terminal" else " ".join(a[:2]) for a in welt.aufrufe()]
    assert befehle == ["open", "status", "status", "status", "terminal list", "terminal create"]
    assert welt.warten == [2, 2]


def test_anmelden_frist_abgelaufen_exit1_ohne_anlegen(welt, capsys):
    welt.status([_status(reachable=False)])
    uhr = iter([0.0, 0.0, 1000.0])
    welt.mp.setattr(hr, "time", SimpleNamespace(monotonic=lambda: next(uhr)))
    assert welt.anmelden() == 1
    assert "keine erreichbare Runtime" in capsys.readouterr().err
    assert welt.angelegt() == []


def test_anmelden_falsche_statusform_exit1(welt, capsys):
    welt.status([{"result": {"appRunning": True, "runtimeReachable": True}}])
    assert welt.anmelden() == 1
    assert "unerwartete JSON-Form" in capsys.readouterr().err
    assert welt.angelegt() == []


@pytest.mark.parametrize("eintrag", [
    None,
    "kein Objekt",
    {"connected": True},
    {"handle": "ohne Titel"},
], ids=["eintrag0", "eintrag1", "eintrag2", "eintrag3"])
def test_terminal_abweichende_form_exit1(welt, eintrag):
    welt.terminals([eintrag])
    assert welt.anmelden() == 1
    assert welt.angelegt() == []


def test_fremde_titel_zaehlen_nicht(welt):
    welt.terminals([_terminal(title="Terminal 1"), _terminal(title=TITEL + "-alt")])
    assert welt.anmelden() == 0
    assert len(welt.angelegt()) == 1


def test_gekuerzte_terminalliste_verhindert_doppelstart(welt, capsys):
    (welt.tmp / "terminals.json").write_text(
        json.dumps({"result": {"terminals": [], "truncated": True}}), encoding="utf-8")
    assert welt.anmelden() == 1
    assert "gekuerzt" in capsys.readouterr().err
    assert welt.angelegt() == []


# ---------------------------------------------------------------- Schleifenbefehl


def test_schleifen_befehl_behaelt_python_exe(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\py\python.exe")
    befehl = hr._dauer_befehl("orca")
    assert "'C:\\py\\python.exe'" in befehl
    assert "pythonw" not in befehl


def test_schleifen_befehl_nimmt_python_exe_neben_pythonw(tmp_path, monkeypatch):
    ordner = tmp_path / "py"
    ordner.mkdir()
    (ordner / "python.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(ordner / "pythonw.exe"))
    befehl = hr._dauer_befehl("orca")
    assert "python.exe" in befehl
    assert "pythonw.exe" not in befehl


def test_schleifen_befehl_fehlendes_python_exe_laut_ohne_start(welt, tmp_path, monkeypatch):
    ordner = tmp_path / "py_leer"
    ordner.mkdir()
    monkeypatch.setattr(sys, "executable", str(ordner / "pythonw.exe"))
    with pytest.raises(hr.RunnerFehler, match="python.exe"):
        hr._dauer_befehl("orca")
    assert welt.anmelden() == 1
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert "python.exe" in fehler["grund"]
    assert welt.angelegt() == []


@pytest.mark.parametrize("argv, grund", [
    (["anmelden", "--orca-bin", "orca", "--wartezeit", "0"], "--wartezeit"),
    (["anmelden", "--orca-bin", "orca", "--takt", "0"], "--takt"),
], ids=["argv1---wartezeit", "argv2---takt"])
def test_ungueltige_werte_exit2_protokolliert_grund(welt, capsys, argv, grund):
    # Nachfolger von test_ungueltige_werte_exit2 (W7a Audit R1): prueft zusaetzlich die Protokollzeile.
    assert hr.main(argv) == 2
    [zeile] = welt.zeilen()
    assert zeile["ereignis"] == "aufruf_fehler"
    assert grund in zeile["grund"]
    assert grund in capsys.readouterr().err


@pytest.mark.parametrize("argv, grund", [
    (["anmelden", "--orca-bin", "orca", "--wartezeit", "0"], "--wartezeit"),
    (["anmelden", "--orca-bin", "orca", "--takt", "0"], "--takt"),
], ids=["argv1---wartezeit", "argv2---takt"])
def test_ungueltige_werte_unter_pythonw_protokolliert_ohne_attributeerror(welt, argv, grund):
    # pythonw.exe: sys.stderr ist None; ohne Protokollzeile bliebe der Fehler unsichtbar (W7a R1).
    welt.mp.setattr(sys, "stderr", None)
    assert hr.main(argv) == 2
    [zeile] = [z for z in welt.zeilen() if z["ereignis"] == "aufruf_fehler"]
    assert grund in zeile["grund"]


# ---------------------------------------------------------------- orca fehlt


@pytest.mark.parametrize("argv, grund", [
    (["anmelden", "--orca-bin", "x", "--takt", "abc"], "--takt"),
    (["anmelden"], "--orca-bin"),
])
@pytest.mark.parametrize("ohne_stderr", [False, True])
def test_argparse_fehler_exit2_genau_einmal_protokolliert(welt, capsys, argv, grund,
                                                         ohne_stderr):
    if ohne_stderr:
        welt.mp.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit) as exc:
        hr.main(argv)
    assert exc.value.code == 2
    [zeile] = welt.zeilen()
    assert zeile["ereignis"] == "aufruf_fehler"
    assert grund in zeile["grund"]
    assert welt.aufrufe() == []
    if not ohne_stderr:
        assert zeile["grund"] in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--help"], ["anmelden", "--help"]])
def test_argparse_hilfe_exit0_ohne_fehlerprotokoll(welt, capsys, argv):
    with pytest.raises(SystemExit) as exc:
        hr.main(argv)
    assert exc.value.code == 0
    assert "--help" in capsys.readouterr().out
    assert welt.zeilen() == []
    assert welt.aufrufe() == []


def test_orca_programm_fehlt_exit1(welt, capsys):
    assert hr.main(["anmelden", "--orca-bin", str(welt.tmp / "gibt-es-nicht.exe")]) == 1
    assert "orca open scheitert" in capsys.readouterr().err


def test_orca_bin_leer_exit1_ohne_pfad_rueckfall(welt, capsys):
    assert hr.main(["anmelden", "--orca-bin", " "]) == 1
    assert "--orca-bin fehlt" in capsys.readouterr().err
    assert welt.aufrufe() == []


@pytest.mark.parametrize("befehl", ["open", "status", "terminal list", "terminal create"])
def test_orca_fehler_exit1(welt, capsys, befehl):
    welt.mp.setenv("FAKE_FEHLER", befehl)
    assert welt.anmelden() == 1
    assert "orca kaputt" in capsys.readouterr().err
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert "orca kaputt" in fehler["grund"]
    assert "anmelden_angelegt" not in welt.ereignisse()


# ---------------------------------------------------------------- pythonw (W7a)


def test_anmelden_fehler_unter_pythonw_kein_attributeerror(welt):
    welt.status([{"result": {"appRunning": True, "runtimeReachable": True}}])
    welt.mp.setattr(sys, "stderr", None)
    assert welt.anmelden() == 1
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert "unerwartete JSON-Form" in fehler["grund"]


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_anmelden_terminal_ort_folgt_system_ort(welt):
    """Faengt: das Runner-Terminal oeffnet weiter am festen Hauptordner."""
    welt.mp.delenv("KS_MAIN_ROOT", raising=False)
    welt.mp.delenv("MAIN_ROOT", raising=False)
    welt.mp.setenv("KS_SYSTEM_ORT", str(welt.tmp))
    assert welt.anmelden() == 0
    [anlegen] = welt.angelegt()
    ort = str(welt.tmp).replace("\\", "/")
    assert anlegen[3] == f"path:{ort}/Bau_System"


# ---------------------------------------------------------------- GL-27 T1-T11
# Fehler und Rueckverfolgung: Plan GL-27 Testliste T1-T11; echte Sperre im main-Ablauf.
# Nur Systemgrenzen ersetzt; kein echtes Boot/Prometheus/Orca, kein echtes Schlafen.


def _sperre_ein(welt, laufzeit=600, last=1.0):
    if welt.echte_lastsperre is not None:
        welt.mp.setattr(hr, "_lastsperre", welt.echte_lastsperre)
    fragen = []

    def laufzeit_lesen():
        fragen.append("laufzeit")
        return laufzeit

    def messen():
        fragen.append("messung")
        return last

    welt.mp.setattr(hr, "_laufzeit_seit_boot_s", laufzeit_lesen, raising=False)
    welt.mp.setattr(hr, "_messung_auslastung_g", messen, raising=False)
    welt.status([_status(reachable=False), _status()])
    return fragen


def _sperre_ergebnis(welt, startet, grund):
    assert welt.anmelden() == 0
    assert len([a for a in welt.aufrufe() if a == ["open"]]) == int(startet)
    assert len(welt.angelegt()) == int(startet)
    assert welt.warten == []
    ereignis = "anmelden_sperre_ende" if startet else "anmelden_zurueckgestellt"
    [zeile] = [z for z in welt.zeilen() if z["ereignis"] == ereignis]
    assert zeile["grund"] == grund
    return zeile


def test_sperre_orca_bereit_kein_messen(welt):
    fragen = _sperre_ein(welt, 100)
    welt.status([_status()])
    _sperre_ergebnis(welt, True, "bereit")
    assert fragen == []


def test_sperre_laufzeit_unbekannt_start(welt):
    fragen = _sperre_ein(welt, None)
    _sperre_ergebnis(welt, True, "unbekannt")
    assert fragen == ["laufzeit"]


def test_sperre_unter_mindestwartezeit(welt, capsys):
    # T3: faengt Start im Lastberg-Anlauf, nicht nur eine fehlende Funktion.
    fragen = _sperre_ein(welt, 200)
    _sperre_ergebnis(welt, False, "mindestwartezeit")
    assert fragen == ["laufzeit"]
    assert len(capsys.readouterr().out.splitlines()) == 1


@pytest.mark.parametrize("laufzeit,startet", [(1197, False), (1199, False),
                                               (1200, True), (1497, True)])
def test_sperre_ab_u_start_trotz_last(welt, laufzeit, startet):
    fragen = _sperre_ein(welt, laufzeit)
    _sperre_ergebnis(welt, startet, "laufzeit" if startet else "last")
    assert fragen == (["laufzeit"] if startet else ["laufzeit", "messung"])


@pytest.mark.parametrize("laufzeit", [300, 600])
def test_sperre_last_hoch_zurueckgestellt(welt, laufzeit, capsys):
    # T5: faengt Start mitten im Lastberg und blockierende Mess-Schleifen.
    fragen = _sperre_ein(welt, laufzeit)
    assert _sperre_ergebnis(welt, False, "last")["messwert"] == 1.0
    assert fragen == ["laufzeit", "messung"]
    assert len(capsys.readouterr().out.splitlines()) == 1


@pytest.mark.parametrize("last,startet", [(0.01, True), (0.79, True),
                                          (0.8, False), (0.94, False)])
def test_sperre_schwelle_grenzwerte(welt, last, startet):
    fragen = _sperre_ein(welt, 600, last)
    zeile = _sperre_ergebnis(welt, startet, "ruhig" if startet else "last")
    assert zeile["messwert"] == last
    assert fragen == ["laufzeit", "messung"]


def test_sperre_prometheus_weg_unbekannt_start(welt):
    fragen = _sperre_ein(welt, 600, None)
    _sperre_ergebnis(welt, True, "unbekannt")
    assert fragen == ["laufzeit", "messung"]


@pytest.mark.parametrize("antwort,erwartet", [
    ({"status": "success", "data": {"result": [{"value": [1, "0.97"]}]}}, 0.97),
    ({"status": "success", "data": {"result": []}}, None),
    ({}, None), ([], None), ({"data": []}, None),
    ({"status": "success", "data": {"result": [None]}}, None),
    ({"status": "success", "data": {"result": [{"value": [1]}]}}, None),
    ({"status": "success", "data": {"result": [{"value": [1, "NaN"]}]}}, None),
    (b"kein JSON", None), (OSError("weg"), None), (TimeoutError("spaet"), None),
])
def test_messung_auslastung_aus_antwort(monkeypatch, antwort, erwartet):
    import io
    import urllib.parse
    aufrufe = []

    def oeffnen(adresse, **kwargs):
        aufrufe.append((adresse, kwargs))
        if isinstance(antwort, Exception):
            raise antwort
        return io.BytesIO(antwort if isinstance(antwort, bytes) else json.dumps(antwort).encode())

    monkeypatch.setattr(hr.urllib.request, "urlopen", oeffnen)
    assert hr._messung_auslastung_g() == erwartet
    [(adresse, kwargs)] = aufrufe
    url = urllib.parse.urlsplit(adresse)
    assert url.hostname == "127.0.0.1" and url.path == "/api/v1/query"
    assert urllib.parse.parse_qs(url.query)["query"] == [
        'max_over_time((1 - rate(windows_logical_disk_idle_seconds_total{volume="%s"}[1m]))[1m:15s])'
        % Path(hr._systemorte().hauptordner).drive]
    assert kwargs == {"timeout": 2.0}


@pytest.mark.parametrize("fall", ["fehler", "leer"])
def test_messung_auslastung_laufwerk_nicht_bestimmbar_ohne_http(monkeypatch, fall):
    aufrufe = []

    def oeffnen(*args, **kwargs):
        aufrufe.append(args)
        raise AssertionError("kein HTTP-Aufruf ohne Laufwerk")

    def orte():
        if fall == "fehler":
            raise hr.RunnerFehler("Ort nicht bestimmbar")
        return SimpleNamespace(hauptordner="")

    monkeypatch.setattr(hr.urllib.request, "urlopen", oeffnen)
    monkeypatch.setattr(hr, "_systemorte", orte)
    assert hr._messung_auslastung_g() is None
    assert aufrufe == []


def test_sperre_status_fehler_zaehlt_als_nicht_bereit(welt):
    fragen = _sperre_ein(welt)
    welt.mp.setenv("FAKE_FEHLER", "status")
    # Last hoch beendet vor der unveraenderten Bereitschaftsschleife.
    _sperre_ergebnis(welt, False, "last")
    assert fragen == ["laufzeit", "messung"]
    [zeile] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_status_fehler"]
    assert "orca kaputt" in zeile["grund"]


def test_durchspiel_09_12(welt):
    fragen = _sperre_ein(welt, 297)
    welt.status([_status(reachable=False)] * 3 + [_status()])
    stand = {"laufzeit": 297, "last": 1.0}
    welt.mp.setattr(hr, "_laufzeit_seit_boot_s", lambda: stand["laufzeit"])
    welt.mp.setattr(hr, "_messung_auslastung_g", lambda: fragen.append(stand["last"]) or stand["last"])
    for laufzeit, last in [(297, 1.0), (597, 1.0), (897, 0.01)]:
        stand.update(laufzeit=laufzeit, last=last)
        assert welt.anmelden() == 0
        assert len(welt.angelegt()) == int(laufzeit == 897)
        assert len([a for a in welt.aufrufe() if a == ["open"]]) == int(laufzeit == 897)
    assert fragen == [1.0, 0.01]
    assert welt.warten == []
    assert [z["grund"] for z in welt.zeilen() if z["ereignis"] in
            ("anmelden_zurueckgestellt", "anmelden_sperre_ende")] == [
                "mindestwartezeit", "last", "ruhig"]


# W9.8 (2) / W9.10 (a): Fehler, naechste Tests und Grenzen siehe Bau-Brief.
# Nur Orca-Attrappe der Bestandsfixture; Prozess-Abfrage an der Systemgrenze ersetzt.
def _dauer_ein(welt, frei=True, laeuft=False):
    import herzschlag_dauer as hd
    if welt.echter_dauer_zweig is not None:
        welt.mp.setattr(hr, "_dauer_zweig", welt.echter_dauer_zweig)
    if frei:
        assert hd.sperre_setzen(False)  # KS_ABLAGE_ORDNER ist Wegwerf-Ablage der Welt.
    else:
        assert hd.sperre_setzen(True)
    welt.mp.setattr(hr, "_dauer_prozess_laeuft", lambda: laeuft, raising=False)
    welt.terminals([_terminal()])


def test_dauer_gesperrt_legt_nichts_an(welt):
    _dauer_ein(welt, frei=False)
    def verboten():
        pytest.fail("gesperrt darf keine Prozess-Abfrage laufen")
    welt.mp.setattr(hr, "_dauer_prozess_laeuft", verboten)
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert welt.aufrufe() == [["open"], ["status", "--json"], ["terminal", "list", "--json"]]
    assert welt.ereignisse() == ["anmelden_start", "anmelden_dauer_gesperrt"]


@pytest.mark.parametrize("connected,orphaned", [(True, False), (False, True)])
def test_dauer_terminal_und_prozess_da_legt_nichts_an(welt, connected, orphaned):
    _dauer_ein(welt, laeuft=True)
    welt.terminals([_terminal(), _terminal(title="KS-Herzschlag-Dauer",
                                         connected=connected, orphaned=orphaned)])
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert "anmelden_dauer_vorhanden" in welt.ereignisse()


def test_dauer_terminal_fehlt_legt_mit_schleife_an(welt):
    _dauer_ein(welt)
    assert welt.anmelden() == 0
    [anlegen] = welt.angelegt()
    assert anlegen[anlegen.index("--title") + 1] == "KS-Herzschlag-Dauer"
    befehl = anlegen[anlegen.index("--command") + 1]
    assert "herzschlag_dauer.py' schleife" in befehl
    assert "--since" not in befehl
    assert "anmelden_dauer_angelegt" in welt.ereignisse()
    assert welt.aufrufe().count(["terminal", "list", "--json"]) == 1


def test_dauer_befehl_setzt_orca_bin_und_nimmt_python_exe(tmp_path, monkeypatch):
    (tmp_path / "python.exe").touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pythonw.exe"))
    befehl = hr._dauer_befehl("C:\\O'rca\\orca.exe")
    assert "$env:KS_ORCA_BIN='C:\\O''rca\\orca.exe'; & '" in befehl
    assert "python.exe' -B '" in befehl
    assert "pythonw.exe" not in befehl


def test_dauer_terminal_ohne_prozess_laut_verwaist_und_neu(welt, capsys):
    _dauer_ein(welt)
    welt.terminals([_terminal(), _terminal(title="KS-Herzschlag-Dauer")])
    assert welt.anmelden() == 0
    assert len(welt.angelegt()) == 1
    assert "anmelden_dauer_verwaist" in welt.ereignisse()
    assert "anmelden_dauer_verwaist" in capsys.readouterr().err
    assert not any(a[:2] == ["terminal", "close"] for a in welt.aufrufe())


def test_dauer_prozess_abfrage_scheitert_laut_ohne_neuanlage(welt, capsys):
    _dauer_ein(welt)
    welt.terminals([_terminal(), _terminal(title="KS-Herzschlag-Dauer")])
    def fehler():
        raise hr.RunnerFehler("Dauer-Prozess-Abfrage kaputt")
    welt.mp.setattr(hr, "_dauer_prozess_laeuft", fehler)
    assert welt.anmelden() == 1
    assert welt.angelegt() == []
    assert "Dauer-Prozess-Abfrage kaputt" in capsys.readouterr().err
    assert welt.ereignisse()[-1] == "anmelden_fehler"


def _befehl64(befehl):
    return "BEFEHL64:" + base64.b64encode(befehl.encode("utf-8")).decode("ascii") + "\n"


# W9.12: faengt mehrzeilige und fremd kodierte Befehlszeilen sowie kaputtes
# Base64; Systemgrenze ist subprocess.run, Auswertung bleibt echt.
def test_dauer_abfrage_mehrzeilige_befehlszeile(monkeypatch):
    import base64
    befehle = ['python.exe -c "print(1)\nprint(2)"',
               'pythonw.exe -B "C:\\ks\\herzschlag_dauer.py" schleife']
    ausgabe = "".join("BEFEHL64:" + base64.b64encode(b.encode("utf-8")).decode("ascii")
                      + "\n" for b in befehle) + "ENDE\n"
    monkeypatch.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout=ausgabe, stderr=""))
    assert hr._dauer_prozess_laeuft() is True


def test_dauer_abfrage_nicht_utf8_ausgabe(monkeypatch):
    import base64
    # Ungueltiges UTF-8 innerhalb des ASCII-Transports wird ersetzt, nicht geworfen.
    roh = b'python.exe herzschlag_dauer.py schleife --text \xfa'
    ausgabe = "BEFEHL64:" + base64.b64encode(roh).decode("ascii") + "\nENDE\n"

    def run(*args, **kwargs):
        assert kwargs["encoding"] == "ascii"
        assert kwargs["errors"] == "strict"
        return SimpleNamespace(returncode=0, stdout=ausgabe, stderr="")

    monkeypatch.setattr(hr.subprocess, "run", run)
    assert hr._dauer_prozess_laeuft() is True


@pytest.mark.parametrize("nutzlast", ["%%%", "YQ", "YQ==!", "\u00fa", ""])
def test_dauer_abfrage_kaputtes_base64_ist_fehler(monkeypatch, nutzlast):
    monkeypatch.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout="BEFEHL64:" + nutzlast + "\nENDE\n", stderr=""))
    with pytest.raises(hr.RunnerFehler, match="Prozess-Abfrage"):
        hr._dauer_prozess_laeuft()


# Betroffene Stellen und Abhaengigkeiten (W9 Scheibe 11):
# PROZESS_FRAGE_DAUER -> _dauer_prozess_laeuft -> _dauer_zweig;
# _log -> herzschlag_runner.jsonl; Tests hier, Doku 16_herzschlag.md.
# Andere Funktionen/Timeouts/Sperre: nicht betroffen; weitere Schreiber: leer.
# Verify RED: bisher bricht UNLESBAR:<pid> die erfolgreiche Abfrage ab.
@pytest.mark.parametrize("befehl,erwartet", [
    ("", False),
    (_befehl64("python.exe herzschlag_dauer.py schleife"), True),
])
# W9s12 Entscheid B: der BEFEHL:-Fall ist durch denselben Fall in BEFEHL64:-Form ersetzt.
def test_dauer_abfrage_unlesbar_wird_uebersprungen(welt, befehl, erwartet):
    welt.mp.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout="UNLESBAR:3832\n" + befehl + "UNLESBAR:3908\nENDE\n", stderr=""))
    assert hr._dauer_prozess_laeuft() is erwartet


def test_dauer_abfrage_unlesbar_protokolliert_pids(welt):
    welt.mp.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout="UNLESBAR:3832\nUNLESBAR:3908\nENDE\n", stderr=""))
    assert hr._dauer_prozess_laeuft() is False
    [zeile] = welt.zeilen()
    assert zeile["ereignis"] == "anmelden_dauer_unlesbar"
    assert zeile["pids"] == [3832, 3908]


@pytest.mark.parametrize("pid", ["", "abc", "12x", " 3832", "3832 ", "-1", "3.5", "\u0661"])
def test_dauer_abfrage_unlesbar_ohne_pid_ist_fehler(monkeypatch, pid):
    monkeypatch.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout=_befehl64("python.exe herzschlag_dauer.py lauf") + "UNLESBAR:"
        + pid + "\nENDE\n", stderr=""))
    with pytest.raises(hr.RunnerFehler, match="Prozess-Abfrage"):
        hr._dauer_prozess_laeuft()


def test_dauer_abfrage_skript_wirft_nicht_bei_null():
    skript = hr.PROZESS_FRAGE_DAUER[-1]
    assert "throw" not in skript
    assert "if ($null -eq $_.CommandLine) { 'UNLESBAR:' + $_.ProcessId }" in skript
    assert "'BEFEHL64:'" in skript
    assert "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_.CommandLine))" in skript
    assert skript.endswith("; 'ENDE'")


def test_dauer_prozess_abfrage_echter_weg(monkeypatch):
    auftraege = []
    stand = {"rc": 0, "out": _befehl64('"C:\\py\\python.exe" -B "C:\\ks\\herzschlag_dauer.py" schleife') + "ENDE\n"}
    def run(befehl, **kwargs):
        auftraege.append((befehl, kwargs))
        return SimpleNamespace(returncode=stand["rc"], stdout=stand["out"], stderr="")
    monkeypatch.setattr(hr.subprocess, "run", run)
    assert hr._dauer_prozess_laeuft() is True
    befehl, kwargs = auftraege[-1]
    assert befehl[:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
    assert "Get-CimInstance Win32_Process" in befehl[4]
    assert "Name -like 'python*'" in befehl[4]
    assert kwargs["timeout"] == hr.PROZESS_SEKUNDEN == 20
    assert kwargs.get("creationflags") == hr.verborgen_kwargs().get("creationflags")
    assert kwargs["stdin"] == hr.subprocess.DEVNULL
    for out in ("", _befehl64("python.exe herzschlag_dauer.py lauf"), "muell\nENDE\n", "ENDE\nENDE\n",
                "BEFEHL:python.exe herzschlag_dauer.py lauf\nENDE\n"):
        stand["out"] = out
        with pytest.raises(hr.RunnerFehler, match="Prozess-Abfrage"):
            hr._dauer_prozess_laeuft()
    stand.update(rc=1, out="")
    with pytest.raises(hr.RunnerFehler, match="endet mit 1"):
        hr._dauer_prozess_laeuft()
    for fehler in (FileNotFoundError("powershell"), hr.subprocess.TimeoutExpired("powershell", 20),
                   UnicodeDecodeError("utf-8", b"\xff", 0, 1, "Byte")):
        def kaputt(*a, **kw):
            raise fehler
        monkeypatch.setattr(hr.subprocess, "run", kaputt)
        with pytest.raises(hr.RunnerFehler, match="Prozess-Abfrage"):
            hr._dauer_prozess_laeuft()


@pytest.mark.parametrize("befehle,erwartet", [
    (["powershell.exe -Command Get-CimInstance herzschlag_dauer.py lauf"], False),
    (["python.exe anderer.py --text herzschlag_dauer.py lauf"], False),
    (["python.exe herzschlag_dauer.py lauf", "python.exe herzschlag_dauer.py lauf"], True),
    (["pythonw.exe -B herzschlag_dauer.py schleife"], True),
    (["python.exe herzschlag_dauer.py offene-laeufe"], False),
])
def test_dauer_prozess_abfrage_zaehlt_eigene_abfrage_nicht(monkeypatch, befehle, erwartet):
    monkeypatch.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout="".join(_befehl64(b) for b in befehle) + "ENDE\n", stderr=""))
    assert hr._dauer_prozess_laeuft() is erwartet


def test_dauer_befehl_traegt_worktrees_wurzel_aus_argument(welt):
    _dauer_ein(welt)
    assert welt.anmelden("--worktrees-wurzel", "C:\\ks\\Bau_System.worktrees") == 0
    [anlegen] = welt.angelegt()
    assert "$env:KS_WORKTREES_ROOT='C:\\ks\\Bau_System.worktrees';" in anlegen[anlegen.index("--command") + 1]
    assert "$env:KS_WORKTREES_ROOT='C:\\O''rdner';" in hr._dauer_befehl("orca", "C:\\O'rdner")


def test_dauer_befehl_ohne_wurzel_argument_bleibt_wie_zuvor(monkeypatch):
    monkeypatch.setattr(hr, "_schleifen_interpreter", lambda: Path("C:/py/python.exe"))
    monkeypatch.setattr(hr, "__file__", "C:/ks/herzschlag_runner.py")
    assert hr._dauer_befehl("orca") == (
        "$env:KS_ORCA_BIN='orca'; & 'C:\\py\\python.exe' -B 'C:\\ks\\herzschlag_dauer.py' schleife")


def test_dauer_leere_wurzel_aufruf_fehler(welt):
    with pytest.raises(SystemExit) as exc:
        welt.anmelden("--worktrees-wurzel", " ")
    assert exc.value.code == 2
    assert welt.ereignisse() == ["aufruf_fehler"]
    assert welt.aufrufe() == []


def test_dauer_importfehler_laut_gesperrt(welt, monkeypatch, capsys):
    import builtins
    echter_import = builtins.__import__
    def importieren(name, *args, **kwargs):
        if name == "herzschlag_dauer":
            raise ImportError("Test-Modul fehlt")
        return echter_import(name, *args, **kwargs)
    _dauer_ein(welt, frei=False)
    monkeypatch.setattr(builtins, "__import__", importieren)
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert welt.ereignisse()[-2:] == ["anmelden_dauer_sperre_fehler", "anmelden_dauer_gesperrt"]
    assert "Test-Modul fehlt" in capsys.readouterr().err


def test_dauer_lastsperre_ueberspringt_beide_zweige(welt):
    _dauer_ein(welt)
    welt.mp.setattr(hr, "_lastsperre", lambda args: False)
    assert welt.anmelden() == 0
    assert welt.aufrufe() == []
    assert welt.ereignisse() == ["anmelden_start"]


# ---------------------------------------------------------------- tote Terminals (#4835 W2)
# Fehler und Rueckverfolgung: Ticket #4835, Ziel "Ursache beheben (wer oeffnet sie, warum
# bleiben sie)", Schritt 2; Testliste T4835-1..6.
def _close_aufrufe(welt):
    return [a for a in welt.aufrufe() if a[:2] == ["terminal", "close"]]


def test_t4835_5a_dauer_lebend_und_prozess_schliesst_tote(welt):
    """T4835-5a: lebendes Dauer-Terminal + Dauer-Prozess laeuft + tote Dauer-Terminals ->
    tote geschlossen, lebendes nicht."""
    _dauer_ein(welt, laeuft=True)
    welt.terminals([_terminal(handle="term_lebt"),
                    _terminal(title=hr.TITEL_DAUER, handle="d_lebt"),
                    _terminal(title=hr.TITEL_DAUER, handle="d_tot1",
                              connected=False, orphaned=False),
                    _terminal(title=hr.TITEL_DAUER, handle="d_tot2",
                              connected=False, orphaned=True)])
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert _close_aufrufe(welt) == [
        ["terminal", "close", "--terminal", "d_tot1"],
        ["terminal", "close", "--terminal", "d_tot2"],
    ]
    [zeile] = [z for z in welt.zeilen()
               if z["ereignis"] == "anmelden_tote_terminals_geschlossen"]
    assert zeile["titel"] == hr.TITEL_DAUER
    assert zeile["anzahl"] == 2
    assert zeile["handles"] == ["d_tot1", "d_tot2"]


def test_t4835_5b_dauer_nur_tote_nach_neuanlage_geschlossen(welt):
    """T4835-5b: nur tote Dauer-Terminals, kein lebendes -> nach der Neuanlage geschlossen."""
    _dauer_ein(welt, laeuft=False)
    welt.terminals([_terminal(handle="term_lebt"),
                    _terminal(title=hr.TITEL_DAUER, handle="d_tot",
                              connected=False, orphaned=False)])
    assert welt.anmelden() == 0
    [anlegen] = welt.angelegt()
    assert anlegen[anlegen.index("--title") + 1] == hr.TITEL_DAUER
    assert _close_aufrufe(welt) == [["terminal", "close", "--terminal", "d_tot"]]
    [zeile] = [z for z in welt.zeilen()
               if z["ereignis"] == "anmelden_tote_terminals_geschlossen"]
    assert (zeile["titel"], zeile["anzahl"], zeile["handles"]) == (
        hr.TITEL_DAUER, 1, ["d_tot"])

