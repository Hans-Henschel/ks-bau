"""Beispiel-Tests der Welle SYS-PCLAST-01 GL-2e (#2860): Rangfolge im Code, Helfer Rang 2.

Quelle: Abschnitt "Beispiele zur Abnahme" in
BAUPLAN_SYS-PCLAST-01_GL-2e.md
(Beispiele 1, 2, 3, 4, 6; Beispiel 5 braucht den geaenderten Hook in einer von Hans
gestarteten Sitzung und ist erst nach seinem Go zu E3 pruefbar: kein Test).

WICHTIG: Diese Datei ist VOR dem Bau geschrieben und prueft das Soll NACH dem Bau.
Vor dem Bau ist sie erwartet rot (der Helfer gilt noch als nie gebremst, Tabelle in alter
Nummerierung, Burst-Reste noch im Code). Der Bauer aendert diese Datei nicht.

Keine echte CPU-Last und keine echte Wartezeit: Messung und Uhr werden wie in
tests/test_startkoordination_scharf.py an der Systemgrenze ersetzt (``messer``,
``sk.time``); Dateisperre und Entscheidungskette laufen echt auf einem Wegwerf-Ordner.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import startkoordination as sk

REPO = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 3 prueft die Weiche so, wie der Workflow sie ruft (Kommandozeile ueber die Prozessgrenze), Beispiel 4 braucht ein echtes git grep ueber den Quellbaum; beides sind Kindprozesse",
    zustaendig="SYS-PCLAST-01 #2860",
)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    for name in ("KS_START_KOORDINATION", "KS_TOR_TEXTFILE_DIR", "RUNNER_NAME", "KS_START_VORRANG",
                 "KS_" + "START_" + "BUCHUNG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    monkeypatch.setattr(sk, "messen", lambda: 10.0)
    zeit = [1000.0]
    pausen = []

    def schlafen(sekunden):
        pausen.append(sekunden)
        zeit[0] += sekunden

    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: zeit[0], sleep=schlafen))
    return tmp_path, zeit, pausen


def _ereignisse(verz):
    zeilen = [json.loads(z) for z in (verz / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z.get("ereignis", "einlass") == "einlass"]


def _wartender(verz, nr, stelle):
    """Wartender Eintrag wie ihn ``anfragen`` anlegt (echte Prozess-ID, Rang aus der Tabelle)."""
    eigen = {"nr": nr, "stelle": stelle, "set": f"gl2e-{nr}", "zustand": "wartet",
             "eintritt": sk.time.time(), **sk._ident(), "rang": sk._rang(stelle),
             "vorgriff": sk._vorgriff(stelle), "vorrang": "", "buchung": "normal"}  # Altfeld, nach dem Bau ungelesen
    sk._atomar(sk._nr_pfad(verz, nr), json.dumps(eigen))
    return eigen


def test_beispiel_1_helfer_wartet_bei_85_prozent_vor_landen(welt):
    """Bei 85 % stehen Helfer (Rang 2) und Landen (Rang 3) in der Reihe, der Helfer vorn."""
    verz, _, _ = welt
    landen = _wartender(verz, 1, "landen")   # fragt zuerst an
    helfer = _wartender(verz, 2, "helfer")   # fragt danach an
    assert (landen["rang"], helfer["rang"]) == (3, 2)

    assert sk._zyklus(verz, 1, landen, 80.0, 75.0, lambda: 85.0, {})[1] == "nicht_vorne"
    assert sk._zyklus(verz, 2, helfer, 80.0, 75.0, lambda: 85.0, {}) == (1, "grenze", 85.0)

    wartend = sk.status()["wartend"]
    assert [(w["stelle"], w["platz"], w["rang"]) for w in wartend] == [("helfer", 1, 2), ("landen", 2, 3)]

    # Last faellt unter 80 % minus Vorgriff: zuerst der Helfer, danach Landen.
    assert sk._zyklus(verz, 1, landen, 80.0, 75.0, lambda: 40.0, {})[1] == "nicht_vorne"
    assert sk._zyklus(verz, 2, helfer, 80.0, 75.0, lambda: 40.0, {}).grund == "frei"
    assert sk._zyklus(verz, 1, landen, 80.0, 75.0, lambda: 40.0, {}).grund == "frei"
    assert [z["stelle"] for z in _ereignisse(verz)] == ["helfer", "landen"]


def test_beispiel_2_helfer_startet_bei_50_prozent_sofort_ohne_pause(welt):
    """Bei 50 %, leerer Schlange und ohne gebuchte Vorgriffe: sofort, Grund frei, keine Pause."""
    verz, _, pausen = welt
    t = sk.anfragen("helfer", "gl2e", messer=lambda: 50.0)
    assert t.grund == "frei" and t.wartezeit == 0 and pausen == []
    z = _ereignisse(verz)[-1]
    assert z["stelle"] == "helfer" and z["rang"] == 2
    assert z["gebucht_prozentpunkte"] == pytest.approx(70 / 24)  # 0,7 Kerne von 24
    sk.freigeben(t)

    # auch nach einem Einlass davor (Bau, Rang 5) keine Einschwing-Pause fuer den Helfer
    davor = sk.anfragen("build", "gl2e-davor", messer=lambda: 10.0)
    t2 = sk.anfragen("helfer", "gl2e", messer=lambda: 50.0)
    assert t2.grund == "frei" and t2.wartezeit == 0 and pausen == []
    sk.freigeben(t2)
    sk.freigeben(davor)


def test_beispiel_3_weiche_waehlt_lokal_oder_github_und_ci_ist_rang_6():
    """Weiche bei 30 % lokal, bei 60 % GitHub; nur der lokale Weg fragt als ``ci`` (Rang 6) an."""
    def weg(last):
        env = dict(os.environ, KS_LAST_ZUSTAND="gelesen", KS_LAST_PROZENT=str(last),
                   KS_HOSTED_SPERRE="frei", KS_TEST_WEG="auto")
        env.pop("GITHUB_OUTPUT", None)
        env.pop("GITHUB_STEP_SUMMARY", None)
        p = subprocess.run([sys.executable, "-X", "utf8", "scripts/ci_testweg.py", "vortest-waehlen"],
                           cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        zeilen = [z for z in p.stdout.splitlines() if z.startswith("weg=")]
        assert p.returncode == 0 and zeilen, (p.returncode, p.stdout, p.stderr)
        return zeilen[0]

    assert weg(30) == "weg=lokal"
    assert weg(60) == "weg=github"
    assert sk.RANG_JE_STELLE["ci"] == 6 and sk.RANG_JE_STELLE["graph_pytest"] == 6
    quelle = (REPO / "scripts" / "ci_testweg.py").read_text(encoding="utf-8")
    assert "startkoordination" not in quelle  # der GitHub-Weg fragt nie an, die Weiche wartet nicht


def test_beispiel_4_keine_burst_reste_und_kein_nie_gebremst_im_quelltext():
    """Kein Treffer ausserhalb des Archivs; die Suchwoerter stehen hier nur zusammengesetzt."""
    woerter = ["KS_" + "START_" + "BUCHUNG", "burst_" + "buchung", "ENV_" + "BUCHUNG",
               "BUCHUN" + "GEN", "NIE_" + "GEBREMST"]
    cmd = ["git", "grep", "-n", "-w", "-I", "-F"]
    for w in woerter:
        cmd += ["-e", w]
    cmd += ["--", "scripts", "tests", "tools", "docs/tech"]
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode in (0, 1), p.stderr
    treffer = [z for z in p.stdout.splitlines() if z.strip()]
    assert treffer == [], "\n".join(treffer)


def test_beispiel_6_helfer_einlass_setzt_marke_bau_wartet_landen_nicht(welt):
    """Nach einem Helfer-Einlass wartet Bau (Rang 5) 75 s bei 55 % Last, Landen (Rang 3) nicht."""
    verz, _, pausen = welt
    helfer = sk.anfragen("helfer", "gl2e", messer=lambda: 10.0)
    assert helfer.grund == "frei"

    landen = sk.anfragen("landen", "gl2e", messer=lambda: 55.0)
    assert landen.grund == "frei" and landen.wartezeit == 0 and pausen == []

    bau = sk.anfragen("build", "gl2e", messer=lambda: 55.0)
    assert bau.grund == "frei" and bau.wartezeit == 75
    assert _ereignisse(verz)[-1]["warte_gruende"] == {"einschwingen": 5}
    for t in (bau, landen, helfer):
        sk.freigeben(t)
