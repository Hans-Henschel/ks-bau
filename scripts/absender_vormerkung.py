"""Absender-Marke fuer Ticket-Kommentare; Vormerkung in W10.3 abgebaut.

Der Modulname bleibt fuer die bestehenden Importe erhalten. Kein Dateizugriff.
"""
import os
import re

SESSION_ENV = "ORCA_AGENT_SESSION_ID"
# Quelle: Repository des Herzschlag-Workflows .github/workflows/ks-herzschlag.yml.
HERZSCHLAG_REPO = "Hans-Henschel/kalter-stern"
# Wert/Quelle: Bauplan W9.2, Endmarke ohne Doppelpunkt; nur die letzte Marke
# wird entfernt, samt angehaengtem Absatztrenner. Sonst bleibt der Text bytegleich.
SITZUNGSMARKE_RE = re.compile(r"(?:\r?\n\r?\n)?<!-- ks-sitzung ([^\s<>]+) -->\s*\Z")


def marke_abtrennen(text):
    """(Text ohne letzte Endmarke, Sitzungs-ID oder None); keine Marken-Erzeugung."""
    treffer = SITZUNGSMARKE_RE.search(text)
    return (text[:treffer.start()], treffer.group(1)) if treffer else (text, None)


def sitzungsmarke(sitzung=None) -> str:
    """Gueltige Sitzungs-Endmarke, sonst still leer; Versand niemals blockieren."""
    try:
        if sitzung is None:
            sitzung = os.environ.get(SESSION_ENV)
        # Eigenes ID-Muster; dieses schlanke Modul importiert herzschlag nicht.
        if not isinstance(sitzung, str) or re.fullmatch(r'[^\s<>]+', sitzung) is None:
            return ''
        return f'\n\n<!-- ks-sitzung {sitzung} -->'
    except Exception:
        # Expliziter Total-Guard an der Versandgrenze, ohne Fehlerausgabe/Ablage.
        return ''


def mit_sitzungsmarke(text) -> str:
    """Nur nichtleeren Versandtext markieren; den Urtext nicht veraendern."""
    try:
        return text + sitzungsmarke() if text else text
    except Exception:
        # Auch eine unlesbare Umgebung darf den Versand nicht verhindern.
        return text
