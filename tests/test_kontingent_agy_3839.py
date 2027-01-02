"""#3839 E10b: agy-Kontingent wird erkannt, gesperrt, im Smoke-Praxis-Lauf nicht
mehr gewaehlt und im Bericht als NICHT-PRUEFBAR gemeldet (kein ROT, nie GRUEN).

Naechster vorhandener Test: tests/test_modellwahl_w7_kontingent.py (opencode-
Kontingent-Kanal). Nur diese Datei faengt den agy-Kanal (stdout-`result.error`
"Individual quota reached", stderr `AGY_ERROR` mit RESOURCE_EXHAUSTED/429), den
Smoke-Ausschluss gesperrter Konten und den dritten Marken-Zustand.

Fixture-Text aus den Befund-Akten des echten Praxis-Laufs (2026-12-10; Wortlaut
1:1, ohne Home-Pfade und Zugangsdaten). Ersetzt wird nur an Systemgrenzen
(V4): Adapter-Aufruf, Zugangsliste, Sperr-Ordner (tmp_path), PATH-Sperrsuche.
Kein echter CLI-Aufruf.
"""
import json
import sys
import time
from types import SimpleNamespace

import pytest

import gegencheck as gc
import kontingent_stand
import model_registry as mr
import pruefer_rotation as pr
from scripts import orca_ticket as ot
from scripts import praxis_lauf as pl

_QUOTA_TEXT = ("Individual quota reached. Please upgrade your subscription to "
               "increase your limits. Resets in 109h35m40s.")
_AGY_ERROR_ZEILE = ('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): '
                    + _QUOTA_TEXT + '","status":"RESOURCE_EXHAUSTED",'
                    '"error_code":429,"code_kind":"http","retryable":true,'
                    '"error_id":"e21768e8-a381-4a86-a869-6bc4343c6ed3-1"}')
# Hans 2026-12-30 (#6084): Pruef-Fixture folgt Tabelle E, nicht einer festen Stufe;
# sonst scheitert die Hersteller-/Karten-Attrappe vor der Kontingent-Pruefung.
_AGY = ("agy", mr.startname("agy/gemini-4-neon-medium", aufgabe="pruefung"))
_SONNET = ("claude", "claude-sonnet-5-5")
_SHA = "a" * 40


def _finding(art="provider", text=_QUOTA_TEXT, stderr=_AGY_ERROR_ZEILE, cli="agy",
             model=_AGY[1], **extra):
    """Befund-Form wie im echten Praxis-Lauf (`_judge`): Adapter-Exit 1, `agy_result_error`."""
    f = {"cli": cli, "model": model, "adapter_exit": 1, "returncode": 1,
         "verdict": None, "raw_output": "", "note": "", "blockers": [],
         "abbruch_grund": "agy_result_error", "abbruch_beleg": "",
         "stderr_tail": stderr, "model_error": stderr,
         "strukturierter_fehler": True, "strukturierter_fehler_art": art,
         "strukturierter_fehler_text": text}
    f.update(extra)
    return f


# --- T1: Adapter typisiert den agy-Kontingent-Fehler als Anbieter-Fehler ---------- #

class _StromAttrappe:
    """Binaerer Lese-Strom; `closed` wird True, sobald `_spawn` ihn schliesst."""

    def __init__(self, stuecke=()):
        self._stuecke = list(stuecke)
        self.closed = False

    def read(self, n=-1):
        return self._stuecke.pop(0) if self._stuecke else b""

    def write(self, daten):
        return len(daten)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class _ProzessAttrappe:
    """Popen-Attrappe: stirbt, sobald stdout leergelesen und geschlossen ist."""

    pid = 4242
    returncode = None

    def __init__(self, stdout_bytes):
        self.stdin = _StromAttrappe()
        self.stdout = _StromAttrappe([stdout_bytes])
        self.stderr = _StromAttrappe()

    def poll(self):
        return 0 if self.stdout.closed else None

    def wait(self, timeout=None):
        self.returncode = 0
        return 0


def _spawn_agy(stdout_text):
    """Echter `ca._spawn`-Parser-Pfad (cli="agy") ueber eine Popen-Attrappe — kein
    Kindprozess, kein Import der schweren test_cli_adapter.py. Gibt (out, err, rc, puls, None)."""
    import adapter_puls
    import cli_adapter as ca
    proc = _ProzessAttrappe(stdout_text.encode("utf-8"))
    puls = adapter_puls.Puls()
    from unittest import mock
    with mock.patch.object(ca.subprocess, "Popen", lambda *a, **k: proc):
        out, err, rc = ca._spawn(["fake-agy", "-p"], "P", timeout=0,
                                 puls=puls, cli="agy")
    return out, err, rc, puls, None


