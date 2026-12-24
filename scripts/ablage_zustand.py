"""Kleine JSON-Ablage ueber Prozessgrenzen (SYS-PCLAST-01 W8, E1/E2).

Zweck: eine Maschine-weite Datei (Merker der Nachlese, Modell-Zwischenspeicher), damit
wiederholte Programmstarts (`gh`, `opencode models`) entfallen.

Form uebernommen aus `pruefer_rotation.py` (dort unveraendert): Ort ausserhalb jedes
Arbeitsbaums, Lesen-Aendern-Schreiben unter dem Schloss `_Schloss` (Wartezeit
`SCHLOSS_TIMEOUT_S` = 5,0 s, kein neuer Wert), Schreiben ueber `tempfile.mkstemp` im
Zielordner + `os.replace`. Jeder `OSError` wird geschluckt und als EINE Zeile gemeldet;
der Aufrufer laeuft dann ohne Ablage mit gleichem Ergebnis weiter. Leser vertragen eine
fehlende, leere, halbe oder kaputte Datei (= leer).

ORT: `%LOCALAPPDATA%/ks-bau/<name>` (sonst `<echtes Heim>/.cache/ks-bau/<name>`), umstellbar
ueber die Umgebungsvariable `KS_ABLAGE_ORDNER` (Tests; ein Ordner statt einer Datei).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from functools import lru_cache

_ORDNER = "ks-bau"
ORDNER_ENV = "KS_ABLAGE_ORDNER"
SCHEMA = 1


def _melde_stderr(text):
    sys.stderr.write(text + "\n")


def _rotation():
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import pruefer_rotation                                # noqa: PLC0415
    return pruefer_rotation


@lru_cache(maxsize=1)
def konto_standardpfad():
    """Standardablage aus dem Konto, unabhaengig von Umgebungsvariablen."""
    if os.name == "nt":
        import ctypes
        import uuid
        guid = (ctypes.c_ubyte * 16).from_buffer_copy(
            uuid.UUID("F1B32785-6FBA-4FCF-9D55-7B8E7F157091").bytes_le)
        ziel = ctypes.c_wchar_p()
        shell = ctypes.WinDLL("shell32", use_last_error=True)
        ole = ctypes.WinDLL("ole32", use_last_error=True)
        shell.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                               ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
        shell.SHGetKnownFolderPath.restype = ctypes.c_long
        ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        code = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ziel))
        if code:
            raise OSError("SHGetKnownFolderPath fehlgeschlagen: %s" % code)
        try:
            return os.path.join(ziel.value, _ORDNER)
        finally:
            ole.CoTaskMemFree(ctypes.cast(ziel, ctypes.c_void_p))
    from clean_child_env import echtes_home
    return os.path.join(str(echtes_home()), ".cache", _ORDNER)


def pruefe_testpfad(ziel):
    """Verhindert waehrend eines Tests Zugriffe auf die Konto-Ablage."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        konto = konto_standardpfad()
        norm = lambda p: os.path.normcase(os.path.realpath(p))
        z, k = norm(ziel), norm(konto)
        try:
            darunter = os.path.commonpath((z, k)) == k
        except ValueError:
            darunter = False
        if darunter:
            raise RuntimeError("Test-Ablage gesperrt: Ziel %s; Konto %s" % (ziel, konto))
    return ziel


def ordner():
    """Ordner der Ablage-Dateien. Legt nichts an."""
    gesetzt = os.environ.get(ORDNER_ENV)
    if gesetzt:
        return pruefe_testpfad(gesetzt)
    wurzel = os.environ.get("LOCALAPPDATA")
    if not wurzel:
        hier = os.path.dirname(os.path.abspath(__file__))
        if hier not in sys.path:
            sys.path.insert(0, hier)
        from clean_child_env import echtes_home             # noqa: PLC0415
        wurzel = os.path.join(str(echtes_home()), ".cache")
    return pruefe_testpfad(os.path.join(wurzel, _ORDNER))


def pfad(name):
    return os.path.join(ordner(), name)


def lies(name, melder=None):
    """`eintraege` der Datei als dict; bei jedem Ausfall (fehlt, kaputt, falsche Form) `{}`.
    Fehlende Datei: still leer. Kaputte/nicht lesbare/falsch geformte Datei: leer + EINE
    Meldezeile (Datei bleibt unberuehrt)."""
    melder = melder or _melde_stderr
    try:
        with open(pfad(name), "r", encoding="utf-8") as fh:
            roh = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        melder("[ablage] WARNUNG: %s nicht lesbar (%s) - Lauf geht ohne Ablage weiter."
               % (name, exc))
        return {}
    if not isinstance(roh, dict) or roh.get("schema") != SCHEMA:
        melder("[ablage] WARNUNG: %s hat unbekannte Form - Lauf geht ohne Ablage weiter."
               % name)
        return {}
    eintraege = roh.get("eintraege")
    if isinstance(eintraege, dict):
        return eintraege
    melder("[ablage] WARNUNG: %s hat unbekannte Form - Lauf geht ohne Ablage weiter."
           % name)
    return {}


