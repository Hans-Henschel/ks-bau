"""53: Papier-Commits statt nachtraeglich veraenderter Absicht.

Faengt Git-Leseort, alte Texte und CLI-Durchreichung, nicht echte Modell-Proben.
"""
import pytest

import holdout_probe as h
from tests.test_wurzeln_ticket_papier import welt as _welt, baum, git

welt = _welt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert die Wegwerf-Git-Helfer, die je Test echte Git-Repos als Kindprozess starten, weil Git-Leseort und Papier-Commits nur an echten Git-Baeumen belegt sind",
    zustaendig="W-KSBAU-6-B6",
)


@pytest.mark.parametrize("fall", list("abcd"))
def test_holdout_liest_papier_am_festgehaltenen_papier_commit(
        welt, monkeypatch, capsys, fall):
    """53 a-d: A committed, B spaeter committed, C uncommittet."""
    baum(welt.haupt, welt.papier)
    plan = welt.papier / "plan.md"
    def commit(text):
        plan.write_text(text, encoding="utf-8")
        git(welt.papier, "add", "plan.md")
        git(welt.papier, "-c", "user.name=Probe",
            "-c", "user.email=probe@example.invalid", "commit", "-m", text)
        return git(welt.papier, "rev-parse", "HEAD")
    p1, p2 = commit("A"), commit("B")
    plan.write_text("C", encoding="utf-8")
    code = git(welt.ticket, "rev-parse", "HEAD")
    hinweise, calls = [], []
    echt = h._git
    def protokoll(*args, **kwargs):
        calls.append(args)
        return echt(*args, **kwargs)
    monkeypatch.setattr(h, "_git", protokoll)
    if fall == "a":
        assert h._lies_papiere(welt.ticket, code, [str(plan)], hinweise,
                              papier_ausgangs_commit=p1) == (
                                  [("plan.md", "A")], "ausgangs_commit")
        assert ("-C", str(welt.papier), "show", p1 + ":plan.md") in calls
        assert hinweise == []
    elif fall == "b":
        assert h._lies_am_kopf(welt.ticket, code, ["plan.md"], hinweise,
                              papier_kopf_commit=p2) == [("plan.md", "B")]
        assert ("-C", str(welt.papier), "show", p2 + ":plan.md") in calls
    elif fall == "c":
        for stand in (None, p1):
            datei = plan if stand is None else welt.papier / "neu.md"
            datei.write_text("C", encoding="utf-8")
            assert h._lies_papiere(welt.ticket, code, [str(datei)], hinweise,
                                  papier_ausgangs_commit=stand) == (
                                      [(datei.name, "C")], "endstand")
        assert any("Papier-Ordner getrennt, Endstand gelesen" in x
                   and str(welt.papier) in x for x in hinweise)
    else:
        # Echte CLI -> fuehre_probe -> _probe -> _lies_papiere; kein Modellstart.
        monkeypatch.delenv("KS_HOLDOUT_PROBE", raising=False)
        original = h._lies_papiere
        gesehen = []
        def lesen(*args, **kwargs):
            gesehen.append(kwargs.get("papier_ausgangs_commit"))
            return original(*args, **kwargs)
        monkeypatch.setattr(h, "_lies_papiere", lesen)
        monkeypatch.setattr(h, "_absicht", lambda *a: (None, "Test: keine Modelle"))
        (welt.ticket / "code.py").write_text("x = 1", encoding="utf-8")
        git(welt.ticket, "add", "code.py")
        git(welt.ticket, "-c", "user.name=Probe",
            "-c", "user.email=probe@example.invalid", "commit", "-m", "Code")
        assert h.main(["run", "--worktree", str(welt.ticket),
                       "--main-root", str(welt.haupt), "--ausgangs-commit", code,
                       "--papier-ausgangs-commit", p1, "--papier", str(plan),
                       "--klasse", "3", "--welle-id", "TEST-9102"]) == 0
        assert gesehen == [p1]
        assert any(a == ("-C", str(welt.papier), "show", p2 + ":plan.md")
                   for a in calls)
        assert "Probe" in capsys.readouterr().out
