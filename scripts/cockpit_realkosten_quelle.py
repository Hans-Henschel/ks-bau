"""W13 E4c/E5c: eigenstaendige Realkosten-Quelle mit fertigen Anzeige-Kacheln.

notwendigkeit: muss. Liest Rechenkern/Preisliste, Claude-Verbrauch, uebrige
Anbieter und genau eine Metrics-Abfrage. Die vier Teile fallen einzeln aus.
Einhaengen: cockpit_quellen.LESER, cockpit_erzeuger.QUELLEN/SCHEMATA,
pruefen_e15.Probe.KEIN_GH; Tests: drei Leser-Tests und Seiten-Probedaten.
Schreibziel nur durch Nicht-Claude-Leser: dessen vorhandene Tagesablage.
Import von cockpit_quellen erst beim Aufruf vermeidet einen Import-Zyklus.
"""
from datetime import date, datetime, time, timedelta, timezone
import json
import math
import os
from time import monotonic

import cockpit_claude_verbrauch as cv
import cockpit_nichtclaude_verbrauch as nv
import cockpit_realkosten as rk
import langfuse_modelle as lm
import spuren_backend as sb

TAG = timedelta(days=1)  # W13: Kalendertag, nicht eine UTC-Dauer fuer Orca.
WOCHE = 7  # W13 Beispiel 4: sieben abgeschlossene Tage.
REIHE = 14  # W13 E4c: Tagesreihe der letzten zwei Wochen.
INDIZ_ZEILEN = 1000  # Metrics-Maximum, gemessen 21.12.; genau voll = abgeschnitten.


def _tage(von, bis):
    return [von + n * TAG for n in range((bis - von).days + 1)]


def _summe(werte):
    return None if any(w is None for w in werte) else math.fsum(werte)


def _preissumme(werte):
    """Bekannte Teilsumme; nur unbepreiste Token sind keine Null."""
    werte = list(werte)
    bekannt = [w for w in werte if w is not None]
    summe = math.fsum(bekannt)
    return None if summe == 0 and any(w is None for w in werte) else summe


def _tageswerte(tage, von, bis, anbieter=None):
    return {t: (None if t not in tage else _preissumme(
        w['usd'] for w in tage[t].values() if anbieter is None or w.get('anbieter') == anbieter))
        for t in _tage(von, bis)}


def _modelle(tage, von, bis):
    gruppen, ohne = {}, set()
    for t in _tage(von, bis):
        for m, w in tage.get(t, {}).items():
            gruppen.setdefault(m, []).append(w['usd'])
            if (w['usd'] is None and not w.get('ohne_menge', 0)) or w.get('ohne_preis', 0):
                ohne.add(m)
    # Wie der Rechenkern: bekannte Teilsumme plus Ohne-Preis-Pille.
    return {m: _preissumme(werte) for m, werte in gruppen.items()}, sorted(ohne)


def _mengengruende(tage, von, bis):
    werte = [w for t in _tage(von, bis) for w in tage.get(t, {}).values()]
    # W13 E5j: bekannte Teilbetraege bleiben Zahlen, Hinweise stehen separat.
    if _preissumme(w['usd'] for w in werte) is not None:
        return ''
    return ' · '.join(g for g in (
        'ohne Preis' if _modelle(tage, von, bis)[1] else '',
        'ohne Mengenangabe' if any(w.get('ohne_menge', 0) for w in werte) else '') if g)


def _indiz_unlesbar(hinweis):
    return {'lesbar': False, 'hinweis': hinweis, 'stand': None,
            'auffaellige_tage': [], 'fehlende_orca_tage': [], 'unbekannte_wege': []}


def _indiz(jetzt, ende, von, bis, claude):
    import cockpit_quellen as cq
    if not claude['lesbar']:
        return _indiz_unlesbar('Indiz nicht abrufbar: Orca fehlt')
    # W13 E4d: Fensterbeginn, nicht Heute minus eine feste Zahl von Tagen.
    start = datetime.combine(von, time.min, timezone.utc)
    query = {'view': 'observations', 'metrics': [{'measure': 'totalTokens', 'aggregation': 'sum'}],
             'dimensions': [{'field': 'providedModelName'}],
             'filters': [{'column': 'providedModelName', 'operator': 'contains',
                          'value': 'claude', 'type': 'string'},
                         {'column': 'name', 'operator': 'does not contain',
                          'value': 'cli_adapter.sitzung', 'type': 'string'}],
             'timeDimension': {'granularity': 'day'}, 'fromTimestamp': start.isoformat(),
             'toTimestamp': jetzt.isoformat(), 'config': {'row_limit': INDIZ_ZEILEN}}
    result = cq._lf_block(sb, query, ende)
    if 'daten' not in result:
        return _indiz_unlesbar('Indiz nicht abrufbar')
    rows = result['daten']
    if len(rows) >= INDIZ_ZEILEN:
        return _indiz_unlesbar('Abfrage abgeschnitten')
    token, unbekannte_wege = {}, set()
    try:
        for row in rows:
            name = row['providedModelName']
            if not isinstance(name, str):
                continue
            wert = row['sum_totalTokens']
            if type(wert) not in (int, float) or not math.isfinite(wert) or wert < 0:
                raise ValueError('Token')
            if (von <= datetime.fromisoformat(row['time_dimension']).date() <= jetzt.date()
                    and wert > 0 and not name.lower().startswith(nv.ORCA_CLAUDE)
                    and not nv.claude_erfasst(name)):
                try:
                    unbekannte_wege.add(nv._modell(name))
                except nv.FormatFehler:
                    unbekannte_wege.add('unbekannt')
            for alias in ('claude/', 'anthropic/'):
                if name.startswith(alias):
                    name = name.removeprefix(alias)
                    break
            if not name.startswith(rk.ORCA_CLAUDE_PRAEFIX):
                continue
            t = datetime.fromisoformat(row['time_dimension']).date()
            token.setdefault(t, []).append(wert)
    except (ValueError, KeyError, TypeError):
        return _indiz_unlesbar('Indiz nicht abrufbar')
    orca = {t: math.fsum(w['tokens'] for w in modelle.values())
            for t, modelle in claude.get('tage', {}).items()}
    # Der erklaerende Folgetag kann heute sein. Dessen bereits gezaehlte
    # Ortszeit-Menge dient nur dem UTC-Abgleich, nicht der Fensterrechnung.
    if (claude['heute'] and datetime.fromisoformat(claude['stand']).astimezone(cv.ZONE).date()
            >= claude['heute']['tag']):
        orca[claude['heute']['tag']] = math.fsum(
            w['tokens'] for w in claude['heute']['modelle'].values())
    auffaellig, fehlend = rk.indiz({t: math.fsum(w) for t, w in token.items()}, orca, (von, bis))
    return {'lesbar': True, 'hinweis': '', 'auffaellige_tage': auffaellig,
            'fehlende_orca_tage': fehlend, 'stand': jetzt.isoformat(),
            'unbekannte_wege': sorted(unbekannte_wege)}


def _json_daten(wert):
    """Nur JSON-Werte verlassen die Quelle; date-Schluessel werden ISO-Text."""
    if isinstance(wert, (date, datetime)):
        return wert.isoformat()
    if isinstance(wert, dict):
        return {k.isoformat() if isinstance(k, (date, datetime)) else k: _json_daten(v)
                for k, v in wert.items()}
    if isinstance(wert, (tuple, list)):
        return [_json_daten(v) for v in wert]
    return wert


# W13 E5b/E5c: reine Anzeige-Projektion fuer rk_* und ke_woche/ke_modelle/lf0.
# Beruehrt: lesen -> kacheln -> Schema/Glance; Preise/Verhaeltnisse bleiben roh.
PROZENT = 100  # Prozent-Skala fuer Balken, Entwurfsbild E1.
EURO_STELLEN = 2  # W13 Kennzahl 3: Cent fuer tagesanteilige Preise.
VERHAELTNIS_STELLEN = 1  # W13 Beispiel 3: 50,9.


def deutsch(wert, stellen=0):
    return f'{wert:,.{stellen}f}'.translate(str.maketrans({',': '.', '.': ','}))


def datum(wert):
    if wert is None:
        return 'unbekannt'
    if isinstance(wert, str):
        wert = datetime.fromisoformat(wert)
    return wert.strftime('%d.%m.%Y')


