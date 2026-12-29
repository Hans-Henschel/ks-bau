#!/usr/bin/env python3
"""Warteliste am Herzschlag (#6007): ein Chat wartet auf einen PR oder die PRs eines Tickets.

    python scripts/weck_warten.py eintragen <eigene-nr> --auf pr|ticket --repo <owner/name> --nr <n>
                                            [--frist-stunden h]
    python scripts/weck_warten.py zeigen
    python scripts/weck_warten.py zurueckziehen <eigene-nr> --auf pr|ticket --repo <owner/name> --nr <n>

Der Dauerlauf (herzschlag_dauer.lauf_takte) ruft `takt()` und weckt genau einmal mit dem Ausgang
`gelandet`, `gescheitert` oder `frist`. Ablage je Rechner: weck_warteliste.json.
"""
import argparse
import datetime
import json
import re
import sys
import time
from pathlib import Path

_SKRIPTE = Path(__file__).resolve().parent
if str(_SKRIPTE) not in sys.path:
    sys.path.insert(0, str(_SKRIPTE))
import ablage_zustand  # noqa: E402
import herzschlag as hz  # noqa: E402

LISTE_NAME = "weck_warteliste.json"
# Wert: 300 s, BAUCH (wie PROBE_WIEDERHOLEN_S). Folge: Wecken bis rund 5 min nach dem Ereignis;
# je offenem Eintrag 12 GitHub-Abfragen je Stunde.
ABFRAGE_S = 300
# Wert: 24 h, BAUCH; je Eintrag waehlbar. Folge: danach ist ein Wecken mit `frist` faellig.
FRIST_STUNDEN = 24
# Wert: 100, GitHub-Seitengroesse. Folge: eine volle Antwort gilt als unbekannt.
PR_LIMIT = 100
# Gleich welle_merge.MERGIFY_AUSTRITT_LABEL (Test vergleicht); ohne Import des Merge-Werkzeugs.
AUSTRITT_LABEL = "dequeued"
REPO_RE = re.compile(r"\A[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")

_naechste = 0.0     # monotone Zeit der naechsten Abfrage
_gesendet = set()   # (Schluessel, eingetragen) schon geweckt, falls das Vermerken scheiterte


def _jetzt():
    return datetime.datetime.now(datetime.timezone.utc)


def _werfen(text):
    """Defekt darf nie als leer gelten: sonst ueberschriebe das Schreiben den Bestand."""
    raise ValueError(text)


def _lies():
    return ablage_zustand.lies(LISTE_NAME, melder=_werfen)


def _schluessel(wartend, art, repo, nr):
    return "%s|%s:%s#%s" % (wartend, art, repo, nr)


def _gh(args):
    p = hz._lauf([*hz._bin_naht(hz.GH_BIN_ENV, "gh"), *args], hz.GH_SEKUNDEN, "gh")
    return json.loads(p.stdout)


def _pr_pruefen(pr):
    """Ein PR aus `gh --json`: fehlende Felder sind unbekannt, nie ein Negativbefund."""
    if (not isinstance(pr, dict) or type(pr.get("number")) is not int
            or pr.get("state") not in ("OPEN", "CLOSED", "MERGED") or not isinstance(pr.get("labels"), list)):
        raise ValueError("PR-Antwort unvollstaendig")
    label = any(l.get("name") == AUSTRITT_LABEL for l in pr["labels"])
    return pr["number"], pr["state"], label


