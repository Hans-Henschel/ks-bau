"""Absender-Marke fuer Ticket-Kommentare; Vormerkung in W10.3 abgebaut.

Der Modulname bleibt fuer die bestehenden Importe erhalten. Kein Dateizugriff.
"""
import os
import re

SESSION_ENV = "ORCA_AGENT_SESSION_ID"
# Quelle: Repository des Herzschlag-Workflows .github/workflows/ks-herzschlag.yml.
HERZSCHLAG_REPO = "Hans-Henschel/kalter-stern"


def sitzungsmarke(sitzung=None) -> str:
    """Gueltige Sitzungs-Endmarke, sonst still leer; Versand niemals blockieren."""
    try:
        if sitzung is None:
            sitzung = os.environ.get(SESSION_ENV)
        # Eigenes Muster vermeidet den Zirkel mit herzschlag.marke_abtrennen().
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
