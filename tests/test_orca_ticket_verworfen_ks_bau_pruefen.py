"""B'5.5 V1/V2: Abbrueche vor jeder Wirkung (Herkunft, loser HEAD, unbekannte Datei, Sitzung, Ordner, Rechner).

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
import shutil
from types import SimpleNamespace

import pytest
import verworfen_ks_bau_welt
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
from test_orca_ticket_ruhen import sitzung
from test_orca_ticket_verworfen_ks_bau_beispiele import RECHNER, Aufrufer, lauf
from verworfen_ks_bau_welt import _beschreibbar, fertig, inj_git, marken, steht


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Vorfahrbelege, Pushes und Worktree-Registrierungen statt behaupteter Sicherung",
    zustaendig="ticket-6092",
)

bauen = verworfen_ks_bau_welt.bauen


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


def test_projekt_ordner_ohne_code_ordner_bricht_ab(bauen, capsys):
    w = bauen(True)
    _git(w.klon, "worktree", "remove", str(w.code))
    w.code_entry = False
    rc, out = lauf(w, capsys)
    assert rc == 1 and "Handgriff" in out and "auf" in out, out
    assert w.projekt_dir.exists() and w.target.exists() and w.state == "OPEN"
    assert not marken(w) and not w.rm_pfade()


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