def _abfragen(art, repo, nr):
    """(Ausgang ohne Label-Blick: 'gelandet'|'gescheitert'|None, Austritts-Label an offenem PR)."""
    if art == "pr":
        _, state, label = _pr_pruefen(_gh(["pr", "view", str(nr), "--repo", repo,
                                           "--json", "number,state,labels"]))
        ausgang = {"MERGED": "gelandet", "CLOSED": "gescheitert"}.get(state)
        return ausgang, state == "OPEN" and label
    daten = _gh(["pr", "list", "--repo", repo, "--state", "all", "--search", "head:ticket/%s-" % nr,
                 "--limit", str(PR_LIMIT), "--json", "number,state,labels,headRefName"])
    if not isinstance(daten, list) or len(daten) >= PR_LIMIT:
        raise ValueError("PR-Liste voll oder keine Liste: Ergebnis unbekannt")
    passend = []
    for pr in daten:
        if not isinstance(pr, dict) or not isinstance(pr.get("headRefName"), str):
            raise ValueError("PR-Antwort unvollstaendig")
        if pr["headRefName"].startswith("ticket/%s-" % nr):
            passend.append(_pr_pruefen(pr))
    if not passend:
        return None, False
    _, hoechster, _ = max(passend)
    label = any(state == "OPEN" and hat for _, state, hat in passend)
    if hoechster == "CLOSED":
        return "gescheitert", label
    if hoechster == "MERGED" and all(state != "OPEN" for _, state, _ in passend):
        return "gelandet", label
    return None, label


# ---------------------------------------------------------------- Takt


def _wecken(eintrag, ausgang):
    """None bei Erfolg, sonst der Grund als ein Satz."""
    sitzung, grund = hz._sitzung_fuer(eintrag["wartend"])
    if sitzung is None:
        return "keine Sitzung (%s)" % grund
    ziel = "%s %s#%s" % ("PR" if eintrag["art"] == "pr" else "PRs von Ticket", eintrag["repo"], eintrag["nr"])
    satz = {"gelandet": "ist gelandet",
            "gescheitert": "ist gescheitert (ohne Merge geschlossen oder aus der Warteschlange)",
            "frist": "ist bis zur Frist nicht entschieden"}[ausgang]
    koerper = "\n".join([
        "Warteliste von ticket-%s: %s %s (ausgang: %s)." % (eintrag["wartend"], ziel, satz, ausgang),
        "Automatisch vom Herzschlag, keine Quittung am Ticket."])
    return hz._orca_senden(sitzung, "Warteliste ticket-%s: %s %s" % (eintrag["wartend"], ziel, ausgang), koerper)


def _vermerken(schluessel, eingetragen, felder):
    def aendern(eintraege):
        eintrag = eintraege.get(schluessel)
        if isinstance(eintrag, dict) and eintrag.get("eingetragen") == eingetragen:
            eintrag.update(felder)
        return eintraege

    if not ablage_zustand.aendere(LISTE_NAME, aendern, melder=_werfen):
        raise ValueError("Warteliste nicht geschrieben")


def _bearbeiten(schluessel, eintrag):
    marke = (schluessel, eintrag["eingetragen"])
    ausgang = fehler = None
    try:
        ausgang, label = _abfragen(eintrag["art"], eintrag["repo"], eintrag["nr"])
        if ausgang is None and label and not eintrag["label_beim_eintrag"]:
            ausgang = "gescheitert"
    except Exception as exc:  # Systemgrenze GitHub: offen lassen, die Frist gilt weiter.
        fehler = "Abfrage: %s: %s" % (type(exc).__name__, exc)
    if ausgang is None and _jetzt() >= datetime.datetime.fromisoformat(eintrag["frist_bis"]):
        ausgang = "frist"
    geweckt = None
    if ausgang is not None:
        fehler = None if marke in _gesendet else _wecken(eintrag, ausgang)
        if fehler is None:
            _gesendet.add(marke)
            geweckt = _jetzt().isoformat()
    _vermerken(schluessel, eintrag["eingetragen"],
               {"geweckt": geweckt, "ausgang": ausgang if geweckt else None, "letzter_fehler": fehler})


