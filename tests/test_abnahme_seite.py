"""#6418 AB-2: Abnahme-Seiten. GitHub ist eine Attrappe an der Prozess-Naht `gh_prozess`; kein Netz.

Faengt: veraenderte/fehlende Bilanz, verlorene Eintraege, Abnahme ohne Hans' Wort, zerstoerte Tabelle,
falsche Zeiten, ueberschriebene volle Seite. Faengt nicht: echtes GitHub-Verhalten, Ansicht im Browser.
Alle Tickets und Texte sind erfunden.
"""
import base64
import importlib.util
import json
import re
import sys
import zoneinfo
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import abnahme_seite as ab  # noqa: E402
import wartet_marke  # noqa: E402
import welle_merge  # noqa: E402

BILANZ = ("FERTIG: Erfundene Lampe gebaut  \n\n  eingerückt | Strich\n## Überschrift\n> Zitat\n"
          "<!-- ks-zeile 9 neu x -->\nOffen: nichts")


def nennt_repo(args):
    if args[0] == "issue":
        return "--repo" in args and args[args.index("--repo") + 1] == welle_merge.TICKET_REPO
    return any(a.startswith("repos/%s/" % welle_merge.TICKET_REPO) for a in args)


class GitHub:
    def __init__(self):
        platzhalter = "# Abnahme-Seiten\n\nNoch keine Seite angelegt (Ticket #6418).\n"   # wie auf dem Zweig
        self.dateien, self.tickets, self.kinder = {"README.md": platzhalter}, {}, {}
        self.schreibaufrufe, self.dazwischen, self.ohne_inhalt = [], None, set()
        self.fassung = {"README.md": 1}
        self.aufrufe = []
        self.nachrichten, self.nach_schreiben = [], {}

    def ticket(self, nr, titel="Erfundenes Ticket", state="OPEN", eltern=None, bilanz=None, kommentare=()):
        t = {"number": nr, "title": titel, "state": state, "comments": list(kommentare),
             "closedAt": "2027-01-01T12:00:00Z" if state == "CLOSED" else None}
        if bilanz is not None:
            self.stand(t, bilanz)
        self.tickets[nr] = t
        if eltern:
            self.kinder.setdefault(eltern, []).append(nr)
        return t

    def stand(self, t, bilanz, kennung=1):
        kopf = ("## Stand 2027-01-01 (ticket-%d) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
                "Wartet auf Hans: Nichts" % t["number"])
        t["comments"].append({"body": wartet_marke.bilanz_anhaengen(kopf, t["number"], bilanz),
                              "createdAt": "2027-01-01T10:00:00Z",
                              "url": "https://example.test/%d#issuecomment-%d" % (t["number"], kennung)})

    def schreiben(self, datei, text):
        self.dateien[datei] = text
        self.fassung[datei] = self.fassung.get(datei, 0) + 1

    def __call__(self, args, eingabe=None):
        self.aufrufe.append(list(args))
        assert nennt_repo(args), "Aufruf ohne Ticket-Repo: %s" % args
        if args[0] == "issue":
            assert args[1] == "view"
            return 0, json.dumps(self.tickets[int(args[2])]), ""
        if args[1:3] == ["-X", "PUT"]:
            datei, d = args[3].rsplit("/", 1)[1], json.loads(eingabe)
            self.schreibaufrufe.append(datei)
            assert d["branch"] == "abnahme" and not any(len(a) > 200 for a in args)
            if self.dazwischen and datei != "README.md":
                lauf, self.dazwischen = self.dazwischen, None
                lauf()
            if d.get("sha") != (str(self.fassung[datei]) if datei in self.dateien else None):
                return 1, "", "gh: is at other sha (HTTP 409)"
            self.schreiben(datei, base64.b64decode(d["content"]).decode("utf-8"))
            self.nachrichten.append(d["message"])
            self.nach_schreiben.pop(datei, lambda: None)()
            return 0, "{}", ""
        pfad = args[1]
        if "/sub_issues" in pfad:
            eltern = int(pfad.split("/issues/")[1].split("/")[0])
            return 0, json.dumps([[
                {"number": n, "state": self.tickets[n]["state"].lower(),
                 "repository_url": "https://api.github.com/repos/" + ab.REPO,
                 "sub_issues_summary": {"total": len(self.kinder.get(n, []))}}
                for n in self.kinder.get(eltern, [])]]), ""
        if pfad.endswith("contents?ref=abnahme"):
            return 0, json.dumps([{"name": n} for n in self.dateien]), ""
        datei = pfad.split("/contents/")[1].split("?")[0]
        if datei not in self.dateien:
            return 1, "", "gh: Not Found (HTTP 404)"
        roh = self.dateien[datei].encode("utf-8")
        leer = datei in self.ohne_inhalt
        return 0, json.dumps({"encoding": "none" if leer else "base64", "size": len(roh), "sha": str(self.fassung[datei]),
                              "content": "" if leer else base64.encodebytes(roh).decode("ascii")}), ""

    def seite(self, nr=10):
        return ab.einlesen(self.dateien["%d.md" % nr])


