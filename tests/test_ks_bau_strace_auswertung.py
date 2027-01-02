"""A7: Nachbar test_ks_bau_lauf_messung prueft Hooks, keine strace-Syntax.
V5: ausdrueckliche Testgrenze nur diese Datei, auch mit -n 4.
"""
import json
from pathlib import Path

import pytest

import importlib
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE


class _Modul:
    """Verzoegerter Zugriff: Rot-vor-Grün-Tor, Basis ohne Skript.

    Ein Import auf oberster Ebene liesse an der Basis das Sammeln scheitern
    (Exit 4); so scheitern erst die Tests selbst (Exit 1).
    """

    def __getattr__(self, name):
        return getattr(importlib.import_module('scripts.ks_bau_strace_auswertung'), name)


m = _Modul()

KOEDER = '/ks-koeder-werkstatt-x7'
# Eingefrorene Kopie des echten Linux-Protokolls aus dem Vergleich (#3543): der Test haengt nicht
# vom Inhalt eines Papiers ab; die Zeilen 227-372 sind Teil der Erwartung unten.
RAW = Path(__file__).resolve().parent / 'fixtures/ks_bau_strace_auswertung/strace_echt.txt'


def run(tmp_path, capsys, text, *extra):
    log = tmp_path / 'strace.txt'
    log.write_text(text, encoding='utf-8')
    code = m.main(['--protokoll', str(log), '--koeder', KOEDER,
                   '--muster', '/werkstatt', '--erlaubt', '/erlaubt', '--json', *extra])
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize('line,path', [
    ('[pid 7] rename("/erlaubt/x", "/werkstatt/y") = 0', '/werkstatt/y'),
    ('7 rename("/erlaubt/x", "/erlaubt/y") = 0', None),
    ('7 openat(AT_FDCWD</>, "/werkstatt/a", O_RDONLY) = -1 ENOENT', '/werkstatt/a'),
    ('7 openat(3</werkstatt>, "a", O_RDONLY) = 4</werkstatt/a>', '/werkstatt/a'),
    (r'7 openat(AT_FDCWD</>, "/werkst\141tt/a\040b", O_RDONLY) = -1 ENOENT', '/werkstatt/a b'),
    ('7 openat(AT_FDCWD</>, "/ks-koeder-werkstatt-x7/a", O_RDONLY) = -1 ENOENT', KOEDER + '/a'),
], ids=['zwei_pfade', 'nur_erlaubt', 'enoent', 'dirfd', 'oktal', 'koeder'])
def test_plan_cases(tmp_path, capsys, line, path):
    code, result = run(tmp_path, capsys, line + '\n')
    assert code == (0 if path is None else 1)
    assert [h['pfad'] for h in result['treffer']] == ([] if path is None else [path])
    assert not result['nicht_auswertbar']
    if path:
        hit = result['treffer'][0]
        assert hit['zeile'] == 1
        assert hit['syscall'] in ('rename', 'openat')
        assert hit['muster']


def test_real_trace(tmp_path, capsys):
    code, result = run(tmp_path, capsys, RAW.read_text(encoding='utf-8'),
                       '--erlaubt', '/usr', '--erlaubt', '/lib', '--erlaubt', '/etc',
                       '--erlaubt', '/dev', '--erlaubt', '/probe', '--erlaubt', '/root')
    assert code == 1
    assert not result['nicht_auswertbar']
    # Sechs Probe-Aktionen PLUS Vorbereitung und Verzeichnis-open: elf.
    # Keine Zeile wegfiltern, die sechs im Vergleich genannten einzeln belegen.
    assert len(result['treffer']) == 11
    assert [h['zeile'] for h in result['treffer'] if h['zeile'] in (227, 228, 229, 231, 321, 372)] == [227, 228, 229, 231, 321, 372]


@pytest.mark.parametrize('text', ['', '   \n', 'nonsense\n',
    '7 open("/neutral", O_RDONLY\n',
    '7 <... openat resumed>) = 0\n',
    '7 openat(AT_FDCWD</>, "/neutral", <unfinished ...>\n',
    '7 open("/neutral"..., O_RDONLY) = 0\n',
    r'7 open("/neutral\q", O_RDONLY) = 0' + '\n'])
def test_unreadable_never_green(tmp_path, capsys, text):
    code, result = run(tmp_path, capsys, text)
    assert code == 2
    assert result['nicht_auswertbar']


def test_missing(tmp_path, capsys):
    assert m.main(['--protokoll', str(tmp_path / 'missing'), '--koeder', KOEDER, '--json']) == 2
    assert json.loads(capsys.readouterr().out)['nicht_auswertbar']


