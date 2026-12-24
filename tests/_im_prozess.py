# -*- coding: utf-8 -*-
"""Skript im Test-Prozess fahren statt als Kindprozess (regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md V1, V2).

Herkunft: W-TESTBAU-LEICHT-1 (Ticket #1020, BAUPLAN_SYS-TESTBAU-01). Ein eigener
Python-Prozess je Skript-Aufruf kostet auf dem KS-Rechner rund 0,5 s (Start plus
Import von `ticket_sitzung` + `welle_merge`, gemessen 2026-11-02: 0,48-0,52 s;
der alte Sitzungs-Start allein 1,0 s). Dieses Modul faehrt dasselbe Skript ueber
`main(argv)` im Test-Prozess und liefert ein `subprocess.CompletedProcess` wie
der bisherige Prozess-Helfer, damit die Asserts unveraendert bleiben.

Was gleich bleibt wie im eigenen Prozess:
  - Das Skript wird je Aufruf FRISCH aus seiner Datei geladen (eigenes
    Modul-Objekt): Modul-Konstanten, Import-Seiteneffekte und Monkeypatches eines
    frueheren Aufrufs tragen nicht in den naechsten. Bereits importierte
    Nachbar-Module (z. B. `welle_merge`) teilt es mit dem Test-Prozess.
  - Arbeitsordner, Umgebung (`env` ersetzt `os.environ` ganz, wie `env=` bei
    `subprocess.run`; ohne `env` die geerbte), `sys.argv`, `sys.path` und
    `sys.stdin` (leer, wie `stdin=DEVNULL`) gelten nur fuer den Aufruf und werden
    danach zurueckgebaut (H4) — `os.environ` auch dann, wenn das Skript selbst
    Werte setzt oder entfernt.
  - Ausgabe wird auf Datei-Deskriptor-Ebene mitgeschnitten: auch was ein Kind
    des Skripts auf das geerbte stdout/stderr schreibt (z. B. ein Pflicht-
    `pytest`), landet in `stdout`/`stderr` wie bei `capture_output=True`.
  - Exit-Code wie beim Interpreter: `SystemExit(None)` -> 0, `SystemExit(int)`
    -> int, `SystemExit(text)` -> Text auf stderr und 1, unbehandelte Ausnahme
    -> Traceback auf stderr und 1.
  - Der Zustand der Zaehlstelle `lastsicht` (Set-Kontext, Zaehler, Export-Stand,
    atexit-Export) ist nach dem Aufruf wie vorher (`LASTSICHT_ZUSTAND`).
  - H6: jedes Kind, das das Skript ueber `subprocess.run` oder `lastsicht.run`
    startet, bekommt ohne eigene Angabe `stdin=DEVNULL` und eine Zeitgrenze.

Was NICHT gleich ist: ein echter Prozess-Absturz (z. B. `os._exit`) und die
Interpreter-Huelle `if __name__ == "__main__"`; dafuer behaelt jedes Skript einen
Huellen-Test mit echtem Prozess (V1).
"""
import atexit
import contextlib
import copy
import hashlib
import importlib.util
import io
import itertools
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import traceback
from threading import RLock  # #5423: nur die globale Python-Fake-Umgebung serialisieren.
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"

#: Zeitgrenze je Kindprozess des Skripts im Test (H6). Wert 300 s · Quelle: der
#: bisherige Prozess-Helfer `tool()` (tests/test_schlank_w3_landen.py) umschloss
#: den ganzen Skript-Lauf mit timeout=300; ein einzelnes Kind braucht hoechstens
#: so lange wie der ganze Lauf · Folge: haengt ein Kind, endet der Test nach
#: 300 s rot mit `TimeoutExpired`, statt offen zu bleiben.
KIND_ZEITGRENZE_S = 300

_laufnummer = itertools.count()
_fake_schloss = RLock()  # #5423: sys.argv/stdout/chdir sind pro Prozess, nicht pro Thread.


def _normpfad(pfad):
    return os.path.normcase(os.path.abspath(str(pfad)))


