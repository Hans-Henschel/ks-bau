"""W-FIX-8: optionale Bot-Zuordnung und Einzelzuordnung, rein offline.

Betroffen: cockpit_quellen._routinen_karte, Sortier-Konfiguration, diese Tests.
Abhaengigkeiten: routinen()/Cockpit-Pruefer und ks_bau_sortierung/Export;
weiterer Aenderungsbedarf leer. Keine Zeitplan- oder Schema-Aenderung.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _plan():
    import worker_tafel

    return worker_tafel.zeitplan_lesen(ROOT / "docs/worker/zeitplan.json")


def _aktive_ohne_bot(plan):
    return [r["routine"] for r in plan["routinen"]
            if r.get("aktiv", True) and not r.get("bot")]


def test_jede_aktive_routine_traegt_bot():
    """T1: echter Zeitplan ohne Bot ist nicht per erzeugen --bot weckbar.

    Nachbar test_echter_zeitplan_beide_zweige_ohne_ausnahme prueft nur die
    Cockpit-Projektion, nicht die Vollstaendigkeit der Bot-Zuordnung.
    """
    fehlend = _aktive_ohne_bot(_plan())
    assert not fehlend, (f"Aktive Routinen ohne bot: {', '.join(fehlend)}; "
                         "Bot zuordnen und worker_automationen.py erzeugen --bot <bot> pruefen")


def test_aktive_ohne_bot_negativprobe():
    """T1-Gegenprobe: nur aktive fehlende/leere Zuordnungen werden gemeldet."""
    assert _aktive_ohne_bot({"routinen": [
        {"routine": "fehlt"}, {"routine": "leer", "bot": "", "aktiv": True},
        {"routine": "aus", "aktiv": False}, {"routine": "ok", "bot": "probe"},
    ]}) == ["fehlt", "leer"]


def _karte(routinen=None):
    return {"zustand": "nicht_messbar" if routinen is None else "gelesen",
            "grund": "Offline-Probe" if routinen is None else None,
            "erreichbar": routinen is not None,
            "routinen": routinen, "ausserhalb": {"routinen": []}}


def _orca_zeile(name):
    return {"name": name, "termine": [], "nächster_lauf": None, "kosten_usd_7d": None}


def _schema(daten, nachgeholt):
    import cockpit_erzeuger

    # E21 zaehlt Tafel-Routinen, nicht Karten-Zeilen: hier ist die Tafel leer.
    cockpit_erzeuger.schema_pruefen("routinen", dict(
        daten, gesamt_ampel="gruen", anzahl_routinen=0,
        handlungsbedarf=[], ausgeblieben=[], verspaetet_offen=[],
        nachgeholt=nachgeholt, laeuft=[], routinen=[], faelle=[]))


def test_karte_nicht_lesbar_routine_ohne_bot():
    """N1: KeyError im ungelesenen Zweig; nicht Browser-Anzeige.

    Naechster Test: test_routinen_quelle_nimmt_externe_zeile_in_schema_und_anzahl_auf
    in test_cockpit_quellen.py prueft externe Zeilen, nicht optionale Bots.
    """
    import cockpit_quellen

    echt = _plan()
    plan = dict(echt, wachen=[], routinen=[
        {"routine": "ohne-bot", "cron": "0 1 * * *"},
        {"routine": "mit-bot", "cron": "0 2 * * *", "bot": "probe-bot"}])
    daten, nachgeholt, _ = cockpit_quellen._routinen_karte(_karte(), plan)
    zeilen = {r["name"]: r for r in daten["alle_routinen"]}
    assert zeilen["ohne-bot"]["bot"] is None
    assert zeilen["mit-bot"]["bot"] == "probe-bot"
    _schema(daten, nachgeholt)


def test_karte_gelesen_orca_zeile_routine_ohne_bot():
    """N2: KeyError im gelesenen Zweig; nicht Termin-Bewertung.

    Naechster Test wie N1; neu ist die gelesene Orca-Zeile ohne Bot-Zuordnung.
    """
    import cockpit_quellen

    echt = _plan()
    plan = dict(echt, wachen=[], routinen=[
        {"routine": "ohne-bot", "cron": "0 1 * * *"},
        {"routine": "mit-bot", "cron": "0 2 * * *", "bot": "probe-bot"}])
    karte = _karte([_orca_zeile(r["routine"]) for r in plan["routinen"]])
    daten, nachgeholt, _ = cockpit_quellen._routinen_karte(karte, plan)
    zeilen = {r["name"]: r for r in daten["alle_routinen"]}
    assert zeilen["ohne-bot"]["bot"] is None
    assert zeilen["ohne-bot"]["takt"] == "0 1 * * *"
    assert zeilen["mit-bot"]["bot"] == "probe-bot"
    _schema(daten, nachgeholt)


def test_echter_zeitplan_beide_zweige_ohne_ausnahme():
    """N3: echter Ticket-Zeitplan bricht; keine Zusage fuer kuenftige Plaene.

    Naechster Test: test_p_routinen_haenger_echter_kindprozess_mit_enkel
    in test_cockpit_pruefen.py prueft Prozessfehler, nicht beide Plan-Projektionen.
    """
    import cockpit_quellen

    plan = _plan()
    fixdienst = next(r for r in plan["routinen"] if r["routine"] == "fixdienst")
    # #5064: fixdienst hat jetzt einen Bot; optionale Bots pruefen N1/N2 synthetisch.
    assert fixdienst["bot"] == "ks-waechter"
    eintraege = {r["routine"]: r for r in plan["routinen"]}
    eintraege.update({r["wache"]: r for r in plan["wachen"]})
    for karte in (_karte(), _karte([_orca_zeile(name) for name in eintraege])):
        daten, nachgeholt, _ = cockpit_quellen._routinen_karte(karte, plan)
        zeilen = {r["name"]: r for r in daten["alle_routinen"]}
        assert set(zeilen) == set(eintraege)
        # #5064: beide Cockpit-Zweige muessen die neue Zuordnung durchreichen.
        assert zeilen["fixdienst"]["bot"] == "ks-waechter"
        for name, routine in eintraege.items():
            assert zeilen[name]["bot"] == routine.get("bot")
            assert zeilen[name]["takt"] == routine["cron"]
        _schema(daten, nachgeholt)


def test_sortierung_fixdienst_dateien_einzeln_papier():
    """N4: fehlende/doppelte/falsche Einzelzeile; keine kuenftigen Worker.

    Naechster Test: test_cli_pruefen_exit in test_ks_bau_sortierung_werkstatt.py
    prueft den Gesamtbestand, nicht das explizite Papier-Urteil samt Grund.
    """
    import ks_bau_sortierung

    _plan()  # Alle Proben lesen ausdruecklich den Ticket-Zeitplan.
    regeln = json.loads((ROOT / "config/ks_bau_sortierung.json").read_text(encoding="utf-8"))
    pfade = ["docs/worker/fixdienst.md", "docs/worker/fixdienst.task.xml"]
    for pfad in pfade:
        zeilen = [e for e in regeln["einzeln"] if e["pfad"] == pfad]
        assert len(zeilen) == 1, pfad
        assert zeilen[0]["seite"] == "papier"
        assert zeilen[0]["grund"].strip()
    befunde = ks_bau_sortierung.pruefen(
        pfade + [e["pfad"] for e in regeln["einzeln"]], regeln)
    assert not any(f"Datei ohne Einzelzuordnung: {p}" in befunde for p in pfade)


def test_routine_mit_bot_unveraendert():
    """N5: bestehender Bot/Cron geaendert; Gegenprobe, keine weiteren Grenzen.

    Naechster Test wie N1; neu: explizite Bewahrung der wackler-Zuordnung.
    """
    import cockpit_quellen

    plan = _plan()
    wackler = next(r for r in plan["routinen"] if r["routine"] == "wackler")
    plan = dict(plan, routinen=[wackler], wachen=[])
    for karte in (_karte(), _karte([_orca_zeile("wackler")])):
        daten, _, _ = cockpit_quellen._routinen_karte(karte, plan)
        zeile, = daten["alle_routinen"]
        assert zeile["bot"] == "ks-waechter"
        assert zeile["takt"] == wackler["cron"]
