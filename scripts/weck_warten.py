#!/usr/bin/env python3
"""Warteliste am Herzschlag (#6007): ein Chat wartet auf einen PR oder die PRs eines Tickets.

    python scripts/weck_warten.py eintragen <eigene-nr> --auf pr|ticket --repo <owner/name> --nr <n>
                                            [--frist-stunden h]
    python scripts/weck_warten.py zeigen
    python scripts/weck_warten.py zurueckziehen <eigene-nr> --auf pr|ticket --repo <owner/name> --nr <n>

Der Dauerlauf (herzschlag_dauer.lauf_takte) ruft `takt()` und weckt genau einmal mit dem Ausgang
`gelandet`, `gescheitert` oder `frist`; bleibt er UNZUSTELLBAR_STUNDEN nach der Frist ohne
zustellbare Sitzung, endet der Eintrag mit `unzustellbar`. Ablage je Rechner: weck_warteliste.json.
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
# Wert: 24 h nach `frist_bis`, BAUCH. Folge: danach endet der Eintrag mit `unzustellbar`, keine
# Abfrage und kein Wecken mehr; `zeigen` und `herzschlag.py lage` nennen ihn.
UNZUSTELLBAR_STUNDEN = 24
# Wert: 60 s, gleich cockpit_quellen.DAUER_STEMPEL_FRISCH_S. Folge: ein aelterer Stempel gilt als
# toter Lauf, `eintragen` verweigert; auch ein sehr langer Takt kann so einmal verweigert werden.
STEMPEL_FRISCH_S = 60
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
    offen = [hat for _, state, hat in passend if state == "OPEN"]
    if offen or not passend:
        return None, any(offen)
    _, hoechster, _ = max(passend)
    return ("gelandet" if hoechster == "MERGED" else "gescheitert"), False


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
    koerper, gelesen = hz._mit_liste(eintrag["wartend"], koerper)
    fehler = hz._orca_senden(sitzung, "Warteliste ticket-%s: %s %s" % (eintrag["wartend"], ziel, ausgang), koerper)
    if fehler is None:
        gelesen()
    return fehler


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
    neu = {}
    try:
        ausgang, label = _abfragen(eintrag["art"], eintrag["repo"], eintrag["nr"])
        if ausgang is None and label and not eintrag["label_beim_eintrag"]:
            ausgang = "gescheitert"
        elif ausgang is None and not label and eintrag["label_beim_eintrag"]:
            neu["label_beim_eintrag"] = False  # Label weg: ein spaeteres gilt wieder als neu
    except Exception as exc:  # Systemgrenze GitHub: offen lassen, die Frist gilt weiter.
        fehler = "Abfrage: %s: %s" % (type(exc).__name__, exc)
    frist = datetime.datetime.fromisoformat(eintrag["frist_bis"])
    if ausgang is None and _jetzt() >= frist:
        ausgang = "frist"
    geweckt = None
    if ausgang is not None:
        fehler = None if marke in _gesendet else _wecken(eintrag, ausgang)
        if fehler is None:
            _gesendet.add(marke)
            geweckt = _jetzt().isoformat()
    stand = ausgang if geweckt else None
    if ausgang is not None and not geweckt and _jetzt() >= frist + datetime.timedelta(hours=UNZUSTELLBAR_STUNDEN):
        stand = "unzustellbar"
    _vermerken(schluessel, eintrag["eingetragen"],
               dict(neu, geweckt=geweckt, ausgang=stand, letzter_fehler=fehler))


def _erledigt(eintrag):
    return isinstance(eintrag, dict) and bool(eintrag.get("geweckt") or eintrag.get("ausgang") == "unzustellbar")


def takt(*, gesperrt):
    """Hoechstens alle ABFRAGE_S; ohne offene Eintraege keine Abfrage. Fehler steigen zum Aufrufer."""
    global _naechste
    if time.monotonic() < _naechste:
        return
    _naechste = time.monotonic() + ABFRAGE_S  # auch nach Fehlern erst wieder nach der Pause
    offen = [(k, e) for k, e in _lies().items() if not _erledigt(e)]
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


def lage_zeilen():
    """Zeilen fuer `herzschlag.py lage`: Eintraege, die niemand mehr weckt."""
    return ["Warteliste unzustellbar: %s (%s)" % (k, e.get("letzter_fehler"))
            for k, e in sorted(_lies().items()) if isinstance(e, dict) and e.get("ausgang") == "unzustellbar"]


def _lauf_fehlt():
    """None, wenn der Dauerlauf wecken kann; sonst der Grund als ein Satz."""
    import herzschlag_dauer as hd  # spaet: der Dauerlauf laedt dieses Modul selbst
    if hd.ist_gesperrt():
        return "Herzschlag ist gesperrt"
    meldungen = []
    try:
        zeit = datetime.datetime.fromisoformat(
            ablage_zustand.lies(hd.STEMPEL_NAME, melder=meldungen.append)["zeit"])
        alter = (_jetzt() - zeit).total_seconds()
    except (KeyError, TypeError, ValueError):
        return "Dauerlauf nicht belegbar: Stempel %s fehlt oder ist unlesbar" % hd.STEMPEL_NAME
    if alter > STEMPEL_FRISCH_S:
        return "Dauerlauf nicht belegbar: Stempel ist %.0f s alt" % alter
    return None


def cmd_eintragen(args):
    if args.frist_stunden <= 0:
        raise ValueError("--frist-stunden muss groesser als 0 sein")
    grund = _lauf_fehlt()
    if grund is not None:
        raise ValueError(grund + "; nichts eingetragen")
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
