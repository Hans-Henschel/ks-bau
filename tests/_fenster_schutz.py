"""SYS-FENSTER-01 E3: reine Logik des Test-Schutzes gegen sichtbare Konsolenfenster.

Nur Standardbibliothek; kein Import von `conftest` oder Testdateien (Schwer-Pruefung, Archiv-Regel `testbau.md` (d)).
`conftest` importiert dieses Modul ganz oben (vor jedem Patch): `ORIG_POPEN_SIG` wird so beim Import erfasst,
also vor jeder Fixture und jedem Patch. Ein Patch mit `*a, **k` verfaelscht sonst die Signatur; der Fenster-Patch
normalisiert damit positionale und Schluesselwort-Argumente.
"""
import inspect
import os
import subprocess
import sys
from pathlib import Path

ORIG_POPEN_SIG = inspect.signature(subprocess.Popen.__init__)

# --- SYS-FENSTER-01 E3: Test-Schutz gegen sichtbare Konsolenfenster ---
# Jeder Programmstart (`subprocess.Popen`, `run` ruft es auf), den ein Test IM TEST-PROZESS unter Windows
# ausloest, bekommt `CREATE_NO_WINDOW` (ODER-Verknuepfung, nie wegnehmen). Ohne das oeffnet Windows (Standard-
# Terminal Windows Terminal) fuer jedes flaglose Konsolenprogramm ein Fenster, sobald der Aufrufer keine
# Konsole hat (16.11.: 177 Fenster). Wert 0x08000000 · Quelle Microsoft "Process Creation Flags" ·
# Konsequenz: mit DETACHED_PROCESS/CREATE_NEW_CONSOLE ignoriert Windows das Flag; dann bleibt der Satz
# unveraendert und der Fall wird gezaehlt (`FENSTER_ZAEHLUNG["unveraendert"]`).
# Schalter: `KS_FENSTER_SCHUTZ=aus` -> Fixture ersetzt nichts (nur der Mess-Treiber setzt das, Paar-Messung).
# Zaehlmodus: `KS_FENSTER_ZAEHLEN=1` -> zaehlt jeden Aufruf OHNE `creationflags` (Test, Programm), aendert nichts;
# Ausgabe am Sitzungsende als JSON in die Datei `KS_FENSTER_ZAEHLEN_DATEI`, sonst nach stderr.
# Grenze: wirkt nur im Test-Prozess; Python-Kinder erben die Umhuellung nicht (E8, Messung E1/E7).
# Tests, die `subprocess.Popen` selbst ersetzen (monkeypatch am Modul), sehen die Argumente unveraendert.
FENSTER_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
FENSTER_UNVERTRAEGLICH = (getattr(subprocess, "DETACHED_PROCESS", 0x8)
                           | getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10))
FENSTER_ZAEHLUNG = {"flaglos": [], "unveraendert": []}


def fenster_programm(gebunden):
    args = gebunden.arguments.get("args")
    if isinstance(args, (list, tuple)):
        args = args[0] if args else None
    if hasattr(args, "__fspath__"):
        args = os.fspath(args)
    return args if isinstance(args, str) else repr(args)


def fenster_init_bauen(original, nt, zaehlen):
    """Liefert den ersetzenden `Popen.__init__` um `original`. `nt`/`zaehlen` fest (Unit-Test ohne Prozess)."""
    def init(self, *args, **kwargs):
        gebunden = ORIG_POPEN_SIG.bind(self, *args, **kwargs)
        test = os.environ.get("PYTEST_CURRENT_TEST", "")
        flags = gebunden.arguments.get("creationflags", 0)
        if zaehlen:
            if not flags:
                FENSTER_ZAEHLUNG["flaglos"].append({"test": test, "programm": fenster_programm(gebunden)})
        elif nt:
            if flags & FENSTER_UNVERTRAEGLICH:
                FENSTER_ZAEHLUNG["unveraendert"].append({"test": test, "programm": fenster_programm(gebunden)})
            else:
                gebunden.arguments["creationflags"] = flags | FENSTER_NO_WINDOW
        return original(*gebunden.args, **gebunden.kwargs)
    return init


def fenster_ausgeben():
    import json
    text = json.dumps(FENSTER_ZAEHLUNG, indent=1)
    ziel = os.environ.get("KS_FENSTER_ZAEHLEN_DATEI")
    if ziel:
        Path(ziel).write_text(text, encoding="utf-8")
    else:
        sys.__stderr__.write(text + chr(10))


def fenster_schutz_einrichten(popen=None, nt=os.name == "nt"):
    """Generator der Fixture (getrennt, damit Tests Einrichten und Abbau ohne Prozess pruefen)."""
    if popen is None:
        popen = subprocess.Popen
    if os.environ.get("KS_FENSTER_SCHUTZ") == "aus":
        yield
        return
    zaehlen = os.environ.get("KS_FENSTER_ZAEHLEN") == "1"
    if not nt and not zaehlen:
        yield
        return
    original = popen.__init__
    popen.__init__ = fenster_init_bauen(original, nt, zaehlen)
    try:
        yield
    finally:
        popen.__init__ = original
        if zaehlen:
            fenster_ausgeben()
