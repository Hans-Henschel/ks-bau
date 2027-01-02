"""E7h: Stand-Export und Aufraeumen mit einem echten lokalen Git-Commit."""
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import harness_vergleich as hv
from scripts.bench.gobias import gobias_messung as gm
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Git-Commit noetig: Stand-Export, Sperrnamen und Aufraeumen nach Exportfehler pruefen",
    zustaendig="Ticket #3583",
)


def _git(repo, *args):
    # H6: 30 s boundary for tiny local Git fixtures; a hang fails the test.
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs()).stdout


@pytest.fixture
def gitstand(tmp_path, monkeypatch):
    from scripts.bench.pruefreihe2 import pruefgut_bau as pg
    # Undo ONLY the synthetic export boundary in the shared fixture.
    monkeypatch.undo()
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init')
    _git(repo, 'config', 'core.autocrlf', 'false')
    _git(repo, 'config', 'user.email', 'fixture@example.invalid')
    _git(repo, 'config', 'user.name', 'Fixture')
    for name in ('scripts/x.py', 'AGENTS.md', 'sub/CLAUDE.md', '.pi/settings.json',
                 '.opencode/agent/a.md', 'opencode.json', 'config.txt', 'certs/x.pem',
                 'regeln/y.key', 'regeln/gut.md', '.github/workflows/test.yml'):
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'fixture\n')
    _git(repo, 'add', '.')
    _git(repo, 'commit', '-m', 'fixture')
    commit = _git(repo, 'rev-parse', 'HEAD').decode().strip()
    monkeypatch.setattr(pg, 'REPO', repo)
    # Patch only the consumer's module binding; the real subprocess stays callable.
    def run(argv, **kw):
        if argv[:2] in (['git', 'ls-tree'], ['git', 'rev-parse']):
            kw['cwd'] = repo
        kw.pop('creationflags', None)
        return subprocess.run(argv, check=kw.pop('check', False), **kw, **verborgen_kwargs())
    monkeypatch.setattr(hv, 'subprocess', SimpleNamespace(**{**vars(subprocess), 'run': run}))
    basis = tmp_path / 'basis'
    basis.mkdir()
    (basis / 'fremd.txt').write_bytes(b'fremd')
    return repo, commit, basis


def test_arbeitsordner_enthaelt_commit_stand_ohne_harness_konfiguration(gitstand):
    """B2 E7 (2): faengt fehlenden Code und selbstladende Konfiguration.

    Faengt nicht weitere, unbelegte Ladeorte installierter Harness-Versionen.
    Naechster: test_arbeitsordner_enthaelt_eingefrorene_regeln_beider_harnesses kopiert nur Regeln.
    """
    _, commit, basis = gitstand
    with hv._StandCache(basis) as cache:
        stand, meta = cache.hole({'commit': commit})
        ws = basis / 'ws'
        ws.mkdir()
        gm.pr2_richte_arbeitsordner_ein(ws, 'pi', b'rolle', hv._sha(b'rolle'), basis,
                                      eingabestand_ordner=stand)
        assert (ws / 'scripts/x.py').read_bytes() == b'fixture\n'
        for p in ('AGENTS.md', 'sub/CLAUDE.md', '.pi/settings.json', 'opencode.json'):
            assert not (ws / p).exists() and (ws / 'stand_konfig' / p).exists()
        assert (ws / '.github/workflows/test.yml').exists()
        assert meta['stand_commit'] == commit and len(meta['stand_baum']) == 40
        assert meta['stand_dateien'] == 8
    assert not list(basis.glob('ks_e7_stand_*'))


def test_export_laesst_sperrnamen_aus(gitstand, monkeypatch):
    """B2 E7a: faengt Sperrnamen schon vor dem Tar; nicht Geheimnisse mit harmlosen Namen.

    Naechster: test_arbeitsordner_enthaelt_eingefrorene_regeln_beider_harnesses prueft keine Sperrnamen.
    """
    from scripts.bench.pruefreihe2 import pruefgut_bau as pg
    _, commit, basis = gitstand
    real_open = pg.tarfile.open
    seen = []
    def open_tar(path, *a, **kw):
        tf = real_open(path, *a, **kw)
        seen.extend(tf.getnames())
        assert not any(hv._sperrname(n) for n in seen)
        return tf
    monkeypatch.setattr(pg.tarfile, 'open', open_tar)
    with hv._StandCache(basis) as cache:
        stand, meta = cache.hole({'commit': commit})
        assert sorted(meta['export_ausgeschlossen']) == ['certs/x.pem', 'config.txt', 'regeln/y.key']
        assert not any((stand / p).exists() for p in meta['export_ausgeschlossen'])
        assert (stand / 'scripts/x.py').exists()
    assert seen and (basis / 'fremd.txt').read_bytes() == b'fremd'


def test_exportfehler_raeumt_tar_und_teilordner(gitstand, monkeypatch):
    """B2 E7a: faengt liegen gebliebenes Tar und Teilstand; nicht hartes Prozessende.

    Naechster: test_lauf_fehlende_regeln_sperren_vor_start exportiert nicht.
    """
    from scripts.bench.pruefreihe2 import pruefgut_bau as pg
    _, commit, basis = gitstand
    def kaputt(self, path, **kw):
        (Path(path) / 'teil.txt').write_bytes(b'teil')
        raise OSError('Entpacken fehlgeschlagen')
    monkeypatch.setattr(pg.tarfile.TarFile, 'extractall', kaputt)
    with pytest.raises(OSError, match='Entpacken'), hv._StandCache(basis) as cache:
        cache.hole({'commit': commit})
    assert list(basis.iterdir()) == [basis / 'fremd.txt']
