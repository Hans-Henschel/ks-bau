"""Neun Abnahme-Beispiele W-HT-3 (Protokoll-Zeile, Abhak-Ansicht, Messung); vor dem Bau bewusst rot.

Betroffen: nur diese neue Datei; Produkt-Abhaengigkeit: scripts/halte_tafel.py (Befehle
protokoll, handgriff, offen, abhaken, messen noch nicht vorhanden). Weitere geaenderte
Abhaengigkeiten: leer.
V1-Abweichung (eine Zeile): Alle Beispiele nutzen den echten CLI-Prozess, weil die
Befehle als Unterprozess-Schnittstelle abgenommen werden (wie W-HT-2).
V5: Kein Lastlauf vor dem Bau: die fehlenden Befehle machen sie stets rot.

VERTRAG der CLI (vom Test-Schreiber festgelegt; der Bauer baut danach). Exit 0 = geschrieben/gelesen,
Exit 2 = Formfehler OHNE jedes Schreiben (Meldung auf stdout oder stderr nennt das Feld mit seinem
Namen aus dem Plan: Frage, Wahl, Grund, Rückholweg, Gegencheck, Verworfen).
  protokoll --ticket <nr> --schluessel <schluessel> --stellung <semi|aus> --frage T --wahl T
            --grund T --rueckholweg T --gegencheck T [--verworfen T]
      Kommentar am Ticket in der Form des Plans (Kopfzeile
      `## Halt-Protokoll <JJJJ-MM-TT> (ticket-<nr>) — <schluessel> · <stellung>`, je Feld eine Zeile
      `Frage: …` usw., letzte Zeile `Zustand: offen`); setzt die Marke `halte-offen`.
      `--verworfen` ist Pflicht nur beim Schluessel `mehrdeutig`.
  handgriff --ticket <nr> --handgriff T --vorbereitet T --warum T
      Kommentar `## Handgriff-Vorbereitung <JJJJ-MM-TT> (ticket-<nr>)` mit den Zeilen
      `Handgriff:` · `Vorbereitet:` · `Warum nur Hans:`; setzt die Marke `halte-offen`.
  abhaken --ticket <nr> --zeile <kommentar-nr> --wortlaut T [--zurueckgeholt]
      Kommentar `## Halt-Abhaken <JJJJ-MM-TT> (ticket-<nr>) — Zeile <nr> · abgehakt|zurückgeholt`
      mit `Wortlaut: „…“`; nimmt die Marke weg, wenn keine offene Zeile mehr am Ticket bleibt.
  offen
      Markdown-Liste auf stdout: JEDER Eintrag ist genau eine Zeile, beginnt mit `- ` und enthaelt genau
      einen Link `https://github.com/<owner>/<repo>/issues/<nr>#issuecomment-<kommentar-nr>`. Andere
      Zeilen (Kopf, Summe) beginnen nicht mit `- `. Ein Handgriff-Eintrag traegt den Befehl
      (`Vorbereitet`) und nicht die Worte Frage/Wahl. Quelle: die GraphQL-Ticketliste mit Marke
      `halte-offen` (offene UND geschlossene Tickets) und die Kommentare dieser Tickets.
  messen --seit <JJJJ-MM-TT>
      Je `Stopp (N)`-Kommentar (Zeitstempel >= seit) an irgendeinem Ticket des Repos (Tickets
      kommen aus der GraphQL-Ticketliste `gh api graphql`, offen und geschlossen) genau eine Zeile
        `Halt #<ticket> <JJJJ-MM-TT> Stopp (<N>) … <urteil>`
      deren letztes Stueck eines von `zulässig` | `nicht erfüllt` | `Stellung unbekannt` ist.
      Stellung nach Plan: Ticket-Abweichung (nicht juenger als der Halt) vor Tafel-Journal (nicht
      juenger als der Halt) vor Startwert `an`; `an` = zulässig, `semi`/`aus` = nicht erfüllt;
      nicht lesbares Journal = Stellung unbekannt (nie aus dem heutigen Stand geschlossen).

Fake-`gh` (Vertrag, kein Unterbefehl-Zwang ausser den hier genannten): Zustand liegt in einer
JSON-Datei (Tickets: state, labels, unlesbar, comments mit id/created_at/body). Bedient werden
`issue view <nr> --json …` (body, comments mit createdAt/url, labels, state), `issue comment <nr>
--body-file -`, `issue edit <nr> --add-label/--remove-label`, `api graphql --paginate --slurp`
(Ticketliste in Seiten zu 100, optional `labels:["L"]` in der Abfrage) und `api …issues/<nr>/comments`
(Liste mit id, created_at, body, html_url). Ein Ticket mit `unlesbar` antwortet auf view/api mit Exit 1.
Nicht bedient (Exit 2): alles andere, insbesondere `--jq`-Filter.
"""