def _fake_ausfuehren(code, argv, kw):
    """Ein Python-Fake einer Fremd-CLI (z. B. `gh`) im Test-Prozess: Ausgabe, Exit und
    Arbeitsordner wie bei `subprocess.run(..., capture_output=True)`."""
    aus, fehl = io.StringIO(), io.StringIO()
    with _umgebung_gesichert(), pytest.MonkeyPatch.context() as mp:
        if kw.get("cwd") is not None:
            mp.chdir(kw["cwd"])
        if kw.get("env") is not None:
            _umgebung_setzen(mp, kw["env"])
        mp.setattr(sys, "argv", [str(a) for a in argv[1:]])
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehl):
            try:
                exec(code, {"__name__": "__main__", "__file__": str(argv[1])})
                rc = 0
            except SystemExit as exc:
                rc = _exit_code(exc.code)
            except Exception:   # noqa: BLE001 -- wie der Interpreter: Traceback, Exit 1
                traceback.print_exc()
                rc = 1
    out, err = aus.getvalue(), fehl.getvalue()
    if not any(kw.get(k) for k in ("text", "encoding", "errors", "universal_newlines")):
        out, err = out.encode("utf-8"), err.encode("utf-8")
    return subprocess.CompletedProcess(list(argv), rc, out, err)


def _kinder_begrenzen(mp, zeitgrenze, fakes):
    echt_run = subprocess.run
    fakes = {_normpfad(pfad): (quelle, compile(quelle, str(pfad), "exec"))
             for pfad, quelle in fakes.items()}

    def fake_code(pfad):
        """Code des Fakes, aber nur solange die Datei auf Platte noch genau die angemeldete
        Quelle ist: legt ein Test dort eine eigene Attrappe hin (z. B. W6), laeuft sie als Kind."""
        quelle, code = fakes[_normpfad(pfad)]
        try:
            return code if Path(pfad).read_text(encoding="utf-8") == quelle else None
        except OSError:
            return None

    def run_begrenzt(*a, **kw):
        befehl = a[0] if a else kw.get("args")
        if (fakes and isinstance(befehl, (list, tuple)) and len(befehl) >= 2
                and befehl[0] == sys.executable and _normpfad(befehl[1]) in fakes
                and kw.get("capture_output") and kw.get("input") is None
                and fake_code(befehl[1]) is not None):
            with _fake_schloss:  # #5423: parallele REST-Lesung darf Fake-Zustand nicht zerreissen.
                return _fake_ausfuehren(fake_code(befehl[1]), befehl, kw)
        kw.setdefault("timeout", zeitgrenze)
        if kw.get("input") is None:
            kw.setdefault("stdin", subprocess.DEVNULL)
        return echt_run(*a, **kw)

    mp.setattr(subprocess, "run", run_begrenzt)
    lastsicht = _lastsicht()
    echt_ls = lastsicht.run

    def ls_begrenzt(popen, args, **kw):
        kw.setdefault("timeout", zeitgrenze)
        if kw.get("input") is None:
            kw.setdefault("stdin", subprocess.DEVNULL)
        return echt_ls(popen, args, **kw)

    mp.setattr(lastsicht, "run", ls_begrenzt)


@contextlib.contextmanager
def _umgebung_gesichert():
    """`os.environ` nach dem Aufruf genau wie vorher, auch wenn das Skript selbst Werte
    setzt oder entfernt (z. B. ein Skript, das beim Import GIT_*-Werte wischt)."""
    vorher = dict(os.environ)
    try:
        yield
    finally:
        for name in list(os.environ):
            if name not in vorher:
                del os.environ[name]
        for name, wert in vorher.items():
            if os.environ.get(name) != wert:
                os.environ[name] = wert


def _umgebung_setzen(mp, env):
    """`os.environ` fuer die Dauer von `mp` genau auf `env` (wie `env=` bei subprocess)."""
    for name in list(os.environ):
        if name not in env:
            mp.delenv(name)
    for name, wert in env.items():
        mp.setenv(name, wert)


#: Veraenderliche Modul-Globals von scripts/lastsicht.py (Zaehlstelle der Prozessstarts,
#: lastsicht.py:111-120): ein eigener Prozess beginnt mit leerem Stand und endet mit
#: seinem atexit-Export; im Test-Prozess wird beides je Aufruf gesichert und
#: zurueckgebaut (H4). `_tiefe` (threading.local) steht nach jedem Aufruf wieder auf 0
#: (lastsicht.py:233-245) und ist darum nicht gelistet; `_lock`/`_export_lock`/`_uhr`
#: sind unveraenderlich.
LASTSICHT_ZUSTAND = ("_kontext", "_stand", "_exportiert", "_letzter_flush",
                     "_atexit_registriert", "_log_gemeldet")


