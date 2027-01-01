"""W13 E2: echte Befehle gegen tmp-Ablage und reine Rechen-Fixtures.

Gefangene Fehler vor Verify RED: fehlendes Ende, verlorenes Undo/Journal,
ueberschriebene Historie, fehlende Eingabepruefung und Erfolg trotz Schreibfehler.
Preise erfunden, Ablaeufe aus Auftrag/Beispielen 11-13; Exitcodes aus E2a.
"""
from copy import deepcopy
from datetime import date, datetime, timedelta
import io
import json
import random
from pathlib import Path
import sys

import pytest

import ablage_zustand as az
import cockpit_realkosten as rk

OK = 0  # Schnittstelle E2a.
ABGEWIESEN = 2  # Schnittstelle E2a.
SCHREIBFEHLER = 3  # Schnittstelle E2a.
PREIS_CLAUDE = 137.0  # Erfunden (Beispiel 11).
PREIS_ALT = 7.0  # Erfunden (Beispiele 12/13).
PREIS_NEU = 17.0  # Erfunden (Beispiel 13).
AUFLADUNG = 30.0  # Beispiel 12/13.
# Fund cr-ab1f-6: der alte Wert war EUR je USD, Speicherung verlangt USD je EUR.
KURS = 1.0704  # Beispiel 3, USD je EUR, EZB 2026-12-18.
ERSTER = 0  # Listenposition: erster Abo-/Journaleintrag, keine Mengenbegrenzung.
LETZTER = -1  # Listenposition: juengster Eintrag laut Entscheid 2.
VORLETZTER = -2  # Historienpruefung: vor dem juengsten Eintrag.


@pytest.mark.parametrize('beginn', [None, '2026-11-01', '2027-01-01'])
def test_w16_preis_fuellt_nur_leeren_abschnitt(ablage, monkeypatch, beginn):
    # Nachbar: test_w16_preis_ab_beginn_faelle; neu: Nullpreis vor eigenem Folgepreis.
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-03-01T12:00:00+00:00')
    liste = rk._leer()
    ende = '2027-01-31' if beginn == '2027-01-01' else '2026-12-14'
    folge = '2027-02-01' if beginn == '2027-01-01' else '2026-12-15'
    liste['abos'] = [dict(anbieter='Claude', bezeichnung='A', betrag=None, ab=beginn, bis=ende),
                     dict(anbieter='Claude', bezeichnung='A', betrag=200, ab=folge, bis=None)]
    assert az.aendere(rk.ABLAGE_NAME, lambda d: liste)
    code, _, fehler = rk.ausfuehren(['preis', 'Claude', 'A', '137', 'ab', beginn or '0001-01-01'])
    assert code == OK, fehler
    assert rk.lade_preisliste()['abos'] == [dict(liste['abos'][0], betrag=137), liste['abos'][1]]


def _w16_frisch(start, journal):
    """Unabhaengiges Orakel: Rekursion ueber Ruecknahme-Kanten, normale Befehle."""
    def wirkt(index):
        return not any(z['eingabe'] == ['zuruecknehmen', journal[index]['zeit']]
                       and wirkt(j) for j, z in enumerate(journal) if j > index)

    neu = {**deepcopy(start), 'journal': []}
    for i, z in enumerate(journal):
        if wirkt(i) and z['eingabe'][0] != 'zuruecknehmen':
            rk._anwenden(neu, z['eingabe'])
    return rk._stand(neu)


def _w16_sortiert(daten):
    stand = rk._stand(daten)
    for feld in ('abos', 'aufladungen'):
        stand[feld].sort(key=lambda x: json.dumps(x, sort_keys=True))
    return stand


def test_w16_ruecknahme_gleich_neu_abgespielt():
    # W13/46; Nachbar: test_w16_zuruecknehmen_alle_eingabearten (nur eine Ruecknahme).
    # 80 kurze Folgen zu je 12 Versuchen, Startwert 6114: reproduzierbar, im Speicher.
    zufall = random.Random(6114)
    befehle = [
        ['abo', 'X', 'A', '10', 'neu', 'aufladbar'],
        ['abo', 'X', 'B', '15', 'neu', 'aufladbar'],
        ['preis', 'X', 'A', '20', 'ab', '2026-12-01'],
        ['ende', 'X', 'A', '2026-12-31'], ['weiter', 'X', 'A'],
        ['aufladung', 'X', '2026-12-10', '25'],
        ['keine-aufladung', 'X', '2026-12'],
        ['kurs', '1.2', 'usd-je-eur', '2026-12-01'], ['zurueck']]
    ausgefuehrt = set()
    for folge in range(80):
        daten = rk._leer()
        for befehl in befehle[:2]:
            rk._anwenden(daten, befehl)
        # Beide Reihenfolgen muessen ohne verwaistes aufladbar enden.
        zeiten = [z['zeit'] for z in daten['journal']]
        for zeit in zeiten[::1 if folge % 2 else -1]:
            rk._anwenden(daten, ['zuruecknehmen', zeit])
            assert _w16_sortiert(daten) == _w16_sortiert(
                _w16_frisch(rk._stand(rk._leer()), daten['journal']))
        for _ in range(12):
            argv = zufall.choice(befehle)
            if daten['journal'] and zufall.random() < 0.5:
                argv = ['zuruecknehmen', zufall.choice(daten['journal'])['zeit']]
            kandidat = deepcopy(daten)
            try:
                rk._anwenden(kandidat, argv)
            except rk.EingabeAbgewiesen:
                continue
            daten = kandidat
            ausgefuehrt.add(argv[0])
            erwartet = _w16_frisch(rk._stand(rk._leer()), daten['journal'])
            assert _w16_sortiert(daten) == _w16_sortiert(erwartet), (folge, argv)
    assert ausgefuehrt == {argv[0] for argv in befehle} | {'zuruecknehmen'}


def test_w16_ruecknahme_der_ruecknahme():
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
    zeit = d['journal'][-1]['zeit']
    d, _ = _w16_tu('zuruecknehmen', zeit)
    _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    assert len(rk.lade_preisliste()['aufladungen']) == 1
    d, _ = _w16_tu('zuruecknehmen', zeit)
    assert d['aufladungen'] == []


def test_w16_ruecknahme_mit_spaeterer_abhaengigkeit(ablage):
    d, _ = _w16_tu('abo', 'X', 'A', '10', 'neu', 'aufladbar')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('aufladung', 'X', '2026-12-10', '25')
    vorher = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
    assert (code, aus) == (2, [])
    assert fehler == ['Eine spätere Eingabe baut darauf auf: aufladung X 2026-12-10 25. Bitte zuerst diese zurücknehmen.']
    assert ablage.read_bytes() == vorher
    _w16_tu('aufladung', 'X', '2026-12-20', '30')


def test_w16_ein_zeitpunkt_je_eingabe(monkeypatch, ablage):
    # Nachbar: ruecknahme_an_spaeterem_tag; neu: Rechnerdatum != Berlin,
    # genau ein Uhrenaufruf und Wiederabspielen des Tages um Mitternacht.
    zeiten = []
    def uhr():
        zeiten.append(1)
        return '2026-12-31T23:30:00+00:00'
    monkeypatch.setattr(rk, '_jetzt', uhr)
    monkeypatch.setattr(rk, '_heute', lambda: date(2026, 12, 31))
    _w16_tu('abo', 'Claude', 'A', '10', 'ab', '2026-12-01')
    _w16_tu('abo', 'Claude', 'A', '20', 'ab', '2027-01-01')
    d, _ = _w16_tu('kurs', '1.1', 'usd-je-eur', '2026-12-01')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('abo', 'Claude', 'A', '25')
    d, _ = _w16_tu('zuruecknehmen', zeit)
    assert [a['betrag'] for a in d['abos']] == [10, 25]
    assert len(zeiten) == 5


def test_w16_rat_beim_aufheben_ist_ausfuehrbar(ablage):
    # Nachbar: abhaengige_nicht_ohne_aufladbar; neu: vorgeschlagener Weg
    # wird wirklich ausgefuehrt und stellt die Eingabe anschliessend wieder her.
    d, _ = _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    abo = d['journal'][-1]['zeit']
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    zahlung_ruecknahme = d['journal'][-1]['zeit']
    d, _ = _w16_tu('zuruecknehmen', abo)
    abo_ruecknahme = d['journal'][-1]['zeit']
    code, _, fehler = rk.ausfuehren(['zuruecknehmen', zahlung_ruecknahme])
    assert code == 2
    assert 'Voraussetzung fehlt' in fehler[0]
    assert 'Anbieter nicht aufladbar' in fehler[0]
    assert 'zuerst deren Rücknahme aufheben' in fehler[0]
    _w16_tu('zuruecknehmen', abo_ruecknahme)
    d, _ = _w16_tu('zuruecknehmen', zahlung_ruecknahme)
    assert len(d['aufladungen']) == 1


def test_w16_ruecknahme_an_spaeterem_tag(monkeypatch, ablage):
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-22T23:30:00+00:00')
    monkeypatch.setattr(rk, '_heute', lambda: date(2026, 12, 23))
    _w16_tu('abo', 'Claude', 'A', '10')
    _w16_tu('abo', 'Claude', 'A', '40', 'ab', '2026-12-23')
    _w16_tu('abo', 'Claude', 'A', '60', 'ab', '2027-02-01')
    d, _ = _w16_tu('kurs', '1.2', 'usd-je-eur', '2026-12-22')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('abo', 'Claude', 'A', '15')
    vor = rk.lade_preisliste()['abos']
    monkeypatch.setattr(rk, '_heute', lambda: date(2027, 3, 1))
    d, _ = _w16_tu('zuruecknehmen', zeit)
    assert d['abos'] == vor
    assert [a['betrag'] for a in d['abos']] == [10, 15, 60]
    assert d['kurs'] is None
    # Ein fremder, nicht im Journal belegter Preis darf nicht still verschwinden.
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'abos': [
        {**a, 'betrag': 99} for a in d['abos']]}, lambda t: pytest.fail(t))
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', d['journal'][-1]['zeit']])
    assert (code, aus) == (2, [])
    assert 'heutigen Zustand' in ' '.join(fehler)
    assert ablage.read_bytes() == vor


def test_w16_preis_ueber_eine_luecke(monkeypatch):
    monkeypatch.setattr(rk, '_jetzt', lambda: '2027-03-01T10:00:00+00:00')
    _w16_tu('abo', 'Claude', 'C', '20', 'ab', '2026-12-15')
    _w16_tu('ende', 'Claude', 'C', '2026-12-31')
    _w16_tu('abo', 'Claude', 'C', '40', 'ab', '2027-02-01')
    _w16_tu('abo', 'Claude', 'C', '60', 'ab', '2027-06-01')
    verworfen = []
    code, aus, fehler = rk.ausfuehren(
        ['preis', 'Claude', 'C', '21', 'ab', '2026-12-15'], verworfene_abos=verworfen)
    assert (code, fehler) == (0, [])
    assert [(a['ab'], a['bis'], a['betrag']) for a in rk.lade_preisliste()['abos']] == [
        ('2026-12-15', '2026-12-31', 21), ('2027-02-01', '2027-05-31', 21),
        ('2027-06-01', None, 60)]
    assert [a['betrag'] for a in verworfen] == [20, 40]
    assert len([z for z in aus if z.startswith('Verworfen:')]) == 2


def test_w16_teilmonat_mit_zahlung_ausserhalb():
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    _w16_tu('aufladung', 'Command Code', '2026-11-05', '25')
    d, _ = _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    fenster = (date(2026, 11, 23), date(2026, 12, 22))
    wert = rk.verhaeltnis(d, 'Command Code', 1, fenster)
    assert wert['status'] == 'schaetzwert' and wert['wert'] is not None
    assert wert['preis_eur'] == pytest.approx(7 * 30 / rk.MONAT_TAGE)


def test_w16_doppelte_marke_abgewiesen(ablage):
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['keine-aufladung', 'Command Code', '2026-12'])
    assert (code, aus) == (2, [])
    assert 'ist schon so eingetragen' in ' '.join(fehler)
    assert ablage.read_bytes() == vor


def _w16_tu(*argv):
    code, aus, fehler = rk.ausfuehren(list(argv))
    assert code == 0, fehler
    return rk.lade_preisliste(), aus


# Rueckverfolgung der folgenden Ruecknahme-Tests: W13 Beispiel 46:
# „Gegeben Du hast 25 € gespeichert und danach hat das Set einen anderen Preis eingetragen, wenn Du „Rückgängig“ drückst, dann fallen nur Deine 25 € weg, und der Preis des Sets bleibt.“
@pytest.mark.parametrize('spaeter', [False, True])
@pytest.mark.parametrize('alter_kurs', [False, True])
def test_w16_zuruecknehmen_kurs_wirkt(spaeter, alter_kurs):
    # Nachbar: test_fund_ab1f_6_kurs_mit_einheit; neu: gezielte Ruecknahme wirkt.
    if alter_kurs:
        _w16_tu('kurs', '1.2', 'usd-je-eur', '2026-12-01')
    vor = rk._stand(rk.lade_preisliste())
    d, _ = _w16_tu('kurs', '1.1', 'usd-je-eur', '2026-12-22')
    zeit = d['journal'][-1]['zeit']
    if spaeter:
        _w16_tu('abo', 'Claude', 'B', '15')
    d, aus = _w16_tu('zuruecknehmen', zeit)
    assert d['kurs'] == vor['kurs']
    assert d['abos'] == ([dict(anbieter='Claude', bezeichnung='B', betrag=15, ab=None, bis=None)] if spaeter else [])
    assert any('Zurueckgenommen: kurs' in z for z in aus)
    rk._daten_pruefen(rk._stand(d))


@pytest.mark.parametrize('folge', ['abo', 'zahlung', 'marke'])
def test_w16_zuruecknehmen_behaelt_aufladbar_bei_abhaengigen(folge):
    # Nachbar: test_w16_zuruecknehmen_laesst_fremdes_stehen; neu: geteiltes Merkmal.
    d, _ = _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    zeit = d['journal'][-1]['zeit']
    argv = {'abo': ['abo', 'Command Code', 'B', '15', 'aufladbar'],
            'zahlung': ['aufladung', 'Command Code', '2026-12-20', '25'],
            'marke': ['keine-aufladung', 'Command Code', '2026-12']}[folge]
    vor, _ = _w16_tu(*argv)
    # Neues Soll: normale Regeln beim Abspielen, kein behaltenes Einzel-Merkmal.
    if folge == 'abo':
        d, aus = _w16_tu('zuruecknehmen', zeit)
        assert d['aufladbar'] == ['Command Code']
        assert [a['bezeichnung'] for a in d['abos']] == ['B']
        assert not any('Behalten:' in z for z in aus)
        assert 'Aufladungen Command Code unbekannt' in rk.monatskosten(d, 2026, 12)['gruende']
    else:
        code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
        assert (code, aus) == (2, [])
        assert fehler == ['Eine spätere Eingabe baut darauf auf: ' + ' '.join(argv)
                          + '. Bitte zuerst diese zurücknehmen.']
        assert rk.lade_preisliste() == vor
    rk._daten_pruefen(rk._stand(rk.lade_preisliste()))
    _w16_tu('aufladung', 'Command Code', '2026-12-21', '30')


# W13 Beispiel 43: „Gegeben Du hast im Dezember nichts aufgeladen, wenn Du „Es gab keine“ drückst, dann verschwindet die Aufgabe, der Dezember gilt als vollständig, und im Januar fragt die Seite neu.“
@pytest.mark.parametrize('weg', ['zahlung', 'ruecknahme'])
def test_w16_zuruecknehmen_marke_nie_neben_zahlung(weg):
    # Nachbar: test_w16_keine_aufladung_je_monat; neu: gezielte Wiederherstellung.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    d, _ = _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    if weg == 'zahlung':
        d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
    else:
        d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    zeit = d['journal'][-1]['zeit']
    _w16_tu('aufladung', 'Command Code', '2026-12-20', '30')
    d, aus = _w16_tu('zuruecknehmen', zeit)
    assert d['aufladungen'] == [dict(anbieter='Command Code', datum='2026-12-20', betrag=30)]
    assert 'keine_aufladung' not in d
    assert not any('Nicht wiederhergestellt:' in z for z in aus)
    assert rk._stand(d) == _w16_frisch(rk._stand(rk._leer()), d['journal'])
    rk._daten_pruefen(rk._stand(d))
    assert rk.ausfuehren(['keine-aufladung', 'Command Code', '2026-12'])[0] == 2


