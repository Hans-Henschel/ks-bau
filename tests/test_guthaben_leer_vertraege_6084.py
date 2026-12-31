"""#6084: Zeitvertrag, bewusste Probe und echte Konsumenten mit fester Uhr.

Faengt Merker und Wahl-Wege, nicht den echten Anbieter oder dessen Auffuellen.
Naechster Bestandstest: test_bremse_kurz_merken_6187::
test_leeres_konto_und_laengere_sperre_gehen_vor; hier zusaetzlich andere
Schreiber, Ueberschreibschutz, Override und konsumierende Aufrufketten.
"""
from types import SimpleNamespace

import pytest

import test_guthaben_leer_6084 as beispiele
from test_guthaben_leer_6084 import (
    A, B, G, LEER, START, TAG, GO_LIMIT, merke,
    gc, es, ks, pr, mr,
)

welt = beispiele.welt


def finding(text=LEER):
    return dict(cli=A[0], model=A[1], adapter_exit=1, returncode=1,
                verdict=None, raw_output="", note="", stderr_tail="",
                abbruch_beleg="", abbruch_grund="opencode_strukturierter_fehler",
                strukturierter_fehler_art="provider", strukturierter_fehler_text=text)


def test_guthaben_beleg_24h(welt, monkeypatch, tmp_path):
    """E1 Zeitvertrag: echter Beleg, kein erfundener Reset, kein Ueberschreiben."""
    import build
    import go_nachpruefung as gn

    f = finding()
    gc._merke_kontingent_sperren([f], pfad=welt["pfad"], jetzt=START,
                                melder=lambda t: None)
    original = pr.lies_sperren(welt["pfad"])["commandcode"]
    assert original["bis"] == START + TAG
    assert original["grund"] != "kontingent_erschoepft"
    assert original["fenster_ende"] == "unbekannt"
    assert f["fenster_ende"] == "unbekannt"
    assert "guthaben_wiederwahl" in f
    # Andere Limits mit und ohne Fensterinformationen duerfen weder Beleg noch
    # Grund oder bis aendern, auch nicht bei einer laengeren Dauer.
    for info in (None, {}, {}):
        welt["uhr"]["t"] += 100
        pr.merke_sperre("commandcode", grund="anderes_limit", beleg="anderer Beleg",
                       dauer_s=TAG, jetzt=welt["uhr"]["t"], pfad=welt["pfad"],
                       limit_info=info, melder=lambda t: None)
        stand = pr.lies_sperren(welt["pfad"])["commandcode"]
        for feld in ("bis", "grund", "beleg"):
            assert stand[feld] == original[feld]
        if info is not None:
            assert "gemeldet" in info and "fenster_ende" in info
    geschrieben, marke, _, _ = pr.akte_schreibe(
        "commandcode", "unbekannt", lambda key: key, pfad=welt["pfad"],
        melder=lambda t: None)
    assert geschrieben
    pr.merke("claude", [B], pfad=welt["pfad"], melder=lambda t: None)
    stand = pr.lies_sperren(welt["pfad"])["commandcode"]
    assert stand["akte_gemeldet"] == marke
    for feld in ("bis", "grund", "beleg"):
        assert stand[feld] == original[feld]
    welt["uhr"]["t"] += 100
    merke(welt, A, LEER)
    erneuert = pr.lies_sperren(welt["pfad"])["commandcode"]
    assert erneuert["bis"] == welt["uhr"]["t"] + TAG
    assert erneuert["bis"] > original["bis"]
    assert erneuert["fenster_ende"] == "unbekannt"

    # Beide echten Weiterreicher schreiben denselben Grund und dieselben 24 h.
    for name in ("bau", "go"):
        pfad = str(tmp_path / (name + ".json"))
        monkeypatch.setenv(pr.SPEICHER_ENV, pfad)
        f = finding()
        if name == "bau":
            build._merke_bau_kontingent(f)
        else:
            gn.kontingent_merken(f, SimpleNamespace(merke=lambda *a: True))
        eintrag = pr.lies_sperren(pfad)["commandcode"]
        assert eintrag["bis"] == welt["uhr"]["t"] + TAG
        assert eintrag["grund"] == original["grund"]
        assert eintrag["fenster_ende"] == "unbekannt"

    # 429 / insufficient_quota oder ein Zitat ohne Anbieterkanal reichen nicht.
    for i, f in enumerate((finding("429: insufficient_quota"),
                           dict(finding(), strukturierter_fehler_art="local"))):
        pfad = str(tmp_path / ("kein-guthaben%d.json" % i))
        gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=START,
                                    melder=lambda t: None)
        assert pr.lies_sperren(pfad, jetzt=START).get(
            "commandcode", {}).get("grund") != original["grund"]
    # Ein anderer aktiver Grund wird durch eine neue echte Absage ersetzt.
    monkeypatch.setenv(pr.SPEICHER_ENV, welt["pfad"])
    welt["uhr"]["t"] = START + TAG + 1
    pr.merke_sperre("commandcode", grund="anderes_limit", dauer_s=100,
                   pfad=welt["pfad"], melder=lambda t: None)
    merke(welt, A, LEER)
    assert pr.lies_sperren(welt["pfad"])["commandcode"]["bis"] == welt["uhr"]["t"] + TAG
    # Abgelaufene Fremdfenster bleiben nur fuer Schreiber mit Melde-/Aktenmarke
    # sichtbar, niemals wieder als aktive Sperre.
    welt["uhr"]["t"] += TAG + 1
    assert pr.lies_sperren(welt["pfad"]) == {}
    assert "commandcode" in pr.lies_sperren(welt["pfad"], auch_abgelaufene=True)