@pytest.fixture
def gh(monkeypatch):
    welt = GitHub()
    welt.uhr = datetime(2027, 1, 1, 14, 0, tzinfo=ab.berlin())

    def uhr():
        welt.uhr += timedelta(minutes=1)
        return welt.uhr

    monkeypatch.setattr(ab, "gh_prozess", welt)
    monkeypatch.setattr(ab, "jetzt", uhr)
    welt.ticket(10, "Erfundene Initiative")
    welt.ticket(5, "Lampe", eltern=10, bilanz=BILANZ)
    welt.ticket(6, "Stuhl", eltern=10, bilanz="FERTIG: Stuhl steht")
    assert ab.main(["text", "10", "--text", "Erfundener Kopf"]) == 0
    welt.schreibaufrufe.clear()
    return welt


def eintragen(nr, *mehr, seite=10, bereich="Möbel", satz="Neu gebaut", ziel="ja"):
    return ab.main(["eintragen", str(nr), "--seite", str(seite), "--bereich", bereich, "--satz", satz,
                    "--ziel", ziel, *mehr])


def abnehmen(*nrn, wort="passt so"):
    return ab.main(["abnehmen", *map(str, nrn), "--hans-wort", wort])


def test_ab2_bilanz_steht_zeichengleich_auf_der_seite(gh):
    assert eintragen(5) == 0
    assert gh.seite().bilanzen[5].text == BILANZ
    assert "\n".join("> %s  " % z if z else ">" for z in BILANZ.split("\n")) in gh.dateien["10.md"]
    assert gh.seite().bilanzen[5].url.endswith("#issuecomment-1")
    assert "| [Erfundene Initiative](10.md) | 1 | 0 |" in gh.dateien["README.md"]
    assert "Noch keine Seite" not in gh.dateien["README.md"]


@pytest.mark.parametrize("fall", ["kein_stand", "fehlt_hier"])
def test_ab2_ohne_bilanz_kein_eintrag(gh, fall, capsys):
    t = gh.ticket(7, eltern=10, bilanz="alte Fassung" if fall == "fehlt_hier" else None)
    if fall == "fehlt_hier":
        # Der juengste Stand zaehlt, auch wenn ein aelterer eine Bilanz traegt.
        t["comments"].append({"body": "## Stand 2027-01-01 (ticket-7) — fertig gemeldet\n"
                                      "Quelle: FERTIG-Meldung (nachzug)\nBilanz: fehlt hier, 70000 Zeichen",
                              "url": "u", "createdAt": "2027-01-01T11:00:00Z"})
    assert eintragen(7) == 1
    assert gh.schreibaufrufe == [] and "Nichts geschrieben" in capsys.readouterr().err


def test_ab2_zwei_schreiber_beide_zeilen_bleiben(gh):
    gh.dazwischen = lambda: eintragen(6)
    assert eintragen(5) == 0
    assert gh.seite().zeile(5) and gh.seite().zeile(6)
    assert "| 2 | 0 |" in gh.dateien["README.md"]


def test_ab2_grosse_datei_ohne_inhalt_bricht_ab(gh, monkeypatch, capsys):
    assert eintragen(5) == 0
    gh.schreibaufrufe.clear()
    gh.ohne_inhalt.add("10.md")
    vorher = gh.dateien["10.md"]
    assert eintragen(6) == 1
    assert ab.main(["text", "10", "--text", "neu"]) == 1
    assert abnehmen(5) == 1
    assert gh.schreibaufrufe == [] and gh.dateien["10.md"] == vorher
    gh.ohne_inhalt.clear()
    gh.tickets[5].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z")   # passt zu "neu"
    assert ab.main(["pruefen", "10"]) == 0
    monkeypatch.setattr(ab, "GROESSE_LUECKE", len(vorher.encode("utf-8")))
    assert ab.main(["pruefen", "10"]) == 1
    assert "Seite zu groß" in capsys.readouterr().out


def test_ab2_abnehmen_nur_mit_wort_und_von_neu(gh):
    assert eintragen(5) == 0
    assert eintragen(6, "--zustand", "offen") == 0
    gh.schreibaufrufe.clear()
    assert abnehmen(5, wort="  ") == 2
    with pytest.raises(SystemExit) as ohne:
        ab.main(["abnehmen", "5"])
    assert ohne.value.code == 2
    assert abnehmen(6) == 1
    assert abnehmen(5, 99) == 1
    assert gh.schreibaufrufe == [] and gh.seite().zeile(5).zustand == "neu"
    assert abnehmen(5, wort="passt <so>\nwirklich") == 0
    seite = gh.seite()
    assert seite.zeile(5).zustand == "abgenommen" and seite.bilanzen[5].text == BILANZ
    assert "passt &lt;so> wirklich" in seite.bilanzen[5].wort
    text = gh.dateien["10.md"]
    assert text.index("passt &lt;so>") < text.index("> FERTIG: Erfundene Lampe")
    # Wiederholung desselben Worts: nichts doppelt, Seite unveraendert.
    assert abnehmen(5, wort="passt <so>\nwirklich") == 0 and gh.dateien["10.md"] == text
    assert abnehmen(5, wort="anderes Wort") == 1


