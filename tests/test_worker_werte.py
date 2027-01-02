"""Kunstwerte unter tmp_path sowie rein lesende Pruefung der ausgelieferten Muster.

Naechste vorhandene Tests: test_worker_werte_beispiele.py Beispiele 1/2/4/5.
Hier zusaetzlich die Modul-Fehler, Maskierung, Pfadgrenzen und leere/kaputte Dateien.
"""
import importlib.util
import json
import re
import sys

import pytest

import test_worker_werte_beispiele as ex

welt = ex.welt


def text_orte(tmp_path, monkeypatch):
    """Zwei Fassungen und echte, abgeschirmte Rechner-Einstellung; nur Code-Ort ersetzt."""
    from pathlib import Path
    from types import SimpleNamespace
    import ablage_zustand
    import worker_werte
    from scripts import worker_werte as paket
    w = SimpleNamespace(werkstatt=tmp_path / 'werkstatt', werkzeug=tmp_path / 'werkzeug')
    for root in (w.werkstatt, w.werkzeug):
        (root / 'docs/worker').mkdir(parents=True)
    w.rechner = Path(ablage_zustand.pfad('worker_werte_rechner.json'))
    w.rechner.parent.mkdir(parents=True, exist_ok=True)
    w.rechner.write_text(json.dumps({'version': 1, 'werte': {}, 'text_ort': 'werkzeug'}), encoding='utf-8')
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(w.werkstatt))
    for m in {worker_werte, paket}:
        monkeypatch.setattr(m, '__file__', str(w.werkzeug / 'scripts/worker_werte.py'))
    return w


# Naechster: test_kaputte_datei_und_unbekannter_name_brechen_ab prueft Werte, nicht text_ort.
# Plan U6, Testliste | „Tippfehler gilt still als „wie bisher““.
@pytest.mark.parametrize('wert', ['tippfehler', '', None, [], {}])
def test_text_ort_tippfehler_bricht_ab(tmp_path, monkeypatch, wert):
    import worker_werte as ww
    w = text_orte(tmp_path, monkeypatch)
    w.rechner.write_text(json.dumps({'version': 1, 'werte': {}, 'text_ort': wert}), encoding='utf-8')
    (w.werkstatt / 'docs/worker/probe.md').write_text('alt', encoding='utf-8')
    with pytest.raises(ww.WorkerFehler) as e:
        ww.lesen('probe.md')
    assert all(t in str(e.value) for t in (str(w.rechner), 'text_ort', 'werkstatt', 'werkzeug'))


# Naechster: test_ausgeben_schreibt_bei_fehlendem_wert_keine_datei prueft Wertefehler, nicht Ortswahl.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_werkzeug_lesen_nimmt_code_wurzel(tmp_path, monkeypatch):
    import worker_werte as ww
    w = text_orte(tmp_path, monkeypatch)
    for root, text in ((w.werkstatt, 'alt'), (w.werkzeug, 'neu')):
        (root / 'docs/worker/probe.md').write_text(text, encoding='utf-8')
    assert ww.lesen('probe.md') == 'neu'
    ziel = tmp_path / 'ausgabe.md'
    assert ww.main(['ausgeben', 'probe.md', '--ziel', str(ziel)]) == 0
    assert ziel.read_text(encoding='utf-8') == 'neu'
    assert ww.lesen('probe.md', w.werkstatt) == 'alt'


@pytest.fixture(autouse=True)
def import_zustand(monkeypatch):
    # Die isolierte Skriptkopie ergaenzt beim Import ihren scripts-Ort (H4).
    monkeypatch.setattr(sys, 'path', list(sys.path))


def modul(welt, **vorgaben):
    return ex.modul(ex.werkzeug(welt, **vorgaben))


# Naechster: test_text_ohne_platzhalter_oeffnet_keine_wertedatei prueft Kunsttext,
# nicht fehlende/kaputte ausgelieferte Dateien oder deren echte Leser.
# Plan Teil 4, Tests je Etappe | „`ks-bau` allein mit neutralen Vorgabewerten“.
def test_ausgelieferte_muster_bestehen_ihre_leser(monkeypatch):
    from scripts import worker_werte as ww
    from scripts import worker_newsfeed as nf
    from scripts import programm_liste as pl

    # Keine Rechner-Datei, auch wenn auf dem ausfuehrenden Rechner eine liegt.
    monkeypatch.setattr(ww, 'laden', lambda *a, **k: pytest.fail('Wertedatei geoeffnet'))
    texte = {name: ww.lesen(name, wurzel=ex.REPO) for name in (
        'newsfeed.beobachtung.json', 'newsfeed.suche.md', 'newsfeed.themen.md',
        'programm_quellen.json', 'regeln-urteil.md')}
    assert nf.beobachtung_pruefen(json.loads(texte['newsfeed.beobachtung.json']))
    # Markdown-Leser in worker_start/worker_regeln lesen freien UTF-8-Text;
    # kein eigener Wortlaut-Vertrag und kein Modell-/Netz-Aufruf.
    for name in ('newsfeed.suche.md', 'newsfeed.themen.md', 'regeln-urteil.md'):
        assert texte[name].strip(), name
    # Derselbe JSON-/Zuordnungsweg wie sammeln(), jede ausgelieferte Zuordnung
    # wird verwendet; kein lokales Inventar und kein Registerabruf erforderlich.
    zuordnung = json.loads(texte['programm_quellen.json'])
    assert isinstance(zuordnung, dict) and zuordnung
    inv = {'programme': [{'name': name, 'art': 'werkzeug-cli', 'quelle': None}
                         for name in zuordnung], 'warnungen': []}
    pl.quellen_aufloesen(inv, None, zuordnung)
    for p in inv['programme']:
        quelle = zuordnung[p['name']]
        assert p['quelle'] == ({k: v for k, v in quelle.items() if k != 'grund'}
                               if quelle['art'] is not None else None)