def _agy_result(fehlertext):
    return json.dumps({"event": "result", "result": {
        "conversation_id": "", "status": "ERROR", "response": "",
        "error": fehlertext}})


def test_adapter_agy_quota_ist_provider():
    """Gefangener Fehler: die agy-Kontingent-Meldung wurde als lokaler Fehler
    verbucht (`strukturierter_fehler_art="local"`, Praxis-Log) -> kein Wechsel,
    kein Merker, der Folgelauf zog dasselbe leere Konto. Gegenprobe (gruen):
    agy "invalid model" bleibt local."""
    import adapter_puls
    import cli_adapter as ca
    ev = ca._agy_ereignis_aus_zeile(_agy_result(_QUOTA_TEXT))
    assert ev.kind == adapter_puls.KIND_PROVIDER_ERROR, ev.kind
    assert ev.source == adapter_puls.SOURCE_PROVIDER
    assert ev.ist_modellantwort() is False
    # Echte Verbuchung ueber den _spawn-Parser-Pfad (cli="agy"):
    out, _err, _rc, puls, _k = _spawn_agy(_agy_result(_QUOTA_TEXT) + "\n")
    assert out == ""                       # Fehler ist keine Modellantwort
    assert puls.lauf_strukturierter_fehler is True
    assert puls.strukturierter_fehler_art == "provider", puls.strukturierter_fehler_art
    assert "Individual quota reached" in puls.strukturierter_fehler_text
    # Gegenprobe: ein lokaler agy-Fehler bleibt local.
    lokal = _agy_result('invalid model selection (--model "x"): model x is not recognized')
    ev_lokal = ca._agy_ereignis_aus_zeile(lokal)
    assert ev_lokal.kind == adapter_puls.KIND_LOCAL_ERROR
    _o, _e, _r, puls_lokal, _k = _spawn_agy(lokal + "\n")
    assert puls_lokal.strukturierter_fehler_art == "local"


# --- T2/T3/T4: Wechsel-Fall, Anbieter-Absage, Merker ------------------------------ #

def test_wechsel_fall_agy_quota():
    """Gefangener Fehler: `ist_wechsel_fall`/`_ist_ersetzbar` griffen bei agy nie
    (art "local") -> kein Ersatz im Lauf. Gegenprobe: lokaler agy-Fehler bleibt
    kein Wechsel-Fall."""
    ja, grund = gc.ist_wechsel_fall(_finding())
    assert ja is True, grund
    assert gc._ist_ersetzbar(_finding())[:2] == (True, "konto")
    lokal = _finding(art="local", text="invalid model selection")
    assert gc.ist_wechsel_fall(lokal) == (False, "")
    assert gc._ist_ersetzbar(lokal)[0] is False


def test_anbieter_absage_agy_quota():
    """Gefangener Fehler: der Merker verlangte die opencode-Belegzeile
    (`level=ERROR` + `error.error=`); agy traegt `AGY_ERROR`+RESOURCE_EXHAUSTED,
    also wurde nie ein Merker geschrieben. Gegenproben: ohne belegte
    AGY_ERROR-Zeile kein Merker; lokaler agy-Fehler kein Merker; opencode
    unveraendert."""
    ja, beleg = gc.ist_anbieter_absage(_finding())
    assert ja is True
    assert "AGY_ERROR" in beleg and "RESOURCE_EXHAUSTED" in beleg
    assert gc.ist_anbieter_absage(
        _finding(stderr="error: Individual quota reached.")) == (False, "")
    assert gc.ist_anbieter_absage(
        _finding(art="local", text="invalid model")) == (False, "")
    opencode = {"cli": "opencode", "model": "openai/gpt-6.1-sol", "adapter_exit": 1,
                "returncode": 1, "strukturierter_fehler_art": "provider",
                "strukturierter_fehler_text": _QUOTA_TEXT,
                "abbruch_beleg": 'level=ERROR error.error="' + _QUOTA_TEXT + '"'}
    assert gc.ist_anbieter_absage(opencode)[0] is True


