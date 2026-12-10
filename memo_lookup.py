"""Gemeinsames Memo-Pflege-Modul fuer ks-doc-sweep Hausmeister-Stufe-3 (W-HM-3).

Single-Source fuer Memo-Pflege-Edits (REGEL 11 Ein-Werkzeug):
  - dedup_doppel_heading(): entfernt die zweite identische Heading-/Bullet-Zeile,
    die der Waechter Check 11 als Doppel meldet. Idempotent.
  - flag_memo_outdated(): fuegt einen Hinweis-Block am Memo-Anfang ein, wenn
    der Waechter (Check 12 Sub-Check 3) das zugehoerige Konzept als juenger
    erkennt. KEIN blindes Stand-Header-Edit — Hans-Action-Trigger.

Skopus-Begruendung (Codex-Direct-CLI Pre-Welle 2026-06-07, W-HM-3):
  Befund 6 — Mapping-Etiketten wurden in der Allowlist semantisch falsch
  zugeordnet. Wir korrigieren die Etiketten + bauen NUR die zwei Memo-Pfade,
  die der Waechter heute wirklich detektiert:
    Heading/Bullet-Doppel → Memo-Doppel-Bereinigung
    Memo-Sync-Verdacht    → Memo-veraltet-Hinweis (Stand-Header NICHT blind)

  Echte Geklaert-Streichung + Konzept-Pointer-Pflege wandern in W-HM-4 mit
  eigener Waechter-Erweiterung (heute keine Detektion vorhanden).

Beide Funktionen sind LOCK-AGNOSTISCH (Lock/Commit/PROT macht ks-doc-sweep
Schritt 5), analog `bauplan_lookup.set_welle_marker_to_done` /
`ideen_lookup.move_idea_to_done`. UTF-8-Pflicht, atomic-write via
utils.atomic_write_text.

Reissleinen (Codex-Befund 3 — Multi-Layout-Heterogenitaet):
  - dedup_doppel_heading entfernt NUR die eine duplizierte Zeile selbst,
    nicht den Block darunter. Sub-Content unter dem Heading bleibt unberuehrt.
    Wenn der Anker mehr als 2× erscheint → ambiguous (report-only), nicht raten.
  - flag_memo_outdated fuegt einen klar markierten Hinweis-Block ein und
    haengt nie an die Stand-Header-Zeile — Auto-Korrektur waere blind, weil
    Konzept-mtime-juenger-als-Memo nicht zwingend Memo-veraltet bedeutet
    (Tippfehler-Commits, kosmetische Pointer-Updates, ...).
"""
import re
import sys
from datetime import date as _date_cls
from pathlib import Path

# Helper-Modul-Pfad analog ideen_lookup.py / bauplan_lookup.py (Hauptordner-Konvention).
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

try:
    from utils import atomic_write_text  # Atomic-Write Pflicht
except Exception:
    atomic_write_text = None  # Fallback nur fuer Tests ohne utils-Path


__all__ = [
    "dedup_doppel_heading",
    "flag_memo_outdated",
]


# --- I/O-Primitive --------------------------------------------------------

def _read_text(path):
    return open(path, encoding="utf-8").read()


def _write_text(path, text):
    """Atomic-Write via utils.atomic_write_text wenn verfuegbar, sonst tempfile-os.replace."""
    if atomic_write_text is not None:
        atomic_write_text(path, text, label="MEMO-LOOKUP")
        return
    # Fallback (Tests ohne utils-Path): tempfile + os.replace
    import os
    import tempfile
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".memo_tmp_", suffix=".md")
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


# --- Memo-Doppel-Bereinigung ---------------------------------------------

_HEADING_RE = re.compile(r"^#{2,}\s+")
_BULLET_RE = re.compile(r"^[-*]\s+")


def _is_heading_anker(anker):
    """True wenn der Anker mit `##` oder mehr Hashes beginnt (Heading-Doppel)."""
    return bool(_HEADING_RE.match(anker.strip()))


def _is_bullet_anker(anker):
    """True wenn der Anker mit `-` oder `*` beginnt (Bullet-Doppel)."""
    return bool(_BULLET_RE.match(anker.strip()))


def _canon_bullet(line):
    """Canonical-Form fuer Bullet-Matching (analog hygiene_checks.py Check 11)."""
    return re.sub(r"\s+", " ", re.sub(r"^[-*]\s+", "", line.strip())).strip()


