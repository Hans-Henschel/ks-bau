"""W-TESTGATE-LASTSICHT-1: scripts/lastsicht.py — Startzaehlung, Export,
Ressourcen-Lesebefund und Startauskunft (Beispiele 1, 2, 6, 7, 8)."""
from __future__ import annotations

import ast
import http.client
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

_SCRIPTS = str(Path(__file__).resolve().parents[1] / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import lastsicht  # noqa: E402
import tor_metrik  # noqa: E402
from _ort_hilfe import PROBE_HAUPT  # noqa: E402


@pytest.mark.parametrize("prom,direkt,prozent,quelle", [
    (58.9, 100.0, 100.0, "psutil"), (50.0, 35.0, 50.0, "prometheus"),
    (35.0, 35.0, 35.0, "prometheus"), (None, 100.0, 100.0, "psutil"),
    (None, None, None, "keine"), (50.0, None, 50.0, "prometheus"),
    (float("nan"), 25.0, 25.0, "psutil"),
    (101.0, 25.0, 25.0, "psutil"),
    (50.0, float("inf"), 50.0, "prometheus"),
    (None, -1.0, None, "keine"), (None, True, None, "keine"),
])
def test_gl12_immer_beide_quellen_maximum(monkeypatch, prom, direkt, prozent, quelle):
    aufrufe = []
    def oeffner(url, timeout):
        aufrufe.append("prometheus")
        reihen = [] if prom is None else [
            {"metric": {"ks_wert": "host_cpu_prozent"}, "value": [1, prom]}]
        return io.BytesIO(json.dumps({"status": "success", "data": {"result": reihen}}).encode())
    def lesen():
        aufrufe.append("psutil")
        return direkt
    b = lastsicht.host_cpu_lesen(url="http://quelle", oeffner=oeffner, cpu_leser=lesen)
    assert aufrufe == ["prometheus", "psutil"]
    assert b["prozent"] == prozent and b["quelle"] == quelle
    assert "exporter_probe_alter_sekunden" in b["prometheus_befund"]
    if quelle == "keine":
        assert b["grund_prometheus"] and b["grund_psutil"]


def test_gl12_echtes_fenster_ueber_naht_ohne_schlafen(monkeypatch):
    import psutil
    intervalle = []
    def lesen(*, interval):
        intervalle.append(interval)
        return 100.0
    monkeypatch.setattr(psutil, "cpu_percent", lesen)
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", lambda **_: {
        "zustand": "unbekannt", "werte": {}, "grund": "Prometheus aus"})
    assert lastsicht.host_cpu_lesen()["prozent"] == 100.0
    assert intervalle == [lastsicht.CPU_FENSTER_SEKUNDEN] == [0.5]


@pytest.mark.parametrize("art", ["os", "psutil", "import"])
def test_gl12_beide_fehler_bleiben_sichtbar(monkeypatch, art):
    import psutil
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", lambda **_: {
        "zustand": "unbekannt", "werte": {}, "grund": "Prometheus aus"})
    def aus():
        if art == "os":
            raise OSError("psutil kaputt")
        raise psutil.AccessDenied(msg="psutil kaputt")
    if art == "import":
        monkeypatch.setitem(sys.modules, "psutil", None)
    b = lastsicht.host_cpu_lesen(cpu_leser=aus)
    assert b["prozent"] is None and b["quelle"] == "keine"
    assert b["grund_prometheus"] == "Prometheus aus"
    assert ("nicht importierbar" if art == "import" else "psutil kaputt") in b["grund_psutil"]


@pytest.mark.parametrize("fehler", [
    http.client.IncompleteRead(b"abgebrochen", 100),
    http.client.BadStatusLine("kaputte Statuszeile"),
])
def test_gl12_http_abbruch_verliert_direktquelle_nicht(fehler):
    aufrufe = []

    class Antwort(io.BytesIO):
        def read(self, *args, **kwargs):
            raise fehler

    def oeffner(*args, **kwargs):
        aufrufe.append("prometheus")
        return Antwort()

    def cpu_lesen():
        aufrufe.append("psutil")
        return 20.0

    b = lastsicht.host_cpu_lesen(oeffner=oeffner, cpu_leser=cpu_lesen)
    assert aufrufe == ["prometheus", "psutil"]
    assert b["prozent"] == 20.0 and b["quelle"] == "psutil"
    assert b["prometheus_prozent"] is None
    assert type(fehler).__name__ in b["grund_prometheus"]
    assert b["prometheus_befund"]["zustand"] == "unbekannt"


def test_gl12_runtimefehler_direktquelle_verliert_prometheus_nicht():
    reihen = [{"metric": {"ks_wert": "host_cpu_prozent"}, "value": [1, "95"]}]

    def cpu_lesen():
        raise RuntimeError("Direktlesung fehlgeschlagen")

    b = lastsicht.host_cpu_lesen(
        oeffner=lambda *a, **k: _prom_antwort(reihen), cpu_leser=cpu_lesen)
    assert b["prozent"] == 95.0 and b["quelle"] == "prometheus"
    assert b["psutil_prozent"] is None
    assert "RuntimeError: Direktlesung fehlgeschlagen" in b["grund_psutil"]


