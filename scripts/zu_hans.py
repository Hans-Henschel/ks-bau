#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zaehlung "durchgewinkt / geaendert / offen" (Ticket #1348, W-RG-3b): nur lesen.

  python scripts/zu_hans.py --zaehlen [--seit ISO] [--bericht DATEI] [--korrektur faelle.jsonl]
                                                  Zaehlung aus dem Kommentar-Verlauf: nur lesen, schreibt
                                                  hoechstens die Ablage
  python scripts/zu_hans.py --stunden [--seit ISO] [--bericht DATEI.jsonl]
                                                  Wartestunden je ISO-Woche (Europe/Berlin) und Grund
                                                  (zielkarte|admin|sonst) als JSONL: nur lesen, schreibt
                                                  hoechstens die Ablage

Der Tageslauf (`taeglich`, gerufen von `ticket_sitzung._zu_hans_abgleich`) haengt hoechstens einmal je 24 h eine
Zaehlzeile an `<Hauptordner>/einordnung_protokoll.jsonl`. Setzt keine Marke, schreibt keinen Kommentar, kein
schreibender gh-Aufruf, keine Dauer-Schleife. Handlauf und Notiz-Pruefung sind seit #2916 zurueckgebaut
(Wortlaut: zu_hans_entfallen.py im Skript-Archiv, decision_layer_rueckbau_2916).

Exit-Codes: 0 sauber . 2 NICHT MESSBAR, ungueltige Korrektur, unvollstaendiger Bericht oder unvollstaendige
Ablage - nie eine Zahl, wenn nicht gemessen werden konnte.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import wartet_marke  # noqa: E402

import zu_hans_zaehlung as zz  # noqa: E402

PROTOKOLL_NAME = "einordnung_protokoll.jsonl"


# Testsperre (Muster `wartet_marke.SPERR_VARIABLE`): gesetzt -> `taeglich` endet laut, bevor gh laeuft. `tests/conftest.py`
# setzt sie fuer jeden Testlauf (auch fuer Unterprozesse); im Produktivlauf ist sie nie gesetzt.
SPERR_VARIABLE = "KS_ZU_HANS_GESPERRT"

# Genau eine Wiederholung bei HTTP 502/503/504 oder abgeschnittener JSON-Antwort:
# gemessen am Razer 2026-12-01, Rohausgabe gl11_e6_orca_json_roh.txt Z.153-179.
# Wert 5 s Pause: gesetzt, nicht gemessen (RB-E7, #2916); Folge: bis +65 s
# (60 s Zeitlimit + 5 s). 4xx/Zeitueberschreitung nicht wiederholen; zweiter Fehler endet laut.
_GATEWAY_FEHLER = re.compile(r"HTTP 50[234]\b|unexpected end of JSON input")
WIEDERHOL_PAUSE_S = 5

_SCHREIB_SCHALTER = {"-f", "-F", "--field", "--raw-field", "--input"}
_SCHREIB_VORSATZ = ("--field=", "--raw-field=", "--input=")


def _ist_schreib_schalter(x):
    """Schalter, die `gh api` zu einem Aufruf mit Feldern oder Eingabedatei machen (auch in der Form `--field=...`)."""
    return x in _SCHREIB_SCHALTER or x.startswith(_SCHREIB_VORSATZ)


