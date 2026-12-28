"""Leitplanke fuer direkte Beende-Befehle nach Programmnamen, nur Text.

Bewusste Grenzen: verschachtelte Shells (bash -c, cmd /c, powershell -Command),
Variablen als Befehl, Einsetzungen, Skripte, kombinierte Filter und vorgeschaltete
Programme wie timeout/xargs werden nicht aufgeloest. Ebenso nicht: Klammern und
Steuerwoerter ((, {, then, do), sudo mit Optionen, Programmpfade in Quotes,
abgekuerzte oder mit : gebundene PowerShell-Schalter, Aliase kill/ps und
Get-Process mit weiteren Schaltern, Fortsetzung mit Backtick und Zeilenwechsel
nach der Pipe. Im Zweifel durchlassen. Zeilen nach << oder <<< werden auch in
Anfuehrungszeichen nicht geprueft; Pfadende Backslash + Anfuehrungszeichen in
PowerShell wird nicht als Quote-Ende erkannt.
"""
import re

GRUND = ("Beenden nach Programmnamen ist gesperrt, weil es alle gleichnamigen Programme "
         "des Rechners trifft, auch fremde Laeufe; eigenen Lauf nur ueber seine Nummer "
         "beenden (taskkill /PID <nr> /T /F, Stop-Process -Id <nr>, kill <nr>).")
_LEX = re.compile(r'''"(?:\\.|[^"\\])*"|'[^']*'|(?<![^\s;&|(])\#[^\n]*|\\.|\n|2>&1|&>|&&|\|\||[;|&]|.''',
                  re.DOTALL)
_ZUWEISUNG = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def _teile(command):
    """Ein Durchgang: Quotes/Kommentare maskieren und echte Trenner halten."""
    teile = []
    text = []
    for treffer in _LEX.finditer(command):
        token = treffer.group()
        if token.startswith(('"', "'")):
            text.append("__arg__")
        elif token.startswith("#"):
            continue
        elif token in {"\n", ";", "&&", "||", "|", "&"}:
            teile.append(("".join(text), token))
            text = []
        else:
            text.append(token)
    teile.append(("".join(text), ""))
    return teile


def _befehl(text):
    woerter = text.split()
    while woerter and (woerter[0].lower() == "sudo" or _ZUWEISUNG.match(woerter[0])):
        woerter.pop(0)
    if not woerter:
        return "", []
    name = re.split(r"[/\\]", woerter[0])[-1].lower()
    return name.removesuffix(".exe"), woerter[1:]


def beendet_nach_namen(command: str) -> str | None:
    """Grund bei gelisteter direkter Namens-Beendigung, sonst None; kein IO."""
    heredoc = command.find("<<")
    if heredoc != -1:
        zeilenende = command.find("\n", heredoc)
        if zeilenende != -1:
            command = command[:zeilenende]
    teile = _teile(command)
    for index, (text, trenner) in enumerate(teile):
        name, args = _befehl(text)
        if name in {"taskkill", "stop-process", "spps", "get-process", "gps"}:
            args = [arg.lower() for arg in args]
        if name == "taskkill":
            schalter = [re.sub(r"^(?://|/|-)", "", arg) for arg in args]
            if "?" not in schalter and any(
                    re.fullmatch(r"(?://|/|-)(?:im|fi)", arg) for arg in args):
                return GRUND
        elif name in {"stop-process", "spps"}:
            if any(arg in {"-name", "-processname"} for arg in args):
                return GRUND
        elif name in {"get-process", "gps"} and trenner == "|":
            # Nur die zwei direkten Namens-Formen; kombinierte Filter bleiben draussen.
            nach_name = (len(args) == 1 and not args[0].startswith("-")) or (
                len(args) == 2 and args[0] == "-name" and not args[1].startswith("-"))
            folge, _ = _befehl(teile[index + 1][0])
            if nach_name and folge in {"stop-process", "spps"}:
                return GRUND
        elif name in {"pkill", "killall"} and args:
            if any(arg in {"--help", "-V", "--version"} for arg in args):
                continue
            if name == "killall" and any(arg in {"-l", "--list"} for arg in args):
                continue
            if name == "pkill" and any(
                    arg in {"-P", "-g", "-F"}
                    or re.match(r"^-[Pg](?:[0-9$,]|__arg__)", arg)
                    or arg.split("=", 1)[0] in {"--parent", "--pgroup", "--pidfile"}
                    for arg in args):
                continue
            return GRUND
    return None
