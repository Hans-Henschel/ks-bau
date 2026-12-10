"""W4 Speichervertrag: echte Ablage, injizierte Uhr, Platzhalter statt Kennungen."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

import pytest

# Projekt-Muster: conftest stellt sys.path am Sitzungsende wieder her.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import absender_vormerkung as av  # noqa: E402
import ablage_zustand as az  # noqa: E402


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'test-sitzung-a')
    monkeypatch.setattr(av.time, 'time', lambda: 1000.)
    return tmp_path / 'ablage_zustand' / av.DATEI


def test_fingerabdruck_enger_angleich():
    assert av.fingerabdruck('ä\r\nb\r\n \t') == av.fingerabdruck('ä\nb')
    assert av.fingerabdruck('ä\rb') == av.fingerabdruck('ä\nb')
    assert len(av.fingerabdruck('x')) == 64
    for anders in ['X', ' x', 'x  y', 'x \ny']:
        assert av.fingerabdruck(anders) != av.fingerabdruck('x y')
    assert av.fingerabdruck('x \ny') != av.fingerabdruck('x\ny')


def test_ohne_variable_oder_leerer_text_schreibt_nichts(ablage, monkeypatch, capsys):
    assert not av.vormerken('3119', '')
    monkeypatch.delenv(av.SESSION_ENV)
    assert not av.vormerken('3119', 'x')
    assert not ablage.exists()
    assert capsys.readouterr().err == ''


def test_rechenprobe_zeitnaechster_zuerst(ablage, monkeypatch):
    monkeypatch.setattr(av.time, 'time', lambda: 0.)
    assert av.vormerken('3119', 'x')
    monkeypatch.setattr(av.time, 'time', lambda: 500.)
    assert av.vormerken('3119', 'x')
    assert [e['zeit'] for e in next(iter(az.lies(av.DATEI).values()))] == [0, 500]
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 501)
    assert [e['zeit'] for e in next(iter(az.lies(av.DATEI).values()))] == [0]
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 1)
    assert az.lies(av.DATEI) == {}
    assert not av.verbrauche('3119', 'x', 'test-sitzung-a', 1)


def test_zwei_sitzungen_gleicher_text(ablage, monkeypatch):
    assert av.vormerken('3119', 'x')
    vorher = az.lies(av.DATEI)
    monkeypatch.setenv(av.SESSION_ENV, 'test-sitzung-b')
    assert av.vormerken('3119', 'x')
    assert all(az.lies(av.DATEI)[k] == v for k, v in vorher.items())
    assert not av.verbrauche('3119', 'x', 'test-sitzung-c', 1000)
    assert av.verbrauche('3119', 'x', 'test-sitzung-b', 1000)
    assert az.lies(av.DATEI) == vorher
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 1000)


@pytest.mark.parametrize('delta, erwartet', [(-121, False), (-120, True), (600, True), (601, False)])
def test_zeitfenster(ablage, delta, erwartet):
    assert av.vormerken('3119', 'x')
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 1000 + delta) is erwartet
    assert bool(az.lies(av.DATEI)) is not erwartet


def test_gleichstand_fruehere_zeit(ablage, monkeypatch):
    assert av.vormerken('3119', 'x')
    monkeypatch.setattr(av.time, 'time', lambda: 1100.)
    assert av.vormerken('3119', 'x')
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 1050)
    assert next(iter(az.lies(av.DATEI).values())) == [{'zeit': 1100}]


def test_verfall_beim_lesen_und_schreiben(ablage, monkeypatch):
    assert av.vormerken('3119', 'x')
    monkeypatch.setattr(av.time, 'time', lambda: 1000 + av.VERFALL_S + 1)
    assert not av.verbrauche('3119', 'x', 'test-sitzung-a', 1001)
    assert az.lies(av.DATEI) == {}
    assert av.vormerken('3119', 'y')
    monkeypatch.setattr(av.time, 'time', lambda: 1000 + 2 * av.VERFALL_S + 2)
    assert av.vormerken('3119', 'z')
    assert len(az.lies(av.DATEI)) == 1
    assert av.fingerabdruck('z') in next(iter(az.lies(av.DATEI)))


def test_kaputte_ablage_laut(ablage, capsys):
    ablage.parent.mkdir()
    ablage.write_text('{kaputt', encoding='utf-8')
    assert not av.vormerken('3119', 'x')
    assert capsys.readouterr().err.count('\n') == 1
    with pytest.raises(av.VormerkungFehler):
        av.verbrauche('3119', 'x', 'test-sitzung-a', 1000)
    assert ablage.read_text(encoding='utf-8') == '{kaputt'


def test_nicht_schreibbare_ablage(ablage, monkeypatch, capsys, tmp_path):
    datei = tmp_path / 'ablage_zustand' / 'kein_ordner'
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text('belegt', encoding='utf-8')
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(datei))
    assert not av.vormerken('3119', 'x')
    assert capsys.readouterr().err.count('\n') == 1


def test_trocken_verbraucht_und_schreibt_nicht(ablage):
    assert av.vormerken('3119', 'x')
    vorher = ablage.read_bytes()
    assert av.verbrauche('3119', 'x', 'test-sitzung-a', 1000, trocken=True)
    assert ablage.read_bytes() == vorher


def test_r4_ohne_treffer_kein_dateiaustausch(ablage, monkeypatch):
    assert av.vormerken('3119', 'x')
    vorher = ablage.read_bytes()

    def schreiben_verboten(*args, **kwargs):
        pytest.fail('Abgleich ohne Treffer darf keine Tempdatei schreiben')

    monkeypatch.setattr(az.tempfile, 'mkstemp', schreiben_verboten)
    assert not av.verbrauche('3119', 'fremd', 'test-sitzung-a', 1000)
    assert ablage.read_bytes() == vorher


def test_r4_leere_ablage_ohne_treffer_nicht_anlegen(ablage):
    assert not av.verbrauche('3119', 'fremd', 'test-sitzung-a', 1000)
    assert not ablage.exists()


def test_parallel_anhaengen_ohne_verlust(ablage):
    # Echte Schlossmechanik, keine Sleeps; ThreadPool erzwingt konkurrierende
    # Lesen-Aendern-Schreiben-Aufrufe derselben Datei.
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(lambda _: av.vormerken('3119', 'x'), range(24)))
    daten = json.loads(ablage.read_text(encoding='utf-8'))
    assert len(next(iter(daten['eintraege'].values()))) == 24
