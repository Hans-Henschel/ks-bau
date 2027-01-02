"""Tests wartet_marke.py (Ticket #1083): Lesung der juengsten Zeile, Abgleich mit gh-Attrappe, Testsperre,
Aufruf aus `ticket_sitzung._board_abgleich`, Form des Workflows. Kein Netz."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import wartet_marke as wm  # noqa: E402

M = "wartet-auf-hans"


def _view_kommentar(body, zeit="2026-12-18T12:00:00Z"):
    """Echte gh issue view --json comments-Felder; updatedAt gibt es nur in GraphQL."""
    return {"author": {"login": "hans"}, "authorAssociation": "OWNER", "body": body,
            "createdAt": zeit, "id": "IC_nichts", "includesCreatedEdit": False,
            "isMinimized": False, "minimizedReason": None, "reactionGroups": [],
            "url": "https://example.test/issues/877#issuecomment-1", "viewerDidAuthor": False}


@pytest.mark.parametrize("fall", ["geaendert", "unveraendert", "kommentar_bearbeitet"])
def test_e3_10_einzelweg_und_massenlauf_echte_kommentarform(monkeypatch, capsys, fall):
    """T-E3-9 hatte updatedAt im view-Fake und konnte den Schemafehler nicht sehen."""
    import copy
    import ticket_sitzung as ts
    import schliessen_gegenprobe as sg
    t, antwort, _, _ = _e3_welt(aktuell="Alte Frage" if fall == "unveraendert" else "Neue Frage")
    t["comments"] = [_view_kommentar("## Stand 2026-12-18 (ticket-877)\nWartet auf Hans: Nichts")]
    bearbeitet = "2026-12-20T00:00:00Z" if fall == "kommentar_bearbeitet" else t["comments"][0]["createdAt"]
    antwort["data"]["kommentar"] = {"id": "IC_nichts", "updatedAt": bearbeitet}
    gql_ticket = copy.deepcopy(t)
    gql_ticket["comments"] = {"totalCount": 1, "nodes": [dict(t["comments"][0], updatedAt=bearbeitet)]}
    gql_ticket["labels"] = {"totalCount": 0, "nodes": []}
    seiten = [{"data": {"repository": {"issues": {"totalCount": 1,
                "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [gql_ticket]}}}}]
    calls = []
    def gh(*args):
        calls.append(args)
        if args[:2] == ("issue", "view"):
            return json.dumps(t)
        assert args[:2] == ("api", "graphql")
        return json.dumps(seiten if "--paginate" in args else antwort)
    massen, fehler = wm.tickets_lesen(gh)
    assert not fehler
    erg_mass, erg_einzeln = wm.Ergebnis(nur_gezeigt=True), wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, massen[0], erg_mass, True)
    einzel = wm._ticket_view(gh, 877)
    wm._ein_ticket(gh, einzel, erg_einzeln, True)
    erwartet = fall == "geaendert"
    assert bool(erg_mass.gesetzt) == bool(erg_einzeln.gesetzt) == erwartet
    # Runde 10: Zwischenfassung vor Kommentar-Korrektur ist unklar (T-E3-20), nicht still bestaetigt.
    assert bool(erg_mass.widersprueche) == bool(erg_einzeln.widersprueche) == (fall != "unveraendert")
    assert all("updatedAt" not in k for k in einzel["comments"])
    monkeypatch.setattr(ts, "_gh", gh)
    assert bool(ts._wartet_fund(einzel["body"], einzel["comments"], nr=877)) == erwartet
    h = wm.historie_fuer(gh, 877, einzel["body"], einzel["comments"])
    assert sg.gegenprobe(einzel, historie=h)[0] == (sg.URTEIL_GESPERRT if erwartet else sg.URTEIL_DURCH)
    # Runde 10: Die Kommentar-Korrektur nach einer Zwischenfassung macht den Zeitbeleg unbekannt.
    assert ("WARNUNG" in capsys.readouterr().err) == (fall == "kommentar_bearbeitet")
    # Je Historienlesung genau EIN Netzaufruf fuer Text und massgeblichen Kommentar.
    historie_calls = [a for a in calls if a[:2] == ("api", "graphql") and "--paginate" not in a]
    assert len(historie_calls) == 4
    assert all("updatedAt" in a[-1] and "kommentar=IC_nichts" in a for a in historie_calls)


@pytest.mark.parametrize("verlauf", ["neue_frage", "zurueckgesetzt", "nur_rest", "keine_fassung"])
def test_T_E3_20_korrigierter_nichts_kommentar_haelt_warnung(verlauf):
    """T-E3-10 prueft Schema-Gleichheit, nicht die unklare Reihenfolge nach Kommentar-Korrektur."""
    import copy
    t, antwort, _, _ = _e3_welt(aktuell="Alte Frage" if verlauf != "neue_frage" else "Neue Frage")
    erstellt = "2026-12-19T10:00:00Z"
    bearbeitet = "2026-12-19T12:00:00Z"
    t["comments"] = [_view_kommentar("Wartet auf Hans: Nichts", erstellt)]
    antwort["data"]["kommentar"]["updatedAt"] = bearbeitet
    edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
    edits["nodes"] = [edits["nodes"][0]]
    if verlauf != "keine_fassung":
        text = ("## Wartet auf Hans\nNeue Frage" if verlauf in ("neue_frage", "zurueckgesetzt")
                else "## Wartet auf Hans\nAlte Frage\n## Rest\nKorrektur")
        edits["nodes"].append({"editedAt": "2026-12-19T11:00:00Z", "diff": text})
    if verlauf == "zurueckgesetzt":
        edits["nodes"].append({"editedAt": "2026-12-19T11:30:00Z", "diff": t["body"]})
    edits["totalCount"] = len(edits["nodes"])
    gql_ticket = copy.deepcopy(t)
    gql_ticket["comments"] = {"totalCount": 1, "nodes": [dict(t["comments"][0], updatedAt=bearbeitet)]}
    gql_ticket["labels"] = {"totalCount": 0, "nodes": []}
    seiten = [{"data": {"repository": {"issues": {"totalCount": 1,
                "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [gql_ticket]}}}}]
    def gh(*args):
        if args[:2] == ("issue", "view"):
            return json.dumps(t)
        assert args[:2] == ("api", "graphql")  # keine echten gh-/Schreibaufrufe
        return json.dumps(seiten if "--paginate" in args else antwort)
    massen, fehler = wm.tickets_lesen(gh)
    assert fehler == []
    # Router-Entscheid Runde 13: JEDE Fassung im Bearbeitungsfenster ist unbekannt,
    # auch eine reine Rest-Korrektur; keine Sonderfall-Ausnahme mehr.
    unklar = verlauf != "keine_fassung"
    for ticket in (massen[0], wm._ticket_view(gh, 877)):
        erg = wm.Ergebnis(nur_gezeigt=True)
        wm._ein_ticket(gh, ticket, erg, True)
        assert erg.gesetzt == [] and erg.entfernt == []
        assert erg.widersprueche == ([877] if unklar else [])
        assert any("unbekannt" in z for z in wm.meldungen(erg)) == unklar
        historie = wm.historie_fuer(gh, 877, ticket["body"], ticket["comments"])
        assert wm.vergleich_vor(historie, ticket["comments"])[0] == (None if unklar else "Alte Frage")


@pytest.mark.parametrize("verlauf,neu,unklar", [
    # Router-Entscheid Runde 13: Fenster bleibt unbekannt, auch bei spaeter neuer Zeile.
    ("nach_fenster", None, True),
    ("nach_fehlend", None, True),
    ("nur_fenster", None, True),
    ("fenster_zurueck", None, True),
    ("unveraendert", None, False),
    ("nur_nach", "Neue Frage", False),
    # Router-Entscheid Runde 13: keine Fassung <= createdAt ist unbekannt.
    ("keine_vorfassung", None, True),
    ("keine_nachfassung", None, True),
    ("nichts", None, False),
    ("status", None, False),
    ("rueckgrenze", None, True),
    ("unlesbar", None, True),
    ("ohne_updated", "Neue Frage", False),
])
def test_T_E3_21_fassungsregel_nach_kommentarfenster(monkeypatch, capsys, verlauf, neu, unklar):
    """Nachbar T-E3-20 hat KEINE neue Frage nach updatedAt trotz Aenderung im Fenster."""
    import schliessen_gegenprobe as sg
    import ticket_sitzung as ts
    import wartet_liste as wl

    t, antwort, gh, _ = _e3_welt()
    t0, t1, t2, t3, t4 = [f"2026-12-19T{h}:00:00Z" for h in ("08", "10", "11", "12", "13")]
    t["comments"] = [_view_kommentar("## Stand 2026-12-19 (ticket-877)\nWartet auf Hans: Nichts", t1)]
    antwort["data"]["kommentar"]["updatedAt"] = t3 if verlauf != "ohne_updated" else None
    aktuell = "Neue Frage"
    fassungen = [(t0, "Alte Frage"), (t2, "Fensterfrage"), (t4, aktuell)]
    if verlauf == "nach_fehlend":
        aktuell = "Alte Frage"
        fassungen = [(t0, aktuell), (t2, "Fensterfrage"), (t3, aktuell),
                     ("2026-12-19T12:30:00Z", ""), (t4, aktuell)]
    elif verlauf in ("nur_fenster", "keine_nachfassung"):
        fassungen = [(t0, "Alte Frage"), (t2, aktuell)]
        if verlauf == "nur_fenster":
            fassungen.append((t4, aktuell))
    elif verlauf == "fenster_zurueck":
        aktuell = "Alte Frage"
        fassungen = [(t0, aktuell), (t2, "Fensterfrage"), (t3, aktuell), (t4, aktuell)]
    elif verlauf in ("unveraendert", "status"):
        aktuell = "Alte Frage"
        fassungen = [(t0, aktuell), (t4, aktuell + ("\nErledigt: x\nWieder offen: y" if verlauf == "status" else ""))]
    elif verlauf == "nur_nach":
        fassungen = [(t0, "Alte Frage"), (t4, aktuell)]
    elif verlauf == "keine_vorfassung":
        fassungen = [(t4, aktuell)]
    elif verlauf == "nichts":
        aktuell = "Nichts.\nAntwort liegt vor"
        fassungen[-1] = (t4, aktuell)
    t["body"] = "## Wartet auf Hans\n" + aktuell
    edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
    edits["nodes"] = [{"editedAt": z, "diff": "## Wartet auf Hans\n" + a} for z, a in fassungen]
    edits["totalCount"] = len(fassungen)
    if verlauf == "unlesbar":
        antwort["errors"] = [{"message": "Historie unlesbar"}]
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    zeit = t3 if verlauf == "rueckgrenze" else None
    gruende = wm.offene_gruende(t["body"], t["comments"], historie=historie, zeit=zeit)
    assert gruende == ([(None, wm.ORT_ABSCHNITT, neu)] if neu else [])
    if zeit is not None:
        assert wm._neuer_freier_stand(historie, t["comments"], zeit=zeit) is None
        return  # Heutige Verbraucher haben absichtlich keine Rueckgrenze.
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    assert erg.gesetzt == ([(877, neu)] if neu else [])
    assert t["labels"] == ([{"name": M}] if neu else [])
    assert erg.widersprueche == ([877] if neu or unklar else [])
    assert any("Kommentar-Stand gilt" in z for z in wm.meldungen(erg)) == unklar
    monkeypatch.setattr(ts, "_gh", gh)
    fund = ts._wartet_fund(t["body"], t["comments"], nr=877)
    assert (fund[1] if fund else None) == neu
    monkeypatch.setattr(wm, "tickets_lesen", lambda gh, **kw: ([t], []))
    assert [e["frage"] for e in wl.liste(gh).eintraege] == ([neu] if neu else [])
    assert sg.gegenprobe(t, historie=historie)[:2] == (
        (sg.URTEIL_GESPERRT, "S2") if neu else (sg.URTEIL_DURCH, ""))
    assert ("WARNUNG" in capsys.readouterr().err) == unklar


@pytest.mark.parametrize("status,offen", [("Wieder offen", True), ("Erledigt", False)])
def test_T_E3_22_status_im_abschnitt(status, offen):
    """Nachbar test_w2_r3_wieder_offen_und_erneute_erledigung hat nur Kommentar-Status."""
    body = "## Wartet auf Hans\n[richtung-1] Richtung entscheiden\n" + status + ": richtung-1 (neue Lage)"
    kommentare = _k("Erledigt: richtung-1" if offen else "Wieder offen: richtung-1")
    # Router-Entscheid Runde 13: Vertragsreihenfolge statt Abschnittsvorrang,
    # der spaetere Kommentar setzt den Status (benannte Grenze: keine Text-Zeitwertung).
    assert wm.offene_gruende(body, kommentare) == (
        [("richtung-1", wm.ORT_ABSCHNITT, "Richtung entscheiden")] if not offen else [])
    assert wm.freier_stand(wm._abschnitt(body)) == ""


def test_T_E3_23_historie_aus_ticket_repo(monkeypatch):
    """Nachbar T-E3-10 prueft Kommentar-Schema, nicht die Herkunft der GraphQL-Historie."""
    import welle_merge
    monkeypatch.setattr(welle_merge, "TICKET_REPO", "ticket-eigner/ticket-repo")
    monkeypatch.delenv("GH_REPO", raising=False)  # Vorgabe isoliert von expliziter Repo-Auswahl
    t, _, fake, calls = _e3_welt()
    assert wm.historie_fuer(fake, 877, t["body"], t["comments"]) is not None
    assert len(calls) == 1
    assert "owner=ticket-eigner" in calls[0] and "repo=ticket-repo" in calls[0]
    assert "owner={owner}" not in calls[0] and "repo={repo}" not in calls[0]


@pytest.mark.parametrize("kurz", [True, False])
def test_e3_11_wieder_kurz_keine_zweite_netzabfrage(tmp_path, monkeypatch, capsys, kurz):
    """test_schreibt_nichts_und_liest_den_stand_mit_einer_gh_abfrage hat keinen E3-Kandidaten."""
    from types import SimpleNamespace
    from test_ticket_wieder import Welt, _modul
    ts = _modul()
    w = Welt(ts, tmp_path)
    w.rolle("ticket")
    w.body = "## Wartet auf Hans\nNeue Frage"
    w.kommentare = [_view_kommentar("Wartet auf Hans: Nichts")]
    _, antwort, _, _ = _e3_welt()
    antwort["data"]["kommentar"] = {"id": "IC_nichts", "updatedAt": "2026-12-18T12:00:00Z"}
    calls, vorfahren_abrufe = [], []
    def wieder_gh_attrappe(*args, **kw):
        calls.append(args)
        return json.dumps(antwort) if args[:2] == ("api", "graphql") else w.gh(*args, **kw)
    monkeypatch.setattr(ts, "_gh", wieder_gh_attrappe)
    # #5423: wieder liest REST ueber die gemeinsame halte_tafel-Naht.
    from _gh_kommentar_seiten import rest_antwort

    def rest(args, zeit, eingabe=None):
        if any("{eigen: issue(" in a for a in args):   # #5615: Vorfahren-Abruf, hier ohne Eltern-Ticket
            vorfahren_abrufe.append(args)
            return json.dumps({"data": {"repository": {"eigen": {"parent": None}}}}), None
        return json.dumps(rest_antwort(args, json.loads(wieder_gh_attrappe(*args, zeit=zeit)))), None

    monkeypatch.setattr(ts.halte_tafel, "_gh", rest)
    monkeypatch.setattr(ts, "_wieder_git", w.git)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", lambda zeit=None: w.tafel)
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: "877")
    text = ts._wieder_text(SimpleNamespace(kurz=kurz), tmp_path)
    # #5423: Kopf + erste REST-Seite; nur voll zusaetzlich ein Historien-Abruf.
    assert len(calls) == (2 if kurz else 3)
    assert len(vorfahren_abrufe) == 1
    assert ("Text-Verlauf nicht geprüft" in text) == kurz
    assert ("Neue Frage" in text) != kurz
    capsys.readouterr()


# E3: echte Abgleich-/Konsumentenwege, nur die gh-Systemgrenze ist eine Attrappe.
def _e3_welt(vorher="Alte Frage", aktuell="Neue Frage", fassungen=True):
    body = "## Wartet auf Hans\n" + aktuell
    t = _t(877, body=body)
    # Runde 3: view hat kein updatedAt; der Zeitbeleg kommt im Historien-Abruf.
    t["comments"] = [_view_kommentar("Wartet auf Hans: Nichts")]
    nodes = ([{"editedAt": "2026-11-06T00:00:00Z", "diff": "## Wartet auf Hans\n" + vorher},
              {"editedAt": "2026-12-19T00:00:00Z", "diff": body}] if fassungen else [])
    antwort = {"data": {"kommentar": {"id": "IC_nichts", "updatedAt": "2026-12-18T12:00:00Z"},
                  "repository": {"issue": {"body": body, "createdAt": "2026-11-06T00:00:00Z",
                  "userContentEdits": {"totalCount": len(nodes), "nodes": nodes}}}}}
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        if args[:2] == ("issue", "edit"):
            assert args == ("issue", "edit", "877", "--add-label", M)
            t["labels"].append({"name": M})  # Schreiben ausschliesslich in der Fake-Schicht
            return ""
        assert args[:2] == ("api", "graphql")
        return json.dumps(antwort)
    return t, antwort, gh, aufrufe


@pytest.mark.parametrize("fassungen", [True, False])
def test_e3_1_unveraenderter_abschnitt_warnt_nicht(fassungen):
    """T-E3-1: auch eine Bearbeitung ausserhalb des Abschnitts ist kein Widerspruch."""
    t, antwort, gh, aufrufe = _e3_welt(aktuell="Alte Frage", fassungen=fassungen)
    if fassungen:
        antwort["data"]["repository"]["issue"]["userContentEdits"]["nodes"][-1]["diff"] += "\n## Rest\nneu"
    erg = wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, t, erg, True)
    assert erg.widersprueche == [] and erg.gesetzt == []
    assert len(aufrufe) == 1
    assert wm.abschnitt_vor(gh, 877, t["comments"][0]["createdAt"]) == "Alte Frage"
    # Kein Kandidat: kein zusaetzlicher Netz-Aufruf.
    t["comments"] = [{"body": "Wartet auf Hans: Andere Frage"}]
    wm._ein_ticket(gh, t, wm.Ergebnis(), True)
    assert len(aufrufe) == 2


@pytest.mark.parametrize("fehler", [None, "fehlt", "netz", "ueberlauf", "zeit_unbekannt",
                                   "graphql", "diff_null", "datum_falsch", "unvollstaendig"])
def test_e3_2_geaendert_oder_unlesbar_bleibt_sichtbar(fehler):
    """T-E3-2: echte Aenderung und unlesbare Geschichte bleiben laut."""
    t, antwort, gh, _ = _e3_welt()
    issue = antwort["data"]["repository"]["issue"]
    if fehler == "fehlt":
        del issue["userContentEdits"]
    elif fehler == "ueberlauf":
        issue["userContentEdits"]["totalCount"] = 101
    elif fehler == "zeit_unbekannt":
        issue["userContentEdits"]["nodes"].pop(0)
        issue["userContentEdits"]["totalCount"] = 1  # vollstaendig, aber keine Fassung vor dem Kommentar
    elif fehler == "graphql":
        antwort["errors"] = [{"message": "nicht lesbar"}]
    elif fehler == "diff_null":
        issue["userContentEdits"]["nodes"][0]["diff"] = None
    elif fehler == "datum_falsch":
        issue["userContentEdits"]["nodes"][0]["editedAt"] = "kein Datum"
    elif fehler == "unvollstaendig":
        issue["userContentEdits"]["totalCount"] = 3
    elif fehler == "netz":
        def gh(*args):
            raise SystemExit("Netz weg")
    erg = wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, t, erg, True)
    assert erg.widersprueche == [877]
    # Router-Entscheid Runde 13: ohne Vorher-Fassung unbekannt, nicht belegt neu.
    assert bool(erg.gesetzt) == (fehler is None)
    assert any("Fassungs-Zeit" in z for z in wm.meldungen(erg))
    vorher = wm.abschnitt_vor(gh, 877, t["comments"][0]["createdAt"])
    assert vorher == ("Alte Frage" if fehler is None else None)


def test_e3_3_geaenderter_stand_setzt_marke_und_erscheint_in_liste(monkeypatch):
    """T-E3-3: dieselbe Frage im Abgleich, in der Liste, im Lande-Fund und in lage."""
    import wartet_liste as wl
    import ticket_sitzung as ts
    t, _, gh, aufrufe = _e3_welt()
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    assert erg.gesetzt == [(877, "Neue Frage")]
    assert t["labels"] == [{"name": M}]
    monkeypatch.setattr(wm, "tickets_lesen", lambda gh, **kw: ([t], []))
    assert wl.liste(gh).eintraege[0]["frage"] == "Neue Frage"
    monkeypatch.setattr(ts, "_gh", gh)
    assert "Neue Frage" in ts._lage_wartet(t["body"], t["comments"], True, nr=877)
    assert ts._wartet_fund(t["body"], t["comments"], nr=877)[1] == "Neue Frage"
    assert len([a for a in aufrufe if a[:2] == ("api", "graphql")]) == 4  # ein Abruf je Verbraucher
    # Ohne Beleg bleibt die alte Reihenfolge; auch rueckwirkend keine Zukunft lesen.
    assert wm.wartet_zeile(t["body"], t["comments"])[0] == wm.NICHTS
    # Runde 3: Zeitbeleg nicht im view-Kommentar erfinden, sondern aus GraphQL nehmen.
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    assert wm.wartet_zeile(t["body"], t["comments"], historie=historie,
                           zeit="2026-12-18T13:00:00Z")[0] == wm.NICHTS
    # Auto-Staende verdraengen auch den belegt neu geschriebenen Stand nicht.
    auto = {"body": "## Stand 2026-12-20 (ticket-877) — fertig gemeldet\n"
                    "Quelle: FERTIG-Meldung (nachzug)\nWartet auf Hans: Nichts",
            "createdAt": "2026-12-20T00:00:00Z"}
    assert wm.wartet_zeile(t["body"], t["comments"] + [auto], historie=historie)[2] == "Neue Frage"
    import datetime
    import schliessen_gegenprobe as sg
    ticket = dict(t, comments=[dict(t["comments"][0], body="## Stand 2026-12-18 (ticket-877)\n"
                                  "Wartet auf Hans: Nichts")])
    assert sg.gegenprobe(ticket, datetime.date(2026, 12, 21), historie=historie)[:2] == (sg.URTEIL_GESPERRT, "S2")
    # Runde 2 / E3 Beispiel 4: unbekannte Historie warnt, die heutige Reihenfolge bleibt gueltig.
    assert sg.gegenprobe(ticket, datetime.date(2026, 12, 21))[0] == sg.URTEIL_DURCH
    # Rueckwirkende Teil-Lesung verwendet echte Zeit statt Text-/Listenposition.
    assert sg._gruende_mit_historie(dict(ticket, wartet_historie=historie),
              [ticket["comments"][0]["body"]], rueckwirkend=True) == []


@pytest.mark.parametrize("leer", [None, "", "[neu] Nur benannter Grund"])
def test_e3_6_leerer_historischer_stand_bleibt_erledigt(leer):
    """T-E3-6: entfernter freier Stand sperrt rueckwirkend nicht; spaetere Frage bleibt offen."""
    import schliessen_gegenprobe as sg

    body = "## Wartet auf Hans\nNeue Frage"
    kommentare = [
        # Runde 3: echte view-Form; Zeitbeleg getrennt in Historie (GraphQL).
        _view_kommentar("Wartet auf Hans: Nichts"),
        {"body": "Stand: Gegenprobe", "createdAt": "2026-12-19T12:00:00Z"},
    ]
    _, antwort, gh, _ = _e3_welt()
    antwort["data"]["repository"]["issue"]["userContentEdits"] = {
        "totalCount": 3, "nodes": [
            {"editedAt": "2026-11-06T00:00:00Z", "diff": "## Wartet auf Hans\nAlte Frage"},
            {"editedAt": "2026-12-19T00:00:00Z", "diff": "## Wartet auf Hans\n" + (leer or "")},
            {"editedAt": "2026-12-20T00:00:00Z", "diff": body}]}
    historie = wm.historie_fuer(gh, 877, body, kommentare)
    zeit = kommentare[-1]["createdAt"]
    assert wm.wartet_zeile(body, kommentare, historie=historie, zeit=zeit) == (
        wm.NICHTS, wm.ORT_KOMMENTAR, "Nichts")
    assert wm.offene_gruende(body, kommentare, historie=historie, zeit=zeit) == []
    ticket = {"body": body, "comments": kommentare, "wartet_historie": historie}
    assert sg._gruende_mit_historie(ticket, [k["body"] for k in kommentare],
                                  rueckwirkend=True) == []
    assert wm.wartet_zeile(body, kommentare, historie=historie) == (
        wm.OFFEN, wm.ORT_ABSCHNITT, "Neue Frage")


def test_e3_7_benannter_kommentar_verdeckt_neue_freie_frage_nicht(monkeypatch):
    """T-E3-7: benannte Gruende ersetzen keinen freien Stand und enden nur ausdruecklich."""
    import ticket_sitzung as ts
    t, _, gh, _ = _e3_welt()
    t["comments"].append({"body": "Wartet auf Hans: [entscheidung] Benannter Grund",
                           "createdAt": "2026-12-20T00:00:00Z"})
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    gruende = wm.offene_gruende(t["body"], t["comments"], historie=historie)
    assert (None, wm.ORT_ABSCHNITT, "Neue Frage") in gruende
    assert any(k == "entscheidung" for k, _, _ in gruende)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._wartet_fund(t["body"], t["comments"], nr=877)[1] == "Neue Frage"
    t["comments"].append({"body": "Wartet auf Hans: Nichts", "createdAt": "2026-12-21T00:00:00Z"})
    assert any(k == "entscheidung" for k, _, _ in wm.offene_gruende(t["body"], t["comments"]))


@pytest.mark.parametrize("fehler", ["netz", "unvollstaendig", "keine_vorfassung"])
def test_e3_8_unlesbare_historie_warnt_ohne_sperre(monkeypatch, capsys, fehler):
    """T-E3-8: E3 Beispiel 4 fordert heutige Reihenfolge plus Warnung, nicht S2.

    Runde 2: alte Sperr-Erwartung widersprach dem abgenommenen Beispiel, auch bei >100 Fassungen.
    """
    import ticket_sitzung as ts
    import schliessen_gegenprobe as sg
    t, antwort, gh, _ = _e3_welt()
    t["comments"][0]["body"] = "## Stand 2026-12-18 (ticket-877)\nWartet auf Hans: Nichts"
    if fehler == "netz":
        def gh(*args):
            raise SystemExit("Netz weg")
    elif fehler == "unvollstaendig":
        antwort["data"]["repository"]["issue"]["userContentEdits"]["totalCount"] = 101
    else:
        edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
        edits["nodes"].pop(0)
        edits["totalCount"] = 1
    monkeypatch.setattr(ts, "_gh", gh)
    fund = ts._wartet_fund(t["body"], t["comments"], nr=877)
    # Router-Entscheid Runde 13: keine Vorher-Fassung bleibt unbekannt;
    # benannte Grenze statt Sonderpfad fuer eine spaete neue Frage.
    assert fund is None
    from types import SimpleNamespace
    lande_gh = SimpleNamespace(_gh=lambda *a: SimpleNamespace(
        returncode=0, stdout=json.dumps(t)))
    assert ts._ticket_lage(lande_gh, ".", "877") == (True, 0)
    assert "WARNUNG" in capsys.readouterr().err
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    urteil, kennung, beleg = sg.gegenprobe(t, historie=historie)
    assert (urteil, kennung) == (sg.URTEIL_DURCH, "")
    assert "WARNUNG" in capsys.readouterr().err


@pytest.mark.parametrize("bearbeitet", ["2026-12-20T00:00:00Z", None, "unlesbar"])
def test_e3_9_bearbeiteter_nichts_kommentar(monkeypatch, capsys, bearbeitet):
    """T-E3-9: Abschnittsaenderung vor Kommentar-Bearbeitung gewinnt nicht gegen Nichts."""
    import ticket_sitzung as ts
    import schliessen_gegenprobe as sg
    t, antwort, gh, _ = _e3_welt()
    # Runde 3: Bearbeitungszeit nur im echten GraphQL-Feld, nie im view-Fake.
    antwort["data"]["kommentar"]["updatedAt"] = bearbeitet
    t["comments"][0]["body"] = "## Stand 2026-12-20 (ticket-877)\nWartet auf Hans: Nichts"
    erg = wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, t, erg, True)
    # Router-Entscheid Runde 13: fehlendes UND unlesbares updatedAt gelten
    # als unbearbeitet (benannte Grenze); lesbares Fenster bleibt unbekannt.
    # Runde 14: deckt die bisher doppelte T-E3-24_updated_grenze ab;
    # unveraendertes updatedAt == createdAt ist bereits durch T-E3-3 abgedeckt.
    belegt = bearbeitet in (None, "unlesbar")
    assert erg.gesetzt == ([(877, "Neue Frage")] if belegt else [])
    assert erg.widersprueche == [877]
    assert any("unbekannt" in z for z in wm.meldungen(erg)) == (not belegt)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._wartet_fund(t["body"], t["comments"], nr=877) == (
        (wm.ORT_ABSCHNITT, "Neue Frage") if belegt else None)
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    assert sg.gegenprobe(t, historie=historie)[0] == (sg.URTEIL_GESPERRT if belegt else sg.URTEIL_DURCH)
    assert ("WARNUNG" in capsys.readouterr().err) == (not belegt)


@pytest.mark.parametrize("bearbeitet", ["2026-12-20T00:00:00Z", None, "unlesbar"])
def test_T_E3_12_vorher_fassung_haelt_rueckwirkende_grenze(bearbeitet):
    """T-E3-9 prueft nur heute; T-E3-6 hat keinen spaeter bearbeiteten Nichts-Kommentar."""
    import datetime
    import schliessen_gegenprobe as sg
    t, antwort, gh, _ = _e3_welt()
    t["comments"][0]["body"] = "## Stand 2026-12-18 (ticket-877)\nWartet auf Hans: Nichts"
    antwort["data"]["kommentar"]["updatedAt"] = bearbeitet
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    zeit = t["comments"][0]["createdAt"]
    assert wm.offene_gruende(t["body"], t["comments"], historie=historie, zeit=zeit) == []
    ticket = dict(t, wartet_historie=historie)
    assert sg._stand_urteil(ticket, [t["comments"][0]["body"]],
                           datetime.date(2026, 12, 21), rueckwirkend=True)[0] == sg.URTEIL_DURCH
    # Router-Entscheid Runde 13: fehlendes/unlesbares updatedAt wie unbearbeitet;
    # rueckwirkend werden weiterhin ausschliesslich Fassungen bis zeit gelesen.
    belegt = bearbeitet in (None, "unlesbar")
    assert wm.offene_gruende(t["body"], t["comments"], historie=historie) == (
        [(None, wm.ORT_ABSCHNITT, "Neue Frage")] if belegt else [])
    assert wm.vergleich_vor(historie, t["comments"]) == (
        ("Alte Frage", "2026-11-06T00:00:00Z") if belegt else (None, None))
    assert wm.widerspruch(t["body"], t["comments"], historie=historie)


@pytest.mark.parametrize("aktuell,neu", [
    ("Alte Frage", None),  # freie Zeile geloescht
    ("Alte Frage\nZweite Frage\nErledigt: x", None),
    ("Alte Frage\nZweite Frage\nWieder offen: x", None),
    ("  Zweite Frage  \n Alte Frage ", None),  # umsortiert, Randleerraum
    ("Alte Frage\nZweite Frage\nNeue Frage", "Neue Frage"),
])
def test_T_E3_17_nur_neue_freie_zeile_gewinnt(aktuell, neu, monkeypatch, capsys):
    """Nachbarn T-E3-3/4: weder Loeschen/Sortieren/Statuszeilen noch neue Frage NEBEN alter geprueft."""
    import ticket_sitzung as ts
    t, _, gh, _ = _e3_welt(vorher="Alte Frage\nZweite Frage", aktuell=aktuell)
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    assert erg.gesetzt == ([(877, neu)] if neu else [])
    assert t["labels"] == ([{"name": M}] if neu else [])
    assert erg.widersprueche == ([877] if neu else [])
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    assert wm.wartet_zeile(t["body"], t["comments"], historie=historie) == (
        (wm.OFFEN, wm.ORT_ABSCHNITT, neu) if neu else (wm.NICHTS, wm.ORT_KOMMENTAR, "Nichts"))
    vorher = "Alte Frage\nZweite Frage"
    assert wm.widerspruch(t["body"], t["comments"], abschnitt_vorher=vorher) == bool(neu)
    assert wm.freier_stand("Alte Frage\nErledigt: x\nWieder offen: y") == "Alte Frage"
    monkeypatch.setattr(ts, "_gh", gh)
    fund = ts._wartet_fund(t["body"], t["comments"], nr=877)
    assert (fund[1] if fund else None) == neu
    # Bekannte Aenderungen stehen in meldungen/lage; stderr warnt hier nur bei unbekannter Historie.
    assert ("Abschnitt offen" in ts._lage_wartet(t["body"], t["comments"], bool(neu), nr=877)) == bool(neu)
    assert any("Abschnitt offen" in z for z in wm.meldungen(erg)) == bool(neu)
    assert "WARNUNG" not in capsys.readouterr().err


@pytest.mark.parametrize("vorher", ["Go fuer A?", "Nichts."])
@pytest.mark.parametrize("lesbar", [True, False])
def test_T_E3_18_beantworteter_mehrzeiliger_abschnitt(vorher, lesbar, monkeypatch, capsys):
    """T-E3-17 prueft offene Zeilen; Nichts plus Erklaerung darf keine Frage erzeugen."""
    import ticket_sitzung as ts
    t, antwort, gh, aufrufe = _e3_welt(vorher=vorher, aktuell="Nichts.\nGo kam am 20.12.")
    if not lesbar:
        antwort["errors"] = [{"message": "Historie unlesbar"}]
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    assert erg.gesetzt == [] and erg.widersprueche == [] and not t["labels"]
    assert wm.historie_fuer(gh, 877, t["body"], t["comments"]) is None
    assert wm.wartet_zeile(t["body"], t["comments"]) == (wm.NICHTS, wm.ORT_KOMMENTAR, "Nichts")
    assert not wm.widerspruch(t["body"], t["comments"])
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._wartet_fund(t["body"], t["comments"], nr=877) is None
    assert "Abschnitt offen" not in ts._lage_wartet(t["body"], t["comments"], False, nr=877)
    assert "WARNUNG" not in capsys.readouterr().err
    assert aufrufe == []  # Beantworteter Stand ist gar kein Historien-Kandidat.


@pytest.mark.parametrize("vorher,zwischen,lesbar", [
    ("Go fuer A?", "", True),
    ("Go fuer A?", "Nichts.", True),
    ("Go fuer A?", "Andere Frage", True),
    ("Go fuer A?", "", False),  # Fehlender Beleg darf Wiederkehr nicht behaupten.
    # Ohne Zwischenfassung bereits T-E3-1 (#877) / unlesbar bereits T-E3-2.
    ("", "", True),
    ("Nichts.", "", True),
])
def test_T_E3_19_erneute_frage_nach_zwischenfassung(vorher, zwischen, lesbar, monkeypatch, capsys):
    """T-E3-6 benutzt eine ANDERE neue Frage; hier kehrt dieselbe alte Zeile zurueck."""
    import ticket_sitzung as ts
    t, antwort, gh, aufrufe = _e3_welt(vorher=vorher, aktuell="Go fuer A?")
    edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
    edits["nodes"][-1]["editedAt"] = "2026-12-20T00:00:00Z"
    edits["nodes"].insert(1, {"editedAt": "2026-12-19T00:00:00Z",
                               "diff": "## Wartet auf Hans\n" + zwischen})
    edits["totalCount"] += 1
    if not lesbar:
        antwort["errors"] = [{"message": "Historie unlesbar"}]
    # Router-Entscheid Runde 13: Zwischenfassungen sind kein Neu-Beleg mehr.
    # Benannte Grenze: wortgleich wiederholte alte Frage bleibt erledigt.
    neu = lesbar and vorher != "Go fuer A?"
    erg = wm.Ergebnis()
    wm._ein_ticket(gh, t, erg, False)
    assert erg.gesetzt == ([(877, "Go fuer A?")] if neu else [])
    assert t["labels"] == ([{"name": M}] if neu else [])
    assert erg.widersprueche == ([877] if neu or not lesbar else [])
    historie = wm.historie_fuer(gh, 877, t["body"], t["comments"])
    assert wm.wartet_zeile(t["body"], t["comments"], historie=historie)[0] == (
        wm.OFFEN if neu else wm.NICHTS)
    # Rueckgrenze vor Wiederkehr liest den Zwischenstand, nicht die spaetere Frage.
    # Soll-Korrektur: eine ANDERE offene Frage in der Zwischenfassung bleibt dort offen.
    nichts = (wm.NICHTS, wm.ORT_KOMMENTAR, "Nichts")
    frueher = ((wm.OFFEN, wm.ORT_ABSCHNITT, "Andere Frage")
               if lesbar and zwischen == "Andere Frage" else nichts)
    heute = (wm.OFFEN, wm.ORT_ABSCHNITT, "Go fuer A?") if neu else nichts
    for zeit, erwartet in [("2026-12-18T18:00:00Z", nichts),
                           ("2026-12-19T12:00:00Z", frueher),
                           ("2026-12-20T12:00:00Z", heute)]:
        assert wm.wartet_zeile(t["body"], t["comments"], historie=historie, zeit=zeit) == erwartet
    monkeypatch.setattr(ts, "_gh", gh)
    fund = ts._wartet_fund(t["body"], t["comments"], nr=877)
    assert (fund[1] if fund else None) == ("Go fuer A?" if neu else None)
    assert ("Abschnitt offen" in ts._lage_wartet(t["body"], t["comments"], neu, nr=877)) == (
        neu or not lesbar)
    assert ("WARNUNG" in capsys.readouterr().err) == (not lesbar)
    assert len([a for a in aufrufe if a[:2] == ("api", "graphql")]) == 4
    assert len([a for a in aufrufe if a[:2] == ("issue", "edit")]) == int(neu)


def test_e3_4_benannter_grund_reaktiviert_alte_frage_nicht():
    """T-E3-4: nur der freie Stand zaehlt, nicht neue/erledigte Kennungen oder Alt-Halte."""
    t, _, gh, _ = _e3_welt(aktuell="Alte Frage\n[neu] Neue Kennung")
    t["comments"].append({"body": "Erledigt: neu", "createdAt": "2026-12-20T00:00:00Z"})
    erg = wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, t, erg, True)
    assert erg.gesetzt == [] and erg.widersprueche == []
    assert wm.freier_stand("Alte Frage\n[neu] Neue Kennung\nGraph-Abbruch stamp: Stopp") == "Alte Frage"


@pytest.mark.parametrize("aktuell,fassungen,geaendert", [("Neue Frage", True, True),
                            ("Alte Frage", True, False), ("Alte Frage", False, False)])
def test_e3_5_erste_bearbeitung_nutzt_ausgangsfassung(aktuell, fassungen, geaendert):
    """T-E3-5: Ausgangsfassung ist der Anlage-Zeitpunkt, auch bei genau einer Bearbeitung."""
    t, _, gh, _ = _e3_welt(aktuell=aktuell, fassungen=fassungen)
    erg = wm.Ergebnis(nur_gezeigt=True)
    wm._ein_ticket(gh, t, erg, True)
    assert bool(erg.gesetzt) == geaendert
    assert bool(erg.widersprueche) == geaendert
    assert wm.abschnitt_vor(gh, 877, t["comments"][0]["createdAt"]) == "Alte Frage"


@pytest.mark.parametrize("vorher", ["da", "fehlt", "keine"], ids=["vorher-da", "vorher-fehlt", "nie-editiert"])
@pytest.mark.parametrize("fenster", [False, True], ids=["ohne-fenster", "mit-fenster"])
@pytest.mark.parametrize("nichts", [False, True], ids=["jetzt-frage", "jetzt-nichts"])
@pytest.mark.parametrize("lesbar", [False, True], ids=["unlesbar", "lesbar"])
def test_T_E3_24_entscheidungstabelle(vorher, fenster, nichts, lesbar):
    """T-E3-21 prueft Einzelfaelle; hier jede Zeile der einen Regel samt Zeitwahl."""
    t, antwort, gh, _ = _e3_welt(aktuell="Nichts.\nAntwort" if nichts else "Neue Frage")
    t0 = t["comments"][0]["createdAt"]
    antwort["data"]["kommentar"]["updatedAt"] = "2026-12-19T06:00:00Z"
    edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
    if vorher == "fehlt":
        edits["nodes"].pop(0)
    elif vorher == "keine":
        edits["nodes"] = []  # nie bearbeitet: aktueller Text seit Anlage
    if fenster and vorher != "keine":
        edits["nodes"].insert(0, {"editedAt": "2026-12-19T06:00:00Z",
                                   "diff": "## Wartet auf Hans\nFensterfrage"})
    # Die Default-Neufassung liegt ebenfalls im Fenster; ausserhalb pruefen wir
    # das rechte Ende und davor eine genaue <= t0-Auswahl mit unsortierten Daten.
    if vorher != "keine":
        for n in edits["nodes"]:
            if n["diff"] == t["body"]:
                n["editedAt"] = "2026-12-20T00:00:00Z"
    if vorher == "da":
        # Die aelteste Fassung enthaelt die neue Zeile schon; ausschliesslich
        # die groesste Zeit <= t0 zaehlt, nicht irgendeine fruehere Fassung.
        next(n for n in edits["nodes"] if n["editedAt"] < t0)["diff"] = "## Wartet auf Hans\nNeue Frage"
        edits["nodes"].append({"editedAt": t0, "diff": "## Wartet auf Hans\nAlte Frage"})
    edits["totalCount"] = len(edits["nodes"])
    if not lesbar:
        antwort["errors"] = [{"message": "Historie unlesbar"}]
    h = wm.historie_lesen(gh, 877, t["comments"][0])
    unbekannt = not lesbar or vorher == "fehlt" or (fenster and vorher != "keine")
    neu = None if unbekannt else ("Neue Frage" if vorher == "da" and not nichts else "")
    assert wm._neuer_freier_stand(h, t["comments"]) == neu
    # Auch die Fensterpruefung darf bei Rueckgrenze t0 keine Zukunft lesen.
    assert wm._neuer_freier_stand(h, t["comments"], zeit=t0) == (
        "" if lesbar and vorher != "fehlt" else None)
    # Der echte Leser behaelt bei unbekannt die Kommentar-Reihenfolge.
    assert wm.offene_gruende(t["body"], t["comments"], historie=h) == (
        [(None, wm.ORT_ABSCHNITT, "Neue Frage")] if neu else [])


@pytest.mark.parametrize("massenlauf", [False, True])
@pytest.mark.parametrize("hat", [False, True])
@pytest.mark.parametrize("grund", [False, True])
@pytest.mark.parametrize("fehler", ["netz", "vorher", "fenster"])
def test_T_E3_25_unbekannt_folgt_heutiger_reihenfolge(monkeypatch, massenlauf, hat, grund, fehler):
    """T-E3-8 prueft nur Sperrwirkung, nicht bestehende Marken und echte Schreibabsicht.

    Runde 17: abgenommenes Beispiel E3-4; eine dauerhaft unlesbare Geschichte
    darf keine veraltete Marke festhalten. Warnung bleibt, heutige Reihenfolge gilt.
    """
    monkeypatch.delenv(wm.SPERR_VARIABLE, raising=False)
    t, antwort, _, _ = _e3_welt()
    t["labels"] = [{"name": M}] if hat else []
    if grund:
        t["body"] += "\n[richtung] Entscheidung"
    if fehler == "vorher":
        edits = antwort["data"]["repository"]["issue"]["userContentEdits"]
        edits["nodes"].pop(0)
        edits["totalCount"] = 1
    elif fehler == "fenster":
        antwort["data"]["kommentar"]["updatedAt"] = "2026-12-20T00:00:00Z"
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        if args[:2] == ("issue", "view"):
            return json.dumps(t)
        if args[:2] == ("issue", "edit"):
            assert args == ("issue", "edit", "877", "--add-label" if grund else "--remove-label", M)
            t["labels"] = [{"name": M}] if grund else []
            return ""
        if fehler == "netz":
            raise SystemExit("Netz weg")
        # Runde 16: dieselbe GraphQL-Attrappe direkt, ohne entpacktes Aufrufziel.
        assert args[:2] == ("api", "graphql")
        return json.dumps(antwort)
    monkeypatch.setattr(wm, "tickets_lesen", lambda gh, **kw: ([t], []))
    erg = wm.abgleichen(gh, nr=None if massenlauf else 877)
    assert erg.entfernt == ([(877, "Nichts")] if hat and not grund else [])
    assert erg.gesetzt == ([(877, "Entscheidung")] if grund and not hat else [])
    assert t["labels"] == ([{"name": M}] if grund else [])
    assert erg.widersprueche == [877]
    assert any("unbekannt" in z for z in wm.meldungen(erg))
    assert any("--remove-label" in a for a in aufrufe) == (hat and not grund)


@pytest.mark.parametrize("status", ["Erledigt", "Wieder offen"])
@pytest.mark.parametrize("kommentar", [False, True])
def test_T_E3_26_status_vertragsreihenfolge(status, kommentar):
    """T-E3-22 verlangte Abschnittsvorrang; spaetere Kommentare muessen gewinnen."""
    body = "## Wartet auf Hans\n[richtung] Entscheidung\n" + status + ": richtung"
    andere = "Wieder offen" if status == "Erledigt" else "Erledigt"
    kommentare = _k(andere + ": richtung", status + ": richtung", andere + ": richtung") if kommentar else []
    offen = (andere if kommentar else status) == "Wieder offen"
    assert wm.offene_gruende(body, kommentare) == (
        [("richtung", wm.ORT_ABSCHNITT, "Entscheidung")] if offen else [])
    assert wm.freier_stand(wm._abschnitt(body)) == ""


@pytest.mark.parametrize("quelle", ["argument", "funktion", "env", "vorgabe"])
def test_T_E3_24b_repo_aus_auswahl(monkeypatch, quelle):
    """Runde 15: CLI nutzt GH_REPO; fremde gh-Funktionen brauchen weiter gh.repo."""
    import welle_merge
    from types import SimpleNamespace
    monkeypatch.setattr(welle_merge, "TICKET_REPO", "vorgabe/repo")
    monkeypatch.setenv("GH_REPO", "umgebung/repo")
    if quelle == "vorgabe":
        monkeypatch.delenv("GH_REPO")
    t, antwort, _, _ = _e3_welt()
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        return SimpleNamespace(returncode=0, stdout=json.dumps(antwort), stderr="")
    monkeypatch.setattr(wm.subprocess, "run", run)
    if quelle == "funktion":
        def gh(*args):
            return run(list(args)).stdout
        gh.repo = "a/b"
    else:
        gh = wm._gh_cli("a/b" if quelle == "argument" else None)
    assert wm.historie_fuer(gh, 877, t["body"], t["comments"]) is not None
    owner, repo = (("a", "b") if quelle in ("argument", "funktion")
                   else ("umgebung", "repo") if quelle == "env" else ("vorgabe", "repo"))
    assert "owner=" + owner in calls[0][0]
    assert "repo=" + repo in calls[0][0]


@pytest.mark.parametrize("repo,umgebung,erwartet", [
    (None, "x/y", "x/y"),
    ("a/b", "x/y", "a/b"),
    (None, None, "vorgabe/repo"),
])
def test_T_E3_28_cli_historie_folgt_issue_repo(monkeypatch, repo, umgebung, erwartet):
    """T-E3-24 prueft gh.repo; hier muss die Historie dem CLI-Umgebungsrepo folgen."""
    import welle_merge
    from types import SimpleNamespace
    monkeypatch.setattr(welle_merge, "TICKET_REPO", "vorgabe/repo")
    if umgebung is None:
        monkeypatch.delenv("GH_REPO", raising=False)
    else:
        monkeypatch.setenv("GH_REPO", umgebung)
    ticket, antwort, _, _ = _e3_welt()
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        assert args[1:3] in (["issue", "view"], ["api", "graphql"])
        daten = ticket if args[1:3] == ["issue", "view"] else antwort
        return SimpleNamespace(returncode=0, stdout=json.dumps(daten), stderr="")
    monkeypatch.setattr(wm.subprocess, "run", run)
    # Runde 16: eigener Name statt des andernorts per Entpacken gebundenen gh.
    issue_cli = wm._gh_cli(repo)
    gelesen = json.loads(issue_cli("issue", "view", "877", "--json", "body,comments"))
    assert wm.historie_fuer(issue_cli, 877, gelesen["body"], gelesen["comments"]) is not None
    assert len(calls) == 2
    issue_args = calls[0][0]
    issue_repo = issue_args[issue_args.index("--repo") + 1] if "--repo" in issue_args else umgebung
    assert (issue_repo or welle_merge.TICKET_REPO) == erwartet
    owner, name = erwartet.split("/")
    assert "owner=" + owner in calls[1][0]
    assert "repo=" + name in calls[1][0]


def test_T_E3_27_nur_erledigt_im_abschnitt_nimmt_marke_ab(wartet_marke_frei):
    """T-E3-26 hat eine Grund-Zeile im Abschnitt; hier steht dort nur der Status."""
    ticket = _t(1, body="## Wartet auf Hans\n[k1] Frage", labels=[M])
    assert wm.offene_gruende(ticket["body"], []) == [("k1", wm.ORT_ABSCHNITT, "Frage")]
    ticket["body"] = "## Wartet auf Hans\nErledigt: k1 (Hans hat entschieden)"
    gh = Gh(liste=[ticket])
    erg = wm.abgleichen(gh)
    assert erg.entfernt == [(1, "Erledigt: k1 (Hans hat entschieden)")]
    assert gh.edits == [("1", "--remove-label", M)]
    assert wm.offene_gruende(gh.liste[0]["body"], gh.liste[0]["comments"]) == []


def _k(*texte):
    return [{"body": t} for t in texte]


def _t(nr, body="", comments=(), labels=(), state="OPEN"):
    return {"number": nr, "title": "T%d" % nr, "state": state, "body": body,
            "comments": _k(*comments), "labels": [{"name": n} for n in labels]}


# --- Lesung -----------------------------------------------------------------------------------------

def test_ueberschrift_mit_zusatz_wird_gelesen():           # #831-Fall
    body = "## Ziel\nx\n\n## Wartet auf Hans (sechs Fragen)\n1. Frage A\n2. Frage B\n\n## Rest\ny\n"
    assert wm.wartet_zeile(body, []) == ("offen", wm.ORT_ABSCHNITT, "1. Frage A")


def test_juengste_zeile_im_vorletzten_kommentar():          # #1032-Fall
    k = _k("Wartet auf Hans: alt", "Wartet auf Hans: Start #1034 auf Dein Wort", "Stand: Bau laeuft")
    assert wm.wartet_zeile("", k) == ("offen", wm.ORT_KOMMENTAR, "Start #1034 auf Dein Wort")


def test_nichts_im_juengsten_kommentar_schlaegt_aelteren_offenen():
    k = _k("Wartet auf Hans: Go fuer A?", "Wartet auf Hans: Nichts.")
    assert wm.wartet_zeile("## Wartet auf Hans\nFrage\n", k)[0] == "nichts"


def test_erste_zeile_im_kommentar_gewinnt():
    k = _k("Kopf\nWartet auf Hans: erste\nWartet auf Hans: zweite")
    assert wm.wartet_zeile("", k)[2] == "erste"


@pytest.mark.parametrize("zeile,zustand,inhalt", [
    ("**Wartet auf Hans:** Go fuer B?", "offen", "Go fuer B?"),
    ("**Wartet auf Hans**: Nichts", "nichts", "Nichts"),
    ("**Wartet auf Hans: Nichts.**", "nichts", "Nichts."),
    ("  wartet auf hans: nichts mehr", "nichts", "nichts mehr"),
])
def test_fette_und_kleine_zeile(zeile, zustand, inhalt):
    assert wm.wartet_zeile("", _k(zeile)) == (zustand, wm.ORT_KOMMENTAR, inhalt)


def test_html_kommentar_und_trenner_zaehlen_nicht():
    body = "## Wartet auf Hans\n<!-- Vorlage: Frage hier -->\n\n---\nFusszeile\n"
    assert wm.wartet_zeile(body, []) == (None, None, None)
    body = "## Wartet auf Hans\n<!-- Vorlage -->\nNichts\n"
    assert wm.wartet_zeile(body, [])[0] == "nichts"


@pytest.mark.parametrize("kommentar", ["Wartet auf Hans:", "**Wartet auf Hans:**", "Wartet auf Hans:\nFrage?",
                                       "Wartet auf Hans:\n\nStand: fertig"])
def test_leere_zeile_ist_keine_zeile_und_folgezeile_zaehlt_nicht(kommentar):
    assert wm.wartet_zeile("", _k(kommentar)) == (None, None, None)
    # aeltere echte Zeile bleibt die juengste, die leere setzt nichts
    assert wm.wartet_zeile("", _k("Wartet auf Hans: Nichts", kommentar))[0] == "nichts"


def test_leere_zeile_setzt_keine_marke(wartet_marke_frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans:\n\nStand: fertig"])])
    erg = wm.abgleichen(gh)
    assert gh.edits == [] and erg.gesetzt == []


def test_keine_zeile():
    assert wm.wartet_zeile("## Ziel\nx\n", _k("Stand: fertig", None)) == (None, None, None)
    assert wm.wartet_zeile(None, None) == (None, None, None)


def test_tiefere_ueberschrift_ist_kein_abschnitt():
    assert wm.wartet_zeile("### Wartet auf Hans\nFrage\n", [])[0] is None


def test_widerspruch_abschnitt_offen_kommentar_nichts():
    body = "## Wartet auf Hans\nFrage A\n"
    assert wm.widerspruch(body, _k("Wartet auf Hans: Nichts"))
    assert not wm.widerspruch(body, _k("Wartet auf Hans: Frage B"))
    assert not wm.widerspruch(body, [])
    assert not wm.widerspruch("## Wartet auf Hans\nNichts\n", _k("Wartet auf Hans: Nichts"))


def test_w2_r1_alle_gruende_und_erledigungen_alt_nach_neu():
    body = "## Wartet auf Hans\n[aus-text] Alte Frage\n<!-- [versteckt] Vorlage -->\n---\n[fuss] nie lesen"
    k = _k("Wartet auf Hans: [a] Frage A\nWartet auf Hans: [b] Frage B\nErledigt: aus-text, a",
           "Erledigt: b\nWieder offen: a",
           "Nur ein fremder Kommentar")
    assert wm.offene_gruende(body, k) == [("a", wm.ORT_KOMMENTAR, "Frage A")]


@pytest.mark.parametrize("kennungen,erledigt", [
    (("richtung-4565",),
     "Erledigt: richtung-4565 (Hans' Antworten im Chat). #2670 und #1032 hängen unter #4565, "
     "Übergabe-Kommentare an beiden. Ziel-Karten-Entwurf Z1–Z6 liegt Hans vor."),
    (("zielkarte-4565", "triage-parks-4565", "halteprotokolle-4632", "schliessen-4632"),
     "Erledigt: zielkarte-4565, triage-parks-4565, halteprotokolle-4632, schliessen-4632 "
     "(Hans' „ja“ 2026-12-17). Ziel-Karte abgenommen im Ticket-Text. …"),
    (("mini-offline-20261215",),
     "Erledigt: mini-offline-20261215 (hans-mini war bewusst ausgeschaltet, Runner wieder online, "
     "Meldung Chef 7750819841)."),
    (("sectoken",),
     "Erledigt: sectoken (Hans' Wort in #4566: Kennwort-Zeile verworfen, nie committet)"),
    (("zeittor",), "Erledigt: zeittor"),
])
def test_erledigt_mit_klammer_und_rest_beendet_grund(kennungen, erledigt):
    """T-E3b-1: echte Erledigungen lesen; der erste wirklich offene Grund bleibt vorn."""
    k = _k(*(f"Wartet auf Hans: [{kennung}] Alte Frage" for kennung in kennungen),
           "Wartet auf Hans: [weiter-offen] Wirklich offene Frage")
    assert [g[0] for g in wm.offene_gruende("", k)] == [*kennungen, "weiter-offen"]
    k += _k(erledigt, "Erledigt: #1032 geschlossen (ende, …)")
    assert wm.offene_gruende("", k) == [
        ("weiter-offen", wm.ORT_KOMMENTAR, "Wirklich offene Frage")]
    assert wm.wartet_zeile("", k) == (wm.OFFEN, wm.ORT_KOMMENTAR, "Wirklich offene Frage")
    # Ein #<nr>-Freitext erledigt auch eine passende numerische Kennung nicht.
    nummer = _k("Wartet auf Hans: [1032] Nummern-Frage", "Erledigt: #1032 geschlossen (ende, …)")
    assert wm.offene_gruende("", nummer) == [("1032", wm.ORT_KOMMENTAR, "Nummern-Frage")]
    assert wm.offene_gruende("", _k(
        *(f"Wartet auf Hans: [{kennung}] Alte Frage" for kennung in kennungen), erledigt)) == []
    # Das gemeinsame Muster gilt auch fuer Wieder offen und unveraenderte Kennungsformen.
    k += _k(f"  wIeDeR oFfEn: {', '.join(kennungen)} (Hans' Wort). Rest")
    assert [g[0] for g in wm.offene_gruende("", k)] == [*kennungen, "weiter-offen"]
    form = _k("Wartet auf Hans: [a_B.c:1-2] Form-Frage",
              "Erledigt: a_B.c:1-2(ohne Leerzeichen). Rest")
    assert wm.offene_gruende("", form) == []


def test_freitext_erledigt_zeile_beendet_nichts():
    """T-E3b-2: #867-Freitext darf die Kennung Rolle nicht versehentlich erledigen."""
    k = _k("Wartet auf Hans: [Rolle] Rollen-Frage",
           "Erledigt: Rolle chef eingetragen; Gesamtlage gezogen (…)")
    assert wm.offene_gruende("", k) == [("Rolle", wm.ORT_KOMMENTAR, "Rollen-Frage")]
    assert wm.wartet_zeile("", k) == (wm.OFFEN, wm.ORT_KOMMENTAR, "Rollen-Frage")