def takt(*, gesperrt):
    """Hoechstens alle ABFRAGE_S; ohne offene Eintraege keine Abfrage. Fehler steigen zum Aufrufer."""
    global _naechste
    if time.monotonic() < _naechste:
        return
    _naechste = time.monotonic() + ABFRAGE_S  # auch nach Fehlern erst wieder nach der Pause
    offen = [(k, e) for k, e in _lies().items() if not (isinstance(e, dict) and e.get("geweckt"))]
    if not offen or gesperrt():
        return
    fehler = []
    for schluessel, eintrag in offen:
        try:
            _bearbeiten(schluessel, eintrag)
        except Exception as exc:  # Ein kaputter Eintrag haelt die uebrigen nicht auf.
            fehler.append("%s: %s: %s" % (schluessel, type(exc).__name__, exc))
    if fehler:
        raise ValueError("; ".join(fehler))


# ---------------------------------------------------------------- Befehle


def cmd_eintragen(args):
    if args.frist_stunden <= 0:
        raise ValueError("--frist-stunden muss groesser als 0 sein")
    ausgang, label = _abfragen(args.auf, args.repo, args.nr)
    if ausgang is not None:
        print("Schon entschieden: %s; nichts eingetragen." % ausgang)
        return 0
    jetzt = _jetzt()
    eintrag = {"wartend": args.wartend, "art": args.auf, "repo": args.repo, "nr": args.nr,
               "eingetragen": jetzt.isoformat(),
               "frist_bis": (jetzt + datetime.timedelta(hours=args.frist_stunden)).isoformat(),
               "label_beim_eintrag": label, "geweckt": None, "ausgang": None, "letzter_fehler": None}
    schluessel = _schluessel(args.wartend, args.auf, args.repo, args.nr)
    if not ablage_zustand.aendere(LISTE_NAME, lambda alt: dict(alt, **{schluessel: eintrag}), melder=_werfen):
        raise ValueError("Warteliste nicht geschrieben")
    print("Eingetragen: %s (Frist %s)" % (schluessel, eintrag["frist_bis"]))
    return 0


def cmd_zeigen(args):
    del args
    eintraege = _lies()
    for schluessel, eintrag in sorted(eintraege.items()):
        print("%s %s" % (schluessel, json.dumps(eintrag, ensure_ascii=True, sort_keys=True)))
    if not eintraege:
        print("Warteliste leer")
    return 0


def cmd_zurueckziehen(args):
    schluessel = _schluessel(args.wartend, args.auf, args.repo, args.nr)
    if schluessel not in _lies():
        print("Nicht eingetragen: " + schluessel)
        return 1

    def entfernen(alt):
        alt.pop(schluessel, None)
        return alt

    if not ablage_zustand.aendere(LISTE_NAME, entfernen, melder=_werfen):
        raise ValueError("Warteliste nicht geschrieben")
    print("Zurueckgezogen: " + schluessel)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="weck_warten.py", description="Warteliste am Herzschlag (#6007).")
    sub = parser.add_subparsers(dest="befehl", required=True)
    for name in ("eintragen", "zurueckziehen"):
        p = sub.add_parser(name)
        p.add_argument("wartend", help="eigene Ticket-Nummer")
        p.add_argument("--auf", required=True, choices=("pr", "ticket"))
        p.add_argument("--repo", required=True, help="<owner/name>")
        p.add_argument("--nr", required=True, type=int)
        if name == "eintragen":
            p.add_argument("--frist-stunden", type=float, default=FRIST_STUNDEN)
    sub.add_parser("zeigen")
    args = parser.parse_args(argv)
    if args.befehl != "zeigen" and (not args.wartend.isdecimal() or not REPO_RE.match(args.repo) or args.nr <= 0):
        parser.error("Ticket-Nummer, --repo <owner/name> oder --nr ungueltig")
    befehl = {"eintragen": cmd_eintragen, "zeigen": cmd_zeigen, "zurueckziehen": cmd_zurueckziehen}[args.befehl]
    try:
        return befehl(args)
    except (hz.HerzschlagFehler, hz.AufrufFehler, OSError, ValueError) as exc:
        sys.stderr.write("FEHLER: %s\n" % str(exc).encode("ascii", "backslashreplace").decode("ascii"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
