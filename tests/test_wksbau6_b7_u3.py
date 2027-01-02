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
import sys
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_orca_ticket import FakeAuf, FakeNeustart
from test_orca_ticket_raeum_b5 import FakeKsBauEnde
from scripts import orca_ticket as ot
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs

_ECHT_GIT = ts.git          # vor jedem Test-Eingriff: der echte Prozess-Weg der Legacy-Naht

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Wegwerf-Git (bare Repos, Klone) belegt die Herkunfts-Lesung; ein Fake wuerde sie nur behaupten",
    zustaendig="ticket-5280 (W-KSBAU-6 B′7.3b (b))",
)


@pytest.fixture(autouse=True)
def _repo_name_nicht_gemerkt():
    """#6506: gemerkte Repo-Namen gelten je Test."""
    ot.wurzeln._REPO_GEMERKT.clear()
    yield
    ot.wurzeln._REPO_GEMERKT.clear()


def _g(cwd, *args):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                       cwd=str(cwd), capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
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


# --- W-KSBAU-9.2: Lande-Halt --------------------------------------------------------------------------------------


def test_landen_unbekannter_ort_haelt_an(welt):
    """Gefangener Fehler: eine neue Datei an unbekanntem Ort rutscht in die Werkstatt, oder ein Bauplan blockiert.
    Echte Sortierliste und echter Git-Vergleich in `_werkzeug_in_kalter_stern()`."""
    ordner = welt.ordner("o_werk", welt.alt_bare)
    regel_pfad = "config/ks_bau_sortierung.json"
    echt = Path(__file__).resolve().parents[1] / regel_pfad
    _schreibe(ordner, regel_pfad, echt.read_text(encoding="utf-8"))
    _g(ordner, "add", "-A")
    _g(ordner, "commit", "-m", "Sortierliste")
    _g(ordner, "push", "origin", "HEAD:main")
    _schreibe(ordner, "docs/" + "vorhaben/neu/BAUPLAN_X.md", "Plan\n")
    _g(ordner, "add", "-A")
    _g(ordner, "commit", "-m", "Bauplan")
    assert ts._werkzeug_in_kalter_stern(ordner, None) == ("", "", "")
    _schreibe(ordner, "neu/anleitung.md", "Anleitung\n")
    _g(ordner, "add", "-A")
    _g(ordner, "commit", "-m", "Anleitung")
    mangel, _, _ = ts._werkzeug_in_kalter_stern(ordner, None)
    assert mangel.startswith("ABBRUCH: 1 Dateien"), mangel
    assert "neu/anleitung.md" in mangel.splitlines() and "BAUPLAN_X" not in mangel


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
    assert not any(args[0] == "fetch" for args, _ in e.protokoll_git)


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

    def papier_soll(self, nr):
        return self.papier

    def papier_vorhanden(self, nr, code_ordner=None):
        return self.papier if os.path.lexists(self.papier) else None

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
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
    vor = len(w.calls)
    w.branch = True                                           # Zweig im Klon: das ks-bau-Tor
    antwort = ot.ohne_ordner_beenden(w, "2118", "ja", True)
    # V7 (B′7.3b (c), #5280; U6 F8): das ks-bau-Tor liest Code- und Papier-Antrag mit explizitem `--repo`;
    # nach `w.branch = True` muss eine Abfrage mit `--repo Hans-Henschel/ks-bau` dabei sein und keine ohne `--repo`.
    assert "Landung in zwei Repos" not in antwort
    pr_nach = [c for c in w.calls[vor:] if c[:3] == ("gh", "pr", "list")]
    assert pr_nach and any(c[-2:] == ("--repo", "Hans-Henschel/ks-bau") for c in pr_nach)
    assert all("--repo" in c for c in pr_nach)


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


# --- Runde 5 (Audit cr-c6c5d3ae10a1-37ff6d8-2 bis -6): Unterfaelle von T7-41 bis T7-46 --------------------------

def _ist_netz(a):
    return a[0] == "ls-remote"


def test_weg_von_ohne_ordner_fragt_origin_erst_wenn_lokal_nichts_steht(welt):
    """T7-42 (cr-6): Papier-Ordner und lokale Zweige zuerst; origin (Netz) nur, wenn lokal nichts steht;
    ein defektes origin des Klons blockiert den klaren Fall mit Papier-Ordner nicht."""
    welt.zweig_im_klon("9630", auf_origin=False)                          # nur lokal, nie gepusht
    welt.protokoll.clear()
    assert ts.weg_von("9630") == "ks-bau"
    # V7-Begruendung (Runde 7, gc-s1-v0-1): ohne Papier-Ordner liest die Erkennung auch origin des Papier-Repos (ein
    # lokaler Klon-Zweig darf diese Abfrage nicht unterdruecken); die Klon-Abfrage entfaellt, der lokale Zweig steht.
    assert [a for a in welt.protokoll if _ist_netz(a)] == [("ls-remote", "--heads", "origin", "ticket/9630-*")]
    welt.papier_ordner("9631")
    _g(welt.klon, "remote", "set-url", "origin", str(welt.tmp / "gibt-es-nicht.git"))   # Klon-origin unerreichbar
    _g(welt.haupt, "remote", "set-url", "origin", str(welt.tmp / "gibt-es-auch-nicht.git"))
    welt.protokoll.clear()
    assert ts.weg_von("9631") == "ks-bau"                                  # Papier-Ordner vor jeder Klon-Abfrage
    assert not any(_ist_netz(a) for a in welt.protokoll)
    # V7-Begruendung (Runde 6, gc-1): ein Alt-Ergebnis braucht den Beleg "im Klon weder lokal noch auf origin"; die
    # Klon-Abfrage (Netz) ist hier Pflicht, nur die des Papier-Repos entfaellt (lokaler Papier-Zweig + Vermerk).
    _g(welt.klon, "remote", "set-url", "origin", str(welt.ks_bare))
    welt.zweig_im_papier("9632")
    welt.kommentare = ["<!-- ks-ruht #9632 ticket/9632-x@" + "a" * 40 + " -->\nRuhen"]
    welt.protokoll.clear()
    assert ts.weg_von("9632") == "alt"
    assert [a for a in welt.protokoll if _ist_netz(a)] == [("ls-remote", "--heads", "origin", "ticket/9632-*")]
    _g(welt.klon, "remote", "set-url", "origin", str(welt.tmp / "gibt-es-nicht.git"))
    welt.protokoll.clear()
    with pytest.raises(SystemExit) as exc:                                 # nichts lokal: jetzt wird origin gefragt und endet laut
        ts.weg_von("9633")
    assert "origin" in str(exc.value.code) and "nichts geaendert" in str(exc.value.code)
    assert any(_ist_netz(a) for a in welt.protokoll)


def test_weg_von_lokaler_papier_zweig_unterdrueckt_die_suche_nach_dem_origin_zweig_des_klons_nicht(welt):
    """T7-42 (Runde 6, gc-1): lokaler Papier-Zweig + Klon-Zweig nur auf origin + Alt-Vermerk ist nie still `alt`."""
    welt.zweig_im_klon("9650", lokal=False)                                # nur auf origin des Klons
    welt.zweig_im_papier("9650")
    welt.kommentare = ["<!-- ks-ruht #9650 ticket/9650-x@" + "a" * 40 + " -->\nRuhen"]
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9650")
    assert "nicht eindeutig" in str(exc.value.code) and "ks-bau-Klon: ja" in str(exc.value.code)
    welt.zweig_im_klon("9651", lokal=False)                                # ohne Papier-Zweig: ks-bau (2a)
    assert ts.weg_von("9651") == "ks-bau"


def test_weg_von_jede_gemischte_beleglage_bei_zweigen_in_beiden_repos_bricht_ab(welt):
    """T7-56 (Runde 6, gc-2): Zweige in beiden Repos: `{alt, ks-bau}` (Vermerk alt, Marke ks-bau) bricht ab; nur `{ks-bau}` gibt ks-bau."""
    for nr in ("9660", "9661"):
        welt.zweig_im_klon(nr)
        welt.zweig_im_papier(nr)
    welt.marken = ["projekt:ks-bau"]
    welt.kommentare = ["<!-- ks-ruht #9660 ticket/9660-x@" + "a" * 40 + " -->\nRuhen"]
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9660")
    assert "nicht eindeutig" in str(exc.value.code) and "nichts geaendert" in str(exc.value.code)
    welt.kommentare = ["<!-- ks-ruht #9661 kalter-stern:ticket/9661-x@%s ks-bau:ticket/9661-x@%s -->\nRuhen" % ("a" * 40, "b" * 40)]
    assert ts.weg_von("9661") == "ks-bau"


def test_weg_von_papier_ordner_mit_falschem_zweig_bricht_laut_ab(welt):
    """T7-42 (Runde 6, s1-v0-1; strenger als der Plan, bewusst behalten): Papier-Ordner ohne Ticket-Zweig ist ein lauter Abbruch."""
    ordner = welt.papier_ordner("9670")
    _g(ordner, "checkout", "-b", "anderer-zweig")
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9670")
    assert "nicht eindeutig" in str(exc.value.code) and "nichts geaendert" in str(exc.value.code)


def _echte_naht(welt):
    def git(*args, cwd=None, erlaubt=(0,), **kw):
        p = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch("git: Exit %s" % p.returncode)
        return p
    return SimpleNamespace(
        git=git, gh=lambda *a, **k: welt.gh(*a),
        grundkopie_pfad=lambda projekt: welt.klon if projekt == ts.WERKZEUG_PROJEKT else welt.haupt,
        werkstueck_pfad=lambda projekt, nr: welt.ablage / projekt / str(nr),
        # V7-Begruendung (cr-3): `weg_erkennen` fragt den Soll-Ort ueber `papier_soll`; der Fake liefert denselben Ort wie `werkstueck_pfad`
        papier_soll=lambda nr: welt.ablage / ts.PAPIER_PROJEKT / str(nr))


def test_weg_erkennen_liest_papier_repo_und_papier_ordner_ueber_die_naht(welt, monkeypatch):
    """T7-41 (cr-4): Papier-Repo und Papier-Ordner kommen von der Naht, nie vom echten Rechner (`grundkopie_von`, `papier_pfad`)."""
    def echter_rechner(*a, **k):
        raise AssertionError("echter Rechner gelesen")
    monkeypatch.setattr(ts, "grundkopie_von", echter_rechner)
    monkeypatch.setattr(ts, "papier_pfad", echter_rechner)
    naht = _echte_naht(welt)
    assert ot.weg_erkennen(naht, "9640") is None
    welt.zweig_im_papier("9641")
    welt.kommentare = ["<!-- ks-ruht #9641 ticket/9641-x@" + "a" * 40 + " -->\nRuhen"]
    assert ot.weg_erkennen(naht, "9641") == "alt"
    welt.papier_ordner("9642")
    assert ot.weg_erkennen(naht, "9642") == "ks-bau"


def _ohne_ordner_cwd(w):
    """V7-Begruendung: der Fake kennt die Herkunft nur je Pfad; ein fehlender Ordner kann git nicht starten."""
    alt = w.git

    def git(*args, **kw):
        if args[:3] == ("remote", "get-url", "origin") and not os.path.isdir(str(kw.get("cwd"))):
            raise ot.Abbruch("cwd fehlt: %s" % kw.get("cwd"))
        return alt(*args, **kw)
    w.git = git


def test_auf_mit_fehlendem_ordner_nennt_den_e4_hinweis_statt_weg_nicht_bestimmbar(tmp_path, monkeypatch, capsys):
    """T7-44 (cr-2): Git fuehrt den Ordner, er fehlt auf der Platte: der benannte E4-(0)-Abbruch mit `ruhen`-Hinweis."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w.ziele.append((tmp_path / "weg" / "2700", "ticket/2700-x"))
    w.lokale_ticket_zweige = ["ticket/2700-x"]
    w.remote_zweige = {"ticket/2700-x": "d" * 40}
    _ohne_ordner_cwd(w)
    assert ot.main(["auf", "2700"], naht=w) == 1
    fehler = capsys.readouterr().err
    assert "nicht bestimmbar" not in fehler
    assert "fehlt auf der Platte" in fehler and "ruhen --ticket 2700" in fehler


def test_auf_rechner_bricht_bei_lokalem_ks_bau_und_schalter_alt_ab(tmp_path, monkeypatch, capsys):
    """T7-44 (cr-3), B′7.5a-Umschreibung (frueher `test_auf_rechner_fuer_ks_bau_ticket_bleibt_gesperrt_auch_bei_schalter_alt`):
    die Sperre von B'7.3 (b) ist gefallen (Fern-Weg laeuft fuer `ks-bau`, T7-4); `--rechner` und ein lokaler Beleg
    `ks-bau` bei Schalter `alt` brechen jetzt mit der Abweichungs-Meldung ab (der Aufruf traegt `KS_TICKET_WEG=ks-bau`),
    vor dem ks-bau-Klon und ohne jede Wirkung. Gegenrichtung (Schalter ks-bau, lokaler Alt-Beleg): T7-86."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    ordner = tmp_path / "worktrees" / "2700"
    ordner.mkdir(parents=True)
    w.ziele.append((ordner, "ticket/2700-x"))
    w.herkunft[ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    klon_aufrufe = []
    monkeypatch.setattr(ts, "ks_bau_klon", lambda: klon_aufrufe.append(1) or pytest.fail("ks-bau-Klon gefragt"))
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    fehler = capsys.readouterr().err
    assert "2700" in fehler and "ks-bau" in fehler and "`alt`" in fehler
    assert "nichts geaendert" in fehler
    assert "$env:KS_TICKET_WEG = 'ks-bau'; python scripts/orca_ticket.py auf 2700 --rechner razer" in fehler
    assert "KS_TICKET_WEG=ks-bau" in fehler
    assert klon_aufrufe == [] and w.log == []


def _klon_naht(klon, git):
    # V7-Begruendung (Sammel-Nachbesserung 7, cr-2): `_weg_schon_alt` fragt `naht.papier_soll()`; die echte Naht hat die Methode.
    return SimpleNamespace(git=git, grundkopie_pfad=lambda projekt: klon, papier_soll=lambda nr: klon.parent / "papier" / nr)


def test_worktrees_ein_defekter_klon_bricht_nicht_ab_und_die_frist_gilt_fuer_beide_aufrufe(tmp_path, monkeypatch, capsys):
    """T7-46 (cr-5): Klon unlesbar: Hinweiszeile, keine zweite Quelle, kein Abbruch; `zeit` ist EINE Grenze fuer beide Aufrufe."""
    klon = tmp_path / "klon"
    (klon / ".git").mkdir(parents=True)
    roh = "worktree %s\0branch refs/heads/ticket/9102-x\0\0" % (tmp_path / "9102")

    def kaputt(*args, **kw):
        if kw.get("cwd") == klon:
            raise ot.Abbruch("git worktree list: Exit 128")
        return SimpleNamespace(stdout=roh)
    ziele = ot.worktrees(_klon_naht(klon, kaputt), lesend=True)       # reiner Lese-Weg (Runde 6, cr-2)
    assert [z.nr for z in ziele] == ["9102"]
    assert "HINWEIS" in capsys.readouterr().err
    # Runde 3 (cr-4; Begruendungszeile V7: gewollte Vertragsaenderung, keine Pruefung abgeschwaecht): fail-closed gilt fuer ein
    # BENANNTES Ticket ohne Alt-Beleg (`nr=`) und jeden Aufruf ohne `sammel`; ein ausdruecklicher Sammellauf laeuft mit lauter Hinweiszeile weiter.
    def gh_aus(*args, **kw):
        raise ot.Abbruch("gh nicht erreichbar")
    naht = SimpleNamespace(git=kaputt, grundkopie_pfad=lambda projekt: klon, gh=gh_aus,
                           papier_soll=lambda nr: klon.parent / "papier" / nr)   # V7: siehe oben (cr-2)
    with pytest.raises(ot.Abbruch, match="nicht lesbar") as exc:      # Schreibweg mit Ticket: fail-closed vor jeder Wirkung
        ot.worktrees(naht, nr="9103")
    assert str(klon) in str(exc.value) and "Exit 128" in str(exc.value) and "nichts geaendert" in str(exc.value)
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):             # ohne `nr` und ohne `sammel`: wie bisher fatal
        ot.worktrees(_klon_naht(klon, kaputt))
    capsys.readouterr()
    assert [z.nr for z in ot.worktrees(_klon_naht(klon, kaputt), sammel=True)] == ["9102"]   # Sammellauf: Alt-Ordner bleiben
    assert "kein Klon-Ordner wird in diesem Lauf geraeumt" in capsys.readouterr().err
    zeiten = []

    def messend(*args, **kw):
        zeiten.append(kw.get("zeit"))
        return SimpleNamespace(stdout="")
    uhr = iter([100.0, 100.0, 100.07])
    monkeypatch.setattr(ot.time, "monotonic", lambda: next(uhr))
    ot.worktrees(_klon_naht(klon, messend), zeit=0.15)
    assert zeiten[0] == pytest.approx(0.15) and zeiten[1] == pytest.approx(0.08)      # Restzeit, nicht je Aufruf 0,15
    uhr2 = iter([100.0, 100.0, 100.2])
    monkeypatch.setattr(ot.time, "monotonic", lambda: next(uhr2))
    with pytest.raises(ot.Abbruch, match="Zeitgrenze"):
        ot.worktrees(_klon_naht(klon, messend), zeit=0.15)


# --- Runde 7 (Audit e28dd13f492d): Unterfaelle von T7-41 bis T7-46 ---------------------------------------------

def test_weg_von_geruhtes_alt_ticket_mit_lokalem_klon_zweig_ist_nie_still_ks_bau(welt):
    """T7-56 (Runde 7, gc-s1-v0-1): Papier-Zweig nur auf origin + Alt-Vermerk + lokaler Klon-Zweig bricht laut ab;
    erst die origin-Abfrage des Papier-Repos macht die gemischte Lage sichtbar. Ohne Papier-Zweig bleibt es `ks-bau`."""
    welt.zweig_im_klon("9680", auf_origin=False)
    welt.zweig_im_papier("9680")
    _g(welt.haupt, "push", "origin", "ticket/9680-x")
    _g(welt.haupt, "branch", "-D", "ticket/9680-x")                         # nur noch auf origin des Papier-Repos
    welt.kommentare = ["<!-- ks-ruht #9680 ticket/9680-x@" + "a" * 40 + " -->\nRuhen"]    # Alt-Vermerk ohne ks-bau-Paar
    welt.protokoll.clear()
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9680")
    assert "nicht eindeutig" in str(exc.value.code) and "Papier-Repo: ja" in str(exc.value.code)
    assert any(_ist_netz(a) for a in welt.protokoll)
    welt.zweig_im_klon("9681", auf_origin=False)                           # Klon-Zweig allein: ks-bau (2a)
    assert ts.weg_von("9681") == "ks-bau"


def test_auf_mit_fehlendem_ordner_ohne_ruhe_vermerk_nennt_den_e4_hinweis(tmp_path, monkeypatch, capsys):
    """T7-44 (Runde 7, gc-s1-v0-2): aktives, nie geruhtes Alt-Ticket (kein Vermerk, kein Zweig-Fake) mit fehlendem Ordner:
    das Repo des Worktree-Eintrags entscheidet den Weg, danach der E4-(0)-Abbruch mit `ruhen`-Hinweis."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    w.ziele.append((tmp_path / "weg" / "2700", "ticket/2700-x"))
    _ohne_ordner_cwd(w)
    assert ot.main(["auf", "2700"], naht=w) == 1
    fehler = capsys.readouterr().err
    assert "nicht bestimmbar" not in fehler and "nicht eindeutig" not in fehler
    assert "fehlt auf der Platte" in fehler and "ruhen --ticket 2700" in fehler


@pytest.mark.parametrize("adresse, erwartet", [
    ("https://github.com/Owner/ks-bau.git", "ks-bau"),
    ("https://github.com/owner/KS-Bau", "ks-bau"),
    ("git@github.com:owner/ks-bau.git", "ks-bau"),
    ("git@github.com:owner/kalter-stern.git", "alt"),
    ("ssh://git@github.com:22/owner/ks-bau", "ks-bau"),
    ("https://github.com/ks-bau", None),                      # kein Eigentuemer-Segment: der Host zaehlt nicht
    ("ssh://git@github.com:22/ks-bau", None),                 # Port ist kein Eigentuemer
    ("git@github.com:ks-bau.git", None),
    ("https://github.com/o/mein-ks-bau.git", None),
])
def test_weg_herkunft_verlangt_ein_eigentuemer_segment(adresse, erwartet):
    """T7-41 (Runde 7, gc-s1-v0-3): `<eigentuemer>/ks-bau|kalter-stern[.git]` am Ende der Adresse; Host und Port zaehlen nicht."""
    assert ts._weg_herkunft(adresse) == erwartet


def test_weg_von_ordner_ohne_eigentuemer_segment_bricht_laut_ab(welt):
    """T7-41 (Runde 7, gc-s1-v0-3): ein Ordner, dessen origin nur den Host nennt (`https://github.com/ks-bau`), ist nicht bestimmbar."""
    ordner = welt.tmp / "ohne_eigentuemer"
    ordner.mkdir()
    _g(ordner, "init", "-b", "main")
    _g(ordner, "remote", "add", "origin", "https://github.com/ks-bau")
    with pytest.raises(SystemExit) as exc:
        ts.weg_von("9690", ordner)
    assert "Weg von #9690 nicht bestimmbar" in str(exc.value.code) and "nichts geaendert" in str(exc.value.code)


# --- Runde 8 (Audit 1aac3d10d4b2): Unterfaelle von T7-43, T7-44, T7-46 -------------------------------------------

def test_halter_nach_fehler_meldet_unlesbaren_klon_als_registrierung_nicht_bestimmbar(tmp_path, monkeypatch):
    """T7-46 (Runde 8, cr-3): unlesbarer Klon darf die Registrierung nicht als `False` (sicher unregistriert) melden,
    sondern als `None` (nicht bestimmbar); `worktrees()` laeuft dort im Schreib-Modus."""
    klon = tmp_path / "klon"
    (klon / ".git").mkdir(parents=True)

    def kaputt(*args, **kw):
        if kw.get("cwd") == klon:
            raise ot.Abbruch("git worktree list: Exit 128")
        return SimpleNamespace(stdout="")
    monkeypatch.setattr(ot, "halter_lesen", lambda naht, pfad: SimpleNamespace(
        treffer=[], fehler=[], nicht_lesbar=0, nicht_lesbar_eigen=0))
    naht = _klon_naht(klon, kaputt)
    # V7 (Audit 45755a55a9b6, cr-4; gewollte Vertragsaenderung, Aussage unveraendert): `halter_nach_fehler` reicht `nr` durch, die
    # Weg-Pruefung liest dann das Issue; der Fake bekommt `gh` (ohne Ruhe-Vermerk), die Erwartung bleibt "nicht bestimmbar".
    naht.gh = lambda *a: json.dumps({"comments": []})
    text = ot.halter_nach_fehler(naht, "9102", tmp_path / "9102", "rm scheitert")
    assert "Registrierung nicht bestimmbar" in text


def test_ende_pruefen_meldet_unklaren_weg_als_tor_zeile_statt_abbruch(tmp_path, monkeypatch):
    """T7-43 (Runde 8, cr-4): `ende --pruefen` (lesend) bei unklarer Lage: Tor-Zeile "Weg nicht bestimmbar/eindeutig",
    nichts geaendert; der Schreib-Modus bricht weiter ab."""
    e = _FakeEnde(tmp_path / "ende", monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    e.papier.rmdir()
    e.p_reg = False
    e.state = "OPEN"
    e.klon_wt = False
    e.entry = False
    e.branch = False
    e.p_branch = True                                         # nur Papier-Zweig, kein Vermerk
    antwort = ot.ohne_ordner_beenden(e, "2118", "ja", True)
    assert "Weg nicht bestimmbar/eindeutig" in antwort and "nichts geaendert" in antwort
    assert e.effects == []
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        ot.ohne_ordner_beenden(e, "2118", "ja", False)


def test_auf_mit_zwei_ordnern_zur_nummer_bricht_vor_der_weg_erkennung_ab(tmp_path, monkeypatch, capsys):
    """T7-44 (Runde 8, cr-5): zwei Ordner zur selben Nummer: "Ziel nicht eindeutig" vor der Weg-Erkennung,
    nie still der erste Ordner."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    for name in ("a", "b"):
        ordner = tmp_path / name / "2700"
        ordner.mkdir(parents=True)
        w.ziele.append((ordner, "ticket/2700-x"))
        w.herkunft[ordner] = "https://github.com/Hans-Henschel/kalter-stern.git"
    gefragt = []
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a, **k: gefragt.append(a) or pytest.fail("Weg-Erkennung gelaufen"))
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Ziel nicht eindeutig" in capsys.readouterr().err
    assert gefragt == [] and not any(c[:3] == ("orca", "worktree", "create") for c in w.log)


