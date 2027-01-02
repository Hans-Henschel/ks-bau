"""#6466: echte Git-Sperren und Raeumung; kein Netz/Orca/Modell.
Vor RED: main sieht den alten Ordner nicht und laesst ihn stehen.
Abhaengigkeiten vor Bau: orca_ticket worktrees/Naht/pruefen/beenden,
Fern-Einstieg/ende_kommentare; Ende4763/Journal als gh/Tafel-IO-Grenze;
test_fern_code_klon_6080 als Transport-Vertrag; sonst leer.
V5: ohne -n laut Auftrag. H6: 30 s Deckel je Git-Kind (Testregel H6),
Ueberschreitung wird rot, kein Produkt-Timeout.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import absender_vormerkung as av
from scripts import orca_ticket as ot
from test_orca_ticket import ARBEITET
from test_orca_ticket_4763_beispiele import Ende4763
from utils import atomic_write_text


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Worktrees belegen repo-uebergreifende Sperren und Raeumung; Fakes verdecken falsche Repo-Wahl.",
    zustaendig="Ticket #6466",
)


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8",
                          timeout=30, check=True).stdout


@pytest.fixture(scope="session")
def ursprung(tmp_path_factory):
    p = tmp_path_factory.mktemp("ende6466")
    git(p, "init", "--bare", "--initial-branch=main", "origin.git")
    git(p, "init", "--initial-branch=main", "seed")
    seed = p / "seed"
    git(seed, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "commit", "--allow-empty", "-m", "Test")
    git(seed, "remote", "add", "origin", str(p / "origin.git"))
    git(seed, "push", "origin", "main")
    for projekt in ("kalter-stern", "ks-bau"):
        git(p, "clone", str(p / "origin.git"), str(p / projekt / "_haupt"))
    return p


class Welt(Ende4763):
    """Git echt; Journal ersetzt GitHub/Tafel-IO, Orca bleibt Prozessgrenze."""
    def __init__(self, tmp_path, monkeypatch, ursprung):
        super().__init__(tmp_path, monkeypatch, nr="6466")
        self.target.rmdir()
        self.haupt = tmp_path / "kalter-stern" / "_haupt"
        self.klon = tmp_path / "ks-bau" / "_haupt"
        for p in (self.haupt, self.klon):
            shutil.copytree(ursprung / p.parent.name, p.parent)
        self.target = tmp_path / "alt.worktrees" / self.nr
        self.neu = self.klon.parent / self.nr
        self.st = "an"
        self.liste_fehler = self.ks_bau_liste_fehler = self.falsche_herkunft = False
        self.liste_warnung = self.ks_bau_liste_warnung = False
        self.git_calls, self.orca_ordner = [], []
        self.commit = git(self.haupt, "rev-parse", "HEAD").strip()
        monkeypatch.setattr(ot, "_STEUER_WURZEL", self.klon)
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path))

    def grundkopie_pfad(self, projekt):
        return {"kalter-stern": self.haupt, "ks-bau": self.klon}[projekt]

    def papier_soll(self, nr):
        return self.haupt.parent / str(nr)

    def anlegen(self, alt=True, papier=False):
        haupt = self.haupt if alt else self.klon
        p = self.papier_soll(self.nr) if papier else self.target if alt else self.neu
        git(haupt, "worktree", "add", "-b", self.zweig, str(p), "main")
        self.orca_ordner.append(p)
        return p

    def git(self, *args, cwd=None, erlaubt=(0,), **kw):
        p = ot.steuer_wurzel() if cwd is None else Path(cwd)
        self.git_calls.append((args, p))
        if args == ("remote", "get-url", "origin"):
            repo = "ks-bau" if p == self.klon else "kalter-stern"
            if self.falsche_herkunft and p == self.haupt:
                repo = "falsch"
            return subprocess.CompletedProcess(args, 0,
                "https://github.com/Hans-Henschel/" + repo + ".git", "")
        if self.liste_fehler and p == self.haupt and args[:2] == ("worktree", "list"):
            raise ot.Abbruch("alte Ordnerliste unlesbar")
        if self.ks_bau_liste_fehler and p == self.klon and args[:2] == ("worktree", "list"):
            raise ot.Abbruch("Code-Ordnerliste unlesbar")
        r = subprocess.run(["git", *args], cwd=p, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", timeout=30)
        if r.returncode not in erlaubt:
            raise ot.Abbruch(r.stderr)
        if args[:2] == ("worktree", "list") and (self.liste_warnung and p == self.haupt
                                                 or self.ks_bau_liste_warnung and p == self.klon):
            r.stderr = "warning: could not open directory 'x': Permission denied"
            if p == self.klon:      # unvollstaendig: nur noch der Hauptordner des Klons
                r.stdout = r.stdout.split("\0\0")[0] + "\0\0"
        return r

    def gh(self, *args, **kw):
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + self.commit
                + " datum=2026-12-04 art=code", "createdAt": "2026-12-04T00:00:00Z"}]})
        return super().gh(*args, **kw)

    def orca(self, *args, **kw):
        self.calls.append(("orca", *args))
        if args[:2] == ("repo", "list"):
            return {"repos": [{"id": str(p), "path": str(p), "kind": "git"}
                              for p in (self.haupt, self.klon)]}
        if args[:2] == ("worktree", "list"):
            return {"truncated": False, "hostScope": {"omittedHostIds": []},
                    "worktrees": [{"id": "test::" + str(p), "path": str(p),
                        "repoId": str(self.haupt if p == self.target else self.klon),
                        "branch": "refs/heads/" + self.zweig, "hostId": "local",
                        "childWorktreeIds": [], "parentWorktreeId": None}
                        for p in self.orca_ordner]}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:2] == ("worktree", "rm"), args
        p = next(p for p in self.orca_ordner if "id:test::" + str(p) in args)
        haupt = self.haupt if p == self.target else self.klon
        git(haupt, "worktree", "remove", str(p))
        git(haupt, "branch", "-d", self.zweig)
        self.orca_ordner.remove(p)
        self.effects.append(("orca", *args))
        return {}


@pytest.fixture
def welt(tmp_path, monkeypatch, ursprung):
    return Welt(tmp_path, monkeypatch, ursprung)


def ende(w, *extra):
    return ot.main(["ende", "--ticket", w.nr, "--hans-wort", "ja", *extra], naht=w)


def unveraendert(w):
    assert w.target.is_dir()
    assert git(w.haupt, "branch", "--list", w.zweig).strip()
    assert w.state == "OPEN" and not w.effects


def test_alt_ordner_erkannt_und_geraeumt(welt, capsys):
    w = welt
    w.anlegen()
    vorher = git(w.klon, "show-ref")
    assert ende(w) == 0, capsys.readouterr()
    assert not w.target.exists()
    assert not git(w.haupt, "branch", "--list", w.zweig).strip()
    assert w.state == "CLOSED"
    assert git(w.klon, "show-ref") == vorher
    assert git(w.klon, "status", "--porcelain") == ""


def test_ungesicherte_arbeit_sperrt(welt, capsys):
    w = welt
    w.anlegen()
    atomic_write_text(w.target / "arbeit.txt", "ungesicherte Arbeit", caller_hint="test6466")
    assert ende(w) == 1
    assert "ungesichert" in capsys.readouterr().out
    unveraendert(w)
    assert (w.target / "arbeit.txt").read_text() == "ungesicherte Arbeit"


def test_arbeitende_sitzung_sperrt(welt, capsys):
    w = welt
    w.anlegen()
    w.sitzungen[ot.norm(w.target)] = [ARBEITET]
    assert ende(w) == 1
    assert "Kind arbeitet" in capsys.readouterr().err
    unveraendert(w)


@pytest.mark.parametrize("kopf", ["ticket-zweig", "losgeloest", "fremder-zweig"])
def test_ordner_in_beiden_repos_sperrt(welt, capsys, kopf):
    w = welt
    w.anlegen()
    if kopf != "ticket-zweig":
        w.neu = w.klon.parent.parent / "anderes-dach" / w.nr
    w.anlegen(alt=False)
    if kopf == "losgeloest":
        git(w.neu, "checkout", "--detach")
    elif kopf == "fremder-zweig":
        git(w.neu, "checkout", "-b", "fremd")
    assert ende(w) == 1
    text = capsys.readouterr().err
    assert "Ziel nicht eindeutig" in text and str(w.neu) in text
    unveraendert(w)
    assert w.neu.is_dir() and git(w.klon, "branch", "--list", w.zweig).strip()
    assert not any(a[0] == "fetch" for a, _ in w.git_calls)


@pytest.mark.parametrize("lage", ["ohne-alt", "papier", "kein-git", "altes-skript",
                                  "verwaist", "verwaist-ohne-ks-bau", "ohne-ordner"])
def test_ks_bau_ticket_unveraendert(welt, capsys, monkeypatch, lage):
    w = welt
    ziel = None
    if lage == "altes-skript":
        ziel = w.anlegen()
        monkeypatch.setattr(ot, "_STEUER_WURZEL", w.haupt)
    elif lage not in ("verwaist-ohne-ks-bau", "ohne-ordner"):
        ziel = w.anlegen(alt=False)
    if lage == "papier":
        w.anlegen(papier=True)
    elif lage == "kein-git":
        (w.haupt / ".git").rename(w.haupt / "git-weggelegt")
    elif lage.startswith("verwaist"):
        w.anlegen()
        shutil.rmtree(w.target)  # Git-Registrierung bleibt bewusst bestehen
    vorher = git(w.klon, "show-ref")
    alt_vorher = None if lage == "kein-git" else git(w.haupt, "show-ref")
    if lage == "kein-git" or ziel is None:
        # V7 (#6466): den bisherigen ordnerlosen Weg bzw. Abbruch ohne Papier-Git
        # vergleichen, statt einen Erfolg der bestehenden Tore zu erfinden.
        with monkeypatch.context() as m:
            m.setattr(ot, "ende_naht", lambda naht, nr, **kw: naht)
            vorher_rc = ende(w, "--pruefen")
        vorher_ausgabe = capsys.readouterr()
    rc = ende(w, "--pruefen")
    ausgabe = capsys.readouterr()
    if lage == "kein-git" or ziel is None:
        assert (rc, ausgabe.out) == (vorher_rc, vorher_ausgabe.out)
        if lage == "kein-git":
            assert ausgabe.err == vorher_ausgabe.err
    else:
        assert rc == 0, ausgabe
    if ziel is None:
        assert rc == 0 and "nur geprueft" in ausgabe.out
        assert not any(a[:2] == ("status", "--porcelain") for a, _ in w.git_calls)
    else:
        assert ziel.is_dir()
        if lage != "kein-git":
            assert str(ziel) in ausgabe.out
        assert any(a[:2] == ("status", "--porcelain") and p == ziel for a, p in w.git_calls)
    assert ("alte Registrierung ohne Ordner" in ausgabe.err) == lage.startswith("verwaist")
    assert w.state == "OPEN" and w.effects == []
    assert git(w.klon, "show-ref") == vorher
    if alt_vorher is not None:
        assert git(w.haupt, "show-ref") == alt_vorher
    if lage != "altes-skript":
        assert not any(a[:2] == ("status", "--porcelain") and p == w.target for a, p in w.git_calls)


@pytest.mark.parametrize("fehler,lesend,fern", [
    ("herkunft", False, False), ("herkunft", True, False),
    ("liste", False, False), ("liste", True, False),
    ("ks-bau-liste", False, False), ("ks-bau-liste", False, True),
    ("pfad-git", False, False), ("pfad-ordner", False, False),
    ("liste-warnung", False, False), ("liste-warnung", True, False),
    ("ks-bau-liste-warnung", False, False), ("ks-bau-liste-warnung", False, True),
])
def test_herkunft_und_liste_sperren(welt, capsys, monkeypatch, fehler, lesend, fern):
    w = welt
    w.anlegen()
    w.falsche_herkunft = fehler == "herkunft"
    w.liste_fehler = fehler == "liste"
    w.liste_warnung = fehler == "liste-warnung"
    if fehler.startswith("pfad-"):
        original_pfad = ot.wurzeln.pfad_steht
        gesperrt = w.haupt / ".git" if fehler == "pfad-git" else w.target

        def pfad_lesen(pfad):
            if Path(pfad) == gesperrt:
                raise ot.wurzeln.WurzelFehler("Pfad nicht lesbar")
            return original_pfad(pfad)

        monkeypatch.setattr(ot.wurzeln, "pfad_steht", pfad_lesen)
    if fehler.startswith("ks-bau-liste"):
        # Vor RED: Alt-Beleg umgeht die unlesbare zweite Quelle und raeumt trotz Doppelziel.
        w.neu = w.klon.parent.parent / "anderes-dach" / w.nr
        w.anlegen(alt=False)
        w.ks_bau_liste_fehler = fehler == "ks-bau-liste"
        w.ks_bau_liste_warnung = fehler == "ks-bau-liste-warnung"
        assert not ot._ks_bau_marke_gesetzt(w, w.nr)
        assert not w.papier_soll(w.nr).exists()
    vorher = (git(w.haupt, "show-ref"), git(w.klon, "show-ref"))
    original = w.orca
    meldung = ("Herkunft nicht" if fehler == "herkunft" else
               "ks-bau-Klon" if fehler.startswith("ks-bau-liste") else
               "could not open directory" if fehler == "liste-warnung" else
               "Pfad nicht lesbar" if fehler.startswith("pfad-") else "alte Ordnerliste unlesbar")
    if fern:
        with pytest.raises(ot.Abbruch, match=meldung):
            ot.fern_beenden_vor_ort(w, w.nr, "ja", False)
    else:
        assert ende(w, *(["--pruefen"] if lesend else [])) == 1
        ausgabe = capsys.readouterr().err
        assert meldung in ausgabe
        if fehler.startswith("ks-bau-liste"):
            assert "nicht lesbar" in ausgabe and "nichts geaendert" in ausgabe
    assert w.orca == original
    unveraendert(w)
    assert (git(w.haupt, "show-ref"), git(w.klon, "show-ref")) == vorher
    if fehler.startswith("ks-bau-liste"):
        assert w.neu.is_dir() and git(w.klon, "branch", "--list", w.zweig).strip()
    assert not any(a[0] == "fetch" for a, _ in w.git_calls)


@pytest.mark.parametrize("lage,fern", [
    ("lokal", False), ("origin", False), ("gelandet", False),
    ("lokal", True), ("unbekannter-commit", False), ("lesefehler", False),
    ("main-fehlt", False), ("ls-remote-warnung", False),
])
def test_ungelandeter_ks_bau_zweig_sperrt(welt, capsys, monkeypatch, lage, fern):
    """Vor RED: alter Ordner wird trotz ungelandetem ks-bau-Zweig geschlossen/geraeumt.

    Naechster Test: test_ordner_in_beiden_repos_sperrt verlangt zwei Ordner;
    hier fehlt der ks-bau-Ordner, der Zweig allein muss den Alt-Abschluss sperren.
    """
    w = welt
    w.anlegen()
    # Eigener lokaler origin: kein Netz und keine Aenderung am Sitzungs-Ursprung.
    origin = w.klon.parent / "origin.git"
    git(w.klon.parent, "clone", "--bare", str(w.klon), str(origin))
    git(w.klon, "remote", "set-url", "origin", str(origin))
    name = f"ticket/{w.nr}-code-rest"
    quelle = w.haupt if lage == "unbekannter-commit" else w.klon
    git(quelle, "branch", name, "main")
    if lage not in ("gelandet", "lesefehler", "main-fehlt"):
        git(quelle, "checkout", name)
        git(quelle, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "--allow-empty", "-m", "Noch nicht gelandet")
        git(quelle, "checkout", "main")
    if lage in ("origin", "unbekannter-commit", "ls-remote-warnung"):
        git(quelle, "push", str(origin), name)
        git(quelle, "branch", "-D", name)
    if lage == "main-fehlt":
        git(w.klon, "update-ref", "-d", "refs/remotes/origin/main")
    if lage in ("lesefehler", "ls-remote-warnung"):
        original_git = w.git

        def unlesbar(*args, **kw):
            if args[:2] == ("ls-remote", "--heads") and Path(kw.get("cwd", ot.steuer_wurzel())) == w.klon:
                if lage == "ls-remote-warnung":     # Exit 0, Liste unvollstaendig
                    return subprocess.CompletedProcess(args, 0, "", "warning: Liste unvollstaendig")
                raise ot.Abbruch("origin nicht lesbar")
            return original_git(*args, **kw)

        monkeypatch.setattr(w, "git", unlesbar)
    vorher = (git(w.klon, "show-ref"), git(origin, "show-ref"))
    original_orca = w.orca
    original_ende_naht = ot.ende_naht

    def umleitung_lesen(*args, **kw):
        start = len(w.git_calls)
        try:
            return original_ende_naht(*args, **kw)
        finally:
            assert not any(a[0] == "fetch" for a, _ in w.git_calls[start:])

    monkeypatch.setattr(ot, "ende_naht", umleitung_lesen)
    if lage == "gelandet":
        assert ende(w) == 0, capsys.readouterr()
        assert not w.target.exists() and w.state == "CLOSED"
    else:
        if fern:
            with pytest.raises(ot.Abbruch) as exc:
                ot.fern_beenden_vor_ort(w, w.nr, "ja", False)
            text = str(exc.value)
        else:
            assert ende(w) == 1
            text = capsys.readouterr().err
        assert str(w.klon) in text and "nichts geaendert" in text
        assert name in text or lage in ("lesefehler", "ls-remote-warnung")
        assert "git fetch" in text
        unveraendert(w)
    assert w.orca == original_orca
    assert (git(w.klon, "show-ref"), git(origin, "show-ref")) == vorher
    # V7 (#6466): Fetch-Verbot oben an ende_naht selbst pruefen; der bestehende
    # wirkende Abschluss-Kern holt anschliessend seine benoetigten Repo-Staende.
    if lage != "gelandet":
        assert not any(a[0] == "fetch" for a, _ in w.git_calls)


def test_innere_kommentare_tragen_marke(welt):
    w = welt
    w.anlegen()
    w.st = "aus"
    n = ot._AltEndeNaht(w)
    b = ot.pruefen(n, next(z for z in ot.worktrees(n) if z.nr == w.nr), "ja", False)
    ot.beenden(n, b, "ja")
    kommentare = [e for e in w.effects if e[:2] == ("gh", "issue")
                  and e[2] in ("comment", "close", "reopen")]
    assert any("Halt-Protokoll" in str(e) for e in kommentare)
    for e in kommentare:
        text = e[e.index("--body" if e[2] == "comment" else "--comment") + 1]
        assert av.marke_abtrennen(text)[1] == "ende-6466", e
        assert text.count("<!-- ks-sitzung") == 1
    assert "gh" not in w.__dict__ and "_ende_ticket" not in w.__dict__
    with pytest.raises(RuntimeError, match="Testfehler"):
        with ot.ende_kommentare(n, w.nr):
            with ot.ende_kommentare(n, w.nr):
                assert w._ende_ticket == w.nr
                raise RuntimeError("Testfehler")
    assert "gh" not in w.__dict__ and "_ende_ticket" not in w.__dict__


def test_abbruch_nach_ordner_weg_nennt_rest_befehl(welt, monkeypatch):
    """Vor RED: gekuerzte Nachlese verdeckt den ausfuehrbaren Rest-Befehl (Vertrag 7)."""
    w = welt
    w.anlegen()
    vorher = git(w.klon, "show-ref")
    original = w.orca
    entfernt = False

    def orca(*args, **kw):
        nonlocal entfernt
        if args[:2] == ("worktree", "rm"):
            git(w.haupt, "worktree", "remove", str(w.target))
            w.orca_ordner.remove(w.target)
            entfernt = True
            return {}
        daten = original(*args, **kw)
        if entfernt and args[:2] == ("worktree", "list"):
            daten["truncated"] = True
        return daten

    monkeypatch.setattr(w, "orca", orca)
    n = ot.ende_naht(w, w.nr)
    b = ot.pruefen(n, next(z for z in ot.worktrees(n) if z.nr == w.nr), "ja", False)
    with pytest.raises(ot.Abbruch) as fehler:
        ot.beenden(n, b, "ja")
    text = str(fehler.value)
    assert "Orca-Liste unvollstaendig" in text
    assert not w.target.exists() and git(w.haupt, "branch", "--list", w.zweig).strip()
    argv = ["git", "-C", str(w.haupt), "branch", "-d", w.zweig]
    assert subprocess.list2cmdline(argv) in text
    subprocess.run(argv, check=True, stdin=subprocess.DEVNULL, capture_output=True,
                   text=True, timeout=30)
    assert not git(w.haupt, "branch", "--list", w.zweig).strip()
    assert git(w.klon, "show-ref") == vorher


def test_fern_vor_ort_nimmt_denselben_weg(welt, monkeypatch):
    w = welt
    w.anlegen()
    original = w.orca
    worktrees_original = ot.worktrees
    lesungen = []

    def worktrees_lesen(*args, **kw):
        lesungen.append(kw.get("lesend", False))
        return worktrees_original(*args, **kw)

    monkeypatch.setattr(ot, "worktrees", worktrees_lesen)
    text = ot.fern_beenden_vor_ort(w, w.nr, "ja", True)
    assert lesungen[:2] == [True, True]  # Umleitung UND anschliessende Ziel-Lesung.
    assert "nur geprueft" in text and str(w.target) in text
    assert w.orca == original
    unveraendert(w)
    ot.fern_beenden_vor_ort(w, w.nr, "ja", False)
    assert not w.target.exists() and w.state == "CLOSED"
    assert not git(w.haupt, "branch", "--list", w.zweig).strip()
    assert w.orca == original
