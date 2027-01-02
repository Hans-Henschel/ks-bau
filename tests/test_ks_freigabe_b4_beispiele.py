"""Abnahme-Beispiele 1, 2, 3, 5, 6, echter Wrapper gegen tmp_path."""
import os

import pytest

from _ks_freigabe_hilfe import ID, Welt, junction

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echte Windows-5.1/NTFS-Handle und Verbrauch vor Prozessstart sind das Testziel.',
    zustaendig='Ticket #4982')


def test_beispiel_1_skript_nach_der_freigabe_veraendert_laeuft_nicht(tmp_path):
    w = Welt(tmp_path).freigabe()
    (w.ordner / 'skript.ps1').write_text(w.skript + '; Write-Output anders', encoding='utf-8-sig')
    w.abgelehnt('HASH')


def test_beispiel_2_freigabe_mit_falschem_besitzer_laeuft_nicht(tmp_path):
    Welt(tmp_path).freigabe().abgelehnt('BESITZER', besitzer='S-1-5-18')


def test_beispiel_2_hardlink_als_freigabe_datei_laeuft_nicht(tmp_path):
    w = Welt(tmp_path).freigabe()
    os.link(w.datei, tmp_path / 'zweiter-name.json')
    w.abgelehnt('HARDLINK')


def test_beispiel_2_junction_als_freigabe_ordner_laeuft_nicht(tmp_path):
    w = Welt(tmp_path).freigabe()
    ziel = tmp_path / 'bot-kopie'
    w.ordner.rename(ziel)
    junction(w.ordner, ziel)
    w.abgelehnt('REPARSE')


def test_beispiel_3_gesperrte_klasse_wird_ohne_lauf_abgelehnt(tmp_path):
    for i, klasse in enumerate(('datei-rechte', 'konten-rechte', 'zugangsdaten', 'loeschen',
                               'nachricht', 'schutz', 'freigabe-dienst')):
        w = Welt(tmp_path / str(i)).freigabe(klasse=klasse)
        w.abgelehnt('KLASSE')


def test_beispiel_3_muster_der_startliste_lehnt_ab_und_protokoll_nennt_die_regel(tmp_path):
    w = Welt(tmp_path).freigabe(skript="# Remove-Item 'erfunden'\nWrite-Output harmlos")
    w.abgelehnt('LOESCHEN')
    assert 'LOESCHEN' in w.log()


def test_beispiel_3_umgehung_der_muster_pruefung_wird_nicht_gefangen(tmp_path):
    # Absichtlich nur harmlose zusammengesetzte Testzeichenkette, keine Sperrwirkung.
    # Dokumentiert umgehbare zweite Schicht; Bot-Urteil traegt, keine Sandbox.
    w = Welt(tmp_path)
    w.freigabe("$text = 'Remove' + '-Item'; Write-Output $text; " + w.skript)
    w.erlaubt()


def test_beispiel_5_zweite_ausfuehrung_derselben_freigabe_laeuft_nicht(tmp_path):
    w = Welt(tmp_path).freigabe()
    w.erlaubt()
    w.marker.rename(tmp_path / 'erster-lauf.txt')
    w.speichern()
    w.abgelehnt('VERBRAUCHT')
    assert (w.wurzel / 'verbraucht' / (ID + '.json')).exists()
    assert not w.datei.exists(), 'Auch die endgueltig abgelehnte Wiederholung wird archiviert'
    assert len(list((w.wurzel / 'verbraucht').glob(ID + '.abgelehnt.*.json'))) == 2


def test_beispiel_6_nachgeladenes_skript_ohne_hash_laeuft_nicht(tmp_path):
    w = Welt(tmp_path)
    w.freigabe('. "$PSScriptRoot/hilfe.ps1"; ' + w.skript)
    (w.ordner / 'hilfe.ps1').write_text('Write-Output ungebunden', encoding='utf-8-sig')
    w.abgelehnt('QUELLE')


def test_beispiel_6_gehashtes_hilfsskript_darf_geladen_werden(tmp_path):
    w = Welt(tmp_path)
    w.freigabe('. "$PSScriptRoot/hilfe.ps1"', deps={'hilfe.ps1': w.skript})
    w.erlaubt()
