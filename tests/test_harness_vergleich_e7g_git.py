"""E7g git regression: frozen rules read commit blobs, not the worktree."""
import subprocess

import pytest

from scripts import harness_vergleich as hv
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(warum_nicht_leichter="Real git repo needed: reads frozen blobs of the input commit with export-ignore/export-subst attributes", zustaendig="Ticket #3583")
REGEL_LESER = hv._eingefrorene_regeln


def test_eingefrorene_regeln_liest_commit_blobs_nicht_arbeitsbaum(tmp_path, monkeypatch):
    """Catch today's files and archive filters; not unavailable historical objects."""
    repo = tmp_path / 'repo'
    repo.mkdir()

    def git(*args):
        # Test-only generous hang guard, not a model lifetime or polling deadline.
        return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs()).stdout

    git('init', '-q')
    rules = repo / 'regeln'
    rules.mkdir()
    frozen = b'unchanged\r\n$Format:%H$\n\x00'
    (rules / 'rule.md').write_bytes(frozen)
    (repo / '.gitattributes').write_text('regeln/* -text export-ignore export-subst\n')
    git('add', '.')
    git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'core.hooksPath=empty-hooks', 'commit', '-qm', 'fixture')
    commit = git('rev-parse', 'HEAD').decode().strip()
    (rules / 'rule.md').write_bytes(b'today')
    monkeypatch.setattr(hv, '__file__', str(repo / 'scripts' / 'harness_vergleich.py'))
    assert REGEL_LESER({'commit': commit}) == {'regeln/rule.md': frozen}
    with pytest.raises(ValueError, match='Eingabe-Commit'):
        REGEL_LESER({})
    with pytest.raises(ValueError, match='Eingabe-Commit|regeln/'):
        REGEL_LESER({'commit': 'f' * 40})
