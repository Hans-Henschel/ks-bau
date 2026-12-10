#!/usr/bin/env python3
"""Board-Abgleich (Ticket #970, Weg B): das Status-Feld von Project 5 wird aus den Marken am Ticket abgeleitet.

  python scripts/board_abgleich.py              setzt jedes abweichende Status-Feld
  python scripts/board_abgleich.py --nur-zeigen zeigt die Abweichungen und setzt nichts

Die Marken am Ticket (und Offen/Geschlossen, offene Abhaengigkeit "blockiert von") sind die Quelle; das Feld ist
nur Anzeige und wird von keinem Werkzeug als Stand gelesen. Eine von Hand gezogene Karte wird beim naechsten
Abgleich zurueckgesetzt.

Vorrang je Ticket: geschlossen -> Fertig . offener Blocker -> Blockiert . wartet-auf-hans -> Wartet auf Hans .
laeuft -> Laeuft . geparkt -> Geparkt . sonst Offen. Fehlt eine Ziel-Option am Feld (z. B. "Geparkt" noch nicht
angelegt), wird das Ticket uebersprungen und die Option einmal laut gemeldet; es wird nichts geraten.

Netz nur ueber die gelieferte gh-Funktion (`ticket_sitzung._gh`, 60 s Zeitlimit je Aufruf, kein Wiederholen).
Keine stillen Limits: Seitengroesse der GraphQL-Abfrage 100 (GitHub-Maximum), gelesen wird bis zum Ende ohne
Obergrenze. Geschachtelte Listen (Marken, Blocker) haben ebenfalls Seitengroesse 100; ist eine davon nicht
vollstaendig, wird das Ticket uebersprungen und laut gemeldet.

Exit-Codes: 0 ohne Fehlschlag . 1 bei mindestens einem fehlgeschlagenen Setzen oder Lese-Fehler.
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass, field

# Testsperre: Ist diese Umgebungsvariable gesetzt, laeuft kein Abgleich (weder Lesen noch Setzen) - `abgleichen`
# endet laut mit ValueError, bevor `gh` gerufen wird. `tests/conftest.py` setzt sie fuer jeden Testlauf, auch fuer
# Unterprozesse (Umgebung wird vererbt); nur die Abgleich-Tests holen den Abgleich gezielt zurueck. Im
# Produktivlauf ist sie nie gesetzt. Grund: ein Test, der `ticket_sitzung.py` startet, erreichte sonst das fest
# verdrahtete Project 5 und setzte echte Status-Felder (Vorfall 2026-11-01, Ticket #970).
SPERR_VARIABLE = "KS_BOARD_ABGLEICH_GESPERRT"

ORGANISATION = "Hans-Henschel"
PROJEKT_NR = 5
FELD = "Status"
# Seitengroesse 100: GraphQL-Maximum von GitHub je Verbindung. Quelle: GitHub-Doku (first <= 100).
# Folge: gelesen wird seitenweise bis hasNextPage false; keine Obergrenze fuer die Gesamtzahl.
SEITE = 100

MARKE_HALT = "wartet-auf-hans"
MARKE_LAEUFT = "laeuft"
MARKE_GEPARKT = "geparkt"

FERTIG = "Fertig"
BLOCKIERT = "Blockiert"
WARTET = "Wartet auf Hans"
LAEUFT = "Läuft"
GEPARKT = "Geparkt"
OFFEN = "Offen"

_ITEM_FELDER = """
    id isArchived
    fieldValueByName(name: "%(feld)s") { ... on ProjectV2ItemFieldSingleSelectValue { name optionId } }
    content { __typename ... on Issue {
      number state
      labels(first: %(n)d) { pageInfo { hasNextPage } nodes { name } }
      blockedBy(first: %(n)d) { pageInfo { hasNextPage } nodes { number state } }
    } }
