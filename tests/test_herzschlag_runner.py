"""Tests fuer scripts/herzschlag_runner.py (SYS-WORKER-01 #3119, W1).

Kein echtes Orca, kein echter Runner: `orca` ist ueber `--orca-bin` durch einen Aufzeichner
ersetzt; Status- und Terminal-Form stammen aus tests/fixtures/herzschlag_3119 (Kopie Beleg 3119-praxistest).
"""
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
TITEL = "KS-Herzschlag-Runner"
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
        # Prozess-Abfrage (W7a.3) standardmaessig auf Attrappe: nie echtes PowerShell. Vorgabe
        # "kein Prozess" (Alt-Verhalten); Tests setzen prozess_laeuft oder prozess_fehler.
        self.prozess_laeuft = False
        self.prozess_fehler = None
        self.prozess_fragen = 0
        self.prozess_ordner = None
        # GL-27: Alt-Tests behalten ihre Status-Reihenfolge; neue Tests aktivieren die Sperre.
        self.echte_lastsperre = getattr(hr, "_lastsperre", None)
        monkeypatch.setattr(hr, "_lastsperre", lambda args: True, raising=False)
        self.echte_prozess_abfrage = hr._runner_prozess_laeuft
        monkeypatch.setattr(hr, "_runner_prozess_laeuft", self._prozess_attrappe)
        self.status([_status()])
        self.terminals([])

    def _prozess_attrappe(self, ordner):
        self.prozess_fragen += 1
        self.prozess_ordner = ordner
        if self.prozess_fehler is not None:
            raise self.prozess_fehler
        return self.prozess_laeuft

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


# ---------------------------------------------------------------- Doppelstart


def test_vorhandener_verbundener_titel_startet_nichts(welt):
    welt.terminals([_terminal()])
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert welt.ereignisse() == ["anmelden_start", "anmelden_vorhanden"]
    assert welt.prozess_fragen == 0  # W7a.3: kein Titel-Problem, keine Prozess-Abfrage


# ---------------------------------------------------------------- Vorlage (W7a)


def test_gemessene_terminalliste_mit_runner_startet_nichts(welt):
    roh = (BELEGE / "orca_terminal_list.json").read_text(encoding="utf-8")
    (welt.tmp / "terminals.json").write_text(roh, encoding="utf-8")
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert "anmelden_vorhanden" in welt.ereignisse()


@pytest.mark.parametrize("connected, orphaned", [(True, True), (False, False), (False, True)])
def test_verwaister_oder_getrennter_titel_laut_und_neu(welt, capsys, connected, orphaned):
    # Angepasst fuer W7a.3: die Prozess-Abfrage (Attrappe, Vorgabe) liefert "kein Prozess",
    # deshalb gilt das Alt-Verhalten: genau eine Neuanlage, ohne grund="prozess".
    welt.terminals([_terminal(handle="term_alt", connected=connected, orphaned=orphaned)])
    assert welt.anmelden() == 0
    assert len(welt.angelegt()) == 1
    assert "anmelden_angelegt" in welt.ereignisse()
    assert not any(z.get("grund") == "prozess" for z in welt.zeilen())
    fehlerkanal = capsys.readouterr().err
    assert "WARNUNG" in fehlerkanal and "term_alt" in fehlerkanal
    [zeile] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_terminal_unbrauchbar"]
    assert (zeile["handle"], zeile["connected"], zeile["orphaned"]) == (
        "term_alt", connected, orphaned)
    assert welt.prozess_fragen == 1
    assert welt.prozess_ordner == Path(hr.RUN_CMD_VORGABE).parent


def test_verwaist_neben_verbundenem_startet_nichts(welt):
    welt.terminals([_terminal(handle="term_alt", orphaned=True), _terminal()])
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert "anmelden_terminal_unbrauchbar" in welt.ereignisse()
    assert welt.prozess_fragen == 0  # W7a.3: verbunden und nicht verwaist gewinnt


# ---------------------------------------------------------------- Prozess-Abfrage (W7a.3)