# W13 Beispiel 41: „Gegeben Du hast 200 € ab Dezember gespeichert und meintest 190, wenn Du 190 ab Dezember speicherst, dann gilt 190 €, und die 200 € sind weg.“
@pytest.mark.parametrize('beginn', ['2026-01-01', '2026-03-01'])
def test_w16_preis_nennt_verworfene_preise(beginn):
    # Nachbar: test_w16_preis_ab_beginn_faelle; neu: Ausgabe und strukturierte Verluste.
    _w16_tu('abo', 'Claude', 'A', '10')
    _w16_tu('abo', 'Claude', 'A', '20', 'ab', '2026-03-01')
    d, _ = _w16_tu('abo', 'Claude', 'A', '30', 'ab', '2026-09-01')
    erwartet = deepcopy(d['abos'][1:])
    _w16_tu('abo', 'Claude', 'A', '40', 'ab', '2027-02-01')
    erwartet[-1]['bis'] = '2027-01-31'
    verworfen = []
    code, aus, fehler = rk.ausfuehren(['preis', 'Claude', 'A', '15', 'ab', beginn], verworfene_abos=verworfen)
    assert (code, fehler) == (0, [])
    assert verworfen == erwartet
    assert [z for z in aus if z.startswith('Verworfen:')] == [rk._abo_zeile('Verworfen', a) for a in erwartet]
    assert rk.lade_preisliste()['abos'][-1]['betrag'] == 40


@pytest.mark.parametrize('spaeter', [False, True])
@pytest.mark.parametrize('art', ['abo', 'preis', 'ende', 'weiter', 'aufladung', 'keine-aufladung', 'kurs', 'zuruecknehmen'])
def test_w16_zuruecknehmen_alle_eingabearten(art, spaeter):
    # Nachbar: test_w16_zuruecknehmen_laesst_fremdes_stehen; neu: alle acht Arten,
    # insbesondere alleiniges Entfernen von aufladbar und Kurs. Absicherungsfaelle.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    _w16_tu('abo', 'Claude', 'A', '10')
    if art == 'weiter':
        _w16_tu('ende', 'Claude', 'A', '2026-12-31')
    if art == 'zuruecknehmen':
        d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
        argv = ['zuruecknehmen', d['journal'][-1]['zeit']]
    else:
        argv = {'abo': ['abo', 'Agy', 'B', '15', 'aufladbar'],
                'preis': ['preis', 'Claude', 'A', '15', 'ab', '2026-12-01'],
                'ende': ['ende', 'Claude', 'A', '2026-12-31'],
                'weiter': ['weiter', 'Claude', 'A'],
                'aufladung': ['aufladung', 'Command Code', '2026-12-10', '25'],
                'keine-aufladung': ['keine-aufladung', 'Command Code', '2026-12'],
                'kurs': ['kurs', '1.1', 'usd-je-eur', '2026-12-22']}[art]
    erwartet = rk._stand(rk.lade_preisliste())
    d, _ = _w16_tu(*argv)
    zeit = d['journal'][-1]['zeit']
    if spaeter:
        d, _ = _w16_tu('abo', 'Claude', 'Fremd', '35')
        erwartet['abos'].append(deepcopy(d['abos'][-1]))
    d, _ = _w16_tu('zuruecknehmen', zeit)
    assert rk._stand(d) == erwartet
    rk._daten_pruefen(rk._stand(d))
    assert all(z['anbieter'] in d['aufladbar'] for z in d['aufladungen'])
    assert all(not any(z['anbieter'] == m['anbieter'] and z['datum'][:7] == m['monat']
                       for z in d['aufladungen']) for m in d.get('keine_aufladung', []))


# W13 Beispiel 43 (Wortlaut oben): auch die umgekehrte Wiederherstellung.
def test_w16_zuruecknehmen_zahlung_nicht_neben_spaeterer_marke(ablage):
    # Nachbar: test_w16_zuruecknehmen_marke_nie_neben_zahlung; neu: Zahlung
    # wird durch Ruecknahme einer Ruecknahme neben spaeterer Marke restauriert.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    zeit = d['journal'][-1]['zeit']
    _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
    assert code == 2 and not aus
    assert fehler == ['Eine spätere Eingabe baut darauf auf: keine-aufladung Command Code 2026-12. Bitte zuerst diese zurücknehmen.']
    assert ablage.read_bytes() == vor


# W13 Beispiel 46 (Wortlaut oben): spaetere Entfernung des gemeinsamen
# Merkmals darf beim Wiederherstellen einer Zahlung/Marke nicht uebergangen werden.
@pytest.mark.parametrize('art', ['aufladung', 'keine-aufladung'])
def test_w16_zuruecknehmen_abhaengige_nicht_ohne_aufladbar(art, ablage):
    # Nachbar: test_w16_zuruecknehmen_behaelt_aufladbar_bei_abhaengigen;
    # neu: Abhaengigkeit wird erst nach Entfernung des Merkmals restauriert.
    d, _ = _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    abozeit = d['journal'][-1]['zeit']
    argv = ([art, 'Command Code', '2026-12-10', '25'] if art == 'aufladung'
            else [art, 'Command Code', '2026-12'])
    d, _ = _w16_tu(*argv)
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    zeit = d['journal'][-1]['zeit']
    d, _ = _w16_tu('zuruecknehmen', abozeit)
    assert d['aufladbar'] == []
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
    assert code == 2 and not aus
    assert 'Voraussetzung fehlt' in fehler[0]
    assert 'zuerst deren Rücknahme aufheben' in fehler[0]
    assert 'Anbieter nicht aufladbar' in fehler[0]
    assert ablage.read_bytes() == vor
    rk._daten_pruefen(rk._stand(rk.lade_preisliste()))


# Speicher-Entscheid 6: Vorpruefung des aktuellen Zustands statt Teile-Modell.
def test_w16_zuruecknehmen_unbekannter_befehl_laut(ablage):
    # Unbekannte Journal-Befehle muessen laut scheitern.
    d, _ = _w16_tu('kurs', '1.1', 'usd-je-eur', '2026-12-22')
    zeit = d['journal'][-1]['zeit']
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'journal': [
        {**d['journal'][0], 'eingabe': ['unbekannt']}]}, lambda t: pytest.fail(t))
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
    assert code == 2 and not aus
    assert 'heutigen Zustand' in ' '.join(fehler)
    assert ablage.read_bytes() == vor


def test_w16_alte_liste_ohne_neues_feld(ablage):
    # Nachbar: test_beispiel12_daten_aufladung_und_zurueck; neu: optionales Feld ohne Migration.
    _w16_tu('abo', 'Claude', 'A', '10')
    # Journal-Vertrag: zeit ist nichtleerer Text, keine neue Zeitformat-Pflicht beim Lesen.
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'journal': [
        {**d['journal'][0], 'zeit': 'alte-Kennung'}]}, lambda t: pytest.fail(t))
    alt = rk.lade_preisliste()
    _w16_tu('abo', 'Claude', 'B', '15')
    vor = rk.lade_preisliste()
    neu, _ = _w16_tu('preis', 'Claude', 'A', '20', 'ab', '2026-12-01')
    assert 'keine_aufladung' not in neu
    assert neu['abos'][-1] == vor['abos'][-1]
    assert neu['journal'][:2] == vor['journal']
    assert neu['journal'][0]['vorher'] == alt['journal'][0]['vorher']
    assert 'keine_aufladung' not in json.loads(ablage.read_text())['eintraege']
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    assert rk.lade_preisliste()['journal'][:2] == vor['journal']
    d, _ = _w16_tu('zeigen')
    assert d['keine_aufladung'] == [{'anbieter': 'Command Code', 'monat': '2026-12'}]


def test_w16_preis_ab_beginn_faelle(ablage):
    # Nachbar: test_beispiel13_daten_preiswechsel_und_abweisung; neu: gleicher/frueherer Beginn.
    _w16_tu('abo', 'Claude', 'A', '10')
    _w16_tu('abo', 'Claude', 'B', '15')
    _w16_tu('preis', 'Claude', 'A', '20', 'ab', '2026-12-01')
    d, _ = _w16_tu('preis', 'Claude', 'A', '19', 'ab', '2026-12-01')
    assert [(a['ab'], a['betrag']) for a in d['abos'] if a['bezeichnung'] == 'A'] == [(None, 10), ('2026-12-01', 19)]
    _w16_tu('preis', 'Claude', 'A', '30', 'ab', '2027-02-01')
    d, _ = _w16_tu('preis', 'Claude', 'A', '18', 'ab', '2026-11-01')
    assert [(a['ab'], a['bis'], a['betrag']) for a in d['abos'] if a['bezeichnung'] == 'A'] == [
        (None, '2026-10-31', 10), ('2026-11-01', '2027-01-31', 18), ('2027-02-01', None, 30)]
    assert d['abos'][-1]['bezeichnung'] == 'B'
    d, _ = _w16_tu('preis', 'Claude', 'A', '31', 'ab', '2027-02-01')
    assert [(a['ab'], a['bis'], a['betrag']) for a in d['abos'] if a['bezeichnung'] == 'A'] == [
        (None, '2026-10-31', 10), ('2026-11-01', '2027-01-31', 18), ('2027-02-01', None, 31)]
    _w16_tu('abo', 'Claude', 'C', '10', 'ab', '2026-12-15')
    _w16_tu('ende', 'Claude', 'C', '2026-12-31')
    d, aus = _w16_tu('preis', 'Claude', 'C', '20', 'ab', '2026-12-01')
    assert d['abos'][-1] == dict(anbieter='Claude', bezeichnung='C', betrag=20, ab='2026-12-15', bis='2026-12-31')
    assert any('2026-12-15' in z for z in aus)
    vor = ablage.read_bytes()
    assert rk.ausfuehren(['preis', 'Claude', 'C', '30', 'ab', '2027-01-01'])[0] == 2
    assert ablage.read_bytes() == vor
    # Ein beendetes Abo darf spaeter wieder beginnen; ein Preis ueberbrueckt die Luecke nicht.
    _w16_tu('abo', 'Claude', 'C', '40', 'ab', '2027-02-01')
    d, _ = _w16_tu('preis', 'Claude', 'C', '21', 'ab', '2026-12-15')
    assert [(a['ab'], a['bis'], a['betrag']) for a in d['abos'] if a['bezeichnung'] == 'C'] == [
        ('2026-12-15', '2026-12-31', 21), ('2027-02-01', None, 40)]
    _, aus = _w16_tu('preis', 'Claude', 'C', '21', 'ab', '2026-12-01')
    assert any('2026-12-15' in z for z in aus)  # Auch unveraenderter Preis nennt den wirklichen Beginn.


def test_w16_weiter_nimmt_nur_das_ende(ablage):
    # Nachbar: test_befehl_ende_kurs_zeigen; neu: Weiter ohne Preis-/Beginn-Aenderung.
    _w16_tu('abo', 'Claude', 'A', '10', 'ab', '2026-12-01')
    _w16_tu('abo', 'Claude', 'A', '20', 'ab', '2027-02-01')
    verworfen = []
    assert rk.ausfuehren(['ende', 'Claude', 'A', '2026-12-31'], verworfene_abos=verworfen)[0] == 0
    assert len(verworfen) == 1
    vor = rk.lade_preisliste()['abos']
    d, _ = _w16_tu('weiter', 'Claude', 'A')
    assert d['abos'] == [{**vor[0], 'bis': None}]
    roh = ablage.read_bytes()
    assert rk.ausfuehren(['weiter', 'Claude', 'A'])[0] == 2
    assert ablage.read_bytes() == roh


def test_w16_keine_aufladung_je_monat(ablage):
    # Nachbar: test_beispiel12_daten_aufladung_und_zurueck; neu: explizite Vollstaendigkeit je Monat.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    d, _ = _w16_tu('keine-aufladung', 'Command Code', '2026-12')
    assert 'keine Aufladung' in rk.monatskosten(d, 2026, 12)['anbieter']['Command Code']['text']
    assert 'unbekannt' in rk.monatskosten(d, 2027, 1)['anbieter']['Command Code']['text']
    fenster = (date(2026, 11, 23), date(2026, 12, 22))
    assert 'Aufladungen unbekannt' in rk.verhaeltnis(d, 'Command Code', 1, fenster)['gruende']
    d, _ = _w16_tu('keine-aufladung', 'Command Code', '2026-11')
    assert 'Aufladungen unbekannt' not in rk.verhaeltnis(d, 'Command Code', 1, fenster)['gruende']
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-20', '25')
    assert d['keine_aufladung'] == [{'anbieter': 'Command Code', 'monat': '2026-11'}]
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-11-20', '25')
    assert 'keine_aufladung' not in d
    vor = ablage.read_bytes()
    for monat in ('2026-12', '2026-13', '0000-01'):
        assert rk.ausfuehren(['keine-aufladung', 'Command Code', monat])[0] == 2
        assert ablage.read_bytes() == vor
    _w16_tu('zurueck')
    assert rk.lade_preisliste()['keine_aufladung'] == [{'anbieter': 'Command Code', 'monat': '2026-11'}]


def test_w16_zuruecknehmen_laesst_fremdes_stehen():
    # Nachbar: test_beispiel12_daten_aufladung_und_zurueck; neu: gezielt statt letzter Snapshot.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-20', '25')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('aufladung', 'Command Code', '2026-12-20', '25')
    _w16_tu('abo', 'Command Code', 'A', '20')
    d, aus = _w16_tu('zuruecknehmen', zeit)
    assert d['aufladungen'] == [{'anbieter': 'Command Code', 'datum': '2026-12-20', 'betrag': 25}]
    assert d['abos'][0]['betrag'] == 20
    assert any('aufladung' in z.lower() and '25' in z for z in aus)
    assert d['journal'][-1]['eingabe'] == ['zuruecknehmen', zeit]
    # Ruecknahme der Ruecknahme stellt nur diese Zahlung wieder her.
    rueckzeit = d['journal'][-1]['zeit']
    d, _ = _w16_tu('zuruecknehmen', rueckzeit)
    assert len(d['aufladungen']) == 2 and d['abos'][0]['betrag'] == 20
    d, _ = _w16_tu('keine-aufladung', 'Command Code', '2026-11')
    markenzeit = d['journal'][-1]['zeit']
    _w16_tu('kurs', '1.1', 'usd-je-eur', '2026-12-22')
    d, _ = _w16_tu('zuruecknehmen', markenzeit)
    assert 'keine_aufladung' not in d
    assert d['kurs'] == {'usd_je_eur': 1.1, 'datum': '2026-12-22'}


def test_w16_ruecknahme_nach_handkorrektur(ablage):
    # Nachbar: test_w16_zuruecknehmen_laesst_fremdes_stehen; dort steht jede
    # Aenderung im Journal, hier liegt eine von Hand nach einer Ruecknahme.
    _w16_tu('abo', 'Claude', 'A', '10')
    d, _ = _w16_tu('abo', 'Claude', 'B', '15')
    _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    def von_hand(liste):
        liste['abos'][0]['betrag'] = 11
        return liste
    assert az.aendere(rk.ABLAGE_NAME, von_hand, lambda t: pytest.fail(t))
    d, _ = _w16_tu('abo', 'Claude', 'C', '12')
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    assert [(a['bezeichnung'], a['betrag']) for a in d['abos']] == [('A', 11)]


def test_w16_zuruecknehmen_gleiche_stelle_abgelehnt(ablage):
    # Nachbar: test_w16_zurueck_nur_erwartete_eingabe; neu: gleicher Teil statt nur letzte Kennung.
    d, _ = _w16_tu('abo', 'Claude', 'A', '10')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('abo', 'Claude', 'A', '20')
    vor = ablage.read_bytes()
    code, aus, fehler = rk.ausfuehren(['zuruecknehmen', zeit])
    assert code == 2 and not aus and 'derselben Stelle' in ' '.join(fehler)
    assert ablage.read_bytes() == vor
    _w16_tu('abo', 'Claude', 'A', '10')
    vor = ablage.read_bytes()
    assert rk.ausfuehren(['zuruecknehmen', zeit])[0] == 2
    assert ablage.read_bytes() == vor  # Auch geaendert und wieder gleich ist eine fremde Aenderung.
    d, _ = _w16_tu('abo', 'Claude', 'B', '15')
    zeit = d['journal'][-1]['zeit']
    _w16_tu('zuruecknehmen', zeit)
    vor = ablage.read_bytes()
    assert rk.ausfuehren(['zuruecknehmen', zeit])[0] == 2
    assert ablage.read_bytes() == vor


def test_w16_kennung_bei_gleicher_uhrzeit(monkeypatch):
    # Nachbar: test_w16_zurueck_nur_erwartete_eingabe; neu: gleiche Uhr statt verschiedener Minuten.
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-22T10:00:00+00:00')
    _w16_tu('abo', 'Claude', 'A', '10')
    d, _ = _w16_tu('abo', 'Claude', 'B', '20')
    zeiten = [z['zeit'] for z in d['journal']]
    assert len(set(zeiten)) == 2
    d, _ = _w16_tu('zuruecknehmen', zeiten[0])
    assert [a['bezeichnung'] for a in d['abos']] == ['B']