# --- T7-47 bis T7-49, T7-58, T7-59: Teil (c), Praxis-Tor fuer `ks-bau`-Tickets --------------------------------------
# Testgrenzen (Plan B'7.3b): (T7-47 bis T7-49, T7-58, T7-59) faengt: Tor, LEER-Fall und Fragen an das richtige Repo
# gegen ein Aufruf-Protokoll; faengt nicht: das echte `gh` (Ratenlimit, Anmeldung).

CODE_REPO = "Hans-Henschel/ks-bau"
PAPIER_REPO = "Hans-Henschel/kalter-stern"
_MARKE_TEXT = "PRAXIS-LAUF %s commit=" + "a" * 40 + " datum=2026-12-04 art=code"


def _pr(zweig, oid="b" * 40):
    return {"headRefName": zweig, "mergedAt": "2026-12-03T00:00:00Z", "mergeCommit": {"oid": oid}}


class _FakeTor(_FakeEnde):
    """Ticket aus `ks-bau`, offen; `gh` loest eine Abfrage ohne `--repo` am `cwd` auf (= `ks-bau`), wie das echte `gh`."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.state = "OPEN"
        self.praxis = [{"body": _MARKE_TEXT % "GRUEN", "createdAt": "2026-12-04T00:00:00Z"}]
        self.code_prs = [_pr(self.zweig)]
        self.papier_prs = []
        self.im_stand = 0              # Merge-Commit ist Vorfahre des Marken-Stands (0) oder nicht (1)
        self.vor_main = "0"            # `rev-list --count origin/main..<zweig>` im Ticket-Ordner
        self.rev_antwort_fehler = False
        self.zweig_im_ordner = True
        self.tor_status = None         # None = Fake-Vorgabe; sonst Antwort von `status --porcelain` im Ticket-Ordner
        self.pr_antwort = None         # rohe Antwort statt der Listen (unlesbar)
        self.fern_sha = None           # nur auf origin: Code-Zweig `ticket/<nr>-*` mit diesem Kopf (kein lokaler Zweig)
        self.fern_rc = 1               # `merge-base --is-ancestor <fern_sha> origin/main`: 1 = ungelandet, 128 = unbekannt
        self.fern_unlesbar = False     # `ls-remote` antwortet mit Muell

    def landung(self, stand, zeit="2026-12-03T00:00:00Z"):
        if "code=LEER" in stand:
            # V7-Begruendung (Sammel-Nachbesserung 5, gc-52a5711ea583-r0-s1-v0-4): im LEER-Fall belegt nur eine Marke `art=papier` die
            # Papier-Seite; die Fixture-Marken werden dort auf `art=papier` gestellt (die Tests pruefen weiter dieselben Faelle).
            self.praxis = [dict(p, body=p["body"].replace("art=code", "art=papier")) for p in self.praxis]
        self.praxis.append({"body": "LANDE-TELEMETRIE Ticket #2118: test. Werte: x.\nSeite code\n" + stand,
                            "createdAt": zeit})

    def git(self, *args, **kw):
        if Path(kw.get("cwd", ot.ROOT)) == self.papier and args == ("rev-list", "--count", "origin/main..HEAD"):
            # #5938 prueft Papier-HEAD auch bei Code-LEER und unbekannter PR-Liste.
            # Die vorhandene Fake-Seite ist gelandet; gezielte HEAD-Faelle setzen die Naht selbst.
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="0\n", returncode=0)
        if Path(kw.get("cwd", ot.ROOT)) == self.target:
            if args[:2] == ("ls-remote", "--heads") and (self.fern_sha or self.fern_unlesbar):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="muell\n" if self.fern_unlesbar
                                       else f"{self.fern_sha}\trefs/heads/{self.zweig}\n", returncode=0)
            if self.fern_sha and args[:2] == ("cat-file", "-e") and args[2] == self.fern_sha + "^{commit}":
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="", returncode=128 if self.fern_rc == 128 else 0)
            if self.fern_sha and args[0] == "merge-base" and self.fern_sha in args:
                self.protokoll_git.append((args, dict(kw)))
                assert self.fern_rc in kw.get("erlaubt", (0,))
                return SimpleNamespace(stdout="", returncode=self.fern_rc)
            if args[0] in ("fetch", "merge-base", "rev-list") or args[:2] == ("branch", "--list") or (
                    args == ("status", "--porcelain", "--untracked-files=all") and self.tor_status is not None):
                self.protokoll_git.append((args, dict(kw)))
                out, rc = "", 0
                if args[0] == "merge-base":
                    # V7: #5826 E1, Hans 2026-12-29: im_stand steuert nur die Marke,
                    # nicht den neuen direkten Landungsbeleg auf main.
                    rc = self.im_stand if args[3] != "origin/main" else 0
                elif args[0] == "rev-list":
                    if self.rev_antwort_fehler:
                        raise ot.Abbruch("rev-list kaputt")
                    out = self.vor_main + "\n"
                elif args[:2] == ("branch", "--list"):
                    out = self.zweig if self.zweig_im_ordner else ""
                elif args[0] == "status":
                    out = self.tor_status
                assert rc in kw.get("erlaubt", (0,))
                return SimpleNamespace(stdout=out, returncode=rc)
        return super().git(*args, **kw)

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        # V7 W13-D4: Fake-GitHub speichert den Vermerk fuer die echte Gegenlesung.
        if args[:2] == ("issue", "comment") and "--body" in args:
            self.praxis.append({"body": args[args.index("--body") + 1], "createdAt": "2026-12-28T12:00:00Z"})
        if args[:2] == ("pr", "list"):
            self.calls.append(("gh", *args))
            if self.pr_antwort is not None:
                return self.pr_antwort
            repo = args[args.index("--repo") + 1] if "--repo" in args else CODE_REPO
            return json.dumps(self.papier_prs if repo == PAPIER_REPO else self.code_prs)
        if args[:2] == ("issue", "view") and "comments" in args and "labels,comments" not in args:
            return json.dumps({"comments": self.praxis})
        return super().gh(*args)


def _ende(w, *args):
    return ot.main(["ende", "--ticket", "2118", *args], naht=w)


def test_ende_offenes_ks_bau_ticket_mit_gruener_marke_und_code_pr_schliesst(tmp_path, monkeypatch, capsys):
    """T7-47 (V1): Marke gruen, Code-Antrag in `ks-bau` gemergt und im Marken-Stand: Tor frei, `ende` schliesst und raeumt."""
    w = _FakeTor(tmp_path / "wirk", monkeypatch)
    assert _ende(w, "--hans-wort", "ja") == 0
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    assert not w.target.exists() and not w.papier.exists()
    assert "Landung in zwei Repos" not in capsys.readouterr().err
    w2 = _FakeTor(tmp_path / "vorschau", monkeypatch)
    assert _ende(w2, "--pruefen") == 0
    assert "Praxis-Lauf: gruen " + "a" * 12 + ", Merge " + "b" * 12 + " enthalten" in capsys.readouterr().out


def _fall_keine_marke(w):
    w.praxis = []


def _fall_marke_rot(w):
    w.praxis = [{"body": _MARKE_TEXT % "ROT", "createdAt": "2026-12-04T00:00:00Z"}]


def _fall_marke_nicht_pruefbar(w):
    w.praxis = [{"body": _MARKE_TEXT % "NICHT-PRUEFBAR", "createdAt": "2026-12-04T00:00:00Z"}]


def _fall_marke_aelter(w):
    w.landung("Landestand: code=GELANDET papier=GELANDET", zeit="2026-12-05T00:00:00Z")


def _fall_merge_nicht_im_stand(w):
    w.im_stand = 1


def _fall_nur_papier_antrag(w):
    w.code_prs, w.papier_prs, w.vor_main = [], [_pr(w.zweig)], "2"
    w.landung("Landestand: code=OFFEN papier=GELANDET")


def _fall_gh_unlesbar(w):
    w.pr_antwort = "kein json"


def _fall_papier_zweig_ungelandet(w):
    w.p_ancestor = 1                       # Runde 2, cr-6: Code-Antrag gemergt, aber der Papier-Zweig traegt einen ungelandeten Commit


def _fall_papier_unsauber(w):
    w.p_status = " M Auftrag.md"           # nachweislich leer ist nur ein sauberer Papier-Ordner


@pytest.mark.parametrize("fall", [_fall_keine_marke, _fall_marke_rot, _fall_marke_nicht_pruefbar, _fall_marke_aelter,
                                  _fall_merge_nicht_im_stand, _fall_nur_papier_antrag, _fall_gh_unlesbar],
                         ids=["keine-marke", "marke-rot", "nicht-pruefbar", "marke-aelter", "merge-nicht-im-stand",
                              "nur-papier-antrag", "gh-unlesbar"])
def test_ende_ks_bau_ticket_bleibt_zu_ohne_den_beleg(tmp_path, monkeypatch, capsys, fall):
    """T7-48 (V1): jeder fehlende Beleg endet als "nichts geschlossen, nichts geraeumt"; ein Papier-Antrag zaehlt nicht.

    Alter Stand: gruen (die Sperre schliesst alles; Absicherung, kein RED)."""
    w = _FakeTor(tmp_path, monkeypatch)
    fall(w)
    # V7: #5826 E1, Hans 2026-12-29: reine Marken-Funde melden und schliessen;
    # Landungs-Fund und Ausfall behalten ihren Vertrag.
    markenfall = fall in {_fall_keine_marke, _fall_marke_rot, _fall_marke_nicht_pruefbar,
                         _fall_marke_aelter, _fall_merge_nicht_im_stand}
    rc = _ende(w, "--hans-wort", "ja")
    ausgabe = capsys.readouterr()
    if fall is _fall_gh_unlesbar:
        assert rc == 0 and w.state == "CLOSED"
        assert "Ticket zu, Räumen ausgesetzt:" in ausgabe.out
        assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
        assert w.entry and w.branch
    elif markenfall:
        assert rc == 0 and w.state == "CLOSED"
        assert "Hinweis" in ausgabe.out and "praxis_lauf.py" in ausgabe.out
        assert not w.target.exists() and not w.papier.exists()
    else:
        assert rc == 1 and "nichts geschlossen, nichts geraeumt" in ausgabe.err
        assert w.effects == []
    if not markenfall:
        assert w.target.exists() and w.papier.exists()


def test_praxis_tor_fragt_den_code_antrag_im_ks_bau_repo_mit_cwd_im_ticket_ordner(tmp_path, monkeypatch):
    """T7-49 (V1): `pr list` traegt `--repo <Eigentuemer>/ks-bau`; `fetch` und `merge-base` laufen im Ticket-Ordner."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier_prs = [_pr(w.zweig, "c" * 40)]            # ein Papier-Antrag, dessen Merge im ks-bau-Ordner fehlt
    # V7 (U6 F8, Festlegung 9): gemergter Papier-Antrag verlangt eine gruene `art=papier`-Marke nach dem Merge.
    w.praxis.append({"body": (_MARKE_TEXT % "GRUEN").replace("art=code", "art=papier"), "createdAt": "2026-12-04T00:00:00Z"})
    w.code_prs = []                                    # ohne Code-Antrag bleibt das Tor zu
    # V7 (#5938): ungelandeter Code sperrt ohne Code-Antrag; ohne ihn waere die Freigabe richtig.
    w.vor_main = "1"
    assert _ende(w, "--hans-wort", "ja") == 1
    w.code_prs = [_pr(w.zweig)]
    w.vor_main = "0"
    assert _ende(w, "--hans-wort", "ja") == 0
    pr = [c for c in w.calls if c[:3] == ("gh", "pr", "list")]
    # V7 (Runde 2, cr-6): das Tor fragt jetzt auch die Papier-Seite, aber nie ohne `--repo` am `cwd`: jeder Aufruf traegt `--repo`,
    # und beide Repos kommen vor (Code `ks-bau`, Papier `kalter-stern`); vorher durfte nur das Code-Repo vorkommen.
    assert pr and all("--repo" in c for c in pr)
    assert {c[c.index("--repo") + 1] for c in pr} == {CODE_REPO, PAPIER_REPO}
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, cr-4): bei gemergtem Papier-Antrag liest das Tor jetzt auch die Papier-Zweige; dessen
    # `fetch` laeuft im Papier-Ordner (nicht im Ticket-Ordner). Geprueft wird weiter: der Code-`fetch` und der Merge-Beleg laufen
    # im Ticket-Ordner, und der Merge-Beleg nie anderswo.
    tor = [(a, k) for a, k in w.protokoll_git
           if a[:3] == ("fetch", "origin", "main") or a == ("merge-base", "--is-ancestor", "b" * 40, "a" * 40)]
    assert any(a[0] == "fetch" and k.get("cwd") == w.target for a, k in tor)
    assert all(k.get("cwd") == w.target for a, k in tor if a[0] == "merge-base")


def test_ende_reines_papier_ticket_mit_leerer_code_seite_und_papier_antrag_schliesst(tmp_path, monkeypatch):
    """T7-58 (V1, LEER): `Landestand: code=LEER papier=GELANDET`, Code-Zweig ohne Commit, Ordner sauber, Papier-Antrag
    in `kalter-stern` gemergt, Marke gruen: `ende` schliesst. Code-Antrag wird mit `--repo` des Code-Repos geprueft (U6 F1),
    Papier-Antrag weiter mit `--repo` aus `TICKET_REPO`."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET (PR #77)")
    assert _ende(w, "--hans-wort", "ja") == 0
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    pr = [c for c in w.calls if c[:3] == ("gh", "pr", "list")]
    # V7 (U6 F1/F8, Festlegung 9): der Code-Antrag wird jetzt mit `--repo` des Code-Repos gefragt, der Papier-Antrag
    # weiter mit `TICKET_REPO` (nie ohne `--repo`); beides wird ausdruecklich geprueft.
    assert pr and all("--repo" in c for c in pr)
    assert {c[c.index("--repo") + 1] for c in pr} == {CODE_REPO, PAPIER_REPO}


def _leer_vor_main(w):
    w.vor_main = "1"


def _leer_rev_unlesbar(w):
    w.rev_antwort_fehler = True


def _leer_unsauber(w):
    w.tor_status = " M datei.py\n"


def _leer_papier_ungemergt(w):
    w.papier_prs = []


def _leer_code_offen(w):
    w.praxis = w.praxis[:1]
    w.landung("Landestand: code=OFFEN papier=GELANDET")


def _leer_marke_rot(w):
    w.praxis[0] = {"body": (_MARKE_TEXT % "ROT").replace("art=code", "art=papier"), "createdAt": "2026-12-04T00:00:00Z"}


def _leer_marke_aelter(w):
    w.landung("Landestand: code=LEER papier=GELANDET", zeit="2026-12-05T00:00:00Z")


def _leer_nur_origin_zweig_ungelandet(w):
    """Audit 8beb4d3b0bf6 cr-2: Code-Zweig nur auf origin, trägt einen ungelandeten Commit (lokal steht keiner)."""
    w.zweig_im_ordner = False
    w.fern_sha = "d" * 40


def _leer_nur_origin_zweig_unbekannt(w):
    w.zweig_im_ordner = False
    w.fern_sha, w.fern_rc = "d" * 40, 128


def _leer_origin_unlesbar(w):
    w.zweig_im_ordner = False
    w.fern_unlesbar = True


# V7 (#5938): fehlende Landestand-Zeile wird jetzt bewiesen statt abgelehnt;
# Ersatz: test_praxis_tor_fremd_5938.py::test_papier_landung_ohne_landestand_gibt_frei.
@pytest.mark.parametrize("fall", [_leer_code_offen, _leer_vor_main, _leer_unsauber,
                                  _leer_rev_unlesbar, _leer_papier_ungemergt, _leer_marke_rot, _leer_marke_aelter,
                                  _leer_nur_origin_zweig_ungelandet, _leer_nur_origin_zweig_unbekannt,
                                  _leer_origin_unlesbar],
                         ids=["code-offen", "code-zweig-ungelandet", "ordner-unsauber",
                              "rev-list-unlesbar", "papier-nicht-gemergt", "marke-rot", "marke-aelter",
                              "nur-origin-zweig-ungelandet", "nur-origin-zweig-unbekannt", "origin-unlesbar"])
def test_ende_leer_fall_bleibt_zu_ohne_nachweis(tmp_path, monkeypatch, fall):
    """T7-59 (V1, LEER): je ein fehlender Nachweis, Tor bleibt zu.

    Alter Stand: gruen (Absicherung, ausgewiesen). Das Tor wird bei neuem Stand direkt gelesen, damit der Fall
    `Ordner unsauber` das Tor erreicht und nicht schon vorher an der Ordner-Pruefung endet."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    fall(w)
    if not hasattr(ot, "code_seite"):                   # alter Stand: die Sperre schliesst alles
        assert _ende(w, "--hans-wort", "ja") == 1
        return
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    # V7: #5826 E1, Hans 2026-12-29: Marken-Rot/-Alter sind Hinweise, keine Landungsfunde.
    assert frei is (fall in {_leer_marke_rot, _leer_marke_aelter}) and tor
    if fall in {_leer_marke_rot, _leer_marke_aelter}:
        assert "Hinweis" in tor
    assert w.effects == []


# --- T7-50 bis T7-55: Teil (e), `ruhen` fuer `ks-bau`-Ordner (V2, E7-20) ------------------------------------------------
# Testgrenzen (Plan B'7.3b): (T7-50 bis T7-55) faengt: Reihenfolge, `cwd` je Repo, Vorpruefungen und Wiederholung gegen Fakes
# und Wegwerf-Git; faengt nicht: das echte Orca (`worktree rm`, Sichtbarkeit in der Seitenleiste, ungemessen wie im
# Probefall #4649), das echte `git push` und `gh`, zwei Ordner mit unterschiedlich weit fortgeschrittenem Stand auf `origin`.
from test_orca_ticket_4467_beispiele import NR as RNR, ZWEIG as RZWEIG, _git as _rgit          # noqa: E402
from test_orca_ticket_ruhen import RWelt, ruhen_lauf, handgriffe_abfangen, sitzung          # noqa: E402
from test_orca_ticket import FakeB2Auf                                                       # noqa: E402


class KWelt(RWelt):
    """Zwei Repos mit echtem Git in Temp-Ordnern: Papier (Basis `RWelt`: `haupt`, `target`, `remote`) und Code
    (`klon`, `code`, `code_remote`); gh und Orca sind Fakes. Der Code-Ordner ist das Ziel mit `repo=klon`."""

    def __init__(self, tmp_path, monkeypatch, *, gepusht=True, code_gepusht=True):
        super().__init__(tmp_path, monkeypatch, gepusht=gepusht)
        monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
        monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)   # Isolation: `papier_soll()` liest sie; der Fake-Ort kommt aus `werkstueck_pfad`
        self.git_cwd = []                      # (Index in `verlauf`, Argumente, cwd)
        self.rm_zaehler = 0
        self.rm_verweigert_ab = None           # ab dem n-ten `worktree rm` verweigert Orca
        self.code_entry = True
        self.code_remote = tmp_path / "code_remote.git"
        self.klon = tmp_path / "klon"
        self.code = tmp_path / "codewt" / RNR
        _rgit(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.code_remote))
        _rgit(tmp_path, "clone", "-q", str(self.code_remote), str(self.klon))
        _rgit(self.klon, "config", "core.autocrlf", "false")
        (self.klon / "README.md").write_text("klon\n", encoding="utf-8")
        _rgit(self.klon, "add", "README.md")
        _rgit(self.klon, "commit", "-q", "-m", "basis")
        _rgit(self.klon, "branch", "-M", "main")
        _rgit(self.klon, "push", "-q", "origin", "main")
        self.code.parent.mkdir(parents=True, exist_ok=True)
        _rgit(self.klon, "worktree", "add", "-q", "-b", RZWEIG, str(self.code), "origin/main")
        (self.code / "code.py").write_text("x = 1\n", encoding="utf-8")
        _rgit(self.code, "add", "code.py")
        _rgit(self.code, "commit", "-q", "-m", "code 1")
        self.code_kopf = _rgit(self.code, "rev-parse", "HEAD")
        if code_gepusht:
            _rgit(self.code, "push", "-q", "origin", RZWEIG)
        monkeypatch.setattr(ot, "worktrees", lambda *a, **k: (
            [ot.Ziel(self.code, RZWEIG, repo=self.klon)] if self.code.exists() else []))

    def grundkopie_pfad(self, projekt):
        assert projekt in (ts.WERKZEUG_PROJEKT, ts.PAPIER_PROJEKT)
        return self.klon if projekt == ts.WERKZEUG_PROJEKT else self.haupt

    def werkstueck_pfad(self, projekt, nr):
        assert projekt == ts.PAPIER_PROJEKT
        return self.target

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.git_cwd.append((len(self.verlauf), args, Path(cwd)))
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        self.verlauf.append(("orca", *args))
        self.calls.append(("orca", *args))

        def eintrag(pfad, zweig, repo, haupt):
            return {"id": f"{repo}::{pfad}", "path": str(pfad), "branch": "refs/heads/" + zweig, "repoId": repo,
                    "hostId": "local", "isMainWorktree": haupt, "childWorktreeIds": [], "parentWorktreeId": None}
        if args[:2] == ("worktree", "list"):
            liste = [eintrag(self.haupt, "main", "repo-id", True), eintrag(self.klon, "main", "repo-code", True)]
            if self.entry and self.target.exists():
                liste.append(eintrag(self.target, RZWEIG, "repo-id", False))
            if self.code_entry and self.code.exists():
                liste.append(eintrag(self.code, RZWEIG, "repo-code", False))
            return {"worktrees": liste, "truncated": False, "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": [{"id": "repo-id", "path": str(self.haupt), "kind": "git"},
                              {"id": "repo-code", "path": str(self.klon), "kind": "git"}]}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("worktree", "rm", "--worktree"), args
        self.effects.append(("orca", *args))
        self.rm_zaehler += 1
        if self.rm_verweigert_ab is not None and self.rm_zaehler >= self.rm_verweigert_ab:
            raise ot.Abbruch("Orca verweigert rm (Test)")
        if args[3].endswith(str(self.code)):
            _rgit(self.klon, "worktree", "remove", str(self.code))
            self.code_entry = False
        else:
            _rgit(self.haupt, "worktree", "remove", str(self.target))
            self.entry = False
        return {}

    def vermerke(self):
        return [k["body"] for k in self.kommentare if k["body"].startswith(f"<!-- ks-ruht #{RNR} ")]

    def remote_code_zweige(self):
        return _rgit(self.code_remote, "for-each-ref", "--format=%(refname:short)", "refs/heads/").split()

    def rm_pfade(self):
        return [e[-1].split("::", 1)[1] for e in self.effects if e[:3] == ("orca", "worktree", "rm")]