def test_w2_r2_stand_kommentar_gewinnt_gegen_ticket_text():
    body = "## Wartet auf Hans\nAlte Stand-Frage\n"
    k = _k("Wartet auf Hans: Nichts", "Fremder Kommentar")
    assert wm.offene_gruende(body, k) == []
    assert wm.wartet_zeile(body, k) == ("nichts", wm.ORT_KOMMENTAR, "Nichts")
    assert wm.widerspruch(body, k)  # weiterhin Hinweis, kein eigener Halt


def test_w2_r2_stand_text_ohne_kommentar_stand_bleibt():
    assert wm.offene_gruende("## Wartet auf Hans\nText-Frage", _k("Nur ein Hinweis")) == [
        (None, wm.ORT_ABSCHNITT, "Text-Frage")]


def test_w2_r3_nichts_erledigt_nie_benannte_gruende():
    k = _k("Wartet auf Hans: [a] Frage A", "Wartet auf Hans: [b] Frage B",
           "## Stand\nWartet auf Hans: Nichts\nErledigt: a", "Fremd")
    assert wm.offene_gruende("", k) == [("b", wm.ORT_KOMMENTAR, "Frage B")]
    assert wm.wartet_zeile("", k) == ("offen", wm.ORT_KOMMENTAR, "Frage B")


