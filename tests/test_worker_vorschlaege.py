# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W2-E2 (#1845): Tests fuer scripts/worker_vorschlaege.py - ohne Netz, ohne Modell.

Alle `gh`-Aufrufe laufen ueber `ticket_sitzung._gh`; hier ersetzt durch eine Welt aus gefaelschten Tickets.
Beispiele des Bauplans: 15, 16, 17 (Skript-Teil), 29-32, 37-39 (Skript-Teil), 35 (Material).
"""
import copy
import datetime
import glob
import json
import os
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import ticket_sitzung as ts  # noqa: E402
import worker_vorschlaege as wv  # noqa: E402
from _pr_gh_fake import _pr_antwort, _pr_seiten

HEUTE = datetime.date(2026, 11, 14)


@pytest.mark.parametrize("fehler", [None, "pfad", "datum", "unlesbar", "fenster", "inaktiv", "aktiv_fehlt", "lesemenge", "fremd", "ausgeblieben", "nie"])
def test_marker_material_nur_nach_acht_nachweisen(tmp_path, monkeypatch, fehler):
    from test_schliessen_gegenprobe import marker_welt, marker_pruefen
    # Dieselbe echte Dateiwelt wie bei der Gegenprobe; kein Ersetzen der Freigabelogik.
    welt = marker_welt.__wrapped__(tmp_path, monkeypatch)
    marker_pruefen(welt, fehler)
    t = welt[0]
    b = wv.block_bauen(t["number"], wv.ART_SCHLIESSEN, t, [], [], {}, datetime.date(2026, 12, 15))
    assert ("Prüftermin-Marker freigegeben" in b["block"]) is (fehler is None)
    assert ("Prüftermin-Marker gesperrt" in b["block"]) is (fehler is not None)
    assert "Schließ-Gegenprobe" in wv.kriterien(wv.ART_SCHLIESSEN)["nein"]


def kommentar(i, text, login="hans", created="2026-11-01T00:00:00Z"):
    return {"id": "IC_%d" % i, "author": {"login": login}, "body": text, "createdAt": created}


def ticket(nr, titel, state="OPEN", parent=None, labels=(), body="", kommentare=(), updated="2026-11-10T00:00:00Z"):
    return {"number": nr, "title": titel, "state": state, "parent": parent, "labels": list(labels),
            "body": body, "comments": list(kommentare), "updatedAt": updated}


class GhFake:
    """Antwortet auf die gh-Aufrufe von worker_vorschlaege und ticket_sitzung._lage_baum_gesammelt."""

    def __init__(self, tickets, prs=(), kaputt_ticket=(), aufrufe=None):
        self.tickets = {t["number"]: t for t in tickets}
        self.prs = list(prs)
        self.kaputt_ticket = set(kaputt_ticket)
        self.seiten = None                 # feste GraphQL-Antwort (Seitenliste) fuer Fehlerfaelle
        self.aufrufe = [] if aufrufe is None else aufrufe

    def _kinder(self, nr):
        return [t for t in self.tickets.values() if t["parent"] == nr]

    def __call__(self, *args, zeit=None):
        a = list(args)
        self.aufrufe.append(a)
        if a[:2] == ["issue", "list"]:
            state = a[a.index("--state") + 1]
            liste = []
            for t in sorted(self.tickets.values(), key=lambda x: x["number"]):
                if state == "open" and t["state"] != "OPEN":
                    continue
                kinder = self._kinder(t["number"])
                eintrag = {"number": t["number"], "title": t["title"], "state": t["state"],
                           "labels": [{"name": n} for n in t["labels"]],
                           "parent": {"number": t["parent"]} if t["parent"] else None,
                           "blockedBy": None,
                           "subIssuesSummary": ({"total": len(kinder),
                                                 "completed": sum(1 for k in kinder if k["state"] == "CLOSED")}
                                                if kinder else None)}
                liste.append(eintrag)
            return json.dumps(liste)
        if a[:2] == ["api", "graphql"]:
            return json.dumps(_pr_antwort(self, args))
        if a[:2] == ["repo", "view"]:
            return json.dumps({"nameWithOwner": "test/repo"})
        if a[:2] == ["issue", "view"]:
            nr = int(a[2])
            if nr in self.kaputt_ticket:
                raise SystemExit("ABBRUCH: `gh issue view` fehlgeschlagen: HTTP 504 Nichts angelegt.")
            t = self.tickets[nr]
            return json.dumps({"title": t["title"], "body": t["body"], "comments": t["comments"],
                               "labels": [{"name": n} for n in t["labels"]], "updatedAt": t["updatedAt"],
                               "state": t["state"]})
        raise AssertionError("unerwarteter gh-Aufruf: %r" % (a,))


def pr(nr, ticket_nr, state="MERGED"):
    return {"repo": "test/repo", "number": nr, "state": state,
            "headRefName": "ticket/%d-kurz" % ticket_nr, "mergedAt": None}


def welt():
    """Wurzel 100 mit 101 (PR gemergt -> schliessen) und 102 (kein PR -> oeffnen), 103 mit offenem PR (weiter)."""
    return [
        ticket(100, "Wurzel Eins", labels=["laeuft"]),
        ticket(101, "Fertig gebaut", parent=100, body="Etappe E1.", kommentare=[
            kommentare_stand("Wartet auf Hans: Nichts.")]),
        ticket(102, "Startbereit", parent=100, body="Beschreibung ohne Vorgaenger."),
        ticket(103, "Im Bau", parent=100),
    ], [pr(900, 101), pr(901, 103, "OPEN")]


def kommentare_stand(text):
    return kommentar(1, "Stand: %s" % text)


@pytest.fixture
def basis(tmp_path):
    ordner = tmp_path / "worktrees"
    ordner.mkdir()
    return ordner


def lauf(monkeypatch, basis, tickets, prs=(), **kw):
    monkeypatch.setattr(ts, "_gh", GhFake(tickets, prs, **kw))
    return wv.lauf(heute=HEUTE, basis_pfad=basis)


def vorschlag_von(b, nr, art=None):
    treffer = [v for v in b["vorschlaege"] if v["nr"] == nr and (art is None or v["art"] == art)]
    assert len(treffer) == 1, (nr, [(v["nr"], v["art"]) for v in b["vorschlaege"]])
    return treffer[0]


# --- Sammeln (Beispiele 15, 16) ---------------------------------------------------------------
def test_sammelt_schliessen_und_oeffnen_je_wurzel(monkeypatch, basis):
    t, prs = welt()
    b = lauf(monkeypatch, basis, t, prs)
    assert b["routine"] == "vorschlaege" and b["wurzeln"] == 1
    assert sorted((v["nr"], v["art"]) for v in b["vorschlaege"]) == [(101, "schließen"), (102, "öffnen")]
    assert b["melden"] == [] and b["warnungen"] == []
    assert "geraeumt" not in b                # abraeumen/geraeumt gehoert zu W1


def test_block_traegt_material_beispiel_15_und_16(monkeypatch, basis):
    t, prs = welt()
    b = lauf(monkeypatch, basis, t, prs)
    s = vorschlag_von(b, 101)["block"]
    assert s.startswith("=== VORSCHLAG #101 · Art: schließen · vollständig ===")
    for muss in ("Titel: Fertig gebaut", "Marken: ", "heute: 2026-11-14", "Ticket-Text:\nEtappe E1.",
                 "Kommentare (gezeigt 1 von 1):", "Wartet auf Hans: Nichts.",
                 "PRs des Tickets: repo #900 MERGED ticket/101-kurz",
                 "Baum-Liste (4 Zeilen):", "#100 · offen · Wurzel Eins", "#103 · offen · Im Bau",
                 "Hinweise des Skripts (keine Urteile):", "(i) #nr im Text mit Zustand:",
                 "(ii) Daten nach heute:", "(iii) Stichwort-Treffer:", "=== ENDE VORSCHLAG #101 ==="):
        assert muss in s, muss
    o = vorschlag_von(b, 102)["block"]
    assert "Art: öffnen" in o and "PRs des Tickets: keine" in o and "Kommentare (gezeigt 0 von 0):\nkeine" in o


def test_nur_wurzeln_mit_unter_tickets(monkeypatch, basis):
    t, prs = welt()
    t.append(ticket(200, "Einzelkind ohne Unter-Tickets"))
    gh = GhFake(t, prs)
    monkeypatch.setattr(ts, "_gh", gh)
    assert wv.wurzeln_lesen() == [100]


def test_abraeumen_wird_verworfen_und_vorhandener_ordner_unterdrueckt(monkeypatch, basis):
    t, prs = welt()
    t.append(ticket(104, "Geschlossen mit Ordner", state="CLOSED", parent=100))
    (basis / "104").mkdir()      # -> Angebot `abräumen` (gehoert zu W1)
    (basis / "102").mkdir()      # Ordner steht -> kein `öffnen`
    b = lauf(monkeypatch, basis, t, prs)
    assert [(v["nr"], v["art"]) for v in b["vorschlaege"]] == [(101, "schließen")]


def test_dauer_marke_bekommt_nie_ein_angebot(monkeypatch, basis):
    t, prs = welt()
    t[2]["labels"] = ["dauer"]
    b = lauf(monkeypatch, basis, t, prs)
    assert [v["nr"] for v in b["vorschlaege"]] == [101]


# --- Hinweise (Beispiele 31, 32) ---------------------------------------------------------------
def test_hinweis_datum_nach_heute_und_fremde_sitzung_beispiel_31(monkeypatch, basis):
    t, prs = welt()
    t[2]["body"] = "W4 am 2026-11-15 starten. Heute waere 2026-11-14, frueher 2026-10-01."
    t.append(ticket(105, "Fremde Sitzung", parent=100,
                    body="Kein eigener Ordner: Gearbeitet wird in der Sitzung #1438\nzweite Zeile"))
    b = lauf(monkeypatch, basis, t, prs)
    o = vorschlag_von(b, 102)["block"]
    assert "(ii) Daten nach heute: 2026-11-15\n" in o
    f = vorschlag_von(b, 105)["block"]
    assert "[Sitzung #] Kein eigener Ordner: Gearbeitet wird in der Sitzung #1438" in f   # eine Zeile, ein Treffer
    assert "zweite Zeile" not in f.split("(iii)")[1]


def test_hinweise_sind_keine_urteile_beispiel_32(monkeypatch, basis):
    t, prs = welt()
    t.append(ticket(950, "Alt und erledigt", state="CLOSED"))
    t.append(ticket(106, "Nur Wellen-Name", parent=100, body="Startet nach W-X-7, siehe #950 (Plan) und #1234."))
    t.append(ticket(107, "W-X-7 Vorgaenger", parent=100))
    b = lauf(monkeypatch, basis, t, prs)
    s = vorschlag_von(b, 106)["block"]
    assert "(i) #nr im Text mit Zustand: #950 geschlossen; #1234 Zustand unbekannt\n" in s
    assert "[nach W] Startet nach W-X-7" in s
    assert "#107 · offen · W-X-7 Vorgaenger" in s          # Baum-Liste traegt den Wellen-Namen
    for v in b["vorschlaege"]:                            # das Skript urteilt nie
        assert "urteil" not in v and "nein" not in v and b["melden"] == []


# --- Kuerzungs-Regel (Beispiel 39) -------------------------------------------------------------
def _komm(n, laenge):
    return [kommentar(i, "x" * laenge) for i in range(n)]


def test_kommentar_budget_macht_den_block_gekuerzt(monkeypatch, basis):
    t, prs = welt()
    t[2]["body"] = "Nach W-X."
    t[2]["comments"] = _komm(20, 700) + []
    b = lauf(monkeypatch, basis, t, prs)
    v = vorschlag_von(b, 102)
    assert v["gekuerzt"] is True
    assert v["block"].startswith("=== VORSCHLAG #102 · Art: öffnen · GEKÜRZT (nur ja oder unklar) ===")
    assert "Kommentare (gezeigt 12 von 20; 8 ältere nicht gezeigt):" in v["block"]


def test_drei_kommentare_sind_vollstaendig(monkeypatch, basis):
    t, prs = welt()
    t[2]["comments"] = _komm(3, 700)
    v = vorschlag_von(lauf(monkeypatch, basis, t, prs), 102)
    assert v["gekuerzt"] is False and "· vollständig ===" in v["block"]
    assert "Kommentare (gezeigt 3 von 3):" in v["block"]


@pytest.mark.parametrize("aenderung,erwartet", [
    ("einzelkommentar", "[gekürzt, 500 Zeichen fehlen]"),
    ("ticket_text", "[gekürzt, 100 Zeichen fehlen]"),
    ("prs", "(+1 ältere nicht gezeigt)"),
    ("baum", "nur die ersten 60"),
])
def test_jede_kuerzung_macht_den_block_gekuerzt(monkeypatch, basis, aenderung, erwartet):
    t, prs = welt()
    if aenderung == "einzelkommentar":
        t[2]["comments"] = [kommentar(1, "y" * (wv.KOM_EINZEL + 500))]
    elif aenderung == "ticket_text":
        t[2]["body"] = "z" * (wv.TEXT_MAX + 100)
    elif aenderung == "prs":
        prs = prs + [pr(950 + i, 102) for i in range(wv.PR_MAX + 1)]
    elif aenderung == "baum":
        t += [ticket(300 + i, "Geschwister %d" % i, parent=100, labels=["wartet-auf-hans"]) for i in range(70)]
    v = vorschlag_von(lauf(monkeypatch, basis, t, prs), 102)
    assert v["gekuerzt"] is True and "GEKÜRZT (nur ja oder unklar)" in v["block"]
    assert erwartet in v["block"]


def test_grenzwerte_wie_im_plan():
    assert (wv.TEXT_MAX, wv.KOM_BUDGET, wv.KOM_EINZEL, wv.PR_MAX, wv.GESCHW_MAX) == (6000, 9000, 3000, 5, 60)


# --- Pruefsumme / Wiederholungsschluessel (Beispiele 17, 38) -----------------------------------
def _summe(monkeypatch, basis, aendern=None, prs=None):
    t, p = welt()
    if aendern:
        aendern(t)
    return vorschlag_von(lauf(monkeypatch, basis, t, p if prs is None else prs), 102)["pruefsumme"]


def test_pruefsumme_stabil_bei_unveraendertem_material(monkeypatch, basis):
    a = _summe(monkeypatch, basis)
    assert a == _summe(monkeypatch, basis) and len(a) == 64


def test_pruefsumme_aendert_sich_bei_jeder_materialaenderung(monkeypatch, basis):
    basis_summe = _summe(monkeypatch, basis)

    def text(t): t[2]["body"] = "Beschreibung ohne Vorgaenger!"                 # ein Zeichen

    def titel(t): t[2]["title"] = "Startbereit?"

    def marke(t): t[2]["labels"] = ["notwendigkeit:muss"]

    def neuer_kommentar(t): t[2]["comments"] = [kommentar(7, "neu")]

    def geschwister_zustand(t): t[3]["state"] = "CLOSED"

    def geschwister_titel(t): t[3]["title"] = "Im Bau (W-X)"

    for f in (text, titel, marke, neuer_kommentar, geschwister_zustand, geschwister_titel):
        assert _summe(monkeypatch, basis, f) != basis_summe, f.__name__
    # bestehender Kommentar umformuliert: gleiche Zahl, gleiche Id, anderer Text
    mit = _summe(monkeypatch, basis, neuer_kommentar)

    def umformuliert(t): t[2]["comments"] = [kommentar(7, "neu!")]
    assert _summe(monkeypatch, basis, umformuliert) != mit
    # ein neuer PR und ein geaenderter PR-Zustand
    assert _summe(monkeypatch, basis, prs=welt()[1] + [pr(910, 102, "CLOSED")]) != basis_summe


def test_pruefsumme_ignoriert_heute_und_updated_at(monkeypatch, basis):
    t, prs = welt()
    monkeypatch.setattr(ts, "_gh", GhFake(t, prs))
    a = vorschlag_von(wv.lauf(heute=HEUTE, basis_pfad=basis), 102)["pruefsumme"]
    b = vorschlag_von(wv.lauf(heute=HEUTE + datetime.timedelta(days=3), basis_pfad=basis), 102)["pruefsumme"]
    assert a == b
    t2 = copy.deepcopy(t)
    t2[2]["updatedAt"] = "2026-11-14T10:00:00Z"
    monkeypatch.setattr(ts, "_gh", GhFake(t2, prs))
    assert vorschlag_von(wv.lauf(heute=HEUTE, basis_pfad=basis), 102)["pruefsumme"] == a


def test_pruefsumme_deckt_auch_nicht_gezeigte_kommentare(monkeypatch, basis):
    """Die Summe gilt vor der Kuerzung: ein aelterer, nicht gezeigter Kommentar zaehlt mit."""
    def viele(t): t[2]["comments"] = _komm(20, 700)

    def viele_und_aeltester_anders(t):
        t[2]["comments"] = _komm(20, 700)
        t[2]["comments"][0]["body"] = "w" * 700

    assert _summe(monkeypatch, basis, viele) != _summe(monkeypatch, basis, viele_und_aeltester_anders)


def test_t7_139_prs_beider_repos_bleiben_unterscheidbar():
    """T7-139 | Audit b3a383099779, gpt-6.1-terra: Zustandstausch darf nicht unsichtbar sein."""
    tk = ticket(102, "Startbereit")
    prs = [dict(pr(900, 102, "OPEN"), repo="test/Bau_System"),
           dict(pr(900, 102, "MERGED"), repo="test/Das_System")]

    def block(ps):
        return wv.block_bauen(102, wv.ART_OEFFNEN, tk, ps, [], {}, HEUTE)

    a = block(prs)
    vertauscht = [dict(prs[0], state="MERGED"), dict(prs[1], state="OPEN")]
    assert a["pruefsumme"] != block(vertauscht)["pruefsumme"]
    for p in prs:
        assert "%s #%d %s %s" % (p["repo"].split("/")[-1], p["number"],
                                   p["state"], p["headRefName"]) in a["block"]
    assert block(list(reversed(prs))) == a
    assert block([dict(prs[0], headRefName="ticket/102-neu"), prs[1]])["pruefsumme"] != a["pruefsumme"]

    # Viele neuere Nummern eines Repos duerfen das andere nicht verdraengen.
    viele = [dict(pr(1000 + i, 102), repo="test/Bau_System") for i in range(wv.PR_MAX + 1)]
    viele += [dict(pr(1, 102), repo="test/Das_System")]
    b = block(viele)
    zeile = b["block"].split("PRs des Tickets: ", 1)[1].splitlines()[0]
    assert b["gekuerzt"] is True and zeile.count("ticket/102-kurz") == wv.PR_MAX
    assert "Das_System #1 MERGED" in zeile and "Bau_System #1005 MERGED" in zeile
    assert "Bau_System #1000 MERGED" not in zeile
    # Ein alter offener Antrag muss auch vor den neuesten gemergten stehen.
    offen = block(viele + [dict(pr(2, 102, "OPEN"), repo="test/Das_System")])
    zeile = offen["block"].split("PRs des Tickets: ", 1)[1].splitlines()[0]
    assert zeile.startswith("Das_System #2 OPEN") and zeile.count("ticket/102-kurz") == wv.PR_MAX
    # Auch ein nicht gezeigter PR gehoert zur Pruefsumme.
    assert block([dict(viele[0], state="CLOSED")] + viele[1:])["pruefsumme"] != b["pruefsumme"]


# --- Fehler laut (Beispiel 8 sinngemaess fuer W2) ----------------------------------------------
def test_gh_fehler_an_einem_ticket_ist_warnung_nicht_abbruch(monkeypatch, basis):
    t, prs = welt()
    b = lauf(monkeypatch, basis, t, prs, kaputt_ticket=[101])
    assert [v["nr"] for v in b["vorschlaege"]] == [102]
    assert len(b["warnungen"]) == 1 and b["warnungen"][0]["nr"] == 101 and "504" in b["warnungen"][0]["text"]


def test_abbruch_einer_wurzel_ist_warnung_naechste_wurzel_laeuft(monkeypatch, basis):
    t, prs = welt()
    t += [ticket(200, "Wurzel Zwei"), ticket(201, "Startbereit Zwei", parent=200)]
    monkeypatch.setattr(ts, "_gh", GhFake(t, prs))
    echt = ts._lage_baum_gesammelt

    def baum(nr, eintraege):
        if str(nr) == "100":
            sys_exit = SystemExit("ABBRUCH: `gh issue list` lieferte genau 3000 Tickets")
            raise sys_exit
        return echt(nr, eintraege)

    monkeypatch.setattr(ts, "_lage_baum_gesammelt", baum)
    b = wv.lauf(heute=HEUTE, basis_pfad=basis)
    assert [v["nr"] for v in b["vorschlaege"]] == [201]
    assert b["warnungen"][0]["nr"] == 100 and "3000" in b["warnungen"][0]["text"]


def test_main_exit_1_wenn_gesamtliste_ausfaellt(monkeypatch, capsys):
    def kaputt(*a, zeit=None):
        raise SystemExit("ABBRUCH: `gh issue list` fehlgeschlagen: Netz")
    monkeypatch.setattr(ts, "_gh", kaputt)
    assert wv.main(["--json"]) == 1
    assert "FEHLER" in capsys.readouterr().err


def test_main_json_ist_ein_objekt(monkeypatch, capsys, basis):
    t, prs = welt()
    monkeypatch.setattr(ts, "_gh", GhFake(t, prs))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(basis))
    assert wv.main(["--json", "--nur-pruefen"]) == 0
    daten = json.loads(capsys.readouterr().out)
    assert daten["nur_pruefen"] is True and len(daten["vorschlaege"]) == 2
    assert set(daten["vorschlaege"][0]) == {"nr", "art", "wurzel", "titel", "gekuerzt", "pruefsumme", "block"}


def test_klartext_nennt_vorschlaege_und_warnungen(monkeypatch, basis):
    t, prs = welt()
    b = lauf(monkeypatch, basis, t, prs, kaputt_ticket=[101])
    text = wv.klartext(b)
    assert "1 Vorschlaege" in text and "#102 öffnen vollstaendig" in text and "WARNUNG: #101" in text


# --- Merk-Datei des Mini-Hooks bleibt unberuehrt (Beispiel 17) --------------------------------
def test_merk_datei_wird_nie_beruehrt(monkeypatch, basis, tmp_path):
    t, prs = welt()
    merk = tmp_path / "merk"
    merk.mkdir()
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(merk))
    for name in ("_angebote_merken", "_angebote_merken_laut", "_angebote_gemerkt", "_angebote_merk_pfad",
                 "_angebote_fingerabdruck"):
        def verboten(*a, _n=name, **k):
            raise AssertionError("%s darf nie aufgerufen werden" % _n)
        monkeypatch.setattr(ts, name, verboten)
    vorher = {p: os.path.getmtime(p) for p in glob.glob(str(_REPO / "_runtime" / "angebote_merk_*.json"))}
    lauf(monkeypatch, basis, t, prs)
    nachher = {p: os.path.getmtime(p) for p in glob.glob(str(_REPO / "_runtime" / "angebote_merk_*.json"))}
    assert vorher == nachher and list(merk.iterdir()) == []


def test_ticket_sitzung_bleibt_unberuehrt_kein_lage_json():
    quelle = (_REPO / "scripts" / "ticket_sitzung.py").read_text(encoding="utf-8")
    assert "lage --json" not in quelle and '"--json", action' not in quelle.split("def cmd_lage")[0][-4000:]


# --- Kopplung an die privaten Funktionen (Plan W2-E2 Punkt 1) ----------------------------------
def test_kopplung_private_funktionen_haben_die_gelesene_form(monkeypatch, basis):
    t, prs = welt()
    monkeypatch.setattr(ts, "_gh", GhFake(t, prs))
    eintraege = []
    ts._lage_baum_gesammelt("100", eintraege)
    assert [e["nr"] for e in eintraege] == ["100", "101", "102", "103"]
    assert set(eintraege[0]) == {"nr", "ebene", "zustand", "vorschlag", "blocker", "marken"}
    assert [e["ebene"] for e in eintraege] == [1, 2, 2, 2]
    angebote = ts._angebote_sammeln(eintraege, basis)
    assert angebote == {"schließen": ["101"], "öffnen": ["102"]}
    assert (ts.ANGEBOT_SCHLIESSEN, ts.ANGEBOT_OEFFNEN, ts.ANGEBOT_ABRAEUMEN) == ("schließen", "öffnen", "abräumen")


# --- Pruefliste -------------------------------------------------------------------------------
def test_kriterien_je_art_ja_nein_unklar_mit_den_kennungen():
    for art, kennungen, unklar in (("öffnen", ("Ö1", "Ö2", "Ö3"), "Ö4"),
                                   ("schließen", ("S1", "S2", "S3", "S4"), "S5")):
        k = wv.kriterien(art)
        assert list(k) == ["ja", "nein", "unklar"]
        assert tuple(wv.NEIN_KENNUNGEN[art]) == kennungen
        for kennung in kennungen:
            assert kennung in k["nein"]
        assert unklar in k["unklar"]
    with pytest.raises(ValueError):
        wv.kriterien("abräumen")
    assert set(wv.FREMDZUSTAND_KENNUNGEN) == {"Ö1", "Ö2", "Ö3", "S4"}


# --- Audit Runde 1 (#1845) ---------------------------------------------------------------------------
def test_pr_liste_vollstaendig_ohne_kappe_keine_warnung(monkeypatch, basis):
    t, prs = welt()
    b = lauf(monkeypatch, basis, t, prs)
    assert b["warnungen"] == [] and b["eingeschraenkt"] == []
    assert not any(v["gekuerzt"] for v in b["vorschlaege"]) and not any("Such-Kappe" in v["block"] for v in b["vorschlaege"])


def test_pr_liste_ueber_1000_prs_findet_alten_pr(monkeypatch, basis):
    """Keine Kappe mehr: 1200 fremde PRs mehr als die alte Such-Kappe, der PR von #101 steht ganz am Anfang."""
    t, prs = welt()
    fremd = [{"repo": "test/repo", "number": 2000 + i, "state": "CLOSED", "headRefName": "ticket/9%d-x" % i, "mergedAt": None}
             for i in range(1200)]
    v = vorschlag_von(lauf(monkeypatch, basis, t, prs + fremd), 101)
    assert "#900 MERGED ticket/101-kurz" in v["block"] and v["gekuerzt"] is False