def gh(*args):
    """Nur lesende gh-Aufrufe: `issue list`, `issue view`, `api graphql` (nur Abfragen; ein Text mit `mutation` wird
    abgelehnt) und `api <Endpunkt>` als GET ohne Felder. Alles andere wird abgelehnt, bevor gh laeuft.
    Bei HTTP 502/503/504 oder abgeschnittener JSON-Antwort einmal nach `WIEDERHOL_PAUSE_S`, dann laut."""
    a = tuple(str(x) for x in args)
    if a[:2] in (("issue", "list"), ("issue", "view")):
        pass
    elif a[:2] == ("api", "graphql"):
        if any(x in ("--input", "--field", "--raw-field") or x.startswith(_SCHREIB_VORSATZ) for x in a):
            raise ValueError("zu_hans erlaubt keine ungepruefte GraphQL-Eingabe (Datei oder Langform-Feld, nur lesen)")
        if any("=@" in x for x in a):
            raise ValueError("zu_hans erlaubt kein Feld aus einer Datei (`=@datei`, nur lesen)")
        if any("mutation" in x.lower() for x in a):
            raise ValueError("zu_hans ruft nur Abfragen (nur lesen), kein `mutation`")
    elif a[:1] == ("api",) and len(a) > 1 and not a[1].startswith("-"):
        if any(_ist_schreib_schalter(x) for x in a):
            raise ValueError("zu_hans ruft `gh api` nur als GET ohne Felder (nur lesen)")
        for i, x in enumerate(a):
            if x in ("-X", "--method") and (i + 1 >= len(a) or a[i + 1].upper() != "GET"):
                raise ValueError("zu_hans ruft `gh api` nur als GET (nur lesen)")
            if x.upper().startswith(("-XPOST", "-XPUT", "-XPATCH", "-XDELETE", "--METHOD=POST", "--METHOD=PUT",
                                     "--METHOD=PATCH", "--METHOD=DELETE")):
                raise ValueError("zu_hans ruft `gh api` nur als GET (nur lesen)")
    else:
        raise ValueError("zu_hans ruft nur lesende gh-Aufrufe (issue list|view, api graphql|GET), nicht: gh %s"
                         % " ".join(a[:2]))
    lies = wartet_marke._gh_cli()
    try:
        return lies(*args)
    except SystemExit as exc:                  # Systemgrenze Netz: nur der Gateway-Fehler wird einmal wiederholt
        if not _GATEWAY_FEHLER.search(str(exc.code)):
            raise
        print("[FALLBACK_GH_RETRY] eine Wiederholung nach %d s: %s" % (WIEDERHOL_PAUSE_S, exc.code), file=sys.stderr)
    time.sleep(WIEDERHOL_PAUSE_S)
    return lies(*args)


# ------------------------------------------------------------------ Zaehlung (W-RG-3b, #1348)

# Produkt-Konfiguration (Etappe 5.1b, #3547): Kopie des Werkstatt-Belegs 1307_wartende/gold_liste_2026-11-05.
GOLD_DATEI = Path(__file__).resolve().parents[1] / "config" / "zu_hans_gold_liste.json"

# Seiten der Liste: 30 x 100 = 3 000 Tickets | Quelle: Karte W-RG-3b, Werte-Tabelle (Repo heute 272 Tickets,
# Hochrechnung bis 2026-12-03 rund 700 bis 1 244; 3 000 = 2,4faches des Spitzenfalls, gesetzt, nicht gemessen) |
# Folge: hasNextPage nach Seite 30 -> "NICHT MESSBAR: mehr als 3 000 Tickets", Exit 2, keine Zahl.
SEITE_GROESSE = 100
SEITEN_MAX = 30
# Verschachtelte Grenze 100 (Kommentare, Marken-Ereignisse je Ticket) | Quelle: `comments(first:100)`,
# `timelineItems(first:100)` (heute 0 von 272 Tickets mit hasNextPage) | Folge: das Ticket wird einzeln und
# vollstaendig nachgelesen, nie abgeschnitten.
VERSCHACHTELT_GRENZE = 100
# Mindest-Pause 24 h, Ausfall-Meldung nach 48 h | Quelle: Karte W-RG-3b, Werte-Tabelle (gesetzt, nicht aus einer
# Genauigkeitsmessung: der Verlauf macht die Zaehlung abstandsunabhaengig) | Folge: hoechstens 1 Lauf je Tag.
PAUSE_STUNDEN = 24
AUSFALL_STUNDEN = 48
# #5140: Die Ausfall-Meldung bleibt laut, kommt aber erst nach der Zaehlung: scheitert sie, die alte Warnung;
# gelingt sie nach einer Luecke > 48 h, eine Warnung "nachgeholt" (mit letztem Fehlversuch), nur bei geschriebener Zeile.

