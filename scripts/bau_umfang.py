"""Umfang eines einzelnen Bau-Laufs; nur Beobachtung, nie ein Bau-Tor.

Vorher bleibt im Prozess. Nur der Erststand der Block-Pfade reist im GraphState;
das Ergebnis ergaenzt die vorhandene Bau-Bericht-Zeile, keine eigene Akte.
"""
import ast
from contextlib import contextmanager
from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import os

from pruef_stufe import dateien_aus
from start_hilfe import verborgen_kwargs


def _hinweis(grund):
    sys.stderr.write("[UMFANG] nicht gemessen: %s\n" % grund)


@contextmanager
def bericht_sperre(verzeichnis):
    """Append und atomaren Ersatz gemeinsam serialisieren, ohne Sperrdatei.

    Windows: benannter Kernel-Mutex, POSIX: flock des vorhandenen Ordners.
    Der Ordner bleibt beim Ersetzen der JSONL-Datei identisch. Kein Timeout:
    INFINITE (Win32-Doku WaitForSingleObject), bzw. blockierendes LOCK_EX.
    Nur die kurze Datei-Transaktion liegt unter der Sperre, nie der Bau.
    """
    verzeichnis = Path(verzeichnis).resolve()
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.ReleaseMutex.argtypes = [wintypes.HANDLE]
        kernel.ReleaseMutex.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        name = "Global\\KS-Bau-Bericht-" + hashlib.sha256(
            os.path.normcase(str(verzeichnis)).encode("utf-8")).hexdigest()
        handle = kernel.CreateMutexW(None, False, name)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            status = kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
            if status not in (0, 0x80):  # WAIT_OBJECT_0 / WAIT_ABANDONED: Besitz erteilt.
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                yield
            finally:
                if not kernel.ReleaseMutex(handle):
                    raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if not kernel.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())
    else:
        import fcntl
        fd = os.open(verzeichnis, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _git(wurzel, *args):
    lauf = subprocess.run(["git", *args], cwd=wurzel, capture_output=True,
                          stdin=subprocess.DEVNULL, **verborgen_kwargs())
    if lauf.returncode:
        raise RuntimeError(lauf.stderr.decode("utf-8", "replace").strip())
    return lauf.stdout


def _inhalt(wurzel, pfad):
    if (Path(wurzel) / pfad).is_dir():
        return b""  # Modul-Pfad: Inhalte werden je geaenderter Datei gemessen.
    try:
        return (Path(wurzel) / pfad).read_bytes()
    except FileNotFoundError:
        return b""


def _merkmale(inhalt, pfad):
    # Keine Quelltexte im Snapshot: Namen plus Zeilen-Hashes fuer +/-.
    namen = set()
    if pfad.endswith(".py") and inhalt:
        baum = ast.parse(inhalt, filename=pfad)

        def sammeln(knoten, praefix=""):
            for kind in ast.iter_child_nodes(knoten):
                if isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = praefix + kind.name
                    if not isinstance(kind, ast.ClassDef):
                        namen.add(name)
                    sammeln(kind, name + ".")
                else:
                    sammeln(kind, praefix)
        sammeln(baum)
    zeilen = [hashlib.sha256(z).digest() for z in inhalt.splitlines()]
    return namen, zeilen


def _block_fingerabdruck(wurzel, pfad):
    """Datei wie im Graphen; Verzeichnis als Git-Dateimenge samt Inhalten.

    Ignorierte Dateien gehoeren wie bei git status nicht zur Messung. Pfade
    und geloeschte versionierte Dateien gehen mit ein (auch Umbenennungen).
    """
    from graph_prototype_w_graph2 import _pfad_fingerabdruck
    if not (Path(wurzel) / pfad).is_dir():
        return _pfad_fingerabdruck(wurzel, pfad)
    kinder = sorted(set(p.decode("utf-8", "surrogateescape") for p in
                        _git(wurzel, "ls-files", "-z", "--cached", "--others",
                             "--exclude-standard", "--", ":(literal)" + pfad).split(b"\0") if p))
    inhalte = [(p, _pfad_fingerabdruck(wurzel, p)) for p in kinder]
    return "verzeichnis:" + hashlib.sha256(
        json.dumps(inhalte, ensure_ascii=True).encode("ascii")).hexdigest()


def erststand(wurzel, pfade):
    """Block-Anfangsstand unabhaengig vom AST-Snapshot, auch fuer Module."""
    return {p: _block_fingerabdruck(wurzel, p) for p in pfade}


def vorher(wurzel, auftrag_pfad, welle_id):
    """Arbeitsstand (auch Uncommittetes) am Rundenanfang, keine Datei."""
    from graph_prototype_w_graph2 import _geaenderte_pfade, _pfad_fingerabdruck
    pfade, meldungen = dateien_aus(auftrag_pfad)
    if pfade is None:
        raise RuntimeError("; ".join(meldungen))
    for meldung in meldungen:
        sys.stderr.write("[UMFANG] %s\n" % meldung)
    offene = set(_geaenderte_pfade(wurzel, ()))
    return {
        "welle_id": welle_id,
        "erststand": erststand(wurzel, pfade),
        # Die Commit-Marke spart Auftrag/Uebergabe aus; die Messung nicht.
        # Ihr eigener vollstaendiger Anfangsstand bleibt nur im Speicher.
        "start_stand": {p: _pfad_fingerabdruck(wurzel, p) for p in offene},
        "merkmale": {p: _merkmale(_inhalt(wurzel, p), p)
                     for p in set(pfade) | offene},
    }


def messen(auftrag_pfad, start_head, start_stand, erststand, wurzel, welle_id,
           *, vorher_stand=None):
    """Ein Lauf gegen seinen Anfang; Fehler werden laut, Ergebnis bleibt unberuehrt."""
    try:
        return _messen(auftrag_pfad, start_head, start_stand, erststand,
                       wurzel, welle_id, vorher_stand)
    except (OSError, ValueError, RuntimeError, SyntaxError) as exc:
        _hinweis(str(exc))
        return None


def _messen(auftrag_pfad, start_head, start_stand, erststand, wurzel, welle_id,
            snapshot):
    from graph_prototype_w_graph2 import _geaenderte_pfade, _pfad_fingerabdruck
    if not start_head or start_stand is None:
        raise ValueError("Bau-Start-HEAD oder Arbeitsstand fehlt")
    if snapshot is None or snapshot["welle_id"] != welle_id:
        raise ValueError("Vorher-Satz fehlt oder gehoert zu anderer Welle")
    start_stand = {**start_stand, **snapshot["start_stand"]}
    pfade, meldungen = dateien_aus(auftrag_pfad)
    if pfade is None:
        raise ValueError("; ".join(meldungen))
    erwartet = set(pfade)
    if erwartet and erststand is None:
        raise ValueError("Erststand der Welle fehlt")
    kandidaten = set(_geaenderte_pfade(wurzel, ())) | set(start_stand)
    head = _git(wurzel, "rev-parse", "HEAD").decode().strip()
    if head != start_head:
        kandidaten.update(p.decode("utf-8", "surrogateescape") for p in
                          _git(wurzel, "diff", "--name-only", "-z",
                               start_head + "..HEAD").split(b"\0") if p)
    geaendert = sorted(p for p in kandidaten if p not in start_stand or
                      _pfad_fingerabdruck(wurzel, p) != start_stand[p])
    neu = {}
    plus = minus = 0
    for pfad in geaendert:
        if pfad in snapshot["merkmale"]:
            vorher_namen, vorher_zeilen = snapshot["merkmale"][pfad]
        else:
            # Sauber beim Start: Namen ausschliesslich aus dem Start-Commit.
            vorhanden = _git(wurzel, "ls-tree", "-z", start_head, "--", pfad)
            alt = _git(wurzel, "show", start_head + ":" + pfad) if vorhanden else b""
            vorher_namen, vorher_zeilen = _merkmale(alt, pfad)
        nachher_namen, nachher_zeilen = _merkmale(_inhalt(wurzel, pfad), pfad)
        if nachher_namen - vorher_namen:
            neu[pfad] = sorted(nachher_namen - vorher_namen)
        for art, a, b, c, d in difflib.SequenceMatcher(
                None, vorher_zeilen, nachher_zeilen, autojunk=False).get_opcodes():
            if art != "equal":
                minus += b - a
                plus += d - c
    leerfall = not erwartet
    ausserhalb = ([p for p in geaendert if not any(
        p == e or p.startswith(e.rstrip("/") + "/") for e in erwartet)]
        if not leerfall else None)
    fehlt = (sorted(p for p in erwartet if
                    _block_fingerabdruck(wurzel, p) == erststand[p])
             if not leerfall else None)
    if leerfall:
        sys.stderr.write("[UMFANG] fehlt/außerhalb: nicht gemessen, kein Block\n")
    sys.stderr.write("[UMFANG] Fehlende Tests ohne Block-Eintrag: nicht gemessen\n")
    return dict(geaendert=geaendert, ausserhalb=ausserhalb, fehlt=fehlt,
                funktionen_neu=neu,
                test_ueberzaehlig=([p for p in ausserhalb if p.startswith("tests/")]
                                   if ausserhalb is not None else None),
                doku_ueberzaehlig=([p for p in ausserhalb if
                                    p.startswith("docs/") or p.endswith(".md")]
                                   if ausserhalb is not None else None),
                zeilen_plus=plus, zeilen_minus=minus, leerfall=leerfall)


def nachtragen(root, welle_id, set_id, umfang, *, t0):
    """Genau die eigene Zeile (Identitaet und ts >= t0), atomar ersetzen.

    Kein Treffer oder mehrere Treffer: kein Schreiben, insbesondere nie eine
    aeltere Zeile ergaenzen. Systemgrenze zum best-effort-Bau-Bericht.
    """
    temp = None
    try:
        pfad = Path(root) / "_runtime" / "bau_berichte" / (welle_id + ".jsonl")
        with bericht_sperre(pfad.parent):
            text = pfad.read_text(encoding="utf-8")
            zeilen = text.splitlines(keepends=True)
            treffer = []
            for i, zeile in enumerate(zeilen):
                obj = json.loads(zeile)
                if (obj["welle_id"] == welle_id and obj["set_id"] == set_id
                        and datetime.fromisoformat(obj["ts"]) >= t0):
                    treffer.append((i, obj))
            if len(treffer) != 1:
                raise ValueError("Bau-Bericht: %d Zeilen dieses Laufs, erwartet genau eine" % len(treffer))
            i, obj = treffer[0]
            obj["umfang"] = umfang
            zeilen[i] = json.dumps(obj, ensure_ascii=False) + "\n"
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                             dir=pfad.parent, delete=False) as datei:
                temp = datei.name
                datei.write("".join(zeilen))
            os.replace(temp, pfad)
            temp = None
        return True
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _hinweis(str(exc))
        return False
    finally:
        if temp is not None:
            try:
                os.unlink(temp)
            except OSError as exc:
                _hinweis("temporaerer Bericht nicht entfernt: %s" % exc)
