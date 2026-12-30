#!/usr/bin/env python3
"""Schluessel-Namens-Kern (SYS-NEUTRAL-01 W-NEU-2, gekuerzt in W-SPERRABRISS-E1A).

Bis E1A war dies der Geheimnis-Lese-Erkennungskern fuer den Shell-Kanal (Lese-/Kopier-
Kommandos, Inhaltssucher, Ordner-Baum-Lauf, `evaluate`/`reads_secret`). Mit dem Hans-Entscheid
2026-10-24 "Suchen sind frei" ist diese Such-/Lese-Logik samt dem Claude-Hook
`secret_read_block` entfernt. Geblieben sind nur die geteilten Grundbausteine mit Aufrufern:

  * `_is_secret` / `_basename` / `_load_secret_patterns` (Schluessel-Dateinamen aus der SSOT
    scripts/hooks/deny_policy.json, Kategorie `secret-read`): scripts/ks_gate.py (Stufe 3),
    scripts/cli_adapter.py (Papier-Stoff-Riegel), pi_gate_adapter.py (read-Verbot).
  * `_ASSIGN`, `_UNIX_CMD_FLAG`, `_is_cmd_flag`, `WRAPPERS`, `SHELL_INTERPRETERS`, `OPERATORS`:
    checks/git_stash.py (Ein-Werkzeug-Prinzip, geteilte Shell-Tokenisierungs-Bausteine).
  * `_split` (operator-/quote-bewusste Tokenisierung): pi_gate_adapter.py (find-Aktion,
    Hauptordner-Schutz).

Der Modul-IMPORT KANN werfen (deny_policy.json fehlt/korrupt, W-NEU-PERM-PROJ) - das ist
gewollt (sichtbarer Bruch statt lautlos falscher Muster) und wird von den Verbrauchern
behandelt (ks_gate.py fail-closed bei nicht geloeschten Pfaden, pi_gate_adapter.py fail-closed). Gleiches gilt fuer
eine fehlende/leere Ressource `schluessel-orte` (RuntimeError beim Laden). Auch
`checks/git_stash.py` importiert dieses Modul: ein Ladefehler laesst `stash_block.py` in den
fail-open-Zweig fallen (sichtbare Warnung auf stderr, Stash-Riegel AUS bis behoben).
"""
import json
import ntpath
import os
import re
import shlex
from pathlib import Path

# Wrapper: ihre Optionen werden uebersprungen, das echte Kommando dahinter geprueft.
WRAPPERS = frozenset({
    "sudo", "doas", "env", "xargs", "nice", "ionice", "time", "nohup", "command",
    "stdbuf", "timeout", "setsid", "taskset", "chrt",
})
# Shell-Interpreter: ihr -c/-lc/-Command-Argument wird rekursiv geprueft.
SHELL_INTERPRETERS = frozenset({
    "bash", "sh", "zsh", "dash", "ash", "ksh", "fish",
    "pwsh", "powershell", "pwsh.exe", "powershell.exe", "cmd", "cmd.exe",
})
# Operatoren, die ein neues Kommando-Segment beginnen (Redirects < > separat behandelt).
OPERATORS = frozenset({";", ";;", "|", "||", "&&", "&", "|&", "(", ")", "{", "}", "\n"})

_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_UNIX_CMD_FLAG = re.compile(r"^-[a-z]*c$")  # -c, -lc, -ec, -xc ... (bash/sh kombinierte Flags)

_POLICY_PATH = Path(__file__).resolve().parent.parent / "deny_policy.json"


def _load_secret_patterns():
    """Secret-Basename-Regex-Alternativen aus der SSOT deny_policy.json (W-NEU-PERM-PROJ).

    Kein Hand-Spiegel mehr: diese Datei, .claude/settings.json und opencode.json
    werden alle aus derselben Quelle gespeist (siehe scripts/generate_deny_policy.py).
    Laedt beim Modul-Import; ein Fehler hier propagiert normal -- die Fehler-
    Behandlung (ks_gate: fail-closed bei nicht geloeschten Pfaden; pi-Adapter: fail-closed) liegt bei den
    Verbrauchern (sonst wuerde ein kaputtes deny_policy.json leise den ganzen Schutz
    abschalten, statt sichtbar zu brechen)."""
    data = json.loads(_POLICY_PATH.read_text(encoding="utf-8"))
    name_alts = []
    placeholder_alts = []
    for res in data["resources"]:
        if res.get("category") != "secret-read":
            continue
        name_alts.append(res["basename_regex"])
        if "placeholder_regex" in res:
            placeholder_alts.append(res["placeholder_regex"])
    secret_name = re.compile(r"^(?:" + "|".join(name_alts) + r")$", re.IGNORECASE)
    placeholder_env = re.compile(r"^(?:" + "|".join(placeholder_alts) + r")$", re.IGNORECASE)
    return secret_name, placeholder_env