@pytest.mark.parametrize("connected, orphaned", [(True, True), (False, False), (False, True)])
def test_verwaist_prozess_laeuft_kein_neues_terminal(welt, capsys, connected, orphaned):
    """W7a.3 Test 1: verwaist/getrennt + Runner-Prozess laeuft (Attrappe liefert Pfad unter dem
    Runner-Ordner) → Exit 0, keine Neuanlage, `anmelden_vorhanden` mit grund="prozess"."""
    welt.terminals([_terminal(handle="term_alt", connected=connected, orphaned=orphaned)])
    welt.prozess_laeuft = True
    assert welt.anmelden() == 0
    assert welt.angelegt() == []
    assert "anmelden_terminal_unbrauchbar" in welt.ereignisse()
    [vorhanden] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_vorhanden"]
    assert vorhanden["grund"] == "prozess"
    assert "nichts angelegt" in capsys.readouterr().out
    assert welt.prozess_fragen == 1
    assert welt.prozess_ordner == Path(hr.RUN_CMD_VORGABE).parent


@pytest.mark.parametrize("fehler_grund", [
    "Prozess-Abfrage endet mit 1: (keine Ausgabe)",
    "Prozess-Abfrage (powershell.exe) ohne Antwort nach 20 s",
    "Prozess-Abfrage scheitert: FileNotFoundError: powershell.exe",
    "Prozess-Abfrage scheitert: UnicodeDecodeError: unlesbare Ausgabe",
])
@pytest.mark.parametrize("ohne_stderr", [False, True])
def test_prozess_abfrage_scheitert_laut_exit1_ohne_anlegen(welt, capsys, fehler_grund,
                                                          ohne_stderr):
    """W7a.3 Test 3: Abfrage scheitert → Exit 1, KEINE Neuanlage, Zeile `anmelden_fehler` mit
    Grund, Fehlerkanal gefuellt; auch mit sys.stderr = None (pythonw) kein AttributeError."""
    welt.terminals([_terminal(handle="term_alt", connected=False, orphaned=True)])
    welt.prozess_fehler = hr.RunnerFehler(fehler_grund)
    if ohne_stderr:
        welt.mp.setattr(sys, "stderr", None)
    assert welt.anmelden() == 1
    assert welt.angelegt() == []
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert fehler["grund"] == fehler_grund
    if not ohne_stderr:
        assert fehler_grund in capsys.readouterr().err


def test_prozess_abfrage_faehrt_echten_weg(welt, monkeypatch):
    """W7a.3 Tests 2 und 5 am echten Weg mit Attrappen-Subprocess: Befehlsliste, Timeout 20 s,
    verborgenes Fenster, zeilenweiser Pfadvergleich (anderer Ordner, leere Zeilen,
    Mehrfachtreffer, Groß-/Kleinschreibung) und die lauten Fehler-Faelle."""
    ordner = Path(hr.RUN_CMD_VORGABE).parent
    auftraege = []
    stand = {"rc": 0, "out": ""}

    def run(befehl, **kwargs):
        auftraege.append((befehl, kwargs))
        return SimpleNamespace(returncode=stand["rc"], stdout=stand["out"], stderr="")

    monkeypatch.setattr(hr.subprocess, "run", run)
    pruefer = welt.echte_prozess_abfrage

    stand["out"] = "PFAD:C:\\ks-runner\\herzschlag\\bin\\Runner.Listener.exe\nENDE\n"
    assert pruefer(ordner) is True
    befehl, kwargs = auftraege[-1]
    assert befehl[:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
    assert "Runner.Listener" in befehl[4]
    assert kwargs["timeout"] == hr.PROZESS_SEKUNDEN == 20
    assert kwargs.get("creationflags") == hr.verborgen_kwargs().get("creationflags")
    assert kwargs.get("stdin") == hr.subprocess.DEVNULL

    # Pfad aus einem anderen Ordner, anderem Laufwerk, leere Zeilen: kein Treffer → False.
    stand["out"] = "PFAD:C:\\ks-runner\\herzschlag2\\bin\\R.exe\nPFAD:D:\\x\\R.exe\nPFAD:\n\nENDE\n"
    assert pruefer(ordner) is False
    # Mehrfachtreffer: ein Pfad unter dem Ordner (hier in Groß-/Kleinschreibung) gewinnt.
    stand["out"] = "PFAD:C:\\sonstwo\\R.exe\nPFAD:C:\\KS-RUNNER\\Herzschlag\\bin\\R.exe\nENDE\n"
    assert pruefer(ordner) is True

    stand["rc"] = 1
    stand["out"] = ""
    with pytest.raises(hr.RunnerFehler, match="endet mit 1"):
        pruefer(ordner)

    def haengt(befehl, **kwargs):
        raise hr.subprocess.TimeoutExpired(befehl, 20)

    def fehlt(befehl, **kwargs):
        raise FileNotFoundError("powershell.exe")

    def unlesbar(befehl, **kwargs):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "unpassendes Byte")

    monkeypatch.setattr(hr.subprocess, "run", haengt)
    with pytest.raises(hr.RunnerFehler, match="ohne Antwort nach 20 s"):
        pruefer(ordner)
    monkeypatch.setattr(hr.subprocess, "run", fehlt)
    with pytest.raises(hr.RunnerFehler, match="scheitert: FileNotFoundError"):
        pruefer(ordner)
    monkeypatch.setattr(hr.subprocess, "run", unlesbar)
    with pytest.raises(hr.RunnerFehler, match="scheitert: UnicodeDecodeError"):
        pruefer(ordner)