# W13 E6: Detailseiten Bereich 7. Gemeinsame Datenform der acht Seiten; alle Texte,
# Breiten und Sortierzahlen kommen fertig von hier (Schema: cockpit_erzeuger.DETAIL).
TOKEN_MIO = 1_000_000  # Anzeige-Einheit "Mio" laut Entwurfsbild W13.
TOKEN_AB_MIO = 100_000  # darunter rundete eine Nachkommastelle in Mio auf 0,0: Token ausschreiben.


def sortierung(wert, name, art='zahl', richtung='ab'):
    return dict(wert=wert, name=name, art=art, richtung=richtung)


NAMENSFOLGE = sortierung('name', 'Name', 'text', 'auf')


def kennzahl(titel, wert, info=(), pillen=()):
    return dict(titel=titel, wert=wert, info=[i for i in info if i], pillen=[p for p in pillen if p])


def balken(wort, breite):
    return dict(wort=wort, breite=breite)


def eintrag(name, wert, *, neben='', token='', info=(), pillen=(), balken=(), sort_wert=None,
            sort_zweit=None, sort_name=None, anbieter='', schluessel=None):
    def zahl(w):
        return '' if w is None else repr(float(w))
    return dict(name=name, schluessel=name if schluessel is None else schluessel,
                neben=neben, wert=wert, token=token, anbieter=anbieter, info=[i for i in info if i],
                pillen=list(pillen), balken=list(balken), sort_wert=zahl(sort_wert),
                sort_zweit=zahl(sort_zweit), sort_name=name if sort_name is None else sort_name)


def seitendetail(zahlen, eintraege, *, liste_titel, zaehler, sortierungen=(), balken_titel='',
                 reihen=(), hinweise=()):
    return dict(zahlen=zahlen, eintraege=eintraege, liste_titel=liste_titel, zaehler=zaehler,
                sortierungen=[sortierung('quelle', 'Wie geliefert', richtung='auf'), *sortierungen],
                balken_titel=balken_titel, balken=list(reihen), hinweise=[h for h in hinweise if h])


def _anteil(wert, ganzes):
    return 0 if wert is None or not ganzes else wert / ganzes * PROZENT


def _detail_zahlt(p, zahlt):
    eintraege, karten = [], [kennzahl('Bekannte Posten', zahlt['text'], [zahlt['kopf_zusatz']])]
    if p['lesbar']:
        kosten = p['kosten']
        karten.append(kennzahl('Summe', kosten['status_text'] or 'belastbar', kosten['gruende']))
        for z, (a, w) in zip(zahlt['zeilen'], kosten['anbieter'].items()):
            eintraege.append(eintrag(a, w['text'], neben='Anbieter', info=w['hinweise'],
                pillen=w['pillen'], balken=[balken('Anteil', z['breite'])],
                sort_wert=w.get('bekannt_eur') or None))
        gleiche = {}
        for x in p.get('posten', []):
            basis = json.dumps([x['art'], x['anbieter'], x['name'], x['ab']], ensure_ascii=False)
            gleiche[basis] = gleiche.get(basis, 0) + 1
            schluessel = basis + '#' + str(gleiche[basis])
            betrag = 'Preis fehlt' if x['betrag'] is None else rk._geld(x['betrag']) + ' €'
            if x['art'] == 'Abo':
                zeitraum = (('ab ' + (datum(x['ab']) if x['ab'] else 'Beginn')) +
                            ' bis ' + (datum(x['bis']) if x['bis'] else 'offen'))
                name = x['anbieter'] + ' · ' + x['name']
            else:
                zeitraum = 'am ' + datum(x['ab'])
                name = x['anbieter'] + ' · Aufladung'
            eintraege.append(eintrag(name, betrag, neben=x['art'] + ' · ' + zeitraum,
                                     sort_wert=x['betrag'], schluessel=schluessel))
    else:
        karten.append(kennzahl('Summe', 'noch nicht belastbar', [p['hinweis']]))
    return seitendetail(karten, eintraege, liste_titel='Anbieter, Abos und Aufladungen',
        zaehler='Einträgen', balken_titel='Bekannte Posten je Anbieter',
        reihen=[dict(name=z['name'], wert=z['wert'], breite=z['breite']) for z in zahlt['zeilen']],
        sortierungen=[sortierung('wert', 'Betrag, größter zuerst'), NAMENSFOLGE])


def _rechnungshinweise(uebrige, von, bis, *, zusaetzlich=None):
    """Optionale Tagesfelder: alte Sammler-Ausgaben liefern leere Hinweise."""
    von = date.fromisoformat(von) if isinstance(von, str) else von
    bis = date.fromisoformat(bis) if isinstance(bis, str) else bis
    zusaetzlich = date.fromisoformat(zusaetzlich) if isinstance(zusaetzlich, str) else zusaetzlich
    cache, aufschlaege = [], []
    cachetage = {date.fromisoformat(tag): n
                 for tag, n in uebrige.get('cache_fehlt', {}).items()
                 if n and (von <= date.fromisoformat(tag) <= bis or
                           date.fromisoformat(tag) == zusaetzlich)}
    anzahl = sum(cachetage.values())
    if anzahl:
        cache.append(f'Cache-Angabe fehlt bei {anzahl} ' +
                     ('Aufruf' if anzahl == 1 else 'Aufrufen') +
                     ' (' + rk._tagesbereiche(cachetage) + '), Betrag ungenau')
    arten = sorted({art for tag, werte in uebrige.get('token_arten_tage', {}).items()
                    if von <= date.fromisoformat(tag) <= bis or date.fromisoformat(tag) == zusaetzlich
                    for art in werte})
    if arten:
        cache.append('Token-Art nicht eingerechnet: ' + ', '.join(arten))
    for tag, usd in uebrige.get('aufschlag_offen_usd', {}).items():
        if von <= date.fromisoformat(tag) <= bis or date.fromisoformat(tag) == zusaetzlich:
            aufschlaege.append(usd)
    aufschlag = math.fsum(aufschlaege)
    unbekannt = any(n for tag, n in uebrige.get('aufschlag_unbekannt', {}).items()
                    if von <= date.fromisoformat(tag) <= bis or date.fromisoformat(tag) == zusaetzlich)
    if aufschlag or unbekannt:
        text = 'Lange Läufe zum Grundtarif gerechnet; Aufschlag nicht geprüft, '
        if unbekannt:
            text += ('mindestens teilweise unbekannt, bezifferbar ' if aufschlag else 'Höhe unbekannt')
        if aufschlag:
            # Bezifferbare Anteile aufrunden: nie "0 $ mehr" oder eine
            # Gesamt-Obergrenze behaupten, wenn andere Anteile unbekannt sind.
            text += 'höchstens ' + deutsch(math.ceil(aufschlag)) + ' $ mehr'
        cache.append(text)
    return cache


def _leere_kachel(grund, alter):
    return dict(text='noch nicht belastbar', grund=grund, zeilen=[], pillen=[],
                fehlt=[], datenalter=alter, kennzeichnung='', annahme='',
                kopf_zusatz='', fenster='', details=[])


def preiskachel(p, konten=None):
    """E8c: identische rk_zahlt-Projektion fuer Sofortantwort und vollen Lauf."""
    alter = ('Datenalter: Stand der Liste ' + datum(p['stand']) + ' · Kurs ' +
             (deutsch(p['kurs'], 4) + ' $ je 1 €' if p['kurs'] is not None else 'unbekannt') +
             ' vom ' + datum(p['kursdatum']))
    zahlt = _leere_kachel(p['hinweis'], alter)
    zahlt['kennzeichnung'] = 'Monatspreise laut Deiner Liste, nicht aus Rechnungen'
    if p['lesbar']:
        kosten = p['kosten']
        zahlt.update(text=(rk._geld(kosten['bekannt_eur']) + ' €'
                          if kosten['bekannt_eur'] is not None else kosten['bekannt_text']),
                     grund=kosten['status_text'] + (': ' + ', '.join(kosten['gruende'])
                                                   if kosten['gruende'] else ''),
                     fehlt=kosten['gruende'], kopf_zusatz=('bekannte Posten'
                         if kosten['bekannt_eur'] is not None else ''))
        for a, w in kosten['anbieter'].items():
            breite = min(PROZENT, max(0, _anteil(w['bekannt_eur'], kosten['bekannt_eur'])))
            zahlt['zeilen'].append(dict(name=a, wert=w['text'], breite=breite,
                                        info=w['hinweise'], pillen=w['pillen']))
        zahlt['pillen'] = ['Zuordnung angenommen: openai/ = ChatGPT/Codex']
    zahlt['detail'] = _detail_zahlt(p, zahlt)
    if konten is None:
        hinweis = 'Konten-Vergleich nicht möglich: Orca-Kontenliste nicht lesbar'
        zahlt['pillen'].append(hinweis)
        zahlt['detail']['hinweise'].append(hinweis)
    return zahlt


