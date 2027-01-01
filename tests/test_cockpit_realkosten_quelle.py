"""W13 E4c: Fenster, vier isolierte Teile und echte Leser an Netzgrenzen.

Betroffen: elf Brief-Dateien. Abhaengigkeiten: Rechenkern, MODELLE,
PREIS_SCHLUESSEL, ablage_zustand; Kacheln/langfuse unveraendert.
notwendigkeit: muss. Fixtures schreiben ausschliesslich tmp_path.
V5: Auftrag erlaubt nur die benannten Verifikationslaeufe, keine Lastprobe.
RED-Fehler: altes Scanfenster; Nulltoken/Cache-Pille; heutiger Preis sperrt
Fenster; eine Beobachtung sperrt alles; Preise bleiben aus; Alias verschwindet;
fehlender Anschluss liefert keine Wochen-/Modell-/Indiz-/Heute-/Ausfalldaten.
"""
from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
import importlib
import json
from types import SimpleNamespace

import pytest

import cockpit_quellen as cq
import cockpit_realkosten as rk
from test_cockpit_claude_verbrauch import lesen as orca, quelle, zeile, JETZT, TAG, OPUS
from test_cockpit_nichtclaude_verbrauch import welt as welt, preis, zeile as beobachtung, MODELL, MIO

def test_w16_preisteil_gleich_vollem_lauf(daten, monkeypatch):
    # Nachbar: test_realkosten_quelle_angeschlossen; neu: dieselbe Projektion
    # fuer Sofort-Schritt und Voll-Lauf, ohne zweiten Orca-Aufruf.
    import cockpit_realkosten_quelle as q
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: 5)
    aus = daten[0]()
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: pytest.fail('Orca im Preisteil'))
    p = q.preisteil(jetzt=JETZT, konten=5)
    assert p == aus['preisliste']
    assert q.preiskachel(p, 5) == aus['kacheln']['rk_zahlt']


@pytest.mark.parametrize('konten', [None, 0, 5])
def test_w16_konten_orca_im_ergebnis(daten, monkeypatch, konten):
    # Nachbar: Kontenvergleich-Kachel; neu: maschinenlesbarer nullable Wert.
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: konten)
    aus = daten[0]()
    assert 'konten_orca' in aus and aus['konten_orca'] == konten
    if konten is None:
        assert aus['konten_orca'] is None


@pytest.fixture(autouse=True)
def _w16_keine_echten_konten(monkeypatch):
    # Auch Quelltests ohne daten-Fixture duerfen die echte CLI nicht erreichen.
    monkeypatch.setattr('cockpit_orca_limits._kommando', lambda **kw: json.dumps({
        'result': {'rateLimits': {}, 'claude': {'accounts': [{'id': 'fixture-konto'}]}}}))


__all__ = ['orca', 'welt']  # pytest-Fixture-Exports; keine unbenutzten Helfer-Importe.
# Die echten Leser, bevor eine Fixture sie ersetzt.
_LADER, _GESPERRT = rk.lade_preisliste, rk.lade_preisliste_gesperrt


# W13 E5a2: betroffene Dateien: dieser Test, test_cockpit_nichtclaude_verbrauch,
# cockpit_realkosten_quelle, cockpit_realkosten, cockpit_nichtclaude_verbrauch.
# Abhaengigkeiten: nv.lesen -> Quelle -> rk.summe_kacheln/verhaeltnis;
# Observations-Filter -> Modellname -> Preis/Zuordnung; SCHEMATA unveraendert.
# Weitere Aenderungsstellen/Kacheln: leer.


# W13 E5i notwendigkeit: muss. Aenderungen: dieser Test, Nicht-Claude-Test,
# Seitentest, cockpit_realkosten_quelle.py, cockpit_realkosten.py,
# cockpit_nichtclaude_verbrauch.py und glance.yml. Abhaengigkeiten:
# Tagesablage -> Leser -> summe_kacheln/verhaeltnis -> Kacheln -> Template.
# SCHEMATA bleibt gleich; weitere Aenderungen: leer.
@pytest.mark.parametrize('usage', [{}, {'input': 0, 'total': 100}])
@pytest.mark.parametrize('preis_fehlt', [False, True])
def test_e5i_ohne_menge_nie_ohne_preis(daten, welt, monkeypatch, usage, preis_fehlt):
    # RED: bekannter Preis mit fehlender Menge wird als Preisfehler angezeigt.
    # Nachbar: test_e5h_aufruf_ohne_menge_getrennt prueft keine Null-Gegenwerte.
    lauf, _, u, _ = daten
    if preis_fehlt:
        welt.katalog.clear()
    tag = JETZT.date() - TAG
    welt.setze(tag, [{'model': MODELL, 'usageDetails': usage}])
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen',
                        importlib.import_module('scripts.cockpit_nichtclaude_verbrauch').lesen)
    teil = welt.lauf()
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen', lambda **kw: deepcopy(u))
    u['tage'] = {t: {} for t in u['tage']}
    u['tage'][tag] = teil['tage'][tag]
    u['heute']['modelle'] = deepcopy(teil['tage'][tag])
    aus = lauf()
    for ident in ('ke_woche', 'ke_modelle', 'lf0', 'rk_bringt'):
        text = str(aus['kacheln'][ident])
        assert 'ohne Mengenangabe' in text
        assert ('ohne Preis' in text) == preis_fehlt
    assert 'ohne Mengenangabe' in aus['woche']['uebrige_grund']
    assert 'ohne Mengenangabe' in aus['woche']['reihe'][-1]['uebrige_grund']
    gruende = ' '.join(aus['verhaeltnisse']['ChatGPT/Codex']['gruende'])
    assert ('ohne Preis' in gruende) == preis_fehlt


def test_e5i_kein_abo_bleibt_kein_abo(daten, monkeypatch):
    # RED: Mengenwarnung ueberschreibt den sachlichen Abo-Status.
    # Nachbar: test_e5h_aufruf_ohne_menge_getrennt hat ein aktives Abo.
    lauf, _, u, _ = daten
    liste = rk.lade_preisliste()
    for abo in liste['abos']:
        if abo['anbieter'] == 'ChatGPT/Codex':
            abo['bis'] = '2020-01-01'
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    for tag in u['tage']:
        u['tage'][tag] = {MODELL: dict(usd=None, tokens=0, ohne_preis=0,
            ohne_menge=1, beobachtungen=1, anbieter='ChatGPT/Codex')}
    v = lauf()['verhaeltnisse']['ChatGPT/Codex']
    assert v['status'] == 'kein_aktives_abo'
    assert v['text'] == 'kein aktives Abo'
    assert any('ohne Mengenangabe' in g for g in v['gruende'])


def test_e5i_unbekanntes_modell_je_anbieter(daten):
    # RED: gleicher unbekannter Modellname ueberschreibt den Claude-Betrag.
    # Nachbar: test_beispiel04_realkosten_woche_und_modelle hat disjunkte Namen.
    lauf, c, u, _ = daten
    name = 'unbekanntes Modell'
    for tag in c['tage']:
        c['tage'][tag] = {name: dict(usd=10, tokens=100)}
        u['tage'][tag] = {name: dict(usd=None, tokens=100, ohne_preis=1,
                                    anbieter='ohne Zuordnung')}
    aus = lauf()
    modelle = list(aus['modelle'].values())
    assert len(modelle) == 2
    assert next(w for w in modelle if w['anbieter'] == 'Claude')['usd'] == 70
    assert next(w for w in modelle if w['anbieter'] != 'Claude')['usd'] is None
    fenster = aus['kacheln']['ke_modelle']['fenster_modelle']
    assert len(fenster) == 2
    assert any('Claude' in z['name'] and '70,00 $' in z['wert'] for z in fenster)


# W13 E5j notwendigkeit: muss. Stellen: Quelle, Nicht-Claude-Leser,
# Erzeuger-Schema, deren beide Tests, Seitentest, W14-/Werkstatt-Test und CSS.
# Abhaengigkeiten: Tagesmodelle -> Teilgruende/Modellgruende -> Schema -> Kacheln;
# W13-CSS vor E22 (Selektoren disjunkt); weitere Stellen: leer.
@pytest.mark.parametrize('teil', ['claude', 'uebrige'])
def test_e5j_teilsumme_bleibt_bei_modell_ohne_preis(daten, teil):
    # W13 E5j: Fehler: ein unbepreistes Modell ersetzt bekannte Teilbetraege.
    # Nachbar: test_e5i_ohne_menge_nie_ohne_preis hat keine bekannte Teilsumme.
    lauf, c, u, _ = daten
    quelle = c if teil == 'claude' else u
    bekannt, unbekannt, mengenlos = 'fixture-bekannt', 'fixture-ohne-preis', 'fixture-ohne-menge'
    werte = {
        bekannt: dict(usd=10, tokens=100, anbieter='Claude' if teil == 'claude' else 'ChatGPT/Codex'),
        unbekannt: dict(usd=None, tokens=100, ohne_preis=1, anbieter='Claude' if teil == 'claude' else 'ChatGPT/Codex'),
        mengenlos: dict(usd=None, tokens=0, ohne_menge=1, anbieter='Claude' if teil == 'claude' else 'ChatGPT/Codex'),
    }
    for tag in quelle['tage']:
        quelle['tage'][tag] = deepcopy(werte)
    quelle['heute']['modelle'] = deepcopy(werte)
    aus = lauf()
    assert aus['woche'][teil + '_grund'] == ''
    assert aus['woche']['heute'][teil + '_grund'] == ''
    assert all(t[teil + '_grund'] == '' for t in aus['woche']['reihe'])
    assert aus['woche'][teil + '_usd'] == 70
    for ident in ('ke_woche', 'ke_modelle', 'lf0'):
        text = str(aus['kacheln'][ident])
        assert 'ohne Preis' in text and unbekannt in text
        assert 'ohne Mengenangabe' in text
    fenster = aus['kacheln']['ke_modelle']['fenster_modelle']
    assert next(z['wert'] for z in fenster if z['name'].startswith(mengenlos)) == 'ohne Mengenangabe'
    assert next(z['wert'] for z in fenster if z['name'].startswith(unbekannt)) == 'ohne Preis'
    assert 'noch nicht belastbar: ohne Preis' not in str(aus['kacheln']['ke_modelle'])


