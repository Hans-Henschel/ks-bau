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


def _stand_leer(grenze, welt, reset):
    """Leser-Systemgrenze ersetzt, echte Stand-Bewertung mit gesetzter Uhr."""
    bewerten = ks.bewerte
    grenze.setattr(ks, "lesen", lambda **kw: dict(
        lesbar=True, hinweis="", konten=[], kurze_fenster=[],
        anbieter=[dict(anbieter="Command Code", prozent=100, fenster="Monat",
                       stand=ks.merker_zeit(START).isoformat(),
                       reset=ks.merker_zeit(reset).isoformat())]))
    grenze.setattr(ks, "bewerte", lambda *a, **kw: bewerten(
        *a, **dict(kw, jetzt=ks.merker_zeit(welt["uhr"]["t"]))))


def test_guthaben_beleg_24h(welt, monkeypatch, tmp_path):
    """E1 Zeitvertrag: echter Beleg, kein erfundener Reset, kein Ueberschreiben."""
    import build
    import go_nachpruefung as gn

    # #6084 Runde 3: je Belegzeile Bremse ausschliessen, auch ohne Typisierung.
    # Der Nachbartest prueft nur getypten Bremstext, nicht gemischte Kanaele.
    fehler = []
    bremse = "level=ERROR error.error=429: " + beispiele.BREMSE
    for feld in ("stderr_tail", "abbruch_beleg", "model_error", "note"):
        pfad = str(tmp_path / ("bremse-" + feld + ".json"))
        f = dict(finding("429: rate limit reached"), **{feld: bremse})
        gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=START,
                                    melder=lambda t: None)
        if pr.lies_sperren(pfad).get("commandcode", {}).get("grund") == pr.GRUND_GUTHABEN:
            fehler.append("Bremse als Guthaben: " + feld)
        # Auch eine ungetypte Bremse allein darf niemals 24 h ausloesen.
        pfad = str(tmp_path / ("ungetypt-" + feld + ".json"))
        f = dict(finding(""), strukturierter_fehler_art="",
                 abbruch_grund="kontingent_erschoepft", **{feld: bremse})
        gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=START,
                                    melder=lambda t: None)
        if pr.lies_sperren(pfad).get("commandcode", {}).get("grund") == pr.GRUND_GUTHABEN:
            fehler.append("Ungetypte Bremse als Guthaben: " + feld)
        # Eine getrennte echte Guthaben-Zeile bleibt trotz Bremse gueltig.
        pfad = str(tmp_path / ("gemischt-" + feld + ".json"))
        f = dict(finding(LEER), **{feld: bremse})
        gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=START,
                                    melder=lambda t: None)
        if pr.lies_sperren(pfad)["commandcode"]["grund"] != pr.GRUND_GUTHABEN:
            fehler.append("Echte Guthaben-Zeile verloren: " + feld)
    # #6084: mehrere Befunde desselben Kontos, Reihenfolge darf nichts aendern.
    for umgekehrt in (False, True):
        pfad = str(tmp_path / ("reihenfolge-%s.json" % umgekehrt))
        befunde = [dict(finding("commandcode API error (429): rate limit reached. Resets in 0hr 30min"),
                        abbruch_grund="kontingent_erschoepft"), finding()]
        if umgekehrt:
            befunde.reverse()
        meldungen = []
        gc._merke_kontingent_sperren(befunde, pfad=pfad, jetzt=START,
                                    melder=meldungen.append)
        eintrag = pr.lies_sperren(pfad)["commandcode"]
        if eintrag["grund"] != pr.GRUND_GUTHABEN or eintrag["bis"] != START + TAG:
            fehler.append("Guthaben nach anderem Limit verloren: %s" % umgekehrt)
        # #6084 Runde 5: nicht nur die Datei, jeder Befund muss die spaetere
        # Wiederwahl tragen; der Bremse-Nachbartest prueft keine Sammelbefunde.
        bis = ks.bis_kurz(ks.merker_zeit(START + TAG))
        if any(f.get("guthaben_wiederwahl") != bis for f in befunde):
            fehler.append("Befund ohne Guthaben-Stand: %s" % umgekehrt)
        if gc._nicht_pruefbar_nach_lauf(befunde) != bis:
            fehler.append("Sammelbefunde melden zu fruehe Rueckkehr")
        if any("kein Ausschluss" in t for t in meldungen):
            fehler.append("Weiche Meldung trotz Guthaben: %s" % umgekehrt)
        # Auch im naechsten Lauf gilt der gespeicherte Grund, ohne neue
        # Guthaben-Absage; verworfene Versuche gehoeren zum selben Endstand.
        alt = dict(finding("commandcode API error (429): rate limit reached. Resets in 0hr 30min"),
                   abbruch_grund="kontingent_erschoepft")
        verworfen = finding(beispiele.BREMSE)
        meldungen = []
        gc._merke_kontingent_sperren(
            [alt], verworfen=[verworfen], pfad=pfad, jetzt=START + 1,
            melder=meldungen.append)
        if any(f.get("guthaben_wiederwahl") != bis for f in (alt, verworfen)):
            fehler.append("Aktiver Guthaben-Grund nicht weitergereicht")
        if gc._nicht_pruefbar_nach_lauf([alt]) != bis:
            fehler.append("Anderes Fenster verkuerzt aktive Guthaben-Rueckkehr")
        if any("kein Ausschluss" in t for t in meldungen):
            fehler.append("Weiche Meldung bei gespeichertem Guthaben-Grund")
    assert fehler == []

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
    # #6084 Runde 3: automatische Reserve trotz Guthaben-Luecke; der
    # Override-Fall oben startet bewusst und faengt diesen Fehler nicht.
    reserve_aufrufe = []
    paar, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
        reserve_fn=lambda: reserve_aufrufe.append(1) or [dict(cli=G[0], model=G[1])],
        rotation_pfad=welt["pfad"], melder=lambda t: None, statistik=stat)
    assert reserve_aufrufe == [1]
    assert set(paar) == {B, G} and quelle.endswith("+zen-reserve")
    assert {e[:2] for e in stat["guthaben_leer"]} == {A}
    # Ohne hilfreiche Reserve bleibt die Wiederwahlzeit benannt.
    meldungen = []
    paar, _, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
        reserve_fn=lambda: [], rotation_pfad=welt["pfad"],
        melder=meldungen.append, statistik=stat)
    assert paar == [B]
    assert gc._nicht_pruefbar_ausschluss(stat, 2) == bis
    assert any("commandcode" in t and bis in t for t in meldungen)
    # #6084 Runde 5: voller Stand bleibt Stand-Fall (keine Zen-Reserve),
    # Override startet bewusst, nennt aber die spaetere beider Zeiten.
    for reset in (START + TAG // 2, START + 2 * TAG):
        with monkeypatch.context() as grenze:
            _stand_leer(grenze, welt, reset)
            meldungen, reserve_aufrufe, stat = [], [], {}
            paar, _, _ = gc.waehle_pairing(
                "claude", pruefer_override={0: A},
                kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
                rotation_pfad=welt["pfad"], melder=meldungen.append)
            spaeter = ks.bis_kurz(ks.merker_zeit(max(reset, START + TAG)))
            assert set(paar) == {A, B}
            assert any("Override" in t and "Guthaben" in t and spaeter in t
                       for t in meldungen)
            paar, _, _ = gc.waehle_pairing(
                "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
                reserve_fn=lambda: reserve_aufrufe.append(1) or [],
                rotation_pfad=welt["pfad"], melder=lambda t: None, statistik=stat)
            assert paar == [B] and reserve_aufrufe == []
            assert stat["guthaben_leer"] == []
            assert gc._nicht_pruefbar_ausschluss(stat, 2) == spaeter


def test_konsumenten_und_rueckkehr(welt, monkeypatch, tmp_path, capsys):
    """E1: echte Konsumentenketten, Rueckkehr und weicher Graph-Reservefall."""
    # #6468: Dieser Guthaben-Vertrag setzt den automatischen DeepSeek-Pin voraus;
    # nur den unabhaengigen Ersatz-Nachrang abschalten, Zusicherungen unveraendert.
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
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

    # #6084 Runde 5: Stand und Merker gemeinsam, beide Zeit-Reihenfolgen.
    # Der Bremse-Nachbartest faehrt weder Stand-Bewertung noch Wahl-Wege.
    merke(welt, A, LEER)
    for reset in (START + TAG // 2, START + 2 * TAG):
        with monkeypatch.context() as grenze:
            _stand_leer(grenze, welt, reset)
            grenze.setattr(mk, "kategorie_quelle", gc._pruefkarte)
            spaeter = ks.merker_zeit(max(reset, START + TAG))
            for weg, (paare, stat, meldungen) in beispiele.wahlen(welt, [A]).items():
                assert paare == [], weg
                assert stat["guthaben_leer"] == [], weg
                assert ks.zeitpunkt(stat["kontingent_leer"][0][3]) == spaeter, weg
                assert any(ks.bis_kurz(spaeter) in t for t in meldungen), weg
            for rolle in ("bauer", "pruefer"):
                wahl = es.waehle(
                    rolle, rotation_pfad=welt["pfad"],
                    kontingent=ks.lies(),
                    kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
                    freigabe_fn=lambda *a: (True, ""), melder=lambda t: None)
                assert wahl.cli is None and wahl.kontingent_bis == spaeter

    # #6084 Runde 3: ohne gespeicherten Merker keine erfundene 24-h-Zusage.
    # Der Nachbartest kennt nur den erfolgreichen Schreibweg mit Rueckkehr.
    ohne_merker = pl._nicht_pruefbar_text(
        "nicht pruefbar: Kontingent", {"commandcode": ""}, [], [finding()])
    assert "24 Stunden" not in ohne_merker and "Wiederwahl" not in ohne_merker
    assert "anderen freigegebenen Weg nutzen" in ohne_merker
    for zone in ("", " UTC", " CET", " CEST"):
        rueckkehr = "2033-05-19 03:33" + zone
        f = dict(finding(), guthaben_wiederwahl=rueckkehr)
        assert gc._nicht_pruefbar_nach_lauf([f]) == rueckkehr
        text = pl._nicht_pruefbar_text(
            "nicht pruefbar: Kontingent", {"commandcode": ""}, [], [f])
        zeile = "- gegencheck · exit 1 · 0.001 s · " + text
        treffer = pl.MELDUNG_NICHT_PRUEFBAR.fullmatch(zeile)
        assert treffer is not None, zeile
        assert rueckkehr in treffer.group(1)
    assert pl.MELDUNG_NICHT_PRUEFBAR.fullmatch(
        "- gegencheck · exit 1 · 0.001 s · " + ohne_merker)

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
                        lambda fn=None: fn() if fn else [
                            dict(cli=c, model=m) for c, m in pool])
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    def worker_wahl(self, *, benutzt=()):
        # Die bisherige Routing-Attrappe erklaert genau pool fuer freigegeben.
        worker_karte = {p: dict(karte[p], freigabe={"routing"}) for p in pool}
        with monkeypatch.context() as grenze:
            grenze.setattr(mk, "kategorie_quelle", lambda: worker_karte)
            return es.waehle("worker", benutzt=benutzt, kontingent=ks.lies(),
                             rotation_pfad=welt["pfad"])

    monkeypatch.setattr(ws.Aussen, "waehle", worker_wahl)
    merke(welt, A, LEER)
    # #6084 Runde 4: automatisch festgehalten ist keine bewusste Probe.
    # Nachbar test_pflege01_bauerwechsel_und_override_vorrang prueft nur den
    # Slot-Vorrang, nicht den aktiven Guthaben-Grund. Git-Unterlagen und
    # Fremd-CLI sind Systemgrenzen; Merker, Kontozuordnung und Node bleiben echt.
    merke(welt, G, GO_LIMIT)
    with monkeypatch.context() as grenze:
        aufrufe = []

        def gegencheck_start(cmd, **kwargs):
            aufrufe.append(cmd)
            if cmd[0] == "git":  # #6303: die Pruef-Unterlagen lesen Bytes
                return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")

        grenze.setattr(gp, "_auftrag_mit_diff", lambda *a: "")
        grenze.setattr(gp.subprocess, "run", gegencheck_start)
        state = dict(welle_id="TEST-guthaben-6084", set_id="ticket-6084",
                     workspace_root=str(tmp_path), prompt_file="", native="claude",
                     build_model=B[1], pruefer_paar_bauer=B[1],
                     pruefer_paar_fest=[(0, *A), (1, *G)])
        # #6084, Hans laedt nicht nach: nur Aufrufer-Vorgaben sind bewusst;
        # Eskalations-Pins samt Denkstufe duerfen den Ausschluss nicht umgehen.
        for quelle in ("paar", "eskalation", "aufrufer"):
            capsys.readouterr()
            gp.pruefen_node(dict(
                state,
                pruefer_override=[] if quelle == "paar" else [(0, *A), (1, *G)],
                effort_override=[(0, "high"), (1, "low")],
                aufrufer_vorgaben={
                    "pruefer_override": [(0, *A)] if quelle == "aufrufer" else [],
                    "effort_override": []}))
            pins = [aufrufe[-1][i + 1] for i, arg in enumerate(aufrufe[-1])
                    if arg == "--pruefer-override"]
            erwartet = (["0=%s:%s" % A, "1=%s:%s" % G]
                        if quelle == "aufrufer" else ["1=%s:%s" % G])
            assert pins == erwartet
            efforts = [aufrufe[-1][i + 1] for i, arg in enumerate(aufrufe[-1])
                       if arg == "--effort-slot"]
            assert efforts == (["0=high", "1=low"] if quelle == "aufrufer"
                               else ["1=low"])
            stderr = capsys.readouterr().err
            if quelle != "aufrufer":
                assert "commandcode" in stderr and "guthaben" in stderr.lower()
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
        # #6084, Hans laedt nicht nach: Reserve bleibt Bestandsliste, aber
        # Guthaben darf nicht als weicher letzter Ausweg beworben werden.
        assert not any("commandcode" in t and "stehen HINTEN" in t
                       for t in meldungen)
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
    # #6084: Ersatz greift ebenfalls nach Zen, bevor er wegen Guthaben endet.
    monkeypatch.setattr(es, "_zen_reserve_default",
                        lambda: [dict(cli=G[0], model=G[1])])
    ent = _ersatz_entscheidung(_report(
        1, [_finding(adapter_exit=1, verdict=None, cli=B[0], model=B[1])]))
    assert not ent.abbruch and ent.pruefer_override == [(0, *G)]
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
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
