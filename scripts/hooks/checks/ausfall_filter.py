"""Conservative word list used only when a guard itself fails.

Source: scripts/hooks/ausfall_melden.sh (words only, not its shell parser).
No shell grammar, execution or tool knowledge; W13-C3b shares this function.
"""
import re

_WORT = re.compile(r"[\w-]+", re.UNICODE)
# find -delete extends the words from ausfall_melden.sh; no shell grammar here.
_LOESCHEN = {"rm", "unlink", "shred", "del", "erase", "rd", "rmdir", "remove-item", "ri", "-delete"}
_VERWERFEN = {"reset", "clean", "checkout", "switch", "restore", "worktree"}


def json_rohtext(text):
    """Expose words in even malformed JSON, consuming escapes left to right.

    Escaped backslashes and JSON separators become word boundaries; Unicode
    escapes become characters so encoded filter words remain recognizable.
    """
    teile = []
    i = 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            escape = text[i + 1]
            if escape in '\\nrtbf"/':
                teile.append(" ")
                i += 2
                continue
            if escape == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", text[i + 2:i + 6]):
                teile.append(chr(int(text[i + 2:i + 6], 16)))
                i += 6
                continue
        teile.append(text[i])
        i += 1
    return "".join(teile)


def gefaehrlich(text, arten=("loeschen", "stash", "verwerfen")):
    """Return the first matching requested kind, or None (case insensitive).

    Hyphen is part of a word: --rm and prefix-rm are not rm. git and its
    verb need only occur as whole words, not necessarily adjacent.
    """
    lower = text.lower()
    woerter = set(_WORT.findall(lower))
    git = "git" in woerter
    for art in arten:
        if art == "loeschen" and (woerter & _LOESCHEN
                or git and "clean" in woerter or re.search(r"\*\*\*\s*delete file:", lower)):
            return art
        if art == "stash" and git and "stash" in woerter:
            return art
        if art == "verwerfen" and git and woerter & _VERWERFEN:
            return art
    return None
