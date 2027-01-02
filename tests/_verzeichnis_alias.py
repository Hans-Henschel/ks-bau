#!/usr/bin/env python3
"""Verzeichnis-Alias fuer Tests: Symlink auf POSIX, Junction auf Windows.

`os.symlink` braucht unter Windows ein Sonderrecht (WinError 1314) und fehlt auf
dem Runner. Eine Verzeichnis-Junction braucht keines und wird von
`os.path.realpath`/`Path.resolve` wie ein Symlink aufgeloest.
"""
import os
from pathlib import Path


def lege_verzeichnis_alias(alias, ziel):
    """Legt `alias` als Verweis auf das Verzeichnis `ziel` an.

    Wirft OSError, wenn kein Verweis moeglich ist (Aufrufer entscheidet ueber Skip).
    """
    alias, ziel = Path(alias), Path(ziel)
    if os.name != "nt":
        alias.symlink_to(ziel, target_is_directory=True)
        return
    import _winapi
    _winapi.CreateJunction(str(ziel), str(alias))
    if not alias.is_dir():
        raise OSError(f"Junction {alias} ist kein Verzeichnis")