def kacheln(daten, *, jetzt=None):
    """Alle Texte und Balken im Sammler, nie eine Rechnung im Template."""
    p = daten['preisliste']
    zahlt = preiskachel(p, daten.get('konten_orca'))
    c = daten['claude']
    veraltet = c.get('veraltet', '')
    abozeilen = []
    bringt = _leere_kachel(p['hinweis'] if not p['lesbar'] else c['hinweis'],
        'Datenalter: Claude letzter voller Tag ' + datum(c['letzter_voller_tag']) +
        ' · Orca-Scan ' + (c['stand'] or 'unbekannt') + ' · Liste ' + datum(p['stand']) +
        ' · Kurs ' + datum(p['kursdatum']))
    bringt['kennzeichnung'] = zahlt['kennzeichnung']
    for a, w in daten['verhaeltnisse'].items():
        teil = c if a == 'Claude' else daten['uebrige']
        scan_sperrt = bool(veraltet) and a == 'Claude'
        grund = w['text'] if teil['lesbar'] else teil['hinweis']
        # E5b2: jeder Grund genau einmal; volle Modelllisten nur im Fenster.
        info = []
        gruende = list(dict.fromkeys(w['gruende'])) if teil['lesbar'] else [teil['hinweis']]
        pillen = []
        for grund_text in dict.fromkeys(gruende + w['pillen']):
            if grund_text.startswith('ohne Preis: '):
                modelle = grund_text.removeprefix('ohne Preis: ').split(', ')
                pillen.append(f'{len(modelle)} ' + ('Modell' if len(modelle) == 1 else 'Modelle') + ' ohne Preis')
                bringt['details'].append(a + ' · ' + grund_text)
            elif grund_text not in gruende:
                pillen.append(grund_text)
        bringt['fenster'] = 'Fenster ' + datum(w['von']) + ' – ' + datum(w['bis'])
        if w['preis_eur'] is not None:
            info.append('Monatspreise laut Liste im Fenster: ' + deutsch(w['preis_eur'], EURO_STELLEN) + ' €')
        # Ein gesperrtes Verhaeltnis ist nie eine Zahl oder eine Grenze.
        if w['wert'] is not None and teil['lesbar']:
            wert = '1 € = ' + deutsch(w['wert'], VERHAELTNIS_STELLEN) + ' €'
            if w['gegenwert_eur'] is not None and not scan_sperrt:
                info.append('API-Gegenwert: ' + deutsch(w['gegenwert_eur'], EURO_STELLEN) + ' €')
        else:
            wert = ('kein aktives Abo' if w['status'] == 'kein_aktives_abo' else
                    'Gegenwert nicht zuordenbar' if w['status'] == 'gegenwert_nicht_zuordenbar' else
                    'noch nicht belastbar' if gruende else grund)
        if scan_sperrt:
            wert = veraltet
            info.append('API-Gegenwert: noch nicht belastbar')
        zahlbar = w['wert'] is not None and teil['lesbar'] and not scan_sperrt
        abozeilen.append(eintrag(a, wert, neben='Fenster ' + datum(w['von']) + ' – ' + datum(w['bis']),
            info=['Preis im Fenster: ' + ('unbekannt' if w['preis_eur'] is None else
                      deutsch(w['preis_eur'], EURO_STELLEN) + ' €'),
                  'API-Gegenwert: ' + (deutsch(w['gegenwert_eur'], EURO_STELLEN) + ' €'
                      if zahlbar and w['gegenwert_eur'] is not None else 'noch nicht belastbar'),
                  *dict.fromkeys([*gruende, *w['gruende']])],
            pillen=w['pillen'], sort_wert=w['wert'] if zahlbar else None))
        if a not in rk.BEKANNTE_ANBIETER:
            bringt['details'].append(a + ' · ' + wert + (' · ' + ' · '.join(info) if info else ''))
        pillen = [g for g in gruende if not g.startswith('ohne Preis: ') and g != wert] + pillen
        bringt['zeilen'].append(dict(name=a, wert=wert, breite=0,
                                    info=[' · '.join(info)] if info else [], pillen=pillen))
        if a == 'Claude':
            bringt.update(text=wert,
                           grund='')
    if veraltet:
        bringt['text'] = veraltet
    if daten['annahme'] is not None and c['lesbar'] and not veraltet:
        annahme = daten['annahme']
        bringt['annahme'] = (annahme['text'] if annahme['preis_eur'] is None else
            'Annahmerechnung: ' + annahme['text'] +
            ' bei gleicher Auslastung, für ' + deutsch(annahme['preis_eur'], EURO_STELLEN) +
            ' €. Keine Grenze, kein Versprechen: der Bedarf ist nicht gemessen.')
    bringt['pillen'] = list(c['pillen'])
    u = daten['uebrige']
    bringt['datenalter'] += (' · übrige Anbieter: 30 abgeschlossene UTC-Tage · Preisstände ' +
        (', '.join(sorted({info['abruf_datum'] for info in (u['stand'] or {}).values()})) or 'unbekannt'))
    bringt['detail'] = seitendetail([kennzahl('Claude', bringt['text'], [bringt['fenster']])],
        abozeilen, liste_titel='Was das Abo je Anbieter bringt', zaehler='Anbietern',
        sortierungen=[sortierung('wert', 'Verhältnis, größtes zuerst'), NAMENSFOLGE])
    karten = {'rk_zahlt': zahlt, 'rk_bringt': bringt, **verbrauchskacheln(daten, jetzt=jetzt)}
    indiz = daten['indiz']
    wege = indiz['unbekannte_wege']
    hinweise = [u['hinweis']] if u['hinweis'] else []
    if wege:
        hinweise.append('Claude über unbekannten Weg, nicht eingerechnet: ' +
                        (wege[0] if len(wege) == 1 else str(len(wege)) + ' Modelle'))
    elif not indiz['lesbar']:
        hinweise.append('Claude-Wege nicht geprüft: ' + indiz['hinweis'])
    # Token-Arten wie Rechnungshinweise nur im eingerechneten Fenster melden.
    for ident in ('rk_bringt', 'ke_woche', 'ke_modelle', 'lf0'):
        k = karten[ident]
        w = daten['woche']
        von = w['von']
        bis = w['bis']
        if ident == 'rk_bringt':
            von = (date.fromisoformat(w['bis']) if isinstance(w['bis'], str) else w['bis']) - (rk.FENSTER_TAGE - 1) * TAG
        fensterhinweise = _rechnungshinweise(u, von, bis,
            zusaetzlich=w['heute']['tag'] if ident == 'lf0' else None)
        alle_hinweise = [*hinweise, *fensterhinweise]
        if ident == 'rk_bringt':
            k['pillen'].extend(alle_hinweise)
        else:
            k['pille'] = ' · '.join(h for h in [k['pille'], *alle_hinweise] if h)
        if 'detail' in k:
            k['detail']['hinweise'].extend(alle_hinweise)
            # Nur die Kosten-Summen betreffen die uebrigen Anbieter;
            # rk_bringt zeigt hier Claude, dessen Zahl davon unberuehrt ist.
            if ident != 'rk_bringt':
                k['detail']['zahlen'][0]['pillen'].extend(fensterhinweise)
            if len(wege) > 1:
                k['detail']['hinweise'].append('Nicht eingerechnete Claude-Wege: ' + ', '.join(wege))
    # Die Tagesliste umfasst auch aeltere Verlaufstage und heute; jeder Tag
    # traegt seine eigene Cache-Pille, unabhaengig vom Wochenkopf.
    for e in karten['ke_woche']['detail']['eintraege']:
        tag = e['schluessel']
        e['pillen'].extend(h for h in _rechnungshinweise(u, tag, tag)
                           if h.startswith('Cache-Angabe fehlt'))
    return karten


MODELL_ZEILEN = 3  # W13 Entwurf NEU: Top-Modelle, Rest im vollstaendigen Fenster.
USD_STELLEN = 2  # W13 Beispiel 4: volle Claude-Zahl mit Cent.
OHNE_MENGE_ANTEIL = 0.01  # W13 E5h, Entscheid 14: >1 % sperrt; ⚠ BAUCH.


