"""W18 E1: Quelle `leitstand` mit Fake-`gh`, nur erfundene Daten, kein Netz und kein Unterprozess.

Fängt: Rechenweg, Formprüfung, Seiten-Fortsetzung. Fängt nicht: echte GitHub-Antworten und Dauer.
"""
import base64
import json
import re
import subprocess
from datetime import datetime, timezone

import abnahme_seite as ab
import cockpit_erzeuger as ce
import cockpit_leitstand as cl
import cockpit_quellen as cq
import pytest
import welle_merge

JETZT = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
HEUTE = "2026-11-29"
TICKETS, BAU = "erfunden/tickets", "erfunden/code"


def ticket(nr, eltern=None, unter=0, titel=None, marken=(), text="", blockiert=()):
    return {"id": f"I{nr}", "number": nr, "title": titel or f"Vorhaben {nr}", "body": text,
            "createdAt": "2026-11-01T10:00:00Z", "updatedAt": "2026-11-28T10:00:00Z",
            "parent": None if eltern is None else {"number": eltern},
            "subIssuesSummary": {"total": unter},
            "labels": {"totalCount": len(marken), "nodes": [{"name": m} for m in marken]},
            "blockedBy": {"totalCount": len(blockiert),
                          "nodes": [{"number": n, "state": "OPEN"} for n in blockiert]}}


def kind(nr, zu=None):
    return {"number": nr, "title": f"Teil {nr}", "state": "CLOSED" if zu else "OPEN", "closedAt": zu}


def pr(nr, zweig, gelandet):
    return {"number": nr, "headRefName": zweig, "mergedAt": gelandet, "updatedAt": gelandet}


def datei(**abweichend):
    return dict({"schema": 1, "delegator": 1, "schwerpunkte": [], "bereiche": {}, "ausblenden": [],
                 "zusaetzlich": []}, **abweichend)


class Gh:
    """Beantwortet genau die lesenden Abrufe der Quelle; Seitengröße 100 wie GitHub."""

    def __init__(self, offen=(), unter=None, zu=(), prs=(), bau_prs=(), inhalt=None, datei_antwort=None,
                 alte=None, abnahme=()):
        # `abnahme`: {Dateiname: Blob} des Zweigs `abnahme`, None = Zweig fehlt.
        self.abnahme = None if abnahme is None else dict(abnahme)
        self.offen, self.unter, self.zu = list(offen), unter or {}, list(zu)
        self.alte = alte or {}  # nur per Nummer lesbar (außerhalb des Fensters): {nr: Eltern-Nummer}
        self.prs = {TICKETS: list(prs), BAU: list(bau_prs)}
        self.inhalt = datei() if inhalt is None else inhalt
        self.datei_antwort = datei_antwort
        self.unter_seite_weiter = False
        self.aufrufe = []

    def __call__(self, args, *, timeout=None):
        self.aufrufe.append(args)
        assert args[:2] == ["gh", "api"], args
        assert not {"-X", "--method"} & set(args), "nur lesende Abrufe"
        if args[2].startswith("repos/"):
            return self._datei(args)
        assert args[2] == "graphql"
        felder = [a.split("=", 1) for a in args if "=" in a]
        query = dict(f for f in felder if f[0] == "query")["query"]
        werte = {k: v for k, v in felder if k != "query"}
        if "nodes(ids:" in query:
            return self._antwort({"nodes": [self._unter(v) for k, v in felder if k == "ids[]"]})
        repo = werte["owner"] + "/" + werte["repo"]
        if "object(expression:" in query:
            assert repo == TICKETS and '"abnahme:"' in query
            baum = None if self.abnahme is None else {"entries": [
                {"name": n, "type": "blob", "object": o} for n, o in self.abnahme.items()]}
            return self._antwort({"repository": {"object": baum}})
        if "issue(number:" in query:
            return self._nach_nummer(args, [int(n) for n in re.findall(r"t(\d+): issue\(", query)])
        if "pullRequests(" in query:
            liste = sorted(self.prs[repo], key=lambda p: p["updatedAt"], reverse=True)
            # GitHub filtert selbst: ohne das Argument kämen auch PRs mit anderem Ziel-Zweig.
            if 'baseRefName: "main"' in query:
                liste = [p for p in liste if p.get("base", "main") == "main"]
            return self._antwort({"repository": {"pullRequests": self._seite(liste, werte)}})
        liste = self.offen if "states:OPEN" in query else self.zu
        return self._antwort({"repository": {"issues": self._seite(liste, werte)}})

    def _nach_nummer(self, args, nummern):
        """Wie `gh`: fehlt eine Nummer, Exit 1, Antwort mit `errors` auf stdout."""
        knoten = {f"t{n}": {"parent": None if self.alte[n] is None else {"number": self.alte[n]}}
                  if n in self.alte else None for n in nummern}
        fehler = [{"type": "NOT_FOUND", "path": ["repository", f"t{n}"]} for n in nummern if n not in self.alte]
        antwort = {"data": {"repository": knoten}}
        if not fehler:
            return json.dumps(antwort)
        raise subprocess.CalledProcessError(1, args, output=json.dumps(dict(antwort, errors=fehler)),
                                            stderr="gh: Could not resolve to an Issue")

    @staticmethod
    def _antwort(daten):
        return json.dumps({"data": daten})

    @staticmethod
    def _seite(liste, werte):
        ab = int(werte.get("c", 0))
        weiter = ab + 100 < len(liste)
        return {"totalCount": len(liste), "nodes": liste[ab:ab + 100],
                "pageInfo": {"hasNextPage": weiter, "endCursor": str(ab + 100) if weiter else None}}

    def _unter(self, kennung):
        nr = int(kennung[1:])
        kinder = self.unter.get(nr, [])
        return {"number": nr, "subIssues": {"totalCount": len(kinder), "nodes": kinder,
                                            "pageInfo": {"hasNextPage": self.unter_seite_weiter}}}

    def _datei(self, args):
        assert args[2] == f"repos/{TICKETS}/contents/schwerpunkte.json?ref=leitstand"
        if self.datei_antwort is not None:
            return self.datei_antwort()
        text = self.inhalt if isinstance(self.inhalt, str) else json.dumps(self.inhalt)
        return json.dumps({"type": "file", "encoding": "base64", "size": len(text),
                           "content": base64.encodebytes(text.encode()).decode()})


