"""Zustands-Waechter fuer die sieben W12-D1-Verwerf-Befehle.

Herkunft: https://github.com/nickdemari/craft
Commit: 3c256125df02d705c864f98a8e2c41f2089b7012, hooks/guard.py.
Abweichungen: nur D1-Verben; unbestimmbare Ordner laufen durch; keine
Zeitbudgets oder Laengen-Deckel; vorherige Schreibbefehle aendern das Urteil
nicht; X/Y-Verlust statt pauschal dirty; einzelne checkout-Datei bleibt frei;
PowerShell/cmd/Windows-Pfade; deutsche Meldung ohne Stash-Rat; keine CLI/Haken-Huelle.
Zeitbudget fuer die Git-Aufrufe nur auf Anforderung der Huelle stash_block.sh (GIT_GESAMT_ZEIT).
Runde 5: Ein Shell-Leser besitzt Einsetzungs-Grenzen, Quotes, shell-eigene
Fluchtzeichen und Heredoc-Ruempfe. Maskierte Einsetzungen bleiben bei Rekursion
Text; nur explizites eval/-c/ausfuehrbare Shell-Eingabe liest sie neu.
Shell-Eingabe ist nur ohne Skript-Datei oder mit -s Code; PS-Backticks nie.
Pfad-checkout ist standardmaessig Overlay, restore nur mit --overlay: aus der
Quelle fehlende Dateien bleiben dann stehen. Alle bestimmbaren Ziele vergleichen
Arbeitsstand und nur bei ersetztem Index die Vormerkung. Neue Submodul-Vormerkung
zaehlt auch ohne Rekursion; Submodul-Inhalt nur mit --recurse-submodules bzw.
worktree remove. Quellgleiche unversionierte Dateien werden mit Git-Filtern
(CRLF) in einem hash-object --stdin-paths verglichen, nicht je Datei ein Prozess.
Ohne Quelle gelten HEAD bzw. bei Pfaden die Vormerkung. Git waehlt Glob-/Magic-Pfade.
Woertlich bestehende Sonderzeichen-Ordner, PS -wd/-Command und numerische
Argumente vor getrennter Umleitung bleiben erhalten.
Quoting/~/, PS-Kurznamen/Kontrollbloecke/CRLF, Bash-Bloecke und echo|bash;
Pfadvergleich folgt core.ignorecase, diff erzwingt --no-relative.
Einsetzungen bleiben Argumente, innere Befehle werden getrennt geprueft.
Ordner, cd-Fehlerzweig und GIT-Merker gelten je Verschachtelung; unset hebt sie auf.
Heredocs gehoeren zur eigenen Pipeline. PS-Kontrollbloecke, cmd-& und implizites
powershell-Command; /tmp unter Windows folgt tempfile statt einem festen Pfad.
UTF-8-Oktalpfade und beide Rename-Spalten; belegter Verlust bleibt bei Teilfehlern.
Runde 7: Kind-Shells und Funktionsdefinitionen lassen cwd/env des Aufrufers
unberuehrt; woertliche Rueckkehr mit popd/Pop-Location/cd - wird verfolgt.
Fehlende reset/switch/checkout-Ziele: kein Halt ohne vorherigen Git-/unbekannten
Befehl; switch und checkout erraten auch einen eindeutigen Fern-Zweig. git commit wird nicht simuliert.
Bash-Globs werden nur unquotiert im aktuellen Ordner expandiert, sonst Git-Muster.
Leere clean-Ordner sind kein Verlust; Ausschluss-Muster bleiben unveraendert.
PS-Blockkommentare und Komma-Listen; Config-Umgebung sperrt die Pruefung nur
bei core.worktree/core.excludesfile. Ohne explizites Ziel gilt weiter HEAD.
Aufwand linear in Dateipfaden/Komponenten, kein Datei-Kreuzprodukt.
Runde 8: Fehlende restore-Quelle wie fehlendes reset-Ziel; woertliches $ bleibt
Pfadzeichen. cd gilt innerhalb eines Kontrollblocks, nach dessen Ende nicht mehr.
PowerShell-Funktionen mit optionaler Parameterliste bleiben Definitionen.
Nur lesende Git-Aufrufe, GIT_OPTIONAL_LOCKS=0. Shell-Text wird nie ausgefuehrt.
Grenzen: keine Variablen-Aufloesung, Aliase, Skripte oder rm; Tiefe wie craft (4).
cd in noch nicht vorhandene Ordner bleibt unbestimmbar (z.B. nach git clone).
Pfade aus Variablen/Einsetzungen, xargs/find-Eingaben und vollstaendige Shell-
Grammatik bleiben ausserhalb; frueheres git commit in derselben Zeile wird
nicht simuliert und aendert das Urteil nicht.

MIT License

Copyright (c) 2026 Nick Demari

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from __future__ import annotations

import contextlib
import glob
import hashlib
import os
import re
import shlex
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import TextIO

MAX_DEPTH = 4
# Gemeinsames Zeitbudget der Git-Aufrufe ab dem ersten Aufruf | Wert 40 s | Quelle: innere Grenze 50 s der
# Huelle stash_block.sh | Folge: danach gilt die Pruefung als ausgefallen und wird gemeldet.
GIT_GESAMT_ZEIT = 40
# Das Budget gilt fuer Aufrufe ueber die Huelle stash_block.sh; sie setzt diese Variable.
GIT_BUDGET_SCHALTER = "KS_VERWERFEN_GIT_BUDGET"
_git_ende: list[float] = []  # Ende des Budgets (monotonic); verwerfen_grund() beginnt jeweils neu.
SEPARATORS = frozenset({";", "&&", "||", "|", "&", "|&", ";;", "\n"})
OPENERS = frozenset({"(", "{", "`"})
CLOSERS = frozenset({")", "}"})
OPERATOR_CHARS = frozenset(";&|()")  # `{` and `}` group commands only as standalone words.
# Words that can stand where a command name goes without being one.
KEYWORDS = frozenset({"!", "if", "then", "elif", "else", "do", "while", "until", "fi", "done"})
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "mksh"})


@dataclass(frozen=True)
class Wrapper:
    """A command that runs the command after it (sudo, env, timeout...)."""

    takes_value: frozenset[str] = frozenset()  # Options whose value is the next word.
    changes_dir: frozenset[str] = frozenset()  # Options among those that set the working directory.
    positionals: int = 0  # Words consumed before the command, such as timeout's DURATION.
    feeds_args: bool = False  # Appends arguments read from elsewhere (xargs, parallel), so paths can't be known.


WRAPPERS: dict[str, Wrapper] = {
    "command": Wrapper(),
    "builtin": Wrapper(),
    "nohup": Wrapper(),
    "chronic": Wrapper(),
    "exec": Wrapper(frozenset({"-a"})),
    "time": Wrapper(frozenset({"-f", "-o"})),
    "sudo": Wrapper(
        frozenset({"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T", "-R", "--chdir"}),
        frozenset({"-D", "--chdir"}),
    ),
    "doas": Wrapper(frozenset({"-u", "-C"})),
    "nice": Wrapper(frozenset({"-n"})),
    "ionice": Wrapper(frozenset({"-c", "-n", "-p", "-P", "-u"})),
    "env": Wrapper(frozenset({"-u", "-C", "-S", "--unset", "--chdir", "--split-string"}), frozenset({"-C", "--chdir"})),
    "timeout": Wrapper(frozenset({"-s", "-k", "--signal", "--kill-after"}), positionals=1),
    "stdbuf": Wrapper(frozenset({"-i", "-o", "-e"})),
    "watch": Wrapper(frozenset({"-n", "-d", "--interval"})),
    "xargs": Wrapper(
        frozenset({"-I", "-n", "-L", "-P", "-s", "-d", "-E", "-a", "--max-args", "--max-procs", "--delimiter"}),
        feeds_args=True,
    ),
    "parallel": Wrapper(frozenset({"-j", "--jobs", "-S", "--sshlogin", "--joblog", "-a"}), feeds_args=True),
    "flock": Wrapper(frozenset({"-w", "--timeout", "-E", "--conflict-exit-code"}), positionals=1),
    "caffeinate": Wrapper(frozenset({"-t", "-w"})),
}

GIT_GLOBAL_VALUE_OPTIONS = frozenset({
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--super-prefix",
    "--list-cmds",
})  # fmt: skip
GLOB = re.compile(r"[*?\[]")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:(['\"])([A-Za-z_][\w.-]*)\2|(\\?)([A-Za-z_][\w.-]*))")
REPO_VARIABLE = re.compile(r"^GIT_(DIR|WORK_TREE|INDEX_FILE|COMMON_DIR|CEILING_DIRECTORIES|CONFIG|CONFIG_PARAMETERS)=")
CONFIG_VARIABLE = re.compile(r"^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)=")
TREE_CONFIG = frozenset({"core.worktree", "core.excludesfile"})
BRACE_EXPANSION = re.compile(r"\{[^{}]*(?:,|\.\.)[^{}]*\}")  # {a,b} and {1..3}, not stash@{0}.
# Stand-ins for a backtick and `$(` that quoting makes plain text, so they aren't taken for commands. They are put back
# when that text is itself run by a shell (`bash -c '...'`), which does run them.
TICK_MARK, PAREN_MARK, TILDE_MARK, DOLLAR_MARK = "", "", "", "\ue006"
QUOTED_GLOBS = str.maketrans("*?[", "\ue003\ue004\ue005")
PLAIN_GLOBS = str.maketrans("\ue003\ue004\ue005", "*?[")
@dataclass
class Segment:
    """One simple command, with what the parser learned around it."""

    argv: list[str]
    herestrings: list[str] = field(default_factory=list)
    piped_in: bool = False


# ---------------------------------------------------------------------------------------------------------------------
# Tokenizing


def prepare(command: str) -> str:
    """Normalize Bash with the same reader that finds substitution boundaries."""
    return shell_region(command)[0]


def shell_region(command: str, i: int = 0, closing: str = "", shell: str = "bash") -> tuple[str, int]:
    """Read one shell region, returning normalized source and its end offset.

    Quotes/escapes, nested substitutions and heredoc bodies have exactly one
    owner. Heredoc punctuation is never shell syntax. Marked literals survive
    recursion; only an explicit shell reader/eval makes them live again.
    """
    out: list[str] = []
    pending: list[tuple[str, bool, str]] = []
    quote = None
    line_start = i
    n = len(command)
    escape = "`" if shell == "powershell" else "\\"
    while i < n:
        c = command[i]
        if quote is None and closing and c == closing:
            return "".join(out), i + 1
        if c == escape and quote != "'" and i + 1 < n:
            following = command[i + 1]
            if shell == "powershell":
                out.append(command[i:i + 2])
            elif following == "\n":
                pass
            elif following == "`":
                out.append(TICK_MARK)
            elif following in "*?[":
                out.append(following.translate(QUOTED_GLOBS))
            elif command.startswith("$(", i + 1):
                out.append(DOLLAR_MARK + PAREN_MARK)
                i += 1
            elif following == "$":
                out.append(DOLLAR_MARK)
            else:
                out.append(command[i:i + 2])
            i += 2
            continue
        if c == "'" and quote != '"':
            end = command.find("'", i + 1)
            end = n if end < 0 else end
            out.append("'" + as_text(command[i + 1:end]) + ("'" if end < n else ""))
            i = end + 1
            continue
        if c == '"':
            quote = None if quote == '"' else '"'
            out.append(c)
            i += 1
            continue
        if shell == "bash" and quote is None and command.startswith("$'", i):
            end = i + 2
            while end < n and command[end] != "'":
                end += 2 if command[end] == "\\" else 1
            decoded = command[i + 2:end].replace("\\n", "\n").replace("\\t", "\t").replace("\\'", "'")
            out.append(shlex.quote(as_text(decoded)))
            i = end + 1
            continue
        if command.startswith("$(", i) or (shell == "bash" and quote is None and c in "<>" and command.startswith("(", i + 1)):
            inner, i = shell_region(command, i + 2, ")", shell)
            out.append("$(" + inner + ")")
            continue
        if shell == "bash" and c == "`":
            inner, i = shell_region(command, i + 1, "`", shell)
            out.append("$(" + inner + ")")
            continue
        if quote is None:
            if c == "(":
                inner, i = shell_region(command, i + 1, ")", shell)
                out.append("(" + inner + ")")
                continue
            if c == "#" and word_start(command, i):
                while i < n and command[i] != "\n":
                    i += 1
                continue
            if shell == "bash" and command.startswith("<<", i) and not command.startswith("<<<", i):
                match = HEREDOC.match(command, i)
                if match is not None:
                    line_end = command.find("\n", i)
                    reader = pipeline_shell(command[line_start:n if line_end < 0 else line_end], i - line_start)
                    quoted = bool(match.group(2) or match.group(4))
                    kind = "shell" if reader else "data" if quoted else "expand"
                    pending.append((match.group(3) or match.group(5), match.group(1) == "-", kind))
                    # Body is consumed here, never hand an active << to a later
                    # recursion that would consume following real commands again.
                    out.append("< __heredoc__")
                    i = match.end()
                    continue
            if c == "\n" and pending:
                out.append("\n")
                i = _heredoc_bodies(command, i + 1, pending, out)
                pending.clear()
                line_start = i
                continue
            if shell == "bash" and c in "<>" and i and command[i - 1].isdigit():
                # Only a number glued to a redirect is an IO descriptor.
                number = re.search(r"(?:^|[\s;|&])([0-9]+)$", command[:i])
                if number is not None:
                    del out[-len(number[1]):]
        if c == "\n":
            line_start = i + 1
        out.append(TILDE_MARK if c == "~" and quote else c.translate(QUOTED_GLOBS) if quote else c)
        i += 1
    return "".join(out), n


def _heredoc_bodies(command: str, i: int, pending: list[tuple[str, bool, str]], out: list[str]) -> int:
    """Reads the heredoc bodies that start at `i` into `out`, and returns where the command goes on."""
    for delimiter, strips_tabs, kind in pending:
        body: list[str] = []
        while i < len(command):
            end = command.find("\n", i)
            end = len(command) if end < 0 else end
            line, i = command[i:end], end + 1
            if (line.lstrip("\t") if strips_tabs else line) == delimiter:
                break
            body.append(line)
        if kind == "shell":
            out.append("(\n" + prepare("\n".join(body)) + "\n)\n")
        elif kind == "expand":
            found = substitutions("\n".join(body))
            out.append("".join(f"$({inner}) ;" for inner in found) + "\n")
        else:
            out.append("\n")
    return i


def pipeline_shell(text: str, position: int) -> bool:
    """Find shell readers in this heredoc's pipeline, respecting quotes and lists."""
    # Character offsets of list separators, not pipes, delimit the owning pipeline.
    quote = None
    start, end, i = 0, len(text), 0
    while i < len(text):
        char = text[i]
        if char == "\\" and quote != "'":
            i += 2
            continue
        if char in "'\"":
            if quote is None:
                quote = char
            elif quote == char:
                quote = None
        elif quote is None and (char == ";" or text[i:i + 2] in ("&&", "||") or (char == "&" and text[i - 1:i] != ">")):
            width = 2 if text[i:i + 2] in ("&&", "||") else 1
            if i < position:
                start = i + width
            else:
                end = i
                break
            i += width
            continue
        i += 1
    lexer = shlex.shlex(text[start:end], posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        for kind, segment in parse(list(lexer)):
            if kind != "cmd" or segment is None:
                continue
            argv, _, _ = strip_prefix(segment.argv, None)
            if not argv or command_name(argv[0]) not in SHELLS or shell_command_string(argv) is not None:
                continue
            # A script filename consumes the shell input; -s explicitly reads stdin.
            if shell_reads_stdin(argv):
                return True
    except ValueError:
        return False  # Incomplete external shell text has no established heredoc reader.
    return False


def shell_reads_stdin(argv: list[str]) -> bool:
    """Bash stdin is code only without a script filename, or with explicit -s."""
    if shell_command_string(argv) is not None:
        return False
    i, stdin_script = 1, False
    while i < len(argv) and argv[i].startswith(("-", "+")) and argv[i] != "--":
        flag = argv[i]
        if flag.startswith("-") and not flag.startswith("--"):
            stdin_script = stdin_script or "s" in flag[1:]
        i += 2 if flag in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file") else 1
    if i < len(argv) and argv[i] == "--":
        i += 1
    return stdin_script or i == len(argv)


def word_start(text: str, i: int) -> bool:
    return i == 0 or text[i - 1] in " \t\n;&|(<>"


def as_text(text: str) -> str:
    """Marks the backticks and `$(` in quoted text, so they aren't taken for commands."""
    return text.replace("`", TICK_MARK).replace("$(", "$" + PAREN_MARK).replace("$", DOLLAR_MARK).replace("~", TILDE_MARK).translate(QUOTED_GLOBS)


def as_shell_text(text: str) -> str:
    """Text a shell is about to run: what quoting marked as text in it is live again."""
    return text.replace(DOLLAR_MARK, "$").replace(TICK_MARK, "`").replace("$" + PAREN_MARK, "$(").replace(PAREN_MARK, "(").replace(TILDE_MARK, "~").translate(PLAIN_GLOBS)


def tokenize(command: str, shell: str = "bash") -> list[str]:
    """Shell words and operators, close enough to bash for finding commands."""
    if shell in ("powershell", "cmd"):
        return powershell_tokens(command)
    text, expansions = protect_substitutions(prepare(command))
    text = text.replace("\n", " \n ").replace("`", " ` ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars="".join(sorted(OPERATOR_CHARS | {"<", ">"})))
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""  # bash starts a comment only at a word's start; the parser handles that.
    try:
        return [restore_substitutions(token, expansions) for token in lexer]
    except ValueError:
        # Unbalanced quotes: still find the operators, so `git reset --hard; echo 'oops` is checked.
        tokens: list[str] = []
        for part in re.split(r"(&&|\|\||;|\||&|\n|\(|\)|`)", text):
            if part in SEPARATORS or part in ("(", ")", "`"):
                tokens.append(part)
            else:
                tokens += part.split()
        return [restore_substitutions(token, expansions) for token in tokens]


def substitution_end(text: str, start: int, shell: str = "bash") -> int:
    """The region reader alone owns the matching closing parenthesis."""
    return shell_region(text, start + 1, ")", shell)[1]


def protect_substitutions(text: str) -> tuple[str, dict[str, str]]:
    """Hide live substitutions from shlex operators, not from later classification."""
    out: list[str] = []
    expansions: dict[str, str] = {}
    i = 0
    while i < len(text):
        if text.startswith("$(", i):
            end = substitution_end(text, i + 1)
            marker = f"\ue010{len(expansions)}\ue011"
            expansions[marker] = text[i:end]
            out.append(marker)
            i = end
        else:
            out.append(text[i])
            i += 1
    return "".join(out), expansions


def restore_substitutions(token: str, expansions: dict[str, str]) -> str:
    return re.sub("\ue010[0-9]+\ue011", lambda match: expansions[match[0]], token)


# ---------------------------------------------------------------------------------------------------------------------
# Parsing


def is_redirect(token: str) -> bool:
    return bool(token) and set(token) <= set("<>&|0123456789") and ("<" in token or ">" in token)


def is_operator(token: str) -> bool:
    if token in SEPARATORS or token in OPENERS or token in CLOSERS:
        return True
    # A run of operators the lexer grouped, such as `;(`.
    return bool(token) and set(token) <= OPERATOR_CHARS


def split_operators(tokens: Sequence[str]) -> list[str]:
    """Splits runs of operators the lexer grouped, such as `;(`, into one token each."""
    out: list[str] = []
    mixed: list[str] = []
    for token in tokens:
        if set(token) <= OPERATOR_CHARS | {"<", ">"} and any(c in token for c in "()"):
            mixed.extend(re.findall(r"[()]|[^()]+", token))
        else:
            mixed.append(token)
    for token in mixed:
        if len(token) > 1 and token not in SEPARATORS and set(token) <= OPERATOR_CHARS:
            j = 0
            while j < len(token):
                width = 2 if token[j : j + 2] in ("&&", "||", ";;", "|&") else 1
                out.append(token[j : j + width])
                j += width
        else:
            out.append(token)
    return out


def parse(tokens: Sequence[str]) -> Iterator[tuple[str, Segment | None]]:
    """Yields ("cmd", Segment) per simple command; ("open"/"close", None) at a subshell, which keeps its own directory,
    and ("open-group"/"close-group", None) at `{ ... }`, which doesn't; ("pipe", None) at `|`; ("and"/"or", None) at
    `&&` and `||`; ("bg", None) at `&`; and ("sep", None) where a list ends (`;`, a newline)."""
    tokens = split_operators(tokens)
    current = Segment([])
    backtick_open = False
    piped = False
    i = 0
    while i < len(tokens):
        # Definitions are data, not immediately executed groups. Calls remain
        # outside the literal-command contract, like aliases/scripts.
        start = i + 2 if tokens[i].lower() == "function" else i + 1
        if tokens[i].lower() == "function" and start < len(tokens) and tokens[start].startswith("$("):
            start += 1  # PowerShell's optional parameter word: function Go ($p) { ... }
        if tokens[start:start + 2] == ["(", ")"]:
            start += 2
        is_function = tokens[i].lower() == "function" or start == i + 3
        if not current.argv and is_function and tokens[start:start + 1] == ["{"]:
            i, braces = start + 1, 1
            while i < len(tokens) and braces:
                braces += (tokens[i] == "{") - (tokens[i] == "}")
                i += 1
            continue
        token = tokens[i]
        i += 1
        if is_operator(token):
            if current.argv:
                current.piped_in = piped
                yield "cmd", current
            current = Segment([])
            piped = token in ("|", "|&")
            if piped:
                yield "pipe", None
            elif token == "`":
                backtick_open = not backtick_open
                yield ("open" if backtick_open else "close"), None
            elif token == "{":
                yield "open-group", None
            elif token == "}":
                yield "close-group", None
            elif token.endswith(("(", "{")):
                yield "open", None
            elif token.startswith((")", "}")):
                yield "close", None
            elif token in ("&&", "||"):
                yield ("and" if token == "&&" else "or"), None
            elif token == "&":
                yield "bg", None
            else:
                yield "sep", None
            continue
        if is_redirect(token):
            target = tokens[i] if i < len(tokens) and not is_operator(tokens[i]) else None
            if token == "<<<" and target is not None:
                current.herestrings.append(target)
            if target is not None:
                i += 1  # The file, or the descriptor of `2>&1`: not an argument.
            continue
        current.argv.append(token)
    if current.argv:
        current.piped_in = piped
        yield "cmd", current


def substitutions(word: str, shell: str = "bash") -> list[str]:
    """Extract live regions; heredoc text uses the same escape-aware reader."""
    found: list[str] = []
    escape = "`" if shell == "powershell" else "\\"
    i = 0
    while i < len(word):
        if word[i] == escape:
            i += 2
        elif word.startswith("$(", i):
            inner, i = shell_region(word, i + 2, ")", shell)
            found.append(inner)
        elif shell == "bash" and word[i] == "`":
            inner, i = shell_region(word, i + 1, "`", shell)
            found.append(inner)
        else:
            i += 1
    return [inner for inner in found if inner.strip()]


def strip_prefix(argv: list[str], cwd: str | None) -> tuple[list[str], str | None, bool]:
    """Drops shell keywords, VAR=value assignments and wrappers, keeping what they run, where they run it, and whether
    a wrapper appends arguments the guard can't see (xargs)."""
    fed = False
    split = False  # env -S has split its string already.
    i = 0
    while i < len(argv):
        word = argv[i]
        wrapper = WRAPPERS.get(command_name(word))
        if word in KEYWORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            i += 1
        elif wrapper is not None:
            fed = fed or wrapper.feeds_args
            i += 1
            while i < len(argv) and argv[i].startswith("-") and argv[i] != "--":
                option = argv[i]
                i += 1
                head, _, inline = option.partition("=")
                if head in wrapper.changes_dir:
                    cwd = resolve_dir(cwd, inline or (argv[i] if i < len(argv) else None))
                if command_name(word) == "env" and option.startswith("-S") and len(option) > 2:
                    inline, head = option[2:], "-S"
                if head in ("-S", "--split-string") and command_name(word) == "env" and not split:
                    split = True
                    # env splits this string into the command and its first arguments.
                    if inline:
                        argv = [*argv[:i], *inline.split(), *argv[i:]]
                    elif i < len(argv):
                        argv = [*argv[:i], *argv[i].split(), *argv[i + 1 :]]
                    continue
                if option in wrapper.takes_value:
                    i += 1
            if i < len(argv) and argv[i] == "--":
                i += 1
            i += wrapper.positionals
        else:
            break
    return argv[i:], cwd, fed


def shell_command_string(argv: list[str]) -> str | None:
    """The string a shell runs with -c, including bundled flags (-lc, -ec) and `--`."""
    wants_c = False
    i = 1
    while i < len(argv):
        word = argv[i]
        if word == "--":
            i += 1
            break
        if word in ("-o", "+o", "-O", "+O"):
            i += 2
        elif word.startswith(("-", "+")) and not word.startswith("--"):
            wants_c = wants_c or "c" in word[1:]
            i += 2 if ("o" in word[1:] or "O" in word[1:]) else 1
        elif word.startswith("--"):
            i += 1
        else:
            break
    return argv[i] if wants_c and i < len(argv) else None



def powershell_tokens(command: str) -> list[str]:
    """PS: backslash is literal, backtick escapes, here-strings are data."""
    command = command.replace("`\r\n", "").replace("`\n", "")
    tokens: list[str] = []
    word: list[str] = []
    i = 0

    def flush() -> None:
        if word:
            tokens.append("".join(word))
            word.clear()

    while i < len(command):
        c = command[i]
        if c == "(" and "".join(word).lower() in ("if", "elseif", "while", "for", "foreach", "switch"):
            flush()
        if command.startswith("$(", i) or (c == "(" and word):
            start = i + 1 if c == "$" else i
            end = substitution_end(command, start, "powershell")
            word.append(command[i:end] if c == "$" else "$" + command[i:end])
            i = end
            continue
        if c == "(" and ps_argument_expression(tokens):
            # PS argument-mode (...), but a leading (...) still opens a scope.
            end = substitution_end(command, i, "powershell")
            word.append("$" + command[i:end])
            i = end
            continue
        if c == "@" and i + 1 < len(command) and command[i + 1] in "'\"":
            quote = command[i + 1]
            end = re.search(r"(?m)^" + re.escape(quote + "@"), command[i + 2:])
            if end is None:
                break
            word.append(as_text(command[i + 2:i + 2 + end.start()]))
            i += 2 + end.end()
            continue
        if c == "`" and i + 1 < len(command):
            if command[i + 1] != "\n":
                word.append(as_text(command[i + 1]))
            i += 2
            continue
        if c in "'\"":
            quote = c
            i += 1
            text: list[str] = []
            while i < len(command):
                if command[i] == quote:
                    if quote == "'" and command[i:i + 2] == "''":
                        text.append("'")
                        i += 2
                        continue
                    i += 1
                    break
                if quote == '"' and command.startswith("$(", i):
                    end = substitution_end(command, i + 1, "powershell")
                    text.append(command[i:end])
                    i = end
                    continue
                if quote == '"' and command[i] == "`" and i + 1 < len(command):
                    i += 1
                    if command.startswith("$(", i):
                        text.append("$" + PAREN_MARK)
                        i += 2
                        continue
                text.append(TICK_MARK if command[i] == "`" else command[i])
                i += 1
            value = "".join(text)
            word.append(as_text(value) if quote == "'" else value.replace("~", TILDE_MARK))
            continue
        if command.startswith("<#", i):
            i, nesting = i + 2, 1
            while i < len(command) and nesting:
                if command.startswith("<#", i):
                    nesting += 1
                    i += 2
                elif command.startswith("#>", i):
                    nesting -= 1
                    i += 2
                else:
                    i += 1
            continue
        if c == "," and i + 1 < len(command) and command[i + 1].isspace():
            flush()
            i += 1
            continue
        if c == "#" and not word:
            end = command.find("\n", i)
            i = len(command) if end < 0 else end
            continue
        if c in "<>":
            if "".join(word).isdigit() or word == ["*"]:
                word.clear()
            flush()
            end = i + 1
            while end < len(command) and command[end] in "<>&":
                end += 1
            tokens.append(command[i:end])
            i = end
            continue
        if c in " \t\r":
            flush()
        elif c in ";\n|&(){}":
            flush()
            op = command[i:i + 2]
            if op in ("&&", "||", "|&"):
                tokens.append(op)
                i += 1
            else:
                tokens.append(c)
        else:
            word.append(c)
        i += 1
    flush()
    return tokens


def ps_argument_expression(tokens: list[str]) -> bool:
    """Parentheses after an argument-mode command are one argument, not a scope."""
    start = len(tokens)
    while start and tokens[start - 1] not in SEPARATORS | OPENERS | CLOSERS:
        start -= 1
    current = tokens[start:]
    return bool(current) and command_name(current[0]) not in ("if", "elseif", "while", "for", "foreach", "switch")


def command_name(word: str) -> str:
    return word.replace("\\", "/").rsplit("/", 1)[-1].lstrip("=").lower().removesuffix(".exe")


def dynamic(word: str) -> bool:
    return "$" in word or "`" in word or TICK_MARK in word or bool(BRACE_EXPANSION.search(word))


def windows_path(path: str) -> str:
    # Expand only an unquoted leading tilde, then restore all quote markers
    # before the OS sees the word, including /c and /tmp early returns.
    path = as_shell_text(os.path.expanduser(path))
    if os.name == "nt" and (path == "/tmp" or path.startswith("/tmp/")):
        return os.path.join(tempfile.gettempdir(), path[5:]).replace("\\", "/")
    match = re.match(r"^/([a-zA-Z])(/.*)$", path)
    if match:
        return match[1].upper() + ":" + match[2]
    return path.replace("\\", "/")


def resolve_dir(base: str | None, target: str | None) -> str | None:
    if target is None or target == "-":
        return None
    target = windows_path(target)
    if not os.path.isabs(target) and base is None:
        return None
    path = os.path.normpath(target if os.path.isabs(target) else os.path.join(base or "", target))
    return path if os.path.isdir(path) else None


@dataclass
class Risk:
    sub: str
    cwd: str | None
    paths: tuple[str, ...] = ()
    target: str | None = None
    index: bool = True
    force: bool = False
    dry_run: tuple[str, ...] = ()
    error: Exception | None = None
    recurse: bool = False
    overlay: bool = False
    target_may_appear: bool = False
    guess: bool = True


# Long options are expanded only if unambiguous in this subcommand.
LONG_OPTIONS = {
    "reset": "hard soft mixed merge keep quiet patch intent-to-add recurse-submodules pathspec-from-file pathspec-file-nul",
    "checkout": "force quiet patch orphan conflict pathspec-from-file pathspec-file-nul detach track no-track merge overlay no-overlay ignore-other-worktrees ignore-skip-worktree-bits recurse-submodules progress no-progress ours theirs",
    "switch": "force discard-changes quiet orphan conflict create force-create detach track no-track merge guess no-guess ignore-other-worktrees recurse-submodules progress no-progress",
    "restore": "staged worktree source quiet patch conflict pathspec-from-file pathspec-file-nul ours theirs merge overlay no-overlay ignore-skip-worktree-bits recurse-submodules progress no-progress",
    "clean": "force dry-run interactive exclude quiet",
    "worktree": "force reason lock detach checkout no-checkout quiet",
}
VALUE_OPTIONS = {
    "checkout": {"-b", "-B", "--orphan", "--conflict", "--pathspec-from-file"},
    "switch": {"-c", "-C", "--orphan", "--conflict", "--create", "--force-create"},
    "restore": {"-s", "--source", "--conflict", "--pathspec-from-file"},
    "clean": {"-e", "--exclude"},
    "worktree": {"--reason"},
    "reset": {"--pathspec-from-file"},
}


@dataclass
class Invocation:
    sub: str
    flags: list[str]
    values: dict[str, list[str]]
    operands: list[str]
    after: list[str]
    cwd: str | None
    shell: str = "bash"
    shell_cwd: str | None = None

    @classmethod
    def build(cls, sub: str, args: list[str], cwd: str | None) -> Invocation:
        flags: list[str] = []
        values: dict[str, list[str]] = {}
        operands: list[str] = []
        after: list[str] = []
        i = 0
        while i < len(args):
            word = args[i]
            i += 1
            if word == "--":
                after = args[i:]
                break
            if not word.startswith("-") or word == "-":
                operands.append(word)
                continue
            if word.startswith("--"):
                key, eq, value = word.partition("=")
                matches = ["--" + x for x in LONG_OPTIONS[sub].split() if ("--" + x).startswith(key)]
                if len(matches) == 1:
                    key = matches[0]
                flags.append(key)
                if key in VALUE_OPTIONS[sub]:
                    if not eq and i < len(args):
                        value = args[i]
                        i += 1
                    values.setdefault(key, []).append(value)
                continue
            for j, char in enumerate(word[1:], 2):
                key = "-" + char
                flags.append(key)
                if key in VALUE_OPTIONS[sub]:
                    value = word[j:]
                    if not value and i < len(args):
                        value = args[i]
                        i += 1
                    values.setdefault(key, []).append(value)
                    break
        return cls(sub, flags, values, operands, after, cwd)

    def has(self, *flags: str) -> bool:
        return any(x in self.flags for x in flags)

    def value(self, *keys: str) -> str | None:
        for key in keys:
            if key in self.values:
                return self.values[key][-1]
        return None


def pathspecs(inv: Invocation, paths: list[str]) -> tuple[str, ...] | None:
    name = inv.value("--pathspec-from-file")
    if name is not None:
        if name == "-" or dynamic(name) or inv.cwd is None:
            return None
        path = os.path.join(inv.cwd, windows_path(name))
        with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as handle:
            text = handle.read()
        paths = text.split("\0") if inv.has("--pathspec-file-nul") else text.splitlines()
        if not inv.has("--pathspec-file-nul"):
            import ast
            paths = [ast.literal_eval('b' + p).decode("utf-8", "surrogateescape")
                     if p.startswith('"') and p.isascii() else ast.literal_eval(p)
                     if p.startswith('"') else p for p in paths]
        paths = [p for p in paths if p]
    paths = [expanded for path in paths for expanded in brace_paths(path)]
    if name is None and inv.shell == "bash" and inv.shell_cwd is not None:
        expanded_paths = []
        for path in paths:
            matches = glob.glob(path, root_dir=inv.shell_cwd) if GLOB.search(path) else []
            expanded_paths.extend(p.replace("\\", "/") for p in sorted(matches))
            if not matches:
                expanded_paths.append(path)  # Bash default: unmatched glob stays literal.
        paths = expanded_paths
    if any(dynamic(p) for p in paths):
        return None
    return tuple(windows_path(p) for p in paths)


def brace_paths(path: str) -> list[str]:
    """Expand simple comma lists, never evaluate shell text or numeric ranges."""
    match = re.search(r"\{([^{}]*,[^{}]*)\}", path)
    if match is None:
        return [path]
    return [result for part in match[1].split(",")
            for result in brace_paths(path[:match.start()] + part + path[match.end():])]


def classify_git(args: list[str], cwd: str | None, raw: list[str], fed: bool = False, shell: str = "bash") -> Risk | None:
    prefix = raw[:len(raw) - len(args) - 1]
    if fed or any(REPO_VARIABLE.match(word) for word in prefix):
        return None
    here = cwd
    i = 0
    while i < len(args) and args[i].startswith("-"):
        option = args[i]
        if option in ("--help", "-h", "--version"):
            return None
        if option.startswith(("--git-dir", "--work-tree")):
            return None
        if option in GIT_GLOBAL_VALUE_OPTIONS:
            if i + 1 >= len(args):
                return None
            value = args[i + 1]
            if option == "-C":
                here = resolve_dir(here, value)
            elif option == "-c" and value.partition("=")[0].lower() in ("core.worktree", "core.excludesfile"):
                return None
            i += 2
        elif option.startswith("-C"):
            here = resolve_dir(here, option[2:])
            i += 1
        elif option.startswith("-c") and option[2:].partition("=")[0].lower() in ("core.worktree", "core.excludesfile"):
            return None
        else:
            i += 1
    if i >= len(args) or args[i].lower() not in LONG_OPTIONS:
        return None
    inv = Invocation.build(args[i].lower(), args[i + 1:], here)
    inv.shell = shell
    inv.shell_cwd = cwd  # Shell expansion precedes Git's own -C option.
    if inv.has("--help", "-h", "--patch", "-p"):
        return None
    sub = inv.sub
    target = as_shell_text(inv.operands[0]) if inv.operands else None
    recurse = inv.has("--recurse-submodules")
    if sub == "worktree":
        operands = inv.operands + inv.after
        if operands[:1] == ["remove"] and len(operands) == 2:
            return Risk(sub, here, (operands[1],), force=inv.has("-f", "--force"))
        return None
    if here is None:
        return None
    if sub == "clean":
        if not inv.has("-f", "--force") or inv.has("-n", "--dry-run", "-i", "--interactive"):
            return None
        paths = pathspecs(inv, inv.after or inv.operands)
        if paths is None:
            return None
        flags = ["-" + flag for flag in "dxX" if inv.has("-" + flag)]
        forces = sum(flag in ("-f", "--force") for flag in inv.flags)
        flags += ["-f"] * forces
        excludes = ["--exclude=" + as_shell_text(value) for key, vals in inv.values.items() if key in ("-e", "--exclude") for value in vals]
        return Risk(sub, here, dry_run=("clean", "-n", *flags, *excludes, "--", *paths))
    if sub == "reset":
        return Risk(sub, here, target=target if target is not None else "HEAD", recurse=recurse) if inv.has("--hard") else None
    if sub == "restore":
        staged = inv.has("-S", "--staged")
        if staged and not inv.has("-W", "--worktree"):
            return None
        paths = pathspecs(inv, inv.after or inv.operands)
        if not paths:
            return None
        source = inv.value("-s", "--source")
        if source is None and staged:
            source = "HEAD"
        return Risk(sub, here, paths, as_shell_text(source) if source is not None else None, index=staged, recurse=recurse, overlay=inv.has("--overlay") and not inv.has("--no-overlay"))
    forced = inv.has("-f", "--force", "--discard-changes")
    if sub == "switch":
        return Risk(sub, here, target=target if target is not None else "HEAD", recurse=recurse, guess=not inv.has("--no-guess")) if forced else None
    paths = inv.after
    if not paths and inv.operands and not inv.has("-b", "-B", "--orphan"):
        if len(inv.operands) > 1:
            # Deleted tracked paths need not exist on disk. A leading valid ref is
            # the source; otherwise every operand is a path, as in git checkout a b.
            source = as_shell_text(inv.operands[0])
            is_ref = dynamic(source) or run_git(here, "rev-parse", "--verify", "--quiet", f"{source}^{{tree}}") is not None
            paths = inv.operands[1:] if is_ref else inv.operands
        else:
            # Without -- a single operand names a ref before it names a path.
            if run_git(here, "rev-parse", "--verify", "--quiet", f"{target}^{{tree}}") is None:
                paths = [p for p in inv.operands if p.startswith(":") or GLOB.search(as_shell_text(p)) or (dynamic(p) and not forced) or os.path.exists(os.path.join(here, windows_path(p)))]
    if paths or inv.has("--pathspec-from-file"):
        target = next((as_shell_text(p) for p in inv.operands if p not in paths), None)
        paths = [expanded for path in paths for expanded in brace_paths(path)]
        # Single file intentionally remains free, even a variable standing for it.
        if len(paths) == 1 and not inv.has("--pathspec-from-file"):
            p = windows_path(paths[0])
            if dynamic(p) or (not p.startswith(":") and not GLOB.search(p) and not os.path.isdir(os.path.join(here, p))):
                return None
        specs = pathspecs(inv, paths)
        if not specs:
            return None
        return Risk(sub, here, specs, target, index=target is not None, recurse=recurse, overlay=not inv.has("--no-overlay"))
    return Risk(sub, here, target=target if target is not None else "HEAD", recurse=recurse, guess=not inv.has("--no-guess")) if forced else None

def env_blocks(active: dict[str, str]) -> bool:
    """Only tree/result-changing Git settings make the repository indeterminate."""
    if any(REPO_VARIABLE.match(name + "=") for name in active):
        return True
    count = active.get("GIT_CONFIG_COUNT", "0")  # Optional external Git environment.
    for name, value in active.items():
        match = re.fullmatch(r"GIT_CONFIG_KEY_(\d+)", name)
        if (match and (not count.isdecimal() or int(match[1]) < int(count))
                and (value.lower() in TREE_CONFIG or dynamic(value))):
            return True
    return False


def env_assignments(active: dict[str, str], words: list[str]) -> None:
    for word in words:
        if REPO_VARIABLE.match(word) or CONFIG_VARIABLE.match(word):
            name, _, value = word.partition("=")
            active[name] = as_shell_text(value)


def update_git_env(active: dict[str, str], argv: list[str], shell: str) -> None:
    """Track values too: config keys, unlike GIT_DIR, need a content decision."""
    if not argv:
        return
    if shell == "powershell":
        if argv[0].lower().startswith("$env:"):
            assignment = "".join(argv).partition("=")
            name = assignment[0][5:].upper()
            if REPO_VARIABLE.match(name + "=") or CONFIG_VARIABLE.match(name + "="):
                if assignment[2].lower() in ("", "$null"):
                    active.pop(name, None)
                else:
                    active[name] = as_shell_text(assignment[2])
        elif command_name(argv[0]) in ("remove-item", "ri"):
            for word in argv[1:]:
                if word.lower().startswith("env:"):
                    active.pop(word[4:].lstrip("\\/").upper(), None)
        return
    if argv[0] == "unset":
        for name in argv[1:]:
            active.pop(name, None)
        return
    bare = all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word) for word in argv)
    setter = argv[0] == "export" or (argv[0] in ("declare", "typeset") and "-x" in argv)
    if bare or setter:
        env_assignments(active, argv)