@pytest.mark.parametrize("ausgabe", [
    "Fehler\n",
    "Fehler\nENDE\n",
    "",
    "PFAD:\n",
    "PFAD:{pfad}\n",
    "PFAD:{pfad}\nFehler\nENDE\n",
    "PFAD:{pfad}\nENDE\nFehler\n",
    "ENDE\nENDE\n",
    "ENDE\nPFAD:{pfad}\n",
])
@pytest.mark.parametrize("ohne_stderr", [False, True])
def test_prozess_abfrage_formatfehler_verhindert_neuanlage(welt, monkeypatch, ausgabe,
                                                          ohne_stderr):
    """Dekodierbarer Muell/Abbruch ist kein Negativbefund, auch nach einem Treffer nicht.

    Naechster Test: test_prozess_abfrage_faehrt_echten_weg prueft nur Dekodierfehler;
    hier muss der echte Parser bis main() Fehler protokollieren und Neuanlage verhindern.
    """
    ordner = welt.tmp / "runner"
    ausgabe = ausgabe.format(pfad=ordner / "bin" / "Runner.Listener.exe")
    welt.terminals([_terminal(connected=False, orphaned=True)])
    echter_run = hr.subprocess.run

    def run(befehl, **kwargs):
        if befehl[0] == "powershell.exe":
            return SimpleNamespace(returncode=0, stdout=ausgabe, stderr="")
        return echter_run(befehl, **kwargs)  # Nur die vorhandene Orca-Attrappe.

    monkeypatch.setattr(hr.subprocess, "run", run)
    monkeypatch.setattr(hr, "_runner_prozess_laeuft", welt.echte_prozess_abfrage)
    with pytest.raises(hr.RunnerFehler, match="Prozess-Abfrage"):
        hr._runner_prozess_laeuft(ordner)
    if ohne_stderr:
        monkeypatch.setattr(sys, "stderr", None)
    assert welt.anmelden("--run-cmd", str(ordner / "run.cmd")) == 1
    assert welt.angelegt() == []
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert "Prozess-Abfrage" in fehler["grund"]
    assert "anmelden_vorhanden" not in welt.ereignisse()


@pytest.mark.parametrize("formatvorlage, erwartet", [
    ("PFAD:{pfad}\r\nENDE\r\n", True),
    ("ENDE\n", False),
    ("\nPFAD:\n\nENDE\n\n", False),
])
def test_prozess_abfrage_gueltiges_format(welt, monkeypatch, formatvorlage, erwartet):
    """Anders als der Bestands-Test: ENDE allein und leerer PFAD sind gueltig negativ."""
    ordner = welt.tmp / "runner"
    ausgabe = formatvorlage.format(pfad=ordner / "bin" / "Runner.Listener.exe")
    monkeypatch.setattr(hr.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout=ausgabe, stderr=""))
    assert welt.echte_prozess_abfrage(ordner) is erwartet


def test_pfad_unter_ordner_reine_funktion():
    """W7a.3 Test 5: Prefix mit Trennzeichen am Ende, leere Zeilen, Groß-/Kleinschreibung."""
    ordner = Path(r"C:\ks-runner\herzschlag")
    unter = r"C:\ks-runner\herzschlag\bin\Runner.Listener.exe"
    assert hr._pfad_unter_ordner("  " + unter + "  ", ordner)  # Leeraum drumherum
    assert hr._pfad_unter_ordner(r"C:\KS-RUNNER\HERZSCHLAG\BIN\R.EXE", ordner)
    assert not hr._pfad_unter_ordner(r"C:\ks-runner\herzschlag2\bin\R.exe", ordner)
    assert not hr._pfad_unter_ordner(r"D:\ks-runner\herzschlag\bin\R.exe", ordner)
    assert not hr._pfad_unter_ordner("C:\\", ordner)
    assert not hr._pfad_unter_ordner("   ", ordner)
    assert not hr._pfad_unter_ordner("", ordner)
    assert not hr._pfad_unter_ordner(None, ordner)
    # Ordner mit Trennzeichen am Ende zaehlt genauso.
    assert hr._pfad_unter_ordner(unter, r"C:\ks-runner\herzschlag\\")


