"""#4467 T1-T38: Sicherung, Wiederholung und Schutz vor Datenverlust.

Git ist echt nur in tmp_path; gh/orca sind die vorhandene Fake-Systemgrenze.
V5: Lastprobe bleibt dem Landetor; lokal nur die im Brief erlaubten Dateien.
"""
import shutil
import subprocess
from subprocess import run as run_echt

import pytest

from scripts import orca_ticket as ot
from scripts.start_hilfe import flags_verborgen
from test_orca_ticket_4467_beispiele import (
    NR, ZWEIG, Welt, _git, lauf, verworfen, kommentar_aufrufe, rm_aufrufe,
    test_beispiel_4_push_scheitert_und_remote_verschwindet as beispiel4,
    test_beispiel_7_wiederholung_nach_teilraeumung as beispiel7,
    test_beispiel_8_nur_noch_der_orca_eintrag as beispiel8,
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Aufrufe gegen Temp-Bare-Remote pruefen "
                        "Sicherungsnachweis und veraltete Tracking-Refs.",
    zustaendig="ticket-4467",
)


@pytest.fixture
def w(tmp_path, monkeypatch):
    # H6: auch das unveraenderte Abnahme-Geruest bekommt hier einen Test-Deckel.
    def begrenzt(*a, **kw):
        kw.setdefault("timeout", 30)  # Test-Haenger rot; keine Produkt-Zeitgrenze.
        flags = flags_verborgen(kw.pop("creationflags", 0))
        return run_echt(*a, **kw, creationflags=flags)

    monkeypatch.setattr(subprocess, "run", begrenzt)
    return Welt(tmp_path / "w", monkeypatch)


def weg(w):
    w.ordner_von_hand_loeschen()


def sicher(w):
    return ot.sicherung_belegen(w, ZWEIG)


def vor(w, ref):
    _git(w.remote, "update-ref", f"refs/heads/{ZWEIG}", ref)


def test_t1_remote_leer(w):
    vor(w, "0" * 40)
    assert sicher(w).sha == w.kopf
    assert w.git_aufrufe("push") == [("push", "origin", f"{ZWEIG}:refs/heads/{ZWEIG}")]


def test_t2_remote_gleich(w):
    assert sicher(w).sha == w.kopf
    assert not w.git_aufrufe("push")


def test_t2b_remote_weiter(w):
    _git(w.target, "commit", "--allow-empty", "-qm", "weiter")
    neu = _git(w.target, "rev-parse", "HEAD")
    _git(w.target, "push", "-q", "origin", ZWEIG)
    _git(w.target, "reset", "--hard", w.kopf)
    with pytest.raises(ot.Abbruch, match="origin ist weiter als lokal"):
        sicher(w)
    assert w.remote_kopf() == neu and not w.git_aufrufe("push")


def test_t3_remote_hinter(w):
    vor(w, _git(w.target, "rev-parse", "HEAD~1"))
    assert sicher(w).sha == w.kopf
    assert len(w.git_aufrufe("push")) == 1


def divergieren(w):
    _git(w.target, "checkout", "-qb", "anders", "origin/main")
    _git(w.target, "commit", "--allow-empty", "-qm", "anders")
    vor(w, "0" * 40)
    _git(w.target, "push", "-q", "origin", f"anders:refs/heads/{ZWEIG}")
    _git(w.target, "checkout", "-q", ZWEIG)


def test_t4_remote_abweichend(w):
    divergieren(w)
    with pytest.raises(ot.Abbruch, match="weicht ab"):
        sicher(w)
    assert not w.git_aufrufe("push")


def test_t5_push_fehler(w):
    vor(w, "0" * 40)
    w.push_fehler = True
    with pytest.raises(ot.Abbruch, match="Sicherung nicht belegt"):
        sicher(w)


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_t6_wortpflicht(w, capsys, stellung):
    w.st = stellung
    assert lauf(w, capsys, "--verworfen")[0] == 2
    assert not w.calls and not w.effects


@pytest.mark.parametrize("args", [
    ["--alle-pruefen"], ["--sammel-wort", "ja"], ["--tickets", NR],
    # V7 B'5.5 V2: --rechner ist erlaubt; neuer Mehrseiten-Ferntest prueft den Ziel-Kern.
    ["--pruefen"],
])
def test_t7_kombinationen(w, capsys, args):
    assert lauf(w, capsys, "--verworfen", "--hans-wort", "ja", *args)[0] == 2
    assert not w.effects