@pytest.mark.parametrize('bekannte', [99, 98])
def test_e5h_aufruf_ohne_menge_getrennt(daten, welt, monkeypatch, bekannte):
    # RED: fehlende Menge wird als fehlender Preis gezaehlt und immer gesperrt.
    # Naechster: test_e4e_token_angabe_fehlt_behaelt_modell (keine 1%-Grenze).
    lauf, _, u, _ = daten
    tag = JETZT.date() - TAG
    welt.setze(tag, [beobachtung()] * bekannte + [{'model': MODELL}])
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen',
                        importlib.import_module('scripts.cockpit_nichtclaude_verbrauch').lesen)
    teil = welt.lauf()
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen', lambda **kw: deepcopy(u))
    w = teil['tage'][tag][MODELL]
    assert w['ohne_preis'] == 0
    assert w['ohne_menge'] == 1
    assert MODELL not in teil['modelle_ohne_preis']
    u['tage'] = {t: {} for t in u['tage']}
    u['tage'][tag] = teil['tage'][tag]
    aus = lauf()
    v = aus['verhaeltnisse']['ChatGPT/Codex']
    assert (v['wert'] is None) == (bekannte == 98)
    hinweise = ' '.join(v['gruende'] + v['pillen'])
    assert '1 Aufruf ohne Mengenangabe' in hinweise
    assert 'ohne Preis' not in hinweise
    assert '1 Aufruf ohne Mengenangabe' in str(aus['kacheln']['rk_bringt'])


def test_e5b_a_indiz_vor_nachlese(daten, monkeypatch):
    # Fehler: die Nachlese verbraucht das gemeinsame Budget vor der Indiz-Abfrage.
    # Naechster: test_e4d_indiz_deckt_ganzes_fenster (nicht die Aufrufreihenfolge).
    lauf, _, u, _ = daten
    import cockpit_realkosten_quelle as rq
    reihenfolge = []
    alt = rq._indiz
    def indiz(*args):
        reihenfolge.append('indiz')
        return alt(*args)
    def nachlese(**kwargs):
        reihenfolge.append('nachlese')
        return deepcopy(u)
    monkeypatch.setattr(rq, '_indiz', indiz)
    monkeypatch.setattr(rq.nv, 'lesen', nachlese)
    lauf()
    assert reihenfolge == ['indiz', 'nachlese']


def test_e5a2_heute_nicht_abrufbar_haelt_quelle(daten, welt, monkeypatch):
    # RED: echte Teilrueckgabe mit heute={} wirft KeyError im Konsumenten.
    # Naechster: test_e5a_netzfehler_heute_behaelt_tage (nur nv, kein Konsument).
    lauf, _, u, _ = daten
    # daten ersetzt den Leser; fuer diese Integration den echten Ablauf fahren.
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen',
                        importlib.import_module('scripts.cockpit_nichtclaude_verbrauch').lesen)
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [beobachtung()])
    assert welt.lauf()['lesbar']
    import spuren_backend as sb
    welt.daten[(JETZT.date(), None)] = sb.SpurenBackendFehler('PRIVATE')
    teil = welt.lauf()
    assert teil['lesbar'] and teil['heute'] == {}
    assert teil['tage'][tag][MODELL]['usd'] == 2
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen', lambda **kw: deepcopy(teil))
    aus = lauf()
    assert aus['preisliste']['lesbar'] and aus['claude']['lesbar']
    assert aus['verhaeltnisse']['Claude']['wert'] is not None
    assert aus['modelle'][MODELL]['usd'] == 2
    assert aus['woche']['heute']['erfasst_usd'] is None
    assert aus['woche']['heute']['pille'] == 'übrige Anbieter: heute nicht abrufbar'
    assert aus['woche']['heute']['summe_text'] == 'übrige Anbieter: heute nicht abrufbar'
    assert aus['woche']['heute']['claude_usd'] == 40
    assert u['heute']  # Die Ausgangsfixture wurde nicht zu einer Teilantwort umgebaut.


def test_e5a2_fehlender_tag_uebrige_sperrt_summe(daten):
    # RED: fehlender ganzer Tag zaehlt in der Mischsumme wie Null.
    # Naechster: test_e4d_teilsumme_mit_ohne_preis (Tagesluecke nur im Verhaeltnis).
    lauf, _, u, rows = daten
    vorher = lauf()
    tag = JETZT.date() - TAG
    del u['tage'][tag]
    # Derselbe Tag ist auch auffaellig: Pille darf ihn nicht doppelt nennen.
    rows[:] = [dict(r, sum_totalTokens=0) if r['time_dimension'].startswith(tag.isoformat())
               else r for r in rows]
    aus = lauf()
    tage_text = rk._tagesbereiche([tag])
    assert aus['woche']['erfasst_usd'] is None
    assert aus['woche']['summe_text'] == ('noch nicht belastbar, Tage der übrigen Anbieter fehlen ('
                                           + tage_text + ')')
    assert aus['woche']['pille'] == 'übrige Anbieter unvollständig (' + tage_text + ')'
    for feld in ('claude_usd', 'claude_anteile', 'claude_vorwoche_usd',
                 'claude_vorwoche_veraenderung'):
        assert aus['woche'][feld] == vorher['woche'][feld]
    for a in rk.BEKANNTE_ANBIETER:
        if a != 'Claude':
            v = aus['verhaeltnisse'][a]
            assert v['wert'] is None and 'noch nicht belastbar' in v['text']
    # Ein vorhandener, beobachtungsfreier Tag ist echte Null, keine Luecke.
    u['tage'][tag] = {}
    assert lauf()['woche']['erfasst_usd'] is not None
    assert lauf()['woche']['reihe'][-1]['uebrige_usd'] == 0
    # Unterschiedliche auffaellige und fehlende Tage werden gemeinsam genannt.
    weiterer = tag - TAG
    del u['tage'][weiterer]
    assert lauf()['woche']['pille'] == ('übrige Anbieter unvollständig ('
                                       + rk._tagesbereiche([tag, weiterer]) + ')')


# E4e RED: gemeinsames Fenster verliert nachts einen UTC-Tag; Vortag wird heute.
# Naechster: test_beispiel08_realkosten_heute_bisher (nur gleicher Kalender-Tag).
@pytest.mark.parametrize('zeit', ['2026-12-23T00:30:00+01:00',
                                 '2026-07-23T01:30:00+02:00',
                                 '2026-12-23T12:00:00+01:00'])
def test_e4e_kurz_nach_mitternacht(daten, monkeypatch, zeit):
    import cockpit_realkosten_quelle as rq
    _, c, u, rows = daten
    jetzt = datetime.fromisoformat(zeit)
    heute = jetzt.date()
    utc_heute = jetzt.astimezone(timezone.utc).date()
    bis = min(heute - TAG, utc_heute - TAG)
    c.update(stand=jetzt.isoformat(), letzter_voller_tag=heute - TAG,
             tage={heute - n * TAG: {OPUS: {'usd': 100., 'tokens': 100}}
                   for n in range(1, 33)})
    c['heute'].update(tag=heute)
    u['tage'] = {bis - n * TAG: {MODELL: {'usd': 10., 'tokens': 100,
                  'anbieter': 'ChatGPT/Codex', 'ohne_preis': 0}} for n in range(30)}
    u['heute'].update(tag=utc_heute)
    rows[:] = [{'time_dimension': t.isoformat() + 'T00:00:00Z',
                'providedModelName': OPUS, 'sum_totalTokens': 100} for t in c['tage']]
    fenster = []
    def nichtclaude(**kw):
        fenster.append(kw['bis'])
        return deepcopy(u)
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen', nichtclaude)
    aus = rq.lesen(jetzt=jetzt)
    assert fenster == [bis]
    assert aus['woche']['bis'] == bis.isoformat()
    assert aus['woche']['claude_usd'] == 700
    assert aus['woche']['erfasst_usd'] == 770
    assert aus['woche']['claude_vorwoche_usd'] == 700
    assert aus['woche']['reihe'][-1]['tag'] == bis.isoformat()
    assert aus['woche']['reihe'][-1]['uebrige_usd'] == 10
    assert aus['modelle'][MODELL]['usd'] == 70
    for v in aus['verhaeltnisse'].values():
        assert v['bis'] == bis.isoformat()
        assert v['von'] == (bis - 29 * TAG).isoformat()
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is not None
    assert aus['indiz']['auffaellige_tage'] == []
    if utc_heute != heute:
        assert aus['woche']['heute']['erfasst_usd'] is None
        assert 'heute noch nicht begonnen (UTC)' in str(aus['woche']['heute'])
    else:
        assert aus['woche']['heute']['erfasst_usd'] == 42
    assert aus['woche']['heute']['text'] == 'heute bisher'


# E4e RED: 0-Token-Zeilen verdecken nur unbepreisten Verbrauch als Null.
# Naechster: test_e4d_teilsumme_mit_ohne_preis (positiver bekannter Preis).
def test_e4e_null_token_verdeckt_keinen_preis(daten):
    lauf, c, u, rows = daten
    for tage, name, anbieter in ((c['tage'], 'claude-neu', 'Claude'),
                                 (u['tage'], 'agy/neu', 'Agy')):
        for t in tage:
            tage[t] = {name: {'usd': 0., 'tokens': 0, 'ohne_preis': 0, 'anbieter': anbieter}}
        tage[JETZT.date() - TAG][name] = {'usd': None, 'tokens': 100,
                                         'ohne_preis': 1, 'anbieter': anbieter}
        tage[JETZT.date() - TAG]['claude-null' if anbieter == 'Claude' else 'agy/null'] = {
            'usd': 0., 'tokens': 0, 'ohne_preis': 0, 'anbieter': anbieter}
    # W16 Fund 2: Nulltage muessen auch im Indiz null sein. Dieser Test
    # prueft fehlende Modellpreise, nicht widersprochene Orca-Nulltage.
    for row in rows:
        row['sum_totalTokens'] = (100 if row['time_dimension'].startswith(
            (JETZT.date() - TAG).isoformat()) else 0)
    for h, anbieter, name in ((c['heute'], 'Claude', 'claude-neu'),
                              (u['heute'], 'Agy', 'agy/neu')):
        h['modelle'] = {name: {'usd': None, 'tokens': 100, 'ohne_preis': 1, 'anbieter': anbieter},
                        name + '-null': {'usd': 0., 'tokens': 0, 'ohne_preis': 0, 'anbieter': anbieter}}
    aus = lauf()
    assert aus['woche']['reihe'][-1]['claude_usd'] is None
    assert aus['woche']['reihe'][-1]['uebrige_usd'] is None
    assert aus['woche']['claude_usd'] is None
    assert aus['woche']['erfasst_usd'] is None
    assert aus['woche']['summe_text'] == 'ohne Preis'
    assert aus['claude']['heute_usd'] is None
    assert aus['woche']['heute']['claude_usd'] is None
    assert aus['woche']['heute']['erfasst_usd'] is None
    assert aus['modelle']['claude-neu']['usd'] is None
    assert aus['modelle']['agy/neu']['usd'] is None
    # Ohne jeden Verbrauch ist Null weiterhin richtig.
    for h in (c['heute'], u['heute']):
        h['modelle'].clear()
    assert lauf()['woche']['heute']['erfasst_usd'] == 0.


