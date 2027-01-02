import re

_ENTRY = re.compile(r"^### (\d{4}-\d{2}-\d{2})")


def count_live_entries(text: str, stichtag: str) -> int:
    lines = text.split("\n")
    chron = None
    for i, l in enumerate(lines):
        if l.startswith("## Welle-Chronik"):
            chron = i
            break
    if chron is None:
        raise ValueError("keine Welle-Chronik-Sektion")
    entry_dates = []
    for i in range(chron + 1, len(lines)):
        if lines[i].startswith("## "):
            break                      # naechste ##-Sektion beendet die Chronik
        if lines[i].startswith("### "):
            m = _ENTRY.match(lines[i])
            entry_dates.append(m.group(1) if m else None)
    live = 0
    split_seen = False
    for d in entry_dates:
        if not split_seen:
            if d is not None and d < stichtag:
                split_seen = True      # erster zu alter Eintrag -> ab hier wandert alles
            else:
                live += 1              # undatiert ODER >= stichtag -> bleibt live
        else:
            if d is not None and d >= stichtag:
                raise ValueError("nicht-monotone Chronik")
    return live