def grundkopie_klone(tmp_path, monkeypatch):
    # Die Grundkopie-Werte kommen allein aus KS_SYSTEM_ORT: Wegwerf-Ort mit zwei Klonen statt des Rechners.
    for teil in ('Bau_System', 'Bau_System.fremd/ks-bau/_haupt'):
        (tmp_path / teil / '.git').mkdir(parents=True)
    monkeypatch.setenv('KS_SYSTEM_ORT', str(tmp_path))


# Naechster: Aufgaben-Lesertest prueft XML, nicht die sieben Bot-Dateien.
# Plan Teil 4 | „`ks-bau` allein mit neutralen Vorgabewerten“.
def test_ausgelieferte_bots_sind_mit_vorgaben_lesbar(tmp_path, monkeypatch):
    from scripts import worker_werte as ww

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    grundkopie_klone(tmp_path, monkeypatch)
    namen = json.loads((ex.REPO / 'config/worker_werte.json').read_bytes())['werte']
    # V7-Begruendung: BOT_ORT_BASH steht unzitiert in Bash-Regeln; der Kunstwert hat
    # seit der Pfad-Formpruefung (Plan U5b) kein Leerzeichen mehr, keine Pruefung gelockert.
    ex.werte(tmp_path / 'ablage_zustand/worker_werte_rechner.json',
             **{n: ('//z/Kunst Ort' if n.endswith('_RECHTE') else
                    'Z:/Kunst_Ort' if n == 'BOT_ORT_BASH' else 'Kunst-' + n)
                for n, e in namen.items() if e['vorgabe'] is None and n not in ww.GRUNDKOPIE_NAMEN})
    erwartet = {n + '.SOUL.md' for n in ('ks-chef', 'ks-review', 'ks-spaeher', 'ks-waechter')}
    erwartet |= {n + '.settings.json' for n in ('ks-chef', 'ks-spaeher', 'ks-waechter')}
    ordner = ex.REPO / 'docs/worker/bots'
    assert {p.name for p in ordner.iterdir()} == erwartet
    for name in sorted(erwartet):
        text = ww.lesen('bots/' + name, wurzel=ex.REPO)
        assert text.strip() and '@@{' not in text, name
        if name.endswith('.json'):
            rechte = json.loads(text)['permissions']
            assert all(isinstance(rechte[k], list) and rechte[k] for k in ('allow', 'deny')), name


# Naechster: test_ausgelieferte_bots_sind_mit_vorgaben_lesbar prueft nur Lesbarkeit und
# nichtleere Listen, nicht das Recht auf den Ideen-Eingang.
# Bauplan 6073, Bau (E1) | „unter `allow`, sonst nichts: `"Read(@@{IDEEN_EINGANG_RECHTE}/**)",`“.
def test_ideen_eingang_liest_nur_der_spaeher(tmp_path, monkeypatch):
    from scripts import worker_werte as ww

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    grundkopie_klone(tmp_path, monkeypatch)
    namen = json.loads((ex.REPO / 'config/worker_werte.json').read_bytes())['werte']
    werte = {n: ('//z/Kunst Ort' if n.endswith('_RECHTE') else
                 'Z:/Kunst_Ort' if n == 'BOT_ORT_BASH' else 'Kunst-' + n)
             for n, e in namen.items() if e['vorgabe'] is None and n not in ww.GRUNDKOPIE_NAMEN}
    pfad = '//z/Kunst Ordner/Ideen-Eingang'
    werte['IDEEN_EINGANG_RECHTE'] = pfad
    ex.werte(tmp_path / 'ablage_zustand/worker_werte_rechner.json', **werte)
    for bot in ('ks-chef', 'ks-spaeher', 'ks-waechter'):
        rechte = json.loads(ww.lesen(f'bots/{bot}.settings.json', wurzel=ex.REPO))['permissions']
        treffer = [r for r in rechte['allow'] if pfad in r]
        if bot == 'ks-spaeher':
            assert treffer == [f'Read({pfad}/**)']
            assert {'Write', 'Edit'} <= set(rechte['deny'])
        else:
            assert treffer == [], bot