# E4e RED: unbepreiste Vorwoche liefert einen falschen Prozentwert.
# Naechster: test_beispiel04_realkosten_woche_und_modelle (komplette Vorwoche).
def test_e4e_vorwoche_ohne_preis(daten):
    lauf, c, _, _ = daten
    tag = JETZT.date() - 10 * TAG
    c['tage'][tag]['claude-neu'] = {'usd': None, 'tokens': 100}
    aus = lauf()
    assert aus['woche']['claude_vorwoche_usd'] is None
    assert aus['woche']['claude_vorwoche_veraenderung'] is None
    del c['tage'][tag]
    aus = lauf()
    assert aus['woche']['claude_vorwoche_usd'] is None
    assert aus['woche']['claude_vorwoche_veraenderung'] is None


# E4e RED: ohne Orca behauptet das Indiz einen erfolgreichen Vergleich.
# Naechster: test_realkosten_ausfall_je_teil (prueft den Indiz-Status nicht).
def test_e4e_indiz_ohne_orca(daten, monkeypatch):
    lauf, c, _, _ = daten
    c.update(lesbar=False, hinweis='Quelle nicht lesbar: Claude-Verbrauch', tage={}, heute={})
    aus = lauf()
    assert not aus['indiz']['lesbar']
    assert aus['indiz']['hinweis'] == 'Indiz nicht abrufbar: Orca fehlt'
    assert aus['woche']['pille'] == 'übrige Anbieter: Indiz nicht abrufbar'
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is None
    assert 'Indiz nicht abrufbar' in aus['verhaeltnisse']['ChatGPT/Codex']['text']
    import langfuse_modelle as lm
    for name in lm.UMGEBUNG:
        monkeypatch.delenv(name)
    assert lauf()['indiz']['hinweis'] == 'Indiz nicht abrufbar: Orca fehlt'


# E4e RED: agy/claude verdeckt fehlende Orca-Claude-Token.
# Naechster: test_beispiel06_realkosten_indiz (nur native Claude-Namen).
def test_e4e_indiz_nur_orca_claude(daten):
    lauf, _, _, rows = daten
    tag = JETZT.date() - TAG
    rows[:] = [r for r in rows if not r['time_dimension'].startswith(tag.isoformat())]
    for name in (OPUS, 'claude/' + OPUS, 'anthropic/' + OPUS):
        rows.append({'time_dimension': tag.isoformat() + 'T00:00:00Z',
                     'providedModelName': name, 'sum_totalTokens': 10})
    rows.append({'time_dimension': tag.isoformat() + 'T00:00:00Z',
                 'providedModelName': 'agy/' + OPUS, 'sum_totalTokens': 100})
    assert lauf()['indiz']['auffaellige_tage'] == [tag.isoformat()]
    rows[-1]['providedModelName'] = 'claude/' + OPUS
    assert lauf()['indiz']['auffaellige_tage'] == []


# E4d RED: alter Scan wird als heutige Null behandelt (Nachbar prueft nur heute mit Zeile).
def test_e4d_heute_nicht_gezaehlt(orca, daten):
    lauf, c, _, _ = daten
    roh = quelle()
    roh['scanState']['lastScanCompletedAt'] = (JETZT - TAG).timestamp() * 1000
    alt = orca(roh)
    c.clear()
    c.update(alt)
    aus = lauf()
    assert aus['claude']['heute_usd'] is None
    assert aus['claude']['text'] == 'heute noch nicht gezählt'
    assert aus['woche']['heute']['claude_usd'] is None
    assert aus['woche']['heute']['erfasst_usd'] is None
    assert 'Orca-Tag fehlt' in aus['woche']['heute']['summe_text']
    # Scan exakt an lokaler Mitternacht: keine Claude-Zeile ist echte Null.
    roh['scanState']['lastScanCompletedAt'] = datetime.combine(
        JETZT.date(), time.min, JETZT.tzinfo).timestamp() * 1000
    c.update(orca(roh))
    aus = lauf()
    assert aus['claude']['heute_usd'] == 0.0
    assert aus['claude']['text'] == 'heute bisher'
    assert aus['woche']['heute']['claude_usd'] == 0.0


# E4d RED: ein unbepreistes Modell vernichtet die bekannte Tagesteilsumme.
def test_e4d_teilsumme_mit_ohne_preis(daten):
    lauf, c, u, _ = daten
    tag = JETZT.date() - TAG
    for tage, name, anbieter in ((c['tage'], 'claude-neu', 'Claude'),
                                 (u['tage'], 'openai/neu', 'ChatGPT/Codex')):
        tage[tag][name] = {'usd': None, 'tokens': 100, 'ohne_preis': 1, 'anbieter': anbieter}
    aus = lauf()
    punkt = aus['woche']['reihe'][-1]
    assert punkt['claude_usd'] == pytest.approx(7954.03 / 7)
    assert punkt['uebrige_usd'] == pytest.approx(630.48 / 7)
    assert punkt['ohne_preis'] is True
    assert aus['woche']['reihe'][0]['ohne_preis'] is False
    assert 'ohne Preis: ' in aus['woche']['ohne_preis_text']
    for a in ('Claude', 'ChatGPT/Codex'):
        assert 'Tageswerte fehlen' not in aus['verhaeltnisse'][a]['text']
        assert 'ohne Preis:' in aus['verhaeltnisse'][a]['text']
    # Nur unbepreiste Token bleiben None; wirklich fehlender Tag ebenso.
    c['tage'][tag].pop(OPUS)
    u['tage'][tag].pop(MODELL)
    aus = lauf()
    assert aus['woche']['reihe'][-1]['claude_usd'] is None
    assert aus['woche']['reihe'][-1]['uebrige_usd'] is None
    for a in ('Claude', 'ChatGPT/Codex'):
        assert 'Tageswerte fehlen' not in aus['verhaeltnisse'][a]['text']
        assert 'ohne Preis:' in aus['verhaeltnisse'][a]['text']
    del u['tage'][tag]
    assert 'Tageswerte fehlen' in lauf()['verhaeltnisse']['ChatGPT/Codex']['text']


# E4d RED: ohne irgendeinen Modellpreis wird faelschlich Tagesluecke gemeldet.
def test_e4d_anbieter_ganz_ohne_preis(daten):
    lauf, _, u, rows = daten
    for modelle in u['tage'].values():
        modelle['agy/gemini-neu'] = {'usd': None, 'tokens': 100,
                                    'ohne_preis': 1, 'anbieter': 'Agy'}
    rows[0]['sum_totalTokens'] = 0  # Auch ein auffaelliges Indiz aendert den Grund nicht.
    aus = lauf()['verhaeltnisse']['Agy']
    assert aus['status'] == 'gegenwert_nicht_berechnet'
    assert aus['text'] == 'Gegenwert nicht berechnet (Preistabelle ohne Preis)'
    assert aus['gegenwert_eur'] is None


# E4d RED: festes Heute-minus-30-Fenster schneidet den ersten Indiz-Tag ab.
def test_e4d_indiz_deckt_ganzes_fenster(daten, monkeypatch):
    lauf, c, u, rows = daten
    c['letzter_voller_tag'] -= TAG
    erster = c['letzter_voller_tag'] - 29 * TAG  # 30 Tage laut W13.
    c['tage'][erster] = {OPUS: {'usd': 4., 'tokens': 100}}
    u['tage'][erster] = {MODELL: {'usd': 2., 'tokens': 100, 'ohne_preis': 0,
                                'anbieter': 'ChatGPT/Codex'}}
    rows.append({'time_dimension': erster.isoformat() + 'T00:00:00Z',
                 'providedModelName': OPUS, 'sum_totalTokens': 100})
    abfragen = []
    def metrics(sb, query, ende):
        abfragen.append(query)
        start = datetime.fromisoformat(query['fromTimestamp']).astimezone(timezone.utc)
        return {'daten': [r for r in rows if datetime.fromisoformat(
            r['time_dimension'].replace('Z', '+00:00')) >= start]}
    monkeypatch.setattr('cockpit_quellen._lf_block', metrics)
    aus = lauf()
    assert aus['indiz']['auffaellige_tage'] == []
    assert len(abfragen) == 1
    assert datetime.fromisoformat(abfragen[0]['fromTimestamp']).date() == erster
    assert abfragen[0]['config']['row_limit'] == 1000


# E4d RED: dict verbirgt Pflichtfelder und liefert dem Muster-Generator Typen.
def test_e4d_schema_ausgeschrieben(daten, monkeypatch):
    import cockpit_erzeuger as ce
    from _cockpit_probe import schema_probe, probedaten
    def ausgeschrieben(schema):
        assert schema is not dict
        if isinstance(schema, dict):
            for s in schema.values():
                ausgeschrieben(s)
        elif isinstance(schema, (tuple, list)):
            for s in schema:
                ausgeschrieben(s)
    schema = ce.SCHEMATA['realkosten']
    ausgeschrieben(schema)
    ce.pruefe(schema_probe(schema), schema)
    aus = daten[0]()
    ce.schema_pruefen('realkosten', aus)
    for teil in ('preisliste', 'claude', 'uebrige', 'indiz', 'woche'):
        for feld in schema[teil]:
            kaputt = deepcopy(aus)
            del kaputt[teil][feld]
            with pytest.raises(ValueError):
                ce.schema_pruefen('realkosten', kaputt)
    ce.schema_pruefen('realkosten', probedaten()['realkosten'])
    lauf, c, u, _ = daten
    # Jeder Ausfall behaelt die vollstaendige Form, ohne Zahlen im defekten Teil.
    monkeypatch.setattr('cockpit_quellen._lf_block', lambda *args: {})
    ce.schema_pruefen('realkosten', lauf())
    u.update(lesbar=False, hinweis='Quelle nicht lesbar: übrige Anbieter', tage={}, heute={})
    ce.schema_pruefen('realkosten', lauf())
    c.update(lesbar=False, hinweis='Quelle nicht lesbar: Claude-Verbrauch', tage={}, heute={})
    ce.schema_pruefen('realkosten', lauf())
    def kaputt():
        raise rk.QuelleNichtLesbar('Quelle nicht lesbar')
    monkeypatch.setattr('cockpit_realkosten.lade_preisliste_gesperrt', kaputt)
    ce.schema_pruefen('realkosten', lauf())


def test_e4c_fenster_endet_am_letzten_vollen_orca_tag(orca):
    roh = quelle()
    roh['scanState']['lastScanCompletedAt'] = (JETZT - 2 * TAG).timestamp() * 1000
    aus = orca(roh)
    assert aus.get('letzter_voller_tag') == JETZT.date() - 3 * TAG
    assert aus['fehlende_tage'] == [JETZT.date() - 32 * TAG, JETZT.date() - 31 * TAG]


def test_e4c_null_token_und_cache_hinweis(orca, welt):
    roh = quelle()
    roh['dailyAggregates'].append(zeile(JETZT.date() - TAG, 'claude-null', inputTokens=0))
    del roh['dailyAggregates'][0]['cacheWrite1hTokens']
    aus = orca(roh)
    assert aus['tage'][JETZT.date() - TAG]['claude-null']['usd'] == 0.0
    assert not aus['cache_dauer_angenommen']
    tag = JETZT.date() - TAG
    welt.setze(tag, [beobachtung(input=0)])
    assert welt.lauf()['tage'][tag][MODELL]['usd'] == 0.0