# K1 (#1981): frueher test_beispiel_7_mehrdeutig_ohne_verworfen_exit_2_nichts_geschrieben — ersetzt durch test_beispiel_7_mehrdeutig_ist_fest_an_exit_2_nichts_geschrieben.
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


WURZEL = Path(__file__).resolve().parents[1]
# Wert: 120 s; Quelle: tests/test_halte_tafel_w_ht_2_beispiele.py (gleicher Fake-CLI-Aufruf).
# Folge: Ein haengender direkter Testprozess wird als Timeout rot (testbau H6).
ZEITGRENZE_S = 120
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Auftrag schreibt die echte CLI-Prozessgrenze vor.",
    zustaendig="Ticket #1867 / W-HT-3",
)

FAKE_GH = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + r'''
import json
import os
from pathlib import Path
import re
from _spur_datei import zeile_anhaengen

args = sys.argv[1:]
pfad = Path(os.environ["KS_HT_TEST_DATEN"])
zeile_anhaengen(os.environ["KS_HT_TEST_LOG"], json.dumps(args))
stand = json.loads(pfad.read_text(encoding="utf-8"))
tickets = stand["tickets"]


def speichern():
    pfad.write_text(json.dumps(stand), encoding="utf-8")


def wert(name):
    return args[args.index(name) + 1] if name in args else None


def link(nr, kid):
    return "https://github.com/test/repo/issues/%s#issuecomment-%s" % (nr, kid)


def lesbar(nr):
    t = tickets.get(nr)
    if t is None or t.get("unlesbar"):
        print("Ticket " + str(nr) + " nicht erreichbar", file=sys.stderr)
        sys.exit(1)
    return t


# #5423: derselbe Datenbestand fuer REST-Kopf und einzelne Kommentarseiten.
if (args[:2] == ["issue", "view"] or
        (args[0] == "api" and args[1].startswith("repos/"))):
    nr = args[1].split("/issues/")[1].split("/")[0] if args[0] == "api" else args[2]
    t = lesbar(nr)
    daten = {
        "number": int(nr), "state": t["state"].upper(), "url": "https://github.com/test/repo/issues/" + nr,
        "body": "", "labels": [{"name": x} for x in t["labels"]],
        "comments": [{"id": str(k["id"]), "createdAt": k["created_at"], "body": k["body"],
                      "url": link(nr, k["id"]), "author": {"login": "x"}} for k in t["comments"]],
    }
    sys.path.insert(0, os.environ["KS_HT_TEST_HELPER"])
    from _gh_kommentar_seiten import rest_antwort
    print(json.dumps(rest_antwort(args, daten) if args[0] == "api" else daten))
    sys.exit(0)
if args[:2] == ["issue", "comment"]:
    nr = args[2]
    t = lesbar(nr)
    stand["next_id"] += 1
    t["comments"].append({"id": stand["next_id"], "created_at": "2026-11-13T12:00:00Z",
                          "body": sys.stdin.buffer.read().decode("utf-8")})
    speichern()
    print(link(nr, stand["next_id"]))
    sys.exit(0)
if args[:2] == ["issue", "edit"]:
    nr = args[2]
    t = lesbar(nr)
    neu = wert("--add-label")
    weg = wert("--remove-label")
    if neu and neu not in t["labels"]:
        t["labels"].append(neu)
    if weg and weg in t["labels"]:
        t["labels"].remove(weg)
    speichern()
    sys.exit(0)
if args[:2] == ["api", "graphql"] and "--jq" not in args and "-q" not in args:
    abfrage = next(a for a in args if a.startswith("query="))
    marke = re.search(r'labels:\["([^"]+)"\]', abfrage)
    treffer = []
    for nr in sorted(tickets, key=int):
        t = tickets[nr]
        if marke and marke.group(1) not in t["labels"]:
            continue
        treffer.append({"number": int(nr), "state": t["state"].upper(), "title": "Ticket " + nr,
                        "url": "https://github.com/test/repo/issues/" + nr})
    teile = [treffer[i:i + 100] for i in range(0, len(treffer), 100)] or [[]]
    print(json.dumps([{"data": {"repository": {"issues": {
        "totalCount": len(treffer), "pageInfo": {"hasNextPage": i + 1 < len(teile), "endCursor": "C"},
        "nodes": teil}}}} for i, teil in enumerate(teile)]))
    sys.exit(0)
if args[:1] == ["api"] and "--jq" not in args and "-q" not in args:
    for teil in args[1:]:
        treffer = re.search(r"issues/(\d+)/comments", teil)
        if treffer:
            nr = treffer.group(1)
            t = lesbar(nr)
            print(json.dumps([{"id": k["id"], "created_at": k["created_at"], "body": k["body"],
                               "html_url": link(nr, k["id"]), "user": {"login": "x"}}
                              for k in t["comments"]]))
            sys.exit(0)
print("Unerwarteter Fake-gh-Aufruf: " + repr(args), file=sys.stderr)
sys.exit(2)
'''

