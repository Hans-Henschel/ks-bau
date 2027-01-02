#!/usr/bin/env python3
"""tempo_ableitung — Tempo von KS messen und daraus Wiedervorlage-Abstände ableiten
(SYS-ZEITGEFUEHL-01 W-ZG-1, Ticket #1556).

Laien-Ebene: Das Werkzeug misst, wie schnell Tickets wirklich geschlossen werden, und
leitet daraus ab, wann ein Park wieder vorgelegt werden soll. Es liest nur (über `gh`),
schreibt nichts. Ohne ausreichende Daten oder bei einem `gh`-Fehler sagt es das laut
und liefert keine Zahl.

Technik-Ebene (Vertrag: archivierter Bauplan SYS-ZEITGEFUEHL-01, Technik):

    python scripts/tempo_ableitung.py [--heute JJJJ-MM-TT] messen
    python scripts/tempo_ableitung.py [--heute JJJJ-MM-TT] datum --von JJJJ-MM-TT
    python scripts/tempo_ableitung.py [--heute JJJJ-MM-TT] pruefen --datum JJJJ-MM-TT
    python scripts/tempo_ableitung.py [--heute JJJJ-MM-TT] stand [--seit JJJJ-MM-TT]

Festwerte: Fenster 28 Tage rollend vor dem Stichtag · Mindest-Stichprobe 100 geschlossene
Tickets · Quantil nearest rank (Rang = aufgerundet(0,8 * n)), Ergebnis auf ganze Tage
aufgerundet · Limits 1000 (Tickets) und 3000 (PRs); wird ein Limit erreicht, Exit 1.
Exit 0 = Ergebnis · 1 = keine Messbasis / gh-Fehler / Limit erreicht / Datenfehler · 2 = Aufruf.
Alle eigenen `gh`-Aufrufe laufen über `_gh_json`; Park-Tickets über
`park_wiedervorlage.gh_abruf_standard`.
"""

import argparse
import datetime
import json
import math
import os
import re
import statistics
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import park_wiedervorlage  # noqa: E402  (Leser des Review-Datums, unverändert)
from start_hilfe import verborgen_kwargs

FENSTER_TAGE = 28
MIN_STICHPROBE = 100
TICKET_LIMIT = 1000
PR_LIMIT = 3000
PARK_LIMIT = 200          # wie GH_LIMIT im Park-Leser
ZAEHLSTAND_ZIEL = 20
QUANTIL_STUFE = 80

_NEUTAKTUNG_PRAEFIX = "Neutaktung SYS-ZEITGEFUEHL-01"
_BEZUGSTAG_RE = re.compile(r"Bezugstag:\s*(\d{4}-\d{2}-\d{2})")


class Abbruch(Exception):
    """Laute Beendigung mit Exit 1 (keine Messbasis, gh-Fehler, Limit)."""


def _gh_json(args):
    """`gh <args>` ausführen, JSON-Antwort parsen. Jeder Fehler -> RuntimeError."""
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", **verborgen_kwargs())
    except OSError as exc:
        raise RuntimeError(f"gh nicht startbar ({exc})") from exc
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} Exit {p.returncode}: "
                           f"{(p.stderr or p.stdout).strip()}")
    try:
        return json.loads(p.stdout)
    except ValueError as exc:
        raise RuntimeError(f"gh-Antwort kein JSON ({exc})") from exc


def _abruf(args):
    """Wrapper: gh-Fehler laut als Abbruch, Antwort muss eine Liste sein."""
    try:
        daten = _gh_json(args)
        if not isinstance(daten, list):
            raise RuntimeError("gh-Antwort ist keine Liste")
        return list(daten)
    except RuntimeError as exc:
        raise Abbruch(f"gh-Fehler bei `gh {' '.join(args[:2])}`: {exc}") from exc


def _zeit(text):
    """ISO-Zeitstempel (UTC) -> datetime, sonst None."""
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _komma(x, stellen=2):
    return f"{x:.{stellen}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Abfragen
# ---------------------------------------------------------------------------
def _ticket_args(ab):
    return ["issue", "list", "--state", "closed", "--search", f"closed:>={ab.isoformat()}",
            "--limit", str(TICKET_LIMIT), "--json", "number,createdAt,closedAt"]


def _pr_args(ab):
    return ["pr", "list", "--state", "merged", "--search", f"merged:>={ab.isoformat()}",
            "--limit", str(PR_LIMIT), "--json", "mergedAt"]


def _befehl_text(args):
    return "gh " + " ".join(f'"{a}"' if a.startswith(("closed:", "merged:")) else a
                            for a in args)