def test_merker_agy_konto_gedeckelt(tmp_path):
    """Gefangener Fehler: ohne Absage-Erkennung schrieb `_merke_kontingent_sperren`
    kein agy-Konto. Hier: Merker aufs Konto `agy`, Dauer aus dem Anbietertext
    (Resets in 109h35m40s = 394 540 s), ungekappt (#6084 W-MW-12c).
    Echte `merke_sperre` im Wegwerf-Ordner."""
    pfad = str(tmp_path / "sperren.json")
    jetzt = time.time()
    meldungen = []
    gc._merke_kontingent_sperren([_finding()], pfad=pfad, melder=meldungen.append,
                                 jetzt=jetzt)
    sperren = pr.lies_sperren(pfad, jetzt=jetzt)
    assert set(sperren) == {"agy"}, sperren
    assert sperren["agy"]["bis"] - jetzt == pytest.approx(394540, abs=1)
    assert sperren["agy"]["grund"] == "kontingent_erschoepft"
    assert any("KONTINGENT-SPERRE" in m for m in meldungen), meldungen


# --- Wahl und Bericht: gemeinsame Welt wie in tests/test_pruefer_wahl_t3291.py ----- #

@pytest.fixture
def welt(monkeypatch, tmp_path):
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(mr, "hersteller", lambda m: ({_AGY[1]: "google",
                                                       _SONNET[1]: "anthropic"}.get(m), "test"))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)   # kein echter PATH
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **k: None)  # Akten-Grenze
    # 6a: Kontoschutz ist Teil der einen Ordnung, keine nachgelagerte Sortierung.
    # Deshalb echten Sortierer benutzen; die Hersteller-/Karten-Grenzen sind ersetzt.
    monkeypatch.setattr(pr, "reihum", lambda roh, zuletzt: roh)
    return tmp_path


def _kandidaten(paare):
    return lambda: [{"cli": c, "model": m} for c, m in paare]


def _karte(paare):
    return lambda: {p: {"freigabe": {"pruefung"}, "basismodell": p[1]} for p in paare}


# --- T5 (#6084 W-MW-12c): alle Pruef-Arten lassen Merker-Konten hinten zu ------- #

def test_smoke_schliesst_gesperrtes_konto_aus(monkeypatch, welt):
    """#6084 W-MW-12c: Merker sind auch bei smoke nur Nachrang, kein Ausschluss."""
    bis = time.time() + 20 * 3600
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {
        "agy": {"bis": bis, "grund": "kontingent_erschoepft", "beleg": "t"}})
    paare = [_AGY, _SONNET]

    def wahl(art):
        meldungen, statistik = [], {}
        geordnet = gc.kandidaten_pruefer(
            "claude", kandidaten_fn=_kandidaten(paare), karte_fn=_karte(paare),
            rotation_pfad=str(welt / "rot.json"), melder=meldungen.append,
            pruef_art=art, statistik=statistik, freigabe_fn=lambda b, a: (True, ""))
        return geordnet, meldungen, statistik

    geordnet, meldungen, statistik = wahl("smoke")
    assert [(k["cli"], k["model"]) for k in geordnet] == [_SONNET, _AGY]
    zeile = next(m for m in meldungen if "HINTEN" in m and "agy" in m)
    assert meldungen.count(zeile) == 1
    assert "AUSFALL" not in zeile and "FEHLER" not in zeile
    assert statistik["kontingent_leer"] == []
    assert not statistik["ausgeschlossen"]

    geordnet_plan, meldungen_plan, _s = wahl("plan")
    assert {(k["cli"], k["model"]) for k in geordnet_plan} == {_AGY, _SONNET}
    assert not any("ausgeschlossen (smoke)" in m for m in meldungen_plan)
    geordnet_audit, _m, _s = wahl("audit")
    assert {(k["cli"], k["model"]) for k in geordnet_audit} == {_AGY, _SONNET}


# --- T6: gegencheck meldet "nicht pruefbar: Kontingent" maschinenlesbar ----------- #

def _cmd_check(monkeypatch, welt, capsys, paare, adapter=None, art="smoke"):
    prompt = welt / "prompt.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    aufrufe = []

    def run(cli, model, *a, **kw):
        aufrufe.append((cli, model))
        return adapter(cli, model)

    monkeypatch.setattr(gc, "run_adapter", run)
    args = SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=None,
        pruef_art=art, pruef_stufe=None, bau_modell=None,
        _kandidaten_fn=_kandidaten(paare), _freigabe_fn=lambda b, a: (True, ""),
        _karte_fn=_karte(paare), _rotation_pfad=str(welt / "rotation.json"))
    code = gc.cmd_check(args)
    out = capsys.readouterr()
    return code, json.loads(out.out), out.err, aufrufe


