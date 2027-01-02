# -*- coding: utf-8 -*-
"""B5: `--ausfuehren` vom Auftrag-Kopf durch den Starter an das feste Skript.

Routinen-Pfad `orte-raeumen` mit Fake-Aussen (Git-Naht ersetzt); die Kindprozesse laufen
nie echt: `ws._lauf` ist ein Fake, der die argv mitschreibt (Vorbild: tests/test_worker_start.py
test_stand_vor_skript_und_argv). Kein echtes git/gh/orca, kein echter Orca-Wecker-Lauf.
"""

# Rückverfolgung: test_b5_starter_reicht_ausfuehren_aus_kopf | docs/worker/orte-raeumen.md letzter Absatz | „einem Weg, `--ausfuehren` vom Starter an das Skript durchzureichen; den hat der Starter heute nicht“

import datetime
import json
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402

HEUTE = datetime.date(2026, 11, 13)
SKRIPT_AUS = {"routine": "orte-raeumen", "uebersprungen": [], "melden": [], "warnungen": [],
              "geraeumt": []}


def _auftrag(ausfuehren):
    """Auftrag-Kopf fuer `orte-raeumen`; `ausfuehren` = neuer Schlüssel (Muster `urteile: ja`)."""
    kopf = "---\nroutine: orte-raeumen\nskript: scripts/worker_orte_raeumen.py\nmodell: nein\n"
    if ausfuehren:
        kopf += "ausfuehren: ja\n"
    return kopf + "---\nLies die Ausgabe und schreibe den Bericht.\n"


class FakeStart(ws.Aussen):
    """Git-Naht ersetzt (Kopf aus `origin/main`, Stand); der Rest bleibt echt ohne Kinder."""

    def __init__(self, root, auftrag):
        super().__init__(root)
        self.auftrag = auftrag

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            return self.auftrag
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)


@pytest.fixture
def ort(tmp_path):
    """Ein 'Hauptordner' mit .git, Starter und festem Skript der Routine orte-raeumen."""
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / "worker_orte_raeumen.py").write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    return main


def _start(ort, auftrag, monkeypatch, nur_pruefen=False):
    argv = []

    def lauf_fake(args, cwd, eingabe=None, *, env=None):
        argv.append(list(args))
        return subprocess.CompletedProcess(args, 0, json.dumps(SKRIPT_AUS), "")

    monkeypatch.setattr(ws, "_lauf", lauf_fake)
    fake = FakeStart(ort, auftrag)
    rc = ws.starten("orte-raeumen", False, root=ort, main_root=ort, aussen=fake,
                    heute=HEUTE, ausgabe=lambda zeile: None, nur_pruefen=nur_pruefen)
    return rc, argv


def test_b5_starter_reicht_ausfuehren_aus_kopf(ort, monkeypatch):
    # Fehler: der Starter haengt nur --json an (Befund 2: festes_skript() kann --ausfuehren
    # nicht durchreichen); ein Kopf `ausfuehren: ja` wird ignoriert.
    # a) Kopf `ausfuehren: ja`, Normallauf -> --ausfuehren in argv
    rc, argv = _start(ort, _auftrag(True), monkeypatch)
    assert rc == 0 and len(argv) == 1
    assert "--ausfuehren" in argv[0]                     # RED heute (fehlendes --ausfuehren)
    assert "--nur-pruefen" not in argv[0]
    # b) ohne Kopf -> nie
    rc, argv = _start(ort, _auftrag(False), monkeypatch)
    assert rc == 0 and "--ausfuehren" not in argv[0]
    # c) Kopf ja + nur_pruefen -> nie
    rc, argv = _start(ort, _auftrag(True), monkeypatch, nur_pruefen=True)
    assert rc == 0 and "--nur-pruefen" in argv[0] and "--ausfuehren" not in argv[0]
    # Schnittstelle am festen Skript (ausfuehren=False als Parameter):
    argv2 = []
    monkeypatch.setattr(ws, "_lauf", lambda args, cwd, eingabe=None, env=None:
                        argv2.append(list(args)) or
                        subprocess.CompletedProcess(args, 0, json.dumps(SKRIPT_AUS), ""))
    ws.Aussen(ort).festes_skript(ort / "scripts" / "worker_orte_raeumen.py", False, ausfuehren=True)
    assert "--ausfuehren" in argv2[0]                    # RED heute (TypeError: kein Parameter)