def test_t8_voller_lauf(w, capsys):
    # Naechster Test: Beispiel 1; zusaetzlich Push und frischer Beleg vor -D.
    vor(w, "0" * 40)
    beispiel1_push = verworfen(w, capsys)
    assert beispiel1_push[0] == 0, beispiel1_push[1]
    assert w.git_aufrufe("push")
    assert w.git_log.index(("push", "origin", f"{ZWEIG}:refs/heads/{ZWEIG}")) < w.git_log.index(("branch", "-D", ZWEIG))
    assert not any("--delete-branch" in e or "--force" in e for e in rm_aufrufe(w))


def test_t9_push_stoppt_wirkung(w, capsys):
    vor(w, "0" * 40)
    w.push_fehler = True
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects
    assert not any(a[:2] == ("branch", "-D") for a in w.git_log)


def test_t9b_zweiter_zweig_scheitert(w, capsys, monkeypatch):
    zweiter = f"ticket/{NR}-zweit"
    _git(w.haupt, "branch", zweiter, ZWEIG)
    echt = w.git

    def git(*args, **kw):
        if args[:2] == ("push", "origin") and zweiter in args[2]:
            raise ot.Abbruch("zweite Sicherung fehlgeschlagen")
        return echt(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


@pytest.mark.parametrize("art", ["untracked", "ignoriert", "werk"])
def test_t10_unsicher_stoppt_vor_push(w, capsys, monkeypatch, art):
    vor(w, "0" * 40)
    if art == "untracked":
        (w.target / "neu").write_text("neu")
    elif art == "ignoriert":
        _git(w.target, "config", "core.excludesFile", str(w.haupt / "ignore"))
        (w.haupt / "ignore").write_text("geheim\n")
        (w.target / "geheim").write_text("privat")
    else:
        werk = w.target / "werk"
        fremd = w.haupt.parent / "werk-repo"
        _git(w.haupt.parent, "init", "-q", str(fremd))
        _git(fremd, "commit", "--allow-empty", "-qm", "basis")
        _git(fremd, "worktree", "add", "-qb", f"ticket/{NR}-werk", str(werk))
        monkeypatch.setattr(w, "werkstuecke", lambda nr: [werk])
    rc, out = verworfen(w, capsys)
    assert rc == 1
    if art == "werk":
        assert "Werkstueck vorhanden" in out
    assert not w.git_aufrufe("push") and not w.effects


@pytest.mark.parametrize("unsauber", [False, True])
def test_t11_gelandet_nicht_anwendbar(w, capsys, unsauber):
    _git(w.target, "push", "-q", "origin", "HEAD:main")
    if unsauber:
        (w.target / "neu").write_text("arbeit")
    rc, out = verworfen(w, capsys)
    assert rc == 1 and "nicht anwendbar" in out and not w.effects


def test_t11_repo_wurzel(w):
    with pytest.raises(ot.Abbruch, match="Repo-Wurzel"):
        ot.verwerfen(w, ot.Ziel(w.target, ZWEIG), "ja", {ot.norm(w.target): "repo-id"})
    assert not w.effects


def test_t13_ohne_schalter(w, capsys):
    rc, out = lauf(w, capsys, "--hans-wort", "ja")
    assert rc == 1 and "--verworfen" in out and not w.effects


def test_t14_alter_restzweig(w):
    weg(w)
    with pytest.raises(ot.Abbruch, match="origin/main"):
        ot.restzweig_entfernen(w, ZWEIG)
    assert w.lokale_zweige()


def test_t15_frischer_remote_beleg(w):
    weg(w)
    vor(w, "0" * 40)
    with pytest.raises(ot.Abbruch, match="Remote-Sicherung fehlt"):
        ot.restzweig_entfernen(w, ZWEIG, remote_zweig=ZWEIG)
    _git(w.haupt, "push", "-q", "origin", ZWEIG)
    ot.restzweig_entfernen(w, ZWEIG, remote_zweig=ZWEIG)
    assert not w.lokale_zweige()


def test_t15b_remote_divergiert(w):
    divergieren(w)
    weg(w)
    with pytest.raises(ot.Abbruch, match="Remote-Sicherung fehlt"):
        ot.restzweig_entfernen(w, ZWEIG, remote_zweig=ZWEIG)
    assert not any(a[:2] == ("branch", "-D") for a in w.git_log)


def test_t16_schliessen_wiederholen(w, capsys, monkeypatch):
    echt = w.gh

    def gh(*args):
        if args[:2] == ("issue", "close"):
            raise ot.Abbruch("close kaputt")
        return echt(*args)

    monkeypatch.setattr(w, "gh", gh)
    assert verworfen(w, capsys)[0] == 1
    assert len(w.marken_kommentare()) == 1 and not rm_aufrufe(w)
    monkeypatch.setattr(w, "gh", echt)
    assert verworfen(w, capsys)[0] == 0
    assert len(w.marken_kommentare()) == 1


@pytest.mark.parametrize("art", ["sha", "paar"])
def test_t16b_veraenderte_sha(w, capsys, art):
    w.verweis_kommentar()
    if art == "sha":
        _git(w.target, "commit", "--allow-empty", "-qm", "neu")
    else:
        _git(w.haupt, "branch", f"ticket/{NR}-zweit", ZWEIG)
    assert verworfen(w, capsys)[0] == 0
    assert len(w.marken_kommentare()) == 2


def test_t17_geschlossen_ohne_marke(w, capsys):
    w.state = "CLOSED"
    assert verworfen(w, capsys)[0] == 0
    assert len(kommentar_aufrufe(w)) == 1
    assert not any(e[1:3] == ("issue", "close") for e in w.effects)


def test_t16c_crlf_marke_wird_wiedererkannt(w, capsys):
    w.verweis_kommentar()
    w.kommentare[0]["body"] = w.kommentare[0]["body"].replace("\n", "\r\n")
    rc, out = verworfen(w, capsys)
    assert rc == 0, out
    assert not kommentar_aufrufe(w)
    assert len(w.marken_kommentare()) == 1


def test_t18_teilloeschen(w, capsys, monkeypatch):
    echt = w.orca
    versuch = []

    def orca(*args):
        if args[:2] != ("worktree", "rm"):
            return echt(*args)
        versuch.append(args)
        w.effects.append(("orca", *args))
        if len(versuch) == 1:
            (w.target / "plan1.md").unlink()
            raise ot.Abbruch("rm teilweise ausgefuehrt")
        # Orca-Systemgrenze simuliert Dateiraeumung, nicht die Sauberkeitspruefung.
        shutil.rmtree(w.target)
        _git(w.haupt, "worktree", "remove", "--force", str(w.target))
        w.entry = False
        return {}

    monkeypatch.setattr(w, "orca", orca)
    assert verworfen(w, capsys)[0] == 1
    assert w.target.exists() and w.lokale_zweige()
    rc, out = verworfen(w, capsys)
    assert rc == 0, out
    assert "Teil-Loeschung" in out and not w.lokale_zweige()


@pytest.mark.parametrize("art", ["neu", "geaendert"])
def test_t18b_teilloeschen_mit_arbeit(w, capsys, art):
    (w.target / "plan1.md").unlink()
    (w.target / ("neu" if art == "neu" else "plan2.md")).write_text("arbeit")
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


def test_t19_ordnerlos(w, capsys):
    weg(w)
    assert verworfen(w, capsys)[0] == 0
    assert not w.lokale_zweige() and w.grund == "NOT_PLANNED"


def test_t20_keine_sicherung(w, capsys):
    weg(w)
    _git(w.haupt, "branch", "-D", ZWEIG)
    vor(w, "0" * 40)
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


def test_t21_nur_remote(w, capsys):
    weg(w)
    _git(w.haupt, "branch", "-D", ZWEIG)
    assert verworfen(w, capsys)[0] == 0
    assert not w.git_aufrufe("push") and w.grund == "NOT_PLANNED"


def test_t22_teilraeumung(tmp_path, monkeypatch, capsys):
    beispiel7(tmp_path, monkeypatch, capsys)


def test_t23_bereits_geraeumt(w, capsys):
    weg(w)
    _git(w.haupt, "branch", "-D", ZWEIG)
    vor(w, "0" * 40)
    w.state = "CLOSED"
    w.verweis_kommentar()
    rc, out = verworfen(w, capsys)
    assert rc == 0 and "bereits verworfen" in out and not w.effects


def test_t24_ordnerlos_reason(w, capsys):
    weg(w)
    assert verworfen(w, capsys)[0] == 0
    assert all("--reason" in e and "not planned" in e for e in w.effects if e[1:3] == ("issue", "close"))


def test_t25_ordnerlos_gelandet(w, capsys):
    _git(w.target, "push", "-q", "origin", "HEAD:main")
    weg(w)
    rc, out = verworfen(w, capsys)
    assert rc == 1 and "nicht anwendbar" in out and not w.effects


def test_t26a_veralteter_tracking_ref(w, capsys, monkeypatch):
    divergieren(w)
    remote_kopf = w.remote_kopf()
    assert remote_kopf != w.kopf
    w.push_fehler = True
    echt = w.git
    veraltete_lesungen = []

    def git(*args, **kw):
        # Naht nur an der Git-Grenze: auch NACH pruefen().fetch bleibt der
        # Tracking-Ref veraltet. Der echte Remote und FETCH_HEAD bleiben echt.
        if args[:2] == ("ls-remote", "origin"):
            veraltete_lesungen.append(
                _git(w.haupt, "rev-parse", f"origin/{ZWEIG}")
            )
        p = echt(*args, **kw)
        if args[:2] == ("fetch", "origin"):
            _git(w.haupt, "update-ref", f"refs/remotes/origin/{ZWEIG}", w.kopf)
        return p

    monkeypatch.setattr(w, "git", git)
    rc, out = verworfen(w, capsys)
    assert not w.effects, out
    assert rc == 1 and "origin weicht ab" in out
    assert veraltete_lesungen == [w.kopf]
    assert w.remote_kopf() == remote_kopf
    assert w.state == "OPEN" and w.target.is_dir() and w.lokale_zweige()
    assert not w.git_aufrufe("push")


def test_t26b_remote_verschwindet(tmp_path, monkeypatch, capsys):
    beispiel4(tmp_path, monkeypatch, capsys)


def test_t26c_neuer_zweig(w, capsys):
    vor(w, "0" * 40)
    assert verworfen(w, capsys)[0] == 0
    assert w.remote_kopf() == w.kopf


def test_t27_remote_nach_push_weg(w, monkeypatch):
    vor(w, "0" * 40)
    echt = w.git

    def git(*args, **kw):
        p = echt(*args, **kw)
        if args[0] == "push":
            vor(w, "0" * 40)
        return p

    monkeypatch.setattr(w, "git", git)
    with pytest.raises(ot.Abbruch, match="Sicherung nicht belegt"):
        sicher(w)
    assert not w.effects


def test_t28_spaet_unsicher(w, capsys):
    w.nach_close = lambda welt: (welt.target / "spaet").write_text("arbeit")
    assert verworfen(w, capsys)[0] == 1
    assert not rm_aufrufe(w) and (w.target / "spaet").exists()


def test_t29_orca_ohne_ordner(w, capsys):
    weg(w)
    w.entry = True
    assert verworfen(w, capsys)[0] == 0
    assert not w.entry and not w.lokale_zweige()


def test_t29b_orca_geschlossen(w, capsys):
    weg(w)
    w.entry, w.state = True, "CLOSED"
    w.verweis_kommentar()
    assert verworfen(w, capsys)[0] == 0
    assert not w.entry and not kommentar_aufrufe(w)


@pytest.mark.parametrize("art", ["truncated", "mehrdeutig", "host", "repo", "pfad"])
def test_t29c_orca_nachweis(w, capsys, monkeypatch, art):
    weg(w)
    w.entry = True
    echt = w.orca
    if art == "host":
        w.host_id = "fremd"
    if art == "repo":
        w.eintrag_repo = "fremd"
    if art == "pfad":
        w.target.mkdir()

    def orca(*args):
        d = echt(*args)
        if args[:2] == ("worktree", "list"):
            if art == "truncated":
                d["truncated"] = True
            if art == "mehrdeutig":
                d["worktrees"].append(dict(d["worktrees"][-1]))
        return d

    monkeypatch.setattr(w, "orca", orca)
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


def test_t29d_orca_verweigert(tmp_path, monkeypatch, capsys):
    beispiel8(tmp_path, monkeypatch, capsys)


def test_t30a_tor_entfaellt(w, capsys):
    rc, out = verworfen(w, capsys)
    assert rc == 0 and "Praxis-Tor entfaellt" in out
    assert "Praxis-Tor entfaellt" in w.marken_kommentare()[0]["body"]


def pr(w):
    w.prs = [{"headRefName": ZWEIG, "mergeCommit": {"oid": w.kopf},
              "mergedAt": "2026-12-15T10:00:00Z"}]


def marke(w, farbe):
    w.kommentare.append({"body": f"PRAXIS-LAUF {farbe} commit={_git(w.haupt, 'rev-parse', 'origin/main')} datum=2026-12-15 art=code",
                         "createdAt": "2026-12-15T10:00:00Z"})


def test_t30b_pr_ohne_marke(w, capsys):
    pr(w)
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


@pytest.mark.parametrize("farbe", ["ROT", "NICHT_PRUEFBAR"])
def test_t30c_marke_ohne_landung(w, capsys, farbe):
    marke(w, farbe)
    assert verworfen(w, capsys)[0] == 0
    assert "Praxis-Tor entfaellt" in w.marken_kommentare()[0]["body"]


# V7: #5826 E1, Hans 2026-12-29: rote Marke meldet auch beim Verwerfen statt zu halten.
@pytest.mark.parametrize("farbe,erfolg", [("GRUEN", True), ("ROT", True)])
def test_t30d_marke_mit_landung(w, capsys, farbe, erfolg):
    w.kommentare.append({"body": f"LANDE-TELEMETRIE Ticket #{NR}: stand",
                         "createdAt": "2026-12-15T09:00:00Z"})
    marke(w, farbe)
    rc, out = verworfen(w, capsys)
    assert (rc == 0) is erfolg, out
    if not erfolg:
        assert not w.effects


def test_t30e_altes_tor(w):
    marke(w, "ROT")
    # #5826 E1: Rot ist nur Hinweis; der reale ungelandete Zweig bleibt hart.
    assert ot.praxis_freigabe(w, NR)[0] is False


def test_t31_fehlender_registrierter_ordner(w, capsys):
    shutil.rmtree(w.target)
    rc, out = verworfen(w, capsys)
    assert rc == 0, out
    assert ("worktree", "remove", "--force", str(w.target)) in w.git_log
    assert not any("prune" in a for a in w.git_log)


def test_t31b_nur_ein_git_eintrag(w, capsys):
    fremd = w.target.parent / "fremd"
    _git(w.haupt, "worktree", "add", "-qb", "fremd", str(fremd), "main")
    shutil.rmtree(fremd)
    shutil.rmtree(w.target)
    rc, out = verworfen(w, capsys)
    assert rc == 0, out
    liste = _git(w.haupt, "worktree", "list", "--porcelain")
    assert str(fremd).replace("\\", "/") in liste.replace("\\", "/")
    assert str(w.target).replace("\\", "/") not in liste.replace("\\", "/")
    assert _git(w.haupt, "branch", "--list", "fremd", "--format=%(refname:short)") == "fremd"
    assert not w.lokale_zweige()


def test_t31c_fehlender_ordner_arbeitet(w, capsys):
    shutil.rmtree(w.target)
    w.sitzungen[ot.norm(w.target)] = [{"orcaSessionId": "s", "state": "working"}]
    assert verworfen(w, capsys)[0] == 1
    assert not w.effects


def test_t31d_fehlender_ordner_gelandet(w, capsys):
    _git(w.target, "push", "-q", "origin", "HEAD:main")
    shutil.rmtree(w.target)
    rc, out = verworfen(w, capsys)
    assert rc == 1 and "nicht anwendbar" in out and not w.effects


@pytest.mark.parametrize("lesung", [1, 3])
def test_t32_arbeiten_nach_schliessen(w, capsys, lesung):
    def aktiv(welt):
        welt.sitzungen_folge[ot.norm(welt.target)] = (
            [[]] if lesung == 3 else []) + [[{"orcaSessionId": "s", "state": "working"}]]
    w.nach_close = aktiv
    rc, out = verworfen(w, capsys)
    assert rc == 1 and w.state == "OPEN" and not rm_aufrufe(w)
    assert "in diesem Lauf geschlossen und wieder" in out


def test_t32b_bereits_zu_nicht_oeffnen(w, capsys, monkeypatch):
    w.state = "CLOSED"
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], [{"orcaSessionId": "s", "state": "working"}]]
    rc, out = verworfen(w, capsys)
    assert rc == 1 and w.state == "CLOSED" and not rm_aufrufe(w)
    assert "war schon zu" in out


