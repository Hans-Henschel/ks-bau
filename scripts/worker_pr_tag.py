#!/usr/bin/env python3
"""Worker-Routine `pr-tag` (SYS-WORKER-01 W4): die am Vortag in `main` gelandeten PRs, nach Ticket gruppiert.

Holt mit EINER Anfrage (`gh pr list --state merged --base main`) die gemergten PRs des Tages, prueft das Fenster
in Python nach, ordnet jedem PR eine Ticket-Nummer zu (erste `#<n>` im Titel, sonst `ticket/<n>-` im Zweig, sonst
"ohne Ticket") und schlaegt je verschiedener Ticket-Nummer den Titel nach (`gh issue view <n> --json title,state`).
Das Skript liest nur: kein `gh`-Schreibaufruf, keine Datei, kein Commit, kein Push, kein Loeschen.

Aufruf: python scripts/worker_pr_tag.py [--tag JJJJ-MM-TT] [--json] [--nur-pruefen]
Standard-Tag = gestern nach Ortszeit des Rechners. Fenster = dieser ganze Kalendertag in Ortszeit, 00:00 bis zum
Folgetag 00:00 (halboffen). `--nur-pruefen` wird angenommen und aendert nichts (das Skript liest ohnehin nur).
Exit 0 = Lauf durchgelaufen (auch mit Warnungen oder null PRs); Exit 1 nur bei Lauf-Fehler (`gh` fehlt, `pr list`
scheitert, unerwartete Ausnahme) mit Text auf stderr - kein Wiederholen, kein Ersatzweg, kein Teilergebnis.
Mit --json genau ein JSON-Objekt auf stdout; `geraeumt`, `uebersprungen`, `melden` bleiben immer leer (ein
Tagesbericht verlangt von Hans nie eine Handlung).
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ticket_sitzung as ts

# Hoechstzahl PRs je Tag = 100 (angefragt wird 101, um ein Ueberlaufen zu erkennen).
# Quelle: gemessen 9 bis 56 gemergte PRs je Tag (2026-11-08 bis 2026-11-13); der gh-Standard 30 haette still gekuerzt.
# Konsequenz: mehr als 100 -> auf 100 gekuerzt, genau eine Warnung WARNUNG_KUERZUNG, kein Seitenblaettern.
PR_HOECHSTZAHL = 100
WARNUNG_KUERZUNG = "mehr als 100 PRs am Tag, Liste gekürzt"
# Fenster = ganzer Kalendertag in Ortszeit (Vorgabe Hans: "PRs vom letzten Tag"); ganze Tage statt "24 Stunden",
# damit zwei Laeufe weder ueberlappen noch Luecken lassen. Keine Stoppuhr ueber GH_ZEITLIMIT von ticket_sitzung hinaus.
TICKET_IM_TITEL = re.compile(r"#(\d+)")
TICKET_IM_ZWEIG = re.compile(r"ticket/(\d+)-")
PR_FELDER = "number,title,mergedAt,headRefName,labels,author"


def fenster(tag):
    """(Anfang, Ende) des Kalendertags in Ortszeit, mit UTC-Offset des jeweiligen Tages (Zeitumstellung richtig)."""
    anfang = datetime.datetime(tag.year, tag.month, tag.day).astimezone()
    folge = tag + datetime.timedelta(days=1)
    ende = datetime.datetime(folge.year, folge.month, folge.day).astimezone()
    return anfang, ende


def _zeit(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def ticket_nummer(pr):
    treffer = TICKET_IM_TITEL.search(pr.get("title") or "") or TICKET_IM_ZWEIG.search(pr.get("headRefName") or "")
    return int(treffer.group(1)) if treffer else None


def slug(titel):
    return re.sub(r"^\s*Ticket\s*#\d+\s*:?\s*", "", titel or "").strip() or (titel or "")


def holen(tag):
    """Eine `pr list`-Anfrage; Fehler (SystemExit aus ts._gh, unbrauchbare Antwort) werden zu RuntimeError."""
    anfang, ende = fenster(tag)
    suche = "merged:%s..%s" % (anfang.isoformat(timespec="seconds"), ende.isoformat(timespec="seconds"))
    try:
        roh = ts._gh("pr", "list", "--repo", ts.TICKET_REPO, "--state", "merged", "--base", "main", "--limit", str(PR_HOECHSTZAHL + 1),
                     "--search", suche, "--json", PR_FELDER)
    except SystemExit as exc:
        raise RuntimeError(str(exc.code)) from exc
    try:
        liste = json.loads(roh)
    except ValueError as exc:
        raise RuntimeError("gh pr list: unbrauchbare Antwort (%s)" % exc) from exc
    if not isinstance(liste, list):
        raise RuntimeError("gh pr list: Antwort ist keine Liste")
    imfenster = [p for p in liste if anfang <= _zeit(p["mergedAt"]) < ende]    # Absicherung der Suche an den Raendern
    imfenster.sort(key=lambda p: (p["mergedAt"], p["number"]))
    return imfenster, len(liste)


def ticket_info(nr):
    """(titel, zustand, fehler): ein gh-Fehler ist hier nur eine Warnung (Nebenangabe), nie ein Abbruch."""
    try:
        daten = json.loads(ts._gh("issue", "view", str(nr), "--json", "title,state"))
    except SystemExit as exc:
        return None, "", str(exc.code)
    except ValueError as exc:
        return None, "", "gh issue view: unbrauchbare Antwort (%s)" % exc
    if not isinstance(daten, dict) or not isinstance(daten.get("title"), str):
        return None, "", "gh issue view: keine Titelangabe"
    return daten["title"], daten.get("state") or "", ""


def lauf(tag, nur_pruefen):
    bericht = {"routine": "pr-tag", "tag": tag.isoformat(), "nur_pruefen": nur_pruefen, "prs": [], "tickets": [],
               "geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": [], "eingeschraenkt": []}
    prs, roh_anzahl = holen(tag)
    # W11-Fix Beispiel 14: die vorhandene Abrufgrenze vor dem Datumsfilter pruefen.
    if roh_anzahl >= PR_HOECHSTZAHL + 1 or len(prs) > PR_HOECHSTZAHL:
        bericht["eingeschraenkt"].append({"quelle": "gh", "grund": "Abrufgrenze erreicht",
            "auswirkung": "%d PRs angefragt, weitere Tages-PRs können fehlen" % (PR_HOECHSTZAHL + 1)})
    if len(prs) > PR_HOECHSTZAHL:
        prs = prs[:PR_HOECHSTZAHL]
        bericht["warnungen"].append({"text": WARNUNG_KUERZUNG})
    gruppen = {}
    for p in prs:
        nr = ticket_nummer(p)
        bericht["prs"].append({"nr": p["number"], "titel": p["title"], "ticket": nr, "merged_at": p["mergedAt"],
                               "labels": [l.get("name") for l in (p.get("labels") or []) if isinstance(l, dict)]})
        gruppen.setdefault(nr, []).append(p)
    for nr in sorted(gruppen, key=lambda n: (n is None, n or 0)):
        titel, zustand = None, ""
        if nr is not None:
            titel, zustand, fehler = ticket_info(nr)
            if titel is None:
                bericht["warnungen"].append({"text": "Ticket #%s: Titel nicht nachgeschlagen (%s)" % (nr, fehler)})
        if titel is None:
            titel = slug(gruppen[nr][0]["title"]) if nr is not None else "ohne Ticket"
        bericht["tickets"].append({"ticket": nr, "titel": titel, "zustand": zustand,
                                   "prs": [p["number"] for p in gruppen[nr]]})
    return bericht


def klartext(b):
    zeilen = ["PR-Tag %s%s: %d PRs, %d Gruppen" % (b["tag"], " (nur pruefen)" if b["nur_pruefen"] else "",
                                                  len(b["prs"]), len(b["tickets"]))]
    for t in b["tickets"]:
        kopf = "#%s" % t["ticket"] if t["ticket"] is not None else "ohne Ticket"
        zeilen.append("%s %s%s: PRs %s" % (kopf, t["titel"], " [%s]" % t["zustand"] if t["zustand"] else "",
                                          ", ".join("#%s" % n for n in t["prs"])))
    for w in b["warnungen"]:
        zeilen.append("WARNUNG: %s" % w["text"])
    return "\n".join(zeilen)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tag", help="Tag JJJJ-MM-TT (Standard: gestern, Ortszeit)")
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="angenommen, aendert nichts (Skript liest nur)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    try:
        tag = datetime.date.fromisoformat(args.tag) if args.tag else datetime.date.today() - datetime.timedelta(days=1)
    except ValueError:
        print("FEHLER: --tag muss JJJJ-MM-TT sein: %r" % args.tag, file=sys.stderr)
        return 1
    try:
        bericht = lauf(tag, args.nur_pruefen)
    except (RuntimeError, OSError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1
    except SystemExit as exc:                 # Systemgrenze gh: nie am Lauf-Ende durchreichen
        print("FEHLER: %s" % exc.code, file=sys.stderr)
        return 1
    except Exception as exc:     # Lauf-Grenze: unerwartete Ausnahme endet laut mit Exit 1, nie mit falschem Bericht
        print("FEHLER: unerwartete Ausnahme %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print(json.dumps(bericht, ensure_ascii=True) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    sys.exit(main())