def _lastsicht():
    """Das (geteilte) Modul scripts/lastsicht.py, ohne bleibende sys.path-Aenderung."""
    modul = sys.modules.get("lastsicht")
    if modul is None:
        with pytest.MonkeyPatch.context() as mp:
            mp.syspath_prepend(str(SKRIPTE))
            import lastsicht as modul
    return modul


def lastsicht_zustand():
    """Tiefe Kopie des veraenderlichen lastsicht-Zustands (zum Sichern und Vergleichen)."""
    lastsicht = _lastsicht()
    with lastsicht._lock:
        return {name: copy.deepcopy(getattr(lastsicht, name)) for name in LASTSICHT_ZUSTAND}


@contextlib.contextmanager
def _lastsicht_gesichert():
    """Kontext (`setze_kontext`), Zaehler, Export-Stand, Log-Merker und atexit-Anmeldung
    von lastsicht nach dem Aufruf genau wie vorher. Die Objekte bleiben dieselben
    (Inhalt wird zurueckgesetzt), weil Module sie per Name halten."""
    lastsicht = _lastsicht()
    vorher = lastsicht_zustand()
    try:
        yield
    finally:
        if lastsicht._atexit_registriert and not vorher["_atexit_registriert"]:
            atexit.unregister(lastsicht.flush)
        with lastsicht._lock:
            for name in ("_kontext", "_stand", "_exportiert"):
                ziel = getattr(lastsicht, name)
                ziel.clear()
                ziel.update(vorher[name])
            lastsicht._log_gemeldet.clear()
            lastsicht._log_gemeldet.update(vorher["_log_gemeldet"])
            lastsicht._letzter_flush = vorher["_letzter_flush"]
            lastsicht._atexit_registriert = vorher["_atexit_registriert"]


def _text(datei):
    datei.seek(0)
    roh = datei.read().decode("utf-8", errors="replace")
    return roh.replace("\r\n", "\n").replace("\r", "\n")   # wie text=True (universal newlines)


@contextlib.contextmanager
def _mitschnitt(ergebnis):
    """stdout/stderr des Prozesses (fd 1/2) in Wegwerf-Dateien umlenken."""
    for strom in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            strom.flush()
    dateien = (tempfile.TemporaryFile(), tempfile.TemporaryFile())
    gesichert = (os.dup(1), os.dup(2))
    alt = (sys.stdout, sys.stderr)
    try:
        os.dup2(dateien[0].fileno(), 1)
        os.dup2(dateien[1].fileno(), 2)
        sys.stdout, sys.stderr = (
            io.TextIOWrapper(open(fd, "wb", buffering=0, closefd=False), encoding="utf-8",
                             errors="backslashreplace", write_through=True, line_buffering=True)
            for fd in (1, 2))
        yield
    finally:
        for strom in (sys.stdout, sys.stderr):
            with contextlib.suppress(Exception):
                strom.flush()
        sys.stdout, sys.stderr = alt
        os.dup2(gesichert[0], 1)
        os.dup2(gesichert[1], 2)
        for fd in gesichert:
            os.close(fd)
        ergebnis["stdout"], ergebnis["stderr"] = _text(dateien[0]), _text(dateien[1])
        for datei in dateien:
            datei.close()


def _exit_code(code):
    """Wie der Interpreter einen `sys.exit`-Wert zum Prozess-Exit macht."""
    if code is None:
        return 0
    if isinstance(code, int):
        return code & (0xFFFFFFFF if os.name == "nt" else 0xFF)
    print(code, file=sys.stderr)
    return 1


def modul_laden(pfad, mp, name=None):
    """Laedt `pfad` frisch als eigenes Modul (je Aufruf neu) und traegt es fuer die
    Dauer von `mp` in sys.modules ein: unter `name` (dann findet auch ein spaeteres
    `import <name>` anderer Module genau dieses Modul samt Naehten, wie bei einem
    Vorspann, der das Skript unter seinem Namen importiert) oder unter einem
    Einmal-Namen (wie `__main__` eines eigenen Prozesses: fremde Importe bekommen
    ihr eigenes Modul)."""
    pfad = Path(pfad)
    name = name or "%s__im_prozess_%d" % (pfad.stem, next(_laufnummer))
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    mp.setitem(sys.modules, name, modul)
    spec.loader.exec_module(modul)
    return modul


