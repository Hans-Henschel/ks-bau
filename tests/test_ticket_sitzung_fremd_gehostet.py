"""W-KSBAU-4: gehostete Pruefung ersetzt nur den lokalen Lauf, nie das Merge-Tor."""
import json
import sys

import pytest

import test_ticket_sitzung_fremd as f

welt = f.welt
integritaet_im_main = f.integritaet_im_main
w = f.w

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Landeweg mit lokalen Git-Worktrees und gh-Attrappe; Merge-Tor bleibt echt.",
    zustaendig="#3546",
)


def projektdatei(w, daten):
    (w["stueck"] / "ks-projekt.json").write_text(json.dumps(daten) + "\n", encoding="utf-8")
    f.git(w["stueck"], "add", "ks-projekt.json")
    f.git(w["stueck"], "commit", "-m", "Pruefart")


@pytest.mark.parametrize("mit_test", [True, False])
def test_gehostet_landet_ohne_lokalen_testlauf(w, mit_test):
    f.fremd_ticket(w)
    # Ein versehentlicher lokaler Lauf waere rot UND hinterliesse einen Beleg.
    daten = {"pruefung": "gehostet"}
    if mit_test:
        daten["test"] = [sys.executable, "-c",
            "from pathlib import Path; Path('lokaler-lauf').touch(); raise SystemExit(19)"]
    projektdatei(w, daten)
    p = f.lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Projekt-Test läuft als GitHub-Prüfung am Merge-Antrag; kein lokaler Testlauf" in p.stdout
    assert "Projekt-Testlauf:" not in p.stdout
    assert not (w["stueck"] / "lokaler-lauf").exists()
    assert f.gh_state(w)["merges"] == [1]
    assert len(f.aufrufe(w, "pr", "create")) == 1
    assert f.zustand(w) == "OPEN"


def test_gehostet_nur_pruefen_ohne_test_ist_kein_mangel(w):
    f.fremd_ticket(w)
    projektdatei(w, {"pruefung": "gehostet"})
    p = f.lauf(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Projekt-Test läuft als GitHub-Prüfung am Merge-Antrag; kein lokaler Testlauf" in p.stdout
    f._nichts_gelandet(w)


@pytest.mark.parametrize("wert", ["gehosttet", "", None, False, [], {}])
@pytest.mark.parametrize("probelauf", [True, False])
def test_pruefung_unbekannter_wert_ist_mangel(w, wert, probelauf):
    f.fremd_ticket(w)
    projektdatei(w, {"pruefung": wert, "test": ["python", "-m", "pytest", "-q"]})
    p = f.lauf(w, "landen", "42", *(["--nur-pruefen"] if probelauf else []))
    assert p.returncode == 2, p.stdout + p.stderr
    # landen meldet Probelauf-Maengel auf stdout, echte Lande-Maengel auf stderr.
    assert "Feld `pruefung`" in (p.stdout if probelauf else p.stderr)
    f._nichts_gelandet(w)


def test_gehostet_mit_rotem_merge_bleibt_blocked(w):
    f.fremd_ticket(w)
    projektdatei(w, {"pruefung": "gehostet"})
    f.state_setzen(w, mergify="ROT")
    p = f.lauf(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = f.gh_state(w)
    assert len(s["prs"]) == 1 and s["merges"] == []
    assert "Projekt-Test läuft als GitHub-Prüfung am Merge-Antrag; kein lokaler Testlauf" in p.stdout
    assert f.zustand(w) == "OPEN" and not f.aufrufe(w, "issue", "close")
