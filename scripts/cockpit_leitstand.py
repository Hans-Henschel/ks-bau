"""SYS-COCKPIT-01 W18 E1: Quelle `leitstand` (Initiativen, Wartet-Aufteilung, gearbeitete Tickets).

Nur lesende `gh api`-Abrufe über `cockpit_quellen.aufruf` (verborgenes Fenster, Quellgrenze). Jeder Takt ist
ein Voll-Lauf ohne Zwischenspeicher. „Wartet“ kommt aus der Wartende-Hülle desselben Sammler-Laufs, nie aus einem zweiten Abruf.
Die private Schwerpunkt-Datei liegt auf dem Zweig `leitstand` des Ticket-Repos.
"""
import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

import abnahme_seite
import cockpit_quellen as cq
from wartet_marke import LABEL_GRENZE

# Hans (7 Tage) und Entwurf (neun gleitende Wochen); Folge: Älteres wird nicht gezählt.
TAGE, WOCHEN = 7, 9
ZONE = ZoneInfo("Europe/Berlin")
# Größte Seite einer GitHub-Verbindung; Folge: mehr Einträge kosten weitere Seiten, keine Obergrenze.
SEITE = 100
# ⚠ BAUCH (heute höchstens 9 je Ticket); Folge: mehr ist ein lauter Quellfehler, nie abgeschnitten.
# Marken: `LABEL_GRENZE` aus wartet_marke, gleiche Folge.
BLOCKIERT_GRENZE = 50
# GitHub erlaubt höchstens 100 Unter-Tickets je Ticket; Folge: eine Fortsetzung ist ein lauter Fehler.
UNTER_GRENZE = 100
# 20 Eltern-Tickets je `nodes`-Abruf (Messlauf zum Plan); Folge: mehr Initiativen = mehr Abrufe.
PAKET = 20
# GitHub-Grenze: höchstens 8 Ebenen Unter-Tickets; Folge: ein längerer Eltern-Weg ist ein lauter Fehler.
EBENEN = 8
# Entwurfs-Datenweg; Folge: ein Suchwort trifft nur den Textanfang.
TEXT_ZEICHEN = 400
# Plan W18: höchstens fünf Abrufe gleichzeitig; Folge: weitere warten.
PARALLEL = 5
DATEI = "schwerpunkte.json"
ZWEIG = "leitstand"

_OFFEN = """query($owner: String!, $repo: String!, $c: String) {
  repository(owner: $owner, name: $repo) {
    issues(states:OPEN, first: %d, after: $c) {
      totalCount pageInfo { hasNextPage endCursor }
      nodes { id number title body createdAt updatedAt parent { number } subIssuesSummary { total }
        labels(first: %d) { totalCount nodes { name } }
        blockedBy(first: %d) { totalCount nodes { number state } } }
    }
  }
}""" % (SEITE, LABEL_GRENZE, BLOCKIERT_GRENZE)
_ZU = """query($owner: String!, $repo: String!, $c: String, $seit: DateTime!) {
  repository(owner: $owner, name: $repo) {
    issues(states:CLOSED, first: %d, after: $c, filterBy: {since: $seit}) {
      pageInfo { hasNextPage endCursor }
      nodes { number parent { number } }
    }
  }
}""" % SEITE
_PRS = """query($owner: String!, $repo: String!, $c: String) {
  repository(owner: $owner, name: $repo) {
    pullRequests(states: MERGED, baseRefName: "main", first: %d, after: $c, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes { number headRefName mergedAt updatedAt }
    }
  }
}""" % SEITE
_UNTER = """query($ids: [ID!]!) {
  nodes(ids: $ids) { ... on Issue { number
    subIssues(first: %d) { totalCount pageInfo { hasNextPage } nodes { number title state closedAt } } } }
}""" % UNTER_GRENZE
# W18 E4: alle Abnahme-Seiten in einem Abruf (1 GraphQL-Punkt). Ab rund 500 KB kürzt GitHub und meldet
# `isTruncated` (Messung zum Plan); Folge: diese eine Datei ist unlesbar, die anderen bleiben.
_ABNAHME = """query($owner: String!, $repo: String!) {
  repository(owner: $owner, name: $repo) {
    object(expression: "%s:") {
      ... on Tree { entries { name type object { ... on Blob { byteSize isTruncated isBinary text } } } }
    }
  }
}""" % abnahme_seite.ZWEIG
# Eigenes Zeitlimit nur für diesen Zusatz-Abruf. ⚠ BAUCH: er dauert sonst wenige Sekunden, ein ganzer Lauf
# dauerte live höchstens 26 s; der Sammler beendet die Quelle nach `ZEITGRENZE_S` (120 s, cockpit_erzeuger).
# Folge: nach 30 s ist jede Abnahme-Seite unbekannt, die übrige Quelle bleibt.
ABNAHME_ZEITGRENZE_S = 30
_ABNAHME_DATEI = re.compile(r"^(\d+)\.md$")
_ZWEIG_NUMMER = re.compile(r"^ticket/(\d+)(?:-|$)")
_MANAGER = re.compile(r"\(Projekt-Manager\)|\(Manager\)|Projekt-Manager")
_PLANER = re.compile(r"\((?:Projekt-)?Planer\)")


