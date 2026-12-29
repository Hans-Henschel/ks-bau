"""Zustands-Waechter fuer die sieben W12-D1-Verwerf-Befehle.

Herkunft: https://github.com/nickdemari/craft
Commit: 3c256125df02d705c864f98a8e2c41f2089b7012, hooks/guard.py.
Abweichungen: nur D1-Verben; unbestimmbare Ordner laufen durch; keine
Zeitbudgets oder Laengen-Deckel; vorherige Schreibbefehle aendern das Urteil
nicht; X/Y-Verlust statt pauschal dirty; einzelne checkout-Datei bleibt frei;
PowerShell/cmd/Windows-Pfade; deutsche Meldung ohne Stash-Rat; keine CLI/Haken-Huelle.
Runde 2: Umleitungen ohne Leerzeichen; cd bleibt nach || fuer die Folgeliste
bekannt (rechter Fehlerzweig nutzt alten Ordner); fuehrendes unquotiertes ~;
Shell-Kurzflags/Here-Strings; einfache Bash-Klammerlisten; GIT-Umgebung je Befehl.
Unaufloesbare Ziele pruefen weiter versionierte Aenderungen; ohne Ziel HEAD.
Ueberschreib-Pruefung mit Pfad-Mengen/Eltern statt Datei-Kreuzprodukt; ohne
Pfadgrenze ab Repo-Wurzel. Ein Einzelfehler hebt belegten Verlust nicht auf.
Nur lesende Git-Aufrufe, GIT_OPTIONAL_LOCKS=0. Shell-Text wird nie ausgefuehrt.
Grenzen: keine Variablen-Aufloesung, Aliase, Skripte oder rm; Tiefe wie craft (4).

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

import os
import re
import shlex
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

MAX_DEPTH = 4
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
REPO_VARIABLE = re.compile(r"^GIT_(DIR|WORK_TREE|INDEX_FILE|COMMON_DIR|CEILING_DIRECTORIES|CONFIG|CONFIG_COUNT|CONFIG_PARAMETERS|CONFIG_KEY_\d+|CONFIG_VALUE_\d+)=")
BRACE_EXPANSION = re.compile(r"\{[^{}]*(?:,|\.\.)[^{}]*\}")  # {a,b} and {1..3}, not stash@{0}.
# Stand-ins for a backtick and `$(` that quoting makes plain text, so they aren't taken for commands. They are put back
# when that text is itself run by a shell (`bash -c '...'`), which does run them.
TICK_MARK, PAREN_MARK, TILDE_MARK = "", "", ""
@dataclass
class Segment:
    """One simple command, with what the parser learned around it."""

    argv: list[str]
    herestrings: list[str] = field(default_factory=list)
    piped_in: bool = False


# ---------------------------------------------------------------------------------------------------------------------
# Tokenizing


def prepare(command: str) -> str:
    """Reads the command the way bash does, in one pass, and rewrites it for the tokenizer. It joins line
    continuations; drops comments (a `#` that starts a word, outside quotes and substitutions, to the end of the line);
    marks backticks and `$(` inside single quotes as text; reads `$'...'` as a quoted string; turns unquoted backticks
    and `<(...)` into `$(...)`; and handles heredocs: a body a shell reads stays as commands, an unquoted body keeps
    only the substitutions in it, and a quoted body is dropped."""
    out: list[str] = []
    stack: list[str] = []  # Open contexts: '"' (double quotes), ")" (a substitution or subshell inside one), "`".
    pending: list[tuple[str, bool, str]] = []  # Heredocs whose bodies start at the next line: (delimiter, tabs, kind).
    line_start, shell_line = 0, False
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        top = stack[-1] if stack else None
        if c == "\\" and i + 1 < n:
            following = command[i + 1]
            if following == "\n":
                pass  # A line continuation: the two lines join.
            elif following == "`":
                out.append(TICK_MARK)
            elif command.startswith("$(", i + 1):
                out.append("\\$" + PAREN_MARK)
                i += 1
            else:
                out.append(command[i : i + 2])
            i += 2
            continue
        if c == "'" and top != '"':
            end = command.find("'", i + 1)
            end = n if end < 0 else end
            out.append("'" + as_text(command[i + 1 : end]) + ("'" if end < n else ""))
            i = end + 1
            continue
        if c == '"':
            nested = '"' in stack[:-1] or (top != '"' and '"' in stack)
            if top == '"':
                stack.pop()
            else:
                stack.append('"')
            out.append('\\"' if nested else '"')
            i += 1
            continue
        elif top == '"':
            if c == "~":
                out.append(TILDE_MARK)
                i += 1
                continue
            if command.startswith("$(", i):
                stack.append(")")
                out.append("$(")
                i += 2
                continue
        elif command.startswith("$'", i):
            end = i + 2
            while end < n and command[end] != "'":
                end += 2 if command[end] == "\\" else 1
            decoded = command[i + 2 : end].replace("\\n", "\n").replace("\\t", "\t").replace("\\'", "'")
            out.append(shlex.quote(as_text(decoded)))
            i = end + 1
            continue
        elif command.startswith("$((", i):
            end = command.find("))", i)
            end = n if end < 0 else end + 2
            out.append(command[i:end])
            i = end
            continue
        elif command.startswith("$(", i) or (c in "<>" and command.startswith("(", i + 1)):
            stack.append(")")
            out.append("$(")
            i += 2
            continue
        elif c == "(" and top == ")":
            stack.append(")")
        elif c == ")" and top == ")":
            stack.pop()
        elif c == "`":
            # An unquoted `...` is $(...): its output is part of the word it sits in, such as a path.
            if top == "`":
                stack.pop()
                out.append(")")
            else:
                stack.append("`")
                out.append("$(")
            i += 1
            continue
        elif c == "#" and not stack and word_start(command, i):
            while i < n and command[i] != "\n":
                i += 1
            continue
        elif command.startswith("<<", i) and not command.startswith("<<<", i):
            match = HEREDOC.match(command, i)
            if match is not None:
                if not pending:
                    # A shell named anywhere on the line, before or after `<<`, reads the body.
                    line_end = command.find("\n", i)
                    shell_line = names_shell(command[line_start : n if line_end < 0 else line_end])
                quoted = bool(match.group(2) or match.group(4))
                kind = "shell" if shell_line else "data" if quoted else "expand"
                pending.append((match.group(3) or match.group(5), match.group(1) == "-", kind))
                out.append(match.group(0))
                i = match.end()
                continue
        elif c == "\n" and pending:
            out.append("\n")
            i = _heredoc_bodies(command, i + 1, pending, out)
            pending = []
            line_start = i
            continue
        if c == "\n":
            line_start = i + 1
        out.append(c)
        i += 1
    return "".join(out)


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
            out.append(prepare("\n".join(body)) + "\n")
        elif kind == "expand":
            found = [inner for line in body for inner in substitutions(line)]
            out.append("".join(f"$({inner}) ;" for inner in found) + "\n")
        else:
            out.append("\n")
    return i


def names_shell(text: str) -> bool:
    return any(command_name(word) in SHELLS for word in re.split(r"[\s|;&()]+", text))


def word_start(text: str, i: int) -> bool:
    return i == 0 or text[i - 1] in " \t\n;&|(<>"


def as_text(text: str) -> str:
    """Marks the backticks and `$(` in quoted text, so they aren't taken for commands."""
    return text.replace("`", TICK_MARK).replace("$(", "$" + PAREN_MARK).replace("~", TILDE_MARK)