def test_e4c_ohne_preis_fenster_und_heute_getrennt(orca, welt):
    roh = quelle()
    roh['dailyAggregates'].append(zeile(JETZT.date(), 'claude-neu'))
    aus = orca(roh)
    assert aus['modelle_ohne_preis'] == []
    assert aus['heute']['modelle_ohne_preis'] == ['claude-neu']
    bis = JETZT.date() - 3 * TAG
    welt.setze(bis + TAG, [beobachtung('agy/zwischen')])
    aus = welt.lauf(bis=bis)
    assert max(aus['tage']) == bis
    assert min(aus['tage']) == bis - 29 * TAG
    assert aus['modelle_ohne_preis'] == []
    assert bis + TAG in aus['zusaetzliche_tage']


def test_e4c_einzelne_beobachtung_macht_quelle_nicht_unlesbar(welt):
    tag = JETZT.date() - TAG
    welt.setze(tag, [beobachtung(), {'model': 'PRIVATE name', 'usageDetails': None},
                    beobachtung('openai/x:free@v+1')])
    aus = welt.lauf()
    assert aus['lesbar']
    assert 'PRIVATE' not in str(aus)
    assert aus['tage'][tag]['unbekanntes Modell']['ohne_preis'] == 1
    assert aus['tage'][tag]['openai/x:free@v+1']['ohne_preis'] == 1
    assert aus['tage'][tag][MODELL]['usd'] == 2


def test_e4c_preise_nachholen(welt, monkeypatch):
    tag = JETZT.date() - 3 * TAG
    welt.setze(tag, [beobachtung()])
    welt.katalog.clear()
    # Einheitliche Uhr: welt.lauf hat sonst einen UTC-Default, JETZT ist Berlin.
    assert welt.lauf(jetzt=JETZT)['tage'][tag][MODELL]['usd'] is None
    welt.katalog.update({'openai/kaputt': {'preis_quelle': 'liste'}, MODELL: preis()})
    # Vor einer Stunde kein neuer Versuch, danach fehlende fertige Tage neu.
    assert welt.lauf(jetzt=JETZT + timedelta(minutes=59))['tage'][tag][MODELL]['usd'] is None
    aus = welt.lauf(jetzt=JETZT + timedelta(hours=1))
    assert aus['tage'][tag][MODELL]['usd'] == 2
    assert aus['preis_stand'][MODELL]['art'] == 'liste'
    original = importlib.import_module('scripts.langfuse_modelle').preise_abrufen
    monkeypatch.setattr('langfuse_modelle.preise_abrufen', original)
    for falsch in (None, [], {'message': 'rate limited'}):
        welt.leer()
        assert welt.lauf(holen=lambda url: falsch)['lesbar']


def test_e4c_token_alias(welt):
    tag = JETZT.date() - TAG
    welt.katalog[MODELL] = preis(cache_schreiben_1h=8)
    welt.setze(tag, [beobachtung(input=0, input_tokens=MIO, input_cache_read=MIO,
                               input_cached_tokens=MIO, input_cache_creation_5m=MIO,
                               input_cache_creation_1h=MIO)])
    aus = welt.lauf()['tage'][tag][MODELL]
    assert aus['tokens'] == 4 * MIO
    assert aus['usd'] == pytest.approx(12.6)
    welt.leer()
    welt.setze(tag, [beobachtung(input=0, total=100)])
    aus = welt.lauf()['tage'][tag][MODELL]
    # W13 E5h: bekannter Preis, aber nur total statt Token-Arten: Menge fehlt,
    # nicht der Preis. Betroffen: dieser Alt-Test; Abhaengigkeit: nv._tag;
    # weitere Aenderungsstellen: leer (E5h-Code und neue Tests bereits gebaut).
    assert aus['usd'] is None
    assert aus['ohne_preis'] == 0
    assert aus['ohne_menge'] == 1


def test_w16_fester_schluessel_ohne_betrag(daten, monkeypatch):
    import cockpit_realkosten_quelle as q
    lauf, c, _, _ = daten
    a = lauf()
    c['tage'][JETZT.date() - TAG][OPUS]['usd'] *= 2
    c['stand'] = (JETZT - TAG / 2).isoformat()
    b = lauf()
    for ident in ('ke_woche', 'ke_modelle', 'rk_bringt'):
        assert [e['schluessel'] for e in a['kacheln'][ident]['detail']['eintraege']] == [
            e['schluessel'] for e in b['kacheln'][ident]['detail']['eintraege']]
    p = a['preisliste']
    x = dict(anbieter='Command Code', art='Aufladung', name='Aufladung',
             betrag=25, ab='2026-12-01', bis=None)
    p['posten'] = [x, dict(x)]
    detail = q._detail_zahlt(p, a['kacheln']['rk_zahlt'])
    keys = [e['schluessel'] for e in detail['eintraege'][-2:]]
    assert len(set(keys)) == 2
    x['betrag'] = 30
    assert [e['schluessel'] for e in q._detail_zahlt(p, a['kacheln']['rk_zahlt'])['eintraege'][-2:]] == keys


@pytest.mark.parametrize('hinweis', ['ältere Tage nicht abrufbar', 'heute nicht abrufbar',
                                    'Ablage nicht schreibbar'])
def test_w16_hinweis_trotz_lesbarer_quelle(daten, hinweis):
    lauf, _, u, _ = daten
    u['hinweis'] = hinweis
    u['tage'][JETZT.date() - TAG][MODELL]['unbekannte_token_arten'] = {'neue_art': 1}
    aus = lauf()
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        k = aus['kacheln'][ident]
        assert u['hinweis'] in (k['pillen'] if ident == 'rk_bringt' else k['pille'])
        assert 'Token-Art nicht eingerechnet: neue_art' in str(
            k['pillen'] if ident == 'rk_bringt' else k['pille'])
        if 'detail' in k:
            assert u['hinweis'] in k['detail']['hinweise']
    del u['tage'][JETZT.date() - TAG]
    assert 'ohne übrige Anbieter' in lauf()['kacheln']['ke_modelle']['kopf_zusatz']


def test_w16_claude_unbekannter_weg(daten):
    lauf, _, _, rows = daten
    fremde = ['openrouter/anthropic/claude-x', 'us.anthropic.claude-x']
    names = [*fremde, 'openai/claude-x', 'claude-x', 'anthropic/claude-x',
             'unbekannt/claude-x', 'openrouter/anthropic/claude-null',
             'openrouter/anthropic/claude fremder Text']
    rows[:] = [dict(time_dimension=(JETZT.date() - TAG).isoformat() + 'T00:00:00Z',
                    providedModelName=n, sum_totalTokens=0 if n.endswith('null') else 100)
               for n in names]
    aus = lauf()
    assert aus['indiz']['unbekannte_wege'] == sorted([*fremde, 'unbekannt'])
    assert 'claude fremder Text' not in str(aus['indiz'])
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        k = aus['kacheln'][ident]
        assert 'nicht eingerechnet' in str(k['pillen'] if ident == 'rk_bringt' else k['pille'])
        if 'detail' in k:
            assert all(n in str(k['detail']['hinweise']) for n in fremde)
    rows[:] = [r for r in rows if r['providedModelName'] not in [*fremde, 'openrouter/anthropic/claude fremder Text']]
    assert lauf()['indiz']['unbekannte_wege'] == []
    rows[:] = [{}] * 1000
    aus = lauf()
    assert aus['indiz']['unbekannte_wege'] == []
    assert 'Claude-Wege nicht geprüft' in aus['kacheln']['ke_woche']['pille']


@pytest.mark.parametrize('fall', ['heute', 'zehn_tage', 'zusaetzlich', 'keine',
                                  'unlesbar', 'claude_heute'])
def test_w16_hinweis_ganzes_fenster(daten, fall):
    # Nachbarn: Hinweis/Claude-Weg pruefen bisher nur abgeschlossene Wochentage.
    # RED: Token-Arten ausserhalb des Zahlenfensters duerfen dort nicht warnen.
    lauf, c, u, rows = daten
    arten = {'z_art': 1, 'a_art': 1}
    if fall == 'heute':
        u['heute']['modelle'][MODELL]['unbekannte_token_arten'] = arten
    elif fall == 'zehn_tage':
        u['tage'][JETZT.date() - 10 * TAG][MODELL]['unbekannte_token_arten'] = arten
    elif fall == 'zusaetzlich':
        tag = JETZT.date() - TAG
        c['letzter_voller_tag'] = tag - TAG
        u['zusaetzliche_tage'][tag] = u['tage'].pop(tag)
        u['zusaetzliche_tage'][tag][MODELL]['unbekannte_token_arten'] = arten
    elif fall == 'unlesbar':
        u.update(lesbar=False, hinweis='Quelle nicht lesbar', tage={}, heute={})
    elif fall == 'claude_heute':
        rows.append(dict(time_dimension=JETZT.date().isoformat() + 'T00:00:00Z',
                         providedModelName='openrouter/anthropic/claude-x', sum_totalTokens=100))
    aus = lauf()
    token_hinweis = 'Token-Art nicht eingerechnet: a_art, z_art'
    wege_hinweis = 'Claude über unbekannten Weg, nicht eingerechnet: openrouter/anthropic/claude-x'
    hat_arten = fall in ('heute', 'zehn_tage', 'zusaetzlich')
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        passt = ((fall == 'heute' and ident == 'lf0') or
                 (fall == 'zehn_tage' and ident == 'rk_bringt'))
        k = aus['kacheln'][ident]
        pillen = k['pillen'] if ident == 'rk_bringt' else [k['pille']]
        assert (token_hinweis in ' · '.join(pillen)) == passt
        assert (wege_hinweis in ' · '.join(pillen)) == (fall == 'claude_heute')
        if 'detail' in k:
            assert (token_hinweis in k['detail']['hinweise']) == passt
            assert (wege_hinweis in k['detail']['hinweise']) == (fall == 'claude_heute')
    assert aus['uebrige']['unbekannte_token_arten'] == (['a_art', 'z_art'] if hat_arten else [])
    assert aus['uebrige']['token_arten_tage'] == ({
        (JETZT.date() if fall == 'heute' else JETZT.date() -
         (10 if fall == 'zehn_tage' else 1) * TAG).isoformat(): ['a_art', 'z_art']
    } if hat_arten else {})
    assert aus['indiz']['unbekannte_wege'] == (
        ['openrouter/anthropic/claude-x'] if fall == 'claude_heute' else [])
    assert JETZT.date().isoformat() not in aus['indiz']['auffaellige_tage']
    assert JETZT.date().isoformat() not in aus['indiz']['fehlende_orca_tage']


