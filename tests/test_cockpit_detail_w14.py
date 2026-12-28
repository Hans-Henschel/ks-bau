"""W14 E1: echter Glance-Rahmen, unveränderlicher Vorher-Stand, Fixture-Daten.

Betroffene Stellen und Abhängigkeiten: glance.yml (vier Hüllen, Hook-Zweig),
cockpit.css (nur neue Fensterklassen), cockpit.js (unveränderte mdl-Selektoren),
#5171 (öffentliche Aufrufform). Sammler/Schema/Slugs/Bereich 1/Detailseiten: leer.
vergleich_ausnahmen.json: nur bei tatsächlich gemeldeter Hook-Abweichung.
Bestehende Tests: keine Änderung nötig, sofern sie keine Hook-Umgestaltung festlegen.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import warnings
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import cockpit_quellen as cq
import pytest
import test_cockpit_seite as bestand
from bs4 import BeautifulSoup, NavigableString
from start_hilfe import verborgen_kwargs

# Fester heutiger Stand vor E1, nie HEAD oder ein aus der neuen Ausgabe gelerntes Soll.
BASIS = 'a7201dd1e4d1c0196e20d1eb58a85328b8da2f43'
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Prüft die echte Glance-v0.8.8-Vorlagen- und Escaping-Naht.',
    zustaendig='Ticket #5201 / SYS-COCKPIT-01 W14 E1',
)

# ---------------------------------------------------------------------------
# W14 E2: Markup-Vertrag (Test und Bauer halten sich daran; nur an diesen Stellen
# erkennen die E2-Tests das Markup, kein Aussehen, kein Wortlaut außer den Marken).
#   Seite        /<slug> und /api/pages/<slug>/content/; E2-Seiten: hg_tab-detail, h_kpi-detail.
#   Kopf         .detail-kopf (genau einer je Detailseite, alle 37 Seiten), darin
#                a[href="/uebersicht"] (Text enthält "Zur Übersicht"),
#                nav.dk-nachbarn mit a[href="/<slug>"] je Nachbarseite desselben Bereichs
#                (Bereich = Gruppe in IDS aus test_cockpit_seite.py; die Seite selbst darf fehlen),
#                .dk-kennzahl je Kennzahl (Handgriff-Seiten: eine nennt die Zahl aller Handgriffe),
#                details.alle-seiten mit a[href="/<slug>"] je Detailseite (alle 37).
#   Liste        .detail-liste (eine je Listenseite), darin je Ticket details.dl-gruppe
#                (data-nr = Ticket-Nummer, data-pos = Quellposition des ersten Eintrags,
#                data-anzahl = Zahl der Einträge; summary nennt die Nummer, ohne Titel nur sie),
#                darin je Handgriff details.dl-eintrag (data-nr, data-pos = Index in
#                daten.handgriffe, data-alter = alter_tage in Tagen).
#   Eintrag      details.dl-eintrag > summary enthält .dl-kurz (die Kurzzeile) und,
#                wo nötig, .dl-marke ("Rohtext" oder "Kurzfassung veraltet"). Der aufgeklappte Teil
#                zeigt Wortlaut, Befehl, "Warum nur Du" (Text aus warum_nur_hans) und a[href=url].
#   Bedienung    input[type=search] (Suche über Wortlaut; blendet Gruppen/Einträge per hidden/
#                display aus), select.dl-reihenfolge mit den Werten alt (Älteste zuerst),
#                neu (Neueste zuerst), nr (Ticket-Nummer, genau aufsteigend; Einträge je Gruppe
#                in Quellreihenfolge).
#                button.dl-ansicht[data-ansicht=ticket|alter] mit aria-pressed (genau einer "true";
#                beim Laden ticket), button.dl-alle[data-alle=auf|zu]: „auf“ öffnet alle Einträge UND alle
#                Gruppen; „zu“ schließt nur die Einträge, die Gruppen bleiben, wie sie sind (Entwurf
#                handgriffe.html kennt nur Einträge; geschlossene Gruppen versteckten sonst die geöffneten).
#   Gruppen und Suche  Eine Suche öffnet zugeklappte Gruppen mit Treffern, damit die Treffer sichtbar sind;
#                nach dem Löschen der Suche sind diese Gruppen wieder so zu, wie der Nutzer sie hinterließ.
#                „#<Nr>“ und „<Nr>“ finden dieselben Einträge.
#   Kopf-Namen   Überschrift im Kopf (h1, falls vorhanden), Menü-Eintrag (aria-current), Nachbar-Eintrag und
#                erste Überschrift der Liste (h2 außerhalb des Kopfes) nennen dieselbe Seite.
#   Älter als 5 Tage  Im Kopf der Handgriffe-Seiten steht im selben Element wie „Älter als 5 Tage: <n>“ je
#                Ticket mit einem Handgriff über 5 Tage genau ein Link „#<Nr>“ auf eine Original-URL dieses Tickets.
#   Alters-Ansicht (data-ansicht=alter): alle details.dl-eintrag stehen flach als direkte Kinder von
#                .detail-liste (dieselben Knoten wandern per appendChild aus ihren Gruppen; die Gruppen
#                sind dann leer oder ausgeblendet); jede summary zeigt .dl-ticket mit "#<Nr>" sichtbar.
#                Reihenfolge nach select: alt Alter absteigend, neu aufsteigend, nr nach Ticket-Nummer
#                aufsteigend; Gleichstand immer data-pos aufsteigend. Zurück auf ticket: jeder Eintrag
#                wieder in seiner Gruppe, Reihenfolge wie beim select. Suche gilt in beiden Ansichten.
#   Grundzustand beim Laden: alle Gruppen offen, alle Einträge zu (Hans' gewähltes Bild).
#   Reihenfolge  alt: Gruppen nach ältestem, Einträge nach Alter absteigend; neu: Gruppen nach
#                jüngstem, Einträge nach Alter aufsteigend; bei Gleichstand immer die Quellreihenfolge
#                (Einträge: data-pos aufsteigend; Gruppen: data-pos der Gruppe aufsteigend). Ohne
#                cockpit.js (also ohne unser Zusatzskript; Glances eigenes page.js läuft, ganz ohne JavaScript
#                bleibt jede Glance-Seite leer) steht die Liste in der Reihenfolge, die das select
#                (selected, sonst alt) nennt. Ohne cockpit.js ist kein wirkungsloses Bedienteil sichtbar:
#                input[type=search], select.dl-reihenfolge, button.dl-ansicht, button.dl-alle fehlen
#                oder sind ausgeblendet (hidden/display:none).
#                Umsortieren stellt dieselben DOM-Knoten um (appendChild), es baut sie nicht neu.
#   Suche        sucht je Eintrag nur in dessen Daten: Wortlaut, Kurztext (kurz_text), „Warum nur Du“,
#                „Was bisher geschah“ (befehl), Ticket-Nummer, Ticket-Titel; nie in festen Beschriftungen,
#                Marken oder im Gruppenkopf („Kommentar“, „Original“, „Wortlaut“, „Rohtext“, „<n> Tage“).
#                output.dl-zaehler zeigt „<sichtbar> von <alle> Handgriffen“.
#   Neuladen     (erneuern(), alle 5 min) merkt je Seite in sessionStorage: Suche, select, Ansicht,
#                offene Einträge, zugeklappte Gruppen. Ein Eintrag wird als er selbst erkannt, nicht über
#                data-pos; verschwindet er oder rückt er, geht kein fremder Eintrag auf. Der gemerkte Zustand wird
#                beim Wiederherstellen verbraucht: nur ein automatisches Neuladen schreibt ihn (auch zwei
#                hintereinander); Seitenwechsel und Neuladen von Hand starten mit den Vorgaben (keine Suche,
#                alt, Ansicht ticket, alle Gruppen offen).
#   Schmal       bei 400 px Fensterbreite: in der Alters-Ansicht hat .dl-kurz mindestens 40 % der summary,
#                nie weniger als eine Nebenspalte; kein waagerechter Überlauf von Seite oder Liste.
#   Alter fehlt  (alter_tage null): „Alter unbekannt“, steht bei alt wie neu hinter allen bekannten Altern
#                (Einträge je Gruppe, Gruppen ohne bekanntes Alter nach allen anderen, Alters-Ansicht,
#                Vorgabe ohne cockpit.js); Gleichstand data-pos aufsteigend.
#   Ticket-Zustand  daten.ticketzustand_fehler gesetzt: .detail-kopf der Handgriffe-Seiten sagt
#                „Ticket-Zustand nicht lesbar“ (Wortlaut der Startseite), nicht „an geschlossenen Tickets: 0“.
#   Quellenausfall  (Datei fehlt/404 oder schema ≠ 1): .detail-kopf[data-zustand] ist nicht leer und nicht „ok“,
#                .dk-stand nennt den Quellen-Namen (z. B. halte, wartende) und zeigt keinen normalen
#                „Stand TT.MM. HH:MM“.
#   Original-Link  a.dl-original: genau einer je Eintrag, target="_blank", rel enthält noopener.
#   Neuladen, mehr  Einträge mit gleichem Wortlaut und gleichem Ticket bleiben unterscheidbar (nach der Original-URL):
#                nur der vorher offene ist danach offen. Steht der Cursor in input oder select der Bedienung, lädt
#                die Seite nicht automatisch neu; nach dem Verlassen lädt der nächste Takt. Trifft das automatische
#                Neuladen eine ausgefallene Quelle, ist der gemerkte Zustand dennoch verbraucht.
#   Zusatzfelder Handgriffe dürfen ticket_titel, kurz_text, kurz_aktuell tragen oder nicht
#                (E3 liefert sie; Sammler und Schema bleiben in E2 unverändert).
# ---------------------------------------------------------------------------


def _git_datei(pfad):
    return subprocess.run(['git', 'show', f'{BASIS}:{pfad}'], cwd=bestand.ROOT,
        capture_output=True, check=True, **verborgen_kwargs()).stdout.decode('utf-8')


def _dom(html):
    return BeautifulSoup(html, 'html.parser')


def _struktur(node):
    """DOM einschließlich Attributen; nur Template-Einrückung ist unerheblich."""
    if isinstance(node, NavigableString):
        return ('text', ' '.join(str(node).split())) if str(node).strip() else None
    return (node.name, sorted((k, tuple(v) if isinstance(v, list) else v)
                             for k, v in node.attrs.items()),
            [s for child in node.children if (s := _struktur(child)) is not None])


@contextmanager
def _vorlage(pfad):
    # Wie der vorhandene W12-Bestandstest: nur die echte Generator-Naht umlegen.
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(bestand.glance_starten.__wrapped__.__globals__, 'VORLAGE', pfad)
        yield


@pytest.fixture(scope='module')
def w14_render(tmp_path_factory):
    # Wie glance_starten: ohne Runtime vor jedem Zugriff auf die Git-Historie aussetzen.
    if not os.environ.get('KS_COCKPIT_GLANCE_EXE'):
        pytest.skip("bewusst: Echter Glance-Lauf nur mit ausdrücklich benanntem KS_COCKPIT_GLANCE_EXE (Prüfrechner ohne Glance)")
    tmp = tmp_path_factory.mktemp('w14-fenster')
    alt = tmp / 'alt-vorlage'
    neu = tmp / 'neu-vorlage'
    shutil.copytree(bestand.VORLAGE, alt)
    shutil.copytree(bestand.VORLAGE, neu)
    for pfad in ('glance.yml', 'assets/cockpit.css'):
        (alt / pfad).write_text(_git_datei('tools/cockpit/' + pfad), encoding='utf-8')
    # Unabhängiger #5171-artiger Konsument: keine Kenntnis der Rahmen-Interna.
    quelle = (neu / 'glance.yml').read_text(encoding='utf-8')
    if '{{ define "fenster-rahmen" }}' in quelle:
        start = '{{ $o := .Options }}{{ $id := index $o "teil" }}'
        probe = '''{{ if eq (index .Options "teil") "ho_tab" }}
        {{ template "fenster-rahmen" (newRequest "" | withParameter "kennung" "m-probe" | withParameter "art" "Probe" | withParameter "titel" (.JSON.String "daten.hooks.0.ereignis") | withParameter "kernzeile" (.JSON.String "daten.hooks.0.ausloeser") | withParameter "langtext" (.JSON.String "daten.hooks.0.zweck")) }}<p>Freier Körper</p>{{ template "fenster-rahmen-ende" . }}
        {{ end }}'''
        assert quelle.count(start) == 1
        (neu / 'glance.yml').write_text(quelle.replace(start, probe + start), encoding='utf-8')
    with _vorlage(neu), bestand.glance_starten(tmp / 'neu-lauf', True) as (url, ziel):
        pfad = ziel / 'assets/daten/hooks_skripte.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        hook = h['daten']['hooks'][0]
        hook.update(ereignis='Start <script>unerlaubt()</script>',
                    ausloeser='Werkzeug & <b>Auslöser</b>',
                    huelle='python scripts/hooks/e1_probe.py --text="<img src=x>"',
                    zweck=('Langer Zweck <script>kein HTML</script> & Text.\n' * 40))
        h['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, h)
        with _vorlage(alt), bestand.glance_starten(tmp / 'alt-lauf', False) as (alt_url, alt_ziel):
            for p in (ziel / 'assets/daten').glob('*.json'):
                shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
            zeiten = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                      for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}

            def lesen(basis, slug):
                def bereit():
                    html = bestand.http(basis + '/api/pages/' + slug + '/content/')
                    panels = bestand.Seite(html).teile
                    return html if panels and all(p.get('data-erzeugt') == zeiten[p['data-quelle']]
                        for p in panels if p['data-quelle']) else None
                return _dom(bestand.warte_auf(bereit, 'W14 wartet auf identische Fixture-Daten'))

            yield lesen, url, alt_url, hook


def test_fenster_rahmen_nimmt_titel_kernzeile_langtext(request):
    """Beispiel 2: unabhängiger Konsument, nicht nur der eingebaute Hook-Aufruf.

    Nächster: test_echte_glance_templates_escape_kommentare_und_fenster;
    nur neu: fehlende Rahmen-API, verlorene Argumente oder gekürzter Langtext.
    """
    assert '{{ define "fenster-rahmen" }}' in bestand.CONFIG.read_text(encoding='utf-8'), 'Gemeinsamer Rahmen fehlt'
    lesen, url, _, hook = request.getfixturevalue('w14_render')
    for slug in ('uebersicht', 'mein-dashboard'):
        dom = lesen(url, slug)
        fenster = dom.select_one('#m-probe')
        assert fenster is not None
        assert fenster['aria-labelledby'] == 'm-probe-h'
        assert fenster.select_one('h3').text == hook['ereignis']
        assert fenster.select_one('.mdl-kernzeile').text == hook['ausloeser']
        lang = fenster.select_one('details.mdl-langtext')
        assert lang is not None and not lang.has_attr('open')
        assert lang.select_one('summary').text == 'Langtext'
        assert lang.select_one('.txt').text == hook['zweck']
        assert 'Freier Körper' in fenster.text
        assert len(fenster.select('.mdl-x, .mdl-bg')) == 2
        assert not fenster.select('script, img, b')


def test_fenster_alle_arten_gleiche_felder_wie_vorher(w14_render):
    """Beispiel 1: außerhalb Bereich 7 Nicht-Hook-Fenster DOM-genau wie vorher.

    Nächster: test_echte_glance_templates_escape_kommentare_und_fenster;
    nur neu: verlorenes Feld/Link/Kommentar bei einer der vier Rahmen-Umstellungen.
    """
    lesen, url, alt_url, hook = w14_render
    for slug in ('uebersicht', 'mein-dashboard'):
        neu, alt = lesen(url, slug), lesen(alt_url, slug)
        # Bereich 7 gehört #5171: neue Kacheln/Rahmen-Aufrufe dort sind kein E1-Verlust.
        vorher = {n['id']: n for n in alt.select('.mdl')
                  if n.find_parent(attrs={'data-area': '7'}) is None}
        nachher = {n['id']: n for n in neu.select('.mdl') if n['id'] != 'm-probe'
                   and n.find_parent(attrs={'data-area': '7'}) is None}
        assert vorher and vorher.keys() == nachher.keys()
        assert any(k.startswith('m-q-') for k in vorher)
        assert any(k.startswith('m-t') for k in vorher)
        assert any(k.startswith('m-r-') for k in vorher)
        for ident, fenster in vorher.items():
            if ident == 'm-lf0':
                # W13 E5j: Summenregel ersetzt den Inhalt, nicht den sicheren Rahmen.
                neu_lf0 = nachher[ident]
                assert neu_lf0.select_one('h3').text == fenster.select_one('h3').text
                assert neu_lf0.select_one('.mdl-x') is not None
                assert not neu_lf0.select('script, img')
            elif ident.startswith('m-h-'):
                # E1 ändert gewollt nur Hook-Kopf, Kernzeile und aufklappbaren Zweck.
                neu_hook = nachher[ident]
                for feld in fenster.select('dt, dd'):
                    assert feld.text.strip() in neu_hook.text
                assert not neu_hook.select('script, img')
            else:
                if ident == 'm-lf1':
                    # W13 E5j: Beispiel 4 verlangt genau diesen zusaetzlichen Hinweis;
                    # der vollstaendige DOM-Vergleich (auch fuer lf1) bleibt bestehen.
                    absatz = fenster.select_one('.mdl-body > p')
                    absatz.string.replace_with(str(absatz.string) + ' Langfuse-Preis, Claude-Cache zu 5 Minuten gerechnet')
                assert _struktur(nachher[ident]) == _struktur(fenster), (slug, ident)
        neu_hook = nachher['m-h-0']
        assert neu_hook.select_one('h3').text == 'e1_probe.py'
        assert neu_hook.select_one('.mdl-kind').text == 'Hook'
        assert neu_hook.select_one('.mdl-kernzeile').text == (
            f'Ereignis: {hook["ereignis"]} · Auslöser: {hook["ausloeser"]}')
        zweck = neu_hook.select_one('details.mdl-langtext')
        assert not zweck.has_attr('open')
        assert zweck.select_one('summary').text == 'Zweck'
        assert zweck.select_one('.txt').text == hook['zweck']
        assert hook['huelle'] in neu_hook.text


def test_fenster_langtext_per_tastatur_erreichbar(w14_render):
    """Beispiel 1: Tab erreicht den Zweck, Enter öffnet ihn, Fokus bleibt innen.

    Nächster: test_echter_browser_fenster_chips_uhr_reload;
    nur neu: die Tab-Sperre überspringt den nativen Aufklapp-Kopf.
    Grenzen: Edge/Fixture, keine Bildschirmleser oder anderen Browser.
    """
    from playwright.sync_api import expect, sync_playwright

    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Tastatur-Probe verlangt Edge über KS_COCKPIT_BROWSER, kein Skip'
    lesen, url, _, hook = w14_render
    lesen(url, 'uebersicht')  # Vollständig geladene Fixture vor Browser-Aufruf.
    with (sync_playwright() as pw,
          pw.chromium.launch(executable_path=browser, headless=True) as br):
        page = br.new_page()
        page.goto(url + '/uebersicht#g9')
        page.locator('#p-ho_tab a[href="#m-h-0"]').click()
        fenster = page.locator('#m-h-0')
        schliessen = fenster.locator('.mdl-x')
        kopf = fenster.locator('details > summary')
        expect(schliessen).to_be_focused()
        page.keyboard.press('Tab')
        expect(kopf).to_be_focused()
        page.keyboard.press('Enter')
        expect(fenster.locator('details')).to_have_attribute('open', '')
        expect(fenster.locator('details .txt')).to_be_visible()
        assert fenster.locator('details .txt').text_content() == hook['zweck']
        page.keyboard.press('Tab')
        expect(schliessen).to_be_focused()
        page.keyboard.press('Shift+Tab')
        expect(kopf).to_be_focused()
        page.keyboard.press('Shift+Tab')
        expect(schliessen).to_be_focused()
        page.keyboard.press('Escape')
        expect(fenster).not_to_be_visible()


# ===========================================================================
# W14 E2: Kopf, Liste, Kurzzeile, Handgriffe-Seiten (Tests vor dem Bau)
# Betroffene Stellen: glance.yml (detail-kopf, detail-liste), cockpit.css, cockpit.js
# (Detail-Zweig), die zwei Handgriffe-Seiten; Sammler/Schema: unberührt (leer).
# Testgrenzen: Fixture-Daten, nicht Live; Lesbarkeit, Höhe, Eindruck, andere Browser,
# Tastatur und Bildschirmleser prüft keiner dieser Tests.
# ===========================================================================
E2_SEITEN = ('hg_tab-detail', 'h_kpi-detail')
# Echte Vorlage des Zweigs. Nicht bestand.VORLAGE: das modulweite w14_render (E1) lässt die Umlegung auf den
# Vorher-Stand bis zum Modulende stehen, E2 würde sonst den alten Stand prüfen.
ECHTE_VORLAGE = bestand.ROOT / 'tools/cockpit'
MARKE_ROH, MARKE_VERALTET = 'Rohtext', 'Kurzfassung veraltet'  # Wortlaut laut Bauplan Beispiel 6
GRUPPE, EINTRAG = '.detail-liste details.dl-gruppe', '.detail-liste details.dl-eintrag'
# Playwright-Obergrenze je Zustandswartung (kein Schlafen): statische, vom Server gelieferte
# Seite, die nach dem Laden steht. Fehlt der Baustein, soll der Test nach 10 s rot werden, nicht nach 30 s.
BROWSER_FRIST_MS = 10_000
XSS_TEXT = '<script>window.__xss = 1</script> & <b>fett</b> "Anführung"'
XSS_KURZ = '<img src=x onerror="window.__xss = 2"> & <i>kurz</i>'


def _handgriffe():
    """45 Handgriffe an 21 Tickets (Zahlen wie Bauplan Beispiel 3), Sonderfälle vorn.

    Gleiches Alter: Tickets 9001/9004/9005 (je ältester Eintrag 5 bzw. 7) und die Einträge 0 und 2.
    Ein Ticket mit einem Eintrag: 9002 ohne Titel. Geschlossenes Ticket: 9003.
    Kurzfassung: true (0, 8), false (2), null (3, 5), "" (6), fehlend (1, 7).
    """
    zeilen = []

    def z(nr, alter, text, *, offen=True, **extra):
        i = len(zeilen)
        zeilen.append(dict(nr=nr, text=text, alter_tage=alter, ticket_offen=offen,
            befehl=extra.pop('befehl', f'python scripts/halte_tafel.py abhaken --ticket {nr} --nummer {i}'),
            warum_nur_hans=extra.pop('warum_nur_hans', f'Nur Hans kann Zugang {i} freigeben'),
            url=f'https://github.com/Hans-Henschel/kalter-stern/issues/{nr}#issuecomment-{7000 + i}', **extra))

    alpha = {'ticket_titel': 'Alpha-Ticket'}
    gefahr = {'ticket_titel': 'Titel <script>window.__xss = 3</script>'}
    z(9001, 5, 'Gleich alt eins', kurz_text='Kurzfassung eins', kurz_aktuell=True, **alpha)
    z(9002, 2, 'Einzelner Handgriff')
    z(9001, 5, 'Gleich alt zwei', kurz_text='Kurz zwei', kurz_aktuell=False, **alpha)
    z(9003, 9, 'Am geschlossenen Ticket', offen=False, kurz_text=None, kurz_aktuell=None)
    z(9004, 5, XSS_TEXT, kurz_text=None, kurz_aktuell=None, befehl='echo "<script>window.__xss = 4</script>" && ls',
      warum_nur_hans='Weil <i>nur</i> Hans', **gefahr)
    z(9004, 1, 'Rohtext sechs', kurz_text='Unklar vorhanden', kurz_aktuell=None, **gefahr)
    z(9005, 5, 'Gleich alt anderes Ticket', kurz_text='', kurz_aktuell=True)
    z(9001, 3, 'Anderer Text drei', kurz_text='Kurz drei', **alpha)
    z(9004, 7, 'Gefährlich mit Kurzfassung', kurz_text=XSS_KURZ, kurz_aktuell=True, **gefahr)
    # Suchworte der Beschriftungen, die nur in einzelnen Füll-Daten wirklich vorkommen (test_suche_findet_nur_daten).
    sonder = {9: {'text': 'Hinweis im Kommentar prüfen'}, 10: {'warum_nur_hans': 'Original öffnen und sichten'},
              11: {'befehl': 'echo Wortlaut prüfen'}, 12: {'kurz_text': 'Kurz mit Rohtext', 'kurz_aktuell': True},
              13: {'text': 'Wartet seit 5 Tage ohne Antwort'}}
    for i in range(len(zeilen), 45):
        extra = dict(sonder.get(i, {}))
        z(9100 + i % 16, (i * 7) % 31, extra.pop('text', f'Füllhandgriff {i}'), **extra)
    assert len(zeilen) == 45 and len({r['nr'] for r in zeilen}) == 21
    return zeilen


class _E2:
    def __init__(self, url, ziel, zeilen):
        self.url, self.ziel, self.zeilen, self._html = url, ziel, zeilen, {}

    def html(self, slug):
        if slug not in self._html:
            self._html[slug] = bestand.http(self.url + '/api/pages/' + slug + '/content/')
        return self._html[slug]

    def dom(self, slug):
        return _dom(self.html(slug))


@pytest.fixture(scope='module')
def e2(tmp_path_factory):
    zeilen = _handgriffe()
    with _vorlage(ECHTE_VORLAGE), bestand.glance_starten(tmp_path_factory.mktemp('w14-e2'), True) as (url, ziel):
        pfad = ziel / 'assets/daten/halte.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        daten = huelle['daten']
        daten['handgriffe'] = zeilen
        daten['offen_gesamt'] = len(zeilen) + len(daten['protokolle'])
        cq.halte_auswahl(daten)  # echte Sammler-Ableitung, unverändert
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        for slug in E2_SEITEN:  # Zustand lesen statt schlafen: letztes Füll-Ticket muss auf der Seite stehen
            bestand.warte_auf(lambda slug=slug: '9115' in bestand.http(url + '/api/pages/' + slug + '/content/'),
                              'E2 wartet auf die Fixture-Handgriffe')
        yield _E2(url, ziel, zeilen)


@contextmanager
def _browser(javascript=True, viewport=None):
    from playwright.sync_api import sync_playwright

    exe = os.environ.get('KS_COCKPIT_BROWSER')
    assert exe, 'E2-Browser-Probe verlangt Edge über KS_COCKPIT_BROWSER, kein Skip'
    with (sync_playwright() as pw, pw.chromium.launch(executable_path=exe, headless=True) as br,
          br.new_context(java_script_enabled=javascript, **({'viewport': viewport} if viewport else {})) as ctx):
        ctx.set_default_timeout(BROWSER_FRIST_MS)
        yield ctx.new_page()


def _markup_fehlt(was, slug):
    pytest.fail(f'{slug}: {was} steht nicht im gelieferten Seiteninhalt (neues Markup fehlt, kein Warten auf Übernahme)')


def _liste_laden(page, e2, slug='hg_tab-detail'):
    page.goto(f'{e2.url}/{slug}')
    page.wait_for_selector('.widget-content', state='attached')  # Glance hat den Seiteninhalt geliefert
    if page.locator('.detail-liste').count() == 0:
        _markup_fehlt('.detail-liste', slug)
    page.wait_for_selector(GRUPPE)


def _bereich(slug):
    teil = slug.removesuffix('-detail')
    return next(n for n, gruppe in enumerate(bestand.IDS, 1) if teil in gruppe.split())


def _alle_slugs():
    return [p['slug'] for p in bestand.config_lesen()['pages'][2:]]


def _modell(zeilen, modus):
    """Erwartete Anzeige [(Ticket, [Positionen])]; Gleichstand immer Quellreihenfolge."""
    gruppen = {}
    for i, zeile in enumerate(zeilen):
        gruppen.setdefault(zeile['nr'], []).append(i)
    if modus == 'nr':
        return [(nr, gruppen[nr]) for nr in sorted(gruppen)]
    vorzeichen, wahl = (-1, max) if modus == 'alt' else (1, min)

    def alter(i):
        return zeilen[i]['alter_tage']

    folge = sorted(gruppen, key=lambda nr: (vorzeichen * wahl(alter(i) for i in gruppen[nr]), gruppen[nr][0]))
    return [(nr, sorted(gruppen[nr], key=lambda i: (vorzeichen * alter(i), i))) for nr in folge]


JS_ORDNUNG = f"""() => [...document.querySelectorAll('{GRUPPE}')].map(g =>
    [Number(g.dataset.nr), [...g.querySelectorAll('details.dl-eintrag')].map(e => Number(e.dataset.pos))])"""
JS_ORDNUNG_NR = f"""() => [...document.querySelectorAll('{GRUPPE}')].map(g => Number(g.dataset.nr))"""
JS_SICHTBAR = f"""() => [...document.querySelectorAll('{GRUPPE}')].filter(g => g.getClientRects().length > 0)
    .map(g => Number(g.dataset.nr))"""
JS_MARKEN = f"""() => [...document.querySelectorAll('{GRUPPE}, {EINTRAG}')].map(
    e => e.__ks_marke === e.tagName + e.dataset.nr + '/' + e.dataset.pos)"""
JS_ORDER_CSS = f"""() => [...document.querySelectorAll('{GRUPPE}, {EINTRAG}')].every(
    e => getComputedStyle(e).order === '0')"""


def _ordnung(page):
    return [(nr, pos) for nr, pos in page.evaluate(JS_ORDNUNG)]


def _statisch_ordnung(dom):
    return [(int(g['data-nr']), [int(e['data-pos']) for e in g.select('details.dl-eintrag')])
            for g in dom.select(GRUPPE)]


def _aufklappen(page, selektor):
    from playwright.sync_api import expect

    block = page.locator(selektor)
    if block.get_attribute('open') is None:
        block.locator('summary').first.click()
    expect(block).to_have_attribute('open', '')


def _zuklappen(page, selektor):
    from playwright.sync_api import expect

    block = page.locator(selektor)
    if block.get_attribute('open') is not None:
        block.locator('summary').first.click()
    expect(block).not_to_have_attribute('open', '')


# ---------------------------------------------------------------- Kopf und Menü

def test_kopf_hat_zurueck_link_und_nachbarn(e2):
    """Beispiel 3 (Kopf): Rückweg, Nachbarn nur aus dem eigenen Bereich, Kennzahl.

    Nächster: test_w8_detailseite_vollstaendig prüft nur Zeilen, keinen Kopf;
    nur neu: Seite ohne Rückweg zur Übersicht oder mit Nachbarn aus einem fremden Bereich.
    Grenze: alle 37 Seiten verlangen nur Kopf; Kennzahlen nur auf den zwei E2-Seiten.
    """
    slugs = _alle_slugs()
    # W13 E6: acht Detailseiten in Bereich 7 kommen dazu (37 + 8).
    assert len(slugs) == 45
    for slug in slugs:
        kopf = e2.dom(slug).select('.detail-kopf')
        assert len(kopf) == 1, f'{slug}: genau ein .detail-kopf erwartet, gefunden {len(kopf)}'
        zurueck = kopf[0].select_one('a[href="/uebersicht"]')
        assert zurueck is not None and 'Zur Übersicht' in zurueck.get_text(), f'{slug}: Rückweg fehlt'
        erwartet = {'/' + s for s in slugs if s != slug and _bereich(s) == _bereich(slug)}
        ist = {a['href'] for a in kopf[0].select('nav.dk-nachbarn a[href]')} - {'/' + slug}
        assert ist == erwartet, f'{slug}: Nachbarn weichen ab (fehlt {erwartet - ist}, fremd {ist - erwartet})'
    for slug in E2_SEITEN:
        kennzahlen = [k.get_text(' ', strip=True) for k in e2.dom(slug).select('.detail-kopf .dk-kennzahl')]
        assert any(re.search(r'\b45\b', k) for k in kennzahlen), f'{slug}: keine Kennzahl nennt 45 Handgriffe: {kennzahlen}'


def test_menue_alle_seiten_nennt_alle_detailseiten(e2):
    """Plan E2 Kopf: nach dem Abschalten der Menüleiste bleibt jede der 37 Seiten erreichbar.

    Nächster: keiner (Suche nach 'alle-seiten' in tests/: kein Treffer);
    nur neu: eine Detailseite fehlt im Menü oder das Menü liegt außerhalb des Kopfes.
    """
    slugs = _alle_slugs()
    for slug in slugs:
        menue = e2.dom(slug).select('.detail-kopf details.alle-seiten')
        assert len(menue) == 1, f'{slug}: genau ein Menü "Alle Seiten" im Kopf erwartet'
        ziele = {a['href'] for a in menue[0].select('a[href]')}
        fehlen = {'/' + s for s in slugs} - ziele
        assert not fehlen, f'{slug}: Menü nennt nicht {sorted(fehlen)}'


# ---------------------------------------------------------------- Liste (ohne JavaScript)

@pytest.mark.parametrize('slug', E2_SEITEN)
def test_gruppen_je_ticket_zaehlen_alle_datensaetze(e2, slug):
    """Beispiel 5: 45 Handgriffe an 21 Tickets, keiner verloren oder doppelt, auch am geschlossenen Ticket.

    Nächster: test_w8_detailseite_vollstaendig zählt <tr> der alten Tabelle;
    nur neu: Gruppen/Einträge verloren (z. B. nur 5 Kurzliste), doppelt oder falsch zugeordnet.
    """
    dom = e2.dom(slug)
    zeilen = e2.zeilen
    gruppen = dom.select(GRUPPE)
    eintraege = dom.select(EINTRAG)
    assert len(eintraege) == 45, f'{slug}: {len(eintraege)} statt 45 Einträge'
    assert sorted(int(e['data-pos']) for e in eintraege) == list(range(45))
    assert len(gruppen) == 21
    assert {int(g['data-nr']) for g in gruppen} == {z['nr'] for z in zeilen}
    for g in gruppen:
        nr = int(g['data-nr'])
        eigene = [i for i, z in enumerate(zeilen) if z['nr'] == nr]
        assert int(g['data-anzahl']) == len(eigene) == len(g.select('details.dl-eintrag')), nr
        assert int(g['data-pos']) == eigene[0], f'Gruppe {nr}: Quellposition des ersten Eintrags'
        assert {int(e['data-pos']) for e in g.select('details.dl-eintrag')} == set(eigene), nr
    for e in eintraege:
        z = zeilen[int(e['data-pos'])]
        assert (int(e['data-nr']), int(e['data-alter'])) == (z['nr'], z['alter_tage'])
    geschlossen = next(e for e in eintraege if int(e['data-nr']) == 9003)
    assert 'Am geschlossenen Ticket' in geschlossen.get_text()


def test_gruppe_bleibt_stabil_bei_gleichem_alter(e2):
    """Beispiel 17: Ausgangsreihenfolge im Template; gleich alte bleiben in Quellreihenfolge.

    Nächster: test_fenster_alle_arten_gleiche_felder_wie_vorher (andere Naht, keine Liste);
    nur neu: ein im Template instabil sortierter Gleichstand (Einträge 0 und 2, Tickets 9001/9004/9005).
    """
    for slug in E2_SEITEN:
        dom = e2.dom(slug)
        wahl = dom.select_one('select.dl-reihenfolge option[selected]') or dom.select_one('select.dl-reihenfolge option')
        modus = wahl['value'] if wahl else 'alt'
        assert modus in ('alt', 'neu'), f'{slug}: Ausgangsreihenfolge {modus!r} ist weder alt noch neu'
        assert _statisch_ordnung(dom) == _modell(e2.zeilen, modus), f'{slug}: Reihenfolge ohne JavaScript ({modus})'
    gleichstand = [(a, b) for a in range(45) for b in range(a + 1, 45)
                   if e2.zeilen[a]['nr'] == e2.zeilen[b]['nr']
                   and e2.zeilen[a]['alter_tage'] == e2.zeilen[b]['alter_tage']]
    assert (0, 2) in gleichstand  # der Test ist nicht leer: gleich alte Einträge im selben Ticket gibt es


def test_gruppe_ohne_titel_zeigt_nummer(e2):
    """Plan E2 Seiten: ohne ticket_titel (E3 liefert ihn) zeigt die Gruppe die Nummer und bleibt.

    Nächster: keiner (Suche 'ticket_titel' in tests/: kein Treffer);
    nur neu: Gruppe verschwindet oder hat leere/kaputte Überschrift (None, null, undefined).
    """
    assert not next(z for z in e2.zeilen if z['nr'] == 9002).get('ticket_titel')
    for slug in E2_SEITEN:
        dom = e2.dom(slug)
        for nr in (9002, 9003, 9005, 9100):  # Ein-Eintrag-Ticket, geschlossenes, ohne Titel, Füll-Ticket
            gruppe = dom.select_one(f'{GRUPPE}[data-nr="{nr}"]')
            assert gruppe is not None, f'{slug}: Gruppe {nr} ohne Titel fehlt'
            kopf = gruppe.select_one('summary').get_text(' ', strip=True)
            assert str(nr) in kopf, f'{slug}: Gruppe {nr} zeigt nicht ihre Nummer: {kopf!r}'
            assert not re.search(r'\b(None|null|undefined|nan)\b', kopf, re.IGNORECASE), kopf


def test_text_aus_daten_ist_escaped_in_detailzeilen(e2):
    """Beispiel 5: Programmcode in Wortlaut, Kurzfassung, Befehl, Warum und Titel steht als Text da.

    Nächster: test_echte_glance_templates_escape_kommentare_und_fenster (Kommentare, Fenster);
    nur neu: ungeschützte Ausgabe in der neuen Liste (<script>/<img> als Element statt Text).
    """
    for slug in E2_SEITEN:
        liste = e2.dom(slug).select_one('.detail-liste')
        assert liste is not None, f'{slug}: .detail-liste fehlt'
        assert not liste.select('script, img'), f'{slug}: Programmcode wurde zu Elementen'
        assert not [b for b in liste.find_all('b') if b.get_text() == 'fett']
        assert not [i for i in liste.find_all('i') if i.get_text() in ('nur', 'kurz')]
        text = liste.get_text()
        for muss in ('<script>window.__xss = 1</script> & <b>fett</b>', '<script>window.__xss = 4</script>',
                     'Weil <i>nur</i> Hans', '<img src=x onerror="window.__xss = 2"> & <i>kurz</i>'):
            assert muss in text, f'{slug}: {muss!r} steht nicht als Text da'
    roh = e2.html(E2_SEITEN[0])
    assert '<script>window.__xss' not in roh and '<img src=x onerror' not in roh


def test_ohne_javascript_alles_im_dom(e2):
    """Beispiel 4: ohne cockpit.js jede Gruppe und jeden Eintrag per Klick aufklappen und alles lesen.

    „Ohne JavaScript“ heißt hier (Entscheid Ticket-Sitzung): unser Zusatzskript cockpit.js lädt nicht; Glances
    eigenes page.js läuft, denn ganz ohne JavaScript zeigt Glance v0.8.8 jede Seite leer („Loading“, auch heute).
    Nächster: test_w8_detailseite_vollstaendig (statisches HTML, kein Klick);
    nur neu: Inhalt der neuen Liste hängt an cockpit.js, Gruppen oder Einträge lassen sich ohne Skript nicht öffnen,
    wirkungslose Bedienteile (Suche, Auswahl, Ansicht, Alle auf/zu) stehen sichtbar da.
    Grenze: Edge (Playwright), Anfrage nach cockpit.js per page.route abgebrochen und als abgebrochen belegt.
    """
    from playwright.sync_api import expect

    for slug in E2_SEITEN:
        with _browser() as page:
            abgebrochen = []
            page.route('**/cockpit.js*', lambda route: route.abort())
            page.on('requestfailed', lambda r, liste=abgebrochen: liste.append(r.url) if 'cockpit.js' in r.url else None)
            _liste_laden(page, e2, slug)
            assert abgebrochen, f'{slug}: cockpit.js wurde nie angefragt/abgebrochen, der Test prüfte nichts'
            sichtbar = page.evaluate("""() => [...document.querySelectorAll(
                'input[type=search], select.dl-reihenfolge, button.dl-ansicht, button.dl-alle')]
                .filter(e => e.getClientRects().length > 0).map(e => e.outerHTML.slice(0, 60))""")
            assert not sichtbar, f'{slug}: ohne cockpit.js sichtbares, wirkungsloses Bedienteil: {sichtbar}'
            assert page.locator(GRUPPE).count() == 21 and page.locator(EINTRAG).count() == 45
            assert page.evaluate(f"() => [...document.querySelectorAll('{GRUPPE}')].every(g => g.open)"), \
                f'{slug}: Gruppen stehen beim Laden nicht alle offen'
            assert page.evaluate(f"() => [...document.querySelectorAll('{EINTRAG}')].every(e => !e.open)"), \
                f'{slug}: Einträge stehen beim Laden nicht alle zu'
            for nr in (9001, 9004):
                gruppe = f'{GRUPPE}[data-nr="{nr}"]'
                page.locator(gruppe + ' summary').first.click()
                expect(page.locator(gruppe)).not_to_have_attribute('open', '')
                page.locator(gruppe + ' summary').first.click()
                expect(page.locator(gruppe)).to_have_attribute('open', '')
            for pos in (0, 4):
                eintrag = f'{EINTRAG}[data-pos="{pos}"]'
                page.locator(eintrag + ' summary').first.click()
                expect(page.locator(eintrag)).to_have_attribute('open', '')
                z = e2.zeilen[pos]
                text = page.locator(eintrag).inner_text()
                for muss in (z['text'], z['befehl'], z['warum_nur_hans']):
                    assert muss in text, f'{slug}: Eintrag {pos} zeigt ohne cockpit.js nicht {muss!r}'
                expect(page.locator(eintrag + f' a[href="{z["url"]}"]')).to_be_visible()


def test_kein_schreibweg_auf_detailseiten(e2):
    """Beispiel 15 (Z5): kein Formular, kein Schreib-Request auf Detailseiten; nur Ansicht.

    Absicherung: darf grün sein, solange nichts Schreibendes gebaut wurde.
    Nächster: test_z5_nur_get_und_kein_browser_schreibweg (nur Quelltext der Vorlage);
    nur neu: <form>, Absende-Knopf oder Nicht-GET-Request auf den gerenderten Seiten.
    """
    for slug in _alle_slugs():
        dom = e2.dom(slug)
        assert not dom.select('form, input[type=submit], button[type=submit], [formaction], [method], [action]'), slug
        fremd = [i for i in dom.select('input') if i.get('type') != 'search']
        assert not fremd, f'{slug}: unerwartetes Eingabefeld {fremd}'
    anfragen = []
    with _browser() as page:
        page.on('request', lambda r: anfragen.append((r.method, r.url, r.post_data)))
        page.goto(e2.url + '/hg_tab-detail')
        page.wait_for_selector('.dl-bedienung:not([hidden])')  # Glance liefert den Inhalt erst nach 'load'
        geklickt = 0
        for knopf in page.locator('summary').all()[:8]:
            if knopf.is_visible():  # ein zugeklapptes Elternteil verbirgt die inneren summary
                knopf.click()
                geklickt += 1
                if knopf.evaluate('k => k.parentElement.matches(".alle-seiten")'):
                    knopf.click()  # das aufgeklappte Menü liegt über der Seite: wie ein Mensch wieder schließen
    assert geklickt >= 3, f'nur {geklickt} Aufklapper geklickt'
    assert anfragen
    assert all(m == 'GET' and p is None for m, _, p in anfragen), [a for a in anfragen if a[0] != 'GET']
    assert all(u.startswith(e2.url) for _, u, _ in anfragen), 'Anfrage außerhalb des lokalen Cockpits'


# ---------------------------------------------------------------- Startseite und Seitenbestand

def test_startseite_bereich1_unveraendert(e2, tmp_path):
    """Beispiel 16: Bereich 1 der Startseite ist gegenüber dem Stand vor E1 ganz gleich (gleiche Daten).

    Absicherung: darf grün sein. Nächster: test_w12_bereich1_und_alle_details_gleich_auf_fixture
    (Vergleich gegen e989a38815 auf anderer Fixture);
    nur neu: Nebenwirkung von E2 auf Bereich 1 mit den E2-Handgriffen (Gruppenliste, 45 Zeilen).
    Vergleichsstand a7201dd1e4 liegt auf origin/main.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        (alt / pfad).write_text(_git_datei('tools/cockpit/' + pfad), encoding='utf-8')
    daten = e2.ziel / 'assets/daten'
    zeiten = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
              for p in daten.glob('*.json') if p.stem != 'index'}

    def lesen(url):
        def bereit():
            html = bestand.http(url + '/api/pages/uebersicht/content/')
            teile = bestand.Seite(html).teile
            return html if teile and all(t.get('data-erzeugt') == zeiten[t['data-quelle']]
                                         for t in teile if t['data-quelle']) else None
        return bestand.warte_auf(bereit, 'W14 E2 wartet auf identische Fixture-Daten')

    with _vorlage(alt), bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in daten.glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        neu, basis = lesen(e2.url), lesen(alt_url)
    kacheln = [t['data-id'] for t in bestand.Seite(neu).teile if t['data-area'] == '1']
    assert len(kacheln) >= 10
    for ident in kacheln:
        assert bestand.kachel_html(neu, ident) == bestand.kachel_html(basis, ident), ident


ETAPPEN = {  # Bauplan „Die Seiten je Etappe“ und E4 bis E10; 2 + 4 + 3 + 3 + 4 + 5 + 4 + 12 = 37
    'E2': ['hg_tab', 'h_kpi'],
    'E4': ['w_kpi', 'w_tab', 'wv_kpi', 'wv_tab'],
    'E5': ['hp_kpi', 'hz_prot', 'ht_tafel'],
    'E6': ['ti_zuletzt', 'vg_liste', 'vg_ideen'],
    'E7': ['ro_tab', 'ro_meld', 'ro_alle', 'gl_tab'],
    'E8': ['te_mut', 'te_quar', 'te_ci', 'sy_dienste', 'sy_kenn'],
    'E9': ['ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste'],
    'E10': ['hz_halt', 'hz_alter', 'wv_art', 'ro_faelle', 'mo_prog', 'mo_konto', 'mo_hinweis', 'gl_aus',
            'sy_top5', 'ho_ev', 'ti_marken', 'ti_notw'],
    # W13 E6: Bereich 7 (#5171), Aufbau prueft test_cockpit_seite::test_e6_*.
    'W13E6': ['rk_zahlt', 'rk_voll', 'rk_bringt', 'ke_woche', 'ke_modelle', 'ke_nein', 'ke_merge', 'ke_runden'],
}


def test_seitenbestand_je_etappe_genau_einmal():
    """W14-A6: jede der 37 Detailseiten steht in genau einer Etappe.

    Absicherung: darf grün sein. Nächster: test_konfiguration_12_bereiche_60_teile_und_zweite_seite
    (zählt Kacheln, keine Seiten je Etappe);
    nur neu: eine Seite fehlt in der Etappen-Zuordnung, steht in zwei Etappen oder ist unbekannt.
    """
    zuordnung = [f'{teil}-detail' for teile in ETAPPEN.values() for teil in teile]
    ist = _alle_slugs()
    # W13 E6: acht Detailseiten in Bereich 7 kommen dazu (37 + 8).
    assert len(ist) == 45
    assert sorted(zuordnung) == sorted(ist), (
        f'ohne Etappe: {sorted(set(ist) - set(zuordnung))}; doppelt/unbekannt: '
        f'{sorted(s for s in set(zuordnung) if zuordnung.count(s) > 1 or s not in ist)}')
    assert [f'{t}-detail' for t in ETAPPEN['E2']] == list(E2_SEITEN)


# ---------------------------------------------------------------- Umsortieren und Suche (Browser)

def test_umsortieren_stellt_dom_um(e2):
    """Plan E2 Liste: die Auswahl stellt dieselben DOM-Knoten um, kein Ein-/Ausblenden, kein Neubau.

    Nächster: keiner (Suche 'dl-reihenfolge' in tests/: kein Treffer);
    nur neu: Auswahl ohne Wirkung, CSS-order statt DOM, ausgeblendete Elemente, Neubau der Knoten, ausgeführter Programmcode.
    Grenze: Reihenfolge der Gruppen und der Einträge je Gruppe; Gleichstand: eigener Test.
    """
    bestand_pos = sorted((nr, sorted(pos)) for nr, pos in _modell(e2.zeilen, 'nr'))
    with _browser() as page:
        _liste_laden(page, e2)
        page.evaluate(f"""() => document.querySelectorAll('{GRUPPE}, {EINTRAG}').forEach(
            e => {{ e.__ks_marke = e.tagName + e.dataset.nr + '/' + e.dataset.pos; }})""")
        vorher = _ordnung(page)
        for modus in ('neu', 'nr', 'alt', 'neu'):
            page.select_option('select.dl-reihenfolge', modus)
            ist = _ordnung(page)
            assert ist != vorher, f'{modus}: Reihenfolge im DOM unverändert'
            assert sorted((nr, sorted(pos)) for nr, pos in ist) == bestand_pos, f'{modus}: Elemente gingen verloren oder kamen dazu'
            if modus == 'nr':
                assert ist == _modell(e2.zeilen, 'nr'), 'nr: nicht aufsteigend nach Nummer, Einträge in Quellreihenfolge'
            else:
                vz = -1 if modus == 'alt' else 1
                wahl = max if modus == 'alt' else min
                alter = {i: z['alter_tage'] for i, z in enumerate(e2.zeilen)}
                gruppenkey = [vz * wahl(alter[i] for i in pos) for _, pos in ist]
                assert gruppenkey == sorted(gruppenkey), f'{modus}: Gruppen nicht nach Alter geordnet'
                for _, pos in ist:
                    keys = [vz * alter[i] for i in pos]
                    assert keys == sorted(keys), f'{modus}: Einträge nicht nach Alter'
            assert all(page.evaluate(JS_MARKEN)), f'{modus}: Knoten wurden neu gebaut statt umgestellt'
            assert page.evaluate(JS_ORDER_CSS), f'{modus}: Reihenfolge nur über CSS order'
            assert len(page.evaluate(JS_SICHTBAR)) == 21, f'{modus}: Gruppen ausgeblendet'
            vorher = ist
        assert page.evaluate('window.__xss') is None, 'Programmcode aus den Daten wurde ausgeführt'


def test_umsortieren_gleiches_alter_behaelt_ausgangsreihenfolge(e2):
    """Beispiel 17: gleich alte Gruppen und Einträge bleiben in der Quellreihenfolge, auch nach Hin und Her.

    Nächster: test_gruppe_bleibt_stabil_bei_gleichem_alter (nur die Ausgangsansicht ohne JavaScript);
    nur neu: Umsortieren dreht Gleichstände um (z. B. reverse statt stabil), Einträge 0 und 2, Tickets 9001/9004/9005.
    """
    with _browser() as page:
        _liste_laden(page, e2)
        for modus in ('neu', 'alt', 'neu', 'alt'):
            page.select_option('select.dl-reihenfolge', modus)
            assert _ordnung(page) == _modell(e2.zeilen, modus), f'Reihenfolge nach {modus} weicht ab'
        ist = dict(_ordnung(page))
        assert ist[9001].index(0) < ist[9001].index(2)
        folge = [nr for nr, _ in _ordnung(page)]
        assert folge.index(9001) < folge.index(9005)  # beide: ältester Eintrag 5, Gleichstand = Quellreihenfolge


def test_umsortieren_behaelt_offene_und_suche(e2):
    """Beispiel 17: aufgeklappte Gruppe und Eintrag bleiben offen, zugeklappte zu, die Suche zeigt weiter nur Treffer.

    Nächster: keiner (Suche 'input[type=search]' in tests/: kein Treffer);
    nur neu: Umsortieren schließt Gruppen, öffnet andere oder hebt den Suchfilter auf.
    """
    with _browser() as page:
        _liste_laden(page, e2)
        _aufklappen(page, f'{GRUPPE}[data-nr="9001"]')
        _aufklappen(page, f'{EINTRAG}[data-pos="0"]')
        _zuklappen(page, f'{GRUPPE}[data-nr="9005"]')
        page.fill('input[type=search]', 'gleich alt')
        page.wait_for_function(f"() => ({JS_SICHTBAR})().length === 2")
        treffer = {9001, 9005}
        for modus in ('neu', 'nr', 'alt', 'neu'):
            page.select_option('select.dl-reihenfolge', modus)
            assert set(page.evaluate(JS_SICHTBAR)) == treffer, f'{modus}: Suche zeigt nicht mehr nur ihre Treffer'
            assert page.locator(f'{GRUPPE}[data-nr="9001"]').get_attribute('open') is not None, f'{modus}: Gruppe 9001 zu'
            assert page.locator(f'{EINTRAG}[data-pos="0"]').get_attribute('open') is not None, f'{modus}: Eintrag 0 zu'
            # Umgestellt (Review c5c160c96e5c): die Suche öffnet die zugeklappte Gruppe 9005, damit ihr Treffer
            # sichtbar ist; vorher verlangte die Zeile, dass sie zu bleibt. Nach dem Löschen der Suche: wieder zu.
            assert page.locator(f'{GRUPPE}[data-nr="9005"]').get_attribute('open') is not None, f'{modus}: Gruppe 9005 zu'
            assert page.locator(f'{EINTRAG}[data-pos="6"]').is_visible(), f'{modus}: Treffer in 9005 unsichtbar'
            assert page.locator(f'{EINTRAG}[data-pos="0"]').is_visible()
            assert page.locator(f'{EINTRAG}[data-pos="2"]').is_visible()
            assert not page.locator(f'{EINTRAG}[data-pos="7"]').is_visible(), f'{modus}: Nicht-Treffer wieder da'
            folge = [nr for nr, _ in _ordnung(page) if nr in treffer]
            assert folge == [9001, 9005]  # nr aufsteigend; sonst Gleichstand der Gruppen: Quellreihenfolge
        page.fill('input[type=search]', '')
        assert page.locator(f'{GRUPPE}[data-nr="9005"]').get_attribute('open') is None, 'Gruppe 9005 nach der Suche offen'


def _modell_alter(zeilen, modus):
    """Alters-Ansicht: alle Einträge flach; Gleichstand Quellreihenfolge."""
    schluessel = {'alt': lambda i: (-zeilen[i]['alter_tage'], i), 'neu': lambda i: (zeilen[i]['alter_tage'], i),
                  'nr': lambda i: (zeilen[i]['nr'], i)}[modus]
    return sorted(range(len(zeilen)), key=schluessel)


JS_FLACH = f"""() => [...document.querySelectorAll('{EINTRAG}')].filter(e => e.getClientRects().length > 0).map(e => {{
    const t = e.querySelector('summary .dl-ticket');
    return [Number(e.dataset.pos), e.parentElement.matches('.detail-liste'), t ? t.textContent : '',
            t ? t.getClientRects().length > 0 : false, Number(e.dataset.nr)]; }})"""
JS_GEDRUECKT = "() => [...document.querySelectorAll('button.dl-ansicht')].map(b => [b.dataset.ansicht, b.getAttribute('aria-pressed')])"


def test_ansicht_alle_nach_alter_und_zurueck(e2):
    """Entwurf handgriffe_neu.png: „Alle nach Alter“ zeigt alle Einträge flach nach Alter, „Nach Ticket“ stellt zurück.

    Nächster: test_umsortieren_stellt_dom_um (nur Gruppen-Ansicht, kein Wechsel der Ansicht);
    nur neu: Ansicht ohne Wirkung, Einträge verloren oder doppelt, Ticket-Nummer nicht sichtbar,
    Suche gilt nicht in der Alters-Ansicht, Gleichstand umgedreht, Rückweg legt Einträge in falsche Gruppen.
    """
    alle = sorted(range(45))
    with _browser() as page:
        _liste_laden(page, e2)
        assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'true'], ['alter', 'false']]
        page.evaluate(f"""() => document.querySelectorAll('{GRUPPE}, {EINTRAG}').forEach(
            e => {{ e.__ks_marke = e.tagName + e.dataset.nr + '/' + e.dataset.pos; }})""")
        for modus in ('alt', 'neu', 'nr'):
            page.select_option('select.dl-reihenfolge', modus)
            page.click('button.dl-ansicht[data-ansicht="alter"]')
            assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'false'], ['alter', 'true']]
            sicht = page.evaluate(JS_FLACH)
            assert [z[0] for z in sicht] == _modell_alter(e2.zeilen, modus), f'{modus}: Alters-Ansicht Reihenfolge'
            for pos, flach, ticket, sichtbar, nr in sicht:
                assert flach and sichtbar and f'#{e2.zeilen[pos]["nr"]}' in ticket, (modus, pos, ticket)
            assert all(page.evaluate(JS_MARKEN)), f'{modus}: Knoten neu gebaut'
            page.click('button.dl-ansicht[data-ansicht="ticket"]')
            assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'true'], ['alter', 'false']]
            assert _ordnung(page) == _modell(e2.zeilen, modus), f'{modus}: Rückweg stellt nicht alle Einträge in ihre Gruppe'
            assert sorted(p for _, pos in _ordnung(page) for p in pos) == alle
            assert all(page.evaluate(JS_MARKEN)), f'{modus}: Knoten nach Rückweg neu gebaut'
        page.select_option('select.dl-reihenfolge', 'alt')
        page.fill('input[type=search]', 'gleich alt')
        page.wait_for_function(f"() => ({JS_SICHTBAR})().length === 2")
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        treffer = [i for i in _modell_alter(e2.zeilen, 'alt') if i in (0, 2, 6)]
        assert [z[0] for z in page.evaluate(JS_FLACH)] == treffer, 'Suche gilt in der Alters-Ansicht nicht'
        page.click('button.dl-ansicht[data-ansicht="ticket"]')
        assert set(page.evaluate(JS_SICHTBAR)) == {9001, 9005}
        assert sorted(p for _, pos in _ordnung(page) for p in pos) == alle


def test_alle_auf_und_zuklappen(e2):
    """Entwurf handgriffe_neu.png: „Alle aufklappen / Alle zuklappen“ wirkt auf alle Einträge, ohne Verlust.

    Nächster: test_umsortieren_behaelt_offene_und_suche (einzelne offene Elemente, kein Sammelknopf);
    nur neu: Knopf ohne Wirkung, öffnet/schließt nur einen Teil, ändert Zahl der Einträge oder hebt die Suche auf.
    """
    alle_offen = f"() => [...document.querySelectorAll('{EINTRAG}')].every(e => e.open)"
    alle_zu = f"() => [...document.querySelectorAll('{EINTRAG}')].every(e => !e.open)"
    with _browser() as page:
        _liste_laden(page, e2)
        assert page.evaluate(alle_zu)
        page.click('button.dl-alle[data-alle="auf"]')
        assert page.evaluate(alle_offen), 'nicht alle Einträge offen'
        assert page.locator(EINTRAG).count() == 45 and page.locator(GRUPPE).count() == 21
        page.click('button.dl-alle[data-alle="zu"]')
        assert page.evaluate(alle_zu), 'nicht alle Einträge zu'
        assert page.locator(EINTRAG).count() == 45
        page.fill('input[type=search]', 'gleich alt')
        page.wait_for_function(f"() => ({JS_SICHTBAR})().length === 2")
        page.click('button.dl-alle[data-alle="auf"]')
        for pos in (0, 2, 6):
            assert page.locator(f'{EINTRAG}[data-pos="{pos}"]').get_attribute('open') is not None, pos
        assert set(page.evaluate(JS_SICHTBAR)) == {9001, 9005}
        assert not page.locator(f'{EINTRAG}[data-pos="7"]').is_visible(), 'Nicht-Treffer durch „auf“ wieder sichtbar'
        page.click('button.dl-alle[data-alle="zu"]')
        for pos in (0, 2, 6):
            assert page.locator(f'{EINTRAG}[data-pos="{pos}"]').get_attribute('open') is None, pos
        assert set(page.evaluate(JS_SICHTBAR)) == {9001, 9005}
        assert page.locator(EINTRAG).count() == 45


# ---------------------------------------------------------------- Kurzzeile

def _kurz(e2, pos, slug='hg_tab-detail'):
    eintrag = e2.dom(slug).select_one(f'{EINTRAG}[data-pos="{pos}"]')
    assert eintrag is not None, f'Eintrag {pos} fehlt'
    zeile = eintrag.select_one('summary .dl-kurz')
    assert zeile is not None, f'Eintrag {pos}: keine Kurzzeile (.dl-kurz in der summary)'
    marken = [m.get_text(strip=True) for m in eintrag.select('summary .dl-marke')]
    return ' '.join(zeile.get_text().split()), marken


@pytest.mark.parametrize('slug', E2_SEITEN)
def test_kurzzeile_ohne_kurztext_zeigt_rohtext_mit_marke(e2, slug):
    """Beispiel 6: ohne Kurzfassung (null, leer, fehlend) steht der Rohtext mit der Marke „Rohtext“ da.

    Nächster: keiner (Suche 'kurz_text' in tests/: kein Treffer);
    nur neu: Kurzzeile leer, mit dem Wort null/None oder ohne Marke bei fehlender Kurzfassung.
    """
    for pos in (1, 3, 6):  # fehlend, null, leerer Text (trotz kurz_aktuell true)
        zeile, marken = _kurz(e2, pos, slug)
        assert zeile == e2.zeilen[pos]['text'], f'Eintrag {pos}: Kurzzeile {zeile!r}'
        assert marken == [MARKE_ROH], f'Eintrag {pos}: Marken {marken}'


def test_kurzzeile_aktuell_zeigt_kurzfassung(e2):
    """Beispiel 6: kurz_aktuell true mit Text zeigt die Kurzfassung, nicht den Rohtext.

    Nächster: keiner; nur neu: die Kurzfassung wird ignoriert oder immer der Rohtext gezeigt.
    """
    zeile, marken = _kurz(e2, 0)
    assert zeile == 'Kurzfassung eins'
    assert 'Gleich alt eins' not in zeile
    assert not set(marken) & {MARKE_ROH, MARKE_VERALTET}, f'zu Unrecht markiert: {marken}'


def test_kurzzeile_veraltet_oder_unklar_zeigt_rohtext_mit_marke(e2):
    """Beispiel 6: false, null oder fehlendes kurz_aktuell zeigt den Rohtext mit „Kurzfassung veraltet“.

    Nächster: keiner; nur neu: eine ungeprüfte Kurzfassung steht als Kurzzeile (false, null, fehlend, je ein Eintrag).
    """
    for pos in (2, 5, 7):  # false, null, Feld fehlt
        zeile, marken = _kurz(e2, pos)
        assert zeile == e2.zeilen[pos]['text'], f'Eintrag {pos}: Kurzzeile {zeile!r}'
        assert e2.zeilen[pos]['kurz_text'] not in zeile
        assert marken == [MARKE_VERALTET], f'Eintrag {pos}: Marken {marken}'


def test_kurzzeile_escaped(e2):
    """Schnittstelle zur Kurzzeile: alle Texte escaped, in Rohtext- wie Kurzfassungs-Zweig.

    Nächster: test_text_aus_daten_ist_escaped_in_detailzeilen (Liste als Ganzes, ohne Blick auf die Kurzzeile);
    nur neu: Kurzzeile gibt <script>/<img> als Element aus (Rohtext-Zweig Eintrag 4, Kurzfassungs-Zweig Eintrag 8).
    """
    dom = e2.dom('hg_tab-detail')
    for pos, soll in ((4, XSS_TEXT), (8, XSS_KURZ)):
        eintrag = dom.select_one(f'{EINTRAG}[data-pos="{pos}"]')
        assert eintrag is not None, f'Eintrag {pos} fehlt'
        kurz = eintrag.select_one('summary .dl-kurz')
        assert kurz is not None and not kurz.select('*'), f'Eintrag {pos}: Kurzzeile enthält Elemente'
        assert kurz.get_text().strip() == soll, f'Eintrag {pos}: {kurz.get_text()!r}'


# ===========================================================================
# W14 E2, Funde aus dem Code-Review (Volltexte _runtime/audit/5201/{5e65a4f84120,ae866f581d4e,294fa090e429}):
# Suche, Neuladen, schmale Breite, Ticket-Zustand, unbekanntes Alter, Ausfall der Quelle.
# Hilfen schreiben Quelldateien des Fixtures um und stellen sie danach zurück (try/finally).
# ===========================================================================
def _zeile(i, nr, alter, text, **extra):
    return {'nr': nr, 'text': text, 'alter_tage': alter, 'ticket_offen': True,
            'befehl': f'python scripts/halte_tafel.py abhaken --ticket {nr} --nummer {i}',
            'warum_nur_hans': f'Nur Hans kann Zugang {i} freigeben',
            'url': f'https://github.com/Hans-Henschel/kalter-stern/issues/{nr}#issuecomment-{9000 + i}', **extra}


def _halte_schreiben(e2, zeilen=None, *, zustand_fehler=None, rest=None):
    """Schreibt halte.json mit der echten Sammler-Ableitung; ohne Zeilen die Fixture-Zeilen."""
    zeilen = e2.zeilen if zeilen is None else zeilen
    pfad = e2.ziel / 'assets/daten/halte.json'
    huelle = json.loads(pfad.read_text(encoding='utf-8'))
    daten = huelle['daten']
    daten['handgriffe'] = [dict(z) for z in zeilen]
    daten['offen_gesamt'] = len(zeilen) + len(daten['protokolle'])
    cq.halte_auswahl(daten)
    daten['ticketzustand_fehler'] = zustand_fehler
    huelle.update(rest or {})
    huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
    bestand.ce.json_schreiben(pfad, huelle)
    return huelle['erzeugt_um']


def _warte_eintraege(e2, anzahl, erzeugt):
    """Wartet auf genau die geschriebene Lage: Glance liest eine Quelle nur einmal je Sekunde neu, die Zahl der
    Einträge allein erkennt eine Änderung ohne andere Zeilenzahl (z. B. nur ticketzustand_fehler) nicht.
    Jede Seite hat ihren eigenen Zwischenspeicher, darum wird auf jede E2-Seite gewartet."""
    for slug in E2_SEITEN:
        def da(slug=slug):
            html = bestand.http(f'{e2.url}/api/pages/{slug}/content/')
            dom = _dom(html)
            kopf = dom.select_one('.detail-kopf')
            if kopf is None or dom.select_one('.detail-liste') is None:  # nie da: nicht auf eine Übernahme warten
                _markup_fehlt('.detail-kopf/.detail-liste', slug)
            return html.count('class="dl-eintrag"') == anzahl and kopf.get('data-erzeugt') == erzeugt
        bestand.warte_auf(da, f'Seite {slug} zeigt nicht die geschriebene Lage ({anzahl} Einträge, Stand {erzeugt})')


@contextmanager
def _halte_umgestellt(e2, zeilen, **kw):
    try:
        _warte_eintraege(e2, len(zeilen), _halte_schreiben(e2, zeilen, **kw))
        yield
    finally:
        _warte_eintraege(e2, 45, _halte_schreiben(e2))


def _sichtbare_eintraege(page):
    return page.evaluate(f"""() => [...document.querySelectorAll('{EINTRAG}')]
        .filter(e => e.getClientRects().length > 0).map(e => Number(e.dataset.pos))""")


def _zaehler(page):
    treffer = re.search(r'(\d+) von (\d+)', page.locator('output.dl-zaehler').inner_text())
    assert treffer, 'Zähler „<n> von <m> Handgriffen“ fehlt'
    return int(treffer[1]), int(treffer[2])


# ---------------------------------------------------------------- Suche

SUCHWORTE = ('kommentar', 'original', 'wortlaut', 'rohtext', '5 tage', 'alpha-ticket', '9002',
             'ältester', 'ticket offen')  # die letzten zwei stehen nur in Beschriftungen, nie in Daten


def _suchtreffer(zeilen, wort):
    felder = ('text', 'kurz_text', 'warum_nur_hans', 'befehl', 'nr', 'ticket_titel')
    return [i for i, z in enumerate(zeilen)
            if any(wort in str(z.get(f) or '').casefold() for f in felder)]


def test_suche_findet_nur_daten(e2):
    """Review: die Suche liest nur die Daten des Eintrags, nie Beschriftungen, Marken oder Gruppenkopf.

    Nächster: test_umsortieren_behaelt_offene_und_suche (Suche „gleich alt“, steht nur in Daten);
    nur neu: Suche trifft „Kommentar“ (Link-Text), „Wortlaut“/„Original“ (Überschriften), „Rohtext“ (Marke),
    „5 Tage“ (Gruppenkopf/Alter) und lässt damit fast alle Einträge stehen; falscher Zähler.
    Grenze: Fixture-Daten; Groß-/Kleinschreibung nur mit Kleinbuchstaben; keine Umlaut-Faltung geprüft.
    """
    for wort in SUCHWORTE[:7]:
        assert _suchtreffer(e2.zeilen, wort), f'Testdaten haben keinen Treffer für {wort!r}'
    for wort in SUCHWORTE[7:]:
        assert not _suchtreffer(e2.zeilen, wort)
    with _browser() as page:
        _liste_laden(page, e2)
        for wort in SUCHWORTE:
            page.fill('input[type=search]', wort)
            erwartet = _suchtreffer(e2.zeilen, wort)
            assert sorted(_sichtbare_eintraege(page)) == erwartet, f'Suche {wort!r}: falsche Einträge'
            assert _zaehler(page) == (len(erwartet), 45), f'Suche {wort!r}: Zähler'


# ---------------------------------------------------------------- Neuladen

NEULADEN_MS = 5 * 60 * 1000  # cockpit.js: setInterval(erneuern, 5 min), Wert dort NEULADEN_MS


def _neu_laden(page):
    """Löst das echte erneuern() über die Test-Uhr aus, ohne 5 Minuten zu warten; wartet auf die neue Seite.

    Der Cursor wird vorher verlassen: nach page.fill() steht er im Suchfeld, und dann lädt die Seite absichtlich
    nicht neu (test_neuladen_stoert_nicht_und_verwechselt_nichts, (b)). Die älteren Neuladen-Tests prüfen den
    Zustand nach dem Neuladen, nicht den Cursor; sie lassen ihn deshalb hier verlassen.
    """
    page.evaluate('() => { window.__vor_neuladen = true; document.activeElement && document.activeElement.blur(); }')
    page.clock.fast_forward(NEULADEN_MS + 5000)
    page.wait_for_function('() => window.__vor_neuladen === undefined')
    page.wait_for_selector(GRUPPE, state='attached')  # bei laufender Suche kann die erste Gruppe ausgeblendet sein
    page.wait_for_selector('.dl-bedienung:not([hidden])')


JS_OFFENE_URLS = f"""() => [...document.querySelectorAll('{EINTRAG}')].filter(e => e.open)
    .map(e => e.querySelector('a[href*="issuecomment"]').getAttribute('href'))"""


def test_neuladen_behaelt_ansicht_und_suche(e2):
    """Review: das Neuladen alle 5 Minuten (erneuern()) darf Suche, Reihenfolge, Ansicht und Öffnungen nicht löschen.

    Nächster: test_umsortieren_behaelt_offene_und_suche (Umsortieren, kein Neuladen);
    nur neu: Neuladen setzt die Seite auf Vorgabe zurück; ein verschobener oder verschwundener Eintrag lässt
    einen fremden aufgehen (Merken über data-pos statt über den Eintrag selbst).
    Grenze: Test-Uhr (Playwright clock) löst das echte setInterval aus; kein Echtzeit-Warten, keine anderen Browser.
    """
    with _browser() as page:
        page.clock.install()
        _liste_laden(page, e2)
        page.select_option('select.dl-reihenfolge', 'neu')
        _zuklappen(page, f'{GRUPPE}[data-nr="9005"]')
        _aufklappen(page, f'{EINTRAG}[data-pos="0"]')
        _aufklappen(page, f'{EINTRAG}[data-pos="2"]')
        page.fill('input[type=search]', 'gleich alt')
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        offene = sorted(page.evaluate(JS_OFFENE_URLS))
        assert len(offene) == 2
        _neu_laden(page)
        assert page.input_value('input[type=search]') == 'gleich alt'
        assert page.input_value('select.dl-reihenfolge') == 'neu'
        assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'false'], ['alter', 'true']]
        assert sorted(page.evaluate(JS_OFFENE_URLS)) == offene, 'geöffnete Einträge nach dem Neuladen'
        assert [p for p in _sichtbare_eintraege(page)] == [i for i in _modell_alter(e2.zeilen, 'neu') if i in (0, 2, 6)]
        assert _zaehler(page) == (3, 45)
        page.click('button.dl-ansicht[data-ansicht="ticket"]')
        # Umgestellt (Review c5c160c96e5c): unter der Suche ist 9005 wegen des Treffers offen; ob sie nach dem
        # Neuladen als „zu“ gemerkt ist, zeigt sich erst nach dem Löschen der Suche. Danach die Suche wieder setzen.
        page.fill('input[type=search]', '')
        assert page.locator(f'{GRUPPE}[data-nr="9005"]').get_attribute('open') is None, 'zugeklappte Gruppe nach Neuladen offen'
        assert page.locator(f'{GRUPPE}[data-nr="9001"]').get_attribute('open') is not None
        page.fill('input[type=search]', 'gleich alt')
        # Daten ändern sich zwischen zwei Ladungen: Position 1 verschwindet, alles dahinter rückt auf.
        ohne_eins = [z for i, z in enumerate(e2.zeilen) if i != 1]
        with _halte_umgestellt(e2, ohne_eins):
            _neu_laden(page)
            assert set(page.evaluate(JS_OFFENE_URLS)) <= set(offene), 'nach Verschiebung geht ein fremder Eintrag auf'
            assert page.input_value('input[type=search]') == 'gleich alt'
        # Der offene Eintrag selbst verschwindet: dann darf gar keiner der übrigen aufgehen.
        ohne_zwei = [z for z in e2.zeilen if z['url'] != offene[0] and z['url'] != offene[1]]
        with _halte_umgestellt(e2, ohne_zwei):
            _neu_laden(page)
            assert page.evaluate(JS_OFFENE_URLS) == [], 'ein fremder Eintrag ging auf, obwohl die offenen verschwanden'


# ---------------------------------------------------------------- schmale Breite

def test_schmal_alle_nach_alter_lesbar(e2):
    """Review: bei 400 px Breite bekommt in „Alle nach Alter“ die Kurzzeile die breite Spalte, kein Überlauf nach rechts.

    Nächster: keiner (Suche nach 'viewport' in tests/test_cockpit_detail_w14.py: nur dieser);
    nur neu: Kurzzeile in einer Winzig-Spalte neben Alter/Ticket/Warum, waagerechter Überlauf der Seite.
    Grenze: eine Breite (400 px), Edge, gemessene Pixel; Lesbarkeit der Schrift prüft nur Hans.
    """
    with _browser(viewport={'width': 400, 'height': 900}) as page:
        _liste_laden(page, e2)
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        mass = page.evaluate(f"""() => {{
            const e = document.querySelector('{EINTRAG}'), s = e.querySelector('summary');
            const breite = el => el.getBoundingClientRect().width;
            const geschwister = [...s.children].filter(c => !c.classList.contains('dl-kurz') && c.getClientRects().length > 0);
            return {{summary: breite(s), kurz: breite(s.querySelector('.dl-kurz')),
                     andere: Math.max(0, ...geschwister.map(breite)),
                     seite: document.documentElement.scrollWidth, fenster: document.documentElement.clientWidth,
                     liste: document.querySelector('.detail-liste').scrollWidth,
                     listebreit: document.querySelector('.detail-liste').clientWidth}}; }}""")
        assert mass['kurz'] >= 0.4 * mass['summary'], f'Kurzzeile zu schmal: {mass}'
        assert mass['kurz'] >= mass['andere'], f'Kurzzeile schmaler als eine Nebenspalte: {mass}'
        assert mass['seite'] <= mass['fenster'] and mass['liste'] <= mass['listebreit'], f'waagerechter Überlauf: {mass}'


# ---------------------------------------------------------------- Ticket-Zustand

@pytest.mark.parametrize('slug', E2_SEITEN)
def test_ticketzustand_unlesbar_ist_keine_null(e2, slug):
    """Review: ist der Ticket-Zustand nicht lesbar (alle ticket_offen null), sagt der Kopf das, nicht „geschlossen: 0“.

    Nächster: test_alterauswertung_rechnet_alle_zeilen_echt (Startseiten-Kennzahl, andere Aussage);
    nur neu: der Kopf der Handgriffe-Seiten zeigt 0 an geschlossenen Tickets, wo der Zustand unbekannt ist.
    Grenze: Wortlaut „Ticket-Zustand nicht lesbar“ wie auf der Startseite (glance.yml); die Fehlerursache selbst nicht.
    """
    unlesbar = [dict(z, ticket_offen=None) for z in e2.zeilen]
    with _halte_umgestellt(e2, unlesbar, zustand_fehler='gh nicht erreichbar'):
        kopf = _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/')).select_one('.detail-kopf')
        text = ' '.join(kopf.get_text(' ').split())
        assert 'Ticket-Zustand nicht lesbar' in text, f'{slug}: Kopf nennt den Ausfall nicht: {text[:300]}'
        assert 'an geschlossenen Tickets: 0' not in text, f'{slug}: unbekannter Zustand als 0 gezeigt'


# ---------------------------------------------------------------- unbekanntes Alter

def _modell_unbekannt(zeilen, modus):
    gruppen = {}
    for i, z in enumerate(zeilen):
        gruppen.setdefault(z['nr'], []).append(i)

    def eintrag(i):
        alter = zeilen[i]['alter_tage']
        return (1, 0, i) if alter is None else (0, -alter if modus == 'alt' else alter, i)

    def gruppe(nr):
        bekannt = [zeilen[i]['alter_tage'] for i in gruppen[nr] if zeilen[i]['alter_tage'] is not None]
        if not bekannt:
            return (1, 0, gruppen[nr][0])
        return (0, -max(bekannt) if modus == 'alt' else min(bekannt), gruppen[nr][0])

    gruppen_folge = [(nr, sorted(gruppen[nr], key=eintrag)) for nr in sorted(gruppen, key=gruppe)]
    return gruppen_folge, sorted(range(len(zeilen)), key=eintrag)


def test_unbekanntes_alter_steht_immer_hinten(e2):
    """Review: alter_tage null steht bei „Älteste“ wie „Neueste zuerst“ hinten (Gruppe, Gruppenfolge, „Alle nach Alter“).

    Nächster: test_umsortieren_stellt_dom_um (nur bekannte Alter, Fixture ohne null);
    nur neu: unbekanntes Alter wird wie 0 Tage einsortiert und steht bei „Neueste zuerst“ ganz oben.
    Grenze: Gleichstand unter den Unbekannten in Quellreihenfolge; „Ticket-Nummer“ ist vom Alter unabhängig.
    """
    zeilen = [_zeile(0, 9301, None, 'Unbekannt zuerst in der Quelle'), _zeile(1, 9301, 0, 'Heute'),
              _zeile(2, 9301, 3, 'Drei Tage'), _zeile(3, 9302, None, 'Nur unbekannt'),
              _zeile(4, 9303, 0, 'Anderes Ticket heute'), _zeile(5, 9304, 7, 'Sieben Tage'),
              _zeile(6, 9305, None, 'Unbekannt zwei'), _zeile(7, 9305, 2, 'Zwei Tage')]
    with _halte_umgestellt(e2, zeilen):
        statisch = _dom(bestand.http(f'{e2.url}/api/pages/hg_tab-detail/content/'))
        assert _statisch_ordnung(statisch) == _modell_unbekannt(zeilen, 'alt')[0], 'Vorgabe ohne cockpit.js'
        with _browser() as page:
            _liste_laden(page, e2)
            for modus in ('alt', 'neu', 'alt'):
                gruppen_soll, flach_soll = _modell_unbekannt(zeilen, modus)
                page.select_option('select.dl-reihenfolge', modus)
                assert _ordnung(page) == gruppen_soll, f'{modus}: Gruppen/Einträge'
                page.click('button.dl-ansicht[data-ansicht="alter"]')
                assert [z[0] for z in page.evaluate(JS_FLACH)] == flach_soll, f'{modus}: Alle nach Alter'
                page.click('button.dl-ansicht[data-ansicht="ticket"]')


# ---------------------------------------------------------------- Ausfall der Quelle

def _quelle_ersetzt(e2, name, inhalt):
    """Ersetzt eine Quelldatei (None = löschen → 404) und stellt sie danach zurück."""
    @contextmanager
    def kontext():
        pfad = e2.ziel / f'assets/daten/{name}.json'
        original = pfad.read_bytes()
        try:
            if inhalt is None:
                pfad.unlink()
            else:
                pfad.write_text(json.dumps(inhalt, ensure_ascii=False), encoding='utf-8')
            yield
        finally:
            pfad.write_bytes(original)
    return kontext()


@pytest.mark.parametrize('slug,quelle', [('hg_tab-detail', 'halte'), ('w_tab-detail', 'wartende')])
@pytest.mark.parametrize('fall', ['fehlt', 'schema'])
def test_kopf_zeigt_ausfall_der_quelle(e2, slug, quelle, fall):
    """Review: fällt die Quelle aus (404 oder falsches Schema), nennt der Kopf ihren Namen und zeigt den Ausfall.

    Nächster: test_tafel_seitenvertrag_quellen_und_frische (Frische der Tafel-Quelle, nicht der Detailkopf);
    nur neu: Kopf mit leerem Quellen-Namen oder ein normaler „Stand TT.MM. HH:MM“ über verworfenen Daten.
    Grenze: Vertrag: .detail-kopf[data-zustand] ist dann weder leer noch „ok“, .dk-stand nennt den Namen der Quelle.
    """
    # Zustand statt „anders als vorher“: Glance liest eine Quelle höchstens einmal je Sekunde neu (Cache 1 s,
    # gemessen in _runtime/w14/probe_cache.py). Ein Vergleich mit einem früher gelesenen Kopf hielt den
    # veralteten Kopf (noch normal, oder noch der Ausfall des vorigen Falls) für die neue Lage. Der Kopf trägt
    # data-erzeugt nur bei gesunder Quelle; es muss erst genau der Stand der Datei da sein, nach dem Eingriff nicht mehr.
    pfad = e2.ziel / f'assets/daten/{quelle}.json'
    erzeugt = json.loads(pfad.read_text(encoding='utf-8'))['erzeugt_um']

    def kopf_lesen():
        return _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/')).select_one('.detail-kopf')

    def gesund():
        kopf = kopf_lesen()
        return kopf if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None

    inhalt = None if fall == 'fehlt' else {'schema': 2, 'quelle': quelle, 'erzeugt_um': '2026-12-20T08:15:00+01:00',
                                           'zustand': 'ok', 'daten': {}}
    if kopf_lesen() is None:
        _markup_fehlt('.detail-kopf', slug)
    bestand.warte_auf(gesund, f'{slug}: Ausgangslage (gesunder Kopf) nicht erreicht')
    with _quelle_ersetzt(e2, quelle, inhalt):
        def veraendert():
            kopf = kopf_lesen()
            return kopf if kopf is not None and kopf.get('data-erzeugt') != erzeugt else None
        kopf = bestand.warte_auf(veraendert, f'{slug}: Kopf reagiert nicht auf den Ausfall')
        stand = kopf.select_one('.dk-stand').get_text(' ', strip=True)
        assert quelle in stand, f'{slug}/{fall}: Quellen-Name fehlt im Kopf: {stand!r}'
        assert not re.search(r'Stand \d{2}\.\d{2}\. \d{2}:\d{2}', stand), f'{slug}/{fall}: normaler Stand trotz Ausfall: {stand!r}'
        assert kopf.get('data-zustand') not in (None, '', 'ok'), f'{slug}/{fall}: Ausfall nicht gekennzeichnet'
    bestand.warte_auf(gesund, f'{slug}: Kopf kehrt nach dem Ausfall nicht zum gesunden Stand zurück')


# ===========================================================================
# W14 E2, letzte Testrunde aus dem Code-Review c5c160c96e5c: gemerkter Zustand verbraucht, „#<Nr>“, geschlossene
# Gruppen bei „Alle aufklappen“ und Suche, Seitenname im Kopf, Tickets bei „Älter als 5 Tage“.
# ===========================================================================
def _vorgaben_pruefen(page, e2, ort):
    assert page.input_value('input[type=search]') == '', f'{ort}: alte Suche kam zurück'
    assert page.input_value('select.dl-reihenfolge') == 'alt', f'{ort}: Reihenfolge nicht auf Vorgabe'
    assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'true'], ['alter', 'false']], f'{ort}: Ansicht nicht auf Vorgabe'
    assert _ordnung(page) == _modell(e2.zeilen, 'alt'), f'{ort}: Liste nicht in Vorgabereihenfolge'
    assert sorted(_sichtbare_eintraege(page)) == list(range(45)), f'{ort}: Liste nicht voll'
    assert _zaehler(page) == (45, 45)
    assert page.evaluate(f"() => [...document.querySelectorAll('{GRUPPE}')].every(g => g.open)"), f'{ort}: Gruppen nicht offen'


def _auf_bedienung_warten(page):
    page.wait_for_selector(GRUPPE, state='attached')
    page.wait_for_selector('.dl-bedienung:not([hidden])')


def test_alte_suche_kommt_nicht_zurueck(e2):
    """Review: der beim automatischen Neuladen gemerkte Zustand ist nach dem Wiederherstellen verbraucht.

    Nächster: test_neuladen_behaelt_ansicht_und_suche (der Zustand kommt nach dem automatischen Neuladen zurück);
    nur neu: der gemerkte Zustand wird bei jedem späteren Laden (Seitenwechsel, Neuladen von Hand) wieder angewandt.
    Grenze: sessionStorage derselben Sitzung; zwei automatische Neuladungen hintereinander behalten den Zustand.
    """
    with _browser() as page:
        page.clock.install()
        for weg in ('Seitenwechsel', 'Neuladen von Hand'):
            _liste_laden(page, e2)
            page.select_option('select.dl-reihenfolge', 'neu')
            _zuklappen(page, f'{GRUPPE}[data-nr="9005"]')
            page.fill('input[type=search]', 'gleich alt')
            page.click('button.dl-ansicht[data-ansicht="alter"]')
            for nummer in (1, 2):  # auch die zweite automatische Neuladung hat den Zustand noch
                _neu_laden(page)
                assert page.input_value('input[type=search]') == 'gleich alt', f'{weg}: Neuladung {nummer}'
                assert page.input_value('select.dl-reihenfolge') == 'neu', f'{weg}: Neuladung {nummer}'
                assert page.evaluate(JS_GEDRUECKT) == [['ticket', 'false'], ['alter', 'true']]
            if weg == 'Seitenwechsel':
                page.fill('input[type=search]', '')
                page.goto(f'{e2.url}/uebersicht')
                page.wait_for_selector('.widget-content', state='attached')
                page.goto(f'{e2.url}/hg_tab-detail')
            else:
                page.reload()
            _auf_bedienung_warten(page)
            _vorgaben_pruefen(page, e2, weg)


# ---------------------------------------------------------------- Ticket-Nummer mit Raute

def test_suche_findet_ticket_mit_raute(e2):
    """Review: „#<Nr>“, wie die Seite Tickets schreibt, findet dieselben Einträge wie „<Nr>“.

    Nächster: test_suche_findet_nur_daten (Suchworte der Daten, keine „#“-Schreibweise);
    nur neu: die Suche nach „#5201“ lässt alle Einträge verschwinden, weil nur die nackte Zahl durchsucht wird.
    """
    with _browser() as page:
        _liste_laden(page, e2)
        for nr in (9001, 9005, 9100, 9003):
            erwartet = _suchtreffer(e2.zeilen, str(nr))
            assert erwartet, nr
            for wort in (str(nr), f'#{nr}'):
                page.fill('input[type=search]', wort)
                assert sorted(_sichtbare_eintraege(page)) == erwartet, f'Suche {wort!r}'
                assert _zaehler(page) == (len(erwartet), 45), f'Suche {wort!r}: Zähler'


# ---------------------------------------------------------------- geschlossene Gruppen

def test_alle_aufklappen_und_suche_zeigen_geschlossene_gruppen(e2):
    """Review: „Alle aufklappen“ und die Suche zeigen auch Einträge in zugeklappten Gruppen.

    Nächster: test_alle_auf_und_zuklappen (alle Gruppen offen, nur Einträge);
    nur neu: zugeklappte Gruppe bleibt bei „Alle aufklappen“ zu; Treffer der Suche in zugeklappter Gruppe unsichtbar;
    eine durch die Suche geöffnete Gruppe bleibt danach offen; „Alle zuklappen“ schließt Gruppen mit.
    Grenze: „Alle zuklappen“ schließt nur Einträge, Gruppen bleiben (Vertrag).
    """
    gruppen_offen = f"() => [...document.querySelectorAll('{GRUPPE}')].map(g => g.open)"
    with _browser() as page:
        _liste_laden(page, e2)
        for nr in (9004, 9005):
            _zuklappen(page, f'{GRUPPE}[data-nr="{nr}"]')
        page.click('button.dl-alle[data-alle="auf"]')
        assert all(page.evaluate(gruppen_offen)), '„Alle aufklappen“ lässt zugeklappte Gruppen zu'
        assert all(page.evaluate(f"() => [...document.querySelectorAll('{EINTRAG}')].map(e => e.open)"))
        assert sorted(_sichtbare_eintraege(page)) == list(range(45))
        page.click('button.dl-alle[data-alle="zu"]')
        assert all(page.evaluate(gruppen_offen)), '„Alle zuklappen“ schließt Gruppen'
        assert not any(page.evaluate(f"() => [...document.querySelectorAll('{EINTRAG}')].map(e => e.open)"))
        for nr in (9004, 9005):
            _zuklappen(page, f'{GRUPPE}[data-nr="{nr}"]')
        page.fill('input[type=search]', 'gleich alt')
        assert page.locator(f'{EINTRAG}[data-pos="6"]').is_visible(), 'Treffer in zugeklappter Gruppe unsichtbar'
        assert page.locator(f'{EINTRAG}[data-pos="0"]').is_visible()
        page.fill('input[type=search]', '')
        offen = dict(zip(page.evaluate(JS_ORDNUNG_NR), page.evaluate(gruppen_offen), strict=True))
        assert not offen[9004] and not offen[9005], 'durch die Suche geöffnete Gruppen sind danach nicht wieder zu'
        assert offen[9001] and offen[9100]


# ---------------------------------------------------------------- Seitenname im Kopf

def test_kopf_nennt_seite_wie_menue(e2):
    """Review: Überschrift im Kopf, Menü-Eintrag und Listen-Überschrift nennen auf jeder Seite dieselbe Seite.

    Nächster: test_kopf_hat_zurueck_link_und_nachbarn (Links, nicht ihre Namen);
    nur neu: Kopf-Überschrift beschreibt nur den Auszug der Startseite (hz_prot-detail, wv_tab-detail).
    Grenze: Namen aus dem Menü (aria-current) und der ersten Überschrift h2 außerhalb des Kopfes; kein Wortlaut fest.
    """
    abweichend = []
    for slug in _alle_slugs():
        dom = e2.dom(slug)
        kopf = dom.select_one('.detail-kopf')
        menue = kopf.select_one('details.alle-seiten a[aria-current="page"]')
        assert menue is not None, f'{slug}: Menü nennt die aktuelle Seite nicht (aria-current)'
        name = menue.get_text(strip=True)
        namen = {'Nachbarn': [a.get_text(strip=True) for a in kopf.select('nav.dk-nachbarn a[aria-current="page"]')]}
        namen['Kopf-Überschrift'] = [h.get_text(strip=True) for h in kopf.select('h1')]
        namen['Listen-Überschrift'] = [h.get_text(strip=True) for h in dom.select('h2') if h.find_parent(class_='detail-kopf') is None][:1]
        abweichend += [f'{slug}: {art} {t!r} statt {name!r}' for art, texte in namen.items() for t in texte if t != name]
    assert not abweichend, abweichend


# ---------------------------------------------------------------- Älter als 5 Tage

@pytest.mark.parametrize('slug', E2_SEITEN)
def test_ueber_fuenf_tage_nennt_tickets(e2, slug):
    """Review: „Älter als 5 Tage“ im Kopf nennt die Tickets als Links, jedes einmal (wie vor E2 auf h_kpi-detail).

    Nächster: test_alterauswertung_rechnet_alle_zeilen_echt (alte Kennzahl-Seite, Zähler und Links in der Vorgabe);
    nur neu: die Zahl steht ohne Ticket-Links im neuen Kopf; ein Ticket doppelt gelistet oder vergessen.
    Grenze: Links zeigen auf ein Ticket-Kommentar-Original desselben Tickets, nicht auf einen bestimmten Eintrag.
    """
    kopf = e2.dom(slug).select_one('.detail-kopf')
    zeilen = [el for el in kopf.find_all(True) if 'Älter als 5 Tage' in el.get_text()
              and not any('Älter als 5 Tage' in k.get_text() for k in el.find_all(True))]
    assert zeilen, f'{slug}: „Älter als 5 Tage“ fehlt im Kopf'
    alt = [z for z in e2.zeilen if z['alter_tage'] is not None and z['alter_tage'] > 5]
    assert f'Älter als 5 Tage: {len(alt)}' in zeilen[0].get_text(' ', strip=True).replace('  ', ' ')
    links = [(a.get_text(strip=True), a['href']) for a in zeilen[0].select('a[href]')]
    assert sorted(t for t, _ in links) == sorted(f'#{nr}' for nr in {z['nr'] for z in alt}), f'{slug}: Ticket-Links {links}'
    for text, href in links:
        assert href.startswith(f'https://github.com/Hans-Henschel/kalter-stern/issues/{text[1:]}'), (text, href)


# ===========================================================================
# W14 E2, Restpunkte: Neuladen verwechselt nichts und stört nicht; Original-Link öffnet neuen Tab.
# ===========================================================================
def _kein_neuladen(page, spulen_ms):
    """Ein Takt vergeht, die Seite darf nicht neu laden. Die 2 s sind das Geprüfte (kein Neuladen), keine Synchronisation."""
    from playwright.sync_api import TimeoutError as PwTimeout

    page.evaluate('() => { window.__vor_neuladen = true; }')
    page.clock.fast_forward(spulen_ms)
    try:
        page.wait_for_function('() => window.__vor_neuladen === undefined', timeout=2000)
    except PwTimeout:
        return
    pytest.fail('Seite lud automatisch neu, obwohl der Cursor in einem Eingabefeld stand')


def test_neuladen_stoert_nicht_und_verwechselt_nichts(e2):
    """Review: Neuladen verwechselt keine Dubletten, stört keine Eingabe und verbraucht den Zustand auch bei Ausfall.

    Nächster: test_neuladen_behaelt_ansicht_und_suche (eindeutige Einträge, Cursor nie im Feld, Quelle gesund);
    nur neu: (a) zwei Handgriffe gleichen Wortlauts am selben Ticket: der falsche geht auf; (b) Neuladen unter dem
    Schreibcursor, danach nie wieder; (c) Neuladen auf eine ausgefallene Quelle lässt den Zustand für den
    nächsten Besuch von Hand stehen.
    Grenze: Test-Uhr statt 5 Minuten; (b) wartet 2 s darauf, dass nichts geschieht; Eintragsidentität über die URL.
    """
    # (a) Dubletten: gleicher Wortlaut, gleiches Ticket, andere Original-URL
    dubletten = [_zeile(0, 9401, 3, 'Gleicher Wortlaut'), _zeile(1, 9401, 3, 'Gleicher Wortlaut'),
                 _zeile(2, 9402, 8, 'Anderes Ticket')]
    erster = dubletten[0]['url']
    with _halte_umgestellt(e2, dubletten), _browser() as page:
        page.clock.install()
        _liste_laden(page, e2)
        eintrag = f'{EINTRAG}:has(a[href="{erster}"])'
        page.locator(eintrag + ' summary').first.click()
        assert page.evaluate(JS_OFFENE_URLS) == [erster]
        _neu_laden(page)
        assert page.evaluate(JS_OFFENE_URLS) == [erster], 'nach dem Neuladen ist nicht genau der vorher offene Eintrag offen'
        ohne_erster = dubletten[1:]
        with _halte_umgestellt(e2, ohne_erster):
            _neu_laden(page)
            assert page.evaluate(JS_OFFENE_URLS) == [], 'verschwundener Eintrag: der gleichlautende andere ging auf'
    # (b) Cursor im Suchfeld oder in der Auswahl: kein automatisches Neuladen; nach dem Verlassen der nächste Takt
    with _browser() as page:
        page.clock.install()
        _liste_laden(page, e2)
        for feld in ('input[type=search]', 'select.dl-reihenfolge'):
            # W14 E3 (b): der Cursor hält nur bei junger Eingabe an; darum erst kurz vor den Takt, dann tippen.
            page.clock.fast_forward(NEULADEN_MS - 10_000)
            page.fill('input[type=search]', 'gleich alt')
            page.focus(feld)
            _kein_neuladen(page, 15_000)
            assert page.input_value('input[type=search]') == 'gleich alt', 'Eingabe verloren'
            page.evaluate('() => { window.__vor_neuladen = true; document.activeElement.blur(); }')
            page.clock.fast_forward(NEULADEN_MS + 5000)
            page.wait_for_function('() => window.__vor_neuladen === undefined')
            _auf_bedienung_warten(page)
    # (c) Neuladen auf eine ausgefallene Quelle verbraucht den gemerkten Zustand trotzdem
    pfad = e2.ziel / 'assets/daten/halte.json'
    erzeugt = json.loads(pfad.read_text(encoding='utf-8'))['erzeugt_um']

    def kopf_gesund():
        kopf = _dom(bestand.http(f'{e2.url}/api/pages/hg_tab-detail/content/')).select_one('.detail-kopf')
        return kopf if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None

    with _browser() as page:
        page.clock.install()
        _liste_laden(page, e2)
        page.select_option('select.dl-reihenfolge', 'neu')
        page.fill('input[type=search]', 'gleich alt')
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        with _quelle_ersetzt(e2, 'halte', None):
            bestand.warte_auf(lambda: kopf_gesund() is None, 'Ausfall der Quelle kommt nicht auf der Seite an')
            page.evaluate('() => { window.__vor_neuladen = true; }')
            page.clock.fast_forward(NEULADEN_MS + 5000)
            page.wait_for_function('() => window.__vor_neuladen === undefined')
            page.wait_for_selector('.widget-content', state='attached')
        bestand.warte_auf(kopf_gesund, 'Quelle kommt nach dem Ausfall nicht zurück')
        page.goto(f'{e2.url}/hg_tab-detail')
        _auf_bedienung_warten(page)
        _vorgaben_pruefen(page, e2, 'Besuch nach ausgefallenem Neuladen')


@pytest.mark.parametrize('slug', E2_SEITEN)
def test_original_link_oeffnet_neuen_tab(e2, slug):
    """Review: der Link zum Original-Kommentar öffnet einen neuen Tab, ohne den Zugriff auf diese Seite zu geben.

    Nächster: test_text_aus_daten_ist_escaped_in_detailzeilen (Inhalt der Einträge, keine Link-Eigenschaften);
    nur neu: a.dl-original ohne target=_blank oder ohne rel=noopener (Seite verlässt das Cockpit, Hans verliert den Stand).
    Grenze: jeder der 45 Einträge; rel darf weitere Wörter (noreferrer) tragen.
    """
    eintraege = e2.dom(slug).select(EINTRAG)
    assert len(eintraege) == 45
    for e in eintraege:
        links = e.select('a.dl-original')
        assert len(links) == 1, f'{slug}: Eintrag {e["data-pos"]} hat {len(links)} Original-Links'
        assert links[0].get('target') == '_blank', f'{slug}: Eintrag {e["data-pos"]} ohne target=_blank'
        assert 'noopener' in (links[0].get('rel') or []), f'{slug}: Eintrag {e["data-pos"]} ohne rel=noopener'


# ===========================================================================
# W14 E3: Datenvertrag (Test und Bauer halten sich daran)
#   Zeilen     daten.handgriffe[] und daten.protokolle[] (und daten.sicht.handgriffe.kurz[]) tragen immer
#              ticket_titel (Text oder null), kurz_text (Text oder null), kurz_aktuell (bool oder null).
#              halte() holt den Titel aus dem vorhandenen `gh issue list`-Aufruf (--json ...,title),
#              kein zweiter Abruf; Ticket nicht in der Antwort oder gh-Ausfall: null.
#              kurz_text und kurz_aktuell setzt der Sammler auf null, solange #5209 nichts liefert.
#              Schon halte_parse() setzt alle drei auf null (test_cockpit_bereich1.py prüft dessen Ausgabe
#              gegen SCHEMATA["halte"]); halte() trägt den Titel ein, bevor es halte_auswahl() ruft.
#   Gruppen    daten.gruppen.handgriffe[] und daten.gruppen.protokolle[], abgeleitet in halte_auswahl()
#              (also auch für Zeilen, denen ticket_titel/kurz_* fehlen), je Gruppe genau:
#                nr (int), titel (Text oder null: erster Titel der Gruppe), anzahl (int),
#                aeltestes_alter (int oder null: höchstes bekanntes alter_tage), pos (int: erster Quellplatz),
#                eintraege (Liste int: Plätze in der jeweiligen Zeilenliste, Ausgabe-Reihenfolge).
#              Alle Zeilen der Liste, auch an geschlossenen Tickets. Reihenfolge „Älteste zuerst“ für Gruppen
#              (nach aeltestes_alter) und Einträge (nach alter_tage): absteigend, unbekannt hinten,
#              Gleichstand nach Quellplatz. SCHEMATA["halte"] verlangt "gruppen".
#   Seite      detail-liste läuft über daten.gruppen.handgriffe und zeigt Reihenfolge, titel, anzahl und
#              aeltestes_alter von dort; keine Schleife über die Zeilen innerhalb einer anderen Schleife.
#              titel null: Gruppenkopf zeigt „Titel nicht abrufbar“, Gruppe und Einträge bleiben.
#   Neuladen   Cursor in Suche oder Auswahl hält erneuern() nur an, wenn die letzte Eingabe jünger als 30 s
#              ist (Alter mit Date.now() oder performance.now() messen: die Test-Uhr steuert beide).
#              Danach lädt der Takt neu; Werte und Fokus (Cursor) sind wieder da.
# ===========================================================================
OHNE_TITEL = 'Titel nicht abrufbar'


def _soll_gruppen(zeilen):
    """Erwartete daten.gruppen.* allein aus den Rohzeilen (unabhängig von der Sammler-Ableitung)."""
    def rang(alter):
        return (alter is None, 0 if alter is None else -alter)

    plaetze = {}
    for i, zeile in enumerate(zeilen):
        plaetze.setdefault(zeile['nr'], []).append(i)
    soll = []
    for nr, pos in plaetze.items():
        bekannt = [zeilen[i]['alter_tage'] for i in pos if zeilen[i]['alter_tage'] is not None]
        soll.append({'nr': nr, 'titel': next((zeilen[i]['ticket_titel'] for i in pos if zeilen[i].get('ticket_titel')), None),
                     'anzahl': len(pos), 'aeltestes_alter': max(bekannt, default=None), 'pos': pos[0],
                     'eintraege': sorted(pos, key=lambda i: (rang(zeilen[i]['alter_tage']), i))})
    return sorted(soll, key=lambda g: (rang(g['aeltestes_alter']), g['pos']))


def _verschachtelte_zeilenschleifen():
    """`range` über die Zeilen innerhalb eines anderen `range` im Baustein detail-liste."""
    text = (ECHTE_VORLAGE / 'glance.yml').read_text(encoding='utf-8')
    start = re.search(r'\{\{-?\s*define "detail-liste"', text)
    assert start, 'Baustein detail-liste fehlt'
    stapel, funde = [], []
    for aktion in re.finditer(r'\{\{-?\s*(/\*.*?\*/|.*?)\s*-?\}\}', text[start.start():], re.DOTALL):
        inhalt = aktion[1]
        wort = inhalt.split(None, 1)[0] if inhalt else ''
        if wort == 'end':
            stapel.pop()
            if not stapel:
                return funde
        elif wort in ('define', 'block', 'if', 'range', 'with'):
            if wort == 'range' and 'range' in stapel and re.search(r'\$rows\b|"reihe"', inhalt):
                funde.append(inhalt)
            stapel.append(wort)
    pytest.fail('Baustein detail-liste: Ende nicht gefunden')


def test_titel_fehlt_zeigt_hinweis_und_behaelt_gruppe(e2):
    """Beispiel 7: fehlt der Titel, steht „Titel nicht abrufbar“ und die Gruppe bleibt.

    Nächster: test_gruppe_ohne_titel_zeigt_nummer (E2: Gruppe bleibt, Nummer da; verlangt keinen Hinweis);
    nur neu: leere Überschrift statt Hinweis, „null“ statt Hinweis, Hinweis auch bei vorhandenem Titel,
    Gruppe ohne Titel oder ein Eintrag darin fällt weg. Grenze: Fixture-Daten.
    """
    def pruefen(dom, slug, nr, anzahl):
        gruppe = dom.select_one(f'{GRUPPE}[data-nr="{nr}"]')
        assert gruppe is not None, f'{slug}: Gruppe {nr} ohne Titel fehlt'
        kopf = gruppe.select_one('summary').get_text(' ', strip=True)
        assert OHNE_TITEL in kopf, f'{slug}: Gruppe {nr} ohne Hinweis „{OHNE_TITEL}“: {kopf!r}'
        assert f'#{nr}' in kopf and not re.search(r'\b(None|null|nil)\b', kopf), kopf
        assert len(gruppe.select('details.dl-eintrag')) == anzahl, f'{slug}: Gruppe {nr} verliert Einträge'

    def mit_titel(dom, slug, nr, titel):
        kopf = dom.select_one(f'{GRUPPE}[data-nr="{nr}"] summary').get_text(' ', strip=True)
        assert titel in kopf and OHNE_TITEL not in kopf, f'{slug}: vorhandener Titel: {kopf!r}'

    for slug in E2_SEITEN:
        pruefen(e2.dom(slug), slug, 9002, 1)  # Feld fehlt in der Zeile
        mit_titel(e2.dom(slug), slug, 9001, 'Alpha-Ticket')
    zeilen = [_zeile(0, 9601, 3, 'Erster ohne', ticket_titel=None), _zeile(1, 9601, 1, 'Zweiter ohne', ticket_titel=None),
              _zeile(2, 9602, 2, 'Mit', ticket_titel='Vorhandener Titel')]
    with _halte_umgestellt(e2, zeilen):  # Feld ist null, wie es der Sammler liefert
        for slug in E2_SEITEN:
            dom = _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))  # nicht der Zwischenspeicher von e2
            pruefen(dom, slug, 9601, 2)
            mit_titel(dom, slug, 9602, 'Vorhandener Titel')


def test_gruppierung_kommt_fertig_aus_dem_sammler(e2):
    """E3 Punkt (a): der Sammler liefert die Gruppen fertig, die Vorlage läuft nur noch einmal darüber.

    Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (prüft die Seite, gleich wer gruppiert);
    nur neu: die Vorlage gruppiert wieder selbst, oder Reihenfolge, Anzahl und ältestes Alter im Sammler
    weichen von den Rohzeilen ab (unbekanntes Alter, Gleichstand, Protokolle).
    Grenze: Fixture-Daten; die Antwortzeit von Glance misst nicht dieser Test (_runtime/w14/messung_e2.py).
    """
    hand = [_zeile(i, nr, alter, f'T{i}', **extra) for i, (nr, alter, extra) in enumerate([
        (1, None, {}), (2, 4, {}), (3, 9, {'ticket_titel': None}), (2, None, {}), (2, 9, {'ticket_titel': 'Zwei'}),
        (4, 0, {}), (5, None, {}), (2, 4, {}), (3, 9, {'ticket_titel': 'Drei'})])]
    prot = [{'nr': nr, 'halt': 'h4', 'stellung': 'aus', 'alter_tage': alter, 'frage': 'F', 'wahl': 'W',
             'rueckholweg': 'R', 'url': f'https://example.test/{i}', 'ticket_offen': offen, 'ticket_titel': f'P{nr}'}
            for i, (nr, alter, offen) in enumerate([(7, 1, True), (8, None, False), (9, 6, None), (7, 6, True)])]
    daten = {'handgriffe': [dict(z) for z in hand], 'protokolle': [dict(z) for z in prot]}
    cq.halte_auswahl(daten)
    assert 'gruppen' in daten, 'Sammler liefert keine Gruppierung (daten.gruppen)'
    assert daten['gruppen'] == {'handgriffe': _soll_gruppen(hand), 'protokolle': _soll_gruppen(prot)}
    assert not _verschachtelte_zeilenschleifen(), 'detail-liste: Schleife über die Zeilen innerhalb einer Schleife'

    pfad = e2.ziel / 'assets/daten/halte.json'
    geliefert = json.loads(pfad.read_text(encoding='utf-8'))['daten']['gruppen']['handgriffe']
    assert geliefert == _soll_gruppen(e2.zeilen)
    try:
        _warte_eintraege(e2, 45, _halte_schreiben(e2))
        for slug in E2_SEITEN:
            html = bestand.http(f'{e2.url}/api/pages/{slug}/content/')
            assert _statisch_ordnung(_dom(html)) == [(g['nr'], g['eintraege']) for g in geliefert], slug
        # Absichtlich anders als aus den Zeilen ableitbar: nur eine Vorlage, die die Lieferung zeigt, folgt.
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        gruppen = huelle['daten']['gruppen']['handgriffe']
        gruppen.reverse()
        for g in gruppen:
            g['eintraege'].reverse()
            g['titel'] = f'Gelieferter Titel {g["nr"]}'
        gruppen[0]['aeltestes_alter'] = 999
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        _warte_eintraege(e2, 45, huelle['erzeugt_um'])
        for slug in E2_SEITEN:
            dom = _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            assert _statisch_ordnung(dom) == [(g['nr'], g['eintraege']) for g in gruppen], \
                f'{slug}: Seite folgt nicht der gelieferten Gruppierung'
            koepfe = [s.get_text(' ', strip=True) for s in dom.select(f'{GRUPPE} > summary')]
            for g, kopf in zip(gruppen, koepfe, strict=True):
                assert g['titel'] in kopf and re.search(rf'\b{g["anzahl"]} Handgriffe?\b', kopf), f'{slug}: {kopf!r}'
            assert 'ältester 999 Tage' in koepfe[0], f'{slug}: ältestes Alter nicht aus der Lieferung: {koepfe[0]!r}'
    finally:
        _warte_eintraege(e2, 45, _halte_schreiben(e2))


# Merkt, wann cockpit.js seinen Neuladen-Takt stellt (auf der Test-Uhr), damit Eingaben gezielt davor liegen.
JS_TAKT_MERKEN = f"""() => {{ const echt = window.setInterval;
    window.setInterval = function (fn, ms, ...rest) {{
        if (ms === {NEULADEN_MS}) window.__takt = Date.now();
        return echt.call(window, fn, ms, ...rest);
    }}; }}"""


def test_neuladen_haelt_nur_bei_junger_eingabe_an(e2):
    """E3 Punkt (b): der Cursor hält das Neuladen nur an, solange eine Eingabe jünger als 30 s ist.

    Nächster: test_neuladen_stoert_nicht_und_verwechselt_nichts (b) (Cursor hält an, ohne Blick auf das Alter);
    nur neu: ein Cursor ohne Eingabe seit über 30 s hält weiter an, die Frist ist viel kürzer als 30 s,
    oder nach dem Neuladen fehlen Suchtext, Auswahl oder Cursor.
    Grenze: Test-Uhr; Eingabe 20 s (hält) und 40 s (lädt) vor dem Takt, nicht genau 30 s; 2 s Warten auf
    „nichts geschieht“ ist das Geprüfte.
    """
    from playwright.sync_api import TimeoutError as PwTimeout

    def lief_neu(page, frist):
        try:
            page.wait_for_function('() => window.__vor_neuladen === undefined', timeout=frist)
        except PwTimeout:
            return False
        return True

    def bis_kurz_vor_takt(page, takt_nr, vorher_ms):
        rest = page.evaluate('() => window.__takt') + takt_nr * NEULADEN_MS - page.evaluate('() => Date.now()')
        assert rest > vorher_ms, 'Testaufbau: Takt liegt schon zu nah'
        page.clock.run_for(rest - vorher_ms)

    with _browser() as page:
        page.clock.install()
        page.add_init_script(f'({JS_TAKT_MERKEN})()')
        for feld in ('input[type=search]', 'select.dl-reihenfolge'):
            _liste_laden(page, e2)
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            assert page.evaluate('() => typeof window.__takt') == 'number', 'Neuladen-Takt nicht gestellt'

            def eingeben(feld=feld, page=page):
                if feld.startswith('input'):
                    page.fill(feld, '')
                    page.focus(feld)
                    page.keyboard.type('gleich alt')
                else:
                    page.fill('input[type=search]', 'gleich alt')
                    page.focus(feld)
                    page.select_option(feld, 'alt')
                    page.select_option(feld, 'neu')

            page.evaluate('() => { window.__vor_neuladen = true; }')
            bis_kurz_vor_takt(page, 1, 20_000)
            eingeben()
            page.clock.run_for(21_000)
            assert not lief_neu(page, 2000), f'{feld}: neu geladen, obwohl die Eingabe nur 20 s alt war'
            bis_kurz_vor_takt(page, 2, 40_000)
            eingeben()
            page.clock.run_for(40_500)
            assert lief_neu(page, 3000), f'{feld}: Cursor ohne Eingabe seit 40 s hält das Neuladen weiter an'
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            assert page.input_value('input[type=search]') == 'gleich alt', f'{feld}: Suche nach Neuladen weg'
            if feld.startswith('select'):
                assert page.input_value(feld) == 'neu', 'Auswahl nach Neuladen weg'
            assert page.evaluate('s => document.activeElement === document.querySelector(s)', feld), \
                f'{feld}: Cursor nach dem Neuladen nicht wieder da'
            if feld.startswith('input'):
                page.keyboard.type('x')
                assert page.input_value(feld) == 'gleich altx', 'Cursor steht nach dem Neuladen nicht am Ende'


def test_suche_ignoriert_titel_platzhalter(e2):
    """E3 Audit: „Titel nicht abrufbar“ ist eine Beschriftung, keine Daten; die Suche trifft sie nicht.

    Nächster: test_suche_findet_nur_daten (Beschriftungen aus E2, der Platzhalter kam erst mit E3);
    nur neu: „nicht“, „titel“ oder „abrufbar“ lässt jeden Handgriff ohne Titel stehen. Grenze: Fixture-Daten.
    """
    ohne_titel = {i for i, z in enumerate(e2.zeilen) if not z.get('ticket_titel')}
    with _browser() as page:
        _liste_laden(page, e2)
        assert OHNE_TITEL in page.locator('.detail-liste').text_content(), 'Testaufbau: kein Platzhalter auf der Seite'
        for wort in ('nicht', 'titel', 'abrufbar', OHNE_TITEL.casefold()):
            erwartet = _suchtreffer(e2.zeilen, wort)
            assert ohne_titel - set(erwartet), f'Testaufbau: jeder Eintrag ohne Titel enthält {wort!r}'
            page.fill('input[type=search]', wort)
            assert sorted(_sichtbare_eintraege(page)) == erwartet, f'Suche {wort!r} trifft den Platzhalter'
            assert _zaehler(page) == (len(erwartet), 45), f'Suche {wort!r}: Zähler'


# ===========================================================================
# W14 E3b: Listen-Vertrag (Test und Bauer halten sich daran)
#   Schalter     Widget-Option `liste: true` setzt eine Detailseite auf den Baustein detail-liste (nicht an
#                Seiten-Kennungen gebunden); auch hg_tab-detail und h_kpi-detail tragen ihre Werte als Optionen.
#   Optionen     reihe            gjson-Pfad zu den Zeilen
#                gruppen          gjson-Pfad zur fertigen Gruppierung; '' = flache Liste
#                rohfeld, kurzfeld, kurzstand   wie bisher (Kurzzeile .dl-kurz)
#                wort_ein, wort_mehr            „<n> <Wort>“ im Gruppenkopf, Spaltenkopf
#                wort_zaehler     Form nach „von“: output.dl-zaehler „<sichtbar> von <alle> <wort_zaehler>“
#                                 (Handgriffe: Handgriff, Handgriffe, Handgriffen)
#                anzeigefelder    [{pfad, titel}]: im aufgeklappten Eintrag Beschriftung und Wert
#                suchfelder       [Zeilenpfad, ...]: die Suche liest diese Felder; ein Feld darf je Zeile fehlen
#                sortfelder       [{wert, name, pfad, art, richtung}]: je Eintrag eine <option value=wert>name</option>
#                                 in select.dl-reihenfolge, in dieser Folge; die erste ist die Vorgabe.
#                                 art zahl|text|zeit (zahl: 2 vor 10; text: deutsche Sortierung ohne
#                                 Groß/Klein; zeit: ISO 8601 als Zeitpunkt, Zeitzonen beachtet);
#                                 richtung auf|ab. Handgriffe: Werte alt, neu, nr wie bisher.
#   Sortieren    Fehlt der Wert (Feld fehlt, null, ''), steht der Eintrag in BEIDEN Richtungen hinten;
#                Gleichstand in Quellreihenfolge (data-pos). Gruppen nach ihrem besten Wert in der Richtung
#                (auf: kleinster, ab: größter), ohne Wert hinten, Gleichstand nach Gruppen-pos.
#                Mit cockpit.js steht die Liste schon beim Laden in der Reihenfolge der Vorgabe.
#                Umsortieren stellt dieselben Knoten um (appendChild).
#   Markup       flach: .detail-liste > details.dl-eintrag, kein .dl-gruppe, kein sichtbarer button.dl-ansicht.
#                gruppiert: .detail-liste > details.dl-gruppe[data-nr][data-pos][data-anzahl] > details.dl-eintrag.
#                Eintrag: data-pos = Platz in `reihe`; a.dl-original nur, wenn die Zeile `url` hat.
#                Gruppe in `gruppen`: {nr, titel, anzahl, pos, eintraege: [Plätze in reihe]}
#                (aeltestes_alter ist eine Zugabe der Handgriffe, andere Quellen haben es nicht).
#   Zusatz       (Bau Runde 1) alterfeld (Zeilenfeld Alter in Tagen), nebenfeld + nebenwort (Nebenspalte und ihr
#                Kopf), rohwort, originalwort, ticketfelder (Ticket-Zusätze im Fuß), ansicht_gruppen,
#                ansicht_flach (Knopftexte), listen_hinweis, anzeigefelder[].klasse (CSS-Klasse),
#                sortfelder[].gruppe_nur (ordnet nur die Gruppen, Einträge in Quellfolge).
#   Entschieden  nach Audit 50aa84549ca6: Gruppenschlüssel `nr` ist Zahl oder Text. Zahl: Anzeige „#11“; Text:
#                Anzeige ohne „#“, data-nr trägt den Text; Merken, Suche und Sortieren arbeiten damit.
#                alterwort = Überschrift der Altersspalte (Handgriffe: „Wartet seit“), ohne Angabe „Alter“.
#                Fehlt die Gruppierung im Datenstand: „nicht abgerufen: Gruppierung fehlt im alten Datenstand“.
#                alterfeld, nebenfeld, ticketfelder wirken flach und gruppiert gleich, jede einzeln weglassbar.
#   Rest         nach Audit c65b08416b4e:
#     - War die Detailseite verdeckt und ist ihr Stand älter als NEULADEN_MS, lädt sie beim Sichtbarwerden sofort nach.
#     - Ohne `nr` steht in .dl-ticket und .dl-feld-ticket kein alleinstehendes „#“.
#     - Ohne Feld aeltestes_alter nennt der Gruppenkopf kein Alter; mit Feld und null steht „Alter unbekannt“.
#     - Ein langer Text-Schlüssel bleibt in seiner Spalte und ist vollständig erreichbar (title oder Volltext).
# ===========================================================================
E3B_FLACH, E3B_GRUPPIERT = 'sk_tab-detail', 'vg_ideen-detail'
# Stand vor dem Bau E3b: Merge von PR #5323 auf origin/main (tools/ gleich dem Zweig-Stand a39676e599).
VOR_E3B = '981be033bf5405ba6c4e0253423a081dce724a57'

SORT_FLACH = [  # (wert, name, pfad, art, richtung); die erste ist die Vorgabe
    ('gross', 'Größte zuerst', 'groesse', 'zahl', 'ab'),
    ('klein', 'Kleinste zuerst', 'groesse', 'zahl', 'auf'),
    ('besitzer', 'Besitzer von A', 'besitzer', 'text', 'auf'),
    ('neu', 'Zuletzt geändert', 'geaendert', 'zeit', 'ab'),
    ('lange', 'Am längsten unverändert', 'geaendert', 'zeit', 'auf'),
]
SORT_GRUPPIERT = [('schwer', 'Schwerste zuerst', 'gewicht', 'zahl', 'ab'),
                  ('leicht', 'Leichteste zuerst', 'gewicht', 'zahl', 'auf'),
                  ('ablage', 'Ablage von A', 'ablage', 'text', 'auf')]
SUCHE_FLACH, SUCHE_GRUPPIERT = ('kennung', 'beschreibung', 'besitzer'), ('idee', 'ablage')


def _probe_zeilen_flach():
    """Fehlende Werte (fehlt, null) und Gleichstände je Sortierart; `intern` ist kein Suchfeld."""
    roh = [  # kennung, beschreibung, groesse, besitzer, geaendert
        ('alpha.py', 'Sammelt Messwerte', 10, 'zebra', '2026-12-01T10:00:00+02:00'),  # 08:00 UTC
        ('bravo.py', 'Prüft Verweise', 2, 'Ärger', '2026-12-01T09:00:00+00:00'),
        ('charlie.py', 'Räumt Zwischenstände', None, 'birne', None),
        ('delta.py', 'Schreibt Berichte', 2, None, '2026-12-01T08:30:00+00:00'),
        ('echo.py', 'Zählt Messwerte', 30, 'Birne', '2026-11-30T23:00:00-05:00'),  # 04:00 UTC
        ('foxtrott.py', 'Liest Protokolle', ..., 'Clown', '2026-12-01T08:00:00+00:00'),  # = alpha
        ('golf.py', 'Startet Läufe', 7, ..., ...),
        ('hotel.py', 'Meldet Ausfälle', 10, 'zebra', '2026-12-02T00:00:00+00:00'),
    ]
    zeilen = []
    for i, werte in enumerate(roh):
        zeile = dict(zip(('kennung', 'beschreibung', 'groesse', 'besitzer', 'geaendert'), werte, strict=True))
        zeile['intern'] = f'geheimwort {i}'
        zeilen.append({k: v for k, v in zeile.items() if v is not ...})
    zeilen[1].update(kurz_text='Kurz zu den Verweisen', kurz_aktuell=True)
    return zeilen


def _probe_zeilen_gruppiert():
    roh = [(11, 'Hafenkran', 'keller', 5), (12, 'Windrad', 'Dach', None), (11, 'Leuchtturm', 'archiv', 9),
           (13, 'Seilbahn', 'garten', 1), (12, 'Fähre', 'boden', 7), (14, 'Brunnen', None, None),
           (11, 'Schleuse', 'Archiv', 1), (15, 'Drehbrücke', 'zelt', 9)]
    return [{'nr': nr, 'idee': idee, 'ablage': ablage, 'gewicht': gewicht} for nr, idee, ablage, gewicht in roh]


E3B_TEXT, E3B_ALTER, E3B_TICKET, E3B_OHNE_GRUPPIERUNG = 'w_tab-detail', 'wv_tab-detail', 'ho_tab-detail', 'gl_tab-detail'
E3B_LANG = 'sy_dienste-detail'
E3B_OHNE_ALTER = 'sy_top5-detail'  # W14 E4: Nebenspalte ohne Altersspalte
E4_KLAR_NEBEN, E4_KLAR_OHNE = 'sy_kenn-detail', 'te_ci-detail'  # klartext ohne Altersspalte, mit/ohne Nebenspalte
# Ohne Leerzeichen und Bindestrich: keine natürliche Umbruchstelle.
LANGER_SCHLUESSEL = 'NaechtlicherAbgleichDerKostenUndErtragsquellenMitNachlaufPruefung'


def _probe_zeilen_lang():
    return [{'nr': LANGER_SCHLUESSEL, 'was': f'Ein ausführlicher Eintragstext Nummer {i} mit genug Wörtern'}
            for i in range(2)]


def _probe_zeilen_text():
    """Gruppenschlüssel ist ein Text (Routinenname), nicht in Alphabet-Folge."""
    roh = [('Morgenpost', 'Sendet Bericht', 4), ('Abendlauf', 'Räumt auf', 9), ('Morgenpost', 'Prüft Post', 1),
           ('Nachtwache', 'Misst Last', 2), ('Abendlauf', 'Sichert Stand', 3)]
    return [{'nr': nr, 'was': was, 'seit': seit, 'wer': f'Dienst {i}'} for i, (nr, was, seit) in enumerate(roh)]


def _probe_zeilen_alter():
    """Flache Liste mit Alters- und Nebenspalte; Alter 0, 1, mehr, fehlend und null."""
    roh = [('Angebot prüfen', 0, 'Meier'), ('Beleg suchen', 1, 'Schulz'), ('Zugang klären', 5, 'Brandt'),
           ('Frist setzen', ..., 'Kurz'), ('Plan lesen', None, 'Lang')]
    return [{k: v for k, v in (('posten', p), ('seit', a), ('wer', w)) if v is not ...} for p, a, w in roh]


def _probe_zeilen_ticket():
    return [{'nr': nr, 'was': was, 'ticket_offen': offen, 'url': f'https://example.test/{i}'}
            for i, (nr, was, offen) in enumerate([(21, 'Erster Punkt', True), (22, 'Zweiter Punkt', False),
                                                  (21, 'Dritter Punkt', None)])]


def _probe_gruppen(zeilen):
    plaetze = {}
    for i, zeile in enumerate(zeilen):
        plaetze.setdefault(zeile['nr'], []).append(i)
    return [{'nr': nr, 'titel': f'Thema {nr}', 'anzahl': len(p), 'pos': p[0], 'eintraege': p}
            for nr, p in plaetze.items()]


def _sortiert(zeilen, plaetze, sortfeld):
    """Sollfolge der Plätze nach dem Listen-Vertrag, unabhängig von cockpit.js."""
    _, _, pfad, art, richtung = sortfeld

    def wert(i):
        roh = zeilen[i][pfad]
        if art == 'zeit':
            return bestand.datetime.fromisoformat(roh).timestamp()
        return roh.casefold().replace('ä', 'a') if art == 'text' else roh

    da = [i for i in plaetze if zeilen[i].get(pfad) not in (None, '')]
    # sorted(reverse=True) behält bei Gleichstand die Ausgangsfolge.
    return sorted(da, key=wert, reverse=richtung == 'ab') + [i for i in plaetze if i not in da]


def _sortiert_gruppen(zeilen, sortfeld):
    gruppen = _probe_gruppen(zeilen)
    je = {g['nr']: _sortiert(zeilen, g['eintraege'], sortfeld) for g in gruppen}
    kopf = _sortiert(zeilen, [je[g['nr']][0] for g in gruppen], sortfeld)  # bester Wert je Gruppe
    return [(zeilen[i]['nr'], je[zeilen[i]['nr']]) for i in kopf]


def _probe_optionen(anker, **werte):
    """Die ganze columns-Zeile der Seite neu: unabhängig davon, was der Bau dort schon einträgt."""
    quelle = {'o_sk_tab': 'hooks_skripte', 'o_vg_ideen': 'vergessen', 'o_w_tab': 'wartende',
              'o_wv_tab': 'wiedervorlagen', 'o_ho_tab': 'hooks_skripte', 'o_gl_tab': 'graph',
              'o_sy_dienste': 'system'}[anker]
    zusatz = ', '.join(f'{k}: {json.dumps(v, ensure_ascii=False)}' for k, v in werte.items())
    return ("    columns: [{size: full, widgets: [{<<: *teil, url: "
            f"'http://127.0.0.1:@@PORT@@/assets/daten/{quelle}.json', "
            f'options: {{<<: *{anker}, alle: true, liste: true, {zusatz}}}}}]}}]')


def _sortfelder(liste):
    return [dict(zip(('wert', 'name', 'pfad', 'art', 'richtung'), s, strict=True)) for s in liste]


def _mit_stand(url, slug, erzeugt):
    """Leser für warte_auf: Seiteninhalt, sobald der Kopf genau diesen Datenstand trägt (HTML maskiert das „+“)."""
    def lesen():
        html = bestand.http(f'{url}/api/pages/{slug}/content/')
        kopf = _dom(html).select_one('.detail-kopf')
        return html if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None
    return lesen


class _Probe:
    def __init__(self, url, erzeugt):
        self.url, self.erzeugt = url, erzeugt
        self.flach, self.gruppiert = _probe_zeilen_flach(), _probe_zeilen_gruppiert()

    def dom(self, slug):
        return _dom(bestand.http(f'{self.url}/api/pages/{slug}/content/'))


@pytest.fixture(scope='module')
def probe(tmp_path_factory):
    """Ein Glance-Start: Seiten anderer Quellen per Optionen auf den Baustein gesetzt (Muster w14_render)."""
    tmp = tmp_path_factory.mktemp('w14-e3b')
    vorlage = tmp / 'vorlage'
    shutil.copytree(ECHTE_VORLAGE, vorlage)
    zeilen = (vorlage / 'glance.yml').read_text(encoding='utf-8').splitlines()
    seiten = {
        E3B_FLACH: _probe_optionen('o_sk_tab', reihe='daten.skripte', gruppen='', rohfeld='beschreibung',
            kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Skript', wort_mehr='Skripte',
            wort_zaehler='Skripten', anzeigefelder=[{'pfad': 'kennung', 'titel': 'Dateikennung'},
                                                    {'pfad': 'besitzer', 'titel': 'Zuständig'}],
            suchfelder=list(SUCHE_FLACH), sortfelder=_sortfelder(SORT_FLACH)),
        E3B_GRUPPIERT: _probe_optionen('o_vg_ideen', reihe='daten.ideen', gruppen='daten.gruppen.probe',
            rohfeld='idee', kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Idee', wort_mehr='Ideen',
            wort_zaehler='Ideen', anzeigefelder=[{'pfad': 'ablage', 'titel': 'Ablageort'}],
            suchfelder=list(SUCHE_GRUPPIERT), sortfelder=_sortfelder(SORT_GRUPPIERT)),
        E3B_TEXT: _probe_optionen('o_w_tab', reihe='daten.laeufe_probe', gruppen='daten.gruppen.probe',
            rohfeld='was', kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Fall', wort_mehr='Fälle',
            wort_zaehler='Fällen', alterfeld='seit', suchfelder=['was', 'nr'],
            sortfelder=[*_sortfelder([('alt', 'Älteste zuerst', 'seit', 'zahl', 'ab')]),
                        dict(wert='name', name='Routine', pfad='nr', art='text', richtung='auf', gruppe_nur=True)]),
        E3B_ALTER: _probe_optionen('o_wv_tab', reihe='daten.posten_probe', gruppen='', rohfeld='posten',
            kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Posten', wort_mehr='Posten',
            wort_zaehler='Posten', alterfeld='seit', alterwort='Liegt seit', nebenfeld='wer',
            nebenwort='Zuständig ist', ticketfelder=True, suchfelder=['posten'],
            sortfelder=_sortfelder([('alt', 'Älteste zuerst', 'seit', 'zahl', 'ab')])),
        E3B_TICKET: _probe_optionen('o_ho_tab', reihe='daten.kranz_probe', gruppen='daten.gruppen.kranz',
            rohfeld='was', kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Punkt', wort_mehr='Punkte',
            wort_zaehler='Punkten', ticketfelder=True, suchfelder=['was'],
            sortfelder=_sortfelder([('a', 'Text von A', 'was', 'text', 'auf')])),
        E3B_OHNE_GRUPPIERUNG: _probe_optionen('o_gl_tab', reihe='daten.laeufe', gruppen='daten.gruppen.fehlt',
            rohfeld='welle', wort_ein='Lauf', wort_mehr='Läufe', wort_zaehler='Läufen', suchfelder=['welle'],
            sortfelder=_sortfelder([('a', 'Welle von A', 'welle', 'text', 'auf')])),
        E3B_LANG: _probe_optionen('o_sy_dienste', reihe='daten.lang_probe', gruppen='daten.gruppen.lang',
            rohfeld='was', kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Fall', wort_mehr='Fälle',
            wort_zaehler='Fällen', suchfelder=['was'],
            sortfelder=_sortfelder([('a', 'Text von A', 'was', 'text', 'auf')])),
        E3B_OHNE_ALTER: _probe_optionen('o_sy_dienste', reihe='daten.neben_probe', gruppen='daten.gruppen.neben',
            rohfeld='was', kurzfeld='kurz_text', kurzstand='kurz_aktuell', wort_ein='Fall', wort_mehr='Fälle',
            wort_zaehler='Fällen', nebenfeld='wer', nebenwort='Zuständig ist', suchfelder=['was'],
            sortfelder=_sortfelder([('a', 'Text von A', 'was', 'text', 'auf')])),
        **{slug: _probe_optionen('o_sy_dienste', reihe='daten.neben_probe', gruppen='', rohfeld='was', kurzfeld='',
            kurzstand='', klartext=True, wort_ein='Fall', wort_mehr='Fälle', wort_zaehler='Fällen', suchfelder=['was'],
            sortfelder=_sortfelder([('a', 'Text von A', 'was', 'text', 'auf')]), **neben)
           for slug, neben in ((E4_KLAR_NEBEN, {'nebenfeld': 'wer', 'nebenwort': 'Zuständig ist'}),
                               (E4_KLAR_OHNE, {}))},
    }
    for slug, neu in seiten.items():
        start = zeilen.index(f'    slug: {slug}')
        assert zeilen[start + 1].startswith('    columns:'), f'Probe-Aufbau: columns-Zeile von {slug}'
        zeilen[start + 1] = neu
    (vorlage / 'glance.yml').write_text('\n'.join(zeilen) + '\n', encoding='utf-8')
    with _vorlage(vorlage), bestand.glance_starten(tmp / 'lauf', True) as (url, ziel):
        erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
        gruppiert, texte, ticket = _probe_zeilen_gruppiert(), _probe_zeilen_text(), _probe_zeilen_ticket()
        # Titel absichtlich ohne den Schlüssel: der Kopf muss den Schlüssel selbst zeigen.
        textgruppen = [dict(g, titel=f'Gruppe {i + 1}') for i, g in enumerate(_probe_gruppen(texte))]
        for quelle, daten in (
                ('hooks_skripte', {'skripte': _probe_zeilen_flach(), 'kranz_probe': ticket,
                                   'gruppen': {'kranz': _probe_gruppen(ticket)}}),
                ('vergessen', {'ideen': gruppiert, 'gruppen': {'probe': _probe_gruppen(gruppiert)}}),
                ('wartende', {'laeufe_probe': texte, 'gruppen': {'probe': textgruppen}}),
                ('wiedervorlagen', {'posten_probe': _probe_zeilen_alter()}),
                ('graph', {}),
                ('system', {'lang_probe': _probe_zeilen_lang(), 'neben_probe': _probe_zeilen_text(),
                            'gruppen': {'lang': _probe_gruppen(_probe_zeilen_lang()),
                                        'neben': _probe_gruppen(_probe_zeilen_text())}})):
            pfad = ziel / f'assets/daten/{quelle}.json'
            huelle = json.loads(pfad.read_text(encoding='utf-8'))
            huelle['daten'].update(daten)
            huelle['erzeugt_um'] = erzeugt
            bestand.ce.json_schreiben(pfad, huelle)
        # Nicht auf die Ticket-Seite warten: bei einem Vorlagen-Fehler trägt sie keinen Kopf (eigener Test).
        for slug in set(seiten) - {E3B_TICKET}:
            bestand.warte_auf(_mit_stand(url, slug, erzeugt), f'E3b-Probe: {slug} zeigt die Probe-Daten nicht')
        yield _Probe(url, erzeugt)


def _probe_dom(probe, slug):
    dom = probe.dom(slug)
    if dom.select_one('.detail-liste') is None:
        _markup_fehlt('.detail-liste (Option liste: true)', slug)
    return dom


def _probe_laden(page, probe, slug, fehler):
    _probe_dom(probe, slug)  # fehlt der Baustein: sofort rot, kein Warten im Browser
    page.on('pageerror', lambda e: fehler.append(str(e)))
    page.goto(f'{probe.url}/{slug}')
    page.wait_for_selector('.dl-bedienung:not([hidden])')


JS_PLAETZE = """() => [...document.querySelectorAll('.detail-liste > details.dl-eintrag')]
    .map(e => Number(e.dataset.pos))"""


def test_liste_nennt_das_wort_der_seite(probe):
    """Bauplan W14 E3b: das Wort der Seite statt fest „Handgriffe“ (Zähler, Gruppen- und Spaltenkopf).

    Nächster: test_gruppierung_kommt_fertig_aus_dem_sammler (verlangt „<n> Handgriffe“ im Gruppenkopf);
    nur neu: auf einer fremden Seite steht „Handgriff…“ im Zähler (Vorlage oder cockpit.js), Kopf oder Eintrag.
    Grenze: Menü und Nachbar-Links nennen Seitennamen mit „Handgriffe“ und zählen nicht.
    """
    fehler = []
    with _browser() as page:
        for slug, anzahl, wort in ((E3B_FLACH, 8, 'Skripten'), (E3B_GRUPPIERT, 8, 'Ideen')):
            dom = _probe_dom(probe, slug)
            for weg in dom.select('details.alle-seiten, nav.dk-nachbarn, script, style'):
                weg.decompose()
            texte = [dom.get_text(' ')] + [str(t.get(a)) for t in dom.find_all(True)
                                          for a in ('title', 'placeholder', 'aria-label') if t.get(a)]
            assert not [t for t in texte if 'handgriff' in t.casefold()], f'{slug}: „Handgriff“ auf fremder Seite'
            assert dom.select_one('output.dl-zaehler').get_text(strip=True) == f'{anzahl} von {anzahl} {wort}'
            _probe_laden(page, probe, slug, fehler)
            page.fill('input[type=search]', 'messwerte' if slug == E3B_FLACH else 'hafenkran')
            treffer = 2 if slug == E3B_FLACH else 1
            assert page.locator('output.dl-zaehler').inner_text() == f'{treffer} von {anzahl} {wort}', slug
    koepfe = {g['data-nr']: g.select_one('summary').get_text(' ', strip=True)
              for g in _probe_dom(probe, E3B_GRUPPIERT).select(GRUPPE)}
    assert re.search(r'\b3 Ideen\b', koepfe['11']) and re.search(r'\b1 Idee\b', koepfe['14']), koepfe
    assert not fehler, fehler


def test_suche_liest_die_suchfelder_der_seite(probe):
    """Bauplan W14 E3b: die Suche liest die suchfelder der Seite; fehlende Handgriff-Felder brechen nichts ab.

    Nächster: test_suche_findet_nur_daten (feste Handgriff-Felder);
    nur neu: Suche wirft ohne .dl-roh/.dl-grund/.dl-befehl, findet nichts in eigenen Feldern, liest fremde Felder
    (`intern`) oder Beschriftungen. Grenze: Fixture-Daten; ein Feld fehlt in einzelnen Zeilen.
    """
    fehler = []
    with _browser() as page:
        _probe_laden(page, probe, E3B_FLACH, fehler)
        for wort in ('alpha', 'messwerte', 'zebra', 'clown', 'startet', 'geheimwort', 'dateikennung', 'zuständig'):
            soll = [i for i, z in enumerate(probe.flach)
                    if any(wort in str(z.get(f) or '').casefold() for f in SUCHE_FLACH)]
            page.fill('input[type=search]', wort)
            assert sorted(_sichtbare_eintraege(page)) == soll, f'Suche {wort!r}: falsche Einträge'
            assert _zaehler(page) == (len(soll), 8), f'Suche {wort!r}: Zähler'
        page.fill('input[type=search]', '')
        assert sorted(_sichtbare_eintraege(page)) == list(range(8))
        _probe_laden(page, probe, E3B_GRUPPIERT, fehler)
        for wort, soll, gruppen in (('keller', [0], [11]), ('windrad', [1], [12]), ('ablageort', [], [])):
            page.fill('input[type=search]', wort)
            assert sorted(_sichtbare_eintraege(page)) == soll, f'gruppiert, Suche {wort!r}'
            assert page.evaluate(JS_SICHTBAR) == gruppen, f'gruppiert, Suche {wort!r}: Gruppen'
    assert not fehler, fehler


def test_sortfelder_je_seite_stellen_dom_um(probe):
    """Bauplan W14 E3b: `sortfelder` (Name, Wertspalte, Art Zahl/Text/Zeit) bestimmen Auswahl und Reihenfolge.

    Nächster: test_umsortieren_stellt_dom_um (nur alt/neu/nr der Handgriffe);
    nur neu: nur Alter/Ticket-Nummer sortierbar; Zahlen als Text; Zeit ohne Zeitzone; fehlende Werte vorn;
    Gleichstand gedreht; Vorgabe beim Laden nicht angewandt; Knoten neu gebaut.
    Grenze: Fixture-Daten; Text-Sortierung nur mit Groß/Klein und einem Umlaut.
    """
    fehler = []

    def markieren(page):
        page.evaluate("() => document.querySelectorAll('details').forEach(e => { e.__ks_marke = true; })")

    def pruefe_knoten(page, wert):
        assert page.evaluate(f"""() => [...document.querySelectorAll('{GRUPPE}, {EINTRAG}')]
            .every(e => e.__ks_marke === true && getComputedStyle(e).order === '0')"""), f'{wert}: Knoten neu gebaut'

    with _browser() as page:
        for slug, sortfelder in ((E3B_FLACH, SORT_FLACH), (E3B_GRUPPIERT, SORT_GRUPPIERT)):
            _probe_laden(page, probe, slug, fehler)
            optionen = page.evaluate("""() => [...document.querySelectorAll('select.dl-reihenfolge option')]
                .map(o => [o.value, o.textContent.trim()])""")
            assert optionen == [[s[0], s[1]] for s in sortfelder], f'{slug}: Auswahl {optionen}'
            assert page.input_value('select.dl-reihenfolge') == sortfelder[0][0], f'{slug}: Vorgabe'
            markieren(page)
            for sortfeld in (*sortfelder, sortfelder[0]):
                page.select_option('select.dl-reihenfolge', sortfeld[0])
                if slug == E3B_FLACH:
                    assert page.evaluate(JS_PLAETZE) == _sortiert(probe.flach, range(8), sortfeld), sortfeld[0]
                else:
                    assert _ordnung(page) == _sortiert_gruppen(probe.gruppiert, sortfeld), sortfeld[0]
                pruefe_knoten(page, sortfeld[0])
            _probe_laden(page, probe, slug, fehler)  # frisch geladen: Vorgabe ohne Wahl
            ist = page.evaluate(JS_PLAETZE) if slug == E3B_FLACH else _ordnung(page)
            soll = (_sortiert(probe.flach, range(8), sortfelder[0]) if slug == E3B_FLACH
                    else _sortiert_gruppen(probe.gruppiert, sortfelder[0]))
            assert ist == soll, f'{slug}: beim Laden nicht in der Reihenfolge der Vorgabe'
    assert not fehler, fehler


def test_liste_ohne_gruppierfeld_ist_flach(probe):
    """Bauplan W14 E3b: Gruppierfeld oder keins (flache Liste); die Einträge zeigen die anzeigefelder der Seite.

    Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (nur gruppiert);
    nur neu: leere oder erfundene Gruppen, „Gruppierung fehlt“ statt Liste, verlorene Zeilen, feste
    Handgriff-Überschriften statt anzeigefelder, „null“ bei fehlendem Wert, leerer Original-Link.
    Grenze: Fixture-Daten; Aussehen prüft niemand.
    """
    dom = _probe_dom(probe, E3B_FLACH)
    eintraege = dom.select('.detail-liste > details.dl-eintrag')
    assert not dom.select('.dl-gruppe'), 'flache Liste hat Gruppen'
    assert sorted(int(e['data-pos']) for e in eintraege) == list(range(8)) and len(dom.select(EINTRAG)) == 8
    for e in eintraege:
        zeile = probe.flach[int(e['data-pos'])]
        kurz = zeile.get('kurz_text') or zeile['beschreibung']
        assert e.select_one('summary .dl-kurz').get_text(strip=True) == kurz
        text = ' '.join(e.get_text(' ').split())
        for pfad, titel in (('kennung', 'Dateikennung'), ('besitzer', 'Zuständig')):
            if zeile.get(pfad):
                assert titel in text and zeile[pfad] in text, f'Anzeigefeld {titel} fehlt: {text!r}'
        assert not re.search(r'\b(None|null|undefined)\b|<nil>', text), text
        assert 'Warum nur Du' not in text and 'Was bisher geschah' not in text, text
        assert not e.select('a[href=""], a.dl-original'), 'Original-Link ohne url in der Zeile'
    fehler = []
    with _browser() as page:
        _probe_laden(page, probe, E3B_FLACH, fehler)
        for wert, *_ in SORT_FLACH:
            page.select_option('select.dl-reihenfolge', wert)
            assert page.locator('.dl-gruppe').count() == 0 and len(page.evaluate(JS_PLAETZE)) == 8, wert
        assert not page.locator('button.dl-ansicht:visible').count(), 'Ansicht-Schalter ohne Gruppen'
        page.click('button.dl-alle[data-alle="auf"]')
        assert page.evaluate(f"() => [...document.querySelectorAll('{EINTRAG}')].every(e => e.open)")
        assert sorted(_sichtbare_eintraege(page)) == list(range(8))
    assert not fehler, fehler


# Datenattribute der Handgriffe-Seiten vor dem Bau; neue (z. B. Sortierwerte) darf der Bau ergänzen.
DATEN_VOR_E3B = ('data-nr', 'data-pos', 'data-anzahl', 'data-alter', 'data-kurz', 'data-titel-fehlt',
                 'data-ansicht', 'data-alle', 'data-zustand', 'data-erzeugt', 'data-quelle', 'data-warn-ab-s')


def _abzug(html):
    dom = _dom(html)
    for weg in dom.select('script, style'):
        weg.decompose()
    return {
        'text': ' '.join(dom.get_text(' ').split()),
        'links': [(a.get_text(strip=True), a.get('href'), a.get('target'), a.get('rel')) for a in dom.select('a')],
        'daten': [(e.name, {k: e[k] for k in DATEN_VOR_E3B if e.has_attr(k)}) for e in dom.find_all(True)
                  if any(e.has_attr(k) for k in DATEN_VOR_E3B)],
        'tooltips': [e['title'] for e in dom.find_all(title=True)],
        'auswahl': [(o.get('value'), o.get_text(strip=True), o.has_attr('selected')) for o in dom.select('option')],
    }


JS_ABZUG = """() => ({
    text: [...document.querySelectorAll('.dl-bedienung, .dl-spalten, .detail-liste, .dl-hinweis')]
        .map(e => e.innerText),
    ordnung: [...document.querySelectorAll('.detail-liste details')].filter(e => e.getClientRects().length > 0)
        .map(e => [e.className, e.dataset.nr, e.dataset.pos, e.open]),
    links: [...document.querySelectorAll('.detail-liste a')].filter(e => e.getClientRects().length > 0)
        .map(a => a.getAttribute('href'))})"""

BEDIENFOLGE = (('select', 'neu'), ('select', 'nr'), ('ansicht', 'alter'), ('select', 'alt'), ('ansicht', 'ticket'),
               ('suche', 'gleich alt'), ('suche', 'füll'), ('suche', '#9001'), ('suche', 'alpha-ticket'),
               ('suche', 'kommentar'), ('suche', ''), ('alle', 'auf'), ('alle', 'zu'))


def _bedient(page, url, slug):
    page.goto(f'{url}/{slug}')
    page.wait_for_selector('.dl-bedienung:not([hidden])')
    staende = [page.evaluate(JS_ABZUG)]
    for art, wert in BEDIENFOLGE:
        if art == 'select':
            page.select_option('select.dl-reihenfolge', wert)
        elif art == 'suche':
            page.fill('input[type=search]', wert)
        else:
            page.click(f'button.dl-{art}[data-{art}="{wert}"]')
        staende.append(page.evaluate(JS_ABZUG))
    return staende


def test_handgriffe_seiten_bleiben_nach_umbau_gleich(e2, tmp_path):
    """Bauplan W14 E3b: die Handgriffe-Seiten bleiben gleich (Text, Reihenfolge, Links, Datenattribute).

    Absicherung: darf grün sein. Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (Zahl, kein Vergleich);
    nur neu: der Umbau verliert ein Feld, ändert ein Wort, einen Link, die Reihenfolge oder das Verhalten der
    Bedienung gegenüber dem Stand VOR_E3B auf denselben Daten.
    Grenze: Fixture-Daten; Aussehen (CSS) prüft der Vergleich nur, soweit es Sichtbarkeit ändert.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        text = subprocess.run(['git', 'show', f'{VOR_E3B}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(text)
    quelle = e2.ziel / 'assets/daten/halte.json'
    erzeugt = json.loads(quelle.read_text(encoding='utf-8'))['erzeugt_um']
    _warte_eintraege(e2, 45, erzeugt)
    with _vorlage(alt), bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E2_SEITEN:
            # W13 E6: allein der Menü-Abschnitt 7 ist neu (acht Seiten statt „nur Fenster, #5171“);
            # seine Einträge prüfen test_menue_alle_seiten_* und test_e6_*.
            def ohne_bereich7(html):
                rest, anzahl = re.subn(r'<section><h3>7 · Kosten und Ertrag</h3>.*?</section>', '', html,
                                       flags=re.DOTALL)
                assert anzahl == 1, f'{slug}: Menü-Abschnitt 7 nicht genau einmal'
                return rest
            vorher = _abzug(ohne_bereich7(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt),
                                                            f'{slug}: Vorher-Stand zeigt die Daten nicht')))
            nachher = _abzug(ohne_bereich7(bestand.http(f'{e2.url}/api/pages/{slug}/content/')))
            assert len([d for d in vorher['daten'] if 'data-alter' in d[1]]) == 45, 'Testaufbau: Vorher-Stand leer'
            for teil in vorher:
                assert nachher[teil] == vorher[teil], f'{slug}: {teil} weicht vom Stand vor E3b ab'
        with _browser() as page:
            for slug in E2_SEITEN:
                vorher, nachher = _bedient(page, alt_url, slug), _bedient(page, e2.url, slug)
                for schritt, a, n in zip((('laden', ''), *BEDIENFOLGE), vorher, nachher, strict=True):
                    assert n == a, f'{slug}: nach {schritt} anders als vor E3b'


def _messskript(tmp_path, monkeypatch, *argumente):
    """Kopie des Messskripts in einem Wegwerf-Repo als Modul, Messfunktionen ersetzt (kein Glance, kein Browser).

    Die Kopie lenkt ROOT und den getrennten Papier-Ort nach tmp; Argumente werden beim Import gelesen.
    """
    repo, live = tmp_path / 'repo', tmp_path / 'lokal/ks-bau/cockpit/assets/daten'
    cockpit = repo / 'tools/cockpit'
    if not cockpit.exists():
        shutil.copytree(ECHTE_VORLAGE, cockpit,
                        ignore=shutil.ignore_patterns('__pycache__'))
        live.mkdir(parents=True)
        (live / 'halte.json').write_text('{"daten": {}}', encoding='utf-8')
    # B'7.3c: Vorgabe-Ausgaben folgen papier_basis(), nicht mehr allein ROOT (H5).
    monkeypatch.setenv('KS_PAPIER_ROOT', str(repo))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'lokal'))
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(sys, 'argv', ['messung_detailseiten.py', *argumente])
    spec = importlib.util.spec_from_file_location('w14_messprobe', cockpit / 'messung_detailseiten.py')
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    lauf = {'stand': None, 'menge': (0, 0), 'scheitert': None, 'gescheitert': 0, 'nummer': {}}

    def daten_schreiben(roh, n, tickets, pfad):
        lauf['stand'] = str(n) if n else 'live'
        lauf['menge'] = (n or 50, tickets or 26)
        return lauf['menge']

    def messen(pw, port, slug):
        schluessel = (lauf['stand'], slug)
        lauf['nummer'][schluessel] = lauf['nummer'].get(schluessel, 0) + 1
        if lauf['scheitert'] == (*schluessel, lauf['nummer'][schluessel]):
            lauf['gescheitert'] += 1
            raise TimeoutError('Probe: dieser Lauf scheitert')
        return dict(api=100, stehen=100, suche=10, umsortieren=10, cpu=None, treffer='',
                    eintraege=lauf['menge'][0], gruppen=lauf['menge'][1])

    class Prozess:
        returncode = 0

        def __init__(self, *args, **kwargs):
            pass

        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

    @contextmanager
    def playwright():
        yield None

    for name, ersatz in (('daten_schreiben', daten_schreiben), ('messen', messen), ('bereit', lambda port, p: None),
                         ('frei', lambda: 1), ('sync_playwright', playwright),
                         ('subprocess', SimpleNamespace(Popen=Prozess, STDOUT=subprocess.STDOUT,
                                                        DEVNULL=subprocess.DEVNULL))):
        monkeypatch.setattr(modul, name, ersatz)
    return modul, lauf, repo


def test_messung_meldet_ja_nur_ohne_gescheiterten_lauf(tmp_path, monkeypatch, capsys):
    """E3b Punkt (a): „ja“ nur, wenn kein Lauf in irgendeinem Stand scheitert (cr-bc1a68b8afc6-86f2302-1).

    Nächster: keiner (Suche 'messung_detailseiten' in tests/: kein Treffer);
    nur neu: ein gescheiterter Lauf in einem anderen Stand als 247/322 lässt „ja“ und Exit 0 stehen.
    Grenze: Messfunktionen ersetzt; ein Lauf je Stand scheitert, nicht jede Kombination.
    """
    ausgabe = tmp_path / 'ergebnis.md'
    modul, lauf, _ = _messskript(tmp_path, monkeypatch, str(ausgabe))

    def urteil():
        lauf['nummer'].clear()
        ausgabe.unlink(missing_ok=True)
        code = modul.main()
        return code, [z for z in ausgabe.read_text(encoding='utf-8').splitlines()
                      if re.search(r':\s*(ja|nein)\b', z)]

    code, zeilen = urteil()
    assert code == 0 and len(zeilen) == 1 and re.search(r':\s*ja\b', zeilen[0]), ('Kontrolle ohne Fehler', code, zeilen)
    for stand, slug, nummer in (('live', 'hg_tab-detail', 1), ('1500', 'h_kpi-detail', 2),
                                ('247', 'hg_tab-detail', 3), ('322', 'h_kpi-detail', 1)):
        lauf['scheitert'], lauf['gescheitert'] = (stand, slug, nummer), 0
        code, zeilen = urteil()
        assert lauf['gescheitert'] == 1, 'Testaufbau: der Lauf ist nicht gescheitert'
        assert code != 0 and zeilen and all(re.search(r':\s*nein\b', z) for z in zeilen), (
            f'Lauf {stand}/{slug}/{nummer} gescheitert, trotzdem: Exit {code}, {zeilen}')
    capsys.readouterr()


def test_messung_ohne_ausgabe_ueberschreibt_keine_ergaenzte_datei(tmp_path, monkeypatch, capsys):
    """E3b Punkt (b): ein Lauf ohne Argument überschreibt keine von Hand ergänzte Messdatei.

    Nächster: keiner (Suche 'messung_e3' in tests/: kein Treffer);
    nur neu: messung_e3.md (oder die Datei des vorigen Laufs) wird samt Handergänzung ersetzt.
    Grenze: Wegwerf-Repo in tmp; wohin das Skript stattdessen schreibt oder ob es abbricht, ist frei.
    """
    modul, _, repo = _messskript(tmp_path, monkeypatch)
    alt = repo / 'docs/belege/cockpit_w14/messung_e3.md'
    alt.parent.mkdir(parents=True)
    hand = '# Messung\n\n## Nachmessung\n\nHANDERGAENZUNG-ALT\n'
    alt.write_text(hand, encoding='utf-8')

    def laufen():
        try:
            modul.main()
        except (SystemExit, FileExistsError):
            pass  # Weigern ist erlaubt
        assert 'HANDERGAENZUNG-ALT' in alt.read_text(encoding='utf-8'), 'messung_e3.md überschrieben'

    laufen()
    neu = sorted(tmp_path.rglob('*.md'))
    for pfad in neu:  # auch eine Datei des ersten Laufs ergänzt jemand von Hand
        pfad.write_text(pfad.read_text(encoding='utf-8') + 'HANDERGAENZUNG-NEU\n', encoding='utf-8')
    laufen()
    for pfad in neu:
        assert 'HANDERGAENZUNG-NEU' in pfad.read_text(encoding='utf-8'), f'{pfad.name}: Handergänzung überschrieben'
    capsys.readouterr()


def _neu_geladen(page, frist):
    from playwright.sync_api import TimeoutError as PwTimeout

    try:
        page.wait_for_function('() => window.__vor_neuladen === undefined', timeout=frist)
    except PwTimeout:
        return False
    return True


def _bis_vor_takt(page, takt_nr, vorher_ms):
    rest = page.evaluate('() => window.__takt') + takt_nr * NEULADEN_MS - page.evaluate('() => Date.now()')
    assert rest > vorher_ms, 'Testaufbau: Takt liegt schon zu nah'
    page.clock.run_for(rest - vorher_ms)


def test_neuladen_wartet_30_s_nach_fokus_und_klick_ohne_wertaenderung(e2):
    """E3b Punkt (c): Fokus, Klick und Taste ohne Wertänderung halten je 30 s auf, danach lädt der nächste Takt.

    Absicherung: darf grün sein. Nächster: test_neuladen_haelt_nur_bei_junger_eingabe_an (nur mit Wertänderung);
    nur neu: nur eine Wertänderung hält auf, Fokus, Klick oder Taste nicht, oder das Neuladen bleibt danach aus.
    Grenze: Test-Uhr; Auslöser 28 s vor dem Takt; 2 s Warten auf „nichts geschieht“ ist das Geprüfte.
    """
    with _browser() as page:
        page.clock.install()
        page.add_init_script(f'({JS_TAKT_MERKEN})()')
        for feld in ('input[type=search]', 'select.dl-reihenfolge'):
            for ausloeser in ('fokus', 'klick', 'taste'):
                fall = f'{feld}, {ausloeser}'
                _liste_laden(page, e2)
                page.wait_for_selector('.dl-bedienung:not([hidden])')
                page.evaluate('() => { window.__vor_neuladen = true; }')
                if ausloeser != 'fokus':  # Fokus lange vorher: nur Klick bzw. Taste ist dann jung
                    _bis_vor_takt(page, 1, 100_000)
                    page.focus(feld)
                _bis_vor_takt(page, 1, 28_000)
                vorher = page.input_value(feld)
                if ausloeser == 'fokus':
                    page.focus(feld)
                elif ausloeser == 'klick':
                    page.click(feld)
                else:
                    page.keyboard.press('Shift')
                assert page.input_value(feld) == vorher, f'{fall}: Testaufbau, Wert geändert'
                page.clock.run_for(29_000)
                assert not _neu_geladen(page, 2000), f'{fall}: neu geladen, obwohl erst 28 s vergangen waren'
                _bis_vor_takt(page, 2, -500)
                assert _neu_geladen(page, 3000), f'{fall}: nach Ablauf der 30 s lädt der nächste Takt nicht'


JS_RUHE = """() => new Promise(fertig => {
    // Zustand statt Wartezeit: erst wenn die Liste sichtbar ist und die Lage 30 Bild-Takte lang steht.
    let letzte = null, gleich = 0;
    const takt = () => {
        const liste = document.querySelector('.detail-liste');
        const oben = liste && liste.getClientRects().length ? liste.getBoundingClientRect().top : null;
        gleich = oben !== null && oben === letzte ? gleich + 1 : 0;
        letzte = oben;
        if (gleich >= 30) fertig(); else requestAnimationFrame(takt);
    };
    requestAnimationFrame(takt);
})"""


def test_neuladen_behaelt_leseposition(e2):
    """E3b Punkt (d): nach dem automatischen Neuladen ist dieselbe Stelle wieder sichtbar (cr-15d945942665-6ec64b8-1).

    Nächster: test_neuladen_behaelt_ansicht_und_suche (Zustand der Liste, keine Scroll-Lage);
    nur neu: Suche und Einträge sind zurück, die Seite steht aber wieder oben; mit und ohne aktive Suche.
    Grenze: Test-Uhr; ein Fenster 1000 x 500; dieselbe Stelle = derselbe Eintrag auf 40 px genau.
    """
    with _browser(viewport={'width': 1000, 'height': 500}) as page:
        page.clock.install()
        for suche in ('', 'füll'):
            fall = f'Suche {suche!r}'
            _liste_laden(page, e2)
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            page.fill('input[type=search]', suche)
            page.evaluate(JS_RUHE)
            sichtbare = _sichtbare_eintraege(page)
            sichtbare_folge = [p for _, pos in _ordnung(page) for p in pos if p in sichtbare]
            ziel = f'{EINTRAG}[data-pos="{sichtbare_folge[len(sichtbare_folge) * 2 // 3]}"]'
            oben = f"() => document.querySelector('{ziel}').getBoundingClientRect().top"
            page.evaluate(f"() => document.querySelector('{ziel}').scrollIntoView({{block: 'start', behavior: 'instant'}})")
            vorher = page.evaluate(oben)
            assert page.locator(f'{GRUPPE} summary').first.bounding_box()['y'] < -300, 'Testaufbau: nicht gescrollt'
            page.evaluate('() => { window.__vor_neuladen = true; }')
            page.clock.fast_forward(NEULADEN_MS + 5000)  # Eingabe älter als 30 s: lädt auch mit Cursor in der Suche
            assert _neu_geladen(page, 5000), f'{fall}: Testaufbau, Seite lud nicht neu'
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            page.evaluate(JS_RUHE)
            assert page.input_value('input[type=search]') == suche, f'{fall}: Suche weg'
            nachher = page.evaluate(oben)
            assert abs(nachher - vorher) <= 40, (
                f'{fall}: Leseposition verloren, gelesener Eintrag stand bei {vorher:.0f} px, jetzt {nachher:.0f} px')


# W14 E3b, Funde aus dem Audit 50aa84549ca6 (Tests vor dem Nachbessern).
def test_gruppen_mit_text_als_schluessel(probe):
    """Audit 50aa84549ca6 (gc-r0-s1-1): Gruppenschlüssel darf Text sein; Kopf, data-nr, Merken, Suche, Sortieren.

    Nächster: test_liste_nennt_das_wort_der_seite (nur Zahl-Schlüssel);
    nur neu: jeder Text-Schlüssel wird zu „#0“, alle Gruppen teilen data-nr und klappen nach dem Neuladen gemeinsam zu.
    Grenze: Fixture-Daten; Schlüssel ohne Sonderzeichen.
    """
    namen = ['Morgenpost', 'Abendlauf', 'Nachtwache']
    dom = _probe_dom(probe, E3B_TEXT)
    gruppen = dom.select(GRUPPE)
    assert [g['data-nr'] for g in gruppen] == namen, f'data-nr: {[g["data-nr"] for g in gruppen]}'
    for name, g in zip(namen, gruppen, strict=True):
        kopf = g.select_one('summary').get_text(' ', strip=True)
        assert name in kopf and '#' not in kopf, f'Gruppenkopf: {kopf!r}'
        for e in g.select('details.dl-eintrag'):
            assert e['data-nr'] == name and '#' not in e.select_one('summary').get_text(), str(e['data-pos'])
    offen = f"() => [...document.querySelectorAll('{GRUPPE}')].map(g => [g.dataset.nr, g.open])"
    fehler = []
    with _browser() as page:
        page.clock.install()
        _probe_laden(page, probe, E3B_TEXT, fehler)
        page.select_option('select.dl-reihenfolge', 'name')
        assert [n for n, _ in page.evaluate(offen)] == sorted(namen), 'Sortieren nach Text-Schlüssel'
        _zuklappen(page, f'{GRUPPE}[data-nr="Morgenpost"]')
        _neu_laden(page)
        assert dict(page.evaluate(offen)) == {'Abendlauf': True, 'Morgenpost': False, 'Nachtwache': True}
        page.fill('input[type=search]', 'nachtwache')
        assert _sichtbare_eintraege(page) == [3], 'Suche nach dem Text-Schlüssel'
    assert not fehler, fehler


def test_flache_liste_zeigt_alter_und_nebenspalte(probe):
    """Audit 50aa84549ca6 (cr-3, gc-r0-s1-2/4): flach wirken alterfeld und nebenfeld; keine festen Wörter.

    Nächster: test_liste_ohne_gruppierfeld_ist_flach (flach ohne Alters- und Nebenspalte);
    nur neu: Spaltenköpfe ohne Zellen; „Wartet seit“ für jedes alterfeld; „Ticket-Gruppierung“ für jede Quelle.
    Grenze: Fixture-Daten; Zellen = summary-Kinder ohne Marke und Ticket-Nummer, ihre Lage prüft niemand.
    """
    dom = _probe_dom(probe, E3B_ALTER)
    koepfe = [k.get_text(strip=True) for k in dom.select('.dl-spalten > span')]
    eintraege = dom.select('.detail-liste > details.dl-eintrag')
    zeilen = _probe_zeilen_alter()
    assert len(koepfe) == 3 and len(eintraege) == len(zeilen), (koepfe, len(eintraege))
    alter = ['heute', '1 Tag', '5 Tage', 'Alter unbekannt', 'Alter unbekannt']
    for e in eintraege:
        i = int(e['data-pos'])
        zellen = [c.get_text(strip=True) for c in e.select('summary > span')
                  if not {'dl-marke', 'dl-ticket'} & set(c.get('class', []))]
        assert zellen == [alter[i], zeilen[i]['posten'], zeilen[i]['wer']], f'Eintrag {i}: Zellen {zellen}'
    assert koepfe == ['Liegt seit', 'Posten', 'Zuständig ist'], f'alterwort nicht übernommen: {koepfe}'
    ohne_wort = _probe_dom(probe, E3B_TEXT).select_one('.dl-spalten > span').get_text(strip=True)
    assert ohne_wort == 'Alter', f'ohne alterwort: {ohne_wort!r}'
    text = ' '.join(probe.dom(E3B_OHNE_GRUPPIERUNG).get_text(' ').split())
    assert 'nicht abgerufen: Gruppierung fehlt im alten Datenstand' in text, text[-200:]


def test_alle_eintraege_ohne_alterfeld_bleibt_lesbar(probe):
    """Audit 50aa84549ca6 (cr-2, gc-r0-s1-3): „Alle Einträge“ ohne alterfeld behält eine lesbare Zeile.

    Nächster: test_schmal_alle_nach_alter_lesbar (Handgriffe mit Alter, 400 px);
    nur neu: die Ticket-Nummer bekommt die breite Spalte, der Text wird abgeschnitten, die Marke bricht um.
    Grenze: 1600 px, gemessene Rahmen; Lesbarkeit der Schrift prüft nur Hans.
    """
    fehler = []
    with _browser(viewport={'width': 1600, 'height': 900}) as page:
        _probe_laden(page, probe, E3B_GRUPPIERT, fehler)
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        page.locator(f'{EINTRAG}[data-pos="0"]').wait_for()
        rahmen = page.evaluate(f"""() => [...document.querySelectorAll('{EINTRAG}')].map(e =>
            Object.fromEntries(['dl-ticket', 'dl-kurz', 'dl-marke'].map(k => {{
                const r = e.querySelector('summary .' + k).getBoundingClientRect();
                return [k, {{breite: r.width, oben: r.top, unten: r.bottom}}]; }})))""")
        assert len(rahmen) == 8
        for r in rahmen:
            ticket, kurz, marke = r['dl-ticket'], r['dl-kurz'], r['dl-marke']
            assert kurz['breite'] > max(ticket['breite'], marke['breite']), (
                f'Text nicht die breiteste Zelle: Nummer {ticket["breite"]:.0f}, Text {kurz["breite"]:.0f}, '
                f'Marke {marke["breite"]:.0f} px')
            for zelle in (ticket, marke):  # gleiche Zeile: die Mitte liegt in der Höhe des Textes
                assert kurz['oben'] <= (zelle['oben'] + zelle['unten']) / 2 <= kurz['unten'], f'Umbruch: {r}'
    assert not fehler, fehler


def test_ticketfelder_ohne_alterfeld_wird_gerendert(probe):
    """Audit 50aa84549ca6 (cr-4): ticketfelder ohne alterfeld liefert die Liste, keinen Vorlagen-Fehler.

    Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (ticketfelder mit alterfeld);
    nur neu: die Vorlage bricht bei `.String $alter` ab, statt der Liste steht eine Fehlermeldung.
    Grenze: Fixture-Daten, gruppierte Liste.
    """
    dom = probe.dom(E3B_TICKET)
    text = ' '.join(dom.get_text(' ').split())
    assert dom.select_one('.detail-liste') is not None, f'keine Liste: {text[-300:]!r}'
    eintraege = {int(e['data-pos']): e for e in dom.select(EINTRAG)}
    assert sorted(eintraege) == [0, 1, 2]
    for i, status in enumerate(('Ticket offen', 'Ticket geschlossen', 'Zustand unbekannt')):
        e = eintraege[i]
        assert e.select_one('footer .dl-status').get_text(strip=True) == status
        assert e.select_one('footer .dl-feld-ticket').get_text(strip=True) == f'#{_probe_zeilen_ticket()[i]["nr"]}'
        assert not e.select('.dl-alter') and not re.search(r'<nil>|<no value>|Alter unbekannt', e.get_text())


# Stellt einen verdeckten Tab nach: document.hidden wahr, requestAnimationFrame hält an, bis er sichtbar wird.
# Der Merker liegt in sessionStorage, damit auch die neu geladene Seite verdeckt bleibt.
JS_VERDECKBAR = """(() => {
    const halt = [], echt = window.requestAnimationFrame;
    const verdeckt = () => !!sessionStorage.getItem('__verdeckt');
    Object.defineProperty(document, 'hidden', {configurable: true, get: verdeckt});
    Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => verdeckt() ? 'hidden' : 'visible'});
    window.requestAnimationFrame = fn => verdeckt() ? halt.push(fn) : echt.call(window, fn);
    window.__verdecken = an => {
        if (an) sessionStorage.setItem('__verdeckt', '1'); else sessionStorage.removeItem('__verdeckt');
        document.dispatchEvent(new Event('visibilitychange'));
        if (!an) halt.splice(0).forEach(fn => echt.call(window, fn));
    };
})()"""


def test_leseposition_uebersteht_zwei_takte_im_hintergrund(e2):
    """Audit 50aa84549ca6 (cr-1): zwei Neulade-Takte im verdeckten Tab verlieren Stelle, Fokus und Cursor nicht.

    Nächster: test_neuladen_behaelt_leseposition (ein Takt im sichtbaren Tab);
    nur neu: das zweite Neuladen merkt die noch nicht wiederhergestellte Lage (oben, ohne Fokus).
    Grenze: verdeckter Tab nachgestellt (document.hidden, angehaltenes requestAnimationFrame), Test-Uhr; ob der
    Bau neu lädt oder im Hintergrund darauf verzichtet, ist frei.
    """
    from playwright.sync_api import TimeoutError as PwTimeout

    ziel = f'{EINTRAG}[data-pos="30"]'
    oben = f"() => document.querySelector('{ziel}').getBoundingClientRect().top"
    with _browser(viewport={'width': 1000, 'height': 500}) as page:
        page.clock.install()
        page.add_init_script(JS_VERDECKBAR)
        _liste_laden(page, e2)
        page.wait_for_selector('.dl-bedienung:not([hidden])')
        page.fill('input[type=search]', 'füll')
        page.evaluate("() => document.querySelector('input[type=search]').setSelectionRange(1, 3)")
        page.evaluate(JS_RUHE)
        page.evaluate(f"() => document.querySelector('{ziel}').scrollIntoView({{block: 'start', behavior: 'instant'}})")
        vorher = page.evaluate(oben)
        assert page.evaluate('() => window.scrollY') > 300, 'Testaufbau: nicht gescrollt'
        page.evaluate('() => window.__verdecken(true)')
        for takt in (1, 2):
            page.evaluate('() => { window.__vor_neuladen = true; }')
            page.clock.fast_forward(NEULADEN_MS + 5000)
            try:  # Takt statt Bild-Takt abfragen: requestAnimationFrame steht
                page.wait_for_function('() => window.__vor_neuladen === undefined', polling=50, timeout=2000)
            except PwTimeout:
                continue  # im Hintergrund nicht neu geladen
            page.wait_for_selector('.dl-bedienung:not([hidden])', state='attached')
        page.evaluate('() => window.__verdecken(false)')
        # E3e: beim Zurückkehren lädt die Seite sofort nach; erst das neue Dokument messen.
        page.wait_for_function('() => window.__vor_neuladen === undefined')
        page.wait_for_selector('.dl-bedienung:not([hidden])')
        page.evaluate(JS_RUHE)
        nachher = page.evaluate(oben)
        lage = page.evaluate("""() => { const s = document.querySelector('input[type=search]');
            return [s.value, document.activeElement === s, s.selectionStart, s.selectionEnd]; }""")
        assert abs(nachher - vorher) <= 40, f'Leseposition verloren: vorher {vorher:.0f} px, jetzt {nachher:.0f} px'
        assert lage == ['füll', True, 1, 3], f'Suche, Fokus, Cursor: {lage}'


# W14 E3b, Restfunde aus dem Audit c65b08416b4e (Tests vor dem Nachbessern).
JS_LADEZEIT = "Object.defineProperty(performance, 'timeOrigin', {configurable: true, value: Date.now()})"


def test_verdeckte_seite_laedt_beim_zurueckkehren_nach(e2):
    """Audit c65b08416b4e (cr, gc-r0-s1-v0-2): lange verdeckt heißt beim Sichtbarwerden sofort neu laden.

    Nächster: test_leseposition_uebersteht_zwei_takte_im_hintergrund (nur: nichts geht verloren);
    nur neu: die Rückkehr zeigt bis zum nächsten Takt den alten Stand; mit und ohne Liste.
    Grenze: verdeckter Tab nachgestellt, Test-Uhr; kurz verdeckt nur mit jungem Stand (1 min); 3 s Warten auf
    „sofort“ (nächster Takt fast 5 Testminuten später). Detailseiten haben heute kein Fenster: .mdl wird eingesetzt
    und über die echte Klick-Naht geöffnet. Unter der Test-Uhr ist performance.timeOrigin (GELADEN_UM) beim Laden
    -1; JS_LADEZEIT setzt den Wert je Seitenaufruf auf die Ladezeit wie in einem echten Browser.
    """
    ziel = f'{EINTRAG}[data-pos="30"]'
    oben = f"() => document.querySelector('{ziel}').getBoundingClientRect().top"

    @contextmanager
    def seite(slug):
        with _browser(viewport={'width': 1000, 'height': 500}) as page:
            page.clock.install()
            page.add_init_script(JS_VERDECKBAR)
            page.add_init_script(JS_LADEZEIT)
            if slug == 'te_mut-detail':
                page.goto(f'{e2.url}/{slug}')
                page.wait_for_selector('.widget-content', state='attached')
                assert not page.locator('.detail-liste').count(), 'Testaufbau: Seite hat eine Liste'
            else:
                _liste_laden(page, e2, slug)
                page.wait_for_selector('.dl-bedienung:not([hidden])')
            yield page

    def verdeckt_und_zurueck(page, dauer):
        page.evaluate('() => { window.__vor_neuladen = true; window.__verdecken(true); }')
        page.clock.fast_forward(dauer)
        page.evaluate('() => window.__verdecken(false)')

    for slug in ('te_mut-detail', 'hg_tab-detail'):
        liste = slug == 'hg_tab-detail'
        with seite(slug) as page:
            verdeckt_und_zurueck(page, 60_000)
            assert not _neu_geladen(page, 2000), f'{slug}: nach 1 min verdeckt neu geladen'
        with seite(slug) as page:
            if liste:
                page.fill('input[type=search]', 'füll')
                page.evaluate(JS_RUHE)
                page.evaluate(f"() => document.querySelector('{ziel}')"
                              ".scrollIntoView({block: 'start', behavior: 'instant'})")
                vorher = page.evaluate(oben)
                assert page.evaluate('() => window.scrollY') > 300, 'Testaufbau: nicht gescrollt'
            verdeckt_und_zurueck(page, NEULADEN_MS + 5000)
            assert _neu_geladen(page, 3000), f'{slug}: nach langer Verdeckung beim Sichtbarwerden nicht neu geladen'
            if liste:
                page.wait_for_selector('.dl-bedienung:not([hidden])')
                page.evaluate(JS_RUHE)
                assert page.input_value('input[type=search]') == 'füll', 'Suche weg'
                nachher = page.evaluate(oben)
                assert abs(nachher - vorher) <= 40, f'Leseposition: vorher {vorher:.0f} px, jetzt {nachher:.0f} px'
    with seite('hg_tab-detail') as page:
        page.evaluate("""() => {
            document.body.insertAdjacentHTML('beforeend', '<a id="t-auf" href="#m-probe">auf</a>'
                + '<div class="mdl" id="m-probe"><a class="mdl-x" href="#!">x</a></div>');
            document.getElementById('t-auf').click();
        }""")
        assert page.locator('#m-probe.open').count() == 1, 'Testaufbau: Fenster nicht offen'
        verdeckt_und_zurueck(page, NEULADEN_MS + 5000)
        assert not _neu_geladen(page, 2000), 'trotz offenem Fenster neu geladen'


def test_leerer_schluessel_zeigt_kein_rautezeichen(probe):
    """Audit c65b08416b4e (gc-r0-s0-v0-1): eine Zeile ohne `nr` zeigt kein alleinstehendes „#“.

    Nächster: test_ticketfelder_ohne_alterfeld_wird_gerendert (Zeilen mit nr);
    nur neu: „#“ ohne Nummer in .dl-ticket (auch in „Alle Einträge“) und im Fuß (.dl-feld-ticket).
    Grenze: flache Liste mit und ohne ticketfelder; die Zelle darf leer sein oder fehlen.
    """
    for slug in (E3B_ALTER, E3B_FLACH):
        dom = _probe_dom(probe, slug)
        assert dom.select(EINTRAG), f'{slug}: Testaufbau, keine Einträge'
        allein = [(z['class'], z.parent.name) for z in dom.select('.detail-liste .dl-ticket, .detail-liste .dl-feld-ticket')
                  if z.get_text(strip=True) == '#']
        assert not allein, f'{slug}: {len(allein)} alleinstehende „#“: {allein[:3]}'


def test_gruppenkopf_ohne_aeltestes_alter_nennt_kein_unbekanntes_alter(probe, e2):
    """Audit c65b08416b4e (gc-r0-s0-v0-2, gc-r0-s1-v0-1): ohne Feld aeltestes_alter kein „Alter unbekannt“.

    Nächster: test_unbekanntes_alter_steht_immer_hinten (Reihenfolge, nicht der Kopftext);
    nur neu: der Kopf behauptet „Alter unbekannt“, obwohl jeder Eintrag ein Alter hat. Feld da und null
    (Handgriffe): der Hinweis bleibt.
    """
    koepfe = [g.get_text(' ', strip=True) for g in _probe_dom(probe, E3B_TEXT).select(f'{GRUPPE} > summary')]
    assert len(koepfe) == 3, koepfe
    assert not [k for k in koepfe if 'Alter unbekannt' in k], f'Feld fehlt, trotzdem: {koepfe}'
    zeilen = [_zeile(0, 9701, None, 'Ohne Alter'), _zeile(1, 9702, 2, 'Mit Alter')]
    with _halte_umgestellt(e2, zeilen):
        for slug in E2_SEITEN:
            dom = _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            kopf = dom.select_one(f'{GRUPPE}[data-nr="9701"] > summary').get_text(' ', strip=True)
            assert 'Alter unbekannt' in kopf, f'{slug}: Feld da und null, Hinweis fehlt: {kopf!r}'


def test_langer_textschluessel_bleibt_in_seiner_spalte(probe):
    """Audit c65b08416b4e (gc-r0-s0-v0-3): langer Text-Schlüssel ragt in „Alle Einträge“ nicht in den Text.

    Nächster: test_alle_eintraege_ohne_alterfeld_bleibt_lesbar (Zahl-Schlüssel);
    nur neu: der Schlüssel überdeckt den Eintragstext, wird unerreichbar abgeschnitten oder verdrängt den Text.
    Grenze: 1600 px, ein Schlüssel mit 65 Zeichen ohne Trennstelle.
    """
    fehler = []
    with _browser(viewport={'width': 1600, 'height': 900}) as page:
        _probe_laden(page, probe, E3B_LANG, fehler)
        page.click('button.dl-ansicht[data-ansicht="alter"]')
        masse = page.evaluate(f"""() => [...document.querySelectorAll('{EINTRAG}')].map(e => {{
            const z = e.querySelector('summary .dl-ticket'), k = e.querySelector('summary .dl-kurz');
            const r = document.createRange(); r.selectNodeContents(z);
            const rahmen = z.getBoundingClientRect();
            const klemmt = getComputedStyle(z).overflowX !== 'visible';
            const rechts = klemmt ? rahmen.right : Math.max(rahmen.right, ...[...r.getClientRects()].map(q => q.right));
            return {{rechts, textLinks: k.getBoundingClientRect().left, text: k.getBoundingClientRect().width,
                    zelle: rahmen.width, title: z.title, voll: e.querySelector('.dl-volltext').textContent,
                    ganz: z.textContent.trim(), abgeschnitten: z.scrollWidth > z.clientWidth + 1}}; }})""")
        assert len(masse) == 2
        for m in masse:
            assert m['ganz'] == LANGER_SCHLUESSEL, f'Schlüssel verändert: {m["ganz"]!r}'
            assert m['rechts'] <= m['textLinks'] + 1, (
                f'Schlüssel ragt in die Textspalte: rechts bis {m["rechts"]:.0f} px, Text ab {m["textLinks"]:.0f} px')
            assert m['text'] >= m['zelle'], f'Schlüssel verdrängt den Text: {m["zelle"]:.0f} zu {m["text"]:.0f} px'
            assert (LANGER_SCHLUESSEL in m['title'] or LANGER_SCHLUESSEL in m['voll']
                    or not m['abgeschnitten']), 'voller Schlüssel nicht erreichbar'
    assert not fehler, fehler


# ===========================================================================
# W14 E4: Wartende und Wiedervorlagen (Test und Bauer halten sich daran)
#   Seiten       w_kpi-detail, w_tab-detail, wv_kpi-detail, wv_tab-detail; jede: .detail-kopf mit Kopfkarten und
#                die flache .detail-liste (Baustein E3b) über daten.eintraege, `_kpi` und `_tab` gleich.
#   Optionen     Die Listen-Optionen stehen nur an den vier Detailseiten (eigener Anker wie *liste_handgriffe), nicht
#                in o_w_tab/o_wv_tab (die Probe-Seiten erben diese Anker) und nicht auf der Startseite.
#   Wartende     Spaltenköpfe .dl-spalten „Ruht seit“, „Ticket“, „Frage an Dich“. summary: .dl-alter (alter_tage;
#                heute, 1 Tag, <n> Tage, Alter unbekannt), a[href=url] mit „#<nr>“, Titel, Frage.
#                Aufgeklappt je eine Überschrift „Frage an Dich“, „Stand laut Ticket“ (stand_notiz; fehlt sie:
#                „Keine Stand-Notiz am Ticket.“), „Marken“, „Zuletzt geändert“ (zuletzt_aktiv als TT.MM.(JJJJ) HH:MM,
#                nie ISO) und a.dl-original. Titel sind verständlicher Text: keine .dl-marke, kein „Rohtext“.
#   Reihenfolge  select.dl-reihenfolge: alt („Am längsten ruhend zuerst“, Vorgabe), neu („Zuletzt bewegt zuerst“),
#                nr („Nach Ticket-Nummer“, aufsteigend wie bei den Handgriffen). Fehlender Wert hinten.
#   Marke        select.dl-filter mit aria-label „Marke“: value '' („alle Marken“, Vorgabe), danach jede Marke
#                einmal, alphabetisch. Wirkt zusammen mit Suche und Reihenfolge; der Zähler zählt das Sichtbare.
#   Neuladen     Das automatische Neuladen merkt die Marke wie Suche und Reihenfolge; fehlt sie im neuen Stand, steht
#                „alle Marken“. Fokus in select.dl-filter hält das Neuladen wie dort höchstens 30 s auf.
#   Suche        Wartende: Nummer („6044“ und „#6044“), Titel, Frage, stand_notiz, Marken. Wiedervorlagen: id,
#                ausloeser, review (ISO), datei, zeile, quelle. Nie feste Beschriftungen.
#   Zähler       output.dl-zaehler „<sichtbar> von <alle> Tickets“ bzw. „… Wiedervorlagen“.
#   Wiedervorl.  Spaltenköpfe „Fällig seit“, „Kennung“, „Auslöser“. summary: .dl-alter (tage_ueber, Worte wie oben),
#                id, ausloeser. Aufgeklappt „Auslöser“ (Wortlaut), „Prüfdatum“, „Datei“, „Zeile“ (darf fehlen, nie
#                None/null), „Quelle“. Reihenfolge alt („Am längsten fällig“, Vorgabe), neu („Zuletzt fällig“),
#                kennung („Kennung“, Text). Kein Original-Link ohne url.
#   Kopfkarten   in .detail-kopf wie bei den Handgriffen: .dk-kennzahl (Wort, <b> Zahl) und .dk-verteilung.
#                Jede Quellzahl steht in genau einem Element [data-feld="<Pfad>"] mit Wort und Zahl.
#                Wartende: daten.anzahl; daten.aelteste_tage (dessen .dk-kennzahl verlinkt das älteste Ticket „#<nr>“);
#                .dk-verteilung „<n> heute · <n> 1–7 Tage · <n> 8–14 Tage · <n> 15 Tage und älter · Alter unbekannt: <n>“.
#                Wiedervorlagen: daten.faellig, daten.laengste_ueberfaelligkeit_tage, daten.gesamt,
#                daten.parks_nach_quelle.<k> (Herkunft), daten.stichtag, daten.quellen_gelesen, daten.messweg_fehlt und
#                jede weitere heute gezeigte Zahl aus nach_quelle/nach_art als daten.nach_quelle.<k> /
#                daten.nach_art.<k>; bei nach_art steht ein verständliches Wort statt des Kürzels, title enthält <k>.
#   Bestand      Was heute auf den vier Seiten steht, bleibt: auch Alter je Tag („<n> Tage: <m>“, Aufklapper wie bei
#                den Handgriffen), Markensummen („<marke>: <m>“) und „Befunde gesamt: <n> · Sonstige: <m>“.
#   Ausfall      Quelle fehlt/ungültig: „Bestand nicht ermittelt“, nie eine 0.
#   Schmal       Listen ohne Alters- und/oder Nebenspalte: der Text bleibt auch bei 1000 und 400 px die breiteste Zelle.
#   Ortszeit     „Zuletzt geändert“ zeigt die Ortszeit des Rechners, auf dem Glance läuft (Quelle ist UTC mit „Z“).
#   Klartext     klartext: true ohne alterfeld, mit und ohne nebenfeld: bei 600 und 400 px bleibt der Text in der
#                Standardansicht die breiteste Zelle, keine 64-px-Spalte.
#   Leer         Leeres Feld im aufgeklappten Teil der vier Seiten (null, fehlt, '', leere Liste): „Quelle liefert dazu
#                nichts“; ein eigener leer-Text der Seite (stand_notiz) hat Vorrang. Handgriffe-Seiten bleiben wie
#                abgenommen: leer bleibt leer.
#   Rückkehr     Verdeckte Seite mit altem Stand lädt nach der Rückkehr nach, spätestens wenn 30 s ohne Eingabe
#                vergangen sind, ohne auf den nächsten Takt zu warten; auch wenn der Browser dem Suchfeld beim
#                Zurückkehren ein focus-Ereignis vor visibilitychange schickt.
# ===========================================================================
E4_WARTENDE = ('w_kpi-detail', 'w_tab-detail')
E4_WIEDERVORLAGEN = ('wv_kpi-detail', 'wv_tab-detail')
E4_SEITEN = (*E4_WARTENDE, *E4_WIEDERVORLAGEN)
# Stand vor dem Bau E4: Zweig-HEAD beim Schreiben der Tests (E3b war noch nicht auf origin/main gelandet).
VOR_E4 = '4799218b6ca9dc0ebf13f93ecfda5cb197fc6259'
E4_XSS = 'Titel <script>window.__xss = 1</script> & <b>fett</b>'
E4_ART_ZAHLEN = {'review_faellig': 5, 'messweg_fehlt': 61, 'review_fehlt': 13, 'review_unlesbar': 14,
                 'ausloeser_fehlt': 15, 'messweg_unlesbar': 16, 'messweg_ungemessen': 17}


def _e4_wartende():
    """Fünf Tickets, nicht in Alters- oder Nummernfolge; eines ohne Stand-Notiz, eines ohne Alter."""
    roh = [  # nr, titel, frage, stand_notiz, marken, zuletzt_aktiv, alter_tage
        (6101, 'Schlüssel für den Lagerraum', 'Darf der Ersatz bestellt werden?', 'Angebot liegt vor.',
         ['wartet-auf-hans', 'bereich:lager'], '2026-10-12T09:05:00+02:00', 71),
        (6044, 'Neue Pumpe prüfen', 'Welche Bauart soll es sein?', None,
         ['wartet-auf-hans'], '2026-12-03T14:20:00+01:00', 19),
        (6230, E4_XSS, 'Soll das Muster bleiben?', 'Zwei Muster liegen bereit.',
         ['wartet-auf-hans', 'bereich:keller'], '2026-11-09T11:40:00+01:00', 43),
        (6007, 'Antwort zum Zaun', 'Holz oder Draht?', 'Maße sind genommen.',
         ['wartet-auf-hans', 'bereich:lager'], '2026-12-18T16:10:00+01:00', 5),
        (6150, 'Eintrag ohne Zeitstempel', 'Noch gewünscht?', 'Nichts Neues.', ['wartet-auf-hans'], None, None),
    ]
    felder = ('nr', 'titel', 'frage', 'stand_notiz', 'marken', 'zuletzt_aktiv', 'alter_tage')
    # W15 E5 / Auftrag Runde 4 n: neue nullable Pflichtfelder, keine Aenderung der #5201-Testdaten sonst.
    eintraege = [dict(zip(felder, w, strict=True), kurz_text=None, kurz_aktuell=None,
                     url=f'https://github.com/Hans-Henschel/kalter-stern/issues/{w[0]}') for w in roh]
    return {'anzahl': 5, 'aelteste_tage': 71, 'eintraege': eintraege}


def _e4_wiedervorlagen():
    """Fünf fällige Einträge; die Summen-Zahlen sind absichtlich eindeutig, damit sie wiedererkennbar sind."""
    roh = [  # quelle, id, review, datei, zeile, tage_ueber, ausloeser
        ('bauplan', 'PARK-ALPHA', '2026-10-05', 'docs/vorhaben/a.md', 813, 79, 'Messung der Last liegt vor'),
        ('ticket', '#7712', '2026-12-19', 'https://example.test/issues/7712', None, 4, 'Ticket wird wieder angefasst'),
        ('register', 'PARK-gamma', '2026-11-12', 'docs/park/register.md', 814, 41, 'Zweiter Rechner kommt'),
        ('bauplan', 'PARK-beta', '2026-12-01', 'docs/vorhaben/b.md', 815, 22, 'Quelle fehlt: Auslöser'),
        ('register', 'PARK-delta', '2026-12-21', 'docs/park/register.md', 816, 2, 'Code <b>fett</b> & "Zitat"'),
    ]
    felder = ('quelle', 'id', 'review', 'datei', 'zeile', 'tage_ueber', 'ausloeser')
    return {'stichtag': '2026-12-23', 'faellig': 5, 'gesamt': 97, 'laengste_ueberfaelligkeit_tage': 79,
            'nach_quelle': {'bauplan': 2, 'ticket': 1, 'register': 2},
            'parks_nach_quelle': {'bauplan': 31, 'ticket': 33, 'register': 35}, 'quellen_gelesen': 53,
            'nach_art': dict(E4_ART_ZAHLEN), 'messweg_fehlt': 61,
            'eintraege': [dict(zip(felder, w, strict=True)) for w in roh]}


@contextmanager
def _e4_daten(e2):
    """Schreibt beide Quellen in den vorhandenen E2-Glance, wartet je Seite auf den Stand und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in (('wartende', _e4_wartende()), ('wiedervorlagen', _e4_wiedervorlagen())):
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            huelle['daten'].update(daten)
            huelle['erzeugt_um'] = erzeugt
            bestand.ce.schema_pruefen(quelle, huelle['daten'])
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in E4_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E4: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def test_ohne_kurzfeld_kein_datensatz_im_attribut(e2):
    """W15 Runde 5 p: leeres kurzfeld darf nicht den ganzen Datensatz lesen.

    Naechster: test_e4_kein_feld_fehlt_gegenueber_vorher prueft Quellwerte,
    nicht ungewollte JSON-Kopien im data-kurz-Attribut. Echte Glance-Ausgabe,
    kein Vorlagenausdruck als Attrappe; keine Modell- oder Live-Daten-Probe.
    """
    with _e4_daten(e2):
        for slug in E4_SEITEN:
            dom, zeilen = _e4_liste(e2, slug, 5)
            assert not dom.select('[data-kurz]'), f'{slug}: leerer Kurzfeldpfad liest Datensatz'
            assert all(_glatt(z.select_one('summary .dl-kurz')) for z in zeilen.values())
    # Gefuellte Bindung muss erhalten bleiben: Fixture enthaelt aktuelle Kurzsaetze.
    dom = e2.dom('hg_tab-detail')
    # _handgriffe prueft bewusst auch fehlende optionale Kurzfelder (Altbestand).
    erwartet = {i: z['kurz_text'] for i, z in enumerate(e2.zeilen)
                if 'kurz_text' in z and z['kurz_text']}
    assert erwartet, 'Handgriffe-Fixture muss echte Kurzsaetze abdecken'
    ist = {int(z['data-pos']): z['data-kurz'] for z in dom.select('.dl-eintrag[data-kurz]')}
    assert ist == erwartet


def _e4_dom(e2, slug):
    return _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))


def _e4_liste(e2, slug, anzahl):
    dom = _e4_dom(e2, slug)
    if dom.select_one('.detail-liste') is None:
        _markup_fehlt('.detail-liste', slug)
    eintraege = dom.select('.detail-liste > details.dl-eintrag')
    assert len(eintraege) == anzahl == len(dom.select('.dl-eintrag')), f'{slug}: {len(eintraege)} statt {anzahl} Einträge'
    assert not dom.select('.dl-gruppe'), f'{slug}: flache Liste hat Gruppen'
    je_platz = {int(e['data-pos']): e for e in eintraege}
    assert sorted(je_platz) == list(range(anzahl)), f'{slug}: Quellplätze {sorted(je_platz)}'
    return dom, je_platz


def _glatt(node):
    return ' '.join(node.get_text(' ').split())


def _koerper(eintrag):
    """Aufgeklappter Teil: alles außer der summary."""
    kopie = _dom(str(eintrag)).select_one('details')
    kopie.select_one('summary').decompose()
    return kopie


def _alterwort(tage):
    return 'Alter unbekannt' if tage is None else 'heute' if tage == 0 else '1 Tag' if tage == 1 else f'{tage} Tage'


def _ortszeit(iso):
    """Zeitpunkt in der Ortszeit, die auch Glance benutzt: unter Windows die Systemzone (Go liest TZ dort nicht,
    Python schon), sonst TZ bzw. /etc/localtime wie der geerbte Glance-Prozess."""
    utc = bestand.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(bestand.timezone.utc)
    if sys.platform != 'win32':
        return utc.astimezone()
    import ctypes
    from ctypes import wintypes

    class Systemzeit(ctypes.Structure):
        _fields_ = [(n, wintypes.WORD) for n in ('jahr', 'monat', 'wochentag', 'tag', 'stunde', 'minute',
                                                 'sekunde', 'milli')]

    ein = Systemzeit(utc.year, utc.month, 0, utc.day, utc.hour, utc.minute, utc.second, 0)
    aus = Systemzeit()
    assert ctypes.windll.kernel32.SystemTimeToTzSpecificLocalTime(None, ctypes.byref(ein), ctypes.byref(aus))
    return bestand.datetime(aus.jahr, aus.monat, aus.tag, aus.stunde, aus.minute)


def _e4_oeffnen(page, e2, slug, fehler):
    page.on('pageerror', lambda e: fehler.append(str(e)))
    page.goto(f'{e2.url}/{slug}')
    page.wait_for_selector('.dl-bedienung:not([hidden])')


def _auswahl(page, selektor):
    return page.evaluate('s => [...document.querySelectorAll(s + " option")].map(o => [o.value, o.textContent.trim()])',
                         selektor)


def _suche_pruefen(page, faelle, gesamt, wort, slug):
    for suche, soll in faelle:
        page.fill('input[type=search]', suche)
        assert sorted(_sichtbare_eintraege(page)) == soll, f'{slug}: Suche {suche!r}'
        assert page.locator('output.dl-zaehler').inner_text().strip() == f'{len(soll)} von {gesamt} {wort}', (slug, suche)
    page.fill('input[type=search]', '')


def test_wartende_liste_zeigt_alle_tickets_mit_frage(e2):
    """Beispiel 8, Wartende: flache Liste mit allen Tickets, Frage, Stand; Reihenfolge, Suche, Marke.

    Nächster: test_liste_ohne_gruppierfeld_ist_flach (Baustein an einer Probe-Seite);
    nur neu: die Wartenden-Seiten zeigen keine Liste, verlieren Tickets oder Felder, zeigen „Rohtext“ oder ISO-Zeit,
    die Marken-Auswahl fehlt oder hebt Suche/Reihenfolge auf.
    Grenze: Fixture-Daten; Markdown in der Stand-Notiz, Merken über das Neuladen und Aussehen prüft er nicht.
    """
    daten = _e4_wartende()
    zeilen = daten['eintraege']
    with _e4_daten(e2):
        for slug in E4_WARTENDE:
            dom, eintraege = _e4_liste(e2, slug, daten['anzahl'])
            assert [k.get_text(strip=True) for k in dom.select('.dl-spalten > span') if k.get_text(strip=True)] == [
                'Ruht seit', 'Ticket', 'Frage an Dich'], slug
            assert not dom.select('.detail-liste .dl-marke') and 'Rohtext' not in _glatt(dom.select_one('.detail-liste'))
            for i, z in enumerate(zeilen):
                e, fall = eintraege[i], f'{slug}, #{z["nr"]}'
                summary = e.select_one('summary')
                kurz = _glatt(summary)
                assert summary.select_one('.dl-alter').get_text(strip=True) == _alterwort(z['alter_tage']), fall
                assert z['titel'] in kurz and z['frage'] in kurz, f'{fall}: {kurz!r}'
                assert any(f'#{z["nr"]}' in a.get_text() for a in summary.select(f'a[href="{z["url"]}"]')), (
                    f'{fall}: Nummer ist kein Link')
                koerper = _koerper(e)
                text = _glatt(koerper)
                ueber = [h.get_text(strip=True) for h in koerper.select('h3')]
                for titel in ('Frage an Dich', 'Stand laut Ticket', 'Marken', 'Zuletzt geändert'):
                    assert ueber.count(titel) == 1, f'{fall}: Überschrift {titel!r} in {ueber}'
                for wert in (z['frage'], z['stand_notiz'] or 'Keine Stand-Notiz am Ticket.', *z['marken']):
                    assert wert in text, f'{fall}: {wert!r} fehlt aufgeklappt'
                if z['zuletzt_aktiv']:
                    # Nachgezogen (Audit 1024c429018b): Datum in Ortszeit, nicht aus dem Versatz des Quelltexts.
                    jahr, monat, tag = _ortszeit(z['zuletzt_aktiv']).strftime('%Y-%m-%d').split('-')
                    assert z['zuletzt_aktiv'] not in text and re.search(
                        rf'{tag}\.{monat}\.(?:{jahr})?,? \d\d:\d\d', text), f'{fall}: Zeit nicht lesbar: {text!r}'
                assert not re.search(r'\b(None|null|undefined)\b|<nil>', text + kurz), fall
                assert [a['href'] for a in e.select('a.dl-original')] == [z['url']], fall
        fehler = []
        with _browser() as page:
            for slug in E4_WARTENDE:
                _e4_oeffnen(page, e2, slug, fehler)
                optionen = _auswahl(page, 'select.dl-reihenfolge')
                assert [w for w, _ in optionen] == ['alt', 'neu', 'nr'], f'{slug}: {optionen}'
                for (_, name), stamm in zip(optionen, ('ruhend', 'bewegt', 'Nummer'), strict=True):
                    assert stamm in name, f'{slug}: Name {name!r}'
                assert page.input_value('select.dl-reihenfolge') == 'alt'
                assert page.evaluate(JS_PLAETZE) == [0, 2, 1, 3, 4], f'{slug}: am längsten ruhend zuerst'
                for wert, soll in (('neu', [3, 1, 2, 0, 4]), ('nr', [3, 1, 0, 4, 2]), ('alt', [0, 2, 1, 3, 4])):
                    page.select_option('select.dl-reihenfolge', wert)
                    assert page.evaluate(JS_PLAETZE) == soll, f'{slug}: Reihenfolge {wert}'
                _suche_pruefen(page, [('#6044', [1]), ('6230', [2]), ('pumpe', [1]), ('ersatz', [0]),
                                      ('angebot', [0]), ('keller', [2]), ('stand laut', []), ('zuletzt geändert', [])],
                               5, 'Tickets', slug)
                assert page.locator('select.dl-filter[aria-label="Marke"]').count() == 1, f'{slug}: Auswahl „Marke“ fehlt'
                marken = _auswahl(page, 'select.dl-filter')
                assert [w for w, _ in marken] == ['', 'bereich:keller', 'bereich:lager', 'wartet-auf-hans'], marken
                assert marken[0][1] == 'alle Marken' and page.input_value('select.dl-filter') == ''
                page.select_option('select.dl-filter', 'bereich:lager')
                assert _sichtbare_eintraege(page) == [0, 3], f'{slug}: Marke'
                page.select_option('select.dl-reihenfolge', 'nr')
                assert _sichtbare_eintraege(page) == [3, 0], f'{slug}: Marke mit Reihenfolge'
                _suche_pruefen(page, [('zaun', [3]), ('pumpe', [])], 5, 'Tickets', slug)
                assert _sichtbare_eintraege(page) == [3, 0], f'{slug}: Suche gelöscht, Marke bleibt'
                page.select_option('select.dl-filter', '')
                assert _sichtbare_eintraege(page) == [3, 1, 0, 4, 2], f'{slug}: alle Marken'
                assert page.evaluate('() => window.__xss') is None
        assert not fehler, fehler


def test_wiedervorlagen_liste_zeigt_alle_eintraege(e2):
    """Beispiel 8, Wiedervorlagen: flache Liste mit allen fälligen Einträgen; Felder, Reihenfolge, Suche.

    Nächster: test_liste_ohne_gruppierfeld_ist_flach (Baustein an einer Probe-Seite);
    nur neu: die Wiedervorlagen-Seiten zeigen keine Liste, verlieren Einträge oder Felder, zeigen „None“ als Zeile.
    Grenze: Fixture-Daten; Prüfdatum als ISO oder TT.MM.JJJJ; Aussehen prüft er nicht.
    """
    daten = _e4_wiedervorlagen()
    zeilen = daten['eintraege']
    with _e4_daten(e2):
        for slug in E4_WIEDERVORLAGEN:
            dom, eintraege = _e4_liste(e2, slug, daten['faellig'])
            assert [k.get_text(strip=True) for k in dom.select('.dl-spalten > span') if k.get_text(strip=True)] == [
                'Fällig seit', 'Kennung', 'Auslöser'], slug
            for i, z in enumerate(zeilen):
                e, fall = eintraege[i], f'{slug}, {z["id"]}'
                summary = e.select_one('summary')
                kurz = _glatt(summary)
                assert summary.select_one('.dl-alter').get_text(strip=True) == _alterwort(z['tage_ueber']), fall
                assert z['id'] in kurz and z['ausloeser'] in kurz, f'{fall}: {kurz!r}'
                koerper = _koerper(e)
                text = _glatt(koerper)
                ueber = [h.get_text(strip=True) for h in koerper.select('h3')]
                for titel in ('Auslöser', 'Prüfdatum', 'Datei', 'Quelle'):
                    assert ueber.count(titel) == 1, f'{fall}: Überschrift {titel!r} in {ueber}'
                jahr, monat, tag = z['review'].split('-')
                assert z['review'] in text or f'{tag}.{monat}.{jahr}' in text, f'{fall}: Prüfdatum fehlt'
                for wert in (z['ausloeser'], z['datei'], z['quelle']):
                    assert wert in text, f'{fall}: {wert!r} fehlt aufgeklappt'
                if z['zeile'] is not None:
                    assert ueber.count('Zeile') == 1 and str(z['zeile']) in text, f'{fall}: Zeile fehlt'
                assert not re.search(r'\b(None|null|undefined)\b|<nil>', text + kurz), fall
                assert not e.select('a[href=""], a.dl-original'), f'{fall}: Original-Link ohne url'
        fehler = []
        with _browser() as page:
            for slug in E4_WIEDERVORLAGEN:
                _e4_oeffnen(page, e2, slug, fehler)
                optionen = _auswahl(page, 'select.dl-reihenfolge')
                assert [w for w, _ in optionen] == ['alt', 'neu', 'kennung'], f'{slug}: {optionen}'
                for (_, name), stamm in zip(optionen, ('längsten', 'Zuletzt', 'Kennung'), strict=True):
                    assert stamm in name, f'{slug}: Name {name!r}'
                assert page.input_value('select.dl-reihenfolge') == 'alt'
                assert page.evaluate(JS_PLAETZE) == [0, 2, 3, 1, 4], f'{slug}: am längsten fällig zuerst'
                for wert, soll in (('neu', [4, 1, 3, 2, 0]), ('kennung', [1, 0, 3, 4, 2]), ('alt', [0, 2, 3, 1, 4])):
                    page.select_option('select.dl-reihenfolge', wert)
                    assert page.evaluate(JS_PLAETZE) == soll, f'{slug}: Reihenfolge {wert}'
                _suche_pruefen(page, [('park-alpha', [0]), ('zweiter rechner', [2]), ('2026-11-12', [2]),
                                      ('register.md', [2, 4]), ('814', [2]), ('bauplan', [0, 3]),
                                      ('prüfdatum', [])], 5, 'Wiedervorlagen', slug)
        assert not fehler, fehler


def _feld(kopf, pfad, slug):
    treffer = kopf.select(f'[data-feld="{pfad}"]')
    assert len(treffer) == 1, f'{slug}: {len(treffer)} Elemente data-feld="{pfad}" im Kopf'
    return treffer[0]


def _hat_zahl(text, zahl):
    return re.search(rf'(?<![\d.:]){zahl}(?![\d:]|\.\d)', text) is not None


def test_kennzahlkarten_wartende_und_wiedervorlagen(e2):
    """Bauplan W14 E4: Kopfkarten statt „Feld für Feld“; ausgefallene Quelle zeigt nie eine 0.

    Nächster: test_alterauswertung_rechnet_alle_zeilen_echt (Zahlen im alten Körper-Absatz, nur w_kpi/h_kpi);
    nur neu: keine Kopfkarten, falsche oder fehlende Quellzahl, rohe Kürzel wie review_faellig, ältestes Ticket ohne
    Link, bei Ausfall „0“ statt „Bestand nicht ermittelt“.
    Grenze: Fixture-Daten; nach_art nur, soweit die Seite es heute zeigt oder der Kopf es führt; Eindruck prüft Hans.
    """
    w, wv = _e4_wartende(), _e4_wiedervorlagen()
    wv_zahlen = {'daten.faellig': 5, 'daten.laengste_ueberfaelligkeit_tage': 79, 'daten.gesamt': 97,
                 'daten.quellen_gelesen': 53, 'daten.messweg_fehlt': 61,
                 **{f'daten.parks_nach_quelle.{k}': n for k, n in wv['parks_nach_quelle'].items()}}
    with _e4_daten(e2):
        for slug in E4_SEITEN:
            dom = _e4_dom(e2, slug)
            kopf = dom.select_one('.detail-kopf')
            assert kopf.select('.dk-kennzahl > b'), f'{slug}: keine Kopfkarten'
            rumpf = dom.select_one('[id^="p-"]')
            assert not rumpf.select('.facts, .w8-quellzeilen, table'), f'{slug}: noch „Feld für Feld“ im Körper'
            if slug in E4_WARTENDE:
                assert _hat_zahl(_glatt(_feld(kopf, 'daten.anzahl', slug)), 5), slug
                alt = _feld(kopf, 'daten.aelteste_tage', slug)
                assert _hat_zahl(_glatt(alt), 71), slug
                karte = alt if 'dk-kennzahl' in alt.get('class', []) else alt.find_parent(class_='dk-kennzahl')
                assert karte is not None and [a.get_text(strip=True) for a in
                    karte.select(f'a[href="{w["eintraege"][0]["url"]}"]')] == ['#6101'], f'{slug}: ältestes Ticket'
                verteilung = _glatt(kopf.select_one('.dk-verteilung'))
                assert '0 heute · 1 1–7 Tage · 0 8–14 Tage · 3 15 Tage und älter' in verteilung, verteilung
                assert 'Alter unbekannt: 1' in verteilung, verteilung
                continue
            for pfad, zahl in wv_zahlen.items():
                text = _glatt(_feld(kopf, pfad, slug))
                assert _hat_zahl(text, zahl), f'{slug}: {pfad} zeigt {text!r} statt {zahl}'
                assert re.search(r'[A-Za-zÄÖÜäöü]{3}', text), f'{slug}: {pfad} ohne Wort: {text!r}'
            stichtag = _glatt(_feld(kopf, 'daten.stichtag', slug))
            assert '2026-12-23' in stichtag or '23.12.2026' in stichtag, stichtag
            for feld in kopf.select('[data-feld^="daten.nach_art."], [data-feld^="daten.nach_quelle."]'):
                pfad = feld['data-feld']
                schluessel, text = pfad.rsplit('.', 1)[1], _glatt(feld)
                if '.nach_art.' in pfad:
                    assert _hat_zahl(text, wv['nach_art'][schluessel]), f'{slug}: {pfad}: {text!r}'
                    assert schluessel in (feld.get('title') or ''), f'{slug}: {pfad} ohne Original im Tooltip'
                else:
                    assert _hat_zahl(text, wv['nach_quelle'][schluessel]), f'{slug}: {pfad}: {text!r}'
            sichtbar = _glatt(kopf)
            assert not [k for k in E4_ART_ZAHLEN if '_' in k and k in sichtbar], f'{slug}: Kürzel im Kopf'
        for quelle, slugs in (('wartende', E4_WARTENDE), ('wiedervorlagen', E4_WIEDERVORLAGEN)):
            with _quelle_ersetzt(e2, quelle, None):
                for slug in slugs:
                    def ausgefallen(slug=slug):
                        dom = _e4_dom(e2, slug)
                        kopf = dom.select_one('.detail-kopf')
                        return dom if kopf is not None and not kopf.get('data-erzeugt') else None
                    dom = bestand.warte_auf(ausgefallen, f'{slug}: Ausfall nicht übernommen')
                    kopf = dom.select_one('.detail-kopf')
                    assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: {_glatt(kopf)[-200:]!r}'
                    assert 'Bestand nicht ermittelt' in _glatt(dom.select_one('[id^="p-"]')), slug
                    assert not [b for b in kopf.select('.dk-kennzahl b') if b.get_text(strip=True).startswith('0')], slug
                    assert not re.search(r'\b0 von 0\b', _glatt(dom)), slug


def _e4_sichtbar(html):
    """Text und Links einer Detailseite ohne Menü, Bedienung und Uhrzeit-Zeile (auch Zugeklapptes zählt)."""
    dom = _dom(html)
    for weg in dom.select('details.alle-seiten, nav.dk-nachbarn, .dl-bedienung, .dk-stand, .kopfstand, script, style'):
        weg.decompose()
    return _glatt(dom), {a['href'] for a in dom.select('a[href]')}


def _e4_werte():
    """Je Seitenpaar: (Feld, Wert) aus seiner Fixture-Quelle (Zahlen der anderen Quelle träfen nur zufällig)."""
    w, wv = _e4_wartende(), _e4_wiedervorlagen()
    wartende = [('anzahl', w['anzahl']), ('aelteste_tage', w['aelteste_tage'])]
    for z in w['eintraege']:
        wartende += [(k, v) for k, v in z.items() if k != 'marken' and v is not None]
        wartende += [('marken', m) for m in z['marken']]
    werte = [(k, wv[k]) for k in ('stichtag', 'faellig', 'gesamt', 'laengste_ueberfaelligkeit_tage',
                                  'quellen_gelesen', 'messweg_fehlt')]
    for gruppe in ('nach_quelle', 'parks_nach_quelle', 'nach_art'):
        werte += [(f'{gruppe}.{k}', v) for k, v in wv[gruppe].items()]
    for z in wv['eintraege']:
        werte += [(k, v) for k, v in z.items() if v is not None]
    return {**dict.fromkeys(E4_WARTENDE, wartende), **dict.fromkeys(E4_WIEDERVORLAGEN, werte)}


def _e4_steht(wert, text, links):
    if isinstance(wert, int):
        return _hat_zahl(text, wert)
    zeit = re.fullmatch(r'(\d{4})-(\d\d)-(\d\d)(T.*)?', wert)
    if zeit:  # ISO oder lesbar
        jahr, monat, tag = zeit.group(1, 2, 3)
        return wert in text or re.search(rf'{tag}\.{monat}\.({jahr}|,? \d\d:\d\d)', text) is not None
    return wert in text or wert in links


# Heute errechnete Angaben, die als „<Name>: <Zahl>“ auf den Seiten stehen (Alter je Tag, Markensummen, Befunde).
E4_ABGELEITET = (r'\b\d+ Tage: \d+', r'Alter unbekannt: \d+', r'(?:wartet-auf-hans|bereich:\w+): \d+',
                 r'Befunde gesamt: \d+', r'Sonstige: \d+')


def test_e4_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """Bauplan W14 E4: jeder heute auf den vier Seiten gezeigte Wert steht nach dem Umbau noch da.

    Absicherung: darf grün sein. Nächster: test_handgriffe_seiten_bleiben_nach_umbau_gleich (andere Seiten);
    nur neu: eine der vier Seiten verliert beim Umbau einen Wert, Link, eine Summe oder die Altersverteilung.
    Vorher = Commit VOR_E4 auf denselben Daten. Grenze: Fixture-Daten; ob der Wert beim richtigen Wort steht, prüfen
    die Tests 1 bis 3; kleine Zahlen können zufällig anderswo stehen.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E4}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    werte, gefunden, fehlt = _e4_werte(), {}, []
    with _e4_daten(e2) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E4_SEITEN:
            vorher, links = _e4_sichtbar(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt),
                                                           f'{slug}: Vorher-Stand zeigt die Daten nicht'))
            nachher, neue_links = _e4_sichtbar(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            gezeigt = [(f, v) for f, v in werte[slug] if _e4_steht(v, vorher, links)]
            gefunden[slug] = len(gezeigt)
            fehlt += [f'{slug}: {f} = {v!r}' for f, v in gezeigt if not _e4_steht(v, nachher, neue_links)]
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links)
                      if h.startswith('http')]
            for muster in E4_ABGELEITET:
                fehlt += [f'{slug}: „{s}“' for s in sorted(set(re.findall(muster, vorher)))
                          if not re.search(re.escape(s) + r'(?!\d)', nachher)]
    assert all(n >= 8 for n in gefunden.values()), f'Testaufbau: Vorher-Stand fast leer {gefunden}'
    assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'


def test_schmale_liste_ohne_alter_oder_nebenspalte_bleibt_lesbar(probe):
    """E4 Punkt (a), Fund cr-379cb99e5d3f-1259682-1: ohne Alters- oder Nebenspalte bleibt der Text breit.

    Nächster: test_schmal_alle_nach_alter_lesbar (Handgriffe mit beiden Spalten) und
    test_alle_eintraege_ohne_alterfeld_bleibt_lesbar (1600 px);
    nur neu: die Regeln .dl-ohne-* gewinnen gegen die schmalen Breiten, der Text steht in einem 80-px-Streifen.
    Grenze: 1000 und 400 px, Edge; Text mindestens 40 % der Zeile und breiteste Zelle; Lesbarkeit prüft nur Hans.
    """
    seiten = ((E3B_FLACH, 'ohne beide, flach'), (E3B_GRUPPIERT, 'ohne beide'), (E3B_TEXT, 'ohne Nebenspalte'),
              (E3B_OHNE_ALTER, 'ohne Altersspalte'))
    schlecht, fehler = [], []
    for breite in (1000, 400):
        with _browser(viewport={'width': breite, 'height': 900}) as page:
            for slug, art in seiten:
                _probe_laden(page, probe, slug, fehler)
                klassen = page.locator('.detail-liste').get_attribute('class')
                assert ('dl-ohne-alter' in klassen) == (slug != E3B_TEXT), (slug, klassen)
                assert ('dl-ohne-neben' in klassen) == (slug != E3B_OHNE_ALTER), (slug, klassen)
                ansichten = ('ticket',) if slug == E3B_FLACH else ('ticket', 'alter')
                for ansicht in ansichten:
                    if ansicht == 'alter':
                        page.click('button.dl-ansicht[data-ansicht="alter"]')
                    mass = page.evaluate(f"""() => {{
                        const w = e => e.getBoundingClientRect().width;
                        const zeilen = [...document.querySelectorAll('{EINTRAG}')].map(e => {{
                            const s = e.querySelector('summary'), k = s.querySelector('.dl-kurz');
                            const rest = [...s.children].filter(c => c !== k && c.getClientRects().length > 0);
                            return [w(k), Math.max(0, ...rest.map(w)), w(s)]; }});
                        return {{zeilen, ueber: document.documentElement.scrollWidth
                                - document.documentElement.clientWidth}}; }}""")
                    assert mass['zeilen'], f'{slug}: Testaufbau, keine Einträge'
                    for kurz, andere, zeile in mass['zeilen']:
                        if kurz < 0.4 * zeile or kurz < andere:
                            schlecht.append(f'{breite} px, {art}, Ansicht {ansicht}: Text {kurz:.0f} px, '
                                            f'breiteste andere Zelle {andere:.0f}, Zeile {zeile:.0f}')
                            break
                    if mass['ueber'] > 0:
                        schlecht.append(f'{breite} px, {art}, Ansicht {ansicht}: Überlauf {mass["ueber"]} px')
    assert not fehler, fehler
    assert not schlecht, schlecht


def test_rueckkehr_mit_fokus_im_suchfeld_laedt_nach(e2):
    """E4 Punkt (b), Fund cr-379cb99e5d3f-1259682-2: Rückkehr mit Cursor in der Suche zeigt nicht 5 min alten Stand.

    Nächster: test_verdeckte_seite_laedt_beim_zurueckkehren_nach (Rückkehr ohne junge Eingabe);
    nur neu: (i) ein focus-Ereignis beim Zurückkehren vor visibilitychange zählt als Eingabe und sperrt das Nachladen;
    (ii) eine Eingabe kurz vor dem Verdecken sperrt das Nachladen, und erst der nächste Takt versucht es wieder.
    Grenze: verdeckter Tab und Ereignisfolge nachgestellt, Test-Uhr; in Edge 2026-12-23 gemessen (headless, Tabwechsel)
    kam visibilitychange vor focus, Fall (i) deckt die andere Folge; 3 s Warten auf „geladen“ ist Obergrenze.
    """
    suchfeld = "document.querySelector('input[type=search]')"
    offen = []
    for fall in ('focus vor visibilitychange', 'Eingabe vor Verdecken, Rückkehr 15 s danach',
                 'Eingabe vor Verdecken, Rückkehr 45 s danach'):
        with _browser() as page:
            page.clock.install()
            page.add_init_script(JS_VERDECKBAR)
            page.add_init_script(JS_LADEZEIT)
            page.add_init_script(f'({JS_TAKT_MERKEN})()')
            _liste_laden(page, e2)
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            if fall.startswith('focus'):
                page.fill('input[type=search]', 'füll')
                page.focus('input[type=search]')
                page.clock.run_for(60_000)
                page.evaluate('() => { window.__vor_neuladen = true; window.__verdecken(true); }')
                page.clock.fast_forward(2 * NEULADEN_MS - 55_000)  # nächster Takt erst in fast 5 Minuten
                page.evaluate(f"() => {{ {suchfeld}.dispatchEvent(new FocusEvent('focus'));"
                              ' window.__verdecken(false); }')
            else:
                _bis_vor_takt(page, 1, 5_000)
                page.focus('input[type=search]')
                page.keyboard.type('füll')
                assert page.input_value('input[type=search]') == 'füll', 'Testaufbau: Eingabe fehlt'
                page.evaluate('() => { window.__vor_neuladen = true; window.__verdecken(true); }')
                page.clock.run_for(15_000 if '15 s' in fall else 45_000)  # der Takt fällt ins Verdeckte
                assert page.evaluate('() => window.__vor_neuladen') is True, 'Testaufbau: verdeckt neu geladen'
                page.evaluate('() => window.__verdecken(false)')
            if not _neu_geladen(page, 1000):
                page.clock.run_for(31_000)  # spätestens nach 30 s ohne Eingabe; der nächste Takt liegt weit dahinter
            if not _neu_geladen(page, 3000):
                offen.append(fall)
                continue
            page.wait_for_selector('.dl-bedienung:not([hidden])')
            assert page.input_value('input[type=search]') == 'füll', f'{fall}: Suche weg'
    assert not offen, f'nach der Rückkehr kein Nachladen ohne den nächsten Takt: {offen}'


def test_marken_auswahl_uebersteht_neuladen(e2):
    """E4: die Auswahl „Marke“ übersteht das automatische Neuladen und hält es nur 30 s auf.

    Nächster: test_neuladen_behaelt_ansicht_und_suche und test_neuladen_haelt_nur_bei_junger_eingabe_an (Suche,
    Reihenfolge, Ansicht; keine Marke);
    nur neu: nach dem Neuladen steht „alle Marken“; eine verschwundene Marke versteckt alle Einträge; der Fokus in der
    Marken-Auswahl hält das Neuladen nicht oder für immer auf.
    Grenze: Test-Uhr, w_tab-detail; Eingabe 20 s (hält) und 40 s (lädt) vor dem Takt; 2 s Warten auf „nichts geschieht“.
    """
    filterfeld = 'select.dl-filter'

    def stehen_wieder(page, marke, sichtbar):
        page.wait_for_selector('.dl-bedienung:not([hidden])')
        assert page.input_value(filterfeld) == marke, f'Marke nach dem Neuladen: {page.input_value(filterfeld)!r}'
        assert page.input_value('input[type=search]') == 'zaun', 'Suche nach dem Neuladen weg'
        assert _sichtbare_eintraege(page) == sichtbar
        assert page.locator('output.dl-zaehler').inner_text().strip() == f'{len(sichtbar)} von 5 Tickets'

    def neu_laden(page):
        page.evaluate('() => { window.__vor_neuladen = true; document.activeElement.blur(); }')
        page.clock.fast_forward(NEULADEN_MS + 5000)
        assert _neu_geladen(page, 5000), 'Testaufbau: Seite lud nicht neu'

    with _e4_daten(e2), _browser() as page:
        _e4_liste(e2, 'w_tab-detail', 5)  # fehlt die Liste: sofort rot, kein Warten im Browser
        page.clock.install()
        page.add_init_script(f'({JS_TAKT_MERKEN})()')
        fehler = []
        _e4_oeffnen(page, e2, 'w_tab-detail', fehler)
        assert page.locator(filterfeld).count() == 1, 'Auswahl „Marke“ fehlt'
        # Fokus allein, ohne Wertänderung: 20 s alt hält, 40 s alt nicht mehr.
        page.evaluate('() => { window.__vor_neuladen = true; }')
        _bis_vor_takt(page, 1, 20_000)
        page.focus(filterfeld)
        page.clock.run_for(21_000)
        assert not _neu_geladen(page, 2000), 'neu geladen, obwohl der Fokus in der Marken-Auswahl nur 20 s alt war'
        _bis_vor_takt(page, 2, 40_000)
        page.focus('input[type=search]')
        page.focus(filterfeld)
        page.clock.run_for(40_500)
        assert _neu_geladen(page, 3000), 'Fokus ohne Eingabe seit 40 s hält das Neuladen weiter an'
        page.wait_for_selector('.dl-bedienung:not([hidden])')

        page.select_option(filterfeld, 'bereich:lager')
        page.fill('input[type=search]', 'zaun')
        assert _sichtbare_eintraege(page) == [3], 'Testaufbau: Marke und Suche'
        neu_laden(page)
        stehen_wieder(page, 'bereich:lager', [3])
        page.fill('input[type=search]', '')
        assert _sichtbare_eintraege(page) == [0, 3], 'Marke wirkt nach dem Neuladen nicht'
        page.fill('input[type=search]', 'zaun')

        # Neuer Datenstand ohne die gemerkte Marke.
        pfad = e2.ziel / 'assets/daten/wartende.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        for z in huelle['daten']['eintraege']:
            z['marken'] = [m for m in z['marken'] if m != 'bereich:lager']
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        bestand.warte_auf(_mit_stand(e2.url, 'w_tab-detail', huelle['erzeugt_um']), 'E4: Stand ohne Marke fehlt')
        neu_laden(page)
        stehen_wieder(page, '', [3])
        assert 'bereich:lager' not in [w for w, _ in _auswahl(page, filterfeld)]
        page.fill('input[type=search]', '')
        assert sorted(_sichtbare_eintraege(page)) == list(range(5)), 'Einträge bleiben versteckt'
        assert not fehler, fehler


def test_zuletzt_geaendert_steht_in_ortszeit(e2):
    """Audit 1024c429018b (cr-1024c429018b-88dc61b-1): „Zuletzt geändert“ zeigt Ortszeit, nicht UTC.

    Nächster: test_wartende_liste_zeigt_alle_tickets_mit_frage (nur Datum und irgendeine Uhrzeit);
    nur neu: der UTC-Wert der Quelle („…Z“) steht unverändert da: eine bzw. zwei Stunden und am Tageswechsel das
    Datum falsch. Grenze: Soll aus der Ortszeit des Rechners; steht er in UTC, unterscheidet der Test nichts. Die festen
    Werte gelten nur bei deutscher Zonenregel, sonst meldet er eine Warnung statt sie still auszulassen.
    """
    proben = (('2026-12-22T23:30:00Z', '23.12.2026 00:30'), ('2026-07-01T22:30:00Z', '02.07.2026 00:30'))
    soll = [_ortszeit(iso).strftime('%d.%m.%Y %H:%M') for iso, _ in proben]
    if soll != [fest for _, fest in proben]:
        offsets = [_ortszeit(iso).strftime('%H:%M') for iso, _ in proben]
        warnings.warn(f'Rechner nicht in deutscher Ortszeit ({offsets}): feste Werte nicht geprüft', stacklevel=1)
    falsch = []
    with _e4_daten(e2):
        pfad = e2.ziel / 'assets/daten/wartende.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        for z, (iso, _) in zip(huelle['daten']['eintraege'], proben, strict=False):
            z['zuletzt_aktiv'] = iso
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        for slug in E4_WARTENDE:
            bestand.warte_auf(_mit_stand(e2.url, slug, huelle['erzeugt_um']), f'E4: {slug} ohne die Zeit-Proben')
            _, eintraege = _e4_liste(e2, slug, 5)
            for i, erwartet in enumerate(soll):
                text = _glatt(_koerper(eintraege[i]))
                if erwartet not in text:
                    da = re.findall(r'\d\d\.\d\d\.\d{4} \d\d:\d\d', text)
                    falsch.append(f'{slug}: {proben[i][0]} steht als {da}, soll {erwartet}')
    assert not falsch, falsch


def test_schmale_klartext_liste_ohne_alter_bleibt_lesbar(probe):
    """Audit 1024c429018b (gc-r0-s1-v0-1): klartext ohne Altersspalte quetscht den Text nicht in 64 px.

    Nächster: test_schmale_liste_ohne_alter_oder_nebenspalte_bleibt_lesbar (ohne klartext);
    nur neu: die 600-px-Regel von .dl-klartext überstimmt die von .dl-ohne-alter.
    Grenze: flache Liste, Standardansicht, 600 und 400 px, Edge.
    """
    schlecht, fehler = [], []
    for breite in (600, 400):
        with _browser(viewport={'width': breite, 'height': 900}) as page:
            for slug, art in ((E4_KLAR_NEBEN, 'mit Nebenspalte'), (E4_KLAR_OHNE, 'ohne Nebenspalte')):
                _probe_laden(page, probe, slug, fehler)
                klassen = page.locator('.detail-liste').get_attribute('class')
                assert 'dl-klartext' in klassen and 'dl-ohne-alter' in klassen, (slug, klassen)
                assert ('dl-ohne-neben' in klassen) == (slug == E4_KLAR_OHNE), (slug, klassen)
                mass = page.evaluate(f"""() => [...document.querySelectorAll('{EINTRAG}')].map(e => {{
                    const w = x => x.getBoundingClientRect().width;
                    const s = e.querySelector('summary'), k = s.querySelector('.dl-kurz');
                    const rest = [...s.children].filter(c => c !== k && c.getClientRects().length > 0);
                    return [w(k), Math.max(0, ...rest.map(w)), w(s)]; }})""")
                assert mass, f'{slug}: Testaufbau, keine Einträge'
                kurz, andere, zeile = min(mass)
                if kurz < 0.4 * zeile or any(k < a for k, a, _ in mass):
                    schlecht.append(f'{breite} px, {art}: Text {kurz:.0f} px, andere Zelle {andere:.0f}, Zeile {zeile:.0f}')
    assert not fehler, fehler
    assert not schlecht, schlecht


E4_LEER = 'Quelle liefert dazu nichts'


def _e4_abschnitt(eintrag, titel):
    """Text direkt unter der Überschrift im aufgeklappten Teil."""
    ueber = [h for h in _koerper(eintrag).select('h3') if h.get_text(strip=True) == titel]
    assert len(ueber) == 1, f'Überschrift {titel!r}: {len(ueber)}'
    return _glatt(ueber[0].find_next_sibling('p'))


def test_leeres_feld_nennt_die_luecke(e2):
    """Code-Review cr-2fb4ec16057a-1ca29ae-3: ein leeres Feld steht nicht als Überschrift ohne alles da.

    Nächster: test_wiedervorlagen_liste_zeigt_alle_eintraege (nur: kein „None“);
    nur neu: zeile null, frage leer, marken leere Liste, Zeit null bleiben ohne Hinweis, oder der Hinweis verdrängt
    den eigenen leer-Text der Stand-Notiz. Handgriffe: die abgenommene Seite bleibt (leer bleibt leer).
    Grenze: Fixture-Daten; je Feldart ein Fall.
    """
    falsch = []
    with _e4_daten(e2):
        pfad = e2.ziel / 'assets/daten/wartende.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        zeilen = huelle['daten']['eintraege']
        zeilen[1]['frage'] = ''  # stand_notiz ist dort schon null
        zeilen[2]['marken'] = []
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        faelle = {E4_WARTENDE: [(1, 'Frage an Dich', E4_LEER), (1, 'Stand laut Ticket', 'Keine Stand-Notiz am Ticket.'),
                                (2, 'Marken', E4_LEER), (4, 'Zuletzt geändert', E4_LEER)],
                  E4_WIEDERVORLAGEN: [(1, 'Zeile', E4_LEER)]}
        for slugs, soll in faelle.items():
            for slug in slugs:
                if slugs == E4_WARTENDE:
                    bestand.warte_auf(_mit_stand(e2.url, slug, huelle['erzeugt_um']), f'E4: {slug} ohne Leer-Proben')
                _, eintraege = _e4_liste(e2, slug, 5)
                for i, titel, erwartet in soll:
                    ist = _e4_abschnitt(eintraege[i], titel)
                    if ist != erwartet:
                        falsch.append(f'{slug}, Eintrag {i}, {titel}: {ist!r} statt {erwartet!r}')
    with _halte_umgestellt(e2, [_zeile(0, 9801, 3, 'Ohne Vorgeschichte') | {'befehl': '', 'warum_nur_hans': ''}]):
        for slug in E2_SEITEN:
            dom = _dom(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            felder = [dom.select_one(f'.dl-eintrag .{k}').get_text(strip=True) for k in ('dl-grund', 'dl-befehl')]
            if felder != ['', '']:
                falsch.append(f'{slug}: Handgriff-Felder {felder} statt leer')
    assert not falsch, falsch


def test_messskript_versteht_e4_ohne_ausgabepfad(tmp_path, monkeypatch, capsys):
    """Code-Review cr-2fb4ec16057a-1ca29ae-2: nur „--e4“ misst die E4-Reihe und ist kein Ausgabepfad.

    Nächster: test_messung_ohne_ausgabe_ueberschreibt_keine_ergaenzte_datei (ohne --e4);
    nur neu: E3 statt E4 gemessen, Bericht in eine Datei namens „--e4“.
    Grenze: Messfunktionen ersetzt, Wegwerf-Repo in tmp (auch Arbeitsordner).
    """
    monkeypatch.chdir(tmp_path)  # ein Pfad „--e4“ landete sonst im echten Arbeitsordner
    modul, lauf, repo = _messskript(tmp_path, monkeypatch, '--e4')
    live = tmp_path / 'lokal/ks-bau/cockpit/assets/daten'
    for quelle in ('wartende', 'wiedervorlagen'):
        (live / f'{quelle}.json').write_text('{"daten": {"eintraege": []}}', encoding='utf-8')
    gemessen = set()

    def e4_schreiben(roh, n, pfad):
        lauf['stand'], lauf['menge'] = str(n or 'live'), (n or 50, 0)
        return lauf['menge']

    echt = modul.messen

    def messen(pw, port, slug):
        gemessen.add(slug)
        return echt(pw, port, slug)

    monkeypatch.setattr(modul, 'e4_daten_schreiben', e4_schreiben)
    monkeypatch.setattr(modul, 'messen', messen)
    code = modul.main()
    assert not list(tmp_path.rglob('--e4')), 'Bericht in eine Datei namens „--e4“ geschrieben'
    assert gemessen == set(E4_SEITEN), f'nicht die E4-Reihe gemessen: {sorted(gemessen)}'
    berichte = list((repo / 'docs/belege/cockpit_w14').glob('*.md'))
    assert code == 0 and len(berichte) == 1, (code, berichte)
    assert berichte[0].read_text(encoding='utf-8').startswith('# Messung E4'), berichte[0].name
    capsys.readouterr()


# ===========================================================================
# W14 E5: Protokolle und Halte-Tafel (Test und Bauer halten sich daran)
#   Seiten       hp_kpi-detail, hz_prot-detail (dieselbe Liste und dieselben Kopfkarten), ht_tafel-detail.
#                Nur die Detailseiten; Startseiten-Kacheln und die Optionen der Wartenden-Seiten bleiben unverändert.
#   Heute auf ht_tafel-detail (Quelle: nur halte.json; keine Stellungen): Detail-Kopf, dann zwei Aufzählungen
#                „offene Tickets und Zustand unbekannt“ (ticket_offen nicht false) und „geschlossene Tickets“; je
#                Aufzählung erst daten.handgriffe, dann daten.protokolle in Quellreihenfolge (ungekürzt; die 292 sind
#                247 Protokolle + 45 Handgriffe). Je Punkt: Link „#<nr> · Original“, text (Handgriff) bzw.
#                frage · wahl (Protokoll), „Zustand unbekannt“, Abhak-Befehl mit --zeile (Kommentar-Nummer aus url) und
#                --wortlaut "…" samt „(nur Befehlstext, ID und Wortlaut am Original prüfen)“.
#   Liste hp/hz  Baustein detail-liste (liste: true): reihe daten.protokolle, gruppen daten.gruppen.protokolle
#                (je Ticket, Titel oder „Titel nicht abrufbar“, data-anzahl), button.dl-ansicht ticket|alter wie bei den
#                Handgriffen („Nach Ticket“, „Alle nach Alter“). Spaltenköpfe „Alter“, „Frage“, „Gewählt“.
#   Eintrag      details.dl-eintrag[data-nr][data-pos=Platz in daten.protokolle]; summary: .dl-alter (Worte wie E4),
#                .dl-ticket „#<nr>“, .dl-kurz, .dl-marke (wie Handgriffe: „Rohtext“ / „Kurzfassung veraltet“ / keine),
#                .dl-warum (wahl), .dl-halt (Text = genau das Halt-Wort, title enthält „Original: <halt>“),
#                .dl-stellung (Text = genau das Stellungs-Wort, title enthält „Original: <stellung>“).
#                Aufgeklappt Überschriften (h3) „Frage, bei der das Set angehalten hat“ (frage im Wortlaut, .dl-roh),
#                „Gewählt (vorläufig)“, „So holst Du es zurück“, „Halt und Stellung“ (Halt-Wort und Stellungs-Wort; der
#                Erklärsatz aus HALT_KURZ nur im title, er enthält Kürzel); Fuß: „#<nr>“, Titel, „Ticket offen“ /
#                „Ticket geschlossen“ / „Zustand unbekannt“; a.dl-original (url). Alter, Titel, Zustand wie Handgriffe.
#                Der Ticket-Link von heute (hz_prot: „#<nr>“ auf …/issues/<nr> ohne Kommentar-Anker) bleibt im Eintrag.
#   Leer         frage, wahl, rueckholweg leer: „Quelle liefert dazu nichts“, nie None/null.
#   Wörter       Halt: cockpit_quellen.HALT_KURZ (wie die Startseite), Stellung: aus → „vom Set“, semi → „vorläufig vom
#                Set“, sonst der Rohwert. Keine zweite Liste in Vorlage oder cockpit.js. Heute tragen nur die fünf
#                Zeilen in daten.sicht.protokolle.kurz die Wörter; kleinste Lösung: halte_auswahl hängt halt_wort,
#                halt_tipp, stellung_wort an jede Zeile von daten.protokolle (Schema mitziehen, Felder dürfen fehlen).
#   Reihenfolge  select.dl-reihenfolge alt (Vorgabe) | neu | nr, Wirkung wie bei den Handgriffen (Gruppen und Einträge,
#                unbekanntes Alter hinten, nr aufsteigend).
#   Suche        frage, wahl, rueckholweg, kurz_text, Ticket-Nummer („5002“, „#5002“), Ticket-Titel, Halt-Kürzel,
#                Halt-Wort. Nie feste Beschriftungen.
#   Auswahlen    Allgemeine Options-Form: auswahlen: [{id, wort, alle, feld, ...}] →
#                select.dl-filter[data-auswahl="<id>"][aria-label="<wort>"], value '' = alle; mehrere wirken zusammen
#                (UND) mit Suche und Reihenfolge, der Zähler zählt das Sichtbare, das automatische Neuladen merkt jede.
#                Das bisherige filterfeld der Wartenden (select.dl-filter ohne data-auswahl) bleibt, wie es ist.
#                id „halt“ (Wort „Halt“): jeder vorkommende Halt einmal, value = Kürzel, Text = Halt-Wort.
#                id „ticket“ (Wort „Ticket“): '' alle, offen (ticket_offen true), zu (false), unbekannt (null);
#                die Texte nennen „alle“, „offen“, „geschlossen“, „unbekannt“.
#   Kopfkarten   hp/hz, in .detail-kopf: je Zahl ein Element [data-feld] mit Wort und Zahl: daten.protokolle.#
#                („Offene Protokolle“), daten.offen_tickets.protokolle, daten.geschlossen_tickets.protokolle,
#                daten.sicht.protokolle.unbekannt, daten.offen_gesamt, daten.handgriffe.#, aelteste_tage (in einer
#                .dk-kennzahl mit a[href=url der ältesten Zeile] „#<nr>“). .dk-verteilung: je Halt ein Element
#                [data-halt="<kürzel>"] mit Halt-Wort, Zahl, title „Original: <kürzel>“ und Balken .dk-balken; die Zahlen
#                summieren sich auf die Quelle (auch geschlossene und unbekannte Tickets). Alter je Tag bleibt wie
#                heute: „<n> Tage: <m>“, „Alter unbekannt: <m>“ (Aufklapper wie bei den Handgriffen).
#   ht_tafel     Panel #p-ht_tafel bleibt Quelle halte (data-quelle, data-erzeugt, warn_ab_s 900). Über der Liste je
#                Schalter ein Element [data-schalter="<schluessel>"] in Quellreihenfolge mit bezeichnung (title
#                „Original: <schluessel>“), Stellung (an|semi|aus) und Herkunft aus tafel.json; .ks-feste „fest an, kein
#                Schalter“ samt daten.fest_an wie auf der Startseite. Eine Quelle je Widget reicht nicht; kleinste Lösung
#                ohne Sammler: derselbe lesende GET-Subrequest wie auf der Startseite, umgekehrt (url halte.json,
#                subrequests tafel → tafel.json). tafel.json fehlt/ungültig: kein [data-schalter], „Bestand nicht
#                ermittelt“; die Liste bleibt.
#   ht Liste     flach, eine Liste über daten.handgriffe, dann daten.protokolle (data-pos = Platz in dieser Folge);
#                Suche (wie oben, bei Handgriffen text), Reihenfolge alt | neu | nr, Auswahl „ticket“ wie oben. summary
#                .dl-alter, .dl-ticket, .dl-kurz (text bzw. frage oder Kurzfassung), Protokolle .dl-halt. Aufgeklappt
#                .dl-roh (text bzw. frage), Protokolle wahl; der Abhak-Befehl wie heute als <code> (einziges <code> im Eintrag) samt Hinweissatz; Fuß
#                wie oben. Der listen_hinweis nennt „offene Tickets und Zustand unbekannt“ und „geschlossene Tickets“.
#   Ausfall      halte fehlt/ungültig: „Bestand nicht ermittelt“ in Kopf und Panel, nie eine 0, keine Halt-Balken.
#   Stand Tafel  Über den Schaltern ein Element [data-quelle="tafel"][data-erzeugt=erzeugt_um aus tafel.json]
#                [data-warn-ab-s="180"] mit .ds darin samt .ks-alter; leeres erzeugt_um gilt als Ausfall der Tafel.
#   Ordnung      Halt-Balken nach Anzahl absteigend, Gleichstand nach Halt-Wort; Gruppenkopf „1 Protokoll“ /
#                „<n> Protokolle“ (Spaltenkopf bleibt „Frage“); im Fuß „#<nr>“ genau einmal, als Ticket-Link.
#   Leerwert     Dynamische Auswahl: Feld leer, null oder fehlend ergibt keine Option (nur „alle“ hat value '').
#   Rohzeilen    Der Sammler verändert übergebene Rohzeilen nicht (Wächter: test_T_LB_01, test_cockpit_bereich1.py).
#   Kopf-Ausfall daten.ticketzustand_fehler nicht leer: auf allen drei Seiten steht in der Kopfkarte der Protokolle
#                statt beider Zahlen „Ticket-Zustand nicht lesbar: <Grund>“ (Grund escaped), keine Zahl für offen
#                oder geschlossen; Gesamtzahl und alle Zeilen bleiben. Ohne Fehler wie bisher.
# ===========================================================================
E5_PROTOKOLLE = ('hp_kpi-detail', 'hz_prot-detail')
E5_TAFEL = 'ht_tafel-detail'
E5_SEITEN = (*E5_PROTOKOLLE, E5_TAFEL)
# Stand vor dem Bau E5: Zweig-HEAD beim Schreiben der Tests.
VOR_E5 = 'de7edb09146b427ad7b07d869d4f6938b6af2b45'
E5_XSS = 'Darf <script>window.__xss = 5</script> & <b>fett</b> bleiben?'
E5_HALTE = ('h4', 'h5', 'h7', 'start', 'beispiele', 'abschluss', 'sonstig')
E5_STELLUNGSWORT = {'aus': 'vom Set', 'semi': 'vorläufig vom Set'}
E5_ZU, E5_UNBEKANNT = {5003, 5010, 5011, 5012}, {5004, 5013}


def _e5_url(nr, i):
    return f'https://github.com/Hans-Henschel/kalter-stern/issues/{nr}#issuecomment-{40000 + i}'


def _e5_zustand(nr):
    return False if nr in E5_ZU else None if nr in E5_UNBEKANNT else True


def _e5_protokolle():
    """247 Protokolle an 39 Tickets (Bauplan Beispiel 9); Sonderfälle vorn, Zeile 1 ist allein die älteste."""
    sonder = [  # nr, halt, stellung, alter
        (5001, 'h4', 'aus', 12), (5002, 'h5', 'semi', 44), (5003, 'h7', 'an', 3), (5004, 'start', 'aus', 8),
        (5001, 'beispiele', 'aus', 12), (5005, 'abschluss', 'an', 0), (5001, 'sonstig', 'semi', 1)]
    sonder += [(5010 + i % 34, ('h4', 'h5', 'h7', 'h4')[i % 4], ('aus', 'aus', 'semi', 'an')[i % 5 % 4],
                None if i == 17 else (i * 7) % 31) for i in range(len(sonder), 247)]
    zeilen = []
    for i, (nr, halt, stellung, alter) in enumerate(sonder):
        zeilen.append({'nr': nr, 'halt': halt, 'stellung': stellung, 'alter_tage': alter,
            'frage': f'Soll Punkt ({i}) so bleiben?', 'wahl': f'Weiter wie geplant, Weg [{i}]',
            'rueckholweg': f'Die Zeile {{{i}}} wieder öffnen', 'url': _e5_url(nr, i),
            'ticket_offen': _e5_zustand(nr), 'ticket_titel': None if nr == 5002 else f'Thema {nr}',
            'kurz_text': None, 'kurz_aktuell': None})
    zeilen[0].update(kurz_text='Kurzform zum Lagerplan', kurz_aktuell=True)
    zeilen[4].update(kurz_text='Alte Kurzform', kurz_aktuell=False)
    zeilen[5]['frage'] = E5_XSS
    zeilen[6].update(wahl='', rueckholweg='')
    assert len(zeilen) == 247 and len({z['nr'] for z in zeilen}) == 39
    return zeilen


def _e5_handgriffe():
    zeilen = []
    for i, (nr, alter) in enumerate(((5001, 6), (5003, 21), (5004, 2), (5020, 0), (5021, None), (5002, 9))):
        zeilen.append({'nr': nr, 'text': f'Zugang ({i}) von Hand freigeben', 'befehl': f'echo Schritt {i}',
            'warum_nur_hans': f'Nur Du hast Zugang {i}', 'alter_tage': alter, 'url': _e5_url(nr, 900 + i),
            'ticket_offen': _e5_zustand(nr), 'ticket_titel': None if nr == 5002 else f'Thema {nr}',
            'kurz_text': None, 'kurz_aktuell': None})
    return zeilen


def _e5_tafel():
    stellungen = []
    for i, s in enumerate(cq.tafel_konstanten()['SCHLUESSEL']):
        stellungen.append({'schluessel': s, 'stellung': ('semi', 'an', 'aus')[i % 3],
            'herkunft': 'Grundstellung' if i == 5 else 'Tafel', 'bezeichnung': cq.HALT_BEZEICHNUNG[s]})
    return {'stellungen': stellungen, 'fest_an': list(cq.tafel_konstanten()['FESTE_SCHLUESSEL'])}


@contextmanager
def _e5_daten(e2, protokolle=None):
    """Schreibt halte.json (echte Sammler-Ableitung) und tafel.json in den E2-Glance und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle in ('tafel', 'halte'):  # tafel zuerst: der halte-Stand ist die Übernahme-Marke
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            daten = huelle['daten']
            if quelle == 'tafel':
                daten.update(_e5_tafel())
            else:
                daten['handgriffe'], daten['protokolle'] = _e5_handgriffe(), protokolle or _e5_protokolle()
                daten['offen_gesamt'] = len(daten['handgriffe']) + len(daten['protokolle'])
                cq.halte_auswahl(daten)
                daten['ticketzustand_fehler'] = None
            bestand.ce.schema_pruefen(quelle, daten)
            huelle.update(erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in E5_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E5: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e5_eintraege(e2, slug, zeilen):
    dom = _e4_dom(e2, slug)
    if dom.select_one('.detail-liste') is None:
        _markup_fehlt('.detail-liste', slug)
    eintraege = dom.select('.detail-liste details.dl-eintrag')
    je_platz = {int(e['data-pos']): e for e in eintraege}
    assert len(eintraege) == len(zeilen) == len(dom.select('.dl-eintrag')), f'{slug}: {len(eintraege)} Einträge'
    assert sorted(je_platz) == list(range(len(zeilen))), f'{slug}: Quellplätze unvollständig oder doppelt'
    return dom, je_platz


def _e5_oeffnen(page, e2, slug, fehler):
    _e4_oeffnen(page, e2, slug, fehler)
    page.wait_for_selector(EINTRAG, state='attached')


def _e5_wort_pruefen(element, wort, roh, fall):
    assert element is not None, f'{fall}: Element für {roh!r} fehlt'
    assert f'Original: {roh}' in (element.get('title') or ''), f'{fall}: title {element.get("title")!r}'
    if wort is not None:
        assert _glatt(element) == wort, f'{fall}: {_glatt(element)!r} statt {wort!r}'


def _e5_passt(z, halt='', ticket='', suche=''):
    zustand = {True: 'offen', False: 'zu', None: 'unbekannt'}[z['ticket_offen']]
    felder = [z['frage'], z['wahl'], z['rueckholweg'], z['kurz_text'] or '', str(z['nr']), z['ticket_titel'] or '',
              z['halt'], cq.HALT_KURZ[z['halt']][0]]
    return ((not halt or z['halt'] == halt) and (not ticket or zustand == ticket)
            and (not suche or any(suche.lstrip('#').casefold() in f.casefold() for f in felder)))


def _e5_soll(zeilen, **kw):
    return [i for i, z in enumerate(zeilen) if _e5_passt(z, **kw)]


def test_protokolle_nach_ticket_gruppiert_alle_erreichbar(e2):
    """Beispiel 9: beide Protokoll-Seiten zeigen alle 247 an 39 Tickets, je Ticket gruppiert, mit allen Feldern.

    Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (nur Handgriffe);
    nur neu: Protokolle fehlen, doppelt, am falschen Ticket, gekappt, ohne Feld oder falsch sortiert.
    Grenze: Fixture-Daten; Lesbarkeit und Ladezeit prüft er nicht.
    """
    zeilen = _e5_protokolle()
    with _e5_daten(e2):
        for slug in E5_PROTOKOLLE:
            dom, eintraege = _e5_eintraege(e2, slug, zeilen)
            gruppen = dom.select(GRUPPE)
            assert len(gruppen) == 39 and sum(int(g['data-anzahl']) for g in gruppen) == 247, slug
            assert _statisch_ordnung(dom) == _modell_unbekannt(zeilen, 'alt')[0], f'{slug}: Vorgabe älteste zuerst'
            koepfe = [k.get_text(strip=True) for k in dom.select('.dl-spalten > span')]
            assert [k for k in koepfe if k in ('Alter', 'Frage', 'Gewählt')] == ['Alter', 'Frage', 'Gewählt'], koepfe
            for gruppe in gruppen:
                nr = int(gruppe['data-nr'])
                kopf = _glatt(gruppe.select_one('summary'))
                assert f'#{nr}' in kopf and ('Titel nicht abrufbar' if nr == 5002 else f'Thema {nr}') in kopf, kopf
                assert {int(e['data-nr']) for e in gruppe.select('details.dl-eintrag')} == {nr}, f'{slug}: #{nr}'
            for i, z in enumerate(zeilen):
                e, fall = eintraege[i], f'{slug}, Zeile {i}'
                summary = e.select_one('summary')
                aktuell = z['kurz_aktuell'] is True
                marke = [] if aktuell else ['Kurzfassung veraltet' if z['kurz_text'] else 'Rohtext']
                assert int(e['data-nr']) == z['nr'], fall
                assert summary.select_one('.dl-alter').get_text(strip=True) == _alterwort(z['alter_tage']), fall
                assert summary.select_one('.dl-kurz').text.strip() == (z['kurz_text'] if aktuell else z['frage']), fall
                assert [m.text for m in summary.select('.dl-marke')] == marke, fall
                assert (z['wahl'] or E4_LEER) in _glatt(summary.select_one('.dl-warum')), fall
                _e5_wort_pruefen(summary.select_one('.dl-halt'), None, z['halt'], fall)
                _e5_wort_pruefen(summary.select_one('.dl-stellung'), None, z['stellung'], fall)
                koerper = _koerper(e)
                text, ueber = _glatt(koerper), [h.get_text(strip=True) for h in koerper.select('h3')]
                for titel in ('Frage, bei der das Set angehalten hat', 'Gewählt (vorläufig)',
                              'So holst Du es zurück', 'Halt und Stellung'):
                    assert ueber.count(titel) == 1, f'{fall}: Überschrift {titel!r} in {ueber}'
                assert koerper.select_one('.dl-roh').text == z['frage'], fall
                for wert in (z['wahl'] or E4_LEER, z['rueckholweg'] or E4_LEER, cq.HALT_KURZ[z['halt']][0],
                             E5_STELLUNGSWORT.get(z['stellung'], z['stellung']), f'#{z["nr"]}',
                             z['ticket_titel'] or 'Titel nicht abrufbar',
                             {True: 'Ticket offen', False: 'Ticket geschlossen', None: 'Zustand unbekannt'}[z['ticket_offen']]):
                    assert wert in text, f'{fall}: {wert!r} fehlt aufgeklappt'
                assert not re.search(r'\b(None|null|undefined)\b|<nil>', text + _glatt(summary)), fall
                assert [a['href'] for a in e.select('a.dl-original')] == [z['url']], fall
                assert not e.select('script, b.fett, .dl-kurz b'), f'{fall}: Daten als Markup'
        fehler = []
        with _browser() as page:
            for slug in E5_PROTOKOLLE:
                _e5_oeffnen(page, e2, slug, fehler)
                assert [w for w, _ in _auswahl(page, 'select.dl-reihenfolge')] == ['alt', 'neu', 'nr'], slug
                assert _zaehler(page) == (247, 247), slug
                for modus in ('neu', 'nr', 'alt'):
                    page.select_option('select.dl-reihenfolge', modus)
                    soll = _modell(zeilen, 'nr') if modus == 'nr' else _modell_unbekannt(zeilen, modus)[0]
                    assert _ordnung(page) == soll, f'{slug}: Reihenfolge {modus}'
                page.click('button.dl-ansicht[data-ansicht="alter"]')
                assert [z[0] for z in page.evaluate(JS_FLACH)] == _modell_unbekannt(zeilen, 'alt')[1], f'{slug}: flach'
                page.click('button.dl-ansicht[data-ansicht="ticket"]')
                assert sorted(_sichtbare_eintraege(page)) == list(range(247)), f'{slug}: nicht alle erreichbar'
                assert page.evaluate('() => window.__xss') is None
        assert not fehler, fehler


def test_protokolle_nach_halt_zaehlbar_und_auswaehlbar(e2):
    """Beispiel 9: Auswahl „Halt“ und „Ticket“ wirken zusammen mit Suche und Reihenfolge und überstehen das Neuladen.

    Nächster: test_marken_auswahl_uebersteht_neuladen (ein Auswahlfeld der Wartenden);
    nur neu: Halt nicht wählbar, zweite Auswahl überschreibt die erste, unbekannter Zustand zählt als offen oder zu,
    Suche findet Feld oder Halt-Wort nicht, eine Auswahl ist nach dem Neuladen weg.
    Grenze: Fixture-Daten; Neuladen über die Test-Uhr.
    """
    zeilen = _e5_protokolle()
    halt_wahl, ticket_wahl = 'select.dl-filter[data-auswahl="halt"]', 'select.dl-filter[data-auswahl="ticket"]'
    with _e5_daten(e2):
        fehler = []
        for slug in E5_PROTOKOLLE:
            _e5_eintraege(e2, slug, zeilen)
        with _browser() as page:
            page.clock.install()
            for slug in E5_PROTOKOLLE:
                _e5_oeffnen(page, e2, slug, fehler)
                for selektor, wort in ((halt_wahl, 'Halt'), (ticket_wahl, 'Ticket')):
                    assert page.locator(f'{selektor}[aria-label="{wort}"]').count() == 1, f'{slug}: Auswahl {wort}'
                halte = _auswahl(page, halt_wahl)
                assert halte[0][0] == '' and sorted(halte[1:]) == sorted([k, cq.HALT_KURZ[k][0]] for k in E5_HALTE), halte
                tickets = _auswahl(page, ticket_wahl)
                assert [w for w, _ in tickets] == ['', 'offen', 'zu', 'unbekannt'], tickets
                for (_, name), stamm in zip(tickets, ('alle', 'offen', 'geschlossen', 'unbekannt'), strict=True):
                    assert stamm in name.casefold(), tickets
                for halt in ('', *E5_HALTE):  # zählbar: jede Wahl zeigt genau die Zahl der Quelle
                    page.select_option(halt_wahl, halt)
                    soll = _e5_soll(zeilen, halt=halt)
                    assert sorted(_sichtbare_eintraege(page)) == soll, f'{slug}: Halt {halt!r}'
                    assert _zaehler(page) == (len(soll), 247), f'{slug}: Zähler {halt!r}'
                page.select_option(halt_wahl, '')
                for ticket in ('offen', 'zu', 'unbekannt'):
                    page.select_option(ticket_wahl, ticket)
                    soll = _e5_soll(zeilen, ticket=ticket)
                    assert soll and sorted(_sichtbare_eintraege(page)) == soll, f'{slug}: Ticket {ticket}'
                page.select_option(ticket_wahl, '')
                for suche in ('punkt (101)', 'weg [57]', 'zeile {13}', 'lagerplan', '#5002', 'thema 5003', 'h7',
                              'kontext-schwelle', 'einwand von gewicht'):
                    soll = _e5_soll(zeilen, suche=suche)
                    page.fill('input[type=search]', suche)
                    assert soll and sorted(_sichtbare_eintraege(page)) == soll, f'{slug}: Suche {suche!r}'
                page.fill('input[type=search]', 'so holst du')
                assert _sichtbare_eintraege(page) == [], f'{slug}: Suche findet feste Beschriftung'

                soll = _e5_soll(zeilen, halt='h5', ticket='zu', suche='weiter wie geplant')
                assert 1 < len(soll) < 247
                page.fill('input[type=search]', 'weiter wie geplant')
                page.select_option(halt_wahl, 'h5')
                page.select_option(ticket_wahl, 'zu')
                page.select_option('select.dl-reihenfolge', 'neu')
                page.click('button.dl-ansicht[data-ansicht="alter"]')
                flach = [i for i in _modell_unbekannt(zeilen, 'neu')[1] if i in soll]
                for stand in ('vor', 'nach'):
                    assert [z[0] for z in page.evaluate(JS_FLACH)] == flach, f'{slug}: {stand} dem Neuladen'
                    assert [page.input_value(s) for s in ('input[type=search]', halt_wahl, ticket_wahl,
                            'select.dl-reihenfolge')] == ['weiter wie geplant', 'h5', 'zu', 'neu'], f'{slug}: {stand}'
                    if stand == 'vor':
                        _neu_laden(page)
                page.evaluate('() => sessionStorage.clear()')
        assert not fehler, fehler


def _e5_halt_zahlen(zeilen):
    return {h: sum(z['halt'] == h for z in zeilen) for h in E5_HALTE}


def test_kopfkarten_protokolle(e2):
    """Bauplan W14 E5: Kopfkarten mit offenen Zeilen, ältester Zeile und Verteilung nach Halt; Ausfall ohne 0.

    Nächster: test_kennzahlkarten_wartende_und_wiedervorlagen (andere Quellen, keine Halt-Balken);
    nur neu: falsche Zahl, Summe ungleich Quelle, Halt als Kürzel, älteste Zeile ohne Link, bei Ausfall „0“.
    Grenze: Fixture-Daten; Balkenlängen und Eindruck prüft er nicht.
    """
    zeilen = _e5_protokolle()
    zahlen = {'daten.protokolle.#': 247, 'daten.offen_gesamt': 253, 'daten.handgriffe.#': 6,
              'daten.offen_tickets.protokolle': sum(z['ticket_offen'] is True for z in zeilen),
              'daten.geschlossen_tickets.protokolle': sum(z['ticket_offen'] is False for z in zeilen),
              'daten.sicht.protokolle.unbekannt': sum(z['ticket_offen'] is None for z in zeilen)}
    assert sum(list(zahlen.values())[3:]) == 247
    with _e5_daten(e2):
        for slug in E5_PROTOKOLLE:
            kopf = _e4_dom(e2, slug).select_one('.detail-kopf')
            for pfad, zahl in zahlen.items():
                text = _glatt(_feld(kopf, pfad, slug))
                assert _hat_zahl(text, zahl) and re.search(r'[A-Za-zÄÖÜäöü]{3}', text), f'{slug}: {pfad}: {text!r}'
            alt = _feld(kopf, 'aelteste_tage', slug)
            assert _hat_zahl(_glatt(alt), 44), f'{slug}: {_glatt(alt)!r}'
            karte = alt if 'dk-kennzahl' in alt.get('class', []) else alt.find_parent(class_='dk-kennzahl')
            assert karte is not None and [a.get_text(strip=True) for a in
                karte.select(f'a[href="{zeilen[1]["url"]}"]')] == ['#5002'], f'{slug}: älteste Zeile'
            balken = kopf.select('.dk-verteilung [data-halt]')
            assert sorted(b['data-halt'] for b in balken) == sorted(E5_HALTE), f'{slug}: {len(balken)} Halt-Balken'
            summe = 0
            for b in balken:
                halt, text = b['data-halt'], _glatt(b)
                wort, zahl = cq.HALT_KURZ[halt][0], _e5_halt_zahlen(zeilen)[halt]
                assert wort in text and _hat_zahl(text, zahl), f'{slug}: {halt}: {text!r}'
                assert f'Original: {halt}' in (b.get('title') or ''), f'{slug}: {halt} ohne Original'
                assert b.select_one('.dk-balken') is not None, f'{slug}: {halt} ohne Balken'
                summe += zahl
            assert summe == 247
        with _quelle_ersetzt(e2, 'halte', None):
            for slug in E5_SEITEN:
                def ausgefallen(slug=slug):
                    dom = _e4_dom(e2, slug)
                    kopf = dom.select_one('.detail-kopf')
                    return dom if kopf is not None and not kopf.get('data-erzeugt') else None
                dom = bestand.warte_auf(ausgefallen, f'{slug}: Ausfall nicht übernommen')
                kopf = dom.select_one('.detail-kopf')
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf {_glatt(kopf)[-200:]!r}'
                assert 'Bestand nicht ermittelt' in _glatt(dom.select_one('[id^="p-"]')), slug
                assert not dom.select('[data-halt], .dl-eintrag'), slug
                assert not [b for b in kopf.select('.dk-kennzahl b') if b.get_text(strip=True).startswith('0')], slug
                assert not re.search(r'\b0 von 0\b', _glatt(dom)), slug


def test_halte_tafel_zeigt_schalter_und_alle_zeilen(e2):
    """Bauplan W14 E5: oben Schalter und feste Halte, darunter alle 253 Zeilen mit Befehl, Suche und Reihenfolge.

    Nächster: test_tafel_bereich2_gerendert_und_z2 (Startseiten-Kachel; Detailseite nur ohne tafel.json);
    nur neu: Detailseite ohne Stellungen, Zeile fehlt oder verliert Text/Befehl, Suche/Reihenfolge wirkungslos,
    Ausfall der Tafel nimmt die Zeilen mit oder zeigt alte Schalter.
    Grenze: Fixture-Daten.
    """
    zeilen = _e5_handgriffe() + _e5_protokolle()
    tafel = _e5_tafel()
    with _e5_daten(e2):
        dom = _e4_dom(e2, E5_TAFEL)
        panel = dom.select_one('#p-ht_tafel')
        assert panel['data-quelle'] == 'halte' and panel['data-warn-ab-s'] == '900'
        schalter = panel.select('[data-schalter]')
        assert [s['data-schalter'] for s in schalter] == [s['schluessel'] for s in tafel['stellungen']], (
            f'{E5_TAFEL}: {len(schalter)} Schalter')
        for element, soll in zip(schalter, tafel['stellungen'], strict=True):
            text = _glatt(element)
            for wert in (soll['bezeichnung'], soll['herkunft']):
                assert wert in text, f'Schalter {soll["schluessel"]}: {wert!r} fehlt in {text!r}'
            assert re.search(rf'\b{soll["stellung"]}\b', text), f'Schalter {soll["schluessel"]}: Stellung in {text!r}'
            assert element.select_one(f'[title*="Original: {soll["schluessel"]}"]') is not None or (
                f'Original: {soll["schluessel"]}' in element.get('title', '')), soll['schluessel']
        feste = _glatt(panel.select_one('.ks-feste'))
        assert all(w in feste for w in ('fest an, kein Schalter', *tafel['fest_an'])), feste
        _, eintraege = _e5_eintraege(e2, E5_TAFEL, zeilen)
        assert not panel.select('.dl-gruppe'), 'flache Liste erwartet'
        folge = [n for n in panel.descendants if getattr(n, 'attrs', None) is not None
                 and ('data-schalter' in n.attrs or 'detail-liste' in n.attrs.get('class', []))]
        assert 'data-schalter' in folge[0].attrs and 'data-schalter' not in folge[-1].attrs, 'Schalter nicht oben'
        for i, z in enumerate(zeilen):
            e, fall = eintraege[i], f'ht_tafel, Platz {i}'
            koerper = _koerper(e)
            roh = z.get('text', z.get('frage'))
            assert koerper.select_one('.dl-roh').text == roh, fall
            text = _glatt(koerper)
            if 'frage' in z:
                assert (z['wahl'] or E4_LEER) in text, f'{fall}: Wahl fehlt'
                _e5_wort_pruefen(e.select_one('summary .dl-halt'), cq.HALT_KURZ[z['halt']][0], z['halt'], fall)
            befehl = (f'python scripts/halte_tafel.py abhaken --ticket {z["nr"]} --zeile '
                      f'{z["url"].rsplit("issuecomment-", 1)[1]} --wortlaut "…"')
            assert [c.text for c in e.select('code')] == [befehl], fall
            assert '(nur Befehlstext, ID und Wortlaut am Original prüfen)' in text, fall
            assert [a['href'] for a in e.select('a.dl-original')] == [z['url']], fall
        seite = _glatt(dom)
        assert 'offene Tickets und Zustand unbekannt' in seite and 'geschlossene Tickets' in seite
        assert not dom.select('form')
        fehler = []
        with _browser() as page:
            _e5_oeffnen(page, e2, E5_TAFEL, fehler)
            assert [w for w, _ in _auswahl(page, 'select.dl-reihenfolge')] == ['alt', 'neu', 'nr']
            assert page.evaluate(JS_PLAETZE) == _modell_unbekannt(zeilen, 'alt')[1], 'Vorgabe älteste zuerst'
            page.select_option('select.dl-reihenfolge', 'neu')
            assert page.evaluate(JS_PLAETZE) == _modell_unbekannt(zeilen, 'neu')[1]
            page.select_option('select.dl-reihenfolge', 'nr')
            assert page.evaluate(JS_PLAETZE) == sorted(range(len(zeilen)), key=lambda i: (zeilen[i]['nr'], i))
            for suche, soll in (('zugang (3)', [3]), ('punkt (101)', [107])):
                page.fill('input[type=search]', suche)
                assert _sichtbare_eintraege(page) == soll, suche
            page.fill('input[type=search]', '')
            page.select_option('select.dl-filter[data-auswahl="ticket"]', 'zu')
            assert sorted(_sichtbare_eintraege(page)) == [i for i, z in enumerate(zeilen) if z['ticket_offen'] is False]
        assert not fehler, fehler
        with _quelle_ersetzt(e2, 'tafel', None):
            def ohne_tafel():
                dom = _e4_dom(e2, E5_TAFEL)
                return dom if not dom.select('[data-schalter]') and 'Bestand nicht ermittelt' in _glatt(dom) else None
            dom = bestand.warte_auf(ohne_tafel, 'Tafel-Ausfall nicht übernommen')
            assert len(dom.select('.detail-liste .dl-eintrag')) == len(zeilen), 'Zeilen mit der Tafel verschwunden'


E5_MARKE = re.compile(r'Soll Punkt \((\d+)\)|Zugang \((\d+)\) von|__xss = 5')


def _e5_marke(text):
    """Zeilen-Kennung aus frage bzw. text: heute und danach gezeigt; die Tabelle heute linkt nur aufs Ticket."""
    treffer = E5_MARKE.search(text)
    return treffer[0] if treffer else None


def _e5_behaelter(dom):
    """Je Kennung die Knoten einer Quellzeile (heute li oder tr samt Zusatzzeile, danach details.dl-eintrag)."""
    je = {}
    for eintrag in dom.select('[id^="p-"] li, [id^="p-"] tr, [id^="p-"] details.dl-eintrag'):
        marke = _e5_marke(_glatt(eintrag))
        if marke is None or eintrag.find_parent('details', class_='dl-eintrag') is not None:
            continue
        knoten = je.setdefault(marke, [])
        knoten.append(eintrag)
        if eintrag.name == 'tr':
            for folge in eintrag.find_next_siblings('tr'):
                if 'detail-zusatz' not in folge.get('class', []):
                    break
                knoten.append(folge)
    return je


def _e5_text(knoten):
    """Sichtbarer und zugeklappter Text samt Tooltips."""
    teile = []
    for n in knoten:
        teile.append(_glatt(n))
        teile += [t['title'] for t in [n, *n.select('[title]')] if t.get('title')]
    return ' '.join(' '.join(teile).split())


def _e5_formen(feld, z):
    """Zulässige Schreibweisen eines Quellwerts, heutige wie künftige (Wort, „Original: …“)."""
    wert = z[feld]
    if feld == 'alter_tage':
        return [_alterwort(wert), f'alter_tage {wert}']
    if feld == 'nr':
        return [f'#{wert}', f'nr {wert}']
    if feld == 'halt':
        return [f'halt {wert}', wert, cq.HALT_KURZ[wert][0], f'Original: {wert}']
    if feld == 'stellung':
        return [f'stellung {wert}', E5_STELLUNGSWORT.get(wert, wert), f'Original: {wert}']
    return [' '.join(wert.split())]


def _e5_steht(feld, z, knoten):
    text = _e5_text(knoten)
    if any(re.search(rf'(?<![\w.]){re.escape(f)}(?!\d)', text) for f in _e5_formen(feld, z)):
        return True
    # Die Tabelle heute nennt Alter und Stellung nur als nackte Zelle.
    return feld in ('alter_tage', 'stellung') and str(z[feld]) in [
        c.get_text(strip=True) for n in knoten for c in n.select('td')]


def test_e5_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """Bauplan W14 E5: jeder heute auf den drei Seiten gezeigte Wert steht nach dem Umbau noch da.

    Absicherung: darf grün sein. Nächster: test_e4_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der drei Seiten verliert je Zeile Feld, Link oder Befehl, oder eine Summe bzw. Halt-/Alterszahl.
    Vorher = Commit VOR_E5 auf denselben Daten, je Zeile verglichen (Zuordnung über frage bzw. text).
    Ausnahme: eine veraltete Kurzfassung darf wegfallen (Beispiel 6: dann gilt der Rohtext).
    Grenze: Fixture-Daten.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E5}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    protokolle = _e5_protokolle()
    alle = _e5_handgriffe() + protokolle
    fehlt, gefunden = [], {}
    with _e5_daten(e2) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E5_SEITEN:
            vorher = _dom(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt), f'{slug}: Vorher-Stand ohne Daten'))
            nachher = _e4_dom(e2, slug)
            gefunden[slug] = 0
            je_davor, je_danach = _e5_behaelter(vorher), _e5_behaelter(nachher)
            for i, z in enumerate(alle if slug == E5_TAFEL else protokolle):
                marke = _e5_marke(z.get('text', z.get('frage')))
                davor, danach = je_davor.get(marke, []), je_danach.get(marke, [])
                text_davor, text_danach = _e5_text(davor), _e5_text(danach)
                if davor and not danach:
                    fehlt.append(f'{slug}, Zeile {i}: ganze Zeile')
                    continue
                felder = ['nr', 'halt', 'stellung', 'alter_tage', 'frage', 'wahl', 'rueckholweg', 'text',
                          'ticket_titel', 'kurz_text']
                for feld in felder:
                    if z.get(feld) in (None, '') or (feld == 'kurz_text' and z['kurz_aktuell'] is not True):
                        continue
                    if _e5_steht(feld, z, davor):
                        gefunden[slug] += 1
                        if not _e5_steht(feld, z, danach):
                            fehlt.append(f'{slug}, Zeile {i}: {feld} = {z[feld]!r}')
                for befehl in (c.text for n in davor for c in n.select('code')):
                    if befehl not in [c.text for n in danach for c in n.select('code')]:
                        fehlt.append(f'{slug}, Zeile {i}: Befehl')
                if z['ticket_offen'] is None and 'Zustand unbekannt' in text_davor:
                    if 'Zustand unbekannt' not in text_danach:
                        fehlt.append(f'{slug}, Zeile {i}: Zustand unbekannt')
            text_alt, links = _e4_sichtbar(str(vorher))
            text_neu, neue_links = _e4_sichtbar(str(nachher))
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links) if h.startswith('http')]
            for muster in (r'\b\d+ Tage: \d+', r'Alter unbekannt: \d+'):
                fehlt += [f'{slug}: „{s}“' for s in sorted(set(re.findall(muster, text_alt)))
                          if not re.search(re.escape(s) + r'(?!\d)', text_neu)]
            for halt, zahl in re.findall(r'\b(h4|h5|h7|start|beispiele|abschluss|sonstig): (\d+)', text_alt):
                balken = nachher.select(f'[data-halt="{halt}"]')
                if not (balken and _hat_zahl(_glatt(balken[0]), int(zahl))) and f'{halt}: {zahl}' not in text_neu:
                    fehlt.append(f'{slug}: Halt-Zahl {halt}: {zahl}')
            for muster, pfad in ((r'Offene Protokolle (\d+)', 'daten.protokolle.#'),
                                 (r'Offene Zeilen: (\d+)', 'daten.offen_gesamt'),
                                 (r'Handgriffe: (\d+)', 'daten.handgriffe.#'),
                                 (r'Älteste Tage: (\d+)', 'aelteste_tage')):
                for zahl in re.findall(muster, text_alt):
                    karte = nachher.select(f'[data-feld="{pfad}"]')
                    if not (karte and _hat_zahl(_glatt(karte[0]), int(zahl))) and not re.search(
                            muster.replace(r'(\d+)', zahl + r'(?!\d)'), text_neu):
                        fehlt.append(f'{slug}: Summe {pfad} = {zahl}')
    assert gefunden['hp_kpi-detail'] >= 247 * 7 and gefunden['hz_prot-detail'] >= 247 * 4 and (
        gefunden[E5_TAFEL] >= 247 * 2), f'Testaufbau: Vorher-Stand fast leer {gefunden}'
    assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'


def test_kuerzel_stehen_als_wort_mit_original(e2):
    """Beispiel 13: auf den drei Seiten stehen Halt-Kürzel und Stellung als Wort, das Original im Tooltip.

    Nächster: test_kennzahlkarten_wartende_und_wiedervorlagen (Kürzel der Wiedervorlagen-Arten);
    nur neu: h4, sonstig … sichtbar in Kopf, Zeile, Aufklapp-Teil, Auswahl oder Schalter, oder Wort ohne Original.
    Grenze: Fixture-Daten ohne Kürzel im Freitext; Befehlstext in <code> zählt nicht.
    """
    zeilen = _e5_protokolle()
    roh = re.compile(r'(?<![\w-])(h4|h5|h7|sonstig|beispiele|abschluss|start|vertretung)(?![\w-])')
    with _e5_daten(e2):
        for slug in E5_SEITEN:
            dom = _e4_dom(e2, slug)
            for weg in dom.select('details.alle-seiten, nav, script, style, code'):
                weg.decompose()
            text = _glatt(dom)
            treffer = roh.search(text)
            assert not treffer, f'{slug}: Kürzel sichtbar: {text[max(0, treffer.start() - 60):treffer.end() + 40]!r}'
            eintraege = [e for e in dom.select('.dl-eintrag') if e.select_one('.dl-halt')]
            assert len(eintraege) == 247, f'{slug}: {len(eintraege)} Zeilen mit Halt-Wort'
            versatz = len(_e5_handgriffe()) if slug == E5_TAFEL else 0
            for e in eintraege:
                z = zeilen[int(e['data-pos']) - versatz]
                _e5_wort_pruefen(e.select_one('.dl-halt'), cq.HALT_KURZ[z['halt']][0], z['halt'], slug)
                if slug != E5_TAFEL:
                    _e5_wort_pruefen(e.select_one('.dl-stellung'),
                                     E5_STELLUNGSWORT.get(z['stellung'], z['stellung']), z['stellung'], slug)
        fehler = []
        with _browser() as page:
            for slug in E5_PROTOKOLLE:
                _e5_oeffnen(page, e2, slug, fehler)
                namen = [name for _, name in _auswahl(page, 'select.dl-filter[data-auswahl="halt"]')]
                assert len(namen) == 8 and not [n for n in namen if roh.search(n)], f'{slug}: {namen}'
        assert not fehler, fehler


# W14 E5, Funde aus dem Audit 0abc4102b8f7 (Tests vor dem Nachbessern).
def _e5_tafelstand(e2, stand):
    pfad = e2.ziel / 'assets/daten/tafel.json'
    huelle = json.loads(pfad.read_text(encoding='utf-8'))
    huelle['erzeugt_um'] = stand
    bestand.ce.json_schreiben(pfad, huelle)


def _e5_vor(minuten):
    return (bestand.datetime.now(bestand.timezone.utc) - timedelta(minutes=minuten)).isoformat()


def test_halte_tafel_nennt_alter_der_stellungen(e2):
    """Audit: die Schalter kommen aus tafel.json, der Seitenkopf nennt nur den Stand von halte.json.

    Nächster: test_tafel_browser_alterspille_und_getrennter_kopf (nur Startseiten-Kachel);
    nur neu: alte Stellungen sehen auf der Detailseite aktuell aus; leerer Zeitstempel zeigt Schalter.
    Grenze: Fixture-Daten; Alter 1 und 10 min gegen die echte Browser-Uhr.
    """
    stand_tafel = '#p-ht_tafel [data-quelle="tafel"]'
    with _e5_daten(e2):
        frisch = _e5_vor(1)
        _e5_tafelstand(e2, frisch)

        def mit_stand(stand):
            def lesen():
                dom = _e4_dom(e2, E5_TAFEL)
                return dom if dom.select_one(f'{stand_tafel}[data-erzeugt="{stand}"]') else None
            return lesen

        dom = _e4_dom(e2, E5_TAFEL)
        assert dom.select_one(stand_tafel), f'{E5_TAFEL}: kein Stand der Quelle tafel über den Schaltern'
        dom = bestand.warte_auf(mit_stand(frisch), 'Tafel-Stand aus tafel.json nicht übernommen')
        element = dom.select_one(stand_tafel)
        assert element.get('data-warn-ab-s') == '180'
        assert element.select_one('.ds .ks-alter') is not None, 'Stand der Tafel ohne .ds/.ks-alter'
        folge = [n for n in dom.select_one('#p-ht_tafel').descendants if getattr(n, 'attrs', None) is not None
                 and (n.get('data-quelle') == 'tafel' or 'data-schalter' in n.attrs)]
        assert folge[0].get('data-quelle') == 'tafel', 'Stand steht nicht über den Schaltern'
        fehler = []
        with _browser() as page:
            for stand, minuten, alt in ((frisch, 1, False), (_e5_vor(10), 10, True)):
                if alt:
                    _e5_tafelstand(e2, stand)
                    bestand.warte_auf(mit_stand(stand), 'alte Tafel nicht übernommen')
                _e5_oeffnen(page, e2, E5_TAFEL, fehler)
                alter = page.locator(f'{stand_tafel} .ks-alter')
                page.wait_for_function('s => document.querySelector(s).textContent !== ""',
                                       arg=f'{stand_tafel} .ks-alter')
                assert alter.inner_text().strip() == f'vor {minuten} min'
                assert (page.locator(f'{stand_tafel} .ds.warn').count() == 1) is alt, f'Alter {minuten} min: Warnung'
                assert page.locator('.detail-kopf .ds.warn').count() == 0, 'frische halte.json als alt gezeigt'
        assert not fehler, fehler
        _e5_tafelstand(e2, '')

        def leer():
            dom = _e4_dom(e2, E5_TAFEL)
            panel = dom.select_one('#p-ht_tafel')
            return dom if not panel.select('[data-schalter]') and 'Bestand nicht ermittelt' in _glatt(panel) else None
        dom = bestand.warte_auf(leer, 'leerer Tafel-Zeitstempel gilt nicht als Ausfall')
        assert len(dom.select('.detail-liste .dl-eintrag')) == 253, 'Zeilen mit der Tafel verschwunden'


def _e5_wenige():
    """Halt-Folge der Quelle absichtlich weder nach Anzahl noch bei Gleichstand nach Wort; Tickets mit 1 und mehr."""
    halte = ['sonstig'] + ['start'] * 3 + ['abschluss'] * 2 + ['h7'] * 3 + ['h4'] * 2 + ['h5'] * 5
    muster = _e5_protokolle()[7]
    return [dict(muster, halt=h, nr=5100 if i == 0 else 5101 + i % 3, url=_e5_url(5100 if i == 0 else 5101 + i % 3, i),
                 frage=f'Soll Punkt ({i}) so bleiben?', ticket_titel='Thema', ticket_offen=True)
            for i, h in enumerate(halte)]


def test_protokoll_kopf_und_fuss_lesbar(e2):
    """Audit/Ansicht: Halt-Balken geordnet, Gruppenkopf zählt Protokolle, Ticket-Nummer im Fuß nur einmal.

    Nächster: test_kopfkarten_protokolle (Zahlen je Halt, keine Folge);
    nur neu: Balken in Quellfolge, „1 Frage“ im Gruppenkopf, „#<nr>#<nr>“ im Fuß.
    Grenze: Fixture-Daten.
    """
    zeilen = _e5_wenige()
    anzahl = {}
    for z in zeilen:
        anzahl[z['nr']] = anzahl.get(z['nr'], 0) + 1
    assert 1 in anzahl.values() and max(anzahl.values()) > 1
    funde = []
    with _e5_daten(e2, zeilen):
        for slug in E5_PROTOKOLLE:
            dom, eintraege = _e5_eintraege(e2, slug, zeilen)
            balken = [b['data-halt'] for b in dom.select('.detail-kopf .dk-verteilung [data-halt]')]
            if balken != ['h5', 'h7', 'start', 'h4', 'abschluss', 'sonstig']:
                funde.append(f'{slug}: Balkenfolge {balken}')
            for gruppe in dom.select(GRUPPE):
                n, kopf = anzahl[int(gruppe['data-nr'])], _glatt(gruppe.select_one('summary'))
                wort = 'Protokoll' if n == 1 else 'Protokolle'
                if not re.search(rf'(?<!\d){n} {wort}\b', kopf):
                    funde.append(f'{slug}: Gruppenkopf {kopf!r} ohne „{n} {wort}“')
            spalten = [k.get_text(strip=True) for k in dom.select('.dl-spalten > span')]
            if 'Frage' not in spalten:
                funde.append(f'{slug}: Spaltenköpfe {spalten}')
            for i, z in enumerate(zeilen):
                fuss = eintraege[i].select_one('footer')
                nummer = f'#{z["nr"]}'
                ziel = f'https://github.com/Hans-Henschel/kalter-stern/issues/{z["nr"]}'
                links = [a.get_text(strip=True) for a in fuss.select(f'a[href="{ziel}"]')]
                if fuss.get_text().count(nummer) != 1 or links != [nummer]:
                    funde.append(f'{slug}, Zeile {i}: Fuß {_glatt(fuss)!r}, Ticket-Links {links}')
    assert not funde, f'{len(funde)} Funde, die ersten: {funde[:6]}'


E5_LAGEN = [{'was': 'Erster', 'lage': 'gelb'}, {'was': 'Leer', 'lage': ''}, {'was': 'Null', 'lage': None},
            {'was': 'Fehlt'}, {'was': 'Letzter', 'lage': 'rot'}]


@pytest.fixture(scope='module')
def e5_probe(tmp_path_factory):
    """Eine Probe-Seite mit dynamischer Auswahl auf einem lückenhaften Feld (Muster probe)."""
    tmp = tmp_path_factory.mktemp('w14-e5-probe')
    vorlage = tmp / 'vorlage'
    shutil.copytree(ECHTE_VORLAGE, vorlage)
    zeilen = (vorlage / 'glance.yml').read_text(encoding='utf-8').splitlines()
    start = zeilen.index(f'    slug: {E3B_LANG}')
    assert zeilen[start + 1].startswith('    columns:'), 'Probe-Aufbau: columns-Zeile'
    zeilen[start + 1] = _probe_optionen('o_sy_dienste', reihe='daten.lagen', gruppen='', rohfeld='was', kurzfeld='',
        kurzstand='', klartext=True, wort_ein='Fall', wort_mehr='Fälle', wort_zaehler='Fällen', suchfelder=['was'],
        sortfelder=_sortfelder([('a', 'Text von A', 'was', 'text', 'auf')]),
        auswahlen=[{'id': 'lage', 'wort': 'Lage', 'alle': 'alle Lagen', 'feld': 'lage'}])
    (vorlage / 'glance.yml').write_text('\n'.join(zeilen) + '\n', encoding='utf-8')
    with _vorlage(vorlage), bestand.glance_starten(tmp / 'lauf', True) as (url, ziel):
        erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
        pfad = ziel / 'assets/daten/system.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        huelle['daten']['lagen'] = E5_LAGEN
        huelle['erzeugt_um'] = erzeugt
        bestand.ce.json_schreiben(pfad, huelle)
        bestand.warte_auf(_mit_stand(url, E3B_LANG, erzeugt), 'E5-Probe zeigt die Probe-Daten nicht')
        yield url


def test_auswahl_ohne_leere_option(e5_probe):
    """Audit: ein leeres Feld erzeugt eine zweite Option mit value '' neben „alle“.

    Nächster: test_protokolle_nach_halt_zaehlbar_und_auswaehlbar (Halt ist dort nie leer);
    nur neu: leere, „alle“ gleichende Option bei leerem, null oder fehlendem Feld.
    Grenze: Probe-Seite; Auswahl mit festen `werte` (Ticket) ist nicht betroffen.
    """
    fehler = []
    with _browser() as page:
        page.on('pageerror', lambda e: fehler.append(str(e)))
        page.goto(f'{e5_probe}/{E3B_LANG}')
        page.wait_for_selector('.dl-bedienung:not([hidden])')
        wahl = 'select.dl-filter[data-auswahl="lage"]'
        optionen = _auswahl(page, wahl)
        assert optionen == [['', 'alle Lagen'], ['gelb', 'gelb'], ['rot', 'rot']], f'Optionen: {optionen}'
        page.select_option(wahl, 'gelb')
        assert _sichtbare_eintraege(page) == [0]
        page.select_option(wahl, '')
        assert sorted(_sichtbare_eintraege(page)) == list(range(5)), 'Einträge ohne Wert unter „alle“ verschwunden'
    assert not fehler, fehler


# ---------------------------------------------------------------- Nachtrag 01fc33285634

def test_e5_kopf_nennt_unlesbaren_ticketzustand(e2):
    """Bauplan W14, Beispiel 9: unlesbarer Ticket-Zustand steht mit Grund im Kopf, nicht als „0 an … Tickets“.

    Nächster: test_ticketzustand_unlesbar_ist_keine_null (nur die Handgriffe-Köpfe);
    nur neu: die E5-Kopfkarte zeigt bei Abfrage-Fehler „0 an offenen · 0 an geschlossenen Tickets“ wie gemessen.
    Grenze: Fixture-Daten; der Sammler-Weg zum Fehlerfeld und das Aussehen sind nicht geprüft.
    """
    grund = 'gh <b>nicht</b> & erreichbar'
    meldung = f'Ticket-Zustand nicht lesbar: {grund}'
    zahlwort = re.compile(r'\d+ an (?:offenen|geschlossenen) Tickets')

    def stand(slug):
        dom = _e4_dom(e2, slug)
        karte = dom.select_one('.detail-kopf [data-feld="daten.protokolle.#"]')
        assert karte is not None, f'{slug}: Kopfkarte der Protokolle fehlt'
        return dom, karte

    funde, zeilenzahl = [], {}
    with _e5_daten(e2):
        for slug in E5_SEITEN:
            dom, karte = stand(slug)
            text = _glatt(karte)
            assert len(zahlwort.findall(text)) == 2 and 'nicht lesbar' not in text, f'{slug}: ohne Fehler {text!r}'
            zeilenzahl[slug] = len(dom.select('.dl-eintrag'))
            assert zeilenzahl[slug] >= 247, f'{slug}: {zeilenzahl[slug]} Zeilen'

        pfad = e2.ziel / 'assets/daten/halte.json'
        huelle = json.loads(pfad.read_bytes())
        daten = huelle['daten']
        daten['handgriffe'] = [dict(z, ticket_offen=None) for z in _e5_handgriffe()]
        daten['protokolle'] = [dict(z, ticket_offen=None) for z in _e5_protokolle()]
        cq.halte_auswahl(daten)
        daten['ticketzustand_fehler'] = grund
        bestand.ce.schema_pruefen('halte', daten)
        huelle['erzeugt_um'] = erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        for slug in E5_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E5: {slug} zeigt den Abfrage-Fehler-Stand nicht')
            dom, karte = stand(slug)
            text = _glatt(karte)
            if meldung not in text or karte.select_one('b b') is not None:
                funde.append(f'{slug}: Kopfkarte ohne escaped „{meldung}“: {text!r}')
            if zahlwort.search(_glatt(dom.select_one('.detail-kopf'))):
                funde.append(f'{slug}: Zahl für offen/geschlossen trotz unlesbarem Zustand: {zahlwort.findall(text)}')
            assert _hat_zahl(_glatt(karte.select_one('b')), 247), f'{slug}: Gesamtzahl {text!r}'
            assert len(dom.select('.dl-eintrag')) == zeilenzahl[slug], f'{slug}: Zeilen fehlen'
    assert not funde, f'{len(funde)} Funde: {funde}'

# ===========================================================================
# W14 E6: Tickets und Ideen (Test und Bauer halten sich daran)
#   Seiten       ti_zuletzt-detail, vg_liste-detail, vg_ideen-detail; jede: .detail-kopf und .detail-liste.
#                Nur die Detailseiten. Startseiten-Kacheln, o_ti_zuletzt, o_vg_liste, o_vg_ideen (die Probe-Seiten
#                erben o_vg_ideen) und die Optionen der umgestellten Seiten bleiben unverändert: die neuen Optionen
#                stehen als eigener Anker nur an den drei Detailseiten.
#   Liste        flach (kein .dl-gruppe, kein sichtbarer button.dl-ansicht); details.dl-eintrag[data-pos=Platz in der
#                Quellfolge]; Zähler output.dl-zaehler „<sichtbar> von <alle> <Wort>“ (Tickets, Ideen, Zählern).
#                Mit cockpit.js steht die Liste beim Laden in der Vorgabe-Reihenfolge; fehlende Werte stehen in beiden
#                Richtungen hinten, Gleichstand in Quellfolge. Suche, Reihenfolge und Auswahl ändern nur die Ansicht.
#   Zeit         jede Zeit als TT.MM.(JJJJ) HH:MM in Ortszeit, nie ISO.
#   Leer         Quellenliste leer: „Keine Einträge.“. Leeres Textfeld: „Quelle liefert dazu nichts“. Nie
#                None/null/<nil>.
#   Kurzfassung  (#5209: kurz_text, kurz_aktuell; beide dürfen leer sein oder ganz fehlen) gültig =
#                kurz_aktuell true UND kurz_text nicht leer: Kurzzeile .dl-kurz. kurz_aktuell false und kurz_text nicht
#                leer: .dl-marke „Kurzfassung veraltet“, der alte Text steht nirgends und wird nicht gesucht. Sonst
#                weder .dl-kurz-Text noch .dl-marke. Nie „Rohtext“: der Titel ist kein Rohtext und steht immer
#                sichtbar in der summary in .dl-titel (nie durch die Kurzfassung ersetzt).
#   ti_zuletzt   reihe daten.zuletzt. .dl-spalten „Zuletzt aktiv“, „Ticket“, „Titel“, „Marken“. summary: .dl-alter
#                (Zeit), a[href=url] „#<nr>“, .dl-titel, .dl-kurz, .dl-marke, je Marke ein .dl-wortmarke mit dem Wort
#                aus define "wort" der Vorlage (laeuft → „läuft“, sonst der Rohwert; keine zweite Wortliste) und
#                title, das „Original: <marke>“ enthält. Aufgeklappt h3 „Ticket-Text“ (text) und „Kommentare“ (alle
#                gelieferten in Quellfolge, je Zeit, Autor, Text; keine oder leer: „Quelle liefert dazu nichts“),
#                kommentare_hinweis wenn vorhanden, a.dl-original (url).
#     Reihenfolge  select.dl-reihenfolge: aktiv („Zuletzt aktiv zuerst“, Vorgabe), still („Am längsten still zuerst“),
#                nr („Nach Ticket-Nummer“, aufsteigend). Sortiert nach Zeitpunkt, nicht nach Zeichenkette.
#     Auswahl      select.dl-filter[aria-label="Marke"] (filterfeld wie bei den Wartenden): value '' („alle Marken“),
#                dann jede vorkommende Marke einmal, value = Original, Text = Wort, nach Wort sortiert.
#     Suche        Nummer („6007“, „#6007“), Titel, Text, gültige Kurzfassung, Marken-Wort, Marken-Original.
#   vg_ideen     reihe daten.ideen. .dl-spalten „Alter“, „Nummer“, „Titel“. summary: .dl-alter (heute, 1 Tag,
#                <n> Tage), a[href=url] „#<nr>“, .dl-titel, .dl-kurz, .dl-marke. Aufgeklappt h3 „Angelegt“ und „Alter“,
#                a.dl-original. Reihenfolge alt („Älteste zuerst“, Vorgabe, nach angelegt), neu („Neueste zuerst“), nr
#                („Nach Ticket-Nummer“). Suche: Nummer, Titel, gültige Kurzfassung. Im Panel #p-vg_ideen bleiben der
#                Link zu …/issues/2618, daten.hinweise und der Satz zur Sichtungsregel (Option hinweis) samt der
#                Überschrift „Hinweise zur Zuordnung“.
#   vg_liste     Quelle sind Einzelfelder, keine Reihe. Kleinste Lösung ohne Sammler: die Vorlage läuft über die
#                Einträge von .Options.felder, die kein typ „liste“ tragen, und liest je Eintrag $.JSON.String .pfad;
#                eigenes define mit dem Markup der detail-liste (cockpit.js liest nur das Markup: .dl-suchwert,
#                .dl-sortwert). data-pos = Platz in felder. .dl-spalten „Zahl“, „Zähler“. summary: .dl-zahl (Zahl, auch
#                echte 0; leer/fehlend: „nicht ermittelt“, nie 0), .dl-titel (Wort = feld.titel). Aufgeklappt oder in
#                der summary: feld.grund. Reihenfolge gross („Größte Zahl zuerst“, Vorgabe), klein („Kleinste Zahl
#                zuerst“), name („Nach Wort“); „nicht ermittelt“ steht bei gross und klein hinten. Suche: Wort, Grund.
#                Unter der Liste h3 „Hinweise und Messlücken“ mit jedem Text aus daten.hinweise.
#   Kopfkarten   in .detail-kopf, je Zahl ein Element [data-feld] mit Wort und Zahl (Quellwert, nicht gezählt).
#     ti_zuletzt   daten.offen („Offen“), daten.wartend („Wartend“), daten.laeuft („Läuft“), daten.geparkt
#                („Geparkt“); .dk-verteilung: je Schlüssel aus daten.marken_zaehlung ein Element [data-marke="<roh>"]
#                mit Wort (wie oben), Zahl, title „Original: <roh>“ und Balken .dk-balken; nach Zahl absteigend,
#                Gleichstand nach Wort.
#     vg_ideen     daten.ideen_offen und daten.aelteste_idee_tage; das Element der ältesten Idee liegt in (oder ist)
#                .dk-kennzahl mit a[href=url der ältesten Idee] „#<nr>“.
#     vg_liste     keine Zahlenkarten nötig.
#   Ausfall      Kopf und Panel „Bestand nicht ermittelt“, keine Zahlenkarten, keine Balken, nicht „Keine Einträge.“.
#                Sammler-Lauf gescheitert (zustand nicht ok, daten und erzeugt_um vom letzten guten Lauf): die Liste
#                zeigt alle Einträge dieses Stands, darüber derselbe Satz wie bei Protokollen und Wartenden (define
#                "detail-liste"); Hinweise, Link #2618 und Sichtungsregel bleiben. Nur ohne daten oder bei ungültiger
#                Antwort stehen keine Einträge da.
#   Marken       jede Marke aus marken_zaehlung hat ihren Balken, auch mit . * | # oder Rückstrich im Namen.
#   Kürzung      ti_zuletzt, aufgeklappt je Ticket ein p.dl-kuerzung: ein Satz mit TEXT_ZEICHEN, KOMMENTARE und
#                KOMMENTAR_ZEICHEN aus scripts/cockpit_quellen.py und dem Verweis auf das „Original“.
# ===========================================================================
E6_SEITEN = ('ti_zuletzt-detail', 'vg_liste-detail', 'vg_ideen-detail')
E6_TICKETS, E6_LISTE, E6_IDEEN = E6_SEITEN
# Stand vor dem Bau E6: Commit auf main (die drei E6-Seiten waren dort wie vor E6). Der frühere Zweig-HEAD liegt
# nach dem Zusammenführen mit main nicht mehr in der Historie; der Prüfrechner fände ihn nicht.
VOR_E6 = 'de7edb09146b427ad7b07d869d4f6938b6af2b45'
E6_XSS = 'Titel <script>window.__xss = 6</script> & <b>fett</b>'
E6_LEER = 'Quelle liefert dazu nichts'
E6_KURZ, E6_ALT = 'Regalumzug knapp gefasst', 'Ueberholte Pumpenfassung'
E6_MARKEN = (['laeuft'], ['wartet-auf-hans', 'bereich:keller'], ['geparkt'], [], ['notwendigkeit:muss', 'laeuft'])


def _e6_url(nr):
    return f'https://github.com/Hans-Henschel/kalter-stern/issues/{nr}'


def _e6_wort(marke):
    return {'laeuft': 'läuft'}.get(marke, marke)


def _e6_kurzfelder(zeilen):
    """Platz 0 gültig, 1 veraltet, 2 beide null, 3 ohne Felder, 4 leerer Text, 5 ohne Stand; Rest im Wechsel."""
    zeilen[0].update(kurz_text=E6_KURZ, kurz_aktuell=True)
    zeilen[1].update(kurz_text=E6_ALT, kurz_aktuell=False)
    zeilen[2].update(kurz_text=None, kurz_aktuell=None)
    zeilen[4].update(kurz_text='', kurz_aktuell=True)
    zeilen[5].update(kurz_text=None, kurz_aktuell=True)


def _e6_tickets():
    zeilen = []
    for i in range(60):
        nr = 6000 + (i * 37) % 60
        tag = bestand.datetime(2026, 9, 1, 12, 0) + timedelta(days=(i * 13) % 60)
        zeilen.append({'nr': nr, 'titel': f'Thema {nr}', 'marken': list(E6_MARKEN[i % 5]),
            'zuletzt_aktiv': tag.isoformat() + '+00:00', 'url': _e6_url(nr), 'text': f'Beschreibung {nr} zum Vorhaben',
            'kommentare': [{'id': f'K{i}-{k}', 'zeit': f'2026-08-{20 - k:02d}T11:{i % 50:02d}:00+00:00',
                'autor': '[gelöscht]' if k == 1 else f'autor-{i}-{k}', 'text': f'Antwort {i}-{k} steht hier'}
                for k in range(3 if i == 0 else i % 3)]})
    # Zeichenfolge und Zeitpunkt widersprechen sich: Platz 0 (12:30+02:00 = 10:30Z) ist älter als Platz 1 (11:00Z).
    zeilen[0]['zuletzt_aktiv'] = '2026-12-20T12:30:00+02:00'
    zeilen[1]['zuletzt_aktiv'] = '2026-12-20T11:00:00+00:00'
    zeilen[0]['titel'] = 'Lagerplan neu ordnen'
    zeilen[2]['text'] = ''
    zeilen[5]['text'] = 'Die Dachrinne tropft'
    zeilen[6]['titel'] = E6_XSS
    zeilen[8].update(kommentare=[], kommentare_hinweis='E8 Reißleine: Kommentare nicht abgefragt')
    _e6_kurzfelder(zeilen)
    zaehlung = {'laeuft': 9, 'wartet-auf-hans': 17, 'geparkt': 23, 'notwendigkeit:muss': 8, 'bereich:keller': 12}
    # Summen bewusst nicht aus den 60 Zeilen ableitbar: Kopfkarten müssen die Quellfelder zeigen.
    return {'offen': 131, 'wartend': 17, 'laeuft': 9, 'geparkt': 23, 'zuletzt': zeilen, 'marken_zaehlung': zaehlung}


def _e6_vergessen():
    ideen = []
    for i in range(37):
        nr = 7000 + (i * 11) % 37
        alter = 1 + (i * 7) % 37 * 2
        tag = bestand.datetime(2026, 12, 23, 12, 0) - timedelta(days=alter)
        ideen.append({'nr': nr, 'titel': f'Einfall {nr}', 'angelegt': tag.isoformat() + '+00:00',
                      'alter_tage': alter, 'url': _e6_url(nr)})
    ideen[0]['titel'] = 'Gewächshaus im Winter'
    ideen[6]['titel'] = E6_XSS
    _e6_kurzfelder(ideen)
    return {'worker_vorschlaege': 4, 'faellige_wiedervorlagen': 12, 'geparkte_tickets': 23, 'aufraeum_faelle': 0,
            'alte_handgriffe': None, 'ideen_offen': len(ideen), 'aelteste_idee_tage': max(z['alter_tage'] for z in ideen),
            'hinweise': ['Messlücke: Ablage nicht gelesen', 'Alte Handgriffe: keine abgenommene Schwelle'],
            'ideen': ideen}


def _e6_schema(quelle, daten):
    """Die Fixture ist quellentreu: fehlende Kurz-Felder nur für die Prüfung auffüllen (vor/nach #5209)."""
    kopie = json.loads(json.dumps(daten))
    for z in kopie.get('zuletzt', []) + kopie.get('ideen', []):
        z.setdefault('kurz_text', None)
        z.setdefault('kurz_aktuell', None)
    bestand.ce.schema_pruefen(quelle, kopie)


@contextmanager
def _e6_daten(e2, tickets=None, vergessen=None):
    """Schreibt tickets.json und vergessen.json in den vorhandenen E2-Glance, wartet je Seite und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in (('tickets', tickets or _e6_tickets()), ('vergessen', vergessen or _e6_vergessen())):
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            _e6_schema(quelle, daten)
            huelle.update(daten=daten, erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in E6_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E6: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e6_zeit(iso, text, fall):
    ort = _ortszeit(iso)
    assert re.search(rf'{ort:%d}\.{ort:%m}\.(?:{ort:%Y})?,? {ort:%H}:{ort:%M}', text), f'{fall}: Zeit {iso} in {text!r}'
    assert iso not in text, f'{fall}: ISO-Zeit sichtbar'


def _e6_gueltig(z):
    return z.get('kurz_aktuell') is True and bool(z.get('kurz_text'))


def _e6_kurz_pruefen(eintrag, z, fall):
    summary = eintrag.select_one('summary')
    titel = summary.select_one('.dl-titel')
    assert titel is not None and _glatt(titel) == ' '.join(z['titel'].split()), f'{fall}: Titel nicht in der summary'
    kurz = [t for t in (_glatt(k) for k in eintrag.select('.dl-kurz')) if t]
    assert kurz == ([z['kurz_text']] if _e6_gueltig(z) else []), f'{fall}: Kurzzeile {kurz}'
    marken = [t for t in (_glatt(m) for m in eintrag.select('.dl-marke')) if t]
    veraltet = z.get('kurz_aktuell') is False and bool(z.get('kurz_text'))
    assert marken == ([MARKE_VERALTET] if veraltet else []), f'{fall}: Marke {marken}'
    ganz = _glatt(eintrag)
    assert MARKE_ROH not in ganz and E6_ALT not in ganz, f'{fall}: Rohtext-Marke oder veralteter Text'
    assert not re.search(r'\b(None|null|undefined)\b|<nil>', ganz), f'{fall}: Leerwert sichtbar: {ganz!r}'


def _e6_spalten(dom, soll, slug):
    ist = [k.get_text(strip=True) for k in dom.select('.dl-spalten > span') if k.get_text(strip=True)]
    assert ist == soll, f'{slug}: Spalten {ist}'


def _e6_leerliste(e2, tickets, vergessen, slug):
    with _e6_daten(e2, tickets, vergessen):
        dom = _e4_dom(e2, slug)
        panel = _glatt(dom.select_one('[id^="p-"]'))
        assert 'Keine Einträge.' in panel and not dom.select('.dl-eintrag'), f'{slug}: {panel[:200]!r}'
        assert 'Bestand nicht ermittelt' not in _glatt(dom), f'{slug}: leere Liste gilt als Ausfall'


def test_tickets_zuletzt_liste_alle_erreichbar(e2):
    """Beispiel 8, Tickets: jede Quellzeile als Eintrag mit Titel, Kurzfassung-Regel, Text und Kommentaren.

    Nächster: test_w8_ticket_detail_kommentare_hinweis (nur der Hinweis in der alten Tabelle);
    nur neu: Einträge fehlen oder sind doppelt, Titel durch Kurzfassung ersetzt, veraltete Kurzfassung oder „Rohtext“
    sichtbar, Kommentare/Hinweis fehlen, ISO-Zeit, Code aus Daten wird ausgeführt, leere Liste ohne Satz.
    Grenze: 60 Fixture-Zeilen; Ladezeit bei 322 Zeilen und Lesbarkeit prüft er nicht.
    """
    daten = _e6_tickets()
    zeilen = daten['zuletzt']
    with _e6_daten(e2):
        dom, eintraege = _e4_liste(e2, E6_TICKETS, len(zeilen))
        _e6_spalten(dom, ['Zuletzt aktiv', 'Ticket', 'Titel', 'Marken'], E6_TICKETS)
        assert not dom.select('[id^="p-"] table'), 'alte Tabelle steht noch da'
        assert not dom.select('[id^="p-"] script'), 'Daten werden als HTML ausgeführt'
        assert 'fett' not in [b.get_text() for b in dom.select('.detail-liste b')], 'Daten werden als HTML ausgeführt'
        for i, z in enumerate(zeilen):
            e, fall = eintraege[i], f'#{z["nr"]}'
            _e6_kurz_pruefen(e, z, fall)
            summary = e.select_one('summary')
            _e6_zeit(z['zuletzt_aktiv'], _glatt(summary.select_one('.dl-alter')), fall)
            assert any(f'#{z["nr"]}' in a.get_text() for a in summary.select(f'a[href="{z["url"]}"]')), fall
            wort = summary.select('.dl-wortmarke')
            assert [_glatt(m) for m in wort] == [_e6_wort(m) for m in z['marken']], f'{fall}: Marken'
            for m, element in zip(z['marken'], wort, strict=True):
                assert f'Original: {m}' in (element.get('title') or ''), f'{fall}: Tooltip {m}'
            koerper = _koerper(e)
            text = _glatt(koerper)
            ueber = [h.get_text(strip=True) for h in koerper.select('h3')]
            assert ueber.count('Ticket-Text') == 1 and ueber.count('Kommentare') == 1, f'{fall}: {ueber}'
            assert (z['text'] or E6_LEER) in text, f'{fall}: Ticket-Text fehlt'
            plaetze = []
            for k in z['kommentare']:
                assert k['autor'] in text and k['text'] in text, f'{fall}: Kommentar {k["id"]} fehlt'
                _e6_zeit(k['zeit'], text, fall)
                plaetze.append(text.index(k['text']))
            assert plaetze == sorted(plaetze), f'{fall}: Kommentare nicht in Quellfolge'
            if not z['kommentare'] and not z.get('kommentare_hinweis'):  # der Hinweis erklärt die Lücke selbst
                assert E6_LEER in text, f'{fall}: ohne Kommentare bleibt eine Lücke'
            if z.get('kommentare_hinweis'):
                assert z['kommentare_hinweis'] in text, f'{fall}: Hinweis fehlt'
            assert [a['href'] for a in e.select('a.dl-original')] == [z['url']], fall
    _e6_leerliste(e2, dict(daten, offen=0, wartend=0, laeuft=0, geparkt=0, zuletzt=[], marken_zaehlung={}), None,
                  E6_TICKETS)


def test_tickets_zuletzt_auswahl_marke_und_reihenfolge(e2):
    """Beispiel 8, Tickets: Reihenfolge nach Zeitpunkt, Auswahl nach Marke, Suche; nur die Ansicht ändert sich.

    Nächster: test_wartende_liste_zeigt_alle_tickets_mit_frage (dieselbe Bedienung auf den Wartenden);
    nur neu: falsche Vorgabe, Sortierung nach Zeichenkette statt Zeitpunkt, Marken-Auswahl fehlt, zeigt Kürzel statt
    Wort oder hebt Suche/Reihenfolge auf, Suche findet Marken-Wort, Text oder Kurzfassung nicht.
    Grenze: Fixture-Daten; das Merken über das Neuladen prüfen die E2/E4-Tests am Baustein.
    """
    zeilen = _e6_tickets()['zuletzt']
    alle = list(range(len(zeilen)))
    zeit = [bestand.datetime.fromisoformat(z['zuletzt_aktiv']) for z in zeilen]
    aktiv = sorted(alle, key=lambda i: zeit[i], reverse=True)
    still = sorted(alle, key=lambda i: zeit[i])
    nummer = sorted(alle, key=lambda i: zeilen[i]['nr'])
    assert aktiv[:2] == [1, 0], 'Testaufbau: Zeichenkette und Zeitpunkt müssen sich widersprechen'
    mit = {m: [i for i in alle if m in zeilen[i]['marken']] for z in E6_MARKEN for m in z}
    fehler = []
    with _e6_daten(e2), _browser() as page:
        _e4_liste(e2, E6_TICKETS, len(zeilen))  # ohne Liste sofort rot statt Browser-Frist
        _e4_oeffnen(page, e2, E6_TICKETS, fehler)
        optionen = _auswahl(page, 'select.dl-reihenfolge')
        assert [w for w, _ in optionen] == ['aktiv', 'still', 'nr'], optionen
        assert page.input_value('select.dl-reihenfolge') == 'aktiv'
        assert page.evaluate(JS_PLAETZE) == aktiv, 'Vorgabe: zuletzt aktiv zuerst'
        for wert, soll in (('still', still), ('nr', nummer), ('aktiv', aktiv)):
            page.select_option('select.dl-reihenfolge', wert)
            assert page.evaluate(JS_PLAETZE) == soll, f'Reihenfolge {wert}'
        n = zeilen[7]['nr']
        _suche_pruefen(page, [(str(n), [7]), (f'#{n}', [7]), ('lagerplan', [0]), ('dachrinne', [5]),
                              ('regalumzug', [0]), ('pumpenfassung', []), ('läuft', mit['laeuft']),
                              ('laeuft', mit['laeuft']), ('bereich:keller', mit['bereich:keller']),
                              ('zuletzt aktiv', []), ('kurzfassung', [])], len(zeilen), 'Tickets', E6_TICKETS)
        wahl = 'select.dl-filter[aria-label="Marke"]'
        assert page.locator(wahl).count() == 1, 'Auswahl „Marke“ fehlt'
        marken = _auswahl(page, wahl)
        sortiert = ['bereich:keller', 'geparkt', 'laeuft', 'notwendigkeit:muss', 'wartet-auf-hans']
        assert marken == [['', 'alle Marken'], *[[m, _e6_wort(m)] for m in sortiert]], marken
        page.select_option(wahl, 'laeuft')
        assert _sichtbare_eintraege(page) == [i for i in aktiv if i in mit['laeuft']], 'Marke mit Vorgabe'
        page.select_option('select.dl-reihenfolge', 'nr')
        assert _sichtbare_eintraege(page) == [i for i in nummer if i in mit['laeuft']], 'Marke mit Reihenfolge'
        _suche_pruefen(page, [('lagerplan', [0]), ('dachrinne', [5]), (str(n), [])], len(zeilen), 'Tickets', E6_TICKETS)
        assert _sichtbare_eintraege(page) == [i for i in nummer if i in mit['laeuft']], 'Marke bleibt nach der Suche'
        page.select_option(wahl, '')
        assert _sichtbare_eintraege(page) == nummer, 'alle Marken'
        assert page.evaluate('() => window.__xss') is None
    assert not fehler, fehler


def test_kopfkarten_tickets_und_ideen(e2):
    """Beispiel 8: Kopfkarten mit Quellsummen und Markenbalken (Tickets), offen und älteste Idee (Ideen); Ausfall.

    Nächster: test_kopfkarten_protokolle (andere Seiten);
    nur neu: keine Kopfkarten, Zahlen aus den gezeigten Zeilen statt aus der Quelle, Marken-Balken ohne Wort/Zahl,
    älteste Idee ohne Link oder falscher Link, bei Ausfall eine 0 oder „Keine Einträge.“ (alle drei E6-Seiten).
    Grenze: Fixture-Daten; Aussehen der Balken prüft Hans.
    """
    t, v = _e6_tickets(), _e6_vergessen()
    with _e6_daten(e2):
        kopf = _e4_dom(e2, E6_TICKETS).select_one('.detail-kopf')
        for feld, wort in (('offen', 'Offen'), ('wartend', 'Wartend'), ('laeuft', 'Läuft'), ('geparkt', 'Geparkt')):
            element = _feld(kopf, f'daten.{feld}', E6_TICKETS)
            assert _hat_zahl(_glatt(element), t[feld]) and wort.casefold() in _glatt(element).casefold(), (
                f'{feld}: {_glatt(element)!r}')
        verteilung = kopf.select_one('.dk-verteilung')
        assert verteilung is not None, 'Marken-Verteilung fehlt'
        balken = verteilung.select('[data-marke]')
        soll = sorted(t['marken_zaehlung'].items(), key=lambda kv: (-kv[1], _e6_wort(kv[0])))
        assert [b['data-marke'] for b in balken] == [m for m, _ in soll], 'Marken-Balken'
        for element, (marke, zahl) in zip(balken, soll, strict=True):
            assert _e6_wort(marke) in _glatt(element) and _hat_zahl(_glatt(element), zahl), _glatt(element)
            assert f'Original: {marke}' in (element.get('title') or ''), marke
            assert element.select_one('.dk-balken') is not None, f'{marke}: ohne Balken'
        kopf = _e4_dom(e2, E6_IDEEN).select_one('.detail-kopf')
        assert _hat_zahl(_glatt(_feld(kopf, 'daten.ideen_offen', E6_IDEEN)), v['ideen_offen'])
        alt = _feld(kopf, 'daten.aelteste_idee_tage', E6_IDEEN)
        assert _hat_zahl(_glatt(alt), v['aelteste_idee_tage']), _glatt(alt)
        aelteste = max(v['ideen'], key=lambda z: z['alter_tage'])
        karte = alt if 'dk-kennzahl' in alt.get('class', []) else alt.find_parent(class_='dk-kennzahl')
        assert karte is not None and [a.get_text(strip=True) for a in
            karte.select(f'a[href="{aelteste["url"]}"]')] == [f'#{aelteste["nr"]}'], 'älteste Idee ohne Link'
    for quelle, slugs in (('tickets', (E6_TICKETS,)), ('vergessen', (E6_LISTE, E6_IDEEN))):
        with _quelle_ersetzt(e2, quelle, None):
            for slug in slugs:
                def ausgefallen(slug=slug):
                    dom = _e4_dom(e2, slug)
                    kopf = dom.select_one('.detail-kopf')
                    return dom if kopf is not None and not kopf.get('data-erzeugt') else None
                dom = bestand.warte_auf(ausgefallen, f'{slug}: Ausfall nicht übernommen')
                kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf {_glatt(kopf)[-200:]!r}'
                assert 'Bestand nicht ermittelt' in panel and 'Keine Einträge.' not in panel, f'{slug}: {panel[:200]!r}'
                assert not [b for b in kopf.select('.dk-kennzahl b') if b.get_text(strip=True).startswith('0')], slug
                assert not kopf.select('.dk-balken') and not dom.select('.dl-eintrag'), slug
                assert not re.search(r'\b0 von 0\b', _glatt(dom)), slug


def test_ideen_liste_alle_erreichbar(e2):
    """Beispiel 8, Ideen: alle Ideen der Quelle; Kurzfassung-Regel, Reihenfolge, Suche, Sammelstelle und Hinweise.

    Nächster: test_entwurf_alle_groessen_je_kennung_echt[vg_ideen] (eine Idee, Text in der alten Ansicht);
    nur neu: Liste bei 5 gekappt, falsche Vorgabe, veraltete Kurzfassung/„Rohtext“, Link #2618 oder Sichtungsregel
    verloren, leere Liste ohne „Keine Einträge.“.
    Grenze: 37 Fixture-Ideen; Lesbarkeit prüft Hans.
    """
    daten = _e6_vergessen()
    zeilen = daten['ideen']
    alle = list(range(len(zeilen)))
    alt = sorted(alle, key=lambda i: zeilen[i]['angelegt'])
    nummer = sorted(alle, key=lambda i: zeilen[i]['nr'])
    fehler = []
    with _e6_daten(e2):
        dom, eintraege = _e4_liste(e2, E6_IDEEN, len(zeilen))
        _e6_spalten(dom, ['Alter', 'Nummer', 'Titel'], E6_IDEEN)
        assert not dom.select('[id^="p-"] table'), 'alte Tabelle steht noch da'
        assert not dom.select('[id^="p-"] script'), 'Daten werden als HTML ausgeführt'
        assert 'fett' not in [b.get_text() for b in dom.select('.detail-liste b')], 'Daten werden als HTML ausgeführt'
        for i, z in enumerate(zeilen):
            e, fall = eintraege[i], f'Idee #{z["nr"]}'
            _e6_kurz_pruefen(e, z, fall)
            summary = e.select_one('summary')
            assert _glatt(summary.select_one('.dl-alter')) == _alterwort(z['alter_tage']), fall
            assert any(f'#{z["nr"]}' in a.get_text() for a in summary.select(f'a[href="{z["url"]}"]')), fall
            koerper = _koerper(e)
            text = _glatt(koerper)
            ueber = [h.get_text(strip=True) for h in koerper.select('h3')]
            assert ueber.count('Angelegt') == 1 and ueber.count('Alter') == 1, f'{fall}: {ueber}'
            _e6_zeit(z['angelegt'], text, fall)
            assert _alterwort(z['alter_tage']) in text, fall
            assert [a['href'] for a in e.select('a.dl-original')] == [z['url']], fall
        panel = dom.select_one('#p-vg_ideen')
        text = _glatt(panel)
        assert panel.select('a[href="https://github.com/Hans-Henschel/kalter-stern/issues/2618"]'), 'Link #2618 fehlt'
        for satz in (*daten['hinweise'], 'Hinweise zur Zuordnung', 'wöchentlich und ab 10 offenen Ideen sichten'):
            assert satz in text, f'{satz!r} fehlt'
        with _browser() as page:
            _e4_oeffnen(page, e2, E6_IDEEN, fehler)
            optionen = _auswahl(page, 'select.dl-reihenfolge')
            assert [w for w, _ in optionen] == ['alt', 'neu', 'nr'], optionen
            assert page.input_value('select.dl-reihenfolge') == 'alt'
            assert page.evaluate(JS_PLAETZE) == alt, 'Vorgabe: älteste zuerst'
            for wert, soll in (('neu', alt[::-1]), ('nr', nummer), ('alt', alt)):
                page.select_option('select.dl-reihenfolge', wert)
                assert page.evaluate(JS_PLAETZE) == soll, f'Reihenfolge {wert}'
            n = zeilen[7]['nr']
            _suche_pruefen(page, [(f'#{n}', [7]), ('gewächshaus', [0]), ('regalumzug', [0]), ('pumpenfassung', []),
                                  ('angelegt', [])], len(zeilen), 'Ideen', E6_IDEEN)
            assert page.evaluate('() => window.__xss') is None
    assert not fehler, fehler
    _e6_leerliste(e2, None, dict(daten, ideen=[], ideen_offen=0, aelteste_idee_tage=None), E6_IDEEN)


def test_vergessen_zaehler_mit_grund_und_luecke(e2):
    """Beispiel 8, Vielleicht vergessen: fünf Zähler mit Wort, Zahl, Grund; Lücke ist „nicht ermittelt“, nie 0.

    Nächster: test_d2_vergessen_ampelzeilen_mit_grund (Startseiten-Kachel);
    nur neu: keine Liste, fehlender Zähler oder Grund, Lücke als 0 oder beim Sortieren vorn, echte 0 verschluckt,
    Reihenfolge nach Zeichenkette oder Quellfolge, Hinweise/Messlücken weg.
    Grenze: Fixture-Daten; das Aussehen prüft Hans.
    """
    daten = _e6_vergessen()
    felder = [f for f in next(w['options']['felder'] for w in bestand.teile(bestand.config_lesen())
                              if w['options']['teil'] == 'vg_liste') if f.get('typ') != 'liste']
    zahlen = [daten[f['pfad'].removeprefix('daten.')] for f in felder]
    assert zahlen == [4, 12, 23, 0, None], f'Testaufbau: Zähler-Reihenfolge {zahlen}'
    fehler = []
    with _e6_daten(e2):
        dom, eintraege = _e4_liste(e2, E6_LISTE, 5)
        _e6_spalten(dom, ['Zahl', 'Zähler'], E6_LISTE)
        for i, (feld, zahl) in enumerate(zip(felder, zahlen, strict=True)):
            e, fall = eintraege[i], feld['titel']
            summary = e.select_one('summary')
            assert _glatt(summary.select_one('.dl-titel')) == feld['titel'], fall
            assert _glatt(summary.select_one('.dl-zahl')) == ('nicht ermittelt' if zahl is None else str(zahl)), (
                f'{fall}: {_glatt(summary)!r}')
            assert feld['grund'] in _glatt(e), f'{fall}: Grund fehlt'
        panel = dom.select_one('#p-vg_liste')
        assert 'Hinweise und Messlücken' in [h.get_text(strip=True) for h in panel.select('h3')]
        for hinweis in daten['hinweise']:
            assert hinweis in _glatt(panel), hinweis
        with _browser() as page:
            _e4_oeffnen(page, e2, E6_LISTE, fehler)
            optionen = _auswahl(page, 'select.dl-reihenfolge')
            assert [w for w, _ in optionen] == ['gross', 'klein', 'name'], optionen
            assert page.input_value('select.dl-reihenfolge') == 'gross'
            assert page.evaluate(JS_PLAETZE) == [2, 1, 0, 3, 4], 'Vorgabe: größte Zahl zuerst, Lücke hinten'
            for wert, soll in (('klein', [3, 0, 1, 2, 4]), ('name', [4, 3, 1, 2, 0]), ('gross', [2, 1, 0, 3, 4])):
                page.select_option('select.dl-reihenfolge', wert)
                assert page.evaluate(JS_PLAETZE) == soll, f'Reihenfolge {wert}'
            _suche_pruefen(page, [('geparkt', [2]), ('löschauftrag', [3]), ('alte handgriffe', [4])], 5, 'Zählern',
                           E6_LISTE)
    assert not fehler, fehler
    ohne = dict(daten)
    del ohne['alte_handgriffe']  # Feld ganz weg: dieselbe Lücke, nie 0 (ohne Schemaprüfung: älterer Datenstand)
    with _quelle_ersetzt(e2, 'vergessen', {'schema': 1, 'quelle': 'vergessen', 'zustand': 'ok', 'fehler': None,
                         'erzeugt_um': '2026-12-23T09:00:00+00:00', 'versuch_um': '2026-12-23T09:00:00+00:00',
                         'dauer_s': 0.1, 'daten': ohne}):
        bestand.warte_auf(_mit_stand(e2.url, E6_LISTE, '2026-12-23T09:00:00+00:00'), 'E6: Lücken-Stand fehlt')
        _, eintraege = _e4_liste(e2, E6_LISTE, 5)
        assert _glatt(eintraege[4].select_one('.dl-zahl')) == 'nicht ermittelt'


def _e6_werte():
    """Je Seite (Feld, Wert) aus der Fixture; welche davon die alte Seite zeigt, entscheidet der Vorher-Stand."""
    t, v = _e6_tickets(), _e6_vergessen()
    tickets = []
    for z in t['zuletzt']:
        tickets += [(k, z[k]) for k in ('nr', 'titel', 'zuletzt_aktiv', 'url', 'text') if z[k] != '']
        tickets += [('marken', m) for m in z['marken']]
        tickets += [('kommentare_hinweis', z['kommentare_hinweis'])] if 'kommentare_hinweis' in z else []
        tickets += [(f'kommentar.{k}', c[k]) for c in z['kommentare'] for k in ('zeit', 'autor', 'text')]
    hinweise = [('hinweise', h) for h in v['hinweise']]
    zaehler = hinweise + [(k, v[k]) for k in ('worker_vorschlaege', 'faellige_wiedervorlagen', 'geparkte_tickets',
                                              'aufraeum_faelle')]
    felder = next(w['options']['felder'] for w in bestand.teile(bestand.config_lesen())
                  if w['options']['teil'] == 'vg_liste')
    zaehler += [(f['pfad'], f[k]) for f in felder for k in ('titel', 'grund') if k in f]
    ideen = hinweise + [('ideen_offen', v['ideen_offen']), ('aelteste_idee_tage', v['aelteste_idee_tage']),
        ('sichtungsregel', 'wöchentlich und ab 10 offenen Ideen sichten'), ('stand', 'dokumentierter Sichtungsstand')]
    for z in v['ideen']:
        ideen += [(k, z[k]) for k in ('nr', 'titel', 'angelegt', 'alter_tage', 'url')]
    return {E6_TICKETS: tickets, E6_LISTE: zaehler, E6_IDEEN: ideen}


def _e6_steht(feld, wert, text, links):
    # E6: Marken stehen als Wort; das Original bleibt im Tooltip (Test 1 prüft es).
    return _e4_steht(wert, text, links) or (feld == 'marken' and _e6_wort(wert) in text)


def test_e6_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """Bauplan W14 Laien-Ebene „Nichts wird gelöscht“: jeder heute gezeigte Wert und Link steht noch da.

    Absicherung: darf grün sein. Nächster: test_e5_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der drei Seiten verliert beim Umbau Ticket, Text, Kommentar, Hinweis, Zähler, Grund oder Link.
    Vorher = Commit VOR_E6 auf denselben Daten. Grenze: Fixture-Daten; ob ein Wert beim richtigen Wort steht, prüfen
    die Tests davor; kleine Zahlen können zufällig anderswo stehen; Startseite prüft er nicht.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E6}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    werte, gefunden, fehlt = _e6_werte(), {}, []
    with _e6_daten(e2) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E6_SEITEN:
            vorher, links = _e4_sichtbar(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt),
                                                           f'{slug}: Vorher-Stand zeigt die Daten nicht'))
            nachher, neue_links = _e4_sichtbar(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            gezeigt = [(f, v) for f, v in werte[slug] if _e6_steht(f, v, vorher, links)]
            gefunden[slug] = len(gezeigt)
            fehlt += [f'{slug}: {f} = {v!r}' for f, v in gezeigt if not _e6_steht(f, v, nachher, neue_links)]
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links) if h.startswith('http')]
    assert gefunden[E6_TICKETS] >= 300 and gefunden[E6_LISTE] >= 12 and gefunden[E6_IDEEN] >= 100, (
        f'Testaufbau: Vorher-Stand fast leer {gefunden}')
    assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'


E6_AUSFALL = 'Bestand nicht ermittelt · Quelle ausgefallen · angezeigte Einträge vom letzten Datenstand'


def _e6_huelle(quelle, daten, erzeugt, schema=1):
    """Hülle nach einem gescheiterten Sammler-Lauf; daten None = es gab nie einen guten Lauf."""
    huelle = {'schema': schema, 'quelle': quelle, 'zustand': 'ausgefallen', 'fehler': 'Abruf gescheitert',
              'erzeugt_um': erzeugt, 'versuch_um': '2026-12-23T12:00:00+00:00', 'dauer_s': 0.1}
    if daten is not None:
        huelle['daten'] = daten
    return huelle


def test_e6_ausfall_zeigt_letzten_datenstand(e2):
    """Bauplan W14 „Nichts wird gelöscht“: nach gescheitertem Sammler-Lauf bleibt der letzte Bestand lesbar.

    Nächster: test_kopfkarten_tickets_und_ideen (nur fehlende Quelldatei);
    nur neu: Liste, Hinweise, Link #2618 oder Sichtungsregel verschwinden trotz vorhandener daten, Hinweis fehlt,
    Kopf zeigt alte Zahlen als aktuell; ohne daten oder bei ungültiger Antwort erscheinen Einträge.
    Grenze: Fixture-Hülle; den echten Sammler-Ausfall prüfen die Erzeuger-Tests.
    """
    tickets, vergessen = _e6_tickets(), _e6_vergessen()
    hinweise = vergessen['hinweise']
    faelle = (('tickets', tickets, ((E6_TICKETS, len(tickets['zuletzt']), ()),)),
              ('vergessen', vergessen, (
                  (E6_LISTE, 5, ('Hinweise und Messlücken', *hinweise)),
                  (E6_IDEEN, len(vergessen['ideen']),
                   ('Hinweise zur Zuordnung', 'wöchentlich und ab 10 offenen Ideen sichten', *hinweise)))))
    fehler = []

    def seite(slug, erzeugt):
        """Wartet auf den Stand erzeugt; None = Kopf ohne Datenstand (ungültige Antwort)."""
        def lesen():
            dom = _e4_dom(e2, slug)
            kopf = dom.select_one('.detail-kopf')
            return dom if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None
        dom = bestand.warte_auf(lesen, f'{slug}: Stand {erzeugt} nicht übernommen')
        return dom, dom.select_one('.detail-kopf'), dom.select_one('[id^="p-"]')

    for nummer, (quelle, daten, seiten) in enumerate(faelle):
        stand, ohne = f'2026-12-23T0{nummer + 1}:00:00+00:00', f'2026-12-23T0{nummer + 3}:00:00+00:00'
        with _quelle_ersetzt(e2, quelle, _e6_huelle(quelle, daten, stand)):
            for slug, anzahl, saetze in seiten:
                dom, kopf, panel = seite(slug, stand)
                text = _glatt(panel)
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf ohne Ausfall-Satz'
                assert not kopf.select('.dk-kennzahl b, .dk-balken'), f'{slug}: Kopf zeigt Zahlen'
                ist = len(dom.select('.detail-liste > details.dl-eintrag'))
                if ist != anzahl:
                    fehler.append(f'{slug}: {ist} statt {anzahl} Einträge ({text[:80]!r})')
                    continue
                assert E6_AUSFALL in text and 'Keine Einträge.' not in text, f'{slug}: {text[:200]!r}'
                fehlt = [s for s in saetze if s not in text]
                assert not fehlt, f'{slug}: fehlt {fehlt}'
                if slug == E6_IDEEN:
                    assert panel.select('a[href="https://github.com/Hans-Henschel/kalter-stern/issues/2618"]'), slug
        for inhalt, erzeugt in ((_e6_huelle(quelle, daten, stand, schema=2), None),
                                (_e6_huelle(quelle, None, ohne), ohne)):
            with _quelle_ersetzt(e2, quelle, inhalt):
                for slug, _, _ in seiten:
                    dom, kopf, panel = seite(slug, erzeugt)
                    assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf ohne Ausfall-Satz'
                    assert 'Bestand nicht ermittelt' in _glatt(panel), f'{slug}: Panel ohne Ausfall-Satz'
                    assert not dom.select('.dl-eintrag') and 'Keine Einträge.' not in _glatt(panel), slug
    assert not fehler, fehler


def test_e6_marken_verteilung_vollstaendig_und_geordnet(e2):
    """Beispiel 8: jede Marke der Quelle hat ihren Balken; Gleichstand nach dem angezeigten Wort.

    Nächster: test_kopfkarten_tickets_und_ideen (nur Marken ohne Sonderzeichen);
    nur neu: Marke mit . * | # oder Rückstrich fällt weg oder zeigt eine falsche Zahl, Gleichstand nach Rohwert.
    Grenze: Fixture-Marken; „down“ steht nur da, weil sein Wort „unten“ anders einsortiert als der Rohwert.
    """
    daten = _e6_tickets()
    daten['marken_zaehlung'] = {'down': 9, 'geparkt': 9, 'modell:gpt-6.1': 7, 'c\\d': 6, 'v1.2': 5, 'a*b': 4,
                                'x|y': 3, 'p#q': 2}
    woerter = {'down': 'unten'}
    soll = sorted(daten['marken_zaehlung'].items(), key=lambda kv: (-kv[1], woerter.get(kv[0], kv[0])))
    assert [m for m, _ in soll][:2] == ['geparkt', 'down'], 'Testaufbau: Wort und Rohwert ordnen gleich'
    with _e6_daten(e2, tickets=daten):
        kopf = _e4_dom(e2, E6_TICKETS).select_one('.detail-kopf')
        balken = {b['data-marke']: b for b in kopf.select('.dk-verteilung [data-marke]')}
        reihenfolge = [b['data-marke'] for b in kopf.select('.dk-verteilung [data-marke]')]
        fehlt = [m for m, _ in soll if m not in balken]
        erwartet = [m for m, _ in soll if m in balken]
        assert not fehlt and reihenfolge == erwartet, (
            f'Marken ohne Balken: {fehlt}; Reihenfolge {reihenfolge}, erwartet {erwartet}')
        assert len(kopf.select('.dk-verteilung [data-marke]')) == len(soll), 'Balken doppelt'
        for marke, zahl in soll:
            element, wort = balken[marke], woerter.get(marke, marke)
            text = _glatt(element)
            assert wort in text and _hat_zahl(text.replace(wort, '', 1), zahl), f'{marke}: {text!r}'
            assert f'Original: {marke}' in (element.get('title') or ''), marke
            assert element.select_one('.dk-balken') is not None, f'{marke}: ohne Balken'


def test_e6_kuerzung_steht_da(e2):
    """Beispiel 8: jeder Ticket-Eintrag sagt, wie weit der Sammler Text und Kommentare kürzt.

    Nächster: test_tickets_zuletzt_liste_alle_erreichbar (Text und Kommentare, ohne Kürzungs-Hinweis);
    nur neu: gekürzter Text sieht vollständig aus, oder der Satz nennt andere Grenzen als der Sammler.
    Grenze: prüft den Satz, nicht das Kürzen selbst.
    """
    zeilen = _e6_tickets()['zuletzt']
    with _e6_daten(e2):
        _, eintraege = _e4_liste(e2, E6_TICKETS, len(zeilen))
        for i, z in enumerate(zeilen):
            saetze = _koerper(eintraege[i]).select('p.dl-kuerzung')
            assert len(saetze) == 1, f'#{z["nr"]}: {len(saetze)} Kürzungs-Sätze (p.dl-kuerzung)'
            text = re.sub(r'(?<=\d)\.(?=\d{3}(?!\d))', '', _glatt(saetze[0]))  # 1.500 → 1500
            for grenze in (cq.TEXT_ZEICHEN, cq.KOMMENTARE, cq.KOMMENTAR_ZEICHEN):
                assert _hat_zahl(text, grenze), f'#{z["nr"]}: Grenze {grenze} fehlt in {text!r}'
            assert 'Original' in text, f'#{z["nr"]}: kein Verweis auf das Original in {text!r}'