def test_ruhen_ks_bau_ticket_sichert_papier_zuerst_dann_code_und_raeumt_beide_ordner(tmp_path, monkeypatch, capsys):
    """T7-50 (V2): Papier-Zweig sichern, Code-Zweig sichern, ein Ruhe-Vermerk mit beiden Paaren, Marke ab, Papier-Ordner
    raeumen, ks-bau-Ordner raeumen; das Ticket bleibt offen, kein `ende`-Schritt.

    Gefangener Fehler: die Sperre "kommt mit B'5" und eine falsche Reihenfolge."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch, gepusht=False, code_gepusht=False)
    papier_kopf = w.kopf
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    # V7 (Runde 2, gc-s1-v0-1): `push --dry-run` ist eine reine Vorpruefung beider Seiten (vor dem ersten echten Push);
    # gezaehlt werden die echten Pushes.
    pushes = [(i, Path(c)) for i, a, c in w.git_cwd if a[0] == "push" and "--dry-run" not in a]
    trocken = [i for i, a, c in w.git_cwd if a[0] == "push" and "--dry-run" in a]
    assert len(trocken) == 2 and max(trocken) < pushes[0][0]
    assert len(pushes) == 2 and pushes[0][1] in (w.haupt, w.target) and pushes[1][1] in (w.klon, w.code)
    vermerk = w.pos("gh", "issue", "comment")
    marke = w.pos("gh", "issue", "edit")
    rm_papier = next(i for i, e in enumerate(w.verlauf) if e[:3] == ("orca", "worktree", "rm") and e[-1].endswith(str(w.target)))
    rm_code = next(i for i, e in enumerate(w.verlauf) if e[:3] == ("orca", "worktree", "rm") and e[-1].endswith(str(w.code)))
    assert pushes[0][0] < pushes[1][0] < vermerk < marke < rm_papier < rm_code
    (text,) = w.vermerke()
    kopf = text.split("\n", 1)[0]
    assert f"{RZWEIG}@{papier_kopf}" in kopf.split() and f"ks-bau:{RZWEIG}@{w.code_kopf}" in kopf.split()
    assert not w.hat("gh", "issue", "close") and w.state == "OPEN" and "laeuft" not in w.labels
    assert not w.target.exists() and not w.code.exists()
    assert RZWEIG in w.remote_zweige() and RZWEIG in w.remote_code_zweige()
    assert not _rgit(w.haupt, "branch", "--list", RZWEIG) and not _rgit(w.klon, "branch", "--list", RZWEIG)
    assert "ruht · Ticket offen" in out


def _f_papier_unsauber(w):
    (w.target / "lose.txt").write_text("x", encoding="utf-8")


def _f_code_unsauber(w):
    (w.code / "lose.txt").write_text("x", encoding="utf-8")


def _f_unbekannte_datei(w):
    (w.code / ".gitignore").write_text("*.geheim\n", encoding="utf-8")
    _rgit(w.code, "add", ".gitignore")
    _rgit(w.code, "commit", "-q", "-m", "ignore")
    (w.code / "x.geheim").write_text("x", encoding="utf-8")


def _f_arbeitende_sitzung(w):
    # V7: E12 wartet bei working; blocked/waiting bleiben Abbruch ohne Wirkung.
    w.sitzungen[ot.norm(w.code)] = sitzung("blocked")


def _f_terminal(w):
    # V7: E13 liest strukturierte Terminals; ein belegtes lebendes Fern-Terminal ist kein schliessbares Start-Fenster.
    w.terminale[ot.norm(w.target)] = [{"handle": "terminal", "ptyId": "pty-terminal", "connected": True,
                                     "orphaned": False, "verdict": "live", "executionHostId": "remote"}]


def _f_orca_eintrag_fehlt(w):
    w.code_entry = False


def _f_origin_weicht_ab(w):
    fremd = _rgit(w.klon, "commit-tree", "-m", "fremd", "origin/main^{tree}")
    _rgit(w.klon, "push", "-q", "-f", "origin", f"{fremd}:refs/heads/{RZWEIG}")


def _f_teilzustand_ohne_vermerk(w):
    _rgit(w.haupt, "worktree", "remove", str(w.target))
    w.entry = False


@pytest.mark.parametrize("fall", [_f_papier_unsauber, _f_code_unsauber, _f_unbekannte_datei, _f_arbeitende_sitzung,
                                  _f_terminal, _f_orca_eintrag_fehlt, _f_origin_weicht_ab, _f_teilzustand_ohne_vermerk],
                         ids=["papier-unsauber", "code-unsauber", "unbekannte-datei", "arbeitende-sitzung",
                              "lebendes-terminal", "orca-eintrag-fehlt", "origin-weicht-ab", "teilzustand-ohne-vermerk"])
def test_ruhen_ks_bau_bricht_ohne_wirkung_ab_bei_unsauberem_ordner_unbekannter_datei_arbeitender_sitzung(
        tmp_path, monkeypatch, capsys, fall):
    """T7-51 (V2): je ein Fall, Ergebnis "nichts geraeumt": kein `worktree rm`, kein Vermerk, keine Marken-Aenderung.

    Alter Stand: gruen (die Sperre bricht alles ab; Absicherung, kein RED, ausgewiesen)."""
    handgriffe = handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    fall(w)
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0, out
    assert w.wirkungen() == [] and w.vermerke() == [] and "laeuft" in w.labels, (w.wirkungen(), out)
    if fall is _f_unbekannte_datei:
        assert len(handgriffe) == 1, "Genau eine Handgriff-Zeile erwartet"
        aufruf = handgriffe[0]
        assert aufruf[aufruf.index("--fester-halt") + 1] == "loeschung"
        assert aufruf[aufruf.index("--handgriff") + 1] == (
            "Löschen von x.geheim freigeben "
            "(Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig)")
    assert w.code.exists() and (w.target.exists() or fall is _f_teilzustand_ohne_vermerk)
    if fall is _f_arbeitende_sitzung:
        w.sitzungen[ot.norm(w.code)] = sitzung("waiting")
        rc, out = ruhen_lauf(w, capsys)
        assert rc != 0 and w.wirkungen() == [] and w.vermerke() == [] and "laeuft" in w.labels, out
        # E12 beider Seiten: working wartet ohne Wirkung; erst stabile done-Lesungen erlauben Raeumen.
        w.sitzungen[ot.norm(w.code)] = sitzung("working")
        def bei_pause(n):
            assert w.wirkungen() == [] and w.code.exists() and w.target.exists()
            w.sitzungen[ot.norm(w.code)] = sitzung("done")
        w.bei_pause = bei_pause
        rc, out = ruhen_lauf(w, capsys)
        assert rc == 0 and w.pausen == ot.SELBST_DONE_LESUNGEN, out
        assert not w.code.exists() and not w.target.exists() and len(w.vermerke()) == 1
        assert "laeuft" not in w.labels and "gewartet auf" in out


def test_ruhen_ks_bau_sichert_je_repo_mit_cwd_im_richtigen_ordner(tmp_path, monkeypatch, capsys):
    """T7-52 (V2): `push`, `rev-parse`, `branch`, `ls-remote`, `fetch` des Code-Zweigs laufen im ks-bau-Ordner oder Klon,
    die des Papier-Zweigs im Papier-Ordner oder Papier-Hauptordner; keiner im Repo des Skript-Ordners.

    Gefangener Fehler: Sichern im falschen Repo (der Zweig hiesse gleich, laege aber in `kalter-stern`)."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch, gepusht=False, code_gepusht=False)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    papier, code = {w.haupt, w.target}, {w.klon, w.code}
    zweig_befehle = [(a, c) for _, a, c in w.git_cwd if a[0] in ("push", "rev-parse", "branch", "ls-remote", "fetch", "log")]
    assert zweig_befehle and all(c in papier | code for _, c in zweig_befehle), [c for _, c in zweig_befehle]
    push = [c for _, a, c in w.git_cwd if a[0] == "push"]
    assert push[0] in papier and push[1] in code
    loeschen = [c for _, a, c in w.git_cwd if a[:2] == ("branch", "-D")]
    assert len(loeschen) == 2 and loeschen[0] in papier and loeschen[1] in code
    # beide Repos tragen den Zweig auf ihrem eigenen origin
    assert _rgit(w.remote, "rev-parse", f"refs/heads/{RZWEIG}") != _rgit(w.code_remote, "rev-parse", f"refs/heads/{RZWEIG}")


def test_ruhen_ks_bau_wiederholung_nach_teilraeumung_setzt_fort(tmp_path, monkeypatch, capsys):
    """T7-53 (V2): Orca verweigert das zweite `rm`: der zweite Aufruf besteht die Vorpruefung trotz fehlendem Papier-Ordner,
    schreibt keinen zweiten Vermerk, raeumt nur den ks-bau-Ordner, Ergebnis "ruht"; ohne Vermerk bricht derselbe Zustand
    vor jeder Wirkung ab (T7-51).

    Gefangener Fehler: der Widerspruch "beide Eintraege vor jeder Wirkung" gegen "Fortsetzung" und ein doppelter Vermerk."""
    handgriffe = handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    w.rm_verweigert_ab = 2
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0 and "derselbe Befehl setzt fort" in out, out
    assert len(handgriffe) == 1, "Genau eine Handgriff-Zeile erwartet"
    aufruf = handgriffe[0]
    assert f"--versuch=orca worktree rm --worktree id:repo-code::{w.code}" in aufruf
    meldungen = [a.removeprefix("--fehler=") for a in aufruf if a.startswith("--fehler=")]
    assert meldungen == ["Orca verweigert rm (Test)"]
    assert aufruf[aufruf.index("--handgriff") + 1] == (
        f"Arbeitsordner-Eintrag id:repo-code::{w.code} in der Orca-App entfernen")
    assert not w.target.exists() and w.code.exists() and len(w.vermerke()) == 1
    w.rm_verweigert_ab = None
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "Fortsetzung" in out and "ruht · Ticket offen" in out, out
    assert len(w.vermerke()) == 1 and not w.code.exists()
    assert w.rm_pfade() == [str(w.target), str(w.code), str(w.code)] or [Path(p) for p in w.rm_pfade()] == [w.target, w.code, w.code]
    # derselbe Zustand ohne Vermerk ist nicht belegt: Abbruch vor jeder Wirkung
    w2 = KWelt(tmp_path / "w2", monkeypatch)
    _f_teilzustand_ohne_vermerk(w2)
    rc, out = ruhen_lauf(w2, capsys)
    assert rc != 0 and "Teilzustand nicht belegt" in out and w2.rm_pfade() == [], out


def _rest_ohne_code_ordner(w):
    """Code-Ordner von Hand geloescht (Git-Registrierung weg), sein Orca-Eintrag steht noch; beide Zweige gesichert auf origin,
    Ruhe-Vermerk traegt beide Paare (belegter Teilzustand), danach nur noch der Orca-Rest."""
    papier_paar = f"{RZWEIG}@{w.kopf}"
    code_paar = f"ks-bau:{RZWEIG}@{w.code_kopf}"
    _rgit(w.code, "push", "-q", "origin", RZWEIG)
    _rgit(w.klon, "worktree", "remove", str(w.code))
    w.vermerk(f"{papier_paar} {code_paar}")
    orig = w.orca

    def orca(*args):
        antwort = orig(*args)
        if args[:2] == ("worktree", "list"):
            antwort["worktrees"].append({"id": f"repo-code::{w.code}", "path": str(w.code), "branch": "refs/heads/" + RZWEIG,
                                         "repoId": "repo-code", "hostId": "local", "isMainWorktree": False,
                                         "childWorktreeIds": [], "parentWorktreeId": None})
        return antwort
    w.orca = orca


def _rest_arbeitende_sitzung(w):
    # V7: E12 behandelt working als Warten; fuer den wirkungslosen Abbruch ist blocked der Personen-Beleg.
    w.sitzungen[ot.norm(w.code)] = sitzung("blocked")


def _rest_terminal(w):
    # V7: dieselbe E13-Terminalform wie beim vorhandenen Ordner, kein nackter String.
    w.terminale[ot.norm(w.code)] = [{"handle": "terminal", "ptyId": "pty-terminal", "connected": True,
                                   "orphaned": False, "verdict": "live", "executionHostId": "remote"}]


@pytest.mark.parametrize("zustand", [_rest_arbeitende_sitzung, _rest_terminal], ids=["arbeitende-sitzung", "lebendes-terminal"])
def test_ruhen_ks_bau_orca_rest_ohne_ordner_mit_sitzung_oder_terminal_bricht_vor_jeder_wirkung_ab(
        tmp_path, monkeypatch, capsys, zustand):
    """T7-51 (Sammel-Nachbesserung 5, gc-e47164ea7d1c-r0-s1-v0-4): ein Orca-Resteintrag eines fehlenden Ordners mit arbeitender
    Sitzung oder lebendem Terminal ist wie bei einem vorhandenen Ordner ein Abbruch vor jeder Wirkung (kein `worktree rm`).

    Gefangener Fehler: Sitzung/Terminal wurden nur fuer vorhandene Ordner geprueft; der Rest wurde ungesehen geraeumt."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    _rest_ohne_code_ordner(w)
    zustand(w)
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0, out
    assert w.rm_pfade() == [] and "laeuft" in w.labels and w.wirkungen() == [], (w.wirkungen(), out)
    if zustand is _rest_arbeitende_sitzung:
        # V7: auch am Orca-Rest bleiben beide Personen-Zustaende gesperrt; working wartet statt sofort abzubrechen.
        w.sitzungen[ot.norm(w.code)] = sitzung("waiting")
        rc, out = ruhen_lauf(w, capsys)
        assert rc != 0 and w.wirkungen() == [] and "laeuft" in w.labels, out
        w.sitzungen[ot.norm(w.code)] = sitzung("working")
        def bei_pause(n):
            assert w.wirkungen() == [] and w.target.exists()
            w.sitzungen[ot.norm(w.code)] = sitzung("blocked")
        w.bei_pause = bei_pause
        rc, out = ruhen_lauf(w, capsys)
        assert rc != 0 and w.pausen == 1, out
        assert w.wirkungen() == [] and w.target.exists() and "laeuft" in w.labels
        assert len(w.vermerke()) == 1 and "ruhen wartet" in out


class _FakeAufRuhe(FakeB2Auf):
    """`auf` fuer ein geruhtes `ks-bau`-Ticket: Ruhe-Vermerk mit beiden Paaren, gesicherte Zweige in beiden Repos."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.ruhe_vermerk = True
        self.remote_zweige = {self.zweig: "c" * 40}
        self.papier_add = []

    def weg_kommentare(self, nr):
        return [{"body": f"<!-- ks-ruht #{nr} {self.zweig}@{'c' * 40} ks-bau:{self.zweig}@{'c' * 40} -->\nRuhen",
                 "createdAt": "2026-12-16T10:00:00Z"}]

    def werkstueck_pfad(self, projekt, nr):
        return self.ablage / projekt / str(nr)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        if args[:3] == ("worktree", "add", "-b"):
            self.papier_add.append((args[3], args[5], Path(cwd)))
            pfad = Path(args[4])
            pfad.mkdir(parents=True)
            self.kinder[pfad] = {"id": "kind::" + str(pfad), "path": str(pfad), "branch": "refs/heads/" + args[3],
                                 "repoId": self.repo_id(self.haupt), "childWorktreeIds": [], "parentWorktreeId": None}
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("remote", "get-url", "origin") and Path(cwd) == self.target:
            # Runde 2: der schon stehende Code-Ordner stammt aus `ks-bau` (Herkunft des Ordners entscheidet den Weg)
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/ks-bau.git\n", returncode=0)
        if args == ("rev-parse", "--abbrev-ref", "HEAD") and Path(cwd) not in (self.klon, self.haupt):
            # der von Orca angelegte Code-Ordner steht auf dem Ticket-Zweig (die Grundkopien bleiben auf `main`)
            return SimpleNamespace(stdout=self.zweig, returncode=0)
        return super().git(*args, cwd=cwd, erlaubt=erlaubt, **kw)


@pytest.mark.parametrize("schalter", [None, "alt"], ids=["schalter-leer", "schalter-alt"])
def test_auf_geruhtes_ks_bau_ticket_setzt_beide_ordner_auf_den_gesicherten_zweigen_auf(tmp_path, monkeypatch, schalter):
    """T7-54 (V2, V4): Ruhe-Vermerk mit ks-bau-Paar und gesicherte Zweige in beiden Repos, Schalter leer und `alt`: `weg_von()`
    liefert `ks-bau`, beide Ordner entstehen auf den gesicherten Zweigen (kein neuer Zweig ab `origin/main`).

    Gefangener Fehler: stiller neuer Stand statt der gesicherten Arbeit."""
    w = _FakeAufRuhe(tmp_path, monkeypatch)
    if schalter is None:
        monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    else:
        monkeypatch.setenv("KS_TICKET_WEG", schalter)
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = [c for c in w.log if c[:3] == ("orca", "worktree", "create")]
    assert create[create.index("--repo") + 1] == "id:repo-ks-bau"
    assert create[create.index("--branch") + 1] == w.zweig
    assert create[create.index("--base-branch") + 1] == "origin/" + w.zweig
    assert [a[:2] for a in w.papier_add] == [(w.zweig, "origin/" + w.zweig)]
    assert w.papier_add[0][2] == w.haupt
    assert w.unterlaeufe == []                          # kein neuer Papier-Zweig ab origin/main


def test_ruhen_alt_ordner_unveraendert(tmp_path, monkeypatch, capsys):
    """T7-55 (V2): Alt-Ordner und ordnerloses Alt-Ticket laufen ueber den alten Ablauf: der `ks-bau`-Ablauf wird nie
    betreten (die Tests aus `tests/test_orca_ticket_ruhen.py` laufen unveraendert).

    Gefangener Fehler: Rueckschritt fuer Alt-Tickets. Alter Stand: gruen (Absicherung, ausgewiesen)."""
    handgriffe_abfangen(monkeypatch)
    monkeypatch.setattr(ot, "ruhen_ks_bau", lambda *a, **k: pytest.fail("ks-bau-Ablauf fuer ein Alt-Ticket"), raising=False)
    w = RWelt(tmp_path / "w", monkeypatch, gepusht=False)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "ruht · Ticket offen" in out, out
    rc, out = ruhen_lauf(w, capsys)                    # ordnerlos: derselbe Befehl, "ruht schon"
    assert rc == 0 and "ruht schon" in out, out


# --- Runde 2 (Audit d297a78c5759): Unterfaelle von T7-50 bis T7-54 und T7-48 -------------------------------------------------

def test_ruhen_ks_bau_veroeffentlicht_nichts_wenn_die_vorpruefung_der_code_seite_scheitert(tmp_path, monkeypatch, capsys):
    """T7-51 (Runde 2, gc-s1-v0-1): der Papier-Zweig ist noch nicht auf origin, `origin` des Code-Zweigs weicht ab: kein einziger
    echter Push, kein Vermerk, keine Marken-Aenderung.

    Gefangener Fehler: die Papier-Seite wurde veroeffentlicht, bevor die Code-Seite ihre Vorpruefung bestanden hatte."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch, gepusht=False)
    _f_origin_weicht_ab(w)
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0 and "origin weicht ab" in out, out
    assert [a for _, a, _ in w.git_cwd if a[0] == "push" and "--dry-run" not in a] == []
    assert RZWEIG not in w.remote_zweige() and w.vermerke() == [] and "laeuft" in w.labels
    assert [e for e in w.effects if e[0] in ("gh", "orca")] == []


class _KWeltPapierWurzel(KWelt):
    """Papier-Ordner wie in Produktion ueber den Vertrag `papier_ordner_von` (`KS_PAPIER_ROOT`), NICHT die Standard-Ablage."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.vertrag_aufrufe = []

    def werkstueck_pfad(self, projekt, nr):
        return self.haupt.parent / "standard-ablage-ohne-papier" / str(nr)

    def papier_soll(self, nr):
        return self.target

    def papier_vorhanden(self, nr, code_ordner=None):
        self.vertrag_aufrufe.append((nr, code_ordner))
        return self.target if os.path.lexists(self.target) else None