def test_w16_indiz_utc_vortag_durch_heute_erklaert(daten):
    # Beispiel 25; Nachbar: test_w16_indiz_utc_folgetag liefert den Folgetag schon an den Kern.
    lauf, c, _, _ = daten
    tag = JETZT.date() - TAG
    c['tage'][tag] = {}
    c['heute']['modelle'][OPUS]['tokens'] = 100
    aus = lauf()
    assert tag.isoformat() not in aus['indiz']['auffaellige_tage']
    assert tag.isoformat() not in aus['claude']['fehlende_tage']
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is not None


def test_w16_unlesbare_preisliste_mit_widerlegtem_nulltag(daten, monkeypatch):
    # Auftrag Punkt 2: Nulltag-Nachbar hat eine lesbare Liste und prueft kein Schema.
    import cockpit_erzeuger as ce
    lauf, c, _, _ = daten
    tag = JETZT.date() - 3 * TAG
    c['tage'][tag] = {}
    c['tage'][tag + TAG][OPUS]['tokens'] = 99

    def unlesbar():
        raise rk.QuelleNichtLesbar('Preisliste nicht lesbar')

    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', unlesbar)
    aus = lauf()
    assert not aus['preisliste']['lesbar']
    assert tag.isoformat() in aus['indiz']['auffaellige_tage']
    assert 'Orca zählt 0, Langfuse zeigt Nutzung' in str(aus['claude']['pillen'])
    ce.schema_pruefen('realkosten', aus)
    assert aus['annahme'] is None
    assert aus['verhaeltnisse'] == {}


def test_w16_auffaelliger_nulltag_keine_claude_null(daten):
    # Beispiel 25; Nachbar: test_beispiel06_realkosten_indiz sperrt nur andere Anbieter.
    lauf, c, _, _ = daten
    tag = JETZT.date() - 3 * TAG
    c['tage'][tag] = {}
    c['tage'][tag + TAG][OPUS]['tokens'] = 99
    aus = lauf()
    grund = 'Orca zählt 0, Langfuse zeigt Nutzung'
    assert tag.isoformat() in aus['claude']['fehlende_tage']
    assert aus['verhaeltnisse']['Claude']['wert'] is None
    assert grund in aus['verhaeltnisse']['Claude']['text']
    assert tag.strftime('%d.%m.%Y') in aus['verhaeltnisse']['Claude']['text']
    assert aus['woche']['claude_usd'] is None
    assert grund in aus['woche']['claude_grund']
    assert aus['annahme']['preis_eur'] is None
    assert grund in aus['annahme']['text']
    assert grund in str(aus['kacheln']['ke_woche']['detail'])
    # Mit ausreichender Folgetagsmenge ist der UTC-Vortag dagegen erklaert.
    c['tage'][tag + TAG][OPUS]['tokens'] = 100
    erklaert = lauf()
    assert tag.isoformat() not in erklaert['claude']['fehlende_tage']
    assert erklaert['woche']['claude_usd'] is not None
    assert erklaert['verhaeltnisse']['Claude']['wert'] is not None


@pytest.mark.parametrize('alter', [0, 1, 7, 8, 30, 31])
@pytest.mark.parametrize('aufschlag_art', ['beziffert', 'unbekannt', 'gemischt'])
def test_w16_hinweise_im_fenster(daten, monkeypatch, alter, aufschlag_art):
    # Nachbar: hinweis_ganzes_fenster prueft Token-Arten je Zahlenfenster.
    # Hier: Cache-Summe mit Tagesbereichen statt eines Satzes je Tag.
    lauf, _, u, _ = daten
    tag = JETZT.date() - alter * TAG
    modell = (u['heute']['modelle'][MODELL] if alter == 0 else
              u['tage'].setdefault(tag, {MODELL: dict(u['heute']['modelle'][MODELL])})[MODELL])
    modell.update(cache_fehlt=12, aufschlag_offen_usd=0 if aufschlag_art == 'unbekannt' else 536,
                  aufschlag_unbekannt=int(aufschlag_art != 'beziffert'))
    if aufschlag_art != 'beziffert':
        # Zwei Modelle desselben Tags: der Zaehler muss addiert werden.
        modelle = u['heute']['modelle'] if alter == 0 else u['tage'][tag]
        modelle['openai/weiteres-testmodell'] = dict(modell, cache_fehlt=0, aufschlag_offen_usd=0)
    aus = lauf()
    if aufschlag_art != 'beziffert':
        assert aus['uebrige']['aufschlag_unbekannt'][tag.isoformat()] == 2
    cache = 'Cache-Angabe fehlt bei 12 Aufrufen (' + tag.strftime('%d.%m.') + '), Betrag ungenau'
    aufschlag = 'Lange Läufe zum Grundtarif gerechnet; Aufschlag nicht geprüft, ' + {
        'beziffert': 'höchstens 536 $ mehr',
        'unbekannt': 'Höhe unbekannt',
        'gemischt': 'mindestens teilweise unbekannt, bezifferbar höchstens 536 $ mehr',
    }[aufschlag_art]
    for ident, passt in [('rk_bringt', 1 <= alter <= 30), ('ke_woche', 1 <= alter <= 7),
                         ('ke_modelle', 1 <= alter <= 7), ('lf0', 0 <= alter <= 7)]:
        k = aus['kacheln'][ident]
        pillen = k['pillen'] if ident == 'rk_bringt' else k['pille']
        assert (cache in pillen) == passt
        assert (aufschlag in pillen) == passt
        if 'detail' in k:
            assert (cache in k['detail']['hinweise']) == passt
            assert (aufschlag in k['detail']['hinweise']) == passt
            kernpillen = k['detail']['zahlen'][0]['pillen']
            assert (cache in kernpillen) == (passt and ident != 'rk_bringt')
            assert (aufschlag in kernpillen) == (passt and ident != 'rk_bringt')
        if ident == 'lf0':
            assert not any(e.get('wert') in (cache, aufschlag) for e in k['zeilen'])
    if alter <= 13:
        e = next(e for e in aus['kacheln']['ke_woche']['detail']['eintraege']
                 if e['schluessel'] == tag.isoformat())
        assert cache in e['pillen']
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is not None
    # Alte Ausgaben ohne optionale Felder bleiben verarbeitbar.
    import cockpit_realkosten_quelle as rq
    for feld in ('cache_fehlt', 'aufschlag_offen_usd', 'aufschlag_unbekannt'):
        aus['uebrige'].pop(feld, None)
    assert 'Cache-Angabe' not in str(rq.kacheln(aus)['rk_bringt']['pillen'])
    modell.update(cache_fehlt=0, aufschlag_offen_usd=0, aufschlag_unbekannt=0)
    if aufschlag_art != 'beziffert':
        modelle['openai/weiteres-testmodell']['aufschlag_unbekannt'] = 0
    leer = lauf()
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        text = str(leer['kacheln'][ident])
        assert 'Cache-Angabe' not in text and 'Aufschlag nicht geprüft' not in text
        assert 'höchstens 0 $' not in text
    # Bei altem Orca-Scan sind Zwischen-Tage weder Woche noch "dazu heute".
    c = daten[1]
    c['letzter_voller_tag'] = JETZT.date() - 3 * TAG
    for n in (31, 32):
        t = JETZT.date() - n * TAG
        c['tage'][t] = deepcopy(c['tage'][JETZT.date() - 30 * TAG])
        u['tage'][t] = deepcopy(u['tage'][JETZT.date() - 30 * TAG])
    zwischen = JETZT.date() - TAG
    u['zusaetzliche_tage'][zwischen] = u['tage'].pop(zwischen)
    u['zusaetzliche_tage'][zwischen][MODELL].update(cache_fehlt=12, aufschlag_offen_usd=536)
    zwischen_cache = 'Cache-Angabe fehlt bei 12 Aufrufen (' + zwischen.strftime('%d.%m.') + '), Betrag ungenau'
    verschoben = lauf()
    assert zwischen_cache not in str(verschoben['kacheln'])
    assert aufschlag not in str(verschoben['kacheln'])
    # Sehr kleiner positiver Aufschlag bleibt eine echte Obergrenze, nie "0 $".
    u['heute']['modelle'][MODELL].update(cache_fehlt=0, aufschlag_offen_usd=.01)
    klein = lauf()['kacheln']
    assert 'höchstens 1 $ mehr' in klein['lf0']['pille']
    assert 'Aufschlag nicht geprüft' not in klein['ke_woche']['pille']
    c['letzter_voller_tag'] = JETZT.date() - TAG
    u['tage'][zwischen] = u['zusaetzliche_tage'].pop(zwischen)
    u['tage'][zwischen][MODELL].update(cache_fehlt=0, aufschlag_offen_usd=0)
    # Drei benachbarte Tage, ein getrennter Tag, ein einzelner Aufruf heute:
    # Kachel genau ein Cache-Satz, am Tag weiterhin dessen eigener Satz.
    u['heute']['modelle'][MODELL].update(cache_fehlt=1, aufschlag_offen_usd=0)
    for n, anzahl in ((1, 2), (2, 3), (3, 4), (5, 6)):
        u['tage'][JETZT.date() - n * TAG][MODELL]['cache_fehlt'] = anzahl
    gesammelt = lauf()
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        k = gesammelt['kacheln'][ident]
        # Wörtlicher Sollwert, nicht aus dem produktiven Formatierer erzeugt.
        satz = ('Cache-Angabe fehlt bei 16 Aufrufen (16.12., 18.–21.12.), Betrag ungenau'
                if ident == 'lf0' else
                'Cache-Angabe fehlt bei 15 Aufrufen (16.12., 18.–20.12.), Betrag ungenau')
        pillen = k['pillen'] if ident == 'rk_bringt' else [k['pille']]
        assert ' · '.join(pillen).count('Cache-Angabe fehlt') == 1
        assert satz in ' · '.join(pillen)
        if 'detail' in k:
            assert [h for h in k['detail']['hinweise'] if h.startswith('Cache-Angabe fehlt')] == [satz]
    heute_satz = ('Cache-Angabe fehlt bei 1 Aufruf (' + JETZT.strftime('%d.%m.') + '), Betrag ungenau')
    eintrag = next(e for e in gesammelt['kacheln']['ke_woche']['detail']['eintraege']
                   if e['schluessel'] == JETZT.date().isoformat())
    assert heute_satz in eintrag['pillen']
    # Ein einzelner fehlender Aufruf auch am Kachelkopf in der Einzahl.
    for modelle in u['tage'].values():
        for wert in modelle.values():
            wert['cache_fehlt'] = 0
    assert heute_satz in lauf()['kacheln']['lf0']['pille']
    for angeschlossen in (True, False):
        if angeschlossen:
            u.update(lesbar=False, hinweis='Quelle nicht lesbar', tage={}, heute={})
        else:
            import langfuse_modelle as lm
            for name in lm.UMGEBUNG:
                monkeypatch.delenv(name)
        kaputt = lauf()
        assert kaputt['uebrige']['cache_fehlt'] == {}
        assert kaputt['uebrige']['aufschlag_offen_usd'] == {}
        assert kaputt['uebrige']['aufschlag_unbekannt'] == {}
        assert 'Cache-Angabe' not in str(kaputt['kacheln'])


