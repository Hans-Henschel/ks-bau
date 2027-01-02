"""SYS-GRAPH-STUFE1 E5 — Plan-Fingerabdruck (V4), exakt definiert und fail-closed.

Die Abschnitte B bis G (grant/revoke/Lease/Datei-Anspruch/Schema ueber die
Verben der frueheren Sperrtafel) entfielen mit W-ABBAU-4D (#1004): die fruehere Sperrtafel ist
geloescht. Abschnitt A bleibt, er prueft die lebende Rechnung
`plan_fingerprint.plan_fingerprint` (seit W-ABBAU-3 E1 eigenes Modul, vom Graphen
gerufen).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Junction-Fall legt per `cmd /c mklink /J` eine echte Verzeichnis-Verknuepfung an; nur so ist pruefbar, dass ein Plan-Doc ausserhalb des Worktrees fail-closed blockt",
    zustaendig="SYS-GRAPH-STUFE1",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import plan_fingerprint as pf  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK as _L, wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


PLAN_DOC = _REL_VORHABEN + "/bauplaene/BAUPLAN_E5.md"
PLAN_TEXT = "# BAUPLAN E5\n\nZeile zwei.\n"


@pytest.fixture
def worktree(tmp_path):
    """Set-Worktree mit einem echten Plan-Dokument auf der Platte."""
    wt = tmp_path / "worktree"
    (wt / _ort_wurzeln.REL_VORHABEN / "bauplaene").mkdir(parents=True)
    (wt / PLAN_DOC).write_text(PLAN_TEXT, encoding="utf-8", newline="")
    return str(wt).replace("\\", "/")


def _schreib_datei(worktree, rel, text, newline=""):
    p = Path(worktree, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline=newline)
    return p


def _fp(worktree, docs=(PLAN_DOC,)):
    fp, grund, _ = pf.plan_fingerprint(worktree, list(docs))
    assert fp is not None, grund
    return fp


# ===========================================================================
# A) V4 — Plan-Fingerabdruck exakt definiert
# ===========================================================================

def test_v4_inhaltsaenderung_entwertet_die_fassung(worktree):
    """Beweis: nach Plan-Aenderung (Inhalt) blockt die alte Freigabe."""
    vorher = _fp(worktree)
    _schreib_datei(worktree, PLAN_DOC, PLAN_TEXT + "eine neue Zeile\n")
    assert _fp(worktree) != vorher


def test_v4_reiner_zeilenende_wechsel_entwertet_NICHT(worktree):
    """Das Repo traegt CRLF im Arbeitsbaum und LF im Index — ohne Normierung
    entwertete ein reines Speichern im Editor eine gueltige Freigabe."""
    lf = _fp(worktree)
    _schreib_datei(worktree, PLAN_DOC, PLAN_TEXT.replace("\n", "\r\n"))
    assert _fp(worktree) == lf
    _schreib_datei(worktree, PLAN_DOC, PLAN_TEXT.replace("\n", "\r"))
    assert _fp(worktree) == lf


def test_v4_bom_entwertet_sehr_wohl(worktree):
    """Bewusst NICHT normalisiert: eine vom Editor angehaengte BOM ist eine
    neue Fassung (gewollte Schaerfe, gehoert in die Hans-Vorlage)."""
    ohne = _fp(worktree)
    _schreib_datei(worktree, PLAN_DOC, "\ufeff" + PLAN_TEXT)
    assert _fp(worktree) != ohne


def test_v4_leere_liste_blockt(worktree):
    fp, grund, _ = pf.plan_fingerprint(worktree, [])
    assert fp is None and "claimed_plan_docs" in grund


def test_v4_duplikat_nach_normalisierung_blockt(worktree):
    fp, grund, _ = pf.plan_fingerprint(worktree, [PLAN_DOC, PLAN_DOC.upper()])
    assert fp is None and "doppelt" in grund


def test_v4_fehlende_datei_und_verzeichnis_blocken(worktree):
    fp, grund, _ = pf.plan_fingerprint(worktree, ["docs/gibts/nicht.md"])
    assert fp is None and "nicht gefunden" in grund
    fp, grund, _ = pf.plan_fingerprint(worktree, [_REL_VORHABEN + "/bauplaene"])
    assert fp is None and "Verzeichnis" in grund


def test_v4_nicht_utf8_blockt(worktree):
    Path(worktree, "docs/kaputt.md").write_bytes(b"\xff\xfe kein utf-8")
    fp, grund, _ = pf.plan_fingerprint(worktree, ["docs/kaputt.md"])
    assert fp is None and "UTF-8" in grund


def test_v4_reihenfolge_egal_umbenennung_nicht(worktree):
    zweit = _REL_VORHABEN + "/bauplaene/BAUPLAN_ZWEI.md"
    _schreib_datei(worktree, zweit, "zweites Doc\n")
    a = _fp(worktree, (PLAN_DOC, zweit))
    b = _fp(worktree, (zweit, PLAN_DOC))
    assert a == b                       # reihenfolge-unabhaengig
    umbenannt = _REL_VORHABEN + "/bauplaene/BAUPLAN_DREI.md"
    _schreib_datei(worktree, umbenannt, "zweites Doc\n")
    c = _fp(worktree, (PLAN_DOC, umbenannt))
    assert c != a                       # anderer Pfad = andere Fassung


@pytest.mark.skipif(os.name != "nt", reason="Case-Normalisierung im Fingerabdruck setzt case-insensitives Dateisystem voraus")
def test_v4_schreibweise_aendert_den_fingerabdruck_nicht(worktree):
    """Der Aggregations-Schluessel ist case-normalisiert; die Original-
    Schreibweise wird NUR zur Anzeige mitgefuehrt."""
    normal = _fp(worktree)
    variante = "DOCS/vorhaben//bauplaene/./BAUPLAN_E5.md"
    fp, grund, anzeige = pf.plan_fingerprint(worktree, [variante])
    assert fp == normal, grund
    assert anzeige == [variante]        # Anzeige traegt das Original


def test_v4_absoluter_pfad_und_root_ausbruch_blocken(worktree):
    for boese in [_L + "/01_Agent/x.md", "/etc/passwd", "../fremd.md",
                  "docs/../../ausbruch.md", ".."]:
        fp, grund, _ = pf.plan_fingerprint(worktree, [boese])
        assert fp is None, f"{boese!r} haette blocken muessen"
        assert "absolut" in grund or "Root-Ausbruch" in grund or "ungueltig" in grund


def test_v4_junction_aus_dem_worktree_heraus_blockt(worktree, tmp_path):
    """Windows arbeitet real mit Junctions: ein Plan-Doc, dessen Ziel nach
    Aufloesung ausserhalb des Worktrees liegt, blockt (fail-closed)."""
    aussen = tmp_path / "aussen"
    aussen.mkdir()
    (aussen / "fremd.md").write_text("fremder Plan\n", encoding="utf-8")
    link = Path(worktree, "docs", "extern")
    try:
        if os.name == "nt":
            cp = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(aussen)],
                                capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
            if cp.returncode != 0:
                pytest.skip(f"Junction nicht anlegbar: {cp.stdout}{cp.stderr}")
        else:
            link.symlink_to(aussen, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Junction/Symlink nicht anlegbar: {exc}")
    fp, grund, _ = pf.plan_fingerprint(worktree, ["docs/extern/fremd.md"])
    assert fp is None and "ausserhalb des Worktrees" in grund


def test_v4_aggregation_ist_kollisionsfrei(worktree):
    """Nicht `pfad + ':' + hash` verketten — ein ':' im Pfad waere mehrdeutig.
    Zwei Doppelpunkt-Pfade duerfen sich nicht auf denselben Wert abbilden."""
    a = "docs/a:b.md"
    b = "docs/a.md"
    try:
        _schreib_datei(worktree, a, "x\n")
    except OSError:
        pytest.skip("Dateiname mit ':' auf diesem Dateisystem nicht anlegbar")
    _schreib_datei(worktree, b, "x\n")
    assert _fp(worktree, (a,)) != _fp(worktree, (b,))