def classify(command: str, cwd: str | None, shell: str = "bash", depth: int = 0) -> list[Risk]:
    if depth > MAX_DEPTH:
        return []
    risks: list[Risk] = []
    here = cwd
    stack = []
    prev: str | None = None
    blocks = 0
    changed_blocks: set[int] = set()
    groups: list[bool] = []
    changed_groups: set[int] = set()
    last_cd = False
    before_cd = cwd
    # Right side of cd || runs at the old location; the following list uses X.
    resume: tuple[str | None, int] | None = None
    ps_control = False
    git_env: dict[str, str] = {}
    directory_stack: list[str | None] = []
    previous_dir: str | None = None
    target_may_appear = False
    echoed: str | None = None
    for kind, segment in parse(tokenize(command, shell)):
        if shell == "cmd" and kind == "bg":
            kind = "sep"  # cmd's & is sequencing, never a background cd.
        was_cd, last_cd = last_cd, False
        if kind not in ("pipe", "cmd"):
            echoed = None
        if kind == "open":
            stack.append((here, resume, before_cd, git_env.copy(), prev, blocks, ps_control, list(groups),
                          directory_stack.copy(), previous_dir, changed_blocks.copy(), changed_groups.copy()))
            resume, prev = None, None
            before_cd = here
        elif kind == "close":
            if stack:
                (here, resume, before_cd, git_env, prev, blocks, ps_control, groups,
                 directory_stack, previous_dir, changed_blocks, changed_groups) = stack.pop()
        elif kind == "open-group":
            groups.append(prev in ("and", "or", "pipe") or blocks > 0 or ps_control)
            ps_control = False
        elif kind == "close-group":
            if len(groups) in changed_groups:
                here, previous_dir = None, None
                directory_stack.clear()
                changed_groups.discard(len(groups))
            if groups:
                groups.pop()
            if resume is not None and len(groups) == resume[1]:
                here, resume = resume[0], None
            prev = None
        elif kind in ("pipe", "or"):
            if was_cd:
                if kind == "or":
                    resume = (here, len(groups))
                    here = before_cd
                else:
                    here = None
            prev = kind
        elif kind in ("and", "sep", "bg"):
            if kind == "sep":
                ps_control = False  # Includes the trailing while (...) of do/while.
            if kind == "bg" and was_cd:
                here = None
            if resume is not None and len(groups) == resume[1]:
                here, resume = resume[0], None
            prev = kind if kind == "and" else None
        elif kind == "cmd" and segment is not None:
            first = segment.argv[0].lower()
            if shell == "powershell":
                ps_control = ps_control or first in ("if", "for", "while", "foreach", "switch", "else", "elseif", "try", "catch", "finally", "do")
            else:
                first = next((w for w in segment.argv if w not in ("do", "then", "else", "!")), "")
                blocks += first in ("if", "while", "until", "for", "case", "select")
                if first in ("fi", "done", "esac"):
                    if blocks in changed_blocks:
                        here, previous_dir = None, None
                        directory_stack.clear()
                        changed_blocks.discard(blocks)
                    blocks = max(0, blocks - 1)
            raw = segment.argv
            if shell == "powershell" and len(raw) >= 3 and re.fullmatch(r"\$\w+", raw[0]) and raw[1] == "=":
                raw = raw[2:]
            argv, where, fed = strip_prefix(raw, here)
            # Substitutions run even when the entire simple command is an assignment.
            if shell in ("bash", "powershell") and not env_blocks(git_env):
                for word in raw:
                    for inner in substitutions(word, shell):
                        risks += classify(inner, where, shell, depth + 1)
            update_git_env(git_env, raw, shell)
            if not argv:
                prev = None
                continue
            name = command_name(argv[0])
            incoming, echoed = echoed, printed(name, argv[1:])
            if name in ("cat", "tee") and segment.piped_in:
                echoed = incoming
            local_env = dict(git_env)
            env_assignments(local_env, raw[:len(raw) - len(argv)])
            if name in ("cd", "pushd", "chdir", "set-location", "sl", "push-location"):
                operands = [p for p in argv[1:] if p.lower() not in ("-l", "-p", "-path", "-literalpath", "--", "/d")]
                before_cd = here
                target_dir = operands[0] if operands else None
                here = previous_dir if target_dir == "-" else resolve_dir(where, target_dir)
                if name in ("pushd", "push-location"):
                    directory_stack.append(before_cd)
                previous_dir = before_cd
                # A literal cd determines subsequent commands IN this block;
                # only leaving a conditional/loop makes the location unknown.
                changed_blocks.update(range(1, blocks + 1))
                changed_groups.update(i + 1 for i, conditional in enumerate(groups) if conditional)
                if prev in ("or", "pipe") or segment.piped_in or ps_control or first in ("if", "while", "until", "for", "case", "select"):
                    here = None
                    previous_dir = None
                    directory_stack.clear()
                last_cd = True
            elif name in ("popd", "pop-location"):
                before_cd = here
                here = directory_stack.pop() if directory_stack else None
                previous_dir = before_cd
                changed_blocks.update(range(1, blocks + 1))
                changed_groups.update(i + 1 for i, conditional in enumerate(groups) if conditional)
                if prev in ("or", "pipe") or segment.piped_in or ps_control or first in ("if", "while", "until", "for", "case", "select"):
                    here = None
                    directory_stack.clear()
                last_cd = True
            elif not env_blocks(local_env):
                if name == "git":
                    try:
                        risk = classify_git(argv[1:], where, raw, fed, shell)
                        if risk is not None:
                            risk.target_may_appear = target_may_appear
                    except Exception as exc:  # noqa: BLE001 - Git/pathspec boundary; retain other commands.
                        risk = Risk("git", where, error=exc)
                    if risk is not None:
                        risks.append(risk)
                elif name in SHELLS:
                    inner = shell_command_string(argv)
                    sources = [inner] if inner is not None else list(segment.herestrings) if shell_reads_stdin(argv) else []
                    if inner is None and shell_reads_stdin(argv) and segment.piped_in and incoming is not None:
                        sources.append(incoming)
                    for source in sources:
                        risks += classify(as_shell_text(source), where, "bash", depth + 1)
                elif name in ("pwsh", "powershell", "cmd"):
                    rest, inner_cwd = interpreter_command(argv, where)
                    if rest:
                        inner_shell = "powershell" if name != "cmd" else "cmd"
                        if len(rest) == 1:
                            inner = rest[0]
                        else:
                            inner = " ".join('"' + p.replace('"', '`"') + '"' if re.search(r"\s", p) else p for p in rest)
                        risks += classify(as_shell_text(inner), inner_cwd, inner_shell, depth + 1)
                elif name in ("eval", "invoke-expression", "iex"):
                    args = argv[1:]
                    if name != "eval" and args and args[0].startswith("-") and "-command".startswith(args[0].lower()):
                        args = args[1:]
                    risks += classify(as_shell_text(" ".join(args)), where, shell, depth + 1)
            # No command is executed here. A preceding Git/unknown program can
            # create a missing ref; known text/read/location builtins cannot.
            if name == "git" or name not in (
                "echo", "printf", "true", "false", ":", "pwd", "get-date", "write-output",
                "cd", "pushd", "popd", "chdir", "set-location", "sl", "push-location", "pop-location",
                "export", "unset", "declare", "typeset", "remove-item", "ri", "set", "get-location",
            ) and not name.startswith("$env:"):
                target_may_appear = True
            prev = None
    return risks