def test_w2_r3_wieder_offen_und_erneute_erledigung():
    k = _k("Wartet auf Hans: [a] Frage A", "## Stand\nWartet auf Hans: Nichts\nErledigt: a",
           "## Stand\nWartet auf Hans: Nichts\nWieder offen: a")
    assert [g[0] for g in wm.offene_gruende("", k)] == ["a"]
    k += _k("## Stand\nWartet auf Hans: Nichts\nErledigt: a")
    assert wm.offene_gruende("", k) == []
    k += _k("Wartet auf Hans: [a] Frage A nochmals zitiert")
    assert wm.offene_gruende("", k) == []  # nur Wieder offen oeffnet, kein Zitat


@pytest.mark.parametrize("stempel", ["lauf-1", "2026-11-30T12:30:00Z"])
def test_w2_r3a_alt_halt_ueberlebt_auch_aelteres_nichts(stempel):
    halt = "Graph-Abbruch %s: Stopp (5) — Hans entscheidet" % stempel
    body = "## Wartet auf Hans\nNichts\n" + halt
    k = _k("Wartet auf Hans: Nichts")
    assert wm.offene_gruende(body, k) == [("halt-" + stempel, wm.ORT_ABSCHNITT, halt)]
    k += _k("## Stand\nErledigt: halt-%s\nWartet auf Hans: Nichts" % stempel)
    assert wm.offene_gruende(body, k) == []
    assert body.endswith(halt)  # Leser schreibt den Text nie um