def test_ab2_erneut_eintragen_ersetzt_die_zeile(gh):
    assert eintragen(5) == 0 and abnehmen(5) == 0
    gh.stand(gh.tickets[5], "FERTIG: zweite Fassung", kennung=2)
    assert eintragen(5, bereich="Licht") == 0
    seite = gh.seite()
    assert [(z.nr, z.zustand) for b in seite.bereiche for z in b.zeilen] == [(5, "neu")]
    assert seite.bilanzen[5].text == "FERTIG: zweite Fassung" and seite.bilanzen[5].wort == ""
    assert "passt so" not in gh.dateien["10.md"] and gh.dateien["10.md"].count("### Bilanz #5") == 1


def test_ab2_sonderzeichen_und_sprungmarken(gh):
    assert ab.main(["text", "10", "--bereich", "Ton & Bild (neu)", "--text", "| kein Tisch\n## kein Kopf"]) == 0
    assert eintragen(5, bereich="Ton & Bild (neu)", satz="a | b\nc \\| d <!-- x",
                     ziel="teils · Rest | später") == 0
    assert eintragen(6, bereich="Ton Bild neu") == 0
    text = gh.dateien["10.md"]
    zeile = next(z for z in text.split("\n") if z.startswith("| neu | [#5]"))
    assert len(re.findall(r"(?<!\\)(?:\\\\)*\|", zeile)) == 6 and zeile.count(" | ") == 4
    assert "<!-- x" not in zeile
    ueberschriften = [ab.anker(z.lstrip("#").strip().replace("[", "").replace("]", "").split("(https")[0])
                      for z in text.split("\n") if z.startswith("#")]
    ziele = re.findall(r"\]\(#([^)]*)\)", text)
    assert ziele and all(z in ueberschriften for z in ziele)
    assert gh.seite().bilanzen[5].text == BILANZ


def test_ab2_rundlauf_mit_jahreswechsel_und_sommerzeit(gh):
    zone = ab.berlin()
    zeiten = [datetime(2026, 12, 31, 23, 59, tzinfo=zone), datetime(2027, 1, 1, 0, 1, tzinfo=zone),
              datetime(2027, 10, 31, 2, 30, tzinfo=zone), datetime(2027, 10, 31, 2, 10, fold=1, tzinfo=zone)]
    seite = ab.Seite(10, "Erfunden")
    seite.bereich("A").zeilen = [ab.Zeile(i, "offen", "s", "—", z) for i, z in enumerate(zeiten, 1)]
    text = ab.ausgeben(seite)
    zurueck = ab.einlesen(text)
    assert ab.ausgeben(zurueck) == text
    gelesen = {z.nr: z.zeit for z in zurueck.bereiche[0].zeilen}
    assert [gelesen[i].isoformat() for i in (1, 2, 3, 4)] == [z.isoformat() for z in zeiten]
    # Juengstes oben, auch ueber Jahreswechsel und die doppelte Stunde.
    assert [z.nr for z in zurueck.bereiche[0].zeilen] == [4, 3, 2, 1]
    assert "31.12. 23:59" in text
    with pytest.raises(ab.Fehler):
        ab.einlesen(text + "Handnotiz\n")


@pytest.mark.parametrize("von", ["neu", "abgenommen"])
def test_ab2_zurueckstellen_auf_offen(gh, von):
    assert eintragen(5) == 0
    if von == "abgenommen":
        assert abnehmen(5) == 0
    if von == "abgenommen":                                       # AB-P2: geschlossen bleibt die Abnahme stehen
        gh.tickets[5]["state"] = "CLOSED"
        vorher = gh.dateien["10.md"]
        assert ab.main(["eintragen", "5", "--seite", "10", "--zustand", "offen"]) == 1
        assert gh.dateien["10.md"] == vorher
        gh.tickets[5]["state"] = "OPEN"
    assert ab.main(["eintragen", "5", "--seite", "10", "--zustand", "offen"]) == 0
    seite = gh.seite()
    assert seite.zeile(5).zustand == "offen" and seite.zeile(5).satz == "Neu gebaut" and not seite.bilanzen
    assert "#bilanz-5" not in gh.dateien["10.md"]
    assert eintragen(5) == 0 and gh.seite().zeile(5).zustand == "neu"


def tafel_zu(gh, nr, text="Halte-Tafel abschluss=aus (erfunden)", **mehr):
    return gh.ticket(nr, state="CLOSED", kommentare=[{"body": text, "createdAt": "2027-01-01T12:00:00Z", "url": "u"}],
                     **mehr)