def dedup_doppel_heading(memo_path, doppel_anker, dry_run=True):
    """Entfernt das zweite Vorkommen einer duplizierten Heading-/Bullet-Zeile.

    Der Waechter Check 11 liefert pro Doppel:
      head_norm  (z.B. `"## §A — Hans-Frage"`)
      ODER
      canon-Bullet (z.B. `"Punkt X ist offen"`, ohne `- `-Prefix)
    Wir akzeptieren beide Formen: Heading-Anker matched gegen `^##+\\s+...`,
    Bullet-Anker matched gegen die Canonical-Form jeder `[-*]\\s+...`-Zeile.

    Reissleine (Codex-Befund 3):
      - Genau 2 Vorkommen → zweites entfernen, idempotent.
      - 3+ Vorkommen → `ambiguous` (report-only, kein Raten welches stehen bleibt).
      - 1 Vorkommen → `already_unique` (kein Doppel mehr, schon aufgeraeumt).
      - 0 Vorkommen → `not_found`.
      - Sub-Content unter einem Heading wird NICHT mit-geloescht, nur die Zeile.

    Args:
      memo_path: Pfad zur Memo-Datei.
      doppel_anker: Die zu deduplizierende Zeile (vom Waechter geliefert).
        Akzeptiert sowohl `"## §A — ..."` als auch `"§A — ..."` (canonical bullet).
      dry_run: True → preview, False → schreiben.

    Status-Returns:
      would_dedup     — dry_run: zweites Vorkommen identifiziert, schreibt NICHT.
      deduped         — Live-Edit, zweites Vorkommen entfernt.
      already_unique  — nur 1 Vorkommen, kein Doppel.
      not_found       — Anker findet sich gar nicht im Memo.
      ambiguous       — 3+ Vorkommen, kein Auto-Edit.
    """
    import os
    if not os.path.isfile(memo_path):
        return {"status": "not_found", "reason": "memo_file_missing"}

    text = _read_text(memo_path)
    lines = text.split("\n")
    anker = (doppel_anker or "").strip()
    if not anker:
        return {"status": "not_found", "reason": "empty_anker"}

    # Mode-Detection: Heading-Anker (mit `##`-Prefix) oder Bullet-Anker (canonical)?
    # Heading kommt als `## §A — Hans-Frage` (mit Hashes); Bullet als
    # canonical-Form OHNE `-`/`*`-Prefix (hygiene_checks.py _canonical_bullet strippt es).
    if _is_heading_anker(anker):
        mode = "heading"
    elif _is_bullet_anker(anker):
        # Falls Anker doch mit `- ` oder `* ` reinkommt — auf canonical normalisieren.
        anker = _canon_bullet(anker)
        mode = "bullet"
    else:
        mode = "bullet"  # Default: canonical Bullet-Form (ohne Prefix-Marker)

    matches = []  # Liste von (line_idx, original_line)
    for idx, ln in enumerate(lines):
        stripped = ln.strip()
        if mode == "heading":
            if stripped == anker:
                matches.append((idx, ln))
        else:  # mode == "bullet"
            # Nur echte Bullet-Zeilen pruefen (verhindert False-Positive auf
            # Fliesstext der zufaellig dieselbe Phrase enthaelt).
            if not _BULLET_RE.match(stripped):
                continue
            if _canon_bullet(ln) == anker:
                matches.append((idx, ln))

    if not matches:
        return {"status": "not_found", "anker": anker, "mode": mode}
    if len(matches) == 1:
        return {"status": "already_unique", "anker": anker, "mode": mode}
    if len(matches) > 2:
        return {
            "status": "ambiguous",
            "anker": anker,
            "mode": mode,
            "count": len(matches),
            "reason": "3+ Vorkommen, Auto-Dedup waere Raten",
        }

    # Exakt 2 Treffer: zweiten entfernen (nur die Zeile selbst).
    second_idx, second_line = matches[1]
    first_idx = matches[0][0]
    preview = (
        f"- (Zeile {second_idx + 1}) {second_line}\n"
        f"+ (entfernt — Erstvorkommen Zeile {first_idx + 1} bleibt)"
    )
    if dry_run:
        return {
            "status": "would_dedup",
            "anker": anker,
            "mode": mode,
            "first_line": first_idx + 1,
            "second_line_removed": second_idx + 1,
            "removed_text": second_line,
            "preview": preview,
        }

    # Live-Edit: zweites Vorkommen rauswerfen.
    del lines[second_idx]
    new_text = "\n".join(lines)
    _write_text(memo_path, new_text)
    return {
        "status": "deduped",
        "anker": anker,
        "mode": mode,
        "first_line": first_idx + 1,
        "second_line_removed": second_idx + 1,
        "removed_text": second_line,
    }


# --- Memo-veraltet-Hinweis -----------------------------------------------

# Hinweis-Block-Marker — idempotenz-Anker. Doku-Header (`#`-Title) NICHT
# anfassen — der Hinweis sitzt zwischen Doku-Header und Hauptinhalt.
_HINWEIS_PREFIX = "> ⚠ **Memo-Veraltet-Hinweis"


def _build_hinweis_block(konzept_basename, datum):
    """Baut die Hinweis-Zeile in der vom Brief vorgegebenen Form.

    Format-Pflicht (Brief W-HM-3 Schritt 1):
      > ⚠ **Memo-Veraltet-Hinweis (YYYY-MM-DD):** Konzept `KONZEPT_{basename}.md`
      wurde nach diesem Memo geändert — bitte manuell prüfen ob Memo-Inhalt
      noch synchron.
    """
    return (
        f"> ⚠ **Memo-Veraltet-Hinweis ({datum}):** Konzept "
        f"`KONZEPT_{konzept_basename}.md` wurde nach diesem Memo geändert — "
        f"bitte manuell prüfen ob Memo-Inhalt noch synchron."
    )