def test_pr_abruf_unvollstaendig_ist_ein_laut_fehler(monkeypatch, basis, capsys):
    t, prs = welt()
    class SammelKaputt(GhFake):
        def __call__(self, *args, **kw):
            if "q=repo:test/repo is:pr head:ticket/101- head:ticket/102-" in args:
                return json.dumps(_pr_seiten([prs[0]], total=5))
            return super().__call__(*args, **kw)
    gh = SammelKaputt(t, prs)
    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(basis))
    assert wv.main(["--json"]) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "unvollstaendig" in aus.err and "issueCount" in aus.err


def test_pr_t10_genau_ein_sammelabruf_fuer_alle_vorschlaege(monkeypatch, basis):
    t, prs = welt()
    t += [ticket(200, "Zweite Wurzel", labels=["laeuft"]), ticket(201, "Weiteres Angebot", parent=200)]
    gh = GhFake(t, prs)
    monkeypatch.setattr(ts, "_gh", gh)
    b = wv.lauf(heute=HEUTE, basis_pfad=basis)
    assert {v["nr"] for v in b["vorschlaege"]} == {101, 102, 201}
    suchen = [x for a in gh.aufrufe for x in a if x.startswith("q=")]
    assert suchen == ["q=repo:test/repo is:pr head:ticket/100- head:ticket/101- head:ticket/102- head:ticket/103-",
                      "q=repo:test/repo is:pr head:ticket/200- head:ticket/201-",
                      "q=repo:test/repo is:pr head:ticket/101- head:ticket/102- head:ticket/201-"]