def test_gegencheck_meldet_nicht_pruefbar_kontingent(monkeypatch, welt, capsys):
    """Gefangener Fehler: fehlt die zweite Familie NUR wegen Kontingent, war das vom
    echten Pruefer-Fehler nicht zu unterscheiden. Hier: Feld `nicht_pruefbar:
    "kontingent"` im JSON-Bericht; der Exit-Code bleibt 1 (kein neuer Exit).
    Gegenproben: andere Ursachen setzen das Feld nicht."""
    bis = time.time() + 20 * 3600
    # #6084 W-MW-12c: Ausschluss braucht eine Leermessung, nicht den Merker.
    from test_kontingent_wahl import _stand, _zeile
    zeile = _zeile("Agy (Gemini)", reset_in_h=20)
    bis = kontingent_stand.zeitpunkt(zeile["reset"]).timestamp()
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(kontingent_stand, "lesen", lambda **kw: _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {
        "agy": {"bis": bis, "grund": "kontingent_erschoepft", "beleg": "t"}})
    code, bericht, _err, aufrufe = _cmd_check(
        monkeypatch, welt, capsys, [_AGY, _SONNET])
    assert code == gc.EX_RUN_ERROR and aufrufe == []
    assert bericht["exit_verdict"] == "LAUF-FEHLER"
    assert bericht["nicht_pruefbar"] == "kontingent"
    assert bericht["kontingent_bis"] == kontingent_stand.bis_kurz(kontingent_stand.merker_zeit(bis))
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    # Gegenprobe: gleicher Mangel ohne Sperre (nur ein Pruefer da) -> kein Feld.
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {})
    code, bericht, _err, aufrufe = _cmd_check(monkeypatch, welt, capsys, [_SONNET])
    assert code == gc.EX_RUN_ERROR and aufrufe == []
    assert "nicht_pruefbar" not in bericht, bericht
    # Gegenprobe: ausgeschlossenes Konto, aber auch MIT ihm waere nur eine Familie
    # da (kein zweiter freigegebener Pruefer) -> andere Ursache, kein Feld.
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {
        "agy": {"bis": bis, "grund": "kontingent_erschoepft", "beleg": "t"}})
    code, bericht, _err, _a = _cmd_check(monkeypatch, welt, capsys, [_AGY])
    assert code == gc.EX_RUN_ERROR
    assert "nicht_pruefbar" not in bericht, bericht


def test_gegencheck_kontingent_im_lauf_setzt_feld_nur_bei_kontingent(monkeypatch, welt, capsys):
    """Gefangener Fehler (Weg 2): faellt agy im LAUF aus und die Ersatz-Kette ist
    leer, endete der Bericht wie ein echter Pruefer-Fehler. Gegenprobe: ein
    lokaler agy-Fehler bleibt ein echter Fehler (kein Feld)."""
    def adapter(art, text, stderr):
        def run(cli, model):
            if cli == "agy":
                return {"cli": cli, "model": model, "adapter_exit": 1, "returncode": 1,
                        "raw_output": "", "stderr_tail": stderr,
                        "abbruch_grund": "agy_result_error", "strukturierter_fehler": True,
                        "strukturierter_fehler_art": art,
                        "strukturierter_fehler_text": text}
            return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                    "raw_output": "VERDIKT: GO\n", "error": ""}
        return run

    code, bericht, _err, aufrufe = _cmd_check(
        monkeypatch, welt, capsys, [_AGY, _SONNET],
        adapter=adapter("provider", _QUOTA_TEXT, _AGY_ERROR_ZEILE))
    assert set(aufrufe) == {_AGY, _SONNET}
    assert code == gc.EX_RUN_ERROR
    assert bericht["nicht_pruefbar"] == "kontingent"
    assert bericht["kontingent_bis"] not in ("", None)
    (welt / "rotation.json").unlink()      # Sperre des ersten Laufs nicht mitnehmen
    code, bericht, _err, _a = _cmd_check(
        monkeypatch, welt, capsys, [_AGY, _SONNET],
        adapter=adapter("local", "invalid model selection", "boom"))
    assert code == gc.EX_RUN_ERROR
    assert "nicht_pruefbar" not in bericht, bericht


# --- T7: praxis_lauf-Marke NICHT-PRUEFBAR ----------------------------------------- #

pytestmark_schwer = pytest.mark.schwer(
    warum_nicht_leichter="Echter Kindprozess belegt, dass Exit und stdout-Bericht des "
                         "gegencheck-Schritts zusammen gelesen werden.",
    zustaendig="#3839")


def _fake_gegencheck(bericht, exit_code=1, name="gegencheck"):
    """Echter Kindprozess: schreibt den Bericht auf stdout und endet mit `exit_code`."""
    code = ("import sys\nsys.stdout.write(%r)\nsys.stdout.flush()\nraise SystemExit(%d)\n"
            % (bericht + "\n", exit_code))
    return pl.Schritt(name, [sys.executable, "-c", code])


