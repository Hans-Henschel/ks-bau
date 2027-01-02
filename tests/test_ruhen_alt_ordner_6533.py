"""#6533: `ruhen` aus ks-bau stellt auch Tickets mit Ordner aus kalter-stern ruhend.

Welt aus tests/test_ende_alt_ordner_6466.py: echtes Git in Wegwerf-Repos; ersetzt sind Orca, gh und die
Herkunfts-Adresse. Testgrenze: faengt nicht echtes Orca, zweiten Rechner und die Anlage des Code-Ordners ueber Orca.
V5: ohne -n laut Auftrag. H6: 30 s Deckel je Git-Kind (Helfer `git` der 6466-Datei).
"""
import json
import shutil
from types import SimpleNamespace

import pytest
import test_ende_alt_ordner_6466 as alt6466
from test_ende_alt_ordner_6466 import Welt, git
from test_orca_ticket import ARBEITET

from scripts import orca_ticket as ot
from utils import atomic_write_text

ursprung = alt6466.ursprung         # dieselbe Session-Fixture (Wegwerf-Repos)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Worktrees belegen Sicherung, Sperren und Raeumung ueber beide Repos.",
    zustaendig="Ticket #6533",
)

NOTIZ = "2099-01-01T00:00:00Z"      # fester Zeitpunkt nach jedem Test-Commit (P8)