def test_ruhen_ks_bau_findet_den_papier_ordner_ueber_den_vertrag_nicht_ueber_die_standard_ablage(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 2, gc-s1-v0-3): `_ruhe_seiten()` fragt `naht.papier_ordner()`; liegt der Papier-Ordner (z. B. `KS_PAPIER_ROOT`)
    nicht in der Standard-Ablage, wird er trotzdem gesichert und geraeumt.

    Gefangener Fehler: Papier-Ordner ueber `werkstueck_pfad()` statt ueber den Vertrag von `papier_ordner_von()`; der Ordner
    galt als geraeumt und blieb stehen (oder der Lauf brach mit `Teilzustand nicht belegt` ab)."""
    handgriffe_abfangen(monkeypatch)
    w = _KWeltPapierWurzel(tmp_path / "w", monkeypatch)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.vertrag_aufrufe and not w.target.exists() and not w.code.exists()
    assert [Path(p) for p in w.rm_pfade()] == [w.target, w.code]


# Runde 3 (V7, Begruendungszeile): der Naht-Test von Runde 2 (`papier_ordner()` mit Vertrags-Rueckweg ueber `wurzeln.papier_basis`) ist ersetzt
# durch `test_naht_papier_soll_und_vorhanden_folgen_dem_vertrag_mit_echtem_wurzeln` (echter `wurzeln`; der Rueckweg war unerreichbar).


def test_ruhen_ks_bau_registrierter_aber_von_hand_geloeschter_ordner_wird_vor_dem_zweig_ausgetragen(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 2, cr-2): beide Ordner von Hand geloescht, Git fuehrt sie noch: `git worktree remove --force <pfad>` je Seite
    (nur fuer Eintraege, deren Ordner fehlt), danach faellt der lokale Zweig; Ergebnis "ruht".

    Gefangener Fehler: `branch -D` scheitert, weil der Zweig noch an der toten Registrierung haengt."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    w.entry = w.code_entry = False
    _rm(w.target)
    _rm(w.code)
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, RZWEIG, True, w.klon)])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "ruht" in out, out
    entfernt = [(Path(c), ot.norm(a[-1])) for _, a, c in w.git_cwd if a[:3] == ("worktree", "remove", "--force")]
    assert entfernt == [(w.haupt, ot.norm(w.target)), (w.klon, ot.norm(w.code))]
    assert not _rgit(w.haupt, "branch", "--list", RZWEIG) and not _rgit(w.klon, "branch", "--list", RZWEIG)


def test_ruhen_ks_bau_teilzustand_mit_gelandetem_papier_zweig_setzt_fort(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 2, cr-3): der Papier-Zweig war schon gelandet (nicht im Vermerk), steht aber noch auf origin; Orca verweigert
    das zweite `rm`. Die Wiederholung belegt den Teilzustand nur mit den Paaren, die der erste Lauf geschrieben hat.

    Gefangener Fehler: `Teilzustand nicht belegt`, weil jeder origin-Zweig im Vermerk stehen sollte."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    _rgit(w.target, "push", "-q", "origin", "HEAD:refs/heads/main")          # Papier-Zweig gelandet, Zweig auf origin bleibt
    _rgit(w.haupt, "fetch", "-q", "origin")
    w.rm_verweigert_ab = 2
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0 and "derselbe Befehl setzt fort" in out and not w.target.exists() and w.code.exists(), out
    (text,) = w.vermerke()
    kopf = text.split("\n", 1)[0].split()
    assert f"ks-bau:{RZWEIG}@{w.code_kopf}" in kopf and f"{RZWEIG}@{w.kopf}" not in kopf          # nur das Code-Paar
    w.rm_verweigert_ab = None
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "Fortsetzung" in out and not w.code.exists() and len(w.vermerke()) == 1, out


def test_ruhen_ohne_ordner_erkennt_ks_bau_am_vermerk_auch_ohne_klon_zweig(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 2, cr-5): beide Ordner geraeumt, der Code-Zweig ist auf origin geloescht (gelandet): der Ruhe-Vermerk mit
    `ks-bau:`-Paar haelt den Weg `ks-bau`; `ruhen` geht den `ks-bau`-Ablauf, nicht den Alt-Weg.

    Gefangener Fehler: Entscheidung nur ueber den Klon-Zweig (`_ruhe_ks_bau_ordnerlos`), der Weg kippt still auf Alt."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    _rgit(w.klon, "push", "-q", "origin", "--delete", RZWEIG)
    _rgit(w.klon, "fetch", "-q", "--prune", "origin")
    aufrufe = []
    echt = ot.ruhen_ks_bau
    monkeypatch.setattr(ot, "ruhen_ks_bau", lambda *a, **k: aufrufe.append(1) or echt(*a, **k))
    rc, out = ruhen_lauf(w, capsys)
    assert aufrufe and rc == 0 and "ruht schon" in out, out


def test_worktrees_unlesbarer_klon_ist_nur_beim_ks_bau_weg_oder_unklarem_weg_fatal(tmp_path, capsys):
    """T7-46 (Runde 2, cr-7): ein Ticket mit eigenem Alt-Ordner oder Alt-Vermerk laeuft bei unlesbarem Klon mit lauter Hinweiszeile
    weiter; ohne Weg-Beleg oder mit `ks-bau:`-Paar bleibt es ein Abbruch vor jeder Wirkung.

    Gefangener Fehler: ein defekter ks-bau-Klon sperrt jedes Alt-Ticket (`ruhen`, `auf`, `ende`)."""
    klon = tmp_path / "klon"
    (klon / ".git").mkdir(parents=True)
    roh = "worktree %s\0branch refs/heads/ticket/9102-x\0\0" % (tmp_path / "9102")
    kommentare = []

    def kaputt(*args, **kw):
        if kw.get("cwd") == klon:
            raise ot.Abbruch("git worktree list: Exit 128")
        return SimpleNamespace(stdout=roh)

    def gh(*args):
        # V7-Begruendung (Sammel-Nachbesserung 8): der Alt-Beleg aus dem eigenen Ordner verlangt lesbare Marken (`labels`, hier leer).
        return json.dumps({"labels": [], "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in kommentare]})
    naht = SimpleNamespace(git=kaputt, grundkopie_pfad=lambda projekt: klon, gh=gh,
                           papier_soll=lambda nr: klon.parent / "papier" / nr)   # V7: siehe oben (cr-2)
    assert [z.nr for z in ot.worktrees(naht, nr="9102")] == ["9102"]          # eigener Alt-Ordner
    assert "HINWEIS" in capsys.readouterr().err
    kommentare[:] = ["<!-- ks-ruht #9103 ticket/9103-x@" + "a" * 40 + " -->\nRuhen"]
    assert ot.worktrees(naht, nr="9103")                                       # Alt-Vermerk ohne ks-bau-Paar
    assert "HINWEIS" in capsys.readouterr().err
    kommentare[:] = []
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):                      # Weg erst ueber den Klon zu bestimmen
        ot.worktrees(naht, nr="9103")
    kommentare[:] = ["<!-- ks-ruht #9103 ticket/9103-x@%s ks-bau:ticket/9103-x@%s -->\nRuhen" % ("a" * 40, "b" * 40)]
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):
        ot.worktrees(naht, nr="9103")
    capsys.readouterr()
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):                      # ohne Ticket-Nummer und ohne `sammel`: wie bisher fatal
        ot.worktrees(naht)
    # Runde 3 (cr-4): ein ausdruecklicher Sammellauf laeuft mit lauter Hinweiszeile weiter, ohne Klon-Ordner (sie werden in diesem
    # Lauf nicht geraeumt); Alt-Ordner bleiben in der Liste.
    assert [z.nr for z in ot.worktrees(naht, sammel=True)] == ["9102"]
    assert "kein Klon-Ordner wird in diesem Lauf geraeumt" in capsys.readouterr().err


def test_auf_geruhtes_ks_bau_ticket_mit_vorhandenem_code_ordner_stellt_den_papier_ordner_auf_dem_gesicherten_zweig_her(
        tmp_path, monkeypatch):
    """T7-54 (Runde 2, gc-s1-v0-2 / cr-4): der Code-Ordner steht schon (unterbrochene Anlage), der Papier-Ordner fehlt, der Ruhe-
    Vermerk traegt beide Paare: der Papier-Ordner entsteht auf dem gesicherten Zweig, nicht ab `origin/main`.

    Gefangener Fehler: bei vorhandenem Code-Ordner wurde die Papier-Seite uebersprungen und frisch ab `origin/main` angelegt."""
    w = _FakeAufRuhe(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    w.target = w.basis_dir / "2700"
    w.target.mkdir(parents=True, exist_ok=True)
    w.ziele = [(w.target, w.zweig)]                                           # der Code-Ordner steht schon
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert [a[:2] for a in w.papier_add] == [(w.zweig, "origin/" + w.zweig)]
    assert w.unterlaeufe == []                                                # kein neuer Papier-Zweig ab origin/main


@pytest.mark.parametrize("fall", [_fall_papier_zweig_ungelandet, _fall_papier_unsauber],
                         ids=["papier-zweig-ungelandet", "papier-unsauber"])
def test_praxis_tor_ks_bau_verlangt_auch_die_papier_seite(tmp_path, monkeypatch, fall):
    """T7-48 (Runde 2, cr-6): Code-Antrag gemergt, Marke gruen, aber der Papier-Zweig traegt einen ungelandeten Commit oder der
    Papier-Ordner ist unsauber und kein Papier-Antrag gemergt: das Tor bleibt zu; mit gemergtem Papier-Antrag oder nachweislich
    leerer Papier-Seite ist es frei.

    Das Tor wird direkt gelesen (wie bei den LEER-Faellen), weil `ende` solche Papier-Zustaende schon vorher in seiner
    Ordner-Pruefung abfaengt; das Tor muss auch fuer `--pruefen`, `ohne_ordner` und jeden anderen Aufrufer allein tragen.
    Gefangener Fehler: das Tor prueft bei einem `ks-bau`-Ticket nur den Code-Antrag, die Papier-Seite bleibt unbelegt."""
    w = _FakeTor(tmp_path, monkeypatch)
    fall(w)
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is False and "Papier" in tor, tor
    assert w.effects == []
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, cr-4): ein gemergter Papier-Antrag belegt die Papier-Seite nur noch, wenn auch
    # der Papier-Zweig gelandet ist (`p_ancestor = 0`); mit ungelandetem Zweig bleibt das Tor zu (neuer Test unten).
    # V7 (U6 F8, Festlegung 9): gemergter Papier-Antrag verlangt eine gruene `art=papier`-Marke nach dem Merge.
    w.papier_prs = [_pr(w.zweig)]                         # Papier-Antrag gemergt: die Papier-Seite ist belegt
    w.praxis.append({"body": (_MARKE_TEXT % "GRUEN").replace("art=code", "art=papier"), "createdAt": "2026-12-04T00:00:00Z"})
    w.p_ancestor = 0
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is True, tor


# --- Runde 3 (Audit e47164ea7d1c): Teil (e) -------------------------------------------------------------------------

class _KWeltKlonDefekt(KWelt):
    """Der ks-bau-Klon wird nach dem ersten Lauf unlesbar (jeder Git-Aufruf dort scheitert)."""
    klon_defekt = False

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if self.klon_defekt and Path(cwd) == self.klon:
            raise ot.Abbruch("git %s: Exit 128 (Test: Klon unlesbar)" % args[0])
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)


def test_ruhen_ordnerlos_bricht_bei_unlesbarem_klon_vor_jeder_wirkung_ab(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 3, gc-s1-v0-2 / cr-2): ordnerloses Ticket, dessen ks-bau-Klon unlesbar ist: die Weg-Erkennung bricht ab, und
    `ruhen` endet vor jeder Wirkung; es faellt NICHT auf den Alt-Weg zurueck (fail-open).

    Gefangener Fehler: `_ruhe_ks_bau_ordnerlos()` fing jeden `Abbruch` und nahm den Alt-Weg (Vermerk/Zweige des falschen Repos)."""
    handgriffe_abfangen(monkeypatch)
    w = _KWeltKlonDefekt(tmp_path / "w", monkeypatch)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    vorher = (len(w.effects), len(w.vermerke()), [a for _, a, _ in w.git_cwd if a[0] == "push"])
    w.klon_defekt = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0 and "ruht schon" not in out, out
    assert (len(w.effects), len(w.vermerke()), [a for _, a, _ in w.git_cwd if a[0] == "push"]) == vorher


# V7-Begruendung (cr-3, U6 F3, Audit 8b8145886679 cr-1): `_ruhe_ks_bau_ordnerlos` liest Ticket-Marken/-Kommentare (`gh`,
# leere `labels` im Stub) und bei Alt-Befund die Skript-Herkunft (`_skript_weg` ueber `git remote get-url origin`); Alt-Herkunft `kalter-stern`.
def _stub_git(*a, **k):
    assert a == ("remote", "get-url", "origin") and k.get("cwd") == ot.ROOT, (a, k)
    return SimpleNamespace(stdout="https://github.com/Hans-Henschel/kalter-stern.git", returncode=0)


_STUB_NAHT = SimpleNamespace(gh=lambda *a, **k: json.dumps({"comments": [], "labels": []}), git=_stub_git)


def test_ruhen_ordnerlos_alt_befund_bleibt_der_alt_weg(monkeypatch):
    """T7-55 (Runde 3, gc-s1-v0-2): nur der eindeutige Befund `alt` oder `None` fuehrt auf den Alt-Weg (kein Abbruch)."""
    for befund, erwartet in (("alt", False), (None, False), ("ks-bau", True)):
        monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None, b=befund: b)
        assert ot._ruhe_ks_bau_ordnerlos(_STUB_NAHT, "9999") is erwartet

    def bricht(naht, nr, ordner=None, text="Klon unlesbar"):
        raise ot.Abbruch(text)
    monkeypatch.setattr(ot, "weg_erkennen", bricht)
    with pytest.raises(ot.Abbruch, match="Klon unlesbar"):
        ot._ruhe_ks_bau_ordnerlos(_STUB_NAHT, "9999")
    # Widerspruch (2d): Zweig im Klon UND Papier-Repo, Vermerk ohne ks-bau-Paar: bleibt ein Abbruch
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: bricht(
        naht, nr, text="Weg von #9999 nicht eindeutig: Zweig im ks-bau-Klon: ja, Zweig im Papier-Repo: ja, Ruhe-Vermerk ohne ks-bau-Paar"))
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        ot._ruhe_ks_bau_ordnerlos(_STUB_NAHT, "9999")


def test_ruhen_ordnerlos_nur_papier_zweig_ohne_beleg_bricht_laut_ab(tmp_path, monkeypatch, capsys):
    """T7-55 (Router-Entscheid A, Sammel-Nachbesserung 4 gc-s0-v0-2): nur ein Papier-Zweig, kein Ruhe-Vermerk, keine Marke (lesbarer
    Klon ohne Zweig): `ruhen` bricht vor jeder Wirkung laut ab (wie `auf` und `ende`), kein stiller Alt-Weg. Mit Zweig auch im Klon und
    einem Vermerk ohne ks-bau-Paar bleibt es ein Abbruch (Widerspruch).

    Gefangener Fehler: `_ruhe_ks_bau_ordnerlos` machte aus dem Fall ohne Beleg den Alt-Weg (still)."""
    zweig = "ticket/9210-x"
    haupt, sha = _echt_papier_repo(tmp_path, zweig)
    _rgit(haupt, "branch", zweig, sha)                                         # lokaler Papier-Zweig
    klon, klon_remote = tmp_path / "klon", tmp_path / "klon_remote.git"
    _rgit(tmp_path, "init", "-q", "--bare", "-b", "main", str(klon_remote))
    _rgit(tmp_path, "clone", "-q", str(klon_remote), str(klon))
    n = _EchtNaht(haupt, klon, [])
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1; Router-Entscheid A): der Fall ohne jeden Beleg lief bisher laut
    # auf dem Alt-Weg; jetzt bricht er wie in `auf`/`ende` vor jeder Wirkung ab (neuer Test unten: T7-55 nur-papier-zweig).
    with pytest.raises(ot.Abbruch, match="Zweig im ks-bau-Klon: nein"):
        ot._ruhe_ks_bau_ordnerlos(n, "9210")
    _rgit(klon, "commit", "-q", "--allow-empty", "-m", "basis")
    _rgit(klon, "branch", zweig)                                               # Zweig auch im Klon
    n.kommentare = [f"<!-- ks-ruht #9210 {zweig}@{sha} -->\nRuhen"]            # Alt-Vermerk widerspricht
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        ot._ruhe_ks_bau_ordnerlos(n, "9210")


