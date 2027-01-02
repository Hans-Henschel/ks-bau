#!/usr/bin/env python3
"""Tests fuer scripts/gegencheck.py (W-NEU-ADAPTER-SLIM-1, das PRINZIP).

Adapter-Aufrufe gemockt (run_adapter) — KEINE echten CLI-Calls. Deckt:
  * Verdikt-Parser: "Gate: GO mit Auflage" => NO-GO; doppeltes Verdikt => letztes,
    ABER ein zaehlendes NO-GO vetot immer (W-NEU-GEGENCHECK-VERDIKT-2);
    kein Verdikt => None (unparsbar)
  * rc!=0 kippt ein GO auf 'unparsbar' (kein falsch-GO), NO-GO bleibt
  * Native-Normalisierung + Paarung
  * Exit-Vertrag (Praezedenz SECRET>LAUF-FEHLER>NO-GO>UNPARSBAR>GO):
    0=GO · 1=Lauf-Fehler · 2=NO-GO · 3=Secret · 4=unparsbar, plus JSON-Feld
    "exit_verdict" und die aufgeloeste argparse-Exit-2-Kollision

Lauffaehig ohne pytest:  python tests/test_gegencheck.py
"""
import re
import _thread
import contextlib
import errno
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import uuid
from unittest.mock import patch
from pathlib import Path

import pytest
import yaml

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import gegencheck as gc  # noqa: E402
import model_registry as mr  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_LAUFWERK  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein Fall startet einen echten Kindprozess, um Kommandozeile und Exit-Code von gegencheck.py zu messen; alle anderen laufen schon mit gemocktem Adapter im Prozess, ein Mock des Kindprozesses prueft den Exit-Vertrag nicht",
    zustaendig="SYS-NEU-ADAPTER-SLIM-1",
)

#: ECHTE `alle_kandidaten`-Referenz zur Modul-Import-Zeit: die Conftest-
#: Fixture `_isolate_pruefer_auswahl` stubbt sie suite-weit pro Test auf drei
#: Fixtur-Modelle (W5/S5.1). Wer die ECHTE Kette prueft (SYS-MODELLWAHL-01 W2),
#: reicht diese Referenz explizit als `kandidaten_fn` durch — dasselbe
#: Aufheben, das der Conftest-Kommentar dafuer vorsieht.
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten
# Vor der suite-weiten E9-Isolation sichern: #6053 prueft die echte
# Ticket-Aufloesung am Audit-Eingang, nur das Issue-System wird ersetzt.
_ECHTER_AUDIT_START = gc._audit_start


@pytest.mark.parametrize('grund', ['verteiler_konflikt', 'auftragsliste_fehlt'])
def test_verteiler_stoerung_ist_kein_pruefer_ausfall(monkeypatch, grund):
    import befunde
    akten = []
    monkeypatch.setattr(befunde, 'fuege_ausfall', lambda **kw: akten.append(kw))
    finding = {'adapter_exit': 1, 'returncode': 1, 'verdict': None,
               'abbruch_grund': grund, 'model': 'testmodell', 'note': grund}
    gc._ausfall_akten([finding])
    assert akten == []
    statistik = gc.ausfall_statistik([finding])
    assert statistik['s5_zaehler'] == 0
    assert statistik['s5_nenner'] == 0
    assert statistik['limit_ausfaelle'] == 0
    assert statistik['ausfallanteil'] is None


def test_6053_ausfall_kennung(monkeypatch, tmp_path):
    """Fehler: nackte Nummer und audit_ticket verschwinden als set-?."""
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    import befunde
    akten = []
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    finding = {"adapter_exit": 1, "returncode": 1, "verdict": None,
               "model": "probe", "note": "Pruefer-Ausfall"}
    gc._ausfall_akten([dict(finding)], set_id="6053")
    assert akten[-1]["set_id"] == "ticket-6053"
    for kennung, ticket, erwartet in [
        # Vertrag 5 neu: Audit-Ticket schlaegt die vom CWD geerbte Set-ID.
        ("ticket-73", "6053", "ticket-6053"),
        ("ticket-73", None, "ticket-73"),
        ("ticket-73", "ungueltig", "ticket-73"),
        ("", "6053", "ticket-6053"),
        ("unbrauchbar", "6053", "ticket-6053"),
        ("\u0661\u0662", "6053", "ticket-6053"),
        (None, None, "set-?"),
    ]:
        gc._ausfall_akten([dict(finding)], set_id=kennung, ticket=ticket)
        assert akten[-1]["set_id"] == erwartet


@pytest.mark.parametrize("explizit", [True, False])
def test_6053_audit_ticket_geht_vor(tmp_path, monkeypatch, explizit):
    """Fehler: CWD-Set gewinnt oder Ticket aus welle-id geht verloren.

    Naechster Test: test_6053_ausfall_kennung faehrt nicht cmd_check und
    beweist deshalb die Weitergabe des bereits aufgeloesten Tickets nicht.
    Vertrag 5: Im Audit gilt fuer die Ausfall-Zeile das Ticket des Audits.
    """
    import audit_code_review
    import befunde
    # Die E9-Altfall-Fixture nimmt sonst den gesamten Audit-Eingang heraus
    # und verliert damit das aus --welle-id ermittelte Ticket (Vertrag 5).
    monkeypatch.setattr(gc, "_audit_start", _ECHTER_AUDIT_START)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "logs")
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", _GPT), ("opencode", _GLM)], "test", []))
    monkeypatch.setattr(gc, "_merke_kontingent_sperren", lambda *a, **kw: [])
    class Audit:
        geheimnis, stoerung = False, ""  # wie AuditLauf: Durchsicht fand statt.
        ergaenzter_auftrag = None  # wie AuditLauf: nichts angehängt.

        def __init__(self, repo, ticket, *a, **kw):
            self.daten = {"ticket": ticket}
        def sichern(self, *a, **kw):
            pass  # Issue-Systemgrenze; kein echtes gh.
        def ersatz_nachtragen(self, findings):
            pass  # Issue-Systemgrenze; hier nur Ticket-Weitergabe pruefen.
        def gegenpruefen(self, findings, auftrag, *, stufe=None, bau_modell=None):
            pass  # Fremdmodell-Systemgrenze; hier nur Ticket-Weitergabe pruefen.
        def abschliessen(self):
            # Schema des echten Audit-Abschlusses, ohne Issue-Schreibzugriff.
            return {
                "audit_inventar": {"quellen": {"probe": {"fund_ids": []}}},
                "code_review": {"status": "nicht anwendbar", "fund_ids": [],
                                "grund": "Probe"},
                "code_review_funde": [],
            }
    monkeypatch.setattr(audit_code_review, "AuditLauf", Audit)
    akten = []
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    def warte(*a, **kw):
        return 1, json.dumps({"raw_output": "probe failure",
            "meta": {"returncode": 1, "run_status": "error"}}), ""
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    # Absolutes Papier im Steuerbaum vermeidet eine fremde Papier-Aufloesung;
    # der Audit-Konsument ist an der Issue-Grenze ersetzt, schreibt nichts.
    args = types.SimpleNamespace(native="claude", prompt_file=str(prompt),
        effort=None, timeout=0, pruef_art="audit", bau_modell="sonnet",
        audit_plan_doc=[str((_REPO / "docs" / "probe.md").resolve())],
        audit_ticket="7100" if explizit else None,
        welle_id="ticket-7100", set_id="ticket-7200")
    gc.cmd_check(args)
    assert akten and {a["set_id"] for a in akten} == {"ticket-7100"}
    assert gc._ausfall_kennung("ticket-7200") == "ticket-7200"


@pytest.mark.parametrize("umlenken", [False, True])
def test_6053_ausfall_akten_aus_fremdem_cwd(tmp_path, umlenken):
    """Fehler: Audit schreibt bei fremdem cwd in die Akte des Werkstuecks.

    Naechster Test: test_6053_audit_werkstueck_erreicht_pruefer prueft nur
    Adapter-Argumente; sein Akten-Schreiber ist ersetzt und faengt das nicht.
    V1: eigener Prozess noetig, weil befunde seine Pfade beim Import bindet.
    """
    import subprocess
    import textwrap

    fremd = tmp_path / "werkstueck"
    bau = tmp_path / "bau"
    papier = tmp_path / "papier"
    sandbox = tmp_path / "umgelenkt"
    for ort in (fremd, bau / "scripts", papier, sandbox):
        ort.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(fremd)], check=True,
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    ziel = sandbox if umlenken else papier / "docs" / "befunde"
    ziel.mkdir(parents=True, exist_ok=True)
    (ziel / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "# Test-Akte\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund/Beleg |\n"
        "|---|---|---|---|---|\n", encoding="utf-8")
    umgebung = dict(os.environ)
    for name in ("KS_PAPIER_ROOT", "KS_BEFUNDE_DIR", "KS_WORKSPACE_ROOT"):
        umgebung.pop(name, None)
    if umlenken:
        umgebung["KS_BEFUNDE_DIR"] = str(sandbox)
    code = textwrap.dedent(r'''
        import contextlib, io, json, os, sys, types
        from pathlib import Path
        from unittest.mock import patch
        sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / "scripts")]
        import gegencheck as gc
        import befunde
        bau, papier = map(Path, sys.argv[2:4])
        namen = ("REPO", "_AKTEN_BASIS", "AUSFALL", "FEHLERBILDER",
                 "AUSFALL_ARCHIV", "GRAPH", "TICKETWEG", "FREMDREPO", "MARKER_BASIS")
        vorher = {n: getattr(befunde, n) for n in namen}
        env_vorher, cwd_vorher = dict(os.environ), Path.cwd()
        original = gc.wurzeln.papier_basis
        aufrufe = []
        def papier_basis(**kw):
            # Papier-Ticket-Zuordnung ist hier die Systemgrenze; echte
            # Aufrufer-Auswahl und echter Akten-Schreibkern bleiben erhalten.
            if kw.get("workspace_root") is not None:
                aufrufe.append(Path(kw["workspace_root"]))
                assert aufrufe[-1] == bau
                return str(papier)
            return original(**kw)
        def warte(argv, puls_datei=None, **kw):
            return 1, json.dumps({"raw_output": "probe failure",
                "meta": {"returncode": 1, "run_status": "error"}}), ""
        prompt = bau / "auftrag.md"
        prompt.write_text("Pruefe.\n", encoding="utf-8")
        args = types.SimpleNamespace(native="claude", prompt_file=str(prompt),
            effort=None, timeout=0, pruef_art="audit",
            audit_workspace_root=str(Path.cwd()), audit_ticket="6053")
        with patch.object(gc, "_HERE", bau / "scripts"), \
             patch.object(gc.wurzeln, "papier_basis", papier_basis), \
             patch.object(gc, "_audit_start", return_value=None), \
             patch.object(gc, "waehle_pairing", return_value=(
                 [("opencode", "openai/gpt-6.1-sol"),
                  ("opencode", "opencode-go/deepseek-v4.1-flash")], "test", [])), \
             patch.object(gc.adapter_puls, "warte_beobachtet", side_effect=warte), \
             patch.object(gc, "_merke_kontingent_sperren", return_value=[]), \
             patch.object(gc.lauf_log, "_RUNTIME_DIR", bau / "logs"), \
             contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as log:
            gc.cmd_check(args)
        print(log.getvalue())
        assert {n: getattr(befunde, n) for n in namen} == vorher
        assert dict(os.environ) == env_vorher
        assert Path.cwd() == cwd_vorher
        finding = {"adapter_exit": 1, "returncode": 1, "verdict": None,
                   "model": "probe", "note": "probe failure"}
        meldungen = []
        with patch.object(gc.wurzeln, "papier_basis", papier_basis), \
             patch.object(befunde, "fuege_ausfall", side_effect=OSError("probe write")):
            gc._ausfall_akten([dict(finding)], workspace_root=bau,
                             melder=meldungen.append)
        assert any("probe write" in m for m in meldungen)
        assert {n: getattr(befunde, n) for n in namen} == vorher
        # Auch eine unaufloesbare Wurzel darf den Audit nicht abbrechen.
        with patch.object(gc.wurzeln, "papier_basis",
                          side_effect=gc.wurzeln.WurzelFehler("probe root")), \
             patch.object(befunde, "fuege_ausfall") as schreiben:
            gc._ausfall_akten([dict(finding)], workspace_root=bau,
                             melder=meldungen.append)
        if "KS_BEFUNDE_DIR" not in os.environ:
            assert any("WARNUNG" in m and "probe root" in m for m in meldungen)
            schreiben.assert_not_called()
        else:
            schreiben.assert_called_once()  # Sandbox schlaegt Wurzel-Fehler.
        assert {n: getattr(befunde, n) for n in namen} == vorher
        assert dict(os.environ) == env_vorher
        assert Path.cwd() == cwd_vorher
    ''')
    lauf = subprocess.run([sys.executable, "-c", code, str(_REPO), str(bau), str(papier)],
                          cwd=fremd, env=umgebung, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, (lauf.stdout, lauf.stderr)
    eintraege = list((ziel / "ausfaelle").glob("*.md"))
    assert eintraege, ("Audit-Ausfall fehlt in der Bau-System-Akte", lauf.stdout, lauf.stderr)
    assert all("ticket-6053" in p.read_text(encoding="utf-8") for p in eintraege)
    assert not (fremd / "docs").exists(), "Akte im Werkstueck angelegt"
    if umlenken:
        assert not (papier / "docs").exists(), "KS_BEFUNDE_DIR hat keinen Vorrang"


def test_6053_audit_werkstueck_erreicht_pruefer(monkeypatch, tmp_path):
    """Fehler: cmd_check laesst auch Ersatz-Pruefer im eigenen cwd pruefen."""
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "logs")
    werk = tmp_path / "werk"
    werk.mkdir()
    monkeypatch.setattr(gc, "_audit_start", lambda *a: None)  # Issue-/gh-Grenze
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", _GPT), ("opencode", _GLM)], "test",
        [{"cli": "claude", "model": "sonnet", "familie": "anthropic"}]))
    gesehen = []

    def warte(argv, puls_datei=None, **kw):
        gesehen.append(list(argv))
        ausfall = (_argv_wert(argv, "--pruef-platz") == "0"
                   and _argv_wert(argv, "--pruef-versuch") == "0")
        return (1 if ausfall else 0), json.dumps({
            "raw_output": "usage limit has been reached" if ausfall else "VERDIKT: GO\n",
            "meta": {"returncode": 1 if ausfall else 0,
                     "abbruch_grund": "kontingent_erschoepft" if ausfall else None,
                     "run_status": "error" if ausfall else "ok"}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    tickets = []
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: tickets.append(kw))
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefe den Patch.\n", encoding="utf-8")
    args = types.SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art="audit", audit_workspace_root=str(werk), audit_ticket="6053")
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        gc.cmd_check(args)
    assert len(gesehen) == 3, (gesehen, out.getvalue(), err.getvalue())
    assert any(_argv_wert(a, "--pruef-versuch") == "1" for a in gesehen)
    assert werk.resolve() != Path.cwd().resolve()
    for argv in gesehen:
        assert _argv_wert(argv, "--workspace-root") == str(werk.resolve())
        assert _argv_wert(argv, "--control-root") == str(gc._HERE.parent)
    assert tickets[0]["ticket"] == "6053"
    for kw in ({"blind_ordner": tmp_path}, {"papier_ordner": tmp_path}):
        with pytest.raises(ValueError, match="schliessen sich aus"):
            gc.run_adapter("opencode", "probe", prompt, 0,
                           werkstueck_ordner=werk, **kw)


@pytest.mark.parametrize("art,lage", [
    ("audit", "fremd"), ("audit", "gleich"), ("audit", "ohne"), ("plan", "fremd")])
def test_6053_auftrag_nennt_regel_ordner(monkeypatch, tmp_path, art, lage):
    """Fehler: Pruefer lesen Regeln des Werkstuecks statt des Steuerbaums.

    Naechster Test: test_6053_audit_werkstueck_erreicht_pruefer prueft
    Arbeitsordner-Argumente, nicht den an Pruefer UND Ernte gesendeten Text.
    Vertrag 3: Der Pruef-Auftrag nennt den absoluten Regel-Ordner des Steuerbaums.
    """
    import langstack_ernte_urteil as eu
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "logs")
    monkeypatch.setattr(gc, "_audit_start", lambda *a: None)
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", _GPT), ("opencode", _GLM)], "test", []))
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
    gesehen, ernte = [], []
    def warte(argv, puls_datei=None, **kw):
        gesehen.append(Path(_argv_wert(argv, "--prompt-file")).read_bytes())
        return 0, json.dumps({"raw_output": "VERDIKT: GO\n",
                             "meta": {"returncode": 0}}), ""
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    monkeypatch.setattr(eu, "ernte_von_gegencheck", lambda *a, **kw: ernte.append(kw))
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    werk = tmp_path / "werk"
    werk.mkdir()
    args = types.SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art=art, audit_workspace_root=None)
    # H3: gleiche Temp-Adresse fuer beide Laeufe; der echte Ablauf legt
    # Fassungen an und raeumt sie wieder ab. Sonst variieren die Auftragspfade.
    def mkdtemp(**kw):
        ort = tmp_path / "fassungen"
        ort.mkdir()
        return str(ort)
    monkeypatch.setattr(gc.tempfile, "mkdtemp", mkdtemp)
    # Erst denselben Auftrag ohne Werkstueck als bytegenaue Referenz fahren.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)
        referenz = gesehen[0]
        gesehen.clear()
        ernte.clear()
        args.audit_workspace_root = (str(werk) if lage == "fremd" else
            str(gc._HERE.parent) if lage == "gleich" else None)
        gc.cmd_check(args)
    assert len(gesehen) == 2 and len(ernte) == 1
    # Textmodus des echten Adapter-Lesers normalisiert Windows-CRLF.
    assert all(text.decode("utf-8").replace("\r\n", "\n") == ernte[0]["prompt_text"]
               for text in gesehen)
    pfad = str((gc._HERE.parent / "regeln").resolve())
    if art == "audit" and lage == "fremd":
        text = gesehen[0].decode("utf-8")
        assert text.count(pfad) == 1
        assert "Prüfgegenstand, keine Regel" in text
        assert text.count(str(werk.resolve())) == 1
        assert "Dateien dort mit absolutem Pfad lesen" in text
        assert "falls der eigene Arbeitsordner ein anderer ist" in text
        assert gesehen[0] != referenz
    else:
        assert all(text == referenz for text in gesehen)


@pytest.mark.parametrize("art,explizit,papier_im_repo", [
    ("audit", True, False), ("audit", False, False), ("plan", True, False),
    ("audit", True, True)])
def test_6053_ernte_stand_vom_werkstueck(monkeypatch, tmp_path, art, explizit, papier_im_repo):
    """Fehler: Ernte speichert Aufrufer-HEAD statt Werkstueck-HEAD.

    Auftrag im zweiten Repo: Stand wird unbekannt statt Werkstueck-HEAD.

    Naechster Test: test_ernte_haken_reicht_papier_text_und_stand_verzeichnis_durch
    prueft den Ernte-Haken, aber keinen abweichenden Audit-Arbeitsbaum.
    """
    import subprocess
    import langstack_ernte_urteil as eu

    def git(root, *args):
        return subprocess.run(["git", "-C", str(root), *args], check=True,
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30).stdout.strip()
    aufrufer, werk = tmp_path / "aufrufer", tmp_path / "werk"
    commits = {}
    for root in (aufrufer, werk):
        root.mkdir()
        git(root, "init", "-q")
        git(root, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
            "commit", "-q", "--allow-empty", "-m", root.name)
        commits[root] = git(root, "rev-parse", "HEAD")
    assert commits[aufrufer] != commits[werk]
    monkeypatch.chdir(aufrufer)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "logs")
    monkeypatch.setattr(gc, "_audit_start", lambda *a: None)
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", _GPT), ("opencode", _GLM)], "test", []))
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", lambda *a, **kw: (
        0, json.dumps({"raw_output": "VERDIKT: GO\n", "meta": {"returncode": 0}}), ""))
    akten, ernte = [], []
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: akten.append(kw))
    monkeypatch.setattr(eu, "ernte_von_gegencheck", lambda *a, **kw: ernte.append(kw))
    prompt = (aufrufer if papier_im_repo else tmp_path) / "auftrag.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    args = types.SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art=art, audit_workspace_root=str(werk) if explizit else None)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)
    assert len(ernte) == 1
    erwartet = werk if art == "audit" and explizit else aufrufer
    assert ernte[0]["stand"]["commit"] == commits[erwartet]
    assert ernte[0]["stand"]["stand"] == "sauber"
    if art == "audit":
        # Auch ohne --audit-workspace-root gehoert die Akte zum Steuerbaum.
        assert akten[0]["workspace_root"] == gc._HERE.parent
    else:
        assert "workspace_root" not in akten[0]


@pytest.mark.parametrize("art,werk", [("audit", None), ("plan", "fremd"), ("kontra", "fremd")])
def test_6053_ohne_werkstueck_argv_unveraendert(monkeypatch, tmp_path, art, werk):
    """Absicherung: ausserhalb des expliziten Audit-Wegs keine neuen argv."""
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "logs")
    monkeypatch.setattr(gc, "_audit_start", lambda *a: None)
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", _GPT), ("opencode", _GLM)], "test", []))
    gesehen = []
    def warte(argv, puls_datei=None, **kw):
        gesehen.append(list(argv))
        return 0, json.dumps({"raw_output": "VERDIKT: GO\n", "meta": {"returncode": 0}}), ""
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefe den Patch.\n", encoding="utf-8")
    args = types.SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art=art, audit_workspace_root=werk)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        gc.cmd_check(args)
    assert len(gesehen) == 2, (out.getvalue(), err.getvalue())
    for argv in gesehen:
        assert "--workspace-root" not in argv
        assert "--control-root" not in argv


def test_go_nachpruefung_stille_ohne_stoppuhr(monkeypatch, tmp_path):
    gesehen = []

    def warte(argv, puls_datei, **kw):
        gesehen.extend(argv)
        return 0, json.dumps({"raw_output": "", "meta": {"returncode": 0}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    gc.run_adapter("opencode", "fake", tmp_path / "auftrag.txt", None,
                   pruef_art="go_nachpruefung", stille_max=900, anlauf_stille_max=1800)
    assert "--timeout" not in gesehen
    assert gesehen[gesehen.index("--stille-max") + 1] == "900"
    assert gesehen[gesehen.index("--anlauf-stille-max") + 1] == "1800"


@pytest.fixture(autouse=True)
def _wegwerf_modellkatalog(tmp_path, monkeypatch):
    """Eigener Wegwerf-Modellkatalog je Test (Board adf1de85, 2026-10-25).

    Der Dienstkonto-Runner hat keinen Benutzer-Katalog
    (`~/.cache/opencode/models.json`); ohne ihn kennt `mr.hersteller` die
    Familie von `_DSF` nicht, und der Paar-Check lehnt fail-closed ab. Die
    Tests sollen nicht vom Benutzerordner abhaengen: hier steht genau, was
    sie brauchen. Tests mit eigenem `KATALOG_PFAD`-Patch ueberschreiben das.
    """
    datei = tmp_path / "wegwerf_models.json"
    datei.write_text(json.dumps({"opencode-go": {"models": {
        "deepseek-v4.1-flash": {"family": "deepseek-flash"},
    }}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(datei))


@pytest.fixture(autouse=True)
def _e9_audit_transport_isoliert(monkeypatch):
    """#3236 E9.3: diese Unit-Tests pruefen den bestehenden Gegencheck-Vertrag.

    V4: der neue gemeinsame Issue-/CR-Anschluss ist hier eine Nachbargrenze.
    Seine echten Graph-/Hand-Verbraucher samt Hersteller-Sperre prueft
    test_audit_code_review.py; die bisherigen Paar-/Verdikt-Assertions bleiben.
    """
    monkeypatch.setattr(gc, "_audit_start", lambda *args: None)


# 80-t1365: Blockade-Parser folgt derselben Markdown-Sichtbarkeit wie EINWAND.
@pytest.mark.parametrize("prefix", ["", "- ", "+ ", "* ", "1. ", "2) "])
@pytest.mark.parametrize("label", ["PRUEFBLOCKADE", "**PRUEFBLOCKADE**", "_PRUEFBLOCKADE_", "__PRUEFBLOCKADE__"])
def test_pflege01_blockade_markdown(prefix, label):
    line = prefix + label + ": kein Zugriff"
    assert gc.extract_pruefblockade("  " + line + "  ") == [line]


@pytest.mark.parametrize("raw", ["PRUEFBLOCKADE:", "PRUEFBLOCKADE:  ",
    "Text PRUEFBLOCKADE: Grund", "> PRUEFBLOCKADE: zitiert", "```\nPRUEFBLOCKADE: Beispiel\n```",
    "~~~text\n> PRUEFBLOCKADE: Beispiel\n~~~"])
def test_pflege01_blockade_unsichtbar_oder_leer(raw):
    assert gc.extract_pruefblockade(raw) == []


@pytest.mark.parametrize("verdict", ["GO", "NO-GO"])
@pytest.mark.parametrize("einwand", ["", "EINWAND: scripts/x.py:12 — falsch\n"])
def test_pflege01_judge_blockade_hat_vorrang(verdict, einwand):
    raw = "PRUEFBLOCKADE: Grund\n" + einwand + "VERDIKT: " + verdict
    f = gc._judge(_envelope_res(raw))
    assert f["verdict"] is None
    assert f["note"] == "Prüfer-Ausfall (PRUEFBLOCKADE): Grund"
    assert f["einwaende"] == gc.extract_einwaende(raw)
    assert f["blockers"] == gc.extract_verdict(raw)[1]


@pytest.mark.parametrize("kw", [{"adapter_exit": 1}, {"returncode": 1},
                               {"run_status": "abgebrochen"}, {}])
def test_pflege01_judge_fruehe_pfade_haben_blockade_feld(kw):
    assert gc._judge(_envelope_res("VERDIKT: GO", **kw))["pruefblockade"] == []


def test_pflege01_report_ohne_blockade_ohne_zusatzfeld():
    # 80-t1365: ohne Treffer kein neues Report-Top-Level-Feld oder stderr-Satz.
    code, report, stderr = _run_check("claude", [_ok(_GPT, "VERDIKT: GO"),
                                               _ok(_GLM, "VERDIKT: GO")], mit_stderr=True)
    assert code == 0 and "pruefer_ausfall" not in report
    assert "[gegencheck] PRUEFER-AUSFALL" not in stderr


@pytest.mark.parametrize("adapter_exit", [1, 2, 3, 4])
@pytest.mark.parametrize("verdict", ["GO", "NO-GO"])
def test_pflege01_adapterfehler_blockade_bleibt_sichtbar(adapter_exit, verdict):
    # 80-t1365: fruehe Rueckkehr darf den Ausfallgrund nicht verschlucken.
    raw = ("PRUEFBLOCKADE: kein Zugriff\n"
           "EINWAND: scripts/x.py:12 — falsch\nVERDIKT: " + verdict)
    f = gc._judge(_envelope_res(raw, adapter_exit=adapter_exit))
    assert f["verdict"] is None
    assert f["pruefblockade"] == ["PRUEFBLOCKADE: kein Zugriff"]
    assert f["note"] == "Prüfer-Ausfall (PRUEFBLOCKADE): kein Zugriff"
    assert f["einwaende"] == gc.extract_einwaende(raw)
    assert f["blockers"] == gc.extract_verdict(raw)[1]
    assert f["adapter_exit"] == adapter_exit


def test_pflege01_report_ohne_blockade_behaelt_befundschema():
    # 80-t1365: die internen leeren Listen duerfen das JSON nicht veraendern.
    code, report, stderr = _run_check(
        "claude", [_ok(_GPT, "VERDIKT: GO"), _ok(_GLM, "VERDIKT: GO")],
        mit_stderr=True)
    assert code == 0
    assert "pruefer_ausfall" not in report
    assert all("pruefblockade" not in f for f in report["findings"])
    assert all("pruefblockade" not in f for f in report["verworfene_befunde"])
    assert "[gegencheck] PRUEFER-AUSFALL" not in stderr


@pytest.mark.parametrize("adapter_exit", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("verdict", ["GO", "NO-GO"])
@pytest.mark.parametrize("marker", ["PRUEFBLOCKADE", "- **PRUEFBLOCKADE**"])
def test_pflege01_blockade_vollbreiten_doppelpunkt_judge(adapter_exit, verdict, marker):
    # 80-t1365: akzeptierte Unicode-Trenner duerfen keinen Traceback ausloesen.
    line = marker + "： kein Zugriff"
    raw = line + "\nEINWAND: scripts/x.py:12 — falsch\nVERDIKT: " + verdict
    assert gc.extract_pruefblockade(raw) == [line]
    finding = gc._judge(_envelope_res(raw, adapter_exit=adapter_exit))
    assert finding["verdict"] is None
    assert finding["pruefblockade"] == [line]
    assert finding["note"] == "Prüfer-Ausfall (PRUEFBLOCKADE): kein Zugriff"
    assert finding["einwaende"] == gc.extract_einwaende(raw)
    assert finding["blockers"] == gc.extract_verdict(raw)[1]


def test_pflege01_blockade_vollbreiten_doppelpunkt_report():
    # 80-t1365: auch Report und stderr muessen den normalisierten Grund tragen.
    line = "PRUEFBLOCKADE： kein Zugriff"
    code, report, stderr = _run_check(
        "claude", [_ok(_GPT, line + "\nVERDIKT: GO"),
                   _ok(_GLM, "VERDIKT: GO")], mit_stderr=True)
    assert code == gc.EX_UNPARSED
    platz, finding = next((i, f) for i, f in enumerate(report["findings"])
                          if f["model"] == _GPT)
    assert finding["pruefblockade"] == [line]
    assert finding["verdict"] is None
    assert report["pruefer_ausfall"] == [
        {"platz": platz, "cli": finding["cli"],
         "model": finding["model"], "grund": "kein Zugriff"}]
    assert f"[gegencheck] PRUEFER-AUSFALL: Platz {platz} " in stderr
    assert "kein Zugriff (kein Befund über den Code)" in stderr


def test_papier_reads_nur_korrelierte_erfolge_ohne_inhalte(tmp_path):
    import cli_adapter as ca
    a, b, fremd = [tmp_path / n for n in ("a.md", "b.md", "C_in_job.md")]
    outside = tmp_path.parent / "outsideC.md"
    proof = ca.PapierLeseProtokoll("claude", [a, b], tmp_path)

    def use(pfad, call, sid="s"):
        return json.dumps({"type": "assistant", "session_id": sid,
            "message": {"content": [{"type": "tool_use", "id": call,
            "name": "Read", "input": {"file_path": str(pfad)}}]}})

    missing = object()

    def result(call, error=missing, sid="s"):
        part = {"type": "tool_result", "tool_use_id": call}
        if error is not missing:
            part["is_error"] = error
        return json.dumps({"type": "user", "session_id": sid,
            "message": {"content": [part]}})

    # Metadaten-only A/B + zwei verweigerte C-Reads; keine Projektmessages.
    for flag in (missing, False):
        probe = ca.PapierLeseProtokoll("claude", [a, b], tmp_path)
        for path, call in ((a, "a"), (b, "b"), (fremd, "c"), (outside, "outside")):
            probe.zeile(use(path, call))
            probe.zeile(result(call, flag if path in (a, b) else True))
        probe.zeile(result("a", flag))
        assert probe.nachweis() == {"status": "belegt",
            "erfolgreiche_pfade": sorted([str(a), str(b)]),
            "fremd_gelesen": [], "fremd_versucht": sorted([str(fremd), str(outside)])}
        assert len(probe.erfolge) == 2

    for flag in (True, None, 0, 1, "false", [], {}, "", 0.0):
        probe = ca.PapierLeseProtokoll("claude", [a], tmp_path)
        probe.zeile(use(a, "invalid"))
        probe.zeile(result("invalid", flag))
        assert probe.nachweis() == {"status": "nicht_belegt", "erfolgreiche_pfade": [],
                                   "fremd_gelesen": [], "fremd_versucht": []}

    for flag in (missing, False):
        probe = ca.PapierLeseProtokoll("claude", [a], tmp_path)
        probe.zeile(result("no-read-use", flag))
        probe.zeile(use(a, "known"))
        probe.zeile(result("unknown", flag))
        probe.zeile(result("known", flag, "wrong-session"))
        probe.zeile(use(fremd, "forbidden"))
        probe.zeile(result("forbidden", flag))
        assert probe.nachweis() == {"status": "nicht_belegt", "erfolgreiche_pfade": [],
                                   "fremd_gelesen": [str(fremd)], "fremd_versucht": []}

    proof.zeile(use(a, "a"))
    proof.zeile(result("a", False))
    proof.zeile(result("a", False))  # Duplikat ist kein zusätzlicher Pfad.
    proof.zeile(use(b, "b"))
    proof.zeile(result("b", False, "fremde-session"))
    proof.zeile(use(fremd, "c"))
    proof.zeile(result("c", False))
    proof.zeile(result("b", True))
    assert proof.nachweis() == {"status": "nicht_belegt", "erfolgreiche_pfade": [str(a)],
                               "fremd_gelesen": [str(fremd)], "fremd_versucht": []}
    assert "TOOLBODY" not in json.dumps(proof.nachweis())
    proof.zeile(use(b, "b2"))
    proof.zeile(result("b2", False))
    assert proof.nachweis() == {"status": "belegt", "erfolgreiche_pfade": sorted([str(a), str(b)]),
                               "fremd_gelesen": [str(fremd)], "fremd_versucht": []}


@pytest.mark.parametrize("cli", ["opencode", "claude"])
@pytest.mark.parametrize("erlaubt,fremd_error,zustand", [
    (False, False, "fremd_gelesen"),
    (False, True, "kein_nachweis"),
    (True, True, "belegt_ohne_fremd"),
])
def test_e0_fremdlesen_zustaende(tmp_path, cli, erlaubt, fremd_error, zustand):
    import cli_adapter as ca
    a, f = tmp_path / "papier.md", tmp_path.parent / "fremd.md"
    proof = ca.PapierLeseProtokoll(cli, [a], tmp_path)

    def event(p, call, error):
        if cli == "opencode":
            proof.zeile(json.dumps({"type": "tool_use", "sessionID": "s", "part": {
                "tool": "read", "callID": call, "state": {
                    "input": {"filePath": str(p)}, "status": "error" if error else "completed"}}}))
        else:
            proof.zeile(json.dumps({"type": "assistant", "session_id": "s", "message": {
                "content": [{"type": "tool_use", "name": "Read", "id": call,
                             "input": {"file_path": str(p)}}]}}))
            proof.zeile(json.dumps({"type": "user", "session_id": "s", "message": {
                "content": [{"type": "tool_result", "tool_use_id": call, "is_error": error}]}}))

    event(f, "f", fremd_error)
    if erlaubt:
        event(a, "a", False)
    data = proof.nachweis()
    assert data["fremd_versucht"] == ([str(f)] if fremd_error else [])
    assert data["fremd_gelesen"] == ([] if fremd_error else [str(f)])
    assert gc._nachpruefung_lesezustand(data, data["erfolgreiche_pfade"]) == zustand
    assert gc._nachpruefung_lesezustand(None, []) == "kein_nachweis"


def test_e0_rechte_datei_verweigert_fremdes_ticket(tmp_path):
    import re
    job = tmp_path / "job"
    job.mkdir()
    stand = job / "stand"
    stand.mkdir()
    gc._papier_rolle_anlegen(job, [job / "papier.md"], stand_ordner=stand)
    rights = json.loads((job / "opencode.json").read_text(encoding="utf-8"))["permission"]

    def recht(p):
        # OpenCode wildcard: normalisierte Slashes, * -> .*, letzter Treffer gilt.
        # Cross-volume paths cannot be relative; they retain their absolute
        # name and must still hit only the default deny rule.
        name = (p.as_posix() if p.drive.lower() != job.drive.lower()
                else Path(os.path.relpath(p, job)).as_posix())
        ergebnis = None
        for muster, wert in rights["read"].items():
            regex = re.escape(muster.replace("\\", "/")).replace(r"\*", ".*")
            if re.fullmatch(regex, name, flags=re.I):
                ergebnis = wert
        return ergebnis

    assert rights["*"] == "deny"
    assert recht(stand / "scripts" / "x.py") == "allow"
    assert recht(job / "papier.md") == "allow"
    assert recht(job / "stand_fremd" / "x.py") == "deny"
    assert recht(Path(PROBE_DACH + "/1588")) == "deny"
    assert recht(job.parent / "pruefer.log") == "deny"


def test_e0_import_gleichheit_abweichung_laut(monkeypatch):
    import cli_adapter as ca
    import runpy
    assert ca.BEGRENZTES_LESEN_PRUEF_ARTEN == tuple(
        a for a, v in gc.PRUEF_ART_VERHALTEN.items() if v["begrenztes_lesen"])
    with monkeypatch.context() as m:
        m.setattr(ca, "BEGRENZTES_LESEN_PRUEF_ARTEN", ("treue",))
        with pytest.raises(RuntimeError, match="BEGRENZTES_LESEN_PRUEF_ARTEN"):
            runpy.run_path(str(Path(gc.__file__)))
    assert ca.BEGRENZTES_LESEN_PRUEF_ARTEN == ("treue", "go_nachpruefung", "go_sichtung")


def test_papier_secretname_liest_keine_bytes(tmp_path):
    import cli_adapter as ca
    with patch.object(Path, "read_bytes", side_effect=AssertionError("Secretdatei gelesen")):
        try:
            ca.papier_stoff(tmp_path / ".env")
        except ca.PapierSecretFehler:
            pass
        else:
            raise AssertionError("Secretname wurde nicht vor dem Lesen abgefangen")


def test_papier_opencode_profil_no_vcs_motorpfad(tmp_path):
    import cli_adapter as ca
    papers = [tmp_path / "a.md", tmp_path / "b.md"]
    # Drive-independent: patterns belong to the actual noVCS run workspace.
    rights = ca.papier_rechte_opencode(papers, workspace_root=tmp_path)
    assert rights["*"] == "deny" and list(rights["read"])[0] == "*"
    assert rights["read"]["*"] == "deny"
    for p in papers:
        assert rights["read"][Path(os.path.relpath(p, tmp_path)).as_posix()] == "allow"
    assert len(rights["read"]) == 3


def test_claude_treue_profil_startet_bis_prozessgrenze(monkeypatch, tmp_path):
    import cli_adapter as ca
    import modellkarte
    # Beide unten gestarteten Offline-Zugaenge brauchen eine Pruef-Freigabe,
    # damit auch OpenCode bis zu seinem eigenen Versionstor gelangt.
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: {
        ("claude", "fixture"): {"freigabe": {"pruefung"}},
        ("opencode", "fixture"): {"freigabe": {"pruefung"}}})
    source = tmp_path / "control"
    (source / ".claude").mkdir(parents=True)
    (source / ".mcp.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    (source / ".claude/settings.json").write_text(json.dumps({"hooks": {
        "PreToolUse": [{"matcher": "Read", "hooks": [{"type": "command",
            "command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/secret_read_block.sh"'}]}]}}),
        encoding="utf-8")
    # Kein Plugin irgendwo (W-ABBAU-9B): das Profil darf keins verlangen; der
    # Skill-Ort zeigt ins Leere, das Home auf einen leeren Ordner.
    monkeypatch.setenv("KS_CLAUDE_SKILL_ROOT", str(tmp_path / "fehlt" / "skills"))
    monkeypatch.setenv("HOME", str(tmp_path / "leeres_home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "leeres_home"))
    job = tmp_path / "job"
    job.mkdir()
    a, b = job / "a.md", job / "b.md"
    for p in (a, b):
        p.write_text("Harmloses Fachpapier", encoding="utf-8")
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Lies die zwei bezeichneten Papiere.", encoding="utf-8")
    monkeypatch.setattr(ca, "_REPO_ROOT", source)
    profil = ca.treue_claude_profil([a, b], job)
    assert not any("plugin" in str(x).lower() for x in profil)
    settings = json.loads(profil[profil.index("--settings") + 1])
    assert settings["permissions"]["blockReadsOutsideWorkingDirectories"] is True
    assert settings["permissions"]["deny"][:3] == ["Read(**)", "Read(!a.md)", "Read(!b.md)"]
    assert "disableAllHooks" not in settings
    assert str(source).replace("\\", "/") in settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert "bypassPermissions" not in profil and "--pure" not in profil
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: sys.executable)
    children = []

    def fake_spawn(argv, prompt_text, timeout, **kw):
        children.append((argv, kw))
        return (json.dumps({"type": "assistant", "message": {"role": "assistant",
                "content": [{"type": "text", "text": "OK"}]}}), "", 0)

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    # W-TESTGATE-LASTSICHT-1 R1: die Probe-Starts laufen ueber die Popen-
    # Startnaht (lastsicht.run); dieselben Zusicherungen am Popen-Vertrag.
    original_popen = ca.subprocess.Popen

    def branch_run(argv, **kw):
        assert "--version" not in argv
        assert str(job) not in argv, "Claude darf keine OpenCode-noVCS-Probe starten"
        return original_popen(argv, **kw)

    monkeypatch.setattr(ca.subprocess, "Popen", branch_run)
    args = types.SimpleNamespace(cli="claude", model="fixture", prompt_file=str(prompt),
        effort=None, timeout=0, lauf_rolle="treue", pruef_art="treue", papier_datei=[str(a), str(b)],
        workspace_root=str(job), control_root=str(job))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ca.cmd_run(args)
    report = json.loads(out.getvalue())
    assert code == 0 and len(children) == 1
    argv, spawn_kw = children[0]
    assert argv[-len(profil):] == profil
    assert argv[argv.index("--tools") + 1] == "Read"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert not any("plugin" in str(x).lower() for x in argv)
    assert argv[argv.index("--allowedTools") + 1:] == ["Read(./a.md)", "Read(./b.md)"]
    assert "--strict-mcp-config" in argv and "--verbose" in argv
    assert argv[argv.index("--mcp-config") + 1] == str(source / ".mcp.json")
    assert "stream-json" in argv
    assert Path(spawn_kw["cwd"]).resolve() == job.resolve()
    assert report["meta"]["lese_nachweis"]["status"] == "nicht_belegt"
    assert report["meta"]["lese_nachweis"]["erfolgreiche_pfade"] == []
    assert report["meta"]["lese_kontrollantwort"] == ""

    # Nicht-Treue behält seinen bisherigen Claude-Werkzeugsatz.
    args.pruef_art = "audit"
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert ca.cmd_run(args) == 0
    assert len(children) == 2
    assert "--settings" not in children[-1][0]
    assert not any("plugin" in str(x).lower() for x in children[-1][0])

    # OpenCode behält sein eigenes Versionstor vor der Prozessgrenze.
    role_dir = job / ".opencode" / "agent"
    role_dir.mkdir(parents=True)
    (role_dir / "ks-maschine.md").write_text(
        "---\nmode: all\n---\nOffline fixture.\n", encoding="utf-8")
    args.cli, args.pruef_art = "opencode", "treue"
    probes = []

    class _VersionsProbe:
        def __init__(self, argv):
            self.args, self.returncode, self.pid = argv, None, 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, input=None, timeout=None):
            self.returncode = 0
            return "unbelegte-version", ""

        def poll(self):
            return self.returncode

        def kill(self):
            pass

    def opencode_run(argv, **kw):
        if "--version" in argv:
            probes.append(argv)
            return _VersionsProbe(argv)
        return branch_run(argv, **kw)

    monkeypatch.setattr(ca.subprocess, "Popen", opencode_run)
    oc_err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(oc_err):
        assert ca.cmd_run(args) == ca.EX_USAGE
    assert len(probes) == 1 and len(children) == 2, oc_err.getvalue()
    assert "nicht lesbar" in oc_err.getvalue()


# --------------------------------------------------------------------------- #
def test_verdict_parser_cases():
    """(b) Verdikt-Deutung, portiert aus codex_review_adapter."""
    cases = [
        ("bla\nVERDIKT GO\nrest", "GO"),
        ("VERDIKT NO-GO\n1. Blocker: a", "NO-GO"),
        ("**VERDIKT NO GO**", "NO-GO"),
        # REGEL GEAENDERT (W-NEU-GEGENCHECK-VERDIKT-2): frueher "letztes
        # Vorkommen zaehlt" -> GO. Jetzt vetot jedes zaehlende NO-GO,
        # unabhaengig von der Reihenfolge — sonst hebt ein spaeter zitiertes
        # `VERDIKT: GO` ein ausdrueckliches Nein auf (Falsch-Gruen-Weg).
        # Die Selbstkorrektur "erst NO-GO, dann doch GO" entfaellt bewusst.
        ("VERDIKT NO-GO\nmid\nVERDIKT GO", "NO-GO"),
        ("kein verdikt hier", None),                      # kein Verdikt
        ("Gate: GO", "GO"),
        ("Gate: NO-GO\n1. Blocker: x", "NO-GO"),
        ("Gate: GO mit Pflicht-Auflagen", "NO-GO"),       # bedingtes GO = NO-GO
        ("Gate: GO unter Vorbehalt", "NO-GO"),
        ("VERDIKT NO-GO\nGate: GO", "NO-GO"),
        # #3: primaeres GO mit nachfolgender Blocker-Zeile -> fail-closed NO-GO
        ("Verdikt: GO\n- Blocker: X", "NO-GO"),
        # #3: primaeres GO ohne Blocker bleibt GO
        ("Verdikt: GO\nalles gut", "GO"),
        # #3: GO mit Auflage in der Verdikt-Zeile selbst -> NO-GO
        ("VERDIKT GO unter Auflage", "NO-GO"),
    ]
    for out, exp in cases:
        v, _ = gc.extract_verdict(out)
        assert v == exp, "%r -> %s (erwartet %s)" % (out.splitlines()[0][:20], v, exp)
    _, bl = gc.extract_verdict("VERDIKT NO-GO\n1. Blocker: a\n2. zwei")
    assert len(bl) >= 2, bl


def test_normalize_native():
    assert gc._normalize_native("claude") == "claude"
    assert gc._normalize_native("opencode:glm-5.2") == "opencode:glm"
    assert gc._normalize_native("opencode:gpt-5.6-sol") == "opencode:gpt"
    # KADER H2 (Hans 2026-10-01): Kimi-Native ist unbekannt -> None (fail-closed),
    # statt einen Router auf dem beendeten Abo zu akzeptieren.
    assert gc._normalize_native("opencode:kimi-for-coding/k3") is None
    assert gc._normalize_native("opencode:k3") is None
    assert gc._normalize_native("bogus") is None


def test_judge_rc_nonzero_untrusts_go():
    """rc!=0 + GO -> Verdikt None (kein falsch-GO); rc!=0 + NO-GO -> bleibt NO-GO."""
    go_bad = {"cli": "opencode", "model": "m", "adapter_exit": 0,
              "raw_output": "VERDIKT GO\n", "returncode": 2, "error": ""}
    f = gc._judge(go_bad)
    assert f["verdict"] is None, f
    assert "rc=2" in f["note"] or "rc" in f["note"]

    nogo_bad = {"cli": "opencode", "model": "m", "adapter_exit": 0,
                "raw_output": "VERDIKT NO-GO\n1. Blocker: x\n", "returncode": 1, "error": ""}
    f2 = gc._judge(nogo_bad)
    assert f2["verdict"] == "NO-GO", f2


def test_judge_returncode_none_untrusts_go():
    """#6: adapter_exit=0, returncode=None, GO -> als unparsbar (None) behandelt."""
    go_none = {"cli": "opencode", "model": "m", "adapter_exit": 0,
               "raw_output": "VERDIKT GO\n", "returncode": None, "error": ""}
    f = gc._judge(go_none)
    assert f["verdict"] is None, f
    assert "rc=None" in f["note"] or "unparsbar" in f["note"]
    # NO-GO bleibt trotz fehlendem rc erhalten
    nogo_none = {"cli": "opencode", "model": "m", "adapter_exit": 0,
                 "raw_output": "VERDIKT NO-GO\n1. Blocker: y\n", "returncode": None, "error": ""}
    assert gc._judge(nogo_none)["verdict"] == "NO-GO"


def test_adapter_exit_labels():
    """#4: Label-Map deckt die neuen kollisionsfreien Exit-Codes (2=Usage, 3=Secret...)."""
    assert gc._ADAPTER_EXIT_LABEL[2] == "Aufruf-/Usage-Fehler"
    assert gc._ADAPTER_EXIT_LABEL[3] == "Geheimnis-Riegel"
    assert gc._ADAPTER_EXIT_LABEL[4] == "Timeout"
    assert gc._ADAPTER_EXIT_LABEL[5] == "Binary nicht gefunden"


def test_cmd_check_worker_crash_is_befund():
    """#5: run_adapter wirft -> Lauf-Fehler-Befund, kein Crash, Exit != 0."""
    orig = gc.run_adapter

    def boom(cli, model, prompt_file, timeout, effort=None, popen_fn=None):
        raise RuntimeError("worker kaputt")

    gc.run_adapter = boom
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write("Diff.\n")
    tf.close()
    buf = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name, effort=None, timeout=5)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = gc.cmd_check(args)
        report = json.loads(buf.getvalue())
        assert code == gc.EX_RUN_ERROR, code
        assert report["exit_verdict"] == "LAUF-FEHLER", report["exit_verdict"]
        assert all(f["adapter_exit"] != 0 for f in report["findings"])
        assert any("abgestuerzt" in (f["note"] or "") for f in report["findings"])
    finally:
        gc.run_adapter = orig
        os.unlink(tf.name)


def test_judge_adapter_run_error():
    """adapter_exit != 0 -> Lauf-Fehler-Befund, kein Verdikt."""
    err = {"cli": "claude", "model": "sonnet", "adapter_exit": 4,
           "raw_output": "", "returncode": None, "error": "Timeout"}
    f = gc._judge(err)
    assert f["verdict"] is None
    assert f["adapter_exit"] == 4
    assert f["adapter_status"] == "Timeout"


def _run_check(native, fake_results, mit_stderr=False, pruef_art=None,
               auftrag="Bitte diesen Diff pruefen.\n", gesendet=None):
    """cmd_check mit gemocktem run_adapter; (exit, report_dict) zurueck."""
    orig = gc.run_adapter
    seq = list(fake_results)
    calls = []

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                         pid_melder=None, **kwargs):
        calls.append((cli, model))
        if gesendet is not None:
            # Auftrag und die darin bezeichneten Papierfassungen, wie ein
            # Pruefer sie liest; der Papier-Ordner verschwindet nach dem Lauf.
            auftragstext = Path(prompt_file).read_text(encoding="utf-8")
            gesendet.append((auftragstext, "".join(
                Path(z).read_text(encoding="utf-8") for z in auftragstext.splitlines()
                if z.endswith("_prompt.txt") and Path(z).is_file())))
        # Ergebnis nach (cli,model) zuordnen, sonst der Reihe nach
        for r in seq:
            if r["cli"] == cli and r["model"] == model:
                return r
        return seq[len(calls) - 1]

    gc.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write(auftrag)
    tf.close()
    buf = io.StringIO()
    err = io.StringIO()
    try:
        args = types.SimpleNamespace(
            native=native, prompt_file=tf.name, effort=None, timeout=5,
            pruef_art=pruef_art,
            _kandidaten_fn=lambda: [{"cli": "opencode", "model": _GPT},
                                    {"cli": "opencode", "model": _GLM}],
            _rotation_pfad=str(Path(tf.name).with_suffix(".rotation.json")))
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            code = gc.cmd_check(args)
        report = json.loads(buf.getvalue())
        if mit_stderr:
            return code, report, err.getvalue()
        return code, report
    finally:
        gc.run_adapter = orig
        os.unlink(tf.name)


def _ok(model, raw, rc=0):
    return {"cli": "opencode", "model": model, "adapter_exit": 0,
            "raw_output": raw, "returncode": rc, "error": ""}


_GPT = "openai/gpt-6.1-sol"
_GLM = "opencode-go/deepseek-v4.1-flash"


def _e11_lauf_mit_kennungen(ausfall_plaetze=(), pruef_runde=None):
    """Faehrt cmd_check mit festem Paar/Reserve und sammelt Adapter-Kennungen."""
    orig_adapter = gc.run_adapter
    orig_pairing = gc.waehle_pairing
    aufrufe = []
    start_paar = [("opencode", _GPT), ("opencode", _GLM)]
    reserve = [
        {"cli": "opencode", "model": "openai/gpt-6.1-terra", "familie": "openai"},
        {"cli": "claude", "model": "sonnet", "familie": "anthropic"},
    ]

    def fake_pairing(*_a, **_kw):
        return start_paar, "test", list(reserve)

    def fake_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                     pid_melder=None, **kwargs):
        aufrufe.append(dict(kwargs, cli=cli, model=model))
        platz = int(kwargs["pruef_platz"])
        versuch = int(kwargs["pruef_versuch"])
        if platz in ausfall_plaetze and versuch == 0:
            return {
                "cli": cli, "model": model, "adapter_exit": 1,
                "raw_output": "", "returncode": 1,
                "error": "usage limit has been reached",
                "stderr_tail": "usage limit has been reached",
                "abbruch_grund": "kontingent_erschoepft",
            }
        return {
            "cli": cli, "model": model, "adapter_exit": 0,
            "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": "",
        }

    gc.run_adapter = fake_adapter
    gc.waehle_pairing = fake_pairing
    tf = tempfile.NamedTemporaryFile(
        "w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write("Bitte pruefen.\n")
    tf.close()
    try:
        args = types.SimpleNamespace(
            native="claude", prompt_file=tf.name, effort=None, timeout=5,
            pruef_runde=pruef_runde,
        )
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
        return aufrufe
    finally:
        gc.run_adapter = orig_adapter
        gc.waehle_pairing = orig_pairing
        os.unlink(tf.name)


def test_e11_eine_id_je_lauf_unterschiedliche_plaetze_und_unbekannte_runde():
    aufrufe = _e11_lauf_mit_kennungen()
    assert len(aufrufe) == 2, aufrufe
    ids = {a["pruefung_id"] for a in aufrufe}
    assert len(ids) == 1 and len(next(iter(ids))) == 12, aufrufe
    assert {a["pruef_platz"] for a in aufrufe} == {"0", "1"}, aufrufe
    assert {a["pruef_versuch"] for a in aufrufe} == {"0"}, aufrufe
    assert {a["pruef_runde"] for a in aufrufe} == {"unbekannt"}, aufrufe


def test_e11_ersatz_erbt_platz_und_ist_erster_versuch():
    aufrufe = _e11_lauf_mit_kennungen(ausfall_plaetze={0}, pruef_runde="7")
    ersatz = [a for a in aufrufe if a["pruef_versuch"] == "1"]
    assert len(ersatz) == 1, aufrufe
    assert ersatz[0]["pruef_platz"] == "0", aufrufe
    assert {a["pruef_runde"] for a in aufrufe} == {"7"}, aufrufe


def test_e11_beide_ersatzpruefer_haben_versuch_eins_je_platz():
    aufrufe = _e11_lauf_mit_kennungen(ausfall_plaetze={0, 1})
    ersatz = [a for a in aufrufe if a["pruef_versuch"] == "1"]
    assert len(ersatz) == 2, aufrufe
    assert {a["pruef_platz"] for a in ersatz} == {"0", "1"}, aufrufe
    assert {a["pruef_versuch"] for a in ersatz} == {"1"}, aufrufe


# --- W-LANGSTACK-ZUORDNUNG-1 E1e: Kennung durch BEIDE Tore --------------------
# Tor 1 sitzt in cmd_check/_lauf (Welche Keywords sieht run_adapter UEBERHAUPT),
# Tor 2 in run_adapter (Was haengt an der argv). Ein Test, der run_adapter
# direkt ruft, liefe an Tor 1 vorbei — deshalb laufen alle Faelle hier durch
# cmd_check. Fuer die argv wird der ECHTE run_adapter gefahren und erst an der
# Prozessgrenze (adapter_puls.warte_beobachtet) ersetzt: kein Prozess, kein Netz.

_E1E_SET = "ticket-9001"
_E1E_WELLE = "W-LANGSTACK-ZUORDNUNG-1"


def _e1e_cmd_check(set_id=None, welle_id=None):
    """Gemeinsames Geruest: cmd_check mit festem Paar, args mit Kennung."""
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Bitte pruefen.\n")
    tf.close()
    args = types.SimpleNamespace(
        native="claude", prompt_file=tf.name, effort=None, timeout=5,
        set_id=set_id, welle_id=welle_id,
    )
    return args, tf.name


@contextlib.contextmanager
def _e1e_runtime_umgelenkt():
    """Mitschriften von cmd_check in einen Temp-Ordner statt nach plan/_runtime/."""
    orig = gc.lauf_log._RUNTIME_DIR
    with tempfile.TemporaryDirectory() as tmp:
        gc.lauf_log._RUNTIME_DIR = Path(tmp)
        try:
            yield
        finally:
            gc.lauf_log._RUNTIME_DIR = orig


def _e1e_kennung_ueber_tor_eins(set_id=None, welle_id=None):
    """Sammelt die Kennungs-Keywords, die Tor 1 an run_adapter weitergibt."""
    orig_adapter = gc.run_adapter
    orig_pairing = gc.waehle_pairing
    aufrufe = []

    def fake_pairing(*_a, **_kw):
        return [("opencode", _GPT), ("opencode", _GLM)], "test", []

    def fake_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                     pid_melder=None, **kwargs):
        aufrufe.append(dict(kwargs))
        return {
            "cli": cli, "model": model, "adapter_exit": 0,
            "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": "",
        }

    gc.run_adapter = fake_adapter
    gc.waehle_pairing = fake_pairing
    args, pfad = _e1e_cmd_check(set_id, welle_id)
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), \
                _e1e_runtime_umgelenkt():
            gc.cmd_check(args)
        return aufrufe
    finally:
        gc.run_adapter = orig_adapter
        gc.waehle_pairing = orig_pairing
        os.unlink(pfad)


def _e1e_argv_ueber_beide_tore(set_id=None, welle_id=None):
    """Faehrt den ECHTEN run_adapter und faengt die argv an der Prozessgrenze.

    Zurueck kommen die vollstaendigen argv je Pruefer — ersichtlich ist daran,
    was nach Tor 1 UND Tor 2 wirklich am Adapter ankommt.
    """
    orig_pairing = gc.waehle_pairing
    orig_warte = gc.adapter_puls.warte_beobachtet
    argvs = []
    envelope = json.dumps({
        "cli": "opencode", "model": "m",
        "raw_output": "VERDIKT: GO\n",
        "meta": {"returncode": 0, "run_status": "ok"},
    })

    def fake_pairing(*_a, **_kw):
        return [("opencode", _GPT), ("opencode", _GLM)], "test", []

    def fake_warte(argv, puls_datei=None, on_tick=None, popen_fn=None):
        argvs.append(list(argv))
        return 0, envelope, ""

    gc.waehle_pairing = fake_pairing
    gc.adapter_puls.warte_beobachtet = fake_warte
    args, pfad = _e1e_cmd_check(set_id, welle_id)
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), \
                _e1e_runtime_umgelenkt():
            gc.cmd_check(args)
        return argvs
    finally:
        gc.waehle_pairing = orig_pairing
        gc.adapter_puls.warte_beobachtet = orig_warte
        os.unlink(pfad)


# Lauf-lokale Werte (exe, Prompt-Pfad, Puls-Datei, Pruefungs-UUID) sind je Run
# anders — sie werden auf einen Platzhalter genormt, alles andere bleibt Byte
# fuer Byte.
_E1E_VOLATIL = ("--prompt-file", "--puls-datei", "--pruefung-id", "--papier-datei")


def _e1e_stabilisiere(argv):
    stabil, i = [], 0
    while i < len(argv):
        if argv[i] in _E1E_VOLATIL:
            stabil.extend([argv[i], "<lauf-lokal>"])
            i += 2
        else:
            stabil.append(argv[i])
            i += 1
    return stabil


def _e1e_nach_modell(argvs):
    return {argv[argv.index("--model") + 1]: _e1e_stabilisiere(argv)
            for argv in argvs}


def _e1e_entferne_segment(liste, segment):
    """Entfernt EIN exaktes zusammenhaengendes Vorkommen; None, wenn fehlend."""
    for i in range(len(liste) - len(segment) + 1):
        if liste[i:i + len(segment)] == list(segment):
            return liste[:i] + liste[i + len(segment):]
    return None


def test_e1e_beide_angaben_reisen_mit():
    aufrufe = _e1e_kennung_ueber_tor_eins(set_id=_E1E_SET, welle_id=_E1E_WELLE)
    assert len(aufrufe) == 2, aufrufe
    for kwargs in aufrufe:
        assert kwargs.get("set_id") == _E1E_SET, kwargs
        assert kwargs.get("welle_id") == _E1E_WELLE, kwargs
    argvs = _e1e_argv_ueber_beide_tore(set_id=_E1E_SET, welle_id=_E1E_WELLE)
    assert len(argvs) == 2, argvs
    # W-ABBAU-3 E5: `--kein-run-marker` reist nicht mehr mit (Merker gestrichen).
    segment = ["--set-id", _E1E_SET, "--welle-id", _E1E_WELLE]
    for argv in argvs:
        i = argv.index("--set-id")
        assert argv[i:i + len(segment)] == segment, argv
        assert "--kein-run-marker" not in argv, argv


def test_e1e_nur_set_id_ueberlebt_beide_tore():
    aufrufe = _e1e_kennung_ueber_tor_eins(set_id=_E1E_SET)
    assert len(aufrufe) == 2, aufrufe
    for kwargs in aufrufe:
        assert kwargs.get("set_id") == _E1E_SET, kwargs
        assert "welle_id" not in kwargs, kwargs
    argvs = _e1e_argv_ueber_beide_tore(set_id=_E1E_SET)
    assert len(argvs) == 2, argvs
    for argv in argvs:
        assert argv[argv.index("--set-id") + 1] == _E1E_SET, argv
        assert "--welle-id" not in argv, argv
        # W-ABBAU-3 E5: der Absturz-Merker ist gestrichen, der Adapter kennt
        # `--kein-run-marker` nicht mehr — der Schalter darf nicht mitreisen.
        assert "--kein-run-marker" not in argv, argv


def test_e1e_keine_angabe_kein_keyword_argv_byte_gleich():
    aufrufe = _e1e_kennung_ueber_tor_eins()
    assert len(aufrufe) == 2, aufrufe
    for kwargs in aufrufe:
        assert "set_id" not in kwargs, kwargs
        assert "welle_id" not in kwargs, kwargs
    argvs = _e1e_argv_ueber_beide_tore()
    assert len(argvs) == 2, argvs
    for argv in argvs:
        assert "--set-id" not in argv, argv
        assert "--welle-id" not in argv, argv
        assert "--kein-run-marker" not in argv, argv
    # Byte-Gleichheit im Leerfall: der EINZIGE Unterschied zwischen Lauf mit
    # und ohne Kennung ist exakt das 4-Token-Segment in alter Reihenfolge —
    # damit ist der Leerfall byte-gleich zum Stand vor dem Bau.
    beide = _e1e_nach_modell(
        _e1e_argv_ueber_beide_tore(set_id=_E1E_SET, welle_id=_E1E_WELLE))
    keine = _e1e_nach_modell(argvs)
    assert set(beide) == set(keine), (beide, keine)
    segment = ["--set-id", _E1E_SET, "--welle-id", _E1E_WELLE]
    for modell in beide:
        reduziert = _e1e_entferne_segment(beide[modell], segment)
        assert reduziert is not None, beide[modell]
        assert reduziert == keine[modell], (modell, reduziert, keine[modell])


# --- Befund 2: Selbst-Ablage MUSS vor dem stdout-JSON-Write passieren ------- #
class _AufzeichnenderStdout(io.StringIO):
    """stdout-Ersatz, der den Zeitpunkt seines ersten write() in `events` meldet."""

    def __init__(self, events):
        super().__init__()
        self._events = events

    def write(self, s):
        if s.strip():
            self._events.append("stdout")
        return super().write(s)


class _BrokenPipeStdout(io.StringIO):
    """stdout-Ersatz, der bei nicht-leerem write() BrokenPipeError wirft (| head)."""

    def write(self, s):
        if s.strip():
            raise BrokenPipeError("simulierte gekappte Pipe")
        return len(s)


class _EinvalStdout(io.StringIO):
    """stdout-Ersatz, der bei nicht-leerem write() OSError(EINVAL) wirft — der
    Aufrufer-Verwurf-Fall (PowerShell-Pipeline / abbrechender Python-Aufrufer),
    KEINE BrokenPipeError-Instanz (Befund W2)."""

    def write(self, s):
        if s.strip():
            raise OSError(errno.EINVAL, "simulierter Aufrufer-Handle-Verwurf")
        return len(s)


class _EnospcStdout(io.StringIO):
    """stdout-Ersatz, der einen ECHTEN OSError (ENOSPC) wirft — der darf NICHT
    verschluckt werden (Beleg: der errno-Filter reicht Fremd-Fehler durch)."""

    def write(self, s):
        if s.strip():
            raise OSError(errno.ENOSPC, "kein Platz auf dem Geraet")
        return len(s)


def _run_cmd_check_mit_stdout(stdout_obj, events, verdict="GO"):
    """cmd_check mit gemocktem Paar/Adapter; lauf_log.schreibe_lauf_log wird
    aufgezeichnet (Event 'ablage'). stderr wird verworfen, stdout ist stdout_obj.
    `verdict` steuert das Fremd-Urteil (GO/NO-GO), um die Exit-Code-Erhaltung
    zu belegen."""
    orig_adapter = gc.run_adapter
    orig_pairing = gc.waehle_pairing
    orig_ablage = gc.lauf_log.schreibe_lauf_log
    orig_anhaengen = gc._urteil_anhaengen

    def fake_pairing(*_a, **_kw):
        return [("opencode", _GPT), ("opencode", _GLM)], "test", []

    def fake_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                     pid_melder=None, **kwargs):
        return {
            "cli": cli, "model": model, "adapter_exit": 0,
            "raw_output": "VERDIKT: %s\n" % verdict, "returncode": 0, "error": "",
        }

    def fake_ablage(*_a, **_kw):
        events.append("ablage")
        return "plan/_runtime/<test>.log"

    gc.run_adapter = fake_adapter
    gc.waehle_pairing = fake_pairing
    gc.lauf_log.schreibe_lauf_log = fake_ablage
    gc._urteil_anhaengen = lambda *_a, **_kw: None
    args, pfad = _e1e_cmd_check(set_id=_E1E_SET, welle_id=_E1E_WELLE)
    try:
        with contextlib.redirect_stdout(stdout_obj), \
                contextlib.redirect_stderr(io.StringIO()):
            code = gc.cmd_check(args)
        return code
    finally:
        gc.run_adapter = orig_adapter
        gc.waehle_pairing = orig_pairing
        gc.lauf_log.schreibe_lauf_log = orig_ablage
        gc._urteil_anhaengen = orig_anhaengen
        os.unlink(pfad)


def test_selbstablage_vor_stdout_json_write():
    """Reihenfolge: die Selbst-Ablage liegt VOR dem stdout-JSON-Write, sodass das
    Urteil gesichert ist, bevor eine kaputte Pipe auf stdout ueberhaupt moeglich
    ist (Befund 2)."""
    events = []
    _run_cmd_check_mit_stdout(_AufzeichnenderStdout(events), events)
    assert "ablage" in events and "stdout" in events, events
    assert events.index("ablage") < events.index("stdout"), events


def test_broken_pipe_auf_stdout_toetet_cmd_check_nicht_und_ablage_lief():
    """Kappt der Aufrufer stdout (| head), stirbt cmd_check nicht mit Traceback,
    und die Selbst-Ablage ist trotzdem gelaufen (Guertel und Hosentraeger)."""
    events = []
    # darf NICHT werfen — der BrokenPipeError wird in cmd_check gefangen
    code = _run_cmd_check_mit_stdout(_BrokenPipeStdout(), events)
    assert "ablage" in events, events            # Urteil trotz kaputter Pipe gesichert
    assert code == gc.EX_GO, code                 # sauberer Rueckgabe-Wert, kein Absturz


def test_einval_auf_stdout_wird_gefangen_und_exit_code_bleibt_erhalten():
    """W2-Kern: der AUFRUFER wirft das stdout-Handle weg (OSError EINVAL, KEINE
    BrokenPipeError). Ohne den EINVAL-Fang schluege das als Traceback (rc 1)
    durch. Belegt: (a) kein Traceback, (b) der Urteils-Exit-Code (NO-GO=2)
    bleibt erhalten — er wird NICHT vom Pipe-Fehler auf 1/120 verbogen."""
    events = []
    # NO-GO als Urteil: schuetzt genau den Fall, den die Welle absichert
    code = _run_cmd_check_mit_stdout(_EinvalStdout(), events, verdict="NO-GO")
    assert "ablage" in events, events            # Urteil gesichert
    assert code == gc.EX_NO_GO, code             # Urteils-Exit erhalten, nicht verbogen


def test_fremder_oserror_auf_stdout_wird_durchgereicht():
    """Gegenprobe zum errno-Filter: ein OSError, der NICHT EPIPE/EINVAL ist
    (hier ENOSPC), wird NICHT still verschluckt, sondern durchgereicht — sonst
    verstecke der Fix echte Schreibfehler."""
    events = []
    try:
        _run_cmd_check_mit_stdout(_EnospcStdout(), events)
    except OSError as exc:
        assert exc.errno == errno.ENOSPC, exc.errno
    else:
        raise AssertionError("ENOSPC-OSError haette durchgereicht werden muessen")
    assert "ablage" in events, events            # Ablage lief trotzdem vorher


def _e11_ersatz_mit_rundennaht(runde_fn):
    """Treibt genau einen Ersatz durch die alte/neue Rundennaht."""
    ausgefallen = {
        "cli": "opencode", "model": _GPT, "adapter_exit": 1,
        "returncode": 1, "verdict": None, "raw_output": "",
        "error": "usage limit has been reached",
        "stderr_tail": "usage limit has been reached",
        "abbruch_grund": "kontingent_erschoepft",
    }
    laeuft = gc._judge({
        "cli": "opencode", "model": _GLM, "adapter_exit": 0,
        "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
    })
    reserve = [{
        "cli": "claude", "model": "sonnet", "familie": "anthropic",
    }]
    return gc._ersatz_kette(
        "claude", [("opencode", _GPT), ("opencode", _GLM)],
        [None, None], [ausgefallen, laeuft], reserve, runde_fn,
        types.SimpleNamespace(), melder=lambda _text: None,
    )


def test_e11_rundennaht_mit_keyword_only_kennungen_wird_passend_gerufen():
    gesehen = []

    def runde_fn(paar, effs, nr, erste, *, plaetze, versuche):
        gesehen.append((plaetze, versuche))
        cli, model = paar[0]
        return [{
            "cli": cli, "model": model, "adapter_exit": 0,
            "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
        }]

    _e11_ersatz_mit_rundennaht(runde_fn)
    assert gesehen == [([0], [1])]


def test_e11_rundennaht_mit_alter_viererform_bleibt_nutzbar():
    gesehen = []

    def runde_fn(paar, effs, nr, erste):
        gesehen.append((nr, erste))
        cli, model = paar[0]
        return [{
            "cli": cli, "model": model, "adapter_exit": 0,
            "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
        }]

    _e11_ersatz_mit_rundennaht(runde_fn)
    assert gesehen == [(1, False)]


def test_e11_nicht_inspizierbare_rundennaht_bricht_ersatz_nicht_ab(monkeypatch):
    gesehen = []

    def runde_fn(paar, effs, nr, erste):
        gesehen.append((nr, erste))
        cli, model = paar[0]
        return [{
            "cli": cli, "model": model, "adapter_exit": 0,
            "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
        }]

    original_signature = gc.inspect.signature

    def nicht_lesbar(fn):
        if fn is runde_fn:
            raise ValueError("keine lesbare Signatur")
        return original_signature(fn)

    monkeypatch.setattr(gc.inspect, "signature", nicht_lesbar)
    _e11_ersatz_mit_rundennaht(runde_fn)
    assert gesehen == [(1, False)]


# --------------------------------------------------------------------------- #
# SYS-PRUEFER-ROBUST-01-D2: Konto-Sperre beim Nachruecken folgt dem ECHTEN
# Wechsel-Signal (`ist_wechsel_fall`), nicht mehr allein dem `abbruch_grund`-
# Text. Belegfall: ein Pruefer faellt mit "Monthly usage limit reached" als
# GETYPTEM Anbieter-Fehler aus (`strukturierter_fehler_art="provider"`), endet
# aber ueber die Zeit-Notbremse (`abbruch_grund="notbremse"`, NICHT
# "kontingent...") -> vor D2 blieb `konto_gesperrt` leer und dasselbe tote
# Konto (opencode-go) wurde beim Ersatz erneut gezogen.
#
# W-D2-GEGENCHECK (Herkunftsfilter): das Wechsel-Signal haengt jetzt am
# herkunftsgesicherten `strukturierter_fehler_text` (GATED auf
# art=="provider"), NICHT mehr am rohen stderr_tail-Scan. Dieser Test war unter
# der ersten Fassung ueber den rohen Vier-Felder-Scan gruen und ist hier auf
# den neuen Kanal UMGESTELLT (Regression, kein Verhaltens-Downgrade).
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("art,grund,expected", [
    ("provider", "kontingent_erschoepft", True),
    ("local", "kontingent_erschoepft", False),
    ("provider", "opencode_strukturierter_fehler", False),
])
def test_v244_account_marker_requires_native_limit_stop(art, grund, expected):
    """Nearest D2 notbremse test covers V1, not V2 without stderr proof.

    A provider quote alone is still insufficient for an enduring account ban.
    """
    finding = {
        "abbruch_grund": grund,
        "strukturierter_fehler_art": art,
        "strukturierter_fehler_text": "You have insufficient credits",
    }
    assert gc.ist_anbieter_absage(finding)[0] is expected


@pytest.mark.parametrize("text,cli,grund", [
    ("ChatGPT usage limit reached.", "opencode", "opencode_strukturierter_fehler"),
    ("The ChatGPT user has reached their Subscription Sharing usage limit.", "pi", "pi_assistant_error"),
])
def test_chatgpt_limit_wird_gemerkt(tmp_path, text, cli, grund):
    """Anders als V2: typisierter ChatGPT-Anfang ohne kontingent-Grund."""
    finding = dict(cli=cli, model="openai/test", adapter_exit=1, returncode=1,
                   verdict=None, abbruch_grund=grund,
                   strukturierter_fehler_art="provider",
                   strukturierter_fehler_text=text + " " + "x" * 500)
    assert gc.ist_anbieter_absage(finding) == (True, finding["strukturierter_fehler_text"][:400])
    pfad = str(tmp_path / "sperren.json")
    gc._merke_kontingent_sperren([], [finding], pfad=pfad, melder=lambda _: None)
    from pruefer_rotation import lies_sperren
    assert "openai" in lies_sperren(pfad=pfad)


@pytest.mark.parametrize("text", [
    "ChatGPT usage limit reached.",
    "The ChatGPT user has reached their Subscription Sharing usage limit.",
])
@pytest.mark.parametrize("feld,art,prefix", [
    ("note", "provider", ""), ("raw_output", "provider", ""),
    ("stderr_tail", "provider", ""), ("strukturierter_fehler_text", "local", ""),
    ("strukturierter_fehler_text", "provider", "Zitat: "),
    ("strukturierter_fehler_text", "provider", "\n"),
])
def test_chatgpt_limit_zitat_wird_nicht_gemerkt(text, feld, art, prefix):
    finding = dict(cli="pi", model="openai/test", adapter_exit=1, returncode=1,
                   verdict=None, abbruch_grund="pi_assistant_error",
                   strukturierter_fehler_art=art)
    finding[feld] = prefix + text
    assert gc.ist_anbieter_absage(finding) == (False, "")


def test_d2_notbremse_mit_limit_muster_sperrt_dasselbe_konto():
    ausgefallen = {
        "cli": "opencode", "model": "opencode-go/kimi-k3", "adapter_exit": 1,
        "returncode": 1, "verdict": None, "raw_output": "",
        "error": "Monthly usage limit reached. Resets in 9 days",
        # Herkunftsgesichertes Signal: getyptes Anbieter-Fehlerereignis mit
        # statusCode -> art="provider", Text traegt das Limit-Muster.
        "strukturierter_fehler": True,
        "strukturierter_fehler_art": "provider",
        "strukturierter_fehler_text": "Monthly usage limit reached. Resets in 9 days",
        # ENTSCHEIDEND: NICHT "kontingent..." — die Zeit-Notbremse hat
        # abgebrochen; der Beleg lebt jetzt im herkunftsgesicherten Feld weiter.
        "abbruch_grund": "notbremse",
    }
    # Direkt-Beleg: der Herkunftsfilter erkennt den Fall.
    ja, _grund = gc.ist_wechsel_fall(ausgefallen)
    assert ja is True, ausgefallen
    laeuft = gc._judge({
        "cli": "opencode", "model": _GLM, "adapter_exit": 0,
        "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
    })
    # Beide Reserve-Kandidaten haengen am selben toten Konto "opencode-go" wie
    # der ausgefallene Slot; erst der DRITTE (anderes Konto) darf gezogen werden.
    reserve = [
        {"cli": "opencode", "model": "opencode-go/qwen3.8-max",
         "familie": "moonshot", "konto": "opencode-go"},
        {"cli": "claude", "model": "sonnet",
         "familie": "anthropic", "konto": "claude:anthropic"},
    ]
    gewaehlt = []

    def runde_fn(paar, effs, nr, erste, *, plaetze, versuche):
        gewaehlt.append(paar[0])
        cli, model = paar[0]
        return [{"cli": cli, "model": model, "adapter_exit": 0,
                 "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": ""}]

    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "opencode-go/kimi-k3"), ("opencode", _GLM)],
        [None, None], [ausgefallen, laeuft], reserve, runde_fn,
        types.SimpleNamespace(), melder=lambda _text: None,
    )
    # Das Geschwister-Konto (gleiches Konto, anderes Modell) wurde uebersprungen
    # — gezogen wurde der Kandidat mit dem ANDEREN Konto.
    assert gewaehlt == [("claude", "sonnet")], gewaehlt
    assert historie[0]["ersatz"] == {"cli": "claude", "model": "sonnet"}, historie
    assert findings[0]["cli"] == "claude" and findings[0]["model"] == "sonnet"


def test_d2_leerlauf_ausfall_ist_kein_wechsel_fall_und_sperrt_kein_konto():
    """Negativ: ein Leerlauf-/Rechte-Ausfall ohne Limit-Muster und ohne
    "kontingent"-abbruch_grund ist gar kein Wechsel-Fall — `_ersatz_kette` fasst
    ihn nicht an, ruft keinen Ersatz auf und sperrt folglich auch kein
    Geschwister-Konto."""
    ausgefallen = {
        "cli": "opencode", "model": "opencode-go/kimi-k3", "adapter_exit": 1,
        "returncode": 1, "verdict": None, "raw_output": "",
        "error": "", "stderr_tail": "", "model_error": "",
        "abbruch_beleg": "", "note": "",
        "abbruch_grund": "leerlauf",
    }
    assert gc.ist_wechsel_fall(ausgefallen) == (False, "")
    laeuft = gc._judge({
        "cli": "opencode", "model": _GLM, "adapter_exit": 0,
        "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": "",
    })
    reserve = [{"cli": "opencode", "model": "opencode-go/qwen3.8-max",
                "familie": "moonshot", "konto": "opencode-go"}]
    aufrufe = []

    def runde_fn(paar, effs, nr, erste, *, plaetze, versuche):
        aufrufe.append(paar)
        cli, model = paar[0]
        return [{"cli": cli, "model": model, "adapter_exit": 0,
                 "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": ""}]

    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "opencode-go/kimi-k3"), ("opencode", _GLM)],
        [None, None], [ausgefallen, laeuft], reserve, runde_fn,
        types.SimpleNamespace(), melder=lambda _text: None,
    )
    assert aufrufe == [], aufrufe
    assert verworfen == [] and historie == [], (verworfen, historie)
    assert findings[0] is ausgefallen, findings


def test_d2_fehltreffer_geschuetzt_stderr_zitat_ist_kein_wechsel_fall():
    """Negativ (Fehl-Treffer-Schutz, W-D2-GEGENCHECK): ein Befund OHNE getyptes
    Anbieter-Signal (`strukturierter_fehler=False`), dessen `stderr_tail` das
    Limit-Wort nur ZITIERT (z. B. eine Rechte-Meldung), ist kein Wechsel-Fall.
    Der rohe Vier-Felder-Scan haette hier faelschlich ausgeloest — der
    Herkunftsfilter tut es nicht."""
    ausgefallen = {
        "cli": "opencode", "model": "opencode-go/kimi-k3", "adapter_exit": 1,
        "returncode": 1, "verdict": None, "raw_output": "",
        "error": "",
        "stderr_tail": "permission denied: rule mentions 'usage limit' policy",
        "model_error": "", "abbruch_beleg": "", "note": "",
        "strukturierter_fehler": False,
        "strukturierter_fehler_art": "",
        "strukturierter_fehler_text": "",
        "abbruch_grund": "notbremse",
    }
    assert gc.ist_wechsel_fall(ausgefallen) == (False, "")


def _4034_agy_befund():
    import cli_adapter
    text = ("Individual quota reached. Please upgrade your subscription to "
            "increase your limits. Resets in 101h49m10s.")
    # Belegter stderr-Weg aus #3812 ausgabe.log:159/161, keine result-Huelle.
    stderr = ('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): '
              + text + '","status":"RESOURCE_EXHAUSTED","error_code":429,'
              '"code_kind":"http","retryable":true,"error_id":'
              '"63c2f71a-681b-4c8e-b6da-2c01a1f5c613-1"}\n')
    ev = cli_adapter._agy_stderr_ereignis_aus_zeile(stderr)
    return {
        "cli": "agy", "model": "agy/gemini-4-neon-medium",
        "adapter_exit": 1, "returncode": 3, "verdict": None, "raw_output": "",
        "abbruch_grund": "agy_result_error", "strukturierter_fehler": True,
        "strukturierter_fehler_art": ev.source,
        "strukturierter_fehler_text": ev.text,
        "stderr_tail": stderr,
    }


def test_4034_agy_kontingent_ersetzt_konto():
    """Faengt Abbruch der Ersatz-Kette am agy-Kontingent statt Konto-Wechsel."""
    f = _4034_agy_befund()
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
    laeuft = gc._judge(_ok(_GLM, "VERDIKT: GO"))
    gewaehlt = []

    def runde_fn(paar, effs, nr, erste, *, plaetze, versuche):
        gewaehlt.extend(paar)
        cli, model = paar[0]
        return [{"cli": cli, "model": model, "adapter_exit": 0,
                 "returncode": 0, "raw_output": "VERDIKT: GO", "error": ""}]

    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [(f["cli"], f["model"]), ("opencode", _GLM)],
        [None, None], [f, laeuft], [
            {"cli": "agy", "model": "agy/gemini-3.6-flash-low",
             "familie": "google", "konto": gc.konto(f["model"], cli="agy")},
            {"cli": "claude", "model": "sonnet",
             "familie": "anthropic", "konto": "claude:anthropic"}],
        runde_fn, types.SimpleNamespace(), melder=lambda _text: None)
    assert gewaehlt == [("claude", "sonnet")]
    assert findings[0]["verdict"] == "GO"
    assert verworfen and historie


def test_4034_agy_absage_persistiert_sperre(tmp_path):
    """Sichert #3839-Merker mit einem ueber stderr typisierten Befund ab."""
    import pruefer_rotation
    f = _4034_agy_befund()
    assert gc.ist_anbieter_absage(f)[0] is True
    pfad = str(tmp_path / "rotation.json")
    gc._merke_kontingent_sperren([], [f], pfad=pfad, melder=lambda _text: None)
    assert gc.konto(f["model"], cli="agy") in pruefer_rotation.lies_sperren(pfad)
    assert gc.ist_anbieter_absage({
        **f, "stderr_tail": "AGY_ERROR: local quota file missing"}) == (False, "")


@pytest.mark.parametrize("pruef_art", [None, "plan", "audit", "kontra", "treue", "smoke"])
def test_4034_rotation_freies_konto_vor_gesperrtem_unbenutztem(tmp_path, pruef_art):
    """Faengt reihum, das ein nie benutztes gesperrtes Konto nach vorn hebt."""
    import pruefer_rotation
    roh = [{"cli": "opencode", "model": _GPT},
           {"cli": "opencode", "model": _GLM}]
    gesperrt = gc.konto(_GPT, cli="opencode")
    assert gesperrt != gc.konto(_GLM, cli="opencode")
    pfad = str(tmp_path / "rotation.json")
    assert pruefer_rotation.merke_sperre(
        gesperrt, pfad=pfad, melder=lambda _text: None)[0]
    kandidaten = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh,
        zuletzt=[pruefer_rotation.schluessel("opencode", _GLM)],
        rotation_pfad=pfad, melder=lambda _text: None, pruef_art=pruef_art)
    # #6084 W-MW-12c: auch Smoke behaelt Merker-Konten als letzten Ausweg.
    assert [k["model"] for k in kandidaten] == [_GLM, _GPT]


def test_d2_lokaler_fehler_mit_limit_wort_ist_kein_wechsel_fall():
    """Negativ (Verfeinerung A, W-D2-GEGENCHECK): ein GETYPTER, aber LOKALER
    Fehler (`strukturierter_fehler_art="local"`, kein statusCode), dessen Text
    ein Limit-Wort enthaelt, loest den Kontingent-Match NICHT aus — ein lokaler
    Fehler ist kein Provider-Kontingent-Fall."""
    ausgefallen = {
        "cli": "opencode", "model": "opencode-go/kimi-k3", "adapter_exit": 1,
        "returncode": 1, "verdict": None, "raw_output": "",
        "error": "local error: quota file missing (429 in log line)",
        "stderr_tail": "", "model_error": "", "abbruch_beleg": "", "note": "",
        "strukturierter_fehler": True,
        "strukturierter_fehler_art": "local",
        "strukturierter_fehler_text": "local error: quota file missing (429 in log line)",
        "abbruch_grund": "notbremse",
    }
    assert gc.ist_wechsel_fall(ausgefallen) == (False, "")


def test_ist_ersetzbar_ueberschneidung_beide_muster_ist_modell_nie_konto():
    """Audit-Gegencheck NO-GO gpt-5.6-sol 2026-09-13: ein Anbietertext, der SOWOHL
    ein _MUSTER_LIMIT-Wort (billing/quota) ALS AUCH die Modell-Zugangs-Signatur
    traegt, darf NIE das Konto sperren. (b) hat Vorrang vor (a)."""
    f = {"cli": "opencode", "model": "opencode/glm-x",
         "adapter_exit": 1, "returncode": 1,
         "strukturierter_fehler_art": "provider",
         "strukturierter_fehler_text":
             "Your billing plan does not yet include access to GLM-X (quota tier)",
         "abbruch_grund": "opencode_strukturierter_fehler"}
    # beide Einzelmuster treffen ...
    assert gc.ist_wechsel_fall(f)[0] is True         # Limit-Wort matcht
    assert gc.ist_modell_zugang_fehlt(f)[0] is True  # Zugangs-Signatur matcht
    # ... aber die Auswahl ist Modell-Skip, KEINE Konto-Sperre:
    ja, achse, _grund = gc._ist_ersetzbar(f)
    assert (ja, achse) == (True, "modell")
    assert gc.ist_anbieter_absage(f) == (False, "")  # kein Konto-Merker


def test_exit_go_when_both_go():
    """Beide Pruefer sauber + GO -> Exit 0 / exit_verdict GO."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "VERDIKT GO\nalles gut\n"),
    ])
    assert code == gc.EX_GO == 0, code
    assert report["exit_verdict"] == "GO", report["exit_verdict"]
    assert report["native_key"] == "claude"
    assert all(f["verdict"] == "GO" for f in report["findings"])


def test_exit_no_go_when_one_no_go():
    """Ein NO-GO (beide Laeufe sauber) -> Exit 2, NICHT mehr 0."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "VERDIKT NO-GO\n1. Blocker: x\n"),
    ])
    assert code == gc.EX_NO_GO == 2, code
    assert report["exit_verdict"] == "NO-GO", report["exit_verdict"]
    verdicts = sorted((f["verdict"] or "NONE") for f in report["findings"])
    assert verdicts == ["GO", "NO-GO"], verdicts


def test_exit_secret_riegel():
    """Ein Pruefer im Geheimnis-Riegel (adapter_exit 3) -> Exit 3."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        {"cli": "opencode", "model": _GLM, "adapter_exit": 3,
         "raw_output": "", "returncode": None, "error": "Geheimnis erkannt"},
    ])
    assert code == gc.EX_SECRET == 3, code
    assert report["exit_verdict"] == "SECRET", report["exit_verdict"]


def test_exit_run_error_adapter_exit():
    """adapter_exit != 0 (kein Secret) -> Exit 1."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        {"cli": "opencode", "model": _GLM, "adapter_exit": 4,
         "raw_output": "", "returncode": None, "error": "Binary weg"},
    ])
    assert code == gc.EX_RUN_ERROR == 1, code
    assert report["exit_verdict"] == "LAUF-FEHLER", report["exit_verdict"]


def test_exit_run_error_inner_returncode():
    """Innerer returncode != 0 trotz adapter_exit 0 -> Exit 1 (GO wertlos)."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "VERDIKT GO\n", rc=2),
    ])
    assert code == gc.EX_RUN_ERROR == 1, code
    assert report["exit_verdict"] == "LAUF-FEHLER", report["exit_verdict"]


def test_exit_unparsed_without_no_go():
    """Kein NO-GO, aber ein Verdikt None -> Exit 4, NIEMALS 0."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "ich habe keine Meinung dazu\n"),
    ])
    assert code == gc.EX_UNPARSED == 4, code
    assert report["exit_verdict"] == "UNPARSBAR", report["exit_verdict"]
    assert any(f["verdict"] is None for f in report["findings"])


def test_exit_precedence_secret_beats_no_go():
    """Praezedenz: Secret schlaegt NO-GO (und damit auch Lauf-Fehler)."""
    code, report = _run_check("claude", [
        {"cli": "opencode", "model": _GPT, "adapter_exit": 3,
         "raw_output": "", "returncode": None, "error": "Geheimnis erkannt"},
        _ok(_GLM, "VERDIKT NO-GO\n1. Blocker: x\n"),
    ])
    assert code == gc.EX_SECRET == 3, code
    assert report["exit_verdict"] == "SECRET", report["exit_verdict"]


def test_exit_precedence_run_error_beats_no_go():
    """Praezedenz: unsauberer Lauf schlaegt ein NO-GO des anderen Pruefers."""
    code, _ = _run_check("claude", [
        {"cli": "opencode", "model": _GPT, "adapter_exit": 1,
         "raw_output": "", "returncode": None, "error": "IO kaputt"},
        _ok(_GLM, "VERDIKT NO-GO\n1. Blocker: x\n"),
    ])
    assert code == gc.EX_RUN_ERROR == 1, code


def test_report_json_shape_unveraendert():
    """Das bestehende stdout-JSON bleibt vollstaendig; exit_verdict kommt DAZU."""
    _, report = _run_check("claude", [_ok(_GPT, "VERDIKT GO\n"), _ok(_GLM, "VERDIKT GO\n")])
    for key in ("native", "native_key", "prompt_file", "findings", "hinweis"):
        assert key in report, key
    assert "exit_verdict" in report
    for f in report["findings"]:
        for key in ("cli", "model", "adapter_exit", "adapter_status",
                    "returncode", "verdict", "blockers", "note",
                    "raw_output", "raw_output_truncated"):
            assert key in f, key


def test_raw_output_in_jedem_finding():
    """Der Pruefer-Rohtext bleibt erhalten (Ersatz fuer das entfallene --out-Log)."""
    code, report = _run_check("claude", [
        _ok(_GPT, "Analyse GPT ausfuehrlich\nVERDIKT GO\n"),
        _ok(_GLM, "Analyse GLM ausfuehrlich\nVERDIKT GO\n"),
    ])
    assert code == gc.EX_GO, code
    for f in report["findings"]:
        assert f["raw_output"], f
        assert "ausfuehrlich" in f["raw_output"], f["raw_output"]
        assert f["raw_output_truncated"] is False, f


def test_raw_output_auch_bei_unparsbar_und_lauf_fehler():
    """Gerade der UNPARSBAR-Fall (Exit 4) darf den Rohtext NICHT verlieren."""
    code, report = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "ich habe keine Meinung dazu, aber hier mein Gedankengang\n"),
    ])
    assert code == gc.EX_UNPARSED, code
    unparsed = [f for f in report["findings"] if f["verdict"] is None]
    assert unparsed, report["findings"]
    assert "Gedankengang" in unparsed[0]["raw_output"], unparsed[0]

    # Lauf-Fehler-Pfad (frueher Return in _judge) traegt die Felder ebenfalls.
    _code2, report2 = _run_check("claude", [
        _ok(_GPT, "VERDIKT GO\n"),
        {"cli": "opencode", "model": _GLM, "adapter_exit": 4,
         "raw_output": "", "returncode": None, "error": "Timeout"},
    ])
    for f in report2["findings"]:
        assert "raw_output" in f and "raw_output_truncated" in f, f


def test_raw_output_kuerzung_nur_wenn_noetig():
    """Kuerzung erst oberhalb RAW_OUTPUT_MAX — und dann mit gesetztem Flag."""
    assert gc.RAW_OUTPUT_MAX >= 20000
    kurz = "x" * 100
    text, trunc = gc._keep_raw(kurz)
    assert text == kurz and trunc is False

    lang = "A" * (gc.RAW_OUTPUT_MAX + 5000) + "\nVERDIKT GO\n"
    text2, trunc2 = gc._keep_raw(lang)
    assert trunc2 is True
    # Das ENDE (Verdikt/Blocker) bleibt erhalten, keine stille Kuerzung.
    assert text2.endswith("VERDIKT GO\n")
    assert len(text2) <= gc.RAW_OUTPUT_MAX + len(gc._TRUNC_MARK)


def test_unparsbar_zeigt_rohtext_auszug_auf_stderr():
    """UNPARSBAR: die stderr-Zusammenfassung zeigt den Rohtext-Schwanz."""
    orig = gc.run_adapter
    marker = "SO SPRACH DER PRUEFER ZULETZT"

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                         pid_melder=None, **kwargs):
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "viel text davor\n" + marker + "\n",
                "returncode": 0, "error": ""}

    gc.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write("Diff.\n")
    tf.close()
    err = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=5)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = gc.cmd_check(args)
    finally:
        gc.run_adapter = orig
        os.unlink(tf.name)
    assert code == gc.EX_UNPARSED, code
    assert marker in err.getvalue(), err.getvalue()
    assert "Rohtext" in err.getvalue()


def _lauf_log_text(fn):
    """Laesst `fn` laufen und gibt den Befund-Text zurueck, den cmd_check an
    lauf_log.schreibe_lauf_log uebergibt (= exakt der Text des Pruef-Logs)."""
    orig = gc.lauf_log.schreibe_lauf_log
    gefangen = []

    def fake_ablage(text, **_kw):
        gefangen.append(text)
        return "plan/_runtime/<test>.log"

    gc.lauf_log.schreibe_lauf_log = fake_ablage
    try:
        ergebnis = fn()
    finally:
        gc.lauf_log.schreibe_lauf_log = orig
    assert gefangen, "lauf_log wurde nicht aufgerufen"
    return gefangen[0], ergebnis


def test_no_go_ohne_blockers_zeigt_rohtext_im_log():
    """NO-GO mit Begruendung VOR der Verdikt-Zeile: extract_verdict sieht nur
    Zeilen NACH dem Verdikt, deshalb landet der Grund nicht in f["blockers"]
    und das Log zeigte bisher nur 'Verdikt: NO-GO' ohne jeden Grund (Belege
    #721/#720). Jetzt geht der ganze Rohtext ins Log."""
    def lauf():
        return _run_check("claude", [
            _ok(_GLM, "VERDIKT: GO\n"),
            _ok(_GPT, "Grund: der Plan unterschlaegt die Pruef-Frage B\n"
                      "VERDIKT: NO-GO\n"),
        ])
    text, (code, report) = _lauf_log_text(lauf)
    assert code == gc.EX_NO_GO, code
    f = [x for x in report["findings"] if x["model"] == _GPT][0]
    assert f["verdict"] == "NO-GO" and not f["blockers"], f
    assert "Rohtext" in text, text
    assert "| Grund: der Plan unterschlaegt die Pruef-Frage B" in text, text


def test_no_go_mit_blockern_bleibt_wie_heute():
    """Kontroll-Fall: NO-GO mit Blocker-Zeilen NACH dem Verdikt zeigt die
    Blocker wie bisher und macht den Rohtext-Block NICHT zusaetzlich auf."""
    def lauf():
        return _run_check("claude", [
            _ok(_GLM, "VERDIKT: GO\n"),
            _ok(_GPT, "VERDIKT: NO-GO\n"
                      "Blocker: Pruef-Frage B fehlt im Plan\n"),
        ])
    text, (code, report) = _lauf_log_text(lauf)
    assert code == gc.EX_NO_GO, code
    f = [x for x in report["findings"] if x["model"] == _GPT][0]
    assert len(f["blockers"]) == 1, f
    assert "Blocker: Pruef-Frage B fehlt im Plan" in text, text
    assert "Rohtext" not in text, text


def test_argparse_usage_kollidiert_nicht_mit_no_go():
    """Aufruf-Fehler -> Exit 1 (EX_RUN_ERROR), NIE 2 (das ist der NO-GO-Slot)."""
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            gc.main([])          # --native/--prompt-file fehlen
    except SystemExit as exc:
        assert exc.code == gc.EX_RUN_ERROR, exc.code
        assert exc.code != gc.EX_NO_GO
    else:
        raise AssertionError("argparse haette abbrechen muessen")


def test_exit_constants_vertrag():
    """Die Konstanten tragen den dokumentierten Vertrag."""
    assert (gc.EX_GO, gc.EX_RUN_ERROR, gc.EX_NO_GO, gc.EX_SECRET, gc.EX_UNPARSED) == (0, 1, 2, 3, 4)
    assert gc.EXIT_VERDICT_LABEL[gc.EX_SECRET] == "SECRET"
    assert gc.EXIT_VERDICT_LABEL[gc.EX_UNPARSED] == "UNPARSBAR"


def test_native_familie_kennt_alle_erreichbaren_keys():
    """Alle Native-Schluessel werden ohne eingefrorene Paarliste normalisiert.
    `opencode:kimi` ist seit KADER H2 (Hans 2026-10-01) raus — ein Router-Native
    auf Kimi ist jetzt 'unbekannt' statt akzeptiert."""
    native_by_key = {
        "claude": "claude",
        "codex": "codex",
        "opencode:glm": "opencode:glm-5.2",
        "opencode:gpt": "opencode:gpt-5.6-sol",
        "opencode:deepseek": "opencode:deepseek-flash",
        "agy:gemini": "agy:gemini-3.6-flash-low",
    }
    assert set(gc.NATIVE_FAMILIE) == set(native_by_key)
    for key, native in native_by_key.items():
        assert gc._normalize_native(native) == key


# --------------------------------------------------------------------------- #
# W-CODEX-NATIVE-FIX-1 — `codex` als Router-Native zugelassen.
# --------------------------------------------------------------------------- #

def test_native_familie_codex_ist_openai_identitaet():
    """Der Native-Schluessel `codex` traegt die Openai-FamilienIDENTITAET fuer
    die Paarpruefung. Keine Modellfreigabe-Form: der Schluessel ist keine
    Modell-ID und legt keinen Karten-Eintrag an."""
    assert gc.NATIVE_FAMILIE["codex"] == "openai"
    assert gc._normalize_native("codex") == "codex"
    assert gc._normalize_native("Codex ") == "codex"


def test_codex_native_laeuft_durch_cmd_check_ohne_anbieter():
    """Normaler cmd_check-Ablauf mit --native codex: zwei Faked-Pruefer aus zwei
    Familien antworten (kein Anbieterzugriff), der Native-Key wird als
    Openai-Familien-Identitaet gefuehrt, Ergebnis-/Run-Metadaten bleiben."""
    code, report = _run_check("codex", [
        _ok(_GPT, "VERDIKT GO\n"),
        _ok(_GLM, "VERDIKT GO\n"),
    ])
    assert code == gc.EX_GO == 0, code
    assert report["exit_verdict"] == "GO", report["exit_verdict"]
    assert report["native"] == "codex"
    assert report["native_key"] == "codex"
    assert report["prompt_file"], report
    familien = {gc.familie(f["model"]) for f in report["findings"]}
    assert "openai" in familien and familien != {"openai"}, familien
    for f in report["findings"]:
        assert f["verdict"] == "GO", f
        assert f["adapter_exit"] == 0 and f["returncode"] == 0, f


def test_unkannter_native_wird_vor_modellaufruf_abgelehnt():
    """Fail-closed bleibt: ein unbekannter Native-Wert endet mit Exit 1, BEVOR
    ein Pruefer-Modell angerufen wird (kein Aufruf belegt)."""
    lauf_oberflaeche = {"orig": gc.run_adapter, "aufrufe": 0}

    def spion(*_a, **_kw):
        lauf_oberflaeche["aufrufe"] += 1
        raise AssertionError("kein Modell-Call bei unbekanntem Native")

    gc.run_adapter = spion
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Diff.\n")
    tf.close()
    err = io.StringIO()
    try:
        args = types.SimpleNamespace(native="nichts-echtes",
                                     prompt_file=tf.name, effort=None,
                                     timeout=0)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            code = gc.cmd_check(args)
        assert code == gc.EX_RUN_ERROR == 1, code
        assert "unbekannt" in err.getvalue(), err.getvalue()
        assert "erlaubt" in err.getvalue() and "codex" in err.getvalue(), err.getvalue()
        assert lauf_oberflaeche["aufrufe"] == 0
    finally:
        gc.run_adapter = lauf_oberflaeche["orig"]
        os.unlink(tf.name)


# --------------------------------------------------------------------------- #
# W-DEEPSEEK-NATIVE-1 — opencode/deepseek-* als Native zugelassen.
# --------------------------------------------------------------------------- #

def test_normalize_native_deepseek():
    """opencode:deepseek-<suffix> und opencode:deepseek/<suffix> -> opencode:deepseek."""
    assert gc._normalize_native("opencode:deepseek-flash") == "opencode:deepseek"
    assert gc._normalize_native("opencode:deepseek/deepseek-flash") == "opencode:deepseek"


def test_native_familie_deepseek():
    """Der neue Native-Schluessel traegt die (im Haus zugelassene) Familie deepseek."""
    assert gc.NATIVE_FAMILIE["opencode:deepseek"] == "deepseek"


def test_familie_deepseek_modelle():
    """familie() kennt das belegte deepseek-Modell aus model_registry
    (HERSTELLER_BELEGT, model_registry.py:127-131)."""
    assert gc.familie("opencode/deepseek-v4-flash-free") == "deepseek"


def test_fremdheit_riegel_deepseek_pairing():
    """Das neue Paar kommt durch den Fremdheits-Riegel; ein deepseek-eigenes
    Paar wird weiter fail-closed abgelehnt (egal ob als native-eigen
    erkannt oder als Familie-unbekannt — beides lehnt ab)."""
    ok, grund = gc.assert_pairing_fremd(
        "opencode:deepseek", [("claude", "claude-sonnet-5-6"), ("opencode", _GPT)])
    assert ok, grund
    # Belegtes deepseek-Modell mit Freigabe ist auch beim deepseek-Native erlaubt.
    eigen_paar = [("opencode", "opencode-go/deepseek-v4.1-flash"), ("opencode", _GPT)]
    ok, grund = gc.assert_pairing_fremd("opencode:deepseek", eigen_paar)
    assert ok, grund
    # Bekannte Familie ohne Karten-Freigabe wird weiterhin abgelehnt.
    unbek_paar = [("opencode", "opencode/deepseek-v4-flash-free"),
                   ("opencode", _GPT)]
    ok, grund = gc.assert_pairing_fremd("opencode:deepseek", unbek_paar)
    assert not ok, grund
    assert "Freigabe" in grund


# --------------------------------------------------------------------------- #
# W-NEU-ADAPTER-ZUSTAND-1b — der vierte Aufrufer (Pruef-Weg).
# Der Grund darf nicht verworfen werden (A2) + Puls-Durchreichung JE PRUEFER.
# Alles gemockt ueber die warte_beobachtet-Naht: kein echtes Modell, kein Geld.
# --------------------------------------------------------------------------- #

import adapter_puls  # noqa: E402


def test_u_default_timeout_ist_aus():
    """D1 zieht in gegencheck.py nach: keine Zeitgrenze ab Werk (vorher 600)."""
    assert gc.DEFAULT_TIMEOUT == 0, gc.DEFAULT_TIMEOUT


def _fake_adapter_lauf(stdout_text, rc, gesehen=None):
    """warte_beobachtet-Naht: (rc, stdout, stderr) ohne echten Prozess.

    `gesehen` sammelt (falls gesetzt) die Puls-Datei-Pfade je Aufruf — damit
    laesst sich belegen, dass die zwei parallelen Pruefer NICHT dieselbe Datei
    benutzen.
    """
    def _fake(argv, puls_datei, on_tick=None, **kw):
        if gesehen is not None:
            gesehen.append(puls_datei)
        if on_tick is not None:
            on_tick({"zustand": "arbeitet", "bytes_stdout": 0, "bytes_stderr": 12,
                     "ruhe_s": 0.0, "treffer": None})
        return rc, stdout_text, "stderr-rest"
    return _fake


_ABBRUCH_ENVELOPE = json.dumps({
    "cli": "opencode", "model": "x", "raw_output": "",
    "meta": {"returncode": None, "run_status": "abgebrochen",
             "abbruch_grund": "kontingent_erschoepft",
             "abbruch_beleg": "usage limit has been reached",
             "zustand": "blockiert"}})


def test_v_run_adapter_liest_envelope_auch_bei_exit_1():
    """(1) Exit != 0 MIT parsbarer Envelope -> die meta-Felder erreichen den
    Aufrufer. Vorher wurde bei Exit != 0 gar nicht erst geparst (gegencheck.py
    :386 `if cp.returncode == 0:`) — der Grund war weg."""
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf(_ABBRUCH_ENVELOPE, 1)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == 1, res
    assert res["abbruch_grund"] == "kontingent_erschoepft", res
    assert res["run_status"] == "abgebrochen" and res["zustand"] == "blockiert", res
    assert "kontingent_erschoepft" in adapter_puls.grund_text(res)


def test_w_grund_steht_in_note_und_als_feld_im_report():
    """(2) Derselbe Fall E2E: der Grund steht woertlich im finding["note"] UND
    als eigenes Feld im stdout-JSON. Ein Mensch liest 'kontingent_erschoepft',
    nicht bloss 'Lauf-Fehler'."""
    abbruch = {"cli": "opencode", "model": _GPT, "adapter_exit": 1,
               "raw_output": "", "returncode": None, "error": "",
               "abbruch_grund": "kontingent_erschoepft",
               "abbruch_beleg": "usage limit has been reached",
               "run_status": "abgebrochen", "zustand": "blockiert"}
    code, report = _run_check("claude", [
        abbruch,
        _ok(_GLM, "VERDIKT GO\n"),
    ])
    assert code == gc.EX_RUN_ERROR, code
    f = [x for x in report["findings"] if x["model"] == _GPT][0]
    assert "kontingent_erschoepft" in f["note"], f["note"]
    assert "abgebrochen" in f["note"] and "blockiert" in f["note"], f["note"]
    assert f["abbruch_grund"] == "kontingent_erschoepft", f
    assert f["run_status"] == "abgebrochen" and f["zustand"] == "blockiert", f
    assert "usage limit" in f["abbruch_beleg"], f


def test_x_ohne_json_bleibt_das_alte_verhalten():
    """(3) Exit != 0 OHNE JSON auf stdout (Adapter starb vor jeder Ausgabe) ->
    stderr-Auszug wie bisher, kein Absturz, kein neuer Fehlerpfad."""
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf("", 5)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == 5 and res["abbruch_grund"] is None, res
    assert res["error"] == "stderr-rest", res


def _fake_adapter_mit_stderr(stdout_text, rc, stderr_text):
    """warte_beobachtet-Naht mit EIGENEM stderr — fuer die Grund-Uebernahme."""
    def _fake(argv, puls_datei, on_tick=None, **kw):
        return rc, stdout_text, stderr_text
    return _fake


# Realistischer Adapter-stderr: die S1-1-Zeile, der lange --add-dir-Hinweis und
# erst danach die Ursache. Nachgerechnet aus der echten Meldung
# (`cli_adapter.py:4584-4616`): "FEHLER:" beginnt bei Zeichen 532.
_ADAPTER_STDERR_LANG = (
    "[S1-1] Lauf arbeitet in "
    "C:\\Users\\Nutzer\\AppData\\Local\\Temp\\ks_pruef_ordner_3120\\betrieb (parameter:workspace_root) "  # benutzerpfad-ok: reine Textdaten (synthetischer Adapter-stderr)
    "· Steuerbaum C:\\Users\\Nutzer\\AppData\\Local\\Temp\\ks_pruef_ordner_3120\\betrieb\n"  # benutzerpfad-ok: reine Textdaten (synthetischer Adapter-stderr)
    "HINWEIS (S1-1): cli=opencode kennt kein gemessenes `--add-dir` — der Steuerbaum "
    "C:\\Users\\Nutzer\\AppData\\Local\\Temp\\ks_pruef_ordner_3120\\betrieb ist fuer diesen Lauf "  # benutzerpfad-ok: reine Textdaten (synthetischer Adapter-stderr)
    "NICHT zusaetzlich freigegeben. Rollen und Regeln muessen im Arbeitsverzeichnis liegen "
    "(Verzeichnis-Verknuepfung S1-3 verworfen 2026-11-04, #1226; Ersatz: Ticket mit Marke "
    "projekt:<name>, dann scripts/orca_ticket.py auf <nr>).\n"
    "FEHLER: opencode 1.19.6 ist nicht startfaehig (Pin 1.19.0) — opencode wird NICHT gestartet.\n"
)


@pytest.mark.parametrize("rc", [2, 5])
def test_3120_grund_kommt_aus_der_fehler_zeile(rc):
    """Audit #3120 Einwand 2: der Grund ist die `FEHLER:`-Zeile, auch wenn sie
    hinter den Hinweisen steht; ein Anfangsschnitt traegt nur Hinweistext."""
    assert _ADAPTER_STDERR_LANG.index("FEHLER:") > 500, \
        "die Fixture muss die gemessene Lage nachstellen (>500 Zeichen Hinweis)"
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_mit_stderr("", rc, _ADAPTER_STDERR_LANG)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == rc
    assert res["error"].startswith("FEHLER: "), res["error"]
    assert "nicht startfaehig" in res["error"] and "1.19.0" in res["error"]
    assert "S1-1" not in res["error"], "Hinweis statt Ursache uebernommen"


def test_3120_grund_ohne_fehler_zeile_ist_das_ende():
    """Ohne `FEHLER:`-Zeile bleibt das ENDE ohne Hinweiszeilen —
    begrenzt auf `STDERR_GRUND_MAX`, nie der Anfang."""
    ende = "letzte Zeile vor dem Abbruch"
    text = "erste Zeile " * 100 + "\n" + ende
    grund = gc._adapter_fehler_grund(text)
    assert grund.endswith(ende) and len(grund) == gc.STDERR_GRUND_MAX, grund
    assert gc._adapter_fehler_grund("") == ""
    assert gc._adapter_fehler_grund("nur Text") == "nur Text"
    assert gc._adapter_fehler_grund(
        text + "\nHINWEIS (S1-1): --add-dir ist nicht freigegeben\n[S1-1] Arbeitsordner") == grund
    # Die FEHLER-Zeilen gewinnen, mehrere werden zusammengefasst.
    assert gc._adapter_fehler_grund(
        "Hinweis\nFEHLER: eins\nFEHLER (Papier): zwei") == "FEHLER: eins FEHLER (Papier): zwei"


@pytest.mark.parametrize("rc", [2, 5])
def test_3297_nur_hinweiszeilen_sind_keine_fehlerursache(monkeypatch, rc):
    text = _ADAPTER_STDERR_LANG.split("FEHLER:", 1)[0]
    monkeypatch.setattr(adapter_puls, "warte_beobachtet",
                        _fake_adapter_mit_stderr("", rc, text))
    with contextlib.redirect_stderr(io.StringIO()):
        res = gc.run_adapter("opencode", "fixture", "prompt.txt", 0)
    assert res["adapter_exit"] == rc
    assert res["error"] == "nur Hinweiszeilen, kein Fehlertext"
    assert "--add-dir" not in res["error"] and "S1-1" not in res["error"]


def test_3120_konstruktionsfehler_gruende_tragen_die_ursache():
    """`konstruktionsfehler.gruende` (und damit der Haltgrund) enthaelt die
    Ursache, nicht nur den Hinweis-Wortlaut."""
    grund = gc._adapter_fehler_grund(_ADAPTER_STDERR_LANG)
    finding = gc._judge({"cli": "opencode", "model": _GLM, "adapter_exit": 2,
                          "raw_output": "", "returncode": None, "error": grund})
    assert "FEHLER: opencode" in finding["note"], finding["note"]
    assert "nicht startfaehig" in finding["note"]


def test_y_zwei_pruefer_zwei_verschiedene_puls_dateien():
    """(4) DER teure Fehler waere eine GETEILTE Puls-Datei: die zwei Pruefer
    laufen parallel im ThreadPoolExecutor, eine gemeinsame Datei wuerde ihre
    Zustaende ineinanderruehren. Belegt ueber die echte run_adapter-Mechanik
    (nur der Prozess-Start ist gemockt)."""
    gesehen = []
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf(
        json.dumps({"raw_output": "VERDIKT GO\n", "meta": {"returncode": 0}}),
        0, gesehen=gesehen)
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Bitte pruefen.\n")
    tf.close()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=0)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
    finally:
        adapter_puls.warte_beobachtet = orig
        os.unlink(tf.name)
    assert len(gesehen) == 2, gesehen
    assert gesehen[0] != gesehen[1], gesehen
    # Der Name muss den Slot erkennbar machen (sonst ist im Betrieb nicht
    # zuzuordnen, welcher Pruefer haengt).
    assert all("gegencheck_puls_" in p for p in gesehen), gesehen
    namen = sorted(os.path.basename(p) for p in gesehen)
    assert len(set(namen)) == 2 and all("gegencheck_puls_" in n for n in namen), namen


def test_z_puls_datei_wird_geloescht_auch_bei_fehlschlag():
    """(5) Kein Zustand, der einen Lauf ueberlebt — weder nach einem sauberen
    Lauf noch, wenn der Start selbst scheitert (OSError-Zweig)."""
    gesehen = []
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf("", 0, gesehen=gesehen)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert len(gesehen) == 1 and not os.path.exists(gesehen[0]), gesehen

    kaputt = []

    def _explodiert(argv, puls_datei, on_tick=None, **kw):
        kaputt.append(puls_datei)
        raise OSError("Start fehlgeschlagen")

    adapter_puls.warte_beobachtet = _explodiert
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == 1, res
    assert len(kaputt) == 1 and not os.path.exists(kaputt[0]), kaputt


def _argv_eines_laufs(cli):
    """Das argv, mit dem `run_adapter` den Adapter startet — ohne echten Lauf."""
    gesehen = []

    def _fake(argv, puls_datei, on_tick=None, **kw):
        gesehen.append(list(argv))
        return 0, "", ""

    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            gc.run_adapter(cli, "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert len(gesehen) == 1, gesehen
    return gesehen[0]


def test_zb_pruefer_laeuft_unter_der_rolle_nur_auf_dem_opencode_weg():
    """SYS-PRUEFER-ROLLE-01 W2: der Rollen-Knopf haengt am Pruef-Aufruf — und
    NUR am OpenCode-Zweig.

    Warum die Trennung kein Schoenheitsfehler ist: `cli_adapter` weist einen
    Rollen-Wert fuer `--cli claude` fail-closed mit Exit 2 ab (:1081-1087,
    SYS-NEUTRAL-REST A4), weil fuer Claude headless kein gemessener Schalter
    existiert, der eine Rollendatei aus dem Projekt laedt. Haengte die Zeile
    unbedingt, waere JEDER Claude-Pruefer sofort ein Aufruf-Fehler statt eines
    Urteils — der Riegel haette das Pruef-Tor zerlegt, das er schuetzen soll.
    """
    argv_oc = _argv_eines_laufs("opencode")
    assert "--rolle" in argv_oc, argv_oc
    assert argv_oc[argv_oc.index("--rolle") + 1] == gc.PRUEFER_ROLLE, argv_oc
    assert gc.PRUEFER_ROLLE == "ks-pruefer", gc.PRUEFER_ROLLE

    argv_cl = _argv_eines_laufs("claude")
    assert "--rolle" not in argv_cl, argv_cl


def test_e11_pruefkennungen_erreichen_das_adapter_argv():
    gesehen = []

    def _fake(argv, puls_datei, on_tick=None, **kw):
        gesehen.append(list(argv))
        return 0, "", ""

    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake
    try:
        gc.run_adapter(
            "opencode", "x", "prompt.txt", 0,
            pruefung_id="p123", pruef_runde="4", pruef_platz="1",
            pruef_versuch="2",
        )
    finally:
        adapter_puls.warte_beobachtet = orig
    argv = gesehen[0]
    for name, wert in (
        ("--pruefung-id", "p123"), ("--pruef-runde", "4"),
        ("--pruef-platz", "1"), ("--pruef-versuch", "2"),
    ):
        assert argv[argv.index(name) + 1] == wert, argv


def test_e11a1_pruefkennungen_erreichen_ergebnis_und_finding():
    envelope = json.dumps({
        "raw_output": "VERDIKT: GO\n",
        "meta": {"returncode": 0},
    })
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf(envelope, 0)
    try:
        res = gc.run_adapter(
            "opencode", "x", "prompt.txt", 0,
            pruefung_id="p123", pruef_runde="4", pruef_platz="1",
            pruef_versuch="2",
        )
    finally:
        adapter_puls.warte_beobachtet = orig
    finding = gc._judge(res)
    kennungen = {
        "pruefung_id": "p123", "pruef_runde": "4",
        "pruef_platz": "1", "pruef_versuch": "2",
    }
    for name, wert in kennungen.items():
        assert res[name] == wert
        assert finding[name] == wert
    assert finding["verdict"] == "GO"
    assert finding["adapter_exit"] == 0 and finding["returncode"] == 0


def _e11a1_finding(platz, versuch, **werte):
    finding = {
        "pruefung_id": "pruefung-1",
        "pruef_runde": "1",
        "pruef_platz": str(platz),
        "pruef_versuch": str(versuch),
        "adapter_exit": 0,
        "returncode": 0,
        "verdict": "GO",
        "note": "",
    }
    finding.update(werte)
    return finding


def test_e11a1_fuenf_urteile_retention_und_secret_kommentar(monkeypatch):
    findings = [
        _e11a1_finding(0, 0),
        _e11a1_finding(1, 0, verdict="NO-GO"),
        _e11a1_finding(2, 0, verdict=None, note="kein Urteil"),
        _e11a1_finding(3, 0, adapter_exit=1, returncode=None,
                       verdict=None, abbruch_grund="kontingent_erschoepft"),
    ]
    verworfen = [
        _e11a1_finding(4, 0, adapter_exit=gc._ADAPTER_EXIT_SECRET,
                       returncode=None, verdict=None,
                       note="DIESER TEXT DARF NICHT HINAUS"),
    ]
    aufrufe = _langfuse_installieren(
        monkeypatch, [_langfuse_huelle(i, 0) for i in range(5)])

    gc._urteil_anhaengen(findings, verworfen, "pruefung-1")

    posts = [a for a in aufrufe if a[0] == "POST"]
    nach_id = {p[3]["observationId"]: p[3] for p in posts}
    assert [nach_id["obs-%d-0" % i]["value"] for i in range(5)] == [
        "GO", "NO-GO", "UNPARSBAR", "LAUF-FEHLER", "SECRET"]
    assert nach_id["obs-2-0"]["comment"] == "kein Urteil"
    assert "kontingent_erschoepft" in nach_id["obs-3-0"]["comment"]
    assert "comment" not in nach_id["obs-4-0"]


def test_e11a1_suche_filtert_nach_kennung_und_hat_limit(monkeypatch):
    aufrufe = _langfuse_installieren(monkeypatch, [_langfuse_huelle(0, 0)])

    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")

    suche = [a for a in aufrufe if a[0] == "GET" and "observations" in a[1]][0]
    assert json.loads(suche[2]["filter"]) == [{
        "type": "stringObject", "column": "metadata", "key": "pruefung_id",
        "operator": "=", "value": "pruefung-1"}]
    assert gc.E11A1_SUCHE_LIMIT == 50


def test_e11a1_no_go_bleibt_bei_child_fehler_im_feedback(monkeypatch):
    aufrufe = _langfuse_installieren(monkeypatch, [_langfuse_huelle(0, 0)])

    gc._urteil_anhaengen([
        _e11a1_finding(0, 0, verdict="NO-GO", returncode=1),
    ], [], "pruefung-1")

    posts = [a for a in aufrufe if a[0] == "POST"]
    assert [p[3]["value"] for p in posts] == ["NO-GO"]


def test_e11a1_go_wird_bei_child_fehler_lauffehler_im_feedback(monkeypatch):
    aufrufe = _langfuse_installieren(monkeypatch, [_langfuse_huelle(0, 0)])

    gc._urteil_anhaengen([
        _e11a1_finding(0, 0, verdict="GO", returncode=1),
    ], [], "pruefung-1")

    posts = [a for a in aufrufe if a[0] == "POST"]
    assert [p[3]["value"] for p in posts] == ["LAUF-FEHLER"]


def test_e11a1_limit_mit_fehlendem_paar_warnt(monkeypatch, capsys):
    huellen = [_langfuse_huelle(0, versuch)
               for versuch in range(gc.E11A1_SUCHE_LIMIT)]
    _langfuse_installieren(monkeypatch, huellen)
    monkeypatch.setattr(gc, "E11A1_SUCHE_MAX_S", 0)

    gc._urteil_anhaengen([
        _e11a1_finding(9, 999),
    ], [], "pruefung-1")

    assert ("Suche hat das Limit erreicht, Ergebnis womöglich unvollständig"
            in capsys.readouterr().err)


def test_e11a1_nicht_gefunden_aendert_cmd_exit_nicht(monkeypatch):
    _langfuse_installieren(monkeypatch, [])
    monkeypatch.setattr(gc, "E11A1_SUCHE_MAX_S", 0)
    code, report, err = _run_check(
        "claude", [_ok(_GPT, "VERDIKT GO\n"),
                   _ok(_GLM, "VERDIKT GO\n")], mit_stderr=True)
    assert code == gc.EX_GO and report["exit_verdict"] == "GO"
    bilanz = [line for line in err.splitlines()
              if "Urteile angehaengt:" in line]
    assert len(bilanz) == 1 and "Laeufe nicht gefunden: 2" in bilanz[0]


def test_e11a1_suche_endet_an_der_zeitgrenze(monkeypatch):
    aufrufe = _langfuse_installieren(monkeypatch, [])
    zeiten = iter((0, 31))
    monkeypatch.setattr(gc.time, "monotonic", lambda: next(zeiten))
    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")
    assert len([a for a in aufrufe
                if a[0] == "GET" and "observations" in a[1]]) == 1
    assert [a for a in aufrufe if a[0] == "POST"] == []


def test_e11a1_mitschrift_aus_ruft_anbieter_nie(monkeypatch):
    aufrufe = _langfuse_installieren(monkeypatch, [])
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)

    def nicht_aufrufen(*_a, **_kw):
        raise AssertionError("Anbieter darf bei ausgeschalteter Mitschrift "
                             "nicht gerufen werden")

    monkeypatch.setattr(gc.spuren_backend, "_anfrage", nicht_aufrufen)
    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")
    assert aufrufe == []


def test_langsmith_modus_entfernt_ist_laut_und_haelt_den_exit_nicht_an(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.setenv("KS_SPUREN_BACKEND", "langsmith")
    aufrufe = []

    def nicht_aufrufen(*a, **k):
        aufrufe.append((a, k))
        raise AssertionError("kein Anbieter-Aufruf bei entferntem Modus")

    monkeypatch.setattr(gc.spuren_backend, "_anfrage", nicht_aufrufen)
    code, report, err = _run_check(
        "claude", [_ok(_GPT, "VERDIKT GO\n"),
                   _ok(_GLM, "VERDIKT GO\n")], mit_stderr=True)
    assert code == gc.EX_GO and report["exit_verdict"] == "GO"
    assert err.count("Modus entfernt") == 1
    assert "Urteil nicht angehaengt" in err
    assert aufrufe == []


# --- W-LANGFUSE-LESER-1 E3: Standard-Weg Langfuse (Score), HTTP gemockt --------
# Fix 1 (Audit Runde 1): die Langfuse-Antwort wird NICHT mehr von Hand mit den
# direkten Zuordnungs-Schluesseln bestueckt. Sie entsteht aus den ROH-Span-
# Merkmalen (`langsmith.metadata.*`) ueber die Aktionen des Sammel-Dienstes
# (`config/otel_collector.yaml`, `attributes/langfuse_ks`) — genau so, wie
# Langfuse sie bildet: `langfuse.trace.metadata.<name>` -> `metadata.<name>`,
# nicht abgebildete Merkmale bleiben unter `metadata.attributes.<rohname>`
# (E0 F2). Fehlt eine Abbildung, fehlt der direkte Schluessel und der Test
# bricht — der Anschlussfehler kann sich nicht mehr verstecken.
_LANGFUSE_CONFIG = _REPO / "config" / "otel_collector.yaml"


def _langfuse_meta_aus_roh(roh):
    """Roh-Span-Merkmale -> Langfuse-`metadata` gemaess der Collector-Abbildung."""
    doc = yaml.safe_load(_LANGFUSE_CONFIG.read_text(encoding="utf-8"))
    actions = doc["processors"]["attributes/langfuse_ks"]["actions"]
    meta = {}
    attributes = {}
    for rohname, wert in roh.items():
        ziel = None
        for a in actions:
            if (a.get("from_attribute") == rohname
                    and a.get("action") in ("upsert", "insert")
                    and str(a.get("key", "")).startswith(
                        "langfuse.trace.metadata.")):
                ziel = a["key"].split("langfuse.trace.metadata.", 1)[1]
                break
        if ziel is None:
            attributes[rohname] = wert
        else:
            meta[ziel] = wert
    if attributes:
        meta["attributes"] = attributes
    return meta


def _langfuse_huelle(platz, versuch, pruefung_id="pruefung-1", pruef_runde="1"):
    roh = {
        "langsmith.metadata.pruefung_id": pruefung_id,
        "langsmith.metadata.pruef_platz": str(platz),
        "langsmith.metadata.pruef_versuch": str(versuch),
        "langsmith.metadata.pruef_runde": str(pruef_runde),
    }
    return {"id": "obs-%s-%s" % (platz, versuch), "traceId": "trace-%s" % platz,
            "name": "cli_adapter.run", "startTime": "2026-10-22T10:00:00Z",
            "metadata": _langfuse_meta_aus_roh(roh)}


def test_langfuse_fixture_bildet_die_abbildung_ab():
    """Der Fixture selbst belegt die Form: die drei Zuordnungs-Merkmale stehen
    DIREKT in `metadata`, nicht unter `attributes` — nur so liest sie
    `_urteil_anhaengen`."""
    huelle = _langfuse_huelle(1, 2, pruef_runde="3")
    assert huelle["metadata"]["pruefung_id"] == "pruefung-1"
    assert huelle["metadata"]["pruef_platz"] == "1"
    assert huelle["metadata"]["pruef_versuch"] == "2"
    assert huelle["metadata"]["pruef_runde"] == "3"
    assert "attributes" not in huelle["metadata"], huelle["metadata"]


def _langfuse_installieren(monkeypatch, beobachtungen, fehler_bei_post=None):
    aufrufe = []

    def anfrage(methode, pfad, params=None, body=None):
        aufrufe.append((methode, pfad, params, body))
        if methode == "POST":
            if fehler_bei_post is not None:
                fehler = (fehler_bei_post(body) if callable(fehler_bei_post)
                          else fehler_bei_post)
                if fehler is not None:
                    raise fehler
            return {"id": "score-1"}
        return {"data": list(beobachtungen), "meta": {}}

    monkeypatch.setattr(gc.spuren_backend, "_anfrage", anfrage)
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)        # Standard = langfuse
    monkeypatch.setitem(sys.modules, "langsmith", None)   # darf nie gebraucht werden
    return aufrufe


def test_langfuse_urteil_wird_als_score_an_die_huelle_gehaengt(monkeypatch):
    aufrufe = _langfuse_installieren(
        monkeypatch, [_langfuse_huelle(0, 0), _langfuse_huelle(1, 0)])

    gc._urteil_anhaengen([_e11a1_finding(0, 0),
                          _e11a1_finding(1, 0, verdict="NO-GO")], [], "pruefung-1")

    posts = [a for a in aufrufe if a[0] == "POST"]
    assert [(p[1], p[3]["name"], p[3]["value"], p[3]["dataType"], p[3]["traceId"],
             p[3]["observationId"]) for p in posts] == [
        ("/api/public/scores", "pruef_urteil", "GO", "CATEGORICAL", "trace-0", "obs-0-0"),
        ("/api/public/scores", "pruef_urteil", "NO-GO", "CATEGORICAL", "trace-1", "obs-1-0"),
    ]
    suche = [a for a in aufrufe if a[0] == "GET"][0]
    assert '"key": "pruefung_id"' in suche[2]["filter"]
    assert '"value": "pruefung-1"' in suche[2]["filter"]


def test_langfuse_kein_schluessel_laute_zeile_ohne_wert(monkeypatch, capsys):
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")
    err = capsys.readouterr().err
    assert "Urteil nicht angehaengt" in err and "LANGFUSE_SECRET_KEY" in err


def test_langfuse_score_fehler_ist_laut_und_wirft_nicht_im_aufrufer(monkeypatch, capsys):
    from spuren_backend import SpurenBackendFehler
    _langfuse_installieren(monkeypatch, [_langfuse_huelle(0, 0)],
                           fehler_bei_post=SpurenBackendFehler("Langfuse POST -> HTTP 500"))
    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")
    assert "HTTP 500" in capsys.readouterr().err


def test_langfuse_post_fehler_haelt_die_uebrigen_urteile_nicht_auf(monkeypatch, capsys):
    """Hinweis Audit Runde 1: ein fehlgeschlagener POST kostet nur sein eigenes
    Urteil — die uebrigen werden weiter versucht, jeder Fehlschlag ist laut,
    und die Summen-Zeile erscheint immer."""
    from spuren_backend import SpurenBackendFehler

    def _nur_erster(body):
        return (SpurenBackendFehler("Langfuse POST /api/public/scores -> HTTP 500")
                if body["observationId"] == "obs-0-0" else None)

    aufrufe = _langfuse_installieren(
        monkeypatch, [_langfuse_huelle(0, 0), _langfuse_huelle(1, 0)],
        fehler_bei_post=_nur_erster)

    gc._urteil_anhaengen([_e11a1_finding(0, 0),
                          _e11a1_finding(1, 0, verdict="NO-GO")], [], "pruefung-1")

    posts = [a for a in aufrufe if a[0] == "POST"]
    assert [p[3]["observationId"] for p in posts] == ["obs-0-0", "obs-1-0"], posts
    err = capsys.readouterr().err
    assert err.count("Urteil nicht angehaengt") == 1, err
    assert "Pruef-Platz 0, Versuch 0" in err, err
    zahlen = [z for z in err.splitlines() if "Urteile angehaengt:" in z]
    assert len(zahlen) == 1 and "Urteile angehaengt: 1" in zahlen[0], err
    assert "Fehlschlaege: 1" in zahlen[0], err


def test_unbekannter_modus_ist_laut_kein_stiller_rueckfall(monkeypatch, capsys):
    aufrufe = _langfuse_installieren(monkeypatch, [_langfuse_huelle(0, 0)])
    monkeypatch.setenv("KS_SPUREN_BACKEND", "beide")
    gc._urteil_anhaengen([_e11a1_finding(0, 0)], [], "pruefung-1")
    assert "KS_SPUREN_BACKEND" in capsys.readouterr().err
    assert aufrufe == []


def test_zc_die_pruefer_rolle_hat_keine_schreib_werkzeuge():
    """SYS-PRUEFER-ROLLE-01 W2: die Rollendatei IST der Riegel — ein Test
    gegen die Datei, damit ein spaeteres Aufweichen auffaellt.

    Belegte Vorgeschichte: der Pruefer startete rollenlos und erbte die globale
    Erlaubnis aus `opencode.json` (`"edit": {"*": "allow"}`). Vier Schreib-
    zugriffe von Pruef-Laeufen in sieben Tagen, darunter eine frei erfundene
    Gegencheck-Chronik in einem Plan-Doc (PROT 2026-08-11 §1).

    `bash: allow` wird hier bewusst NICHT verboten: Pruefer lassen im Code-Audit
    Tests laufen. Das ist die im Bauplan benannte Grenze — eine Huerde, kein
    Schloss.
    """
    pfad = Path(gc.__file__).resolve().parent.parent / ".opencode" / "agent" / (
        gc.PRUEFER_ROLLE + ".md")
    assert pfad.is_file(), pfad
    kopf = pfad.read_text(encoding="utf-8").split("---")[1]
    for zeile in ("edit: deny", "write: false", "edit: false", "patch: false"):
        assert zeile in kopf, (zeile, kopf)


def test_za_zustands_abbruch_aendert_das_exit_verdikt_nicht():
    """(6) D5: KEIN neuer Exit-Code. Ein Zustands-Abbruch faellt weiter unter
    die Lauf-Fehler-Praezedenz (1) — nicht 6, nicht 0/GO. Auch dann nicht, wenn
    der andere Pruefer sauber GO sagt.

    ⚠ REGRESSIONS-WAECHTER, KEIN Beleg fuer den Bau (Gegencheck-Fund K1,
    2026-07-28): dieser Test war auch VOR der Aenderung gruen. `exit_verdict`
    wurde gar nicht angefasst, und der Test speist fertige Ergebnis-Dicts direkt
    ein — er kann deshalb gar nichts ueber den neuen Weg aussagen. Sein Wert
    liegt genau darin, dass er das ZUGESICHERTE Nicht-Verhalten festnagelt: wer
    spaeter einen eigenen Exit-Code fuer Zustands-Abbrueche einfuehrt, macht ihn
    rot. Er darf nicht als Beweis gelesen werden, dass der Zustands-Weg
    funktioniert."""
    abbruch = {"cli": "opencode", "model": _GPT, "adapter_exit": 1,
               "raw_output": "", "returncode": None, "error": "",
               "abbruch_grund": "stille_zu_lang", "abbruch_beleg": "",
               "run_status": "abgebrochen", "zustand": "steht"}
    code, report = _run_check("claude", [abbruch, _ok(_GLM, "VERDIKT GO\n")])
    assert code == gc.EX_RUN_ERROR, code
    assert code != gc.EX_GO and code != gc.EX_NO_GO
    assert report["exit_verdict"] == "LAUF-FEHLER", report["exit_verdict"]
    assert 6 not in gc.EXIT_VERDICT_LABEL, gc.EXIT_VERDICT_LABEL
    # Praezedenz bleibt: ein SECRET-Lauf schlaegt den Zustands-Abbruch weiter.
    secret = dict(abbruch, adapter_exit=3)
    code2, report2 = _run_check("claude", [secret, _ok(_GLM, "VERDIKT GO\n")])
    assert code2 == gc.EX_SECRET, code2
    assert report2["exit_verdict"] == "SECRET", report2["exit_verdict"]


# --------------------------------------------------------------------------- #
# Abbruch-Festigkeit des Pruef-Wegs (W-NEU-ADAPTER-ZUSTAND-1b, Fix-Runde).
#
# Der Befund dahinter: der Waisen-Schutz in adapter_puls.warte_beobachtet sitzt
# im wartenden Thread — im Pruef-Weg ist das ein ThreadPool-WORKER, und dort
# loest CPython bei Strg-C nie ein KeyboardInterrupt aus. Der Kill muss also im
# Haupt-Thread sitzen. Diese Tests belegen genau das, mit Attrappen statt echter
# Fremd-Prozesse (Laufzeit im Millisekunden-Bereich).
# --------------------------------------------------------------------------- #

class _AttrappenProzess:
    """Prozess-Attrappe: merkt sich den Kill und weckt den wartenden Worker."""

    _naechste_pid = 424242

    def __init__(self):
        self.killed = False
        self.ende = threading.Event()
        _AttrappenProzess._naechste_pid += 1
        self.pid = _AttrappenProzess._naechste_pid

    def kill(self):
        self.killed = True
        self.ende.set()

    def poll(self):
        return 0 if self.ende.is_set() else None


def _attrappen_kill(proc):
    """Kill-Naht fuer die Attrappen-Tests: gelungener, BESTAETIGTER Baum-Kill.

    Der Register-Default ist `adapter_puls.kill_baum` — der wuerde hier ein
    echtes `taskkill /T /F` auf eine erfundene PID absetzen. Die Tests reichen
    deshalb diese Naht ein; DASS der Default der Baum-Kill ist, prueft
    `test_register_killt_den_baum_nicht_nur_den_mittelsmann` separat.

    Gibt seit Fix-Runde 3 ein `KillErgebnis` zurueck — die Attrappe stirbt
    nachweislich (`poll()` liefert danach 0), also darf sie sich als bestaetigt
    melden. Der GEGENFALL steht in `_attrappen_kill_gescheitert`.
    """
    proc.kill()
    return gc.adapter_puls.KillErgebnis(True, True, "attrappe_baum")


def _attrappen_kill_gescheitert(proc):
    """Kill-Naht, die den Prozess NICHT loswird und das ehrlich meldet.

    Genau der Fall, um den Fix-Runde 3 geht: der Prozess lebt weiter, und der
    Aufrufer darf trotzdem nicht "gekillt" behaupten.
    """
    return gc.adapter_puls.KillErgebnis(
        False, False, "taskkill_rc", "taskkill rc=1 (stderr: Zugriff verweigert)")


def _attrappen_kill_unbestaetigt(proc):
    """Wie `_attrappen_kill_gescheitert`, laesst die Attrappe aber auslaufen.

    Nur fuer die `cmd_check`-Tests: dort haengt der Worker sonst bis zum
    5-s-Notausgang der Attrappe, und geprueft werden soll hier die MELDUNG,
    nicht der Haenger (den prueft der Register-Test ohne echten Lauf).
    """
    proc.kill()
    return gc.adapter_puls.KillErgebnis(
        False, False, "taskkill_rc", "taskkill rc=1 (stderr: Zugriff verweigert)")


def _cmd_check_mit_interrupt(im_fenster=False, kill=None):
    """cmd_check laufen lassen und den Haupt-Thread unterbrechen, SOBALD beide
    Pruefer-Slots ihren Prozess im Register haben.

    `im_fenster=True` verschiebt den Abbruch in das Wettlauf-FENSTER zwischen
    Prozess-Start und Register-Eintrag (Blocker 1): die popen-Attrappe loest das
    Strg-C aus und gibt den Prozess erst zurueck, NACHDEM `kille_alle()`
    durchgelaufen ist. Der Worker traegt also in ein bereits geraeumtes Register
    ein. Die Naht dafuer ist ein Wrapper um `register.kille_alle` — bewusst
    NICHT `register.abbruch_laeuft()`, denn diese Auskunft ist selbst Teil des
    Fixes; mit dem Wrapper laesst sich der Fix fuer die Zahn-Probe vollstaendig
    zuruecknehmen.

    `kill` ersetzt die Kill-Naht des Registers (Default `_attrappen_kill` =
    bestaetigter Baum-Kill).

    Returns (procs, ausnahme, dauer_s, stderr_text) — ausnahme ist die aus
    cmd_check herausgekommene Ausnahme oder None.

    Der Worker haelt einen Notausgang von 5 s: kommt der Kill NICHT aus dem
    Haupt-Thread, laeuft der Slot nach 5 s von selbst aus. Genau dieser
    Notausgang macht die Zeit-Zusicherung unten messbar.
    """
    procs = []
    sperre = threading.Lock()
    barriere = threading.Barrier(2, timeout=10)
    fenster_frei = threading.Event()
    interrupt_ausgeloest = []

    def interrupt():
        interrupt_ausgeloest.append(time.monotonic())
        _thread.interrupt_main()

    def fake_popen(argv, **kw):
        p = _AttrappenProzess()
        with sperre:
            procs.append(p)
        if im_fenster:
            # Genau EIN Worker loest das Strg-C aus; beide warten danach, bis
            # der Haupt-Thread `kille_alle()` hinter sich hat. Erst dann kehrt
            # popen zurueck -> der Eintrag kommt garantiert zu spaet.
            if barriere.wait() == 0:
                interrupt()
            fenster_frei.wait(5.0)
        return p

    register = gc._ProzessRegister(popen=fake_popen,
                                   kill=kill or _attrappen_kill)
    if im_fenster:
        _orig_kille = register.kille_alle

        def _kille_beobachtet():
            try:
                return _orig_kille()
            finally:
                fenster_frei.set()

        register.kille_alle = _kille_beobachtet
    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                         pid_melder=None, **kwargs):
        assert popen_fn is not None, "cmd_check muss ein popen_fn durchreichen"
        proc = popen_fn(["attrappe"])
        # Erst wenn BEIDE Slots eingetragen sind, das Strg-C ausloesen — sonst
        # ist der Test ein Rennen. Genau ein Worker feuert (Barrier-Index 0).
        if not im_fenster and barriere.wait() == 0:
            interrupt()
        proc.ende.wait(5.0)   # wartet, bis der HAUPT-Thread killt
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "VERDIKT GO\n", "returncode": 0, "error": ""}

    live_aufrufe = []

    def kein_live(name):
        def spion(*a, **kw):
            live_aufrufe.append(name)
            raise AssertionError("Live-Registry/CLI-Aufruf: " + name)
        return spion

    kandidaten = (("opencode", "openai/gpt-6.1-sol"),
                  ("opencode", "opencode-go/deepseek-v4.1-flash"),
                  ("claude", "claude-opus-5-5"))
    karte = {paar: {"freigabe": frozenset({"pruefung"})} for paar in kandidaten}
    namen_geprueft = []

    def pruefe_name(cli, model):
        namen_geprueft.append((cli, model))
        assert (cli, model) in karte
        return True, ""

    def drift_ohne_live(namen=None, **kw):
        assert namen == []
        return {}

    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Diff.\n")
    tf.close()
    ausnahme = None
    err = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=0,
                                     _karte_fn=lambda: karte,
                                     _drift_namen=[],
                                     _kandidaten_fn=lambda: [dict(cli=c, model=m)
                                                              for c, m in kandidaten])
        with patch.object(gc, "run_adapter", fake_run_adapter), \
                patch.object(mr, "_lauf_opencode_models", kein_live("opencode models")), \
                patch.object(mr, "_lauf_agy_models", kein_live("agy models")), \
                patch.object(mr, "familien_drift", drift_ohne_live), \
                patch.object(mr, "pruefe_modellname", pruefe_name), \
                patch.object(mr, "zen_reserve_kandidaten", kein_live("reserve")), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            try:
                gc.cmd_check(args, register=register)
            except BaseException as exc:   # genau das ist der Pruefgegenstand
                ausnahme = exc
        ende = time.monotonic()
    finally:
        os.unlink(tf.name)
    assert live_aufrufe == [], live_aufrufe
    assert len(namen_geprueft) == 2, namen_geprueft
    assert len(interrupt_ausgeloest) == 1, interrupt_ausgeloest
    return procs, ausnahme, ende - interrupt_ausgeloest[0], err.getvalue()


def test_abbruch_killt_beide_registrierten_prozesse():
    """(1) Strg-C waehrend des Einsammelns -> BEIDE Pruefer-Prozesse gekillt.

    Ohne den Fix laeuft der Interrupt ins Leere (blockierendes f.result() +
    Waisen-Schutz im falschen Thread) und die Prozesse laufen weiter.
    Zahn-Probe 2026-07-28 ohne Fix: ROT (`[False, False]`).
    """
    procs, _ausnahme, _dauer, _err = _cmd_check_mit_interrupt()
    assert len(procs) == 2, procs
    assert all(p.killed for p in procs), [p.killed for p in procs]


def test_abbruch_wird_durchgereicht_nicht_geschluckt():
    """(2) Der Abbruch bleibt ein Abbruch: die Ausnahme verlaesst cmd_check —
    und zwar WAEHREND des Laufs, nicht erst danach.

    Die Zeit-Zusicherung ist der eigentliche Zahn: ohne den Fix kommt zwar auch
    ein KeyboardInterrupt heraus, aber erst, wenn die Slots ohnehin fertig sind
    (gemessen 5.03 s = der 5-s-Notausgang der Attrappe; im Betrieb waere das die
    volle Laufzeit zweier fremder Modell-Laeufe). Die reine
    isinstance-Zusicherung allein ist ohne Fix gruen und damit nur ein
    Regressions-Waechter.
    """
    procs, ausnahme, dauer, _err = _cmd_check_mit_interrupt()
    assert len(procs) == 2, procs
    assert all(p.killed for p in procs), [p.killed for p in procs]
    assert isinstance(ausnahme, KeyboardInterrupt), repr(ausnahme)
    assert dauer < 3.0, ("Abbruch kam erst nach %.2fs — der Haupt-Thread hat "
                         "blockierend gewartet" % dauer)


def test_regulaerer_lauf_laesst_kein_prozess_leck():
    """(3) Regulaerer Lauf: Register am Ende LEER, nichts gekillt.

    ⚠ REGRESSIONS-WAECHTER, kein Beleg fuer den Fix: dieser Test war in der
    Zahn-Probe 2026-07-28 auch mit zurueckgenommenem Fix gruen — das Register
    und sein Austrag im `finally` sind ja Teil des Fixes selbst, es gibt also
    keinen Vorher-Zustand, in dem er rot sein koennte. Er haelt fest, dass ein
    kuenftiger Umbau kein Prozess-Leck einbaut.
    """
    procs = []
    sperre = threading.Lock()

    def fake_popen(argv, **kw):
        p = _AttrappenProzess()
        with sperre:
            procs.append(p)
        return p

    register = gc._ProzessRegister(popen=fake_popen, kill=_attrappen_kill)
    orig = gc.run_adapter

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                         pid_melder=None, **kwargs):
        assert popen_fn is not None
        popen_fn(["attrappe"])
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "VERDIKT GO\n", "returncode": 0, "error": ""}

    gc.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Diff.\n")
    tf.close()
    buf = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=0)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = gc.cmd_check(args, register=register)
    finally:
        gc.run_adapter = orig
        os.unlink(tf.name)
    assert code == gc.EX_GO, (code, buf.getvalue())
    assert len(procs) == 2, procs
    assert len(register) == 0, "Prozess-Leck im Register"
    assert not any(p.killed for p in procs), [p.killed for p in procs]


# --------------------------------------------------------------------------- #
# Blocker 1 — Wettlauf zwischen Prozess-Start und Abbruch (Gegencheck 2026-07-28)
#
# Warum die Tests darueber (1)-(3) den Fehler NICHT finden konnten: sie warten
# per Barriere, bis BEIDE Prozesse im Register stehen, und loesen den Abbruch
# erst danach aus. Genau das Fenster, um das es geht, ist damit zugeklebt. Die
# zwei Tests hier zielen in dieses Fenster hinein.
# --------------------------------------------------------------------------- #

def test_spaetstarter_im_abbruch_fenster_wird_gekillt_und_nicht_registriert():
    """(4) Der Abbruch ist durch, DANN startet ein Prozess: er wird trotzdem
    gekillt und landet NICHT im Register.

    Ohne das `_abbruch_laeuft`-Flag traegt sich dieser Prozess in ein bereits
    geraeumtes Register ein und wird nie wieder gekillt — der Fremd-Lauf haelt
    sein Modell-Kontingent besetzt, waehrend niemand mehr zusieht.
    """
    gekillt = []

    def kill_spion(proc):
        gekillt.append(proc)
        proc.kill()
        return gc.adapter_puls.KillErgebnis(True, True, "attrappe_baum")

    register = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                                   kill=kill_spion)
    assert register.kille_alle() == ([], [], []), "Register war nicht leer"
    assert register.abbruch_laeuft(), "Abbruch-Flag nicht gesetzt"

    with contextlib.redirect_stderr(io.StringIO()) as err:
        proc = register.popen_fn_fuer("spaet")(["attrappe"])
    assert proc.killed, "Spaetstarter lief ungekillt weiter"
    assert gekillt == [proc], gekillt
    assert len(register) == 0, "Spaetstarter wurde doch eingetragen"
    assert "spaet" in err.getvalue(), err.getvalue()

    # Ein Abbruch wird nicht zurueckgenommen: auch der naechste Starter faellt
    # in denselben Zweig.
    with contextlib.redirect_stderr(io.StringIO()):
        proc2 = register.popen_fn_fuer("spaet2")(["attrappe"])
    assert proc2.killed and len(register) == 0


def test_abbruch_im_startfenster_endet_statt_zu_haengen():
    """(5) Derselbe Fall im ECHTEN Weg (`cmd_check`): Strg-C trifft genau
    zwischen Prozess-Start und Register-Eintrag — der Lauf endet, statt zu
    haengen, und beide Prozesse sind gekillt.

    Der Zahn ist die ZEIT: ohne den Fix wartet `ex.shutdown(wait=True)` im
    `finally` auf Worker, die auf nie gekillte Fremd-Prozesse warten. Hier
    loest der 5-s-Notausgang der Attrappe das auf; im Betrieb gibt es ihn
    nicht — `DEFAULT_TIMEOUT` ist 0, es gibt also KEINE Zeitgrenze, die den
    Haenger noch aufloesen wuerde.
    """
    procs, ausnahme, dauer, _err = _cmd_check_mit_interrupt(im_fenster=True)
    assert len(procs) == 2, procs
    assert all(p.killed for p in procs), [p.killed for p in procs]
    assert isinstance(ausnahme, KeyboardInterrupt), repr(ausnahme)
    # Grenze 4.5s: ueber der Last-Varianz des gefixten Pfads (~3.4s unter
    # Voll-Suite-Last gemessen), UNTER dem 5.0s-Notausgang der Attrappe (ein
    # echter Haenger misst ~5.03s) — die Diskriminierung gefixt/haengt bleibt.
    assert dauer < 4.5, ("Abbruch endete erst nach %.2fs — der Spaetstarter "
                         "wurde nicht gekillt, der Shutdown haengt" % dauer)


# --------------------------------------------------------------------------- #
# Blocker 2 — der Kill muss den BAUM treffen, nicht den Mittelsmann.
# --------------------------------------------------------------------------- #

def test_register_killt_den_baum_nicht_nur_den_mittelsmann():
    """(6) ⚠ VERDRAHTUNGS-WAECHTER, kein Wirkungs-Beleg (K1, Fix-Runde 3).

    Geprueft wird NUR, dass das Register `adapter_puls.kill_baum` ANRUFT statt
    `proc.kill()` — nicht, dass der Kill wirkt. Der Test bliebe gruen, wenn
    `kill_baum` intern bloss `proc.kill()` machte. Was die Funktion wirklich
    tut, pruefen die vier Pfad-Tests in `tests/test_adapter_puls.py`
    (`test_kill_baum_*`); dass ein UNBESTAETIGTER Kill hier nicht als Erfolg
    durchgeht, prueft `test_register_fuehrt_unbestaetigte_kills_getrennt`.

    Hintergrund: der eingetragene Prozess ist `cli_adapter.py`; das Fremd-CLI
    ist DESSEN Kind. `proc.kill()` erwischte nur den Mittelsmann.
    """
    assert gc._ProzessRegister()._kill is gc.adapter_puls.kill_baum, \
        "Default-Kill ist nicht der gemeinsame Baum-Kill"

    gesehen = []

    def _spion(proc):
        gesehen.append(proc)
        return gc.adapter_puls.KillErgebnis(True, True, "attrappe_baum")

    orig = gc.adapter_puls.kill_baum
    gc.adapter_puls.kill_baum = _spion
    try:
        register = gc._ProzessRegister(
            popen=lambda argv, **kw: _AttrappenProzess())
        proc = register.popen_fn_fuer("k")(["attrappe"])
        bestaetigt, kind_tot, offen = register.kille_alle()
        assert [k for k, _t in bestaetigt] == ["k"], bestaetigt
        assert (kind_tot, offen) == ([], []), (kind_tot, offen)
    finally:
        gc.adapter_puls.kill_baum = orig
    assert gesehen == [proc], gesehen
    assert not proc.killed, "es wurde proc.kill() benutzt (nur der Mittelsmann)"


def test_register_fuehrt_unbestaetigte_kills_getrennt():
    """(6b) Ein NICHT bestaetigter Kill zaehlt nicht als "getoetet".

    Der Kern von Fix-Runde 3: frueher zaehlte `kille_alle` jeden Aufruf, der
    nicht warf, als Erfolg — der Aufrufer meldete "gekillt", waehrend der
    Prozess weiterlief und das folgende `shutdown(wait=True)` unbegrenzt hing.
    ZAHN-PROBE 2026-07-28 (Fix zurueckgenommen: `kille_alle` sammelt wieder
    stumpf jeden nicht-werfenden Aufruf): ROT.

    DRITTE LISTE seit Fix-Runde 4 (K3): `kind_tot` = das direkte Kind ist
    bewiesen tot, nur der Baum ist unbelegt. Dieser Fall ist NICHT der
    Haenger-Fall und darf nicht mehr mit ihm in einen Topf.
    """
    register = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                                   kill=_attrappen_kill_gescheitert)
    proc = register.popen_fn_fuer("k")(["attrappe"])
    bestaetigt, kind_tot, offen = register.kille_alle()
    assert bestaetigt == [] and kind_tot == [], (bestaetigt, kind_tot)
    assert len(offen) == 1 and offen[0][0] == "k", offen
    grund = offen[0][1]
    assert "NICHT bestaetigt" in grund, grund
    assert not proc.killed, "die gescheiterte Naht hat den Prozess doch gekillt"

    # Eine Naht, die GAR NICHTS belegt (alter Bool-Stil / Attrappe), gilt
    # ebenfalls als unbestaetigt — wer nichts belegt, bekommt kein "ja".
    reg2 = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                               kill=lambda proc: True)
    reg2.popen_fn_fuer("alt")(["attrappe"])
    b2, k2, u2 = reg2.kille_alle()
    assert b2 == [] and k2 == [] and len(u2) == 1, (b2, k2, u2)
    assert "unbelegt" in u2[0][1], u2

    # Und eine Naht, die WIRFT, verschwindet nicht stumm.
    def _wirft(proc):
        raise OSError("Handle kaputt")

    reg3 = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                               kill=_wirft)
    reg3.popen_fn_fuer("wirft")(["attrappe"])
    b3, k3, u3 = reg3.kille_alle()
    assert b3 == [] and k3 == [] and len(u3) == 1, (b3, k3, u3)
    assert "Handle kaputt" in u3[0][1], u3

    # K3, der eigentliche Zahn: direktes Kind bestaetigt tot, Baum unbelegt ->
    # eigene Liste. Frueher fiel dieser Fall in dieselbe Warnung wie der echte
    # Haenger und drohte mit einem unbegrenzten shutdown, obwohl der Worker
    # garantiert auslief.
    def _nur_kind_tot(proc):
        proc.kill()
        return gc.adapter_puls.KillErgebnis(
            True, False, "direkt_fallback",
            "kein Baum-Kill moeglich")

    reg4 = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                               kill=_nur_kind_tot)
    reg4.popen_fn_fuer("nur_kind")(["attrappe"])
    b4, k4, u4 = reg4.kille_alle()
    assert b4 == [] and u4 == [], (b4, u4)
    assert len(k4) == 1 and k4[0][0] == "nur_kind", k4


def test_meldung_behauptet_bei_gescheitertem_kill_kein_gekillt():
    """(6c) Der stderr-Wortlaut benennt den unbestaetigten Fall.

    Genau der dritte Fund der Welle: eine Meldung, die das Gegenteil dessen
    behauptet, was der Code tut. Der Erfolgs-Satz darf keinen Schluessel als
    "bestaetigt gekillt" auffuehren, und der unbestaetigte Fall muss als solcher
    dastehen — samt Hinweis auf den Haenger ohne Zeitgrenze.
    ZAHN-PROBE 2026-07-28 (alte Meldung "-> 2 Fremd-Prozessbaum/-baeume
    gekillt: ..." wieder eingesetzt): ROT.
    """
    procs, ausnahme, _dauer, err = _cmd_check_mit_interrupt(
        kill=_attrappen_kill_unbestaetigt)
    assert isinstance(ausnahme, KeyboardInterrupt), repr(ausnahme)
    assert len(procs) == 2, procs

    zeilen = [z for z in err.splitlines() if z.startswith("[gegencheck]")]
    text = "\n".join(zeilen)
    assert "Baum-Kill(s) bestaetigt: -" in text, text
    assert "NICHT bestaetigt" in text, text
    assert "0:" in text and "1:" in text, ("beide Schluessel muessen benannt "
                                          "sein, nicht nur gezaehlt: %s" % text)
    assert "DEFAULT_TIMEOUT=0" in text, ("der Haenger-Grund fehlt in der "
                                         "Warnung: %s" % text)
    # Der Erfolgs-Satz darf keinen Schluessel aufzaehlen.
    erfolg = [z for z in zeilen if "Baum-Kill(s) bestaetigt" in z]
    assert len(erfolg) == 1 and erfolg[0].rstrip().endswith("-"), erfolg
    # Und er darf nirgends mehr behaupten, ein Prozessbaum sei bestaetigt tot
    # (Blocker 2, Fix-Runde 4).
    assert "Prozessbaum bestaetigt tot" not in text, text


def test_spaetstarter_mit_gescheitertem_kill_wird_gemeldet_nicht_verschluckt():
    """(6d) Ein Spaetstarter ist NICHT im Register — scheitert sein Kill, sieht
    ihm danach niemand mehr zu. Er muss deshalb ausdruecklich gemeldet werden.

    ZAHN-PROBE 2026-07-28 (Fix zurueckgenommen: wieder ein einziger Satz
    "-> sofort gekillt" ohne Auswertung): ROT.
    """
    register = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                                   kill=_attrappen_kill_gescheitert)
    register.kille_alle()                     # Abbruch-Flag setzen
    with contextlib.redirect_stderr(io.StringIO()) as err:
        proc = register.popen_fn_fuer("spaet")(["attrappe"])
    text = err.getvalue()
    assert not proc.killed, "die Naht sollte hier gerade NICHT toeten"
    assert "spaet" in text, text
    assert "WARNUNG" in text, text
    assert "NICHT bestaetigt" in text, text
    assert "niemand sieht" in text, text
    assert "-> sofort gekillt," not in text, ("bei unbestaetigtem Kill darf "
                                              "nicht 'gekillt' dastehen: %s" % text)


# --------------------------------------------------------------------------- #
# Fix-Runde 4, Blocker 1 — der ENKEL. `cli_adapter` startet das Fremd-CLI auf
# POSIX mit `start_new_session=True` (cli_adapter.py:327-333); ein Baum-Kill auf
# unser direktes Kind erreicht es dort STRUKTURELL NIE. Der Killer muss seine
# PID kennen — sie reist ueber die Puls-Datei.
# --------------------------------------------------------------------------- #

def test_run_adapter_meldet_die_enkel_pid_aus_dem_puls():
    """(9) Der Puls-Takt gibt die Fremd-CLI-PID an den `pid_melder` weiter.

    ZAHN-PROBE 2026-07-28 (den `pid_melder`-Zweig in `run_adapter._tick`
    entfernt): ROT — es kommt keine PID an, der Killer bleibt blind.
    """
    gemeldet = []
    orig = adapter_puls.warte_beobachtet

    def _fake(argv, puls_datei, on_tick=None, **kw):
        # Ein Takt MIT PID (so schreibt der Adapter den Puls) und einer ohne.
        on_tick({"zustand": "arbeitet", "bytes_stdout": 0, "bytes_stderr": 1,
                 "ruhe_s": 0.0, "treffer": None, "fremd_pid": 31337})
        on_tick({"zustand": "arbeitet", "bytes_stdout": 0, "bytes_stderr": 2,
                 "ruhe_s": 0.0, "treffer": None})
        return 0, "", ""

    adapter_puls.warte_beobachtet = _fake
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            gc.run_adapter("opencode", "x", "prompt.txt", 0,
                           pid_melder=gemeldet.append)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert gemeldet == [31337], gemeldet


def test_register_gibt_die_enkel_pid_an_den_kill_weiter():
    """(10) Die gemerkte Enkel-PID landet beim Abbruch in `kill_baum`.

    Ohne sie killt der Aufrufer auf POSIX nur die Gruppe von `cli_adapter` —
    das Fremd-CLI sitzt in einer EIGENEN Session und ueberlebt. Genau der
    Prozess, um dessentwillen die Welle gebaut wurde.
    ZAHN-PROBE 2026-07-28 (`zusatz_pids` in `kille_alle`/`_kill_gepruef` nicht
    durchgereicht): ROT — die Naht sieht keine PID.
    """
    gesehen = {}

    def _kill(proc, zusatz_pids=None):
        gesehen["pids"] = zusatz_pids
        proc.kill()
        return gc.adapter_puls.KillErgebnis(
            True, True, "attrappe_baum", "",
            gc.adapter_puls.ENKEL_GEKILLT, "PID 31337")

    register = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                                   kill=_kill)
    register.popen_fn_fuer("k")(["attrappe"])
    register.pid_melder_fuer("k")(31337)
    bestaetigt, kind_tot, offen = register.kille_alle()
    assert gesehen["pids"] == [31337], gesehen
    assert [k for k, _t in bestaetigt] == ["k"], bestaetigt
    assert (kind_tot, offen) == ([], []), (kind_tot, offen)
    assert "31337" in bestaetigt[0][1], bestaetigt

    # Eine Naht der ALTEN Ein-Argument-Form bleibt benutzbar (und bekommt dann
    # eben keine Enkel-PID) — statt am neuen Schluesselwort zu zerschellen.
    alt = gc._ProzessRegister(popen=lambda argv, **kw: _AttrappenProzess(),
                              kill=_attrappen_kill)
    alt.popen_fn_fuer("a")(["attrappe"])
    alt.pid_melder_fuer("a")(31337)
    b, k, o = alt.kille_alle()
    assert len(b) == 1 and (k, o) == ([], []), (b, k, o)


def test_gegencheck_startet_pruefer_in_eigener_prozessgruppe():
    """(7) Die andere Haelfte des Baum-Kills: der Pruefer-Prozess startet in
    einer EIGENEN Prozessgruppe. Ohne sie ist `os.killpg` auf POSIX zahnlos bis
    gefaehrlich (siehe `adapter_puls.prozessgruppe_kwargs`).
    """
    gesehen = {}

    def fake_popen(argv, **kw):
        gesehen.update(kw)
        return _AttrappenProzess()

    register = gc._ProzessRegister(popen=fake_popen, kill=_attrappen_kill)
    register.popen_fn_fuer("k")(["attrappe"])
    erwartet = gc.adapter_puls.prozessgruppe_kwargs()
    assert erwartet, "prozessgruppe_kwargs liefert nichts"
    for schluessel, wert in erwartet.items():
        assert gesehen.get(schluessel) == wert, (schluessel, gesehen)


# --------------------------------------------------------------------------- #
# Falsch-GO schliessen (Abnahme-Pruefrunde 2026-07-28).
#
# Zwei Wege, auf denen das Pruef-Werkzeug ein GO lieferte, obwohl es keins geben
# darf. Fund 1 ist VORBESTEHEND (extract_verdict war im Wellen-Diff unberuehrt),
# Fund 2 betrifft die Grenze, die W-NEU-ADAPTER-ZUSTAND-1b neu gezogen hat.
# --------------------------------------------------------------------------- #

def test_gate_no_go_schlaegt_primaeres_go():
    """(Fund 1) Ein ausdrueckliches `Gate: NO-GO` darf nicht verschluckt werden.

    Gemessen wurde vor dem Fix: alle drei ersten Faelle ergaben GO, weil das
    Gate nur als Rueckfall (`if verdict is None:`) ausgewertet wurde. Die zwei
    letzten sind die Kontrollen — sie waren vorher schon richtig und muessen es
    bleiben.
    """
    faelle = [
        ("VERDIKT GO\nGate: NO-GO", "NO-GO"),
        ("Verdikt: GO\nGate: NO-GO", "NO-GO"),
        ("Gate: NO-GO\nVERDIKT GO", "NO-GO"),
        ("VERDIKT GO", "GO"),
        ("VERDIKT NO-GO", "NO-GO"),
    ]
    for text, erwartet in faelle:
        v, _ = gc.extract_verdict(text)
        assert v == erwartet, "%r -> %s (erwartet %s)" % (text, v, erwartet)


def test_gate_go_blockt_nicht_ueber():
    """(Fund 1, Gegenprobe) Ein Gate-`GO` neben primaerem `GO` bleibt `GO`.

    WAECHTER gegen Ueber-Blocken: ein Werkzeug, dessen Gruen unerreichbar ist,
    ist genauso falsch wie eines mit falschem Gruen.
    """
    assert gc.extract_verdict("VERDIKT GO\nGate: GO")[0] == "GO"
    assert gc.extract_verdict("Gate: GO\nVERDIKT GO")[0] == "GO"
    # Gate-GO hebt ein primaeres NO-GO NICHT auf (Alt-Zusage bleibt).
    assert gc.extract_verdict("VERDIKT NO-GO\nGate: GO")[0] == "NO-GO"


def _envelope_res(raw, **felder):
    """run_adapter-Ergebnis mit sauberem Lauf (adapter_exit=0, rc=0)."""
    res = {"cli": "opencode", "model": "m", "adapter_exit": 0, "returncode": 0,
           "raw_output": raw, "error": "",
           "abbruch_grund": None, "abbruch_beleg": "",
           "run_status": None, "zustand": None}
    res.update(felder)
    return res


def test_judge_abbruch_envelope_untrusts_go():
    """(Fund 2) Envelope meldet Abbruch + `VERDIKT GO` -> KEIN GO.

    adapter_exit=0 und returncode=0 sahen sauber aus, die Zustands-Felder wurden
    nur angezeigt, nie geprueft -> Exit 0 = GO. Jetzt wie die rc-Regel:
    unparsbar, mit sprechender note (Wortlaut aus adapter_puls.grund_text).
    """
    f = gc._judge(_envelope_res("VERDIKT GO\n",
                                abbruch_grund="stille_zu_lang",
                                run_status="abgebrochen",
                                zustand="steht"))
    assert f["verdict"] is None, f
    assert "Abbruch" in f["note"], f["note"]
    assert "stille_zu_lang" in f["note"], f["note"]
    assert "abgebrochen" in f["note"], f["note"]


def test_judge_abbruch_envelope_haelt_no_go():
    """(Fund 2, Gegenprobe) Dieselbe Envelope mit klarem `VERDIKT NO-GO` bleibt
    NO-GO — konservativ honoriert, nicht zu 'unparsbar' verschlechtert."""
    f = gc._judge(_envelope_res("VERDIKT NO-GO\n1. Blocker: x\n",
                                abbruch_grund="stille_zu_lang",
                                run_status="abgebrochen",
                                zustand="steht"))
    assert f["verdict"] == "NO-GO", f


def test_judge_gesunder_lauf_bleibt_go():
    """⚠ GRUEN-WAECHTER: der Test, der verhindert, dass Gruen unerreichbar wird.

    Gesunder Lauf — alle vier Zustands-Felder leer, sauberes `VERDIKT GO` —
    muss GO ergeben. Wer die Abbruch-Regel oben zu breit zieht (z.B. auf
    `zustand` oder auf jeden gesetzten `run_status`), macht diesen Test rot.
    """
    f = gc._judge(_envelope_res("VERDIKT GO\n"))
    assert f["verdict"] == "GO", f
    assert f["note"] == "", f["note"]
    # Auch der reale Gesund-Fall (run_status='ok', zustand='arbeitet') bleibt GO.
    f2 = gc._judge(_envelope_res("VERDIKT GO\n", run_status="ok", zustand="arbeitet"))
    assert f2["verdict"] == "GO", f2


# --------------------------------------------------------------------------- #
# W-NEU-GEGENCHECK-VERDIKT-1 (2026-07-28): alleinstehende Verdikt-Zeile +
# angehaengter Format-Vertrag.
# --------------------------------------------------------------------------- #
def test_aa_standalone_zeile_wird_erkannt():
    """Der Real-Fall: Pruefer schreibt eine nackte GO/NO-GO-Zeile.

    Belegt aus drei Runden am 2026-07-28: beide Pruefer schrieben ein klares
    Urteil, das Tor meldete trotzdem Exit 4 (unparsbar).
    """
    cases = [
        ("Ich pruefe zuerst den Diff.\nGO\n\nKeine Blocker gefunden.", "GO"),
        ("lange Analyse\n\nNO-GO\n\nweil x kaputt ist", "NO-GO"),
        ("**NO-GO**", "NO-GO"),
        ("`GO`", "GO"),
        ("GO.", "GO"),
        ("  GO  ", "GO"),
    ]
    for out, exp in cases:
        v, _ = gc.extract_verdict(out)
        assert v == exp, "%r -> %s (erwartet %s)" % (out[:30], v, exp)


def test_aaa_gliederungs_zeichen_sind_kein_urteil():
    """Falsch-Gruen-Blocker (Gegencheck 2026-07-28, beide Pruefer unabhaengig).

    Eine Ueberschrift GLIEDERT, sie urteilt nicht. Der konkrete Weg zu Exit 0
    trotz Widerspruch: '## GO' als Abschnitts-Titel, darunter Prosa-Ablehnung
    ohne Listen-Format — die Blocker-Kippregel greift dort nicht.
    """
    falle = ("## GO\n"
             "Dieser Abschnitt beschreibt nur den hypothetischen GO-Fall.\n"
             "Die aktuelle Aenderung ist abgelehnt.\n")
    v, _ = gc.extract_verdict(falle)
    assert v is None, "Ueberschrift als Urteil gelesen -> Falsch-Gruen: %s" % v
    # dieselbe Haerte fuer Zitat- und Listen-Zeichen
    for out in ["## GO", "> GO", "- GO", "+ GO", "## NO-GO", "- NO-GO"]:
        v2, _ = gc.extract_verdict(out)
        assert v2 is None, "%r -> %s (erwartet None)" % (out, v2)
    # Gegenprobe: Hervorhebung IST eine Betonung des Urteils, kein Gliedern
    assert gc.extract_verdict("**GO**")[0] == "GO"


def test_aab_beispiel_text_ist_kein_urteil():
    """Zweite Falsch-Gruen-Runde (Gegencheck 2026-07-28, gpt-5.6-sol).

    Drei Wege, auf denen BESPROCHENER Text als Urteil gelesen wurde:
    eingerueckte Zeile (Markdown-Codeblock ab 4 Leerzeichen), Zeile in einem
    eingefassten ```-Block, und Durchstreichen (`~~GO~~` heisst
    "zurueckgezogen" — das GEGENTEIL eines GO).
    """
    fenced = ("Beispiel:\n"
              "```text\n"
              "GO\n"
              "```\n"
              "Die Aenderung ist abgelehnt.\n")
    assert gc.extract_verdict(fenced)[0] is None, "Codeblock als Urteil gelesen"
    tilde_fence = "~~~\nGO\n~~~\nabgelehnt\n"
    assert gc.extract_verdict(tilde_fence)[0] is None, "~~~-Block als Urteil"
    for out in ["    GO", "\tGO", "~~GO~~", "        NO-GO"]:
        assert gc.extract_verdict(out)[0] is None, "%r wurde gelesen" % out
    # Gegenprobe: bis zu 3 Leerzeichen sind normale Einrueckung, kein Codeblock
    assert gc.extract_verdict("  GO")[0] == "GO"


def test_aad_alle_drei_urteilswege_lesen_dieselbe_zeilenmenge():
    """Dritte Falsch-Gruen-Runde (Gegencheck 2026-07-28, beide Pruefer).

    Der frueher nur fuer die alleinstehende Zeile geltende Zaun-Schalter liess
    `VERDIKT:` und `Gate:` INNERHALB eines Zauns weiter zaehlen. Ein Pruefer,
    der das geforderte Antwort-Format zitiert und darunter ablehnt, ergab GO.
    """
    f = "```"
    zitiert_verdikt = f + "text\nVERDIKT: GO\n" + f + "\nDie Aenderung ist abgelehnt.\n"
    zitiert_gate = f + "\nGate: GO\n" + f + "\nabgelehnt\n"
    assert gc.extract_verdict(zitiert_verdikt)[0] is None, "Verdikt im Zaun gelesen"
    assert gc.extract_verdict(zitiert_gate)[0] is None, "Gate im Zaun gelesen"
    # HTML-Variante desselben Problems
    html = "<pre>\nGO\n</pre>\nDie Aenderung ist abgelehnt.\n"
    assert gc.extract_verdict(html)[0] is None, "<pre>-Block als Urteil gelesen"


def test_aae_offener_zaun_verschluckt_kein_no_go():
    """Der teuerste Fall: ein NIE geschlossener Zaun machte den Rest stumm.

    Ein einzelnes ``` irgendwo liess den alten Umschalter bis Textende an —
    ein ausdrueckliches NO-GO dahinter verschwand, und der Text galt als GO.
    Neue Regel: nach einem offenen Zaun zaehlt ein NO-GO weiter, ein GO nicht.
    """
    f = "```"
    verschluckt = "VERDIKT: GO\n" + f + "text\nNO-GO\n"
    assert gc.extract_verdict(verschluckt)[0] == "NO-GO", "NO-GO verschluckt"
    # Gegenrichtung: ein GO hinter einem offenen Zaun traegt NICHT
    nur_go = "Analyse\n" + f + "text\nGO\n"
    assert gc.extract_verdict(nur_go)[0] is None, "GO aus offenem Zaun gelesen"
    # Und die Stufen-Funktion selbst, direkt
    stufen = gc.zeilen_sichtbarkeit(["a", f, "b", "c"])
    assert stufen[0] == gc.SICHTBAR, stufen
    assert stufen[1] == stufen[2] == stufen[3] == gc.ZITAT_OFFEN, stufen
    stufen2 = gc.zeilen_sichtbarkeit(["a", f, "b", f, "c"])
    assert stufen2[0] == gc.SICHTBAR and stufen2[4] == gc.SICHTBAR, stufen2
    assert all(s == gc.ZITAT_ZU for s in stufen2[1:4]), stufen2


def test_aaf_zaun_art_und_laenge_zaehlen():
    """Vierte Falsch-Gruen-Runde: jeder Zaun schloss frueher jeden anderen.

    Ein `~~~`-Block mit einem ```-Beispiel darin galt nach drei Zeilen als
    beendet — der Beispieltext dahinter wurde wieder als Urteil gelesen.
    Markdown-Regel: es schliesst nur dieselbe Art mit mind. derselben Laenge.
    """
    f, t = "```", "~~~"
    gemischt = t + "\n" + f + "text\nGO\n" + f + "\n" + t + "\nabgelehnt\n"
    assert gc.extract_verdict(gemischt)[0] is None, "gemischte Zaeune"
    vier = "````\n" + f + "\nGO\n" + f + "\n````\nabgelehnt\n"
    assert gc.extract_verdict(vier)[0] is None, "4-Backtick-Zaun"


def test_aag_eine_zeile_kann_mehrere_muster_tragen():
    """Regression aus dem Umbau: ein `continue` verdeckte das Gate-Veto.

    `Gate: NO-GO VERDIKT: GO` wurde als GO gelesen, weil das Verdikt-Muster
    zuerst griff und die Zeile sofort beendete. Die alte Ganztext-Suche hatte
    das Gate noch gesehen — der Umbau haette hier ein Veto verloren.
    """
    assert gc.extract_verdict("Gate: NO-GO VERDIKT: GO")[0] == "NO-GO"


def test_aah_unicode_leerraum_verschluckt_kein_no_go():
    """Ein NO-GO mit NBSP/schmalem Leerzeichen am Ende muss zaehlen.

    Sonst gibt es einen direkten Exit-0-Pfad: `VERDIKT: GO` oben, sichtbar
    letztes Wort `NO-GO` — aber unlesbar wegen eines unsichtbaren Zeichens.
    """
    for rest in [" ", " ", " ", " "]:
        text = "VERDIKT: GO\nNO-GO" + rest
        assert gc.extract_verdict(text)[0] == "NO-GO", repr(rest)


def test_aai_eingerueckte_beispiele_gelten_fuer_alle_drei_wege():
    """Die Einrueckungs-Regel steckte nur in der Standalone-Erkennung.

    Ein eingeruecktes `VERDIKT: GO`- oder `Gate: GO`-Beispiel wurde weiter als
    Urteil gelesen — im Widerspruch zur dokumentierten Zusage, dass der
    Ausschluss fuer alle drei Wege gilt.
    """
    assert gc.extract_verdict("Beispiel:\n    VERDIKT: GO\nabgelehnt\n")[0] is None
    assert gc.extract_verdict("Beispiel:\n\tGate: GO\nabgelehnt\n")[0] is None
    # fail-closed: ein eingeruecktes NO-GO zaehlt weiterhin
    assert gc.extract_verdict("Beispiel:\n    VERDIKT: NO-GO\n")[0] == "NO-GO"


def test_aaj_unsichtbare_und_aehnliche_zeichen_verschlucken_kein_no_go():
    """Fuenfte Falsch-Gruen-Runde: die schlimmste Sorte.

    `NO-GO` mit einem Zero-Width-Space MITTEN im Wort steht sichtbar da, wurde
    aber nicht gelesen — der Text galt als GO. Dasselbe fuer Vollbreiten-Formen
    und Buchstaben-Doppelgaenger (kyrillisches О statt lateinischem O).
    """
    faelle = [
        "VERDIKT: GO\nNO-​GO",        # Zero-Width-Space im Wort
        "VERDIKT: GO\nN﻿O-GO",        # BOM im Wort
        "VERDIKT: GO\nＮＯ-ＧＯ",   # Vollbreiten NO-GO
        "VERDIKT: GO\nNО-GО",    # kyrillisches O
        "VERDIKT: GO\nNO-GO ",        # NBSP am Zeilenende
    ]
    for text in faelle:
        assert gc.extract_verdict(text)[0] == "NO-GO", repr(text)


def test_aak_inline_pre_und_mehrere_gates():
    """Zwei Reste aus Runde 5.

    (a) `<pre>` wurde nur am Zeilenanfang erkannt — `Beispiel <pre>` oeffnete
        keinen Block, der Beispieltext darin galt als Urteil.
    (b) Von mehreren `Gate:`-Angaben derselben Zeile zaehlte nur die erste;
        ein zweites, widersprechendes Gate fiel unter den Tisch.
    """
    inline = "Beispiel <pre>\nVERDIKT: GO\n</pre>\nabgelehnt\n"
    assert gc.extract_verdict(inline)[0] is None, "inline <pre> nicht erkannt"
    assert gc.extract_verdict("Gate: GO Gate: NO-GO")[0] == "NO-GO"
    # der Anker bleibt: ein `Gate:` mitten im Fliesstext zaehlt weiterhin nicht
    assert gc.extract_verdict("Im Text steht Gate: GO irgendwo")[0] is None


def test_aal_erwaehntes_verdikt_ist_keine_aussage():
    """Sechste Falsch-Gruen-Runde: das Verdikt musste am Zeilenanfang stehen.

    `_VERDICT_RE` suchte ungeankert in der ganzen Zeile. Ein Pruefer, der das
    geforderte Format ERWAEHNT ("the requested output was VERDIKT: GO, but
    that would be wrong") oder es zitiert (`> VERDIKT: GO`), wurde als
    Zustimmung gelesen. Dasselbe fuer `Gate:` mitten im Satz.
    """
    for out in [
        "I cannot approve. The requested output was VERDIKT: GO, but wrong.",
        "> VERDIKT: GO",
        "Das Beispiel lautet Gate: GO, aber ich lehne ab.",
    ]:
        assert gc.extract_verdict(out)[0] is None, out[:50]
    # fail-closed: ein erwaehntes NO-GO zaehlt weiterhin (kein verlorenes Nein)
    assert gc.extract_verdict("Ich lehne ab, also VERDIKT: NO-GO steht fest.")[0] == "NO-GO"
    # und ein hervorgehobenes Verdikt am Zeilenanfang bleibt gueltig
    assert gc.extract_verdict("**VERDIKT: GO**")[0] == "GO"


def test_aam_normalisierung_erfindet_kein_urteil():
    """Der Rueckschlag des eigenen Fixes (Gegencheck-Runde 6, beide Pruefer).

    Eine zu breite Homoglyph-Tabelle bildete kyrillisch Г->G und Н->N ab und
    machte damit aus dem gewoehnlichen Wort `ГО` ein `GO` — ein Urteil, das
    niemand geschrieben hat. Ein Waechter darf Zustimmung nie erfinden.
    """
    assert gc.extract_verdict("ГО")[0] is None, "kyrillisches Wort als GO gelesen"
    assert gc.extract_verdict("НО")[0] is None
    # der eigentliche Zweck traegt weiter: ein O-Doppelgaenger IN `NO-GO`
    assert gc.extract_verdict("VERDIKT: GO\nNО-GO")[0] == "NO-GO"


def test_aan_sichtbarkeit_und_urteil_sehen_denselben_text():
    """Sichtbarkeit lief auf dem Rohtext, das Urteil auf dem normalisierten.

    Der Spalt war ausnutzbar: ein Vollbreiten-`＜pre＞` oeffnete keinen Block,
    das `VERDIKT: GO` darin wurde aber normalisiert gelesen.
    """
    vollbreit = "Beispiel ＜pre＞\nVERDIKT: GO\n＜/pre＞\nabgelehnt\n"
    assert gc.extract_verdict(vollbreit)[0] is None, "Vollbreiten-<pre> umgangen"


def test_aao_gate_zaehlt_auch_hinter_einem_verdikt():
    """Siebte Runde: das Gate-Veto galt nur, wenn die Zeile mit `Gate:` begann.

    `VERDIKT: GO Gate: NO-GO` liess den Widerspruch fallen — entgegen der
    Zusage, dass jedes NO-GO vetot.
    """
    assert gc.extract_verdict("VERDIKT: GO Gate: NO-GO")[0] == "NO-GO"
    # der Anker wirkt weiter auf die GO-Richtung: ein erwaehntes Gate-GO traegt nicht
    assert gc.extract_verdict("Das Beispiel lautet Gate: GO, aber ich lehne ab.")[0] is None


def test_aap_listenpunkt_verdikt_ist_keine_aussage():
    """Siebte Runde: `* VERDIKT: GO` wurde als Aussage gelesen.

    Der Stern war als Hervorhebung gedacht (`**VERDIKT`), aber `* ` mit
    Leerzeichen ist ein Listenpunkt — und der kann eine Aufzaehlung moeglicher
    Urteile sein. Entscheidend ist das Leerzeichen zwischen Deko und Wort.
    """
    assert gc.extract_verdict("* VERDIKT: GO\nabgelehnt\n")[0] is None
    assert gc.extract_verdict("- Gate: GO\nabgelehnt\n")[0] is None
    # Hervorhebung ohne Leerzeichen bleibt gueltig
    assert gc.extract_verdict("**VERDIKT: GO**")[0] == "GO"


def test_aaq_pre_bloecke_werden_gezaehlt_nicht_nur_erkannt():
    """Siebte Runde: zwei `<pre>`-Umgehungen in beide Richtungen.

    (a) `</pre><pre>` in einer Zeile schloss den Block und oeffnete den
        naechsten nicht — der Beispieltext dahinter galt wieder als Urteil.
    (b) `<pre>GO</pre>` auf EINER Zeile oeffnete einen Block, der nie zuging,
        und machte den ganzen Rest des Textes stumm.
    """
    umgehung = "<pre>\nx\n</pre><pre>\nVERDIKT: GO\n</pre>\nI reject.\n"
    assert gc.extract_verdict(umgehung)[0] is None, "</pre><pre> umging den Schutz"
    einzeiler = "Example: <pre>GO</pre>\nVERDIKT: GO\n"
    assert gc.extract_verdict(einzeiler)[0] == "GO", "Rest faelschlich stumm"


def test_aar_typografischer_bindestrich_verschluckt_kein_no_go():
    """Siebte Runde: NFKC loest U+2011 nur zu U+2010 auf, nicht zu ASCII.

    Ein sichtbar dastehendes `NO‑GO` mit geschuetztem oder typografischem
    Strich wurde deshalb nicht gelesen — der Widerspruch verschwand.
    """
    for strich in ["‐", "‑", "‒", "–", "—", "−", "－"]:
        text = "VERDIKT: GO\nNO" + strich + "GO"
        assert gc.extract_verdict(text)[0] == "NO-GO", repr(strich)


def test_aas_lauf_datei_name_steht_vor_dem_anlegen_fest():
    """Siebte Runde: das Abbruch-Fenster zwischen Anlegen und Spur-Setzen.

    `mkstemp` legt die Datei an und liefert den Pfad erst danach — ein Strg-C
    dazwischen hinterliess eine Datei, von der das Aufraeumen nie erfuhr.
    Jetzt wird der Name selbst gebildet (PID + prozessweiter Zaehler) und die
    Spur VOR dem Anlegen gesetzt; `open(..., "x")` haelt die Exklusivitaet.
    """
    a, b = gc._naechste_lauf_nr(), gc._naechste_lauf_nr()
    assert b == a + 1, (a, b)          # monoton, nicht je Lauf zurueckgesetzt


def test_aat_pre_paar_verschluckt_kein_no_go():
    """Runde 8: ein `<pre></pre>`-Paar am Zeilenende machte die Zeile stumm.

    `VERDIKT: NO-GO <pre></pre>` verlor damit ein ausdrueckliches Nein — ein
    Tag-Paar reichte, um jede Ablehnung unsichtbar zu machen. Zeilen mit
    `<pre>` sind jetzt entwertet statt stumm: NO-GO zaehlt, GO nicht.
    """
    assert gc.extract_verdict("VERDIKT: GO\nVERDIKT: NO-GO <pre></pre>")[0] == "NO-GO"
    # die GO-Richtung bleibt zu
    assert gc.extract_verdict("Example: <pre>GO</pre>")[0] is None


def test_aau_schlusszaun_traegt_keine_sprachangabe():
    """Runde 8: ```` ```python ```` beendete einen laufenden ```-Block.

    Nach Markdown-Regel schliesst nur ein Zaun OHNE Info-String. Sonst
    beendet der Anfang eines zweiten Beispiels den ersten Block, und dessen
    Inhalt gilt wieder als Urteil.
    """
    f = "```"
    text = (f + "text\nBeispiel\n" + f + "python\nVERDIKT: GO\n" + f
            + "\nIch lehne ab.\n")
    assert gc.extract_verdict(text)[0] is None, "Sprachangabe schloss den Zaun"


def test_6047_urteil_zeile_wird_gelesen():
    for text in ["URTEIL: GO", "Analyse\n\nURTEIL: GO.", "**URTEIL:** GO",
                 "**URTEIL: GO**", "  urteil : `GO`", "URTEIL: GO\nHINWEIS: x",
                 "URTEIL: GO\n- HINWEIS: x", "__URTEIL: GO__",
                 "## Urteil\nURTEIL: GO", "URTEIL: GO\nURTEIL: GO",
                 "URTEIL: GO\nHINWEIS: Vorrunde hatte URTEIL: NO-GO, behoben.",
                 "URTEIL: GO\nGesamturteil: GO",
                 "## Urteil:\n\nURTEIL: GO",
                 "## Urteil\n\nDie Änderung ist korrekt.\n\nURTEIL: GO",
                 "## Urteil:\nHINWEIS: x\nURTEIL: GO",
                 "aggregate: sum stimmt.\nURTEIL: GO",
                 "Gate-Veto geprüft, stimmt.\nURTEIL: GO",
                 "EINWAND: keiner.\nURTEIL: GO",
                 "EINWAND: keine Einwaende\nURTEIL: GO",
                 "PRUEFBLOCKADE: keine\nURTEIL: GO",
                 "Fazit: Keine Einwaende, alles korrekt.\nURTEIL: GO",
                 "- Verdikt-Parser unverändert\nURTEIL: GO",
                 "Gesamturteil: GO\nURTEIL: GO"]:
        assert gc.extract_verdict(text) == ("GO", []), text
    for text in ["URTEIL: NO-GO", "**URTEIL:** NO GO", "__URTEIL: NO-GO__"]:
        assert gc.extract_verdict(text) == ("NO-GO", []), text


def test_6047_urteil_go_nur_als_reine_sichtbare_zeile():
    assert gc.extract_verdict("URTEIL: GO")[0] == "GO"
    f = "```"
    for text in [
        "Gesamturteil: GO", "> URTEIL: GO", "- URTEIL: GO", "* URTEIL: GO",
        "## URTEIL: GO", "URTEIL: GO/NO-GO", "URTEIL: ~~GO~~", "URTEIL GO",
        "URTEIL: GO waere hier falsch.", "Format: URTEIL: GO",
        "    URTEIL: GO", f + "\nURTEIL: GO\n" + f, f + "\nURTEIL: GO",
        "<pre>\nURTEIL: GO\n</pre>",
    ]:
        assert gc.extract_verdict(text)[0] is None, text
    # ein uneindeutiges GO entwertet jede Zustimmung, davor wie dahinter
    for zusatz in ["URTEIL: GO, aber ich lehne ab", "URTEIL: GO/NO-GO"]:
        for text in ["URTEIL: GO\n" + zusatz, zusatz + "\nURTEIL: GO"]:
            assert gc.extract_verdict(text)[0] != "GO", text
    # eine erwaehnte Ablehnung VOR der ersten Zustimmung macht uneindeutig
    text = ("Ich lehne ab, also URTEIL: NO-GO steht fest.\n"
            "Das Format waere:\nURTEIL: GO")
    assert gc.extract_verdict(text)[0] != "GO", text
    # alles, was nur ein anderes Urteil andeutet, davor wie dahinter
    for zusatz in [
        "NO-GO", "URTEIL: ABGELEHNT", "URTEIL: KEIN GO", "URTEIL NO-GO",
        "URTEIL - NO-GO", 'URTEIL: "NO-GO"', "URTEIL: \u274c NO-GO",
        "URTEIL (final): NO-GO", "URTEIL (final): nein",
        "URTEIL: GO, aber nein", "URTEIL: GO mit Auflage",
        "URTEIL: GO/NO-GO", "URTEIL: ~~GO~~", "VERDIKT: ABGELEHNT",
        "__VERDIKT: NO-GO__", "Gate: nein", "## URTEIL: NO-GO",
        "> URTEIL: NO-GO", "Ich lehne ab: URTEIL: NO-GO",
        "Gesamturteil: NO-GO", "Gesamturteil: ABGELEHNT", "- Gate: offen",
        "Mein Urteil: KEIN GO, rot", "Mein Urteil: KEIN GO, Test rot.",
        "Abschliessendes Verdikt: nein", "Gesamtgate NO-GO",
        "## Urteil:\n**ABGELEHNT**", "NO-GO, der Test ist rot.",
        "Mein Fazit: NO-GO", "Ich lehne die Aenderung ab.",
        "EINWAND: a.py:1 rot | KLASSE: Kern", "PRUEFBLOCKADE: git gesperrt",
        "EINWAND: kein Test deckt a.py:12 ab | KLASSE: Kern",
        "EINWAND: keine Tests laufen.", "PRUEFBLOCKADE: kein Lesezugriff",
        "Fazit: keine Freigabe", "Fazit: kein GO",
        "Fazit: keine Zustimmung",
    ]:
        for text in ["URTEIL: GO\n" + zusatz,
                     zusatz + "\nDas Format waere:\nURTEIL: GO"]:
            assert gc.extract_verdict(text)[0] != "GO", text
    # die Antwort steht unter der nackten Marke
    for kopf in ["## Urteil:", "VERDIKT:", "Gesamturteil:"]:
        text = kopf + "\n\n**ABGELEHNT**\nDas Format waere:\nURTEIL: GO"
        assert gc.extract_verdict(text)[0] != "GO", text
    # der Widerspruch geht dem Blocker vor
    assert gc.extract_verdict(
        "URTEIL: GO\n1. Test rot\nURTEIL: ABGELEHNT")[0] != "GO"
    # zitierte, gelistete und eingerueckte Zustimmung widersprechen nicht
    for zusatz in ["> URTEIL: GO", "    URTEIL: GO", "## Urteil:"]:
        text = zusatz + "\nURTEIL: GO"
        assert gc.extract_verdict(text) == ("GO", []), text


def test_6047_urteil_no_go_vetot():
    for text in [
        "URTEIL: NO-GO\nVERDIKT: GO", "VERDIKT: GO\nURTEIL: NO-GO",
        "Gate: GO\nURTEIL: NO-GO", "GO\nURTEIL: NO-GO",
        "URTEIL: NO-GO, der Test ist rot.\nURTEIL: GO",
        "```\nURTEIL: NO-GO", "VERDIKT: GO\n__URTEIL: NO-GO__",
        "URTEIL: GO\nURTEIL: _NO-GO_",
    ]:
        assert gc.extract_verdict(text)[0] == "NO-GO", text
    # eine Ablehnung nicht am Zeilenanfang hebt die Zustimmung nur auf
    for text in [
        "URTEIL: GO\nich sage URTEIL: NO-GO",
        "URTEIL: GO\n> URTEIL: NO-GO",
        "URTEIL: GO\nIch lehne ab: URTEIL: NO-GO\nURTEIL: GO",
    ]:
        assert gc.extract_verdict(text)[0] != "GO", text
    for text in ["URTEIL: NO-GO\n1. Test rot",
                 "URTEIL: NO-GO\n1. Test rot\nURTEIL: NO-GO"]:
        assert gc.extract_verdict(text) == ("NO-GO", ["1. Test rot"]), text
    # die laengere Liste ab der frueheren Fundstelle enthaelt die spaetere
    assert gc.extract_verdict(
        "URTEIL: NO-GO\n1. Erster Fehler\nVERDIKT: GO\n2. Zweiter Fehler"
    ) == ("NO-GO", ["1. Erster Fehler", "2. Zweiter Fehler"])
    # geschlossenes Zitat zaehlt nie
    assert gc.extract_verdict(
        "```\nURTEIL: NO-GO\n```\nURTEIL: GO")[0] == "GO"


def test_6047_urteil_go_hebt_kein_heutiges_no_go_auf():
    for text in ["VERDIKT: NO-GO\nURTEIL: GO", "Gate: NO-GO\nURTEIL: GO",
                 "NO-GO\nURTEIL: GO", "VERDIKT: GO\n1. Test rot\nURTEIL: GO"]:
        assert gc.extract_verdict(text)[0] == "NO-GO", text
    # eine nur erwaehnte Ablehnung kippt ein heutiges GO nicht
    for zusatz in ["URTEIL: GO\nkein URTEIL: NO-GO noetig",
                   "URTEIL: GO ohne Auflagen", "URTEIL: GO mit Auflage",
                   "Ich pruefte, ob URTEIL: NO-GO noetig ist"]:
        text = "VERDIKT: GO\n" + zusatz
        assert gc.extract_verdict(text)[0] == "GO", text


def test_6047_urteil_go_kippt_bei_blocker_und_auflage():
    assert gc.extract_verdict("URTEIL: GO\n1. Test rot") == (
        "NO-GO", ["1. Test rot"])
    for wort in ["Auflage", "Bedingung", "Vorbehalt", "condition"]:
        text = "URTEIL: GO mit " + wort
        assert gc.extract_verdict(text)[0] != "GO", text
    # eine wiederholte Zustimmung loescht den Blocker nicht
    assert gc.extract_verdict("URTEIL: GO\n1. Test rot\nURTEIL: GO") == (
        "NO-GO", ["1. Test rot"])
    # Blocker VOR der ersten Zustimmung zaehlen nicht
    assert gc.extract_verdict("1. Punkt\nURTEIL: GO") == ("GO", [])


def test_aav_die_drei_restfaelle_sind_zu():
    """W-NEU-GEGENCHECK-VERDIKT-2: die drei benannten Reste aus acht Runden.

    (1) Ein Gate-Treffer schrieb die Fundstelle nicht fort — deshalb lief die
        Blocker-Suche ins Leere und `Gate: GO` mit Blockern darunter blieb GO,
        waehrend dieselbe Lage bei `Verdikt: GO` korrekt kippt.
    (2) `+` fehlte in den Listen-Zeichen, obwohl es in Markdown eines der drei
        ist — eine Blocker-Aufzaehlung mit `+` kippte ein GO nicht.
    (3) "Letztes Vorkommen zaehlt" liess ein spaeter zitiertes `VERDIKT: GO`
        ein ausdrueckliches Nein aufheben.
    """
    assert gc.extract_verdict("Gate: GO\n1. Blocker: Test rot")[0] == "NO-GO"
    assert gc.extract_verdict("VERDIKT: GO\n+ Blocker: Test rot")[0] == "NO-GO"
    assert gc.extract_verdict("VERDIKT: NO-GO\n\nZitat:\nVERDIKT: GO")[0] == "NO-GO"


def test_aay_satzinternes_nein_setzt_kein_veto_bewusste_wahl():
    """Die getragene Grenze — festgenagelt, damit sie sich nicht unbemerkt dreht.

    Ein Nein, das NUR mitten im Satz steht, kann von einem spaeteren Ja am
    Zeilenanfang ueberschrieben werden. Das ist **vorbestehend** (gegen den
    `main`-Stand gemessen) und bleibt bewusst so: liesse man auch satzinterne
    Neins vetoen, kippte jede zustimmende Antwort, die das Wort nur ERWAEHNT.
    Beide Richtungen stehen hier nebeneinander, damit die Wahl sichtbar ist.
    """
    # (a) die getragene Schwaeche
    ueberschrieben = ("Ich lehne ab, also VERDIKT: NO-GO steht fest.\n\n"
                      "Das Format waere:\nVERDIKT: GO")
    assert gc.extract_verdict(ueberschrieben)[0] == "GO", (
        "Verhalten geaendert — das ist eine Entscheidung, kein Versehen: "
        "pruefe, ob die Erwaehnungs-Faelle in test_aaw noch gruen bleiben")
    # (b) der Grund, warum es so bleibt: Erwaehnungen duerfen nicht kippen
    assert gc.extract_verdict(
        "Ich pruefte, ob ein VERDIKT: NO-GO noetig ist - nein.\n\nVERDIKT: GO"
    )[0] == "GO"
    # (c) ein Nein am Zeilenanfang vetot dagegen immer
    assert gc.extract_verdict("VERDIKT: NO-GO\n\nZitat:\nVERDIKT: GO")[0] == "NO-GO"


def test_aax_spaetes_gate_versteckt_keinen_frueheren_blocker():
    """Selbst eingebaut und vom Gegencheck gefunden — der „Sandwich"-Fall.

    Die erste Fassung des Gate-Fixes schob die Blocker-Fundstelle auch hinter
    ein bereits gefundenes primaeres Verdikt. Ein spaetes `Gate: GO` hob sie
    damit ueber einen Blocker, der VORHER stand:
        VERDIKT: GO / + Blocker: Test rot / Gate: GO  ->  faelschlich GO
    Ein Gate-GO darf ein primaeres Urteil nicht ueberstimmen, also auch dessen
    Blocker-Fenster nicht verschieben.
    """
    assert gc.extract_verdict("VERDIKT: GO\n+ Blocker: Test rot\nGate: GO")[0] == "NO-GO"
    assert gc.extract_verdict("VERDIKT: GO\n1. Blocker: x\nGate: GO")[0] == "NO-GO"
    # Gegenprobe: ohne primaeres Verdikt traegt das Gate weiter — mit und ohne Blocker
    assert gc.extract_verdict("Gate: GO\n1. Blocker: x")[0] == "NO-GO"
    assert gc.extract_verdict("Gate: GO\nAlles sauber.")[0] == "GO"


def test_aaw_primaer_veto_nimmt_gruen_nicht_weg():
    """Gegenprobe zur geaenderten Regel: ohne NO-GO aendert sie nichts.

    Der Riegel darf nur greifen, wo wirklich ein zaehlendes Nein steht — sonst
    waere der Waechter in Dauer-Alarm.
    """
    for out, exp in [
        ("Analyse\n\nVERDIKT: GO", "GO"),
        ("Gate: GO", "GO"),
        ("Gate: GO\nAlles sauber geprueft.", "GO"),
        ("**VERDIKT: GO**", "GO"),
        # Der teure Fall: eine ZUSTIMMENDE Antwort, die das Wort NO-GO nur
        # ERWAEHNT. Eine erste Fassung des Primaer-Vetos kippte die auf NO-GO
        # (selbst gemessen) — das waere Dauer-Alarm gewesen, also genauso
        # kaputt wie falsches Gruen. Das Veto zaehlt nur aus einer Aussage
        # am Zeilenanfang, spiegelbildlich zur GO-Richtung.
        ("Alles geprueft, kein NO-GO gefunden.\n\nVERDIKT: GO", "GO"),
        ("Ich pruefte, ob ein VERDIKT: NO-GO noetig ist - ist es nicht.\n\nVERDIKT: GO", "GO"),
        ("Die Regel sagt: ein NO-GO vetot immer.\n\nVERDIKT: GO", "GO"),
        ("## Ergebnis\n- A ok\n- B ok\n\nVERDIKT: GO", "GO"),
    ]:
        assert gc.extract_verdict(out)[0] == exp, out[:40]


def test_aac_gruen_bleibt_erreichbar():
    """Waechter-Pflicht: die Verschaerfungen duerfen GO nicht unerreichbar machen.

    Beide angesagten Wege muessen tragen — der Block-Vertrag und die nackte
    Zeile. Ein Tor, das nie gruen wird, ist genauso kaputt wie eines mit
    falschem Gruen (Memory `feedback_pruefer_gruen_muss_erreichbar_sein`).
    """
    assert gc.extract_verdict("Lange Analyse ...\n\nVERDIKT: GO")[0] == "GO"
    assert gc.extract_verdict("Lange Analyse ...\n\nGO")[0] == "GO"
    assert gc.extract_verdict("Alles geprueft.\n\n**GO**\n")[0] == "GO"


def test_ab_standalone_nur_wenn_die_zeile_sonst_nichts_traegt():
    """Fliesstext mit GO am Zeilenanfang ist KEIN Verdikt (kein falsch-GO)."""
    for out in [
        "GO waere hier falsch, weil der Test rot ist.",
        "GO/NO-GO haengt vom Testlauf ab.",
        "Ein GO gibt es erst nach dem Fix.",
        "kein verdikt hier",
    ]:
        v, _ = gc.extract_verdict(out)
        assert v is None, "%r -> %s (erwartet None/unparsbar)" % (out[:40], v)


def test_ac_standalone_no_go_vetot_ein_primaeres_go():
    """Symmetrie zum Gate-Veto: irgendein NO-GO => NO-GO (fail-closed)."""
    v, _ = gc.extract_verdict("NO-GO\n\nspaeter im Text:\nVERDIKT GO")
    assert v == "NO-GO", v
    # umgekehrt hebt ein standalone-GO ein primaeres NO-GO NICHT auf
    v2, _ = gc.extract_verdict("VERDIKT NO-GO\n\nGO")
    assert v2 == "NO-GO", v2


def test_ad_standalone_go_mit_folgenden_blockern_kippt():
    """Die Kippregel gilt auch fuer die neue Erkennung: GO + Blocker => NO-GO."""
    v, bl = gc.extract_verdict("GO\n\n1. Blocker: Test rot")
    assert v == "NO-GO", v
    assert bl, bl


def test_ae_bestandsfaelle_unveraendert():
    """Die alten Parser-Faelle duerfen sich durch die Erweiterung nicht drehen."""
    for out, exp in [
        ("bla\nVERDIKT GO\nrest", "GO"),
        # s. o. — Reihenfolge zaehlt nicht mehr, ein NO-GO vetot immer
        ("VERDIKT NO-GO\nmid\nVERDIKT GO", "NO-GO"),
        ("Gate: GO", "GO"),
        ("Gate: GO mit Pflicht-Auflagen", "NO-GO"),
        ("VERDIKT NO-GO\nGate: GO", "NO-GO"),
        ("Verdikt: GO\nalles gut", "GO"),
        ("VERDIKT GO unter Auflage", "NO-GO"),
    ]:
        v, _ = gc.extract_verdict(out)
        assert v == exp, "%r -> %s (erwartet %s)" % (out[:30], v, exp)


def test_af_format_block_wird_angehaengt_nicht_ersetzt():
    """Der Aufrufer-Prompt bleibt vollstaendig; der Vertrag kommt ans Ende.

    UMGESTELLT in Welle SYS-PRUEFER-ROLLE-01 W1: Der Test pruefte frueher
    `voll.startswith(...)`. Seit die Rollen-Ansage VORANGESTELLT wird, steht
    der Aufrufer-Text nicht mehr ganz am Anfang — nur diese Zusicherung faellt.
    Die eigentliche Zusage bleibt und wird hier weiter belegt: der
    Aufrufer-Text ist woertlich und vollstaendig enthalten und steht VOR dem
    Format-Block.
    """
    roh = "# Mein Pruefauftrag\n\nPruefe A und B.\n"
    voll = gc.prompt_mit_format(roh)
    assert roh.rstrip() in voll, voll[:200]
    assert "# Mein Pruefauftrag" in voll
    assert "Pruefe A und B." in voll
    assert "VERDIKT" in voll
    assert voll.index("Pruefe A und B.") < voll.index("VERDIKT")
    # neu: die Rollen-Ansage steht VOR dem Aufrufer-Text
    assert voll.startswith(gc.PROMPT_ROLLEN_BLOCK), voll[:200]
    assert voll.index(gc.PROMPT_ROLLEN_BLOCK) < voll.index("# Mein Pruefauftrag")


def test_afa_format_block_traegt_selbst_kein_lesbares_urteil():
    """Der Fix, den diese Welle sich selbst eingebrockt hatte (Runde 8).

    Eine erste Fassung des Blocks enthielt `VERDIKT: GO` woertlich. Damit
    stand die parsbare Zustimmung in JEDEM Pruef-Auftrag — und ein Pruefer,
    der die Anweisung zitiert, hatte sie in seiner Antwort. Vor der Welle war
    dieses Echo unmoeglich; der Block hat es selbst erzeugt. Er beschreibt das
    Urteil deshalb, statt es hinzuschreiben.
    """
    assert gc.extract_verdict(gc.PROMPT_FORMAT_BLOCK)[0] is None, \
        "der Format-Block traegt selbst ein lesbares Urteil"
    assert gc.extract_verdict(gc.PROMPT_AUDIT_EINWAND_BLOCK)[0] is None
    assert gc.extract_verdict(gc.prompt_mit_format("Pruefe X.", "audit"))[0] is None
    # auch angehaengt an einen Auftrag darf nichts Parsbares entstehen
    voll = gc.prompt_mit_format("# Auftrag\n\nPruefe X.\n")
    assert gc.extract_verdict(voll)[0] is None, voll[-200:]


def test_afb_rollen_block_traegt_selbst_kein_lesbares_urteil():
    """Dieselbe Falle wie beim Format-Block, fuer den neuen Vorspann.

    Der Vorspann (SYS-PRUEFER-ROLLE-01 W1) steht im regulaer gebauten
    Pruef-Auftrag (die eine Ausnahme belegt `test_afd_...`) und landet damit
    potenziell in jeder zitierenden Antwort. Traegt er ein
    parsbares Urteil — auch nur als Zitat oder Beispiel —, ist er selbst eine
    Falsch-Gruen-Quelle. Er spricht deshalb nur VON der verlangten
    Urteils-Zeile, ohne sie zu zeigen.
    """
    assert gc.extract_verdict(gc.PROMPT_ROLLEN_BLOCK)[0] is None, \
        "die Rollen-Ansage traegt selbst ein lesbares Urteil"


def test_afc_reihenfolge_ansage_dann_auftrag_dann_format():
    """Die Reihenfolge IST die Substanz dieser Welle.

    Eine Rollen-Ansage, die hinter dem Stoff steht, kann ihn nicht rahmen —
    genau das war der Defekt (der angehaengte Format-Block wurde fuer einen
    Abschnitt des gepruefen Dokuments gehalten). Hier wird die Ordnung
    Ansage -> Aufrufer-Text -> Format-Block ueber Index-Vergleiche belegt.
    """
    voll = gc.prompt_mit_format("# Auftrag\n\nPruefe X.\n")
    i_ansage = voll.index("Rollen-Ansage")
    i_auftrag = voll.index("# Auftrag")
    i_format = voll.index("Antwort-Format")
    assert i_ansage < i_auftrag < i_format, (i_ansage, i_auftrag, i_format)
    assert voll.index("Pruefe X.") < i_format


def _erwarte_drei_planfragen_mit_ausschluss(text):
    assert "Beantworte alle vier Fragen ausdruecklich:" in text
    block = text.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    fragen = [zeile for zeile in block.splitlines()
              if zeile[:1].isdigit() and zeile[1:3] == ". "]
    assert len(fragen) == 4, fragen
    frage2 = block.split("2. Enthält", 1)[1].split("3. Baut", 1)[0]
    for wort in ("Grund", "Messlage", "Messschritt", "Ausschluesse",
                 "vor und in der Planung", "sichtbarer Liste", "ungemessen",
                 "Messweg fehlt", "unbegruendeten Ausschluss", "Detailbeschreibung",
                 "Ausschlussbehauptung", "Fundstelle", "konkret begruendeten Einwand",
                 "weiteres Tor", "zusaetzliche Pruefrunde",
                 "Beseitigungs-Aufwand", "abgewogen", "Nutzen-Vergleich",
                 "Messschritt", "kein Weg betroffen", "Hindernis und Aufwand",
                 "Kein NO-GO ohne", "Werkzeug-Ausschluss", "Vergleichslauf",
                 "Fundort der Rohausgabe", "Hans' Wort"):
        assert wort in frage2, wort
    # Hans 2026-11-13: keine Zahl, kein Minutenbereich, keine Schwelle
    assert "Scheitert ein verworfener" in frage2 and "Unterhalb der" in frage2, "Klausel-Anker fehlen in Frage 2"
    klausel = " ".join(frage2.split("Scheitert ein verworfener", 1)[1].split("Unterhalb der", 1)[0].split())
    assert "Minuten" not in klausel and "BAUCH" not in klausel
    assert not re.search(r"\d", klausel), klausel
    # Runde 3: Beanstandungs-Faelle (a)/(b) einzeln pruefen (Fall b darf nicht still entfallen)
    assert "wenn (a)" in klausel and "oder (b)" in klausel, klausel
    fall_a = klausel.split("(a)", 1)[1].split("(b)", 1)[0]
    fall_b = klausel.split("(b)", 1)[1].split("Kein NO-GO", 1)[0]
    # Runde 4: volle Bedingungs-Wendungen, damit eine Umkehr ohne->mit auffaellt
    assert "ohne Messschritt und ohne offen benanntes" in fall_a and "Messweg fehlt" in fall_a, fall_a
    assert "mit Messschritt" not in fall_a, fall_a
    assert "ohne Nutzen-Vergleich verwirft" in fall_b and "allein ueber das Hindernis" in fall_b, fall_b
    assert "mit Nutzen-Vergleich verwirft" not in fall_b, fall_b
    assert "Messweg fehlt" in klausel.split("(a)", 1)[0], klausel
    # Zitat im Regel-Doc enthaelt die Klausel woertlich (Leerraum normalisiert)
    norm = lambda s: " ".join(s.split())
    from pathlib import Path
    wb = (Path(__file__).resolve().parent.parent / "regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    assert " Antworte" in klausel, "Antwortformat-Anker fehlt"
    kern = norm("Scheitert ein verworfener " + klausel).split(" Antworte")[0]
    assert kern in norm(wb), kern


def _erwarte_keine_planfragen(text):
    for wort in ("Pflichtfragen an jeden Plan-Pruefer", "Messschritt",
                 "Ausschlussbehauptung", "Beantworte alle vier Fragen ausdruecklich:"):
        assert wort not in text, wort


def test_plan_pflichtfragen_nur_bei_plan():
    roh = "# Eigene Entscheidungsfrage\n"
    plan = gc.prompt_mit_format(roh, "plan")
    assert gc.PROMPT_PLAN_PFLICHTFRAGEN in plan
    _erwarte_drei_planfragen_mit_ausschluss(plan)
    assert "Enthält der Plan eine Entscheidung" in plan
    assert "Enthält dieser Plan selbst eine aktive Wege-Suche" in plan
    assert roh.rstrip() in plan
    assert "E1" not in gc.PROMPT_PLAN_PFLICHTFRAGEN
    assert gc.extract_verdict(plan)[0] is None
    assert plan.index(roh.rstrip()) < plan.index(gc.PROMPT_PLAN_PFLICHTFRAGEN)
    assert plan.index(gc.PROMPT_PLAN_PFLICHTFRAGEN) < plan.index(gc.PROMPT_KLASSEN_FORMAT_BLOCK)
    for art in (None, "kontra", "treue", "smoke"):
        text = gc.prompt_mit_format(roh, art)
        assert text == gc.PROMPT_ROLLEN_BLOCK + roh.rstrip() + gc.PROMPT_FORMAT_BLOCK
        assert gc.PROMPT_PLAN_PFLICHTFRAGEN not in text
        _erwarte_keine_planfragen(text)


@pytest.mark.parametrize("mit_t5", [False, True])
def test_e9_testfrage_auftrag_und_fingerabdruck(mit_t5):
    """#3236 E9.2: Pflichtfrage fehlt bisher trotz vorhandener Testnachweise."""
    titel = "## Testfrage im Audit (Pruef-Auftrag, nicht Pruefstoff)"
    audit = gc.prompt_mit_format("BAU-BERICHT", "audit", mit_t5)
    vorlage = gc.vorlagen_text("audit", mit_rueckverfolgung=mit_t5)
    assert audit.count(titel) == vorlage.count(titel) == 1
    assert "nächstliegenden vorhandenen Test" in audit
    assert "PRUEFBLOCKADE" in audit
    assert "NO-GO" in audit
    assert "Pflichtfeld" in audit
    assert audit == (gc.PROMPT_ROLLEN_BLOCK + "BAU-BERICHT"
                     + vorlage.removeprefix(gc.PROMPT_ROLLEN_BLOCK))
    for art in ("plan", "kontra", "treue", "beispiel", "smoke"):
        assert titel not in gc.prompt_mit_format("BAU", art, mit_t5)


def test_audit_einwand_block_nur_bei_audit():
    roh = "# Auftrag\nPruefe X.\n"
    assert gc.prompt_mit_format(roh, "audit") == (
        gc.PROMPT_ROLLEN_BLOCK + roh.rstrip()
        + gc.PROMPT_AUDIT_EINWAND_BLOCK + gc.PROMPT_AUDIT_WEG_ZEILE
        + gc.PROMPT_AUDIT_TESTFRAGE  # #3236 E9.2: neuer Audit-Auftragsblock
        + gc.PROMPT_AUDIT_EINBETTUNG  # #3639 W-AR-10
        + gc.PROMPT_EINWAND_KLASSEN + gc.PROMPT_EIGENE_LAEUFE + gc.PROMPT_KLASSEN_FORMAT_BLOCK
        + gc.PROMPT_AUDIT_BIS_URTEIL)  # #5971: ganz am Schluss, nur im Audit
    for art in (None, "plan", "kontra", "treue", "smoke"):
        assert gc.PROMPT_AUDIT_EINWAND_BLOCK not in gc.prompt_mit_format(roh, art)
    assert gc.prompt_mit_format(roh, "plan") == (
        gc.PROMPT_ROLLEN_BLOCK + roh.rstrip()
        + gc.PROMPT_PLAN_PFLICHTFRAGEN + gc.PROMPT_EINWAND_KLASSEN
        + gc.PROMPT_EIGENE_LAEUFE + gc.PROMPT_KLASSEN_FORMAT_BLOCK)


@pytest.mark.parametrize("mit_t5", [False, True])
def test_war10_audit_auftrag_traegt_vier_fragen(mit_t5):
    """#3639 W-AR-10: die Pruefpunkte der archivierten Rolle gehen verloren."""
    audit = gc.prompt_mit_format("BAU", "audit", mit_t5)
    titel = "## Einbettung und Verstaendlichkeit im Audit (Pruef-Auftrag, nicht Pruefstoff)"
    assert audit.count(titel) == 1
    assert audit.index("## Testfrage im Audit") < audit.index(titel)
    block = audit.split(titel, 1)[1].split("\n## ", 1)[0]
    fragen = [z for z in block.splitlines() if z[:2] in ("1.", "2.", "3.", "4.")]
    assert len(fragen) == 4, block
    for frage, worte in zip(fragen, (
            ("uebrige System", "naechste Leser", "beide Fundstellen"),
            ("Systemgrenzen", "Pflichtfelder", "sauberer Schnitt",
             "feedback_fallback_philosophie.md"),
            ("Querschnitt", "Aufrufer", "Schwester-Varianten", "Texte"),
            ("erreichbar", "echten Aufrufer", "Haupt-Methode", "Dummy-/Mock-Aufruf",
             "aeusseren Grenze", "nicht nur importiert", "Bau-Bericht",
             "lesenden Aufruf"))):
        for wort in worte:
            assert wort in frage, (wort, frage)
    regel = ("regeln/bei-skript-und-pruefer-bau/"
             "regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md")
    zeilen = block.splitlines()
    testbau = [z for z in zeilen if z.startswith("Dazu bei neuen oder geaenderten Tests:")]
    assert len(testbau) == 1, block
    assert zeilen.index(testbau[0]) > zeilen.index(fragen[3])
    for wort in ("H1-H8", regel,
                 "`HINWEIS: Testbau — <Test-ID> — <H-Nummer> — <Verstoss> — "
                 "beheben oder dem Router melden`",
                 "nie allein Grund fuer NO-GO", "Einwand-Vertrag"):
        assert wort in testbau[0], (wort, testbau[0])
    assert os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), regel))
    assert block.strip() in gc.vorlagen_text("audit", mit_rueckverfolgung=mit_t5)
    for art in (None, "plan", "kontra", "treue", "beispiel", "holdout", "smoke"):
        assert titel not in gc.prompt_mit_format("BAU", art, mit_t5), art


def test_war10_design_fund_bleibt_hinweis():
    """#3639 W-AR-10: ein Design-Fund ohne Schaden haelt den Bau auf."""
    audit = gc.prompt_mit_format("BAU", "audit")
    block = audit.split("## Einbettung und Verstaendlichkeit", 1)[1].split("\n## ", 1)[0]
    assert ("`HINWEIS: Einbettung — <datei:zeile> — <Fund> — <was waere passend>`"
            in block)
    assert "nie EINWAND, nie allein Grund fuer NO-GO" in block
    assert "gilt der bestehende Einwand-Vertrag" in block
    antwort = ("HINWEIS: Einbettung — a.py:1 — zweite Einstellungs-Datei neben b.json "
               "— b.json erweitern\nVERDIKT: GO\n")
    assert gc.extract_verdict(antwort) == ("GO", [])
    assert gc.extract_einwaende(antwort) == []
    assert len(gc.extract_hinweise(antwort)) == 1


def test_war10_probe_diffs_ergeben_hinweise():
    """#3639 W-AR-10: Probe-Diff und Einbettungs-Block erreichen den Pruefer,
    seine Hinweise kommen vollstaendig im Befund an und halten den Bau nicht auf."""
    proben = (
        (("diff --git a/einstellungen_neu.json b/einstellungen_neu.json\n"
          "new file mode 100644\n--- /dev/null\n+++ b/einstellungen_neu.json\n"
          "@@ -0,0 +1 @@\n+{\"takt\": 5}\n"),
         ("HINWEIS: Einbettung \u2014 einstellungen_neu.json:1 \u2014 zweite Einstellungs-Datei "
          "neben einstellungen.json:1, aus der dasselbe Skript liest \u2014 dort ergaenzen")),
        (("diff --git a/lauf.py b/lauf.py\n--- a/lauf.py\n+++ b/lauf.py\n"
          "@@ -1 +1 @@\n-ziel = daten[\"ziel\"]\n+ziel = daten.get(\"ziel\") or \"default\"\n"),
         ("HINWEIS: Einbettung \u2014 lauf.py:1 \u2014 Ersatzwert auf Pflichtfeld ziel "
          "\u2014 ohne Ersatzwert laut abbrechen")),
    )
    for diff, hinweis in proben:
        gesendet = []
        antwort = hinweis + "\nVERDIKT: GO\n"
        code, report = _run_check(
            "claude", [_ok(_GPT, antwort), _ok(_GLM, antwort)], pruef_art="audit",
            auftrag="# Audit\n\n" + diff, gesendet=gesendet)
        assert gesendet
        for text, papier in gesendet:
            assert diff.rstrip() in papier
            assert "## Einbettung und Verstaendlichkeit im Audit" in text
        assert [f["hinweise"] for f in report["findings"]] == [[hinweis]] * len(gesendet)
        assert code == gc.EX_GO


@pytest.mark.parametrize("mit_rueckverfolgung", [False, True])
def test_5971_schluss_gehoert_zum_ausgewiesenen_abschnitt(mit_rueckverfolgung):
    """#5971: die Rollen-Ansage nimmt nur den Schluss-Abschnitt aus, der sich als
    von gegencheck.py angehaengt ausweist. „Bis zum Urteil arbeiten“ samt der
    Blockade-Ausnahme muss deshalb zu diesem `## `-Abschnitt gehoeren.
    """
    zeilen = gc.prompt_mit_format("# Bau\n", "audit", mit_rueckverfolgung).splitlines()
    letzte = max(i for i, z in enumerate(zeilen) if z.startswith("## "))
    assert "angehaengt von gegencheck.py" in zeilen[letzte], zeilen[letzte]
    abschnitt = "\n".join(zeilen[letzte + 1:])
    assert "Bis zum Urteil arbeiten" in abschnitt
    assert "PRUEFBLOCKADE" in abschnitt
    # #5971 Nachbesserung 3: die Blockade-Ausnahme steht im Teil nach der
    # Unterüberschrift und nennt fehlendes Material oder Werkzeug-Ausfall
    # selbst (kein Verweis auf einen anderen Abschnitt).
    kopf = max(i for i, z in enumerate(abschnitt.splitlines())
               if "Bis zum Urteil arbeiten" in z)
    teil = "\n".join(abschnitt.splitlines()[kopf + 1:])
    assert "ohne das kein Urteil möglich ist" in teil, teil
    assert "Werkzeug" in teil, teil
    # #5971 Nachbesserung 4: der Schluss nennt die Werkzeug-Abschnitte vor dem
    # Antwort-Format (Überschrift-Zusatz „Pruef-Auftrag, nicht Pruefstoff“)
    # und die Testfrage im Audit ausdruecklich — sie gelten dem Pruefer ebenso.
    assert "Testfrage im Audit" in teil, teil
    assert "Pruef-Auftrag, nicht Pruefstoff" in teil, teil
    # #5971 Nachbesserung 4: jede `## `-Überschrift zwischen Prüfstoff und
    # Antwort-Format trägt den Zusatz (auch mit Rückverfolgungs-Schalter).
    format_i = zeilen.index(
        "## Antwort-Format (angehaengt von gegencheck.py — verbindlich)")
    stoff = zeilen.index("# Bau")
    for z in zeilen[stoff + 1:format_i]:
        if z.startswith("## "):
            assert "Pruef-Auftrag, nicht Pruefstoff" in z, z


def test_5971_audit_endet_mit_bis_zum_urteil():
    """#5971: der Audit-Auftrag endet mit `### Bis zum Urteil arbeiten`.

    Der Unterabschnitt steht ganz am Schluss, NACH dem Format-Block (er zaehlt in
    `vorlagen_text()` mit), nur bei `pruef_art == "audit"`, und
    `prompt_mit_format()` haengt ihn hinter den Pruefstoff.
    """
    text = gc.vorlagen_text("audit")
    assert text.endswith(gc.PROMPT_AUDIT_BIS_URTEIL)
    assert text.index(gc.PROMPT_KLASSEN_FORMAT_BLOCK) < text.index("### Bis zum Urteil arbeiten")
    voll = gc.prompt_mit_format("# Bau\n", "audit")
    assert voll.endswith(gc.PROMPT_AUDIT_BIS_URTEIL)
    for art in (None, "plan", "kontra", "treue", "smoke", "holdout", "beispiel"):
        vorlage = gc.vorlagen_text(art)
        assert gc.PROMPT_AUDIT_BIS_URTEIL not in vorlage, art
        assert "Bis zum Urteil arbeiten" not in vorlage, art


@pytest.mark.parametrize("prefix", ["", "- ", "* ", "+ ", "1. ", "**", "- **", "__"])
def test_extract_einwaende_markdown(prefix):
    line = prefix + "EINWAND: scripts/x.py:12 — gibt None statt Liste"
    assert gc.extract_einwaende(line) == [line]


@pytest.mark.parametrize("raw", [
    "EINWAND: gibt None statt Liste",
    "```text\nEINWAND: scripts/x.py:12 — falsch\n```",
    "> EINWAND: scripts/x.py:12 — falsch",
    "PRUEFBLOCKADE: keine Ausfuehrungswerkzeuge",
    "Freier Text EINWAND: scripts/x.py:12 — falsch",
])
def test_extract_einwaende_ohne_sichtbaren_beleg(raw):
    assert gc.extract_einwaende(raw) == []


def test_extract_einwaende_fundstelle_ohne_punkt():
    line = "EINWAND: Makefile:12 — Ziel fehlt"
    assert gc.extract_einwaende(line) == [line]
    assert gc.extract_einwaende("EINWAND: Zeile: 12 fehlt") == []


def test_extract_einwaende_vor_schlussverdikt():
    line = "EINWAND: scripts/x.py:12 — gibt None statt Liste"
    raw = line + "\nVERDIKT: NO-GO"
    assert gc.extract_verdict(raw) == ("NO-GO", [])
    assert gc.extract_einwaende(raw) == [line]


@pytest.mark.parametrize("label", ["**EINWAND**:", "**EINWAND:**", "_EINWAND_:"])
def test_extract_einwaende_hervorgehobenes_label(label):
    line = label + " scripts/x.py:12 — gibt None statt Liste"
    assert gc.extract_einwaende(line) == [line]


def test_audit_einwand_block_traegt_klassen_und_kern_regel():
    """W3: Klassen statt WIRKUNG, konservative Klasse bei unlesbarer Antwort."""
    block = gc.prompt_mit_format("Stoff", "audit")
    assert "| KLASSE:" in block
    assert "WIRKUNG:" not in block
    assert "Fehlt die Klasse oder ist sie unlesbar, gilt Kern." in block
    assert "Unsicher → höhere Klasse" in block
    assert "NO-GO nur mit mindestens einem Einwand" in block
    assert "Audit: Wirkung" not in block


def test_extract_einwaende_liest_zeile_mit_wirkungs_feld():
    line = ("EINWAND: scripts/x.py:1 — x | WIRKUNG: Kern · Ausloeser: normaler "
            "Lauf · Folge: falsches Ergebnis")
    assert gc.extract_einwaende(line + "\nVERDIKT: NO-GO") == [line]


def test_rand_hinweis_mit_wirkung_zaehlt_nicht_als_einwand():
    line = ("HINWEIS: scripts/x.py:1 — x | WIRKUNG: Rand · Ausloeser: seltener "
            "Fall · Folge: Optik · Aufwand: klein")
    assert gc.extract_einwaende(line + "\nVERDIKT: GO") == []
    assert gc.extract_hinweise(line + "\nVERDIKT: GO") == [line]


def test_judge_einwaende_ueberleben_rohtextkuerzung():
    line = "EINWAND: scripts/x.py:12 — gibt None statt Liste"
    raw = line + "\n" + "Begleittext\n" * 3000 + "VERDIKT: NO-GO"
    finding = gc._judge(_envelope_res(raw))
    assert finding["raw_output_truncated"] is True
    assert line not in finding["raw_output"]
    assert finding["einwaende"] == [line]
    assert finding["verdict"] == "NO-GO"
    assert finding["blockers"] == []
    assert gc._judge(_envelope_res("", adapter_exit=1))["einwaende"] == []


_FVE_MARKER = "3. Baut der Plan eine Faehigkeit"


def test_plan_pflichtfrage_fremdloesung_nur_bei_plan():
    """Beispiel 6: Frage 3 steht im Plan-Prompt, Einleitung verlangt alle
    drei; andere Pruef-Arten tragen sie nicht."""
    roh = "# Eigene Entscheidungsfrage\n"
    plan = gc.prompt_mit_format(roh, "plan")
    _erwarte_drei_planfragen_mit_ausschluss(plan)
    assert "Beantworte alle vier Fragen ausdruecklich:" in plan
    assert "Beantworte beide Fragen" not in plan
    assert _FVE_MARKER in plan
    assert "WFB-FVE-01" in gc.PROMPT_PLAN_PFLICHTFRAGEN
    # Frage 3 steht nach Frage 2 und vor dem Format-Block.
    assert (plan.index("Enthält dieser Plan selbst eine aktive Wege-Suche")
            < plan.index(_FVE_MARKER)
            < plan.index(gc.PROMPT_KLASSEN_FORMAT_BLOCK))
    for art in (None, "audit", "kontra", "treue", "smoke"):
        text = gc.prompt_mit_format(roh, art)
        assert _FVE_MARKER not in text
        assert "Fremdloesungs-Nachweis" not in text
        _erwarte_keine_planfragen(text)


def test_plan_pflichtfrage_fremdloesung_inhalt():
    """Abnahme A2 + Beispiele 1-5 (Lese-Pruefung des Fragetexts): Verweis auf
    WFB-FVE-01, vier Angaben, Bestand + Netzsuche (kein Produktname), Fundstelle UND Abrufstand,
    Ausnahme-Pruefung, kein Eigenbau-Urteil durch den Pruefer, Abgrenzung zu
    Frage 2."""
    f = gc.PROMPT_PLAN_PFLICHTFRAGEN
    assert f.count("laesst den Kandidaten offen") == 2
    _erwarte_drei_planfragen_mit_ausschluss(f)
    i3 = f.index(_FVE_MARKER)
    frage3 = " ".join(f[i3:].split())
    for muss in ("WFB-FVE-01", "regel_fremdloesung_vor_eigenbau",
                 "Fremdloesungs-Nachweis", "Suchbegriffe", "woertlich",
                 "eigene Bestand", "gemessen", "installierten Paketen",
                 "angebundenen Diensten", "Netzsuche",
                 "Fundstelle", "Abrufstand", "Ausnahme",
                 "Eigenbau-Urteil", "Unseres ist besser", "Frage 2", "NO-GO",
                 "Vergleichslauf", "Messweg", "Hans' Wort"):
        assert muss in frage3, muss
    for name in ("LangSmith", "LangGraph", "LangChain"):
        assert name not in frage3, name
    # Der Pruefer faellt das Eigenbau-Urteil NICHT — keine Urteilsaufforderung.
    assert "faellst du nicht" in frage3
    assert "entscheidet der Router" in frage3


def test_afd_ohne_lauf_datei_geht_das_original_ohne_beide_bloecke_raus():
    """Der EINE Weg an der Rollen-Ansage vorbei — belegt statt behauptet.

    Audit-Tor 2026-08-11 (`openai/gpt-5.6-terra`, NO-GO, angenommen): der
    Docstring der Rollen-Ansage sagte, sie stehe in JEDEM Pruef-Prompt. Das
    ist falsch. Scheitert das Anlegen/Schreiben der Lauf-Prompt-Datei, reicht
    `cmd_check` die ORIGINAL-Datei des Aufrufers an den Adapter weiter — dann
    fehlen BEIDE Bloecke, Ansage wie Format-Vertrag.

    Das ist Absicht und kein neues Loch dieser Welle (der Format-Block teilt
    es seit 2026-07-28): ein Pruef-Lauf ohne Vertrag ist besser als gar
    keiner.

    ZUSATZ nach Audit-Tor Runde 2 (`openai/gpt-5.6-sol`, NO-GO, angenommen):
    Eine erste Fassung dieses Tests prueft den AUSGANG des Laufs nicht — und
    der Docstring der Rollen-Ansage behauptete daneben, das Urteil falle auf
    diesem Zweig "fail-closed unparsbar" aus. Das ist falsch, und der Test
    nagelt jetzt genau das falsche Stueck fest: `extract_verdict` liest das
    Urteil aus der ANTWORT, nicht aus dem Prompt. Liefert das Modell die
    Verdikt-Zeile von sich aus, wird der Lauf GRUEN — ohne Rollen-Ansage,
    ohne Format-Vertrag. Wer das nicht weiss, haelt den Ausnahme-Zweig fuer
    ungefaehrlicher als er ist.
    """
    gesehen = []
    echtes_open = gc.open if hasattr(gc, "open") else open

    def _open_ohne_lauf_datei(datei, *a, **kw):
        if "gegencheck_prompt_" in str(datei):
            raise OSError("Temp-Verzeichnis nicht beschreibbar (Test)")
        return echtes_open(datei, *a, **kw)

    def _fake(argv, puls_datei, on_tick=None, **kw):
        p = argv[argv.index("--prompt-file") + 1]
        gesehen.append((p, Path(p).read_text(encoding="utf-8")))
        # Echte Adapter-Envelope, kein roher Text: nur so laeuft der Weg bis
        # zum Exit-Vertrag durch — und genau der ist hier die Aussage.
        return 0, json.dumps({
            "cli": argv[argv.index("--cli") + 1],
            "model": argv[argv.index("--model") + 1],
            "raw_output": "Der Plan traegt.\n\nVERDIKT: GO\n",
            "meta": {"returncode": 0, "run_status": "ok"}}), ""

    original = "# Mein Auftrag\n\nPruefe X.\n"
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.md", delete=False,
                                     encoding="utf-8")
    tf.write(original)
    tf.close()
    orig_wb = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake
    gc.open = _open_ohne_lauf_datei
    fehler = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=0)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(fehler):
            code = gc.cmd_check(args)
    finally:
        adapter_puls.warte_beobachtet = orig_wb
        del gc.open
    try:
        assert gesehen == [], "Originalfallback darf kein Kind starten"
        assert code == gc.EX_RUN_ERROR, code
        assert Path(tf.name).read_text(encoding="utf-8") == original
        warnung = fehler.getvalue()
        assert "Papier-Fassung" in warnung and "kein Originalfallback" in warnung, warnung
    finally:
        os.unlink(tf.name)


def _cmd_check_mit_prompt(prompt_text, argv_sammler, stdout_text="VERDIKT GO\n",
                          rc=0, roh_bytes=None):
    """cmd_check mit gemocktem Adapter-Lauf; sammelt die --prompt-file-Pfade.

    Liefert (prompt_datei_pfad, gesehene_prompt_pfade). Die Aufrufer-Datei
    bleibt erhalten, damit der Test sie danach vergleichen kann.
    """
    def _fake(argv, puls_datei, on_tick=None, **kw):
        if "--prompt-file" in argv:
            p = argv[argv.index("--prompt-file") + 1]
            argv_sammler.append(p)
            try:
                argv_sammler.append(("INHALT", Path(p).read_text(encoding="utf-8")))
            except OSError:
                argv_sammler.append(("INHALT", None))
        return rc, stdout_text, ""
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake
    if roh_bytes is not None:
        tf = tempfile.NamedTemporaryFile("wb", suffix="_prompt.md", delete=False)
        tf.write(roh_bytes)
    else:
        tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.md", delete=False,
                                         encoding="utf-8")
        tf.write(prompt_text)
    tf.close()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=0)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
    finally:
        adapter_puls.warte_beobachtet = orig
    return tf.name


def test_ah_cmd_check_schickt_den_vertrag_mit_und_laesst_das_original_heil():
    """Integration: der Pruefer bekommt den Format-Block, die Aufrufer-Datei nicht."""
    gesehen = []
    original = "# Mein Auftrag\n\nPruefe X.\n"
    pfad = _cmd_check_mit_prompt(original, gesehen)
    try:
        pfade = [g for g in gesehen if isinstance(g, str)]
        inhalte = [v for k, v in
                   (g for g in gesehen if isinstance(g, tuple)) if v]
        assert len(pfade) == 2, pfade
        # (a) beide Pruefer bekamen NICHT die Aufrufer-Datei
        assert all(os.path.abspath(p) != os.path.abspath(pfad) for p in pfade), pfade
        # (b) der Inhalt traegt Auftrag UND Vertrag
        assert inhalte, gesehen
        for txt in inhalte:
            assert "Pruefe X." not in txt, txt[:80]
            assert "Bezeichnete festgehaltene Papierfassungen" in txt
            assert "VERDIKT" in txt and "Antwort-Format" in txt
            # (b2) die LAUF-Datei traegt den Vorspann VOR dem Aufrufer-Text
            # und den Format-Block dahinter (SYS-PRUEFER-ROLLE-01 W1).
            # Absichtlich hier ueber die im Test erzeugte Lauf-Datei geprueft:
            # im echten Lauf wird sie im `finally` geloescht.
            assert gc.PROMPT_ROLLEN_BLOCK in txt, txt[:200]
            assert txt.index("Rollen-Ansage") < txt.index("Papierfassungen")
            assert txt.index("Papierfassungen") < txt.index("Antwort-Format")
        # (c) die Aufrufer-Datei ist unveraendert
        assert Path(pfad).read_text(encoding="utf-8") == original
    finally:
        os.unlink(pfad)


def _temp_leichen():
    """Nur die Lauf-Prompt-Dateien DES EIGENEN Prozesses (PID-eingegrenzt).

    Zaehlt das VERZEICHNIS, nicht nur die an den Adapter uebergebenen Pfade
    (Gegencheck-Runde 2): eine Datei, die angelegt und nie uebergeben wurde,
    taucht in der Pfad-Liste gar nicht auf — genau die Leiche, die der alte
    Test nicht finden konnte.

    Der Glob ist auf `os.getpid()` eingegrenzt: der Schreiber vergibt den
    Namen bereits prozess-eindeutig (`gegencheck_prompt_<pid>_<n>.md`,
    `scripts/gegencheck.py:2817`), also sieht dieser Helper nur die Dateien
    des eigenen Prozesses. Die Lauf-Dateien anderer Worker unter `-n auto`
    werden damit bewusst ausgeblendet (U3-Flatterer-Wurzel).
    """
    return set(Path(tempfile.gettempdir()).glob(f"gegencheck_prompt_{os.getpid()}_*"))


def test_ai_lauf_datei_wird_nach_dem_lauf_geloescht():
    """Kein Temp-Leck: die Lauf-Prompt-Datei ueberlebt cmd_check nicht."""
    vorher = _temp_leichen()
    gesehen = []
    pfad = _cmd_check_mit_prompt("Pruefe Y.\n", gesehen)
    try:
        temp_pfade = {p for p in gesehen if isinstance(p, str)}
        assert temp_pfade, gesehen
        for p in temp_pfade:
            assert not Path(p).exists(), "Lauf-Datei liegen geblieben: %s" % p
        neu = _temp_leichen() - vorher
        assert not neu, "Leiche im Temp-Verzeichnis: %s" % neu
    finally:
        os.unlink(pfad)


def test_aj_schreibfehler_kostet_den_lauf_nicht():
    """Der Vertrag ist eine Hilfe, kein Tor.

    Faellt das Anlegen aus, laeuft der Pruefer mit dem ORIGINAL-Prompt weiter
    (laute Warnung), statt dass cmd_check abstuerzt. Deckt beide Fehlerarten
    ab: OSError (Schreiben) und UnicodeDecodeError (Lesen) — letzterer ist eine
    ValueError-Unterart und waere an einem reinen `except OSError` vorbei.
    """
    # (1) Lese-Fehler, ECHT statt gemockt: ein Prompt, der kein UTF-8 ist.
    #     Wirft UnicodeDecodeError (ValueError-Unterart) — an einem reinen
    #     `except OSError` waere der vorbeigelaufen und haette cmd_check
    #     abstuerzen lassen.
    gesehen = []
    pfad = _cmd_check_mit_prompt(None, gesehen, roh_bytes=b"Pruefe \xff\xfe Z.\n")
    try:
        pfade = [p for p in gesehen if isinstance(p, str)]
        assert pfade == [], "UTF-8-Bruch darf keinen Originalfallback starten"
    finally:
        os.unlink(pfad)

    # (2) Schreib-/Anlege-Fehler (OSError) am selben except-Pfad.
    vorher_leichen = _temp_leichen()
    gesehen2 = []
    orig_fmt = gc.prompt_mit_format

    def _boom(_text, pruef_art=None):
        raise OSError("Platte voll")
    gc.prompt_mit_format = _boom
    try:
        pfad2 = _cmd_check_mit_prompt("Pruefe Z.\n", gesehen2)
    finally:
        gc.prompt_mit_format = orig_fmt
    try:
        pfade2 = [p for p in gesehen2 if isinstance(p, str)]
        assert pfade2 == [], "Schreibfehler darf keinen Originalfallback starten"
        # und die halbfertige Temp-Datei darf nicht liegen bleiben — im
        # VERZEICHNIS geprueft, nicht nur in der Pfad-Liste
        assert not (_temp_leichen() - vorher_leichen), _temp_leichen() - vorher_leichen
    finally:
        os.unlink(pfad2)


def test_ak_temp_leichen_blendet_fremde_worker_aus():
    """U3-Gegenprobe: _temp_leichen() ignoriert fremde Worker-Dateien.

    Belegt an-/abschaltbar die PID-Eingrenzung des Helpers (U3 der Welle
    W-TESTGATE-T0C): mit dem ALTEN breiten Glob `gegencheck_prompt_*` wuerde
    eine Datei eines fremden Workers mitgezaehlt (Cross-Worker-Flatterer unter
    `-n auto`), mit dem NEUEN PID-eingegrenzten Glob nicht mehr.

    Die Fremddatei traegt einen NICHT-numerischen Sentinel im PID-Slot
    (`TESTFREMD<uuid4>`), den kein echter Schreiber je erzeugt — der echte
    Schreiber nutzt immer eine numerische PID (`scripts/gegencheck.py:2817`).
    So matcht sie das alte breite Muster, aber NICHT das neue numerische
    `gegencheck_prompt_{os.getpid()}_*`, und es wird keine echte Worker-Datei
    ueberschrieben oder geloescht.
    """
    tmp = Path(tempfile.gettempdir())
    # (a) Fremddatei: kollisionssicherer, nicht-numerischer Sentinel im PID-Slot.
    fremd = tmp / ("gegencheck_prompt_TESTFREMD%s_0.md" % uuid.uuid4().hex)
    # (d) eigene Datei mit numerischer PID im PID-Slot (muss gesehen werden).
    eigen = tmp / ("gegencheck_prompt_%d_999999.md" % os.getpid())
    # Exklusiv anlegen — nie fremde Dateien ueberschreiben.
    with open(fremd, "x", encoding="utf-8") as fh:
        fh.write("x")
    try:
        # (b) das ALTE breite Muster sieht die Fremddatei sehr wohl:
        assert fremd in set(tmp.glob("gegencheck_prompt_*")), fremd
        # (c) der gefixte Helper (PID-eingegrenzt) sieht sie NICHT:
        assert fremd not in _temp_leichen(), fremd
        # (d) Gegenprobe: die eigene PID-Datei sieht der Helper sehr wohl.
        with open(eigen, "x", encoding="utf-8") as fh:
            fh.write("x")
        try:
            assert eigen in _temp_leichen(), eigen
        finally:
            # (e) eigene Testdatei wieder entfernen.
            eigen.unlink()
    finally:
        # (e) nur genau diese selbst angelegte Fremddatei entfernen.
        fremd.unlink()


def test_ag_format_block_ist_selbst_parsbar():
    """Was das Werkzeug ansagt, muss es auch lesen koennen (sonst Dauer-Alarm).

    Simuliert eine Antwort, die dem angesagten Format exakt folgt.
    """
    antwort_go = "Analyse ...\n\nVERDIKT: GO"
    antwort_nogo = "Analyse ...\n\nVERDIKT: NO-GO"
    assert gc.extract_verdict(antwort_go)[0] == "GO"
    assert gc.extract_verdict(antwort_nogo)[0] == "NO-GO"


def _run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    fails = []
    for t in tests:
        try:
            t()
            print("  [OK ] %s" % t.__name__)
        except AssertionError as e:
            print("  [FAIL] %s: %s" % (t.__name__, e))
            fails.append(t.__name__)
    print("\n%s" % ("ALLE GRUEN" if not fails else "FEHLER: %s" % fails))
    return 1 if fails else 0


# =========================================================================== #
# W1 (W-NEU-ADAPTER-ESKALATION-1, 2026-08-06) — der Fehlergrund kommt an
#
# S1.1  stderr_tail als sechstes Ernte-Feld
# S1.1b bytes_stderr als siebtes (bytes_stdout bewusst NICHT — deckungsgleich
#       mit len(raw_output.encode()), Hans-Entscheid 2026-08-06)
# S1.2  Modell-Fehler getrennt vom Adapter-Fehler
# =========================================================================== #

_LEERLAUF_ENVELOPE = json.dumps({
    "cli": "opencode", "model": "x", "raw_output": "",
    "meta": {"returncode": 1, "run_status": "run_error",
             "abbruch_grund": None, "abbruch_beleg": "",
             "zustand": "arbeitet",
             "stderr_tail": "Error: UnknownError ref err_0a8ce813",
             "bytes_stdout": 0, "bytes_stderr": 4711}})


def _lauf(envelope_text, rc):
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf(envelope_text, rc)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return gc.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig


def test_w1_stderr_tail_und_bytes_stderr_werden_geerntet():
    res = _lauf(_LEERLAUF_ENVELOPE, 0)
    assert res["stderr_tail"] == "Error: UnknownError ref err_0a8ce813", res
    assert res["bytes_stderr"] == 4711, res


def test_w1_bytes_stdout_wird_bewusst_nicht_geerntet():
    """Hans-Entscheid 2026-08-06 (Frage 0a): das Feld traegt nichts bei, weil es
    deckungsgleich mit der Laenge von raw_output ist. Wer es wieder aufnimmt,
    soll diesen Test reissen sehen und die Entscheidung neu begruenden."""
    res = _lauf(_LEERLAUF_ENVELOPE, 0)
    assert "bytes_stdout" not in res, res


def test_w1_modell_fehler_getrennt_vom_adapter_fehler():
    """S1.2 — der Leerlauf: Adapter-rc 0, Modell-rc 1. Frueher blieb `error`
    leer, weil es am ADAPTER-rc hing; der Fehlschlag war stumm."""
    res = _lauf(_LEERLAUF_ENVELOPE, 0)
    assert res["error"] == "", "der Adapter-Kanal darf sich NICHT geaendert haben"
    assert "UnknownError" in res["model_error"], res


def test_w1_modell_fehler_auch_ohne_stderr_text():
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "",
        "meta": {"returncode": 1, "run_status": "run_error",
                 "stderr_tail": "", "bytes_stderr": 0}})
    res = _lauf(env, 0)
    assert "rc=1" in res["model_error"], res


def test_w1_saubere_laeufe_bleiben_unberuehrt():
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "VERDIKT: GO",
        "meta": {"returncode": 0, "run_status": "ok", "stderr_tail": "",
                 "bytes_stderr": 0}})
    res = _lauf(env, 0)
    assert res["model_error"] == "", res
    assert res["stderr_tail"] == "" and res["bytes_stderr"] == 0, res


def test_w1_die_drei_felder_stehen_im_befund():
    """Der Befund ist das, was den Aufrufer erreicht — dort muessen sie stehen."""
    res = _lauf(_LEERLAUF_ENVELOPE, 0)
    finding = gc._judge(res)
    assert finding["stderr_tail"] == "Error: UnknownError ref err_0a8ce813"
    assert finding["bytes_stderr"] == 4711
    assert "UnknownError" in finding["model_error"]


def test_w1_aendert_das_urteil_nicht():
    """Reine Diagnose-Felder: das Tor bleibt exakt so scharf wie vorher."""
    res = _lauf(_LEERLAUF_ENVELOPE, 0)
    finding = gc._judge(res)
    assert finding["verdict"] is None, "Modell-rc != 0 -> nie ein GO"
    assert gc.exit_verdict([finding]) == gc.EX_RUN_ERROR


def test_w1_kaputte_bytes_angabe_wird_nicht_uebernommen():
    """Keine geratenen Zahlen: was keine ganze Zahl ist, wird None."""
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "",
        "meta": {"returncode": 1, "bytes_stderr": "viele"}})
    res = _lauf(env, 0)
    assert res["bytes_stderr"] is None, res


# --- Typ-Riegel gegen kaputte Fremd-Envelope (Audit-Befund 1, 2026-08-06) ----
def test_w1_nicht_text_stderr_tail_wird_leerer_text():
    """`or ""` liess frueher JEDEN wahrheitswertigen Typ durch — der naechste
    Leser rief `.strip()` darauf auf und stuerzte ab statt fail-closed zu
    greifen. Die Envelope kommt aus einem FREMDEN Prozess."""
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "",
        "meta": {"returncode": 1, "stderr_tail": 123}})
    res = _lauf(env, 0)
    assert res["stderr_tail"] == "", res


def test_w1_nicht_text_raw_output_wird_leerer_text():
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": {"a": 1},
        "meta": {"returncode": 0}})
    res = _lauf(env, 0)
    assert res["raw_output"] == "", res


def test_w1_bool_ist_keine_byte_zahl():
    """In Python ist True eine ganze Zahl — `bytes_stderr: true` haette sonst
    als gemessene 1 gegolten."""
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "",
        "meta": {"returncode": 1, "bytes_stderr": True}})
    res = _lauf(env, 0)
    assert res["bytes_stderr"] is None, res


def test_w1_returncode_false_ist_kein_sauberer_lauf():
    """Audit-Runde 2 (2026-08-06) — der teuerste Fall der bool-ist-Zahl-Falle.

    `returncode` ist das Feld, an dem BEIDE Falsch-GO-Riegel haengen. In Python
    ist `False == 0`, also waere ein `"returncode": false` als sauberer Lauf
    durchgegangen — zusammen mit einem zustimmenden Modelltext ein echtes
    Falsch-GO. Jetzt: kein int -> None -> fail-closed.
    """
    env = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "VERDIKT: GO",
        "meta": {"returncode": False, "run_status": "ok"}})
    res = _lauf(env, 0)
    assert res["returncode"] is None, res
    finding = gc._judge(res)
    assert finding["verdict"] is None, "false darf NIE als sauberer Lauf gelten"
    assert gc.exit_verdict([finding]) == gc.EX_RUN_ERROR


def test_w1_returncode_bleibt_bei_echten_zahlen_unveraendert():
    for wert in (0, 1, 7):
        env = json.dumps({
            "cli": "opencode", "model": "x", "raw_output": "VERDIKT: GO",
            "meta": {"returncode": wert, "run_status": "ok"}})
        assert _lauf(env, 0)["returncode"] == wert


# =========================================================================== #
# W7/S7.1 — Der Wechsel wird sichtbar (Empfangsseite)
#
# Gemessener Ausgangszustand vor W7: der DIREKTE Pruefweg trug den Wechsel
# schon (`wechsel_historie` aus `_ersatz_kette`, W5/S5.6). Der GRAPH-Weg nicht:
# dort entscheidet `eskalation.py` den Wechsel VOR dem Lauf, an gegencheck ging
# aber nur `--pruefer-override SLOT=CLI:MODEL` — wer weichen musste und warum,
# stand nirgends im Befundpaket.
# =========================================================================== #

_VERMERK_BEISPIEL = {
    "slot": 0,
    "ersetzt": {"cli": "opencode", "model": _GPT},
    "ersatz": {"cli": "opencode", "model": _GLM},
    "grund": "pruef_infra_limit (infra)",
}


def _vermerk_json(**aenderung):
    eintrag = dict(_VERMERK_BEISPIEL)
    eintrag.update(aenderung)
    return json.dumps(eintrag, ensure_ascii=False)


def test_w7_vermerk_wird_geparst_und_bekommt_herkunft_eskalation():
    """Der Vorlauf-Vermerk kommt durch — und die Herkunft setzt DIESE Seite.

    Sie wird bewusst NICHT vom Aufrufer uebernommen: wo ein Wechsel entstand,
    weiss die Empfangsseite sicherer als der Absender.
    """
    out = gc._parse_wechsel_vermerke([_vermerk_json()])
    assert len(out) == 1
    assert out[0]["herkunft"] == "eskalation", "Default ist der Eskalations-Weg"
    assert out[0]["ersetzt"]["model"] == _GPT
    assert out[0]["ersatz"]["model"] == _GLM


def test_w7_ohne_schalter_bleibt_die_liste_leer():
    """Ohne den Schalter ist das Verhalten byte-gleich zum Stand vor W7."""
    assert gc._parse_wechsel_vermerke(None) == []
    assert gc._parse_wechsel_vermerke([]) == []


def test_w7_kaputtes_json_ist_ein_aufruffehler():
    for roh in ("{kein json", "[]", '"nur ein string"'):
        try:
            gc._parse_wechsel_vermerke([roh])
        except ValueError as exc:
            assert "wechsel-vermerk" in str(exc), exc
        else:
            raise AssertionError("erwartet ValueError fuer %r" % roh)


def test_w7_halber_vermerk_wird_abgelehnt():
    """Kein Halbsatz im Befund: fehlt WER oder WARUM, bricht der Aufruf ab.

    Ein Vermerk ohne Grund waere genau das, was S7.1 abschaffen will — man
    saehe DASS etwas geschah, nicht warum.
    """
    for feld in ("slot", "grund", "ersetzt", "ersatz"):
        eintrag = dict(_VERMERK_BEISPIEL)
        eintrag[feld] = "" if feld in ("grund",) else None
        try:
            gc._parse_wechsel_vermerke([json.dumps(eintrag)])
        except ValueError as exc:
            assert feld in str(exc), (feld, str(exc))
        else:
            raise AssertionError("erwartet ValueError bei fehlendem %r" % feld)
    # halb ausgefuellter Beteiligter: cli da, model fehlt
    try:
        gc._parse_wechsel_vermerke([_vermerk_json(ersatz={"cli": "opencode"})])
    except ValueError as exc:
        assert "ersatz" in str(exc), exc
    else:
        raise AssertionError("erwartet ValueError bei halbem 'ersatz'")


def test_w7_vorrunde_ist_von_aussen_erlaubt_lauf_nicht():
    """AUDIT-BLOCKER W7-R2 (openai/gpt-5.6-terra, 2026-08-10, angenommen).

    'lauf' bleibt gesperrt — nur DIESER Lauf darf behaupten, den Ausfall selbst
    gesehen zu haben. 'vorrunde' ist erlaubt, weil es genau das Gegenteil
    behauptet: jemand anders hat ihn gesehen, frueher.
    """
    out = gc._parse_wechsel_vermerke([_vermerk_json(herkunft="vorrunde")])
    assert out[0]["herkunft"] == "vorrunde"
    # `[]`/`{}` sind unhashbar — ohne die `str`-Pruefung zuerst flog hier ein
    # ungefangener TypeError am Validierungspfad vorbei (Audit-Runde 5).
    for verboten in ("lauf", "", "phantasie", None, 7, [], {}):
        try:
            gc._parse_wechsel_vermerke([_vermerk_json(herkunft=verboten)])
        except ValueError as exc:
            assert "herkunft" in str(exc), exc
        else:
            raise AssertionError("erwartet ValueError fuer herkunft=%r" % verboten)


def test_w7_unbrauchbarer_vermerk_wird_abgelehnt():
    """AUDIT-BLOCKER W7-R1 (openai/gpt-5.5, 2026-08-10, angenommen).

    Die erste Fassung fing nur `None` und den LEEREN String. Ein Slot "x" und
    ein `{"cli": "   "}` kamen durch und standen dann als vermeintliches "WER"
    im Befund. Ein unbrauchbarer Vermerk ist schlimmer als keiner: er sieht aus
    wie eine Chronik, belegt aber nichts.
    """
    kaputt = [
        _vermerk_json(slot="x"),                    # kein int
        _vermerk_json(slot=-1),                     # negativ
        _vermerk_json(slot=True),                   # bool ist kein Slot
        _vermerk_json(slot=1.5),                    # keine ganze Zahl
        _vermerk_json(ersetzt={"cli": "   ", "model": _GPT}),
        _vermerk_json(ersatz={"cli": "opencode", "model": "  "}),
        _vermerk_json(ersatz={"cli": "opencode", "model": 7}),
        _vermerk_json(ersatz="opencode:glm"),       # kein Objekt
        _vermerk_json(grund="   "),                 # nur Leerzeichen
        _vermerk_json(grund=42),                    # kein Text
    ]
    for roh in kaputt:
        try:
            gc._parse_wechsel_vermerke([roh])
        except ValueError as exc:
            assert "wechsel-vermerk" in str(exc), exc
        else:
            raise AssertionError("erwartet ValueError fuer %r" % roh)


def test_w7_raender_werden_normalisiert():
    """Kein `" glm-5.2 "` im Befund — sonst stimmt der Name optisch nicht."""
    out = gc._parse_wechsel_vermerke([
        _vermerk_json(ersatz={"cli": " opencode ", "model": " %s " % _GLM},
                      grund="  pruef_infra_limit  ")])
    assert out[0]["ersatz"] == {"cli": "opencode", "model": _GLM}
    assert out[0]["grund"] == "pruef_infra_limit"


def test_w7_slot_null_ist_ein_gueltiger_slot():
    """Regressions-Wache gegen Truthiness: Slot 0 ist der ERSTE Slot, nicht 'leer'.

    `slot` steht in der Pflichtfeld-Pruefung; eine Falsy-Pruefung wuerde den
    haeufigsten Fall (Slot 0) als fehlend ablehnen.
    """
    out = gc._parse_wechsel_vermerke([_vermerk_json(slot=0)])
    assert out[0]["slot"] == 0


def test_w7_vermerk_steht_im_befund_und_zwar_vorn():
    """S7.1 ganz: der Vermerk landet im BEFUNDPAKET, nicht nur im Graph-Zustand.

    Vorlauf zuerst — er beschreibt die Lage, mit der dieser Lauf STARTETE.
    """
    orig = gc.run_adapter
    gc.run_adapter = lambda cli, model, prompt_file, timeout, effort=None, \
        popen_fn=None, pid_melder=None, **kwargs: dict(_ok(model, "VERDIKT GO\n"), cli=cli)
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Bitte pruefen.\n")
    tf.close()
    buf, err = io.StringIO(), io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name,
                                     effort=None, timeout=5,
                                     wechsel_vermerk=[_vermerk_json()])
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            code = gc.cmd_check(args)
    finally:
        gc.run_adapter = orig
        os.unlink(tf.name)
    report = json.loads(buf.getvalue())
    assert code == gc.EX_GO, code
    hist = report["wechsel_historie"]
    assert len(hist) == 1, hist
    assert hist[0]["herkunft"] == "eskalation"
    assert hist[0]["ersetzt"]["model"] == _GPT
    # ... und in der lesbaren Zusammenfassung ebenfalls, mit Herkunft.
    assert "[WECHSEL/eskalation]" in err.getvalue(), err.getvalue()


def test_w7_ohne_vermerk_und_ohne_wechsel_ist_die_historie_leer():
    """Praezisierung aus Audit-Runde 4 (gpt-5.6-sol, angenommen).

    Der Test hiess vorher "... wie vor W7" und stuetzte damit eine zu starke
    Zusicherung: OHNE Schalter, aber MIT einem laufinternen Wechsel traegt der
    Befund jetzt zusaetzlich `herkunft: "lauf"`. Die richtige Zusicherung ist
    **additiv erweitert** (kein Feld entfernt oder umgedeutet), nicht
    "byte-gleich" — dieselbe Formulierung wie bei W5.
    """
    _code, report = _run_check("claude", [_ok(_GPT, "VERDIKT GO\n"),
                                          _ok(_GLM, "VERDIKT GO\n")])
    assert report["wechsel_historie"] == []


def test_w7_slot_zwei_ist_kein_gueltiger_slot():
    """AUDIT-BLOCKER W7-R4: der Pruefer-Vertrag kennt nur 0 und 1."""
    for schlecht in (2, 47):
        try:
            gc._parse_wechsel_vermerke([_vermerk_json(slot=schlecht)])
        except ValueError as exc:
            assert "0 oder 1" in str(exc), exc
        else:
            raise AssertionError("erwartet ValueError fuer slot=%r" % schlecht)


# --------------------------------------------------------------------------- #
# W-LANGSTACK-AUSWERT-1 — B1 (welle_id-Auto aus Claim) + B2 (agy-Rollen-Label).
# --------------------------------------------------------------------------- #

def test_b2_agy_traegt_pruefer_rolle_als_trace_label():
    """B2 (Hans E2): der agy-Pruefweg reicht die Rolle als reines Trace-Label
    mit. Ohne diese Zeile erreicht der Fix die agy-Laeufe NIE — sie laufen ueber
    run_adapter (Gegencheck-Befund Runde 1). Der cli_adapter nimmt sie fuer agy
    als Merkmal (langsmith.metadata.rolle), nicht als Start-Schalter."""
    argv = _argv_eines_laufs("agy")
    assert "--rolle" in argv, argv
    assert argv[argv.index("--rolle") + 1] == gc.PRUEFER_ROLLE, argv


def test_b2_opencode_traegt_rolle_weiter_claude_nicht():
    """Gegenprobe zu B2: opencode behaelt den Rollen-Start-Schalter, claude
    bleibt fail-closed ohne Rolle (nur agy kam als Trace-Label dazu)."""
    argv_oc = _argv_eines_laufs("opencode")
    assert argv_oc[argv_oc.index("--rolle") + 1] == gc.PRUEFER_ROLLE, argv_oc
    argv_cl = _argv_eines_laufs("claude")
    assert "--rolle" not in argv_cl, argv_cl


def _b1_main_faengt_args(welle_fn, argv_extra=()):
    """gc.main() fahren, cmd_check durch einen Fang ersetzen — liefert die args,
    die main() nach der F2a/B1-Ableitung an cmd_check gibt."""
    caught = {}
    orig_check = gc.cmd_check
    orig_set = gc._auto_set_id
    orig_welle = gc._auto_welle_id
    gc.cmd_check = lambda args: caught.setdefault("args", args) or 0
    gc._auto_set_id = lambda: "ticket-9001"
    gc._auto_welle_id = welle_fn
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Bitte pruefen.\n")
    tf.close()
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            # #5342: die drei Audit-Pflichtangaben (Bau-Modell, Ticket,
            # Plan-Papier) prueft `main()` jetzt vor `cmd_check`; der Test gilt
            # der Kennungs-Ableitung, darum alle drei beilegen.
            gc.main(["--native", "claude", "--prompt-file", tf.name,
                     "--pruef-art", "audit", "--bau-modell", _SONNET,
                     "--audit-ticket", "5342", "--audit-plan-doc", tf.name,
                     *argv_extra])
        return caught["args"]
    finally:
        gc.cmd_check = orig_check
        gc._auto_set_id = orig_set
        gc._auto_welle_id = orig_welle
        os.unlink(tf.name)


def test_b1_main_leitet_welle_aus_ticket_ordner_ab():
    args = _b1_main_faengt_args(lambda: "ticket-1001")
    assert args.set_id == "ticket-9001", args
    assert args.welle_id == "ticket-1001", args


def test_b1_main_expliziter_wert_gewinnt():
    def _darf_nicht(*_a, **_k):
        raise AssertionError("bei explizitem --welle-id nicht ableiten")
    args = _b1_main_faengt_args(_darf_nicht, ["--welle-id", "W-MANUAL"])
    assert args.welle_id == "W-MANUAL", args


def test_b1_kein_ticket_ordner_bleibt_unbekannt_kein_raten():
    """Ausserhalb eines Ticket-Ordners gibt es keine Kennung -> None."""
    args = _b1_main_faengt_args(lambda: None)
    assert args.welle_id is None, args


def test_audit_pflichtangaben_vor_dem_vorlauf(tmp_path, monkeypatch, capsys):
    """#5342: fehlen Bau-Modell, Ticket oder Plan-Papier, bricht ein Audit-Aufruf
    in `main()` ab, BEVOR `cmd_check` (Vorlauf, Pruefer-Wahl) laeuft.
    Hinweis Runde 1 #5342: geprueft werden Exit und der genannte fehlende
    Schalter, keine feste Meldungsformulierung."""
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefe den Bau.\n", encoding="utf-8")
    gerufen = []
    monkeypatch.setattr(gc, "cmd_check", lambda args: gerufen.append(args) or 0)
    basis = ["--native", "claude", "--prompt-file", str(prompt),
             "--pruef-art", "audit"]

    # (1) Bau-Modell fehlt
    werte = ["--audit-ticket", "5342", "--audit-plan-doc", str(prompt)]
    with contextlib.redirect_stderr(io.StringIO()) as err:
        assert gc.main(basis + werte) == gc.EX_RUN_ERROR
    text = err.getvalue()
    assert "--bau-modell" in text, text
    assert gerufen == []

    # (2) Ticket fehlt (keine ableitbare Kennung in dieser Umgebung)
    monkeypatch.setattr(gc, "_auto_welle_id", lambda: None)
    monkeypatch.setattr(gc, "_auto_set_id", lambda: None)
    werte = ["--bau-modell", _SONNET, "--audit-plan-doc", str(prompt)]
    with contextlib.redirect_stderr(io.StringIO()) as err:
        assert gc.main(basis + werte) == gc.EX_RUN_ERROR
    text = err.getvalue()
    assert "--audit-ticket" in text, text
    assert gerufen == []

    # (3) Plan-Papier fehlt.
    werte = ["--bau-modell", _SONNET, "--audit-ticket", "5342"]
    with contextlib.redirect_stderr(io.StringIO()) as err:
        assert gc.main(basis + werte) == gc.EX_RUN_ERROR
    text = err.getvalue()
    assert "--audit-plan-doc" in text or "--ketten-papier" in text, text
    assert gerufen == []

    # (4) Gegenprobe: alle drei da (--audit-plan-doc und --ketten-papier) -> cmd_check.
    for papier in ("--audit-plan-doc", "--ketten-papier"):
        werte = ["--bau-modell", _SONNET, "--audit-ticket", "5342",
                 papier, str(prompt)]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            assert gc.main(basis + werte) == 0
        assert err.getvalue() == ""
    assert len(gerufen) == 2 and all(a.audit_ticket == "5342" for a in gerufen)


def test_b1_auto_welle_id_aus_ticket_ordner_ohne_sperrtafel(monkeypatch):
    """W-ABBAU-3 E5: Quelle ist `set_schalter.ticket_kennung_aus_cwd`, die
    Sperrtafel wird nicht mehr gelesen (die Wache auf
    die fruehere Sperrtafel-Funktion `welle_id_from_claim` entfiel mit W-ABBAU-4D, #1004)."""
    import set_schalter

    monkeypatch.setattr(gc.os, "getcwd", lambda: set_schalter.TICKET_DACH + "1001")
    assert gc._auto_welle_id() == "ticket-1001"
    monkeypatch.setattr(gc.os, "getcwd", lambda: PROBE_LAUFWERK + "/01_Agent_andere")
    assert gc._auto_welle_id() is None


# =========================================================================== #
# W-LANGSTACK-E2-URTEIL (bounded Fix) — Ernte-Wache beim Format-Fallback
#
# Feuert der Format-Datei-Fallback in _format_datei_anlegen (open(..,"x")
# scheitert), liefen die Pruefer auf dem ROH-Prompt statt der formatierten
# Fassung. Der Ernte-Haken darf dann KEINEN Testfall aus diesem Lauf ablegen
# (sonst prompt_text != geprueckter Text). Gegenprobe: normaler Lauf erntet mit
# prompt_mit_format.
# =========================================================================== #

def _ernte_lauf(gettempdir_kaputt, pruef_art=None, gesehen=None):
    """cmd_check mit gemocktem Adapter (GO) + gemockter Ernte.

    Gibt (ernte_kwargs_liste, stderr_text). gettempdir_kaputt=True erzwingt den
    Format-Datei-Fallback: open(..,"x") in _format_datei_anlegen scheitert an
    einem nicht existenten Temp-Verzeichnis (FileNotFoundError -> OSError).
    """
    import langstack_ernte_urteil as eu
    orig_adapter = gc.run_adapter
    orig_ernte = eu.ernte_von_gegencheck
    orig_gettemp = gc.tempfile.gettempdir
    aufrufe = []

    def fake_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                     pid_melder=None, **kwargs):
        if gesehen is not None:
            gesehen.append((kwargs.get("pruef_platz"), Path(prompt_file),
                            Path(prompt_file).read_text(encoding="utf-8")))
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": ""}

    def fake_ernte(*a, **k):
        aufrufe.append(k)

    # Prompt-Datei VOR dem gettempdir-Patch anlegen (NamedTemporaryFile nutzt es).
    tf = tempfile.NamedTemporaryFile(
        "w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write("Bitte diesen Diff pruefen.\n")
    tf.close()
    err = io.StringIO()
    try:
        gc.run_adapter = fake_adapter
        eu.ernte_von_gegencheck = fake_ernte
        if gettempdir_kaputt:
            fehlt = Path(tempfile.gettempdir()) / ("gc_kein_dir_%s" % uuid.uuid4().hex)
            gc.tempfile.gettempdir = lambda: str(fehlt)
        args = types.SimpleNamespace(
            native="claude", prompt_file=tf.name, effort=None, timeout=5,
            pruef_art=pruef_art)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            gc.cmd_check(args)
        return aufrufe, err.getvalue()
    finally:
        gc.run_adapter = orig_adapter
        eu.ernte_von_gegencheck = orig_ernte
        gc.tempfile.gettempdir = orig_gettemp
        os.unlink(tf.name)


def test_ernte_uebersprungen_bei_format_fallback():
    """Format-Fallback -> KEIN ernte_von_gegencheck-Aufruf, sichtbare stderr-Zeile."""
    aufrufe, err = _ernte_lauf(gettempdir_kaputt=True)
    assert aufrufe == [], aufrufe
    assert "Papier-Fassung" in err and "kein Originalfallback" in err, err


def test_ernte_normal_erntet_mit_formatiertem_prompt():
    """Gegenprobe: Format-Datei ok -> genau ein Ernte-Aufruf mit prompt_mit_format."""
    aufrufe, _err = _ernte_lauf(gettempdir_kaputt=False)
    assert len(aufrufe) == 1, aufrufe
    prompt = aufrufe[0]["prompt_text"]
    from cli_adapter import PI_HELFER_STARTSATZ
    assert prompt.startswith(PI_HELFER_STARTSATZ + "\n\n" + gc.PROMPT_ROLLEN_BLOCK), prompt[:80]
    assert "Bitte diesen Diff pruefen." not in prompt, prompt
    assert "Bezeichnete festgehaltene Papierfassungen" in prompt


@pytest.mark.parametrize("pruef_art", [
    art for art in gc.PRUEF_ART_VERHALTEN
    if art not in gc.BEGRENZTES_LESEN_PRUEF_ARTEN
])
def test_ernte_auftrag_entspricht_adapter_stdin(monkeypatch, pruef_art):
    """Echter cmd_check-Auftragsweg: Ernte entspricht Adapter-Normalisierung."""
    import cli_adapter as ca
    gesehen = []
    normalisiert = []
    echt = gc.auftrag_mit_startsatz

    def merken(text, art):
        auftrag = echt(text, art)
        normalisiert.append((text, auftrag))
        return auftrag

    monkeypatch.setattr(gc, "auftrag_mit_startsatz", merken)
    ernte, _err = _ernte_lauf(False, pruef_art, gesehen)
    assert gesehen and len(ernte) == 1
    assert normalisiert
    for _platz, _pfad, text in gesehen:
        assert ca.auftrag_mit_startsatz(text, pruef_art) == ernte[0]["prompt_text"] == text
        assert text.startswith(ca.PI_HELFER_STARTSATZ) == (
            pruef_art not in ca.BEGRENZTES_LESEN_PRUEF_ARTEN)
    for original, auftrag in normalisiert:
        assert auftrag == ca.auftrag_mit_startsatz(original, pruef_art)


def test_ernte_haken_reicht_papier_text_und_stand_verzeichnis_durch():
    """W1e: der Haken uebergibt den Papier-Text (vor dem Aufraeumen gesichert)."""
    aufrufe, _err = _ernte_lauf(gettempdir_kaputt=False)
    papier = aufrufe[0]["papier"]
    assert len(papier) == 1 and papier[0]["text"].strip() == "Bitte diesen Diff pruefen."
    assert len(papier[0]["sha256"]) == 64
    assert aufrufe[0]["stand"]["stand"] in ("sauber", "unsauber", "unbekannt")
    assert "stand_verzeichnis" not in aufrufe[0]


def test_ernte_haken_papier_text_scheitert_traegt_fehler_eintrag(monkeypatch):
    """Audit-Runde 2: scheitert _papier_fuer_ernte, geht ein Fehler-Eintrag
    (text None + text_fehler) an die Ernte -- nie papier=None."""
    def kaputt(fassungen):
        raise OSError("platte voll")
    monkeypatch.setattr(gc, "_papier_fuer_ernte", kaputt)
    aufrufe, err = _ernte_lauf(gettempdir_kaputt=False)
    papier = aufrufe[0]["papier"]
    assert papier and papier[0]["text"] is None
    assert "platte voll" in papier[0]["text_fehler"]
    assert "Papier-Text nicht gesichert" in err


def test_plan_alle_slots_und_format_rueckfall_mit_pflichtfragen():
    for rueckfall in (False, True):
        gesehen = []
        ernte, err = _ernte_lauf(rueckfall, "plan", gesehen)
        assert len(gesehen) == 2
        assert {platz for platz, _pfad, _text in gesehen} == {"0", "1"}
        assert len(ernte) == 1
        for _platz, pfad, text in gesehen:
            assert gc.PROMPT_PLAN_PFLICHTFRAGEN in text
            _erwarte_drei_planfragen_mit_ausschluss(text)
            assert text == ernte[0]["prompt_text"]
            assert not pfad.exists(), "Lauf-Datei blieb nach Rueckfall liegen"
        assert ("Plan-Format-Rueckfall" in err) == rueckfall


def test_beispiel_art_verhalten_und_rollen_guard():
    assert set(gc.PRUEF_ART_VERHALTEN) == set(gc.TRACE_PRUEF_ARTEN)
    assert set(gc.LAUF_ROLLE_JE_PRUEF_ART) == set(gc.TRACE_PRUEF_ARTEN)
    assert gc.pruef_verhalten("beispiel") == {
        "freigabe": "pruefung", "blind": False, "rohtext_ungekuerzt": False,
        "begrenztes_lesen": False, "lese_menge": None}
    assert gc.LAUF_ROLLE_JE_PRUEF_ART["beispiel"] == "pruefer-beispiel"
    assert "pruefer-beispiel" in gc.TRACE_LAUF_ROLLEN


def test_beispiel_vorlagen_bloecke():
    davor, danach = gc._vorlagen_bloecke("beispiel")
    assert davor == gc.PROMPT_ROLLEN_BLOCK
    assert danach == gc.PROMPT_BEISPIEL_PFLICHTFRAGEN + gc.PROMPT_FORMAT_BLOCK
    assert gc.PROMPT_PLAN_PFLICHTFRAGEN not in danach
    assert "Suchen im Repo ist erlaubt" in danach
    assert "Prüf-Auftrag, nicht Prüfstoff" in danach


def test_beispiel_adapter_etikett_bleibt_getrennt_von_startrolle(monkeypatch, tmp_path):
    gesehen = []

    def fake_warte(argv, puls_datei=None, **kwargs):
        gesehen.append(argv)
        return 0, json.dumps({"raw_output": "VERDIKT: GO",
                              "meta": {"returncode": 0, "run_status": "ok"}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", fake_warte)
    gc.run_adapter("opencode", _GPT, tmp_path / "prompt.md", 0,
                   pruef_art="beispiel")
    assert len(gesehen) == 1
    assert _argv_wert(gesehen[0], "--lauf-rolle") == "pruefer-beispiel"
    assert _argv_wert(gesehen[0], "--rolle") == "ks-pruefer"
    assert _argv_wert(gesehen[0], "--pruef-art") == "beispiel"


@pytest.mark.parametrize("art", ["beispiel", "plan", "audit"])
def test_beispiel_pflichtfragen_im_gesendeten_prompt_nur_bei_beispiel(art):
    gesehen = []
    _ernte_lauf(False, art, gesehen)
    assert len(gesehen) == 2
    fragen = (
        'Frage 1: „Kann ein Code, der den Beispiel-Satz richtig umsetzt, diesen Test grün machen? Nenne bei Nein die Test-Zeile, die das verhindert, und warum — z. B. Attrappe liefert A, Erwartung verlangt B, vertragsgetreuer Code liefert B nur bei C."',
        'Frage 2: „Prüft er wirklich das, was der Beispiel-Satz sagt?" (oder etwas Schwächeres/Anderes?)',
    )
    for _platz, _pfad, text in gesehen:
        for frage in fragen:
            assert (frage in text) == (art == "beispiel")


def test_beispiel_ausfall_nach_wiederholung_kein_einwand():
    # Die einmalige Wiederholung und der Vermerk gehoeren dem Router.
    # Beide echten cmd_check-Laeufe liefern ihm Einzel-Urteile, kein Auto-GO.
    for _versuch in range(2):
        code, report = _run_check(
            "claude", [_ok(_GPT, "Keine auswertbare Antwort"),
                       _ok(_GLM, "VERDIKT: GO")], pruef_art="beispiel")
        assert code == gc.EX_UNPARSED
        assert {f["model"]: f["verdict"] for f in report["findings"]} == {
            _GPT: None, _GLM: "GO"}
        assert all(not f["einwaende"] for f in report["findings"])
        assert all(f["verdict"] != "NO-GO" for f in report["findings"])
        n = sum(f["verdict"] in ("GO", "NO-GO") for f in report["findings"])
        assert f"geprüft von {n} von 2" == "geprüft von 1 von 2"


def test_beispiel_begruendetes_einzel_no_go_bindet_neben_go():
    einwand = "EINWAND: tests/beispiel.py:56 — Attrappe liefert OPEN, Erwartung verlangt merged."
    code, report = _run_check(
        "claude", [_ok(_GPT, einwand + "\nVERDIKT: NO-GO"),
                   _ok(_GLM, "VERDIKT: GO")], pruef_art="beispiel")
    assert code == gc.EX_NO_GO
    befunde = {f["model"]: f for f in report["findings"]}
    assert befunde[_GPT]["verdict"] == "NO-GO"
    assert befunde[_GLM]["verdict"] == "GO"
    assert befunde[_GPT]["einwaende"] == [einwand]


def test_andere_arten_slots_ohne_plan_pflichtfragen():
    for art in ("audit", "kontra", "smoke"):
        for rueckfall in (False, True):
            gesehen = []
            ernte, err = _ernte_lauf(rueckfall, art, gesehen)
            # Aktueller Bestand: kein Originalfallback, auch nicht fuer andere Arten.
            assert len(gesehen) == (0 if rueckfall else 2)
            if rueckfall:
                assert not ernte and "kein Originalfallback" in err
            for _platz, _pfad, text in gesehen:
                assert gc.PROMPT_PLAN_PFLICHTFRAGEN not in text
                _erwarte_keine_planfragen(text)


def test_plan_alle_slots_und_format_rueckfall_mit_pflichtfrage_fremdloesung():
    """Beispiel 6: Frage 3 erreicht jeden Pruefer-Platz und den Rueckfall."""
    for rueckfall in (False, True):
        gesehen = []
        ernte, _err = _ernte_lauf(rueckfall, "plan", gesehen)
        assert len(gesehen) == 2
        assert {platz for platz, _pfad, _text in gesehen} == {"0", "1"}
        assert len(ernte) == 1
        for _platz, _pfad, text in gesehen:
            assert _FVE_MARKER in text
            _erwarte_drei_planfragen_mit_ausschluss(text)
            assert "Beantworte alle vier Fragen ausdruecklich:" in text


def test_andere_arten_slots_ohne_pflichtfrage_fremdloesung():
    """Beispiel 6: andere Pruef-Arten erreichen die Pruefer ohne Frage 3.

    `treue` bewusst nicht im Tupel: der Treue-Lauf braucht zwei Papier-
    Fassungen (gegencheck.py cmd_check: sonst EX_RUN_ERROR vor jedem Slot),
    `_ernte_lauf` liefert keine Papier-Quellen, der Slot-Pfad ist dort also
    nicht erreichbar.
    """
    for art in ("audit", "kontra", "smoke"):
        for rueckfall in (False, True):
            gesehen = []
            _ernte_lauf(rueckfall, art, gesehen)
            for _platz, _pfad, text in gesehen:
                assert _FVE_MARKER not in text
                _erwarte_keine_planfragen(text)


def _w6_plan_lauf(monkeypatch, tmp_path, ausfall=False, roh_bytes=None, rueckfall=False):
    """Echter cmd_check, nur Adapter/Ernte/Auswahl isoliert; kein Netz."""
    import langstack_ernte_urteil as eu
    args = _treue_args(tmp_path, pruef_art="plan")
    if roh_bytes is not None:
        Path(args.prompt_file).write_bytes(roh_bytes)
    _treue_naehte(monkeypatch)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **k: (
        [("opencode", _GPT), ("opencode", _DSF)], "test-w6",
        [{"cli": "opencode", "model": _ZEN_GLM, "familie": gc.familie(_ZEN_GLM),
          "konto": gc.konto(_ZEN_GLM, cli="opencode")}]))
    gesehen, ernte = [], []

    def adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        gesehen.append((kw["pruef_platz"], kw["pruef_versuch"],
                        Path(prompt_file), Path(prompt_file).read_text(encoding="utf-8")))
        result = dict(_ok(model, "VERDIKT: GO\n"), cli=cli)
        if ausfall and model == _GPT:
            result.update(adapter_exit=1, returncode=1, raw_output="",
                          abbruch_grund="kontingent_erschoepft")
        return result

    monkeypatch.setattr(gc, "run_adapter", adapter)
    monkeypatch.setattr(eu, "ernte_von_gegencheck", lambda *a, **kw: ernte.append(kw))
    if rueckfall:
        monkeypatch.setattr(gc.tempfile, "gettempdir", lambda: str(tmp_path / "fehlt"))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gc.cmd_check(args)
    return code, gesehen, ernte, err.getvalue(), out.getvalue()


def test_plan_ersatz_slot_hat_identischen_auftrag(monkeypatch, tmp_path):
    for rueckfall in (False, True):
        with monkeypatch.context() as mp:
            code, gesehen, ernte, err, out = _w6_plan_lauf(
                mp, tmp_path, ausfall=True, rueckfall=rueckfall)
        assert code == gc.EX_GO
        assert len(gesehen) == 3
        assert {(p, v) for p, v, _f, _t in gesehen} == {("0", "0"), ("1", "0"), ("0", "1")}
        assert len(json.loads(out)["wechsel_historie"]) == 1
        assert len(ernte) == 1
        assert ("Plan-Format-Rueckfall" in err) == rueckfall
        for _platz, _versuch, pfad, text in gesehen:
            assert gc.PROMPT_PLAN_PFLICHTFRAGEN in text
            assert text == ernte[0]["prompt_text"]
            assert not pfad.exists()


def test_plan_halbfertige_erste_datei_vor_erfolgreichem_rueckfall_entfernt(monkeypatch, tmp_path):
    montage, echtes_open = gc.prompt_mit_format, open
    dateien = []
    aufrufe = []

    def merken(pfad, *a, **kw):
        if Path(pfad).name.startswith("gegencheck_prompt_"):
            dateien.append(Path(pfad))
        return echtes_open(pfad, *a, **kw)

    def einmal_kaputt(text, pruef_art=None):
        aufrufe.append(pruef_art)
        if len(aufrufe) == 1:
            raise OSError("erste Montage kaputt (Test)")
        assert not dateien[0].exists(), "erste eigene Datei vor Probe 2 bereinigen"
        return montage(text, pruef_art)

    monkeypatch.setattr(gc, "open", merken, raising=False)
    monkeypatch.setattr(gc, "prompt_mit_format", einmal_kaputt)
    code, gesehen, ernte, err, _out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_GO and len(gesehen) == 2 and len(ernte) == 1
    assert aufrufe == ["plan", "plan"] and len(dateien) == 2
    assert "Plan-Format-Rueckfall" in err and all(not p.exists() for p in dateien)


def test_plan_beide_schreiborte_kaputt_keine_adapter_oder_ernte(monkeypatch, tmp_path):
    echtes_open = open
    versuche = []

    def kaputt(pfad, *a, **kw):
        if Path(pfad).name.startswith("gegencheck_prompt_"):
            versuche.append(Path(pfad))
            raise OSError("beide Schreiborte kaputt (Test)")
        return echtes_open(pfad, *a, **kw)

    monkeypatch.setattr(gc, "open", kaputt, raising=False)
    code, gesehen, ernte, err, out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_RUN_ERROR and gesehen == ernte == [] and not out
    assert len(versuche) == 2 and versuche[1].parent == tmp_path
    assert "Plan-Pflichtfragen konnten nicht zugestellt" in err
    assert not list(tmp_path.glob("gegencheck_prompt_*"))


def test_plan_offene_format_datei_keine_zweite_datei_lauf_fehler(monkeypatch, tmp_path):
    """format_datei ist NICHT None: gescheiterte Bereinigung verbietet Probe 2."""
    echte_montage, echtes_unlink, echtes_open = gc.prompt_mit_format, Path.unlink, open
    dateien, loeschungen = [], []

    def montage(text, pruef_art=None):
        if pruef_art == "plan":
            raise OSError("Schreiben kaputt (Test)")
        return echte_montage(text, pruef_art)

    def merken(pfad, *a, **kw):
        if Path(pfad).name.startswith("gegencheck_prompt_"):
            dateien.append(Path(pfad))
        return echtes_open(pfad, *a, **kw)

    def unlink(pfad, *a, **kw):
        if pfad in dateien:
            loeschungen.append(pfad)
            if len(loeschungen) == 1:
                raise OSError("erste Bereinigung kaputt (Test)")
        return echtes_unlink(pfad, *a, **kw)

    monkeypatch.setattr(gc, "prompt_mit_format", montage)
    monkeypatch.setattr(gc, "open", merken, raising=False)
    monkeypatch.setattr(Path, "unlink", unlink)
    code, gesehen, ernte, err, _out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_RUN_ERROR and gesehen == ernte == []
    assert len(dateien) == 1 and len(loeschungen) == 2
    assert "Plan-Format-Rueckfall" not in err
    assert "Plan-Pflichtfragen" in err
    assert not dateien[0].exists(), "aeusseres finally muss die Spur behalten"


def test_plan_format_datei_none_zweite_probe_scheitert_laut(monkeypatch, tmp_path):
    """format_datei is None nach erfolgreicher Bereinigung; genau Probe 2, dann Fehler."""
    dateien = []
    echtes_open = open

    def merken(pfad, *a, **kw):
        if Path(pfad).name.startswith("gegencheck_prompt_"):
            dateien.append(Path(pfad))
        return echtes_open(pfad, *a, **kw)

    def kaputt(text, pruef_art=None):
        raise OSError("Montage kaputt (Test)")

    monkeypatch.setattr(gc, "open", merken, raising=False)
    monkeypatch.setattr(gc, "prompt_mit_format", kaputt)
    code, gesehen, ernte, err, _out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_RUN_ERROR and gesehen == ernte == []
    assert len(dateien) == 2 and all(not p.exists() for p in dateien)
    assert "Plan-Format-Rueckfall" in err and "Plan-Pflichtfragen" in err


def test_plan_ersatz_slot_zustellfehler_ex_run_error(monkeypatch, tmp_path):
    echte_kette = gc._ersatz_kette
    echte_pruefung = gc._papier_fassungen_pruefen
    for fehler in (OSError, ValueError):
        with monkeypatch.context() as mp:
            def kette(*a, **kw):
                def kaputt(_fassungen):
                    raise fehler("Ersatz-Zustellung kaputt (Test)")
                # Erst ab dem Ersatz-Aufruf; Start-Paar ist wirklich gelaufen.
                mp.setattr(gc, "_papier_fassungen_pruefen", kaputt)
                return echte_kette(*a, **kw)

            mp.setattr(gc, "_ersatz_kette", kette)
            code, gesehen, ernte, err, out = _w6_plan_lauf(mp, tmp_path, ausfall=True)
            assert code == gc.EX_RUN_ERROR and len(gesehen) == 2
            assert not ernte and not out
            assert "Ersatz-Zustellung kaputt" in err and "Traceback" not in err
            assert all(not pfad.exists() for _p, _v, pfad, _t in gesehen)
        assert gc._papier_fassungen_pruefen is echte_pruefung


def test_plan_ungueltiges_utf8_keine_adapter_oder_ernte(monkeypatch, tmp_path):
    code, gesehen, ernte, err, _out = _w6_plan_lauf(
        monkeypatch, tmp_path, roh_bytes=b"Pruefe \xff\xfe\n")
    assert code == gc.EX_RUN_ERROR and gesehen == ernte == []
    assert "Papier-Fassung" in err
    assert not list(tmp_path.glob("gegencheck_prompt_*"))


def test_plan_fremde_dateien_an_beiden_schreiborten_bleiben(monkeypatch, tmp_path):
    normal = tmp_path / "normal"
    normal.mkdir()
    name = "gegencheck_prompt_%d_987654.md" % os.getpid()
    fremde = [normal / name, tmp_path / name]
    for p in fremde:
        p.write_text("fremder Inhalt", encoding="utf-8")
    monkeypatch.setattr(gc.tempfile, "gettempdir", lambda: str(normal))
    monkeypatch.setattr(gc, "_lauf_prompt_name", lambda: name)
    code, gesehen, ernte, err, _out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_RUN_ERROR and gesehen == ernte == []
    assert "Plan-Pflichtfragen" in err
    assert all(p.read_text(encoding="utf-8") == "fremder Inhalt" for p in fremde)


def test_t4209_a1_alter_pid_zaehler_name_blockiert_den_lauf_nicht(monkeypatch, tmp_path):
    """T4209-A1: Rest eines frueheren Prozesses (gleiche PID, gleicher Zaehler)
    im Temp-Ordner und am Rueckfall-Ort laesst den Lauf nicht scheitern."""
    normal = tmp_path / "normal"
    normal.mkdir()
    n = gc._lauf_nr
    fremde = []
    for i, ort in enumerate((normal, tmp_path)):
        p = ort / ("gegencheck_prompt_%d_%d.md" % (os.getpid(), n + 1 + i))
        p.write_text("fremder Inhalt", encoding="utf-8")
        fremde.append(p)
    monkeypatch.setattr(gc.tempfile, "gettempdir", lambda: str(normal))
    code, gesehen, ernte, err, _out = _w6_plan_lauf(monkeypatch, tmp_path)
    assert code == gc.EX_GO and gesehen and "Papier-Auftrag nicht anlegbar" not in err
    assert all(p.read_text(encoding="utf-8") == "fremder Inhalt" for p in fremde)


def test_plan_dauerhafter_bereinigungsfehler_ist_laut(monkeypatch, tmp_path):
    echtes_open = open
    dateien = []

    def merken(pfad, *a, **kw):
        if Path(pfad).name.startswith("gegencheck_prompt_"):
            dateien.append(Path(pfad))
        return echtes_open(pfad, *a, **kw)

    def unlink(pfad, *a, **kw):
        if pfad in dateien:
            raise OSError("Bereinigung gesperrt (Test)")
        return echtes_unlink(pfad, *a, **kw)

    def kaputt(text, pruef_art=None):
        raise OSError("Montage kaputt (Test)")

    echtes_unlink = Path.unlink
    try:
        with monkeypatch.context() as mp:
            mp.setattr(gc, "open", merken, raising=False)
            mp.setattr(gc, "prompt_mit_format", kaputt)
            mp.setattr(Path, "unlink", unlink)
            code, gesehen, ernte, err, _out = _w6_plan_lauf(mp, tmp_path)
        assert code == gc.EX_RUN_ERROR and gesehen == ernte == []
        assert len(dateien) == 1
        assert "bleibt liegen" in err and str(dateien[0]) in err
        assert "Plan-Format-Rueckfall" not in err
    finally:
        for pfad in dateien:
            pfad.unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 W2 (2026-09-18) — der Pruefer-Weg erbt die Daten-Sperre
# --------------------------------------------------------------------------- #
def test_pruefer_weg_erbt_die_daten_sperrliste(tmp_path):
    """`kandidaten_pruefer` zieht seine Kandidaten aus
    `model_registry.alle_kandidaten` — gesperrte IDs duerfen dort nie
    ankommen, der Pruefer-Weg erbt die Sperre ohne eigene Filterschleife.

    Der Test faehrt die ECHTE Kette (nicht nur eine Attrappe vor dem
    Verbraucher): der injizierte kandidaten_fn ruft die ECHTE
    `mr.alle_kandidaten` (Import-Zeit-Referenz, siehe `_ECHTE_ALLE_KANDIDATEN`
    oben — die Conftest stubbt das Modul-Attribut sonst suite-weit) mit
    Registry-Rohliste + Katalog-Datei — ohne Prozess, ohne Netz.
    """
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({
        "anthropic": {"models": {"claude-opus-5-5": {}}},
    }), encoding="utf-8")
    roh = "\n".join([
        "opencode/mimo-v2.5-free",
        "opencode/nemotron-3-ultra-free",
        "opencode/ling-3.0-flash-free",
        "kimi-for-coding/k3",
        "openai/gpt-6.1-sol",
    ])

    # Cache VOR dem Aufruf leeren: fruehere Tests der Datei fuellen ihn per
    # echter `pruefe_modellname`-Kette (run_adapter) mit der REAL-Liste —
    # sonst laese dieser Test den Cache statt der Fixture.
    mr.cache_leeren()

    def kandidaten_fn():
        return _ECHTE_ALLE_KANDIDATEN(
            runner=lambda: roh, katalog_pfad=str(katalog),
            melder=lambda _t: None)

    try:
        geordnet = gc.kandidaten_pruefer(
            "claude", kandidaten_fn=kandidaten_fn, melder=lambda _t: None,
            sortier_fn=lambda ks: ks,
            rotation_pfad=str(tmp_path / "gibtsnicht.json"))
        modelle = {e["model"] for e in geordnet}
        assert "opencode/mimo-v2.5-free" not in modelle, modelle
        assert "opencode/nemotron-3-ultra-free" not in modelle, modelle
        # W8: der nicht kuratierte Moonshot-Basisname faellt auch im Pruefer-
        # Normal-Topf ueber die abschliessende Familien-Positivliste heraus.
        assert "kimi-for-coding/k3" not in modelle, modelle
        # Gegenprobe (GESPERRT datengetrieben): ein NICHT gesperrtes Modell eines
        # Kontos ohne Allowlist bleibt waehlbar.
        assert "openai/gpt-6.1-sol" in modelle, modelle
        # E2 (SYS-MODELLWAHL-01) Zen-Ausschluss: der opencode/-Durchreicher steht
        # nur noch als Reserve bereit, nicht im Normal-Topf.
        assert "opencode/ling-3.0-flash-free" not in modelle, modelle
    finally:
        mr.cache_leeren()


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 E3 — Zen-Notfall-Reserve im Pruef-Pfad (waehle_pairing)
# --------------------------------------------------------------------------- #
def test_e3_zen_reserve_vervollstaendigt_pruefer_paar(tmp_path):
    """E3: der Normal-Topf liefert nur EINE fremde Familie (zwei openai); die
    Zen-Notfall-Reserve steuert eine ZWEITE (zai) bei und vervollstaendigt das
    Paar. Beleg zugleich, dass die Reserve VORHER nicht im Normal-Topf stand."""
    normal = [
        {"cli": "opencode", "model": _GPT, "hersteller": "openai", "quelle": "t"},
        {"cli": "opencode", "model": "openai/gpt-5.6-terra",
         "hersteller": "openai", "quelle": "t"},
    ]
    reserve = [
        {"cli": "opencode", "model": _GLM, "hersteller": "zai", "quelle": "reserve"},
    ]
    meldungen = []
    pairing, quelle, _r = gc.waehle_pairing(
        "claude",
        kandidaten_fn=lambda: [dict(e) for e in normal],
        reserve_fn=lambda: [dict(e) for e in reserve],
        rotation_pfad=str(tmp_path / "rot.json"),
        sortier_fn=lambda ks: ks,
        melder=meldungen.append)
    assert len(pairing) == 2, pairing
    modelle = {m for _c, m in pairing}
    assert _GLM in modelle, pairing           # Reserve vervollstaendigte das Paar
    assert "zen-reserve" in quelle, quelle
    assert any("Zen-Notfall-Reserve" in m for m in meldungen), meldungen


def test_w8_pruefer_weg_erbt_freigabefilter_auch_in_reserve(tmp_path, monkeypatch):
    """Pruefer-Durchstich: Reserve ohne `pruefung` kommt nicht zur Wahl."""
    nicht_freigegeben = "opencode/glm-5.3-flash"
    verworfen = "opencode/gpt-5.6-other"
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"opencode": {"models": {
        "glm-5.3-flash": {"family": "glm"},
        "gpt-5.6-other": {"family": "gpt"},
    }}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(katalog))
    monkeypatch.setattr(mr, "ZEN_RESERVE", {nicht_freigegeben, verworfen})
    reserve_fn = lambda: mr.zen_reserve_kandidaten(
        namen={"opencode": [nicht_freigegeben, verworfen]}, melder=lambda _t: None)
    normal = [
        {"cli": "opencode", "model": _GPT, "hersteller": "openai", "quelle": "t"},
        {"cli": "opencode", "model": "openai/gpt-5.6-terra",
         "hersteller": "openai", "quelle": "t"},
    ]
    meldungen = []
    pairing, quelle, _r = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [dict(e) for e in normal],
        reserve_fn=reserve_fn, rotation_pfad=str(tmp_path / "rot.json"),
        sortier_fn=lambda ks: ks, melder=meldungen.append)
    modelle = {m for _cli, m in pairing}
    assert nicht_freigegeben not in modelle
    assert verworfen not in modelle
    assert len(pairing) == 1 and quelle == "registry-rotation"
    assert any("Freigegebene Familien: openai" in m for m in meldungen)


def test_e3_registry_ausfall_bleibt_fail_closed_ohne_reserve(tmp_path):
    """E3-Invariante (Pruef-Pfad): toter Registry-Read -> fail-closed OHNE
    Reserve-Griff. reserve_fn wird nie aufgerufen; quelle=ausfall-registry."""
    reserve_aufrufe = []

    def reserve_fn():
        reserve_aufrufe.append(1)
        return [{"cli": "opencode", "model": _GLM, "hersteller": "zai", "quelle": "r"}]

    pairing, quelle, _r = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [], reserve_fn=reserve_fn,
        rotation_pfad=str(tmp_path / "rot.json"), melder=lambda _t: None)
    assert pairing == []
    assert quelle == "ausfall-registry", quelle
    assert reserve_aufrufe == [], "Reserve darf bei totem Read NIE gegriffen werden"


def test_e3_reserve_nur_eine_familie_bleibt_fail_closed(tmp_path):
    """E3: spannt die Reserve KEINE zweite fremde Familie auf (hier: nur eine
    weitere openai), bleibt es fail-closed — die Reserve ueberstimmt die
    Fremdheits-Sperre nicht."""
    normal = [{"cli": "opencode", "model": _GPT,
               "hersteller": "openai", "quelle": "t"}]
    reserve = [{"cli": "opencode", "model": "openai/gpt-5.6-terra",
                "hersteller": "openai", "quelle": "r"}]
    meldungen = []
    pairing, quelle, _r = gc.waehle_pairing(
        "claude",
        kandidaten_fn=lambda: [dict(e) for e in normal],
        reserve_fn=lambda: [dict(e) for e in reserve],
        rotation_pfad=str(tmp_path / "rot.json"),
        sortier_fn=lambda ks: ks,
        melder=meldungen.append)
    assert len(pairing) < 2, pairing
    assert "zen-reserve" not in quelle, quelle
    assert any("Zen-Notfall-Reserve schloss die Luecke nicht" in m
               for m in meldungen), meldungen


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 E4 — praeziser Familien-Drift-Melder (gegencheck-Wrapper)
# --------------------------------------------------------------------------- #
def test_e4_familien_drift_melder_nennt_fehlenden_string(tmp_path):
    """E4-Melder: nennt den fehlenden Katalog-family-String als Heilungs-Adresse
    (nicht nur 'N unbelegt'); native claude + Stealth werden NICHT gemeldet."""
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({
        "opencode-go": {"models": {"mystery-x": {"family": "voellig-neu"}}},
        "opencode": {"models": {}},
        "anthropic": {"models": {"claude-opus-5": {}}},
    }), encoding="utf-8")
    namen = {"opencode": ["opencode-go/mystery-x", "claude-opus-5",
                          "opencode/big-pickle"]}
    meldungen = []
    drift = gc.familien_drift_melder(namen=namen, katalog_pfad=str(pfad),
                                     melder=meldungen.append)
    assert drift == {"voellig-neu": ["opencode-go/mystery-x"]}, drift
    assert any("voellig-neu" in m and "KATALOG_FAMILY_HERSTELLER" in m
               for m in meldungen), meldungen


def test_e4_familien_drift_melder_still_wenn_clean(tmp_path):
    """Kein Drift (uebersetzte family) -> keine Meldung, leeres dict."""
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({
        "opencode-go": {"models": {"glm-neu": {"family": "glm"}}},
        "anthropic": {"models": {}},
    }), encoding="utf-8")
    meldungen = []
    drift = gc.familien_drift_melder(
        namen={"opencode": ["opencode-go/glm-neu"]},
        katalog_pfad=str(pfad), melder=meldungen.append)
    assert drift == {}
    assert meldungen == []


def test_e4_cmd_check_loest_drift_melder_im_produktiven_pfad(tmp_path):
    """Befund B (Audit 2026-09-21): der E4-Familien-Drift-Melder laeuft im
    PRODUKTIVEN Pfad (cmd_check), nicht nur im Direktaufruf. Ohne diesen Einbau war
    das Feature tot (einzige Aufrufer standen in Tests). Belegt hier ueber eine
    injizierte Drift-Lage, dass die LAUTE E4-HINWEIS-Zeile beim cmd_check-Lauf
    tatsaechlich auf stderr erscheint — genau einmal, am Lauf-Eingang."""
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe irgendwas.", encoding="utf-8")
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({
        "opencode-go": {"models": {"mystery-x": {"family": "voellig-neu"}}},
        "opencode": {"models": {}},
        "anthropic": {"models": {"claude-opus-5": {}}},
    }), encoding="utf-8")
    args = types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=5,
        bau_modell=None, pruefer_override=None, effort_slot=None,
        wechsel_vermerk=None,
        # leerer Normal-Topf -> waehle_pairing faellt SOFORT NACH dem Melder
        # fail-closed aus; kein Adapter-Aufruf noetig.
        _kandidaten_fn=lambda: [], _rotation_pfad=None,
        # Test-Nahten: erzwungene Drift-Lage, deterministisch ohne Live-Registry.
        _drift_namen={"opencode": ["opencode-go/mystery-x", "claude-opus-5"]},
        _drift_katalog_pfad=str(katalog))
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(err):
        code = gc.cmd_check(args)
    text = err.getvalue()
    # Der Melder feuerte im productiven Pfad: die exakte Heilungs-Adresse steht da.
    hinweise = [z for z in text.splitlines()
                if "unuebersetzte" in z and "voellig-neu" in z]
    assert len(hinweise) == 1, text
    assert "KATALOG_FAMILY_HERSTELLER" in hinweise[0]
    # Der Lauf haelt danach fail-closed an (leerer Topf) — Melder lief davor.
    assert code == gc.EX_RUN_ERROR, code


def test_hinweis_go_bleibt_go_veto_bleibt_scharf():
    """SYS-URTEIL-HINWEIS-01 W1: ein GO darf markierte, nicht-bindende Hinweise
    tragen — ohne dass die Falsch-Gruen-Veto-Kette weich wird.

    Nagelt die Durchbluten-Garantie fest, damit ein spaeterer Refactor die
    HINWEIS-Ausnahme nicht STILL entfernt (Suite wuerde sonst gruen bleiben,
    obwohl die Lockerung weg ist) — und, wichtiger, damit die Ausnahme nicht
    in die andere Richtung leckt: ein echtes Gate/NO-GO neben einem Hinweis
    muss weiter vetoen.
    """
    # (a) einfacher Hinweis -> GO bleibt
    assert gc.extract_verdict("VERDIKT: GO\nHINWEIS: pruefe X")[0] == "GO"
    # (a2) als Stichpunkt formatierter Hinweis -> GO (Root-Fix: frueher NO-GO,
    #      weil `- HINWEIS: ...` ueber _BLOCKER_RE das GO kippte)
    assert gc.extract_verdict("VERDIKT: GO\n- HINWEIS: pruefe X")[0] == "GO"
    # (b) Hinweis benennt eine (angeblich) falsche Aussage -> GO bleibt; das
    #     Binden ist Router-Triage (WFB-PLAN-01 Regel 4), NICHT Parser-Aufgabe
    assert gc.extract_verdict(
        "VERDIKT: GO\nHINWEIS: Aussage Z ist falsch weil sie A behauptet"
    )[0] == "GO"
    # (c) echtes NO-GO mit Begruendung -> NO-GO
    assert gc.extract_verdict(
        "Analyse.\nVERDIKT: NO-GO\n1. Blocker: Test rot")[0] == "NO-GO"
    # (d1) Stichpunkt OHNE HINWEIS-Marke, echtes Gate: NO-GO -> Veto scharf
    assert gc.extract_verdict(
        "VERDIKT: GO\n- Gate: NO-GO Test rot")[0] == "NO-GO"
    # (d2) nackter Blocker-Stichpunkt -> Kippregel greift weiter -> NO-GO
    assert gc.extract_verdict(
        "VERDIKT: GO\n1. Blocker: Test rot")[0] == "NO-GO"
    # (e) GEGENPROBE (kritisch): ein Hinweis NEBEN einem echten Gate: NO-GO auf
    #     EIGENER Zeile -> NO-GO. Das echte Gate blutet NICHT durch die
    #     HINWEIS-Ausnahme; die Ausnahme gilt nur der HINWEIS-Zeile selbst.
    assert gc.extract_verdict(
        "VERDIKT: GO\nHINWEIS: achte auf X\nGate: NO-GO wirklich rot"
    )[0] == "NO-GO"
    # Die Hinweise werden fuers Router-Vorlegen mitgefuehrt (extract_hinweise),
    # veraendern das Verdikt aber nie.
    assert gc.extract_hinweise("VERDIKT: GO\nHINWEIS: pruefe X") == ["HINWEIS: pruefe X"]
    assert gc.extract_hinweise("VERDIKT: GO\n- HINWEIS: pruefe X") == ["- HINWEIS: pruefe X"]


def test_extract_hinweise_sammelt_und_respektiert_zaun():
    """extract_hinweise sammelt die HINWEIS-Zeilen und honoriert den Code-Zaun.

    Ein HINWEIS in einem sauber geschlossenen ```-Block ist Beispieltext und
    zaehlt NICHT — deckungsgleich mit der Zaun-Disziplin von extract_verdict
    (und der sichtbarkeits-bewussten HINWEIS-Ausnahme in der Blocker-Sammlung).
    """
    # sammelt mehrere Hinweise (mit und ohne Stichpunkt-Marke)
    text = "VERDIKT: GO\nHINWEIS: A\n- HINWEIS: B\nnormaler Satz\n* HINWEIS: C"
    assert gc.extract_hinweise(text) == ["HINWEIS: A", "- HINWEIS: B", "* HINWEIS: C"]
    # kein Hinweis -> leere Liste
    assert gc.extract_hinweise("VERDIKT: GO\nalles sauber") == []
    # ZITAT_ZU: HINWEIS in geschlossenem Zaun zaehlt nicht
    f = "```"
    fenced = "VERDIKT: GO\n" + f + "text\nHINWEIS: nur Beispiel\n" + f + "\n"
    assert gc.extract_hinweise(fenced) == [], "HINWEIS im geschlossenen Zaun gezaehlt"
    # Gegenprobe zum Mini-Fix (glm-Audit): ein HINWEIS im geschlossenen Zaun ist
    # AUCH in extract_verdict keine echte Ausnahme — die Blocker-Sammlung ist
    # dort sichtbarkeits-bewusst. Der Zaun-Inhalt zaehlt ohnehin nie, das GO
    # ohne echten Blocker bleibt GO.
    assert gc.extract_verdict(fenced)[0] == "GO"


# =========================================================================== #
# SYS-ZIELFADEN-01 W5 (Fassung 11) — Treue-Pruefer im Pruef-Motor:
# Freigabe `pruefung` fuer Paar UND Ersatz + Blindheit NUR fuer `treue`.
# Alles ohne Modell und ohne Netz: Karte, Zugangsliste, Zen-Reserve,
# Namenspruefung und der Adapter-Aufruf sind Naehte.
# =========================================================================== #
_SONNET = "claude-sonnet-5-6"
_TERRA = "openai/gpt-6.1-terra"
_DSF = "opencode-go/deepseek-v4.1-flash"
_ZEN_GLM = "opencode/glm-5.3-free"
_TREUE_KANDIDATEN = (("opencode", _TERRA), ("opencode", _DSF), ("claude", _SONNET),
                     ("opencode", _GPT))


def _treue_karte(ohne_pruefung=()):
    """Synthetische Karte mit gemeinsamer Freigabe fuer alle Pruef-Arten."""
    karte = {
        ("claude", _SONNET): {"freigabe": frozenset({"pruefung"})},
        ("opencode", _GPT): {"freigabe": frozenset({"pruefung"})},
        ("opencode", _TERRA): {"freigabe": frozenset({"pruefung"})},
        ("opencode", _DSF): {"freigabe": frozenset({"pruefung"})},
        ("opencode", _ZEN_GLM): {"freigabe": frozenset({"pruefung"})},
    }
    for schluessel in ohne_pruefung:
        karte[schluessel] = {"freigabe": frozenset()}
    return karte


@pytest.fixture(autouse=True)
def _treue_faehigkeit_cache_leeren():
    import cli_adapter as ca
    ca._treue_start_faehig.cache_clear()
    yield
    ca._treue_start_faehig.cache_clear()


@pytest.fixture(autouse=True)
def _beleg_dateigrenze_der_kunstkarten(monkeypatch):
    # Diese Alt-Tests pruefen Token-/Familien-/Prozessvertraege mit Kunstkarten.
    # Den neuen Datei-Zugang isolieren; die echte Beleg-Kette pruefen #3299-Tests.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))


def _treue_naehte(monkeypatch, version="1.19.0"):
    import cli_adapter as ca
    original_resolve = ca._resolve_bin
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-opencode" if cli == "opencode" else original_resolve(cli))

    def probe(popen, argv, **kw):
        assert argv == ["fixture-opencode", "--version"]
        return types.SimpleNamespace(returncode=0, stdout=version, stderr="")

    monkeypatch.setattr(ca.lastsicht, "run", probe)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    monkeypatch.setattr(mr, "familien_drift", lambda namen=None, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **k: [
        {"cli": "opencode", "model": _ZEN_GLM, "hersteller": "zai", "quelle": "reserve"}])


def _treue_args(tmp_path, pruef_art="treue", karte=None, override=None,
                kandidaten=_TREUE_KANDIDATEN, blind_tempdir=None):
    prompt = tmp_path / "treue_prompt.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    papiere = []
    if pruef_art == "treue":
        for name in ("konzept.md", "bauplan.md"):
            pfad = tmp_path / name
            pfad.write_text("Fachpapier " + name, encoding="utf-8")
            papiere.append(str(pfad))
    karte = _treue_karte() if karte is None else karte
    return types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art=pruef_art, pruefer_override=override,
        papier_datei=papiere,
        _karte_fn=lambda: karte, _drift_namen=[],
        _kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in kandidaten],
        _blind_tempdir=blind_tempdir)


def _treue_check(monkeypatch, tmp_path, ausfall=None, version="1.19.0", **kw):
    """cmd_check mit Attrappe statt run_adapter -> (exit, report, aufrufe, stderr)."""
    _treue_naehte(monkeypatch, version)
    aufrufe = []

    def fake_adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                     pid_melder=None, **kwargs):
        eintrag = dict(kwargs, cli=cli, model=model)
        ordner = kwargs.get("papier_ordner")
        if ordner is not None:
            rolle = Path(ordner) / ".opencode" / "agent" / "ks-pruefer.md"
            eintrag["rolle_text"] = rolle.read_text(encoding="utf-8")
        aufrufe.append(eintrag)
        if ausfall is not None:
            res = ausfall(cli, model)
            if res is not None:
                return res
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "| Aussage | Urteil |\n", "returncode": 0,
                "error": "", "run_status": "ok"}

    monkeypatch.setattr(gc, "run_adapter", fake_adapter)
    args = _treue_args(tmp_path, **kw)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gc.cmd_check(args)
    report = json.loads(out.getvalue()) if out.getvalue().strip() else None
    return code, report, aufrufe, err.getvalue()


def test_e6_cmd_check_rohtext_limit_akte_statistik_und_meldekanal(monkeypatch, tmp_path):
    import befunde
    import pruefer_rotation

    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    # #6053 Vertrag 4: jeder Audit waehlt jetzt seinen Aktenbaum explizit.
    # Die Sandbox muss daher ueber die oeffentliche Umlenkung mitreisen,
    # nicht nur ueber voruebergehend ersetzte Modul-Konstanten.
    monkeypatch.setenv("KS_BEFUNDE_DIR", str(tmp_path))
    haupt = tmp_path / "MEMO_Pruefer-Ausfaelle.md"
    haupt.write_text("## Die Reihe\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n"
                     "|---|---|---|---|---|\n", encoding="utf-8")
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    monkeypatch.setattr(befunde, "AUSFALL", haupt)

    def antwort(cli, model):
        if model != _TERRA:
            return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                        raw_output="VERDIKT: GO\n", run_status="ok", error="")
        text = "Go usage limit exceeded. Resets in 11hr 9min"
        kanal = 'level=ERROR error.error="' + text + '"'
        return dict(cli=cli, model=model, adapter_exit=1, returncode=1, raw_output="",
                    error="gedeutet", abbruch_grund="kontingent_erschoepft",
                    stderr_tail=kanal, abbruch_beleg=kanal,
                    strukturierter_fehler_text=text, strukturierter_fehler_art="provider")

    reports = []
    for _ in range(2):
        code, report, starts, err = _treue_check(
            monkeypatch, tmp_path, pruef_art="audit", ausfall=antwort,
            override=["0=claude:" + _SONNET, "1=opencode:" + _TERRA])
        assert code == gc.EX_GO and len(starts) == 3
        reports.append(report)
        assert report["ausfall_statistik"] == {
            "limit_ausfaelle": 1, "s5_zaehler": 0, "s5_nenner": 2, "ausfallanteil": 0}
        assert "Limit-Ausfaelle: 1" in err
        assert report["verworfene_befunde"][0]["ausfall_art"] == "Limit"
        assert "pruefer_ausfall" not in report
    assert len(reports[0]["limit_meldungen"]) == 1
    assert reports[1]["limit_meldungen"] == []
    zeilen = [z for _, _, z in befunde.ausfall_reihe()]
    # W-FIX-5 (c), Zaehlachse belegt geaendert: eine Zeile je Meldeschluessel (Konto+Fenster)
    # und Rechner statt je Ausfall — zwei Laeufe mit demselben Limit-Fenster ergeben eine
    # Zeile; das Doppel steht als Zaehler `akte_unterdrueckt` im Buch (test_wfix5_ausfall_meldung).
    assert len(zeilen) == 1
    assert all("Go usage limit exceeded" in z and "Klasse: Limit" in z
               and "Konto: openai" in z and "Fenster-Ende:" in z for z in zeilen)


def test_3297_nur_opencode_diagnose_statt_ausschluss(monkeypatch, tmp_path):
    code, report, starts, err = _treue_check(monkeypatch, tmp_path, version="1.18.2",
        kandidaten=(("opencode", _TERRA), ("opencode", _DSF)))
    # The fixture returns a table header without verdict; selection/start still run.
    assert code == gc.EX_UNPARSED and report is not None and len(starts) == 2
    assert {s["cli"] for s in starts} == {"opencode"}
    assert "opencode bleibt waehlbar" in err and "1.19.0" in err
    assert err.count("opencode bleibt waehlbar") == 1


@pytest.mark.parametrize("version", ["1.18.2", "", "1.19.6-beta"])
def test_3297_gemischt_paar_und_reserve_ohne_faehigkeitsfilter(monkeypatch, tmp_path, version):
    _treue_naehte(monkeypatch, version)
    karte = _treue_karte()
    karte[("pi", _DSF)] = {"freigabe": {"pruefung"}}
    kandidaten = list(_TREUE_KANDIDATEN) + [("pi", _DSF)]
    paar, _, reserve = gc.waehle_pairing("claude", kandidaten_fn=lambda: [
        dict(cli=c, model=m) for c, m in kandidaten], karte_fn=lambda: karte,
        rotation_pfad=str(tmp_path / "rotation.json"), cli_filter=gc.treue_faehig)
    erhalten = set(paar) | {(k["cli"], k["model"]) for k in reserve}
    assert erhalten == set(kandidaten)


def test_3297_override_unfaehig_bleibt_gesetzt(monkeypatch, tmp_path):
    code, report, starts, err = _treue_check(monkeypatch, tmp_path, version="1.18.2",
        override=["1=opencode:" + _TERRA])
    assert code == gc.EX_UNPARSED and report is not None and len(starts) == 2
    assert any(s["cli"] == "opencode" and s["model"] == _TERRA for s in starts)
    assert "bleibt gesetzt; Diagnose" in err and "1.19.0" in err


@pytest.mark.parametrize("exits,rcs,erwartet", [
    ((2, 2), (None, None), True), ((5, 5), (None, None), True),
    ((2, 0), (None, 0), False), ((1, 1), (None, None), False),
    ((2, 2), (2, 2), False),
])
@pytest.mark.parametrize("pruef_art", ["treue", "plan", "audit"])
@pytest.mark.parametrize("gesetzt", [False, True])
def test_3120_konstruktionsfehler_grenze(monkeypatch, tmp_path, exits, rcs, erwartet,
                                       pruef_art, gesetzt):
    def antwort(cli, model):
        idx = 0 if cli == "claude" else 1
        return {"cli": cli, "model": model, "adapter_exit": exits[idx],
                "returncode": rcs[idx], "raw_output": "", "error": "Startgrund " + cli}

    _, report, starts, err = _treue_check(monkeypatch, tmp_path, ausfall=antwort,
        pruef_art=pruef_art, kandidaten=(("claude", _SONNET), ("opencode", _TERRA)),
        override=["0=claude:" + _SONNET, "1=opencode:" + _TERRA] if gesetzt else None)
    assert len(starts) == 2
    assert ("konstruktionsfehler" in report) is erwartet
    assert ("KONSTRUKTIONSFEHLER" in err) is erwartet
    if erwartet:
        assert report["konstruktionsfehler"]["anzahl"] == 2
        assert all("Startgrund" in g for g in report["konstruktionsfehler"]["gruende"])
        assert "=== Gegencheck-Befund" in err
        assert "KONSTRUKTIONSFEHLER" in err.split("=== Gegencheck-Befund", 1)[1]


@pytest.mark.parametrize("claude_name", [_SONNET, "sonnet"])
def test_3120_audit_wahl_unveraendert(monkeypatch, tmp_path, claude_name):
    karte = _treue_karte()
    karte[("claude", _SONNET)]["basismodell"] = "Sonnet"
    karte[("claude", "sonnet")] = dict(freigabe=set(), basismodell="Sonnet")
    code, report, starts, err = _treue_check(monkeypatch, tmp_path, version="1.19.6",
        karte=karte, pruef_art="audit", override=["0=claude:" + claude_name, "1=opencode:" + _TERRA],
        ausfall=lambda cli, model: {"cli": cli, "model": _SONNET if cli == "claude" else model, "adapter_exit": 0,
            "returncode": 0, "raw_output": "VERDIKT GO\n", "run_status": "ok", "error": ""})
    assert code == 0 and {p["cli"] for p in starts} == {"claude", "opencode"}
    assert ("claude", _SONNET) in {(s["cli"], s["model"]) for s in starts}
    assert "Prüfer-Fähigkeit" not in err and "konstruktionsfehler" not in report


def _ausfall_modell_zugang(cli, model):
    return {"cli": cli, "model": model, "adapter_exit": 1, "raw_output": "",
            "returncode": 1, "error": "x", "strukturierter_fehler": True,
            "strukturierter_fehler_art": "provider",
            "strukturierter_fehler_text": "Your plan does not yet include access to this model"}


def test_leerlauf_rc0_zieht_ersatz_fuer_alle_pruef_arten(monkeypatch, tmp_path):
    def antwort(cli, model):
        leer = model == _SONNET
        return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                "raw_output": "" if leer else "VERDIKT: GO\n",
                "run_status": "empty" if leer else "ok", "error": ""}

    for art in ("plan", "audit", "kontra", "treue", None):
        code, report, aufrufe, _ = _treue_check(
            monkeypatch, tmp_path, pruef_art=art, ausfall=antwort,
            override=["0=claude:%s" % _SONNET, "1=opencode:%s" % _TERRA])
        assert len(aufrufe) == 3, (art, aufrufe)
        assert report["wechsel_historie"][0]["herkunft"] == "lauf"
        assert code != gc.EX_UNPARSED, (art, code)


def test_leerlauf_sperrt_kein_konto_ueber_laeufe(monkeypatch, tmp_path):
    def antwort(cli, model):
        leer = model == _SONNET
        return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                "raw_output": "" if leer else "VERDIKT: GO\n",
                "run_status": "empty" if leer else "ok", "error": ""}

    _, report, _, _ = _treue_check(
        monkeypatch, tmp_path, ausfall=antwort,
        override=["0=claude:%s" % _SONNET, "1=opencode:%s" % _TERRA])
    verworfen = report["verworfene_befunde"]
    assert len(verworfen) == 1
    assert gc.ist_anbieter_absage(verworfen[0]) == (False, "")
    import pruefer_rotation
    sperren = []
    monkeypatch.setattr(pruefer_rotation, "merke_sperre", lambda *a, **kw: sperren.append((a, kw)))
    assert gc._merke_kontingent_sperren(report["findings"], verworfen) == []
    assert sperren == []


def _ausfall_konto(cli, model):
    return {"cli": cli, "model": model, "adapter_exit": 1, "raw_output": "",
            "returncode": 1, "error": "x", "strukturierter_fehler": True,
            "strukturierter_fehler_art": "provider",
            "strukturierter_fehler_text": "usage limit has been reached"}


def test_w5_pruef_art_verhalten_an_einer_stelle():
    """Alle fuenf Arten ziehen aus `pruefung`; genau `treue` ist blind.
    Schluessel = geschlossene Adapter-Liste."""
    assert set(gc.PRUEF_ART_VERHALTEN) == set(gc.PRUEF_ARTEN)
    assert [a for a, v in gc.PRUEF_ART_VERHALTEN.items() if v["blind"]] == ["treue", "go_nachpruefung", "go_sichtung"]
    # Nachbau 1 (B1): drittes Merkmal `rohtext_ungekuerzt` — nur `treue`.
    wie_bisher = {"freigabe": "pruefung", "blind": False, "rohtext_ungekuerzt": False,
                  "begrenztes_lesen": False, "lese_menge": None}
    for art in ("plan", "audit", "kontra", "smoke"):
        assert gc.pruef_verhalten(art) == wie_bisher
    assert gc.pruef_verhalten("treue") == {"freigabe": "pruefung", "blind": True,
                                           "rohtext_ungekuerzt": True,
                                           "begrenztes_lesen": True, "lese_menge": "zwei_papiere"}
    assert gc.pruef_verhalten(None) == wie_bisher
    assert [a for a, v in gc.PRUEF_ART_VERHALTEN.items()
            if v["rohtext_ungekuerzt"]] == ["treue"]
    try:
        gc.pruef_verhalten("blind")
    except ValueError:
        pass
    else:
        raise AssertionError("unbekannte Pruef-Art wurde angenommen")


def test_treue_paar_aus_pruefung_topf_wie_jede_pruefung(monkeypatch, tmp_path):
    """Terra und DeepSeek sind zulaessig; kein fester Claude-Platz."""
    code, report, aufrufe, err = _treue_check(
        monkeypatch, tmp_path, karte=_treue_karte(ohne_pruefung=[("claude", _SONNET)]),
        kandidaten=(("opencode", _TERRA), ("opencode", _DSF), ("claude", _SONNET)))
    modelle = [a["model"] for a in aufrufe]
    assert len(aufrufe) == 2, aufrufe
    assert sorted(modelle) == sorted([_TERRA, _DSF]), modelle
    assert sorted(report["pruefer_familien"]) == ["deepseek", "openai"], report
    assert "ohne Karten-Freigabe 'pruefung'" in err, err


def test_treue_ersatz_aus_pruefung_anderer_familie(monkeypatch, tmp_path):
    """Modell-Zugangs-Ausfall: gemeinsamer Ersatzpool, kein Opus-Zweig."""
    code, report, aufrufe, _err = _treue_check(
        monkeypatch, tmp_path, override=["0=claude:%s" % _SONNET, "1=opencode:%s" % _TERRA],
        ausfall=lambda cli, m: _ausfall_modell_zugang(cli, m) if m == _SONNET else None)
    modelle = [a["model"] for a in aufrufe]
    assert sorted(modelle) == sorted([_SONNET, _TERRA, _DSF]), modelle
    wechsel = report["wechsel_historie"]
    assert [(w["ersetzt"]["model"], w["ersatz"]["model"]) for w in wechsel] == [(_SONNET, _DSF)]
    assert sorted(gc.familie(f["model"]) for f in report["findings"]) == ["deepseek", "openai"]


def test_treue_konto_ausfall_ersatz_anderes_konto_und_familie(monkeypatch, tmp_path):
    code, report, aufrufe, err = _treue_check(
        monkeypatch, tmp_path,
        override=["0=opencode:%s" % _TERRA, "1=opencode:%s" % _DSF],
        ausfall=lambda cli, m: _ausfall_konto(cli, m) if m == _DSF else None)
    modelle = [a["model"] for a in aufrufe]
    assert sorted(modelle) == sorted([_TERRA, _DSF, _SONNET]), modelle
    assert [(w["ersetzt"]["model"], w["ersatz"]["model"])
            for w in report["wechsel_historie"]] == [(_DSF, _SONNET)]
    assert sorted(gc.familie(f["model"]) for f in report["findings"]) == ["anthropic", "openai"]


def test_treue_sol_ohne_pruefung_abbruch_ohne_pruefaufruf(monkeypatch, tmp_path):
    """Nur eine Familie mit `pruefung`: lauter Abbruch ohne Pruef-Aufruf."""
    karte = _treue_karte(ohne_pruefung=[
        ("opencode", m) for m in (_GPT, _TERRA, _DSF, _ZEN_GLM)])
    for override in (None, ["0=claude:%s" % _SONNET]):
        code, report, aufrufe, err = _treue_check(
            monkeypatch, tmp_path, karte=karte,
            override=override)
        assert code == gc.EX_RUN_ERROR, (override, code)
        assert aufrufe == [], aufrufe
        assert report["keine_zweite_familie"]
        assert "Paar-/Freigabe-Sperre" in err, err


def test_w5_andere_pruef_arten_ziehen_weiter_aus_pruefung(monkeypatch, tmp_path):
    """Alle Arten ziehen dasselbe Paar; nur Treue liest blind."""
    for art in ("plan", "audit", "kontra", "smoke", "treue"):
        code, report, aufrufe, _err = _treue_check(
            monkeypatch, tmp_path, pruef_art=art,
            kandidaten=(("opencode", _TERRA), ("opencode", _DSF)))
        assert sorted(a["model"] for a in aufrufe) == sorted([_TERRA, _DSF]), (art, aufrufe)
        if art != "treue":
            assert all("blind_ordner" not in a for a in aufrufe), (art, aufrufe)
            assert "blind_arbeitsordner" not in report, (art, report)


def test_w5_assert_pairing_fremd_prueft_das_freigabe_wort():
    karte = _treue_karte()
    karte[("claude", _SONNET)]["freigabe"] = frozenset({"pruefung", "bau"})
    paar = [("claude", _SONNET), ("opencode", _GPT)]
    assert gc.assert_pairing_fremd("claude", paar, karte_fn=lambda: karte)[0] is True
    ok, grund = gc.assert_pairing_fremd("claude", paar, karte_fn=lambda: karte,
                                        freigabe="bau")
    assert ok is False and "Freigabe 'bau'" in grund, grund


def test_pruefung_freigabe_nur_in_treue_clis(tmp_path):
    """Ticket #3126 (V7): Neon/agy traegt seit Hans-Wort 2026-12-04 `pruefung` fuer
    plan/audit, aber nicht fuer Treue; geprueft wird deshalb die eigentliche Sicherheit:
    kein Treue-Verweis in der Karte ausserhalb `TREUE_CLIS` und kein Nicht-`TREUE_CLIS`-
    Modell in der Treue-Wahl."""
    import modellkarte
    import pruef_freigabe
    import cli_adapter as ca

    assert gc.TREUE_CLIS is ca.TREUE_CLIS
    karte = modellkarte.kategorie_quelle()
    assert any(cli == "agy" and "pruefung" in u["freigabe"] for (cli, _), u in karte.items())
    tabelle_a = pruef_freigabe._karte(modellkarte._REFERENZ_PFAD)
    for (cli, _model), urteil in karte.items():
        if "pruefung" in urteil["freigabe"]:
            verweise = pruef_freigabe._verweise(tabelle_a[urteil["basismodell"]].get("beleg/ableitung", ""))
            if "treue" in verweise:
                assert cli in ca.TREUE_CLIS, (
                    f"Treue-Verweis fuer {urteil['basismodell']}; CLI {cli} hat kein Treue-Leseprofil")
    roh = [{"cli": cli, "model": model}
           for (cli, model), u in karte.items() if "pruefung" in u["freigabe"]]
    gewaehlt = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh, karte_fn=lambda: karte,
        rotation_pfad=str(tmp_path / "rotation.json"), pruef_art="treue")
    assert gewaehlt and all(k["cli"] in ca.TREUE_CLIS for k in gewaehlt), gewaehlt


def test_3126_treue_wahl_schliesst_nicht_treue_cli_aus(monkeypatch, tmp_path):
    """Ein Modell mit `pruefung` auf einer CLI ausserhalb `TREUE_CLIS` wird nie als
    Treue-Pruefer gewaehlt — auch ohne Beleg-Sperre und ohne cli_filter.

    #6477: agy ist seit der Zulassung in `TREUE_CLIS`; die Aussage wird deshalb mit
    gekuerzter Liste (ohne agy) geprueft."""
    import modellkarte
    import cli_adapter as ca

    _treue_naehte(monkeypatch, "1.19.6")
    neon = ("agy", "agy/gemini-4-neon-medium")
    ohne_agy = tuple(c for c in ca.TREUE_CLIS if c != "agy")
    monkeypatch.setattr(ca, "TREUE_CLIS", ohne_agy)
    monkeypatch.setattr(gc, "TREUE_CLIS", ohne_agy)
    assert neon[0] not in ca.TREUE_CLIS
    karte = modellkarte.kategorie_quelle()
    assert "pruefung" in karte[neon]["freigabe"]

    roh = [
        {"cli": neon[0], "model": neon[1]},
        {"cli": "claude", "model": _SONNET},
        {"cli": "opencode", "model": _TERRA},
    ]
    rot = str(tmp_path / "rotation.json")

    # Echte Karte: plan/audit waehlen Neon; treue schliesst agy aus (mit und ohne cli_filter).
    for art in ("plan", "audit"):
        kand = gc.kandidaten_pruefer(
            "claude", kandidaten_fn=lambda: roh, rotation_pfad=rot, pruef_art=art)
        # Hans 2026-12-30: Pruef-Start aus Karte; Treue-Ausschluss bleibt unveraendert.
        import model_registry
        start = (neon[0], model_registry.startname(neon[1], aufgabe="pruefung"))
        assert any((k["cli"], k["model"]) == start for k in kand), (art, kand)
    for kw in ({"pruef_art": "treue"},
               {"pruef_art": "treue", "cli_filter": gc.treue_faehig}):
        kand = gc.kandidaten_pruefer(
            "claude", kandidaten_fn=lambda: roh, rotation_pfad=rot, **kw)
        assert all(k["cli"] in ca.TREUE_CLIS for k in kand), (kw, kand)

    # Strukturelle TREUE_CLIS-Grenze unabhaengig vom Belegleser (eingespeiste Karte/freigabe_fn).
    beleg_frei = lambda _basis, _art: (True, "")
    kand_ohne_filter = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh, karte_fn=lambda: karte,
        rotation_pfad=rot, pruef_art="treue", freigabe_fn=beleg_frei)
    assert all(k["cli"] in ca.TREUE_CLIS for k in kand_ohne_filter), kand_ohne_filter

    kand_mit_filter = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh, karte_fn=lambda: karte,
        rotation_pfad=rot, cli_filter=gc.treue_faehig, freigabe_fn=beleg_frei)
    assert all(k["cli"] in ca.TREUE_CLIS for k in kand_mit_filter), kand_mit_filter

    paar, _, reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: roh, karte_fn=lambda: karte,
        rotation_pfad=rot, pruef_art="treue", cli_filter=gc.treue_faehig,
        reserve_fn=lambda: [], freigabe_fn=beleg_frei)
    assert len(paar) == 2 and all(cli in ca.TREUE_CLIS for cli, _ in paar), paar
    assert all(k["cli"] in ca.TREUE_CLIS for k in reserve), reserve

    # Knappheits-Fall: nur agy + eine TREUE_CLIS-Familie -> agy fuellt den zweiten Slot nicht.
    knapp = [{"cli": neon[0], "model": neon[1]}, {"cli": "opencode", "model": _TERRA}]
    paar_knapp, _, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: knapp, karte_fn=lambda: karte,
        rotation_pfad=rot, pruef_art="treue", reserve_fn=lambda: [],
        freigabe_fn=beleg_frei)
    assert all(cli in ca.TREUE_CLIS for cli, _ in paar_knapp), paar_knapp
    assert len(paar_knapp) == 1

    # Schloss (`assert_pairing_fremd`) weist Nicht-TREUE_CLIS (z. B. per Override) ab.
    ok, grund = gc.assert_pairing_fremd(
        "claude", [neon, ("opencode", _TERRA)], karte_fn=lambda: karte,
        pruef_art="treue", freigabe_fn=beleg_frei)
    assert ok is False and "Treue-Leseprofil" in grund, (ok, grund)


def test_3120_alle_opencode_kartenmodelle_waehlbar(monkeypatch, tmp_path):
    import modellkarte
    # 1.19.7 ist ab 1.19.0 und NICHT in der belegten Liste -> startet mit Warnung.
    _treue_naehte(monkeypatch, "1.19.7")
    # Gemessene Katalog-families (Router, 2026-11-30); kein Home-/Netzzugriff.
    monkeypatch.setattr(mr, "katalog", lambda *a, **kw: {
        "opencode-go": {"models": {
            "glm-5.3-flash": {"family": "glm-flash"},
            "deepseek-v4.1-flash": {"family": "deepseek-flash"}}},
        "opencode": {"models": {
            "deepseek-v4.1-flash": {"family": "deepseek-flash"}}}})
    karte = modellkarte.kategorie_quelle()
    modelle = {model for (cli, model), urteil in karte.items()
               if cli == "opencode" and "pruefung" in urteil["freigabe"]}
    assert len(modelle) == 7
    meldungen = []
    kandidaten = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: [{"cli": "opencode", "model": m} for m in modelle],
        karte_fn=lambda: karte, rotation_pfad=str(tmp_path / "rotation.json"),
        cli_filter=gc.treue_faehig, melder=meldungen.append)
    assert {k["model"] for k in kandidaten} == modelle
    assert any("Lese-Grenze unbelegt" in m for m in meldungen)


def test_3120_belegte_1196_ohne_warnung(monkeypatch, tmp_path):
    """Beispiel 7 gegen die ECHTE belegte Liste: 1.19.6 startet ohne Warnung."""
    import modellkarte
    _treue_naehte(monkeypatch, "1.19.6")
    monkeypatch.setattr(mr, "katalog", lambda *a, **kw: {
        "opencode-go": {"models": {
            "glm-5.3-flash": {"family": "glm-flash"},
            "deepseek-v4.1-flash": {"family": "deepseek-flash"}}},
        "opencode": {"models": {
            "deepseek-v4.1-flash": {"family": "deepseek-flash"}}}})
    karte = modellkarte.kategorie_quelle()
    modelle = {model for (cli, model), urteil in karte.items()
               if cli == "opencode" and "pruefung" in urteil["freigabe"]}
    meldungen = []
    kandidaten = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: [{"cli": "opencode", "model": m} for m in modelle],
        karte_fn=lambda: karte, rotation_pfad=str(tmp_path / "rotation.json"),
        cli_filter=gc.treue_faehig, melder=meldungen.append)
    assert {k["model"] for k in kandidaten} == modelle
    assert not any("Lese-Grenze unbelegt" in m for m in meldungen)


def test_opus_und_haiku_ohne_pruef_freigabe_fuer_alle_pruef_arten():
    for art in ("treue", "plan", "kontra", "audit"):
        for modell in ("claude-opus-5-5", "claude-haiku-5-5"):
            ok, grund = gc.assert_pairing_fremd(
                "claude", [("claude", modell), ("opencode", _GPT)],
                freigabe=gc.pruef_verhalten(art)["freigabe"])
            assert not ok
            assert grund == (
                f"Pruefer claude/{modell} hat keine Freigabe 'pruefung' "
                "in der Modellkarte — abgelehnt")


# --- Blindheit --------------------------------------------------------------- #
def _argv_wert(argv, schalter):
    i = argv.index(schalter)
    return argv[i + 1]


def test_w5_treue_adapter_aufruf_blind(monkeypatch, tmp_path):
    """ECHTER run_adapter, Attrappe nur an der Prozessgrenze: bei `treue` traegt
    der Adapter-Aufruf --workspace-root = --control-root = ein Ordner ausserhalb
    jedes Git-Baums, darin die blinde Rollen-Kopie im Wortlaut; claude bekommt
    zusaetzlich --claude-werkzeuge "". Nach dem Lauf ist der Ordner weg."""
    _treue_naehte(monkeypatch)
    gesehen = []

    def fake_warte(argv, puls_datei=None, on_tick=None, popen_fn=None):
        ws = _argv_wert(argv, "--workspace-root")
        rolle = Path(ws) / ".opencode" / "agent" / "ks-pruefer.md"
        gesehen.append({"argv": list(argv), "ws": ws,
                         "rolle": rolle.read_text(encoding="utf-8"),
                        "prompt": Path(_argv_wert(argv, "--prompt-file")).read_text(encoding="utf-8"),
                         "git": gc._git_baum_von(ws)})
        return 0, json.dumps({"raw_output": "| Aussage | Urteil |\n",
                              "meta": {"returncode": 0, "run_status": "ok"}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", fake_warte)
    args = _treue_args(tmp_path)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)
    report = json.loads(out.getvalue())
    assert len(gesehen) == 2, gesehen
    for g in gesehen:
        argv = g["argv"]
        assert gc.PROMPT_PLAN_PFLICHTFRAGEN not in g["prompt"]
        assert _argv_wert(argv, "--control-root") == g["ws"]
        assert _argv_wert(argv, "--pruef-art") == "treue"
        assert g["git"] is None, g["git"]
        assert '"*": "deny"' in g["rolle"]
        assert '"read": {"*": "deny"' in g["rolle"]
        assert g["rolle"].count('"allow"') == 2
        cli = _argv_wert(argv, "--cli")
        assert "--claude-werkzeuge" not in argv
        assert argv.count("--papier-datei") == 2
        if cli == "opencode":
            assert _argv_wert(argv, "--rolle") == "ks-pruefer"
    assert len({g["ws"] for g in gesehen}) == 1, "beide Prüfer teilen die festen Kopien"
    basis = Path(report["blind_arbeitsordner"])
    assert all(Path(g["ws"]).relative_to(basis).as_posix() == "_runtime" for g in gesehen)
    assert not basis.exists(), "blinder Arbeitsordner blieb liegen"


def test_e0_export_adapter_argumente_und_aufraeumen(monkeypatch, tmp_path):
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        # Wert 120 s: Testbau H6, grosszuegiger Hangschutz nur fuer Test-Git.
        return subprocess.run(["git", "-C", str(repo), *args],
                              stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, check=True, timeout=120).stdout.strip()

    git("init", "-q")
    (repo / "inhalt.bin").write_bytes(b"\x00\xff")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
    commit = git("rev-parse", "HEAD")
    _treue_naehte(monkeypatch)
    args = _treue_args(tmp_path, pruef_art="go_nachpruefung",
                       override=["0=opencode:%s" % _TERRA, "1=opencode:%s" % _DSF])
    args.stand_commit = commit
    original_export = gc._stand_exportieren
    original_run = gc.subprocess.run

    def git_mit_hangschutz(*a, **kw):
        kw["timeout"] = 120  # Testbau H6, nicht Produktions-Limit.
        return original_run(*a, **kw)

    monkeypatch.setattr(gc.subprocess, "run", git_mit_hangschutz)
    monkeypatch.setattr(gc, "_stand_exportieren", lambda c, ws: original_export(c, ws, repo=repo))
    gesehen = []

    def fake_warte(argv, puls_datei=None, **kw):
        job = Path(_argv_wert(argv, "--workspace-root"))
        stand = Path(_argv_wert(argv, "--stand-ordner"))
        assert _argv_wert(argv, "--control-root") == str(job)
        assert _argv_wert(argv, "--pruef-art") == "go_nachpruefung"
        assert _argv_wert(argv, "--lauf-rolle") == "go_nachpruefung"
        assert _argv_wert(argv, "--cli") == "opencode"
        assert stand == job / "stand"
        assert (stand / "inhalt.bin").read_bytes() == b"\x00\xff"
        assert not (stand / ".git").exists()
        assert gc._git_baum_von(job) is None
        cfg = json.loads((job / "opencode.json").read_text(encoding="utf-8"))
        assert list(cfg["permission"]["read"].values()) == ["deny", "allow", "allow"]
        gesehen.append(job)
        proof = {"status": "nicht_belegt", "erfolgreiche_pfade": [str(stand / "inhalt.bin")],
                 "fremd_gelesen": [], "fremd_versucht": [str(tmp_path / "abgelehnt")]}
        return 0, json.dumps({"raw_output": "VERDIKT: GO\n", "meta": {
            "returncode": 0, "run_status": "ok", "lese_nachweis": proof}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", fake_warte)
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        gc.cmd_check(args)
    assert out.getvalue(), err.getvalue()
    report = json.loads(out.getvalue())
    assert len(gesehen) == 2, json.dumps(report["findings"], indent=2)
    assert not Path(report["blind_arbeitsordner"]).exists()
    assert all(not job.exists() for job in gesehen)
    assert all(r["lese_nachweis"]["zustand"] == "belegt_ohne_fremd" for r in report["findings"])


@pytest.mark.parametrize("pruef_art", ["go_nachpruefung", "go_sichtung"])
@pytest.mark.parametrize("mehrere", [False, True])
def test_e0_opencode_overlay_bis_spawn(monkeypatch, tmp_path, pruef_art, mehrere):
    import cli_adapter as ca
    import modellkarte
    # Auch die Gegenfaelle erreichen den Plattform-Riegel statt schon am
    # neuen Freigabe-Riegel fuer den synthetischen Modellnamen zu scheitern.
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: {
        (cli, "fixture"): {"freigabe": {"pruefung"}}
        for cli in ("opencode", "claude", "pi", "agy")})
    job = tmp_path / "job"
    job.mkdir()
    stand = job / "stand"
    stand.mkdir()
    if mehrere:
        staende = [job / "faelle" / str(i) / "stand" for i in range(2)]
        for p in staende:
            p.mkdir(parents=True)
        stand = staende
    p = job / "papier.md"
    p.write_text("Pruefe nur diesen Fall.", encoding="utf-8")
    gc._papier_rolle_anlegen(job, [p], stand_ordner=stand)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: sys.executable)
    original_run = ca.lastsicht.run

    def probe(popen, argv, **kw):
        if "--version" in argv:
            return types.SimpleNamespace(returncode=0, stdout="1.19.0", stderr="")
        return original_run(popen, argv, **kw)

    monkeypatch.setattr(ca.lastsicht, "run", probe)
    gesehen = []

    def spawn(argv, prompt_text, timeout, **kw):
        overlay = json.loads(kw["extra_env"][ca.DIENST_SPERRE_ENV])
        assert overlay["permission"] == ca.papier_rechte_opencode([p], stand_ordner=stand, workspace_root=job)
        assert overlay["agent"]["ks-pruefer"]["permission"] == overlay["permission"]
        assert Path(kw["cwd"]).resolve() == job
        gesehen.append(argv)
        return json.dumps({"type": "text", "part": {"text": "OK"}}), "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    args = types.SimpleNamespace(cli="opencode", model="fixture", prompt_file=str(p),
        effort=None, timeout=0, lauf_rolle=pruef_art, pruef_art=pruef_art, papier_datei=[str(p)],
        workspace_root=str(job), control_root=str(job), stand_ordner=stand, rolle="ks-pruefer")
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = ca.cmd_run(args)
    assert code == 0 and len(gesehen) == 1
    assert json.loads(out.getvalue())["meta"]["lese_nachweis"]["zustand"] == "kein_nachweis"
    for cli in ("claude", "pi", "agy"):
        args.cli = cli
        with contextlib.redirect_stderr(io.StringIO()):
            assert ca.cmd_run(args) == ca.EX_USAGE
    assert len(gesehen) == 1


def test_e4b_run_adapter_mehrere_staende_bis_lese_nachweis(monkeypatch, tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    papiere = [str(job / "auftrag.txt")]
    staende = [job / "faelle" / str(i) / "stand" for i in range(2)]
    pfade = [str(s / "a.py") for s in staende]

    def warte(argv, puls_datei, **kw):
        assert [argv[i + 1] for i, x in enumerate(argv) if x == "--stand-ordner"] == list(map(str, staende))
        assert _argv_wert(argv, "--pruef-art") == "go_sichtung"
        assert _argv_wert(argv, "--lauf-rolle") == "go_sichtung"
        return 0, json.dumps({"raw_output": "SICHTUNG fall-1: trifft\nBELEG: a.py:1",
                              "meta": {"returncode": 0, "run_status": "ok", "lese_nachweis": {
                                  "status": "nicht_belegt", "erfolgreiche_pfade": pfade,
                                  "fremd_gelesen": [], "fremd_versucht": []}}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    res = gc.run_adapter("opencode", "fixture", Path(papiere[0]), None,
                         pruef_art="go_sichtung", papier_ordner=job, papier_datei=papiere,
                         stand_ordner=staende)
    assert res["lese_nachweis"]["erfolgreiche_pfade"] == sorted(pfade)
    assert res["lese_nachweis"]["zustand"] == "belegt_ohne_fremd"


def test_w5_blinde_rolle_traegt_die_riegel():
    """Wortlaut-Merkmale der blinden Rolle (run_w5a2.py:111-142): drei deny,
    neun Werkzeug-Schluessel false, kein „Suchen ist erlaubt" — seit #6301
    zusaetzlich `websearch` gesperrt (`permission: deny` + `tools: false`)."""
    rolle = gc.BLINDE_ROLLE
    for zeile in ("  edit: deny", "  bash: deny", "  webfetch: deny"):
        assert zeile in rolle, zeile
    for schluessel in ("write", "edit", "patch", "bash", "webfetch", "read",
                       "grep", "glob", "list"):
        assert "  %s: false" % schluessel in rolle, schluessel
    assert "Suchen" not in rolle


def test_w5_treue_arbeitsordner_im_git_baum_bricht_ab(monkeypatch, tmp_path):
    """Liegt der Arbeitsordner in einem Git-Baum: lauter Abbruch VOR dem ersten
    Pruef-Aufruf, kein Rueckfall auf einen Lauf im Repo, kein Ordner bleibt."""
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    code, report, aufrufe, err = _treue_check(monkeypatch, tmp_path,
                                              blind_tempdir=str(repo))
    assert code == gc.EX_RUN_ERROR
    assert aufrufe == [], aufrufe
    assert report is None
    assert "FEHLER (Blindheit)" in err and "Git-Baum" in err, err
    assert [p.name for p in repo.iterdir()] == [".git"], list(repo.iterdir())


def test_w5_git_probe_uneindeutig_ist_kein_freibrief(tmp_path):
    """Ein Fehlschlag OHNE "not a git repository" (z. B. dubious ownership, auch
    INNERHALB eines Baums moeglich) gilt nicht als "ausserhalb" -> BlindFehler."""
    class Probe:
        def __init__(self, rc, err):
            self.returncode, self.stdout, self.stderr = rc, b"", err

    try:
        gc._git_baum_von(tmp_path, runner=lambda *a, **k: Probe(
            128, b"fatal: detected dubious ownership in repository"))
    except gc.BlindFehler:
        pass
    else:
        raise AssertionError("uneindeutige Probe wurde als 'kein Git-Baum' gewertet")
    assert gc._git_baum_von(tmp_path, runner=lambda *a, **k: Probe(
        128, b"fatal: not a git repository (or any of the parent directories): .git")) is None


def test_w5_blind_nur_fuer_gemessene_clis(tmp_path):
    try:
        gc.run_adapter("agy", "agy/gemini-x", tmp_path / "p.md", 0,
                       blind_ordner=tmp_path)
    except ValueError as exc:
        assert "nicht gemessen" in str(exc)
    else:
        raise AssertionError("blinder Lauf fuer agy wurde gestartet")


# --- Pflicht: Adapter-Aufruf byte-gleich bis auf dokumentierte Erweiterungen --- #
#: Erwartete argv-Schwaenze (ab `run`) — FESTE Liste aus dem Stand vor W5
#: (`run_adapter` bis `8a4b22535`), NICHT aus dem neuen Code abgeleitet. Nur die
#: lauf-lokale Puls-Datei wird auf einen Platzhalter genormt.
_W5_KENNUNG = {"pruefung_id": "abc123", "pruef_runde": "1", "pruef_platz": "0",
               "pruef_versuch": "0", "set_id": "ticket-9001", "welle_id": "W-X"}


def _w5_erwartet(cli, art, prompt):
    argv = ["run", "--cli", cli, "--model", "m", "--prompt-file", str(prompt),
            "--timeout", "0", "--anlass", "pruefung",
            # Hans 2026-12-30 (#6084): Jeder Gegencheck setzt die explizite Aufgabe;
            # die vollstaendige argv-Pruefung bleibt bestehen, kein Feld wird ausgeblendet.
            "--aufgabe", "pruefung",
            # W1c-E1 (#1502): Rollen-Etikett je Pruef-Art (nur Mitschrift).
            "--lauf-rolle", gc.LAUF_ROLLE_JE_PRUEF_ART[art], "--pruef-art", art,
            "--prompt-fassung", gc.prompt_fassung(gc.vorlagen_text(art)),
            "--pruefung-id", "abc123", "--pruef-runde", "1", "--pruef-platz", "0",
            "--pruef-versuch", "0"]
    if cli == "opencode":
        argv += ["--rolle", "ks-pruefer"]
    # W-ABBAU-3 E5: `--kein-run-marker` faellt mit dem Absturz-Merker weg.
    argv += ["--set-id", "ticket-9001", "--welle-id", "W-X",
             "--puls-datei", "<PULS>"]
    return argv


def test_w5_adapter_aufruf_plan_audit_kontra_smoke_byte_gleich(monkeypatch, tmp_path):
    """Pflicht-Test (Plan :1153): je Pruef-Art und je CLI ist der vollstaendige
    Adapter-Befehl identisch bis auf dokumentierte Erweiterungen — kein --workspace-root, kein
    --control-root, kein --claude-werkzeuge, gleiche Rolle, gleiche Reihenfolge."""
    prompt = tmp_path / "p.md"
    prompt.write_text("x", encoding="utf-8")
    gesehen = []

    def fake_warte(argv, puls_datei=None, on_tick=None, popen_fn=None):
        gesehen.append(list(argv))
        return 0, json.dumps({"raw_output": "VERDIKT: GO\n",
                              "meta": {"returncode": 0, "run_status": "ok"}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", fake_warte)
    for art in ("plan", "audit", "kontra", "smoke"):
        for cli in ("claude", "opencode"):
            gesehen.clear()
            gc.run_adapter(cli, "m", prompt, 0, pruef_art=art, **_W5_KENNUNG)
            argv = gesehen[0]
            assert argv[0] == sys.executable and argv[1] == str(gc._CLI_ADAPTER)
            schwanz = argv[2:]
            i = schwanz.index("--puls-datei")
            schwanz[i + 1] = "<PULS>"
            assert schwanz == _w5_erwartet(cli, art, prompt), (art, cli, schwanz)
            for verboten in ("--workspace-root", "--control-root", "--claude-werkzeuge"):
                assert verboten not in argv, (art, cli, verboten)


def test_w5a_vorlagen_auswahl_und_zusatz(monkeypatch, tmp_path):
    for art in gc.PRUEF_ARTEN:
        assert gc.vorlagen_text(art) == gc.prompt_mit_format("", art)
    assert len({gc.prompt_fassung(gc.vorlagen_text(art))
                for art in ("plan", "audit", "kontra")}) == 3
    gesehen = []

    def warte(argv, puls_datei, **kw):
        gesehen.append(argv[argv.index("--prompt-fassung") + 1])
        return 0, json.dumps({"raw_output": "GO", "meta": {"returncode": 0}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    for zusatz in (None, "123456abcdef", "abcdef123456"):
        gc.run_adapter("claude", "test", tmp_path / "p.md", 0,
                       pruef_art="kontra", vorlage_fassung=zusatz)
    assert len(set(gesehen)) == 3


# --- Nachbau 1 (Audit-Funde B1 + B2) ----------------------------------------- #
#: Vollstaendige Antwort in der Befund-Form des gemessenen Auftrags.
_N1_ANTWORT = ("| Aussage | Konzept-Zitat | Urteil |\n|---|---|---|\n"
               "| A1 | x (Z. 3) | Lücke |\n\nLückenliste\n- A1\n\n"
               "Bestätigung fehlt: keine\n")
#: Feste Werte aus dem Stand vor dem Nachbau (`gegencheck.py` RAW_OUTPUT_MAX /
#: _TRUNC_MARK bei `307537da9`) — NICHT aus dem Code abgeleitet.
_N1_GRENZE = 20000
_N1_MARKE = "[... Anfang gekuerzt, siehe raw_output_truncated ...]\n"
_N1_ALLE_PLAETZE = (("claude", _SONNET), ("opencode", _GPT), ("opencode", _ZEN_GLM),
                    ("opencode", _TERRA), ("opencode", _DSF))


def _n1_adapter_ende(cli, model):
    """So liefert `run_adapter` den Fall heute (cli_adapter.py: `unauswertbar`
    -> run_error, Exit 1, Rohtext bleibt in der Envelope)."""
    return {"cli": cli, "model": model, "adapter_exit": 1,
            "raw_output": _N1_ANTWORT, "returncode": 0, "error": "",
            "run_status": "run_error", "zustand": "arbeitet",
            "abbruch_grund": "claude_unbekanntes_ereignis", "abbruch_beleg": "",
            "strukturierter_fehler": False, "strukturierter_fehler_text": "",
            "strukturierter_fehler_art": ""}


def test_nachbau1_adapter_ende_unbekanntes_ereignis_zieht_keinen_ersatz(
        monkeypatch, tmp_path):
    """B2, harte Auflage (a): ein Platz mit `claude_unbekanntes_ereignis` wird
    fuer plan/audit/kontra/smoke und ohne Pruef-Art behandelt wie vor dem
    Nachbau — der Motor zieht KEINEN Ersatz (kein Kontingent-/Zugangs-Signal),
    der Platz bleibt als Lauf-Fehler stehen, Exit 1. Fuer `treue` gilt im Motor
    dasselbe (darum braucht B2 dort keine Ausnahme): kein Ersatz, der Rohtext
    bleibt im Befund und `kontra.py treue` wertet ihn aus."""
    befund = gc._judge(_n1_adapter_ende("claude", _SONNET))
    assert gc._ist_ersetzbar(befund) == (False, "", "")
    for art in ("plan", "audit", "kontra", "smoke", None, "treue"):
        code, report, aufrufe, _err = _treue_check(
            monkeypatch, tmp_path, pruef_art=art, kandidaten=_N1_ALLE_PLAETZE,
            override=["0=claude:%s" % _SONNET],
            ausfall=lambda cli, m: _n1_adapter_ende(cli, m) if m == _SONNET else None)
        assert len(aufrufe) == 2, (art, aufrufe)          # kein dritter Aufruf
        assert [a["model"] for a in aufrufe].count(_SONNET) == 1, (art, aufrufe)
        assert _ZEN_GLM not in [a["model"] for a in aufrufe], (art, aufrufe)
        assert report["wechsel_historie"] == [], (art, report["wechsel_historie"])
        assert report["verworfene_befunde"] == [], art
        assert code == gc.EX_RUN_ERROR, (art, code)
        f = [x for x in report["findings"] if x["model"] == _SONNET][0]
        assert f["adapter_exit"] == 1 and f["verdict"] is None, (art, f)
        assert f["abbruch_grund"] == "claude_unbekanntes_ereignis", (art, f)
        assert f["run_status"] == "run_error" and f["returncode"] == 0, (art, f)
        assert f["raw_output"] == _N1_ANTWORT, (art, f["raw_output"])


def test_nachbau1_kuerzung_bei_20000_nur_treue_ungekuerzt(monkeypatch, tmp_path):
    """B1, harte Auflage (b): plan/audit/kontra/smoke und Aufrufe ohne Pruef-Art
    kuerzen den Rohtext weiter bei 20.000 Zeichen von vorne (Marke + Flag);
    nur `treue` behaelt ihn vollstaendig — auch beim Ersatz-Pruefer."""
    lang = "A" * 5000 + "B" * 20000 + "\nLückenliste\n"          # 25.013 Zeichen
    assert len(lang) > _N1_GRENZE

    def lang_antwort(cli, model):
        return {"cli": cli, "model": model, "adapter_exit": 0, "raw_output": lang,
                "returncode": 0, "error": "", "run_status": "ok"}

    for art in ("plan", "audit", "kontra", "smoke", None):
        _code, report, _aufrufe, _err = _treue_check(
            monkeypatch, tmp_path, pruef_art=art, ausfall=lang_antwort,
            kandidaten=(("opencode", _TERRA), ("opencode", _DSF)))
        assert len(report["findings"]) == 2, art
        for f in report["findings"]:
            assert f["raw_output_truncated"] is True, (art, f["model"])
            assert f["raw_output"] == _N1_MARKE + lang[-_N1_GRENZE:], (art, f["model"])
    assert gc._keep_raw(lang) == (_N1_MARKE + lang[-_N1_GRENZE:], True)
    assert gc._judge(lang_antwort("opencode", _TERRA))["raw_output_truncated"] is True

    # treue: Start-Paar UND Ersatz (Sonnet faellt am Modell-Zugang aus -> DeepSeek).
    _code, report, aufrufe, _err = _treue_check(
        monkeypatch, tmp_path,
        override=["0=claude:%s" % _SONNET, "1=opencode:%s" % _GPT],
        ausfall=lambda cli, m: (_ausfall_modell_zugang(cli, m) if m == _SONNET
                                else lang_antwort(cli, m)))
    assert sorted(f["model"] for f in report["findings"]) == sorted([_DSF, _GPT])
    assert len(report["wechsel_historie"]) == 1, report["wechsel_historie"]
    for f in report["findings"]:
        assert f["raw_output_truncated"] is False, f["model"]
        assert f["raw_output"] == lang, f["model"]


# --- Nachbau 2 (Audit-Tor Runde 1): Git-Probe-Umgebung + Aufraeumen ---------- #
def test_nachbau2_git_probe_ignoriert_git_variablen(monkeypatch):
    """Punkt 1: mit GIT_CEILING_DIRECTORIES=<Repo-Wurzel> und GIT_DIR auf einen
    Unsinn-Pfad meldete git fuer einen Ordner IM Repo "not a git repository"
    (gemessen). Die Probe laeuft darum ohne jede GIT_*-Variable und erkennt den
    Baum weiter — echter git-Aufruf, nur lesend."""
    wurzel = Path(gc.__file__).resolve().parents[1]
    ohne = gc._git_baum_von(wurzel / "scripts")
    assert ohne is not None and Path(ohne).resolve() == wurzel, ohne
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(wurzel))
    monkeypatch.setenv("GIT_DIR", str(wurzel / "gibt" / "es" / "nicht"))
    monkeypatch.setenv("GIT_WORK_TREE", str(wurzel / "gibt" / "es" / "nicht"))
    monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", "0")
    mit = gc._git_baum_von(wurzel / "scripts")
    assert mit is not None and Path(mit).resolve() == wurzel, mit

    gesehen = {}

    class Probe:
        returncode, stdout, stderr = 0, b"X\n", b""

    def runner(argv, **kw):
        gesehen.update(kw["env"])
        return Probe()

    gc._git_baum_von(wurzel, runner=runner)
    assert [k for k in gesehen if k.upper().startswith("GIT_")] == [], gesehen
    assert gesehen["LC_ALL"] == "C" and gesehen["LANGUAGE"] == "C"
    assert "PATH" in {k.upper() for k in gesehen}        # Rest der Umgebung bleibt


def test_nachbau2_abbruch_in_der_probe_raeumt_den_ordner(monkeypatch, tmp_path):
    """Punkt 2a: KeyboardInterrupt mitten in der Git-Probe -> der gerade
    angelegte Ordner wird entfernt (rmtree gerufen), die Ausnahme laeuft weiter
    — direkt an `_blind_basis_anlegen` und ueber `cmd_check`."""
    geloescht = []
    echt = gc.shutil.rmtree

    def spion(pfad, *a, **k):
        geloescht.append(Path(pfad))
        return echt(pfad, *a, **k)

    def strg_c(*_a, **_k):
        raise KeyboardInterrupt()

    monkeypatch.setattr(gc.shutil, "rmtree", spion)
    basis_dir = tmp_path / "blind"
    basis_dir.mkdir()
    try:
        gc._blind_basis_anlegen("abc", tempdir=str(basis_dir), runner=strg_c)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("KeyboardInterrupt wurde geschluckt")
    assert len(geloescht) == 1 and geloescht[0].name.startswith("ks_treue_abc_")
    assert list(basis_dir.iterdir()) == [], list(basis_dir.iterdir())

    geloescht.clear()
    monkeypatch.setattr(gc, "_git_baum_von", strg_c)
    try:
        _treue_check(monkeypatch, tmp_path, blind_tempdir=str(basis_dir))
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("KeyboardInterrupt wurde in cmd_check geschluckt")
    assert len(geloescht) == 1, geloescht
    assert list(basis_dir.iterdir()) == [], list(basis_dir.iterdir())


def test_nachbau2_loeschfehler_im_fruehen_pfad_warnt(monkeypatch, tmp_path):
    """Punkt 2b: scheitert das Entfernen im fruehen Ablehnungspfad (Ordner liegt
    in einem Git-Baum), steht dieselbe Warnung auf stderr wie im spaeten Block —
    nicht mehr still; der Abbruch selbst bleibt (Exit 1, kein Pruef-Aufruf)."""
    basis_dir = tmp_path / "blind"
    basis_dir.mkdir()
    monkeypatch.setattr(gc, "_git_baum_von", lambda pfad, runner=None: "C:/ein/baum")

    def kaputt(pfad, *a, **k):
        raise PermissionError(13, "gesperrt")

    monkeypatch.setattr(gc.shutil, "rmtree", kaputt)
    code, report, aufrufe, err = _treue_check(monkeypatch, tmp_path,
                                              blind_tempdir=str(basis_dir))
    assert code == gc.EX_RUN_ERROR and aufrufe == [] and report is None
    assert "FEHLER (Blindheit)" in err and "Git-Baum" in err, err
    assert err.count("WARNUNG: blinder Arbeitsordner bleibt liegen") == 1, err
    assert "gesperrt" in err, err
    # Spaeter Block: dieselbe Warnung (eine gemeinsame Hilfsfunktion).
    monkeypatch.setattr(gc, "_git_baum_von", lambda pfad, runner=None: None)
    code, report, aufrufe, err = _treue_check(monkeypatch, tmp_path,
                                              blind_tempdir=str(basis_dir))
    assert report is not None and len(aufrufe) == 2
    assert err.count("WARNUNG: blinder Arbeitsordner bleibt liegen") == 1, err


def test_ah_pre_im_inline_code_oeffnet_keinen_block():
    """Audit #1014: ein `<pre>` in Backticks im Fliesstext ist kein Block-Oeffner.

    Zwei Prueferantworten endeten mit `VERDIKT: GO`; beide nannten das Tag in
    Backticks (`<pre id="cb-text" ...>`). Es zaehlte als offener Block und
    entwertete das GO. Der Schutz vor echten Beispiel-Bloecken bleibt.
    """
    bt = "`"
    beleg1 = ("1. **Bildtext und Prüfsumme:** " + bt + "rahmen()" + bt
              + " setzt " + bt + '<pre id="cb-text" data-fnv=…>' + bt
              + " und die Fußzeile unverändert.")
    beleg2 = ("- **Bildtext/Prüfsumme:** " + bt + "fnv1a" + bt + " ("
              + bt + "scripts/code_bild.py:57" + bt + "), " + bt + "maskiere"
              + bt + " (" + bt + ":65" + bt + "), " + bt
              + '<pre id="cb-text" data-fnv=…>' + bt + " …")
    hinweis = "HINWEIS: Namensgebung der Hilfsfunktion koennte klarer sein."
    for beleg in (beleg1, beleg2):
        assert gc.zeilen_sichtbarkeit([beleg]) == [gc.SICHTBAR], beleg
    text = "\n".join([beleg1, beleg2, hinweis, "VERDIKT: GO"])
    assert gc.extract_verdict(text) == ("GO", [])
    # NO-GO und Widersprueche bleiben wirksam.
    assert gc.extract_verdict(beleg1 + "\nVERDIKT: NO-GO")[0] == "NO-GO"
    v, _ = gc.extract_verdict(beleg1 + "\nVERDIKT: GO\n1. Blocker: kaputt")
    assert v == "NO-GO"
    assert gc.extract_verdict(beleg1 + "\nVERDIKT: GO\nGate: NO-GO")[0] == "NO-GO"
    # doppelte Backticks
    assert gc.extract_verdict(
        "Das Tag ``<pre>`` ist gemeint.\nVERDIKT: GO")[0] == "GO"
    # Schutz bleibt
    assert gc.extract_verdict(
        "Beispiel: \\`<pre>\\`\nVERDIKT: GO\n</pre>")[0] is None
    assert gc.extract_verdict('<pre id="x">\nVERDIKT: GO')[0] is None
    assert gc.extract_verdict("`a` <pre> `b`\nVERDIKT: GO")[0] is None
    assert gc.extract_verdict("`<pre>\nVERDIKT: GO")[0] is None
    assert gc.extract_verdict("Example: <pre>GO</pre>")[0] is None
    assert gc.extract_verdict(
        "Beispiel <pre>\nVERDIKT: GO\n</pre>\nabgelehnt")[0] is None


def test_w6_blinder_ordner_traegt_nur_plugin_aus_projektdatei(tmp_path):
    """W6 E1 / V2 E3: blinder Ordner traegt genau {"plugins": [...]} aus der
    Projekt-Datei; Rollen-Kopie unveraendert."""
    proj = tmp_path / "opencode.json"
    proj.write_text(json.dumps({"plugins": ["@x/y"], "permission": {"edit": "allow"},
                                "mcp": {"a": {}}, "tools": {"q": False}}),
                    encoding="utf-8")
    ws = gc._blind_ordner_fuer(tmp_path / "basis", 1, 1, "opencode", "glm",
                               projekt_json=proj)
    assert json.loads((ws / "opencode.json").read_text(encoding="utf-8")) == {
        "plugins": ["@x/y"]}
    rolle = ws / ".opencode" / "agent" / ("%s.md" % gc.PRUEFER_ROLLE)
    assert rolle.read_text(encoding="utf-8") == gc.BLINDE_ROLLE


def test_w6_projektdatei_ohne_plugin_laut_und_ohne_datei(tmp_path, capsys):
    proj = tmp_path / "opencode.json"
    proj.write_text(json.dumps({"permission": {}}), encoding="utf-8")
    ws = gc._blind_ordner_fuer(tmp_path / "basis", 1, 1, "opencode", "glm",
                               projekt_json=proj)
    assert not (ws / "opencode.json").exists()
    assert "plugins` fehlt" in capsys.readouterr().err
    assert gc._blind_plugin_eintrag(tmp_path / "gibt_es_nicht.json") == {}
    assert "nicht lesbar" in capsys.readouterr().err


def test_w6_echte_projektdatei_liefert_plugin():
    """Die echte Projekt-Datei ist die Quelle (nicht hart kodiert)."""
    echt = json.loads((Path(gc.__file__).resolve().parent.parent / "opencode.json")
                      .read_text(encoding="utf-8"))
    assert gc._blind_plugin_eintrag() == {"plugins": echt["plugins"]}


def test_w6_papier_rolle_behaelt_permission_und_bekommt_plugin(tmp_path):
    """Der lebende Treue-Weg (`_papier_rolle_anlegen`) bekommt `plugin` dazu."""
    (tmp_path / "o").mkdir()
    gc._papier_rolle_anlegen(tmp_path / "o", [str(tmp_path / "a.md")])
    cfg = json.loads((tmp_path / "o" / "opencode.json").read_text(encoding="utf-8"))
    assert set(cfg) == {"$schema", "permission", "plugins"}


def _projekt_mit_json(monkeypatch, tmp_path, inhalt):
    """Projekt-`opencode.json` (Quelle: `_HERE.parent`) auf eine Test-Datei lenken."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "opencode.json").write_text(json.dumps(inhalt), encoding="utf-8")
    monkeypatch.setattr(gc, "_HERE", tmp_path / "scripts")


def test_w6_papier_rolle_opencode_json_aus_projektdatei(monkeypatch, tmp_path):
    """Echter blinder Treue-Weg: `plugin` stammt aus der Projekt-Datei; weitere
    Schluessel der Projekt-Datei (mcp, tools, permission) wandern NICHT mit; die
    Rechte sind die der Papier-Rolle."""
    _projekt_mit_json(monkeypatch, tmp_path, {
        "plugins": ["@x/y"], "permission": {"edit": "allow"},
        "mcp": {"a": {}}, "tools": {"q": False}})
    (tmp_path / "o").mkdir()
    pfade = [str(tmp_path / "a.md"), str(tmp_path / "b.md")]
    gc._papier_rolle_anlegen(tmp_path / "o", pfade)
    cfg = json.loads((tmp_path / "o" / "opencode.json").read_text(encoding="utf-8"))
    assert cfg["plugins"] == ["@x/y"]
    assert set(cfg) == {"$schema", "permission", "plugins"}
    assert cfg["permission"] == gc.papier_rechte_opencode(pfade, workspace_root=tmp_path / "o")
    assert (tmp_path / "o" / ".opencode" / "agent" / ("%s.md" % gc.PRUEFER_ROLLE)).is_file()


def test_w6_papier_rolle_projektdatei_ohne_plugin_laut_lauf_geht_weiter(
        monkeypatch, tmp_path, capsys):
    """Projekt-Datei ohne `plugin`: laute stderr-Meldung, KEIN `plugin`-Schluessel,
    kein Abbruch — Rolle und Rechte-Datei entstehen weiter."""
    _projekt_mit_json(monkeypatch, tmp_path, {"permission": {"edit": "allow"}})
    (tmp_path / "o").mkdir()
    gc._papier_rolle_anlegen(tmp_path / "o", [str(tmp_path / "a.md")])
    assert "plugins` fehlt" in capsys.readouterr().err
    cfg = json.loads((tmp_path / "o" / "opencode.json").read_text(encoding="utf-8"))
    assert "plugins" not in cfg and set(cfg) == {"$schema", "permission"}
    assert (tmp_path / "o" / ".opencode" / "agent" / ("%s.md" % gc.PRUEFER_ROLLE)).is_file()


def test_w6_papier_rolle_projektdatei_fehlt_laut_lauf_geht_weiter(
        monkeypatch, tmp_path, capsys):
    """Projekt-Datei nicht lesbar: laute Meldung, Lauf geht ohne Plugin weiter."""
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(gc, "_HERE", tmp_path / "scripts")
    (tmp_path / "o").mkdir()
    gc._papier_rolle_anlegen(tmp_path / "o", [str(tmp_path / "a.md")])
    assert "nicht lesbar" in capsys.readouterr().err
    cfg = json.loads((tmp_path / "o" / "opencode.json").read_text(encoding="utf-8"))
    assert set(cfg) == {"$schema", "permission"}


if __name__ == "__main__":
    sys.exit(_run_all())

# #1195 (Hans-Go 2026-11-04): Treue-Sondertests (eigene Freigabe treue, Platz 0, Opus-Tausch) entfernt; Abmeldung im Commit-Trailer Test-entfernt.


# --- #1245: zweiseitige Pflichtfrage 4 --------------------------------------
# Ersetzt (Ticket #1245, E4): `test_plan_auftrag_enthaelt_pflichtfrage_schmalster_weg` (einseitige Frage 4 „schmalster Weg“); dieser Test prüft die zweiseitige Pflichtfrage „angemessener Weg“ (zu viel / zu knapp).
def test_plan_auftrag_enthaelt_pflichtfrage_angemessener_weg():
    plan = gc.prompt_mit_format("# Plan\n", "plan")
    block = plan.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    frage4 = block.split("\n4. ", 1)[1].split("## Einwand-Klassen", 1)[0]
    norm = " ".join(frage4.split())
    for wort in ("angemessener Weg", "Auftrag oder Router selbst vorgeben",
                 "zu viel", "zu knapp", "Parallelwege",
                 "Weniger ist kein Ziel und nicht besser",
                 "benanntem angemesseneren Weg", "WFB-PLAN-01", "kein Einwand"):
        assert wort in norm, wort
    assert "schmalste" not in norm
    for art in (None, "audit", "kontra", "treue"):
        auftrag = gc.prompt_mit_format("# Plan\n", art)
        assert "4. Ist das ein angemessener Weg zum Ziel?" not in auftrag, art
        assert "schmalste Weg" not in auftrag, art
        assert "breiter als" not in auftrag, art


def test_plan_pflichtfrage_anlass_nur_bei_plan():
    plan = gc.prompt_mit_format("# Plan\n", "plan")
    block = plan.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    frage4 = block.split("\n4. ", 1)[1].split("## Einwand-Klassen", 1)[0]
    norm = " ".join(frage4.split())
    anlass = norm.split("kein Einwand", 1)[1]
    for wort in ("Frage seines Anlasses", "verfehlter Frage",
                 "unbelegter Voraussetzung", "fehlenden Beleg", "Schaden"):
        assert wort in anlass, wort
    for art in (None, "audit", "kontra", "treue", "beispiel", "smoke"):
        auftrag = gc.prompt_mit_format("# Plan\n", art)
        assert "Frage seines Anlasses" not in auftrag, art


def test_audit_weg_zeile_nur_im_audit_und_nicht_bindend():
    audit = gc.prompt_mit_format("# Bau\n", "audit")
    assert gc.PROMPT_AUDIT_EINWAND_BLOCK + gc.PROMPT_AUDIT_WEG_ZEILE in audit
    assert gc.PROMPT_AUDIT_WEG_ZEILE in gc.vorlagen_text("audit")
    for text in ("zu viel|zu knapp", "mit gleichem Gewicht", "nie EINWAND",
                 "nie Grund fuer NO-GO", "weniger ist nicht besser",
                 "Fehlt Gefordertes", "bestehenden Einwand-Vertrag"):
        assert text in gc.PROMPT_AUDIT_WEG_ZEILE
    for art in (None, "plan", "beispiel", "kontra", "treue"):
        assert gc.PROMPT_AUDIT_WEG_ZEILE not in gc.prompt_mit_format("# Plan\n", art)
        assert gc.PROMPT_AUDIT_WEG_ZEILE not in gc.vorlagen_text(art)
    assert gc.extract_verdict(gc.PROMPT_AUDIT_EINWAND_BLOCK)[0] is None
    assert gc.extract_verdict(
        "HINWEIS: angemessener Weg — x.py:1 — zu knapp — klarer aufteilen\n"
        "VERDIKT: GO\n")[0] == "GO"


# Ersetzt (Ticket #1245, E4): `test_einwand_breiter_als_noetig_mit_weg_bindet_in_jeder_stufe`; Nachfolger sind dieser Test („zu viel“) und `test_einwand_zu_knapp_mit_weg_bindet_in_jeder_stufe` („zu knapp“).
def test_einwand_zu_viel_mit_weg_bindet_in_jeder_stufe():
    raw = ("EINWAND: scripts/x.py:12 — zu viel: eigener Daemon; "
           "es genuegt der vorhandene Hook in scripts/hooks/a.py | "
           "KLASSE: Pflichtfrage · Ausloeser: Plan baut Daemon · Folge: Daemon entfaellt\n"
           "VERDIKT: NO-GO\n")
    einwaende = gc.extract_einwaende(raw)
    assert len(einwaende) == 1
    klassen = gc.einwand_klassen(einwaende)
    assert klassen == [{"klasse": "Pflichtfrage", "klasse_quelle": "pruefer"}]
    for stufe in ("leicht", "mittel", "schwer"):
        f = gc.schwelle_anwenden({"einwaende": einwaende, "verdict": "NO-GO"}, stufe)
        assert f["bindend"] is True, stufe
        assert f["unter_schwelle"] == [], stufe

# ---- #3453: kein Verzicht auf den Vergleichslauf wegen Konto, Zugang, Download oder Aufwand ----
_KV_FVE = "regeln/bei-konzept-und-planungsarbeit/regel_fremdloesung_vor_eigenbau_2026-11-15_ticket-1978.md"
_KV_DREI = "regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_dreizehn_regeln_2026-11-15_ticket-1978.md"
_KV_A1 = re.compile(r"\((?=[^)]*Download)(?=[^)]*Konto)(?=[^)]*kein Zugang)[^)]*\)")
_KV_A3 = [re.compile(r"Handgriff[^.;:]*\boder\b[^.;:]*Schaden"),
          re.compile(r"Schaden[^.;:]*\boder\b[^.;:]*Handgriff")]


def _kv_saetze(text):
    """Saetze je Absatz, Zeilenumbrueche normalisiert (gleiche Logik wie der Trockenlauf)."""
    out = []
    for absatz in re.split(r"\n\s*\n", text):
        flach = " ".join(absatz.split())
        out += [s for s in re.split(r"(?<=[.;:])\s+", flach) if s]
    return out


def _kv_a_pins(text):
    """Pins a1 bis a3; Wert False = Verstoss."""
    r = {"a1": _KV_A1.search(" ".join(text.split())) is None, "a2": True, "a3": True}
    for s in _kv_saetze(text):
        if re.search(r"Konto|Zugang|Download", s) and "Messweg" in s and "Hans' Wort" in s:
            r["a2"] = False
            r["a2_satz"] = s[:90]
        if any(x.search(s) for x in _KV_A3):
            r["a3"] = False
            r["a3_satz"] = s[:90]
    return r


def _kv_teile(text):
    """(geltender Regeltext, Herkunfts-Block, Anzahl Anker); Anker = Zeile `**Herkunft (`."""
    anker = [m.start() for m in re.finditer(r"^\*\*Herkunft \(", text, re.M)]
    if len(anker) != 1:
        return None, None, len(anker)
    return text[:anker[0]], text[anker[0]:], 1


def test_plan_pflichtfrage_kein_verzicht_wegen_aufwand():
    """Frage 2 und 3 des Prueferauftrags tragen die vier Ausschlusswege; die alte Konto-Erlaubnis ist weg."""
    prompt = gc.PROMPT_PLAN_PFLICHTFRAGEN
    assert prompt.count("laesst den Kandidaten offen") == 2
    i2, i3 = prompt.index("2. Enthält"), prompt.index("3. Baut")
    assert "drei Ausschlusswege" not in prompt, "Rueckfall auf drei Ausschlusswege"
    assert "soweit sie im Repo liegt" not in prompt, "alter Satz zur Quelle"
    bloecke = []
    for name, text in (("Frage 2", prompt[i2:i3]), ("Frage 3", prompt[i3:])):
        flach = " ".join(text.split())
        for wort in ("Handgriff", "belegter Schaden", "Arbeit fuer Hans", "Aufwand", "Fundort",
                     "vier Ausschlusswege", "nie ein Ausschlussgrund",
                     "Fakt-Art", "vierten Ausschlussweg", "falscher Beleg", "Schweigen der Doku",
                     "Lies die Quelle selbst", "nicht abrufbar", "der Kandidat bleibt dann offen",
                     "nur fuer Hans' Wort, Kommentar-Fundorte und den dritten Ausschlussweg",
                     "nicht fuer Fakt-Quellen des vierten Ausschlusswegs",
                     "harte Anforderung des Plans verfehlt", "Plattform passt nicht",
                     "Lizenz verbietet die Nutzung", "gesuchte Funktion fehlt nachweislich",
                     "der Lauf selbst kostet Geld",
                     "Aufwand rechtfertigt keinen Ausschluss, harte Fakten tun es"):
            assert wort in flach, (name, wort)
        b = re.search(r"Traegt die Zeile den vierten Ausschlussweg.*?harte Fakten tun es\.", flach)
        assert b, (name, "Fakt-Block fehlt")
        bloecke.append(b.group(0))
        assert (flach.index("den dritten Ausschlussweg vollstaendig") < flach.index("den vierten Ausschlussweg")
                < flach.index("Liegt die genannte Quelle")), (name, "Reihenfolge dritter < vierter < Quelle")
    assert bloecke[0] == bloecke[1], "Fakt-Block in Frage 2 und 3 weicht ab (Drift)"
    for name, text in (("Frage 2", prompt[i2:i3]), ("Frage 3", prompt[i3:])):
        r = _kv_a_pins(text)
        assert r["a1"], (name, "a1 Klammer")
        assert r["a2"], (name, "a2 Satz", r.get("a2_satz"))
        assert r["a3"], (name, "a3 Alternative", r.get("a3_satz"))
    assert "(Download/Konto/kein Zugang)" not in prompt
    dritter = ("Traegt die Zeile den dritten Ausschlussweg vollstaendig (Kosten oder Risiko mit Wert und "
               "Quelle, benannter Messweg, Hans' Wort mit Fundort), ist er zulaessig")
    for name, text in (("Frage 2", prompt[i2:i3]), ("Frage 3", prompt[i3:])):
        assert dritter in " ".join(text.split()), (name, "dritter Ausschlussweg zulaessig")
        flach = " ".join(text.split())
        assert "Liegt die genannte Quelle oder der genannte Fundort im Repo (Pfad, Pfad:Zeile, Commit), schlage sie nach und beanstande, wenn sie den genannten Wert nicht traegt" in flach, (name, "Nachschlagen im Repo")
        assert "ein vager Hinweis wie „laut Anbieter“ ohne Link ist ein begruendetes NO-GO" in flach, (name, "vager Hinweis")
        assert "Das Gleiche gilt fuer Hans' Wort mit Fundort" in flach, (name, "Hans' Wort")
        assert "im Papier nicht selbst nachschlagen kannst" not in flach, (name, "alter Freibrief")
        assert "beanstande nur, was in der Zeile fehlt" not in flach, (name, "alter Freibrief 2")


def test_regeltexte_nennen_keinen_verzicht_wegen_konto():
    """Geltender Regeltext (ohne Herkunfts-Block) beider Regel-Dateien: keine alte Konto-Erlaubnis,
    vier Ausschlusswege, der vierte Weg (harter Fakt mit Quelle) genau einmal ausgefuehrt."""
    for pfad in (_KV_FVE, _KV_DREI):
        _kv_pruefe_regeltext(pfad, (_REPO / pfad).read_text(encoding="utf-8"))


def _kv_pruefe_regeltext(pfad, text):
    """Pins des Regel-Tests auf einen Text; eigener Helfer, damit Negativ-Kontrollen im Speicher laufen."""
    gelt, her, n = _kv_teile(text)
    assert n == 1, (pfad, "Herkunfts-Anker muss genau einmal vorkommen", n)
    nach = her.split("\n")[1:]
    assert not any(re.match(r"#|\*\*", z) for z in nach), (pfad, "hinter der Herkunft folgt noch ein Block")
    r = _kv_a_pins(gelt)
    assert r["a1"], (pfad, "a1 Klammer Download/Konto/kein Zugang")
    assert r["a2"], (pfad, "a2 Satz", r.get("a2_satz"))
    assert r["a3"], (pfad, "a3 Alternative", r.get("a3_satz"))
    if pfad == _KV_FVE:
        kern = "kein Grund, auf den Lauf zu verzichten oder ihn zu empfehlen"
        assert gelt.count(kern) == 1, (pfad, "Kernsatz", gelt.count(kern))
        nie = "Die Handgriff-Zeile ist nie ein Ausschlussgrund"
        assert gelt.count(nie) == 1, (pfad, nie, gelt.count(nie))
        titel = re.findall(r"^\* \*\*Ausnahme — der Lauf geht \(noch\) nicht\*\*", gelt, re.M)
        assert len(titel) == 1, (pfad, "Ausnahme-Absatz", len(titel))
        assert gelt.count("vier Ausschlusswege") >= 3, (pfad, gelt.count("vier Ausschlusswege"))
        assert "drei Ausschlusswege" not in gelt, (pfad, "Rueckfall auf drei Ausschlusswege")
        assert re.search(r"belegte[nm]? Schaden", gelt), (pfad, "belegter Schaden")
        assert "(Ausgaben mit Wert und Quelle, oder ein benanntes Risiko mit Quelle)" in gelt, (pfad, "Ausgaben mit Wert und Quelle")
        vierter = re.findall(r"^\* \*\*Vierter Ausschlussweg — harter Fakt mit Quelle\.\*\*.*$", gelt, re.MULTILINE)
        assert len(vierter) == 1, (pfad, "Absatz vierter Ausschlussweg", len(vierter))
        absatz = vierter[0]
        for art in ("Anforderung verfehlt", "Plattform", "Lizenz", "Funktion fehlt", "Lauf kostet Geld"):
            assert "**" + art in absatz, (pfad, "Fakt-Art fett", art)
        for gesperrt in ("Schätzung", "nur ein kleiner Teil", "zusätzliche Abhängigkeit", "Konto oder Zugang"):
            assert gesperrt in absatz, (pfad, "Sperrliste", gesperrt)
        for wort in ("nicht abrufbar", "Kandidat bleibt offen", "gilt nicht für Fakt-Quellen"):
            assert wort in absatz, (pfad, wort)
        vorrang = "Aufwand rechtfertigt keinen Ausschluss"
        assert gelt.count(vorrang) == 1, (pfad, vorrang, gelt.count(vorrang))
        assert gelt.count("Beleg eines harten Fakts") >= 3, (pfad, gelt.count("Beleg eines harten Fakts"))
        weg4 = "(4) ein **harter Fakt mit Quelle**"
        assert gelt.count(weg4) == 1, (pfad, "Wege-Aufzaehlung nur an einer Stelle", gelt.count(weg4))
    else:
        assert "vier Ausschlusswege" in gelt and "WFB-FVE-01" in gelt, (pfad, "Rueckverweis")


def _kv_pruefe_kern(text):
    """Kern-Zeile Fremdloesung: genau einmal, vier Wege, alter Satz weg."""
    zeilen = [z for z in text.split("\n") if z.startswith("- **Fremdlösung vor Eigenbau.**")]
    assert len(zeilen) == 1, ("Kern-Zeile Fremdloesung", len(zeilen))
    z = zeilen[0]
    assert "harten Fakt mit Quelle" in z, "harten Fakt mit Quelle fehlt"
    assert "Aufwand nie ein Grund" in z, "Aufwand nie ein Grund fehlt"
    assert "Messweg + Hans' Wort" not in z, "alter Satz Messweg + Hans' Wort"


def test_kern_fremdloesung_zeile_nennt_vier_wege():
    """AGENTS.md: die Zeile `Fremdlösung vor Eigenbau` nennt den harten Fakt mit Quelle (#3453 W-FVK-3)."""
    _kv_pruefe_kern((_REPO / "AGENTS.md").read_text(encoding="utf-8"))

def test_einwand_zu_knapp_mit_weg_bindet_in_jeder_stufe():
    raw = ("EINWAND: scripts/x.py:12 — zu knapp: Pflichtpruefung fehlt; "
           "die Zielpruefung muss vor dem Schreiben hinzukommen | "
           "KLASSE: Pflichtfrage · Ausloeser: ungepruefte Eingabe · Folge: Ziel verfehlt\n"
           "VERDIKT: NO-GO\n")
    einwaende = gc.extract_einwaende(raw)
    assert len(einwaende) == 1
    assert gc.einwand_klassen(einwaende) == [
        {"klasse": "Pflichtfrage", "klasse_quelle": "pruefer"}]
    for stufe in ("leicht", "mittel", "schwer"):
        f = gc.schwelle_anwenden({"einwaende": einwaende, "verdict": "NO-GO"}, stufe)
        assert f["bindend"] is True, stufe
        assert f["unter_schwelle"] == [], stufe


def test_bauer_frage4_satz_ohne_fuenfte_frage():
    text = gc.PROMPT_PLAN_PFLICHTFRAGEN
    assert "Beantworte alle vier Fragen ausdruecklich:" in text
    block = text.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    nummern = [z[:2] for z in block.splitlines() if z[:1].isdigit() and z[1:3] == ". "]
    assert nummern == ["1.", "2.", "3.", "4."]
    frage4 = block.split("\n4. ", 1)[1]
    for wort in ("Rechnerlast/Zeit", "ergaenzen „zu viel“", "bleibt bindend",
                 "nicht den Ausschluss einer Fremdloesung", "Frage 2/3 unveraendert",
                 "leichteren Weg"):
        assert wort in frage4, wort
    frage23 = block.split("\n2. ", 1)[1].split("\n4. ", 1)[0]
    assert "Aufwand rechtfertigt keinen Ausschluss, harte Fakten tun es." in frage23
    assert "Rechnerlast" not in frage23


@pytest.mark.parametrize('erreichbar', [True, False])
def test_abbruch_pruefung_bricht_fern_auftraege_ab(tmp_path, monkeypatch, capsys, erreichbar):
    """Register-Abbruch und Strg-C in run_adapter: nur die eigenen Fern-Auftraege."""
    import subprocess
    import psutil
    import verteiler
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True,
                   stdin=subprocess.DEVNULL, timeout=60)
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'an': True, 'protokoll_ausgaben': [], 'puls_abstand_s': 0.01}))
    monkeypatch.setenv('KS_VERTEILER_CONFIG', str(config))
    monkeypatch.delenv('KS_VERTEILER_WORKER', raising=False)
    monkeypatch.chdir(tmp_path)
    ordner = tmp_path / '_runtime' / 'verteiler'
    ordner.mkdir(parents=True)
    abgebrochen = []
    eigen = [os.getpid(), psutil.Process().create_time()]

    def lage(_auftrag):
        if not erreichbar:
            raise OSError('Liste weg')
        return {'zustand': 'laeuft', 'rechner': 'r1'}

    monkeypatch.setattr(verteiler, '_liste', lambda: types.SimpleNamespace(
        lage=lage, abbrechen=abgebrochen.append, zuweisungen=lambda _a: []))

    def akte(name, kennung):
        (ordner / (name + '.json')).write_text(json.dumps({
            'auftrag': name, 'ticket_ordner': str(tmp_path), 'zustand': 'offen',
            'puls_abstand_s': 0.01, 'vertreter': [kennung]}),
            encoding='utf-8')

    akte('eigen', eigen)
    akte('fremd', [1, 1.0])
    proc = types.SimpleNamespace(pid=os.getpid())
    register = gc._ProzessRegister(
        popen=lambda *a, **kw: proc,
        kill=lambda _p: gc.adapter_puls.KillErgebnis(True, True, 'attrappe'))
    register.popen_fn_fuer('platz')(['unbenutzt'])
    register.kille_alle()
    err = capsys.readouterr().err
    if erreichbar:
        assert abgebrochen == ['eigen'] and 'Ende bestätigt' in err
    else:
        assert abgebrochen == [] and 'Fern-Auftrag läuft noch' in err
        assert json.loads((ordner / 'eigen.json').read_text(encoding='utf-8'))['zustand'] == 'offen'

    # Direkter Weg ohne Register: Strg-C im Warten.
    akte('eigen', eigen)
    abgebrochen.clear()

    def strg_c(argv, puls_datei, *, popen_fn, kill_fn, **kw):
        popen_fn(argv)  # kill_fn: ganzer Baum statt nur das direkte Kind.
        raise KeyboardInterrupt

    monkeypatch.setattr(gc.adapter_puls, 'warte_beobachtet', strg_c)
    prompt = tmp_path / 'prompt.md'
    prompt.write_text('x', encoding='utf-8')
    with pytest.raises(KeyboardInterrupt):
        gc.run_adapter('claude', 'testmodell', prompt, None, popen_fn=lambda *a, **kw: proc)
    assert abgebrochen == (['eigen'] if erreichbar else [])
    assert ('Ende bestätigt' if erreichbar else 'läuft noch') in capsys.readouterr().err


@pytest.mark.parametrize('grund', ['auftragsliste_nicht_erreichbar', 'auftragsliste_http_fehler'])
def test_liste_nicht_erreichbar_wechselt_pruefer_nicht(grund):
    import eskalation
    finding = {'cli': 'claude', 'model': 'testmodell', 'adapter_exit': 1, 'returncode': None,
               'verdict': None, 'abbruch_grund': grund, 'note': grund,
               'stderr_tail': grund + ': Status 429', 'run_status': 'run_error'}
    assert gc._ist_ersetzbar(finding)[0] is False
    assert gc.ist_anbieter_absage(finding)[0] is False
    report = {'exit_code': gc.EX_RUN_ERROR, 'findings': [finding]}
    ent = eskalation.entscheide({'pruefen_returncode': gc.EX_RUN_ERROR}, report, 'pruefung')
    assert (ent.ziel, ent.achse, ent.abbruch) == ('ende', 'keine', True), ent.grund
    assert grund in ent.grund and not ent.pruefer_override


# --- SYS-RECHNERFREI-01 E3, Audit 3d700bedf602 -------------------------------

import test_audit_code_review as tac  # noqa: E402

werk, issue = tac.werk, tac.issue  # Fixtures der Code-Durchsicht.
_ECHTER_AUDIT_START = gc._audit_start  # Die Datei-Fixture oben schaltet ihn ab.


def test_abbruch_vor_dem_beobachten_beendet_den_vertreter(tmp_path, monkeypatch):
    """Abbruch beim Start der Lese-Threads: erst endet der Baum, dann die Abmeldung."""
    import subprocess
    import verteiler
    monkeypatch.chdir(tmp_path)
    prompt = tmp_path / "prompt.md"
    prompt.write_text("x", encoding="utf-8")
    kinder, abmeldungen = [], []
    echt_popen, echt_start = subprocess.Popen, threading.Thread.start

    def popen(_argv, **kw):
        kinder.append(echt_popen([sys.executable, "-c", "import time; time.sleep(60)"], **kw))
        return kinder[-1]

    def start(_thread):
        monkeypatch.setattr(threading.Thread, "start", echt_start)  # nur der erste Start
        raise KeyboardInterrupt

    def abmelden(prozesse, ordner=None):
        try:
            kinder[0].wait(timeout=10)  # Test-Schutz; ohne Baum-Ende laeuft das Kind weiter.
        except subprocess.TimeoutExpired:
            abmeldungen.append("lebt")
        else:
            abmeldungen.append("tot")

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "kennung_falls_aktiv", lambda _p: [1, 2.0])
    monkeypatch.setattr(verteiler, "vertreter_abbrechen_und_melden", abmelden)
    try:
        monkeypatch.setattr(threading.Thread, "start", start)
        with pytest.raises(KeyboardInterrupt):
            gc.run_adapter("claude", "testmodell", prompt, None, popen_fn=popen)
        assert abmeldungen == ["tot"]
    finally:
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=60)


@pytest.mark.parametrize("weg", ["pruefung", "bau"])
def test_beendetes_kind_mit_nachkommen_wird_gemeldet(tmp_path, monkeypatch, capsys, weg):
    """Die Huelle ist beim Abbruch schon beendet: das belegt nicht ihre Nachkommen."""
    import subprocess
    import build
    import verteiler
    monkeypatch.chdir(tmp_path)
    prompt = tmp_path / "prompt.md"
    prompt.write_text("x", encoding="utf-8")
    kinder = []
    echt_popen = subprocess.Popen

    def huelle(_argv, **kw):
        kinder.append(echt_popen([sys.executable, "-c", "pass"], **kw))
        return kinder[-1]

    def abbruch_nach_ende(argv, puls_datei, *, popen_fn, **kw):
        popen_fn(argv, stdin=subprocess.DEVNULL)
        kinder[-1].wait(timeout=60)  # Test-Schutz; die Huelle endet sofort.
        raise KeyboardInterrupt

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "kennung_falls_aktiv", lambda _p: [1, 2.0])
    monkeypatch.setattr(verteiler, "vertreter_abbrechen_und_melden", lambda *a, **kw: [])
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", abbruch_nach_ende)
    with pytest.raises(KeyboardInterrupt):
        if weg == "pruefung":
            gc.run_adapter("claude", "testmodell", prompt, None, popen_fn=huelle)
        else:
            # Ohne Windows-Job belegt nichts das Ende der Nachkommen.
            def ohne_job():
                raise OSError("kein Job")
            monkeypatch.setattr(build, "_bau_job", ohne_job)
            monkeypatch.setattr(build.lastsicht, "starte",
                                lambda _popen, argv, **kw: huelle(argv, **kw))
            build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
    assert kinder[0].poll() == 0
    assert capsys.readouterr().err.count("unbest\u00e4tigt") == 1


@pytest.mark.parametrize("pruefer,ende,grund,erwartet", [
    ("GO", 3, "Geheimnis-Treffer: x.py", "EX_SECRET"),
    ("GO", 1, "auftragsliste_nicht_erreichbar: weg", "EX_RUN_ERROR"),
    ("NO-GO", 1, "auftragsliste_nicht_erreichbar: weg", "EX_NO_GO")])
def test_stoerung_und_geheimnis_erst_im_abschluss_bleiben_erhalten(
        werk, issue, monkeypatch, capsys, pruefer, ende, grund, erwartet):
    repo, _ = werk
    echt = tac.cr.pruefen
    monkeypatch.setattr(gc, "_audit_start", _ECHTER_AUDIT_START)
    tac._gc_grenzen(monkeypatch, issue, pruefer, "erfolgreich")
    aufrufe = tac._durchsicht_endet_mit(monkeypatch, echt, ende, grund)
    # Die Quelle entsteht erst in abschliessen().
    monkeypatch.setattr(tac.cr.AuditLauf, "gegenpruefen", lambda self, *a, **kw: None)
    code = gc.cmd_check(tac._war8_args(repo))
    report = json.loads(capsys.readouterr().out)
    assert code == getattr(gc, erwartet) and len(aufrufe) == 1
    assert report.get("abbruch_grund") == (None if ende == 3 else "auftragsliste_nicht_erreichbar")
    assert not any(schritt["abgeschlossen"] for schritt in issue[1])


@pytest.mark.parametrize("fehler", [OSError, KeyboardInterrupt])
@pytest.mark.parametrize("weg", ["register", "bau", "bau_fehlerergebnis", "praxis", "aus"])
def test_aufraeumfehler_verdraengt_die_ursache_nicht(tmp_path, monkeypatch, capsys, weg, fehler):
    """Scheitert das oertliche Aufraeumen, zaehlt weiter die Ursache; die Abmeldung laeuft."""
    import subprocess
    import build
    import verteiler
    monkeypatch.chdir(tmp_path)
    an = weg != "aus"
    abgemeldet, kinder = [], []
    echt_popen, echt_start = subprocess.Popen, threading.Thread.start
    ursache = (OSError if weg == "bau_fehlerergebnis" else RuntimeError)("Ursache")

    def scheitern(*_a, **_kw):
        raise fehler("Aufraeumen")

    def abmelden(prozesse, ordner=None):
        abgemeldet.append(list(prozesse))
        return []

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: an)
    monkeypatch.setattr(verteiler, "kennung_falls_aktiv", lambda _p: [1, 2.0] if an else None)
    monkeypatch.setattr(verteiler, "vertreter_abbrechen_und_melden", abmelden)
    attrappe = types.SimpleNamespace(pid=os.getpid())
    register = gc._ProzessRegister(popen=lambda *a, **kw: attrappe)
    monkeypatch.setattr(register, "_kill_gepruef", scheitern)

    class Gemerkt(echt_popen):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            kinder.append(self)

    def erster_thread(_thread):
        monkeypatch.setattr(threading.Thread, "start", echt_start)
        raise ursache

    def ohne_job():
        raise OSError("kein Job")

    def warten(argv, puls_datei, *, popen_fn, **kw):
        popen_fn(argv, stdin=subprocess.DEVNULL)
        raise ursache

    def abbruch_im_register():
        register.popen_fn_fuer("a")(["attrappe"])
        register.popen_fn_fuer("b")(["attrappe"])
        try:
            raise ursache
        except BaseException:
            offen = register.kille_alle()[2]
            assert [k for k, _ in offen] == ["a", "b"], "nicht beendet = offen"
            raise

    try:
        if weg in ("register", "aus"):
            # Ausgeschaltet: wie ohne Verteiler reist der Fehler des Aufraeumens.
            with pytest.raises(RuntimeError if an else fehler):
                abbruch_im_register()
        elif weg.startswith("bau"):
            monkeypatch.setattr(build, "_bau_job", ohne_job)
            monkeypatch.setattr(build.lastsicht, "starte", lambda *a, **kw: attrappe)
            monkeypatch.setattr(build, "_bau_aufraeumen", scheitern)
            monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warten)
            if weg == "bau":
                with pytest.raises(RuntimeError) as info:
                    build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
                assert info.value is ursache
            elif fehler is KeyboardInterrupt and an:
                # Der Ergebnis-Weg reicht keine Ausnahme weiter: das Strg-C bleibt.
                with pytest.raises(KeyboardInterrupt):
                    build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
            else:
                res = build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
                assert (res["adapter_exit"], res["error"]) == (1, "Ursache")
        else:
            from scripts import praxis_lauf as pl
            monkeypatch.setattr(subprocess, "Popen", Gemerkt)
            monkeypatch.setattr(threading.Thread, "start", erster_thread)
            monkeypatch.setattr(pl, "kill_baum", scheitern)
            with pytest.raises(RuntimeError) as info:
                pl.fuehre_schritt(pl.Schritt("x", [sys.executable, "-c",
                                                   "import time; time.sleep(60)"]))
            assert info.value is ursache
        assert [a for a in abgemeldet if any(a)] == ([[[1, 2.0]] * (2 if weg == "register" else 1)]
                                                     if an else [])
        assert capsys.readouterr().err.count("unbest\u00e4tigt") == (1 if an else 0)
    finally:
        monkeypatch.setattr(subprocess, "Popen", echt_popen)
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=60)


@pytest.mark.parametrize("weg", ["register", "spaetstarter", "register_erneut", "bau", "praxis"])
def test_zweites_strg_c_verhindert_die_fern_abmeldung_nicht(tmp_path, monkeypatch, capsys, weg):
    """Bricht ein zweites Strg-C das oertliche Aufraeumen ab, reist die Abmeldung trotzdem."""
    import subprocess
    import build
    import verteiler
    monkeypatch.chdir(tmp_path)
    abgemeldet, kinder = [], []
    echt_popen, echt_start = subprocess.Popen, threading.Thread.start

    erste = KeyboardInterrupt("erste")

    def strg_c(*_a, **_kw):
        raise KeyboardInterrupt("zweite")

    def abmelden(prozesse, ordner=None):
        abgemeldet.append(list(prozesse))
        if weg == "register_erneut" and len(abgemeldet) == 1:
            raise KeyboardInterrupt  # Abbruch, bevor die Abmeldung gelaufen ist.
        return []

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "kennung_falls_aktiv", lambda _p: [1, 2.0])
    monkeypatch.setattr(verteiler, "vertreter_abbrechen_und_melden", abmelden)
    attrappe = types.SimpleNamespace(pid=os.getpid())
    tot = gc.adapter_puls.KillErgebnis(True, True, "attrappe")
    register = gc._ProzessRegister(popen=lambda *a, **kw: attrappe,
                                   kill=(lambda _p: tot) if weg == "register_erneut" else strg_c)

    class Gemerkt(echt_popen):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            kinder.append(self)

    def erster_thread(_thread):
        monkeypatch.setattr(threading.Thread, "start", echt_start)
        raise erste

    def ohne_job():
        raise OSError("kein Job")

    try:
        with pytest.raises(KeyboardInterrupt) as info:
            if weg == "register_erneut":
                register.popen_fn_fuer("platz")(["attrappe"])
                register.kille_alle()
            elif weg == "register":
                register.popen_fn_fuer("platz")(["attrappe"])
                try:
                    raise erste
                except BaseException:
                    assert [k for k, _ in register.kille_alle()[2]] == ["platz"]
                    raise
            elif weg == "spaetstarter":
                try:
                    raise erste
                except BaseException:
                    register.kille_alle()
                    assert register.popen_fn_fuer("platz")(["attrappe"]) is attrappe
                    raise
            elif weg == "bau":
                def warten(argv, puls_datei, *, popen_fn, **kw):
                    popen_fn(argv, stdin=subprocess.DEVNULL)
                    raise erste
                monkeypatch.setattr(build, "_bau_job", ohne_job)
                monkeypatch.setattr(build.lastsicht, "starte", lambda *a, **kw: attrappe)
                monkeypatch.setattr(build, "_bau_aufraeumen", strg_c)
                monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warten)
                build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
            else:
                from scripts import praxis_lauf as pl
                monkeypatch.setattr(subprocess, "Popen", Gemerkt)
                monkeypatch.setattr(threading.Thread, "start", erster_thread)
                monkeypatch.setattr(pl, "kill_baum", strg_c)
                pl.fuehre_schritt(pl.Schritt("x", [sys.executable, "-c",
                                                   "import time; time.sleep(60)"]))
        if weg != "register_erneut":
            assert info.value is erste
        if weg == "register_erneut":
            register.austragen("platz")  # Der Worker ist inzwischen fertig.
            register.kille_alle()
            register.kille_alle()  # Abgemeldet: die Kennung ist jetzt frei.
            assert abgemeldet[:2] == [[[1, 2.0]], [[1, 2.0]]]
            assert not any(abgemeldet[2:])
        else:
            assert [a for a in abgemeldet if any(a)] == [[[1, 2.0]]]
            assert capsys.readouterr().err.count("unbest\u00e4tigt") == 1
    finally:
        monkeypatch.setattr(subprocess, "Popen", echt_popen)
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=60)
