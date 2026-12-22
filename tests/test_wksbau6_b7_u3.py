"""W-KSBAU-6 B'7.3b (U3), Teil (b): Weg-Erkennung bestehender Tickets (`weg_von()` und ihre Einsatzstellen).

Nur Wegwerf-Git im Temp-Ordner und Fakes an der Naht, kein Netz, kein echtes `gh`, kein Orca.
Testgrenzen (Plan B'7.3b): faengt Weg-Erkennung und ihre Einsatzstellen gegen Fakes und Wegwerf-Git; faengt nicht:
das echte Orca, das echte `git worktree add`, ein `ks-bau`-Ticket mit gelandetem und geloeschtem Code-Zweig bei noch
stehendem Papier-Zweig (der endet laut, T7-56).
H6: Git-Kinder mit 30 s Sicherungsdeckel, DEVNULL.
"""
import json
import os
import shutil
import stat
import subprocess
from types import SimpleNamespace

import pytest

from test_orca_ticket import FakeAuf, FakeNeustart
from test_orca_ticket_raeum_b5 import FakeKsBauEnde
from scripts import orca_ticket as ot
import ticket_sitzung as ts

_ECHT_GIT = ts.git          # vor jedem Test-Eingriff: der echte Prozess-Weg der Legacy-Naht

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Wegwerf-Git (bare Repos, Klone) belegt die Herkunfts-Lesung; ein Fake wuerde sie nur behaupten",
    zustaendig="ticket-5280 (W-KSBAU-6 B′7.3b (b))",
)


def _g(cwd, *args):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                       cwd=str(cwd), capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, check=False)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout


def _bare(wurzel, name):
    """`<wurzel>/owner/<name>.git` mit einem Start-Commit auf `main`."""
    bare = wurzel / "owner" / (name + ".git")
    bare.parent.mkdir(parents=True, exist_ok=True)
    _g(wurzel, "init", "--bare", "-b", "main", str(bare))
    start = wurzel / ("start-" + name)
    _g(wurzel, "clone", str(bare), str(start))
    (start / "a.txt").write_text("x", encoding="utf-8")
    _g(start, "add", ".")
    _g(start, "commit", "-m", "init")
    _g(start, "push", "origin", "HEAD:main")
    return bare


def _klonen(bare, ziel):
    ziel.parent.mkdir(parents=True, exist_ok=True)
    _g(ziel.parent, "clone", str(bare), str(ziel))
    return ziel


def _rm(pfad):
    def frei(fkt, p, _):
        os.chmod(p, stat.S_IWRITE)
        fkt(p)
    shutil.rmtree(pfad, onerror=frei)


LESEND = ("remote", "ls-remote", "rev-parse")


def _nur_lesend(protokoll):
    return all(a[0] in LESEND or a[:2] == ("branch", "--list") for a in protokoll)


