"""B'5.5 V1/V2: echter Ende-Ablauf gegen lokale Bare-Remotes.

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
import json
import os
import shutil
import stat
from types import SimpleNamespace

import pytest
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, Welt as AltWelt, _git
from test_orca_ticket_ruhen import StartTerminals, handgriffe_abfangen, sitzung
from test_orca_ticket_verworfen_ks_bau_beispiele import RECHNER, Aufrufer, VWelt, lauf

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Vorfahrbelege, Pushes und Worktree-Registrierungen statt behaupteter Sicherung",
    zustaendig="ticket-6092",
)


class KindWelt(VWelt):
    """Wie das echte Orca: der Papier-Eintrag ist ein Kind des Code-Eintrags, in beiden Richtungen."""

    def marke(self, nr):
        """Wie die echte Naht: die Marke `laeuft` ist danach vom Ticket ab."""
        self.labels.discard("laeuft")
        return super().marke(nr)

    def orca(self, *args):
        daten = super().orca(*args)
        if args[:2] == ("worktree", "list"):
            offen = {e["repoId"]: e for e in daten["worktrees"] if not e["isMainWorktree"]}
            papier, code = offen.get("repo-id"), offen.get("repo-code")
            if papier and code:
                papier["parentWorktreeId"] = code["id"]
                code["childWorktreeIds"] = [papier["id"], *code["childWorktreeIds"]]
        return daten


@pytest.fixture
def bauen(tmp_path, monkeypatch):
    handgriffe_abfangen(monkeypatch)
    # Ohne eigene Orte entschiede ein echter Ordner der Testnummer auf diesem Rechner ueber das Ergebnis.
    (tmp_path / "system-ort").mkdir()                            # der Code verlangt ein Verzeichnis
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path / "system-ort"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "ticket-worktrees"))
    return lambda projekt=False: KindWelt(tmp_path / "w", monkeypatch, projekt=projekt)


def marken(w):
    return ot._verworfen_marken(w.kommentare, NR)


def steht(w, out, *, offen=True, vermerk=False):
    for _, haupt, pfad, _, flag in w.seiten().values():
        assert pfad.is_dir(), out
        assert _git(haupt, "branch", "--list", ZWEIG), out
        assert getattr(w, flag), out
    if offen:
        assert w.state == "OPEN", out
    if not vermerk:
        assert not marken(w), out
    assert not w.rm_pfade(), out


def fertig(w, rc, out):
    assert rc == 0, out
    assert (w.state, w.grund) == ("CLOSED", "NOT_PLANNED"), out
    for remote, haupt, pfad, kopf, flag in w.seiten().values():
        assert _git(remote, "rev-parse", ZWEIG) == kopf, out
        assert not pfad.exists() and not getattr(w, flag), out
        assert not _git(haupt, "branch", "--list", ZWEIG), out
    assert len(marken(w)) == 1, out


def inj_git(w, monkeypatch, fn):
    original = w.git
    def git(*args, **kw):
        fn(args, kw)
        return original(*args, **kw)
    monkeypatch.setattr(w, "git", git)


def test_zwei_seiten_gesichert_geschlossen_geraeumt(bauen, capsys):
    w = bauen()
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    pushes = [i for i, a, _ in w.git_cwd if a[0] == "push" and "--dry-run" not in a]
    trocken = [i for i, a, _ in w.git_cwd if a[:2] == ("push", "--dry-run")]
    close = w.pos("gh", "issue", "close")
    kommentar = w.pos("gh", "issue", "comment")
    rm = [i for i, a in enumerate(w.verlauf) if a[:3] == ("orca", "worktree", "rm")]
    assert len(trocken) == 2 and max(trocken) < min(pushes)
    assert max(pushes) < kommentar < close < min(rm)
    assert w.rm_pfade() == [str(w.target), str(w.code)]
    assert {f"{ZWEIG}@{w.kopf}", f"ks-bau:{ZWEIG}@{w.code_kopf}"} <= marken(w)[0]


def test_drei_seiten_mit_projekt_werkstueck(bauen, capsys):
    w = bauen(True)
    _git(w.projekt_haupt, "branch", f"ticket/{NR}-zweiter", w.projekt_kopf)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    assert any(p.startswith("spielprobe:") for p in marken(w)[0])
    assert not _git(w.projekt_haupt, "branch", "--list", f"ticket/{NR}-*")
    assert not w.projekt_dir.exists() and w.rm_pfade()[-1] == str(w.code)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_eine_seite_nicht_gesichert_nichts_geloescht(bauen, capsys, monkeypatch, seite):
    w = bauen(True)
    haupt = w.seiten()[seite][1]
    def fehler(a, kw):
        if a[0] == "push" and "--dry-run" not in a and kw.get("cwd") == haupt:
            raise ot.Abbruch("echter Push abgelehnt: " + seite)
    inj_git(w, monkeypatch, fehler)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "echter Push abgelehnt" in out and "schon" in out, out
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_trockenlauf_scheitert_nichts_gepusht(bauen, capsys, monkeypatch, seite):
    w = bauen(True)
    def fehler(a, kw):
        if a[:2] == ("push", "--dry-run") and kw.get("cwd") == w.seiten()[seite][1]:
            raise ot.Abbruch("Trockenlauf abgelehnt: " + seite)
    inj_git(w, monkeypatch, fehler)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Trockenlauf abgelehnt" in out, out
    assert all(v is None for v in w.auf_github().values())
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt", "github", "orca"])
def test_seite_unlesbar_nichts_geloescht(bauen, capsys, monkeypatch, seite):
    w = bauen(True)
    if seite in w.seiten():
        def fehler(a, kw):
            if a[0] == "ls-remote" and kw.get("cwd") == w.seiten()[seite][1]:
                raise ot.Abbruch("Quelle unlesbar: " + seite)
        inj_git(w, monkeypatch, fehler)
    else:
        name = "gh" if seite == "github" else "orca"
        original = getattr(w, name)
        def kaputt(*a, **kw):
            if (name == "gh" and a[:2] == ("issue", "view")) or (name == "orca" and a[:2] == ("worktree", "list")):
                raise ot.Abbruch("Quelle unlesbar: " + seite)
            return original(*a, **kw)
        monkeypatch.setattr(w, name, kaputt)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "unlesbar" in out, out
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_origin_nicht_github_bricht_ab(bauen, capsys, seite):
    w = bauen(True)
    w.adressen[w._gemeinsam(w.seiten()[seite][1])] = "https://example.invalid/o/falsch.git"
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Herkunft" in out, out
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_loser_head_bricht_ab(bauen, capsys, seite):
    w = bauen(True)
    pfad = w.seiten()[seite][2]
    _git(pfad, "checkout", "--detach")
    _git(pfad, "commit", "--allow-empty", "-m", "loser Kopf")
    rc, out = lauf(w, capsys)
    assert rc == 1 and ("HEAD" in out or "symbolic-ref" in out), out
    steht(w, out)
    assert all(v is None for v in w.auf_github().values())


def test_projekt_rest_ohne_git_bricht_ab(bauen, capsys):
    w = bauen(True)
    (w.projekt_dir / ".git").unlink()  # eigene Wegwerf-Verknuepfung unter tmp_path
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Rest ohne Git" in out, out
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
@pytest.mark.parametrize("ignoriert", [False, True])
def test_unbekannte_datei_haelt_an(bauen, capsys, seite, ignoriert):
    w = bauen(True)
    pfad = w.seiten()[seite][2]
    if ignoriert:
        (pfad / ".gitignore").write_text("unbekannt.txt\n", encoding="utf-8")
        _git(pfad, "add", ".gitignore")
        _git(pfad, "commit", "-m", "ignore")
    (pfad / "unbekannt.txt").write_text("behalten", encoding="utf-8")
    rc, out = lauf(w, capsys)
    assert rc == 1 and "unbekannt.txt" in out, out
    assert (pfad / "unbekannt.txt").read_text(encoding="utf-8") == "behalten"
    assert all(v is None for v in w.auf_github().values())
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
@pytest.mark.parametrize("zustand", ["working", "blocked", "waiting", "terminal"])
def test_sitzung_oder_terminal_vor_dem_schliessen(bauen, capsys, seite, zustand):
    w = bauen(True)
    pfad = w.seiten()[seite][2]
    if zustand == "terminal":
        w.terminale[ot.norm(pfad)] = [{"handle": "test", "executionHostId": "remote", "connected": True,
                                     "orphaned": False, "verdict": "live", "ptyId": "test"}]
    else:
        w.sitzungen[ot.norm(pfad)] = sitzung(zustand)
    rc, out = lauf(w, capsys)
    assert rc == 1 and ("arbeitet" in out or "Terminal" in out), out
    assert all(v is None for v in w.auf_github().values())
    steht(w, out)


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_sitzung_nach_dem_schliessen_oeffnet_wieder(bauen, capsys, seite):
    w = bauen(True)
    w.nach_close = lambda welt: welt.sitzungen.update({ot.norm(w.seiten()[seite][2]): sitzung("working")})
    rc, out = lauf(w, capsys)
    assert rc == 1 and "arbeitet" in out, out
    steht(w, out, vermerk=True)
    assert w.hat("gh", "issue", "reopen")


def test_schon_geschlossenes_ticket_wird_nicht_geoeffnet(bauen, capsys):
    w = bauen()
    w.state = "CLOSED"
    w.sitzungen[ot.norm(w.code)] = sitzung("working")
    rc, out = lauf(w, capsys)
    assert rc == 1 and "arbeitet" in out, out
    steht(w, out, offen=False)
    assert w.state == "CLOSED" and not w.hat("gh", "issue", "reopen")


def test_neuer_commit_nach_sicherung_haelt_an(bauen, capsys):
    w = bauen()
    w.nach_close = lambda welt: _git(welt.target, "commit", "--allow-empty", "-m", "nach Sicherung")
    rc, out = lauf(w, capsys)
    assert rc == 1 and "HEAD" in out, out
    steht(w, out, vermerk=True)
    assert w.hat("gh", "issue", "reopen")


@pytest.mark.parametrize("nach", ["papier", "projekt"])
def test_teilraeumung_setzt_fort(bauen, capsys, monkeypatch, nach):
    w = bauen(True)
    original = w.orca
    sperre = w.projekt_dir if nach == "papier" else w.code
    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(sperre)):
            raise ot.Abbruch("Raeumen verweigert")
        return original(*a)
    monkeypatch.setattr(w, "orca", orca)
    # Projekt wird durch Git entfernt: fuer die erste Grenze Git-Systemgrenze ablehnen.
    original_git = w.git
    def git(*a, **kw):
        if nach == "papier" and a[:2] == ("worktree", "remove") and str(w.projekt_dir) in a:
            raise ot.Abbruch("Raeumen verweigert")
        return original_git(*a, **kw)
    monkeypatch.setattr(w, "git", git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "derselbe Befehl setzt fort" in out, out
    assert w.state == "CLOSED" and not w.target.exists() and w.code.exists()
    monkeypatch.setattr(w, "orca", original)
    monkeypatch.setattr(w, "git", original_git)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def vorbereiten(w, capsys, monkeypatch):
    original = w.orca
    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree"):
            raise ot.Abbruch("vor erstem rm")
        return original(*a)
    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and marken(w), out
    monkeypatch.setattr(w, "orca", original)
    w.state = "CLOSED"


def test_wiederholung_ohne_stand_auf_origin_bricht_ab(bauen, capsys, monkeypatch):
    w = bauen()
    vorbereiten(w, capsys, monkeypatch)
    _git(w.remote, "update-ref", "-d", "refs/heads/" + ZWEIG)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Vermerk" in out, out
    steht(w, out, offen=False, vermerk=True)


def test_wiederholung_mit_neuem_zweig_ergaenzt_vermerk(bauen, capsys, monkeypatch):
    w = bauen()
    vorbereiten(w, capsys, monkeypatch)
    _git(w.code, "commit", "--allow-empty", "-m", "neuer Stand")
    w.code_kopf = _git(w.code, "rev-parse", "HEAD")
    rc, out = lauf(w, capsys)
    assert rc == 0 and not w.code.exists(), out
    assert len(marken(w)) == 2 and f"ks-bau:{ZWEIG}@{w.code_kopf}" in marken(w)[-1]


@pytest.mark.parametrize("lage", ["zweig-fehlt", "zweig-ohne-stand", "commit-unbekannt"])
def test_wiederholung_mit_stand_in_main(bauen, capsys, monkeypatch, lage):
    """Fehler: Fortsetzung bricht dauerhaft ab, obwohl der vermerkte Stand in main liegt.

    Naechster: test_wiederholung_ohne_stand_auf_origin_bricht_ab; neu: Stand nur noch in origin/main.
    """
    w = bauen()
    vorbereiten(w, capsys, monkeypatch)
    remote, haupt, _, kopf, _ = w.seiten()["code"]
    if lage == "commit-unbekannt":
        for k in w.kommentare:
            k["body"] = k["body"].replace(kopf, "0" * 40)
    else:
        davor = _git(remote, "rev-parse", "main")
        _git(haupt, "push", "origin", f"{kopf}:refs/heads/main")
        if lage == "zweig-fehlt":
            _git(remote, "update-ref", "-d", "refs/heads/" + ZWEIG)
        else:
            _git(remote, "update-ref", "refs/heads/" + ZWEIG, davor)
    rc, out = lauf(w, capsys)
    if lage == "commit-unbekannt":
        assert rc == 1 and "Vermerk: Commit hier unbekannt" in out, out
        steht(w, out, offen=False, vermerk=True)
        return
    assert rc == 0, out
    for _, haupt, pfad, _, flag in w.seiten().values():
        assert not pfad.exists() and not getattr(w, flag), out
        assert not _git(haupt, "branch", "--list", ZWEIG), out


@pytest.mark.parametrize("nur_papier", [False, True])
def test_bereits_geraeumt_ist_wirkungslos(bauen, capsys, nur_papier):
    w = bauen()
    if nur_papier:
        _git(w.code, "reset", "--hard", "origin/main")  # nur eigener Wegwerf-Worktree, sauberer LEER-Fall
    rc, out = lauf(w, capsys)
    assert rc == 0, out
    n = len(w.effects)
    rc, out = lauf(w, capsys)
    assert rc == 0 and "bereits verworfen und geraeumt" in out, out
    assert len(w.effects) == n


@pytest.mark.parametrize("nur_origin", [False, True])
def test_ohne_ordner(bauen, capsys, nur_origin):
    w = bauen()
    for _, haupt, pfad, _, flag in w.seiten().values():
        if nur_origin:
            _git(haupt, "push", "origin", ZWEIG)
        _git(haupt, "worktree", "remove", str(pfad))
        setattr(w, flag, False)
        if nur_origin:
            _git(haupt, "branch", "-D", ZWEIG)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def test_ohne_ordner_ohne_ungelandetes_schliesst_nicht(bauen, capsys):
    w = bauen()
    for _, haupt, pfad, _, flag in w.seiten().values():
        _git(haupt, "worktree", "remove", str(pfad))
        _git(haupt, "branch", "-D", ZWEIG)
        setattr(w, flag, False)
    w.labels.add("projekt:ks-bau")
    rc, out = lauf(w, capsys)
    assert rc == 1 and "normales ende" in out and w.state == "OPEN", out


def test_code_ordner_fehlt_papier_steht(bauen, capsys, monkeypatch):
    import shutil
    w = bauen()
    shutil.rmtree(w.code)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, ZWEIG, repo=w.klon)])
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    assert str(w.code) not in _git(w.klon, "worktree", "list", "--porcelain")


def test_projekt_ordner_ohne_code_ordner_bricht_ab(bauen, capsys):
    w = bauen(True)
    _git(w.klon, "worktree", "remove", str(w.code))
    w.code_entry = False
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Handgriff" in out and "auf" in out, out
    assert w.projekt_dir.exists() and w.target.exists() and w.state == "OPEN"
    assert not marken(w) and not w.rm_pfade()


@pytest.mark.parametrize("seite", ["papier", "code", "code-ohne-antrag", "projekt"])
@pytest.mark.parametrize("farbe", ["GRUEN", "ROT", "fehlt", "alt", "merge-fehlt"])
def test_gelandete_seite(bauen, capsys, monkeypatch, seite, farbe):
    w = bauen(True)
    art = "code" if seite.startswith("code") else "papier"
    name = "code" if seite.startswith("code") else seite
    davor = _git(w.seiten()[name][1], "rev-parse", "main")
    # Der gelandete Stand liegt auf origin/main (hart), darueber liegt neue ungelandete Arbeit.
    merge, kopf = landen(w, name)
    kommentar = {"body": f"LANDE-TELEMETRIE Ticket #{NR}: Test\n" +
                 ("Projekt-Landung" if seite == "projekt" else "Seite " + ("code" if seite.startswith("code") else seite)),
                 "createdAt": "2026-12-20T10:00:00Z"}
    w.kommentare.append(kommentar)
    if farbe != "fehlt":
        stand = davor if farbe == "merge-fehlt" else kopf
        w.kommentare.append({"body": f"PRAXIS-LAUF {'ROT' if farbe == 'ROT' else 'GRUEN'} commit={stand} datum=2026-12-21 art={art}",
                                "createdAt": "2026-12-19T10:00:00Z" if farbe == "alt" else "2026-12-21T10:00:00Z"})
    original = w.gh
    def gh(*a):
        if a[:2] == ("pr", "list"):
            repo = a[a.index("--repo") + 1]
            zutreffend = seite in ("papier", "code") and repo.endswith("/" + ("kalter-stern" if seite == "papier" else "ks-bau"))
            return json.dumps([{"headRefName": ZWEIG, "mergedAt": "2026-12-20T10:00:00Z", "mergeCommit": {"oid": merge}}] if zutreffend else [])
        return original(*a)
    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    # V7: seit #5826 (Hans 2026-12-29) melden Marken-Maengel nur noch: Durchlauf mit Hinweis statt Abbruch.
    fertig(w, rc, out)
    erwartet = {"ROT": "Marke rot", "fehlt": "keine Marke", "alt": "aelter",
                "merge-fehlt": "aelter als Merge" if seite == "code" else None}.get(farbe)
    if erwartet is None:
        assert "Hinweis:" not in out, out
    else:
        assert "Hinweis: " in out and erwartet in out, out


@pytest.mark.parametrize("seite", ["papier", "code"])
def test_antraege_unlesbar_sperrt(bauen, capsys, monkeypatch, seite):
    w = bauen()
    original = w.gh
    def gh(*a):
        if a[:2] == ("pr", "list") and a[-1].endswith("/" + ("kalter-stern" if seite == "papier" else "ks-bau")):
            raise ot.Abbruch("Antrags-Liste unlesbar")
        return original(*a)
    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Antrags-Liste unlesbar" in out, out
    steht(w, out)


def test_ordner_am_neuen_ort(bauen, capsys, monkeypatch):
    w = bauen()
    neu = w.tmp / "anderes-dach" / "papier" / NR if hasattr(w, "tmp") else w.target.parent.parent / "anderes-dach" / NR
    neu.parent.mkdir(parents=True)
    _git(w.haupt, "worktree", "move", str(w.target), str(neu))
    w.target = neu
    rolle_von = w.rolle_von
    # Orts-Adapter ordnet den umgezogenen Papier-Pfad weiterhin der Papier-Rolle zu.
    monkeypatch.setattr(w, "rolle_von", lambda nr, p: "papier" if ot.norm(p) == ot.norm(neu) else rolle_von(nr, p))
    monkeypatch.setattr(w, "papier_soll", lambda nr: neu)
    monkeypatch.setattr(w, "papier_vorhanden", lambda nr, code_ordner=None: neu if neu.exists() else None)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def test_alt_ticket_unveraendert(tmp_path, monkeypatch, capsys):
    w = AltWelt(tmp_path / "alt", monkeypatch, gepusht=False)
    monkeypatch.setattr(ot, "verwerfen_ks_bau", lambda *a, **k: pytest.fail("Alt laeuft im neuen Kern"), raising=False)
    rc, out = lauf(w, capsys)
    assert rc == 0 and w.state == "CLOSED" and not w.target.exists(), out


@pytest.mark.parametrize("ohne", [False, True, "alt"])
def test_verworfen_rechner_reicht_durch(tmp_path, bauen, capsys, monkeypatch, ohne):
    w = bauen()
    if ohne is True:
        for _, haupt, pfad, _, flag in w.seiten().values():
            _git(haupt, "worktree", "remove", str(pfad))
            setattr(w, flag, False)
    if ohne == "alt":
        w = AltWelt(tmp_path / "alt", monkeypatch, gepusht=False)
        # KWelt setzt ihre eigene Inventar-Naht; hier ist das Ziel explizit der Alt-Ordner.
        monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.target, ZWEIG)])
    # Transport-Grenze ersetzt; der Ziel-Einstieg und seine Verwerfen-Wahl bleiben echt.
    def fern(naht, umgebung, nr, funktionen, aufruf, ort, **kw):
        assert "verworfen=True" in aufruf
        return ot.fern_beenden_vor_ort(w, nr, "ja", False, ort, ordnerlos_erlaubt=True, verworfen=True)
    monkeypatch.setattr(ot, "fern_lauf", fern)
    rc, out = lauf(w, capsys, "--rechner", "zielrechner")
    assert rc == 0 and w.state == "CLOSED", out
    assert not (w.target.exists() or (hasattr(w, "code") and w.code.exists()))


@pytest.mark.parametrize("lage", ["drei-ordner", "ohne-ordner", "orca-rest"])
def test_ausgelassene_fremdrechner_sperren_nicht(bauen, capsys, monkeypatch, lage):
    """Fehler: vollstaendige lokale Sicht sperrt wegen ausgelassener Fremdhosts.

    Naechster: test_drei_seiten_mit_projekt_werkstueck; neu: echte Naht-Lesungen
    mit omittedHostIds, auch nach rm und ohne is_dir-Beleg beim Orca-Rest.
    """
    w = bauen(lage == "drei-ordner")
    if lage != "drei-ordner":
        for _, haupt, pfad, _, flag in w.seiten().values():
            _git(haupt, "worktree", "remove", str(pfad))
            setattr(w, flag, lage == "orca-rest")
    original = w.orca
    def orca(*a):
        if a[:2] == ("terminal", "list"):
            return {"terminals": []}
        if a[:2] == ("worktree", "list") and "--environment" in a:
            # Ordnerlos muss die volle Fernsicht weiterhin belegen: beide
            # gekoppelten Rechner sind lesbar und haben keinen Ticket-Ordner.
            return {"worktrees": [], "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        daten = original(*a)
        if a[:2] in (("worktree", "list"), ("agent", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremd-a", "fremd-b"]
            daten["hostScope"]["omittedHostSelectors"] = [
                {"hostId": h, "selector": "--environment " + h} for h in ("fremd-a", "fremd-b")]
        return daten
    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(w, "sitzungen_im", lambda *a, **k: ot.Naht.sitzungen_im(w, *a, **k))
    monkeypatch.setattr(w, "terminale_im", lambda *a, **k: ot.Naht.terminale_im(w, *a, **k))
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


@pytest.mark.parametrize("beleg", ["ohne-vermerk", "alt-vermerk"])
def test_alt_ticket_mit_unklarem_weg_laeuft_weiter(tmp_path, monkeypatch, capsys, beleg):
    """Fehler: vorgezogene Weg-Erkennung verhindert die vorhandenen Alt-Belege.

    Naechster: U6 test_verworfen_ohne_ordner_bricht_bei_ks_bau_ab;
    neu: oeffentlicher Ende-Einstieg statt direkter Alt-Kern-Aufruf.
    """
    w = AltWelt(tmp_path / "alt", monkeypatch, gepusht=False)
    _git(w.haupt, "worktree", "remove", str(w.target))
    w.entry = False
    if beleg == "alt-vermerk":
        w.kommentare.append({"body": f"<!-- ks-ruht #{NR} {ZWEIG}@{w.kopf} -->",
                             "createdAt": "2026-12-15T10:00:00Z"})
    # V7: nur die Weg-Erkennung scheitert; die Abnahme-Lesung im selben Klon bleibt echt (ihre Sperre ist gewollt, #6117).
    def weg_unklar(*a, **kw):
        raise ot.Abbruch("Weg nicht bestimmbar: Klon nicht lesbar")
    if beleg == "alt-vermerk":
        monkeypatch.setattr(ot, "weg_erkennen", weg_unklar)
    rc, out = lauf(w, capsys)
    assert rc == 0 and w.state == "CLOSED", out
    assert w.remote_kopf() == w.kopf and not w.lokale_zweige(), out


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_terminal_nach_dem_schliessen_oeffnet_wieder(bauen, capsys, monkeypatch, seite):
    """Fehler: nur_pruefen ordnet ein neues leeres Fenster als Ruhe ein.

    Naechster: test_sitzung_nach_dem_schliessen_oeffnet_wieder;
    neu: lebendes, vollstaendig als leer belegbares Fenster statt Sitzung.
    """
    w = bauen(True)
    terminals = StartTerminals(w, monkeypatch)
    start = dict(terminals.eintraege[0])
    terminals.eintraege.clear()
    pfad = w.seiten()[seite][2]
    original = w.terminale_im
    monkeypatch.setattr(w, "terminale_im", lambda p, **kw: original(p, **kw) if ot.norm(p) == ot.norm(pfad) else [])
    # Prompt und Bildschirm gehoeren zur gewaehlten Seite, nicht immer Papier.
    prompt = f"PS {pfad}>"
    start["preview"] = prompt
    terminals.bild["terminal"]["tail"] = [prompt]
    w.nach_close = lambda welt: terminals.eintraege.append(start)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Lebendes Terminal" in out, out
    assert "in diesem Lauf geschlossen und wieder geoeffnet" in out, out
    steht(w, out, vermerk=True)
    assert terminals.geschlossen() == []


@pytest.mark.parametrize("fehler", ["zustand", "reopen", "beides", "erfolg", "kind"])
def test_fehler_beim_wiederoeffnen_verdeckt_die_ursache_nicht(bauen, capsys, monkeypatch, fehler):
    """Fehler: Zustand-Lesefehler verdeckt Ursache und verhindert reopen.

    Naechster: test_neuer_commit_nach_sicherung_haelt_an;
    neu: Fehler an Zustand/reopen und Erhalt von KindArbeitet.sitzung.
    """
    w = bauen()
    w.nach_close = lambda welt: welt.sitzungen.update({ot.norm(w.code): sitzung("blocked")})
    original = w.gh
    def gh(*a):
        if w.hat("gh", "issue", "close"):
            if fehler in ("zustand", "beides") and a[:2] == ("issue", "view") and "state" in a:
                raise ot.Abbruch("Zustand nicht lesbar")
            if fehler in ("reopen", "beides") and a[:2] == ("issue", "reopen"):
                raise ot.Abbruch("Wiederoeffnen verweigert")
        return original(*a)
    monkeypatch.setattr(w, "gh", gh)
    if fehler == "kind":
        with pytest.raises(ot.KindArbeitet) as exc:
            ot.verwerfen(w, ot.Ziel(w.code, ZWEIG, repo=w.klon), "ja", {})
        assert exc.value.sitzung["state"] == "blocked"
        out = str(exc.value)
    else:
        rc, out = lauf(w, capsys)
        assert rc == 1, out
    assert "arbeitet" in out, out
    assert not w.rm_pfade() and w.target.exists() and w.code.exists(), out
    if fehler in ("zustand", "beides"):
        assert "Zustand nicht lesbar" in out, out
    if fehler in ("reopen", "beides"):
        assert "Handgriff:" in out and "gh issue reopen" in out and "Wiederoeffnen verweigert" in out, out
        assert w.state == "CLOSED"
    else:
        assert w.state == "OPEN" and "in diesem Lauf geschlossen und wieder geoeffnet" in out, out


@pytest.mark.parametrize("quelle", ["worktree", "agent"])
def test_gekuerzte_lokale_liste_sperrt_weiter(bauen, capsys, monkeypatch, quelle):
    """Fehler: lokaler Beleg darf truncated nie freigeben.

    Naechster: test_seite_unlesbar_nichts_geloescht; neu: lesbare, aber gekuerzte Liste.
    """
    w = bauen()
    original = w.orca
    def orca(*a):
        daten = original(*a)
        if a[:2] == (quelle, "list"):
            daten["truncated"] = True
            daten["hostScope"]["omittedHostIds"] = ["fremd"]
        return daten
    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "unvollst" in out, out
    steht(w, out)
    assert all(v is None for v in w.auf_github().values())


@pytest.mark.parametrize("wirkung", ["projekt-zweig", "orca-rest"])
def test_einzelne_raeumwirkung_verhindert_ruecknahme(bauen, capsys, monkeypatch, wirkung):
    """Fehler: Austrag/Zweig-Loeschung vor fertiger Seite gilt faelschlich als keine Wirkung.

    Naechster: test_teilraeumung_setzt_fort; neu: Fehler nach erster Einzelwirkung,
    aber vor einer vollstaendig geraeumten Seite und ohne zuvor entfernten Ordner.
    """
    w = bauen(wirkung == "projekt-zweig")
    _git(w.haupt, "worktree", "remove", str(w.target))
    _git(w.haupt, "branch", "-D", ZWEIG)
    w.entry = False
    if wirkung == "projekt-zweig":
        zweiter = f"ticket/{NR}-zweiter"
        _git(w.projekt_haupt, "branch", zweiter, w.projekt_kopf)
        def fehler(a, kw):
            if a[:2] == ("worktree", "remove") and str(w.projekt_dir) in a:
                raise ot.Abbruch("nach Zweig-Loeschung verweigert")
        inj_git(w, monkeypatch, fehler)
    else:
        _git(w.klon, "worktree", "remove", str(w.code))
        # Fehlender Ordner, aber frischer lokaler Orca-Rest vorhanden.
        original = w.orca
        def orca(*a):
            if a[:2] == ("worktree", "list") and not w.code_entry:
                raise ot.Abbruch("Gegenlesung nach Austrag ausgefallen")
            return original(*a)
        monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "derselbe Befehl setzt fort" in out, out
    assert w.state == "CLOSED" and not w.hat("gh", "issue", "reopen"), out
    if wirkung == "projekt-zweig":
        assert not _git(w.projekt_haupt, "branch", "--list", zweiter)
        assert w.projekt_dir.exists() and w.code.exists()
    else:
        assert not w.code_entry and _git(w.klon, "branch", "--list", ZWEIG)


def test_projekt_kopf_bewegt_beim_zweig_loeschen_haelt_an(bauen, capsys, monkeypatch):
    """Fehler: Projekt-Ordner wird trotz bewegtem HEAD geraeumt.

    Naechster: test_einzelne_raeumwirkung_verhindert_ruecknahme; neu: HEAD faellt waehrend der
    Zweig-Loeschung auf einen aelteren, gesicherten Commit, den der Vorfahr-Beleg durchliesse.
    Rückverfolgung: Bauplan V1 | "unmittelbar vorher Sitzung, Sauberkeit, Zweigname und HEAD
    gegen den festgehaltenen, gesicherten Stand."
    """
    w = bauen(True)
    zweiter = f"ticket/{NR}-zweiter"
    _git(w.projekt_haupt, "branch", zweiter, w.projekt_kopf)

    def zuruecksetzen(a, kw):
        if a == ("branch", "-D", zweiter):
            _git(w.projekt_dir, "reset", "-q", "--hard", "HEAD~1")

    inj_git(w, monkeypatch, zuruecksetzen)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "HEAD seit der Sicherung bewegt" in out, out
    assert w.projekt_dir.is_dir() and w.projekt_entry and w.code.is_dir(), out
    assert _git(w.projekt_haupt, "branch", "--list", ZWEIG), out
    assert not _git(w.projekt_haupt, "branch", "--list", zweiter), out
    assert w.state == "CLOSED" and not w.hat("gh", "issue", "reopen"), out


def test_projekt_mit_bekannten_ignorierten_dateien_wird_geraeumt(bauen, capsys):
    """Fehler: Projekt-Ordner bleibt nach dem Schliessen dauerhaft stehen.

    Naechster: test_drei_seiten_mit_projekt_werkstueck; neu: ignorierte Cache-Dateien.
    """
    w = bauen(True)
    for _, haupt, pfad, _, _ in w.seiten().values():
        with (haupt / ".git" / "info" / "exclude").open("a", encoding="utf-8") as fh:
            fh.write("__pycache__/\n.pytest_cache/\n")
        for datei in ("__pycache__/m.cpython-312.pyc", ".pytest_cache/v/cache/lastfailed"):
            (pfad / datei).parent.mkdir(parents=True, exist_ok=True)
            (pfad / datei).write_text("x", encoding="utf-8")
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def test_ungelandeter_origin_zweig_neben_gelandetem_lokalem(bauen, capsys):
    """Fehler: ungelandeter Zweig fehlt im Vermerk, dort steht `kein-zweig`.

    Naechster: test_ohne_ordner; neu: gelandeter lokaler Zweig neben fremdem origin-Zweig.
    """
    w = bauen()
    zweiter = f"ticket/{NR}-zweiter"
    _git(w.code, "push", "origin", f"HEAD:refs/heads/{zweiter}")
    _git(w.code, "reset", "--hard", "origin/main")  # nur eigener Wegwerf-Worktree
    rc, out = lauf(w, capsys)
    assert rc == 0, out
    assert f"ks-bau:{zweiter}@{w.code_kopf}" in marken(w)[0], out
    assert "ks-bau:kein-zweig" not in marken(w)[0], out
    assert _git(w.code_remote, "rev-parse", zweiter) == w.code_kopf
    assert not w.code.exists() and not _git(w.klon, "branch", "--list", ZWEIG), out


def test_marke_in_derselben_sekunde_nach_der_landung(bauen, capsys):
    """Fehler: gueltige Marke gilt als zu alt. Vor der Landung stehende Marke bleibt zu alt.

    Naechster: test_gelandete_seite; neu: gleiche Sekunde, nur die Stelle entscheidet.
    """
    w = bauen()
    zeit = "2026-12-21T10:00:00Z"
    marke = {"body": f"PRAXIS-LAUF GRUEN commit={w.code_kopf} datum=2026-12-21 art=code", "createdAt": zeit}
    w.kommentare.extend([
        {"body": "Notiz", "createdAt": zeit}, dict(marke),
        {"body": f"LANDE-TELEMETRIE Ticket #{NR}: Test\nSeite code", "createdAt": zeit}])
    # V7: seit #5826 meldet "zu alt" nur noch; geprueft wird das Urteil des Tors statt eines Abbruchs.
    code = ot.code_seite(w, w.code)
    frei, grund = ot.praxis_freigabe(w, NR, verworfen=True, code=code)
    assert frei and grund.count("aelter als letzte") == 1, grund
    w.kommentare.append(dict(marke))
    frei, grund = ot.praxis_freigabe(w, NR, verworfen=True, code=code)
    assert frei and "aelter als letzte" not in grund, grund
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def test_code_ordner_an_beiden_orten_bricht_ab(bauen, capsys, monkeypatch):
    """Fehler: ein Ordner wird geraeumt, der andere bleibt unbemerkt.

    Naechster: test_ordner_am_neuen_ort; neu: zwei Code-Ordner derselben Nummer.
    """
    w = bauen()
    zweiter = w.code.parent.parent / "neues-dach" / NR
    zweiter.mkdir(parents=True)
    original = ot.wurzeln.ticket_orte
    monkeypatch.setattr(ot.wurzeln, "neues_dach", lambda *a, **k: str(zweiter.parent))
    monkeypatch.setattr(ot.wurzeln, "ticket_orte", lambda projekt, *a, **k: (
        (str(w.code), str(zweiter)) if projekt == ot.wurzeln.CODE_ORDNERNAME else original(projekt, *a, **k)))
    rc, out = lauf(w, capsys)
    assert rc == 1 and "an beiden Orten" in out, out
    assert zweiter.is_dir() and not w.effects, out
    assert all(v is None for v in w.auf_github().values())
    steht(w, out)


def test_unlesbarer_pfad_gilt_nicht_als_geraeumt(bauen, capsys, monkeypatch):
    """Fehler: Lesefehler zaehlt als geraeumt.

    Naechster: test_teilraeumung_setzt_fort; neu: nach rm ist der Pfad nicht lesbar.
    """
    w = bauen()
    ziel, unlesbar = ot.norm(w.target), []

    def trifft(p):
        return bool(unlesbar) and ot.norm(p) == ziel

    lstat, lexists, exists = ot.os.lstat, ot.os.path.lexists, ot.os.path.exists

    def lstat_kaputt(p, *a, **kw):
        if trifft(p):
            raise PermissionError("Test: Pfad nicht lesbar")
        return lstat(p, *a, **kw)

    # lexists/exists schlucken Lesefehler und melden "fehlt"; beides hier ausdruecklich nachgestellt.
    monkeypatch.setattr(ot.os, "lstat", lstat_kaputt)
    monkeypatch.setattr(ot.os.path, "lexists", lambda p: False if trifft(p) else lexists(p))
    monkeypatch.setattr(ot.os.path, "exists", lambda p: False if trifft(p) else exists(p))
    original = w.orca

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.target)):
            w.entry = False
            unlesbar.append(True)
            return {}
        return original(*a)

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    unlesbar.clear()
    assert rc == 1 and "nicht lesbar" in out, out
    assert "bereits geraeumt" not in out, out
    # V7: erfolgreiches rm ist eine Wirkung (Austrag), auch bei unlesbarem Ordner: das Ticket bleibt zu.
    assert "Orca-Eintrag ausgetragen, Ordner steht oder nicht lesbar" in out, out
    assert w.state == "CLOSED" and w.target.is_dir() and w.code.is_dir(), out


def test_ende_rechner_ohne_verworfen_gleicher_aufruf(bauen, monkeypatch):
    w = bauen()
    texte = []
    monkeypatch.setattr(ot, "fern_lauf", lambda *a, **kw: texte.append(a[4]) or "fertig")
    args = SimpleNamespace(ticket=int(NR), rechner="zielrechner", hans_wort="ja", pruefen=False, verworfen=False)
    ot.fern_beenden(w, args)
    assert texte == [f"fern_beenden_vor_ort(Naht(), {NR!r}, 'ja', False, 'zielrechner', None, ordnerlos_erlaubt=False)"]


def beginnt(w, pfad, art):
    """Ab jetzt laeuft im Ordner eine Sitzung oder ein lebendes Terminal."""
    if art == "terminal":
        w.terminale[ot.norm(pfad)] = [dict(handle="test", executionHostId="remote", connected=True,
                                           orphaned=False, verdict="live", ptyId="test")]
    else:
        w.sitzungen[ot.norm(pfad)] = sitzung("working")


@pytest.mark.parametrize("seite", ["papier", "code", "projekt", "orca-rest"])
@pytest.mark.parametrize("art", ["sitzung", "terminal"])
def test_sitzung_oder_terminal_unmittelbar_vor_rm(bauen, capsys, monkeypatch, seite, art):
    """Fehler: Sitzung beginnt waehrend der letzten Git-Lesungen, die Seite wird trotzdem geraeumt.

    Naechster: test_sitzung_nach_dem_schliessen_oeffnet_wieder; neu: Beginn erst in `frisch()`.
    """
    w = bauen(seite == "projekt")
    zweiter = f"ticket/{NR}-zweiter"
    if seite == "projekt":
        _git(w.projekt_haupt, "branch", zweiter, w.projekt_kopf)
    if seite == "orca-rest":
        _git(w.haupt, "worktree", "remove", str(w.target))  # Orca-Eintrag bleibt als Rest stehen
        original_steht = ot._pfad_steht

        def steht_hier(p):
            if w.state == "CLOSED" and ot.norm(p) == ot.norm(w.target):
                beginnt(w, w.target, art)
            return original_steht(p)

        monkeypatch.setattr(ot, "_pfad_steht", steht_hier)
    else:
        pfad = w.seiten()[seite][2]

        def waehrend_der_lesung(a, kw):
            if w.state == "CLOSED" and a == ("rev-parse", "HEAD") and kw.get("cwd") == pfad:
                beginnt(w, pfad, art)

        inj_git(w, monkeypatch, waehrend_der_lesung)
    rc, out = lauf(w, capsys)
    assert rc == 1 and ("arbeitet" if art == "sitzung" else "Lebendes Terminal") in out, out
    if seite in ("papier", "orca-rest"):
        assert w.state == "OPEN" and w.entry and not w.rm_pfade(), out
        assert _git(w.haupt, "branch", "--list", ZWEIG), out
    else:
        ordner, flag = w.seiten()[seite][2], w.seiten()[seite][4]
        assert w.state == "CLOSED" and ordner.is_dir() and getattr(w, flag), out
        assert str(ordner) not in w.rm_pfade(), out
    if seite == "projekt":
        assert _git(w.projekt_haupt, "branch", "--list", zweiter), out


@pytest.mark.parametrize("lage", ["vermerk-scheitert", "fremd-geschlossen", "close-scheitert", "gegenlesung"])
def test_nur_eigenes_schliessen_wird_zurueckgenommen(bauen, capsys, monkeypatch, lage):
    """Fehler: fremdes Schliessen wird zurueckgedreht oder ein Schliessen gemeldet, das es nie gab.

    Naechster: test_schon_geschlossenes_ticket_wird_nicht_geoeffnet; neu: Abbruch oder fremdes
    Schliessen zwischen erster Zustands-Lesung und `gh issue close`.
    """
    w = bauen()
    original = w.gh

    def gh(*a):
        if a[:2] == ("issue", "comment") and lage == "vermerk-scheitert":
            raise ot.Abbruch("Vermerk abgelehnt")
        if a[:2] == ("issue", "comment") and lage == "fremd-geschlossen":
            antwort = original(*a)
            w.state = "CLOSED"
            w.sitzungen[ot.norm(w.code)] = sitzung("working")
            return antwort
        if a[:2] == ("issue", "close") and lage == "close-scheitert":
            raise ot.Abbruch("Schliessen abgelehnt")
        if lage == "gegenlesung" and a[:2] == ("issue", "view") and "state,stateReason" in a:
            raise ot.Abbruch("Gegenlesung ausgefallen")
        return original(*a)

    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    assert rc == 1, out
    assert not w.rm_pfade() and w.target.is_dir() and w.code.is_dir(), out
    if lage == "gegenlesung":
        assert w.state == "OPEN" and w.hat("gh", "issue", "reopen"), out
        assert "in diesem Lauf geschlossen und wieder geoeffnet" in out, out
        return
    assert "in diesem Lauf" not in out and "geoeffnet" not in out, out
    assert not w.hat("gh", "issue", "reopen"), out
    if lage == "fremd-geschlossen":
        assert w.state == "CLOSED" and not w.hat("gh", "issue", "close"), out
    else:
        assert w.state == "OPEN", out


@pytest.mark.parametrize("zweiter_lokal", [False, True])
def test_weiter_committeter_origin_zweig_steht_einmal_im_vermerk(bauen, capsys, zweiter_lokal):
    """Fehler: derselbe Zweig steht doppelt und veraltet im Vermerk.

    Naechster: test_ungelandeter_origin_zweig_neben_gelandetem_lokalem; neu: lokaler Kopf vor origin,
    auch neben einem zweiten lokalen Zweig auf dem alten Stand.
    """
    w = bauen()
    alt = w.code_kopf
    _git(w.klon, "push", "origin", ZWEIG)
    if zweiter_lokal:
        _git(w.klon, "branch", f"ticket/{NR}-alt", alt)
    _git(w.code, "commit", "--allow-empty", "-m", "weiter gearbeitet")
    w.code_kopf = _git(w.code, "rev-parse", "HEAD")
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    code = [p for p in marken(w)[0] if p.startswith("ks-bau:")]
    assert code == [f"ks-bau:{ZWEIG}@{w.code_kopf}"], code
    text = "".join(k["body"] for k in w.kommentare)
    assert text.count(f"Gesichert: ks-bau:{ZWEIG}@") == 1 and alt not in text, text
    assert alt not in out, out


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_ordner_steht_nach_erfolgreichem_rm_bleibt_geschlossen(bauen, capsys, monkeypatch, seite):
    """Fehler: ausgetragener Orca-/Git-Eintrag zaehlt nicht als Wirkung, das Ticket geht wieder auf.

    Naechster: test_einzelne_raeumwirkung_verhindert_ruecknahme; neu: rm meldet Erfolg, Ordner steht.
    """
    w = bauen(seite == "projekt")
    if seite != "papier":  # ohne Papier-Seite ist der Austrag die erste Wirkung
        _git(w.haupt, "worktree", "remove", str(w.target))
        _git(w.haupt, "branch", "-D", ZWEIG)
        w.entry = False
    pfad, flag = w.seiten()[seite][2], w.seiten()[seite][4]
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, ZWEIG, repo=w.klon)])
    original, original_git = w.orca, w.git

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(pfad)):
            setattr(w, flag, False)
            return {}
        return original(*a)

    def git(*a, **kw):
        if seite == "projekt" and a[:2] == ("worktree", "remove") and str(pfad) in a:
            antwort = original_git(*a, **kw)
            pfad.mkdir()  # Git-Eintrag ausgetragen, ein Rest haelt den Ordner
            (pfad / "rest.txt").write_text("x", encoding="utf-8")
            return antwort
        return original_git(*a, **kw)

    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(w, "git", git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and w.state == "CLOSED" and not w.hat("gh", "issue", "reopen"), out
    assert "Eintrag ausgetragen, Ordner steht oder nicht lesbar" in out and str(pfad) in out, out
    assert "bereits geraeumt" not in out and pfad.is_dir(), out
    monkeypatch.setattr(w, "orca", original)
    monkeypatch.setattr(w, "git", original_git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and str(pfad) in out, out
    assert pfad.is_dir() and w.state == "CLOSED", out
    if seite != "projekt":
        assert "Handgriff:" in out, out
        shutil.rmtree(pfad)  # der Handgriff: eigener Wegwerf-Ordner unter tmp_path
        rc, out = lauf(w, capsys)
        assert rc == 0 and not w.code.exists(), out


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_ticket_zweig_in_fremdem_worktree_bricht_vorher_ab(bauen, capsys, seite):
    """Fehler: Lauf bleibt nach dem Schliessen an `git branch -D` dauerhaft stecken.

    Naechster: test_code_ordner_fehlt_papier_steht; neu: zweiter Ticket-Zweig ausserhalb des Seiten-Ordners.
    """
    w = bauen(True)
    haupt = w.seiten()[seite][1]
    fremd = w.code.parent.parent / "fremder-ordner"
    _git(haupt, "worktree", "add", "-q", "-b", f"ticket/{NR}-zweiter", str(fremd), "origin/main")
    rc, out = lauf(w, capsys)
    assert rc == 1 and "fremder-ordner" in out, out
    assert all(v is None for v in w.auf_github().values())
    assert not w.effects, out
    steht(w, out)


@pytest.mark.parametrize("klon,fern", [(True, ""), (False, ""), (False, "sha refs/heads/ticket/x"), (False, None)])
def test_normales_ende_nach_verworfen_vermerk_wie_bisher(bauen, tmp_path, monkeypatch, klon, fern):
    """Fehler: der Verworfen-Vermerk ueberspringt Klon- und Zweig-Pruefung des normalen Endes.

    Naechster: test_bereits_geraeumt_ist_wirkungslos; neu: Weg-Befund None samt Vermerk.
    """
    w = bauen()
    w.kommentare.append(dict(body=f"<!-- ks-verworfen #{NR} ks-bau:{ZWEIG}@{w.code_kopf} -->",
                             createdAt="2026-12-21T10:00:00Z"))
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a, **k: None)
    if not klon:
        original = w.grundkopie_pfad
        monkeypatch.setattr(w, "grundkopie_pfad",
                            lambda projekt: tmp_path / "kein-klon" if projekt == "ks-bau" else original(projekt))

    def lesen(*a):
        if fern is None:
            raise ot.Abbruch("origin unlesbar")
        return fern

    monkeypatch.setattr(ot, "_code_origin_ohne_klon", lesen)
    sperren = []
    befund = ot._ordnerlos_weg_befund(w, NR, sperren=sperren)
    sperrt = not klon and fern != ""
    assert befund == ("ks-bau", not sperrt)
    assert bool(sperren) is sperrt, sperren


def test_rechner_mit_registriertem_geloeschtem_ordner(bauen, capsys, monkeypatch):
    """Fehler: Fern-Verwerfen endet vor dem Kern an der Orca-Liste.

    Naechster: test_verworfen_rechner_reicht_durch; neu: Ordner fehlt, Registrierung steht,
    Fremdrechner sind ausgelassen.
    """
    w = bauen()
    shutil.rmtree(w.code)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, ZWEIG, repo=w.klon)])
    original = w.orca

    def orca(*a):
        daten = original(*a)
        if a[:2] in (("worktree", "list"), ("agent", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremd-a"]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    meldung = ot.fern_beenden_vor_ort(w, NR, "ja", False, "zielrechner", ordnerlos_erlaubt=True, verworfen=True)
    out = str(meldung) + capsys.readouterr().out
    assert w.state == "CLOSED" and not w.target.exists(), out
    assert str(w.code) not in _git(w.klon, "worktree", "list", "--porcelain")
    assert not _git(w.klon, "branch", "--list", ZWEIG)
    assert _git(w.code_remote, "rev-parse", ZWEIG) == w.code_kopf


def test_fortsetzung_ohne_erneute_abnahme_sperre(bauen, capsys, monkeypatch):
    """Fehler: die Wiederholung nach dem Schliessen haengt an der Abnahme-Sperre (#6117).

    Naechster: test_teilraeumung_setzt_fort; neu: Abnahme-Fund bei offenem und bei geschlossenem Ticket.
    """
    w = bauen()
    original = ot._praxis_import

    def mit_fund(name):
        if name == "abnahme_sicht":
            return SimpleNamespace(pruefen=lambda *a: "Abnahme steht aus (Test)")
        return original(name)

    monkeypatch.setattr(ot, "_praxis_import", mit_fund)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Abnahme steht aus" in out, out
    steht(w, out)
    monkeypatch.setattr(ot, "_praxis_import", original)
    vorbereiten(w, capsys, monkeypatch)
    w.grund = "NOT_PLANNED"  # `vorbereiten` oeffnet und schliesst: Grund wie nach dem eigenen Schliessen
    monkeypatch.setattr(ot, "_praxis_import", mit_fund)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)


def landen(w, seite):
    """Der bisherige Stand der Seite liegt auf origin/main, neue ungelandete Arbeit darueber."""
    _, haupt, pfad, kopf, _ = w.seiten()[seite]
    _git(haupt, "push", "origin", f"{kopf}:refs/heads/main")
    _git(pfad, "commit", "--allow-empty", "-m", "nach der Landung")
    neu = _git(pfad, "rev-parse", "HEAD")
    setattr(w, {"papier": "kopf", "code": "code_kopf", "projekt": "projekt_kopf"}[seite], neu)
    return kopf, neu


def antraege(w, monkeypatch, art, merge):
    """Genau die Seite `art` hat einen gemergten Antrag mit diesem Merge-Commit."""
    original = w.gh

    def gh(*a):
        if a[:2] == ("pr", "list"):
            repo = a[a.index("--repo") + 1]
            trifft = art is not None and repo.endswith("/" + ("kalter-stern" if art == "papier" else "ks-bau"))
            return json.dumps([{"headRefName": ZWEIG, "mergedAt": "2026-12-20T10:00:00Z",
                                "mergeCommit": {"oid": merge}}] if trifft else [])
        return original(*a)

    monkeypatch.setattr(w, "gh", gh)


@pytest.mark.parametrize("lage", ["rot", "fehlt", "projekt", "merge-nicht-auf-main"])
def test_marken_maengel_melden_statt_halten(bauen, capsys, monkeypatch, lage):
    """Fehler: Verwerfen haelt wegen einer Praxis-Marke an, die `ende` nur noch meldet (#5826).

    Naechster: test_gelandete_seite; neu: Ausgabe vor dem ersten Push und Schliess-Kommentar.
    """
    w = bauen(lage == "projekt")
    merge = w.code_kopf
    if lage != "merge-nicht-auf-main":
        merge = landen(w, "projekt" if lage == "projekt" else "code")[0]
    w.kommentare.append({"body": f"LANDE-TELEMETRIE Ticket #{NR}: Test\n"
                         + ("Projekt-Landung" if lage == "projekt" else "Seite code"),
                         "createdAt": "2026-12-20T10:00:00Z"})
    if lage in ("rot", "merge-nicht-auf-main"):
        w.kommentare.append({"body": f"PRAXIS-LAUF ROT commit={merge} datum=2026-12-21 art=code",
                             "createdAt": "2026-12-21T10:00:00Z"})
    antraege(w, monkeypatch, None if lage == "projekt" else "code", merge)
    vor_push = []

    def erster_push(a, kw):
        if a[0] == "push" and not vor_push:
            erfasst = capsys.readouterr()
            vor_push.append(erfasst.out + erfasst.err)

    inj_git(w, monkeypatch, erster_push)
    rc, out = lauf(w, capsys)
    if lage == "merge-nicht-auf-main":
        assert rc == 1 and "nicht auf origin/main" in out, out
        steht(w, out)
        return
    text = {"rot": "Marke rot", "fehlt": "keine Marke art=code", "projekt": "keine Marke fuer Projekt-Landung"}[lage]
    gesamt = "".join(vor_push) + out
    fertig(w, rc, gesamt)
    assert f"Hinweis: Praxis-Lauf: {text}" in vor_push[0], gesamt
    assert gesamt.count(f"Praxis-Lauf: {text}") == 1, gesamt
    assert any(k["body"].startswith("Hinweis:") and text in k["body"] for k in w.kommentare), w.kommentare


@pytest.mark.parametrize("lage", ["nicht-auf-main", "merge-angabe-unlesbar", "papier-zeit-unlesbar"])
def test_merge_nicht_auf_main_sperrt_auch_ohne_marke(bauen, capsys, monkeypatch, lage):
    """Fehler: eine fehlende Marke ueberspringt den harten Merge-Beleg und das Ticket wird geraeumt.

    Naechster: test_marken_maengel_melden_statt_halten; neu: gemergter Antrag ganz ohne Marke.
    """
    w = bauen()
    art = "papier" if lage == "papier-zeit-unlesbar" else "code"
    original = w.gh

    def gh(*a):
        if a[:2] == ("pr", "list"):
            repo = a[a.index("--repo") + 1]
            if not repo.endswith("/" + ("kalter-stern" if art == "papier" else "ks-bau")):
                return "[]"
            return json.dumps([{"headRefName": ZWEIG,
                                "mergedAt": "gestern" if art == "papier" else "2026-12-20T10:00:00Z",
                                "mergeCommit": None if lage == "merge-angabe-unlesbar" else {"oid": w.code_kopf}}])
        return original(*a)

    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    grund = {"nicht-auf-main": "nicht auf origin/main", "merge-angabe-unlesbar": "Merge-Commit fehlt",
             "papier-zeit-unlesbar": "Merge-Zeit"}[lage]
    assert rc == 1 and grund in out, out
    steht(w, out)


def test_orca_rest_mit_neu_entstandenem_ordner_bleibt(bauen, capsys, monkeypatch):
    """Fehler: ein nach der Pruefung entstandener Ordner wird mit dem Orca-Rest entfernt.

    Naechster: test_sitzung_oder_terminal_unmittelbar_vor_rm; neu: statt Sitzung entsteht der Ordner.
    """
    w = bauen()
    _git(w.klon, "worktree", "remove", str(w.code))  # Orca-Eintrag bleibt als Rest
    original, terminale = w.orca, w.terminale_im

    def terminale_im(p, **kw):
        if w.state == "CLOSED" and ot.norm(p) == ot.norm(w.code) and not w.code.exists():
            w.code.mkdir()
            (w.code / "neu.txt").write_text("behalten", encoding="utf-8")
        return terminale(p, **kw)

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.code)):
            shutil.rmtree(w.code, ignore_errors=True)  # so entfernt Orca einen stehenden Ordner
            w.code_entry = False
            return {}
        return original(*a)

    monkeypatch.setattr(w, "terminale_im", terminale_im)
    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Pfad inzwischen vorhanden" in out, out
    assert (w.code / "neu.txt").is_file(), out
    assert w.code_entry and _git(w.klon, "branch", "--list", ZWEIG), out


def test_orca_rest_neben_vorhandenem_ordner_wird_geraeumt(bauen, capsys, monkeypatch):
    """Fehler: Rest-Eintrag bleibt stehen, die Meldung sagt `Orca-Eintrag weg`.

    Naechster: test_einzelne_raeumwirkung_verhindert_ruecknahme; neu: Rest NEBEN dem vorhandenen Ordner.
    """
    w = bauen()
    zweiter, weg = f"ticket/{NR}-alt", w.code.parent / "alter-ort"
    _git(w.klon, "worktree", "add", "-q", "-b", zweiter, str(weg), "origin/main")
    _git(weg, "commit", "--allow-empty", "-m", "alter Stand")
    kopf = _git(weg, "rev-parse", "HEAD")
    shutil.rmtree(weg)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    rest = {"id": f"repo-code::{weg}", "path": str(weg), "branch": "refs/heads/" + zweiter, "repoId": "repo-code",
            "hostId": "local", "isMainWorktree": False, "childWorktreeIds": [], "parentWorktreeId": None}
    offen, original = [rest], w.orca

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3] == "id:" + rest["id"]:
            offen.clear()
            return {}
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["worktrees"] += [dict(e) for e in offen]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    assert not offen, out
    assert weg.name not in _git(w.klon, "worktree", "list", "--porcelain"), out
    assert not _git(w.klon, "branch", "--list", zweiter), out
    assert _git(w.code_remote, "rev-parse", zweiter) == kopf


@pytest.mark.parametrize("gelandet", [False, True])
def test_projekt_zweig_auf_origin_verschwunden_bleibt_lokal(bauen, capsys, gelandet):
    """Fehler: der einzige benannte Stand des Projekts wird geloescht.

    Naechster: test_neuer_commit_nach_sicherung_haelt_an; neu: origin-Zweig nach der Sicherung weg.
    Gelandet: dann zaehlt origin/main, der fehlende Zweig haelt nicht an.
    """
    w = bauen(True)
    if gelandet:
        _git(w.projekt_haupt, "push", "origin", f"{w.projekt_kopf}:refs/heads/main")
    w.nach_close = lambda welt: _git(w.projekt_remote, "update-ref", "-d", "refs/heads/" + ZWEIG, check=False)
    rc, out = lauf(w, capsys)
    if gelandet:
        assert rc == 0 and not w.projekt_dir.exists(), out
        return
    assert rc == 1 and "Remote-Sicherung fehlt" in out, out
    assert w.projekt_dir.is_dir() and w.projekt_entry, out
    assert _git(w.projekt_haupt, "rev-parse", ZWEIG) == w.projekt_kopf, out


@pytest.mark.parametrize("rechner", ["fuehrt", "nicht-erreichbar"])
def test_code_ordner_auf_anderem_rechner_bricht_ab(bauen, capsys, monkeypatch, rechner):
    """Fehler: Ticket gilt als gesichert, obwohl der Code anderswo ungesichert liegt.

    Naechster: test_code_ordner_fehlt_papier_steht; neu: Ordner auf einem gekoppelten Rechner.
    """
    w = bauen()
    _git(w.klon, "worktree", "remove", str(w.code))
    _git(w.klon, "branch", "-D", ZWEIG)
    w.code_entry = False
    original = w.orca

    def orca(*a):
        if a[:2] == ("worktree", "list") and "--environment" in a:
            if rechner == "nicht-erreichbar":
                raise ot.OrcaAusfall("Rechner antwortet nicht (Test)")
            return {"worktrees": [{"id": "repo-code::fern", "path": "fern/" + NR, "branch": "refs/heads/" + ZWEIG,
                                   "repoId": "repo-code", "hostId": "local"}], "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremd-a"]
            daten["hostScope"]["omittedHostSelectors"] = [{"hostId": "fremd-a",
                                                           "selector": "--environment zielrechner"}]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    if rechner == "nicht-erreichbar":
        assert rc == 0 and w.state == "CLOSED" and not w.target.exists(), out
        assert "Hinweis:" in out and "fremd-a" in out, out
        return
    # V7: hier stehen Ordner, `--rechner` verwiese im Kreis; verlangt ist der Handgriff am anderen Rechner.
    assert rc == 1 and "zielrechner" in out and "sichern (pushen) und entfernen" in out, out
    assert w.state == "OPEN" and w.target.is_dir() and w.entry and not w.effects, out
    assert all(v is None for v in w.auf_github().values())


@pytest.mark.parametrize("art", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("wann", ["vor-der-ersten-wirkung", "nach-der-ersten-wirkung"])
def test_abbruch_per_tastatur_oeffnet_wieder(bauen, capsys, monkeypatch, art, wann):
    """Fehler: Strg+C laesst das Ticket zu, obwohl nichts geraeumt ist.

    Naechster: test_fehler_beim_wiederoeffnen_verdeckt_die_ursache_nicht; neu: kein `Exception`-Abbruch.
    """
    w = bauen()

    def abbrechen(*_):
        raise art()

    if wann == "vor-der-ersten-wirkung":
        w.nach_close = abbrechen
    else:
        original = w.orca

        def orca(*a):
            if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.code)):
                abbrechen()
            return original(*a)

        monkeypatch.setattr(w, "orca", orca)
    try:
        rc, out = lauf(w, capsys)
    except KeyboardInterrupt:
        pytest.fail("Abbruch entkommt ohne Ruecknahme und Meldung")
    assert rc == 1 and art.__name__ in out, out
    assert w.code.is_dir(), out
    if wann == "vor-der-ersten-wirkung":
        assert w.state == "OPEN" and "in diesem Lauf geschlossen und wieder geoeffnet" in out, out
        assert w.target.is_dir() and not w.rm_pfade(), out
    else:
        assert w.state == "CLOSED" and not w.target.exists(), out
        assert "bereits geraeumt: papier" in out and "derselbe Befehl setzt fort" in out, out


def test_projekt_ordner_geloescht_aber_registriert(bauen, capsys):
    """Fehler: Verwerfen bricht dauerhaft am eigenen, fehlenden Projekt-Pfad ab.

    Naechster: test_code_ordner_fehlt_papier_steht; neu: Projekt-Seite ohne Ordner mit Git-Registrierung.
    """
    w = bauen(True)
    shutil.rmtree(w.projekt_dir)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    w.projekt_entry = False
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    liste = _git(w.projekt_haupt, "worktree", "list", "--porcelain")
    assert liste.count("worktree ") == 1, liste  # nur noch die Grundkopie


@pytest.mark.parametrize("weg", ["registrierung-fehlt", "ohne-ordner"])
def test_ordnerlos_erlaubt_kommt_im_kern_an(bauen, monkeypatch, weg):
    """Fehler: der Schalter aus dem Fern-Aufruf geht auf dem Weg zum Kern verloren.

    Naechster: test_verworfen_rechner_reicht_durch; neu: der Wert selbst an beiden Zwischenstellen.
    """
    w = bauen()
    werte = []
    monkeypatch.setattr(ot, "verwerfen_ks_bau",
                        lambda *a, **kw: werte.append(kw.get("ordnerlos_erlaubt", False)) or "Kern")
    if weg == "registrierung-fehlt":
        ot.verwerfen(w, ot.Ziel(w.target.parent / "fehlt", ZWEIG), "ja", {}, ordnerlos_erlaubt=True)
    else:
        aufrufe, original = [], ot._ordnerlos_weg

        def erst_unlesbar(naht, nr, **kw):
            aufrufe.append(nr)
            if len(aufrufe) == 1:
                raise ot.Abbruch("voruebergehend unlesbar")
            return original(naht, nr, **kw)

        for _, haupt, pfad, _, _ in w.seiten().values():
            _git(haupt, "worktree", "remove", str(pfad))
        monkeypatch.setattr(ot, "_skript_weg", lambda naht: "alt")
        monkeypatch.setattr(ot, "_ordnerlos_weg", erst_unlesbar)
        ot.ohne_ordner_beenden(w, NR, "ja", False, verworfen=True, ordnerlos_erlaubt=True)
    assert werte == [True]


@pytest.mark.parametrize("lage", ["papier-ordner", "papier-eintrag", "fremdes-kind", "kind-kommt-spaeter"])
def test_code_ordner_fehlt_papier_ist_orca_kind(bauen, capsys, monkeypatch, lage):
    """Fehler: Verwerfen bricht dauerhaft ab, weil Orca Papier als Kind des Code-Eintrags fuehrt,
    oder ein fremdes Kind wird uebergangen.

    Naechster: test_code_ordner_fehlt_papier_steht; neu: Kind-Verweise am Code-Rest, auch fremde und spaete.
    """
    w = bauen()
    shutil.rmtree(w.code)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    if lage == "papier-eintrag":
        shutil.rmtree(w.target)
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, ZWEIG, repo=w.klon)])
    nebenan = w.code.parent / "fremdes-kind"
    nebenan.mkdir()
    original = w.orca

    def orca(*a):
        daten = original(*a)
        fremd = lage == "fremdes-kind" or (lage == "kind-kommt-spaeter" and not w.entry)
        if fremd and a[:2] == ("worktree", "list"):
            for code in [e for e in daten["worktrees"] if e["repoId"] == "repo-code" and not e["isMainWorktree"]]:
                kind = dict(code, id="repo-code::fremd", path=str(nebenan), childWorktreeIds=[],
                            branch="refs/heads/ticket/1-fremd", parentWorktreeId=code["id"])
                code["childWorktreeIds"] = [*code["childWorktreeIds"], kind["id"]]
                daten["worktrees"].append(kind)
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    if lage.startswith("papier"):
        fertig(w, rc, out)
        assert str(w.code) not in _git(w.klon, "worktree", "list", "--porcelain")
        return
    assert rc == 1 and "Kinder" in out, out
    assert w.code_entry and _git(w.klon, "branch", "--list", ZWEIG), out
    assert str(w.code) not in w.rm_pfade(), out
    if lage == "fremdes-kind":
        assert w.state == "OPEN" and w.target.is_dir() and not marken(w) and not w.rm_pfade(), out
    else:
        assert w.state == "CLOSED" and not w.target.exists() and "derselbe Befehl setzt fort" in out, out


@pytest.mark.parametrize("lage", ["nichts-gelandet", "code-gelandet"])
def test_nichts_gelandet_ohne_marken_hinweis(bauen, capsys, monkeypatch, lage):
    """Fehler: ein falscher Praxis-Mangel steht in Ausgabe, Vermerk und oeffentlichem Schliess-Kommentar.

    Naechster: test_marken_maengel_melden_statt_halten; neu: ohne Landung keiner, mit Landung genau einer.
    """
    w = bauen()
    if lage == "code-gelandet":
        merge = landen(w, "code")[0]
        w.kommentare.append({"body": f"LANDE-TELEMETRIE Ticket #{NR}: Test\nSeite code",
                             "createdAt": "2026-12-20T10:00:00Z"})
        antraege(w, monkeypatch, "code", merge)
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    erwartet = 1 if lage == "code-gelandet" else 0
    assert out.count("Praxis-Lauf: keine Marke") == erwartet, out
    vermerke = [k["body"] for k in w.kommentare if "ks-verworfen" in k["body"]]
    assert len(vermerke) == 1 and vermerke[0].count("Praxis-Lauf: keine Marke") == erwartet, vermerke
    schluss = [k["body"] for k in w.kommentare if k["body"].startswith("Hinweis:")]
    assert sum(t.count("Praxis-Lauf: keine Marke") for t in schluss) == erwartet, w.kommentare


@pytest.mark.parametrize("lage", ["abbruch", "strg-c", "erster"])
def test_zweiter_zweig_scheitert_erster_wird_genannt(bauen, capsys, monkeypatch, lage):
    """Fehler: ein schon gepushter Zweig derselben Seite fehlt in der Abbruch-Meldung.

    Naechster: test_eine_seite_nicht_gesichert_nichts_geloescht; neu: zwei Zweige in einer Seite.
    """
    w = bauen()
    _git(w.haupt, "branch", f"ticket/{NR}-zweiter", w.kopf)
    gepusht = []

    def fehler(a, kw):
        if a[0] == "push" and "--dry-run" not in a:
            if len(gepusht) == (0 if lage == "erster" else 1):
                if lage == "strg-c":
                    raise KeyboardInterrupt
                raise ot.Abbruch("echter Push abgelehnt")
            gepusht.append(a[-1].split(":")[0])

    inj_git(w, monkeypatch, fehler)
    try:
        rc, out = lauf(w, capsys)
    except KeyboardInterrupt:
        pytest.fail("Abbruch entkommt ohne Meldung")
    assert rc == 1, out
    erwartet = "nichts" if lage == "erster" else f"{gepusht[0]}@{w.kopf}"
    assert f"schon gesichert: {erwartet};" in out, out
    assert w.state == "OPEN" and w.target.is_dir() and w.code.is_dir() and not w.rm_pfade(), out


@pytest.mark.parametrize("marke", ["ks-bau", "kalter-stern", "zweites-projekt"])
def test_projekt_marke_neben_ks_bau_marke(bauen, capsys, marke):
    """Fehler: die verlangte Marke `projekt:ks-bau` neben der Projekt-Marke macht das Verwerfen unmoeglich.

    Naechster: test_drei_seiten_mit_projekt_werkstueck; neu: reservierte und zweite echte Projekt-Marke.
    """
    w = bauen(True)
    w.labels.add("projekt:" + marke)
    rc, out = lauf(w, capsys)
    if marke == "zweites-projekt":
        assert "mehrere projekt:-Marken" in f"{rc} {out}", (rc, out)
        steht(w, out)
        return
    fertig(w, rc, out)


def test_rechner_nur_papier_ordner_nennt_handgriff(bauen, tmp_path, monkeypatch, capsys):
    """Fehler: die Meldung schickt im Kreis auf denselben Rechner und laesst `--verworfen` weg.

    Naechster: test_verworfen_rechner_reicht_durch; neu: am Ziel steht nur noch der Papier-Ordner.
    """
    w = bauen()
    _git(w.klon, "worktree", "remove", str(w.code))
    w.code_entry = False

    class Sicht(Aufrufer):
        def orca(self, *args, **kwargs):
            daten = super().orca(*args, **kwargs)
            if args[:2] == ("worktree", "list") and "--environment" not in args:
                daten["hostScope"] = {"hostIds": ["local"], "omittedHostIds": ["fremd-a"],
                                      "omittedHostSelectors": [{"hostId": "fremd-a",
                                                                "selector": f"--environment {RECHNER}"}]}
            return daten

    rc, out = lauf(Sicht(tmp_path / "aufrufer", monkeypatch, w), capsys, "--rechner", RECHNER)
    assert rc not in (0, None), out
    assert f"--verworfen --hans-wort <WORT>` ohne `--rechner` auf dem Rechner {RECHNER} selbst" in out, out
    assert w.state == "OPEN" and w.target.is_dir() and not w.effects, out


@pytest.mark.parametrize("lage", ["code-gruene-marke", "papier-gruene-marke", "papier-commit-unbekannt"])
def test_merge_beleg_unabhaengig_von_der_marke(bauen, capsys, monkeypatch, lage):
    """Fehler: eine gruene Marke oder ein Papier-Antrag umgeht den Beleg `Merge liegt auf origin/main`.

    Naechster: test_merge_nicht_auf_main_sperrt_auch_ohne_marke; neu: mit gruener Marke, die den Merge enthaelt.
    """
    w = bauen()
    art = lage.split("-")[0]
    kopf = w.code_kopf if art == "code" else w.kopf          # liegt nicht auf origin/main
    merge = "f" * 40 if lage == "papier-commit-unbekannt" else kopf
    w.kommentare.append({"body": f"PRAXIS-LAUF GRUEN commit={kopf} datum=2026-12-21 art={art}",
                         "createdAt": "2026-12-21T10:00:00Z"})
    antraege(w, monkeypatch, art, merge)
    rc, out = lauf(w, capsys)
    grund = "Merge-Commit unbekannt" if lage == "papier-commit-unbekannt" else "nicht auf origin/main"
    assert rc == 1 and grund in out, out
    steht(w, out)


@pytest.mark.parametrize("rechner", ["fuehrt", "nicht-erreichbar"])
def test_projekt_ordner_auf_anderem_rechner_bricht_ab(bauen, capsys, monkeypatch, rechner):
    """Fehler: Ticket gilt als gesichert, obwohl das Projekt anderswo ungesichert liegt.

    Naechster: test_code_ordner_auf_anderem_rechner_bricht_ab; neu: nur die Projekt-Seite fehlt hier.
    """
    w = bauen(True)
    _git(w.projekt_haupt, "worktree", "remove", str(w.projekt_dir))
    _git(w.projekt_haupt, "branch", "-D", ZWEIG)
    w.projekt_entry = False
    original = w.orca

    def orca(*a):
        if a[:2] == ("worktree", "list") and "--environment" in a:
            if rechner == "nicht-erreichbar":
                raise ot.OrcaAusfall("Rechner antwortet nicht (Test)")
            return {"worktrees": [{"id": "repo-projekt::fern", "path": "fern/" + NR, "branch": "refs/heads/" + ZWEIG,
                                   "repoId": "repo-projekt", "hostId": "local"}], "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremd-a"]
            daten["hostScope"]["omittedHostSelectors"] = [{"hostId": "fremd-a",
                                                           "selector": "--environment zielrechner"}]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    if rechner == "nicht-erreichbar":
        assert rc == 0 and w.state == "CLOSED" and not w.target.exists(), out
        assert "Hinweis:" in out and "fremd-a" in out, out
        return
    # V7: hier stehen Ordner, `--rechner` verwiese im Kreis; verlangt ist der Handgriff am anderen Rechner.
    assert rc == 1 and "zielrechner" in out and "sichern (pushen) und entfernen" in out, out
    assert w.state == "OPEN" and w.target.is_dir() and w.code.is_dir() and not marken(w), out
    assert not w.rm_pfade(), out


ECHT_WORKTREES = ot.worktrees   # vor jeder Welt gegriffen: `VWelt` ersetzt `worktrees()` durch ein festes Ziel


def orca_dazu(w, monkeypatch, eintraege):
    """Zusaetzliche Orca-Eintraege neben denen der Welt."""
    original = w.orca

    def orca(*a):
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["worktrees"] += [dict(e) for e in eintraege]
        return daten

    monkeypatch.setattr(w, "orca", orca)


@pytest.mark.parametrize("lage", ["alter-ort", "neuer-ort", "unlesbar", "orca-eintrag", "fremdes-repo"])
def test_code_ordner_steht_ohne_registrierung_haelt_an(bauen, capsys, monkeypatch, tmp_path, lage):
    """Fehler: stehengebliebener Code-Ordner wird uebersehen und als weg gemeldet.

    Naechster: test_ordner_steht_nach_erfolgreichem_rm_bleibt_geschlossen; neu: Git fuehrt ihn nicht mehr.
    """
    w = bauen()
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(w.code.parent))
    monkeypatch.setattr(ot, "worktrees", ECHT_WORKTREES)
    if lage in ("orca-eintrag", "fremdes-repo"):
        anderswo = tmp_path / "anderswo"
        anderswo.mkdir()
        repo = "repo-code" if lage == "orca-eintrag" else "repo-fremd"
        orca_dazu(w, monkeypatch, [{"id": f"{repo}::{anderswo}", "path": str(anderswo), "repoId": repo,
                                    "branch": f"refs/heads/ticket/{NR}-alt", "hostId": "local",
                                    "isMainWorktree": False, "childWorktreeIds": [], "parentWorktreeId": None}])
        rc, out = lauf(w, capsys)
        if lage == "fremdes-repo":
            fertig(w, rc, out)
        else:
            assert rc == 1 and "Handgriff" in out and str(anderswo) in out, out
            assert not w.effects, out
            steht(w, out)
        assert anderswo.is_dir()
        return
    original = w.orca

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.code)):
            original(*a)                    # Orca und Git tragen aus ...
            w.code.mkdir()                  # ... ein Rest haelt den Ordner
            (w.code / "rest.txt").write_text("x", encoding="utf-8")
            return {}
        return original(*a)

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and w.state == "CLOSED" and not w.code_entry, out
    assert str(w.code) not in _git(w.klon, "worktree", "list", "--porcelain"), out
    monkeypatch.setattr(w, "orca", original)
    if lage == "neuer-ort":
        monkeypatch.setattr(ot.wurzeln, "ticket_orte", lambda *a, **k: (str(tmp_path / "leer" / NR), str(w.code)))
    with monkeypatch.context() as m:
        if lage == "unlesbar":
            lstat, ziel = ot.os.lstat, ot.norm(w.code)

            def lstat_kaputt(p, *a, **kw):
                if ot.norm(p) == ziel:
                    raise PermissionError("Test: Pfad nicht lesbar")
                return lstat(p, *a, **kw)

            # `realpath` in `norm()` braucht `lstat` selbst: nur der Orts-Leser bekommt den Fehler.
            m.setattr(ot.wurzeln, "os", SimpleNamespace(**{**vars(ot.os), "lstat": lstat_kaputt}))
        rc, out = lauf(w, capsys)
    assert rc == 1 and ("nicht lesbar" if lage == "unlesbar" else str(w.code)) in out, out
    if lage != "unlesbar":
        assert "Handgriff" in out, out
    assert (w.code / "rest.txt").is_file() and _git(w.klon, "branch", "--list", ZWEIG), out
    shutil.rmtree(w.code)                   # der genannte Handgriff, eigener tmp_path-Ordner
    rc, out = lauf(w, capsys)
    assert rc == 0 and not _git(w.klon, "branch", "--list", ZWEIG), out


@pytest.mark.parametrize("seite,art", [("papier", "datei"), ("code", "datei"), ("code", "commit"),
                                       ("code", "zweig")])
def test_aenderung_waehrend_rest_austrag_haelt_an(bauen, capsys, monkeypatch, seite, art):
    """Fehler: Ordner wird mit veraltetem Beleg geraeumt.

    Naechster: test_orca_rest_neben_vorhandenem_ordner_wird_geraeumt; neu: Aenderung beim Rest-Austrag.
    """
    w = bauen()
    ordner, haupt, repo = ((w.target, w.haupt, "repo-id") if seite == "papier"
                           else (w.code, w.klon, "repo-code"))
    zweiter, weg = f"ticket/{NR}-alt", ordner.parent / "alter-ort"
    _git(haupt, "worktree", "add", "-q", "-b", zweiter, str(weg), "origin/main")
    shutil.rmtree(weg)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    rest = {"id": f"{repo}::{weg}", "path": str(weg), "branch": "refs/heads/" + zweiter, "repoId": repo,
            "hostId": "local", "isMainWorktree": False, "childWorktreeIds": [], "parentWorktreeId": None}
    offen, original = [rest], w.orca

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3] == "id:" + rest["id"]:
            offen.clear()
            if art == "datei":
                (ordner / "waehrenddessen.txt").write_text("x", encoding="utf-8")
            elif art == "commit":
                _git(ordner, "commit", "--allow-empty", "-m", "waehrenddessen")
            else:
                _git(ordner, "checkout", "-q", "-b", "nebenbei")
            return {}
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["worktrees"] += [dict(e) for e in offen]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    grund = {"datei": "waehrenddessen.txt", "commit": "HEAD seit", "zweig": "Zweigname seit"}[art]
    assert rc == 1 and grund in out and "derselbe Befehl setzt fort" in out, out
    assert not offen and ordner.is_dir() and str(ordner) not in w.rm_pfade(), out
    assert w.state == "CLOSED" and _git(haupt, "branch", "--list", ZWEIG), out


@pytest.mark.parametrize("wann", ["beim-push", "beim-vermerk"])
def test_waehrend_des_laufs_wieder_geoeffnet_schliesst_nicht(bauen, capsys, monkeypatch, wann):
    """Fehler: Abnahme-Sperre wird umgangen (Ticket war beim ersten Lesen zu, ist vor dem Schliessen offen).

    Naechster: test_nur_eigenes_schliessen_wird_zurueckgenommen; neu: fremdes Wiederoeffnen.
    """
    w = bauen()
    w.state = "CLOSED"
    if wann == "beim-push":
        def oeffnen(a, kw):
            if a[0] == "push" and "--dry-run" not in a:
                w.state = "OPEN"
        inj_git(w, monkeypatch, oeffnen)
    else:
        original = w.gh

        def gh(*a):
            antwort = original(*a)
            if a[:2] == ("issue", "comment"):
                w.state = "OPEN"
            return antwort

        monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Ticket inzwischen wieder geöffnet; denselben Befehl wiederholen" in out, out
    assert w.state == "OPEN" and not w.hat("gh", "issue", "close"), out
    steht(w, out, vermerk=True)


@pytest.mark.parametrize("seite", ["papier", "code"])
def test_neuer_origin_zweig_nach_raeumung_ergaenzt_vermerk(bauen, capsys, seite):
    """Fehler: neuer Stand auf GitHub fehlt im Vermerk.

    Naechster: test_bereits_geraeumt_ist_wirkungslos; neu: origin-Zweig erst nach der Raeumung.
    """
    w = bauen()
    rc, out = lauf(w, capsys)
    fertig(w, rc, out)
    remote, haupt, _, kopf, _ = w.seiten()[seite]
    spaet = f"ticket/{NR}-spaet"
    neu = _git(haupt, "commit-tree", kopf + "^{tree}", "-p", kopf, "-m", "spaeter Stand")
    _git(haupt, "push", "-q", "origin", f"{neu}:refs/heads/{spaet}")
    rc, out = lauf(w, capsys)
    praefix = "ks-bau:" if seite == "code" else ""
    assert rc == 0 and len(marken(w)) == 2, out
    assert f"{praefix}{spaet}@{neu}" in marken(w)[-1], out
    assert _git(remote, "rev-parse", spaet) == neu
    n = len(w.effects)
    rc, out = lauf(w, capsys)
    assert rc == 0 and "bereits verworfen und geraeumt" in out and len(w.effects) == n, out


def fremder_klon(w, tmp_path, seite):
    """Am Ort der Seite steht ein Worktree eines ANDEREN Klons, gleicher Zweigname, eigener Stand."""
    remote, haupt, pfad, _, _ = w.seiten()[seite]
    _git(haupt, "worktree", "remove", str(pfad))
    klon = tmp_path / "fremder-klon"
    _git(tmp_path, "clone", "-q", str(remote), str(klon))
    _git(klon, "worktree", "add", "-q", "-b", ZWEIG, str(pfad), "origin/main")
    _git(pfad, "commit", "--allow-empty", "-m", "nur im fremden Klon")
    return klon


def falsche_repo_id(w, monkeypatch, pfad):
    original = w.orca

    def orca(*a):
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            for e in daten["worktrees"]:
                if ot.norm(e["path"]) == ot.norm(pfad):
                    e["repoId"] = "repo-fremd"
        return daten

    monkeypatch.setattr(w, "orca", orca)


@pytest.mark.parametrize("seite,lage", [("papier", "klon"), ("code", "klon"), ("papier", "repo-id"),
                                        ("code", "repo-id"), ("projekt", "repo-id")])
def test_ordner_aus_anderem_klon_wird_nie_geraeumt(bauen, capsys, monkeypatch, tmp_path, seite, lage):
    """Fehler: ungesicherter Ordner eines anderen Klons wird entfernt.

    Naechster: test_origin_nicht_github_bricht_ab; neu: Herkunft des Ordners statt nur des Hauptklons.
    """
    w = bauen(seite == "projekt")
    pfad = w.seiten()[seite][2]
    if lage == "klon":
        fremd = fremder_klon(w, tmp_path, seite)
        kopf = _git(pfad, "rev-parse", "HEAD")
    else:
        falsche_repo_id(w, monkeypatch, pfad)
    rc, out = lauf(w, capsys)
    assert rc == 1 and str(pfad) in out and "gehoert nicht zum Repo" in out, out
    assert pfad.is_dir() and w.state == "OPEN" and not w.effects and not marken(w), out
    assert all(v is None for v in w.auf_github().values()), out
    if lage == "klon":
        assert _git(pfad, "rev-parse", "HEAD") == kopf and _git(fremd, "branch", "--list", ZWEIG), out


@pytest.mark.parametrize("seite", ["papier", "code", "projekt"])
def test_kopf_des_ordners_muss_gesichert_sein(bauen, capsys, monkeypatch, seite):
    """Fehler: HEAD des Ordners steht weder auf GitHub noch im Vermerk, das Ticket wird trotzdem geschlossen.

    Naechster: test_neuer_commit_nach_sicherung_haelt_an; neu: Stand wird vor der Sicherung umgeschrieben.
    """
    w = bauen(True)
    _, haupt, pfad, _, _ = w.seiten()[seite]
    einmal = []

    def umschreiben(a, kw):
        if a[0] == "fetch" and kw.get("cwd") == haupt and not einmal:
            einmal.append(1)
            _git(pfad, "commit", "--amend", "--allow-empty", "-m", "umgeschrieben")

    inj_git(w, monkeypatch, umschreiben)
    rc, out = lauf(w, capsys)
    assert einmal and rc == 1 and str(pfad) in out and "origin/main" in out, out
    assert not w.hat("gh", "issue", "close") and not w.hat("gh", "issue", "comment"), out
    steht(w, out)


@pytest.mark.parametrize("host", ["local", "fremd-a"])
def test_fremder_orca_rest_sperrt_nicht(bauen, capsys, monkeypatch, tmp_path, host):
    """Fehler: verwaister Eintrag eines fremden Repos sperrt dauerhaft.

    Naechster: test_code_ordner_steht_ohne_registrierung_haelt_an[fremdes-repo]; neu: der Pfad fehlt.
    """
    w = bauen()
    pfad = tmp_path / "gibt-es-nicht"
    kennung = f"repo-fremd::{pfad}"
    orca_dazu(w, monkeypatch, [{"id": kennung, "path": str(pfad), "repoId": "repo-fremd",
                                "branch": f"refs/heads/ticket/{NR}-alt", "hostId": host,
                                "isMainWorktree": False, "childWorktreeIds": [], "parentWorktreeId": None}])
    rc, out = lauf(w, capsys)
    if host == "local":
        fertig(w, rc, out)
        assert not any(e[-1] == "id:" + kennung for e in w.effects), out
    else:
        assert rc == 1 and kennung in out and str(pfad) in out and not w.effects, out
        steht(w, out)


def repos_aendern(w, monkeypatch, fn):
    original = w.orca

    def orca(*a):
        daten = original(*a)
        if a[:2] == ("repo", "list"):
            daten["repos"] = fn(daten["repos"])
        return daten

    monkeypatch.setattr(w, "orca", orca)


@pytest.mark.parametrize("lage", ["projekt-keins", "projekt-mehrfach", "papier-keins"])
def test_projekt_repo_nicht_in_orca_angemeldet(bauen, capsys, monkeypatch, lage):
    """Fehler: Papier-Rest scheitert am nicht angemeldeten Projekt-Repo (ohne eigenen Projekt-Ordner).

    Naechster: test_projekt_ordner_geloescht_aber_registriert; neu: Repo-Liste ohne oder mit doppeltem Projekt.
    """
    w = bauen(True)
    _git(w.projekt_haupt, "worktree", "remove", str(w.projekt_dir))
    w.projekt_entry = False
    _git(w.haupt, "worktree", "remove", str(w.target))          # Papier: nur noch der Orca-Eintrag
    if lage == "projekt-keins":
        repos_aendern(w, monkeypatch, lambda r: [x for x in r if x["id"] != "repo-projekt"])
    elif lage == "projekt-mehrfach":
        repos_aendern(w, monkeypatch, lambda r: r + [dict(x, id="repo-doppelt") for x in r
                                                     if x["id"] == "repo-projekt"])
    else:
        repos_aendern(w, monkeypatch, lambda r: [x for x in r if x["id"] != "repo-id"])
    rc, out = lauf(w, capsys)
    if lage == "projekt-keins":
        fertig(w, rc, out)
        return
    assert rc == 1 and "nicht eindeutig" in out and not w.effects and w.state == "OPEN", out
    assert w.entry and w.code.is_dir() and all(v is None for v in w.auf_github().values()), out


def test_projekt_eintrag_bleibt_nennt_handgriff(bauen, capsys, monkeypatch):
    """Fehler: Meldung verspricht eine Fortsetzung, die es nicht gibt.

    Naechster: test_teilraeumung_setzt_fort; neu: Projekt-Ordner weg, sein Orca-Eintrag bleibt.
    """
    w = bauen(True)
    kennung = f"repo-projekt::{w.projekt_dir}"
    original = w.orca

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3] == "id:" + kennung:
            raise ot.Abbruch("Projekt-Austrag verweigert")
        return original(*a)

    monkeypatch.setattr(w, "orca", orca)
    for _ in range(2):                                          # erster Lauf und Wiederholung
        rc, out = lauf(w, capsys)
        assert rc == 1 and f"id:{kennung}" in out and "in Orca entfernen" in out, out
        assert "denselben Befehl wiederholen" in out and "derselbe Befehl setzt fort" not in out, out
        assert not w.projekt_dir.exists() and w.code.is_dir() and w.state == "CLOSED", out
    w.projekt_entry = False                                     # der genannte Handgriff
    monkeypatch.setattr(w, "orca", original)
    rc, out = lauf(w, capsys)
    assert rc == 0 and not w.code.exists() and not _git(w.projekt_haupt, "branch", "--list", ZWEIG), out


@pytest.mark.parametrize("fehlt", ["code", "papier"])
def test_ordner_auf_zwei_rechnern_nennt_handgriff(bauen, capsys, monkeypatch, fehlt):
    """Fehler: zwei Rechner verweisen mit `--rechner` im Kreis aufeinander.

    Naechster: test_code_ordner_auf_anderem_rechner_bricht_ab; neu: die Meldung nennt den Handgriff.
    """
    w = bauen()
    _, haupt, pfad, _, flag = w.seiten()[fehlt]
    repo = "repo-code" if fehlt == "code" else "repo-id"
    _git(haupt, "worktree", "remove", str(pfad))
    _git(haupt, "branch", "-D", ZWEIG)
    setattr(w, flag, False)
    original = w.orca

    def orca(*a):
        if a[:2] == ("worktree", "list") and "--environment" in a:
            return {"worktrees": [{"id": repo + "::fern", "path": "fern/" + NR, "branch": "refs/heads/" + ZWEIG,
                                   "repoId": repo, "hostId": "local"}], "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        daten = original(*a)
        if a[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremd-a"]
            daten["hostScope"]["omittedHostSelectors"] = [{"hostId": "fremd-a",
                                                           "selector": "--environment zielrechner"}]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "zielrechner" in out and "--rechner" not in out, out
    assert "sichern (pushen) und entfernen" in out and "denselben Befehl wiederholen" in out, out
    assert w.state == "OPEN" and not w.effects and not marken(w), out


@pytest.mark.parametrize("lage", ["offen", "unlesbar"])
def test_waehrend_des_raeumens_wieder_geoeffnet_haelt_an(bauen, capsys, monkeypatch, lage):
    """Fehler: wieder geoeffnetes Ticket wird weiter geraeumt und als zu gemeldet.

    Naechster: test_waehrend_des_laufs_wieder_geoeffnet_schliesst_nicht; neu: Wechsel nach der
    ersten geraeumten Seite statt vor dem Schliessen.
    Rueckverfolgung: Bauplan V1 | "Arbeitet jemand oder ist der Zustand unlesbar, wird ein in diesem
    Lauf geschlossenes Ticket wieder geoeffnet, nichts geraeumt."
    """
    w = bauen(True)
    original_orca, original_gh, papier_weg = w.orca, w.gh, []

    def orca(*a):
        antwort = original_orca(*a)
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.target)):
            papier_weg.append(True)
            if lage == "offen":
                w.state = "OPEN"
        return antwort

    def gh(*a):
        if lage == "unlesbar" and papier_weg and a[:2] == ("issue", "view") and "state" in a:
            raise ot.Abbruch("GitHub nicht erreichbar")
        return original_gh(*a)

    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    grund = "Ticket inzwischen wieder geoeffnet" if lage == "offen" else "Ticket-Zustand unlesbar"
    assert rc == 1 and grund in out, out
    assert "bereits geraeumt: papier" in out and "Ticket zu" not in out, out
    assert w.code.is_dir() and w.projekt_dir.is_dir() and w.code_entry and w.projekt_entry, out
    assert _git(w.klon, "branch", "--list", ZWEIG) and _git(w.projekt_haupt, "branch", "--list", ZWEIG), out
    assert w.state == ("OPEN" if lage == "offen" else "CLOSED"), out
    assert not w.hat("gh", "issue", "reopen"), out
    assert len([e for e in w.effects if e[:3] == ("gh", "issue", "close")]) <= 1, out


@pytest.mark.parametrize("seite,schaden", [
    ("papier", "datei"), ("code", "datei"), ("projekt", "datei"),
    ("papier", "registrierung"), ("code", "registrierung"), ("projekt", "registrierung"),
    ("papier", "verknuepfung"), ("projekt", "verknuepfung"),
    ("papier", "eintrag"), ("papier", "unlesbar"), ("papier", "keiner"),
])
def test_halb_geloeschter_ordner_ist_eine_wirkung(bauen, capsys, monkeypatch, seite, schaden):
    """Fehler: Teil-Loeschung bleibt ungenannt, das Ticket geht wieder auf.

    Naechster: test_ordner_steht_nach_erfolgreichem_rm_bleibt_geschlossen; neu: rm scheitert selbst,
    nachdem es schon etwas weggenommen hat. `keiner` sichert das bisherige Verhalten ab.
    Rueckverfolgung: Bauplan V1 | "Nach der ersten Raeum-Wirkung bleibt das Ticket zu, und die Meldung
    nennt, was schon weg ist"
    """
    w = bauen(seite == "projekt")
    if seite != "papier":  # ohne Papier-Seite ist der Versuch die erste moegliche Wirkung
        _git(w.haupt, "worktree", "remove", str(w.target))
        _git(w.haupt, "branch", "-D", ZWEIG)
        w.entry = False
    haupt, pfad, flag = w.seiten()[seite][1], w.seiten()[seite][2], w.seiten()[seite][4]
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ot.Ziel(w.code, ZWEIG, repo=w.klon)])
    original, original_git, gescheitert = w.orca, w.git, []

    def scheitern():
        gescheitert.append(True)
        if schaden in ("datei", "registrierung"):
            (pfad / _git(pfad, "ls-files").splitlines()[0]).unlink()  # eigene Wegwerf-Datei
        if schaden == "registrierung":
            shutil.rmtree(_git(pfad, "rev-parse", "--path-format=absolute", "--git-dir"),
                          onerror=_beschreibbar)
        if schaden == "verknuepfung":
            (pfad / ".git").unlink()
        if schaden == "eintrag":
            setattr(w, flag, False)
        raise ot.Abbruch("Datei gesperrt")

    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(pfad)) and not gescheitert:
            scheitern()
        return original(*a)

    def git(*a, **kw):
        if seite == "projekt" and a[:2] == ("worktree", "remove") and str(pfad) in a and not gescheitert:
            scheitern()
        if schaden == "unlesbar" and gescheitert and len(gescheitert) == 1 and "status" in a:
            raise ot.Abbruch("status nicht lesbar")
        return original_git(*a, **kw)

    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(w, "git", git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and gescheitert and "Datei gesperrt" in out and pfad.is_dir(), out
    if schaden == "keiner":
        assert w.state == "OPEN" and "teilweise" not in out, out
        return
    assert w.state == "CLOSED" and not w.hat("gh", "issue", "reopen"), out
    assert f"teilweise geraeumt oder nicht pruefbar: {pfad}" in out, out
    gescheitert.append(True)  # die Stoerung ist vorbei
    if schaden == "unlesbar":
        return
    vorher = sorted(str(p) for p in pfad.rglob("*"))
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Handgriff" in out and str(pfad) in out, out
    assert sorted(str(p) for p in pfad.rglob("*")) == vorher and w.state == "CLOSED", out
    assert _git(haupt, "branch", "--list", ZWEIG), out


def test_zustand_unlesbar_vor_erster_wirkung_oeffnet_wieder(bauen, capsys, monkeypatch):
    """Fehler: Ticket bleibt zu, obwohl nichts geraeumt ist.

    Naechster: test_waehrend_des_raeumens_wieder_geoeffnet_haelt_an; neu: Lesefehler vor der ersten
    Wirkung. Rueckverfolgung: Bauplan V1 | "Dasselbe gilt fuer jeden Fehler vor der ersten Raeum-Wirkung"
    """
    w = bauen()
    original, gegengelesen = w.gh, []

    def gh(*a):
        if a[:2] == ("issue", "view") and gegengelesen and any("state" in x for x in a):
            raise ot.Abbruch("GitHub nicht erreichbar")
        antwort = original(*a)
        if a[:2] == ("issue", "view") and "state,stateReason" in a:
            gegengelesen.append(True)
        return antwort

    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    assert rc == 1 and gegengelesen and "Ticket-Zustand unlesbar" in out, out
    assert "nichts geraeumt" in out and "wieder geoeffnet" in out, out
    assert w.hat("gh", "issue", "reopen"), out
    steht(w, out, vermerk=True)


@pytest.mark.parametrize("klon", [True, False])
def test_normales_ende_haelt_bei_unklarem_weg_trotz_vermerk(bauen, tmp_path, capsys, monkeypatch, klon):
    """Fehler: normales Ende uebergeht ungelandete Code-Zweige, weil der Vermerk den Abbruch ersetzt.

    Naechster: test_normales_ende_nach_verworfen_vermerk_wie_bisher; neu: Erkennungs-Abbruch statt None,
    echter Ende-Ablauf.
    """
    w = bauen()
    _git(w.target, "reset", "--hard", "origin/main")  # Papier gelandet; offen ist nur der Code-Zweig
    for _, haupt, pfad, _, flag in w.seiten().values():
        _git(haupt, "worktree", "remove", str(pfad))
        setattr(w, flag, False)
    _git(w.haupt, "branch", "-D", ZWEIG)
    w.kommentare.append(dict(body=f"<!-- ks-verworfen #{NR} ks-bau:{ZWEIG}@{w.code_kopf} -->",
                             createdAt="2026-12-21T10:00:00Z"))

    def weg_unklar(*a, **k):
        raise ot.Abbruch("Weg nicht bestimmbar: Klon nicht lesbar")

    monkeypatch.setattr(ot, "weg_erkennen", weg_unklar)
    if not klon:
        original = w.grundkopie_pfad
        monkeypatch.setattr(w, "grundkopie_pfad",
                            lambda projekt: tmp_path / "kein-klon" if projekt == "ks-bau" else original(projekt))
        monkeypatch.setattr(ot, "_code_origin_ohne_klon", lambda *a: "sha refs/heads/" + ZWEIG)
    try:
        rc = ot.main(["ende", "--ticket", NR, "--hans-wort", "ja"], naht=w)
    except SystemExit as exc:
        rc = exc.code
    erfasst = capsys.readouterr()
    out = erfasst.out + erfasst.err
    assert rc == 1 and "Weg nicht bestimmbar" in out, out
    assert w.state == "OPEN" and not w.hat("gh", "issue", "close"), out
    assert _git(w.klon, "branch", "--list", ZWEIG), out


def test_wiederholung_zieht_marke_nach(bauen, capsys, monkeypatch):
    """Fehler: Abbruch nach der letzten Raeumung laesst die Marke `laeuft` fuer immer stehen.

    Naechster: test_bereits_geraeumt_ist_wirkungslos; neu: erster Lauf stirbt vor dem Nachzug.
    """
    w = bauen()
    w.labels.add("laeuft")
    original = w.marke

    def stirbt(nr):
        raise KeyboardInterrupt

    monkeypatch.setattr(w, "marke", stirbt)
    with pytest.raises(KeyboardInterrupt):
        lauf(w, capsys)
    assert not w.code.exists() and not w.target.exists() and "laeuft" in w.labels
    monkeypatch.setattr(w, "marke", original)
    capsys.readouterr()
    rc, out = lauf(w, capsys)
    assert rc == 0 and "bereits verworfen und geraeumt" in out, out
    assert "laeuft" not in w.labels, out


@pytest.mark.parametrize("nach", ["ordner", "erster-zweig"])
def test_wieder_geoeffnet_vor_zweig_loeschen_behaelt_zweige(bauen, capsys, monkeypatch, nach):
    """Fehler: nach `worktree rm` werden Zweige trotz wieder offenem Ticket geloescht.

    Naechster: test_waehrend_des_raeumens_wieder_geoeffnet_haelt_an; neu: Zweige derselben Seite.
    """
    w = bauen()
    zweiter = f"ticket/{NR}-zweiter"
    _git(w.haupt, "branch", zweiter, w.kopf)
    original_orca, original_git = w.orca, w.git

    def orca(*a):
        antwort = original_orca(*a)
        if nach == "ordner" and a[:3] == ("worktree", "rm", "--worktree") and a[3].endswith(str(w.target)):
            w.state = "OPEN"
        return antwort

    def git(*a, **kw):
        antwort = original_git(*a, **kw)
        if nach == "erster-zweig" and a[:2] == ("branch", "-D"):
            w.state = "OPEN"
        return antwort

    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(w, "git", git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Ticket inzwischen wieder geoeffnet" in out, out
    uebrig = _git(w.haupt, "branch", "--list", f"ticket/{NR}-*", "--format=%(refname:short)").split()
    assert len(uebrig) == (2 if nach == "ordner" else 1), (uebrig, out)
    assert w.code.is_dir(), out


@pytest.mark.parametrize("lage", ["offen", "unlesbar"])
def test_wieder_geoeffnet_waehrend_der_letzten_seite_meldet_offen(bauen, capsys, monkeypatch, lage):
    """Fehler: Ergebnis sagt "zu", obwohl das Ticket offen ist.

    Naechster: test_waehrend_des_raeumens_wieder_geoeffnet_haelt_an; neu: Wechsel erst in der letzten
    Seite, nach der keine Lesung vor einer Seite mehr folgt. `unlesbar`: Hinweis, Ergebnis bleibt.
    Rueckverfolgung: Bauplan V1 | "Nach der ersten Raeum-Wirkung bleibt das Ticket zu, und die Meldung
    nennt, was schon weg ist"
    """
    w = bauen()
    original_git, original_gh, code_weg = w.git, w.gh, []

    # V7 (Runde 14): Ausloeser ist die letzte Wirkung (Code-Zweig), nicht mehr das Code-`rm`; davor liest
    # der Lauf den Zustand jetzt selbst und haelt an, der Schluss-Befund bliebe sonst ungeprueft.
    def git(*a, **kw):
        antwort = original_git(*a, **kw)
        if a[:2] == ("branch", "-D") and kw.get("cwd") == w.klon:
            code_weg.append(True)
            if lage == "offen":
                w.state = "OPEN"
        return antwort

    def gh(*a):
        if lage == "unlesbar" and code_weg and a[:2] == ("issue", "view") and "state" in a:
            raise ot.Abbruch("GitHub nicht erreichbar")
        return original_gh(*a)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "gh", gh)
    rc, out = lauf(w, capsys)
    assert code_weg and not w.code.exists() and not w.target.exists(), out
    assert not w.hat("gh", "issue", "reopen"), out
    if lage == "unlesbar":
        assert rc == 0 and "Hinweis: Ticket-Zustand unlesbar" in out, out
        assert "verworfen, gesichert" in out and w.state == "CLOSED", out
        return
    assert rc == 1 and "Ticket inzwischen wieder geoeffnet" in out, out
    assert "bereits geraeumt: papier, code" in out and "verworfen, gesichert" not in out, out
    assert w.state == "OPEN", out


def _beschreibbar(funktion, pfad, _):
    os.chmod(pfad, stat.S_IWRITE)
    funktion(pfad)


@pytest.mark.parametrize("nach", ["lesung", "ordner", "zweig"])
def test_projekt_wieder_geoeffnet_waehrend_werkstueck_raeumen_behaelt_zweig(bauen, capsys, monkeypatch, nach):
    """Fehler: Projekt-Zweig oder Orca-Eintrag faellt, obwohl das Ticket waehrend der Raeumung wieder
    geoeffnet wurde.

    Naechster: test_wieder_geoeffnet_vor_zweig_loeschen_behaelt_zweige; neu: die drei Wirkungen innerhalb
    der Werkstueck-Raeumung. `lesung`: Wechsel in den Git-Lesungen davor, der Ordner bleibt;
    `ordner`: Wechsel bei `worktree remove`; `zweig`: Wechsel bei `branch -D`.
    Rueckverfolgung: Bauplan V1 | "Arbeitet jemand oder ist der Zustand unlesbar, wird ein in diesem
    Lauf geschlossenes Ticket wieder geoeffnet, nichts geraeumt."
    """
    w = bauen(True)
    original_git = w.git

    def git(*a, **kw):
        antwort = original_git(*a, **kw)
        ziel = ("worktree", "remove") if nach == "ordner" else ("branch", "-D")
        in_lesung = nach == "lesung" and a[:3] == ("-C", str(w.projekt_dir), "merge-base")
        if in_lesung or (nach != "lesung" and a[:2] == ziel and kw.get("cwd") == w.projekt_haupt):
            w.state = "OPEN"
        return antwort

    monkeypatch.setattr(w, "git", git)
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Ticket inzwischen wieder geoeffnet" in out, out
    assert "bereits geraeumt: papier" in out and "Ticket zu" not in out, out
    assert w.state == "OPEN" and not w.hat("gh", "issue", "reopen"), out
    assert w.projekt_dir.exists() == (nach == "lesung") and w.projekt_entry and w.code.is_dir(), out
    assert bool(_git(w.projekt_haupt, "branch", "--list", ZWEIG)) == (nach != "zweig"), out
    assert not [a for a in w.effects if a[:3] == ("orca", "worktree", "rm") and str(w.projekt_dir) in a[-1]], out


@pytest.mark.parametrize("lage", ["papier-rest", "papier-soll", "code-rest", "projekt-soll"])
def test_geloeschter_ordner_mit_losem_head_bricht_ab(bauen, capsys, lage):
    """Fehler: Commits eines von Hand geloeschten Ordners mit losem HEAD gehen ohne Meldung verloren.

    Naechster: test_loser_head_bricht_ab; neu: Ordner fehlt, nur die Git-Registrierung haelt den HEAD.
    `rest`: Austrag ueber den Orca-Rest; `soll`: ohne Orca-Eintrag ueber den Soll-Pfad.
    Rueckverfolgung: Bauplan V1 | "Zuerst liegt alles nachweislich auf GitHub, dann wird das Ticket
    geschlossen, dann werden die Ordner geraeumt."
    """
    seite, weg = lage.split("-")
    w = bauen(seite == "projekt")
    remote, haupt, pfad, _, flag = w.seiten()[seite]
    _git(pfad, "checkout", "--detach")
    _git(pfad, "commit", "--allow-empty", "-m", "loser Kopf")
    los = _git(pfad, "rev-parse", "HEAD")
    shutil.rmtree(pfad, onerror=_beschreibbar)  # eigener tmp_path-Worktree; Registrierung absichtlich behalten
    if weg == "soll":
        setattr(w, flag, False)
    rc, out = lauf(w, capsys)
    assert rc == 1 and los in out and ot.norm(str(pfad)) in ot.norm(out), out
    assert f"git branch ticket/{NR}-rest {los}" in out, out
    assert w.state == "OPEN" and not marken(w) and not w.effects, out
    assert all(v is None for v in w.auf_github().values()), out
    assert los in _git(haupt, "worktree", "list", "--porcelain"), out

    _git(haupt, "branch", f"ticket/{NR}-rest", los)  # der genannte Handgriff
    rc, out = lauf(w, capsys)
    assert rc == 0, out
    assert _git(remote, "rev-parse", f"ticket/{NR}-rest") == los, out
    assert w.state == "CLOSED" and not _git(haupt, "branch", "--list", f"ticket/{NR}-*"), out
