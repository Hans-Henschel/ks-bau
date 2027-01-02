import subprocess
from . import nachbar


def git(*args):
    return subprocess.run(["git", *args])


def aufruf(cmd):
    subprocess.run(cmd)
    subprocess.Popen(["python", "scripts/klar.py"])
    nachbar.tun()
    wm._gh(["issue", "view"])  # noqa: F821
    git("status")


def aktiv(x):
    if x:
        return 1
    elif x is None:
        raise ValueError()
    else:
        for y in x:
            nachbar.tun()
    try:
        nachbar.tun()
    except ValueError:
        return 2
    return 3


def alias_scope():
    from . import nachbar as wm
    return wm