class Welt:
    """Zwei bare Repos (`ks-bau`, `kalter-stern`), der Klon, der Papier-Hauptordner; `gh` ist ein Ersatz."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.ablage = tmp_path / "ablage"
        self.ks_bare = _bare(tmp_path, "ks-bau")
        self.alt_bare = _bare(tmp_path, "kalter-stern")
        self.klon = _klonen(self.ks_bare, self.ablage / "ks-bau" / "_haupt")
        self.haupt = _klonen(self.alt_bare, tmp_path / "papier-haupt")
        self.kommentare, self.marken, self.protokoll, self.gh_aufrufe = [], [], [], []
        monkeypatch.delenv("KS_TICKET_WEG", raising=False)
        monkeypatch.setattr(ts, "_ablage", lambda: self.ablage)
        monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(self.haupt))

        def spur(*args, **kw):
            self.protokoll.append(args)
            return _ECHT_GIT(*args, **kw)
        monkeypatch.setattr(ts, "git", spur)
        monkeypatch.setattr(ts, "_gh", self.gh)

    def gh(self, *args, zeit=None):
        self.gh_aufrufe.append(args)
        assert args[:2] == ("issue", "view"), args
        return json.dumps({"labels": [{"name": m} for m in self.marken],
                           "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in self.kommentare]})

    def ordner(self, name, bare):
        return _klonen(bare, self.tmp / name)

    def zweig_im_klon(self, nr, lokal=True, auf_origin=True):
        name = "ticket/%s-x" % nr
        _g(self.klon, "branch", name)
        if auf_origin:
            _g(self.klon, "push", "origin", name)
        if not lokal:
            _g(self.klon, "branch", "-D", name)
        return name

    def zweig_im_papier(self, nr):
        name = "ticket/%s-x" % nr
        _g(self.haupt, "branch", name)
        return name

    def papier_ordner(self, nr):
        ordner = _klonen(self.alt_bare, self.ablage / "kalter-stern" / nr)
        _g(ordner, "checkout", "-b", "ticket/%s-x" % nr)
        return ordner


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


# --- T7-41 / T7-60 --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("schalter", ["", "alt", "ks-bau"])
def test_weg_von_ordner_entscheidet_an_der_eigenen_herkunft_nie_still_alt(welt, monkeypatch, schalter):
    """T7-41: die Herkunft des Ordners entscheidet, nie der Schalter; Unklares endet laut, ohne Wirkung."""
    monkeypatch.setenv("KS_TICKET_WEG", schalter)
    ks, alt = welt.ordner("o_ks", welt.ks_bare), welt.ordner("o_alt", welt.alt_bare)
    gross = welt.tmp / "gross"
    gross.mkdir()
    _g(gross, "init", "-b", "main")
    _g(gross, "remote", "add", "origin", "https://github.com/Owner/KS-Bau.git")
    for klon_da in (True, False):
        if not klon_da:
            _rm(welt.klon)
        assert ts.weg_von("9601", ks) == "ks-bau"
        assert ts.weg_von("9601", alt) == "alt"
        assert ts.weg_von(9601, gross) == "ks-bau"            # ohne Beachtung von Gross-/Kleinschreibung

    kein_git = welt.tmp / "kein_git"
    kein_git.mkdir()
    ohne_origin = welt.tmp / "ohne_origin"
    ohne_origin.mkdir()
    _g(ohne_origin, "init", "-b", "main")
    fremd = welt.tmp / "fremd"
    fremd.mkdir()
    _g(fremd, "init", "-b", "main")
    _g(fremd, "remote", "add", "origin", "https://github.com/o/anderes.git")
    aehnlich = welt.tmp / "aehnlich"            # endet auf `mein-ks-bau`, nicht auf `/ks-bau`
    aehnlich.mkdir()
    _g(aehnlich, "init", "-b", "main")
    _g(aehnlich, "remote", "add", "origin", "https://github.com/o/mein-ks-bau.git")
    for ordner, adresse in ((kein_git, ""), (ohne_origin, ""), (fremd, "anderes.git"), (aehnlich, "mein-ks-bau")):
        welt.protokoll.clear()
        with pytest.raises(SystemExit) as exc:
            ts.weg_von("9601", ordner)
        text = str(exc.value.code)
        assert "Weg von #9601 nicht bestimmbar" in text and str(ordner) in text and "nichts geaendert" in text
        assert adresse in text
        assert _nur_lesend(welt.protokoll)

    def kaputt(*a, **k):
        raise OSError("git nicht startbar")
    monkeypatch.setattr(ts, "git", kaputt)
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9601", ks)
    assert "nicht bestimmbar" in str(exc.value.code) and str(ks) in str(exc.value.code)


def test_weg_von_ordner_mit_fehlendem_klon_bleibt_ks_bau(welt):
    """T7-60: ein fehlender Klon macht keinen ks-bau-Ordner zu `alt` (Rechner ohne Klon)."""
    ks, alt = welt.ordner("o_ks", welt.ks_bare), welt.ordner("o_alt", welt.alt_bare)
    _rm(welt.klon)
    assert not welt.klon.exists()
    assert ts.weg_von("9602", ks) == "ks-bau"
    assert ts.weg_von("9602", alt) == "alt"


# --- T7-42 / T7-56 --------------------------------------------------------------------------------------------

def test_weg_von_ohne_ordner_nimmt_klon_zweig_papier_ordner_und_vermerk(welt):
    """T7-42: Zweig im Klon (lokal und nur auf origin), Papier-Ordner, Ruhe-Vermerk, Marke, nichts."""
    assert ts.weg_von("9610") is None                                    # (2e) kein Zweig, kein Ordner
    assert welt.gh_aufrufe == []
    welt.zweig_im_klon("9611")                                           # lokal und auf origin
    assert ts.weg_von("9611") == "ks-bau"
    welt.zweig_im_klon("9612", lokal=False)                              # nur auf origin des Klons
    assert ts.weg_von("9612") == "ks-bau"
    welt.papier_ordner("9613")                                           # Papier-Ordner
    assert ts.weg_von("9613") == "ks-bau"
    welt.zweig_im_papier("9614")                                         # nur Papier-Repo + Vermerk ohne ks-bau-Paar
    welt.kommentare = ["<!-- ks-ruht #9614 ticket/9614-x@" + "a" * 40 + " -->\nRuhen"]
    assert ts.weg_von("9614") == "alt"
    welt.zweig_im_papier("9615")                                         # Vermerk mit ks-bau:-Paar
    welt.kommentare = ["<!-- ks-ruht #9615 kalter-stern:ticket/9615-x@%s ks-bau:ticket/9615-x@%s -->\nRuhen"
                       % ("a" * 40, "b" * 40)]
    assert ts.weg_von("9615") == "ks-bau"
    welt.zweig_im_papier("9616")                                         # Marke projekt:ks-bau
    welt.kommentare, welt.marken = [], ["projekt:ks-bau"]
    assert ts.weg_von("9616") == "ks-bau"


def test_weg_von_unklare_lage_bricht_laut_ab_nie_still_alt(welt):
    """T7-56: Zweig nur im Papier-Repo ohne Vermerk und Marke; beide Repos mit widersprechendem Vermerk."""
    welt.zweig_im_papier("9620")
    welt.protokoll.clear()
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9620")
    assert "Weg von #9620 nicht eindeutig" in str(exc.value.code) and "Papier-Repo: ja" in str(exc.value.code)
    assert "nichts geaendert" in str(exc.value.code)
    assert _nur_lesend(welt.protokoll)
    welt.zweig_im_klon("9621")
    welt.zweig_im_papier("9621")
    welt.kommentare = ["<!-- ks-ruht #9621 ticket/9621-x@" + "a" * 40 + " -->\nRuhen"]
    welt.protokoll.clear()
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9621")
    assert "nicht eindeutig" in str(exc.value.code) and "ks-bau-Klon: ja" in str(exc.value.code)
    assert _nur_lesend(welt.protokoll)
    # ein Klon, der da, aber nicht lesbar ist, endet laut (kein Git-Ordner)
    _rm(welt.klon / ".git")
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9622")
    assert "nicht bestimmbar" in str(exc.value.code) and "ks-bau-Klon" in str(exc.value.code)


def test_starten_und_ende_legen_bei_unklarer_lage_nichts_an(tmp_path, monkeypatch, capsys):
    """T7-56 (Einsatzstellen): `auf` und `ende` brechen bei unklarer Lage vor jeder Wirkung ab."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w.weg_vermerk = False                                     # kein Ruhe-Vermerk, keine Marke am Ticket
    w.remote_zweige = {"ticket/2700-x": "d" * 40}            # Zweig im Papier-Repo
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "nicht eindeutig" in capsys.readouterr().err
    assert [c for c in w.log if c[:3] == ("orca", "worktree", "create")] == []
    assert not any(c[:3] == ("orca", "agent", "launch") for c in w.log)
    e = _FakeEnde(tmp_path / "ende", monkeypatch)
    e.papier.rmdir()
    e.p_reg = False
    e.state = "OPEN"
    e.klon_wt = False
    e.entry = False
    e.branch = False
    e.p_branch = True                                         # nur Papier-Zweig, kein Vermerk
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        ot.ohne_ordner_beenden(e, "2118", "ja", False)
    assert e.effects == []