# ---------------------------------------------------------------- Abrufe

def _graphql(query, felder, **grenze):
    """`grenze`: `timeout=` für diesen Abruf; ohne gilt das Zeitlimit von `cq.aufruf`."""
    antwort = json.loads(cq.aufruf(["gh", "api", "graphql", *felder, "-f", "query=" + query], **grenze))
    if antwort.get("errors"):
        raise ValueError("leitstand: GraphQL-Fehler: " + str(antwort["errors"]))
    return antwort["data"]


def _seiten(query, repo, verbindung, *, variablen=(), fertig=None):
    """Alle Seiten einer Repo-Verbindung; `fertig(nodes)` beendet das Blättern am Fensteranfang."""
    owner, name = repo.split("/")
    cursor = None
    while True:
        felder = ["-F", "owner=" + owner, "-F", "repo=" + name, *variablen]
        if cursor is not None:
            felder += ["-f", "c=" + cursor]
        seite = _graphql(query, felder)["repository"][verbindung]
        yield seite
        info = seite["pageInfo"]
        if not info["hasNextPage"] or (fertig is not None and fertig(seite["nodes"])):
            return
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise ValueError(f"leitstand: {verbindung}: Seiten unvollständig (kein neuer Cursor)")
        cursor = info["endCursor"]


def _vollstaendig(verbindung, grenze, was):
    if verbindung["totalCount"] > grenze or len(verbindung["nodes"]) != verbindung["totalCount"]:
        raise ValueError(f"leitstand: {was} unvollständig (Grenze {grenze})")
    return verbindung["nodes"]


def offene_lesen(repo):
    offen, gesamt = {}, None
    for seite in _seiten(_OFFEN, repo, "issues"):
        gesamt = seite["totalCount"] if gesamt is None else gesamt
        if seite["totalCount"] != gesamt:
            raise ValueError("leitstand: Ticket-Liste unvollständig: Gesamtzahl während Abruf geändert")
        for t in seite["nodes"]:
            nr = t["number"]
            offen[nr] = {
                "id": t["id"], "nr": nr, "titel": t["title"], "text": t["body"] or "",
                "angelegt": t["createdAt"], "geaendert": t["updatedAt"],
                "eltern": t["parent"]["number"] if t["parent"] else None,
                "kinder": t["subIssuesSummary"]["total"],
                "marken": [m["name"] for m in _vollstaendig(t["labels"], LABEL_GRENZE, f"Marken von #{nr}")],
                "blockiert_von": [b["number"] for b in _vollstaendig(
                    t["blockedBy"], BLOCKIERT_GRENZE, f"blockedBy von #{nr}") if b["state"] == "OPEN"]}
    if len(offen) != gesamt:
        raise ValueError("leitstand: Ticket-Liste unvollständig: Gesamtzahl stimmt nicht")
    return offen


def geschlossene_lesen(repo, seit):
    """{nr: Eltern-Nummer oder None} der seit `seit` geänderten geschlossenen Tickets."""
    return {t["number"]: t["parent"]["number"] if t["parent"] else None
            for seite in _seiten(_ZU, repo, "issues", variablen=("-f", "seit=" + seit))
            for t in seite["nodes"]}