ALTER_WARN_S = 900  # bestehende W5-Datenalter-Schwelle, keine Kosten-Wertung.


def verbrauchskacheln(daten, *, jetzt=None):
    """W13 E5c: lf-zahlen-Vertrag, aber Orca und Token-Listenpreis als Quelle."""
    c, u, w = daten['claude'], daten['uebrige'], daten['woche']
    def usd(wert, grund='ohne Preis'):
        return grund if wert is None else deutsch(wert, USD_STELLEN) + ' $'
    # W13 E6: ein Scan, der ueber einen Tag zurueckliegt, traegt keine feste Zahl.
    veraltet = c.get('veraltet', '')
    def summentext(s):
        if veraltet:
            return veraltet
        if not c['lesbar']:
            return 'noch nicht belastbar, ' + c['hinweis']
        if not u['lesbar']:
            return 'noch nicht belastbar, ' + u['hinweis']
        return s['summe_text']
    def reihe(name, wert):
        return dict(name=name, wert=wert)
    def kurz_ohne(text):
        namen = text.removeprefix('ohne Preis: ').split(', ')
        return f'ohne Preis: {len(namen)} Modelle' if len(namen) > 1 else text
    preisstaende = ', '.join(sorted({i['abruf_datum'] for i in (u['stand'] or {}).values()}))
    alter = ('Datenstand: Orca-Scan ' + (c['stand'] or 'unbekannt') +
             ' · übrige Anbieter: Langfuse-Token (UTC), Verbrauchsstand ' + (u['verbrauch_stand'] or 'unbekannt') +
             ' · Listenpreis ' + (preisstaende or 'unbekannt'))
    grund = summentext(w)
    jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt
    alter_s = (max(0, (jetzt - datetime.fromisoformat(c['stand'])).total_seconds())
               if c['stand'] else None)
    basis = dict(orca_alter_s=alter_s, orca_veraltet=alter_s is not None and alter_s >= ALTER_WARN_S, fehler='', nicht_lieferbar=not c['lesbar'], pille=w['pille'], datenalter=alter,
                 grund=grund if w['erfasst_usd'] is None else '',
                 angeschlossen=u['lesbar'])
    heute = w['heute']
    claude_text = veraltet or usd(w['claude_usd'], w['claude_grund'])
    heute_claude = usd(heute['claude_usd'], heute['claude_grund'])
    heute_text = (summentext(heute) + ' · Claude ' + heute_claude
                  if heute['text'] == 'heute bisher' else heute['claude_grund'])
    delta = w['claude_vorwoche_veraenderung']
    if veraltet:
        delta = None
    vorher = ('nicht belastbar' if delta is None else
              ('+' if delta >= 0 else '−') + deutsch(abs(delta) * PROZENT, VERHAELTNIS_STELLEN) +
              ' % (' + usd(w['claude_vorwoche_usd']) + ')')
    kopfsatz = ('Claude lokal gezählt: ' + claude_text + ' · ' +
                (vorher.split(' (')[0] + ' zur Vorwoche' if delta is not None else 'Vorwoche nicht belastbar'))
    if veraltet:
        kopfsatz = veraltet
    uebrige_text = w['uebrige_grund'] or usd(_preissumme(
        m['usd'] for m in daten['modelle'].values() if m['anbieter'] != 'Claude'))
    # Der Kopf ist kurz; "erfasst" steht als eigener Zusatz, nie als Gesamtwert.
    erfasst = None if veraltet else w['erfasst_usd']
    wo = dict(basis, text=(deutsch(erfasst) + ' $' if erfasst is not None else grund),
              kopf_zusatz='erfasst · Kosten der Woche', sieben_tage=erfasst, kopfsatz=kopfsatz,
              zeilen=[reihe('Kosten der Woche (' + datum(w['von']) + ' – ' + datum(w['bis']) + ')', grund),
                      reihe('davon Claude · lokal gezählt', claude_text),
                      reihe('davon übrige · Token × Preistabelle' +
                            (' · ' + datum(w['von']) + ' – ' + datum(w['bis']) if veraltet else ''), uebrige_text),
                      reihe('Vergleich zur Vorwoche gesamt', 'nicht belastbar'),
                      reihe('nur Claude zur Vorwoche', vorher),
                      reihe('heute bisher (Tag noch offen)' if heute['text'] == 'heute bisher' else 'heute', heute_text)])
    if heute['text'] != 'heute bisher':
        wo['zeilen'].append(reihe('übrige Anbieter heute', heute['uebrige_grund'] or usd(heute['uebrige_usd'])))
    wo['verlauf'] = dict(fehler='' if c['lesbar'] else c['hinweis'],
                        punkte=[dict(tag=t['tag'], wert=t['claude_usd']) for t in w['reihe']
                                if t['claude_usd'] is not None],
                        beschriftung='nur Claude, lokal gezählt (Ortszeit)')
    tage = [*w['reihe'], dict(tag=heute['tag'], claude_usd=heute['claude_usd'],
              uebrige_usd=heute['uebrige_usd'], claude_grund=heute['claude_grund'],
              uebrige_grund=heute['uebrige_grund'])]
    maxwert = max((t['claude_usd'] or 0 for t in tage), default=0)
    wo['fenster_tage'] = [dict(name=datum(t['tag'])[:6] + (' · heute (angebrochen)' if t is tage[-1] else ''),
        wert='Claude ' + usd(t['claude_usd'], t['claude_grund']) + ' · übrige ' + usd(t['uebrige_usd'], t['uebrige_grund']),
        fenster_anteil=(t['claude_usd'] / maxwert * PROZENT if t['claude_usd'] is not None and maxwert else 0))
        for t in tage]
    # W13 E6e: jede fehlende Claude-Wochensumme begrenzt den Modellvergleich.
    claude_fehlt = bool(veraltet) or w['claude_usd'] is None
    claude_sperrgrund = veraltet or w['claude_grund']
    je_modell = {m: (dict(z, usd=None, anteil=None, tokens=None, grund=claude_sperrgrund)
                     if claude_fehlt and z['anbieter'] == 'Claude' else z)
                 for m, z in daten['modelle'].items()}
    stale_claude = claude_fehlt and any(z['anbieter'] == 'Claude' for z in je_modell.values())
    ohne_claude = ' ohne Claude' if claude_fehlt else ''
    einschraenkung = 'ohne Claude · ' + claude_sperrgrund if claude_fehlt else ''
    modelle = sorted(je_modell.items(), key=lambda p: (p[1]['usd'] is None, -(p[1]['usd'] or 0), p[0]))
    bezahlte = [(m, z) for m, z in modelle if z['usd'] is not None]
    modell_gruende = [g for g in (w['claude_grund'], w['uebrige_grund']) if g]
    mk = dict(basis, grund=' · '.join(modell_gruende),
              text=veraltet or (bezahlte[0][0] + ' · ' + usd(bezahlte[0][1]['usd']) if bezahlte else grund),
              kopf_zusatz=einschraenkung or 'Anteile nur unter Claude', zeilen=[], segmente=[], fenster_modelle=[])
    if claude_fehlt:
        mk['text'] = ((bezahlte[0][0] + ' · ' + usd(bezahlte[0][1]['usd']) + ' · ')
                      if bezahlte else '') + einschraenkung
    from cockpit_quellen import kreis_segmente
    from decimal import Decimal
    # Exakte Dezimal-Skalierung der Quellbetrage, keine Rundung/Komprimierung:
    # kreis_segmente erwartet ganze Zahlen und gleicht deren Reste aus.
    claude_betraege = {m: Decimal(str(z['usd'])) for m, z in modelle
                      if z['anbieter'] == 'Claude' and z['anteil'] is not None}
    stellen = max((-v.as_tuple().exponent for v in claude_betraege.values()), default=0)
    mk['segmente'] = [dict(name=s['name'], wert=daten['modelle'][s['name']]['usd'],
                           anteil=s['anteil'], versatz=s['versatz'])
                      for s in kreis_segmente({m: int(v * 10 ** stellen) for m, v in claude_betraege.items()})]
    def voll(m, z):
        zusatz = ' · ' + z['anbieter']
        return m if m.endswith(zusatz) else m + zusatz
    for m, z in modelle:
        wert = usd(z['usd'], z['grund'] or 'ohne Preis')
        if z['anbieter'] == 'Claude' and z['anteil'] is not None:
            wert += ' · ' + deutsch(z['anteil'] * PROZENT, VERHAELTNIS_STELLEN) + ' %'
        mk['fenster_modelle'].append(reihe(voll(m, z), wert))
    mk['zeilen'] = [reihe(voll(m, z), usd(z['usd']) +
                           (' · ' + deutsch(z['anteil'] * PROZENT, VERHAELTNIS_STELLEN) + ' %'
                            if z['anbieter'] == 'Claude' and z['anteil'] is not None else ''))
                    for m, z in bezahlte[:MODELL_ZEILEN]]
    rest = bezahlte[len(mk['zeilen']):]
    if stale_claude:
        mk['zeilen'].insert(0, reihe('Claude-Modelle', claude_sperrgrund))
    if rest:
        mk['zeilen'].append(reihe('weitere Modelle', usd(math.fsum(z['usd'] for _, z in rest)) +
                                  ' · ' + str(len(rest)) + (' Modell' if len(rest) == 1 else ' Modelle') + ' · Details'))
    for g in modell_gruende:
        mk['zeilen'].append(reihe('noch nicht belastbar', g))
    if w['ohne_menge_text']:
        for k in (wo, mk):
            k['zeilen'].append(reihe('ohne Mengenangabe', w['ohne_menge_text']))
    if w['ohne_preis_text']:
        for k in (wo, mk):
            k['zeilen'].append(reihe('ohne Preis', kurz_ohne(w['ohne_preis_text']).removeprefix('ohne Preis: ')))
    lf = dict(basis, text=(veraltet or (heute['text'] + ' (Tag noch offen): ' + summentext(heute)
                          if heute['text'] == 'heute bisher' else heute['claude_grund'])),
              kopf_zusatz='', heute=None if veraltet else heute['erfasst_usd'], sieben_tage=erfasst,
              zeilen=[reihe('davon Claude heute · lokal gezählt', heute_claude),
                      reihe('7 abgeschlossene Tage', grund),
                      reihe('davon Claude · lokal gezählt', claude_text),
                      reihe('übrige Anbieter heute', heute['uebrige_grund'] or usd(heute['uebrige_usd']))])
    for s, label in ((w, 'ohne Preis · 7 Tage'), (heute, 'ohne Preis · heute')):
        if s['ohne_menge_text']:
            lf['zeilen'].append(reihe('ohne Mengenangabe · ' + ('heute' if s is heute else '7 Tage'), s['ohne_menge_text']))
        if s['ohne_preis_text']:
            lf['zeilen'].append(reihe(label, kurz_ohne(s['ohne_preis_text']).removeprefix('ohne Preis: ')))
    zeitraum = datum(w['von']) + ' – ' + datum(w['bis'])
    hoechst = max((t[f] or 0 for t in tage for f in ('claude_usd', 'uebrige_usd')), default=0)
    wo['detail'] = seitendetail([
        kennzahl('Kosten der Woche', wo['text'], [zeitraum + ' · erfasst', wo['grund']], [w['pille']]),
        kennzahl('Claude', claude_text, ['lokal gezählt']),
        kennzahl('Übrige Anbieter', uebrige_text, ['Token × Preistabelle', zeitraum if veraltet else '']),
        kennzahl('Nur Claude zur Vorwoche', vorher, ['Vergleich zur Vorwoche gesamt: nicht belastbar']),
        kennzahl('Heute bisher', heute_text)],
        [eintrag(f['name'], f['wert'], sort_wert=t['claude_usd'], sort_zweit=t['uebrige_usd'],
                 sort_name=str(t['tag']), schluessel=str(t['tag']),
                 balken=[balken('Claude', _anteil(t['claude_usd'], hoechst)),
                         balken('übrige', _anteil(t['uebrige_usd'], hoechst))])
         for f, t in zip(wo['fenster_tage'], tage)],
        liste_titel='Kosten je Tag', zaehler='Tagen',
        sortierungen=[sortierung('name', 'Neuester Tag zuerst', 'zeit'),
                      sortierung('wert', 'Claude, höchste zuerst'),
                      sortierung('zweit', 'Übrige, höchste zuerst')],
        # W13 E6b: dieselben fuenf Aussagen stehen schon in den Kernzahlen.
        hinweise=[w['ohne_preis_text'] or '',
                  'ohne Mengenangabe: ' + w['ohne_menge_text'] if w['ohne_menge_text'] else ''])

    je_anbieter = {}
    for m, z in modelle:
        je_anbieter.setdefault(z['anbieter'], []).append(z)
    summen = {a: _preissumme(z['usd'] for z in zeilen) for a, zeilen in je_anbieter.items()}
    gesamt = math.fsum(s for s in summen.values() if s is not None)
    groesster = bezahlte[0][1]['usd'] if bezahlte else 0
    # Nur echte Preisluecken zaehlen, nie fehlende Mengen oder Tage.
    ohne = (len(w['ohne_preis_text'].removeprefix('ohne Preis: ').split(', '))
            if w['ohne_preis_text'] else 0)

    def token(z):
        if claude_fehlt and z['anbieter'] == 'Claude':
            return ''
        t = z.get('tokens')
        if t is None:
            return 'Token unbekannt'
        return deutsch(t / TOKEN_MIO, 1) + ' Mio' if t >= TOKEN_AB_MIO else deutsch(t)

    # W13 E8a-2: nur fehlende Betraege, nicht eine bekannte Teilsumme.
    ohne_uebrige = ' ohne übrige Anbieter' if w['uebrige_grund'] else ''
    if ohne_uebrige:
        mk['kopf_zusatz'] += ' · ohne übrige Anbieter'
    mk['detail'] = seitendetail([
        kennzahl('Kosten der Woche', wo['text'], ['erfasst · ' + zeitraum, 'davon Claude ' + claude_text],
                 [w['pille']]),
        kennzahl('Größter Posten' + ohne_claude + ohne_uebrige, bezahlte[0][0] if bezahlte else 'unbekannt',
                 [usd(groesster) + ' in der Woche' if bezahlte else grund, claude_sperrgrund if claude_fehlt else ''])],
        [eintrag(m, f['wert'], token=token(z), anbieter=z['anbieter'],
                 schluessel=json.dumps([z['anbieter'], m], ensure_ascii=False),
                 neben=('' if m.endswith(' · ' + z['anbieter']) else z['anbieter'] + ' · ') +
                       ('lokal gezählt' if z['anbieter'] == 'Claude' else 'Langfuse'),
                 balken=[] if z['usd'] is None else [balken('Anteil', _anteil(z['usd'], groesster))],
                 sort_wert=z['usd'], sort_zweit=z.get('tokens'))
         for (m, z), f in zip(modelle, mk['fenster_modelle'])],
        liste_titel='Alle Modelle (Balken: Anteil am größten Posten' + ohne_claude + ohne_uebrige + ')' +
                    (' · ' + claude_sperrgrund if claude_fehlt else ''), zaehler='Modellen',
        sortierungen=[sortierung('wert', 'Kosten, höchste zuerst'),
                      sortierung('zweit', 'Token, meiste zuerst'), NAMENSFOLGE],
        balken_titel='Wer trägt die Kosten' + ohne_uebrige + (' · ' + einschraenkung if claude_fehlt else ''),
        reihen=[dict(name=a, breite=_anteil(s, gesamt),
                     wert=usd(s, ' · '.join(dict.fromkeys(z['grund'] for z in je_anbieter[a]
                                                        if z['grund'])) or 'ohne Preis'))
                for a, s in sorted(summen.items(), key=lambda p: (p[1] is None, -(p[1] or 0), p[0]))],
        hinweise=[str(len(modelle)) + (' Modell' if len(modelle) == 1 else ' Modelle') +
                  (', davon ' + str(ohne) + ' ohne Preis' if ohne else ''), w['ohne_preis_text'] or '',
                  'ohne Mengenangabe: ' + w['ohne_menge_text'] if w['ohne_menge_text'] else '',
                  *modell_gruende, 'Anteile nur unter Claude',
                  'Wert zum Listenpreis, keine Rechnung.'])
    return dict(ke_woche=wo, ke_modelle=mk, lf0=lf)