def test_ab2_pruefen_findet_luecken_und_schreibt_nicht(gh, capsys):
    assert eintragen(5) == 0 and eintragen(6) == 0
    tafel_zu(gh, 7, eltern=10)
    tafel_zu(gh, 8, text="ja, zu", eltern=10)          # Hans' Wort: keine Luecke
    gh.stand(gh.tickets[6], "FERTIG: neuere Bilanz", kennung=2)
    # #6 ist zu (passt zu "neu"), #5 bleibt offen und steht trotzdem als "neu".
    gh.tickets[6].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z")
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    assert ab.main(["pruefen", "10"]) == 1
    aus = capsys.readouterr().out
    assert "Fehlender Eintrag: #7" in aus and "#8" not in aus
    assert "Falscher Zustand: #5" in aus and "Abweichende Bilanz: #6" in aus
    assert "Lücken: 3." in aus and gh.schreibaufrufe == []
    assert ab.fertig_eintrag(6)["herkunft_aktuell"] is False
    assert ab.fertig_eintrag(5)["herkunft_aktuell"] is True and ab.fertig_eintrag(7) is None


def test_ab2_pruefen_sieht_schliessen_trotz_folgekommentar(gh, capsys):
    """GitHub-Zeiten haben Sekunden: Schliess-Kommentar und Folge-Kommentar tragen dieselbe wie `closedAt`."""
    assert eintragen(5) == 0
    def kommentar(body, wann):
        return {"body": body, "createdAt": wann, "url": "u"}
    tafel_zu(gh, 7, eltern=10)
    gh.tickets[7]["comments"].append(kommentar("Nachzug (erfunden)", "2027-01-01T12:00:00Z"))
    tafel_zu(gh, 8, eltern=10)                                   # frueher Tafel-Beleg, dann mit Hans' Wort zu
    gh.tickets[8]["comments"][0]["createdAt"] = "2027-01-01T09:00:00Z"
    gh.tickets[8]["comments"] += [kommentar("wieder offen (erfunden)", "2027-01-01T10:00:00Z"),
                                  kommentar("ja, zu", "2027-01-01T12:00:00Z")]
    capsys.readouterr()
    assert ab.main(["pruefen", "10"]) == 1
    aus = capsys.readouterr().out
    assert "Fehlender Eintrag: #7" in aus and "#8" not in aus


def test_ab2_pruefen_kennt_initiativ_seiten(gh, capsys):
    gh.ticket(20, "Erfundener Planer")
    gh.kinder[20] = [10]
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    tafel_zu(gh, 7, eltern=10, bilanz="FERTIG: Tisch")
    assert eintragen(7) == 0
    gh.schreibaufrufe.clear()
    assert ab.main(["pruefen", "20"]) == 0
    tafel_zu(gh, 8, eltern=10)
    capsys.readouterr()
    assert ab.main(["pruefen", "20"]) == 1
    assert "#8" in capsys.readouterr().out
    gh.ohne_inhalt.add("10.md")
    assert ab.main(["pruefen", "20"]) == 2
    assert gh.schreibaufrufe == []


@pytest.mark.parametrize("fall", ["leer", "kopf", "herkunft"])
@pytest.mark.parametrize("wo", ["eigene", "initiative"])
def test_ab2_beschaedigte_seite_ist_lesefehler(gh, fall, wo, capsys):
    gh.ticket(20, "Erfundener Planer")
    gh.kinder[20] = [10]
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    assert eintragen(5) == 0
    text = gh.dateien["10.md"]
    kaputt = {"leer": "", "kopf": "unlesbar\n", "herkunft": text.replace("Herkunft: [", "Herkunft: kaputt [")}[fall]
    assert kaputt != text
    gh.schreiben("10.md", kaputt)
    gh.schreibaufrufe.clear()
    with pytest.raises(ab.Fehler):
        ab.einlesen(kaputt)
    capsys.readouterr()
    assert ab.main(["pruefen", "10" if wo == "eigene" else "20"]) == 2
    assert "LESEFEHLER" in capsys.readouterr().err and gh.schreibaufrufe == []


def test_ab2_pruefen_prueft_zeilen_der_initiativ_seiten(gh, capsys):
    gh.ticket(20, "Erfundener Planer")
    gh.kinder[20] = [10]
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    assert eintragen(5) == 0 and eintragen(6) == 0
    gh.tickets[6].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z")   # passt zu "neu"
    gh.stand(gh.tickets[6], "FERTIG: neuere Bilanz", kennung=2)
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    # #5 ist offen und steht auf der Initiativ-Seite als "neu"; #6 traegt dort die alte Bilanz.
    assert ab.main(["pruefen", "20"]) == 1
    aus = capsys.readouterr().out
    assert "Falscher Zustand: #5 (10.md)" in aus and "Abweichende Bilanz: #6 (10.md)" in aus
    assert "Lücken: 2." in aus and gh.schreibaufrufe == []


def test_ab2_ohne_zeitzonen_datenbank_import_geht_befehl_meldet(gh, monkeypatch, capsys):
    def fehlt(name):
        raise zoneinfo.ZoneInfoNotFoundError(name)

    # Eigene Modul-Kopie statt reload (H4): andere Tests halten die Klassen von `ab`.
    monkeypatch.setattr(zoneinfo, "ZoneInfo", fehlt)
    spec = importlib.util.spec_from_file_location("abnahme_seite_ohne_zone", ab.__file__)
    frisch = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, frisch)
    spec.loader.exec_module(frisch)
    monkeypatch.setattr(frisch, "gh_prozess", gh)
    assert frisch.main(["text", "10", "--text", "neu"]) == 1
    assert "pip install tzdata" in capsys.readouterr().err and gh.schreibaufrufe == []