""" % {"feld": FELD, "n": SEITE}

QUERY_FELD = """query($org: String!, $nr: Int!) { organization(login: $org) { projectV2(number: $nr) {
  id field(name: "%s") { ... on ProjectV2SingleSelectField { id name options { id name } } } } } }""" % FELD

QUERY_ITEMS = """query($org: String!, $nr: Int!, $after: String) { organization(login: $org) {
  projectV2(number: $nr) { items(first: %d, after: $after) {
    pageInfo { hasNextPage endCursor } nodes { %s } } } } }""" % (SEITE, _ITEM_FELDER)

MUTATION = """mutation($p: ID!, $i: ID!, $f: ID!, $o: String!) { updateProjectV2ItemFieldValue(input: {
  projectId: $p, itemId: $i, fieldId: $f, value: {singleSelectOptionId: $o}}) { projectV2Item { id } } }"""


@dataclass
class Ergebnis:
    """Ausgang eines Abgleichs. `fehlgeschlagen`: Liste (Ticket-Nr oder Beschreibung, Ursache)."""
    gelesen: int = 0
    abweichungen: list = field(default_factory=list)      # Dicts: nr, item, von, nach, option_id
    fehlende_optionen: list = field(default_factory=list)  # Namen von Spalten, die am Feld fehlen
    uebersprungen: list = field(default_factory=list)      # (nr, Grund): Ticket ausgelassen
    gesetzt: int = 0
    fehlgeschlagen: list = field(default_factory=list)
    nur_gezeigt: bool = False

    @property
    def ok(self):
        return not self.fehlgeschlagen


def soll_spalte(item):
    """Soll-Spalte eines Tickets aus seinen Marken. `item`: geschlossen (bool), blockiert (bool: offener
    Blocker), marken (Namen). Reine Funktion, kein Netz."""
    marken = set(item.get("marken") or ())
    if item.get("geschlossen"):
        return FERTIG
    if item.get("blockiert"):
        return BLOCKIERT
    if MARKE_HALT in marken:
        return WARTET
    if MARKE_LAEUFT in marken:
        return LAEUFT
    if MARKE_GEPARKT in marken:
        return GEPARKT
    return OFFEN


def abweichungen(items, optionen):
    """Nötige Änderungen. `optionen`: {Spaltenname: Options-ID} des Feldes. Rückgabe: (aenderungen, fehlende).
    Fehlt die Ziel-Option, wird das Item übersprungen und die Option einmal in `fehlende` genannt."""
    aenderungen, fehlende = [], []
    for item in items:
        ziel = soll_spalte(item)
        if ziel not in optionen:
            if ziel not in fehlende:
                fehlende.append(ziel)
            continue
        if item.get("ist_id") == optionen[ziel]:
            continue
        aenderungen.append({"nr": item.get("nr"), "item": item.get("item"), "von": item.get("ist") or "(leer)",
                            "nach": ziel, "option_id": optionen[ziel]})
    return aenderungen, fehlende


def _json(text, was):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("gh lieferte ungueltiges JSON (%s): %s" % (was, exc))


def _obj(wert, was, leer_ok=False):
    """Antwortstruktur pruefen: ein Objekt (dict). Alles andere ist ein ValueError, nie ein AttributeError."""
    if isinstance(wert, dict):
        return wert
    if wert is None and leer_ok:
        return {}
    raise ValueError("unerwartete Antwortstruktur: %s ist %s, erwartet Objekt" % (was, type(wert).__name__))


def _liste(wert, was):
    if wert is None:
        return []
    if isinstance(wert, list):
        return wert
    raise ValueError("unerwartete Antwortstruktur: %s ist %s, erwartet Liste" % (was, type(wert).__name__))


def _graphql(gh, query, **variablen):
    """Ein GraphQL-Aufruf ueber `gh api graphql`; Variablen als -f (Text) bzw. -F (Zahl). Rueckgabe: das
    `data`-Objekt; jede andere Form (auch `data: null`) ist ein ValueError."""
    args = ["api", "graphql", "-f", "query=" + query]
    for name, wert in variablen.items():
        if wert is None:
            continue
        args += ["-F" if isinstance(wert, int) else "-f", "%s=%s" % (name, wert)]
    daten = _obj(_json(gh(*args), "graphql"), "Antwort")
    if daten.get("errors"):
        raise ValueError("GraphQL-Antwort mit Fehler: %s" % (str(daten["errors"])[:300],))
    return _obj(daten.get("data"), "data")


def _projekt(d):
    """Das Project-Objekt aus `data`; fehlt es (null), ist das ein ValueError."""
    org = _obj(_obj(d, "data").get("organization"), "organization", leer_ok=True)
    projekt = org.get("projectV2")
    if projekt is None:
        raise ValueError("Project %d nicht gefunden" % PROJEKT_NR)
    return _obj(projekt, "projectV2")


def feld_lesen(gh):
    """(projekt_id, feld_id, {Option: ID}) des Status-Feldes."""
    projekt = _projekt(_graphql(gh, QUERY_FELD, org=ORGANISATION, nr=PROJEKT_NR))
    feld = _obj(projekt.get("field"), "field", leer_ok=True)
    if not projekt.get("id") or not feld.get("id"):
        raise ValueError("Project %d oder Feld %s nicht gefunden" % (PROJEKT_NR, FELD))
    optionen = {}
    for o in _liste(feld.get("options"), "options"):
        o = _obj(o, "Feldoption")
        if not isinstance(o.get("name"), str) or not o.get("id"):
            raise ValueError("unerwartete Antwortstruktur: Feldoption ohne name/id: %s" % (str(o)[:120],))
        optionen[o["name"]] = o["id"]
    return projekt["id"], feld["id"], optionen


def _item_aus(knoten):
    """Normalisiertes Item oder (None, Grund): archiviert und Nicht-Issues werden still ausgelassen (None, None)."""
    knoten = _obj(knoten, "Item")
    if knoten.get("isArchived"):
        return None, None
    inhalt = _obj(knoten.get("content"), "content", leer_ok=True)
    if inhalt.get("__typename") != "Issue":
        return None, None
    nr = inhalt.get("number")
    labels = _obj(inhalt.get("labels"), "labels", leer_ok=True)
    blocker = _obj(inhalt.get("blockedBy"), "blockedBy", leer_ok=True)
    if (_obj(labels.get("pageInfo"), "pageInfo", leer_ok=True).get("hasNextPage")
            or _obj(blocker.get("pageInfo"), "pageInfo", leer_ok=True).get("hasNextPage")):
        return None, (nr, "mehr als %d Marken oder Blocker - Soll-Spalte nicht sicher" % SEITE)
    wert = _obj(knoten.get("fieldValueByName"), "fieldValueByName", leer_ok=True)
    if not knoten.get("id") or nr is None:
        raise ValueError("unerwartete Antwortstruktur: Item ohne id/number: %s" % (str(knoten)[:120],))
    return {"item": knoten["id"], "nr": nr, "geschlossen": inhalt.get("state") != "OPEN",
            "blockiert": any(_obj(b, "Blocker").get("state") == "OPEN" for b in _liste(blocker.get("nodes"), "Blocker")),
            "marken": [_obj(m, "Marke").get("name") for m in _liste(labels.get("nodes"), "Marken")],
            "ist": wert.get("name"), "ist_id": wert.get("optionId")}, None


def items_lesen(gh):
    """Alle Items bis zum Ende (Seitengroesse SEITE, keine Obergrenze). Rückgabe: (items, uebersprungen, gelesen)."""
    items, uebersprungen, gelesen, cursor, gesehen = [], [], 0, None, set()
    while True:
        d = _graphql(gh, QUERY_ITEMS, org=ORGANISATION, nr=PROJEKT_NR, after=cursor)
        seite = _projekt(d).get("items")
        if seite is None:
            raise ValueError("unerwartete Antwortstruktur: items fehlt")
        seite = _obj(seite, "items")
        for knoten in _liste(seite.get("nodes"), "nodes"):
            gelesen += 1
            item, grund = _item_aus(knoten)
            if item:
                items.append(item)
            elif grund:
                uebersprungen.append(grund)
        info = _obj(seite.get("pageInfo"), "pageInfo", leer_ok=True)
        if not info.get("hasNextPage"):
            return items, uebersprungen, gelesen
        cursor = info.get("endCursor")
        if not cursor or cursor in gesehen:
            raise ValueError("Paginierung ohne weiteren Cursor, obwohl hasNextPage gesetzt ist")
        gesehen.add(cursor)


def _gesetzt_pruefen(text, item):
    """Antwort der Mutation pruefen: sie muss das Item zurueckgeben, sonst gilt das Setzen als fehlgeschlagen."""
    daten = _obj(_obj(_json(text, "mutation"), "Antwort").get("data"), "data")
    knoten = _obj(_obj(daten.get("updateProjectV2ItemFieldValue"), "updateProjectV2ItemFieldValue"),
                  "updateProjectV2ItemFieldValue").get("projectV2Item")
    if _obj(knoten, "projectV2Item").get("id") != item:
        raise ValueError("Mutation lieferte nicht das erwartete Item")


def abgleichen(gh, nur_zeigen=False):
    """Werkzeug-Einstieg. `gh(*args)` liefert den Standardausgabe-Text oder endet mit SystemExit (wie
    `ticket_sitzung._gh`). Lese-Fehler (SystemExit/ValueError/OSError) gehen an den Aufrufer; jede unerwartete
    Antwortstruktur ist ein ValueError, nie ein AttributeError/KeyError; ein Fehlschlag
    beim Setzen eines Items stoppt die anderen nicht und steht im Ergebnis."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Board-Abgleich gesperrt (Umgebungsvariable %s gesetzt, Testlauf) - nichts gelesen, "
                         "nichts gesetzt" % SPERR_VARIABLE)
    projekt_id, feld_id, optionen = feld_lesen(gh)
    items, uebersprungen, gelesen = items_lesen(gh)
    aenderungen, fehlende = abweichungen(items, optionen)
    erg = Ergebnis(gelesen=gelesen, abweichungen=aenderungen, fehlende_optionen=fehlende,
                   uebersprungen=uebersprungen, nur_gezeigt=nur_zeigen)
    if nur_zeigen:
        return erg
    for a in aenderungen:
        try:
            antwort = gh("api", "graphql", "-f", "query=" + MUTATION, "-f", "p=" + projekt_id, "-f", "i=" + a["item"],
                         "-f", "f=" + feld_id, "-f", "o=" + a["option_id"])
            _gesetzt_pruefen(antwort, a["item"])
            erg.gesetzt += 1
        except (SystemExit, OSError, ValueError) as exc:
            ursache = exc.code if isinstance(exc, SystemExit) else str(exc)
            erg.fehlgeschlagen.append((a["nr"], str(ursache)))
    return erg