def test_gl12_nicht_hashbarer_ks_wert_ist_ungueltig_psutil_laeuft():
    reihen = [{"metric": {"ks_wert": ["host_cpu_prozent"]}, "value": [1, "50"]}]
    b = lastsicht.host_cpu_lesen(
        oeffner=lambda *a, **k: _prom_antwort(reihen), cpu_leser=lambda: 95.0)
    assert b["prozent"] == 95.0 and b["quelle"] == "psutil"
    assert "ks_wert nicht als Text (list)" in b["grund_prometheus"]
    assert b["prometheus_befund"]["ungueltige_reihen"]


def test_gl12_prometheus_stufe_ausnahme_wird_grund_psutil_laeuft(monkeypatch):
    def kaputt(**_):
        raise TypeError("unhashable type: 'list'")
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", kaputt)
    b = lastsicht.host_cpu_lesen(cpu_leser=lambda: 95.0)
    assert b["prozent"] == 95.0 and b["quelle"] == "psutil"
    assert "TypeError: unhashable type" in b["grund_prometheus"]


def test_w3_gesamt_cpu_und_startauskunft_ohne_sperre():
    expr = dict(lastsicht._RESSOURCEN_TEILE)["host_cpu_prozent"]
    assert expr == '100 * (1 - avg(rate(windows_cpu_time_total{mode="idle"}[1m])))'
    assert "process" not in expr and "group" not in expr and "tests_python" not in expr
    assert "2026-11-05" in lastsicht.__doc__ and "Weg-Wahl der CI" in lastsicht.__doc__
    assert "Set-Starts" in lastsicht.__doc__
    assert "2026-11-20" in lastsicht.__doc__ and "7047707061" in lastsicht.__doc__
    r = lastsicht.startauskunft(ressourcen={"zustand": "unbekannt", "werte": {}})
    assert not any("sperr" in k or "freigabe" in k for k in r)
    assert "80 %" in r["grenze"] and "7047707061" in r["grenze"]
    assert any(r["grenze"] in z for z in lastsicht.startauskunft_zeilen(r))
    weg_code = (Path(_SCRIPTS) / "ci_testweg.py").read_text(encoding="utf-8")
    assert "tests_python_kerne" not in weg_code and "tests_baum_kerne" not in weg_code


def test_w3_z4_testaufrufer_lesen_keine_last_und_schlafen_nicht():
    """Der Aufrufer liest keine Last und schlaeft nicht; gewartet wird in startkoordination.anfragen."""
    verboten = {"startauskunft", "ressourcen_lesen", "vorstart_befund", "ci_testweg"}
    for name in ("ticket_sitzung.py", "welle_merge.py"):
        baum = ast.parse((Path(_SCRIPTS) / name).read_text(encoding="utf-8-sig"))
        for n in ast.walk(baum):
            if isinstance(n, ast.Call):
                funktion = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
                assert funktion not in verboten
        if name == "ticket_sitzung.py":
            tests = next(n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef) and n.name == "_tests_laufen")
            assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                           and n.func.attr in ("wait", "sleep") for n in ast.walk(tests))


@pytest.fixture(autouse=True)
def frischer_stand(monkeypatch):
    """Jeder Test beginnt mit leerem Prozess-Stand; kein atexit-Export aus Tests."""
    monkeypatch.setattr(lastsicht, "_stand", {})
    monkeypatch.setattr(lastsicht, "_exportiert", {})
    monkeypatch.setattr(lastsicht, "_kontext", {"set": None, "quelle": "nicht_gesetzt"})
    # GL-18: das Set wird sonst aus Umgebung/Ticket-Ordner abgeleitet; diese Tests
    # pruefen die Zaehlung, nicht die Ableitung (die steht in test_pclast_gl18.py).
    monkeypatch.setattr(lastsicht, "_set_aufloesen", lambda: None)
    monkeypatch.setattr(lastsicht, "_messer", None)
    monkeypatch.setattr(lastsicht, "_letzter_flush", time.monotonic())
    monkeypatch.setattr(lastsicht, "_atexit_registriert", True)


class _Handle:
    pid = 4242

    def __init__(self, wait_s):
        self._wait_s = wait_s

    def wait(self, timeout=None):
        time.sleep(self._wait_s)
        return 0


class _Uhr:
    """Injizierte monotone Uhr: jede Abfrage liefert den naechsten Stand."""

    def __init__(self):
        self.jetzt = 100.0

    def __call__(self):
        return self.jetzt