def test_ruhen_ks_bau_ruht_schon_nimmt_gelandete_origin_zweige_aus_dem_paar_vergleich(tmp_path, monkeypatch, capsys):
    """T7-53 (Runde 3, gc-s0-v0-1): der Papier-Zweig war vor dem ersten Lauf gelandet (steht nie im Vermerk), liegt aber noch auf
    origin; die Wiederholung meldet "ruht schon", wie der Teilzustand dieselben Paare vergleicht.

    Gefangener Fehler: zwei verschiedene Paar-Filter; "ruht schon" zaehlte den gelandeten Zweig mit und lief erneut an."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    _rgit(w.target, "push", "-q", "origin", "HEAD:refs/heads/main")           # Papier-Zweig gelandet, bleibt auf origin
    _rgit(w.haupt, "fetch", "-q", "origin")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    (text,) = w.vermerke()
    assert "ks-bau:" in text and text.split("\n", 1)[0].count(RZWEIG) == 1        # nur das Code-Paar steht im Vermerk
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "ruht schon" in out, out


class _EchtNaht(ot.Naht):
    """Echte Naht (echter `wurzeln`/Vertrag) mit Wegwerf-Repos; nur Orte und `gh` kommen aus dem Test."""

    def __init__(self, papier_haupt, klon, kommentare=()):
        super().__init__()
        self._haupt, self._klon, self.kommentare = papier_haupt, klon, list(kommentare)

    def grundkopie_pfad(self, projekt):
        return self._haupt if projekt == ts.PAPIER_PROJEKT else self._klon

    def gh(self, *args, zeit=None):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        if args[:2] == ("issue", "view"):
            return json.dumps({"labels": [], "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in self.kommentare]})
        if args[:2] == ("pr", "list"):
            return "[]"
        raise AssertionError(args)


def _echt_papier_repo(tmp_path, zweig):
    """Papier-Repo mit origin und einem gesicherten Zweig `zweig` auf origin; `haupt` bleibt auf `main`."""
    remote, haupt = tmp_path / "papier_remote.git", tmp_path / "papier_haupt"
    _rgit(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    _rgit(tmp_path, "clone", "-q", str(remote), str(haupt))
    (haupt / "README.md").write_text("papier\n", encoding="utf-8")
    _rgit(haupt, "add", "README.md")
    _rgit(haupt, "commit", "-q", "-m", "basis")
    _rgit(haupt, "branch", "-M", "main")
    _rgit(haupt, "push", "-q", "origin", "main")
    _rgit(haupt, "checkout", "-q", "-b", zweig)
    (haupt / "stand.md").write_text("stand\n", encoding="utf-8")
    _rgit(haupt, "add", "stand.md")
    _rgit(haupt, "commit", "-q", "-m", "stand")
    sha = _rgit(haupt, "rev-parse", "HEAD")
    _rgit(haupt, "push", "-q", "origin", zweig)
    _rgit(haupt, "checkout", "-q", "main")
    _rgit(haupt, "branch", "-D", zweig)
    return haupt, sha


def _vermerk_text(nr, zweig, sha):
    return f"<!-- ks-ruht #{nr} {zweig}@{sha} ks-bau:{zweig}@{sha} -->\nRuhen"


@pytest.mark.parametrize("wurzel", ["standard-ablage", "papier-root-fehlt"])
def test_naht_papier_soll_und_vorhanden_folgen_dem_vertrag_mit_echtem_wurzeln(tmp_path, monkeypatch, wurzel):
    """T7-53 (Runde 3, gc-s1-v0-1): echte Naht, echter `wurzeln`, Wegwerf-Ordner. `papier_soll()` rechnet den Ort nach dem Vertrag
    (`KS_PAPIER_ROOT`, sonst Standard-Ablage) OHNE Existenz zu verlangen; `papier_vorhanden()` liefert `None`, solange der Ordner
    fehlt, danach den Ordner. Relativer `KS_PAPIER_ROOT` bleibt ein lauter Abbruch.

    Gefangener Fehler: der Rueckweg "Ordner fehlt => Soll-Pfad" war in Produktion unerreichbar (`wurzeln.papier_basis()` wirft bei
    fehlendem Ordner immer `WurzelFehler`), und ohne Code-Ordner wurde `KS_PAPIER_ROOT` umgangen."""
    n = ot.Naht()
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    if wurzel == "standard-ablage":
        monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
        soll = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "2118"
    else:
        wurzel_ordner = tmp_path / "root" / "2118"
        monkeypatch.setenv("KS_PAPIER_ROOT", str(wurzel_ordner))
        with pytest.raises(ts.wurzeln.WurzelFehler):      # der echte Vertrag kennt den fehlenden Ordner nur als Fehler
            ts.wurzeln.papier_basis(workspace_root=str(tmp_path))
        # Begruendung (Sammel-Nachbesserung 2, cr-3): `KS_PAPIER_ROOT` gilt nur, wo der Papier-Ordner des Tickets nachweislich
        # steht (siehe `test_papier_soll_nimmt_papier_root_nur_fuer_das_eigene_ticket`); fehlt der Ordner, gilt der Standard-Ort.
        monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
        soll = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "2118"
    assert n.papier_soll("2118") == soll
    assert n.papier_vorhanden("2118") is None and n.papier_vorhanden("2118", tmp_path) is None
    soll.mkdir(parents=True)
    assert n.papier_vorhanden("2118") == soll
    monkeypatch.setenv("KS_PAPIER_ROOT", "relativ/2118")
    with pytest.raises(ot.Abbruch, match="nicht absolut"):
        n.papier_soll("2118")


@pytest.mark.parametrize("wurzel", ["standard-ablage", "papier-root-fehlt"])
def test_papier_gesichert_suchen_findet_den_zweig_bei_fehlendem_papier_ordner_und_stehendem_code_ordner(tmp_path, monkeypatch, wurzel):
    """T7-54 (Runde 3, gc-s1-v0-1 / cr-3): `auf` auf ein geruhtes `ks-bau`-Ticket, dessen Code-Ordner schon steht und dessen
    Papier-Ordner fehlt: mit echter Naht und echtem `wurzeln` findet die Suche den gesicherten Papier-Zweig (Vermerk + origin);
    steht der Papier-Ordner am Soll-Pfad, gibt es nichts zu holen.

    Gefangener Fehler: die Suche prueft einen anderen Pfad als der, an dem `auf` danach anlegt (und warf bei fehlendem Ordner)."""
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    zweig = "ticket/2118-x"
    haupt, sha = _echt_papier_repo(tmp_path, zweig)
    code = tmp_path / "code" / "2118"
    code.mkdir(parents=True)
    if wurzel == "standard-ablage":
        monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
        soll = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "2118"
    else:
        # Begruendung (Sammel-Nachbesserung 2, cr-3): ein `KS_PAPIER_ROOT` auf einen fehlenden Ordner gilt nicht, es gilt der Standard-Ort
        monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path / "root" / "2118"))
        monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
        soll = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "2118"
    n = _EchtNaht(haupt, tmp_path / "klon-nicht-vorhanden", [_vermerk_text("2118", zweig, sha)])

    def weiter(text):
        return ""
    assert ot._papier_gesichert_suchen(n, "2118", weiter, code) == (zweig, sha)
    soll.mkdir(parents=True)
    assert ot._papier_gesichert_suchen(n, "2118", weiter, code) is None


def test_papier_seite_pruefen_ohne_papier_ordner_ist_belegt_mit_echter_naht(tmp_path, monkeypatch):
    """T7-48 (Runde 3, gc-s1-v0-1): leere Papier-Seite (Zweig in `origin/main`), Papier-Ordner fehlt (geraeumt), Code-Ordner steht:
    das Tor ist belegt; mit echter Naht, echtem `wurzeln`, Wegwerf-Ordnern.

    Gefangener Fehler: die Naht fragte den Vertrag mit Code-Ordner und fand den Code-Ordner (oder warf) statt "Papier fehlt"."""
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
    zweig = "ticket/2118-x"
    haupt, sha = _echt_papier_repo(tmp_path, zweig)
    _rgit(haupt, "push", "-q", "origin", f"{sha}:refs/heads/main")                # Zweig gelandet: Papier-Seite leer
    _rgit(haupt, "fetch", "-q", "origin")
    code = tmp_path / "code" / "2118"
    code.mkdir(parents=True)
    n = _EchtNaht(haupt, tmp_path / "klon-nicht-vorhanden")
    assert ot._papier_seite_pruefen(n, "2118", SimpleNamespace(cwd=code), "Handgriff", lesend=True) is None


def test_auf_legt_den_papier_ordner_an_dem_ort_an_den_die_suche_prueft(tmp_path, monkeypatch):
    """T7-54 (Runde 3, cr-3): der gesicherte Papier-Zweig wird am Soll-Pfad der Naht angelegt (nicht an einem zweiten, anders
    gerechneten Ort).

    Gefangener Fehler: `_papier_gesichert_suchen` und die Anlage in `starten()` rechneten zwei Pfade."""
    class _Anderswo(_FakeAufRuhe):
        def papier_soll(self, nr):
            return tmp_path / "anderswo" / str(nr)

        def papier_vorhanden(self, nr, code_ordner=None):
            return None

    w = _Anderswo(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert [str(a[1]) for a in w.papier_add] == ["origin/" + w.zweig] and [Path(a[2]) for a in w.papier_add] == [w.haupt]
    assert (tmp_path / "anderswo" / "2700").is_dir()


def test_ohne_ordner_beenden_reicht_die_ticket_nummer_an_worktrees(tmp_path, monkeypatch):
    """T7-46 (Runde 3, cr-4): `ohne_ordner_beenden` fragt `worktrees()` MIT `nr`, damit ein reines Alt-Ticket bei unlesbarem
    Klon nicht ohne Not abbricht (Sammellaeufe ohne `nr`: Hinweiszeile, kein Abbruch, siehe T7-46 oben).

    Gefangener Fehler: `worktrees(naht)` ohne `nr` brach bei unlesbarem Klon immer ab, auch fuer Alt-Tickets."""
    aufrufe = []

    def spaeh(naht, zeit=None, lesend=False, nr=None):
        aufrufe.append(nr)
        raise ot.Abbruch("Test-Ende")
    monkeypatch.setattr(ot, "worktrees", spaeh)
    # #5586: ende umhuellt naht.gh schon vor dem Lesen; jeder tatsaechliche gh-Aufruf bleibt hier verboten.
    def gh(*args, **kwargs):
        raise AssertionError(f"gh darf vor Test-Ende nicht aufgerufen werden: {args!r} {kwargs!r}")

    # V7 (U6 F3): `ohne_ordner_beenden` prueft zuerst die Skript-Herkunft (`_skript_weg`); Alt-Herkunft `kalter-stern` im Stub.
    naht = SimpleNamespace(
        orca=lambda *a: {"truncated": False, "hostScope": {"omittedHostIds": []}, "worktrees": []},
        gh=gh, git=_stub_git,
        grundkopie_pfad=lambda projekt: tmp_path / "nix")
    with pytest.raises(ot.Abbruch, match="Test-Ende"):
        ot.ohne_ordner_beenden(naht, "9190", None, True)
    assert aufrufe == ["9190"]


# --- (f) Laufzeit-Zugriffe ueber wurzeln.papier_basis() und (d) Zaehler-Stand (Ticket #5280, Plan B'7.3b) ---------------
# Die Muster-Literale der Zaehler-Arten stehen in diesem Test nie am Stueck (aus Teilen gebildet): der Test zaehlt sich
# sonst selbst als Treffer (G-Laufwerk, Papier-Ordner, Eigen-Runner-Label).
_G_LW = "G" + ":/"
_PAPIER_ORT_TEXT = "docs/" + "belege/x"
_EIGEN_RUNNER = "self" + "-hosted"
_C23_TEXT = "//" + "g/"


def _papier_basis_naht(tmp_path, monkeypatch):
    papier = tmp_path / "papier"
    papier.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path / "freigabe"))
    return papier


def _ort_pruefen(ort, papier):
    ort = Path(ort).resolve()
    assert papier.resolve() in (ort, *ort.parents), "Ort %s liegt nicht unter dem Papier-Ort %s" % (ort, papier)


@pytest.mark.parametrize("skript", ["harness_vergleich_messung", "vertretung_schalter", "worker_prueftermin",
                                    "zaehlweg_leitung"])
def test_vier_skripte_loesen_den_papier_ort_ueber_papier_basis_auf(skript, tmp_path, monkeypatch):
    """T7-57 (f): mit `KS_PAPIER_ROOT` auf einen Wegwerf-Ordner liest oder durchsucht jedes Skript dort und nicht neben
    seiner eigenen Datei. Gefangener Fehler: der Zugriff haengt `__file__`-relativ am Code-Baum (Papier-Ort der Vorgabe
    statt der Einstellung). Testgrenze: nur die hier aufgerufenen Funktionen."""
    import importlib
    papier = _papier_basis_naht(tmp_path, monkeypatch)
    modul = importlib.import_module(skript if skript != "harness_vergleich_messung" else "scripts." + skript)
    if skript == "harness_vergleich_messung":
        gesehen = []
        monkeypatch.setattr(modul, "_beleg_schreiben", lambda pfad, *a, **k: gesehen.append(pfad))
        eingabe = tmp_path / "daten.json"
        eingabe.write_text("[]", encoding="utf-8")
        modul.main(["--eingabe", str(eingabe), "--jetzt", "2026-12-04T00:00:00+00:00",
                    "--quellen", str(Path(__file__).resolve().parents[1] / "tests/fixtures/langfuse_3583")])
        assert gesehen, "kein Beleg geschrieben"
        _ort_pruefen(gesehen[0], papier)
    elif skript == "vertretung_schalter":
        gesehen = []
        monkeypatch.setattr(modul, "_betrieb_bereit", lambda ordner: gesehen.append(ordner) or False)
        assert modul.main(["an"], uac=lambda *a: False) == 2
        _ort_pruefen(gesehen[0], papier)
    elif skript == "worker_prueftermin":
        monkeypatch.setattr(modul, "ROOT", None)
        plan = papier / "_archive/vorhaben/BAUPLAN_Probe.md"
        plan.parent.mkdir(parents=True)
        plan.write_text("**Ticket:** #1\n", encoding="utf-8")
        assert "_archive/vorhaben/BAUPLAN_Probe.md" in modul.plan_dateien_lesen()
    else:
        gesehen = []

        def haken(pfad, extern):
            gesehen.append(pfad)
            raise RuntimeError("nach dem Ort")
        monkeypatch.setattr(modul, "pruefe_hashes", haken)
        monkeypatch.setattr("sys.argv", ["zaehlweg_leitung.py", "--extern", str(tmp_path)])
        with pytest.raises(RuntimeError, match="nach dem Ort"):
            modul.main()
        _ort_pruefen(gesehen[0], papier)


# --- (d) Zaehler-Stand -----------------------------------------------------------------------------------------------
_SORTIERUNG = {"version": 1, "quelle": "test", "semantik": "test",
               "produkt": [{"muster": "scripts/**", "grund": "t"}, {"muster": ".claude/**", "grund": "t"},
                           {"muster": "config/**", "grund": "t"}],
               # W-KSBAU-9.2: der Rest ist Produkt, die haus-eigene Datei braucht ihre Zeile.
               "ausschluss": [], "einzeln": [{"pfad": "haus/h.py", "seite": "papier", "grund": "t"}]}
_HOOK_JSON = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
    {"type": "command", "command": "bash $CLAUDE_PROJECT_DIR/scripts/hooks/x.sh"}]}]}}
_BASIS_LISTE = ["C3\tscripts/a.py\t1", "C5\tscripts/b.py\t1", "HOOK\t.claude/settings.json\t1", "SH\tscripts/c.py\t1"]


def _schreibe(wurzel, rel, text):
    pfad = Path(wurzel) / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(text.encode("utf-8"))


def _zaehler_repo(tmp_path, stand=None, offen=""):
    repo = tmp_path / "zrepo"
    repo.mkdir()
    _g(repo, "init", "-q")
    _schreibe(repo, "config/ks_bau_sortierung.json", json.dumps(_SORTIERUNG))
    _schreibe(repo, "scripts/a.py", 'x = "%sfoo"\n' % _G_LW)
    _schreibe(repo, "scripts/b.py", 'p = "%s"\n' % _PAPIER_ORT_TEXT)
    _schreibe(repo, "scripts/c.py", 'l = "%s"\n' % _EIGEN_RUNNER)
    _schreibe(repo, "haus/h.py", 'x = "%sfoo"\n' % _G_LW)                # Haus-eigen: zaehlt nicht
    _schreibe(repo, ".claude/settings.json", json.dumps(_HOOK_JSON))
    _schreibe(repo, "config/ks_bau_zaehler_stand.txt", "".join(z + "\n" for z in (_BASIS_LISTE if stand is None else stand)))
    _schreibe(repo, "config/ks_bau_zaehler_offen.txt", offen)
    _g(repo, "add", "-A")
    return repo


def _a2():
    import ks_bau_a2_lauf
    return ks_bau_a2_lauf


def _stand_lauf(repo, capsys):
    code = _a2().main(["zaehler-stand", "--klon", str(repo)])
    aus = capsys.readouterr()
    return code, aus.out + aus.err


def test_zaehler_stand_liste_gegen_stand_meldet_jede_abweichung_mit_art_und_datei(tmp_path, capsys):
    """T7-39: gleiche Liste Exit 0; neue Datei, hoehere Zahl, neue Art, Tausch, Rueckgang, zusaetzlicher Hook-Aufruf Exit 1 mit
    der Diff-Zeile. Gefangener Fehler: Vergleich nur ueber Summen, nicht gezaehlter Hook-Zuwachs."""
    repo = _zaehler_repo(tmp_path)
    assert _a2().zaehler_liste(repo) == _BASIS_LISTE
    code, text = _stand_lauf(repo, capsys)
    assert code == 0 and "Treffer in offen.txt: 0" in text, text

    def lauf_mit(aenderung):
        aenderung()
        _g(repo, "add", "-A")
        return _stand_lauf(repo, capsys)

    a_alt = 'x = "%sfoo"\n' % _G_LW
    code, text = lauf_mit(lambda: _schreibe(repo, "scripts/neu.py", 'y = "%s1"\n' % _G_LW))
    assert code == 1 and "+C3\tscripts/neu.py\t1" in text, text
    (repo / "scripts/neu.py").unlink()
    code, text = lauf_mit(lambda: _schreibe(repo, "scripts/a.py", a_alt + 'z = "%sbar"\n' % _G_LW))
    assert code == 1 and "+C3\tscripts/a.py\t2" in text and "-C3\tscripts/a.py\t1" in text, text
    code, text = lauf_mit(lambda: _schreibe(repo, "scripts/a.py", a_alt + 'q = "%s"\n' % _C23_TEXT))
    assert code == 1 and "+C23\tscripts/a.py\t1" in text, text
    _schreibe(repo, "scripts/a.py", a_alt)
    code, text = lauf_mit(lambda: (_schreibe(repo, "scripts/d.py", 'p = "%s"\n' % _PAPIER_ORT_TEXT),
                                   (repo / "scripts/b.py").unlink()))
    assert code == 1 and "-C5\tscripts/b.py\t1" in text and "+C5\tscripts/d.py\t1" in text, text
    (repo / "scripts/d.py").unlink()
    _schreibe(repo, "scripts/b.py", 'p = "%s"\n' % _PAPIER_ORT_TEXT)
    code, text = lauf_mit(lambda: (repo / "scripts/c.py").unlink())
    assert code == 1 and "-SH\tscripts/c.py\t1" in text, text
    _schreibe(repo, "scripts/c.py", 'l = "%s"\n' % _EIGEN_RUNNER)
    zwei = json.loads(json.dumps(_HOOK_JSON))
    zwei["hooks"]["PreToolUse"][0]["hooks"].append(
        {"type": "command", "command": "bash $CLAUDE_PROJECT_DIR/scripts/hooks/y.sh"})
    code, text = lauf_mit(lambda: _schreibe(repo, ".claude/settings.json", json.dumps(zwei)))
    assert code == 1 and "+HOOK\t.claude/settings.json\t2" in text, text
    _schreibe(repo, ".claude/settings.json", json.dumps(_HOOK_JSON))
    code, text = lauf_mit(lambda: None)
    assert code == 0, text


def test_zaehler_stand_erhoehter_schluessel_steht_nur_in_offen_doppelt_ist_ein_dateifehler(tmp_path, capsys):
    """T7-39 (Ueberlappung, Einwand Runde 14): Schluessel mit Basis 1, heute 3: nur in offen.txt mit 3 -> Exit 0; in beiden
    Dateien (1 und 3, 3 und 3, 1 und 1) -> Exit 2 `Schluessel doppelt`. Gefangener Fehler: Zuwachs neben dem Basiswert."""
    rest = [z for z in _BASIS_LISTE if "scripts/a.py" not in z]
    repo = _zaehler_repo(tmp_path, stand=rest, offen="C3\tscripts/a.py\t3\n")
    _schreibe(repo, "scripts/a.py", ('x = "%sfoo"\n' % _G_LW) * 3)
    _g(repo, "add", "-A")
    code, text = _stand_lauf(repo, capsys)
    assert code == 0 and "Treffer in offen.txt: 3" in text, text  # Summe der Gesamtwerte (Spalte 3), nicht Zeilenzahl (Audit gc-s0-v0-1)
    for stand_zahl, offen_zahl in ((1, 3), (3, 3), (1, 1)):
        _schreibe(repo, "config/ks_bau_zaehler_stand.txt",
                  "".join(z + "\n" for z in ["C3\tscripts/a.py\t%d" % stand_zahl] + rest))
        _schreibe(repo, "config/ks_bau_zaehler_offen.txt", "C3\tscripts/a.py\t%d\n" % offen_zahl)
        code, text = _stand_lauf(repo, capsys)
        assert code == 2 and "Schluessel doppelt" in text and "C3 scripts/a.py" in text, (stand_zahl, offen_zahl, text)


def test_zaehler_stand_baut_die_liste_aus_den_bausteinen_der_messlatte_ohne_muster_kopie():
    """T7-39 (AST): der Unterbefehl nennt `_git_grep_zaehlung` und `_hook_werkstatt_zaehlung` der Messlatte und traegt keines
    ihrer Muster als Text. Gefangener Fehler: Muster-Kopie im Unterbefehl."""
    import ast
    import ks_bau_lauf_messung as ml
    baum = ast.parse(Path(_a2().__file__).read_text(encoding="utf-8"))
    namen = {k.attr for k in ast.walk(baum) if isinstance(k, ast.Attribute)}
    assert {"_git_grep_zaehlung", "_hook_werkstatt_zaehlung"} <= namen
    texte = {k.value for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str)}
    muster = {ml.C3_MUSTER, ml.C23_MUSTER, ml.C24_MUSTER, ml.C5_MUSTER, ml.SH_MUSTER}
    assert not (muster & texte), muster & texte


# #5809: faellt sonst erst in der Warteschlange auf; git grep ueber den Dateibestand, laeuft auch im Vortest.
@pytest.mark.bestand
def test_zaehler_stand_und_offen_entsprechen_dem_baum(capsys):
    """T7-40: am echten Baum (alle sechs Arten, Schluessel disjunkt) keine Abweichung; der Unterbefehl nennt die Zahl der
    Treffer in offen.txt. Gefangener Fehler: jede neue Kopplung (Produkt-Datei mit Werkstatt-Pfad) beim Landen.
    Testgrenze: nicht Haus-eigene Dateien, nicht die Art `file_wurzel_als_papier_ort` (nur im Mess-Job, mit `semgrep`)."""
    wurzel = Path(__file__).resolve().parents[1]
    code, text = _stand_lauf(wurzel, capsys)
    assert code == 0, text
    assert "Treffer in offen.txt: " in text


# --- Sammel-Nachbesserung (Audit 45755a55a9b6): cr-3 und cr-8 ------------------------------------------------------------
def test_schliessen_gegenprobe_liest_den_papier_ort_ohne_root_naht(tmp_path, monkeypatch):
    """cr-3: `worker_prueftermin.ROOT` ist `None`; `schliessen_gegenprobe.prueftermin_marker` nimmt den Ort aus
    `papier_wurzel()` (`KS_PAPIER_ROOT`). Gefangener Fehler: `None / Pfad` -> TypeError, nicht gefangen."""
    import json
    import worker_prueftermin as wp
    import schliessen_gegenprobe as gp
    papier = _papier_basis_naht(tmp_path, monkeypatch)
    monkeypatch.setattr(wp, "ROOT", None)
    zeit = papier / "docs/worker/zeitplan.json"
    zeit.parent.mkdir(parents=True)
    zeit.write_text(json.dumps({"chats": {"system": {"ticket": 1}, "newsfeed": {"ticket": 2}}, "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
                                "routinen": [{"routine": "prueftermin", "gruppe": "system", "cron": "30 8 * * 2",
                                              "seit": "2026-12-09", "aktiv": True, "lang": False,
                                              "befehl": "python worker_start.py prueftermin"}]}), encoding="utf-8")
    zeile = "Pr\u00fcftermin bei Routine prueftermin: docs/nix/BAUPLAN_X.md \u00b7 2026-12-30"
    rest, grund, frei = gp.prueftermin_marker(zeile, 571)
    assert frei is False and grund == "Plan-Pfad existiert nicht", (grund, rest)


def test_papier_ort_der_vier_skripte_haengt_nicht_am_aufrufverzeichnis(tmp_path, monkeypatch):
    """cr-8: ohne `KS_PAPIER_ROOT` ist der Ort aus einem Wegwerf-Verzeichnis ausserhalb des Repos derselbe wie aus der
    Repo-Wurzel. Gefangener Fehler: `papier_basis()` ohne `workspace_root` haengt am aktuellen Verzeichnis."""
    import importlib
    import worker_prueftermin as wp
    import zaehlweg_leitung as zl
    hm = importlib.import_module("scripts.harness_vergleich_messung")
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    monkeypatch.setattr(wp, "ROOT", None)
    import wurzeln
    from scripts import wurzeln as wurzeln_pkg
    for w in (wurzeln, wurzeln_pkg):
        monkeypatch.setattr(w, "ticket_papier_ordner", lambda *a, **k: None)  # nur die Kette `workspace_root` pruefen
    wurzel = Path(__file__).resolve().parents[1]
    fremd = tmp_path / "ausserhalb"
    fremd.mkdir()
    monkeypatch.chdir(wurzel)
    drin = (wp.papier_wurzel(), zl.basis(), hm.beleg_pfad())
    monkeypatch.chdir(fremd)
    assert (wp.papier_wurzel(), zl.basis(), hm.beleg_pfad()) == drin


def test_praxis_tor_ks_bau_nimmt_fuer_die_code_seite_nur_marken_art_code(tmp_path, monkeypatch, capsys):
    """T7-48 (Audit 45755a55a9b6, cr-5): neuere Papier-Marke (Commit in `kalter-stern`) neben einer Code-Marke: die Pruefung im
    Code-Klon nimmt den Commit der Code-Marke; nur eine Papier-Marke gibt die Code-Seite nicht frei.
    Gefangener Fehler: die neueste Marke beider Arten wird gegen den Code-Merge geprueft (Exit 128 / falscher Beleg)."""
    w = _FakeTor(tmp_path, monkeypatch)
    papier_marke = {"body": (_MARKE_TEXT % "GRUEN").replace("a" * 40, "c" * 40).replace("art=code", "art=papier"),
                    "createdAt": "2026-12-05T00:00:00Z"}
    w.praxis.append(papier_marke)
    assert _ende(w, "--hans-wort", "ja") == 0
    merge_base = [a for a, k in w.protokoll_git if a[:2] == ("merge-base", "--is-ancestor") and a[2] == "b" * 40]
    assert merge_base and all(a[3] == "a" * 40 for a in merge_base), merge_base
    w2 = _FakeTor(tmp_path / "zwei", monkeypatch) if (tmp_path / "zwei").mkdir() is None else None
    w2.praxis = [papier_marke]
    capsys.readouterr()
    # V7: #5826 E1, Hans 2026-12-29: fehlende Code-Marke meldet und schliesst.
    assert _ende(w2, "--hans-wort", "ja") == 0
    assert "Hinweis: Praxis-Lauf: keine Marke art=code" in capsys.readouterr().out
    assert w2.state == "CLOSED"


def test_ruhen_ohne_ordner_traegt_eine_hauptordner_registrierung_im_papier_repo_aus(tmp_path, monkeypatch, capsys):
    """T7-53 (Audit 45755a55a9b6, cr-6): `ruhen_ohne_ordner` mit einer Registrierung des Hauptordners (`repo is None`, Ordner fehlt):
    sie gehoert zur Papier-Seite und wird im Papier-Repo ausgetragen, nie als Code-Seite im Klon gesucht. Eine Registrierung an
    einem Pfad, der nicht der Papier-Ordner ist, bricht vor jeder Wirkung mit dem Pfad ab.
    Gefangener Fehler: die Registrierung wird als Code-Ordner im Klon gesucht und bleibt stehen (Zweig nicht loeschbar)."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    w.entry = w.code_entry = False
    _rm(w.target)
    _rm(w.code)
    _rgit(w.klon, "worktree", "remove", "--force", str(w.code))   # nur die Papier-Registrierung bleibt stehen
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.target, RZWEIG)])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "ruht" in out, out
    entfernt = [(Path(c), ot.norm(a[-1])) for _, a, c in w.git_cwd if a[:3] == ("worktree", "remove", "--force")]
    assert (w.haupt, ot.norm(w.target)) in entfernt and all(c != w.klon or p != ot.norm(w.target) for c, p in entfernt)
    assert not _rgit(w.haupt, "branch", "--list", RZWEIG)


