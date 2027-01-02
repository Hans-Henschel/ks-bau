"""SYS-SCHLANK-01 W2 Teil C — offene Punkte aus W2-B, Stand nach W-ABBAU-4C.

Aufbau wie Teil A/B (Fixture `welt` aus tests/test_schlank_w2_landung.py): bare
`origin`, Hauptordner-Klon, Sets als Worktrees, Fake-gh ueber KS_GH_BIN. Kein
Netz, kein echtes GitHub.

Geprueft:
  1. (entfallen mit W-ABBAU-4D, #1004: der Claim-Treiber welle_claim.py ist
     geloescht.)
  2. Sperre G ist beim Einreihen und beim Warten auf Mergify frei (zweiter
     Prozess erwirbt sie), beim Nachzug dagegen gehalten (W6 E5b); G nicht
     erhaeltlich nach MERGED -> NACHZUG_OFFEN.
Entfallen mit W-ABBAU-4C: Folge-Welle eines Vorhabens, Beispiel 7 ueber die
Engine-Schritte (vorhaben-landen) und github_backup.ps1 (Skript geloescht).

Der Fake beweist NICHT: echte GitHub-Laufzeiten, Branch-Schutz, `gh pr ready
--undo` auf GitHub, das Verhalten der echten Tages-Aufgabe im Aufgabenplaner.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

import welle_merge  # noqa: E402
from test_schlank_w2_landung import (  # noqa: E402
    welt_aufbauen, _git, _rc, _status_sb)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Folge-Wellen vom Vorhabens-Zweig in einer echten Git-Welt (welt_aufbauen); Zweige, Sperre und Claim brauchen echtes git",
    zustaendig="SYS-SCHLANK-01",
)


@pytest.fixture()
def welt(tmp_path, monkeypatch, request):
    return welt_aufbauen(tmp_path, monkeypatch, request)


def _einreih_aufrufe(w):
    """W6 E5b: Landungs-Auftraege des Werkzeugs = Einreih-Kommentare
    (`gh pr comment <nr> --body "@mergifyio queue"`). Ein `gh pr merge` des
    Werkzeugs darf es nie mehr geben (kein stiller Rueckfall)."""
    aufrufe = w.gh_state()["calls"]
    assert not [c for c in aufrufe if c[:2] == ["pr", "merge"]], "gh pr merge aufgerufen"
    return [c for c in aufrufe if c[:2] == ["pr", "comment"] and "@mergifyio queue" in c]


def _set_ruhe(w, name: str) -> Path:
    """Set-Worktree auf einem Ruhe-Zweig (Stand main), wie vor einem Claim."""
    wt = w.base / f"ruhe-{name}"
    _git(w.haupt, "worktree", "add", "-b", f"ticket-9001-ruhe-{name}", str(wt), "main")
    _git(wt, "config", "user.name", "fixture")
    _git(wt, "config", "user.email", "fixture@local")
    return wt


# --- Punkt 2: G waehrend des ks-gate-Wartens frei ---------------------------

_G_PROBE = r'''
import sys
sys.path.insert(0, sys.argv[1])
import welle_merge
l = welle_merge.MainTxnLock(sys.argv[2], timeout=float(sys.argv[3]))
try:
    l.__enter__()
except TimeoutError:
    print("G-BELEGT"); sys.exit(1)
print("G-ERWORBEN"); l.__exit__(None, None, None)
'''


def _g_probe(haupt: Path, timeout: float) -> str:
    out = subprocess.run([sys.executable, "-c", _G_PROBE, str(SCRIPTS), str(haupt),
                          str(timeout)], capture_output=True, text=True, timeout=60)
    return out.stdout.strip()


def test_g_frei_waehrend_ks_gate_warten_und_gehalten_beim_merge(welt, monkeypatch):
    welt.marke("pr")
    monkeypatch.setattr(welle_merge, "KS_GATE_TAKT_SECONDS", 0.05)
    st = welt.gh_state()
    st["ks_gate"] = "IN_PROGRESS"
    welt.state.write_text(json.dumps(st), encoding="utf-8")
    # Name historisch: seit W6 B3 gibt es kein ks-gate-Warten vor dem Einreihen,
    # seit W6-W5 auch kein Ruleset-Lesen mehr; G ist beim Einreihen und Warten
    # frei, beim Nachzug gehalten.
    beob = {"ruleset": [], "einreihen": [], "schlange": [], "nachzug": [], "aufrufe": []}
    echt = welle_merge._gh
    echt_nachzug = welle_merge._hauptordner_nachziehen

    def _gh(args_list, cwd):
        beob["aufrufe"].append(list(args_list))
        if args_list[:1] == ["api"] and args_list[1].endswith("/rules/branches/main"):
            # W6-W5: das Ruleset wird nicht mehr abgefragt.
            beob["ruleset"].append(list(args_list))
        if args_list[:2] == ["pr", "comment"]:
            # W6 E5b (1): Einreihen ohne G.
            beob["einreihen"].append(_g_probe(welt.haupt, 3.0))
        if args_list[:2] == ["pr", "view"] and "comments" in args_list[-1]:
            # W6 E5b (2): Warten auf Mergify ohne G.
            beob["schlange"].append(_g_probe(welt.haupt, 3.0))
        return echt(args_list, cwd)

    def _nachzug(hauptordner):
        # W6 E5b (3): der Nachzug laeuft unter G.
        beob["nachzug"].append(_g_probe(welt.haupt, 0.5))
        return echt_nachzug(hauptordner)

    monkeypatch.setattr(welle_merge, "_gh", _gh)
    monkeypatch.setattr(welle_merge, "_hauptordner_nachziehen", _nachzug)
    a = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    r = welle_merge.pr_landen(str(a), str(welt.haupt), "ticket/9001-a",
                              _git(a, "rev-parse", "HEAD"), titel="W-A")
    assert r.status == "LANDED", r.message
    assert beob["ruleset"] == []                      # kein Ruleset-Lesen (W6-W5)
    # B'4.1 (L8): Rollup erst beim Warten in der Schlange lesen, nie davor;
    # wie W2b Beispiel 11: kein Pruef-Lesen vor dem Einreihen, nicht pauschal nie.
    einreihen = next(i for i, c in enumerate(beob["aufrufe"])
                     if c[:2] == ["pr", "comment"] and "@mergifyio queue" in c)
    assert not [c for c in beob["aufrufe"][:einreihen]
                if c[:2] == ["pr", "view"] and "statusCheckRollup" in c[-1]]
    assert beob["einreihen"] == ["G-ERWORBEN"]        # G frei beim Einreihen
    assert beob["schlange"] and set(beob["schlange"]) == {"G-ERWORBEN"}  # frei beim Warten
    assert beob["nachzug"] == ["G-BELEGT"]            # G gehalten beim Nachzug
    assert len(welt.gh_state()["merges"]) == 1 and len(_einreih_aufrufe(welt)) == 1
    assert _status_sb(welt.haupt) == "## main...origin/main"
    # Danach ist G wieder frei (nichts haengt).
    assert _g_probe(welt.haupt, 3.0) == "G-ERWORBEN"


def test_g_nicht_erhaeltlich_nach_gruenem_gate_blockt_ohne_merge(welt, monkeypatch):
    welt.marke("pr")
    a = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    _git(welt.haupt, "fetch", "origin")

    def _belegt():
        raise TimeoutError("G belegt (Test)")
    spitze = _git(a, "rev-parse", "HEAD")
    haupt_vorher = _git(welt.haupt, "rev-parse", "main")
    landung = welle_merge.pr_landen(str(a), str(welt.haupt), "ticket/9001-a", spitze,
                                    titel="t", sperre=_belegt)
    # W6 E5b (3) / Beispiel 10: G wird erst nach MERGED geholt. Mergify hat
    # schon gelandet -> NACHZUG_OFFEN „auf origin gelandet", nie BLOCKED.
    assert landung.status == "NACHZUG_OFFEN", landung.message
    assert "auf origin gelandet" in landung.message and "Sperre G" in landung.message
    assert landung.merge_gestartet
    assert len(_einreih_aufrufe(welt)) == 1
    assert welt.gh_state()["prs"][0]["state"] == "MERGED"
    assert _rc(welt.bare, "merge-base", "--is-ancestor", spitze, "refs/heads/main") == 0
    assert _git(welt.haupt, "rev-parse", "main") == haupt_vorher   # nicht nachgezogen