class _Prozess:
    """Steuerbare Popen-Attrappe (R1-Vertragsprobe): kein echter Start, keine
    Registrierung; die Uhr wird nur in communicate/__init__ weitergestellt."""

    def __init__(self, uhr, args, kw, *, start=0.0, lauf=0.0, rc=0, out=None, err=None,
                 fehler=None):
        uhr.jetzt += start
        self._uhr, self._lauf, self._rc = uhr, lauf, rc
        self.args, self.kw, self.pid, self.returncode = args, kw, 4711, None
        self._out, self._err, self._fehler = out, err, fehler
        self.aufrufe: list = []

    def __enter__(self):
        self.aufrufe.append("enter")
        return self

    def __exit__(self, *exc):
        self.aufrufe.append("exit")
        return False

    def communicate(self, input=None, timeout=None):
        self.aufrufe.append(("communicate", input, timeout))
        self._uhr.jetzt += self._lauf
        if self._fehler is not None:
            fehler, self._fehler = self._fehler, None
            raise fehler
        self.returncode = self._rc
        return self._out, self._err

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.aufrufe.append("wait")
        return self.returncode

    def kill(self):
        self.aufrufe.append("kill")
        self.returncode = -9


def test_startspanne_endet_bei_handle_nicht_bei_wait():
    """Beispiel 8: Startspanne = Aufruf bis Rueckkehr mit Handle; das spaetere
    wait() (Prozesslaufzeit) gehoert nicht dazu; genau ein Erfolg."""
    def popen(args, **kw):
        time.sleep(0.1)
        return _Handle(wait_s=0.6)

    proc = lastsicht.starte(popen, ["claude", "-p"], stdin=subprocess.PIPE)
    proc.wait()
    art = lastsicht.zusammenfassung()["arten"]["modell_cli"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (1, 1, 0)
    assert art["startspanne_anzahl"] == 1 and art["laufzeit_anzahl"] == 0
    # Windows-Uhrtakt ~16 ms: untere Grenze mit Abstand, obere weit unter wait().
    assert 0.06 <= art["startspanne_summe"] < 0.5


def test_startfehler_getrennt_und_weitergereicht():
    def popen(args, **kw):
        raise FileNotFoundError("kein claude")

    with pytest.raises(FileNotFoundError):
        lastsicht.starte(popen, ["claude"])
    art = lastsicht.zusammenfassung()["arten"]["modell_cli"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (1, 0, 1)


def _fabrik(uhr, gesehen, **verhalten):
    def popen(args, **kw):
        proc = _Prozess(uhr, args, kw, **verhalten)
        gesehen.append(proc)
        return proc
    return popen


def test_run_popen_startspanne_bis_handle_laufzeit_getrennt(monkeypatch):
    """R1 Punkt 7 / E: Rueckkehr der Fabrik (Startspanne) und Warten auf das
    Ende (Laufzeit) sind getrennt messbar und verschieden; genau ein Start.
    Vertrag: capture_output -> stdout/stderr=PIPE, text/encoding/cwd/env
    unveraendert an die Fabrik, timeout an communicate, Rueckgabe
    CompletedProcess(args, returncode, stdout, stderr)."""
    uhr = _Uhr()
    monkeypatch.setattr(lastsicht, "_uhr", uhr)
    gesehen: list = []
    ergebnis = lastsicht.run(_fabrik(uhr, gesehen, start=0.004, lauf=2.5, rc=3, out="aus",
                                     err="fehl"),
                             ["git", "status"], capture_output=True, text=True,
                             encoding="utf-8", cwd="x", env={"A": "1"}, timeout=5, check=False)
    assert isinstance(ergebnis, subprocess.CompletedProcess)
    assert (ergebnis.args, ergebnis.returncode, ergebnis.stdout, ergebnis.stderr) == (
        ["git", "status"], 3, "aus", "fehl")
    (proc,) = gesehen
    assert proc.kw == {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True,
                       "encoding": "utf-8", "cwd": "x", "env": {"A": "1"}}
    assert proc.aufrufe == ["enter", ("communicate", None, 5), "exit"]
    art = lastsicht.zusammenfassung()["arten"]["git"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (1, 1, 0)
    assert art["startspanne_anzahl"] == 1 and art["startspanne_summe"] == pytest.approx(0.004)
    assert art["laufzeit_anzahl"] == 1 and art["laufzeit_summe"] == pytest.approx(2.5)


def test_run_input_geht_an_communicate_und_stdin_pipe(monkeypatch):
    uhr = _Uhr()
    monkeypatch.setattr(lastsicht, "_uhr", uhr)
    gesehen: list = []
    lastsicht.run(_fabrik(uhr, gesehen, out=b"", err=None), ["git", "mktree"], input=b"x")
    assert gesehen[0].kw == {"stdin": subprocess.PIPE}
    assert gesehen[0].aufrufe[1] == ("communicate", b"x", None)
    with pytest.raises(ValueError, match="stdin and input"):
        lastsicht.run(_fabrik(uhr, gesehen), ["git"], input=b"x", stdin=subprocess.PIPE)
    with pytest.raises(ValueError, match="capture_output"):
        lastsicht.run(_fabrik(uhr, gesehen), ["git"], capture_output=True, stdout=None,
                      stderr=subprocess.PIPE)
    # Argument-Fehler vor dem Start sind kein Startversuch.
    assert len(gesehen) == 1
    assert lastsicht.zusammenfassung()["arten"]["git"]["versuche"] == 1


def test_run_check_und_timeout_vertrag_start_gelang(monkeypatch):
    uhr = _Uhr()
    monkeypatch.setattr(lastsicht, "_uhr", uhr)
    gesehen: list = []
    with pytest.raises(subprocess.CalledProcessError) as fehler:
        lastsicht.run(_fabrik(uhr, gesehen, rc=2, out="o", err="e"), ["git", "x"],
                      check=True, capture_output=True, text=True)
    assert (fehler.value.returncode, fehler.value.output, fehler.value.stderr) == (2, "o", "e")
    zeit = subprocess.TimeoutExpired(["git", "y"], 1)
    with pytest.raises(subprocess.TimeoutExpired) as abgelaufen:
        lastsicht.run(_fabrik(uhr, gesehen, lauf=1.0, fehler=zeit, out="rest", err=""),
                      ["git", "y"], timeout=1, capture_output=True, text=True)
    assert abgelaufen.value is zeit
    erwartet_kill = ["kill", ("communicate", None, None)] if lastsicht._WINDOWS else ["kill", "wait"]
    assert gesehen[1].aufrufe[2:4] == erwartet_kill
    art = lastsicht.zusammenfassung()["arten"]["git"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (2, 2, 0)
    assert art["laufzeit_anzahl"] == 2


@pytest.mark.parametrize("ausnahme", [FileNotFoundError("weg"), PermissionError("nein"),
                                      ValueError("kaputte Argumente")])
def test_run_startfehler_getrennt_und_unveraendert(ausnahme):
    def popen(args, **kw):
        raise ausnahme

    with pytest.raises(type(ausnahme)) as gefangen:
        lastsicht.run(popen, ["git", "log"], capture_output=True)
    assert gefangen.value is ausnahme
    art = lastsicht.zusammenfassung()["arten"]["git"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (1, 0, 1)
    assert art["startspanne_anzahl"] == 1 and art["laufzeit_anzahl"] == 0


def test_run_kodierfehler_im_warten_ist_gelungener_start(monkeypatch):
    uhr = _Uhr()
    monkeypatch.setattr(lastsicht, "_uhr", uhr)
    gesehen: list = []
    kaputt = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "kaputt")
    with pytest.raises(UnicodeDecodeError):
        lastsicht.run(_fabrik(uhr, gesehen, fehler=kaputt), ["git", "log"],
                      capture_output=True, text=True)
    assert "kill" in gesehen[0].aufrufe
    art = lastsicht.zusammenfassung()["arten"]["git"]
    assert (art["erfolg"], art["fehler"]) == (1, 0)


def test_beobachtungsfehler_maskiert_start_nicht(monkeypatch):
    """F: ein Fehler beim Buchen aendert weder Ergebnis noch Ausnahme."""
    def kaputt(*a, **k):
        raise RuntimeError("Buchung kaputt")

    monkeypatch.setattr(lastsicht, "_art", kaputt)
    uhr = _Uhr()
    gesehen: list = []
    ergebnis = lastsicht.run(_fabrik(uhr, gesehen, rc=0, out="ok"), ["git", "x"],
                             capture_output=True, text=True)
    assert ergebnis.stdout == "ok"

    def startfehler(args, **kw):
        raise FileNotFoundError("weg")

    with pytest.raises(FileNotFoundError):
        lastsicht.run(startfehler, ["git"])


def test_mehrere_wrapper_zaehlen_eine_os_operation_einmal():
    """Beispiel 8: ein Wrapper ueber einer bereits gemessenen Fabrik (gleiche
    OS-Operation) zaehlt genau einen Start; zwei echte Starts (Adapter + Modell)
    zaehlen zwei."""
    def innere_popen(args, **kw):
        return _Handle(0)

    def aeussere_popen(args, **kw):
        # verschachtelter Wrapper: dieselbe OS-Operation noch einmal gemessen
        return lastsicht.starte(innere_popen, args, **kw)

    lastsicht.starte(aeussere_popen, ["git", "rev-parse"])
    assert lastsicht.zusammenfassung()["arten"]["git"]["versuche"] == 1
    lastsicht.starte(innere_popen, [sys.executable, "scripts/cli_adapter.py", "run"])
    lastsicht.starte(innere_popen, ["claude", "-p"])
    arten = lastsicht.zusammenfassung()["arten"]
    assert arten["ks_werkzeug"]["versuche"] == 1 and arten["modell_cli"]["versuche"] == 1


def test_echter_kurzlebiger_start_und_startfehler_genau_einmal():
    """Beispiel 8 echt (kein Ready behauptet): ein kurzer echter python-Start
    zaehlt genau einmal mit Startspanne < Laufzeit-Ende; ein nicht vorhandenes
    Programm zaehlt als Startfehler."""
    ergebnis = lastsicht.run(subprocess.Popen, [sys.executable, "-c", "print(7)"],
                             capture_output=True, text=True)
    assert ergebnis.returncode == 0 and ergebnis.stdout.strip() == "7"
    with pytest.raises(OSError):
        lastsicht.run(subprocess.Popen, ["ks-gibt-es-nicht-r1"], capture_output=True)
    arten = lastsicht.zusammenfassung()["arten"]
    assert (arten["python"]["versuche"], arten["python"]["erfolg"]) == (1, 1)
    assert arten["python"]["laufzeit_anzahl"] == 1
    assert (arten["andere"]["versuche"], arten["andere"]["fehler"]) == (1, 1)


@pytest.mark.parametrize("befehl, art", [
    (["git", "-C", "x", "status"], "git"),
    (["C:/Program Files/Git/cmd/git.exe", "log"], "git"),
    ([sys.executable, "-m", "pytest", "-q"], "pytest"),
    ([sys.executable, "-E", "-c", "print(1)"], "python"),
    ([sys.executable, PROBE_HAUPT + "/scripts/befunde.py", "check"], "ks_werkzeug"),
    (["claude", "-p"], "modell_cli"),
    (["taskkill", "/T"], "andere"),
    ([], "andere"),
])
def test_art_aus_befehl_feste_menge(befehl, art):
    assert lastsicht.art_aus_befehl(befehl) == art
    assert lastsicht.art_aus_befehl(befehl) in lastsicht.ARTEN


def test_kurzlebiger_start_zwischen_scrapes_genau_ein_zaehler(tmp_path, monkeypatch):
    """Beispiel 8: ein Start, der vor dem naechsten Scrape endet, steht als
    Zaehler-Zuwachs im Textfile; ein zweiter Export addiert nur den Zuwachs."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    lastsicht.setze_kontext("set-x", quelle="test")
    uhr = _Uhr()
    gesehen: list = []
    lastsicht.run(_fabrik(uhr, gesehen), ["git", "status"])
    assert lastsicht.flush() is True
    assert lastsicht.flush() is True  # ohne neuen Start: kein Zuwachs
    lastsicht.run(_fabrik(uhr, gesehen), ["git", "status"])
    assert lastsicht.flush() is True
    text = (tmp_path / "ks_last_set-x.prom").read_text(encoding="ascii")
    assert 'ks_prozessstart_total{set="set-x",art="git",ergebnis="erfolg"} 2.0' in text
    assert 'ks_prozessstart_startspanne_anzahl_total{set="set-x",art="git"} 2.0' in text
    assert 'ks_prozessstart_laufzeit_anzahl_total{set="set-x",art="git"} 2.0' in text
    assert "nicht_erfasst" not in text  # R1: run-Stellen messen die Startspanne


def test_ohne_textfile_ordner_export_aus_und_sichtbar(monkeypatch):
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR", raising=False)
    lastsicht.run(_fabrik(_Uhr(), []), ["git", "status"])
    assert lastsicht.flush() is False
    zus = lastsicht.zusammenfassung()
    assert zus["export"].startswith("aus") and zus["set"] == "unbekannt"
    assert "nie 0" in zus["abdeckung"]


def test_labels_begrenzt_unbekannte_art_wird_andere(tmp_path, monkeypatch):
    """Beispiel 7: nur set/art/ergebnis aus festen Mengen."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    assert tor_metrik.schreibe_start_zaehler("set-y", {"frei-erfunden": {"erfolg": 1}})
    text = (tmp_path / "ks_last_set-y.prom").read_text(encoding="ascii")
    assert 'art="andere"' in text and "frei-erfunden" not in text
    assert tor_metrik.START_ARTEN == frozenset(lastsicht.ARTEN)


class _Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _prom_antwort(reihen):
    return _Antwort(json.dumps({"status": "success", "data": {"resultType": "vector",
                                                              "result": reihen}}).encode())


def test_ressourcen_eine_anfrage_mit_timeout_und_quelle():
    aufrufe = []

    def oeffner(adresse, timeout):
        aufrufe.append((adresse, timeout))
        return _prom_antwort([
            {"metric": {"ks_wert": "host_cpu_prozent"}, "value": [1000.0, "42.5"]},
            {"metric": {"ks_wert": "exporter_probe_zeit"}, "value": [1000.0, "990"]},
        ])

    befund = lastsicht.ressourcen_lesen(oeffner=oeffner)
    assert len(aufrufe) == 1 and aufrufe[0][1] == lastsicht.HTTP_TIMEOUT_SEKUNDEN == 2.0
    assert befund["zustand"] == "gelesen" and befund["werte"]["host_cpu_prozent"] == 42.5
    assert befund["exporter_probe_alter_sekunden"] == 10.0
    assert "je_set" not in befund  # GL-23 E1: die Je-Set-Maschinerie ist entfernt
    assert "tor_phase" not in lastsicht.ressourcen_abfrage()
    assert "ks_tor_" not in lastsicht.ressourcen_abfrage()
    assert "ram_frei_bytes" in befund["fehlende_werte"]  # fehlend sichtbar, nicht 0


@pytest.mark.parametrize("fehler", [TimeoutError("zu langsam"), OSError("verweigert")])
def test_ressourcen_timeout_heisst_unbekannt(fehler):
    def oeffner(adresse, timeout):
        raise fehler

    befund = lastsicht.ressourcen_lesen(oeffner=oeffner)
    assert befund["zustand"] == "unbekannt" and befund["werte"] == {}
    assert type(fehler).__name__ in befund["grund"]


# --- R3 A1: Halterquelle fehlend != unlesbar (echter Reader, echte Dateien) ----

# --- R3 A2: Export genau einmal unter konkurrierendem flush -------------------

def _export_attrappe(monkeypatch, *, ergebnisse):
    """Ersetzt tor_metrik.schreibe_start_zaehler: der erste Aufruf meldet sich
    (``drin``) und wartet auf ``weiter``; Ergebnisse je Aufruf vorgegeben."""
    import threading
    drin, weiter = threading.Event(), threading.Event()
    aufrufe: list = []

    def schreibe(set_id, delta):
        aufrufe.append(json.loads(json.dumps(delta)))
        if len(aufrufe) == 1:
            drin.set()
            assert weiter.wait(10), "Barrier nicht freigegeben"
        ergebnis = ergebnisse[len(aufrufe) - 1]
        if isinstance(ergebnis, BaseException):
            raise ergebnis
        return ergebnis

    monkeypatch.setattr(tor_metrik, "schreibe_start_zaehler", schreibe)
    return drin, weiter, aufrufe


def _summe(aufrufe, feld="versuche"):
    return sum(d.get("git", {}).get(feld, 0) for d in aufrufe)


def test_r3_ueberlappende_flushs_exportieren_jeden_start_genau_einmal(tmp_path, monkeypatch):
    import threading
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    drin, weiter, aufrufe = _export_attrappe(monkeypatch, ergebnisse=[True, True, True])
    uhr = _Uhr()
    lastsicht.run(_fabrik(uhr, []), ["git", "status"])               # Start 1
    ergebnisse: dict = {}
    a = threading.Thread(target=lambda: ergebnisse.__setitem__("a", lastsicht.flush()))
    a.start()
    assert drin.wait(10)                                               # A steckt im Export
    # Neubuchung waehrend der Export-IO blockiert nicht (eigener Thread, Frist)
    buchung = threading.Thread(target=lambda: lastsicht.run(_fabrik(uhr, []), ["git", "log"]))
    buchung.start()
    buchung.join(10)
    assert not buchung.is_alive()                                      # Start 2 gebucht
    assert lastsicht._flush(warten=False) is False                     # kein Doppel-Export
    b = threading.Thread(target=lambda: ergebnisse.__setitem__("b", lastsicht.flush()))
    b.start()                                                          # wartet auf A
    weiter.set()
    a.join(10)
    b.join(10)
    assert ergebnisse == {"a": True, "b": True}
    assert len(aufrufe) == 2
    assert aufrufe[0]["git"]["versuche"] == 1 and aufrufe[1]["git"]["versuche"] == 1
    assert _summe(aufrufe) == 2 == lastsicht.zusammenfassung()["arten"]["git"]["versuche"]
    assert lastsicht.flush() is True and len(aufrufe) == 2             # nichts mehr offen
    assert lastsicht._exportiert["git"]["versuche"] == 2               # nie rueckwaerts


@pytest.mark.parametrize("fehlschlag", [False, OSError("Platte voll")])
def test_r3_fehlgeschlagener_export_bleibt_retryfaehig(tmp_path, monkeypatch, fehlschlag):
    import threading
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    drin, weiter, aufrufe = _export_attrappe(monkeypatch, ergebnisse=[fehlschlag, True])
    uhr = _Uhr()
    lastsicht.run(_fabrik(uhr, []), ["git", "status"])
    ergebnis: dict = {}
    a = threading.Thread(target=lambda: ergebnis.__setitem__("a", lastsicht.flush()))
    a.start()
    assert drin.wait(10)
    lastsicht.run(_fabrik(uhr, []), ["git", "status"])               # Buchung waehrend IO
    weiter.set()
    a.join(10)
    assert ergebnis["a"] is False and lastsicht._exportiert == {}      # nichts fortgeschrieben
    assert lastsicht.flush() is True                                   # Retry
    assert aufrufe[1]["git"]["versuche"] == 2                          # alter + neuer Zuwachs
    assert lastsicht.flush() is True and len(aufrufe) == 2             # danach nie doppelt


# --- R4 A1 (Audit 440fab128113): eine gemeinsame Halterautoritaet ------------

# --- R5 A1 (Audit 94fa38ce0826): bekannte Spiegelstoerung sichtbar -----------


def _testbaum_reihen(*, jetzt=1100, messzeit=1090, generation=1000, aktiv=1, runner_namen=("ks-mini-test-1", "ks-mini-test-2")):
    reihen = []
    for runner in runner_namen:
        for feld, value in dict(tests_baum_kerne=0.3, cpu_seconds=6.09375,
                                messzeit=messzeit, generation=generation,
                                aktiv=aktiv, vollstaendig=0).items():
            reihen.append({"metric": {"ks_wert": f"testbaum_{feld}", "instance": "host:9182",
                                       "runner": runner, "ursprung": "ci"},
                           "value": [jetzt, str(value)]})
    return reihen


def test_testbaum_separat_von_python_prozesssicht_und_hostformel():
    expr = dict(lastsicht._RESSOURCEN_TEILE)["host_cpu_prozent"]
    assert expr == '100 * (1 - avg(rate(windows_cpu_time_total{mode="idle"}[1m])))'
    befund = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(_testbaum_reihen()))
    assert befund["werte"]["tests_baum_kerne"] == 0.6
    assert befund["tests_baum_status"]["zustand"] == "unvollständig"
    assert len(befund["tests_baum_status"]["kanaele"]) == 2
    assert "tests_python_kerne" not in befund["werte"]
    assert "6.09375" in json.dumps(befund)  # Exakte CPU-s getrennt von Kernen.
    assert "instrumentierter Testbaum" in "\n".join(lastsicht.startauskunft_zeilen(
        lastsicht.startauskunft(ressourcen=befund)))


def test_testbaum_zeile_nennt_rechner_nur_bei_zahl():
    # Festlegung 6 (E5b, #4648). Faengt: die Zeile "instrumentierter Testbaum" zeigt eine Zahl ohne den Rechner
    # (instance), von dem sie stammt, oder nennt den Rechner auch bei "unbekannt".
    # Faengt nicht: ob der genannte Rechner der eigene ist.
    befund = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(
        _testbaum_reihen(runner_namen=("ks-mini-test-1", "ks-mini-test-2"))))
    zeile = next(z for z in lastsicht.startauskunft_zeilen(lastsicht.startauskunft(ressourcen=befund))
                 if "instrumentierter Testbaum" in z)
    assert "0.6 Kerne" in zeile and "host:9182" in zeile
    veraltet = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(
        _testbaum_reihen(messzeit=1069, runner_namen=("ks-mini-test-1", "ks-mini-test-2"))))
    zeile_unbekannt = next(z for z in lastsicht.startauskunft_zeilen(lastsicht.startauskunft(ressourcen=veraltet))
                           if "instrumentierter Testbaum" in z)
    assert "unbekannt" in zeile_unbekannt and "host:9182" not in zeile_unbekannt


# Fall "fehlt" (ein Runner fehlt) entfiel mit GL11-E2: ein einzelner Test-Runner je Rechner ist gueltig, siehe test_testbaum_runner_je_rechner_nach_namensquelle.
@pytest.mark.parametrize("defekt", ["stale", "generation", "pflichtfeld", "ungueltig"])
def test_testbaum_unbekannt_nie_null_oder_hostfallback(defekt):
    reihen = _testbaum_reihen()
    if defekt == "stale":
        reihen = _testbaum_reihen(messzeit=1069)
    elif defekt == "generation":
        reihen = _testbaum_reihen(generation=1090)
    elif defekt == "ungueltig":
        reihen = _testbaum_reihen(aktiv=2)
    else:
        reihen = [r for r in reihen if r["metric"]["ks_wert"] != "testbaum_messzeit"]
    befund = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(reihen))
    assert befund["tests_baum_status"]["zustand"] == "unbekannt"
    assert "tests_baum_kerne" not in befund["werte"]