def test_w2_r4_nur_benannter_kommentargrund_setzt_marke(frei):
    k = "Wartet auf Hans: [a] Frage A"
    assert wm.wartet_zeile("", _k(k)) == ("offen", wm.ORT_KOMMENTAR, "Frage A")
    gh = Gh(liste=[_t(1, comments=[k])])
    assert wm.abgleichen(gh).gesetzt == [(1, "Frage A")]
    assert gh.edits == [("1", "--add-label", M)]


def test_w2_r4_nirgends_zeile_ist_none_nicht_leere_liste():
    assert wm.offene_gruende(None, _k("Keine Zeile")) is None
    assert wm.offene_gruende(None, _k("Wartet auf Hans: Nichts")) == []


def test_w2_r5_aktivierung_bleibt_beim_abgleich_nicht_im_leser(frei):
    import ticket_sitzung as ts
    k = _k("Wartet auf Hans: Nichts")
    assert wm.offene_gruende("", k) == [] and ts._wartet_fund("", k) is None
    gh = Gh(liste=[_t(1, comments=[k[0]["body"]], labels=[M, "grund:aktivierung"])])
    assert wm.abgleichen(gh).entfernt == [] and gh.edits == []


def test_w2_r6_grenzen_unveraendert():
    assert (wm.KOMMENTAR_GRENZE, wm.LISTE_GRENZE, wm.GH_ZEITLIMIT) == (100, 1000, 60)