def huelle(tmp_path, eintraege=(), zustand="ok"):
    """`eintraege`: (nr, frage_echt) je wartendem Ticket; erfundene Wartende-Hülle desselben Laufs."""
    zeilen = [{"nr": nr, "frage": "Graph-Abbruch x: Probe", "frage_echt": frage} for nr, frage in eintraege]
    pfad = tmp_path / "wartende.json"
    pfad.write_text(json.dumps({"schema": 1, "quelle": "wartende", "zustand": zustand,
                                "fehler": None if zustand == "ok" else {"text": "Probe-Ausfall"},
                                "daten": {"anzahl": len(zeilen), "eintraege": zeilen}}), encoding="utf-8")
    return pfad


def lesen(gh, wartende=None):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cq, "aufruf", gh)
        daten = cl.lesen(ticket_repo=TICKETS, bau_repo=BAU, wartende_datei=wartende, jetzt=JETZT)
    ce.schema_pruefen("leitstand", daten)  # jede Ausgabe hält den strengen Vertrag des Sammlers
    return daten


def nach_nr(daten):
    return {i["nr"]: i for i in daten["initiativen"]}


def familie(**kw):
    """Initiative 10 mit Unter-Tickets 11, 12, 13."""
    return Gh(offen=[ticket(10, unter=3), ticket(11, 10), ticket(12, 10), ticket(13, 10)],
              unter={10: [kind(11), kind(12), kind(13)]}, **kw)


def test_wartet_frage_und_marke(tmp_path):
    d = lesen(familie(), huelle(tmp_path, [(11, "Welche Farbe?"), (12, "Wie breit?"), (13, None)]))
    assert (nach_nr(d)[10]["wf"], nach_nr(d)[10]["wm"]) == (2, 1)
    assert d["wartet"]["alle"] == {"11": "frage", "12": "frage", "13": "marke"}
    # Alte Hülle ohne den Schlüssel: unbekannt, nicht „nur Marke“ und nicht 0.
    pfad = huelle(tmp_path, [(11, None)])
    alt = json.loads(pfad.read_text(encoding="utf-8"))
    del alt["daten"]["eintraege"][0]["frage_echt"]
    pfad.write_text(json.dumps(alt), encoding="utf-8")
    d = lesen(familie(), pfad)
    assert d["wartet"] is None and "frage_echt" in d["wartet_grund"]
    assert nach_nr(d)[10]["wf"] is None and nach_nr(d)[10]["wm"] is None


