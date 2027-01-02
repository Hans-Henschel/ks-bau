"""E0 acceptance examples 17–19 for W-SCHLANK-W6-W5-AUFRAEUMEN-1.

Beispiele 20 (Trockenlauf-Texte von `merge`/`vorhaben-landen`) und 21 (lokaler
Landeweg) sind mit W-ABBAU-4C entfallen: es gibt beide Wege nicht mehr."""
from __future__ import annotations

import json

import pytest

from tests.test_schlank_w2_landung import _git, welt_aufbauen
import welle_merge

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Landung per Pull-Request in der echten Git-Welt mit Fake-gh (welt_aufbauen; im Test-Prozess, nur die W6-Attrappe laeuft als Kindprozess); Git bleibt echt",
    zustaendig="SYS-SCHLANK-01",
)


@pytest.fixture()
def welt(tmp_path, monkeypatch, request):
    return welt_aufbauen(tmp_path, monkeypatch, request)


def _pr_landen(welt, schutz):
    welt.marke("pr")
    welt.gh_state()  # Ensure the isolated fake-world is initialized before use.
    welt.state.write_text(json.dumps({"prs": [], "calls": [], "merges": [],
                                      "schutz": schutz}), encoding="utf-8")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    commit = _git(wt, "rev-parse", "HEAD")
    result = welle_merge.pr_landen(str(wt), str(welt.haupt), "ticket/9001-x/W-A",
                                   commit, titel="W-A")
    return wt, commit, result


def test_beispiel_17_keine_ruleset_regel_pr_landung(welt, capsys):
    """Gegeben das Ruleset von `main` enthält keine Regel für Pflicht-Prüfungen mehr (nach Deinem Schritt G1), wenn ein Set über den PR-Weg landet, dann reiht das Landewerkzeug den PR sofort in die Warteschlange ein und meldet nach Mergifys Zusammenführen `LANDED`; es hält nicht mit „keine Pflicht-Prüfungs-Regel …“ an."""
    _, _, result = _pr_landen(welt, "KEINE_REGEL")
    output = capsys.readouterr().out
    assert result.status == "LANDED", result.message
    assert len(welt.gh_state()["queued"]) == 1
    assert "keine Pflicht-Prüfungs-Regel" not in result.message + output


def test_beispiel_18_pflichten_bleiben_aber_ruleset_wird_nicht_abgefragt(welt):
    """Gegeben das Ruleset nennt weiter `ks-gate` und `gitleaks` als Pflicht (heutiger Stand), wenn ein Set über den PR-Weg landet, dann läuft die Landung wie heute (sofort einreihen, Mergify prüft einmal im Prüfzweig, `LANDED` mit `is-ancestor`), nur fragt das Landewerkzeug das Ruleset dabei nicht mehr ab."""
    _, commit, result = _pr_landen(welt, ["ks-gate", "gitleaks"])
    assert result.status == "LANDED", result.message
    assert len(welt.gh_state()["queued"]) == 1
    assert _git(welt.haupt, "merge-base", "--is-ancestor", commit, "origin/main") == ""


def test_beispiel_18_keine_ruleset_abfrage(welt):
    """Gegeben das Ruleset nennt weiter `ks-gate` und `gitleaks` als Pflicht (heutiger Stand), wenn ein Set über den PR-Weg landet, dann läuft die Landung wie heute (sofort einreihen, Mergify prüft einmal im Prüfzweig, `LANDED` mit `is-ancestor`), nur fragt das Landewerkzeug das Ruleset dabei nicht mehr ab."""
    _pr_landen(welt, ["ks-gate", "gitleaks"])
    assert not any(call[:2] == ["api", "repos/Hans-Henschel/kalter-stern/rules/branches/main"]
                   or any(arg.endswith("/rules/branches/main") for arg in call)
                   for call in welt.gh_state()["calls"])


def test_beispiel_19_ruleset_abfrage_fehlgeschlagen(welt, capsys):
    """Gegeben GitHub beantwortet eine Ruleset-Abfrage nicht (Netz, Rechte), wenn ein Set über den PR-Weg landet, dann merkt die Landung davon nichts: sie reiht ein und landet; die Meldung „Ruleset nicht lesbar“ gibt es nicht mehr."""
    _, _, result = _pr_landen(welt, "FEHLER")
    output = capsys.readouterr().out
    assert result.status == "LANDED", result.message
    assert len(welt.gh_state()["queued"]) == 1
    assert "Ruleset nicht lesbar" not in result.message + output
