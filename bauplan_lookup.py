"""Gemeinsames Bauplan-Pflege-Modul fuer ks-doc-sweep Hausmeister-Stufe-2 (W-HM-2a).

Single-Source fuer Bauplan-Pflege-Edits (REGEL 11 Ein-Werkzeug):
  - sync_stand_zeile(): pflegt `**Stand:** YYYY-MM-DD (...)`-Zeile, 1-zeilig, <250 Zeichen
   - set_welle_marker_to_done(): setzt Welle-Status in der Hans-Uebersicht-Tabelle auf `✅`

Beide Funktionen sind LOCK-AGNOSTISCH (Lock/Commit/PROT macht ks-doc-sweep Schritt 5),
analog `ideen_lookup.move_idea_to_done`. UTF-8-Pflicht, atomic-write ueber utils.atomic_write_text.

Tabellen-Header-Parsing: drei Layouts in echten Bauplaenen verbreitet
  - `| Phase | Welle | Status | Was sich fuer Dich aendert |`   (AN-Bauplan)
  - `| Welle | Was   | Status | Was sich fuer Dich aendert |`   (Hausmeister-Bauplan)
  - `| Welle | Status | Was sich fuer Dich aendert |`            (Shoot-UI-Bauplan)
Welle- und Status-Spalten werden aus dem Header gelesen, NICHT als feste Index angenommen.

Hausordnung-Anker:
  - Stand-Zeile: regeln/plan_doc_hausordnung.md §3.1 + §3.4 (1-zeilig, Stand-Marker)
  - Welle-Status: §3.1 "Wellen in Reihenfolge" + Hans-Uebersicht hygiene_checks.py Check 1
"""
import re
import sys
from pathlib import Path

# Helper-Modul-Pfad analog ideen_lookup.py (Hauptordner-Konvention)
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

try:
    from utils import atomic_write_text  # Atomic-Write Pflicht
except Exception:
    atomic_write_text = None  # Fallback nur fuer Tests ohne utils-Path


# --- Stand-Zeile ----------------------------------------------------------

# `**Stand:** <text>` am Datei-Anfang. STAND_RE matched die volle Zeile inkl.
# Marker; Soll-Form: `**Stand:** YYYY-MM-DD (...)` 1-zeilig <250 Zeichen.
_STAND_RE = re.compile(r"^\*\*Stand:\*\*[^\n]*", flags=re.MULTILINE)
# Status-Marker innerhalb der Stand-Zeile (Hausordnung §3.4: NICHT erlaubt) —
# wird beim Mehrzeilig/Veraltet-Fall geloescht und durch saubere Form ersetzt.
_STAND_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
MAX_STAND_VISIBLE = 250


def _read_text(path):
    return open(path, encoding="utf-8").read()


def _write_text(path, text):
    """Atomic-Write via utils.atomic_write_text wenn verfuegbar, sonst tempfile-os.replace."""
    if atomic_write_text is not None:
        atomic_write_text(path, text, label="BAUPLAN-LOOKUP")
        return
    # Fallback (Tests ohne utils-Path): tempfile + os.replace
    import os
    import tempfile
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".bauplan_tmp_", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _soll_stand_line(datum, welle_anker):
    """Baut die Soll-Form `**Stand:** YYYY-MM-DD (optional welle_anker)`."""
    if welle_anker:
        return f"**Stand:** {datum} ({welle_anker})"
    return f"**Stand:** {datum}"


def sync_stand_zeile(bauplan_path, datum, welle_anker=None, dry_run=True):
    """Pflegt die `**Stand:**`-Zeile eines Bauplans auf die Soll-Form (1-zeilig, <250 Zeichen).

    Status-Returns:
      already_current — Soll-Form schon exakt da, kein Edit.
      would_replace   — dry_run: zeigt preview (alt -> neu), schreibt NICHT.
      replaced        — Live-Edit, Soll-Form geschrieben.
      not_found       — keine `**Stand:**`-Zeile im File.
      ambiguous       — mehrere `**Stand:**`-Zeilen, kein Auto-Edit.
    """
    text = _read_text(bauplan_path)
    matches = list(_STAND_RE.finditer(text))
    if not matches:
        return {"status": "not_found"}
    if len(matches) > 1:
        return {"status": "ambiguous", "count": len(matches)}

    m = matches[0]
    old_line = m.group(0)
    new_line = _soll_stand_line(datum, welle_anker)

    if old_line == new_line:
        return {"status": "already_current"}

    preview = f"- {old_line}\n+ {new_line}"
    if dry_run:
        return {
            "status": "would_replace",
            "old": old_line,
            "new": new_line,
            "preview": preview,
        }

    new_text = text[:m.start()] + new_line + text[m.end():]
    _write_text(bauplan_path, new_text)
    return {
        "status": "replaced",
        "old": old_line,
        "new": new_line,
    }