def test_ab2_erneut_eintragen_loescht_keine_abnahme(gh, capsys):
    assert eintragen(5) == 0 and abnehmen(5) == 0
    vorher = gh.dateien["10.md"]
    capsys.readouterr()
    assert eintragen(5, bereich="Licht", satz="Anders gesagt") == 0
    assert gh.dateien["10.md"] == vorher and gh.seite().zeile(5).zustand == "abgenommen"
    assert "bleiben unverändert" in capsys.readouterr().out
    gh.stand(gh.tickets[5], "FERTIG: zweite Fassung", kennung=2)
    assert eintragen(5) == 0 and gh.seite().zeile(5).zustand == "neu"
    assert "alte Abnahme gilt nicht mehr" in capsys.readouterr().out


def test_ab2_abnahme_gilt_nur_der_gelesenen_bilanz(gh, capsys):
    assert eintragen(5) == 0

    def neue_bilanz():
        gh.stand(gh.tickets[5], "FERTIG: ungesehene Fassung", kennung=2)
        assert eintragen(5) == 0

    gh.dazwischen = neue_bilanz
    assert abnehmen(5) == 1
    assert "neue Bilanz, Hans hat sie noch nicht gesehen" in capsys.readouterr().err
    seite = gh.seite()
    assert seite.zeile(5).zustand == "neu" and seite.bilanzen[5].wort == ""
    assert seite.bilanzen[5].text == "FERTIG: ungesehene Fassung"


def test_ab2_zu_grosse_seite_wird_nicht_geschrieben(gh, capsys):
    assert eintragen(5) == 0
    vorher = gh.dateien["10.md"]
    gh.stand(gh.tickets[6], "x" * 1_100_000, kennung=2)
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    assert eintragen(6) == 1
    assert "AB-P1" in capsys.readouterr().err
    assert gh.schreibaufrufe == [] and gh.dateien["10.md"] == vorher


def test_ab2_pruefen_nennt_eintrag_auf_anderer_seite(gh, capsys):
    gh.ticket(20, "Erfundener Planer")
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    t = gh.ticket(7, state="CLOSED", eltern=10, bilanz="FERTIG: Tisch")
    t["comments"].append({"body": "Halte-Tafel abschluss=aus (erfunden)",
                          "createdAt": "2027-01-01T12:00:00Z", "url": "u"})
    assert eintragen(7, seite=20) == 0
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    assert ab.main(["pruefen", "10"]) == 0
    assert "Fehlender Eintrag" not in capsys.readouterr().out
    tafel_zu(gh, 8, eltern=10)
    assert ab.main(["pruefen", "10"]) == 1
    aus = capsys.readouterr().out
    assert "Fehlender Eintrag: #8" in aus and "#7" not in aus and gh.schreibaufrufe == []


def test_ab2_jeder_aufruf_nennt_das_ticket_repo(gh):
    gh.aufrufe.clear()
    assert eintragen(5) == 0 and abnehmen(5) == 0
    assert ab.main(["pruefen", "10"]) in (0, 1)
    assert {a[0] for a in gh.aufrufe} == {"issue", "api"}
    assert all(nennt_repo(a) for a in gh.aufrufe)


@pytest.mark.parametrize("fall", ["satz_darunter", "satz_in_zeile", "ohne_marke"])
def test_ab2_uebersicht_verwirft_keine_ergaenzung(gh, fall, capsys):
    text = gh.dateien["README.md"]
    geaendert = {"satz_darunter": text + "Notiz von Hand\n",
                 "satz_in_zeile": text.replace(" <!-- ks-seite", " siehe unten <!-- ks-seite"),
                 "ohne_marke": "# Abnahme-Seiten\n\nNotiz von Hand\n"}[fall]
    assert geaendert != text
    gh.schreiben("README.md", geaendert)
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    assert eintragen(5) == 1
    assert gh.dateien["README.md"] == geaendert and "README.md" not in gh.schreibaufrufe
    assert "Übersicht" in capsys.readouterr().err


@pytest.mark.parametrize("fall", ["ohne_409", "mit_409_veraltet", "mit_409_frisch"])
def test_ab2_eintragen_ersetzt_nie_eine_neuere_bilanz(gh, fall, capsys):
    kommentare = gh.tickets[5]["comments"]

    def anderer_schreiber():
        gh.stand(gh.tickets[5], "FERTIG: neuere Fassung", kennung=2)
        assert eintragen(5) == 0 and abnehmen(5) == 0
        if fall != "mit_409_frisch":
            kommentare.pop()   # unser naechstes Lesen sieht nur den aelteren Stand

    if fall == "ohne_409":
        anderer_schreiber()
        gh.schreibaufrufe.clear()
    else:
        assert eintragen(5) == 0
        gh.dazwischen = anderer_schreiber
    capsys.readouterr()
    assert eintragen(5, satz="Nachzügler") == (0 if fall == "mit_409_frisch" else 1)
    seite = gh.seite()
    assert seite.zeile(5).zustand == "abgenommen" and seite.bilanzen[5].text == "FERTIG: neuere Fassung"
    assert "passt so" in seite.bilanzen[5].wort
    if fall != "mit_409_frisch":
        assert "neueren Kommentar" in capsys.readouterr().err
    if fall == "ohne_409":
        assert gh.schreibaufrufe == []


