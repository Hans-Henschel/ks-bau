"""B'5.5 V1/V2: Schliessen, Wiederoeffnen, Ruecknahme, Marke `laeuft`.

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
from types import SimpleNamespace

import pytest
import verworfen_ks_bau_welt
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
from test_orca_ticket_ruhen import StartTerminals, sitzung
from test_orca_ticket_verworfen_ks_bau_beispiele import lauf
from verworfen_ks_bau_welt import fertig, inj_git, steht, vorbereiten


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Vorfahrbelege, Pushes und Worktree-Registrierungen statt behaupteter Sicherung",
    zustaendig="ticket-6092",
)

bauen = verworfen_ks_bau_welt.bauen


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
