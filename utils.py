"""
Kalter Stern — Utilities
Prompt-Loading, Bild-Labels, Description Injection, Atomic Write Helpers
"""

import json
import math
import os
import re
import tempfile
import threading
import time
import traceback
from pathlib import Path
try:
    import yaml
except ImportError:
    yaml = None
    print("[WARNUNG] PyYAML nicht installiert — YAML-Header in Prompt-Files werden ignoriert. pip install pyyaml")
try:
    from config import PROMPTS_DIR
except ImportError:  # Bau-Ausduennung: App-config entfernt; Persona-Helper bleiben unbenutzt am Bau-Ort
    PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"



import ast
import platform
import shutil

# ---------------------------------------------------------------------------
#  Platform-Check für Windows-spezifische Behandlung
# ---------------------------------------------------------------------------
IS_WINDOWS = platform.system() == "Windows"


# ---------------------------------------------------------------------------
#  State-Lock-Pool — Neutral hochgezogen aus creative_discussion (W-WR-1)
# ---------------------------------------------------------------------------
#
#  Zweck: ein gemeinsamer pro-state-id-Lock-Pool fuer alle State-Klassen
#  (ConsultationState, WritersRoomDiscourseState).
#  Vor W-WR-1 lag der Pool privat in creative_discussion (_consultation_locks
#  + _get_consultation_lock). Mit dem dritten State-Container WR wurde der
#  Cross-Modul-Zugriff Pflicht — Hochzug nach utils, damit kein neues Modul
#  die privaten Globals von creative_discussion importiert.
#
#  Garantie: derselbe state_id (z.B. dieselbe UUID) liefert IMMER denselben
#  threading.Lock — egal aus welchem Modul aufgerufen. UUIDv4-Kollisionen
#  zwischen den State-Klassen sind praktisch null (Codex F1.2-Argument).

_state_locks: dict[str, threading.Lock] = {}
_state_locks_master = threading.Lock()


def get_state_lock(state_id: str) -> threading.Lock:
    """Liefert (und legt bei Bedarf an) den threading.Lock fuer eine state_id.

    Cross-Modul-API: ConsultationState/WritersRoomDiscourseState
    holen ihren Persistenz-Lock ueber denselben Pool — dieselbe state_id liefert
    denselben Lock.
    """
    with _state_locks_master:
        lock = _state_locks.get(state_id)
        if lock is None:
            lock = threading.Lock()
            _state_locks[state_id] = lock
        return lock


# ---------------------------------------------------------------------------
#  Post-Write-Validation für Code/Text-Dateien (Item 49, 2026-04-24)
# ---------------------------------------------------------------------------

def validate_code_write(path) -> dict:
    """Post-Write-Validation für Code-Dateien nach Edit/Write.

    Prüft auf Null-Bytes, UTF-8-Dekodierbarkeit, und bei .py-Dateien AST-Parse.
    Für Markdown-Dateien mit YAML-Header (erkannt via erste Nicht-Leer-Zeile == '---'):
    prüft dass der Header-Start korrekt ist.

    Args:
        path: Zu prüfende Datei (str oder Path).

    Returns:
        dict mit:
            - ok: bool, True wenn alle Prüfungen bestanden
            - null_bytes: int, Anzahl Null-Bytes in der Datei
            - ast_parse: bool|None, True/False bei .py, None sonst
            - size: int, Dateigröße in Bytes
            - path: str, der geprüfte Pfad
            - error: str|None, Fehler-Beschreibung wenn ok=False, sonst None
    """
    path = Path(path)
    result = {
        "ok": True,
        "null_bytes": 0,
        "ast_parse": None,
        "size": 0,
        "path": str(path),
        "error": None,
    }

    try:
        data = path.read_bytes()
    except OSError as e:
        result["ok"] = False
        result["error"] = f"OSError beim Lesen: {e}"
        return result

    result["size"] = len(data)

    # Null-Byte-Count
    null_count = data.count(b"\x00")
    result["null_bytes"] = null_count

    if null_count > 0:
        result["ok"] = False
        result["error"] = f"Null-Bytes gefunden: {null_count}"
        return result

    # UTF-8-Dekodierbarkeit
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        result["ok"] = False
        result["error"] = f"UTF-8-Dekodierung fehlgeschlagen: {e}"
        return result

    # AST-Parse bei .py-Dateien
    if path.suffix == ".py":
        try:
            ast.parse(text)
            result["ast_parse"] = True
        except SyntaxError as e:
            result["ok"] = False
            result["ast_parse"] = False
            result["error"] = f"AST-Parse fehlgeschlagen: {e}"
            return result

    # Markdown mit YAML-Header: prüfe dass erste Zeile '---' ist
    if path.suffix == ".md":
        lines = text.split("\n")
        first_non_empty = None
        for line in lines:
            if line.strip():
                first_non_empty = line
                break

        if first_non_empty == "---":
            # Hat YAML-Header — akzeptiert (weitere Checks sind komplex)
            pass

    return result


def repair_trailing_null_bytes(path, *, dry_run=False) -> dict:
    """Repariert Trailing-Null-Bytes in Code-Dateien.

    Mechanismus:
        1. Datei als Bytes einlesen
        2. Zähle: wie viele Null-Bytes gesamt (total_nulls)
        3. trimmed = data.rstrip(b"\x00"), count wie viele trailing entfernt
        4. Falls total_nulls > null_removed: RuntimeError (Null-Bytes mitten drin)
        5. Falls total_nulls == 0: return "keine Null-Bytes"
        6. Sonst: Validate auf trimmed via AST/Dekodierbarkeit
        7. Wenn ok und dry_run=False: atomarer Re-Write via tempfile+os.replace

    Args:
        path: Zu reparierende Datei (str oder Path).
        dry_run: bool, wenn True nur Diagnose, keine Schreib-Aktion.

    Returns:
        dict mit:
            - repaired: bool, True wenn Reparatur erfolgreich
            - null_bytes_removed: int, Anzahl Null-Bytes die entfernt wurden
            - size_before: int, Dateigröße vor Reparatur
            - size_after: int, Dateigröße nach Reparatur
            - reason: str|None, ggf. Reparatur-Grund oder Fehler-Beschreibung

    Raises:
        RuntimeError: Wenn Null-Bytes nicht nur trailing sind (mitten im Code)
                      oder wenn AST nach rstrip nicht parst.
    """
    path = Path(path)
    result = {
        "repaired": False,
        "null_bytes_removed": 0,
        "size_before": 0,
        "size_after": 0,
        "reason": None,
    }

    try:
        data = path.read_bytes()
    except OSError as e:
        raise RuntimeError(f"Fehler beim Lesen von {path}: {e}")

    result["size_before"] = len(data)

    # Zählen: wie viele Null-Bytes gesamt in der Datei
    total_nulls = data.count(b"\x00")

    # Trailing-Null-Bytes entfernen
    trimmed = data.rstrip(b"\x00")
    null_removed = len(data) - len(trimmed)
    result["null_bytes_removed"] = null_removed

    if total_nulls == 0:
        # Wirklich keine Null-Bytes drin
        result["reason"] = "Keine Null-Bytes gefunden"
        result["size_after"] = len(data)
        return result

    if total_nulls > null_removed:
        # Null-Bytes sind nicht nur trailing — mitten im Code
        mid_nulls = total_nulls - null_removed
        raise RuntimeError(
            f"Null-Bytes nicht nur trailing: {total_nulls} total, "
            f"{null_removed} trailing, {mid_nulls} mitten im Code. "
            f"Auto-Reparatur nicht möglich — Datei-Rekonstruktion nötig."
        )

    # Validierung auf trimmed: UTF-8-Dekodierbarkeit + ggf. AST
    try:
        text = trimmed.decode("utf-8")
    except UnicodeDecodeError as e:
        raise RuntimeError(
            f"UTF-8-Dekodierung fehlgeschlagen nach rstrip: {e}. "
            f"Null-Bytes sind wahrscheinlich mitten im Code (nicht nur trailing)."
        )

    # Bei .py-Dateien: AST-Parse prüfen
    if path.suffix == ".py":
        try:
            ast.parse(text)
        except SyntaxError as e:
            raise RuntimeError(
                f"AST-Parse fehlgeschlagen nach rstrip: {e}. "
                f"Code-Integrität ist beschädigt (Null-Bytes mitten drin?). "
                f"Datei-Rekonstruktion nötig."
            )

    if dry_run:
        result["reason"] = f"Trocken-Lauf: {null_removed}B würden entfernt"
        result["size_after"] = len(trimmed)
        return result

    # Atomarer Re-Write via tempfile + os.replace (NICHT atomic_write_json, da falsche Validierung)
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp = Path(tmp_path)
    except OSError as e:
        raise RuntimeError(f"tempfile.mkstemp fehlgeschlagen: {e}")

    try:
        with os.fdopen(fd, "wb") as f:
            f.write(trimmed)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    except OSError as e:
        try:
            if tmp and tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise RuntimeError(f"Schreib-Fehler beim Re-Write: {e}")

    # Post-Write Verifikation
    try:
        written = path.read_bytes()
        null_count_after = written.count(b"\x00")
        if null_count_after > 0:
            raise RuntimeError(
                f"Post-Write Verifikation fehlgeschlagen: "
                f"immer noch {null_count_after} Null-Bytes in {path.name}"
            )
    except OSError as e:
        raise RuntimeError(f"Post-Read fehlgeschlagen: {e}")

    result["repaired"] = True
    result["size_after"] = len(trimmed)
    result["reason"] = f"{null_removed}B Trailing-Null-Bytes entfernt"
    return result