def prs_lesen(repo, ab):
    """Gelandete PRs nach Änderungszeit; Ende, sobald eine Seite vor `ab` endet (mergedAt <= updatedAt)."""
    def fertig(nodes):
        return bool(nodes) and _zeit(nodes[-1]["updatedAt"]) < ab

    prs = {p["number"]: p for seite in _seiten(_PRS, repo, "pullRequests", fertig=fertig)
           for p in seite["nodes"]}
    return list(prs.values())


def unter_lesen(ids):
    """{Eltern-Nummer: direkte Unter-Tickets}."""
    unter = {}
    for i in range(0, len(ids), PAKET):
        felder = [teil for kennung in ids[i:i + PAKET] for teil in ("-f", "ids[]=" + kennung)]
        for knoten in _graphql(_UNTER, felder)["nodes"]:
            verbindung = knoten["subIssues"]
            if verbindung["pageInfo"]["hasNextPage"]:
                raise ValueError(f"leitstand: Unter-Tickets von #{knoten['number']} unvollständig "
                                 f"(Grenze {UNTER_GRENZE})")
            unter[knoten["number"]] = _vollstaendig(verbindung, UNTER_GRENZE,
                                                    f"Unter-Tickets von #{knoten['number']}")
    return unter


def _nur_fehlende(exc, nummern):
    """Antwort eines `gh`-Fehllaufs, wenn einzig angefragte Nummern fehlen; sonst der Fehler selbst."""
    try:
        antwort = json.loads(exc.output or "")
    except json.JSONDecodeError:
        raise exc
    erlaubt = [["repository", f"t{n}"] for n in nummern]
    fehler = antwort.get("errors")
    if not fehler or any(f.get("type") != "NOT_FOUND" or f.get("path") not in erlaubt for f in fehler):
        raise exc
    return antwort


def eltern_lesen(repo, nummern):
    """{nr: Eltern-Nummer oder None} gezielt per Nummer; nicht mehr vorhandene Tickets fehlen darin."""
    owner, name = repo.split("/")
    eltern = {}
    # SEITE Nummern (Aliase) je Abruf; Folge: mehr Nummern kosten weitere Abrufe, keine wird ausgelassen.
    for i in range(0, len(nummern), SEITE):
        paket = nummern[i:i + SEITE]
        tickets = " ".join(f"t{n}: issue(number: {n}) {{ parent {{ number }} }}" for n in paket)
        query = ("query($owner: String!, $repo: String!) { repository(owner: $owner, name: $repo) { "
                 + tickets + " } }")
        try:
            antwort = json.loads(cq.aufruf(["gh", "api", "graphql", "-F", "owner=" + owner, "-F", "repo=" + name,
                                            "-f", "query=" + query]))
        except subprocess.CalledProcessError as exc:
            antwort = _nur_fehlende(exc, paket)
        for n in paket:
            ticket = antwort["data"]["repository"][f"t{n}"]
            if ticket is not None:
                eltern[n] = ticket["parent"]["number"] if ticket["parent"] else None
    return eltern


def vorfahren_nachlesen(repo, nummern, eltern, initiativen):
    """Lücken auf den Eltern-Wegen von `nummern` füllen (ergänzt `eltern`), Ebene für Ebene."""
    gefragt = set()
    # Höchstens EBENEN Runden (GitHub-Grenze); Folge: was dann fehlt, bleibt „außerhalb“ mit Hinweis.
    for _ in range(EBENEN):
        luecken = {zurechnen(nr, eltern, initiativen)[1] for nr in nummern} - gefragt - {None}
        if not luecken:
            return
        eltern.update(eltern_lesen(repo, sorted(luecken)))
        gefragt |= luecken


# ---------------------------------------------------------------- Schwerpunkt-Datei

def _nummern(wert, ort):
    if type(wert) is not list or any(type(n) is not int or n <= 0 for n in wert):
        raise ValueError(ort + ": Liste von Ticketnummern erwartet")
    return wert


def _felder(wert, erwartet, ort):
    if type(wert) is not dict:
        raise ValueError(ort + ": Objekt erwartet")
    fehlt, fremd = sorted(erwartet - wert.keys()), sorted(wert.keys() - erwartet)
    if fehlt or fremd:
        raise ValueError(f"{ort}: Feld fehlt: {fehlt}; unbekanntes Feld: {fremd}")