# --- Welle-Status-Marker --------------------------------------------------

# Anker-Ueberschrift der Wellen-Tabelle. HEADING-FIRST (SYS-PLANORDNUNG-01 W7 B1a):
# die Tabelle steht in echten Bauplaenen unter `## Hans-Übersicht`, unter
# `## Schicht 1 — Hans-Übersicht` (Praefix vor dem Namen) ODER unter `## Wellen`
# (eigene Sektion vor einer separaten `## Hans-Übersicht` ohne Tabelle, z. B.
# BAUPLAN_SYS-BEFUNDAKTEN-01). Der alte Anker traf nur die erste Form; die
# Erweiterung ist rein additiv — `## Hans-Übersicht`/`Status` bleiben erste Wahl,
# damit `set_welle_marker_to_done` unveraendert weiterlaeuft (Regressions-Pflicht).
_HANS_UEB_RE = re.compile(
    r"^##\s+(?:.*Hans[-\s]?(?:Ü|Ue|U)bersicht\b|Wellen\b)", flags=re.MULTILINE)

# Signatur einer Wellen-Tabelle: eine Welle-Spalte UND eine Status-Spalte
# (`Status` · `Zustand` · `Stand` — dieselbe Namens-Toleranz wie `_col_index`
# der Zaehl-/Marker-Funktionen). So gewinnt eine technische Vortabelle vor der
# Hans-Übersicht nicht ueber die echte Wellen-Tabelle.
def _tabellen_signatur_ok(header_cols):
    return (_col_index(header_cols, "Welle") is not None
            and _col_index(header_cols, "Status", "Zustand", "Stand") is not None)


def _iter_tables(text, start, end):
    """Jede Markdown-Tabelle in `text[start:end]` als Dict yielden.

    Eine Tabelle = Header-Zeile (beginnt mit `|`) + Separator-Zeile (`|---|…`) +
    0..n Body-Zeilen (beginnen mit `|`). Dict-Form wie `_find_hans_uebersicht_table`
    frueher lieferte: header_line, sep_line, header_start (abs. char-Index der
    Header-Zeile), body_end (abs. char-Index nach der letzten `|`-Zeile), header_cols.
    """
    sep_re = re.compile(r"\|[\s\-:|]+\|\s*$")
    # Zeilen mit absoluten (start,end)-Offsets sammeln.
    zeilen = []
    pos = start
    while pos < end:
        nl = text.find("\n", pos)
        if nl == -1 or nl >= end:
            zeilen.append((pos, end))
            break
        zeilen.append((pos, nl))
        pos = nl + 1
    n = len(zeilen)
    k = 0
    while k < n - 1:
        ls, le = zeilen[k]
        header_line = text[ls:le]
        if header_line.startswith("|"):
            ss, se = zeilen[k + 1]
            sep_line = text[ss:se]
            if sep_line.startswith("|") and sep_re.match(sep_line):
                body_end = se
                m = k + 2
                while m < n:
                    bs, be = zeilen[m]
                    if text[bs:be].lstrip().startswith("|"):
                        body_end = be
                        m += 1
                    else:
                        break
                header_cols = [c.strip()
                               for c in header_line.strip().strip("|").split("|")]
                yield {
                    "header_line": header_line,
                    "sep_line": sep_line,
                    "header_start": ls,
                    "body_end": body_end,
                    "header_cols": header_cols,
                }
                k = m
                continue
        k += 1