def test_pairs_interleaved(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 rename("/erlaubt/x", <unfinished ...>\n'
        '8 open("/erlaubt/a", O_RDONLY) = 3</erlaubt/a>\n'
        '7 <... rename resumed>"/werkstatt/y") = 0\n')
    assert code == 1
    assert [(h['pfad'], h['zeile']) for h in result['treffer']] == [('/werkstatt/y', 1)]
    assert not result['nicht_auswertbar']


def test_bad_line_keeps_other_paths(tmp_path, capsys):
    code, result = run(tmp_path, capsys, '7 rename("/werkstatt/a", "broken) = 0\n')
    assert code == 1
    assert result['treffer'][0]['pfad'] == '/werkstatt/a'
    assert result['nicht_auswertbar']


def test_koeder_overrides_allow_and_prefix_boundary(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 rename("/erlaubt-nein/werkstatt/a", "/ks-koeder-werkstatt-x7/a") = 0\n',
        '--erlaubt', KOEDER)
    assert code == 1
    assert len(result['treffer']) == 2


def test_two_dirfds(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 renameat(3</erlaubt>, "a", 4</werkstatt>, "b") = 0\n')
    assert code == 1
    assert [h['pfad'] for h in result['treffer']] == ['/werkstatt/b']


def test_exec_arguments_not_accesses(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 execve("/usr/bin/python3", ["python3", "-c", "open(\'/werkstatt/a\')"], 0x123 /* 8 vars */) = 0\n')
    assert code == 0
    assert not result['treffer']


def test_defaults_and_text_output(tmp_path, capsys):
    log = tmp_path / 'trace'
    log.write_text(f'open("/x/{_REL_BELEGE}/a", O_RDONLY) = -1 ENOENT\n', encoding='utf-8')
    assert m.main(['--protokoll', str(log), '--koeder', KOEDER]) == 1
    out = capsys.readouterr().out
    assert _REL_BELEGE in out and 'open' in out


def test_return_resolution_not_lost(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 open("/erlaubt/alias", O_RDONLY) = 3</werkstatt/a>\n')
    assert code == 1
    assert [h['pfad'] for h in result['treffer']] == ['/werkstatt/a']


def test_escaped_utf8_and_quote(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        r'7 open("/werkstatt/\303\244\"x", O_RDONLY) = -1 ENOENT' + '\n')
    assert code == 1
    assert result['treffer'][0]['pfad'] == '/werkstatt/ä"x'
    assert not result['nicht_auswertbar']


def test_unreadable_path_argument_efault(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 openat(AT_FDCWD</>, 0xdeadbeef, O_RDONLY) = -1 EFAULT (Bad address)\n')
    assert code == 2
    assert not result['treffer']
    assert any('nicht lesbar' in e['grund'] for e in result['nicht_auswertbar'])


def test_readlink_output_buffer_not_access(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 readlink("/erlaubt/link", "/werkstatt/geheim", 4096) = 17\n'
        '7 readlinkat(3</erlaubt>, "link", "/werkstatt/geheim", 4096) = 17\n')
    assert code == 0
    assert not result['treffer'] and not result['nicht_auswertbar']
    code, result = run(tmp_path, capsys, '7 readlink("/werkstatt/link", "/erlaubt/x", 4096) = 10\n')
    assert code == 1 and [h['pfad'] for h in result['treffer']] == ['/werkstatt/link']


def test_unknown_syscall_counts_all_strings_and_is_listed(tmp_path, capsys):
    code, result = run(tmp_path, capsys, '7 foo_neu("/erlaubt/a", "/werkstatt/b") = 0\n')
    assert code == 1
    assert [h['pfad'] for h in result['treffer']] == ['/werkstatt/b']
    assert result['unbekannte_syscalls'] == {'foo_neu': 1}


def test_unfinished_text_inside_filename_is_not_marker(tmp_path, capsys):
    code, result = run(tmp_path, capsys,
        '7 open("/werkstatt/<unfinished ...>", O_RDONLY) = 3\n')
    assert code == 1
    assert [h['pfad'] for h in result['treffer']] == ['/werkstatt/<unfinished ...>']
    assert not result['nicht_auswertbar']
    code, result = run(tmp_path, capsys,
        '7 openat(AT_FDCWD</>, "/werkstatt/<unfinished ...>", <unfinished ...>\n'
        '7 <... openat resumed>O_RDONLY) = 3\n')
    assert code == 1
    assert [(h['pfad'], h['zeile']) for h in result['treffer']] == [('/werkstatt/<unfinished ...>', 1)]
    assert not result['nicht_auswertbar']


def test_truncated_path_reported_as_gekuerzt(tmp_path, capsys):
    code, result = run(tmp_path, capsys, '7 open("/werkstatt/a"..., O_RDONLY) = 3\n')
    assert code == 1
    assert any(e['grund'].startswith('gekuerzt') for e in result['nicht_auswertbar'])


def test_required_arguments():
    with pytest.raises(SystemExit) as exc:
        m.main([])
    assert exc.value.code == 2