# ---------------------------------------------------------------------------
#  Unique Filename Helpers — kollisionsfreie Output-Filenames
# ---------------------------------------------------------------------------
#
#  Problem (PROT_2026-05-03 / PROT_2026-05-04, Hans-Befund):
#  Bei parallelen generate_image/generate_video-Calls die in derselben Sekunde
#  fertig wurden, kollidierten Output-Filenames (`YYYYMMDD_HHMMSS.mp4`).
#    Run 1: 4× Kling parallel → 3 unique URLs (eine Kollision überschrieb)
#    Run 2: 5× Kling parallel → Shot 2 + Shot 5 hatten identischen Filename
#                                Shot 5 hat Shot 2-Datei überschrieben.
#
#  Wurzel: Sekunden-Auflösung (`strftime("%Y%m%d_%H%M%S")`) reicht nicht für
#  parallele Pipeline-Calls. Selbst Millisekunden-Auflösung kann theoretisch
#  bei Multi-Worker-Setups oder Windows-Timer-Granularität (15.6ms systemweit)
#  noch kollidieren.
#
#  Lösung: Mikrosekunden-Auflösung (1M/Sek) + zusätzlich UUID4-Hex-Suffix
#  als absolute Race-Garantie. Format:
#    YYYYMMDD_HHMMSS_ffffff_xxxxxxxx
#  z.B. 20260503_223221_847291_a3f9b2c1
#
#  Format bleibt sortierbar (Timestamp-Präfix), bleibt menschenlesbar,
#  und ist garantiert eindeutig auch über Worker- und Thread-Grenzen hinweg.
# ---------------------------------------------------------------------------

def unique_timestamp() -> str:
    """Kollisionsfreier Timestamp für Output-Filenames.

    Format: YYYYMMDD_HHMMSS_ffffff_xxxxxxxx
        - YYYYMMDD_HHMMSS: lesbar, sortierbar
        - ffffff: Mikrosekunden (Standard-Race-Schutz)
        - xxxxxxxx: 8-stelliges UUID4-Hex (absolute Race-Garantie auch
                    bei Multi-Worker und Windows-Timer-Granularität)

    Beispiel: '20260503_223221_847291_a3f9b2c1'
    """
    import uuid
    from datetime import datetime
    now = datetime.now()
    return now.strftime("%Y%m%d_%H%M%S") + f"_{now.microsecond:06d}_{uuid.uuid4().hex[:8]}"


def unique_filename(prefix: str, ext: str, *, infix: str = "") -> str:
    """Kollisionsfreier Filename für Output-Dateien.

    Args:
        prefix: Pipeline/Modell-Präfix (z.B. 'video_director', 'kling', 'topaz')
        ext:    Dateiendung ohne Punkt (z.B. 'mp4', 'png', 'webp')
        infix:  Optionaler Mittelteil (z.B. Modell-Variante, Modus). Wird
                vor dem Timestamp eingefügt: prefix_infix_TIMESTAMP.ext

    Format: {prefix}[_{infix}]_{timestamp}.{ext}
    Beispiel: unique_filename('video_director', 'mp4')
              → 'video_director_20260503_223221_847291_a3f9b2c1.mp4'
    """
    parts = [prefix]
    if infix:
        parts.append(infix)
    parts.append(unique_timestamp())
    return ".".join(["_".join(parts), ext])


# ---------------------------------------------------------------------------
#  Atomic Write Helpers — kanonische JSON-/Text-Persistierung
# ---------------------------------------------------------------------------
#
#  Problem-Historie (identifiziert in Session 2026-04-18_c/_d/_e):
#  V1: Naives path.write_text() → Null-Byte-Reste bei Schrumpfen
#  V2: tmp.write_text() + os.replace() → atomic-rename, aber Dateien wurden
#      trotzdem mid-write abgeschnitten (Windows/Cowork-Mount Buffer-Race)
#  V3: + explizites fsync() vor replace
#      + Post-Write-Validation (Größen-Check + JSON-Parse-Test)
#      + Backup der kaputten Datei + Stack-Trace bei Fehler
#      ❌ BUG: tmp = path.with_suffix(...) determiniert → Race bei parallelen Writes
#  V4: + eindeutige tmp-Datei pro Write via tempfile.mkstemp()
#       + Verhindert Truncation durch konkurrierende Threads
#
#  Root Cause V3→V4: Bei zwei parallelen Writes in dieselbe Datei (z.B. Scene-Editor
#  + Agent schreiben beide scene.json) öffnen beide Threads die GLEICHE tmp-Datei:
#    Thread A: open(scene.json.tmp) → schreibt 29000 Bytes
#    Thread B: open(scene.json.tmp) → truncates! schreibt nur 3000 Bytes
#    Einer der beiden macht os.replace() → Ziel bekommt truncated Inhalt
#  fsync() hilft nicht, weil das Race VOR replace passiert (beide Threads kämpfen
#  um den tmp-File-Handle).
#
#  Lösung: tempfile.mkstemp() in path.parent → eindeutige tmp-Datei pro Thread.
#
#  V5 (2026-04-23): + parent-directory-fsync nach os.replace() (durable rename auf POSIX)
#                   + .prev-Snapshot vor Replace (rotierend, Defense-in-depth)
#                   + scan_and_recover_corrupt_state für Boot-Recovery aus .prev/.broken
#
#  Root Cause V4→V5: Hard-Crash zwischen os.replace() und Directory-Inode-Flush konnte
#  Dateien mit korrekter Größe im Inode aber teilweise leeren/mid-write Datablocks
#  hinterlassen (Kevin-Dossier Null-Bytes 2026-04-23, session.json Truncation 2026-04-23).
#  Beide passierten OHNE dass atomic_write_json den Bug fing → Datei existierte, war parsebar,
#  Post-Validation lief erfolgreich durch — die Korruption entstand nach dem return,
#  vermutlich weil OS-Inode-Update ausstehend war.
#
#  Parent-fsync deckt das ab (POSIX-Standard für durable rename). Windows-System wird
#  geprüft (O_RDONLY auf Directory könnte nicht funktionieren) — Log-WARN einmalig.
#  Snapshot + Recovery als Defense-in-depth für die Fälle wo Hardware/OS doch noch durchwischt.
#
#  Konkreter Vorfall: refs/scenes/hans/Küche.json (intensiv bearbeitet → 11× korrupt),
#  story_sessions parallel aktiv (4× korrupt), config/development_pool (2× korrupt).
#
#  Diese Helper sind die kanonische Implementierung für ALLE JSON/Text-Writes
#  im Backend. Keine eigenen naiven path.write_text()-Aufrufe mehr.
# ---------------------------------------------------------------------------


_UTILS_FILE = Path(__file__).name  # "utils.py" — für Caller-Erkennung


def _atomic_short_caller() -> str:
    """Findet die erste Stack-Zeile außerhalb von utils.py — das ist der echte Caller."""
    for frame in traceback.extract_stack()[:-2]:  # skip this helper + atomic_* selbst
        if frame.filename.endswith(_UTILS_FILE):
            continue
        return f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
    return "unknown"