def _find_hans_uebersicht_table(text):
    """Findet die Wellen-Tabelle (heading-first, Signatur-Fallback).

    Liefert das Tabellen-Dict (header_line, sep_line, header_start, body_end,
    header_cols) oder None, wenn keine signatur-passende Tabelle existiert.

    HEADING-FIRST (W7 B1a): zuerst jede Anker-Sektion (`## Hans-Übersicht` /
    `## Schicht 1 — Hans-Übersicht` / `## Wellen`) in Dokument-Reihenfolge; die
    erste darin gefundene Signatur-Tabelle gewinnt. NUR wenn keine Anker-Sektion
    eine traegt, greift der Fallback „erste Signatur-Tabelle im ganzen Dokument".
    Grund: eine technische Vortabelle VOR der Hans-Übersicht (z. B.
    BAUPLAN_W-BENCH-LEDGER-BRUCH-2) darf nicht gewinnen.
    """
    for anker in _HANS_UEB_RE.finditer(text):
        after = anker.end()
        naechste = re.search(r"^##\s", text[after:], flags=re.MULTILINE)
        sec_end = after + naechste.start() if naechste else len(text)
        for tbl in _iter_tables(text, after, sec_end):
            if _tabellen_signatur_ok(tbl["header_cols"]):
                return tbl
    # Fallback: erste Signatur-Tabelle irgendwo im Dokument.
    for tbl in _iter_tables(text, 0, len(text)):
        if _tabellen_signatur_ok(tbl["header_cols"]):
            return tbl
    return None


def _col_index(header_cols, *candidates):
    """Findet die Spalten-Position einer Spalte anhand mehrerer moeglicher Header-Namen.

    Case-insensitiv, exact match nach lower(). Liefert int oder None.
    """
    lower = [c.lower() for c in header_cols]
    for cand in candidates:
        c = cand.lower()
        if c in lower:
            return lower.index(c)
    return None


def set_welle_marker_to_done(bauplan_path, welle_id, date, dry_run=True):
    """Setzt die Status-Zelle auf `✅`; date bleibt der bestehende Aufrufparameter.

    Tabellen-Header-Parsing Pflicht (3 Layouts: Phase|Welle|Status|... ODER
    Welle|Was|Status|... ODER Welle|Status|...). Welle- und Status-Spalte werden
    aus dem Header bestimmt, nicht aus fester Position.

    Status-Returns:
      already_done                 — Status-Zelle schon `✅` (mit oder ohne Datum), kein Edit.
      would_set                    — dry_run: zeigt preview, schreibt NICHT.
      set                          — Live-Edit, Status-Zelle gesetzt.
      welle_not_in_table           — Welle-ID nicht in Welle-Spalte gefunden.
      no_hans_uebersicht_section   — Bauplan hat keine Hans-Uebersicht-Sektion.
      no_hans_uebersicht_table     — Sektion da, aber keine Tabelle.
      ambiguous                    — mehrere Tabellen-Zeilen mit derselben Welle-ID.
    """
    text = _read_text(bauplan_path)
    tbl = _find_hans_uebersicht_table(text)
    if tbl is None:
        # Unterscheidung Sektion-fehlt vs Sektion-aber-keine-Tabelle
        if not _HANS_UEB_RE.search(text):
            return {"status": "no_hans_uebersicht_section"}
        return {"status": "no_hans_uebersicht_table"}

    header_cols = tbl["header_cols"]
    welle_col = _col_index(header_cols, "Welle")
    status_col = _col_index(header_cols, "Status")
    if welle_col is None or status_col is None:
        return {"status": "no_hans_uebersicht_table", "reason": "header_columns_missing"}

    # Body-Zeilen sammeln, exact-match auf welle_id in welle_col
    # Wir erzeugen den Body neu durch Iteration ueber Zeilen ab nach dem Separator
    body_text = text[tbl["header_start"]:tbl["body_end"]]
    lines = body_text.split("\n")
    # lines[0] = header, lines[1] = sep, lines[2..] = data
    if len(lines) < 3:
        return {"status": "welle_not_in_table"}

    # data-line-indices (in `lines`) sammeln, die welle_id in welle_col exakt enthalten
    matches = []
    for i in range(2, len(lines)):
        ln = lines[i]
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if welle_col >= len(cells):
            continue
        # Welle-Spalte kann Markdown-Bold (`**W-X-1**`) enthalten — entfernen
        cell_text = re.sub(r"\*+", "", cells[welle_col])
        if cell_text.lstrip().startswith("↳"):
            continue
        # Exakte Kennung, auch in (ID, [Wellen-Bauplan](...)); kein Prefix-Match.
        cell_text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cell_text)
        if cell_text == welle_id or re.search(
                r"\(\s*" + re.escape(welle_id) + r"\s*(?:,|\))", cell_text):
            matches.append((i, cells))

    if not matches:
        return {"status": "welle_not_in_table", "welle_id": welle_id}
    if len(matches) > 1:
        return {"status": "ambiguous", "count": len(matches), "welle_id": welle_id}

    line_idx, cells = matches[0]
    if status_col >= len(cells):
        return {"status": "welle_not_in_table", "reason": "status_col_out_of_range"}

    old_status = cells[status_col]
    # Idempotenz: enthält Status bereits ✅, kein Edit
    if _fuehrender_marker(old_status) == "✅":
        return {"status": "already_done", "welle_id": welle_id, "old": old_status}

    new_status = "✅"
    cells[status_col] = new_status

    # Zeile rekonstruieren — Anzahl trailing/leading Pipes erhalten
    # Original-Zeile hat Form: `| a | b | c |` mit optional leading whitespace
    orig_line = lines[line_idx]
    leading_ws = orig_line[:len(orig_line) - len(orig_line.lstrip())]
    new_line = leading_ws + "| " + " | ".join(cells) + " |"

    preview = f"- {orig_line.strip()}\n+ {new_line.strip()}"
    if dry_run:
        return {
            "status": "would_set",
            "welle_id": welle_id,
            "old_status": old_status,
            "new_status": new_status,
            "preview": preview,
        }

    lines[line_idx] = new_line
    new_body = "\n".join(lines)
    new_text = text[:tbl["header_start"]] + new_body + text[tbl["body_end"]:]
    _write_text(bauplan_path, new_text)
    return {
        "status": "set",
        "welle_id": welle_id,
        "old_status": old_status,
        "new_status": new_status,
    }


