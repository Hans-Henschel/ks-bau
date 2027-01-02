"""Lazy Start-Probe an der Betriebssystemgrenze, ohne Zugriff beim Import."""

from functools import lru_cache
import ntpath
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts.start_hilfe import verborgen_kwargs


def liegt_im_benutzerprofil(pfad):
    """Reiner Pfadvergleich, ohne resolve/stat oder Zugriff auf das Konto."""
    text = ntpath.normpath(os.fspath(pfad)).replace("\\", "/").casefold()
    teile = text.split("/")
    if (len(teile) >= 3 and len(teile[0]) == 2 and teile[0][0].isalpha()
            and teile[0][1] == ":" and teile[1] == "users" and teile[2]):
        return True
    profil = os.environ.get("USERPROFILE")
    if profil:
        stamm = ntpath.normpath(profil).replace("\\", "/").casefold().rstrip("/")
        return text == stamm or text.startswith(stamm + "/")
    return False


@lru_cache(maxsize=None)
def werkzeug_startet(name_oder_pfad, args=("--version",)):
    """Liefert (startbar, Grund); Ergebnisse gelten je Prozess und Argumenttuple."""
    name = os.fspath(name_oder_pfad)
    try:
        if Path(name).is_absolute() or "/" in name or "\\" in name:
            pfad = name
        else:
            pfad = shutil.which(name)
            if pfad is None:
                return False, "nicht gefunden"
        with Path(pfad).open("rb"):
            pass
    except FileNotFoundError:
        return False, "nicht gefunden"
    except PermissionError:
        return False, "nicht lesbar"
    except OSError as exc:
        return False, f"nicht lesbar: {exc}"
    try:
        # 30 s: Plan #3127, Messung max. 0,44 s am 2026-11-30;
        # verhindert einen haengenden Probe-Start, Ueberschreitung wird laut zum Skip.
        lauf = subprocess.run([pfad, *args], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=30,
                              **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        return False, "Zeitgrenze 30 s"
    except OSError as exc:
        return False, f"nicht startbar: {exc}"
    if lauf.returncode != 0:
        return False, f"nicht startbar: Exit-Code {lauf.returncode}"
    return True, "startbar"


def erste_startbare(kandidaten, args=("--version",)):
    gruende = []
    for kandidat in kandidaten:
        ok, grund = werkzeug_startet(kandidat, args)
        if ok:
            return kandidat, grund
        gruende.append(f"{kandidat}: {grund}")
    return None, "; ".join(gruende)


def skip_ohne_werkzeug(name_oder_pfad, args=("--version",), *, grund=None):
    ok, probe_grund = werkzeug_startet(name_oder_pfad, args) if grund is None else (False, grund)
    if not ok:
        pytest.skip(f"bewusst: {name_oder_pfad} nicht startbar: {probe_grund}")
