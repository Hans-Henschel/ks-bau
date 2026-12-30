"""SYS-COCKPIT-01 W17-1: Abnahme-Sperre fuer gelandete sichtbare Cockpit-Aenderungen.

Ohne Seiteneffekte: Git-Lesung und Kommentare reicht der Aufrufer herein. Form der Zeile und
Sichtbar-Regel: docs/tech/SCRIPTS.md, Abschnitt "Abnahme-Sperre".
"""
import re
from datetime import datetime
from fnmatch import fnmatch

from absender_vormerkung import marke_abtrennen

KOPF = "ABNAHME COCKPIT "
# Ausschlussliste, damit neue Cockpit-Dateien von selbst erfasst sind.
AUSNAHMEN = ("*_start.py", "cockpit_umstellen.py", "pruefen_e15.py", "messung_detailseiten.py", "vergleich_*")
_NIE_GUELTIG = ("durch die sitzung", "halte-tafel", "vorläufig")


def sichtbar(pfad):
    ordner, _, name = pfad.rpartition("/")
    treffer = (pfad.startswith("tools/cockpit/") or pfad == "config/uebersetzer_freigabe.json"
               or (ordner == "scripts" and fnmatch(name, "cockpit_*.py")))
    return treffer and not any(fnmatch(name, muster) for muster in AUSNAHMEN)


def _juengste_sichtbare(git, nr):
    """(PR-Nummer, Commit-Zeit) der juengsten sichtbaren Landung oder None; Git-Fehler wirft der Aufrufer."""
    ausgabe = git("log", "origin/main", "--first-parent", "--merges", "--extended-regexp",
                  f"--grep=from [^ ]+/ticket/{nr}-", "-m", "--name-only", "--no-renames",
                  "--format=@%H %cI %s")
    kopf = None
    for zeile in ausgabe.splitlines():
        if zeile.startswith("@"):
            m = re.match(rf"@[0-9a-f]+ (\S+) Merge pull request #(\d+) from [^ ]+/ticket/{nr}-", zeile)
            kopf = (m.group(2), datetime.fromisoformat(m.group(1))) if m else None
        elif kopf is not None and sichtbar(zeile.strip('"')):
            return kopf
    return None


def _feld(zeilen, name):
    return next((z[len(name) + 1:].strip() for z in zeilen if z.startswith(name + ":")), "")


def _ja(zeilen):
    m = re.fullmatch(r"[„\"“](.*)[“\"”]\s*·\s*\d{4}-\d{2}-\d{2}\s*·\s*\S.*", _feld(zeilen, "Ja"))
    if m is None:
        return False
    wort = m.group(1).strip().lower()
    if re.match(r"ja\b", wort):
        return True
    return bool(re.search(r"\bja\b", wort)) and not re.search(r"\b(nein|nicht|kein\w*)\b", wort)


def _kacheln_vollstaendig(zeilen):
    """Mindestens eine Kachel, und jede mit Name und drei Saetzen oder Fundstelle."""
    starts = [i for i, zeile in enumerate(zeilen) if zeile.startswith("Kachel:")]
    for i, ende in zip(starts, starts[1:] + [len(zeilen)]):
        name, *fundstelle = re.split(r"·\s*Sätze:", zeilen[i][len("Kachel:"):], maxsplit=1)
        if not name.strip():
            return False
        if fundstelle and fundstelle[0].strip():
            continue
        if not all(_feld(zeilen[i + 1:ende], feld) for feld in ("Sagt", "Tue", "Laie")):
            return False
    return bool(starts)


def _gueltig(kommentar, nr, pr, zeit):
    text = marke_abtrennen(kommentar["body"])[0]
    zeilen = [z.rstrip() for z in text.splitlines()]
    erste = f"{KOPF}#{nr} stand=ks-bau#{pr}"
    if zeilen[0] not in (erste, erste + " ohne-sicht"):
        return False
    # Ein Codezaun heisst: eingefuegtes Formbeispiel, keine Abnahme.
    if "```" in text or "~~~" in text:
        return False
    if datetime.fromisoformat(kommentar["createdAt"].replace("Z", "+00:00")) <= zeit:
        return False
    # Kachel-Namen und Saetze duerfen die Wendungen tragen, alle anderen Zeilen nicht.
    rest = "\n".join(z for z in zeilen if not z.startswith(("Kachel:", "Sagt:", "Tue:", "Laie:"))).lower()
    if any(wort in rest for wort in _NIE_GUELTIG) or not _ja(zeilen):
        return False
    if zeilen[0].endswith(" ohne-sicht"):
        return bool(_feld(zeilen, "Grund"))
    return (bool(_feld(zeilen, "Foto")) and _kacheln_vollstaendig(zeilen)
            and [z for z in zeilen if z.startswith("Nicht gezeigt")] == ["Nicht gezeigt: keine"])


def pruefen(nr, git, kommentare):
    """None = frei, sonst Fund mit Handgriff. `kommentare()` wird nur bei sichtbarer Landung gerufen.

    Eine unlesbare Git-Historie wirft (lauter Ausfall beim Aufrufer).
    """
    landung = _juengste_sichtbare(git, nr)
    if landung is None:
        return None
    pr, zeit = landung
    try:
        abnahmen = [k for k in kommentare() if k["body"].startswith(KOPF)]
        # Es zaehlt der juengste ABNAHME-Kommentar.
        if abnahmen and _gueltig(max(reversed(abnahmen), key=lambda k: k["createdAt"]), nr, pr, zeit):
            return None
    except (Exception, SystemExit) as exc:  # Systemgrenze gh: unlesbar sperrt, nie frei.
        return f"Abnahme nicht lesbar, erneut versuchen (sichtbare Landung ks-bau#{pr}: {exc})"
    return (f"Abnahme fehlt: am Ticket #{nr} steht kein gueltiger Kommentar "
            f"'{KOPF}#{nr} stand=ks-bau#{pr}' mit Ja-Zeile (Form: docs/tech/SCRIPTS.md, Abnahme-Sperre)")