def test_testbaum_ruhender_stand_kein_aktueller_laufbeleg():
    befund = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(
        _testbaum_reihen(jetzt=2000, messzeit=1090, aktiv=0)))
    assert befund["tests_baum_status"]["zustand"] == "unvollständig"
    assert "letzter veröffentlichter Stand" in befund["tests_baum_status"]["grund"]


def test_lastsicht_mini_paar_vollstaendig():
    befund = lastsicht.ressourcen_lesen(oeffner=lambda *a, **k: _prom_antwort(
        _testbaum_reihen(runner_namen=("ks-mini-test-1", "ks-mini-test-2"))))
    assert befund["tests_baum_status"]["zustand"] != "unbekannt"
    assert befund["werte"]["tests_baum_kerne"] == pytest.approx(0.6)


@pytest.mark.parametrize("namen, zustand", [
    (("ks-mini-test-1",), "unvollständig"),                          # ein einzelner Runner ist gueltig (GL11-E2)
    (("ks-mini-test-3", "ks-mini-test-4"), "unvollständig"),       # Mini-Paar
    (("ks-mini-test-4",), "unvollständig"),
    (("ks-mini-test-1", "ks-mini-test-3"), "unvollständig"),        # zwei Test-Runner, Grenze ist sechs (#4128)
    (("ks-mini-test-2", "ks-mini-test-3", "ks-mini-test-4"), "unvollständig"),  # drei Namen: noch unter der Grenze 6 (#4128)
    (("ks-fremd-1",), "unbekannt"),                          # Name nicht in der Quelle
    (("ks-mini-test-1", "ks-mini-test-2"), "unvollständig"),         # Mini-Paar (GL25-R1)
])
def test_testbaum_runner_je_rechner_nach_namensquelle(namen, zustand):
    befund = lastsicht.ressourcen_lesen(
        oeffner=lambda *a, **k: _prom_antwort(_testbaum_reihen(runner_namen=namen)))
    status = befund["tests_baum_status"]
    assert status["zustand"] == zustand
    if zustand == "unbekannt":
        assert "tests_baum_kerne" not in befund["werte"]
    else:
        assert befund["werte"]["tests_baum_kerne"] == pytest.approx(0.3 * len(namen))