def test_ab2_aussehen_wie_im_freigegebenen_muster(gh):
    """Auszuege des freigegebenen Musters mit erfundenen Inhalten: Titel in der Zeile, Abstand, Bilanz-Kopf."""
    titel = "Plan: Lampen [A|B] der Wahl (A\u2013D)"
    gh.ticket(8, titel, eltern=10, bilanz="FERTIG: Plan steht")
    gh.tickets[8]["comments"][-1]["createdAt"] = "2026-12-31T16:19:00Z"      # 17:19 in Berlin
    gh.ticket(9, "Regal bauen", eltern=10)
    assert eintragen(8, bereich="Grundbau der Wahl") == 0
    assert ab.main(["eintragen", "9", "--seite", "10", "--zustand", "offen", "--bereich", "Rest",
                    "--satz", "in Arbeit"]) == 0
    text = gh.dateien["10.md"]
    url = "https://github.com/%s/issues/8" % ab.REPO
    sauber = "Plan: Lampen (A/B) der Wahl (A\u2013D)"
    assert "| neu | [#8](%s) %s **[Bilanz \u2193](#bilanz-8)** | Neu gebaut | ja | " % (url, sauber) in text
    assert "/issues/9) Regal bauen | in Arbeit | \u2013 | " in text
    assert "\n\n&nbsp;\n\n## Rest\n" in text and "\n\n&nbsp;\n\n## Bilanzen\n" in text
    assert text.count("&nbsp;") == 2
    zurueck = "[\u2191 zur\u00fcck zur Tabelle](#grundbau-der-wahl)"
    assert ("\n**[#8](%s) %s**\n\nBilanz aus dem Ticket, 31.12.2026, 17:19 Uhr \u00b7 %s \u00b7 "
            % (url, sauber, zurueck)) in text
    kopfzeile = next(z for z in text.split("\n") if z.startswith("Bilanz aus dem Ticket"))
    assert "(https://example.test/8#issuecomment-1)" in kopfzeile       # Herkunft in derselben Zeile
    assert "> FERTIG: Plan steht  \n\n%s\n" % zurueck in text
    assert ab.ausgeben(ab.einlesen(text)) == text
    # Ein umbenanntes Ticket ist keine Luecke.
    gh.tickets[8].update(title="Anders benannt", state="CLOSED", closedAt="2027-01-02T00:00:00Z")
    assert ab.main(["pruefen", "10"]) == 0


def test_ab2_fremde_unlesbare_seite_sperrt_nicht(gh, capsys):
    gh.ticket(20, "Erfundener Planer")
    assert eintragen(5) == 0
    gh.schreiben("20.md", "von Hand zerschrieben\n")
    capsys.readouterr()

    assert ab.fertig_eintrag(5)["seite"] == 10
    assert abnehmen(5) == 0 and gh.seite().zeile(5).zustand == "abgenommen"
    assert "20.md" in capsys.readouterr().err                      # gewarnt, nicht gesperrt

    # Auf keiner lesbaren Seite: es bleibt beim Fehler, er nennt die Datei.
    with pytest.raises(ab.Fehler, match=r"20\.md"):
        ab.fertig_eintrag(6)
    assert abnehmen(6) == 1
    assert "20.md" in capsys.readouterr().err
    # Auf einer lesbaren Seite nur mit alter Bilanz: die unlesbare koennte die gueltige tragen.
    gh.stand(gh.tickets[5], "FERTIG: neuere Fassung", kennung=2)
    with pytest.raises(ab.Fehler, match=r"20\.md"):
        ab.fertig_eintrag(5)


def test_ab2_wortgleiche_bilanz_behaelt_abnahme(gh, capsys):
    assert eintragen(5) == 0 and abnehmen(5) == 0
    vorher = gh.seite()
    alt, zeile = vorher.bilanzen[5], vorher.zeile(5)
    gh.stand(gh.tickets[5], alt.text, kennung=2)
    capsys.readouterr()
    assert eintragen(5) == 0
    aus = capsys.readouterr().out
    neu = gh.seite()
    assert neu.zeile(5) == zeile and neu.bilanzen[5].wort == alt.wort
    assert neu.bilanzen[5].url != alt.url and "Neuere Bilanz" not in aus
    assert ab.fertig_eintrag(5)["herkunft_aktuell"]
    gh.stand(gh.tickets[5], alt.text + " anders", kennung=3)
    assert eintragen(5) == 0
    assert gh.seite().zeile(5).zustand == "neu" and gh.seite().bilanzen[5].wort == ""
    assert "Neuere Bilanz" in capsys.readouterr().out