@pytest.mark.parametrize("art", ["fehlt", "mehrdeutig"])
def test_t10b_orca_selektor_vor_sicherung(w, capsys, monkeypatch, art):
    # T29c prueft nur den ordnerlosen Weg; hier steht der Ordner noch.
    vor(w, "0" * 40)
    echt = w.orca

    def orca(*args):
        daten = echt(*args)
        if args[:2] == ("worktree", "list"):
            if art == "fehlt":
                daten["worktrees"] = daten["worktrees"][:1]
            else:
                daten["worktrees"].append(dict(daten["worktrees"][-1]))
        return daten

    monkeypatch.setattr(w, "orca", orca)
    rc, out = verworfen(w, capsys)
    assert rc == 1 and "Orca" in out
    assert not w.git_aufrufe("push") and not w.effects
    assert w.state == "OPEN" and w.target.exists() and w.lokale_zweige()


@pytest.mark.parametrize("art", ["fehlt", "mehrdeutig", "liste", "unsauber", "rm"])
@pytest.mark.parametrize("vorher_zu", [False, True])
def test_t32c_abbruch_nach_v6_raeumgrenze(w, capsys, monkeypatch, art, vorher_zu):
    # T32 deckt nur aktive Sitzungen ab, nicht Selektor-/Sauberkeits-/rm-Fehler.
    if vorher_zu:
        w.state = "CLOSED"
    echt = w.orca

    def orca(*args):
        if args[:2] == ("worktree", "list") and w.grund == "NOT_PLANNED":
            if art == "liste":
                raise ot.Abbruch("Orca-Liste nach V6 nicht lesbar")
            daten = echt(*args)
            if art == "mehrdeutig":
                daten["worktrees"].append(dict(daten["worktrees"][-1]))
            return daten
        if args[:2] == ("worktree", "rm") and art == "rm":
            raise ot.Abbruch("Orca rm nach V6 verweigert")
        return echt(*args)

    def nach_v6(welt):
        if art == "fehlt":
            welt.entry = False
        elif art == "unsauber":
            (welt.target / "spaet").write_text("arbeit")

    # Bei vorher CLOSED laeuft kein close-Hook; V6-Gegenlesung setzt hier
    # an der gh-Systemgrenze denselben Wettlauf nach dem Verweis in Gang.
    gh_echt = w.gh

    def gh(*args):
        antwort = gh_echt(*args)
        if vorher_zu and args[:2] == ("issue", "view") and args[-1] == "state,stateReason":
            w.grund = "NOT_PLANNED"
            nach_v6(w)
        return antwort

    w.nach_close = nach_v6
    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "orca", orca)
    rc, out = verworfen(w, capsys)
    assert rc == 1, out
    # Runde 6: ab dem rm-Aufruf bleibt das Ticket fuer die Fortsetzung zu.
    wieder_oeffnen = not vorher_zu and art != "rm"
    assert w.state == ("OPEN" if wieder_oeffnen else "CLOSED"), out
    reopen = [e for e in w.effects if e[1:3] == ("issue", "reopen")]
    assert len(reopen) == int(wieder_oeffnen)
    assert "nichts geaendert" not in out
    if wieder_oeffnen:
        assert "in diesem Lauf geschlossen und wieder" in out
    assert w.target.exists() and w.lokale_zweige()
    assert not any(a[:2] == ("branch", "-D") for a in w.git_log)