def langfuse_details(daten):
    """W13 E6: Seiten ke_nein/ke_merge/ke_runden aus den gelieferten Kacheln und Zeilen.

    Aufgerufen vom Erzeuger nach der Schema-Pruefung; cockpit_quellen bleibt unveraendert.
    """
    kachelsatz = daten.get('kacheln')
    if not isinstance(kachelsatz, dict):
        return daten
    for ident, titel, liste in (('ke_nein', 'Nein-Quote der Prüfer', 'Urteile nach Ergebnis'),
                                ('ke_merge', 'Merge auf Anhieb grün', 'Anteil grüner Merge-Läufe je Tag (UTC)'),
                                ('ke_runden', 'Runden je Welle', 'Zahlen der Plan-Prüfung')):
        k = kachelsatz.get(ident)
        if k is None:
            continue
        fehler = k['fehler']
        zeilen = [] if fehler else k['zeilen']
        texte = [z['name'] + ': ' + str(z.get('wert', '')) for z in zeilen]
        eintraege, hinweise = [], texte[1:]  # W13 E6c: texte[0] steht in der Kernzahl.
        sortierungen = [NAMENSFOLGE]
        if fehler:
            hinweise = ['nicht abgerufen: ' + fehler]
        elif ident == 'ke_nein':
            urteile = daten['zahlen']['pruef_urteil_30d']['daten']
            summe = sum(r['count_count'] for r in urteile)
            woerter = {'GO': 'Ja', 'NO-GO': 'Nein', 'LAUF-FEHLER': 'Lauf abgebrochen',
                       'UNPARSBAR': 'Antwort nicht lesbar', 'BEFUND': 'nur Befund, kein Urteil'}
            for r in urteile:
                roh = r['stringValue']
                eintraege.append(eintrag(woerter.get(roh, roh or 'ohne Wert'),
                    deutsch(r['count_count']) + ' Urteile', sort_wert=r['count_count'],
                    balken=[balken('Anteil', _anteil(r['count_count'], summe))]))
            sortierungen.insert(0, sortierung('wert', 'Meiste zuerst'))
        elif ident == 'ke_merge':
            verlauf = k['verlauf']
            if verlauf['fehler']:
                hinweise = [*texte[1:], 'Verlauf nicht abgerufen: ' + verlauf['fehler']]
            for p in verlauf['punkte']:
                eintraege.append(eintrag(datum(p['tag']), deutsch(p['wert']) + ' %', sort_wert=p['wert'],
                    sort_name=p['tag'], schluessel=str(p['tag']), balken=[balken('grün', p['wert'])]))
            sortierungen = [sortierung('name', 'Neuester Tag zuerst', 'zeit'),
                            sortierung('wert', 'Höchster Anteil zuerst')]
        else:
            eintraege = [eintrag(z['name'], str(z.get('wert', ''))) for z in zeilen]
            hinweise = []
        karten = [kennzahl(titel, 'nicht abgerufen' if fehler else k['text'], texte[:1])]
        k['detail'] = seitendetail(karten, eintraege, liste_titel=liste, zaehler='Einträgen',
                                   sortierungen=sortierungen, hinweise=hinweise)
    return daten


