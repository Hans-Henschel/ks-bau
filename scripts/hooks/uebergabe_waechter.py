#!/usr/bin/env python3
"""PreToolUse: Uebergabe an ein totes Ziel beim Absenden laut melden (Ticket #4028).

Eine Uebergabe ist ein `gh issue comment`, dessen erste Zeile mit `Uebergabe von ticket-` (auch mit Umlaut `Übergabe`; beide gelten) beginnt
(Regel regeln/uebergabe-zwischen-ticket-sitzungen/feedback_uebergabe_nachricht_2026-11-10_ticket-1095.md).
Der Waechter liest den Kommentar nur (`kommentare(..., mit_unlesbar=True)` aus absender_vormerker.py,
keine Ausfuehrung), fragt `ziel_lage(nr)` (scripts/uebergabe_ziel.py) und meldet:

- geschlossen_ohne_sitzung: SPERRE, Exit 2, Grund auf stderr (Schaden + Ausweg).
- offen_ohne_sitzung, geschlossen_mit_sitzung, unbekannt: WARNUNG, Exit 0, stdout ein JSON
  (systemMessage + additionalContext, keine Entscheidung), der Kommentar geht raus.
- Text nicht lesbar (Heredoc im selben Aufruf u. a.), Nummer bekannt: totes oder unpruefbares Ziel
  -> Warnung "Text nicht lesbar", nie Sperre; lebendes Ziel -> still.
- still: kein Uebergabe-Anfang, eigenes Ticket, fremdes Repo, Nummer nicht lesbar, anderer Weg
  (Codex/opencode/pi/agy: dort greift dieser Hook nicht; geparkt, Plan "Bestandteil-Triage").

Zeitgrenzen: je Aufruf 4 s, gesamt 8 s (uebergabe_ziel.py); settings-Timeout 10 s.
Fail-open an der Systemgrenze: jeder Fehler -> Exit 0 mit derselben Warn-JSON auf stdout, nie Sperre.
Gesamtfrist 8 s gilt fuer alle Ziele eines Aufrufs zusammen (parallel).
"""
import concurrent.futures
import json
from pathlib import Path
import sys
import time

# Start vor den schweren Importen: die Gesamtfrist zaehlt ab Hook-Start.
_START = time.monotonic()

_HOOKS = Path(__file__).resolve().parent
_SKRIPTE = _HOOKS.parent
for _ordner in (str(_HOOKS), str(_SKRIPTE)):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

import absender_vormerker  # noqa: E402
import set_schalter  # noqa: E402
import uebergabe_ziel  # noqa: E402

# Beide Schreibungen gelten (Router-Entscheid #4028: im Projekt wird oft "ue" statt des Umlauts geschrieben).
ANFAENGE = ("\u00dcbergabe von ticket-", "Uebergabe von ticket-")
# Wert 8 s gesamt fuer ALLE Ziele eines Aufrufs; Quelle Plan "Zeitgrenzen"; Folge: noch offene Ziele
# gelten als "Ziel nicht pruefbar" (Warnung, nie Sperre); settings-timeout 10 s bleibt darueber.
FRIST_S = uebergabe_ziel.ZEIT_GESAMT_S  # Produktionswert; wirksam ist `uebergabe_ziel.gesamt_frist_s()` (Test-Naht KS_UEBERGABE_GESAMT_S)
MAX_PARALLEL = 8


def _ist_uebergabe(text):
    return text.lstrip("\ufeff \t\r\n").startswith(ANFAENGE)


def _eigenes_ticket(nr, cwd):
    kennung = set_schalter.ticket_kennung_aus_cwd(cwd)
    return bool(kennung) and kennung.split("-", 1)[1].lstrip("0") == str(nr).lstrip("0")


def _sperre(nr, zustand):
    return ("Uebergabe an ticket-%s gesperrt: Ticket geschlossen, keine Sitzung (%s). "
            "Schaden: der Kommentar wird keiner Sitzung zugestellt und liegt still, bis ihn jemand "
            "zufaellig liest (Fall #2678). Ausweg: das Ziel-Ticket wieder oeffnen oder ein offenes "
            "Ziel waehlen, dann neu senden." % (nr, zustand))


