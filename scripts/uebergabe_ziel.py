#!/usr/bin/env python3
"""Lage eines Uebergabe-Ziels: offen/geschlossen und Sitzung (Ticket #4028).

`ziel_lage(nr)` liefert genau einen von
`offen_mit_sitzung | offen_ohne_sitzung | geschlossen_ohne_sitzung | geschlossen_mit_sitzung | unbekannt`.
`pruefe(nr)` liefert zusaetzlich einen kurzen Grund (ASCII, nur fuer Meldungen).

Nur Lesen: `gh issue view <nr> --json state` und `orca agent list --worktree path:<Ordner> --json`.
Beide Aufrufe laufen parallel. Nennt die Orca-Antwort zu einem Arbeitsbaum keinen unbeendeten Chat, folgt einmal
`orca agent list --json` (Chats am alten Eintrag eines umgezogenen Projekts, `herzschlag._mit_altem_eintrag`). Systemgrenze: jeder Fehler, Zeitablauf oder unlesbare Ausgabe wird
`unbekannt` (nie eine Ausnahme, nie eine Annahme "tot").

Zeitgrenzen (Wert - Quelle - Folge), Plan BAUPLAN_4028.md "Zeitgrenzen":
- je Aufruf 4 s - Messung 2026-12-10 (gh 0,67 s, orca 0,69-1,32 s, rund Faktor 3 bis 6 darueber) -
  darueber `unbekannt`;
- gesamt 8 s - bleibt unter dem settings-Timeout von 10 s des Hooks - darueber `unbekannt`.

Wiederverwendung statt Neubau: Programmwahl, Ticket-Ordner-Dach, Agent-Liste und Sitzungswahl kommen
aus `scripts/herzschlag.py` (`_bin_naht`, `_orca_weg`, `_ticket_daecher`, `_agenten_aus_json`,
`_sitzung_waehlen`). Der Import hat keine Nebenwirkung (gemessen: ~0,08 s, keine Schreib- oder Netz-
zugriffe beim Laden). Nicht genutzt wird `herzschlag._sitzung_fuer`: sie hat eine feste 60-s-Grenze und
wirft bei jedem Fehler; hier braucht es 4 s und Zustand `unbekannt`. Test-Naehte wie dort:
KS_GH_BIN / KS_ORCA_BIN / KS_WORKTREES_ROOT.
"""
import concurrent.futures
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_SKRIPT_ORDNER = Path(__file__).resolve().parent
if str(_SKRIPT_ORDNER) not in sys.path:
    sys.path.insert(0, str(_SKRIPT_ORDNER))

import absender_vormerkung  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

ZEIT_AUFRUF_S = 4.0
ZEIT_GESAMT_S = 8.0
# Test-Naht nach dem KS_*-Muster (wie KS_GH_BIN): ueberschreibt die Fristen in Sekunden. Ohne Wert,
# bei Unsinn (nicht Zahl, <= 0) oder bei Nicht-Endlichkeit gelten die Produktionswerte oben.
AUFRUF_ENV = "KS_UEBERGABE_AUFRUF_S"
GESAMT_ENV = "KS_UEBERGABE_GESAMT_S"


def _frist(env_name, vorgabe):
    roh = (os.environ.get(env_name) or "").strip()
    try:
        wert = float(roh)
    except ValueError:
        return vorgabe
    return wert if 0 < wert < float("inf") else vorgabe


def aufruf_frist_s():
    return _frist(AUFRUF_ENV, ZEIT_AUFRUF_S)


def gesamt_frist_s():
    return _frist(GESAMT_ENV, ZEIT_GESAMT_S)
REPO = absender_vormerkung.HERZSCHLAG_REPO

ZUSTAENDE = ("offen_mit_sitzung", "offen_ohne_sitzung", "geschlossen_ohne_sitzung",
             "geschlossen_mit_sitzung", "unbekannt")


class _Unpruefbar(Exception):
    """Ein Aufruf ist gescheitert; Text ist der ASCII-Grund fuer die Meldung."""