@pytest.mark.parametrize('fall', ['nulltag', 'fehlend', 'auffaellig'])
def test_w16_nulltag_sperrt_uebrige_nicht(daten, fall):
    # Nachbar: auffaelliger_nulltag_keine_claude_null prueft nur Claude.
    lauf, c, _, rows = daten
    tag = JETZT.date() - 3 * TAG
    if fall == 'fehlend':
        del c['tage'][tag]
    elif fall == 'nulltag':
        c['tage'][tag] = {}
        c['tage'][tag + TAG][OPUS]['tokens'] = 99
    else:
        for row in rows:
            if row['time_dimension'].startswith(tag.isoformat()):
                row['sum_totalTokens'] = 0
    aus = lauf()
    v = aus['verhaeltnisse']['ChatGPT/Codex']
    assert (v['wert'] is not None) == (fall == 'nulltag')
    if fall == 'nulltag':
        assert 'Indiz auffällig' not in v['text'] and 'Orca-Tag fehlt' not in v['text']
        assert 'unvollständig' not in aus['woche']['pille']
        assert aus['verhaeltnisse']['Claude']['wert'] is None
        assert aus['woche']['claude_usd'] is None
        assert 'Orca zählt 0, Langfuse zeigt Nutzung' in aus['woche']['claude_grund']
    elif fall == 'fehlend':
        assert 'Orca-Tag fehlt' in v['text']
        assert aus['woche']['erfasst_usd'] is None
    else:
        assert 'Indiz auffällig' in v['text'] and 'unvollständig' in aus['woche']['pille']


@pytest.mark.parametrize('scan_alter', [1, 3])
def test_w16_preis_heute_nicht_fehlend(daten, monkeypatch, scan_alter):
    # Beispiel 28; Nachbar: test_w16_konten_ohne_preis ohne neuen heutigen Preis bei N>M.
    lauf, c, _, _ = daten
    c['letzter_voller_tag'] = JETZT.date() - scan_alter * TAG
    liste = rk.lade_preisliste()
    liste['abos'].append(dict(anbieter='Claude', bezeichnung='Heute', betrag=20,
                              ab=JETZT.date().isoformat(), bis=None))
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: 2)
    aus = lauf()
    assert aus['preisliste']['kosten']['belastbar']
    assert '2 Claude-Konten in Orca, 1 Preis' not in aus['kacheln']['rk_zahlt']['fehlt']
    grund = 'neuer Preis gilt erst seit ' + JETZT.date().strftime('%d.%m.%Y')
    assert grund in aus['verhaeltnisse']['Claude']['text']
    assert aus['verhaeltnisse']['Claude']['wert'] is None
    assert aus['annahme']['preis_eur'] is None
    assert grund in aus['annahme']['text']
    assert 'Preis fehlt' not in str(aus['verhaeltnisse']['Claude'])
    assert aus['verhaeltnisse']['Claude']['bis'] == c['letzter_voller_tag'].isoformat()
    # Heute bereits beendetes Abo darf nicht als heutiger Preis mitzaehlen.
    liste['abos'][-1].update(ab=None, bis=(JETZT.date() - TAG).isoformat())
    assert not lauf()['preisliste']['kosten']['belastbar']


@pytest.mark.parametrize('preis_alter', [0, 1, 2, 3],
                         ids=['heute', 'gestern', 'am-scanende', 'vor-scanende'])
def test_w16_preisbeginn_nach_scanende(daten, monkeypatch, preis_alter):
    # Auftrag Punkt 2; Nachbar: preis_heute_nicht_fehlend deckt nur ab == heute.
    lauf, c, u, rows = daten
    c['letzter_voller_tag'] = JETZT.date() - 2 * TAG
    # Das verschobene 30-Tage-Fenster braucht auch seinen aelteren Anfangstag.
    aeltester_tag = JETZT.date() - 31 * TAG
    c['tage'][aeltester_tag] = deepcopy(c['tage'][JETZT.date() - 30 * TAG])
    u['tage'][aeltester_tag] = deepcopy(u['tage'][JETZT.date() - 30 * TAG])
    rows.append(dict(time_dimension=aeltester_tag.isoformat() + 'T00:00:00Z',
                     providedModelName=OPUS, sum_totalTokens=100))
    ab = JETZT.date() - preis_alter * TAG
    liste = rk.lade_preisliste()
    liste['abos'].append(dict(anbieter='Claude', bezeichnung='Zweites Abo', betrag=20,
                              ab=ab.isoformat(), bis=None))
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: 2)
    aus = lauf()
    verhaeltnis = aus['verhaeltnisse']['Claude']
    assert aus['preisliste']['kosten']['belastbar']
    assert verhaeltnis['bis'] == c['letzter_voller_tag'].isoformat()
    if ab > c['letzter_voller_tag']:
        grund = 'neuer Preis gilt erst seit ' + ab.strftime('%d.%m.%Y')
        assert verhaeltnis['wert'] is None
        assert grund in verhaeltnis['text']
        assert grund in verhaeltnis['gruende']
        assert aus['annahme']['preis_eur'] is None
        assert grund in aus['annahme']['text']
        assert not any('2 Claude-Konten in Orca, 1 Preis' in p
                       for p in verhaeltnis['pillen'])
    else:
        assert verhaeltnis['wert'] is not None
        assert 'neuer Preis gilt erst seit' not in verhaeltnis['text']
        assert 'neuer Preis gilt erst seit' not in aus['annahme']['text']


