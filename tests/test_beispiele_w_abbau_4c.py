"""Beispiel-Tests W-ABBAU-4C (SYS-SCHLANK-01, Lösch-Liste C), abgenommen von Hans
2026-11-03 (Prüfziffer 82ea8dd07cf7):

1. Gegeben kein Schalter `landeweg`, wenn ein Ticket landet, dann landet es über
   den PR wie heute.
2. Gegeben #722, wenn es `welle_merge.pr_landen` aufruft, dann findet es die
   Funktion mit derselben Unterschrift.

Beispiel 1 laeuft in der Fake-GitHub-Welt aus tests/test_schlank_w2_landung.py
(echtes Git, ersetzt sind nur gh und der Hauptordner): einmal ganz ohne Marke,
einmal mit einer alten Marke `landeweg: lokal`, die seit 4C niemand mehr liest.
"""
from __future__ import annotations

import inspect
import json

import pytest

from tests.test_schlank_w2_landung import _git, welt_aufbauen
import welle_merge

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 landet in einer echten Git-Welt mit Fake-gh (im Test-Prozess); nur so ist belegt, dass der PR-Weg ohne Schalter wie heute landet",
    zustaendig="SYS-SCHLANK-01",
)


@pytest.fixture()
def welt(tmp_path, monkeypatch, request):
    return welt_aufbauen(tmp_path, monkeypatch, request)


def _landen(welt, wid):
    welt.gh_state()
    welt.state.write_text(json.dumps({"prs": [], "calls": [], "merges": []}),
                          encoding="utf-8")
    wt = welt.set_ordner(wid, {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    commit = _git(wt, "rev-parse", "HEAD")
    result = welle_merge.pr_landen(str(wt), str(welt.haupt), f"ticket/9001-x/{wid}",
                                   commit, titel=wid)
    return commit, result


@pytest.mark.parametrize("alte_marke", [None, "lokal"])
def test_beispiel_1_ohne_schalter_landet_ueber_den_pr(welt, alte_marke):
    welt.marke(alte_marke)
    vorher = (welt.haupt / "selbstlauf.json").read_bytes() if alte_marke else None
    commit, result = _landen(welt, "W-A")
    assert result.status == "LANDED", result.message
    assert len(welt.gh_state()["queued"]) == 1
    assert _git(welt.haupt, "merge-base", "--is-ancestor", commit, "origin/main") == ""
    assert _git(welt.haupt, "rev-parse", "main") == _git(welt.haupt, "rev-parse", "origin/main")
    if alte_marke:
        assert (welt.haupt / "selbstlauf.json").read_bytes() == vorher


def test_beispiel_1_kein_schalter_mehr_im_code():
    for name in ("landeweg_waehlen", "lies_landeweg", "LandewegAbbruch", "pr_vorhaben"):
        assert not hasattr(welle_merge, name), name


def test_beispiel_2_pr_landen_mit_derselben_unterschrift():
    sig = inspect.signature(welle_merge.pr_landen)
    assert str(sig) == (
        "(repo: 'str', hauptordner: 'str', branch: 'str', commit: 'str', *, "
        "titel: 'str', text: 'str' = '', lock_timeout: 'float' = 180.0, "
        "sperre: 'Callable[[], MainTxnLock] | None' = None, "
        "labels: 'Sequence[str]' = ()) -> 'PrLandung'")
    for name in ("MainTxnLock", "_zweig_schloss", "labels_setzen", "_gh", "_gh_befehl"):
        assert hasattr(welle_merge, name), name