@pytest.mark.parametrize("eintrag", [
    {"title": TITEL, "orphaned": False},
    {"title": TITEL, "connected": True},
    {"title": TITEL, "connected": "true", "orphaned": False},
    {"handle": "ohne Titel"},
])
def test_terminal_abweichende_form_exit1(welt, eintrag):
    welt.terminals([eintrag])
    assert welt.anmelden() == 1
    assert welt.angelegt() == []


def test_fremde_titel_zaehlen_nicht(welt):
    welt.terminals([_terminal(title="Terminal 1"), _terminal(title=TITEL + "-alt")])
    assert welt.anmelden() == 0
    assert len(welt.angelegt()) == 1
    assert welt.prozess_fragen == 0  # W7a.3: kein Titel-Treffer, keine Prozess-Abfrage


def test_gekuerzte_terminalliste_verhindert_doppelstart(welt, capsys):
    (welt.tmp / "terminals.json").write_text(
        json.dumps({"result": {"terminals": [], "truncated": True}}), encoding="utf-8")
    assert welt.anmelden() == 1
    assert "gekuerzt" in capsys.readouterr().err
    assert welt.angelegt() == []


# ---------------------------------------------------------------- Schleifenbefehl


def test_schleifen_befehl_behaelt_python_exe(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\py\python.exe")
    befehl = hr._schleifen_befehl("R.cmd", 10)
    assert "'C:\\py\\python.exe'" in befehl
    assert "pythonw" not in befehl


def test_schleifen_befehl_nimmt_python_exe_neben_pythonw(tmp_path, monkeypatch):
    ordner = tmp_path / "py"
    ordner.mkdir()
    (ordner / "python.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(ordner / "pythonw.exe"))
    befehl = hr._schleifen_befehl("R.cmd", 10)
    assert "python.exe" in befehl
    assert "pythonw.exe" not in befehl


def test_schleifen_befehl_fehlendes_python_exe_laut_ohne_start(welt, tmp_path, monkeypatch):
    ordner = tmp_path / "py_leer"
    ordner.mkdir()
    monkeypatch.setattr(sys, "executable", str(ordner / "pythonw.exe"))
    with pytest.raises(hr.RunnerFehler, match="python.exe"):
        hr._schleifen_befehl("R.cmd", 10)
    assert welt.anmelden() == 1
    [fehler] = [z for z in welt.zeilen() if z["ereignis"] == "anmelden_fehler"]
    assert "python.exe" in fehler["grund"]
    assert welt.angelegt() == []


def test_schleife_startet_nach_ende_neu_und_protokolliert(welt):
    laeufe = []
    codes = iter([3, 0])
    run_cmd = welt.tmp / "R.cmd"
    run_cmd.touch()

    def lauf(befehl, **kwargs):
        assert not kwargs.get("creationflags", 0) & 0x08000000  # CREATE_NO_WINDOW
        laeufe.append(befehl)
        return SimpleNamespace(returncode=next(codes))

    def warte(sekunden):
        welt.warten.append(sekunden)
        if len(welt.warten) == 2:
            raise KeyboardInterrupt

    welt.mp.setenv("COMSPEC", "meine-cmd.exe")
    welt.mp.setattr(hr, "subprocess", SimpleNamespace(run=lauf))
    welt.mp.setattr(hr, "_warte", warte)
    assert hr.main(["schleife", "--run-cmd", str(run_cmd), "--pause", "5"]) == 0
    assert laeufe == [["meine-cmd.exe", "/c", str(run_cmd)]] * 2
    assert welt.warten == [5, 5]
    assert welt.ereignisse() == ["schleife_start", "lauf_start", "lauf_ende", "lauf_start",
                                 "lauf_ende", "schleife_ende"]
    assert [z["exit"] for z in welt.zeilen() if z["ereignis"] == "lauf_ende"] == [3, 0]


def test_schleife_startfehler_steht_im_protokoll(welt):
    run_cmd = welt.tmp / "R.cmd"
    run_cmd.touch()
    def lauf(befehl, **kwargs):
        raise FileNotFoundError("cmd fehlt")

    def warte(sekunden):
        raise KeyboardInterrupt

    welt.mp.setattr(hr, "subprocess", SimpleNamespace(run=lauf))
    welt.mp.setattr(hr, "_warte", warte)
    assert hr.main(["schleife", "--run-cmd", str(run_cmd)]) == 0
    [ende] = [z for z in welt.zeilen() if z["ereignis"] == "lauf_ende"]
    assert "FileNotFoundError" in ende["exit"]


@pytest.mark.parametrize("ist_ordner", [False, True])
def test_schleife_fehlende_startdatei_bricht_laut_ab(welt, capsys, ist_ordner):
    pfad = welt.tmp / "fehlt.cmd"
    if ist_ordner:
        pfad.mkdir()
    assert hr.main(["schleife", "--run-cmd", str(pfad)]) == 1
    assert str(pfad) in capsys.readouterr().err
    [zeile] = welt.zeilen()
    assert zeile["ereignis"] == "schleife_fehler" and str(pfad) in zeile["grund"]
    assert welt.warten == []


@pytest.mark.parametrize("argv, grund", [
    (["schleife", "--pause", "0"], "--pause"),
    (["anmelden", "--orca-bin", "orca", "--wartezeit", "0"], "--wartezeit"),
    (["anmelden", "--orca-bin", "orca", "--takt", "0"], "--takt"),
])
def test_ungueltige_werte_exit2_protokolliert_grund(welt, capsys, argv, grund):
    # Nachfolger von test_ungueltige_werte_exit2 (W7a Audit R1): prueft zusaetzlich die Protokollzeile.
    assert hr.main(argv) == 2
    [zeile] = welt.zeilen()
    assert zeile["ereignis"] == "aufruf_fehler"
    assert grund in zeile["grund"]
    assert grund in capsys.readouterr().err


@pytest.mark.parametrize("argv, grund", [
    (["schleife", "--pause", "0"], "--pause"),
    (["anmelden", "--orca-bin", "orca", "--wartezeit", "0"], "--wartezeit"),
    (["anmelden", "--orca-bin", "orca", "--takt", "0"], "--takt"),
])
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


def test_unbrauchbares_terminal_unter_pythonw_kein_attributeerror(welt):
    welt.terminals([_terminal(handle="term_alt", connected=False, orphaned=False)])
    welt.mp.setattr(sys, "stderr", None)
    assert welt.anmelden() == 0
    assert len(welt.angelegt()) == 1
    assert "anmelden_terminal_unbrauchbar" in welt.ereignisse()
    assert welt.prozess_fragen == 1  # W7a.3: Attrappe (kein Prozess) → Neuanlage wie bisher


def test_schleife_fehlende_startdatei_unter_pythonw_kein_attributeerror(welt):
    welt.mp.setattr(sys, "stderr", None)
    assert hr.main(["schleife", "--run-cmd", str(welt.tmp / "fehlt.cmd")]) == 1
    [zeile] = [z for z in welt.zeilen() if z["ereignis"] == "schleife_fehler"]
    assert "fehlt.cmd" in zeile["grund"]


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


@pytest.mark.parametrize("gesetzt", [False, True])
def test_schleife_gibt_jobs_das_arbeitsordner_dach_mit(welt, gesetzt):
    """Faengt: run.cmd (und damit der Job ohne wurzeln.py) kennt das Dach nicht; ein gesetzter
    Ort wird nicht ueberschrieben."""
    import wurzeln
    for name in ("KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES", "KS_SYSTEM_ORT"):
        welt.mp.delenv(name, raising=False)
    if gesetzt:
        welt.mp.setenv("KS_SYSTEM_ORT", str(welt.tmp))
    run_cmd = welt.tmp / "R.cmd"
    run_cmd.touch()
    umgebungen = []

    def lauf(befehl, **kwargs):
        umgebungen.append(kwargs["env"])
        return SimpleNamespace(returncode=0)

    def warte(sekunden):
        raise KeyboardInterrupt

    erwartet = None if gesetzt else wurzeln.systemorte().arbeitsordner_dach
    welt.mp.setattr(hr, "subprocess", SimpleNamespace(run=lauf))
    welt.mp.setattr(hr, "_warte", warte)
    assert hr.main(["schleife", "--run-cmd", str(run_cmd)]) == 0
    [env] = umgebungen
    assert env.get("KS_WORKTREES_ROOT") == erwartet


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
