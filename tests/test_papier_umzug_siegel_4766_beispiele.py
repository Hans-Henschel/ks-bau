"""Beispiel-Tests #4766 (SYS-FIXDIENST-01): Papiere-Umzug laesst versiegelte Testdateien unberuehrt.

Ausfuehrbare Fassung der drei Beispiele des Plans `BAUPLAN_papiere-umzug-siegel.md`
(Abschnitt „Beispiele zur Abnahme"), Plan-Tests T1, T2, T7, T8:
  1. Testdatei einer `**Test:**`-Zeile bleibt nach dem Umzug Byte fuer Byte gleich (T1, T2).
  2. Ein zweiter Beispiel-Vergleich nach dem Umzug-Commit meldet weder „fehlt" noch eine
     Pruefziffer-Abweichung (T7, T8).
  3. Ein im selben Zweig geloeschter (nicht verschobener) Plan bleibt „fehlt" (T8, Gegenprobe).

Kein Netz, kein Modellaufruf: nur Wegwerf-Git-Repos unter tmp_path, die Bare-Origin ist ein
lokaler Ordner. Pruefziffern werden nie als Literal geschrieben, sondern ueber
`gate_vorflug._beispiel_ziffer()` / `beispiel_bloecke()` gerechnet (Testbau H3).
"""
import hashlib
import subprocess
from pathlib import Path

import gate_vorflug as gv
import pytest
from _ort_hilfe import ohne_orte
from _ort_hilfe import wurzeln as _ort_wurzeln
from start_hilfe import verborgen_kwargs

from scripts import papier_umzug as pu
from scripts import ticket_sitzung as ts

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Wegwerf-Git-Repos mit Bare-Origin und Kindprozess des Umzugs je Fall",
    zustaendig="ticket-4766")

VORHABEN = _ort_wurzeln.REL_VORHABEN
ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

PLAN_A = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
PLAN_B = f"{VORHABEN}/bau-system/4766-x/BAUPLAN_X.md"
PLAN_C = f"{VORHABEN}/{ARCHIV}/BAUPLAN_X.md"
TEST_REL = "tests/test_gebunden_beispiele.py"
REGEL = "docs/rules/regel.md"
ABNAHME_DATUM = "2026-12-17"


# --- Hilfen --------------------------------------------------------------------------------

def git(root, *args):
    # Testbau H6: 120 s ist nur der Haenger-Deckel (Timeout = roter Test), keine Frist fuer das Werkzeug.
    return subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True, text=True,
                          encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs()).stdout


def schreibe(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


def lies(root, rel):
    return (Path(root) / rel).read_text(encoding="utf-8")


def commit(root, msg):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg)


def sha(root, rel):
    return hashlib.sha256((Path(root) / rel).read_bytes()).hexdigest()


def liste(tmp_path, *paare):
    p = Path(tmp_path) / "liste.tsv"
    p.write_text("".join(f"{q}\t{z}\n" for q, z in paare), encoding="utf-8")
    return str(p)


def neues_repo(ordner, monkeypatch):
    """Wegwerf-Repo mit einem Basis-Commit auf `main`."""
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")   # H4/H6: nie auf Eingabe warten
    ohne_orte(monkeypatch)
    root = Path(ordner)
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.org")
    git(root, "config", "user.name", "Test")
    git(root, "config", "core.autocrlf", "false")
    schreibe(root, "a.txt", "basis\n")
    commit(root, "basis")
    return root


def plan_mit_abnahme(root):
    """Plan-Text mit einem abgenommenen Block; beide Ziffern aus gate_vorflug gerechnet (H3).
    Voraussetzung: die Testdatei `TEST_REL` liegt schon unter `root`."""
    test_ziffer = gv._beispiel_ziffer(lies(root, TEST_REL))
    entwurf = ("# Plan X\n\n" + "Fuellzeile\n" * 20 + "\n### Beispiele zur Abnahme\n\n"
               "1. Die Testdatei bleibt nach dem Umzug gleich.\n\n"
               f"**Test:** {TEST_REL} · Prüfziffer {test_ziffer}\n")
    abnahme_ziffer = gv.beispiel_bloecke(entwurf, str(root))[0]["abnahme_ziffer"]
    return entwurf + (f"**Abnahme:** Sitzung {ABNAHME_DATUM} · Halte-Tafel beispiele=aus · Zeile 1 · "
                      f"Prüfziffer {abnahme_ziffer}\n")


def plan_anlegen(root, erwaehnt):
    """Testdatei (nennt den Plan-Pfad `erwaehnt` im Docstring), Plan am Pfad PLAN_A mit abgenommenem
    Block und ein Regel-Papier, das den Plan nennt (damit der Umbieger etwas zu tun hat)."""
    schreibe(root, TEST_REL, f'"""Gebundene Testdatei.\n\nPlan: {erwaehnt}\n"""\n\n\n'
                             "def test_platzhalter():\n    assert True\n")
    schreibe(root, PLAN_A, plan_mit_abnahme(root))
    schreibe(root, REGEL, f"# Regel\n\nSiehe `{erwaehnt}`.\n")
    commit(root, "Plan mit Abnahme und gebundener Testdatei")


