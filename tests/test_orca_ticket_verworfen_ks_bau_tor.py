"""B'5.5 V1/V2: Praxis-Marke, Merge-Beleg, Landungs-Stand, Weg-Erkennung, normales Ende, `--rechner`-Weitergabe.

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
import json
import shutil
from types import SimpleNamespace

import pytest
import verworfen_ks_bau_welt
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, Welt as AltWelt, _git
from test_orca_ticket_verworfen_ks_bau_beispiele import lauf
from verworfen_ks_bau_welt import fertig, inj_git, steht


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Vorfahrbelege, Pushes und Worktree-Registrierungen statt behaupteter Sicherung",
    zustaendig="ticket-6092",
)

bauen = verworfen_ks_bau_welt.bauen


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


def test_ende_rechner_ohne_verworfen_gleicher_aufruf(bauen, monkeypatch):
    w = bauen()
    texte = []
    monkeypatch.setattr(ot, "fern_lauf", lambda *a, **kw: texte.append(a[4]) or "fertig")
    args = SimpleNamespace(ticket=int(NR), rechner="zielrechner", hans_wort="ja", pruefen=False, verworfen=False)
    ot.fern_beenden(w, args)
    assert texte == [f"fern_beenden_vor_ort(Naht(), {NR!r}, 'ja', False, 'zielrechner', None, ordnerlos_erlaubt=False)"]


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
