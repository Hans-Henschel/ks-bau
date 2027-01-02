"""F7/S5 append-only UTC journal, not UAC/ACL. Nearest: wrapper switch reader.
Catches writer overwriting history, wrong version/time and invalid state.
"""
import json
from datetime import datetime
import pytest

from _ks_freigabe_hilfe import schreibe_json, skript_lauf

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Das Schalter-Skript wird als echter PowerShell-Prozess gegen eine Testdatei gefahren.',
    zustaendig='Ticket #4982')


def test_schalter_schreiben_haengt_an_und_aendert_alte_eintraege_nicht(tmp_path):
    p = tmp_path / 'vertretung.json'
    alt = [{'zeit': '2020-01-01T00:00:00Z', 'stand': 'aus'}]
    schreibe_json(p, {'version': 1, 'verlauf': alt})
    r = skript_lauf('schalter_schreiben.ps1', '-Wurzel', tmp_path, '-Stand', 'an')
    assert r.returncode == 0, r.stderr
    d = json.loads(p.read_text(encoding='utf-8-sig'))
    assert d['verlauf'][:-1] == alt and d['verlauf'][-1]['stand'] == 'an'


def test_schalter_schreiben_legt_fehlende_datei_mit_version_1_an(tmp_path):
    r = skript_lauf('schalter_schreiben.ps1', '-Wurzel', tmp_path, '-Stand', 'aus')
    assert r.returncode == 0, r.stderr
    d = json.loads((tmp_path / 'vertretung.json').read_text(encoding='utf-8-sig'))
    assert d['version'] == 1 and len(d['verlauf']) == 1
    assert datetime.fromisoformat(d['verlauf'][0]['zeit'].replace('Z', '+00:00')).utcoffset().total_seconds() == 0


def test_schalter_schreiben_lehnt_ungueltigen_stand_ab(tmp_path):
    r = skript_lauf('schalter_schreiben.ps1', '-Wurzel', tmp_path, '-Stand', 'vielleicht')
    assert r.returncode != 0 and not (tmp_path / 'vertretung.json').exists()