def _ohne_doppelte(paare):
    namen = [k for k, _ in paare]
    if len(set(namen)) != len(namen):
        raise ValueError("Schlüssel doppelt: " + ", ".join(sorted({k for k in namen if namen.count(k) > 1})))
    return dict(paare)


def datei_pruefen(text):
    """Form der Schwerpunkt-Datei; ValueError nennt den Fehler im Wortlaut."""
    try:
        d = json.loads(text, object_pairs_hook=_ohne_doppelte)
    except json.JSONDecodeError as exc:
        raise ValueError(f"kein gültiges JSON: {exc}") from exc
    _felder(d, {"schema", "delegator", "schwerpunkte", "bereiche", "ausblenden", "zusaetzlich"}, "Datei")
    if type(d["schema"]) is not int or d["schema"] != 1:
        raise ValueError("schema: 1 erwartet")
    if type(d["delegator"]) is not int or d["delegator"] <= 0:
        raise ValueError("delegator: Ticketnummer erwartet")
    if type(d["schwerpunkte"]) is not list:
        raise ValueError("schwerpunkte: Liste erwartet")
    namen = set()
    for i, s in enumerate(d["schwerpunkte"]):
        ort = f"schwerpunkte[{i}]"
        _felder(s, {"name", "gewicht", "direkt", "rand"}, ort)
        if type(s["name"]) is not str or not s["name"].strip():
            raise ValueError(ort + ".name: Text erwartet")
        if s["name"] in namen:
            raise ValueError(ort + ".name: Name doppelt: " + s["name"])
        namen.add(s["name"])
        if type(s["gewicht"]) not in (int, float) or not 0 <= s["gewicht"] <= 100:
            raise ValueError(ort + ".gewicht: Zahl von 0 bis 100 erwartet")
        _nummern(s["direkt"], ort + ".direkt")
        _nummern(s["rand"], ort + ".rand")
    if type(d["bereiche"]) is not dict:
        raise ValueError("bereiche: Objekt erwartet")
    for name, liste in d["bereiche"].items():
        _nummern(liste, "bereiche." + name)
    _nummern(d["ausblenden"], "ausblenden")
    _nummern(d["zusaetzlich"], "zusaetzlich")
    return d


def datei_lesen(repo):
    """(Inhalt oder None, Fehlertext oder None). Netzfehler gehen an den Aufrufer (Quelle ausgefallen)."""
    try:
        roh = cq.aufruf(["gh", "api", f"repos/{repo}/contents/{DATEI}?ref={ZWEIG}"])
    except subprocess.CalledProcessError as exc:
        if "HTTP 404" not in (exc.stderr or ""):
            raise
        return None, f"{DATEI}: Datei oder Zweig `{ZWEIG}` fehlt (404)"
    antwort = json.loads(roh)
    # Die contents-API liefert ab 1 MB keinen Inhalt (encoding "none").
    if type(antwort) is not dict or antwort.get("encoding") != "base64":
        return None, f"{DATEI}: kein Inhalt geliefert (keine Datei oder über 1 MB)"
    try:
        return datei_pruefen(base64.b64decode(antwort["content"]).decode("utf-8-sig")), None
    except (ValueError, binascii.Error) as exc:
        return None, f"{DATEI}: {exc}"


def datei_hinweise(datei, offen):
    """Unbekannte oder geschlossene Nummern und doppelte Bereichs-Zuordnung: Hinweis, kein Fehler."""
    if datei is None:
        return []
    listen = [("delegator", [datei["delegator"]]), ("ausblenden", datei["ausblenden"]),
              ("zusaetzlich", datei["zusaetzlich"])]
    listen += [(f"schwerpunkte „{s['name']}“.{art}", s[art])
               for s in datei["schwerpunkte"] for art in ("direkt", "rand")]
    listen += [(f"bereiche „{name}“", liste) for name, liste in datei["bereiche"].items()]
    hinweise = [f"{ort}: #{nr} ist nicht offen oder unbekannt" for ort, liste in listen
                for nr in liste if nr not in offen]
    zugeordnet = [nr for liste in datei["bereiche"].values() for nr in set(liste)]
    hinweise += [f"bereiche: #{nr} steht in mehreren Bereichen, der erste gilt"
                 for nr in sorted({n for n in zugeordnet if zugeordnet.count(n) > 1})]
    return hinweise