PREIS_WARNUNG = 'neuer Preis wird noch eingerechnet'


def preisstand(p):
    """Listeninhalt ohne kontenabhaengige Anzeige; auch Hand-Aenderungen erkennen."""
    return {k: p[k] for k in ('lesbar', 'stand', 'posten', 'kurs', 'kursdatum')}


def preisteil_einsetzen(daten, p, *, nachrechnen, letzte_gute=False):
    """Gemeinsamer Dateischritt fuer Dienst und Sammler, ohne Quellenaufruf.

    letzte_gute: `daten` stammen nicht aus diesem Lauf. Ist dann nur die Liste
    gerade nicht lesbar, sagt das allein die Preiskachel; `preisliste`,
    Verhaeltnisse, Annahme und `rk_bringt` behalten den letzten guten Stand.
    """
    if letzte_gute and not p['lesbar']:
        daten['kacheln']['rk_zahlt'] = preiskachel(p, daten.get('konten_orca'))
        return
    daten['preisliste'] = p
    daten['kacheln']['rk_zahlt'] = preiskachel(p, daten.get('konten_orca'))
    if not p['lesbar']:
        # Derselbe Vertrag wie lesen(): ohne Liste kein Verhaeltnis und
        # keine Annahmerechnung, auch nicht versteckt in der Detailansicht.
        daten['verhaeltnisse'] = {}
        daten['annahme'] = None
        daten['kacheln']['rk_bringt'] = kacheln(daten)['rk_bringt']
    bringt = daten['kacheln']['rk_bringt']
    for hinweise in (bringt['pillen'], bringt['detail']['hinweise']):
        if nachrechnen and PREIS_WARNUNG not in hinweise:
            hinweise.append(PREIS_WARNUNG)
        elif not nachrechnen and PREIS_WARNUNG in hinweise:
            hinweise.remove(PREIS_WARNUNG)


def _preise_unlesbar():
    return {'lesbar': False, 'hinweis': 'Quelle nicht lesbar: Preisliste',
            'kosten': None, 'kurs': None, 'kursdatum': None, 'stand': None, 'posten': []}


def preisteil(*, jetzt=None, liste=None, konten=None, laden=None):
    """E8c Wirkung sofort: nur Liste/Monatskosten, nie Orca oder Langfuse.

    konten ist der letzte bekannte Sammler-Wert, None bedeutet unbekannt.
    Eine uebergebene Liste vermeidet ein zweites Lesen im vollen Lauf.
    Ohne laden wird unter dem Schreib-Schloss gelesen, damit kein offener
    Leser eine Eingabe scheitern laesst.
    """
    jetzt = datetime.now(rk.ANZEIGE_ZONE) if jetzt is None else jetzt.astimezone(rk.ANZEIGE_ZONE)
    heute = jetzt.date()
    try:
        liste = (laden or rk.lade_preisliste_gesperrt)() if liste is None else liste
        journal, kurs = liste['journal'], liste['kurs']
        kosten = rk.monatskosten(liste, heute.year, heute.month)
        if konten is not None:
            preise = rk.claude_preise(liste, heute)
            if konten > preise:
                kosten['gruende'].append(rk.konten_preise_text(konten, preise))
                kosten.update(belastbar=False, status_text='noch nicht belastbar')
        return {'lesbar': True, 'hinweis': '', 'kosten': kosten,
                'kurs': rk.KURS_USD_JE_EUR if kurs is None else kurs['usd_je_eur'],
                'kursdatum': rk.KURS_DATUM if kurs is None else kurs['datum'],
                'stand': journal[-1]['zeit'] if journal else None,
                'posten': ([dict(anbieter=a['anbieter'], art='Abo', name=a['bezeichnung'],
                                betrag=a['betrag'], ab=a['ab'], bis=a['bis']) for a in liste['abos']] +
                           [dict(anbieter=a['anbieter'], art='Aufladung', name='Aufladung',
                                 betrag=a['betrag'], ab=a['datum'], bis=None) for a in liste['aufladungen']])}
    except rk.QuelleNichtLesbar:
        return _preise_unlesbar()