def test_t32d_sauberkeitsabbruch_oeffnet_wieder(w, capsys):
    # T28 prueft nur den Loeschschutz, nicht Ticket-Zustand und ehrliche Meldung.
    w.nach_close = lambda welt: (welt.target / "spaet").write_text("arbeit")
    rc, out = verworfen(w, capsys)
    assert rc == 1 and w.state == "OPEN"
    assert not rm_aufrufe(w)
    assert len([e for e in w.effects if e[1:3] == ("issue", "reopen")]) == 1
    assert "in diesem Lauf geschlossen und wieder" in out
    assert "nichts geaendert" not in out


def test_t33_fortsetzung_gelandeter_rest(w, capsys, monkeypatch):
    rest = f"ticket/{NR}-zrest"
    _git(w.haupt, "branch", rest, "origin/main")
    echt = w.git

    def git(*args, **kw):
        if args == ("branch", "-D", rest):
            raise ot.Abbruch("Restzweig gesperrt")
        return echt(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    rc, out = verworfen(w, capsys)
    assert rc == 1 and "Restzweig gesperrt" in out and not w.target.exists()
    assert not w.lokale_zweige() and _git(w.haupt, "branch", "--list", rest)
    monkeypatch.setattr(w, "git", echt)
    rc, out = verworfen(w, capsys)
    assert rc == 0 and "Fortsetzung" in out
    assert not _git(w.haupt, "branch", "--list", f"ticket/{NR}-*")


def test_t34_alle_zweige(w, capsys):
    _git(w.haupt, "branch", f"ticket/{NR}-zweiter", ZWEIG)
    assert verworfen(w, capsys)[0] == 0
    assert not _git(w.haupt, "branch", "--list", f"ticket/{NR}-*")
    assert f"ticket/{NR}-zweiter@" in w.marken_kommentare()[0]["body"]


def test_t35b_fetch_head_bewegt(w, monkeypatch):
    echt = w.git

    def git(*args, **kw):
        p = echt(*args, **kw)
        if args == ("rev-parse", "FETCH_HEAD"):
            p.stdout = "b" * 40
        return p

    monkeypatch.setattr(w, "git", git)
    with pytest.raises(ot.Abbruch, match="origin bewegt sich"):
        sicher(w)
    assert not w.effects


def test_t36_versteckte_neue_datei(w, capsys):
    _git(w.target, "config", "status.showUntrackedFiles", "no")
    (w.target / "neu").write_text("arbeit")
    with pytest.raises(ot.Abbruch, match="Ordner unsauber"):
        ot.ordner_sauber_pruefen(w, ot.Ziel(w.target, ZWEIG))
    assert verworfen(w, capsys)[0] == 1 and not w.effects


def test_t37_alter_weg_untracked(w):
    _git(w.target, "push", "-q", "origin", "HEAD:main")
    _git(w.target, "config", "status.showUntrackedFiles", "no")
    (w.target / "neu").write_text("arbeit")
    b = ot.pruefen(w, ot.Ziel(w.target, ZWEIG), "ja", False)
    assert b.urteil == "ungesichert" and not w.effects


def test_t38_rest_untracked(w):
    _git(w.target, "config", "status.showUntrackedFiles", "no")
    (w.target / "plan1.md").unlink()
    ziel = ot.Ziel(w.target, ZWEIG)
    # Ohne neue Datei ist dies ein echter Rest, fuer den Restore erlaubt waere.
    assert ot.rest_frisch_lesen(w, ziel) == (["plan1.md"], None)
    (w.target / "neu").write_text("arbeit")
    b, grund = ot.rest_frisch_lesen(w, ziel)
    assert b is None and "kein reiner Rest mehr" in grund
    assert not (w.target / "plan1.md").exists()
    assert (w.target / "neu").read_text() == "arbeit"
    assert not w.git_aufrufe("--literal-pathspecs") and not w.effects


def test_t38_werkstueck_untracked(w, monkeypatch):
    # Werkstueck-Erkennung ist hier nicht das Ziel; Status bleibt echter Git-Aufruf.
    _git(w.target, "push", "-q", "origin", "HEAD:main")
    _git(w.target, "config", "status.showUntrackedFiles", "no")
    (w.target / "neu").write_text("arbeit")
    ziel = ot.Ziel(w.target, ZWEIG)
    werk = ot.Werkstueck(ziel, w.haupt, None)
    monkeypatch.setattr(ot, "werkstuecke_finden", lambda *a: [werk])
    b = ot.werkstuecke_pruefen(w, ot.Befund(ziel, "raeumbar", "CLOSED", "an", "Test"),
                               "ja", False, False, {})
    assert b.urteil == "Werkstueck ungesichert" and "neu" in b.unsauber
    assert not w.effects