# ---------------------------------------------------------------- Abnahme-Seiten (W18 E4)

def abnahme_lesen(repo):
    """{Initiativ-Nummer: Blob} der Dateien `<nr>.md`; None, wenn der Zweig fehlt."""
    owner, name = repo.split("/")
    try:
        baum = _graphql(_ABNAHME, ["-F", "owner=" + owner, "-F", "repo=" + name],
                        timeout=ABNAHME_ZEITGRENZE_S)["repository"]["object"]
        if baum is None:
            return None
        treffer = ((_ABNAHME_DATEI.match(e["name"]), e) for e in baum["entries"] if e["type"] == "blob")
        return {int(m[1]): {feld: e["object"][feld] for feld in ("byteSize", "isTruncated", "isBinary", "text")}
                for m, e in treffer if m}
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"leitstand: Abnahme-Abruf: unerwartete Antwort ({type(exc).__name__}: {exc})") from exc


def abnahme_versuchen(repo):
    """(Ergebnis von `abnahme_lesen`, None) oder ({}, Grund): der Zusatz-Abruf lässt die Quelle stehen.

    Gefangen werden nur die Fehlerarten des Abrufs: `gh`-Fehllauf (CalledProcessError), Zeitlimit
    (TimeoutExpired), GraphQL-Fehler, kein JSON und unerwartete Antwort (ValueError). Alles andere bricht durch."""
    try:
        return abnahme_lesen(repo), None
    except subprocess.CalledProcessError as exc:
        return {}, (exc.stderr or "").strip() or f"gh Exit {exc.returncode}"
    except subprocess.TimeoutExpired as exc:
        return {}, f"Zeitlimit {exc.timeout} s überschritten"
    except ValueError as exc:
        return {}, str(exc)


# Die Rücknahme der Maskierungen aus `abnahme_seite`, je nach Stelle (`zelle`, `absatz`, `name_bereinigen`).
def _aus_name(text):
    return text.replace("&lt;", "<")


def _aus_zelle(text):
    return re.sub(r"\\([\\|])", r"\1", _aus_name(text))


def _aus_absatz(text):
    rest = text[1:]
    if text.startswith("\\") and (rest.startswith(("#", "|", ">")) or rest == abnahme_seite.ABSTAND):
        text = rest
    return _aus_name(text)


def _aus_wort(text):
    return _aus_name(re.sub(r"^\*\*(.*?)\*\*", r"\1", text))


def abnahme_aufbereiten(nr, blob, markdown):
    """Anzeige-Daten der Datei `<nr>.md` oder {"fehler": Wortlaut}; nie geratene oder halbe Bereiche."""
    try:
        if blob["isTruncated"]:
            raise ValueError("von GitHub gekürzt (Datei zu groß)")
        if blob["isBinary"] or blob["text"] is None or len(blob["text"].encode("utf-8")) != blob["byteSize"]:
            raise ValueError("kein UTF-8-Text")
        seite = abnahme_seite.einlesen(blob["text"])
        if seite.nr != nr:
            raise ValueError(f"die Kopfzeile nennt #{seite.nr}")
        if any(z.zeit.utcoffset() is None for b in seite.bereiche for z in b.zeilen):
            raise ValueError("Zeile mit Zeit ohne Zone")
    except (ValueError, abnahme_seite.Fehler) as exc:
        return {"fehler": f"{nr}.md: {exc}"}

    def zeile(z):
        b = seite.bilanzen[z.nr] if z.zustand in abnahme_seite.MIT_BILANZ else None
        return {"nr": z.nr, "titel": _aus_name(z.titel), "zustand": z.zustand, "satz": _aus_zelle(z.satz),
                "ziel": _aus_zelle(z.ziel), "zeit": z.zeit.isoformat(),
                "bilanz": None if b is None else {"bloecke": cq._ticket_bloecke(b.text, markdown),
                                                  "zeit": b.zeit, "url": b.url, "wort": _aus_wort(b.wort)}}

    return {"kopf": _aus_absatz(seite.kopf),
            "bereiche": [{"name": _aus_name(b.name), "text": _aus_absatz(b.text),
                          "zeilen": [zeile(z) for z in b.zeilen]} for b in seite.bereiche]}