def test_w16_vorpruefung_unter_dem_schloss(ablage, monkeypatch):
    # Nachbar: test_w16_zurueck_nur_erwartete_eingabe; neu: Doppelzahlung nach Anzeige vor Schloss.
    _w16_tu('abo', 'Command Code', 'A', '7', 'aufladbar')
    original = az.aendere
    zahlung = ['aufladung', 'Command Code', '2026-12-22', '50']
    stand = {}
    def dazwischen(name, fn, melder):
        assert original(name, lambda d: (rk._anwenden(d, zahlung), d)[1], melder)
        stand['bytes'] = ablage.read_bytes()
        return original(name, fn, melder)
    monkeypatch.setattr(az, 'aendere', dazwischen)
    gesehen = []
    def pruefen(daten):
        gesehen.extend(daten['aufladungen'])
        raise rk.EingabeAbgewiesen('Wirklich eine zweite Zahlung?')
    assert rk.ausfuehren(zahlung, vorpruefung=pruefen) == (2, [], ['Wirklich eine zweite Zahlung?'])
    assert gesehen == [{'anbieter': 'Command Code', 'datum': '2026-12-22', 'betrag': 50}]
    assert ablage.read_bytes() == stand['bytes']
    monkeypatch.setattr(az, 'aendere', original)
    assert rk.ausfuehren(zahlung, vorpruefung=lambda d: None)[0] == 0
    assert len(rk.lade_preisliste()['aufladungen']) == 2


def test_w16_ausfuehren_liefert_meldungen(ablage, monkeypatch, capsys):
    # Nachbar: test_fund_f76e_4_betrag_eindeutig; neu: Rueckgabe ohne stdout/stderr.
    code, aus, fehler = rk.ausfuehren(['abo', 'Claude', 'A', '1.800'])
    assert code == 2 and aus == []
    assert '1800' in '\n'.join(fehler)
    assert not ablage.exists()
    assert capsys.readouterr() == ('', '')
    assert rk.main(['abo', 'Claude', 'A', '1.800']) == code
    assert capsys.readouterr().err == '\n'.join(fehler) + '\n'
    monkeypatch.setattr(az, 'aendere', lambda name, fn, melder: (melder('Schloss belegt'), False)[1])
    assert rk.ausfuehren(['zurueck']) == (3, [], ['Nicht geschrieben: Schloss belegt'])


def test_w16_main_ablage_meldungen_getrennt(ablage, monkeypatch, capsys):
    # Nachbar: ausfuehren_liefert_meldungen; neu: CLI bleibt bei Code 0/2 unveraendert.
    ablage.parent.mkdir(parents=True, exist_ok=True)
    ablage.write_text('{kaputt', encoding='utf-8')
    assert rk.main(['abo', 'Claude', 'A', '100']) == 2
    assert capsys.readouterr() == ('', 'Quelle nicht lesbar\n')
    meldungen = []
    assert rk.ausfuehren(['abo', 'Claude', 'A', '100'], ablage_meldungen=meldungen) == (
        2, [], ['Quelle nicht lesbar'])
    assert len(meldungen) == 1 and 'nicht lesbar' in meldungen[0]
    assert capsys.readouterr() == ('', '')
    original = az.aendere
    # Systemgrenze: auch eine Meldung nach erfolgreichem Schreiben bleibt CLI-intern.
    def mit_meldung(name, fn, melder):
        ergebnis = original(name, fn, melder)
        melder('Ablage-Hinweis')
        return ergebnis
    monkeypatch.setattr(az, 'aendere', mit_meldung)
    # Eigene tmp-Datei, kein versioniertes Loeschen.
    ablage.unlink()
    assert rk.main(['abo', 'Claude', 'A', '100']) == 0
    aus = capsys.readouterr()
    assert aus.err == ''
    assert aus.out == 'Geaendert: Claude A | 100.00 EUR | ab Beginn | bis offen\n'
    meldungen = []
    assert rk.ausfuehren(['abo', 'Claude', 'A', '110'], ablage_meldungen=meldungen)[0] == 0
    assert meldungen == ['Ablage-Hinweis']
    assert capsys.readouterr() == ('', '')


def test_w16_zurueck_nur_erwartete_eingabe(ablage, monkeypatch):
    # Nachbar: test_beispiel12_daten_aufladung_und_zurueck; neu: Pruefung im Schloss.
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-22T10:00:00+00:00')
    befehl('abo', 'Claude', 'A', '100')
    gesehen = rk.lade_preisliste()['journal'][-1]['zeit']
    original = az.aendere
    def mit_fremder_eingabe(name, fn, melder):
        monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-22T10:01:00+00:00')
        assert original(name, lambda d: (rk._anwenden(d, ['abo', 'Claude', 'B', '100']), d)[1], melder)
        return original(name, fn, melder)
    monkeypatch.setattr(az, 'aendere', mit_fremder_eingabe)
    code, _, fehler = rk.ausfuehren(['zurueck'], erwartete_zeit=gesehen)
    assert code == 2 and 'letzte Eingabe' in '\n'.join(fehler)
    assert [a['bezeichnung'] for a in rk.lade_preisliste()['abos']] == ['A', 'B']
    monkeypatch.setattr(az, 'aendere', original)
    zeit = rk.lade_preisliste()['journal'][-1]['zeit']
    assert rk.ausfuehren(['zurueck'], erwartete_zeit=zeit)[0] == 0
    assert [a['bezeichnung'] for a in rk.lade_preisliste()['abos']] == ['A']


@pytest.mark.parametrize('folgetag, erwartet', [(100, []), (101, []), (99, [date(2026, 12, 1)]),
                                                   (None, [date(2026, 12, 1)])])
def test_w16_indiz_utc_folgetag(folgetag, erwartet):
    # Beispiel 25; Nachbar: test_w16_indiz_null_orca (kein UTC/Ortszeit-Wechsel).
    tag = date(2026, 12, 1)
    orca = {tag: 0}
    if folgetag is not None:
        orca[tag + timedelta(days=1)] = folgetag
    assert rk.indiz({tag: 100}, orca, (tag, tag)) == (erwartet, [])


def test_w16_indiz_null_orca():
    # Nachbar: test_beispiel06_indiz; neu: Null gegen Null/positive Token.
    tag = date(2026, 12, 1)
    assert rk.indiz({tag: 0}, {tag: 0}, (tag, tag)) == ([], [])
    assert rk.indiz({tag: 1}, {tag: 0}, (tag, tag)) == ([tag], [])


@pytest.fixture(autouse=True)
def ablage(tmp_path, monkeypatch):
    # Gleicher Unterordner wie der bestehende conftest-Waechter; Schutz bleibt aktiv.
    ordner = tmp_path / "ablage_zustand"
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ordner))
    monkeypatch.setattr(rk, "_heute", lambda: date(2026, 12, 22), raising=False)
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-22T10:00:00+00:00')
    return ordner / rk.ABLAGE_NAME


def befehl(*argumente):
    assert rk.main(list(argumente)) == OK
    daten = rk.lade_preisliste()
    assert set(daten) == {"abos", "aufladbar", "aufladungen", "kurs", "journal"}
    for zeile in daten["journal"]:
        datetime.fromisoformat(zeile["zeit"])
        assert set(zeile["vorher"]) == {"abos", "aufladbar", "aufladungen", "kurs"}
    return daten


def test_beispiel11_daten_ende_claude_b():
    for name in ("A", "B", "C"):
        befehl("abo", "Claude", name, str(PREIS_CLAUDE))
    daten = befehl("ende", "Claude", "B", "2026-12-10")
    assert daten["abos"] == [
        {"anbieter": "Claude", "bezeichnung": name, "betrag": PREIS_CLAUDE,
         "ab": None, "bis": "2026-12-10" if name == "B" else None}
        for name in ("A", "B", "C")]
    assert daten["journal"][LETZTER]["eingabe"] == ["ende", "Claude", "B", "2026-12-10"]
    assert all(a["bis"] is None for a in daten["journal"][LETZTER]["vorher"]["abos"])


def test_beispiel12_daten_aufladung_und_zurueck(capsys):
    leer = rk.lade_preisliste()
    basis = befehl("abo", "Command Code", "Abo", str(PREIS_ALT), "aufladbar")
    geladen = befehl("aufladung", "Command Code", "2026-12-15", str(AUFLADUNG))
    assert geladen["aufladungen"] == [
        {"anbieter": "Command Code", "datum": "2026-12-15", "betrag": AUFLADUNG}]
    assert geladen["aufladbar"] == ["Command Code"]
    assert befehl("zurueck") == basis
    befehl("aufladung", "Command Code", "2026-12-15", "300")
    assert befehl("zurueck") == basis
    capsys.readouterr()  # Fund cr-0577-2: Aenderungszeilen vor JSON verwerfen.
    befehl("zeigen")
    aus = json.loads(capsys.readouterr().out)
    assert aus["aufladungen"] == []
    assert all("aufladung" not in z["eingabe"] for z in aus["journal"])
    assert befehl("zurueck") == leer


def test_beispiel13_daten_preiswechsel_und_abweisung(ablage, capsys):
    befehl("abo", "Agy", "Abo", "7")
    daten = befehl("abo", "Agy", "Abo", "17", "ab", "2026-12-16")
    assert daten["abos"] == [
        {"anbieter": "Agy", "bezeichnung": "Abo", "betrag": PREIS_ALT,
         "ab": None, "bis": "2026-12-15"},
        {"anbieter": "Agy", "bezeichnung": "Abo", "betrag": PREIS_NEU,
         "ab": "2026-12-16", "bis": None}]
    vorher = ablage.read_bytes()
    assert rk.main(["abo", "Agy", "Abo", "30", "ab", "2026-12-10"]) == ABGEWIESEN
    assert capsys.readouterr().err
    assert ablage.read_bytes() == vorher


def test_befehl_abo_neu_aendern_ueberschreiben(ablage):
    assert rk.main(["abo", "Testanbieter", "Abo", "10"]) == ABGEWIESEN
    assert not ablage.exists()
    basis = befehl("abo", "Testanbieter", "Abo", "10", "neu", "ab", "2026-12-01")
    daten = befehl("abo", "Testanbieter", "Abo", "17")
    erwartet = deepcopy(basis["abos"])
    erwartet[ERSTER]["betrag"] = PREIS_NEU
    assert daten["abos"] == erwartet
    daten = befehl("abo", "Testanbieter", "Abo", "30", "ab", "2026-12-16")
    daten = befehl("abo", "Testanbieter", "Abo", "17")
    assert daten["abos"][ERSTER]["betrag"] == PREIS_NEU
    assert daten["abos"][LETZTER]["betrag"] == PREIS_NEU
    befehl("ende", "Testanbieter", "Abo", "2026-12-20")
    vorher = ablage.read_bytes()
    assert rk.main(["abo", "Testanbieter", "Abo", "10", "ab", "2026-12-20"]) == ABGEWIESEN
    assert ablage.read_bytes() == vorher
    daten = befehl("abo", "Testanbieter", "Abo", "10", "ab", "2026-12-22")
    assert daten["abos"][LETZTER]["ab"] == "2026-12-22"
    assert daten["abos"][VORLETZTER]["bis"] == "2026-12-20"
    # Fund cr-6c44-3: ohne aufladbar darf keine Aufladung gebucht werden.
    assert rk.main(["aufladung", "Testanbieter", "2026-12-22", "30"]) == ABGEWIESEN


def test_befehl_ende_kurs_zeigen(ablage, capsys):
    # Pruefhinweis Runde 1: Vertrag ist ein lesbarer Zeitstempel (befehl prueft
    # fromisoformat), kein privates _jetzt oder bestimmter Zeitpunkt.
    befehl("abo", "Claude", "B", "137", "ab", "2026-12-01")
    befehl("ende", "Claude", "B", "2026-12-10")
    daten = befehl("ende", "Claude", "B", "2026-12-15")
    assert daten["abos"][ERSTER]["bis"] == "2026-12-15"
    # Fund cr-ab1f-6: Eingabe nennt die Kursrichtung ausdruecklich.
    daten = befehl("kurs", str(KURS), "usd-je-eur", "2026-12-22")
    assert daten["kurs"] == {"usd_je_eur": KURS, "datum": "2026-12-22"}
    assert daten["journal"][LETZTER]["eingabe"] == ["kurs", str(KURS), "usd-je-eur", "2026-12-22"]
    vorher = ablage.read_bytes()
    capsys.readouterr()  # Fund cr-0577-2: Aenderungszeilen vor JSON verwerfen.
    befehl("zeigen")
    aus = json.loads(capsys.readouterr().out)
    for feld in ("abos", "aufladbar", "aufladungen", "kurs"):
        assert aus[feld] == daten[feld]
    assert aus["journal"] == [{"zeit": z["zeit"], "eingabe": z["eingabe"]}
                              for z in daten["journal"]]
    assert ablage.read_bytes() == vorher
    assert befehl("zurueck")["kurs"] is None


def test_befehl_eingabe_abgewiesen_aendert_nichts(ablage, capsys):
    assert rk.main(["zurueck"]) == ABGEWIESEN
    assert not ablage.exists()
    befehl("abo", "Agy", "Abo", "10", "ab", "2026-12-16")
    vorher = ablage.read_bytes()
    falsch = [[], ["unbekannt"], ["zeigen", "extra"], ["abo", "Agy"],
              ["zurueck", "extra"], ["ende", "Agy", "fehlt", "2026-12-20"],
              ["ende", "Agy", "Abo", "2026-12-10"],
              ["aufladung", "Tippfehler", "2026-12-15", "30"],
              ["abo", "Agy", "Abo", "17", "ab", "2026-12-16"],
              ["abo", "Agy", "Abo", "17", "neu", "neu"],
              ["abo", "Agy", "Abo", "17", "ab"],
              ["abo", "Agy", "Abo", "17", "sonst"],
              ["abo", "", "Abo", "17"]]
    # Fund cr-ab1f-6: Wert/Datum mit gueltiger Einheit pruefen; alte/falsche Form abweisen.
    falsch.extend([["kurs", "0.93423", "2026-12-18"],
                   ["kurs", str(KURS), "falsch", "2026-12-18"]])
    # Fund cr-f76e-4: Dezimalkomma gilt fuer Betraege, nicht fuer den Kurs.
    falsch.append(["kurs", "10,5", "usd-je-eur", "2026-12-22"])
    for wert in ("0", "-10", "nan", "inf", "-inf", "1e999", "keine"):
        falsch.extend([["abo", "Agy", "Abo", wert],
                       ["kurs", wert, "usd-je-eur", "2026-12-22"],
                       ["aufladung", "Agy", "2026-12-22", wert]])
    for datum in ("2026-02-30", "20261216", "2026-W51-3", "kein Datum"):
        falsch.extend([["abo", "Agy", "Abo", "17", "ab", datum],
                       ["ende", "Agy", "Abo", datum], ["kurs", str(KURS), "usd-je-eur", datum],
                       ["aufladung", "Agy", datum, "30"]])
    for argumente in falsch:
        assert rk.main(argumente) == ABGEWIESEN, argumente
        assert capsys.readouterr().err, argumente
        assert ablage.read_bytes() == vorher, argumente


def test_preisliste_fehlt_oder_unlesbar(ablage, capsys):
    leer = {"abos": [], "aufladbar": [], "aufladungen": [], "kurs": None, "journal": []}
    assert rk.lade_preisliste() == leer
    assert not ablage.exists()
    befehl("abo", "Claude", "B", "137")
    gueltig = rk.lade_preisliste()
    gueltig["abos"][ERSTER]["betrag"] = None
    assert az.aendere(rk.ABLAGE_NAME, lambda _: gueltig)
    assert rk.lade_preisliste()["abos"][ERSTER]["betrag"] is None
    kaputt = [b'{', b'[]', b'{}', b'\xff',
              json.dumps({"schema": az.SCHEMA, "eintraege": {}}).encode()]
    for feld in leer:
        fremd = deepcopy(gueltig)
        fremd[feld] = "falscher Feldtyp"
        kaputt.append(json.dumps({"schema": az.SCHEMA, "eintraege": fremd}).encode())
    for feld, wert in (("betrag", True), ("betrag", "137"), ("betrag", float("nan")),
                       ("anbieter", None), ("ab", "2026-02-30"), ("bis", False)):
        fremd = deepcopy(gueltig)
        fremd["abos"][ERSTER][feld] = wert
        kaputt.append(json.dumps({"schema": az.SCHEMA, "eintraege": fremd}).encode())
    fremd = deepcopy(gueltig)
    fremd["journal"][ERSTER]["vorher"] = {}
    kaputt.append(json.dumps({"schema": az.SCHEMA, "eintraege": fremd}).encode())
    for roh in kaputt:
        ablage.write_bytes(roh)
        with pytest.raises(rk.QuelleNichtLesbar):
            rk.lade_preisliste()
        assert rk.main(["zeigen"]) == ABGEWIESEN
        assert "Quelle nicht lesbar" in capsys.readouterr().err
        assert rk.main(["abo", "Agy", "Abo", "10"]) == ABGEWIESEN
        assert ablage.read_bytes() == roh
    ablage.unlink()  # eigene nie versionierte tmp-Datei, um echten Lesefehler zu pruefen.
    ablage.mkdir()
    with pytest.raises(rk.QuelleNichtLesbar):
        rk.lade_preisliste()
    assert rk.main(["zeigen"]) == ABGEWIESEN