QUERY = """
query($owner: String!, $name: String!, $since: DateTime!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    issues(first: 100, after: $endCursor, filterBy: {since: $since}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number state closedAt createdAt updatedAt body
        labels(first: 30) { nodes { name } }
        comments(first: 100) { totalCount pageInfo { hasNextPage } nodes { url createdAt body author { login } } }
        timelineItems(itemTypes: [LABELED_EVENT, UNLABELED_EVENT], first: 100) {
          totalCount pageInfo { hasNextPage }
          nodes { __typename ... on LabeledEvent { createdAt label { name } } ... on UnlabeledEvent { createdAt label { name } } }
        }
      }
    }
  }
}
"""

NICHT_MESSBAR = "NICHT MESSBAR: "
_LESE_FEHLER = (SystemExit, OSError, ValueError, KeyError, TypeError, AttributeError)


class NichtMessbar(Exception):
    """Lese-Ausfall: es gibt keine Zahl (Exit 2), nie eine gekuerzte oder geschaetzte."""


def lies_start_halte(pfad=None):
    """Ticket-Nummern der Start-Halte = Schluessel der Gold-Liste. Gelesen werden nur die Nummern, nie Hans'
    vorlaeufige Einstufungen (Karte: kein Massstab)."""
    with open(pfad or GOLD_DATEI, encoding="utf-8") as f:
        daten = json.load(f)
    gold = daten.get("gold") if isinstance(daten, dict) else None
    if not isinstance(gold, dict) or not gold:
        raise ValueError("Gold-Liste ohne Feld `gold` (Ticket-Nummern)")
    return sorted(int(k) for k in gold)


def _kommentar(c):
    return {"createdAt": c["createdAt"], "body": c.get("body") or "", "url": c.get("url") or "",
            "author": (c.get("author") or {}).get("login") or ""}


def ticket_aus_graphql(n):
    """GraphQL-Knoten -> (Ticket im Zaehl-Muster, Kommentare unvollstaendig, Ereignisse unvollstaendig)."""
    k, ev = n.get("comments") or {}, n.get("timelineItems") or {}
    t = {"number": n["number"], "state": n.get("state"), "body": n.get("body") or "", "closedAt": n.get("closedAt"),
         "labels": [l["name"] for l in (n.get("labels") or {}).get("nodes") or []],
         "comments": [_kommentar(c) for c in k.get("nodes") or []],
         "events": [{"typ": "LABELED" if e["__typename"] == "LabeledEvent" else "UNLABELED",
                     "createdAt": e["createdAt"]}
                    for e in ev.get("nodes") or [] if (e.get("label") or {}).get("name") == zz.MARKE]}
    return (t, bool((k.get("pageInfo") or {}).get("hasNextPage")),
            bool((ev.get("pageInfo") or {}).get("hasNextPage")))


def _repo_teile(repo):
    """`OWNER/NAME` -> (OWNER, NAME); alles andere ist ein lauter Fehler (nie ein Ersatz-Repo)."""
    eigentuemer, trenner, name = repo.partition("/")
    if not (eigentuemer and trenner and name) or "/" in name:
        raise ValueError("repo muss OWNER/NAME heissen: %r" % (repo,))
    return eigentuemer, name


def _graphql_felder(repo):
    """`-F`-Felder der Verlaufs-Abfrage (B'7.3 (e)). `repo=None`: Platzhalter, `gh` loest sie am Repo des cwd auf
    (Kommandozeile, Cockpit wie bisher); sonst ausdrueckliche Werte des Ticket-Repos."""
    if repo is None:
        return ["-F", "owner={owner}", "-F", "name={repo}"]
    eigentuemer, name = _repo_teile(repo)
    return ["-F", "owner=" + eigentuemer, "-F", "name=" + name]


