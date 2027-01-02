"""W11.3.4 (7)/(8): echte Prozesskonkurrenz, nur temporaere Ablage.

V1-Abweichung: nur getrennte Prozesse belegen die OS-Schloss-Grenze.
Zeitgrenzen: 120 s je Kind als Haenger-Schutz, keine Leistungszusage.
"""
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ablage_zustand as az  # noqa: E402
import herzschlag as hz  # noqa: E402
import pruefer_rotation as rot  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='echte konkurrierende Prozesse und gehaltenes OS-Schloss',
    zustaendig='ticket-3119',
)


def _schreiber(ordner, weg, nummer, bereit, start):
    os.environ[az.ORDNER_ENV] = ordner
    bereit.put(nummer)
    assert start.wait(120), 'Startsignal fehlt'
    for i in range(500):
        zeile = {'schreiber': nummer, 'lauf': i}
        if weg == 'herzschlag':
            hz._protokoll_schreiben(zeile)
        else:
            assert az.anhaengen('probe.jsonl', zeile)


@pytest.mark.parametrize('weg', ['anhaengen', 'herzschlag'])
@pytest.mark.parametrize('anzahl', [2, 4])
@pytest.mark.parametrize('wiederholung', range(3))
def test_w11_parallel_verlustfrei(tmp_path, monkeypatch, weg, anzahl, wiederholung):
    tmp_path = tmp_path / 'ablage_zustand'
    tmp_path.mkdir()
    monkeypatch.setenv(az.ORDNER_ENV, str(tmp_path))
    ctx = multiprocessing.get_context('spawn')
    bereit, start = ctx.Queue(), ctx.Event()
    kinder = [ctx.Process(target=_schreiber, args=(str(tmp_path), weg, n, bereit, start))
              for n in range(anzahl)]
    try:
        for kind in kinder:
            kind.start()
        assert {bereit.get(timeout=120) for _ in kinder} == set(range(anzahl))
        start.set()
        for kind in kinder:
            kind.join(120)
            assert kind.exitcode == 0
        name = hz.PROTOKOLL_NAME if weg == 'herzschlag' else 'probe.jsonl'
        zeilen = [json.loads(z) for z in (tmp_path / name).read_bytes().splitlines()]
        assert len(zeilen) == anzahl * 500
        for n in range(anzahl):
            assert sorted(z['lauf'] for z in zeilen if z['schreiber'] == n) == list(range(500))
    finally:
        start.set()
        for kind in kinder:
            if kind.is_alive():
                kind.terminate()
            if kind.pid is not None:
                kind.join(120)
                kind.close()
        bereit.close()
        bereit.join_thread()


def _halten(ziel, bereit, ende):
    with rot._Schloss(ziel) as schloss:
        assert schloss.hat
        bereit.set()
        assert ende.wait(120), 'Freigabe fehlt'


def test_w11_schlosskonflikt_alle_wege(tmp_path, monkeypatch, capsys):
    from test_absender_vormerkung_hook import hook, lauf
    tmp_path = tmp_path / 'ablage_zustand'
    tmp_path.mkdir()
    monkeypatch.setenv(az.ORDNER_ENV, str(tmp_path))
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 'test-w11')
    # Ein Schloss auf demselben Namen prueft alle drei echten Aufrufer.
    monkeypatch.setattr(hz, 'PROTOKOLL_NAME', 'probe.jsonl')
    monkeypatch.setattr(hook, 'PROTOKOLL_NAME', 'probe.jsonl')
    original = az.anhaengen
    def kurz(name, zeile, melder=None, timeout=None):
        return original(name, zeile, melder, timeout=0.01)
    monkeypatch.setattr(az, 'anhaengen', kurz)
    ziel = tmp_path / 'probe.jsonl'
    ziel.write_bytes(b'{"alt": 1}\n')
    ctx = multiprocessing.get_context('spawn')
    bereit, ende = ctx.Event(), ctx.Event()
    kind = ctx.Process(target=_halten, args=(str(ziel), bereit, ende))
    try:
        kind.start()
        assert bereit.wait(120)
        meldungen = []
        assert not az.anhaengen('probe.jsonl', {'neu': 1}, meldungen.append)
        assert len(meldungen) == 1
        with pytest.raises(hz.HerzschlagFehler, match='Protokoll nicht geschrieben:'):
            hz._protokoll_schreiben({'neu': 2})
        assert lauf(monkeypatch, tmp_path, 'gh issue comment 1 --body ja') == [('1', 'ja')]
        assert 'vormerkung_fehler:' in capsys.readouterr().err
        assert ziel.read_bytes() == b'{"alt": 1}\n'
    finally:
        ende.set()
        kind.join(120)
        if kind.is_alive():
            kind.terminate()
            kind.join(120)
        assert kind.exitcode == 0
        kind.close()


def test_w11_heilung_ascii_und_messung(tmp_path, monkeypatch):
    tmp_path = tmp_path / 'ablage_zustand'
    tmp_path.mkdir()
    monkeypatch.setenv(az.ORDNER_ENV, str(tmp_path))
    ziel = tmp_path / hz.PROTOKOLL_NAME
    ziel.write_bytes(b'{"alt": 1}')
    hz._protokoll_schreiben({'text': '\u00e4'})
    assert ziel.read_bytes() == (b'{"alt": 1}' + os.linesep.encode() +
                                 b'{"text": "\\u00e4"}' + os.linesep.encode())
    start = time.perf_counter()
    for i in range(1000):
        assert az.anhaengen(hz.PROTOKOLL_NAME, {'lauf': i})
    print('W11 ein Handle mit Zeilenende-Pruefung: %.3f ms/Zeile' %
          ((time.perf_counter() - start) * 1000 / 1000))


def test_w11_fehler_und_werfender_melder(tmp_path, monkeypatch):
    ordner = tmp_path / 'ablage_zustand'
    ordner.mkdir()
    blockiert = ordner / 'datei'
    blockiert.write_text('kein Ordner', encoding='utf-8')
    monkeypatch.setenv(az.ORDNER_ENV, str(blockiert))
    meldungen = []
    assert az.anhaengen('x.jsonl', {}, meldungen.append) is False
    assert len(meldungen) == 1
    def kaputt(text):
        raise OSError('Melder kaputt')
    assert az.anhaengen('x.jsonl', {}, kaputt) is False
