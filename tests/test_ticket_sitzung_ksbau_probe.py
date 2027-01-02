"""W-KSBAU-4 (umgestellt in W-KSBAU-6 B'1.3): Fremd-Mechanik mit einem nicht reservierten Probe-Namen, ganz ohne
GitHub-Repo. Der Name `ks-bau` ist seit B'1.3 reserviert (Werkzeug ist Werkstueck, kein dritter Ordner); der
KS-Bau-Fall selbst steht in test_werkstueck_starten_ks_bau_legt_nichts_an und test_cmd_werkstueck_ks_bau_legt_nichts_an.

Git bleibt echt; gh clone wird durch den vorhandenen Fake auf ein lokales bare-Repo gelenkt.
"""
import pytest

import test_ticket_sitzung_fremd as f

welt = f.welt
integritaet_im_main = f.integritaet_im_main

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beweist Anlage und zwei echte Git-Landungen mit dem Probe-Projekt ks-fremd-probe (nicht reserviert), lokalen bare-Repos und gh-Attrappe.",
    zustaendig="#3546",
)


@pytest.fixture
def w(welt, tmp_path_factory, monkeypatch):
    monkeypatch.setattr(f, "PROJEKT", "ks-fremd-probe")
    monkeypatch.setattr(f, "MARKE", "projekt:ks-fremd-probe")
    return f._fremd_aufbauen(welt, tmp_path_factory)


def anlegen(w):
    f.ticket_setzen(w, "projekt:ks-fremd-probe")
    p = f.auf_ersatz(w)
    assert p.returncode == 0, p.stdout + p.stderr
    f.uebergabe_schreiben(w)


def papier(w):
    (w["steuer"] / "antwort.txt").write_text("Antwort\n", encoding="utf-8")
    f.git(w["steuer"], "add", "antwort.txt")
    f.git(w["steuer"], "commit", "-m", "Papier")


def code(w):
    (w["stueck"] / "wortzahl.py").write_text("print(1)\n", encoding="utf-8")
    f.git(w["stueck"], "add", "wortzahl.py")
    f.git(w["stueck"], "commit", "-m", "Code")


def test_ksbau_probe_werkstueck_anlage_ohne_github_repo(w):
    anlegen(w)
    assert w["stueck"] == w["tmp"] / "ablage" / "ks-fremd-probe" / "42"
    assert w["haupt"] == w["tmp"] / "ablage" / "ks-fremd-probe" / "_haupt"
    assert (w["stueck"] / "ks-projekt.json").is_file()
    assert f.ort(f.git(w["haupt"], "remote", "get-url", "origin").stdout.strip()) == f.ort(w["origin_fremd"])
    assert f.git(w["haupt"], "rev-parse", "HEAD").stdout == f.git(w["origin_fremd"], "rev-parse", "main").stdout
    p = f.lauf(w, "werkstueck", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    clones = f.aufrufe(w, "repo", "clone")
    assert len(clones) == 1
    assert clones[0]["argv"][:3] == ["repo", "clone", "Hans-Henschel/ks-fremd-probe"]
    assert w["env"]["KS_FAKE_FREMD_ORIGIN"] == str(w["origin_fremd"])
    assert w["env"]["GH_HOST"] == "blocked.invalid"


def test_ksbau_probe_zwei_landungen_ein_ticket(w):
    anlegen(w)
    code(w)
    papier(w)
    p = f.lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert len(f.gh_state(w)["prs"]) == 1
    assert "wortzahl.py" in f.git(w["origin_fremd"], "ls-tree", "--name-only", "main").stdout
    assert not f.git(w["origin"], "ls-tree", "--name-only", "main", "antwort.txt").stdout
    p = f.lauf(w, "landen", "42", "--papier")
    assert p.returncode == 0, p.stdout + p.stderr
    s = f.gh_state(w)
    assert len(s["prs"]) == 2 and s["merges"] == [1, 2]
    assert s["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert s["prs"][1]["body"].startswith("Refs #42\n")
    assert [f.ort(a["cwd"]) for a in f.aufrufe(w, "pr", "create")] == [f.ort(w["stueck"]), f.ort(w["steuer"])]
    assert "antwort.txt" in f.git(w["origin"], "ls-tree", "--name-only", "main").stdout
    assert not f.git(w["origin"], "ls-tree", "--name-only", "main", "wortzahl.py").stdout
    assert not f.git(w["origin_fremd"], "ls-tree", "--name-only", "main", "antwort.txt").stdout
    assert f.zustand(w) == "OPEN" and not f.aufrufe(w, "issue", "close")


def test_ksbau_probe_ticket_ohne_code_nur_papier_landung(w):
    anlegen(w)
    vorher = f.git(w["origin_fremd"], "rev-parse", "main").stdout
    papier(w)
    p = f.lauf(w, "landen", "42", "--papier")
    assert p.returncode == 0, p.stdout + p.stderr
    s = f.gh_state(w)
    assert len(s["prs"]) == 1 and s["merges"] == [1]
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert [f.ort(a["cwd"]) for a in f.aufrufe(w, "pr", "create")] == [f.ort(w["steuer"])]
    assert f.fremd_zweige(w) == []
    assert f.git(w["origin_fremd"], "rev-parse", "main").stdout == vorher
    assert "antwort.txt" in f.git(w["origin"], "ls-tree", "--name-only", "main").stdout
    assert f.zustand(w) == "OPEN" and not f.aufrufe(w, "issue", "close")


def test_ksbau_probe_nur_pruefen_zeigt_form_ohne_schreiben(w):
    anlegen(w)
    code(w)
    papier(w)
    refs = {k: f.git(w[k], "show-ref").stdout for k in ("origin", "origin_fremd", "stueck", "steuer")}
    dateien = {k: (w[k] / "Uebergabe.md").read_bytes() for k in ("steuer",)}
    start = len(f.gh_state(w)["orte"])
    for zusatz in ([], ["--papier"]):
        p = f.lauf(w, "landen", "42", "--nur-pruefen", *zusatz)
        assert p.returncode == 0, p.stdout + p.stderr
        # Probelauf zeigt die Pruefreihe, keinen PR-Entwurf; Refs belegt der Zwei-Landungen-Test.
        assert "keine Maengel; keine Landungszusage, der Rebase fehlt" in p.stdout
        if not zusatz:
            assert "ENTFAELLT (Fremd-Repo)" in p.stdout
            assert "Probelauf ohne Testlauf" in p.stdout
        else:
            assert "ENTFAELLT (Fremd-Repo)" not in p.stdout
    assert {k: f.git(w[k], "show-ref").stdout for k in refs} == refs
    assert (w["steuer"] / "Uebergabe.md").read_bytes() == dateien["steuer"]
    for k in ("stueck", "steuer"):
        assert not f.git(w[k], "status", "--porcelain").stdout
    calls = f.gh_state(w)["orte"][start:]
    assert not [a for a in calls if a["argv"][:2] in (["pr", "create"], ["issue", "comment"], ["issue", "edit"], ["issue", "close"])]
    f._nichts_gelandet(w)