def _ereignis_pfad(nr, repo):
    """REST-Pfad der Marken-Ereignisse eines Tickets (B'7.3 (e)); `repo=None`: Platzhalter wie bisher."""
    if repo is None:
        return "repos/{owner}/{repo}/issues/%s/events?per_page=100" % nr
    _repo_teile(repo)
    return "repos/%s/issues/%s/events?per_page=100" % (repo, nr)


def _kommentare_nachlesen(nr, gh_fn, repo=None):
    # `issue view` loest ohne --repo am cwd auf; mit `repo` traegt der Aufruf es ausdruecklich (B'7.3 (e)).
    ziel = [] if repo is None else ["--repo", "/".join(_repo_teile(repo))]
    d = wartet_marke._json(gh_fn, "issue", "view", str(nr), "--json", "comments", *ziel)
    if not isinstance(d, dict) or not isinstance(d.get("comments"), list):
        raise ValueError("`gh issue view %s` lieferte keine Kommentare" % nr)
    return [_kommentar(c) for c in d["comments"]]


def _ereignisse_nachlesen(nr, gh_fn, repo=None):
    """Alle Seiten der Ereignisse (`--paginate --slurp`); nur die Marke. Ein Fehler auf irgendeiner Seite endet laut."""
    seiten = wartet_marke._json(gh_fn, "api", _ereignis_pfad(nr, repo), "--paginate", "--slurp")
    if not isinstance(seiten, list) or not all(isinstance(x, list) for x in seiten):
        raise ValueError("Ereignisse von #%s nicht lesbar (keine Seitenliste)" % nr)
    out = []
    for seite in seiten:
        for e in seite:
            if e.get("event") in ("labeled", "unlabeled") and (e.get("label") or {}).get("name") == zz.MARKE:
                out.append({"typ": "LABELED" if e["event"] == "labeled" else "UNLABELED",
                            "createdAt": e["created_at"]})
    return sorted(out, key=lambda x: x["createdAt"])


def lies_verlauf(seit, gh_fn=None, repo=None):
    """Alle seit `seit` bewegten Tickets (offen und geschlossen), Seite fuer Seite. -> Liste im Zaehl-Muster.
    Wirft NichtMessbar bei Lesefehler, unlesbarer Antwort oder mehr als SEITEN_MAX Seiten.
    `repo` (OWNER/NAME, B'7.3 (e)): ausdrueckliches Repo in Abfrage, Ereignis-Nachlese und `issue view`;
    Vorgabe None = Repo des cwd wie bisher."""
    gh_fn = gh_fn or gh
    cursor, roh = None, []
    for _seite in range(SEITEN_MAX):
        args = ["api", "graphql", *_graphql_felder(repo), "-F", "since=%s" % seit]
        if cursor:
            args += ["-F", "endCursor=%s" % cursor]
        args += ["-f", "query=%s" % QUERY]
        try:
            antwort = json.loads(gh_fn(*args))
            if antwort.get("errors"):
                raise ValueError("GraphQL-Fehler: %s" % json.dumps(antwort["errors"], ensure_ascii=False)[:300])
            issues = antwort["data"]["repository"]["issues"]
            nodes, info = issues["nodes"], issues["pageInfo"]
            if not isinstance(nodes, list):
                raise ValueError("keine Ticket-Liste")
            weiter = bool(info["hasNextPage"])
            cursor = info.get("endCursor")
        except _LESE_FEHLER as exc:
            raise NichtMessbar(NICHT_MESSBAR + "gh-Lesefehler: %s" % wartet_marke._ursache(exc))
        roh += nodes
        if not weiter:
            break
    else:
        raise NichtMessbar(NICHT_MESSBAR + "mehr als %s Tickets" % format(SEITEN_MAX * SEITE_GROESSE, ",").replace(",", " "))
    tickets = []
    for n in roh:
        try:
            t, mehr_k, mehr_e = ticket_aus_graphql(n)
            if mehr_k:
                t["comments"] = _kommentare_nachlesen(t["number"], gh_fn, repo=repo)
            if mehr_e:
                t["events"] = _ereignisse_nachlesen(t["number"], gh_fn, repo=repo)
        except _LESE_FEHLER as exc:
            raise NichtMessbar(NICHT_MESSBAR + "gh-Lesefehler: %s" % wartet_marke._ursache(exc))
        tickets.append(t)
    return tickets