def test_abp2_abgenommen_wird_nie_still_entfernt(gh, capsys):
    assert eintragen(5) == 0 and abnehmen(5) == 0
    gh.ticket(20, "Erfundener Planer")
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    gh.tickets[5].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z")
    vorher = dict(gh.dateien)
    gh.schreibaufrufe.clear()
    for mehr in (["--seite", "10", "--zustand", "offen"], ["--seite", "10", "--zustand", "geparkt"],
                 ["--seite", "20", "--zustand", "offen", "--umziehen"]):
        capsys.readouterr()
        assert ab.main(["eintragen", "5", *mehr]) == 1, mehr
        err = capsys.readouterr().err
        assert "passt so" in err and "Nächster Schritt" in err and "eintragen 5" in err
    assert gh.schreibaufrufe == [] and gh.dateien == vorher


@pytest.mark.parametrize("fall", ["offen", "geparkt", "umzug"])
def test_abp2_wieder_geoeffnet_nimmt_abnahme_laut_zurueck(gh, capsys, fall):
    # Fehler: ein wieder geoeffnetes Ticket bleibt fuer immer "abgenommen" oder verliert Hans' Satz ohne Meldung.
    assert eintragen(5) == 0 and abnehmen(5) == 0              # Ticket 5 ist auf GitHub offen
    wort = gh.seite().bilanzen[5].wort
    ziel, zustand, mehr = 10, "geparkt" if fall == "geparkt" else "offen", []
    if fall == "umzug":
        gh.ticket(20, "Erfundener Planer")
        assert ab.main(["text", "20", "--text", "Kopf"]) == 0
        ziel, mehr = 20, ["--umziehen"]
    gh.nachrichten.clear()
    capsys.readouterr()
    assert ab.main(["eintragen", "5", "--seite", str(ziel), "--zustand", zustand, *mehr]) == 0
    aus = capsys.readouterr().out
    assert "Abnahme von #5 (10.md) entfällt" in aus and wort in aus and "Neuere Bilanz" not in aus
    assert any(wort in n for n in gh.nachrichten)
    assert gh.seite(ziel).zeile(5).zustand == zustand and 5 not in gh.seite(ziel).bilanzen
    assert "passt so" not in gh.dateien["10.md"]
    assert ab.main(["pruefen", str(ziel)]) == 0


def test_abp2_entfallene_abnahme_wird_vor_der_uebersicht_gemeldet(gh, capsys):
    # Fehler: nach einem spaeteren Schreibfehler verschwindet die Abnahme ohne Meldung.
    gh.ticket(20, "Erfundener Planer")
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    for nr, ziel, mehr in ((5, 10, []), (6, 20, ["--umziehen"])):
        assert eintragen(nr) == 0 and abnehmen(nr, wort="Wort %d" % nr) == 0
        wort = gh.seite().bilanzen[nr].wort
        gh.stand(gh.tickets[nr], "FERTIG: zweite Fassung", kennung=2)
        gh.nach_schreiben["%d.md" % ziel] = lambda: gh.ohne_inhalt.add("README.md")   # die Uebersicht scheitert
        gh.nachrichten.clear()
        capsys.readouterr()
        assert eintragen(nr, *mehr, seite=ziel) == 1
        aus = capsys.readouterr().out
        assert "Abnahme von #%d (10.md) entfällt" % nr in aus and wort in aus
        assert gh.seite(ziel).zeile(nr).zustand == "neu"
        gh.ohne_inhalt.clear()
        assert eintragen(nr, *mehr, seite=ziel) == 0
        if mehr:   # beim Umzug nimmt erst die alte Seite die Abnahme weg: ihre Commit-Nachricht traegt den Satz
            assert gh.seite().zeile(nr) is None
        assert any(wort in n for n in gh.nachrichten)


@pytest.mark.parametrize("fall", ["andere_bilanz", "anderes_wort", "auf_der_zielseite"])
def test_abp2_zweite_abnahme_wird_beim_zusammenfuehren_gemeldet(gh, capsys, fall):
    # Fehler: beim Zusammenfuehren verschwindet die zweite, abweichende Abnahme still.
    gh.ticket(20, "Erfundener Planer")
    assert ab.main(["text", "20", "--text", "Kopf"]) == 0
    assert eintragen(5) == 0 and abnehmen(5, wort="Wort alt") == 0
    alt = gh.seite().bilanzen[5].wort
    gh.ohne_inhalt.add("10.md")                  # waehrend 10.md unlesbar ist, entsteht die zweite Abnahme
    if fall != "anderes_wort":
        gh.stand(gh.tickets[5], "FERTIG: zweite Fassung", kennung=2)
    assert eintragen(5, seite=20) == 0 and abnehmen(5, wort="Wort neu") == 0
    gh.ohne_inhalt.clear()
    neu = gh.seite(20).bilanzen[5].wort
    # Ziel 10: die abweichende, aeltere Abnahme liegt auf der Zielseite selbst.
    ziel = 10 if fall == "auf_der_zielseite" else 20
    gh.nachrichten.clear()
    capsys.readouterr()
    assert eintragen(5, "--umziehen", seite=ziel) == 0
    aus = capsys.readouterr().out
    assert "Abnahme von #5 (10.md) entfällt" in aus and alt in aus and neu not in aus
    assert any(alt in n for n in gh.nachrichten)
    assert gh.seite(ziel).bilanzen[5].wort == neu
    assert gh.seite(30 - ziel).zeile(5) is None