def test_pruefsumme_erfasst_kommentar_autor_und_datum(monkeypatch, basis):
    def mit(**kw):
        def f(t): t[2]["comments"] = [kommentar(7, "gleicher Text", **kw)]
        return _summe(monkeypatch, basis, f)
    a = mit()
    assert mit(login="anderer") != a and mit(created="2026-11-02T00:00:00Z") != a


def test_hinweis_i_erkennt_ein_und_fuenfstellige_nummern_nur_mit_wortgrenze():
    h1, _, _ = wv.hinweise(5, "siehe #7, #12345 und #99abc, #1234", "2026-11-14", {7: "OPEN", 12345: "CLOSED"})
    assert h1 == "#7 offen; #1234 Zustand unbekannt; #12345 geschlossen"


def test_pruefsumme_festwert_mit_repo_und_zweig():
    """GL-10/B'7.7: sechstes Kuerzungsglied bleibt 0; Repo und Zweig erweitern das Material.
    Neuer Festwert unabhaengig aus der expliziten JSON-Materialliste berechnet;
    der alte Hash ohne Repo/Zweig ist wegen der gewollten Schemaaenderung nicht mehr gueltig.
    """
    tk = {"title": "T", "body": "b", "labels": []}
    koms = [{"id": "1", "body": "k", "author": {"login": "a"}, "createdAt": "x"}]
    summe = wv.pruefsumme(tk, ["laeuft"], koms,
                          [{"repo": "test/repo", "number": 5, "state": "MERGED", "headRefName": "ticket/1-kurz"}],
                          ["#1 · OPEN · T"],
                          ("a", "b", "c"), kuerzung=(0, False, False, False, False, 0))
    assert summe == "9f06fa6e6d3591fd3b9b8bb0b4c7f7f7552fcc6d6316dd69589110a70d314b26"


def test_ab1_vorschlag_pruefung_liest_bilanz_nicht():
    """#6418: Erzaehltes in der Bilanz ist kein offener Halt und verbraucht kein Zeichen-Budget."""
    import wartet_marke
    stand = ("## Stand 2026-11-13 (ticket-1) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
             "Fertig: gebaut\nWartet auf Hans: Nichts")
    voll = wartet_marke.bilanz_anhaengen(stand, 1, "Offen: erzählt #77 bis 2099-01-01\n" + "x" * wv.KOM_EINZEL)
    t = ticket(1, "Erfunden", kommentare=[kommentar(1, voll)])
    b = wv.block_bauen(1, wv.ART_SCHLIESSEN, t, [], [], {}, HEUTE)
    assert "Fertig: gebaut" in b["block"] and "erzählt" not in b["block"] and "2099-01-01" not in b["block"]
    assert b["gekuerzt"] is False