def _tickets_holen(ab):
    tickets = _abruf(_ticket_args(ab))
    if len(tickets) >= TICKET_LIMIT:
        raise Abbruch(f"Limit erreicht ({TICKET_LIMIT} Tickets) - Abruf könnte "
                      "unvollständig sein, keine Rechnung auf abgeschnittenen Daten")
    return tickets


def _dauern(tickets, heute):
    """(Liste Durchlaufzeiten in Tagen, Zahl nicht lesbarer Tickets).

    Tickets, die nach dem Stichtag geschlossen wurden, gehören nicht ins Fenster."""
    dauern, unlesbar = [], 0
    for t in tickets:
        c, e = _zeit(t.get("createdAt")), _zeit(t.get("closedAt"))
        if c is None or e is None or e < c:
            unlesbar += 1
            continue
        if e.date() >= heute:      # Fenster = 28 Tage VOR dem Stichtag, Stichtag selbst nicht
            continue
        dauern.append((e - c).total_seconds() / 86400)
    return dauern, unlesbar


def _quantil(dauern):
    """nearest rank: (Rang, Rohwert in Tagen, ganze Tage aufgerundet)."""
    s = sorted(dauern)
    rang = -(-QUANTIL_STUFE * len(s) // 100)
    roh = s[rang - 1]
    return rang, roh, math.ceil(round(roh, 12))   # 12 Stellen: Gleitkomma-Rauschen weg, 1 µs bleibt


class Messung:
    def __init__(self, heute, tickets):
        self.heute = heute
        self.start = heute - datetime.timedelta(days=FENSTER_TAGE)
        self.dauern, self.unlesbar = _dauern(tickets, heute)
        self.n = len(self.dauern)
        if self.n < MIN_STICHPROBE:
            raise Abbruch(f"keine Messbasis: nur {self.n} lesbare geschlossene Tickets im "
                          f"Fenster {self.start.isoformat()} bis {heute.isoformat()} "
                          f"(Mindestens {MIN_STICHPROBE} nötig)")
        self.median = statistics.median(self.dauern)
        self.rang, self.roh, self.tage = _quantil(self.dauern)

    def herkunft(self):
        return (f"aus Median/Quantil der Durchlaufzeit, Stand {self.heute.isoformat()}, "
                f"Fenster {self.start.isoformat()} bis {self.heute.isoformat()} "
                f"({FENSTER_TAGE} Tage), n={self.n}")


def abstand_grenze(heute=None):
    """Öffentlicher Messer: (Tage, Herkunft); ohne Messbasis laut `Abbruch`."""
    if heute is None:
        heute = datetime.date.today()
    messung = Messung(heute, _tickets_holen(heute - datetime.timedelta(days=FENSTER_TAGE)))
    return messung.tage, messung.herkunft()


# ---------------------------------------------------------------------------
# Unterbefehle
# ---------------------------------------------------------------------------
def _cmd_messen(heute, _args):
    m = Messung(heute, _tickets_holen(heute - datetime.timedelta(days=FENSTER_TAGE)))
    pr_args = _pr_args(m.start)
    prs = _abruf(pr_args)
    if len(prs) >= PR_LIMIT:
        raise Abbruch(f"Limit erreicht ({PR_LIMIT} PRs) - Abruf könnte unvollständig sein")
    wochen = [0] * 5
    pr_unlesbar = 0
    for p in prs:
        z = _zeit(p.get("mergedAt"))
        if z is None:
            pr_unlesbar += 1
            continue
        if z.date() >= heute:
            continue
        idx = (z.date() - m.start).days // 7
        wochen[min(max(idx, 0), 4)] += 1
    print(f"Tempo-Messung · Stand {heute.isoformat()} · Fenster {m.start.isoformat()} "
          f"bis {heute.isoformat()} ({FENSTER_TAGE} Tage rollend)")
    print(f"Geschlossene Tickets im Fenster: n={m.n}"
          + (f" (nicht lesbar, ausgeschlossen: {m.unlesbar})" if m.unlesbar else ""))
    print(f"Median der Durchlaufzeit: {_komma(m.median)} Tage")
    print(f"{QUANTIL_STUFE} %-Quantil der Durchlaufzeit: {m.tage} Tage "
          f"(Rohwert {_komma(m.roh)} Tage, Rang {m.rang} von {m.n})")
    print("Quantil-Methode: nearest rank, Rang aufgerundet(0,8 mal n), Ergebnis auf "
          "ganze Tage aufgerundet")
    print("Gelandete Änderungen je Woche (gemergte PRs, Wochenblöcke ab Fenster-Start):")
    for i in range(4):
        v = m.start + datetime.timedelta(days=7 * i)
        b = v + datetime.timedelta(days=6)
        print(f"  Woche {i + 1} ({v.isoformat()} bis {b.isoformat()}): {wochen[i]}")
    if wochen[4]:
        rest = m.start + datetime.timedelta(days=FENSTER_TAGE)
        print(f"  Rest ab {rest.isoformat()}: {wochen[4]}")
    print(f"Gelandete Änderungen gesamt: {sum(wochen)}"
          + (f" (nicht lesbares mergedAt, nicht gezählt: {pr_unlesbar})" if pr_unlesbar else ""))
    print("Abfragen:")
    print("  " + _befehl_text(_ticket_args(m.start)))
    print("  " + _befehl_text(pr_args))
    return 0


def _cmd_datum(heute, args):
    m = Messung(heute, _tickets_holen(heute - datetime.timedelta(days=FENSTER_TAGE)))
    ziel = args.von + datetime.timedelta(days=m.tage)
    print(f"Vorgeschlagenes Datum: {ziel.isoformat()} (von {args.von.isoformat()} plus "
          f"{m.tage} Tage)")
    print(f"Herkunft: {m.herkunft()}; 80 %-Quantil {m.tage} Tage (Rohwert "
          f"{_komma(m.roh)}), Median {_komma(m.median)} Tage")
    return 0


def _cmd_pruefen(heute, args):
    m = Messung(heute, _tickets_holen(heute - datetime.timedelta(days=FENSTER_TAGE)))
    abstand = (args.datum - heute).days
    if abstand < 0:
        print(f"Datum {args.datum.isoformat()} liegt vor dem Stichtag {heute.isoformat()}; "
              "keine Prüfung möglich.")
        return 1
    if abstand > m.tage:
        print(f"zu weit: Abstand {abstand} Tage ab {heute.isoformat()} gegen abgeleiteten "
              f"Abstand {m.tage} Tage (spätestens {(heute + datetime.timedelta(days=m.tage)).isoformat()}).")
    else:
        print(f"passt: Abstand {abstand} Tage liegt innerhalb des abgeleiteten Abstands "
              f"{m.tage} Tage.")
    print(f"Herkunft: {m.herkunft()}")
    return 0


def _bezugstag(ticket_created, kommentare):
    """Bezugstag eines Parks: (date|None). Jüngster Neutaktungs-Kommentar, sonst createdAt."""
    neut = [k for k in (kommentare or [])
            if (k.get("body") or "").lstrip().startswith(_NEUTAKTUNG_PRAEFIX)]
    if neut:
        jung = max(neut, key=lambda k: str(k.get("createdAt") or ""))
        erste = (jung.get("body") or "").lstrip().splitlines()[0]
        mm = _BEZUGSTAG_RE.search(erste)
        if not mm:
            return None
        try:
            return datetime.date.fromisoformat(mm.group(1))
        except ValueError:
            return None
    z = _zeit(ticket_created)
    return z.date() if z else None


_BAUCH_MARKE_RE = re.compile("⚠️?\\s*BAUCH")


def _ist_bauch_marke(text):
    """True nur bei der ausdrücklichen Marke „⚠ BAUCH“ (U+26A0, optional U+FE0F,
    Leerraum, BAUCH); eine Verneinung wie „kein BAUCH“ zählt nicht."""
    return _BAUCH_MARKE_RE.search(text or "") is not None


def _bauch_in_kopfzeile(body):
    """True, wenn eine Zeile mit „Review-Datum“ (z. B. Kopfzeile `- **Review-Datum:** … (⚠ BAUCH)`)
    die ausdrückliche Marke trägt."""
    text = park_wiedervorlage._KOMMENTAR_RE.sub("", body or "")
    return any("review-datum" in z.lower() and _ist_bauch_marke(z) for z in text.splitlines())


def _park_abstaende():
    """(alle Abstände, Abstände ohne ⚠ BAUCH, Zahl ⚠ BAUCH, lesbar, nicht lesbar)."""
    try:
        parks = park_wiedervorlage.gh_abruf_standard()
    except park_wiedervorlage.GhFehler as exc:
        raise Abbruch(f"gh-Fehler beim Park-Leser: {exc}") from exc
    zweit = _abruf(["issue", "list", "--label", park_wiedervorlage.GH_MARKE, "--state",
                    "open", "--limit", str(PARK_LIMIT), "--json",
                    "number,createdAt,comments"])
    if len(zweit) >= PARK_LIMIT:
        raise Abbruch(f"Limit erreicht ({PARK_LIMIT} Park-Tickets) - Abruf könnte "
                      "unvollständig sein")
    je_nr = {t.get("number"): t for t in zweit}
    abstaende, ohne_bauch, bauch, unlesbar = [], [], 0, 0
    for t in parks:
        abschn = park_wiedervorlage._abschnitte(t.get("body"))
        art, review = park_wiedervorlage._github_review(abschn.get("review-datum", ""))
        zw = je_nr.get(t.get("number"))
        bezug = _bezugstag(zw.get("createdAt"), zw.get("comments")) if zw else None
        if art is not None or review is None or bezug is None:
            unlesbar += 1
            continue
        abstaende.append((review - bezug).days)
        if _ist_bauch_marke(abschn.get("review-datum", "")) or _bauch_in_kopfzeile(t.get("body")):
            bauch += 1
        else:
            ohne_bauch.append((review - bezug).days)
    return abstaende, ohne_bauch, bauch, len(abstaende), unlesbar


def _cmd_stand(heute, args):
    start = heute - datetime.timedelta(days=FENSTER_TAGE)
    tickets = _tickets_holen(start)
    m = Messung(heute, tickets)
    abstaende, ohne_bauch, bauch, lesbar, unlesbar = _park_abstaende()
    t_seit = None
    if args.seit is not None:      # alle Abrufe vor der ersten Ausgabe: nie Zahl vor Fehler
        t_seit = tickets if args.seit >= m.start else _tickets_holen(args.seit)
    print(f"Tempo-Stand · Stand {heute.isoformat()} · Fenster {m.start.isoformat()} bis "
          f"{heute.isoformat()} ({FENSTER_TAGE} Tage)")
    if abstaende:
        pm = statistics.median(abstaende)
        pm_text = f"{pm:g}".replace(".", ",")
        print(f"Park-Median: {pm_text} Tage (Abstand Review-Datum minus Bezugstag; "
              f"lesbar: {lesbar}, nicht lesbar: {unlesbar})")
        ver = f"{pm / m.median:.1f}".replace(".", ",") if m.median > 0 else "nicht berechenbar"
        messgr = (f"Messgröße: Park-Median {pm_text} Tage gegen Durchlauf-Median "
                  f"{_komma(m.median)} Tage (Verhältnis {ver})")
    else:
        print(f"Park-Median: keine lesbaren Park-Abstände (lesbar: {lesbar}, nicht lesbar: "
              f"{unlesbar})")
        messgr = (f"Messgröße: Park-Median nicht berechenbar gegen Durchlauf-Median "
                  f"{_komma(m.median)} Tage")
    zu_gross = sum(1 for a in ohne_bauch if a > m.tage)
    print(f"Park-Angaben über dem abgeleiteten Abstand ({m.tage} Tage, 80 %-Quantil): "
          f"{zu_gross} von {len(ohne_bauch)} lesbaren ohne ⚠ BAUCH "
          f"(ausdrücklich ⚠ BAUCH markiert, nicht gezählt: {bauch})")
    print(f"Durchlauf-Median: {_komma(m.median)} Tage (n={m.n})")
    print(messgr)
    if args.seit is None:
        print("Zählstand nicht berechnet: --seit fehlt")
    else:
        n = 0
        for t in t_seit:
            z = _zeit(t.get("closedAt"))
            if z is not None and args.seit <= z.date() <= heute:
                n += 1
        print(f"geschlossene Tickets seit Landen: {n} von {ZAEHLSTAND_ZIEL} "
              f"(seit {args.seit.isoformat()})")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _datum_arg(wert):
    try:
        return datetime.date.fromisoformat(wert)
    except ValueError:
        raise argparse.ArgumentTypeError(f"kein Datum JJJJ-MM-TT: {wert!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tempo messen und Wiedervorlage-Abstand "
                                 "ableiten (liest nur, schreibt nie).")
    ap.add_argument("--heute", type=_datum_arg, default=None,
                    help="Stichtag JJJJ-MM-TT (Standard: heute)")
    sub = ap.add_subparsers(dest="befehl", required=True)
    sub.add_parser("messen", help="Median, 80 %%-Quantil, Landungen je Woche")
    p = sub.add_parser("datum", help="Datum aus dem Tempo vorschlagen")
    p.add_argument("--von", type=_datum_arg, required=True)
    p = sub.add_parser("pruefen", help="genanntes Datum prüfen")
    p.add_argument("--datum", type=_datum_arg, required=True)
    p = sub.add_parser("stand", help="Park-Median, Durchlauf-Median, Messgröße, Zählstand")
    p.add_argument("--seit", type=_datum_arg, default=None)
    args = ap.parse_args(argv)
    heute = args.heute if args.heute is not None else datetime.date.today()
    funktionen = {"messen": _cmd_messen, "datum": _cmd_datum,
                  "pruefen": _cmd_pruefen, "stand": _cmd_stand}
    try:
        return funktionen[args.befehl](heute, args)
    except Abbruch as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):       # Systemgrenze: Windows-Konsole cp1252
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