def as_shell_text(text: str) -> str:
    """Text a shell is about to run: what quoting marked as text in it is live again."""
    return text.replace(TICK_MARK, "`").replace("$" + PAREN_MARK, "$(").replace(PAREN_MARK, "(").replace(TILDE_MARK, "~")


def tokenize(command: str, shell: str = "bash") -> list[str]:
    """Shell words and operators, close enough to bash for finding commands."""
    if shell in ("powershell", "cmd"):
        return powershell_tokens(command)
    text = prepare(command).replace("\n", " \n ").replace("`", " ` ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars="".join(sorted(OPERATOR_CHARS | {"<", ">"})))
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""  # bash starts a comment only at a word's start; the parser handles that.
    try:
        return list(lexer)
    except ValueError:
        # Unbalanced quotes: still find the operators, so `git reset --hard; echo 'oops` is checked.
        tokens: list[str] = []
        for part in re.split(r"(&&|\|\||;|\||&|\n|\(|\)|`)", text):
            if part in SEPARATORS or part in ("(", ")", "`"):
                tokens.append(part)
            else:
                tokens += part.split()
        return tokens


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
    for token in tokens:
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
            if current.argv and current.argv[-1].isdigit():
                current.argv.pop()  # The file descriptor glued in front, as in `2>`.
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


def substitutions(word: str) -> list[str]:
    """The commands inside `$(...)` and backticks within one word, including quoted ones."""
    found: list[str] = []
    i = 0
    while i < len(word):
        if word.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(word) and depth:
                depth += {"(": 1, ")": -1}.get(word[j], 0)
                j += 1
            found.append(word[i + 2 : j - 1])
            i = j
        elif word[i] == "`":
            j = word.find("`", i + 1)
            found.append(word[i + 1 :] if j < 0 else word[i + 1 : j])
            i = len(word) if j < 0 else j + 1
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
    tokens: list[str] = []
    word: list[str] = []
    i = 0

    def flush() -> None:
        if word:
            tokens.append("".join(word))
            word.clear()

    while i < len(command):
        c = command[i]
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
                word.append(command[i + 1])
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
                if quote == '"' and command[i] == "`" and i + 1 < len(command):
                    i += 1
                text.append(command[i])
                i += 1
            word.append(as_text("".join(text)))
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


def command_name(word: str) -> str:
    return word.replace("\\", "/").rsplit("/", 1)[-1].lstrip("=").lower().removesuffix(".exe")


def dynamic(word: str) -> bool:
    return "$" in word or "`" in word or TICK_MARK in word or bool(BRACE_EXPANSION.search(word))


def windows_path(path: str) -> str:
    match = re.match(r"^/([a-zA-Z])(/.*)$", path)
    if match:
        return match[1].upper() + ":" + match[2]
    return path.replace("\\", "/").replace(TILDE_MARK, "~")


def resolve_dir(base: str | None, target: str | None) -> str | None:
    if target is None or target == "-" or dynamic(target) or GLOB.search(target):
        return None
    target = windows_path(os.path.expanduser(target))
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
            paths = [ast.literal_eval(p) if p.startswith('"') else p for p in paths]
        paths = [p for p in paths if p]
    paths = [expanded for path in paths for expanded in brace_paths(path)]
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


def classify_git(args: list[str], cwd: str | None, raw: list[str], fed: bool = False) -> Risk | None:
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
    if inv.has("--help", "-h", "--patch", "-p"):
        return None
    sub = inv.sub
    target = inv.operands[0] if inv.operands else None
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
        excludes = ["--exclude=" + value for key, vals in inv.values.items() if key in ("-e", "--exclude") for value in vals]
        return Risk(sub, here, dry_run=("clean", "-n", *flags, *excludes, "--", *paths))
    if sub == "reset":
        return Risk(sub, here, target=target if target is not None else "HEAD") if inv.has("--hard") else None
    if sub == "restore":
        staged = inv.has("-S", "--staged")
        if staged and not inv.has("-W", "--worktree"):
            return None
        paths = pathspecs(inv, inv.after or inv.operands)
        if not paths:
            return None
        return Risk(sub, here, paths, inv.value("-s", "--source"), index=staged)
    forced = inv.has("-f", "--force", "--discard-changes")
    if sub == "switch":
        return Risk(sub, here, target=target if target is not None else "HEAD") if forced else None
    paths = inv.after
    if not paths and inv.operands and not inv.has("-b", "-B", "--orphan"):
        if len(inv.operands) > 1:
            # Deleted tracked paths need not exist on disk. A leading valid ref is
            # the source; otherwise every operand is a path, as in git checkout a b.
            source = inv.operands[0]
            is_ref = dynamic(source) or run_git(here, "rev-parse", "--verify", "--quiet", f"{source}^{{tree}}") is not None
            paths = inv.operands[1:] if is_ref else inv.operands
        else:
            paths = [p for p in inv.operands if p.startswith(":") or GLOB.search(p) or (dynamic(p) and not forced) or os.path.exists(os.path.join(here, windows_path(p)))]
    if paths or inv.has("--pathspec-from-file"):
        target = next((p for p in inv.operands if p not in paths), None)
        paths = [expanded for path in paths for expanded in brace_paths(path)]
        # Single file intentionally remains free, even a variable standing for it.
        if len(paths) == 1 and not inv.has("--pathspec-from-file"):
            p = windows_path(paths[0])
            if dynamic(p) or (not p.startswith(":") and not GLOB.search(p) and not os.path.isdir(os.path.join(here, p))):
                return None
        specs = pathspecs(inv, paths)
        if not specs:
            return None
        return Risk(sub, here, specs, target, index=forced or target is not None)
    return Risk(sub, here, target=target if target is not None else "HEAD") if forced else None

def sets_git_env(argv: list[str], shell: str) -> bool:
    """Only persistent assignments affect later commands, not echo arguments."""
    if shell == "powershell":
        return bool(argv and re.match(r"^\$env:GIT_", argv[0], re.IGNORECASE)
                    and REPO_VARIABLE.match(argv[0][5:] + "="))
    bare = bool(argv) and all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word) for word in argv)
    setter = bool(argv) and (argv[0] == "export" or (argv[0] in ("declare", "typeset") and "-x" in argv))
    return (bare or setter) and any(REPO_VARIABLE.match(word) for word in argv)