@pytest.mark.parametrize("body,k", [(42, []), ("", "kein Array"), ("", ["kein Objekt"]),
                                    ("", [{"body": 42}])])
def test_w2_unlesbare_eingabe_nie_durchlass(body, k):
    with pytest.raises(ValueError):
        wm.offene_gruende(body, k)
    with pytest.raises(ValueError):
        wm.wartet_zeile(body, k)


@pytest.mark.parametrize("body,k", [
    ("## Wartet auf Hans\nFrage", _k("Wartet auf Hans: Nichts", "Fremd")),
    ("", _k("Wartet auf Hans: Frage", "Fremd")),
    ("## Wartet auf Hans\nGraph-Abbruch lauf: Stopp (5) — Frage", _k("Wartet auf Hans: Nichts")),
    ("", _k("Wartet auf Hans: [a] Frage", "Wartet auf Hans: Nichts")),
    ("", _k("Wartet auf Hans: [a] Frage", "Erledigt: a\nWartet auf Hans: Nichts")),
])
def test_w2_leser_urteilen_gleich(body, k):
    import ticket_sitzung as ts
    assert bool(ts._wartet_fund(body, k)) == (wm.wartet_zeile(body, k)[0] == wm.OFFEN)


@pytest.mark.parametrize("zustand,hat,erwartet", [
    ("offen", False, "setzen"), ("offen", True, None),
    ("nichts", True, "entfernen"), ("nichts", False, None),
    (None, True, None), (None, False, None),
])
def test_soll(zustand, hat, erwartet):
    assert wm.soll(zustand, hat) == erwartet