def test_abp2_ticket_steht_nur_auf_einer_seite(gh, capsys):
    gh.ticket(20, "Erfundener Planer")
    gh.ticket(30, "Erfundene Kaputte")
    for n in ("20", "30"):
        assert ab.main(["text", n, "--text", "Kopf"]) == 0
    assert eintragen(5) == 0 and abnehmen(5) == 0
    wort = gh.seite().bilanzen[5].wort
    gh.schreiben("30.md", "von Hand zerschrieben\n")             # fremde unlesbare Seite: nur Meldung
    gh.schreibaufrufe.clear()
    capsys.readouterr()
    assert eintragen(5, seite=20) == 1
    assert "10.md" in capsys.readouterr().err and gh.schreibaufrufe == []
    # Abbruch zwischen den beiden Seiten: doppelt, nie verloren.
    gh.nach_schreiben["20.md"] = lambda: gh.ohne_inhalt.add("10.md")
    assert eintragen(5, "--umziehen", seite=20) == 1
    assert "30.md" in capsys.readouterr().err
    gh.ohne_inhalt.clear()
    assert gh.seite(10).zeile(5) and gh.seite(20).zeile(5).zustand == "abgenommen"
    assert gh.seite(20).bilanzen[5].wort == wort
    # Doppelt: abnehmen bricht ab und nennt beide Seiten.
    gh.schreibaufrufe.clear()
    assert abnehmen(5) == 1
    err = capsys.readouterr().err
    assert "10.md" in err and "20.md" in err and gh.schreibaufrufe == []
    assert eintragen(5, "--umziehen", seite=20) == 0
    assert gh.seite(10).zeile(5) is None and 5 not in gh.seite(10).bilanzen
    assert gh.seite(20).zeile(5).zustand == "abgenommen" and gh.seite(20).bilanzen[5].wort == wort
    # Geaenderte Bilanz: die Abnahme zieht nicht mit; das Ziel wird vor der alten Seite geschrieben.
    gh.stand(gh.tickets[5], "FERTIG: zweite Fassung", kennung=2)
    gh.schreibaufrufe.clear()
    assert eintragen(5, "--umziehen", seite=10) == 0
    assert gh.schreibaufrufe.index("10.md") < gh.schreibaufrufe.index("20.md")
    assert gh.seite(20).zeile(5) is None
    assert gh.seite(10).zeile(5).zustand == "neu" and gh.seite(10).bilanzen[5].wort == ""
    # Zurueckstellen zieht Bereich und Satz mit; je fremder Seite nur eine Lesung.
    gh.aufrufe.clear()
    assert ab.main(["eintragen", "5", "--seite", "20", "--zustand", "offen", "--umziehen"]) == 0
    assert gh.seite(20).zeile(5).satz == "Neu gebaut" and gh.seite(10).zeile(5) is None
    assert sum(a[1].endswith("/30.md?ref=abnahme") for a in gh.aufrufe) == 1


def test_abp2_verworfenes_ticket_laesst_sich_austragen(gh, capsys):
    gh.ticket(7, eltern=10)
    assert ab.main(["eintragen", "7", "--seite", "10", "--zustand", "offen", "--bereich", "Rest",
                    "--satz", "in Arbeit"]) == 0
    assert eintragen(5) == 0

    def entfernen(nr, grund="verworfen, doppelt angelegt"):
        return ab.main(["entfernen", str(nr), "--seite", "10", "--grund", grund])

    gh.schreibaufrufe.clear()
    assert entfernen(7) == 1                                       # noch offen
    gh.tickets[5].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z", comments=[])
    assert entfernen(5) == 1                                       # "neu", auch ohne Abschluss-Stand
    gh.stand(gh.tickets[5], BILANZ)
    assert abnehmen(5) == 0
    gh.tickets[5]["comments"].clear()
    gh.schreibaufrufe.clear()
    assert entfernen(5) == 1                                       # "abgenommen"
    gh.tickets[7].update(state="CLOSED", closedAt="2027-01-02T00:00:00Z")
    gh.stand(gh.tickets[7], "FERTIG: doch fertig")
    assert entfernen(7) == 1                                       # traegt einen Abschluss-Stand
    gh.tickets[7]["comments"].clear()
    assert entfernen(7, "  ") == 2
    assert gh.schreibaufrufe == []
    capsys.readouterr()
    assert ab.main(["pruefen", "10"]) == 1
    assert "entfernen 7 --seite 10 --grund" in capsys.readouterr().out
    gh.nachrichten.clear()
    assert entfernen(7) == 0
    assert gh.seite().zeile(7) is None and gh.seite().zeile(5).zustand == "abgenommen"
    assert "verworfen, doppelt angelegt" in gh.nachrichten[0]
