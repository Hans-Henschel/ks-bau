"""`auf <nr>` eines geruhten Tickets, dessen Zweig schon einen Pull-Request hat (B'8, Messzeile M9).

Testgrenze: faengt falsche Reihenfolge, falschen Stand und Sperre nach Abbruch; faengt nicht das Verhalten der
echten Orca-App (dafuer M9 am Probe-Ticket). Echtes git an Wegwerf-Repos in tmp_path; Orca ist wie gemessen
nachgebaut: Gibt es zum Zweig einen Pull-Request, nimmt Orca den naechsten Namen, ausser der Zweig steht lokal
auf demselben Commit wie `--base-branch`.
"""
import pytest

from scripts import orca_ticket as ot
from test_wksbau6_b7_u3 import _g
from test_wksbau6_b7_u6 import _AufEchtGit

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ob ein lokaler Zweig steht, auf welchem Kopf und wo er ausgecheckt ist, belegt nur "
                         "echtes git (bare Repos in tmp_path)",
    zustaendig="W-KSBAU-6-B8",
)


def _lokaler_kopf(repo, zweig):
    """Kopf des lokalen Zweigs oder "" (fehlt)."""
    return _g(repo, "for-each-ref", "--format=%(objectname)", f"refs/heads/{zweig}").strip()


class _AufMitAntrag(_AufEchtGit):
    """Orca mit vorhandenem Pull-Request; `bricht` laesst die naechste Ordner-Anlage scheitern."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.bei_anlage = []          # Kopf des lokalen Zweigs im Augenblick jeder Ordner-Anlage
        self.bricht = False

    def orca(self, *args):
        if args[:2] == ("worktree", "create"):
            branch = args[args.index("--branch") + 1]
            self.bei_anlage.append(_lokaler_kopf(self.klon, branch))
            if self.bricht:
                self.log.append(("orca", *args))
                raise ot.OrcaAusfall("antwortet nicht")
            basis = _g(self.klon, "rev-parse", args[args.index("--base-branch") + 1]).strip()
            if self.bei_anlage[-1] != basis:
                args = list(args)
                args[args.index("--branch") + 1] = branch + "-2"
                args[args.index("--name") + 1] += "-2"
        return super().orca(*args)

    def anlagen(self):
        return [c for c in self.log if c[:3] == ("orca", "worktree", "create")]


def test_gesicherter_zweig_steht_lokal_bevor_orca_anlegt(tmp_path, monkeypatch):
    """Gefangener Fehler: Orca vergibt einen zweiten Zweig, das Ticket oeffnet nicht."""
    w = _AufMitAntrag(tmp_path, monkeypatch)
    assert _lokaler_kopf(w.klon, w.zweig) == ""
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.bei_anlage == [w.code_sha]
    ordner = w.basis_dir / "2700"
    assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == w.zweig
    assert _g(ordner, "rev-parse", "HEAD").strip() == w.code_sha
    assert _g(w.klon, "branch", "--list", "ticket/2700-*", "--format=%(refname:short)").split() == [w.zweig]


def test_lokaler_zweig_auf_gesichertem_stand_ist_kein_hindernis(tmp_path, monkeypatch, capsys):
    """Gefangener Fehler: nach einem Abbruch sperrt der selbst angelegte Zweig jeden weiteren Aufruf; ein Zweig
    mit eigener Arbeit wird uebergangen."""
    w = _AufMitAntrag(tmp_path, monkeypatch)
    w.bricht = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert _lokaler_kopf(w.klon, w.zweig) == w.code_sha          # nichts geloescht
    w.bricht = False
    _g(w.haupt, "branch", w.zweig, w.papier_sha)                 # Papier-Seite: derselbe Rest

    # Eigene Arbeit auf dem lokalen Zweig, ausgecheckt, oder ein zweiter Zweig: Abbruch wie bisher.
    fremd = _g(w.klon, "rev-parse", "origin/main").strip()
    woanders = tmp_path / "woanders"

    def kein_kopf_gleich():
        _g(w.klon, "branch", "-f", w.zweig, fremd)
        return lambda: _g(w.klon, "branch", "-f", w.zweig, w.code_sha)

    def ausgecheckt():          # Papier-Seite: ein fremder Code-Ordner auf dem Zweig bricht schon frueher ab
        _g(w.haupt, "worktree", "add", str(woanders), w.zweig)
        return lambda: _g(w.haupt, "worktree", "remove", str(woanders))

    def zweiter_lokal():
        _g(w.klon, "branch", "ticket/2700-eigen", w.code_sha)
        return lambda: _g(w.klon, "branch", "-D", "ticket/2700-eigen")

    def nicht_auf_origin():
        _g(w.klon, "push", "origin", "--delete", w.zweig)
        return lambda: _g(w.klon, "push", "origin", f"{w.zweig}:{w.zweig}")

    for setzen in (kein_kopf_gleich, ausgecheckt, zweiter_lokal, nicht_auf_origin):
        zurueck = setzen()
        try:
            anlagen, kopf = len(w.anlagen()), _lokaler_kopf(w.klon, w.zweig)
            capsys.readouterr()
            assert ot.main(["auf", "2700"], naht=w) == 1, setzen.__name__
            assert "ruhen --ticket 2700" in capsys.readouterr().err, setzen.__name__
            assert len(w.anlagen()) == anlagen and _lokaler_kopf(w.klon, w.zweig) == kopf, setzen.__name__
        finally:
            zurueck()

    assert ot.main(["auf", "2700"], naht=w) == 0
    for ordner, sha in ((w.basis_dir / "2700", w.code_sha), (w.papier_soll("2700"), w.papier_sha)):
        assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == w.zweig
        assert _g(ordner, "rev-parse", "HEAD").strip() == sha