def _lauf(befehl, sekunden, was):
    try:
        p = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, timeout=sekunden,
                           **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        raise _Unpruefbar("%s ohne Antwort nach %.0f s" % (was, sekunden)) from None
    except OSError as exc:
        raise _Unpruefbar("%s nicht startbar (%s)" % (was, type(exc).__name__)) from None
    if p.returncode != 0:
        raise _Unpruefbar("%s endet mit Exit %d" % (was, p.returncode))
    return p.stdout


def _offen(gh_befehl, nr, sekunden):
    aus = _lauf([*gh_befehl, "issue", "view", str(nr), "--repo", REPO, "--json", "state"],
                sekunden, "gh issue view")
    try:
        state = str(json.loads(aus)["state"]).upper()
    except (ValueError, KeyError, TypeError):
        raise _Unpruefbar("gh issue view: Ausgabe unlesbar") from None
    if state == "OPEN":
        return True
    if state == "CLOSED":
        return False
    raise _Unpruefbar("gh issue view: unbekannter Zustand")


def _sitzung(hz, orca_befehl, ordner, sekunden):
    aus = _lauf([*orca_befehl, "agent", "list", "--worktree", "path:" + str(ordner), "--json"],
                sekunden, "orca agent list")
    try:
        agenten = hz._agenten_aus_json(json.loads(aus))
        agenten = hz._mit_altem_eintrag(agenten, ordner, lambda: _lauf(
            [*orca_befehl, "agent", "list", "--json"], sekunden, "orca agent list"))
        return bool(hz._sitzung_waehlen(agenten))
    except _Unpruefbar:
        raise
    except Exception:
        raise _Unpruefbar("orca agent list: Ausgabe unlesbar") from None


def pruefe(nr, *, aufruf_s=None, gesamt_s=None):
    """(zustand, grund); grund ist leer ausser bei `unbekannt`. Ohne Angabe gelten die Fristen
    (Produktionswerte oder Test-Naht KS_UEBERGABE_*)."""
    aufruf_s = aufruf_frist_s() if aufruf_s is None else aufruf_s
    gesamt_s = gesamt_frist_s() if gesamt_s is None else gesamt_s
    start = time.monotonic()
    try:
        import herzschlag as hz
        gh_befehl = hz._bin_naht(hz.GH_BIN_ENV, "gh")
        orca_befehl = hz._orca_weg()
        daecher = hz._ticket_daecher()
    except Exception as exc:
        return "unbekannt", "Konfiguration unlesbar (%s)" % type(exc).__name__
    try:
        vorhanden = [p for p in (Path(d) / str(nr) for d in daecher) if hz._ordner_steht(p)]
    except hz.HerzschlagFehler as exc:
        return "unbekannt", str(exc)
    if len(vorhanden) > 1:
        return "unbekannt", "Ticket-Ordner steht an beiden Orten: %s UND %s" % tuple(vorhanden)
    ordner = vorhanden[0] if vorhanden else None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    try:
        f_offen = pool.submit(_offen, gh_befehl, nr, aufruf_s)
        f_sitzung = pool.submit(_sitzung, hz, orca_befehl, ordner, aufruf_s) if ordner else None
        try:
            offen = f_offen.result(timeout=max(0.1, gesamt_s - (time.monotonic() - start)))
            sitzung = (f_sitzung.result(timeout=max(0.1, gesamt_s - (time.monotonic() - start)))
                       if f_sitzung is not None else False)
        except _Unpruefbar as exc:
            return "unbekannt", str(exc)
        except concurrent.futures.TimeoutError:
            return "unbekannt", "Gesamtzeit %.0f s ueberschritten" % gesamt_s
        except Exception as exc:
            return "unbekannt", "Pruefung gescheitert (%s)" % type(exc).__name__
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return ("offen" if offen else "geschlossen") + ("_mit_sitzung" if sitzung else "_ohne_sitzung"), ""


def ziel_lage(nr, **grenzen):
    """Nur der Zustand; Grund und Zeitgrenzen siehe `pruefe`."""
    return pruefe(nr, **grenzen)[0]


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.stderr.write("Aufruf: python scripts/uebergabe_ziel.py <ticket-nr>\n")
        sys.exit(2)
    zustand_, grund_ = pruefe(sys.argv[1])
    print(zustand_ + (" (%s)" % grund_ if grund_ else ""))