def printed(name: str, args: list[str]) -> str | None:
    """craft's literal echo/printf pipe input; never execute the producer."""
    if name not in ("echo", "printf"):
        return None
    while name == "echo" and args and re.fullmatch(r"-[neE]+", args[0]):
        args = args[1:]
    return " ".join(args).replace("\\n", "\n").replace("\\t", "\t")


def interpreter_command(argv: list[str], cwd: str | None) -> tuple[list[str], str | None]:
    """Windows PowerShell defaults to Command; pwsh defaults to File. Keep -wd."""
    name = command_name(argv[0])
    value_options = ("-executionpolicy", "-inputformat", "-outputformat", "-windowstyle", "-version", "-configurationname", "-workingdirectory", "-settingsfile")
    i = 1
    while i < len(argv):
        lower = argv[i].lower()
        if name == "cmd":
            if lower in ("/c", "/k", "//c", "//k"):
                return argv[i + 1:], cwd
        else:
            if lower == "-c" or (len(lower) >= 3 and "-command".startswith(lower)):
                return argv[i + 1:], cwd
            if lower in ("-file", "-f", "-encodedcommand", "-enc", "-e"):
                return [], cwd
            if not lower.startswith("-"):
                return (argv[i:] if name == "powershell" else []), cwd
            if lower in ("-ep", "-ex", "-w", "-v", "-wd", "-config") or (len(lower) > 2 and any(option.startswith(lower) for option in value_options)):
                if lower == "-wd" or (len(lower) > 2 and "-workingdirectory".startswith(lower)):
                    cwd = resolve_dir(cwd, argv[i + 1] if i + 1 < len(argv) else None)
                i += 1
        i += 1
    return [], cwd