def lesen(*, jetzt=None, ende=None):
    """Ein Budget fuer beide Langfuse-Teile; kein Netz ohne angeschlossenen Zugang."""
    import cockpit_quellen as cq
    jetzt = datetime.now(cv.ZONE) if jetzt is None else jetzt.astimezone(cv.ZONE)
    heute = jetzt.date()
    import cockpit_orca_limits as limits
    konten = limits.konten_zahl()
    # Die unabhaengige Orca-Abfrage verbraucht kein Langfuse-Budget.
    # Ein vom Aufrufer vorgegebenes Ende bleibt dessen verbindliche Frist.
    ende = monotonic() + cq.LF_BUDGET_S if ende is None else ende
    liste = None
    try:
        liste = rk.lade_preisliste_gesperrt()
        preise = preisteil(jetzt=jetzt, liste=liste, konten=konten)
    except rk.QuelleNichtLesbar:
        preise = _preise_unlesbar()
    c = cv.lesen(jetzt=jetzt)
    # E4e: ein gemeinsames Ende fuer abgeschlossene Ortszeit- und UTC-Tage.
    bis = min(c['letzter_voller_tag'] if c['lesbar'] else heute - TAG,
              jetzt.astimezone(timezone.utc).date() - TAG)
    von = bis - (rk.FENSTER_TAGE - 1) * TAG
    angeschlossen = all(os.environ.get(n, '').strip() for n in lm.UMGEBUNG)
    if angeschlossen:
        indiz = _indiz(jetzt, ende, von, bis, c)
        u = nv.lesen(jetzt=jetzt, ende=ende, bis=bis)
    else:
        u = {'lesbar': False, 'hinweis': 'nicht angeschlossen', 'tage': {}, 'heute': {},
             'modelle_ohne_preis': [], 'preis_stand': {}}
        indiz = _indiz_unlesbar('nicht angeschlossen' if c['lesbar'] else
                                'Indiz nicht abrufbar: Orca fehlt')
    auffaellig = indiz.get('auffaellige_tage', [])
    # Ein durch Langfuse widerlegter Nulltag ist keine belegte Claude-Null.
    # Nur die Projektion sperren, niemals die gespeicherten Orca-Daten aendern.
    nulltage = {t for t in auffaellig if t in c['tage']
                and math.fsum(w['tokens'] for w in c['tage'][t].values()) == 0}
    nullgruende = {t: datum(t) + ': Orca zählt 0, Langfuse zeigt Nutzung' for t in sorted(nulltage)}
    nullgrund = '; '.join(nullgruende.values())
    ct = {t: w for t, w in c['tage'].items() if t not in nulltage}
    ut = u['tage']
    fehlend = [t for t in _tage(von, bis) if t not in ct or t in c.get('fehlende_tage', [])]
    # E8b-6c: empfangene Nutzung widerlegt nur die Claude-Null; der Empfaenger
    # war dabei nachweislich an. Echte Orca-Luecken/andere Indizien bleiben.
    u_auffaellig = [t for t in auffaellig if t not in nulltage]
    u_fehlend = [t for t in fehlend if t not in nulltage]
    unbekannt = not indiz['lesbar']
    heute_gezaehlt = (c['lesbar'] and
                      datetime.fromisoformat(c['stand']).astimezone(cv.ZONE).date() >= heute)
    veraltet = ('Scan veraltet, Stand ' + datum(c['stand'])
                if c['lesbar'] and jetzt - datetime.fromisoformat(c['stand']) > TAG else '')
    claude = {'lesbar': c['lesbar'], 'hinweis': c['hinweis'], 'stand': c.get('stand'), 'veraltet': veraltet,
              'letzter_voller_tag': bis if c['lesbar'] else None,
              'heute_usd': (_preissumme(w['usd'] for w in c['heute']['modelle'].values())
                            if heute_gezaehlt else None),
              'text': (c['heute']['text'] if c['lesbar'] else None), 'fehlende_tage': fehlend if c['lesbar'] else [],
              'modelle_ohne_preis': c.get('modelle_ohne_preis', []),
              'pillen': [*c.get('pillen', []), *nullgruende.values()]}
    uebrige = {'lesbar': u['lesbar'], 'hinweis': u['hinweis'],
               'verbrauch_stand': u.get('stand') if u['lesbar'] else None,
               'stand': u.get('preis_stand', {}) if u['lesbar'] else None,
               'modelle_ohne_preis': u.get('modelle_ohne_preis', []),
               # Gesamtinventar bleibt erhalten; Kacheln nutzen token_arten_tage.
               'unbekannte_token_arten': sorted({
                   art for modelle in (*ut.values(), *u['zusaetzliche_tage'].values(),
                                        u['heute']['modelle'] if u['heute'] else {})
                   for w in modelle.values() for art in w.get('unbekannte_token_arten', {})
               }) if u['lesbar'] else [],
               'pillen': ['Tage in UTC', 'Vollständigkeit nicht geprüft'] if u['lesbar'] else []}
    # Additive Tageszuordnung fuer fenstertreue Token-Art-Hinweise.
    uebrige['token_arten_tage'] = {}
    if u['lesbar']:
        for t, modelle in {**ut, **u['zusaetzliche_tage'],
                          **({u['heute']['tag']: u['heute']['modelle']} if u['heute'] else {})}.items():
            arten = sorted({art for w in modelle.values()
                            for art in w.get('unbekannte_token_arten', {})})
            if arten:
                uebrige['token_arten_tage'][t.isoformat()] = arten
    # E8b-6b: additive, optionale Felder je Modell summieren; keine Schaetzung.
    for feld in ('cache_fehlt', 'aufschlag_offen_usd', 'aufschlag_unbekannt'):
        tagewerte = {}
        if u['lesbar']:
            for t, modelle in {**ut, **u['zusaetzliche_tage'],
                              **({u['heute']['tag']: u['heute']['modelle']} if u['heute'] else {})}.items():
                werte = [w.get(feld, 0) for w in modelle.values()]
                wert = math.fsum(werte) if feld == 'aufschlag_offen_usd' else sum(werte)
                if wert:
                    tagewerte[t.isoformat()] = wert
        uebrige[feld] = tagewerte
    verhaeltnisse = {}
    anbieter = (dict.fromkeys([*rk.BEKANNTE_ANBIETER, *(a['anbieter'] for a in liste['abos'])])
                if liste is not None else ())
    for a in anbieter:
        tage = ct if a == 'Claude' else ut
        _, ohne = _modelle(tage, von, bis)
        if a != 'Claude':
            ohne = sorted({m for t in _tage(von, bis) for m, w in tage.get(t, {}).items()
                           if w.get('anbieter') == a and ((w['usd'] is None and not w.get('ohne_menge', 0))
                                                          or w.get('ohne_preis', 0))})
        werte = [w for t in _tage(von, bis) for w in tage.get(t, {}).values()
                 if a == 'Claude' or w.get('anbieter') == a]
        nur_ohne_preis = (bool(ohne)
                          and not any(w['usd'] is not None and w['tokens'] > 0 for w in werte))
        tageswerte = _tageswerte(tage, von, bis, None if a == 'Claude' else a)
        # Unbepreiste Tage tragen keinen bekannten Betrag zur Teilsumme bei.
        # Nur echte Datenluecken gehen als None an den Rechenkern; die
        # Preisluecke sperrt das Verhaeltnis separat ueber modelle_ohne_preis.
        hat_tagesluecke = any(t not in tage for t in tageswerte)
        gegenwert = (None if nur_ohne_preis and not hat_tagesluecke else
                     {t: usd for t, usd in tageswerte.items() if usd is not None or t not in tage})
        wert = rk.verhaeltnis(liste, a, gegenwert,
                              (von, bis), fehlende_orca_tage=fehlend if a == 'Claude' else u_fehlend,
                              auffaellige_tage=auffaellig if a == 'Claude' else u_auffaellig,
                              modelle_ohne_preis=ohne,
                              indiz_unbekannt=unbekannt)
        ohne_menge = sum(w.get('ohne_menge', 0) for w in werte)
        aufrufe = sum(w.get('beobachtungen', 0) for w in werte)
        if a != 'Claude' and ohne_menge:
            hinweis = (str(ohne_menge) + (' Aufruf' if ohne_menge == 1 else ' Aufrufe') +
                       ' ohne Mengenangabe')
            if aufrufe and ohne_menge / aufrufe > OHNE_MENGE_ANTEIL:
                if wert['status'] in ('zahl', 'schaetzwert', 'nicht_belastbar'):
                    wert.update(wert=None, status='nicht_belastbar',
                                text='noch nicht belastbar, ' + hinweis)
                wert['gruende'].append(hinweis)
            else:
                wert['pillen'].append(hinweis)
        if a == 'Claude' and nulltage:
            wert['gruende'].append(nullgrund)
            wert['text'] += ' · ' + nullgrund
        verhaeltnisse[a] = {**wert, 'von': von, 'bis': bis}
    konten_hinweis = ('Konten-Vergleich nicht möglich: Orca-Kontenliste nicht lesbar'
                     if konten is None else '')
    neuer_preis = None
    if liste is not None and konten is not None:
        preise_bis = rk.claude_preise(liste, bis)
        preise_heute = rk.claude_preise(liste, heute)
        # Monats-Kachel wird ausschliesslich in preisteil berechnet.
        if konten > preise_bis:
            if konten <= preise_heute:
                # Der letzte volle Scan-Tag kann auch vor gestern liegen.
                neuer_preis = min((date.fromisoformat(a['ab']) for a, _, _ in
                    rk._aktive_eintraege(liste, 'Claude', (heute, heute))
                    if a['ab'] is not None and bis.isoformat() < a['ab'] <= heute.isoformat()),
                    default=None)
            if neuer_preis:
                grund = 'neuer Preis gilt erst seit ' + neuer_preis.strftime('%d.%m.%Y')
                w = verhaeltnisse['Claude']
                w.update(wert=None, status='nicht_belastbar',
                         text='noch nicht belastbar, ' + grund)
                w['gruende'] = [grund, *([nullgrund] if nulltage else [])]
                if nulltage:
                    w['text'] += ' · ' + nullgrund
            else:
                grund = rk.konten_preise_text(konten, preise_bis)
                verhaeltnisse['Claude']['pillen'].append(
                    grund + ' · Verhältnis zu hoch, falls das Konto bezahlt ist')
    if konten_hinweis and 'Claude' in verhaeltnisse:
        verhaeltnisse['Claude']['pillen'].append(konten_hinweis)
    annahme = (rk.annahme_weiteres_konto(liste, verhaeltnisse['Claude'], (von, bis), konten)
               if liste is not None else None)
    if neuer_preis:
        annahme = dict(gegenwert_eur=None, preis_eur=None,
                       text='Keine Annahmerechnung: neuer Preis gilt erst seit ' +
                       neuer_preis.strftime('%d.%m.%Y'))
    if liste is not None and nulltage:
        if annahme is None:
            annahme = dict(gegenwert_eur=None, preis_eur=None, text='Keine Annahmerechnung: ' + nullgrund)
        else:
            annahme['text'] += ' · ' + nullgrund

    def zusammen(start, stop, ctage, utage, vorwoche=None):
        # Null-Token-Zeilen sind kein bepreister Verbrauch. Nicht als Preisbeleg
        # an den Rechenkern geben, sonst ueberdecken sie unbepreiste Nutzung.
        def verbrauch(tage):
            return {t: {m: w for m, w in modelle.items()
                        if w['tokens'] > 0 or w.get('ohne_preis', 0) or w.get('ohne_menge', 0)}
                    for t, modelle in tage.items()}
        cm, co = _modelle(verbrauch(ctage), start, stop)
        um, uo = _modelle(verbrauch(utage), start, stop)
        luecken = [t for t in _tage(start, stop) if t not in ctage]
        if not c['lesbar']:
            luecken = _tage(start, stop)
        summe = rk.summe_kacheln(cm, vorwoche, um,
                               auffaellige_tage=[t for t in u_auffaellig if start <= t <= stop],
                               modelle_ohne_preis=co + uo, fehlende_orca_tage=luecken,
                               indiz_unbekannt=unbekannt, uebrige_unlesbar=not u['lesbar'],
                               fehlende_uebrige_tage=[t for t in _tage(start, stop) if t not in utage],
                               modelle_ohne_menge=[m for tage in (ctage, utage)
                                   for t in _tage(start, stop) for m, w in tage.get(t, {}).items()
                                   if w.get('ohne_menge', 0)])
        mengenlose = {m for tage in (ctage, utage) for t in _tage(start, stop)
                      for m, w in tage.get(t, {}).items() if w.get('ohne_menge', 0)}
        summe['ohne_menge_text'] = (str(len(mengenlose)) + (' Modell' if len(mengenlose) == 1 else ' Modelle')
                                   if mengenlose else '')
        ufehlend = [t for t in _tage(start, stop) if t not in utage]
        summe['claude_grund'] = (c['hinweis'] if not c['lesbar'] else
            'noch nicht belastbar, Orca-Tag fehlt (' + rk._tagesbereiche(luecken) + ')' if luecken else
            _mengengruende(ctage, start, stop))
        nullhinweis = '; '.join(g for t, g in nullgruende.items() if start <= t <= stop)
        if nullhinweis:
            summe['claude_grund'] += ' · ' + nullhinweis
            summe['summe_text'] += ' · ' + nullhinweis
        summe['uebrige_usd'] = None if not u['lesbar'] or ufehlend else _preissumme(um.values())
        summe['uebrige_grund'] = (u['hinweis'] if not u['lesbar'] else
            'noch nicht belastbar, Tage der übrigen Anbieter fehlen (' + rk._tagesbereiche(ufehlend) + ')'
            if ufehlend else _mengengruende(utage, start, stop))
        return summe

    def tagesgrund(quelle, tage, tag):
        return (quelle['hinweis'] if not quelle['lesbar'] else 'Tag fehlt' if tag not in tage
                else _mengengruende(tage, tag, tag))

    wvon = bis - (WOCHE - 1) * TAG
    vvon, vbis = wvon - WOCHE * TAG, bis - WOCHE * TAG
    _, vorwoche_ohne_preis = _modelle(ct, vvon, vbis)
    vorwoche = (None if vorwoche_ohne_preis else
                _summe(list(_tageswerte(ct, vvon, vbis).values())))
    woche = zusammen(wvon, bis, ct, ut, vorwoche)
    woche.update(von=wvon, bis=bis, claude_vorwoche_usd=vorwoche,
                 reihe=[{'tag': t, 'claude_usd': _tageswerte(ct, t, t)[t],
                         'uebrige_usd': _tageswerte(ut, t, t)[t] if u['lesbar'] else None,
                         'ohne_preis': bool(_modelle(ct, t, t)[1] or _modelle(ut, t, t)[1]),
                         'claude_grund': tagesgrund(c, ct, t), 'uebrige_grund': tagesgrund(u, ut, t)}
                        for t in _tage(bis - (REIHE - 1) * TAG, bis)])
    ch = {heute: c['heute']['modelle']} if heute_gezaehlt else {}
    heute_abrufbar = u['lesbar'] and bool(u['heute'])
    utc_heute_begonnen = heute_abrufbar and u['heute']['tag'] == heute
    uh = {heute: u['heute']['modelle']} if utc_heute_begonnen else {}
    heute_summe = zusammen(heute, heute, ch, uh)
    if u['lesbar'] and not utc_heute_begonnen:
        grund = ('heute noch nicht begonnen (UTC)' if heute_abrufbar else 'heute nicht abrufbar')
        hinweis = 'übrige Anbieter: ' + grund
        heute_summe.update(erfasst_usd=None, uebrige_usd=None, pille=hinweis,
                           summe_text=hinweis, uebrige_grund=hinweis)
    if not heute_gezaehlt and c['lesbar']:
        heute_summe['claude_grund'] = 'heute noch nicht gezählt'
    woche['heute'] = {**heute_summe, 'tag': heute,
                       'text': 'heute bisher' if heute_gezaehlt else 'heute noch nicht gezählt'}
    modelle = {}
    doppelte = set(_modelle(ct, wvon, bis)[0]) & set(_modelle(ut, wvon, bis)[0])
    for tage, anbieter in ((ct, 'Claude'), (ut, None)):
        summen, _ = _modelle(tage, wvon, bis)
        gesperrt = any(t not in tage for t in _tage(wvon, bis))
        sperrgrund = woche['claude_grund'] if anbieter == 'Claude' else woche['uebrige_grund']
        for m, usd in summen.items():
            a = anbieter or next(w['anbieter'] for t in _tage(wvon, bis)
                                 for name, w in tage.get(t, {}).items() if name == m)
            kennung = m + ' · ' + a if m in doppelte else m
            token_summe = math.fsum(tage[t][m]['tokens'] for t in _tage(wvon, bis) if m in tage.get(t, {}))
            menge_fehlt = any(tage[t][m].get('ohne_menge', 0)
                              for t in _tage(wvon, bis) if m in tage.get(t, {}))
            modelle[kennung] = {'usd': None if gesperrt else usd, 'anbieter': a,
                          'grund': sperrgrund if gesperrt else _mengengruende(
                              {t: {m: werte[m]} for t, werte in tage.items() if m in werte}, wvon, bis),
                          'tokens': None if gesperrt or (token_summe == 0 and menge_fehlt) else token_summe,
                          'anteil': woche['claude_anteile'].get(m) if a == 'Claude' and not gesperrt else None}
    daten = {'konten_orca': konten, 'preisliste': preise, 'claude': claude, 'uebrige': uebrige, 'indiz': indiz,
             'verhaeltnisse': verhaeltnisse, 'annahme': annahme, 'woche': woche, 'modelle': modelle}
    daten['kacheln'] = kacheln(daten, jetzt=jetzt)
    if konten_hinweis:
        for ident in ('rk_bringt',):
            daten['kacheln'][ident]['pillen'].append(konten_hinweis)
            daten['kacheln'][ident]['detail']['hinweise'].append(konten_hinweis)
    return _json_daten(daten)


def main():
    print(json.dumps(lesen(), ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
