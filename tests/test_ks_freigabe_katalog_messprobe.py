"""Lesende Messprobe am Beschreibungstext, niemals Ausfuehrung des Katalogs."""
import pytest

from _ks_freigabe_hilfe import BELEGE, katalog, treffer

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Importiert die Testhilfe mit PowerShell-Aufrufen, daher haengt das Gate am Import.',
    zustaendig='Ticket #4982')


def belegzeilen(name):
    return [[x.strip() for x in line.strip().strip('|').split('|')]
            for line in (BELEGE / name).read_text(encoding='utf-8').splitlines()
            if line.startswith('| ') and line.split('|')[1].strip().isdigit()]


def test_katalog_liefert_genau_21_admin_zeilen():
    rows = katalog()
    assert len(rows) == 21
    assert sum(r[4] == 'G-ADMIN-EINR' for r in rows) == 10
    assert sum(r[4] == 'G-ADMIN-EINZEL' for r in rows) == 11


def test_messprobe_ordnet_jeder_der_21_zeilen_einen_treffer_oder_keinen_zu():
    rows = katalog()
    assert len({r[0] for r in rows}) == 21
    urteile = {r[0]: treffer(r[2]) for r in rows}
    assert len(urteile) == 21 and all(isinstance(v, list) for v in urteile.values())


def test_zeile_mit_remove_item_wird_als_loeschen_abgelehnt():
    row = next(r for r in katalog() if 'Remove-Item' in r[2])
    assert 'LOESCHEN' in treffer(row[2])


def test_beleg_e3_nennt_alle_21_zeilen_und_die_zahl_der_fehlablehnungen_wie_die_messprobe():
    rows = belegzeilen('E3_messprobe_sperrliste.md')
    assert len(rows) == 21
    for k, b in zip(katalog(), rows):
        assert b[:2] == k[:2]
        assert b[2] == (', '.join(treffer(k[2])) or 'kein Treffer')
        assert b[3] in ('richtig abgelehnt', 'Fehltreffer am Text', 'durchgelassen, gesperrt-nah')
        assert b[4]
    zahl = sum(b[3] == 'Fehltreffer am Text' for b in rows)
    text = (BELEGE / 'E3_messprobe_sperrliste.md').read_text(encoding='utf-8')
    assert f'Fehltreffer am Beschreibungstext: **{zahl}**' in text
    assert '17 von 21' in text and 'kein Maß' in text


def test_beleg_e4_ordnet_alle_21_zeilen_mit_ja_nein_oder_unklar_und_begruendung_ein():
    rows = belegzeilen('E4_katalog_einordnung.md')
    assert len(rows) == 21
    for k, b in zip(katalog(), rows):
        assert b[:2] == k[:2]
        assert b[2] in ('ja', 'nein', 'unklar') and b[3]
    text = (BELEGE / 'E4_katalog_einordnung.md').read_text(encoding='utf-8')
    for wert in ('ja', 'nein', 'unklar'):
        assert f'{wert}: **{sum(r[2] == wert for r in rows)}**' in text
    assert 'B5 E5' in text