def zaehlen(seit=None, jetzt=None, korrektur=None, gh_fn=None, start_halte=None, repo=None):
    """Zaehlung ueber den Kommentar-Verlauf (nur lesen). -> Ergebnis von `zz.zaehle`.
    Wirft NichtMessbar (Lesen) oder ValueError (ungueltige Korrektur). `repo`: wie `lies_verlauf`."""
    seit = seit or zz.MESSBEGINN
    try:
        start = start_halte if start_halte is not None else lies_start_halte()
    except (OSError, ValueError) as exc:
        raise NichtMessbar(NICHT_MESSBAR + "Start-Halte nicht lesbar: %s" % exc)
    tickets = lies_verlauf(seit, gh_fn=gh_fn, repo=repo)
    kor = None
    if korrektur:
        try:
            kor = korrektur if isinstance(korrektur, dict) else zz.lies_korrektur(korrektur)
        except OSError as exc:
            raise ValueError("Korrektur nicht lesbar: %s" % exc)
    return zz.zaehle(tickets, start_halte=start, seit=seit, mess_ende=jetzt, korrektur=kor)


def stunden(seit=None, jetzt=None, gh_fn=None, start_halte=None):
    """Wartestunden je ISO-Woche (Europe/Berlin) und Grund (nur lesen). -> Ergebnis von `zz.stunden_je_woche` mit
    Fenstergrenzen und Halt-Zahl: {"zeilen", "seit", "mess_ende", "halte"}. Wirft NichtMessbar (Lesen)."""
    seit = seit or zz.MESSBEGINN
    try:
        start = start_halte if start_halte is not None else lies_start_halte()
    except (OSError, ValueError) as exc:
        raise NichtMessbar(NICHT_MESSBAR + "Start-Halte nicht lesbar: %s" % exc)
    tickets = lies_verlauf(seit, gh_fn=gh_fn)
    erg = zz.zaehle(tickets, start_halte=start, seit=seit, mess_ende=jetzt)
    return {"zeilen": zz.stunden_je_woche(erg["halte"], jetzt=erg["mess_ende"]),
            "seit": erg["seit"], "mess_ende": erg["mess_ende"], "halte": erg["N"]}


def zaehl_zeile(erg, jetzt, fehler_zaehlung=None):
    """Die Zaehlzeile im Protokoll (`art` = zaehlung): Merker fuer die 24 h und Ausfallsicht."""
    z = {"art": "zaehlung", "zeit": jetzt, "fehler_zaehlung": fehler_zaehlung,
         "grenzen": {"tickets_max": SEITEN_MAX * SEITE_GROESSE, "verschachtelt": VERSCHACHTELT_GRENZE,
                     "pause_stunden": PAUSE_STUNDEN, "ausfall_stunden": AUSFALL_STUNDEN}}
    if erg is not None:
        z.update({"seit": erg["seit"], "N": erg["N"], "a": erg["a"], "b": erg["b"], "u": erg["u"], "o": erg["o"],
                  "ub": erg["ub"], "mehrfach": erg["mehrfach"],
                  # Start-Halte ohne Eintrag in der Abfrage (seit Messbeginn nicht bewegt): Anker = Messbeginn, gelten offen
                  "anker_unbekannt": erg["stat"].get("start_nicht_in_abfrage", 0)})
    return z


