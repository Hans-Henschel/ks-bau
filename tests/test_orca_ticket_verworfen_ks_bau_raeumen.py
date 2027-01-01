"""B'5.5 V1/V2: Sichern, Raeumen, Fortsetzen, Reste, halb geloeschte Ordner.

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
import shutil

import pytest
import verworfen_ks_bau_welt
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
from test_orca_ticket_verworfen_ks_bau_beispiele import lauf
from verworfen_ks_bau_welt import _beschreibbar, fertig, inj_git, marken, steht, vorbereiten


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Vorfahrbelege, Pushes und Worktree-Registrierungen statt behaupteter Sicherung",
    zustaendig="ticket-6092",
)

bauen = verworfen_ks_bau_welt.bauen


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