def bloecke_klassen(root, rel):
    return [gv.beispiel_block_klassifizieren(b)
            for b in gv.beispiel_bloecke(lies(root, rel), str(root))]


# --- T1 / T2: der Umzug laesst die gebundene Testdatei unberuehrt (Beispiel 1) --------------

def test_t1_archivieren_laesst_gebundene_testdatei_unberuehrt(tmp_path, monkeypatch, capsys):
    """Fangt: der Umbieger schreibt den Plan-Pfad in eine per `**Test:**` gebundene .py-Datei um
    und bricht damit das Siegel (Praxis: Tickets 47, 59, 64, 149, 173)."""
    root = neues_repo(tmp_path / "repo", monkeypatch)
    plan_anlegen(root, PLAN_A)
    vorher = sha(root, TEST_REL)

    rc = pu.main(["archivieren", "--root", str(root), "--liste", liste(tmp_path, (PLAN_A, PLAN_C)),
                  "--mit-archiv-verweisen"])
    ausgabe = capsys.readouterr().out

    assert rc == 0, ausgabe
    assert not (root / PLAN_A).exists() and (root / PLAN_C).exists()
    assert sha(root, TEST_REL) == vorher, "gebundene Testdatei wurde vom Umzug veraendert"
    assert bloecke_klassen(root, PLAN_C) == ["gueltig"]
    siegel = [z for z in ausgabe.splitlines() if "Siegel:" in z]
    assert any(TEST_REL in z for z in siegel), ausgabe
    # Kein Zuviel-Ausschluss: das ungebundene Papier wird weiter umgebogen.
    assert lies(root, REGEL) == f"# Regel\n\nSiehe `{PLAN_C}`.\n"


def test_t2_papiere_aufruf_kindprozess_laesst_testdatei_unberuehrt(tmp_path, monkeypatch, capsys):
    """Fangt dasselbe wie T1 auf dem Weg von `landen`: `_papiere_aufruf` startet den Umzug als
    Kindprozess (`papier_umzug.py archivieren --mit-archiv-verweisen`)."""
    root = neues_repo(tmp_path / "repo", monkeypatch)
    plan_anlegen(root, PLAN_A)
    vorher = sha(root, TEST_REL)

    abbruch = ts._papiere_aufruf(root, {PLAN_A: PLAN_C})
    ausgabe = capsys.readouterr().out

    assert abbruch is None, abbruch
    assert not (root / PLAN_A).exists() and (root / PLAN_C).exists()
    assert sha(root, TEST_REL) == vorher, "gebundene Testdatei wurde im Kindprozess veraendert"
    assert bloecke_klassen(root, PLAN_C) == ["gueltig"]
    siegel = [z for z in ausgabe.splitlines() if "Siegel:" in z]
    assert any(TEST_REL in z for z in siegel), ausgabe
    assert lies(root, REGEL) == f"# Regel\n\nSiehe `{PLAN_C}`.\n"


# --- T7: im Zweig angelegt und verschoben = Umzug, keine Loeschung ---------------------------

def _basis_festhalten(root):
    basis = git(root, "rev-parse", "HEAD").strip()
    git(root, "update-ref", "refs/remotes/origin/main", basis)
    return basis


def _plan_roh(root, rel):
    schreibe(root, rel, "# Plan\n" + "unveraenderte Zeile\n" * 20)


def _verschiebe(root, alt, neu, msg):
    (Path(root) / neu).parent.mkdir(parents=True, exist_ok=True)
    git(root, "mv", alt, neu)
    commit(root, msg)


def test_t7_zweig_umzug_und_kette_verschiebungen(tmp_path, monkeypatch):
    """Fangt: ein im Zweig angelegter und im Zweig weggezogener Plan erscheint im Netto-Diff nur als
    Neuanlage am neuen Pfad; sein alter Pfad bleibt im Manifest und wird als „fehlt" gemeldet.
    Fangt nicht: Umbenennung eines schon an der Basis liegenden Plans (test_abbau10_...)."""
    # a) einfacher Zweig-Umzug
    r = neues_repo(tmp_path / "einfach", monkeypatch)
    basis = _basis_festhalten(r)
    alt, neu = "docs/BAUPLAN_U.md", "docs/neu/BAUPLAN_U.md"
    _plan_roh(r, alt)
    commit(r, "Plan angelegt")
    _verschiebe(r, alt, neu, "Plan verschoben")
    assert ts._beispiele_verschiebungen(r, basis) == {alt: (neu, False)}
    assert ts._beispiele_manifest(r, basis) == [neu]

    # b) Kette a -> b -> c: auch der Zwischenpfad b zeigt auf c
    r = neues_repo(tmp_path / "kette", monkeypatch)
    basis = _basis_festhalten(r)
    a, b, c = "docs/BAUPLAN_K.md", "docs/eins/BAUPLAN_K.md", "docs/zwei/BAUPLAN_K.md"
    _plan_roh(r, a)
    commit(r, "Plan angelegt")
    _verschiebe(r, a, b, "erste Verschiebung")
    _verschiebe(r, b, c, "zweite Verschiebung")
    assert ts._beispiele_verschiebungen(r, basis) == {a: (c, False), b: (c, False)}
    assert ts._beispiele_manifest(r, basis) == [c]

    # c) Gegenprobe: echte Loeschung ist kein Umzug, der Pfad bleibt im Manifest
    r = neues_repo(tmp_path / "loeschung", monkeypatch)
    basis = _basis_festhalten(r)
    weg = "docs/BAUPLAN_L.md"
    _plan_roh(r, weg)
    commit(r, "Plan angelegt")
    git(r, "rm", "-q", weg)
    commit(r, "Plan geloescht")
    assert ts._beispiele_verschiebungen(r, basis) == {}
    assert ts._beispiele_manifest(r, basis) == [weg]