# Naechster: test_ausgelieferte_muster_bestehen_ihre_leser prueft keine Auftragskoepfe.
# Plan Teil 4, Tests je Etappe: ks-bau allein mit neutralen Vorgabewerten.
def test_ausgelieferte_auftraege_sind_mit_vorgaben_lesbar(tmp_path, monkeypatch):
    from scripts import worker_werte as ww
    import worker_start as ws

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    grundkopie_klone(tmp_path, monkeypatch)
    # Tickets/Pfade sind bewusst ohne Vorgabe: ausschliesslich Kunstwerte.
    ex.werte(tmp_path / 'ablage_zustand/worker_werte_rechner.json',
             FIXDIENST_TICKET='4711', MANAGER_TICKET='4712',
             SPIELWISSEN_TICKET='4713', TEMP_RAEUM_ORT=r'Z:\Probe',
             BERICHT_TICKET='4714', WERKSTATT_NAME='beispiel-werkstatt',
             NEWSFEED_TICKET='4715', TICKET_REPO='beispiel-konto/tickets',
             TICKET_KONTO='beispiel-konto', WERKZEUG_REPO='beispiel-konto/werkzeug',
             BOT_ORT_BASH='Z:/Kunst_Ort', SPIEL_REPO_1='Spiel-Eins',
             SPIEL_REPO_2='Spiel-Zwei', SPIEL_TITEL_2='Spiel Zwei',
             ERNTE_TICKET='4716', ERNTE_STAND_SPIEL_1='a123456',
             ERNTE_STAND_SPIEL_2='b123456', ERNTE_STAND_PAPIER='c123456',
             ERNTE_PROJEKTE='`Spiel-Eins`, `Spiel-Zwei`, `beispiel-projekt`',
             IDEEN_EINGANG_ORT='Z:/Kunst Ort/Ideen-Eingang')
    for routine in ('wackler', 'runner', 'schlange', 'prueftermin', 'fixdienst',
                    'orte-bericht', 'orte-raeumen', 'spielwissen',
                    'deadcode', 'systemzustand', 'pakete', 'pr-tag', 'regeln', 'vorschlaege',
                    'newsfeed', 'neuerungen'):
        text = ww.lesen(routine + '.md', wurzel=ex.REPO)
        assert '@@{' not in text
        kopf = ws.auftrag_parsen(text, routine)
        assert kopf['routine'] == routine and kopf['prosa']
        if 'meldeziel' in kopf:
            assert kopf['meldeziel'] in ('4711', '4713')
    # Paar-Auftrag und drei Bot-Prompts ohne Starter-Kopf: nur offene Luecken pruefen.
    for name in ('regeln-paare.md', 'morgen-briefing.md', 'neuerungen-prompt.md',
                 'spiele-ernte.md'):
        text = ww.lesen(name, wurzel=ex.REPO)
        assert text.strip() and '@@{' not in text, name


# Naechster: test_ausgelieferte_muster_bestehen_ihre_leser prueft Beobachtung,
# nicht die zwei ausgelieferten Konfig-Beispiel-Listen.
# Plan Teil 4, Entscheide zu U5 | „in `ks-bau` liegt ein kurzes neutrales Beispiel unter eigenem Namen“.
def test_beispiel_listen_bestehen_die_newsfeed_pruefung():
    from scripts import worker_newsfeed as nf

    ordner = ex.REPO / 'docs/worker'
    repos = json.loads((ordner / 'newsfeed.repos.beispiel.json').read_bytes())
    quellen = json.loads((ordner / 'newsfeed.quellen.beispiel.json').read_bytes())
    # Derselbe lokale Formvertrag wie im Betrieb, ohne Abruf oder Modell.
    nf.pruefe_konfig(repos, quellen)
    assert 3 <= len(quellen['quellen']) <= 5
    assert all(q['art'] == 'feed' for q in quellen['quellen'])
    assert quellen['hinweis'].strip()
    assert repos['konten'] == ['beispiel-konto']
    assert repos['haupt_repo'] == 'beispiel-konto/beispiel-repo'
    assert repos['ideen_sammel_ticket'] == 4711


# Naechster: test_beispiel_listen_bestehen_die_newsfeed_pruefung prueft
# Feed-Listen, nicht Zeitplan/Karte oder versehentlich eingeschaltete Eintraege.
# Plan U5d, Tests (zwei) | „Beide Beispiele bestehen ihre echten Prüfungen“.
def test_beispiel_zeitplan_und_liste_bestehen_ihre_pruefung():
    import worker_tafel as wt
    from scripts import worker_automationen as wa
    from scripts import routinen_karte as rk

    ordner = ex.REPO / 'docs/worker'
    pfad = ordner / 'zeitplan.beispiel.json'
    plan = wt.zeitplan_lesen(pfad)
    assert wa.plan_lesen(pfad) == plan
    assert 'quellen' not in plan
    assert set(plan['chats']) == {'system', 'newsfeed'}
    assert all(chat['ticket'] is None for chat in plan['chats'].values())
    for abschnitt in ('routinen', 'wachen', 'externe'):
        assert plan[abschnitt], abschnitt
        assert all(e.get('aktiv') is False for e in plan[abschnitt]), abschnitt
    assert all('<Hauptordner>' in r['befehl'] for r in plan['routinen'])
    liste = json.loads((ordner / 'routinen_ausserhalb.beispiel.json').read_bytes())
    assert rk.karte_pruefen(liste) == liste
    assert 1 <= len(liste) <= 2
    assert all(e['ticket'] == 'offen' for e in liste)
    assert all(e['welt'] == 'windows' and e['lesen'].startswith('KS')
               and e['angekuendigt'] is True for e in liste)


# Naechster: test_ausgelieferte_auftraege_sind_mit_vorgaben_lesbar prueft
# die Auftragskoepfe, nicht den Gleichstand mit dem Zeitplan-Beispiel.
# Plan U5d, Wer pflegt | „Wer in `ks-bau` eine Routine dazunimmt, im selben Antrag; Test 2 erzwingt es.“
def test_beispiel_zeitplan_nennt_jede_routine():
    import worker_start as ws

    ordner = ex.REPO / 'docs/worker'
    erwartet = set(ws.GEKAPSELTE_ROUTINEN)
    for datei in ordner.glob('*.md'):
        erwartet.update(re.findall(r'^routine:\s*([a-z0-9_-]+)\s*$',
                                   datei.read_text(encoding='utf-8'), re.MULTILINE))
    plan = json.loads((ordner / 'zeitplan.beispiel.json').read_bytes())
    namen = [r['routine'] for r in plan['routinen']]
    assert len(namen) == len(set(namen)), 'Routine doppelt'
    assert set(namen) == erwartet


