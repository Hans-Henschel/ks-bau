"""W9.7: gemeinsame Markenform, bytegleicher Text und Leser-Rundlauf."""
from pathlib import Path

import pytest

import absender_vormerkung as av
import herzschlag


def test_sitzungsmarke_form_exakt(monkeypatch):
    monkeypatch.setenv(av.SESSION_ENV, 'sitzung-ä_1')
    assert av.sitzungsmarke() == '\n\n<!-- ks-sitzung sitzung-ä_1 -->'
    assert av.sitzungsmarke('explizit') == '\n\n<!-- ks-sitzung explizit -->'


@pytest.mark.parametrize('text', ['Umlaute äöü', 'Text\n', 'Text\r\n', 'a\r\nb\r\n', ''])
def test_mit_sitzungsmarke_laesst_text_byte_gleich(monkeypatch, text):
    monkeypatch.setenv(av.SESSION_ENV, 'test')
    assert av.mit_sitzungsmarke(text) == (text + av.sitzungsmarke() if text else text)


@pytest.mark.parametrize('text', ['Umlaute äöü', 'Text\n', 'Text\r\n', 'a\r\nb\r\n'])
def test_marke_rundlauf_mit_marke_abtrennen(monkeypatch, text):
    monkeypatch.setenv(av.SESSION_ENV, 'test')
    rest, sitzung = herzschlag.marke_abtrennen(av.mit_sitzungsmarke(text))
    assert sitzung == 'test'
    assert rest == text


def test_ohne_kennung_keine_marke(monkeypatch, tmp_path):
    monkeypatch.delenv(av.SESSION_ENV, raising=False)
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage'))
    assert av.sitzungsmarke() == ''
    assert av.mit_sitzungsmarke('Text\r\n') == 'Text\r\n'
    # W10.3: kein Vormerk-Aufruf mehr; die Marken-Funktionen brauchen keine Ablage.
    assert not (tmp_path / 'ablage').exists()


@pytest.mark.parametrize('kennung', ['', 'a b', 'a\nb', 'a\t', '<id>', 'id>', 42, object()])
def test_unlesbare_kennung_keine_marke(kennung, capsys, monkeypatch):
    assert av.sitzungsmarke(kennung) == ''
    if isinstance(kennung, str):
        monkeypatch.setenv(av.SESSION_ENV, kennung)
        assert av.sitzungsmarke() == ''
        assert av.mit_sitzungsmarke('Text\r\n') == 'Text\r\n'

    def unlesbar(*args):
        raise OSError('Umgebung unlesbar')

    with monkeypatch.context() as m:
        m.setattr(av.os.environ, 'get', unlesbar)
        assert av.sitzungsmarke() == ''
        assert av.mit_sitzungsmarke('Text') == 'Text'
    assert capsys.readouterr() == ('', '')


def test_markenform_nur_in_der_gemeinsamen_funktion():
    scripts = Path(__file__).resolve().parents[1] / 'scripts'
    funde = [p.relative_to(scripts).as_posix() for p in scripts.rglob('*.py')
             if '<!-- ks-sitzung' in p.read_text(encoding='utf-8')]
    # Leser-Muster mit #4984 aus herzschlag.py nach absender_vormerkung.py verlegt (Bot-Kopie ohne Repo)
    assert funde == ['absender_vormerkung.py']
    # genau zwei Stellen: Schreiber (sitzungsmarke) und Leser-Muster (SITZUNGSMARKE_RE)
    assert (scripts / 'absender_vormerkung.py').read_text(encoding='utf-8').count('<!-- ks-sitzung') == 2


def test_review_bot_marke_ueber_gemeinsame_funktion(monkeypatch):
    # B3 (#4980): der Review-Bot baut seine Marke `bot-review-<JJJJMMTT>-<hhmm>` ueber dieselbe Funktion,
    # unabhaengig von der Umgebung; der Leser findet sie wieder.
    monkeypatch.delenv(av.SESSION_ENV, raising=False)
    marke = av.sitzungsmarke('bot-review-20261219-1430')
    assert marke == '\n\n<!-- ks-sitzung bot-review-20261219-1430 -->'
    assert herzschlag.marke_abtrennen('Text' + marke) == ('Text', 'bot-review-20261219-1430')