def classify(command: str, cwd: str | None, shell: str = "bash", depth: int = 0) -> list[Risk]:
    if depth > MAX_DEPTH:
        return []
    risks: list[Risk] = []
    here = cwd
    stack: list[str | None] = []
    prev: str | None = None
    blocks = 0
    groups: list[bool] = []
    last_cd = False
    before_cd = cwd
    # Right side of cd || runs at the old location; the following list uses X.
    resume: tuple[str | None, int] | None = None
    ps_control = False
    git_env = False
    for kind, segment in parse(tokenize(as_shell_text(command), shell)):
        was_cd, last_cd = last_cd, False
        if kind == "open":
            stack.append(here)
        elif kind == "close":
            here = stack.pop() if stack else here
        elif kind == "open-group":
            groups.append(prev in ("and", "or", "pipe") or blocks > 0 or ps_control)
            ps_control = False
        elif kind == "close-group":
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
            if kind == "bg" and was_cd:
                here = None
            if kind in ("sep", "bg") and resume is not None and len(groups) == resume[1]:
                here, resume = resume[0], None
            prev = kind if kind == "and" else None
        elif kind == "cmd" and segment is not None:
            first = segment.argv[0].lower()
            if shell == "powershell":
                ps_control = ps_control or first in ("if", "for", "while", "foreach", "switch")
            else:
                blocks += first in ("if", "while", "until", "for", "case", "select")
                blocks = max(0, blocks - (first in ("fi", "done", "esac")))
            raw = segment.argv
            if shell == "powershell" and len(raw) >= 3 and re.fullmatch(r"\$\w+", raw[0]) and raw[1] == "=":
                raw = raw[2:]
            argv, where, fed = strip_prefix(raw, here)
            # Substitutions run even when the entire simple command is an assignment.
            if shell == "bash" and not git_env:
                for word in raw:
                    for inner in substitutions(word):
                        risks += classify(inner, where, shell, depth + 1)
            git_env = git_env or sets_git_env(raw, shell)
            if not argv:
                prev = None
                continue
            name = command_name(argv[0])
            local_env = any(REPO_VARIABLE.match(word) for word in raw[:len(raw) - len(argv)])
            if name in ("cd", "pushd", "chdir", "set-location", "sl", "push-location"):
                operands = [p for p in argv[1:] if p.lower() not in ("-l", "-p", "-path", "-literalpath", "--", "/d")]
                before_cd = here
                here = resolve_dir(where, operands[0] if operands else None)
                if prev in ("or", "pipe") or segment.piped_in or blocks or ps_control or any(groups):
                    here = None
                last_cd = True
            elif name in ("popd", "pop-location"):
                here, last_cd = None, True
            elif not git_env and not local_env:
                if name == "git":
                    try:
                        risk = classify_git(argv[1:], where, raw, fed)
                    except Exception as exc:  # noqa: BLE001 - Git/pathspec boundary; retain other commands.
                        risk = Risk("git", where, error=exc)
                    if risk is not None:
                        risks.append(risk)
                elif name in SHELLS:
                    inner = shell_command_string(argv)
                    sources = [inner] if inner is not None else segment.herestrings
                    for source in sources:
                        risks += classify(source, where, "bash", depth + 1)
                elif name in ("pwsh", "powershell", "cmd"):
                    for j, flag in enumerate(argv[1:], 1):
                        lower = flag.lower()
                        ps_flag = lower == "-c" or (len(lower) >= 3 and "-command".startswith(lower))
                        if (name == "cmd" and lower in ("/c", "/k", "//c", "//k")) or (name != "cmd" and ps_flag):
                            inner_shell = "powershell" if name != "cmd" else "cmd"
                            rest = argv[j + 1:]
                            if len(rest) == 1:
                                inner = rest[0]
                            else:
                                inner = " ".join('"' + p.replace('"', '`"') + '"' if re.search(r"\s", p) else p for p in rest)
                            risks += classify(inner, where, inner_shell, depth + 1)
                            break
                elif name in ("eval", "invoke-expression", "iex"):
                    risks += classify(" ".join(argv[1:]), where, shell, depth + 1)
            prev = None
    return risks