def test_ruhen_ohne_ordner_bricht_bei_unerklaerlicher_hauptordner_registrierung_ohne_wirkung_ab(tmp_path, monkeypatch, capsys):
    """T7-53 (cr-6): Hauptordner-Eintrag an fremdem Pfad bei einem ks-bau-Ticket: Abbruch mit Pfad, kein Vermerk, kein Push."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    fremd = tmp_path / "irgendwo" / RNR
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(fremd, RZWEIG)])
    rc, out = ruhen_lauf(w, capsys)
    assert rc != 0 and str(fremd) in out and "nichts geändert" in out, out
    assert w.vermerke() == [] and w.effects == []


def test_halter_nach_fehler_reicht_die_ticket_nummer_an_worktrees(tmp_path, monkeypatch):
    """T7-46 (Audit 45755a55a9b6, cr-4): `halter_nach_fehler` fragt `worktrees()` mit `nr`; ohne sie brach ein Alt-Ticket bei
    unlesbarem Klon ab. Gefangener Fehler: `worktrees(naht)` ohne `nr` (Aufruf aus dem Raeum-Weg)."""
    aufrufe = []

    def spaeh(naht, zeit=None, lesend=False, nr=None, sammel=False):
        aufrufe.append(nr)
        return []
    monkeypatch.setattr(ot, "worktrees", spaeh)
    monkeypatch.setattr(ot, "halter_lesen", lambda naht, pfad: SimpleNamespace(fehler=[], nicht_lesbar=0, nicht_lesbar_eigen=0))
    monkeypatch.setattr(ot, "halter_text", lambda h: "")
    try:
        ot.halter_nach_fehler(SimpleNamespace(), "9191", tmp_path / "x", "Fehler")
    except Exception:
        pass
    assert aufrufe == ["9191"]


def test_auf_rechner_faehrt_die_weg_erkennung_nicht_am_lokalen_rechner(tmp_path, monkeypatch, capsys):
    """T7-44 (Audit 45755a55a9b6, cr-7): `auf <nr> --rechner` bei Schalter `alt` und ohne lokalen Ordner: die lokale Weg-Erkennung
    (Klon, Vermerk) laeuft nicht; die Ausfuehrung scheitert nicht an "Weg nicht bestimmbar". Gefangener Fehler: ein Fern-Ticket
    bricht lokal ab, weil Klon oder Vermerk des anderen Rechners hier fehlen."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    aufrufe = []

    def nie(*a, **k):
        aufrufe.append(a)
        raise ot.Abbruch("Weg von #2701 nicht bestimmbar (Test)")
    monkeypatch.setattr(ot, "weg_erkennen", nie)
    try:
        ot.main(["auf", "2701", "--rechner", "razer"], naht=w)
    except AssertionError:
        pass          # `FakeAuf` kennt nur den lokalen Start (terminal create statt agent launch); hier zaehlt nur das Davor
    assert aufrufe == []
    assert "Weg von #2701 nicht bestimmbar" not in capsys.readouterr().err


# --- (a) Messlauf ausruesten (T7-31 bis T7-38) ------------------------------------------------------------------------------
_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOW = _ROOT / ".github" / "workflows" / "ks-bau-a2-messung.yml"
_WACHE_ANFANG = '[ -x "${KS_PY:-}" ]'


def _workflow():
    import yaml
    # Der Mess-Workflow gehoert nur zum Haus ks-bau.
    if not _WORKFLOW.is_file() and not (_ROOT / "ks-bau-haus-eigen.txt").is_file():
        pytest.skip("bewusst: Mess-Workflow ist Haus-eigen und liegt nur in ks-bau (Plan W-KSBAU-6 B7.5)")
    return yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))


def _schritt(job, teil):
    treffer = [s for s in _workflow()["jobs"][job]["steps"] if teil in s.get("name", "")]
    assert len(treffer) == 1, (job, teil, [s.get("name") for s in _workflow()["jobs"][job]["steps"]])
    return treffer[0]


def test_a2_workflow_python_3_12_16_und_klon_am_probe_commit():
    """T7-31: beide Jobs `ubuntu-latest`, `actions/setup-python@v5` mit 3.12.16 vor dem ersten `venv`, beide Klone am
    Probe-Commit; die Pins bleiben. Gefangener Fehler: Mess-Job unter Python 3.14 und eine Probe, die `main` misst.
    Testgrenze: nicht, ob die Pins unter 3.12.16 installieren."""
    daten = _workflow()
    for job in ("mess", "koeder"):
        assert daten["jobs"][job]["runs-on"] == "ubuntu-latest", job
        schritte = daten["jobs"][job]["steps"]
        py = [i for i, s in enumerate(schritte) if s.get("uses") == "actions/setup-python@v5"]
        assert len(py) == 1 and str(schritte[py[0]]["with"]["python-version"]) == "3.12.16", job
        erstes_venv = next(i for i, s in enumerate(schritte) if "-m venv" in s.get("run", ""))
        assert py[0] < erstes_venv, job
        klon = [s for s in schritte if str(s.get("uses", "")).startswith("actions/checkout@")]
        assert len(klon) == 1 and klon[0]["with"]["ref"] == "${{ github.sha }}", job
        laeufe = " ".join(str(s) for s in schritte)          # `github.ref` steht im env-Block des Schritts (keine Shell-Einsetzung)
        assert "rev-parse HEAD" in laeufe and "github.ref" in laeufe, job
    pins = (_ROOT / "requirements-ci-hosted.txt").read_text(encoding="utf-8").splitlines()
    assert "onnxruntime==1.20.1" in pins and "psutil==7.2.2" in pins


def test_a2_wache_fehlendes_venv_endet_mit_exit_2():
    """T7-32: der Wachen-Satz der Mess-Job-Schritte (Auswertung, Nachweis, Zaehler-Stand) endet bei leerem `KS_PY` mit
    Exit 2 und `nicht messbar`, mit ausfuehrbarem Pfad mit Exit 0. Gefangener Fehler: Exit 127 statt Urteil."""
    bash = shutil.which("bash")
    assert bash, "bash fehlt"
    for teil in ("Auswertung", "Nachweis", "hler-Stand"):
        zeilen = _schritt("mess", teil)["run"].strip().splitlines()
        assert zeilen[0].startswith(_WACHE_ANFANG), (teil, zeilen[0])
        env = {k: v for k, v in os.environ.items() if k != "KS_PY"}
        leer = subprocess.run([bash, "-c", zeilen[0]], env=dict(env, KS_PY=""), capture_output=True, text=True, **verborgen_kwargs())
        assert leer.returncode == 2 and (leer.stdout + leer.stderr).startswith("nicht messbar"), (teil, leer)
        fehlt = subprocess.run([bash, "-c", zeilen[0]], env=env, capture_output=True, text=True, **verborgen_kwargs())
        assert fehlt.returncode == 2, teil
        gut = subprocess.run([bash, "-c", zeilen[0]], env=dict(env, KS_PY=Path(bash).as_posix()),
                             capture_output=True, text=True, **verborgen_kwargs())
        assert gut.returncode == 0, (teil, gut)


def _helferstart():
    import importlib.util
    spec = importlib.util.spec_from_file_location("helferstart_erinnerung_u3",
                                                  _ROOT / "scripts" / "hooks" / "helferstart_erinnerung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_agent_eingabe_besteht_die_helferstart_pruefung():
    """T7-33: die Eingabe des Eintrags mit Matcher `Agent` besteht `pruefe("claude", ...)` mit (None, None); die Eingabe
    wie vor U3 bekommt einen Hinweis. Gefangener Fehler: unvollstaendige Mess-Eingabe (Modell fehlt)."""
    aufrufe = [a for a in _a2().hook_aufrufe(_ROOT / ".claude" / "settings.json", klon=str(_ROOT))
               if a["ereignis"] == "PreToolUse" and "Agent" in (a["matcher"] or "").split("|")]
    assert aufrufe
    kern = _helferstart()
    for aufruf in aufrufe:
        assert kern.pruefe("claude", json.loads(aufruf["eingabe"])) == (None, None), aufruf["eingabe"]
    alt = json.loads(aufrufe[0]["eingabe"])
    alt["tool_input"] = {"description": "Messlauf", "prompt": "Beispiel", "subagent_type": "general-purpose"}
    # Hans 2026-12-29, m: fehlendes Modell meldet der Waechter, er weist nicht mehr ab.
    art, text = kern.pruefe("claude", alt)
    assert art == "hinweis" and "Parameter 'model' fehlt" in text


def test_absturz_bewertung_kennt_interner_fehler_und_einlass_ausnahme_nicht_das_warten():
    """T7-34: `interner Fehler` und `Einlass/Warten: <Name>Error: ...` sind Absturz; die Wartezeile ist keiner, ihre
    Wartezeit steht im Ergebnis. Gefangener Fehler: stilles Gruen durch einen gefangenen Importfehler, falsches Rot beim Warten."""
    a2 = _a2()
    p = "[helferstart_erinnerung] "
    assert a2.absturz_marke(p + "interner Fehler KeyError: 'x' - Durchlass")
    assert a2.absturz_marke(p + "Einlass/Warten: ModuleNotFoundError: No module named 'psutil' - Einlass-Pruefung beendet")
    assert a2.absturz_marke(p + "Einlass/Warten: [startkoordination] FEHLER | OSError: x - Einlass-Pruefung beendet")
    warten = (p + "Einlass/Warten: [startkoordination] wartet auf Einlass: Platz 1 (Rang 2), Grund grenze"
              " - Einlass-Pruefung beendet")
    assert a2.absturz_marke(warten) is None
    assert "wartet auf Einlass" in a2.einlass_warten(warten)
    assert a2.einlass_warten(p + "Abweisung (claude): x") is None
    assert a2.einlass_warten("") is None


def test_messlauf_wertet_warten_nicht_als_absturz_und_weist_die_wartezeit_aus(tmp_path):
    """T7-34 (Lauf): Wartezeile des Einlasses -> Exit 0 und `einlass_warten` im Ergebnis; `interner Fehler` und
    `Einlass/Warten: ...Error` -> Exit 2. Gefangener Fehler: jedes Warten gilt als `nicht gelaufen`."""
    a2 = _a2()
    settings = _ROOT / ".claude" / "settings.json"
    klon, koeder = str(tmp_path / "klon"), a2.koeder_pfad("abcd1234")
    ziel = next(p["name"] for p in a2.proben("koeder", klon, koeder=koeder, settings=settings) if p["name"].startswith("hook-02-"))
    p = "[helferstart_erinnerung] Einlass/Warten: "

    def lauf(text, datei):
        def runner(probe, env):
            if probe["art"] == "messlatte":
                Path(probe["ergebnis_datei"]).parent.mkdir(parents=True, exist_ok=True)
                Path(probe["ergebnis_datei"]).write_text(json.dumps({"exit_code": 0, "rote_arten": {}, "information": {},
                                                                    "nicht_messbar_gruende": {}}), encoding="utf-8")
                return 0
            return (probe["erwartet"], text) if probe["name"] == ziel else probe["erwartet"]
        code = a2.lauf("koeder", klon, koeder=koeder, settings=settings, semgrep_pruefer=lambda: None, runner=runner,
                       ergebnis=tmp_path / datei)
        return code, json.loads((tmp_path / datei).read_text(encoding="utf-8"))
    code, daten = lauf(p + "[startkoordination] wartet auf Einlass: Platz 1 (Rang 2), Grund grenze", "w.json")
    assert code == 0 and [z for z in daten["proben"] if z["name"] == ziel][0]["einlass_warten"].startswith("[startkoordination] wartet")
    assert lauf("[helferstart_erinnerung] interner Fehler KeyError: 'x' - Durchlass", "a.json")[0] == 2
    assert lauf(p + "ModuleNotFoundError: No module named 'psutil' - Einlass-Pruefung beendet", "b.json")[0] == 2


def test_umgebung_setzt_ks_start_dir_unter_erlaubtem_praefix():
    """T7-35: `KS_START_DIR` unter `<Beispiel>/lauf-tmp/...` (Mess-Job) bzw. unter dem Klon (Koeder-Job), nie unter dem
    Koeder-Pfad. Gefangener Fehler: Zustandsordner relativ im `cwd` (`C:\\ProgramData/ks_startkoordination`)."""
    a2 = _a2()
    mess = a2.umgebung("mess", "/w/klon", beispiel="/w/bsp")
    assert mess["KS_START_DIR"].startswith("/w/bsp/lauf-tmp/")
    koeder = a2.umgebung("koeder", "/w/klon", koeder="/ks-koeder-werkstatt-ab12")
    assert koeder["KS_START_DIR"].startswith("/w/klon/") and not koeder["KS_START_DIR"].startswith("/ks-koeder")
    assert mess["KS_SYSTEM_ORT"].startswith(a2.hook_ablage("mess", "/w/klon", "/w/bsp") + "/")
    assert koeder["KS_SYSTEM_ORT"].startswith(a2.hook_ablage("koeder", "/w/klon") + "/")


def _importe_eines_moduls(datei):
    """([Modul-Wurzelnamen auf Modul-Ebene], [Wurzelnamen in Funktionsruempfen]) einer Python-Datei."""
    import ast

    def wurzeln(knoten):
        if isinstance(knoten, ast.Import):
            return [a.name.split(".")[0] for a in knoten.names]
        if isinstance(knoten, ast.ImportFrom) and knoten.level == 0 and knoten.module:
            return [knoten.module.split(".")[0]]
        return []

    oben, innen = [], []

    def lauf(knoten, in_funktion):
        for kind in ast.iter_child_nodes(knoten):
            tief = in_funktion or isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef))
            (innen if in_funktion else oben).extend(wurzeln(kind))
            lauf(kind, tief)

    lauf(ast.parse(datei.read_text(encoding="utf-8")), False)
    return oben, innen


_EINLASS_KETTE = {"startkoordination", "lastsicht", "tor_metrik"}   # Module, die der Hook bei jedem Aufruf wirklich ausfuehrt


def _hook_importe(kern):
    """Importe der Hook-Kette ab `kern`: {(Modul-Wurzelname, importierendes Modul)}. Die Kette ist: der Kern mit seinen
    Imports auf Modul-Ebene UND in Funktionsruempfen (z. B. `startkoordination` im Einlass) und alles, was die so
    erreichten Module auf Modul-Ebene laden (transitiv). Plan T7-36 ("AST ueber alle Module der Hook-Kette einschliesslich
    der Imports in Funktionsruempfen"): bei den Modulen der Einlass-Kette (`_EINLASS_KETTE`) zaehlen auch ihre Funktions-Imports;
    bei allen anderen tieferen Modulen nicht (lazy/optional, z. B. `json5` in `cli_adapter`)."""
    suche = [_ROOT / "scripts" / "hooks", _ROOT / "scripts", _ROOT]
    namen, gesehen = set(), set()

    def datei_von(name):
        return next((o / (name + ".py") for o in suche if (o / (name + ".py")).is_file()), None)

    def besuche(name, tief):
        if name in gesehen:
            return
        gesehen.add(name)
        datei = datei_von(name)
        if datei is None:
            return
        oben, innen = _importe_eines_moduls(datei)
        # Sammel-Nachbesserung 5 (gc-9b9939b34f55-r0-s1-v0-5): Plan T7-36 verlangt die Funktions-Imports auch der Module der
        # Einlass-Kette (`_EINLASS_KETTE`, laufen im Hook bei jedem Aufruf); bei allen anderen tieferen Modulen bleibt es bei der
        # Modul-Ebene (deren Funktions-Imports sind lazy/optional, z. B. `json5` in `cli_adapter`, und laufen im Hook nicht).
        gelesen = oben + innen if (not tief or name in _EINLASS_KETTE) else oben
        namen.update((m, name) for m in gelesen)
        for m in gelesen:
            besuche(m, True)

    besuche(kern, False)
    return namen


def test_koeder_job_installiert_psutil_nach_pin_und_hook_kette_importiert_nur_erlaubtes():
    """T7-36: der Koeder-Job installiert nur `psutil` mit dem Pin aus `requirements-ci-hosted.txt` (gelesen, nicht
    abgetippt); jeder Import der Hook-Kette ist Standardbibliothek, ein Modul unter `scripts/` oder `psutil`.
    Gefangener Fehler: ein weiteres Drittpaket, das im Koeder-Job still als Durchlass enden wuerde.
    Testgrenze: nicht Importe ueber `importlib`, nicht Skripte ausserhalb der Kette."""
    text = "\n".join(s.get("run", "") for s in _workflow()["jobs"]["koeder"]["steps"])
    assert "requirements-ci-hosted.txt" in text and "'^psutil=='" in text and "psutil==7.2.2" not in text
    import re
    assert len(re.findall(r'pip"?\s+install', text)) == 2        # semgrep (fester Pin) und psutil (Pin aus der Datei)
    stdlib = set(sys.stdlib_module_names)
    eigene = {p.stem for p in (_ROOT / "scripts").glob("*.py")} | {p.name for p in (_ROOT / "scripts").iterdir() if p.is_dir()}
    eigene |= {p.stem for p in (_ROOT / "scripts" / "hooks").glob("*.py")} | {p.name for p in (_ROOT / "scripts" / "hooks").iterdir() if p.is_dir()}
    eigene |= {"scripts"} | {p.stem for p in _ROOT.glob("*.py")}        # Paket `scripts` und Module im Klon-Stamm (z. B. `bauplan_lookup`), sys.path-Eintrag der Module
    fremd = set()
    for kern in _a2().erwartete_kern_starts(_ROOT / ".claude" / "settings.json"):
        for modul, quelle in _hook_importe(Path(kern).stem):
            if modul not in stdlib and modul not in eigene and modul != "psutil":
                fremd.add((modul, quelle))
    assert not fremd, fremd


def test_hook_importe_sieht_funktions_imports_der_einlass_kette(monkeypatch):
    """T7-36 (Sammel-Nachbesserung 5, gc-9b9939b34f55-r0-s1-v0-5): `psutil` steht in `lastsicht` nur im Funktionsrumpf; die
    Pruefung der Hook-Kette muss ihn trotzdem finden. Gefangener Fehler: Funktions-Imports transitiver Module der Kette
    (`startkoordination`, `lastsicht`, `tor_metrik`) bleiben unsichtbar. Gegenprobe: ohne `_EINLASS_KETTE` fehlt das Paar."""
    assert ("psutil", "lastsicht") in _hook_importe("helferstart_erinnerung")
    monkeypatch.setattr(sys.modules[__name__], "_EINLASS_KETTE", set())
    assert ("psutil", "lastsicht") not in _hook_importe("helferstart_erinnerung")


def _kein_netz(*a, **k):
    raise OSError("kein Netz im Test")


def test_einlass_vorab_meldet_zu_hohe_last_und_fehlenden_messwert_als_nicht_messbar(monkeypatch):
    """T7-37: Fake-Messwerte bei 2 Kernen (Vorgriff 35): 20 % -> Exit 0 mit allen drei Zahlen, 50 % -> Exit 2, Messwert
    fehlt -> Exit 2; `SCHWELLE` und Kerne kommen aus dem Modul. Gefangener Fehler: ein Lauf, der im Einlass wartet, ohne
    dass es jemand sieht."""
    import startkoordination as sk
    monkeypatch.setattr(sk, "KERNE_GESAMT", 2)
    monkeypatch.setattr(sk, "VORGRIFF_JE_STELLE", sk.vorgriffe_je_stelle(2))
    vorab = _a2().einlass_vorab
    code, text = vorab(cpu_leser=lambda: 20.0, oeffner=_kein_netz)
    assert code == 0 and "20.0" in text and "35.0" in text and "80.0" in text and "Kerne 2" in text, text
    code, text = vorab(cpu_leser=lambda: 50.0, oeffner=_kein_netz)
    assert code == 2 and text.startswith("nicht messbar") and "50.0" in text, text
    code, text = vorab(cpu_leser=lambda: None, oeffner=_kein_netz)
    assert code == 2 and text.startswith("nicht messbar"), text
    monkeypatch.setattr(sk, "SCHWELLE", 100.0)
    assert vorab(cpu_leser=lambda: 50.0, oeffner=_kein_netz)[0] == 0
    monkeypatch.setattr(sk, "SCHWELLE", 40.0)
    code, text = vorab(cpu_leser=lambda: 20.0, oeffner=_kein_netz)
    assert code == 2 and "40.0" in text


def test_einlass_vorab_fehlendes_psutil_beim_import_ist_nicht_messbar_nicht_abbruch(monkeypatch):
    """T7-37 (Sammel-Nachbesserung 5, gc-9b9939b34f55-r0-s1-v0-7): scheitert schon `import lastsicht` (psutil fehlt im venv),
    endet `einlass_vorab` mit Exit 2 "nicht messbar" statt mit einer unbehandelten Ausnahme (Exit 1).
    Gefangener Fehler: Import vor dem `try`."""
    monkeypatch.setitem(sys.modules, "lastsicht", None)       # `import lastsicht` -> ModuleNotFoundError
    code, text = _a2().einlass_vorab(cpu_leser=lambda: 20.0, oeffner=_kein_netz)
    assert code == 2 and text.startswith("nicht messbar") and "ModuleNotFoundError" in text, (code, text)


def _art(status="treffer", dateien=3, treffer=5):
    return {"status": status, "dateien": dateien, "treffer": treffer}


def _messen_bericht(statisch=1, dynamisch=0, nicht_messbar=False, gruende=None):
    arten = {"werkstatt_literal": _art(),
             "semgrep_art": _art("nicht_messbar", 0, 0) if nicht_messbar else _art("leer", 0, 0)}
    if gruende is None:
        gruende = {"semgrep_art": "scan fehlgeschlagen"} if nicht_messbar else {}
    return {"verdict": "x", "exit_code": 1,
            "statisch": {"exit_code": statisch, "rote_arten": arten, "information": {"file_wurzel": _art("treffer", 1, 2)},
                         "nicht_messbar_gruende": gruende},
            "dynamisch": {"exit_code": dynamisch, "verdict": "gruen"}}


