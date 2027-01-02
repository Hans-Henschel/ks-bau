"""W3-E1 (#1506): `scripts/langfuse_modell_bericht.py` — HTTP komplett gefaelscht.

Kein Netz, kein echter Schluessel: `spuren_backend._anfrage` wird ersetzt.
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest
from scipy.stats import binomtest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import langfuse_modell_bericht as mb  # noqa: E402
import spuren_backend as sb  # noqa: E402

HEUTE = date(2026, 11, 11)


def e7_daten():
    """Offline boundary: persisted adapter envelopes and complete generation join."""
    manifest = {'faelle': [{'fall': str(i), 'rolle': 'plan', 'referenz': 'GO',
                           'ursprung': 'GO', 'wertung': []} for i in range(3)],
                'rollen': {'plan': {'reihenfolge': ['0', '1', '2']}}}
    journal = {'kopf': {'modell': 'm', 'manifest_sha256': 'fixture'}, 'slots': []}
    for i in range(3):
        for harness in ('pi', 'opencode'):
            ident = str(i) + harness
            meta = {'run_status': 'ok' if i < 2 else 'aborted',
                    'duration_s': (i + 1) * (10 if harness == 'pi' else 20),
                    'urteil': 'GO'}
            journal['slots'].append({
                'fall': str(i), 'rolle': 'plan', 'harness': harness, 'versuch': 1,
                'manifest_sha256': 'fixture', 'status': 'abgeschlossen',
                # E7h: costs require both explicit journal cache values, including zero.
                'ergebnis': {'predicted': 'GO', 'verbrauch': {'cache_lesen': 0, 'cache_schreiben': 0}},
                'adapter_huelle': {'meta': meta},
                'messung': [{'huelle_id': ident, 'trace_id': 't-' + ident,
                             'generationen_vollstaendig': True,
                             'generationen': [{'id': 'g-' + ident, 'totalCost': 0.1,
                                               'usageDetails': {'total': 10}}]}]})
    return manifest, journal


def test_e7_bericht_trennt_harness_quantile_referenz_und_n(capsys):
    """E7c Vertrag/Fallzahlen: fängt verschmolzene Harnesses und Abbruchtreffer;
    nicht Serverpreise. Nächster: test_kosten_legende_nennt_einheitlichen_listenpreis_gegenwert
    prüft nur Standardtext, keine Adapterdauer und keine Referenznenner.
    Bauplan: "Gesamt-Messdauern einschließlich Abbrüchen und `ok`-Dauern getrennt mit jeweiligem n".
    """
    manifest, journal = e7_daten()
    with pytest.raises(SystemExit) as help_exit:
        mb.main(['--help'])
    assert help_exit.value.code == 0
    assert '--e7 ' in capsys.readouterr().out, 'Additiver E7-Aufruf fehlt im bestehenden Bericht'
    b = mb.e7_bericht(manifest, journal)
    cells = {z['harness']: z for z in b['zellen']}
    assert set(cells) == {'pi', 'opencode'}
    pi = cells['pi']
    assert pi['dauer_gesamt'] == {'n': 3, 'median_s': 20, 'p90_s': 28}
    assert pi['dauer_ok'] == {'n': 2, 'median_s': 15, 'p90_s': 19}
    assert cells['opencode']['dauer_gesamt']['median_s'] == 40
    assert pi['referenztreffer'] == mb.quote(2, 2)
    assert pi['ausfall'] == mb.quote(1, 3)
    assert pi['kosten_usd'] == pytest.approx(0.3)
    assert pi['tokens'] == 30
    assert b['paare'][0]['statistik']['beide_bewertbar'] == 2
    assert b['paare'][0]['dauer_differenz']['median_s'] == -15



@pytest.mark.parametrize('status', ['gestartet', 'unbekannt'])
def test_e7_r11_unfertige_slots_bleiben_im_nenner(status):
    """4: Acht verwertbare plus zwei unklare bleiben 8/10; kein Serverlauf."""
    import copy
    manifest, source = e7_daten()
    journal = copy.deepcopy(source)
    journal['slots'] = []
    manifest['faelle'] = []
    manifest['rollen']['plan']['reihenfolge'] = []
    for i in range(11):
        fid = str(i)
        manifest['faelle'].append({'fall': fid, 'rolle': 'plan', 'referenz': 'GO'})
        manifest['rollen']['plan']['reihenfolge'].append(fid)
        slot = copy.deepcopy(source['slots'][0])
        slot.update(fall=fid, sammeldienst={'verwertbar': i < 8})
        slot['messung'][0].update(huelle_id='h' + fid, trace_id='t' + fid)
        slot['messung'][0]['generationen'][0]['id'] = 'g' + fid
        if i >= 8:
            slot['status'] = status if i < 10 else 'abgeschlossen'
            slot['sammeldienst']['grund'] = 'nicht verwertbar: Sammeldienst gewechselt'
        journal['slots'].append(slot)
    report = mb.e7_bericht(manifest, journal)
    pi = next(c for c in report['zellen'] if c['harness'] == 'pi')
    assert pi['verwertbarkeit'] == mb.quote(8, 10)
    assert pi['nicht_verwertbar'] == 1
    assert all(not e['verwertbar'] for e in report['rohwerte'][8:])


def test_e7_fehlende_kosten_sind_nicht_null():
    """E7c Vertrag: "Fehlend/unlesbar bleibt unbekannt, echte belegte Null bleibt Null".
    Fängt fehlend=0 und doppelte Trace-/Generationensummen, nicht Preisfrische.
    Nächster: test_e7_bericht_trennt_harness_quantile_referenz_und_n hat nur volle Daten.
    """
    manifest, journal = e7_daten()
    for slot in journal['slots']:
        slot['kosten_usd'] = 999  # E7b trace sum MUST NOT be added.
        slot['messung'][0]['generationen'][0]['totalCost'] = None
    b = mb.e7_bericht(manifest, journal)
    assert all(c['kosten_usd'] is None and c['kosten_n'] == 0 for c in b['zellen'])
    assert any('Generationen' in w for w in b['messluecken'])
    for slot in journal['slots']:
        slot['messung'][0]['generationen'][0]['totalCost'] = 0
    assert all(c['kosten_usd'] == 0 and c['kosten_n'] == 3
               for c in mb.e7_bericht(manifest, journal)['zellen'])
    journal['slots'][0]['messung'][0]['generationen'] *= 2
    c = mb.e7_bericht(manifest, journal)['zellen']
    assert next(z for z in c if z['harness'] == 'pi')['kosten_n'] == 2


def test_e7_quote_unter_min_faelle():
    """E7c Fallzahlen: "`MIN_FAELLE=30`, darunter im Text **„zu wenig Fälle“**".
    Fängt E7-Schwellenbruch, nicht historische Referenzfehler.
    Nächster: test_e7_bericht_trennt_harness_quantile_referenz_und_n prüft JSON, nicht Text.
    """
    b = mb.e7_bericht(*e7_daten())
    assert 'zu wenig Fälle' in mb.e7_text(b)
    assert all(c['referenztreffer']['zu_wenig'] for c in b['zellen'])
    assert mb.quote(30, 30)['zu_wenig'] is False


def test_e7_kontra_format_ist_keine_go_pflicht():
    """E7c Referenztreffer: "Kontra-Befundformat nicht durch GO/NO-GO-Zwang ersetzen (E3)".
    Fängt BEFUND-Ablehnung und binäre Pseudoqualität, nicht Befundwahrheit.
    Nächster: test_e7_bericht_trennt_harness_quantile_referenz_und_n nutzt nur Plan.
    """
    manifest, journal = e7_daten()
    manifest['rollen']['kontra'] = manifest['rollen'].pop('plan')
    for f in manifest['faelle']:
        f['rolle'] = 'kontra'
    for slot in journal['slots']:
        slot['rolle'] = 'kontra'
        slot['adapter_huelle']['raw_output'] = '## KONTRA-BEFUND\nBauteil A -> streichen - Beleg: a.py:1'
        del slot['adapter_huelle']['meta']['urteil']  # Real adapters carry raw text, not this fixture's plan verdict.
        slot['ergebnis']['predicted'] = None
        slot['ergebnis']['kat'] = 'unparsbar'  # PR2 binary parser, not Kontra format.
    b = mb.e7_bericht(manifest, journal)
    assert all(c['verwertbarkeit']['k'] == 2 and c['referenztreffer']['n'] == 0 for c in b['zellen'])
    for f in manifest['faelle']:
        f['befundreferenz'] = 'bestaetigter-befund-' + f['fall']
    for slot in journal['slots']:
        slot['adapter_huelle']['meta']['befundreferenz'] = 'bestaetigter-befund-' + slot['fall']
    assert all(c['referenztreffer']['k'] == 2 for c in mb.e7_bericht(manifest, journal)['zellen'])


def test_e7_r15_urteil_gleich_grob_und_ausschluesse():
    """R15: eigene grobe Kennzahl urteil_gleich ohne Fundstelle; referenztreffer
    bleibt unveraendert; Ausschluesse und Trennung nach GO/NO-GO stimmen."""
    def bericht(rolle, faelle):
        manifest = {'faelle': [], 'rollen': {rolle: {'reihenfolge': []}}}
        journal = {'kopf': {'modell': 'm', 'manifest_sha256': 'fixture'}, 'slots': []}
        for i, (ref, urteil, kat, status) in enumerate(faelle):
            fid = f'f{i}'
            manifest['faelle'].append({'fall': fid, 'rolle': rolle, 'referenz': ref,
                                       'ursprung': ref, 'wertung': []})
            manifest['rollen'][rolle]['reihenfolge'].append(fid)
            for harness in ('pi', 'opencode'):
                ident = fid + harness
                journal['slots'].append({
                    'fall': fid, 'rolle': rolle, 'harness': harness, 'versuch': 1,
                    'manifest_sha256': 'fixture', 'status': 'abgeschlossen',
                    'ergebnis': {'predicted': urteil, 'kat': kat,
                                 'verbrauch': {'cache_lesen': 0, 'cache_schreiben': 0}},
                    'adapter_huelle': {'meta': {'run_status': status,
                                                'duration_s': 1.0, 'urteil': urteil}},
                    'messung': [{'huelle_id': ident, 'trace_id': 't-' + ident,
                                 'generationen_vollstaendig': True,
                                 'generationen': [{'id': 'g-' + ident, 'totalCost': 0.1,
                                                   'usageDetails': {'total': 10}}]}]})
        return mb.e7_bericht(manifest, journal)

    def zelle(b, rolle, harness='pi'):
        return next(c for c in b['zellen'] if c['rolle'] == rolle and c['harness'] == harness)

    # kontra: zwei richtige. eines falsch; keine befundreferenz -> referenztreffer 0/0.
    b = bericht('kontra', [('GO', 'GO', None, 'ok'),
                           ('GO', 'NO-GO', None, 'ok'),
                           ('NO-GO', 'NO-GO', None, 'ok')])
    k = zelle(b, 'kontra')
    assert k['referenztreffer'] == mb.quote(0, 0)
    assert k['urteil_gleich'] == mb.quote(2, 3)
    assert k['urteil_gleich_go'] == mb.quote(1, 2)
    assert k['urteil_gleich_nogo'] == mb.quote(1, 1)
    assert 'grob: nur GO/NO-GO, Fundstelle ungeprüft' in mb.e7_text(b)

    # BEFUND ist kein GO/NO-GO.
    k = zelle(bericht('kontra', [('GO', 'BEFUND', None, 'ok'),
                                 ('GO', 'GO', None, 'ok')]), 'kontra')
    assert k['urteil_gleich'] == mb.quote(1, 1)

    # plan: stelle_pruefen/daneben/treffer zaehlen; ausgeschlossene Kats,
    # Abbruch zaehlen nicht; GO- und NO-GO-Referenzen getrennt.
    p = zelle(bericht('plan', [
        ('GO', 'GO', 'stelle_pruefen', 'ok'),
        ('GO', 'GO', 'daneben', 'ok'),
        ('GO', 'GO', 'treffer', 'ok'),
        ('GO', 'GO', 'zugriff_aussen', 'ok'),
        ('GO', 'GO', 'spur_fehlt', 'ok'),
        ('GO', 'GO', 'betrieb', 'ok'),
        ('GO', 'GO', 'lauf_fehler', 'ok'),
        ('GO', 'NO-GO', None, 'ok'),
        ('NO-GO', 'NO-GO', None, 'ok'),
        ('GO', 'GO', None, 'aborted'),
    ]), 'plan')
    assert p['urteil_gleich'] == mb.quote(4, 5)
    assert p['urteil_gleich_go'] == mb.quote(3, 4)
    assert p['urteil_gleich_nogo'] == mb.quote(1, 1)
    assert p['referenztreffer'] == mb.quote(3, 4)


def test_e7_bestandsanschluss_und_messluecken():
    """E7c Zusätzlicher Anschlussnachweis: "dieselben offline eingefrorenen Ergebnissätze durch den PR2-Rechenkern und den E7-Bericht schicken".
    Fängt offene/unlesbare, ungleiche Referenz, Versuchsmischung und doppelte Hülle;
    nicht Server-Ingestion. Nächster: erster E7-Test enthält nur vollständige Paare.
    """
    from scripts.bench.gobias.gobias_messung import pr2_vergleich
    manifest, journal = e7_daten()
    b = mb.e7_bericht(manifest, journal)
    pair = b['paare'][0]
    assert pair['statistik'] == pr2_vergleich(pair['pr2_saetze']['pi'], pair['pr2_saetze']['opencode'])
    journal['slots'][0]['ergebnis']['kat'] = 'stelle_pruefen'
    journal['slots'][1]['ergebnis']['soll'] = 'NO-GO'
    journal['slots'][2]['versuch'] = 2
    journal['slots'][3]['ergebnis']['kat'] = 'unparsbar'
    b = mb.e7_bericht(manifest, journal)
    assert b['paare'][0]['n'] == 0
    assert any('halbes' in w for w in b['messluecken'])
    journal['slots'][1]['messung'] = journal['slots'][0]['messung']
    b = mb.e7_bericht(manifest, journal)
    assert any('doppelte Huelle' in w for w in b['messluecken'])


def test_e7_cli_liest_eingefrorene_beobachtungen_ohne_netz(tmp_path, capsys):
    """E7c Dateien: "Manifest/Laufjournal lesen, Ausgabe nur im vorhandenen Bericht".
    Fängt defekten echten CLI-/Beobachtungsanschluss, nicht API-Preisfrische.
    Nächster: test_e7_bestandsanschluss_und_messluecken fährt keine Dateien/main.
    """
    import hashlib
    manifest, journal = e7_daten()
    observations = []
    for slot in journal['slots']:
        row = slot['messung'][0]
        slot['huelle_id'], slot['trace_id'] = row['huelle_id'], row['trace_id']
        slot['pruefung_id'] = row['huelle_id']
        observations.append({'id': row['huelle_id'], 'traceId': row['trace_id'],
                             'type': 'SPAN', 'metadata': {'pruefung_id': slot['pruefung_id']}})
        generation = dict(row['generationen'][0], type='GENERATION', traceId=row['trace_id'])
        generation['costDetails'] = {'total': generation.pop('totalCost')}
        observations.append(generation)
        slot['messung'] = [{'huelle_id': row['huelle_id'], 'trace_id': row['trace_id']}]
    content = json.dumps(manifest).encode()
    digest = hashlib.sha256(content).hexdigest()
    (tmp_path / 'manifest.json').write_bytes(content)
    (tmp_path / 'manifest.sha256').write_text(digest, encoding='ascii')
    journal['kopf']['manifest_sha256'] = digest
    for slot in journal['slots']:
        slot['manifest_sha256'] = digest
    (tmp_path / 'journal.json').write_text(json.dumps(journal), encoding='utf-8')
    (tmp_path / 'beobachtungen.json').write_text(json.dumps(observations), encoding='utf-8')
    rc = mb.main(['--e7', str(tmp_path / 'journal.json'), '--e7-manifest', str(tmp_path / 'manifest.json'),
                  '--e7-beobachtungen', str(tmp_path / 'beobachtungen.json'), '--json'])
    b = json.loads(capsys.readouterr().out)
    assert rc == 1  # Two deliberate aborts remain visible, never a green completeness claim.
    assert all(c['kosten_usd'] == pytest.approx(0.3) and c['tokens'] == 30 for c in b['zellen'])
    assert b['paare'][0]['n'] == 2
    reads = []
    mb.e7_bericht(tmp_path / 'manifest.json', journal,
                  messung_leser=lambda s: reads.append(s['fall']) or s['messung'])
    assert len(reads) == len(journal['slots'])  # one enrichment per slot


def test_standardbericht_und_hinweisexport_bleiben_kompatibel(fake, monkeypatch, capsys):
    """E7c Dateien: "gewöhnliche Berichte unverändert".
    Fängt E7-Netzzwang und Hinweisexport-Bruch; nicht Schreiben auf echter Ablage.
    Nächster: test_w8b_nur_ungesichtet_ist_kein_fehlurteil prüft nicht main/Hinweisexport.
    """
    fake(Fake([]))
    calls = []
    monkeypatch.setattr(mb.modell_hinweise, 'schreibe', lambda *a, **k: calls.append((a, k)) or True)
    assert mb.main(['--von', '2026-11-01', '--bis', '2026-11-04', '--json', '--ohne-kosten']) == 0
    assert 'fenster' in json.loads(capsys.readouterr().out)
    assert mb.main(['--von', '2026-11-01', '--bis', '2026-11-04', '--hinweise-schreiben', '--ohne-kosten']) == 0
    assert len(calls) == 1
    with pytest.raises(SystemExit):
        mb.main(['--e7', 'not-read.json', '--hinweise-schreiben'])


def test_w8b_hinweise_sichtung_praezision_und_union(fake):
    hs = [huelle(i) for i in range(1, 6)]
    scores = [(mb.N_URTEIL, "GO", "o%d" % i, "2026-11-01") for i in range(1, 6)]
    scores += [(mb.N_LANDEN, True, "o1", "2026-11-01")]
    scores += [(mb.N_NACHPRUEFUNG, "uebersehen", "o%d" % i, "2026-11-02") for i in (1, 2, 3)]
    scores += [(mb.N_NACHPRUEFUNG, "unentscheidbar", "o4", "2026-11-02"),
               (mb.N_NACHPRUEFUNG, "stimmte", "o5", "2026-11-02"),
               (mb.N_SICHTUNG, "bestaetigt", "o1", "2026-11-03"),
               (mb.N_SICHTUNG, "verworfen", "o2", "2026-11-03"),
               (mb.N_UEBERSEHEN, True, "o1", "2026-11-03"),
               (mb.N_PAAR, "uebersehen", "o1", "2026-11-03")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    n = z["nachpruefung"]
    assert (n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"], n["unentscheidbar"]) == (1, 1, 1, 1)
    assert n["praezision"] == mb.quote(1, 2)
    assert z["uebersehen"]["gesamt"]["k"] == 1
    assert z["uebersehen"]["w8b"] == 1
    t = mb.text(b)
    assert ("Landungs-Nachweis über die Änderung des geprüften Commits; enthielt der Zweig davor "
            "Änderungen, die nicht gelandet sind, gilt der Fall trotzdem als gelandet "
            "(Audit-Einwand 692657b51b58, bewusst hingenommen).") in t
    assert "nur nachgewiesene Ticket-Landungen" not in t
    # E2/Hans-Wort: einheitlicher Listenpreis-Gegenwert ersetzt die alte
    # Rechnungsaussage auch fuer OpenCode/Nachpruefer (V7, keine Abschwaechung).
    for wort in ("Hinweis (ungesichtet)", "bestätigt", "verworfen", "Präzision", "unentscheidbar",
                 "Claude, pi und OpenCode = Listenpreis-Gegenwert", "Hilfsdatei-Filter",
                 "Nachpruefer ueber opencode ebenfalls Listenpreis-Gegenwert"):
        assert wort in t


def test_kosten_legende_nennt_einheitlichen_listenpreis_gegenwert(fake):
    """Faengt alte Rechnungsaussage, nicht die echte Preisberechnung."""
    fake(Fake([]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    t = mb.text(b)
    assert "Claude, pi und OpenCode = Listenpreis-Gegenwert" in t
    assert "keine Rechnung" in t
    assert "Nachpruefer" in t and "Listenpreis-Gegenwert" in t
    assert "echte Betraege" not in t


def test_w8b_nur_ungesichtet_ist_kein_fehlurteil(fake):
    fake(Fake([huelle(1)], [(mb.N_URTEIL, "GO", "o1", "2026-11-01"),
                           (mb.N_NACHPRUEFUNG, "uebersehen", "o1", "2026-11-02"),
                           (mb.N_LANDEN, True, "o1", "2026-11-01")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    assert z["nachpruefung"]["hinweis_ungesichtet"] == 1
    assert z["nachpruefung"]["praezision"]["n"] == 0
    assert z["uebersehen"]["gesamt"]["k"] == 0


def test_w8b_invalidierte_sichtung_zaehlt_nicht_als_bestaetigt(fake):
    fake(Fake([huelle(1)], [(mb.N_URTEIL, "GO", "o1", "2026-11-01"),
                           (mb.N_NACHPRUEFUNG, "uebersehen", "o1", "2026-11-02"),
                           (mb.N_SICHTUNG, "ausstehend", "o1", "2026-11-03"),
                           (mb.N_LANDEN, True, "o1", "2026-11-01")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    n = z["nachpruefung"]
    assert (n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"]) == (1, 0, 0)
    assert n["praezision"]["n"] == 0
    assert z["uebersehen"]["gesamt"]["k"] == 0


def huelle(i, modell="m1", art="audit", anlass="pruefung", welle="ticket-1", start="2026-11-01T10:00:00Z",
           rolle=None, attr_rolle=None, latency=10.0, fassung=None, attr_fassung=None):
    meta = {"model": modell, "pruef_art": art, "anlass": anlass, "welle_id": welle}
    if rolle:
        meta["rolle"] = rolle
    if attr_rolle:
        meta["attributes.langsmith.metadata.rolle"] = attr_rolle
    if fassung:
        meta["prompt_fassung"] = fassung
    if attr_fassung:
        meta["attributes.langsmith.metadata.prompt_fassung"] = attr_fassung
    return {"id": "o%d" % i, "traceId": "t%d" % i, "name": sb.HUELLE_NAME, "startTime": start,
            "latency": latency, "metadata": meta, "output": json.dumps({"run_status": "ok"})}


def _zeitpunkt(tag):
    """Score-Zeit: `tag` darf eine Uhrzeit tragen (...THH:MM:SS), ohne gilt 12:00 UTC."""
    return datetime.fromisoformat((tag if "T" in tag else tag + "T12:00:00") + "+00:00")


class Fake:
    """Gefaelschte Langfuse-Antworten (observations + metrics)."""

    def __init__(self, huellen, scores=(), kosten=None, seiten=None,
                 audit_kommentar="zuordnung=zeitlich"):
        self.huellen, self.scores, self.kosten = huellen, list(scores), kosten or {}
        self.seiten, self.aufrufe = seiten, []
        self.audit_kommentar = audit_kommentar

    def __call__(self, methode, pfad, params=None, body=None):
        assert methode == "GET", "nur lesend"
        self.aufrufe.append((pfad, params))
        if pfad.endswith("/observations"):
            if self.seiten is not None:                        # endlose Cursor-Kette
                return {"data": [], "meta": {"cursor": "weiter"}}
            return {"data": self.huellen, "meta": {}}
        if pfad.endswith("/v3/scores"):
            # Bestehende Positivfaelle bilden neu zugeordnete Scores ab.
            return {"data": [dict(name=name, value=wert, subject=dict(kind="observation", id=obs),
                                  timestamp=_zeitpunkt(tag).isoformat(), comment=self.audit_kommentar)
                             for name, wert, obs, tag in self.scores
                             if name == params["name"]], "meta": {}}
        assert pfad.endswith("/metrics")
        q = json.loads(params["query"])
        von, bis = (datetime.fromisoformat(q[k]) for k in ("fromTimestamp", "toTimestamp"))
        if q["view"] == "observations":
            ids = q["filters"][0]["value"]
            return {"data": [{"traceId": t, "sum_totalCost": self.kosten[t]} for t in ids if t in self.kosten]}
        feld = "stringValue" if q["view"] == "scores-categorical" else "booleanValue"
        namen = q["filters"][0]["value"]
        zeilen = []
        for (name, wert, obs, tag) in self.scores:
            kat = isinstance(wert, str)
            # Wie der Server (Messung 2026-12-30): beide Grenzen einschliesslich.
            if name in namen and kat == (feld == "stringValue") and von <= _zeitpunkt(tag) <= bis:
                zeilen.append({"name": name, feld: wert, "observationId": obs, "timestampDay": tag[:10],
                               "count_count": 1})
        return {"data": zeilen}


@pytest.fixture(autouse=True)
def leeres_audit_buch(monkeypatch, tmp_path):
    import pruef_runden
    monkeypatch.setattr(pruef_runden, "git_orte", lambda: (tmp_path, tmp_path))


def audit_beleg(nr, start):
    """Zwei echte Audit-Plaetze (Standard schwer), keine Zuordnung mocken."""
    hs = [huelle(nr + p, start=start) for p in (0, 1)]
    for p, h in enumerate(hs):
        h["metadata"].update(pruefung_id="audit-%d" % nr,
                             pruef_platz=str(p), pruef_versuch="1")
    return hs, [(mb.N_URTEIL, "GO", h["id"], "2026-11-02") for h in hs]


@pytest.fixture
def fake(monkeypatch):
    def setze(f):
        monkeypatch.setattr(sb, "_anfrage", f)
        return f
    return setze


def test_einwand_enden_summieren_ueber_zwei_tickets(fake, capsys):
    """Nachbar test_zellen_bildung_modell_rolle_aufgabenart hat nur Laufwerte.
    Faengt: Einzelwerte fehlen, D+G nutzt Hinweise oder zaehlt nur ein Ticket.
    """
    werte = []
    for i, (quelle, art, wert, ticket, tag) in enumerate([
        ("pi/pruefer", "einwand", "D", "1", "2026-11-02"),
        ("pi/pruefer", "einwand", "D", "2", "2026-11-02"),
        ("pi/pruefer", "einwand", "G", "2", "2026-11-02"),
        ("pi/pruefer", "einwand", "A", "2", "2026-11-02"),
        ("pi/pruefer", "hinweis", "D", "2", "2026-11-02"),
        ("pi/pruefer", "unbekannt", "G", "2", "2026-11-02"),
        ("code-review", "fund", "B", "1", "2026-11-02"),
        ("code-review", "fund", "D", "2", "2026-11-02"),
        ("code-review", "fund", "G", "2", "2026-11-02"),
        ("pi/pruefer", "einwand", "D", "3", "2026-12-01"),
    ]):
        werte.append(dict(id="fund-%d" % i, name="fund_einordnung", value=wert,
            timestamp=tag + "T12:00:00Z", subject=dict(kind="observation", id="alt"),
            comment="quelle=%s; art=%s; ticket=%s; lauf=laufprobe" % (quelle, art, ticket)))
    werte.append(dict(id="kaputt", name="fund_einordnung", value="D",
                      timestamp="2026-11-02T12:00:00Z", comment=None))

    class FundFake(Fake):
        def __call__(self, methode, pfad, params=None, body=None):
            if pfad.endswith("/v3/scores") and params["name"] == "fund_einordnung":
                self.aufrufe.append((pfad, params))
                # Echter Cursor-Leser muss beide Seiten lesen.
                return {"data": werte[2:] if params.get("cursor") else werte[:2],
                        "meta": {} if params.get("cursor") else {"cursor": "weiter"}}
            return super().__call__(methode, pfad, params, body)

    server = fake(FundFake([]))  # Kein Anker im Fenster: Score-Zeit und Quelle entscheiden.
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 3), kosten_lesen=False)
    enden = b["einwand_enden"]
    nach_quelle = {z["quelle"]: z for z in enden["pruefer"]}
    p = nach_quelle["pi/pruefer"]
    assert p["tickets"] == 2
    assert [p[k] for k in "ABCDG"] == [1, 0, 0, 2, 1]
    assert (p["anteil_d_g"]["k"], p["anteil_d_g"]["n"]) == (3, 4)
    assert p["hinweise"] == p["unbekannt"] == 1
    assert nach_quelle["code-review"]["B"] == 1
    assert enden["gesamt"]["tickets"] == 2  # Vereinigung, nicht Summe der Ticketzahlen
    assert nach_quelle["code-review"]["review_funde"] == 3
    assert (nach_quelle["code-review"]["anteil_d_g"]["k"],
            nach_quelle["code-review"]["anteil_d_g"]["n"]) == (2, 3)
    assert enden["gesamt"]["review_funde"] == 3
    assert enden["gesamt"]["anteil_d_g"]["k"] == 3
    assert enden["gesamt"]["anteil_d_g"]["n"] == 4
    assert enden["unlesbar"] == 1
    assert "fund_einordnung unlesbar: 1" in capsys.readouterr().err
    assert "## Einwand-Enden je Prüfer" in mb.text(b)
    assert "| Summe | 2 |" in mb.text(b)
    assert len([p for p, q in server.aufrufe if p.endswith("/v3/scores")
                and q["name"] == "fund_einordnung"]) == 2
    assert json.loads(json.dumps(b))["einwand_enden"] == enden


@pytest.mark.parametrize('kosten_lesen', [True, False])
@pytest.mark.parametrize('lauf_lesbar', [True, False])
def test_sitzungs_pakete_zaehlen_nicht_als_laeufe(fake, kosten_lesen, lauf_lesbar):
    """Fehler: Sitzungs-Pakete verfaelschen Laeufe, Dauer und Reissleinen-Nenner.
    Nachbar test_zellen_bildung_modell_rolle_aufgabenart kennt nur echte Laeufe.
    Grenze: echte Bericht-Pipeline, nur HTTP-Grenze ersetzt, kein Dienst-Ingest.
    """
    lauf = huelle(1, rolle='bauer', welle='unbekannt', fassung='bau', latency=17)
    if not lauf_lesbar:
        lauf['output'] = 'nicht lesbar'
    pakete = [huelle(i, rolle='hauptsitzung' if i < 24 else 'helfer',
                     anlass='sitzung', welle='unbekannt', fassung='paket', latency=999)
               for i in range(2, 25)]
    for h in pakete:
        h['metadata']['verbrauch_nachrichten'] = '3'
        h['metadata']['kostenart'] = 'abo'
        # Guter Lauf + kaputte Pakete darf nicht alarmieren; kaputter Lauf
        # + lesbare Pakete darf den Fehleranteil nicht unter 5 % verduennen.
        if lauf_lesbar:
            h['output'] = 'nicht lesbar'
    del pakete[-1]['metadata']['verbrauch_nachrichten']
    fake(Fake([lauf, *pakete], kosten={'t1': .25, 't2': .5, 't3': .75}))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=kosten_lesen)
    assert b['huellen_im_fenster'] == 1
    assert b['warnungen']['nicht_lesbar'] == int(not lauf_lesbar)
    assert b['reissleine']['nicht_lesbar'] is (not lauf_lesbar)
    assert len(b['zellen']) == 1
    z = b['zellen'][0]
    assert z['laeufe'] == 1 and z['dauer_s'] == 17
    assert z['prompt_fassungen'] == {'bau': 1}
    assert b['ohne_auftrag'][0]['laeufe'] == 1 and len(b['ohne_auftrag']) == 1
    assert b['kostenarten_laeufe'] == {'abo': 0, 'ungewiss': 0, 'vor_e1': 1}
    sitzungen = {r['rolle']: r for r in b['sitzungen']}
    assert sitzungen['hauptsitzung']['pakete'] == 22
    assert sitzungen['hauptsitzung']['nachrichten'] == 66
    assert sitzungen['hauptsitzung']['kosten_usd'] == (1.25 if kosten_lesen else None)
    assert sitzungen['helfer']['pakete'] == 1
    assert sitzungen['helfer']['nachrichten'] is None
    assert sitzungen['helfer']['kosten_usd'] is None
    ausgabe = mb.text(b).split('## Hauptsitzung und Helfer', 1)[1].split('## ', 1)[0]
    assert 'Dauer' not in ausgabe and '999' not in ausgabe
    assert 'ungewiss' in ausgabe
    assert ('1.25' in ausgabe) if kosten_lesen else ('nicht abgefragt' in ausgabe)


@pytest.mark.parametrize('kosten_lesen', [True, False])
@pytest.mark.parametrize('wiederholt', [False, True])
def test_gescheitertes_sitzungs_paket_zaehlt_nur_als_exportfehler(fake, kosten_lesen, wiederholt):
    """Faengt doppelt gezaehlte Nachrichten/Kosten beim Wiederholen eines Pakets.
    Nachbar test_sitzungs_pakete_zaehlen_nicht_als_laeufe kennt kein run_error.
    Grenze: echte Bericht-Pipeline, nicht die Langfuse-Filter-Schnittstelle.
    Rueckverfolgung: BAUPLAN_SYS-MODELLWAHL-NEU-01.md, Messen (W-MW-1),
    Ebene B: „nichts Altes wird umgedeutet“.
    """
    fehler = huelle(1, rolle='hauptsitzung', anlass='sitzung')
    fehler['metadata']['verbrauch_nachrichten'] = '5'
    fehler['output'] = json.dumps({'run_status': 'run_error'})
    hs = [fehler]
    if wiederholt:
        ok = huelle(2, rolle='hauptsitzung', anlass='sitzung')
        ok['metadata']['verbrauch_nachrichten'] = '5'
        hs.append(ok)
    fake(Fake(hs, kosten={'t1': .75, 't2': .75}))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=kosten_lesen)
    assert b['sitzungen'] == [dict(modell='m1', rolle='hauptsitzung',
        pakete=int(wiederholt), nachrichten=5 if wiederholt else 0,
        kosten_usd=.75 if wiederholt and kosten_lesen else None, export_fehler=1)]
    assert b['huellen_im_fenster'] == 0 and b['zellen'] == []
    abschnitt = mb.text(b).split('## Hauptsitzung und Helfer', 1)[1].split('## ', 1)[0]
    assert '| m1 | hauptsitzung | %d | %d |' % (int(wiederholt), 5 if wiederholt else 0) in abschnitt


def test_zellen_bildung_modell_rolle_aufgabenart(fake):
    hs = [huelle(1, "m1", rolle="bauer", fassung="direkt"),
          huelle(2, "m1", attr_rolle="ks-pruefer", attr_fassung="attribut"),
          huelle(3, "m1"), huelle(4, "m2", art="plan")]
    fake(Fake(hs))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE)
    zellen = {(z["modell"], z["rolle"], z["aufgabenart"]): z["laeufe"] for z in b["zellen"]}
    assert zellen == {("m1", "bauer", "audit/pruefung"): 1, ("m1", "ks-pruefer", "audit/pruefung"): 1,
                      ("m1", mb.KEINE_ROLLE, "audit/pruefung"): 1, ("m2", mb.KEINE_ROLLE, "plan/pruefung"): 1}
    fassungen = {z["rolle"]: z["prompt_fassungen"] for z in b["zellen"]}
    assert fassungen["bauer"] == {"direkt": 1}
    assert fassungen["ks-pruefer"] == {"attribut": 1}
    assert fassungen[mb.KEINE_ROLLE] == {mb.KEINE_FASSUNG: 1}


def test_buffer_output_wird_dekodiert(fake):
    # Plan B0 Nr. 2: Node Buffer; UTF-8 einschliesslich Umlaut.
    h = huelle(1)
    h["output"] = {"bytesValue": {"type": "Buffer", "data": list(
        '{"run_status":"ok","note":"Prüfung"}'.encode("utf-8"))}}
    f = fake(Fake([h]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert "io" in f.aufrufe[0][1]["fields"].split(",")
    assert mb.ausgabe_von(h)["run_status"] == "ok"
    assert mb.ausgabe_von(h)["note"] == "Prüfung"
    assert b["warnungen"]["nicht_lesbar"] == 0


@pytest.mark.parametrize("output", [None, "kein JSON", {"fremd": []},
    {"bytesValue": {"type": "Buffer", "data": [255]}},
    {"bytesValue": {"type": "Buffer", "data": [999]}},
    {"bytesValue": {"type": "Buffer", "data": [True]}}])
def test_unlesbare_ausgabe_zaehlt_als_nicht_lesbar_laut(fake, capsys, output):
    h = huelle(1)
    h["output"] = output
    fake(Fake([h]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["huellen_im_fenster"] == 1
    assert b["warnungen"]["nicht_lesbar"] == 1
    assert "nicht lesbar: 1/1" in mb.text(b)
    assert "nicht lesbar: 1/1" in capsys.readouterr().err


def test_bericht_zeigt_verwertbare_urteile_je_pruefart_mit_fallzahl(fake):
    hs = [huelle(1, art="kontra"), huelle(2, art="treue"), huelle(3, art="plan"),
          huelle(4, art="kontra"), huelle(5, art="audit")]
    for h in hs:
        h["output"] = json.dumps({"run_status": "ok"})
    hs[4]["output"] = json.dumps({"run_status": "aborted"})
    fake(Fake(hs, [(mb.N_URTEIL, v, "o%d" % i, "2026-11-02")
                   for i, v in [(1, "BEFUND"), (2, "BEFUND"), (3, "GO"),
                                (4, "UNPARSBAR"), (5, "GO")]]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    zeilen = {r["aufgabenart"]: r["verwertbar"] for r in b["zellen"]}
    assert zeilen["kontra/pruefung"] == mb.quote(1, 2)
    assert zeilen["treue/pruefung"] == mb.quote(1, 1)
    assert zeilen["plan/pruefung"] == mb.quote(1, 1)
    assert zeilen["audit/pruefung"] == mb.quote(0, 1)
    assert "verwertbar" in mb.text(b)
    assert "zu wenig Fälle (n=2)" in mb.text(b)
    assert "Audit bestanden" in mb.text(b)


@pytest.mark.parametrize("ungueltig,halt", [(1, False), (2, True)])
def test_reissleine_zaehlt_nur_e3_pruefarten(fake, ungueltig, halt):
    # Smoke/Beispiel duerfen weder ausloesen noch echte E3-Ausfaelle verduennen.
    arten = ["plan", "audit", "go_paar", "kontra", "treue", "smoke", "beispiel", None]
    hs = [huelle(i, art=art) for i, art in enumerate(arten, 1)]
    scores = [(mb.N_URTEIL, "UNPARSBAR" if i <= ungueltig else "GO",
               h["id"], "2026-11-02") for i, h in enumerate(hs[:5], 1)]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["ok_ohne_verwertbares_urteil"] == {"k": ungueltig, "n": 5}
    assert b["reissleine"]["verwertbar"] is halt
    assert sum(z["verwertbar"]["n"] for z in b["zellen"]) == 5


@pytest.mark.parametrize("wert", [True, False])
@pytest.mark.parametrize("kommentar", ["zuordnung=zeitlich", "zuordnung=zeitlich; mehrere Bauer"])
def test_bericht_uebernimmt_gespeicherten_audit_wert(fake, monkeypatch, wert, kommentar):
    import pruef_runden

    def buch_verboten(*args, **kwargs):
        pytest.fail("Bericht darf kein lokales Rundenbuch lesen")

    monkeypatch.setattr(pruef_runden, "git_orte", buch_verboten)
    hs = [huelle(1, anlass="bau"), huelle(2, start="2026-11-02T10:00:00Z")]
    hs[1]["metadata"].update(pruefung_id="leicht", pruef_platz="0", pruef_versuch="1")
    fake(Fake(hs, [(mb.N_ERST_GO, wert, "o1", "2026-11-02"),
                   (mb.N_URTEIL, "GO", "o2", "2026-11-02")], audit_kommentar=kommentar))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    bau = next(z for z in b["zellen"] if z["aufgabenart"].endswith("/bau"))
    assert bau["erstrunden_go"] == mb.quote(int(wert), 1)
    assert b["warnungen"]["audit_unbekannt"] == 0
    assert b["warnungen"]["ohne_audit"] == 0


@pytest.mark.parametrize("wert", [True, False])
@pytest.mark.parametrize("kommentar", [None, "mehrere Bauer", "keine_zuordnung=zeitlich"])
def test_alter_wellen_score_ohne_zuordnungsmarke_zaehlt_unbekannt(fake, capsys, wert, kommentar):
    # Plan W-HARNESS-VERGLEICH E4: Zuordnung nicht eindeutig -> unbekannt.
    # Anders als der BOOLEAN-Positivfall fehlt dem alten Wellenwert die Marke.
    fake(Fake([huelle(1, anlass="bau")],
              [(mb.N_ERST_GO, wert, "o1", "2026-11-02")], audit_kommentar=kommentar))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["zellen"][0]["erstrunden_go"] == mb.quote(0, 0)
    assert b["warnungen"]["audit_unbekannt"] == 1
    assert b["warnungen"]["ohne_audit"] == 0
    assert "Zuordnungsmarke" in capsys.readouterr().err
    assert "Zuordnungsmarke" in mb.text(b)


def test_bericht_zaehlt_bau_ohne_audit_laut_statt_als_nein(fake, capsys):
    # E4 Runde 4: Altwert benoetigt echten Audit-Beleg, keine Gleichstarts.
    hs = [huelle(1, anlass="bau"), huelle(2, anlass="bau", start="2026-11-03T10:00:00Z")]
    audits, urteile = audit_beleg(3, "2026-11-02T10:00:00Z")
    fake(Fake(hs + audits, urteile + [(mb.N_ERST_GO, True, "o1", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    bau = next(z for z in b["zellen"] if z["aufgabenart"].endswith("/bau"))
    assert bau["erstrunden_go"] == mb.quote(1, 1)
    assert b["warnungen"]["ohne_audit"] == 1
    assert "ohne Audit: 1" in mb.text(b)
    assert "ohne Audit: 1" in capsys.readouterr().err


def test_audit_altwerte_zaehlen_lauf_einmal_und_konflikt_unbekannt(fake):
    # Vorhandene Quote weiterhin pruefen, jetzt mit Zuordnungsbeleg.
    hs = [huelle(1, anlass="bau"), huelle(2, anlass="bau", start="2026-11-03T10:00:00Z")]
    audits, urteile = audit_beleg(3, "2026-11-02T10:00:00Z")
    fake(Fake(hs + audits, urteile + [(mb.N_ERST_GO, True, "o1", "2026-11-02"),
                   (mb.N_ERST_GO, True, "o1", "2026-11-02"),
                   (mb.N_ERST_GO, True, "o2", "2026-11-02"),
                   (mb.N_ERST_GO, False, "o2", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    bau = next(z for z in b["zellen"] if z["aufgabenart"].endswith("/bau"))
    assert bau["erstrunden_go"] == mb.quote(1, 1)
    assert b["warnungen"]["audit_unbekannt"] == 1
    assert "unbekannt, nicht gezählt" in mb.text(b)


@pytest.mark.parametrize("kaputt,n,halt", [(1, 20, False), (2, 20, True)])
def test_reissleine_nicht_lesbar_ueber_fuenf_prozent(fake, capsys, kaputt, n, halt):
    # 5% exakt laesst durch; erst darueber Halt (Plan E5, BAUCH).
    hs = [huelle(i, anlass="bau") for i in range(1, n + 1)]
    for h in hs[:kaputt]:
        h["output"] = "kaputt"
    fake(Fake(hs))
    assert mb.main(["--von", "2026-11-01", "--bis", "2026-11-04", "--ohne-kosten"]) == int(halt)
    aus = capsys.readouterr()
    assert "nicht lesbar: %d/%d" % (kaputt, n) in aus.err
    assert ("Befund ueber scripts/befunde.py erforderlich" in aus.err) == halt


def test_verwertbar_nenner_laufdatum_auch_bei_spaetem_score(fake):
    hs = [huelle(1, art="treue"),
          huelle(2, art="treue", start="2026-11-06T10:00:00Z")]
    fake(Fake(hs, [(mb.N_URTEIL, "BEFUND", "o1", "2026-11-06"),
                   (mb.N_URTEIL, "BEFUND", "o2", "2026-11-06")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["zellen"][0]["verwertbar"] == mb.quote(1, 1)
    assert b["huellen_im_fenster"] == 1


def test_audit_nachlauf_zaehlt_nur_bau_im_fenster(fake):
    # Rueckverfolgung E4: Wert je Bau-Lauf, nicht je Score-Schreibdatum.
    hs = [huelle(1, anlass="bau"),
          huelle(2, anlass="bau", start="2026-11-06T10:00:00Z")]
    audits, urteile = audit_beleg(3, "2026-11-02T10:00:00Z")
    fake(Fake(hs + audits, urteile + [(mb.N_ERST_GO, True, "o1", "2026-11-06"),
                   (mb.N_ERST_GO, False, "o2", "2026-11-06"),
                   (mb.N_ERST_GO, True, "o2", "2026-11-06")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    bau = next(z for z in b["zellen"] if z["aufgabenart"].endswith("/bau"))
    assert bau["erstrunden_go"] == mb.quote(1, 1)
    assert b["warnungen"]["ohne_audit"] == 0
    assert b["warnungen"]["audit_unbekannt"] == 0


def test_treue_befund_nach_benanntem_adapter_ende_ist_verwertbar(fake):
    # BEFUND bestaetigt den Formatpruefer; Rohtext bleibt aus der Huelle.
    hs = [huelle(1, art="treue"), huelle(2, art="treue")]
    for h, grund in zip(hs, ("opencode_unbekanntes_ereignis", "kontingent_erschoepft")):
        h["output"] = json.dumps(dict(run_status="run_error", returncode=0,
                                      abbruch_grund=grund))
    fake(Fake(hs, [(mb.N_URTEIL, "BEFUND", h["id"], "2026-11-02") for h in hs]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["zellen"][0]["verwertbar"] == mb.quote(1, 2)


@pytest.mark.parametrize("zustand", ["ohne_audit", "mehrdeutig", "platz_fehlt"])
def test_gespeicherter_audit_score_braucht_keinen_lokalen_zuordnungsbeweis(fake, capsys, zustand):
    # Vertragskorrektur Audit 06aceb4a6839: Zuordnungsbeweis beim Schreiben,
    # nicht im Bericht; fehlende lokale Evidenz darf BOOLEAN nicht entwerten.
    hs = [huelle(1, anlass="bau")]
    scores = [(mb.N_ERST_GO, True, "o1", "2026-11-02")]
    if zustand != "ohne_audit":
        a = huelle(2, start="2026-11-01T11:00:00Z")
        a["metadata"].update(pruefung_id="a", pruef_platz="0", pruef_versuch="1")
        hs.append(a)
        scores.append((mb.N_URTEIL, "GO", "o2", "2026-11-02"))
        if zustand == "mehrdeutig":
            c = huelle(3, start="2026-11-01T11:00:00Z")
            c["metadata"].update(pruefung_id="b", pruef_platz="0", pruef_versuch="1")
            hs.append(c)
            scores.append((mb.N_URTEIL, "GO", "o3", "2026-11-02"))
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    bau = next(z for z in b["zellen"] if z["aufgabenart"].endswith("/bau"))
    assert bau["erstrunden_go"] == mb.quote(1, 1)
    assert b["warnungen"]["audit_unbekannt"] == 0
    assert "Audit unbekannt" not in capsys.readouterr().err


@pytest.mark.parametrize("wert", [None, "unbekannt"])
def test_gespeicherter_unbekannter_audit_wert_ist_keine_nein_stimme(wert, capsys):
    h = huelle(1, anlass="bau")
    # Rechne-Grenze: explizite Unbekannt-Werte statt BOOLEAN-API-Fixture.
    b = mb.rechne([h], {h["id"]},
                  {mb.N_ERST_GO: [dict(obs=h["id"], wert=wert, anzahl=1,
                                       kommentar="zuordnung=zeitlich")]}, {}, {},
                  date(2026, 11, 1), date(2026, 11, 4), HEUTE)
    assert b["zellen"][0]["erstrunden_go"] == mb.quote(0, 0)
    assert b["warnungen"]["audit_unbekannt"] == 1
    assert b["warnungen"]["ohne_audit"] == 0
    assert "Audit unbekannt" in capsys.readouterr().err


def test_wilson_gegen_scipy():
    q = mb.quote(7, 40)
    ci = binomtest(7, 40).proportion_ci(confidence_level=0.95, method="wilson")
    assert (q["von"], q["bis"], q["quote"]) == (ci.low, ci.high, 7 / 40)
    assert q["zu_wenig"] is False and mb.quote(1, 29)["zu_wenig"] is True


def test_zu_wenig_faelle_und_keine_werte_im_text(fake):
    hs = [huelle(i) for i in range(1, 41)]
    scores = [("urteil_stimmt_mit_zweitpruefer", i % 2 == 0, "o%d" % i, "2026-11-02") for i in range(1, 41)]
    scores += [("fund_bestaetigt", True, "o1", "2026-11-02")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    z = b["zellen"][0]
    assert z["trefferquote"]["n"] == 1 and z["trefferquote"]["von"] is not None   # Bereich steht in JSON
    t = mb.text(b)
    assert "zu wenig Fälle (n=1)" in t                                          # n < 30: keine Quote
    assert "50 % [" in t and "n=40" in t                                        # n >= 30: Quote + Bereich
    assert "(ohne Fassung)" in t
    assert "keine Werte" in t                                                  # Erstrunden-GO fehlt ganz


def test_uebersehen_fehlt_ganz_ist_keine_werte(fake):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["zellen"][0]["uebersehen"]["quelle_vorhanden"] is False
    assert "keine Werte" in mb.text(b)


def test_w2_w8_ueberschneidung_zaehlt_einmal_und_14_tage_fenster(fake):
    hs = [huelle(1, welle="A"), huelle(2, welle="B"), huelle(3, welle="C"), huelle(4, welle="D")]
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-01") for i in (1, 2, 3, 4)]
    scores += [("landen_tests_gruen", True, "o1", "2026-11-02"),   # 28 Tage vor heute -> zaehlt
               ("landen_tests_gruen", True, "o2", "2026-11-02"),
               ("landen_tests_gruen", True, "o3", "2026-11-20")]   # 10 Tage -> zu jung; D: kein Landedatum
    scores += [("fehler_uebersehen", True, "o1", "2026-11-06"),   # W2 an o1
               ("go_paar_signal", "uebersehen", "o1", "2026-11-06"),   # W8 an o1 (Ueberschneidung)
               ("go_paar_signal", "uebersehen", "o2", "2026-11-06")]   # nur W8 an o2
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    u = b["zellen"][0]["uebersehen"]
    assert (u["nenner_go"], u["w2"], u["w8"], u["gesamt"]["k"]) == (2, 1, 2, 2)    # o1 nur einmal in der Union
    assert b["warnungen"]["go_zu_jung"] == 1 and b["warnungen"]["go_ohne_landedatum"] == 1
    assert "(W2 1 · W8 2 · W8b 0)" in mb.text(b)                                   # Quellen getrennt genannt


def test_pruef_urteil_gesamt_und_scores_ohne_huelle(fake):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02"),
                            ("pruef_urteil", "NO-GO", "fremd", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 2 and b["warnungen"]["ohne_huelle"] == {"pruef_urteil": 1}


def test_zeilen_limit_kleinster_block_bricht_laut_ab(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 2)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-02") for i in range(1, 4)]   # 3 Zeilen zur selben Uhrzeit
    fake(Fake([huelle(1)], scores))
    with pytest.raises(mb.BerichtFehler, match="Zeilen-Limit") as fehler:
        mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert "2026-11-02 12:00:00" in str(fehler.value)                     # Beginn mit Uhrzeit


def _tag_holen():
    von, bis = (datetime.fromisoformat("2026-11-0%dT00:00:00+00:00" % t) for t in (2, 3))
    return mb.scores_holen((mb.N_URTEIL,), (), von, bis)


def test_tag_ueber_limit_wird_unter_den_tag_geteilt(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    uhr = ("00:00:00", "03:10:00", "09:45:30", "13:00:00", "18:20:00", "23:59:59")
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-02T" + u) for i, u in enumerate(uhr, 1)]
    fake(Fake([huelle(1)], scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 6


def test_zeile_auf_teilungsgrenze_zaehlt_einmal(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-02T" + u)
              for i, u in enumerate(("06:00:00", "12:00:00", "18:00:00"), 1)]
    f = fake(Fake([], scores))
    assert sorted(z["obs"] for z in _tag_holen()) == ["o1", "o2", "o3"]
    abfragen = [json.loads(p["query"]) for _, p in f.aufrufe]
    assert [(q["fromTimestamp"], q["toTimestamp"]) for q in abfragen[1:]] == [   # gesendet: bis minus 1 ms
        ("2026-11-02T00:00:00+00:00", "2026-11-02T11:59:59.999000+00:00"),
        ("2026-11-02T12:00:00+00:00", "2026-11-02T23:59:59.999000+00:00")]


def test_letzte_millisekunde_vor_teilungsgrenze_geht_nicht_verloren(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-02T" + u)
              for i, u in enumerate(("06:00:00", "11:59:59.999", "18:00:00"), 1)]
    f = fake(Fake([], scores))
    assert sorted(z["obs"] for z in _tag_holen()) == ["o1", "o2", "o3"]
    assert len(f.aufrufe) == 3                                                    # wurde geteilt


def test_zeile_um_mitternacht_nach_fensterende_zaehlt_nicht(fake):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-04T23:59:59.999"),
                            ("pruef_urteil", "GO", "o1", "2026-11-05T00:00:00")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 1


def test_tag_unter_limit_eine_einzige_abfrage(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    f = fake(Fake([], [("pruef_urteil", "GO", "o%d" % i, "2026-11-02") for i in (1, 2)]))
    assert len(_tag_holen()) == 2 and len(f.aufrufe) == 1


def test_tagesblock_teilung_sammelt_alle_zeilen(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-0%d" % (1 + i % 4)) for i in range(1, 7)]
    f = fake(Fake([huelle(1)], scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 6
    kategorie = [a for a in f.aufrufe if "scores-categorical" in a[1].get("query", "")]
    assert len(kategorie) > 1                                                        # Fenster wurde geteilt


def test_huellen_seitengrenze_bricht_laut_ab(fake, monkeypatch):
    monkeypatch.setattr(mb, "HUELLEN_MAX_SEITEN", 3)
    fake(Fake([], seiten=True))
    with pytest.raises(mb.BerichtFehler, match="Seiten-Grenze"):
        mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)


def test_ohne_auftrag_steht_sichtbar_im_bericht(fake):
    """Fehler: unbekannte Welle verschwindet und erbt eine fremde Landung.
    Naechster: test_kosten_je_spur_mittel prueft nur vorhandene Auftraege.
    """
    hs = [huelle(1, welle="unbekannt", rolle="pruefer"),
          huelle(2, welle=None, rolle="pruefer")]
    fake(Fake(hs, [(mb.N_URTEIL, "GO", "o1", "2026-11-02"),
                   (mb.N_LANDEN, True, "o1", "2026-11-01")], kosten={"t1": 0.4}))
    b = mb.bericht(date(2026, 11, 1), HEUTE, heute=date(2026, 12, 1))
    assert "## Ohne Auftrag" in mb.text(b)
    assert b["ohne_auftrag"] == [{"rolle": "pruefer", "laeufe": 2,
                                  "kosten_usd": 0.4, "kosten_n": 1}]
    assert b["warnungen"]["go_ohne_landedatum"] == 1


def test_abo_ohne_betrag_ist_nicht_preis_fehlt(fake):
    """Fehler: Abo ohne Listenpreis bleibt unsichtbar.
    Naechster: test_kosten_legende_nennt_einheitlichen_listenpreis_gegenwert
    prueft die Legende, nicht die getrennten Fallzahlen.
    """
    hs = [huelle(i) for i in range(1, 5)]
    for h, art in zip(hs, ["abo", "abo", "ungewiss", None]):
        if art is not None:
            h["metadata"]["kostenart"] = art
    fake(Fake(hs, kosten={"t1": 0.5}))
    b = mb.bericht(date(2026, 11, 1), HEUTE, heute=HEUTE)
    assert b["kostenarten"] == {
        "abo": {"mit_listenpreis": 1, "ohne_listenpreis": 1},
        "ungewiss": {"mit_listenpreis": 0, "ohne_listenpreis": 1},
        "vor_e1": {"mit_listenpreis": 0, "ohne_listenpreis": 1}}
    t = mb.text(b)
    assert "## Kosten-Art" in t
    assert "Abo: 2" in t and "Kontingent: ungewiss" in t
    assert "vor E1" in t


def test_ohne_kosten_heisst_nicht_abgefragt(fake, monkeypatch):
    """Faengt vermeintliche Preisluecke durch --ohne-kosten; nicht Serverpreise.
    Naechster: test_abo_ohne_betrag_ist_nicht_preis_fehlt fragt Kosten ab.
    """
    h = huelle(1, welle=None)
    h['metadata']['kostenart'] = 'abo'
    fake(Fake([h], kosten={'t1': .5}))
    def verboten(*a):
        pytest.fail('Kostenabfrage trotz --ohne-kosten')
    monkeypatch.setattr(mb, 'kosten_holen', verboten)
    b = mb.bericht(date(2026, 11, 1), HEUTE, heute=HEUTE, kosten_lesen=False)
    assert b['kosten_abgefragt'] is False
    assert b['kostenarten']['abo'] == {'mit_listenpreis': None, 'ohne_listenpreis': None}
    assert b['ohne_auftrag'][0]['kosten_usd'] is None
    assert b['ohne_auftrag'][0]['kosten_n'] is None
    t = mb.text(b)
    assert 'Abo: 1 Laeufe; Listenpreis: nicht abgefragt' in t
    assert 'mit Listenpreis: 0' not in t and 'ohne Listenpreis:' not in t
    assert 'nicht abgefragt' in t.split('## Ohne Auftrag')[1].split('## Kosten-Art')[0]


def test_kostenart_unter_altem_collector_namen(fake):
    """Faengt Abo als vor E1 bei altem Collector, nicht Serverpreisberechnung.
    Naechster: test_abo_ohne_betrag_ist_nicht_preis_fehlt nutzt direkte Merkmale.
    """
    h = huelle(1)
    h["metadata"]["attributes.langsmith.metadata.kostenart"] = "abo"
    fake(Fake([h]))
    b = mb.bericht(date(2026, 11, 1), HEUTE, heute=HEUTE)
    assert b["kostenarten"]["abo"]["ohne_listenpreis"] == 1
    assert b["kostenarten"]["vor_e1"]["ohne_listenpreis"] == 0


def test_kosten_je_spur_mittel(fake):
    fake(Fake([huelle(1), huelle(2), huelle(3)], kosten={"t1": 2.0, "t2": 4.0}))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE)
    z = b["zellen"][0]
    assert z["kosten_usd"] == 3.0 and z["kosten_n"] == 2 and z["laeufe"] == 3


def test_huelle_ausserhalb_fenster_zaehlt_nicht_als_lauf(fake):
    fake(Fake([huelle(1, start="2026-10-20T00:00:00Z"), huelle(2)]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["huellen_im_fenster"] == 1


def test_main_json_und_fehler_exit(fake, capsys):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02")]))
    assert mb.main(["--von", "2026-11-01", "--bis", "2026-11-04", "--json", "--ohne-kosten"]) == 0
    assert json.loads(capsys.readouterr().out)["pruef_urteil_gesamt"] == 1

    def kaputt(*_a, **_k):
        raise sb.SpurenBackendFehler("Langfuse nicht erreichbar bei /x (URLError)")
    fake(kaputt)
    assert mb.main(["--von", "2026-11-01", "--bis", "2026-11-04"]) == 1
    assert "nicht erreichbar" in capsys.readouterr().err


def test_bis_ist_inklusive_tagesende_und_standardfenster(fake):
    f = fake(Fake([huelle(1)]))
    mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    q = json.loads([a for a in f.aufrufe if a[0].endswith("/metrics")][0][1]["query"])
    # Server zaehlt `toTimestamp` mit: gesendet wird die letzte Millisekunde des --bis-Tages.
    assert q["fromTimestamp"].startswith("2026-11-01T00:00") and q["toTimestamp"].startswith("2026-11-04T23:59:59.999")
    with pytest.raises(mb.BerichtFehler):
        mb.bericht(date(2026, 11, 5), date(2026, 11, 4), HEUTE)
    assert mb.STANDARD_FENSTER_TAGE == 28


def test_landedatum_unabhaengig_vom_berichtsende(fake):
    """GO 01.11., Bau-Huelle 05.11. traegt die Landung 06.11., Stand 30.11., Berichtsende 04.11."""
    hs = [huelle(1, welle="A", start="2026-11-01T10:00:00Z"),
          huelle(2, modell="bauer", art="unbekannt", anlass="bau", welle="A", start="2026-11-05T10:00:00Z")]
    scores = [("pruef_urteil", "GO", "o1", "2026-11-01"), ("landen_tests_gruen", True, "o2", "2026-11-06"),
              ("fehler_uebersehen", True, "o1", "2026-11-10")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = next(z for z in b["zellen"] if z["modell"] == "m1")
    assert z["uebersehen"]["nenner_go"] == 1 and z["uebersehen"]["gesamt"]["k"] == 1
    assert b["warnungen"]["go_ohne_landedatum"] == 0


def test_fassungen_teilen_zelle_nicht_und_werden_alle_sortiert_ausgegeben(fake):
    fake(Fake([huelle(1, fassung="b"), huelle(2, attr_fassung="a")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert len(b["zellen"]) == 1
    z = b["zellen"][0]
    assert z["laeufe"] == 2 and list(z["prompt_fassungen"].items()) == [("a", 1), ("b", 1)]
    assert "a (1); b (1)" in mb.text(b)
    assert "noch nicht verfügbar (W5a)" not in mb.text(b)
    fake(Fake([huelle(i, fassung="b" if i < 3 else "a") for i in range(1, 4)]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert list(b["zellen"][0]["prompt_fassungen"].items()) == [("b", 2), ("a", 1)]


def test_exit_eins_wenn_nicht_geschrieben(fake, monkeypatch, capsys):
    import ablage_zustand

    fake(Fake([]))
    monkeypatch.setattr(ablage_zustand, 'aendere', lambda *_a, **_kw: False)
    code = mb.main(['--von', '2026-11-01', '--bis', '2026-11-04',
                    '--ohne-kosten', '--hinweise-schreiben'])
    assert 'NICHT geschrieben' in capsys.readouterr().err
    assert code == 1


@pytest.mark.parametrize("schreiben,fehler", [(False, False), (True, False), (True, True)])
def test_main_hinweise_nur_mit_flag_und_schreibfehler_laut(fake, monkeypatch, capsys, schreiben, fehler):
    import ablage_zustand
    import modell_hinweise
    hs = [huelle(i, modell="a" if i <= 30 else "b", rolle="pruefer-audit") for i in range(1, 61)]
    scores = [(mb.N_FUND, i > 30, "o%d" % i, "2026-11-02") for i in range(1, 61)]
    # E3: lesbare Laufdaten brauchen echte Format-Urteile, sonst haelt die
    # Reissleine zurecht vor dem Schreiben von Modell-Hinweisen an.
    scores += [(mb.N_URTEIL, "GO", "o%d" % i, "2026-11-02") for i in range(1, 61)]
    fake(Fake(hs, scores))
    if fehler:
        monkeypatch.setattr(ablage_zustand, "aendere", lambda *_a, **_kw: False)
    argv = ["--von", "2026-11-01", "--bis", "2026-11-04", "--ohne-kosten"]
    assert mb.main(argv + (["--hinweise-schreiben"] if schreiben else [])) == (1 if fehler else 0)
    err = capsys.readouterr().err
    assert Path(ablage_zustand.pfad(modell_hinweise.DATEI)).exists() == (schreiben and not fehler)
    if schreiben and not fehler:
        daten = ablage_zustand.lies(modell_hinweise.DATEI)
        assert [(h["modell"], h["art"]) for h in daten["hinweise"]] == [("a", "abfall"), ("b", "heraus")]
        assert "Hinweise: 2 geschrieben" in err
        assert datetime.fromisoformat(daten["lauf_um"]).tzinfo is not None
        assert date.fromisoformat(daten["stand"]).isoformat() == daten["stand"]
    elif fehler:
        assert "NICHT geschrieben" in err
    else:
        assert not err


def test_hinweise_schreiben_ohne_stdout_stderr_wie_unter_pythonw(fake, monkeypatch):
    """pythonw.exe startet ohne sys.stdout/sys.stderr (None): der Lauf darf daran nicht scheitern."""
    import ablage_zustand
    import modell_hinweise
    hs = [huelle(i, modell="a" if i <= 30 else "b", rolle="pruefer-audit") for i in range(1, 61)]
    scores = [(mb.N_FUND, i > 30, "o%d" % i, "2026-11-02") for i in range(1, 61)]
    scores += [(mb.N_URTEIL, "GO", "o%d" % i, "2026-11-02") for i in range(1, 61)]
    fake(Fake(hs, scores))
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    argv = ["--von", "2026-11-01", "--bis", "2026-11-04", "--ohne-kosten", "--hinweise-schreiben"]
    assert mb.main(argv) == 0
    assert Path(ablage_zustand.pfad(modell_hinweise.DATEI)).exists()
