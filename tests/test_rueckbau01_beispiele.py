"""Beispiel-Tests der Rueckbau-Welle (Plan: Papier-Ordner des Tickets 1123).

Je ausfuehrbares Beispiel, das nach E1 und E2 erfuellbar ist (2, 4, 5, 7, 8, 9, 10), ein Test auf den
Endzustand. Beispiel 3 prueft der Pruefer von Hand, Beispiel 13 gehoert zur Gesamt-Abnahme nach E3/E5.
Vor dem Bau sind die Tests zu 2, 4, 7, 8, 9 rot; 5 und 10 sind schon heute gruen und halten den Ist-Stand.
Das Produktwort steht hier nur zusammengesetzt, damit diese Datei Beispiel 9 nicht selbst verletzt;
gesucht wird mit `-i`.
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402

PRODUKT = "paper" + "clip"
WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Beispiele pruefen den echten Repo-Stand per git grep, ohne Kindprozess nicht messbar",
    zustaendig="Mini ticket-1123",
)


def _lauf(args, **kw):
    return subprocess.run(args, cwd=WURZEL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw, **verborgen_kwargs())


def _git_grep(optionen, pfade):
    lauf = _lauf(["git", "grep"] + optionen + ["-i", PRODUKT, "--"] + pfade)
    assert lauf.returncode in (0, 1), lauf.stderr
    return [z for z in lauf.stdout.splitlines() if z.strip()]


def test_beispiel_2_kern_und_regeln_leer():
    treffer = _git_grep(["-n"], ["AGENTS.md", "regeln", ":(exclude)regeln/_archive",
                                 ".opencode", ".claude", "agents"])
    assert treffer == []


def test_beispiel_4_wegweiser_unveraendert_ohne_verschobene_regel():
    erzeugen = _lauf([sys.executable, "scripts/regeln_index.py", "erzeugen"])
    assert erzeugen.returncode == 0, erzeugen.stderr
    status = _lauf(["git", "status", "--porcelain", "--", "regeln/_wegweiser"])
    assert status.stdout.strip() == ""
    regel = "regel_" + PRODUKT + "_weg_hans_wort"
    for pfad in ("regeln/_wegweiser", "scripts/regeln_lookup.json"):
        treffer = _lauf(["git", "grep", "-n", "-i", regel, "--", pfad])
        assert treffer.stdout.strip() == "", treffer.stdout


def test_beispiel_7_fremder_dach_ordner_ohne_ticketnummer(tmp_path):
    sys.path.insert(0, WURZEL)
    from scripts import set_schalter as ss
    ort = tmp_path / ("." + PRODUKT) / "worktrees" / "ticket" / "1552-x"
    ort.mkdir(parents=True)
    assert ss.ticket_kennung_aus_cwd(str(ort) + os.sep) is None
    with pytest.raises(ValueError, match="keine Ticketnummer im Arbeitsordner"):
        ss.lies_weg(None, cwd=str(ort))


def test_beispiel_8_rest_im_code_nur_pruef_runden():
    treffer = _git_grep(["-n"], ["scripts", ".opencode", "docs/tech"])
    assert len(treffer) == 1, treffer
    # W13 E8a (#5171): Inhalt statt Zeilennummer, neue Zeilen darueber verschieben den Kommentar.
    pfad, _zeile, text = treffer[0].split(":", 2)
    assert pfad == "scripts/pruef_runden.py", treffer
    assert text.strip() == "# GRAPH-PFLEGE FGH, HELFER-FREIGABE, " + PRODUKT.upper() + "-AQ W6REST.", treffer


def test_beispiel_10_heim_bleibt_fremdes_home_wird_ersetzt(monkeypatch, tmp_path):
    lauf = _lauf([sys.executable, "-m", "pytest", "-q", "tests/test_clean_child_env.py"])
    assert lauf.returncode == 0, lauf.stdout[-2000:]
    import types
    sys.path.insert(0, WURZEL)
    from scripts import clean_child_env as cce
    konto = tmp_path / "konto"
    konto.mkdir()
    monkeypatch.setattr(cce, "os", types.SimpleNamespace(**{**vars(cce.os), "name": "posix"}))
    monkeypatch.setattr(cce, "_konto_home", lambda: konto)
    out = cce.clean_child_env(base={"HOME": "/tmp/fremd-home-x", "PATH": "/bin"})
    assert out["HOME"] == str(konto)