def _bericht(nicht_pruefbar=True, einzeilig=False):
    inhalt = {"findings": [{"cli": "agy", "adapter_exit": 1}], "exit_verdict": "LAUF-FEHLER"}
    if nicht_pruefbar:
        # #5871 E2: das Urteil faellt an den Befunden; "nicht pruefbar" braucht
        # eine belegte agy-Absage, das Feld allein reicht nicht mehr.
        inhalt["findings"] = [_finding()]
        inhalt.update(nicht_pruefbar="kontingent", kontingent_bis="2026-12-11 08:00")
    return json.dumps(inhalt) if einzeilig else json.dumps(inhalt, indent=2)


@pytestmark_schwer
@pytest.mark.parametrize("einzeilig", [False, True])
def test_praxis_lauf_marke_nicht_pruefbar(einzeilig):
    """Gefangener Fehler: jeder gegencheck-Exit != 0 wurde ROT mit Befund-Akte —
    Kontingent-Mangel ist aber kein Fehler. Hier: Schritt-Zeile "nicht pruefbar:
    Kontingent", Marke NICHT-PRUEFBAR, KEIN Befund. Gegenprobe: ohne Berichtsfeld
    bleibt es ROT mit Befund; ein ROT-Schritt daneben gewinnt immer."""
    kommentare, befunde = [], []
    ergebnis = pl.praxis_lauf(
        3839, [_fake_gegencheck(_bericht(einzeilig=einzeilig))], commit=_SHA, art="code",
        heute="2026-12-10", kommentar_fn=lambda *a: kommentare.append(a),
        befund_fn=lambda *a: befunde.append(a))
    assert not ergebnis.gruen and ergebnis.nicht_pruefbar
    assert befunde == []                    # NICHT-PRUEFBAR ist kein Befund
    assert len(kommentare) == 1             # Protokoll-Kommentar wie immer
    zeilen = kommentare[0][1].splitlines()
    assert zeilen[0] == f"PRAXIS-LAUF NICHT-PRUEFBAR commit={_SHA} datum=2026-12-10 art=code"
    assert "· nicht pruefbar: Kontingent" in zeilen[1] and "ROT" not in zeilen[1]
    assert pl.marke_lesen(kommentare[0][1]) == {
        "gruen": False, "nicht_pruefbar": True, "commit": _SHA,
        "datum": "2026-12-10", "art": "code"}
    # Gegenprobe: gleicher Exit ohne Berichtsfeld -> ROT mit genau einem Befund.
    k2, b2 = [], []
    rot = pl.praxis_lauf(
        3839, [_fake_gegencheck(_bericht(nicht_pruefbar=False))], commit=_SHA, art="code",
        heute="2026-12-10", kommentar_fn=lambda *a: k2.append(a),
        befund_fn=lambda *a: b2.append(a))
    assert not rot.gruen and not rot.nicht_pruefbar and len(b2) == 1
    assert k2[0][1].startswith("PRAXIS-LAUF ROT ")
    # Gegenprobe: ein ROT-Schritt neben NICHT-PRUEFBAR -> ROT (ROT gewinnt).
    k3, b3 = [], []
    gemischt = pl.praxis_lauf(
        3839, [_fake_gegencheck(_bericht()),
               pl.Schritt("probe", [sys.executable, "-c", "raise SystemExit(3)"])],
        commit=_SHA, art="code", heute="2026-12-10",
        kommentar_fn=lambda *a: k3.append(a), befund_fn=lambda *a: b3.append(a))
    assert not gemischt.nicht_pruefbar and len(b3) == 1
    assert k3[0][1].startswith("PRAXIS-LAUF ROT ")
    # Gegenprobe: der Bericht zaehlt nur beim Schritt `gegencheck`.
    k4, b4 = [], []
    fremd = pl.praxis_lauf(
        3839, [_fake_gegencheck(_bericht(), name="probe")], commit=_SHA, art="code",
        heute="2026-12-10", kommentar_fn=lambda *a: k4.append(a),
        befund_fn=lambda *a: b4.append(a))
    assert not fremd.nicht_pruefbar and len(b4) == 1


def _cli_welt(tmp_path, monkeypatch):
    """Nur Aufbau/Git-Grenze ersetzen; main, Schritte, Schreiben bleiben echt
    (Spiegel von `cli_welt` in tests/test_praxis_lauf.py)."""
    ticket = tmp_path / "3839"
    ticket.mkdir()
    basis = ticket / "_runtime"
    basis.mkdir()
    klon = basis / "3839"
    klon.mkdir()
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return "ticket/3839-test"
        return _SHA

    monkeypatch.setattr(pl, "_git", git)
    monkeypatch.setattr(pl, "_klon_anlegen", lambda *a, **k: (klon, basis, _SHA))
    return basis


