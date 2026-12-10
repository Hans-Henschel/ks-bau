#!/usr/bin/env python3
"""GL-23 E2b: GitHub-Lese-Programm fuer die Phase-je-Set-Ansicht (Grafana `ks-last-tor`).

  python scripts/set_phase_prom.py schreiben   ein Lauf: liest GitHub, schreibt `ks_set_extern.prom`
  python scripts/set_phase_prom.py trocken     zeigt den Dateiinhalt, schreibt nichts

Schreibt in den Messordner `%KS_TOR_TEXTFILE_DIR%` (textfile collector des windows_exporter) die Datei
`ks_set_extern.prom` (atomar ueber `tor_metrik._atomar_schreiben`, ASCII, Zeilenende `\\n`):

  ks_set_wartet_auf_hans{set="ticket-<nr>"} 1   offenes Ticket traegt die Marke `wartet-auf-hans`
  ks_set_ci_laeuft{set="ticket-<nr>"} 1         CI-Lauf auf dem Zweig `ticket/<nr>-...` queued/in_progress/waiting
  ks_set_extern_stand_zeitpunkt_sekunden        Unixzeit der letzten erfolgreichen Abfrage

Nur lesende `gh`-Aufrufe (`issue list`, `run list`); `gh` bringt seine eigene Anmeldung mit, dieses Programm liest
keine Zugangsdaten. Der `gh`-Aufruf ist dieselbe Funktion wie in `wartet_marke` (`_gh_cli()`: 60 s Zeitlimit,
`gh` fehlt/Zeitueberschreitung/Fehlercode enden dort mit `SystemExit`); hier wird das abgefangen.
Alles oder nichts: scheitert ein Aufruf, bleibt die Datei unveraendert, genau eine Logzeile, Exit 1.

Exit-Codes: 0 geschrieben (oder trocken gezeigt) . 1 Abfrage fehlgeschlagen . 2 `KS_TOR_TEXTFILE_DIR` fehlt.
Aufruf geplant alle 120 s aus dem Arbeitsordner des Repos (Handgriff der Aufgabe: Hans).
"""
import argparse
import json
import os
import re
import sys
import time

import tor_metrik
import wartet_marke

DATEINAME = "ks_set_extern.prom"

# Marke und Listen-Grenze kommen aus `wartet_marke` (eine Quelle): MARKE = "wartet-auf-hans";
# LISTE_GRENZE = 1000 | Quelle: `wartet_marke.LISTE_GRENZE` | Folge: liefert gh genau 1000 Tickets, bricht der
# Lauf laut ab (Exit 1, Datei unveraendert), statt mit einer womoeglich abgeschnittenen Liste zu schreiben.
MARKE = wartet_marke.MARKE
LISTE_GRENZE = wartet_marke.LISTE_GRENZE

# Fenster der CI-Abfrage: 100 Laeufe | Quelle: Messung 2026-12-07 (Beispiel 4 des Plans) |
# Folge: wegen vieler `main`-Laeufe nur rund 27 min zurueck; ein Burst schiebt einen langen Ticket-Lauf
# (bis 385 s) frueher aus dem Fenster.
CI_FENSTER = 100

# Stati, die als "CI laeuft" zaehlen (GitHub: queued, in_progress, waiting; alles andere nicht).
CI_STATI = frozenset(("queued", "in_progress", "waiting"))

# CI-Ausschlussliste (Workflow, event) | Quelle: deren `pull_request`-Laeufe enden auf `ticket/...` als
# "uebersprungen" (1-11 s); die Jobs laufen nur auf `mergify/merge-queue/...` (ks-tests-pc.yml:208, ks-papier.yml:60,
# ks-gate-push.yml:84,210). Ein Handlauf (`workflow_dispatch`) von ks-tests-pc mit kontroll=true arbeitet auch auf
# `ticket/...` und zaehlt (ks-tests-pc.yml:152-158,208); ks-papier und ks-gate-push haben keinen Handweg. |
# Folge: ohne Ausschluss zeigte ein kurz "queued" stehender uebersprungener Lauf falsch "CI laeuft";
# neue Workflows zaehlen automatisch mit.
CI_AUSGESCHLOSSEN = (("ks-tests-pc", "pull_request"), ("ks-papier", "pull_request"),
                     ("ks-gate-push", "pull_request"))

_TICKET_ZWEIG = re.compile(r"^ticket/(\d+)(?:-|$)")


class AbfrageFehler(Exception):
    """Eine GitHub-Abfrage ist gescheitert oder unbrauchbar: der Lauf bricht laut ab."""


def _log(zeile: str) -> None:
    print(f"[set-phase] {zeile}", file=sys.stderr)


def _json_liste(gh, *args):
    try:
        roh = gh(*args)
    except SystemExit as ende:  # `_gh_cli()` meldet fehlendes gh, Zeitueberschreitung und Fehlercode so
        raise AbfrageFehler(str(ende.code)) from None
    try:
        daten = json.loads(roh)
    except ValueError as fehler:
        raise AbfrageFehler(f"`gh {args[0]} {args[1]}` lieferte kein JSON ({fehler})") from None
    if not isinstance(daten, list):
        raise AbfrageFehler(f"`gh {args[0]} {args[1]}` lieferte keine Liste")
    return daten