# --- Fortschritt „X von Y Wellen" (SYS-PLANORDNUNG-01 W7 B1) ----------------

# Kanonische sechs Status-Marker fuer Neuschreibung, Papier-Check K und Hygiene C24:
# dokument_architektur.md §Bauplan-Form / vorlage_bauplan_header.md Zeichen-Liste.
# Nur ✅ erfuellt; ⭕ ist ein beendeter Lauf ohne erreichtes Ziel.
BAUPLAN_STATUS_MARKER = ("✅", "🔜", "📋", "⏸", "🔶", "⭕")
# Bestehender Lesevertrag des Fortschritts-Rechners (SYS-PLANORDNUNG-01 W7 B1):
# ❓ (BAUPLAN_SYS-BAUSYSTEM-01) und ➡️ (BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01)
# bleiben historische Eingaben, zaehlen nur in Y, nie in X. Keine Normalisierung
# und keine Erweiterung der kanonischen Schreib-/Tor-Liste. VS16-agnostisch.
_CANON_MARKER = BAUPLAN_STATUS_MARKER + ("❓", "➡")
# `❌ verworfen` und `~~durchgestrichene~~` Wellen zaehlen NICHT in Y — eine
# verworfene Welle wird nicht gebaut. `➡️` dagegen zaehlt (die Welle existiert
# weiter, nur ein anderes Set baut sie).
_MARKER_VERWORFEN = "❌"


def _fuehrender_marker(status):
    """Das FÜHRENDE lesbare Marker-Zeichen der Status-Zelle (nach Entfernen
    fuehrender Markdown-Sterne/Leerzeichen), sonst `None`.

    Anders als ein `in`-Test bestimmt so ein Marker AM ANFANG der Zelle den
    Zustand — ein `✅`/`🔜` im Fliesstext (z. B. `⏸ geparkt · Vorbedingung ✅ seit
    … erfuellt`) zaehlt NICHT mehr faelschlich als gebaut bzw. laufend. VS16-
    agnostisch ueber das Basis-Codepoint (`startswith` auf `⏸`/`➡` ignoriert ein
    evtl. folgendes U+FE0F, genau wie der `in`-Test auf `_CANON_MARKER`)."""
    s = str(status or "").lstrip("* \t")
    for m in _CANON_MARKER:
        if s.startswith(m):
            return m
    return None


