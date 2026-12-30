"""#6080: echte Fern-Aufrufer bis zur ersetzten Orca-Prozessgrenze.

V5: ohne -n gemaess Bauauftrag; kein echtes Orca/PowerShell/zweiter Rechner.
Gefangener Fehler vor RED: terminal create startet kalter-stern statt ks-bau.
Schemas: klon_pfad und TicketOrdnerSuche.ist_fern_ticket (bestehende Konsumenten).
"""
import base64
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts import orca_ticket as ot


class GrenzeErreicht(BaseException):
    pass


class FernNaht:
    def __init__(self):
        self.repos = [
            {"id": "alt", "path": "D:/test/alt", "gitRemoteIdentity":
             {"canonicalKey": ot.KS_KENNUNG}},
            {"id": "bau", "path": "D:/test/bau", "gitRemoteIdentity":
             {"canonicalKey": "github.com/Hans-Henschel/ks-bau"}},
        ]
        self.eintraege = [self.ordner("bau", "D:/test/alt.worktrees/6080")]
        self.calls, self.git_calls = [], []
        self.herkunft = "ks-bau"
        self.liste_lesbar = True

    @staticmethod
    def ordner(repo, pfad):
        return {"id": repo + "::" + pfad, "repoId": repo, "path": pfad,
                "branch": "refs/heads/ticket/6080-test", "hostId": "local"}

    def orca(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("repo", "list"):
            return {"repos": self.repos}
        if args[:2] == ("worktree", "list"):
            if not self.liste_lesbar:
                raise ot.Abbruch("Liste nicht lesbar")
            return {"worktrees": self.eintraege, "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:2] == ("terminal", "create"), args
        raise GrenzeErreicht()

    def git(self, *args, **kwargs):
        self.git_calls.append((args, kwargs))
        if args == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/" + self.herkunft + ".git")
        assert args == ("merge-base", "HEAD", "origin/main")
        return SimpleNamespace(stdout=("a" if Path(kwargs.get("cwd", ot.ROOT)) == ot.ROOT else "b") * 40)

    def grundkopie_pfad(self, projekt):
        return "D:/caller/" + projekt


@pytest.fixture
def fern(monkeypatch):
    monkeypatch.setattr(ot, "lade_rechner", lambda: {"ziel": {"klon": "D:/test/alt"}})
    monkeypatch.setattr(ot, "eltern_selektor", lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("kein Starter")))
    monkeypatch.setattr(ot, "planer_zuordnen", lambda *a, **k: [])
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    return FernNaht()


def lauf(fern, befehl="ende"):
    args = SimpleNamespace(rechner="ziel", ticket="6080", nr="6080", hans_wort="ja", pruefen=True,
                           rolle=None, agent=None, model=None, selbst=False, abbrechen=False,
                           geprueft=False, trotzdem=False, selbst_lauf=None, zeichen=None)
    if befehl == "neustart":
        return ot.fern_neustart(fern, args, "test-session")
    return {"ende": ot.fern_beenden, "ruhen": ot.fern_ruhen}[befehl](fern, args)


def terminal(fern):
    return next(c for c in fern.calls if c[:2] == ("terminal", "create"))


def code(fern):
    cmd = terminal(fern)[-1]
    return base64.b64decode(re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", cmd)[1]).decode()


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_fern_weg_nutzt_ks_bau_klon(fern, befehl):
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    t = terminal(fern)
    assert t[t.index("--worktree") + 1] == "path:D:/test/bau"
    assert "Set-Location -LiteralPath 'D:/test/bau'" in t[-1]
    assert "_ks_klon = 'D:/test/bau'" in code(fern)
    assert "cwd=_ks_klon" in code(fern)
    assert sum(c[:2] == ("worktree", "list") for c in fern.calls) == 1
    assert sum(c[:2] == ("repo", "list") for c in fern.calls) == 1


@pytest.mark.parametrize("schalter,alt,lesbar,erwartet", [
    ("ks-bau", False, True, "bau"), ("alt", False, True, "alt"),
    ("ks-bau", True, True, "alt"), ("ks-bau", False, False, "bau"),
    ("alt", False, False, "alt")])
def test_6080_auf_startet_im_ks_bau_klon(fern, monkeypatch, schalter, alt, lesbar, erwartet):
    monkeypatch.setenv("KS_TICKET_WEG", schalter)
    fern.liste_lesbar = lesbar
    if alt:
        fern.eintraege[0]["repoId"] = "alt"
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    with pytest.raises(GrenzeErreicht):
        ot.fern_starten(fern, args, "test-session", "ticket")
    assert terminal(fern)[terminal(fern).index("--worktree") + 1] == "path:D:/test/" + erwartet
    assert "Set-Location -LiteralPath 'D:/test/" + erwartet + "'" in terminal(fern)[-1]


@pytest.mark.parametrize("herkunft,alt", [("ks-bau", False), ("kalter-stern", False),
                                           ("ks-bau", True), ("kalter-stern", True)])
def test_6080_vergleichs_commit_aus_code_repo(fern, herkunft, alt):
    fern.herkunft = herkunft
    if alt:
        fern.eintraege[0]["repoId"] = "alt"
    with pytest.raises(GrenzeErreicht):
        lauf(fern)
    repo = "kalter-stern" if alt else "ks-bau"
    erwartet = ot.ROOT if herkunft == repo else Path(fern.grundkopie_pfad(repo))
    gelesen = [kw.get("cwd", ot.ROOT) for args, kw in fern.git_calls if args[0] == "merge-base"]
    assert gelesen == [erwartet]
    assert repr(("a" if herkunft == repo else "b") * 40) in code(fern)


def test_6080_alt_ordner_bleibt_bei_kalter_stern(fern, capsys):
    fern.eintraege[0]["repoId"] = "alt"
    with pytest.raises(GrenzeErreicht):
        lauf(fern)
    assert "path:D:/test/alt" in terminal(fern)
    assert "kalter-stern" in capsys.readouterr().err


@pytest.mark.parametrize("laufwerk", ["D", "E"])
@pytest.mark.parametrize("prunable", [False, True])
def test_6080_alt_ordner_unter_anderem_dach(fern, capsys, laufwerk, prunable):
    # Fehler vor RED: anderes Dach/prunable startet ks-bau statt kalter-stern.
    fern.eintraege = [dict(fern.ordner("alt", laufwerk + ":/test/anderes.worktrees/6080"),
                           prunable=prunable)]
    with pytest.raises(GrenzeErreicht):
        lauf(fern)
    t = terminal(fern)
    assert t[t.index("--worktree") + 1] == "path:D:/test/alt"
    assert "Set-Location -LiteralPath 'D:/test/alt'" in t[-1]
    assert "_ks_klon = 'D:/test/alt'" in code(fern)
    assert "kalter-stern" in capsys.readouterr().err


def test_6080_papier_ordner_ist_kein_alt_ordner(fern, capsys):
    fern.eintraege.append(fern.ordner("alt", "D:/ablage/kalter-stern/6080"))
    with pytest.raises(GrenzeErreicht):
        lauf(fern)
    assert "path:D:/test/bau" in terminal(fern)
    assert "kalter-stern" not in capsys.readouterr().err


@pytest.mark.parametrize("fehler", ["fehlt", "mehrdeutig"])
def test_6080_ohne_ks_bau_klon_kein_rueckfall(fern, fehler):
    if fehler == "fehlt":
        fern.repos.pop()
        fern.eintraege = []  # #6080: fehlender Klon ohne zusaetzlich unbekannte Ordner-Herkunft.
    else:
        fern.repos.append(dict(fern.repos[-1], path="D:/test/bau2"))
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        lauf(fern)
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)


@pytest.mark.parametrize("fehler", ["unbekannt", "beide"])
def test_6080_unklare_herkunft_sperrt(fern, fehler):
    if fehler == "unbekannt":
        fern.eintraege[0]["repoId"] = "nicht-gelistet"
    else:
        # V7: Vertrag 3 verlangt direkten .worktrees-Elternordner; Sperr-Assert bleibt gleich.
        fern.eintraege.append(fern.ordner("alt", "D:/test/anderes.worktrees/6080"))
    with pytest.raises(ot.Abbruch, match="Herkunft"):
        lauf(fern)
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)
