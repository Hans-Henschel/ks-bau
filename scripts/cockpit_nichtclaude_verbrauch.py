"""W13 E4b: Nicht-Claude-Verbrauch aus Observations, bewertet zum Listenpreis.

Beruehrt: dieses Modul und tests/test_cockpit_nichtclaude_verbrauch.py.
Abhaengigkeiten (nur lesen): spuren_backend._anfrage, langfuse_modelle;
Schreibziel: ablage_zustand / nichtclaude_verbrauch.json.
Konsument: cockpit_realkosten_quelle. notwendigkeit: muss. Keine Rohdaten, Zugangsdaten oder URLs im Ergebnis.

Vertrag: tage[UTC-date][Modell] = usd, tokens, beobachtungen, ohne_preis,
anbieter, cache_fehlt, aufschlag_offen_usd, aufschlag_unbekannt. Tage tragen rechnung=RECHNUNG;
die neuen Ablagefelder sind optional fuer vorhandene Tage.
Hauptabfrage: core,basic,model,usage. Nur bei Bedarf pi-Kennungen (core),
bei fehlendem Cache pi/opencode-Metadaten (core,metadata), Zuordnung per id.
heute enthaelt tag, modelle, modelle_ohne_preis, text. preis_stand
nennt Quellbezeichnung (keine URL), Abrufdatum und art=liste. Unbepreiste
Beobachtungen werden nicht als Nullwert zur bepreisten Teilsumme addiert.
"""
import ast
from contextlib import redirect_stdout
from datetime import date, datetime, time, timedelta, timezone
import io
import json
import math
from pathlib import Path
import re
import threading
from time import monotonic

import ablage_zustand as az
import langfuse_modelle as lm
import spuren_backend as sb

ABLAGE = "nichtclaude_verbrauch.json"  # W13 E4b, eigener Ablage-Vertrag.
FENSTER_TAGE = 30  # W13 Entscheid 14: abgeschlossene UTC-Tage, heute separat.
WOCHENLAUF = timedelta(days=7)  # W13 E4b: Altimporte spaetestens nach 7 Tagen.
NACHLESE = timedelta(hours=24)  # Messung 21.12.: spaetester Eingang 3,47 h.
EIN_TAG = timedelta(days=1)  # UTC-Kalendertag, W13 E4b.
LF_FRIST_S = 10  # Bestand cockpit_quellen.LF_FRIST_S; je Abfrage, kein Retry.
SEITENGROESSE = 1000  # API-Maximum, gemessen 21.12.: 1001 liefert HTTP 400.
RECHNUNG = 3  # E8b-6: auch Tage mit leerer Nachfrage (Marke 2) neu rechnen.
# Langfuse-Exporter: voller Metadaten-Pfad, Praxis-Probe 30.12.2026.
# Die Kurzform liefert dort leer; siehe Bauplan W13 E8b-6, Merkmal 1.
CLI_METADATUM = 'attributes.langsmith.metadata.ks_verbrauch_cli'
METADATEN_SEITENGROESSE = 250  # Messung 30.12.: laengste Seite 2,4 s statt 12,5 s.
VERBRAUCH_NAME = 'cli_adapter.verbrauch'  # cli_adapter.VERBRAUCH_NAME.
TOKEN_JE_MIO = 1_000_000  # Preiseinheit langfuse_modelle.preise_abrufen.
ANBIETER = {"commandcode/": "Command Code", "opencode-go/": "opencode-go",
            "openai/": "ChatGPT/Codex", "agy/": "Agy"}  # BEKANNTE_ANBIETER.
PREIS_PRAEFIXE = (*ANBIETER, "deepseek/", "z-ai/", "opencode/")
# Entscheid 14 / Messung 21.12.: auch Zen-Aliase, ohne Anbieter-Zuordnung.
ARTEN = ("eingabe", "ausgabe", "cache_lesen", "cache_schreiben_5m", "cache_schreiben_1h")
CACHE_SCHLUESSEL = {k for art in ARTEN[2:] for k in lm.PREIS_SCHLUESSEL[art]}
CACHE_DETAILS = 'attributes.gen_ai.usage.input_token_details'  # Exporter, W13 Messbeleg.
PREIS_WIEDERHOLUNG = timedelta(hours=1)  # E4c: BAUCH; bei Ausfall fruehestens nach 1 h.
UNBEKANNT = "unbekanntes Modell"  # E4c: niemals fremden Freitext ausgeben.
PREIS_FELDER = ("eingabe", "ausgabe", "cache_lesen")
FILTER = json.dumps([
    {"type": "string", "column": "type", "operator": "=", "value": "GENERATION"},
    {"type": "string", "column": "providedModelName", "operator": "does not contain", "value": "claude"}])
QUELLEN = {lm.MODELSDEV_URL: "models.dev", lm.OPENCODE_URL: "opencode"}
ORCA_CLAUDE = ('claude-', 'claude/', 'anthropic/')  # W13 E5a: nur native Orca-Modelle.
ZUSATZ_FILTER = tuple(json.dumps([
    {"type": "string", "column": "type", "operator": "=", "value": "GENERATION"},
    {"type": "string", "column": "providedModelName", "operator": "starts with", "value": prefix},
    {"type": "string", "column": "providedModelName", "operator": "contains", "value": "claude"}])
    for prefix in ANBIETER) + (json.dumps([
        {"type": "string", "column": "type", "operator": "=", "value": "GENERATION"},
        {"type": "string", "column": "providedModelName", "operator": "contains", "value": "claude"},
        {"type": "string", "column": "providedModelName", "operator": "contains", "value": "/"},
        {"type": "string", "column": "providedModelName", "operator": "does not contain", "value": "anthropic/"},
        {"type": "string", "column": "providedModelName", "operator": "does not contain", "value": "claude/"}]),)