def anhaengen(name, zeile, melder=None, timeout=None) -> bool:
    """Eine ASCII-sichere JSON-Zeile, ohne Rotation, unter dem Bestandsschloss.

    Ein Handle fuer Endbyte-Pruefung, Heilung und eine Schreibung. Kein Lesen
    der ganzen Datei. Auch Fehler des Melders verlassen diese Systemgrenze nie.
    `timeout=None` behaelt die 5,0 s des Bestandsschlosses bei.
    """
    melder = melder or _melde_stderr
    try:
        ziel = pfad(name)
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        rot = _rotation()
        schloss = rot._Schloss(ziel) if timeout is None else rot._Schloss(ziel, timeout)
        with schloss:
            if not schloss.hat:
                raise TimeoutError('Schloss nicht bekommen')
            daten = (json.dumps(zeile, ensure_ascii=True) + os.linesep).encode('utf-8')
            try:
                fh = open(ziel, 'r+b')
            except FileNotFoundError:
                fh = open(ziel, 'w+b')
            with fh:
                if fh.seek(0, os.SEEK_END):
                    fh.seek(-1, os.SEEK_END)
                    if fh.read(1) != b'\n':
                        daten = os.linesep.encode('ascii') + daten
                fh.write(daten)
        return True
    except Exception as exc:
        try:
            melder('[ablage] WARNUNG: %s nicht geschrieben (%s).' %
                   (name, type(exc).__name__))
        except Exception:
            pass
        return False


def aendere(name, funktion, melder=None, timeout=None):
    """Lesen-Aendern-Schreiben unter dem Schloss. `funktion(eintraege) -> eintraege` (darf
    das uebergebene dict aendern oder ein neues liefern). -> True, wenn geschrieben.

    Schloss nicht zu bekommen, Ordner nicht anlegbar, Schreib-/Austauschfehler (auch
    `PermissionError`): NICHT geschrieben, eine Meldezeile, Rueckgabe False."""
    melder = melder or _melde_stderr
    ziel = pfad(name)
    verz = os.path.dirname(ziel)
    try:
        os.makedirs(verz, exist_ok=True)
    except OSError as exc:
        melder("[ablage] WARNUNG: Ordner %s nicht anlegbar (%s) - %s ohne Ablage."
               % (verz, exc, name))
        return False
    rot = _rotation()
    # None preserves the existing 5.0 s default for all other callers.
    schloss = rot._Schloss(ziel) if timeout is None else rot._Schloss(ziel, timeout)
    # Der Wert fuer die Meldung kommt vom Aufrufer, nicht aus dem Schloss-Objekt (alte/fremde
    # Schloss-Klassen kennen kein `.timeout`).
    grenze = rot.SCHLOSS_TIMEOUT_S if timeout is None else timeout
    try:
        schloss.__enter__()
    except (OSError, TimeoutError) as exc:
        melder("[ablage] WARNUNG: Schloss fuer %s nicht betretbar (%s) - nicht "
               "geschrieben." % (name, exc))
        return False
    try:
        return _unter_schloss(name, funktion, melder, rot, schloss, ziel, verz, grenze)
    finally:
        # Fehler beim Verlassen brechen den Aufrufer nicht ab; Ausnahmen aus `funktion`
        # (Programmfehler) laufen unveraendert weiter.
        try:
            schloss.__exit__(None, None, None)
        except (OSError, TimeoutError) as exc:
            melder("[ablage] WARNUNG: Schloss fuer %s nicht sauber freigegeben (%s)."
                   % (name, exc))


def _unter_schloss(name, funktion, melder, rot, schloss, ziel, verz, grenze):
    if not schloss.hat:
        melder("[ablage] WARNUNG: Schloss fuer %s nicht bekommen (%.1f s) - nicht "
               "geschrieben." % (name, grenze))
        return False
    neu = funktion(dict(lies(name, melder)))
    if not isinstance(neu, dict):
        return False
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".abl_", suffix=".tmp", dir=verz)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"schema": SCHEMA, "eintraege": neu}, fh, ensure_ascii=False)
        os.replace(tmp, ziel)
        tmp = None
        return True
    except (OSError, TypeError, ValueError) as exc:
        melder("[ablage] WARNUNG: %s nicht geschrieben (%s) - Lauf geht ohne Ablage "
               "weiter." % (name, exc))
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
