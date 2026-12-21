"""Rollenwerte einer Ticket-Sitzung: Blatt-Modul fuer die Auftrags-Leser und orca_ticket.

Nur `manager`, `planer`, `ticket` werden gelesen und geschrieben (E1e, Ticket #4910).
Veraltete Auftrags-Anfaenge liefern keine Rolle, sondern eine gemeinsame Meldezeile.
Nur Standard-Bibliothek: kein Git und kein Import eines KS-Skripts im Meldungs-Hook.
"""
import re
import shlex

ROLLE_MANAGER, ROLLE_PLANER, ROLLE_TICKET = "manager", "planer", "ticket"
ROLLEN = (ROLLE_MANAGER, ROLLE_PLANER, ROLLE_TICKET)
ROLLEN_DELEGATOR = (ROLLE_MANAGER, ROLLE_PLANER)

ANFAENGE = (("Manager:", ROLLE_MANAGER), ("Planer:", ROLLE_PLANER), ("Ticket-Sitzung:", ROLLE_TICKET))
VERALTET_ANFAENGE = (("Chef:", "Manager:"), ("Mini:", "Planer:"))


def rolle_normalisieren(wert):
    """None -> None; gueltiger Wert unveraendert; sonst ValueError (nie still raten)."""
    if wert is None or wert in ROLLEN:
        return wert
    raise ValueError("unbekannte Rolle %r; erlaubt: %s" % (wert, ", ".join(ROLLEN)))


def _rollen_zeile(text):
    treffer = re.search(r"^## Rolle\n(.*)$", text.replace("\r\n", "\n"), re.MULTILINE)
    return treffer.group(1).strip() if treffer else ""


def rolle_aus_auftragstext(text):
    """Kanonischer Wert aus `## Rolle`, erste Zeile, oder None (nie eine Rolle raten)."""
    zeile = _rollen_zeile(text)
    for anfang, rolle in ANFAENGE:
        if zeile.startswith(anfang):
            return rolle
    return None


def rolle_veraltet_aus_auftragstext(text):
    """Veralteten Anfang erkennen, nie eine Rolle liefern oder uebersetzen."""
    zeile = _rollen_zeile(text)
    for alt, neu in VERALTET_ANFAENGE:
        if zeile.startswith(alt):
            return alt, neu
    return None


def veraltet_zeile(alt, neu, pfad):
    """Gemeinsamer Hinweis samt gezieltem Git-Bash-Befehl; auch Pfade mit Leerzeichen sicher zitieren."""
    ausdruck = r"/^## Rolle\r\?$/{n;s/^%s/%s/}" % (alt, neu)
    return ("Rollen-Zeile veraltet: ‚%s‘ → ‚%s‘ in Auftrag.md umstellen. Befehl: "
            "`sed -b -i '%s' %s`" % (alt, neu, ausdruck, shlex.quote(str(pfad))))