def eingabe_schreiben(leitung: TextIO, text: str) -> None:
    # OSError: git hat die Leitung beendet; das Urteil ergibt sich aus seinem Rueckgabewert.
    with contextlib.suppress(OSError), leitung:
        leitung.write(text)


def git_result(cwd: str, *args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    # The hull's switch turns on the shared time budget; other callers keep their own hook timeout.
    # Optional locks alone do not stop diff from refreshing the on-disk index.
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    befehl = ["git", "-c", "diff.autoRefreshIndex=false", "-C", cwd, *args]
    if not os.environ.get(GIT_BUDGET_SCHALTER):
        return subprocess.run(
            befehl, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape",
            stdin=subprocess.DEVNULL if input_text is None else None, input=input_text, env=env, check=False,
        )
    if not _git_ende:
        _git_ende.append(time.monotonic() + GIT_GESAMT_ZEIT)
    rest = _git_ende[0] - time.monotonic()
    # TimeoutError ist ein OSError: at_stake() behaelt damit einen schon festgestellten Verlust.
    if rest <= 0:
        raise TimeoutError("git Zeitbudget aufgebraucht")
    # Eine nicht kodierbare Eingabe wirft wie ohne Budget hier, nicht erst im Schreib-Thread.
    if input_text is not None:
        input_text.encode("utf-8", "surrogateescape")
    prozess = subprocess.Popen(
        befehl, stdin=subprocess.DEVNULL if input_text is None else subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="surrogateescape", env=env,
    )
    if input_text is not None:
        # Ein eigener Thread schreibt die Eingabe: die Zeitgrenze gilt unabhaengig von ihrer Groesse.
        # Vom Prozess-Objekt geloest, damit communicate() die Leitung weder beschreibt noch schliesst.
        leitung, prozess.stdin = prozess.stdin, None
        threading.Thread(target=eingabe_schreiben, args=(leitung, input_text), daemon=True).start()
    try:
        ausgabe, fehler = prozess.communicate(timeout=rest)
    except subprocess.TimeoutExpired:
        prozess.kill()
        prozess.wait()  # Nur auf git selbst, nicht auf Leitungen, die ein Kindprozess offen haelt.
        raise TimeoutError("git Zeitbudget aufgebraucht") from None
    return subprocess.CompletedProcess(befehl, prozess.returncode, ausgabe, fehler)


def run_git(cwd: str, *args: str) -> str | None:
    result = git_result(cwd, *args)
    return result.stdout if result.returncode == 0 else None


def status_counts(cwd: str, paths: Sequence[str] = (), index: bool = True, all_files: bool = False, source: str | None = None, recurse: bool = False, overlay: bool = False) -> dict[str, int]:
    submodules = "--ignore-submodules=" + ("none" if recurse or all_files else "dirty" if index else "all")
    args = ["--no-optional-locks", "status", "--porcelain=v1", "-z", submodules, "--untracked-files=all" if all_files else "--untracked-files=no"]
    if all_files:
        args.append("--ignored")
    if paths:
        args += ["--", *paths]
    status = run_git(cwd, *args)
    if status is None:
        raise RuntimeError("git status fehlgeschlagen")
    counts = {"tracked": 0, "untracked": 0, "ignored": 0, "dirty": 0}
    entries = iter(status.split("\0"))
    working: set[str] = set()
    staged: set[str] = set()
    for entry in entries:
        if not entry:
            continue
        code = entry[:2]
        if "R" in code or "C" in code:
            next(entries, None)
        if code in ("??", "!!"):
            counts["untracked" if code == "??" else "ignored"] += 1
        else:
            counts["dirty"] += 1
            # D alone has no unsaved content; AD/MD still lose the staged content.
            x, y = code
            if index and x not in " D":
                staged.add(entry[3:])
            if y not in " D" or (index and x not in " D"):
                working.add(entry[3:])
    changed = working | staged
    if source and not dynamic(source) and changed and run_git(cwd, "rev-parse", "--verify", "--quiet", f"{source}^{{tree}}") is not None:
        # The same rule for every verb: only unsaved content differing from the
        # destination is at stake. Deleted copies have no content to lose.
        flags = ("--no-ext-diff", "--no-textconv", "--no-relative", submodules, "--diff-filter=d", "--numstat", "-z")
        def differences(cached: bool) -> set[str]:
            # --name-only can report stale stat entries without comparing content
            # when auto-refresh is off. --numstat computes real differences, still
            # without refreshing the index or running external diff/textconv.
            result = run_git(cwd, "--no-optional-locks", "diff", *flags, *(["--cached"] if cached else []), source, "--", *paths)
            if result is None:
                raise RuntimeError("git konnte Arbeitsstand/Vormerkung nicht mit Quelle vergleichen")
            names: set[str] = set()
            records = iter(result.split("\0"))
            for record in records:
                if not record:
                    continue
                path = record.split("\t", 2)[2]
                if not path:  # -z rename: counts, empty path, old name, new name.
                    next(records)
                    path = next(records)
                names.add(path)
            return names
        changed = working.intersection(differences(False))
        if staged:
            changed |= staged.intersection(differences(True))
        if overlay:
            listing = run_git(cwd, "ls-tree", "-r", "--full-tree", "--name-only", "-z", source)
            if listing is None:
                raise RuntimeError("git konnte Overlay-Quellpfade nicht bestimmen")
            changed.intersection_update(listing.split("\0"))
    counts["tracked"] = len(changed)
    return counts


def parents(path: str) -> Iterator[str]:
    while "/" in path:
        path = path.rsplit("/", 1)[0]
        yield path


def overlap_count(files: set[str], targets: set[str]) -> int:
    """Linear in total path components; handle file/directory conflicts both ways."""
    target_parents = {parent for path in targets for parent in parents(path)}
    return sum(path in targets or path in target_parents or any(parent in targets for parent in parents(path))
               for path in files)


def overwritten(cwd: str, target: str, paths: Sequence[str] = ()) -> int:
    root = run_git(cwd, "rev-parse", "--show-toplevel")
    if root is None:
        raise RuntimeError("git Wurzel nicht bestimmbar")
    root = root.strip()
    setting = git_result(root, "config", "--type=bool", "--get", "core.ignorecase")
    if setting.returncode not in (0, 1):
        raise RuntimeError("git konnte core.ignorecase nicht bestimmen")
    ignorecase = setting.stdout.strip() == "true"
    def key(path: str) -> str:
        return path.casefold() if ignorecase else path
    # Summarize irrelevant ignored trees (node_modules etc.), never treat a summary
    # as a lost file. The target paths below decide which disk entries to inspect.
    others = run_git(root, "ls-files", "--others", "--directory", "--no-empty-directory", "--full-name", "-z")
    if others is None:
        raise RuntimeError("git konnte unversionierte Dateien nicht bestimmen")
    if not others:
        return 0
    tree = run_git(cwd, "ls-tree", "-r", "-z", "--full-tree", target)
    if tree is None:
        if run_git(cwd, "rev-parse", "--verify", "--quiet", f"{target}^{{tree}}") is None:
            return 0  # Unknown source may be established by an earlier fetch.
        raise RuntimeError("git konnte ueberschriebene Dateien nicht bestimmen")
    blobs = {}
    for entry in tree.split("\0"):
        if entry:
            header, path = entry.split("\t", 1)
            mode, kind, oid = header.split()
            if kind == "blob":  # A gitlink is not a directory of parent-repo files.
                blobs[path] = (mode, oid)
    targets = set(blobs)
    if paths:
        # ls-tree cannot interpret Git's glob/exclude magic. ls-files can select
        # the source tree's paths without modifying the index (--with-tree).
        selected = run_git(cwd, "ls-files", "--cached", f"--with-tree={target}", "--full-name", "-z", "--", *paths)
        if selected is None:
            raise RuntimeError("git konnte Zielpfade nicht auswaehlen")
        targets.intersection_update(selected.split("\0"))
    entries = {p for p in others.split("\0") if p}
    directories = {key(p[:-1]) for p in entries if p.endswith("/")}
    files = {p for p in entries if not p.endswith("/") and os.path.lexists(os.path.join(root, p))}
    checked: set[str] = set()
    for target_path in targets:
        under_directory = False
        parts = target_path.split("/")
        for i in range(1, len(parts) + 1):
            path = "/".join(parts[:i])
            under_directory = under_directory or key(path) in directories
            if not under_directory or path in checked:
                continue
            checked.add(path)
            disk_path = os.path.join(root, path)
            if os.path.islink(disk_path) or os.path.isfile(disk_path):
                files.add(path)  # Exact target or a file obstructing its parent.
            elif path == target_path and os.path.isdir(disk_path):
                # Target is a file, disk is a directory: count actual contents,
                # never an empty directory and never follow a directory symlink.
                pending = [disk_path]
                while pending:
                    with os.scandir(pending.pop()) as children:
                        for child in children:
                            if child.is_dir(follow_symlinks=False):
                                pending.append(child.path)
                            else:
                                files.add(os.path.relpath(child.path, root).replace("\\", "/"))
    target_blobs = {key(path): blobs[path] for path in targets}
    # hash-object applies the path's Git filters (including CRLF conversion).
    # --stdin-paths uses Git's quoted path format, so embedded newlines stay paths.
    regular = sorted(path for path in files if key(path) in target_blobs and not os.path.islink(os.path.join(root, path)))
    hashes: dict[str, str] = {}
    if regular:
        import json
        result = git_result(root, "hash-object", "--stdin-paths", input_text="".join(json.dumps(path, ensure_ascii=False) + "\n" for path in regular))
        values = result.stdout.splitlines()
        if result.returncode or len(values) != len(regular):
            raise RuntimeError("git konnte unversionierten Inhalt nicht vergleichen")
        hashes = dict(zip(regular, values, strict=True))
    differing = set()
    for path in files:
        blob = target_blobs.get(key(path))
        if blob is not None:
            mode, oid = blob
            disk = os.path.join(root, path)
            if os.path.islink(disk):
                content = os.fsencode(os.readlink(disk))
                blob_data = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
                algorithm = "sha1" if len(oid) == 40 else "sha256"
                same = mode == "120000" and hashlib.new(algorithm, blob_data).hexdigest() == oid
            else:
                same = mode != "120000" and hashes[path] == oid
            if same:
                continue
        differing.add(key(path))
    return overlap_count(differing, {key(path) for path in targets})


def describe(counts: dict[str, int]) -> str:
    labels = {"tracked": "geaenderte versionierte Dateien", "untracked": "unversionierte Dateien", "ignored": "ignorierte Dateien"}
    return ", ".join(f"{counts[k]} {label}" for k, label in labels.items() if counts[k])


def at_stake(risk: Risk) -> tuple[str, str] | None:
    if risk.error is not None:
        raise risk.error
    cwd = risk.cwd
    if risk.sub == "worktree":
        raw_name = risk.paths[0]
        target = resolve_dir(cwd, raw_name)
        if target is None and dynamic(raw_name):
            return None
        named = windows_path(os.path.expanduser(raw_name))
        base = target if target is not None else cwd
        if base is None:
            return None
        listing = run_git(base, "worktree", "list", "--porcelain")
        if listing is None:
            return None
        trees = [line[9:] for line in listing.splitlines() if line.startswith("worktree ")]
        found = [p for p in trees if target is not None and os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.realpath(target))]
        if not found and not os.path.isabs(named):
            found = [p for p in trees if windows_path(p).endswith("/" + named.rstrip("/"))]
        if len(found) != 1 or found[0] == trees[0]:
            return None  # git refuses ambiguous names and the primary worktree.
        cwd = found[0]
    if cwd is None or not os.path.isdir(cwd):
        return None
    inside = git_result(cwd, "rev-parse", "--is-inside-work-tree")
    if inside.returncode or inside.stdout.strip() != "true":
        return None
    if risk.target and not dynamic(risk.target):
        target = "@{-1}" if risk.target == "-" else risk.target
        risk.target = target
        if run_git(cwd, "rev-parse", "--verify", "--quiet", f"{target}^{{tree}}") is None:
            if risk.sub in ("switch", "checkout") and not risk.paths and risk.guess:
                refs = run_git(cwd, "for-each-ref", "--format=%(refname)", "refs/remotes/")
                if refs is None:
                    raise RuntimeError("git konnte Fern-Zweige nicht bestimmen")
                matches = [ref for ref in refs.splitlines() if ref.removeprefix("refs/remotes/").partition("/")[2] == target]
                if len(matches) == 1:
                    risk.target = matches[0]
                elif not risk.target_may_appear:
                    return None
            elif (risk.sub == "restore" or risk.sub in ("reset", "switch", "checkout") and not risk.paths) and not risk.target_may_appear:
                return None
    if risk.sub == "clean":
        listing = run_git(cwd, *risk.dry_run)
        if listing is None:
            raise RuntimeError("git clean Probelauf fehlgeschlagen")
        import ast
        removed = []
        for line in listing.splitlines():
            if not line.startswith("Would remove "):
                continue
            name = line.removeprefix("Would remove ")
            if name.startswith('"'):
                name = ast.literal_eval('b' + name).decode("utf-8", "surrogateescape")
            disk = os.path.join(cwd, name)
            if name.endswith("/") and not os.path.islink(disk):
                pending, has_content = [disk], False
                while pending and not has_content:
                    with os.scandir(pending.pop()) as entries:
                        for entry in entries:
                            if entry.is_dir(follow_symlinks=False):
                                pending.append(entry.path)
                            else:
                                has_content = True
                                break
                if not has_content:
                    continue
            removed.append(name)
        if not removed:
            return None
        folders = sum(line.endswith("/") for line in removed)
        return cwd, f"{len(removed) - folders} unversionierte/ignorierte Dateien, {folders} Ordner"
    counts = status_counts(cwd, () if risk.sub == "worktree" else risk.paths, risk.index, risk.sub == "worktree", risk.target, risk.recurse, risk.overlay)
    if risk.sub == "worktree" and not risk.force and (counts["dirty"] or counts["untracked"]):
        return None
    text = describe(counts)
    if risk.target and not dynamic(risk.target):
        try:
            count = overwritten(cwd, risk.target, risk.paths)
        except (OSError, ValueError, RuntimeError):
            if not text:
                raise
            return cwd, text  # Partial Git failure cannot erase an established loss.
        if count:
            text += (", " if text else "") + f"{count} ueberschriebene unversionierte/ignorierte Dateien"
    return (cwd, text) if text else None


