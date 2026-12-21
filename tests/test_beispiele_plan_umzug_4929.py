"""Ticket #4929: Der Beispiel-Vergleich von `landen` folgt einem Plan-Umzug im Zweig.

Fehler, den diese Tests fangen: Nach dem Umzug-Commit (Plan alt -> Archiv) meldet der
naechste Lauf von `_beispiele_pruefen` den Block des ALTEN Pfads als fehlend
("Block mit Ziffer ... fehlt"), auch nach Revert des Umzugs oder bei Ketten A->B->C.
Aufruf ueber den Einstieg von `landen`: `ts._beispiele_pruefen(r, None, nr, schreiben=False)`.
Wegwerf-Repos nur in tmp_path (H5), kein skip/xfail (H8).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import test_ticket_sitzung as tts

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=("Umzug, Revert und Kette im Zweig brauchen echte git-Kindprozesse "
                          "(Commits, mv, revert); ohne echten Verlauf prueft der Test den Fehler nicht"),
    zustaendig="ticket-4929",
)

PLAN = "docs/BAUPLAN_K.md"
ARCH = "_archive/BAUPLAN_K.md"
ARCH2 = "_archive2/BAUPLAN_K.md"
TEST_REL = "tests/test_gebunden.py"


def _welt(tmp_path, monkeypatch, im_basis):
    """Wegwerf-Repo, origin/main auf der Basis; Plan mit gueltigem, abgenommenem Block."""
    import gate_vorflug as gv

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    ts = tts._modul()
    r, basis = tts._repo_mit_basis(tmp_path)
    git = tts.landen_git
    monkeypatch.setattr(ts, "_hauptordner", lambda o: str(o))
    monkeypatch.setattr(ts, "_beispiele_sitzung_pruefen", lambda *a: (False, []))
    test_text = "def test_beispiel():\n    assert True\n"
    (r / TEST_REL).parent.mkdir(parents=True)
    (r / TEST_REL).write_text(test_text, encoding="utf-8")
    plan = ("# Plan\n\n### Beispiele zur Abnahme\n\n1. Das Beispiel bleibt erhalten.\n\n"
            + "Fuellzeile fuer die Umbenennungs-Erkennung\n" * 30
            + f"**Test:** {TEST_REL} · Prüfziffer {gv._beispiel_ziffer(test_text)}\n")
    ziffer = gv.beispiel_bloecke(plan, str(r))[0]["abnahme_ziffer"]
    plan += ("**Abnahme:** Sitzung 2026-12-17 · Halte-Tafel beispiele=aus · Zeile 1 · "
             f"Prüfziffer {ziffer}\n")
    (r / PLAN).parent.mkdir(parents=True)
    (r / PLAN).write_text(plan, encoding="utf-8")
    git(r, "add", ".")
    if im_basis:
        git(r, "commit", "-m", "Plan an der Basis")
        basis = git(r, "rev-parse", "HEAD").stdout.strip()
        git(r, "update-ref", "refs/remotes/origin/main", basis)
    else:
        git(r, "update-ref", "refs/remotes/origin/main", basis)
        git(r, "commit", "-m", "Plan im Zweig angelegt")
    return ts, r, basis


def _umzug(r, alt, neu):
    """Wie `landen`: Plan per git mv ins Archiv, mit einer Zeile Verweis-Aenderung, eigener Commit."""
    git = tts.landen_git
    (r / neu).parent.mkdir(parents=True, exist_ok=True)
    git(r, "mv", alt, neu)
    (r / neu).write_text((r / neu).read_text(encoding="utf-8") + "Verweis neu\n", encoding="utf-8")
    git(r, "add", ".")
    git(r, "commit", "-m", f"Umzug {alt} -> {neu}")


def _gruen(ts, r, capsys):
    rc, text = ts._beispiele_pruefen(r, None, "4929", schreiben=False)
    assert rc == 0, capsys.readouterr().out + text


def _rot_fehlt(ts, r, capsys):
    rc, text = ts._beispiele_pruefen(r, None, "4929", schreiben=False)
    assert rc == 2, text
    assert "fehlt" in capsys.readouterr().out + text


def test_umzug_im_zweig_zweiter_lauf_gruen(tmp_path, monkeypatch, capsys):
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=False)
    _gruen(ts, r, capsys)          # erster Lauf vor dem Umzug (wie `landen`)
    _umzug(r, PLAN, ARCH)
    _gruen(ts, r, capsys)          # zweiter Lauf nach dem Umzug-Commit


def test_umzug_im_zweig_revert_gruen(tmp_path, monkeypatch, capsys):
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=False)
    _umzug(r, PLAN, ARCH)
    tts.landen_git(r, "revert", "--no-edit", "HEAD")
    _gruen(ts, r, capsys)


def test_umzug_kette_a_b_c_gruen(tmp_path, monkeypatch, capsys):
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=False)
    _umzug(r, PLAN, ARCH)
    _umzug(r, ARCH, ARCH2)
    _gruen(ts, r, capsys)


def test_basisplan_umzug_revert_und_kette_gruen(tmp_path, monkeypatch, capsys):
    # F5: Plan lag an der Basis, Umzug + Revert; F6: Plan lag an der Basis, Kette A->B->C.
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=True)
    _umzug(r, PLAN, ARCH)
    tts.landen_git(r, "revert", "--no-edit", "HEAD")
    _gruen(ts, r, capsys)
    _umzug(r, PLAN, ARCH)
    _umzug(r, ARCH, ARCH2)
    _gruen(ts, r, capsys)


def test_block_nach_umzug_entfernt_bleibt_rot(tmp_path, monkeypatch, capsys):
    # F7: Absicherung - ein echter Verlust des Blocks nach dem Umzug bleibt rot (mit und ohne Fix).
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=False)
    _umzug(r, PLAN, ARCH)
    (r / ARCH).write_text("# leer\n", encoding="utf-8")
    tts.landen_git(r, "commit", "-am", "Block weg")
    _rot_fehlt(ts, r, capsys)


def test_plan_nach_umzug_geloescht_bleibt_rot(tmp_path, monkeypatch, capsys):
    # F8: Absicherung - Umzug, dann Loeschung des Plans bleibt rot (mit und ohne Fix).
    ts, r, _ = _welt(tmp_path, monkeypatch, im_basis=False)
    _umzug(r, PLAN, ARCH)
    tts.landen_git(r, "rm", "-q", ARCH)
    tts.landen_git(r, "commit", "-m", "Plan geloescht")
    _rot_fehlt(ts, r, capsys)