LINK = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/issues/(\d+)#issuecomment-(\d+)")
ALLE_FELDER = {
    "frage": "Soll die Karte jetzt gebaut werden?",
    "wahl": "Ja, zuerst die kleine Welle",
    "grund": "Das Risiko ist klein und rueckholbar",
    "rueckholweg": "Welle zuruecknehmen mit git revert",
    "gegencheck": "entfällt, weil kein Grund",
}


def _t(state="open", labels=(), kommentare=(), unlesbar=False):
    return {"state": state, "labels": list(labels), "unlesbar": unlesbar,
            "comments": [{"id": kid, "created_at": zeit, "body": text}
                         for kid, zeit, text in kommentare]}


def _schreibe(welt, tickets):
    welt["daten"].write_text(json.dumps({"next_id": 7000, "tickets": tickets}), encoding="utf-8")


def _stand(welt):
    return json.loads(welt["daten"].read_text(encoding="utf-8"))


@pytest.fixture
def welt(tmp_path):
    """Eigene gh-Attrappe und Zustand je Beispiel; nie das echte gh benutzen."""
    fake = tmp_path / "fake_gh.py"
    daten = tmp_path / "zustand.json"
    log = tmp_path / "gh.jsonl"
    fake.write_text(FAKE_GH, encoding="utf-8")
    log.write_text("", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        KS_GH_BIN=json.dumps([sys.executable, str(fake)]),
        KS_HALTE_TAFEL_TICKET="9000",
        KS_HT_TEST_HELPER=str(WURZEL / "tests"),  # #5423: gemeinsamer reiner Daten-Helfer.
        KS_HT_TEST_DATEN=str(daten),
        KS_HT_TEST_LOG=str(log),
        GH_HOST="blocked.invalid",
        GH_TOKEN="gesperrt-im-test",
    )
    welt = {"env": env, "daten": daten, "log": log}
    _schreibe(welt, {"9000": _t(), "1844": _t(), "1845": _t()})
    return welt