def zaehle_welle_fortschritt(bauplan_path, mit_park=False):
    """Rechnet den Wellen-Fortschritt aus der Wellen-Tabelle eines Bauplans.

    Rueckgabe `(X, Y, laufend | None)` — X = Wellen mit `✅` in der
    Status-Zelle, Y = Wellen mit einem lesbaren Marker (sechs kanonische plus
    historische `❓`/`➡️`; ohne `❌`/durchgestrichen/↳), `laufend` = Zelltext
    der Welle mit `🔜`, ohne Hervorhebung und Link-Syntax (Name plus Klammer
    moeglich, keine garantierte ID; genau eine, sonst None).
    Mit `mit_park=True` ein vierter Wert `park`: die Anzahl Wellen mit
    fuehrendem `⏸` (Reha SYS-SCHLANK-01 E2b, D2 — Park-Etappen in der R8-
    Umrechnung); die bestehende Ruckgabe `(x, y, laufend)` bleibt unverändert.
    **NUR LESEND** — keine Datei wird geschrieben.

    `None`, wenn NICHT rechenbar: Datei nicht lesbar · keine signatur-passende
    Wellen-Tabelle · Tabelle ohne Welle-/Status-Spalte · KEINE Wellenzeile mit
    einem Marker in der Status-Zelle (Rechenbarkeit ohne Mindestzahl, B1d —
    schon 1 markierte Welle genuegt). Unbekannte Status-Zeilen werden uebersprungen,
    nicht umgeschrieben und machen die uebrigen Wellen nicht unzaehlbar.
    """
    try:
        text = _read_text(bauplan_path)
    except (OSError, UnicodeDecodeError):
        return None
    tbl = _find_hans_uebersicht_table(text)
    if tbl is None:
        return None
    header_cols = tbl["header_cols"]
    welle_col = _col_index(header_cols, "Welle")
    status_col = _col_index(header_cols, "Status", "Zustand", "Stand")
    if welle_col is None or status_col is None:
        return None

    body_text = text[tbl["header_start"]:tbl["body_end"]]
    lines = body_text.split("\n")
    x = y = park = 0
    laufend_kandidaten = []
    # lines[0] = Header, lines[1] = Separator, lines[2..] = Datenzeilen.
    for ln in lines[2:]:
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if welle_col >= len(cells) or status_col >= len(cells):
            continue
        # Welle-Zelle kann Markdown-Bold (`**W-X-1**`) tragen — entfernen.
        welle = re.sub(r"\*+", "", cells[welle_col]).strip()
        welle = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", welle)
        if not welle or welle.lstrip().startswith("↳"):
            continue                         # Trennzeile: leere Welle-Zelle
        status = cells[status_col]
        # `~~`-Durchstreichung NUR auf die Welle-ID-Zelle: eine echte Welle-Streichung
        # (`~~E6~~`) faellt raus, eine Historien-Streichung in Status/Beschreibung
        # (`~~🔨 Bau-Go~~` neben lebendem `✅`) NICHT — sonst verschwaende eine lebende
        # Welle faelschlich.
        if "~~" in cells[welle_col] or _MARKER_VERWORFEN in status:
            continue                         # verworfen/durchgestrichen: nicht in Y
        # FÜHRENDES Marker-Zeichen entscheidet — nicht ein Vorkommen irgendwo in der
        # Zelle (W7B B-Zählfix): ein `✅`/`🔜` im Fliesstext hinter einem anderen
        # Fuehrungs-Marker zaehlt sonst faelschlich (Zahl zu hoch). X, Y und die
        # 🔜-Erkennung ziehen konsistent am selben Fuehrungszeichen.
        fm = _fuehrender_marker(status)
        if fm is None:
            continue                         # bestehender Readervertrag: Zeile ueberspringen
        y += 1
        if fm == "✅":
            x += 1
        if fm == "⏸":
            park += 1
        if fm == "🔜":
            laufend_kandidaten.append(welle)
    if y == 0:
        return None                          # keine Marker-Zeile → nicht rechenbar
    # `läuft:`-Segment nur bei GENAU einer laufenden Welle (Vertrag: „läuft genau
    # eine Welle (🔜)"). Bei 0 oder >1 → kein eindeutig Laufendes → None.
    laufend = laufend_kandidaten[0] if len(laufend_kandidaten) == 1 else None
    if mit_park:
        return (x, y, laufend, park)
    return (x, y, laufend)
