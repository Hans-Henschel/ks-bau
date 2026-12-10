#!/usr/bin/env python3
"""SYS-RUHE-01 E4 - Marken-Leser (Plan BAUPLAN_SYS-RUHE-01, Halt 4 freigegeben).

Ein Ticket beginnt jeden Bericht mit einer Marke; der Stop-Hook der Ticket-Sitzung prueft das beim
Zug-Ende (`scripts/nachzug.py _bericht`). Kein Git-Import (eine Ticket-Sitzung zahlt kein Git).

E7.11d (#2678): Der Weckruf-Parser (`notizen`, `nur_zwischenstand`, `lesbar` und ihre Regexe) ist
abgehaengt; er lag im Archiv als `ruhe_parser_auszug.py`. Er las die Notiz-Huellen
der Claude-Desktop-App; in Orca kommt dieser Weckruf nicht an.
"""
import re

MARKEN = ("FERTIG", "BLOCKER", "ENTSCHEIDUNG", "ZWISCHENSTAND")
ANFANG = re.compile(r'[\s*_#>]*(?P<marke>%s)\b' % "|".join(MARKEN))


def marke_von(text):                      # E4 (Zug-Ende) und E5 (Hook)
    t = ANFANG.match(text or "")
    return t.group("marke") if t else None