def _find_existing_hinweis_for(text, konzept_basename):
    """Findet existierende Hinweis-Zeile fuer dieses Konzept (Idempotenz-Anker).

    Liefert die Zeile (str) oder None. Verschiedene Konzepte = additive
    Hinweise erlaubt; gleiche basename = already_flagged.
    """
    needle = f"`KONZEPT_{konzept_basename}.md`"
    for ln in text.split("\n"):
        if ln.startswith(_HINWEIS_PREFIX) and needle in ln:
            return ln
    return None


def _find_insert_point(text):
    """Findet den char-Index, an dem der Hinweis-Block eingefuegt wird.

    Strategie (defensiv, Codex-Befund 3 Multi-Layout):
      - Wenn die erste nicht-leere Zeile ein Top-Heading (`#`) ist:
        nach dem Top-Heading + einer Leerzeile einfuegen.
      - Sonst: ganz am Anfang einfuegen.

    Wir editieren NIE die Stand-Header-Zeile, auch wenn sie als erste
    Inhaltszeile auftaucht — der Hinweis-Block kommt sauber davor.
    """
    lines = text.split("\n")
    insert_after_line = -1  # default: ganz am Anfang
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        # Erste nicht-leere Zeile: Top-Heading?
        if s.startswith("# ") and not s.startswith("## "):
            insert_after_line = idx
        break

    if insert_after_line < 0:
        return 0  # ganz am Anfang
    # char-Position direkt NACH dem Top-Heading-Zeile-Ende (inkl. \n)
    pos = 0
    for i in range(insert_after_line + 1):
        nl = text.find("\n", pos)
        if nl == -1:
            return len(text)
        pos = nl + 1
    return pos


def flag_memo_outdated(memo_path, konzept_basename, dry_run=True, datum=None):
    """Fuegt einen Memo-Veraltet-Hinweis-Block am Memo-Anfang ein.

    REGEL — KEIN blindes Stand-Header-Edit. Der Hinweis ist ein klar markierter
    Block (Quote-Zeile mit ⚠-Marker), der Hans beim naechsten Memo-Besuch
    triggert, manuell zu pruefen ob das Memo noch synchron ist.

    Idempotenz:
      - Gleicher konzept_basename schon geflagt → already_flagged.
      - Verschiedene Konzepte → additiv (mehrere Hinweise erlaubt, alle Quellen
        sichtbar).

    Args:
      memo_path: Pfad zur Memo-Datei.
      konzept_basename: Basename des juengeren Konzepts ohne Prefix/Suffix
        (z.B. `"I_X"` fuer `KONZEPT_I_X.md`). Waechter Check 12 Sub-Check 3
        liefert das in der beschreibung als `Konzept-Base <basename>`.
      dry_run: True → preview, False → schreiben.
      datum: ISO-Datum (`YYYY-MM-DD`). Default = heute.

    Status-Returns:
      would_flag      — dry_run: Hinweis identifiziert, schreibt NICHT.
      flagged         — Live-Edit, Hinweis-Block eingefuegt.
      already_flagged — Hinweis fuer dieses Konzept ist schon im Memo.
      not_found       — Memo-Datei existiert nicht.
    """
    import os
    if not os.path.isfile(memo_path):
        return {"status": "not_found", "reason": "memo_file_missing"}

    if not konzept_basename:
        return {"status": "not_found", "reason": "empty_konzept_basename"}

    datum = datum or _date_cls.today().isoformat()

    text = _read_text(memo_path)
    existing = _find_existing_hinweis_for(text, konzept_basename)
    if existing is not None:
        return {
            "status": "already_flagged",
            "konzept_basename": konzept_basename,
            "existing_line": existing,
        }

    hinweis_line = _build_hinweis_block(konzept_basename, datum)
    insert_pos = _find_insert_point(text)

    # Block-Form: Leerzeile davor + Hinweis-Zeile + Leerzeile danach
    # (Markdown-konform, sodass nachfolgender Inhalt nicht ans Blockquote angesetzt wird).
    block = f"\n{hinweis_line}\n\n"

    preview = f"+ {hinweis_line}"
    if dry_run:
        return {
            "status": "would_flag",
            "konzept_basename": konzept_basename,
            "datum": datum,
            "hinweis_line": hinweis_line,
            "insert_pos": insert_pos,
            "preview": preview,
        }

    new_text = text[:insert_pos] + block + text[insert_pos:]
    _write_text(memo_path, new_text)
    return {
        "status": "flagged",
        "konzept_basename": konzept_basename,
        "datum": datum,
        "hinweis_line": hinweis_line,
    }
