"""W14 E1: echter Glance-Rahmen, unveränderlicher Vorher-Stand, Fixture-Daten.

Betroffene Stellen und Abhängigkeiten: glance.yml (vier Hüllen, Hook-Zweig),
cockpit.css (nur neue Fensterklassen), cockpit.js (unveränderte mdl-Selektoren),
#5171 (öffentliche Aufrufform). Sammler/Schema/Slugs/Bereich 1/Detailseiten: leer.
vergleich_ausnahmen.json: nur bei tatsächlich gemeldeter Hook-Abweichung.
Bestehende Tests: keine Änderung nötig, sofern sie keine Hook-Umgestaltung festlegen.
"""
import copy
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import warnings
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import cockpit_quellen as cq
import pytest
import test_cockpit_seite as bestand
import yaml
from bs4 import BeautifulSoup, NavigableString
from _cockpit_probe import probedaten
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


def _ohne_glance_aussetzen():
    # Wie glance_starten: ohne Runtime vor jedem Zugriff auf die Git-Historie aussetzen.
    if not os.environ.get('KS_COCKPIT_GLANCE_EXE'):
        pytest.skip("bewusst: Echter Glance-Lauf nur mit ausdrücklich benanntem KS_COCKPIT_GLANCE_EXE (Prüfrechner ohne Glance)")


@pytest.fixture(scope='module')
def w14_render(tmp_path_factory):
    _ohne_glance_aussetzen()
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


def test_fenster_alle_arten_gleiche_felder_wie_vorher(e11):
    """Beispiel 1: je Fenster jedes heute gezeigte Feld, Satz und Link; Beispiel 16: außerhalb alles gleich.

    W14 E11 Begründung (V7): die DOM-Gleichheit gegen den Stand vor E1 ist mit dem gewollten Umbau aller Arten
    unerfüllbar; ersetzt durch Feld-für-Feld gegen den Stand vor E11, Hook weiter strukturgleich; Bereich 7 ohne Fenster (#5171).
    Nächster: test_echte_glance_templates_escape_kommentare_und_fenster; nur neu: verlorenes Feld/Link/Kommentar.
    """
    for slug in ('uebersicht', 'mein-dashboard'):
        neu, alt = e11.dom(slug), e11.dom(slug, alt=True)
        nachher, vorher = _e11_fenster(neu), _e11_fenster(alt)
        assert len(vorher) == 33 and vorher.keys() == nachher.keys(), set(vorher) ^ set(nachher)
        maengel = []
        for ident, f in vorher.items():
            n = nachher[ident]
            if not ident.startswith('m-t'):
                maengel += _e11_verlust(ident, f, n)
                continue
            ist = _e11_text(n)
            maengel += _e11_rahmen_verlust(ident, f, n)
            nr = int(ident[3:])
            t = next(x for x in e11.basis['tickets']['zuletzt'] if x['nr'] == nr)
            roh = [x['text'] for x in [t, *t['kommentare']] if x['text']]
            texte = [p.text for p in n.select('p.txt')]
            maengel += [f'{ident}: Rohtext fehlt {x[:40]!r}' for x in roh if x not in texte]
            for x in [t['zuletzt_aktiv'], *t['marken'], *(k['zeit'] for k in t['kommentare'])]:
                if x not in ist and not n.find(title=f'Original: {x}'):
                    maengel.append(f'{ident}: {x!r} verloren')
            if [(li['data-kid'], li['data-zeit']) for li in f.select('li[data-kid]')] != [
                    (li['data-kid'], li['data-zeit']) for li in n.select('li[data-kid]')]:
                maengel.append(f'{ident}: Kommentar-Zeilen geändert')
            for k in t['kommentare']:
                li = n.select_one(f'li[data-kid="{k["id"]}"]')
                if li is None or k['autor'] not in _e11_text(li):
                    maengel.append(f'{ident}: Autor von {k["id"]} verloren')
            for satz in [*(x.get_text() for x in f.select('.nolese')),
                         *(x.get_text() for x in f.select('ul.coms > li:not([data-kid])'))]:
                if ' '.join(satz.split()) not in ist:
                    maengel.append(f'{ident}: Satz verloren {satz!r}')
        assert not maengel, f'{slug}: {len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])
        sieben = [k for k in neu.select('.mdl') if k['id'] not in nachher]
        alt_sieben = [k for k in alt.select('.mdl') if k['id'] not in vorher]
        # #5171 (aa0201cb21): die acht Fenster in Bereich 7 sind jetzt Detailseiten; genau diese entfallen.
        assert sorted(k['id'] for k in alt_sieben) == sorted(f'm-{t}' for t in ETAPPEN['W13E6']) and not sieben, 'Bereich 7'
        # #5171: die Öffner dieser acht Fenster zeigen auf die Detailseite; sonst bleibt alles gleich.
        for t in ETAPPEN['W13E6']:
            for link in alt.select(f'a[href="#m-{t}"]'):
                link['href'] = f'/{t}-detail'
        for weg, bleibt in E13_WEG.items():  # W14 E13 (Seitenbestand): vier Link-Ziele.
            for link in alt.select(f'a[href="/{weg}-detail"]'):
                link['href'] = f'/{bleibt}-detail'
        assert _e11_ohne_fenster(neu) == _e11_ohne_fenster(alt), f'{slug}: außerhalb der Fenster geändert'


def _e11_rahmen_verlust(ident, f, n):
    """Links (href, target, rel) bleiben, keine neuen Ziele, der alte Titel steht noch im Fenster."""
    maengel = []
    fehlt = _e11_links(f) - _e11_links(n)
    fremd = {x[0] for x in _e11_links(n)} - {x[0] for x in _e11_links(f)}
    if fehlt or fremd:
        maengel.append(f'{ident}: Links fehlen {fehlt} / neu {fremd}')
    if _e11_text(f.select_one('h3')) not in _e11_text(n):
        maengel.append(f'{ident}: Titel verloren')
    return maengel


E11_LF0_SATZ = ('die Links führen zu den jeweiligen Fenstern.', 'die Links führen zu den jeweiligen Seiten und Fenstern.')


def _e11_verlust(ident, f, n):
    """Was Fenster f (vorher, kein Ticket) zeigt und Fenster n (nachher) nicht mehr."""
    if ident.startswith('m-h-'):
        return [] if _struktur(n) == _struktur(f) else [f'{ident}: Hook-Fenster nicht mehr strukturgleich']
    maengel, ist = _e11_rahmen_verlust(ident, f, n), _e11_text(n)
    if ident.startswith('m-lf'):
        # #5171 (aa0201cb21) hat genau diesen Satz im Fenster lf0 umformuliert; verlangt wird der neue Wortlaut.
        alt_satz, neu_satz = E11_LF0_SATZ if ident == 'm-lf0' else ('', '')
        for knoten in f.select('.mdl-body p, .mdl-body li, .mdl-body dt, .mdl-body dd, .mdl-body .nolese, '
                               '.mdl-body .pill, .mdl-body div.ds'):
            soll = _e11_text(knoten).replace(alt_satz, neu_satz)
            if soll not in ist:
                maengel.append(f'{ident}: verloren {soll!r}')
        return maengel
    paare, werte = _e11_paare(n), _e11_paare(f)
    if not werte:
        maengel.append(f'{ident}: Testaufbau, vorher ohne Felder')
    for titel, wert in werte.items():
        ziel = paare.get(titel)
        if ziel is None:
            maengel.append(f'{ident}: Feld „{titel}“ fehlt')
        elif wert.select('span.pill') and not wert.get('title'):
            for x in wert.select('span'):
                roh = x.get('title', '').removeprefix('Original: ') or x.get_text()
                if not _e11_wert_erhalten(ziel, roh) and roh not in _e11_text(ziel):
                    maengel.append(f'{ident} „{titel}“: {roh!r} verloren')
        elif _glatt(wert):
            roh = _glatt(wert)
            if not _e11_wert_erhalten(ziel, roh) and not (wert.find('a') is not None and ziel.find('a') is not None):
                maengel.append(f'{ident} „{titel}“: {_glatt(ziel)!r} statt {roh!r}')
    return maengel


def _e11_kacheln_ohne_fenster(kacheln):
    """Kachel-HTML ohne Fenster (für den zeichengenauen Vergleich) und die Fenster je Kennung."""
    reste, fenster = [], {}
    for kachel in kacheln:
        dom = _dom(kachel)
        for knoten in dom.select('.mdl'):
            fenster[knoten['id']] = knoten.extract()
        reste.append(re.sub(r'>\s+<', '><', str(dom)))
    return reste, fenster


def _e13_alte_links(html):
    """W14 E13 (Seitenbestand): nur im Vorher-Stand die vier Link-Ziele auf die bleibende Seite umschreiben."""
    for weg, bleibt in E13_WEG.items():
        html = html.replace(f'href="/{weg}-detail"', f'href="/{bleibt}-detail"')
    return html


def _mit_review_spalte(vorher):
    # #5536: nur die gewollte Review-Spalte in der alten Vorlage ergänzen; alle Vergleiche bleiben vollständig.
    muster = r'(?m)^ *options: &o_mo_matrix .*?rollen_satz: \[(.*?)\]'
    heute = re.findall(muster, (ECHTE_VORLAGE / 'glance.yml').read_text(encoding='utf-8'))
    assert len(heute) == 1, 'mo_matrix: heutiger rollen_satz fehlt oder steht mehrfach'
    review = [eintrag for eintrag in re.findall(r'\{[^{}]+\}', heute[0])
              if yaml.safe_load(eintrag)['name'] == 'code-review']
    assert len(review) == 1, 'mo_matrix: Review-Spalte fehlt oder steht mehrfach'
    assert yaml.safe_load(review[0])['titel'] == 'Rev.', 'mo_matrix: Review-Titel geändert'
    alt = list(re.finditer(muster, vorher))
    assert len(alt) == 1, 'mo_matrix: alter rollen_satz fehlt oder steht mehrfach'
    rollen = yaml.safe_load('[' + alt[0].group(1) + ']')
    assert not any(r['name'] == 'code-review' for r in rollen), 'mo_matrix: Vorher-Stand enthält bereits Review'
    ende = alt[0].end(1)
    return vorher[:ende] + ', ' + review[0] + vorher[ende:]


def _e11_startseite_vergleichen(namen, neu, alt, ohne_titel=False):
    """W14 E11 Begründung (V7): die Fenster in den Kacheln ändern sich gewollt (Beispiel 16). Außerhalb der Fenster
    bleibt der Vergleich zeichengenau, im Fenster gilt „kein Feld fehlt“ (Beispiel 1) statt Zeichengleichheit."""
    alt = [_e13_alte_links(k) for k in alt]  # W14 E13 (Seitenbestand)
    (neu_rest, neu_f), (alt_rest, alt_f) = _e11_kacheln_ohne_fenster(neu), _e11_kacheln_ohne_fenster(alt)
    if ohne_titel:
        neu_rest, alt_rest = ([re.sub(r'\stitle="[^"]*"', '', k) for k in rest] for rest in (neu_rest, alt_rest))
    anders = [k for k, n, a in zip(namen, neu_rest, alt_rest, strict=True) if n != a]
    assert not anders, f'Startseiten-Kacheln geändert: {anders}'
    assert neu_f.keys() == alt_f.keys(), f'Fenster geändert: {set(neu_f) ^ set(alt_f)}'
    maengel = [m for ident, f in alt_f.items() for m in _e11_verlust(ident, f, neu_f[ident])]
    assert not maengel, f'Fenster der Startseite: {len(maengel)} Mängel: {maengel[:20]}'


def _e11_ohne_fenster(dom):
    kopie = _dom(str(dom))
    for knoten in kopie.select('.mdl'):
        knoten.decompose()
    # Beispiel 16 erlaubt genau den Meldungs-Tooltip (E7, Beispiel 11).
    for zelle in kopie.select('[data-w12-meldungen] td[title]'):
        zelle['title'] = zelle['title'].removeprefix('Original: ')
    return _struktur(kopie)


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
# W14 E13 (Seitenbestand): je Seitenpaar eine Seite, die entfallene fällt aus der Erwartung.
E2_SEITEN = ('hg_tab-detail',)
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
    return [p['slug'] for p in bestand.config_lesen()['pages'] if p['slug'].endswith('-detail')]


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
    # W13 E6: acht Detailseiten in Bereich 7 kommen dazu (37 + 8); W14 E13: vier doppelte entfallen; B6: +1 rb_bot.
    assert len(slugs) == 42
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
        # W14 E13 (Seitenbestand): vier Kachel-Links zeigen auf die bleibende Seite.
        assert bestand.kachel_html(neu, ident) == _e13_alte_links(bestand.kachel_html(basis, ident)), ident


ETAPPEN = {  # Bauplan „Die Seiten je Etappe“ und E4 bis E10; 2 + 4 + 3 + 3 + 4 + 5 + 4 + 12 = 37
    # W14 E13 (Seitenbestand): w_kpi, h_kpi, wv_kpi, hp_kpi haben keine Detailseite mehr.
    'E2': ['hg_tab'],
    'E4': ['w_tab', 'wv_tab'],
    'E5': ['hz_prot', 'ht_tafel'],
    'E6': ['ti_zuletzt', 'vg_liste', 'vg_ideen'],
    'E7': ['ro_tab', 'ro_meld', 'ro_alle', 'gl_tab'],
    'E8': ['te_mut', 'te_quar', 'te_ci', 'sy_dienste', 'sy_kenn'],
    'E9': ['ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste'],
    'E10': ['hz_halt', 'hz_alter', 'wv_art', 'ro_faelle', 'mo_prog', 'mo_konto', 'mo_hinweis', 'gl_aus',
            'sy_top5', 'ho_ev', 'ti_marken', 'ti_notw'],
    # W13 E6: Bereich 7 (#5171), Aufbau prueft test_cockpit_seite::test_e6_*.
    'W13E6': ['rk_zahlt', 'rk_voll', 'rk_bringt', 'ke_woche', 'ke_modelle', 'ke_nein', 'ke_merge', 'ke_runden'],
    # SYS-REVIEWBOT-01 B6: Review-Bot-Detailseite in Bereich 2.
    'B6': ['rb_bot'],
}


def test_seitenbestand_je_etappe_genau_einmal():
    """W14-A6: jede der 37 Detailseiten steht in genau einer Etappe.

    Absicherung: darf grün sein. Nächster: test_konfiguration_12_bereiche_60_teile_und_zweite_seite
    (zählt Kacheln, keine Seiten je Etappe);
    nur neu: eine Seite fehlt in der Etappen-Zuordnung, steht in zwei Etappen oder ist unbekannt.
    """
    zuordnung = [f'{teil}-detail' for teile in ETAPPEN.values() for teil in teile]
    ist = _alle_slugs()
    # W13 E6: acht Detailseiten in Bereich 7 kommen dazu (37 + 8); W14 E13: vier doppelte entfallen; B6: +1 rb_bot.
    assert len(ist) == 42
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

            def menue_e13(html):
                # W14 E13 (Seitenbestand, Titel): vier Einträge entfallen; drei bleibende Seiten und sy_top5 heißen neu.
                for weg in E13_WEG:
                    html, anzahl = re.subn(rf'<a href="/{weg}-detail"[^>]*>[^<]*</a>', '', html)
                    assert anzahl >= 1, f'{slug}: Vorher-Stand ohne Eintrag {weg}'
                for bleibt, titel in {**E13_TITEL, 'sy_top5': 'CPU- und RAM-Gruppen'}.items():
                    html = re.sub(rf'(<a href="/{bleibt}-detail"[^>]*>)[^<]*(</a>)', rf'\g<1>{titel}\g<2>', html)
                return html
            vorher = _abzug(menue_e13(ohne_bereich7(bestand.warte_auf(
                _mit_stand(alt_url, slug, erzeugt), f'{slug}: Vorher-Stand zeigt die Daten nicht'))))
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
    # W14 E13 (Seitenbestand): h_kpi-detail entfallen, dieselben vier Stände laufen über hg_tab-detail.
    for stand, slug, nummer in (('live', 'hg_tab-detail', 1), ('1500', 'hg_tab-detail', 2),
                                ('247', 'hg_tab-detail', 3), ('322', 'hg_tab-detail', 1)):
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
            if slug == 'hz_alter-detail':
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

    for slug in ('hz_alter-detail', 'hg_tab-detail'):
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
# W14 E13 (Seitenbestand): je Seitenpaar eine Seite, die entfallene fällt aus der Erwartung.
E4_WARTENDE = ('w_tab-detail',)
E4_WIEDERVORLAGEN = ('wv_tab-detail',)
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
# W14 E13 (Seitenbestand): je Seitenpaar eine Seite, die entfallene fällt aus der Erwartung.
E5_PROTOKOLLE = ('hz_prot-detail',)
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
    # W14 E13 (Seitenbestand): hp_kpi-detail entfallen.
    assert gefunden['hz_prot-detail'] >= 247 * 4 and (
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
    # W14 E13 (Wörter): die Ticket-Liste zeigt dieselben Wörter wie ti_marken-detail.
    return {'laeuft': 'läuft', 'wartet-auf-hans': 'wartet auf Dich',
            'notwendigkeit:muss': 'Notwendigkeit: muss'}.get(marke, marke)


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
    Grenze: Fixture-Marken; „idee“ steht nur da, weil sein Wort „Idee“ anders einsortiert als der Rohwert.
    """
    daten = _e6_tickets()
    # W14 E13 (Wörter): Balken nutzen die Marken-Wörter; „down“ ist keine Marke und bliebe roh.
    daten['marken_zaehlung'] = {'idee': 9, 'geparkt': 9, 'modell:gpt-6.1': 7, 'c\\d': 6, 'v1.2': 5, 'a*b': 4,
                                'x|y': 3, 'p#q': 2}
    woerter = {'idee': 'Idee'}
    soll = sorted(daten['marken_zaehlung'].items(), key=lambda kv: (-kv[1], woerter.get(kv[0], kv[0])))
    assert [m for m, _ in soll][:2] == ['idee', 'geparkt'], 'Testaufbau: Wort und Rohwert ordnen gleich'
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

# W14 E7: Routinen und Graph-Läufe (Test und Bauer halten sich daran)
#   Seiten       ro_tab-detail, ro_meld-detail, ro_alle-detail, gl_tab-detail; jede: .detail-kopf und .detail-liste.
#                Neue Optionen stehen als eigener Anker nur an den vier Detailseiten: o_ro_tab, o_ro_meld, o_ro_alle,
#                o_gl_tab und die Startseiten-Kacheln bleiben unverändert (die Probe-Seite gl_tab-detail erbt o_gl_tab).
#   Sammler      daten.faelle_gleich: true|false|null, Regel wie im Bauplan, je Aktualisierung neu; Schema
#                nullable(bool), bei alten Hüllen ohne Feld gültig (additiv, Muster halt_wort in schema_pruefen).
#                daten.gruppen.faelle: [{nr: <routine>, titel: <routine>, anzahl, pos: erster Platz in faelle,
#                eintraege: [Plätze in faelle, Quellfolge]}], im Schema optional. Keine Zeilenschleife in einer
#                Zeilenschleife.
#   Liste        flach wie E6 (ro_tab, ro_alle, gl_tab): details.dl-eintrag[data-pos=Platz in der Quellreihe];
#                Zähler „<sichtbar> von <alle> <Wort>“; Vorgabe-Reihenfolge steht beim Laden; fehlende Werte in beiden
#                Richtungen hinten; Suche, Reihenfolge, Auswahl ändern nur die Ansicht. Auswahlen wie E5:
#                select.dl-filter[data-auswahl="<id>"][aria-label="<Wort>"], value '' = „alle …“, value = Rohwert.
#   Wörter       Kürzel (status, zustand, stand, art, eingeschraenkt) als Wort aus define "wort"; keine zweite
#                Wortliste, kein Zusatz in "wort" (sonst ändert sich die Startseite). Element mit title, der
#                „Original: <roh>“ enthält, auch wenn Wort und Rohwert gleich sind.
#   Zeit         TT.MM.JJJJ HH:MM in Ortszeit, nie ISO (in der summary reicht TT.MM.(JJJJ) HH:MM).
#   Leer         leeres Feld „Quelle liefert dazu nichts“, leere Liste „Keine Einträge.“; nie None/null/<nil>.
#   Ausfall      wie „W14 E6“: Kopf „Bestand nicht ermittelt“, keine 0, keine Balken. Liegt trotz zustand ungleich ok ein
#                letzter Datenstand in daten, bleibt die Liste mit dem vorhandenen Hinweis stehen; nur ohne daten oder
#                bei ungültiger Antwort „Bestand nicht ermittelt“ auch im Panel und keine Einträge.
#   Ausfall ro_meld  mit daten bleiben auch Meldungen ohne Fall, die vier Termine und alle Fälle; Hinweis wie E6.
#   Sonderzeichen    Namen und Rohwerte mit . | # * \ sind Daten, nie Pfad oder Muster: Gruppe, Liste, Auswahl und
#                    Verteilung führen jeden für sich mit seiner Zahl.
#   ro_meld      Reihenfolge im Panel: Meldungen ohne Fall, Termine, Fälle.
#     Meldungen  .rm-meldungen > details.rm-meldung je handlungsbedarf-Eintrag mit art != fall (auch doppelte, jede
#                Art); summary .rm-art (Wort, title „Original: <art>“), darin oder aufgeklappt der ganze Text.
#                Kein .dl-eintrag: der Zähler zählt nur Fälle.
#     Termine    section.rm-termin[data-liste="ausgeblieben|nachgeholt|verspaetet_offen|laeuft"], alle vier auch
#                leer („Keine Einträge.“), h3 „Ausgeblieben“, „Nachgeholt“, „Verspätet, nicht bestätigt“, „Läuft“;
#                darin jeder Text der Quellliste.
#     Fälle      .detail-liste mit jedem Eintrag aus daten.faelle genau einmal (data-pos = Platz in faelle), auch
#                ohne daten.gruppen (dann flach). .dl-spalten „Seit“, „Routine“, „Text“; summary: .dl-alter (Zeit),
#                Routine, Text; aufgeklappt der ganze Text und die Zeit. Suche: Routine und Text. Reihenfolge alt
#                („Älteste zuerst“, Vorgabe), neu („Neueste zuerst“), routine („Routine“, Text). Auswahl
#                data-auswahl="routine". Zähler „… Fällen“.
#     true       gruppiert: details.dl-gruppe[data-nr=<routine>][data-anzahl] je Routine, Kopf mit Name und
#                „<n> Fall/Fälle“ (nie „Titel nicht abrufbar“); button.dl-ansicht „Nach Routine“ /
#                „Alle nach Alter“ (data-ansicht ticket|alter wie bei den Handgriffen). Kein .rm-hinweis, kein
#                .rm-handlung; die handlungsbedarf-Fallzeilen stehen nicht noch einmal da.
#     sonst      false, null, Feld fehlt: .rm-hinweis mit E7_HINWEIS und zusätzlich .rm-handlung mit je einem
#                .rm-fall (ganzer Text) pro handlungsbedarf-Eintrag mit art=fall.
#   ro_tab       reihe daten.routinen. .dl-spalten „Routine“, „Status“, „Letzter Lauf“, „Eingeschränkt“. summary:
#                .dl-titel, .dl-status, .dl-zeit, .dl-eingeschraenkt. Aufgeklappt wie heute je Routine:
#                „Letzte Meldung: <art> · Exit <exit>“, „Fälle: <n>“, die Fälligkeits-Texte, die den Namen nennen
#                (sonst „Quelle fehlt: Fällig seit (kein offener Fälligkeitseintrag)“), alle Fälle der Routine (Text,
#                Zeit) und ihre Meldungen ohne Fall. Reihenfolge name („Nach Routine“, Vorgabe), neu, alt (nach
#                letzter_lauf). Suche: Routine, Status-Wort und -Rohwert.
#   ro_alle      reihe daten.alle_routinen. summary mindestens .dl-titel (name), .dl-status (zustand). Im Eintrag
#                welt, name, takt, bot, zustand, ergebnis, naechster_lauf, letzter_lauf, dauer_ms (als „<n> s“ wie
#                heute), grund. Reihenfolge name (Vorgabe), letzter (neuester zuerst), naechster (frühester zuerst),
#                dauer (längste zuerst). Auswahlen data-auswahl="zustand" (Text = Wort) und "welt". Zähler
#                „… Routinen“. Suche mindestens Name, Zustand-Wort, Grund.
#   gl_tab       reihe daten.laeufe. .dl-spalten „Welle“, „Ticket“, „Stand“, „Jüngster Start“. summary: .dl-titel
#                (welle), „#<ticket>“, .dl-status (stand), .dl-zeit. Aufgeklappt Beleg (text) und h3 „Quittungen“.
#                Reihenfolge neu (Vorgabe, wie heute), alt, ticket (aufsteigend). Auswahl data-auswahl="stand".
#                Zähler „… Läufen“. Suche: Welle, Ticket, Beleg.
#   Kopfkarten   je Zahl ein Element [data-feld] mit Wort und Zahl.
#     ro_tab, ro_meld   daten.gesamt_ampel (rot/gelb/grün), daten.faelle (Anzahl), daten.handlungsbedarf (nur
#                art != fall), daten.ausgeblieben, daten.verspaetet_offen, daten.laeuft (je Anzahl).
#     ro_alle    .dk-verteilung je Zustand [data-zustand="<roh>"] mit Wort, Zahl, title „Original: <roh>“;
#                daten.nachholen_7d.<puenktlich|nachgeholt|uebersprungen|fehlgeschlagen|nicht_messbar>;
#                nachholen_7d null: „nicht ermittelt“, keine 0.
#     gl_tab     daten.laeufe (Anzahl), daten.quittungen, daten.worktrees; .dk-verteilung je Stand
#                [data-stand="<roh>"] mit Wort, Zahl, title „Original: <roh>“ und .dk-balken.
#   Startseite   nur title der Meldungs-Zellen: jede td in table[data-w12-meldungen] beginnt nach cockpit.js mit
#                „Original: “ (art-Zelle „Original: <art>“, sonst der Meldungstext).
#   Nachtrag     .rm-meldung bleibt beim Neuladen offen oder zu, auch bei gleichem Wortlaut (art, Text, wievielte).
#                seit ohne RFC3339: Originaltext auf ro_tab und ro_meld. gl_tab ohne Ticket: E7_LEER als Text,
#                kein Link. pruefen_e15.ro_alle_zeilen liefert die Zeilen in Quellfolge (data-pos), nicht wie sortiert.
#   Nachtrag 2   Offen bleibt nach Inhalt, nicht Platz: Meldung (art, Text, wievielte), Fall (Routine, Text, seit,
#                wievielte), sonst Routine, id oder Welle; wechselnde Felder (Status, Lauf, Grund, Beleg) zählen nicht.
#                ro_alle-Dauer gerundet wie die Startseite (900 → 1 s). faelle_gleich rechnet in zeitplan.zeitzone.
# ===========================================================================
#   Merken       gl_tab trennt Läufe gleicher Welle (Arbeitsordner oder Vorkommen), trotz neuem Stand/Beleg;
#                Meldungen ohne Fall ohne laufende „seit N min“ wiedererkennen, andere Startzeit bleibt eigene.
#   ro_tab       faelle_gleich nicht true: Fall-Meldungen aus handlungsbedarf zusätzlich bei ihrer Routine.
E7_SEITEN = ('ro_tab-detail', 'ro_meld-detail', 'ro_alle-detail', 'gl_tab-detail')
E7_TAB, E7_MELD, E7_ALLE, E7_GRAPH = E7_SEITEN
VOR_E7 = VOR_E6  # liegt auf main; die vier Seiten sind dort wie vor E7
E7_HINWEIS = 'Die beiden Listen weichen ab oder sind nicht prüfbar, beide stehen hier.'
E7_LEER = 'Quelle liefert dazu nichts'
E7_XSS = '<script>window.__xss = 7</script> & <b>fett</b>'
E7_FEHLT = object()  # faelle_gleich ganz weglassen (alte Hülle)
E7_TERMINE = (('ausgeblieben', 'Ausgeblieben'), ('nachgeholt', 'Nachgeholt'),
              ('verspaetet_offen', 'Verspätet, nicht bestätigt'), ('laeuft', 'Läuft'))


def _e7_wort(roh, meld=False):
    """Wörter aus define "wort" der Vorlage (nur die in der Fixture vorkommenden)."""
    if ' · letzter Lauf ' in roh:
        art, exitteil = roh.split(' · ')[-2:]
        return f'{ {"fehler": "Fehler", "bericht": "ok"}[art]} · {exitteil}'
    # E11c: gewollte Wort-Änderung nur auf ro_meld-detail (meld); ro_tab führt dieselben Rohwerte unverändert.
    if meld and roh in ('eingeschraenkt', 'kein_ergebnis'):
        return {'eingeschraenkt': 'Eingeschränkt', 'kein_ergebnis': 'Kein Ergebnis'}[roh]
    # W14 E13 (Wörter): ohne_ende_ungeprueft steht auf gl_tab-detail als Wort.
    return {'ohne_ende_ungeprueft': 'ohne Ende, ungeprüft',
            'laeuft': 'läuft', 'fehler': 'Fehler', 'kein_termin_im_fenster': 'kein Termin',
            'nicht_messbar': 'nicht messbar', 'true': 'ja', 'false': 'nein'}.get(roh, roh)


def _e7_berlin(iso):
    utc = bestand.datetime.fromisoformat(iso.replace('Z', '+00:00'))
    return f'{utc.astimezone(ZoneInfo("Europe/Berlin")):%Y-%m-%d %H:%M}'


def _e7_fallzeile(fall):
    return f'{fall["routine"]} · {fall["text"]} · seit {_e7_berlin(fall["seit"])}'


def _e7_faelle():
    """41 Fälle an 4 Routinen, Quellfolge nicht nach Zeit; Plätze 5 und 14 sind derselbe Fall zweimal."""
    namen = ['deadcode'] * 17 + ['pakete'] * 12 + ['vorschlaege'] * 9 + ['wackler'] * 3
    faelle = []
    for i in range(41):
        zeit = bestand.datetime(2026, 11, 1, 6, 7) + timedelta(hours=13 * ((i * 7) % 41))
        faelle.append({'routine': namen[(i * 3) % 41], 'seit': zeit.isoformat() + '+00:00',
                       'text': f'nr: {i} · grund: name-in-tests · detail: scripts/modul_{i:02d}.py::funktion'})
    faelle[14] = dict(faelle[5])  # beide deadcode: die Zahl je Routine bleibt
    faelle[8]['text'] = f'hinweis: {E7_XSS}'
    faelle[9]['text'] = 'hinweis: offen · seit gestern unverändert'
    faelle[10]['seit'] = '2026-10-01T22:00:00+00:00'  # Sommerzeit, Tageswechsel
    return faelle


def _e7_gruppen(faelle):
    plaetze = {}
    for i, fall in enumerate(faelle):
        plaetze.setdefault(fall['routine'], []).append(i)
    return [{'nr': r, 'titel': r, 'anzahl': len(p), 'pos': p[0], 'eintraege': p} for r, p in plaetze.items()]


def _e7_routinen(gleich=True):
    faelle = _e7_faelle()
    ohne = [('fehler', 'pakete · FEHLER · Absturz beim Prüfen'),
            ('kein_ergebnis', 'wackler · gestartet, kein Ergebnis · Start 2026-12-23 05:00 · seit 90 min ohne Zeile'),
            ('eingeschraenkt', 'vorschlaege · EINGESCHRÄNKT · teilweise: Quelle fehlt'),
            ('eingeschraenkt', 'vorschlaege · EINGESCHRÄNKT · teilweise: Quelle fehlt'),
            ('bericht', f'schlange · Bericht {E7_XSS} liegt vor'),
            ('eingeschraenkt', 'systemzustand · EINGESCHRÄNKT · Sensor: stumm'),
            ('eingeschraenkt', 'neuerungen · EINGESCHRÄNKT · Netz: weg')]
    ohne = [{'art': a, 'text': t} for a, t in ohne]
    zeilen = [{'art': 'fall', 'text': _e7_fallzeile(f)} for f in faelle]
    handlung = [ohne[0], *zeilen[:2], ohne[1], *zeilen[2:], *ohne[2:]]
    stamm = [  # routine, status-art, exit, letzter_lauf, art, eingeschraenkt
        ('wackler', None, None, None, None, False),
        ('deadcode', 'bericht', 0, '2026-12-20T04:01:08+00:00', 'bericht', False),
        ('vorschlaege', 'eingeschränkt laut Ablage', 0, '2026-12-18T10:00:00+00:00', 'eingeschraenkt', True),
        ('pakete', 'fehler', 1, '2026-12-22T03:00:00+00:00', 'fehler', False),
        ('schlange', 'bericht', 0, '2026-12-21T23:30:00+00:00', 'bericht', False),
        ('systemzustand', 'bericht', 0, '2026-12-17T01:00:00+00:00', 'bericht', False),
        ('prueftermin', 'bericht', 0, '2026-12-23T02:00:00+00:00', 'bericht', False),
        ('neuerungen', 'bericht', 0, '2026-12-19T07:45:00+00:00', 'bericht', False),
    ]
    routinen = []
    for name, status, code, lauf, art, ein in stamm:
        if status in ('bericht', 'fehler'):
            status = f'{name} · letzter Lauf 2026-12-20 05:01 · {status} · Exit {code}'
        routinen.append({'routine': name, 'status': status or 'noch nie gelaufen', 'letzter_lauf': lauf,
                         'art': art, 'exit': code, 'eingeschraenkt': ein})
    alle = []
    for i, (welt, name, zustand, dauer, naechster, letzter) in enumerate([
            ('orca', 'KS-mike', 'gelungen', 4000, 3, 9), ('orca', 'KS-alfa', 'kein_termin_im_fenster', None, 8, None),
            ('windows', 'KS-kilo', 'fehlgeschlagen', 91000, None, 2), ('github', 'KS-bravo', 'gelungen', 12000, 1, 7),
            ('dienst', 'KS-lima', 'laeuft', None, None, 11), ('claude-desktop', 'KS-echo', 'nicht_messbar', None, 6, 1),
            ('windows', 'KS-india', 'unbekannte Aufgabe', 7000, 4, 5), ('orca', 'KS-delta', 'gelungen', 30000, 2, 8),
            ('dienst', 'KS-golf', 'nur Inventar', None, None, None), ('github', 'KS-juliett', 'gelungen', 2000, 9, 3),
            ('orca', 'KS-hotel', 'laeuft', 500000, 5, 10), ('windows', 'KS-foxtrot', 'gelungen', 1000, 7, 4)]):
        def tag(n):
            return None if n is None else f'2026-12-{n + 10:02d}T{n:02d}:05:00+00:00'
        alle.append({'id': f'{welt}:{name}', 'welt': welt, 'name': name, 'takt': None if i % 3 == 0 else f'takt-{i}',
            'bot': None if i % 4 == 0 else f'bot-{i}', 'zustand': zustand,
            'ergebnis': ('unbekannt' if i else 'gelungen') if welt == 'orca' else None,
            'naechster_lauf': tag(naechster), 'letzter_lauf': tag(letzter), 'dauer_ms': dauer,
            'grund': (None if welt == 'orca' and i != 1 else None if zustand == 'nur Inventar' else f'Anlass {i} belegt'),
            'ticket': None, 'kosten_usd_7d': None})
    daten = {'gesamt_ampel': 'rot', 'anzahl_routinen': len(routinen), 'handlungsbedarf': handlung,
        'ausgeblieben': ['pakete · Termin 2026-12-22 05:00 ausgeblieben', 'neuerungen · Termin 2026-12-21 ausgeblieben'],
        'verspaetet_offen': [f'schlange · verspätet seit Tag {n}' for n in (1, 2, 3)],
        'nachgeholt': ['deadcode · Termin 2026-12-20 nachgeholt, Erfolg belegt'],
        'laeuft': [f'prueftermin · läuft seit Start {n}' for n in (1, 2, 3, 4)],
        'routinen': routinen, 'faelle': faelle, 'gruppen': {'faelle': _e7_gruppen(faelle)},
        'orca_erreichbar': True, 'orca_grund': None, 'alle_routinen': alle,
        'nachholen_7d': {'puenktlich': 31, 'nachgeholt': 2, 'uebersprungen': 13, 'fehlgeschlagen': 5,
                         'nicht_messbar': 8},
        'drift': [f'{r["name"]} · {r["zustand"]}' for r in alle
                  if r['welt'] != 'orca' and r['zustand'] in ('unbekannte Aufgabe', 'fehlt', 'angekündigt, fehlt')]}
    if gleich is not E7_FEHLT:
        daten['faelle_gleich'] = gleich
    return daten


def _e7_graph():
    """30 Läufe; Gesamtzahlen absichtlich nicht aus den Zeilen ableitbar."""
    staende = ['beendet'] * 14 + ['laeuft'] * 7 + ['fehler'] * 5 + ['wartet_am_halt'] * 3 + ['ohne_ende_ungeprueft']
    laeufe = []
    for i in range(30):
        zeit = bestand.datetime(2026, 12, 1, 8, 3) + timedelta(hours=11 * ((i * 7) % 30))
        nr = None if i % 9 == 4 else 5000 + (i * 11) % 30
        laeufe.append({'welle': f'ticket-{5100 + i}', 'quittungen': 60 + i, 'juengster_start': zeit.isoformat() + '+00:00',
            'stand': staende[(i * 13) % 30], 'text': f'D:/arbeit/{5100 + i}: Beleg Nummer {i:02d} liegt vor', 'ticket': nr})
    laeufe[3]['text'] = f'Beleg {E7_XSS}'
    return {'worktrees': 57, 'quittungen': 913, 'laeufe': laeufe}


@contextmanager
def _e7_daten(e2, routinen=None, graph=None):
    """Schreibt routinen.json und graph.json in den vorhandenen E2-Glance, wartet je Seite und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in (('routinen', _e7_routinen() if routinen is None else routinen),
                              ('graph', _e7_graph() if graph is None else graph)):
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            bestand.ce.schema_pruefen(quelle, daten)
            huelle.update(daten=daten, erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in E7_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E7: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e7_zeit(iso, text, fall):
    ort = _ortszeit(iso)
    assert re.search(rf'{ort:%d}\.{ort:%m}\.(?:{ort:%Y})?,? {ort:%H}:{ort:%M}', text), f'{fall}: Zeit {iso} in {text!r}'
    assert iso not in text, f'{fall}: ISO-Zeit sichtbar'


def _e7_original(eintrag, selektor, roh, fall, meld=False):
    """Wort aus define "wort", Rohwert im title des Wort-Elements."""
    element = eintrag.select_one(f'summary {selektor}')
    assert element is not None, f'{fall}: {selektor} fehlt'
    wort = _e7_wort(roh, meld)
    assert wort in _glatt(element), f'{fall}: Wort {_glatt(element)!r} statt {wort!r}'
    titel = [t.get('title') or '' for t in (element, *element.select('[title]'))]
    assert any(f'Original: {roh}' in t for t in titel), f'{fall}: Original fehlt im Tooltip {titel}'


def _e7_meld(e2, daten):
    """Liest ro_meld: Meldungen ohne Fall, Termine und die Fall-Liste; gilt für jeden Wert von faelle_gleich."""
    dom = _e4_dom(e2, E7_MELD)
    bloecke = dom.select('.rm-meldungen, .detail-liste')
    if len(bloecke) != 2 or 'rm-meldungen' not in bloecke[0].get('class', []):
        _markup_fehlt('.rm-meldungen oberhalb der .detail-liste', E7_MELD)
    ohne = [h for h in daten['handlungsbedarf'] if h['art'] != 'fall']
    meldungen = dom.select('.rm-meldungen > details.rm-meldung')
    assert len(meldungen) == len(ohne), f'{len(meldungen)} statt {len(ohne)} Meldungen ohne Fall'
    for soll, ist in zip(ohne, meldungen, strict=True):
        assert soll['text'] in _glatt(ist), f'Meldung fehlt: {soll["text"]!r}'
        _e7_original(ist, '.rm-art', soll['art'], soll['art'], meld=True)
    for liste, titel in E7_TERMINE:
        block = dom.select(f'section.rm-termin[data-liste="{liste}"]')
        assert len(block) == 1, f'Termin-Block {liste} fehlt'
        assert [h.get_text(strip=True) for h in block[0].select('h3')] == [titel], liste
        for text in daten[liste]:
            assert text in _glatt(block[0]), f'{liste}: {text!r} fehlt'
        if not daten[liste]:
            assert 'Keine Einträge.' in _glatt(block[0]), f'{liste}: leer ohne Satz'
    eintraege = dom.select('.detail-liste details.dl-eintrag')
    assert len(eintraege) == len(dom.select('.dl-eintrag')) == len(daten['faelle']), (
        f'{len(eintraege)} statt {len(daten["faelle"])} Fälle in der Liste')
    je_platz = {int(e['data-pos']): e for e in eintraege}
    assert sorted(je_platz) == list(range(len(daten['faelle']))), 'Fall doppelt oder verloren'
    for i, fall in enumerate(daten['faelle']):
        e, name = je_platz[i], f'Fall {i}'
        summary = e.select_one('summary')
        assert fall['routine'] in _glatt(summary), f'{name}: Routine fehlt in der Zeile'
        ort = _ortszeit(fall['seit'])
        assert f'{ort:%d.%m.}' in _glatt(summary.select_one('.dl-alter')), name
        koerper = _glatt(_koerper(e))
        assert fall['text'] in koerper, f'{name}: ganzer Text fehlt aufgeklappt'
        _e7_zeit(fall['seit'], koerper, name)
    return dom, je_platz


def test_ro_meld_einmal_nur_bei_true_sonst_beide_mit_hinweis(e2):
    """Beispiel 10: nur bei faelle_gleich = true steht jeder Fall einmal; sonst beide Listen mit Hinweis.

    Nächster: test_w8_detailseite_vollstaendig (alte Seite zeigt beide Listen immer);
    nur neu: bei false, null oder fehlendem Feld (alte Hülle ohne Gruppen) steht nur eine Liste oder kein Hinweis;
    bei true stehen die Fälle zweimal oder ohne Gliederung nach Routine.
    Grenze: Fixture-Daten; den Wortlaut des Hinweises nimmt Hans in E12 ab.
    """
    for gleich in (True, False, None, E7_FEHLT):
        daten = _e7_routinen(gleich)
        fall = 'Feld fehlt' if gleich is E7_FEHLT else f'faelle_gleich={gleich}'
        if gleich is False:  # echte Abweichung: diese Zeile gibt es nur in handlungsbedarf
            daten['handlungsbedarf'].append({'art': 'fall', 'text': 'deadcode · nur hier · seit 2026-12-01 10:00'})
        if gleich is E7_FEHLT:
            del daten['gruppen']
        with _e7_daten(e2, daten):
            dom, _ = _e7_meld(e2, daten)
            zeilen = [h['text'] for h in daten['handlungsbedarf'] if h['art'] == 'fall']
            panel = _glatt(dom.select_one('#p-ro_meld'))
            if gleich is True:
                assert not dom.select('.rm-hinweis, .rm-handlung, .rm-fall') and E7_HINWEIS not in panel, fall
                assert not [z for z in zeilen if z in panel], 'true: handlungsbedarf-Fälle stehen noch einmal da'
                gruppen = dom.select(GRUPPE)
                assert sorted((g['data-nr'], int(g['data-anzahl']), len(g.select('.dl-eintrag'))) for g in gruppen) == [
                    ('deadcode', 17, 17), ('pakete', 12, 12), ('vorschlaege', 9, 9), ('wackler', 3, 3)]
                for g in gruppen:
                    kopf = _glatt(g.select_one('summary'))
                    assert g['data-nr'] in kopf and re.search(rf'\b{g["data-anzahl"]} Fälle\b', kopf), kopf
                    assert 'Titel nicht abrufbar' not in kopf and f'#{g["data-nr"]}' not in kopf, kopf
                    assert {daten['faelle'][int(e['data-pos'])]['routine'] for e in g.select('.dl-eintrag')} == {
                        g['data-nr']}, kopf
            else:
                assert [_glatt(h) for h in dom.select('.rm-hinweis')] == [E7_HINWEIS], f'{fall}: Hinweis'
                assert [_glatt(z) for z in dom.select('.rm-handlung .rm-fall')] == [' '.join(z.split()) for z in zeilen], (
                    f'{fall}: handlungsbedarf-Fälle unvollständig')
            assert not dom.select('#p-ro_meld script'), 'Daten werden als HTML ausgeführt'


JS_E7_GRUPPEN = f"""() => [...document.querySelectorAll('{GRUPPE}')].map(g =>
    [g.dataset.nr, [...g.querySelectorAll('details.dl-eintrag')].map(e => Number(e.dataset.pos))])"""


def test_ro_meld_zaehlt_alle_faelle(e2):
    """Beispiel 10 „kein Fall fehlt“: alle Fälle gezählt und erreichbar, auch in „Alle nach Alter“, Suche, Auswahl.

    Nächster: test_gruppen_je_ticket_zaehlen_alle_datensaetze (Handgriffe);
    nur neu: doppelte Fälle zusammengezogen, Liste gekappt, Kopfzahl aus der falschen Liste, falsche Reihenfolge,
    Ansicht, Suche oder Routine-Auswahl verlieren Fälle, Gruppierung per Zeilenschleife in der Zeilenschleife.
    Grenze: 41 Fixture-Fälle; Antwortzeit bei 769 Fällen misst er nicht.
    """
    daten = _e7_routinen()
    faelle = daten['faelle']
    alle = list(range(len(faelle)))
    zeit = [bestand.datetime.fromisoformat(f['seit']) for f in faelle]
    alt = sorted(alle, key=lambda i: zeit[i])
    neu = sorted(alle, key=lambda i: zeit[i], reverse=True)
    nach_routine = sorted(alle, key=lambda i: faelle[i]['routine'])

    def gruppen(folge):
        namen = list(dict.fromkeys(faelle[i]['routine'] for i in folge))
        return [[n, [i for i in folge if faelle[i]['routine'] == n]] for n in namen]

    fehler = []
    with _e7_daten(e2, daten), _browser() as page:
        dom, _ = _e7_meld(e2, daten)
        _e6_spalten(dom, ['Seit', 'Routine', 'Text'], E7_MELD)
        assert _hat_zahl(_glatt(_feld(dom.select_one('.detail-kopf'), 'daten.faelle', E7_MELD)), 41)
        assert not _verschachtelte_zeilenschleifen(), 'detail-liste: Zeilenschleife in der Zeilenschleife'
        _e4_oeffnen(page, e2, E7_MELD, fehler)
        assert page.locator('output.dl-zaehler').inner_text().strip() == '41 von 41 Fällen'
        optionen = _auswahl(page, 'select.dl-reihenfolge')
        assert [w for w, _ in optionen] == ['alt', 'neu', 'routine'], optionen
        assert page.input_value('select.dl-reihenfolge') == 'alt'
        assert page.evaluate(JS_E7_GRUPPEN) == gruppen(alt), 'Vorgabe: älteste zuerst, je Routine'
        knopf = page.locator('button.dl-ansicht[data-ansicht="alter"]')
        assert knopf.inner_text().strip() == 'Alle nach Alter'
        knopf.click()
        for wert, soll in (('alt', alt), ('neu', neu), ('routine', nach_routine)):
            page.select_option('select.dl-reihenfolge', wert)
            assert _sichtbare_eintraege(page) == soll, f'flach {wert}'
        page.click('button.dl-ansicht[data-ansicht="ticket"]')
        page.select_option('select.dl-reihenfolge', 'neu')
        assert page.evaluate(JS_E7_GRUPPEN) == gruppen(neu)
        wackler = [i for i in alle if faelle[i]['routine'] == 'wackler']
        _suche_pruefen(page, [('wackler', wackler), ('modul_07.py', [7]), ('seit gestern', [9]), ('2026-', [])],
                       41, 'Fällen', E7_MELD)
        wahl = 'select.dl-filter[data-auswahl="routine"]'
        assert page.locator(wahl + '[aria-label="Routine"]').count() == 1, 'Auswahl „Routine“ fehlt'
        werte = _auswahl(page, wahl)
        assert werte[0] == ['', 'alle Routinen'] and sorted(w for w, _ in werte[1:]) == [
            'deadcode', 'pakete', 'vorschlaege', 'wackler'], werte
        page.select_option(wahl, 'wackler')
        assert sorted(_sichtbare_eintraege(page)) == wackler
        assert page.locator('output.dl-zaehler').inner_text().strip() == '3 von 41 Fällen'
        assert page.locator('.rm-meldungen details.rm-meldung:visible').count() == 7, 'Auswahl blendet Meldungen aus'
        assert page.evaluate('() => window.__xss') is None
    assert not fehler, fehler


def test_ro_meld_nicht_fall_meldungen_bleiben_immer(e2):
    """Beispiel 10: Meldungen ohne art=fall stehen bei jedem Stand oben; Termine und Ampel bleiben, auch leer.

    Nächster: test_ro_meld_einmal_nur_bei_true_sonst_beide_mit_hinweis (Fall-Listen);
    nur neu: beim Zusammenlegen fällt eine Art (auch bericht) oder eine gleichlautende Meldung weg, sie hängt an
    der Fall-Liste (verschwindet ohne Fälle), ein leerer Termin-Block oder die Ampel fehlt.
    """
    leer = {liste: [] for liste, _ in E7_TERMINE}
    for gleich, zusatz in ((True, {}), (False, leer), (None, {}), (True, dict(leer, faelle=[], gruppen={'faelle': []}))):
        daten = dict(_e7_routinen(gleich), **zusatz)
        if not daten['faelle']:
            daten['handlungsbedarf'] = [h for h in daten['handlungsbedarf'] if h['art'] != 'fall']
        with _e7_daten(e2, daten):
            dom, eintraege = _e7_meld(e2, daten)
            ampel = _glatt(_feld(dom.select_one('.detail-kopf'), 'daten.gesamt_ampel', E7_MELD))
            assert 'rot' in ampel.casefold(), ampel
            if not daten['faelle']:
                assert not eintraege and 'Keine Einträge.' in _glatt(dom.select_one('#p-ro_meld'))


JS_E7_TITEL = """() => [...document.querySelectorAll('[data-w12-meldungen] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.getAttribute('title')))"""


def test_meldungen_zelle_behaelt_original_tooltip(e2):
    """Beispiel 11: auf der Startseite nennt jede Meldungs-Zelle im Tooltip das Original, auch nach cockpit.js.

    Nächster: test_w12_meldungen_sieben_spalten_original_im_zeilentooltip (nur der Zeilen-Tooltip);
    nur neu: cockpit.js überschreibt den Zell-Tooltip mit dem Zellentext; die art-Zelle nennt kein Original.
    Grenze: die fünf Zeilen der Kachel; Lesbarkeit des Tooltips prüft Hans.
    """
    daten = _e7_routinen()
    fehler = []
    with _e7_daten(e2, daten), _browser() as page:
        page.on('pageerror', lambda e: fehler.append(str(e)))
        page.goto(f'{e2.url}/uebersicht')
        # ks-kompakt setzt formregeln im selben synchronen Durchlauf, der die Zell-Tooltips anfasst.
        page.wait_for_selector('[data-id="ro_meld"].ks-kompakt', state='attached')
        zeilen = page.evaluate(JS_E7_TITEL)
        assert len(zeilen) == 5, zeilen
        for soll, zellen in zip(daten['handlungsbedarf'], zeilen):
            assert len(zellen) == 7
            assert zellen == [f'Original: {soll["art"]}', *[f'Original: {soll["text"]}'] * 6], zellen
    assert not fehler, fehler


def _e7_rumpf(e2, slug, anzahl, spalten=None):
    dom, eintraege = _e4_liste(e2, slug, anzahl)
    if spalten:
        _e6_spalten(dom, spalten, slug)
    panel = dom.select_one('[id^="p-"]')
    assert not panel.select('table'), f'{slug}: alte Tabelle steht noch da'
    assert not panel.select('script'), f'{slug}: Daten werden als HTML ausgeführt'
    assert not re.search(r'\b(None|null|undefined)\b|<nil>', _glatt(panel)), f'{slug}: Leerwert sichtbar'
    return dom, eintraege


def _e7_reihenfolge(page, werte):
    optionen = _auswahl(page, 'select.dl-reihenfolge')
    assert [w for w, _ in optionen] == [w for w, _ in werte], optionen
    assert page.input_value('select.dl-reihenfolge') == werte[0][0]
    assert page.evaluate(JS_PLAETZE) == werte[0][1], f'Vorgabe {werte[0][0]}'
    for wert, soll in (*werte[1:], werte[0]):
        page.select_option('select.dl-reihenfolge', wert)
        assert page.evaluate(JS_PLAETZE) == soll, f'Reihenfolge {wert}'


def _e7_nach(zeilen, schluessel, ab=False):
    """Plätze nach Schlüssel; fehlender Wert in beiden Richtungen hinten, Gleichstand in Quellfolge."""
    mit = [i for i, z in enumerate(zeilen) if schluessel(z) is not None]
    return sorted(mit, key=lambda i: schluessel(zeilen[i]), reverse=ab) + [
        i for i, z in enumerate(zeilen) if schluessel(z) is None]


def _e7_zeitpunkt(feld):
    def schluessel(zeile):
        return zeile[feld] and bestand.datetime.fromisoformat(zeile[feld])
    return schluessel


def _e7_wahl(page, ident, wort, roh, woerter):
    selektor = f'select.dl-filter[data-auswahl="{ident}"]'
    assert page.locator(f'{selektor}[aria-label="{wort}"]').count() == 1, f'Auswahl {wort!r} fehlt'
    optionen = _auswahl(page, selektor)
    assert optionen[0][0] == '' and optionen[0][1].startswith('alle '), optionen
    assert sorted(map(tuple, optionen[1:])) == sorted((r, woerter(r)) for r in set(roh)), optionen
    return selektor


def test_routinen_und_laeufe_listen_alle_erreichbar(e2):
    """Beispiel 8: Routinen-Tabelle, Alle Routinen und Graph-Läufe als Liste mit allen Einträgen und Feldern.

    Nächster: test_tickets_zuletzt_liste_alle_erreichbar (andere Seiten);
    nur neu: Einträge oder Felder fehlen, Kürzel statt Wort oder ohne Original, ISO-Zeit, fehlender Wert als 0 oder
    beim Sortieren vorn, falsche Vorgabe, Auswahl ohne Wirkung, leere Liste ohne „Keine Einträge.“.
    Grenze: 8/12/30 Fixture-Zeilen; Lesbarkeit prüft Hans.
    """
    r, g = _e7_routinen(), _e7_graph()
    tab, alle, laeufe = r['routinen'], r['alle_routinen'], g['laeufe']
    fehler = []
    with _e7_daten(e2, r, g):
        _, eintraege = _e7_rumpf(e2, E7_TAB, len(tab), ['Routine', 'Status', 'Letzter Lauf', 'Eingeschränkt'])
        for i, z in enumerate(tab):
            e, fall = eintraege[i], f'ro_tab {z["routine"]}'
            summary, koerper = e.select_one('summary'), _glatt(_koerper(e))
            assert _glatt(summary.select_one('.dl-titel')) == z['routine'], fall
            _e7_original(e, '.dl-status', z['status'], fall)
            _e7_original(e, '.dl-eingeschraenkt', str(z['eingeschraenkt']).lower(), fall)
            zeit = _glatt(summary.select_one('.dl-zeit'))
            if z['letzter_lauf']:
                _e7_zeit(z['letzter_lauf'], zeit, fall)
            else:
                assert zeit == E7_LEER, f'{fall}: {zeit!r}'
            art, code = z['art'], z['exit']
            assert (f'Letzte Meldung: {E7_LEER if art is None else art} · Exit '
                    f'{E7_LEER if code is None else code}') in koerper, f'{fall}: {koerper[:200]!r}'
            eigene = [f for f in r['faelle'] if f['routine'] == z['routine']]
            assert f'Fälle: {len(eigene)}' in koerper, fall
            for f in eigene:
                assert f['text'] in koerper, f'{fall}: Fall fehlt {f["text"]!r}'
        _, eintraege = _e7_rumpf(e2, E7_ALLE, len(alle))
        for i, z in enumerate(alle):
            e, fall = eintraege[i], f'ro_alle {z["name"]}'
            text = _glatt(e)
            assert _glatt(e.select_one('summary .dl-titel')) == z['name'], fall
            _e7_original(e, '.dl-status', z['zustand'], fall)
            for feld in ('welt', 'takt', 'bot', 'ergebnis', 'grund'):
                assert z[feld] is None or z[feld] in text, f'{fall}: {feld} fehlt'
            for feld in ('naechster_lauf', 'letzter_lauf'):
                if z[feld]:
                    _e7_zeit(z[feld], text, fall)
            if z['dauer_ms'] is not None:
                assert f'{z["dauer_ms"] / 1000:.0f} s' in text, f'{fall}: Dauer'  # gerundet wie die Startseite
            else:
                assert not re.search(r'(?<![\d.,])0 s\b', text), f'{fall}: fehlende Dauer als 0'
            if None in (z['takt'], z['bot'], z['dauer_ms'], z['letzter_lauf']):
                assert E7_LEER in text, f'{fall}: Lücke ohne Satz'
        _, eintraege = _e7_rumpf(e2, E7_GRAPH, len(laeufe), ['Welle', 'Ticket', 'Stand', 'Jüngster Start'])
        for i, z in enumerate(laeufe):
            e, fall = eintraege[i], z['welle']
            summary, koerper = e.select_one('summary'), _koerper(e)
            assert _glatt(summary.select_one('.dl-titel')) == z['welle'], fall
            assert (f'#{z["ticket"]}' if z['ticket'] else E7_LEER) in _glatt(summary), fall
            _e7_original(e, '.dl-status', z['stand'], fall)
            _e7_zeit(z['juengster_start'], _glatt(summary.select_one('.dl-zeit')), fall)
            assert z['text'] in _glatt(koerper), f'{fall}: Beleg fehlt'
            assert 'Quittungen' in [h.get_text(strip=True) for h in koerper.select('h3')], fall
            assert _hat_zahl(_glatt(koerper), z['quittungen']), f'{fall}: Quittungen'
        with _browser() as page:
            _e4_oeffnen(page, e2, E7_TAB, fehler)
            _e7_reihenfolge(page, [('name', _e7_nach(tab, lambda z: z['routine'])),
                ('neu', _e7_nach(tab, _e7_zeitpunkt('letzter_lauf'), True)), ('alt', _e7_nach(tab, _e7_zeitpunkt('letzter_lauf')))])
            _suche_pruefen(page, [('prueftermin', [6]), ('noch nie', [0])], 8, 'Routinen', E7_TAB)
            _e4_oeffnen(page, e2, E7_ALLE, fehler)
            _e7_reihenfolge(page, [('name', _e7_nach(alle, lambda z: z['name'].casefold())),
                ('letzter', _e7_nach(alle, _e7_zeitpunkt('letzter_lauf'), True)),
                ('naechster', _e7_nach(alle, _e7_zeitpunkt('naechster_lauf'))),
                ('dauer', _e7_nach(alle, lambda z: z['dauer_ms'], True))])
            _suche_pruefen(page, [('ks-kilo', [2]), ('nicht messbar', [5]), ('anlass 6', [6])], 12, 'Routinen', E7_ALLE)
            zustand = _e7_wahl(page, 'zustand', 'Zustand', [z['zustand'] for z in alle], _e7_wort)
            welt = _e7_wahl(page, 'welt', 'Welt', [z['welt'] for z in alle], str)
            page.select_option(zustand, 'gelungen')
            page.select_option(welt, 'github')
            assert sorted(_sichtbare_eintraege(page)) == [3, 9], 'Zustand und Welt zusammen'
            _e4_oeffnen(page, e2, E7_GRAPH, fehler)
            _e7_reihenfolge(page, [('neu', _e7_nach(laeufe, _e7_zeitpunkt('juengster_start'), True)),
                ('alt', _e7_nach(laeufe, _e7_zeitpunkt('juengster_start'))),
                ('ticket', _e7_nach(laeufe, lambda z: z['ticket']))])
            _suche_pruefen(page, [('ticket-5107', [7]), ('nummer 12', [12])], 30, 'Läufen', E7_GRAPH)
            stand = _e7_wahl(page, 'stand', 'Stand', [z['stand'] for z in laeufe], _e7_wort)
            page.select_option(stand, 'fehler')
            assert sorted(_sichtbare_eintraege(page)) == [i for i, z in enumerate(laeufe) if z['stand'] == 'fehler']
            assert page.evaluate('() => window.__xss') is None
    assert not fehler, fehler
    ohne = dict(r, routinen=[], anzahl_routinen=0, alle_routinen=[], drift=[])
    with _e7_daten(e2, ohne, dict(g, laeufe=[])):
        for slug in (E7_TAB, E7_ALLE, E7_GRAPH):
            dom = _e4_dom(e2, slug)
            panel = _glatt(dom.select_one('[id^="p-"]'))
            assert 'Keine Einträge.' in panel and not dom.select('.dl-eintrag'), f'{slug}: {panel[:200]!r}'
            assert 'Bestand nicht ermittelt' not in _glatt(dom), slug


def _e7_ausgefallen(e2, slug):
    def lesen():
        dom = _e4_dom(e2, slug)
        kopf = dom.select_one('.detail-kopf')
        return dom if kopf is not None and not kopf.get('data-erzeugt') else None
    return bestand.warte_auf(lesen, f'{slug}: Ausfall nicht übernommen')


def test_kopfkarten_routinen_und_laeufe(e2):
    """Beispiel 8: Kopfkarten mit Zahlen aus der Quelle auf allen vier Seiten; Ausfall ohne 0.

    Nächster: test_kopfkarten_tickets_und_ideen (andere Seiten);
    nur neu: keine Karten, Zahl aus der falschen Liste (handlungsbedarf samt Fällen, Quittungen aus den Zeilen),
    Verteilung ohne Wort, Original oder Balken, bei Ausfall eine 0.
    Grenze: Fixture-Daten; Aussehen der Balken prüft Hans.
    """
    r, g = _e7_routinen(), _e7_graph()
    with _e7_daten(e2, r, g):
        for slug in (E7_TAB, E7_MELD):
            kopf = _e4_dom(e2, slug).select_one('.detail-kopf')
            for pfad, zahl in (('daten.faelle', 41), ('daten.handlungsbedarf', 7), ('daten.ausgeblieben', 2),
                               ('daten.verspaetet_offen', 3), ('daten.laeuft', 4)):
                text = _glatt(_feld(kopf, pfad, slug))
                assert _hat_zahl(text, zahl) and re.search('[A-Za-zÄÖÜäöü]{3}', text), f'{slug}: {pfad} {text!r}'
            assert 'rot' in _glatt(_feld(kopf, 'daten.gesamt_ampel', slug)).casefold(), slug
        kopf = _e4_dom(e2, E7_ALLE).select_one('.detail-kopf')
        zustaende = [z['zustand'] for z in r['alle_routinen']]
        felder = kopf.select('.dk-verteilung [data-zustand]')
        assert sorted(f['data-zustand'] for f in felder) == sorted(set(zustaende)), 'Zustände im Kopf'
        for f in felder:
            roh = f['data-zustand']
            assert _e7_wort(roh) in _glatt(f) and _hat_zahl(_glatt(f), zustaende.count(roh)), _glatt(f)
            assert f'Original: {roh}' in (f.get('title') or ''), roh
        for k, n in r['nachholen_7d'].items():
            assert _hat_zahl(_glatt(_feld(kopf, f'daten.nachholen_7d.{k}', E7_ALLE)), n), k
        kopf = _e4_dom(e2, E7_GRAPH).select_one('.detail-kopf')
        for pfad, zahl in (('daten.laeufe', 30), ('daten.quittungen', 913), ('daten.worktrees', 57)):
            assert _hat_zahl(_glatt(_feld(kopf, pfad, E7_GRAPH)), zahl), pfad
        staende = [z['stand'] for z in g['laeufe']]
        felder = kopf.select('.dk-verteilung [data-stand]')
        assert sorted(f['data-stand'] for f in felder) == sorted(set(staende)), 'Stände im Kopf'
        for f in felder:
            roh = f['data-stand']
            assert _e7_wort(roh) in _glatt(f) and _hat_zahl(_glatt(f), staende.count(roh)), _glatt(f)
            assert f'Original: {roh}' in (f.get('title') or '') and f.select_one('.dk-balken') is not None, roh
    ungelesen = dict(r, nachholen_7d=None, orca_grund='Karte: nicht lesbar', orca_erreichbar=None)
    with _e7_daten(e2, ungelesen, g):
        kopf = _e4_dom(e2, E7_ALLE).select_one('.detail-kopf')
        text = _glatt(kopf)
        assert 'nicht ermittelt' in text, text
        for feld in kopf.select('[data-feld^="daten.nachholen_7d"]'):
            assert not re.search(r'(?<![\d.:])0(?![\d.:])', _glatt(feld)), _glatt(feld)
    for quelle, slugs in (('routinen', (E7_TAB, E7_MELD, E7_ALLE)), ('graph', (E7_GRAPH,))):
        with _quelle_ersetzt(e2, quelle, None):
            for slug in slugs:
                dom = _e7_ausgefallen(e2, slug)
                kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf {_glatt(kopf)[-200:]!r}'
                assert 'Bestand nicht ermittelt' in panel and 'Keine Einträge.' not in panel, f'{slug}: {panel[:200]!r}'
                assert not [b for b in kopf.select('.dk-kennzahl b') if b.get_text(strip=True).startswith('0')], slug
                assert not kopf.select('.dk-balken') and not dom.select('.dl-eintrag, details.rm-meldung'), slug
                assert not re.search(r'\b0 von 0\b', _glatt(dom)), slug


def _e7_werte():
    """Je Seite (Feld, mögliche Schreibweisen); welche Angaben zählen, entscheidet der Vorher-Stand."""
    r, g = _e7_routinen(), _e7_graph()

    def formen(wert):
        if isinstance(wert, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT.*', wert):
            ort = _ortszeit(wert)
            return (wert, f'{ort:%d.%m.%Y %H:%M}', f'{ort:%d.%m.%Y, %H:%M}')
        if isinstance(wert, bool):
            return (str(wert).lower(), 'ja' if wert else 'nein')
        return (str(wert), _e7_wort(str(wert)))

    def zeilen(rows, felder):
        return [(f, formen(z[f])) for z in rows for f in felder if z[f] is not None]

    termine = [(liste, (t,)) for liste, _ in E7_TERMINE for t in r[liste]]
    ohne = [('handlungsbedarf', (h['text'],)) for h in r['handlungsbedarf'] if h['art'] != 'fall']
    tab = zeilen(r['routinen'], ('routine', 'status', 'letzter_lauf', 'eingeschraenkt', 'art', 'exit'))
    for z in r['routinen']:
        n = sum(f['routine'] == z['routine'] for f in r['faelle'])
        tab.append(('fälle', (f'Fälle: {n}',)))
        tab += [(k, v) for k, v in termine + ohne if z['routine'] in v[0]]
    tab.append(('fällig', ('Quelle fehlt: Fällig seit (kein offener Fälligkeitseintrag)',)))
    alle = zeilen(r['alle_routinen'], ('welt', 'name', 'zustand', 'takt', 'naechster_lauf', 'letzter_lauf', 'bot',
                                       'grund', 'ergebnis'))
    alle += [('dauer_ms', (f'{z["dauer_ms"] / 1000:.0f} s', str(z['dauer_ms']))) for z in r['alle_routinen']
             if z['dauer_ms'] is not None]
    graph = zeilen(g['laeufe'], ('welle', 'ticket', 'stand', 'juengster_start', 'text', 'quittungen'))
    meld = [('gesamt_ampel', ('rot',)), *termine, *ohne]
    return r, {E7_TAB: tab, E7_MELD: meld, E7_ALLE: alle, E7_GRAPH: graph}


def _e7_steht(formen, text):
    return any(re.search(rf'(?<!\w){re.escape(" ".join(f.split()))}(?!\w)', text) for f in formen)


def _e7_fall_steht(fall, text, bloecke):
    """Gleiche Listen: ein Fall ist da, wenn die alte Zeile dasteht oder Routine, Text und Zeit beieinander stehen."""
    if _e7_fallzeile(fall) in text:
        return True
    ort = _ortszeit(fall['seit'])
    zeiten = (f'{ort:%d.%m.%Y %H:%M}', f'{ort:%d.%m.%Y, %H:%M}', _e7_berlin(fall['seit']), fall['seit'])
    return any(fall['routine'] in b and fall['text'] in b and any(z in b for z in zeiten) for b in bloecke)


def test_e7_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """Bauplan W14 Laien-Ebene „Nichts wird gelöscht“: jede heute gezeigte Angabe der vier Seiten steht noch da.

    Absicherung: darf grün sein. Nächster: test_e6_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der vier Seiten verliert beim Umbau Feld, Termin, Meldung oder Fall; die Startseiten-Kacheln
    ändern mehr als Tooltips. Vorher = Commit VOR_E7 auf denselben Daten. Grenze: Fixture-Daten; ob ein Wert beim
    richtigen Eintrag steht, prüfen die Tests davor; kurze Werte können zufällig anderswo stehen.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E7}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    daten, werte = _e7_werte()
    gefunden, fehlt = {}, []
    with _e7_daten(e2, daten) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E7_SEITEN:
            alt_html = bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt), f'{slug}: Vorher-Stand zeigt die Daten nicht')
            vorher, links = _e4_sichtbar(alt_html)
            if slug == E7_GRAPH:
                # Ausnahme: toter Link der alten Seite (ohne Nummer), test_e7_lauf_ohne_ticket_hat_keinen_link verbietet ihn.
                tot = 'https://github.com/Hans-Henschel/kalter-stern/issues/'
                ohne_ticket = sum(z['ticket'] is None for z in _e7_graph()['laeufe'])
                assert len(_dom(alt_html).select(f'a[href="{tot}"]')) == ohne_ticket > 0, \
                    'Vorher: der tote Link steht nicht genau einmal je Lauf ohne Ticket'
                links.discard(tot)
            html = bestand.http(f'{e2.url}/api/pages/{slug}/content/')
            nachher, neue_links = _e4_sichtbar(html)
            gezeigt = [(f, v) for f, v in werte[slug] if _e7_steht(v, vorher)]
            gefunden[slug] = len(gezeigt)
            fehlt += [f'{slug}: {f} = {v[0]!r}' for f, v in gezeigt if not _e7_steht(v, nachher)]
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links) if h.startswith('http')]
            if slug in (E7_TAB, E7_MELD):
                bloecke = [_glatt(b) for b in _dom(html).select('.dl-eintrag')]
                faelle = [f for f in daten['faelle'] if _e7_fallzeile(f) in vorher]
                gefunden[slug] += len(faelle)
                fehlt += [f'{slug}: Fall {f["text"]!r}' for f in faelle if not _e7_fall_steht(f, nachher, bloecke)]

        assert gefunden[E7_TAB] >= 90 and gefunden[E7_MELD] >= 55 and gefunden[E7_ALLE] >= 80 \
            and gefunden[E7_GRAPH] >= 150, f'Testaufbau: Vorher-Stand fast leer {gefunden}'
        assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'

        def startseite(url):
            def lesen():
                html = bestand.http(f'{url}/api/pages/uebersicht/content/')
                kacheln = [bestand.kachel_html(html, k) for k in ('ro_tab', 'ro_meld', 'ro_alle', 'gl_tab')]
                marke = erzeugt.replace('+', '&#43;')
                if not all(f'data-erzeugt="{marke}"' in k for k in kacheln):
                    return None
                return kacheln
            return bestand.warte_auf(lesen, 'Startseite zeigt die Daten nicht')

        _e11_startseite_vergleichen(('ro_tab', 'ro_meld', 'ro_alle', 'gl_tab'), startseite(e2.url), startseite(alt_url),
                                    ohne_titel=True)  # E7 ändert gewollt nur Tooltips (außerhalb der Fenster)


def test_e7_ausfall_zeigt_letzten_datenstand(e2):
    """Bauplan W14 „Nichts wird gelöscht“: nach gescheitertem Sammler-Lauf bleibt der letzte Bestand lesbar.

    Nächster: test_kopfkarten_routinen_und_laeufe (nur fehlende Quelldatei);
    nur neu: trotz vorhandener daten verschwinden Einträge, Meldungen oder Termine, der Hinweis fehlt oder der Kopf
    zeigt alte Zahlen als aktuell.
    Grenze: Fixture-Hülle; den echten Sammler-Ausfall prüfen die Erzeuger-Tests.
    """
    r, g = _e7_routinen(), _e7_graph()
    faelle = (('routinen', r, ((E7_TAB, len(r['routinen'])), (E7_MELD, len(r['faelle'])),
                               (E7_ALLE, len(r['alle_routinen'])))),
              ('graph', g, ((E7_GRAPH, len(g['laeufe'])),)))
    fehler = []
    for nummer, (quelle, daten, seiten) in enumerate(faelle):
        stand = f'2026-12-23T0{nummer + 1}:00:00+00:00'
        with _quelle_ersetzt(e2, quelle, _e6_huelle(quelle, daten, stand)):
            for slug, anzahl in seiten:
                dom = _dom(bestand.warte_auf(_mit_stand(e2.url, slug, stand), f'{slug}: Stand nicht übernommen'))
                kopf, panel = dom.select_one('.detail-kopf'), dom.select_one('[id^="p-"]')
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf ohne Ausfall-Satz'
                assert not kopf.select('.dk-kennzahl b, .dk-balken, .dk-verteilung [data-zustand], '
                                       '.dk-verteilung [data-stand]'), f'{slug}: Kopf zeigt Zahlen'
                zahlen = [_glatt(f) for f in kopf.select('[data-feld]') if re.search(r'\d', _glatt(f))]
                assert not zahlen, f'{slug}: Kopf zeigt Zahlen {zahlen}'
                ist = len(dom.select('.detail-liste details.dl-eintrag'))
                if ist != anzahl:
                    fehler.append(f'{slug}: {ist} statt {anzahl} Einträge')
                    continue
                text = _glatt(panel)
                assert E6_AUSFALL in text and 'Keine Einträge.' not in text, f'{slug}: {text[:200]!r}'
                if slug == E7_MELD:
                    _e7_meld(e2, daten)  # Meldungen ohne Fall, vier Termine mit jedem Text, jeder Fall
    assert not fehler, fehler


E7_SONDER = ('ks.freigabe', 'a|b', 'p#q', 'x*y', 'c\\d')


def test_e7_namen_mit_sonderzeichen_fallen_nicht_weg(e2):
    """Beispiel 8: Namen und Stände mit . | # * oder Rückstrich behalten Eintrag, Gruppe, Auswahl und Zahl.

    Nächster: test_routinen_und_laeufe_listen_alle_erreichbar (nur Namen ohne Sonderzeichen);
    nur neu: ein Name wird als Pfad oder Muster gelesen und fällt weg, zählt falsch oder zieht fremde Fälle an.
    Grenze: Lauf-Stand (graph) ist im Schema eine feste Liste, deshalb steht das Sonderzeichen dort im Wellen-Namen;
    die Verteilung nach Stand prüft test_kopfkarten_routinen_und_laeufe.
    """
    r, g = _e7_routinen(), _e7_graph()
    anzahl = dict(zip(E7_SONDER, (14, 11, 8, 5, 3), strict=True))
    namen = [name for name, n in anzahl.items() for _ in range(n)]
    for i, (fall, name) in enumerate(zip(r['faelle'], namen, strict=True)):
        fall.update(routine=name, text=f'nr: {i:02d} · grund: name-in-tests')
    r['gruppen']['faelle'] = _e7_gruppen(r['faelle'])
    r['handlungsbedarf'] = [h for h in r['handlungsbedarf'] if h['art'] != 'fall'] + [
        {'art': 'fall', 'text': _e7_fallzeile(f)} for f in r['faelle']]
    for zeile, name in zip(r['routinen'], E7_SONDER):
        zeile.update(routine=name, status=name)
    zustaende = dict(zip(E7_SONDER, (4, 3, 2, 2, 1), strict=True))
    for zeile, zustand in zip(r['alle_routinen'], [z for z, n in zustaende.items() for _ in range(n)], strict=True):
        zeile['zustand'] = zustand
        if zeile['welt'] != 'orca':  # Schema: außerhalb von Orca ist der Grund Pflicht
            zeile['grund'] = zeile['grund'] or 'Anlass belegt'
    r['drift'] = []  # keiner der neuen Zustände ist Drift
    for zeile, name in zip(r['alle_routinen'], E7_SONDER):
        zeile.update(name=name, id=f'{zeile["welt"]}:{name}')
    for lauf, name in zip(g['laeufe'], E7_SONDER):
        lauf['welle'] = name
    plaetze = {name: [i for i, f in enumerate(r['faelle']) if f['routine'] == name] for name in E7_SONDER}
    fehler = []
    with _e7_daten(e2, r, g), _browser() as page:
        dom, _ = _e7_meld(e2, r)
        gruppen = dom.select(GRUPPE)
        assert sorted((x['data-nr'], int(x['data-anzahl']), len(x.select('.dl-eintrag'))) for x in gruppen) == sorted(
            (name, n, n) for name, n in anzahl.items()), 'ro_meld: Gruppen'
        for x in gruppen:
            kopf = _glatt(x.select_one('summary'))
            assert x['data-nr'] in kopf and re.search(rf'\b{anzahl[x["data-nr"]]} Fälle\b', kopf), kopf
            assert sorted(int(e['data-pos']) for e in x.select('.dl-eintrag')) == plaetze[x['data-nr']], kopf
        _, eintraege = _e7_rumpf(e2, E7_TAB, len(r['routinen']))
        for i, name in enumerate(E7_SONDER):
            koerper = _glatt(_koerper(eintraege[i]))
            assert _glatt(eintraege[i].select_one('summary .dl-titel')) == name, name
            _e7_original(eintraege[i], '.dl-status', name, f'ro_tab {name}')
            assert f'Fälle: {anzahl[name]}' in koerper, f'ro_tab {name}: {koerper[:200]!r}'
            assert [j for j, f in enumerate(r['faelle']) if f['text'] in koerper] == plaetze[name], f'ro_tab {name}'
        dom, eintraege = _e7_rumpf(e2, E7_ALLE, len(r['alle_routinen']))
        for i, zeile in enumerate(r['alle_routinen']):
            assert _glatt(eintraege[i].select_one('summary .dl-titel')) == zeile['name'], zeile['name']
            _e7_original(eintraege[i], '.dl-status', zeile['zustand'], f'ro_alle {zeile["name"]}')
        balken = dom.select('.detail-kopf .dk-verteilung [data-zustand]')
        assert sorted(b['data-zustand'] for b in balken) == sorted(E7_SONDER), 'ro_alle: Verteilung'
        for b in balken:
            roh = b['data-zustand']
            assert roh in _glatt(b) and _hat_zahl(_glatt(b).replace(roh, '', 1), zustaende[roh]), _glatt(b)
        _, eintraege = _e7_rumpf(e2, E7_GRAPH, len(g['laeufe']))
        for i, name in enumerate(E7_SONDER):
            assert _glatt(eintraege[i].select_one('summary .dl-titel')) == name, f'gl_tab {name}'
        for slug, ident, wort, rohwerte, soll in (
                (E7_MELD, 'routine', 'Routine', [f['routine'] for f in r['faelle']], plaetze),
                (E7_ALLE, 'zustand', 'Zustand', [z['zustand'] for z in r['alle_routinen']],
                 {w: [i for i, z in enumerate(r['alle_routinen']) if z['zustand'] == w] for w in E7_SONDER})):
            _e4_oeffnen(page, e2, slug, fehler)
            wahl = _e7_wahl(page, ident, wort, rohwerte, str)
            for roh in E7_SONDER:
                page.select_option(wahl, roh)
                assert sorted(_sichtbare_eintraege(page)) == soll[roh], f'{slug}: Auswahl {roh}'
    assert not fehler, fehler


JS_E7_MELDUNGEN_OFFEN = """() => [...document.querySelectorAll('.rm-meldung')]
    .flatMap((e, i) => e.open ? [i] : [])"""


def test_e7_offene_meldung_uebersteht_neuladen(e2):
    """Beispiel 17 „bleibt offen“: aufgeklappte Meldungen ohne Fall überstehen erneuern(), geschlossene bleiben zu.

    Nächster: test_neuladen_behaelt_ansicht_und_suche (nur Listen-Einträge);
    nur neu: die Meldungen außerhalb der Liste klappen zu, oder von zwei gleich lautenden geht die falsche auf.
    Grenze: Test-Uhr; Fixture-Daten; die Quelle ändert sich zwischen den Ladungen nicht.
    """
    daten = _e7_routinen()
    ohne = [h for h in daten['handlungsbedarf'] if h['art'] != 'fall']
    assert ohne[2] == ohne[3], 'Fixture: Plätze 2 und 3 müssen gleich lauten'
    fehler = []
    with _e7_daten(e2, daten), _browser() as page:
        page.clock.install()
        _e4_oeffnen(page, e2, E7_MELD, fehler)
        eintrag = '#p-ro_meld details.dl-eintrag[data-pos="0"]'
        _aufklappen(page, eintrag)
        for i in (0, 3):
            page.locator('.rm-meldung').nth(i).locator('summary').click()
        assert page.evaluate(JS_E7_MELDUNGEN_OFFEN) == [0, 3]
        _neu_laden(page)
        assert page.locator(eintrag).get_attribute('open') is not None, 'Aufbau: Listen-Eintrag nicht gemerkt'
        assert page.evaluate(JS_E7_MELDUNGEN_OFFEN) == [0, 3], 'offene Meldungen nach dem Neuladen'
    assert not fehler, fehler


def test_e7_unlesbare_zeit_steht_im_original(e2):
    """Beispiel 8: eine Zeit ohne RFC3339-Form bleibt Originaltext, auf ro_tab und ro_meld, nie ein erfundenes Datum.

    Nächster: test_ro_meld_zaehlt_alle_faelle (nur lesbare Zeiten);
    nur neu: parseTime macht aus dem Text ein Ersatzdatum.
    Grenze: ein Wert ohne „T“ und Zone; andere kaputte Formen prüft er nicht.
    """
    roh = '2026-12-01 10:00'
    daten = _e7_routinen()
    fall = daten['faelle'][2]
    fall['seit'] = roh
    platz = [r['routine'] for r in daten['routinen']].index(fall['routine'])
    with _e7_daten(e2, daten):
        e = _e4_dom(e2, E7_MELD).select_one('.detail-liste details.dl-eintrag[data-pos="2"]')
        assert _glatt(e.select_one('summary .dl-alter')) == roh, 'ro_meld: Zeile'
        assert roh in _glatt(_koerper(e)), 'ro_meld: aufgeklappt'
        assert not re.search(r'\d\d\.\d\d\.\d{4}', _glatt(e)), f'ro_meld: erfundenes Datum {_glatt(e)!r}'
        e = _e4_dom(e2, E7_TAB).select_one(f'.detail-liste details.dl-eintrag[data-pos="{platz}"]')
        text = _glatt(_koerper(e))
        stelle = text[text.index(fall['text']):][:len(fall['text']) + 30]
        assert re.match(rf'{re.escape(fall["text"])}\W{{0,6}}(?:seit )?{re.escape(roh)}', stelle), f'ro_tab: {stelle!r}'


def test_e7_lauf_ohne_ticket_hat_keinen_link(e2):
    """Beispiel 8: ein Lauf ohne Ticket verlinkt nicht auf die allgemeine Issue-Liste; die übrigen verlinken weiter.

    Nächster: test_routinen_und_laeufe_listen_alle_erreichbar (prüft den Satz, nicht den Link);
    nur neu: der Satz „Quelle liefert dazu nichts“ ist ein Link; oder alle Ticket-Links fehlen.
    Grenze: ticket = null (das Schema lässt keinen leeren Text zu); Linkziel wird nicht aufgerufen.
    """
    graph = _e7_graph()
    with _e7_daten(e2, graph=graph):
        dom = _e4_dom(e2, E7_GRAPH)
        ohne = [i for i, z in enumerate(graph['laeufe']) if z['ticket'] is None]
        assert ohne == [4, 13, 22], 'Fixture'
        for i, lauf in enumerate(graph['laeufe']):
            e = dom.select_one(f'.detail-liste details.dl-eintrag[data-pos="{i}"]')
            links = [a['href'] for a in e.select('a[href*="/issues"]')]
            if lauf['ticket'] is None:
                assert not links, f'Lauf {i} ohne Ticket verlinkt {links}'
                assert E7_LEER in _glatt(_koerper(e)), f'Lauf {i}: Satz fehlt'
            else:
                assert links == [f'https://github.com/Hans-Henschel/kalter-stern/issues/{lauf["ticket"]}'], f'Lauf {i}'


def test_e7_pruefer_ordnet_alle_routinen_nach_quellplatz(e2):
    """Beispiel 8: der Prüfer-Leser ro_alle_zeilen liefert die Zeilen der echten Seite in Quellfolge.

    Nächster: die Tests zu routinen_faelle in test_cockpit_pruefen.py (Leser ersetzt, Zeilen schon in Quellfolge);
    nur neu: der Leser nimmt die Bildschirmfolge (nach Name) und vergleicht fremde Zeilen.
    Grenze: nur der Leser; die Vergleiche dahinter laufen nicht.
    """
    from tools.cockpit.pruefen_e15 import Probe

    daten = _e7_routinen()
    quelle = [z['name'] for z in daten['alle_routinen']]
    assert quelle != sorted(quelle), 'Fixture: Quellfolge darf nicht alphabetisch sein'
    pruefer = object.__new__(Probe)  # der Leser braucht nur detailseite, keinen Prüflauf
    echt = pruefer.detailseite

    @contextmanager
    def fertig_sortiert(page, kennung):
        with echt(page, kennung) as detail:
            detail.wait_for_function("""soll => JSON.stringify([...document.querySelectorAll(
                '#p-ro_alle .detail-liste .dl-eintrag summary .dl-titel')].map(t => t.textContent.trim()))
                === JSON.stringify(soll)""", arg=sorted(quelle))
            yield detail

    pruefer.detailseite = fertig_sortiert
    with _e7_daten(e2, daten) as erzeugt, _browser() as page:
        def start_aktuell():
            page.goto(e2.url)
            page.wait_for_selector('#p-ro_alle', state='attached')
            return page.locator('#p-ro_alle').get_attribute('data-erzeugt') == erzeugt

        bestand.warte_auf(start_aktuell, 'Startseite zeigt die Fixture-Daten nicht')
        namen = pruefer.ro_alle_zeilen(
            page, "ns => ns.map(n => n.querySelector('summary .dl-titel').textContent.trim())")
    assert namen == quelle


def _e7_nachschreiben(e2, daten, slug, quelle='routinen'):
    """Neuer Datenstand bei offener Seite; _e7_daten (außen) stellt die Datei zurück."""
    pfad = e2.ziel / f'assets/daten/{quelle}.json'
    huelle = json.loads(pfad.read_bytes())
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    bestand.ce.schema_pruefen(quelle, daten)
    huelle.update(daten=daten, erzeugt_um=erzeugt)
    bestand.ce.json_schreiben(pfad, huelle)
    bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E7: {slug} zeigt den neuen Stand nicht')


def _e7_neu_laden(page):
    """Wie _neu_laden, aber ohne Gruppen zu verlangen (flache Listen)."""
    page.evaluate('() => { window.__vor_neuladen = true; document.activeElement && document.activeElement.blur(); }')
    page.clock.fast_forward(NEULADEN_MS + 5000)
    page.wait_for_function('() => window.__vor_neuladen === undefined')
    page.wait_for_selector('.dl-bedienung:not([hidden])')


def _e7_oeffne_platz(page, panel, platz):
    _aufklappen(page, f'#p-{panel} details.dl-eintrag[data-pos="{platz}"]')


def test_e7_offenes_folgt_dem_inhalt_nicht_dem_platz(e2):
    """Beispiel 17 „bleibt offen“: offen bleibt derselbe Inhalt, auch wenn davor etwas dazukommt.

    Nächster: test_e7_offene_meldung_uebersteht_neuladen (Quelle unverändert);
    nur neu: nach dem Platz gemerkte Meldung öffnet die Nachbarin; von zwei Fällen mit gleicher Routine und
    gleichem Text, aber anderer Zeit, gehen beide auf.
    Grenze: Test-Uhr; Fixture-Daten.
    """
    daten = _e7_routinen()
    daten['faelle'][3] = dict(daten['faelle'][2], seit='2026-12-05T11:30:00+00:00')
    ohne = [h for h in daten['handlungsbedarf'] if h['art'] != 'fall']
    assert ohne[2] == ohne[3], 'Fixture: Plätze 2 und 3 müssen gleich lauten'
    daten['gruppen']['faelle'] = _e7_gruppen(daten['faelle'])
    daten['handlungsbedarf'] = ohne + [{'art': 'fall', 'text': _e7_fallzeile(f)} for f in daten['faelle']]
    neu_fall = {'routine': daten['faelle'][0]['routine'], 'text': 'nr: neu · grund: oben dazu',
                'seit': '2026-12-06T07:00:00+00:00'}
    neu = dict(daten, faelle=[neu_fall, *daten['faelle']])
    neu['gruppen'] = {'faelle': _e7_gruppen(neu['faelle'])}
    neu['handlungsbedarf'] = [{'art': 'fehler', 'text': 'pakete · FEHLER · oben dazu'}, *daten['handlungsbedarf'],
                              {'art': 'fall', 'text': _e7_fallzeile(neu_fall)}]
    fehler = []
    with _e7_daten(e2, daten), _browser() as page:
        page.clock.install()
        _e4_oeffnen(page, e2, E7_MELD, fehler)
        _e7_oeffne_platz(page, 'ro_meld', 3)
        for i in (0, 3):
            page.locator('.rm-meldung').nth(i).locator('summary').click()
        assert page.evaluate(JS_E7_MELDUNGEN_OFFEN) == [0, 3]
        _e7_nachschreiben(e2, neu, E7_MELD)
        _neu_laden(page)
        assert page.locator('.rm-meldung').count() == len(ohne) + 1, 'Aufbau: neuer Stand nicht geladen'
        meldungen = page.evaluate(JS_E7_MELDUNGEN_OFFEN)
        faelle = page.evaluate("""() => [...document.querySelectorAll('#p-ro_meld details.dl-eintrag')]
            .filter(e => e.open).map(e => Number(e.dataset.pos)).sort((a, b) => a - b)""")
    assert not fehler, fehler
    assert (meldungen, faelle) == ([1, 4], [4]), f'offen: Meldungen {meldungen} statt [1, 4], Fälle {faelle} statt [4]'


JS_E7_OFFENE_TITEL = """panel => [...document.querySelectorAll(`#p-${panel} .detail-liste details.dl-eintrag`)]
    .filter(e => e.open).map(e => e.querySelector('summary .dl-titel').textContent.trim())"""


def test_e7_eintrag_bleibt_offen_wenn_sich_der_status_aendert(e2):
    """Beispiel 17 „bleibt offen“: ein neuer Lauf, Zustand oder Beleg schließt den gelesenen Eintrag nicht.

    Nächster: test_e7_offenes_folgt_dem_inhalt_nicht_dem_platz (ro_meld);
    nur neu: die Kennung enthält wechselnde Felder (Eintrag geht zu) oder nur den Platz (fremder geht auf, die
    Quelle kommt nach dem Neuladen in umgekehrter Folge).
    Grenze: je Seite ein Eintrag; Test-Uhr.
    """
    r, g = _e7_routinen(), _e7_graph()
    tab = [dict(z) for z in r['routinen']]
    tab[1].update(status='deadcode · letzter Lauf 2026-12-24 11:00 · fehler · Exit 1',
                  letzter_lauf='2026-12-24T10:00:00+00:00')
    alle = [dict(z) for z in r['alle_routinen']]
    alle[0].update(zustand='fehlgeschlagen', grund='Absturz neu belegt', letzter_lauf='2026-12-24T10:00:00+00:00')
    laeufe = [dict(z) for z in g['laeufe']]
    laeufe[1].update(text='Beleg nach dem Neuladen neu', juengster_start='2026-12-24T10:00:00+00:00')
    r_neu = dict(r, routinen=tab[::-1], alle_routinen=alle[::-1])
    faelle = (('ro_tab', E7_TAB, 'routinen', r_neu, 1, 'deadcode'),
              ('ro_alle', E7_ALLE, 'routinen', r_neu, 0, 'KS-mike'),
              ('gl_tab', E7_GRAPH, 'graph', dict(g, laeufe=laeufe[::-1]), 1, 'ticket-5101'))
    fehler, falsch = [], []
    for panel, slug, quelle, neu, platz, titel in faelle:
        with _e7_daten(e2, r, g), _browser() as page:
            page.clock.install()
            _e4_oeffnen(page, e2, slug, fehler)
            _e7_oeffne_platz(page, panel, platz)
            assert page.evaluate(JS_E7_OFFENE_TITEL, panel) == [titel], f'Aufbau {panel}'
            _e7_nachschreiben(e2, neu, slug, quelle)
            _e7_neu_laden(page)
            offen = page.evaluate(JS_E7_OFFENE_TITEL, panel)
            if offen != [titel]:
                falsch.append(f'{panel}: offen {offen} statt [{titel!r}]')
    assert not fehler, fehler
    assert not falsch, falsch


def test_e7_dauer_wie_auf_der_startseite(e2):
    """Beispiel 16: dieselbe Laufdauer steht auf ro_alle wie auf der Startseite, gerundet.

    Nächster: test_routinen_und_laeufe_listen_alle_erreichbar (nur volle Sekunden);
    nur neu: die Detailseite schneidet ab (900 ms → „0 s“, Startseite „1 s“).
    Grenze: drei Werte; die Rundung bei genau einer halben Sekunde prüft er nicht.
    """
    daten = _e7_routinen()
    soll = {}
    for platz, ms, text in ((0, 900, '1 s'), (2, 1900, '2 s'), (3, 1499, '1 s')):
        daten['alle_routinen'][platz]['dauer_ms'] = ms
        soll[daten['alle_routinen'][platz]['name']] = text
    with _e7_daten(e2, daten) as erzeugt:
        def kachel():
            html = bestand.kachel_html(bestand.http(f'{e2.url}/api/pages/uebersicht/content/'), 'ro_alle')
            return _dom(html) if f'data-erzeugt="{erzeugt.replace("+", "&#43;")}"' in html else None
        start_dom = bestand.warte_auf(kachel, 'Startseite zeigt die Daten nicht')
        detail_dom = _e4_dom(e2, E7_ALLE)
    start, detail = {}, {}
    for name in soll:
        zeilen = [z for z in start_dom.select('tr') if name in _glatt(z)]
        start[name] = sorted({m for z in zeilen for m in re.findall(r'(?<![\d.,])\d+ s\b', _glatt(z))})
        eintrag = next(e for e in detail_dom.select('.detail-liste details.dl-eintrag')
                       if _glatt(e.select_one('summary .dl-titel')) == name)
        detail[name] = [_glatt(s.select_one('p')) for s in _koerper(eintrag).select('section')
                        if _glatt(s.select_one('h3')) == 'Dauer']
    assert start == {n: [t] for n, t in soll.items()}, f'Aufbau Startseite: {start}'
    assert detail == start, f'Dauer auf ro_alle {detail}, Startseite {start}'


JS_E7_OFFENE_PLAETZE = """() => [...document.querySelectorAll('#p-gl_tab .detail-liste details.dl-eintrag')]
    .filter(e => e.open).map(e => Number(e.dataset.pos)).sort((a, b) => a - b)"""


def test_e7_gleiche_welle_oeffnet_nur_den_gewaehlten_lauf(e2):
    """Beispiel 17 „bleibt offen“: von zwei Läufen gleicher Welle ist nach dem Neuladen nur der geöffnete offen.

    Nächster: test_e7_eintrag_bleibt_offen_wenn_sich_der_status_aendert (lauter verschiedene Wellen);
    nur neu: die Kennung ist nur die Welle (der Zwilling geht mit auf) oder enthält Stand bzw. Beleg-Text
    (der gelesene Lauf geht zu).
    Grenze: zwei Arbeitsordner, gleiche Quellfolge; Test-Uhr.
    """
    g = _e7_graph()
    zwilling = dict(g['laeufe'][1], text='D:/arbeit/haupt.worktrees/5101: Keine sichere eigene Beendigung',
                    stand='ohne_ende_ungeprueft')
    g['laeufe'][1].update(text='D:/arbeit/haupt: Prozess lebt, Startzeit passt', stand='laeuft')
    g['laeufe'][2] = zwilling
    laeufe = [dict(z) for z in g['laeufe']]
    laeufe[1].update(text='D:/arbeit/haupt: Eigene Endmarke: Exit 0', stand='beendet')
    laeufe[2].update(text='D:/arbeit/haupt.worktrees/5101: Eigene Endmarke: Exit 1', stand='fehler')
    fehler = []
    with _e7_daten(e2, graph=g), _browser() as page:
        page.clock.install()
        _e4_oeffnen(page, e2, E7_GRAPH, fehler)
        _e7_oeffne_platz(page, 'gl_tab', 2)
        assert page.evaluate(JS_E7_OFFENE_PLAETZE) == [2], 'Aufbau'
        _e7_nachschreiben(e2, dict(g, laeufe=laeufe), E7_GRAPH, 'graph')
        _e7_neu_laden(page)
        neu = page.locator('#p-gl_tab details.dl-eintrag[data-pos="2"]').text_content()
        assert 'Eigene Endmarke: Exit 1' in neu, 'Aufbau: neuer Stand nicht geladen'
        offen = page.evaluate(JS_E7_OFFENE_PLAETZE)
    assert not fehler, fehler
    assert offen == [2], f'offen: Läufe {offen} statt [2]'


JS_E7_OFFENE_MELDUNGSTEXTE = """() => [...document.querySelectorAll('.rm-meldung')]
    .filter(e => e.open).map(e => e.querySelector('.rm-kurz').textContent.trim())"""


def test_e7_meldung_mit_laufender_minute_bleibt_offen(e2):
    """Beispiel 17 „bleibt offen“: „seit N min“ zählt weiter, die gelesene Meldung bleibt trotzdem offen.

    Nächster: test_e7_offenes_folgt_dem_inhalt_nicht_dem_platz (Meldungstexte unverändert);
    nur neu: die Kennung enthält die laufende Minute (Meldung geht zu) oder nur Art und Routine samt Vorkommen
    (die neue Meldung mit anderer Startzeit davor geht an ihrer Stelle auf).
    Grenze: Wortlaut wie scripts/worker_tafel.py; Test-Uhr.
    """
    def meldung(start, minuten):
        return {'art': 'kein_ergebnis', 'text': f'wackler · gestartet, kein Ergebnis · Start 2026-12-23 {start} '
                                                f'· seit {minuten} min ohne Ablage-Zeile (Lauf-Frist 60 min)'}

    daten = _e7_routinen()
    rest = [h for h in daten['handlungsbedarf'] if h['art'] != 'kein_ergebnis']
    daten['handlungsbedarf'] = [meldung('05:00', 130), meldung('06:00', 70), *rest]
    gelesen = meldung('05:00', 145)
    neu = dict(daten, handlungsbedarf=[meldung('07:00', 65), gelesen, meldung('06:00', 85), *rest])
    fehler = []
    with _e7_daten(e2, daten), _browser() as page:
        page.clock.install()
        _e4_oeffnen(page, e2, E7_MELD, fehler)
        page.locator('.rm-meldung').nth(0).locator('summary').click()
        assert page.evaluate(JS_E7_OFFENE_MELDUNGSTEXTE) == [daten['handlungsbedarf'][0]['text']], 'Aufbau'
        _e7_nachschreiben(e2, neu, E7_MELD)
        _neu_laden(page)
        assert page.locator('.rm-meldung', has_text='seit 145 min').count() == 1, 'Aufbau: neuer Stand nicht geladen'
        offen = page.evaluate(JS_E7_OFFENE_MELDUNGSTEXTE)
    assert not fehler, fehler
    assert offen == [gelesen['text']], f'offen: {offen} statt {[gelesen["text"]]}'


def test_e7_ro_tab_zeigt_fallmeldungen_ohne_entsprechung(e2):
    """Beispiel 10 „kein Fall fehlt“: ohne belegte Gleichheit stehen die Fall-Meldungen auch auf ro_tab.

    Nächster: test_ro_meld_einmal_nur_bei_true_sonst_beide_mit_hinweis (nur ro_meld);
    nur neu: ro_tab lässt Fall-Meldungen immer weg, auch eine, die in daten.faelle nicht vorkommt.
    Grenze: Fixture-Daten; je Fall-Meldung der ganze Text im Eintrag ihrer Routine.
    """
    zusatz = 'pakete · nur im Handlungsbedarf, nicht in der Fall-Liste · seit 22.12.2026 05:00'
    fehlt = []
    for gleich in (True, False, None, E7_FEHLT):
        fall = 'Feld fehlt' if gleich is E7_FEHLT else f'faelle_gleich={gleich}'
        daten = _e7_routinen(gleich)
        if gleich is not True:
            daten['handlungsbedarf'] = [*daten['handlungsbedarf'], {'art': 'fall', 'text': zusatz}]
        meldungen = [h['text'] for h in daten['handlungsbedarf'] if h['art'] == 'fall']
        with _e7_daten(e2, daten):
            _, eintraege = _e7_rumpf(e2, E7_TAB, len(daten['routinen']))
        je_routine = {z['routine']: _glatt(_koerper(eintraege[i])) for i, z in enumerate(daten['routinen'])}
        if gleich is True:
            doppelt = [t for t in meldungen if t in je_routine[t.split(' · ')[0]]]
            assert not doppelt, f'{fall}: {len(doppelt)} Fall-Meldungen neben der Fall-Liste'
            continue
        weg = [t for t in meldungen if t not in je_routine[t.split(' · ')[0]]]
        if weg:
            fehlt.append(f'{fall}: {len(weg)} von {len(meldungen)} Fall-Meldungen fehlen, Zusatz dabei: {zusatz in weg}')
    assert not fehlt, fehlt


# ===========================================================================
# W14 E8: Tests und System (Test und Bauer halten sich daran; Tests vor dem Bau). Es gelten E2 bis E7 weiter.
#   Seiten       te_mut-detail, te_quar-detail, te_ci-detail, sy_kenn-detail, sy_dienste-detail; jede: .detail-kopf und
#                .detail-liste. Neue Optionen nur an diesen fünf Detailseiten; Startseiten-Kacheln bleiben gleich.
#   Gemeinsam    details.dl-eintrag[data-pos=Platz in der Quellfolge], input[type=search], select.dl-reihenfolge,
#                output.dl-zaehler „<sichtbar> von <alle> <Wort>“ (Wort frei). Auswahl:
#                select.dl-filter[data-auswahl="<id>"][aria-label="<Wort>"], erste Option value ''; gewählt wird nach dem
#                angezeigten Text. Spaltennamen in .dl-spalten; bei 400 px steht in jeder summary an jedem Wert sein
#                Spaltenname als sichtbarer eigener Text (eigenes Element oder ::before/::after).
#                Aufgeklappte Felder: je Feld <h3>Name</h3>, direkt danach das Element mit dem Wert (Muster E7).
#   Leer/Zeit    wie E7: „Keine Einträge.“, „Quelle liefert dazu nichts“, nie None/null/<nil>; Zeiten TT.MM.(JJJJ) HH:MM
#                in Ortszeit, nie ISO; nicht lesbare Zeit (und „bis“) im Originaltext; „bis“ (ein Tag) als TT.MM.JJJJ
#                oder JJJJ-MM-TT. „Stand TT.MM. HH:MM · … Quelle: <name>“ im Kopf bleibt.
#   Ausfall      wie E6/E7: mit letztem daten bleibt die Liste, darüber der Satz E6_AUSFALL; ohne daten oder bei
#                ungültiger Antwort „Bestand nicht ermittelt“, keine Einträge, keine 0.
#   Plätze       te_mut = Index in daten.verlauf (Ziele in Quellfolge, Zeilen in Quellfolge); te_quar = datei_zeilen,
#                danach test_zeilen; te_ci = daten.laeufe; sy_kenn = daten.laufwerke; sy_dienste = daten.dienste,
#                danach daten.prometheus_jobs.
#   te_mut       Spalten „Datum“, „Ziel“, „Status“, „Quote“. Felder „Commit“, „Mutanten“, „getötet“, „überlebt“,
#                „Zeitüberschreitung“, „Fehler“, „Δ Quote“, „Dauer (s)“; fehlende Zahl „–“, nie 0. Gruppen
#                details.dl-gruppe[data-nr=<ziel>][data-anzahl] (offen), Knöpfe button.dl-ansicht[data-ansicht=ticket|alter]
#                (alter: „alle nach Alter“, flach). Reihenfolge neu (Vorgabe), alt, ziel (Ziel, Gleichstand Quellfolge).
#                Auswahl „ziel“/„Ziel“ und „status“/„Status“ (value = Rohwert). Suche Ziel, Commit, Status.
#                „<n> ältere Einträge im Verlauf, hier nicht gezeigt.“ steht in der Gruppe ihres Ziels. Sätze „Kein Tor,
#                …“, „Verlauf leer“, „noch keine Verlaufszeile“, Workflow-Link bleiben. Ohne gruppen (alte Hülle):
#                „nicht abgerufen: Gruppierung fehlt im alten Datenstand“, keine Einträge, nicht „Keine Einträge.“.
#   te_quar      Spalten „Art“, „Pfad“, „Grund“; Art „Datei“ oder „Einzeltest“. Felder „wieder rein wenn“ (beide Arten),
#                „Test“, „zuständig“, „bis“ (nur Einzeltest). Reihenfolge frist (Vorgabe: „bis“ aufsteigend, ohne hinten,
#                Gleichstand Quellfolge), pfad. Auswahl „art“/„Art“. Suche Pfad, Test, Grund, zuständig. Hinweis-Satz
#                „Quarantäne ist nicht der heutige Rot-Stand“, Defekt-Meldungen wie heute.
#   te_ci        Spalten „Zeit“, „Ergebnis“, „Titel“; Ergebnis als Zustandswort (siehe Zustände). Je Eintrag a[href=url] „Original öffnen“, bei
#                leerem url kein Link. Reihenfolge neu (Vorgabe), alt. Auswahl „ergebnis“/„Ergebnis“. Suche Titel,
#                Ergebnis. Link „Details aller CI-Läufe auf GitHub“.
#   sy_kenn      Spalten „Laufwerk“, „Frei in GB“; frei_gb auf eine Nachkommastelle, title „Original: <roh>“.
#                Reihenfolge laufwerk (Vorgabe), wenig, viel; keine Auswahl. Suche Laufwerk.
#   sy_dienste   Spalten „Art“, „Name“, „Lage“, „Info“; Art „Dienst“ oder „Prometheus-Auftrag“; Lage als Wort aus define
#                "wort" (up → oben, down → unten, sonst roh), title „Original: <roh>“ auch bei gleichem Wort. Auftrag:
#                Felder „Intervall“, „Scrape-Dauer (s)“. Reihenfolge lage (Vorgabe: unten, ohne klare Lage, oben, je nach
#                Name; Stand E10), name.
#                Auswahl „art“/„Art“ und „lage“/„Lage“ (Lage nach dem Wort, gilt für beide Arten). Suche Name,
#                Lage-Wort, Info. Satz „Gesamt-RAM: nicht erhoben …“ und die sechs Links.
#   Zustände     nur an den Detailseiten: te_ci Ergebnis (auch „Letzter aussagekräftiger Lauf“ und als Wort der vier
#                Zähl-Kopfkarten), te_mut Status, sy_dienste Lage. Deutsches Wort als .pill mit Farbklasse und data-z
#                (beide gleich), title „Original: <roh>“. te_ci: success bestanden ok, failure fehlgeschlagen bad,
#                skipped übersprungen mute, in_progress läuft info, cancelled abgebrochen mute, Kopfkarte „sonstige“
#                ohne Farbe. te_mut: ok ok ok, kein_bericht „kein Bericht“ warn, unlesbar unlesbar warn,
#                budget_gesperrt „Budget gesperrt“ warn, job_ausgefallen „Job ausgefallen“ bad. sy_dienste: oben ok,
#                unten bad (Dienste und Aufträge). Unbekannt: Rohwert ohne Farbe, nie leer. Suche findet Wort und
#                Rohwert; Auswahl zeigt das Wort, value = Rohwert (bei Lage wie bisher das Wort).
#   Prozent      sy_kenn: die drei CPU-Kopfkarten „<Zahl> %“; fehlt die Zahl: „Quelle liefert dazu nichts“ ohne „%“.
#   Kopfkarten   in .detail-kopf je Zahl ein Element [data-feld="<Name>"] mit Wort und Zahl:
#     te_mut     daten.zeilen_gesamt, daten.ziele (Anzahl), daten.juengste_zeile (Zeit und „Alter <n> Tage“ oder
#                gleichwertig), daten.artefakt.erstellt, daten.artefakt.laeuft_ab
#     te_quar    daten.datei_zeilen, daten.test_zeilen (Anzahl), daten.defekte_anzahl, daten.liste_geaendert (mit Alter)
#     te_ci      daten.zaehlung.success|failure|skipped|sonstige, daten.letzter_aussagekraeftiger (Alter, Zeit,
#                Ergebnis, Titel, Link; sonst „Noch kein aussagekräftiger Lauf“)
#     sy_kenn    daten.zeit_ueber_90_24h_prozent, daten.ruhe_cpu_24h_prozent, daten.zeit_ueber_90_7t_prozent,
#                daten.freier_ram_gb (je zwei Nachkommastellen), daten.wartende_starts
#     sy_dienste daten.dienste.oben, daten.dienste.unten, daten.prometheus_serien, daten.prometheus_jobs.oben,
#                daten.prometheus_jobs.unten
#   Merken       Schlüssel: te_mut Ziel+Datum+Commit; te_quar Art+Pfad+Test; te_ci url, sonst Titel+Zeit; sy_kenn
#                Laufwerk; sy_dienste Art+Name; bei Gleichen das wievielte Vorkommen.
#   Sammler      nur additiv, im Schema optional: mutation_trend.verlauf, .gruppen.verlauf; graph.laeufe[].lauf_id.
#   Startseite   sy_top5 und sy_kenn behalten bei leerer Liste ihren Block mit „Keine Einträge.“; „Quelle liefert dazu
#                nichts“ verhält sich wie heute (Block entfällt).
#   Prüfer       pruefen_e15: detailseiten_vollstaendig, mut_vergleich(mut_md(zeigen), mut_dom(...)) und der P-Test in
#                vergleich (messung dom_quarantaene, quarantaene_anzahl_gleich) lesen die neue Form.
# ===========================================================================
E8_SEITEN = ('te_mut-detail', 'te_quar-detail', 'te_ci-detail', 'sy_kenn-detail', 'sy_dienste-detail')
E8_MUT, E8_QUAR, E8_CI, E8_KENN, E8_DIENSTE = E8_SEITEN
E8_QUELLE = {E8_MUT: 'mutation_trend', E8_QUAR: 'tests_quarantaene', E8_CI: 'tests_ci', E8_KENN: 'system',
             E8_DIENSTE: 'system'}
VOR_E8 = '84abe961bd48fcfb76827c4c9d4c8e75f4c6e2cc'  # auf main; die fünf Seiten sind dort wie vor E8
E8_XSS = '<script>window.__xss = 8</script> & <b>fett</b>'
E8_SONDER = ('ks.freigabe', 'a|b', 'p#q', 'x*y', 'c\\d', 'C:')
E8_SPALTEN = {E8_MUT: ['Datum', 'Ziel', 'Status', 'Quote'], E8_QUAR: ['Art', 'Pfad', 'Grund'],
              E8_CI: ['Zeit', 'Ergebnis', 'Titel'], E8_KENN: ['Laufwerk', 'Frei in GB'],
              E8_DIENSTE: ['Art', 'Name', 'Lage', 'Info']}
E8_LINKS = ('http://localhost:3000', 'http://localhost:3100', 'http://localhost:3000/d/ks-last-tor',
            'http://localhost:3000/d/ks-langfuse-laeufe',
            # E16: die Werkzeug-Pruefung lebt in ks-bau, nicht im Stoff-Projekt.
            'https://github.com/Hans-Henschel/ks-bau/actions/workflows/ks-bau-pruefung.yml',
            'https://github.com/Hans-Henschel/kalter-stern/issues/2618')
E8_RAM_SATZ = 'Gesamt-RAM: nicht erhoben. Grafana-Panelwerte brauchen Zugangsdaten, keine Schlüssel gelesen.'
E8_MUT_SATZ = 'Kein Tor, kein Zielwert; ein Δ ist kein Urteil, die Zahlen schwanken zwischen Läufen.'
E8_MUT_LINK = 'https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-mutation-trend.yml'
# E16: gleiche Werkzeug-CI auf Start- und Detailseite; Mutation-Link bleibt.
E8_CI_LINK = 'https://github.com/Hans-Henschel/ks-bau/actions/workflows/ks-bau-pruefung.yml'
E8_ALT_HUELLE = 'nicht abgerufen: Gruppierung fehlt im alten Datenstand'
# Zustände: Rohwert -> (Wort, Farbe).
E8_Z_CI = {'success': ('bestanden', 'ok'), 'failure': ('fehlgeschlagen', 'bad'), 'skipped': ('übersprungen', 'mute'),
           'in_progress': ('läuft', 'info'), 'cancelled': ('abgebrochen', 'mute')}
E8_Z_MUT = {'ok': ('ok', 'ok'), 'kein_bericht': ('kein Bericht', 'warn'), 'unlesbar': ('unlesbar', 'warn'),
            'budget_gesperrt': ('Budget gesperrt', 'warn'), 'job_ausgefallen': ('Job ausgefallen', 'bad')}
E8_Z_LAGE = {'oben': ('oben', 'ok'), 'unten': ('unten', 'bad')}
E8_FARBEN = {'ok', 'warn', 'bad', 'info', 'mute'}


def _e8_mut_daten(ziele):
    """Hülle wie der Sammler: ziele = [(Name, ältere, Zeilen)], dazu die additiven Felder verlauf und gruppen."""
    verlauf, gruppen = [], []
    for name, _, zeilen in ziele:
        gruppen.append({'nr': name, 'titel': name, 'anzahl': len(zeilen), 'pos': len(verlauf),
                        'eintraege': list(range(len(verlauf), len(verlauf) + len(zeilen)))})
        verlauf += [dict(z, ziel=name) for z in zeilen]
    daten = [z['datum'] for z in verlauf]
    return {'artefakt': {'lauf': 1, 'id': 2, 'erstellt': '2026-12-20T11:25:37Z', 'laeuft_ab': '2027-03-20T07:02:36Z'},
            'zeilen_gesamt': sum(a + len(z) for _, a, z in ziele), 'juengste_zeile': max(daten) if daten else None,
            'ziele': [{'ziel': n, 'im_fenster': len(z), 'aelter': a, 'eintraege': z} for n, a, z in ziele],
            'verlauf': verlauf, 'gruppen': {'verlauf': gruppen}}


def _e8_zeile(i, tag, status='ok'):
    ok = status == 'ok'
    return {'datum': f'2026-12-{tag:02d}T{i % 10 + 4:02d}:17:00Z', 'commit': f'c0ffee{i:04d}', 'status': status,
            'mutanten': 1100 + i if ok else None, 'getoetet': 700 + i if ok else None,
            'ueberlebt': 400 + i if ok else None, 'zeitueberschreitung': 20 + i if ok else None,
            'fehler': 0 if ok else None, 'quote_text': f'41.{i:02d} %' if ok else '–',
            'delta_text': f'+0.{i:02d} pp' if ok else '–', 'dauer_s': 3000.0 + i}


def _e8_mut():
    """Zwei Ziele, 4 und 8 Zeilen; Zeiten so verschränkt, dass Gruppen-, Alters- und Ziel-Folge verschieden sind."""
    a = [_e8_zeile(i, tag, 'kein_bericht' if i == 2 else 'ok') for i, tag in enumerate((1, 5, 9, 13))]
    b = [_e8_zeile(i + 4, tag, {0: 'unlesbar', 5: 'job_ausgefallen'}.get(i, 'ok'))
         for i, tag in enumerate((2, 3, 4, 6, 7, 8, 10, 14))]
    return _e8_mut_daten([('schrumpf_pruefung', 2, a), ('welle_merge_schmal', 0, b)])


def _e8_quar(defekte=0):
    dateien = [{'pfad': f'tests/{n}.py', 'grund': f'Datei-Grund {n} wackelt', 'wieder_rein_wenn': f'Ursache {n} behoben'}
               for n in ('test_bruecke', 'test_anker', 'test_dock')]
    tests = [{'pfad': f'tests/{n}.py', 'test': f'test_{n}_fall', 'grund': f'Einzel-Grund {n} hakt',
              'wieder_rein_wenn': f'Fix {n} gelandet', 'zustaendig': f'Gruppe {n}', 'bis': bis}
             for n, bis in (('mast', '2027-03-01'), ('boje', '2027-01-15'), ('winde', '2027-02-10'),
                            ('anker_kette', '2027-01-02'))]
    return {'liste_geaendert': '2026-12-07T22:17:24+01:00', 'datei_zeilen': dateien, 'test_zeilen': tests,
            'defekte_anzahl': defekte, 'defekte_zeilen': list(range(7, 7 + defekte)),
            'hinweise': [f'Quarantäne Zeile {7 + i}: kaputt {E8_XSS}' for i in range(defekte)]}


def _e8_ci():
    ergebnisse = ('skipped', 'success', 'failure', 'skipped', 'success', 'in_progress', 'failure', 'skipped', 'success',
                  'skipped')
    laeufe = [{'zeit': f'2026-12-{(i * 7) % 10 + 10:02d}T{i + 6:02d}:21:00Z', 'ergebnis': e,
               'titel': f'Ticket #{5200 + i}: Lauf {n}',
               'url': f'https://github.com/Hans-Henschel/kalter-stern/actions/runs/{9000 + i}'}
              for i, (e, n) in enumerate(zip(ergebnisse, ('Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrott',
                                                          'Golf', 'Hotel', 'India', 'Juliett')))]
    return {'zaehlung': {'success': 3, 'failure': 2, 'skipped': 4, 'sonstige': 1}, 'laeufe': laeufe,
            'letzter_aussagekraeftiger': dict(laeufe[6])}


def _e8_zaehlen(ci):
    """Zählung passend zu den Läufen (der Sammler-Vertrag verlangt Gleichheit)."""
    ergebnisse = [z['ergebnis'] for z in ci['laeufe']]
    ci['zaehlung'] = {k: ergebnisse.count(k) for k in ('success', 'failure', 'skipped')}
    ci['zaehlung']['sonstige'] = len(ergebnisse) - sum(ci['zaehlung'].values())
    return ci


def _e8_system():
    laufwerke = [{'laufwerk': n, 'frei_gb': g} for n, g in (('G:', 1979.126953125), ('C:', 710.0517578125),
                 ('HarddiskVolume2', 0.5009765625), ('F:', 928.2509765625), ('D:', 55.27099609375))]
    dienste = [{'name': n, 'lage': lage, 'info': f'GET {n}: Antwort {i} liegt vor'} for i, (n, lage) in enumerate((
        ('Prometheus', 'oben'), ('Grafana', 'unten'), ('Langfuse', 'oben'), ('Sammelbox', 'unbekannt'),
        ('Funkturm', 'oben'), ('Archivar', 'unten')))]
    jobs = [{'job': n, 'lage': lage, 'intervall': f'{15 + i}s', 'scrape_s': 0.25 + i, 'info': f'Meldung {n} {i}'}
            for i, (n, lage) in enumerate((('windows', 'up'), ('prometheus', 'up'), ('otel', 'down'), ('wsl', 'up'),
                                           ('grafana-exporter', 'unknown'), ('pushgateway', 'up'), ('docker', 'up')))]
    return {'cpu_je_tag_14d': {'fehler': '', 'punkte': []}, 'cpu_prozent': 42.82118055555556,
            'zeit_ueber_90_24h_prozent': 4.984204984204984, 'speicher_commit_prozent': 54.377747697160075,
            'ruhe_cpu_24h_prozent': 47.982387741884004, 'cpu_ohne_zuordnung_prozent': 21.08345918643153,
            'zeit_ueber_90_7t_prozent': 3.763279214271397, 'freier_ram_gb': 74.23600006103516,
            'wartende_starts': 4.0, 'prometheus_serien': 211659.0, 'top_cpu': [{'gruppe': 'rest', 'kerne': 0.5}],
            'top_ram': [{'gruppe': 'rest', 'gb': 2.0}], 'laufwerke': laufwerke, 'dienste': dienste,
            'prometheus_jobs': jobs}


def _e8_alle_daten():
    return {'mutation_trend': _e8_mut(), 'tests_quarantaene': _e8_quar(), 'tests_ci': _e8_ci(), 'system': _e8_system()}


def _e8_huellenfelder(huelle, daten):
    """tests_quarantaene trägt die Defekt-Felder auch oben in der Hülle (die Vorlage liest sie dort)."""
    if huelle.get('quelle') == 'tests_quarantaene' and daten is not None:
        huelle.update({k: daten[k] for k in ('defekte_anzahl', 'defekte_zeilen', 'hinweise')})
    return huelle


@contextmanager
def _e8_daten(e2, pruefen=True, **ersetzt):
    """Schreibt die vier Quellen in den E2-Glance, wartet auf alle fünf Seiten und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in {**_e8_alle_daten(), **ersetzt}.items():
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            if pruefen:
                bestand.ce.schema_pruefen(quelle, daten)
            huelle.update(quelle=quelle, daten=daten, erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, _e8_huellenfelder(huelle, daten))
        for slug in E8_SEITEN:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E8: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e8_dom(e2, slug):
    dom = _e4_dom(e2, slug)
    if dom.select_one('.detail-liste') is None:
        _markup_fehlt('.detail-liste', slug)
    return dom


def _e8_eintraege(dom, slug, anzahl):
    alle = dom.select('.detail-liste details.dl-eintrag')
    je_platz = {int(e['data-pos']): e for e in alle}
    assert len(alle) == anzahl and sorted(je_platz) == list(range(anzahl)), (
        f'{slug}: {len(alle)} Einträge an {sorted(je_platz)} statt {anzahl}')
    return je_platz


def _e8_feld(eintrag, titel):
    """Wert eines aufgeklappten Felds; None, wenn die Überschrift fehlt."""
    kopf = [h for h in _koerper(eintrag).select('h3') if h.get_text(strip=True) == titel]
    assert len(kopf) <= 1, f'Feld {titel!r} steht {len(kopf)}-mal da'
    if not kopf:
        return None
    wert = kopf[0].find_next_sibling()
    return '' if wert is None else _glatt(wert)


def _e8_original(eintrag, roh, wort, fall):
    summary = eintrag.select_one('summary')
    titel = [t.get('title') or '' for t in summary.select('[title]')]
    assert wort in _glatt(summary) and any(f'Original: {roh}' in t for t in titel), (
        f'{fall}: {wort!r} mit „Original: {roh}“ fehlt: {_glatt(summary)!r} {titel}')


def _e8_sauber(dom, slug):
    panel = dom.select_one('[id^="p-"]')
    assert not panel.select('table'), f'{slug}: alte Tabelle steht noch da'
    assert not panel.select('script'), f'{slug}: Daten werden als HTML ausgeführt'
    assert 'fett' not in [b.get_text() for b in panel.select('.detail-liste b')], f'{slug}: Daten als HTML'
    assert not re.search(r'\b(None|null|undefined)\b|<nil>', _glatt(panel)), f'{slug}: Leerwert sichtbar'


def _e8_tag(iso, text, fall):
    jahr, monat, tag = iso.split('-')
    assert iso in text or f'{tag}.{monat}.{jahr}' in text, f'{fall}: Tag {iso} in {text!r}'


def _e8_suche(page, faelle, gesamt, slug):
    for suche, soll in faelle:
        page.fill('input[type=search]', suche)
        assert sorted(_sichtbare_eintraege(page)) == sorted(soll), f'{slug}: Suche {suche!r}'
        zaehler = page.locator('output.dl-zaehler').inner_text().strip()
        assert re.match(rf'{len(soll)} von {gesamt} \S', zaehler), f'{slug}: Zähler {zaehler!r} bei {suche!r}'
    page.fill('input[type=search]', '')


def _e8_wahl(page, ident, wort, texte, slug):
    selektor = f'select.dl-filter[data-auswahl="{ident}"]'
    assert page.locator(f'{selektor}[aria-label="{wort}"]').count() == 1, f'{slug}: Auswahl {wort!r} fehlt'
    optionen = _auswahl(page, selektor)
    assert optionen[0][0] == '' and sorted(t for _, t in optionen[1:]) == sorted(texte), f'{slug}: {optionen}'
    return selektor


def _e8_offen(e2, slug):
    page_fehler = []

    @contextmanager
    def kontext():
        with _browser() as page:
            _e4_oeffnen(page, e2, slug, page_fehler)
            yield page
            assert page.evaluate('() => window.__xss') is None, f'{slug}: Daten ausgeführt'
        assert not page_fehler, page_fehler
    return kontext()


def test_leere_systemliste_zeigt_keine_eintraege(e2):
    """Beispiel 12: bei leerer Systemliste behalten die Kacheln Top-5 und Last-Kennzahlen ihren Block mit dem Satz.

    Nächster: test_w12_system_dienste_listen (gefüllte Listen);
    nur neu: cockpit.js entfernt den Block und es bleibt eine Lücke; oder die Korrektur behält auch Blöcke, die nur
    „Quelle liefert dazu nichts“ tragen (die verhalten sich wie bisher).
    Grenze: Fixture-Daten; Aussehen prüft Hans.
    """
    leer = dict(_e8_system(), top_cpu=[], top_ram=[], laufwerke=[])
    ohne = dict(leer)
    del ohne['laufwerke']
    fehler, gesehen = [], []
    for daten, pruefen in ((leer, True), (ohne, False)):
        with _e8_daten(e2, pruefen=pruefen, system=daten) as erzeugt, _browser() as page:
            page.on('pageerror', lambda e: fehler.append(str(e)))

            def aktuell(page=page, erzeugt=erzeugt):
                page.goto(f'{e2.url}/uebersicht')
                page.wait_for_selector('[data-id="sy_top5"].ks-kompakt', state='attached')
                page.wait_for_selector('[data-id="sy_kenn"].ks-kompakt', state='attached')
                return page.locator('#p-sy_kenn').get_attribute('data-erzeugt') == erzeugt

            bestand.warte_auf(aktuell, 'Startseite zeigt die Fixture-Daten nicht')
            # textContent statt innerText: der Bereich kann zugeklappt sein; entfernte Blöcke fehlen auch hier.
            gesehen.append({k: ' '.join(page.locator(f'#p-{k}').text_content().split()) for k in ('sy_top5', 'sy_kenn')})
    assert not fehler, fehler
    voll, luecke = gesehen
    assert (voll['sy_top5'].count('Keine Einträge.'), voll['sy_kenn'].count('Keine Einträge.')) == (2, 1), (
        f'leere Liste ohne Satz: {voll}')
    for wort in ('CPU in Kernen (Top 5)', 'RAM in GB (Top 5)'):
        assert wort in voll['sy_top5'], f'Block ohne Namen: {wort}'
    assert 'Freie Laufwerke in GB' in voll['sy_kenn'], voll['sy_kenn']
    assert 'Freie Laufwerke in GB' not in luecke['sy_kenn'], 'Block ohne Quelle verhält sich anders als bisher'


JS_E8_OHNE_SPALTE = r"""spalten => [...document.querySelectorAll('.detail-liste details.dl-eintrag > summary')].map(s => {
    const stuecke = [];
    for (const e of [s, ...s.querySelectorAll('*')]) {
        const stil = getComputedStyle(e);
        if (!e.getClientRects().length || stil.visibility === 'hidden') continue;
        for (const art of ['::before', '::after']) {
            const p = getComputedStyle(e, art);
            if (p.content === 'none' || p.content === 'normal' || p.display === 'none' || p.visibility === 'hidden') continue;
            stuecke.push((p.content.match(/"([^"]*)"/g) || []).map(x => x.slice(1, -1)).join(''));
        }
        for (const n of e.childNodes) if (n.nodeType === 3) stuecke.push(n.textContent);
    }
    const klein = stuecke.map(t => t.trim().toLocaleLowerCase('de'));
    return spalten.filter(w => { const soll = w.toLocaleLowerCase('de');
        return !klein.some(t => t === soll || t.startsWith(soll + ':')); });
})"""


def _e8_schmal_pruefen(e2, seiten):
    """seiten = [(slug, Spaltennamen)]: bei 400 px steht in jeder Kurzzeile jeder Spaltenname sichtbar."""
    maengel, fehler = [], []
    with _browser(viewport={'width': 400, 'height': 900}) as page:
        for slug, spalten in seiten:
            _e4_oeffnen(page, e2, slug, fehler)
            fehlend = page.evaluate(JS_E8_OHNE_SPALTE, spalten)
            assert fehlend, f'{slug}: Testaufbau, keine Einträge'
            schlecht = [f for f in fehlend if f]
            if schlecht:
                maengel.append(f'{slug}: {len(schlecht)} von {len(fehlend)} Kurzzeilen ohne {schlecht[0]}')
            breite = page.evaluate('() => document.documentElement.scrollWidth')
            if breite > 401:
                maengel.append(f'{slug}: waagerechter Überlauf ({breite} px)')
    assert not fehler, fehler
    assert not maengel, maengel


def test_e8_rest_spaltennamen_e7_bei_400px(e2):
    """W14 E8 Punkt 1.1: auf den vier E7-Seiten stehen im schmalen Fenster die Spaltennamen neben den Werten.

    Nächster: test_schmale_klartext_liste_ohne_alter_bleibt_lesbar (Breiten, ohne Spaltennamen);
    nur neu: die Kopfzeile ist ausgeblendet und die Werte stehen ohne Namen untereinander; Überlauf.
    Grenze: 400 px, Edge; ob Name und Wert gut lesbar sind, prüft Hans.
    """
    with _e7_daten(e2):
        _e8_schmal_pruefen(e2, [(E7_TAB, ['Routine', 'Status', 'Letzter Lauf', 'Eingeschränkt']),
                                (E7_MELD, ['Seit', 'Routine', 'Text']), (E7_ALLE, _e8_e7_alle_spalten(e2)),
                                (E7_GRAPH, ['Welle', 'Ticket', 'Stand', 'Jüngster Start'])])


def _e8_e7_alle_spalten(e2):
    """Die Spaltennamen von ro_alle stehen nicht im E7-Vertrag; maßgeblich ist die Kopfzeile der Seite selbst."""
    namen = [n.get_text(strip=True) for n in _e4_dom(e2, E7_ALLE).select('.dl-spalten > span')]
    assert len([n for n in namen if n]) >= 2, f'ro_alle: Kopfzeile ohne Spaltennamen {namen}'
    return [n for n in namen if n]


def test_e8_rest_offener_lauf_bleibt_wenn_aelterer_endet(e2):
    """W14 E8 Punkt 1.2: die Läufe werden an lauf_id wiedererkannt, nicht am wievielten Vorkommen.

    Nächster: test_e7_gleiche_welle_oeffnet_nur_den_gewaehlten_lauf (beide Läufe bleiben);
    nur neu: endet der ältere Lauf, klappt der gelesene jüngere zu, oder der jüngere geht an seiner Stelle auf.
    Grenze: ein Ordner, eine Welle; Test-Uhr.
    """
    g = _e7_graph()
    alt, neu = dict(g['laeufe'][1]), dict(g['laeufe'][1])
    alt.update(lauf_id='lauf-alt', stand='laeuft', text='D:/arbeit/haupt: Prozess lebt, alter Lauf')
    neu.update(lauf_id='lauf-neu', stand='laeuft', text='D:/arbeit/haupt: Prozess lebt, neuer Lauf')
    vorher, nachher = dict(g, laeufe=[alt, neu]), dict(g, laeufe=[neu])
    fehler, falsch = [], []
    for platz, soll, fall in ((1, [0], 'jüngerer geöffnet'), (0, [], 'älterer geöffnet')):
        with _e7_daten(e2, graph=vorher), _browser() as page:
            page.clock.install()
            _e4_oeffnen(page, e2, E7_GRAPH, fehler)
            _e7_oeffne_platz(page, 'gl_tab', platz)
            assert page.evaluate(JS_E7_OFFENE_PLAETZE) == [platz], 'Aufbau'
            _e7_nachschreiben(e2, nachher, E7_GRAPH, 'graph')
            _e7_neu_laden(page)
            assert page.locator('#p-gl_tab details.dl-eintrag').count() == 1, 'Aufbau: neuer Stand nicht geladen'
            offen = page.evaluate(JS_E7_OFFENE_PLAETZE)
            if offen != soll:
                falsch.append(f'{fall}: offen {offen} statt {soll}')
    assert not fehler, fehler
    assert not falsch, falsch


def test_e8_rest_ro_alle_detail_nennt_quelle(e2):
    """W14 E8 Punkt 1.3: auf ro_alle-detail steht wieder die Herkunfts-Zeile.

    Nächster: test_e7_kein_feld_fehlt_gegenueber_vorher (vergleicht Werte, nicht diesen Satz);
    nur neu: die Zeile fehlt auf der Detailseite oder steht doppelt. Grenze: Wortlaut wie auf der Startseite.
    """
    satz = 'Quelle: Orcas Lauf-Liste und Karte der Außerhalb-Routinen'
    with _e7_daten(e2):
        panel = _glatt(_e4_dom(e2, E7_ALLE).select_one('[id^="p-"]'))
        start = _glatt(_dom(bestand.kachel_html(bestand.http(f'{e2.url}/api/pages/uebersicht/content/'), 'ro_alle')))
    assert panel.count(satz) == 1, f'ro_alle-detail: Herkunft {panel.count(satz)}-mal'
    assert satz in start, 'Startseite hat die Herkunft verloren'


def _e8_mut_gruppen(zeilen, folge):
    namen = list(dict.fromkeys(zeilen[i]['ziel'] for i in folge))
    return [[n, [i for i in folge if zeilen[i]['ziel'] == n]] for n in namen]


def _e8_pruefen_mut(e2):
    d = _e8_mut()
    z = d['verlauf']
    dom = _e8_dom(e2, E8_MUT)
    _e6_spalten(dom, E8_SPALTEN[E8_MUT], E8_MUT)
    _e8_sauber(dom, E8_MUT)
    eintraege = _e8_eintraege(dom, E8_MUT, len(z))
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'te_mut Platz {i}'
        summary = _glatt(e.select_one('summary'))
        _e6_zeit(zeile['datum'], summary, fall)
        for wert in (zeile['ziel'], E8_Z_MUT[zeile['status']][0], zeile['quote_text']):
            assert wert in summary, f'{fall}: {wert!r} fehlt in {summary!r}'
        assert _e8_feld(e, 'Commit') == zeile['commit'], fall
        for titel, schluessel in (('Mutanten', 'mutanten'), ('getötet', 'getoetet'), ('überlebt', 'ueberlebt'),
                                  ('Zeitüberschreitung', 'zeitueberschreitung'), ('Fehler', 'fehler')):
            soll = '–' if zeile[schluessel] is None else str(zeile[schluessel])
            assert _e8_feld(e, titel) == soll, f'{fall}: {titel} {_e8_feld(e, titel)!r} statt {soll!r}'
        assert _e8_feld(e, 'Δ Quote') == zeile['delta_text'], fall
        assert _e8_feld(e, 'Dauer (s)') == f'{zeile["dauer_s"]:.0f}', fall
    alle = list(range(len(z)))
    zeit = [x['datum'] for x in z]
    neu = sorted(alle, key=lambda i: zeit[i], reverse=True)
    folgen = {'neu': neu, 'alt': neu[::-1], 'ziel': sorted(alle, key=lambda i: z[i]['ziel'])}
    with _e8_offen(e2, E8_MUT) as page:
        optionen = _auswahl(page, 'select.dl-reihenfolge')
        assert [w for w, _ in optionen] == ['neu', 'alt', 'ziel'] and page.input_value('select.dl-reihenfolge') == 'neu'
        for wert in ('neu', 'alt', 'ziel', 'neu'):
            page.select_option('select.dl-reihenfolge', wert)
            assert page.evaluate(JS_E7_GRUPPEN) == _e8_mut_gruppen(z, folgen[wert]), f'Gruppen {wert}'
        knopf = page.locator('button.dl-ansicht[data-ansicht="alter"]')
        assert knopf.inner_text().strip().casefold() == 'alle nach alter'
        knopf.click()
        for wert in ('neu', 'alt', 'ziel'):
            page.select_option('select.dl-reihenfolge', wert)
            assert _sichtbare_eintraege(page) == folgen[wert], f'flach {wert}'
        page.click('button.dl-ansicht[data-ansicht="ticket"]')
        b = [i for i in alle if z[i]['ziel'] == 'welle_merge_schmal']
        _e8_suche(page, [('schrumpf', [i for i in alle if i not in b]), (z[7]['commit'], [7]),
                         ('job_ausgefallen', [i for i in alle if z[i]['status'] == 'job_ausgefallen'])], len(z), E8_MUT)
        ziel = _e8_wahl(page, 'ziel', 'Ziel', ['schrumpf_pruefung', 'welle_merge_schmal'], E8_MUT)
        status = _e8_wahl(page, 'status', 'Status', {E8_Z_MUT[x['status']][0] for x in z}, E8_MUT)
        page.select_option(ziel, 'welle_merge_schmal')
        assert sorted(_sichtbare_eintraege(page)) == b
        page.select_option(status, 'ok')
        assert sorted(_sichtbare_eintraege(page)) == [i for i in b if z[i]['status'] == 'ok']


def _e8_quar_zeilen(d):
    return [dict(x, art='Datei') for x in d['datei_zeilen']] + [dict(x, art='Einzeltest') for x in d['test_zeilen']]


def _e8_pruefen_quar(e2):
    z = _e8_quar_zeilen(_e8_quar())
    dom, eintraege = _e4_liste(e2, E8_QUAR, len(z))
    _e6_spalten(dom, E8_SPALTEN[E8_QUAR], E8_QUAR)
    _e8_sauber(dom, E8_QUAR)
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'te_quar Platz {i}'
        summary = _glatt(e.select_one('summary'))
        for wert in (zeile['art'], zeile['pfad'], zeile['grund']):
            assert wert in summary, f'{fall}: {wert!r} fehlt in {summary!r}'
        assert _e8_feld(e, 'wieder rein wenn') == zeile['wieder_rein_wenn'], fall
        if zeile['art'] == 'Einzeltest':
            assert (_e8_feld(e, 'Test'), _e8_feld(e, 'zuständig')) == (zeile['test'], zeile['zustaendig']), fall
            _e8_tag(zeile['bis'], _e8_feld(e, 'bis') or '', fall)
        else:
            assert [_e8_feld(e, t) for t in ('Test', 'zuständig', 'bis')] == [None] * 3, f'{fall}: leere Testfelder'
    alle = list(range(len(z)))
    frist = sorted(alle, key=lambda i: (z[i].get('bis') is None, z[i].get('bis') or ''))
    with _e8_offen(e2, E8_QUAR) as page:
        _e7_reihenfolge(page, [('frist', frist), ('pfad', sorted(alle, key=lambda i: z[i]['pfad']))])
        _e8_suche(page, [('test_dock.py', [2]), ('test_boje_fall', [4]), ('datei-grund test_anker', [1]),
                         ('gruppe winde', [5])], len(z), E8_QUAR)
        art = _e8_wahl(page, 'art', 'Art', ['Datei', 'Einzeltest'], E8_QUAR)
        page.select_option(art, label='Einzeltest')
        assert sorted(_sichtbare_eintraege(page)) == [3, 4, 5, 6]
        page.select_option(art, label='Datei')
        assert sorted(_sichtbare_eintraege(page)) == [0, 1, 2]


def _e8_pruefen_ci(e2):
    z = _e8_ci()['laeufe']
    dom, eintraege = _e4_liste(e2, E8_CI, len(z))
    _e6_spalten(dom, E8_SPALTEN[E8_CI], E8_CI)
    _e8_sauber(dom, E8_CI)
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'te_ci Platz {i}'
        summary = _glatt(e.select_one('summary'))
        _e6_zeit(zeile['zeit'], summary, fall)
        assert E8_Z_CI[zeile['ergebnis']][0] in summary and zeile['titel'] in summary, f'{fall}: {summary!r}'
        links = [(a['href'], 'Original öffnen' in a.get_text()) for a in e.select('a[href]')]
        assert links == [(zeile['url'], True)], f'{fall}: {links}'
    assert dom.select(f'[id^="p-"] a[href="{E8_CI_LINK}"]'), 'Link auf alle CI-Läufe fehlt'
    alle = list(range(len(z)))
    neu = sorted(alle, key=lambda i: z[i]['zeit'], reverse=True)
    with _e8_offen(e2, E8_CI) as page:
        _e7_reihenfolge(page, [('neu', neu), ('alt', neu[::-1])])
        _e8_suche(page, [('charlie', [2]), ('in_progress', [5])], len(z), E8_CI)
        wahl = _e8_wahl(page, 'ergebnis', 'Ergebnis', {E8_Z_CI[x['ergebnis']][0] for x in z}, E8_CI)
        page.select_option(wahl, 'failure')
        assert sorted(_sichtbare_eintraege(page)) == [2, 6]


def _e8_pruefen_kenn(e2):
    z = _e8_system()['laufwerke']
    dom, eintraege = _e4_liste(e2, E8_KENN, len(z))
    _e6_spalten(dom, E8_SPALTEN[E8_KENN], E8_KENN)
    _e8_sauber(dom, E8_KENN)
    for i, zeile in enumerate(z):
        summary = _glatt(eintraege[i].select_one('summary'))
        assert zeile['laufwerk'] in summary and _hat_zahl(summary, f'{zeile["frei_gb"]:.1f}'), summary
    alle = list(range(len(z)))
    with _e8_offen(e2, E8_KENN) as page:
        _e7_reihenfolge(page, [('laufwerk', sorted(alle, key=lambda i: z[i]['laufwerk'].casefold())),
                               ('wenig', sorted(alle, key=lambda i: z[i]['frei_gb'])),
                               ('viel', sorted(alle, key=lambda i: z[i]['frei_gb'], reverse=True))])
        _e8_suche(page, [('harddisk', [2]), ('f:', [3])], len(z), E8_KENN)
        assert page.locator('select.dl-filter').count() == 0, 'sy_kenn hat keine Auswahl'


def _e8_dienst_zeilen(d):
    wort = {'up': 'oben', 'down': 'unten'}
    return ([{'art': 'Dienst', 'name': x['name'], 'lage': x['lage'], 'wort': x['lage'], 'info': x['info']}
             for x in d['dienste']]
            + [{'art': 'Prometheus-Auftrag', 'name': x['job'], 'lage': x['lage'], 'wort': wort.get(x['lage'], x['lage']),
                'info': x['info'], 'intervall': x['intervall'], 'scrape_s': x['scrape_s']} for x in d['prometheus_jobs']])


def _e8_pruefen_dienste(e2):
    z = _e8_dienst_zeilen(_e8_system())
    dom, eintraege = _e4_liste(e2, E8_DIENSTE, len(z))
    _e6_spalten(dom, E8_SPALTEN[E8_DIENSTE], E8_DIENSTE)
    _e8_sauber(dom, E8_DIENSTE)
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'sy_dienste {zeile["name"]}'
        summary = _glatt(e.select_one('summary'))
        assert zeile['art'] in summary and zeile['name'] in summary, f'{fall}: {summary!r}'
        _e8_original(e, zeile['lage'], zeile['wort'], fall)
        assert zeile['info'] in _glatt(e), f'{fall}: Info fehlt'
        if zeile['art'] == 'Dienst':
            assert _e8_feld(e, 'Intervall') is None and _e8_feld(e, 'Scrape-Dauer (s)') is None, fall
        else:
            assert (_e8_feld(e, 'Intervall'), _e8_feld(e, 'Scrape-Dauer (s)')) == (
                zeile['intervall'], str(zeile['scrape_s'])), fall
    panel = dom.select_one('[id^="p-"]')
    assert E8_RAM_SATZ in _glatt(panel), 'RAM-Satz fehlt'
    assert not [h for h in E8_LINKS if not panel.select(f'a[href="{h}"]')], 'Dashboard-Links fehlen'
    alle = list(range(len(z)))
    name = [x['name'].casefold() for x in z]
    with _e8_offen(e2, E8_DIENSTE) as page:
        # W14 E10: unten, ohne klare Lage, oben (vorher „unten zuerst, dann Name“, Unbekannte zwischen den Gesunden).
        _e7_reihenfolge(page, [('lage', sorted(alle, key=lambda i: (
            {'unten': 0, 'oben': 2}.get(z[i]['wort'], 1), name[i]))),
                               ('name', sorted(alle, key=lambda i: name[i]))])
        unten = [i for i in alle if z[i]['wort'] == 'unten']
        _e8_suche(page, [('funkturm', [4]), ('unten', unten), ('meldung wsl', [9])], len(z), E8_DIENSTE)
        art = _e8_wahl(page, 'art', 'Art', ['Dienst', 'Prometheus-Auftrag'], E8_DIENSTE)
        lage = _e8_wahl(page, 'lage', 'Lage', {x['wort'] for x in z}, E8_DIENSTE)
        page.select_option(lage, label='unten')
        assert sorted(_sichtbare_eintraege(page)) == unten, 'Lage gilt für Dienste und Aufträge'
        page.select_option(art, label='Prometheus-Auftrag')
        assert sorted(_sichtbare_eintraege(page)) == [i for i in unten if i >= 6]


def test_e8_listen_alle_erreichbar_suche_reihenfolge(e2):
    """Beispiel 8, fünf Seiten: alle Einträge der Quelle mit allen Feldern, Suche, Reihenfolge, Auswahl.

    Nächster: test_routinen_und_laeufe_listen_alle_erreichbar (andere Seiten);
    nur neu: Einträge oder Felder fehlen, Striche werden 0, falsche Vorgabe oder Sortierung, Suche oder Auswahl
    verlieren Einträge, Dienste und Prometheus-Aufträge nicht in einer Liste, Links oder RAM-Satz fehlen.
    Grenze: Fixture-Daten; Tempo und Lesbarkeit prüft er nicht.
    """
    with _e8_daten(e2):
        _e8_pruefen_mut(e2)
        _e8_pruefen_quar(e2)
        _e8_pruefen_ci(e2)
        _e8_pruefen_kenn(e2)
        _e8_pruefen_dienste(e2)


def _e8_karte(kopf, pfad, slug, *woerter, zahl=None):
    text = _glatt(_feld(kopf, pfad, slug))
    assert re.search('[A-Za-zÄÖÜäöü]{3}', text), f'{slug}: {pfad} ohne Wort: {text!r}'
    for wort in woerter:
        assert wort.casefold() in text.casefold(), f'{slug}: {pfad} ohne {wort!r}: {text!r}'
    if zahl is not None:
        assert _hat_zahl(text, zahl), f'{slug}: {pfad} ohne {zahl}: {text!r}'
    return text


def test_e8_kopfkarten(e2):
    """Beispiel 8, „Kopf, Kennzahlen“: Zahlen aus der Quelle; fehlender Wert oder Ausfall nie als 0.

    Nächster: test_kopfkarten_routinen_und_laeufe (andere Seiten);
    nur neu: Karten fehlen oder zählen falsch (Ziele, Dateien, oben/unten), Alter fehlt, fehlender Wert oder
    ausgefallene Quelle erscheint als 0 oder „Keine Einträge.“.
    Grenze: Fixture-Daten; Aussehen prüft Hans.
    """
    mut, ci = _e8_mut(), _e8_ci()
    with _e8_daten(e2, tests_quarantaene=_e8_quar(defekte=2)):
        kopf = _e8_dom(e2, E8_MUT).select_one('.detail-kopf')
        _e8_karte(kopf, 'daten.zeilen_gesamt', E8_MUT, zahl=14)
        _e8_karte(kopf, 'daten.ziele', E8_MUT, 'Ziel', zahl=2)
        _e6_zeit(mut['juengste_zeile'], _e8_karte(kopf, 'daten.juengste_zeile', E8_MUT), 'jüngste Zeile')
        for feld in ('erstellt', 'laeuft_ab'):
            _e6_zeit(mut['artefakt'][feld], _e8_karte(kopf, f'daten.artefakt.{feld}', E8_MUT), feld)
        kopf = _e8_dom(e2, E8_QUAR).select_one('.detail-kopf')
        _e8_karte(kopf, 'daten.datei_zeilen', E8_QUAR, 'Datei', zahl=3)
        _e8_karte(kopf, 'daten.test_zeilen', E8_QUAR, zahl=4)
        _e8_karte(kopf, 'daten.defekte_anzahl', E8_QUAR, 'defekt', zahl=2)
        _e6_zeit(_e8_quar()['liste_geaendert'], _e8_karte(kopf, 'daten.liste_geaendert', E8_QUAR), 'Liste')
        kopf = _e8_dom(e2, E8_CI).select_one('.detail-kopf')
        for k, n in ci['zaehlung'].items():
            _e8_karte(kopf, f'daten.zaehlung.{k}', E8_CI, E8_Z_CI.get(k, (k,))[0], zahl=n)
        letzter = ci['letzter_aussagekraeftiger']
        karte = _feld(kopf, 'daten.letzter_aussagekraeftiger', E8_CI)
        _e6_zeit(letzter['zeit'], _glatt(karte), 'letzter Lauf')
        assert E8_Z_CI[letzter['ergebnis']][0] in _glatt(karte) and letzter['titel'] in _glatt(karte), _glatt(karte)
        assert kopf.select(f'a[href="{letzter["url"]}"]'), 'letzter Lauf ohne Link'
        kopf = _e8_dom(e2, E8_KENN).select_one('.detail-kopf')
        for pfad, zahl in (('zeit_ueber_90_24h_prozent', '4.98'), ('ruhe_cpu_24h_prozent', '47.98'),
                           ('zeit_ueber_90_7t_prozent', '3.76'), ('freier_ram_gb', '74.24')):
            _e8_karte(kopf, f'daten.{pfad}', E8_KENN, zahl=zahl)
        starts = _e8_karte(kopf, 'daten.wartende_starts', E8_KENN, 'Start')
        assert re.search(r'(?<![\d.:])4(\.0+)?(?![\d])', starts), starts
        kopf = _e8_dom(e2, E8_DIENSTE).select_one('.detail-kopf')
        for pfad, wort, zahl in (('dienste.oben', 'oben', 3), ('dienste.unten', 'unten', 2),
                                 ('prometheus_jobs.oben', 'oben', 5), ('prometheus_jobs.unten', 'unten', 1)):
            _e8_karte(kopf, f'daten.{pfad}', E8_DIENSTE, wort, zahl=zahl)
        _e8_karte(kopf, 'daten.prometheus_serien', E8_DIENSTE, 'Serien', zahl=211659)
        with _browser() as page:
            for slug, pfad in ((E8_MUT, 'daten.juengste_zeile'), (E8_QUAR, 'daten.liste_geaendert'),
                               (E8_CI, 'daten.letzter_aussagekraeftiger')):
                page.goto(f'{e2.url}/{slug}')
                page.wait_for_function("""p => /(Alter|vor|seit)\\s*\\d|\\d+\\s*(Tag|Std|Stunde|Min)|heute|gestern/.test(
                    document.querySelector(`.detail-kopf [data-feld="${p}"]`)?.textContent || '')""", arg=pfad)
    ohne = dict(_e8_system(), zeit_ueber_90_24h_prozent=None, freier_ram_gb=None, wartende_starts=None,
                prometheus_serien=None)
    leer_ci = dict(_e8_ci(), letzter_aussagekraeftiger=None)
    with _e8_daten(e2, system=ohne, tests_ci=leer_ci):
        for slug, pfade in ((E8_KENN, ('zeit_ueber_90_24h_prozent', 'freier_ram_gb', 'wartende_starts')),
                            (E8_DIENSTE, ('prometheus_serien',))):
            kopf = _e8_dom(e2, slug).select_one('.detail-kopf')
            for pfad in pfade:
                text = _glatt(_feld(kopf, f'daten.{pfad}', slug))
                assert 'nicht ermittelt' in text or 'Quelle liefert dazu nichts' in text, f'{pfad}: {text!r}'
                assert not re.search(r'(?<![\d.:])0([.,]0+)?(?![\d.:])', text), f'{pfad}: 0 statt Lücke {text!r}'
        kopf = _e8_dom(e2, E8_CI).select_one('.detail-kopf')
        assert 'Noch kein aussagekräftiger Lauf' in _glatt(kopf)
    for quelle in ('mutation_trend', 'tests_quarantaene', 'tests_ci', 'system'):
        with _quelle_ersetzt(e2, quelle, None):
            for slug in (s for s in E8_SEITEN if E8_QUELLE[s] == quelle):
                dom = _e7_ausgefallen(e2, slug)
                kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf {_glatt(kopf)[-200:]!r}'
                assert 'Bestand nicht ermittelt' in panel and 'Keine Einträge.' not in panel, f'{slug}: {panel[:200]!r}'
                assert not [b for b in kopf.select('.dk-kennzahl b') if b.get_text(strip=True).startswith('0')], slug
                assert not dom.select('.dl-eintrag') and not re.search(r'\b0 von 0\b', _glatt(dom)), slug


def test_e8_te_mut_gruppen_je_ziel_und_striche(e2):
    """W14 „Nichts wird gelöscht“, te_mut: Gruppe je Ziel mit allen Zeilen, Striche statt 0, Sätze und Link bleiben.

    Nächster: test_te_mut_nicht_ok_zeilen_sind_grau_mit_strich_nie_null_zweites_ziel_unberuehrt (alte Tabelle);
    nur neu: Zeilen ohne Gruppe oder im falschen Ziel, „ältere Einträge“ beim falschen Ziel, 0 statt Strich,
    leerer Verlauf ohne Sätze, alte Hülle sieht wie „keine Einträge“ aus.
    Grenze: Fixture-Daten; Grau-Darstellung prüft Hans.
    """
    daten = _e8_mut()
    with _e8_daten(e2):
        dom = _e8_dom(e2, E8_MUT)
        gruppen = dom.select(GRUPPE)
        assert sorted(
            (g['data-nr'], int(g['data-anzahl']), len(g.select('.dl-eintrag'))) for g in gruppen) == [
            ('schrumpf_pruefung', 4, 4), ('welle_merge_schmal', 8, 8)]
        for g in gruppen:
            assert g.has_attr('open') and g['data-nr'] in _glatt(g.select_one('summary')), g['data-nr']
            assert 'ältere Einträge' not in _glatt(g), f'{g["data-nr"]}: Hinweis noch in der Gruppe'
            for e in g.select('.dl-eintrag'):
                zeile = daten['verlauf'][int(e['data-pos'])]
                assert zeile['ziel'] == g['data-nr'], 'Eintrag in fremder Gruppe'
                if zeile['status'] != 'ok':
                    assert [_e8_feld(e, t) for t in ('Mutanten', 'getötet', 'überlebt', 'Zeitüberschreitung',
                                                     'Fehler', 'Δ Quote')] == ['–'] * 6, zeile['status']
        panel = dom.select_one('[id^="p-"]')
        assert E8_MUT_SATZ in _glatt(panel) and panel.select(f'a[href="{E8_MUT_LINK}"]'), 'Satz oder Workflow-Link fehlt'
        # E11d Runde 2, Vertrag geändert (Punkt 6): der Hinweis steht hinter der Liste, je Ziel einmal mit Zielname.
        satz = r'\d+ ältere Einträge im Verlauf, hier nicht gezeigt\.'
        assert re.findall(satz, _glatt(panel)) == ['2 ältere Einträge im Verlauf, hier nicht gezeigt.'], _glatt(panel)
        liste = panel.select_one('.detail-liste')
        hinweise = [p for p in liste.find_all_next('p') if re.search(satz, _glatt(p))
                    and p.find_parent(class_='detail-liste') is None]
        assert [(_glatt(p.parent.select_one('h3')), _glatt(p)) for p in hinweise] == [
            ('schrumpf_pruefung', '2 ältere Einträge im Verlauf, hier nicht gezeigt.')], hinweise
    with _e8_daten(e2, mutation_trend=_e8_mut_daten([])):
        panel = _e8_dom(e2, E8_MUT).select_one('[id^="p-"]')
        text = _glatt(panel)
        assert 'Verlauf leer' in text and 'noch keine Verlaufszeile' in _glatt(_e4_dom(e2, E8_MUT)), text
        assert E8_MUT_SATZ in text and not panel.select('.dl-eintrag, .dl-gruppe'), text
    alt = {k: v for k, v in daten.items() if k not in ('verlauf', 'gruppen')}
    with _e8_daten(e2, mutation_trend=alt):
        dom = _e4_dom(e2, E8_MUT)
        text = _glatt(dom.select_one('[id^="p-"]'))
        assert E8_ALT_HUELLE in text and 'Keine Einträge.' not in text, text[:300]
        assert not dom.select('.dl-eintrag') and E8_MUT_SATZ in text


def test_e8_te_quar_leerzustand_und_defekte(e2):
    """W14 E8 „te_quar mit Leerzustand“: leer ist ein Satz und eine echte 0; Defekt-Meldungen und Hinweis bleiben.

    Nächster: test_w12_bereich6_listen_und_kopfzahlen (Startseite mit Einträgen);
    nur neu: leere Quarantäne als Lücke oder Ausfall, verlorener Hinweis-Satz, verlorene oder ausgeführte
    Defekt-Meldung. Grenze: Fixture-Daten.
    """
    leer = dict(_e8_quar(), datei_zeilen=[], test_zeilen=[])
    hinweis = 'Quarantäne ist nicht der heutige Rot-Stand'
    with _e8_daten(e2, tests_quarantaene=leer):
        dom = _e8_dom(e2, E8_QUAR)
        kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
        assert 'Keine Einträge.' in panel and hinweis in panel and not dom.select('.dl-eintrag'), panel[:300]
        assert 'Bestand nicht ermittelt' not in _glatt(dom) and 'defekte Zeilen' not in panel
        _e8_karte(kopf, 'daten.datei_zeilen', E8_QUAR, zahl=0)
        _e8_karte(kopf, 'daten.test_zeilen', E8_QUAR, zahl=0)
    daten = _e8_quar(defekte=2)
    with _e8_daten(e2, tests_quarantaene=daten):
        dom = _e8_dom(e2, E8_QUAR)
        panel = dom.select_one('[id^="p-"]')
        text = _glatt(panel)
        for satz in ('Quarantäne unvollständig: 2 defekte Zeilen.', *daten['hinweise'], hinweis):
            assert satz in text, f'{satz!r} fehlt'
        assert not panel.select('script'), 'Defekt-Meldung wird ausgeführt'
        _e8_eintraege(dom, E8_QUAR, 7)


def test_e8_systemwerte_als_wort_und_laufwerk_gerundet(e2):
    """W14 E8 „Laufwerke gerundet mit Original im Tooltip“, Dienste: Lage als Wort mit Original.

    Nächster: test_w12_system_dienste_listen (alte Tabellen mit Rohwerten);
    nur neu: ungerundete Zahl sichtbar, Original im Tooltip fehlt, „up/down“ statt Wort, „unknown“ verschluckt.
    Grenze: Fixture-Werte; die Rundung genau auf der Hälfte prüft er nicht.
    """
    with _e8_daten(e2):
        _, eintraege = _e4_liste(e2, E8_KENN, 5)
        for i, z in enumerate(_e8_system()['laufwerke']):
            summary = eintraege[i].select_one('summary')
            assert _hat_zahl(_glatt(summary), f'{z["frei_gb"]:.1f}'), _glatt(summary)
            assert str(z['frei_gb']) not in _glatt(eintraege[i]), f'{z["laufwerk"]}: ungerundet sichtbar'
            titel = [t.get('title') or '' for t in summary.select('[title]')]
            assert any(f'Original: {z["frei_gb"]}' in t for t in titel), f'{z["laufwerk"]}: {titel}'
        zeilen = _e8_dienst_zeilen(_e8_system())
        _, eintraege = _e4_liste(e2, E8_DIENSTE, len(zeilen))
        for i, z in enumerate(zeilen):
            _e8_original(eintraege[i], z['lage'], z['wort'], z['name'])
            if z['lage'] in ('up', 'down'):
                sichtbar = _glatt(eintraege[i].select_one('summary')).replace(z['name'], '').replace(z['info'], '')
                assert not re.search(rf'\b{z["lage"]}\b', sichtbar), f'{z["name"]}: Rohwert sichtbar {sichtbar!r}'


def _e8_pille(node, roh, zustaende, fall):
    """Bekannter Zustand: genau ein Farbzeichen mit Wort, Farbe und Original. Unbekannt: Rohwert, keine Farbe."""
    farbig = [p for p in node.select('.pill') if p.has_attr('data-z') or E8_FARBEN & set(p.get('class', []))]
    if roh not in zustaende:
        assert roh in _glatt(node) and not farbig, f'{fall}: unbekannt {roh!r}: {_glatt(node)!r} {farbig}'
        return
    wort, farbe = zustaende[roh]
    ist = [(_glatt(p), p.get('data-z'), sorted(E8_FARBEN & set(p.get('class', []))), p.get('title')) for p in farbig]
    assert ist == [(wort, farbe, [farbe], f'Original: {roh}')], f'{fall}: {roh!r}: {ist} in {_glatt(node)!r}'


def _e8_wahl_werte(page, ident, soll, slug):
    """Auswahl: je Option (value, angezeigter Text), ohne die leere erste."""
    ist = _auswahl(page, f'select.dl-filter[data-auswahl="{ident}"]')[1:]
    assert sorted(map(tuple, ist)) == sorted(soll), f'{slug}: {ist}'


def _e8_zustand_ci():
    ci = _e8_ci()
    ci['laeufe'][3]['ergebnis'] = 'cancelled'
    ci['laeufe'][7]['ergebnis'] = 'timed_out'
    return _e8_zaehlen(ci)


def test_w16_rolle_planer_deutsch(e2):
    # Nachbar: test_kopfkarten_tickets_und_ideen; neu: rolle:planer und unbekannte Marke.
    tickets = _e6_tickets()
    tickets['zuletzt'][0]['marken'] = ['rolle:planer', 'unbekannte-probemarke']
    tickets['marken_zaehlung'] = {'rolle:planer': 1, 'unbekannte-probemarke': 1}
    with _e6_daten(e2, tickets=tickets):
        dom = _e4_dom(e2, E6_TICKETS)
        for roh, wort in (('rolle:planer', 'Rolle: Planer'),
                          ('unbekannte-probemarke', 'unbekannte-probemarke')):
            marken = dom.select(f'.dl-wortmarke[title="Original: {roh}"]')
            assert marken and all(_glatt(m) == wort for m in marken)
            verteilung = dom.select_one(f'.dk-verteilung [data-marke="{roh}"]')
            assert verteilung is not None and wort in _glatt(verteilung)
            assert verteilung.get('title') == f'Original: {roh}'
        assert 'rolle:planer' not in _glatt(dom.select_one('.detail-liste'))


def test_w16_ci_queued_deutsch(e2):
    # Nachbar: test_e8_zustand_als_wort_mit_farbe; neu: queued in Liste UND Auswahl.
    ci = _e8_ci()
    ci['laeufe'][0]['ergebnis'] = 'queued'
    with _e8_daten(e2, tests_ci=_e8_zaehlen(ci)):
        eintraege = _e8_eintraege(_e8_dom(e2, E8_CI), E8_CI, len(ci['laeufe']))
        _e8_pille(eintraege[0].select_one('summary'), 'queued', {'queued': ('wartet', 'mute')}, E8_CI)
        assert 'queued' not in _glatt(eintraege[0])
        with _e8_offen(e2, E8_CI) as page:
            optionen = _auswahl(page, 'select.dl-filter[data-auswahl="ergebnis"]')
            assert ['queued', 'wartet'] in optionen
            assert not any(wort == 'queued' for _, wort in optionen)
            page.select_option('select.dl-filter[data-auswahl="ergebnis"]', 'queued')
            assert _sichtbare_eintraege(page) == [0]


def test_e8_zustand_als_wort_mit_farbe(e2):
    """W14 E8 Nachtrag, „Zustand als Farbzeichen“: te_ci, te_mut, sy_dienste.

    Nächster: test_e8_systemwerte_als_wort_und_laufwerk_gerundet (nur Lage-Wort und Original, ohne Farbe);
    nur neu: Rohwort statt deutschem Wort, falsche oder fehlende Farbe, fehlendes Original, unbekannter Wert leer
    oder gefärbt, Suche findet nur Wort oder nur Rohwert, Auswahl zeigt Rohwert oder verliert ihn als value,
    Kopfkarten und letzter Lauf ohne Farbzeichen.
    Grenze: Fixture-Daten; Farbe an Klasse und data-z, der Farbton selbst bleibt Hans' Abnahme.
    """
    ci, mut, system = _e8_zustand_ci(), _e8_mut(), _e8_system()
    mut['verlauf'][1]['status'] = 'budget_gesperrt'
    mut['verlauf'][5]['status'] = 'halb_fertig'
    mut['ziele'][0]['eintraege'][1]['status'] = 'budget_gesperrt'
    mut['ziele'][1]['eintraege'][1]['status'] = 'halb_fertig'
    system['dienste'][3]['lage'] = 'wackelt'
    dienste = _e8_dienst_zeilen(system)
    laeufe, verlauf = ci['laeufe'], mut['verlauf']

    def plaetze(zeilen, feld, wert):
        return [i for i, z in enumerate(zeilen) if z[feld] == wert]

    # pruefen=False: das Schema lässt die unbekannten Werte nicht zu; die Seite muss sie trotzdem zeigen.
    with _e8_daten(e2, pruefen=False, tests_ci=ci, mutation_trend=mut, system=system):
        for slug, zeilen, feld, zustaende in ((E8_CI, laeufe, 'ergebnis', E8_Z_CI),
                                              (E8_MUT, verlauf, 'status', E8_Z_MUT),
                                              (E8_DIENSTE, dienste, 'wort', E8_Z_LAGE)):
            eintraege = _e8_eintraege(_e8_dom(e2, slug), slug, len(zeilen))
            for i, z in enumerate(zeilen):
                roh = z['lage'] if slug == E8_DIENSTE else z[feld]
                summary = eintraege[i].select_one('summary')
                if slug == E8_DIENSTE and roh in ('up', 'down'):
                    _e8_pille(summary, roh, {'up': E8_Z_LAGE['oben'], 'down': E8_Z_LAGE['unten']}, f'{slug} {i}')
                else:
                    _e8_pille(summary, roh, zustaende, f'{slug} {i}')
        kopf = _e8_dom(e2, E8_CI).select_one('.detail-kopf')
        for roh in ('success', 'failure', 'skipped'):
            _e8_pille(_feld(kopf, f'daten.zaehlung.{roh}', E8_CI), roh, E8_Z_CI, f'Kopfkarte {roh}')
        sonstige = _feld(kopf, 'daten.zaehlung.sonstige', E8_CI)
        _e8_karte(kopf, 'daten.zaehlung.sonstige', E8_CI, 'sonstige', zahl=ci['zaehlung']['sonstige'])
        assert not [n for n in sonstige.select('.pill, [data-z]')
                    if n.has_attr('data-z') or E8_FARBEN & set(n.get('class', []))], f'sonstige gefärbt: {sonstige}'
        _e8_pille(_feld(kopf, 'daten.letzter_aussagekraeftiger', E8_CI), 'failure', E8_Z_CI, 'letzter Lauf')

        with _e8_offen(e2, E8_CI) as page:
            for roh in ('success', 'failure', 'skipped', 'in_progress', 'cancelled'):
                soll = plaetze(laeufe, 'ergebnis', roh)
                _e8_suche(page, [(E8_Z_CI[roh][0], soll), (roh, soll)], len(laeufe), E8_CI)
            _e8_suche(page, [('timed_out', [7])], len(laeufe), E8_CI)
            _e8_wahl_werte(page, 'ergebnis', {(z['ergebnis'], E8_Z_CI.get(z['ergebnis'], (z['ergebnis'],))[0])
                                              for z in laeufe}, E8_CI)
            page.select_option('select.dl-filter[data-auswahl="ergebnis"]', label=E8_Z_CI['cancelled'][0])
            assert sorted(_sichtbare_eintraege(page)) == [3]
        with _e8_offen(e2, E8_MUT) as page:
            for roh in ('kein_bericht', 'unlesbar', 'budget_gesperrt', 'job_ausgefallen'):
                soll = plaetze(verlauf, 'status', roh)
                _e8_suche(page, [(E8_Z_MUT[roh][0], soll), (roh, soll)], len(verlauf), E8_MUT)
            _e8_suche(page, [('halb_fertig', [5])], len(verlauf), E8_MUT)
            _e8_wahl_werte(page, 'status', {(z['status'], E8_Z_MUT.get(z['status'], (z['status'],))[0])
                                            for z in verlauf}, E8_MUT)
            page.select_option('select.dl-filter[data-auswahl="status"]', label=E8_Z_MUT['budget_gesperrt'][0])
            assert sorted(_sichtbare_eintraege(page)) == [1]
        with _e8_offen(e2, E8_DIENSTE) as page:
            _e8_suche(page, [('oben', plaetze(dienste, 'wort', 'oben')), ('unten', plaetze(dienste, 'wort', 'unten')),
                             ('up', plaetze(dienste, 'lage', 'up')), ('down', plaetze(dienste, 'lage', 'down')),
                             ('wackelt', [3])], len(dienste), E8_DIENSTE)
            _e8_wahl_werte(page, 'lage', {(z['wort'], z['wort']) for z in dienste}, E8_DIENSTE)
    with _e8_daten(e2, tests_ci=dict(_e8_ci(), letzter_aussagekraeftiger=dict(_e8_ci()['laeufe'][1]))):
        kopf = _e8_dom(e2, E8_CI).select_one('.detail-kopf')
        _e8_pille(_feld(kopf, 'daten.letzter_aussagekraeftiger', E8_CI), 'success', E8_Z_CI, 'letzter Lauf')


def test_e8_prozentwerte_tragen_einheit(e2):
    """W14 E8 Nachtrag, sy_kenn: die drei CPU-Kopfkarten zeigen „%“ hinter der Zahl, ohne Zahl kein „%“.

    Nächster: test_e8_kopfkarten (nur die Zahlen, keine Einheit);
    nur neu: nackte Prozentzahl, „%“ hinter einer Lücke, „%“ an RAM oder Starts.
    Grenze: Fixture-Daten.
    """
    karten = (('zeit_ueber_90_24h_prozent', '4.98'), ('ruhe_cpu_24h_prozent', '47.98'),
              ('zeit_ueber_90_7t_prozent', '3.76'))
    with _e8_daten(e2):
        kopf = _e8_dom(e2, E8_KENN).select_one('.detail-kopf')
        ohne_einheit = {pfad: _glatt(_feld(kopf, f'daten.{pfad}', E8_KENN)) for pfad, zahl in karten
                        if not re.search(rf'(?<![\d.,]){zahl.replace(".", "[.,]")}\s*%',
                                         _glatt(_feld(kopf, f'daten.{pfad}', E8_KENN)))}
        assert not ohne_einheit, f'ohne „%“ hinter der Zahl: {ohne_einheit}'
        for pfad in ('freier_ram_gb', 'wartende_starts'):
            assert '%' not in _glatt(_feld(kopf, f'daten.{pfad}', E8_KENN)), f'{pfad}: „%“ falsch'
    with _e8_daten(e2, system=dict(_e8_system(), **{pfad: None for pfad, _ in karten})):
        kopf = _e8_dom(e2, E8_KENN).select_one('.detail-kopf')
        for pfad, _ in karten:
            text = _glatt(_feld(kopf, f'daten.{pfad}', E8_KENN))
            assert 'Quelle liefert dazu nichts' in text and '%' not in text, f'{pfad}: {text!r}'


def _e8_werte():
    """Je Seite (Feld, mögliche Schreibweisen); welche Angaben zählen, entscheidet der Vorher-Stand."""
    def formen(wert):
        if isinstance(wert, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT.*', wert):
            ort = _ortszeit(wert)
            return (wert, f'{ort:%d.%m.%Y %H:%M}', f'{ort:%d.%m.%Y, %H:%M}', f'{ort:%d.%m. %H:%M}')
        if isinstance(wert, str) and re.fullmatch(r'\d{4}-\d\d-\d\d', wert):
            jahr, monat, tag = wert.split('-')
            return (wert, f'{tag}.{monat}.{jahr}')
        if isinstance(wert, float):
            return (str(wert), f'{wert:.2f}', f'{wert:.1f}', f'{wert:.0f}')
        return (str(wert), {'up': 'oben', 'down': 'unten'}.get(wert, str(wert)))

    def zeilen(rows, felder):
        return [(f, formen(z[f])) for z in rows for f in felder]

    mut, quar, ci, s = _e8_mut(), _e8_quar(defekte=2), _e8_ci(), _e8_system()
    te_mut = zeilen(mut['verlauf'], ('datum', 'commit', 'status', 'quote_text', 'delta_text', 'ziel'))
    te_mut += [(f, formen(z[f])) for z in mut['verlauf'] for f in
               ('mutanten', 'getoetet', 'ueberlebt', 'zeitueberschreitung', 'dauer_s') if z[f] is not None]
    te_mut += [(f, formen(mut['artefakt'][f])) for f in ('erstellt', 'laeuft_ab')]
    te_mut += [('juengste_zeile', formen(mut['juengste_zeile'])), ('satz', (E8_MUT_SATZ,)),
               ('aelter', ('2 ältere Einträge im Verlauf, hier nicht gezeigt.',))]
    te_quar = (zeilen(quar['datei_zeilen'], ('pfad', 'grund', 'wieder_rein_wenn'))
               + zeilen(quar['test_zeilen'], ('pfad', 'grund', 'wieder_rein_wenn', 'test', 'zustaendig', 'bis')))
    te_quar += [('liste_geaendert', formen(quar['liste_geaendert'])), ('defekt', ('2 defekte Zeilen',)),
                ('satz', ('Quarantäne ist nicht der heutige Rot-Stand',))]
    te_quar += [('hinweise', (h,)) for h in quar['hinweise']]
    te_ci = zeilen(ci['laeufe'], ('zeit', 'ergebnis', 'titel'))
    te_ci += [(k, (k,)) for k in ci['zaehlung']] + [(k, formen(v)) for k, v in ci['zaehlung'].items()]
    kenn = [(k, formen(s[k])) for k in ('zeit_ueber_90_24h_prozent', 'ruhe_cpu_24h_prozent',
            'zeit_ueber_90_7t_prozent', 'freier_ram_gb')]
    kenn += [('wartende_starts', ('4', '4.0'))] + zeilen(s['laufwerke'], ('laufwerk', 'frei_gb'))
    dienste = zeilen(s['dienste'], ('name', 'lage', 'info'))
    dienste += zeilen(s['prometheus_jobs'], ('job', 'lage', 'intervall', 'scrape_s', 'info'))
    dienste += [('serien', ('211659', '211659.0')), ('satz', (E8_RAM_SATZ,))]
    return {E8_MUT: te_mut, E8_QUAR: te_quar, E8_CI: te_ci, E8_KENN: kenn, E8_DIENSTE: dienste}


def _e8_sichtbar(html):
    """Wie _e4_sichtbar, dazu die Tooltips (dort bleibt z. B. der ungerundete Wert) und die Quellen-Angabe."""
    text, links = _e4_sichtbar(html)
    dom = _dom(html)
    for weg in dom.select('details.alle-seiten, nav.dk-nachbarn, .dl-bedienung'):
        weg.decompose()
    titel = ' '.join(' '.join(n['title'].split()) for n in dom.select('[title]'))
    stand = dom.select_one('.dk-stand')
    quelle = re.search(r'Quelle: (\S+)', _glatt(stand)) if stand is not None else None
    return f'{text} | {titel}', links, quelle and quelle[1]


def test_e8_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """W14 „Nichts wird gelöscht“: jede heute gezeigte Angabe der fünf Seiten samt Quelle, Sätzen und Links bleibt.

    Absicherung: darf grün sein. Nächster: test_e7_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der fünf Seiten verliert beim Umbau Wert, Satz, Link oder Quellen-Zeile; die Startseiten-Kacheln
    der Bereiche 6 und 8 ändern sich. Vorher = Commit VOR_E8 auf denselben Daten. Grenze: Fixture-Daten; ob ein Wert
    beim richtigen Eintrag steht, prüfen die Tests davor; kurze Werte können zufällig anderswo stehen.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E8}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    werte, gefunden, fehlt = _e8_werte(), {}, []
    kacheln = ('te_quar', 'te_ci', 'te_mut', 'sy_top5', 'sy_kenn', 'sy_dienste')
    with _e8_daten(e2, tests_quarantaene=_e8_quar(defekte=2)) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E8_SEITEN:
            vorher, links, quelle = _e8_sichtbar(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt),
                                                                   f'{slug}: Vorher-Stand zeigt die Daten nicht'))
            nachher, neue_links, neue_quelle = _e8_sichtbar(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            gezeigt = [(f, v) for f, v in werte[slug] if _e7_steht(v, vorher)]
            gefunden[slug] = len(gezeigt)
            fehlt += [f'{slug}: {f} = {v[0]!r}' for f, v in gezeigt if not _e7_steht(v, nachher)]
            # E16 / V7: nur der beauftragte CI-Link wechselt, jeder andere Link bleibt Pflicht.
            if slug in (E8_CI, E8_DIENSTE) and bestand.E16_CI_ALT in links:
                links = (links - {bestand.E16_CI_ALT}) | {bestand.E16_CI_NEU}
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links) if h.startswith('http')]
            assert quelle, f'{slug}: Testaufbau ohne Quellen-Zeile'
            if neue_quelle != quelle:
                fehlt.append(f'{slug}: Quelle {neue_quelle!r} statt {quelle!r}')
        mindest = {E8_MUT: 90, E8_QUAR: 33, E8_CI: 32, E8_KENN: 12, E8_DIENSTE: 45}
        assert all(gefunden[s] >= n for s, n in mindest.items()), f'Testaufbau: Vorher-Stand fast leer {gefunden}'
        assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'

        def startseite(url):
            def lesen():
                html = bestand.http(f'{url}/api/pages/uebersicht/content/')
                teile = [bestand.kachel_html(html, k) for k in kacheln]
                marke = erzeugt.replace('+', '&#43;')
                return teile if all(f'data-erzeugt="{marke}"' in t for t in teile) else None
            return bestand.warte_auf(lesen, 'Startseite zeigt die Daten nicht')

        # E16 / V7: historisches Soll nur beim exakten href der beiden CI-Kacheln nachziehen.
        vorher_kacheln = [k.replace(f'href="{bestand.E16_CI_ALT}"', f'href="{bestand.E16_CI_NEU}"')
                          if ident in ('te_ci', 'sy_dienste') else k
                          for ident, k in zip(kacheln, startseite(alt_url), strict=True)]
        _e11_startseite_vergleichen(kacheln, startseite(e2.url), vorher_kacheln)


def test_e8_ausfall_zeigt_letzten_datenstand(e2):
    """W14 E3b-Hinweis „bleibt die Liste mit Hinweis stehen“, alle fünf Seiten.

    Nächster: test_e7_ausfall_zeigt_letzten_datenstand (andere Seiten);
    nur neu: trotz vorhandener daten verschwinden die Einträge, der Hinweis fehlt, der Kopf zeigt alte Zahlen als
    aktuell; ohne daten oder bei ungültiger Antwort erscheinen Einträge.
    Grenze: Fixture-Hülle; den Sammler-Ausfall prüfen die Erzeuger-Tests.
    """
    alle = _e8_alle_daten()
    anzahl = {E8_MUT: 12, E8_QUAR: 7, E8_CI: 10, E8_KENN: 5, E8_DIENSTE: 13}
    fehler = []
    for nummer, (quelle, daten) in enumerate(alle.items()):
        seiten = [s for s in E8_SEITEN if E8_QUELLE[s] == quelle]
        stand, ohne = f'2026-12-23T0{nummer + 1}:00:00+00:00', f'2026-12-23T1{nummer}:00:00+00:00'
        with _quelle_ersetzt(e2, quelle, _e8_huellenfelder(_e6_huelle(quelle, daten, stand), daten)):
            for slug in seiten:
                dom = _dom(bestand.warte_auf(_mit_stand(e2.url, slug, stand), f'{slug}: Stand nicht übernommen'))
                kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf ohne Ausfall-Satz'
                assert not kopf.select('.dk-kennzahl b, .dk-balken'), f'{slug}: Kopf zeigt Zahlen'
                ist = len(dom.select('.detail-liste details.dl-eintrag'))
                if ist != anzahl[slug]:
                    fehler.append(f'{slug}: {ist} statt {anzahl[slug]} Einträge ({panel[:80]!r})')
                    continue
                assert E6_AUSFALL in panel and 'Keine Einträge.' not in panel, f'{slug}: {panel[:200]!r}'
        for inhalt, erzeugt in ((_e6_huelle(quelle, daten, stand, schema=2), None),
                                (_e6_huelle(quelle, None, ohne), ohne)):
            with _quelle_ersetzt(e2, quelle, inhalt):
                for slug in seiten:
                    def gelesen(slug=slug, erzeugt=erzeugt):
                        dom = _e4_dom(e2, slug)
                        kopf = dom.select_one('.detail-kopf')
                        return dom if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None
                    dom = bestand.warte_auf(gelesen, f'{slug}: Stand ohne daten nicht übernommen')
                    panel = _glatt(dom.select_one('[id^="p-"]'))
                    assert 'Bestand nicht ermittelt' in _glatt(dom.select_one('.detail-kopf')), slug
                    assert 'Bestand nicht ermittelt' in panel and 'Keine Einträge.' not in panel, f'{slug}: {panel[:200]!r}'
                    assert not dom.select('.dl-eintrag'), slug
    assert not fehler, fehler


def test_e8_namen_mit_sonderzeichen_fallen_nicht_weg(e2):
    """W14 E3b-Hinweis „keine GJSON-Pfade aus Namen bauen“: Sonderzeichen und HTML-Text bleiben je für sich da.

    Nächster: test_e7_namen_mit_sonderzeichen_fallen_nicht_weg (andere Seiten);
    nur neu: ein Name wird als Pfad, Muster oder HTML gelesen und fällt weg, zählt falsch oder wird ausgeführt.
    Grenze: die sechs Namen und ein HTML-Text je Seite.
    """
    namen = [*E8_SONDER, E8_XSS]
    mut = _e8_mut_daten([(n, 0, [_e8_zeile(2 * i, i + 1), _e8_zeile(2 * i + 1, i + 9)]) for i, n in enumerate(namen)])
    quar = dict(_e8_quar(), datei_zeilen=[], test_zeilen=[
        {'pfad': n, 'test': n, 'grund': f'Grund {n}', 'wieder_rein_wenn': n, 'zustaendig': n, 'bis': '2027-01-02'}
        for n in namen])
    ci = _e8_ci()
    ci['laeufe'] = [dict(z, titel=n, ergebnis=n) for z, n in zip(ci['laeufe'], namen)]
    ci['letzter_aussagekraeftiger'] = dict(ci['laeufe'][0])
    _e8_zaehlen(ci)
    system = _e8_system()
    system['laufwerke'] = [{'laufwerk': n, 'frei_gb': float(i + 1)} for i, n in enumerate(namen)]
    system['dienste'] = [{'name': n, 'lage': 'oben', 'info': n} for n in namen]
    system['prometheus_jobs'] = [{'job': n, 'lage': n, 'intervall': n, 'scrape_s': 0.5, 'info': n} for n in namen]
    anzahl = len(namen)
    with _e8_daten(e2, mutation_trend=mut, tests_quarantaene=quar, tests_ci=ci, system=system):
        dom = _e8_dom(e2, E8_MUT)
        assert sorted((g['data-nr'], int(g['data-anzahl']), len(g.select('.dl-eintrag')))
                      for g in dom.select(GRUPPE)) == sorted((n, 2, 2) for n in namen), 'te_mut: Gruppen'
        eintraege = _e8_eintraege(dom, E8_MUT, 2 * anzahl)
        for i, n in enumerate(mut['verlauf']):
            assert n['ziel'] in _glatt(eintraege[i].select_one('summary')), n['ziel']
        for slug, zahl, stelle in ((E8_QUAR, anzahl, lambda i: namen[i]), (E8_CI, anzahl, lambda i: namen[i]),
                                   (E8_KENN, anzahl, lambda i: namen[i]),
                                   (E8_DIENSTE, 2 * anzahl, lambda i: namen[i % anzahl])):
            dom, eintraege = _e4_liste(e2, slug, zahl)
            _e8_sauber(dom, slug)
            for i in range(zahl):
                assert stelle(i) in _glatt(eintraege[i].select_one('summary')), f'{slug}: {stelle(i)!r} Platz {i}'
        for slug, ident, wort, texte, soll in (
                (E8_MUT, 'ziel', 'Ziel', namen, lambda i: [2 * i, 2 * i + 1]),
                (E8_CI, 'ergebnis', 'Ergebnis', namen, lambda i: [i])):
            with _e8_offen(e2, slug) as page:
                wahl = _e8_wahl(page, ident, wort, texte, slug)
                for i, name in enumerate(namen):
                    page.select_option(wahl, name)
                    assert sorted(_sichtbare_eintraege(page)) == soll(i), f'{slug}: Auswahl {name!r}'


def _e8_offene_plaetze(page):
    return page.evaluate("""() => [...document.querySelectorAll('.detail-liste details.dl-eintrag')]
        .filter(e => e.open).map(e => Number(e.dataset.pos)).sort((a, b) => a - b)""")


def _e8_wandern():
    """Je Seite (Quelle, Panel, Daten vorher, geöffnete Plätze, Daten nachher, dieselben Einträge an neuen Plätzen).

    Davor kommt ein Eintrag dazu, Werte ändern sich, zwei Einträge tragen denselben Schlüssel (der zweite wird geöffnet).
    """
    mut = _e8_mut()
    a, b = mut['ziele'][0]['eintraege'], mut['ziele'][1]['eintraege']
    b.insert(3, dict(b[2], mutanten=999))  # gleicher Schlüssel Ziel+Datum+Commit
    vorher = _e8_mut_daten([('schrumpf_pruefung', 2, a), ('welle_merge_schmal', 0, b)])
    a2 = [_e8_zeile(30, 15), *[dict(z) for z in a]]
    a2[2].update(quote_text='99.99 %', delta_text='+9.99 pp')
    b2 = [dict(z) for z in b]
    b2[3].update(status='job_ausgefallen', quote_text='–', delta_text='–', mutanten=None, getoetet=None,
                 ueberlebt=None, zeitueberschreitung=None, fehler=None)
    nachher = _e8_mut_daten([('schrumpf_pruefung', 2, a2), ('welle_merge_schmal', 0, b2)])
    mut_fall = ('mutation_trend', 'te_mut', vorher, [1, 7], nachher, [2, 8])

    quar = _e8_quar()
    quar['test_zeilen'].append(dict(quar['test_zeilen'][1], grund='zweiter Eintrag gleicher Stelle'))
    neu = json.loads(json.dumps(quar))
    neu['datei_zeilen'].insert(0, {'pfad': 'tests/test_neu.py', 'grund': 'neu', 'wieder_rein_wenn': 'bald'})
    neu['test_zeilen'][4].update(grund='Grund geändert', bis='2027-06-01')
    neu['datei_zeilen'][2].update(grund='auch geändert')
    quar_fall = ('tests_quarantaene', 'te_quar', quar, [1, 7], neu, [2, 8])

    ci = _e8_ci()
    ci['laeufe'][3]['url'] = ''
    ci['laeufe'].append(dict(ci['laeufe'][1]))
    _e8_zaehlen(ci)
    neu = json.loads(json.dumps(ci))
    neu['laeufe'].insert(0, {'zeit': '2026-12-22T01:00:00Z', 'ergebnis': 'queued', 'titel': 'ganz neu',
                             'url': 'https://github.com/Hans-Henschel/kalter-stern/actions/runs/1'})
    neu['laeufe'][4].update(ergebnis='success')
    neu['laeufe'][11].update(ergebnis='cancelled')
    _e8_zaehlen(neu)
    ci_fall = ('tests_ci', 'te_ci', ci, [3, 10], neu, [4, 11])

    kenn = _e8_system()
    kenn['laufwerke'].append({'laufwerk': 'C:', 'frei_gb': 12.5})
    neu = json.loads(json.dumps(kenn))
    neu['laufwerke'].insert(0, {'laufwerk': 'A:', 'frei_gb': 3.25})
    for z in neu['laufwerke'][1:]:
        z['frei_gb'] += 7.0
    kenn_fall = ('system', 'sy_kenn', kenn, [3, 5], neu, [4, 6])

    dienste = _e8_system()
    dienste['prometheus_jobs'].append(dict(dienste['prometheus_jobs'][0], info='zweiter gleichen Namens'))
    neu = json.loads(json.dumps(dienste))
    neu['dienste'].insert(0, {'name': 'Neuling', 'lage': 'oben', 'info': 'neu dabei'})
    neu['dienste'][2].update(lage='oben', info='wieder da')
    neu['prometheus_jobs'][7].update(lage='down', info='jetzt weg')
    dienste_fall = ('system', 'sy_dienste', dienste, [1, 13], neu, [2, 14])
    return (mut_fall, quar_fall, ci_fall, kenn_fall, dienste_fall)


def test_e8_offenes_uebersteht_neuladen(e2):
    """Beispiel 17 „bleibt offen“, fünf Seiten: offen bleibt derselbe Eintrag, nicht der Platz.

    Nächster: test_e7_offenes_folgt_dem_inhalt_nicht_dem_platz (andere Seiten);
    nur neu: nach dem Platz gemerkt (Nachbar geht auf), Schlüssel mit wechselnden Werten (klappt zu), bei gleichem
    Schlüssel gehen beide oder der falsche auf.
    Grenze: Test-Uhr; zwei geöffnete Einträge je Seite.
    """
    fehler, falsch = [], []
    for quelle, panel, daten, offen, neu, soll in _e8_wandern():
        slug = panel + '-detail'
        with _e8_daten(e2, **{quelle: daten}), _browser() as page:
            _e8_dom(e2, slug)
            page.clock.install()
            _e4_oeffnen(page, e2, slug, fehler)
            for platz in offen:
                _aufklappen(page, f'#p-{panel} .detail-liste details.dl-eintrag[data-pos="{platz}"]')
            assert _e8_offene_plaetze(page) == offen, f'Aufbau {slug}'
            anzahl = page.locator('.detail-liste details.dl-eintrag').count()
            _e7_nachschreiben(e2, neu, slug, quelle)
            _e7_neu_laden(page)
            assert page.locator('.detail-liste details.dl-eintrag').count() == anzahl + 1, f'{slug}: neuer Stand fehlt'
            ist = _e8_offene_plaetze(page)
            if ist != soll:
                falsch.append(f'{slug}: offen {ist} statt {soll}')
    assert not fehler, fehler
    assert not falsch, falsch


def test_e8_keine_links_ohne_ziel(e2):
    """Beispiel 8: ohne Adresse kein Link (leeres url bei CI-Läufen), die übrigen verlinken weiter.

    Nächster: test_e7_lauf_ohne_ticket_hat_keinen_link (andere Seite);
    nur neu: „Original öffnen“ mit leerem Ziel im Eintrag oder in der Karte des letzten Laufs.
    Grenze: leeres url; Linkziele werden nicht aufgerufen.
    """
    ci = _e8_ci()
    ci['laeufe'][6]['url'] = ci['laeufe'][3]['url'] = ''
    ci['letzter_aussagekraeftiger'] = dict(ci['laeufe'][6])
    with _e8_daten(e2, tests_ci=ci):
        dom, eintraege = _e4_liste(e2, E8_CI, 10)
        for i, z in enumerate(ci['laeufe']):
            links = [a['href'] for a in eintraege[i].select('a')]
            assert links == ([z['url']] if z['url'] else []), f'Lauf {i}: Links {links}'
            if not z['url']:
                assert 'Original öffnen' not in _glatt(eintraege[i]), f'Lauf {i}: Linktext ohne Ziel'
        karte = _feld(dom.select_one('.detail-kopf'), 'daten.letzter_aussagekraeftiger', E8_CI)
        assert not karte.select('a') and 'Original öffnen' not in _glatt(karte), 'letzter Lauf verlinkt ins Leere'
        for slug in E8_SEITEN:
            seite = _e8_dom(e2, slug)
            leer = [str(a)[:120] for a in seite.select('.detail-kopf a, [id^="p-"] a')
                    if (a.get('href') or '').strip() in ('', '#')]
            assert not leer, f'{slug}: {leer}'


def test_e8_unlesbare_zeit_steht_im_original(e2):
    """W14 „Nichts wird gelöscht“: eine nicht lesbare Zeit steht im Original, nie als erfundenes Datum.

    Nächster: test_e7_unlesbare_zeit_steht_im_original (andere Seiten);
    nur neu: parseTime macht aus dem Text ein Ersatzdatum oder die Angabe verschwindet.
    Grenze: ein Wert ohne „T“ und Zone, ein Wort als Tag; ohne Schemaprüfung (älterer oder fremder Datenstand).
    """
    roh = '2026-12-01 10:00'
    mut, quar, ci = _e8_mut(), _e8_quar(), _e8_ci()
    mut['verlauf'][1]['datum'] = mut['ziele'][0]['eintraege'][1]['datum'] = roh
    mut['artefakt']['erstellt'] = 'gestern abend'
    mut['juengste_zeile'] = roh
    quar['test_zeilen'][0]['bis'] = 'sobald fertig'
    quar['liste_geaendert'] = roh
    ci['laeufe'][2]['zeit'] = roh
    ci['letzter_aussagekraeftiger'] = dict(ci['laeufe'][2])
    with _e8_daten(e2, pruefen=False, mutation_trend=mut, tests_quarantaene=quar, tests_ci=ci):
        dom = _e8_dom(e2, E8_MUT)
        e = _e8_eintraege(dom, E8_MUT, 12)[1]
        assert roh in _glatt(e.select_one('summary')), _glatt(e)
        assert not re.search(r'\d\d\.\d\d\.(\d{4})? ?\d\d:\d\d', _glatt(e)), f'erfundenes Datum {_glatt(e)!r}'
        kopf = dom.select_one('.detail-kopf')
        assert 'gestern abend' in _glatt(_feld(kopf, 'daten.artefakt.erstellt', E8_MUT))
        assert roh in _glatt(_feld(kopf, 'daten.juengste_zeile', E8_MUT))
        dom = _e8_dom(e2, E8_QUAR)
        assert _e8_feld(_e8_eintraege(dom, E8_QUAR, 7)[3], 'bis') == 'sobald fertig'
        assert roh in _glatt(_feld(dom.select_one('.detail-kopf'), 'daten.liste_geaendert', E8_QUAR))
        ci_dom = _e8_dom(e2, E8_CI)
        e = _e8_eintraege(ci_dom, E8_CI, 10)[2]
        assert roh in _glatt(e.select_one('summary')), _glatt(e)
        assert roh in _glatt(_feld(ci_dom.select_one('.detail-kopf'), 'daten.letzter_aussagekraeftiger', E8_CI))
        for slug in (E8_MUT, E8_QUAR, E8_CI):
            assert not re.search(r'\b(0001|1\.1\.0001)\b|01\.01\.0001', _glatt(_e4_dom(e2, slug))), slug


def test_e8_spaltennamen_bei_400px(e2):
    """W14 E8 Punkt 1.1, gilt auch für die neuen Seiten: bei 400 px steht an jedem Wert sein Spaltenname.

    Nächster: test_e8_rest_spaltennamen_e7_bei_400px (E7-Seiten);
    nur neu: eine der fünf neuen Listen blendet die Kopfzeile aus, ohne die Namen an die Werte zu setzen.
    Grenze: 400 px, Edge.
    """
    with _e8_daten(e2):
        for slug in E8_SEITEN:
            _e8_dom(e2, slug)
        _e8_schmal_pruefen(e2, [(slug, E8_SPALTEN[slug]) for slug in E8_SEITEN])


def test_e8_pruefer_liest_neue_seiten(e2, tmp_path, monkeypatch):
    """W14 E3b-Hinweis aus E4: der Prüfer pruefen_e15 liest die neue Form und merkt fehlende Einträge.

    Nächster: test_w8_detailseiten_vollstaendig_generisch (ganze Prüfung, ohne die neue Form zu verlangen);
    nur neu: ein Leser sucht noch Tabellen oder dl.kv und scheitert, oder er zählt nicht mehr und lässt einen
    fehlenden Eintrag durch. Grenze: drei Leser (detailseiten_vollstaendig, te_mut, te_quar) auf Fixture-Daten.
    """
    import test_cockpit_quellen as quellen

    from tools.cockpit import pruefen_e15 as pe

    monkeypatch.setenv('KS_COCKPIT_ORDNER', str(tmp_path / 'sammler'))
    welt = quellen.MutWelt(monkeypatch)
    welt.zeilen(quellen.mut_zeile('a_ziel', '2026-12-01T00:00:00Z'),
                quellen.mut_zeile('a_ziel', '2026-12-02T00:00:00Z', quote=0.55),
                quellen.mut_zeile('b_ziel', '2026-12-03T00:00:00Z', 'kein_bericht', dauer=None),
                *[quellen.mut_zeile('c_ziel', '2026-%02d-%02dT00:00:00Z' % (10 + i // 28, i % 28 + 1)) for i in range(31)])
    mut = cq.mutation_trend()  # echter Sammler, damit zeigen-Tabelle und Seite dieselbe Quelle haben
    verlauf, md = tmp_path / 'verlauf.jsonl', tmp_path / 'zeigen.md'
    verlauf.write_text(welt.verlauf, encoding='utf-8')
    subprocess.run([sys.executable, str(bestand.ROOT / 'scripts/mutation_trend.py'), 'zeigen', '--verlauf', str(verlauf),
                    '--md', str(md)], cwd=bestand.ROOT, capture_output=True, check=True, timeout=60,
                   stdin=subprocess.DEVNULL, **verborgen_kwargs())
    quar = _e8_quar()
    anzahl = len(quar['datei_zeilen']) + len(quar['test_zeilen'])
    # E16 / V7: der Pruefer nutzt jetzt die echte Auswahl statt ci_parse([]).
    # Rohlaeufe und sichtbare Huelle stammen aus derselben Auswahl; alle Verlust-Pruefungen bleiben.
    ci_roh = [dict(createdAt=r['zeit'], conclusion=r['ergebnis'],
                   status='in_progress' if r['ergebnis'] == 'in_progress' else 'completed',
                   displayTitle=r['titel'], url=r['url']) for r in _e8_ci()['laeufe']]
    ci = cq.ci_auswahl(ci_roh)
    probe = object.__new__(pe.Probe)
    probe.ziel, probe.ce, probe.cq = e2.ziel, bestand.ce, cq
    probe.laden = lambda p: p.goto(e2.url + '/uebersicht', wait_until='networkidle')
    probe.ci_alter = lambda page, erwartet: {'ok': True}  # wartet sonst bis zu zwei Minuten auf die Uhr
    # Nur das Messergebnis wird gelesen; der echte Weg schriebe eine Belegdatei in den Prüfer-Ausgabeort.
    probe.ergebnis = lambda k, hart, messung, *rest: probe.ergebnisse.__setitem__(k, {'messung': messung})
    echt = probe.detailseite
    idents = {s.removesuffix('-detail') for s in E8_SEITEN}

    @contextmanager
    def ohne_eintrag(page, ident):
        with echt(page, ident) as detail:
            eintrag = detail.locator(f'#p-{ident} .detail-liste details.dl-eintrag')
            assert eintrag.count(), f'Testaufbau: {ident} ohne Eintrag'
            eintrag.first.evaluate('n => n.remove()')
            yield detail

    def mut_gleich(page):
        huelle = json.loads((e2.ziel / 'assets/daten/mutation_trend.json').read_text(encoding='utf-8'))
        return probe.mut_vergleich(probe.mut_md(md.read_text(encoding='utf-8')), probe.mut_dom(page, huelle))

    def p_test(page, huellen):
        probe.ergebnisse = {'P-Z2': {}, 'P-Ampel': {}}
        roh = {'beginn_epoch': 0, 'tests_ci': json.dumps(ci_roh),
               'quarantaene': ''.join(f'zeile {i}\n' for i in range(anzahl))}
        probe.vergleich(page, roh, dict(roh), huellen)
        return probe.ergebnisse['P-Test']['messung']

    with _e8_daten(e2, mutation_trend=mut, tests_quarantaene=quar, tests_ci=ci):
        for slug in E8_SEITEN:
            _e8_dom(e2, slug)  # ohne neue Form ist „der Prüfer besteht“ wertlos
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (e2.ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        with _browser() as page:
            page.set_default_timeout(pe.V2 * 1000)
            page.goto(e2.url + '/uebersicht')
            gut = probe.detailseiten_vollstaendig(page, huellen, kennungen=idents)
            assert len(gut) == 5 and all(b['ok'] for b in gut.values()), {
                k: (b.get('anzahl_soll'), b.get('anzahl_ist')) for k, b in gut.items() if not b['ok']}
            vergleich = mut_gleich(page)
            assert vergleich['ok'], vergleich
            messung = p_test(page, huellen)
            assert messung['dom_quarantaene'] and messung['quarantaene_anzahl_gleich'], messung['quarantaene_dom_zeilen']
            probe.detailseite = ohne_eintrag
            schlecht = probe.detailseiten_vollstaendig(page, huellen, kennungen=idents)
            assert not [k for k, b in schlecht.items() if b['ok']], 'fehlender Eintrag unbemerkt'
            assert not mut_gleich(page)['ok'], 'te_mut: fehlender Eintrag unbemerkt'
            messung = p_test(page, huellen)
            assert not messung['dom_quarantaene'] and not messung['quarantaene_anzahl_gleich'], 'te_quar unbemerkt'


# ===========================================================================
# W14 E9: Hooks, Skripte, Modelle, Leichtbau (Test und Bauer halten sich daran; Tests vor dem Bau). Es gelten E2 bis E8.
#   Seiten       ho_tab-detail, sk_tab-detail, mo_matrix-detail, le_dienste-detail: .detail-kopf und eine flache
#                .detail-liste (define "detail-liste", keine .dl-gruppe). Kein Fenster: keine .mdl, kein Sprunglink.
#                Neues Verhalten nur an diesen Detailseiten (eigene Anker); slug: und darunter eine columns:-Zeile
#                bleiben; o_ho_tab, o_sk_tab, o_mo_matrix, o_le_dienste, define "wort" und Startseite bleiben gleich.
#   Gemeinsam    .detail-liste > details.dl-eintrag[data-pos=Platz in der Quelle], input[type=search],
#                select.dl-reihenfolge, output.dl-zaehler „<sichtbar> von <alle> <Wort>“, button.dl-alle[data-alle=auf|zu].
#                Spaltennamen in .dl-spalten > span (Folge wie unten); in der summary trägt jeder Wert ein Element
#                [data-spalte="<Spaltenname>"]; bei 400 px steht jeder Name sichtbar am Wert. Aufgeklappt: je Feld
#                <h3>Name</h3> (Folge wie unten), direkt danach das Element mit dem Wert (Block wie bei E8: p/pre).
#                Auswahl: select.dl-filter[data-auswahl="<id>"][aria-label="<Wort>"], erste Option value ''.
#   Quelle       Jeder heute gezeigte Wert und Satz bleibt, dazu im Kopf „Stand … · Quelle: <name>“. Leeres Feld:
#                „Quelle liefert dazu nichts“; leere Liste: „Keine Einträge im Schnappschuss.“; nie None/null/<nil>.
#   Ausfall      wie E6/E8: mit letztem daten bleibt die Liste, darüber der Satz E6_AUSFALL, Kopfkarten ohne Zahl
#                („Bestand nicht ermittelt“); ohne daten oder bei ungültiger Antwort „Bestand nicht ermittelt“,
#                keine Einträge, keine 0.
#   ho_tab       hooks_skripte.json daten.hooks. Spalten „Ereignis“, „Auslöser“, „Hook“, „Zweck“. Hook = Dateiname aus
#                huelle unter scripts/hooks/, sonst der ganze Befehl. Felder „Ereignis“, „Auslöser“, „Hülle“ (ganzer
#                Befehl), „Zweck“. Reihenfolge quelle (Vorgabe, „Wie konfiguriert“), ereignis (nach dem Ereignis,
#                Gleichstand Quellfolge), hook. Auswahl „ereignis“/„Ereignis“. Suche Ereignis, Auslöser, Hülle, Zweck,
#                gültige Kurzfassung.
#   sk_tab       daten.skripte. Spalten „Skript“, „Zweck“. Felder „Skript“, „Zweck“. Reihenfolge doku (Vorgabe,
#                „Dokumentierte zuerst“: erst mit Zweck, dann ohne, je Quellfolge), name. Auswahl „zweck“/„Zweck“ mit den
#                Texten „dokumentiert“, „nicht dokumentiert“. Suche Skript, Zweck.
#   mo_matrix    modelle.json daten.matrix. Spalten „Modell“, „Stärke“, „Hersteller“, „Rollen“. Felder „Modell“,
#                „Hersteller“, „Stärke“, „Freigegebene Rollen“. Reihenfolge quelle (Vorgabe, „Wie Modell-Referenz“), name,
#                staerke (frontier, stark, leicht-schnell, Gleichstand Quellfolge). Auswahl „rolle“/„Rolle“ (je Element
#                der Liste), „staerke“/„Stärke“, „hersteller“/„Hersteller“. Suche alle vier.
#   le_dienste   leistung.json daten.ziele. Spalten „Dienst“, „Lage“. Felder „Dienst“, „Oben“. Reihenfolge lage
#                (Vorgabe: unten zuerst, dann Name), name. Auswahl „lage“/„Lage“ (value = Wort). Suche Dienst, Lage.
#   Kopfkarten   in .detail-kopf je Zahl ein Element [data-feld="<Name>"] mit „<Zahl> <Einheit>“; fehlt die Zahl oder
#                ist zustand ungleich ok: „Bestand nicht ermittelt“, nie 0.
#     ho_tab     daten.hook_eintraege „n Einträge“, daten.huellen „n Dateien“
#     sk_tab     daten.skripte_gesamt „n Skripte“, daten.python_dateien „n Dateien“, daten.eintraege_gesamt
#                „n Einträge“, daten.hook_dateien „n Dateien“; die heutigen Wörter dieser Karten bleiben
#     mo_matrix  daten.basismodelle „n Modelle“, daten.abrufnamen „n Namen“, daten.mit_freigabe „n Modelle“,
#                daten.bauer_kandidaten „n Kandidaten“, daten.pruefer_kandidaten „n Kandidaten“
#     le_dienste daten.ziele.oben „n Dienste“, daten.ziele.unten „n Dienste“ (aus daten.ziele gezählt)
#   Zustände     je Wert ein .pill mit Farbklasse und data-z (beide gleich), title „Original: <roh>“, in der summary;
#                aufgeklappt steht dasselbe Wort, nie true/false. Erweiterung von define "detail-e8-zustand".
#                Ereignis (info): E9_Z_EREIGNIS. Stärke: E9_Z_STAERKE. Rolle (info, je Element): E9_Z_ROLLE.
#                Lage (oben true/false): E9_Z_LAGE. „Zweck nicht dokumentiert“: wörtlich, mute.
#                Unbekannt: Rohwert ohne Farbe, nie leer. Suche findet Wort und Rohwert; die Auswahl zeigt das Wort,
#                value = Rohwert (bei Lage das Wort). Auslöser, Modell, Hersteller, Dienst, Skript, Hook bleiben roh.
#   Lange Texte  Zweck in der summary eine Zeile; aufgeklappt voll, umbrochen (kein waagerechter Überlauf).
#   Kurzfassung  ho_tab, w_tab, w_kpi: gültig nur bei nicht leerem kurz_text und kurz_aktuell === JSON true: sie steht
#                in der summary (ho_tab in [data-spalte="Zweck"], w_* in .dl-kurz) statt des Originals, das Original
#                steht in einem title der summary und aufgeklappt. kurz_text vorhanden, sonst nicht gültig: Original
#                mit .dl-marke „Kurzfassung veraltet“. Leer/null: Original ohne Marke. Suche findet nur die gezeigte.
#   Merken       Schlüssel: ho_tab Ereignis+Auslöser+Hülle; sk_tab Name; mo_matrix Modell; le_dienste Dienst; bei
#                Gleichen das wievielte Vorkommen.
#   Prüfer       pruefen_e15.detailseiten_vollstaendig liest die neue Form (Zeilen und Kopfzahlen).
# ===========================================================================
E9_SEITEN = ('ho_tab-detail', 'sk_tab-detail', 'mo_matrix-detail', 'le_dienste-detail')
E9_HO, E9_SK, E9_MO, E9_LE = E9_SEITEN
E9_QUELLE_SEITEN = {'hooks_skripte': (E9_HO, E9_SK), 'modelle': (E9_MO,), 'leistung': (E9_LE,),
                    'wartende': E4_WARTENDE}
VOR_E9 = VOR_E8  # auf main; die vier Seiten sind dort wie vor E9
E9_XSS = '<script>window.__xss = 9</script> & <b>fett</b>'
E9_OHNE_ZWECK = 'Zweck nicht dokumentiert'
E9_LEER = 'Quelle liefert dazu nichts'
E9_LEERLISTE = 'Keine Einträge im Schnappschuss.'
E9_VERALTET = 'Kurzfassung veraltet'
E9_SPALTEN = {E9_HO: ['Ereignis', 'Auslöser', 'Hook', 'Zweck'], E9_SK: ['Skript', 'Zweck'],
              E9_MO: ['Modell', 'Stärke', 'Hersteller', 'Rollen'], E9_LE: ['Dienst', 'Lage']}
E9_FELDER = {E9_HO: ['Ereignis', 'Auslöser', 'Hülle', 'Zweck'], E9_SK: ['Skript', 'Zweck'],
             E9_MO: ['Modell', 'Hersteller', 'Stärke', 'Freigegebene Rollen'], E9_LE: ['Dienst', 'Oben']}
# Zustände: Rohwert -> (Wort, Farbe).
E9_Z_EREIGNIS = {k: (w, 'info') for k, w in (
    ('PreToolUse', 'Vor Werkzeug'), ('PostToolUse', 'Nach Werkzeug'), ('SessionStart', 'Sitzungsstart'),
    ('SessionEnd', 'Sitzungsende'), ('UserPromptSubmit', 'Nachricht gesendet'), ('Stop', 'Zug-Ende'),
    ('SubagentStop', 'Helfer-Ende'), ('PreCompact', 'vor dem Verdichten'), ('Notification', 'Meldung'))}
E9_Z_STAERKE = {'frontier': ('Spitzenklasse', 'info'), 'stark': ('stark', 'info'),
                'leicht-schnell': ('leicht und schnell', 'mute')}
E9_Z_ROLLE = {k: (w, 'info') for k, w in (('pruefung', 'Prüfung'), ('bau', 'Bau'), ('bau-aufsicht', 'Bau-Aufsicht'),
                                          ('recon', 'Erkundung'), ('routing', 'Verteilen'))}
E9_Z_LAGE = {'true': ('oben', 'ok'), 'false': ('unten', 'bad')}


def _e9_befehl(name, rest=''):
    return f'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/{name}"{rest}'


def _e9_hook(ereignis, ausloeser, huelle, zweck, kurz=None, aktuell=None):
    return {'ereignis': ereignis, 'ausloeser': ausloeser, 'huelle': huelle, 'zweck': zweck,
            'kurz_text': kurz, 'kurz_aktuell': aktuell}


def _e9_hooks():
    return [_e9_hook('SessionStart', '(alle)', _e9_befehl('sitzung_start.sh'), 'Merkt den Stand der Sitzung'),
            _e9_hook('PostToolUse', 'Write|Edit', _e9_befehl('format_pruefer.sh'), E9_OHNE_ZWECK),
            _e9_hook('Notification', '.*', 'python melde.py --leise', 'Schickt die Nachricht ans Cockpit'),
            _e9_hook('PostToolUse', 'Bash|PowerShell', _e9_befehl('anker_waechter.sh', ' || exit 0'), 'Hält den Anker'),
            _e9_hook('SessionEnd', '(alle)', _e9_befehl('abschied.sh'), 'Räumt beim Abschied auf')]


def _e9_hookname(huelle):
    treffer = re.search(r'scripts/hooks/([\w.-]+)', huelle)
    return treffer[1] if treffer else huelle


def _e9_skripte():
    return [{'name': n, 'zweck': z} for n, z in (
        ('zulu_bericht.py', 'Schreibt den Zulubericht'), ('bravo_lauf.py', E9_OHNE_ZWECK),
        ('mike_waage.py', 'Wiegt die Last'), ('alpha_dock.py', E9_OHNE_ZWECK), ('echo_tor.py', 'Öffnet das Tor'))]


def _e9_hs(hooks=None, skripte=None):
    """Hülle wie der Sammler; die Kopfzahlen sind absichtlich verschieden, damit keine für die andere durchgeht."""
    hooks = _e9_hooks() if hooks is None else hooks
    skripte = _e9_skripte() if skripte is None else skripte
    return {'hook_eintraege': len(hooks), 'huellen': 19, 'python_dateien': 41, 'hook_dateien': 17,
            'eintraege_gesamt': len(skripte), 'skripte_gesamt': len(skripte), 'hooks': hooks, 'skripte': skripte}


def _e9_modelle(matrix=None):
    if matrix is None:
        matrix = [{'modell': m, 'hersteller': h, 'staerke': s, 'rollen': r} for m, h, s, r in (
            ('Kranich 4', 'Anthropic', 'stark', ['bau', 'pruefung']),
            ('Albatros 2', 'OpenAI', 'frontier', ['pruefung', 'bau-aufsicht']),
            ('Zeisig mini', 'Google', 'leicht-schnell', ['recon', 'routing']),
            ('Dohle 7', 'Anthropic', 'frontier', ['bau']),
            ('Eule 1', 'Google', 'stark', ['recon']))]
    return {'basismodelle': 23, 'abrufnamen': 31, 'mit_freigabe': len(matrix), 'bauer_kandidaten': 6,
            'pruefer_kandidaten': 8, 'matrix': matrix, 'je_programm': {'claude': 31}, 'je_zugang': {'max': 31}}


def _e9_ziele():
    return [{'dienst': d, 'oben': o} for d, o in (('prometheus', True), ('windows', False), ('otelcol', True),
                                                  ('Grafana', False), ('Langfuse', True), ('wsl_node', True))]


def _e9_leistung(e2, ziele=None):
    """Die übrigen Leistungs-Werte bleiben die der Fixture; nur die Dienste sind E9-Daten."""
    daten = json.loads((e2.ziel / 'assets/daten/leistung.json').read_bytes())['daten']
    return dict(daten, ziele=_e9_ziele() if ziele is None else ziele)


def _e9_alle_daten(e2):
    return {'hooks_skripte': _e9_hs(), 'modelle': _e9_modelle(), 'leistung': _e9_leistung(e2)}


@contextmanager
def _e9_daten(e2, pruefen=True, **ersetzt):
    """Schreibt die Quellen in den E2-Glance, wartet je Seite auf den Stand und stellt zurück.

    Ohne Angaben: die drei E9-Quellen; mit nur wartende=…: zusätzlich dazu.
    """
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in {**_e9_alle_daten(e2), **ersetzt}.items():
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            if pruefen:
                bestand.ce.schema_pruefen(quelle, daten)
            huelle.update(quelle=quelle, daten=daten, erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, huelle)
        for quelle in {**_e9_alle_daten(e2), **ersetzt}:
            for slug in E9_QUELLE_SEITEN[quelle]:
                bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E9: {slug} zeigt die Fixture-Daten nicht')
        yield erzeugt
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e9_liste(e2, slug, anzahl):
    return _e4_liste(e2, slug, anzahl)


def _e9_zelle(eintrag, spalte):
    zellen = eintrag.select(f'summary [data-spalte="{spalte}"]')
    assert len(zellen) == 1, f'{len(zellen)} Zellen [data-spalte="{spalte}"]: {_glatt(eintrag.select_one("summary"))!r}'
    return zellen[0]


def _e9_titel(eintrag):
    return [' '.join(t['title'].split()) for t in eintrag.select('summary [title]')]


def _e9_seite(e2, slug, anzahl):
    """Liste, Spaltenköpfe, keine Daten als HTML, Überschriften je Eintrag in der Vertrags-Folge."""
    dom, eintraege = _e9_liste(e2, slug, anzahl)
    _e6_spalten(dom, E9_SPALTEN[slug], slug)
    _e8_sauber(dom, slug)
    assert not dom.select('.mdl'), f'{slug}: Fenster steht noch da'
    for i, e in eintraege.items():
        ueber = [h.get_text(strip=True) for h in _koerper(e).select('h3')]
        assert ueber == E9_FELDER[slug], f'{slug} Platz {i}: Überschriften {ueber}'
    return dom, eintraege


def _e9_alle_auf_zu(page, anzahl, slug):
    offen = "() => [...document.querySelectorAll('.detail-liste details.dl-eintrag')].filter(e => e.open).length"
    page.click('.dl-alle[data-alle="auf"]')
    assert page.evaluate(offen) == anzahl, f'{slug}: Alle aufklappen'
    page.click('.dl-alle[data-alle="zu"]')
    assert page.evaluate(offen) == 0, f'{slug}: Alle zuklappen'


def _e9_optionsnamen(page, staemme, slug):
    namen = [t for _, t in _auswahl(page, 'select.dl-reihenfolge')]
    assert all(s.casefold() in n.casefold() for s, n in zip(staemme, namen, strict=True)), f'{slug}: {namen}'


def _e9_pruefen_ho(e2):
    z = _e9_hooks()
    _, eintraege = _e9_seite(e2, E9_HO, len(z))
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'ho_tab Platz {i}'
        assert E9_Z_EREIGNIS[zeile['ereignis']][0] in _glatt(_e9_zelle(e, 'Ereignis')), fall
        assert _glatt(_e9_zelle(e, 'Auslöser')) == zeile['ausloeser'], f'{fall}: {_glatt(_e9_zelle(e, "Auslöser"))!r}'
        assert _glatt(_e9_zelle(e, 'Hook')) == _e9_hookname(zeile['huelle']), f'{fall}: {_glatt(_e9_zelle(e, "Hook"))!r}'
        assert zeile['zweck'] in _glatt(_e9_zelle(e, 'Zweck')), fall
        assert E9_Z_EREIGNIS[zeile['ereignis']][0] in _e8_feld(e, 'Ereignis'), fall
        assert (_e8_feld(e, 'Auslöser'), _e8_feld(e, 'Hülle'), _e8_feld(e, 'Zweck')) == (
            zeile['ausloeser'], zeile['huelle'], zeile['zweck']), fall
    alle = list(range(len(z)))
    with _e8_offen(e2, E9_HO) as page:
        _e9_optionsnamen(page, ('konfiguriert', 'Ereignis', 'Hook'), E9_HO)
        _e7_reihenfolge(page, [
            ('quelle', alle), ('ereignis', sorted(alle, key=lambda i: z[i]['ereignis'])),
            ('hook', sorted(alle, key=lambda i: _e9_hookname(z[i]['huelle']).casefold()))])
        _e8_suche(page, [('Sitzungsende', [4]), ('powershell', [3]), ('--leise', [2]), ('format_pruefer', [1]),
                         ('den anker', [3]), ('nicht dokumentiert', [1])], len(z), E9_HO)
        wahl = _e8_wahl(page, 'ereignis', 'Ereignis', {E9_Z_EREIGNIS[x['ereignis']][0] for x in z}, E9_HO)
        page.select_option(wahl, 'PostToolUse')
        assert sorted(_sichtbare_eintraege(page)) == [1, 3]
        page.select_option(wahl, '')
        _e9_alle_auf_zu(page, len(z), E9_HO)


def _e9_pruefen_sk(e2):
    z = _e9_skripte()
    _, eintraege = _e9_seite(e2, E9_SK, len(z))
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'sk_tab Platz {i}'
        assert _glatt(_e9_zelle(e, 'Skript')) == zeile['name'], fall
        assert zeile['zweck'] in _glatt(_e9_zelle(e, 'Zweck')), fall
        assert (_e8_feld(e, 'Skript'), _e8_feld(e, 'Zweck')) == (zeile['name'], zeile['zweck']), fall
    alle = list(range(len(z)))
    with _e8_offen(e2, E9_SK) as page:
        _e9_optionsnamen(page, ('Dokumentierte', 'Name'), E9_SK)
        _e7_reihenfolge(page, [('doku', sorted(alle, key=lambda i: z[i]['zweck'] == E9_OHNE_ZWECK)),
                               ('name', sorted(alle, key=lambda i: z[i]['name']))])
        _e8_suche(page, [('mike_', [2]), ('das tor', [4]), ('.py', alle)], len(z), E9_SK)
        wahl = _e8_wahl(page, 'zweck', 'Zweck', ['dokumentiert', 'nicht dokumentiert'], E9_SK)
        page.select_option(wahl, label='dokumentiert')
        assert sorted(_sichtbare_eintraege(page)) == [0, 2, 4]
        page.select_option(wahl, label='nicht dokumentiert')
        assert sorted(_sichtbare_eintraege(page)) == [1, 3]
        page.select_option(wahl, '')
        _e9_alle_auf_zu(page, len(z), E9_SK)


def _e9_pruefen_mo(e2):
    z = _e9_modelle()['matrix']
    _, eintraege = _e9_seite(e2, E9_MO, len(z))
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'mo_matrix Platz {i}'
        assert _glatt(_e9_zelle(e, 'Modell')) == zeile['modell'], fall
        assert _glatt(_e9_zelle(e, 'Hersteller')) == zeile['hersteller'], fall
        assert E9_Z_STAERKE[zeile['staerke']][0] in _glatt(_e9_zelle(e, 'Stärke')), fall
        rollen = _glatt(_e9_zelle(e, 'Rollen'))
        assert all(E9_Z_ROLLE[r][0] in rollen for r in zeile['rollen']), f'{fall}: {rollen!r}'
        assert (_e8_feld(e, 'Modell'), _e8_feld(e, 'Hersteller')) == (zeile['modell'], zeile['hersteller']), fall
        assert E9_Z_STAERKE[zeile['staerke']][0] in _e8_feld(e, 'Stärke'), fall
        offen = _e8_feld(e, 'Freigegebene Rollen')
        assert all(E9_Z_ROLLE[r][0] in offen for r in zeile['rollen']), f'{fall}: {offen!r}'
    alle = list(range(len(z)))
    rang = list(E9_Z_STAERKE)
    with _e8_offen(e2, E9_MO) as page:
        _e9_optionsnamen(page, ('Referenz', 'Name', 'Stärke'), E9_MO)
        _e7_reihenfolge(page, [('quelle', alle), ('name', sorted(alle, key=lambda i: z[i]['modell'])),
                               ('staerke', sorted(alle, key=lambda i: rang.index(z[i]['staerke'])))])
        _e8_suche(page, [('zeisig', [2]), ('anthropic', [0, 3]), ('Spitzenklasse', [1, 3]), ('Erkundung', [2, 4])],
                  len(z), E9_MO)
        rolle = _e8_wahl(page, 'rolle', 'Rolle', {E9_Z_ROLLE[r][0] for x in z for r in x['rollen']}, E9_MO)
        staerke = _e8_wahl(page, 'staerke', 'Stärke', {E9_Z_STAERKE[x['staerke']][0] for x in z}, E9_MO)
        hersteller = _e8_wahl(page, 'hersteller', 'Hersteller', {x['hersteller'] for x in z}, E9_MO)
        page.select_option(rolle, 'pruefung')
        assert sorted(_sichtbare_eintraege(page)) == [0, 1], 'Rolle gilt je Element der Liste'
        page.select_option(rolle, 'bau')
        assert sorted(_sichtbare_eintraege(page)) == [0, 3], 'Rolle „bau“ darf „bau-aufsicht“ nicht treffen'
        page.select_option(staerke, 'frontier')
        assert sorted(_sichtbare_eintraege(page)) == [3]
        page.select_option(staerke, '')
        page.select_option(rolle, '')
        page.select_option(hersteller, 'Google')
        assert sorted(_sichtbare_eintraege(page)) == [2, 4]
        page.select_option(hersteller, '')
        _e9_alle_auf_zu(page, len(z), E9_MO)


def _e9_pruefen_le(e2):
    z = _e9_ziele()
    _, eintraege = _e9_seite(e2, E9_LE, len(z))
    for i, zeile in enumerate(z):
        e, fall = eintraege[i], f'le_dienste {zeile["dienst"]}'
        wort = E9_Z_LAGE[str(zeile['oben']).lower()][0]
        assert _glatt(_e9_zelle(e, 'Dienst')) == zeile['dienst'], fall
        assert _glatt(_e9_zelle(e, 'Lage')) == wort, f'{fall}: {_glatt(_e9_zelle(e, "Lage"))!r}'
        assert (_e8_feld(e, 'Dienst'), _e8_feld(e, 'Oben')) == (zeile['dienst'], wort), fall
    alle = list(range(len(z)))
    name = [x['dienst'].casefold() for x in z]
    with _e8_offen(e2, E9_LE) as page:
        _e9_optionsnamen(page, ('Unten', 'Name'), E9_LE)
        _e7_reihenfolge(page, [('lage', sorted(alle, key=lambda i: (z[i]['oben'], name[i]))),
                               ('name', sorted(alle, key=lambda i: name[i]))])
        _e8_suche(page, [('otel', [2]), ('unten', [1, 3])], len(z), E9_LE)
        lage = _e8_wahl(page, 'lage', 'Lage', {'oben', 'unten'}, E9_LE)
        page.select_option(lage, 'unten')
        assert sorted(_sichtbare_eintraege(page)) == [1, 3]
        page.select_option(lage, '')
        _e9_alle_auf_zu(page, len(z), E9_LE)


def test_e9_listen_alle_erreichbar_suche_reihenfolge(e2):
    """Beispiel 8, vier Seiten: alle Einträge der Quelle mit allen Feldern, Suche, Reihenfolge, Auswahl, Leerstände.

    Nächster: test_e8_listen_alle_erreichbar_suche_reihenfolge (andere Seiten);
    nur neu: Einträge oder Felder fehlen, falsche Vorgabe oder Sortierung, Suche oder Auswahl verlieren Einträge,
    Rolle „bau“ trifft auch „bau-aufsicht“, leeres Feld als Lücke, leere Liste ohne den heutigen Satz.
    Grenze: Fixture-Daten; Tempo und Lesbarkeit prüft er nicht.
    """
    with _e9_daten(e2):
        _e9_pruefen_ho(e2)
        _e9_pruefen_sk(e2)
        _e9_pruefen_mo(e2)
        _e9_pruefen_le(e2)
    leer_hook = _e9_hook('Stop', '', _e9_befehl('leer.sh'), '')
    leer_modell = {'modell': 'Leermodell', 'hersteller': '', 'staerke': '', 'rollen': []}
    with _e9_daten(e2, hooks_skripte=_e9_hs([leer_hook], [{'name': 'leer.py', 'zweck': ''}]),
                   modelle=_e9_modelle([leer_modell])):
        for slug, felder in ((E9_HO, ('Auslöser', 'Zweck')), (E9_SK, ('Zweck',)),
                             (E9_MO, ('Hersteller', 'Stärke', 'Freigegebene Rollen'))):
            _, eintraege = _e9_seite(e2, slug, 1)
            for feld in felder:
                assert _e8_feld(eintraege[0], feld) == E9_LEER, f'{slug}: {feld} {_e8_feld(eintraege[0], feld)!r}'
                spalte = 'Rollen' if feld == 'Freigegebene Rollen' else feld
                assert E9_LEER in _glatt(_e9_zelle(eintraege[0], spalte)), f'{slug}: Kurzzeile {spalte}'
    with _e9_daten(e2, hooks_skripte=_e9_hs([], []), modelle=_e9_modelle([]), leistung=_e9_leistung(e2, [])):
        for slug in E9_SEITEN:
            dom = _e8_dom(e2, slug)
            panel = _glatt(dom.select_one('[id^="p-"]'))
            assert E9_LEERLISTE in panel and not dom.select('.dl-eintrag'), f'{slug}: {panel[:200]!r}'
            assert 'Bestand nicht ermittelt' not in _glatt(dom), f'{slug}: leere Liste als Ausfall'


E9_KARTEN = {
    E9_HO: (('hook_eintraege', 'hooks_skripte', 'Einträge'), ('huellen', 'hooks_skripte', 'Dateien')),
    E9_SK: (('skripte_gesamt', 'hooks_skripte', 'Skripte'), ('python_dateien', 'hooks_skripte', 'Dateien'),
            ('eintraege_gesamt', 'hooks_skripte', 'Einträge'), ('hook_dateien', 'hooks_skripte', 'Dateien')),
    E9_MO: (('basismodelle', 'modelle', 'Modelle'), ('abrufnamen', 'modelle', 'Namen'),
            ('mit_freigabe', 'modelle', 'Modelle'), ('bauer_kandidaten', 'modelle', 'Kandidaten'),
            ('pruefer_kandidaten', 'modelle', 'Kandidaten')),
    E9_LE: (('ziele.oben', 'leistung', 'Dienste'), ('ziele.unten', 'leistung', 'Dienste')),
}


def _e9_kartenzahlen(e2):
    daten = _e9_alle_daten(e2)
    ziele = daten['leistung']['ziele']
    daten['leistung'] = {'ziele.oben': sum(z['oben'] for z in ziele), 'ziele.unten': sum(not z['oben'] for z in ziele)}
    return {(slug, feld): daten[quelle][feld] for slug, karten in E9_KARTEN.items() for feld, quelle, _ in karten}


def test_e9_kopfkarten_mit_einheit(e2):
    """Beispiel 8, „Kopf, Kennzahlen“: Zahlen der Quelle mit Einheit; fehlender Wert nie als 0.

    Nächster: test_e8_kopfkarten (andere Seiten);
    nur neu: Karte fehlt, zählt falsch, steht ohne Einheit, fehlender Wert erscheint als 0 oder leer.
    Grenze: Fixture-Daten; Aussehen prüft Hans.
    """
    with _e9_daten(e2):
        zahlen = _e9_kartenzahlen(e2)
        for slug, karten in E9_KARTEN.items():
            kopf = _e8_dom(e2, slug).select_one('.detail-kopf')
            for feld, _, einheit in karten:
                text = _glatt(_feld(kopf, f'daten.{feld}', slug))
                assert re.search(rf'(?<![\d.,:]){zahlen[slug, feld]}\s+{einheit}\b', text), (
                    f'{slug}: daten.{feld} ohne „{zahlen[slug, feld]} {einheit}“: {text!r}')
        sk = _glatt(_e8_dom(e2, E9_SK).select_one('.detail-kopf'))
        for wort in ('.py-Dateien in scripts/', 'Einträge gesamt (Python-Dateien und zusätzlich dokumentierte Namen)',
                     'Dateien in scripts/hooks/'):
            assert wort in sk, f'sk_tab: Kartenwort {wort!r} fehlt'
    ohne_hs = dict(_e9_hs(), **{f: None for s in (E9_HO, E9_SK) for f, _, _ in E9_KARTEN[s]})
    ohne_mo = dict(_e9_modelle(), **{f: None for f, _, _ in E9_KARTEN[E9_MO]})
    ohne_le = {k: v for k, v in _e9_leistung(e2).items() if k != 'ziele'}
    with _e9_daten(e2, pruefen=False, hooks_skripte=ohne_hs, modelle=ohne_mo, leistung=ohne_le):
        for slug, karten in E9_KARTEN.items():
            kopf = _e8_dom(e2, slug).select_one('.detail-kopf')
            for feld, _, _ in karten:
                text = _glatt(_feld(kopf, f'daten.{feld}', slug))
                assert 'Bestand nicht ermittelt' in text, f'{slug}: daten.{feld} {text!r}'
                assert not re.search(r'(?<![\d.:])0(?![\d.:])', text), f'{slug}: 0 statt Lücke {text!r}'


def _e9_rollen_pillen(node, rollen, fall):
    farbig = [p for p in node.select('.pill') if p.has_attr('data-z') or E8_FARBEN & set(p.get('class', []))]
    ist = sorted((_glatt(p), p.get('data-z'), sorted(E8_FARBEN & set(p.get('class', []))), p.get('title'))
                 for p in farbig)
    soll = sorted((E9_Z_ROLLE[r][0], 'info', ['info'], f'Original: {r}') for r in rollen if r in E9_Z_ROLLE)
    assert ist == soll, f'{fall}: {rollen}: {ist}'
    assert all(r in _glatt(node) for r in rollen if r not in E9_Z_ROLLE), f'{fall}: unbekannte Rolle fehlt'


def test_e9_zustand_als_wort_mit_farbe(e2):
    """W14 E9 „Wort statt true/false“: Ereignis, Stärke, Rolle, Lage, Zweck-Stand als Wort mit Farbe und Original.

    Nächster: test_e8_zustand_als_wort_mit_farbe (andere Seiten und Werte);
    nur neu: Rohwort oder true/false statt Wort, falsche oder fehlende Farbe, fehlendes Original, unbekannter Wert leer
    oder gefärbt, Auslöser-Muster übersetzt, Suche findet nur Wort oder nur Rohwert, Auswahl verliert den Rohwert.
    Grenze: Fixture-Daten; der Farbton selbst bleibt Hans' Abnahme.
    """
    ereignisse = [*E9_Z_EREIGNIS, 'NeuesEreignis']
    muster = ('(alle)', '.*', 'Bash|PowerShell')
    hooks = [_e9_hook(x, muster[i % 3], _e9_befehl(f'h{i}.sh'), E9_OHNE_ZWECK if i == 1 else f'Zweckzeile {i}')
             for i, x in enumerate(ereignisse)]
    matrix = [{'modell': f'Modell {i}', 'hersteller': 'Haus', 'staerke': s, 'rollen': r} for i, (s, r) in enumerate((
        ('frontier', ['pruefung', 'bau']), ('stark', ['bau-aufsicht', 'recon']), ('leicht-schnell', ['routing']),
        ('riesig', ['orakel', 'bau'])))]
    ziele = [{'dienst': 'eins', 'oben': True}, {'dienst': 'zwei', 'oben': False},
             {'dienst': 'drei', 'oben': 'vielleicht'}]
    skripte = _e9_skripte()
    with _e9_daten(e2, pruefen=False, hooks_skripte=_e9_hs(hooks), modelle=_e9_modelle(matrix),
                   leistung=_e9_leistung(e2, ziele)):
        _, eintraege = _e9_liste(e2, E9_HO, len(hooks))
        for i, z in enumerate(hooks):
            _e8_pille(_e9_zelle(eintraege[i], 'Ereignis'), z['ereignis'], E9_Z_EREIGNIS, f'ho_tab {i}')
            _e8_pille(_e9_zelle(eintraege[i], 'Zweck'), z['zweck'],
                      {E9_OHNE_ZWECK: (E9_OHNE_ZWECK, 'mute')}, f'ho_tab Zweck {i}')
            assert _glatt(_e9_zelle(eintraege[i], 'Auslöser')) == z['ausloeser'], f'ho_tab {i}: Auslöser übersetzt'
            wort = E9_Z_EREIGNIS.get(z['ereignis'], (z['ereignis'],))[0]
            assert wort in _e8_feld(eintraege[i], 'Ereignis'), f'ho_tab {i}: aufgeklappt ohne {wort!r}'
        _, eintraege = _e9_liste(e2, E9_SK, len(skripte))
        for i, z in enumerate(skripte):
            _e8_pille(_e9_zelle(eintraege[i], 'Zweck'), z['zweck'],
                      {E9_OHNE_ZWECK: (E9_OHNE_ZWECK, 'mute')}, f'sk_tab {i}')
        _, eintraege = _e9_liste(e2, E9_MO, len(matrix))
        for i, z in enumerate(matrix):
            _e8_pille(_e9_zelle(eintraege[i], 'Stärke'), z['staerke'], E9_Z_STAERKE, f'mo_matrix {i}')
            _e9_rollen_pillen(_e9_zelle(eintraege[i], 'Rollen'), z['rollen'], f'mo_matrix {i}')
            wort = E9_Z_STAERKE.get(z['staerke'], (z['staerke'],))[0]
            assert wort in _e8_feld(eintraege[i], 'Stärke'), f'mo_matrix {i}: aufgeklappt ohne {wort!r}'
            offen = _e8_feld(eintraege[i], 'Freigegebene Rollen')
            assert all(E9_Z_ROLLE.get(r, (r,))[0] in offen for r in z['rollen']), f'mo_matrix {i}: {offen!r}'
        _, eintraege = _e9_liste(e2, E9_LE, len(ziele))
        for i, z in enumerate(ziele):
            roh = str(z['oben']).lower()
            _e8_pille(_e9_zelle(eintraege[i], 'Lage'), roh, E9_Z_LAGE, f'le_dienste {i}')
            assert _e8_feld(eintraege[i], 'Oben') == E9_Z_LAGE.get(roh, (roh,))[0], f'le_dienste {i}: Feld Oben'
            assert not re.search(r'\b(true|false)\b', _glatt(eintraege[i])), f'le_dienste {i}: true/false sichtbar'

        def plaetze(zeilen, bedingung):
            return [i for i, z in enumerate(zeilen) if bedingung(z)]

        with _e8_offen(e2, E9_HO) as page:
            for roh, (wort, _) in E9_Z_EREIGNIS.items():
                # „Stop“ steckt auch in „SubagentStop“.
                soll = plaetze(hooks, lambda z, r=roh: r.casefold() in z['ereignis'].casefold())
                _e8_suche(page, [(wort, plaetze(hooks, lambda z, r=roh: z['ereignis'] == r)), (roh, soll)],
                          len(hooks), E9_HO)
            _e8_wahl_werte(page, 'ereignis',
                           {(x, E9_Z_EREIGNIS.get(x, (x,))[0]) for x in ereignisse}, E9_HO)
        with _e8_offen(e2, E9_MO) as page:
            _e8_suche(page, [('Spitzenklasse', [0]), ('frontier', [0]), ('leicht und schnell', [2]),
                             ('leicht-schnell', [2]), ('Prüfung', [0]), ('pruefung', [0]), ('Verteilen', [2]),
                             ('routing', [2]), ('orakel', [3]), ('riesig', [3])], len(matrix), E9_MO)
            _e8_wahl_werte(page, 'staerke', {(z['staerke'], E9_Z_STAERKE.get(z['staerke'], (z['staerke'],))[0])
                                             for z in matrix}, E9_MO)
            _e8_wahl_werte(page, 'rolle', {(r, E9_Z_ROLLE.get(r, (r,))[0]) for z in matrix for r in z['rollen']},
                           E9_MO)
        with _e8_offen(e2, E9_LE) as page:
            _e8_suche(page, [('oben', [0]), ('unten', [1]), ('true', [0]), ('false', [1]), ('vielleicht', [2])],
                      len(ziele), E9_LE)
            _e8_wahl_werte(page, 'lage', {(w, w) for w in ('oben', 'unten', 'vielleicht')}, E9_LE)


def _e9_lang(anfang):
    """Zweck in Live-Länge (bis 4185 Zeichen): Zeilen, ein untrennbares Stück und HTML-Text."""
    return f'{anfang} {E9_XSS}\nZweite Zeile ' + 'x' * 300 + '\n' + 'und weiter ' * 340 + 'SCHLUSSWORT'


def test_e9_zweck_kurzzeile_und_langtext(e2):
    """W14 E9 „in den aufklappbaren Langtext“: Kurzzeile eine Zeile, der volle Zweck beim Aufklappen.

    Nächster: test_langer_textschluessel_bleibt_in_seiner_spalte (Gruppenschlüssel);
    nur neu: der lange Zweck füllt die Kurzzeile, ist aufgeklappt gekürzt, läuft seitlich hinaus oder wird als HTML
    gelesen. Grenze: ho_tab und sk_tab, 1600 px.
    """
    hooks, skripte = _e9_hooks(), _e9_skripte()
    hooks[0]['zweck'], skripte[0]['zweck'] = _e9_lang('Langer Hook-Zweck'), _e9_lang('Langer Skript-Zweck')
    assert len(skripte[0]['zweck']) > 4000
    fehler = []
    with _e9_daten(e2, hooks_skripte=_e9_hs(hooks, skripte)):
        for slug, zeilen in ((E9_HO, hooks), (E9_SK, skripte)):
            dom, eintraege = _e9_liste(e2, slug, len(zeilen))
            _e8_sauber(dom, slug)
            voll = ' '.join(zeilen[0]['zweck'].split())
            assert _e8_feld(eintraege[0], 'Zweck') == voll, f'{slug}: Langtext unvollständig'
            with _browser(viewport={'width': 1600, 'height': 900}) as page:
                _e4_oeffnen(page, e2, slug, fehler)
                auswahl = '.detail-liste details.dl-eintrag[data-pos="{}"]'
                hoehe = 'e => e.querySelector("summary").getBoundingClientRect().height'
                lang = page.locator(auswahl.format(0)).evaluate(hoehe)
                kurz = page.locator(auswahl.format(4)).evaluate(hoehe)
                assert lang <= kurz * 1.5, f'{slug}: Kurzzeile {lang} px hoch statt {kurz} px (eine Zeile)'
                assert not page.locator(auswahl.format(0) + ' pre, ' + auswahl.format(0) + ' h3').first.is_visible()
                _aufklappen(page, auswahl.format(0))
                wert = page.locator(auswahl.format(0)).locator('h3', has_text=re.compile('^Zweck$')).locator(
                    'xpath=following-sibling::*[1]')
                assert wert.is_visible() and 'SCHLUSSWORT' in wert.inner_text(), f'{slug}: Ende nicht sichtbar'
                assert wert.evaluate('e => e.scrollWidth <= e.clientWidth + 1'), f'{slug}: Langtext läuft hinaus'
                assert page.evaluate('() => document.documentElement.scrollWidth') <= 1601, f'{slug}: Überlauf'
                assert page.evaluate('() => window.__xss') is None
    assert not fehler, fehler


def _e9_kurz_pruefen(eintrag, zelle, original, kurz, aktuell, fall):
    """Die Kurzfassungs-Regel an einer Kurzzeile; `zelle` ist das Element, das Text oder Kurzfassung trägt."""
    summary = eintrag.select_one('summary')
    marken = [_glatt(m) for m in summary.select('.dl-marke')]
    gueltig = bool(kurz) and aktuell is True
    text = _glatt(zelle)
    if gueltig:
        assert kurz in text and original not in text, f'{fall}: Kurzfassung statt Original erwartet: {text!r}'
        assert any(original in t for t in _e9_titel(eintrag)), f'{fall}: Original fehlt im Tooltip'
    else:
        assert original in text, f'{fall}: Original fehlt: {text!r}'
        assert not kurz or kurz not in _glatt(summary), f'{fall}: ungültige Kurzfassung sichtbar'
    assert marken == ([E9_VERALTET] if kurz and not gueltig else []), f'{fall}: Marken {marken}'


E9_KURZSTAENDE = (('Kurz gemerkt', True), ('Ueberholt nein', False), ('Ueberholt unklar', None),
                  ('Ueberholt Zeichenkette', 'true'), ('', True), (None, None))


def test_e9_hook_kurzfassung_als_kurzzeile(e2):
    """W14 E3b-Hinweis aus E4 „E6 und E9 nutzen sie als Kurzzeile“: gültige Kurzfassung statt Zweck.

    Nächster: test_kurzzeile_veraltet_oder_unklar_zeigt_rohtext_mit_marke (Handgriffe);
    nur neu: ho_tab zeigt die Kurzfassung nicht, zeigt eine ungeprüfte (auch "true" als Zeichenkette), verliert das
    Original, setzt „veraltet“ ohne Kurzfassung oder die Suche findet eine veraltete.
    Grenze: Fixture-Daten; ein Eintrag je Stand.
    """
    hooks = [_e9_hook('Stop', '(alle)', _e9_befehl(f'k{i}.sh'), f'Ausfuehrlicher Zweck Nummer {i}', k, a)
             for i, (k, a) in enumerate(E9_KURZSTAENDE)]
    with _e9_daten(e2, pruefen=False, hooks_skripte=_e9_hs(hooks)):
        _, eintraege = _e9_liste(e2, E9_HO, len(hooks))
        for i, z in enumerate(hooks):
            _e9_kurz_pruefen(eintraege[i], _e9_zelle(eintraege[i], 'Zweck'), z['zweck'], z['kurz_text'],
                             z['kurz_aktuell'], f'ho_tab {i}')
            assert _e8_feld(eintraege[i], 'Zweck') == z['zweck'], f'ho_tab {i}: Volltext'
        with _e8_offen(e2, E9_HO) as page:
            _e8_suche(page, [('Kurz gemerkt', [0]), ('Zweck Nummer 0', [0]), ('Ueberholt', [])], len(hooks), E9_HO)


def test_e9_wartende_zeigen_kurzfassung(e2):
    """W14 E3b-Hinweis aus E6 „die Wartenden-Seiten zeigen sie noch nicht“: w_tab und w_kpi.

    Nächster: test_wartende_liste_zeigt_alle_tickets_mit_frage (ohne Kurzfassung);
    nur neu: die Kurzfassung des Titels fehlt, eine ungeprüfte steht da, Titel, Frage oder Ticket-Link gehen dabei
    verloren, die Suche findet eine veraltete. Grenze: Fixture-Daten.
    """
    daten = _e4_wartende()
    zeilen = daten['eintraege']
    for z, (kurz, aktuell) in zip(zeilen, E9_KURZSTAENDE, strict=False):
        z['kurz_text'], z['kurz_aktuell'] = kurz, aktuell
    with _e9_daten(e2, pruefen=False, wartende=daten):
        for slug in E4_WARTENDE:
            dom, eintraege = _e4_liste(e2, slug, len(zeilen))
            _e8_sauber(dom, slug)
            for i, z in enumerate(zeilen):
                e, fall = eintraege[i], f'{slug}, #{z["nr"]}'
                titel = ' '.join(z['titel'].split())
                _e9_kurz_pruefen(e, e.select_one('summary .dl-kurz'), titel, z['kurz_text'], z['kurz_aktuell'], fall)
                assert z['frage'] in _glatt(e.select_one('summary')), f'{fall}: Frage fehlt'
                assert [a.get_text() for a in e.select('summary .dl-kurz a')] == [f'#{z["nr"]}'], f'{fall}: Link'
                assert titel in _glatt(_koerper(e)), f'{fall}: Titel fehlt aufgeklappt'
            fehler = []
            with _browser() as page:
                _e4_oeffnen(page, e2, slug, fehler)
                _suche_pruefen(page, [('kurz gemerkt', [0]), ('lagerraum', [0]), ('ueberholt', []),
                                      ('pumpe', [1])], len(zeilen), 'Tickets', slug)
            assert not fehler, fehler


def _e9_werte(e2):
    """Je Seite (Feld, mögliche Schreibweisen); welche Angaben zählen, entscheidet der Vorher-Stand."""
    hs, mo, ziele = _e9_hs(), _e9_modelle(), _e9_ziele()
    ho = [(f, (z[f],)) for z in hs['hooks'] for f in ('ereignis', 'ausloeser', 'huelle', 'zweck')]
    sk = [(f, (z[f],)) for z in hs['skripte'] for f in ('name', 'zweck')]
    mm = [(f, (z[f],)) for z in mo['matrix'] for f in ('modell', 'hersteller', 'staerke')]
    mm += [('rolle', (r,)) for z in mo['matrix'] for r in z['rollen']]
    le = [('dienst', (z['dienst'],)) for z in ziele]
    le += [('oben', (str(z['oben']).lower(),)) for z in ziele]
    for slug, liste in ((E9_HO, ho), (E9_SK, sk), (E9_MO, mm)):
        liste += [(feld, (str(hs[feld] if quelle == 'hooks_skripte' else mo[feld]),))
                  for feld, quelle, _ in E9_KARTEN[slug]]
    return {E9_HO: ho, E9_SK: sk, E9_MO: mm, E9_LE: le}


# Heutige Überschriften, Kartenwörter und Sätze; welche davon eine Seite zeigt, entscheidet der Vorher-Stand.
E9_TEXTE = ('Hooks – Tabelle', 'Skripte', 'Modelle mit Freigabe', 'Dienste – Prometheus', 'Ereignis', 'Auslöser',
            'Hülle', 'Zweck', 'Skript', 'Modell', 'Hersteller', 'Stärke', 'Freigegebene Rollen', 'Dienst', 'Oben',
            '.py-Dateien in scripts/', 'Einträge gesamt (Python-Dateien und zusätzlich dokumentierte Namen)',
            'Dateien in scripts/hooks/', 'Skripte gesamt', 'Quelle liefert dazu nichts')
E9_KACHELN = ('ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste', 'w_kpi', 'w_tab')


def test_e9_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """W14 „Nichts wird gelöscht“: jede heute gezeigte Angabe der vier Seiten samt Quelle, Sätzen und Ausfall bleibt.

    Absicherung: darf grün sein. Nächster: test_e8_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der vier Seiten verliert beim Umbau Wert, Überschrift, Satz, Quellen-Zeile oder Ausfall-Meldung;
    die Startseiten-Kacheln ändern sich. Vorher = Commit VOR_E9 auf denselben Daten. Werte, die als Wort stehen,
    zählen über den Tooltip. Grenze: Fixture-Daten; ob ein Wert beim richtigen Eintrag steht, prüfen die Tests davor.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E9}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        if pfad == 'glance.yml':
            inhalt = _mit_review_spalte(inhalt.decode('utf-8')).encode('utf-8')
        (alt / pfad).write_bytes(inhalt)
    gefunden, fehlt = {}, []
    with _e9_daten(e2) as erzeugt, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        werte = _e9_werte(e2)
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E9_SEITEN:
            vorher, links, quelle = _e8_sichtbar(bestand.warte_auf(_mit_stand(alt_url, slug, erzeugt),
                                                                   f'{slug}: Vorher-Stand zeigt die Daten nicht'))
            nachher, neue_links, neue_quelle = _e8_sichtbar(bestand.http(f'{e2.url}/api/pages/{slug}/content/'))
            soll = [*werte[slug], *[('text', (t,)) for t in E9_TEXTE]]
            gezeigt = [(f, v) for f, v in soll if _e7_steht(v, vorher)]
            gefunden[slug] = len(gezeigt)
            fehlt += [f'{slug}: {f} = {v[0]!r}' for f, v in gezeigt if not _e7_steht(v, nachher)]
            fehlt += [f'{slug}: Link {h}' for h in sorted(links - neue_links) if h.startswith('http')]
            assert quelle, f'{slug}: Testaufbau ohne Quellen-Zeile'
            if neue_quelle != quelle:
                fehlt.append(f'{slug}: Quelle {neue_quelle!r} statt {quelle!r}')
        mindest = {E9_HO: 24, E9_SK: 17, E9_MO: 28, E9_LE: 13}
        assert all(gefunden[s] >= n for s, n in mindest.items()), f'Testaufbau: Vorher-Stand fast leer {gefunden}'
        assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:12]}'

        def startseite(url):
            def lesen():
                html = bestand.http(f'{url}/api/pages/uebersicht/content/')
                teile = [bestand.kachel_html(html, k) for k in E9_KACHELN]
                marke = erzeugt.replace('+', '&#43;')
                return teile if all(f'data-erzeugt="{marke}"' in t for t in teile[:4]) else None
            return bestand.warte_auf(lesen, 'Startseite zeigt die Daten nicht')

        _e11_startseite_vergleichen(E9_KACHELN, startseite(e2.url), startseite(alt_url))

        # Ausfall-Meldung: was der Vorher-Stand bei fehlender Quelle sagt, sagt die neue Seite auch.
        for quelle in ('hooks_skripte', 'modelle', 'leistung'):
            with _quelle_ersetzt(e2, quelle, None):
                (alt_ziel / f'assets/daten/{quelle}.json').unlink()
                for slug in E9_QUELLE_SEITEN[quelle]:
                    texte = []
                    for url in (alt_url, e2.url):
                        def ausgefallen(url=url, slug=slug):
                            dom = _dom(bestand.http(f'{url}/api/pages/{slug}/content/'))
                            kopf = dom.select_one('.detail-kopf')
                            return dom if kopf is not None and not kopf.get('data-erzeugt') else None
                        texte.append(_glatt(bestand.warte_auf(ausgefallen, f'{slug}: Ausfall nicht übernommen')))
                    saetze = [s for s in ('nicht abgerufen', 'Bestand nicht ermittelt', 'fehlt', 'Quelle: ' + quelle)
                              if s in texte[0]]
                    assert saetze, f'{slug}: Testaufbau, Vorher-Stand ohne Ausfall-Meldung {texte[0][-300:]!r}'
                    assert all(s in texte[1] for s in saetze), f'{slug}: Ausfall-Meldung {saetze} fehlt'


def test_e9_ausfall_zeigt_letzten_datenstand(e2):
    """W14 E3b-Hinweis aus E6 „bleibt die Liste mit Hinweis stehen“, alle vier Seiten.

    Nächster: test_e8_ausfall_zeigt_letzten_datenstand (andere Seiten);
    nur neu: trotz vorhandener daten verschwinden die Einträge, der Hinweis fehlt, der Kopf zeigt alte Zahlen als
    aktuell; ohne daten oder bei ungültiger Antwort erscheinen Einträge oder eine 0.
    Grenze: Fixture-Hülle; den Sammler-Ausfall prüfen die Erzeuger-Tests.
    """
    anzahl = {E9_HO: 5, E9_SK: 5, E9_MO: 5, E9_LE: 6}
    fehler = []
    for nummer, (quelle, daten) in enumerate(_e9_alle_daten(e2).items()):
        seiten = E9_QUELLE_SEITEN[quelle]
        stand, ohne = f'2026-12-24T0{nummer + 1}:00:00+00:00', f'2026-12-24T1{nummer}:00:00+00:00'
        with _quelle_ersetzt(e2, quelle, _e6_huelle(quelle, daten, stand)):
            for slug in seiten:
                dom = _dom(bestand.warte_auf(_mit_stand(e2.url, slug, stand), f'{slug}: Stand nicht übernommen'))
                kopf, panel = dom.select_one('.detail-kopf'), _glatt(dom.select_one('[id^="p-"]'))
                ist = len(dom.select('.detail-liste details.dl-eintrag'))
                if ist != anzahl[slug]:
                    fehler.append(f'{slug}: {ist} statt {anzahl[slug]} Einträge ({panel[:80]!r})')
                    continue
                assert 'Bestand nicht ermittelt' in _glatt(kopf), f'{slug}: Kopf ohne Ausfall-Satz'
                assert not kopf.select('.dk-kennzahl b, .dk-balken'), f'{slug}: Kopf zeigt Zahlen'
                assert E6_AUSFALL in panel and E9_LEERLISTE not in panel, f'{slug}: {panel[:200]!r}'
        for inhalt, erzeugt in ((_e6_huelle(quelle, daten, stand, schema=2), None),
                                (_e6_huelle(quelle, None, ohne), ohne)):
            with _quelle_ersetzt(e2, quelle, inhalt):
                for slug in seiten:
                    def gelesen(slug=slug, erzeugt=erzeugt):
                        dom = _e4_dom(e2, slug)
                        kopf = dom.select_one('.detail-kopf')
                        return dom if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None
                    dom = bestand.warte_auf(gelesen, f'{slug}: Stand ohne daten nicht übernommen')
                    panel = _glatt(dom.select_one('[id^="p-"]'))
                    if 'Bestand nicht ermittelt' not in _glatt(dom.select_one('.detail-kopf')):
                        fehler.append(f'{slug}: Kopf ohne „Bestand nicht ermittelt“ (ohne daten)')
                    elif 'Bestand nicht ermittelt' not in panel or E9_LEERLISTE in panel or dom.select('.dl-eintrag'):
                        fehler.append(f'{slug}: ohne daten {panel[:120]!r}')
    assert not fehler, fehler


def _e9_offene_nach_neuladen(e2, slug, quelle, offen, neu, anzahl, fehler):
    """Öffnet Plätze, schreibt neu (None: dieselben Daten), lädt neu und nennt die offenen Plätze."""
    panel = slug.removesuffix('-detail')
    with _browser() as page:
        page.clock.install()
        _e4_oeffnen(page, e2, slug, fehler)
        for platz in offen:
            _aufklappen(page, f'#p-{panel} .detail-liste details.dl-eintrag[data-pos="{platz}"]')
        assert _e8_offene_plaetze(page) == offen, f'Aufbau {slug}'
        _e7_nachschreiben(e2, neu, slug, quelle)
        _e7_neu_laden(page)
        assert page.locator('.detail-liste details.dl-eintrag').count() == anzahl, f'{slug}: neuer Stand fehlt'
        return _e8_offene_plaetze(page)


def _e9_wandern(e2):
    """Je Seite (Quelle, Slug, Daten vorher, geöffnete Plätze, Daten nachher, dieselben Einträge an neuen Plätzen).

    Davor kommt ein Eintrag dazu, Werte ändern sich, zwei Einträge tragen denselben Schlüssel (der zweite wird geöffnet).
    """
    hooks = _e9_hooks()
    hooks.append(dict(hooks[3], zweck='zweiter Eintrag gleicher Stelle'))
    neu = [_e9_hook('Stop', '(alle)', _e9_befehl('neu.sh'), 'ganz neu'),
           *[dict(z, zweck=f'geändert {i}') for i, z in enumerate(hooks)]]
    ho = ('hooks_skripte', E9_HO, _e9_hs(hooks), [1, 5], _e9_hs(neu), [2, 6])

    skripte = [*_e9_skripte(), {'name': 'mike_waage.py', 'zweck': 'zweite Waage'}]
    neu = [{'name': 'neu.py', 'zweck': 'ganz neu'}, *[dict(z, zweck=f'geändert {i}') for i, z in enumerate(skripte)]]
    sk = ('hooks_skripte', E9_SK, _e9_hs(skripte=skripte), [1, 5], _e9_hs(skripte=neu), [2, 6])

    matrix = _e9_modelle()['matrix']
    matrix.append(dict(matrix[1], hersteller='Zweithaus'))
    neu = [{'modell': 'Neuling', 'hersteller': 'Haus', 'staerke': 'stark', 'rollen': ['bau']},
           *[dict(z, staerke='leicht-schnell', rollen=['routing']) for z in matrix]]
    mo = ('modelle', E9_MO, _e9_modelle(matrix), [3, 5], _e9_modelle(neu), [4, 6])

    ziele = [*_e9_ziele(), {'dienst': 'windows', 'oben': True}]
    neu = [{'dienst': 'neuling', 'oben': True}, *[dict(z, oben=not z['oben']) for z in ziele]]
    le = ('leistung', E9_LE, _e9_leistung(e2, ziele), [3, 6], _e9_leistung(e2, neu), [4, 7])
    return ho, sk, mo, le


def test_e9_namen_mit_sonderzeichen_fallen_nicht_weg(e2):
    """W14 E3b-Hinweis „keine GJSON-Pfade aus Namen bauen“: Sonderzeichen und HTML-Text bleiben je für sich da.

    Nächster: test_e8_namen_mit_sonderzeichen_fallen_nicht_weg (andere Seiten);
    nur neu: ein Name wird als Pfad, Muster oder HTML gelesen und fällt weg, zählt falsch, wird ausgeführt, fehlt in
    der Auswahl oder sein Geöffnetes klappt beim Neuladen zu oder überträgt sich auf den Nachbarn.
    Grenze: die sechs Namen und ein HTML-Text je Seite.
    """
    namen = [*E8_SONDER, E9_XSS]
    hooks = [_e9_hook(n, n, n, n) for n in namen]
    skripte = [{'name': n, 'zweck': n} for n in namen]
    matrix = [{'modell': n, 'hersteller': n, 'staerke': n, 'rollen': [n]} for n in namen]
    ziele = [{'dienst': n, 'oben': bool(i % 2)} for i, n in enumerate(namen)]
    anzahl = len(namen)
    fehler = []
    with _e9_daten(e2, hooks_skripte=_e9_hs(hooks, skripte), modelle=_e9_modelle(matrix),
                   leistung=_e9_leistung(e2, ziele)):
        for slug, spalten in ((E9_HO, ('Ereignis', 'Auslöser', 'Hook', 'Zweck')), (E9_SK, ('Skript', 'Zweck')),
                              (E9_MO, ('Modell', 'Stärke', 'Hersteller', 'Rollen')), (E9_LE, ('Dienst',))):
            dom, eintraege = _e9_liste(e2, slug, anzahl)
            _e8_sauber(dom, slug)
            for i, n in enumerate(namen):
                for spalte in spalten:
                    assert n in _glatt(_e9_zelle(eintraege[i], spalte)), f'{slug}: {spalte} {n!r} Platz {i}'
        for slug, ident, wort in ((E9_HO, 'ereignis', 'Ereignis'), (E9_MO, 'rolle', 'Rolle'),
                                  (E9_MO, 'staerke', 'Stärke'), (E9_MO, 'hersteller', 'Hersteller')):
            with _e8_offen(e2, slug) as page:
                wahl = _e8_wahl(page, ident, wort, namen, slug)
                for i, name in enumerate(namen):
                    page.select_option(wahl, name)
                    assert sorted(_sichtbare_eintraege(page)) == [i], f'{slug}: Auswahl {ident} {name!r}'
        for quelle, slug, daten in (('hooks_skripte', E9_HO, _e9_hs(hooks, skripte)),
                                    ('hooks_skripte', E9_SK, _e9_hs(hooks, skripte)),
                                    ('modelle', E9_MO, _e9_modelle(matrix)),
                                    ('leistung', E9_LE, _e9_leistung(e2, ziele))):
            offen = [1, 4]
            ist = _e9_offene_nach_neuladen(e2, slug, quelle, offen, daten, anzahl, fehler)
            assert ist == offen, f'{slug}: nach Neuladen offen {ist} statt {offen}'
    assert not fehler, fehler


def test_e9_offenes_uebersteht_neuladen(e2):
    """Beispiel 17 „bleibt offen“, vier Seiten: offen bleibt derselbe Eintrag, nicht der Platz.

    Nächster: test_e8_offenes_uebersteht_neuladen (andere Seiten);
    nur neu: nach dem Platz gemerkt (Nachbar geht auf), Schlüssel mit Zweck, Stärke oder Lage (klappt zu), bei
    gleichem Schlüssel gehen beide oder der falsche auf.
    Grenze: Test-Uhr; zwei geöffnete Einträge je Seite.
    """
    fehler, falsch = [], []
    for quelle, slug, daten, offen, neu, soll in _e9_wandern(e2):
        with _e9_daten(e2, **{quelle: daten}):
            _e8_dom(e2, slug)
            zahl = len(neu[{E9_HO: 'hooks', E9_SK: 'skripte', E9_MO: 'matrix', E9_LE: 'ziele'}[slug]])
            ist = _e9_offene_nach_neuladen(e2, slug, quelle, offen, neu, zahl, fehler)
            if ist != soll:
                falsch.append(f'{slug}: offen {ist} statt {soll}')
    assert not fehler, fehler
    assert not falsch, falsch


def test_e9_keine_links_ohne_ziel(e2):
    """Beispiel 8, „gleicht der Quelle“: keine der vier Quellen trägt Adressen, also kein Link ins Leere, kein Fenster.

    Nächster: test_e8_keine_links_ohne_ziel (andere Seiten);
    nur neu: die neue Liste setzt „Original öffnen“ mit leerem Ziel oder behält einen Fenster-Link ohne Fenster.
    Grenze: Fixture-Daten; Linkziele werden nicht aufgerufen.
    """
    with _e9_daten(e2):
        for slug in E9_SEITEN:
            dom = _e8_dom(e2, slug)
            assert dom.select('.dl-eintrag'), f'{slug}: Testaufbau ohne Einträge'
            leer = [str(a)[:120] for a in dom.select('.detail-kopf a, [id^="p-"] a')
                    if (a.get('href') or '').strip() == '' or a['href'].startswith('#')]
            assert not leer, f'{slug}: {leer}'
            assert not dom.select('.dl-eintrag a'), f'{slug}: Link im Eintrag ohne Quelle'
            assert 'Original öffnen' not in _glatt(dom.select_one('[id^="p-"]')), f'{slug}: Linktext ohne Ziel'


def test_e9_spaltennamen_bei_400px(e2):
    """W14 „Du suchst, statt zu lesen“: bei 400 px steht an jedem Wert sein Spaltenname.

    Nächster: test_e8_spaltennamen_bei_400px (E8-Seiten);
    nur neu: eine der vier neuen Listen blendet die Kopfzeile aus, ohne die Namen an die Werte zu setzen, oder läuft
    seitlich hinaus (auch mit langem Zweck). Grenze: 400 px, Edge.
    """
    hooks, skripte = _e9_hooks(), _e9_skripte()
    hooks[0]['zweck'], skripte[0]['zweck'] = _e9_lang('Langer Hook-Zweck'), _e9_lang('Langer Skript-Zweck')
    with _e9_daten(e2, hooks_skripte=_e9_hs(hooks, skripte)):
        for slug in E9_SEITEN:
            _e8_dom(e2, slug)
        _e8_schmal_pruefen(e2, [(slug, E9_SPALTEN[slug]) for slug in E9_SEITEN])


def test_e9_pruefer_liest_neue_seiten(e2):
    """W14 E3b-Hinweis aus E4: der Prüfer pruefen_e15 liest die neue Form und merkt fehlende und falsche Angaben.

    Nächster: test_e8_pruefer_liest_neue_seiten (andere Seiten);
    nur neu: der Leser sucht noch Tabellen und scheitert, oder er lässt einen fehlenden oder veränderten Eintrag oder
    eine fehlende oder veränderte Kopfzahl durch. Grenze: detailseiten_vollstaendig auf Fixture-Daten.
    """
    from tools.cockpit import pruefen_e15 as pe

    probe = object.__new__(pe.Probe)
    probe.ziel, probe.ce, probe.cq = e2.ziel, bestand.ce, cq
    echt = probe.detailseite
    idents = {s.removesuffix('-detail') for s in E9_SEITEN}
    werte = {'ho_tab': 'Merkt den Stand der Sitzung', 'sk_tab': 'zulu_bericht.py', 'mo_matrix': 'Kranich 4',
             'le_dienste': 'prometheus'}

    def mutiert(art):
        @contextmanager
        def kontext(page, ident):
            with echt(page, ident) as detail:
                karten = detail.locator('.detail-kopf [data-feld]')
                # Eintrag nach Identität (Quellplatz 0, dessen Werte oben stehen), nie nach Anzeige-Platz:
                # die Vorgabe-Reihenfolge stellt z. B. bei le_dienste einen anderen Eintrag nach vorn.
                eintrag = detail.locator(f'#p-{ident} .detail-liste details.dl-eintrag[data-pos="0"]')
                assert eintrag.count() == 1 and karten.count(), f'Testaufbau: {ident} ohne Eintrag oder Karte'
                if art == 'eintrag fehlt':
                    eintrag.evaluate('n => n.remove()')
                elif art == 'karte fehlt':
                    karten.first.evaluate('n => n.remove()')
                else:
                    ziel, alt, neu = ((eintrag, werte[ident], 'verfälscht') if art == 'eintrag verändert'
                                      else (karten.first, r'\d+', '999'))
                    treffer = ziel.evaluate('''(n, [alt, neu]) => {
                        const lauf = document.createTreeWalker(n, NodeFilter.SHOW_TEXT); let zahl = 0;
                        for (let t; (t = lauf.nextNode());) {
                            const vor = t.textContent; t.textContent = vor.replace(new RegExp(alt), neu);
                            zahl += vor !== t.textContent; }
                        return zahl; }''', [alt, neu])
                    assert treffer, f'Testaufbau: {ident} {art} traf nichts'
                yield detail
        return kontext

    with _e9_daten(e2):
        for slug in E9_SEITEN:
            _e8_dom(e2, slug)  # ohne neue Form ist „der Prüfer besteht“ wertlos
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (e2.ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        with _browser() as page:
            page.set_default_timeout(pe.V2 * 1000)
            page.goto(e2.url + '/uebersicht')
            gut = probe.detailseiten_vollstaendig(page, huellen, kennungen=idents)
            assert len(gut) == 4 and all(b['ok'] for b in gut.values()), {
                k: (b.get('anzahl_soll'), b.get('anzahl_ist'), b.get('kopf_soll'), b.get('kopf_ist'))
                for k, b in gut.items() if not b['ok']}
            assert all(b['kopf_soll'] for b in gut.values()), 'Prüfer liest keine Kopfzahlen'
            for art in ('eintrag fehlt', 'eintrag verändert', 'karte fehlt', 'karte verändert'):
                probe.detailseite = mutiert(art)
                schlecht = probe.detailseiten_vollstaendig(page, huellen, kennungen=idents)
                durch = [k for k, b in schlecht.items() if b['ok']]
                assert not durch, f'{art} unbemerkt: {durch}'


# W14 Nachtrag nach der Prüfung 4091a55e045f (Tests vor dem Fix).
W14_UMGEBAUT = (*E2_SEITEN, *E4_SEITEN, *E5_SEITEN, *E6_SEITEN, *E7_SEITEN, *E8_SEITEN, *E9_SEITEN)
E9_KEIN_BESTAND = 'Bestand nicht ermittelt'
# W14 E10: die zwölf Zählseiten (Vertrag am Dateiende).
E10_SEITEN = tuple(f'{t}-detail' for t in ETAPPEN['E10'])
E10_MH = 'mo_hinweis-detail'
# mo_hinweis bleibt unverändert: beim Ausfall nicht neu geprüft, seine Sätze schon.
W14_MIT_E10 = (*W14_UMGEBAUT, *E10_SEITEN)
W14_AUSFALL = tuple(s for s in W14_MIT_E10 if s != E10_MH)


def _w14_quellen():
    """Je umgestellter Seite (Quelle, Listenfelder), gelesen aus den Optionen der Seite (`reihe`)."""
    seiten = {}
    for p in bestand.config_lesen()['pages']:
        if p['slug'] in W14_UMGEBAUT:
            w = p['columns'][0]['widgets'][0]
            reihe = w['options'].get('reihe') or ''
            felder = [f.removeprefix('daten.') for f in reihe.removeprefix('[').split(']')[0].split(',') if f]
            seiten[p['slug']] = (w['url'].rsplit('/', 1)[-1].removesuffix('.json'), felder)
    # Zählliste ohne `reihe`: ihre Zeilen sind die `felder`. te_mut: ohne `verlauf` allein gilt der E8-Satz zur alten Hülle.
    zaehler = next(p['columns'][0]['widgets'][0] for p in bestand.config_lesen()['pages'] if p.get('slug') == E6_LISTE)
    seiten[E6_LISTE] = (seiten[E6_LISTE][0], [f['pfad'].removeprefix('daten.') for f in zaehler['options']['felder']])
    seiten[E8_MUT] = (seiten[E8_MUT][0], ['verlauf', 'gruppen', 'ziele'])
    seiten.update({f'{t}-detail': (E10_QUELLE[t], list(f)) for t, f in E10_PFADE.items()})
    assert sorted(seiten) == sorted(W14_AUSFALL) and all(f for _, f in seiten.values()), seiten
    return seiten


def _w14_bleibt():
    """Kopfkarten mit eigenem Quellfeld: feste Fixture-Daten und je Karte die Zahl, die sie nennt (None: ein Datum)."""
    daten = {'tests_quarantaene': _e8_quar(defekte=2), 'system': _e8_system(), 'hooks_skripte': _e9_hs(),
             'modelle': _e9_modelle()}
    karten = {
        'te_quar-detail': {'datei_zeilen': 3, 'test_zeilen': 4, 'defekte_anzahl': 2, 'liste_geaendert': None},
        'sy_dienste-detail': {'dienste.oben': 3, 'dienste.unten': 2, 'prometheus_serien': 211659,
                              'prometheus_jobs.oben': 5, 'prometheus_jobs.unten': 1},
        E9_HO: {'hook_eintraege': 5, 'huellen': 19},
        E9_SK: {'skripte_gesamt': 5, 'python_dateien': 41, 'eintraege_gesamt': 5, 'hook_dateien': 17},
        E9_MO: {'basismodelle': 23, 'abrufnamen': 31, 'mit_freigabe': 5, 'bauer_kandidaten': 6,
                'pruefer_kandidaten': 8},
        'wv_art-detail': {'gesamt': None},
        'sy_top5-detail': {'top_cpu': None, 'top_ram': None},
        'ho_ev-detail': {'hook_eintraege': 5},
        'mo_prog-detail': {'abrufnamen': 31},
        'mo_konto-detail': {'abrufnamen': 31},
    }
    return daten, karten


# Je Karte nur der Wert (nie Beschriftung wie „24 h“); Karten ohne data-feld und Balkenzeilen zählen mit.
JS_W14_KOPF = """() => ({
    alter: document.querySelector('.detail-kopf .ks-alter')?.textContent || '',
    text: [...document.querySelectorAll('.detail-kopf, [id^="p-"]')].map(n => n.innerText).join(' '),
    karten: [...document.querySelectorAll('.detail-kopf [data-feld], .detail-kopf .dk-kennzahl:not([data-feld]), '
            + '.detail-kopf .dk-halt')].map(n => ({
        feld: n.dataset.feld || '',
        wert: [...n.querySelectorAll(':scope > b')].map(b => b.textContent.trim()).join(' ')
            || (n.tagName === 'P' ? n.textContent.split(':').slice(1).join(':').trim() : '')}))})"""


def _w14_kartenmaengel(karten, weg, fest):
    """`weg` None: es gibt keine `daten`, keine Karte nennt eine Zahl. Sonst: keine Zahl aus einem fehlenden Feld,
    die Karten mit eigenem vorhandenem Feld (`fest`) bleiben mit ihrer Zahl."""
    maengel = []
    for k in karten:
        stamm = k['feld'].removeprefix('daten.').split('.')[0]
        aus_fehlendem = weg is None or not k['feld'].startswith('daten.') or stamm in weg
        if aus_fehlendem and re.search(r'\d', k['wert']):
            maengel.append(f'Kopfkarte {k["feld"] or "(ohne data-feld)"} zeigt „{k["wert"][:30]}“')
    if weg is not None:
        werte = {k['feld'].removeprefix('daten.'): k['wert'] for k in karten if k['feld']}
        for feld, zahl in fest.items():
            if feld.split('.')[0] in weg:
                continue
            wert = werte.get(feld)
            if wert is None or not (re.search(r'\d', wert) if zahl is None else _hat_zahl(wert, zahl)):
                maengel.append(f'Kopfkarte daten.{feld} aus vorhandenem Feld fehlt: {wert!r} statt {zahl}')
    return maengel


def test_w14_ausfall_ohne_daten_bricht_kein_skript(e2):
    """Beispiel 8, „Kopf, Kennzahlen und eine Liste“: auch ohne `daten` oder ohne Listenfeld läuft die Seite.

    Nächster: test_e9_ausfall_zeigt_letzten_datenstand (nur gelieferter Seiteninhalt, ohne Browser und Skript);
    nur neu: cockpit.js bricht an einer Liste ohne Bedienung ab, die Altersanzeige bleibt leer, der Satz fehlt, eine
    Kopfkarte nennt eine Zahl (auch 0) aus dem fehlenden Feld oder eine Karte mit vorhandenem Feld verschwindet.
    Grenze: alle 36 umgestellten Seiten (ohne mo_hinweis), je `daten: null` und ohne alle Listenfelder zugleich, bei
    Seiten mit zwei Quellfeldern auch ohne jedes einzeln; ein Edge, Fixture-Hülle.
    """
    seiten = _w14_quellen()
    fest_daten, fest_karten = _w14_bleibt()
    quellen = sorted({q for q, _ in seiten.values()})
    pfade = {q: e2.ziel / f'assets/daten/{q}.json' for q in quellen}
    original = {q: p.read_bytes() for q, p in pfade.items()}
    faelle = [('daten null', None, list(seiten)),
              ('Listenfeld fehlt', {s: set(f) for s, (_, f) in seiten.items()}, list(seiten))]
    for slug in (E8_QUAR, E8_DIENSTE, 'hz_halt-detail', 'hz_alter-detail', 'wv_art-detail', 'sy_top5-detail'):
        assert len(seiten[slug][1]) == 2, f'{slug}: zwei Quellfelder erwartet, {seiten[slug][1]}'
        faelle += [(f'nur {feld} fehlt', {slug: {feld}}, [slug]) for feld in seiten[slug][1]]
    maengel = []
    try:
        with _browser() as page:
            skriptfehler = []
            page.on('pageerror', lambda e: skriptfehler.append(str(e)))
            page.add_init_script("window.addEventListener('error', e => { window.__skriptfehler = e.message; });")
            for fall, weg, slugs in faelle:
                erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
                for quelle in sorted({seiten[s][0] for s in slugs}):
                    if weg is None:
                        huelle = dict(_e6_huelle(quelle, None, erzeugt), daten=None)
                    else:
                        huelle = json.loads(original[quelle])
                        daten = fest_daten.get(quelle, huelle['daten'])
                        fehlt = {f for s in slugs if seiten[s][0] == quelle for f in weg[s]}
                        huelle.update(erzeugt_um=erzeugt, zustand='ok', fehler=None,
                                      daten={k: v for k, v in daten.items() if k not in fehlt})
                        if quelle == 'tests_quarantaene':
                            _e8_huellenfelder(huelle, daten)
                    pfade[quelle].write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
                for slug in slugs:
                    bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'{slug}: Stand „{fall}“ nicht übernommen')
                    skriptfehler.clear()
                    page.goto(f'{e2.url}/{slug}')
                    page.wait_for_selector('.detail-kopf', state='attached')
                    # Bedingung statt Wartezeit: die Uhr hat geschrieben oder das Skript ist abgebrochen.
                    page.wait_for_function(r"""() => window.__skriptfehler
                        || /vor \d/.test(document.querySelector('.detail-kopf .ks-alter')?.textContent || '')
                        || document.querySelector('.teil')?.dataset.ksFertig""")
                    bild = page.evaluate(JS_W14_KOPF)
                    if skriptfehler:
                        maengel.append(f'{slug} [{fall}] pageerror: {skriptfehler[0][:90]}')
                    if not re.search(r'vor \d', bild['alter']):
                        maengel.append(f'{slug} [{fall}] Altersanzeige läuft nicht: {bild["alter"]!r}')
                    # Zählliste mit `daten`, aber ohne Zahlen: je Zeile „nicht ermittelt“ (E6), kein Bestands-Satz.
                    saetze = (('nicht ermittelt',) if (slug, fall) == (E6_LISTE, 'Listenfeld fehlt')
                              else (E9_KEIN_BESTAND, 'Quelle liefert dazu nichts') if fall.startswith('nur ')
                              else (E9_KEIN_BESTAND,))
                    if not any(s in bild['text'] for s in saetze):
                        maengel.append(f'{slug} [{fall}] ohne „{saetze[0]}“')
                    maengel += [f'{slug} [{fall}] {m}' for m in _w14_kartenmaengel(
                        bild['karten'], None if weg is None else weg[slug], fest_karten.get(slug, {}))]
    finally:
        for quelle, inhalt in original.items():
            pfade[quelle].write_bytes(inhalt)
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


JS_E9_MARKE = """eintrag => {
    const summary = eintrag.querySelector('summary'), marke = summary.querySelector('.dl-marke');
    if (!marke) return ['keine Marke'];
    marke.scrollIntoView({block: 'center', behavior: 'instant'});  // sanftes Rollen käme erst später an
    const r = marke.getBoundingClientRect(), fehler = [];
    if (r.width < 1 || r.height < 1) return ['Marke ohne Fläche'];
    const zelle = marke.closest('[data-spalte], .dl-kurz') || summary;
    const grenzen = [zelle, summary];
    for (let a = marke.parentElement; a && a !== summary; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.overflowX !== 'visible' || s.overflowY !== 'visible') grenzen.push(a);
    }
    for (const g of new Set(grenzen)) {
        const b = g.getBoundingClientRect();
        if (r.left < b.left - 1 || r.right > b.right + 1 || r.top < b.top - 1 || r.bottom > b.bottom + 1)
            fehler.push(`Marke x ${Math.round(r.left)}–${Math.round(r.right)} außerhalb ${g.tagName.toLowerCase()}`
                + `.${g.className} x ${Math.round(b.left)}–${Math.round(b.right)}`);
    }
    if (r.left < -1 || r.right > innerWidth + 1) fehler.push('Marke außerhalb des Fensters');
    const oben = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!fehler.length && !(oben && marke.contains(oben))) fehler.push('Marke ist verdeckt');
    return fehler;
}"""


def test_e9_marke_veraltet_ist_sichtbar(e2):
    """Beispiel 6, „Kurzfassung veraltet“: die Marke ist bei langem Text wirklich zu sehen, nicht nur im Text.

    Nächster: test_e9_hook_kurzfassung_als_kurzzeile (liest textContent);
    nur neu: die Marke steht hinter dem abgeschnittenen Ende der einzeiligen Zelle, verdeckt oder außerhalb.
    Grenze: ho_tab und w_tab, 1600 und 400 px, Edge; ein Eintrag mit rund 600 Zeichen.
    """
    lang = 'Sehr ausführliche Beschreibung des Vorgangs ' * 14
    hooks = _e9_hooks()
    hooks[0].update(zweck=lang, kurz_text='Überholt', kurz_aktuell=False)
    wartende = _e4_wartende()
    wartende['eintraege'][0].update(titel=lang, kurz_text='Überholt', kurz_aktuell=False)
    maengel, fehler = [], []
    with _e9_daten(e2, hooks_skripte=_e9_hs(hooks), wartende=wartende):
        for breite in (1600, 400):
            with _browser(viewport={'width': breite, 'height': 900}) as page:
                for slug in (E9_HO, E4_WARTENDE[0]):  # W14 E13: nur noch w_tab-detail
                    _e4_oeffnen(page, e2, slug, fehler)
                    eintrag = page.locator('.detail-liste details.dl-eintrag[data-pos="0"]')
                    maengel += [f'{slug} {breite} px: {m}' for m in eintrag.evaluate(JS_E9_MARKE)]
    assert not fehler, fehler
    assert not maengel, maengel


# W14 Nachtrag nach der Prüfung 973f7dcdd519 (Tests vor dem Fix).
W14_VORHER = ((E2_SEITEN, BASIS), (E4_SEITEN, VOR_E4), (E5_SEITEN, VOR_E5), (E6_SEITEN, VOR_E6),
              (E7_SEITEN, VOR_E7), (E8_SEITEN, VOR_E8), (E9_SEITEN, VOR_E9), (E10_SEITEN, VOR_E8))
# Bewusst entfallen: (Seiten, Satz) -> Quelle. Nur einzeln belegte Sätze, keine Muster.
W14_ENTFALLEN = {
    **{(slug, 'Keine Einträge im Schnappschuss.'): 'cockpit_w14/tests_e7.md: „Leere Liste: ‚Keine Einträge.‘“'
       for slug in (E7_TAB, E7_GRAPH)},
    **{(slug, 'Keine Einträge im Schnappschuss.'):
        'cockpit_w14/tests_e9.md, Entscheid zum Nachtrag 973f7dcdd519: „Keine Einträge.“ ist der Einheitssatz'
       # W14 E13 (Seitenbestand): dieselben vier bleibenden Seiten, jetzt an Platz 0.
       for slug in (E2_SEITEN[0], E4_WARTENDE[0], E4_WIEDERVORLAGEN[0], E5_PROTOKOLLE[0])},
    (E8_DIENSTE, 'Keine Einträge im Schnappschuss.'):
        'cockpit_w14/bericht_e8.md: leere Liste der Detailseiten zeigt „Keine Einträge.“',
    **{(slug, 'Keine Einträge im Schnappschuss.'):
        'cockpit_w14/tests_e10.md: „Leere Liste/leeres Objekt → Keine Einträge.“'
       for slug in E10_SEITEN if slug != E10_MH},
}


def _w14_saetze(text):
    return [s for s in re.split(r'(?<=[.!?])\s+', ' '.join(html.unescape(text).split()))
            if s.endswith(('.', '!', '?')) and len(re.findall(r'[A-Za-zÄÖÜäöüß]{2,}', s)) >= 3]


def _w14_feste_saetze(widget):
    """Feste Sätze eines Widgets der Vorher-Vorlage: Optionen (Merges aufgelöst), Texte und Zeichenketten der Vorlage."""
    saetze = set()

    def werte(wert, name=''):
        if isinstance(wert, str):
            saetze.update(_w14_saetze(wert))
            if name == 'hinweis' and wert.strip():
                saetze.update(_w14_saetze(wert) or [' '.join(wert.split())])
        elif isinstance(wert, dict):
            for k, v in wert.items():
                werte(v, k)
        elif isinstance(wert, list):
            for v in wert:
                werte(v, name)

    werte(widget['options'])
    vorlage = re.sub(r'\{\{-?\s*/\*.*?\*/\s*-?\}\}', ' ', widget['template'], flags=re.S)
    for zeichenkette in re.findall(r'"((?:[^"\\\n]|\\.)*)"', ' '.join(re.findall(r'\{\{.*?\}\}', vorlage, re.S))):
        saetze.update(_w14_saetze(zeichenkette))
    ohne_tags = re.sub(r'<[^<>]*>', '\x00', re.sub(r'\{\{.*?\}\}', '\x00', vorlage, flags=re.S))
    for stueck in ohne_tags.split('\x00'):
        saetze.update(_w14_saetze(stueck))
    return saetze


def _w14_ohne_listen(wert):
    if isinstance(wert, list):
        return []
    return {k: _w14_ohne_listen(v) for k, v in wert.items()} if isinstance(wert, dict) else wert


def _w14_sichtbar(seite):
    """Text des Seiteninhalts ohne Leerraum (Zugeklapptes zählt, Verstecktes und Tooltips nicht)."""
    dom = _dom(seite)
    for weg in dom.select('script, style, template, [hidden]:not(.dl-bedienung)'):
        weg.decompose()
    return ''.join(dom.get_text(' ').split())


def test_w14_hinweis_saetze_bleiben_auf_allen_seiten(tmp_path):
    """Beispiel 5, „ist jedes heute gezeigte Feld noch da“: jeder feste Satz der Vorher-Seite steht noch da.

    Nächster: test_e8_kein_feld_fehlt_gegenueber_vorher (von Hand aufgezählte Werte und Sätze);
    nur neu: ein Satz aus `hinweis` oder der Vorlage, den keine Liste nennt, fällt beim Umbau weg.
    Grenze: Sätze ab drei Wörtern mit Satzzeichen (und jedes `hinweis`); Probedaten voll und mit leeren Listen;
    Ausfall-Zustände prüfen die Ausfall-Tests.
    """
    _ohne_glance_aussetzen()  # vor git show: einem frischen Klon fehlen die alten Stände.
    staende = {'voll': probedaten()}
    staende['leer'] = {q: _w14_ohne_listen(d) for q, d in staende['voll'].items()}
    vorher_seiten = {s: commit for seiten, commit in W14_VORHER for s in seiten}
    assert sorted(vorher_seiten) == sorted(W14_MIT_E10)
    fest, texte = {}, {}

    def lesen(url, ziel, slugs, stand, seite):
        erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
        for quelle, daten in staende[stand].items():
            pfad = ziel / f'assets/daten/{quelle}.json'
            huelle = json.loads(pfad.read_bytes())
            huelle.update(erzeugt_um=erzeugt, zustand='ok', fehler=None, daten=daten)
            if quelle == 'tests_quarantaene' and 'defekte_anzahl' in daten:
                _e8_huellenfelder(huelle, daten)
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in slugs:
            def uebernommen(slug=slug):
                antwort = bestand.http(f'{url}/api/pages/{slug}/content/')
                return antwort if _dom(antwort).find(attrs={'data-erzeugt': erzeugt}) else None
            texte[seite, stand, slug] = _w14_sichtbar(
                bestand.warte_auf(uebernommen, f'{seite} {slug}: Stand {stand} nicht übernommen'))

    for nummer, commit in enumerate(dict.fromkeys(vorher_seiten.values())):
        slugs = [s for s, c in vorher_seiten.items() if c == commit]
        alt = tmp_path / f'vorlage{nummer}'
        shutil.copytree(ECHTE_VORLAGE, alt)
        for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
            inhalt = subprocess.run(['git', 'show', f'{commit}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
                capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
            (alt / pfad).write_bytes(inhalt)
        cfg = yaml.safe_load((alt / 'glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
        for p in cfg['pages']:
            if p['slug'] in slugs:
                fest[p['slug']] = _w14_feste_saetze(p['columns'][0]['widgets'][0])
        with _vorlage(alt), bestand.glance_starten(tmp_path / f'alt{nummer}', True) as (url, ziel):
            for stand in staende:
                lesen(url, ziel, slugs, stand, 'vorher')
    with _vorlage(ECHTE_VORLAGE), bestand.glance_starten(tmp_path / 'neu', True) as (url, ziel):
        for stand in staende:
            lesen(url, ziel, list(vorher_seiten), stand, 'nachher')

    gezeigt, fehlt = 0, {}
    for slug in W14_MIT_E10:
        for satz in sorted(fest[slug]):
            eng = ''.join(satz.split())
            vorher = [s for s in staende if eng in texte['vorher', s, slug]]
            gezeigt += bool(vorher)
            weg = [s for s in vorher if eng not in texte['nachher', s, slug]]
            if weg and (slug, satz) not in W14_ENTFALLEN:
                fehlt[slug, satz] = weg
    assert gezeigt >= 15, f'Testaufbau: nur {gezeigt} feste Sätze auf den Vorher-Seiten gefunden'
    assert not fehlt, f'{len(fehlt)} Sätze fehlen:\n' + '\n'.join(
        f'{slug} [{", ".join(st)}]: {satz}' for (slug, satz), st in fehlt.items())


# Kurzzeile gegen Spaltenkopf. Zellen mit data-spalte gehören zu ihrem Namen; sonst nach Klasse. In Listen ohne
# data-spalte hat die Ticket-Nummer keinen eigenen Namen: der Text-Spaltenname steht über ihr oder über dem Text.
JS_W14_SPALTEN = """stapeln => {
    const da = e => e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const kopf = document.querySelector('.dl-spalten');
    const namen = [...kopf.children].filter(n => n.textContent.trim());
    const NACH_NAME = {'Zuletzt aktiv': '.dl-alter', 'Alter': '.dl-alter', 'Ticket': '.dl-ticket', 'Nummer': '.dl-ticket',
        'Titel': '.dl-titel', 'Marken': '.dl-marken', 'Zahl': '.dl-zahl', 'Zähler': '.dl-titel'};
    const e6 = kopf.classList.contains('dl-e6'), breit = innerWidth > 700, fehler = [];
    let zeilen = 0;
    for (const summary of document.querySelectorAll('.detail-liste .dl-eintrag > summary')) {
        if (!da(summary)) continue;
        zeilen++;
        const zellen = [];
        namen.forEach((n, i) => {
            const name = n.textContent.trim();
            let kandidaten = [...summary.children].filter(c => c.dataset.spalte === name);
            if (!kandidaten.length) {
                const wahl = e6 ? NACH_NAME[name] : ['.dl-alter', '.dl-ticket, .dl-kurz', '.dl-warum'][i];
                kandidaten = wahl ? [...summary.querySelectorAll(':scope > :is(' + wahl + ')')] : [];
            }
            const sichtbar = kandidaten.filter(da);
            if (!sichtbar.length) {
                if (name !== 'Marken') fehler.push([name, 'ohne Zelle']);
                return;
            }
            if (breit) {
                const soll = n.getBoundingClientRect().left;
                if (!da(n)) fehler.push([name, 'Spaltenname unsichtbar']);
                else if (!sichtbar.some(c => Math.abs(c.getBoundingClientRect().left - soll) <= 2))
                    fehler.push([name, `Zelle x ${sichtbar.map(c => Math.round(c.getBoundingClientRect().left))}`
                        + ` statt Spaltenname x ${Math.round(soll)}`]);
            } else zellen.push([name, sichtbar[sichtbar.length - 1]]);
        });
        if (breit) continue;
        if (stapeln) zellen.forEach(([name, zelle], i) => {
            if (i && zelle.getBoundingClientRect().top < zellen[i - 1][1].getBoundingClientRect().bottom - 2)
                fehler.push([name, `nicht unter ${zellen[i - 1][0]}`]);
        });
        // Alle sichtbaren Zellen (auch Marken): innerhalb der Zeile, nicht überdeckt, nichts abgeschnitten. Die
        // gebaute Kürzung mit „…“ (eine Zeile, Volltext im Klick) zählt nicht als abgeschnitten.
        const rand = summary.getBoundingClientRect(), alle = [...summary.children].filter(da);
        const wie = c => c.dataset.spalte || c.className;
        alle.forEach((zelle, i) => {
            const r = zelle.getBoundingClientRect(), stil = getComputedStyle(zelle);
            if (r.right > rand.right + 1 || r.left < rand.left - 1 || r.bottom > rand.bottom + 1 || r.top < rand.top - 1)
                fehler.push([wie(zelle), 'ragt aus der Zeile']);
            const zuBreit = zelle.clientWidth > 0 && zelle.scrollWidth > zelle.clientWidth + 1;
            if (zuBreit && stil.textOverflow !== 'ellipsis') fehler.push([wie(zelle), 'Inhalt abgeschnitten oder läuft über']);
            for (const andere of alle.slice(i + 1)) {
                const q = andere.getBoundingClientRect();
                if (Math.min(r.right, q.right) - Math.max(r.left, q.left) > 1
                        && Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) > 1)
                    fehler.push([wie(zelle), `überdeckt ${wie(andere)}`]);
            }
        });
    }
    if (document.documentElement.scrollWidth > innerWidth + 1) fehler.push(['Seite', 'waagerechter Überlauf']);
    return {zeilen, fehler};
}"""


def test_w14_spalten_fluchten_in_jeder_ansicht(e2):
    """Beispiel 8, „eine Liste mit … Reihenfolge-Auswahl“: Zellen stehen unter ihrem Spaltennamen, in jeder Ansicht.

    Nächster: test_e8_spaltennamen_bei_400px (nur ob der Name am Wert steht);
    nur neu: eine Ansicht verliert das Spaltenraster, Zellen stehen versetzt zum Kopf oder laufen schmal über.
    Schmal: E2 bis E6 behalten „Alter links, Rest rechts“ (nichts überdeckt, abgeschnitten oder übergelaufen), E7 bis
    E9 stehen untereinander (Entscheid zum Nachtrag 973f7dcdd519, tests_e9.md).
    Grenze: 1600, 1000, 650, 400 px, Edge; Probedaten (Handgriffe: 45 Zeilen).
    """
    maengel, fehler, ohne_kopf = [], [], []
    for breite in (1600, 1000, 650, 400):
        with _browser(viewport={'width': breite, 'height': 900}) as page:
            for slug in W14_UMGEBAUT:
                _e4_oeffnen(page, e2, slug, fehler)
                if not page.locator('.dl-spalten').count():
                    ohne_kopf.append(slug)
                    continue
                knoepfe = page.locator('button.dl-ansicht')
                for ansicht in ('ticket', 'alter') if knoepfe.count() else (None,):
                    name = 'Vorgabe'
                    if ansicht:
                        knopf = page.locator(f'button.dl-ansicht[data-ansicht="{ansicht}"]')
                        name = knopf.inner_text().strip()
                        knopf.click()
                    bild = page.evaluate(JS_W14_SPALTEN, slug in (*E7_SEITEN, *E8_SEITEN, *E9_SEITEN))
                    assert bild['zeilen'], f'Testaufbau: {slug} {name} ohne sichtbare Zeile'
                    je_spalte = {}
                    for spalte, was in bild['fehler']:
                        je_spalte.setdefault(spalte, []).append(was)
                    maengel += [f'{slug} {breite} px [{name}] {spalte}: {was[0]} ({len(was)} Zeilen)'
                                for spalte, was in je_spalte.items()]
    assert not ohne_kopf, f'Seiten ohne Spaltenkopf: {sorted(set(ohne_kopf))}'
    assert not fehler, fehler
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


# ===========================================================================
# W14 E10: Zählseiten (Test und Bauer halten sich daran; Tests vor dem Bau). Es gelten E2 bis E9.
#   Seiten       die zwölf Seiten E10_SEITEN. Je Zeile Wort links, Balken, Zahl mit Einheit. Kein Suchfeld, keine
#                Auswahl, kein Aufklappen, keine .detail-liste/.dl-bedienung, keine neuen Links, kein Schreibweg, ohne
#                cockpit.js vollständig lesbar. Jeder heute im Panel #p-<id> gezeigte Wert, Feldtitel, Satz, Link und
#                die Quellen-Angabe bleiben. Startseiten-Kacheln bleiben gleich.
#   DOM          (außer mo_hinweis) #p-<id> .zb-block[data-block="<id>"], darin je Zeile
#                .zb-zeile[data-schluessel="<Rohwert>"] mit .zb-wort, .zb-spur > .zb-fuellung[style="width:<x>%"],
#                .zb-zahl („<n> <Einheit>“, Einzahl bei 1). Leerer oder null-Name: data-schluessel="". Übersetztes
#                Wort: title „Original: <roh>“ (auch Alter 0 „heute“); unbekannt: Rohwert, ohne Farbe.
#                Graph-Ausgang trägt seine Farbe als [data-z] in .zb-wort (Baustein detail-e8-zustand).
#   Balken       x = 100 · Wert / größter Wert im selben Block; Wert 0 und größter Wert 0: 0 %. Eine Balkenfarbe.
#   Blöcke       hz_halt „halt“ (data-schluessel = halt, dazu „Handgriffe“, zuletzt; Zahl absteigend, dann Rohwert);
#                hz_alter „alter“ (data-schluessel = alter_tage; jüngste zuerst, unbekannt zuletzt); wv_art
#                „herkunft“ (bauplan, ticket, register) und „befunde“ (alle Schlüssel nach_art, auch 0, Reihenfolge der
#                Quelle); ro_faelle „routine“; mo_prog „programm“; mo_konto „konto“; gl_aus „stand“; sy_top5 „cpu“ und
#                „ram“ (Quellfolge; Zahl mit 2 Nachkommastellen, title „Original: <voll>“ an .zb-zahl, 0 = 0.0); ho_ev
#                „ereignis“; ti_marken „marke“; ti_notw „notwendigkeit“ (muss, soll, kann) und „dringlichkeit“
#                (d1, d2, d3), data-schluessel = volle Marke. Sonst: Zahl absteigend, dann Rohwert.
#                mo_hinweis: unverändert (.mh-zeile, Modellname im title).
#   Halt         Wort halt_wort, title „Original: <halt> · <halt_tipp>“ (HALT_KURZ); unbekannt: Rohwert.
#   Kopfkarten   in .detail-kopf .dk-zahlen .dk-kennzahl[data-feld], Zahl im direkten <b>:
#                hz_halt, hz_alter „zeilen“ (Offene Zeilen, Summe); wv_art „daten.nach_art“ (Befunde) und
#                „daten.gesamt“ (Park-Einträge); ro_faelle „daten.faelle“ (Fälle); mo_prog, mo_konto
#                „daten.abrufnamen“; gl_aus „daten.laeufe“ (Läufe); sy_top5 „daten.top_cpu“ und „daten.top_ram“
#                („n Gruppen“); ho_ev „daten.hook_eintraege“; ti_marken „daten.marken_zaehlung“ (Markierungen);
#                ti_notw „daten.marken_zaehlung.notwendigkeit“ und „….dringlichkeit“ („n Tickets“).
#                mo_hinweis: keine neue Karte.
#   Leer/Ausfall Quelle nicht lesbar, schema != 1 oder Datenpfad fehlt: „Bestand nicht ermittelt“, keine Balken
#                (des betroffenen Blocks; hz_halt/hz_alter: beide Pfade bilden einen Block), nie 0. zustand != ok mit
#                Daten: Satz E6_AUSFALL, Balken bleiben, Kopfkarten „Bestand nicht ermittelt“. Leere Liste/leeres
#                Objekt: „Keine Einträge.“. Leerer Name „Quelle liefert dazu nichts“, leeres Alter „Alter unbekannt“.
#   Restpunkte   sk_tab, ho_tab: Zelle summary [data-spalte="Zweck"] ohne „**“ und Backtick (einzelnes * bleibt),
#                Original aufgeklappt und in einem title der summary; Suche findet beide. Zähler „… von … Diensten /
#                Modellen / Skripten“. sy_dienste: Karten „daten.dienste.ohne“ und „daten.prometheus_jobs.ohne“
#                („ohne klare Lage“, nur wenn > 0); Sortierung „Lage“: unten, ohne klare Lage, oben, je nach Name.
# ===========================================================================
E10_ZB = tuple(s for s in E10_SEITEN if s != E10_MH)
E10_GRUPPEN = 'browser_apps claude git_shell modell_cli monitoring opencode rest tests_python virenschutz windows_system'
E10_HALT = {'h4': 'Regel-Änderung', 'h5': 'Einwand von Gewicht', 'h7': 'Kontext-Schwelle', 'start': 'Ticket-Start',
            'beispiele': 'Beispiel-Abnahme', 'abschluss': 'Ticket schließen', 'sonstig': 'übriger Halt'}
E10_BEFUND = {'review_faellig': 'Review-Datum erreicht', 'messweg_fehlt': 'Messweg fehlt',
              'review_fehlt': 'Review-Datum fehlt', 'review_unlesbar': 'Review-Datum unlesbar',
              'ausloeser_fehlt': 'Auslöser fehlt', 'messweg_unlesbar': 'Messweg unlesbar',
              'messweg_ungemessen': 'Messweg ungemessen'}
E10_ROUTINE = {'deadcode': 'toter Code', 'fixdienst': 'Fix-Dienst', 'neuerungen': 'Neuerungen',
               'newsfeed': 'Nachrichten', 'orte-raeumen': 'Orte räumen', 'pakete': 'Pakete', 'pr-tag': 'PR-Tag',
               'prueftermin': 'Prüftermine', 'regeln': 'Regeln', 'runner': 'Prüfrechner', 'schlange': 'Warteschlange',
               'systemzustand': 'Systemzustand', 'vorschlaege': 'Vorschläge', 'wackler': 'Wackel-Tests',
               'aufraeumen': 'Aufräumen', 'go-nachpruefung': 'Nachprüfung der Freigaben',
               'langfuse-sicherung': 'Langfuse-Sicherung', 'langfuse-preise': 'Langfuse-Preise'}
E10_PROGRAMM = {'agy': 'Antigravity', 'claude': 'Claude Code', 'opencode': 'OpenCode', 'pi': 'Pi'}
E10_STAND = {'laeuft': ('läuft', 'info'), 'wartet_am_halt': ('wartet am Halt', 'warn'), 'fehler': ('Fehler', 'bad'),
             'ohne_ende_ungeprueft': ('ohne Ende, ungeprüft', 'mute'), 'beendet': ('beendet', 'ok')}
E10_GRUPPE = {'browser_apps': 'Browser und Apps', 'claude': 'Claude', 'git_shell': 'Git und Konsolen',
              'modell_cli': 'Modell-Programme', 'monitoring': 'Überwachung', 'opencode': 'OpenCode', 'rest': 'Übriges',
              'tests_python': 'Tests (Python)', 'virenschutz': 'Virenschutz', 'windows_system': 'Windows-System',
              'wsl_docker': 'WSL und Docker'}
E10_EREIGNIS = {k: w for k, (w, _) in E9_Z_EREIGNIS.items()}
E10_MARKE = {
    'wartet-auf-hans': 'wartet auf Dich', 'laeuft': 'läuft', 'halte-offen': 'Halt offen', 'geparkt': 'geparkt',
    'idee': 'Idee', 'dauer': 'Dauerticket', 'antrag-an-bot': 'Antrag an den Review-Bot',
    'queued': 'in der Warteschlange', 'dequeued': 'aus der Warteschlange', 'ks-burst': 'Vorrang in der Warteschlange',
    **{f'notwendigkeit:{w}': f'Notwendigkeit: {w}' for w in ('muss', 'soll', 'kann')},
    'dringlichkeit:d1': 'Dringlichkeit: eilt (D1)', 'dringlichkeit:d2': 'Dringlichkeit: wertvoll (D2)',
    'dringlichkeit:d3': 'Dringlichkeit: kann warten (D3)',
    **{f'grund:{k}': f'Halt: {w}' for k, w in (('sperre', 'Sperre'), ('konflikt', 'Konflikt'), ('landung', 'Landung'),
                                               ('ziel', 'Ziel'), ('aktivierung', 'Aktivierung'))},
    'weg:schlank': 'Landeweg: schlank', 'weg:alt': 'Landeweg: alt', 'projekt:atlas': 'Projekt: atlas',
    'rebase:3': 'Nachziehen: 3'}
E10_EINORDNUNG = {'notwendigkeit': {f'notwendigkeit:{w}': w for w in ('muss', 'soll', 'kann')},
                  'dringlichkeit': {'dringlichkeit:d1': 'eilt (D1)', 'dringlichkeit:d2': 'wertvoll (D2)',
                                    'dringlichkeit:d3': 'kann warten (D3)'}}
E10_QUELLE = {'hz_halt': 'halte', 'hz_alter': 'halte', 'wv_art': 'wiedervorlagen', 'ro_faelle': 'routinen',
              'mo_prog': 'modelle', 'mo_konto': 'modelle', 'mo_hinweis': 'modell_hinweise', 'gl_aus': 'graph',
              'sy_top5': 'system', 'ho_ev': 'hooks_skripte', 'ti_marken': 'tickets', 'ti_notw': 'tickets'}
# Je Seite: Quellfeld -> Blöcke, die ohne es keine Balken zeigen.
E10_PFADE = {'hz_halt': {'protokolle': ('halt',), 'handgriffe': ('halt',)},
             'hz_alter': {'protokolle': ('alter',), 'handgriffe': ('alter',)},
             'wv_art': {'nach_quelle': ('herkunft',), 'nach_art': ('befunde',)}, 'ro_faelle': {'faelle': ('routine',)},
             'mo_prog': {'je_programm': ('programm',)}, 'mo_konto': {'je_zugang': ('konto',)},
             'gl_aus': {'laeufe': ('stand',)}, 'sy_top5': {'top_cpu': ('cpu',), 'top_ram': ('ram',)},
             'ho_ev': {'hooks': ('ereignis',)}, 'ti_marken': {'marken_zaehlung': ('marke',)},
             'ti_notw': {'marken_zaehlung': ('notwendigkeit', 'dringlichkeit')}}


def _e10_protokoll(i, halt, alter):
    return {'nr': 6000 + i, 'halt': halt, 'stellung': 'aus', 'alter_tage': alter, 'frage': f'Frage {i}', 'wahl': 'ja',
            'rueckholweg': 'zurücknehmen', 'url': f'https://github.com/Hans-Henschel/kalter-stern/issues/{6000 + i}',
            'ticket_offen': True, 'ticket_titel': None, 'kurz_text': None, 'kurz_aktuell': None}


def _e10_handgriff(i, alter):
    return {'nr': 6500 + i, 'text': f'Handgriff {i}', 'befehl': 'echo ja', 'warum_nur_hans': 'Zugang',
            'alter_tage': alter, 'url': f'https://github.com/Hans-Henschel/kalter-stern/issues/{6500 + i}',
            'ticket_offen': True, 'ticket_titel': None, 'kurz_text': None, 'kurz_aktuell': None}


def _e10_halte(halte=None, hand=7, alter=None):
    """halte: {Rohwert: Anzahl Protokolle}; alter: Alter je Zeile (Protokolle, dann Handgriffe)."""
    if halte is None:
        halte = {'h4': 6, 'start': 4, 'x9': 5, 'h5': 4, 'beispiele': 3, 'h7': 2, 'abschluss': 2, 'sonstig': 1}
    namen = [h for h, n in halte.items() for _ in range(n)]
    if alter is None:  # 0×3, 1×1, 4×9, 9×9, 12×6, unbekannt×4, 30×2
        alter = [9] * 9 + [0] * 3 + [None] * 4 + [4] * 9 + [30] * 2 + [1] + [12] * 6
        alter = alter[:len(namen) + hand]
    assert len(alter) == len(namen) + hand, 'Testaufbau: ein Alter je Zeile'
    return {'protokolle': [_e10_protokoll(i, h, alter[i]) for i, h in enumerate(namen)],
            'handgriffe': [_e10_handgriff(i, alter[len(namen) + i]) for i in range(hand)]}


def _e10_faelle(zahlen):
    return [{'routine': r, 'text': f'Fall {r} {i}', 'seit': '2026-12-01T10:00:00+00:00'}
            for r, n in zahlen.items() for i in range(n)]


def _e10_laeufe(zahlen):
    return [{'welle': f'welle-{s}-{i}', 'quittungen': 1, 'juengster_start': '2026-12-01T10:00:00+00:00', 'stand': s,
             'text': 'Lauf', 'ticket': None} for s, n in zahlen.items() for i in range(n)]


def _e10_hooks(zahlen, eintraege):
    return {'hooks': [_e9_hook(e, '(alle)', 'python a.py', 'Zweck') for e, n in zahlen.items() for _ in range(n)],
            'hook_eintraege': eintraege}


def _e10_werte():
    """Je Quelle die Felder, die die zwölf Seiten lesen; Reihenfolgen absichtlich nicht die der Anzeige."""
    cpu = [('rest', 9.7493490046306583), ('claude', 8.5012345), ('modell_cli', 7.125678), ('browser_apps', 7.125678),
           ('tests_python', 5.333333333), ('windows_system', 4.219999), ('git_shell', 3.050001), ('neu_gruppe', 2.5049),
           ('monitoring', 1.875), ('virenschutz', 0.756), ('opencode', 0.25)]
    marken = [m for m in reversed(E10_MARKE)] + ['unbekannte-marke']
    return {
        'halte': _e10_halte(),
        'wiedervorlagen': {'nach_quelle': {'bauplan': 4, 'ticket': 0, 'register': 4}, 'messweg_fehlt': 13,
                           'gesamt': 19, 'nach_art': {'review_faellig': 5, 'messweg_fehlt': 3, 'review_fehlt': 0,
                                                      'review_unlesbar': 1, 'ausloeser_fehlt': 3,
                                                      'messweg_unlesbar': 2, 'messweg_ungemessen': 7,
                                                      'zukunft_art': 6}},
        'routinen': {'faelle': _e10_faelle({**{r: i % 4 + 1 for i, r in enumerate(E10_ROUTINE)}, 'neuartig': 6})},
        'modelle': {'je_programm': {'pi': 1, 'opencode': 9, 'neuprog': 4, 'claude': 9, 'agy': 2},
                    'je_zugang': {'Konto B': 7, 'Konto D': 0, 'Konto C': 4, 'Konto A': 4}, 'abrufnamen': 31},
        'graph': {'laeufe': _e10_laeufe({'fehler': 2, 'wartet_am_halt': 3, 'ohne_ende_ungeprueft': 1, 'beendet': 5,
                                         'laeuft': 3})},
        'system': {'top_cpu': [{'gruppe': g, 'kerne': v} for g, v in cpu],
                   'top_ram': [{'gruppe': 'wsl_docker', 'gb': 3.14159265}]},
        'hooks_skripte': _e10_hooks({**{e: 1 for e in E10_EREIGNIS}, 'PreToolUse': 5, 'SessionStart': 3,
                                     'PostToolUse': 3, 'Zukunft': 4}, 40),
        'tickets': {'marken_zaehlung': {m: (i * 7) % 11 + 1 for i, m in enumerate(marken)}},
        'modell_hinweise': {},
    }


@contextmanager
def _e10_daten(e2, werte=None):
    """Schreibt alle E10-Quellen (Bestand der Fixture, E10-Felder ersetzt) in den E2-Glance und stellt zurück.

    Liefert (Zeitmarke, Daten je Quelle). Jede Quelle besteht die Schemaprüfung.
    """
    werte = _e10_werte() if werte is None else werte
    basis, probe = {}, probedaten()
    for quelle in werte:
        daten = dict(probe[quelle], **werte[quelle])
        if quelle == 'wiedervorlagen':  # Sammler-Vertrag: fällig = Einträge = Summe nach_quelle
            daten['faellig'] = sum(daten['nach_quelle'].values())
            daten['eintraege'] = [dict(probe[quelle]['eintraege'][0], id=f'park-{i}') for i in range(daten['faellig'])]
        if quelle == 'halte':
            daten['offen_gesamt'] = len(daten['protokolle']) + len(daten['handgriffe'])
            cq.halte_auswahl(daten)
        cq.diagramm_anteile(quelle, daten)
        basis[quelle] = daten
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, daten in basis.items():
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            bestand.ce.schema_pruefen(quelle, daten)
            huelle.update(quelle=quelle, daten=daten, erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.json_schreiben(pfad, huelle)
        for seite, quelle in E10_QUELLE.items():
            if quelle in basis:
                bestand.warte_auf(_mit_stand(e2.url, f'{seite}-detail', erzeugt), f'E10: {seite} ohne Fixture-Daten')
        yield erzeugt, basis
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e10_zahl(n, ein, mehr):
    return rf'{n} {ein if n == 1 else mehr}'


def _e10_block(zeilen, ein, mehr, folge=True):
    """zeilen: [(Rohwert, Wort, Wert, title oder None, Farbe)] -> Soll-Zeilen in Anzeige-Folge.

    folge=True: Zahl absteigend, dann Rohwert; sonst die übergebene Folge.
    """
    if folge:
        zeilen = sorted(zeilen, key=lambda z: (-z[2], z[0]))
    hoechst = max((z[2] for z in zeilen), default=0)
    return [{'schluessel': roh, 'wort': wort, 'zahl': _e10_zahl(n, ein, mehr), 'breite': 100 * n / hoechst if hoechst
             else 0.0, 'titel': titel, 'farbe': farbe} for roh, wort, n, titel, farbe in zeilen]


def _e10_uebersetzt(roh, woerter, leer='Quelle liefert dazu nichts'):
    if roh == '':
        return leer, None
    return (woerter[roh], f'Original: {roh}') if roh in woerter else (roh, None)


def _e10_zaehlung(zahlen, woerter, ein, mehr):
    return _e10_block([(k, *_e10_uebersetzt(k, woerter)[:1], n, _e10_uebersetzt(k, woerter)[1], None)
                       for k, n in zahlen.items()], ein, mehr)


def _e10_je(namen):
    zahlen = {}
    for n in namen:
        zahlen[n] = zahlen.get(n, 0) + 1
    return zahlen


def _e10_soll(d):
    """Aus den Quelldaten (nie aus dem DOM): {Seite: {Block: [Zeile]}}; Blöcke ohne Zeilen sind leer."""
    soll = {}
    prot, hand = d['halte']['protokolle'], d['halte']['handgriffe']
    zeilen = []
    for halt, n in _e10_je(r['halt'] for r in prot).items():
        if halt in E10_HALT:
            zeilen.append((halt, E10_HALT[halt], n, f'Original: {halt} · {cq.HALT_KURZ[halt][1]}', None))
        else:
            zeilen.append((halt, halt or 'Quelle liefert dazu nichts', n, None, None))
    halt_block = _e10_block(zeilen, 'Zeile', 'Zeilen')
    if prot or hand:  # Handgriffe zuletzt, Balken am größten Wert des ganzen Blocks
        hoechst = max([len(hand)] + [n for _, _, n, _, _ in zeilen])
        halt_block = [dict(z, breite=100 * n[2] / hoechst) for z, n in zip(
            halt_block, sorted(zeilen, key=lambda z: (-z[2], z[0])))]
        halt_block.append({'schluessel': 'Handgriffe', 'wort': 'Handgriffe',
                           'zahl': _e10_zahl(len(hand), 'Zeile', 'Zeilen'),
                           'breite': 100 * len(hand) / hoechst if hoechst else 0.0, 'titel': None, 'farbe': None})
    soll['hz_halt'] = {'halt': halt_block}
    alter = _e10_je(r['alter_tage'] for r in prot + hand)
    zeilen = []
    for a in sorted(alter, key=lambda a: (a is None, a or 0)):
        wort = 'Alter unbekannt' if a is None else 'heute' if a == 0 else '1 Tag' if a == 1 else f'{a} Tage'
        zeilen.append(('' if a is None else str(a), wort, alter[a], 'Original: 0' if a == 0 else None, None))
    soll['hz_alter'] = {'alter': _e10_block(zeilen, 'Zeile', 'Zeilen', folge=False)}
    wv = d['wiedervorlagen']
    soll['wv_art'] = {
        'herkunft': _e10_block([(k, k.capitalize(), wv['nach_quelle'][k], None, None)
                                for k in ('bauplan', 'ticket', 'register')], 'Eintrag', 'Einträge', folge=False),
        'befunde': _e10_block([(k, *_e10_uebersetzt(k, E10_BEFUND)[:1], n, _e10_uebersetzt(k, E10_BEFUND)[1], None)
                               for k, n in wv['nach_art'].items()], 'Befund', 'Befunde', folge=False)}
    soll['ro_faelle'] = {'routine': _e10_zaehlung(_e10_je(r['routine'] for r in d['routinen']['faelle']),
                                                  E10_ROUTINE, 'Fall', 'Fälle')}
    soll['mo_prog'] = {'programm': _e10_zaehlung(d['modelle']['je_programm'], E10_PROGRAMM, 'Abrufname',
                                                 'Abrufnamen')}
    soll['mo_konto'] = {'konto': _e10_zaehlung(d['modelle']['je_zugang'], {}, 'Abrufname', 'Abrufnamen')}
    staende = _e10_block([(s, E10_STAND[s][0], n, f'Original: {s}', E10_STAND[s][1])
                          for s, n in _e10_je(r['stand'] for r in d['graph']['laeufe']).items()], 'Lauf', 'Läufe')
    soll['gl_aus'] = {'stand': staende}
    soll['sy_top5'] = {}
    for block, feld, wertfeld, einheit in (('cpu', 'top_cpu', 'kerne', 'Kerne'), ('ram', 'top_ram', 'gb', 'GB')):
        zeilen = d['system'][feld]
        hoechst = max((z[wertfeld] for z in zeilen), default=0)
        soll['sy_top5'][block] = [{
            'schluessel': z['gruppe'], 'wort': _e10_uebersetzt(z['gruppe'], E10_GRUPPE)[0],
            'zahl': rf'{z[wertfeld]:.2f}'.replace('.', '[.,]') + f' {einheit}',
            'breite': 100 * z[wertfeld] / hoechst if hoechst else 0.0,
            'titel': _e10_uebersetzt(z['gruppe'], E10_GRUPPE)[1], 'farbe': None,
            'zahltitel': z[wertfeld]} for z in zeilen]
    soll['ho_ev'] = {'ereignis': _e10_zaehlung(_e10_je(r['ereignis'] for r in d['hooks_skripte']['hooks']),
                                               E10_EREIGNIS, 'Hook-Eintrag', 'Hook-Einträge')}
    marken = d['tickets']['marken_zaehlung']
    marken_soll = _e10_zaehlung(marken, E10_MARKE, 'Ticket', 'Tickets')
    for z in marken_soll:  # projekt:<X> und rebase:<n> gelten für jeden Wert
        for vorsatz, wort in (('projekt:', 'Projekt'), ('rebase:', 'Nachziehen')):
            if z['schluessel'].startswith(vorsatz):
                z['wort'] = f'{wort}: {z["schluessel"].removeprefix(vorsatz)}'
                z['titel'] = f'Original: {z["schluessel"]}'
    soll['ti_marken'] = {'marke': marken_soll}
    soll['ti_notw'] = {block: _e10_block([(k, w, marken[k], f'Original: {k}', None) for k, w in woerter.items()
                                          if k in marken], 'Ticket', 'Tickets', folge=False)
                       for block, woerter in E10_EINORDNUNG.items()}
    return soll


def _e10_karten(d):
    """{Seite: [(data-feld, Wort der Karte, Zahl, Zusatz hinter der Zahl)]}; berechnet aus den Quelldaten."""
    marken = d['tickets']['marken_zaehlung']
    zeilen = len(d['halte']['protokolle']) + len(d['halte']['handgriffe'])
    einordnung = [(f'daten.marken_zaehlung.{block}', block, sum(marken.get(k, 0) for k in woerter))
                  for block, woerter in E10_EINORDNUNG.items()]
    return {
        'hz_halt': [('zeilen', 'Offene Zeilen', zeilen, '')], 'hz_alter': [('zeilen', 'Offene Zeilen', zeilen, '')],
        'wv_art': [('daten.nach_art', 'Befunde', sum(d['wiedervorlagen']['nach_art'].values()), ''),
                   ('daten.gesamt', 'Park-Einträge', d['wiedervorlagen']['gesamt'], '')],
        'ro_faelle': [('daten.faelle', 'Fälle', len(d['routinen']['faelle']), '')],
        'mo_prog': [('daten.abrufnamen', 'Abrufnamen', d['modelle']['abrufnamen'], '')],
        'mo_konto': [('daten.abrufnamen', 'Abrufnamen', d['modelle']['abrufnamen'], '')],
        'gl_aus': [('daten.laeufe', 'Läufe', len(d['graph']['laeufe']), '')],
        'sy_top5': [(f'daten.{f}', w, len(d['system'][f]), 'Gruppe') for f, w in (('top_cpu', 'CPU'),
                                                                               ('top_ram', 'RAM'))],
        'ho_ev': [('daten.hook_eintraege', 'Hook', d['hooks_skripte']['hook_eintraege'], '')],
        'ti_marken': [('daten.marken_zaehlung', 'Markierungen', sum(marken.values()), '')],
        'ti_notw': [(feld, wort, n, 'Ticket') for feld, wort, n in einordnung]}


def _e10_panel(dom, seite):
    panel = dom.select_one(f'#p-{seite}')
    assert panel is not None, f'{seite}: Panel fehlt'
    return panel


def _e10_markup_da(e2, soll):
    """Sofort rot mit Namen der Seiten, statt auf fehlende Selektoren zu warten.

    Balkenzeilen werden nur dort verlangt, wo das Soll aus den Quelldaten welche hat.
    """
    fehlt = [s for s, bloecke in soll.items()
             if any(bloecke.values()) and not _e4_dom(e2, f'{s}-detail').select(f'#p-{s} .zb-zeile')]
    assert not fehlt, f'ohne .zb-zeile (Wort/Balken/Zahl fehlt): {fehlt}'


def _e10_breite(zeile):
    fuellung = zeile.select('.zb-spur > .zb-fuellung')
    if len(fuellung) != 1:
        return None
    treffer = re.fullmatch(r'\s*width:\s*([\d.]+)%;?\s*', fuellung[0].get('style') or '')
    return float(treffer[1]) if treffer else None


def _e10_original_wert(titel, wert):
    """„Original: <voll>“: derselbe Zahlwert ohne Rundung, die Schreibweise der Quelle ist frei (0 = 0.0)."""
    treffer = re.fullmatch(r'\s*Original:\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*', titel or '')
    return treffer is not None and float(treffer[1]) == wert


def _e10_block_maengel(panel, seite, block, soll):
    fund = panel.select(f'.zb-block[data-block="{block}"]')
    if len(fund) != 1:
        return [f'{seite}: Block „{block}“ {len(fund)}-mal']
    zeilen = fund[0].select('.zb-zeile')
    ist = [z.get('data-schluessel') for z in zeilen]
    erwartet = [z['schluessel'] for z in soll]
    if ist != erwartet:
        return [f'{seite}/{block}: Zeilen/Reihenfolge {ist} statt {erwartet}']
    maengel = []
    for zeile, z in zip(zeilen, soll):
        fall = f'{seite}/{block}/{z["schluessel"]!r}'
        woerter, zahlen = zeile.select('.zb-wort'), zeile.select('.zb-zahl')
        if len(woerter) != 1 or len(zahlen) != 1:
            maengel.append(f'{fall}: {len(woerter)} .zb-wort, {len(zahlen)} .zb-zahl')
            continue
        wort, zahl = woerter[0], zahlen[0]
        if _glatt(wort) != ' '.join(z['wort'].split()):
            maengel.append(f'{fall}: Wort {_glatt(wort)!r} statt {z["wort"]!r}')
        if not re.fullmatch(z['zahl'], _glatt(zahl)):
            maengel.append(f'{fall}: Zahl {_glatt(zahl)!r} statt {z["zahl"]!r}')
        breite = _e10_breite(zeile)
        if breite is None or abs(breite - z['breite']) > 0.1:
            maengel.append(f'{fall}: Breite {breite} statt {z["breite"]:.2f} %')
        titel = [' '.join(n['title'].split()) for n in (wort, *wort.select('[title]')) if n.get('title')]
        if z['titel'] and z['titel'] not in titel:
            maengel.append(f'{fall}: title {titel} statt {z["titel"]!r}')
        farben = [n['data-z'] for n in (wort, *wort.select('[data-z]')) if n.get('data-z')]
        if farben != ([z['farbe']] if z['farbe'] else []) and (z['farbe'] or seite == 'gl_aus'):
            maengel.append(f'{fall}: Farbe {farben} statt {z["farbe"]}')
        if 'zahltitel' in z and not _e10_original_wert(zahl.get('title'), z['zahltitel']):
            maengel.append(f'{fall}: title der Zahl {zahl.get("title")!r} statt „Original: {z["zahltitel"]}“')
    return maengel


def _e10_karte(dom, seite, feld):
    fund = dom.select(f'.detail-kopf .dk-zahlen .dk-kennzahl[data-feld="{feld}"]')
    return fund[0] if len(fund) == 1 else None


def test_e10_wort_balken_zahl_je_seite(e2):
    """Beispiel 13, „steht je Zeile Wort, Balken und Zahl nebeneinander“: alle zwölf Seiten.

    Nächster: test_w8_detailseite_vollstaendig (zählt Tabellenzeilen); nur neu: rohes Kürzel statt Wort, Original ohne
    Tooltip, falsche Balkenbreite, Einheit, Reihenfolge oder Kopfzahl. Grenze: Fixture-Daten; Aussehen prüft Hans.
    """
    maengel = []
    with _e10_daten(e2) as (_, daten):
        soll, karten = _e10_soll(daten), _e10_karten(daten)
        _e10_markup_da(e2, soll)
        for slug in E10_ZB:
            seite = slug.removesuffix('-detail')
            dom = _e4_dom(e2, slug)
            panel = _e10_panel(dom, seite)
            for block, zeilen in soll[seite].items():
                maengel += _e10_block_maengel(panel, seite, block, zeilen)
            if panel.select('.detail-liste, .dl-bedienung, input, select, details, form, table, a[href]'):
                maengel.append(f'{seite}: Liste, Bedienung, Aufklapper, Tabelle oder Link im Panel')
            for feld, wort, zahl, zusatz in karten[seite]:
                karte = _e10_karte(dom, seite, feld)
                if karte is None or karte.select_one(':scope > b') is None:
                    maengel.append(f'{seite}: Kopfkarte {feld} mit <b> fehlt')
                    continue
                text, wert = _glatt(karte), _glatt(karte.select_one(':scope > b'))
                if not _hat_zahl(wert, zahl) or wort.casefold() not in text.casefold():
                    maengel.append(f'{seite}: Kopfkarte {feld} {text!r} statt {wort} {zahl}')
                if zusatz and not re.search(rf'(?<![\d.]){zahl}\s+{zusatz}{"" if zahl == 1 else "(n|s)"}', text):
                    maengel.append(f'{seite}: Kopfkarte {feld} ohne „{zahl} {zusatz}…“: {text!r}')
        # Feste Sätze und Überschriften mit Zahl aus der Quelle.
        saetze = {
            'hz_halt': [f'Offene Zeilen gesamt: {daten["halte"]["offen_gesamt"]}'],
            'hz_alter': [f'Offene Zeilen gesamt: {daten["halte"]["offen_gesamt"]}', 'Ältestes Alter: 30 Tage'],
            'wv_art': ['Befunde gesamt: 27 · Sonstige: 19', 'Ein Park kann mehrere Befunde haben'],
            'sy_top5': _e13_blocktitel(daten), 'ti_marken': ['Tickets je Marke']}  # W14 E13 (Titel)
        for seite, texte in saetze.items():
            text = _glatt(_e10_panel(_e4_dom(e2, f'{seite}-detail'), seite))
            maengel += [f'{seite}: Satz {s!r} fehlt' for s in texte if s not in text]
        # mo_hinweis bleibt: Einträge nach Modellname, Achse ab achse_ab_detail (nicht ab 0).
        dom = _e4_dom(e2, E10_MH)
        ab = daten['modell_hinweise']['kennzahlen']['achse_ab_detail']
        for modell in daten['modell_hinweise']['gruppen'][0]['modelle']:
            zeilen = [z for z in dom.select('#p-mo_hinweis .mh-zeile')
                      if z.select_one(f'.balken-label[title="{modell["modell"]}"]') is not None]
            assert len(zeilen) == 1, f'mo_hinweis: {modell["modell"]} {len(zeilen)}-mal'
            assert f'{modell["prozent"]} % · {modell["k"]}/{modell["n"]}' in _glatt(zeilen[0])
            breite = float(re.search(r'width:\s*([\d.]+)%', zeilen[0].select_one('.fuellung')['style'])[1])
            assert abs(breite - 100 * (modell['prozent'] - ab) / (100 - ab)) <= 0.1, f'mo_hinweis: {breite}'
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def _e10_keine_null(dom, seite, felder, fall):
    """Jede genannte Karte steht da, sagt „Bestand nicht ermittelt“ und nennt keine Zahl."""
    maengel = []
    for feld in felder:
        karte = _e10_karte(dom, seite, feld)
        if karte is None:
            maengel.append(f'{seite} [{fall}]: Kopfkarte {feld} fehlt')
        elif 'Bestand nicht ermittelt' not in _glatt(karte) or re.search(r'\d', _glatt(karte.select_one(':scope > b')
                                                                              or karte)):
            maengel.append(f'{seite} [{fall}]: Kopfkarte {feld} {_glatt(karte)!r}')
    return maengel


def test_e10_balken_null_einzeln_leer_unbekannt(e2):
    """Beispiel 13: die Randfälle der Balken: 0, ein Eintrag, leerer Name, unbekannt, leere Liste.

    Nächster: test_w14_ausfall_ohne_daten_bricht_kein_skript (fehlende Felder); nur neu: 100 % bei Wert 0, Teilung durch
    null, leere Lücke statt „Keine Einträge.“, leeres Wort, erfundene 0-Zeile. Grenze: Fixture-Daten.
    """
    werte = _e10_werte()
    werte['halte'] = _e10_halte({'': 1, 'neu_x': 1}, hand=3, alter=[None, 0, 0, None, 0])
    werte['wiedervorlagen'].update(nach_quelle={'bauplan': 0, 'ticket': 2, 'register': 0},
                                   nach_art=dict.fromkeys(E10_BEFUND, 0))
    werte['routinen'] = {'faelle': _e10_faelle({'deadcode': 3, '': 3})}
    werte['modelle'].update(je_programm={'claude': 0, 'pi': 0}, je_zugang={'Solo': 1})
    werte['graph'] = {'laeufe': _e10_laeufe({'beendet': 1})}
    werte['system'] = {'top_cpu': [{'gruppe': '', 'kerne': 0.0}], 'top_ram': [{'gruppe': 'neu_y', 'gb': 4.5}]}
    werte['hooks_skripte'] = _e10_hooks({'': 2}, 2)
    werte['tickets'] = {'marken_zaehlung': {'notwendigkeit:muss': 1, '': 2}}
    leer = _e10_werte()
    leer['halte'] = _e10_halte({}, hand=0, alter=[])
    leer['wiedervorlagen']['nach_art'] = {}
    leer['routinen'] = {'faelle': []}
    leer['modelle'].update(je_programm={}, je_zugang={})
    leer['graph'] = {'laeufe': []}
    leer['system'] = {'top_cpu': [], 'top_ram': []}
    leer['hooks_skripte'] = _e10_hooks({}, 0)
    leer['tickets'] = {'marken_zaehlung': {}}
    maengel = []
    with _e10_daten(e2, werte) as (_, daten):
        soll = _e10_soll(daten)
        _e10_markup_da(e2, soll)
        for slug in E10_ZB:
            seite = slug.removesuffix('-detail')
            panel = _e10_panel(_e4_dom(e2, slug), seite)
            for block, zeilen in soll[seite].items():
                if zeilen:
                    maengel += _e10_block_maengel(panel, seite, block, zeilen)
                else:  # nur nicht gesetzte Marken: Block dringlichkeit
                    if panel.select(f'.zb-block[data-block="{block}"] .zb-zeile'):
                        maengel.append(f'{seite}/{block}: erfundene Zeile')
                    if 'Keine Einträge.' not in _glatt(panel):
                        maengel.append(f'{seite}/{block}: ohne „Keine Einträge.“')
    with _e10_daten(e2, leer):
        for seite, block in (('hz_alter', 'alter'), ('wv_art', 'befunde'), ('ro_faelle', 'routine'),
                             ('mo_prog', 'programm'), ('mo_konto', 'konto'), ('gl_aus', 'stand'), ('sy_top5', 'cpu'),
                             ('sy_top5', 'ram'), ('ho_ev', 'ereignis'), ('ti_marken', 'marke'),
                             ('ti_notw', 'notwendigkeit'), ('ti_notw', 'dringlichkeit')):
            panel = _e10_panel(_e4_dom(e2, f'{seite}-detail'), seite)
            text = _glatt(panel)
            if panel.select(f'.zb-block[data-block="{block}"] .zb-zeile'):
                maengel.append(f'{seite}/{block} leer: Zeile trotz leerer Quelle')
            if 'Keine Einträge.' not in text or 'Bestand nicht ermittelt' in text:
                maengel.append(f'{seite} leer: {text[:120]!r}')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def test_e10_ausfall_zeigt_letzten_datenstand(e2):
    """W14 E3b-Hinweis aus E6, „bleibt die Liste mit Hinweis stehen“: Balken bleiben; ohne Daten nie 0.

    Nächster: test_e9_ausfall_zeigt_letzten_datenstand (andere Seiten); nur neu: bei Ausfall verschwinden die Balken
    oder der Hinweis, der Kopf zeigt alte Zahlen als aktuell; ohne Datenpfad erscheinen Balken, 0 oder „Keine
    Einträge.“. Grenze: Fixture-Hülle; mo_hinweis bleibt unverändert und hat eigene Ausfall-Tests.
    """
    maengel = []
    with _e10_daten(e2) as (_, daten):
        soll, karten = _e10_soll(daten), _e10_karten(daten)
        _e10_markup_da(e2, soll)
    quellen = sorted({E10_QUELLE[s.removesuffix('-detail')] for s in E10_ZB})
    for nummer, quelle in enumerate(quellen):
        seiten = [s.removesuffix('-detail') for s in E10_ZB if E10_QUELLE[s.removesuffix('-detail')] == quelle]
        stand, ohne = f'2026-12-25T0{nummer}:00:00+00:00', f'2026-12-25T1{nummer}:00:00+00:00'

        def lesen(seite, erzeugt):
            def bereit(seite=seite, erzeugt=erzeugt):
                dom = _e4_dom(e2, f'{seite}-detail')
                kopf = dom.select_one('.detail-kopf')
                return dom if kopf is not None and kopf.get('data-erzeugt') == erzeugt else None
            return bestand.warte_auf(bereit, f'E10 Ausfall: {seite} ohne Stand {erzeugt}')

        with _quelle_ersetzt(e2, quelle, _e6_huelle(quelle, daten[quelle], stand)):
            for seite in seiten:
                dom = lesen(seite, stand)
                panel = _e10_panel(dom, seite)
                for block, zeilen in soll[seite].items():
                    maengel += [f'[ausgefallen] {m}' for m in _e10_block_maengel(panel, seite, block, zeilen)]
                if E6_AUSFALL not in _glatt(panel) or 'Keine Einträge.' in _glatt(panel):
                    maengel.append(f'{seite} [ausgefallen]: Satz fehlt: {_glatt(panel)[:120]!r}')
                maengel += _e10_keine_null(dom, seite, [k[0] for k in karten[seite]], 'ausgefallen')
        for fall, huelle, erzeugt in (('falsches Schema', _e6_huelle(quelle, daten[quelle], stand, schema=2), None),
                                      ('ohne daten', _e6_huelle(quelle, None, ohne), ohne)):
            with _quelle_ersetzt(e2, quelle, huelle):
                for seite in seiten:
                    dom = lesen(seite, erzeugt)
                    text = _glatt(_e10_panel(dom, seite))
                    if ('Bestand nicht ermittelt' not in text or 'Keine Einträge.' in text
                            or dom.select('.zb-zeile')):
                        maengel.append(f'{seite} [{fall}]: {text[:120]!r}')
                    maengel += _e10_keine_null(dom, seite, [k[0] for k in karten[seite]], fall)
        for pfad in sorted({p for s in seiten for p in E10_PFADE[s]}):
            erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
            huelle = dict(_e6_huelle(quelle, {k: v for k, v in daten[quelle].items() if k != pfad}, erzeugt),
                          zustand='ok', fehler=None)
            with _quelle_ersetzt(e2, quelle, huelle):
                for seite in (s for s in seiten if pfad in E10_PFADE[s]):
                    dom = lesen(seite, erzeugt)
                    panel = _e10_panel(dom, seite)
                    fall = f'{pfad} fehlt'
                    if 'Bestand nicht ermittelt' not in _glatt(panel):
                        maengel.append(f'{seite} [{fall}]: ohne „Bestand nicht ermittelt“')
                    for block in E10_PFADE[seite][pfad]:
                        if panel.select(f'.zb-block[data-block="{block}"] .zb-zeile'):
                            maengel.append(f'{seite} [{fall}]: Balken in „{block}“')
                    # Karten, die aus dem fehlenden Feld rechnen (wv_art, sy_top5: nur die eigene).
                    betroffen = [k[0] for k in karten[seite] if k[0] == 'zeilen' or k[0].split('.')[1] == pfad]
                    maengel += _e10_keine_null(dom, seite, betroffen, fall)
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def test_e10_namen_mit_sonderzeichen_fallen_nicht_weg(e2):
    """W14 E3b-Hinweis „keine GJSON-Pfade aus Namen bauen“: Sonderzeichen und HTML-Text bleiben je für sich da.

    Nächster: test_e9_namen_mit_sonderzeichen_fallen_nicht_weg (andere Seiten); nur neu: ein Name wird als Pfad, Muster
    oder HTML gelesen und fällt weg, wird mit dem Nachbarn zusammengezählt oder ausgeführt. Grenze: sieben Namen.
    """
    namen = ['a|b', 'p#q', 'x*y', 'c\\d', 'ks.x', 'C:', E9_XSS]
    zahlen = {n: i + 1 for i, n in enumerate(namen)}
    werte = _e10_werte()
    werte['halte'] = _e10_halte(zahlen, hand=1, alter=[3] * 29)
    werte['wiedervorlagen']['nach_art'] = dict(zahlen)
    werte['routinen'] = {'faelle': _e10_faelle(zahlen)}
    werte['modelle'].update(je_programm=dict(zahlen), je_zugang=dict(zahlen))
    werte['system'] = {f: [{'gruppe': n, w: float(10 - i)} for i, n in enumerate(namen)]
                       for f, w in (('top_cpu', 'kerne'), ('top_ram', 'gb'))}
    werte['hooks_skripte'] = _e10_hooks(zahlen, sum(zahlen.values()))
    werte['tickets'] = {'marken_zaehlung': dict(zahlen)}
    maengel = []
    with _e10_daten(e2, werte) as (_, daten):
        soll = _e10_soll(daten)
        _e10_markup_da(e2, soll)
        for seite in ('hz_halt', 'wv_art', 'ro_faelle', 'mo_prog', 'mo_konto', 'sy_top5', 'ho_ev', 'ti_marken'):
            panel = _e10_panel(_e4_dom(e2, f'{seite}-detail'), seite)
            for block, zeilen in soll[seite].items():
                if block != 'herkunft':
                    assert {z['schluessel'] for z in zeilen} >= set(namen), f'Testaufbau {seite}/{block}'
                maengel += _e10_block_maengel(panel, seite, block, zeilen)
            if panel.select('script') or 'fett' in [b.get_text() for b in panel.select('b')]:
                maengel.append(f'{seite}: Daten als HTML')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def _e10_sichtbar(html, seite):
    """Text samt Tooltips und Links nur des Panels, dazu die Quellen-Angabe des Kopfes."""
    dom = _dom(html)
    panel = _e10_panel(dom, seite)
    for weg in panel.select('button.x, script, style'):
        weg.decompose()
    titel = ' '.join(' '.join(n['title'].split()) for n in panel.select('[title]'))
    quelle = re.search(r'Quelle: (\S+)', _glatt(dom.select_one('.dk-stand')))
    return _glatt(panel), titel, {a['href'] for a in panel.select('a[href]')}, quelle and quelle[1]


def _e13_blocktitel(d):
    """W14 E13 (Titel): sy_top5-detail nennt alle Gruppen statt „Top 5“; die Startseiten-Kachel bleibt."""
    def gruppen(n):
        return '1 Gruppe' if n == 1 else f'alle {n} Gruppen'
    return [f'{wort} ({gruppen(len(d["system"][feld]))})'
            for wort, feld in (('CPU in Kernen', 'top_cpu'), ('RAM in GB', 'top_ram'))]


def _e10_vorher_werte(d):
    """Je Seite (Feld, Schreibweisen); welche davon zählen, entscheidet der Vorher-Stand."""
    halte, wv, marken = d['halte'], d['wiedervorlagen'], d['tickets']['marken_zaehlung']
    werte = {}

    def zaehlung(seite, zahlen):
        werte[seite] = [(f'Name {k}', (str(k),)) for k in zahlen] + [(f'Zahl {k}', (str(n),)) for k, n in zahlen.items()]

    zaehlung('hz_halt', {**_e10_je(r['halt'] for r in halte['protokolle']), 'Handgriffe': len(halte['handgriffe'])})
    zaehlung('hz_alter', _e10_je(r['alter_tage'] for r in halte['protokolle'] + halte['handgriffe']
                                 if r['alter_tage'] is not None))
    zaehlung('wv_art', wv['nach_art'])
    zaehlung('ro_faelle', _e10_je(r['routine'] for r in d['routinen']['faelle']))
    zaehlung('mo_prog', d['modelle']['je_programm'])
    zaehlung('mo_konto', d['modelle']['je_zugang'])
    zaehlung('gl_aus', _e10_je(r['stand'] for r in d['graph']['laeufe']))
    zaehlung('ho_ev', _e10_je(r['ereignis'] for r in d['hooks_skripte']['hooks']))
    zaehlung('ti_marken', marken)
    zaehlung('ti_notw', {k: marken[k] for woerter in E10_EINORDNUNG.values() for k in woerter if k in marken})
    werte['sy_top5'] = [(f'{f} {z["gruppe"]}', (z['gruppe'],)) for f in ('top_cpu', 'top_ram') for z in d['system'][f]]
    werte['sy_top5'] += [(f'{w} {z["gruppe"]}', (str(z[w]), f'{z[w]:.2f}', f'{z[w]:.2f}'.replace('.', ',')))
                         for f, w in (('top_cpu', 'kerne'), ('top_ram', 'gb')) for z in d['system'][f]]
    texte = {
        'hz_halt': ['Offene Zeilen gesamt: 34'], 'hz_alter': ['Offene Zeilen gesamt: 34', 'Ältestes Alter: 30 Tage'],
        'wv_art': ['Bauplan', 'Ticket', 'Register', 'Messweg fehlt', 'Park-Einträge gesamt', '13', '19',
                   'Befunde gesamt: 27 · Sonstige: 19',
                   'Ein Park kann mehrere Befunde haben; Park-Anzahl und Befund-Anzahl sind getrennte Zählungen.',
                   'Arten aller Befunde (review fällig / Messweg fehlt / Review fehlt / Review unlesbar / Auslöser fehlt '
                   '/ Messweg unlesbar / Messweg ungemessen)'],
        'mo_prog': ['Abrufnamen je Programm', 'Abrufnamen gesamt', '31'], 'mo_konto': ['Konto'],
        'gl_aus': ['Ohne Ende heißt nicht läuft. Quelle fehlt: zentrale Lauf-Liste; Quittungen allein belegen keinen '
                   'laufenden Prozess.'],
        'sy_top5': ['CPU in Kernen (Top 5)', 'RAM in GB (Top 5)', 'Kerne', 'GB'],
        'ho_ev': ['Quelle fehlt: ob die Hooks tatsächlich feuern. Die Tabelle ist nur die Konfiguration.'],
        'ti_marken': ['Tickets je Marke'],
        'ti_notw': ['notwendigkeit', 'dringlichkeit', 'Nur ausdrücklich gesetzte Marken; fehlende Marken sind kein muss.',
                    *[f'{b} gesamt: {sum(marken.get(k, 0) for k in w)}' for b, w in E10_EINORDNUNG.items()]]}
    for seite, liste in texte.items():
        werte[seite] += [(f'Text {t[:30]}', (t,)) for t in liste]
    # W14 E13 (Titel): der alte Blocktitel zählt als erhalten, wenn der neue mit Gruppenzahl dasteht.
    neu = {t.split(' (')[0]: t for t in _e13_blocktitel(d)}
    werte['sy_top5'] = [(f, (*v, neu[v[0].split(' (')[0]]) if v[0].endswith('(Top 5)') else v)
                        for f, v in werte['sy_top5']]
    return werte


def test_e10_kein_feld_fehlt_gegenueber_vorher(e2, tmp_path):
    """W14 „Nichts wird gelöscht“: jede heute im Panel gezeigte Angabe der zwölf Seiten samt Quelle und Links bleibt.

    Absicherung: darf grün sein. Nächster: test_e9_kein_feld_fehlt_gegenueber_vorher (andere Seiten);
    nur neu: eine der zwölf Seiten verliert beim Umbau Wert, Feldtitel, Satz, Link oder Quellen-Zeile; mo_hinweis
    ändert seinen Text; die Startseiten-Kacheln ändern sich. Vorher = Commit VOR_E8 auf denselben Daten. Übersetzte
    Werte zählen über den Tooltip. Grenze: ob ein Wert beim richtigen Eintrag steht, prüfen die Tests davor; kurze
    Zahlen können zufällig anderswo stehen.
    """
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{VOR_E8}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    kacheln = tuple(s.removesuffix('-detail') for s in E10_SEITEN)
    gefunden, fehlt = {}, []
    with _e10_daten(e2) as (erzeugt, daten), _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        werte = _e10_vorher_werte(daten)
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        for slug in E10_SEITEN:
            seite = slug.removesuffix('-detail')
            vorher, v_titel, links, quelle = _e10_sichtbar(bestand.warte_auf(
                _mit_stand(alt_url, slug, erzeugt), f'{slug}: Vorher-Stand zeigt die Daten nicht'), seite)
            nachher, titel, neue_links, neue_quelle = _e10_sichtbar(
                bestand.http(f'{e2.url}/api/pages/{slug}/content/'), seite)
            vorher, nachher = f'{vorher} | {v_titel}', f'{nachher} | {titel}'
            if slug == E10_MH:
                gefunden[seite] = len(vorher.split())
                if vorher != nachher:
                    fehlt.append(f'{seite}: Text oder Tooltips geändert')
            else:
                gezeigt = [(f, v) for f, v in werte[seite] if _e7_steht(v, vorher)]
                gefunden[seite] = len(gezeigt)
                fehlt += [f'{seite}: {f} = {v[0]!r}' for f, v in gezeigt if not _e7_steht(v, nachher)]
            fehlt += [f'{seite}: Link {h}' for h in sorted(links - neue_links)]
            assert quelle, f'{slug}: Testaufbau ohne Quellen-Zeile'
            if neue_quelle != quelle:
                fehlt.append(f'{seite}: Quelle {neue_quelle!r} statt {quelle!r}')
        duenn = {s: n for s, n in gefunden.items() if n < (len(werte[s]) * 0.9 if s in werte else 50)}
        assert not duenn, f'Testaufbau: Vorher-Stand zeigt zu wenig {duenn} von {({s: len(werte.get(s, ())) for s in duenn})}'
        assert not fehlt, f'{len(fehlt)} Angaben fehlen: {fehlt[:20]}'

        def startseite(url):
            def lesen():
                html = bestand.http(f'{url}/api/pages/uebersicht/content/')
                teile = [bestand.kachel_html(html, k) for k in kacheln]
                marke = erzeugt.replace('+', '&#43;')
                return teile if all(f'data-erzeugt="{marke}"' in t for t in teile) else None
            return bestand.warte_auf(lesen, 'Startseite zeigt die Daten nicht')

        anders = [k for k, n, a in zip(kacheln, startseite(e2.url), startseite(alt_url)) if n != a]
        assert not anders, f'Startseiten-Kacheln geändert: {anders}'


JS_E10_ZEILEN = """() => [...document.querySelectorAll('.zb-zeile, .mh-zeile')].map(z => [
    z.closest('.zb-block')?.dataset.block || '', z.dataset.schluessel ?? z.querySelector('.balken-label')?.title,
    z.querySelector('.zb-wort, .balken-label')?.innerText.trim(), z.querySelector('.zb-zahl, b.num')?.innerText.trim(),
    z.getClientRects().length > 0])"""

JS_E10_LAGE = """() => {
    const fehler = [], farben = new Set();
    if (document.documentElement.scrollWidth > innerWidth + 1) fehler.push('waagerechter Überlauf');
    for (const zeile of document.querySelectorAll('.zb-zeile')) {
        const wo = zeile.dataset.schluessel.slice(0, 30), rand = zeile.getBoundingClientRect();
        const teile = ['.zb-wort', '.zb-spur', '.zb-zahl'].map(s => zeile.querySelector(s));
        if (teile.some(t => !t)) { fehler.push(`${wo}: Wort, Balken oder Zahl fehlt`); continue; }
        const [wort, spur, zahl] = teile.map(t => t.getBoundingClientRect());
        for (const [i, r] of [wort, spur, zahl].entries()) {
            const t = teile[i];
            if (r.width < 1 || r.height < 1) fehler.push(`${wo}: ${t.className} ohne Fläche`);
            if (r.left < rand.left - 1 || r.right > rand.right + 1 || r.right > innerWidth + 1)
                fehler.push(`${wo}: ${t.className} ragt hinaus`);
            if (i != 1 && t.clientWidth > 0 && (t.scrollWidth > t.clientWidth + 1 || t.scrollHeight > t.clientHeight + 1))
                fehler.push(`${wo}: ${t.className} abgeschnitten`);
        }
        const ueber = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1
            && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        if (ueber(wort, spur) || ueber(spur, zahl) || ueber(wort, zahl)) fehler.push(`${wo}: überdeckt`);
        const fuellung = spur && zeile.querySelector('.zb-fuellung');
        const soll = parseFloat(fuellung.style.width), ist = fuellung.getBoundingClientRect().width / spur.width * 100;
        if (spur.width < 20) fehler.push(`${wo}: Balken nur ${Math.round(spur.width)} px lang`);
        if (Math.abs(ist - soll) > 1.5) fehler.push(`${wo}: Balken ${ist.toFixed(1)} % statt ${soll} % sichtbar`);
        if (soll > 0) farben.add(getComputedStyle(fuellung).backgroundColor);
    }
    if (farben.size > 1) fehler.push(`Balkenfarben ${[...farben]}`);
    if (farben.has('rgba(0, 0, 0, 0)')) fehler.push('Balken ohne Farbe');
    return fehler;
}"""


def test_e10_schmal_und_ohne_skript_lesbar(e2):
    """W14 „Du suchst, statt zu lesen“, Beispiel 4: 400 px ohne Überlauf und Abschneiden; ohne cockpit.js alles da.

    Nächster: test_e9_spaltennamen_bei_400px (Listen); nur neu: lange Namen sprengen die Zeile, der Balken ist nicht in
    der angegebenen Breite zu sehen, Farben wechseln nach Platz, Zeilen entstehen erst im Skript.
    Grenze: 1600 und 400 px, Edge; Aussehen prüft Hans.
    """
    werte = _e10_werte()
    lang = 'sehr-langer-name-ohne-luecke-' + 'x' * 60
    werte['routinen']['faelle'] += _e10_faelle({lang: 2})
    werte['modelle']['je_zugang']['Konto mit einem sehr langen Namen für den schmalen Schirm ' + 'y' * 50] = 3
    werte['tickets']['marken_zaehlung'][f'projekt:{lang}'] = 4
    werte['system']['top_ram'].append({'gruppe': lang, 'gb': 0.5})
    maengel = []
    with _e10_daten(e2, werte) as (_, daten):
        soll = _e10_soll(daten)
        _e10_markup_da(e2, soll)
        anzahl = {s: sum(map(len, b.values())) for s, b in soll.items()}
        anzahl['mo_hinweis'] = len(daten['modell_hinweise']['gruppen'][0]['modelle'])
        for breite in (1600, 400):
            bilder = {}
            for skript in (True, False):
                with _browser(viewport={'width': breite, 'height': 900}) as page:
                    abgebrochen = []
                    if not skript:
                        page.route('**/cockpit.js*', lambda route: route.abort())
                        page.on('requestfailed', lambda r, liste=abgebrochen: liste.append(r.url))
                    for slug in E10_SEITEN:
                        seite = slug.removesuffix('-detail')
                        abgebrochen.clear()
                        page.goto(f'{e2.url}/{slug}', wait_until='load')
                        page.wait_for_selector(f'#p-{seite}', state='attached')
                        page.wait_for_selector('.zb-zeile, .mh-zeile')
                        assert skript or any('cockpit.js' in u for u in abgebrochen), f'{slug}: nicht abgebrochen'
                        bilder[seite, skript] = page.evaluate(JS_E10_ZEILEN)
                        maengel += [f'{seite} {breite} px{"" if skript else " ohne Skript"}: {m}'
                                    for m in page.evaluate(JS_E10_LAGE)[:4]]
            for seite, zahl in anzahl.items():
                mit, ohne = bilder[seite, True], bilder[seite, False]
                if mit != ohne or len(ohne) != zahl or not all(z[4] for z in ohne):
                    maengel.append(f'{seite} {breite} px: ohne Skript {len(ohne)} statt {zahl} gleiche Zeilen')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def test_e10_zweck_kurzzeile_ohne_zeichen_und_zaehler(e2):
    """W14 „je Eintrag eine Kurzzeile, Volltext auf Klick“ (E9-Restpunkte): Kurzzeile ohne ** und Backtick; Zähler.

    Nächster: test_e9_hook_kurzfassung_als_kurzzeile (Text ohne Zeichen); nur neu: die Zeichen bleiben in Zweck oder
    Kurzfassung stehen, ein einzelnes * verschwindet, das Original geht verloren oder ist nicht suchbar, „von 6
    Dienste“. Grenze: ho_tab, sk_tab, Zähler auch le_dienste und mo_matrix.
    """
    roh = ['Prüft **jede** Welle mit `gegencheck.py` und rechnet 2*3', 'Räumt ***alles*** ``auf``',
           'Merkt `den` Stand', 'Ohne Zeichen']
    hooks = [_e9_hook('Stop', '(alle)', 'python a.py', z) for z in roh]
    hooks[2].update(kurz_text='**Kurz** mit `Code` und 4*5', kurz_aktuell=True)
    hooks[3].update(zweck='Überholtes **Original**', kurz_text='Alt', kurz_aktuell=False)
    skripte = [{'name': f's{i}.py', 'zweck': z} for i, z in enumerate(roh)]

    def ohne(text):
        return ' '.join(text.replace('**', '').replace('`', '').split())

    soll = {E9_HO: [ohne(hooks[0]['zweck']), ohne(hooks[1]['zweck']), ohne(hooks[2]['kurz_text']),
                    ohne(hooks[3]['zweck'])], E9_SK: [ohne(z) for z in roh]}
    original = {E9_HO: [h['zweck'] for h in hooks], E9_SK: roh}
    suchen = {E9_HO: [('jede welle', [0]), ('**jede**', [0]), ('`gegencheck.py`', [0]), ('gegencheck.py und', [0]),
                      ('kurz mit code', [2]), ('**kurz**', [2]), ('*alles* auf', [1])],
              E9_SK: [('jede welle', [0]), ('**jede**', [0]), ('`gegencheck.py`', [0]), ('*alles* auf', [1]),
                      ('den stand', [2]), ('`den`', [2])]}
    maengel, fehler = [], []
    with _e9_daten(e2, hooks_skripte=_e9_hs(hooks, skripte)):
        for slug in (E9_HO, E9_SK):
            _, eintraege = _e9_liste(e2, slug, len(roh))
            for i, erwartet in enumerate(soll[slug]):
                zelle = _glatt(_e9_zelle(eintraege[i], 'Zweck'))
                marke = f' {E9_VERALTET}' if (slug, i) == (E9_HO, 3) else ''
                if zelle.removesuffix(marke).strip() != erwartet:
                    maengel.append(f'{slug} Platz {i}: Kurzzeile {zelle!r} statt {erwartet!r}')
                voll = ' '.join(original[slug][i].split())
                if _e8_feld(eintraege[i], 'Zweck') != voll:
                    maengel.append(f'{slug} Platz {i}: aufgeklappt {_e8_feld(eintraege[i], "Zweck")!r}')
                if voll != erwartet and not any(voll in t for t in _e9_titel(eintraege[i])):
                    maengel.append(f'{slug} Platz {i}: Original fehlt im title {_e9_titel(eintraege[i])}')
        with _browser() as page:
            for slug in (E9_HO, E9_SK):
                _e4_oeffnen(page, e2, slug, fehler)
                for suche, plaetze in suchen[slug]:
                    page.fill('input[type=search]', suche)
                    ist = sorted(_sichtbare_eintraege(page))
                    if ist != plaetze:
                        maengel.append(f'{slug}: Suche {suche!r} findet {ist} statt {plaetze}')
    with _e9_daten(e2), _browser() as page:
        for slug, gesamt, wort, suche in ((E9_LE, 6, 'Diensten', 'prometheus'), (E9_MO, 5, 'Modellen', 'kranich'),
                                          (E9_SK, 5, 'Skripten', 'zulu')):
            _e4_oeffnen(page, e2, slug, fehler)
            for text, sichtbar in (('', gesamt), (suche, 1)):
                page.fill('input[type=search]', text)
                zaehler = ' '.join(page.locator('output.dl-zaehler').inner_text().split())
                if not re.match(rf'{sichtbar} von {gesamt} {wort}\b', zaehler):
                    maengel.append(f'{slug}: Zähler {zaehler!r} statt „{sichtbar} von {gesamt} {wort}“')
    assert not fehler, fehler
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


def test_alle_detailseiten_vollstaendig(e2):
    """W14-A10, „stimmt je Seite die Zahl der Datensätze mit der Quelle“: der Prüfer pruefen_e15 über alle 45 Seiten.

    Nächster: test_w8_detailseiten_vollstaendig_generisch (ohne die neue Form und ohne Kopfzahlen der E10-Seiten);
    nur neu: der Prüfer scheitert an der neuen Form oder lässt auf einer E10-Seite eine fehlende oder veränderte Zeile
    oder Kopfzahl durch. Einträge werden über data-schluessel bzw. den Modellnamen gewählt. Grenze: Fixture-Daten.
    """
    from tools.cockpit import pruefen_e15 as pe

    probe = object.__new__(pe.Probe)
    probe.ziel, probe.ce, probe.cq = e2.ziel, bestand.ce, cq
    echt = probe.detailseite
    idents = {s.removesuffix('-detail') for s in E10_SEITEN}
    with _e10_daten(e2) as (_, daten):
        soll, karten = _e10_soll(daten), _e10_karten(daten)
        _e10_markup_da(e2, soll)
        # Je Seite zwei Zeilen (möglichst aus verschiedenen Blöcken), nach Identität.
        ziele = {}
        for seite, bloecke in soll.items():
            waehlbar = [f'.zb-block[data-block="{b}"] .zb-zeile[data-schluessel="{z[0]["schluessel"]}"]'
                        for b, z in bloecke.items()]
            erster, zeilen = next(iter(bloecke.items()))
            if len(waehlbar) == 1:
                waehlbar.append(f'.zb-block[data-block="{erster}"] .zb-zeile[data-schluessel="{zeilen[-1]["schluessel"]}"]')
            ziele[seite] = waehlbar
        modelle = daten['modell_hinweise']['gruppen'][0]['modelle']
        ziele['mo_hinweis'] = [f'.mh-zeile:has(.balken-label[title="{m["modell"]}"])' for m in modelle[:2]]

        def mutiert(art, nr):
            @contextmanager
            def kontext(page, ident):
                with echt(page, ident) as detail:
                    if art.startswith('zeile'):
                        ziel = detail.locator(f'#p-{ident} {ziele[ident][nr]}')
                    else:
                        ziel = detail.locator(f'.detail-kopf [data-feld="{karten[ident][nr][0]}"]')
                    assert ziel.count() == 1, f'Testaufbau: {ident} {art} {nr} nicht eindeutig'
                    if art.endswith('fehlt'):
                        ziel.evaluate('n => n.remove()')
                    else:
                        wahl = '.zb-zahl, b.num' if art == 'zeile Zahl' else (
                            '.zb-wort, .balken-label' if art == 'zeile Wort' else ':scope > b')
                        assert ziel.evaluate('''(n, [wahl, wort]) => {
                            const t = n.querySelector(wahl); if (!t) return false;
                            const vorher = t.textContent;
                            t.textContent = wort ? 'verfälscht' : vorher.replace(/\\d+/, '999');
                            if (wort) t.removeAttribute('title');
                            return t.textContent !== vorher; }''', [wahl, art == 'zeile Wort']), f'{ident}: {art} traf nichts'
                    yield detail
            return kontext

        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (e2.ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        with _browser() as page:
            page.set_default_timeout(pe.V2 * 1000)
            page.goto(e2.url + '/uebersicht')
            gut = probe.detailseiten_vollstaendig(page, huellen)
            # W13 E6: acht Detailseiten in Bereich 7 kommen dazu (37 + 8).
            assert len(gut) == 42, f'{len(gut)} statt 42 Detailseiten'  # W14 E13 + B6 (Seitenbestand)
            assert all(b['ok'] for b in gut.values()), {
                k: {f: b.get(f) for f in ('grund', 'anzahl_soll', 'anzahl_ist', 'kopf_soll', 'kopf_ist')}
                for k, b in gut.items() if not b['ok']}
            # Die acht Seiten aus Bereich 7 sind wirklich verglichen (Soll und Ist vorhanden, gleich).
            sieben = [gut[f'{t}-detail'] for t in ETAPPEN['W13E6']]
            assert len(sieben) == 8 and all(b.get('soll') and b['soll'] == b.get('ist') for b in sieben), sieben
            ohne_kopf = [s for s in E10_ZB if not gut[s].get('kopf_soll')]
            assert not ohne_kopf, f'Prüfer liest keine Kopfzahlen: {ohne_kopf}'
            maengel = []
            for art, nr in (('zeile fehlt', 0), ('zeile fehlt', 1), ('zeile Zahl', 0), ('zeile Wort', 1),
                            ('karte fehlt', 0), ('karte Zahl', 0), ('karte fehlt', 1), ('karte Zahl', 1)):
                wahl = idents if art.startswith('zeile') else {s for s, k in karten.items() if len(k) > nr}
                probe.detailseite = mutiert(art, nr)
                schlecht = probe.detailseiten_vollstaendig(page, huellen, kennungen=wahl)
                assert len(schlecht) == len(wahl)
                maengel += [f'{art} {nr} unbemerkt: {k}' for k, b in schlecht.items() if b['ok']]
    assert not maengel, maengel


def test_e10_dienste_ohne_klare_lage_sichtbar(e2):
    """Beispiel 8, „die Zahl der Einträge gleicht der Quelle“: Dienste ohne klare Lage stehen im Kopf und nicht bei
    den gesunden.

    Nächster: test_e8_kopfkarten (nur oben und unten); nur neu: „unbekannt“/„unknown“ fehlt in den Kopfzahlen, steht in
    der Sortierung „Lage“ zwischen den gesunden oder die Karte erscheint mit 0. Grenze: Fixture-Daten, Edge.
    """
    system = _e8_system()
    system['dienste'].append({'name': 'Anton', 'lage': 'unbekannt', 'info': 'keine Antwort'})
    system['prometheus_jobs'].append({'job': 'aaa', 'lage': 'wartet', 'intervall': '15s', 'scrape_s': 0.5,
                                      'info': 'neu'})
    z = _e8_dienst_zeilen(system)
    rang = {'unten': 0, 'oben': 2}
    soll = sorted(range(len(z)), key=lambda i: (rang.get(z[i]['wort'], 1), z[i]['name'].casefold()))
    ohne = {'daten.dienste.ohne': sum(x['lage'] not in ('oben', 'unten') for x in system['dienste']),
            'daten.prometheus_jobs.ohne': sum(x['lage'] not in ('up', 'down') for x in system['prometheus_jobs'])}
    assert list(ohne.values()) == [2, 2]
    maengel = []
    with _e8_daten(e2, system=system):
        dom = _e8_dom(e2, E8_DIENSTE)
        for feld, zahl in ohne.items():
            karte = _e10_karte(dom, 'sy_dienste', feld)
            text = '' if karte is None else _glatt(karte)
            if 'ohne klare Lage' not in text or not _hat_zahl(text, zahl):
                maengel.append(f'Kopfkarte {feld}: {text!r} statt {zahl} ohne klare Lage')
        with _e8_offen(e2, E8_DIENSTE) as page:
            for wahl in (None, 'name', 'lage'):
                if wahl:
                    page.select_option('select.dl-reihenfolge', wahl)
                if wahl != 'name' and page.evaluate(JS_PLAETZE) != soll:
                    maengel.append(f'Reihenfolge Lage ({wahl or "Vorgabe"}): '
                                   f'{[z[i]["name"] for i in page.evaluate(JS_PLAETZE)]} statt '
                                   f'{[z[i]["name"] for i in soll]}')
    klar = _e8_system()
    klar['dienste'] = [x for x in klar['dienste'] if x['lage'] != 'unbekannt']
    klar['prometheus_jobs'] = [x for x in klar['prometheus_jobs'] if x['lage'] in ('up', 'down')]
    with _e8_daten(e2, system=klar):
        kopf = _e8_dom(e2, E8_DIENSTE).select_one('.detail-kopf')
        assert not [f for f in ohne if kopf.select(f'[data-feld="{f}"]')] and 'ohne klare Lage' not in _glatt(kopf), (
            'Karte „ohne klare Lage“ trotz 0')
    assert not maengel, maengel


# ===========================================================================
# W14 E11: Fensterarten (Tests vor dem Bau). Vertrag für Test und Bauer.
# Vergleichsstand "vorher": 582499a2341b95606e514870bf211c59c5992ab4.
# Fenster gibt es nur in den Kacheln von Startseite (uebersicht) und Mein Dashboard; "Bereich 7" =
# Fenster in [data-area="7"] (gehört #5171, unberührt). Alle anderen .mdl:
#   Rahmen   .mdl#<Kennung>[aria-labelledby="<Kennung>-h"], .mdl-kind (Art-Wort), h3#<Kennung>-h (Titel),
#            .mdl-kernzeile, .mdl-x, .mdl-bg, mindestens ein Öffner a[href="#<Kennung>"] (lf*: zwei).
#   Art      Ticket m-t<nr>:            "Ticket" · "#nr · titel" · "Zuletzt bewegt <Zeit>"
#            Routine m-r-N:             "Routine · Routinen-Tabelle" · routine · "Letzter Lauf: <Zeit>"
#            Modell m-m-N:              "Modell · Modelle mit Freigabe" · modell · "Hersteller: … · Stärke: …"
#            Graph-Lauf m-g-N:          "Graph-Lauf · Graph-Läufe" · welle · "Ticket #n · jüngster Start <Zeit>"
#            Hook m-h-N:                unverändert, strukturgleich zum Vergleichsstand
#            Quarantäne m-q-<g>-N:      "Quarantäne · <Dateien|Einzeltests>" · pfad · grund
#            Langfuse m-lf0, -lf1, -lf3: "Kosten · Langfuse" · Kachel-Titel · hinweis der Kachel
#   Felder   dt/dd (oder h4 + Folgeelement) mit Feldtitel; Titel verglichen ohne Groß/Klein, Satzzeichen und
#            Unterstrich ("wieder_rein_wenn" = "Wieder rein, wenn"). Übersetzte Werte: title="Original: <roh>".
#   Zeit     "dd.mm. HH:MM" Ortszeit in einem Element mit title="Original: <roh>"; nur vollständiger ISO-Wert
#            mit Zone und gültigen Bereichen, alles andere unverändert; leer/null: "Quelle liefert dazu nichts".
#   Leer     "Quelle liefert dazu nichts", nie 0 / "#0" / leere Zeile; rollen leer: "Keine Rollen freigegeben".
#   Ticket   Körper: Marken (Wort, detail-e8-zustand art=marke), Link "auf GitHub öffnen ↗", "Worum es geht",
#            "Letzte Kommentare": ul.coms > li[data-kid][data-zeit] > details (zu) > summary (Zeit, Autor,
#            Vorschau) + gegliederter Text.
#   Blöcke   text_bloecke = [{"art": titel|absatz|punkt|nummer|zitat|code|tabellenzeile,
#            "teile": [{"art": text|fett|code, "text": …}]}], text_gekuerzt bool (Ticket und je Kommentar),
#            text bleibt unverändert. Vorlage: titel→h5, absatz→p, punkt/nummer→li (oder Absatz mit Zeichen),
#            zitat→blockquote, code→pre, fett→strong, Inline-Code→code. Kein "##"/"**" außerhalb code/pre
#            und .mdl-original. Links/Bilder aus Daten: "Beschriftung (Adresse)" als Text.
#   Original details.mdl-original (zu) > summary[tabindex="0"] "Original-Text" + p.txt = Rohtext, zeichengleich.
#            Jedes summary im Fenster trägt tabindex="0"; Tab bleibt im Fenster (cockpit.js unverändert: die
#            Fokus-Falle zählt auch summaries in zugeklappten details, das letzte fokussierbare Element im
#            Fenster muss deshalb sichtbar sein).
#   Gekürzt  text_gekuerzt: "Gekürzt: die Quelle liefert nur den Anfang; der ganze Text steht am Ticket."
#   Alt      text_bloecke fehlt: Rohtext und "Gliederung noch nicht geliefert".
# ===========================================================================
E11_VORHER = '582499a2341b95606e514870bf211c59c5992ab4'
E11_NICHTS = 'Quelle liefert dazu nichts'
E11_GEKUERZT = 'Gekürzt: die Quelle liefert nur den Anfang; der ganze Text steht am Ticket.'
E11_OHNE_BLOECKE = 'Gliederung noch nicht geliefert'
E11_OHNE_KOMMENTAR = 'Keine Kommentare im Schnappschuss; Einschränkungen siehe Hinweis.'
E11_HINWEIS_KOMMENTARE = 'E8 Reißleine: Kommentare nicht abgefragt'
E11_LF = {'lf0': 'Kosten heute / 7 Tage', 'lf1': 'Kosten je Set, Top 5', 'lf3': 'Prüfer-Qualität'}
E11_STAERKE = {'frontier': 'Spitzenklasse', 'stark': 'stark', 'leicht-schnell': 'leicht und schnell'}
E11_ROLLE = {'pruefung': 'Prüfung', 'bau': 'Bau', 'bau-aufsicht': 'Bau-Aufsicht', 'recon': 'Erkundung',
             'routing': 'Verteilen'}
E11_GRAPH = {'laeuft': 'läuft', 'wartet_am_halt': 'wartet am Halt', 'fehler': 'Fehler', 'beendet': 'beendet',
             'ohne_ende_ungeprueft': 'ohne Ende, ungeprüft'}
E11_ZEICHEN = r'a|b p#q x*y c\d'
E11_UNLESBAR = ('gestern', '2026-13-45T99:99:99Z')
E11_WOHER = {'t': 'ti_zuletzt', 'r': 'ro_tab', 'm': 'mo_matrix', 'g': 'gl_tab', 'q': 'te_quar'}

E11_MARKDOWN = (
    '## Ausgangslage\n\n'
    'Das ist **wichtig** und hat `inline ## **code**` sowie ' + E11_ZEICHEN + '.\n\n'
    '- Punkt eins\n- Punkt zwei\n\n'
    '1. Erstens\n2. Zweitens\n\n'
    '> Zitierter Satz\n\n'
    '```\n## kein Titel **kein Fett**\n```\n\n'
    '| Spalte | Wert |\n|---|---|\n| Zelle | Inhalt |\n\n'
    '[Beschriftung](https://example.test/pfad) und ![Bildname](https://example.test/bild.png)\n\n'
    '<script>window.__xss = 11</script> <img src=x onerror="window.__xss = 12">\n\n'
    '[klick](javascript:alert(1))\n\n'
    'Ein **offenes Fett ohne Ende\n\n'
    '```\noffener Zaun ## bleibt')


def _e11_zeit(roh):
    return datetime.fromisoformat(roh).astimezone().strftime('%d.%m. %H:%M')


def _e11_zeit_soll(roh):
    if not roh:
        return E11_NICHTS
    return roh if roh in E11_UNLESBAR else _e11_zeit(roh)


def _e11_kommentar(ident, zeit, text, autor='Hans'):
    return {'id': ident, 'createdAt': zeit, 'author': {'login': autor}, 'body': text}


def _e11_sammeln(tickets, ordner):
    """Der echte Sammler cq.tickets() mit ersetzter gh-Grenze; Messdatei nur im Wegwerf-Ort."""
    nodes = [{'number': t['nr'], 'title': t['titel'], 'updatedAt': t['zeit'], 'body': t['body'],
              'url': f'https://github.com/Hans-Henschel/kalter-stern/issues/{t["nr"]}',
              'labels': {'totalCount': len(t['marken']), 'nodes': [{'name': m} for m in t['marken']]},
              'comments': {'totalCount': len(t['kommentare']), 'nodes': t['kommentare']}} for t in tickets]
    seite = [{'data': {'repository': {'issues': {'totalCount': len(nodes), 'nodes': nodes,
                                                 'pageInfo': {'hasNextPage': False, 'endCursor': '0'}}}}}]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cq, 'aufruf', lambda args, **kw: json.dumps(seite))
        patch.setattr(bestand.ce, 'ausgabeort', lambda: ordner)
        return cq.tickets()


def _e11_tickets(ordner):
    lang = 'Langwort' + 'x' * 300
    genau = ('## Grenze\n\n' + 'wort ' * 400)[:1500]
    roh = [
        dict(nr=8001, titel='Ticket Markdown', zeit='2026-12-24T23:07:09Z',
             marken=['laeuft', 'wartet-auf-hans', 'sondermarke'], body=E11_MARKDOWN, kommentare=[
                 _e11_kommentar('K-alt', '2026-12-20T08:00:00Z', E11_MARKDOWN[:480]),
                 _e11_kommentar('K-lang', '2026-12-21T01:37:00Z', '## Stand\n\n' + 'Satz mit **Fett**. ' * 40, 'Berta'),
                 _e11_kommentar('K-neu', '2026-12-22T22:30:00Z', '- eins\n- zwei\n\n> drei', 'Carl')]),
        dict(nr=8002, titel='Ticket Grenze', zeit='2026-12-23T12:00:00Z', marken=['geparkt'], body=genau,
             kommentare=[_e11_kommentar('K-500', '2026-12-19T10:00:00Z', ('Genau **fünfhundert** ' * 30)[:500])]),
        dict(nr=8003, titel='Ticket lang', zeit='2026-12-22T12:00:00Z', marken=['idee'],
             body=lang + '\n\n' + 'viel Text ' * 200, kommentare=[
                 _e11_kommentar('K-wort', '2026-12-18T10:00:00Z', lang)]),
        dict(nr=8004, titel='Ticket leer', zeit='2026-12-21T12:00:00Z', marken=[], body=None, kommentare=[]),
        dict(nr=8005, titel='Ticket Reißleine', zeit='2026-12-20T12:00:00Z', marken=['halte-offen'],
             body='Kurzer Text', kommentare=[]),
        dict(nr=8006, titel='Ticket alt eins', zeit='2026-12-10T12:00:00Z', marken=[], body='## Alt', kommentare=[]),
        dict(nr=8007, titel='Ticket alt zwei', zeit='2026-12-09T12:00:00Z', marken=[], body='## Alt', kommentare=[]),
    ]
    daten = _e11_sammeln(roh, ordner)
    je = {t['nr']: t for t in daten['zuletzt']}
    # Anzeige-Werte nach dem Sammeln: fremde Zone, Bruchteile und zwei unlesbare Zeiten.
    # Die Kachel ordnet nach dem Zeit-Text; alle fünf bleiben über den älteren 8006/8007.
    je[8001]['zuletzt_aktiv'] = '2026-12-24T18:07:09-05:00'
    je[8002]['zuletzt_aktiv'] = '2026-12-23T21:15:42.123456+09:00'
    je[8004]['zuletzt_aktiv'], je[8005]['zuletzt_aktiv'] = E11_UNLESBAR
    je[8005]['kommentare_hinweis'] = E11_HINWEIS_KOMMENTARE
    return daten


def _e11_daten(ordner):
    daten = probedaten()
    daten['tickets'] = _e11_tickets(ordner)
    status = ['laeuft', 'fehler', 'R · letzter Lauf gestern · fehler · Exit 1', 'beendet', 'ruht']
    laeufe = ['2026-12-24T23:07:09Z', '2026-07-01T10:15:42.5+09:00', E11_UNLESBAR[0], E11_UNLESBAR[1], None]
    routinen = [dict(routine=f'Routine-{n}', status=status[i], letzter_lauf=laeufe[i],
                     art=None if i == 1 else f'art-{n}', exit=[0, 1, None, 2, 3][i], eingeschraenkt=i == 3)
                for i, n in enumerate(('Alfa', 'Bravo', 'Cello', 'Delta', 'Echo'))]
    routinen[0]['url'] = 'https://example.test/routine-alfa'
    routinen[1]['url'] = 'https://example.test/routine-bravo'
    daten['routinen']['routinen'] = routinen
    daten['routinen']['anzahl_routinen'] = 5
    daten['modelle']['matrix'] = [dict(modell=m, hersteller=h, staerke=s, rollen=r) for m, h, s, r in (
        ('Modell-Adler', 'Haus Eins', 'frontier', ['pruefung', 'bau']),
        ('Modell-Biber', 'Haus Zwei', 'leicht-schnell', ['recon']),
        ('Modell-Dachs', 'Haus Drei', 'stark', ['bau-aufsicht', 'routing']),
        ('Modell-Elch', 'Haus Vier', 'sonderstufe', []),
        ('Modell-Fuchs', '', '', ['bau']))]
    daten['graph']['laeufe'] = [dict(welle=w, quittungen=q, juengster_start=z, stand=s, text=f'Beleg zu {w}',
                                     ticket=t) for w, q, z, s, t in (
        ('W-Anker', 3, '2026-12-24T23:07:09Z', 'laeuft', 5201),
        ('W-Boje', 4, '2026-07-01T10:15:42.5+09:00', 'wartet_am_halt', None),
        ('W-Cello', 5, E11_UNLESBAR[0], 'fehler', 5202),
        ('W-Dorn', 6, E11_UNLESBAR[1], 'beendet', 5203),
        ('W-Efeu', 7, '2026-12-01T00:00:00+01:00', 'ohne_ende_ungeprueft', 5204))]
    daten['tests_quarantaene']['datei_zeilen'] = [dict(pfad=f'tests/datei_{n}.py', grund=f'Grund Datei {n}',
                                                       wieder_rein_wenn=f'Bedingung Datei {n}') for n in (1, 2)]
    daten['tests_quarantaene']['test_zeilen'] = [dict(pfad=f'tests/einzel_{n}.py', test=f'test_fall_{n}',
        grund=f'Grund Einzel {n}', wieder_rein_wenn=f'Bedingung Einzel {n}', zustaendig=f'Set {n}',
        bis=f'2026-12-0{n}') for n in (3, 4, 5)]
    daten['hooks_skripte']['hooks'] = [dict(daten['hooks_skripte']['hooks'][0], ereignis=f'Ereignis-{n}',
        ausloeser=f'Auslöser {n}', huelle=f'python scripts/hooks/e11_{n}.py', zweck=f'Zweck {n}')
        for n in range(1, 6)]
    for quelle in ('routinen', 'modelle', 'graph', 'tests_quarantaene', 'hooks_skripte'):
        cq.diagramm_anteile(quelle, daten[quelle])
    return daten


class _E11:
    def __init__(self, neu, alt, daten):
        (self.url, self.ziel), (self.alt_url, self.alt_ziel), self.basis = neu, alt, daten

    def _schreiben(self, quelle, daten, zustand):
        zeit = bestand.datetime.now(bestand.timezone.utc).isoformat()
        huelle = {'schema': 1, 'quelle': quelle, 'erzeugt_um': zeit, 'versuch_um': zeit, 'zustand': zustand,
                  'fehler': None if zustand == 'ok' else {'art': 'exit', 'text': f'Ausfall {quelle}'},
                  'dauer_s': 0.1, 'daten': daten}
        for ziel in (self.ziel, self.alt_ziel):
            bestand.ce.json_schreiben(ziel / 'assets/daten' / (quelle + '.json'), huelle)

    @contextmanager
    def mit(self, aenderungen, zustand='ok'):
        """Quelle -> geänderte Daten in beiden Ständen; danach zurück auf die Grunddaten."""
        try:
            for quelle, daten in aenderungen.items():
                self._schreiben(quelle, daten, zustand)
            yield
        finally:
            for quelle in aenderungen:
                self._schreiben(quelle, self.basis[quelle], 'ok')

    def dom(self, slug='uebersicht', alt=False):
        url, ziel = (self.alt_url, self.alt_ziel) if alt else (self.url, self.ziel)
        zeiten = {p.stem: json.loads(p.read_text(encoding='utf-8'))['erzeugt_um']
                  for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}

        def bereit():
            text = bestand.http(url + '/api/pages/' + slug + '/content/')
            teile = bestand.Seite(text).teile
            return text if teile and all(t.get('data-erzeugt') == zeiten[t['data-quelle']]
                                         for t in teile if t['data-quelle']) else None
        return _dom(bestand.warte_auf(bereit, 'W14 E11 wartet auf die Fixture-Daten'))


@contextmanager
def _e11_glance(vorlage, ziel):
    # Die Vorlagen-Umlegung gilt nur für den Start; sie bleibt nicht bis zum Modulende stehen.
    instanz = bestand.glance_starten(ziel, True)
    with _vorlage(vorlage):
        wert = instanz.__enter__()
    try:
        yield wert
    finally:
        instanz.__exit__(None, None, None)


@pytest.fixture(scope='module')
def e11(tmp_path_factory):
    _ohne_glance_aussetzen()
    tmp = tmp_path_factory.mktemp('w14-e11')
    alt = tmp / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{E11_VORHER}:tools/cockpit/{pfad}'],
            cwd=bestand.ROOT, capture_output=True, check=True, **verborgen_kwargs()).stdout
        if pfad == 'glance.yml':
            inhalt = _mit_review_spalte(inhalt.decode('utf-8')).encode('utf-8')
        (alt / pfad).write_bytes(inhalt)
    daten = _e11_daten(tmp_path_factory.mktemp('w14-e11-sammler'))
    with _e11_glance(ECHTE_VORLAGE, tmp / 'neu') as neu, _e11_glance(alt, tmp / 'alt') as vorher:
        instanz = _E11(neu, vorher, daten)
        for quelle, inhalt in daten.items():
            instanz._schreiben(quelle, inhalt, 'ok')
        shutil.copyfile(instanz.ziel / 'assets/daten/index.json', instanz.alt_ziel / 'assets/daten/index.json')
        yield instanz


def _e11_fenster(dom):
    """Alle Fenster außerhalb Bereich 7, über das DOM ermittelt."""
    return {n['id']: n for n in dom.select('.mdl') if n.find_parent(attrs={'data-area': '7'}) is None}


def _e11_kennung(dom, art, name):
    """Fensterkennung über die Öffner-Zeile mit dem Namen (Identität, nie Platz)."""
    treffer = set()
    for link in dom.select(f'[data-id="{E11_WOHER[art]}"] a[href^="#m-"]'):
        zeile = link.find_parent(['tr', 'li'])
        werte = [_glatt(z) for z in zeile.find_all(['td', 'span', 'a'])]
        if name in werte:
            treffer.add(link['href'][1:])
    assert len(treffer) == 1, f'Testaufbau: Öffner-Zeile {name!r} nicht eindeutig: {treffer}'
    return treffer.pop()


def _e11_sollwerte(e11, dom):
    """Kennung -> (Art-Wort, Titel, erlaubte Kernzeilen), alles aus der Fixture."""
    d, soll = e11.basis, {}
    for t in d['tickets']['zuletzt'][:5]:
        soll[f'm-t{t["nr"]}'] = ('Ticket', f'#{t["nr"]} · {t["titel"]}',
                                 [f'Zuletzt bewegt {_e11_zeit_soll(t["zuletzt_aktiv"])}'])
    for r in d['routinen']['routinen']:
        soll[_e11_kennung(dom, 'r', r['routine'])] = ('Routine · Routinen-Tabelle', r['routine'],
            [f'Letzter Lauf: {_e11_zeit_soll(r["letzter_lauf"])}'])
    for m in d['modelle']['matrix']:
        hersteller = m['hersteller'] or E11_NICHTS
        staerken = {E11_STAERKE.get(m['staerke'], m['staerke']) or E11_NICHTS, m['staerke'] or E11_NICHTS}
        soll[_e11_kennung(dom, 'm', m['modell'])] = ('Modell · Modelle mit Freigabe', m['modell'],
            [f'Hersteller: {hersteller} · Stärke: {s}' for s in staerken])
    for g in d['graph']['laeufe']:
        ticket = f'#{g["ticket"]}' if g['ticket'] else E11_NICHTS
        start = f'jüngster Start {_e11_zeit_soll(g["juengster_start"])}'
        soll[_e11_kennung(dom, 'g', g['welle'])] = ('Graph-Lauf · Graph-Läufe', g['welle'],
            [f'Ticket {ticket} · {start}'] + ([] if g['ticket'] else [f'Ticket: {E11_NICHTS} · {start}']))
    for gruppe, feld in (('Dateien', 'datei_zeilen'), ('Einzeltests', 'test_zeilen')):
        for q in d['tests_quarantaene'][feld]:
            soll[_e11_kennung(dom, 'q', q['pfad'])] = (f'Quarantäne · {gruppe}', q['pfad'], [q['grund']])
    for ident, titel in E11_LF.items():
        kachel = dom.select_one(f'#m-{ident}').find_parent(attrs={'data-id': ident})
        assert kachel is not None
        soll[f'm-{ident}'] = ('Kosten · Langfuse', titel, None)
    return soll


def test_alle_fensterarten_auf_rahmen(e11):
    """Bauplan W14 E11: „eine Fensterart bleibt auf der alten Hülle“.

    Nächster: test_fenster_alle_arten_gleiche_felder_wie_vorher (nur Vollständigkeit);
    nur neu: eine Art ohne Art-Wort, Kernzeile oder Öffner, oder mit falscher Kernzeile. Grenze: Fixture-Daten.
    """
    hinweise = {w: e11.dom(alt=True).select_one(f'#m-{w} .mdl-body > p').text for w in E11_LF}
    maengel = []
    for slug in ('uebersicht', 'mein-dashboard'):
        dom = e11.dom(slug)
        fenster, soll = _e11_fenster(dom), _e11_sollwerte(e11, dom)
        hooks = {k for k in fenster if k.startswith('m-h-')}
        assert len(soll) == 28 and len(hooks) == 5, (len(soll), hooks)
        assert set(fenster) == set(soll) | hooks, sorted(set(fenster) ^ (set(soll) | hooks))
        for ident, knoten in fenster.items():
            art = knoten.select_one('.mdl-head .mdl-kind')
            kern = knoten.select_one('.mdl-body > .mdl-kernzeile')
            titel = knoten.select_one(f'h3#{ident}-h')
            oeffner = len(dom.select(f'a[href="#{ident}"]'))
            if knoten.get('aria-labelledby') != f'{ident}-h' or titel is None \
                    or len(knoten.select('.mdl-x')) != 1 or len(knoten.select('.mdl-bg')) != 1:
                maengel.append(f'{slug} {ident}: Rahmen unvollständig')
                continue
            if oeffner < (2 if ident[2:] in E11_LF else 1):
                maengel.append(f'{slug} {ident}: {oeffner} Öffner')
            if art is None or kern is None or not _glatt(kern):
                maengel.append(f'{slug} {ident}: Art-Wort {"fehlt" if art is None else "da"}, '
                               f'Kernzeile {"fehlt" if kern is None else "da"}')
                continue
            if ident in hooks:
                continue
            art_soll, titel_soll, kern_soll = soll[ident]
            if kern_soll is None:
                kern_soll = [' '.join(hinweise[ident[2:]].split())]
                if [p for p in knoten.select('.mdl-body > p') if ' '.join(p.text.split()) == kern_soll[0]] != [kern]:
                    maengel.append(f'{slug} {ident}: Hinweis steht nicht genau einmal als Kernzeile')
            for was, ist, erwartet in (('Art-Wort', _glatt(art), [art_soll]), ('Titel', _glatt(titel), [titel_soll]),
                                       ('Kernzeile', _glatt(kern), [' '.join(k.split()) for k in kern_soll])):
                if ist not in erwartet:
                    maengel.append(f'{slug} {ident}: {was} {ist!r} statt {erwartet}')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def _e11_formatiert(knoten, roh, soll):
    """Umgeformte Zeit/Wort: Element mit title="Original: roh"; Wörter genau, Zeiten auch im Satz."""
    zeit = re.fullmatch(r'\d\d\.\d\d\. \d\d:\d\d', soll)
    return [n for n in knoten.find_all(title=f'Original: {roh}') if (soll in _glatt(n) if zeit else _glatt(n) == soll)]


def _e11_norm(titel):
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        titel = titel.lower().replace(a, b)
    return re.sub(r'[^a-z0-9]', '', titel)


def _e11_paare(fenster):
    """Feldtitel -> Wert-Knoten, aus dt/dd und h4 + Folgeelement."""
    paare = {}
    for kopf in fenster.select('dt, h4'):
        wert = kopf.find_next_sibling(['dd'] if kopf.name == 'dt' else True)
        if wert is not None:
            paare.setdefault(_e11_norm(kopf.get_text()), wert)
    return paare


def _e11_wert_erhalten(neu, roh):
    """Der rohe Wert steht sichtbar da oder im title "Original: …" (übersetzt, Zeit)."""
    if neu.find(title=f'Original: {roh}') is not None or neu.get('title') == f'Original: {roh}':
        return True
    return _glatt(neu).removesuffix(' ↗').lstrip('#') == ' '.join(roh.split())


def _e11_text(fenster):
    return ' '.join(fenster.get_text(' ', strip=True).split())


def _e11_links(fenster):
    return {(a.get('href'), a.get('target'), tuple(a.get('rel') or ()))
            for a in fenster.select('a') if not set(a.get('class') or ()) & {'mdl-x', 'mdl-bg'}}


def test_e11_ticket_fenster_gegliedert_und_zeit(e11):
    """Beispiel 14: „ist es gegliedert, die Zeit lesbar“, kein rohes ## oder **.

    Nächster: test_w8_ticket_detail_kommentare_hinweis (Hinweis-Satz, keine Gliederung);
    nur neu: Rohtext statt Gliederung, rohe ISO-Zeit, verfälschtes Original, falscher Gekürzt-Satz.
    Grenze: Fixture-Daten, Ortszeit dieses Rechners.
    """
    dom = e11.dom()
    fenster = _e11_fenster(dom)
    maengel = []
    for t in e11.basis['tickets']['zuletzt'][:5]:
        ident = f'm-t{t["nr"]}'
        f = fenster[ident]
        roh = t['zuletzt_aktiv']
        if roh not in E11_UNLESBAR and not _e11_formatiert(f.select_one('.mdl-body'), roh, _e11_zeit(roh)):
            maengel.append(f'{ident}: Zeit nicht als {_e11_zeit(roh)!r} mit Original {roh}')
        if roh in E11_UNLESBAR and f'Zuletzt bewegt {roh}' not in _e11_text(f):
            maengel.append(f'{ident}: unlesbare Zeit {roh!r} steht nicht unverändert da')
        for satz in ('Worum es geht', 'Letzte Kommentare', 'auf GitHub öffnen ↗'):
            if satz not in _e11_text(f):
                maengel.append(f'{ident}: {satz!r} fehlt')
        for marke in t['marken']:
            wort = {'laeuft': 'läuft', 'wartet-auf-hans': 'wartet auf Dich', 'geparkt': 'geparkt',
                    'idee': 'Idee', 'halte-offen': 'Halt offen'}.get(marke, marke)
            if not _e11_formatiert(f, marke, wort):
                maengel.append(f'{ident}: Marke {marke!r} nicht als Wort {wort!r} mit Original')
        kommentare = sorted(t['kommentare'], key=lambda k: datetime.fromisoformat(k['zeit']), reverse=True)
        zeilen = f.select('ul.coms > li[data-kid]')
        if [z['data-kid'] for z in zeilen] != [k['id'] for k in kommentare]:
            maengel.append(f'{ident}: Kommentare {[z["data-kid"] for z in zeilen]}')
        texte = [(t, None, f)]
        for k in kommentare:
            zeile = f.select_one(f'li[data-kid="{k["id"]}"]')
            klapp = zeile.find('details', recursive=False) if zeile else None
            if klapp is None or klapp.has_attr('open'):
                maengel.append(f'{ident} {k["id"]}: kein zugeklapptes details je Kommentar')
                continue
            kopf = klapp.find('summary', recursive=False)
            vorschau = re.findall(r'[A-Za-zÄÖÜäöüß]{3,}', k['text'])[0][:8]  # die Vorschau darf kürzen
            for teil in (_e11_zeit(k['zeit']), k['autor'], vorschau):
                if teil not in _e11_text(kopf):
                    maengel.append(f'{ident} {k["id"]}: {teil!r} fehlt in der Kommentar-Zeile {_e11_text(kopf)!r}')
            if not _e11_formatiert(kopf, k['zeit'], _e11_zeit(k['zeit'])):
                maengel.append(f'{ident} {k["id"]}: Zeit ohne Original im title')
            texte.append((k, k['id'], klapp))
        # Originale: eines je nicht leerem Text, zeichengleich, zu.
        originale = f.select('details.mdl-original')
        erwartet = [x['text'] for x, _, _ in texte if x['text']]
        ist = [o.select_one('p.txt').text for o in originale if o.select_one('p.txt')]
        if sorted(ist) != sorted(erwartet):
            maengel.append(f'{ident}: {len(ist)} Original-Texte statt {len(erwartet)} zeichengleichen')
        for o in originale:
            kopf = o.find('summary', recursive=False)
            if o.has_attr('open') or kopf is None or _glatt(kopf) != 'Original-Text':
                maengel.append(f'{ident}: Original-Aufklapper offen oder ohne Kopf „Original-Text“')
        if any(s.get('tabindex') != '0' for s in f.select('summary')):
            maengel.append(f'{ident}: summary ohne tabindex="0"')
        # Gekürzt-Satz genau an den wirklich gekürzten Texten (1500 bzw. 500 Zeichen Grenze).
        lang = {8001: ['K-lang'], 8002: [], 8003: [None], 8004: [], 8005: []}[t['nr']]
        anzahl = _e11_text(f).count(E11_GEKUERZT)
        if anzahl != len(lang):
            maengel.append(f'{ident}: Gekürzt-Satz {anzahl}mal statt {len(lang)}mal')
        if lang == ['K-lang']:
            zeile = f.select_one('li[data-kid="K-lang"]')
            if zeile is None or E11_GEKUERZT not in _e11_text(zeile):
                maengel.append(f'{ident}: Gekürzt-Satz nicht am gekürzten Kommentar')
        if E11_OHNE_BLOECKE in _e11_text(f):
            maengel.append(f'{ident}: „{E11_OHNE_BLOECKE}“ trotz Blöcken')
        rest = _dom(str(f))
        for weg in rest.select('.mdl-original, pre, code, .mdl-head'):
            weg.decompose()
        for zeichen in ('##', '**'):
            if zeichen in rest.get_text():
                stelle = rest.get_text()
                stelle = stelle[max(stelle.index(zeichen) - 30, 0):stelle.index(zeichen) + 30]
                maengel.append(f'{ident}: rohes {zeichen} außerhalb code/pre/Original: {stelle!r}')
    md = _dom(str(fenster['m-t8001']))
    for weg in md.select('.mdl-original, ul.coms'):
        weg.decompose()
    for wahl, wort in (('h5', 'Ausgangslage'), ('p strong, li strong', 'wichtig'), ('li, p', 'Punkt eins'),
                       ('li, p', 'Erstens'), ('blockquote', 'Zitierter Satz'), ('pre', '## kein Titel **kein Fett**'),
                       ('code', 'inline ## **code**'), ('.mdl-body', E11_ZEICHEN), ('.mdl-body', 'Zelle'),
                       ('.mdl-body', 'Beschriftung (https://example.test/pfad)'),
                       ('.mdl-body', 'Bildname (https://example.test/bild.png)'),
                       ('.mdl-body', '<script>window.__xss = 11</script>')):
        if not any(wort in n.get_text() for n in md.select(wahl)):
            maengel.append(f'm-t8001: {wort!r} fehlt in {wahl}')
    if md.select('script, img, a[href*="example.test"], a[href^="javascript"]'):
        maengel.append('m-t8001: Daten-Text wurde Element')
    f = fenster['m-t8004']
    if E11_NICHTS not in _e11_text(f) or E11_OHNE_KOMMENTAR not in _e11_text(f):
        maengel.append('m-t8004: leerer Text oder leere Kommentare ohne Satz')
    if E11_HINWEIS_KOMMENTARE not in _e11_text(fenster['m-t8005']):
        maengel.append('m-t8005: kommentare_hinweis fehlt')
    for art, quelle, liste, name, feld in (('r', 'routinen', 'routinen', 'routine', 'letzter_lauf'),
                                           ('g', 'graph', 'laeufe', 'welle', 'juengster_start')):
        for zeile in e11.basis[quelle][liste]:
            f = fenster[_e11_kennung(dom, art, zeile[name])]
            roh = zeile[feld]
            if roh is None:
                if E11_NICHTS not in _e11_text(f):
                    maengel.append(f'{zeile[name]}: Zeit fehlt ohne Satz')
            elif roh in E11_UNLESBAR:
                if roh not in _e11_text(f):
                    maengel.append(f'{zeile[name]}: unlesbare Zeit {roh!r} nicht unverändert')
            else:
                if roh in _e11_text(f):
                    maengel.append(f'{zeile[name]}: rohe ISO-Zeit sichtbar')
                if len(_e11_formatiert(f, roh, _e11_zeit(roh))) < 1:
                    maengel.append(f'{zeile[name]}: Zeit nicht als {_e11_zeit(roh)!r} mit Original')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


def _e11_luecken(e11):
    """Je Art ein fehlendes Feld; Zeilen über ihren Namen gewählt."""
    daten = copy.deepcopy({q: e11.basis[q] for q in ('tickets', 'routinen', 'modelle', 'graph',
                                                      'tests_quarantaene')})
    r = {x['routine']: x for x in daten['routinen']['routinen']}
    del r['Routine-Alfa']['letzter_lauf'], r['Routine-Alfa']['exit']
    r['Routine-Bravo'].update(status='', letzter_lauf='')
    m = {x['modell']: x for x in daten['modelle']['matrix']}
    del m['Modell-Adler']['rollen'], m['Modell-Biber']['hersteller'], m['Modell-Biber']['staerke']
    g = {x['welle']: x for x in daten['graph']['laeufe']}
    del g['W-Anker']['ticket'], g['W-Anker']['juengster_start'], g['W-Anker']['quittungen']
    q = {x['pfad']: x for x in daten['tests_quarantaene']['datei_zeilen'] + daten['tests_quarantaene']['test_zeilen']}
    del q['tests/datei_1.py']['wieder_rein_wenn']
    q['tests/einzel_3.py']['zustaendig'] = ''
    for t in daten['tickets']['zuletzt']:
        t.pop('text_bloecke', None)
        t.pop('text_gekuerzt', None)
        for k in t['kommentare']:
            k.pop('text_bloecke', None)
            k.pop('text_gekuerzt', None)
    return daten


def _e11_oeffnen_alle(e11, kennungen):
    """Jedes Fenster im Browser öffnen; liefert die Seitenfehler."""
    fehler = []
    with _browser() as page:
        page.on('pageerror', lambda e: fehler.append(str(e)))
        _e11_seite(page, e11)
        for ident in kennungen:
            _e11_auf(page, ident, taste=False)  # geprüft werden Seitenfehler; der Klickweg liegt in der Bedienung
            page.keyboard.press('Escape')
    return fehler


def _e11_seite(page, e11):
    from playwright.sync_api import expect

    page.goto(e11.url + '/uebersicht')
    expect(page.locator('.ber')).to_have_count(12)
    page.wait_for_selector('.mdl', state='attached')
    page.evaluate("() => document.querySelectorAll('.ber').forEach(n => n.open = true)")


def _e11_auf(page, ident, taste=True):
    from playwright.sync_api import expect

    if taste:
        oeffner = page.locator(f'a[href="#{ident}"]:visible').first
        oeffner.evaluate('a => a.scrollIntoView({block: "center"})')  # fester Kopf verdeckt sonst den Öffner
        oeffner.click()
    else:  # schmal: Spalten liegen hinter Glances Spaltenwahl, geprüft wird das Fenster, nicht der Weg dorthin
        oeffner = page.locator(f'a[href="#{ident}"]').first
        oeffner.evaluate('a => { a.focus(); a.click(); }')
    expect(page.locator(f'#{ident}')).to_be_visible()
    return oeffner


def test_e11_ausfall_und_fehlende_felder_in_fenstern(e11):
    """Beispiel 1: „kein Feld fehlt gegenüber heute“ auch bei Ausfall und Lücken.

    Nächster: test_e5h_fenster_bei_ausfall_mit_grund (nur Bereich 7); nur neu: erfundene 0 oder „#0“,
    leere Zeile, verschwundene Ausfallzeile, Fenster ohne Rohtext beim alten Datenstand. Grenze: Fixture-Daten, Edge.
    """
    maengel = []
    quellen = ('tickets', 'routinen', 'modelle', 'graph', 'tests_quarantaene', 'hooks_skripte', 'realkosten',
               'langfuse')
    for stand, inhalt in (('ausgefallen mit Daten', {q: e11.basis[q] for q in quellen}),
                          ('ausgefallen ohne Daten', {q: None for q in quellen})):
        with e11.mit(inhalt, 'ausgefallen'):
            neu, alt = _e11_fenster(e11.dom()), _e11_fenster(e11.dom(alt=True))
            assert set(neu) == set(alt) and {'m-lf0', 'm-lf1', 'm-lf3'} <= set(neu), (stand, set(neu) ^ set(alt))
            for ident, vorher in alt.items():
                for hinweis in vorher.select('.nolese'):
                    if ' '.join(hinweis.text.split()) not in ' '.join(neu[ident].text.split()):
                        maengel.append(f'{stand} {ident}: Ausfallzeile fehlt: {_glatt(hinweis)!r}')
                if '#0' in _e11_text(neu[ident]):
                    maengel.append(f'{stand} {ident}: „#0“')
            fehler = _e11_oeffnen_alle(e11, sorted(neu))
            assert not fehler, (stand, fehler)
    with e11.mit(_e11_luecken(e11)):
        dom = e11.dom()
        fenster = _e11_fenster(dom)

        def feld(art, name, titel, erwartet=E11_NICHTS):
            f = fenster[_e11_kennung(dom, art, name)]
            wert = _e11_paare(f).get(_e11_norm(titel))
            if wert is None or _glatt(wert) != erwartet:
                maengel.append(f'{name} „{titel}“: {None if wert is None else _glatt(wert)!r} statt {erwartet!r}')

        def kern(art, name, erwartet):
            knoten = fenster[_e11_kennung(dom, art, name)].select_one('.mdl-kernzeile')
            ist = None if knoten is None else _glatt(knoten)
            if ist not in erwartet:
                maengel.append(f'{name}: Kernzeile {ist!r} statt {erwartet}')

        feld('r', 'Routine-Alfa', 'Letzter Lauf')
        feld('r', 'Routine-Alfa', 'Exit-Code')
        feld('r', 'Routine-Bravo', 'Status')
        feld('r', 'Routine-Bravo', 'Letzter Lauf')
        kern('r', 'Routine-Alfa', [f'Letzter Lauf: {E11_NICHTS}'])
        feld('m', 'Modell-Adler', 'Freigegebene Rollen')
        feld('m', 'Modell-Elch', 'Freigegebene Rollen', 'Keine Rollen freigegeben')
        feld('m', 'Modell-Biber', 'Hersteller')
        feld('m', 'Modell-Biber', 'Stärke')
        kern('m', 'Modell-Biber', [f'Hersteller: {E11_NICHTS} · Stärke: {E11_NICHTS}'])
        for titel in ('Ticket', 'Jüngster Start', 'Quittungen'):
            feld('g', 'W-Anker', titel)
        feld('g', 'W-Boje', 'Ticket')
        start = _e11_zeit(e11.basis['graph']['laeufe'][1]['juengster_start'])
        kern('g', 'W-Boje', [f'Ticket {E11_NICHTS} · jüngster Start {start}',
                             f'Ticket: {E11_NICHTS} · jüngster Start {start}'])
        feld('q', 'tests/datei_1.py', 'Wieder rein, wenn')
        feld('q', 'tests/einzel_3.py', 'Zuständig')
        for ident, f in fenster.items():
            if '#0' in _e11_text(f):
                maengel.append(f'{ident}: „#0“')
            maengel += [f'{ident}: leerer Wert bei „{d.find_previous_sibling("dt").get_text()}“'
                        for d in f.select('dd') if not _glatt(d)]
        for t in e11.basis['tickets']['zuletzt'][:5]:
            f = fenster[f'm-t{t["nr"]}']
            texte = [x['text'] for x in [t, *t['kommentare']] if x['text']]
            sichtbar = [n.text for n in f.select('p.txt')]
            if any(x not in sichtbar for x in texte):
                maengel.append(f'm-t{t["nr"]}: Rohtext fehlt ohne Blöcke')
            if texte and E11_OHNE_BLOECKE not in _e11_text(f):
                maengel.append(f'm-t{t["nr"]}: „{E11_OHNE_BLOECKE}“ fehlt')
            if E11_GEKUERZT in _e11_text(f):
                maengel.append(f'm-t{t["nr"]}: Gekürzt-Satz ohne Angabe der Quelle')
        fehler = _e11_oeffnen_alle(e11, sorted(fenster))
        assert not fehler, fehler
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


E11_BOESE = ('<script>window.__xss = 21</script> <img src=x onerror="window.__xss = 22"> '
             '<a href="http://boese.test">x</a> ' + E11_ZEICHEN)


def _e11_boese(e11, ordner):
    lang = 'L' * 300
    wert = E11_BOESE + ' ' + lang
    daten = copy.deepcopy({q: e11.basis[q] for q in ('routinen', 'modelle', 'graph', 'tests_quarantaene',
                                                      'realkosten')})
    for r in daten['routinen']['routinen']:
        r.update(status=wert, art=wert)
        r['routine'] += ' ' + wert
    for m in daten['modelle']['matrix']:
        m.update(hersteller=wert, staerke=wert, rollen=[wert])
        m['modell'] += ' ' + wert
    for g in daten['graph']['laeufe']:
        g.update(text=wert)
        g['welle'] += ' ' + wert
    q = daten['tests_quarantaene']
    for i, z in enumerate(q['datei_zeilen'] + q['test_zeilen']):
        z.update(grund=wert, wieder_rein_wenn=wert, pfad=f'tests/{i}/{wert}')
        if 'test' in z:
            z.update(test=wert, zustaendig=wert)
    daten['realkosten']['kacheln']['lf0'].update(pille=wert, grund=wert,
                                                 zeilen=[{'name': wert, 'wert': wert}])
    md = (f'## Titel {wert}\n\n{wert}\n\n- {lang}\n\n```\n{lang} {lang}\n```\n\n'
          f'| {lang} | {lang} |\n|---|---|\n| a | b |\n\n**{lang}**')
    daten['tickets'] = _e11_sammeln([dict(nr=8100 + i, titel=wert, zeit=f'2026-12-2{i}T12:00:00Z', marken=[wert],
        body=md, kommentare=[_e11_kommentar(f'B{i}', '2026-12-20T12:00:00Z', md[:499], wert)])
        for i in range(5)], ordner)
    return daten


def test_e11_fenster_sonderzeichen_lang_und_schmal(e11, tmp_path):
    """Beispiel 5: „Text, der wie Programmcode aussieht, steht als Text da“.

    Nächster: test_echte_glance_templates_escape_kommentare_und_fenster (heutige Form, ohne Blöcke und Breite);
    nur neu: Daten werden in den neuen Körpern Element, Sonderzeichen fallen weg, bei 400 px läuft ein Fenster über
    oder Text ist abgeschnitten. Grenze: Fixture-Daten, Edge.
    """
    daten = _e11_boese(e11, tmp_path)
    maengel, fehler = [], []
    with e11.mit(daten):
        dom = e11.dom()
        fenster = _e11_fenster(dom)
        kennungen = sorted(k for k in fenster if not k.startswith('m-h-'))
        assert len(kennungen) == 28, kennungen
        for ident in kennungen:
            f = fenster[ident]
            if f.select('script, img, iframe, i[onerror]'):
                maengel.append(f'{ident}: Daten wurden Element')
            boese = [a['href'] for a in f.select('a[href]')
                     if 'boese.test' in a['href'] or a['href'].startswith(('javascript', 'data:'))]
            if boese:
                maengel.append(f'{ident}: Link aus Daten-Text {boese}')
            if ident not in ('m-lf1', 'm-lf3') and E11_ZEICHEN not in _e11_text(f):
                maengel.append(f'{ident}: {E11_ZEICHEN!r} fällt weg')
            if ident.startswith('m-t'):
                rest = _dom(str(f))
                for weg in rest.select('.mdl-original, .mdl-head'):
                    weg.decompose()
                if not rest.select('h5') or E11_ZEICHEN not in ' '.join(x.get_text() for x in rest.select('p')):
                    maengel.append(f'{ident}: Sonderzeichen nicht im gegliederten Text')
        with _browser(viewport={'width': 400, 'height': 700}) as page:
            page.on('pageerror', lambda e: fehler.append(str(e)))
            _e11_seite(page, e11)
            for ident in kennungen:
                _e11_auf(page, ident, taste=False)
                mass = page.evaluate('''id => {
                    const f = document.getElementById(id), box = f.querySelector('.mdl-box');
                    f.querySelectorAll('details').forEach(d => d.open = true);
                    const gekappt = Array.from(box.querySelectorAll('*')).filter(n =>
                        !n.closest('summary') && n.textContent.trim() && n.scrollWidth > n.clientWidth + 1 &&
                        ['hidden', 'clip'].includes(getComputedStyle(n).overflowX)).map(n => n.className || n.tagName);
                    box.scrollTop = box.scrollHeight;
                    const ende = box.querySelector('.mdl-body').lastElementChild.getBoundingClientRect();
                    const r = box.getBoundingClientRect();
                    return {breit: box.scrollWidth, platz: box.clientWidth, links: r.left, rechts: r.right,
                            ende: ende.bottom, unten: r.bottom, gekappt};
                }''', ident)
                if mass['breit'] > mass['platz'] or mass['links'] < 0 or mass['rechts'] > 400:
                    maengel.append(f'{ident}: läuft bei 400 px über ({mass["breit"]} in {mass["platz"]})')
                if mass['gekappt'] or mass['ende'] > mass['unten'] + 1:
                    maengel.append(f'{ident}: Text abgeschnitten/nicht erreichbar {mass["gekappt"][:3]}')
                page.keyboard.press('Escape')
            assert page.evaluate('() => window.__xss') is None, 'Daten-Skript lief'
    assert not fehler, fehler
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


# Uhr und Neulade-Takt gesteuert, wie CDP_PROBE in test_cockpit_seite.py.
E11_UHR = '''window.__clock = performance.timeOrigin; Date.now = () => window.__clock; window.__takte = [];
const echt = window.setInterval;
window.setInterval = (fn, ms, ...a) => ms === 300000 ? (window.__takte.push(fn), ms) : echt(fn, ms, ...a);'''


def _e11_tab_ring(page, ident):
    """Tab ab Schließen einmal rundum und rückwärts: Fokus bleibt innen, jedes sichtbare summary kommt dran."""
    zaehlen = '''id => { const f = document.getElementById(id); return {
        innen: f.contains(document.activeElement), zu: document.activeElement.classList.contains('mdl-x'),
        nr: Array.from(f.querySelectorAll('summary')).indexOf(document.activeElement)}; }'''
    sichtbar = page.evaluate('''id => Array.from(document.getElementById(id).querySelectorAll('summary'))
        .flatMap((s, i) => s.checkVisibility() ? [i] : [])''', ident)
    gesehen, rund = set(), False
    for _ in range(40):
        page.keyboard.press('Tab')
        stand = page.evaluate(zaehlen, ident)
        if not stand['innen']:
            return f'{ident}: Tab verlässt das Fenster'
        gesehen.add(stand['nr'])
        if stand['zu']:
            rund = True
            break
    if not rund or set(sichtbar) - gesehen:
        return f'{ident}: Tab-Ring unvollständig (summary {sorted(set(sichtbar) - gesehen)} nie erreicht)'
    page.keyboard.press('Shift+Tab')
    if not page.evaluate(zaehlen, ident)['innen']:
        return f'{ident}: Umschalt+Tab verlässt das Fenster'
    page.keyboard.press('Tab')
    return None


def test_e11_fenster_bedienung_und_neuladen(e11):
    """Beispiel 15: „ändert das nur Deine Ansicht“: Öffnen, Aufklappen, Schließen, Neulade-Takt.

    Nächster: test_fenster_langtext_per_tastatur_erreichbar (nur Hook); nur neu: die neuen Aufklapper brechen den
    Tab-Ring oder sind per Tastatur nicht erreichbar, ein Takt schließt Fenster oder Aufklapper. Grenze: Edge.
    """
    from playwright.sync_api import expect

    dom = e11.dom()
    eine = {'Ticket': 'm-t8001', 'Ticket leer': 'm-t8004',
            'Routine': _e11_kennung(dom, 'r', 'Routine-Alfa'), 'Modell': _e11_kennung(dom, 'm', 'Modell-Adler'),
            'Graph': _e11_kennung(dom, 'g', 'W-Anker'), 'Hook': 'm-h-0',
            'Quarantäne': _e11_kennung(dom, 'q', 'tests/datei_1.py'),
            'lf0': 'm-lf0', 'lf1': 'm-lf1', 'lf3': 'm-lf3'}
    maengel, fehler = [], []
    with _browser() as page:
        page.on('pageerror', lambda e: fehler.append(str(e)))
        page.add_init_script(E11_UHR)
        _e11_seite(page, e11)
        assert page.locator('#m-t8001 summary').count() >= 7, (
            'm-t8001: je Kommentar ein Aufklapper und je Text ein Original-Aufklapper fehlen')
        for art, ident in eine.items():
            oeffner = _e11_auf(page, ident)
            fenster = page.locator('#' + ident)
            expect(fenster.locator('.mdl-x')).to_be_focused()
            maengel.append(_e11_tab_ring(page, ident))
            # Per Tastatur jedes sichtbare summary öffnen (auch die erst danach sichtbaren), dann erneut rundum.
            for _ in range(2):
                for kopf in fenster.locator('summary').all():
                    if kopf.is_visible() and kopf.evaluate('s => !s.parentElement.open'):
                        kopf.focus()
                        page.keyboard.press('Enter')
                        expect(kopf.locator('xpath=..')).to_have_attribute('open', '')
            fenster.locator('.mdl-x').focus()
            maengel.append(_e11_tab_ring(page, ident))
            page.keyboard.press('Escape')
            expect(fenster).not_to_be_visible()
            expect(oeffner).to_be_focused()
            oeffner.click()
            page.mouse.click(5, 5)  # Hintergrund
            expect(fenster).not_to_be_visible()
            expect(oeffner).to_be_focused()
        for art in ('Ticket', 'Routine'):
            _e11_seite(page, e11)
            geladen = page.evaluate('performance.timeOrigin')
            oeffner = _e11_auf(page, eine[art])
            fenster = page.locator('#' + eine[art])
            kopf = fenster.locator('summary')
            if art == 'Ticket':
                kopf.first.click()
                expect(kopf.first.locator('xpath=..')).to_have_attribute('open', '')
            offen = fenster.locator('details[open]').count()
            page.evaluate('() => { window.__clock = performance.timeOrigin + 11 * 60000; '
                          'window.__takte.forEach(f => f()); window.__takte.forEach(f => f()); }')
            assert page.evaluate('performance.timeOrigin') == geladen, f'{art}: offenes Fenster lädt neu'
            expect(fenster).to_be_visible()
            assert fenster.locator('details[open]').count() == offen
            with page.expect_navigation():
                fenster.locator('.mdl-x').click()
    maengel = [m for m in maengel if m]
    assert not fehler, fehler
    assert not maengel, maengel


# W14 E11b (Vertrag Nummern): Blöcke eines nummerierten Punkts tragen "nummer" (int, Zählung wie im Original);
# Folge-Absätze eines Punkts und Aufzählungs-Punkte tragen keine. Das Fenster zeigt genau diese Nummer
# (<li value=…> in <ol>), ein Folge-Absatz bekommt keine eigene sichtbare Nummer.
E11B_TEXT = ('1. Alpha\n   - Unterpunkt\n2. Bravo\n\n   Zweiter Absatz\n3. Charlie\n\nTrenner eins\n\n'
             '3. Delta\n4. Echo\n\nTrenner zwei\n\n1. Foxtrot\n   1. Golf\n   2. Hotel\n2. India')
E11B_KOMMENTAR = 'Vorweg\n\n5. Juliett\n\n   - dazwischen\n\n6. Kilo'
E11B_NUMMERN = {'Alpha': 1, 'Unterpunkt': None, 'Bravo': 2, 'Zweiter Absatz': None, 'Charlie': 3, 'Delta': 3,
                'Echo': 4, 'Foxtrot': 1, 'Golf': 1, 'Hotel': 2, 'India': 2, 'Juliett': 5, 'dazwischen': None,
                'Kilo': 6}
# Je Text: die Nummer, mit der er im Fenster sichtbar beginnt; null ohne eigene Nummer.
JS_E11B_NUMMERN = """([id, texte]) => {
    const f = document.getElementById(id);
    f.querySelectorAll('details').forEach(d => d.open = !d.classList.contains('mdl-original'));
    const wurzeln = Array.from(f.querySelectorAll('*')).filter(n =>
        !n.closest('.mdl-original, .mdl-vorschau, .mdl-head'));
    return Object.fromEntries(texte.map(text => {
        const treffer = wurzeln.filter(n => Array.from(n.childNodes).some(
            k => k.nodeType === 3 && k.textContent.trim() === text));
        if (treffer.length !== 1) return [text, `Treffer ${treffer.length}`];
        const li = treffer[0].closest('li:not([data-kid])');
        const liste = li && li.parentElement;
        if (!li || liste.tagName !== 'OL') return [text, null];
        // Folge-Absatz im selben Punkt: keine eigene Nummer.
        if (!li.textContent.trim().startsWith(text)) return [text, null];
        const stil = getComputedStyle(li);
        if (stil.display !== 'list-item' || stil.listStyleType === 'none') return [text, null];
        let zahl = liste.start;
        for (const k of liste.children) {
            if (k.tagName !== 'LI') continue;
            if (k.hasAttribute('value')) zahl = k.value;
            if (k === li) return [text, zahl];
            zahl += 1;
        }
    }));
}"""


def test_e11b_nummern_wie_im_original(e11, tmp_path):
    """Beispiel 14: „dann ist es gegliedert“: je Punkt die Nummer aus dem Original (E11b).

    Nächster: test_e11_ticket_fenster_gegliedert_und_zeit (nur „li vorhanden“);
    nur neu: Zählung beginnt neu oder bei 1, Folge-Absatz bekommt eine Nummer. Grenze: Fixture-Daten, Edge.
    """
    daten = _e11_sammeln([dict(nr=8200, titel='Nummern', zeit='2026-12-24T12:00:00Z', marken=[], body=E11B_TEXT,
        kommentare=[_e11_kommentar('N1', '2026-12-24T12:00:00Z', E11B_KOMMENTAR)])], tmp_path)
    ticket = daten['zuletzt'][0]
    maengel = []
    bloecke = [*ticket['text_bloecke'], *ticket['kommentare'][0]['text_bloecke']]
    for text, soll in E11B_NUMMERN.items():
        treffer = [b for b in bloecke if ''.join(x['text'] for x in b['teile']).strip() == text]
        ist = [b.get('nummer') for b in treffer]
        if ist != [soll]:
            maengel.append(f'Sammler {text!r}: nummer {ist} statt {soll}')
    with e11.mit({'tickets': daten}):
        e11.dom()
        with _browser() as page:
            _e11_seite(page, e11)
            _e11_auf(page, 'm-t8200')
            gezeigt = page.evaluate(JS_E11B_NUMMERN, ['m-t8200', list(E11B_NUMMERN)])
    maengel += [f'Fenster {t!r}: {gezeigt[t]!r} statt {n}' for t, n in E11B_NUMMERN.items() if gezeigt[t] != n]
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


E11D_TEXT = ('Muster **/*.py bleibt\n\nMuster **/.env bleibt\n\nMuster docs/** bleibt\n\n**offen am Anfang\n\n'
             '##Titel angeklebt\n\n'
             '3. ## Kopfpunkt\n\n   Folge nach Kopf\n4. ```\n   codepunkt\n   ```\n\n   Folge nach Code\n5. Schlusspunkt')
E11D_NUMMERN = {'Kopfpunkt': 3, 'Folge nach Kopf': None, 'codepunkt': 4, 'Folge nach Code': None, 'Schlusspunkt': 5}


def test_e11d_dateimuster_und_nummern_vor_titel_und_code(e11, tmp_path):
    """Beispiel 14: „dann ist es gegliedert“: Dateimuster bleiben ganz, jeder Punkt behält seine Nummer (E11d).

    Nächster: test_e11b_zeichen_im_text_und_in_adressen_bleiben (nur Muster im Wortinneren) und
    test_e11b_nummern_wie_im_original (nur Punkte mit Absatz am Anfang);
    nur neu: Muster am Wortanfang wird gekürzt; Punkt mit Überschrift/Code verliert die Nummer. Grenze: Fixture, Edge.
    """
    daten = _e11_sammeln([dict(nr=8300, titel='Muster', zeit='2026-12-24T12:00:00Z', marken=[], body=E11D_TEXT,
        kommentare=[_e11_kommentar('D1', '2026-12-24T12:00:00Z', 'Kurz')])], tmp_path)
    bloecke = daten['zuletzt'][0]['text_bloecke']
    texte = [''.join(x['text'] for x in b['teile']).strip() for b in bloecke]
    maengel = [f'Sammler: {soll!r} fehlt' for soll in ('Muster **/*.py bleibt', 'Muster **/.env bleibt',
               'Muster docs/** bleibt', 'offen am Anfang', 'Titel angeklebt') if soll not in texte]
    for text, soll in E11D_NUMMERN.items():
        ist = [b.get('nummer') for b, t in zip(bloecke, texte, strict=True) if t == text]
        if ist != [soll]:
            maengel.append(f'Sammler {text!r}: nummer {ist} statt {soll}')
    with e11.mit({'tickets': daten}):
        e11.dom()
        with _browser() as page:
            _e11_seite(page, e11)
            _e11_auf(page, 'm-t8300')
            gezeigt = page.evaluate(JS_E11B_NUMMERN, ['m-t8300', list(E11D_NUMMERN)])
    maengel += [f'Fenster {t!r}: {gezeigt[t]!r} statt {n}' for t, n in E11D_NUMMERN.items() if gezeigt[t] != n]
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


E11D_ZEILEN = ['Stand: gebaut', 'Test: rot', 'Offen: Landung']
# Je Behälter: Range-Rechteck jeder Zeile; die innersten Behälter, die alle drei Angaben tragen.
JS_E11D_ZEILEN = """([id, zeilen]) => {
    const f = document.getElementById(id);
    f.querySelectorAll('details').forEach(d => d.open = !d.classList.contains('mdl-original'));
    const alle = [...f.querySelectorAll('p, li, blockquote')].filter(e =>
        !e.closest('.mdl-original') && zeilen.every(z => e.textContent.includes(z)));
    return alle.filter(e => !alle.some(a => a !== e && e.contains(a))).map(e => {
        const knoten = [], lauf = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
        let n, text = '';
        while ((n = lauf.nextNode())) { knoten.push([n, text.length]); text += n.textContent; }
        const stelle = (p, ende) => {
            const [k, ab] = knoten.filter(([, ab]) => ende ? ab < p : ab <= p).at(-1);
            return [k, p - ab];
        };
        const rechtecke = zeilen.map(z => {
            const r = document.createRange(), p = text.indexOf(z);
            r.setStart(...stelle(p, false));
            r.setEnd(...stelle(p + z.length, true));
            const q = [...r.getClientRects()].filter(x => x.width > 0);
            return {oben: Math.min(...q.map(x => x.top)), unten: Math.max(...q.map(x => x.bottom)),
                    hoehe: q[0].height};
        });
        const art = e.closest('li[data-kid]') ? 'Kommentar'
            : {P: 'Absatz', LI: 'Listenpunkt', BLOCKQUOTE: 'Zitat'}[e.tagName];
        return {art, rechtecke, kasten: e.getBoundingClientRect().height};
    });
}"""


# Vorschau je Kommentar, zugeklappt: Kasten, Zeilenmaß und Lage zu Datum und Autor.
JS_E11D_VORSCHAU = """id => [...document.getElementById(id).querySelectorAll('li[data-kid]>details')].map(d => {
    d.open = false;
    const v = d.querySelector('.mdl-vorschau'), datum = d.querySelector('summary .cd');
    const r = document.createRange();
    r.selectNodeContents(datum);
    const zeile = r.getClientRects()[0], k = v.getBoundingClientRect(), stil = getComputedStyle(v);
    return {kennung: d.parentElement.dataset.kid, hoehe: k.height, zeilenhoehe: zeile.height,
            oben: k.top - zeile.top, abstand: k.left - zeile.right,
            gekuerzt: v.scrollWidth > v.clientWidth, ueber: stil.textOverflow, text: v.innerText.trim(),
            rechts: k.right - d.getBoundingClientRect().right};
})"""


# Aufklapp-Zeichen und Kopfhöhe je Kommentar, zugeklappt und aufgeklappt.
JS_E11D_ZEICHEN = """id => [...document.getElementById(id).querySelectorAll('li[data-kid]>details')].flatMap(d =>
    [false, true].map(offen => {
        d.open = offen;
        const kopf = d.querySelector(':scope>summary'), datum = kopf.querySelector('.cd');
        const stil = getComputedStyle(kopf), vor = getComputedStyle(kopf, '::before');
        const r = document.createRange();
        r.selectNodeContents(datum);
        const platz = datum.getBoundingClientRect().left - kopf.getBoundingClientRect().left
            - parseFloat(stil.paddingLeft);
        const breite = vor.width === 'auto' ? platz : parseFloat(vor.width);
        return {kennung: d.parentElement.dataset.kid, offen, zeichen: vor.content.replaceAll('"', ''),
                breite, platz, natives: stil.display === 'list-item' && stil.listStyleType !== 'none',
                hoehe: kopf.getBoundingClientRect().height, zeilenhoehe: r.getClientRects()[0].height};
    }))"""


def test_e11d_zeilenumbrueche_im_fenster_sichtbar(e11, tmp_path):
    """Beispiel 14: „dann ist es gegliedert“: Zeilenumbrüche aus dem Ticket-Text bleiben Zeilen (E11d).

    Nächster: test_e11_ticket_fenster_gegliedert_und_zeit (nur Block-Elemente);
    nur neu: drei Angaben laufen in eine Zeile oder bekommen Leerzeilen dazwischen; die Vorschau wird mehrzeilig.
    Grenze: Fixture-Text, Edge.
    """
    # E11d Runde 2, Vertrag geändert: die Vorschau ist wieder eine Zeile mit „…“; Umbrüche gelten aufgeklappt.
    absatz = 'Stand: gebaut\nTest: rot  \nOffen: Landung'
    body = (absatz + '\n\n- Stand: gebaut\n  Test: rot\\\n  Offen: Landung\n\n'
            '> Stand: gebaut\n> Test: rot\n> Offen: Landung')
    daten = _e11_sammeln([dict(nr=8301, titel='Zeilen', zeit='2026-12-24T12:00:00Z', marken=[], body=body,
        kommentare=[_e11_kommentar('D2', '2026-12-24T12:00:00Z', absatz),
                    _e11_kommentar('D3', '2026-12-23T12:00:00Z', 'Stand: lang\n' + 'Vorschau ' * 40)])], tmp_path)
    vorschau, zeichen = {}, {}
    with e11.mit({'tickets': daten}):
        e11.dom()
        with _browser() as page:
            _e11_seite(page, e11)
            _e11_auf(page, 'm-t8301')
            for breite in (1600, 400):
                page.set_viewport_size({'width': breite, 'height': 900})
                zeichen[breite] = page.evaluate(JS_E11D_ZEICHEN, 'm-t8301')
                vorschau[breite] = page.evaluate(JS_E11D_VORSCHAU, 'm-t8301')
            page.set_viewport_size({'width': 1600, 'height': 900})
            gezeigt = page.evaluate(JS_E11D_ZEILEN, ['m-t8301', E11D_ZEILEN])
    arten = sorted(g['art'] for g in gezeigt)
    assert arten == ['Absatz', 'Kommentar', 'Listenpunkt', 'Zitat'], f'Testaufbau: {arten}'
    maengel = []
    for breite, koepfe in zeichen.items():
        assert len(koepfe) == 4, f'Testaufbau: {koepfe}'
        for k in koepfe:
            ort = f'Kopf {k["kennung"]} {breite}px {"auf" if k["offen"] else "zu"}geklappt'
            soll = '▾' if k['offen'] else '▸'
            eigen = k['zeichen'] == soll and k['breite'] > 0 and k['platz'] > 0
            if not (eigen or k['natives']):
                maengel.append(f'{ort}: kein Aufklapp-Zeichen vor dem Datum (::before {k["zeichen"]!r})')
            if k['hoehe'] >= 1.8 * k['zeilenhoehe']:
                maengel.append(f'{ort}: Kopf nicht eine Zeile ({k["hoehe"]:.0f} px)')
    for breite, eintraege in vorschau.items():
        assert [v['kennung'] for v in eintraege] == ['D2', 'D3'], f'Testaufbau: {eintraege}'
        for v in eintraege:
            ort = f'Vorschau {v["kennung"]} {breite}px'
            if v['hoehe'] >= 1.8 * v['zeilenhoehe']:
                maengel.append(f'{ort}: nicht eine Zeile ({v["hoehe"]:.0f} px)')
            if abs(v['oben']) > v['zeilenhoehe'] / 2 or v['abstand'] < -.5:
                maengel.append(f'{ort}: nicht in der Zeile von Datum und Autor ({v["oben"]:.0f} px tiefer)')
            if v['rechts'] > .5:
                maengel.append(f'{ort}: ragt rechts heraus')
        kurz, lang = eintraege
        if ' '.join(kurz['text'].split(' ')) != kurz['text'] or '\n' in kurz['text']:
            maengel.append(f'Vorschau D2 {breite}px: Umbruch statt Leerzeichen {kurz["text"]!r}')
        if not lang['gekuerzt'] or lang['ueber'] != 'ellipsis':
            maengel.append(f'Vorschau D3 {breite}px: langer Text nicht mit „…“ gekürzt')
    for g in gezeigt:
        r = g['rechtecke']
        for i in (1, 2):
            abstand, hoehe = r[i]['oben'] - r[i - 1]['oben'], r[i]['hoehe']
            if r[i]['oben'] < r[i - 1]['unten'] - 2:
                maengel.append(f'{g["art"]}: {E11D_ZEILEN[i]!r} nicht auf eigener Zeile')
            elif abstand >= 1.8 * hoehe:
                maengel.append(f'{g["art"]}: Leerzeile vor {E11D_ZEILEN[i]!r} ({abstand:.0f} px)')
        if g['kasten'] is not None and g['kasten'] >= 4.5 * r[0]['hoehe']:
            maengel.append(f'{g["art"]}: zusätzliche Leerzeile im Kasten ({g["kasten"]:.0f} px)')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


JS_E11D_MARKEN = """() => {
    const kasten = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
    const liste = document.querySelector('.detail-liste.dl-klartext');
    const kopf = document.querySelector('.dl-spalten');
    return {
        kopf: kopf ? [...kopf.children].filter(e => e.getClientRects().length).map(e => kasten(e)[0]) : [],
        eintraege: [...liste.querySelectorAll('.dl-eintrag>summary')].map(s => {
            const marke = s.querySelector('.dl-marke');
            const teile = [...s.children].filter(e => e !== marke && e.getClientRects().length);
            let text = null;
            if (marke) {
                const r = document.createRange();
                r.selectNodeContents(marke);
                const q = [...r.getClientRects()];
                text = [Math.min(...q.map(x => x.left)), Math.min(...q.map(x => x.top)),
                        Math.max(...q.map(x => x.right)), Math.max(...q.map(x => x.bottom))];
            }
            return {zeile: kasten(s), marke: marke && kasten(marke), text,
                    teile: Object.fromEntries(teile.map(e => [e.classList[0], kasten(e)]))};
        })};
}"""


def test_e11d_wartende_marke_in_der_zeile(e2):
    """Beispiel 6: „dann steht wieder Rohtext mit der Marke „Kurzfassung veraltet““, lesbar in der Zeile (E11d).

    Nächster: test_schmale_klartext_liste_ohne_alter_bleibt_lesbar (ohne Marke, ohne Altersspalte);
    nur neu: die Marke rutscht in die Alter-Spalte, überdeckt etwas oder verschiebt die Spalten. Grenze: Fixture, Edge.
    """
    maengel, fehler = [], []
    with _e4_daten(e2):
        daten = json.loads((e2.ziel / 'assets/daten/wartende.json').read_bytes())['daten']
        for i, aktuell in ((0, False), (1, True), (2, False)):
            daten['eintraege'][i].update(kurz_text=f'Kurzsatz {i}', kurz_aktuell=aktuell)
        for slug in E4_WARTENDE:
            _e7_nachschreiben(e2, daten, slug, quelle='wartende')
        for breite in (1600, 800, 400):
            with _browser(viewport={'width': breite, 'height': 900}) as page:
                for slug in E4_WARTENDE:
                    _e4_oeffnen(page, e2, slug, fehler)
                    g = page.evaluate(JS_E11D_MARKEN)
                    ort = f'{slug} {breite}px'
                    marken = [e for e in g['eintraege'] if e['marke']]
                    assert len(marken) == 2 and len(g['eintraege']) == 5, f'Testaufbau {ort}: {len(marken)} Marken'
                    for e in marken:
                        links, oben, rechts, unten = e['text']
                        if links < e['teile']['dl-alter'][2] - .5:
                            maengel.append(f'{ort}: Marke in der Alter-Spalte (links {links:.0f} px)')
                        za, m = e['zeile'], e['marke']
                        if rechts > min(za[2], m[2]) + .5 or oben < za[1] - .5 or unten > za[3] + .5:
                            maengel.append(f'{ort}: Marke nicht vollständig in der Zeile')
                        for name, (a, o, r, u) in e['teile'].items():
                            if min(r, m[2]) - max(a, m[0]) > .5 and min(u, m[3]) - max(o, m[1]) > .5:
                                maengel.append(f'{ort}: Marke überdeckt {name}')
                    spalten = {}
                    for e in g['eintraege']:
                        for name, k in e['teile'].items():
                            spalten.setdefault(name, []).append((round(k[0]), round(k[2])))
                    for name, werte in spalten.items():
                        if len(set(werte)) > 1:
                            maengel.append(f'{ort}: Spaltenkanten {name} verschieden {sorted(set(werte))}')
                    links_alle = [k[0] for e in g['eintraege'] for k in e['teile'].values()]
                    maengel += [f'{ort}: Kopfzeile bei {x:.0f} px ohne passende Spalte' for x in g['kopf']
                                if all(abs(x - y) > 1 for y in links_alle)]
    maengel = list(dict.fromkeys(maengel))
    assert not fehler, fehler
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


E11D_R2_TEXT = (
    '- ```\n  code eins\n  ```\n\n  Folge Code\n- ## Kopf zwei\n\n  Folge Kopf\n'
    '- | T | U |\n  |---|---|\n  | a | b |\n\n  Folge Punkt-Tabelle\n- Schlichter Punkt\n\n'
    'Trenner\n\n'
    '7. | V | W |\n   |---|---|\n   | c | d |\n\n   Folge Nummer-Tabelle\n8. Weiter\n\n'
    '**„Wort bleibt\n\n**(siehe oben\n\n**"Gerade so\n\n***offen dreifach\n\n'
    'Muster **/*.py hier\n\nMuster **/.env hier\n\nMuster docs/** hier')
E11D_R2_PUNKTE = ('Folge Code', 'Folge Kopf', 'Folge Punkt-Tabelle', 'Schlichter Punkt')
E11D_R2_NUMMERN = {'V | W': 7, 'c | d': None, 'Folge Nummer-Tabelle': None, 'Weiter': 8}
# Je Text: Listenart des Punkts und, wenn er dessen Anfang ist, die gezeigte Nummer.
JS_E11D_LISTEN = """([id, texte]) => {
    const alle = [...document.getElementById(id).querySelectorAll('p, li, h5, pre')]
        .filter(e => !e.closest('.mdl-original, .mdl-vorschau, li[data-kid]'));
    return Object.fromEntries(texte.map(text => {
        const treffer = alle.filter(e => e.textContent.trim() === text);
        const innen = treffer.find(e => !treffer.some(a => a !== e && e.contains(a)));
        if (!innen) return [text, 'fehlt'];
        const li = innen.closest('li'), liste = li && li.parentElement;
        if (!li) return [text, {art: null, nummer: null}];
        let zahl = liste.tagName === 'OL' ? liste.start - 1 : null;
        if (zahl !== null) for (const x of liste.children) {
            zahl = x.hasAttribute('value') ? x.value : zahl + 1;
            if (x === li) break;
        }
        const zeichen = getComputedStyle(li).listStyleType !== 'none';
        return [text, {art: zeichen ? liste.tagName : null,
                       nummer: li.textContent.trim().startsWith(text) ? zahl : null}];
    }));
}"""


def test_e11d_r2_marken_punkte_und_laufzeit(e11, tmp_path):
    """Beispiel 14: „dann ist es gegliedert“: Zeichen, Nummern und Marken stimmen, auch bei langem Text (E11d R2).

    Nächster: test_e11d_dateimuster_und_nummern_vor_titel_und_code (nur Nummern vor Titel/Code und `**`+Buchstabe);
    nur neu: Aufzählungszeichen weg, Nummer hinter der Tabelle, `**„`/`***` roh, quadratische Laufzeit.
    Grenze: Fixture-Text, Edge; die Laufzeit als Verhältnis auf diesem Rechner.
    """
    daten = _e11_sammeln([dict(nr=8302, titel='Punkte', zeit='2026-12-24T12:00:00Z', marken=[], body=E11D_R2_TEXT,
        kommentare=[_e11_kommentar('D4', '2026-12-24T12:00:00Z', 'Kurz')])], tmp_path)
    bloecke = daten['zuletzt'][0]['text_bloecke']
    texte = [''.join(x['text'] for x in b['teile']).strip() for b in bloecke]
    maengel = []
    for text in E11D_R2_PUNKTE:
        ist = [b['art'] for b, t in zip(bloecke, texte, strict=True) if t == text]
        if ist != ['punkt']:
            maengel.append(f'Sammler {text!r}: Art {ist} statt punkt')
    for text, soll in E11D_R2_NUMMERN.items():
        ist = [b.get('nummer') for b, t in zip(bloecke, texte, strict=True) if t == text]
        if ist != [soll]:
            maengel.append(f'Sammler {text!r}: nummer {ist} statt {soll}')
    for soll in ('„Wort bleibt', '(siehe oben', '"Gerade so', 'offen dreifach', 'Muster **/*.py hier',
                 'Muster **/.env hier', 'Muster docs/** hier'):
        if soll not in texte:
            maengel.append(f'Sammler: {soll!r} fehlt')
    with e11.mit({'tickets': daten}):
        e11.dom()
        with _browser() as page:
            _e11_seite(page, e11)
            _e11_auf(page, 'm-t8302')
            gezeigt = page.evaluate(JS_E11D_LISTEN, ['m-t8302', [*E11D_R2_PUNKTE, *E11D_R2_NUMMERN]])
    for text in E11D_R2_PUNKTE:
        if not isinstance(gezeigt[text], dict) or gezeigt[text]['art'] != 'UL':
            maengel.append(f'Fenster {text!r}: ohne Aufzählungszeichen {gezeigt[text]}')
    for text, soll in E11D_R2_NUMMERN.items():
        ist = gezeigt[text]['nummer'] if isinstance(gezeigt[text], dict) else gezeigt[text]
        if ist != soll:
            maengel.append(f'Fenster {text!r}: {ist} statt {soll}')

    from markdown_it import MarkdownIt
    markdown = MarkdownIt('commonmark', {'html': False}).enable('table')

    def dauer(vielfach):
        text, zeiten = 'a*b*' * vielfach, []
        for _ in range(3):
            start = time.perf_counter()
            cq._ticket_bloecke(text, markdown)
            zeiten.append(time.perf_counter() - start)
        return min(zeiten)

    klein, gross = dauer(1000), dauer(4000)
    if gross > 8 * klein:
        maengel.append(f'Laufzeit: vierfacher Text braucht {gross / klein:.1f}-fache Zeit ({klein:.3f}/{gross:.3f} s)')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


# Sichtbare Hinweise: je Fundstelle der Text samt Gruppenkopf bzw. Umgebung ohne zweiten Hinweis.
JS_E11D_HINWEISE = r"""() => {
    const muster = /(\d+) ältere Einträge im Verlauf, hier nicht gezeigt/;
    const teil = document.querySelector('.detail-liste').closest('.widget-content');
    const sicht = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const treffer = [...teil.querySelectorAll('*')].filter(e => muster.test(e.textContent)
        && ![...e.children].some(k => muster.test(k.textContent)) && sicht(e));
    return treffer.map(e => {
        const gruppe = e.closest('details.dl-gruppe');
        let umfeld = e;
        while (!gruppe && umfeld.parentElement !== teil && !umfeld.parentElement.querySelector('.dl-eintrag')
               && umfeld.parentElement.textContent.split('ältere Einträge').length === 2)
            umfeld = umfeld.parentElement;
        const kopf = gruppe ? gruppe.querySelector(':scope>summary').textContent + ' ' : '';
        return [Number(muster.exec(e.textContent)[1]), kopf + umfeld.textContent];
    });
}"""


def test_e11d_r2_mutation_hinweis_in_jeder_ansicht(e2):
    """Beispiel 15: „dann ändert das nur Deine Ansicht“: der Hinweis auf ältere Einträge bleibt immer (E11d R2).

    Nächster: test_e8_te_mut_gruppen_je_ziel_und_striche (nur Ausgangsansicht, ohne Bedienung);
    nur neu: der Hinweis verschwindet in „alle nach Alter“ oder mit der Gruppe bei der Suche, oder steht doppelt.
    Grenze: Fixture-Daten, Edge.
    """
    ziele = _e8_mut()['ziele']
    daten = _e8_mut_daten([(ziele[0]['ziel'], 2, ziele[0]['eintraege']), (ziele[1]['ziel'], 5, ziele[1]['eintraege'])])
    soll = {2: 'schrumpf_pruefung', 5: 'welle_merge_schmal'}
    maengel = []
    with _e8_daten(e2, mutation_trend=daten), _e8_offen(e2, E8_MUT) as page:
        def pruefen(ansicht):
            gefunden = page.evaluate(JS_E11D_HINWEISE)
            for zahl, ziel in soll.items():
                umfelder = [u for n, u in gefunden if n == zahl]
                if len(umfelder) != 1:
                    maengel.append(f'{ansicht}: Hinweis {ziel} {len(umfelder)}-mal sichtbar')
                elif ziel not in umfelder[0]:
                    maengel.append(f'{ansicht}: Hinweis {zahl} ohne Zielnamen {ziel}')

        for ansicht, wort in (('ticket', 'nach Ziel'), ('alter', 'alle nach Alter'), ('ticket', 'zurück nach Ziel')):
            page.click(f'button.dl-ansicht[data-ansicht="{ansicht}"]')
            for suche in ('', 'welle_merge', 'gibt-es-nicht', ''):
                page.fill('input[type=search]', suche)
                pruefen(f'{wort}, Suche {suche!r}')
    maengel = list(dict.fromkeys(maengel))
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


# ---------------------------------------------------------------- W14 E11c (Foto-Bogen für E12)

E11C_BASIS = '12308b2dcf'  # Stand, dem die Kosten-Listen wieder gleichen sollen
e5b_seite, e5b_quellen, e5b_limits = bestand.e5b_seite, bestand.e5b_quellen, bestand.e5b_limits
JS_E11C_SPALTEN = """() => [...document.querySelectorAll('.detail-liste.dl-rk .dl-eintrag>summary')].map(s => {
    const c = getComputedStyle(s); return `${c.gridTemplateColumns} | gap ${c.gap}`; })"""
# Textbreite je Textknoten per Range (ohne Rand-Leerraum), gekappt an Vorfahren mit overflow != visible.
JS_E11C_MELDUNGEN = """() => [...document.querySelectorAll('.rm-meldung>summary')].map(s => {
    const art = s.querySelector('.rm-art'), k = s.querySelector('.rm-kurz').getBoundingClientRect();
    const lauf = document.createTreeWalker(art, NodeFilter.SHOW_TEXT), teile = [];
    const oben = [], vorschau = s.querySelector('.rm-kurz'), alles = document.createRange();
    alles.selectNodeContents(vorschau);
    const zeilen = [...alles.getClientRects()];
    let n, gekappt = false;
    while ((n = lauf.nextNode())) {
        const roh = n.textContent;
        if (!roh.trim()) continue;
        const r = document.createRange();
        r.setStart(n, roh.length - roh.trimStart().length);
        r.setEnd(n, roh.trimEnd().length);
        for (const q of r.getClientRects()) {
            let links = q.left, rechts = q.right;
            for (let e = n.parentElement; e && e !== s; e = e.parentElement) {
                if (getComputedStyle(e).overflowX === 'visible') continue;
                const b = e.getBoundingClientRect();
                if (links < b.left - .5 || rechts > b.right + .5) gekappt = true;
                links = Math.max(links, b.left);
                rechts = Math.min(rechts, b.right);
            }
            teile.push([links, q.top, rechts, q.bottom]);
            if (!n.parentElement.closest('[aria-hidden]')) oben.push(q.top);
        }
    }
    return {titel: [art, ...art.querySelectorAll('[title]')].map(e => e.getAttribute('title')).filter(Boolean),
            wort: art.textContent.trim(), teile, kurz: [k.left, k.top, k.right, k.bottom], gekappt, oben,
            kurz_oben: zeilen.map(q => q.top), zeilenhoehe: zeilen.length ? zeilen[0].height : 0};
})"""


@pytest.fixture
def e11c_alt(tmp_path):
    """Vorlage im Vergleichsstand; muss vor e5b_seite stehen, das subprocess.run ersetzt."""
    _ohne_glance_aussetzen()  # vor git show: einem frischen Klon fehlen die alten Stände.
    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(bestand.VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{E11C_BASIS}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    return alt


def test_e11c_kosten_listen_behalten_ihre_spalten(e11c_alt, e5b_seite, tmp_path):
    """Beispiel 18: die Listen dl-rk auf den acht Seiten rk_*/ke_* sind bei 1600 und 400 px wie im Stand 12308b2dcf.

    Nächster: test_e6_acht_seiten_mit_kopf_und_nachbarn (nur Markup, kein Layout);
    nur neu: eine spätere Listen-Regel überschreibt das Raster der Kosten-Listen. Grenze: Fixture-Daten, Edge.
    """
    slugs = [p['slug'] for p in bestand.config_lesen()['pages']
             if re.fullmatch(r'(rk|ke)_\w+-detail', p.get('slug', ''))]
    assert len(slugs) == 8, slugs
    e5b_seite()
    huelle = bestand._e6_langfuse(e5b_seite, tmp_path)
    mit_liste, ohne_liste = [], []
    for slug in slugs:
        ident = slug.removesuffix('-detail')
        lf = ident in ('ke_nein', 'ke_merge', 'ke_runden')
        dom = bestand._e6_lf_seite(e5b_seite, ident, huelle) if lf else e5b_seite.seite(ident)
        (mit_liste if dom.select('.detail-liste.dl-rk .dl-eintrag>summary') else ohne_liste).append(slug)
    assert not ohne_liste, f'Seiten ohne Liste dl-rk mit Einträgen, nicht vergleichbar: {ohne_liste}'

    maengel = []
    with _vorlage(e11c_alt), bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e5b_seite.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)
        with _browser() as page:
            for breite in (1600, 400):
                page.set_viewport_size({'width': breite, 'height': 1000})
                for slug in mit_liste:
                    spalten = []
                    for url in (alt_url, e5b_seite.url):
                        page.goto(f'{url}/{slug}')
                        page.wait_for_selector('.detail-liste.dl-rk .dl-eintrag>summary', state='attached')
                        spalten.append(page.evaluate(JS_E11C_SPALTEN))
                    soll, ist = spalten
                    if soll != ist:
                        maengel.append(f'{slug} {breite}px: {sorted(set(ist))} statt {sorted(set(soll))}'
                                       f' ({len(ist)}/{len(soll)} Einträge)')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


def test_e11c_meldungen_woerter_ohne_ueberdeckung(e2):
    """Beispiel 10: die Zustandswörter auf ro_meld sind deutsch und überdecken den Text daneben nicht.

    Nächster: test_ro_meld_nicht_fall_meldungen_bleiben_immer (nur Vorhandensein der Meldungen);
    nur neu: Rohwert statt Wort, oder das Wort läuft aus seiner Spalte in den Text. Grenze: Fixture-Daten, Edge.
    """
    lang = 'unbekannteslangeszustandswortohnejedetrennstelle'
    woerter = {'fehler': 'Fehler', 'eingeschraenkt': 'Eingeschränkt', 'kein_ergebnis': 'Kein Ergebnis'}
    langtext = 'Sonderfall mit sehr langem Text · ' + 'Die Vorschau darf nur eine Zeile zeigen. ' * 12 + 'Ende'
    daten = _e7_routinen()
    maengel = []
    with _e7_daten(e2, daten), _browser() as page:
        # Das Schema kennt nur fünf Arten; die unbekannte steht deshalb ohne Schema-Prüfung in der Datei.
        pfad = e2.ziel / 'assets/daten/routinen.json'
        huelle = json.loads(pfad.read_bytes())
        huelle['daten']['handlungsbedarf'] += [
            {'art': lang, 'text': 'pakete · Sonderfall · Text neben dem langen Wort'},
            {'art': 'eingeschraenkt', 'text': 'pakete · ' + langtext}]
        texte = [h['text'] for h in huelle['daten']['handlungsbedarf'] if h['art'] != 'fall']
        huelle['erzeugt_um'] = bestand.datetime.now(bestand.timezone.utc).isoformat()
        bestand.ce.json_schreiben(pfad, huelle)
        bestand.warte_auf(_mit_stand(e2.url, E7_MELD, huelle['erzeugt_um']), 'E11c: Seite ohne neuen Stand')
        for breite in (400, 1600):
            page.set_viewport_size({'width': breite, 'height': 1000})
            page.goto(f'{e2.url}/{E7_MELD}')
            page.wait_for_selector('.rm-meldung>summary')
            gesehen = set()
            for m in page.evaluate(JS_E11C_MELDUNGEN):
                roh = next((t.removeprefix('Original: ') for t in m['titel'] if t.startswith('Original: ')), None)
                gesehen.add(roh)
                fall = f'{breite}px {roh or m["wort"]}'
                if roh in woerter and m['wort'] != woerter[roh]:
                    maengel.append(f'{fall}: Wort {m["wort"]!r} statt {woerter[roh]!r}')
                if roh in woerter and m['gekappt']:
                    maengel.append(f'{fall}: Wort abgeschnitten')
                links, oben, rechts, unten = m['kurz']
                if not m['teile'] or rechts <= links:
                    maengel.append(f'{fall}: Wort oder Text daneben ohne Breite {m["teile"]} {m["kurz"]}')
                weit = max((min(r, rechts) - max(a, links) for a, o, r, u in m['teile']
                            if min(u, unten) - max(o, oben) > .5), default=0)
                if weit > .5:
                    maengel.append(f'{fall}: Wort überdeckt den Text daneben um {weit:.0f} px')
                if roh in woerter and (not m['oben'] or max(m['oben']) - min(m['oben']) > 2):
                    maengel.append(f'{fall}: Wort nicht in einer Zeile')
                einzeilig = m['kurz_oben'] and max(m['kurz_oben']) - min(m['kurz_oben']) <= 2
                if not einzeilig or unten - oben >= 2 * m['zeilenhoehe']:
                    maengel.append(f'{fall}: Vorschau nicht eine Zeile hoch ({unten - oben:.0f} px)')
            fehlt = {*woerter, lang} - gesehen
            if fehlt:
                maengel.append(f'{breite}px: ohne Tooltip „Original: …“: {sorted(fehlt)}')
            eintraege = page.locator('.rm-meldung')
            assert eintraege.count() == len(texte), 'Aufbau: Meldungen fehlen'
            for i, text in enumerate(texte):
                eintrag = eintraege.nth(i)
                eintrag.locator('summary').click()
                voll = eintrag.locator(':scope>p')
                voll.wait_for()
                ganz = voll.evaluate("""p => p.scrollWidth <= p.clientWidth + 1 && p.scrollHeight <= p.clientHeight + 1
                    && p.getBoundingClientRect().right <= innerWidth + 1""")
                if voll.text_content() != text or not ganz:
                    maengel.append(f'{breite}px Meldung {i}: Volltext nach dem Aufklappen nicht vollständig')
                eintrag.locator('summary').click()
    maengel = list(dict.fromkeys(maengel))
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


# ---------------------------------------------------------------------------
# W14 E13 (letzte Runde nach der Abnahme). Vorher-Stand der entfallenen Seiten: E13_VORHER.
E13_VORHER = '9460478951'
E13_WEG = {'w_kpi': 'w_tab', 'h_kpi': 'hg_tab', 'wv_kpi': 'wv_tab', 'hp_kpi': 'hz_prot'}
E13_TITEL = {'w_tab': 'Wartende Tickets', 'hg_tab': 'Handgriffe', 'wv_tab': 'Wiedervorlagen',
             'hz_prot': 'Halte-Protokolle'}


def _e13_inhalt(html):
    """Was eine Detailseite zeigt, ohne Navigation, Seitentitel, Bedienung und Uhrzeit-Zeilen."""
    dom = _dom(html)
    for weg in dom.select('.dk-navigation, .detail-kopf h1, .ph h2, .dk-stand, .kopfstand, .ks-alter, '
                          '.dl-bedienung, script, style'):
        weg.decompose()
    texte = {' '.join(t.split()) for t in dom.stripped_strings}
    ziele = {a['href'] for a in dom.select('a[href]')}
    titel = {' '.join(n['title'].split()) for n in dom.select('[title]')}
    zahlen = [_glatt(k) for k in dom.select('.dk-kennzahl')]
    return _glatt(dom), texte, ziele, titel, zahlen


def _e13_nur_alt(alt, neu):
    text, texte, ziele, titel, zahlen = alt
    ganz, _, neue_ziele, neue_titel, neue_zahlen = neu
    assert len(texte) > 20, f'Testaufbau: Vorher-Seite fast leer {sorted(texte)}'
    return ([f'Text {t!r}' for t in sorted(texte) if t not in ganz]
            + [f'Link {z}' for z in sorted(ziele - neue_ziele)]
            + [f'Tooltip {t!r}' for t in sorted(titel - neue_titel)]
            + [f'Kennzahl {k!r}' for k in zahlen if k not in neue_zahlen])


def _e13_interne_ziele(dom):
    """Seitenkennung je Link innerhalb des Cockpits (Anker, Dateien und fremde Adressen zählen nicht)."""
    return {a['href'].split('#')[0].split('?')[0].strip('/') for a in dom.select('a[href^="/"]')
            if not a['href'].startswith(('//', '/assets/'))}


def test_e13_je_seitenpaar_eine_seite(e2, tmp_path):
    """Beispiel 16 (E13 Punkt 1): „dann sieht sie aus wie am 2026-12-20“; je Seitenpaar eine Seite, nichts geht verloren.

    Nächster: test_alle_detailseiten_vollstaendig (Zahlen je vorhandener Seite); nur neu: eine entfallene Seite lebt
    weiter, ein Link zeigt ins Leere, ein Titel bleibt alt oder ein Inhalt der entfallenen Seite verschwindet.
    Grenze: Fixture-Daten; ob der Wert beim richtigen Wort steht, prüfen die Seiten-Tests.
    """
    slugs = _alle_slugs()
    assert not {f'{a}-detail' for a in E13_WEG} & set(slugs), 'entfallene Seiten stehen noch in der Konfiguration'
    assert len(slugs) == 42, f'{len(slugs)} statt 42 Detailseiten'
    alle_seiten = {p.get('slug') for p in bestand.config_lesen()['pages']} | {'', 'uebersicht', 'mein-dashboard'}
    maengel = []
    for alt_id in E13_WEG:
        try:
            bestand.http(f'{e2.url}/api/pages/{alt_id}-detail/content/')
            maengel.append(f'{alt_id}-detail: alte Adresse liefert noch eine Seite')
        except urllib.error.HTTPError as fehler:
            assert fehler.code == 404, f'{alt_id}-detail: HTTP {fehler.code}'

    alt = tmp_path / 'alt-vorlage'
    shutil.copytree(ECHTE_VORLAGE, alt)
    for pfad in ('glance.yml', 'assets/cockpit.css', 'assets/cockpit.js'):
        inhalt = subprocess.run(['git', 'show', f'{E13_VORHER}:tools/cockpit/{pfad}'], cwd=bestand.ROOT,
            capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout
        (alt / pfad).write_bytes(inhalt)
    with _e4_daten(e2) as e4_stand, _e5_daten(e2) as e5_stand, _vorlage(alt), \
            bestand.glance_starten(tmp_path / 'alt-lauf', False) as (alt_url, alt_ziel):
        for p in (e2.ziel / 'assets/daten').glob('*.json'):
            shutil.copyfile(p, alt_ziel / 'assets/daten' / p.name)

        # Links: Startseite, „Mein Dashboard“ und jede Detailseite.
        seiten = {s: _e4_dom(e2, s) for s in ('uebersicht', 'mein-dashboard', *slugs)}
        for slug, dom in seiten.items():
            tot = _e13_interne_ziele(dom) - alle_seiten
            if tot:
                maengel.append(f'{slug}: Links auf fehlende Seiten {sorted(tot)}')

        # Kacheln: die vier Kennzahlen bleiben, führen auf die bleibende Seite, Kachel-Titel unverändert.
        start_alt = _dom(bestand.warte_auf(lambda: bestand.http(alt_url + '/api/pages/uebersicht/content/'),
                                           'E13: Vorher-Startseite fehlt'))
        for slug in ('uebersicht', 'mein-dashboard'):
            for weg, bleibt in E13_WEG.items():
                kachel = seiten[slug].select_one(f'#p-{weg}')
                if kachel is None:
                    maengel.append(f'{slug}: Kachel {weg} fehlt')
                    continue
                ziele = {z for z in _e13_interne_ziele(kachel) if z.endswith('-detail')}
                if ziele != {f'{bleibt}-detail'}:
                    maengel.append(f'{slug}/{weg}: Kachel führt auf {sorted(ziele)} statt {bleibt}-detail')
                for teil in (weg, bleibt):
                    ist, soll = (_glatt(d.select_one(f'#p-{teil} h2')) for d in (seiten[slug], start_alt))
                    if ist != soll:
                        maengel.append(f'{slug}/{teil}: Kachel-Titel {ist!r} statt {soll!r}')

        # Titel in Kopf, Nachbarseiten und Menü.
        for slug in slugs:
            dom = seiten[slug]
            for bleibt, titel in E13_TITEL.items():
                ziel = f'/{bleibt}-detail'
                menue = [_glatt(a) for a in dom.select(f'details.alle-seiten a[href="{ziel}"]')]
                if menue != [titel]:
                    maengel.append(f'{slug}: Menü nennt {bleibt} {menue} statt {titel!r}')
                nachbar = [_glatt(a) for a in dom.select(f'nav.dk-nachbarn a[href="{ziel}"]')]
                if any(n != titel for n in nachbar):
                    maengel.append(f'{slug}: Nachbarseite {bleibt} heißt {nachbar} statt {titel!r}')
                if slug == f'{bleibt}-detail':
                    kopf = [_glatt(n) for n in (*dom.select('.detail-kopf h1'), dom.select_one(f'#p-{bleibt} .ph h2'))]
                    if set(kopf) != {titel}:
                        maengel.append(f'{slug}: Kopf heißt {kopf} statt {titel!r}')

        # Inhalt: was auf der entfallenen oder der bleibenden Seite stand, steht auf der bleibenden.
        for weg, bleibt in E13_WEG.items():
            stand = e4_stand if weg in ('w_kpi', 'wv_kpi') else e5_stand
            neu = _e13_inhalt(bestand.http(f'{e2.url}/api/pages/{bleibt}-detail/content/'))
            for quelle in (weg, bleibt):
                vorher = _e13_inhalt(bestand.warte_auf(_mit_stand(alt_url, f'{quelle}-detail', stand),
                                                       f'E13: Vorher-Seite {quelle} zeigt die Daten nicht'))
                maengel += [f'{bleibt}-detail verliert von {quelle}: {m}' for m in _e13_nur_alt(vorher, neu)[:6]]
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


E13_MARKEN = {'wartet-auf-hans': 'wartet auf Dich', 'laeuft': 'läuft', 'halte-offen': 'Halt offen',
              'geparkt': 'geparkt', 'idee': 'Idee', 'notwendigkeit:muss': 'Notwendigkeit: muss',
              'grund:sperre': 'Halt: Sperre', 'sondermarke': 'sondermarke'}


@contextmanager
def _e13_daten(e2, seiten, **quellen):
    """Ersetzt Quellen im vorhandenen E2-Glance, wartet je genannter Seite auf den Stand und stellt zurück."""
    original = {}
    erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
    try:
        for quelle, felder in quellen.items():
            pfad = e2.ziel / f'assets/daten/{quelle}.json'
            original[pfad] = pfad.read_bytes()
            huelle = json.loads(original[pfad])
            huelle['daten'].update(felder)
            huelle.update(erzeugt_um=erzeugt, zustand='ok', fehler=None)
            bestand.ce.schema_pruefen(quelle, huelle['daten'])
            bestand.ce.json_schreiben(pfad, huelle)
        for slug in seiten:
            bestand.warte_auf(_mit_stand(e2.url, slug, erzeugt), f'E13: {slug} zeigt die Fixture-Daten nicht')
        yield
    finally:
        for pfad, inhalt in original.items():
            pfad.write_bytes(inhalt)


def _e13_sichtbar(dom, seite):
    """Texte der Seite ohne versteckte Such- und Filterwerte."""
    panel = _dom(str(_e10_panel(dom, seite)))
    for weg in panel.select('[hidden], .dl-bedienung, script, style'):
        weg.decompose()
    return {' '.join(t.split()) for t in panel.stripped_strings}


def _e13_marken(e2, maengel):
    zeilen = [{'nr': 8800 + i, 'titel': f'Vorgang {i}', 'marken': [roh], 'zuletzt_aktiv': '2026-12-20T10:00:00+00:00',
               'url': _e6_url(8800 + i), 'text': 'Beschreibung', 'kommentare': [], 'kurz_text': None,
               'kurz_aktuell': None} for i, roh in enumerate(E13_MARKEN)]
    daten = {'offen': len(zeilen), 'wartend': 1, 'laeuft': 1, 'geparkt': 1, 'zuletzt': zeilen,
             'marken_zaehlung': dict.fromkeys(E13_MARKEN, 1)}
    with _e13_daten(e2, ('ti_zuletzt-detail', 'ti_marken-detail'), tickets=daten), _browser() as page:
        wie_dort = {z['data-schluessel']: _glatt(z.select_one('.zb-wort'))
                    for z in _e4_dom(e2, 'ti_marken-detail').select('#p-ti_marken .zb-zeile')}
        assert wie_dort == E13_MARKEN, f'Testaufbau: Wörter auf ti_marken-detail {wie_dort}'
        dom = _e4_dom(e2, 'ti_zuletzt-detail')
        for i, (roh, wort) in enumerate(E13_MARKEN.items()):
            marken = [m for e in dom.select('#p-ti_zuletzt .dl-eintrag')
                      if _glatt(e.select_one('summary .dl-ticket')) == f'#{8800 + i}'
                      for m in e.select('summary .dl-wortmarke')]
            ist = [_glatt(m) for m in marken]
            if ist != [wort]:
                maengel.append(f'ti_zuletzt: Marke {roh} steht als {ist} statt {wort!r}')
            elif wort != roh and not (marken[0].get('title') == f'Original: {roh}'
                                      or marken[0].select_one(f'[title="Original: {roh}"]')):
                maengel.append(f'ti_zuletzt: Marke {roh} ohne Original im Tooltip')
        for roh, wort in E13_MARKEN.items():  # die Marken-Balken der Kopfkarten derselben Seite
            balken = dom.select_one(f'.detail-kopf .dk-halt[data-marke="{roh}"]')
            if balken is None or _glatt(balken.select_one('span')) != wort or balken.get('title') != f'Original: {roh}':
                maengel.append(f'ti_zuletzt: Marken-Balken {roh} zeigt {balken and _glatt(balken)!r} statt {wort!r}')
        page.goto(f'{e2.url}/ti_zuletzt-detail')
        page.wait_for_selector('#p-ti_zuletzt .dl-filter option:nth-child(2)', state='attached')
        wahl = {o[0]: (o[1], o[2]) for o in page.eval_on_selector_all(
            '#p-ti_zuletzt .dl-filter option', 'os => os.map(o => [o.value, o.textContent.trim(), o.title])')}
        nummern = """() => [...document.querySelectorAll('#p-ti_zuletzt .dl-eintrag')].filter(e =>
            e.checkVisibility()).map(e => e.querySelector('summary .dl-ticket').textContent.trim())"""
        for i, (roh, wort) in enumerate(E13_MARKEN.items()):
            text, titel = wahl.get(roh, ('fehlt', ''))
            if text != wort:
                maengel.append(f'ti_zuletzt: Auswahl „Marke“ zeigt {roh} als {text!r} statt {wort!r}')
            if wort != roh and roh not in titel:
                maengel.append(f'ti_zuletzt: Auswahl „Marke“ {roh} ohne Original im Tooltip ({titel!r})')
            soll = [f'#{8800 + i}']
            page.select_option('#p-ti_zuletzt .dl-filter', value=roh)
            if page.evaluate(nummern) != soll:
                maengel.append(f'ti_zuletzt: Filter {roh} zeigt {page.evaluate(nummern)} statt {soll}')
            page.select_option('#p-ti_zuletzt .dl-filter', value='')
            for suche in {wort, roh}:
                page.fill('#p-ti_zuletzt input[type=search]', suche)
                if page.evaluate(nummern) != soll:
                    maengel.append(f'ti_zuletzt: Suche {suche!r} zeigt {page.evaluate(nummern)} statt {soll}')
            page.fill('#p-ti_zuletzt input[type=search]', '')


def _e13_marken_getrennt(e2, maengel):
    """W14 E13 Runde 2 d: je Marke ein eigenes Element, mindestens 4px Abstand oder Umbruch, bei 1600 und 400px."""
    marken = ['wartet-auf-hans', 'halte-offen', 'laeuft', 'notwendigkeit:muss', 'dringlichkeit:d1', 'sondermarke']
    zeile = {'nr': 8899, 'titel': 'Viele Marken', 'marken': marken, 'zuletzt_aktiv': '2026-12-20T10:00:00+00:00',
             'url': _e6_url(8899), 'text': 'Beschreibung', 'kommentare': [], 'kurz_text': None, 'kurz_aktuell': None}
    daten = {'offen': 1, 'wartend': 1, 'laeuft': 1, 'geparkt': 0, 'zuletzt': [zeile],
             'marken_zaehlung': dict.fromkeys(marken, 1)}
    with _e13_daten(e2, ('ti_zuletzt-detail',), tickets=daten):
        for breite in (1600, 400):
            with _browser(viewport={'width': breite, 'height': 900}) as page:
                page.goto(f'{e2.url}/ti_zuletzt-detail')
                page.wait_for_selector('#p-ti_zuletzt summary .dl-marken')
                kaesten = page.evaluate("""marken => marken.map(m => {
                    const e = document.querySelector(`#p-ti_zuletzt summary .dl-marken [title="Original: ${m}"]`);
                    if (!e) return null;
                    const r = e.getBoundingClientRect();
                    return [r.left, r.top, r.right, r.bottom, e.querySelectorAll('[title]').length
                        && [...e.querySelectorAll('[title]')].some(k => k.title !== e.title)];
                })""", marken)
                fehlt = [m for m, k in zip(marken, kaesten, strict=True) if k is None or k[2] <= k[0] or k[4]]
                if fehlt:
                    maengel.append(f'ti_zuletzt {breite}px: ohne eigenes Element mit Original: {fehlt}')
                    continue
                for i, (a, ka) in enumerate(zip(marken, kaesten, strict=True)):
                    for b, kb in zip(marken[i + 1:], kaesten[i + 1:], strict=True):
                        waagerecht = max(kb[0] - ka[2], ka[0] - kb[2])
                        senkrecht = max(kb[1] - ka[3], ka[1] - kb[3])
                        if waagerecht < 4 and senkrecht < -.5:
                            maengel.append(f'ti_zuletzt {breite}px: {a} und {b} nur {waagerecht:.1f}px auseinander')


def _e13_graph(e2, maengel):
    roh, wort = 'ohne_ende_ungeprueft', 'ohne Ende, ungeprüft'
    laeufe = [{'welle': f'welle-{i}', 'quittungen': 1, 'juengster_start': '2026-12-01T10:00:00+00:00', 'stand': s,
               'text': 'Lauf', 'ticket': None} for i, s in enumerate((roh, 'beendet', 'wartet_am_halt', roh))]
    with _e13_daten(e2, ('gl_tab-detail',), graph={'laeufe': laeufe, 'quittungen': 4}), _browser() as page:
        dom = _e4_dom(e2, 'gl_tab-detail')
        sichtbar = _e13_sichtbar(dom, 'gl_tab')
        if roh in sichtbar:
            maengel.append(f'gl_tab: {roh} steht roh auf der Seite')
        zellen = [e for e in dom.select('#p-gl_tab .dl-eintrag summary .dl-status') if _glatt(e).endswith(wort)]
        if len(zellen) != 2 or not all(z.select_one(f'[title="Original: {roh}"]') or
                                       z.get('title') == f'Original: {roh}' for z in zellen):
            maengel.append(f'gl_tab: {len(zellen)} von 2 Läufen zeigen {wort!r} mit Original im Tooltip')
        page.goto(f'{e2.url}/gl_tab-detail')
        page.wait_for_selector('#p-gl_tab select[data-auswahl], #p-gl_tab .dl-bedienung select >> nth=1',
                               state='attached')
        auswahl = page.locator('#p-gl_tab .dl-bedienung select:has(option[value="beendet"])')
        texte = dict(auswahl.evaluate('s => [...s.options].map(o => [o.value, o.textContent.trim()])'))
        if texte.get(roh) != wort or texte.get('beendet') != 'beendet':
            maengel.append(f'gl_tab: Auswahlfeld zeigt {texte}')
        auswahl.select_option(value=roh)
        offen = page.locator('#p-gl_tab .dl-eintrag:visible').count()
        if offen != 2:
            maengel.append(f'gl_tab: Filter {roh} zeigt {offen} statt 2 Läufe')


def _e13_ereignis(e2, maengel):
    pfad = e2.ziel / 'assets/daten/hooks_skripte.json'
    vorbild = json.loads(pfad.read_text(encoding='utf-8'))['daten']['hooks'][0]
    hooks = [dict(vorbild, ereignis=name, huelle=f'python scripts/hooks/e13_{i}.py') for i, name in
             enumerate(('SubagentStart', 'SubagentStart', 'PreToolUse', 'SonderEreignis'))]
    with _e13_daten(e2, ('ho_ev-detail',), hooks_skripte={'hooks': hooks, 'hook_eintraege': 4}):
        dom = _e4_dom(e2, 'ho_ev-detail')
        for roh, wort in (('SubagentStart', 'Helfer-Start'), ('SonderEreignis', 'SonderEreignis')):
            zeile = dom.select_one(f'#p-ho_ev .zb-zeile[data-schluessel="{roh}"] .zb-wort')
            if zeile is None or _glatt(zeile) != wort:
                maengel.append(f'ho_ev: {roh} steht als {zeile and _glatt(zeile)!r} statt {wort!r}')
            elif wort != roh and not zeile.select_one(f'[title="Original: {roh}"]'):
                maengel.append(f'ho_ev: {roh} ohne Original im Tooltip')


def _e13_gruppen(e2, maengel):
    def gruppen(n, wert):
        return [{'gruppe': f'gruppe-{i}', wert: float(20 - i)} for i in range(n)]

    def anzahl(n):
        return '1 Gruppe' if n == 1 else f'alle {n} Gruppen'

    for cpu, ram in ((1, 11), (5, 1), (11, 5)):
        with _e13_daten(e2, ('sy_top5-detail',), system={'top_cpu': gruppen(cpu, 'kerne'),
                                                         'top_ram': gruppen(ram, 'gb')}):
            dom = _e4_dom(e2, 'sy_top5-detail')
            titel = _glatt(_e10_panel(dom, 'sy_top5').select_one('.ph h2'))
            menue = [_glatt(a) for a in dom.select('details.alle-seiten a[href="/sy_top5-detail"]')]
            if titel != 'CPU- und RAM-Gruppen' or menue != ['CPU- und RAM-Gruppen']:
                maengel.append(f'sy_top5: Seitentitel {titel!r}, Menü {menue}')
            sichtbar = _e13_sichtbar(dom, 'sy_top5')
            for soll in (f'CPU in Kernen ({anzahl(cpu)})', f'RAM in GB ({anzahl(ram)})'):
                if soll not in sichtbar:
                    maengel.append(f'sy_top5 {cpu}/{ram}: Blocktitel {soll!r} fehlt '
                                   f'({sorted(t for t in sichtbar if t.startswith(("CPU in", "RAM in")))})')
    kachel = _glatt(e2.dom('uebersicht').select_one('#p-sy_top5 h2'))
    if kachel != 'Top-5 CPU- und RAM-Gruppen':
        maengel.append(f'sy_top5: Kachel der Startseite heißt {kachel!r}')


def test_e13_marken_und_ueberschriften_in_worten(e2):
    """Beispiel 13 (E13 Punkte 2, 3, 5): „Kürzel wie `h4` stehen als Wort, das Original im Tooltip“.

    Nächster: test_e10_wort_balken_zahl_je_seite und test_e6_marken_verteilung_vollstaendig_und_geordnet; nur neu:
    rohe Marke in der Ticket-Liste, ihrer Auswahl oder Suche, „Top 5“ trotz aller Gruppen, rohes
    ohne_ende_ungeprueft oder SubagentStart. Grenze: Fixture-Daten.
    """
    maengel = []
    _e13_marken(e2, maengel)
    _e13_marken_getrennt(e2, maengel)
    _e13_gruppen(e2, maengel)
    _e13_graph(e2, maengel)
    _e13_ereignis(e2, maengel)
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])


E13_PROTOKOLL = 'KS-PRUEFUNG plan bestanden\n\nPrüfer **eins** ohne Einwand, Prüfer zwei mit Hinweis.'
E13_MITTEN = 'Hinweis: KS-PRUEFUNG lief gestern durch'
E13_AEHNLICH = 'KS-PRUEFUNGEN folgen morgen'
E13_UNLESBAR = '2026-99-99T99:99:99+01:00'


def _e13_fenstertext(page, e11, ident):
    """Fenster öffnen: sichtbarer Text und {Tooltip: Text}."""
    _e11_seite(page, e11)
    _e11_auf(page, ident, taste=False)
    fenster = page.locator(f'#{ident}')
    titel = dict(fenster.evaluate("f => [...f.querySelectorAll('[title]')].map(n => [n.title, n.textContent.trim()])"))
    return fenster.inner_text(), titel


def test_e13_fenster_protokoll_und_ortszeit(e11, tmp_path):
    """Beispiel 14 (E13 Punkte 4, 6): „die Zeit lesbar“; ein Prüf-Protokoll zeigt zugeklappt nur seinen Namen.

    Nächster: test_e11_ticket_fenster_gegliedert_und_zeit (Ticket-Fenster ohne Protokoll, keine Kosten-Fenster);
    nur neu: Protokoll-Rohtext in der Vorschau, verkürzter Volltext, ein normaler Kommentar falsch benannt, rohe
    ISO-Zeit in den Fenstern lf0, lf1, lf3. Grenze: Fixture-Daten, Ortszeit dieses Rechners.
    """
    maengel = []
    texte = {'P-protokoll': E13_PROTOKOLL, 'P-mitten': E13_MITTEN, 'P-aehnlich': E13_AEHNLICH}
    tickets = _e11_sammeln([dict(nr=8601, titel='Protokoll', zeit='2026-12-24T23:07:09Z', marken=[], body='Kurz',
        kommentare=[_e11_kommentar(k, f'2026-12-2{i}T08:00:00Z', t) for i, (k, t) in enumerate(texte.items())])],
        tmp_path)
    with e11.mit({'tickets': tickets}), _browser() as page:
        _e11_seite(page, e11)
        _e11_auf(page, 'm-t8601', taste=False)
        for kid, roh in texte.items():
            kommentar = page.locator(f'#m-t8601 li[data-kid="{kid}"] > details')
            vorschau = kommentar.locator('.mdl-vorschau').inner_text().strip()
            soll = 'Prüf-Protokoll' if kid == 'P-protokoll' else roh
            if vorschau != soll:
                maengel.append(f'{kid}: Vorschau {vorschau!r} statt {soll!r}')
            kommentar.locator(':scope > summary').click()
            offen = ' '.join(kommentar.inner_text().split())
            gliederung = roh.split('\n')[-1].replace('**', '')
            if gliederung not in offen:
                maengel.append(f'{kid}: aufgeklappt fehlt {gliederung!r}')
            original = kommentar.locator('p.txt').all_text_contents()
            if roh not in original:
                maengel.append(f'{kid}: Original nicht unverändert {original}')

    orca, verbrauch = '2026-12-26T06:33:12+00:00', '2026-12-25T23:07:09.500Z'
    kacheln = copy.deepcopy(e11.basis['realkosten'])
    for ident, k in kacheln['kacheln'].items():
        if ident == 'lf0':
            k['datenalter'] = (f'Datenstand: Orca-Scan {orca} · übrige Anbieter: Langfuse-Token (UTC), '
                               f'Verbrauchsstand {verbrauch} · Listenpreis unbekannt')
    with e11.mit({'realkosten': kacheln}), _browser() as page:
        for ident in ('m-lf0', 'm-lf1', 'm-lf3'):
            sicht, titel = _e13_fenstertext(page, e11, ident)
            roh = re.findall(r'\d{4}-\d\d-\d\dT\d\d:\d\d[^ ·]*', sicht)
            if roh:
                maengel.append(f'{ident}: rohe Zeit {roh}')
            if ident == 'm-lf0':
                for iso in (orca, verbrauch):
                    ort = _e11_zeit(iso)
                    if ort not in sicht or titel.get(f'Original: {iso}') != ort:
                        maengel.append(f'{ident}: {iso} nicht als {ort!r} mit Original im Tooltip')
                if 'Listenpreis unbekannt' not in sicht:
                    maengel.append(f'{ident}: Rest der Datenstand-Zeile verloren')
    kacheln['kacheln']['lf0']['datenalter'] = f'Datenstand: Orca-Scan {E13_UNLESBAR} · Verbrauchsstand unbekannt'
    with e11.mit({'realkosten': kacheln}), _browser() as page:
        sicht, _ = _e13_fenstertext(page, e11, 'm-lf0')
        if E13_UNLESBAR not in sicht:
            maengel.append(f'm-lf0: unlesbare Zeit steht nicht im Original: {sicht!r}')
    # Ausfall der Quelle: auch „Stand …“ im Fenster ist eine Zeit.
    with e11.mit({'realkosten': e11.basis['realkosten']}, zustand='ausgefallen'), _browser() as page:
        stand = json.loads((e11.ziel / 'assets/daten/realkosten.json').read_text(encoding='utf-8'))['erzeugt_um']
        sicht, titel = _e13_fenstertext(page, e11, 'm-lf0')
        if stand in sicht or titel.get(f'Original: {stand}') != _e11_zeit(stand):
            maengel.append(f'm-lf0 bei Ausfall: Stand {stand} nicht als {_e11_zeit(stand)!r}')
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel[:60])