def git_result(cwd: str, *args: str) -> subprocess.CompletedProcess[str]:
    # No extra clock: the existing hook's 60s timeout is the only time boundary.
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        ["git", "-C", cwd, *args], capture_output=True, text=True,
        encoding="utf-8", errors="surrogateescape", stdin=subprocess.DEVNULL,
        env=env, check=False,
    )


def run_git(cwd: str, *args: str) -> str | None:
    result = git_result(cwd, *args)
    return result.stdout if result.returncode == 0 else None


def status_counts(cwd: str, paths: Sequence[str] = (), index: bool = True, all_files: bool = False) -> dict[str, int]:
    args = ["status", "--porcelain=v1", "-z", "--untracked-files=all" if all_files else "--untracked-files=no"]
    if all_files:
        args.append("--ignored")
    if paths:
        args += ["--", *paths]
    status = run_git(cwd, *args)
    if status is None:
        raise RuntimeError("git status fehlgeschlagen")
    counts = {"tracked": 0, "untracked": 0, "ignored": 0, "dirty": 0}
    entries = iter(status.split("\0"))
    for entry in entries:
        if not entry:
            continue
        code = entry[:2]
        if code[0] in "RC":
            next(entries, None)
        if code in ("??", "!!"):
            counts["untracked" if code == "??" else "ignored"] += 1
        else:
            counts["dirty"] += 1
            # D alone has no unsaved content; AD/MD still lose the staged content.
            x, y = code
            if (index and x not in " D") or y not in " D":
                counts["tracked"] += 1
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
    if run_git(cwd, "rev-parse", "--verify", "--quiet", f"{target}^{{tree}}") is None:
        return 0
    if not paths:
        root = run_git(cwd, "rev-parse", "--show-toplevel")
        if root is None:
            raise RuntimeError("git Wurzel nicht bestimmbar")
        cwd = root.strip()
    limit = ["--", *paths] if paths else []
    others = run_git(cwd, "ls-files", "--others", "--directory", "--full-name", "-z", *limit)
    tree = run_git(cwd, "ls-tree", "-r", "-z", "--name-only", "--full-name", target, *limit)
    if others is None or tree is None:
        raise RuntimeError("git konnte ueberschriebene Dateien nicht bestimmen")
    files = {p.rstrip("/") for p in others.split("\0") if p}
    targets = {p for p in tree.split("\0") if p}
    return overlap_count(files, targets)