def _lauf(welt, *args):
    return subprocess.run(
        [sys.executable, "scripts/halte_tafel.py", *args],
        cwd=WURZEL, env=welt["env"], capture_output=True, text=True,
        encoding="utf-8", stdin=subprocess.DEVNULL, timeout=ZEITGRENZE_S,
    )


def _ausgabe(lauf):
    return lauf.stdout + lauf.stderr


def _protokoll(welt, ticket, schluessel="h5", stellung="semi", **aenderung):
    felder = {**ALLE_FELDER, **aenderung}
    args = ["protokoll", "--ticket", ticket, "--schluessel", schluessel, "--stellung", stellung]
    for name, text in felder.items():
        if text is not None:
            args += ["--" + name, text]
    return _lauf(welt, *args)


def _eintraege(lauf):
    """Die Listen-Eintraege von `offen`: [(zeile, ticket, kommentar_nr)]."""
    ergebnis = []
    for zeile in lauf.stdout.splitlines():
        if zeile.startswith("- "):
            links = LINK.findall(zeile)
            assert len(links) == 1, "Eintrag ohne genau einen Link: " + zeile
            ergebnis.append((zeile, links[0][0], links[0][1]))
    return ergebnis


def _offen(welt):
    lauf = _lauf(welt, "offen")
    assert lauf.returncode == 0, _ausgabe(lauf)
    return _eintraege(lauf)


def _kommentare(welt, nr):
    return _stand(welt)["tickets"][nr]["comments"]


def test_beispiel_1_protokoll_schreibt_zeile_und_marke(welt):
    """**Gegeben** vollständige Angaben (Frage, Wahl, Grund, Rückholweg, Gegencheck), **wenn**
    `protokoll` läuft, **dann** steht ein Kommentar in obiger Form mit „Zustand: offen“ am Ticket,
    und das Ticket trägt die Marke `halte-offen`."""
    lauf = _protokoll(welt, "1844")
    assert lauf.returncode == 0, _ausgabe(lauf)
    kommentare = _kommentare(welt, "1844")
    assert len(kommentare) == 1, kommentare
    zeilen = kommentare[0]["body"].replace("\r\n", "\n").strip().split("\n")
    assert re.fullmatch(
        r"## Halt-Protokoll \d{4}-\d{2}-\d{2} \(ticket-1844\) — h5 · semi", zeilen[0]), zeilen[0]
    for feld, wert in (("Frage", ALLE_FELDER["frage"]), ("Wahl", ALLE_FELDER["wahl"]),
                       ("Grund", ALLE_FELDER["grund"]), ("Rückholweg", ALLE_FELDER["rueckholweg"]),
                       ("Gegencheck", ALLE_FELDER["gegencheck"])):
        assert "%s: %s" % (feld, wert) in zeilen, (feld, zeilen)
    assert zeilen[-1] == "Zustand: offen", zeilen
    assert "halte-offen" in _stand(welt)["tickets"]["1844"]["labels"]


def test_beispiel_2_fehlendes_rueckholweg_exit_2_nichts_geschrieben(welt):
    """**Gegeben** ein fehlendes Feld „Rückholweg“, **wenn** `protokoll` läuft, **dann** endet es mit
    Exit 2, nennt das Feld und schreibt nichts."""
    vorher = _stand(welt)
    lauf = _protokoll(welt, "1844", rueckholweg=None)
    assert lauf.returncode == 2, _ausgabe(lauf)
    assert "Rückholweg" in _ausgabe(lauf), _ausgabe(lauf)
    assert _stand(welt) == vorher