# --- T8: Ende zu Ende mit Bare-Origin (Beispiele 2 und 3) -----------------------------------

def _zweig_mit_origin(tmp_path, monkeypatch):
    """Arbeits-Repo mit lokaler Bare-Origin, `origin/main` = Basis, Ticket-Zweig ausgecheckt."""
    root = neues_repo(tmp_path / "work", monkeypatch)
    bare = tmp_path / "origin.git"
    bare.mkdir()
    git(bare, "init", "-q", "--bare", "-b", "main")
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "-q", "-u", "origin", "main")
    git(root, "switch", "-q", "-c", "ticket/4766-beispiele")
    return root


def _vergleich(root, capsys):
    """Beispiel-Vergleich wie `landen` ihn faehrt (ohne Schreiben); (Exit, Ausgabe)."""
    rc, text = ts._beispiele_pruefen(root, None, "4766", schreiben=False)
    return rc, capsys.readouterr().out + text


@pytest.mark.parametrize("fall", ["einfach", "kette", "geloescht", "testdatei-umgebogen"])
def test_t8_beispiele_pruefen_vor_und_nach_umzug_rc0(tmp_path, monkeypatch, capsys, fall):
    """Fangt: der zweite Beispiel-Vergleich nach dem Umzug-Commit meldet den im Zweig angelegten und
    weggezogenen Plan als „fehlt“ (Zweig-Umzug nicht erkannt) bzw. die Ziffer der umgebogenen Testdatei.
    Gegenproben (muessen rot bleiben): echte Loeschung des Plans; vom Umzug veraenderte Testdatei."""
    # Der Sitzungs-Weg liest die echte Halte-Tafel (Systemzustand ausserhalb des Wegwerf-Repos);
    # (False, []) heisst „nicht anwendbar“, wie die echte Stellung `an`. Ohne ihn bleibt „fehlt“ rot.
    monkeypatch.setattr(ts, "_beispiele_sitzung_pruefen", lambda nr, ort_abnahmen, tafel_gilt=False: (False, []))
    root = _zweig_mit_origin(tmp_path, monkeypatch)
    plan_anlegen(root, PLAN_B if fall == "kette" else PLAN_A)
    rc, ausgabe = _vergleich(root, capsys)
    assert rc == 0, "Ausgangslage (Plan frisch angelegt) muss gruen sein:\n" + ausgabe

    if fall == "kette":
        (root / PLAN_B).parent.mkdir(parents=True, exist_ok=True)
        git(root, "mv", PLAN_A, PLAN_B)
        commit(root, "erste Verschiebung")
        rc, ausgabe = _vergleich(root, capsys)
        assert rc == 0, "nach der ersten Verschiebung:\n" + ausgabe
        quelle = PLAN_B
    else:
        quelle = PLAN_A

    if fall == "geloescht":
        git(root, "rm", "-q", PLAN_A)
        commit(root, "Plan geloescht statt verschoben")
        rc, ausgabe = _vergleich(root, capsys)
        assert rc == 2, ausgabe
        assert "fehlt" in ausgabe, ausgabe
        return

    assert pu.main(["archivieren", "--root", str(root), "--liste", liste(tmp_path, (quelle, PLAN_C)),
                    "--mit-archiv-verweisen"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    if fall == "testdatei-umgebogen":
        # wie der alte Umbieger: Plan-Pfad in der gebundenen Testdatei auf den Archiv-Pfad biegen
        schreibe(root, TEST_REL, lies(root, TEST_REL).replace(PLAN_A, PLAN_C))
    commit(root, "Umzug ins Archiv")

    rc, ausgabe = _vergleich(root, capsys)
    if fall == "testdatei-umgebogen":
        assert rc == 2, ausgabe
        assert "Prüfziffer stimmt nicht" in ausgabe, ausgabe
        return
    assert rc == 0, "nach dem Umzug-Commit:\n" + ausgabe
    assert "fehlt" not in ausgabe and "Prüfziffer stimmt nicht" not in ausgabe, ausgabe