def test_wartet_summe_gleich_kachel(tmp_path):
    gh = familie()
    gh.offen.append(ticket(30))
    # 30 liegt ohne Initiative, 99 ist seit der Wartende-Lesung nicht mehr offen.
    d = lesen(gh, huelle(tmp_path, [(11, "Frage"), (12, None), (30, "Frage"), (99, None)]))
    w = d["wartet"]
    assert (w["anzahl"], w["frage"], w["marke"]) == (4, 2, 2)
    assert (w["aussen_frage"], w["aussen_marke"]) == (1, 1)
    assert sum(i["wf"] + i["wm"] for i in d["initiativen"]) + w["aussen_frage"] + w["aussen_marke"] == 4
    for datei_ in (huelle(tmp_path, [(11, "Frage")], zustand="ausgefallen"),
                   tmp_path / "fehlt.json", None):
        d = lesen(familie(), datei_)
        assert d["wartet"] is None and d["wartet_grund"]
        assert nach_nr(d)[10]["wf"] is None


def test_zurechnung_naechste_initiative(tmp_path):
    gh = Gh(offen=[ticket(10, unter=2), ticket(11, 10, unter=1), ticket(12, 11), ticket(20, 10, unter=1),
                   ticket(21, 20)],
            unter={10: [kind(11), kind(20)], 20: [kind(21)]},
            zu=[{"number": 13, "parent": {"number": 12}}],
            prs=[pr(1, "ticket/13-a", "2026-11-29T08:00:00Z"), pr(2, "ticket/21-b", "2026-11-29T08:00:00Z"),
                 pr(3, "ticket/777-fremd", "2026-11-29T08:00:00Z")],
            inhalt=datei(zusaetzlich=[20]))
    d = lesen(gh, huelle(tmp_path, [(12, "Frage"), (21, None)]))
    i = nach_nr(d)
    assert sorted(i) == [10, 20]
    assert i[10]["tage7"][-1] == {"d": HEUTE, "n": 1, "nrs": [13]}
    assert i[20]["tage7"][-1] == {"d": HEUTE, "n": 1, "nrs": [21]}
    assert (i[10]["wf"], i[10]["wm"], i[20]["wf"], i[20]["wm"]) == (1, 0, 0, 1)
    assert d["ausserhalb"]["tage7"][-1]["nrs"] == [777]
    assert any("1 Ticket" in h and "Eltern-Weg" in h for h in d["hinweise"])


def test_gearbeitet_je_tag_berlin():
    gh = familie(
        prs=[pr(1, "ticket/11-a", "2026-11-28T08:00:00Z"), pr(2, "ticket/11-b", "2026-11-28T09:00:00Z"),
             pr(3, "ticket/12-c", "2026-11-28T23:30:00Z"),  # in Berlin schon der 29.
             pr(4, "welle/probe", "2026-11-29T08:00:00Z"), pr(5, "ticket/13-alt", "2026-11-01T08:00:00Z")],
        bau_prs=[pr(1, "ticket/11-code", "2026-11-28T10:00:00Z")])
    d = lesen(gh)
    i = nach_nr(d)[10]
    assert [t["d"] for t in i["tage7"]] == [f"2026-11-{n}" for n in range(23, 30)]
    assert i["tage7"][-2] == {"d": "2026-11-28", "n": 1, "nrs": [11]}
    assert i["tage7"][-1] == {"d": HEUTE, "n": 1, "nrs": [12]}
    assert len(i["wochen9"]) == 9 and i["wochen9"][-1] == {"von": "2026-11-23", "bis": HEUTE, "n": 2}
    assert i["wochen9"][0]["von"] == "2026-09-28"
    assert sum(w["n"] for w in i["wochen9"]) == 3  # 13 in seiner früheren Woche
    assert d["ohne_nummer"] == {"tage7": 1, "wochen9": 1}