@pytest.mark.parametrize("namen, zustand", [
    (("ks-mini-test-1", "ks-mini-test-2", "ks-mini-test-3", "ks-mini-test-4",
      "ks-mini-test-5", "ks-mini-test-6"), "unvollständig"),         # 6 Mini-Runner gueltig (#4128)
    (("ks-mini-test-1", "ks-mini-test-2", "ks-mini-test-3", "ks-mini-test-4",
      "ks-mini-test-5", "ks-mini-test-6", "ks-mini-test-7"), "unbekannt"),    # 7 > Grenze 6 (#4128)
])
def test_testbaum_mini_sechs_test_runner_grenze(namen, zustand, monkeypatch):
    # V7: Der siebte Name muss bekannt sein, damit die Anzahlgrenze statt des Namenfilters geprüft wird.
    monkeypatch.setattr(lastsicht.runner_namen, "NAMEN_TEST", lastsicht.runner_namen.NAMEN_TEST + ("ks-mini-test-7",))
    befund = lastsicht.ressourcen_lesen(
        oeffner=lambda *a, **k: _prom_antwort(_testbaum_reihen(runner_namen=namen)))
    status = befund["tests_baum_status"]
    assert status["zustand"] == zustand
    if zustand == "unbekannt":
        assert "tests_baum_kerne" not in befund["werte"]
    else:
        assert befund["werte"]["tests_baum_kerne"] == pytest.approx(0.3 * len(namen))