def verwerfen_grund(command: str, cwd: str | None, shell: str = "bash") -> str | None:
    """Return a German loss reason, None for safe/indeterminate; raise on git failure."""
    if shell not in ("bash", "powershell"):
        raise ValueError("Unbekannte Shell")
    if "git" not in command.lower():
        return None
    _git_ende.clear()
    reasons: list[str] = []
    errors: list[Exception] = []
    literal_cwd = os.path.normpath(cwd) if cwd is not None and os.path.isdir(cwd) else None
    for risk in classify(command, literal_cwd, shell):
        try:
            loss = at_stake(risk)
        except Exception as exc:  # noqa: BLE001 - External git/file boundary, retain proven losses.
            errors.append(exc)
            continue
        if loss is None:
            continue
        folder, what = loss
        text = f"git {risk.sub}: {what} in {folder} gingen verloren. "
        if risk.sub == "clean":
            text += "Verschieben statt loeschen. "
        elif risk.sub == "worktree":
            text += "Inhalt des Arbeitsbaums vorher sichern. "
        reasons.append(text)
    if not reasons:
        if errors:
            raise errors[0]
        return None
    return ("Verwerfen ungesicherter Arbeit -> BLOCKIERT.\n" + "\n".join(reasons)
            + "\nErst eine Kopie sichern (nach _runtime/ oder Commit), danach bewusst je Datei "
            "verwerfen (`git checkout -- <datei>`).\n")