def test_nur_prs_mit_ziel_main_zaehlen():
    seitenzweig = dict(pr(2, "ticket/12-b", "2026-11-29T08:00:00Z"), base="sammelzweig")
    d = lesen(familie(prs=[pr(1, "ticket/11-a", "2026-11-29T08:00:00Z"), seitenzweig]))
    assert nach_nr(d)[10]["tage7"][-1] == {"d": HEUTE, "n": 1, "nrs": [11]}


def test_ueber_tausend_prs_vollstaendig():
    nummern = range(1000, 2001)
    gh = Gh(offen=[ticket(10, unter=1)], unter={10: [kind(11)]},
            zu=[{"number": n, "parent": {"number": 10}} for n in nummern],
            prs=[pr(n, f"ticket/{n}-x", "2026-11-29T08:00:00Z") for n in nummern]
            + [pr(n, f"ticket/{n}-alt", "2025-01-01T08:00:00Z") for n in range(3000, 3300)])
    d = lesen(gh)
    assert nach_nr(d)[10]["tage7"][-1]["n"] == 1001


def test_alte_geschlossene_vorfahren(tmp_path):
    # 10 -> 11 -> 12 -> 15 -> offen 13; 12 und 15 sind lange geschlossen und in keiner Liste.
    # 14 hat gelandet und steht selbst in keiner Liste; 999 gibt es nicht mehr.
    gh = Gh(offen=[ticket(10, unter=1), ticket(13, 15)], unter={10: [kind(11, "2026-01-01T10:00:00Z")]},
            alte={15: 12, 12: 11, 14: 12},
            prs=[pr(n, f"ticket/{n}-x", "2026-11-29T08:00:00Z") for n in (13, 14, 999)])
    d = lesen(gh, huelle(tmp_path, [(13, "Frage")]))
    assert nach_nr(d)[10]["tage7"][-1]["nrs"] == [13, 14]
    assert (nach_nr(d)[10]["wf"], d["wartet"]["aussen_frage"]) == (1, 0)
    assert d["ausserhalb"]["tage7"][-1]["nrs"] == [999]
    assert len(d["hinweise"]) == 1 and "Eltern-Weg" in d["hinweise"][0] and "1 Ticket," in d["hinweise"][0]

    # Nur „nicht vorhanden“ ist ein Hinweis; jeder andere Fehler beim Nachlesen lässt die Quelle ausfallen.
    for antwort in ("", json.dumps({"errors": [{"type": "RATE_LIMITED"}]})):
        def gestoert(args):
            if any("issue(number:" in a for a in args):
                raise subprocess.CalledProcessError(1, args, output=antwort, stderr="gh: Probe")
            return gh(args)

        with pytest.raises(subprocess.CalledProcessError):
            lesen(gestoert)


