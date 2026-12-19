"""Rollenwerte einer Ticket-Sitzung: ein Blatt-Modul fuer `nachzug.py`, `ticket_sitzung.py`, `orca_ticket.py`.

Innen gelten nur `manager`, `planer`, `ticket` (E1d, Hans' Wort 2026-12-18, Ticket #4712). Die alten Werte
`chef` und `mini` und die Auftragsdatei-Anfaenge "Chef:"/"Mini:" werden an vier Einlese-Grenzen gelesen und
sofort uebersetzt: Auftragsdatei (`rolle_aus_auftragstext`), Schalter `--rolle` (`rolle_normalisieren_schalter`),
Wechsel-Datei `neustart_selbst.json` (`rolle_normalisieren`), Pi-Werkzeug (eigene Zeile in ks_sitzung.js).
Geschrieben wird nur neu; einzige Ausnahme ist `rolle_draht` (Draht zu einem anderen Rechner).

Nur Standard-Bibliothek (`re`, `argparse`): kein Git, kein Import eines KS-Skripts, damit der Meldungs-Hook
(`nachzug.py`) das Modul ohne die Kosten von `ticket_sitzung` nutzen kann.
"""
import argparse
import re

ROLLE_MANAGER, ROLLE_PLANER, ROLLE_TICKET = "manager", "planer", "ticket"
ROLLEN = (ROLLE_MANAGER, ROLLE_PLANER, ROLLE_TICKET)
ROLLEN_DELEGATOR = (ROLLE_MANAGER, ROLLE_PLANER)

# Alt-Wert-Stelle 1 (nur Lesen): alter Rollenwert -> neuer. Rueckbau in E1e.
ALIASE = {"chef": ROLLE_MANAGER, "mini": ROLLE_PLANER}

# Die EINE Anfang-Tabelle der Auftragsdatei (`## Rolle`, erste Zeile); "Chef:"/"Mini:" sind alte Dateien.
ANFAENGE = (("Manager:", ROLLE_MANAGER), ("Chef:", ROLLE_MANAGER),
            ("Planer:", ROLLE_PLANER), ("Mini:", ROLLE_PLANER), ("Ticket-Sitzung:", ROLLE_TICKET))

# Alt-Wert-Stelle 2: Draht zu einem anderen Rechner. Grund: Der Klon dort (Razer, Mini-PC) hat eine von hier
# unbekannte Fassung und wird nicht automatisch nachgezogen; alte UND neue Klone nehmen den Alt-Wert an.
# Systemgrenze, darum erlaubter Fallback. Rueckbau in E1e (wenn beide Klone nachgezogen sind).
_DRAHT = {ROLLE_MANAGER: "chef", ROLLE_PLANER: "mini", ROLLE_TICKET: ROLLE_TICKET}


def rolle_normalisieren(wert):
    """None -> None; alt oder neu -> neu; alles andere ValueError (nie still raten)."""
    if wert is None:
        return None
    if wert in ROLLEN:
        return wert
    if wert in ALIASE:
        return ALIASE[wert]
    raise ValueError("unbekannte Rolle %r; erlaubt: %s (alt: chef, mini — weiter angenommen)"
                     % (wert, ", ".join(ROLLEN)))


def rolle_normalisieren_schalter(text):
    """argparse-`type`: wie `rolle_normalisieren`, Fehler als ArgumentTypeError (Exit 2, Liste der Werte)."""
    try:
        return rolle_normalisieren(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def rolle_aus_auftragstext(text):
    """Kanonischer Wert aus dem Abschnitt `## Rolle` einer Auftrag.md oder None (nie eine Rolle raten)."""
    treffer = re.search(r"^## Rolle\n(.*)$", text.replace("\r\n", "\n"), re.MULTILINE)
    if not treffer:
        return None
    zeile = treffer.group(1).strip()
    for anfang, rolle in ANFAENGE:
        if zeile.startswith(anfang):
            return rolle
    return None


def rolle_draht(wert):
    """EINZIGE Rueck-Uebersetzung: neuer (oder alter) Wert -> Alt-Wert fuer den Draht zu einem anderen
    Rechner (manager->chef, planer->mini, ticket->ticket). None -> None. Unbekannt: ValueError."""
    kanon = rolle_normalisieren(wert)
    return None if kanon is None else _DRAHT[kanon]
