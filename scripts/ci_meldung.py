"""Gemeinsame Actions-Warnung mit Job-Zusammenfassung (Standardbibliothek)."""
import os
import re
import sys


def ausfall_warnung(text, *, annotation=True, details=()):
    """ASCII-Annotation zurueckgeben und melden; pytest kann sie selbst ausgeben.

    Mit annotation=False nur die Job-Zusammenfassung schreiben, damit die
    Warnliste von pytest die Annotation genau einmal ins Job-Log traegt.
    details ergaenzt vollstaendige UTF-8-Befund-Zeilen im Summary-Codeblock
    ohne weitere Annotationen; der Zaun ist laenger als jede Backtick-Folge.
    Melde-Dateifehler aendern keinen Exit.
    """
    annotation_text = text.encode("ascii", "backslashreplace").decode("ascii")
    meldung = "::warning::" + annotation_text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if annotation:
        print(meldung)
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        try:
            with open(ziel, "a", encoding="utf-8") as f:
                f.write("- " + text + "\n")
                if details:
                    inhalt = "\n".join(details)
                    zaun = "`" * max(3, 1 + max((len(m.group()) for m in re.finditer(r"`+", inhalt)), default=0))
                    f.write("\n" + zaun + "\n" + inhalt + "\n" + zaun + "\n")
        except OSError:
            print("GITHUB_STEP_SUMMARY: Job-Zusammenfassung nicht beschreibbar", file=sys.stderr)
    return meldung


