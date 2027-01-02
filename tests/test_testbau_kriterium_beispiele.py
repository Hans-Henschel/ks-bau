# -*- coding: utf-8 -*-
"""SYS-TESTBAU-01 W-TESTBAU-KRITERIUM-1 (#1021) - abgenommene Beispiele 5-8 als Tests.

Black-box gegen ``scripts/testgate_klassen.py schwer`` (im Prozess ueber ``tk.main``) und
``scripts/schwer_messung.py``. Geschrieben vom Test-Schreiber (WFB-BEISPIELE-01); der Bauer
aendert diese Datei nicht. Richtlinie ``regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md``: nur ``tmp_path`` (H5), kein
Kindprozess, kein git, kein ``sleep`` - die Pruefung liest per ``ast`` und ``--geaendert``.
Die Logik darunter steht in ``tests/test_testgate_klassen_schwer.py``.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import testgate_klassen as tk  # noqa: E402

GUT = ('warum_nicht_leichter="echter git-Ablauf ist der Pruefgegenstand", '
       'zustaendig="SYS-TESTBAU-01"')
ROH = "import subprocess\n\n\ndef test_a():\n    subprocess.run(['x'])\n"
MIT = "import pytest\nimport subprocess\npytestmark = pytest.mark.schwer(%s)\n\n\n" \
      "def test_a():\n    subprocess.run(['x'])\n" % GUT
SAUBER = "def test_s():\n    assert 1 + 1 == 2\n"
LANG = "def test_langsam():\n    assert True\n"


def _datei(root: Path, rel: str, text: str) -> str:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return rel


def _stand(pfad: Path, tests: dict) -> Path:
    stand = {"format": 1, "erstellt": datetime.now(timezone.utc).isoformat(),
             "status": "gemessen", "grund": "Probe", "grenze_s": 10.0, "fenster_groesse": 5,
             "laeufe": [str(i) for i in range(10)], "tests": tests}
    pfad.write_text(json.dumps(stand), encoding="utf-8")
    return pfad


def _lauf(capsys, root: Path, geaendert: list[str], stand: Path | None = None):
    argv = ["schwer", "--repo", str(root)]
    for rel in geaendert:
        argv += ["--geaendert", rel]
    if stand is not None:
        argv += ["--stand", str(stand)]
    code = tk.main(argv)
    return code, capsys.readouterr().out


def test_beispiel_5_neue_testdatei_startet_programm_ohne_begruendung_haelt_an(
        tmp_path, capsys):
    """Beispiel 5 (1. Haelfte): Gegeben eine neue Testdatei startet ein Programm und
    traegt keine Begruendung, wenn die Arbeit gelandet werden soll, dann nennt die
    Pruefung Datei und fehlende Angabe und haelt an."""
    rel = _datei(tmp_path, "tests/test_neu.py", ROH)
    code, aus = _lauf(capsys, tmp_path, [rel])
    assert code == 2, "Beispiel 5: ohne Begruendung muss die Pruefung anhalten (Exit 2)\n" + aus
    zeilen = [z for z in aus.splitlines() if rel in z and "!" in z]
    assert zeilen, "Beispiel 5: die Datei wird nicht als Befund genannt\n" + aus
    assert "warum_nicht_leichter" in zeilen[0] and "zustaendig" in zeilen[0], (
        "Beispiel 5: die fehlende Angabe wird nicht genannt\n" + aus)


def test_beispiel_5_mit_begruendung_laeuft_die_pruefung_durch(tmp_path, capsys):
    """Beispiel 5 (2. Haelfte): ... mit Begruendung laeuft sie durch."""
    rel = _datei(tmp_path, "tests/test_neu.py", MIT)
    code, aus = _lauf(capsys, tmp_path, [rel])
    assert code == 0, "Beispiel 5: mit Begruendung muss die Pruefung durchlaufen\n" + aus
    assert "! tests/test_neu.py" not in aus


def test_beispiel_6_ein_fenster_ohne_begruendung_bleibt_hinweis(tmp_path, capsys):
    """Beispiel 6 (1. Haelfte): Gegeben ein Test ohne Begruendung liegt in nur einem
    Messfenster ueber der Grenze, wenn eine Arbeit seine Datei aendert, dann bleibt es
    bei einem Hinweis."""
    rel = _datei(tmp_path, "tests/test_lang.py", LANG)
    kennung = "%s::test_langsam" % rel
    stand = _stand(tmp_path / "stand.json", {kennung: [14.0, 3.0]})
    code, aus = _lauf(capsys, tmp_path, [rel], stand)
    assert code == 0, "Beispiel 6: nur ein Fenster darf nicht rot werden\n" + aus
    hinweise = [z for z in aus.splitlines() if "HINWEIS" in z and kennung in z]
    assert hinweise and "nur in einem Messfenster" in hinweise[0], (
        "Beispiel 6: der Hinweis fehlt\n" + aus)


def test_beispiel_6_zwei_fenster_in_folge_ohne_begruendung_wird_rot(tmp_path, capsys):
    """Beispiel 6 (2. Haelfte): ... erst nach zwei Fenstern in Folge wird diese Arbeit
    rot."""
    rel = _datei(tmp_path, "tests/test_lang.py", LANG)
    stand = _stand(tmp_path / "stand.json", {"%s::test_langsam" % rel: [14.0, 12.0]})
    code, aus = _lauf(capsys, tmp_path, [rel], stand)
    assert code == 2, "Beispiel 6: zwei Fenster in Folge muessen rot werden\n" + aus
    zeilen = [z for z in aus.splitlines() if rel in z and "!" in z]
    assert zeilen and "warum_nicht_leichter" in zeilen[0], (
        "Beispiel 6: Datei oder fehlende Angabe nicht genannt\n" + aus)


def test_beispiel_7_gerissene_datei_ausserhalb_des_diffs_bleibt_gruen_mit_hinweis(
        tmp_path, capsys):
    """Beispiel 7: Gegeben eine Testdatei hat das Kriterium gerissen, wenn eine Arbeit
    landet, die diese Datei nicht anfasst, dann bleibt diese Arbeit gruen, und der
    Hinweis nennt die Datei."""
    rot = _datei(tmp_path, "tests/test_rot.py", LANG)
    eigen = _datei(tmp_path, "tests/test_eigen.py", SAUBER)
    stand = _stand(tmp_path / "stand.json", {"%s::test_langsam" % rot: [15.0, 13.0]})
    code, aus = _lauf(capsys, tmp_path, [eigen], stand)
    assert code == 0, "Beispiel 7: fremde gerissene Datei darf die Arbeit nicht rot machen\n" + aus
    hinweise = [z for z in aus.splitlines() if "HINWEIS" in z and rot in z]
    assert hinweise, "Beispiel 7: der Hinweis nennt die Datei nicht\n" + aus
    assert "Datei nicht im eigenen Diff, blockiert nicht" in hinweise[0]


def test_beispiel_8_kein_messstand_prozess_pruefung_laeuft_weiter(tmp_path, capsys):
    """Beispiel 8 (Prozess-Pruefung): Gegeben es liegt gerade kein Messstand vor, wenn der
    Merge-Lauf prueft, dann laeuft die Pruefung auf gestartete Programme weiter."""
    rel = _datei(tmp_path, "tests/test_neu.py", ROH)
    code, aus = _lauf(capsys, tmp_path, [rel], tmp_path / "fehlt.json")
    assert "kein Messstand" in aus, "Beispiel 8: 'kein Messstand' wird nicht gemeldet\n" + aus
    assert code == 2, "Beispiel 8: ohne Messstand muss die Prozess-Pruefung weiter wirken\n" + aus
    assert any(rel in z and "!" in z for z in aus.splitlines())


def test_beispiel_8_kein_messstand_meldet_und_blockiert_nichts(tmp_path, capsys):
    """Beispiel 8 (Zeit-Pruefung): ... die Zeit-Pruefung meldet "kein Messstand" und
    blockiert nichts."""
    rel = _datei(tmp_path, "tests/test_eigen.py", SAUBER)
    code, aus = _lauf(capsys, tmp_path, [rel])          # gar kein --stand
    assert code == 0, "Beispiel 8: ohne Messstand darf nichts blockieren\n" + aus
    zeile = [z for z in aus.splitlines() if z.startswith("Zeit-Pruefung")]
    assert zeile and "kein Messstand" in zeile[0] and "blockiert nichts" in zeile[0], aus