def im_prozess(pfad, argv, *, cwd, env=None, vorbereiten=None, fakes=None, modulname=None,
               zeitgrenze=KIND_ZEITGRENZE_S):
    """`python <pfad> <argv...>` im Test-Prozess; Rueckgabe wie `subprocess.run(...,
    capture_output=True, text=True)`. `vorbereiten(modul, mp)` setzt Test-Naehte am
    frisch geladenen Modul (Gegenstueck zu einem Vorspann-Skript), bevor `main` laeuft.
    `fakes` ({Pfad: Quelltext}): Python-Fakes einer Fremd-CLI (Systemgrenze, V4), die das
    Skript als `[sys.executable, <Pfad>, ...]` mit `capture_output=True` startet, laufen
    im Test-Prozess statt als Kind (je Start sonst ~0,15 s Python-Start). `modulname`:
    siehe `modul_laden`."""
    argv = [str(a) for a in argv]
    ergebnis = {}
    with _umgebung_gesichert(), pytest.MonkeyPatch.context() as mp:
        mp.chdir(cwd)
        if env is not None:
            _umgebung_setzen(mp, env)
        mp.setattr(sys, "path", [str(Path(pfad).resolve().parent), *sys.path])
        mp.setattr(sys, "argv", [str(pfad), *argv])
        mp.setattr(sys, "stdin", io.StringIO(""))
        if str(SKRIPTE) not in sys.path:
            sys.path.append(str(SKRIPTE))
        _kinder_begrenzen(mp, zeitgrenze, fakes or {})
        with _lastsicht_gesichert(), _mitschnitt(ergebnis):
            try:
                modul = modul_laden(pfad, mp, modulname)
                if vorbereiten is not None:
                    vorbereiten(modul, mp)
                rc = _exit_code(modul.main(argv))
            except SystemExit as exc:
                rc = _exit_code(exc.code)
            except Exception:   # noqa: BLE001 -- wie der Interpreter: Traceback, Exit 1
                traceback.print_exc()
                rc = 1
    return subprocess.CompletedProcess([sys.executable, str(pfad), *argv], rc,
                                       ergebnis["stdout"], ergebnis["stderr"])


# --- Git-Welt-Vorlage (V2): einmal je Test-Prozess bauen, je Test kopieren -----
# Muster: tests/test_schlank_w2_landung.py (`vorlage_bauen`, Ordner-Kopie samt
# `.git`, Textersatz in `.git/config`). Hier allgemein fuer Welten, deren
# `.git/config` absolute Pfade unter der eigenen Wurzel traegt (origin-url,
# core.hooksPath): sie werden beim Kopieren auf die neue Wurzel umgebogen. Die
# Vorlage wird nach dem Bau nur noch gelesen.

def _config_wert(pfad):
    # Git schreibt Pfade in .git/config mit verdoppeltem Backslash.
    return str(pfad).replace("\\", "\\\\")


def _umhaengen(wert, alt, neu):
    """Pfade unter `alt` im Rueckgabewert des Baus auf `neu` umhaengen (dict/list/Path)."""
    if isinstance(wert, dict):
        return {k: _umhaengen(v, alt, neu) for k, v in wert.items()}
    if isinstance(wert, (list, tuple)):
        return type(wert)(_umhaengen(v, alt, neu) for v in wert)
    if isinstance(wert, Path):
        return Path(neu) / wert.relative_to(alt)   # ValueError, wenn ausserhalb: laut
    return wert


def _geteilter_ordner(fabrik):
    """E3: Ordner, den alle xdist-Worker EINER Sitzung teilen (`pytest-N`, Elternordner der
    `popen-gwX`-Basis); ohne xdist `None` (dann baut jeder Prozess seine eigene Vorlage, wie bisher).
    Ohne xdist wird bewusst nichts geteilt: der Elternordner waere dann `pytest-of-<user>` und
    ueberlebt Sitzungen - eine Vorlage von gestern wuerde heute still weiterverwendet."""
    basis = fabrik.getbasetemp()
    return basis.parent if basis.name.startswith("popen-gw") else None


#: Form der Fertig-Marke (E3): `{"marke": MARKE_KENNUNG, "name": <name>, "wert": <Bau-Wert>}` mit pickle.
MARKE_KENNUNG = "im_prozess-fertig-1"