# --- Abgleich mit gh-Attrappe -----------------------------------------------------------------------

class Gh:
    def __init__(self, liste=None, tickets=None, ausfall=()):
        self.liste = liste or []
        self.tickets = {str(t['number']): t for t in self.liste if isinstance(t, dict) and 'number' in t}
        self.tickets.update(tickets or {})
        self.ausfall = set(ausfall)
        self.aufrufe = []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ('api', 'graphql'):
            # E3: eigener Fassungsabruf; Bestandswelt hat keine lesbare Geschichte (Warnung bleibt).
            if any('userContentEdits' in str(a) for a in args):
                return '{}'
            assert '--paginate' in args and '--slurp' in args
            query = args[-1]
            assert 'issues(first: 20,' in query and 'comments(last: 100)' in query
            return json.dumps(_seiten(self.liste, self.tickets))
        if args[:2] == ("issue", "view"):
            return json.dumps(self.tickets[args[2]])
        if args[:2] == ("issue", "edit"):
            if args[2] in self.ausfall:
                sys.exit("ABBRUCH: `gh issue edit` fehlgeschlagen: Netz weg")
            return ""
        raise AssertionError(args)

    @property
    def edits(self):
        return [a[2:] for a in self.aufrufe if a[:2] == ("issue", "edit")]


def _seiten(liste, tickets=None):
    nodes = []
    for t in liste:
        labels = t.get('labels')
        voll = (tickets or {}).get(str(t['number']), t).get('comments', [])
        nodes.append(dict(t, labels={'totalCount': len(labels), 'nodes': labels}
                          if isinstance(labels, list) else labels,
                          comments={'totalCount': len(voll), 'nodes': voll[-wm.KOMMENTAR_GRENZE:]}))
    return [{'data': {'repository': {'issues': {'totalCount': len(nodes),
        'pageInfo': {'hasNextPage': False, 'endCursor': None}, 'nodes': nodes}}}}]


@pytest.fixture
def frei(wartet_marke_frei):
    return None


def test_abgleich_setzt_entfernt_und_laesst_marke_ohne_zeile(frei):
    gh = Gh(liste=[
        _t(1, comments=["Wartet auf Hans: Go?"]),
        _t(2, comments=["Wartet auf Hans: Nichts"], labels=[M]),
        _t(3, labels=[M]),                                     # Marke ohne Zeile: bleibt
        _t(4, comments=["Wartet auf Hans: Go?"], labels=[M]),  # schon richtig
        _t(5),
    ])
    erg = wm.abgleichen(gh)
    assert gh.edits == [("1", "--add-label", M), ("2", "--remove-label", M)]
    assert erg.gesetzt == [(1, "Go?")] and erg.entfernt == [(2, "Nichts")] and erg.ohne_zeile == [3]
    assert erg.gelesen == 5 and erg.ok
    zeilen = wm.meldungen(erg)
    assert any(z.startswith("WARNUNG: #3: Marke ohne Zeile") for z in zeilen)
    assert gh.aufrufe[0][:2] == ('api', 'graphql')


def test_grenze_1000_bricht_ohne_aenderung_ab(frei):
    gh = Gh(liste=[_t(i, comments=["Wartet auf Hans: x"]) for i in range(wm.LISTE_GRENZE)])
    with pytest.raises(ValueError, match="LISTE_GRENZE"):
        wm.abgleichen(gh)
    assert gh.edits == []


def test_nur_zeigen_aendert_nichts(frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"]), _t(2, comments=["Wartet auf Hans: Nichts"], labels=[M])])
    erg = wm.abgleichen(gh, nur_zeigen=True)
    assert gh.edits == [] and len(erg.gesetzt) == 1 and len(erg.entfernt) == 1
    assert "zu setzen" in wm.meldungen(erg)[0]


def test_fehlschlag_beim_setzen_stoppt_die_anderen_nicht(frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: a"]), _t(2, comments=["Wartet auf Hans: b"])], ausfall={"1"})
    erg = wm.abgleichen(gh)
    assert [e[0] for e in gh.edits] == ["1", "2"] and erg.gesetzt == [(2, "b")]
    assert not erg.ok and erg.fehler[0][0] == 1 and "Netz weg" in erg.fehler[0][1]


def test_einzelticket_und_geschlossenes_ticket(frei):
    gh = Gh(tickets={"7": _t(7, comments=["Wartet auf Hans: Go?"]),
                     "8": _t(8, comments=["Wartet auf Hans: Go?"], state="CLOSED")})
    assert wm.abgleichen(gh, nr=7).gesetzt == [(7, "Go?")]
    erg = wm.abgleichen(gh, nr=8)
    assert erg.gesetzt == [] and gh.edits == [("7", "--add-label", M)]
    assert all(a[:2] != ("issue", "list") for a in gh.aufrufe)


def test_viele_kommentare_werden_einzeln_nachgelesen(frei):
    kurz = _t(9)
    voll = _t(9, comments=["x"] * 276 + ["Wartet auf Hans: spaet"])
    gh = Gh(liste=[kurz], tickets={"9": voll})
    assert wm.abgleichen(gh).gesetzt == [(9, "spaet")]
    assert [a[2] for a in gh.aufrufe if a[:2] == ('issue', 'view')] == ['9']


@pytest.mark.parametrize('fall', ['exit', 'anderes_ticket', 'kommentare_fehlen', 'state_fehlt'])
def test_gemeinsamer_leser_sammelt_ansichtsfehler_und_liest_seriell_weiter(fall):
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        if args[:2] == ('api', 'graphql'):
            return json.dumps(_seiten([_t(1, comments=['x'] * 101), _t(2, comments=['x'] * 101)]))
        assert args[:2] == ('issue', 'view')
        if args[2] == '1':
            if fall == 'exit':
                raise SystemExit('Ansicht ausgefallen')
            t = _t(3 if fall == 'anderes_ticket' else 1)
            if fall == 'kommentare_fehlen':
                del t['comments']
            elif fall == 'state_fehlt':
                del t['state']
            return json.dumps(t)
        return json.dumps(_t(2, comments=['Wartet auf Hans: Frage?']))
    tickets, fehler = wm.tickets_lesen(gh)
    assert [t['number'] for t in tickets] == [2]
    assert len(fehler) == 1 and fehler[0][0] == 1
    assert [a[2] for a in aufrufe[1:]] == ['1', '2']


@pytest.mark.parametrize('anzahl', [0, 100, 101, 276])
def test_e214_nur_ueber_100_nachlesen_auch_alte_wartet_zeile_erhalten(anzahl):
    kommentare = ['Wartet auf Hans: alte Frage?'] + ['Stand: läuft'] * max(0, anzahl - 1) if anzahl else []
    gh = Gh(liste=[_t(7, comments=kommentare)])
    tickets, fehler = wm.tickets_lesen(gh)
    assert not fehler and len(tickets[0]['comments']) == anzahl
    assert [a[2] for a in gh.aufrufe if a[:2] == ('issue', 'view')] == (['7'] if anzahl > 100 else [])
    if anzahl:
        assert wm.wartet_zeile(tickets[0]['body'], tickets[0]['comments'])[2] == 'alte Frage?'


@pytest.mark.parametrize('fall', ['fehlt', 'doppelt', 'offene_seite', 'graphql', 'gesamt_geaendert'])
def test_e214_unvollstaendige_seiten_laut_vor_abgleich(frei, fall):
    seiten = _seiten([_t(1), _t(2)])
    c = seiten[0]['data']['repository']['issues']
    if fall == 'fehlt':
        c['nodes'].pop()
    elif fall == 'doppelt':
        c['nodes'][1] = c['nodes'][0]
    elif fall == 'offene_seite':
        c['pageInfo'] = {'hasNextPage': True, 'endCursor': 'weiter'}
    elif fall == 'graphql':
        seiten[0]['errors'] = [{'message': 'Ausfall'}]
    else:
        c['pageInfo'] = {'hasNextPage': True, 'endCursor': 'weiter'}
        zweite = _seiten([_t(3)])
        seiten.extend(zweite)
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        assert args[:2] == ('api', 'graphql')
        return json.dumps(seiten)
    with pytest.raises(ValueError, match='E214'):
        wm.abgleichen(gh)
    assert len(aufrufe) == 1


def test_e214_mehrere_seiten_und_label_ueberlauf_laut():
    seiten = _seiten([_t(1, labels=['x'] * 51)]) + _seiten([_t(2)])
    for i, s in enumerate(seiten):
        c = s['data']['repository']['issues']
        c['totalCount'] = 2
        c['pageInfo'] = {'hasNextPage': i == 0, 'endCursor': 'weiter' if i == 0 else None}
    tickets, fehler = wm.tickets_lesen(lambda *args: json.dumps(seiten))
    assert [t['number'] for t in tickets] == [2]
    assert len(fehler) == 1 and fehler[0][0] == 1 and 'Grenze 50' in fehler[0][1]


def test_cli_repo_fuer_graphql_ueber_umgebung_und_view_ueber_flag(monkeypatch):
    aufrufe = []
    def run(args, **kwargs):
        aufrufe.append((args, kwargs))
        return wm.subprocess.CompletedProcess(args, 0, stdout='[]')
    monkeypatch.setattr(wm.subprocess, 'run', run)
    gh = wm._gh_cli('beispiel/repo')
    gh('api', 'graphql')
    gh('issue', 'view', '7')
    assert '--repo' not in aufrufe[0][0]
    assert aufrufe[0][1]['env']['GH_REPO'] == 'beispiel/repo'
    assert aufrufe[1][0][-2:] == ['--repo', 'beispiel/repo']


def test_gh_cli_fehler_ohne_ausgabe_nennt_exit_code(monkeypatch):
    def run(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='', stderr='')
    monkeypatch.setattr(wm.subprocess, 'run', run)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Exit 1, keine Ausgabe')
    def run_mit_text(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='', stderr='Netz weg ')
    monkeypatch.setattr(wm.subprocess, 'run', run_mit_text)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Netz weg')
    # #5140 Audit: leeres stderr (nur Zeilenumbruch) darf eine Ursache in stdout nicht verdecken
    def run_stdout(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='Ursache im stdout', stderr='\n')
    monkeypatch.setattr(wm.subprocess, 'run', run_stdout)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Ursache im stdout')


def test_widerspruch_wird_gemeldet(frei):
    gh = Gh(liste=[_t(1, body="## Wartet auf Hans\nFrage\n", comments=["Wartet auf Hans: Nichts"], labels=[M])])
    erg = wm.abgleichen(gh)
    # Runde 17 / abgenommenes Beispiel E3-4: unbekannt warnt, Marke folgt heutiger Reihenfolge.
    assert erg.widersprueche == [1] and erg.entfernt == [(1, "Nichts")]
    assert any("--remove-label" in a for a in gh.aufrufe)
    assert any("Abschnitt offen, juengster Kommentar Nichts" in z for z in wm.meldungen(erg))


@pytest.mark.parametrize("antwort", ["kein json", "{}"])
def test_unbrauchbare_liste_ist_valueerror(frei, antwort):
    with pytest.raises(ValueError):
        wm.abgleichen(lambda *a: antwort)


def test_unlesbares_einzelticket_in_der_liste_ist_fehler(frei):
    gh = Gh(liste=[{"number": 1, "labels": "kaputt"}, _t(2, comments=["Wartet auf Hans: b"])])
    erg = wm.abgleichen(gh)
    assert erg.fehler and erg.fehler[0][0] == 1 and erg.gesetzt == [(2, "b")]


def test_cli_exit_codes(frei, monkeypatch, capsys):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"])])
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: gh)
    assert wm.main(["--nur-zeigen"]) == 0 and gh.edits == []
    assert "Nur gezeigt" in capsys.readouterr().out
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: (lambda *a: sys.exit("ABBRUCH: Netz weg")))
    assert wm.main([]) == 1
    assert "Netz weg" in capsys.readouterr().err