def commit(ordner, datei):
    atomic_write_text(ordner / datei, datei, caller_hint="test6533")
    git(ordner, "add", datei)
    git(ordner, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", datei)
    return git(ordner, "rev-parse", "HEAD").strip()


class RuheWelt(Welt):
    """Ergaenzt die 6466-Welt um Ticket-Marke, Kommentare, eigene origins und Raeumen ohne Zweig-Loeschung."""

    def __init__(self, tmp_path, monkeypatch, ursprung):
        super().__init__(tmp_path, monkeypatch, ursprung)
        self.origin = tmp_path / "origin-alt.git"
        for repo, fern in ((self.haupt, self.origin), (self.klon, tmp_path / "origin-bau.git")):
            shutil.copytree(ursprung / "origin.git", fern)
            git(repo, "remote", "set-url", "origin", str(fern))
        self.marken = ["laeuft"]
        self.kommentare = [{"body": "Stand 2026-12-30: ruhen", "createdAt": NOTIZ}]
        self.liste_gekuerzt_nach_rm = self.gekuerzt = False
        self.handgriffe = []
        monkeypatch.setattr(ot, "_handgriff_ablegen", lambda *a: self.handgriffe.append(a) or "Test-Ablage")

    def repo_id(self, pfad=None, *, anlegen=False):
        return str(self.klon if pfad is None else pfad)

    def basis(self):
        return self.haupt.parent.parent / "basis"

    def werkstueck_pfad(self, projekt, nr):
        return self.haupt.parent / str(nr) if projekt == "kalter-stern" else self.klon.parent / str(nr)

    def gh(self, *args, **kw):
        if args[:2] == ("issue", "view") and args[2] == self.nr:
            return json.dumps({"state": self.state, "labels": [{"name": m} for m in self.marken],
                               "comments": self.kommentare})
        if args[:2] == ("issue", "comment"):
            self.kommentare.append({"body": args[args.index("--body") + 1], "createdAt": NOTIZ})
            self.effects.append(("gh", *args))
            return ""
        if args[:2] == ("issue", "edit") and "--remove-label" in args:
            self.marken.remove(args[args.index("--remove-label") + 1])
            self.effects.append(("gh", *args))
            return ""
        return super().gh(*args, **kw)

    def orca(self, *args, **kw):
        if args[:2] == ("worktree", "rm"):
            p = next(p for p in self.orca_ordner if "id:test::" + str(p) in args)
            if p.exists():
                git(self.haupt, "worktree", "remove", str(p))
            self.orca_ordner.remove(p)
            self.effects.append(("orca", *args))
            self.gekuerzt = self.liste_gekuerzt_nach_rm
            return {}
        daten = super().orca(*args, **kw)
        if self.gekuerzt and args[:2] == ("worktree", "list"):
            daten["truncated"] = True
        return daten


@pytest.fixture
def welt(tmp_path, monkeypatch, ursprung):
    return RuheWelt(tmp_path, monkeypatch, ursprung)


def ruhen(w, capsys):
    capsys.readouterr()        # Aufbau-Log verwerfen: es nennt Testdateinamen
    rc = ot.main(["ruhen", "--ticket", w.nr, "--hans-wort", "ja"], naht=w)
    o = capsys.readouterr()
    return rc, o.out + o.err


def lokaler_zweig(w):
    return git(w.haupt, "branch", "--list", w.zweig).strip()


def geraeumt(w, sha):
    assert not w.target.exists() and not lokaler_zweig(w)
    assert str(w.target.name) not in git(w.haupt, "branch", "--list", w.zweig)
    assert git(w.origin, "rev-parse", "refs/heads/" + w.zweig).strip() == sha
    assert w.state == "OPEN" and w.marken == []


def test_alt_ordner_ruht_ticket_offen_zweig_auf_origin(welt, capsys):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    vorher = git(w.klon, "show-ref")
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    geraeumt(w, sha)
    assert git(w.klon, "show-ref") == vorher
    assert git(w.klon, "status", "--porcelain") == ""


@pytest.mark.parametrize("sperre,meldung", [
    ("ungesichert", "Ordner unsauber"),
    ("ignoriert", "geheim.tmp"),
    ("blocked", "Kind arbeitet"),
    ("beide-repos", "Ziel nicht eindeutig"),
    ("herkunft", "Herkunft nicht"),
    ("ks-bau-zweig", "ticket/6466-code-rest"),
])
def test_sperren_lassen_alles_stehen(welt, capsys, sperre, meldung):
    w = welt
    w.anlegen()
    if sperre == "ungesichert":
        atomic_write_text(w.target / "neu.txt", "ungesichert", caller_hint="test6533")
    elif sperre == "ignoriert":
        atomic_write_text(w.haupt / ".git" / "info" / "exclude", "*.tmp\n", caller_hint="test6533")
        atomic_write_text(w.target / "geheim.tmp", "x", caller_hint="test6533")
    elif sperre == "blocked":
        w.sitzungen[ot.norm(w.target)] = [dict(ARBEITET, state="blocked")]
    elif sperre == "beide-repos":
        w.anlegen(alt=False)
    elif sperre == "herkunft":
        w.falsche_herkunft = True
    else:
        git(w.klon, "checkout", "-b", "ticket/6466-code-rest")
        commit(w.klon, "rest.txt")
        git(w.klon, "checkout", "main")
    vorher = (git(w.haupt, "show-ref"), git(w.klon, "show-ref"), git(w.origin, "show-ref"), list(w.kommentare))
    rc, text = ruhen(w, capsys)
    assert rc != 0 and meldung in text, text
    assert w.target.is_dir() and lokaler_zweig(w)
    assert w.state == "OPEN" and w.marken == ["laeuft"] and w.effects == []
    assert (git(w.haupt, "show-ref"), git(w.klon, "show-ref"), git(w.origin, "show-ref"), w.kommentare) == vorher


@pytest.mark.parametrize("lage", ["zweig-rest", "registrierung-ohne-ordner"])
def test_abbruch_nach_ordner_weg_setzt_fort(welt, capsys, lage):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    if lage == "zweig-rest":
        w.liste_gekuerzt_nach_rm = True
        rc, text = ruhen(w, capsys)
        assert rc != 0 and "derselbe Befehl setzt fort" in text, text
        assert not w.target.exists() and lokaler_zweig(w)
        w.liste_gekuerzt_nach_rm = w.gekuerzt = False
    else:
        # Alt-Vermerk belegt den Weg; von Hand geloescht, Git und Orca fuehren den Ordner noch.
        w.kommentare.append({"body": f"<!-- ks-ruht #{w.nr} {w.zweig}@{w.commit} -->\nRuhen", "createdAt": NOTIZ})
        shutil.rmtree(w.target)
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    geraeumt(w, sha)
    assert str(w.target) not in git(w.haupt, "worktree", "list", "--porcelain").replace("/", "\\")
    assert w.orca_ordner == []
    rc, text = ruhen(w, capsys)
    assert rc == 0 and "ruht schon" in text, text


def test_vermerk_nennt_weg_ks_bau(welt, capsys):
    w = welt
    w.anlegen()
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    vermerk = [k["body"] for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]
    assert len(vermerk) == 1
    assert f"Wiederaufnahme: python scripts/orca_ticket.py auf {w.nr} --weg ks-bau\n" in vermerk[0]


def test_fern_vor_ort_nimmt_denselben_weg(welt):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    assert "ruht" in ot.fern_ruhen_vor_ort(w, w.nr, "ja", "ziel")
    geraeumt(w, sha)


def test_zweig_arbeit_uebersteht_den_wechsel(welt, capsys):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    git(w.target, "push", "origin", w.zweig)
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    args = SimpleNamespace(titel=None, rechner=None, nr=w.nr, weg="ks-bau")
    stand = ot.weg_wechsel_pruefen(w, args)
    assert stand.papier == (w.zweig, sha) and stand.papier_ordner is None
    git(w.klon, "worktree", "add", "-b", w.zweig, str(w.neu), "origin/main")
    ot._wechsel_endzustand(w, w.nr, w.neu, stand, lambda _stand: "")
    papier = w.papier_soll(w.nr)
    assert git(papier, "rev-parse", "HEAD").strip() == sha
    assert (papier / "arbeit.txt").is_file()


def vermerke(w):
    return [k["body"] for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]


def test_ohne_zweige_meldet_ruht_schon(welt, capsys):
    w = welt
    w.anlegen()
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    assert not w.target.exists() and not lokaler_zweig(w)
    assert not git(w.origin, "branch", "--list", w.zweig).strip()
    rc, text = ruhen(w, capsys)
    assert rc == 0 and "ruht schon" in text, text


@pytest.mark.parametrize("stand", ["gelandet", "ungelandet"])
def test_gelandeter_ks_bau_zweig_setzt_fort(welt, capsys, stand):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    if stand == "gelandet":
        git(w.klon, "branch", "ticket/6466-code-rest")
    w.liste_gekuerzt_nach_rm = True
    rc, text = ruhen(w, capsys)
    assert rc != 0 and not w.target.exists() and lokaler_zweig(w), text
    w.liste_gekuerzt_nach_rm = w.gekuerzt = False
    if stand == "ungelandet":
        git(w.klon, "checkout", "-b", "ticket/6466-code-rest")
        commit(w.klon, "rest.txt")
        git(w.klon, "checkout", "main")
        rc, text = ruhen(w, capsys)
        assert rc != 0 and "nicht eindeutig" in text, text
        assert lokaler_zweig(w)
        return
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    geraeumt(w, sha)
    rc, text = ruhen(w, capsys)
    assert rc == 0 and "ruht schon" in text, text


def test_alter_vermerk_ohne_weg_wird_ergaenzt(welt, capsys):
    w = welt
    w.anlegen()
    sha = commit(w.target, "arbeit.txt")
    alt = f"<!-- ks-ruht #{w.nr} {w.zweig}@{sha} -->\nRuhen"
    w.kommentare.append({"body": alt, "createdAt": NOTIZ})
    w.liste_gekuerzt_nach_rm = True
    rc, text = ruhen(w, capsys)
    assert rc != 0, text
    w.liste_gekuerzt_nach_rm = w.gekuerzt = False
    rc, text = ruhen(w, capsys)
    assert rc == 0, text
    neue = [v for v in vermerke(w) if v != alt]
    assert len(neue) == 1 and f"auf {w.nr} --weg ks-bau\n" in neue[0], vermerke(w)


@pytest.mark.parametrize("kopf", [["--detach"], ["-b", "anderes"]], ids=["losgeloest", "fremder-zweig"])
def test_stehender_ordner_ohne_ticket_zweig_sperrt(welt, capsys, kopf):
    w = welt
    w.anlegen()
    git(w.target, "checkout", *kopf)
    w.orca_ordner.clear()     # ohne Ticket-Zweig ordnet Orca den Ordner dem Ticket nicht zu (ordnerlos_pruefen)
    atomic_write_text(w.target / "neu.txt", "ungesichert", caller_hint="test6533")
    w.kommentare.append({"body": f"<!-- ks-ruht #{w.nr} {w.zweig}@{w.commit} -->\nRuhen", "createdAt": NOTIZ})
    vorher = (git(w.haupt, "show-ref"), git(w.origin, "show-ref"), list(w.kommentare))
    rc, text = ruhen(w, capsys)
    assert rc != 0 and "steht ohne Ticket-Zweig" in text and "nichts geaendert" in text, text
    assert str(w.target) in text, text
    assert (w.target / "neu.txt").read_text(encoding="utf-8") == "ungesichert" and lokaler_zweig(w)
    assert w.state == "OPEN" and w.marken == ["laeuft"] and w.effects == []
    assert (git(w.haupt, "show-ref"), git(w.origin, "show-ref"), w.kommentare) == vorher
