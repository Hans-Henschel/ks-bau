"""Read-only Git environments; worktree diff uses a disposable index.

GIT_OPTIONAL_LOCKS=0: GL26 probes 1/2, status must not refresh the index.
It does not protect diff; every worktree diff therefore needs mit_index_kopie.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

# Suchpfad-Eintrag noetig: fenster_pruefung erkennt nur Modul-Importe (kein try/except, kein Import in der Funktion).
_SKRIPTE_DIR = str(Path(__file__).resolve().parent)
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)


class IndexKopieFehler(RuntimeError):
    """The original index could not be copied; do not run an unprotected diff."""


def lese_umgebung(basis=None):
    """Copy the environment, retaining caller overrides and disabling optional locks."""
    env = dict(os.environ)
    if basis is not None:
        env.update(basis)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


@contextmanager
def mit_index_kopie(ordner):
    """Yield a Git environment pointing at a temporary copy, including in worktrees.

    No fallback: missing/unreadable index or unavailable temp storage is an error.
    Temp storage grows by the index size per call and is removed on block exit.
    """
    temp = None
    try:
        # Local plumbing, no network: no stopwatch (same contract as _wieder_git).
        proc = subprocess.run(["git", "rev-parse", "--git-path", "index"], cwd=ordner,
                              env=lese_umgebung(), capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
        if proc.returncode:
            raise IndexKopieFehler("Index-Pfad nicht bestimmbar: " + proc.stderr.strip())
        index = Path(proc.stdout.strip())
        if not index.is_absolute():
            index = Path(ordner) / index
        fd, temp = tempfile.mkstemp(prefix="ks_git_index_")
        os.close(fd)
        # Git erkennt racy Statdaten am Zeitstempel des echten Index.
        shutil.copy2(index, temp)
        env = lese_umgebung()
        env["GIT_INDEX_FILE"] = temp
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        if temp is not None:
            os.unlink(temp)
        raise IndexKopieFehler("Index-Kopie nicht anlegbar: %s" % exc) from exc
    except IndexKopieFehler:
        if temp is not None:
            os.unlink(temp)
        raise
    try:
        yield env
    finally:
        os.unlink(temp)