@pytestmark_schwer
def test_praxis_main_nicht_pruefbar_kein_befund_und_versandfehler_wird_rot(
        tmp_path, monkeypatch, capsys):
    """Gefangene Fehler in `praxis_lauf.main()`: (a) NICHT-PRUEFBAR versendete einen
    Befund (`lauf_rot = not gruen`), (b) der Versandfehler-Pfad ersetzte nur die
    GRUEN-Kopfzeile und liess NICHT-PRUEFBAR stehen."""
    basis = _cli_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(pl, "schritte_fuer",
                        lambda *a, **k: [_fake_gegencheck(_bericht())])
    befunde = []
    monkeypatch.setattr(pl, "_kommentar", lambda *a, **k: None)
    monkeypatch.setattr(pl, "_befund", lambda nr, text, **kw: befunde.append(text))
    assert pl.main(["3839", "--kein-kommentar"]) == 1          # nie 0: kein GRUEN
    out = capsys.readouterr().out
    assert "PRAXIS-LAUF NICHT-PRUEFBAR" in out
    assert befunde == []                                         # (a)
    protokoll = (basis / "protokoll.txt").read_text(encoding="utf-8")
    marke = pl.marke_lesen(protokoll)
    assert marke["nicht_pruefbar"] is True and marke["gruen"] is False
    # (b) echter Versandfehler beim Protokoll -> Kopfzeile wird ROT.
    schreiben = pl._schreiben

    def protokoll_scheitert(pfad, text):
        if pfad.name == "protokoll.txt":
            raise OSError("Probe: Platte voll")
        schreiben(pfad, text)

    monkeypatch.setattr(pl, "_schreiben", protokoll_scheitert)
    assert pl.main(["3839", "--kein-kommentar", "--kein-befund"]) == 1
    out = capsys.readouterr().out
    assert "PRAXIS-LAUF ROT" in out
    assert "PRAXIS-LAUF NICHT-PRUEFBAR" not in out


# --- T8: Schliessen meldet NICHT-PRUEFBAR, Zweig-Belege bleiben hart -------------- #

def _schliess_naht(status, *, ungelandet=False):
    # V7: #5826 E1, Hans 2026-12-29: Git belegt Zweige auch bei nicht pruefbarer/roter Marke.
    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"
        assert args[:3] == ("issue", "view", 3839), args
        if args[-1] == "labels":
            return '{"labels": []}'
        assert args[-1] == "comments", args
        return json.dumps({"comments": [{
            "body": f"PRAXIS-LAUF {status} commit={_SHA} datum=2026-12-10 art=code",
            "createdAt": "2026-12-10T12:00:00Z"}]})

    def git(*args, **kw):
        # W17-1 wie main: log liefert keine sichtbare Abnahme-Landung.
        if args[0] == "log" or args == ("fetch", "origin", "main") or args == ("ls-remote", "--heads", "origin", "ticket/3839-*"):
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("branch", "--list", "ticket/3839-*", "--format=%(refname:short)"):
            return SimpleNamespace(stdout="ticket/3839-rest" if ungelandet else "", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor"):
            assert args[2] in (_SHA, "ticket/3839-rest") and args[3] == "origin/main", args
            return SimpleNamespace(stdout="", returncode=int(args[2] == "ticket/3839-rest"))
        pytest.fail(f"Unerwarteter Git-Aufruf: {args}")

    return SimpleNamespace(gh=gh, git=git, werkstuecke=lambda nr: [],
                           grundkopie_pfad=lambda projekt: "nicht-vorhandener-test-klon")


def test_schliessen_meldet_nicht_pruefbar_und_rot():
    """Status und Wiederholungs-Rat bleiben sichtbar, sperren ohne Landungs-Fund nicht."""
    # V7: #5826 E1, Hans 2026-12-29: NICHT-PRUEFBAR und ROT geben mit Hinweis frei.
    ok, text = ot.praxis_freigabe(_schliess_naht("NICHT-PRUEFBAR"), 3839)
    assert ok is True and "Hinweis" in text, text
    assert "Praxis-Lauf nicht pruefbar (Kontingent)" in text, text
    assert "Lauf wiederholen" in text and "praxis_lauf.py 3839" in text
    ok_rot, text_rot = ot.praxis_freigabe(_schliess_naht("ROT"), 3839)
    assert ok_rot is True and "Hinweis" in text_rot and "Marke rot" in text_rot


@pytest.mark.parametrize("status", ["NICHT-PRUEFBAR", "ROT"])
def test_marken_hinweis_verdeckt_ungelandeten_zweig_nicht(status):
    # V7: #5826 E1, Hans 2026-12-29: gleicher Marken-Zustand, harter Zweig-Fund sperrt weiter.
    ok, text = ot.praxis_freigabe(_schliess_naht(status, ungelandet=True), 3839)
    assert ok is False, text
    assert "ticket/3839-rest" in text and "traegt einen ungelandeten Commit" in text, text
    meldung = "Praxis-Lauf nicht pruefbar (Kontingent)" if status == "NICHT-PRUEFBAR" else "Marke rot"
    assert meldung in text, text


# --- Audit-Nachbesserung (Welle 3839-B2-fix) N1-N5 --------------------------------- #

def _agy_ausfall_und_zweiter(zweiter_text, agy_art="provider", agy_text=_QUOTA_TEXT,
                             agy_stderr=_AGY_ERROR_ZEILE):
    """agy faellt aus, der zweite Pruefer (Sonnet) liefert `zweiter_text`."""
    def adapter(cli, model):
        if cli == "agy":
            return {"cli": cli, "model": model, "adapter_exit": 1, "returncode": 1,
                    "raw_output": "", "stderr_tail": agy_stderr,
                    "abbruch_grund": "agy_result_error", "strukturierter_fehler": True,
                    "strukturierter_fehler_art": agy_art,
                    "strukturierter_fehler_text": agy_text}
        return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                "raw_output": zweiter_text, "error": ""}
    return adapter