def test_beispiel_3_offen_nennt_drei_eintraege_nach_abhaken_zwei(welt):
    """**Gegeben** zwei offene Zeilen an Ticket A und eine an Ticket B, **wenn** `offen` läuft,
    **dann** nennt die Liste drei Einträge je mit Link; nach `abhaken` einer Zeile nennt sie zwei."""
    for ticket, frage in (("1844", "Frage eins"), ("1844", "Frage zwei"), ("1845", "Frage drei")):
        lauf = _protokoll(welt, ticket, frage=frage)
        assert lauf.returncode == 0, _ausgabe(lauf)
    eintraege = _offen(welt)
    assert len(eintraege) == 3, eintraege
    assert sorted(e[1] for e in eintraege) == ["1844", "1844", "1845"], eintraege
    erste = str(_kommentare(welt, "1844")[0]["id"])
    lauf = _lauf(welt, "abhaken", "--ticket", "1844", "--zeile", erste, "--wortlaut", "Passt so")
    assert lauf.returncode == 0, _ausgabe(lauf)
    uebrig = _offen(welt)
    assert len(uebrig) == 2, uebrig
    assert erste not in [e[2] for e in uebrig], uebrig


def _messen(welt, seit="2026-11-01"):
    lauf = _lauf(welt, "messen", "--seit", seit)
    urteile = {}
    for zeile in lauf.stdout.splitlines():
        treffer = re.match(r"^Halt #(\d+) (\d{4}-\d{2}-\d{2}) Stopp \((\d+)\)", zeile)
        if treffer:
            ende = zeile.rstrip()
            urteil = next((u for u in ("zulässig", "nicht erfüllt", "Stellung unbekannt")
                           if ende.endswith(u)), "?")
            urteile[(treffer.group(1), treffer.group(2))] = urteil
    return lauf, urteile


def _stopp(kid, zeit):
    return (kid, zeit, "Stopp (5): Mehrdeutigkeit in der Absicht, Frage an Hans")


def test_beispiel_4_h5_global_aus_zaehlt_halt_als_nicht_erfuellt(welt):
    """**Gegeben** der Schalter `h5` stand zum Zeitpunkt eines `Stopp (5)`-Kommentars auf „aus“
    (global, ohne Ticket-Abweichung), **wenn** `messen` läuft, **dann** zählt dieser Halt als nicht
    erfüllt."""
    _schreibe(welt, {
        # Journal: aus ab 2. Nov, spaeter (6. Nov, juenger als der Halt) wieder an - darf nicht gelten.
        "9000": _t(kommentare=[(101, "2026-11-02T08:00:00Z", "Halte-Tafel: h5=aus"),
                               (102, "2026-11-06T08:00:00Z", "Halte-Tafel: h5=an")]),
        "1844": _t(kommentare=[_stopp(201, "2026-11-04T10:00:00Z")]),
        "1845": _t(),
    })
    lauf, urteile = _messen(welt)
    assert urteile == {("1844", "2026-11-04"): "nicht erfüllt"}, _ausgabe(lauf)


def test_beispiel_5_handgriff_erscheint_in_offen_ohne_frage_und_wahl(welt):
    """**Gegeben** ein vorbereiteter Handgriff, **wenn** `handgriff` läuft, **dann** erscheint er in
    `offen` mit Befehl und ohne die Felder Frage und Wahl."""
    lauf = _lauf(welt, "handgriff", "--ticket", "1844", "--handgriff", "PR 77 mergen",
                 "--vorbereitet", "gh pr merge 77 --squash", "--warum", "Nur Hans darf freigeben",
                 "--fester-halt", "urteil")
    assert lauf.returncode == 0, _ausgabe(lauf)
    eintraege = _offen(welt)
    assert len(eintraege) == 1, eintraege
    zeile = eintraege[0][0]
    assert "gh pr merge 77 --squash" in zeile, zeile
    assert "Frage" not in zeile and "Wahl" not in zeile, zeile