def test_cli_einstieg_reicht_wartende_datei(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GH_REPO", TICKETS)  # main() setzt die Variable; so wird sie zurückgestellt.
    monkeypatch.setattr(welle_merge, "TICKET_REPO", TICKETS)
    monkeypatch.setattr(cq, "BAU_REPO", BAU)
    monkeypatch.setattr(cq, "aufruf", familie())
    pfad = huelle(tmp_path, [(11, "Frage")])
    assert cq.main(["leitstand", "--wartende-datei", str(pfad)]) == 0
    daten = json.loads(capsys.readouterr().out)
    assert daten["wartet"]["alle"] == {"11": "frage"}


@pytest.mark.parametrize("kaputt,wort", [
    ("kein json", "JSON"),
    (datei(delegator="1"), "delegator"),
    (datei(schwerpunkte=[{"name": "A", "gewicht": 101, "direkt": [10], "rand": []}]), "gewicht"),
    (datei(schwerpunkte=[{"name": "A", "gewicht": 1, "direkt": [], "rand": []}] * 2), "doppelt"),
    (datei(bereiche={"B": ["10"]}), "bereiche"),
    (datei(ausblende=[10]), "ausblende"),
    ({"schema": 1}, "fehlt"),
])
def test_schwerpunkt_datei_fehler_sichtbar(kaputt, wort):
    gut = datei(schwerpunkte=[{"name": "A", "gewicht": 50, "direkt": [10], "rand": [99]}])
    d = lesen(familie(inhalt=gut))
    assert d["datei"]["fehler"] is None and d["schwerpunkte"] == [{"name": "A", "gewicht": 50}]
    assert nach_nr(d)[10]["fokus"] == {"A": "direkt"}
    assert any("#99" in h for h in d["datei"]["hinweise"])  # unbekannte Nummer: Hinweis, kein Fehler

    d = lesen(familie(inhalt=kaputt))
    assert wort in d["datei"]["fehler"]
    assert d["schwerpunkte"] == [] and nach_nr(d)[10]["fokus"] == {}

    def nicht_da():
        raise subprocess.CalledProcessError(1, "gh", stderr="gh: Not Found (HTTP 404)")

    d = lesen(familie(datei_antwort=nicht_da))
    assert "404" in d["datei"]["fehler"] and d["schwerpunkte"] == []
    zu_gross = familie(datei_antwort=lambda: json.dumps(
        {"type": "file", "encoding": "none", "size": 1_500_000, "content": ""}))
    assert "1 MB" in lesen(zu_gross)["datei"]["fehler"]

    def netz():
        raise subprocess.CalledProcessError(1, "gh", stderr="gh: Bad Gateway (HTTP 502)")

    with pytest.raises(subprocess.CalledProcessError):
        lesen(familie(datei_antwort=netz))


def test_initiativ_regel():
    offen = [
        ticket(1, unter=2), ticket(2, 1),  # Delegator und sein direktes Kind (2)
        ticket(10, unter=1), ticket(11, 10, unter=1), ticket(12, 11),  # (1) Wurzel; Kind mit Unter-Tickets nicht
        ticket(13, marken=("rolle:planer",)), ticket(14, titel="Probe (Manager)"),  # (1) ohne Unter-Tickets
        ticket(15),  # gewöhnlich
        ticket(16, 555, unter=1),  # (1) Eltern-Ticket geschlossen
        ticket(20, 10), ticket(21, 10), ticket(22, 10),  # (3) direkt, rand; (4)
        ticket(30, unter=1),  # ausgeblendet
    ]
    gh = Gh(offen=offen, unter={1: [kind(2), kind(3, "2026-11-28T10:00:00Z")]},
            inhalt=datei(schwerpunkte=[{"name": "A", "gewicht": 1, "direkt": [20], "rand": [21]}],
                         zusaetzlich=[22], ausblenden=[30], bereiche={"Werkbank": [10]}))
    d = lesen(gh)
    i = nach_nr(d)
    assert sorted(i) == [2, 10, 13, 14, 16, 20, 21, 22]
    assert (i[20]["fokus"], i[21]["fokus"]) == ({"A": "direkt"}, {"A": "rand"})
    assert (i[10]["bereich"], i[13]["rolle"], i[14]["rolle"]) == ("Werkbank", "Planer", "Manager")
    assert d["offen_gesamt"] == len(offen)


@pytest.mark.parametrize("stelle", ["unter", "marken", "blockiert"])
def test_seitenfortsetzung_ist_fehler(stelle):
    gh = familie()
    if stelle == "unter":
        gh.unter_seite_weiter = True
    elif stelle == "marken":
        gh.offen[1]["labels"]["totalCount"] = 51
    else:
        gh.offen[1]["blockedBy"]["totalCount"] = 51
    with pytest.raises(ValueError, match="unvollständig"):
        lesen(gh)


# ---------------------------------------------------------------- W18 E4: Abnahme-Seiten

def blob(inhalt, **abweichend):
    return dict({"byteSize": len(inhalt.encode("utf-8")), "isTruncated": False, "isBinary": False, "text": inhalt},
                **abweichend)


def abnahme_zeile(nr, zustand, satz="Satz", ziel="ja", titel=None):
    zeit = datetime.fromisoformat("2026-11-28T10:00:00+01:00")
    return ab.Zeile(nr, zustand, ab.zelle(satz), ab.zelle(ziel), zeit, ab.name_bereinigen(titel or f"Teil {nr}"))


def abnahme_text(nr, bereiche, kopf="", bilanzen=None):
    seite = ab.Seite(nr, f"Vorhaben {nr}", ab.absatz(kopf), bereiche, dict(bilanzen or {}))
    return ab.ausgeben(seite)


def bilanz(nr, text="Fertig.", wort=""):
    return ab.Bilanz(f"Teil {nr}", f"{ab.ticket_url(nr)}#issuecomment-{nr}", text, wort,
                     "28.11.2026, 09:00 Uhr")


def test_abnahme_datei_vollstaendig():
    wort = "**Abgenommen am 28.11.2026, 12:00 — Hans’ Wort:** „&lt;passt>“"
    bereiche = [
        ab.Bereich(ab.name_bereinigen("Bau <eins>"), ab.absatz("# 3 <Stück> offen"), [
            abnahme_zeile(11, "neu", "a | b \\ <c>", "teils · <Rest> | offen", "Titel <x>"),
            abnahme_zeile(12, "offen", ziel="–")]),
        ab.Bereich("Zwei", ab.absatz("\\roh bleibt"), [
            abnahme_zeile(13, "abgenommen"), abnahme_zeile(14, "geparkt", ziel="–")])]
    markdown = "## Kopf\n\nText mit **fett** und `code`\n\n- Punkt <b>"
    text = abnahme_text(10, bereiche, "> Wozu <das> dient",
                        {11: bilanz(11, markdown), 13: bilanz(13, wort=wort)})
    d = lesen(familie(abnahme={"10.md": blob(text), "README.md": blob("egal")}))
    a = nach_nr(d)[10]["abnahme"]
    assert a["kopf"] == "> Wozu <das> dient"
    assert [(b["name"], b["text"]) for b in a["bereiche"]] == [
        ("Bau <eins>", "# 3 <Stück> offen"), ("Zwei", "\\roh bleibt")]
    zeilen = [z for b in a["bereiche"] for z in b["zeilen"]]
    assert [(z["nr"], z["zustand"]) for z in zeilen] == [
        (11, "neu"), (12, "offen"), (13, "abgenommen"), (14, "geparkt")]
    assert {k: zeilen[0][k] for k in ("titel", "satz", "ziel", "zeit")} == {
        "titel": "Titel <x>", "satz": "a | b \\ <c>", "ziel": "teils · <Rest> | offen",
        "zeit": "2026-11-28T10:00:00+01:00"}
    assert zeilen[1]["bilanz"] is None and zeilen[3]["bilanz"] is None
    erste = zeilen[0]["bilanz"]
    assert [b["art"] for b in erste["bloecke"]] == ["titel", "absatz", "punkt"]
    assert {"art": "fett", "text": "fett"} in erste["bloecke"][1]["teile"]
    assert "".join(t["text"] for t in erste["bloecke"][2]["teile"]) == "Punkt <b>"
    assert (erste["zeit"], erste["url"], erste["wort"]) == (
        "28.11.2026, 09:00 Uhr", f"{ab.ticket_url(11)}#issuecomment-11", "")
    assert zeilen[2]["bilanz"]["wort"] == "Abgenommen am 28.11.2026, 12:00 — Hans’ Wort: „<passt>“"
    assert d["hinweise"] == []


def test_abnahme_fehlt_oder_unlesbar():
    def seite_(nr):
        return abnahme_text(nr, [ab.Bereich("Eins", "", [abnahme_zeile(nr + 1, "offen")])])

    offen = [ticket(nr, unter=1) for nr in (10, 20, 30, 40, 50)]
    unter = {nr: [kind(nr + 1)] for nr in (10, 20, 30, 40, 50)}
    dateien = {"10.md": blob(seite_(10)), "30.md": blob(seite_(30) + "von Hand ergänzt\n"),
               "40.md": blob(seite_(40)[:40], isTruncated=True),
               "50.md": blob("", isBinary=True, text=None, byteSize=9), "999.md": blob(seite_(999))}
    d = lesen(Gh(offen=offen, unter=unter, abnahme=dateien))
    i = nach_nr(d)
    assert [z["nr"] for z in i[10]["abnahme"]["bereiche"][0]["zeilen"]] == [11]
    assert i[20]["abnahme"] is None
    for nr, wort in ((30, "nicht lesbar"), (40, "gekürzt"), (50, "UTF-8")):
        assert set(i[nr]["abnahme"]) == {"fehler"}, i[nr]["abnahme"]
        assert f"{nr}.md" in i[nr]["abnahme"]["fehler"] and wort in i[nr]["abnahme"]["fehler"]
    assert len(d["hinweise"]) == 1 and "999.md" in d["hinweise"][0]

    d = lesen(Gh(offen=offen, unter=unter, abnahme=None))
    assert [x["abnahme"] for x in d["initiativen"]] == [None] * 5
    assert len(d["hinweise"]) == 1 and "Zweig `abnahme` fehlt" in d["hinweise"][0]


def test_abnahme_abruf_ausfall_laesst_quelle_stehen():
    def gh_fehler(args):
        raise subprocess.CalledProcessError(1, args, output="", stderr="gh: erfundener 502")

    def zeitlimit(args):
        raise subprocess.TimeoutExpired(args, 120)

    def graphql(_):
        return json.dumps({"data": None, "errors": [{"message": "erfundener GraphQL-Fehler"}]})

    def fremd(_):
        return json.dumps({"data": {"repository": {"object": {"entries": [
            {"name": "10.md", "type": "blob", "object": None}]}}}})

    def lauf(antwort):
        basis = familie()
        return lesen(lambda args, **_: antwort(args) if any("object(expression:" in a for a in args) else basis(args))

    for antwort, wort in ((gh_fehler, "erfundener 502"), (zeitlimit, "Zeitlimit"),
                          (graphql, "erfundener GraphQL-Fehler"), (fremd, "unerwartete Antwort"),
                          (lambda _: "kein json", "Expecting value"), (lambda _: "[]", "unerwartete Antwort")):
        d = lauf(antwort)
        i = nach_nr(d)[10]
        assert i["gesamt"] == 3, "die übrigen Daten fehlen"
        assert set(i["abnahme"]) == {"fehler"} and wort in i["abnahme"]["fehler"], i["abnahme"]
        assert len(d["hinweise"]) == 1 and wort in d["hinweise"][0], d["hinweise"]

    def programmfehler(_):
        raise RuntimeError("erfundener Programmfehler")

    with pytest.raises(RuntimeError):
        lauf(programmfehler)


def test_abnahme_abruf_eigenes_zeitlimit(monkeypatch):
    """Nachbar: test_abnahme_abruf_ausfall_laesst_quelle_stehen wirft `TimeoutExpired` sofort;
    nur neu: der Abruf läuft mit dem Standard-Zeitlimit, und der Erzeuger beendet vorher die ganze Quelle.
    """
    basis, limits = familie(), {}

    def aufruf(args, *, timeout=cq.ZEITGRENZE_S, env=None):
        if any("object(expression:" in a for a in args):
            limits["abnahme"] = timeout
            raise subprocess.TimeoutExpired(args, timeout)
        limits.setdefault("sonst", set()).add(timeout)
        return basis(args)

    monkeypatch.setattr(cq, "aufruf", aufruf)
    d = cl.lesen(ticket_repo=TICKETS, bau_repo=BAU, jetzt=JETZT)
    assert limits == {"abnahme": 30, "sonst": {cq.ZEITGRENZE_S}}
    assert limits["abnahme"] < ce.ZEITGRENZE_S
    i = nach_nr(d)[10]
    assert i["gesamt"] == 3, "die übrigen Daten fehlen"
    assert i["abnahme"] == {"fehler": "Zeitlimit 30 s überschritten"}
    assert d["hinweise"] == ["Abnahme-Seiten unbekannt, Abruf gescheitert: Zeitlimit 30 s überschritten"]


def test_nicht_eingeordnete_initiative():
    offen = [ticket(nr, unter=1) for nr in (10, 20, 30, 40)]
    gut = datei(schwerpunkte=[{"name": "A", "gewicht": 1, "direkt": [10], "rand": [40]}], bereiche={"B": [20]})
    d = lesen(Gh(offen=offen, inhalt=gut))
    assert d["nicht_eingeordnet"] == [{"nr": 30, "titel": "Vorhaben 30"}]
    d = lesen(Gh(offen=offen, inhalt="kein json"))
    assert d["datei"]["fehler"] and d["nicht_eingeordnet"] == []