# ---------------------------------------------------------------- Rechenteile

def _zeit(iso):
    zeit = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if zeit.utcoffset() is None:
        raise ValueError("leitstand: Zeit ohne Zone: " + iso)
    return zeit


def _tag(iso):
    return _zeit(iso).astimezone(ZONE).date()


def rolle(t):
    if "rolle:planer" in t["marken"] or _PLANER.search(t["titel"]):
        return "Planer"
    return "Manager" if _MANAGER.search(t["titel"]) else "Ticket"


def initiativen_waehlen(offen, datei):
    """Initiativ-Regel des Plans, Zweige (1) bis (4); ohne gültige Datei gilt nur (1)."""
    delegator, aus, dazu = None, set(), set()
    if datei is not None:
        delegator, aus = datei["delegator"], set(datei["ausblenden"])
        dazu = set(datei["zusaetzlich"]).union(*(s["direkt"] + s["rand"] for s in datei["schwerpunkte"]))
    wahl = set()
    for nr, t in offen.items():
        wurzel = t["eltern"] not in offen
        if ((wurzel and (t["kinder"] > 0 or rolle(t) != "Ticket"))
                or (delegator is not None and t["eltern"] == delegator) or nr in dazu):
            wahl.add(nr)
    return wahl - aus - {delegator}


def eltern_karte(offen, geschlossen, unter):
    """{Ticket: Eltern-Nummer oder None} aus den Listen; der offene Stand geht vor."""
    eltern = dict(geschlossen)
    eltern.update({k["number"]: nr for nr, kinder in unter.items() for k in kinder})
    eltern.update({nr: t["eltern"] for nr, t in offen.items()})
    return eltern


def zurechnen(nr, eltern, initiativen):
    """(nächste Initiative auf dem Eltern-Weg oder None, erste unbekannte Nummer auf dem Weg oder None)."""
    knoten = nr
    for _ in range(EBENEN + 1):
        if knoten in initiativen:
            return knoten, None
        if knoten not in eltern:
            return None, knoten
        knoten = eltern[knoten]
        if knoten is None:
            return None, None
    raise ValueError(f"leitstand: Eltern-Weg von #{nr} länger als {EBENEN} Ebenen")


def arbeit(prs, heute):
    """({Ticket: Berliner Tage mit Landung}, Anzahl PRs ohne Ticketnummer je Fenster)."""
    tage, ohne = {}, {"tage7": 0, "wochen9": 0}
    for p in prs:
        tag = _tag(p["mergedAt"])
        alter = (heute - tag).days
        if not 0 <= alter < 7 * WOCHEN:
            continue
        treffer = _ZWEIG_NUMMER.match(p["headRefName"])
        if treffer:
            tage.setdefault(int(treffer.group(1)), set()).add(tag)
            continue
        ohne["wochen9"] += 1
        ohne["tage7"] += alter < TAGE
    return tage, ohne


def verlauf(nummern, tage, heute):
    """Sieben Tagesfelder und neun gleitende Wochen: verschiedene Tickets, nie PRs."""
    sieben = [heute - timedelta(days=TAGE - 1 - i) for i in range(TAGE)]
    felder = []
    for tag in sieben:
        nrs = sorted(n for n in nummern if tag in tage.get(n, ()))
        felder.append({"d": tag.isoformat(), "n": len(nrs), "nrs": nrs})
    wochen = []
    for i in range(WOCHEN):
        bis = heute - timedelta(days=7 * (WOCHEN - 1 - i))
        von = bis - timedelta(days=6)
        wochen.append({"von": von.isoformat(), "bis": bis.isoformat(),
                       "n": sum(any(von <= t <= bis for t in tage.get(n, ())) for n in nummern)})
    return {"tage7": felder, "wochen9": wochen}