def test_override_mit_hinweis(welt, monkeypatch):
    """E1 Override startet, Erfolg hebt den automatischen Ausschluss nicht auf."""
    import build

    merke(welt, A, LEER)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    meldungen = []
    vorher = pr.lies_sperren(welt["pfad"])["commandcode"]
    paar, quelle, _ = gc.waehle_pairing(
        "claude", pruefer_override={0: A},
        kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
        reserve_fn=lambda: pytest.fail("Override braucht keine Reserve"),
        rotation_pfad=welt["pfad"], melder=meldungen.append)
    assert set(paar) == {A, B} and "override" in quelle
    bis = ks.bis_kurz(ks.merker_zeit(START + TAG))
    assert any("Override" in t and "commandcode" in t and "Guthaben" in t
               and bis in t for t in meldungen)
    build._merke_bau_kontingent(dict(
        finding(), adapter_exit=0, returncode=0, verdict="GO",
        strukturierter_fehler_art="", strukturierter_fehler_text=""))
    assert pr.lies_sperren(welt["pfad"])["commandcode"] == vorher
    stat = {}
    assert gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
        rotation_pfad=welt["pfad"], statistik=stat, melder=lambda t: None) == []


def test_konsumenten_und_rueckkehr(welt, monkeypatch, tmp_path):
    """E1: echte Konsumentenketten, Rueckkehr und weicher Graph-Reservefall."""
    import build
    import graph_prototype_w_graph2 as gp
    import go_nachpruefung as gn
    import holdout_probe as hp
    import worker_start as ws
    import go_sichtung_lauf as gs
    import modellkarte as mk
    import praxis_lauf as pl
    import cockpit_quellen as cq
    import cockpit_erzeuger as ce
    from test_kontingent_wahl import _ersatz_entscheidung, _report, _finding

    pool = [A]
    karte = gc._pruefkarte()
    original = es.kandidaten

    def kandidaten(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn",
                      lambda: [dict(cli=c, model=m) for c, m in pool])
        kw.setdefault("freigabe_fn", lambda *a: (True, ""))
        return original(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(gc, "zugangsliste",
                        lambda fn=None: [dict(cli=c, model=m) for c, m in pool])
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(ws.Aussen, "routing_freigegebene", lambda self: pool)
    merke(welt, A, LEER)
    welt["stand"]["art"] = "unlesbar"
    bis = ks.bis_kurz(ks.merker_zeit(START + TAG))
    # #6084 Runde 2: Bestand/Gegenrechnung startet nichts. Der Guthaben-Merker
    # darf hier weder die Zaehlung verkuerzen noch den weichen Rang verlieren.
    for rolle in ("bauer", "pruefer"):
        meldungen, statistik = [], {}
        liste = es.kandidaten(
            rolle, kontingent=False, statistik=statistik,
            rotation_pfad=welt["pfad"], melder=meldungen.append)
        assert [(k["cli"], k["model"]) for k in liste] == [A]
        assert statistik["kontingent_leer"] == []
        assert any("commandcode" in t and "stehen HINTEN" in t for t in meldungen)
    for gegenrechnung in (False, True):
        meldungen, statistik = [], {}
        liste = gc.kandidaten_pruefer(
            "claude", kontingent=False, kontingent_gegenrechnung=gegenrechnung,
            rotation_pfad=welt["pfad"], statistik=statistik, melder=meldungen.append)
        assert [(k["cli"], k["model"]) for k in liste] == [A]
        assert statistik["kontingent_leer"] == []
        assert any("commandcode" in t and "stehen HINTEN" in t for t in meldungen)
    # Mit freiem zweiten Konto muss das Guthaben-Konto in beiden Sichten hinten
    # stehen, nicht bloss in der Ein-Konto-Liste erhalten bleiben.
    pool.append(B)
    for rolle in ("bauer", "pruefer"):
        liste = es.kandidaten(rolle, kontingent=False, rotation_pfad=welt["pfad"],
                              melder=lambda t: None)
        assert [(k["cli"], k["model"]) for k in liste] == [B, A]
    liste = gc.kandidaten_pruefer(
        "claude", kontingent=False, rotation_pfad=welt["pfad"],
        melder=lambda t: None)
    assert [(k["cli"], k["model"]) for k in liste] == [B, A]
    pool[:] = [A]
    info = {}
    assert build._waehle_bau_modell(wahl_info=info, melder=lambda t: None) is None
    assert info == {"kontingent_bis": bis}
    profil = {"stationen": {"bauer": {"erstwahl": True}}}
    for call in (
            lambda: gp.erstwahl("bauer", profil),
            lambda: hp._erster_kandidat("pruefer", ()),
            lambda: gn.modell_waehlen(B[1]),
            lambda: ws.modell_waehlen(ws.Aussen(tmp_path))):
        with pytest.raises((ValueError, RuntimeError, ws.WorkerFehler)) as exc:
            call()
        assert bis in str(exc.value)
    # Die pruefende Rolle des neuen gemeinsamen Wahlwegs darf den Merker
    # ebenso wenig umgehen (dauerhaft bleibt ausdruecklich nur Bestandssicht).
    wahl = es.waehle("pruefer", rotation_pfad=welt["pfad"],
                     kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
                     freigabe_fn=lambda *a: (True, ""), melder=lambda t: None)
    assert wahl.cli is None
    assert ks.bis_kurz(wahl.kontingent_bis) == bis
    # Ersatz-Gegenrechnung darf die fehlende Familie erklaeren, nie starten.
    ent = _ersatz_entscheidung(_report(
        1, [_finding(adapter_exit=1, verdict=None, cli=B[0], model=B[1])]))
    assert ent.abbruch and ent.kontingent_bis == bis
    # Reale GO-Sichtung reicht den bestehenden Nachprueferweg durch.
    akten = []
    monkeypatch.setattr(gs, "ausfall_ablegen", lambda *a: akten.append(a))
    zaehler = {"ausfall": 0}
    gs.gruppe_sichten(6084, [object()], B[1], zaehler)
    assert zaehler["ausfall"] == 1 and bis in akten[0][-1]
    monkeypatch.setattr(ce, "ausgabeort", lambda: tmp_path / "cockpit")
    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda **kw: [dict(cli=c, model=m) for c, m in pool])
    # #6084, Hans laedt nicht nach: automatische Wahl sperrt, Bestandszaehlung
    # bleibt unveraendert und zeigt das vorhandene Konto weiterhin an.
    bauer, pruefer = cq.modell_kandidaten()
    assert [(k["cli"], k["model"]) for k in bauer] == [A]
    assert [(k["cli"], k["model"]) for k in pruefer] == [A]
    # Graph: nur wegen Guthaben fehlt A; G bleibt trotz weichem Limit waehlbar.
    pool.append(G)
    merke(welt, G, GO_LIMIT)
    assert gp.erstwahl("bauer", profil) == G
    pool[:] = [A]
    # Guthaben ist kein bekannter Reset; Praxis trennt Go und insufficient credits.
    f = finding()
    gc._merke_kontingent_sperren([f], melder=lambda t: None)
    assert pl._freigabe_zeit(f) == ""
    text = pl._nicht_pruefbar_text("nicht pruefbar: Kontingent",
                                  {"commandcode": ""}, [], [f])
    assert "Wiederwahl" in text and "aufladen" not in text and "24" not in text
    go = finding("Your OpenCode Go limit is used up; balance is empty")
    text = pl._nicht_pruefbar_text("nicht pruefbar: Kontingent",
                                  {"opencode-go": ""}, [], [go])
    assert "Anbieterzeit" in text and "24 Stunden" not in text
    welt["uhr"]["t"] += TAG + 1
    assert hp._erster_kandidat("pruefer", ())["model"] == A[1]