def test_messen_bewertung_zaehler_rot_ist_offene_grenze_nur_wenn_alle_arten_gemessen_sind(tmp_path):
    """T7-38: statisch 1 mit allen Arten gemessen und dynamisch 0 -> Exit 0 mit Zahlen je Art; statisch 1 mit einer Art
    `nicht_messbar` -> Exit 2; dynamisch 1 -> 1; statisch 2 oder 3 -> 2; Datei fehlt oder unlesbar -> 2.
    Gefangener Fehler: ein Zaehler-Rot, das einen semgrep-Fehler uebermalt, und ein stilles Gruen bei Abbruch."""
    bewerten = _a2().messen_bewerten
    code, text, zahlen = bewerten(_messen_bericht())
    assert code == 0 and zahlen["werkstatt_literal"]["treffer"] == 5, text
    assert "offene Grenze" in text and "werkstatt_literal" in text, text
    assert bewerten(_messen_bericht(statisch=0))[0] == 0
    assert bewerten(_messen_bericht(nicht_messbar=True))[0] == 2          # Mutante: jeder Exit 1 gilt als gemessen
    assert bewerten(_messen_bericht(gruende={"x": "Grund"}))[0] == 2
    assert bewerten(_messen_bericht(dynamisch=1))[0] == 1
    assert bewerten(_messen_bericht(statisch=2))[0] == 2
    assert bewerten(_messen_bericht(statisch=3))[0] == 2
    assert bewerten(tmp_path / "fehlt.json")[0] == 2
    kaputt = tmp_path / "kaputt.json"
    kaputt.write_text("{nicht json", encoding="utf-8")
    assert bewerten(kaputt)[0] == 2
    gut = tmp_path / "gut.json"
    gut.write_text(json.dumps(_messen_bericht()), encoding="utf-8")
    assert bewerten(gut)[0] == 0
    flach = _messen_bericht()["statisch"]                                  # Koeder-Job: `zaehler` liefert den statischen Bericht
    assert bewerten(flach, art="zaehler")[0] == 0
    assert bewerten(dict(flach, exit_code=2, nicht_messbar_gruende={"a": "b"}), art="zaehler")[0] == 2


# --- Sammel-Nachbesserung 2 (Gesamt-Audit 52a5711ea583): je Fund ein Testfall ---------------------------------------

def test_prueftermin_marker_meldet_unbrauchbaren_papier_ort_als_nicht_pruefbar(monkeypatch):
    """T7-57 (cr-1): ein unbrauchbares `KS_PAPIER_ROOT` (echter `wurzeln`-Vertrag) endet als Urteil "nicht lesbar", nie als Traceback.

    Gefangener Fehler: `WurzelFehler` (RuntimeError) lief an `except (OSError, ValueError, WorkerFehler)` vorbei."""
    import schliessen_gegenprobe as sg
    import worker_prueftermin as wp
    monkeypatch.setattr(wp, "ROOT", None)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(Path("relativ") / "ordner"))
    rest, grund, frei = sg.prueftermin_marker("Prüftermin bei Routine prueftermin: a.md · 2026-12-01", "1")
    assert frei is False and "nicht lesbar" in grund, grund


def test_vertretung_schalter_meldet_unbrauchbaren_papier_ort_lesbar(monkeypatch, capsys):
    """T7-57 (cr-6): `vertretung_schalter an` mit unbrauchbarem `KS_PAPIER_ROOT` endet mit Exit 2 und lesbarer Meldung.

    Gefangener Fehler: ungefangener `WurzelFehler` ausserhalb jedes `try` (Traceback)."""
    import vertretung_schalter as vs
    monkeypatch.setenv("KS_PAPIER_ROOT", str(Path("relativ") / "ordner"))
    assert vs.main(["an"], uac=lambda *a: False) == 2
    assert "nicht bestimmbar" in capsys.readouterr().err


def _seite_leeren(w, seite):
    """Die Seite ist leer: Ordner weg, Zweig lokal und auf origin weg (nichts Ungelandetes)."""
    if seite == "papier":
        _rgit(w.haupt, "worktree", "remove", str(w.target))
        w.entry = False
        _rgit(w.haupt, "branch", "-D", RZWEIG)
        _rgit(w.haupt, "push", "-q", "origin", "--delete", RZWEIG)
    else:
        _rgit(w.klon, "worktree", "remove", str(w.code))
        w.code_entry = False
        _rgit(w.klon, "branch", "-D", RZWEIG)
        _rgit(w.klon, "push", "-q", "origin", "--delete", RZWEIG)


@pytest.mark.parametrize("seite", ["papier", "code"])
def test_ruhen_ks_bau_leere_seite_ist_kein_teilzustand(tmp_path, monkeypatch, capsys, seite):
    """T7-50 (cr-2): fehlt eine Seite und hat sie weder lokal noch auf origin einen ungelandeten Zweig, wird nur die vorhandene Seite
    gesichert und geraeumt; fehlt der Code-Zweig, traegt der Vermerk `ks-bau:kein-zweig`.

    Gefangener Fehler: "Teilzustand nicht belegt" beim ersten `ruhen` mit nur einem vorhandenen Ordner."""
    handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    _seite_leeren(w, seite)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert not w.target.exists() and not w.code.exists()
    (text,) = w.vermerke()
    kopf = text.split("\n", 1)[0]
    if seite == "code":
        assert f"ks-bau:{ot.RUHE_KEIN_ZWEIG}" in kopf.split(), kopf
    else:
        assert f"ks-bau:{RZWEIG}@{w.code_kopf}" in kopf.split(), kopf


def test_papier_soll_nimmt_papier_root_nur_fuer_das_eigene_ticket(tmp_path, monkeypatch):
    """T7-53 (cr-3): `KS_PAPIER_ROOT` gilt nur, wenn dort der Papier-Ordner von `<nr>` steht (Zweig `ticket/<nr>-*`); fuer jede
    andere Nummer und bei fehlendem Ordner gilt der Standard-Ort.

    Gefangener Fehler: dieselbe Variable lieferte fuer JEDE Nummer denselben (fremden) Ordner."""
    haupt, _ = _echt_papier_repo(tmp_path, "ticket/111-x")
    ordner = tmp_path / "wt111"
    _rgit(haupt, "checkout", "-q", "main")
    _rgit(haupt, "worktree", "add", "-q", str(ordner), "ticket/111-x")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(ordner))
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
    n = ot.Naht()
    assert n.papier_soll("111") == ordner
    assert n.papier_soll("222") == tmp_path / "ablage" / ts.PAPIER_PROJEKT / "222"


def test_weg_erkennen_nutzt_den_papier_soll_ort(tmp_path, monkeypatch):
    """T7-53 (gc-s1-v0-3): `weg_erkennen()` reicht `naht.papier_soll(nr)` als Papier-Ordner an `weg_von()`, nicht `werkstueck_pfad`.

    Gefangener Fehler: Weg-Erkennung und `auf`/`ruhen` meinten verschiedene Papier-Ordner."""
    gesehen = []
    monkeypatch.setattr(ts, "weg_von", lambda nr, ordner, **kw: gesehen.append(kw["papier_ordner"]) or "alt")
    naht = SimpleNamespace(git=None, gh=None, grundkopie_pfad=lambda p: tmp_path / "g",
                           werkstueck_pfad=lambda p, nr: tmp_path / "falsch", papier_soll=lambda nr: tmp_path / "soll")
    assert ot.weg_erkennen(naht, "5") == "alt" and gesehen == [tmp_path / "soll"]


def _klon_defekt_naht(tmp_path, kommentare):
    klon = tmp_path / "klon"
    klon.mkdir(exist_ok=True)

    def git(*args, cwd=None, **kw):
        if cwd is not None and Path(cwd) == klon:
            raise ot.Abbruch("git %s: Exit 128 (Test: Klon unlesbar)" % args[0])
        return SimpleNamespace(stdout="", returncode=0)
    return SimpleNamespace(
        orca=lambda *a: {"truncated": False, "hostScope": {"omittedHostIds": []}, "worktrees": []},
        grundkopie_pfad=lambda projekt: klon, git=git, papier_soll=lambda nr: klon.parent / "papier" / nr,   # V7: siehe oben (cr-2)
        # V7-Begruendung (Sammel-Nachbesserung 9, gc-r0-s0-v0-1): der Alt-Vermerk ist nur mit LESBARER, nicht gesetzter Marke
        # `projekt:ks-bau` Alt-Beleg; der Fake liefert `labels: []` (nachweislich ohne Marke), sonst gilt fail-closed.
        gh=lambda *a: json.dumps({"labels": [], "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in kommentare]}))


def test_ohne_ordner_beenden_schuetzt_den_klon_und_reicht_lesend_durch(tmp_path, monkeypatch, capsys):
    """T7-53 (gc-s1-v0-1): unlesbarer Klon: Lese-Modus berichtet (Hinweis) und laeuft weiter, `worktrees()` bekommt `lesend`; Schreib-
    Modus bricht bei unbestimmbarem Weg ab, laeuft bei eindeutig altem Ticket weiter.

    Gefangener Fehler: ungeschuetzter `worktree list`/`branch --list` im Klon (Traceback/Abbruch) und fehlendes `lesend`."""
    aufrufe = []

    def spaeh(naht, zeit=None, lesend=False, nr=None, sammel=False):
        aufrufe.append((lesend, nr))
        raise ot.Abbruch("Test-Ende")
    monkeypatch.setattr(ot, "worktrees", spaeh)
    with pytest.raises(ot.Abbruch, match="Test-Ende"):
        ot.ohne_ordner_beenden(_klon_defekt_naht(tmp_path, []), "9190", None, True)
    assert aufrufe == [(True, "9190")] and "HINWEIS" in capsys.readouterr().err
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):
        ot.ohne_ordner_beenden(_klon_defekt_naht(tmp_path, []), "9190", "ja", False)
    alt = ["<!-- ks-ruht #9190 ticket/9190-x@%s -->\nRuhen" % ("a" * 40)]
    with pytest.raises(ot.Abbruch, match="Test-Ende"):
        ot.ohne_ordner_beenden(_klon_defekt_naht(tmp_path, alt), "9190", "ja", False)
    assert aufrufe[-1] == (False, "9190")


def test_ende_einzelticket_fragt_worktrees_mit_nr_und_lesend_nicht_als_sammellauf(monkeypatch, tmp_path):
    """T7-53 (gc-s1-v0-2): `ende --ticket <nr>` ruft `worktrees(nr=..., lesend=...)`, nie `sammel=True`.

    Gefangener Fehler: bei unlesbarem Klon galt ein ks-bau-Ticket als ordnerlos (Sammellauf nimmt die Klon-Ordner aus der Liste)."""
    aufrufe = []

    def spaeh(naht, zeit=None, lesend=False, nr=None, sammel=False):
        aufrufe.append(dict(lesend=lesend, nr=nr, sammel=sammel))
        raise ot.Abbruch("Test-Ende")
    monkeypatch.setattr(ot, "worktrees", spaeh)
    # V7 (#6466): ende fragt nach dem kalter-stern-Hauptordner; unter tmp_path gibt es keinen mit Git.
    naht = SimpleNamespace(rolle=lambda p: next(iter(ot.ROLLEN_DELEGATOR)), rolle_veraltet=lambda p: "",
                           grundkopie_pfad=lambda projekt: tmp_path / projekt / "_haupt")
    assert ot.main(["ende", "--ticket", "9601", "--pruefen"], naht=naht) != 0
    assert aufrufe == [dict(lesend=True, nr="9601", sammel=False)]


def test_ruhen_ordnerlos_eindeutig_altes_ticket_liest_den_klon_nicht(monkeypatch):
    """T7-55 (cr-3, zweiter Fund): ein Ticket mit Alt-Vermerk (ohne `ks-bau:`-Paar) geht auf den Alt-Weg, auch wenn die Weg-Erkennung
    am unlesbaren Klon scheitern wuerde.

    Gefangener Fehler: `weg_erkennen` las den Klon auch fuer eindeutig alte Tickets und brach ab."""
    def bricht(naht, nr, ordner=None):
        raise ot.Abbruch("Weg von #9199 nicht bestimmbar: Klon nicht lesbar")
    monkeypatch.setattr(ot, "weg_erkennen", bricht)
    alt = [{"body": "<!-- ks-ruht #9199 ticket/9199-x@%s -->\nRuhen" % ("a" * 40), "createdAt": "2026-12-16T10:00:00Z"}]
    # V7-Begruendung (Sammel-Nachbesserung 9, U6 F3): `labels: []` = Marke `projekt:ks-bau` nachweislich nicht gesetzt (Alt-Beleg);
    # `_skript_weg` prueft nur die Skript-Herkunft an `ot.ROOT` (`kalter-stern` im Stub), der Klon bleibt unberuehrt.
    naht = SimpleNamespace(gh=lambda *a: json.dumps({"labels": [], "comments": alt}), git=_stub_git,
                           papier_soll=lambda nr: Path("papier") / nr)   # V7: cr-2
    assert ot._ruhe_ks_bau_ordnerlos(naht, "9199") is False


def test_messen_bewertung_gruen_mit_nicht_messbarer_art_ist_nicht_messbar():
    """T7-38 (gc-s1-v0-3): statisch Exit 0, aber eine Art `nicht_messbar` oder Gruende gesetzt -> Exit 2.

    Gefangener Fehler: `statisch_exit == 0` gab sofort 0 zurueck, ohne die Arten zu pruefen."""
    bewerten = _a2().messen_bewerten
    assert bewerten(_messen_bericht(statisch=0, nicht_messbar=True))[0] == 2
    assert bewerten(_messen_bericht(statisch=0, gruende={"x": "Grund"}))[0] == 2
    assert bewerten(_messen_bericht(statisch=0))[0] == 0


def test_messlauf_loescht_altes_messlatte_ergebnis_und_wertet_nur_neues(tmp_path):
    """T7-38 (cr-5): ein `messlatte-ergebnis.json` aus einem frueheren Lauf wird vor dem Lauf geloescht; schreibt die Messlatte
    nichts, ist das Ergebnis nicht messbar (Exit 2), nie das alte Gruen.

    Gefangener Fehler: die Bewertung bevorzugte die Datei des frueheren Laufs."""
    a2 = _a2()
    settings = _ROOT / ".claude" / "settings.json"
    klon, koeder = str(tmp_path / "klon"), a2.koeder_pfad("abcd1234")
    alt = {"exit_code": 0, "rote_arten": {}, "information": {}, "nicht_messbar_gruende": {}}
    ergebnis_datei = Path(next(p for p in a2.proben("koeder", klon, koeder=koeder, settings=settings)
                               if p["art"] == "messlatte")["ergebnis_datei"])
    ergebnis_datei.parent.mkdir(parents=True, exist_ok=True)
    ergebnis_datei.write_text(json.dumps(alt), encoding="utf-8")

    def runner(probe, env):
        return 0                                                           # die Messlatte schreibt diesmal nichts
    code = a2.lauf("koeder", klon, koeder=koeder, settings=settings, semgrep_pruefer=lambda: None, runner=runner,
                   ergebnis=tmp_path / "e.json")
    assert code == 2 and not ergebnis_datei.exists()


def test_messlauf_misst_die_wartezeit_des_hook_aufrufs(tmp_path, monkeypatch):
    """T7-34 (Audit 9b9939b34f55, gc-s1-v0-1): hat der Einlass gewartet, steht die gemessene Wartezeit (monotone Uhr) im Ergebnis.

    Gefangener Fehler: die einzige Zeile mit Sekunden stammte aus dem gefilterten Wartegrund; ohne Zahl keine Wartezeit."""
    a2 = _a2()
    settings = _ROOT / ".claude" / "settings.json"
    klon, koeder = str(tmp_path / "klon"), a2.koeder_pfad("abcd1234")
    ziel = next(p["name"] for p in a2.proben("koeder", klon, koeder=koeder, settings=settings) if p["name"].startswith("hook-02-"))
    uhr = iter(range(0, 10000, 7))
    monkeypatch.setattr(a2.time, "monotonic", lambda: next(uhr))

    def runner(probe, env):
        if probe["art"] == "messlatte":
            Path(probe["ergebnis_datei"]).parent.mkdir(parents=True, exist_ok=True)
            Path(probe["ergebnis_datei"]).write_text(json.dumps({"exit_code": 0, "rote_arten": {}, "information": {},
                                                                "nicht_messbar_gruende": {}}), encoding="utf-8")
            return 0
        text = "[helferstart_erinnerung] Einlass/Warten: [startkoordination] wartet auf Einlass: Platz 1"
        return (probe["erwartet"], text) if probe["name"] == ziel else probe["erwartet"]
    code = a2.lauf("koeder", klon, koeder=koeder, settings=settings, semgrep_pruefer=lambda: None, runner=runner,
                   ergebnis=tmp_path / "w.json")
    daten = json.loads((tmp_path / "w.json").read_text(encoding="utf-8"))
    eintrag = [z for z in daten["proben"] if z["name"] == ziel][0]
    assert code == 0 and "Wartezeit des Hook-Aufrufs: 7.0 s" in eintrag["einlass_warten"], eintrag


# --- Sammel-Nachbesserung 3 (Schluss-Audit 36dd6fb250e6): je Fund ein Testfall ---------------------------------------

def test_praxis_tor_ks_bau_gemergter_papier_antrag_genuegt_nicht_bei_ungelandetem_papier_zweig(tmp_path, monkeypatch):
    """T7-48 (cr-4): ein gemergter Papier-Antrag belegt die Papier-Seite nicht, wenn ein Papier-Zweig `ticket/<nr>-*` noch einen
    Commit vor `origin/main` traegt; mit gelandeten Zweigen bleibt das Tor frei.

    Gefangener Fehler: `_papier_seite_pruefen` gab bei gemergtem Papier-Antrag sofort frei, ohne die Zweige zu lesen."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier_prs = [_pr(w.zweig)]
    # V7 (U6 F8, Festlegung 9): gemergter Papier-Antrag verlangt eine gruene `art=papier`-Marke nach dem Merge;
    # geprueft wird weiterhin, dass ein ungelandeter Papier-Zweig trotz gemergtem Antrag sperrt.
    w.praxis.append({"body": (_MARKE_TEXT % "GRUEN").replace("art=code", "art=papier"), "createdAt": "2026-12-04T00:00:00Z"})
    w.p_ancestor = 1
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is False and "Papier" in tor, tor
    w.p_ancestor = 0
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is True, tor


def test_ende_leer_fall_bindet_die_marke_an_den_papier_merge(tmp_path, monkeypatch):
    """T7-59 (cr-3): die gruene Marke muss neuer sein als der Merge des Papier-Antrags; eine Marke VOR dem Merge belegt den
    gemergten Stand nicht und laesst das Tor zu.

    Gefangener Fehler: `_leer_fall` pruefte nur, dass irgendein Papier-Antrag gemergt ist, nicht dass die Marke danach liegt."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = [dict(_pr(w.zweig), mergedAt="2026-12-06T00:00:00Z")]      # Marke steht auf 2026-12-04
    w.landung("Landestand: code=LEER papier=GELANDET")
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    # V7: #5826 E1, Hans 2026-12-29: alte Papier-Marke meldet statt zu sperren.
    assert frei is True and "Hinweis:" in tor and "Marke" in tor and "Papier" in tor, tor
    w.papier_prs = [dict(_pr(w.zweig), mergedAt="2026-12-03T00:00:00Z")]
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is True, tor


def test_ende_leer_fall_verlangt_gruene_papier_marke_eine_code_marke_zaehlt_nicht(tmp_path, monkeypatch):
    """T7-59 (Sammel-Nachbesserung 5, gc-52a5711ea583-r0-s1-v0-4): im LEER-Fall belegt nur eine gruene Marke `art=papier` den
    Papier-Stand; eine (neuere) gruene `art=code`-Marke allein laesst das Tor zu, die juengere rote Papier-Marke ebenso.

    Gefangener Fehler: `max(marken)` ohne Filter, eine Code-Marke gab das LEER-Tor frei."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.praxis = [dict(p, body=p["body"].replace("art=papier", "art=code")) for p in w.praxis]    # nur eine Code-Marke da
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    # V7: #5826 E1, Hans 2026-12-29: fehlende Papier-Marke meldet statt zu sperren.
    assert frei is True and "Hinweis:" in tor and "art=papier" in tor, tor
    w.praxis = [dict(p, body=p["body"].replace("art=code", "art=papier")) for p in w.praxis]    # gruene Papier-Marke
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is True, tor


def test_ohne_ordner_beenden_offenes_alt_ticket_liest_den_defekten_klon_nicht_fuer_den_weg(tmp_path, monkeypatch):
    """T7-53 (cr-2): offenes Ticket, Klon unlesbar, Alt-Vermerk ohne `ks-bau:`-Paar: der Weg ist `alt`, `weg_erkennen` (liest den
    Klon) wird nicht mehr gefragt, das Tor laeuft ohne Code-Seite.

    Gefangener Fehler: `weg_erkennen` lief trotz `_weg_schon_alt` und meldete den Weg als nicht bestimmbar."""
    alt = ["<!-- ks-ruht #9190 ticket/9190-x@%s -->\nRuhen" % ("a" * 40)]
    naht = _klon_defekt_naht(tmp_path, alt)
    komm = naht.gh
    naht.gh = lambda *a: json.dumps({"state": "OPEN"}) if "state" in a else komm(*a)
    naht.werkstuecke = lambda nr: []
    naht.stellung = lambda nr: ("aus", "x")
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [])
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)

    def bricht(*a, **k):
        raise ot.Abbruch("Weg von #9190 nicht bestimmbar: Klon nicht lesbar")
    monkeypatch.setattr(ot, "weg_erkennen", bricht)
    gefragt = []
    # V7 W13-D4: derselbe Tor-Aufruf mit benanntem Drei-Wege-Ergebnis.
    monkeypatch.setattr(ot, "praxis_lage", lambda *a, **k: gefragt.append(k) or ot.PraxisLage(True, "frei"))
    ot.ohne_ordner_beenden(naht, "9190", None, True)
    assert gefragt == [dict(lesend=True, ohne_ordner=True, code=None)]


# --- Sammel-Nachbesserung 4 (Schluss-Audit 01f3bd3a7511): je Fund ein Testfall ---------------------------------------

def _leer_papier_zweig_lokal_ungelandet(w):
    w.p_ancestor = 1                                   # lokaler Papier-Zweig traegt einen Commit vor origin/main


def _leer_papier_zweig_nur_origin_ungelandet(w):
    w.p_branch = False                                 # lokal geraeumt, nur auf origin; `ls-remote` liefert ihn, merge-base: ungelandet
    w.p_ancestor = 1
    w.remote_ticket_zweige = [w.zweig]


@pytest.mark.parametrize("fall", [_leer_papier_zweig_lokal_ungelandet, _leer_papier_zweig_nur_origin_ungelandet],
                         ids=["papier-zweig-lokal", "papier-zweig-nur-origin"])
def test_ende_leer_fall_prueft_auch_die_papier_zweige_lokal_und_auf_origin(tmp_path, monkeypatch, fall):
    """T7-59 (gc-s0-v0-1 / gc-s1-v0-1 / cr-2): im LEER-Fall bleibt das Tor zu, solange ein Papier-Zweig `ticket/<nr>-*` (lokal oder
    nur auf origin) einen ungelandeten Commit traegt, auch wenn der Papier-Antrag gemergt ist.

    Gefangener Fehler: `praxis_freigabe()` gab `_leer_fall()` vor `_papier_seite_pruefen()` zurueck; die Papier-Zweige wurden nie gelesen."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    fall(w)
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is False and "Papier" in tor, tor
    assert w.effects == []


def test_ende_leer_fall_mit_gelandeten_papier_zweigen_bleibt_frei(tmp_path, monkeypatch):
    """T7-58 (Absicherung zu gc-s0-v0-1): sind die Papier-Zweige gelandet, gibt der LEER-Fall weiter frei (kein Zuviel-Sperren)."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.remote_ticket_zweige = [w.zweig]
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is True, tor


@pytest.mark.parametrize("zeit", ["kaputt", None, 12345, "2026-12-03T00:00:00"],
                         ids=["text", "none", "zahl", "ohne-z"])
def test_ende_leer_fall_unlesbare_merge_zeit_haelt_das_tor_zu(tmp_path, monkeypatch, zeit):
    """T7-59 (gc-s0-v0-3 / gc-s1-v0-3): ein passender Papier-Antrag mit unlesbarem `mergedAt` schliesst das Tor mit
    "Merge-Zeit nicht lesbar", auch wenn daneben ein lesbarer Antrag steht.

    Gefangener Fehler: `max(... if isinstance(mergedAt, str) and endswith("Z"))` filterte den unlesbaren Antrag still heraus."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs, w.papier_prs = [], [_pr(w.zweig), dict(_pr(w.zweig), mergedAt=zeit)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    frei, tor = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei is False and "Merge-Zeit nicht lesbar" in tor, tor


def test_ohne_ordner_beenden_ks_bau_prueft_origin_papier_zweige_vor_dem_schliessen(tmp_path, monkeypatch):
    """T7-59 (gc-s0-v0-1, `ohne_ordner_beenden`): beim Schliessen eines ordnerlosen `ks-bau`-Tickets darf kein Papier-Zweig, der nur
    auf origin steht, einen ungelandeten Commit tragen; nichts wird geschlossen.

    Gefangener Fehler: die Zweig-Pruefung vor dem Schliessen las nur lokale Papier-Zweige."""
    class _W(_FakeEnde):
        fern_rc = 1

        def git(self, *args, **kw):
            if args[0] == "merge-base" and "d" * 40 in args:
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="", returncode=self.fern_rc)
            return super().git(*args, **kw)
    w = _W(tmp_path, monkeypatch)
    w.state = "OPEN"
    w.papier.rmdir()
    w.p_reg = w.p_branch = False
    w.klon_wt = False
    w.entry = False
    w.branch = False
    w.remote_ticket_zweige = ["ticket/2118-x"]
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "ks-bau")
    # V7 W13-D4: nur die Tor-Naht folgt dem benannten Ergebnis, Zweig-Pruefung bleibt echt.
    monkeypatch.setattr(ot, "praxis_lage", lambda *a, **k: ot.PraxisLage(True, "frei"))
    with pytest.raises(ot.Abbruch, match="origin"):
        ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert not any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    w.fern_rc = 0
    ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)