# E5a2: letzte Abfrage fuer unbekannte Wege; Client entfernt bekannte Anbieter.
# Die Filter laden nie die grosse Orca-Claude-Menge.


class FormatFehler(ValueError):
    """Nur feste Diagnosen; externe Exception-Texte werden nie uebernommen."""


class AbrufFehler(FormatFehler):
    """Transport/Frist: fertige Ablagetage bleiben verwertbar."""


class AbfrageFristFehler(AbrufFehler):
    """Nur dieser Tagesabruf fehlt; das Gesamtbudget bleibt unabhaengig."""


class FristFehler(AbrufFehler):
    """Ausgeschoepfte Frist: keine weiteren Tagesabfragen in diesem Lauf."""


def _zahl(wert):
    if type(wert) not in (int, float) or not math.isfinite(wert) or wert < 0:
        raise FormatFehler("Zahl ungueltig")
    return wert


def _modellname(row):
    """W13 E5a2: derselbe Name wie im API-Filter, auch fuer Preis/Zuordnung."""
    name = row.get('providedModelName')
    return row.get('model') if name is None or name == '' else name


def _modell(name):
    # Modelle sind Kennungen, niemals Freitext, Adressen oder URLs.
    if (not isinstance(name, str) or '://' in name or re.search(r'@[^/]*\.', name)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@+\-]*", name)):
        raise FormatFehler("Modell ungueltig")
    return name


def _leer():
    return {"lesbar": False, "hinweis": "Quelle nicht lesbar: übrige Anbieter",
            "tage": {}, "heute": {}, "modelle_ohne_preis": [], "preis_stand": {}}


def _frist(ende, uhr):
    if ende is not None and uhr() >= ende:
        raise FristFehler("Budget ueberschritten")


def _abfrage(funktion, ende, uhr):
    """Wie cockpit_quellen._lf_lesen: Daemon ohne Schreibrechte auf die Ablage.

    Bei Fristablauf kann ein blockierter Transport noch auslaufen; sein Ergebnis
    wird verworfen. Nur der aufrufende Thread bewertet und schreibt fertige Tage.
    """
    _frist(ende, uhr)
    start = uhr()
    rest = LF_FRIST_S if ende is None else min(LF_FRIST_S, ende - start)
    if rest <= 0:
        raise FristFehler("Budget ueberschritten")
    result = []

    def lesen():
        try:
            result.append((True, funktion()))
        except (OSError, ValueError, KeyError, TypeError, UnicodeError, sb.SpurenBackendFehler):
            result.append((False, None))

    worker = threading.Thread(target=lesen, daemon=True)
    worker.start()
    worker.join(timeout=rest)
    if worker.is_alive() or not result or uhr() - start >= LF_FRIST_S:
        _frist(ende, uhr)
        raise AbfrageFristFehler("Abfragefrist ueberschritten")
    _frist(ende, uhr)
    ok, daten = result[0]
    if not ok:
        raise AbrufFehler("Abfrage fehlgeschlagen")
    return daten


def _stempel(text):
    if not isinstance(text, str):
        raise FormatFehler("Zeit ungueltig")
    wert = datetime.fromisoformat(text)
    if wert.utcoffset() is None:
        raise FormatFehler("Zeit ungueltig")
    return wert.astimezone(timezone.utc)


def _preis_info(info):
    """Nur benoetigte Felder speichern, URLs in feste Quellbezeichnungen wandeln."""
    if not isinstance(info, dict) or info.get("preis_quelle") != "liste":
        return None
    abruf = info.get("abruf_datum")
    if not isinstance(abruf, str) or date.fromisoformat(abruf).isoformat() != abruf:
        raise FormatFehler("Preisdatum ungueltig")
    stufen = info.get("stufen")
    if not isinstance(stufen, list) or not stufen:
        raise FormatFehler("Preisstufen fehlen")
    sauber = []
    for s in stufen:
        if not isinstance(s, dict) or not isinstance(s.get("preise"), dict):
            raise FormatFehler("Preisstufe ungueltig")
        b = s.get("bedingung")
        if b is not None:
            if not isinstance(b, dict):
                raise FormatFehler("Preisschwelle ungueltig")
            b = {"value": _zahl(b.get("value"))}
        p = {k: _zahl(v) for k, v in s["preise"].items()
             if k in (*PREIS_FELDER, "cache_schreiben_5m", "cache_schreiben_1h", "input_cache_creation")
             or k.startswith("input_cache_creation_")}
        sauber.append({"bedingung": b, "preise": p})
    if not any(s["bedingung"] is None for s in sauber):
        raise FormatFehler("Standardpreis fehlt")
    quelle = info.get("quelle")
    quelle = QUELLEN.get(quelle, quelle if quelle in QUELLEN.values() else "öffentlicher Preiskatalog")
    return {"abruf_datum": abruf, "quelle": quelle, "preis_quelle": "liste", "stufen": sauber}