def test_beispiel_6_offene_zeile_an_geschlossenem_ticket_steht_in_liste(welt):
    """**Gegeben** eine offene Zeile an einem **geschlossenen** Ticket, **wenn** `offen` läuft,
    **dann** steht sie in der Liste."""
    zeile = ("## Halt-Protokoll 2026-11-10 (ticket-1850) — h5 · semi\nFrage: F\nWahl: W\nGrund: G\n"
             "Rückholweg: R\nGegencheck: entfällt, weil kein Grund\nZustand: offen")
    _schreibe(welt, {
        "9000": _t(), "1850": _t(state="closed", labels=["halte-offen"],
                                 kommentare=[(5001, "2026-11-10T09:00:00Z", zeile)]),
    })
    eintraege = _offen(welt)
    assert [(e[1], e[2]) for e in eintraege] == [("1850", "5001")], eintraege


def test_beispiel_7_mehrdeutig_ist_fest_an_exit_2_nichts_geschrieben(welt):
    """K1 (#1981): `mehrdeutig` ist fest an, kein Schalter; eine Protokoll-Zeile dazu endet mit Exit 2, nennt
    „fest an“ und schreibt nichts (früher: Pflichtfeld Verworfen)."""
    vorher = _stand(welt)
    lauf = _protokoll(welt, "1844", schluessel="mehrdeutig", stellung="aus")
    assert lauf.returncode == 2, _ausgabe(lauf)
    assert "fest an" in _ausgabe(lauf), _ausgabe(lauf)
    assert _stand(welt) == vorher


def test_beispiel_8_ticket_abweichung_hat_vorrang_vor_globalem_journal(welt):
    """**Gegeben** die Tafel steht für `h5` global auf „an“, Ticket 1844 trägt seit dem 5. November
    die Abweichung `h5=aus`, und es gibt je einen `Stopp (5)`-Kommentar an Ticket 1844 am 3. November
    (vor der Abweichung), am 7. November (danach) und an Ticket 1845 am 7. November, **wenn** `messen`
    läuft, **dann** zählt nur der Halt an 1844 vom 7. November als nicht erfüllt; der vom 3. November
    und der an 1845 gelten als zulässiger Halt (Stellung „an“). Ein Messweg, der nur das globale
    Journal läse, zählte den Halt vom 7. November fälschlich als zulässig."""
    _schreibe(welt, {
        "9000": _t(kommentare=[(101, "2026-10-20T08:00:00Z", "Halte-Tafel: h5=an")]),
        "1844": _t(kommentare=[_stopp(201, "2026-11-03T10:00:00Z"),
                               (202, "2026-11-05T09:00:00Z", "Halte-Tafel: h5=aus"),
                               _stopp(203, "2026-11-07T10:00:00Z")]),
        "1845": _t(kommentare=[_stopp(301, "2026-11-07T11:00:00Z")]),
    })
    lauf, urteile = _messen(welt)
    assert urteile == {
        ("1844", "2026-11-03"): "zulässig",
        ("1844", "2026-11-07"): "nicht erfüllt",
        ("1845", "2026-11-07"): "zulässig",
    }, _ausgabe(lauf)


def test_beispiel_9_nicht_lesbares_journal_gibt_stellung_unbekannt(welt):
    """**Gegeben** das Journal am Tafel-Ticket oder die Kommentare des Tickets sind nicht lesbar,
    **wenn** `messen` läuft, **dann** nennt es die betroffenen Halte als „Stellung unbekannt“ und
    rechnet sie weder als erfüllt noch als nicht erfüllt."""
    # Geprueft wird der Zweig "Journal am Tafel-Ticket nicht lesbar"; der Zweig "Kommentare des
    # Tickets nicht lesbar" ist nicht trennbar testbar, weil der Halt-Kommentar selbst dort liegt.
    _schreibe(welt, {
        "9000": _t(unlesbar=True),
        "1844": _t(kommentare=[_stopp(201, "2026-11-07T10:00:00Z")]),
    })
    lauf, urteile = _messen(welt)
    assert urteile == {("1844", "2026-11-07"): "Stellung unbekannt"}, _ausgabe(lauf)