def _bericht_mit_semgrep(sg):
    b = _messen_bericht()
    b["statisch"]["rote_arten"]["file_wurzel_als_papier_ort"] = sg
    return b


def test_messen_bewertung_semgrep_art_hat_stand_null_jeder_treffer_ist_rot_mit_art_und_datei():
    """T7-38 (cr-3): die semgrep-Art `file_wurzel_als_papier_ort` ist nicht Teil der Zaehler-Stand-Liste (Stand 0); ein Treffer ist
    Exit 1 mit Art und Datei, kein Teil der offenen Grenze; ohne Treffer bleibt die offene Grenze (Exit 0); fehlt semgrep
    (`nicht_messbar`), bleibt es Exit 2.

    Gefangener Fehler: ein neuer Treffer dieser Art ging im Mess-Job als "offene Grenze" gruen durch."""
    bewerten = _a2().messen_bewerten
    treffer = {"status": "treffer", "dateien": 1, "treffer": 2, "je_datei": {"scripts/neu.py": 2}}
    code, text, _ = bewerten(_bericht_mit_semgrep(treffer))
    assert code == 1 and "file_wurzel_als_papier_ort" in text and "scripts/neu.py" in text, text
    assert bewerten(_bericht_mit_semgrep(_art("leer", 0, 0)))[0] == 0
    assert bewerten(_bericht_mit_semgrep(_art("nicht_messbar", 0, 0)))[0] == 2
    flach = _bericht_mit_semgrep(treffer)["statisch"]                      # Koeder-Job: `zaehler` liefert den statischen Bericht
    assert bewerten(flach, art="zaehler")[0] == 1


def test_messlatte_zaehle_nennt_die_dateien_der_semgrep_art(tmp_path):
    """T7-38 (cr-3): `zaehle()` traegt je Datei der semgrep-Art in `je_datei`, damit der Mess-Job die Datei nennen kann."""
    from test_ks_bau_lauf_messung import git_repo, ZAehler_ATTRAPPE
    import ks_bau_lauf_messung as m
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    erg = [{"path": "scripts/x.py", "check_id": "probe", "start": {"line": 2}}]
    art = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=lambda p, w: erg)["rote_arten"]["file_wurzel_als_papier_ort"]
    assert art["je_datei"] == {"scripts/x.py": 1} and art["treffer"] == 1



# --- Sammel-Nachbesserung 6 (Schluss-Audit Runde 3 8b01313dc80c): je Fund ein Testfall ---------------------------------

class _FernZweige(_FakeEnde):
    """`ls-remote` und `merge-base` je Ordner: Papier-Grundkopie und ks-bau-Klon haben eigene Zweige auf origin."""
    fern = None                                        # {Ordner: [(Zweig, sha)]}
    ungelandet = ()                                    # shas, die nicht in origin/main stehen

    def git(self, *args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        if args[:2] == ("ls-remote", "--heads"):
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="".join("%s\trefs/heads/%s\n" % (sha, n) for n, sha in self.fern.get(cwd, [])), returncode=0)
        if args[0] == "merge-base" and args[2] in self.ungelandet:
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="", returncode=1)
        if args[0] == "merge-base" and args[2] in ("d" * 40, "e" * 40):
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="", returncode=0)
        return super().git(*args, **kw)


def _ordnerlos_offen(tmp_path, monkeypatch):
    w = _FernZweige(tmp_path, monkeypatch)
    w.state = "OPEN"
    w.papier.rmdir()
    w.p_reg = w.p_branch = False
    w.klon_wt = False
    w.entry = False
    w.branch = False
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "ks-bau")
    # V7 W13-D4: nur Rueckgabeform der vorhandenen Tor-Attrappe angepasst.
    monkeypatch.setattr(ot, "praxis_lage", lambda *a, **k: ot.PraxisLage(True, "frei"))
    return w


def test_ohne_ordner_beenden_liest_die_papier_zweige_auf_origin_in_der_papier_grundkopie(tmp_path, monkeypatch):
    """T7-59 (cr-2): `fetch`, `ls-remote` und `merge-base` der Papier-Zweige auf origin laufen mit `cwd` = Papier-Grundkopie.

    Gefangener Fehler: die Aufrufe liefen ohne `cwd` (Skript-Ordner statt Papier-Grundkopie) und lasen das falsche Repo."""
    w = _ordnerlos_offen(tmp_path, monkeypatch)
    w.fern = {w.papier_haupt: [("ticket/2118-x", "e" * 40)]}
    ot.ohne_ordner_beenden(w, "2118", "ja", False)
    papier = [(a, k) for a, k in w.protokoll_git if a[0] == "ls-remote" or (a[0] == "merge-base" and "e" * 40 in a)]
    assert any(a[0] == "ls-remote" for a, _ in papier) and any(a[0] == "merge-base" for a, _ in papier)
    assert all(Path(k.get("cwd", ot.ROOT)) in (w.papier_haupt, w.klon) for a, k in papier), papier
    assert all(Path(k["cwd"]) == w.papier_haupt for a, k in papier if a[0] == "merge-base" and "e" * 40 in a)


def test_ohne_ordner_beenden_ks_bau_prueft_origin_zweige_des_klons_vor_dem_schliessen(tmp_path, monkeypatch):
    """T7-59 (cr-3): ein Code-Zweig `ticket/<nr>-*`, der nur auf origin des ks-bau-Klons steht und einen Commit vor origin/main
    traegt, haelt `ende` zu (wie bei der Papier-Seite); gelandet laeuft es durch; unlesbare Antwort haelt zu.

    Gefangener Fehler: fuer ein ordnerloses ks-bau-Ticket wurden Code-Zweige nur lokal im Klon geprueft."""
    w = _ordnerlos_offen(tmp_path, monkeypatch)
    w.fern = {w.klon: [("ticket/2118-x", "d" * 40)]}
    w.ungelandet = ("d" * 40,)
    with pytest.raises(ot.Abbruch, match="origin"):
        ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert not any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    w.ungelandet = ()
    ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    w.state = "OPEN"                                   # der Lauf davor hat das Ticket im Fake geschlossen
    w.fern = {w.klon: [("ticket/2118-x", "kaputt")]}
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):
        ot.ohne_ordner_beenden(w, "2118", "ja", False)


def test_papier_soll_gesetzt_aber_nicht_angelegt_faellt_laut_auf_den_standard_ort(tmp_path, monkeypatch, capsys):
    """T7-53 (cr-4): `KS_PAPIER_ROOT` gesetzt, Ordner noch nicht angelegt: Standard-Ort MIT Hinweiszeile auf stderr (nie still);
    ohne Variable keine Zeile.

    Gefangener Fehler: stiller Rueckfall auf `<Ablage>/kalter-stern/<nr>` im Widerspruch zum Docstring."""
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path / "noch-nicht"))
    ziel = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "333"
    assert ot.Naht().papier_soll("333") == ziel
    fehler = capsys.readouterr().err
    assert "KS_PAPIER_ROOT" in fehler and "Standard-Ort" in fehler and str(ziel) in fehler, fehler
    monkeypatch.delenv("KS_PAPIER_ROOT")
    assert ot.Naht().papier_soll("333") == ziel
    assert capsys.readouterr().err == ""


# --- Sammel-Nachbesserung 7 (Schluss-Audit Runde 4 f093446f0203): je Fund ein Testfall ------------------------------------

def _seite_landung(zeit, seite):
    return {"body": "LANDE-TELEMETRIE Ticket #2118: test. Werte: x.\nSeite %s\nLandestand: code=GELANDET papier=GELANDET" % seite,
            "createdAt": zeit}


def _papier_marke(zeit):
    return {"body": (_MARKE_TEXT % "GRUEN").replace("a" * 40, "c" * 40).replace("art=code", "art=papier"), "createdAt": zeit}


def test_praxis_tor_ks_bau_prueft_jede_marke_nur_gegen_die_landung_ihrer_eigenen_seite(tmp_path, monkeypatch, capsys):
    """T7-47/T7-48 (gc-r0-s1-v0-2, Beispiel 6): `landen` schreibt Code-Landung (T1), Code-Marke (T2), Papier-Landung (T3), Papier-Marke
    (T4). Reihenfolge T1-T4 regulaer: Tor frei; eine Code-Marke, die aelter ist als eine SPAETERE Code-Landung: Tor zu.

    Gefangener Fehler: die Code-Marke (T2) wurde gegen die letzte Landung ueber beide Seiten (T3) geprueft und war damit immer
    "aelter als letzte Landung"; das Tor oeffnete im Normalfall nie."""
    w = _FakeTor(tmp_path / "frei", monkeypatch)
    w.praxis = [_seite_landung("2026-12-03T00:00:00Z", "code"),
                {"body": _MARKE_TEXT % "GRUEN", "createdAt": "2026-12-04T00:00:00Z"},
                _seite_landung("2026-12-04T01:00:00Z", "papier"),
                _papier_marke("2026-12-04T02:00:00Z")]
    assert _ende(w, "--pruefen") == 0
    assert "Praxis-Lauf: gruen " + "a" * 12 + ", Merge " + "b" * 12 + " enthalten" in capsys.readouterr().out
    w2 = _FakeTor(tmp_path / "zu", monkeypatch)
    w2.praxis = w.praxis + [_seite_landung("2026-12-04T03:00:00Z", "code")]
    # V7: #5826 E1, Hans 2026-12-29: alte Code-Marke meldet und schliesst.
    assert _ende(w2, "--hans-wort", "ja") == 0
    assert "Hinweis:" in capsys.readouterr().out and w2.state == "CLOSED"
    assert "aelter als letzte Landung" in next(e[-1] for e in w2.effects if e[:3] == ("gh", "issue", "close"))


def test_papier_vorhanden_folgt_der_entscheidung_von_papier_soll_bei_fremdem_papier_root(tmp_path, monkeypatch, capsys):
    """T7-53 (gc-r0-s1-v0-1): vorhandener Standard-Ordner, `KS_PAPIER_ROOT` gesetzt aber fremd, Code-Ordner vorhanden: `papier_soll()`
    waehlt den Standard-Ort; `papier_vorhanden()` liefert denselben Ort statt am Vertrag `papier_ordner_von()` abzubrechen.

    Gefangener Fehler: `papier_vorhanden()` rief den Vertrag mit unveraendertem `KS_PAPIER_ROOT` und brach hart ab."""
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
    standard = tmp_path / "ablage" / ts.PAPIER_PROJEKT / "2118"
    standard.mkdir(parents=True)
    code = tmp_path / "code"
    code.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path / "fremd"))

    def vertrag(ordner):
        if os.environ.get("KS_PAPIER_ROOT"):
            raise SystemExit("ABBRUCH: KS_PAPIER_ROOT/papier_root: Papier-Ordner fremd")
        return standard
    monkeypatch.setattr(ts, "papier_ordner_von", vertrag)
    n = ot.Naht()
    assert n.papier_soll("2118") == standard
    assert n.papier_vorhanden("2118", code) == standard
    assert "Standard-Ort" in capsys.readouterr().err


def test_weg_schon_alt_zaehlt_den_papier_ordner_eines_ks_bau_tickets_nicht_als_alt_beleg(tmp_path, monkeypatch):
    """T7-53 (cr-2): ein Worktree der Nummer zaehlt nur als Alt-Beleg, wenn er nicht der Papier-Ordner (`papier_soll()`, z. B. ein
    nachweislich zugehoeriges `KS_PAPIER_ROOT` ausserhalb von `papier_pfad(nr)`) ist; ein eigener Alt-Ordner bleibt Beleg.

    Gefangener Fehler: jeder Worktree der Nummer galt als Alt, der Papier-Ordner an `KS_PAPIER_ROOT` machte den Weg 'alt'."""
    monkeypatch.setattr(ot, "_verworfen_kommentare", lambda naht, nr: [])
    papier = tmp_path / "root" / "2118"
    papier.mkdir(parents=True)
    alt = tmp_path / "haupt" / "2118"
    alt.mkdir(parents=True)
    # V7-Begruendung (Sammel-Nachbesserung 8, gc-r0-s1-v0-1): der Alt-Beleg aus einem Ordner verlangt jetzt die LESBARE Marke
    # `projekt:ks-bau` (nicht gesetzt); der Fake `gh` liefert sie, sonst gilt fail-closed "kein Alt-Beleg".
    naht = SimpleNamespace(papier_soll=lambda nr: papier, gh=lambda *a: json.dumps({"labels": [], "comments": []}))
    assert ot._weg_schon_alt(naht, "2118", [SimpleNamespace(nr="2118", pfad=papier)]) is False
    # Sammel-Nachbesserung 14 (gc-bf134d1961cf-r0-s0-v0-1): vorhandener Papier-Ordner plus Alt-Ordner ist gemischte Lage ⇒ kein Alt-Beleg.
    assert ot._weg_schon_alt(naht, "2118", [SimpleNamespace(nr="2118", pfad=alt)]) is False
    # V7-Begruendung (Sammel-Nachbesserung 14): der vorhandene Papier-Ordner selbst ist Beleg fuer `ks-bau`, nie fuer `alt`;
    # der Alt-Ordner zaehlt erst als Alt-Beleg, wenn der Papier-Ordner fehlt.
    papier.rmdir()
    assert ot._weg_schon_alt(naht, "2118", [SimpleNamespace(nr="2118", pfad=alt)]) is True

    # Sammel-Nachbesserung 13 (gc-r0-s0-v0-2): unlesbarer Papier-Ort ⇒ kein Alt-Beleg (fail-closed), auch fuer einen Alt-Ordner.
    def unlesbar(nr):
        raise ot.Abbruch("Test: Papier-Ort unlesbar")
    kaputt = SimpleNamespace(papier_soll=unlesbar, gh=lambda *a: json.dumps({"labels": [], "comments": []}))
    assert ot._weg_schon_alt(kaputt, "2118", [SimpleNamespace(nr="2118", pfad=alt)]) is False


def test_weg_schon_alt_und_worktrees_brechen_bei_ks_bau_papier_an_eigenem_ort_und_unlesbarem_klon_ab(tmp_path, monkeypatch):
    """T7-53 (Sammel-Nachbesserung 8, gc-r0-s1-v0-1): ein `ks-bau`-Papier-Ordner an eigenem Ort (frueher `KS_PAPIER_ROOT`, Variable
    jetzt nicht gesetzt, `papier_soll()` nennt den Standard-Ort) ist kein Alt-Beleg: Marke `projekt:ks-bau` gesetzt oder Marken
    unlesbar => `worktrees()` bricht bei unlesbarem Klon ab; ist das Ticket nachweislich ohne Marke, bleibt der Alt-Beleg.

    Gefangener Fehler: Pfadvergleich allein machte den Ordner zum Alt-Beleg und unterdrueckte den Abbruch."""
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    klon = tmp_path / "klon"
    (klon / ".git").mkdir(parents=True)
    eigen = tmp_path / "eigener-ort" / "9300"
    eigen.mkdir(parents=True)
    liste = f"worktree {eigen}\0HEAD {'a' * 40}\0branch refs/heads/ticket/9300-x\0\0"

    def git(*args, cwd=None, **kw):
        if cwd is not None and Path(cwd) == klon:
            raise ot.Abbruch("git worktree list: Exit 128 (Test: Klon unlesbar)")
        return SimpleNamespace(stdout=liste, returncode=0)

    def naht(gh):
        return SimpleNamespace(git=git, gh=gh, grundkopie_pfad=lambda projekt: klon, papier_soll=lambda nr: tmp_path / "standard" / nr)
    marke = lambda *a: json.dumps({"labels": [{"name": "projekt:ks-bau"}], "comments": []})   # noqa: E731
    unlesbar = lambda *a: "kein json"                                                        # noqa: E731
    ohne = lambda *a: json.dumps({"labels": [], "comments": []})                             # noqa: E731
    for gh in (marke, unlesbar):
        with pytest.raises(ot.Abbruch, match="nicht lesbar"):
            ot.worktrees(naht(gh), nr="9300")
    assert [z.nr for z in ot.worktrees(naht(ohne), nr="9300")] == ["9300"]   # nachweislich ohne ks-bau-Marke: Alt-Beleg, kein Abbruch
    # Sammel-Nachbesserung 14 (gc-bf134d1961cf-r0-s0-v0-1): ein vorhandener Papier-Ordner am Standard-Ort ist Beleg fuer `ks-bau`;
    # auch ohne Marke bricht der echte schreibende Aufruf bei unlesbarem Klon ab.
    (tmp_path / "standard" / "9300").mkdir(parents=True)
    with pytest.raises(ot.Abbruch, match="nicht lesbar"):
        ot.worktrees(naht(ohne), nr="9300")


def test_weg_schon_alt_gilt_bei_alt_vermerk_und_gesetzter_oder_unlesbarer_marke_nicht_als_alt_beleg(tmp_path, monkeypatch):
    """T7-53 (Sammel-Nachbesserung 9, gc-r0-s0-v0-1): ein Alt-Ruhe-Vermerk (ohne `ks-bau:`-Paar) ist nur Alt-Beleg, wenn die Marke
    `projekt:ks-bau` nachweislich fehlt; gesetzt oder unlesbar => Abbruch bei unlesbarem Klon vor jeder Wirkung.

    Gefangener Fehler: `return bool(marken)` machte den Alt-Vermerk trotz gesetzter Marke zum Alt-Beleg (gemischte Lage)."""
    alt = [{"body": "<!-- ks-ruht #9310 ticket/9310-x@" + "a" * 40 + " -->\nRuhen"}]
    monkeypatch.setattr(ot, "_verworfen_kommentare", lambda naht, nr: alt)
    naht = lambda gh: SimpleNamespace(papier_soll=lambda nr: tmp_path / nr, gh=gh)    # noqa: E731
    marke = lambda *a: json.dumps({"labels": [{"name": "projekt:ks-bau"}], "comments": []})   # noqa: E731
    unlesbar = lambda *a: "kein json"                                                        # noqa: E731
    ohne = lambda *a: json.dumps({"labels": [], "comments": []})                             # noqa: E731
    assert ot._weg_schon_alt(naht(marke), "9310", []) is False
    assert ot._weg_schon_alt(naht(unlesbar), "9310", []) is False
    assert ot._weg_schon_alt(naht(ohne), "9310", []) is True
    # Sammel-Nachbesserung 13 (gc-r0-s0-v0-2): Alt-Vermerk plus Papier-Ordner der Nummer in `ziele` ist gemischte Lage ⇒ kein Alt-Beleg.
    assert ot._weg_schon_alt(naht(ohne), "9310", [SimpleNamespace(nr="9310", pfad=tmp_path / "9310")]) is False
    # Sammel-Nachbesserung 14 (gc-bf134d1961cf-r0-s0-v0-1): ein vorhandener Papier-Ordner ist Beleg fuer `ks-bau`, nie fuer `alt` —
    # auch mit leerem `ziele` und nachweislich fehlender Marke.
    (tmp_path / "9310").mkdir()
    assert ot._weg_schon_alt(naht(ohne), "9310", []) is False


def test_zaehlweg_leitung_loest_die_vorgabe_erst_nach_parse_args_und_meldet_wurzelfehler_lesbar(monkeypatch, capsys):
    """T7-53 (cr-3): `--help` und ausdruecklich uebergebene Pfade brauchen keine Wurzel-Aufloesung; fehlt ein Pfad und ist die
    Wurzel nicht bestimmbar, endet es als lesbare Meldung mit Exit 2 statt als Traceback.

    Gefangener Fehler: `main()` rief `basis()` vor `parse_args`, ein `WurzelFehler` brach auch `--help` mit Traceback ab."""
    import zaehlweg_leitung as zl
    import wurzeln

    def kaputt():
        raise wurzeln.WurzelFehler("keine Wurzel")
    monkeypatch.setattr(zl, "basis", kaputt)
    monkeypatch.setattr(sys, "argv", ["zaehlweg_leitung.py", "--help"])
    with pytest.raises(SystemExit) as ende:
        zl.main()
    assert ende.value.code == 0
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["zaehlweg_leitung.py"])
    with pytest.raises(SystemExit) as ende:
        zl.main()
    assert ende.value.code == 2 and "Mess-Ordner nicht bestimmbar" in capsys.readouterr().err