@pytest.mark.parametrize("zweiter", ["VERDIKT: NO-GO\n", "ohne jedes Verdikt\n"])
def test_nicht_pruefbar_nicht_bei_no_go_des_anderen(monkeypatch, welt, capsys, zweiter):
    """Gefangener Fehler (Audit-Einwand 1): faellt ein Pruefer wegen Kontingent aus und
    der andere liefert NO-GO bzw. ein unparsbares Urteil, setzte der Bericht
    `nicht_pruefbar` und verdeckte den echten Befund. Ein auswertbares NO-GO/
    UNPARSBAR bleibt ROT (kein Feld). Gegenprobe: ein GO des anderen aendert am
    Feld nichts (siehe test_gegencheck_kontingent_im_lauf_...)."""
    code, bericht, _err, aufrufe = _cmd_check(
        monkeypatch, welt, capsys, [_AGY, _SONNET],
        adapter=_agy_ausfall_und_zweiter(zweiter))
    assert set(aufrufe) == {_AGY, _SONNET}
    assert code == gc.EX_RUN_ERROR
    assert "nicht_pruefbar" not in bericht, bericht


def test_nicht_pruefbar_nur_bei_kontingent_beleg(monkeypatch, welt, capsys):
    """Gefangener Fehler (Audit-Einwand 2): die Konto-Achse von `_ist_ersetzbar`
    uebernimmt auch billing/insufficient/rate limit; ohne Kontingent-Beleg (Anbieter-
    Kanal bzw. Kontingent-Grund) darf der Bericht nicht `nicht_pruefbar` sagen.
    Der WECHSEL bleibt auf der Konto-Achse erlaubt. Gegenprobe: derselbe Ausfall mit
    belegter AGY_ERROR-Zeile setzt das Feld."""
    billing = "billing error: insufficient credits on this account"
    f = _finding(text=billing, stderr="boom: " + billing)
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")           # Wechsel bleibt moeglich
    assert gc._nicht_pruefbar_nach_lauf([f]) is None
    assert gc._nicht_pruefbar_nach_lauf([_finding()]) is not None  # Gegenprobe: Beleg
    code, bericht, _err, _a = _cmd_check(
        monkeypatch, welt, capsys, [_AGY, _SONNET],
        adapter=_agy_ausfall_und_zweiter(
            "VERDIKT: GO\n", agy_text=billing, agy_stderr="boom: " + billing))
    assert code == gc.EX_RUN_ERROR
    assert "nicht_pruefbar" not in bericht, bericht


_NUR_STATUS_TEXT = "RESOURCE_EXHAUSTED: resource exhausted"
_NUR_429_ZEILE = 'AGY_ERROR: {"short_error":"x","error_code":429,"code_kind":"http"}'
_NUR_STATUS_ZEILE = ('AGY_ERROR: {"short_error":"resource exhausted",'
                     '"status":"RESOURCE_EXHAUSTED"}')