def describe(counts: dict[str, int]) -> str:
    labels = {"tracked": "geaenderte versionierte Dateien", "untracked": "unversionierte Dateien", "ignored": "ignorierte Dateien"}
    return ", ".join(f"{counts[k]} {label}" for k, label in labels.items() if counts[k])


def at_stake(risk: Risk) -> tuple[str, str] | None:
    if risk.error is not None:
        raise risk.error
    cwd = risk.cwd
    if risk.sub == "worktree":
        raw_name = risk.paths[0]
        if dynamic(raw_name):
            return None
        target = resolve_dir(cwd, raw_name)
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
        risk.target = target  # Missing refs can be created by an earlier fetch/remote guessing.
    if risk.sub == "clean":
        listing = run_git(cwd, *risk.dry_run)
        if listing is None:
            raise RuntimeError("git clean Probelauf fehlgeschlagen")
        removed = [line for line in listing.splitlines() if line.startswith("Would remove ")]
        if not removed:
            return None
        folders = sum(line.endswith("/") for line in removed)
        return cwd, f"{len(removed) - folders} unversionierte/ignorierte Dateien, {folders} Ordner"
    counts = status_counts(cwd, () if risk.sub == "worktree" else risk.paths, risk.index, risk.sub == "worktree")
    if risk.sub == "worktree" and not risk.force and (counts["dirty"] or counts["untracked"]):
        return None
    text = describe(counts)
    if risk.target and not dynamic(risk.target):
        count = overwritten(cwd, risk.target, risk.paths)
        if count:
            text += (", " if text else "") + f"{count} ueberschriebene unversionierte/ignorierte Dateien"
    return (cwd, text) if text else None


def verwerfen_grund(command: str, cwd: str | None, shell: str = "bash") -> str | None:
    """Return a German loss reason, None for safe/indeterminate; raise on git failure."""
    if shell not in ("bash", "powershell"):
        raise ValueError("Unbekannte Shell")
    if "git" not in command.lower():
        return None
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
