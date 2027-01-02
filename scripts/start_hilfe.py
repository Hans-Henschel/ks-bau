"""SYS-FENSTER-01 E2 - Start-Hilfe: jeder Programmstart bekommt unter Windows `CREATE_NO_WINDOW`.

Reine Wert-Funktionen, kein Ersatz fuer `subprocess.run`/`Popen`: Aufrufer behalten ihren eigenen
Aufruf (Attrappen in Tests und die AST-Erkennung der Pull-Request-Pruefung greifen unveraendert):

    subprocess.run(argv, **verborgen_kwargs())
    subprocess.Popen(argv, creationflags=flags_verborgen(subprocess.CREATE_NEW_PROCESS_GROUP))

Wert `CREATE_NO_WINDOW = 0x08000000` · Quelle: Microsoft "Process Creation Flags" (gelesen 2026-10-28),
Vorbild `scripts/build.py:412` (`getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)`) · Konsequenz: Windows
ignoriert das Flag still, wenn `DETACHED_PROCESS` oder `CREATE_NEW_CONSOLE` mitgesetzt ist; deshalb wirft
`flags_verborgen` dann IMMER einen `ValueError` (kein nicht-strenger Modus: ein Hilfe-Aufruf bleibt nie
ohne wirksames `CREATE_NO_WINDOW`). Kein Zustand, keine Umgebungsvariable.
"""
import os
import subprocess

# Umschaltbar im Test (Nicht-Windows-Zweig ohne zweites Betriebssystem).
_NT = os.name == "nt"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)

_UNVERTRAEGLICH = DETACHED_PROCESS | CREATE_NEW_CONSOLE


def flags_verborgen(bestehend=0):
    """`bestehend | CREATE_NO_WINDOW` unter Windows, sonst `0`.

    Wirft `ValueError`, wenn `DETACHED_PROCESS` oder `CREATE_NEW_CONSOLE` in `bestehend` steckt
    (Windows ignoriert `CREATE_NO_WINDOW` dann still) - auf jeder Plattform, damit der Fehler
    nicht erst unter Windows auffaellt.
    """
    if bestehend & _UNVERTRAEGLICH:
        raise ValueError(
            f"creationflags {bestehend:#x} enthaelt DETACHED_PROCESS/CREATE_NEW_CONSOLE: "
            "Windows ignoriert CREATE_NO_WINDOW dann; Start ohne Fenster ist so nicht moeglich")
    if not _NT:
        return 0
    return bestehend | CREATE_NO_WINDOW


def verborgen_kwargs(zusatz=0):
    """`{"creationflags": ...}` unter Windows, sonst `{}` (zum Entpacken in `subprocess`-Aufrufe)."""
    flags = flags_verborgen(zusatz)
    if not _NT:
        return {}
    return {"creationflags": flags}