_SECRET_NAME, _PLACEHOLDER_ENV = _load_secret_patterns()


def _expand_home(pfad):
    """Fuehrendes `~` (nur `~` allein oder vor Schraegstrich/Backslash; keine `~user`-Form) -> Benutzerordner des laufenden Kontos,
    mit `/`. Pi und OpenCode loesen `~` selbst auf, die Pruefung muss dasselbe Ziel sehen."""
    if pfad == "~" or pfad.startswith("~/") or pfad.startswith("~\\"):
        heim = os.path.expanduser("~")
        if heim and heim != "~":
            return heim.replace("\\", "/").rstrip("/") + pfad[1:].replace("\\", "/")
    return pfad


def _glob_regex(pattern):
    """Glob (`**` = beliebig tief, `*` = ein Segment) -> Regex; Windows-Pfade ohne Gross-/Kleinschreibung."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile(r"^" + "".join(out) + r"$", re.IGNORECASE)


def _load_secret_locations():
    """Pfad-Muster der Ressource-Kategorie `secret-location` (`schluessel-orte`, E2) aus der SSOT.
    Nimmt die OpenCode-Schreibweise `<LW>:/...` (Laufwerksbuchstabe, Schraegstriche).
    Leer/fehlend = Ausnahme beim Laden (kein stiller Rueckfall auf reine Dateinamen)."""
    data = json.loads(_POLICY_PATH.read_text(encoding="utf-8"))
    muster = [_glob_regex(pat) for res in data["resources"]
              if res.get("category") == "secret-location"
              for pat in (_expand_home(x) for x in res.get("opencode_read_deny", []))]
    if not muster:
        raise RuntimeError("deny_policy.json: Ressource-Kategorie 'secret-location' "
                           "(schluessel-orte) fehlt oder ist leer")
    return muster


_SECRET_LOCATIONS = _load_secret_locations()


def _norm_path(token, cwd=None):
    """Absoluter, bereinigter Pfad mit `/` nach Windows-Semantik (ntpath): Extended-Length-Praefix (Backslash-Form und `//?/`) weg,
    `//<lw>/x` und `/<lw>/x` -> `<lw>:/x`, relativ -> gegen `cwd` (Default: Prozess-cwd). `.`/`..`/Doppel- und
    Endschraegstrich werden bereinigt; `..` ueber die Laufwerkswurzel bleibt an der Wurzel."""
    def _roh(t):
        t = t.replace("\\", "/")
        t = re.sub(r"^/{1,2}[?.]/", "", t)
        m = re.match(r"^/{1,2}([A-Za-z])(?:/|$)", t)
        if m:
            t = m.group(1) + ":" + t[m.end(1):]
        return t

    t = _roh(_expand_home(token))
    if not ntpath.splitdrive(t)[0] or not ntpath.isabs(t):
        basis = _roh(cwd) if cwd else os.getcwd()
        t = ntpath.join(basis, t)
    return ntpath.normpath(t).replace("\\", "/")


def _basename(token):
    """Letztes Pfad-Segment; behandelt / und \\ als Trenner."""
    t = token.replace("\\", "/").rstrip("/")
    if not t:
        return ""
    return t.rsplit("/", 1)[-1]


def _is_secret(token, cwd=None):
    """Schluessel-Datei: Dateiname gegen die Namensliste (`.env`, `*.key`) ODER Pfad gegen die
    Schluessel-Orte (`schluessel-orte`, E2b)."""
    name = _basename(token)
    if not name:
        return False
    if any(r.match(_norm_path(token, cwd)) for r in _SECRET_LOCATIONS):
        return True
    if _PLACEHOLDER_ENV.match(name):
        return False
    return bool(_SECRET_NAME.match(name))


def _is_cmd_flag(tok, interp):
    """Flag eines Shell-Interpreters, dessen naechstes Argument ein inline-Kommando ist."""
    t = tok.lower()
    if interp in ("cmd", "cmd.exe"):
        return t in ("/c", "/k")
    if interp in ("pwsh", "powershell", "pwsh.exe", "powershell.exe"):
        return t in ("-c", "-command", "-com", "-comm", "-comma", "-comman", "-command")
    return _UNIX_CMD_FLAG.match(t) is not None


def _split(command):
    """Operator-/quote-bewusste Tokenisierung; Backslash bleibt (Windows-Pfade).
    punctuation_chars=True trennt ();<>|& als eigene Tokens - auch ohne Leerzeichen."""
    try:
        lex = shlex.shlex(command, posix=False, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return None  # unbalancierte Quotes -> Aufrufer faellt fail-open
    out = []
    for t in toks:
        t = t.strip()
        if len(t) >= 2 and t[0] in "\"'" and t[-1] == t[0]:
            t = t[1:-1]  # umschliessende Quotes weg (posix=False laesst sie stehen)
        if t:
            out.append(t)
    return out
