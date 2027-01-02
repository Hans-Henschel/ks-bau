"""W5 L6: `landen` findet unter POSIX den Ordner `<klon>/arbeit/ticket/<nr>-<kurz>` ueber den Zweig."""
import os

import pytest

from test_ticket_sitzung import _modul, git, umgebung  # noqa: F401  (umgebung = Fixture)

pytestmark = [
    pytest.mark.skipif(os.name == "nt", reason="bewusst: Zweig-Rueckfall gilt nur unter POSIX; Windows-Weg <basis>/<nr> bleibt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Die Tests legen echte git-Worktrees unter arbeit/ticket an und rufen git als Kindprozess auf; die Ordner-Suche ueber den Ticket-Zweig ist nur mit echtem git belegbar",
        zustaendig="ticket-1301",
    ),
]


def _zweig_ordner(u, nr="7", kurz="x"):
    ordner = u["klon"] / "arbeit" / "ticket" / ("%s-%s" % (nr, kurz))
    ordner.parent.mkdir(parents=True)
    git(u["klon"], "worktree", "add", "-b", "ticket/%s-%s" % (nr, kurz), str(ordner), "main")
    return ordner


class _Args:
    def __init__(self, wt):
        self.worktrees_dir = str(wt)


def test_ordner_wird_ueber_den_ticket_zweig_gefunden(umgebung, monkeypatch):
    u, ts = umgebung, _modul()
    ordner = _zweig_ordner(u)
    monkeypatch.chdir(ordner)
    gefunden = ts._landeordner_suchen(_Args(ordner.parent), "7")
    assert gefunden == ordner.resolve()
    assert ts._landeordner_pruefen(_Args(ordner.parent), gefunden, "7") == "ticket/7-x"
    # Beleg Hauptordner: der erste Eintrag von `git worktree list` ist der Klon auf main
    assert os.path.realpath(ts._hauptordner(gefunden)) == os.path.realpath(u["klon"])


def test_andere_nummer_oder_fremder_zweig_findet_nichts(umgebung, monkeypatch):
    u, ts = umgebung, _modul()
    ordner = _zweig_ordner(u)
    monkeypatch.chdir(ordner)
    assert ts._landeordner_suchen(_Args(ordner.parent), "8") == (ordner.parent / "8").resolve()
    monkeypatch.chdir(u["klon"])  # Zweig main
    assert ts._landeordner_suchen(_Args(ordner.parent), "7") == (ordner.parent / "7").resolve()


def test_vorhandener_basis_ordner_gewinnt(umgebung, monkeypatch):
    u, ts = umgebung, _modul()
    ordner = _zweig_ordner(u)
    (ordner.parent / "7").mkdir()
    monkeypatch.chdir(ordner)
    assert ts._landeordner_suchen(_Args(ordner.parent), "7") == (ordner.parent / "7").resolve()


def test_nur_pruefen_im_zweig_layout_findet_den_ordner(umgebung, monkeypatch, capsys):
    u, ts = umgebung, _modul()
    ordner = _zweig_ordner(u)
    monkeypatch.chdir(ordner)
    try:
        ts.main(["landen", "7", "--nur-pruefen", "--worktrees-dir", str(ordner.parent)])
    except SystemExit as exc:
        assert "Ordner fehlt" not in str(exc)
    assert "Ordner fehlt" not in capsys.readouterr().err
