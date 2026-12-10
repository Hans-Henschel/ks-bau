# -*- coding: utf-8 -*-
"""Startzaehler (SYS-PCLAST-01 W5, P1): zaehlt jeden Programmstart eines Testlaufs.

Wirkt nur, wenn die Umgebungsvariable KS_STARTZAEHLER_DIR gesetzt ist, und nur, weil der
Ordner dieser Datei ueber PYTHONPATH vorn steht (Python importiert `sitecustomize`
beim Start). Python-Kinder erben beides und zaehlen mit.

Gezaehlt wird jedes `subprocess.Popen(...)` (damit auch run/call/check_output und
`os.popen`, das intern `subprocess.Popen` nutzt) und `os.system` (eigens verdrahtet);
je Start eine Zeile "<art>\\t<name>" in `<KS_STARTZAEHLER_DIR>/<pid>.log` (je Prozess eine Datei, O_APPEND, kein Sperren noetig).
Art: git | python | sonst. Name: Programmname ohne Ordner und ohne .exe/.cmd/.bat.

Grenze (bleibt so): git-interne Starts (Hooks, receive-pack, upload-pack, Credential-
Helfer) startet git selbst ueber CreateProcess, nicht ueber Python; sie werden nicht
gezaehlt. Ebenso Starts von Kindern, die kein Python sind und nicht ueber Python laufen.
"""
import os

_ZIEL = os.environ.get("KS_STARTZAEHLER_DIR")


_GIT_OPTION_MIT_WERT = ("-C", "-c", "--git-dir", "--work-tree", "--namespace")


def _git_unterbefehl(teile):
    i = 1
    while i < len(teile):
        t = teile[i]
        if t in _GIT_OPTION_MIT_WERT:
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            return t
    return "?"


def _python_ziel(teile):
    for i in range(1, len(teile)):
        t = teile[i]
        if t == "-m" and i + 1 < len(teile):
            return "-m " + teile[i + 1]
        if t == "-c":
            return "-c"
        if not t.startswith("-"):
            return os.path.basename(t.replace("\\", "/"))
    return "?"


def _art_und_name(befehl):
    """(art, detail): git -> "git <unterbefehl>", python -> "python <skript|-m modul|-c>", sonst -> Programmname."""
    if isinstance(befehl, (list, tuple)):
        teile = [os.fsdecode(t) for t in befehl]
    else:
        text = os.fsdecode(befehl).strip()
        if text.startswith('"'):
            teile = [text[1:].split('"', 1)[0]] + text.split('"', 2)[2].split()
        else:
            teile = text.split()
    erstes = teile[0] if teile else ""
    name = os.path.basename(erstes.replace("\\", "/")).lower()
    for endung in (".exe", ".cmd", ".bat"):
        if name.endswith(endung):
            name = name[:-len(endung)]
    if name == "git":
        return "git", "git " + _git_unterbefehl(teile)
    if name.startswith("python") or name in ("py", "pythonw"):
        return "python", "python " + _python_ziel(teile)
    return "sonst", name or "?"


def _schreiben(befehl):
    try:
        try:
            art, name = _art_und_name(befehl)
        except Exception:   # noqa: BLE001 -- der Start wird trotzdem gezaehlt, nur ohne Namen
            art, name = "sonst", "?unlesbar"
        zeile = ("%s\t%s\n" % (art, name)).encode("utf-8", "replace")
        fd = os.open(os.path.join(_ZIEL, "%d.log" % os.getpid()),
                     os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
        try:
            os.write(fd, zeile)
        finally:
            os.close(fd)
    except Exception:   # noqa: BLE001 -- der Zaehler darf nie einen Testlauf aendern
        pass


def _einhaengen():
    import subprocess
    echt_init = subprocess.Popen.__init__

    def init(self, args, *a, **kw):
        _schreiben(args)
        return echt_init(self, args, *a, **kw)

    subprocess.Popen.__init__ = init
    echt_system = os.system

    def system(befehl):
        _schreiben(befehl)
        return echt_system(befehl)

    os.system = system


if _ZIEL:
    _einhaengen()