def wartende_tickets(gh) -> list:
    """Nummern offener Tickets mit der Marke `wartet-auf-hans`. Genau LISTE_GRENZE Treffer -> laut abbrechen."""
    liste = _json_liste(gh, "issue", "list", "--label", MARKE, "--state", "open",
                        "--limit", str(LISTE_GRENZE), "--json", "number")
    if len(liste) >= LISTE_GRENZE:
        raise AbfrageFehler(f"LISTE_GRENZE {LISTE_GRENZE} erreicht (Liste womoeglich abgeschnitten)")
    try:
        return sorted({int(eintrag["number"]) for eintrag in liste})
    except (KeyError, TypeError, ValueError):
        raise AbfrageFehler("`gh issue list` lieferte Eintraege ohne Nummer") from None


def ci_laufende_tickets(gh) -> tuple:
    """(Ticket-Nummern mit laufendem CI-Lauf, Zaehlung der nicht eingetragenen Laeufe fuer die Logzeile)."""
    liste = _json_liste(gh, "run", "list", "--limit", str(CI_FENSTER),
                        "--json", "headBranch,status,workflowName,event")
    nummern = set()
    ausgeschlossen: dict = {}
    fremde_zweige = 0
    for lauf in liste:
        if not isinstance(lauf, dict) or lauf.get("status") not in CI_STATI:
            continue
        treffer = _TICKET_ZWEIG.match(str(lauf.get("headBranch", "")))
        if not treffer:
            fremde_zweige += 1
            continue
        paar = (lauf.get("workflowName"), lauf.get("event"))
        if paar in CI_AUSGESCHLOSSEN:
            ausgeschlossen[paar[0]] = ausgeschlossen.get(paar[0], 0) + 1
            continue
        nummern.add(int(treffer.group(1)))
    return sorted(nummern), {"andere_zweige": fremde_zweige, "ausgeschlossen": ausgeschlossen}


def _block(name: str, hilfe: str, nummern) -> list:
    zeilen = [f"# HELP {name} {hilfe}", f"# TYPE {name} gauge"]
    for nr in nummern:
        labels = tor_metrik._label_text([("set", f"ticket-{nr}")])
        zeilen.append(f"{name}{{{labels}}} 1")
    return zeilen


def inhalt_bauen(wartet, ci, jetzt: float) -> str:
    zeilen = _block("ks_set_wartet_auf_hans",
                    "1 = offenes Ticket des Sets traegt die Marke wartet-auf-hans", wartet)
    zeilen += _block("ks_set_ci_laeuft",
                     "1 = ein CI-Lauf auf dem Zweig ticket/<nr>-... ist queued, in_progress oder waiting", ci)
    zeilen += ["# HELP ks_set_extern_stand_zeitpunkt_sekunden Unixzeit der letzten erfolgreichen Abfrage",
               "# TYPE ks_set_extern_stand_zeitpunkt_sekunden gauge",
               f"ks_set_extern_stand_zeitpunkt_sekunden {int(jetzt)}"]
    return "\n".join(zeilen) + "\n"


def lauf(gh, *, trocken: bool, jetzt=None) -> int:
    ordner = os.environ.get(tor_metrik.ENV_DIR, "").strip()
    if not trocken and not ordner:
        _log(f"{tor_metrik.ENV_DIR} nicht gesetzt -- nichts geschrieben.")
        return 2
    try:
        wartet = wartende_tickets(gh)
        ci, nicht = ci_laufende_tickets(gh)
    except AbfrageFehler as fehler:
        _log(f"Abfrage fehlgeschlagen ({fehler}) -- Datei unveraendert.")
        return 1
    text = inhalt_bauen(wartet, ci, time.time() if jetzt is None else jetzt)
    if trocken:
        sys.stdout.write(text)
    else:
        try:
            os.makedirs(ordner, exist_ok=True)
            tor_metrik._atomar_schreiben(os.path.join(ordner, DATEINAME), text)
        except OSError as fehler:
            _log(f"Schreiben fehlgeschlagen ({fehler}) -- Datei unveraendert.")
            return 1
    je_workflow = ", ".join(f"{name}={zahl}" for name, zahl in sorted(nicht["ausgeschlossen"].items())) or "-"
    _log(f"{len(wartet)} wartend, {len(ci)} mit CI-Lauf; nicht eingetragen: "
         f"{nicht['andere_zweige']} Laeufe auf anderen Zweigen (mergify/merge-queue, main), "
         f"{sum(nicht['ausgeschlossen'].values())} ausgeschlossene Ticket-Laeufe ({je_workflow}).")
    return 0


def main(argv=None, gh=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("befehl", choices=("schreiben", "trocken"))
    args = parser.parse_args(argv)
    return lauf(gh if gh is not None else wartet_marke._gh_cli(), trocken=args.befehl == "trocken")


if __name__ == "__main__":
    sys.exit(main())