# Naechster: test_wert_wird_in_xml_und_json_maskiert prueft Maskierung,
# nicht unwirksame Sperrpfade. Plan U5a: Formpruefung der Sperr-Pfade.
@pytest.mark.parametrize('name', ['BOT_ORT_RECHTE', 'WEITERER_RECHTE', 'BOT_ORT_BASH'])
@pytest.mark.parametrize('ungueltig', ['X:\\Probe', 'relativ/Probe', '//x/Probe/', 'X:/Probe/', '//xx/Probe', '//x/', '//x/Probe//Teil'])
def test_sperr_pfade_brauchen_die_rechte_form(welt, name, ungueltig):
    m = modul(welt, **{name: None, 'TEXT': 'neutral'})
    ex.werte(welt.rechner, **{name: ungueltig})
    # Unbenutzte Pfade duerfen einen unabhaengigen Auftrag nicht sperren.
    assert m.einsetzen('@@{TEXT}', 'probe.md') == 'neutral'
    with pytest.raises(m.WorkerFehler) as fehler:
        m.einsetzen('@@{' + name + '}', 'probe.json')
    assert name in str(fehler.value)
    assert ('X:/' if name == 'BOT_ORT_BASH' else '//x/') in str(fehler.value)
    gut = 'X:/Probe/Teil' if name == 'BOT_ORT_BASH' else '//x/Probe/Teil'
    ex.werte(welt.rechner, **{name: gut})
    assert m.einsetzen('@@{' + name + '}', 'probe.json') == gut


# Naechster: test_sperr_pfade_brauchen_die_rechte_form prueft die Grobform,
# nicht Punkt-Teilstuecke und Rand-Leerzeichen.
# Plan U5b | „die Formprüfung der Sperr-Pfade für die Rechte-Dateien“.
# Werte in der passenden Grobform (U5b-Nachbesserung): die alte Grobform-Pruefung
# von test_sperr_pfade_brauchen_die_rechte_form darf sie nicht schon abfangen,
# sonst bleibt die neue Punkt-/Rand-Leerzeichen-/End-Punkt-Pruefung ungetestet.
_U5B_SCHLECHT = ('Probe/../Oben', './Probe', 'Probe/./Oben', ' Probe', 'Probe ', 'Probe.')
@pytest.mark.parametrize('name,schlecht',
                         [('BOT_ORT_BASH', 'X:/' + s) for s in _U5B_SCHLECHT]
                         + [('WEITER_RECHTE', '//x/' + s) for s in _U5B_SCHLECHT])
def test_pfad_werte_ohne_punkt_ordner_und_rand_leerzeichen(welt, name, schlecht):
    m = modul(welt, **{name: None, 'TEXT': 'neutral'})
    ex.werte(welt.rechner, **{name: schlecht})
    with pytest.raises(m.WorkerFehler) as fehler:
        m.einsetzen('@@{' + name + '}', 'probe.json')
    assert name in str(fehler.value)
    assert ('X:/Ordner' if name == 'BOT_ORT_BASH' else '//x/Ordner') in str(fehler.value)


# Naechster: test_pfad_werte_ohne_punkt_ordner_und_rand_leerzeichen prueft Punkt-Teilstuecke
# und Rand-Leerzeichen, nicht Leerzeichen mitten im Teilstueck.
# Plan U5b | „die Formprüfung der Sperr-Pfade für die Rechte-Dateien“.
def test_pfad_leerzeichen_mitte_bash_nein_rechte_ja(welt):
    m = modul(welt, BOT_ORT_BASH=None, WEITER_RECHTE=None, TEXT='neutral')
    ex.werte(welt.rechner, BOT_ORT_BASH='X:/Pro be', WEITER_RECHTE='//x/Kunst Ort')
    with pytest.raises(m.WorkerFehler) as fehler:
        m.einsetzen('@@{BOT_ORT_BASH}', 'probe.json')
    assert 'BOT_ORT_BASH' in str(fehler.value) and 'X:/Ordner' in str(fehler.value)
    assert m.einsetzen('@@{WEITER_RECHTE}', 'probe.json') == '//x/Kunst Ort'


AUFGABEN = tuple(name + '.task.xml' for name in (
    'deadcode', 'herzschlag_anmeldung', 'modell_hinweise', 'neuerungen', 'newsfeed',
    'pakete', 'pr-tag', 'regeln', 'systemzustand', 'vorschlaege', 'wackler'))