# --- Laufwerks-Filter aus der EINEN Quelle LAUFWERKE (#4205) -----------------

def test_t4205_2_datentraeger_warteschlange_filtert_genau_laufwerke(monkeypatch):
    """Faengt: der Datentraeger-Warteschlangen-Ausdruck blieb auf `[CG]` fest
    verdrahtet; ein neu ueberwachtes Laufwerk (D:) fehlte in der Lastsicht."""
    import wurzeln  # noqa: PLC0415
    # D: als System-Ort; Buchstaben sortiert, Zusatz dabei. Erwartung fest gepinnt statt aus der
    # Produktions-Konstante gebaut (Audit Runde 3, #4205); das Zusatz-Laufwerk G: ist als ausgewiesene
    # Restzeile im Register (Wurzel-Vertrag 7.2, Fuenfte Restzeile).
    monkeypatch.setattr(wurzeln, "systemorte",
                        lambda *a, **k: type("O", (), {"system_ort": "D:/x"})())
    erwartet = "CDG"
    abfrage = lastsicht.ressourcen_abfrage()
    assert 'windows_logical_disk_requests_queued{volume=~"[%s]:"}' % erwartet in abfrage
    assert lastsicht._LAUFWERKS_MARKE not in abfrage  # Platzhalter ist nie in der Anfrage (erst danach: Aufbau)
    # Ort ohne Laufwerksbuchstaben (POSIX): nur C: + Zusatz.
    monkeypatch.setattr(wurzeln, "systemorte",
                        lambda *a, **k: type("O", (), {"system_ort": "/srv/x"})())
    erwartet = "CG"  # fest gepinnt: C: plus das ausgewiesene Zusatz-Laufwerk G: (Audit Runde 3, #4205)
    abfrage = lastsicht.ressourcen_abfrage()
    assert 'windows_logical_disk_requests_queued{volume=~"[%s]:"}' % erwartet in abfrage
    assert lastsicht._LAUFWERKS_MARKE not in abfrage