def _juengste_zaehlzeile(protokoll):
    """Zeit (datetime, UTC) der juengsten Zaehlzeile oder None. Filter-Zeilen (ohne `art`) werden uebersprungen."""
    if not os.path.isfile(protokoll):
        return None
    letzte = None
    with open(protokoll, encoding="utf-8") as f:
        for zeile in f:
            if '"art"' not in zeile:
                continue
            try:
                d = json.loads(zeile)
            except json.JSONDecodeError:
                continue
            if isinstance(d, dict) and d.get("art") == "zaehlung" and isinstance(d.get("zeit"), str):
                letzte = d["zeit"]
    if letzte is None:
        return None
    return datetime.strptime(letzte, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _letzter_fehlversuch(protokoll, seit):
    """`fehler_zaehlung` (ggf. "") der juengsten `zaehlung_fehler`-Zeile nach `seit` (datetime; None = alle)
    oder None, wenn es keine solche Zeile gibt (#5140)."""
    if not os.path.isfile(protokoll):
        return None
    letzter = None
    with open(protokoll, encoding="utf-8") as f:
        for zeile in f:
            if '"zaehlung_fehler"' not in zeile:
                continue
            try:
                d = json.loads(zeile)
                zeit = datetime.strptime(d["zeit"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
            if d.get("art") == "zaehlung_fehler" and (seit is None or zeit > seit):
                letzter = str(d.get("fehler_zaehlung") or "")
    return letzter


def _juengster_versuch(protokoll):
    """Zeit (datetime, UTC) des juengsten Zaehl-Versuchs (`art` zaehlung oder zaehlung_fehler) oder None.
    Traegt nur die 24-h-Pause; ob eine Zaehlung GELUNGEN ist, sagt allein `_juengste_zaehlzeile`."""
    if not os.path.isfile(protokoll):
        return None
    letzte = None
    with open(protokoll, encoding="utf-8") as f:
        for zeile in f:
            if '"art"' not in zeile:
                continue
            try:
                d = json.loads(zeile)
            except json.JSONDecodeError:
                continue
            if (isinstance(d, dict) and d.get("art") in ("zaehlung", "zaehlung_fehler")
                    and isinstance(d.get("zeit"), str)):
                letzte = d["zeit"]
    if letzte is None:
        return None
    return datetime.strptime(letzte, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def taeglich(protokoll, jetzt=None, repo=None):
    """Einstieg fuer den Ausloeser (`ticket_sitzung._zu_hans_abgleich`): hoechstens ein Versuch je 24 h, die
    Zaehlung, danach genau eine Protokollzeile (`zaehlung` bei Erfolg, sonst `zaehlung_fehler`). Die 48-h-Warnung
    rechnet nur mit der juengsten Erfolgszeile; scheitert der Versuch, kommt "seit N h nicht gelaufen", gelingt
    er nach einer Luecke > 48 h, kommt "jetzt nachgeholt" (mit letztem Fehlversuch, nur bei geschriebener
    Zaehlzeile; sonst bleibt die Luecke offen, #5140). -> Liste (Text, ist_warnung). Ein Fehler ist
    eine Warnung, kein Abbruch. Wirft ValueError nur bei gesetzter Sperre (Testlauf).
    `repo` (OWNER/NAME, B'7.3 (e)): nur der Aufrufer in `ticket_sitzung` setzt es (`TICKET_REPO`); None = Repo des cwd."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Zu-Hans-Lauf gesperrt (Umgebungsvariable %s gesetzt, Testlauf) - nichts gelesen"
                         % SPERR_VARIABLE)
    jetzt = jetzt or datetime.now(timezone.utc)
    iso = jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")
    zeilen = []
    try:
        versuch = _juengster_versuch(protokoll)
        erfolg = _juengste_zaehlzeile(protokoll)
    except (OSError, ValueError) as exc:
        return [("WARNUNG: Zu-Hans-Protokoll nicht lesbar: %s" % exc, True)]
    if versuch is not None:
        alter = (jetzt - versuch).total_seconds() / 3600
        if alter < PAUSE_STUNDEN:
            return [("Zu-Hans: uebersprungen, letzter Lauf vor %d h" % alter, False)]
    # #5140: die Ausfall-Meldung entsteht erst nach der Zaehlung (Misserfolg: Warnung; Erfolg: "nachgeholt").
    if erfolg is None:
        ausfall = ("WARNUNG: Zu-Hans-Lauf bisher nicht gelaufen (keine Zaehlzeile im Protokoll)", True)
        luecke = None
    else:
        luecke = (jetzt - erfolg).total_seconds() / 3600
        ausfall = ("WARNUNG: Zu-Hans-Lauf seit %d h nicht gelaufen" % luecke, True) if luecke > AUSFALL_STUNDEN else None
    erg = None
    try:
        erg = zaehlen(jetzt=iso, repo=repo)
    except (NichtMessbar, ValueError, SystemExit, OSError) as exc:
        fehler = str(exc.code if isinstance(exc, SystemExit) else exc)
        if ausfall:
            zeilen.append(ausfall)
        zeilen.append(("WARNUNG: Zu-Hans-Zaehlung nicht gelaufen: %s" % fehler, True))
        merker = {"art": "zaehlung_fehler", "zeit": iso, "fehler_zaehlung": fehler}
    else:
        merker = zaehl_zeile(erg, iso)
    geschrieben = False
    try:
        with open(protokoll, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(merker, ensure_ascii=False) + "\n")
        geschrieben = True
    except OSError as exc:
        zeilen.append(("WARNUNG: Zu-Hans-Zaehlzeile nicht geschrieben: %s" % exc, True))
    if erg is not None and (ausfall or erfolg is None):
        # Luecke > 48 h (oder nur Fehlversuche bisher): nur mit geschriebener Zeile "nachgeholt", sonst bleibt
        # sie offen. Allererster Lauf (keine fruehere Zeile) und Erfolg: keine Warnung.
        try:
            ursache = _letzter_fehlversuch(protokoll, erfolg)
        except (OSError, ValueError):
            ursache = None
        if erfolg is not None or ursache is not None:
            if geschrieben:
                text = ("WARNUNG: Zu-Hans-Lauf hatte %d h keine Zaehlzeile, jetzt nachgeholt" % luecke
                        if erfolg is not None else
                        "WARNUNG: Zu-Hans-Lauf hatte bisher keine Zaehlzeile, jetzt nachgeholt")
                # Wert 200 Zeichen: Quelle Code-Review #5140; Folge: der Rest steht weiter im Protokoll.
                kurz = (ursache or "").strip().splitlines()[:1]
                if kurz and kurz[0]:
                    text += " (letzter Fehlversuch: %s)" % kurz[0][:200]
                zeilen.insert(0, (text, True))
            else:
                zeilen.insert(0, ausfall)
    if erg is not None:
        zeilen.append(("Zu-Hans: %d Halte, durchgewinkt %d-%d, geaendert %d, offen %d" % (
            erg["N"], erg["a"], erg["a"] + erg["u"], erg["b"], erg["o"]), False))
    return zeilen


def _zaehlen_main(a):
    t0 = time.monotonic()
    try:
        erg = zaehlen(seit=a.seit, korrektur=a.korrektur)
    except NichtMessbar as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2
    sp = zz.spannen(erg)
    print("Zaehlung seit %s bis %s: N=%d a=%d b=%d u=%d o=%d ub=%d Mehrfach-Antworten=%d" % (
        erg["seit"], erg["mess_ende"], erg["N"], erg["a"], erg["b"], erg["u"], erg["o"], erg["ub"],
        erg["mehrfach"]))
    print("durchgewinkt, ueber alle Halte: %s" % zz._spanne_text(sp["durchgewinkt"]))
    print("offen, ueber alle Halte: %s" % zz._spanne_text(sp["offen"]))
    print("durchgewinkt, je beantworteten Halt: %s" % zz._spanne_text(sp["je_beantwortet"]))
    code = 0
    if a.bericht:
        md, js, fa = zz.schreibe_ablage(erg, a.bericht)
        maengel = zz.pruefe_bericht(md.read_text(encoding="utf-8")) + zz.pruefe_ablage(a.bericht, erg)
        for m in maengel:
            print(m, file=sys.stderr)
        code = 2 if maengel else 0
        print("Ablage: %s, %s, %s" % (md, js, fa))
    print("Dauer: %.1f s" % (time.monotonic() - t0))
    return code


def _stunden_main(a):
    """`--stunden`: JSONL je Zeile `{"woche","grund","stunden","faelle","offen"}` auf stdout (und in `--bericht`);
    Zusammenfassung und Dauer auf stderr. Jede Abfrage-Obergrenze (`lies_verlauf`: SEITEN_MAX Seiten, fehlende
    Nachlese) wirft NichtMessbar: dann steht "unvollstaendig" auf stderr, Exit 2 und keine gekuerzte Zahl."""
    t0 = time.monotonic()
    try:
        erg = stunden(seit=a.seit)
    except NichtMessbar as exc:
        print("%s - unvollstaendig, keine gekuerzte Zahl" % exc, file=sys.stderr)
        return 2
    except ValueError as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2
    zeilen = erg["zeilen"]
    text = "".join(json.dumps(z, ensure_ascii=False) + "\n" for z in zeilen)
    if a.bericht:
        p = Path(a.bericht)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        print("Ablage: %s (%d Zeilen)" % (p, len(zeilen)), file=sys.stderr)
    sys.stdout.write(text)
    summe = {}
    for z in zeilen:
        summe[z["grund"]] = round(summe.get(z["grund"], 0.0) + z["stunden"], zz.STUNDEN_RUNDUNG)
    print("Wartestunden seit %s bis %s: Halte=%d, Zeilen=%d, Summe je Grund: %s" % (
        erg["seit"], erg["mess_ende"], erg["halte"], len(zeilen),
        ", ".join("%s=%.2f h" % (g, summe.get(g, 0.0)) for g in zz.STUNDEN_GRUENDE)), file=sys.stderr)
    print("Dauer: %.1f s" % (time.monotonic() - t0), file=sys.stderr)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--zaehlen", action="store_true", help="Zaehlung aus dem Kommentar-Verlauf (nur lesen)")
    ap.add_argument("--stunden", action="store_true", help="Wartestunden je Woche und Grund als JSONL (nur lesen)")
    ap.add_argument("--seit", metavar="ISO", help="Messbeginn fuer --zaehlen und --stunden (Vorgabe: %s)" % zz.MESSBEGINN)
    ap.add_argument("--bericht", metavar="DATEI", help="mit --zaehlen: Bericht, .json und faelle_<Datum>.jsonl; "
                                                    "mit --stunden: JSONL-Datei")
    ap.add_argument("--korrektur", metavar="FAELLE", help="faelle_<Datum>.jsonl mit hans_korrektur (mit --zaehlen)")
    a = ap.parse_args(argv)
    if a.zaehlen and a.stunden:
        ap.error("--zaehlen und --stunden gehen nicht zusammen")
    if not a.zaehlen and not a.stunden:
        ap.error("--zaehlen oder --stunden fehlt (--seit und --bericht gehoeren dazu, --korrektur zu --zaehlen)")
    if a.stunden and a.korrektur:
        ap.error("--korrektur gehoert zu --zaehlen, nicht zu --stunden")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if a.stunden:
        return _stunden_main(a)
    return _zaehlen_main(a)

if __name__ == "__main__":
    sys.exit(main())