def test_w16_bereichskopf_liest_kurze_pille():
    # Beispiel 28; Nachbar: test_w16_kopf_pille_ohne_lange_hinweise prueft nur die Quelldaten.
    # DOM ist die Systemgrenze; der echte JS-Konsument laeuft in Node, ohne Fenster.
    import subprocess
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    js = (root / 'tools/cockpit/assets/cockpit.js').read_text(encoding='utf-8')
    start = js.index('  function bereichKoepfe() {')
    stop = js.index('  let detailMerken', start)
    funktion = js[start:stop]
    probe = '''
const assert = require('node:assert/strict');
const kurz = 'übrige Anbieter: Vollständigkeit nicht geprüft';
const lang = kurz + ' · Token-Art nicht eingerechnet: a_art, z_art';
const felder = Object.fromEntries(['.pill','.kz b','.kz span','.rk-wochenpille',
  '.kz','.satz','.stand','.rk-bekannt'].map(k => [k, {
  textContent:'', appendChild(){}, replaceChildren(){} }]));
const pille = {textContent:lang, dataset:{kopfPille:kurz}};
const woche = {dataset:{id:'ke_woche', zustand:'ok'}, classList:{contains:()=>false},
  querySelector:s => s === '.rk-quellpille' ? pille :
    s === '.ks-lf-text' ? {textContent:'100,00 $'} : null,
  querySelectorAll:()=>[]};
const kopf = {querySelector:s => felder[s]};
const gruppe = {id:'g7', querySelectorAll:()=>[woche],
  querySelector:s => s === 'summary' ? kopf : null};
const d = {querySelectorAll:()=>[gruppe]};
const lesetext = x => x;
__FUNKTION__
bereichKoepfe();
assert.equal(felder['.rk-wochenpille'].textContent, kurz);
assert.equal(pille.textContent, lang);
'''.replace('__FUNKTION__', funktion)
    node = shutil.which('node')
    assert node, 'Node fuer den fensterlosen Test des JS-Konsumenten fehlt'
    p = subprocess.run([node, '-e', probe], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=10)
    assert p.returncode == 0, p.stderr
    vorlage = (root / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
    assert 'data-kopf-pille=' in vorlage
    assert '.JSON.String "daten.woche.pille"' in vorlage


def test_w16_kopf_pille_ohne_lange_hinweise(daten):
    # Beispiel 28; Nachbar: test_w16_hinweis_ganzes_fenster prueft nur die langen Hinweise.
    lauf, _, u, rows = daten
    kurz = lauf()['kacheln']['ke_woche']['pille']
    u['hinweis'] = 'ältere Tage nicht abrufbar'
    rows.append(dict(time_dimension=JETZT.date().isoformat() + 'T00:00:00Z',
                     providedModelName='openrouter/anthropic/claude-x', sum_totalTokens=100))
    aus = lauf()
    k = aus['kacheln']['ke_woche']
    assert aus['woche']['pille'] == kurz
    assert u['hinweis'] in k['pille']
    assert 'nicht eingerechnet' in k['pille']
    assert u['hinweis'] in k['detail']['hinweise']


def test_w16_konten_ohne_preis(daten, monkeypatch):
    import cockpit_orca_limits as limits
    lauf, _, _, _ = daten
    for n in (5, 1, 0, None):
        monkeypatch.setattr(limits, 'konten_zahl', lambda: n)
        aus = lauf()
        k = aus['kacheln']
        if n == 5:
            assert '5 Claude-Konten in Orca, 1 Preis in der Liste' in k['rk_zahlt']['fehlt']
            assert 'Verhältnis zu hoch, falls das Konto bezahlt ist' in str(k['rk_bringt'])
            assert aus['annahme']['preis_eur'] is None
        elif n == 0:
            assert aus['annahme']['gegenwert_eur'] is None
        elif n is None:
            assert 'Konten-Vergleich nicht möglich' in str(k['rk_bringt']['pillen'])
            assert 'ein weiteres Konto' in aus['annahme']['text']
        else:
            assert 'ein zweites Konto' in aus['annahme']['text']
    liste = rk.lade_preisliste()
    liste['abos'].append(dict(anbieter='Claude', bezeichnung='Zweites', betrag=20,
                              ab=None, bis=None))
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    monkeypatch.setattr(limits, 'konten_zahl', lambda: 5)
    aus = lauf()
    assert '5 Claude-Konten in Orca, 2 Preise in der Liste' in aus['kacheln']['rk_zahlt']['fehlt']
    assert not aus['preisliste']['kosten']['belastbar']
    monkeypatch.setattr(limits, 'konten_zahl', lambda: 1)
    aus = lauf()
    assert aus['annahme']['preis_eur'] is None  # N < M, auch dann keine Rechnung.
    assert aus['annahme']['text'] == 'Keine Annahmerechnung: 1 Claude-Konto in Orca, 2 Preise in der Liste'
    for i in range(2):
        liste['abos'].append(dict(anbieter='Claude', bezeichnung=f'Weitere-{i}', betrag=20,
                                  ab=None, bis=None))
    monkeypatch.setattr(limits, 'konten_zahl', lambda: 4)
    assert 'ein fünftes Konto' in lauf()['annahme']['text']
    # Ein erst heute beginnendes Abo zaehlt am gemeinsamen Stichtag bis nicht.
    liste['abos'].append(dict(anbieter='Claude', bezeichnung='Heute', betrag=20,
                              ab=JETZT.date().isoformat(), bis=None))
    assert 'ein fünftes Konto' in lauf()['annahme']['text']


@pytest.mark.parametrize('konten, preise, text', [
    (1, 0, '1 Claude-Konto in Orca, 0 Preise in der Liste'),
    (2, 1, '2 Claude-Konten in Orca, 1 Preis in der Liste'),
    (1, 2, '1 Claude-Konto in Orca, 2 Preise in der Liste'),
])
def test_w16_konten_grammatik(daten, monkeypatch, konten, preise, text):
    # Nachbar: test_w16_konten_ohne_preis; hier Einzahl in allen drei Anzeigen.
    lauf, _, _, _ = daten
    liste = rk.lade_preisliste()
    andere = [a for a in liste['abos'] if a['anbieter'] != 'Claude']
    claude = next(a for a in liste['abos'] if a['anbieter'] == 'Claude')
    liste['abos'] = andere + [dict(claude, bezeichnung=f'Abo-{i}') for i in range(preise)]
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', lambda: deepcopy(liste))
    monkeypatch.setattr('cockpit_orca_limits.konten_zahl', lambda: konten)
    aus = lauf()
    assert aus['annahme']['text'] == 'Keine Annahmerechnung: ' + text
    if konten > preise:
        assert text in aus['kacheln']['rk_zahlt']['fehlt']
        assert text + ' · Verhältnis zu hoch, falls das Konto bezahlt ist' in str(
            aus['kacheln']['rk_bringt'])


@pytest.fixture
def daten(tmp_path, monkeypatch):
    # Die Fixture wird vom Seitentest importiert; dessen Modul erbt autouse nicht.
    monkeypatch.setattr('cockpit_orca_limits._kommando', lambda **kw: json.dumps({
        'result': {'rateLimits': {}, 'claude': {'accounts': [{'id': 'fixture-konto'}]}}}))
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage'))
    import langfuse_modelle as lm
    for name in lm.UMGEBUNG:
        monkeypatch.setenv(name, 'fixture')
    heute = JETZT.date()
    bis = heute - TAG
    tage = {heute - n * TAG: {OPUS: {'usd': 7954.03 / 7, 'tokens': 100}}
            for n in range(1, 31)}
    uebrige = {t: {MODELL: {'usd': 630.48 / 7, 'tokens': 100, 'ohne_preis': 0,
                           'beobachtungen': 1, 'anbieter': 'ChatGPT/Codex'}} for t in tage}
    c = {'lesbar': True, 'hinweis': '', 'stand': JETZT.isoformat(), 'letzter_voller_tag': bis,
         'tage': tage, 'fehlende_tage': [], 'modelle_ohne_preis': [], 'pillen': [],
         'heute': {'tag': heute, 'modelle': {OPUS: {'usd': 40., 'tokens': 100}},
                   'modelle_ohne_preis': [], 'text': 'heute bisher'}}
    u = {'lesbar': True, 'hinweis': '', 'tage': uebrige, 'zusaetzliche_tage': {},
         'modelle_ohne_preis': [], 'preis_stand': {},
         'heute': {'tag': heute, 'modelle': {MODELL: {'usd': 2., 'tokens': 100,
                    'anbieter': 'ChatGPT/Codex', 'ohne_preis': 0}}, 'text': 'heute bisher'}}
    liste = {'abos': [{'anbieter': a, 'bezeichnung': a, 'betrag': 180 if a == 'Claude' else 20,
                       'ab': None, 'bis': None} for a in rk.BEKANNTE_ANBIETER],
             'aufladungen': [], 'aufladbar': [], 'kurs': None, 'journal': []}
    rows = [{'time_dimension': t.isoformat() + 'T00:00:00Z', 'providedModelName': OPUS,
             'sum_totalTokens': 100} for t in tage]
    monkeypatch.setattr('cockpit_claude_verbrauch.lesen', lambda **kw: deepcopy(c))
    monkeypatch.setattr('cockpit_nichtclaude_verbrauch.lesen', lambda **kw: deepcopy(u))
    for name in ('lade_preisliste', 'lade_preisliste_gesperrt'):
        monkeypatch.setattr('cockpit_realkosten.' + name, lambda: deepcopy(liste))
    monkeypatch.setattr('cockpit_quellen._lf_block', lambda sb, query, ende: {'daten': deepcopy(rows)})

    def lauf():
        assert 'realkosten' in cq.LESER, 'Realkosten-Quelle fehlt im echten Leser-Verzeichnis'
        return importlib.import_module('cockpit_realkosten_quelle').lesen(jetzt=JETZT)
    return lauf, c, u, rows


# W13 E6e RED: fehlende Quellen werden in Tageszeile/Wochensumme als 0 angezeigt.
# Nachbar: test_e5a2_fehlender_tag_uebrige_sperrt_summe prueft nur erfasst_usd.
@pytest.mark.parametrize('fall', ['utc', 'tag', 'unlesbar', 'nicht_angeschlossen', 'leer'])
def test_e6e_heute_uebrige_nie_erfundene_null(daten, monkeypatch, fall):
    lauf, _, u, _ = daten
    if fall == 'utc':
        u['heute']['tag'] = JETZT.date() - TAG
    elif fall == 'tag':
        u['heute'] = {}
        del u['tage'][JETZT.date() - TAG]
    elif fall == 'unlesbar':
        u.update(lesbar=False, hinweis='Quelle nicht lesbar', tage={}, heute={})
    elif fall == 'nicht_angeschlossen':
        import langfuse_modelle as lm
        for name in lm.UMGEBUNG:
            monkeypatch.delenv(name)
    else:
        u['heute']['modelle'] = {}
        u['tage'] = {t: {} for t in u['tage']}
    aus = lauf()
    h, k = aus['woche']['heute'], aus['kacheln']
    assert h['uebrige_usd'] == (0 if fall == 'leer' else None)
    heutezeile = k['ke_woche']['fenster_tage'][-1]['wert']
    lfzeile = next(z['wert'] for z in k['lf0']['zeilen'] if z['name'] == 'übrige Anbieter heute')
    if fall == 'leer':
        assert 'übrige 0,00 $' in heutezeile and lfzeile == '0,00 $'
        assert aus['woche']['uebrige_usd'] == 0
    else:
        assert h['uebrige_grund'] and h['uebrige_grund'] in heutezeile
        assert lfzeile == h['uebrige_grund']
        assert 'übrige 0,00 $' not in heutezeile
    if fall in ('tag', 'unlesbar', 'nicht_angeschlossen'):
        assert aus['woche']['uebrige_usd'] is None
        assert aus['woche']['reihe'][-1]['uebrige_usd'] is None
        assert 'übrige 0,00 $' not in k['ke_woche']['fenster_tage'][-2]['wert']


# W13 E6e RED: fehlender Orca-Tag wird beim groessten Posten nicht ausgegrenzt.
# Nachbar: test_e6c_modelle_bei_veraltetem_scan prueft nur Scan-Alter.
@pytest.mark.parametrize('fall', ['tag', 'unlesbar', 'veraltet'])
def test_e6e_groesster_posten_bei_fehlendem_orca_tag(daten, fall):
    lauf, c, _, _ = daten
    if fall == 'tag':
        del c['tage'][JETZT.date() - TAG]
        grundteil = 'Orca-Tag fehlt'
    elif fall == 'unlesbar':
        c.update(lesbar=False, hinweis='Quelle nicht lesbar: Claude-Verbrauch', tage={}, heute={})
        grundteil = c['hinweis']
    else:
        c['stand'] = (JETZT - 2 * TAG).isoformat()
        grundteil = 'Scan veraltet'
    k = lauf()['kacheln']['ke_modelle']
    d = k['detail']
    assert 'ohne Claude' in k['text'] and grundteil in k['text']
    assert 'ohne Claude' in k['kopf_zusatz'] and grundteil in k['kopf_zusatz']
    assert d['zahlen'][1]['titel'] == 'Größter Posten ohne Claude'
    assert grundteil in ' '.join(d['zahlen'][1]['info'])
    assert 'ohne Claude' in d['liste_titel'] and grundteil in d['liste_titel']
    assert 'ohne Claude' in d['balken_titel'] and grundteil in d['balken_titel']
    assert not k['segmente']
    assert all(not e['balken'] and not e['sort_wert'] for e in d['eintraege'] if e['anbieter'] == 'Claude')
    assert all(r['breite'] == 0 for r in d['balken'] if r['name'] == 'Claude')


# W13 E8a notwendigkeit: muss. Quellen -> Modell-Summe -> drei Detailtitel;
# Template/Schema/Rechenkern: leer. Fixture-Ablage ausschliesslich tmp_path.
@pytest.mark.parametrize('fall', ['tag', 'unlesbar', 'vollstaendig', 'teilsumme'])
def test_e8a_groesster_posten_ohne_uebrige(daten, fall):
    lauf, _, u, _ = daten
    if fall == 'tag':
        del u['tage'][JETZT.date() - TAG]
    elif fall == 'unlesbar':
        u.update(lesbar=False, hinweis='Quelle nicht lesbar', tage={}, heute={})
    elif fall == 'teilsumme':
        for modelle in u['tage'].values():
            modelle['ohne-preis'] = dict(usd=None, tokens=100, ohne_preis=1,
                                         anbieter='ChatGPT/Codex')
    d = lauf()['kacheln']['ke_modelle']['detail']
    fehlt = fall in ('tag', 'unlesbar')
    for titel in (d['zahlen'][1]['titel'], d['liste_titel'], d['balken_titel']):
        assert ('ohne übrige Anbieter' in titel) == fehlt
    assert d['zahlen'][1]['titel'] == 'Größter Posten' + (' ohne übrige Anbieter' if fehlt else '')


@pytest.mark.parametrize('mengenlos,token', [(1, 0), (0, 0), (1, 17)])
def test_e8a_token_unbekannt_statt_null(daten, mengenlos, token):
    lauf, _, u, _ = daten
    for modelle in u['tage'].values():
        modelle[MODELL].update(tokens=token, ohne_menge=mengenlos,
                               usd=None if mengenlos and not token else 0)
    aus = lauf()
    erwartet = 'Token unbekannt' if mengenlos and not token else str(7 * token)
    e = next(e for e in aus['kacheln']['ke_modelle']['detail']['eintraege'] if e['name'] == MODELL)
    assert e['token'] == erwartet
    assert aus['modelle'][MODELL]['tokens'] == (None if mengenlos and not token else 7 * token)


def test_beispiel04_realkosten_woche_und_modelle(daten):
    lauf, _, _, _ = daten
    aus = lauf()
    assert aus['woche']['claude_usd'] == pytest.approx(7954.03)
    assert aus['woche']['erfasst_usd'] == pytest.approx(8584.51)
    assert aus['woche']['summe_text'] == 'erfasst 8.585 $'
    assert aus['woche']['vorwoche_summe_text'] == 'nicht belastbar'
    assert aus['modelle'][OPUS]['anteil'] == pytest.approx(1)
    assert aus['modelle'][MODELL]['anteil'] is None
    assert len(aus['woche']['reihe']) == 14


def test_kostenabfragen_schliessen_sitzungs_pakete_aus(monkeypatch):
    """Fehler: nachgetragener Verbrauch veraendert bestehende Kostenzahlen.
    Nachbar test_indiz_laesst_sitzungs_pakete_aus prueft nur die Token-Abfrage.
    Grenze: echte _lf_zahlen und Kacheln an erfundener Metrics-Netzgrenze;
    keine Absicherung gegen Aenderung der Langfuse-Schnittstelle.
    """
    import spuren_backend as sb
    import langfuse_modelle as lm
    for name in lm.UMGEBUNG:
        monkeypatch.setenv(name, 'fixture')
    ausschluss = dict(column='name', operator='does not contain',
                      value='cli_adapter.sitzung', type='string')
    abfragen = []
    paket = SimpleNamespace(usd=0.)

    def metrics(methode, pfad, params):
        assert (methode, pfad) == ('GET', '/api/public/v2/metrics')
        q = json.loads(params['query'])
        abfragen.append(q)
        if not any(m['measure'] == 'totalCost' for m in q['metrics']):
            return {'data': []}
        kosten = 7. + (paket.usd if ausschluss not in q['filters'] else 0.)
        row = {m['aggregation'] + '_' + m['measure']:
               kosten if m['measure'] == 'totalCost' else 100 for m in q['metrics']}
        row.update({d['field']: ['welle:fixture'] if d['field'] == 'tags' else 'fixture'
                    for d in q['dimensions']})
        if 'timeDimension' in q:
            row['time_dimension'] = '2026-12-20T00:00:00+00:00'
        return {'data': [row]}

    monkeypatch.setattr(sb, '_anfrage', metrics)
    # Unabhaengige Score-/Buch-Netzwege sind nicht Gegenstand dieses Tests.
    monkeypatch.setattr(cq, '_lf_lesen', lambda *a, **kw: {'fehler': 'fixture: nicht abgefragt'})
    vorher = cq.langfuse(jetzt=JETZT)
    abfragen.clear()
    paket.usd = 123.45
    nachher = cq.langfuse(jetzt=JETZT)
    kostenabfragen = [q for q in abfragen if q['view'] == 'observations'
                     and any(m['measure'] == 'totalCost' for m in q['metrics'])]
    assert len(kostenabfragen) == 4
    assert all(q['filters'] == [ausschluss] for q in kostenabfragen)
    urteile = next(q for q in abfragen if q['view'] == 'scores-categorical')
    assert urteile['filters'] == [dict(column='name', operator='=',
                                      value='pruef_urteil', type='string')]
    assert len(abfragen) == 10  # Neun _lf_zahlen-Abfragen plus Frischeprobe.
    for key in ('kosten_je_tag_14d', 'kosten_je_modell_7d', 'gesamtkosten_7d',
                'kosten_je_tagkombination_7d'):
        assert nachher['zahlen'][key] == vorher['zahlen'][key]
        assert [r['sum_totalCost'] for r in nachher['zahlen'][key]['daten']] == [7.]
    for key in ('ke_woche', 'ke_modelle', 'lf0', 'lf1'):
        assert nachher['kacheln'][key] == vorher['kacheln'][key]


def test_indiz_laesst_sitzungs_pakete_aus(daten, monkeypatch):
    """Nachtraege duerfen fehlende laufende Aufzeichnung nicht verdecken.

    Nachbar test_beispiel06_realkosten_indiz hat keine Sitzungs-Pakete.
    Grenze: echte Quelle/Kacheln, Metrics-Netzgrenze als Fake; kein API-Nachweis.
    """
    lauf, _, _, rows = daten
    abfragen = []

    def metrics(sb, query, ende):
        abfragen.append(query)
        assert {'column': 'providedModelName', 'operator': 'contains',
                'value': 'claude', 'type': 'string'} in query['filters']
        ausgeschlossen = {'column': 'name', 'operator': 'does not contain',
                          'value': 'cli_adapter.sitzung', 'type': 'string'} in query['filters']
        return {'daten': [dict(row, sum_totalTokens=10 if ausgeschlossen else 100)
                          for row in rows]}

    monkeypatch.setattr(cq, '_lf_block', metrics)
    aus = lauf()
    assert len(abfragen) == 1
    assert aus['indiz']['auffaellige_tage']
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is None
    assert 'Indiz auffällig' in aus['verhaeltnisse']['ChatGPT/Codex']['text']


def test_beispiel06_realkosten_indiz(daten):
    lauf, _, _, rows = daten
    for row in rows:
        if row['time_dimension'][:10] >= '2026-12-18':
            row['sum_totalTokens'] = 0
    aus = lauf()
    v = aus['verhaeltnisse']['ChatGPT/Codex']
    assert v['wert'] is None and 'Indiz auffällig 18.–20.12.' in v['text']
    assert aus['woche']['pille'] == 'übrige Anbieter unvollständig (18.–20.12.)'
    assert aus['verhaeltnisse']['Claude']['wert'] is not None


def test_beispiel08_realkosten_heute_bisher(daten):
    aus = daten[0]()
    assert aus['woche']['heute']['text'] == 'heute bisher'
    assert aus['woche']['heute']['claude_usd'] == 40
    assert aus['woche']['heute']['erfasst_usd'] == 42
    assert aus['verhaeltnisse']['Claude']['bis'] == '2026-12-20'
    assert aus['verhaeltnisse']['Claude']['von'] == '2026-11-21'


def test_beispiel10a_indiz_abgeschnitten(daten):
    lauf, _, _, rows = daten
    rows[:] = [rows[0]] * 1000
    aus = lauf()
    assert not aus['indiz']['lesbar']
    assert aus['indiz']['hinweis'] == 'Abfrage abgeschnitten'
    assert aus['verhaeltnisse']['ChatGPT/Codex']['wert'] is None
    assert 'Indiz nicht abrufbar' in aus['verhaeltnisse']['ChatGPT/Codex']['text']
    assert aus['woche']['pille'] == 'übrige Anbieter: Indiz nicht abrufbar'


def test_realkosten_ausfall_je_teil(daten, monkeypatch):
    lauf, c, u, _ = daten
    aus = lauf()
    erwartet = aus['woche']['claude_usd']
    u.update(lesbar=False, hinweis='Quelle nicht lesbar: übrige Anbieter', tage={}, heute={})
    aus = lauf()
    assert aus['woche']['claude_usd'] == erwartet
    assert aus['woche']['erfasst_usd'] is None
    assert aus['woche']['pille'] == 'übrige Anbieter: Quelle nicht lesbar'
    c.update(lesbar=False, hinweis='Quelle nicht lesbar: Claude-Verbrauch', tage={}, heute={})
    assert lauf()['preisliste']['lesbar']
    def kaputt():
        raise rk.QuelleNichtLesbar('Quelle nicht lesbar')
    monkeypatch.setattr('cockpit_realkosten.lade_preisliste_gesperrt', kaputt)
    aus = lauf()
    assert not aus['preisliste']['lesbar'] and aus['verhaeltnisse'] == {}


def test_realkosten_quelle_angeschlossen(daten):
    import cockpit_erzeuger as ce
    from tools.cockpit.pruefen_e15 import Probe
    aus = daten[0]()
    assert 'realkosten' in ce.QUELLEN
    assert 'realkosten' in Probe.KEIN_GH
    ce.schema_pruefen('realkosten', aus)
    aus['claude'] = {'lesbar': False, 'hinweis': '', 'heute_usd': 10}
    with pytest.raises(ValueError):
        ce.schema_pruefen('realkosten', aus)


def test_w16_kurzer_lesefehler_loescht_ertrag_nicht(daten, tmp_path, monkeypatch):
    # Nachbar: test_w16_preisteil_gleich_vollem_lauf; dort ist die Liste lesbar.
    import subprocess
    import cockpit_erzeuger as ce
    import cockpit_realkosten_quelle as q
    ziel = tmp_path / 'cockpit'
    pfad = ziel / 'assets/daten/realkosten.json'
    ce.json_schreiben(pfad, dict(schema=1, quelle='realkosten', erzeugt_um=JETZT.isoformat(),
        versuch_um=JETZT.isoformat(), zustand='ok', dauer_s=0.1, fehler=None, daten=daten[0]()))
    vorher = json.loads(pfad.read_text(encoding='utf-8'))['daten']
    assert vorher['verhaeltnisse']
    echt = q.preisteil
    aufrufe = []

    def kurz(**kw):
        # Erstes Lesen gelingt, das vor dem Schreiben scheitert kurz.
        aufrufe.append(1)
        return echt(jetzt=JETZT, **kw) if len(aufrufe) == 1 else q._preise_unlesbar()

    monkeypatch.setattr(q, 'preisteil', kurz)
    monkeypatch.setattr(ce, 'quellprozess', lambda b, **kw: subprocess.CompletedProcess(b, 1))
    h = ce.sammeln_quelle('realkosten', ['Test-Quelle'], ziel)
    assert len(aufrufe) == 2
    neu = h['daten']
    for name in ('verhaeltnisse', 'annahme', 'preisliste'):
        assert neu[name] == vorher[name], name
    assert neu['kacheln']['rk_bringt'] == vorher['kacheln']['rk_bringt']
    assert neu['kacheln']['rk_zahlt']['grund'] == 'Quelle nicht lesbar: Preisliste'


def test_w16_quellenlauf_liest_unter_dem_schloss(daten, tmp_path, monkeypatch):
    # Nachbar: test_w16_lesen_stoert_speichern_nicht (abo_dienst) prueft nur den
    # Dienst; hier Takt (preisteil ohne laden) und Quellenlauf (lesen).
    import ablage_zustand as az
    lauf = daten[0]
    monkeypatch.setattr(rk, 'lade_preisliste', _LADER)
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', _GESPERRT)
    # Der Schreibwaechter aus conftest erlaubt nur diesen Ort.
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    assert az.aendere(rk.ABLAGE_NAME, lambda _: rk._leer(), lambda t: pytest.fail(t))
    rot, ziel = az._rotation(), az.pfad(rk.ABLAGE_NAME)
    gesperrt = []

    def laden(fh):
        if fh.name == ziel:  # Solange die Liste offen ist, darf niemand schreiben.
            with rot._Schloss(ziel, 0) as probe:
                gesperrt.append(not probe.hat)
        return json.load(fh)

    monkeypatch.setattr(az, 'json', SimpleNamespace(load=laden, dump=json.dump, dumps=json.dumps))
    q = importlib.import_module('cockpit_realkosten_quelle')
    for weg in (lambda: q.preisteil(jetzt=JETZT), lambda: lauf()['preisliste']):
        gesperrt.clear()
        assert weg()['lesbar']
        assert gesperrt and all(gesperrt), gesperrt