def _marke_schreiben(marke, name, wert):
    """Atomar: erst in eine Temp-Datei im selben Ordner, dann `os.replace` - bricht der Worker
    mitten im Schreiben ab, bleibt hoechstens die Temp-Datei, nie eine halbe Marke."""
    import pickle
    temp = marke.with_name("%s.%d.tmp" % (marke.name, os.getpid()))
    temp.write_bytes(pickle.dumps({"marke": MARKE_KENNUNG, "name": name, "wert": wert}))
    os.replace(temp, marke)


def _marke_lesen(marke, name):
    """(True, wert) bei vollstaendiger, passender Marke; sonst (False, None) - dann baut der
    Aufrufer neu. Nur Lese-/Entpickel-Fehler einer kaputten Marke zaehlen so; alles andere laut."""
    import pickle
    try:
        inhalt = pickle.loads(marke.read_bytes())
    except (EOFError, pickle.UnpicklingError, AttributeError, ImportError, IndexError,
            ValueError, TypeError, KeyError):
        return False, None
    if (not isinstance(inhalt, dict) or inhalt.get("marke") != MARKE_KENNUNG
            or inhalt.get("name") != name or "wert" not in inhalt):
        return False, None
    return True, inhalt["wert"]


def baum_entfernen(pfad):
    """`shutil.rmtree`, das auf Windows auch schreibgeschuetzte Dateien (git-Objekte) entfernt;
    laut statt still: bleibt etwas stehen, wirft es. Fehlender Pfad ist kein Fehler."""
    def schreibbar_machen(funktion, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        funktion(p)
    if os.path.lexists(pfad):
        shutil.rmtree(pfad, onexc=schreibbar_machen)


def _geteilt_bauen(geteilt, name, bauen):
    """Baut `name` unter `geteilt` hoechstens einmal je Sitzung (Dateisperre `filelock`, vom
    Betriebssystem beim Prozessende freigegeben - ein abgestuerzter Worker haelt sie nicht fest).
    `bauen(wurzel)` liefert einen mit pickle speicherbaren Wert; fertig ist die Vorlage erst mit
    der Marke `<name>.fertig` (atomar geschrieben, beim Lesen geprueft: eine fehlende, halbe oder
    fremde Marke fuehrt zum Neubau, nie zum Laden). Rueckgabe (wurzel, wert)."""
    import filelock
    wurzel, marke = geteilt / name, geteilt / (name + ".fertig")
    with filelock.FileLock(str(geteilt / (name + ".lock"))):
        fertig, wert = _marke_lesen(marke, name) if marke.exists() else (False, None)
        if not fertig:
            marke.unlink(missing_ok=True)      # kaputte Marke weg, bevor die Wurzel neu entsteht
            baum_entfernen(wurzel)
            wurzel.mkdir()
            wert = bauen(wurzel)
            _marke_schreiben(marke, name, wert)
        return wurzel, wert


class Vorlage:
    """`bauen(wurzel)` baut die Welt einmal je Test-Prozess; `kopie(...)` legt sie je Test
    an und gibt den Rueckgabewert des Baus mit auf die Kopie umgehaengten Pfaden zurueck."""

    def __init__(self, name, bauen, configs, umbiegungen):
        self.name, self._bauen = name, bauen
        self.configs = configs            # relative Pfade der .git/config-Dateien
        self.umbiegungen = umbiegungen    # erwartete Zahl Pfad-Zeilen je config (laut statt still)
        self._wurzel = self._wert = None

    def wurzel(self, tmp_path_factory):
        # Annahme: genau ein `tmp_path_factory` je Test-Prozess (pytest-Sitzung; unter
        # xdist je Worker). Die erste Vorlage bleibt fuer die ganze Sitzung gueltig.
        if self._wurzel is None:
            geteilt = _geteilter_ordner(tmp_path_factory)
            if geteilt is not None:        # E3: unter xdist einmal je Sitzung statt je Worker
                self._wurzel, self._wert = _geteilt_bauen(geteilt, "vorlage_" + self.name, self._bauen)
            else:
                wurzel = tmp_path_factory.mktemp("vorlage_" + self.name)
                self._wert = self._bauen(wurzel)
                self._wurzel = wurzel
        return self._wurzel

    def kopie(self, tmp_path_factory, ziel):
        quelle = self.wurzel(tmp_path_factory)
        shutil.copytree(quelle, ziel, dirs_exist_ok=True)
        alt, neu = _config_wert(quelle).encode("utf-8"), _config_wert(ziel).encode("utf-8")
        for rel in self.configs:
            config = Path(ziel) / rel
            text = config.read_bytes()
            anzahl = text.count(alt)
            if anzahl != self.umbiegungen:
                raise AssertionError("Vorlage %s: %d Pfad-Zeilen mit %s in %s (erwartet %d) - "
                                     "Kopie waere nicht getrennt"
                                     % (self.name, anzahl, quelle, config, self.umbiegungen))
            config.write_bytes(text.replace(alt, neu))
        return _umhaengen(self._wert, quelle, ziel)


# --- Arbeitsschritt auf der Vorlage-Welt (SYS-PCLAST-01 W5 E2) -------------------
# Aufsatz auf `Vorlage`: ein Schritt, der in JEDEM Test gleich anfaengt (z. B.
# `ticket_sitzung start 42`, rund 30 git-Starts), laeuft einmal je Test-Prozess in einer
# eigenen Welt; die Dateien, die er neu anlegt oder aendert, werden je Test auf die frische
# Welt gelegt (Pfade der Schritt-Welt auf die Test-Welt umgebogen). Geloeschtes Bestehendes
# bricht den Bau laut ab (ein Delta kennt kein Loeschen). Beweislast: die Kopie ist nie
# geteilt, und ein uebrig gebliebener Pfad der Schritt-Welt in einer gelegten Datei
# bricht laut ab.

def _datei_stand(wurzel):
    stand = {}
    for ordner, _, dateien in os.walk(wurzel):
        for name in dateien:
            pfad = Path(ordner) / name
            info = pfad.stat()
            stand[pfad.relative_to(wurzel).as_posix()] = (info.st_size, info.st_mtime_ns)
    return stand


def _pfad_formen(pfad):
    """Schreibweisen eines Ordnerpfads in Git-/JSON-Dateien: doppelter Backslash (config, JSON),
    einfacher Backslash, Schraegstrich (gitdir-Dateien)."""
    roh = str(pfad)
    return [roh.replace("\\", "\\\\"), roh, roh.replace("\\", "/")]


def _index_inhalt(daten):
    """Bedeutung einer Git-`index`-Datei (Version 2/3): Pfad, Modus, Objekt-Hash, Stufe je Eintrag.
    Die Stat-Felder (Zeiten, inode, uid/gid, Groesse) gehoeren zum Cache von Git und sind in zwei
    gleich gebauten Welten nie gleich; ohne sie ist der Vergleich der echte Staging-Stand. Anderes
    Format (z. B. Version 4) -> None, der Aufrufer nimmt dann die Rohbytes (strenger, nie lockerer)."""
    if daten[:4] != b"DIRC" or len(daten) < 12:
        return None
    version, anzahl = struct.unpack(">II", daten[4:12])
    if version not in (2, 3):
        return None
    pos, eintraege = 12, []
    for _ in range(anzahl):
        modus, = struct.unpack(">I", daten[pos + 24:pos + 28])
        sha = daten[pos + 40:pos + 60]
        flags, = struct.unpack(">H", daten[pos + 60:pos + 62])
        kopf = 62 + (2 if version == 3 and flags & 0x4000 else 0)
        ende = daten.index(b"\0", pos + kopf)
        eintraege.append((daten[pos + kopf:ende], modus, sha, (flags >> 12) & 0x3))
        pos += (ende - pos + 8) // 8 * 8      # NUL-aufgefuellt auf ein Vielfaches von 8
    return repr(eintraege).encode("utf-8")


def _git_inhalt(wurzel, git_ordner):
    """{relativer Pfad: sha256} aller Dateien unter den Git-Ordnern von `wurzel` (nur diese Ordner
    werden gelesen, kein Prozessstart). Pfade der Welt-Wurzel in Textdateien werden vor dem Hash
    durch Platzhalter ersetzt, damit zwei gleich gebaute Welten an verschiedenen Orten gleich
    hashen (config, gitdir-Dateien); `objects/` ist binaer und bleibt unveraendert; der Git-`index`
    zaehlt nach Bedeutung (`_index_inhalt`), nicht nach Stat-Bytes."""
    formen = [(f.encode("utf-8"), b"<WURZEL%d>" % i) for i, f in enumerate(_pfad_formen(wurzel))]
    ergebnis = {}
    for ordner in git_ordner:
        for pfad, _, dateien in os.walk(Path(wurzel) / ordner):
            for name in dateien:
                datei = Path(pfad) / name
                rel = datei.relative_to(wurzel).as_posix()
                daten = datei.read_bytes()
                if rel.endswith("/index") and (stand := _index_inhalt(daten)) is not None:
                    daten = stand
                elif "/objects/" not in rel:
                    for alt, platz in formen:
                        daten = daten.replace(alt, platz)
                ergebnis[rel] = hashlib.sha256(daten).hexdigest()
    return ergebnis


class Schritt:
    """`welt_bauen(wurzel, fabrik)` baut die Welt wie die Test-Fixture (Rueckgabe `ctx`),
    `schritt(ctx)` faehrt den gemeinsamen Anfang. `anwenden(fabrik, ziel)` legt dessen
    Dateien-Delta auf `ziel` (eine nach demselben Aufbau frisch gebaute Welt)."""

    def __init__(self, name, welt_bauen, schritt, git_ordner):
        # git_ordner: relative Ordner der Git-Zustaende der Welt (z. B. "klon/.git", "origin.git").
        # Nur eine Welt, deren Dateien dort (Namen UND Inhalt, ohne Welt-Pfad) genau denen der
        # Schritt-Welt vor dem Schritt entsprechen, ist "unberuehrt" - sonst nimmt `anwenden` nichts vor.
        self.name, self._welt_bauen, self._schritt = name, welt_bauen, schritt
        self._git_ordner = tuple(o.rstrip("/") + "/" for o in git_ordner)
        self._wurzel = None
        self._git_vorher = {}
        self.delta = []

    def _fahren(self, wurzel, fabrik):
        """Baut die Schritt-Welt in `wurzel`, faehrt den Schritt, gibt (git_vorher, delta) zurueck."""
        ctx = self._welt_bauen(wurzel, fabrik)
        vorher = _datei_stand(wurzel)
        git_vorher = _git_inhalt(wurzel, self._git_ordner)
        self._schritt(ctx)
        nachher = _datei_stand(wurzel)
        geloescht = sorted(set(vorher) - set(nachher))
        if geloescht:
            raise AssertionError("Schritt %s loescht Bestehendes (%s) - ein Delta kann das nicht abbilden"
                                 % (self.name, ", ".join(geloescht[:5])))
        return git_vorher, sorted(rel for rel, wert in nachher.items() if vorher.get(rel) != wert)

    def _bauen(self, fabrik):
        geteilt = _geteilter_ordner(fabrik)
        if geteilt is not None:            # E3: unter xdist einmal je Sitzung statt je Worker
            self._wurzel, (git_vorher, self.delta) = _geteilt_bauen(
                geteilt, "schritt_" + self.name, lambda wz: self._fahren(wz, fabrik))
        else:
            wurzel = fabrik.mktemp("schritt_" + self.name)
            git_vorher, self.delta = self._fahren(wurzel, fabrik)
            self._wurzel = wurzel
        self._git_vorher = dict(git_vorher)

    def anwenden(self, fabrik, ziel):
        """True, wenn das Delta gelegt wurde; False, wenn die Welt nicht unberuehrt ist (ein Test hat
        vorher schon committet, gepusht, geholt ...) - dann muss der Aufrufer den Schritt wirklich fahren."""
        if self._wurzel is None:
            self._bauen(fabrik)
        ziel = Path(ziel)
        if _git_inhalt(ziel, self._git_ordner) != self._git_vorher:
            return False
        formen = list(zip(_pfad_formen(self._wurzel), _pfad_formen(ziel)))
        for rel in self.delta:
            quelle, bild = self._wurzel / rel, ziel / rel
            daten = quelle.read_bytes()
            if not rel.startswith(".git/objects/"):
                for alt, neu in formen:
                    daten = daten.replace(alt.encode("utf-8"), neu.encode("utf-8"))
                for alt, _ in formen:
                    if alt.lower().encode("utf-8") in daten.lower():
                        raise AssertionError("Schritt %s: Pfad der Schritt-Welt bleibt in %s - Kopie waere "
                                             "nicht getrennt" % (self.name, rel))
            bild.parent.mkdir(parents=True, exist_ok=True)
            if bild.exists():
                os.chmod(bild, 0o666)
            bild.write_bytes(daten)
        return True