def _ablage_pruefen(roh):
    if (not isinstance(roh, dict) or type(roh.get('schema')) is not int
            or roh['schema'] != az.SCHEMA or not isinstance(roh.get('eintraege'), dict)):
        raise FormatFehler('Ablageform ungueltig')
    zustand = roh['eintraege']
    for feld in ('preis_versuch_zeit', 'gesamtlauf_begonnen_am', 'letzter_gesamtlauf'):
        if feld in zustand:
            _stempel(zustand[feld])
    for feld in ('preise', 'tage', 'preis_quellen_erfolg_am'):
        if not isinstance(zustand.get(feld, {}), dict):
            raise FormatFehler('Ablageform ungueltig')
    for name, info in zustand.get('preise', {}).items():
        _modell(name)
        if _preis_info(info) is None:
            raise FormatFehler('Preisablage ungueltig')
    for tag, daten in zustand.get('tage', {}).items():
        if date.fromisoformat(tag).isoformat() != tag or not isinstance(daten, dict):
            raise FormatFehler('Tagesablage ungueltig')
        if not isinstance(daten.get('modelle'), dict) or not isinstance(daten.get('preis_stand'), dict):
            raise FormatFehler('Tagesablage ungueltig')
        if 'rechnung' in daten and (type(daten['rechnung']) is not int or daten['rechnung'] < 0):
            raise FormatFehler('Rechnungsmarke ungueltig')
        for feld in ('fertig_gelesen_am', 'gelesen_am', 'gesamtlauf'):
            if feld in daten:
                _stempel(daten[feld])
        bekannt = daten.get('preise_bekannt', daten['preis_stand'])
        if not isinstance(bekannt, (list, dict)):
            raise FormatFehler('Preisablage ungueltig')
        for name, wert in daten['modelle'].items():
            if name != UNBEKANNT:
                _modell(name)
            if not isinstance(wert, dict) or not isinstance(wert.get('anbieter'), str):
                raise FormatFehler('Modellablage ungueltig')
            for feld in ('tokens', 'beobachtungen', 'ohne_preis'):
                _zahl(wert.get(feld))
            if 'ohne_menge' in wert:
                _zahl(wert['ohne_menge'])
            if any(feld in wert and (type(wert[feld]) is not int or wert[feld] < 0)
                   for feld in ('cache_fehlt', 'aufschlag_unbekannt')):
                raise FormatFehler('Hinweiszaehler ungueltig')
            if 'aufschlag_offen_usd' in wert:
                _zahl(wert['aufschlag_offen_usd'])
            if 'unbekannte_token_arten' in wert:
                arten = wert['unbekannte_token_arten']
                if not isinstance(arten, dict):
                    raise FormatFehler('Tokenartenablage ungueltig')
                for art, n in arten.items():
                    _modell(art)
                    if type(n) is not int or n < 0:
                        raise FormatFehler('Tokenartenzaehler ungueltig')
            if 'usd' not in wert:
                raise FormatFehler('Modellablage ungueltig')
            if wert['usd'] is not None:
                _zahl(wert['usd'])
        for info in daten['preis_stand'].values():
            if (not isinstance(info, dict) or not isinstance(info.get('quelle'), str)
                    or info.get('art') != 'liste'):
                raise FormatFehler('Preisstand ungueltig')
            date.fromisoformat(info['abruf_datum'])
    return zustand