def _diagnose_corrupt_atomic_write(path: Path, expected: int, actual: int,
                                    reason: str, caller: str, label: str) -> None:
    """Bei Korruption: Backup mit Timestamp + verbose Logging mit Stack-Trace."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    # Backup-Sibling-Marker .broken_<TS> (Erkennung: is_backup_sibling / _BACKUP_SIBLING_TS_RE)
    backup = path.with_name(f"{path.stem}.broken_{ts}{path.suffix}")
    try:
        path.rename(backup)
        backup_info = f"Backup: {backup.name}"
    except OSError as e:
        backup_info = f"Backup-Rename failed: {e} (Original-Datei bleibt korrupt am Pfad)"

    print("", flush=True)
    print("=" * 70, flush=True)
    print(f"[{label}] FAIL POST-WRITE-VALIDATION FAILED", flush=True)
    print(f"  Datei:    {path}", flush=True)
    print(f"  Caller:   {caller}", flush=True)
    print(f"  Thread:   {threading.get_ident()}", flush=True)
    print(f"  Größe:    erwartet {expected}B, tatsächlich {actual}B", flush=True)
    print(f"  Grund:    {reason}", flush=True)
    print(f"  {backup_info}", flush=True)
    print("  Caller-Stack (bis 15 Frames):", flush=True)
    for frame in traceback.format_stack(limit=15)[:-2]:
        for line in frame.rstrip().splitlines():
            print(f"    {line}", flush=True)
    print("=" * 70, flush=True)
    print("", flush=True)


def _replace_with_retry(src: str, dst: str, max_retries: int = 5) -> None:
    """os.replace mit Windows-PermissionError-Retry.

    Auf Windows kann os.replace temporaer mit WinError 5 fehlschlagen wenn
    die Ziel-Datei von einem anderen Thread/Prozess kurz gesperrt ist
    (Datei-Handle-Lock). Retry mit exponential backoff (10ms/20ms/40ms/80ms/160ms)
    loest das Problem in der Regel ohne Datenverlust.

    Wirft PermissionError nach max_retries.

    Hintergrund (2026-04-28): Frontend-PUT /api/chats/<id>/messages laeuft
    teilweise mehrfach parallel (Stream-Ende-Persist + Tool-Result-Persist).
    Auf Windows scheitert der zweite os.replace weil die Ziel-Datei kurz
    vom ersten Schreiber gesperrt ist. Klassisches Windows-os.replace-Race.
    Industrie-Standard-Pattern (SQLite/Postgres/git nutzen das).
    """
    delays = [0.01, 0.02, 0.04, 0.08, 0.16]
    for attempt, delay in enumerate(delays[:max_retries]):
        try:
            os.replace(src, dst)
            if attempt > 0:
                print(f"[ATOMIC_WRITE_RETRY] os.replace erfolgreich nach {attempt+1} Versuchen: {dst}", flush=True)
            return
        except PermissionError as e:
            if attempt == max_retries - 1:
                print(f"[ATOMIC_WRITE_RETRY] FAIL nach {max_retries} Versuchen: {dst}: {e}", flush=True)
                raise
            print(f"[ATOMIC_WRITE_RETRY] Versuch {attempt+1}/{max_retries} ({dst}): {e} - retry in {int(delay*1000)}ms", flush=True)
            time.sleep(delay)
    # Fallback (sollte nicht erreicht werden):
    os.replace(src, dst)


# ---------------------------------------------------------------------------
#  Backup-Sibling-Marker — EINZIGE Wahrheit (Schreiben + Erkennen lesen hier)
# ---------------------------------------------------------------------------
#
#  Die atomic_write_*-Funktionen legen bei jedem Schreiben Sicherungs-
#  Geschwister neben der Ziel-Datei an. Diese Konstante ist die kanonische
#  Quelle der Marker — sowohl die Sibling-Erzeugung (siehe Kurz-Kommentare an
#  den f-String-Stellen unten) als auch die Erkennung (is_backup_sibling)
#  beziehen sich auf dieselbe Liste, damit beide nicht auseinanderdriften.
#
#    .prev<suffix>                       rotierender Snapshot vor Replace
#    .broken_<TS><suffix>                korrupte Datei (Post-Write-Validation-Fail)
#    .unrecoverable_<TS><suffix>         nicht-wiederherstellbar (Recovery)
#    <vollname>.<rand>.tmp               transiente mkstemp-Datei
#  TS-Format = %Y%m%d_%H%M%S (8 Ziffern _ 6 Ziffern).
_BACKUP_SIBLING_TS_RE = re.compile(r"\.(broken|unrecoverable)_\d{8}_\d{6}$")


def is_backup_sibling(path) -> bool:
    """True, wenn ``path`` ein von atomic_write_* erzeugtes Sicherungs-Geschwister ist.

    Jeder glob/iterdir/listdir-Scan über ein Daten-Verzeichnis MUSS diesen Helfer
    aufrufen und Treffer überspringen. EINZIGE AUSNAHME: scan_and_recover_corrupt_state
    (Recovery MUSS Backups sehen).

    Präzises Suffix-Matching (KEINE "Punkt-im-Stem"-Heuristik — von Hand benannte
    Dateien wie "Akt 2.5.json" sind echte Datensätze und dürfen nicht matchen):
        - Suffix == ".tmp"                          → True (transiente mkstemp-Datei)
        - Stem endet auf ".prev"                    → True (.prev-Snapshot)
        - Stem matcht .(broken|unrecoverable)_TS    → True (Korruptions-/Recovery-Backup)
        - sonst                                     → False

    Args:
        path: str oder Path.

    Returns:
        bool — True für Backup-Geschwister, sonst False.
    """
    p = Path(path)
    if p.suffix == ".tmp":
        return True
    if p.stem.endswith(".prev"):
        return True
    if _BACKUP_SIBLING_TS_RE.search(p.stem):
        return True
    return False


def atomic_write_json(path, data, *, label: str = "ATOMIC-WRITE",
                      caller_hint: str = "") -> int:
    """Schreibt JSON atomar mit fsync + Post-Validation.

    Args:
        path: Zielpfad (str oder Path).
        data: Zu serialisierendes Objekt (dict/list/...).
        label: Log-Prefix. Default "ATOMIC-WRITE". Module können eigene setzen
               (z.B. "STORY-SESSIONS") für leichtere Terminal-Filterung.
        caller_hint: Optionaler Zusatz-Kontext fürs Pre-Write-Log (z.B. Projekt-Name).

    Returns:
        Anzahl tatsächlich geschriebener Bytes (nach Validation).

    Raises:
        IOError: Bei Größen-Mismatch oder JSON-Parse-Fehler nach Schreiben.
                 Die kaputte Datei wird nach {name}.broken_{ts}{suffix} umbenannt,
                 Stack-Trace wird geloggt.
        OSError: Bei Schreibfehler (durchgereicht).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    payload_bytes = payload.encode("utf-8")
    expected_size = len(payload_bytes)
    caller = _atomic_short_caller()
    hint = f", {caller_hint}" if caller_hint else ""

    # Pre-Write-Log: eine Zeile pro Save (zeigt parallele Writes auf gleicher Datei)
    print(f"[{label}] {path.name} ({expected_size}B{hint}, "
          f"thread {threading.get_ident()}, called by {caller})", flush=True)

    # V5: .prev-Snapshot vor Replace (Defense-in-depth)
    # Falls path existiert und nicht leer: kopieren nach path.prev. Überschreibt rotierend.
    # Backup-Sibling-Marker .prev (Erkennung: is_backup_sibling).
    if path.exists() and path.stat().st_size > 0:
        prev_path = path.with_name(path.stem + ".prev" + path.suffix)
        try:
            shutil.copy2(path, prev_path)
        except OSError as e:
            # Best-Effort: Snapshot ist optional. Fehler nicht blockierend.
            print(f"[{label}] WARN .prev-Snapshot fehlgeschlagen für {path.name}: "
                  f"{type(e).__name__}: {e}", flush=True)

    # Eindeutige tmp-Datei pro Write via tempfile.mkstemp() — verhindert Race bei parallelen Writes
    # mkstemp() erzeugt z.B. "scene.json.xyz12345.tmp" mit eindeutigem Suffix.
    # Os.replace(tmp, path) bleibt atomar und funktioniert über Datei-Grenzen.
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp = Path(tmp_path)
    except OSError as e:
        print(f"[{label}] FAIL tempfile.mkstemp failed für {path.parent}/{path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        raise

    # Schreiben mit explizitem fsync vor replace
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload_bytes)
            f.flush()
            os.fsync(f.fileno())  # Bytes auf Disk forcieren
        _replace_with_retry(str(tmp), str(path))

        # V5: Parent-Directory-fsync für durable rename (POSIX-Form)
        # Neu (2026-04-24 Item 50): Platform-Branch — Windows hat kein Kernel-API für
        # Directory-fsync (FlushFileBuffers funktioniert nicht auf Directory-Handles).
        # SQLite/Postgres-Standard: auf Windows skippen, dafür .prev-Snapshot nutzen.
        # Auf POSIX persistiert os.fsync auf Datei-Inhalt nicht den Directory-Eintrag.
        # Ohne dir-fsync: bei Hard-Crash zwischen replace und directory-flush kann der
        # Inode "Datei mit Größe X" zeigen während Datablocks teilweise leer sind →
        # Null-Bytes (Kevin-Dossier-Symptom 2026-04-23) oder Truncation (session.json).
        if not IS_WINDOWS:
            # Unix: parent-fsync ist primäre Verteidigungslinie
            try:
                dir_fd = os.open(str(path.parent), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError as _dir_fsync_err:
                # Modul-globale Flag damit WARN nur einmal pro Process erscheint
                if not getattr(atomic_write_json, "_dir_fsync_warned", False):
                    print(f"[ATOMIC-WRITE] WARN parent-dir-fsync nicht möglich auf diesem System "
                          f"({type(_dir_fsync_err).__name__}: {_dir_fsync_err}) — "
                          f"durable-rename-Schutz reduziert (z.B. FUSE-Mount).", flush=True)
                    atomic_write_json._dir_fsync_warned = True
        # Auf Windows: parent-fsync komplett geskippt, .prev-Snapshot ist Hauptschutz

    except OSError as e:
        print(f"[{label}] FAIL OSError beim Schreiben von {path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    # Post-Write-Validation: Datei sofort wieder lesen und prüfen
    try:
        actual = path.read_bytes()
    except OSError as e:
        print(f"[{label}] FAIL Post-Read failed für {path.name}: {e}", flush=True)
        raise IOError(f"Post-Write-Read von {path.name} failed: {e}")

    actual_size = len(actual)

    if actual_size != expected_size:
        _diagnose_corrupt_atomic_write(
            path, expected_size, actual_size,
            reason=f"Größen-Mismatch: erwartet {expected_size}B, gelesen {actual_size}B",
            caller=caller, label=label,
        )
        raise IOError(f"Atomic-Write {path.name} korrupt — Größe {actual_size}B "
                      f"statt {expected_size}B (siehe Backup)")

    # Größe stimmt → JSON-Parse-Test
    try:
        json.loads(actual.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        _diagnose_corrupt_atomic_write(
            path, expected_size, actual_size,
            reason=f"JSON-Parse failed obwohl Größe stimmt: {type(e).__name__}: {e}",
            caller=caller, label=label,
        )
        raise IOError(f"Atomic-Write {path.name} korrupt — JSON-Parse failed: {e}")

    print(f"[{label}] OK {path.name} ({actual_size}B)", flush=True)
    return actual_size


def atomic_write_text(path, text: str, *, label: str = "ATOMIC-WRITE-TEXT",
                      caller_hint: str = "", encoding: str = "utf-8") -> int:
    """Wie atomic_write_json, aber für reine Textdateien (kein JSON-Parse).

    Validation reduziert sich auf Größen-Check (kein Format-Test). Für Text-Dateien
    gibt es kein sauberes Parse-Kriterium, deshalb reicht Größe als Indikator.

    Args:
        path: Zielpfad.
        text: Inhalt als str.
        label: Log-Prefix.
        caller_hint: Optionaler Zusatz-Kontext.
        encoding: Textkodierung (Default UTF-8).

    Returns:
        Geschriebene Bytes.

    Raises:
        IOError bei Größen-Mismatch, OSError bei Schreibfehler.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload_bytes = text.encode(encoding)
    expected_size = len(payload_bytes)
    caller = _atomic_short_caller()
    hint = f", {caller_hint}" if caller_hint else ""

    print(f"[{label}] {path.name} ({expected_size}B{hint}, "
          f"thread {threading.get_ident()}, called by {caller})", flush=True)

    # V5: .prev-Snapshot vor Replace (Defense-in-depth)
    # Backup-Sibling-Marker .prev (Erkennung: is_backup_sibling).
    if path.exists() and path.stat().st_size > 0:
        prev_path = path.with_name(path.stem + ".prev" + path.suffix)
        try:
            shutil.copy2(path, prev_path)
        except OSError as e:
            print(f"[{label}] WARN .prev-Snapshot fehlgeschlagen für {path.name}: "
                  f"{type(e).__name__}: {e}", flush=True)

    # Eindeutige tmp-Datei pro Write via tempfile.mkstemp()
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp = Path(tmp_path)
    except OSError as e:
        print(f"[{label}] FAIL tempfile.mkstemp failed für {path.parent}/{path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        raise

    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload_bytes)
            f.flush()
            os.fsync(f.fileno())
        _replace_with_retry(str(tmp), str(path))

        # V5: Parent-Directory-fsync für durable rename (POSIX-Form)
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError as _dir_fsync_err:
            # Nutze dieselbe Flag wie atomic_write_json
            if not getattr(atomic_write_json, "_dir_fsync_warned", False):
                print(f"[ATOMIC-WRITE] WARN parent-dir-fsync nicht möglich auf diesem System "
                      f"({type(_dir_fsync_err).__name__}: {_dir_fsync_err}) — "
                      f"durable-rename-Schutz reduziert. Vermutlich Windows.", flush=True)
                atomic_write_json._dir_fsync_warned = True

    except OSError as e:
        print(f"[{label}] FAIL OSError beim Schreiben von {path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    try:
        actual = path.read_bytes()
    except OSError as e:
        print(f"[{label}] FAIL Post-Read failed für {path.name}: {e}", flush=True)
        raise IOError(f"Post-Write-Read von {path.name} failed: {e}")

    actual_size = len(actual)
    if actual_size != expected_size:
        _diagnose_corrupt_atomic_write(
            path, expected_size, actual_size,
            reason=f"Größen-Mismatch: erwartet {expected_size}B, gelesen {actual_size}B",
            caller=caller, label=label,
        )
        raise IOError(f"Atomic-Write {path.name} korrupt — Größe {actual_size}B "
                      f"statt {expected_size}B (siehe Backup)")

    print(f"[{label}] OK {path.name} ({actual_size}B)", flush=True)
    return actual_size


def atomic_write_yaml(path, data, *, label: str = "ATOMIC-WRITE-YAML",
                      caller_hint: str = "") -> int:
    """Schreibt YAML atomar mit fsync + Post-Validation. Analog atomic_write_json.

    Args:
        path: Zielpfad (str oder Path).
        data: Zu serialisierendes Objekt (dict/list/...).
        label: Log-Prefix. Default "ATOMIC-WRITE-YAML".
        caller_hint: Optionaler Zusatz-Kontext fürs Pre-Write-Log.

    Returns:
        Anzahl tatsächlich geschriebener Bytes (nach Validation).

    Raises:
        ImportError: Wenn PyYAML nicht verfügbar.
        IOError: Bei Größen-Mismatch oder YAML-Parse-Fehler nach Schreiben.
                 Die kaputte Datei wird nach {name}.broken_{ts}{suffix} umbenannt.
        OSError: Bei Schreibfehler (durchgereicht).
    """
    try:
        import yaml
    except ImportError as e:
        raise ImportError("atomic_write_yaml: PyYAML nicht verfügbar") from e

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = yaml.safe_dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False)
    payload_bytes = payload.encode("utf-8")
    expected_size = len(payload_bytes)
    caller = _atomic_short_caller()
    hint = f", {caller_hint}" if caller_hint else ""

    # Pre-Write-Log
    print(f"[{label}] {path.name} ({expected_size}B{hint}, "
          f"thread {threading.get_ident()}, called by {caller})", flush=True)

    # V5: .prev-Snapshot vor Replace (Defense-in-depth)
    # Backup-Sibling-Marker .prev (Erkennung: is_backup_sibling).
    if path.exists() and path.stat().st_size > 0:
        prev_path = path.with_name(path.stem + ".prev" + path.suffix)
        try:
            shutil.copy2(path, prev_path)
        except OSError as e:
            print(f"[{label}] WARN .prev-Snapshot fehlgeschlagen für {path.name}: "
                  f"{type(e).__name__}: {e}", flush=True)

    # Eindeutige tmp-Datei pro Write via tempfile.mkstemp()
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp = Path(tmp_path)
    except OSError as e:
        print(f"[{label}] FAIL tempfile.mkstemp failed für {path.parent}/{path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        raise

    # Schreiben mit explizitem fsync vor replace
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload_bytes)
            f.flush()
            os.fsync(f.fileno())
        _replace_with_retry(str(tmp), str(path))

        # V5: Parent-Directory-fsync für durable rename (POSIX-Form)
        # Nutze dieselbe Flag wie atomic_write_json
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError as _dir_fsync_err:
            if not getattr(atomic_write_json, "_dir_fsync_warned", False):
                print(f"[ATOMIC-WRITE] WARN parent-dir-fsync nicht möglich auf diesem System "
                      f"({type(_dir_fsync_err).__name__}: {_dir_fsync_err}) — "
                      f"durable-rename-Schutz reduziert. Vermutlich Windows.", flush=True)
                atomic_write_json._dir_fsync_warned = True

    except OSError as e:
        print(f"[{label}] FAIL OSError beim Schreiben von {path.name}: "
              f"{type(e).__name__}: {e}", flush=True)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    # Post-Write-Validation: Datei sofort wieder lesen und prüfen
    try:
        actual = path.read_bytes()
    except OSError as e:
        print(f"[{label}] FAIL Post-Read failed für {path.name}: {e}", flush=True)
        raise IOError(f"Post-Write-Read von {path.name} failed: {e}")

    actual_size = len(actual)

    if actual_size != expected_size:
        _diagnose_corrupt_atomic_write(
            path, expected_size, actual_size,
            reason=f"Größen-Mismatch: erwartet {expected_size}B, gelesen {actual_size}B",
            caller=caller, label=label,
        )
        raise IOError(f"Atomic-Write {path.name} korrupt — Größe {actual_size}B "
                      f"statt {expected_size}B (siehe Backup)")

    # Größe stimmt → YAML-Parse-Test
    try:
        yaml.safe_load(actual.decode("utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as e:
        _diagnose_corrupt_atomic_write(
            path, expected_size, actual_size,
            reason=f"YAML-Parse failed obwohl Größe stimmt: {type(e).__name__}: {e}",
            caller=caller, label=label,
        )
        raise IOError(f"Atomic-Write {path.name} korrupt — YAML-Parse failed: {e}")

    print(f"[{label}] OK {path.name} ({actual_size}B)", flush=True)
    return actual_size


# W-ABBAU-3 (E6): `read_lock_file` ist nach `scripts/locks_vertrag.py`
# verschoben — utils.py liest die Sperrtafel nicht mehr.


_IMAGE_LABELS_STATIC = {
    "face_front": "This is the face reference (front)", "face_profile": "This is the face reference (profile)",
    "face_back": "This is the face reference (back)", "face_3q_front": "This is the face reference (3/4 front)",
    "face_3q_back": "This is the face reference (3/4 back)",
    "body_front": "This is the body reference (front)", "body_profile": "This is the body reference (profile)",
    "body_back": "This is the body reference (back)",
    # Pipeline-generische Platzhalter (werden zur Laufzeit per costume_variant aufgelöst).
    # Semantisch eindeutige Namen seit v16: Input-Kostüm vs. vorheriger Look-Dev-Output.
    "costume_asset":       "This is the costume reference asset (clothing piece)",
    "costume_asset_extra": "This is an additional costume or accessory reference",
    "lookdev_front":       "This is the previously generated look dev front view",
    "lookdev_profile":     "This is the previously generated look dev profile view",
    "lookdev_back":        "This is the previously generated look dev back view",
    # Nicht-Dossier-Slots (bleiben wie sie sind)
    "location": "This is the location reference", "prop": "This is the prop reference",
    # W-Uni-Casting-Funktionen (B5): casting-Funktions-Etiketten. charakter/kostuem/wesen
    # additiv; "prop" existiert bereits oben (wiederverwendet). Speisen das System-Etikett
    # (Ebene 2, reference_order._label) fuer @-getaggte casting-Pool-Refs. charakter/wesen
    # tragen Identitaets-Semantik (die gecastete Figur selbst); wesen = die Figur IST die
    # Kreatur, KEINE separate Referenz neben einem Menschen (Hans-Direktive 2). Alte
    # ref_01..ref_05-Labels bleiben unten stehen (asset/Legacy nutzen sie weiter).
    "charakter": "This is the character being cast (identity)",
    "kostuem": "This is the costume reference",
    "wesen": "This is the creature the character itself is (robot/animal/mythical -- the subject, NOT a separate reference)",
    "look": "This is the look reference (lighting, color, atmosphere)",
    "style": "This is the style reference (composition, visual language)",
    "style_ref": "This is the style reference (target rendering style)",
    "color": "This is the color reference (color palette, grading)",
    "medium": "This is the medium reference (film stock, grain, optical qualities)",
    "storyboard": "This is the storyboard sketch",
    "source": "This is the source frame", "start": "This is the startframe to animate",
    "motion": "This is the motion reference",
    "ref_01": "This is the main reference", "ref_02": "This is reference 2", "ref_03": "This is reference 3",
    "ref_04": "This is reference 4", "ref_05": "This is reference 5",
    # W-LA-2 (2026-06-06) Bucket-Welt: architecture_<direction> + detail_<n> + prop_<n>
    # + look_<semantic>. Hero-relativ, durchnummeriert ueber alle Zeilen der Sektion.
    "architecture_main":         "This is the architecture main view",
    "architecture_opposite":     "This is the architecture opposite view (180 deg from main)",
    "architecture_right":        "This is the architecture right view (90 deg cw from main)",
    "architecture_left":         "This is the architecture left view (90 deg ccw from main)",
    "architecture_above":        "This is the architecture view looking up (ceiling/sky)",
    "architecture_below":        "This is the architecture view looking down (floor/ground)",
    "architecture_front_right":  "This is the architecture front-right diagonal view",
    "architecture_front_left":   "This is the architecture front-left diagonal view",
    "architecture_back_right":   "This is the architecture back-right diagonal view",
    "architecture_back_left":    "This is the architecture back-left diagonal view",
    "detail_1": "This is the detail/texture reference 1",
    "detail_2": "This is the detail/texture reference 2",
    "detail_3": "This is the detail/texture reference 3",
    "detail_4": "This is the detail/texture reference 4",
    "prop_1":   "This is the prop/furniture reference 1",
    "prop_2":   "This is the prop/furniture reference 2",
    "prop_3":   "This is the prop/furniture reference 3",
    "prop_4":   "This is the prop/furniture reference 4",
    "look_mood":       "This is the look mood reference",
    "look_style_ref":  "This is the look style reference",
    "look_atmosphere": "This is the look atmosphere reference",
    "look_texture":    "This is the look texture reference",
}


def _resolve_image_label(slot_id):
    """Dynamischer Label-Resolver. Deckt statische Slots + dynamische Kostüm-Slots
    (costume{N}_front/profile/back/asset, Legacy) + neue Versionen-Slots (Phase B)
    ab. Fallback: generische Beschreibung.
    """
    if slot_id in _IMAGE_LABELS_STATIC:
        return _IMAGE_LABELS_STATIC[slot_id]
    # Dynamische Kostüm-Slots (Legacy): costume1_front, costume2_profile, costume3_asset, ...
    m = re.match(r'costume(\d+)_(front|profile|back|asset)$', slot_id)
    if m:
        num, suffix = m.group(1), m.group(2)
        if suffix == "asset":
            return f"This is the isolated costume {num} asset"
        return f"This is costume {num} reference ({suffix})"
    # Versionen-basierte Slot-IDs (Phase B): v{N}_face_{perspective}, v{N}_body_{perspective},
    # v{N}_costume_image. Werden intern generiert wenn Versionen-Slots an Pipelines
    # durchgereicht werden.
    m = re.match(r'v(\d+)_face_(front|3q_front|profile|3q_back|back)$', slot_id)
    if m:
        vid, persp = m.group(1), m.group(2)
        persp_human = persp.replace("_", " ").replace("3q", "3/4")
        return f"This is the face reference ({persp_human}) from version {vid}"
    m = re.match(r'v(\d+)_body_(front|profile|back)$', slot_id)
    if m:
        vid, persp = m.group(1), m.group(2)
        return f"This is the body reference ({persp}) from version {vid}"
    m = re.match(r'v(\d+)_costume_image$', slot_id)
    if m:
        vid = m.group(1)
        return f"This is the costume image from version {vid}"
    # Dynamische Character-Slots in Shoot-Pipelines (Phase C): char_XX_face_N / body_N.
    # Werden vom User-Weg via CharacterSlots.jsx erzeugt als indizierte Arrays.
    m = re.match(r'char_(\d+)_face_(\d+)$', slot_id)
    if m:
        return f"This is a face reference for character {int(m.group(1))}"
    m = re.match(r'char_(\d+)_body_(\d+)$', slot_id)
    if m:
        return f"This is a body reference for character {int(m.group(1))}"
    m = re.match(r'char_(\d+)_setcard$', slot_id)
    if m:
        return f"This is the setcard for character {int(m.group(1))}"
    # Dynamisch komponierte Character-Setcards (Phase C Hook): character_setcard_{name}
    m = re.match(r'character_setcard_(.+)$', slot_id)
    if m:
        return f"This is the dynamically composed setcard for {m.group(1)}"
    # DNA-Aspekt-Setcards (Style-Anker, KEIN Identity-Anker): dna_setcard_{label|look|camera|genre|schnittstil|schreibstil}.
    # Greift transitiv für IDENTITY_SETCARD_PIPELINES (Casting, DoP, Continuity_DoP, Scene_Grid; regie_tool_handlers/_image.py:281). W8b-Befund 2026-05-05:
    # ohne diese Branch landeten DNA-Setcards mit Default-Fallback im Mapping und vermischten sich mit Identity-Refs.
    m = re.match(r'dna_setcard_(label|look|camera|genre|schnittstil|schreibstil)$', slot_id)
    if m:
        dim = m.group(1)
        return f"This is the DNA aesthetic setcard for the active {dim}-DNA (STYLE reference only — render paradigm, lighting character, and visual aesthetic; NOT an identity reference)"
    return f"This is the {slot_id} reference"


class _ImageLabelsProxy:
    """Dict-artiger Proxy: unterstützt sowohl statische als auch dynamische Slot-Labels.
    Bestehender Code, der IMAGE_LABELS[slot] oder IMAGE_LABELS.get(slot) nutzt, läuft weiter."""
    def __getitem__(self, key):
        return _resolve_image_label(key)

    def get(self, key, default=None):
        label = _resolve_image_label(key)
        if label.startswith("This is the ") and label.endswith(f"{key} reference") and key not in _IMAGE_LABELS_STATIC:
            # Dynamischer Fallback-Label für unbekannten Slot: caller wollte vielleicht default
            if default is not None:
                return default
        return label

    def __contains__(self, key):
        if key in _IMAGE_LABELS_STATIC:
            return True
        return bool(re.match(r'costume(\d+)_(front|profile|back|asset)$', key))

    def __iter__(self):
        return iter(_IMAGE_LABELS_STATIC)

    def keys(self):
        return _IMAGE_LABELS_STATIC.keys()

    def items(self):
        return _IMAGE_LABELS_STATIC.items()


IMAGE_LABELS = _ImageLabelsProxy()


def load_prompt_file(filename):
    """Lädt ein Prompt-File und gibt den rohen Text zurück (Rückwärtskompatibel).

    Path-Containment (W-WR-2, Codex Q2 + Q8 Risk #1):
    Resolve() + relative_to() stellt sicher dass ../-Sprünge aus PROMPTS_DIR
    abgelehnt werden. Vorbild analyzer_inbox.py:104-109. KS-Schutz-Schicht,
    gilt fuer ALLE Loader (Hard-Deny ist nutzlos wenn die unterliegende
    Lade-Funktion .. durchlaesst).
    """
    base = PROMPTS_DIR.resolve()
    candidate = (base / filename).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError(
            f"load_prompt_file: path traversal rejected (filename={filename!r})"
        ) from exc
    if not candidate.exists():
        raise FileNotFoundError(f"Prompt nicht gefunden: {candidate}")
    return candidate.read_text(encoding="utf-8")


def load_persona_with_mode_override(filename, mode):
    """Lädt eine Persona-Datei (relativ zu PROMPTS_DIR) und ersetzt im YAML-Frontmatter
    das Feld `mode: <wert>` durch den übergebenen mode-String.

    Wird für Personas mit MODE-System genutzt (z.B. Video_Persona_v12_API.md, das je
    nach Provider-Pfad einen anderen MODE-Block aktiviert). Der Persona-eigene
    Default im Frontmatter bleibt sicheres Fallback wenn kein mode übergeben wird.

    Seit W-Mod-Connect-2 (2026-06-07): lädt über den Baukasten (`load_persona` ->
    compose, mit Monolith-Fallback an der Systemgrenze in load_persona) statt direkt
    den Monolith zu lesen. Dünner Adapter über die zentrale Lade-Eintür — EIN Lade-Weg
    (Ein-Werkzeug, REGEL 11). Dadurch wirken Werkstatt-Block-Edits (z.B. Set-Cs
    Grok-1.5-Lipsync-Block in mode_grok.md) auch im Video-Pfad live; vorher lief dieser
    Pfad am Baukasten vorbei (Doppelweg-Abkopplung). Der mode-Patch greift unverändert,
    weil der composed `raw`-Header dieselbe `mode:`-Zeile trägt wie der Monolith.

    Args:
        filename: Dateiname relativ zu PROMPTS_DIR (z.B. "Video_Persona_v12_API.md").
        mode: Aktiver MODE-String (z.B. "kling", "seedance", "veo", "runway", "wan",
            "grok"). Bei leerem/None-Wert wird der Persona-Default beibehalten.

    Returns:
        Vollständiger Persona-Text mit (ggf.) gepatchtem `mode`-Feld.

    Behavior:
        - Wenn mode leer/None: Originaltext zurück (Default bleibt).
        - Wenn `mode:`-Feld im YAML-Header existiert: ersetzen.
        - Wenn `mode:`-Feld NICHT existiert: Originaltext zurück (kein Hinzufügen —
          die Persona war evtl. nicht für MODE-System designed).
    """
    text = load_persona(filename)["raw"]
    if not mode:
        return text
    new_text, n_subs = re.subn(
        r"^(mode:\s*)[\w-]+(\s*)$",
        rf"\g<1>{mode}\g<2>",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    return new_text if n_subs > 0 else text


def parse_prompt_file(filename):
    """Lädt ein Prompt-File mit optionalem YAML-Header und GENERATION_DIRECTIVE.

    Returns: dict mit:
        - prompt_body: Der Reasoning-Prompt (alles zwischen Header und Directive)
        - metadata: Dict aus dem YAML-Header (leer wenn kein Header)
        - generation_directive: Text aus dem # GENERATION_DIRECTIVE Block (leer wenn nicht vorhanden)
        - raw: Originaler Volltext (für Pipelines die das alte Format erwarten)
    """
    raw = load_prompt_file(filename)
    metadata = {}
    generation_directive = ""
    prompt_body = raw

    # --- YAML-Header parsen (zwischen --- Markern am Dateianfang) ---
    yaml_match = re.match(r'^---\s*\n(.*?)\n---\s*\n', raw, re.DOTALL)
    if yaml_match:
        try:
            metadata = yaml.safe_load(yaml_match.group(1)) or {}
        except Exception as e:
            print(f"[PARSE] YAML-Header Fehler in {filename}: {e}")
            metadata = {}
        prompt_body = raw[yaml_match.end():]

    # --- GENERATION_DIRECTIVE Block extrahieren (am Ende des Dokuments) ---
    directive_match = re.search(
        r'^# GENERATION_DIRECTIVE\s*\n(.*)',
        prompt_body, re.DOTALL | re.MULTILINE
    )
    if directive_match:
        directive_raw = directive_match.group(1).strip()
        # HTML-Kommentare entfernen (<!-- ... -->)
        directive_clean = re.sub(r'<!--.*?-->', '', directive_raw, flags=re.DOTALL).strip()
        generation_directive = directive_clean
        prompt_body = prompt_body[:directive_match.start()].rstrip()

    return {
        "prompt_body": prompt_body,
        "metadata": metadata,
        "generation_directive": generation_directive,
        "raw": raw,
    }


def load_persona(prompt_file, mod_config=None):
    """Laedt eine Persona — zusammengesteckt aus Bloecken wenn eine Mod-Konfig existiert,
    sonst als Monolith (parse_prompt_file). EIN Einstieg fuer Lade-Pfad UND Editor (W-Mod-3).

    Rueckgabe: parse_prompt_file-kompatibles Dict {prompt_body, metadata,
    generation_directive, raw}.

    Weiche (mod_config NICHT uebergeben):
      - Es wird die Mod-Konfig gesucht deren source_persona_file == basename(prompt_file)
        (prompts/blocks/*/_mod_config_default.yaml). Treffer -> aus Bloecken composen.
      - KEIN Treffer -> parse_prompt_file(prompt_file). Das ist die EINZIGE zulaessige
        Systemgrenze (die Persona war nie zerlegt) — kein Pflaster.

    Editor-Fall (mod_config uebergeben):
      - Direkt aus der uebergebenen Konfig composen (auch mit Inline-block-bodies fuer
        ungespeicherte Vorschau). persona_type kommt aus mod_config["persona_type"].

    Fallback-Haerte: Existiert eine Mod-Konfig, fehlt aber eine referenzierte Block-Datei,
    scheitert compose_persona HART (FileNotFoundError/ValueError) — es wird NIEMALS still
    auf den Monolith zurueckgefallen.
    """
    from persona_composer import compose_persona, find_mod_config_for

    if mod_config is not None:
        return compose_persona(mod_config)

    found = find_mod_config_for(prompt_file)
    if found is None:
        # Systemgrenze: keine zerlegte Variante existiert -> Monolith-Pfad.
        return parse_prompt_file(prompt_file)
    cfg, persona_type = found
    return compose_persona(cfg, persona_type)


# MJ-Dialekt-Block-Pfad: das (versionsfreie) Modell-Tier, dessen EINZIGER Provider "mj"
# ist (provider_registry.PROVIDERS["mj"].models == ["mj"], default_for == ["mj"]).
# Damit ist der Tier-String ein belastbarer MJ-ness-Proxy AM Persona-Bau-Punkt -- die
# finale Provider-Aufloesung (resolve_provider) liegt zeitlich nach dem build_prompt-
# Persona-Load (Codex-Timing-Warnung W-MJ-Persona), das Tier ist da schon bekannt
# (_get_model_tier(self.model)). KEIN provider=="mj"-Check hier (zu frueh).
_MJ_MODEL_TIER = "mj"
_MJ_DIALECT_BLOCK_REL = "blocks/_shared/mj_dialekt_delta.md"


def apply_mj_persona_dialect(system_prompt, model_tier):
    """Haengt den provider-bedingten MJ-Dialekt-Block an einen bereits geladenen Persona-
    System-Prompt an -- ABER NUR wenn das Ziel-Modell Midjourney ist (model_tier == "mj").

    Ein-Werkzeug (REGEL 11): dieser Helfer ist der EINZIGE Ort, an dem der MJ-Dialekt in
    den Systemprompt kommt. Er sitzt direkt hinter der zentralen Persona-Lade-Tuer
    (load_persona) und arbeitet auf dem fertig komponierten Body-String -- damit deckt er
    den Compose- UND den Monolith-Fallback-Pfad gleichermassen ab (beide liefern denselben
    String-Shape). Die Persona-Bloecke selbst bleiben BYTE-unberuehrt (Persona-Schutz P0);
    der Delta-Block UEBERSTIMMT die Nano-isms per Gegen-Anweisung statt sie herauszuschneiden.

    HARTES Gate: bei jedem anderen Tier (Nano/Google/Kie/...) wird der ORIGINAL-String
    UNVERAENDERT zurueckgegeben -- byte-gleich, kein Append. So bleibt der Nicht-MJ-Pfad
    nachweisbar unberuehrt.

    Args:
        system_prompt: Der geladene Persona-Body (load_persona(...)["prompt_body"]).
        model_tier: Normalisiertes Modell-Tier (_get_model_tier(self.model)). Nur exakt
            "mj" loest den Dialekt-Anhang aus.

    Returns:
        Den unveraenderten system_prompt (Nicht-MJ) ODER system_prompt + Trenner + Delta (MJ).

    Raises:
        FileNotFoundError/ValueError: wenn der Delta-Block fehlt/leer ist UND das Ziel MJ ist.
            HART scheitern statt still ohne Dialekt weiterzulaufen (kein stiller MJ-Bau mit
            Nano-Prompt). Bei Nicht-MJ wird der Block NIE gelesen -> kein Fehler.
    """
    if model_tier != _MJ_MODEL_TIER:
        return system_prompt
    from persona_composer import _strip_block_head
    block_path = (PROMPTS_DIR / _MJ_DIALECT_BLOCK_REL)
    if not block_path.is_file():
        raise FileNotFoundError(
            f"apply_mj_persona_dialect: MJ-Dialekt-Block fehlt: {block_path}. "
            f"Ziel ist Midjourney (model_tier={model_tier!r}) -- HART scheitern statt MJ "
            f"still mit reinem Nano-Prompt zu fahren."
        )
    delta = _strip_block_head(block_path.read_text(encoding="utf-8")).strip()
    if not delta:
        raise ValueError(
            f"apply_mj_persona_dialect: MJ-Dialekt-Block leer nach Kopf-Strip: {block_path}. "
            f"Leerer Delta-Block ist ein Bau-Fehler -- HART scheitern."
        )
    base = (system_prompt or "").rstrip()
    return base + "\n\n" + delta


def inject_description(system_prompt, description):
    """Injiziert die User-Beschreibung in den System-Prompt.

    Pfad A (Marker da): ersetzt den ersten ``> [...]``-Block durch die Beschreibung.
    Pfad B (Marker fehlt): stellt einen klar identifizierten REGIEANWEISUNG-Block voran
    + emittiert WARN-Log einmal pro Aufruf (Audit-Spur damit der Marker-Drift sichtbar wird).

    Wurzel-Fix 2026-05-03: Personas v8/v9 haben den Marker nicht (entsorgt zwischen v6/v7/v8),
    silent NO-OP fuehrte zu Description-wird-ignoriert-Bug.
    """
    if not description or not description.strip():
        return system_prompt
    desc_clean = description.strip()
    new_prompt, n_replaced = re.subn(
        r'^> \[.*$', f"> {desc_clean}", system_prompt, count=1, flags=re.MULTILINE
    )
    if n_replaced > 0:
        return new_prompt
    # Pfad B: Marker fehlt — Block voranstellen + Warning
    print("[INJECT_DESC] WARN: Persona hat keinen `> [...]`-Marker — Beschreibung wird vorangestellt")
    return f"# REGIEANWEISUNG\n\n{desc_clean}\n\n---\n\n{system_prompt}"


# ─── Timeout-Sentinels + Übersetzungs-Helper (I-Timeout-System Phase 1) ──────

# EIN kanonischer Sentinel für "kein Timeout / aus" (NICHT 0/None).
# math.inf fällt durch alle `>`-Vergleiche in robust_poll → nie Wall-Clock-Kill.
TIMEOUT_OFF = math.inf

# 5 Min echter Bewegungslosigkeit = Kanal tot; entkoppelt von max_total, Codex-Auflage A 2026-07-01
VIDEO_STALL_DEFAULT = 300


def to_robust_poll(v):
    """Übersetzt einen Stufen-Timeout-Wert in das robust_poll-max_total-Format.

    "aus" (v is None) → TIMEOUT_OFF (math.inf): robust_poll fällt durch alle
    `>`-Vergleiche und killt nie per Wall-Clock. Sonst der Wert unverändert.

    Phase-1-Helper, Verdrahtung in Phase 2/4.
    """
    if v is None:
        return TIMEOUT_OFF
    return v


def to_wait_for(v):
    """Übersetzt einen Stufen-Timeout-Wert in das asyncio.wait_for-Format.

    "aus" (v is None) → None: asyncio.wait_for verträgt math.inf NICHT, dort
    bedeutet None "kein Timeout". Sonst der Wert unverändert.

    Phase-1-Helper, Verdrahtung in Phase 2/4.
    """
    if v is None:
        return None
    return v


# ─── Retry-Helfer (I-Timeout-System Phase 3, W-Timeout-3) ────────────────────

# Die EXAKTEN Hänger-Signaturen die robust_poll bei einem toten Kanal liefert
# (utils.py:1365 Wall-Clock-Timeout, :1418 Stall). Nur diese beiden Formen sind
# retry-würdig: ein neuer Submit→Poll→Save kann einen hängenden Provider-Slot
# neu erwischen. Alles andere (Config/Auth/Validierung/Content/Safety, die
# Fal-Sperre) ist absichtlich gleiche Result-Shape ({"error": ...}), aber
# anderer Grund → NICHT retrybar (sonst feuert der Regler sinnlos gegen einen
# echten Fehler). Substring-Match auf genau diese Marker, NICHT ein generisches
# "timeout" (das würde Fremd-Fehler mitreißen).
_RETRYABLE_HANG_MARKERS = (" Timeout (", " stale — ")


def _is_retryable_hang(result) -> bool:
    """True nur wenn result ein robust_poll-Hänger ist (Wall-Clock-Timeout ODER
    Stall). Prädikat für retry_generation (W-Timeout-3 Auflage A, Wurzel).

    Retrybar ist AUSSCHLIESSLICH ein Dict mit "error"-Text, der eine der beiden
    robust_poll-Hänger-Signaturen trägt. Erfolge (kein "error") und alle anderen
    error-Results (Config/Auth/Validierung/Content, Fal-Sperre) sind FALSE.
    """
    if not isinstance(result, dict):
        return False
    err = result.get("error")
    if not isinstance(err, str):
        return False
    return any(marker in err for marker in _RETRYABLE_HANG_MARKERS)


def retry_generation(fn, n):
    """Wiederholt fn() bis zu n-mal, ABER nur solange das Result ein robust_poll-
    Hänger ist (Timeout/Stall). W-Timeout-3, Konzept "Retry als eigener Regler".

    Args:
        fn: Callable ohne Args, gibt ein Result-Dict zurück (der komplette
            Provider-Dispatch submit→poll→save EINES bereits aufgelösten
            Anbieters). KEIN Re-Resolve im fn — der Retry bleibt beim gewählten
            Provider (kein stiller Anbieter-Wechsel).
        n: Anzahl WIEDERHOLUNGEN (int). n<=0 → genau EIN fn()-Aufruf, sofortiger
           Return, KEIN Loop/Log/Timing-Overhead (verhaltensidentisch zu "Retry
           aus", Default). n>=1 → bis zu (1+n) Versuche.

    Retry-Trigger ist REIN das Result-Dict (_is_retryable_hang), NIE eine
    Exception (Konzept wörtlich: "nicht auf Exceptions"). Das erste Nicht-Hänger-
    Result — Erfolg ODER nicht-retrybarer Fehler — wird sofort zurückgegeben.
    Jeder Retry-Versuch loggt EINE sichtbare Zeile (Kosten-/Sichtbarkeits-Auflage
    Codex — kein stiller Retry).
    """
    # Typschutz am oeffentlichen Helper (W-Timeout-3 Mini-Fix, Codex-Restrisiko):
    # ein programmatischer Caller koennte n="1" liefern -> ohne Coerce TypeError bei
    # `"1" <= 0`. n=None/ungueltig -> 0 = Pass-Through wie bisher. Keine weitere Logik.
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 0

    # n<=0: der Default-Pfad ("Retry aus"). Direkter Aufruf, byte-gleich zu heute.
    if n <= 0:
        return fn()

    result = fn()
    attempt = 0
    while attempt < n and _is_retryable_hang(result):
        attempt += 1
        print(f"[RETRY] Versuch {attempt}/{n} nach Hänger: {result.get('error')}")
        result = fn()
    return result


# ─── Robust Poll Helper ──────────────────────────────────────────────────────

def robust_poll(poll_fn, *, label="POLL", max_total=240, max_stale=60, max_errors=5,
                interval=3, log_every=10):
    """Universeller Poll-Loop mit Early-Abort.

    Args:
        poll_fn: Callable, wird pro Tick aufgerufen. Muss dict zurückgeben mit:
                 - "status": str — aktueller Status
                 - "done": bool — True wenn fertig (Erfolg ODER Fehler)
                 - "result": any — Ergebnis bei done=True
                 - "error": str|None — Fehler bei done=True mit Fehler
                 Kann auch Exception werfen → wird als Fehler-Tick gezählt.
        label: Prefix für Log-Ausgaben
        max_total: Sekunden absolutes Maximum
        max_stale: Sekunden ohne Statuswechsel → Abbruch
        max_errors: Aufeinanderfolgende Fehler-Ticks → Abbruch
        interval: Sekunden zwischen Polls
        log_every: Alle N Ticks Status loggen (auch ohne Wechsel)

    Returns:
        dict mit "success" und "result" oder "error"
    """
    if max_total is None or max_stale is None:
        raise ValueError(
            "robust_poll: max_total/max_stale=None nicht erlaubt — "
            "nutze TIMEOUT_OFF (math.inf) für 'kein Timeout'"
        )

    import time

    start = time.time()
    last_status = ""
    last_detail = ""
    last_change = start
    error_streak = 0
    tick = 0

    while True:
        time.sleep(interval)
        tick += 1
        elapsed = time.time() - start

        # Absolutes Maximum
        if elapsed > max_total:
            return {"error": f"{label} Timeout ({int(elapsed)}s). Letzter Status: {last_status or '(nie erhalten)'}"}

        # Poll aufrufen
        try:
            info = poll_fn()
        except Exception as e:
            error_streak += 1
            print(f"[{label}] Poll-Fehler ({error_streak}/{max_errors}): {e}")
            if error_streak >= max_errors:
                return {"error": f"{label} abgebrochen — {error_streak} Fehler in Folge. Letzter: {e}"}
            continue

        status = info.get("status", "")
        done = info.get("done", False)

        # Fertig?
        if done:
            if info.get("error"):
                return {"error": info["error"]}
            return {"success": True, "result": info.get("result")}

        # Kein gültiger Status
        if not status:
            error_streak += 1
            if error_streak >= max_errors:
                return {"error": f"{label} abgebrochen — {error_streak}× kein Status. Info: {str(info)[:200]}"}
            continue

        # Gültiger Status → Reset Error-Streak
        error_streak = 0

        # Bewegung? = Status-Wechsel ODER detail-Wechsel (z.B. Queue-Position).
        # detail-Reset (Codex-Auflage A): ein Job mit sich bewegender Queue zählt
        # als "lebt" → kein Stall-Abbruch, auch wenn der Status-Text gleich bleibt.
        detail = info.get("detail", "")
        moved = (status != last_status) or (detail != last_detail)
        if moved:
            last_change = time.time()
        last_detail = detail

        # Log-Verhalten unverändert an den Status-Wechsel gebunden; reine
        # detail-Bewegung erzeugt keine neue Log-Zeile (log_every deckt das ab).
        if status != last_status:
            last_status = status
            extra = detail
            print(f"[{label}] {status}" + (f" ({extra})" if extra else "") + f" [{int(elapsed)}s]")
        elif tick % log_every == 0:
            extra = detail
            print(f"[{label}] Warte... {status}" + (f" ({extra})" if extra else "") + f" [{int(elapsed)}s]")

        # Stale-Check
        stale = time.time() - last_change
        if stale > max_stale:
            return {"error": f"{label} stale — '{status}' seit {int(stale)}s unverändert."}


# ─── Recovery-Routine (V5 Boot-Scan) ────────────────────────────────────────

def scan_and_recover_corrupt_state(state_dirs: list, *, label: str = "RECOVERY") -> dict:
    """Scannt JSON-State-Dateien in übergebenen Verzeichnissen rekursiv.
    Bei nicht-parsbarer Hauptdatei: prüft .prev-Snapshot, wenn parsebar → restore.
    Wenn auch .prev defekt: prüft jüngste .broken_*-Datei, wenn parsebar → restore.
    Wenn alles defekt: nur loggen, keine Aktion.

    Returns: dict mit:
        - checked: int — Anzahl geprüfter Dateien
        - recovered_from_prev: int — Restores aus .prev
        - recovered_from_broken: int — Restores aus .broken_*
        - still_corrupt: list[str] — Dateien die nicht wiederhergestellt konnten
    """
    checked = 0
    recovered_from_prev = 0
    recovered_from_broken = 0
    still_corrupt = []

    for state_dir_input in state_dirs:
        state_dir = Path(state_dir_input)
        if not state_dir.exists():
            print(f"[{label}] Verzeichnis nicht vorhanden (skip): {state_dir}", flush=True)
            continue

        # Rekursiv alle *.json Dateien finden.
        # BEWUSST OHNE is_backup_sibling-Filter: Recovery MUSS die Backup-
        # Geschwister (.prev/.broken_/.unrecoverable_) sehen, um daraus zu
        # restaurieren. Das ist die EINZIGE dokumentierte Ausnahme der
        # is_backup_sibling-Vertragsregel (siehe utils.py is_backup_sibling).
        json_files = list(state_dir.glob("**/*.json"))

        for json_path in json_files:
            checked += 1

            # Versuchen die Hauptdatei zu parsen
            try:
                content = json_path.read_text(encoding="utf-8")
                json.loads(content)
                # Erfolgreich geparse – nothing to do
                continue
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Defekt erkannt
                pass
            except OSError as read_err:
                still_corrupt.append(str(json_path))
                print(f"[{label}] FAIL {json_path} nicht lesbar: {read_err}", flush=True)
                continue

            # Hauptdatei ist defekt – versuche .prev
            prev_path = json_path.with_name(json_path.stem + ".prev" + json_path.suffix)
            if prev_path.exists():
                try:
                    prev_content = prev_path.read_text(encoding="utf-8")
                    json.loads(prev_content)
                    # .prev ist valid – restore
                    ts = time.strftime("%Y%m%d_%H%M%S")
                    # Backup-Sibling-Marker .unrecoverable_<TS> (Erkennung: is_backup_sibling).
                    unrecoverable = json_path.with_name(f"{json_path.stem}.unrecoverable_{ts}{json_path.suffix}")
                    try:
                        json_path.rename(unrecoverable)
                    except OSError as rename_err:
                        print(f"[{label}] Fehler beim Umbenennen der defekten Datei {json_path}: {rename_err}", flush=True)
                        still_corrupt.append(str(json_path))
                        continue

                    try:
                        shutil.copy2(prev_path, json_path)
                        # Datei und parent-dir fsync
                        try:
                            with open(json_path, "rb") as f:
                                os.fsync(f.fileno())
                            dir_fd = os.open(str(json_path.parent), os.O_RDONLY)
                            try:
                                os.fsync(dir_fd)
                            finally:
                                os.close(dir_fd)
                        except OSError:
                            pass  # fsync-Fehler nicht blockierend für Recovery

                        recovered_from_prev += 1
                        print(f"[{label}] OK {json_path.name} aus .prev wiederhergestellt", flush=True)
                        continue
                    except OSError as copy_err:
                        print(f"[{label}] Fehler beim Restore aus .prev für {json_path}: {copy_err}", flush=True)
                        still_corrupt.append(str(json_path))
                        continue

                except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                    # .prev auch defekt – weiter
                    pass

            # .prev nicht vorhanden oder auch defekt – versuche jüngste .broken_*
            broken_pattern = f"{json_path.stem}.broken_*{json_path.suffix}"
            broken_candidates = list(json_path.parent.glob(broken_pattern))

            if broken_candidates:
                # Neueste nach Mtime
                broken_candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                broken_path = broken_candidates[0]

                try:
                    broken_content = broken_path.read_text(encoding="utf-8")
                    json.loads(broken_content)
                    # .broken_* ist valid – restore
                    ts = time.strftime("%Y%m%d_%H%M%S")
                    # Backup-Sibling-Marker .unrecoverable_<TS> (Erkennung: is_backup_sibling).
                    unrecoverable = json_path.with_name(f"{json_path.stem}.unrecoverable_{ts}{json_path.suffix}")
                    try:
                        json_path.rename(unrecoverable)
                    except OSError as rename_err:
                        print(f"[{label}] Fehler beim Umbenennen der defekten Datei {json_path}: {rename_err}", flush=True)
                        still_corrupt.append(str(json_path))
                        continue

                    try:
                        shutil.copy2(broken_path, json_path)
                        # fsync
                        try:
                            with open(json_path, "rb") as f:
                                os.fsync(f.fileno())
                            dir_fd = os.open(str(json_path.parent), os.O_RDONLY)
                            try:
                                os.fsync(dir_fd)
                            finally:
                                os.close(dir_fd)
                        except OSError:
                            pass

                        recovered_from_broken += 1
                        print(f"[{label}] OK {json_path.name} aus {broken_path.name} wiederhergestellt", flush=True)
                        continue
                    except OSError as copy_err:
                        print(f"[{label}] Fehler beim Restore aus {broken_path.name}: {copy_err}", flush=True)
                        still_corrupt.append(str(json_path))
                        continue

                except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                    # Auch .broken_* defekt
                    pass

            # Keine Recovery möglich
            still_corrupt.append(str(json_path))
            print(f"[{label}] FAIL {json_path.name} unparsebar — .prev und .broken_* auch defekt/nicht vorhanden", flush=True)

    return {
        "checked": checked,
        "recovered_from_prev": recovered_from_prev,
        "recovered_from_broken": recovered_from_broken,
        "still_corrupt": still_corrupt,
    }


# ---------------------------------------------------------------------------
#  MD5 mit CRLF-Normalisierung — autocrlf-toleranter Source/Cache-Vergleich
# ---------------------------------------------------------------------------
#
#  Wurzel: MEMO_Parallel_Chat_Stabilisierung.md #58 D47 (W-PC-Stab7 Codex-Befund):
#  Kein zentraler Helper im Repo, Pattern wurde mehrfach inline kopiert (Skill-Audits,
#  Cache-MATCH-Checks). Git autocrlf=true produziert LF/CRLF-Drift zwischen Worktree-
#  Versionen bei inhaltlich identischem Text -> blosser md5 auf rohen Bytes liefert
#  False-Mismatch. W-PC-Stab8 B3-Heilung zentralisiert das Pattern.
# ---------------------------------------------------------------------------


def md5_crlf_norm(path) -> str:
    """MD5-Hash mit CRLF-Normalisierung (autocrlf-tolerant).

    Pflicht-Pattern fuer Source/Cache-Vergleiche (Plugin-Source vs. Cache-Mirror).
    Git autocrlf=true erzeugt LF/CRLF-Drift zwischen Worktree-Versionen bei
    inhaltlich gleichem Text. Diese Funktion normalisiert Bytes vor Hash auf LF.

    Args:
        path: Datei-Pfad (str oder Path).

    Returns:
        Hex-MD5-String (32 Zeichen).

    Wurzel: MEMO_Parallel_Chat_Stabilisierung.md #58 D47 (W-PC-Stab7 Codex-Befund:
    kein zentraler Helper im Repo, Pattern ueberall inline). W-PC-Stab8 B3-Heilung.
    """
    import hashlib
    with open(path, "rb") as f:
        return hashlib.md5(f.read().replace(b"\r\n", b"\n")).hexdigest()  # noqa: S324 - CRLF-normalisierter Source/Cache-Fingerabdruck, keine Sicherheit


# ---------------------------------------------------------------------------
#  Dossier-/LLM-Hilfsfunktionen (W-AN-5 Deduplizierung, Set-B 2026-06-01)
#  Heimat utils.py statt pipeline_helpers.py: pipeline_helpers importiert dossier
#  (Zeile 15), dossier wuerde pipeline_helpers importieren -> Zyklus. utils ist
#  Leaf-Modul (keine Konsumenten-Imports) -> zyklusfrei.
# ---------------------------------------------------------------------------


def get_slots(version, slot_name):
    """Liest version["<slot_name>_slots"] mit Fallback auf {}.

    Ersetzt das wiederholte `version.get("<x>_slots") or {}`-Muster.
    None-version / fehlender Key / None-Wert / leeres Dict -> {}.
    """
    return (version or {}).get(f"{slot_name}_slots") or {}


def extract_json_from_llm(text):
    """Schneidet ```json...```-Code-Fences ab und parst JSON.

    Byte-treue Konsolidierung der 3 identischen Inline-Bloecke. Der Erfolgspfad
    (valides JSON nach Fence-Abschnitt) bleibt bit-identisch -- der Bestand-Caller
    dossier.py:2485 sieht kein veraendertes Verhalten.

    Additiver Klammer-Fallback NUR wenn der primaere json.loads scheitert: aus dem
    (bereits fence-bereinigten) Kandidaten wird das erste '{' bis zum letzten '}'
    herausgeschnitten und erneut geparst -- rettet LLM-Antworten mit Prosa-Rahmen
    um das JSON. Scheitert auch das, wird die urspruengliche Parse-Exception
    weitergeworfen (NIE still None/{}; P0 keine stillen Fehler). KEIN
    trailing-Komma-Repair (ein ',}'/',]' innerhalb eines String-Werts liesse sich
    sonst still verfaelschen).
    """
    if "```json" in text:
        candidate = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        candidate = text.split("```")[1].split("```")[0]
    else:
        candidate = text
    candidate = candidate.strip()
    try:
        return json.loads(candidate)
    except (json.JSONDecodeError, ValueError) as original_exc:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(candidate[start:end + 1])
            except (json.JSONDecodeError, ValueError):
                pass
        raise original_exc
