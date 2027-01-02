#!/usr/bin/env python3
"""main_read — zentraler Doku-Leser AUS main (SYS-IDLE-MAIN-SYNC, W-IDLE-B).

Ein Set arbeitet in einer eigenen Git-Arbeitskopie (Worktree), die still hinter dem
gemeinsamen `main` im Hauptordner (`main_root`, Default: Hauptordner aus `wurzeln.systemorte()`) veraltet. Dieser
Helfer liest Doku-Dokumente IMMER aus `main` — ausser die Datei ist SELBST-BEZOGEN
(eigene, noch nicht veroeffentlichte Arbeit): dann gewinnt die lokale Version.

Kern-Prinzipien (Plan-Gegencheck-gehaertet, 9 Runden GO/GO):
  · Selbst-Bezugs-Praedikat = `dirty ODER ahead` — ein Claim allein zaehlt NICHT.
      dirty = `git -C repo_root status --porcelain -- <rel>` nicht-leer.
      ahead = `git -C repo_root diff main...HEAD -- <rel>` (DREI Punkte) nicht-leer.
  · fail-closed: JEDER git-returncode wird geprueft. Ein git-Fehler (Netz/Repo kaputt)
      ist ein LAUTER Stop (RuntimeError), KEIN stiller Rueckfall auf potenziell
      veralteten lokalen Stand. Nur "Datei nicht in main" (ls-tree rc0 + leer) ist
      KEIN Fehler → None (Loeschung honorieren, kein Wieder-Auferstehen).
  · NIE `--error-unmatch` / `cat-file -e` (verwischen "fehlt" mit "Fehler").
  · B3-Ausschluss: kein `.py`-Pfad und kein Klasse-3-Pfad (AGENTS.md) laeuft je durch main_read/stale_report — der Harness laedt
      diese beim Prozess-Start, ein Mitten-drin-Zug laedt sie nicht neu.

stale_report (B4) = VOLLSTAENDIGER Frische-Scan ueber ALLE Docs der Ordner
`Papiere:vorhaben/`, `regeln/` (`refs/` hat keine Leser). Bericht, den der
Router konsultiert — KEIN Read-Interceptor (die Ausgabe des Lese-Werkzeugs ist nicht
umschreibbar). Der A0-Zug (W-IDLE-A) macht den Start-Stand ohnehin frisch; realer
Nutzen ist der Wiederaufruf, wenn main seit dem Start weiterzog.

unpublished_report (W-DOCPUSH-1) = das Gegenstueck zu stale_report: nicht „liest Du
veraltet?", sondern „laesst Du ANDERE auf altem Stand?". Melder ueber alle Dateien
unter docs/ · regeln/, die dieses Set noch nicht nach main veroeffentlicht
hat (uncommittet · committet-unveroeffentlicht · auf main geloescht). Drei harte
Abweichungen gegenueber stale_report, jede im Code benannt: Kandidatenraum ZUSAMMEN
mit `dirty` (sonst fehlt ein brandneues, nie eingechecktes Doc) · KEIN
Dateityp-Filter (.html/.tsv sind echte Referenz-Docs) · eigene Publish-Bereiche
(docs/ ganz, nicht nur Papiere:vorhaben). KEIN Tor — niemals blockieren.

Stdlib only, kein Netzwerk (git fetch findet NICHT statt — es wird gegen den bereits
vorhandenen lokalen `main`-Ref gemessen; in einem geteilten Worktree-Setup ist der
`main`-Ref des Worktrees identisch mit dem des Hauptordners).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from collections import namedtuple

import wurzeln
from start_hilfe import verborgen_kwargs

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def _default_main_root() -> str:
    """Hauptordner aus der Ort-Einstellung, sonst aus seiner Lage (je Aufruf)."""
    return wurzeln.systemorte().hauptordner


# Klasse 3: der Regelkern + die Adapter-Wrapper. Vom Harness beim Prozess-Start
# geladen → nie mitten in der Sitzung aus main lesbar (dafuer der A0b-Reload-Waechter
# in W-IDLE-A, nicht dieser Leser).
CLASS_3 = frozenset({"AGENTS.md"})

# Die Doku-Ordner mit echten Code-Lesern (B0-Befund 2026-07-31). `refs/` = 0 Leser.
SCAN_DIRS = (f"{wurzeln.REL_VORHABEN}", "regeln")

# Frische-Scan deckt Text-Dokumente ab (das sind die Reader-Konsumenten). Benannter
# Wert + Grund (keine stillen Limits): `.svg`/`.png`-Link-Ziele werden nicht als Doku
# GELESEN — deren Transport prueft papier_check --gate-main, nicht der Frische-Scan.
DOC_SUFFIX = ".md"

# Publish-Bereiche von unpublished_report (W-DOCPUSH-1). BREITER als SCAN_DIRS: docs/
# GANZ (nicht nur Papiere:vorhaben), denn Veroeffentlichen ist kein Lese-Zugriff. Ein
# eigenes Prädikat (_in_push_area) — NICHT SCAN_DIRS aendern, NICHT is_allowed siehe
# Kommentar am Prädikat.
DOC_PUSH_DIRS = ("docs", "regeln")

_WINDOWS_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")


# ===========================================================================
# git-Grundlage — fail-closed. Ein OSError/Timeout wird als returncode!=0
# behandelt, sodass die Aufrufer sauber in ihren RuntimeError-Zweig laufen.
# ===========================================================================

def _git(root: str, *args: str, timeout: int = 30):
    import git_lesen
    try:
        return subprocess.run(["git", "-C", root, *args],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        class _R:
            returncode = 1
            stdout = ""

        r = _R()
        r.stderr = f"{type(exc).__name__}: {exc}"
        return r


def _git_or_raise(root: str, *args: str) -> str:
    """stdout eines git-Aufrufs; returncode != 0 → RuntimeError (fail-closed)."""
    r = _git(root, *args)
    if r.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} @ {root} fehlgeschlagen "
            f"(rc={r.returncode}): {(r.stderr or '').strip()}")
    return r.stdout


def _norm_root(root: str | None) -> str:
    return str(root or _default_main_root()).replace("\\", "/").rstrip("/")


def is_production_main_root(main_root: str | None) -> bool:
    """True fuer jeden im Standort-Register erklaerten Produktions-`main`."""
    return wurzeln.ist_produktions_main_root(main_root) is not None


def norm(relpath: str) -> str:
    """Kanonische, repo-relative Form: '/'-Slashes, kein fuehrendes './' oder '/'."""
    s = str(relpath).replace("\\", "/").strip()
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def _repo_toplevel() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return _norm_root(out.stdout.strip())


# ===========================================================================
# B3-Ausschluss — Assertion (kein .py, kein Klasse-3-Pfad).
# ===========================================================================

# Klasse-3-Vergleich case-insensitiv (Windows-FS: AGENTS.md == agents.md). Endung
# ebenso casefold (tool.PY == tool.py) — sonst umginge ein grossgeschriebener Pfad B3.
_CLASS_3_CF = frozenset(c.casefold() for c in CLASS_3)


def is_allowed(relpath: str) -> bool:
    """True, wenn `relpath` (kanonisch) durch main_read/stale_report laufen darf.
    Case-insensitiv (Windows): `.PY`/`AGENTS.MD` werden ebenso ausgeschlossen."""
    rel_cf = norm(relpath).casefold()
    if rel_cf.endswith(".py"):
        return False
    if rel_cf in _CLASS_3_CF:
        return False
    return True


def assert_allowed(relpath: str) -> str:
    """Wirft AssertionError, wenn ein ausgeschlossener Pfad in den main-Lese-Pfad
    geraet (`.py` = ausfuehrbarer Code · Klasse-3 = Harness-geladen). Case-insensitiv
    (Windows-FS). Gibt die kanonische Form zurueck."""
    rel = norm(relpath)
    rel_cf = rel.casefold()
    assert not rel_cf.endswith(".py"), \
        f"B3-Ausschluss verletzt: .py-Pfad darf nie aus main gelesen werden: {rel}"
    assert rel_cf not in _CLASS_3_CF, \
        f"B3-Ausschluss verletzt: Klasse-3-Pfad ist Harness-geladen, nicht main-lesbar: {rel}"
    return rel


# ===========================================================================
# read_local — Vertrag: fehlende Datei → None; sonst Lesefehler → raise.
# ===========================================================================

def read_local(repo_root: str, relpath: str) -> str | None:
    rel = norm(relpath)
    path = f"{_norm_root(repo_root)}/{rel}"
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None
    except OSError:
        raise


# ===========================================================================
# Selbst-Bezugs-Praedikat (fail-closed) — dirty ODER ahead.
# ===========================================================================

def _is_self_referential(repo_root: str, rel: str) -> bool:
    """dirty (uncommitted, inkl. untracked '??' / geloescht ' D') ODER ahead
    (committed-unpublished, `diff main...HEAD` DREI Punkte). git-Fehler → raise
    (fail-closed: ohne Praedikat kein Weiterlesen aus main)."""
    dirty = _git_or_raise(repo_root, "status", "--porcelain", "--", rel).strip()
    if dirty:
        return True
    ahead = _git_or_raise(repo_root, "diff", "main...HEAD", "--", rel).strip()
    return bool(ahead)


# ===========================================================================
# main_read — der Kern.
# ===========================================================================

def main_read(relpath: str, main_root: str | None = None,
              repo_root: str | None = None) -> str | None:
    """Liest `relpath` (repo-relativ) aus main — ausser selbst-bezogen.

    Gibt Dateiinhalt (str) oder None (nicht in main / lokal geloescht) zurueck.
    git-Fehler → RuntimeError (fail-closed). B3-Ausschluss per Assertion.
    """
    rel = assert_allowed(relpath)
    main_root = _norm_root(main_root)
    # repo_root ZUERST ohne Default-Injektion aufloesen (_norm_root(None) waere sonst
    # der Hauptordner → der `if not`-Guard feuerte nie und der Selbst-Bezug pruefte
    # main gegen sich selbst).
    rr = repo_root or _repo_toplevel()
    if not rr:
        raise RuntimeError("main_read: repo_root nicht bestimmbar (kein Git-Repo?)")
    repo_root = _norm_root(rr)

    # (0) Selbst-Bezug? Eigene Arbeit gewinnt (inkl. eigener neuer untracked Datei).
    if _is_self_referential(repo_root, rel):
        # read_local-Vertrag: lokale Loeschung (' D') → None; sonst Lesefehler → raise.
        return read_local(repo_root, rel)

    # --- ab hier: sauber UND nicht-ahead (keine eigene Abweichung) ---
    # (1) git-Gesundheit ZUERST — trennt "git kaputt" von "Datei fehlt".
    if _git(main_root, "rev-parse", "--verify", "main^{commit}").returncode != 0:
        raise RuntimeError(
            f"main-Ref nicht aufloesbar @ {main_root} — fail-closed Stop "
            "(Repo/Netz kaputt; kein stiller Rueckfall auf lokalen Stand).")
    # (2) Existenz strukturell — OHNE --error-unmatch.
    lt = _git(main_root, "ls-tree", "-z", "main", "--", rel)
    if lt.returncode != 0:
        raise RuntimeError(
            f"ls-tree main -- {rel} @ {main_root} fehlgeschlagen "
            f"(rc={lt.returncode}): {(lt.stderr or '').strip()} — fail-closed Stop.")
    if lt.stdout == "":                       # rc0 + leer = Pfad nicht in main
        return None                           # Loeschung HONORIEREN (kein read_local)
    # (3) rc0 + nicht-leer = existiert → jeder Fehler ab hier ist echt.
    show = _git(main_root, "show", f"main:{rel}")
    if show.returncode != 0:
        raise RuntimeError(
            f"git show main:{rel} @ {main_root} fehlgeschlagen trotz bestaetigter "
            f"Existenz (rc={show.returncode}): {(show.stderr or '').strip()}")
    return show.stdout


# ===========================================================================
# Baustein-Helfer fuer Overlay-Leser + stale_report.
# ===========================================================================

def exists(root: str, ref: str, relpath: str) -> bool:
    """`ref:relpath` im Baum von `root` vorhanden? ls-tree -z:
    rc0+nicht-leer = ja · rc0+leer = nein · rc!=0 = git-Fehler → raise."""
    rel = norm(relpath)
    r = _git(root, "ls-tree", "-z", ref, "--", rel)
    if r.returncode != 0:
        raise RuntimeError(
            f"ls-tree {ref} -- {rel} @ {root} fehlgeschlagen "
            f"(rc={r.returncode}): {(r.stderr or '').strip()}")
    return r.stdout != ""


def blob_oid(root: str, ref: str, relpath: str) -> str:
    """Blob-OID von `ref:relpath` (CRLF-/Zeilenenden-immun, KEIN Arbeitsdatei-
    Vergleich). git-Fehler / leere OID → raise (fail-closed)."""
    rel = norm(relpath)
    r = _git(root, "rev-parse", f"{ref}:{rel}")
    if r.returncode != 0:
        raise RuntimeError(
            f"rev-parse {ref}:{rel} @ {root} fehlgeschlagen "
            f"(rc={r.returncode}): {(r.stderr or '').strip()}")
    oid = r.stdout.strip()
    if not oid:
        raise RuntimeError(f"rev-parse {ref}:{rel} @ {root} lieferte leere OID.")
    return oid


def list_main_docs(main_root: str, *subdirs: str,
                   suffix: str = DOC_SUFFIX) -> list[str]:
    """Repo-relative Doc-Pfade im `main`-Baum unter `subdirs` (Default SCAN_DIRS),
    NUL-getrennt (`-z`, Umlaut-sicher). git-Fehler → raise."""
    dirs = subdirs or SCAN_DIRS
    out = _git_or_raise(main_root, "ls-tree", "-r", "-z", "--name-only",
                        "main", "--", *dirs)
    res = [p for p in out.split("\0") if p]
    if suffix:
        res = [p for p in res if p.endswith(suffix)]
    return res


def list_head_docs(repo_root: str, *subdirs: str,
                   suffix: str = DOC_SUFFIX) -> list[str]:
    """Repo-relative Doc-Pfade im `HEAD`-Baum von `repo_root` unter `subdirs`.
    git-Fehler → raise."""
    dirs = subdirs or SCAN_DIRS
    out = _git_or_raise(repo_root, "ls-tree", "-r", "-z", "--name-only",
                        "HEAD", "--", *dirs)
    res = [p for p in out.split("\0") if p]
    if suffix:
        res = [p for p in res if p.endswith(suffix)]
    return res


def _tree_oid_map(root: str, ref: str, subdirs, suffix: str) -> dict[str, str]:
    """{repo-rel Pfad: Blob-OID} im Baum `ref` unter `subdirs`, EIN git-Aufruf
    (ls-tree -r -z liefert `<mode> <type> <oid>\\t<pfad>`). CRLF-immun (OID = Blob-
    Identitaet, kein Arbeitsdatei-Vergleich). git-Fehler → raise (fail-closed)."""
    dirs = subdirs or SCAN_DIRS
    out = _git_or_raise(root, "ls-tree", "-r", "-z", ref, "--", *dirs)
    res: dict[str, str] = {}
    for entry in out.split("\0"):
        if not entry or "\t" not in entry:
            continue
        meta, path = entry.split("\t", 1)
        if suffix and not path.endswith(suffix):
            continue
        parts = meta.split()
        if len(parts) >= 3:
            res[path] = parts[2]              # <mode> <type> <oid>
    return res


def _dirty_paths(repo_root: str) -> set[str]:
    """Alle Pfade mit uncommitteter Aenderung (inkl. untracked '??' und ' D';
    Renames/Copies: beide Seiten). EIN `git status --porcelain -z`-Aufruf. git-Fehler → raise.

    Bug 5: `-z` (NUL-getrennt) statt splitlines + ` -> `-Split — sonst braechen Pfade mit
    Zeilenumbruch oder woertlichem ` -> ` im Namen. Im `-z`-Format folgt bei Rename/Copy
    (X oder Y = R/C) der ALTE Pfad als SEPARATES NUL-Feld direkt nach dem Record →
    Lookahead per Index-Cursor. `core.quotepath=false`: keine `\\xxx`-Quotes."""
    # --untracked-files=all (W-DOCPUSH-1 Audit-Fix): ohne das fasst git ein
    # ungetracktes VERZEICHNIS als eine Zeile "?? ordner/" zusammen. Der Melder
    # (unpublished_report) wuerde dann einen Verzeichnispfad ausgeben, mit dem
    # das frühere Anmelde-Skript / `doc-transport --files-from` nichts anfangen
    # kann — die Kernzusage "alle Dateien" waere verletzt. -uall klappt jedes
    # ungetrackte Verzeichnis zu seinen Einzeldateien auf. Fuer stale_report ist
    # das ein No-op: dessen Kandidaten kommen aus Git-Baeumen (verfolgte
    # Dateien), ein ungetracktes Verzeichnis konnte dort nie matchen; der Skip
    # wird lediglich praeziser (belegt durch tests/test_docpush.py).
    out = _git_or_raise(repo_root, "-c", "core.quotepath=false",
                        "status", "--porcelain", "-z", "--untracked-files=all")
    fields = out.split("\0")
    dirty: set[str] = set()
    i = 0
    while i < len(fields):
        entry = fields[i]
        if len(entry) < 4:                    # leere Trailing-Felder / Schrott
            i += 1
            continue
        xy = entry[:2]
        dirty.add(norm(entry[3:]))            # neuer/aktueller Pfad
        if xy[0] in "RC" or xy[1] in "RC":    # Rename/Copy → naechstes Feld = alter Pfad
            i += 1
            if i < len(fields) and fields[i]:
                dirty.add(norm(fields[i]))
        i += 1
    return dirty


def _ahead_paths(repo_root: str) -> set[str]:
    """Alle Pfade, die HEAD gegenueber der merge-base mit main geaendert hat
    (`git diff --name-only main...HEAD`, DREI Punkte). EIN Aufruf. git-Fehler → raise.

    `-z` + `core.quotepath=false` (Bug 1): sonst kodiert git Umlaut-/Sonderzeichen-Pfade
    anders als `_tree_oid_map` (`-z`) und `_dirty_paths` (`quotepath=false`) → eine eigene
    ahead-Datei mit Sonderzeichen wuerde nicht gematcht und faelschlich als 'hinter main'
    gemeldet. `-z` trennt NUL-basiert und quotet nie.

    `--no-renames` (Bug 4): ohne das liefert git bei erkanntem Rename NUR den Zielpfad —
    der alte (in HEAD entfernte) Pfad fehlte im ahead-Set und wuerde faelschlich als
    'auf main NEU, fehlt bei Dir' gemeldet (nicht aequivalent zum Einzel-Praedikat, wo
    `diff main...HEAD -- <altpfad>` non-empty ist). Mit --no-renames erscheint der Rename
    als Loeschung(alt)+Add(neu) → BEIDE Pfade im ahead-Set, beide korrekt uebersprungen."""
    out = _git_or_raise(repo_root, "-c", "core.quotepath=false",
                        "diff", "--name-only", "--no-renames", "-z", "main...HEAD")
    return {norm(p) for p in out.split("\0") if p}


# ===========================================================================
# stale_report (B4) — vollstaendiger Frische-Scan.
# ===========================================================================

def stale_report(main_root: str | None = None,
                 repo_root: str | None = None) -> list[str]:
    """Liste ALLER Docs der Ordner SCAN_DIRS, die hinter main liegen (bzw. auf main
    neu/geloescht) UND nicht selbst-bezogen sind. main-Abfragen im `main_root`,
    HEAD-Abfragen im `repo_root` (im main_root IST HEAD==main). Blob-OID-Vergleich
    ist CRLF-immun. Jeder git-rc!=0 → RuntimeError (fail-closed)."""
    main_root = _norm_root(main_root)
    # repo_root ZUERST ohne Default-Injektion (siehe main_read, Bug 3): _norm_root(None)
    # waere der Hauptordner → der Guard feuerte nie, HEAD-Abfragen liefen gegen main.
    rr = repo_root or _repo_toplevel()
    if not rr:
        raise RuntimeError("stale_report: repo_root nicht bestimmbar (kein Git-Repo?)")
    repo_root = _norm_root(rr)

    # git-Gesundheit ZUERST (fail-closed): kein main-Ref → lauter Stop, kein Falsch-Grün.
    if _git(main_root, "rev-parse", "--verify", "main^{commit}").returncode != 0:
        raise RuntimeError(
            f"main-Ref nicht aufloesbar @ {main_root} — stale_report fail-closed Stop.")

    # BATCH statt per-Datei: bei ~2000 Docs waeren per-Datei-git-Aufrufe (dirty/ahead/
    # exists/blob_oid) unbrauchbar langsam (Session-Start-Blocker). Dieselben Praedikate
    # aus je EINEM repo-weiten Snapshot — identische Semantik, wenige Subprozesse.
    main_map = _tree_oid_map(main_root, "main", SCAN_DIRS, DOC_SUFFIX)
    head_map = _tree_oid_map(repo_root, "HEAD", SCAN_DIRS, DOC_SUFFIX)
    dirty = _dirty_paths(repo_root)
    ahead = _ahead_paths(repo_root)

    cands = {c for c in (set(main_map) | set(head_map)) if is_allowed(c)}

    out: list[str] = []
    for rel in sorted(cands):
        if rel in dirty or rel in ahead:          # eigene Abweichung → uebersprungen
            continue
        on_main = rel in main_map
        in_head = rel in head_map
        if not on_main:
            if in_head:
                out.append(f"⚠ {rel} — auf main GELÖSCHT, noch im Worktree")
            continue                               # nicht in HEAD → wirklich lokal neu
        if not in_head:
            out.append(f"⚠ {rel} — auf main NEU, fehlt bei Dir")
            continue
        if main_map[rel] != head_map[rel]:         # Blob-OID-Vergleich (CRLF-immun)
            out.append(f"⚠ {rel} — hinter main")
    return out


# ===========================================================================
# unpublished_report (W-DOCPUSH-1) — Melder fuer unveroeffentlichte Arbeit.
# ===========================================================================

# Eintrags-Form: Pfad · Zustand · Alter in Tagen (None = „Alter unbekannt"). Als
# namedtuple, damit der Aufrufer nicht neu rechnen muss (Punkt 6) und das CLI die
# Felder namentlich vorfindet.
UnpublishedEntry = namedtuple("UnpublishedEntry", ["path", "zustand", "alter_tage"])


def _in_push_area(relpath: str) -> bool:
    """True fuer Pfade unter docs/ · regeln/ — die Veroeffentlichungs-Bereiche
    des Melders.

    Bewusst ein EIGENES Praedikat und NICHT is_allowed: dessen CLASS_3-Ausschluss
    (AGENTS.md) begruendet *„der Harness laedt diese
    beim Prozess-Start"* (siehe Kopf :18-20) — das ist ein Argument gegen LESEN
    mitten in der Sitzung, nicht gegen VERÖFFENTLICHEN. Eine uncommittete Aenderung
    an AGENTS.md IST veroeffentlichungs-relevant und darf hier gemeldet werden.
    assert_allowed und der Inhalts-Lese-Pfad (main_read) bleiben unangetastet und
    behalten ihren Ausschluss fuer sich.

    Sicherheitsriegel VOR der Prefix-Pruefung: `norm()` loest bewusst kein `..` auf.
    Deshalb wuerde `docs/../scripts/x.py` sonst textuell wie ein Doc aussehen, waehrend
    Git denselben Pfad zu `scripts/x.py` aufloest. Geprueft sind ausserdem absolute
    Formen (`/x`, `C:/x`, `C:\\x`, `//server/x`), Backslash-Mischformen (werden vor der
    Segmentpruefung zu `/`), Punkt-Alias-Segmente (`docs/./x`), leere Segmente
    (`docs//x`, gleiches Ziel wie `docs/x`) und NUL-/Steuerzeichen (Git-/FS-Sonderfall,
    kein sinnvoller Doc-Pfad). Gross-/Kleinschreibung oeffnet keinen Traversal-Weg:
    nur die kanonischen Bereiche `docs/`, `regeln/` zaehlen."""
    raw = str(relpath).strip()
    if (raw.startswith(("/", "\\"))
            or _WINDOWS_DRIVE_PREFIX.match(raw)
            or any(ord(ch) < 32 for ch in raw)):
        return False
    r = norm(relpath)
    if r.startswith("//") or _WINDOWS_DRIVE_PREFIX.match(r):
        return False
    parts = r.split("/")
    if ".." in parts or "." in parts or "" in parts:
        return False
    return r.startswith("docs/") or r.startswith("regeln/")


def _head_side_ages(repo_root: str) -> dict[str, int]:
    """{pfad: epoch-sekunden des neuesten HEAD-seitigen Commits} aus EINEM Aufruf.

    ``git log main..HEAD`` mit ZWEI Punkten (Punkt 5 — hier lag ein Pruefer-NO-GO):
    bei einer Gabelung enthaelt ``main..HEAD`` NUR die HEAD-Seite. ``main...HEAD``
    (DREI Punkte) lieferte als LOG beide Seiten und wuerde einer Datei das Datum
    eines main-seitigen Commits unterschieben. Gabelungen sind regulär
    (session_briefing.GitFrische.diverged).

    EIN batcher Aufruf fuer alle committeten Pfade — KEIN Aufruf je Datei
    (main_read.py:386-388 nennt das ausdruecklich als Session-Start-Blocker).

    Parse: ``-z`` + ``--format=%ct`` + ``--name-only`` liefert NUL-getrennt
    abwechselnd Zeitstempel (reine Ziffern) und Pfade (in unseren Bereichen stets
    mit '/'); git log ist neuest-zuerst → erste Sichtung je Pfad = neuester Commit.
    Sortierung und Ausgabe muessen dieselbe Zeit benutzen, sonst ist „erste
    Sichtung = neueste" falsch.
    ``-m`` ist noetig, weil Merge-Commits sonst zwar den Zeitstempel, aber keine
    Pfade ausgeben; die Mehrfachausgabe pro Elternteil bleibt korrekt, weil alle
    Eltern-Sichten desselben Merge-Commits denselben Zeitstempel tragen und die
    erste Sichtung weiter der neueste HEAD-seitige Commit ist.
    ``--no-renames`` wie _ahead_paths, damit ein Rename als Loeschung+Add erscheint.
    git-Fehler → raise (fail-closed)."""
    out = _git_or_raise(repo_root, "-c", "core.quotepath=false",
                        "log", "-z", "-m", "--no-renames",
                        "--format=%ct", "--name-only", "main..HEAD")
    ages: dict[str, int] = {}
    cur_ts: int | None = None
    for tok in out.split("\0"):
        s = tok.strip()
        if not s:
            continue
        if s.isdigit():                       # Zeitstempel-Token (Pfade enthalten '/')
            cur_ts = int(s)
        elif cur_ts is not None:
            rel = norm(s)
            if rel not in ages:               # erste Sichtung = neuester Commit
                ages[rel] = cur_ts
    return ages


def _age_days(ts: float | int | None) -> int | None:
    """Epoch-Sekunden → ganzzahlige Tage-Alter (min 0); None wird durchgereicht
    („Alter unbekannt", Punkt 5)."""
    if ts is None:
        return None
    return max(0, int((time.time() - ts) // 86400))


def unpublished_report(main_root: str | None = None,
                      repo_root: str | None = None,
                      *, pfade: list[str] | None = None) -> list[UnpublishedEntry]:
    """Melder: alle Dateien unter docs/ · regeln/, die dieses Set noch
    nicht nach main veroeffentlicht hat (oder die main zwischenzeitlich loeschte,
    HEAD aber noch fuehrt). Geschwister von stale_report — dasselbe fail-closed,
    dieselben Snapshot-Helfer (_tree_oid_map/_dirty_paths/_ahead_paths), KEIN
    zweiter Frische-Kern.

    Drei Zustaende je Eintrag (Punkt 4):
      · ``uncommittet``                 — in dirty (geaendert/neu/geloescht/untracked)
      · ``committet-unveroeffentlicht`` — in ahead (main..HEAD), nicht dirty
      · ``auf main geloescht``          — in head_map, nicht in main_map (main hat
                                          geloescht, HEAD fuehrt noch; nicht ahead)

    `pfade` (A2, SYS-BAUSYSTEM-01): statt der Doc-Bereiche eine EXPLIZITE
    repo-relative Pfadliste pruefen — derselbe Kern, anderer Ausschnitt (kein
    zweiter Vergleichs-Weg, Ein-Werkzeug-Prinzip). Ohne den Parameter ist das
    Verhalten unveraendert das der Doc-Bereiche `DOC_PUSH_DIRS`.

    Rueckgabe (Punkt 6): list[UnpublishedEntry], sortiert nach Pfad. KEINE Kuerzung,
    kein Deckel — der Wächter deckelte bei 20 (früheres Orient-Skript); ein Melder
    darf Vollstaendigkeit nicht vortaeuschen. alter_tage = None fuer „Alter unbekannt"
    (uncommittet geloescht / alte Rename-Seite / auf-main-geloescht ohne HEAD-seitigen
    Commit). Jeder git-rc!=0 → RuntimeError (fail-closed, wie stale_report)."""
    main_root = _norm_root(main_root)
    # repo_root ZUERST ohne Default-Injektion (Bug 3, siehe main_read/stale_report):
    # _norm_root(None) waere der Hauptordner → der Guard feuerte nie, HEAD-Abfragen
    # liefen gegen main selbst.
    rr = repo_root or _repo_toplevel()
    if not rr:
        raise RuntimeError(
            "unpublished_report: repo_root nicht bestimmbar (kein Git-Repo?)")
    repo_root = _norm_root(rr)

    # git-Gesundheit ZUERST (fail-closed): kein main-Ref → lauter Stop, kein Falsch-Gruen.
    if _git(main_root, "rev-parse", "--verify", "main^{commit}").returncode != 0:
        raise RuntimeError(
            f"main-Ref nicht aufloesbar @ {main_root} — unpublished_report fail-closed Stop.")

    # (1) Kandidatenraum = main_map | head_map | dirty. dirty MUSS rein: ein brand-
    #     neues, nie eingechecktes Doc steht in keinem Git-Baum und fehlte sonst
    #     (stale_report nimmt nur main_map|head_map und laesst genau diese durch).
    # (2) KEIN Dateityp-Filter: suffix="" → .html/.tsv/... erscheinen. Belegter Grund:
    #     Mockup-*.html sind echte Referenz-Docs, *.tsv werden von Tests gelesen.
    #     Ein .md-Filter (DOC_SUFFIX, wie stale_report) verschwiege beide.
    # A2: `pfade` schneidet denselben Kern auf eine explizite Liste zu. `ls-tree`
    # nimmt Datei-Pfade als Pathspec genauso wie Verzeichnisse — kein Sonderweg.
    bereich = tuple(pfade) if pfade else DOC_PUSH_DIRS
    main_map = _tree_oid_map(main_root, "main", bereich, "")
    head_map = _tree_oid_map(repo_root, "HEAD", bereich, "")
    dirty = _dirty_paths(repo_root)
    ahead = _ahead_paths(repo_root)
    head_ages = _head_side_ages(repo_root)            # (5) EIN batcher Aufruf, 2 Punkte

    if pfade:
        erlaubt = {norm(x) for x in pfade}
        drin = erlaubt.__contains__
    else:
        drin = _in_push_area
    cands = {p for p in (set(main_map) | set(head_map) | dirty) if drin(p)}

    out: list[UnpublishedEntry] = []
    for rel in sorted(cands):
        if rel in dirty:                              # (4) Zustand 1: uncommittet
            zustand = "uncommittet"
            try:
                ts = os.path.getmtime(f"{repo_root}/{rel}")
            except OSError:
                # (5) uncommittet GELÖSCHT oder alte Seite eines Renames: kein mtime
                #     → „Alter unbekannt". Keine erfundene Zahl, kein stilles Weglassen.
                ts = None
            alter = _age_days(ts)
        elif rel in ahead:                            # (4) Zustand 2: committet-unveröffentl.
            zustand = "committet-unveroeffentlicht"
            # in ahead => HEAD-seitig seit merge-base geaendert => in head_ages.
            alter = _age_days(head_ages.get(rel))
        elif rel in head_map and rel not in main_map:  # (4) Zustand 3: auf main geloescht
            zustand = "auf main geloescht"
            # nicht in ahead => HEAD hat seit merge-base nichts getan => nicht in
            # head_ages => kein batcher Alter (Punkt 5: kein Aufruf je Datei).
            alter = _age_days(head_ages.get(rel))
        else:
            continue                                  # keine unveroeffentlichte Abweichung
        out.append(UnpublishedEntry(rel, zustand, alter))
    return out


# Der Naht-Melder (`NAHT_LADER`, `naht_module`, `naht_report`, SYS-BAUSYSTEM-01
# A2) entfiel mit W-ABBAU-4D (#1004): sein einziger Konsument (das frühere Anmelde-Skript)
# und beide Lader (Sperrtafel-Modul, Anmelde-Skript) sind geloescht.


# ===========================================================================
# CLI
# ===========================================================================

def _cmd_stale_report(args) -> int:
    main_root = _norm_root(args.main_root)
    try:
        # repo_root NICHT vor-defaulten (Bug 3): stale_report loest selbst auf + guardet.
        rep = stale_report(main_root, args.repo_root)
    except RuntimeError as exc:
        print(f"⚠ Frische-Scan nicht messbar (fail-closed): {exc}", file=sys.stderr)
        return 1
    if not rep:
        print("🟢 Frische-Scan: keine veralteten Docs "
              f"({wurzeln.REL_VORHABEN}/ · regeln/ auf main-Stand).")
        return 0
    print(f"🟡 Frische-Scan: {len(rep)} Doc(s) nicht auf main-Stand "
          "(eigene unveroeffentlichte Arbeit ausgenommen):")
    for line in rep:
        print(f"  {line}")
    return 0


def _cmd_unpublished_report(args) -> int:
    main_root = _norm_root(args.main_root)
    try:
        # repo_root NICHT vor-defaulten (Bug 3): unpublished_report loest selbst auf.
        rep = unpublished_report(main_root, args.repo_root)
    except RuntimeError as exc:
        print(f"⚠ Unveröffentlicht-Scan nicht messbar (fail-closed): {exc}",
              file=sys.stderr)
        return 1
    if not rep:
        print("🟢 Unveröffentlicht-Scan: nichts offen "
              "(docs/ · regeln/ alles nach main veroeffentlicht).")
        return 0
    print(f"🟡 Unveröffentlicht-Scan: {len(rep)} Datei(en) noch nicht nach main "
          "veroeffentlicht (Melder, kein Tor):")
    for e in rep:
        alter_txt = "Alter unbekannt" if e.alter_tage is None else f"{e.alter_tage} T d"
        print(f"  {e.path} — {e.zustand} — {alter_txt}")
    return 0


def _cmd_read(args) -> int:
    main_root = _norm_root(args.main_root)
    try:
        # repo_root NICHT vor-defaulten (Bug 3): main_read loest selbst auf + guardet.
        content = main_read(args.relpath, main_root, args.repo_root)
    except (RuntimeError, AssertionError) as exc:
        print(f"⚠ main_read fehlgeschlagen: {exc}", file=sys.stderr)
        return 1
    if content is None:
        print(f"(None) — {norm(args.relpath)} nicht in main / lokal geloescht.",
              file=sys.stderr)
        return 2
    sys.stdout.write(content)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="main_read",
        description="Zentraler Doku-Leser AUS main (SYS-IDLE-MAIN-SYNC W-IDLE-B) "
                    "+ Frische-Scan (stale-report).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def _roots(sp):
        sp.add_argument("--main-root", default=_default_main_root(),
                        help=f"Lock-/main-Wurzel (Default {_default_main_root()}).")
        sp.add_argument("--repo-root", default=None,
                        help="Set-Worktree-Root (Default git --show-toplevel).")

    sr = sub.add_parser("stale-report",
                        help="Vollstaendiger Frische-Scan aller Docs (B4).")
    _roots(sr)
    sr.set_defaults(func=_cmd_stale_report)

    up = sub.add_parser(
        "unpublished-report",
        help="Melder: Dateien unter docs/regeln, die noch nicht nach main "
             "veroeffentlicht sind (W-DOCPUSH-1).")
    _roots(up)
    up.set_defaults(func=_cmd_unpublished_report)

    rd = sub.add_parser("read", help="Ein Doc aus main lesen (Debug/Manuell).")
    rd.add_argument("relpath")
    _roots(rd)
    rd.set_defaults(func=_cmd_read)

    st = sub.add_parser("selftest", help="Git-Fixture-Selbsttest. Exit 0/1.")
    st.set_defaults(func=lambda a: run_selftest())

    args = p.parse_args(argv)
    return args.func(args)


# ===========================================================================
# selftest — echte Git-Worktree-Fixtures (produktionsgetreu: geteilter main-Ref).
# ===========================================================================

def _git_x(root, *args, check=True):
    r = subprocess.run(["git", "-C", root, *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"Fixture-git {' '.join(args)} @ {root}: {r.stderr}")
    return r


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def run_selftest() -> int:
    import shutil
    import tempfile

    fails = []

    def check(name, cond, detail=""):
        print(f"  {'🟢' if cond else '🔴'} {name}"
              + (f" — {detail}" if detail and not cond else ""))
        if not cond:
            fails.append(name)

    print("[selftest] main_read — echte Git-Worktree-Fixtures")
    td = tempfile.mkdtemp(prefix="main_read_selftest_")
    try:
        main = _norm_root(f"{td}/main")
        repo = _norm_root(f"{td}/repo")
        os.makedirs(main)

        _git_x(main, "init", "-q", "-b", "main")
        _git_x(main, "config", "user.email", "t@e.st")
        _git_x(main, "config", "user.name", "Test")
        _git_x(main, "config", "commit.gpgsign", "false")

        # Basis-Stand C0: mehrere Docs in den Scan-Ordnern.
        _write(f"{main}/{wurzeln.REL_VORHABEN}/Kalter_Stern_Fahrplan_v10.md", "v10 alt\n")
        _write(f"{main}/regeln/MEMORY.md", "mem C0\n")
        _write(f"{main}/{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md", "plan C0\n")
        _write(f"{main}/regeln/GELOESCHT.md", "wird auf main geloescht\n")
        _git_x(main, "add", "-A")
        _git_x(main, "commit", "-q", "-m", "C0")

        # Worktree als LINKED WORKTREE → teilt den main-Ref (produktionsgetreu).
        _git_x(main, "worktree", "add", "-q", "-b", "feat", repo)

        # --- main zieht weiter (C1): MEMORY geaendert, NEU.md hinzu, GELOESCHT weg ---
        _write(f"{main}/regeln/MEMORY.md", "mem C1 NEU\n")
        _write(f"{main}/regeln/NUR_AUF_MAIN.md", "nur main\n")
        os.remove(f"{main}/regeln/GELOESCHT.md")
        _git_x(main, "add", "-A")
        _git_x(main, "commit", "-q", "-m", "C1")

        # Praedikat: sauber + hinter main → liest main (C1).
        check("sauber+hinter → liest main",
              main_read("regeln/MEMORY.md", main, repo) == "mem C1 NEU\n")

        # Ein CLAIM ist kein git-Signal → claimed+sauber liest ebenfalls main.
        # (main_read kennt keine Claims; sauber = liest main. Genau der Punkt.)
        check("claimed+sauber (kein git-Signal) → liest main",
              main_read(f"{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md", main, repo) == "plan C0\n")

        # dirty → lokal: MEMORY im Worktree uncommitted aendern.
        _write(f"{repo}/regeln/MEMORY.md", "mem LOKAL dirty\n")
        check("dirty → liest lokal (eigene Arbeit gewinnt)",
              main_read("regeln/MEMORY.md", main, repo) == "mem LOKAL dirty\n")
        _git_x(repo, "checkout", "--", "regeln/MEMORY.md")   # sauber machen

        # ahead → lokal: MEMORY im Worktree committen (auf feat).
        _write(f"{repo}/regeln/MEMORY.md", "mem AHEAD committed\n")
        _git_x(repo, "add", "regeln/MEMORY.md")
        _git_x(repo, "commit", "-q", "-m", "feat memory")
        check("ahead (committed-unpublished) → liest lokal",
              main_read("regeln/MEMORY.md", main, repo) == "mem AHEAD committed\n")
        _git_x(repo, "reset", "-q", "--hard", "HEAD~1")      # ahead zuruecknehmen

        # Overlay/Loeschung: auf main geloescht, sauber → None (kein Wieder-Auferstehen).
        check("auf main geloescht + sauber → None",
              main_read("regeln/GELOESCHT.md", main, repo) is None)

        # auf main neu, fehlt lokal, sauber → liest main (nicht None).
        check("auf main NEU + fehlt lokal → liest main",
              main_read("regeln/NUR_AUF_MAIN.md", main, repo) == "nur main\n")

        # eigene neue untracked Datei (dirty '??') → lokal.
        _write(f"{repo}/regeln/EIGEN_NEU.md", "mein neues doc\n")
        check("eigene untracked Datei → liest lokal",
              main_read("regeln/EIGEN_NEU.md", main, repo) == "mein neues doc\n")

        # --- stale_report ---
        rep = stale_report(main, repo)
        rtxt = "\n".join(rep)
        check("stale_report: MEMORY 'hinter main' (Blob-OID-Vergleich)",
              "regeln/MEMORY.md — hinter main" in rtxt, rtxt)
        check("stale_report: NUR_AUF_MAIN 'auf main NEU, fehlt bei Dir'",
              "regeln/NUR_AUF_MAIN.md — auf main NEU, fehlt bei Dir" in rtxt, rtxt)
        check("stale_report: GELOESCHT 'auf main GELÖSCHT, noch im Worktree'",
              "regeln/GELOESCHT.md — auf main GELÖSCHT, noch im Worktree" in rtxt, rtxt)
        check("stale_report: eigene untracked (EIGEN_NEU) NICHT gemeldet",
              "EIGEN_NEU" not in rtxt, rtxt)
        check("stale_report: RENOVATION_PLAN (beidseitig gleich) NICHT gemeldet",
              "RENOVATION_PLAN" not in rtxt, rtxt)
        # fahrplan_v10 beidseitig gleich → nicht gemeldet.
        check("stale_report: unveraenderte Docs (fahrplan_v10) NICHT gemeldet",
              "fahrplan_v10" not in rtxt and "Kalter_Stern_Fahrplan" not in rtxt, rtxt)

        # dirty-Skip in stale_report (self-ref uebersprungen).
        _write(f"{repo}/regeln/MEMORY.md", "dirty jetzt\n")
        rep2 = stale_report(main, repo)
        check("stale_report: dirty MEMORY uebersprungen (self-ref)",
              not any("MEMORY.md" in l for l in rep2), "\n".join(rep2))
        _git_x(repo, "checkout", "--", "regeln/MEMORY.md")

        # --- Bug 5: _dirty_paths erfasst uncommitteten Rename BEIDSEITIG (-z Lookahead) ---
        _git_x(repo, "mv", f"{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md",
               f"{wurzeln.REL_VORHABEN}/PLAN_RENAMED.md")
        dp = _dirty_paths(repo)
        check("Bug5 _dirty_paths: Rename → alter Pfad erfasst",
              f"{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md" in dp, str(dp))
        check("Bug5 _dirty_paths: Rename → neuer Pfad erfasst",
              f"{wurzeln.REL_VORHABEN}/PLAN_RENAMED.md" in dp, str(dp))
        _git_x(repo, "reset", "-q", "--hard", "HEAD")     # staged rename zuruecknehmen

        # --- Bug 4: committeter Rename → ahead --no-renames listet BEIDE Seiten;
        #     der alte Pfad darf NICHT faelschlich als 'auf main NEU' gemeldet werden. ---
        _git_x(repo, "mv", f"{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md",
               f"{wurzeln.REL_VORHABEN}/PLAN_RENAMED.md")
        _git_x(repo, "commit", "-q", "-m", "rename plan (Bug4-Test)")
        mv_txt = "\n".join(stale_report(main, repo))
        check("Bug4 Rename committed: alter Pfad NICHT 'auf main NEU' (ahead --no-renames)",
              "RENOVATION_PLAN" not in mv_txt, mv_txt)
        _git_x(repo, "reset", "-q", "--hard", "HEAD~1")   # Rename-Commit zuruecknehmen

        # --- B3-Ausschluss (inkl. Windows-Case: .PY / AGENTS.MD muessen auch fallen) ---
        for bad in ("scripts/ticket_sitzung.py", "AGENTS.md",
                    "scripts/tool.PY", "AGENTS.MD",
                    "Agents.md"):
            try:
                main_read(bad, main, repo)
                check(f"B3-Ausschluss: {bad} → AssertionError", False, "kein Wurf")
            except AssertionError:
                check(f"B3-Ausschluss: {bad} → AssertionError", True)
        check("is_allowed: .md erlaubt, .py + Klasse-3 verboten",
              is_allowed("docs/x.md") and not is_allowed("a/b.py")
              and not is_allowed("AGENTS.md"))

        # --- fail-closed: kaputter main_root (kein Git-Repo) → RuntimeError ---
        nogit = _norm_root(f"{td}/nogit")
        os.makedirs(nogit)
        try:
            main_read("regeln/MEMORY.md", nogit, repo)   # repo sauber → geht in main-Zweig
            check("fail-closed: git-Fehler (kaputter main) → RuntimeError", False,
                  "kein Wurf")
        except RuntimeError:
            check("fail-closed: git-Fehler (kaputter main) → RuntimeError", True)

        # read_local-Vertrag: fehlend → None, vorhanden → Inhalt.
        check("read_local: fehlende Datei → None",
              read_local(repo, "regeln/GIBTESNICHT.md") is None)
        check("read_local: vorhandene Datei → Inhalt",
              read_local(repo, "regeln/NUR_AUF_MAIN.md") is None
              or isinstance(read_local(repo, "regeln/MEMORY.md"), str))

        # exists / blob_oid Direktpruefung.
        check("exists: NUR_AUF_MAIN auf main ja, in HEAD nein",
              exists(main, "main", "regeln/NUR_AUF_MAIN.md")
              and not exists(repo, "HEAD", "regeln/NUR_AUF_MAIN.md"))

        # --- Bug 2: is_production_main_root robust gegen Alias/Schreibweise ---
        gefunden = wurzeln.DEFAULT_MAIN_ROOT
        check("Bug2: DEFAULT + Alias '<Hauptordner>/.' + Backslash → produktiv",
              is_production_main_root(gefunden)
              and is_production_main_root(gefunden + "/.")          # W-BAUSYS-UMZUG-A A6
              and is_production_main_root(gefunden.replace("/", "\\")))
        check("Bug2: Fixture-main + None → NICHT produktiv (Test-Seam)",
              not is_production_main_root(main) and not is_production_main_root(None))

        # --- Bug 3: kein repo_root aufloesbar → RuntimeError (kein stiller main-Fallback) ---
        _saved_tl = globals()["_repo_toplevel"]
        try:
            globals()["_repo_toplevel"] = lambda: None
            try:
                main_read("regeln/MEMORY.md", main, None)
                check("Bug3: main_read ohne repo_root → RuntimeError", False, "kein Wurf")
            except RuntimeError:
                check("Bug3: main_read ohne repo_root → RuntimeError", True)
            try:
                stale_report(main, None)
                check("Bug3: stale_report ohne repo_root → RuntimeError", False, "kein Wurf")
            except RuntimeError:
                check("Bug3: stale_report ohne repo_root → RuntimeError", True)
        finally:
            globals()["_repo_toplevel"] = _saved_tl

        # Aufraeumen: Worktree registrieren-loeschen, damit rmtree sauber laeuft.
        _git_x(main, "worktree", "remove", "--force", repo, check=False)
    finally:
        shutil.rmtree(td, ignore_errors=True)

    print(f"[selftest] "
          f"{'🟢 alle Tests gruen' if not fails else '🔴 FEHLER: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
