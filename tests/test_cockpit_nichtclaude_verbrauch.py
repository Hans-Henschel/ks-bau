"""W13 E4b: nur zwei neue Dateien, notwendigkeit: muss.
Abhaengigkeiten: spuren_backend, langfuse_modelle, ablage_zustand (unveraendert).
Konsumenten/Sammler/Kacheln: leer, Anschluss erst Teil c.
V5-Abweichung: expliziter Auftrag begrenzt Laeufe auf diese und Realkosten.
Alle Zahlen sind synthetische Fixtures; MIO entspricht der Preiseinheit.
Verify RED: fehlender Leser; jeder Test importiert erst beim Aufruf.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib
import json
from pathlib import Path
import threading

import pytest

import ablage_zustand as az
import langfuse_modelle as lm
import spuren_backend as sb

JETZT = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
TAG = timedelta(days=1)
MIO = 1_000_000
MODELL = "openai/gpt-test"
ABLAGE = "nichtclaude_verbrauch.json"


def preis(eingabe=2, **preise):
    return {"abruf_datum": JETZT.date().isoformat(), "quelle": lm.MODELSDEV_URL,
            "preis_quelle": "liste", "stufen": [{"bedingung": None, "preise": {
                "eingabe": eingabe, "ausgabe": 10, "cache_lesen": 0.1,
                "cache_schreiben_5m": 2.5, **preise}}]}


def zeile(modell=MODELL, **usage):
    return {"model": modell, "usageDetails": {"input": MIO, **usage}}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    nc = importlib.import_module("cockpit_nichtclaude_verbrauch")
    katalog = {MODELL: preis()}
    aufrufe = []
    preise_aufrufe = []
    daten = {}

    def anfrage(methode, pfad, params):
        assert methode == "GET" and pfad == "/api/public/v2/observations"
        filters = json.loads(params['filter'])
        nachfrage = any(f['column'] == 'metadata' for f in filters)
        if nachfrage:
            cli = next(f['value'] for f in filters if f['column'] == 'metadata')
            assert cli in ('pi', 'opencode')
            # Langfuse beantwortet unbekannte Metadaten-Schluessel leer,
            # nicht mit einem Schemafehler (Praxis-Probe 30.12.).
            if filters != [
                {'type': 'string', 'column': 'name', 'operator': '=', 'value': 'cli_adapter.verbrauch'},
                {'type': 'stringObject', 'column': 'metadata',
                 'key': 'attributes.langsmith.metadata.ks_verbrauch_cli',
                 'operator': '=', 'value': cli}]:
                return {'data': [], 'meta': {}}
            assert params['fields'] in ('core', 'core,metadata')
            assert params['limit'] == (250 if params['fields'] == 'core,metadata' else 1000)
        else:
            assert params['fields'] == 'core,basic,model,usage' and params['limit'] == 1000
            # W13 E5a: disjunkte Zusatzabfragen fuer Claude bei fremden Anbietern.
            assert params['filter'] in (nc.FILTER, *nc.ZUSATZ_FILTER)
        start = datetime.fromisoformat(params["fromStartTime"])
        stop = datetime.fromisoformat(params["toStartTime"])
        assert start.utcoffset() == timedelta(0) and stop - start == TAG
        aufrufe.append(deepcopy(params))
        schluessel = ((start.date(), cli, params.get('cursor')) if nachfrage else
                      (start.date(), params.get('cursor')))
        antwort = daten.get(schluessel, daten.get((start.date(), params.get('cursor')),
                                                {'data': [], 'meta': {}}))
        if isinstance(antwort, Exception):
            raise antwort
        antwort = deepcopy(antwort)
        if isinstance(antwort, dict) and isinstance(antwort.get('data'), list):
            # W13 E5a2: API filtert providedModelName, nicht den abweichenden model-Wert.
            if nachfrage:
                antwort['data'] = [r for r in antwort['data'] if
                    r.get('name') == 'cli_adapter.verbrauch' and
                    r.get('metadata', {}).get('attributes.langsmith.metadata.ks_verbrauch_cli') == cli]
                antwort['data'] = [{k: v for k, v in r.items() if k == 'id' or
                    (params['fields'] == 'core,metadata' and k == 'metadata')}
                    for r in antwort['data']]
            else:
                antwort['data'] = [{k: v for k, v in r.items() if k != 'metadata'}
                                   if isinstance(r, dict) else r for r in antwort['data']]
            for f in filters:
                if f['column'] != 'providedModelName':
                    continue
                op, value = f['operator'], f['value']
                antwort['data'] = [r for r in antwort['data'] if not isinstance(r, dict) or (
                    value not in (r.get('providedModelName') or r.get('model') or '')
                    if op == 'does not contain' else
                    value in (r.get('providedModelName') or r.get('model') or '')
                    if op == 'contains' else
                    (r.get('providedModelName') or r.get('model') or '').startswith(value))]
        return antwort

    def preise(**kwargs):
        preise_aufrufe.append(kwargs)
        print("PRIVATE https://nicht-ausgeben.invalid")
        # E4e: der Preis-Doppelgaenger bestaetigt Quellen wie der echte Parser,
        # nicht mehr bloss durch einen beliebigen zurueckgegebenen Preiseintrag.
        if katalog:
            for url in (lm.MODELSDEV_URL, lm.OPENCODE_URL):
                kwargs['holen'](url)
        return deepcopy(katalog)

    monkeypatch.setattr('langfuse_modelle._oeffentlich_holen', lambda url:
                        {'fixture': {'models': {}}} if url == lm.MODELSDEV_URL else {'data': []})
    monkeypatch.setattr("spuren_backend._anfrage", anfrage)
    monkeypatch.setattr("langfuse_modelle.preise_abrufen", preise)

    class Welt:
        modul = nc

        def lauf(self, jetzt=JETZT, **kwargs):
            return nc.lesen(jetzt=jetzt, **kwargs)

        def setze(self, tag, rows, cursor=None, folge=None):
            daten[(tag, cursor)] = {"data": rows, "meta": {"cursor": folge}}

        def leer(self):
            az.aendere(ABLAGE, lambda _: {})
            aufrufe.clear()

    w = Welt()
    w.katalog, w.aufrufe, w.preise_aufrufe, w.daten = katalog, aufrufe, preise_aufrufe, daten
    return w


@pytest.mark.parametrize('server_insensitiv', [False, True])
def test_e5i_claude_name_mit_grossbuchstaben(welt, monkeypatch, server_insensitiv):
    # RED: Basis verwirft Claude-Schreibweisen, die Zusatzfilter nicht liefern.
    # Nachbar: test_e5a_claude_ueber_andere_anbieter nutzt kleine Schreibweise.
    name = 'agy/Claude-Sonnet-4-6'
    welt.katalog[name] = preis()
    tag = JETZT.date() - TAG
    rows = [zeile(name), zeile('ANTHROPIC/Claude-native'), zeile('CLAUDE-native')]
    if server_insensitiv:
        def anfrage(methode, pfad, params):
            # Alle Filter liefern dieselben Zeilen: Client muss disjunkt bleiben.
            start = datetime.fromisoformat(params['fromStartTime']).date()
            return {'data': deepcopy(rows) if start == tag else [], 'meta': {}}
        monkeypatch.setattr(sb, '_anfrage', anfrage)
    else:
        welt.setze(tag, rows)
    aus = welt.lauf()
    assert list(aus['tage'][tag]) == [name]
    assert aus['tage'][tag][name]['beobachtungen'] == 1
    assert aus['tage'][tag][name]['usd'] == 2


def test_e5j_orca_claude_gross_bleibt_draussen(welt, monkeypatch):
    # W13 E5j: Fehler: native Claude-Namen passieren die Basis-Abfrage.
    # Nachbar: test_e5i_claude_name_mit_grossbuchstaben prueft erst den Tagesleser.
    rows = [zeile(n) for n in ('Claude-Opus-5', 'Anthropic/Claude-Opus-5',
                              'Claude/opus', 'agy/Claude-Sonnet-4-6', 'agy/claude-x')]
    # Ungenaue API liefert alle Zeilen fuer jeden Filter; Client partitioniert.
    monkeypatch.setattr(sb, '_anfrage', lambda *args: {'data': deepcopy(rows), 'meta': {}})
    aus = list(welt.modul._beobachtungen({}, float('inf'), lambda: 0))
    assert sorted(welt.modul._modellname(row) for row in aus) == ['agy/Claude-Sonnet-4-6', 'agy/claude-x']


def test_e5i_drei_fehltage_sperren_aeltere_nicht(welt):
    # RED: jeder Lauf beginnt erneut mit denselben drei dauerhaften Fehltagen.
    # Nachbar: test_e5f_kaputter_tag_sperrt_nur_sich faehrt nur einen Lauf.
    kaputt = [JETZT.date() - n * TAG for n in range(3)]
    for tag in kaputt:
        welt.daten[(tag, None)] = sb.SpurenBackendFehler('Fixture-Ausfall')
    alt = JETZT.date() - 3 * TAG
    welt.setze(alt, [zeile()])
    welt.lauf()
    welt.aufrufe.clear()
    aus = welt.lauf(jetzt=JETZT + timedelta(seconds=1))
    assert aus['lesbar'] and aus['tage'][alt][MODELL]['usd'] == 2
    assert all(t not in aus['tage'] for t in kaputt)
    assert any(p['fromStartTime'].startswith(alt.isoformat()) for p in welt.aufrufe)
    assert any(p['fromStartTime'].startswith(kaputt[0].isoformat()) for p in welt.aufrufe)
    welt.daten.clear()
    aus = welt.lauf(jetzt=JETZT + timedelta(seconds=2))
    assert all(t in aus['tage'] for t in kaputt if t < JETZT.date())


# E5f betroffene Dateien: dieser Test und lesen() im Nicht-Claude-Leser.
# Abhaengigkeiten unveraendert: _tag_lesen, _preise, _speichern, _ausgabe,
# ablage_zustand; Konsument cockpit_realkosten_quelle. Weitere Aenderungen: leer.
@pytest.mark.parametrize('marke', ['fertig_gelesen_am', 'gelesen_am'])
@pytest.mark.parametrize('fehler', ['frist', 'http', 'seite', 'cursor', 'ablage'])
def test_e5f_fertiger_tag_ueberlebt_fehler(welt, monkeypatch, marke, fehler):
    # RED: ein gespeicherter voller Tag verschwindet nach Abfrage-/Schreibfehler.
    # Naechster: test_nichtclaude_ausfall_und_zeitgrenze; dort kein Wochenlauf
    # auf einen schon gespeicherten Tag, auch kein Fehler beim Speichern.
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [zeile()])
    welt.lauf()
    zyklus = (JETZT + timedelta(seconds=1)).isoformat()
    def vorbereiten(zustand):
        zustand['gesamtlauf_begonnen_am'] = zyklus
        if marke == 'gelesen_am':
            zustand['tage'][tag.isoformat()].pop('fertig_gelesen_am')
        return zustand
    az.aendere(ABLAGE, vorbereiten)
    vorher = deepcopy(az.lies(ABLAGE)['tage'][tag.isoformat()])
    clock = [0.0]
    if fehler == 'frist':
        original = sb._anfrage
        def langsam(methode, pfad, params):
            if params['fromStartTime'].startswith(tag.isoformat()):
                clock[0] += welt.modul.LF_FRIST_S
            return original(methode, pfad, params)
        monkeypatch.setattr(sb, '_anfrage', langsam)
    elif fehler == 'ablage':
        monkeypatch.setattr(az, 'aendere', lambda *a, **kw: False)
    elif fehler == 'http':
        welt.daten[(tag, None)] = sb.SpurenBackendFehler('PRIVATE HTTP-Fehler')
    elif fehler == 'seite':
        welt.daten[(tag, None)] = {'data': [], 'meta': None}
    else:
        welt.setze(tag, [zeile()], folge='weiter')
        welt.setze(tag, [zeile()], cursor='weiter', folge='weiter')
    aus = welt.lauf(jetzt=JETZT + timedelta(seconds=1), uhr=lambda: clock[0])
    assert aus['lesbar'] and aus['tage'][tag][MODELL]['usd'] == 2
    assert az.lies(ABLAGE)['tage'][tag.isoformat()] == vorher
    assert aus['hinweis'] and 'PRIVATE' not in str(aus)
    if fehler == 'ablage':
        assert 'Ablage nicht schreibbar' in aus['hinweis']
    else:
        # W13 E6d: gesunde Tage schliessen den Zyklus; der Fehltag bleibt faellig.
        stand = az.lies(ABLAGE)
        assert not stand.get('gesamtlauf_begonnen_am')
        assert stand['letzter_gesamtlauf'] == zyklus
        assert tag.isoformat() in stand['fehlversuche']
        welt.daten.clear()
        if fehler == 'frist':
            monkeypatch.setattr(sb, '_anfrage', original)
        welt.aufrufe.clear()
        assert welt.lauf(jetzt=JETZT + timedelta(seconds=2))['lesbar']
        assert any(p['fromStartTime'].startswith(tag.isoformat()) for p in welt.aufrufe)
        assert not az.lies(ABLAGE).get('gesamtlauf_begonnen_am')


@pytest.mark.parametrize('fehler', ['http', 'verbindung', 'seite', 'cursor', 'serie'])
def test_e5f_kaputter_tag_sperrt_nur_sich(welt, fehler):
    # RED: HTTP-/Seiten-/Cursorfehler brechen auch die gesunden aelteren Tage ab.
    # Naechster: test_e5e_langsamer_tag_sperrt_nur_sich (nur Abfragefrist).
    tag = JETZT.date() - TAG
    aelter = tag - TAG
    welt.setze(aelter, [zeile(input=3 * MIO)])
    if fehler in ('http', 'verbindung', 'serie'):
        exc = (ConnectionResetError('PRIVATE Verbindung') if fehler == 'verbindung'
               else sb.SpurenBackendFehler('PRIVATE HTTP-Fehler'))
        for n in range(3 if fehler == 'serie' else 1):
            welt.daten[(tag - n * TAG, None)] = exc
    elif fehler == 'seite':
        welt.daten[(tag, None)] = {'data': 'kaputt', 'meta': {}}
    else:
        welt.setze(tag, [zeile()], folge='weiter')
        welt.setze(tag, [zeile()], cursor='weiter', folge='weiter')
    aus = welt.lauf()
    gelesen = {datetime.fromisoformat(p['fromStartTime']).date() for p in welt.aufrufe}
    if fehler == 'serie':
        assert tag - 2 * TAG in gelesen
        assert tag - 3 * TAG not in gelesen
    else:
        assert aus['lesbar'] and aus['tage'][aelter][MODELL]['usd'] == 6
        assert tag not in aus['tage']
        assert aus['hinweis'] and 'PRIVATE' not in str(aus)
        # W13 E6d: ein Fehltag sperrt nicht den naechsten Wochenlauf.
        assert not az.lies(ABLAGE).get('gesamtlauf_begonnen_am')
        assert az.lies(ABLAGE)['letzter_gesamtlauf'] == JETZT.isoformat()
        assert tag.isoformat() in az.lies(ABLAGE)['fehlversuche']
        welt.daten.pop((tag, None), None)
        welt.daten.pop((tag, 'weiter'), None)
        welt.aufrufe.clear()
        assert welt.lauf()['tage'][tag] == {}
        assert any(p['fromStartTime'].startswith(tag.isoformat()) for p in welt.aufrufe)
        assert not az.lies(ABLAGE).get('gesamtlauf_begonnen_am')


def test_e5e_langsamer_tag_sperrt_nur_sich(welt, monkeypatch):
    # RED: Die einzelne 10-s-Abfragefrist beendet auch alle aelteren Tage.
    # Naechster: test_e5d_juengste_tage_zuerst (nur Ende des ganzen Laufs).
    nc = welt.modul
    clock = [0.0]
    langsam = JETZT.date() - TAG
    original = sb._anfrage
    def anfrage(methode, pfad, params):
        if datetime.fromisoformat(params['fromStartTime']).date() == langsam:
            clock[0] += nc.LF_FRIST_S
        return original(methode, pfad, params)
    monkeypatch.setattr(sb, '_anfrage', anfrage)
    aus = welt.lauf(uhr=lambda: clock[0], ende=100.0)
    assert aus['lesbar']
    assert langsam not in aus['tage']
    assert JETZT.date() - 2 * TAG in aus['tage']
    assert len(aus['tage']) == 29
    assert 'nicht abrufbar' in aus['hinweis']
    # Das unveraenderte Gesamtbudget beendet weiterhin den Lauf.
    welt.leer()
    clock[0] = 0.0
    aus = welt.lauf(uhr=lambda: clock[0], ende=nc.LF_FRIST_S)
    assert JETZT.date() - 2 * TAG not in aus['tage']


def test_e5d_juengste_tage_zuerst(welt, monkeypatch):
    # RED: Budget geht fuer aelteste Tage drauf. Naechster:
    # test_beispiel10c_nachlese_und_wochenlauf prueft nur volle Laeufe.
    gelesen = []
    original = welt.modul._tag_lesen
    def lesen(tag, *args):
        gelesen.append(tag)
        if len(gelesen) == 10:
            # W13 E5f: nur Gesamtbudget beendet den Lauf, nicht Tagesfehler.
            raise welt.modul.FristFehler('Fixture-Budget')
        return original(tag, *args)
    monkeypatch.setattr(welt.modul, '_tag_lesen', lesen)
    teil = welt.lauf()
    assert gelesen == [JETZT.date() - n * TAG for n in range(10)]
    assert all(JETZT.date() - n * TAG in teil['tage'] for n in range(1, 8))
    gelesen.clear()
    monkeypatch.setattr(welt.modul, '_tag_lesen', original)
    ganz = welt.lauf()
    assert len(ganz['tage']) == 30
    assert ganz['heute']['tag'] == JETZT.date()


# E5a Abhaengigkeiten vor Aenderung: Filter -> _tag_lesen -> lesen/_ausgabe;
# Ablage-Leser -> ablage_zustand (Bestandsschloss), Preisleser unveraendert.
# Konsument: cockpit_realkosten_quelle; weitere Schreibstellen: leer.


def test_e5b_a_kaputte_beobachtung_sperrt_nur_sich(welt):
    # Fehler: eine kaputte Token-Angabe vernichtet auch gesunde Beobachtungen.
    # Naechster: test_e4e_token_angabe_fehlt_behaelt_modell (nur fehlende usage).
    for wert in (None, 'kaputt', -1):
        welt.leer()
        tag = JETZT.date() - TAG
        welt.setze(tag, [zeile(), zeile(input=wert, output=5)])
        aus = welt.lauf()
        assert aus['lesbar']
        w = aus['tage'][tag][MODELL]
        # W13 E5h: kaputte Mengen sind keine fehlenden Preise.
        assert w['usd'] == 2 and w['beobachtungen'] == 2 and w['ohne_preis'] == 0
        assert w['ohne_menge'] == 1


def test_e5b_a_gestern_bleibt_bei_netzfehler(welt):
    # Fehler: nach Tagesende gelesener Vortag ohne Fertigmarke verschwindet.
    # Naechster: test_e5a_netzfehler_heute_behaelt_tage (nur fertige Alttage).
    gestern = JETZT.date() - TAG
    welt.setze(gestern, [zeile()])
    welt.daten[(JETZT.date(), None)] = sb.SpurenBackendFehler('fixture')
    for _ in range(2):
        aus = welt.lauf()
        assert aus['lesbar'] and aus['tage'][gestern][MODELL]['usd'] == 2
        assert not az.lies(ABLAGE)['tage'][gestern.isoformat()].get('fertig_gelesen_am')
    # Ein ausschliesslich waehrend des Tages gelesener Stand ist nicht voll.
    welt.leer()
    welt.lauf(jetzt=JETZT - TAG)
    welt.daten[(gestern, None)] = sb.SpurenBackendFehler('fixture')
    aus = welt.lauf()
    assert gestern not in aus['tage']


def test_e5a2_modellname_wie_im_filter(welt, monkeypatch):
    # RED: Filter findet providedModelName, Client/Preis nutzen dagegen model.
    # Naechster: test_e5a_claude_ueber_andere_anbieter (nur identische Namen).
    tag = JETZT.date() - TAG
    name = 'agy/claude-test'
    welt.katalog[name] = preis(3)
    welt.setze(tag, [{**zeile('claude-test'), 'providedModelName': name},
                    {**zeile('openai/falsch'), 'providedModelName': MODELL},
                    {**zeile(), 'providedModelName': ''}])
    aus = welt.lauf()
    assert aus['lesbar']
    assert set(aus['tage'][tag]) == {name, MODELL}
    assert aus['tage'][tag][name]['anbieter'] == 'Agy'
    assert aus['tage'][tag][name]['usd'] == 3
    assert aus['tage'][tag][name]['beobachtungen'] == 1
    assert aus['tage'][tag][MODELL]['usd'] == 4
    assert aus['tage'][tag][MODELL]['beobachtungen'] == 2
    # Ungenaue API liefert jede Zeile auf jede Abfrage: Client bleibt disjunkt.
    original = sb._anfrage
    def ungenau(methode, pfad, params):
        antwort = original(methode, pfad, params)
        if params['fromStartTime'].startswith(tag.isoformat()):
            antwort['data'] = deepcopy(welt.daten[(tag, None)]['data'])
        return antwort
    monkeypatch.setattr('spuren_backend._anfrage', ungenau)
    welt.leer()
    assert welt.lauf()['tage'][tag] == aus['tage'][tag]


def test_e5a2_claude_ueber_unbekannten_weg(welt, monkeypatch):
    # RED: weder Basis noch vier Anbieter-Abfragen laden opencode/claude.
    # Naechster: test_e5a_claude_ueber_andere_anbieter (nur vier bekannte Praefixe).
    tag = JETZT.date() - TAG
    fremde = ['opencode/claude-test', 'kuenftig/claude-test']
    bekannte = ['agy/claude-test', 'commandcode/claude-test',
                'openai/claude-test', 'opencode-go/claude-test']
    eigene = ['claude-test', 'claude/claude-test', 'anthropic/claude-test']
    welt.katalog[fremde[0]] = preis(5)
    welt.setze(tag, [zeile(m) for m in fremde + bekannte + eigene] + [zeile()])
    aus = welt.lauf()
    assert aus['lesbar']
    assert set(aus['tage'][tag]) == set(fremde + bekannte + [MODELL])
    for m in fremde:
        assert aus['tage'][tag][m]['anbieter'] == 'ohne Zuordnung'
    assert aus['tage'][tag][fremde[0]]['usd'] == 5
    assert aus['tage'][tag][fremde[1]]['usd'] is None
    assert fremde[1] in aus['modelle_ohne_preis']
    assert all(w['beobachtungen'] == 1 for w in aus['tage'][tag].values())
    # Neue Abfrage schliesst Orca serverseitig aus (keine volle Claude-Menge).
    erwartet = {('contains', 'claude'), ('contains', '/'),
                ('does not contain', 'anthropic/'), ('does not contain', 'claude/')}
    assert any(erwartet <= {(f['operator'], f['value']) for f in json.loads(p['filter'])}
               for p in welt.aufrufe)
    original = sb._anfrage
    def ungenau(methode, pfad, params):
        antwort = original(methode, pfad, params)
        if params['fromStartTime'].startswith(tag.isoformat()):
            antwort['data'] = deepcopy(welt.daten[(tag, None)]['data'])
        return antwort
    monkeypatch.setattr('spuren_backend._anfrage', ungenau)
    welt.leer()
    assert welt.lauf()['tage'][tag] == aus['tage'][tag]


def test_e5a_claude_ueber_andere_anbieter(welt, monkeypatch):
    # RED: 'contains claude' wirft Agy/Command Code samt Preisen weg.
    # Naechster: test_nichtclaude_ohne_preis_und_zuordnung (keine Claude-Namen).
    tag = JETZT.date() - TAG
    fremde = ['agy/claude-test', 'commandcode/anthropic/claude-test',
              'openai/claude-test', 'opencode-go/claude-test']
    eigene = ['claude-test', 'claude/claude-test', 'anthropic/claude-test']
    welt.setze(tag, [zeile(m) for m in fremde + eigene] + [zeile()])
    welt.katalog[fremde[1]] = preis(3)
    originale_anfrage = sb._anfrage
    anfragen = []
    def anfrage(methode, pfad, params):
        filter_ = json.loads(params['filter'])
        anfragen.append(filter_)
        # API-Filter wirklich nachspielen: Basismenge laedt nie native Claude-Zeilen.
        antwort = originale_anfrage(methode, pfad, params)
        rows = antwort['data']
        for f in filter_:
            if f['column'] != 'providedModelName':
                continue
            op, value = f['operator'], f['value']
            rows = [r for r in rows if (
                value not in r['model'] if op == 'does not contain' else
                value in r['model'] if op == 'contains' else
                r['model'].startswith(value) if op == 'starts with' else False)]
        antwort['data'] = rows
        return antwort
    monkeypatch.setattr('spuren_backend._anfrage', anfrage)
    aus = welt.lauf()
    assert aus['lesbar']
    assert set(aus['tage'][tag]) == set(fremde + [MODELL])
    assert aus['tage'][tag][fremde[1]]['usd'] == 3
    assert set(aus['modelle_ohne_preis']) == set(fremde) - {fremde[1]}
    assert all(w['beobachtungen'] == 1 for w in aus['tage'][tag].values())
    for prefix in ('agy/', 'commandcode/', 'opencode-go/', 'openai/'):
        assert any(any(f['operator'] == 'starts with' and f['value'] == prefix for f in fs)
                   and any(f['operator'] == 'contains' and f['value'] == 'claude' for f in fs)
                   for fs in anfragen)


def test_e5a_netzfehler_heute_behaelt_tage(welt):
    # RED: heutiger Ausfall vernichtet alle bereits fertigen Tage in der Ausgabe.
    # Naechster: test_nichtclaude_ausfall_und_zeitgrenze (bisher nur Ablage-Erhalt).
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [zeile()])
    assert welt.lauf()['lesbar']
    welt.daten[(JETZT.date(), None)] = sb.SpurenBackendFehler('PRIVATE')
    aus = welt.lauf()
    assert aus['lesbar'] and aus['hinweis'] == 'heute nicht abrufbar'
    assert aus['heute'] == {} and aus['tage'][tag][MODELL]['usd'] == 2
    # W13 E5c: der Datenstand stammt aus dem erfolgreichen Abruf, nicht dem Preisdatum.
    assert aus['stand'] == JETZT.isoformat()
    # W13 E5b A2: nach Tagesende vollstaendig gelesen, Nachlese bleibt faellig.
    assert JETZT.date() - TAG in aus['tage']
    welt.aufrufe.clear()
    aus = welt.lauf()
    assert aus['tage'][tag][MODELL]['usd'] == 2
    assert not any(p['fromStartTime'].startswith(tag.isoformat()) for p in welt.aufrufe)
    # Wochen-Nachlese scheitert am ersten Tag; alte fertige Tage bleiben.
    erster = JETZT.date() - 30 * TAG
    welt.daten[(erster, None)] = sb.SpurenBackendFehler('PRIVATE')
    az.aendere(ABLAGE, lambda z: {**z, 'letzter_gesamtlauf': (JETZT - 8 * TAG).isoformat()})
    aus = welt.lauf()
    assert aus['lesbar'] and aus['tage'][tag][MODELL]['usd'] == 2 and aus['heute'] == {}
    # Nie eine Null fuer eine ganz fehlende Tagesdatei einsetzen.
    az.aendere(ABLAGE, lambda z: {**z, 'tage': {tag.isoformat(): z['tage'][tag.isoformat()]}})
    aus = welt.lauf()
    assert erster not in aus['tage'] and aus['tage'][tag][MODELL]['usd'] == 2


@pytest.mark.parametrize('inhalt', ['{kaputt', '{"schema": "fremd"}',
                                   '{"schema": 1, "eintraege": {"tage": []}}'])
def test_e5a_kaputte_ablage_neu_aufbauen(welt, inhalt):
    # RED: kaputte Ablage bleibt dauerhaft unlesbar statt Sicherung + Neuaufbau.
    # Naechster: test_e4e_ablage_lesefehler_loescht_nichts (bisher immer Abbruch).
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [zeile()])
    assert welt.lauf()['lesbar']
    pfad = Path(az.pfad(ABLAGE))
    pfad.write_text(inhalt, encoding='utf-8')
    aus = welt.lauf()
    assert aus['lesbar'] and aus['hinweis'] == 'Ablage neu aufgebaut'
    assert aus['tage'][tag][MODELL]['usd'] == 2
    # W13 E5a: die bestehende .lock ist keine Sicherung; nur Zeitstempel-Dateien.
    sicherungen = [p for p in pfad.parent.iterdir()
                   if p.name.startswith(ABLAGE + '.') and p.name.endswith('Z')]
    assert len(sicherungen) == 1 and sicherungen[0].read_text(encoding='utf-8') == inhalt
    assert az.lies(ABLAGE)['tage'][tag.isoformat()]['modelle'][MODELL]['usd'] == 2


# E4e RED: eine erfolgreiche Preisquelle sperrt den Retry der ausgefallenen.
# Naechster: test_e4c_preise_nachholen (bisher nur totaler Ausfall).
@pytest.mark.parametrize('ausfall', [lm.MODELSDEV_URL, lm.OPENCODE_URL])
def test_e4e_preisquelle_teilausfall(welt, monkeypatch, ausfall):
    original = importlib.import_module('scripts.langfuse_modelle').preise_abrufen
    monkeypatch.setattr('langfuse_modelle.preise_abrufen', original)
    tag = JETZT.date() - 3 * TAG
    zen = 'opencode/zen-test'
    welt.setze(tag, [zeile(), zeile(zen)])
    aufrufe = []
    def holen(url):
        aufrufe.append(url)
        if url == ausfall and zeit[0] < JETZT + timedelta(hours=1):
            raise OSError('PRIVATE Preisquelle')
        if url == lm.MODELSDEV_URL:
            return {'openai': {'models': {'gpt-test': {'cost': {'input': 2, 'output': 10}}}}}
        if url == lm.OPENCODE_URL:
            return {'data': [{'id': 'zen-test', 'cost': {'text': {
                'input': {'price': 3}, 'output': {'price': 10}}}}]}
        raise AssertionError('Kein Moat-Abruf')
    zeit = [JETZT]
    aus = welt.lauf(jetzt=zeit[0], holen=holen)
    assert aus['lesbar']
    bekannt, fehlt = (zen, MODELL) if ausfall == lm.MODELSDEV_URL else (MODELL, zen)
    assert aus['tage'][tag][bekannt]['usd'] is not None
    assert aus['tage'][tag][fehlt]['usd'] is None
    gespeichert = deepcopy(az.lies(ABLAGE)['preise'][bekannt])
    anzahl = len(aufrufe)
    zeit[0] = JETZT + timedelta(minutes=59)
    welt.lauf(jetzt=zeit[0], holen=holen)
    assert len(aufrufe) == anzahl
    zeit[0] = JETZT + timedelta(hours=1)
    aus = welt.lauf(jetzt=zeit[0], holen=holen)
    assert len(aufrufe) > anzahl
    assert aus['tage'][tag][fehlt]['usd'] is not None
    assert az.lies(ABLAGE)['preise'][bekannt] == gespeichert
    assert aus['preis_stand'][fehlt]['abruf_datum'] == JETZT.date().isoformat()
    anzahl = len(aufrufe)
    welt.lauf(jetzt=zeit[0] + timedelta(hours=2), holen=holen)
    assert len(aufrufe) == anzahl


# E4e RED: fehlende usageDetails verlieren den bekannten Modell-/Anbieternamen.
# Naechster: test_e4c_einzelne_beobachtung_macht_quelle_nicht_unlesbar (ungueltiger Name).
@pytest.mark.parametrize('usage', [None, {}, 'ungueltig'])
def test_e4e_token_angabe_fehlt_behaelt_modell(welt, usage):
    tag = JETZT.date() - TAG
    welt.setze(tag, [{'model': MODELL, 'usageDetails': usage}])
    aus = welt.lauf()
    assert aus['lesbar']
    assert set(aus['tage'][tag]) == {MODELL}
    w = aus['tage'][tag][MODELL]
    assert w['anbieter'] == 'ChatGPT/Codex'
    # W13 E5h: bekannter Preis bleibt bekannt; die fehlende Menge hat einen eigenen Zaehler.
    assert w['usd'] is None and w['ohne_preis'] == 0 and w['tokens'] == 0
    assert w['ohne_menge'] == 1
    assert aus['modelle_ohne_preis'] == []


# E4e RED: az.lies meldet Fehler, danach ersetzt der Leser die ganze Ablage.
# Naechster: test_beispiel10c_nachlese_und_wochenlauf (nur gesunde Ablage).
@pytest.mark.parametrize('fehler', ['gesperrt', 'kaputt', 'fremde Form'])
def test_e4e_ablage_lesefehler_loescht_nichts(welt, monkeypatch, fehler):
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [zeile()])
    assert welt.lauf()['lesbar']  # fehlende Datei ist normaler Erststart.
    pfad = Path(az.pfad(ABLAGE))
    if fehler == 'kaputt':
        pfad.write_text('{PRIVATE', encoding='utf-8')
    elif fehler == 'fremde Form':
        pfad.write_text('{"schema": "PRIVATE"}', encoding='utf-8')
    else:
        import builtins
        original = builtins.open
        def gesperrt(name, *args, **kwargs):
            if str(name) == str(pfad):
                raise PermissionError('PRIVATE gesperrt')
            return original(name, *args, **kwargs)
        monkeypatch.setattr('builtins.open', gesperrt)
    vorher = pfad.read_bytes()
    writes = []
    monkeypatch.setattr('ablage_zustand.aendere', lambda *a, **kw: writes.append(a) or True)
    aus = welt.lauf()
    # W13 E5a: Inhaltsschaden wird gesichert und neu aufgebaut; nur Sperre stoppt.
    if fehler == 'gesperrt':
        assert not aus['lesbar']
        assert writes == []
        assert Path(az.pfad(ABLAGE)).read_bytes() == vorher
    else:
        assert aus['lesbar'] and aus['hinweis'] == 'Ablage neu aufgebaut'
        assert writes
        sicherungen = [p for p in pfad.parent.iterdir()
                       if p.name.startswith(ABLAGE + '.') and p.name.endswith('Z')]
        assert len(sicherungen) == 1 and sicherungen[0].read_bytes() == vorher
    assert 'PRIVATE' not in str(aus)


# E4e RED: Adressen/URLs gelangen als Modellkennung in Ausgabe und Ablage.
# Naechster: test_e4c_einzelne_beobachtung_macht_quelle_nicht_unlesbar (nur Leerzeichen).
@pytest.mark.parametrize('name', ['https://intern.example/v1', 'user@intern.example',
                                 'openai/user@intern.example'])
def test_e4e_modellname_keine_adresse(welt, name):
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile(name), zeile('openai/x:free@v+1')])
    aus = welt.lauf()
    assert aus['lesbar']
    assert name not in str(aus)
    assert name not in str(az.lies(ABLAGE))
    assert aus['tage'][tag]['unbekanntes Modell']['ohne_preis'] == 1
    assert 'openai/x:free@v+1' in aus['tage'][tag]


# Naechster: test_tickets_graphql_mehrere_seiten_und_geloeschter_autor;
# nur neu: Observations-Cursor, volle 1000er-Seite und atomarer Tagesabbruch.
def test_beispiel10b_seiten_und_abbruch(welt):
    # W13 E5d: Fehler am ersten abgeschlossenen Tag statt zuletzt im Backfill;
    # dieselbe Grenze: ohne zuvor gelesene volle Tage keine Teilantwort.
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile()] * 1000, folge="weiter")
    welt.setze(tag, [zeile()], cursor="weiter")
    aus = welt.lauf()
    assert aus["lesbar"] and aus["hinweis"] == ""
    assert aus["tage"][tag][MODELL]["usd"] == pytest.approx(2002)
    assert aus["tage"][tag][MODELL]["beobachtungen"] == 1001
    assert len(aus["tage"]) == 30
    assert JETZT.date() not in aus["tage"]
    for fehler in (sb.SpurenBackendFehler("PRIVATE https://intern"),
                   {"data": [zeile()], "meta": {"cursor": "weiter"}},
                   {"data": [], "meta": None}, {"data": "ungueltig", "meta": {}}):
        welt.leer()
        welt.daten[(tag, "weiter")] = fehler
        aus = welt.lauf()
        # W13 E5f: kaputte Seite sperrt nur ihren Tag; gesunde aeltere
        # Tage werden weiter gelesen, daher bleibt deren Ergebnis sichtbar.
        assert aus['lesbar'] and tag not in aus['tage']
        assert tag - TAG in aus['tage'] and aus['hinweis']
        assert tag.isoformat() not in az.lies(ABLAGE).get("tage", {})
        assert "PRIVATE" not in str(aus) and "https://" not in str(aus)


# Naechster: test_beispiel09_claude_tag_fehlt; nur neu: 24-h-Nachlese,
# persistierte Fertigmarke, spaete Beobachtung und faelliger 7-Tage-Lauf.
def test_e6d_wochenlauf_trotz_dauerhaftem_fehltag(welt):
    # RED: dauerhafter Fehltag haelt Zyklus offen; gesunde Tage werden nie wieder gelesen.
    # Nachbar: test_beispiel10c_nachlese_und_wochenlauf hat keinen dauerhaften Ausfall.
    fehlt = JETZT.date() - 10 * TAG
    gesund = JETZT.date() - 3 * TAG
    welt.daten[(fehlt, None)] = sb.SpurenBackendFehler('Fixture-Ausfall')
    welt.setze(gesund, [zeile()])
    aus = welt.lauf()
    assert aus['lesbar'] and fehlt not in aus['tage'] and aus['hinweis']
    zustand = az.lies(ABLAGE)
    assert not zustand.get('gesamtlauf_begonnen_am')
    assert zustand['letzter_gesamtlauf'] == JETZT.isoformat()
    assert fehlt.isoformat() in zustand['fehlversuche']
    welt.aufrufe.clear()
    welt.lauf(jetzt=JETZT + TAG)
    gelesen = {datetime.fromisoformat(p['fromStartTime']).date() for p in welt.aufrufe}
    assert fehlt in gelesen and gesund not in gelesen
    welt.aufrufe.clear()
    welt.setze(gesund, [zeile(input=3 * MIO)])
    aus = welt.lauf(jetzt=JETZT + welt.modul.WOCHENLAUF)
    gelesen = {datetime.fromisoformat(p['fromStartTime']).date() for p in welt.aufrufe}
    assert gesund in gelesen and fehlt in gelesen
    assert len(gelesen) == welt.modul.FENSTER_TAGE + 1
    assert aus['tage'][gesund][MODELL]['usd'] == 6
    assert fehlt not in aus['tage'] and aus['hinweis']
    assert not az.lies(ABLAGE).get('gesamtlauf_begonnen_am')


def test_beispiel10c_nachlese_und_wochenlauf(welt):
    heute = JETZT.date()
    gestern = heute - TAG
    welt.setze(gestern, [zeile()])
    welt.setze(heute, [zeile(input=3 * MIO)])
    aus = welt.lauf()
    assert aus["heute"]["modelle"][MODELL]["usd"] == 6
    assert "fertig_gelesen_am" not in az.lies(ABLAGE)["tage"][gestern.isoformat()]
    assert az.lies(ABLAGE)["tage"][(heute - 2 * TAG).isoformat()]["fertig_gelesen_am"]
    welt.aufrufe.clear()
    welt.setze(gestern, [zeile(), {**zeile(), "createdAt": heute.isoformat() + "T03:00:00Z"}])
    aus = welt.lauf(jetzt=JETZT + TAG)
    assert aus["tage"][gestern][MODELL]["usd"] == 4
    assert az.lies(ABLAGE)["tage"][gestern.isoformat()]["fertig_gelesen_am"]
    # W13 E5a2: Basis plus Anbieter- und unbekannte-Claude-Wege je Tag.
    assert len(welt.aufrufe) == 3 * (1 + len(welt.modul.ZUSATZ_FILTER))
    assert (heute - 30 * TAG).isoformat() not in az.lies(ABLAGE)["tage"]
    welt.aufrufe.clear()
    welt.lauf(jetzt=JETZT + TAG)
    # W13 E5a2: zwei unmarkierte Tage mit der zusaetzlichen Restmengen-Abfrage.
    assert len(welt.aufrufe) == 2 * (1 + len(welt.modul.ZUSATZ_FILTER))
    welt.katalog[MODELL] = preis(eingabe=4)
    welt.aufrufe.clear()
    aus = welt.lauf(jetzt=JETZT + 7 * TAG)
    # W13 E5a2: 31 Tage inklusive heute mit der zusaetzlichen Restmengen-Abfrage.
    assert len(welt.aufrufe) == 31 * (1 + len(welt.modul.ZUSATZ_FILTER))
    assert aus["tage"][gestern][MODELL]["usd"] == 8  # Wochenlauf bewertet neu.
    welt.leer()
    grenze = JETZT.replace(hour=0) + TAG  # gestern: Tagesende + genau 24 h.
    welt.lauf(jetzt=grenze - timedelta(microseconds=1))
    assert "fertig_gelesen_am" not in az.lies(ABLAGE)["tage"][gestern.isoformat()]
    welt.lauf(jetzt=grenze)
    assert az.lies(ABLAGE)["tage"][gestern.isoformat()]["fertig_gelesen_am"]


# Naechster: test_moat_fehler_faellt_laut_auf_liste_zurueck;
# nur neu: echter preise_abrufen-Weg mit bewusst gesperrtem Moat im Leser.
def test_beispiel14_rabattpreis_nicht_als_listenpreis(welt, monkeypatch, capsys):
    original = importlib.import_module("scripts.langfuse_modelle").preise_abrufen
    monkeypatch.setattr("langfuse_modelle.preise_abrufen", original)
    # Originalfunktion benutzt ihr eigenes Modul; die URLs sind identisch.
    namen = ("commandcode/deepseek/deepseek-v4.1-flash", "commandcode/z-ai/glm-5.3-flash")
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile(m) for m in namen])
    gesehen = []

    def holen(url):
        gesehen.append(url)
        if url == lm.MODELSDEV_URL:
            return {"commandcode": {"models": {
                "deepseek/deepseek-v4.1-flash": {"name": "Deepseek", "cost": {"input": .15, "output": .60, "cache_read": .003}},
                "z-ai/glm-5.3-flash": {"name": "GLM", "cost": {"input": .15, "output": .50, "cache_read": .03}}}}}
        if url == lm.OPENCODE_URL:
            return {"data": []}
        return "Deepseek save 60% in $0.06 out $0.24 cache $0.0012 GLM save 70% in $0.045 out $0.15 cache $0.009"

    aus = welt.lauf(holen=holen)
    assert aus["lesbar"]
    assert lm.MOAT_URL not in gesehen
    for m in namen:
        assert aus["tage"][tag][m]["usd"] == pytest.approx(.15)
        assert aus["preis_stand"][m] == {"quelle": "models.dev", "abruf_datum": JETZT.date().isoformat(), "art": "liste"}
    katalog = az.lies(ABLAGE)["preise"]
    assert katalog[namen[0]]["stufen"][0]["preise"] == {"eingabe": .15, "ausgabe": .60, "cache_lesen": .003}
    assert katalog[namen[1]]["stufen"][0]["preise"] == {"eingabe": .15, "ausgabe": .50, "cache_lesen": .03}
    assert capsys.readouterr().out == ""
    welt.leer()

    def ausfall(url):
        if url == lm.MODELSDEV_URL:
            raise OSError("PRIVATE https://intern")
        return holen(url)

    aus = welt.lauf(holen=ausfall)
    assert set(aus["modelle_ohne_preis"]) == set(namen)
    assert all(aus["tage"][tag][m]["usd"] is None for m in namen)
    assert capsys.readouterr().out == ""


# Naechster: test_beispiel03_claude_tageswerte_cache_dauer;
# nur neu: Kontext je Beobachtung (nicht Tag), Cache-Anteile und fehlende Art.
def test_w16_unbekannte_token_art(welt):
    # Nachbar: token_arten_und_kontextstufe; neu: Verlust-Hinweis und Altbestand.
    # Drei Tage alt: jenseits der regulaeren 24-h-Nachlese, daher fertig gespeichert.
    tag = JETZT.date() - 3 * TAG
    for total, erwartet in ((140, True), (100, False), ('fehlt', True), (None, True)):
        welt.leer()
        usage = {'input': 100, 'neue_art': 40, 'fremder Text': 20}
        if total != 'fehlt':
            usage['total'] = total
        welt.setze(tag, [dict(model=MODELL, usageDetails=usage)])
        aus = welt.lauf()
        m = aus['tage'][tag][MODELL]
        assert m['tokens'] == 100
        assert m['usd'] is not None and m['usd'] > 0
        assert m['ohne_menge'] == 0
        assert bool(m.get('unbekannte_token_arten')) == erwartet
        if erwartet:
            assert m['unbekannte_token_arten'] == {'neue_art': 1, 'unbekannt': 1}
        # Ein gespeicherter Tag ohne neues Feld bleibt gueltig, kein Neulesen.
        def ohne_neues_feld(z):
            for d in z['tage'].values():
                for w in d['modelle'].values():
                    w.pop('unbekannte_token_arten', None)
            return z
        az.aendere(ABLAGE, ohne_neues_feld)
        welt.aufrufe.clear()
        alt = welt.lauf()
        assert not alt['tage'][tag][MODELL].get('unbekannte_token_arten')
        assert all(datetime.fromisoformat(p['fromStartTime']).date() != tag for p in welt.aufrufe)


@pytest.mark.parametrize('total', [None, -5, 'x', True])
@pytest.mark.parametrize('token', [0, 100])
def test_w16_ungueltiges_total_nur_ohne_bekannte_menge(welt, total, token):
    # Beispiel 27; Nachbar: test_w16_unbekannte_token_art (hat bekannte Token).
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile(input=token, total=total)])
    w = welt.lauf()['tage'][tag][MODELL]
    assert w['tokens'] == token
    assert w['ohne_menge'] == (1 if token == 0 else 0)
    assert w['ohne_preis'] == 0
    if token:
        assert w['usd'] == pytest.approx(token * 2 / MIO)
    else:
        assert w['usd'] is None


def test_nichtclaude_token_arten_und_kontextstufe(welt):
    p = welt.katalog[MODELL]
    p["stufen"] += [
        {"bedingung": {"value": 4 * MIO}, "preise": {"eingabe": 8}},
        {"bedingung": {"value": 2 * MIO}, "preise": {"eingabe": 4, "ausgabe": 20, "cache_lesen": .2, "input_cache_creation": 5}}]
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile(output=MIO, input_cached_tokens=MIO, input_cache_creation=MIO,
                          total=99 * MIO, output_reasoning_tokens=50 * MIO),
                     zeile(input=2 * MIO), zeile(input=5 * MIO),
                     zeile(input=5 * MIO, output=1)])
    aus = welt.lauf()
    w = aus["tage"][tag][MODELL]
    assert w["tokens"] == 16 * MIO + 1
    assert w["usd"] == pytest.approx(29.2 + 4 + 40)
    assert w["ohne_preis"] == 1 and w["beobachtungen"] == 4
    assert aus["modelle_ohne_preis"] == [MODELL]
    # Ein einzelner dauerbenannter Schreibpreis ist verwendbar, keine Dauer erfinden.
    welt.leer()
    p["stufen"] = [{"bedingung": None, "preise": {"input_cache_creation_1h": 7}}]
    welt.setze(tag, [zeile(input=0, input_cache_creation=MIO)])
    assert welt.lauf()["tage"][tag][MODELL]["usd"] == 7


# Naechster: test_claude_verbrauch_ohne_preis_und_fremde;
# nur neu: Anbieter-Praefixe, teilweise unbepreiste Beobachtungen, UTC-Fenster.
def test_nichtclaude_ohne_preis_und_zuordnung(welt):
    tag = JETZT.date() - TAG
    namen = {"commandcode/x": "Command Code", "opencode-go/x": "opencode-go",
             MODELL: "ChatGPT/Codex", "agy/x": "Agy", "ohne-praefix": "ohne Zuordnung"}
    welt.setze(tag, [zeile(m) for m in namen] + [zeile("null", input=0), zeile("agy/x", input=0)])
    welt.setze(JETZT.date(), [zeile("agy/heute")])
    aus = welt.lauf()
    assert set(aus["modelle_ohne_preis"]) == set(namen) - {MODELL}
    assert aus["heute"]["modelle_ohne_preis"] == ["agy/heute"]
    for m, anbieter in namen.items():
        assert aus["tage"][tag][m]["anbieter"] == anbieter
        if m != MODELL:
            assert aus["tage"][tag][m]["usd"] is None
            assert aus["tage"][tag][m]["ohne_preis"] == 1
    assert aus["tage"][tag]["agy/x"]["beobachtungen"] == 2
    assert aus["tage"][tag]["null"]["ohne_preis"] == 0
    assert aus["tage"][tag]["null"]["tokens"] == 0
    assert "https://" not in str(aus)
    # Unbekannte oder nicht endliche Mengen duerfen keine Teilzahl ergeben.
    for bad in (None, -1, True, float("nan"), "1"):
        welt.leer()
        welt.setze(tag, [zeile(input=bad)])
        # W13 E5b2 / A1: unbekannte Menge betrifft diese Beobachtung,
        # nicht die Lesbarkeit der Quelle; niemals eine erfundene Teilzahl.
        aus = welt.lauf()
        assert aus['lesbar']
        assert aus['tage'][tag][MODELL]['usd'] is None
        # W13 E5h: bekannter Preis, aber unlesbare Menge, getrennt zaehlen.
        assert aus['tage'][tag][MODELL]['ohne_preis'] == 0
        assert aus['tage'][tag][MODELL]['ohne_menge'] == 1


# Naechster: test_taeglich_echter_ablauf_alle_namen_und_zweite_runde;
# nur neu: genau ein UTC-Tagesversuch, persistierter Rueckfall ohne Datumserfindung.
# E8b-6: Aenderungen in den sieben Brief-Dateien. Abhaengigkeiten:
# Tagesablage -> Nicht-Claude-Leser -> Realkosten-Quelle -> optionales Schema
# -> Kacheln/Detailseiten; Preiskatalog und spuren_backend nur lesen.
# Andere Schreibstellen: leer. Alle neuen Testwerte sind erfunden.
def adapter(kennung, cli='pi', *, name='cli_adapter.verbrauch', details=None, **usage):
    metadata = {'attributes.langsmith.metadata.ks_verbrauch_cli': cli}
    if details is not None:
        metadata['attributes.gen_ai.usage.input_token_details'] = details
    return dict(zeile(**usage), id=kennung, name=name, metadata=metadata)


def stufenpreis(welt):
    p = preis()
    p['stufen'].append({'bedingung': {'value': 272_000}, 'preise': {
        'eingabe': 4, 'ausgabe': 20, 'cache_lesen': .2, 'cache_schreiben_5m': 5}})
    welt.katalog[MODELL] = p


def nachfragen(welt):
    return [p for p in welt.aufrufe if p['fields'] in ('core', 'core,metadata')]


@pytest.mark.parametrize('obere_stufe', ['vollstaendig', 'unbekannt', 'billiger'])
def test_w16_lauf_summe_grundtarif(welt, obere_stufe):
    # Nachbar: token_arten_und_kontextstufe; dort kein Adapter-/CLI-Merkmal.
    stufenpreis(welt)
    tag = JETZT.date() - TAG
    welt.setze(tag, [adapter('summe', input=5 * MIO, input_cached_tokens=0)])
    aus = welt.lauf()
    w = aus['tage'][tag][MODELL]
    assert w['usd'] == 10
    assert w['aufschlag_offen_usd'] == 10
    assert w['cache_fehlt'] == 0
    assert len(nachfragen(welt)) == 1 and nachfragen(welt)[0]['fields'] == 'core'
    welt.leer()
    welt.setze(tag, [adapter('klein', input=272_000, input_cached_tokens=0)])
    w = welt.lauf()['tage'][tag][MODELL]
    assert w['usd'] == pytest.approx(.544) and w['aufschlag_offen_usd'] == 0
    assert not nachfragen(welt)
    if obere_stufe != 'vollstaendig':
        welt.leer()
        stufenpreis(welt)
        oben = welt.katalog[MODELL]['stufen'][1]['preise']
        if obere_stufe == 'unbekannt':
            del oben['cache_schreiben_5m']
        else:
            oben.update(eingabe=1, cache_schreiben_5m=1)
        welt.setze(tag, [adapter('rand', input=300_000, input_cached_tokens=0,
                                input_cache_creation=100_000)])
        aus = welt.lauf()
        assert aus['lesbar'] and aus['hinweis'] == ''
        w = aus['tage'][tag][MODELL]
        assert w['usd'] == pytest.approx(.85)
        assert w['aufschlag_offen_usd'] == 0
        assert w['aufschlag_unbekannt'] == int(obere_stufe == 'unbekannt')
        gespeichert = az.lies(ABLAGE)['tage'][tag.isoformat()]['modelle'][MODELL]
        assert gespeichert == w
        # Wiederlesen der Ablage darf den neuen Zaehler nicht verwerfen.
        assert welt.lauf()['tage'][tag][MODELL] == w


@pytest.mark.parametrize('name,cli', [('cli_adapter.verbrauch', 'opencode'),
                                    ('opencode.llm', 'opencode'),
                                    ('cli_adapter.verbrauch', 'neue-quelle')])
def test_w16_einzelaufruf_behaelt_stufe(welt, name, cli):
    # Nachbar: lauf_summe_grundtarif; nur hier gleicher Name, andere Quelle/Plugin.
    stufenpreis(welt)
    tag = JETZT.date() - TAG
    welt.setze(tag, [adapter('einzeln', cli, name=name, input=300_000, input_cached_tokens=0)])
    w = welt.lauf()['tage'][tag][MODELL]
    assert w['usd'] == pytest.approx(1.2)
    assert w['aufschlag_offen_usd'] == 0 and w['cache_fehlt'] == 0
    assert len(nachfragen(welt)) == (1 if name == 'cli_adapter.verbrauch' else 0)


def test_w16_nachfrage_voller_schluessel(welt):
    # Nachbar: cache_aus_metadaten prueft Seiten/IDs ohne Kontextstufe;
    # hier muss der echte Filter trotz leerer Antwort bei kurzem Key wirken.
    stufenpreis(welt)
    tag = JETZT.date() - TAG
    alt = JETZT.date() - 3 * TAG
    welt.setze(alt, [zeile()])
    welt.lauf()

    def marke_zwei(z):
        z['tage'][alt.isoformat()]['rechnung'] = 2
        return z

    az.aendere(ABLAGE, marke_zwei)
    assert az.lies(ABLAGE)['tage'][alt.isoformat()]['modelle'][MODELL]['usd'] == 4
    for datum in (tag, alt):
        welt.setze(datum, [adapter('summe-mit-cache', input=MIO,
            details="{'cache_read': 600000, 'cache_creation': 100000}")])
    welt.aufrufe.clear()
    # Die welt-Attrappe liefert fuer jeden anderen Metadaten-Key leere Daten.
    aus = welt.lauf()
    assert aus['lesbar'] and aus['hinweis'] == ''
    for datum in (tag, alt):
        w = aus['tage'][datum][MODELL]
        assert w['usd'] == pytest.approx(.91)  # .6 + .06 + .25, Grundtarif
        assert w['aufschlag_offen_usd'] == pytest.approx(.91)
        assert w['cache_fehlt'] == 0
        assert w['tokens'] == MIO and w['beobachtungen'] == 1
        fragen = [p for p in nachfragen(welt)
                  if p['fromStartTime'].startswith(datum.isoformat())]
        assert len(fragen) == 1
        assert fragen[0]['fields'] == 'core,metadata' and fragen[0]['limit'] == 250
        assert json.loads(fragen[0]['filter']) == [
            {'type': 'string', 'column': 'name', 'operator': '=',
             'value': 'cli_adapter.verbrauch'},
            {'type': 'stringObject', 'column': 'metadata',
             'key': 'attributes.langsmith.metadata.ks_verbrauch_cli',
             'operator': '=', 'value': 'pi'}]
    gespeichert = az.lies(ABLAGE)['tage'][alt.isoformat()]
    assert gespeichert['rechnung'] == 3
    assert gespeichert['modelle'][MODELL] == aus['tage'][alt][MODELL]
    welt.aufrufe.clear()
    assert welt.lauf()['tage'][alt][MODELL] == gespeichert['modelle'][MODELL]
    assert not any(p['fromStartTime'].startswith(alt.isoformat()) for p in welt.aufrufe)


def test_w16_cache_aus_metadaten(welt):
    # Nachbar: e4c_token_alias; hier Nachlese, IDs und mehrere Metadaten-Seiten.
    tag = JETZT.date() - TAG
    details = "{'cache_read': 600000, 'cache_creation': 100000}"
    pi = adapter('pi', input=MIO, details=details)
    oc = adapter('oc', 'opencode', input=MIO,
                 details="{'cache_read': 400000, 'cache_creation': 200000}")
    oc2 = adapter('oc2', 'opencode', input=MIO,
                  details="{'cache_read': 200000, 'cache_creation': 300000}")
    welt.setze(tag, [pi, oc], folge='weiter')
    welt.setze(tag, [oc2], cursor='weiter')
    # Andere Reihenfolge/Seitengrenze beim Nachlesen: nur id ordnet richtig zu.
    welt.daten[(tag, 'opencode', None)] = {'data': [oc2], 'meta': {'cursor': 'metadata-weiter'}}
    welt.daten[(tag, 'opencode', 'metadata-weiter')] = {
        'data': [adapter('nicht-in-hauptabfrage', 'opencode', details=details), oc], 'meta': {}}
    aus = welt.lauf()
    w = aus['tage'][tag][MODELL]
    assert w['tokens'] == 3 * MIO and w['beobachtungen'] == 3
    assert w['usd'] == pytest.approx(.91 + 1.34 + 1.77)
    assert w['cache_fehlt'] == 0
    assert nachfragen(welt) and all(p['fields'] == 'core,metadata' and p['limit'] == 250
                                  for p in nachfragen(welt))
    assert {p.get('cursor') for p in nachfragen(welt)} == {None, 'weiter', 'metadata-weiter'}
    welt.leer()
    welt.setze(tag, [adapter('pi', input=300_000, input_cached_tokens=600_000,
                            input_cache_creation=100_000)])
    welt.daten.pop((tag, 'weiter'))
    assert welt.lauf()['tage'][tag][MODELL]['usd'] == pytest.approx(.91)
    assert not nachfragen(welt)
    # Nur pi mit fehlendem Cache: keine opencode-Nachfrage.
    welt.leer()
    welt.setze(tag, [pi])
    assert welt.lauf()['tage'][tag][MODELL]['cache_fehlt'] == 0
    assert len(nachfragen(welt)) == 1
    assert json.loads(nachfragen(welt)[0]['filter'])[-1]['value'] == 'pi'


@pytest.mark.parametrize('details', [None, 'kaputt', '{}',
    "{'cache_read': True, 'cache_creation': 0}",
    "{'cache_read': -1, 'cache_creation': 0}",
    "{'cache_read': 1.5, 'cache_creation': 0}",
    "{'cache_read': 1000001, 'cache_creation': 0}"])
def test_w16_cache_angabe_fehlt(welt, details):
    # Nachbar: e4e_token_angabe_fehlt; hier bekannte Menge ohne Cache-Aufteilung.
    tag = JETZT.date() - TAG
    welt.setze(tag, [adapter('fehlt', input=MIO, details=details)])
    w = welt.lauf()['tage'][tag][MODELL]
    assert w['usd'] == 2 and w['tokens'] == MIO and w['cache_fehlt'] == 1
    assert len(nachfragen(welt)) == 1
    assert json.loads(nachfragen(welt)[0]['filter'])[-1]['value'] == 'pi'


@pytest.mark.parametrize('agy_preis', [False, True])
def test_w16_cache_kein_fehlalarm(welt, agy_preis):
    # Nachbar: nichtclaude_ohne_preis_und_zuordnung; hier Nachfrage-Vermeidung.
    tag = JETZT.date() - TAG
    agy = 'agy/test'
    if agy_preis:
        welt.katalog[agy] = preis()
    welt.setze(tag, [dict(adapter('agy'), model=agy),
                    adapter('null', input_cached_tokens=0),
                    dict(adapter('ohne-menge'), usageDetails={})])
    aus = welt.lauf()
    assert all(w['cache_fehlt'] == 0 for w in aus['tage'][tag].values())
    assert not nachfragen(welt)
    assert aus['tage'][tag][MODELL]['ohne_menge'] == 1


@pytest.mark.parametrize('fehler', ['budget', 'http', 'nachfrage', 'cursor',
                                   'heute-alt', 'heute-budget', 'nur-heute', 'zwischen-ablage'])
def test_w16_alte_tage_hinweis(welt, monkeypatch, fehler):
    # Nachbar: e5f_fertiger_tag_ueberlebt_fehler; hier fehlende Rechnungsmarke.
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [zeile()])
    welt.lauf()
    def alt(z):
        z['tage'][tag.isoformat()].pop('rechnung', None)
        return z
    az.aendere(ABLAGE, alt)
    vorher = deepcopy(az.lies(ABLAGE)['tage'][tag.isoformat()])
    original = sb._anfrage
    clock = [0]
    welt.setze(tag, [adapter('pi', details="{'cache_read': 500000, 'cache_creation': 0}")])
    def anfrage(methode, pfad, params):
        trifft = params['fromStartTime'].startswith(tag.isoformat())
        if fehler in ('heute-alt', 'heute-budget', 'nur-heute'):
            if params['fromStartTime'].startswith(JETZT.date().isoformat()):
                raise sb.SpurenBackendFehler('Fixture heute')
            if trifft and fehler == 'heute-alt':
                raise sb.SpurenBackendFehler('Fixture alter Tag')
            if trifft and fehler == 'heute-budget':
                clock[0] = 100
        if trifft and fehler == 'budget':
            clock[0] = 100
        if trifft and (fehler == 'http' or (fehler == 'nachfrage' and params['fields'] == 'core,metadata')):
            raise sb.SpurenBackendFehler('Fixture')
        if trifft and fehler == 'cursor' and params['fields'] == 'core,metadata':
            return {'data': [{'id': 'pi', 'metadata': {}}], 'meta': {'cursor': 'wiederholt'}}
        return original(methode, pfad, params)
    if fehler == 'zwischen-ablage':
        def nicht_schreibbar(zustand):
            raise OSError('Fixture Ablage')
        monkeypatch.setattr(welt.modul, '_speichern', nicht_schreibbar)
        welt.daten[(tag, None)] = sb.SpurenBackendFehler('Fixture Zwischentag')
    monkeypatch.setattr(sb, '_anfrage', anfrage)
    aus = welt.lauf(ende=100, uhr=lambda: clock[0], **(
        {'bis': JETZT.date() - 4 * TAG} if fehler == 'zwischen-ablage' else {}))
    if fehler == 'zwischen-ablage':
        assert aus['hinweis'] == 'Ablage nicht schreibbar'
        return
    if fehler == 'nur-heute':
        assert aus['tage'][tag][MODELL]['usd'] == pytest.approx(1.05)
        assert aus['hinweis'] == 'heute nicht abrufbar'
    else:
        assert aus['tage'][tag][MODELL]['usd'] == 2
        assert aus['hinweis'] == ('heute nicht abrufbar · ältere Tage nicht abrufbar'
                                 if fehler.startswith('heute-') else 'ältere Tage nicht abrufbar')
        assert az.lies(ABLAGE)['tage'][tag.isoformat()] == vorher
    monkeypatch.setattr(sb, '_anfrage', original)
    aus = welt.lauf()
    assert aus['hinweis'] == '' and aus['tage'][tag][MODELL]['usd'] == pytest.approx(1.05)
    assert az.lies(ABLAGE)['tage'][tag.isoformat()]['rechnung'] == 3


@pytest.mark.parametrize('marke', [None, 1, 2])
def test_w16_neurechnen_einmal(welt, monkeypatch, marke):
    # Nachbar: e5d_juengste_tage_zuerst; hier persistierte Migration nach Abbruch.
    welt.lauf()
    def alt(z):
        for d in z['tage'].values():
            if marke is None:
                d.pop('rechnung', None)
            else:
                d['rechnung'] = marke
        return z
    az.aendere(ABLAGE, alt)
    original = sb._anfrage
    clock = [0]
    def anfrage(methode, pfad, params):
        if params['fromStartTime'].startswith((JETZT.date() - 3 * TAG).isoformat()):
            clock[0] = 100
        return original(methode, pfad, params)
    monkeypatch.setattr(sb, '_anfrage', anfrage)
    assert welt.lauf(ende=100, uhr=lambda: clock[0])['hinweis'] == 'ältere Tage nicht abrufbar'
    stand = az.lies(ABLAGE)
    assert sum(d.get('rechnung') == 3 for d in stand['tage'].values()) == 3
    monkeypatch.setattr(sb, '_anfrage', original)
    welt.aufrufe.clear()
    assert welt.lauf()['hinweis'] == ''
    gelesen = {datetime.fromisoformat(p['fromStartTime']).date() for p in welt.aufrufe}
    assert JETZT.date() - 2 * TAG not in gelesen
    assert JETZT.date() - 3 * TAG in gelesen
    welt.aufrufe.clear()
    welt.lauf()
    assert {datetime.fromisoformat(p['fromStartTime']).date() for p in welt.aufrufe} == {
        JETZT.date(), JETZT.date() - TAG}


def test_w16_ablage_neue_felder(welt):
    # Nachbar: e5a_kaputte_ablage_neu_aufbauen; hier additive Typpruefung.
    welt.lauf()
    nc = welt.modul
    alt = deepcopy(az.lies(ABLAGE))
    tag = (JETZT.date() - 3 * TAG).isoformat()
    alt['tage'][tag].pop('rechnung', None)
    for w in alt['tage'][tag]['modelle'].values():
        w.pop('cache_fehlt', None)
        w.pop('aufschlag_offen_usd', None)
        w.pop('aufschlag_unbekannt', None)
    assert nc._ablage_pruefen({'schema': az.SCHEMA, 'eintraege': alt}) == alt
    for feld, werte in [('rechnung', [True, -1, '2', None]),
                        ('cache_fehlt', [True, -1, 1.2, '1']),
                        ('aufschlag_unbekannt', [True, -1, 1.2, '1']),
                        ('aufschlag_offen_usd', [True, -1, float('nan'), '1'])]:
        for wert in werte:
            kaputt = deepcopy(alt)
            ziel = (kaputt['tage'][tag] if feld == 'rechnung' else
                    kaputt['tage'][tag]['modelle'].setdefault(MODELL, dict(
                        usd=2, tokens=MIO, beobachtungen=1, ohne_preis=0, anbieter='ChatGPT/Codex')))
            ziel[feld] = wert
            with pytest.raises(nc.FormatFehler):
                nc._ablage_pruefen({'schema': az.SCHEMA, 'eintraege': kaputt})


def test_nichtclaude_preise_einmal_am_tag(welt):
    tag = JETZT.date() - TAG
    welt.setze(tag, [zeile()])
    welt.katalog["nicht-benutzt/x"] = preis()
    welt.lauf()
    welt.lauf()
    assert len(welt.preise_aufrufe) == 1
    assert "nicht-benutzt/x" not in az.lies(ABLAGE)["preise"]
    welt.katalog.clear()  # ausgefallene Quellen: preise_abrufen liefert keinen Eintrag.
    aus = welt.lauf(jetzt=JETZT + TAG)
    assert len(welt.preise_aufrufe) == 2
    assert aus["tage"][tag][MODELL]["usd"] == 2
    assert aus["preis_stand"][MODELL]["abruf_datum"] == JETZT.date().isoformat()
    welt.lauf(jetzt=JETZT + TAG)
    assert len(welt.preise_aufrufe) == 2


# Naechster: test_langfuse_quelle_ohne_zugang_kein_zugriff;
# nur neu: echte Thread-Frist und Budget mit erhaltenem fertigen Tag.
def test_nichtclaude_ausfall_und_zeitgrenze(welt, monkeypatch):
    # W13 E5d: erste volle Tage jetzt juengste; Ausfall betrifft den Folgetag
    # rueckwaerts. Erfolgreiches Heute darf ein alter Backfill-Ausfall nicht loeschen.
    start = JETZT.date() - TAG
    welt.setze(start, [zeile()])
    welt.daten[(start - TAG, None)] = sb.SpurenBackendFehler("PRIVATE https://intern")
    aus = welt.lauf()
    # W13 E5a: fertige Tage bleiben bei Netzfehler auch in der Ausgabe erhalten.
    assert aus['lesbar'] and aus['hinweis'] == 'ältere Tage nicht abrufbar'
    assert aus['heute']['tag'] == JETZT.date()
    assert aus['tage'][start][MODELL]['usd'] == 2
    assert az.lies(ABLAGE)["tage"][start.isoformat()]["modelle"][MODELL]["usd"] == 2
    welt.daten.clear()
    welt.aufrufe.clear()
    welt.lauf()
    # W13 E5d: gestern ist ohne 24-h-Nachlese noch nicht fertig (Vortag bleibt faellig).
    assert any(p["fromStartTime"].startswith(start.isoformat()) for p in welt.aufrufe)
    # Uhr-Naht statt Schlafen: Budget vor Start und Ueberschreitung im Aufruf.
    welt.leer()
    assert not welt.lauf(ende=5, uhr=lambda: 5)["lesbar"]
    assert not welt.aufrufe
    uhr = [0]

    def budget_ab_tag_zwei(methode, pfad, params):
        if params["fromStartTime"].startswith(JETZT.date().isoformat()):
            return {"data": [], "meta": {}}
        if params["fromStartTime"].startswith(start.isoformat()):
            return {"data": [zeile()], "meta": {}}
        uhr[0] = 6
        return {"data": [], "meta": {}}

    monkeypatch.setattr("spuren_backend._anfrage", budget_ab_tag_zwei)
    # W13 E5a: auch nach Budgetende bleibt der fertige erste Tag lesbar.
    aus = welt.lauf(ende=5, uhr=lambda: uhr[0])
    # W13 E5d: neueste Tage zuerst, voll gelesene Heute-Zeile bleibt erhalten.
    assert aus['lesbar'] and aus['tage'][start][MODELL]['usd'] == 2
    assert aus['heute']['tag'] == JETZT.date()
    assert set(az.lies(ABLAGE)["tage"]) == {JETZT.date().isoformat(), start.isoformat()}
    assert az.lies(ABLAGE)["tage"][start.isoformat()]["modelle"][MODELL]["usd"] == 2
    welt.leer()
    uhr[0] = 0

    def spaet(*args):
        # W13 E5e: jeder Abruf ist zu spaet, nicht nur der erste; ein einzelner
        # langsamer Tag sperrt die spaeter erfolgreich gelesenen Tage nicht mehr.
        uhr[0] += 11
        return {"data": [], "meta": {}}

    monkeypatch.setattr("spuren_backend._anfrage", spaet)
    assert not welt.lauf(uhr=lambda: uhr[0])["lesbar"]
    assert not az.lies(ABLAGE).get("tage")
    # V3: kleinere Testfrist statt zehn Sekunden warten, Schutz bleibt echt.
    monkeypatch.setattr("cockpit_nichtclaude_verbrauch.LF_FRIST_S", .01)
    frei, beendet = threading.Event(), threading.Event()

    def haengt(*args):
        try:
            frei.wait()
            return {"data": [], "meta": {}}
        finally:
            beendet.set()

    monkeypatch.setattr("spuren_backend._anfrage", haengt)
    try:
        assert not welt.lauf()["lesbar"]
    finally:
        frei.set()
        assert beendet.wait(2)  # Test-Teardown, keine Produktfrist.
    assert not az.lies(ABLAGE).get("tage")