def test_schreibfehler_laesst_alte_datei(ablage, monkeypatch, capsys):
    befehl("abo", "Agy", "Abo", "10")
    vorher = ablage.read_bytes()

    def austausch_fehlt(quelle, ziel):
        assert Path(ziel) == ablage
        raise PermissionError("Test: Austausch verweigert")

    monkeypatch.setattr(az.os, "replace", austausch_fehlt)
    assert rk.main(["abo", "Agy", "Abo", "17"]) == SCHREIBFEHLER
    # Pruefhinweis Runde 1: Fehler muss sichtbar sein, sein Wortlaut ist frei;
    # bereits gruener Test, keine Gruen-Reparatur (V7).
    assert capsys.readouterr().err
    assert ablage.read_bytes() == vorher
    assert list(ablage.parent.glob(".abl_*.tmp")) == []


# E2b: Beispiele 1-4, 6, 9, 11-13; reine Rechnung ohne Quellenzugriffe.
FENSTER = (date(2026, 11, 21), date(2026, 12, 20))
GEGENWERT_USD = 21733.98 + 7284.86 + 25.83  # Beispiel 3, Listenpreis.
CENT_TOLERANZ = 0.005  # Beispiele nennen Geld auf einen Cent gerundet.
ANTEIL_TOLERANZ = 0.05  # Beispiele nennen Verhaeltnis auf eine Nachkommastelle.
EIN_TAG = timedelta(days=1)  # Fenstergrenzen einschliesslich, Entscheid 2.


@pytest.fixture
def preise():
    return {
        "abos": [
            {"anbieter": anbieter, "bezeichnung": name, "betrag": betrag,
             "ab": None, "bis": None}
            for anbieter, name, betrag in (
                ("Claude", "A", PREIS_CLAUDE), ("Claude", "B", PREIS_CLAUDE),
                ("Claude", "C", PREIS_CLAUDE), ("Command Code", "Abo", PREIS_ALT),
                ("Agy", "Abo", PREIS_NEU), ("opencode-go", "Abo", 29.0))],
        "aufladbar": ["Command Code"], "aufladungen": [], "kurs": None, "journal": []}


def test_beispiel01_monatspreise_dezember(preise):
    vorher = deepcopy(preise)
    kosten = rk.monatskosten(preise, 2026, 12)
    assert kosten["kennzeichnung"] == "Monatspreise laut Deiner Liste, nicht aus Rechnungen"
    for name, text in {"Claude": "411 €", "Command Code": "7 € plus Aufladungen unbekannt",
                       "Agy": "17 €", "opencode-go": "29 €", "ChatGPT/Codex": "Preis fehlt"}.items():
        assert kosten["anbieter"][name]["text"] == text
    assert kosten["anbieter"]["Command Code"]["pillen"] == ["nach eingetragenen Zahlungen"]
    assert kosten["bekannt_eur"] == 464
    assert kosten["bekannt_text"] == "464 € bekannt"
    assert kosten["belastbar"] is False
    assert kosten["status_text"] == "noch nicht belastbar"
    assert set(kosten["gruende"]) == {"Aufladungen Command Code unbekannt", "Preis ChatGPT/Codex fehlt"}
    assert preise == vorher


def test_beispiel02_ausgeschoepft_letzte_volle_woche():
    def zeit(text):
        return datetime.fromisoformat("2026-12-" + text)

    reihen = {
        "A": [(zeit("13T22:20"), 95, zeit("17T08:00")),
              (zeit("14T02:00"), 100, zeit("17T08:00")),
              (zeit("20T23:45"), 100, zeit("24T08:00"))],
        "B": [(zeit("11T18:17"), 100, zeit("15T20:00")),
              (zeit("18T17:10"), 100, zeit("22T20:00"))],
        "C": [(zeit("16T20:32"), 100, zeit("19T10:00")),
              (zeit("21T02:22"), 8, zeit("26T10:00"))]}
    stand = rk.ausgeschoepft(reihen, zeit("21T05:19"))
    assert stand["text"] == "Letzte volle Woche: 3 von 3 Claude-Konten ausgeschöpft (ab 95 %)"
    assert (stand["ausgeschoepft"], stand["gesamt"], stand["wochen"], stand["unbekannt"]) == (3, 3, 1, [])
    assert stand["pillen"] == ["vorläufig, 1 Woche in Orca"]
    for name, tage in (("A", 3.4), ("B", 4.1), ("C", 2.6)):
        woche = stand["konten"][name]["letzte_woche"]
        assert woche["tage_vor_reset"] == tage
        assert woche["max_prozent"] == 100
        assert woche["seit"] == reihen[name][ERSTER][ERSTER]
    assert stand["konten"]["A"]["letzte_woche"]["seit_text"] == "spätestens seit 13.12. 22:20 · 3,4 Tage vor dem Reset"
    assert stand["konten"]["C"]["laufende_woche"]["seit"] is None
    assert stand["konten"]["C"]["laufende_woche"]["max_prozent"] == 8
    # Unsortierte Messpunkte und laufende Wochen aendern die abgeschlossene nicht.
    reihen["A"].reverse()
    reihen["unbekannt"] = [(zeit("21T02:22"), 100, zeit("26T10:00"))]
    offen = rk.ausgeschoepft(reihen, zeit("21T05:19"))
    assert offen["ausgeschoepft"] == 3
    assert offen["gesamt"] == 4
    assert offen["unbekannt"] == ["unbekannt"]
    # Fund cr-6c44-4: auch null abgeschlossene Wochen zaehlen im Minimum.
    assert offen["wochen"] == 0
    assert offen["pillen"] == ["vorläufig, 0 Wochen in Orca"]
    assert rk.ausgeschoepft({}, zeit("21T05:19"))["wochen"] == 0
    # Fund cr-ab1f-4: reset == jetzt ist noch laufend, unter 95 ist nicht voll.
    grenze = rk.ausgeschoepft({"A": [(zeit("13T22:20"), 94, zeit("17T08:00"))]}, zeit("17T08:00"))
    assert grenze["ausgeschoepft"] == 0
    assert grenze["konten"]["A"]["laufende_woche"]["reset"] == zeit("17T08:00")
    assert grenze["konten"]["A"]["letzte_woche"] is None
    # Fund cr-6c44-4: Zwei-Wochen-Fall ohne das neue Konto mit null Wochen.
    del reihen["unbekannt"]
    for name in ("A", "B", "C"):
        reihen[name].append((zeit("01T12:00"), 8, zeit("08T12:00")))
    zwei = rk.ausgeschoepft(reihen, zeit("21T05:19"))
    assert zwei["wochen"] == 2
    assert zwei["pillen"] == []
    assert zwei["ausgeschoepft"] == 3


def test_beispiel03_claude_verhaeltnis_und_annahmerechnung(preise):
    assert rk.fenster(date(2026, 12, 21)) == FENSTER
    assert rk.fenster(date(2027, 1, 1)) == (date(2026, 12, 2), date(2026, 12, 31))
    wert = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER,
                         auffaellige_tage=[date(2026, 12, 18)])
    assert wert["status"] == "zahl"
    assert wert["wert"] == pytest.approx(66.9, abs=ANTEIL_TOLERANZ)
    assert wert["preis_eur"] == pytest.approx(405.37, abs=CENT_TOLERANZ)
    assert wert["gegenwert_eur"] == pytest.approx(27134.41, abs=CENT_TOLERANZ)
    assert wert["text"] == "1 € echt = 66,9 € Gegenwert"
    assert wert["gruende"] == []
    # W16: Ordnungszahl nur bei bestaetigter Orca-Kontenzahl; Rechenwerte unveraendert.
    annahme = rk.annahme_weiteres_konto(preise, wert, FENSTER, konten_zahl=3)
    assert annahme["gegenwert_eur"] == pytest.approx(9044.80, abs=CENT_TOLERANZ)
    assert annahme["preis_eur"] == pytest.approx(135.12, abs=CENT_TOLERANZ)
    assert annahme["text"] == "Nutzt Du ein viertes Konto so voll wie ein Durchschnitts-Konto, sind es rund 9.045 € Gegenwert je 30 Tage"
    preise["kurs"] = {"usd_je_eur": 2.0, "datum": "2026-12-18"}
    assert rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)["gegenwert_eur"] == GEGENWERT_USD / 2


def test_beispiel04_summenregel_erfasst():
    # Beispiel 4 nennt nur Opus einzeln: den Rest nicht einem Modell erfinden.
    claude = {"Opus": 6314.64, "übrige Claude-Modelle": 7954.03 - 6314.64}
    uebrige = dict(zip(("openai/gpt-6.1-sol", "commandcode/z-ai/glm-5.3-flash",
                       "commandcode/deepseek/deepseek-v4.1-flash", "openai/gpt-6.1-terra",
                       "opencode-go/glm-5.3-flash", "opencode-go/deepseek-v4.1-flash"),
                      (419.19, 75.93, 70.22, 54.29, 5.63, 5.23)))
    uebrige["agy/gemini-4-neon-*"] = None
    ergebnis = rk.summe_kacheln(claude, 7954.03, uebrige)
    assert ergebnis["claude_usd"] == pytest.approx(7954.03)
    assert ergebnis["erfasst_usd"] == pytest.approx(8584.52, abs=CENT_TOLERANZ)
    assert ergebnis["summe_text"] == "erfasst 8.585 $"
    assert ergebnis["vorwoche_summe_text"] == "nicht belastbar"
    assert ergebnis["pille"] == "übrige Anbieter: Vollständigkeit nicht geprüft"
    assert ergebnis["ohne_preis_text"] == "ohne Preis: agy/gemini-4-neon-*"
    assert ergebnis["claude_anteile"] == pytest.approx({
        "Opus": 6314.64 / 7954.03, "übrige Claude-Modelle": (7954.03 - 6314.64) / 7954.03})
    assert ergebnis["claude_vorwoche_veraenderung"] == pytest.approx(0)
    auffaellig = rk.summe_kacheln(claude, None, uebrige,
                                [date(2026, 12, tag) for tag in (18, 19, 20)])
    assert auffaellig["pille"] == "übrige Anbieter unvollständig (18.–20.12.)"
    assert auffaellig["claude_vorwoche_veraenderung"] is None
    leer = rk.summe_kacheln({}, 0, {}, modelle_ohne_preis=["ohne Zuordnung"])
    assert leer["claude_anteile"] == {}
    assert leer["claude_vorwoche_veraenderung"] is None
    assert leer["ohne_preis_text"] == "ohne Preis: ohne Zuordnung"


def test_beispiel06_indiz_regel(preise):
    tage = [FENSTER[ERSTER] + EIN_TAG * offset for offset in range(30)]
    orca = dict.fromkeys(tage, 100)
    langfuse = dict.fromkeys(tage, 64)
    langfuse.update({date(2026, 12, 18): 41, date(2026, 12, 19): 0})
    del langfuse[date(2026, 12, 20)]
    auffaellig, fehlt = rk.indiz(langfuse, orca, FENSTER)
    assert auffaellig == [date(2026, 12, tag) for tag in (18, 19, 20)]
    assert fehlt == []
    for anbieter in ("Command Code", "opencode-go"):
        wert = rk.verhaeltnis(preise, anbieter, 293.40, FENSTER, auffaellige_tage=auffaellig)
        assert wert["status"] == "nicht_belastbar"
        assert wert["wert"] is None
        assert "Indiz auffällig 18.–20.12." in wert["gruende"]
    assert rk.verhaeltnis(preise, "opencode-go", 293.40, FENSTER)["pillen"] == ["Schätzwert, Vollständigkeit nicht geprüft"]
    del orca[date(2026, 12, 15)]
    assert rk.indiz(langfuse, orca, FENSTER)[LETZTER] == [date(2026, 12, 15)]
    # Exakt halber Wert ist unauffaellig; Orca 0 ist vorhanden, kein fehlender Tag.
    assert rk.indiz({tage[ERSTER]: 50}, {tage[ERSTER]: 100}, (tage[ERSTER], tage[ERSTER])) == ([], [])
    assert rk.indiz({}, {tage[ERSTER]: 0}, (tage[ERSTER], tage[ERSTER])) == ([], [])
    bereiche = [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 18)]
    assert "Indiz auffällig 30.11.–02.12., 18.12." in rk.verhaeltnis(
        preise, "opencode-go", 293.40, FENSTER, auffaellige_tage=bereiche)["gruende"]


def test_beispiel09_orca_tag_fehlt(preise):
    for anbieter in ("Claude", "opencode-go"):
        wert = rk.verhaeltnis(preise, anbieter, GEGENWERT_USD, FENSTER,
                             fehlende_orca_tage=[date(2026, 12, 15)])
        assert wert["status"] == "nicht_belastbar"
        assert wert["wert"] is None
        assert wert["text"] == "noch nicht belastbar, Orca-Tag fehlt"
        assert rk.annahme_weiteres_konto(preise, wert, FENSTER) is None


def test_beispiel11_tagesanteil_und_verhaeltnis(preise):
    preise["abos"][1]["bis"] = "2026-12-10"  # Beispiel 11: nur B endet.
    assert rk.monatskosten(preise, 2026, 12)["anbieter"]["Claude"]["abo_eur"] == 411
    wert = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)
    assert wert["preis_eur"] == pytest.approx(360.33, abs=CENT_TOLERANZ)
    assert wert["wert"] == pytest.approx(75.3, abs=ANTEIL_TOLERANZ)
    assert wert["text"] == "1 € echt = 75,3 € Gegenwert"
    preise["abos"].append({"anbieter": "Claude", "bezeichnung": "Alt", "betrag": PREIS_CLAUDE,
                           "ab": None, "bis": "2026-11-20"})
    assert rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER) == wert
    preise["abos"][ERSTER]["ab"] = "2026-12-20"
    assert rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)["preis_eur"] == pytest.approx(137 * 51 / (365 / 12))
    for abo in preise["abos"]:
        abo["bis"] = "2026-11-20"
        abo["ab"] = None
    assert rk.monatskosten(preise, 2026, 12)["anbieter"]["Claude"]["text"] == "kein aktives Abo"


def test_beispiel12_text_und_schaetzwert(preise):
    wert = rk.verhaeltnis(preise, "Command Code", 1076.74, FENSTER)
    assert wert["status"] == "nicht_belastbar"
    assert wert["gruende"] == ["Aufladungen unbekannt"]
    preise["aufladungen"] = [{"anbieter": "Command Code", "datum": "2026-12-15", "betrag": AUFLADUNG},
                              {"anbieter": "Command Code", "datum": "2026-11-20", "betrag": AUFLADUNG},
                              {"anbieter": "Command Code", "datum": "2026-12-21", "betrag": AUFLADUNG}]
    monat = rk.monatskosten(preise, 2026, 12)["anbieter"]["Command Code"]
    assert monat["text"] == "7 € + 60 € eingetragene Aufladungen"
    assert monat["pillen"] == ["nach eingetragenen Zahlungen"]
    wert = rk.verhaeltnis(preise, "Command Code", 1076.74, FENSTER)
    assert wert["status"] == "schaetzwert"
    assert wert["wert"] is not None
    assert wert["preis_eur"] == pytest.approx(7 * 30 / (365 / 12) + 30)
    assert wert["pillen"] == ["Schätzwert, Vollständigkeit nicht geprüft", "nach eingetragenen Zahlungen"]
    preise["aufladungen"] = preise["aufladungen"][:1]
    assert rk.monatskosten(preise, 2026, 12)["anbieter"]["Command Code"]["text"] == "7 € + 30 € eingetragene Aufladungen"


def test_beispiel13_monatsbetrag_und_fensterpreis(preise):
    preise["abos"] = [a for a in preise["abos"] if a["anbieter"] != "Agy"]
    preise["abos"].extend([
        {"anbieter": "Agy", "bezeichnung": "Abo", "betrag": PREIS_ALT, "ab": None, "bis": "2026-12-15"},
        {"anbieter": "Agy", "bezeichnung": "Abo", "betrag": PREIS_NEU, "ab": "2026-12-16", "bis": None}])
    dezember = rk.monatskosten(preise, 2026, 12)["anbieter"]["Agy"]
    assert dezember["text"] == "7 €"
    assert dezember["hinweise"] == ["Preiswechsel im Monat"]
    assert rk.monatskosten(preise, 2027, 1)["anbieter"]["Agy"]["text"] == "17 €"
    wert = rk.verhaeltnis(preise, "Agy", 293.40, FENSTER)
    assert wert["preis_eur"] == pytest.approx(8.55, abs=CENT_TOLERANZ)
    assert wert["status"] == "schaetzwert"
    # Derselbe Identitaets-/Tarifwechsel fuer die Annahme: nicht zwei Konten.
    claude = deepcopy(preise)
    claude["abos"] = [dict(a, anbieter="Claude") for a in preise["abos"] if a["anbieter"] == "Agy"]
    gerechnet = rk.verhaeltnis(claude, "Claude", GEGENWERT_USD, FENSTER)
    annahme = rk.annahme_weiteres_konto(claude, gerechnet, FENSTER)
    assert annahme["gegenwert_eur"] == gerechnet["gegenwert_eur"]
    assert annahme["preis_eur"] == pytest.approx(17 * 30 / (365 / 12))
    assert "ein weiteres Konto" in annahme["text"]