def _ablage_lesen():
    """Inhaltsschaden sichern; Betriebssystem-/Schlossfehler nie ueberschreiben."""
    pfad = Path(az.pfad(ABLAGE))
    if not pfad.exists():
        return {}, False
    with az._rotation()._Schloss(str(pfad)) as schloss:
        if not schloss.hat:
            raise OSError('Ablage gesperrt')
        try:
            with open(pfad, 'r', encoding='utf-8') as datei:
                roh = json.load(datei)
            return _ablage_pruefen(roh), False
        except FileNotFoundError:
            return {}, False
        except (ValueError, UnicodeError, TypeError, KeyError, OverflowError):
            # Zeitstempel dient nur der Sicherungskennung, nie einer Laufzeitgrenze.
            sicherung = pfad.with_name(pfad.name + '.' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
            if sicherung.exists():
                raise OSError('Ablagesicherung vorhanden') from None
            pfad.rename(sicherung)  # Unter demselben Bestandsschloss, niemals loeschen.
            return {}, True


def _speichern(zustand):
    # Ablage-Fehlertexte enthalten Pfade; nach aussen nur die feste Diagnose.
    if not az.aendere(ABLAGE, lambda _: zustand, melder=lambda _: None):
        raise FormatFehler("Ablage nicht schreibbar")


def _preise(zustand, jetzt, ende, uhr, holen):
    preise = zustand.setdefault("preise", {})
    if not isinstance(preise, dict):
        raise FormatFehler("Preisablage ungueltig")
    versuch = zustand.get("preis_versuch_zeit")
    if versuch and jetzt - _stempel(versuch) < PREIS_WIEDERHOLUNG:
        return preise
    erfolge = zustand.setdefault("preis_quellen_erfolg_am", {})
    if not isinstance(erfolge, dict):
        raise FormatFehler("Preisquellenablage ungueltig")
    if all(erfolge.get(q) == jetzt.date().isoformat() for q in QUELLEN.values()):
        return preise
    _frist(ende, uhr)

    def listen_holen(url):
        if url == lm.MOAT_URL:
            raise OSError("Sparpreis-Quelle ausgeschlossen")
        daten = _abfrage(lambda: (holen or lm._oeffentlich_holen)(url), ende, uhr)
        # Valid JSON is not necessarily a catalogue. Guard the external shape
        # before the established parser; malformed individual entries are removed.
        if not isinstance(daten, dict):
            raise ValueError("Preiskatalog ungueltig")
        if url == lm.MODELSDEV_URL:
            sauber = {}
            for anbieter, katalog in daten.items():
                if not isinstance(katalog, dict) or not isinstance(katalog.get("models"), dict):
                    continue
                modelle = {}
                for name, modell in katalog["models"].items():
                    if not isinstance(modell, dict) or not isinstance(modell.get("cost", {}), dict):
                        continue
                    cost = modell.get("cost", {})
                    tiers = cost.get("tiers", [])
                    if not isinstance(tiers, list) or any(
                            not isinstance(t, dict) or not isinstance(t.get("tier", {}), dict)
                            for t in tiers):
                        continue
                    modelle[name] = modell
                sauber[anbieter] = {"models": modelle}
            if not sauber:
                raise ValueError("Preiskatalog ungueltig")
            erfolge[QUELLEN[url]] = jetzt.date().isoformat()
            return sauber
        if not isinstance(daten.get("data"), list):
            raise ValueError("Preiskatalog ungueltig")
        sauber = {"data": [m for m in daten["data"] if isinstance(m, dict)
                            and isinstance(m.get("id"), str) and isinstance(m.get("cost", {}), dict)]}
        erfolge[QUELLEN[url]] = jetzt.date().isoformat()
        return sauber

    # preise_abrufen faengt ausgefallene Teilquellen selbst; fehlende Eintraege
    # ersetzen niemals einen gespeicherten Listenpreis. Keine stdout-Lecks.
    try:
        with redirect_stdout(io.StringIO()):
            frisch = lm.preise_abrufen(holen=listen_holen, jetzt=jetzt)
        if not isinstance(frisch, dict):
            raise FormatFehler("Preiskatalog ungueltig")
        for name, info in frisch.items():
            try:
                _modell(name)
                if name.startswith(PREIS_PRAEFIXE) and not name.lower().startswith(ORCA_CLAUDE):
                    norm = _preis_info(info)
                    if norm is not None:
                        preise[name] = norm
            except (ValueError, TypeError, KeyError, OverflowError):
                continue  # E4c: ein kaputter Eintrag sperrt nur sich selbst.
        if all(erfolge.get(q) == jetzt.date().isoformat() for q in QUELLEN.values()):
            zustand["preis_erfolg_am"] = jetzt.date().isoformat()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
        # Echte Preis-Systemgrenze: zuletzt gespeicherte Preise mit altem Datum.
        pass
    zustand["preis_versuch_am"] = jetzt.date().isoformat()
    zustand["preis_versuch_zeit"] = jetzt.isoformat()
    _speichern(zustand)
    return preise


def _kosten(mengen, info, *, nur_grundtarif=False):
    if not any(mengen):
        return 0.0  # E4c: kein Verbrauch ist kein fehlender Preis.
    if info is None:
        return None
    kontext = math.fsum((mengen[0], mengen[2], mengen[3], mengen[4]))
    passend = [s for s in info["stufen"] if s["bedingung"] is None
               or (not nur_grundtarif and kontext > s["bedingung"]["value"])]
    stufe = max(passend, key=lambda s: -1 if s["bedingung"] is None else s["bedingung"]["value"])
    p = stufe["preise"]
    schreiben = p.get("cache_schreiben_5m",
                      p.get("input_cache_creation_5m", p.get("input_cache_creation")))
    if schreiben is None:
        # Keine Dauer erfinden: nur ein eindeutiger Quellpreis ist verwendbar.
        dauerpreise = {v for k, v in p.items() if k.startswith("input_cache_creation_")}
        if len(dauerpreise) == 1:
            schreiben = dauerpreise.pop()
    tarife = [p.get(k) for k in PREIS_FELDER] + [schreiben, p.get("cache_schreiben_1h", p.get("input_cache_creation_1h"))]
    if any(n and tarif is None for n, tarif in zip(mengen, tarife)):
        return None
    return _zahl(math.fsum(n / TOKEN_JE_MIO * tarif for n, tarif in zip(mengen, tarife) if n))


def claude_erfasst(name):
    """W16: entspricht den bestehenden, case-sensitiven Zusatzfiltern.

    Native Namen gehoeren Orca; Grossschreibung ohne kleines 'claude' wird
    bereits vom Basisfilter gelesen, genau wie vor dieser Auslagerung.
    """
    if not isinstance(name, str) or name.lower().startswith(ORCA_CLAUDE):
        return False
    return ('claude' not in name or name.startswith(tuple(ANBIETER)) or
            ('/' in name and 'anthropic/' not in name and 'claude/' not in name))


def _seiten(basis, ende, uhr):
    """Hauptabfrage und Nachfrage teilen Transportfrist und Cursor-Schutz."""
    cursor, gesehen = None, set()
    while True:
        params = dict(basis)
        if cursor:
            params['cursor'] = cursor
        antwort = _abfrage(lambda: sb._anfrage('GET', '/api/public/v2/observations', params), ende, uhr)
        if (not isinstance(antwort, dict) or not isinstance(antwort.get('data'), list)
                or not isinstance(antwort.get('meta'), dict)):
            raise FormatFehler('Seite ungueltig')
        for row in antwort['data']:
            if not isinstance(row, dict):
                raise FormatFehler('Beobachtung ungueltig')
            yield row
        _frist(ende, uhr)
        cursor = antwort['meta'].get('cursor')
        if cursor is None or cursor == '':
            break
        if not isinstance(cursor, str) or cursor in gesehen:
            raise FormatFehler('Cursor ungueltig oder wiederholt')
        gesehen.add(cursor)


def _beobachtungen(basis, ende, uhr):
    # Basis, vier Anbieter und unbekannte Wege. Leeres Praefix = Restmenge.
    # Client-Pruefung haelt die Mengen auch bei ungenauer API-Antwort disjunkt.
    for filter_, prefix in [(FILTER, None), *zip(ZUSATZ_FILTER, (*ANBIETER, ''))]:
        for row in _seiten({**basis, 'filter': filter_}, ende, uhr):
            name = _modellname(row)
            if isinstance(name, str) and name.lower().startswith(ORCA_CLAUDE):
                continue
            claude = isinstance(name, str) and 'claude' in name.lower()
            unbekannter_weg = (claude and claude_erfasst(name)
                                and not name.startswith(tuple(ANBIETER)))
            # Basisfilter ist case-sensitiv; Client-Partition bleibt disjunkt.
            basis_name = not isinstance(name, str) or 'claude' not in name
            if ((prefix is None and basis_name) or
                    (not basis_name and prefix and claude and name.startswith(prefix)) or
                    (not basis_name and prefix == '' and unbekannter_weg)):
                yield row


def _nachfrage(basis, cli, metadaten, ende, uhr):
    filter_ = json.dumps([
        {'type': 'string', 'column': 'name', 'operator': '=', 'value': VERBRAUCH_NAME},
        {'type': 'stringObject', 'column': 'metadata', 'key': CLI_METADATUM,
         'operator': '=', 'value': cli}])
    params = {**basis, 'filter': filter_, 'fields': 'core,metadata' if metadaten else 'core',
              'limit': METADATEN_SEITENGROESSE if metadaten else SEITENGROESSE}
    result = {}
    for row in _seiten(params, ende, uhr):
        kennung = row.get('id')
        if not isinstance(kennung, str) or not kennung or kennung in result:
            raise FormatFehler('Nachfragekennung ungueltig')
        result[kennung] = row
    return result


def _cache_aufteilung(row, usage):
    metadata = row.get('metadata')
    text = metadata.get(CACHE_DETAILS) if isinstance(metadata, dict) else None
    if not isinstance(text, str):
        return None
    try:
        details = ast.literal_eval(text)
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return None
    if not isinstance(details, dict):
        return None
    gelesen, geschrieben = details.get('cache_read'), details.get('cache_creation')
    if any(type(n) is not int or n < 0 for n in (gelesen, geschrieben)):
        return None
    try:
        eingabe = max((_zahl(usage[k]) for k in lm.PREIS_SCHLUESSEL['eingabe'] if k in usage), default=0)
    except FormatFehler:
        return None
    if gelesen + geschrieben > eingabe:
        return None
    return eingabe - gelesen - geschrieben, gelesen, geschrieben


def _nachlesen(rows, preise, basis, ende, uhr):
    """Nur passende Adapter-Eintraege; neue CLI-Quellen bleiben Einzelaufrufe."""
    cache, schwelle = {}, False
    for row in rows:
        if row.get('name') != VERBRAUCH_NAME:
            continue
        try:
            name = _modell(_modellname(row))
        except FormatFehler:
            continue  # Ungueltige Namen behandelt der Tagesleser wie bisher.
        info = preise.get(name)
        if info is None:
            continue
        usage = row.get('usageDetails')
        if not isinstance(usage, dict) or not usage:
            continue
        fehlt = not name.startswith('agy/') and not CACHE_SCHLUESSEL.intersection(usage)
        try:
            kontext = math.fsum(max((_zahl(usage[k]) for k in lm.PREIS_SCHLUESSEL[art]
                                    if k in usage), default=0) for art in (ARTEN[0], *ARTEN[2:]))
        except FormatFehler:
            continue  # Der bestehende Mengenschutz behandelt diesen Eintrag.
        hoch = any(s['bedingung'] is not None and kontext > s['bedingung']['value']
                   for s in info['stufen'])
        if fehlt or hoch:
            kennung = row.get('id')
            if not isinstance(kennung, str) or not kennung:
                raise FormatFehler('Adapterkennung fehlt')
            if fehlt:
                cache[kennung] = usage
            schwelle |= hoch
    if not cache and not schwelle:
        return set(), {}, set()
    pi = _nachfrage(basis, 'pi', bool(cache), ende, uhr)
    aufgeteilt = {kennung: wert for kennung, usage in cache.items() if kennung in pi
                 and (wert := _cache_aufteilung(pi[kennung], usage)) is not None}
    if set(cache) - set(pi):
        opencode = _nachfrage(basis, 'opencode', True, ende, uhr)
        for kennung, usage in cache.items():
            if kennung not in aufgeteilt and kennung in opencode:
                wert = _cache_aufteilung(opencode[kennung], usage)
                if wert is not None:
                    aufgeteilt[kennung] = wert
    return set(pi), aufgeteilt, set(cache) - set(aufgeteilt)


def _tag_lesen(tag, preise, ende, uhr):
    """Vollstaendigen Tag in lokalem Speicher sammeln; keine halben Tageswerte."""
    start = datetime.combine(tag, time.min, timezone.utc)
    basis = {"fromStartTime": start.isoformat(), "toStartTime": (start + EIN_TAG).isoformat(),
             "fields": "core,basic,model,usage", "limit": SEITENGROESSE, "filter": FILTER}
    rows = list(_beobachtungen(basis, ende, uhr))
    pi, aufgeteilt, cache_fehlt = _nachlesen(rows, preise, basis, ende, uhr)
    gruppen, preis_stand = {}, {}
    for row in rows:
        try:
            name = _modell(_modellname(row))
        except FormatFehler:
            name = UNBEKANNT
        if name.lower().startswith(ORCA_CLAUDE):
            continue  # Nur natives Claude gehoert ausschliesslich Orca.
        usage = row.get("usageDetails")
        ohne_angabe = not isinstance(usage, dict) or not usage
        if ohne_angabe:
            usage = {}  # Modell und Anbieter bleiben trotz fehlender Mengen bekannt.
        # Aliase beschreiben dieselbe Art. Maximalwert statt Addition;
        # ein mitgelieferter Null-Platzhalter verschluckt keinen Alias.
        try:
            mengen = [max((_zahl(usage[k]) for k in lm.PREIS_SCHLUESSEL[art] if k in usage), default=0)
                      for art in ARTEN]
            if row.get('id') in aufgeteilt:
                mengen[0], mengen[2], mengen[3] = aufgeteilt[row['id']]
            token = _zahl(math.fsum(mengen))
            unbekannte_art = False
        except FormatFehler:
            # Die Menge ist nicht bekannt, nicht der ganze Tag kaputt.
            mengen, token, unbekannte_art, ohne_angabe = [0] * len(ARTEN), 0, False, True
        # total ist optional: ein ungueltiger Gesamtwert entwertet nicht
        # die getrennt belegten Mengen und Kosten bekannter Arten.
        try:
            total = _zahl(usage['total']) if 'total' in usage else None
        except FormatFehler:
            total = None
            if token == 0:
                # Ungueltiges total belegt keine Null. Nur bekannte Mengen
                # koennen trotz eines defekten Gesamtfelds belastbar bleiben.
                ohne_angabe = True
        unbekannte_art = not ohne_angabe and token == 0 and total is not None and total > 0
        arten = set()
        if not ohne_angabe and not unbekannte_art:
            bekannte = {k for art in ARTEN for k in lm.PREIS_SCHLUESSEL[art]}
            # Fehlendes/ungueltiges total kann unbekannte Arten nicht ausschliessen.
            rest = total is None or total > token
            if rest:
                for art, wert in usage.items():
                    if art in bekannte or art == 'total':
                        continue
                    try:
                        if _zahl(wert) <= 0:
                            continue
                    except FormatFehler:
                        continue
                    try:
                        arten.add(_modell(art))
                    except FormatFehler:
                        arten.add('unbekannt')
        if unbekannte_art:
            token = total
        info = preise.get(name)
        summe = row.get('name') == VERBRAUCH_NAME and row.get('id') in pi
        usd = (None if ohne_angabe or unbekannte_art or (name == UNBEKANNT and token > 0)
               else _kosten(mengen, info, nur_grundtarif=summe))
        w = gruppen.setdefault(name, {"usd": [], "tokens": [], "beobachtungen": 0,
                                      "ohne_preis": 0, "ohne_menge": 0,
                                      "cache_fehlt": 0, "aufschlag_offen_usd": [],
                                      "aufschlag_unbekannt": 0,
                                      "unbekannte_token_arten": {}})
        w['cache_fehlt'] += int(row.get('id') in cache_fehlt)
        if summe and usd is not None:
            hoch = _kosten(mengen, info)
            if hoch is None:
                w['aufschlag_unbekannt'] += 1
            else:
                # Eine billigere obere Stufe erzeugt keinen Aufschlag.
                w['aufschlag_offen_usd'].append(_zahl(max(0, hoch - usd)))
        for art in arten:
            w['unbekannte_token_arten'][art] = w['unbekannte_token_arten'].get(art, 0) + 1
        w["tokens"].append(token)
        w["beobachtungen"] += 1
        if ohne_angabe or unbekannte_art:
            w['ohne_menge'] += 1
        if usd is None:
            w["ohne_preis"] += int(info is None if ohne_angabe or unbekannte_art else token > 0)
        else:
            w["usd"].append(usd)
            if info is not None and token > 0:
                preis_stand[name] = {"quelle": info["quelle"], "abruf_datum": info["abruf_datum"], "art": "liste"}
    modelle = {m: {"usd": (_zahl(math.fsum(w["usd"])) if w["usd"] and (any(w["usd"]) or not (w["ohne_preis"] or w["ohne_menge"])) else None),
                   "tokens": _zahl(math.fsum(w["tokens"])), "beobachtungen": w["beobachtungen"],
                   "ohne_preis": w["ohne_preis"], "ohne_menge": w['ohne_menge'],
                   "cache_fehlt": w['cache_fehlt'],
                   "aufschlag_unbekannt": w['aufschlag_unbekannt'],
                   "aufschlag_offen_usd": _zahl(math.fsum(w['aufschlag_offen_usd'])),
                   "unbekannte_token_arten": w['unbekannte_token_arten'], "anbieter": next(
                       (a for p, a in ANBIETER.items() if m.startswith(p)), "ohne Zuordnung")}
               for m, w in sorted(gruppen.items())}
    return {"modelle": modelle, "preis_stand": preis_stand, "rechnung": RECHNUNG,
            "preise_bekannt": sorted(set(modelle) & set(preise))}


def _ausgabe(tage, heute, bis, *, hinweis='', heute_abrufbar=True):
    fenster, zusaetzlich, preis_stand, ohne = {}, {}, {}, set()
    for tag, daten in sorted(tage.items()):
        modelle = daten["modelle"]
        preis_stand.update(daten["preis_stand"])
        datum = date.fromisoformat(tag)
        if datum <= bis:
            fenster[datum] = modelle
            ohne.update(m for m, w in modelle.items() if w["ohne_preis"])
        elif datum < heute:
            zusaetzlich[datum] = modelle
    aktuell = tage[heute.isoformat()]["modelle"] if heute_abrufbar else {}
    # W13 E5c: letzter erfolgreicher Datenabruf, getrennt vom Preisdatum.
    # Auch bei Heute-Ausfall bleibt der belegte Stand der erhaltenen Tage sichtbar.
    stand = max((d['gelesen_am'] for d in tage.values() if d.get('gelesen_am')), default=None)
    return {"lesbar": True, "hinweis": hinweis, "stand": stand,
            "tage": fenster, "zusaetzliche_tage": zusaetzlich,
            "heute": {"tag": heute, "modelle": aktuell, "text": "heute bisher",
                      "modelle_ohne_preis": sorted(m for m, w in aktuell.items() if w["ohne_preis"])}
                     if heute_abrufbar else {},
            "modelle_ohne_preis": sorted(ohne), "preis_stand": preis_stand}


def lesen(*, jetzt=None, ende=None, uhr=None, holen=None, bis=None):
    """UTC-Fenster lesen. ende ist eine absolute monotonic-Grenze des Sammlers.

    Ohne ende gilt nur die 10-s-Frist je Abfrage, kein heimliches Gesamtbudget.
    uhr ersetzt monotonic im Test; holen ersetzt nur oeffentliche Preisquellen.
    Fertige Tage ueberleben Fehler; ein offener Wochenlauf setzt dort fort.
    """
    jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt
    if jetzt.utcoffset() is None:
        raise ValueError("jetzt braucht eine Zeitzone")
    jetzt = jetzt.astimezone(timezone.utc)
    uhr = monotonic if uhr is None else uhr
    heute = jetzt.date()
    bis = min(heute - EIN_TAG, bis) if bis is not None else heute - EIN_TAG
    von = bis - EIN_TAG * (FENSTER_TAGE - 1)
    fenster = [(von + EIN_TAG * n).isoformat() for n in range((heute - von).days + 1)]
    tage = {}
    neu_aufgebaut = False
    heute_gelesen, heute_fehler = False, False
    tag_fehler = False
    ablage_fehler = False
    offene_tage = None
    # W13 E5f: drei Fehler in Folge statt 9 * 10 s Abfragefrist im
    # 90-s-Sammlerbudget zu verbrauchen (LF_FRIST_S / LF_BUDGET_S).
    FEHLER_IN_FOLGE = 3
    fehler_in_folge = 0

    def speichern():
        nonlocal ablage_fehler
        try:
            _speichern(zustand)
        except FormatFehler as exc:
            if str(exc) != 'Ablage nicht schreibbar':
                raise
            ablage_fehler = True
        except OSError:
            ablage_fehler = True

    try:
        _frist(ende, uhr)
        zustand, neu_aufgebaut = _ablage_lesen()
        tage = zustand.setdefault("tage", {})
        if not isinstance(tage, dict):
            raise FormatFehler("Tagesablage ungueltig")
        zustand["tage"] = tage = {t: d for t, d in tage.items() if t in fenster}
        try:
            preise = _preise(zustand, jetzt, ende, uhr, holen)
        except FormatFehler as exc:
            if str(exc) != 'Ablage nicht schreibbar':
                raise
            ablage_fehler = True
            preise = zustand['preise']
        zyklus = zustand.get("gesamtlauf_begonnen_am")
        letzter = zustand.get("letzter_gesamtlauf")
        if not zyklus and (not letzter or jetzt - _stempel(letzter) >= WOCHENLAUF):
            zyklus = zustand["gesamtlauf_begonnen_am"] = jetzt.isoformat()
        fehlversuche = set(zustand.get('fehlversuche', [])) & set(fenster)
        zustand['fehlversuche'] = sorted(fehlversuche)
        speichern()
        # W13 E5i: neue/faellige Tage vor bereits gescheiterten Tagen lesen.
        # Alle bleiben faellig; Gesamtfrist und Fehlerabbruch gelten weiter.
        reihenfolge = sorted(reversed(fenster), key=lambda t: t in fehlversuche)

        def faellig(text):
            alt = tage.get(text, {})
            if not isinstance(alt, dict):
                raise FormatFehler("Tagesablage ungueltig")
            preis_neu = any(w.get("ohne_preis", 0) > 0 and m in preise
                            and m not in alt.get("preise_bekannt", alt.get("preis_stand", {}))
                            for m, w in alt.get("modelle", {}).items())
            # W13 E5h/E8b-6: alte Mengen und Rechnung einmal neu lesen.
            alte_zaehler = (alt.get('rechnung') != RECHNUNG or
                           any('ohne_menge' not in w for w in alt.get('modelle', {}).values()))
            if (text not in fehlversuche and text != heute.isoformat() and alt.get("fertig_gelesen_am")
                    and not preis_neu and not alte_zaehler
                    and (not zyklus or alt.get("gesamtlauf") == zyklus)):
                return False
            return True

        offene_tage = {t for t in fenster if faellig(t)}
        for text in reihenfolge:
            if text not in offene_tage:
                continue
            tag = date.fromisoformat(text)
            try:
                daten = _tag_lesen(tag, preise, ende, uhr)
            except FristFehler:
                raise  # Nur die Gesamtfrist beendet auch gesunde aeltere Tage.
            except (FormatFehler, OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
                # Der alte volle Stand bleibt unveraendert und ohne neue
                # Zyklusmarke faellig. Teilstaende filtert die Fehlerausgabe.
                fehlversuche.add(text)
                zustand['fehlversuche'] = sorted(fehlversuche)
                speichern()
                tag_fehler = True
                heute_fehler |= tag == heute
                # W13 E6: nur Abruf-/Fristfehler zaehlen; eine gelieferte,
                # kaputte Seite belegt, dass der Abruf selbst geht.
                fehler_in_folge = fehler_in_folge + 1 if isinstance(exc, (AbrufFehler, OSError)) else 0
                if fehler_in_folge >= FEHLER_IN_FOLGE:
                    break
                continue
            fehler_in_folge = 0
            _frist(ende, uhr)
            if tag == heute:
                heute_gelesen = True
            tagesende = datetime.combine(tag + EIN_TAG, time.min, timezone.utc)
            daten['gelesen_am'] = jetzt.isoformat()
            if jetzt >= tagesende + NACHLESE:
                daten["fertig_gelesen_am"] = jetzt.isoformat()
            if zyklus:
                daten["gesamtlauf"] = zyklus
            tage[text] = daten
            offene_tage.discard(text)
            fehlversuche.discard(text)
            zustand['fehlversuche'] = sorted(fehlversuche)
            speichern()
        # W13 E6d: Fehltage bleiben faellig, halten aber die Wochen-Nachlese
        # gesunder Tage nicht dauerhaft offen. Bei Abbruch fehlen deren Marken.
        if zyklus and all(t in fehlversuche or tage.get(t, {}).get('gesamtlauf') == zyklus
                          for t in fenster):
            zustand["letzter_gesamtlauf"] = jetzt.isoformat()
            zustand.pop("gesamtlauf_begonnen_am", None)
            speichern()
        if heute_fehler or tag_fehler:
            raise AbrufFehler('Tagesabruf nicht abrufbar')
        return _ausgabe(tage, heute, bis,
                        hinweis=' · '.join(h for h in (
                            'Ablage neu aufgebaut' if neu_aufgebaut else '',
                            'Ablage nicht schreibbar' if ablage_fehler else '') if h))
    except AbrufFehler:
        fertige = {t: d for t, d in tage.items() if d.get('fertig_gelesen_am') or (
            d.get('gelesen_am') and _stempel(d['gelesen_am']) >= datetime.combine(
                date.fromisoformat(t) + EIN_TAG, time.min, timezone.utc))}
        if any(date.fromisoformat(t) <= bis for t in fertige):
            # Auch ein ausgefallenes Heute darf alte Rechnungen nicht verdecken.
            # Vor der Faelligkeitspruefung (z.B. Preisabruf gescheitert) sind
            # fehlende/alte Rechnungen und ungelesene Tage weiterhin erkennbar.
            if offene_tage is None:
                offene_tage = {t for t in fenster if tage.get(t, {}).get('rechnung') != RECHNUNG
                               or not tage.get(t, {}).get('fertig_gelesen_am')}
            alte_offen = any(date.fromisoformat(t) <= bis for t in offene_tage)
            hinweis = ' · '.join(h for h in (
                'heute nicht abrufbar' if not heute_gelesen else '',
                'ältere Tage nicht abrufbar' if alte_offen else '',
                'Ablage neu aufgebaut' if neu_aufgebaut else '',
                'Ablage nicht schreibbar' if ablage_fehler else '') if h)
            # Heute bleibt sichtbar, wenn es vor dem Backfill erfolgreich war.
            if heute_gelesen:
                fertige[heute.isoformat()] = tage[heute.isoformat()]
            return _ausgabe(fertige, heute, bis, hinweis=hinweis,
                            heute_abrufbar=heute.isoformat() in fertige)
        return _leer()
    except (FormatFehler, OSError, ValueError, TypeError, KeyError, OverflowError):
        return _leer()
