"""W16 E8c-3: echter Glance, Edge und HTTP-Dienst auf Wegwerf-Ablage.
V1/V2: ein Glance/Edge je Datei; Dienst im Prozess je Test. V5: expliziter
Auftrag dateiweise parallel <=3 statt xdist. Keine echte Quelle/Anmeldung.
Nachbar fuer alle Bedienfaelle: test_e5b_zahlt_beispiel1 (nur Lesen).
Die neuen Faelle treiben Schreiben, Ausfall und Eingabeschutz im Browser.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
from types import SimpleNamespace
import urllib.request

import pytest
import yaml
from playwright.sync_api import sync_playwright, expect

import ablage_zustand as az
import cockpit_abo_dienst as ad
import cockpit_erzeuger as ce
import cockpit_realkosten as rk
import cockpit_realkosten_quelle as rq
import langfuse_modelle as lm
from _cockpit_probe import probedaten
from _warten import warte_bis

ROOT = Path(__file__).resolve().parents[1]
JETZT = datetime.fromisoformat('2026-12-20T12:00:00+01:00')
# Reine Test-Haengerdeckel, keine Produktions-Wartewerte. Zustand statt Schlaf.
DECKEL = 15
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echte Glance/Edge/HTTP-Eingabe und Neuladen statt DOM-Attrappe',
    zustaendig='Ticket #6114 E8c-3')


def frei():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def liste():
    def abo(p, n, b):
        return dict(anbieter=p, bezeichnung=n, betrag=b, ab=None, bis=None)
    d = rk._leer()
    d['abos'] = [abo('Command Code', 'Abo', 7), abo('Claude', 'Claude A', 137),
                 abo('Claude', 'Claude B', 137), abo('Claude', 'Claude C', 137),
                 abo('Claude', 'Viertes Konto', None), abo('ChatGPT/Codex', 'Abo', 83),
                 abo('opencode-go', 'Abo', 29), abo('Agy', 'Abo', 17)]
    d['aufladbar'] = ['Command Code']
    return d


@pytest.fixture(scope='module')
def rahmen(tmp_path_factory):
    for name in ('KS_COCKPIT_GLANCE_EXE', 'KS_COCKPIT_BROWSER'):
        if not os.environ.get(name) or not Path(os.environ[name]).is_file():
            pytest.skip('bewusst: Echter Glance/Edge-Lauf nur mit ausdrücklich benanntem ' + name + ' (Prüfrechner ohne Runtime)')
    ziel = tmp_path_factory.mktemp('abo_glance')
    gp, dp = frei(), frei()
    assert gp != dp
    # H4: module-lange Umgebung mit eigenem Patch, stets Rueckbau.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv('KS_ABO_PORT', str(dp))
        ce.vorlagen_kopieren(ziel, ROOT / 'tools/cockpit', gp)
    zeit = JETZT.isoformat()
    for q, daten in probedaten().items():
        ce.json_schreiben(ziel / 'assets/daten' / (q + '.json'), dict(schema=1,
            quelle=q, erzeugt_um=zeit, versuch_um=zeit, zustand='ok', fehler=None,
            dauer_s=0.1, daten=daten))
    ce.json_schreiben(ziel / 'assets/daten/index.json', dict(schema=1,
        sammler_lauf_um=zeit, quellen=list(ce.QUELLEN), dauer_s=1.0))
    exe = Path(os.environ['KS_COCKPIT_GLANCE_EXE'])
    with (ziel / 'glance.log').open('w', encoding='utf-8') as log:
        prozess = subprocess.Popen([str(exe), '--config', str(ziel / 'glance/glance.yml')],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            url = f'http://127.0.0.1:{gp}'
            def erreichbar():
                assert prozess.poll() is None, (ziel / 'glance.log').read_text(encoding='utf-8')
                try:
                    with urllib.request.urlopen(url, timeout=1) as r:
                        return r.status == 200
                except OSError:
                    return False
            warte_bis(erreichbar, DECKEL, "Glance startet nicht")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'])
                try:
                    yield SimpleNamespace(ziel=ziel, gp=gp, dp=dp, url=url, browser=browser)
                finally:
                    browser.close()
        finally:
            prozess.terminate()
            prozess.wait(timeout=DECKEL)


@pytest.fixture
def welt(rahmen, tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    jetzt = [JETZT]  # Dieselbe gestellte Uhr fuer Eingaben und Stand, verstellbar.
    monkeypatch.setattr(rk, '_jetzt', lambda: jetzt[0].isoformat())
    for name in lm.UMGEBUNG:
        monkeypatch.delenv(name, raising=False)
    l = liste()
    assert az.aendere(rk.ABLAGE_NAME, lambda _: deepcopy(l), lambda t: pytest.fail(t))
    echt_stand = ad.stand
    monkeypatch.setattr(ad, 'stand', lambda z, n, **kw: echt_stand(z, n, **{**kw, 'jetzt': jetzt[0]}))
    # Nur die Uhr und fremde Quellen sind gestellt; Summe, HTTP und Schreiben echt.
    p = rahmen.ziel / 'assets/daten/realkosten.json'
    huelle = json.loads(p.read_text(encoding='utf-8'))
    rq.preisteil_einsetzen(huelle['daten'], rq.preisteil(jetzt=JETZT), nachrechnen=False)
    ce.json_schreiben(p, huelle)
    dienst = ad.Dienst(rahmen.ziel, port=rahmen.dp, cockpit_port=rahmen.gp)
    thread = threading.Thread(target=dienst.serve_forever, kwargs={'poll_interval': 0.01})
    thread.start()
    # Abweichende Browser-Zone: massgeblich bleiben Berliner Buchungs-/Verlaufstage.
    ctx = rahmen.browser.new_context(viewport={'width': 1500, 'height': 1000}, locale='de-DE', timezone_id='America/Los_Angeles')
    seite = ctx.new_page()
    seite.set_default_timeout(DECKEL * 1000)
    seite.clock.install(time=JETZT)
    fehler = []
    seite.on('pageerror', lambda e: fehler.append(str(e)))
    w = SimpleNamespace(**vars(rahmen), page=seite, ctx=ctx, dienst=dienst,
        thread=thread, preise=lambda: rk.lade_preisliste(), gestoppt=False, jetzt=jetzt)
    def stopp():
        if not w.gestoppt:
            dienst.shutdown()
            thread.join(DECKEL)
            dienst.server_close()
            w.gestoppt = True
            assert not thread.is_alive()
    w.stopp = stopp
    try:
        yield w
        assert not fehler, fehler
    finally:
        ctx.close()
        stopp()


def oeffne(w, *, eingabe=True):
    w.page.goto(w.url + '/rk_zahlt-detail')
    if eingabe:
        expect(w.page.locator('[data-summe]')).to_have_text('547\u00a0€')
    else:
        expect(w.page.locator('.ae-aus')).to_contain_text('Eintragen geht gerade nicht')
    return w.page


def summe(p, wert):
    expect(p.locator('[data-summe]')).to_have_text(str(wert) + '\u00a0€')


def gespeichert(p):
    expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert')
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)


def preis(p, name, wert, ab=None):
    f = p.get_by_label(name + ', Preis im Monat', exact=True)
    f.click()
    # fill erzeugt die echte input-Aenderung; Tastatur-Test prueft Auswahl separat.
    f.fill(wert)
    if ab:
        p.get_by_label(ab, exact=True).check()
    f.press('Enter')
    gespeichert(p)


def aufladen(p, wert):
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill(wert)
    f.press('Enter')


def test_w16_vier_anliegen(welt):
    p = oeffne(welt)
    expect(p.locator('.ae-anb h3')).to_have_text(['Command Code', 'Claude', 'ChatGPT/Codex', 'opencode-go', 'Agy'])
    expect(p.locator('.ae-fehlt li').first).to_contain_text('Command Code')
    aufladen(p, '50')
    gespeichert(p)
    summe(p, 597)
    preis(p, 'Claude A', '200')
    summe(p, 660)
    p.get_by_role('button', name='Claude C beenden', exact=True).click()
    p.get_by_role('button', name='Abo beenden', exact=True).click()
    expect(p.get_by_role('button', name='Doch behalten')).to_be_visible()
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Testdienst')
    p.get_by_label('Preis im Monat', exact=True).fill('22')
    p.get_by_label('Preis im Monat', exact=True).press('Enter')
    gespeichert(p)
    summe(p, 682)
    assert any(a['anbieter'] == 'Testdienst' and a['betrag'] == 22 for a in welt.preise()['abos'])
    assert any(a['bezeichnung'] == 'Claude C' and a['bis'] == '2026-12-31' for a in welt.preise()['abos'])
    uebersicht = welt.ctx.new_page()
    uebersicht.goto(welt.url + '/uebersicht')
    expect(uebersicht.locator('#p-rk_zahlt .rk-kopf b')).to_have_text('682 €')
    expect(uebersicht.locator('#p-rk_bringt')).to_contain_text('neuer Preis wird noch eingerechnet')
    uebersicht.close()
    # Ein ueber Nacht offenes Heute-Feld darf nicht den gestrigen Tag buchen.
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    welt.jetzt[0] = datetime.fromisoformat('2026-12-21T00:30:00+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('17')
    f.press('Enter')
    summe(p, 699)
    assert welt.preise()['aufladungen'][-1]['datum'] == '2026-12-21'
    p.locator('.ae-verlauf summary').click()
    expect(p.locator('.ae-verlauf time').first).to_have_text('heute um 00:30 Uhr')


def test_w16_preis_ab_januar_steht_an_der_zeile(welt):
    p = oeffne(welt)
    preis(p, 'Claude A', '200', 'Ab Januar')
    summe(p, 547)
    expect(p.locator('.ae-anb', has_text='Claude A')).to_contain_text('ab 1. Januar 200 €')
    expect(p.get_by_label('Claude A, Preis im Monat', exact=True)).to_have_value('137')


def test_w16_zweimal_denselben_preis(welt):
    p = oeffne(welt)
    preis(p, 'Claude A', '200')
    summe(p, 610)
    preis(p, 'Claude A', '190')
    summe(p, 600)
    assert [a['betrag'] for a in welt.preise()['abos'] if a['bezeichnung'] == 'Claude A' and a['ab'] == '2026-12-01'] == [190]
    assert not any(a['betrag'] == 200 for a in welt.preise()['abos'])


def test_w16_nachfrage_nein_bucht_nicht(welt):
    p = oeffne(welt)
    aufladen(p, '50')
    summe(p, 597)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    expect(f).to_have_value('50')
    f.press('Enter')
    expect(p.get_by_role('button', name='Nein', exact=True)).to_be_visible()
    assert len(welt.preise()['aufladungen']) == 1
    p.get_by_role('button', name='Nein', exact=True).click()
    expect(p.get_by_role('button', name='Nein', exact=True)).to_have_count(0)
    summe(p, 597)
    assert len(welt.preise()['aufladungen']) == 1


def test_w16_es_gab_keine(welt):
    p = oeffne(welt)
    p.get_by_role('button', name='Es gab keine', exact=True).click()
    expect(p.locator('.ae-anb').filter(has_text='Command Code')).to_contain_text('keine im Dezember')
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_have_count(0)
    assert rk.keine_aufladung(welt.preise(), 'Command Code', (JETZT.date().replace(day=1), JETZT.date().replace(day=31)))
    assert not rk.keine_aufladung(welt.preise(), 'Command Code', (JETZT.date().replace(year=2027, month=1, day=1), JETZT.date().replace(year=2027, month=1, day=31)))
    welt.jetzt[0] = datetime.fromisoformat('2027-01-01T12:00:00+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    p.reload()
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_be_visible()
    expect(p.locator('[data-titel]')).to_have_text('Du zahlst im Januar')


def test_w16_konto_ohne_preis_als_aufgabe(welt, monkeypatch):
    p = oeffne(welt)
    aufgabe = p.locator('.ae-fehlt li').filter(has_text='Viertes Konto')
    expect(aufgabe).to_contain_text('Was kostet es?')
    f = aufgabe.locator('input')
    expect(f).to_be_visible()
    f.fill('90')
    f.press('Enter')
    gespeichert(p)
    summe(p, 637)
    expect(p.locator('.ae-fehlt li').filter(has_text='Viertes Konto')).to_have_count(0)
    assert next(a for a in welt.preise()['abos'] if a['bezeichnung'] == 'Viertes Konto')['betrag'] == 90
    # HTTP-Vertrag deklariert summe als Zahl|null: nie selbst zu 0 rechnen.
    original = ad.stand
    monkeypatch.setattr(ad, 'stand', lambda *a, **kw: {**original(*a, **kw), 'summe': None})
    p.reload()
    expect(p.locator('[data-summe]')).to_have_text('noch offen')


def test_w16_doch_behalten(welt):
    p = oeffne(welt)
    p.get_by_role('button', name='Claude C beenden', exact=True).click()
    p.get_by_role('button', name='Abo beenden', exact=True).click()
    p.get_by_role('button', name='Doch behalten', exact=True).click()
    expect(p.get_by_role('button', name='Claude C beenden', exact=True)).to_be_visible()
    assert all(a['bis'] is None for a in welt.preise()['abos'] if a['bezeichnung'] == 'Claude C')


def test_w16_rueckgaengig_mit_fremder_eingabe(welt):
    p = oeffne(welt)
    aufladen(p, '25')
    summe(p, 572)
    assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
    p.locator('#ae-meldung button').click()
    summe(p, 560)
    expect(p.locator('#ae-meldung')).to_contain_text('Zurückgenommen: Command Code')
    assert not welt.preise()['aufladungen']
    assert any(a['anbieter'] == 'Agy' and a['betrag'] == 30 for a in welt.preise()['abos'])
    preis(p, 'Claude A', '200')
    assert rk.ausfuehren(['preis', 'Claude', 'Claude A', '210', 'ab', '2026-12-01'])[0] == 0
    p.locator('#ae-meldung button').click()
    expect(p.locator('#ae-meldung')).to_contain_text('Nicht gespeichert')
    assert any(a['bezeichnung'] == 'Claude A' and a['betrag'] == 210 for a in welt.preise()['abos'])


def test_w16_tausenderpunkt_bleibt_stehen(welt):
    p = oeffne(welt)
    vor = welt.preise()
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('1.800')
    f.press('Enter')
    expect(f).to_have_value('1.800')
    expect(p.get_by_role('alert')).to_have_text('Bitte ohne Punkt: 1800 statt 1.800')
    assert welt.preise() == vor


def test_w16_dienst_aus_beim_oeffnen(welt):
    welt.stopp()
    p = oeffne(welt, eingabe=False)
    # Die bestehende Leseansicht nennt bei fehlendem Preis keine Gesamtsumme.
    # Geprueft werden die echten lesbaren Preiszeilen, nicht eine neue UI-Annahme.
    expect(p.locator('.dl-rk')).to_be_visible()
    expect(p.locator('.rk-seite')).to_contain_text('Claude A')
    expect(p.locator('.rk-seite')).to_contain_text('137 €')
    expect(p.locator('.ae')).to_have_count(0)


def test_w16_dienst_faellt_beim_tippen_aus(welt):
    p = oeffne(welt)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('77')
    p.evaluate('window.zeugnis = 6114')
    welt.stopp()
    p.clock.run_for(61000)
    expect(p.locator('.ae-aus')).to_be_visible()
    p.clock.run_for(300001)
    p.evaluate("Object.defineProperty(document, 'hidden', {configurable:true, value:true}); document.dispatchEvent(new Event('visibilitychange'))")
    p.evaluate("Object.defineProperty(document, 'hidden', {configurable:true, value:false}); document.dispatchEvent(new Event('visibilitychange'))")
    expect(f).to_have_value('77')
    assert p.evaluate('window.zeugnis') == 6114


def test_w16_lange_offen_mit_angefangener_eingabe(welt):
    p = oeffne(welt)
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Angefangen')
    p.evaluate('window.zeugnis = 6114')
    p.clock.run_for(360001)
    expect(p.get_by_label('Anbieter', exact=True)).to_have_value('Angefangen')
    assert p.evaluate('window.zeugnis') == 6114


def test_w16_andere_seiten_fragen_dienst_nie(welt):
    p = welt.page
    anfragen = []
    p.on('request', lambda r: anfragen.append(r.url) if f':{welt.dp}/' in r.url else None)
    config = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', str(welt.gp)))
    for slug in [s['slug'] for s in config['pages'] if s['slug'] != 'rk_zahlt-detail']:
        p.goto(welt.url + '/' + slug)
        expect(p.locator('body')).to_be_visible()
        p.clock.run_for(61000)
    assert anfragen == []
    # Eine fremde Herkunft bekommt auch im echten Browser weder Stand noch Wirkung.
    vor = welt.preise()
    p.goto('data:text/html,<p>Fremde Seite</p>')
    aus = p.evaluate("""async port => {
      const aus = [];
      for (const [pfad, opts] of [['/stand', {}], ['/eingabe', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({aktion:'keine',anbieter:'Command Code'})}]]) {
        try { await fetch('http://127.0.0.1:'+port+pfad, opts); aus.push('gelesen'); }
        catch(e) { aus.push('gesperrt'); }
      }
      return aus;
    }""", welt.dp)
    assert aus == ['gesperrt', 'gesperrt']
    assert welt.preise() == vor


def test_w16_tastatur_und_schmal(welt):
    p = oeffne(welt)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.focus()
    p.keyboard.type('200')
    expect(f).to_have_value('200')
    f.press('Escape')
    expect(f).to_have_value('137')
    expect(f).to_be_focused()
    f.click()
    p.keyboard.type('190')
    f.press('Enter')
    summe(p, 600)
    expect(f).to_be_focused()
    f.press('Tab')
    assert p.evaluate('document.activeElement.tagName') != 'BODY'
    p.set_viewport_size({'width': 400, 'height': 860})
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).focus()
    p.keyboard.press('Enter')
    # H2: erst mit Fokus tippen.
    expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_be_focused()
    p.keyboard.type('50')
    p.keyboard.press('Enter')
    summe(p, 650)
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    p.get_by_label('Command Code aufgeladen mit', exact=True).press('Enter')
    expect(p.get_by_role('button', name='Nein', exact=True)).to_be_focused()
    p.get_by_role('button', name='Nein', exact=True).click()
    assert len(welt.preise()['aufladungen']) == 1


def test_w16_name_mit_html_bleibt_text(welt):
    p = oeffne(welt)
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('<b>Testdienst</b>')
    p.get_by_label('Preis im Monat', exact=True).fill('12')
    p.get_by_label('Preis im Monat', exact=True).press('Enter')
    gespeichert(p)
    h = p.get_by_role('heading', name='<b>Testdienst</b>', exact=True)
    expect(h).to_be_visible()
    expect(h.locator('b')).to_have_count(0)
    summe(p, 559)


@pytest.mark.parametrize('ausgang', ['unklar', 'nicht_gespeichert', 'abgewiesen', 'netz'])
def test_w16_fehler_nach_bestaetigter_doppelzahlung(welt, monkeypatch, ausgang):
    # Nachbar: test_w16_nachfrage_nein_bucht_nicht; hier scheitert erst das Ja.
    p = oeffne(welt)
    aufladen(p, '50')
    gespeichert(p)
    aufladen(p, '50')
    ja = p.get_by_role('button', name='Ja, zweite Aufladung', exact=True)
    expect(ja).to_be_visible()
    original = rk.ausfuehren
    def fehler(*a, **kw):
        if ausgang in ('unklar', 'netz'):
            original(*a, **kw)
            raise OSError('Ausgang unbekannt')
        return (rk.ABWEISUNG if ausgang == 'abgewiesen' else rk.NICHT_GESCHRIEBEN), [], ['Nicht geschrieben: Test']
    monkeypatch.setattr(rk, 'ausfuehren', fehler)
    gelesen = []
    p.on('response', lambda r: gelesen.append(r.status) if r.url.endswith('/stand') else None)
    # Die Vorab-Lesung vor dem Senden zaehlt nicht als Nachlesen nach dem Ausgang.
    p.on('request', lambda r: gelesen.clear() if r.url.endswith('/eingabe') else None)
    if ausgang == 'netz':
        p.route('**/eingabe', lambda route: route.abort('failed'))
    ja.click()
    expect(ja).to_have_count(0)
    expect(p.get_by_role('alert')).to_contain_text('Unklar, ob gespeichert' if ausgang in ('unklar', 'netz') else 'Nicht gespeichert')
    if ausgang in ('unklar', 'netz'):
        assert gelesen, 'Unklar verlangt einen neuen Stand'
        expect(p.locator('.ae-verlauf')).to_have_attribute('open', '')
    monkeypatch.setattr(rk, 'ausfuehren', original)
    p.unroute('**/eingabe')
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    expect(f).to_have_value('50')
    vorher = len(welt.preise()['aufladungen'])
    f.press('Enter')
    expect(ja).to_be_visible()  # neuer unbestaetigter Versuch, nie drittes Buchen
    assert len(welt.preise()['aufladungen']) == vorher


@pytest.mark.parametrize('neuer_wert', ['210', '137'])
def test_w16_tippen_waehrend_des_speicherns(welt, monkeypatch, neuer_wert):
    # Nachbar: test_w16_meldung_nach_ausgang; neue Eingabe vor erster Antwort.
    p = oeffne(welt)
    erreicht, frei = threading.Event(), threading.Event()
    antwort = ad.Anfrage.antworte
    def halten(self, code, obj):
        if self.command == 'POST':
            erreicht.set()
            assert frei.wait(DECKEL), 'Antwort nicht freigegeben'
        return antwort(self, code, obj)
    monkeypatch.setattr(ad.Anfrage, 'antworte', halten)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    try:
        f.fill('200')
        f.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        f.fill(neuer_wert)
        f.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('läuft noch')
    finally:
        frei.set()
    gespeichert(p)
    expect(f).to_have_value(neuer_wert)
    assert any(a['bezeichnung'] == 'Claude A' and a['betrag'] == 200 for a in welt.preise()['abos'])
    f.press('Enter')
    summe(p, 410 + int(neuer_wert))


def test_w16_meldung_ohne_doppelten_vorsatz(welt, monkeypatch):
    # Nachbar: test_w16_rueckgaengig_mit_fremder_eingabe; hier genauer Fehlertext.
    p = oeffne(welt)
    monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **kw: (rk.ABWEISUNG, [], ['Danach wurde an derselben Stelle etwas geaendert']))
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    f.press('Enter')
    expect(p.get_by_role('alert')).to_have_text('Nicht gespeichert. Dort wurde inzwischen etwas geändert. Es wurde nichts zurückgenommen.')
    expect(f).to_have_value('200')


def test_w16_gespeichert_ohne_stand_liest_nach(welt, monkeypatch):
    # Nachbar: test_w16_meldung_nach_ausgang prueft den Meldetext, nicht ob Feld
    # und Summe danach den neuen Stand zeigen.
    p = oeffne(welt)
    echt = ad.stand
    def stand(ziel, nachzug, **kw):
        if 'jetzt' in kw:  # Nur die Antwort auf das Speichern, nicht das Lesen.
            raise OSError('erfunden: Stand nicht lesbar')
        return echt(ziel, nachzug)
    monkeypatch.setattr(ad, 'stand', stand)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    f.press('Enter')
    expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert, aber die Anzeige')
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    summe(p, 610)
    expect(f).to_have_value('200')


def test_w16_unklare_eintraege_heissen_nicht_zurueckgenommen(welt):
    # Nachbar: test_w16_rueckgaengig_mit_fremder_eingabe; alte Kennung ohne Datum.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-12-20', '25'])[0] == 0
    def alt(d):
        d['journal'][-1]['zeit'] = 'alt-1'
        d['journal'][-1]['eingabe'] = ['alt']
        d['journal'].append(deepcopy(d['journal'][-1]))
        return d
    assert az.aendere(rk.ABLAGE_NAME, alt, lambda t: pytest.fail(t))
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    expect(p.locator('[data-summe]')).to_have_text('572\u00a0€')
    p.locator('.ae-verlauf summary').click()
    expect(p.locator('.ae-verlauf')).not_to_contain_text('zurückgenommen')
    expect(p.locator('.ae-verlauf')).to_contain_text('Zeit unbekannt')
    expect(p.locator('.ae-verlauf button')).to_have_count(0)


def test_w16_angefangenes_neues_abo_bleibt(welt):
    # Nachbar: test_w16_lange_offen_mit_angefangener_eingabe; zweiter Einstieg.
    def ohne(d):
        d['abos'] = [a for a in d['abos'] if a['anbieter'] != 'Agy']
        return d
    assert az.aendere(rk.ABLAGE_NAME, ohne, lambda t: pytest.fail(t))
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Angefangen')
    p.get_by_label('Preis im Monat', exact=True).fill('22')
    p.locator('.ae-fehlt li').filter(has_text='Agy').get_by_role('button', name='Jetzt eintragen').click()
    expect(p.get_by_label('Anbieter', exact=True)).to_have_value('Angefangen')
    expect(p.get_by_label('Preis im Monat', exact=True)).to_have_value('22')


def test_w16_rechenweg_nicht_still_veraltet(welt):
    # Nachbar: test_w16_vier_anliegen; prueft den nach Speichern alten Rechenweg.
    p = oeffne(welt)
    preis(p, 'Claude A', '200')
    p.locator('.ae-alt > summary').click()
    expect(p.locator('.ae-alt')).to_contain_text('Stand vor Deiner letzten Eingabe')
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('210')
    expect(f).to_have_value('210')


@pytest.mark.parametrize('art', ['preis', 'erstpreis', 'laden', 'laden_oben', 'ende', 'neu', 'direkt'])
@pytest.mark.parametrize('ausgang', ['erfolg', 'abgewiesen', 'unklar', 'dienst_weg'])
def test_w16_meldungen_je_formzustand(welt, monkeypatch, art, ausgang):
    # Nachbar: test_w16_meldung_nach_ausgang; alle Formarten statt nur Aufladung.
    p = oeffne(welt)
    f = None
    if art == 'preis':
        f = p.get_by_label('Claude A, Preis im Monat', exact=True)
        f.fill('200')
        knopf = p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True)
    elif art == 'erstpreis':
        li = p.locator('.ae-fehlt li').filter(has_text='Viertes Konto')
        f = li.locator('input')
        f.fill('90')
        knopf = li.get_by_role('button', name='Speichern', exact=True)
    elif art in ('laden', 'laden_oben'):
        if art == 'laden_oben':
            p.locator('.ae-fehlt li').filter(has_text='Command Code').get_by_role('button', name='Jetzt eintragen').click()
        else:
            p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
        f = p.get_by_label('Command Code aufgeladen mit', exact=True)
        f.fill('25')
        knopf = p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True)
    elif art == 'ende':
        p.get_by_role('button', name='Claude C beenden', exact=True).click()
        knopf = p.get_by_role('button', name='Abo beenden', exact=True)
    elif art == 'neu':
        p.get_by_role('button', name='Neues Abo', exact=True).click()
        p.get_by_label('Anbieter', exact=True).fill('Testdienst')
        f = p.get_by_label('Preis im Monat', exact=True)
        f.fill('22')
        knopf = p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True)
    else:
        knopf = p.get_by_role('button', name='Es gab keine', exact=True)
    vorher = welt.preise()
    wert = f.input_value() if f else None
    original = rk.ausfuehren
    def schreiben(*a, **kw):
        if ausgang == 'abgewiesen':
            return rk.ABWEISUNG, [], ['Danach wurde an derselben Stelle etwas geaendert']
        ergebnis = original(*a, **kw)
        if ausgang == 'unklar':
            raise OSError('Antwort nach echtem Schreiben verloren')
        return ergebnis
    monkeypatch.setattr(rk, 'ausfuehren', schreiben)
    if ausgang == 'dienst_weg':
        welt.stopp()
    knopf.click()
    if ausgang == 'erfolg':
        gespeichert(p)
        assert welt.preise() != vorher
        expect(p.locator('.ae-alt > summary')).to_contain_text('Stand vor Deiner letzten Eingabe')
    else:
        # Ohne Verbindung ist sicher nichts gesendet; unklar nur, wenn die Anfrage draussen war.
        text = {'abgewiesen': 'Nicht gespeichert.', 'unklar': 'Unklar, ob gespeichert',
                'dienst_weg': 'Nicht gespeichert, das Eingabe-Programm läuft gerade nicht'}[ausgang]
        meldung = p.locator('.ae-fehler') if art != 'direkt' else p.locator('#ae-meldung')
        expect(meldung).to_contain_text(text)
        if ausgang == 'abgewiesen':
            assert meldung.inner_text().count('Nicht gespeichert') == 1
        if f:
            expect(f).to_have_value(wert)
        assert (welt.preise() != vorher) is (ausgang == 'unklar')
        if ausgang == 'unklar':
            expect(p.locator('.ae-verlauf')).to_have_attribute('open', '')


def hintergrund_lesen(p):
    # Nur die Netzgrenze beobachten: echte Antwort, echtes json(), echter Zeichenweg.
    # Der Zaehler wird nach dem JSON-Lesen gesetzt; wait_for_function kommt erst
    # im naechsten Browser-Task, nach uebernehmen(), wieder zum Zug.
    p.evaluate("""() => {
      window.standGelesen = false;
      const original = window.fetch;
      window.fetch = async (...args) => {
        const antwort = await original(...args);
        if (String(args[0]).endsWith('/stand')) {
          const json = antwort.json.bind(antwort);
          antwort.json = async () => {
            const daten = await json();
            window.standGelesen = true;
            return daten;
          };
          window.fetch = original;
        }
        return antwort;
      };
    }""")
    p.clock.run_for(60000)  # echter Lesetakt, keine neue Produktions-Frist
    p.wait_for_function('window.standGelesen === true')


@pytest.mark.parametrize('bedienung', ['maus', 'leertaste'])
@pytest.mark.parametrize('aktion', ['aufgeladen', 'speichern'])
def test_w16_klick_ueberlebt_neuzeichnen(welt, aktion, bedienung):
    # Nachbar: test_w16_meldungen_je_formzustand[erfolg-laden]; dort kein
    # kontrollierter Standwechsel zwischen Druecken und Loslassen.
    # Ganze Liste im Viewport: hier wird das Zeichnen isoliert, nicht Scrollen.
    welt.page.set_viewport_size({'width': 1500, 'height': 1600})
    p = oeffne(welt)
    if aktion == 'speichern':
        p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
        p.get_by_label('Command Code aufgeladen mit', exact=True).fill('50')
        b = p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True)
    else:
        b = p.get_by_role('button', name='Command Code aufgeladen', exact=True)
    # Kein Schlaf: Schrift-Laden darf das Ziel im gehaltenen Mausversuch
    # nicht unabhaengig vom hier geprueften Zeichenweg verschieben.
    p.evaluate('document.fonts.ready')
    griff = b.element_handle()
    if bedienung == 'maus':
        b.hover()
        p.mouse.down()
    else:
        b.focus()
        p.keyboard.down('Space')
    try:
        assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
        hintergrund_lesen(p)
        assert griff.evaluate('(n) => n.isConnected'), 'Gedrueckter Knopf wurde ersetzt: nativer Klick geht verloren'
    finally:
        if bedienung == 'maus':
            p.mouse.up()
        else:
            p.keyboard.up('Space')
    if aktion == 'aufgeladen':
        f = p.get_by_label('Command Code aufgeladen mit', exact=True)
        expect(f).to_be_focused()
        f.fill('50')
        f.press('Enter')
    gespeichert(p)
    summe(p, 610)
    assert len(welt.preise()['aufladungen']) == 1
    assert welt.preise()['aufladungen'][0]['betrag'] == 50


@pytest.mark.parametrize('ende', ['klick', 'aussen', 'pointercancel', 'change_fokus'])
def test_w16_neuer_stand_kommt_nach_dem_klick_an(welt, ende):
    # Nachbar: test_w16_lange_offen_mit_angefangener_eingabe; dort kein
    # neuer Stand waehrend des Drucks, kein Loslassen ausserhalb/blur-change.
    # Ganze Liste sichtbar; native Scrollbewegungen sind nicht dieser Fehler.
    welt.page.set_viewport_size({'width': 1500, 'height': 1600})
    p = oeffne(welt)
    b = p.get_by_role('button', name='Command Code aufgeladen', exact=True)
    if ende == 'change_fokus':
        f = p.get_by_label('Claude A, Preis im Monat', exact=True)
        f.fill('200')
        # Eingabebasierter Zeichenweg beim Verlassen: ein echtes change tritt
        # vor mouseup/click ein. Betraege/Radio-Wechsel benutzen denselben male().
        p.evaluate("""() => document.activeElement.addEventListener('change', () => {
          const radio = document.querySelector('.ae-form input[type=radio]');
          radio.dispatchEvent(new Event('change', {bubbles:true}));
        }, {once:true})""")
    p.evaluate('document.fonts.ready')
    griff = b.element_handle()
    b.hover()
    p.mouse.down()
    try:
        assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
        hintergrund_lesen(p)
        assert rk.ausfuehren(['preis', 'Agy', 'Abo', '40', 'ab', '2026-12-01'])[0] == 0
        hintergrund_lesen(p)
        assert griff.evaluate('(n) => n.isConnected'), 'Gedrueckter Knopf wurde ersetzt'
        summe(p, 570)  # der neue Stand steht schon waehrend des Drucks da
        if ende == 'aussen':
            p.mouse.move(1, 1)
        elif ende == 'pointercancel':
            # Nur das Ereignis: die Seite fuehrt keinen Druck-Zustand, der echte
            # Klick beim Loslassen wirkt.
            p.evaluate("document.dispatchEvent(new PointerEvent('pointercancel', {pointerId:1, bubbles:true}))")
    finally:
        p.mouse.up()
    summe(p, 570)  # letzter Stand, niemals der erste (560).
    if ende != 'aussen':
        expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_be_focused()
    else:
        expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_have_count(0)
        b.click()  # kein haengengebliebener Druck-Zustand nach Abbruch.
        expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_be_focused()
    if ende == 'change_fokus':
        expect(f).to_have_value('200')
        p.locator('.ae-form').filter(has=p.get_by_label('Ab Dezember', exact=True)).get_by_role('button', name='Speichern', exact=True).click()
        gespeichert(p)
        summe(p, 633)
    f_laden = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f_laden.fill('50')
    f_laden.press('Enter')
    gespeichert(p)
    erwartet = 683 if ende == 'change_fokus' else 620
    summe(p, erwartet)
    uebersicht = welt.ctx.new_page()
    try:
        uebersicht.goto(welt.url + '/uebersicht')
        expect(uebersicht.locator('#p-rk_zahlt .rk-kopf b')).to_have_text(str(erwartet) + ' €')
        expect(uebersicht.locator('#p-rk_bringt')).to_contain_text('neuer Preis wird noch eingerechnet')
    finally:
        uebersicht.close()


def test_w16_meldung_nach_ausgang(welt, monkeypatch):
    p = oeffne(welt)
    def kaputt(*a, **kw):
        raise OSError('Anzeige nicht lesbar')
    original = ad.uebersicht_sofort
    monkeypatch.setattr(ad, 'uebersicht_sofort', kaputt)
    aufladen(p, '25')
    expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert, aber')
    assert len(welt.preise()['aufladungen']) == 1
    assert 'Nicht gespeichert' not in p.locator('#ae-meldung').inner_text()
    # Netzwerkgrenze: Server schreibt echt, nur seine Antwort bleibt aus.
    monkeypatch.setattr(ad, 'uebersicht_sofort', original)
    posts, geschrieben, freigabe = [], threading.Event(), threading.Event()
    antwort = ad.Anfrage.antworte
    def halten(self, code, obj):
        if self.command == 'POST':
            posts.append(obj['art'])
            geschrieben.set()  # Erst NACH dem wirklichen Schreiben/Nachziehen.
            assert freigabe.wait(DECKEL), 'Test hat Antwort-Sperre nicht freigegeben'
        return antwort(self, code, obj)
    monkeypatch.setattr(ad.Anfrage, 'antworte', halten)
    try:
        aufladen(p, '31')
        warte_bis(geschrieben.is_set, DECKEL, 'Echte Buchung hat Antwortgrenze nicht erreicht')
        expect(p.locator('.ae[aria-busy]')).to_have_count(1)
        p.clock.run_for(8001)
        expect(p.locator('#ae-meldung')).to_contain_text('Unklar, ob gespeichert')
        p.clock.run_for(8001)
        assert len(posts) == 1
        assert len(welt.preise()['aufladungen']) == 2
    finally:
        freigabe.set()


def antwort_halten(monkeypatch):
    erreicht, frei_ = threading.Event(), threading.Event()
    antwort = ad.Anfrage.antworte
    def halten(self, code, obj):
        if self.command == 'POST':
            erreicht.set()
            assert frei_.wait(DECKEL), 'Antwort nicht freigegeben'
        return antwort(self, code, obj)
    monkeypatch.setattr(ad.Anfrage, 'antworte', halten)
    return erreicht, frei_


@contextmanager
def dienst_wieder(w):
    # Neuer Dienst auf demselben freien Port: neues Merkmal wie nach Neustart.
    dienst = ad.Dienst(w.ziel, port=w.dp, cockpit_port=w.gp)
    thread = threading.Thread(target=dienst.serve_forever, kwargs={'poll_interval': 0.01})
    thread.start()
    try:
        yield
    finally:
        dienst.shutdown()
        thread.join(DECKEL)
        dienst.server_close()
        assert not thread.is_alive()


def abos(w, anbieter, name='Abo'):
    return [(a['betrag'], a['ab'], a['bis']) for a in w.preise()['abos']
            if (a['anbieter'], a['bezeichnung']) == (anbieter, name)]


@pytest.mark.parametrize('art', ['preis', 'keine'])
def test_w16_antwort_stiehlt_keinen_fokus(welt, monkeypatch, art):
    # Nachbar: test_w16_tippen_waehrend_des_speicherns bleibt im selben Feld.
    p = oeffne(welt)
    erreicht, frei_ = antwort_halten(monkeypatch)
    b = p.get_by_label('Claude B, Preis im Monat', exact=True)
    try:
        if art == 'preis':
            a = p.get_by_label('Claude A, Preis im Monat', exact=True)
            a.fill('200')
            a.press('Enter')
        else:
            p.get_by_role('button', name='Es gab keine', exact=True).click()
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        b.click()
        p.keyboard.type('19')
    finally:
        frei_.set()
    gespeichert(p)
    expect(b).to_be_focused()
    p.keyboard.type('0')
    expect(b).to_have_value('190')
    if art == 'preis':
        expect(p.get_by_label('Claude A, Preis im Monat', exact=True)).to_have_value('200')


def test_w16_gleicher_betrag_anderer_beginn(welt):
    # Nachbar: test_w16_preis_ab_januar_steht_an_der_zeile nimmt einen neuen Betrag.
    assert rk.ausfuehren(['preis', 'Claude', 'Claude A', '200', 'ab', '2027-01-01'])[0] == 0
    p = oeffne(welt)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('185')
    p.get_by_label('Ab Januar', exact=True).check()
    f.fill('137')
    expect(p.get_by_label('Ab Januar', exact=True)).to_be_checked()
    f.press('Enter')
    gespeichert(p)
    januar = [b for b, ab, _ in abos(welt, 'Claude', 'Claude A') if ab and ab >= '2027-01-01']
    assert januar == [137]


def test_w16_geplantes_abo_beenden(welt):
    # Nachbar: test_w16_doch_behalten prueft nur ein laufendes Abo.
    p = oeffne(welt)
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Testdienst')
    p.get_by_label('Preis im Monat', exact=True).fill('22')
    p.get_by_label('Ab Januar', exact=True).check()
    p.get_by_label('Preis im Monat', exact=True).press('Enter')
    gespeichert(p)
    expect(p.get_by_role('button', name='Testdienst beenden', exact=True)).to_have_count(0)
    nicht = p.get_by_role('button', name='Testdienst doch nicht', exact=True)
    expect(nicht).to_have_text('Doch nicht')
    nicht.click()
    # E8c-7: „Doch nicht“ sagt ueber `absagen` ab, statt die Eingabe zurueckzunehmen.
    expect(p.locator('#ae-meldung')).to_contain_text('Abgesagt: Testdienst')
    expect(nicht).to_have_count(0)
    assert abos(welt, 'Testdienst') == []
    # Gerade begonnen: ein Ende vor dem Beginn hat seine eigene, wahre Meldung.
    assert rk.ausfuehren(['abo', 'Testdienst', 'Abo', '22', 'neu', 'ab', '2026-12-01'])[0] == 0
    p.reload()
    p.get_by_role('button', name='Testdienst beenden', exact=True).click()
    p.get_by_label('Nein, schon vorher beendet', exact=True).check()
    p.get_by_role('button', name='Abo beenden', exact=True).click()
    meldung = p.get_by_role('alert')
    expect(meldung).to_contain_text('beginnt erst am 1. Dezember')
    expect(meldung).not_to_contain_text('nicht mehr in der Liste')
    assert abos(welt, 'Testdienst') == [(22, '2026-12-01', None)]


def test_w16_preis_in_einer_luecke(welt):
    # Nachbar: test_w16_preis_ueber_eine_luecke prueft den Speicher, nicht die Vorgabe.
    def luecke(d):
        d['abos'] = [a for a in d['abos'] if a['anbieter'] != 'Agy'] + [
            dict(anbieter='Agy', bezeichnung='Abo', betrag=17, ab=None, bis='2026-12-10'),
            dict(anbieter='Agy', bezeichnung='Abo', betrag=30, ab='2027-01-05', bis=None)]
        return d
    assert az.aendere(rk.ABLAGE_NAME, luecke, lambda t: pytest.fail(t))
    p = oeffne(welt)
    f = p.get_by_label('Agy, Preis im Monat', exact=True)
    expect(f).to_have_value('30')
    f.fill('35')
    expect(p.get_by_label('Ab Beginn (5. Januar)', exact=True)).to_be_checked()
    f.press('Enter')
    gespeichert(p)
    assert abos(welt, 'Agy') == [(17, None, '2026-12-10'), (35, '2027-01-05', None)]
    summe(p, 547)


def test_w16_leerer_kontoname_wird_genannt(welt):
    # Nachbar: test_w16_tausenderpunkt_bleibt_stehen prueft nur das Betragsfeld.
    p = oeffne(welt)
    vor = welt.preise()
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Claude')
    konto = p.get_by_label('Name des Kontos', exact=True)
    konto.fill('')
    preisfeld = p.get_by_label('Preis im Monat', exact=True)
    preisfeld.fill('20')
    preisfeld.press('Enter')
    expect(p.get_by_role('alert')).to_have_text('Wie soll das Konto heißen?')
    expect(konto).to_be_focused()
    expect(konto).to_have_attribute('aria-invalid', 'true')
    expect(preisfeld).not_to_have_attribute('aria-invalid', 'true')
    assert welt.preise() == vor


def test_w16_ausfall_vor_dem_senden_ist_nicht_unklar(welt):
    # Nachbar: test_w16_meldungen_je_formzustand[dienst_weg] kehrt nicht zurueck.
    p = oeffne(welt)
    vor = welt.preise()
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    welt.stopp()
    f.press('Enter')
    expect(p.locator('.ae-fehler')).to_have_text('Nicht gespeichert, das Eingabe-Programm läuft gerade nicht')
    expect(p.locator('.ae')).not_to_contain_text('Unklar')
    expect(f).to_have_value('200')
    assert welt.preise() == vor
    with dienst_wieder(welt):
        f.press('Enter')  # genau ein Enter nach der Rueckkehr
        gespeichert(p)
        summe(p, 610)


def test_w16_ungespeichertes_feld_ist_erkennbar(welt, monkeypatch):
    # Nachbar: test_w16_lange_offen_mit_angefangener_eingabe prueft nur den Wert.
    p = oeffne(welt)
    a = p.get_by_label('Claude A, Preis im Monat', exact=True)
    b = p.get_by_label('Claude B, Preis im Monat', exact=True)
    offen = p.locator('.ae-form').filter(has_text='noch nicht gespeichert')
    a.fill('200')
    expect(offen).to_have_count(1)
    b.click()
    b.fill('190')
    b.press('Enter')
    gespeichert(p)
    expect(offen).to_have_count(1)
    expect(a).to_have_value('200')
    assert abos(welt, 'Claude', 'Claude A') == [(137, None, None)]
    # Zweites Enter waehrend des Speicherns: der Hinweis ueberlebt die Antwort.
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        a.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        b.fill('195')
        b.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('läuft noch')
    finally:
        frei_.set()
    gespeichert(p)
    expect(p.locator('#ae-meldung')).to_contain_text('noch nicht gespeichert')
    expect(offen).to_have_count(1)


def test_w16_fokus_nach_knopf_bleibt_nah(welt):
    # Nachbar: test_w16_tastatur_und_schmal prueft nur Speichern im selben Feld.
    p = oeffne(welt)
    p.get_by_role('button', name='Claude C beenden', exact=True).click()
    p.get_by_role('button', name='Abo beenden', exact=True).click()
    expect(p.get_by_role('button', name='Doch behalten', exact=True)).to_be_focused()
    preis(p, 'Claude A', '200')
    p.locator('#ae-meldung button').click()
    summe(p, 547)
    expect(p.get_by_label('Claude A, Preis im Monat', exact=True)).to_be_focused()
    p.locator('.ae-fehlt li').filter(has_text='Command Code').get_by_role('button', name='Jetzt eintragen').click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('25')
    f.press('Enter')
    summe(p, 572)
    expect(p.get_by_role('button', name='Command Code aufgeladen', exact=True)).to_be_focused()
    p.locator('.ae-verlauf summary').click()
    p.locator('.ae-verlauf button').first.click()
    summe(p, 547)
    expect(p.locator('.ae-verlauf button').first).to_be_focused()
    p.get_by_role('button', name='Es gab keine', exact=True).click()
    expect(p.get_by_role('button', name='Command Code aufgeladen', exact=True)).to_be_focused()


@pytest.mark.parametrize('breite', [1500, 400])
def test_w16_hinweis_dienst_aus_steht_oben(welt, breite):
    # Nachbar: test_w16_dienst_aus_beim_oeffnen prueft nur, dass die Seite lesbar ist.
    welt.page.set_viewport_size({'width': breite, 'height': 860})
    welt.stopp()
    p = oeffne(welt, eingabe=False)
    expect(p.locator('#page-content .dl-rk')).to_be_visible()
    hinweis = p.locator('.ae-aus').bounding_box()
    navigation = p.locator('.dk-navigation').bounding_box()
    inhalt = p.locator('.rk-seite').bounding_box()
    assert navigation['y'] + navigation['height'] <= hinweis['y'] + 1
    assert hinweis['y'] + hinweis['height'] <= inhalt['y'] + 1
    assert hinweis['y'] + hinweis['height'] <= 860
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')


@pytest.mark.parametrize('fall', ['aufladung', 'ende', 'erstpreis', 'enter_gehalten', 'keine'])
def test_w16_doppelklick_speichert_einmal(welt, monkeypatch, fall):
    # Nachbar: test_w16_nachfrage_nein_bucht_nicht speichert zweimal nacheinander;
    # hier kommt die Antwort, waehrend der zweite Druck noch anliegt.
    welt.page.set_viewport_size({'width': 1500, 'height': 1600})
    p = oeffne(welt)
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    if fall == 'ende':
        p.get_by_role('button', name='Claude C beenden', exact=True).click()
        p.get_by_label('Nein, schon vorher beendet', exact=True).check()
        b = p.get_by_role('button', name='Abo beenden', exact=True)
    elif fall == 'erstpreis':
        aufgabe = p.locator('.ae-fehlt li').filter(has_text='Viertes Konto')
        aufgabe.locator('input').fill('90')
        b = aufgabe.get_by_role('button', name='Speichern', exact=True)
    elif fall == 'keine':
        b = p.get_by_role('button', name='Es gab keine', exact=True)
    else:
        p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
        p.get_by_label('Command Code aufgeladen mit', exact=True).fill('50')
        p.get_by_label('Gestern', exact=True).check()
        b = p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True)
    p.evaluate('document.fonts.ready')
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        if fall == 'enter_gehalten':
            b.focus()
            p.keyboard.down('Enter')
        else:
            b.click()
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        if fall == 'keine':
            # Die Aufgabe verschwindet mit der Antwort: Der zweite Klick faellt davor.
            b.click()
        elif fall != 'enter_gehalten':
            b.hover()
            p.mouse.down()
    finally:
        frei_.set()
    gespeichert(p)
    if fall == 'enter_gehalten':
        p.keyboard.down('Enter')  # Tastenwiederholung auf demselben Knopf.
        p.keyboard.up('Enter')
    elif fall != 'keine':
        p.mouse.up()
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    assert len(posts) == 1, posts
    expect(p.locator('#ae-meldung')).not_to_contain_text('zweite Eingabe')
    if fall == 'ende':
        assert [a['bis'] for a in welt.preise()['abos'] if a['bezeichnung'] == 'Claude C'] == ['2026-11-30']
    elif fall == 'erstpreis':
        expect(p.locator('.ae-fehlt li').filter(has_text='Viertes Konto')).to_have_count(0)
    elif fall == 'keine':
        assert welt.preise()['keine_aufladung'] == [dict(anbieter='Command Code', monat='2026-12')]
    else:
        assert [(a['betrag'], a['datum']) for a in welt.preise()['aufladungen']] == [(50, '2026-12-19')]


def test_e8c9_hinweis_auf_der_seite(welt):
    # Nachbar: test_w16_konto_ohne_preis_als_aufgabe; hier erklaert ein beendetes Abo die Kontenzahl.
    def beendet(d):
        d['abos'] = [a for a in d['abos'] if a['bezeichnung'] != 'Viertes Konto']
        d['abos'].append(dict(anbieter='Claude', bezeichnung='Claude D', betrag=137, ab=None, bis='2026-11-30'))
        return d
    assert az.aendere(rk.ABLAGE_NAME, beendet, lambda t: pytest.fail(t))
    pfad = welt.ziel / 'assets/daten/realkosten.json'
    vorher = json.loads(pfad.read_text(encoding='utf-8'))
    huelle = deepcopy(vorher)
    huelle['daten']['konten_orca'] = 4
    ce.json_schreiben(pfad, huelle)
    try:
        p = oeffne(welt)
        stand = p.locator('.ae-a-oben .ae-stand')
        expect(stand).to_contain_text('4 Claude-Konten in Orca, 3 Abos laufen. Nicht laufend: „Claude D“ '
                                      '(beendet am 30. November). Ist doch ein Konto neu, trag es über „Neues Abo“ ein.')
        expect(stand).not_to_contain_text('Alles eingetragen.')
        expect(p.locator('.ae')).not_to_contain_text('Was kostet das fehlende')
    finally:
        ce.json_schreiben(pfad, vorher)  # Die Datei gilt fuer das ganze Modul.


def test_e8c9_anderer_knopf_bleibt_gemeldet(welt, monkeypatch):
    # Nachbar: test_w16_ungespeichertes_feld_ist_erkennbar; hier zwei Knoepfe ohne eigenes Feld.
    # Absicherung: schon vor E8c-9 gruen, faengt ein Verschlucken jeder zweiten Eingabe.
    p = oeffne(welt)
    p.get_by_role('button', name='Claude C beenden', exact=True).click()
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        p.get_by_role('button', name='Es gab keine', exact=True).click()
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        p.get_by_role('button', name='Abo beenden', exact=True).click()
        expect(p.locator('#ae-meldung')).to_contain_text('läuft noch')
    finally:
        frei_.set()
    gespeichert(p)
    expect(p.locator('#ae-meldung')).to_contain_text('Deine zweite Eingabe ist noch nicht gespeichert')


def test_e8c9_gleicher_klick_laesst_vormerkung(welt, monkeypatch):
    # Nachbar: test_w16_ungespeichertes_feld_ist_erkennbar drueckt den ersten Auftrag nicht nochmals.
    p = oeffne(welt)
    a = p.get_by_label('Claude A, Preis im Monat', exact=True)
    b = p.get_by_label('Claude B, Preis im Monat', exact=True)
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        a.fill('200')
        a.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        b.fill('195')
        b.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('läuft noch')
        a.press('Enter')
    finally:
        frei_.set()
    gespeichert(p)
    expect(p.locator('#ae-meldung')).to_contain_text('Deine zweite Eingabe ist noch nicht gespeichert')
    expect(b).to_have_value('195')
    assert len(posts) == 1, posts


def test_e8c9_doppelklick_mit_merkmal_wiederholung(welt, monkeypatch):
    # Nachbar: test_w16_doppelklick_speichert_einmal; hier wird der erste Versuch abgewiesen und wiederholt.
    p = oeffne(welt)
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    erreicht, frei_ = antwort_halten(monkeypatch)
    annehmen, neustart = ad.Anfrage.do_POST, []
    def neu_gestartet(self):
        if not neustart:  # Zwischen Lesen und Senden neu gestartet: anderes Merkmal.
            neustart.append(True)
            self.server.merkmal += 'neu'
        return annehmen(self)
    monkeypatch.setattr(ad.Anfrage, 'do_POST', neu_gestartet)
    b = p.get_by_role('button', name='Es gab keine', exact=True)
    try:
        b.click()
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        b.click()
    finally:
        frei_.set()
    gespeichert(p)
    expect(p.locator('#ae-meldung')).not_to_contain_text('zweite Eingabe')
    assert len(posts) == 2, posts  # Abgewiesener Versuch und genau eine Wiederholung.
    assert welt.preise()['keine_aufladung'] == [dict(anbieter='Command Code', monat='2026-12')]


@pytest.mark.parametrize('ausgang', ['gespeichert', 'fehler', 'hoch', 'doppelt'])
def test_e8c9_laeuft_noch_bleibt_nicht_stehen(welt, monkeypatch, ausgang):
    # Nachbar: test_w16_doppelklick_speichert_einmal; hier zaehlt die Antwort auf den
    # zweiten Druck und dass sie das Ende nicht ueberlebt. W13 Beispiel 60.
    p = oeffne(welt)
    if ausgang == 'doppelt':
        aufladen(p, '29')
        gespeichert(p)
    elif ausgang == 'fehler':
        monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **kw: (rk.ABWEISUNG, [], ['Nicht geschrieben: Test']))
    elif ausgang == 'hoch':
        monkeypatch.setattr(ad, 'RUECKFRAGE_AB_EUR', 17)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('29')
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    erreicht, frei_ = antwort_halten(monkeypatch)
    meldung = p.locator('#ae-meldung')
    try:
        f.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        f.press('Enter')
        expect(meldung).to_contain_text('Speichern läuft noch.')
    finally:
        frei_.set()
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    # Sofort geprueft: ein wartendes expect saehe die Meldung auch von selbst verschwinden.
    assert not p.locator('#ae-meldung', has_text='Speichern läuft noch.').is_visible()
    expect(p.locator('#ae-ansage')).not_to_contain_text('Speichern läuft noch.')
    if ausgang == 'gespeichert':
        expect(meldung).to_contain_text('Gespeichert')
        expect(meldung).not_to_contain_text('zweite Eingabe')
    elif ausgang == 'fehler':
        expect(p.get_by_role('alert')).to_contain_text('Nicht gespeichert')
    else:
        ja = 'Ja, zweite Aufladung' if ausgang == 'doppelt' else 'Ja, stimmt'
        expect(p.get_by_role('button', name=ja, exact=True)).to_be_visible()
    assert len(posts) == 1, posts


def test_e8c9_zweites_formular_ist_kein_doppelklick(welt, monkeypatch):
    # Nachbar: test_e8c9_anderer_knopf_bleibt_gemeldet; hier ist der Inhalt beider Auftraege gleich.
    p = oeffne(welt)
    p.locator('.ae-fehlt li').filter(has_text='Command Code').get_by_role('button', name='Jetzt eintragen').click()
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    felder = p.get_by_label('Command Code aufgeladen mit', exact=True)
    expect(felder).to_have_count(2)
    felder.nth(0).fill('29')
    felder.nth(1).fill('29')
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        felder.nth(0).press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        felder.nth(1).press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('Deine neue Eingabe bleibt stehen')
    finally:
        frei_.set()
    gespeichert(p)
    expect(p.locator('#ae-meldung')).to_contain_text('Deine zweite Eingabe ist noch nicht gespeichert')
    assert len(posts) == 1, posts


@pytest.mark.parametrize('ausgang', ['fehler', 'hoch', 'doppelt'])
def test_e8c9_warnung_bleibt_bei_abgelehnter_eingabe(welt, monkeypatch, ausgang):
    # Nachbar: test_e8c9_gleicher_klick_laesst_vormerkung endet mit Erfolg; hier mit
    # Feldfehler oder Rueckfrage. W13 Beispiel 61.
    p = oeffne(welt)
    abweisen, echt_ausfuehren, grenze = [False], rk.ausfuehren, ad.RUECKFRAGE_AB_EUR
    if ausgang == 'doppelt':
        aufladen(p, '29')
        gespeichert(p)
    elif ausgang == 'fehler':
        abweisen[0] = True
        monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **kw: (rk.ABWEISUNG, [], ['Nicht geschrieben: Test'])
                            if abweisen[0] else echt_ausfuehren(*a, **kw))
    else:
        monkeypatch.setattr(ad, 'RUECKFRAGE_AB_EUR', 17)
    p.get_by_role('button', name='Claude C beenden', exact=True).click()
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('29')
    erreicht, frei_ = antwort_halten(monkeypatch)
    meldung = p.locator('#ae-meldung')
    try:
        f.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        p.get_by_role('button', name='Abo beenden', exact=True).click()
        expect(meldung).to_contain_text('Deine neue Eingabe bleibt stehen')
        f.press('Enter')
        expect(meldung).to_contain_text('Deine neue Eingabe bleibt stehen')
    finally:
        frei_.set()
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    if ausgang == 'fehler':
        expect(p.get_by_role('alert')).to_contain_text('Nicht gespeichert')
    else:
        ja = 'Ja, zweite Aufladung' if ausgang == 'doppelt' else 'Ja, stimmt'
        expect(p.get_by_role('button', name=ja, exact=True)).to_be_visible()
    expect(meldung).to_contain_text('Deine zweite Eingabe ist noch nicht gespeichert')
    # Die Vormerkung ist verbraucht: Die naechste, fremde Meldung traegt sie nicht.
    abweisen[0] = False
    monkeypatch.setattr(ad, 'RUECKFRAGE_AB_EUR', grenze)
    preis(p, 'Claude A', '200')
    expect(meldung).not_to_contain_text('zweite Eingabe')


@pytest.mark.parametrize('bedienung', ['maus', 'leertaste'])
@pytest.mark.parametrize('ziel', ['gestern', 'haken'])
def test_w16_auswahl_ueberlebt_neuzeichnen(welt, ziel, bedienung):
    # Nachbar: test_w16_klick_ueberlebt_neuzeichnen prueft nur Knoepfe; bei
    # Auswahlfeld und Haekchen kommt nach dem click noch change.
    welt.page.set_viewport_size({'width': 1500, 'height': 1600})
    p = oeffne(welt)
    if ziel == 'gestern':
        p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
        p.get_by_label('Command Code aufgeladen mit', exact=True).fill('50')
        # Das Radiofeld liegt unsichtbar ueber seinem Chip und nimmt den Druck an.
        feld_ = flaeche = p.get_by_label('Gestern', exact=True)
    else:
        p.get_by_role('button', name='Neues Abo', exact=True).click()
        p.get_by_label('Anbieter', exact=True).fill('Testdienst')
        p.get_by_label('Preis im Monat', exact=True).fill('22')
        feld_ = p.get_by_label('Dort lade ich auch Guthaben auf', exact=True)
        flaeche = p.get_by_text('Dort lade ich auch Guthaben auf')
    p.evaluate('document.fonts.ready')
    if bedienung == 'maus':
        flaeche.hover()
        p.mouse.down()
    else:
        feld_.focus()
        p.keyboard.down('Space')
    try:
        assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
        hintergrund_lesen(p)
    finally:
        if bedienung == 'maus':
            p.mouse.up()
        else:
            p.keyboard.up('Space')
    summe(p, 560)  # der neue Stand ist gezeichnet
    expect(feld_).to_be_checked()
    p.locator('.ae-form').get_by_role('button', name='Speichern', exact=True).click()
    gespeichert(p)
    if ziel == 'gestern':
        assert [(a['betrag'], a['datum']) for a in welt.preise()['aufladungen']] == [(50, '2026-12-19')]
    else:
        assert 'Testdienst' in welt.preise()['aufladbar']


@pytest.mark.parametrize('ende', ['pointerup', 'contextmenu'])
def test_w16_langer_druck_sperrt_nicht(welt, ende):
    # Nachbar: test_w16_neuer_stand_kommt_nach_dem_klick_an; dort folgt immer
    # ein click. Edge erzeugt kopflos keinen echten Langdruck: dessen Folge
    # (Finger ab, aber kein click) wird an der Pointer-Grenze gestellt.
    p = oeffne(welt)
    p.evaluate("""(ende) => {
      const ziel = document.querySelector('.ae h2');
      for (const art of ['pointerdown', ende]) ziel.dispatchEvent(new PointerEvent(art,
        {pointerId: 77, pointerType: 'touch', button: 0, bubbles: true}));
    }""", ende)
    assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
    hintergrund_lesen(p)
    summe(p, 560)  # neuer Stand kommt ohne folgenden click an
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_be_visible()


def kennungen(p):
    return p.evaluate("[...document.querySelectorAll('.ae [data-k], .ae [data-act]')].map(n => n.id)")


def test_w16_knoten_bleiben_beim_zeichnen(welt):
    # Nachbar: test_w16_klick_ueberlebt_neuzeichnen prueft einen gedrueckten
    # Knopf; hier bleiben alle Elemente samt Auswahl, Haekchen und Cursor.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-12-18', '15'])[0] == 0
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    expect(p.locator('[data-summe]')).to_have_text('562\u00a0€')
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    p.get_by_label('Gestern', exact=True).check()
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Testdienst')
    p.get_by_label('Dort lade ich auch Guthaben auf', exact=True).check()
    p.locator('.ae-verlauf summary').click()
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('1234')
    f.evaluate("n => n.setSelectionRange(1, 3, 'backward')")
    ids = kennungen(p)
    assert all(ids) and len(set(ids)) == len(ids), ids
    griffe = p.query_selector_all('.ae [data-k], .ae [data-act]')
    assert rk.ausfuehren(['preis', 'Agy', 'Abo', '30', 'ab', '2026-12-01'])[0] == 0
    hintergrund_lesen(p)
    summe(p, 575)
    weg = [g.evaluate('n => n.outerHTML') for g in griffe if not g.evaluate('n => n.isConnected')]
    assert not weg, weg
    assert f.evaluate('n => [document.activeElement === n, n.value, n.selectionStart, n.selectionEnd, n.selectionDirection]') == [True, '1234', 1, 3, 'backward']
    expect(p.get_by_label('Gestern', exact=True)).to_be_checked()
    expect(p.get_by_label('Dort lade ich auch Guthaben auf', exact=True)).to_be_checked()
    expect(p.get_by_label('Anbieter', exact=True)).to_have_value('Testdienst')
    expect(p.locator('.ae-verlauf')).to_have_attribute('open', '')


def test_w16_tipp_auf_touch_ueberlebt_neuen_stand(welt):
    # Nachbar: test_w16_auswahl_ueberlebt_neuzeichnen haelt Maus/Leertaste;
    # hier echter Touch-Kontext: Finger auf, neuer Stand, Finger ab.
    ctx = welt.browser.new_context(viewport={'width': 1500, 'height': 1600}, has_touch=True,
                                   locale='de-DE', timezone_id='America/Los_Angeles')
    try:
        p = ctx.new_page()
        p.set_default_timeout(DECKEL * 1000)
        p.clock.install(time=JETZT)
        fehler = []
        p.on('pageerror', lambda e: fehler.append(str(e)))
        p.goto(welt.url + '/rk_zahlt-detail')
        summe(p, 547)
        finger = ctx.new_cdp_session(p)
        def tippen(ziel, agy, erwartet):
            p.evaluate('document.fonts.ready')
            ziel.scroll_into_view_if_needed()
            griff = ziel.element_handle()
            r = ziel.bounding_box()
            punkt = dict(x=r['x'] + r['width'] / 2, y=r['y'] + r['height'] / 2)
            finger.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [punkt]})
            try:
                assert rk.ausfuehren(['preis', 'Agy', 'Abo', agy, 'ab', '2026-12-01'])[0] == 0
                hintergrund_lesen(p)
            finally:
                finger.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            summe(p, erwartet)
            return griff
        knopf = tippen(p.get_by_role('button', name='Command Code aufgeladen', exact=True), '30', 560)
        f = p.get_by_label('Command Code aufgeladen mit', exact=True)
        expect(f).to_be_visible()
        assert knopf.evaluate('n => n.isConnected'), 'Getippter Knopf wurde ersetzt'
        f.fill('50')
        chip = tippen(p.get_by_label('Gestern', exact=True), '40', 570)
        expect(p.get_by_label('Gestern', exact=True)).to_be_checked()
        assert chip.evaluate('n => n.isConnected'), 'Getippte Auswahl wurde ersetzt'
        expect(f).to_have_value('50')
        f.press('Enter')
        gespeichert(p)
        assert [(a['betrag'], a['datum']) for a in welt.preise()['aufladungen']] == [(50, '2026-12-19')]
        assert not fehler, fehler
    finally:
        ctx.close()


def test_w16_unklar_sperrt_bis_neuer_stand_da_ist(welt, monkeypatch):
    # Nachbar: test_w16_fehler_nach_bestaetigter_doppelzahlung[unklar]; dort
    # gelingt das Nachlesen sofort. Hier haengt es und scheitert dann.
    p = oeffne(welt)
    original = rk.ausfuehren
    def unklar(*a, **kw):
        original(*a, **kw)
        raise OSError('Antwort nach echtem Schreiben verloren')
    monkeypatch.setattr(rk, 'ausfuehren', unklar)
    posts, gehalten = [], []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    def stand_halten(route):
        # Nur das erste Lesen NACH dem Schreiben wird festgehalten.
        if posts and not gehalten:
            gehalten.append(route)
        else:
            route.continue_()
    p.route('**/stand', stand_halten)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('50')
    with p.expect_request(lambda r: r.url.endswith('/stand') and bool(posts)):
        f.press('Enter')
    monkeypatch.setattr(rk, 'ausfuehren', original)
    expect(p.locator('.ae[aria-busy]')).to_have_count(1)
    assert len(gehalten) == 1
    lesungen = []
    p.on('request', lambda r: lesungen.append(r.url) if r.url.endswith('/stand') else None)
    # Sichtbarwerden darf das laufende Nachlesen nicht durch ein neues ersetzen.
    p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    f.press('Enter')
    expect(p.locator('#ae-meldung')).to_contain_text('läuft noch')
    assert (len(posts), lesungen) == (1, [])
    gehalten[0].abort()
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    expect(p.locator('.ae-aus')).to_contain_text('Speichern ist gesperrt')
    f.press('Enter')
    expect(p.locator('#ae-meldung')).to_contain_text('Speichern ist gesperrt')
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    assert len(posts) == 1, posts
    p.clock.run_for(60000)  # der Takt liest wieder einen Stand
    expect(p.locator('.ae-aus')).to_have_count(0)
    f.press('Enter')
    expect(p.get_by_role('button', name='Ja, zweite Aufladung', exact=True)).to_be_visible()
    assert len(posts) == 2
    assert len(welt.preise()['aufladungen']) == 1


def test_w16_auswahl_in_gespeichertem_formular(welt, monkeypatch):
    # Nachbar: test_w16_doppelklick_speichert_einmal haelt einen Knopf; hier
    # eine Auswahl, deren Formular waehrend des Drueckens gespeichert wird.
    welt.page.set_viewport_size({'width': 1500, 'height': 1600})
    p = oeffne(welt)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('50')
    p.evaluate('document.fonts.ready')
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        f.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        p.get_by_label('Gestern', exact=True).hover()
        p.mouse.down()
    finally:
        frei_.set()
    gespeichert(p)
    p.mouse.up()
    summe(p, 597)  # Rundreise zur Seite: change waere jetzt gelaufen.
    assert [(a['betrag'], a['datum']) for a in welt.preise()['aufladungen']] == [(50, '2026-12-20')]
    # pageerror prueft die Fixture beim Abbau.


def test_w16_formular_ohne_zeile_bleibt_nicht_unsichtbar(welt):
    # Nachbar: test_w16_angefangenes_neues_abo_bleibt; hier verschwindet die Zeile.
    assert rk.ausfuehren(['abo', 'Testdienst', 'Abo', '22', 'neu', 'ab', '2027-01-01'])[0] == 0
    p = oeffne(welt)
    assert rk.ausfuehren(['abo', 'Probedienst', 'Abo', '22', 'neu', 'ab', '2026-12-01'])[0] == 0
    p.clock.run_for(61000)
    summe(p, 569)
    # Nur geoeffnet, nichts getippt: das Formular faellt mit der Zeile weg.
    p.get_by_role('button', name='Probedienst beenden', exact=True).click()
    p.locator('.ae-verlauf summary').click()
    p.locator('.ae-verlauf li', has_text='Probedienst').get_by_role('button', name='Rückgängig').click()
    expect(p.get_by_label('Probedienst, Preis im Monat', exact=True)).to_have_count(0)
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    expect(p.locator('.ae-form')).to_have_count(0)
    # Getippt: bleibt sichtbar und sagt, warum.
    p.get_by_label('Testdienst, Preis im Monat', exact=True).fill('33')
    p.get_by_role('button', name='Testdienst doch nicht', exact=True).click()
    rest = p.locator('.ae-form', has_text='Dieses Abo gibt es nicht mehr')
    expect(rest).to_be_visible()
    feld = rest.get_by_label('Testdienst, getippter Betrag', exact=True)
    expect(feld).to_have_value('33')
    vor = welt.preise()
    feld.press('Enter')
    rest.get_by_role('button', name='Verwerfen', exact=True).click()
    expect(p.locator('.ae-form')).to_have_count(0)
    assert welt.preise() == vor
    # Ohne Formular und ohne Dienst ist die Seite wieder frei zum Neuladen.
    welt.stopp()
    p.clock.run_for(61000)
    expect(p.locator('html[data-abo-eingabe]')).to_have_count(0)


def test_w16_ausblick_mit_leerzeichen(welt):
    p = oeffne(welt)
    preis(p, 'Claude A', '200', 'Ab Januar')
    expect(p.locator('.ae-a-oben .ae-stand')).to_contain_text('Abos ab Januar: 610\u00a0€ statt 547\u00a0€')


def test_w16_gespeichert_auch_wenn_nachlesen_scheitert(welt, monkeypatch):
    # Nachbar: test_w16_gespeichert_ohne_stand_liest_nach; dort gelingt das Nachlesen.
    p = oeffne(welt)
    echt = ad.stand
    def stand(ziel, nachzug, **kw):
        if 'jetzt' in kw:  # Nur die Antwort auf das Speichern, nicht das Lesen.
            raise OSError('erfunden: Stand nicht lesbar')
        return echt(ziel, nachzug)
    monkeypatch.setattr(ad, 'stand', stand)
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    def nur_vorher(route):
        # Das Lesen vor dem Senden gelingt, jedes Lesen danach scheitert.
        route.abort() if posts else route.continue_()
    p.route('**/stand', nur_vorher)
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    f.press('Enter')
    expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert, aber die Anzeige')
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    oben = p.locator('.ae-a-oben .ae-stand')
    expect(oben).to_contain_text('letzte Stand')
    expect(f).to_have_value('200')
    summe(p, 547)
    f.press('Enter')
    expect(p.locator('#ae-meldung')).to_contain_text('Speichern ist gesperrt')
    assert len(posts) == 1
    p.unroute('**/stand')
    p.clock.run_for(60000)  # der Takt liest wieder einen Stand
    summe(p, 610)
    expect(f).to_have_value('200')
    expect(oben).not_to_contain_text('letzte Stand')
    # Ohne Preisfeld (Aufladung): der bestaetigte Betrag steht beim letzten Stand.
    posts.clear()
    p.route('**/stand', nur_vorher)
    aufladen(p, '50')
    expect(oben).to_contain_text('letzte Stand')
    expect(oben).to_contain_text('50\u00a0€')


def test_w16_summenwechsel_nach_nachlesen_sichtbar(welt, monkeypatch):
    # Nachbar: test_w16_gespeichert_auch_wenn_nachlesen_scheitert; dort nur die
    # neue Summe, nicht die angezeigte Aenderung.
    p = oeffne(welt)
    echt = ad.stand
    def stand(ziel, nachzug, **kw):
        if 'jetzt' in kw:  # Nur die Antwort auf das Speichern, nicht das Lesen.
            raise OSError('erfunden: Stand nicht lesbar')
        return echt(ziel, nachzug)
    monkeypatch.setattr(ad, 'stand', stand)
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    p.route('**/stand', lambda route: route.abort() if posts else route.continue_())
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    f.press('Enter')
    expect(p.locator('.ae-a-oben .ae-stand')).to_contain_text('letzte Stand')
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    p.unroute('**/stand')
    p.clock.run_for(60000)  # der Takt liest wieder einen Stand
    summe(p, 610)
    expect(p.locator('[data-delta]')).to_have_text('+63\u00a0€')


def test_w16_hinweis_passt_zum_formular(welt):
    # Nachbar: test_w16_zweiter_klick_verwirft_getipptes_nicht; dort nur
    # „bleibt stehen“, nicht wovon der Satz spricht.
    p = oeffne(welt)
    hinweis = p.locator('#ae-meldung > span')
    auf = p.get_by_role('button', name='Command Code aufgeladen', exact=True)
    auf.click()
    p.get_by_label('Command Code aufgeladen mit', exact=True).fill('55')
    auf.click()
    expect(hinweis).to_contain_text('Deine angefangene Aufladung bleibt stehen')
    ende = p.get_by_role('button', name='Claude A beenden', exact=True)
    ende.click()
    form = p.locator('.ae-form', has_text='noch bezahlt')
    form.get_by_label('Anderer Tag', exact=True).check()
    form.get_by_label('Tag', exact=True).fill('2026-12-10')
    ende.click()
    expect(hinweis).to_contain_text('Deine Eingabe zum Ende bleibt stehen')
    neu = p.get_by_role('button', name='Neues Abo', exact=True)
    neu.click()
    p.get_by_label('Anbieter', exact=True).fill('Angefangen')
    neu.click()
    expect(hinweis).to_contain_text('Dein angefangenes Abo bleibt stehen')


def test_w16_gespeichert_ohne_stand_zeigt_das_gesendete(welt, monkeypatch):
    # Nachbar: test_w16_gespeichert_auch_wenn_nachlesen_scheitert; dort nur das
    # laufende Abo, nicht ein geplantes oder ein frueherer Abschnitt.
    d = welt.preise()
    d['abos'] = [a for a in d['abos'] if a['bezeichnung'] != 'Claude B']
    d['abos'] += [dict(anbieter='Claude', bezeichnung=n, betrag=b, ab=ab, bis=bis) for n, b, ab, bis in [
        ('Claude B', None, None, '2026-12-09'), ('Claude B', 137, '2026-12-10', None),
        ('Claude D', 50, '2027-01-01', None)]]
    assert az.aendere(rk.ABLAGE_NAME, lambda _: d, lambda t: pytest.fail(t))
    echt = ad.stand
    def stand(ziel, nachzug, **kw):
        if 'jetzt' in kw:  # Nur die Antwort auf das Speichern, nicht das Lesen.
            raise OSError('erfunden: Stand nicht lesbar')
        return echt(ziel, nachzug)
    monkeypatch.setattr(ad, 'stand', stand)
    p = welt.page
    posts = []
    p.on('request', lambda r: posts.append(r.url) if r.method == 'POST' else None)
    def nur_vorher(route):
        route.abort() if posts else route.continue_()
    p.goto(welt.url + '/rk_zahlt-detail')
    summe_feld, oben = p.locator('[data-summe]'), p.locator('.ae-a-oben .ae-stand')
    expect(summe_feld).to_contain_text('€')
    geplant = p.get_by_label('Claude D, Preis im Monat', exact=True)
    frueher = p.locator('.ae-fehlt').get_by_label(re.compile('^Claude B: Was kostet es'))
    zeile = p.get_by_label('Claude B, Preis im Monat', exact=True)

    def gesperrt(f, wert):
        expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert, aber die Anzeige')
        expect(p.locator('.ae[aria-busy]')).to_have_count(0)
        expect(oben).to_contain_text('letzte Stand')
        expect(f).to_have_value(wert)
        expect(f).not_to_be_editable()
        expect(p.locator('.ae-gespeichert')).to_have_count(1)
        expect(p.locator('.ae-ungespeichert')).to_have_count(0)
        f.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('Speichern ist gesperrt')
        f.press('Escape')
        expect(f).to_have_value(wert)
        assert len(posts) == 1

    def neuer_stand():
        p.unroute('**/stand')
        p.clock.run_for(60000)  # der Takt liest wieder einen Stand
        expect(oben).not_to_contain_text('letzte Stand')
        expect(p.locator('.ae-gespeichert')).to_have_count(0)
        posts.clear()

    vorher = summe_feld.inner_text()
    p.route('**/stand', nur_vorher)
    geplant.fill('60')
    geplant.press('Enter')
    gesperrt(geplant, '60')
    expect(summe_feld).to_have_text(vorher)
    neuer_stand()
    expect(geplant).to_have_value('60')
    expect(geplant).to_be_editable()

    p.route('**/stand', nur_vorher)
    frueher.fill('170')
    frueher.press('Enter')
    gesperrt(frueher, '170')
    expect(zeile).to_have_value('137')  # Der laufende Abschnitt behaelt seinen Preis.
    expect(summe_feld).to_have_text(vorher)
    neuer_stand()
    expect(frueher).to_have_count(0)
    expect(zeile).to_have_value('137')


def test_w16_hoher_betrag_nein_behaelt_formular(welt):
    # Nachbar: test_w16_nachfrage_nein_bucht_nicht; dort die Doppelzahlung.
    p = oeffne(welt)
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Probedienst')
    betrag = p.get_by_label('Preis im Monat', exact=True)
    betrag.fill('2500')
    betrag.press('Enter')
    expect(p.get_by_role('alert')).to_contain_text('Stimmt der Betrag?')
    vor = welt.preise()
    p.get_by_role('button', name='Nein', exact=True).click()
    expect(p.get_by_label('Anbieter', exact=True)).to_have_value('Probedienst')
    expect(betrag).to_have_value('2500')
    expect(betrag).to_be_focused()
    expect(p.get_by_role('button', name='Nein', exact=True)).to_have_count(0)
    assert welt.preise() == vor


def test_w16_zweiter_klick_verwirft_getipptes_nicht(welt):
    # Nachbar: test_w16_angefangenes_neues_abo_bleibt; dort der Weg ueber die Aufgabe.
    p = oeffne(welt)
    hinweis = p.locator('#ae-meldung')
    neu = p.get_by_role('button', name='Neues Abo', exact=True)
    neu.click()
    p.get_by_label('Anbieter', exact=True).fill('Angefangen')
    neu.click()
    expect(hinweis).to_contain_text('bleibt stehen')
    expect(p.get_by_label('Anbieter', exact=True)).to_have_value('Angefangen')
    auf = p.get_by_role('button', name='Command Code aufgeladen', exact=True)
    auf.click()
    f = p.get_by_label('Command Code aufgeladen mit', exact=True)
    f.fill('55')
    auf.click()
    expect(f).to_have_value('55')
    ende = p.get_by_role('button', name='Claude A beenden', exact=True)
    ende.click()
    form = p.locator('.ae-form', has_text='noch bezahlt')
    form.get_by_label('Anderer Tag', exact=True).check()
    form.get_by_label('Tag', exact=True).fill('2026-12-10')
    ende.click()
    expect(form.get_by_label('Tag', exact=True)).to_have_value('2026-12-10')


def test_w16_ansicht_zurueck_endet_bei_geschlossener_liste(welt):
    # Nachbar: test_w16_lange_offen_mit_angefangener_eingabe; dort kein Neuladen.
    p = welt.page
    # Gemerkte Ansicht wie nach einem Neuladen; die Wiederherstellung wird
    # angehalten, bis die Eingabe die Liste eingeklappt hat (sichere Reihenfolge).
    p.add_init_script("""
      sessionStorage.setItem('ks-detail:/rk_zahlt-detail', JSON.stringify({scroll: [0, 300]}));
      const echt = window.requestAnimationFrame.bind(window);
      window.ansicht = {aufrufe: 0, gehalten: [], frei: false};
      window.requestAnimationFrame = f => {
        if (f.name !== 'ansichtZurueck') return echt(f);
        if (!ansicht.frei) { ansicht.gehalten.push(f); return 0; }
        ansicht.aufrufe++;
        return echt(f);
      };
    """)
    oeffne(welt)
    warte_bis(lambda: p.evaluate('ansicht.gehalten.length') > 0, DECKEL, 'Keine Wiederherstellung angestossen')
    assert p.evaluate("!!document.querySelector('.ae-alt:not([open]) .detail-liste')")
    p.evaluate('ansicht.frei = true; requestAnimationFrame(ansicht.gehalten[0])')
    p.clock.run_for(1000)
    aufrufe = p.evaluate('ansicht.aufrufe')
    p.clock.run_for(1000)
    assert p.evaluate('ansicht.aufrufe') == aufrufe
    p.evaluate("document.querySelector('.ae-alt').open = true")
    p.clock.run_for(1000)
    assert p.evaluate('scrollY') == 0


def test_w16_doch_nicht_nach_preisaenderung(welt):
    # Nachbar: test_w16_geplantes_abo_beenden sagt ohne zweite Eingabe ab. W13 Beispiel 45.
    p = oeffne(welt)
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    p.get_by_label('Anbieter', exact=True).fill('Testdienst')
    p.get_by_label('Preis im Monat', exact=True).fill('29')
    p.get_by_label('Ab Januar', exact=True).check()
    p.get_by_label('Preis im Monat', exact=True).press('Enter')
    gespeichert(p)
    preis(p, 'Testdienst', '83')
    expect(p.locator('#ae-meldung')).to_contain_text('(vorher 29 €)')
    expect(p.get_by_role('button', name='Testdienst beenden', exact=True)).to_have_count(0)
    p.get_by_role('button', name='Testdienst doch nicht', exact=True).click()
    meldung = p.locator('#ae-meldung > span')
    expect(meldung).to_have_text('Abgesagt: Testdienst')
    expect(p.get_by_label('Testdienst, Preis im Monat', exact=True)).to_have_count(0)
    assert abos(welt, 'Testdienst') == []
    p.locator('.ae-verlauf summary').click()
    expect(p.locator('.ae-verlauf li span').first).to_have_text('Testdienst abgesagt')
    p.locator('#ae-meldung button').click()
    expect(p.get_by_label('Testdienst, Preis im Monat', exact=True)).to_have_value('83')
    assert abos(welt, 'Testdienst') == [(83, '2027-01-01', None)]


def test_w16_preis_eines_beendeten_abos(welt):
    # Nachbar: test_w16_preis_in_einer_luecke (laufende Reihe); hier ist sie vorbei:
    # ohne Beginn, mit Beginn und mit Monatserstem in einer Luecke. W13 Beispiel 40.
    def beendet(d):
        def abo(n, ab, bis):
            return dict(anbieter='Claude', bezeichnung=n, betrag=137, ab=ab, bis=bis)
        d['abos'] = [a for a in d['abos'] if a['anbieter'] != 'Claude'] + [
            abo('Claude A', None, '2026-11-30'),
            abo('Claude B', '2026-10-15', '2026-11-30'),
            abo('Claude C', None, '2026-10-31'), abo('Claude C', '2026-11-10', '2026-11-30')]
        return d
    assert az.aendere(rk.ABLAGE_NAME, beendet, lambda t: pytest.fail(t))
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    for name, wahl, erwartet in [
            ('Claude A', 'Ab November', [(137, None, '2026-10-31'), (83, '2026-11-01', '2026-11-30')]),
            ('Claude B', 'Ab November', [(137, '2026-10-15', '2026-10-31'), (83, '2026-11-01', '2026-11-30')]),
            ('Claude C', 'Ab Beginn (10. November)', [(137, None, '2026-10-31'), (83, '2026-11-10', '2026-11-30')])]:
        f = p.get_by_label(name + ', Preis im Monat', exact=True)
        f.fill('83')
        expect(p.get_by_label(wahl, exact=True)).to_be_checked()
        expect(p.get_by_label('Ab Dezember', exact=True)).to_have_count(0)
        expect(p.get_by_label('Ab Januar', exact=True)).to_have_count(0)
        f.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert: ' + name)
        expect(p.locator('.ae[aria-busy]')).to_have_count(0)
        assert sorted(abos(welt, 'Claude', name), key=lambda a: a[1] or '') == erwartet


def test_w16_vorwahl_immer_in_einem_abschnitt(welt):
    # Nachbar: test_w16_preis_eines_beendeten_abos; hier laufend (mit und ohne
    # Wiederbeginn nach einer Luecke) und geplant. W13 Beispiel 40.
    def reihen(d):
        def abo(n, ab, bis):
            return dict(anbieter='Claude', bezeichnung=n, betrag=137, ab=ab, bis=bis)
        d['abos'] = [a for a in d['abos'] if a['anbieter'] != 'Claude'] + [
            abo('Claude A', None, '2026-11-30'), abo('Claude A', '2026-12-10', None),
            abo('Claude B', None, None), abo('Claude C', '2027-01-01', None)]
        return d
    assert az.aendere(rk.ABLAGE_NAME, reihen, lambda t: pytest.fail(t))
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    for name, wahl, erwartet in [
            ('Claude A', 'Ab Beginn (10. Dezember)', [(137, None, '2026-11-30'), (83, '2026-12-10', None)]),
            ('Claude B', 'Ab Dezember', [(137, None, '2026-11-30'), (83, '2026-12-01', None)]),
            ('Claude C', 'Ab Beginn (1. Januar)', [(83, '2027-01-01', None)])]:
        f = p.get_by_label(name + ', Preis im Monat', exact=True)
        f.fill('83')
        expect(p.get_by_label(wahl, exact=True)).to_be_checked()
        f.press('Enter')
        expect(p.locator('#ae-meldung')).to_contain_text('Gespeichert: ' + name)
        expect(p.locator('.ae[aria-busy]')).to_have_count(0)
        assert sorted(abos(welt, 'Claude', name), key=lambda a: a[1] or '') == erwartet


def test_w16_dienst_aus_sagt_was_zu_tun_ist(welt):
    # Nachbar: test_w16_hinweis_dienst_aus_steht_oben prueft nur die Lage; hier der
    # Wortlaut und dass die Seite danach wirklich nachlaedt. W13 Beispiel 49.
    welt.stopp()
    p = oeffne(welt, eingabe=False)
    hinweis = p.locator('.ae-aus')
    expect(hinweis).to_contain_text('startet von selbst binnen etwa einer Minute, die Seite lädt dann nach')
    expect(hinweis).to_contain_text('Rechner neu anmelden')
    expect(hinweis).not_to_contain_text('Durchlauf')
    with dienst_wieder(welt):
        p.clock.run_for(60000)  # der Lesetakt
        summe(p, 547)
        expect(hinweis).to_have_count(0)


# E8c-8: Monat wechseln.
def titel(p, text):
    expect(p.locator('[data-titel]')).to_have_text(text)


def monat_knopf(p, name):
    return p.get_by_role('button', name=name, exact=True)


def zum_vormonat(p):
    monat_knopf(p, 'Monat zurück: November').click()
    titel(p, 'Deine Kosten im November')


def abo_preis(p, name):
    return p.locator('.ae-unter').filter(has=p.locator('.ae-name', has_text=name)).locator('.ae-gesamt')


def test_w16_monat_zurueck_und_heute(welt):
    # Nachbar: test_w16_vier_anliegen bleibt im laufenden Monat. W13 Beispiel 52.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-11-12', '7'])[0] == 0
    p = oeffne(welt)
    koepfe = []
    p.on('request', lambda r: koepfe.append(r.headers.get('x-ks-monat'))
         if r.method == 'GET' and r.url.endswith('/stand') else None)
    zum_vormonat(p)
    summe(p, 554)
    expect(p.locator('[data-delta]')).to_have_text('')
    expect(p.locator('.ae-anb').filter(has_text='Command Code')).to_contain_text('am 12. November')
    rand = monat_knopf(p, 'Monat zurück')
    expect(rand).to_have_attribute('aria-disabled', 'true')
    expect(p.locator('.ae-alt > summary')).to_contain_text('zeigt den laufenden Monat')
    assert koepfe == ['2026-11']
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    summe(p, 547)
    expect(p.locator('[data-delta]')).to_have_text('')
    expect(monat_knopf(p, 'Heute')).to_have_count(0)
    expect(monat_knopf(p, 'Monat vor: Januar 2027')).to_be_visible()
    expect(p.locator('.ae-alt > summary')).not_to_contain_text('zeigt den laufenden Monat')
    assert koepfe == ['2026-11', None]


def test_w16_aufladung_im_anderen_monat(welt):
    # Nachbar: test_w16_vier_anliegen laedt nur mit heutigem Tag auf. W13 Beispiel 53.
    p = oeffne(welt)
    zum_vormonat(p)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    betrag = p.get_by_label('Command Code aufgeladen mit', exact=True)
    tag = p.get_by_label('Tag', exact=True)
    expect(tag).to_have_value('')
    betrag.fill('7')
    betrag.press('Enter')
    expect(p.get_by_role('alert')).to_have_text('Welcher Tag war es?')
    tag.fill('2026-12-03')
    betrag.press('Enter')
    expect(p.get_by_role('alert')).to_have_text('Bitte einen Tag im November.')
    assert not welt.preise()['aufladungen']
    tag.fill('2026-11-12')
    betrag.press('Enter')
    gespeichert(p)
    titel(p, 'Deine Kosten im November')
    summe(p, 554)
    assert [a['datum'] for a in welt.preise()['aufladungen']] == ['2026-11-12']
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    summe(p, 547)


def test_w16_monatswechsel_schuetzt_getipptes(welt, monkeypatch):
    # Nachbar: test_w16_zweiter_klick_verwirft_getipptes_nicht kennt keinen Wechsel. W13 Beispiel 54.
    p = oeffne(welt)
    zurueck = monat_knopf(p, 'Monat zurück: November')
    f = p.get_by_label('Claude A, Preis im Monat', exact=True)
    f.fill('200')
    zurueck.click()
    expect(p.locator('#ae-meldung')).to_contain_text('Bitte erst speichern oder verwerfen, dann den Monat wechseln.')
    titel(p, 'Du zahlst im Dezember')
    expect(f).to_have_value('200')
    expect(f).to_be_focused()
    f.press('Escape')
    # Offen, aber unveraendert: schliesst sich.
    p.get_by_role('button', name='Neues Abo', exact=True).click()
    zum_vormonat(p)
    expect(p.get_by_label('Anbieter', exact=True)).to_have_count(0)
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    betrag = p.get_by_label('Command Code aufgeladen mit', exact=True)
    betrag.fill('7')
    monat_knopf(p, 'Heute').click()
    expect(p.locator('#ae-meldung')).to_contain_text('Bitte erst speichern oder verwerfen')
    titel(p, 'Deine Kosten im November')
    expect(betrag).to_have_value('7')
    betrag.press('Escape')
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    # Waehrend des Speicherns wechselt nichts.
    erreicht, frei_ = antwort_halten(monkeypatch)
    try:
        f.fill('200')
        f.press('Enter')
        warte_bis(erreicht.is_set, DECKEL, 'Speichern hat Antwortgrenze nicht erreicht')
        zurueck.click()
        expect(p.locator('#ae-meldung')).to_contain_text('Speichern läuft noch')
        titel(p, 'Du zahlst im Dezember')
    finally:
        frei_.set()
    gespeichert(p)
    titel(p, 'Du zahlst im Dezember')


def test_w16_tippen_waehrend_des_monatswechsels(welt, monkeypatch):
    # Nachbar: test_w16_monatswechsel_schuetzt_getipptes tippt vor dem Pfeil, nicht waehrend der Abfrage. W13 Beispiel 54.
    p = oeffne(welt)
    erreicht, frei_ = threading.Event(), threading.Event()
    antwort = ad.Anfrage.antworte
    def halten(self, code, obj):
        if self.command == 'GET' and self.headers.get('X-KS-Monat'):
            erreicht.set()
            assert frei_.wait(DECKEL), 'Antwort nicht freigegeben'
        return antwort(self, code, obj)
    monkeypatch.setattr(ad.Anfrage, 'antworte', halten)
    def tippen_waehrend_des_wechsels(name, davor, danach):
        erreicht.clear()
        frei_.clear()
        # Die Meldung eines frueheren Durchgangs darf die neue Antwort nicht vortaeuschen.
        p.evaluate("document.querySelector('#ae-meldung span').textContent = ''")
        try:
            monat_knopf(p, 'Monat zurück: November').click()
            warte_bis(erreicht.is_set, DECKEL, 'Monatswechsel hat den Dienst nicht erreicht')
            if name == 'Anbieter':
                p.get_by_role('button', name='Neues Abo', exact=True).click()
            f = p.get_by_label(name, exact=True)
            f.click()
            p.keyboard.type(davor)
        finally:
            frei_.set()
        expect(p.locator('#ae-meldung')).to_contain_text('Bitte erst speichern oder verwerfen')
        p.keyboard.type(danach)
        expect(f).to_have_value(davor + danach)
        expect(f).to_be_focused()
        titel(p, 'Du zahlst im Dezember')
        f.press('Escape')

    tippen_waehrend_des_wechsels('Claude A, Preis im Monat', '19', '0')
    tippen_waehrend_des_wechsels('Anbieter', 'Pro', 'be')


def test_w16_naechster_monat_ist_vorschau(welt):
    # Nachbar: test_w16_preis_ab_januar_steht_an_der_zeile sieht den Januar nicht. W13 Beispiel 55.
    p = oeffne(welt)
    preis(p, 'Claude A', '83', 'Ab Januar')
    monat_knopf(p, 'Monat vor: Januar 2027').click()
    titel(p, 'Voraussichtlich im Januar 2027')
    summe(p, 493)
    expect(abo_preis(p, 'Claude A')).to_have_text('83\u00a0€')
    stand = p.locator('.ae-a-oben .ae-stand')
    expect(stand).to_contain_text('Nur Abos, noch ohne Aufladungen.')
    expect(stand).to_contain_text('Mindestens, bis alles eingetragen ist.')
    expect(p.locator('.ae-fehlpreis')).to_have_text('Preis fehlt')
    expect(p.get_by_role('button', name='Command Code aufgeladen', exact=True)).to_have_count(0)
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_have_count(0)
    expect(p.locator('.ae-fehlt')).to_have_count(0)
    expect(monat_knopf(p, 'Monat vor')).to_have_attribute('aria-disabled', 'true')
    p.locator('.ae-verlauf summary').click()
    expect(p.locator('.ae-verlauf').get_by_role('button', name='Rückgängig')).to_have_count(1)


def test_w16_keine_fuer_gezeigten_monat(welt):
    # Nachbar: test_w16_es_gab_keine beantwortet nur den laufenden Monat. W13 Beispiel 56.
    p = oeffne(welt)
    zum_vormonat(p)
    p.get_by_role('button', name='Es gab keine', exact=True).click()
    expect(p.locator('.ae-anb').filter(has_text='Command Code')).to_contain_text('keine im November')
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_have_count(0)
    assert welt.preise()['keine_aufladung'] == [dict(anbieter='Command Code', monat='2026-11')]
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_be_visible()


def test_w16_letzter_eintrag_weg_zeigt_laufenden(welt):
    # Nachbar: test_w16_rueckgaengig_mit_fremder_eingabe bleibt im Monat. W13 Beispiel 57.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-10-12', '7'])[0] == 0
    p = oeffne(welt)
    zum_vormonat(p)
    p.reload()
    titel(p, 'Du zahlst im Dezember')  # Neuladen zeigt den laufenden Monat.
    zum_vormonat(p)
    monat_knopf(p, 'Monat zurück: Oktober').click()
    titel(p, 'Deine Kosten im Oktober')
    p.locator('.ae-verlauf summary').click()
    p.locator('.ae-verlauf').get_by_role('button', name='Rückgängig').click()
    titel(p, 'Du zahlst im Dezember')
    expect(p.locator('#ae-meldung')).to_contain_text('Du siehst wieder Dezember.')
    assert not welt.preise()['aufladungen']


def test_w16_abos_nur_lesbar_im_anderen_monat(welt):
    # Nachbar: test_w16_preis_eines_beendeten_abos aendert im laufenden Monat. W13 Beispiel 52.
    def wechselnd(d):
        a = next(a for a in d['abos'] if a['bezeichnung'] == 'Claude A')
        a['bis'] = '2026-11-30'
        d['abos'] += [dict(a, betrag=200, ab='2026-12-01', bis=None),
                      dict(a, bezeichnung='Claude Neu', betrag=29, ab='2026-12-01', bis=None)]
        return d
    assert az.aendere(rk.ABLAGE_NAME, wechselnd, lambda t: pytest.fail(t))
    p = welt.page
    p.goto(welt.url + '/rk_zahlt-detail')
    summe(p, 639)
    zum_vormonat(p)
    summe(p, 547)
    expect(abo_preis(p, 'Claude A')).to_have_text('137\u00a0€')
    expect(p.locator('.ae')).not_to_contain_text('Claude Neu')
    expect(p.locator('.ae-geld')).to_have_count(0)
    for name in ('Neues Abo', 'Claude C beenden', 'Doch behalten'):
        expect(p.get_by_role('button', name=name, exact=True)).to_have_count(0)
    expect(p.get_by_text('Abos und Preise änderst Du im laufenden Monat.', exact=True)).to_have_count(1)
    expect(p.locator('.ae')).not_to_contain_text('Was kostet')
    expect(p.locator('.ae-a-oben .ae-stand')).not_to_contain_text('Abos ab')
    expect(p.locator('.ae-a-oben .ae-stand')).to_contain_text('Mindestens')
    expect(p.locator('.ae-fehlpreis')).to_have_text('Preis fehlt')


def test_w16_monatswechsel_ohne_dienst(welt):
    # Nachbar: test_w16_dienst_faellt_beim_tippen_aus wechselt nicht den Monat. W13 Beispiel 49.
    p = oeffne(welt)
    welt.stopp()
    monat_knopf(p, 'Monat zurück: November').click()
    expect(p.locator('.ae-aus')).to_contain_text('Was Du siehst, ist der letzte Stand.')
    titel(p, 'Du zahlst im Dezember')
    summe(p, 547)
    with dienst_wieder(welt):
        zum_vormonat(p)
        expect(p.locator('.ae-aus')).to_have_count(0)


def test_w16_monat_tastatur_und_uhr(welt):
    # Nachbar: test_w16_tastatur_und_schmal kennt keine Pfeile. W13 Beispiel 52.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-11-12', '7'])[0] == 0
    p = oeffne(welt)
    pfeil = p.locator('.ae-pfeil').first
    pfeil.focus()
    p.keyboard.press('Enter')
    titel(p, 'Deine Kosten im November')
    expect(pfeil).to_have_attribute('aria-disabled', 'true')
    expect(pfeil).to_be_focused()
    p.keyboard.press('Enter')  # Am Rand passiert nichts.
    titel(p, 'Deine Kosten im November')
    p.set_viewport_size({'width': 400, 'height': 860})
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    welt.jetzt[0] = datetime.fromisoformat('2027-01-01T12:00:00+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    hintergrund_lesen(p)
    titel(p, 'Deine Kosten im November 2026')
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Januar')
    welt.jetzt[0] = datetime.fromisoformat('2027-02-01T12:00:00+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    hintergrund_lesen(p)
    titel(p, 'Du zahlst im Februar')


def liste_aendern(wie):
    def mit(d):
        wie(d)
        return d
    assert az.aendere(rk.ABLAGE_NAME, mit, lambda t: pytest.fail(t))


def test_w16_eingabe_bleibt_bei_ihrem_monat(welt):
    # Nachbar: test_w16_letzter_eintrag_weg_zeigt_laufenden hat dabei kein offenes Formular. W13 Beispiel 54.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-10-12', '7'])[0] == 0
    p = oeffne(welt)
    zum_vormonat(p)
    monat_knopf(p, 'Monat zurück: Oktober').click()
    titel(p, 'Deine Kosten im Oktober')
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    p.get_by_label('Command Code aufgeladen mit', exact=True).fill('29')
    p.get_by_label('Tag', exact=True).fill('2026-10-13')
    p.locator('.ae-verlauf summary').click()
    p.locator('.ae-verlauf').get_by_role('button', name='Rückgängig').click()
    titel(p, 'Du zahlst im Dezember')
    rest = p.locator('.ae-form', has_text='Diese Eingabe gehört zu Oktober.')
    betrag = rest.get_by_label('Command Code Aufladung, getippter Betrag', exact=True)
    expect(betrag).to_have_value('29')
    expect(betrag).to_have_attribute('readonly', '')
    expect(p.get_by_label('Command Code aufgeladen mit', exact=True)).to_have_count(0)
    expect(rest.get_by_role('button', name='Speichern', exact=True)).to_have_count(0)
    betrag.press('Enter')
    rest.get_by_role('button', name='Verwerfen', exact=True).click()
    expect(rest).to_have_count(0)
    expect(p.locator('.ae[aria-busy]')).to_have_count(0)
    assert not welt.preise()['aufladungen']


def test_w16_luecke_im_anderen_monat_heisst_nicht_fertig(welt):
    # Nachbar: test_w16_abos_nur_lesbar_im_anderen_monat hat eine Luecke mit Zeile „Preis fehlt“. W13 Beispiel 52.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-11-12', '7'])[0] == 0
    def ohne(bedingung):
        liste_aendern(lambda d: d.update(abos=[a for a in d['abos'] if not bedingung(a)]))
    ohne(lambda a: a['betrag'] is None)
    # Mit Beginn: sonst nennt der Vormonat die Abos als nur vermutet.
    liste_aendern(lambda d: [a.update(ab='2026-01-01') for a in d['abos']])
    p = oeffne(welt)
    stand = p.locator('.ae-a-oben .ae-stand')
    zum_vormonat(p)
    expect(stand).to_have_text('Alles eingetragen.')
    monat_knopf(p, 'Heute').click()
    monat_knopf(p, 'Monat vor: Januar 2027').click()
    titel(p, 'Voraussichtlich im Januar 2027')
    expect(stand).to_have_text('Nur Abos, noch ohne Aufladungen.')
    ohne(lambda a: a['anbieter'] == 'Agy')
    p.reload()
    summe(p, 530)
    zum_vormonat(p)
    expect(stand).to_have_text('Mindestens, bis alles eingetragen ist.')
    monat_knopf(p, 'Heute').click()
    monat_knopf(p, 'Monat vor: Januar 2027').click()
    titel(p, 'Voraussichtlich im Januar 2027')
    expect(stand).to_have_text('Nur Abos, noch ohne Aufladungen. Mindestens, bis alles eingetragen ist.')


def test_w16_rechenweg_nach_monatswechsel_der_uhr_veraltet(welt):
    # Nachbar: test_w16_rechenweg_nicht_still_veraltet aendert durch eine Eingabe. W13 Beispiel 52.
    p = oeffne(welt)
    fach = p.locator('.ae-alt > summary')
    expect(fach).not_to_contain_text('Stand v')
    welt.jetzt[0] = datetime.fromisoformat('2027-01-01T12:00:00+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    hintergrund_lesen(p)
    titel(p, 'Du zahlst im Januar')
    expect(fach).to_contain_text('Stand vom Vormonat')
    expect(fach).not_to_contain_text('letzten Eingabe')


def test_w16_abo_ohne_beginn_wird_im_vergangenen_monat_genannt(welt):
    # Nachbar: test_w16_luecke_im_anderen_monat_heisst_nicht_fertig hat ueberall einen Beginn. W13 Beispiel 52.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-11-12', '7'])[0] == 0
    def mit_beginn(d):
        d['abos'] = [a for a in d['abos'] if a['betrag'] is not None]
        for a in d['abos']:
            if a['anbieter'] != 'Agy' and a['bezeichnung'] != 'Claude A':
                a['ab'] = '2026-01-01'
    liste_aendern(mit_beginn)
    p = oeffne(welt)
    stand = p.locator('.ae-a-oben .ae-stand')
    satz = 'Ohne eingetragenen Beginn mitgezählt: Claude A, Agy.'
    expect(stand).not_to_contain_text('Ohne eingetragenen Beginn')
    zum_vormonat(p)
    expect(stand).to_have_text(satz)
    monat_knopf(p, 'Heute').click()
    monat_knopf(p, 'Monat vor: Januar 2027').click()
    titel(p, 'Voraussichtlich im Januar 2027')
    expect(stand).to_have_text('Nur Abos, noch ohne Aufladungen.')
    # Ohne Preis steckt ein Abo nicht in der Summe und wird nicht genannt.
    liste_aendern(lambda d: d['abos'].append(dict(anbieter='Claude', bezeichnung='Viertes Konto',
                                                 betrag=None, ab=None, bis=None)))
    p.reload()
    titel(p, 'Du zahlst im Dezember')
    zum_vormonat(p)
    expect(stand).to_have_text('Mindestens, bis alles eingetragen ist. ' + satz)


def test_w16_monat_vor_kurz_nach_mitternacht(welt):
    # Nachbar: test_w16_monat_tastatur_und_uhr liest vor dem Klick den neuen Stand. W13 Beispiel 52.
    assert rk.ausfuehren(['aufladung', 'Command Code', '2026-11-12', '7'])[0] == 0
    p = oeffne(welt)
    zum_vormonat(p)
    # Neuer Tag ohne Lesetakt: Die Seite kennt noch den Dezember als laufend.
    welt.jetzt[0] = datetime.fromisoformat('2027-01-01T00:00:10+01:00')
    p.clock.set_system_time(welt.jetzt[0])
    monat_knopf(p, 'Monat vor: Dezember').click()
    titel(p, 'Deine Kosten im Dezember 2026')
    summe(p, 547)
    expect(p.locator('.ae-alt > summary')).to_contain_text('Stand vom Vormonat')
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Januar')


def test_w16_aufladung_ohne_abo_im_monat(welt):
    # Nachbar: test_w16_aufladung_im_anderen_monat hat im Vormonat ein laufendes Abo. W13 Beispiel 53.
    def spaeter(d):
        next(a for a in d['abos'] if a['anbieter'] == 'Command Code')['ab'] = '2026-12-01'
        d['aufladbar'].append('Nur Vorgemerkt')
    liste_aendern(spaeter)
    p = oeffne(welt)
    zum_vormonat(p)
    summe(p, 540)
    anbieter = p.locator('.ae-anb').filter(has_text='Command Code')
    expect(anbieter.locator('.ae-notiz')).to_have_text('keine eingetragen')
    expect(anbieter.locator('.ae-offen')).to_have_count(0)
    expect(p.get_by_role('button', name='Es gab keine', exact=True)).to_have_count(0)
    expect(p.locator('.ae')).not_to_contain_text('Nur Vorgemerkt')
    p.get_by_role('button', name='Command Code aufgeladen', exact=True).click()
    betrag = p.get_by_label('Command Code aufgeladen mit', exact=True)
    betrag.fill('7')
    p.get_by_label('Tag', exact=True).fill('2026-11-12')
    betrag.press('Enter')
    gespeichert(p)
    summe(p, 547)
    assert [a['datum'] for a in welt.preise()['aufladungen']] == ['2026-11-12']
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    summe(p, 547)


def test_w16_geleerte_preisfrage_sperrt_nicht(welt):
    # Nachbar: test_w16_monatswechsel_schuetzt_getipptes tippt nur im Preisfeld der Zeile. W13 Beispiel 54.
    p = oeffne(welt)
    fehlt = p.locator('.ae-fehlt')
    feld = fehlt.get_by_label(re.compile('Viertes Konto: Was kostet es'))
    verwerfen = fehlt.get_by_role('button', name='Verwerfen', exact=True)
    feld.fill('7')
    expect(verwerfen).to_be_visible()
    feld.fill('')
    expect(verwerfen).to_have_count(0)
    zum_vormonat(p)
    monat_knopf(p, 'Heute').click()
    titel(p, 'Du zahlst im Dezember')
    feld.fill('7')
    verwerfen.click()
    expect(feld).to_have_value('')
    zum_vormonat(p)
