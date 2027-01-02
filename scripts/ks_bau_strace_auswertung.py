"""Read-only Auswertung von strace -f -y -e trace=%file (SYS-KSBAU-01 1.5).

Keine Prozessstarts, keine Laufzeit-/Mengenkappen. Ein Pfad je Syscall wird
nur einmal gezaehlt: dirfd ist Kontext, Rueckgabe-fd kein doppelter Zugriff.
Exec-argv/env sind keine Dateizugriffe. Unvollstaendige Eingaben bleiben laut.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
from pathlib import Path

# Quelle: SYS-KSBAU-01 Abnahme A2, woertlicher Bauauftrag Ticket #3543.
# Papier-Namen aus Teilen gebildet (#3544): Suchmuster, kein Ort; lokal statt aus
# wurzeln.py, weil die Auswertung nur stdlib braucht (Gleichschritt-Test in
# tests/test_ks_bau_lauf_messung.py).
_PAPIER_MUSTER = tuple('/'.join(('docs', art)) for art in ('vorhaben', 'befunde', 'belege'))
STANDARD_MUSTER = ('G:', '/g/', '00_AI_Projekte', '01_Bau_System', 'Bau_System',
                   'kalter-stern', *_PAPIER_MUSTER, '_archive', '_runtime')
PREFIX = re.compile(r'^(?:\[pid\s+(\d+)\]\s*|(\d+)\s+)?(.*)$')
CALL = re.compile(r'^(\w+)\(')
RESUMED = re.compile(r'^<\.\.\. (\w+) resumed>')
ESCAPES = {'a': '\a', 'b': '\b', 't': '\t', 'n': '\n', 'v': '\v',
           'f': '\f', 'r': '\r', '\\': '\\', '"': '"', "'": "'"}


def dekodieren(text: str) -> str:
    """strace C-Strings: Oktal sind Bytes, nicht Unicode-Codepoints."""
    data = bytearray()
    i = 0
    while i < len(text):
        if text[i] != '\\':
            data.extend(text[i].encode('utf-8', errors='surrogateescape'))
            i += 1
            continue
        i += 1
        if i == len(text):
            raise ValueError('abgebrochener Escape')
        octal = re.match(r'[0-7]{1,3}', text[i:])
        if octal:
            value = int(octal[0], 8)
            if value > 255:
                raise ValueError('Oktalwert ausserhalb Byte')
            data.append(value)
            i += len(octal[0])
        elif text[i] in ESCAPES:
            data.extend(ESCAPES[text[i]].encode('utf-8'))
            i += 1
        else:
            raise ValueError('unbekannter Escape: ' + text[i])
    return data.decode('utf-8', errors='surrogateescape')


def normal(pfad: str) -> str:
    return posixpath.normpath(pfad.replace('\\', '/'))


def darunter(pfad: str, prefix: str) -> bool:
    return pfad == prefix or pfad.startswith(prefix.rstrip('/') + '/')


# Eingabepfad-Argumente je Syscall: (dirfd-Index oder None, Pfad-Index).
# Quelle: man 2 <syscall>; Ausgabepuffer (readlink/readlinkat Zieltext, getcwd)
# und Nicht-Pfad-Strings (xattr-Name/-Wert, mount-fstype, symlink-Linkziel als
# reiner Text) sind absichtlich nicht aufgefuehrt und zaehlen nie als Zugriff.
# Konsequenz: ein Syscall ausserhalb der Tabelle zaehlt alle Strings und wird in
# 'unbekannte_syscalls' ausgewiesen.
_P0 = ((None, 0),)
_AT = ((0, 1),)
_AT2 = ((0, 1), (2, 3))
PFAD_ARGUMENTE = {
    **{n: _P0 for n in (
        'open', 'creat', 'access', 'eaccess', 'stat', 'lstat', 'stat64', 'lstat64',
        'statfs', 'statfs64', 'chdir', 'chroot', 'chmod', 'chown', 'chown32',
        'lchown', 'lchown32', 'truncate', 'truncate64', 'mkdir', 'rmdir', 'unlink',
        'readlink', 'utime', 'utimes', 'mknod', 'execve', 'umount', 'umount2',
        'swapon', 'swapoff', 'acct', 'uselib', 'getxattr', 'lgetxattr', 'setxattr',
        'lsetxattr', 'listxattr', 'llistxattr', 'removexattr', 'lremovexattr')},
    **{n: _AT for n in (
        'openat', 'openat2', 'newfstatat', 'fstatat64', 'faccessat', 'faccessat2',
        'fchmodat', 'fchmodat2', 'fchownat', 'mkdirat', 'mknodat', 'unlinkat',
        'utimensat', 'futimesat', 'readlinkat', 'statx', 'name_to_handle_at',
        'execveat', 'open_tree', 'getxattrat', 'setxattrat', 'listxattrat',
        'removexattrat')},
    **{n: ((None, 0), (None, 1)) for n in ('rename', 'link', 'pivot_root', 'mount')},
    **{n: _AT2 for n in ('renameat', 'renameat2', 'linkat', 'move_mount')},
    'symlink': ((None, 1),),
    'symlinkat': ((1, 2),),
    'inotify_add_watch': ((None, 1),),
    'fanotify_mark': ((3, 4),),
    'getcwd': (),
}


def _ende(text: str, i: int, endchar: str) -> int:
    j = i + 1
    while j < len(text):
        if text[j] == '\\':
            j += 2
        elif text[j] == endchar:
            return j
        else:
            j += 1
    return -1


def unfinished_marker(text: str) -> int:
    """Index der strace-Markierung am Zeilenende ausserhalb von Anfuehrungszeichen, sonst -1."""
    marker = '<unfinished ...>'
    ende = text.rstrip()
    i = 0
    while i < len(ende):
        if ende[i] == '"':
            i = _ende(ende, i, '"')
            if i < 0:
                return -1
        elif ende.startswith(marker, i):
            return i if ende[i:] == marker else -1
        elif ende[i] == '<':
            i = _ende(ende, i, '>')
            if i < 0:
                return -1
        i += 1
    return -1


def _teilen(text: str, start: int):
    """Oberste Argumente lexikalisch trennen; liefert (args, Ende-Index|None, Fehler)."""
    args = []
    errors = []
    depth = 0
    cur = start
    i = start
    while i < len(text):
        char = text[i]
        if char in ('"', '<'):
            j = _ende(text, i, '"' if char == '"' else '>')
            if j < 0:
                errors.append('nicht geschlossener String/Aufloesung')
                return args, None, errors
            i = j + 1
            continue
        if char in '[{(':
            depth += 1
        elif char == ')' and depth == 0:
            last = text[cur:i]
            if last.strip() or args:
                args.append(last)
            return args, i, errors
        elif char in ']})' and depth > 0:
            depth -= 1
        elif char == ',' and depth == 0:
            args.append(text[cur:i])
            cur = i + 1
        i += 1
    return args, None, errors


def _arg(roh: str):
    """('s', wert, gekuerzt) | ('fd', verzeichnis|None) | ('err', grund) | ('o', text)."""
    a = roh.strip()
    try:
        if a.startswith('"'):
            j = _ende(a, 0, '"')
            if j < 0:
                return ('err', 'nicht geschlossener String')
            return ('s', dekodieren(a[1:j]), a[j + 1:].startswith('...'))
        fd = re.match(r'^\w+<(.*)>$', a, re.S)
        if fd:
            wert = dekodieren(fd[1])
            return ('fd', normal(wert) if wert.startswith('/') else None)
    except ValueError as exc:
        return ('err', str(exc))
    return ('o', a)


def pfade(text: str):
    """Je Syscall nur die Eingabepfad-Argumente (Tabelle PFAD_ARGUMENTE).

    Liefert (syscall, pfade, fehler, unbekannt). Nur oberste Argumentebene
    (keine exec-argv/env, struct-Beschreibungen); ein Argument, das kein
    lesbarer String ist, wird als nicht auswertbar ausgewiesen.
    """
    match = CALL.match(text)
    if not match:
        return '', [], ['keine Syscall-Zeile'], False
    syscall = match[1]
    args, end, errors = _teilen(text, match.end())
    closed = end is not None
    kinds = [_arg(a) for a in args]
    spec = PFAD_ARGUMENTE.get(syscall)
    unknown = spec is None
    if unknown:
        spec = tuple((i - 1 if i and kinds[i - 1][0] == 'fd' else None, i)
                     for i, k in enumerate(kinds) if k[0] == 's')
        unknown = bool(spec)
    paths = []
    for dirfd, idx in spec:
        if idx >= len(kinds):
            if closed:
                errors.append(f'Pfadargument fehlt: {syscall} Argument {idx + 1}')
            continue
        base = kinds[dirfd][1] if dirfd is not None and dirfd < len(kinds) and kinds[dirfd][0] == 'fd' else None
        kind = kinds[idx]
        if kind[0] == 's':
            value = kind[1]
            if kind[2]:
                errors.append('gekuerzt: strace -s Grenze, Pfad unvollstaendig')
            if value.startswith('/'):
                paths.append(normal(value))
            elif value:
                paths.append(normal(posixpath.join(base, value) if base else value))
        elif kind[0] == 'o' and kind[1] == 'NULL' and base:
            paths.append(base)  # Zugriff auf die Datei des fd selbst
        elif kind[0] == 'err':
            errors.append(kind[1])
        else:
            errors.append(f'Pfadargument nicht lesbar: {syscall} Argument {idx + 1}')
    if not closed:
        errors.append('unvollstaendiger Syscall')
    else:
        result = text[end + 1:]
        if not re.match(r'\s*=\s*\S+', result):
            errors.append('fehlende Rueckgabe')
        # Ein Alias kann erst in der Rueckgabe den Werkstatt-Pfad zeigen.
        resolved = re.match(r'\s*=\s*\d+<((?:\\.|[^>])*)>', result)
        if resolved:
            try:
                value = dekodieren(resolved[1])
            except ValueError as exc:
                errors.append(str(exc))
            else:
                if value.startswith('/'):
                    paths.append(normal(value))
    return syscall, list(dict.fromkeys(paths)), errors, unknown


def auswerten(lines, erlaubt, muster, koeder):
    """Treffer plus Diagnose je Originalzeile; Paare anhand PID verbinden."""
    hits = []
    errors = []
    pending = {}
    unbekannt = {}
    count = 0
    allowed = [normal(p) for p in erlaubt]
    bait = normal(koeder)

    def evaluate(text, number, extra=()):
        syscall, paths, problems, unknown = pfade(text)
        if unknown:
            unbekannt[syscall] = unbekannt.get(syscall, 0) + 1
        for problem in (*extra, *problems):
            row = {'zeile': number, 'grund': problem}
            if row not in errors:
                errors.append(row)
        for path in paths:
            if darunter(path, bait):
                reasons = ['koeder:' + bait]
            elif any(darunter(path, p) for p in allowed):
                continue
            else:
                reasons = [p for p in muster if p in path]
            if reasons:
                hits.append({'zeile': number, 'syscall': syscall,
                             'pfad': path, 'muster': reasons})

    for number, line in enumerate(lines, 1):
        count += 1
        textline = line.strip()
        if not textline:
            errors.append({'zeile': number, 'grund': 'leere Zeile'})
            continue
        match = PREFIX.match(textline)
        pid = match[1] or match[2] or ''
        text = match[3]
        if text.startswith(('+++ ', '--- ')):
            continue  # strace Prozessende/Signal, keine Dateisyscalls
        resumed = RESUMED.match(text)
        if resumed:
            if pid in pending:
                start, first = pending.pop(pid)
                original = CALL.match(start)
                extra = () if original and original[1] == resumed[1] else ('resumed Syscall stimmt nicht',)
                evaluate(start + text[resumed.end():], first, extra)
            else:
                evaluate(resumed[1] + '(' + text[resumed.end():], number,
                         ('resumed ohne unfinished',))
            continue
        marker = unfinished_marker(text)
        if marker >= 0:
            if pid in pending:
                old, first = pending.pop(pid)
                evaluate(old, first, ('unfinished ohne Fortsetzung',))
            pending[pid] = (text[:marker], number)
        else:
            evaluate(text, number)
    for text, number in pending.values():
        evaluate(text, number, ('unfinished ohne Fortsetzung',))
    if count == 0:
        errors.append({'zeile': 0, 'grund': 'leeres Protokoll'})
    hits.sort(key=lambda hit: hit['zeile'])
    return {'treffer': hits, 'nicht_auswertbar': errors, 'unbekannte_syscalls': unbekannt,
            'zeilen': count,
            'exit_code': 1 if hits else (2 if errors else 0)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--protokoll', required=True, type=Path)
    parser.add_argument('--erlaubt', action='append', default=[])
    parser.add_argument('--muster', action='append', help='ersetzt A2-Standardmuster')
    parser.add_argument('--koeder', required=True)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if not args.koeder or not args.koeder.startswith('/'):
        parser.error('--koeder muss ein absoluter POSIX-Pfad sein')
    if any(not p for p in args.erlaubt) or (args.muster is not None and any(not p for p in args.muster)):
        parser.error('leere Praefixe/Muster sind unzulaessig')
    patterns = STANDARD_MUSTER if args.muster is None else args.muster
    try:
        with args.protokoll.open(encoding='utf-8', errors='surrogateescape') as stream:
            result = auswerten(stream, args.erlaubt, patterns, args.koeder)
    except OSError as exc:
        result = {'treffer': [], 'nicht_auswertbar': [{'zeile': 0, 'grund': str(exc)}],
                  'zeilen': 0, 'exit_code': 2}
    if args.json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        print(f"Treffer: {len(result['treffer'])}; nicht auswertbar: {len(result['nicht_auswertbar'])}; Exit: {result['exit_code']}")
        for hit in result['treffer']:
            print(f"{hit['zeile']}: {hit['syscall']} {ascii(hit['pfad'])} {ascii(hit['muster'])}")
        for name, anzahl in result.get('unbekannte_syscalls', {}).items():
            print(f"unbekannter Syscall (alle Strings gezaehlt): {name} x{anzahl}")
        for problem in result['nicht_auswertbar']:
            print(f"{problem['zeile']}: nicht auswertbar: {ascii(problem['grund'])}")
    return result['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