# --- T7-43 ----------------------------------------------------------------------------------------------------

class _FakeEnde(FakeKsBauEnde):
    """FakeKsBauEnde plus die zwei neuen Lesungen von `weg_von()` (origin des Klons, Marken und Kommentare)."""

    def __init__(self, tmp_path, monkeypatch):
        tmp_path.mkdir(parents=True, exist_ok=True)
        super().__init__(tmp_path, monkeypatch)
        self.kommentare = []
        self.marken = []
        self.remote_ticket_zweige = []

    def git(self, *args, **kw):
        if args[:2] == ("ls-remote", "--heads"):
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="".join("%s\trefs/heads/%s\n" % ("d" * 40, n)
                                                  for n in self.remote_ticket_zweige), returncode=0)
        return super().git(*args, **kw)

    def gh(self, *args):
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            return json.dumps({"labels": [{"name": m} for m in self.marken],
                               "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in self.kommentare]})
        return super().gh(*args)


def test_ende_ordnerloses_alt_ticket_unter_vorgabe_ks_bau_nimmt_das_alt_tor(tmp_path, monkeypatch):
    """T7-43 (V3): Schalter leer (Vorgabe `ks-bau`), ordnerloses Ticket ohne Klon-Zweig: Alt-Tor; mit Zweig im Klon: ks-bau-Tor."""
    w = _FakeEnde(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w.state = "OPEN"
    w.papier.rmdir()
    w.p_reg = w.p_branch = False
    w.klon_wt = False
    w.entry = False
    w.branch = False                                          # kein Zweig im Klon
    antwort = ot.ohne_ordner_beenden(w, "2118", "ja", True)
    assert "Praxis-Lauf: gruen" in antwort and "Landung in zwei Repos" not in antwort
    pr = [c for c in w.calls if c[:3] == ("gh", "pr", "list")]
    assert pr and all("--repo" not in c for c in pr)
    w.branch = True                                           # Zweig im Klon: das ks-bau-Tor
    antwort = ot.ohne_ordner_beenden(w, "2118", "ja", True)
    assert "Landung in zwei Repos" in antwort


# --- T7-44 ----------------------------------------------------------------------------------------------------

def test_auf_geruhtes_alt_ticket_ohne_schalter_setzt_auf_dem_gesicherten_zweig_auf(tmp_path, monkeypatch):
    """T7-44 (V4): Ruhe-Vermerk ohne ks-bau-Paar, Schalter leer: Aufsetzen auf dem gesicherten Zweig, im Klon entsteht nichts."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w.ruhe_vermerk = True
    w.remote_zweige = {"ticket/2700-x": "d" * 40}
    klon_aufrufe = []
    monkeypatch.setattr(ts, "ks_bau_klon", lambda: klon_aufrufe.append(1) or pytest.fail("ks-bau-Klon gefragt"))
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = [c for c in w.log if c[:3] == ("orca", "worktree", "create")]
    assert create[create.index("--branch") + 1] == "ticket/2700-x"
    assert create[create.index("--base-branch") + 1] == "origin/ticket/2700-x"
    assert klon_aufrufe == [] and not (tmp_path / "ablage" / "ks-bau").exists()


# --- T7-45 ----------------------------------------------------------------------------------------------------

def test_neustart_und_auf_alt_ordner_legen_kein_papier_werkstueck_an(tmp_path, monkeypatch):
    """T7-45 (V8): Alt-Ordner, Schalter leer: kein `werkstueck_starten` fuer das Papier; ein Ordner aus ks-bau bekommt es."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeNeustart(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    aufrufe = []

    def werkstueck_starten(naht, projekt, ziel, pruefen=False):
        aufrufe.append((projekt, pruefen))
        return str(tmp_path / "papier-werkstueck")
    monkeypatch.setattr(ot, "werkstueck_starten", werkstueck_starten)
    plan = ot.neustart_plan(w, "2700", "sess-mini-1")
    assert plan["startbar"] and aufrufe == []                                  # neustart_plan
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert aufrufe == []                                                       # sitzung_vorbereiten
    w.herkunft[w.ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    ot.neustart_plan(w, "2700", "sess-mini-1")
    assert aufrufe == [(ts.PAPIER_PROJEKT, True)]


# --- T7-46 ----------------------------------------------------------------------------------------------------

def test_worktrees_sieht_ks_bau_ordner_auch_bei_alt_und_bricht_ohne_klon_nicht_ab(tmp_path, monkeypatch):
    """T7-46 (V5): dieselbe Ordnerliste bei `alt` und `ks-bau`; ohne Klon nur Alt-Ordner; ein Klon ohne Git: keine zweite Quelle."""
    klon = tmp_path / "ks-bau" / "_haupt"
    (klon / ".git").mkdir(parents=True)
    aufrufe = []

    def git(*args, **kw):
        aufrufe.append(kw.get("cwd"))
        roh = (f"worktree {tmp_path / '9102'}\0branch refs/heads/ticket/9102-x\0\0"
               if kw.get("cwd") == klon else "")
        return SimpleNamespace(stdout=roh)
    pfad = {"klon": klon}
    monkeypatch.setattr(ts, "grundkopie_von", lambda projekt: pfad["klon"])
    n = SimpleNamespace(git=git, grundkopie_pfad=lambda projekt: pfad["klon"])
    ergebnisse = []
    for schalter in ("alt", "ks-bau", ""):
        monkeypatch.setenv("KS_TICKET_WEG", schalter)
        ergebnisse.append([(z.nr, z.repo) for z in ot.worktrees(n)])
    assert ergebnisse == [[("9102", klon)]] * 3
    pfad["klon"] = tmp_path / "fehlt"                       # kein Klon: keine zweite Quelle, kein Abbruch
    aufrufe.clear()
    assert ot.worktrees(n) == [] and aufrufe == [None]
    kein_git = tmp_path / "kein-git"
    kein_git.mkdir()
    pfad["klon"] = kein_git                                  # Klon ohne Git: dasselbe
    assert ot.worktrees(n) == []
    assert klon not in aufrufe


def test_worktrees_liest_den_klon_ueber_die_naht_nicht_am_echten_rechner(tmp_path, monkeypatch):
    """T7-46 (Runde 2): ein echter Klon auf dem Rechner darf eine Test-Naht, die ihn verneint, nicht umgehen (Ursache der 50 roten Tests)."""
    echt = tmp_path / "echter-klon"
    (echt / ".git").mkdir(parents=True)
    monkeypatch.setattr(ts, "grundkopie_von", lambda projekt: echt)
    aufrufe = []

    def git(*args, **kw):
        aufrufe.append(kw.get("cwd"))
        return SimpleNamespace(stdout="")
    n = SimpleNamespace(git=git, grundkopie_pfad=lambda projekt: tmp_path / "nicht-vorhanden")
    assert ot.worktrees(n) == [] and aufrufe == [None]