def wartende_lesen(pfad):
    """({nr: "frage"|"marke"} oder None, Grund). Unbekannt ist nie 0 und nie ein alter Stand."""
    if pfad is None:
        return None, "keine Wartende-Hülle dieses Laufs"
    try:
        h = json.loads(Path(pfad).read_text(encoding="utf-8"))
        if h["quelle"] != "wartende" or h["schema"] != 1:
            raise ValueError("unpassende Wartende-Hülle")
        if h["zustand"] != "ok":
            raise ValueError("Quelle wartende ausgefallen: " + h["fehler"]["text"])
        status = {}
        for e in h["daten"]["eintraege"]:
            if "frage_echt" not in e:
                raise ValueError("Wartende-Eintrag ohne frage_echt")
            status[e["nr"]] = "marke" if e["frage_echt"] is None else "frage"
        if len(status) != len(h["daten"]["eintraege"]):
            raise ValueError("Wartende-Eintrag doppelt")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, str(exc)
    return status, None


def _anzahl(anzahl):
    return f"{anzahl} Ticket" + ("" if anzahl == 1 else "s")


def bauen(offen, geschlossen, unter, prs, datei, wartende, heute, *, abnahme=(), abnahme_fehler=None):
    """Reine Auswertung: gelesene Rohdaten -> `daten` der Quelle (ohne Netz).

    `abnahme`: {Nummer: Blob} aus `abnahme_lesen`, None = Zweig fehlt.
    `abnahme_fehler`: Grund, wenn der Abruf scheiterte; dann ist jede Abnahme-Seite unbekannt."""
    wahl = initiativen_waehlen(offen, datei)
    seiten = {} if abnahme is None else dict(abnahme)
    markdown = cq.markdown_leser() if seiten else None
    eingeordnet = set() if datei is None else set().union(
        *(s["direkt"] + s["rand"] for s in datei["schwerpunkte"]), *datei["bereiche"].values())
    eltern = eltern_karte(offen, geschlossen, unter)
    tage, ohne_nummer = arbeit(prs, heute)
    status, wartet_grund = wartende
    menge = {nr: set() for nr in wahl}
    aussen, unvollstaendig = set(), set()
    for nr in set(tage) | set(status or ()) | wahl:
        ziel, luecke = zurechnen(nr, eltern, wahl)
        (aussen if ziel is None else menge[ziel]).add(nr)
        if luecke is not None:
            unvollstaendig.add(nr)

    def zahl(nummern, art):
        return sum(status.get(n) == art for n in nummern)

    initiativen = []
    for nr in sorted(wahl):
        t = offen[nr]
        kinder = []
        for k in unter.get(nr, []):
            marken = offen[k["number"]]["marken"] if k["number"] in offen else []
            zu = k["state"] == "CLOSED"
            kinder.append({"nr": k["number"], "titel": k["title"], "zu": zu,
                           "zu_am": _tag(k["closedAt"]).isoformat() if zu else None,
                           "geparkt": "geparkt" in marken, "laeuft": "laeuft" in marken})
        fokus, bereich = {}, None
        if datei is not None:
            for s in datei["schwerpunkte"]:
                if nr in s["direkt"] or nr in s["rand"]:
                    fokus[s["name"]] = "direkt" if nr in s["direkt"] else "rand"
            bereich = next((name for name, liste in datei["bereiche"].items() if nr in liste), None)
        dringlichkeit = next((m.split(":", 1)[1] for m in t["marken"] if m.startswith("dringlichkeit:")), None)
        initiativen.append({
            "nr": nr, "titel": t["titel"], "text": " ".join(t["text"].split())[:TEXT_ZEICHEN],
            "rolle": rolle(t), "eltern": t["eltern"], "bereich": bereich, "dringlichkeit": dringlichkeit,
            "fokus": fokus, "angelegt": t["angelegt"], "geaendert": t["geaendert"],
            "blockiert_von": t["blockiert_von"], "fertig": sum(k["zu"] for k in kinder), "gesamt": len(kinder),
            "geschlossen7": sum(k["zu"] and (heute - datetime.fromisoformat(k["zu_am"]).date()).days < TAGE
                                for k in kinder),
            "unter": kinder,
            "abnahme": {"fehler": abnahme_fehler} if abnahme_fehler is not None
                       else abnahme_aufbereiten(nr, seiten[nr], markdown) if nr in seiten else None,
            "wf": None if status is None else zahl(menge[nr], "frage"),
            "wm": None if status is None else zahl(menge[nr], "marke"),
            **verlauf(menge[nr], tage, heute)})

    wartet = None
    if status is not None:
        wartet = {"anzahl": len(status), "frage": zahl(status, "frage"), "marke": zahl(status, "marke"),
                  "aussen_frage": zahl(aussen, "frage"), "aussen_marke": zahl(aussen, "marke"),
                  "alle": {str(nr): status[nr] for nr in sorted(status)}}
    hinweise = []
    betroffen = unvollstaendig & (set(tage) | set(status or ()))
    if betroffen:
        hinweise.append(f"Eltern-Weg nicht vollständig lesbar: {_anzahl(len(betroffen))}, als außerhalb gezählt")
    if abnahme is None:
        hinweise.append(f"Zweig `{abnahme_seite.ZWEIG}` fehlt: keine Abnahme-Seiten")
    if abnahme_fehler is not None:
        hinweise.append(f"Abnahme-Seiten unbekannt, Abruf gescheitert: {abnahme_fehler}")
    hinweise += [f"Abnahme-Seite {nr}.md: #{nr} ist keine Initiative im Leitstand" for nr in sorted(set(seiten) - wahl)]
    # Ohne gültige Datei ist keine Initiative eingeordnet: dann gibt es keinen Hinweis.
    neu = [] if datei is None else [{"nr": nr, "titel": offen[nr]["titel"]} for nr in sorted(wahl - eingeordnet)]
    return {"nicht_eingeordnet": neu, "stand_tag": heute.isoformat(), "offen_gesamt": len(offen),
            "schwerpunkte": [] if datei is None else [
                {"name": s["name"], "gewicht": s["gewicht"]} for s in datei["schwerpunkte"]],
            "initiativen": initiativen, "wartet": wartet, "wartet_grund": wartet_grund,
            "ausserhalb": verlauf(aussen, tage, heute), "ohne_nummer": ohne_nummer, "hinweise": hinweise}