# Naechster: test_wert_wird_in_xml_und_json_maskiert prueft nur Kunst-XML.
# Plan Teil 4, Tests je Etappe | „`ks-bau` allein mit neutralen Vorgabewerten“.
def test_ausgelieferte_aufgaben_ergeben_mit_vorgaben_gueltige_vorlagen(tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET
    from scripts import worker_werte as ww

    # Ohne Zugriff auf echte Rechnerwerte: ausschliesslich null-Namen ergaenzen.
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    liste = json.loads((ex.REPO / 'config/worker_werte.json').read_bytes())['werte']
    kunstwerte = {'BERICHT_TICKET': '4711', 'NEWSFEED_TICKET': '4712',
                 'ORCA_BIN': r'C:\Beispiel\orca.exe'}
    # U4: Weitere null-Namen betreffen nur Bots; hier weiterhin alle Aufgaben-Namen pruefen.
    genutzt = set().union(*(ww.WorkerTemplate(p.read_text(encoding='utf-8')).get_identifiers()
                            for p in (ex.REPO / 'docs/worker').glob('*.task.xml')))
    fehlt = {n for n in genutzt if liste[n]['vorgabe'] is None}
    assert fehlt <= kunstwerte.keys(), 'Neuer null-Name braucht einen Kunstwert im Test'
    ex.werte(tmp_path / 'ablage_zustand/worker_werte_rechner.json',
             **{n: kunstwerte[n] for n in fehlt})
    ns = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
    aufgaben = sorted((ex.REPO / 'docs/worker').glob('*.task.xml'))
    assert set(AUFGABEN) <= {p.name for p in aufgaben}, 'Bekannte Aufgaben fehlen'
    for datei in aufgaben:
        name = datei.name
        text = ww.lesen(name, wurzel=ex.REPO)
        assert '@@{' not in text, name
        assert '{KS_SYSTEM_ORT}' in text, name
        root = ET.fromstring(text)
        assert root.tag == '{' + ns['t'] + '}Task', name
        for cwd in root.findall('.//t:WorkingDirectory', ns):
            assert cwd.text.startswith('{KS_SYSTEM_ORT}\\'), name
        assert root.findall('.//t:StartBoundary', ns), name


# Naechster: test_kaputte_datei_und_unbekannter_name_brechen_ab prueft Kunstlisten,
# nicht die Vollstaendigkeit der ausgelieferten Namensliste (beide Richtungen).
# Plan Teil 4, Tests je Etappe | „Test hängt an Werkstatt-Werten“.
def test_jede_luecke_ist_in_der_namensliste():
    from scripts import worker_werte as ww

    namen = json.loads((ex.REPO / 'config/worker_werte.json').read_bytes())['werte']
    benutzt = set()
    for datei in (ex.REPO / 'docs/worker').rglob('*'):
        if not datei.is_file():
            continue
        roh = datei.read_bytes()
        if b'@@{' not in roh:
            continue
        template = ww.WorkerTemplate(roh.decode('utf-8'))
        assert template.is_valid(), str(datei)
        benutzt.update(template.get_identifiers())
    assert benutzt, 'Ausgelieferte Aufgaben brauchen eigene Werte als Luecken'
    assert benutzt == set(namen), (benutzt - set(namen), set(namen) - benutzt)


# Naechster: Beispiel 1; hier auch direkter expliziter wurzel-Pfad.
# Plan U1 Beispiel 1 | „ist das Ergebnis Zeichen für Zeichen der ursprüngliche Text“.
@pytest.mark.parametrize('ende', ['\n', '\r\n', ''])
def test_muster_ergibt_ausgangsdatei_byte_gleich(welt, ende):
    m = modul(welt, NAME=None)
    ex.werte(welt.rechner, NAME='Erika Beispiel-Müller $x')
    ex.vorlage(welt, 'probe.md', 'Grüße @@{NAME}' + ende)
    assert m.lesen('probe.md', welt.werkstatt).encode('utf-8') == ('Grüße Erika Beispiel-Müller $x' + ende).encode('utf-8')


# Naechster: Beispiel 2; hier direkt einsetzen() statt nur lesen/CLI.
# Plan U1 Beispiel 2 | „nennt beide Namen und die Datei zum Eintragen“.
def test_fehlende_und_leere_werte_nennt_alle_namen(welt):
    m = modul(welt, DA=None, FEHLT=None, LEER=None, LEERRAUM=None)
    ex.werte(welt.rechner, DA='Probe', LEER='', LEERRAUM=' \t ')
    with pytest.raises(m.WorkerFehler) as e:
        m.einsetzen('@@{DA} @@{FEHLT} @@{LEER} @@{LEERRAUM}', 'quelle.md')
    assert all(n in str(e.value) for n in ('FEHLT', 'LEER', 'LEERRAUM', 'quelle.md', str(welt.rechner)))


# V7-Begruendung (Auftrag R3): Meldungen nur strukturell (Datei/Zeile/Anzahl),
# nicht wortgetreu pruefen; Fehlerklassen, Exitwerte, Bytes und Fallauswahl bleiben.
# Die abgenommenen Beispiele sichern die fachlichen Meldungs-Zusagen unveraendert.
# Naechster: Beispiel 2 prueft fehlende gueltige Namen, keine Syntaxfehler.
# Plan U1 Bauteil | „@@{ mit anderem Inhalt ist ein Fehler“.
@pytest.mark.parametrize('text', ['@@{klein}', '@@{', '@@{NAME-NEIN}', '@@{}'])
def test_tippfehler_im_platzhalter_bricht_ab(welt, text):
    m = modul(welt)
    with pytest.raises(m.WorkerFehler, match='probe.md'):
        m.einsetzen(text, 'probe.md')


# Naechster: Beispiel 5 hat fehlende Datei, hier kaputte Dateien UND Zugriffssperre.
# Plan U1 Beispiel 5 | „dann läuft alles wie heute“.
def test_text_ohne_platzhalter_oeffnet_keine_wertedatei(welt, monkeypatch):
    m = modul(welt)
    ex.schreibe(welt.rechner, b'{kaputt')
    ex.schreibe(m.VORGABE, b'{kaputt')
    monkeypatch.setattr(m, 'laden', lambda *a, **k: pytest.fail('Wertedatei geoeffnet'))
    text = 'Grüße\r\n@@ -1 +1 @@ @@NAME {KS_SYSTEM_ORT}\n'
    ex.vorlage(welt, 'probe.md', text)
    # U6: expliziter Ort isoliert Werte-Ersetzung von der neuen Schalter-Pruefung.
    # Kaputte Rechner-Datei ohne expliziten Ort muss nun abbrechen (Plan Technik 1).
    assert m.lesen('probe.md', wurzel=welt.werkstatt) == text
    with pytest.raises(m.WorkerFehler, match='Kaputte Werte-Datei'):
        m.lesen('probe.md')


# Naechster: Beispiel 2 nur fehlende Werte, keine kaputte Form oder unbekannte Schluessel.
# Plan U1 Bauteil | „Kaputte Datei oder Name, den die Vorgabe-Liste nicht kennt: Abbruch.“
def test_kaputte_datei_und_unbekannter_name_brechen_ab(welt):
    m = modul(welt, NAME='neutral')
    for roh in (b'{kaputt', b'[]', b'{"version":2,"werte":{}}',
                b'{"version":1,"werte":{"FALSCH":"x"}}',
                b'{"version":1,"werte":{"NAME":"a\\nb"}}',
                b'{"version":1,"werte":{"NAME":42}}',
                b'{"version":1,"werte":{"NAME":"@@{NAME}"}}'):
        ex.schreibe(welt.rechner, roh)
        with pytest.raises(m.WorkerFehler):
            m.einsetzen('@@{NAME}', 'probe.md')
    ex.werte(welt.rechner, NAME='Probe')
    ex.schreibe(m.VORGABE, b'{kaputt')
    with pytest.raises(m.WorkerFehler):
        m.einsetzen('@@{NAME}', 'probe.md')
    ex.werte(welt.rechner)
    ex.namen(welt.werkzeug, NAME='@@{NAME}')
    with pytest.raises(m.WorkerFehler):
        m.laden()
    for rel in ('../probe.md', 'bots/../probe.md', str(welt.werkstatt / 'probe.md'), 'C:\\probe.md', '..\\probe.md'):
        with pytest.raises(m.WorkerFehler):
            m.lesen(rel)


# Naechster auf origin/main: test_ks_ort_abgleich.py::test_vorlage_ohne_platzhalter_bricht_laut_ab_exit_2
# prueft den Orts-Platzhalter der XML-Vorlage, nicht neue Werte-Luecken an Text-Naehten.
# Plan U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
@pytest.mark.parametrize('text, wert', [('@@{NAME}{ANDERER}', 'x@@'), ('@@@{NAME}', '@{ANDERER}')])
def test_naht_zwischen_wert_und_text_ergibt_keine_luecke(welt, tmp_path, text, wert):
    m = modul(welt, NAME=None)
    ex.werte(welt.rechner, NAME=wert)
    ex.vorlage(welt, 'probe.md', text)
    ziel = tmp_path / 'fertig.md'
    with pytest.raises(m.WorkerFehler, match='probe.md'):
        m.lesen('probe.md')
    assert m.main(['ausgeben', 'probe.md', '--ziel', str(ziel)]) == 2
    assert not ziel.exists()


# Naechster: Beispiel 1 nur Markdown; XML/JSON muessen Sonderzeichen schuetzen.
# Plan U1 Bauteil | „In .xml werden &, <, > maskiert“.
def test_wert_wird_in_xml_und_json_maskiert(welt):
    import xml.etree.ElementTree as ET
    m = modul(welt, NAME=None)
    wert = 'Erika & <Beispiel> "x" \\ $x'
    ex.werte(welt.rechner, NAME=wert)
    xml = m.einsetzen('<name>@@{NAME}</name>', 'probe.task.xml')
    assert '&amp;' in xml and '&lt;' in xml and '&gt;' in xml
    assert ET.fromstring(xml).text == wert
    assert json.loads(m.einsetzen('{"name":"@@{NAME}"}', 'probe.json')) == {'name': wert}


# Naechster: test_wert_wird_in_xml_und_json_maskiert prueft Sonderzeichen,
# aber kein -- im XML-Kommentar und keinen Abbruch vor dem Schreiben.
# Plan U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
@pytest.mark.parametrize('wert, text', [
    ('Erika--Beispiel', '<probe><!-- @@{NAME} --></probe>'),
    ('Erika-', '<probe><!-- @@{NAME}-Wahl --></probe>'),
    ('Erika\x01', '<probe>@@{NAME}</probe>'),
])
def test_wert_mit_doppelstrich_bricht_in_xml_ab(welt, tmp_path, capsys, wert, text):
    m = modul(welt, NAME=None)
    ex.werte(welt.rechner, NAME=wert)
    ex.vorlage(welt, 'probe.task.xml', text)
    with pytest.raises(m.WorkerFehler) as e:
        m.lesen('probe.task.xml')
    assert all(teil in str(e.value) for teil in ('NAME', 'probe.task.xml'))
    # Urspruengliche --Meldungs-Zusicherung bleibt fuer den bisherigen Fall bestehen.
    if '--' in wert:
        assert '--' in str(e.value)
    ziel = tmp_path / 'fertig.xml'
    args = ['ausgeben', 'probe.task.xml', '--ziel', str(ziel)]
    assert m.main(args) == 2
    assert not ziel.exists()
    ziel.write_bytes(b'vorher\r\n')
    assert m.main(args) == 2
    assert ziel.read_bytes() == b'vorher\r\n'
    meldung = capsys.readouterr().err
    assert all(teil in meldung for teil in ('NAME', 'probe.task.xml'))
    if '--' in wert:
        assert '--' in meldung
    assert m.einsetzen('<kaputt>', 'ohne-luecke.xml') == '<kaputt>'
    assert m.einsetzen('@@{NAME}', 'probe.md') == wert
    assert json.loads(m.einsetzen('{"name":"@@{NAME}"}', 'probe.json')) == {'name': wert}


# Naechster: Beispiel 4 CLI; hier Index statt Arbeitskopie und fehlende Namensliste.
# Plan U1 Beispiel 4 | „und ist nie grün“.
def test_gleichlauf_gleich_abweichung_und_ohne_muster(welt, tmp_path, capsys):
    m = modul(welt)
    muster = tmp_path / 'muster'
    leer = tmp_path / 'leer'
    for repo in (muster, leer, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        ex.git(repo, 'init', '-q')
    rel = 'docs/worker/probe.md'
    ex.schreibe(welt.werkstatt / rel, 'Kopf\nErika Beispiel\n')
    ex.git(welt.werkstatt, 'add', rel)
    ex.git(welt.werkstatt, 'commit', '-qm', 'probe')
    ex.namen(muster, NAME=None)
    ex.werte(welt.rechner, NAME='Erika Beispiel')
    ex.schreibe(muster / rel, 'Kopf\n@@{NAME}\n')
    ex.git(muster, 'add', '.')
    def lauf(repo=muster):
        return m.main(['gleichlauf', '--werkstatt', str(welt.werkstatt), '--muster', str(repo),
                       '--werte', str(welt.rechner), '--stand', 'HEAD'])
    assert lauf() == 0
    ex.schreibe(muster / rel, 'nicht vorgemerkt')
    assert lauf() == 0
    ex.schreibe(muster / rel, 'Kopf\n@@{NAME}!\n')
    ex.git(muster, 'add', rel)
    assert lauf() == 1
    assert re.search(r'probe\.md: [^\n]*\b2\b', capsys.readouterr().out)
    assert lauf(leer) == 2
    capsys.readouterr()
    ex.git(muster, 'rm', '--cached', 'config/worker_werte.json')
    assert lauf() == 2


# Naechster: test_gleichlauf_gleich_abweichung_und_ohne_muster hat nur Platzhalter.
# Plan U1 Bauteil | „Vergleich mit git show <stand>:<pfad> der Werkstatt“.
def test_gleichlauf_vergleicht_auch_dateien_ohne_platzhalter(welt, tmp_path, capsys):
    m = modul(welt)
    muster = tmp_path / 'muster'
    for repo in (muster, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        ex.git(repo, 'init', '-q')
    ex.namen(muster)
    ex.werte(welt.rechner)
    rel = 'docs/worker/probe.md'
    for repo in (muster, welt.werkstatt):
        ex.schreibe(repo / rel, 'Kopf\nText\n')
        ex.git(repo, 'add', '.')
    ex.git(welt.werkstatt, 'commit', '-qm', 'probe')

    def lauf():
        return m.main(['gleichlauf', '--werkstatt', str(welt.werkstatt), '--muster', str(muster),
                       '--werte', str(welt.rechner), '--stand', 'HEAD'])

    assert lauf() == 0
    assert re.search(r'\b1\b[^\n]*\b0\b', capsys.readouterr().out)
    ex.schreibe(muster / rel, 'Kopf\nTexX\n')
    ex.git(muster, 'add', rel)
    assert lauf() == 1
    assert re.search(r'probe\.md: [^\n]*\b2\b', capsys.readouterr().out)
    ex.schreibe(muster / rel, 'Kopf\nText\n')
    ex.git(muster, 'add', rel)
    ex.schreibe(muster / 'docs/worker/neu.md', 'ohne Platzhalter')
    assert lauf() == 1
    assert 'neu.md' in capsys.readouterr().out
    ex.git(muster, 'add', 'docs/worker/neu.md')
    # U4 Auftrag 5: vorgemerkte Produkt-Ergaenzung ist kein Gleichlauf-Fehler.
    assert lauf() == 0
    assert 'docs/worker/neu.md: nur im Produkt' in capsys.readouterr().out
    ex.git(muster, 'rm', '--cached', '-r', 'docs/worker')
    assert lauf() == 2
    meldung = capsys.readouterr().out
    assert 'neu.md' in meldung


# Naechster: Beispiel 2 CLI; hier auch bestehendes Ziel unveraendert und verbotene rel.
# Plan U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
def test_ausgeben_schreibt_bei_fehlendem_wert_keine_datei(welt, tmp_path):
    m = modul(welt, NAME=None)
    ex.vorlage(welt, 'probe.md', 'Kopf\n@@{NAME}\n')
    ziel = tmp_path / 'aus.md'
    args = ['ausgeben', 'probe.md', '--ziel', str(ziel)]
    assert m.main(args) == 2
    assert not ziel.exists()
    ziel.write_bytes(b'vorher\r\n')
    assert m.main(args) == 2
    assert ziel.read_bytes() == b'vorher\r\n'
    assert m.main(['ausgeben', '../probe.md', '--ziel', str(ziel)]) == 2


def _git_welt(welt, tmp_path, inhalt=b'Kopf\nText\n'):
    m = modul(welt)
    muster = tmp_path / 'muster'
    rel = 'docs/worker/probe.md'
    ex.namen(muster)
    ex.werte(welt.rechner)
    for repo in (muster, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        ex.git(repo, 'init', '-q')
        ex.schreibe(repo / rel, inhalt)
        ex.git(repo, 'add', '.')
        ex.git(repo, 'commit', '-qm', 'probe')
    return m, muster, rel


# Naechster: Gleichlauf ohne Platzhalter prueft eine Ergaenzung neben Verglichenem,
# hier auch nur Produkt-Dateien (Exit 2) und den Namen eines Tippfehlers.
# Plan Teil 4 Doppelpflege | „Die Gleichlauf-Probe läuft in jeder Etappe und erneut direkt vor U6“.
def test_gleichlauf_nennt_neue_produktdatei_ohne_rot(welt, tmp_path, capsys):
    m, muster, rel = _git_welt(welt, tmp_path)
    neu = 'docs/worker/tippfehler.md'
    ex.schreibe(muster / neu, 'Nur im Produkt\n')
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 1
    assert neu + ': nicht im Index' in capsys.readouterr().out
    ex.git(muster, 'add', neu)
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 0
    assert neu + ': nur im Produkt' in capsys.readouterr().out
    ex.git(muster, 'rm', '--cached', rel)
    # Arbeitsbaum-Datei bleibt absichtlich unvorgemerkt: kein Verglichenes ist nie gruen.
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 2
    text = capsys.readouterr().out
    assert neu + ': nur im Produkt' in text and 'nichts verglichen' in text


# Naechster: Gleichlauf ohne Platzhalter, aber ohne geerbten Hook-Kontext.
# Plan Beispiel 4 | „und ist nie grün“.
def test_gleichlauf_ignoriert_geerbte_git_variablen(welt, tmp_path, monkeypatch, capsys):
    m, muster, rel = _git_welt(welt, tmp_path)
    ex.schreibe(welt.werkstatt / rel, b'Kopf\nAnders\n')
    ex.git(welt.werkstatt, 'add', rel)
    ex.git(welt.werkstatt, 'commit', '-qm', 'anders')
    monkeypatch.setenv('GIT_DIR', str(muster / '.git'))
    monkeypatch.setenv('GIT_WORK_TREE', str(muster))
    monkeypatch.setenv('GIT_INDEX_FILE', str(muster / '.git/index'))
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 1
    assert re.search(r'probe\.md: [^\n]*\b2\b', capsys.readouterr().out)
    # Ein unbrauchbarer geerbter Index darf auch das Auflisten nicht umlenken.
    monkeypatch.delenv('GIT_DIR')
    monkeypatch.delenv('GIT_WORK_TREE')
    monkeypatch.setenv('GIT_INDEX_FILE', str(tmp_path / 'fehlt/index'))
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 1


# Naechster: Gleichlauf ohne Platzhalter hat nur UTF-8-Text.
# Plan Beispiel 4 | „nennt die Prüfung Datei und Zeile und ist rot“.
def test_gleichlauf_vergleicht_auch_dateien_ohne_utf8(welt, tmp_path, capsys):
    m, muster, rel = _git_welt(welt, tmp_path, b'\xff\xfe\x00\nText')
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 0
    ex.schreibe(muster / rel, b'\xff\xfe\x00\nTexX')
    ex.git(muster, 'add', rel)
    assert m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD') == 1
    assert re.search(r'probe\.md: [^\n]*\b2\b', capsys.readouterr().out)
    ex.schreibe(muster / rel, b'\xff@@{NAME}')
    ex.git(muster, 'add', rel)
    with pytest.raises(m.WorkerFehler, match='probe.md'):
        m.gleichlauf(welt.werkstatt, muster, welt.rechner, 'HEAD')
    assert m.main(['gleichlauf', '--werkstatt', str(welt.werkstatt), '--muster', str(muster),
                   '--werte', str(welt.rechner), '--stand', 'HEAD']) == 2
    assert 'probe.md' in capsys.readouterr().err


# Naechster: fehlende Werkstatt im Cockpit hat einen absoluten, nicht relativen Ort.
# Plan Fallen im Orts-Abgleich | „WorkerFehler wird zu AbgleichFehler“.
@pytest.mark.parametrize('weg', ['wurzel', 'werte', 'cockpit', 'abgleich'])
def test_unbrauchbarer_ort_wird_workerfehler(welt, tmp_path, monkeypatch, weg):
    import worker_tafel as wt
    from scripts import ks_ort_abgleich as oa
    for name in ('KS_AUFTRAG_ORT', 'REPO_ROOT'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('KS_SYSTEM_ORT', 'relativ')
    if weg == 'wurzel':
        with pytest.raises(wt.WorkerFehler) as e:
            wt.werkstatt_wurzel()
        assert isinstance(e.value.__cause__, wt.wurzeln.WurzelFehler)
    elif weg == 'werte':
        m = modul(welt)
        assert m.main(['ausgeben', 'zeitplan.json']) == 2
    elif weg == 'abgleich':
        assert oa.main(['pruefen', '--ort', str(tmp_path / 'ort'), '--ziel', str(tmp_path / 'ziel')]) == 2
    else:
        spec = importlib.util.spec_from_file_location('cockpit_probe', ex.REPO / 'tools/cockpit/pruefen_e15.py')
        cockpit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cockpit)
        with pytest.raises(ValueError):
            cockpit.ampel_text('HANDLUNGSBEDARF\n')