def test_soll_aktivierung():
    assert wm.soll("nichts", True, True) is None
    assert wm.soll("offen", False, True) == "setzen"
    assert wm.soll("nichts", True, False) == "entfernen"


@pytest.mark.parametrize("grund", ["grund:aktivierung", "Grund:Aktivierung"])
def test_aktivierung_behaelt_marke_bei_nichts(frei, grund):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Nichts"], labels=[M, grund])])
    erg = wm.abgleichen(gh)
    assert gh.edits == [] and erg.entfernt == [] and erg.ohne_zeile == []


@pytest.mark.parametrize("grund", ["grund:aktivierung", "Grund:Aktivierung"])
def test_aktivierung_ohne_zeile_wird_nicht_gemeldet(frei, grund):
    gh = Gh(liste=[_t(2, labels=[M, grund])])
    erg = wm.abgleichen(gh)
    assert erg.ohne_zeile == []
    assert not any("Marke ohne Zeile" in z for z in wm.meldungen(erg))
    gh = Gh(liste=[_t(3, labels=[M])])
    assert wm.abgleichen(gh).ohne_zeile == [3]


def test_ohne_aktivierung_wird_marke_bei_nichts_entfernt(frei):
    gh = Gh(liste=[_t(4, comments=["Wartet auf Hans: Nichts"], labels=[M])])
    wm.abgleichen(gh)
    assert gh.edits == [("4", "--remove-label", M)]


def test_aktivierung_setzt_fehlende_marke_bei_offener_zeile(frei):
    gh = Gh(liste=[_t(5, comments=["Wartet auf Hans: Go?"], labels=["grund:aktivierung"])])
    wm.abgleichen(gh)
    assert gh.edits == [("5", "--add-label", M)]


def test_aktivierung_einzelabruf_behaelt_marke(frei):
    gh = Gh(tickets={"6": _t(6, comments=["Wartet auf Hans: Nichts"], labels=[M, "grund:aktivierung"])})
    wm.abgleichen(gh, nr=6)
    assert gh.edits == []


def test_aktivierung_mit_zweitem_grund_greift_nicht(frei):
    gh = Gh(liste=[_t(7, comments=["Wartet auf Hans: Nichts"], labels=[M, "grund:aktivierung", "grund:ziel"])])
    wm.abgleichen(gh)
    assert gh.edits == [("7", "--remove-label", M)]


# --- Testsperre -------------------------------------------------------------------------------------

def test_sperre_verhindert_jeden_gh_aufruf():
    aufrufe = []
    with pytest.raises(ValueError, match="gesperrt"):
        wm.abgleichen(lambda *a: aufrufe.append(a))
    assert aufrufe == []


def test_sperre_gilt_ueber_board_abgleich(monkeypatch, capsys):
    """In-process (kein Kindprozess): `_board_abgleich` ruft mit Sperre nie gh und warnt laut."""
    import os
    import ticket_sitzung as ts
    assert os.environ.get(wm.SPERR_VARIABLE)          # conftest setzt die Sperre (vererbt an Unterprozesse)
    aufrufe = []
    monkeypatch.setattr(ts, "_gh", lambda *a: aufrufe.append(a) or "")
    ts._board_abgleich()
    assert aufrufe == []
    err = capsys.readouterr().err
    assert "Wartet-Marken-Abgleich nicht gelaufen" in err and "gesperrt" in err


def test_cli_mit_und_ohne_sperre(monkeypatch, capsys):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"])])
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: gh)
    monkeypatch.setenv(wm.SPERR_VARIABLE, "1")
    assert wm.main(["--nur-zeigen"]) == 1 and gh.aufrufe == []
    assert "gesperrt" in capsys.readouterr().err
    monkeypatch.delenv(wm.SPERR_VARIABLE)
    assert wm.main(["--nur-zeigen"]) == 0 and gh.edits == []
    assert "#1: Marke wartet-auf-hans zu setzen" in capsys.readouterr().out


# --- Aufruf aus ticket_sitzung ----------------------------------------------------------------------

def test_board_abgleich_ruft_den_marken_abgleich_zuerst(monkeypatch, capsys):
    import board_abgleich
    import ticket_sitzung as ts
    folge = []

    def marke(gh, repo=None):                     # V7 (B′7.3 (e)): der Aufrufer reicht jetzt `repo` herein
        folge.append("marke")
        return wm.Ergebnis(gesetzt=[(5, "Go?")], ohne_zeile=[6])

    def board(gh):
        folge.append("board")
        return board_abgleich.Ergebnis()

    monkeypatch.setattr(wm, "abgleichen", marke)
    monkeypatch.setattr(board_abgleich, "abgleichen", board)
    ts._board_abgleich()
    assert folge == ["marke", "board"]
    cap = capsys.readouterr()
    assert "Wartet-Marke: #5: Marke wartet-auf-hans gesetzt" in cap.out
    assert "WARNUNG: Wartet-Marke: #6: Marke ohne Zeile" in cap.err


def test_fehler_im_marken_abgleich_ist_nur_warnung(monkeypatch, capsys):
    import board_abgleich
    import ticket_sitzung as ts
    folge = []

    def marke(gh, repo=None):                     # V7 (B′7.3 (e)): der Aufrufer reicht jetzt `repo` herein
        sys.exit("ABBRUCH: Netz weg")

    monkeypatch.setattr(wm, "abgleichen", marke)
    monkeypatch.setattr(board_abgleich, "abgleichen", lambda gh: folge.append("board") or board_abgleich.Ergebnis())
    ts._board_abgleich()
    assert folge == ["board"]
    assert "WARNUNG: Wartet-Marken-Abgleich nicht gelaufen: ABBRUCH: Netz weg" in capsys.readouterr().err


# W-FD-1: Systemgrenze gh; keine echten Ticket-/Marken-Aenderungen.
E1_AB = "2026-12-21T12:00:00Z"


class E1Gh:
    def __init__(self, tickets, *, edit_fehler=False, race=False, wieder_offen=False):
        self.tickets = {t["number"]: dict(t, labels=list(t["labels"])) for t in tickets}
        self.aufrufe = []
        self.edit_fehler, self.race, self.wieder_offen = edit_fehler, race, wieder_offen

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ("api", "graphql"):
            return json.dumps(_seiten([]))
        if args[:2] == ("issue", "list"):
            assert args == ("issue", "list", "--state", "closed", "--search",
                            "label:laeuft,wartet-auf-hans", "--limit", "1000", "--json", "number,labels,closedAt")
            return json.dumps(list(self.tickets.values()))
        t = self.tickets[int(args[2])]
        if args[:2] == ("issue", "view"):
            if self.wieder_offen:
                t.update(state="OPEN", closedAt=None)
            return json.dumps(t)
        assert args[:2] == ("issue", "edit")
        if not self.edit_fehler or self.race:
            weg = args[4::2]
            t["labels"] = [l for l in t["labels"] if l["name"] not in weg]
        if self.edit_fehler:
            raise SystemExit("Netz weg")
        return ""

    @property
    def edits(self):
        return [a for a in self.aufrufe if a[:2] == ("issue", "edit")]


def e1_ticket(nr=1, *, labels=(M, "laeuft", "sonst"), closed=E1_AB):
    return dict(_t(nr, labels=labels, state="CLOSED"), closedAt=closed)


@pytest.fixture
def e1_frei(frei, monkeypatch):
    monkeypatch.setattr(wm, "NETZ_AB", E1_AB, raising=False)


def test_geschlossenes_ticket_beide_marken_abgenommen(e1_frei):
    # T-E1-1: geschlossen bedeutet jetzt beide Marken ab, nicht mehr pauschal nichts tun.
    gh = E1Gh([e1_ticket()])
    erg = wm.abgleichen(gh, nr=1)
    assert gh.edits == [("issue", "edit", "1", "--remove-label", M, "--remove-label", "laeuft")]
    assert gh.tickets[1]["labels"] == [{"name": "sonst"}]
    assert erg.ok and erg.geschlossen_entfernt == [(1, M), (1, "laeuft")]
    assert all(any(f"#1 geschlossen, Marke {m} abgenommen" in z for z in wm.meldungen(erg))
               for m in (M, "laeuft"))


def test_geschlossenes_ticket_ohne_marken_kein_schreibaufruf(e1_frei):
    # T-E1-2
    gh = E1Gh([e1_ticket(labels=("sonst",))])
    assert wm.abgleichen(gh, nr=1).ok
    assert gh.edits == []


@pytest.mark.parametrize("race", [True, False])
def test_marke_schon_weg_nach_edit_fehler_ist_erfolg(e1_frei, race):
    # T-E1-3: echte Gegenlesung nach einem fehlgeschlagenen Schreibaufruf.
    gh = E1Gh([e1_ticket()], edit_fehler=True, race=race)
    erg = wm.abgleichen(gh, nr=1)
    assert erg.ok is race
    assert len(gh.edits) == 1
    assert len([a for a in gh.aufrufe if a[:2] == ("issue", "view")]) == 2
    assert bool(erg.geschlossen_entfernt) is race