@pytest.mark.parametrize("stderr", [_NUR_STATUS_ZEILE, _NUR_429_ZEILE])
def test_resource_exhausted_ohne_quota_wort_wechselt(tmp_path, stderr):
    """Gefangener Fehler (Audit-Einwand 3): agy mit nur RESOURCE_EXHAUSTED bzw.
    error_code 429 (ohne Wort "quota") wurde im Adapter zwar `provider`, loeste aber
    weder Wechsel noch Merker aus (zwei verschiedene Signal-Mengen). Gegenprobe:
    lokaler agy-Fehler bleibt ohne Wechsel/Merker."""
    f = _finding(text=_NUR_STATUS_TEXT, stderr=stderr)
    assert "quota" not in (_NUR_STATUS_TEXT + stderr).lower()
    assert gc.ist_wechsel_fall(f)[0] is True
    assert gc.ist_anbieter_absage(f)[0] is True
    pfad = str(tmp_path / "sperren.json")
    jetzt = time.time()
    gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None, jetzt=jetzt)
    assert set(pr.lies_sperren(pfad, jetzt=jetzt)) == {"agy"}
    lokal = _finding(art="local", text="invalid model selection", stderr=stderr)
    assert gc.ist_wechsel_fall(lokal) == (False, "")
    assert gc.ist_anbieter_absage(lokal) == (False, "")


@pytest.mark.parametrize("fehlertext", [_QUOTA_TEXT, _NUR_STATUS_TEXT])
def test_adapter_bis_wechsel_agy_quota(tmp_path, fehlertext):
    """Gefangener Fehler (Audit-Einwand 4): T2 setzte `provider` selbst im Fixture.
    Hier der Weg Ende-zu-Ende ab agy-Rohausgabe (stdout-`result.error`, stderr
    `AGY_ERROR`): Adapter-Typisierung (`_spawn`) -> Befund -> Wechsel-Entscheidung ->
    Merker. Der Fall ohne Wort "quota" ist der rote; der echte Quota-Text sichert ab.
    Gegenprobe: "invalid model" bleibt local, ohne Wechsel."""
    stderr = _AGY_ERROR_ZEILE if fehlertext == _QUOTA_TEXT else _NUR_STATUS_ZEILE

    def befund(stdout_text):
        _o, _e, _rc, puls, _k = _spawn_agy(stdout_text + "\n")
        return _finding(art=puls.strukturierter_fehler_art,
                        text=puls.strukturierter_fehler_text, stderr=stderr)

    f = befund(_agy_result(fehlertext))
    assert f["strukturierter_fehler_art"] == "provider"
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
    assert gc.ist_anbieter_absage(f)[0] is True
    pfad = str(tmp_path / "sperren.json")
    gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None)
    assert set(pr.lies_sperren(pfad)) == {"agy"}
    lokal = befund(_agy_result('invalid model selection (--model "x")'))
    assert lokal["strukturierter_fehler_art"] == "local"
    assert gc.ist_wechsel_fall(lokal) == (False, "")


def test_wechsel_grund_nennt_eigenes_konto(monkeypatch, welt):
    """Gefangener Fehler (Audit-Log `wechsel_historie`; VORBEFUND aus 194ed80d14b,
    nicht aus e0e13773aa): die Schleifenvariable `grund` fuer ein uebersprungenes
    Reserve-Konto ("Konto agy gesperrt") ueberschrieb den Wechsel-Grund des
    ausgefallenen Pruefers in Meldung und `wechsel_historie`. Der Grund stammt aus
    dem eigenen Ausfall des ersetzten Pruefers."""
    reserve = [
        {"cli": "agy", "model": "agy/gemini-4-neon-low", "familie": "google",
         "konto": "agy"},
        {"cli": "commandcode", "model": "commandcode/deepseek/x", "familie": "deepseek",
         "konto": "commandcode"}]
    findings = [gc._judge(_agy_ausfall_und_zweiter("")(*_AGY)),
                gc._judge(_agy_ausfall_und_zweiter("VERDIKT: GO\n")(*_SONNET))]

    def runde(paare, efforts, nr, flag, plaetze=None, versuche=None):
        c, m = paare[0]
        return [{"cli": c, "model": m, "adapter_exit": 0, "returncode": 0,
                 "raw_output": "VERDIKT: GO\n", "error": ""}]

    meldungen = []
    _f, _v, historie = gc._ersatz_kette(
        "claude", [_AGY, _SONNET], [None, None], findings, reserve, runde,
        SimpleNamespace(pruef_art="smoke"), melder=meldungen.append)
    assert len(historie) == 1 and historie[0]["ersatz"]["cli"] == "commandcode"
    assert "gesperrt" not in historie[0]["grund"], historie[0]["grund"]
    assert "Kontingent" in historie[0]["grund"]
    assert not any("WECHSEL" in m and "gesperrt" in m for m in meldungen), meldungen
