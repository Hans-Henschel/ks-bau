"""Main plan B4 example 4, verbatim: a point younger than 24h covers the run.
Nearest: part-1 examples do not test restoration; catches redundant point creation.
"""
import pytest

from _ks_freigabe_hilfe import Welt, system_doppel

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Der Beispielfall laeuft ueber die Testhilfe mit echten PowerShell-Aufrufen im Testordner.',
    zustaendig='Ticket #4982')


def test_beispiel_4_punkt_juenger_als_24_stunden_gedeckt_und_kein_zweiter(tmp_path):
    for klasse in ('system', 'dienst'):
        p = tmp_path / klasse
        p.mkdir()
        w = Welt(p).freigabe(klasse=klasse)
        r = w.lauf(system_element=system_doppel(p, alter=1))
        assert w.marker.exists() and r['punkt'].startswith('gedeckt '), r
        assert 'gedeckt durch Punkt vom ' in w.log()
        assert not (p / 'system-aufrufe.txt').exists()