def _warnung(nr, zustand, grund, text_lesbar):
    zusatz = "" if text_lesbar else "; Text nicht lesbar, \u00dcbergabe nicht ausschlie\u00dfbar"
    if zustand == "unbekannt":
        return ("\u00dcbergabe an ticket-%s: Ziel nicht pr\u00fcfbar (%s)%s. Der Kommentar geht raus; "
                "ob jemand zuh\u00f6rt, ist unbekannt." % (nr, grund, zusatz))
    if text_lesbar:
        teile = {"offen_ohne_sitzung": "Ziel offen, aber keine Sitzung",
                 "geschlossen_mit_sitzung": "Ziel geschlossen, aber eine Sitzung läuft noch",
                 "geschlossen_ohne_sitzung": "Ziel geschlossen, keine Sitzung"}
    else:  # "Ziel geschlossen; Text nicht lesbar, Uebergabe nicht ausschliessbar"
        teile = {"offen_ohne_sitzung": "Ziel offen ohne Sitzung",
                 "geschlossen_mit_sitzung": "Ziel geschlossen",
                 "geschlossen_ohne_sitzung": "Ziel geschlossen"}
    wirkung = ("Der Kommentar geht raus; er wird nicht zugestellt, solange keine Sitzung zuh\u00f6rt "
               "(der Wiedereinstieg einer sp\u00e4ter startenden Sitzung liest ihn).")
    return "\u00dcbergabe an ticket-%s: %s%s. %s" % (nr, teile[zustand], zusatz, wirkung)


def _lage(nr, ende):
    rest = ende - time.monotonic()
    if rest <= 0.2:
        return "unbekannt", "Gesamtfrist %.0f s aufgebraucht" % uebergabe_ziel.gesamt_frist_s()
    return uebergabe_ziel.pruefe(nr, aufruf_s=min(uebergabe_ziel.aufruf_frist_s(), rest), gesamt_s=rest)


def _lagen(nrs, ende):
    """Alle Ziele eines Aufrufs parallel unter EINER Frist; Rest = unbekannt (nie Sperre)."""
    if not nrs:
        return {}
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(nrs)))
    try:
        futures = {nr: pool.submit(_lage, nr, ende) for nr in nrs}
        concurrent.futures.wait(futures.values(), timeout=max(0.1, ende - time.monotonic()))
        lagen = {}
        for nr, f in futures.items():
            if f.done() and f.exception() is None:
                lagen[nr] = f.result()
            else:
                lagen[nr] = ("unbekannt", "Gesamtfrist %.0f s ueberschritten" % uebergabe_ziel.gesamt_frist_s())
        return lagen
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def pruefe_befehl(befehl, cwd, *, start=None):
    """(exit, stderr_text, warn_text); warn_text leer = keine Warnung."""
    ende = (_START if start is None else start) + uebergabe_ziel.gesamt_frist_s()
    sperren, warnungen = [], []
    kandidaten = []
    for nr, text in absender_vormerker.kommentare(befehl, cwd, mit_unlesbar=True):
        if text is not None and not _ist_uebergabe(text):
            continue
        if _eigenes_ticket(nr, cwd):
            continue
        kandidaten.append((nr, text))
    lagen = _lagen(list(dict.fromkeys(nr for nr, _ in kandidaten)), ende)
    for nr, text in kandidaten:
        zustand, grund = lagen[nr]
        if text is not None:
            if zustand == "geschlossen_ohne_sitzung":
                sperren.append(_sperre(nr, zustand))
            elif zustand != "offen_mit_sitzung":
                warnungen.append(_warnung(nr, zustand, grund, True))
        elif zustand != "offen_mit_sitzung":
            warnungen.append(_warnung(nr, zustand, grund, False))
    if sperren:
        return 2, " ".join(sperren), ""
    return 0, "", " ".join(warnungen)


def main():
    try:
        daten = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if daten["tool_name"] not in ("Bash", "PowerShell"):
            return 0
        rc, grund, warn = pruefe_befehl(daten["tool_input"]["command"], daten["cwd"])
    except Exception:
        # Explizite fail-open-Systemgrenze; nie Befehl, Pfad oder Ausnahmetext ausgeben.
        _fehler()
        return 0
    if rc == 2:
        sys.stderr.buffer.write((grund + "\n").encode("utf-8"))
        return 2
    if warn:
        _ausgabe(warn)
    return 0


def _ausgabe(warn):
    sys.stdout.buffer.write(json.dumps(
        {"systemMessage": warn,
         "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": warn}},
        ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


FEHLER_WARNUNG = ("Uebergabe-Waechter: Pruefung fehlgeschlagen, Ziel nicht geprueft. "
                  "Der Kommentar geht raus; ob eine Uebergabe ein totes Ziel trifft, ist unbekannt.")


def _fehler():
    """Fail-open, aber laut: dieselbe Warn-JSON-Form wie die normale Warnung, Exit 0."""
    try:
        _ausgabe(FEHLER_WARNUNG)
    except Exception:
        try:
            sys.stderr.write("uebergabe_waechter_fehler: Hook ohne Pruefung; Kommentar geht raus\n")
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