def test_geschlossene_lesen_grenze_laut(e1_frei):
    # T-E1-5
    gh = E1Gh([e1_ticket(nr) for nr in range(1000)])
    with pytest.raises(ValueError, match="LISTE_GRENZE"):
        wm.geschlossene_lesen(gh)
    assert len(gh.aufrufe) == 1 and not gh.edits


def test_zu_hans_zaehlung_ignoriert_abnahme_beim_schliessen():
    # T-E1-6: keine zusaetzliche Hans-Handlung, auch bei gleicher Sekunde.
    from zu_hans_zaehlung import zaehle
    t = dict(e1_ticket(labels=()), events=[{"typ": "LABELED", "createdAt": "2026-12-21T11:00:00Z"}])
    kwargs = dict(start_halte=[], seit="2026-12-21T10:00:00Z", mess_ende="2026-12-21T13:00:00Z")
    vorher = zaehle([t], **kwargs)
    t["events"].append({"typ": "UNLABELED", "createdAt": E1_AB})
    nachher = zaehle([t], **kwargs)
    assert (nachher["a"], nachher["b"], nachher["u"]) == (vorher["a"], vorher["b"], vorher["u"])
    assert nachher["a"] == nachher["b"] == 0


@pytest.mark.parametrize("offen", [True, False])
def test_closed_abnahme_nur_bei_aktuell_geschlossenem_ticket(e1_frei, offen):
    # T-E1-9: Python-Weg; Workflow-Form wird in der Werkstatt geprueft.
    gh = E1Gh([e1_ticket()], wieder_offen=offen)
    erg = wm.abgleichen(gh, nr=1)
    assert erg.ok and bool(gh.edits) is not offen


@pytest.mark.parametrize("closed,abnahme", [("2026-12-18T00:00:00Z", False), (E1_AB, True)])
def test_kommentar_an_altes_geschlossenes_ticket_mit_marke_schreibt_nichts(e1_frei, closed, abnahme):
    # T-E1-10: derselbe Einzelticket-Pfad fuer Kommentare und Edits.
    gh = E1Gh([e1_ticket(closed=closed)])
    assert wm.abgleichen(gh, nr=1).ok
    assert bool(gh.edits) is abnahme


@pytest.mark.parametrize("closed,offen,erwartet", [
    ("2026-12-18T00:00:00Z", False, "nein"), (E1_AB, False, "ja"), (E1_AB, True, "nein")])
def test_action_weg_vorschritt_prueft_stichtag_wie_der_python_weg(e1_frei, monkeypatch, capsys,
                                                                          closed, offen, erwartet):
    # T-E1-11: echter CLI-Pfad, nur gh ersetzt.
    gh = E1Gh([e1_ticket(closed=closed)], wieder_offen=offen)
    monkeypatch.setattr(wm, "_gh_cli", lambda repo: gh)
    assert wm.main(["--abnahme-berechtigt", "--nr", "1"]) == 0
    assert capsys.readouterr().out.strip() == erwartet
    assert len(gh.aufrufe) == 1 and not gh.edits


@pytest.mark.parametrize("labels,offen,erwartet", [((M,), False, 1), (("laeuft",), False, 1),
                                                  ((), False, 0), ((M, "laeuft"), True, 0)])
def test_closed_pruefschritt_liest_frisch_und_wird_rot(e1_frei, monkeypatch, labels, offen, erwartet):
    # T-E1-12: Pruefschritt-Logik des Workflows gegen Fake-gh.
    gh = E1Gh([e1_ticket(labels=labels)], wieder_offen=offen)
    monkeypatch.setattr(wm, "_gh_cli", lambda repo: gh)
    assert wm.main(["--abnahme-pruefen", "--nr", "1"]) == erwartet
    assert gh.aufrufe == [("issue", "view", "1", "--json", "state,labels")]


def test_modul_ist_eigenstaendig():
    import ast
    baum = ast.parse((SKRIPTE / "wartet_marke.py").read_text(encoding="utf-8"))
    importe = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            importe.update(alias.name.split(".")[0] for alias in knoten.names)
        elif isinstance(knoten, ast.ImportFrom):
            importe.add((knoten.module or "").split(".")[0])
    # Router-Entscheid Runde 13 / Modul-Docstring: welle_merge liefert nur TICKET_REPO;
    # echte AST-Imports pruefen, nicht Teilstrings in Erklaerungen.
    assert not importe.intersection({"ticket_sitzung", "wurzeln"})
    assert "welle_merge" in importe


# W-FD-5: nur gh-Systemgrenze ersetzt, main und gemeinsame Abnahme bleiben echt.
class E4Gh(E1Gh):
    def __init__(self, tickets, body=None, *, offen=(), fehler=(), ungueltig=None):
        super().__init__(tickets)
        self.body = body
        self.offen, self.fehler, self.ungueltig = offen, fehler, ungueltig

    def __call__(self, *args):
        if args[0] == "api":
            self.aufrufe.append(args)
            assert args == ("api", "repos/{owner}/{repo}/issues/comments/123")
            if self.ungueltig == "netz":
                raise SystemExit("Kommentar nicht lesbar")
            if self.ungueltig == "json":
                return "kein JSON"
            kommentar = {"id": 123, "body": self.body,
                         "url": "https://api.github.com/repos/owner/repo/issues/comments/123",
                         "issue_url": "https://api.github.com/repos/owner/repo/issues/5005"}
            if self.ungueltig == "fremd":
                kommentar["issue_url"] = "https://api.github.com/repos/owner/repo/issues/999"
            if self.ungueltig == "anderes_repo":
                kommentar["issue_url"] = "https://api.github.com/repos/fremd/repo/issues/5005"
            return json.dumps(kommentar)
        if args[:2] == ("issue", "list"):
            self.aufrufe.append(args)
            return json.dumps([t for t in self.tickets.values()
                               if t["state"] == "CLOSED" and any(
                                   l["name"] in wm.GESCHLOSSEN_MARKEN for l in t["labels"])])
        if args[:2] == ("issue", "view") and int(args[2]) in self.offen:
            self.tickets[int(args[2])]["state"] = "OPEN"
        if args[:2] == ("issue", "edit") and int(args[2]) in self.fehler:
            self.aufrufe.append(args)
            raise SystemExit("Edit fehlgeschlagen")
        return super().__call__(*args)


def _e4_liste(monkeypatch, capsys, gh):
    monkeypatch.setattr(wm, "_gh_cli", lambda repo: gh)
    assert wm.main(["--geschlossene", "--nur-zeigen"]) == 0
    ausgabe = capsys.readouterr()
    assert not gh.edits
    gh.body = ausgabe.out
    return ausgabe.out


def test_geschlossene_lauf_nur_remove_label(frei, monkeypatch, capsys):
    # T-E4-1: auch Altbestand ohne NETZ_AB; Reissleine nach zwei Ticket-Fehlern.
    monkeypatch.setattr(wm, "NETZ_AB", None)
    for fehler in ((), (1, 2)):
        gh = E4Gh([e1_ticket(nr, closed="2026-12-18T00:00:00Z") for nr in (1, 2, 3)], fehler=fehler)
        _e4_liste(monkeypatch, capsys, gh)
        assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == bool(fehler)
        ausgabe = capsys.readouterr()
        assert len(gh.edits) == (2 if fehler else 3)
        assert all(a[3:] == ("--remove-label", M, "--remove-label", "laeuft") for a in gh.edits)
        assert all(a[0] == "api" or a[:2] in (("issue", "list"), ("issue", "view"),
                                              ("issue", "edit")) for a in gh.aufrufe)
        assert len([a for a in gh.aufrufe if a[0] == "api"]) == 1
        if fehler:
            assert "#1" in ausgabe.err and "#2" in ausgabe.err
            assert gh.tickets[3]["labels"] == e1_ticket()["labels"]
        else:
            assert all(t["labels"] == [{"name": "sonst"}] for t in gh.tickets.values())
    gh.aufrufe.clear()
    for args in (["--geschlossene"], ["--liste-kommentar", "123"],
                 ["--geschlossene", "--nur-zeigen", "--liste-kommentar", ""],
                 ["--geschlossene", "--nur-zeigen", "--nr", "1"],
                 ["--geschlossene", "--abnahme-pruefen", "--nr", "1"]):
        with pytest.raises(SystemExit) as exc:
            wm.main(args)
        assert exc.value.code == 2
    monkeypatch.setenv(wm.SPERR_VARIABLE, "1")
    assert wm.main(["--geschlossene", "--nur-zeigen"]) == 1
    assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == 1
    assert gh.aufrufe == []


def test_geschlossene_lauf_idempotent(frei, monkeypatch, capsys):
    # T-E4-2: zweiter echter CLI-Lauf mit demselben Kommentar schreibt nichts.
    gh = E4Gh([e1_ticket()])
    _e4_liste(monkeypatch, capsys, gh)
    assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == 0
    capsys.readouterr()
    gh.aufrufe.clear()
    assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == 0
    assert "0 Änderungen" in capsys.readouterr().out
    assert not gh.edits


def test_geschlossene_liste_entspricht_lauf(frei, monkeypatch, capsys):
    # T-E4-3: stdout ist unmittelbar als EIN Listen-Kommentar verwendbar.
    gh = E4Gh([e1_ticket(1), e1_ticket(2, labels=("laeuft", "sonst"))])
    text = _e4_liste(monkeypatch, capsys, gh)
    assert "#1 wartet-auf-hans" in text and "#1 laeuft" in text and "#2 laeuft" in text
    assert "sonst" not in text
    assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == 0
    ausgabe = capsys.readouterr()
    assert {int(a[2]) for a in gh.edits} == {1, 2}
    assert "#1" in ausgabe.err and "#2" in ausgabe.err


@pytest.mark.parametrize("abweichung", ["ticket", "marke", "offen", "leer", "fremd",
                                      "anderes_repo", "netz", "json", "text", "doppelt"])
def test_lauf_schreibt_nur_marken_der_veroeffentlichten_liste(frei, monkeypatch, capsys, abweichung):
    # T-E4-4 (RED): fehlender CLI-Modus verhindert heute die geschuetzte Bereinigung.
    gh = E4Gh([e1_ticket(1, labels=(M,))])
    _e4_liste(monkeypatch, capsys, gh)
    if abweichung == "ticket":
        gh.tickets[2] = e1_ticket(2)
    elif abweichung == "marke":
        gh.tickets[1]["labels"].append({"name": "laeuft"})
    elif abweichung == "offen":
        gh.offen = (1,)
    elif abweichung == "leer":
        gh.body = ""
    elif abweichung == "text":
        gh.body += "\n#2 unbekannte-marke\n"
    elif abweichung == "doppelt":
        gh.body += "\n#1 wartet-auf-hans\n"
    else:
        gh.ungueltig = abweichung
    assert wm.main(["--geschlossene", "--liste-kommentar", "123"]) == 1
    ausgabe = capsys.readouterr()
    assert ausgabe.err
    if abweichung == "ticket":
        assert "#2" in ausgabe.err
        assert {int(a[2]) for a in gh.edits} == {1}
        assert gh.tickets[2]["labels"] == e1_ticket(2)["labels"]
    else:
        assert not gh.edits
    if abweichung in ("leer", "fremd", "anderes_repo", "netz", "json", "text", "doppelt"):
        assert gh.aufrufe[-1][0] == "api"  # ungueltiger Kommentar: kein weiterer Zugriff


# --- Workflow-Form ----------------------------------------------------------------------------------



def test_ab1_trennzeile_nur_im_auto_stand():
    """#6418: nur ein echter Auto-Stand wird getrennt, und nur seine Zitatzeilen fallen weg."""
    wm = _modul_ab1()
    hand = "## Stand 2026-12-19 (ticket-877)\n<!-- ks-bilanz ticket-877 -->\n> Wartet auf Hans: Nichts  "
    assert wm.bilanz_abtrennen(hand) == (hand, None)
    stand = "## Stand 2026-12-19 (ticket-877) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)"
    text = wm.bilanz_anhaengen(stand, "877", "a\n\n> b\n")
    assert text.endswith("<!-- ks-bilanz ticket-877 -->\n> a  \n>\n> > b  \n>")
    assert wm.bilanz_abtrennen(text) == (stand, "a\n\n> b\n")
    assert wm.bilanz_abtrennen(text + "\nOffen: Nachtrag") == (stand + "\nOffen: Nachtrag", "a\n\n> b\n")


def _modul_ab1():
    import wartet_marke
    return wartet_marke