def test_preis_fehlt_nie_null(preise):
    assert rk.verhaeltnis(preise, "ChatGPT/Codex", 5741.68, FENSTER)["status"] == "preis_fehlt"
    for abo in preise["abos"]:
        if abo["anbieter"] == "Claude":
            abo["betrag"] = None
    monat = rk.monatskosten(preise, 2026, 12)["anbieter"]["Claude"]
    assert monat["abo_eur"] is None
    assert monat["text"] == "Preis fehlt"
    wert = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)
    assert wert["status"] == "preis_fehlt"
    assert wert["preis_eur"] is None
    assert wert["wert"] is None
    assert wert["text"] == "Preis fehlt"
    ohne = rk.verhaeltnis(preise, "Agy", None, FENSTER, modelle_ohne_preis=["agy/gemini"])
    assert ohne["status"] == "gegenwert_nicht_berechnet"
    assert ohne["text"] == "Gegenwert nicht berechnet (Preistabelle ohne Preis)"
    assert ohne["gegenwert_eur"] is None
    assert ohne["pillen"] == ["ohne Preis: agy/gemini"]
    neu = {"anbieter": "Testanbieter", "bezeichnung": "Abo", "betrag": PREIS_ALT, "ab": None, "bis": None}
    preise["abos"].append(neu)
    assert rk.monatskosten(preise, 2026, 12)["anbieter"]["Testanbieter"]["text"] == "7 €"
    assert rk.verhaeltnis(preise, "Testanbieter", None, FENSTER)["status"] == "gegenwert_nicht_zuordenbar"
    assert rk.verhaeltnis(preise, "Testanbieter", None, FENSTER)["text"] == "Gegenwert nicht zuordenbar"
    preise["abos"] = [dict(neu, anbieter="Claude", bis="2026-11-20")]
    # Fund cr-f76e-2: bekannter Preis, aber kein aktives Abo im Fenster.
    assert rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)["status"] == "kein_aktives_abo"


# E2c: betroffene Dateien scripts/cockpit_realkosten.py und diese Testdatei.
# Abhaengigkeiten: ablage_zustand (unveraendert), reine Rechen-Fixtures;
# weitere Schreibziele/Abhaengigkeitsaenderungen: leer.
# Verify RED: vor jedem Test steht der konkret gefangene Verhaltensfehler.

# Fund 0577-1: beendete/kuenftige Abos werden ohne ab still ueberschrieben.
def test_fund_0577_1_beendetes_abo_ohne_ab_abgewiesen(ablage, capsys):
    befehl("abo", "Claude", "B", "137")
    befehl("ende", "Claude", "B", "2026-12-10")
    befehl("abo", "Claude", "Zukunft", "137", "ab", "2027-02-01")
    for name in ("B", "Zukunft"):
        vorher = ablage.read_bytes()
        capsys.readouterr()
        assert rk.main(["abo", "Claude", name, "200"]) == ABGEWIESEN
        aus = capsys.readouterr()
        assert "ab <Datum>" in aus.err
        assert "Geaendert:" not in aus.out
        assert ablage.read_bytes() == vorher


# Fund 0577-2: Preiskorrektur trifft Zukunftstarif statt laufenden Tarif;
# erfolgreiche Abo-/Ende-Aenderungen werden nicht erst nach Schreiben bestaetigt.
def test_fund_0577_2_abo_ohne_ab_aendert_laufenden(ablage, capsys, monkeypatch):
    befehl("abo", "Agy", "Abo", "10")
    erste_ausgabe = capsys.readouterr().out
    befehl("abo", "Agy", "Abo", "17", "ab", "2027-02-01")
    wechsel_ausgabe = capsys.readouterr().out
    daten = befehl("abo", "Agy", "Abo", "12")
    assert daten["abos"][ERSTER]["betrag"] == 12
    assert daten["abos"][ERSTER]["bis"] == "2027-01-31"
    assert daten["abos"][LETZTER]["betrag"] == 17
    assert capsys.readouterr().out.splitlines() == [
        "Geaendert: Agy Abo | 12.00 EUR | ab Beginn | bis 2027-01-31"]
    assert erste_ausgabe.splitlines() == [
        "Geaendert: Agy Abo | 10.00 EUR | ab Beginn | bis offen"]
    assert wechsel_ausgabe.splitlines() == [
        "Geaendert: Agy Abo | 10.00 EUR | ab Beginn | bis 2027-01-31",
        "Geaendert: Agy Abo | 17.00 EUR | ab 2027-02-01 | bis offen"]
    befehl("ende", "Agy", "Abo", "2027-02-28")
    assert capsys.readouterr().out.splitlines() == [
        "Geaendert: Agy Abo | 17.00 EUR | ab 2027-02-01 | bis 2027-02-28"]
    vorher = ablage.read_bytes()
    assert rk.main(["abo", "Agy", "Abo", "30", "ab", "2027-02-01"]) == ABGEWIESEN
    assert "Geaendert:" not in capsys.readouterr().out
    assert ablage.read_bytes() == vorher

    def austausch_fehlt(quelle, ziel):
        raise PermissionError("Test: Austausch verweigert")

    monkeypatch.setattr(az.os, "replace", austausch_fehlt)
    for argumente in (["abo", "Agy", "Abo", "13"],
                      ["ende", "Agy", "Abo", "2027-03-01"]):
        assert rk.main(argumente) == SCHREIBFEHLER
        aus = capsys.readouterr()
        assert aus.err
        assert "Geaendert:" not in aus.out
        assert ablage.read_bytes() == vorher


# Fund 6c44-1: veraltete volle Woche zaehlt weiter als aktuell ausgeschoepft.
def test_fund_6c44_1_alte_woche_unbekannt():
    jetzt = datetime(2027, 1, 10, 12)
    frisch = datetime(2027, 1, 8, 12)
    alt = datetime(2026, 12, 22, 12)
    reihen = {name: [(reset - EIN_TAG, 100, reset)]
              for name, reset in (("A", frisch), ("B", alt), ("C", frisch))}
    stand = rk.ausgeschoepft(reihen, jetzt)
    assert stand["konten"]["B"]["letzte_woche"] is None
    assert stand["unbekannt"] == ["B"]
    # Fund cr-91af9560e9cc-cd6de64-7: unbekannte Konten im Text benennen.
    assert stand["text"] == "Letzte volle Woche: 2 von 3 Claude-Konten ausgeschöpft (ab 95 %), 1 unbekannt"
    assert stand["wochen"] == 1  # Vorhandene alte Wochen bleiben gezaehlt.
    grenze = jetzt - timedelta(days=7)  # Plan: 10.080 Minuten, strikt <.
    for reset, erwartet in ((grenze, None), (grenze + timedelta(hours=1), 100)):
        woche = rk.ausgeschoepft({"B": [(reset - EIN_TAG, 100, reset)]}, jetzt)
        letzte = woche["konten"]["B"]["letzte_woche"]
        assert (letzte["max_prozent"] if letzte else None) == erwartet


# Fund 6c44-2: durch drei Konten statt 80 Konto-Tage geteilt; beendetes
# Konto bestimmt weiterhin Benennung und Preis am Fensterende.
def test_fund_6c44_2_annahme_konto_tage(preise):
    preise["abos"][1]["bis"] = "2026-12-10"
    wert = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)
    annahme = rk.annahme_weiteres_konto(preise, wert, FENSTER)
    assert annahme["gegenwert_eur"] == pytest.approx(10175.40, abs=CENT_TOLERANZ)
    assert annahme["preis_eur"] == pytest.approx(135.12, abs=CENT_TOLERANZ)
    assert "ein weiteres Konto" in annahme["text"]
    # Ein anderer Preis des beendeten Kontos darf den aktuellen nicht veraendern.
    preise["abos"][1]["betrag"] = 90
    assert rk.annahme_weiteres_konto(preise, wert, FENSTER)["preis_eur"] == annahme["preis_eur"]
    for abo in preise["abos"]:
        abo["bis"] = "2026-12-19"
    assert rk.annahme_weiteres_konto(preise, wert, FENSTER) is None


# Fund 6c44-3: unsichtbare Aufladung bei nicht aufladbarem Anbieter akzeptiert.
def test_fund_6c44_3_aufladung_nur_aufladbar(ablage, capsys):
    befehl("abo", "Agy", "Abo", "17")
    vorher = ablage.read_bytes()
    capsys.readouterr()
    assert rk.main(["aufladung", "Agy", "2026-12-15", "30"]) == ABGEWIESEN
    aus = capsys.readouterr()
    assert "aufladbar" in aus.err and "abo" in aus.err
    assert "Geaendert:" not in aus.out
    assert ablage.read_bytes() == vorher
    befehl("abo", "Agy", "Abo", "17", "aufladbar")
    assert befehl("aufladung", "Agy", "2026-12-15", "30")["aufladungen"] == [
        {"anbieter": "Agy", "datum": "2026-12-15", "betrag": AUFLADUNG}]


# Fund 6c44-4: neues Konto mit null abgeschlossenen Wochen fehlt im Minimum.
def test_fund_6c44_4_vorlaeufig_mit_konto_ohne_woche():
    jetzt = datetime(2026, 12, 22, 12)
    resets = (datetime(2026, 12, 10, 12), datetime(2026, 12, 17, 12))
    reihen = {name: [(reset - EIN_TAG, 100, reset) for reset in resets]
              for name in ("A", "B", "C")}
    reihen["D"] = [(jetzt - EIN_TAG, 40, datetime(2026, 12, 24, 12))]
    stand = rk.ausgeschoepft(reihen, jetzt)
    assert stand["wochen"] == 0
    assert stand["pillen"] == ["vorläufig, 0 Wochen in Orca"]
    assert stand["unbekannt"] == ["D"]
    assert stand["ausgeschoepft"] == 3


# Fund 6c44-5: Sekundenabweichungen spalten dieselbe Woche und verlieren 100 %.
def test_fund_6c44_5_reset_auf_stunde():
    reset = datetime(2026, 12, 17, 8)
    seit = datetime(2026, 12, 14, 8)
    punkte = [(seit, 100, reset),
              (seit - EIN_TAG, 40, reset + timedelta(seconds=1)),
              (seit - EIN_TAG, 30, reset - timedelta(seconds=1))]
    stand = rk.ausgeschoepft({"A": punkte}, datetime(2026, 12, 21, 12))
    woche = stand["konten"]["A"]["letzte_woche"]
    assert woche["max_prozent"] == 100
    assert woche["reset"] == reset
    assert woche["tage_vor_reset"] == 3.0
    assert stand["wochen"] == 1
    # Fund cr-ab1f-3/4: keine Rundung, der rohe Reset steuert den Abschluss.
    for minuten in (29, 30):
        roh = datetime(2026, 12, 17, 7, minuten)
        stand = rk.ausgeschoepft({"A": [(seit, 100, roh)]}, reset)
        assert stand["konten"]["A"]["letzte_woche"]["reset"] == roh
    for roh in (reset, reset + timedelta(seconds=1)):
        stand = rk.ausgeschoepft({"A": [(seit, 100, roh)]}, reset)
        assert stand["konten"]["A"]["letzte_woche"] is None
        assert stand["konten"]["A"]["laufende_woche"]["reset"] == roh


# Fund 6c44-6: Aufladung im Fenster ohne aktiven Tarif wird als Preis fehlt gewertet.
def test_fund_6c44_6_nur_aufladung_im_fenster(preise):
    for abo in preise["abos"]:
        if abo["anbieter"] == "Command Code":
            abo["bis"] = "2026-11-20"
    preise["aufladungen"] = [
        {"anbieter": "Command Code", "datum": "2026-12-15", "betrag": AUFLADUNG},
        {"anbieter": "Command Code", "datum": "2026-11-20", "betrag": AUFLADUNG},
        {"anbieter": "Command Code", "datum": "2026-12-21", "betrag": AUFLADUNG}]
    wert = rk.verhaeltnis(preise, "Command Code", 1076.74, FENSTER)
    assert wert["preis_eur"] == AUFLADUNG
    assert wert["status"] == "schaetzwert"
    assert wert["text"] == "1 € echt = 33,5 € Gegenwert"
    assert "nach eingetragenen Zahlungen" in wert["pillen"]
    ohne_eintrag = deepcopy(preise)
    ohne_eintrag["abos"] = [a for a in preise["abos"] if a["anbieter"] != "Command Code"]
    assert rk.verhaeltnis(ohne_eintrag, "Command Code", 1076.74, FENSTER)["status"] == "preis_fehlt"
    unbekannt = deepcopy(preise)
    unbekannt["abos"].append({"anbieter": "Command Code", "bezeichnung": "Unbekannt",
                              "betrag": None, "ab": "2026-12-01", "bis": None})
    assert rk.verhaeltnis(unbekannt, "Command Code", 1076.74, FENSTER)["status"] == "preis_fehlt"
    preise["aufladungen"] = []
    # Fund cr-f76e-2: weder aktives Abo noch Aufladung, Preis aber bekannt.
    assert rk.verhaeltnis(preise, "Command Code", 1076.74, FENSTER)["status"] == "kein_aktives_abo"


# E2d: nur diese Datei und scripts/cockpit_realkosten.py; Abhaengigkeit
# ablage_zustand bleibt unveraendert, weitere Schreibziele: leer.
# Verify RED cr-ab1f-1: Ende vor Zukunftstarif wird abgewiesen statt bereinigt.
def test_fund_ab1f_1_ende_vor_kuenftigem_preiswechsel(ablage, capsys):
    befehl("abo", "Agy", "Abo", "10")
    befehl("abo", "Agy", "Abo", "17", "ab", "2027-02-01")
    basis = befehl("abo", "Claude", "A", "137")  # Verschobener Listenplatz ist keine Aenderung.
    capsys.readouterr()
    daten = befehl("ende", "Agy", "Abo", "2026-12-31")
    assert daten["abos"] == [dict(basis["abos"][ERSTER], bis="2026-12-31"),
                              basis["abos"][LETZTER]]
    assert capsys.readouterr().out.splitlines() == [
        "Geaendert: Agy Abo | 10.00 EUR | ab Beginn | bis 2026-12-31",
        "Verworfen: Agy Abo | 17.00 EUR | ab 2027-02-01 | bis offen"]
    assert befehl("zurueck") == basis
    # Beim Entfernen darf ein schon frueher beendeter Zieltarif nicht laenger werden.
    befehl("abo", "Agy", "Beendet", "10")
    befehl("ende", "Agy", "Beendet", "2026-12-10")
    basis = befehl("abo", "Agy", "Beendet", "17", "ab", "2027-02-01")
    capsys.readouterr()
    daten = befehl("ende", "Agy", "Beendet", "2026-12-31")
    assert [a["bis"] for a in daten["abos"] if a["bezeichnung"] == "Beendet"] == ["2026-12-10"]
    assert capsys.readouterr().out.splitlines() == [
        "Verworfen: Agy Beendet | 17.00 EUR | ab 2027-02-01 | bis offen"]
    assert befehl("zurueck") == basis
    befehl("abo", "Agy", "Zukunft", "10", "ab", "2027-03-01")
    vorher = ablage.read_bytes()
    assert rk.main(["ende", "Agy", "Zukunft", "2026-12-31"]) == ABGEWIESEN
    assert ablage.read_bytes() == vorher