def meldungen(erg):
    """Warn-Zeilen zum Ergebnis: fehlende Optionen (je Option einmal), uebersprungene Tickets, Fehlschlaege."""
    zeilen = []
    for name in erg.fehlende_optionen:
        zeilen.append("Option '%s' fehlt am Feld %s von Project %d - betroffene Tickets uebersprungen."
                      % (name, FELD, PROJEKT_NR))
    for nr, grund in erg.uebersprungen:
        zeilen.append("Ticket #%s uebersprungen: %s." % (nr, grund))
    for nr, ursache in erg.fehlgeschlagen:
        zeilen.append("Ticket #%s: Status nicht gesetzt: %s" % (nr, ursache))
    return zeilen


def _ausgabe(erg):
    for a in sorted(erg.abweichungen, key=lambda x: (x["nach"], x["nr"] or 0)):
        print("#%s: %s -> %s" % (a["nr"], a["von"], a["nach"]))
    je = {}
    for a in erg.abweichungen:
        je[a["nach"]] = je.get(a["nach"], 0) + 1
    print("Gelesen: %d Items. Abweichend: %d%s." % (
        erg.gelesen, len(erg.abweichungen),
        " (" + ", ".join("%s %d" % (k, v) for k, v in sorted(je.items())) + ")" if je else ""))
    if erg.nur_gezeigt:
        print("Nur gezeigt, nichts gesetzt.")
    else:
        print("Gesetzt: %d, fehlgeschlagen: %d." % (erg.gesetzt, len(erg.fehlgeschlagen)))
    for zeile in meldungen(erg):
        print("WARNUNG: " + zeile, file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nur-zeigen", action="store_true", help="Abweichungen zeigen, nichts setzen")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    import ticket_sitzung          # nur fuer `_gh` (60 s Zeitlimit, laute Fehler); erst hier, kein Kreis-Import
    try:
        erg = abgleichen(ticket_sitzung._gh, nur_zeigen=args.nur_zeigen)
    except (SystemExit, ValueError, OSError) as exc:
        print("ABBRUCH: Board-Abgleich: %s" % (exc.code if isinstance(exc, SystemExit) else exc), file=sys.stderr)
        return 1
    _ausgabe(erg)
    return 0 if erg.ok else 1


if __name__ == "__main__":
    sys.exit(main())
