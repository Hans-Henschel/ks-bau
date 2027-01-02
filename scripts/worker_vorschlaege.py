#!/usr/bin/env python3
"""Worker-Routine `vorschlaege` (SYS-WORKER-01 W2-E2): Vorschlaege sammeln und Material bereitlegen.

Das feste Skript tut alles Feste und urteilt nie:
  1. Sammeln (Entscheid a): alle offenen Wurzel-Tickets mit Unter-Tickets (`gh issue list --state open`,
     Eintrag ohne `parent`); je Wurzel LESEND `ticket_sitzung._lage_baum_gesammelt` und
     `ticket_sitzung._angebote_sammeln`. Von den drei Angebots-Arten zaehlen nur `schließen` und `öffnen`;
     `abräumen` gehoert zu W1 und wird verworfen. Die Merk-Datei des Mini-Hooks (#1851) wird nie aufgerufen.
  2. Nach dem Sammeln einmal die PRs aller Vorschlags-Tickets lesen. Material je Vorschlag (Entscheid b):
     ein Block mit Titel, Marken, Ticket-Text, Kommentaren, PRs, Baum-Liste
     (`#nr · Zustand · Titel`) und drei Hinweis-Zeilen. Gekuerzt wird nur mit Kennzeichnung: das Skript schreibt
     "vollstaendig" bzw. "GEKÜRZT (nur ja oder unklar)" in die erste Zeile des Blocks.
  3. Pruefsumme (Entscheid e): SHA-256 ueber das GANZE bewertete Material vor jeder Kuerzung (ohne das
     heutige Datum). Der Starter bildet daraus den Wiederholungsschluessel `(nr, art, pruefsumme)`.
  4. Fehler laut: ein `gh`-Fehler an einem Ticket oder an einer Wurzel ist eine WARNUNG im Ergebnis; dieser
     Vorschlag wird nicht bewertet und kommt am naechsten Lauf wieder; die uebrigen Wurzeln laufen weiter.
     Faellt eine der Listen aus (alle Tickets, PRs der Vorschlags-Tickets), gibt es kein Material: Exit 1.

Aufruf: python scripts/worker_vorschlaege.py [--json] [--nur-pruefen]
`--nur-pruefen` ist ohne Wirkung (das Skript liest nur); es wird angenommen, damit der Starter beide
Routinen gleich ruft. Exit 0 = Lauf durchgelaufen (auch mit Warnungen); Exit 1 = Lauf-Fehler mit Text auf
stderr. Mit --json genau ein JSON-Objekt auf stdout (`vorschlaege`, `melden` (immer leer: das Urteil faellt
im Starter), `warnungen`).

Das Skript haengt an den beiden privaten Funktionen von `ticket_sitzung`; `tests/test_worker_vorschlaege.py`
ruft beide mit einem Test-Baum auf und bricht, wenn sich ihre Form aendert. `ticket_sitzung.py` bleibt unberuehrt.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ticket_sitzung as ts

ROUTINE = "vorschlaege"
ART_SCHLIESSEN, ART_OEFFNEN = ts.ANGEBOT_SCHLIESSEN, ts.ANGEBOT_OEFFNEN
ARTEN = (ART_SCHLIESSEN, ART_OEFFNEN)

# --- Grenzwerte des Materials (Pipeline-Werte im Bauplan SYS-WORKER-01, Zeilen "W2: ...") -----------------
# Ticket-Text je Vorschlag: 6000 Zeichen. Quelle: Messung W2-E1 an 44 Vorschlags-Tickets (Maximum 4277,
# 90. Perzentil 1536). Folge: darueber gekuerzt mit Vermerk, der Block gilt als GEKUERZT (nie `nein`).
TEXT_MAX = 6000
# Kommentare: neueste zuerst bis 9000 Zeichen je Block (Quelle: Messung Runde 2, deckt 42 von 44 Tickets
# vollstaendig; die runde Zahl ist Bauch: 95. Perzentil 8162 plus Luft), je Kommentar bis 3000 Zeichen
# (laengster gemessener Einzelkommentar 2774). Folge: Weggelassenes oder Gekuerztes macht den Block GEKUERZT.
KOM_BUDGET = 9000
KOM_EINZEL = 3000
# PRs: bis 5 plus Gesamtzahl (Quelle: Messung, #495 hat 9 gemergte PRs; sonst Bauch).
# Offene zuerst, je Zustandsgruppe die neuesten je Repo reihum (B'7.7: kein Repo verdraengen).
# Mehr als 5 macht den Block GEKUERZT.
PR_MAX = 5
# Baum-Liste: bis 60 Zeilen `#nr · Zustand · Titel` (Quelle: Messung Runde 2, groesster Baum #903 mit 55
# Zeilen, kein Baum ueber 60). Mehr als 60 macht den Block GEKUERZT.
GESCHW_MAX = 60
# Stichwoerter der Hinweis-Zeile (iii): aus den Texten der Fehlfaelle der Messung (Plan W2-E2 Punkt 3).
# Nur Lesehilfe, nicht vollstaendig, nie ein Filter.
STICHWOERTER = ("Sitzung #", "Kein eigener Ordner", "nach W", "wartet auf", "Voraussetzung",
                "Teil-Landung", "Als Nächstes", "Messung offen", "Wartet auf Hans")
# Hinweis (iii): hoechstens 15 Treffer-Zeilen je Block, je Zeile bis 200 Zeichen. Quelle: Bauch (so lief die
# Messung der Probe 3/4); nur Lesehilfe. Die Pruefsumme enthaelt die Zeilen so, wie das Modell sie sieht.
HINWEIS_TREFFER_MAX = 15
HINWEIS_ZEILE_MAX = 200

# --- Pruefliste der Gegenprobe (Plan W2-E3, Entscheid c) -------------------------------------------------
# `nein` braucht eine Kennung aus der Liste der Art; `unklar`: Ö4 bzw. S5 oder Block reicht nicht.
NEIN_KENNUNGEN = {ART_OEFFNEN: ("Ö1", "Ö2", "Ö3"), ART_SCHLIESSEN: ("S1", "S2", "S3", "S4")}
# Kennungen, deren `nein` an Zeit oder am Zustand eines ANDEREN Tickets haengt (Treue-Luecke L1): sie
# kommen nicht ins Merkmal und werden bei jedem Lauf neu bewertet.
FREMDZUSTAND_KENNUNGEN = ("Ö1", "Ö2", "Ö3", "S4")

_OEFFNEN_NEIN = (
    "Mindestens ein Gegengrund trifft zu. Pruefliste (Kennung angeben): "
    "Ö1 Steht im Ticket-Text oder in den letzten Kommentaren ein Vorgaenger (nach W…, wartet auf …, "
    "Voraussetzung) und ist dieser nach Baum-Liste oder #nr-Hinweis noch offen? "
    "Ö2 Nennt der Text einen Start- oder Beginn-Termin, der nach heute liegt (Hinweis (ii))? Ein Review-, "
    "Prüf- oder Verfallsdatum ist KEIN Starttermin. "
    "Ö3 Sagt der Text, dass die Arbeit in einer anderen Sitzung laeuft (Kein eigener Ordner, Sitzung #…)? "
    "Der Satz 'Startet nur auf Hans' Wort' oder 'wartet auf Start durch Hans' ist KEIN Gegengrund. "
    "Nur mit woertlichem Beleg aus der Lage, sonst unklar.")
_OEFFNEN_UNKLAR = ("Ö4: Der Text verlangt eine noch offene Hans-Entscheidung als Voraussetzung, oder der "
                   "Block reicht nicht aus, um einen Gegengrund sicher zu belegen oder auszuschliessen.")
_OEFFNEN_JA = ("Der Vorschlag stimmt: Ticket jetzt starten ist richtig. Kein Gegengrund Ö1 bis Ö4 trifft zu; "
               "dass das Ticket erst auf Hans' Wort startet, ist kein Gegengrund. Findest du keinen "
               "woertlichen Beleg fuer einen Gegengrund, ist ja richtig.")
_SCHLIESSEN_NEIN = (
    "Mindestens ein Gegengrund trifft zu. Pruefliste (Kennung angeben): "
    "S1 Teil-Landung: Ticket nennt mehrere Etappen oder Beispiele und der letzte Stand sagt, nur ein Teil "
    "ist gelandet. "
    "S2 Offener Hans-Entscheid: im letzten Stand-Kommentar steht 'Wartet auf Hans' mit Inhalt ausser "
    "'Nichts', oder Hans schrieb, das Ticket bleibe offen. "
    "S3 Im letzten Stand-Kommentar steht ein Abschnitt 'Als Naechstes' oder 'Offen' mit Inhalt. "
    "S4 Offene Messung: 'Messung offen', ein Ablese-Termin in der Zukunft, 'ruht'. "
    "Ausnahme nur für die Marker-Zeile 'Prüftermin bei Routine prueftermin: <Plan-Pfad> · <JJJJ-MM-TT>': "
    "Sie hält das Ticket nur dann nicht offen, wenn der Skript-Nachweis 'Prüftermin-Marker freigegeben' "
    "der Schließ-Gegenprobe alle acht E2-Bedingungen bestätigt. Gesperrter oder fehlender Nachweis "
    "gibt nichts frei; andere offene Messungen bleiben S4. "
    "Nur mit woertlichem Beleg aus der Lage, sonst unklar.")
_SCHLIESSEN_UNKLAR = ("S5: Ein Abschluss-Stand fehlt ganz (PR gemergt, aber kein Kommentar, der 'nichts "
                      "Offenes' sagt), oder der Block reicht nicht aus, um einen Gegengrund sicher zu "
                      "belegen oder auszuschliessen.")
_SCHLIESSEN_JA = ("Der Vorschlag stimmt: Ticket schliessen und archivieren ist richtig. Keiner von S1 bis "
                  "S5 trifft zu; der letzte Stand sagt, dass nichts Offenes bei Hans liegt ('Wartet auf "
                  "Hans: Nichts') und keine Etappe offen ist. Findest du keinen woertlichen Beleg fuer "
                  "einen Gegengrund, ist ja richtig.")


def kriterien(art):
    """Kriterium-Saetze je erlaubtem Wert fuer die Classifier-Frage dieser Art (Plan W2-E2b Punkt 2)."""
    if art == ART_OEFFNEN:
        return {"ja": _OEFFNEN_JA, "nein": _OEFFNEN_NEIN, "unklar": _OEFFNEN_UNKLAR}
    if art == ART_SCHLIESSEN:
        return {"ja": _SCHLIESSEN_JA, "nein": _SCHLIESSEN_NEIN, "unklar": _SCHLIESSEN_UNKLAR}
    raise ValueError("unbekannte Art %r" % (art,))


# --------------------------------------------------------------------------- #
# gh-Naht (alles ueber ticket_sitzung._gh: eine Stelle, in Tests ersetzbar)
# --------------------------------------------------------------------------- #
def _gh_json(*args):
    """`gh` lesen und als JSON parsen; Fehler enden als SystemExit mit Text (Aufrufer entscheidet)."""
    return ts._lage_gh_json(*args)


def _exit_text(exc):
    return exc.code if isinstance(exc.code, str) else "Abbruch (Exit %s)" % exc.code


def wurzeln_lesen():
    """Offene Wurzel-Tickets MIT Unter-Tickets, aufsteigend. Weg wie `cmd_lage` ohne Nummer."""
    liste = _gh_json("issue", "list", "--state", "open", "--limit", str(ts.LAGE_TICKET_LIMIT),
                     "--json", "number,title,labels,parent,subIssuesSummary")
    if not isinstance(liste, list):
        raise RuntimeError("`gh issue list --state open` lieferte keine Liste")
    if len(liste) >= ts.LAGE_TICKET_LIMIT:
        raise RuntimeError("`gh issue list --state open` lieferte genau %d Tickets (LAGE_TICKET_LIMIT) - "
                           "die Liste kann abgeschnitten sein" % ts.LAGE_TICKET_LIMIT)
    wurzeln = []
    for t in liste:
        if not isinstance(t, dict) or not isinstance(t.get("number"), int):
            raise RuntimeError("`gh issue list`-Eintrag nicht lesbar: %r" % (t,))
        if t.get("parent"):
            continue
        gesamt, _offen = ts._summe(t.get("subIssuesSummary"))
        if gesamt > 0:
            wurzeln.append(t["number"])
    return sorted(wurzeln)


def alle_tickets_lesen():
    """{nr: (Titel, Zustand OPEN|CLOSED)} aus EINEM Sammel-Abruf (alle Zustaende)."""
    alle = _gh_json("issue", "list", "--state", "all", "--limit", str(ts.LAGE_ALLE_LIMIT),
                    "--json", "number,title,state")
    if not isinstance(alle, list):
        raise RuntimeError("`gh issue list --state all` lieferte keine Liste")
    if len(alle) >= ts.LAGE_ALLE_LIMIT:
        raise RuntimeError("`gh issue list --state all` lieferte genau %d Tickets (LAGE_ALLE_LIMIT) - "
                           "die Liste kann abgeschnitten sein" % ts.LAGE_ALLE_LIMIT)
    return {int(t["number"]): (t.get("title") or "", t.get("state") or "") for t in alle}


def ticket_lesen(nr):
    """(Ticket-Daten | None, Fehlertext). Ein gh-Fehler wird zum Text, nie zum Abbruch."""
    try:
        d = _gh_json("issue", "view", str(nr), "--json", "title,body,comments,labels,updatedAt,state")
    except SystemExit as exc:
        return None, _exit_text(exc)
    if not isinstance(d, dict) or not isinstance(d.get("comments"), list):
        return None, "gh issue view #%s: unbrauchbare Antwort" % nr
    return d, ""


# --------------------------------------------------------------------------- #
# Material (reine Funktionen)
# --------------------------------------------------------------------------- #
def _kuerzen(text, grenze):
    """(Text, gekuerzt?) - gekuerzt wird nur mit Vermerk."""
    if len(text) <= grenze:
        return text, False
    return text[:grenze] + "\n[gekürzt, %d Zeichen fehlen]" % (len(text) - grenze), True


def _ohne_bilanz(c):
    """Kommentartext ohne die Bilanz unter dem Abschluss-Stand (AB-1): Erzaehltes ist kein offener Halt."""
    import wartet_marke
    return wartet_marke.bilanz_abtrennen(c.get("body") or "")[0]


def _kommentar_text(c):
    login = (c.get("author") or {}).get("login") or "?"
    text, gek = _kuerzen(_ohne_bilanz(c), KOM_EINZEL)
    return "%s (%s):\n%s" % (c.get("createdAt", "?"), login, text), gek


def _zustand_wort(state):
    return "offen" if state == "OPEN" else "geschlossen"


def baum_zeilen(eintraege, titel_von):
    """Baum-Liste (Tiefensuche, Reihenfolge der Lage-Eintraege) als `#nr · Zustand · Titel`."""
    return ["#%s · %s · %s" % (e["nr"], _zustand_wort(e.get("zustand")),
                               titel_von.get(int(e["nr"]), ("", ""))[0]) for e in eintraege]


def hinweise(nr, text, heute_iso, zustand_von):
    """Drei Hinweis-Zeilen des Skripts (Plan W2-E2 Punkt 3): Lesehilfe, keine Urteile."""
    nrs = sorted(set(int(x) for x in re.findall(r"#(\d+)\b", text)) - {int(nr)})
    h1 = "; ".join("#%d %s" % (x, _zustand_wort(zustand_von[x]) if x in zustand_von else "Zustand unbekannt")
                   for x in nrs) or "keine"
    h2 = ", ".join(sorted(set(x for x in re.findall(r"\d{4}-\d{2}-\d{2}", text) if x > heute_iso))) or "keine"
    treffer = []
    for zeile in text.splitlines():
        for s in STICHWOERTER:
            if s in zeile:
                treffer.append("[%s] %s" % (s, zeile.strip()[:HINWEIS_ZEILE_MAX]))
                break
    h3 = "\n".join(treffer[:HINWEIS_TREFFER_MAX]) or "keine Treffer"
    return h1, h2, h3


def block_bauen(nr, art, ticket, prs_ticket, baum, zustand_von, heute):
    """Der Material-Block eines Vorschlags. Rueckgabe: dict(block, gekuerzt, pruefsumme, titel).

    `ticket`: gh-Ticket-Daten; `prs_ticket`: PRs mit `ticket/<nr>-`-Zweig (beliebig viele);
    `baum`: Baum-Zeilen `#nr · Zustand · Titel` (alle, vor der Kuerzung); `zustand_von`: {nr: OPEN|CLOSED};
    `heute`: `datetime.date`.
    """
    heute_iso = heute.isoformat()
    body = ticket.get("body") or ""
    alle = ticket.get("comments") or []
    marken = sorted(l["name"] for l in ticket.get("labels") or [] if isinstance(l, dict) and "name" in l)

    # Kommentare: neueste zuerst bis zum Budget, im Block in zeitlicher Reihenfolge.
    gezeigt, rest, gek_kom = [], KOM_BUDGET, False
    for c in reversed(alle):
        t, gek = _kommentar_text(c)
        if len(t) > rest:
            break
        gezeigt.append(t)
        rest -= len(t)
        gek_kom = gek_kom or gek
    gezeigt.reverse()
    weg = len(alle) - len(gezeigt)

    text_gezeigt, gek_text = _kuerzen(body, TEXT_MAX)
    # Nummern sind nur innerhalb eines Repos vergleichbar. Pro Zustandsgruppe
    # erst Rang 0 jedes Repos, dann Rang 1 usw.; offene PRs haben Vorrang.
    raenge, gewichtet = {}, []
    for p in sorted(prs_ticket, key=lambda p: (p["state"] != "OPEN", p["repo"], -int(p["number"]))):
        gruppe = (p["state"] != "OPEN", p["repo"])
        rang = raenge.get(gruppe, 0)
        raenge[gruppe] = rang + 1
        gewichtet.append(((gruppe[0], rang, p["repo"], -int(p["number"])), p))
    prs_sortiert = [p for _, p in sorted(gewichtet, key=lambda eintrag: eintrag[0])]
    pr_zeile = "; ".join("%s #%d %s %s" % (p["repo"].split("/")[-1], p["number"],
                                           p["state"], p["headRefName"])
                         for p in prs_sortiert[:PR_MAX]) or "keine"
    gek_pr = len(prs_sortiert) > PR_MAX
    if gek_pr:
        pr_zeile += " (+%d ältere nicht gezeigt)" % (len(prs_sortiert) - PR_MAX)
    gek_baum = len(baum) > GESCHW_MAX

    gekuerzt = weg > 0 or gek_kom or gek_text or gek_pr or gek_baum

    gezeigt_text = body + "\n" + "\n".join(
        _ohne_bilanz(c) for c in alle[len(alle) - len(gezeigt):])
    h1, h2, h3 = hinweise(nr, gezeigt_text, heute_iso, zustand_von)

    marker_hinweis = ""
    if art == ART_SCHLIESSEN:
        import schliessen_gegenprobe as gp
        inhaltlich = gp._inhaltlich(gp._lesen(ticket))
        if inhaltlich and "Prüftermin bei Routine" in inhaltlich[-1]:
            _, grund, frei = gp.prueftermin_marker(inhaltlich[-1], nr)
            marker_hinweis = ("Schließ-Gegenprobe: Prüftermin-Marker freigegeben (alle acht E2-Bedingungen)"
                              if frei else "Schließ-Gegenprobe: Prüftermin-Marker gesperrt: " + grund)

    kopf = "=== VORSCHLAG #%s · Art: %s · %s ===" % (
        nr, art, "GEKÜRZT (nur ja oder unklar)" if gekuerzt else "vollständig")
    teile = [
        kopf,
        "Titel: %s\nZustand: %s · Marken: %s · zuletzt geändert: %s · heute: %s" % (
            ticket.get("title", ""), ticket.get("state", ""), ", ".join(marken), ticket.get("updatedAt", ""),
            heute_iso),
        "Ticket-Text:\n" + text_gezeigt,
        "Kommentare (gezeigt %d von %d%s):\n%s" % (
            len(gezeigt), len(alle), "; %d ältere nicht gezeigt" % weg if weg else "",
            "\n---\n".join(gezeigt) if gezeigt else "keine"),
        "PRs des Tickets: " + pr_zeile,
        "Baum-Liste (%d Zeilen%s):\n%s" % (
            len(baum), ", nur die ersten %d" % GESCHW_MAX if gek_baum else "", "\n".join(baum[:GESCHW_MAX])),
        "Hinweise des Skripts (keine Urteile):\n(i) #nr im Text mit Zustand: %s\n(ii) Daten nach heute: %s\n"
        "(iii) Stichwort-Treffer:\n%s" % (h1, h2, h3),
        "=== ENDE VORSCHLAG #%s ===" % nr,
    ]
    if marker_hinweis:
        teile.insert(-1, marker_hinweis)
    hinweis_summe = (h1, h2, h3, marker_hinweis) if marker_hinweis else (h1, h2, h3)
    return {"block": "\n".join(teile), "gekuerzt": gekuerzt, "titel": ticket.get("title", ""),
            "pruefsumme": pruefsumme(ticket, marken, alle, prs_sortiert, baum, hinweis_summe,
                                     kuerzung=(weg, gek_kom, gek_text, gek_pr, gek_baum, 0))}


def pruefsumme(ticket, marken, kommentare, prs_ticket, baum, hinweis_zeilen, kuerzung=()):
    """SHA-256 ueber das ganze bewertete Material in fester Reihenfolge, VOR jeder Kuerzung.

    Titel, Marken, Ticket-Text, alle Kommentare (Id, Text), PR-Liste (Repo, Nummer, Zustand, Zweig), Baum-Liste und die
    drei Hinweis-Zeilen. Nicht enthalten: das heutige Datum (sonst aendert sich der Schluessel taeglich;
    Daten nach heute stehen ueber Hinweis (ii) trotzdem in der Summe) und `updatedAt`.
    Dazu die Kuerzungs-Marken des Blocks (weggelassene Kommentare, Kommentar/Text gekuerzt, mehr als 5 PRs,
    Baum ueber 60; sechstes Glied fest 0, frueher PR-Such-Kappe): wechselt ein Block auf GEKUERZT
    (oder zurueck), gilt das Material als geaendert und wird neu bewertet; ein altes `nein` bleibt nicht stehen.
    """
    material = [
        ticket.get("title") or "", list(marken), ticket.get("body") or "",
        [[c.get("id") or "", c.get("body") or "", (c.get("author") or {}).get("login") or "",
          c.get("createdAt") or "", ] for c in kommentare],
        sorted([p["repo"], int(p["number"]), p["state"], p["headRefName"]] for p in prs_ticket),
        list(baum), list(hinweis_zeilen), [int(x) for x in kuerzung]]
    roh = json.dumps(material, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Lauf
# --------------------------------------------------------------------------- #
def lauf(nur_pruefen=False, heute=None, basis_pfad=None):
    heute = heute or datetime.date.today()
    bericht = {"routine": ROUTINE, "stand": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
               "nur_pruefen": bool(nur_pruefen), "heute": heute.isoformat(), "wurzeln": 0,
               "vorschlaege": [], "melden": [], "warnungen": [], "eingeschraenkt": []}
    basis_pfad = Path(basis_pfad or os.environ.get("KS_TICKET_WORKTREES") or ts.STANDARD_BASIS).resolve()
    wurzeln = wurzeln_lesen()
    bericht["wurzeln"] = len(wurzeln)
    alle = alle_tickets_lesen()
    zustand_von = {nr: z for nr, (_t, z) in alle.items()}
    gesammelt = []
    ausgefallen = {}                       # nr -> Grund; unter mehreren Wurzeln nur einmal
    for wurzel in wurzeln:
        eintraege = []
        ausfaelle = []
        try:
            ts._lage_baum_gesammelt(str(wurzel), eintraege)
            angebote = ts._angebote_sammeln(eintraege, basis_pfad, ausfaelle=ausfaelle)
        except SystemExit as exc:          # abgeschnittene Liste, Zyklus, Form: laut, naechste Wurzel
            bericht["eingeschraenkt"].append({"quelle": "Wurzel #%s" % wurzel, "grund": _exit_text(exc),
                                            "auswirkung": "Wurzel nicht gesammelt"})
            bericht["warnungen"].append({"nr": wurzel, "text": "Wurzel #%s nicht gesammelt: %s"
                                                               % (wurzel, _exit_text(exc))})
            continue
        ausgefallen.update(ausfaelle)
        baum = baum_zeilen(eintraege, alle)
        for art in ARTEN:                  # `abräumen` gehoert zu W1 und wird verworfen
            for nr in sorted(angebote.get(art, []), key=int):
                gesammelt.append((nr, art, wurzel, baum))
    bericht["ausgefallen"] = sorted(int(nr) for nr in ausgefallen)     # der Starter behaelt ihren Merker-Eintrag
    for nr, grund in sorted(ausgefallen.items(), key=lambda x: int(x[0])):
        bericht["eingeschraenkt"].append({"quelle": "Ticket #%s" % nr, "grund": grund,
                                        "auswirkung": "kein Vorschlag"})
        bericht["warnungen"].append({"nr": int(nr), "text": grund})
    prs = ts._lage_prs_der_tickets([nr for nr, _, _, _ in gesammelt])
    for nr, art, wurzel, baum in gesammelt:
        ticket, fehler = ticket_lesen(nr)
        if ticket is None:
            bericht["ausgefallen"].append(int(nr))
            bericht["eingeschraenkt"].append({"quelle": "Ticket #%s" % nr, "grund": fehler,
                                            "auswirkung": "Vorschlag nicht beurteilt"})
            bericht["warnungen"].append({"nr": int(nr), "text": fehler})
            continue
        prs_ticket = [p for p in prs if p["headRefName"].startswith("ticket/%s-" % nr)]
        b = block_bauen(nr, art, ticket, prs_ticket, baum, zustand_von, heute)
        bericht["vorschlaege"].append({
            "nr": int(nr), "art": art, "wurzel": wurzel, "titel": b["titel"],
            "gekuerzt": b["gekuerzt"], "pruefsumme": b["pruefsumme"], "block": b["block"]})
    bericht["vorschlaege"].sort(key=lambda v: (v["nr"], v["art"]))
    return bericht


def klartext(b):
    n_s = sum(1 for v in b["vorschlaege"] if v["art"] == ART_SCHLIESSEN)
    n_o = sum(1 for v in b["vorschlaege"] if v["art"] == ART_OEFFNEN)
    zeilen = ["Vorschlaege%s: %d Wurzeln mit Unter-Tickets, %d Vorschlaege (schliessen %d, oeffnen %d), "
              "Stand %s" % (" (nur pruefen)" if b["nur_pruefen"] else "", b["wurzeln"], len(b["vorschlaege"]),
                            n_s, n_o, b["heute"])]
    for v in b["vorschlaege"]:
        zeilen.append("Vorschlag: #%s %s %s - %s [%s, Pruefsumme %s, Block %d Zeichen]" % (
            v["nr"], v["art"], "GEKUERZT" if v["gekuerzt"] else "vollstaendig", v["titel"],
            "Baum #%s" % v["wurzel"], v["pruefsumme"][:12], len(v["block"])))
    for w in b["warnungen"]:
        zeilen.append("WARNUNG: #%s %s" % (w["nr"], w["text"]))
    return "\n".join(zeilen)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="ohne Wirkung (das Skript liest nur)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    try:
        bericht = lauf(args.nur_pruefen)
    except (RuntimeError, OSError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1
    except SystemExit as exc:           # gh-Ausfall bei einer Gesamt-Liste: kein Material, laut
        print("FEHLER: %s" % _exit_text(exc), file=sys.stderr)
        return 1
    except Exception as exc:     # Lauf-Grenze: unerwartete Ausnahme endet laut mit Exit 1, nie mit falschem Bericht
        print("FEHLER: unerwartete Ausnahme %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print(json.dumps(bericht, ensure_ascii=True) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    sys.exit(main())