def lesen(*, ticket_repo, bau_repo, wartende_datei=None, jetzt=None):
    """Voll-Lauf: sechs unabhängige Abrufe, höchstens fünf gleichzeitig, fehlende Vorfahren nachlesen, Auswertung."""
    if jetzt is None:
        jetzt = datetime.now(timezone.utc)
    heute = jetzt.astimezone(ZONE).date()
    ab = datetime.combine(heute - timedelta(days=7 * WOCHEN - 1), time(), ZONE).astimezone(timezone.utc)
    wartende = wartende_lesen(wartende_datei)
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        datei_job = pool.submit(datei_lesen, ticket_repo)

        def offen_mit_unter():
            # Erst die Datei: sie bestimmt mit, welche Tickets Initiativen sind.
            datei = datei_job.result()[0]
            offen = offene_lesen(ticket_repo)
            ids = [offen[nr]["id"] for nr in sorted(initiativen_waehlen(offen, datei)) if offen[nr]["kinder"]]
            return offen, unter_lesen(ids)

        offen_job = pool.submit(offen_mit_unter)
        zu_job = pool.submit(geschlossene_lesen, ticket_repo, ab.strftime("%Y-%m-%dT%H:%M:%SZ"))
        pr_jobs = [pool.submit(prs_lesen, repo, ab) for repo in (ticket_repo, bau_repo)]
        abnahme_job = pool.submit(abnahme_versuchen, ticket_repo)
        datei, datei_fehler = datei_job.result()
        offen, unter = offen_job.result()
        prs = [p for job in pr_jobs for p in job.result()]
        geschlossen = zu_job.result()
        abnahme, abnahme_fehler = abnahme_job.result()
    # Das Fenster kennt nur zuletzt geänderte geschlossene Tickets: fehlende Eltern zählender Tickets nachlesen.
    eltern = eltern_karte(offen, geschlossen, unter)
    zaehlen = set(arbeit(prs, heute)[0]) | set(wartende[0] or ())
    vorfahren_nachlesen(ticket_repo, zaehlen, eltern, initiativen_waehlen(offen, datei))
    daten = bauen(offen, eltern, unter, prs, datei, wartende, heute, abnahme=abnahme, abnahme_fehler=abnahme_fehler)
    daten["datei"] = {"fehler": datei_fehler, "hinweise": datei_hinweise(datei, offen)}
    return daten