# Verify RED cr-ab1f-2: laufend wird der alte statt des neuen Resets gewaehlt.
def test_fund_ab1f_2_vorgezogener_reset():
    jetzt = datetime(2026, 12, 22, 12)
    wechsel = datetime(2026, 12, 22, 10)
    for seit, alter_reset, neuer_reset, tage in (
        (datetime(2026, 12, 22, 1), datetime(2026, 12, 24, 8), datetime(2026, 12, 28, 8), 0.4),
        (datetime(2026, 12, 20, 10), datetime(2026, 12, 28, 8), datetime(2026, 12, 26, 8), 2.0)):
        punkte = [(wechsel, 5, neuer_reset), (seit, 100, alter_reset)]
        stand = rk.ausgeschoepft({"A": punkte}, jetzt)
        laufend = stand["konten"]["A"]["laufende_woche"]
        assert (laufend["max_prozent"], laufend["reset"]) == (5, neuer_reset)
        letzte = stand["konten"]["A"]["letzte_woche"]
        assert (letzte["max_prozent"], letzte["reset"], letzte["tage_vor_reset"]) == (100, wechsel, tage)
        assert letzte["seit"] == seit
        assert (stand["ausgeschoepft"], stand["wochen"]) == (1, 1)
        assert rk.ausgeschoepft({"A": punkte}, datetime(2026, 12, 25, 12))["wochen"] == 1
    # Punkte der alten Gruppe ab dem Wechsel und nach jetzt/ihrem Reset zaehlen nicht.
    punkte = [(seit, 40, alter_reset), (wechsel, 100, alter_reset),
              (wechsel, 5, neuer_reset), (wechsel + timedelta(minutes=1), 5, neuer_reset),
              (alter_reset + EIN_TAG, 100, alter_reset)]
    stand = rk.ausgeschoepft({"A": punkte}, jetzt)
    assert stand["konten"]["A"]["letzte_woche"]["max_prozent"] == 40


# Verify RED cr-ab1f-3: Sekunden um :30 erzeugen zwei statt einer Woche.
def test_fund_ab1f_3_halbe_stunde_eine_woche():
    seit = datetime(2026, 12, 14, 8)
    reset = datetime(2026, 12, 17, 7, 29, 59)
    spaeter = datetime(2026, 12, 17, 7, 30, 1)
    jetzt = datetime(2026, 12, 21, 12)
    punkte = [(seit, 100, reset), (seit + EIN_TAG, 40, spaeter)]
    stand = rk.ausgeschoepft({"A": punkte}, jetzt)
    assert stand["wochen"] == 1
    assert stand["konten"]["A"]["letzte_woche"]["max_prozent"] == 100
    assert stand["konten"]["A"]["letzte_woche"]["reset"] == spaeter
    # Nachbar-Toleranz ist transitiv, nicht Abstand zum ersten Reset.
    punkte.append((seit + 2 * EIN_TAG, 30, spaeter + timedelta(minutes=59)))
    assert rk.ausgeschoepft({"A": punkte}, jetzt)["wochen"] == 1
    punkte = [(seit, 100, reset), (seit + EIN_TAG, 40, reset + timedelta(hours=1))]
    assert rk.ausgeschoepft({"A": punkte}, jetzt)["wochen"] == 2


# Verify RED cr-ab1f-4: Rundung schliesst eine noch laufende Woche zu frueh.
def test_fund_ab1f_4_reset_nicht_gerundet():
    reset = datetime(2026, 12, 22, 8, 29)
    seit = datetime(2026, 12, 22, 8, 5)
    punkte = [(seit, 95, reset), (reset + timedelta(minutes=1), 100, reset)]
    for jetzt in (datetime(2026, 12, 22, 8, 10), reset):
        stand = rk.ausgeschoepft({"A": punkte}, jetzt)
        assert stand["konten"]["A"]["letzte_woche"] is None
        woche = stand["konten"]["A"]["laufende_woche"]
        assert woche["reset"] == reset
        assert woche["tage_vor_reset"] >= 0
        assert (stand["wochen"], stand["ausgeschoepft"]) == (0, 0)
    stand = rk.ausgeschoepft({"A": punkte}, reset + EIN_TAG)
    assert stand["konten"]["A"]["letzte_woche"]["max_prozent"] == 95


# Verify RED cr-ab1f-5: leere bekannte Betraege werden als 0 EUR dargestellt.
def test_fund_ab1f_5_ohne_preis_nie_null(ablage):
    liste = rk.lade_preisliste()
    assert not ablage.exists()
    for daten in (liste, dict(liste, abos=[
            {"anbieter": "Agy", "bezeichnung": "Abo", "betrag": None, "ab": None, "bis": None}])):
        kosten = rk.monatskosten(daten, 2026, 12)
        assert kosten["bekannt_eur"] is None
        assert kosten["bekannt_text"] == "Preis fehlt"
    liste["aufladungen"] = [{"anbieter": "Agy", "datum": "2026-12-15", "betrag": AUFLADUNG}]
    kosten = rk.monatskosten(liste, 2026, 12)
    assert kosten["bekannt_eur"] == AUFLADUNG
    assert kosten["bekannt_text"] == "30 € bekannt"


# Verify RED cr-ab1f-6: kurs akzeptiert keine Einheit und speichert die falsche Richtung.
def test_fund_ab1f_6_kurs_mit_einheit(ablage, capsys, preise):
    for wert, einheit, gespeichert in (("1.0704", "usd-je-eur", 1.0704),
                                     ("0.93423", "eur-je-usd", 1 / 0.93423)):
        capsys.readouterr()
        daten = befehl("kurs", wert, einheit, "2026-12-18")
        assert daten["kurs"] == {"usd_je_eur": gespeichert, "datum": "2026-12-18"}
        assert capsys.readouterr().out == f"Kurs: {gespeichert:.4f} USD je EUR | 2026-12-18\n"
        preise["kurs"] = daten["kurs"]
        assert rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)["text"] == "1 € echt = 66,9 € Gegenwert"
    for argumente in (["kurs", "0.93423", "2026-12-18"],
                      ["kurs", "0.93423", "falsch", "2026-12-18"]):
        vorher = ablage.read_bytes()
        assert rk.main(argumente) == ABGEWIESEN
        assert capsys.readouterr().err
        assert ablage.read_bytes() == vorher


# E2e: beruehrte Dateien: diese Datei und scripts/cockpit_realkosten.py.
# Abhaengigkeit ablage_zustand unveraendert; weitere Schreibziele: leer.
# Verify RED Fund f76e-1: bekannte, aber inaktive Abos ergeben Preis fehlt.
def test_fund_f76e_1_summe_kein_aktives_abo():
    liste = rk.lade_preisliste()
    liste["abos"] = [
        {"anbieter": name, "bezeichnung": "Abo", "betrag": PREIS_ALT,
         "ab": "2026-12-01", "bis": None} for name in rk.BEKANNTE_ANBIETER]
    kosten = rk.monatskosten(liste, 2026, 11)
    assert kosten["bekannt_text"] == "kein aktives Abo"
    assert kosten["bekannt_eur"] is None
    assert kosten["gruende"] == [] and kosten["belastbar"] is True
    assert all(a["text"] == "kein aktives Abo" for a in kosten["anbieter"].values())
    liste["abos"].append({"anbieter": "Claude", "bezeichnung": "Unbekannt",
                          "betrag": None, "ab": None, "bis": None})
    assert rk.monatskosten(liste, 2026, 11)["bekannt_text"] == "Preis fehlt"
    liste["abos"] = []
    assert rk.monatskosten(liste, 2026, 11)["bekannt_text"] == "Preis fehlt"


# Verify RED Fund f76e-2: bekannte inaktive Abos werden als fehlender Preis gewertet.
def test_fund_f76e_2_verhaeltnis_kein_aktives_abo():
    liste = rk.lade_preisliste()
    zeitraum = rk.fenster(date(2026, 12, 22))
    for ab, bis in (("2026-12-22", None), (None, "2026-11-20")):
        liste["abos"] = [{"anbieter": "ChatGPT/Codex", "bezeichnung": "Plus",
                           "betrag": 83, "ab": ab, "bis": bis}]
        for gegenwert, fehlend in ((5741.68, ()), (None, [zeitraum[ERSTER]])):
            wert = rk.verhaeltnis(liste, "ChatGPT/Codex", gegenwert, zeitraum,
                                 fehlende_orca_tage=fehlend)
            assert wert["status"] == "kein_aktives_abo"
            assert wert["text"] == "kein aktives Abo"
            assert wert["wert"] is None and wert["preis_eur"] is None
            assert wert["gruende"] == ["kein aktives Abo"]
        liste["abos"][ERSTER]["betrag"] = None
        assert rk.verhaeltnis(liste, "ChatGPT/Codex", 5741.68, zeitraum)["status"] == "preis_fehlt"
    liste["abos"][ERSTER].update(anbieter="Unbekannt", betrag=100)
    assert rk.verhaeltnis(liste, "Unbekannt", None, zeitraum)["status"] == "gegenwert_nicht_zuordenbar"
    liste["abos"][ERSTER].update(anbieter="ChatGPT/Codex", ab=None, bis=None, betrag=None)
    assert rk.verhaeltnis(liste, "ChatGPT/Codex", 5741.68, zeitraum)["status"] == "preis_fehlt"


# Verify RED Fund f76e-3: beendetes aufladbares Abo erzeugt weiter Unbekannt-Pille.
def test_fund_f76e_3_beendet_aufladbar_belastbar(preise):
    preise["abos"].append({"anbieter": "ChatGPT/Codex", "bezeichnung": "Plus",
                           "betrag": 83, "ab": None, "bis": None})
    for abo in preise["abos"]:
        if abo["anbieter"] == "Command Code":
            abo["bis"] = "2026-12-31"
    kosten = rk.monatskosten(preise, 2027, 1)
    zeile = kosten["anbieter"]["Command Code"]
    assert zeile["text"] == "kein aktives Abo"
    assert zeile["pillen"] == []
    assert kosten["gruende"] == [] and kosten["belastbar"] is True
    preise["aufladungen"] = [{"anbieter": "Command Code", "datum": "2027-01-15", "betrag": AUFLADUNG}]
    zeile = rk.monatskosten(preise, 2027, 1)["anbieter"]["Command Code"]
    assert zeile["text"] == "kein aktives Abo + 30 € eingetragene Aufladungen"
    assert zeile["pillen"] == ["nach eingetragenen Zahlungen"]
    assert rk.monatskosten(preise, 2026, 12)["anbieter"]["Command Code"]["text"] == "7 € plus Aufladungen unbekannt"


# Verify RED Fund f76e-4: 1.000 wird als 1 EUR gespeichert statt abgewiesen.
def test_fund_f76e_4_betrag_eindeutig(ablage, capsys):
    befehl("abo", "Command Code", "Abo", "7", "aufladbar")
    falsch = {"1.000": "1000", "1,000": "1000", "1.000,50": "1000,50",
              "1_000": None, "1 000": None, "1e3": None, "+10": None,
              "10.": None, ".50": None, "10.1234": None}
    for eingabe, hinweis in falsch.items():
        for argumente in (["abo", "Command Code", "Abo", eingabe],
                          ["aufladung", "Command Code", "2026-12-15", eingabe]):
            vorher = ablage.read_bytes()
            capsys.readouterr()
            assert rk.main(argumente) == ABGEWIESEN, argumente
            aus = capsys.readouterr()
            assert aus.err
            if hinweis:
                assert hinweis in aus.err
            assert ablage.read_bytes() == vorher
    for eingabe, betrag in (("1000", 1000), ("10,5", 10.5), ("10.50", 10.5)):
        assert befehl("abo", "Command Code", "Abo", eingabe)["abos"][ERSTER]["betrag"] == betrag
        assert befehl("aufladung", "Command Code", "2026-12-15", eingabe)["aufladungen"][LETZTER]["betrag"] == betrag


# Verify RED Fund f76e-5: erfolgreiche Speicherung wirft bei cp1252-Ausgabe.
def test_fund_f76e_5_ausgabe_cp1252(ablage, monkeypatch):
    with io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as aus, \
            io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as fehler:
        with monkeypatch.context() as patch:
            patch.setattr(sys, "stdout", aus)
            patch.setattr(sys, "stderr", fehler)
            assert rk.main(["abo", "Čeština AI", "Abo", "10", "neu"]) == OK
            assert rk.lade_preisliste()["abos"][ERSTER]["anbieter"] == "Čeština AI"
            aus.flush()
            assert b"?" in aus.buffer.getvalue()
            vorher = ablage.read_bytes()
            assert rk.main(["ende", "Čeština AI", "Abo", "Čeština"]) == ABGEWIESEN
            fehler.flush()
            assert b"?" in fehler.buffer.getvalue()
            assert ablage.read_bytes() == vorher


# Verify RED Fund 8bf6-6: wenige Abo-Tage ergeben ein aufgeblasenes Verhaeltnis.
def test_fund_8bf6_6_mindestens_sieben_tage():
    liste = rk.lade_preisliste()
    # Fund cr-0271-1: Teilfenster braucht Tageswerte statt unteilbarer Summe;
    # alle Erwartungen zur Sieben-Tage-Regel bleiben unveraendert.
    tageswerte = {FENSTER[ERSTER] + EIN_TAG * offset: 5741.68 / rk.FENSTER_TAGE
                 for offset in range(rk.FENSTER_TAGE)}
    for tage in (1, 6, 7):  # Router: Grenze sieben Kalendertage inklusiv.
        liste["abos"] = [
            {"anbieter": "ChatGPT/Codex", "bezeichnung": konto, "betrag": 83,
             "ab": (FENSTER[LETZTER] - EIN_TAG * (tage - 1)).isoformat(), "bis": None}
            for konto in ("A", "B")]  # Zwei Konten verdoppeln nicht die Kalendertage.
        for ladungen in ([], [{"anbieter": "ChatGPT/Codex", "datum": "2026-12-20", "betrag": AUFLADUNG}]):
            liste["aufladungen"] = ladungen
            wert = rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER)
            if tage < 7:
                assert wert["status"] == "nicht_belastbar"
                assert wert["wert"] is None
                assert wert["gruende"] == ["unter 7 Tagen"]
                assert wert["text"] == "noch nicht belastbar (unter 7 Tagen)"
                mehrere = rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER,
                                         fehlende_orca_tage=[FENSTER[ERSTER]])
                assert set(mehrere["gruende"]) == {"unter 7 Tagen", "Orca-Tag fehlt"}
                assert mehrere["text"].startswith("noch nicht belastbar, ")
            else:
                assert wert["status"] == "schaetzwert"
                assert wert["wert"] is not None
                assert wert["preis_eur"] == pytest.approx(2 * 83 * tage / (365 / 12) + sum(a["betrag"] for a in ladungen))
    # Disjunkte Tarifintervalle: Vereinigung aller Tage, nicht laengster Tarif.
    liste["abos"][ERSTER].update(ab="2026-12-14", bis="2026-12-16")
    liste["abos"][LETZTER].update(ab="2026-12-17", bis="2026-12-20")
    assert rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER)["status"] == "schaetzwert"


PREIS_CHATGPT = 83.0  # Erfundener Monatsbetrag ChatGPT/Codex.
GEGENWERT_CHATGPT_USD = 5741.68  # Auftrag cr-0271-1: 30 Tage Listenpreis.
TAGESWERT_CLAUDE_USD = 100.0  # Auftrag cr-0271-1: Claude-Tagesfixture.
FUND_0271_ERWARTUNGEN = {  # Quelle: Handrechnung mit erfundenen Preisen.
    "chatgpt_gegenwert": 1251.61, "chatgpt_preis": 19.10,
    "claude_gegenwert": 1588.19, "claude_preis": 76.57,
    "annahme_gegenwert": 2802.69, "annahme_preis": 135.12,
}


# Verify RED: Gesamtverbrauch vor Abo-Beginn wird dem siebentaegigen Abo
# gutgeschrieben; eine unteilbare Zahl ergibt faelschlich einen Schaetzwert.
# Naechster Test: test_fund_8bf6_6_mindestens_sieben_tage prueft nur Tageszahl,
# nicht den auf aktive Tage begrenzten Gegenwert oder fehlende Tageswerte.
def test_fund_0271_1_abo_seit_sieben_tagen():
    liste = rk.lade_preisliste()
    liste["abos"] = [{"anbieter": "ChatGPT/Codex", "bezeichnung": "Abo",
                       "betrag": PREIS_CHATGPT, "ab": "2026-12-14", "bis": None}]
    tage = [FENSTER[ERSTER] + EIN_TAG * offset for offset in range(rk.FENSTER_TAGE)]
    tageswerte = dict.fromkeys(tage, GEGENWERT_CHATGPT_USD / rk.FENSTER_TAGE)
    unteilbar = rk.verhaeltnis(liste, "ChatGPT/Codex", GEGENWERT_CHATGPT_USD, FENSTER)
    assert unteilbar["status"] == "nicht_belastbar"
    wert = rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER)
    assert wert["gegenwert_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["chatgpt_gegenwert"], abs=CENT_TOLERANZ)
    assert wert["preis_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["chatgpt_preis"], abs=CENT_TOLERANZ)
    assert wert["status"] == "schaetzwert"
    assert wert["text"] == "1 € echt = 65,5 € Gegenwert"
    assert unteilbar["gruende"] == ["Tageswerte fehlen"]
    assert unteilbar["wert"] is None and unteilbar["gegenwert_eur"] is None
    assert "Tageswerte fehlen" in unteilbar["text"]
    # Ein fehlender Tag ist kein Verbrauch, nicht automatisch eine Datenluecke.
    luecke = dict(tageswerte)
    del luecke[FENSTER[LETZTER]]
    reduziert = rk.verhaeltnis(liste, "ChatGPT/Codex", luecke, FENSTER)
    assert reduziert["status"] == "schaetzwert"
    assert reduziert["gegenwert_eur"] == pytest.approx(
        wert["gegenwert_eur"] - tageswerte[FENSTER[LETZTER]] / KURS)
    assert rk.verhaeltnis(liste, "ChatGPT/Codex", luecke, FENSTER,
                         fehlende_orca_tage=[FENSTER[LETZTER]])["status"] == "nicht_belastbar"
    # Fund cr-a6fd…-2: dict ohne Werte an aktiven Tagen ist kein Verbrauch,
    # nicht derselbe Fall wie ein nicht berechneter Gegenwert (None).
    unbenutzt = rk.verhaeltnis(liste, "ChatGPT/Codex", {}, FENSTER)
    assert unbenutzt["gegenwert_eur"] == 0.0
    assert unbenutzt["wert"] == 0.0
    # Fund cr-91af9560e9cc-cd6de64-5: Nutzung vor Abo-Beginn ist nicht unbenutzt.
    ausserhalb = rk.verhaeltnis(liste, "ChatGPT/Codex",
                               {FENSTER[ERSTER]: GEGENWERT_CHATGPT_USD}, FENSTER)
    assert ausserhalb["status"] == "nicht_belastbar"
    assert ausserhalb["wert"] is None
    assert ausserhalb["gruende"] == ["Nutzung nur außerhalb der Abo-Tage"]
    # Explizite Null ist vorhandener Verbrauchswert, kein fehlender Preis.
    nullwert = rk.verhaeltnis(liste, "ChatGPT/Codex", {FENSTER[LETZTER]: rk.NULL}, FENSTER)
    assert nullwert["status"] == "schaetzwert"
    assert nullwert["gegenwert_eur"] == rk.NULL
    # Ohne aktives Abo, aber mit Aufladung: weiterhin das ganze Fenster.
    liste["abos"][ERSTER].update(ab=None, bis="2026-11-20")
    liste["aufladbar"] = ["ChatGPT/Codex"]
    liste["aufladungen"] = [{"anbieter": "ChatGPT/Codex", "datum": "2026-12-15", "betrag": AUFLADUNG}]
    assert rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER) == rk.verhaeltnis(
        liste, "ChatGPT/Codex", GEGENWERT_CHATGPT_USD, FENSTER)
    liste["aufladungen"] = []
    assert rk.verhaeltnis(liste, "ChatGPT/Codex", tageswerte, FENSTER)["status"] == "kein_aktives_abo"


# Verify RED: Verbrauch aus der Luecke zwischen zwei Konten erhoeht sowohl
# das Verhaeltnis als auch die auf 30 Tage hochgerechnete Konto-Annahme.
# Naechster Test: test_fund_6c44_2_annahme_konto_tage hat durchgehend aktive
# Konten und faengt deshalb keine Anrechnung von Tagen ganz ohne Konto.
def test_fund_0271_1_konto_endet_mitten_im_fenster(preise):
    liste = rk.lade_preisliste()
    liste["abos"] = [
        {"anbieter": "Claude", "bezeichnung": "B", "betrag": PREIS_CLAUDE,
         "ab": None, "bis": "2026-11-30"},
        {"anbieter": "Claude", "bezeichnung": "A", "betrag": PREIS_CLAUDE,
         "ab": "2026-12-14", "bis": None}]
    tage = [FENSTER[ERSTER] + EIN_TAG * offset for offset in range(rk.FENSTER_TAGE)]
    tageswerte = dict.fromkeys(tage, TAGESWERT_CLAUDE_USD)
    # Ausserhalb des Fensters darf nichts mitgezaehlt werden.
    tageswerte[FENSTER[ERSTER] - EIN_TAG] = GEGENWERT_USD
    tageswerte[FENSTER[LETZTER] + EIN_TAG] = GEGENWERT_USD
    unteilbar = rk.verhaeltnis(
        liste, "Claude", TAGESWERT_CLAUDE_USD * rk.FENSTER_TAGE, FENSTER)
    assert unteilbar["status"] == "nicht_belastbar"
    assert unteilbar["gegenwert_eur"] is None and unteilbar["wert"] is None
    assert unteilbar["gruende"] == ["Tageswerte fehlen"]
    wert = rk.verhaeltnis(liste, "Claude", tageswerte, FENSTER)
    assert wert["gegenwert_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["claude_gegenwert"], abs=CENT_TOLERANZ)
    assert wert["preis_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["claude_preis"], abs=CENT_TOLERANZ)
    assert wert["status"] == "zahl"
    assert wert["text"] == "1 € echt = 20,7 € Gegenwert"
    annahme = rk.annahme_weiteres_konto(liste, wert, FENSTER)
    assert annahme["gegenwert_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["annahme_gegenwert"], abs=CENT_TOLERANZ)
    assert annahme["preis_eur"] == pytest.approx(FUND_0271_ERWARTUNGEN["annahme_preis"], abs=CENT_TOLERANZ)
    assert "ein weiteres Konto" in annahme["text"]
    # Beispiel 11: A/C decken alle Tage ab, B endet. Keine Doppelzaehlung
    # beim Gegenwert, obwohl der Preis weiterhin je Konto-Tag gerechnet wird.
    preise["abos"][1]["bis"] = "2026-12-10"
    tageswerte = dict.fromkeys(tage, GEGENWERT_USD / rk.FENSTER_TAGE)
    voll = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER)
    taeglich = rk.verhaeltnis(preise, "Claude", tageswerte, FENSTER)
    assert taeglich == voll
    assert taeglich["text"] == "1 € echt = 75,3 € Gegenwert"


TAGESWERT_COMMAND_USD = 50.0  # Auftrag cr-a6fd-1: 50 USD je Fenstertag.


# Verify RED cr-a6fd-1: volles Aufladegeld, aber nur zehn Tage Gegenwert
# ergeben einen irrefuehrenden Schaetzwert statt einer Belastbarkeitswarnung.
# Naechster Test: test_fund_6c44_6_nur_aufladung_im_fenster hat null Abo-Tage.
def test_fund_a6fd_1_aufladbar_teilfenster(preise):
    abo = next(a for a in preise["abos"] if a["anbieter"] == "Command Code")
    abo["bis"] = "2026-11-30"
    preise["aufladungen"] = [
        {"anbieter": "Command Code", "datum": "2026-12-05", "betrag": AUFLADUNG}]
    tage = [FENSTER[ERSTER] + EIN_TAG * offset for offset in range(rk.FENSTER_TAGE)]
    tageswerte = dict.fromkeys(tage, TAGESWERT_COMMAND_USD)
    wert = rk.verhaeltnis(preise, "Command Code", tageswerte, FENSTER)
    assert wert["status"] == "nicht_belastbar"
    assert wert["wert"] is None
    assert wert["gruende"] == ["Abo nicht im ganzen Fenster"]
    assert wert["text"] == "noch nicht belastbar (Abo nicht im ganzen Fenster)"
    mehrere = rk.verhaeltnis(preise, "Command Code", tageswerte, FENSTER,
                            fehlende_orca_tage=[FENSTER[ERSTER]])
    assert set(mehrere["gruende"]) == {"Abo nicht im ganzen Fenster", "Orca-Tag fehlt"}
    assert mehrere["text"].startswith("noch nicht belastbar, ")
    abo["bis"] = None
    voll = rk.verhaeltnis(preise, "Command Code", tageswerte, FENSTER)
    assert voll["status"] == "schaetzwert"
    assert voll["wert"] == pytest.approx(
        TAGESWERT_COMMAND_USD * rk.FENSTER_TAGE / KURS
        / (PREIS_ALT * rk.FENSTER_TAGE / rk.MONAT_TAGE + AUFLADUNG))
    assert voll["gruende"] == []


# Verify RED cr-a6fd-2: leeres Tages-dict behauptet einen fehlenden Preis.
# Naechster Test: test_fund_0271_1_abo_seit_sieben_tagen prueft Teilfenster,
# nicht den unbenutzten Anbieter mit voll aktivem Abo und Text/Preis-Vorrang.
def test_fund_a6fd_2_unbenutztes_abo_null(preise):
    for tageswerte in ({}, {FENSTER[ERSTER] - EIN_TAG: GEGENWERT_CHATGPT_USD}):
        wert = rk.verhaeltnis(preise, "opencode-go", tageswerte, FENSTER)
        assert wert["gegenwert_eur"] == 0.0
        assert wert["wert"] == 0.0
        assert wert["status"] == "schaetzwert"
        assert wert["text"] == "1 € echt = 0,0 € Gegenwert"
        assert wert["gruende"] == []
    assert rk.verhaeltnis(preise, "opencode-go", None, FENSTER)["status"] == "gegenwert_nicht_berechnet"
    fehlt = rk.verhaeltnis(preise, "opencode-go", {}, FENSTER,
                          fehlende_orca_tage=[FENSTER[ERSTER]])
    assert fehlt["status"] == "nicht_belastbar" and fehlt["wert"] is None
    for abo in preise["abos"]:
        if abo["anbieter"] == "opencode-go":
            abo["betrag"] = None
    assert rk.verhaeltnis(preise, "opencode-go", {}, FENSTER)["status"] == "preis_fehlt"


# Verify RED cr-a6fd-3: bepreiste Teilnutzung wird trotz fehlender Modellpreise
# als gueltiges Verhaeltnis und als Konto-Annahme ausgegeben.
# Naechster Test: test_preis_fehlt_nie_null hat Gegenwert None, nicht Teilnutzung.
def test_fund_a6fd_3_modell_ohne_preis(preise):
    modelle = ["claude-neu", "claude-zukunft", "claude-neu"]
    grund = "ohne Preis: claude-neu, claude-zukunft"
    wert = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER,
                         modelle_ohne_preis=modelle)
    assert wert["status"] == "nicht_belastbar"
    assert wert["wert"] is None
    assert wert["gruende"] == [grund]
    assert wert["text"] == "noch nicht belastbar (" + grund + ")"
    assert wert["pillen"] == [grund]
    assert rk.annahme_weiteres_konto(preise, wert, FENSTER) is None
    einzeln = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER,
                            modelle_ohne_preis=["claude-neu"])
    assert einzeln["text"] == "noch nicht belastbar (ohne Preis: claude-neu)"
    mehrere = rk.verhaeltnis(preise, "Claude", GEGENWERT_USD, FENSTER,
                            modelle_ohne_preis=modelle, fehlende_orca_tage=[FENSTER[ERSTER]])
    assert set(mehrere["gruende"]) == {grund, "Orca-Tag fehlt"}
    assert mehrere["text"].startswith("noch nicht belastbar, ")
    assert rk.verhaeltnis(preise, "Claude", None, FENSTER,
                         modelle_ohne_preis=modelle)["status"] == "gegenwert_nicht_berechnet"


# Verify RED cr-a6fd-4: None in Claude-Modellen wirft TypeError beim Summieren.
# Naechster Test: test_beispiel04_summenregel_erfasst hat None nur bei uebrigen.
def test_fund_a6fd_4_claude_modell_ohne_preis_summe():
    claude = {"claude-opus": TAGESWERT_CLAUDE_USD, "claude-neu": None}
    wert = rk.summe_kacheln(claude, None, {})
    assert wert["claude_usd"] == TAGESWERT_CLAUDE_USD
    assert wert["claude_anteile"] == {"claude-opus": 1.0}
    assert wert["erfasst_usd"] == TAGESWERT_CLAUDE_USD
    assert wert["summe_text"] == "erfasst 100 $"
    assert wert["ohne_preis_text"] == "ohne Preis: claude-neu"
    assert wert["claude_vorwoche_veraenderung"] is None
    assert rk.summe_kacheln(claude, TAGESWERT_CLAUDE_USD, {})["claude_vorwoche_veraenderung"] is None
    nur_ohne = rk.summe_kacheln({"claude-neu": None}, TAGESWERT_CLAUDE_USD, {})
    assert nur_ohne["claude_usd"] is None
    assert nur_ohne["claude_anteile"] == {}
    assert nur_ohne["ohne_preis_text"] == "ohne Preis: claude-neu"
    assert nur_ohne["claude_vorwoche_veraenderung"] is None
    leer = rk.summe_kacheln({}, None, {})
    assert leer["claude_usd"] == rk.NULL
    assert leer["claude_anteile"] == {}


# E4a Verify RED: Claude nur in der Ohne-Preis-Liste wird als null ausgegeben.
# Naechster: test_fund_91af_2_vorwoche_ohne_preis hat bepreistes Claude;
# nur neu faengt None statt 0 bei leerem Claude-dict und fremdem Gegenwert.
def test_fund_d220_1_claude_nur_in_ohne_preis():
    wert = rk.summe_kacheln({}, None, {"openai/gpt": KLEINER_TAGESWERT_USD},
                            modelle_ohne_preis=["claude-neu"])
    assert wert["claude_usd"] is None
    assert wert["erfasst_usd"] == KLEINER_TAGESWERT_USD
    assert wert["claude_anteile"] == {}
    assert rk.summe_kacheln({}, None, {})["claude_usd"] == 0.0
    assert rk.summe_kacheln({}, None, {}, modelle_ohne_preis=["agy/claude-neu"])["claude_usd"] == 0.0
    assert rk.summe_kacheln({"claude-opus": 0.0}, None, {},
                            modelle_ohne_preis=["claude-neu"])["claude_usd"] == 0.0


# Naechster: test_fund_a6fd_3_modell_ohne_preis hat einen positiven Teilwert;
# nur neu faengt gegenwert_eur 0 statt None ohne bepreisten Verbrauch.
def test_fund_91af_s1_3_gegenwert_ohne_preis(preise):
    wert = rk.verhaeltnis(preise, "Claude", {}, FENSTER,
                          modelle_ohne_preis=["claude-neu"])
    assert wert["gegenwert_eur"] is None
    assert wert["status"] == "nicht_belastbar"
    assert wert["text"] == "noch nicht belastbar (ohne Preis: claude-neu)"
    assert wert["wert"] is None
    assert rk.verhaeltnis(preise, "Claude", {}, FENSTER)["gegenwert_eur"] == 0.0
    assert rk.verhaeltnis(preise, "Claude", KLEINER_TAGESWERT_USD, FENSTER,
                          modelle_ohne_preis=["claude-neu"])["gegenwert_eur"] > 0


VORWOCHE_CLAUDE_USD = 7954.03  # Auftrag cr-91af-1, Beispiel 4.
VORWOCHE_FUND_USD = 200.0  # Auftrag cr-91af-2: 100 gegen 200 USD.
KLEINER_TAGESWERT_USD = 5.0  # Auftrag cr-91af-4: Tageswert vor None.


# Verify RED cr-91af-1: fehlende Orca-Tage erzeugen 0 USD und -100 %.
# Naechster Test: test_beispiel09_orca_tag_fehlt prueft nur verhaeltnis,
# nicht die Summenkachel und deren Teilwerte/Vorwochenvergleich.
def test_fund_91af_1_fehlende_orca_tage_summe():
    fehlend = [date(2026, 12, 15)]
    for claude in ({}, {"claude-opus": TAGESWERT_CLAUDE_USD}):
        basis = rk.summe_kacheln(claude, VORWOCHE_CLAUDE_USD, {"agy/gemini": None},
                                 auffaellige_tage=fehlend)
        wert = rk.summe_kacheln(claude, VORWOCHE_CLAUDE_USD, {"agy/gemini": None},
                                auffaellige_tage=fehlend, fehlende_orca_tage=fehlend)
        assert wert["claude_usd"] is None
        assert wert["claude_anteile"] == {}
        assert wert["claude_vorwoche_veraenderung"] is None
        assert wert["erfasst_usd"] is None
        assert wert["summe_text"] == "noch nicht belastbar, Orca-Tag fehlt"
        for feld in ("ohne_preis_text", "pille", "vorwoche_summe_text"):
            assert wert[feld] == basis[feld]
    # Vorrang auch vor ausschliesslich fehlenden Preisen.
    assert rk.summe_kacheln({"claude-neu": None}, None, {},
                            fehlende_orca_tage=fehlend)["summe_text"] == "noch nicht belastbar, Orca-Tag fehlt"
    leer = rk.summe_kacheln({}, VORWOCHE_CLAUDE_USD, {})
    assert leer["claude_usd"] == rk.NULL
    assert leer["claude_vorwoche_veraenderung"] == -1.0
    assert leer["summe_text"] == "erfasst 0 $"


# Verify RED cr-91af-2: Claude ohne Preis nur in der Namensliste laesst -50 % zu.
# Naechster Test: test_fund_a6fd_4_claude_modell_ohne_preis_summe hat None
# im Claude-dict, keinen nur separat gemeldeten Namen oder Anbieter-Praefix.
def test_fund_91af_2_vorwoche_ohne_preis():
    claude = {"claude-opus": TAGESWERT_CLAUDE_USD}
    wert = rk.summe_kacheln(claude, VORWOCHE_FUND_USD, {},
                            modelle_ohne_preis=["claude-neu"])
    assert wert["claude_vorwoche_veraenderung"] is None
    assert wert["claude_usd"] == TAGESWERT_CLAUDE_USD
    assert wert["ohne_preis_text"] == "ohne Preis: claude-neu"
    fremd = rk.summe_kacheln(claude, VORWOCHE_FUND_USD, {},
                             modelle_ohne_preis=["agy/claude-neu"])
    assert fremd["claude_vorwoche_veraenderung"] == -0.5


# Verify RED cr-91af-3: nur unbepreiste Modelle werden als erfasst 0 $ gezeigt.
# Naechster Test: test_fund_a6fd_4_claude_modell_ohne_preis_summe prueft bei
# lauter None nicht erfasst_usd/summe_text oder reine Namenslisten/Nullpreise.
def test_fund_91af_3_nichts_bepreist():
    for claude, uebrige, namen in (
        ({"claude-neu": None}, {"agy/gemini-4-neon": None}, ()),
        ({"claude-neu": None}, {}, ()),
        ({}, {"agy/gemini-4-neon": None}, ()),
        ({}, {}, ["claude-neu"]),
    ):
        wert = rk.summe_kacheln(claude, None, uebrige, modelle_ohne_preis=namen)
        assert wert["erfasst_usd"] is None
        assert wert["summe_text"] == "ohne Preis"
    for claude, uebrige in (({}, {}), ({"claude-opus": 0.0}, {}),
                            ({}, {"openai/gpt": 0.0})):
        wert = rk.summe_kacheln(claude, None, uebrige)
        assert wert["erfasst_usd"] == 0.0
        assert wert["summe_text"] == "erfasst 0 $"


# Verify RED cr-91af-4: None an gezaehltem Tag wirft TypeError.
# Naechster Test: test_fund_0271_1_abo_seit_sieben_tagen prueft fehlende
# Tagesaufteilung (Skalar), nicht None-Werte einzelner Tage.
def test_fund_91af_4_none_tageswert(preise):
    tageswerte = {date(2026, 12, 1): KLEINER_TAGESWERT_USD, date(2026, 12, 2): None}
    wert = rk.verhaeltnis(preise, "opencode-go", tageswerte, FENSTER)
    assert wert["status"] == "nicht_belastbar"
    assert wert["wert"] is None and wert["gegenwert_eur"] is None
    assert wert["gruende"] == ["Tageswerte fehlen"]
    abo = next(a for a in preise["abos"] if a["anbieter"] == "opencode-go")
    abo["ab"] = "2026-12-03"
    for ausserhalb in (date(2026, 12, 2), FENSTER[ERSTER] - EIN_TAG,
                       FENSTER[LETZTER] + EIN_TAG):
        werte = {date(2026, 12, 14): KLEINER_TAGESWERT_USD, ausserhalb: None}
        sauber = rk.verhaeltnis(preise, "opencode-go",
                                {date(2026, 12, 14): KLEINER_TAGESWERT_USD}, FENSTER)
        assert rk.verhaeltnis(preise, "opencode-go", werte, FENSTER) == sauber


# Verify RED cr-91af-5: nur vor Abo-Beginn genutzter Anbieter gilt als ungenutzt.
# Naechster Test: test_fund_0271_1_abo_seit_sieben_tagen schrieb bisher 0 fest;
# der neue prueft Grund/Text, Fenstergrenzen, explizite Null und Mischnutzung.
def test_fund_91af_5_nutzung_ausserhalb_abo(preise):
    abo = next(a for a in preise["abos"] if a["anbieter"] == "opencode-go")
    abo["ab"] = "2026-12-14"
    grund = "Nutzung nur außerhalb der Abo-Tage"
    werte = {FENSTER[ERSTER]: GEGENWERT_CHATGPT_USD}
    for tageswerte in (werte, werte | {FENSTER[LETZTER]: 0.0}):
        wert = rk.verhaeltnis(preise, "opencode-go", tageswerte, FENSTER)
        assert wert["status"] == "nicht_belastbar"
        assert wert["wert"] is None
        assert wert["gruende"] == [grund]
        assert wert["text"] == "noch nicht belastbar (" + grund + ")"
    for tag in (FENSTER[ERSTER] - EIN_TAG, FENSTER[LETZTER] + EIN_TAG):
        wert = rk.verhaeltnis(preise, "opencode-go", {tag: GEGENWERT_CHATGPT_USD}, FENSTER)
        assert wert["status"] == "schaetzwert"
        assert wert["wert"] == 0.0 and wert["gruende"] == []
    innen = {FENSTER[LETZTER]: KLEINER_TAGESWERT_USD}
    assert rk.verhaeltnis(preise, "opencode-go", werte | innen, FENSTER) == rk.verhaeltnis(
        preise, "opencode-go", innen, FENSTER)


# Verify RED cr-91af-7: unbekannte Konten verschwinden aus dem lesbaren Text.
# Naechster Test: test_fund_6c44_1_alte_woche_unbekannt hat veraltete Messwerte,
# nicht ein Konto ganz ohne Werte oder mehrere unbekannte Konten im Text.
def test_fund_91af_7_konto_unbekannt_im_text():
    jetzt = datetime(2026, 12, 21, 12)
    reset = datetime(2026, 12, 20, 12)
    reihen = {name: [(reset - EIN_TAG, 100, reset)] for name in ("A", "C")}
    basis = rk.ausgeschoepft(reihen, jetzt)
    reihen["B"] = []
    wert = rk.ausgeschoepft(reihen, jetzt)
    assert wert["text"] == "Letzte volle Woche: 2 von 3 Claude-Konten ausgeschöpft (ab 95 %), 1 unbekannt"
    assert wert["unbekannt"] == ["B"]
    assert wert["ausgeschoepft"] == basis["ausgeschoepft"]
    assert wert["gesamt"] == 3
    assert wert["pillen"] == ["vorläufig, 0 Wochen in Orca"]
    reihen["D"] = []
    assert rk.ausgeschoepft(reihen, jetzt)["text"] == "Letzte volle Woche: 2 von 4 Claude-Konten ausgeschöpft (ab 95 %), 2 unbekannt"
    assert basis["text"] == "Letzte volle Woche: 2 von 2 Claude-Konten ausgeschöpft (ab 95 %)"


def test_w16_ruecknahme_mit_ganzzahl_von_hand(ablage):
    # Nachbar: test_w16_ruecknahme_nach_handkorrektur; dort kein gleicher Betrag
    # in zwei Schreibweisen (137 von Hand, 137.0 aus der Eingabe).
    liste = rk._leer()
    liste['abos'] = [dict(anbieter='Claude', bezeichnung=n, betrag=b, ab=None, bis=None)
                     for n, b in (('A', None), ('B', 137))]
    assert az.aendere(rk.ABLAGE_NAME, lambda _: liste, lambda t: pytest.fail(t))
    d, _ = _w16_tu('preis', 'Claude', 'A', '137', 'ab', '0001-01-01')
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    assert [(a['bezeichnung'], a['betrag']) for a in d['abos']] == [('A', None), ('B', 137)]


def test_w16_ruecknahme_mit_ungueltiger_gesperrter_ruecknahme(ablage):
    # Nachbar: test_w16_ruecknahme_der_ruecknahme; dort sind alle Ziele gueltig.
    _w16_tu('abo', 'Claude', 'A', '10')
    d, _ = _w16_tu('abo', 'Claude', 'B', '15')
    zeit = d['journal'][-1]['zeit']

    def defekt(liste):
        vorher = rk._stand(liste)
        for kennung, eingabe in (('x1', ['zuruecknehmen']), ('x2', ['zuruecknehmen', 'x1']),
                                 ('x3', ['zuruecknehmen', 'gibt-es-nicht']), ('x4', ['zuruecknehmen', 'x3'])):
            liste['journal'].append(dict(zeit=kennung, eingabe=eingabe, vorher=vorher))
        return liste

    assert az.aendere(rk.ABLAGE_NAME, defekt, lambda t: pytest.fail(t))
    d, _ = _w16_tu('zuruecknehmen', zeit)
    assert [a['bezeichnung'] for a in d['abos']] == ['A']


# Rueckverfolgung: W13 Beispiel 45 („dann läuft es ohne Ende weiter“) und E8c-7 A.
# Nachbar: test_fund_ab1f_1_ende_vor_kuenftigem_preiswechsel (Ende mit Abstand zum
# Beginn bleibt abgewiesen); hier der Vortag, der die ganze geplante Reihe absagt.
def test_w16_geplantes_abo_faellt_ganz_weg(ablage, monkeypatch):
    uhr = ['2026-12-20T10:00:00+00:00']
    monkeypatch.setattr(rk, '_jetzt', lambda: uhr[0])
    _w16_tu('abo', 'Agy', 'Abo', '17')
    frueher = rk.lade_preisliste()['journal'][-1]['zeit']
    _w16_tu('abo', 'Claude', 'C', '137', 'ab', '2027-01-01')
    _w16_tu('preis', 'Claude', 'C', '83', 'ab', '2027-01-01')
    vor, _ = _w16_tu('abo', 'Claude', 'C', '29', 'ab', '2027-03-01')
    # Jedes andere Ende vor dem Beginn bleibt abgewiesen.
    roh = ablage.read_bytes()
    for datum in ('2026-12-30', '2026-12-20'):
        assert rk.ausfuehren(['ende', 'Claude', 'C', datum])[0] == ABGEWIESEN
        assert ablage.read_bytes() == roh
    verworfen = []
    code, _, fehler = rk.ausfuehren(['ende', 'Claude', 'C', '2026-12-31'], verworfene_abos=verworfen)
    assert (code, fehler) == (0, [])
    weg = rk.lade_preisliste()
    assert [a['anbieter'] for a in weg['abos']] == ['Agy']
    assert sorted(a['betrag'] for a in verworfen) == [29, 83]
    assert len(weg['journal']) == len(vor['journal']) + 1
    absage = weg['journal'][-1]['zeit']
    # Ein Eintrag, ruecknehmbar und wiederherstellbar.
    d, _ = _w16_tu('zuruecknehmen', absage)
    assert d['abos'] == vor['abos']
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    assert d['abos'] == weg['abos']
    # Neu abgespielt gilt der Tag der Eingabe, nicht der heutige.
    uhr[0] = '2027-05-01T10:00:00+00:00'
    d, _ = _w16_tu('zuruecknehmen', frueher)
    assert d['abos'] == []


# Rueckverfolgung: W13 Beispiel 45 („dann läuft es ohne Ende weiter“; Gegenstueck
# Absage) und E8c-7 A. Nachbar: test_w16_geplantes_abo_faellt_ganz_weg prueft nur
# die Abos; hier, was vom abgesagten Anbieter sichtbar bleibt.
def test_w16_absage_hinterlaesst_keinen_anbieter(ablage, monkeypatch):
    uhr = ['2026-12-20T10:00:00+00:00']
    monkeypatch.setattr(rk, '_jetzt', lambda: uhr[0])

    def absagen(anbieter, name='Abo'):
        d, _ = _w16_tu('ende', anbieter, name, '2026-12-31')
        return d

    def kein_rest(d):
        kosten = rk.monatskosten(d, 2026, 12)
        assert 'Testdienst' not in kosten['anbieter']
        assert not any('Testdienst' in grund for grund in kosten['gruende'])
        assert not rk.aufladungen_erwartet(d, 'Testdienst', DEZEMBER)

    _w16_tu('abo', 'Agy', 'Abo', '17')
    frueher = rk.lade_preisliste()['journal'][-1]['zeit']
    angelegt, _ = _w16_tu('abo', 'Testdienst', 'Abo', '29', 'neu', 'ab', '2027-01-01', 'aufladbar')
    weg = absagen('Testdienst')
    kein_rest(weg)
    assert len(weg['journal']) == len(angelegt['journal']) + 1
    d, _ = _w16_tu('zuruecknehmen', weg['journal'][-1]['zeit'])
    assert d['abos'] == angelegt['abos']
    assert 'Testdienst' in rk.monatskosten(d, 2026, 12)['anbieter']
    d, _ = _w16_tu('zuruecknehmen', d['journal'][-1]['zeit'])
    kein_rest(d)
    # Neu abgespielt (Ruecknahme einer aelteren Eingabe) faellt er ebenso weg.
    d, _ = _w16_tu('zuruecknehmen', frueher)
    assert d['abos'] == []
    kein_rest(d)
    # Zwei geplante Reihen: erst mit der letzten faellt der Anbieter weg.
    _w16_tu('abo', 'Testdienst', 'A', '29', 'neu', 'ab', '2027-01-01', 'aufladbar')
    _w16_tu('abo', 'Testdienst', 'B', '7', 'ab', '2027-01-01')
    assert 'Testdienst' in rk.monatskosten(absagen('Testdienst', 'A'), 2026, 12)['anbieter']
    kein_rest(absagen('Testdienst', 'B'))
    # Ein bekannter Anbieter behaelt seine Fragen.
    _w16_tu('abo', 'Command Code', 'Abo', '7', 'ab', '2027-01-01', 'aufladbar')
    d = absagen('Command Code')
    assert 'Preis Command Code fehlt' in rk.monatskosten(d, 2026, 12)['gruende']
    assert rk.aufladungen_erwartet(d, 'Command Code', DEZEMBER)
    # Mit eingetragener Zahlung bleibt er sichtbar.
    _w16_tu('abo', 'Probedienst', 'Abo', '29', 'neu', 'ab', '2027-01-01', 'aufladbar')
    _w16_tu('aufladung', 'Probedienst', '2026-12-20', '17')
    assert 'Probedienst' in rk.monatskosten(absagen('Probedienst'), 2026, 12)['anbieter']


DEZEMBER = (date(2026, 12, 1), date(2026, 12, 31))


# Rueckverfolgung: W13 Beispiel 45 („dann läuft es ohne Ende weiter“; Gegenstueck
# Absage) und E8c-7. Nachbar: test_w16_absage_hinterlaesst_keinen_anbieter sagt
# nur ab; hier zaehlt allein der Listenstand, auch nach zurueckgenommener Zahlung.
def test_w16_anbieter_ohne_abo_und_aufladung_zaehlt_nicht(ablage, monkeypatch):
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-20T10:00:00+00:00')
    d, _ = _w16_tu('abo', 'Agy', 'Abo', '17')
    ohne = rk.monatskosten(d, 2026, 12)

    def unsichtbar(d):
        assert rk.monatskosten(d, 2026, 12) == ohne
        assert not rk.aufladungen_erwartet(d, 'Testdienst', DEZEMBER)

    def zahlen():
        d, _ = _w16_tu('aufladung', 'Testdienst', '2026-12-20', '17')
        assert rk.monatskosten(d, 2026, 12)['anbieter']['Testdienst']['aufladungen_eur'] == 17
        return d['journal'][-1]['zeit']

    def planen_und_absagen(name):
        _w16_tu('abo', 'Testdienst', name, '29', 'neu', 'ab', '2027-01-01', 'aufladbar')
        return _w16_tu('ende', 'Testdienst', name, '2026-12-31')[0]

    unsichtbar(planen_und_absagen('A'))
    # Eine Aufladung bleibt moeglich, macht ihn sichtbar und laesst sich zuruecknehmen.
    unsichtbar(_w16_tu('zuruecknehmen', zahlen())[0])
    # Zahlung vor zwei abgesagten Reihen: nach ihrer Ruecknahme bleibt nichts haengen.
    erste = zahlen()
    planen_und_absagen('B')
    planen_und_absagen('C')
    unsichtbar(_w16_tu('zuruecknehmen', erste)[0])


# Rueckverfolgung: W13 Beispiel 46 („dann fallen nur Deine 25 € weg“). Nachbar:
# test_w16_zuruecknehmen_behaelt_aufladbar_bei_abhaengigen kennt keine Absage.
def test_w16_absage_sperrt_keine_ruecknahme(monkeypatch):
    monkeypatch.setattr(rk, '_jetzt', lambda: '2026-12-20T10:00:00+00:00')
    _w16_tu('abo', 'Command Code', 'Abo', '7', 'ab', '2027-01-01', 'aufladbar')
    d, _ = _w16_tu('aufladung', 'Command Code', '2026-12-10', '25')
    falsch = d['journal'][-1]['zeit']
    _w16_tu('ende', 'Command Code', 'Abo', '2026-12-31')
    _w16_tu('aufladung', 'Command Code', '2026-12-20', '30')
    d, _ = _w16_tu('zuruecknehmen', falsch)
    assert [z['betrag'] for z in d['aufladungen']] == [30]
    assert d['abos'] == []
