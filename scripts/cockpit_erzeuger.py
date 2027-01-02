"""SYS-COCKPIT-01 W3 E2: isolierte, nur lesende Quellen in atomaren Datei-Hüllen.

Keine utils-Importe: auch ein hängender Bestandsimport bleibt im Quellprozess.
"""
import argparse
import errno
import hashlib
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack, contextmanager, nullcontext
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path

# Reine Standardbibliothek-Hilfe, ohne utils/WMI: auch taskkill bleibt unsichtbar.
from start_hilfe import verborgen_kwargs

# V2: 120 s, Plan §2 (BAUCH); beendet nur die betroffene Quelle.
ZEITGRENZE_S = 120
# W9-A: zwei 8-s-gh-Lesungen + 4 s Startreserve (BAUCH). Haengender
# Kindprozess blockiert sonst den Minutentakt; Fehler ersetzt alte Stellungen.
TAFEL_ZEITGRENZE_S = 20
# V3-E19, Plan §11.4 F7 (BAUCH): fünf Quellen zugleich; 21 Quellen, fünf Wellen, maximal 600 s.
PARALLEL = 5
# V9-R1 (Auftrag 3d, BAUCH): drei Wiederholungen, je 0,1 s nach
# PermissionError beim atomaren Ersetzen (Windows-Lesegriff von Glance).
# Höchstens 0,3 s Zusatzwartezeit; danach nur diese Quelle ausgefallen,
# Diagnose auf stderr/index.json, letzte Datei bleibt unbeschädigt.
ERSETZEN_WIEDERHOLUNGEN, ERSETZEN_PAUSE_S = 3, 0.1
# V7/V9: Produktion 8080, Probe über eigenen Schalter; keine Ablage-Umlenkung.
PORT = 8080
QUELLEN = ("wartende", "halte", "wiedervorlagen", "routinen", "tests_quarantaene",
           "tests_ci", "system", "leistung", "graph", "tickets", "vergessen", "modelle", "hooks_skripte", "herzschlag",
           "mutation_trend", "langfuse", "modell_hinweise", "limits", "realkosten", "leitstand", "review_bot")
# Folge-Quelle -> (Vorgänger, Schalter für dessen fertige Hülle). V2/V3 und W18: kein zweiter Abruf.
ABHAENGIG = {"vergessen": ("wiedervorlagen", "--wiedervorlagen-datei"),
             "leitstand": ("wartende", "--wartende-datei")}
ROOT = Path(__file__).resolve().parents[1]
ISO, TAG = "ISO", "TAG"
ZAHL = (float, int)
ARTEN = ("fehler", "kein_ergebnis", "fall", "bericht", "eingeschraenkt")
# E16 V26: 0,05 s wie pruefer_rotation._Schloss ausserhalb von Windows; wartet bis zur Freigabe,
# ohne dessen 5-s-Abbruch (der würde eine Laufzeile verlieren).
SPERR_PAUSE_S = 0.05
# E16 V26: alle 5 s Lebenszeichen auf stderr (BAUCH), niemals Abbruch.
SPERR_MELDUNG_S = 5.0


def nullable(schema):
    return (schema, type(None))


# W14 E8: Verlaufszeile des Mutations-Trends — Zeile in `ziele.eintraege` (ohne Ziel)
# und in der additiven flachen Liste `verlauf` (mit Ziel). Eine Schema-Quelle.
MUT_ZEILE = {"datum": ISO, "commit": str,
             "status": ("ok", "kein_bericht", "unlesbar", "budget_gesperrt", "job_ausgefallen"),
             "mutanten": nullable(int), "getoetet": nullable(int), "ueberlebt": nullable(int),
             "zeitueberschreitung": nullable(int), "fehler": nullable(int), "quote_text": str,
             "delta_text": str, "dauer_s": nullable(ZAHL)}
MUT_ZEILE_MIT_ZIEL = dict(MUT_ZEILE, ziel=str)


# E19b §11.13.4: additive Pflichtfelder; alte Hüllen fallen genau einen Takt aus.
MH_MODELL = {"modell": str, "kurz": str, "k": int, "n": int}
MH_SEITE = {**MH_MODELL, "prozent": ZAHL, "treffer": str}
MH_EXTREM = {"prozent": ZAHL, "modelle": [MH_MODELL]}

# §4: Pflichtfelder aller Quellen schon ab E2; Listen enthalten Element-Schemata.
# W13 E3: Zahlen nach Reset nullable; unlesbare Quelle ohne Zahlen/Listeninhalt.
LIMIT_STAND = {"prozent": nullable(ZAHL), "stand": nullable(ISO),
               "reset": nullable(ISO), "text": str, "pillen": [str]}
LIMIT_WOCHE = nullable({"max_prozent": ZAHL, "seit": nullable(ISO),
    "tage_vor_reset": nullable(ZAHL), "seit_text": nullable(str), "reset": ISO,
    "letzte_messung": ISO, "unvollstaendig": bool})
# W13 E4d: ausgeschriebene Vertraege fuer Muster-Generator und Pflichtfeldpruefung.
REAL_SUMME = {"claude_usd": nullable(ZAHL), 'claude_grund': str,
    'uebrige_usd': nullable(ZAHL), 'uebrige_grund': str,
    "claude_vorwoche_veraenderung": nullable(ZAHL), "claude_anteile": {str: ZAHL},
    "erfasst_usd": nullable(ZAHL), "summe_text": str, "pille": str,
    "ohne_preis_text": nullable(str), "ohne_menge_text": str, "vorwoche_summe_text": str}
REAL_VERHAELTNIS = {"status": str, "wert": nullable(ZAHL), "gruende": [str],
    "pillen": [str], "preis_eur": nullable(ZAHL), "gegenwert_eur": nullable(ZAHL),
    "text": str, "von": TAG, "bis": TAG}
# W13 E5b: Anzeige-Texte und Prozentbreiten werden in den Quellen gebaut.
RK_ZEILE = {'name': str, 'wert': str, 'breite': ZAHL, 'info': [str], 'pillen': [str]}
# W13 E6: gemeinsame Datenform der acht Detailseiten in Bereich 7.
DETAIL = {'zahlen': [{'titel': str, 'wert': str, 'info': [str], 'pillen': [str]}],
          'balken_titel': str, 'balken': [{'name': str, 'wert': str, 'breite': ZAHL}],
          'liste_titel': str, 'zaehler': str, 'hinweise': [str],
          'sortierungen': [{'wert': str, 'name': str, 'art': str, 'richtung': str}],
          'eintraege': [{'name': str, 'schluessel': str, 'neben': str, 'wert': str, 'token': str, 'anbieter': str, 'info': [str],
                         'pillen': [str], 'balken': [{'wort': str, 'breite': ZAHL}],
                         'sort_wert': str, 'sort_zweit': str, 'sort_name': str}]}
RK_KACHEL = {'text': str, 'grund': str, 'zeilen': [RK_ZEILE], 'pillen': [str],
             'fehlt': [str], 'datenalter': str, 'kennzeichnung': str, 'annahme': str,
             'kopf_zusatz': str, 'fenster': str, 'details': [str], 'detail': DETAIL}
# W13 E5c: fertig formatierte lf-zahlen-Vertraege aus realkosten.
REAL_KACHEL = {'text': str, 'kopf_zusatz': str, 'fehler': str,
    'nicht_lieferbar': bool, 'pille': str, 'datenalter': str, 'grund': str,
    'angeschlossen': bool, 'orca_alter_s': nullable(ZAHL), 'orca_veraltet': bool,
    'zeilen': [{'name': str, 'wert': str}]}
LS_TAG = {"d": TAG, "n": int, "nrs": [int]}
LS_WOCHE = {"von": TAG, "bis": TAG, "n": int}
# W18 E4: Abnahme-Seite je Initiative: None (keine Datei), {"fehler": …} oder der gelesene Inhalt.
LS_BLOCK = {"art": ("titel", "absatz", "punkt", "nummer", "tabellenzeile", "code", "zitat"),
            "teile": [{"art": ("text", "fett", "code"), "text": str}]}
LS_ABNAHME = {"kopf": str, "bereiche": [{"name": str, "text": str, "zeilen": [{
    "nr": int, "titel": str, "zustand": ("neu", "offen", "abgenommen", "geparkt"), "satz": str, "ziel": str,
    "zeit": ISO, "bilanz": nullable({"bloecke": [LS_BLOCK], "zeit": str, "url": str, "wort": str})}]}]}
LS_INITIATIVE = {"nr": int, "titel": str, "text": str, "rolle": ("Planer", "Manager", "Ticket"),
    "eltern": nullable(int), "bereich": nullable(str), "dringlichkeit": nullable(str),
    "fokus": {str: ("direkt", "rand")}, "angelegt": ISO, "geaendert": ISO, "blockiert_von": [int],
    "fertig": int, "gesamt": int, "geschlossen7": int, "abnahme": nullable(({"fehler": str}, LS_ABNAHME)),
    "unter": [{"nr": int, "titel": str, "zu": bool, "zu_am": nullable(TAG), "geparkt": bool, "laeuft": bool}],
    "wf": nullable(int), "wm": nullable(int), "tage7": [LS_TAG], "wochen9": [LS_WOCHE]}
RB_TEIL = {"lesbar": bool, "grund": str, "geprueft_um": ISO}
RB_LAGEN = ("liegt_bei_dir", "wartet", "freigegeben", "abgenommen", "art_offen", "zurueckgewiesen", "lag_bei_dir")
SCHEMATA = {
    # SYS-REVIEWBOT-01 B6 E1: jeder Teil mit eigenem Zustand; null statt 0/"aus" bei Fehler.
    "review_bot": {
        "schalter": {**RB_TEIL, "stand": nullable(("an", "aus")), "seit": nullable(ISO)},
        "zuletzt": {**RB_TEIL, "zeit": nullable(ISO), "schritt": nullable(str), "antrag_id": nullable(str)},
        "github": {**RB_TEIL, "tickets": nullable(int)},
        "entscheide": {
            **RB_TEIL, "fenster_tage": int, "nicht_lesbar": nullable(int), "aeltere": nullable(int),
            "zahlen": nullable({
                "liegt_bei_dir": int, "freigegeben": int, "abgenommen": int, "art_offen": int,
                "zurueckgewiesen": int, "lag_bei_dir": int, "wartet": nullable(int)}),
            "eintraege": [{
                "antrag_id": str, "ticket": int, "ticket_offen": nullable(bool),
                "art": nullable(("zielkarte", "admin")), "gegenstand": nullable(str),
                "lage": RB_LAGEN, "wort": str, "zeit": ISO, "url": str}]}},
    # W18 E1: `wartet` null = unbekannt (Grund in `wartet_grund`), nie 0.
    "leitstand": {"stand_tag": TAG, "offen_gesamt": int,
        "datei": {"fehler": nullable(str), "hinweise": [str]},
        "schwerpunkte": [{"name": str, "gewicht": ZAHL}], "initiativen": [LS_INITIATIVE],
        "nicht_eingeordnet": [{"nr": int, "titel": str}],
        "wartet": nullable({"anzahl": int, "frage": int, "marke": int, "aussen_frage": int,
                            "aussen_marke": int, "alle": {str: ("frage", "marke")}}),
        "wartet_grund": nullable(str), "ausserhalb": {"tage7": [LS_TAG], "wochen9": [LS_WOCHE]},
        "ohne_nummer": {"tage7": int, "wochen9": int}, "hinweise": [str]},
    "realkosten": {
        'kacheln': {'rk_zahlt': RK_KACHEL, 'rk_bringt': RK_KACHEL,
            'ke_woche': {**REAL_KACHEL, 'detail': DETAIL, 'sieben_tage': nullable(ZAHL), 'kopfsatz': str,
                'verlauf': {'fehler': str, 'punkte': [{'tag': TAG, 'wert': ZAHL}], 'beschriftung': str},
                'fenster_tage': [{'name': str, 'wert': str, 'fenster_anteil': ZAHL}]},
            'ke_modelle': {**REAL_KACHEL, 'detail': DETAIL, 'segmente': [{'name': str, 'wert': ZAHL,
                'anteil': ZAHL, 'versatz': ZAHL}], 'fenster_modelle': [{'name': str, 'wert': str}]},
            'lf0': {**REAL_KACHEL, 'heute': nullable(ZAHL), 'sieben_tage': nullable(ZAHL)}},

        "preisliste": {"lesbar": bool, "hinweis": str, "kosten": nullable({
            "kennzeichnung": str, "anbieter": {str: {"abo_eur": nullable(ZAHL),
                "aufladungen_eur": ZAHL, "bekannt_eur": ZAHL, "text": str, "pillen": [str], "hinweise": [str]}},
            "bekannt_eur": nullable(ZAHL), "bekannt_text": str, "belastbar": bool,
            "status_text": str, "gruende": [str]}), "kurs": nullable(ZAHL),
            "kursdatum": nullable(TAG), "stand": nullable(ISO),
            "posten": [{"anbieter": str, "art": str, "name": str, "betrag": nullable(ZAHL),
                        "ab": nullable(TAG), "bis": nullable(TAG)}]},
        "claude": {"lesbar": bool, "hinweis": str, "stand": nullable(ISO), "veraltet": str,
            "letzter_voller_tag": nullable(TAG), "heute_usd": nullable(ZAHL),
            "text": nullable(str), "fehlende_tage": [TAG], "modelle_ohne_preis": [str],
            "pillen": [str]},
        "uebrige": {"lesbar": bool, "hinweis": str, "verbrauch_stand": nullable(ISO), "stand": nullable({str: {
            "quelle": str, "abruf_datum": TAG, "art": str}}),
            "modelle_ohne_preis": [str], "pillen": [str], "unbekannte_token_arten": [str]},
        "indiz": {"lesbar": bool, "hinweis": str, "stand": nullable(ISO),
            "auffaellige_tage": [TAG], "fehlende_orca_tage": [TAG], 'unbekannte_wege': [str]},
        "verhaeltnisse": {str: REAL_VERHAELTNIS},
        "annahme": nullable({"gegenwert_eur": nullable(ZAHL), "preis_eur": nullable(ZAHL), "text": str}),
        "woche": {**REAL_SUMME, "von": TAG, "bis": TAG, "claude_vorwoche_usd": nullable(ZAHL),
            "reihe": [{"tag": TAG, "claude_usd": nullable(ZAHL),
                "uebrige_usd": nullable(ZAHL), "ohne_preis": bool, 'claude_grund': str, 'uebrige_grund': str}],
            "heute": {**REAL_SUMME, "tag": TAG, "text": str}},
        "modelle": {str: {"usd": nullable(ZAHL), "anbieter": str, "grund": str, "anteil": nullable(ZAHL),
                          "tokens": nullable(ZAHL)}}},
    "limits": {'kachel': {**RK_KACHEL, 'konten': [{**RK_ZEILE, 'alt': bool, 'letzte': str, 'letzte_breite': ZAHL}], 'schwelle': ZAHL,
        'tatsache': {'text': str, 'zeilen': [RK_ZEILE], 'detail_zeilen': [RK_ZEILE], 'pillen': [str]}},
        "lesbar": bool, "hinweis": str, "nicht_zugeordnet": nullable(int),
        "entfernte_konten": nullable(int),
        "konten": [{"konto": str, **LIMIT_STAND}],
        "anbieter": [{"anbieter": str, "fenster": str, **LIMIT_STAND}],
        "tatsache": nullable({"konten": {str: {"letzte_woche": LIMIT_WOCHE,
            "laufende_woche": LIMIT_WOCHE}}, "ausgeschoepft": int, "gesamt": int,
            "unbekannt": [str], "wochen": int, "pillen": [str], "text": str})},
    "wartende": {"anzahl": int, "aelteste_tage": nullable(int), "eintraege": [{
        "nr": int, "titel": str, "kurz_text": nullable(str), "kurz_aktuell": nullable(bool),
        "frage": str, "stand_notiz": nullable(str), "marken": [str],
        "zuletzt_aktiv": nullable(ISO), "alter_tage": nullable(int), "url": str}]},
    "tafel": {"stellungen": [{"schluessel": str, "stellung": ("an", "semi", "aus"),
        "herkunft": ("Tafel", "Grundstellung"), "bezeichnung": str}], "fest_an": [str]},
    "halte": {"offen_gesamt": int, "handgriffe": [{"nr": int, "text": str, "befehl": str,
        "warum_nur_hans": str, "alter_tage": nullable(int), "url": str,
        "ticket_offen": nullable(bool), "ticket_titel": nullable(str),
        "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}], "protokolle": [{
        "nr": int, "halt": str, "stellung": str, "alter_tage": nullable(int), "frage": str,
        "wahl": str, "rueckholweg": str, "url": str, "ticket_offen": nullable(bool),
        "ticket_titel": nullable(str), "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}],
        # W14 E3: Pflichtfeld; alte Hülle wird beim nächsten Sammlertakt ersetzt.
        "gruppen": {key: [{"nr": int, "titel": nullable(str), "anzahl": int,
            "aeltestes_alter": nullable(int), "pos": int, "eintraege": [int]}]
            for key in ("handgriffe", "protokolle")},
        "offen_tickets": {"handgriffe": int, "protokolle": int},
        "geschlossen_tickets": {"handgriffe": int, "protokolle": int},
        "kurzliste": [{"nr": int, "art": str, "kurztext": str, "url": str,
                       "alter_tage": nullable(int), "ticket_offen": nullable(bool),
                       "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}],
        "weitere": int, "ticketzustand_fehler": nullable(str), "nicht_lesbar": [str],
        "sicht": {
            "handgriffe": {"unbekannt": int, "anzeige": int, "kurz": [{
                "nr": int, "url": str, "text": str, "warum_nur_hans": str, "befehl": str,
                "alter_tage": nullable(int), "ticket_offen": nullable(bool),
                "ticket_titel": nullable(str), "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}]},
            "protokolle": {"unbekannt": int, "anzeige": int, "kurz": [{
                "nr": int, "url": str, "halt": str, "halt_wort": str, "halt_tipp": str,
                "stellung": str, "stellung_wort": str, "alter_tage": nullable(int),
                "frage": str, "wahl": str, "rueckholweg": str, "ticket_offen": nullable(bool),
                "ticket_titel": nullable(str), "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}]},
            "halt_zeilen": [{"halt": str, "wort": str, "tipp": str, "anzahl": int}],
            "alter_stufen": [{"name": str, "von": int, "bis": nullable(int), "anzahl": int}],
            "zeilen": {"anzeige": int, "alter_unbekannt": int, "aelteste_tage": nullable(int)}}},
    "wiedervorlagen": {"stichtag": TAG, "faellig": int, "gesamt": int,
        "laengste_ueberfaelligkeit_tage": nullable(int),
        "nach_quelle": {"bauplan": int, "ticket": int, "register": int}, "messweg_fehlt": int,
        "parks_nach_quelle": {str: int}, "quellen_gelesen": int, "nach_art": {str: int},
        "eintraege": [{"quelle": str, "id": str, "review": TAG, "tage_ueber": int, "ausloeser": str,
                       "datei": str, "zeile": nullable(int)}]},
    "routinen": {"gesamt_ampel": ("rot", "gelb", "gruen"), "anzahl_routinen": int,
        "handlungsbedarf": [{"art": ARTEN, "text": str}], "ausgeblieben": [str],
        "verspaetet_offen": [str], "nachgeholt": [str],
        "orca_erreichbar": nullable(bool), "orca_grund": nullable(str),
        "alle_routinen": [{"id": str, "welt": ("orca", "windows", "github", "dienst", "claude-desktop", "karte"),
            "name": str, "takt": nullable(str), "bot": nullable(str), "zustand": str,
            "ergebnis": nullable(("gelungen", "gescheitert", "unbekannt")),
            "naechster_lauf": nullable(ISO), "letzter_lauf": nullable(ISO),
            "dauer_ms": nullable(int), "grund": nullable(str), "ticket": nullable(str),
            "kosten_usd_7d": nullable(ZAHL)}],
        "nachholen_7d": nullable({"puenktlich": int, "nachgeholt": int,
            "uebersprungen": int, "fehlgeschlagen": int, "nicht_messbar": int}), "drift": [str],
        "laeuft": [str], "routinen": [{"routine": str, "status": str,
        "letzter_lauf": nullable(str), "art": nullable(str), "exit": nullable(int), "eingeschraenkt": bool}],
        "faelle": [{"routine": str, "text": str, "seit": str}]},
    "tests_quarantaene": {"liste_geaendert": nullable(ISO), "datei_zeilen": [{"pfad": str,
        "grund": str, "wieder_rein_wenn": str}], "test_zeilen": [{"pfad": str, "test": str,
        "grund": str, "wieder_rein_wenn": str, "zustaendig": str, "bis": TAG}]},
    "tests_ci": {"zaehlung": {"success": int, "failure": int, "skipped": int, "sonstige": int},
        "laeufe": [{"zeit": ISO, "ergebnis": str, "titel": str, "url": str}],
        "letzter_aussagekraeftiger": nullable({"zeit": ISO, "ergebnis": str, "titel": str, "url": str})},
    # W12 E1: 14 volle UTC-Tage, Zahlen roh fuer spaetere Darstellung E3.
    "system": {"cpu_je_tag_14d": {'fehler': str, 'punkte': [{'tag': TAG, 'wert': ZAHL}]},
        "cpu_prozent": nullable(ZAHL), "zeit_ueber_90_24h_prozent": nullable(ZAHL),
        "cpu_ohne_zuordnung_prozent": nullable(ZAHL), "zeit_ueber_90_7t_prozent": nullable(ZAHL),
        "freier_ram_gb": nullable(ZAHL), "wartende_starts": nullable(ZAHL), "prometheus_serien": nullable(ZAHL),
        "laufwerke": [{"laufwerk": str, "frei_gb": ZAHL}],
        "prometheus_jobs": [{"job": str, "lage": str, "intervall": str, "scrape_s": ZAHL, "info": str}],
        "speicher_commit_prozent": nullable(ZAHL), "ruhe_cpu_24h_prozent": nullable(ZAHL),
        "top_cpu": [{"gruppe": str, "kerne": ZAHL}], "top_ram": [{"gruppe": str, "gb": ZAHL}],
        "dienste": [{"name": str, "lage": ("oben", "unten", "unbekannt"), "info": str}]},
    "leistung": {"wartende_starts": nullable(int), "aeltester_wartender_s": nullable(ZAHL),
        "stelle": nullable(str), "testlaeufe_aktiv": nullable(int), "freier_ram_gb": nullable(ZAHL),
        "ziele": [{"dienst": str, "oben": bool}], "tor": {"liefert": bool, "hinweis": str}},
    "graph": {"worktrees": int, "quittungen": int, "laeufe": [{"welle": str, "quittungen": int,
        "juengster_start": ISO, "stand": ("laeuft", "wartet_am_halt", "fehler", "beendet", "ohne_ende_ungeprueft"),
        "text": str, "ticket": nullable(int)}]},
    "tickets": {"offen": int, "wartend": int, "laeuft": int, "geparkt": int, "zuletzt": [{
        "nr": int, "titel": str, "kurz_text": nullable(str), "kurz_aktuell": nullable(bool),
        "marken": [str], "zuletzt_aktiv": ISO, "url": str, "text": str,
        "kommentare": [{"id": str, "zeit": ISO, "autor": str, "text": str}]}], "marken_zaehlung": {str: int}},
    "vergessen": {"worker_vorschlaege": nullable(int), "faellige_wiedervorlagen": nullable(int),
        "geparkte_tickets": int, "aufraeum_faelle": nullable(int), "alte_handgriffe": nullable(int),
        "ideen_offen": nullable(int), "hinweise": [str], "aelteste_idee_tage": nullable(int),
        "ideen": [{"nr": int, "titel": str, "kurz_text": nullable(str), "kurz_aktuell": nullable(bool),
                   "angelegt": ISO, "alter_tage": int, "url": str}]},
    "modelle": {"basismodelle": int, "abrufnamen": int, "mit_freigabe": int, "bauer_kandidaten": int,
        "pruefer_kandidaten": int, "matrix": [{"modell": str, "hersteller": str, "staerke": str, "rollen": [str]}],
        "je_programm": {str: int}, "je_zugang": {str: int}},
    "hooks_skripte": {"hook_eintraege": int, "huellen": int, "hooks": [{"ereignis": str,
        "ausloeser": str, "huelle": str, "zweck": str,
        "kurz_text": nullable(str), "kurz_aktuell": nullable(bool)}], "skripte_gesamt": int,
        "python_dateien": int, "hook_dateien": int, "eintraege_gesamt": int,
        "skripte": [{"name": str, "zweck": str}]},
    "herzschlag": {
        "dauer": {"status": ("online", "veraltet", "fehlt", "unlesbar"), "alter_s": nullable(ZAHL),
                  "pid": nullable(int), "letzter_kommentar_id": nullable(int)},
        "empfang": nullable({"geprueft": int, "angekommen": int, "gelesen": int,
            "nicht_zugestellt_im_postfach": [{"ticket": str, "kommentar_id": str}],
            "offen_jung": int, "ungelesen": int, "nicht_im_postfach": int, "an_lauf_adressiert": int,
            "nicht_pruefbar": {"anzahl": int, "grund": nullable(str)},
            "nicht_zugestellt": {"anzahl": int, "arten": {str: int}, "juengstes_ticket": nullable(str)},
            "ohne_sitzung_3h": int}),
        "protokoll": {"vorhanden": bool, "pfad": str, "zeilen": nullable(int), "unlesbar": nullable(int),
            "endzeile_unvollstaendig_seit_s": nullable(ZAHL), "letzter_eintrag": nullable(ISO),
            "letzte_zustellung": nullable({"zeit": ISO, "ticket": str, "verzug_s": nullable(ZAHL)}),
            "zaehlung_24h": nullable({"gesendet": int, "eigen": int, "gefiltert": int, "keine_sitzung": int,
                "unzugestellt": int, "fehler": int, "abgelegt": int, "sonstige": int}), "verspaetet_24h": nullable(int)}},
    "mutation_trend": {"artefakt": {"lauf": int, "id": int, "erstellt": ISO, "laeuft_ab": nullable(ISO)},
        "zeilen_gesamt": int, "juengste_zeile": nullable(ISO), "ziele": [{"ziel": str, "im_fenster": int,
        "aelter": int, "eintraege": [MUT_ZEILE]}]},
    # W9 G: zahlen/kacheln sind optional (ohne Zugang kein Netz/kein Block),
    # bei Vorhandensein in schema_pruefen strikt als Daten ODER Fehler geprueft.
    "langfuse": {"angeschlossen": bool, "hinweis": str, "datenstand": nullable(ISO),
        "alter_s": nullable(ZAHL), "veraltet": bool},
    "modell_hinweise": {"lauf_um": ISO, "stand": TAG, "von": TAG, "bis": TAG,
        "min_faelle": int, "anzahl": int, "hinweise": [{
            "richtung": ("faellt_ab", "ragt_heraus"), "modell": str, "rolle": str,
            "aufgabenart": str, "k": int, "n": int, "treffer": str,
            "gegen": [{"modell": str, "treffer": str, "n": int}]}],
        "anzahl_paare": int, "paare": [{"rolle": str, "rolle_wort": str, "aufgabenart": str,
            "staerker": MH_SEITE, "schwaecher": MH_SEITE, "satz": str}],
        "anzahl_modelle": int, "gruppen": [{"rolle": str, "rolle_wort": str, "aufgabenart": str,
            "anzahl_paare": int, "modelle": [{"modell": str, "kurz": str, "k": int, "n": int,
                "von": ZAHL, "bis": ZAHL, "prozent": ZAHL,
                "farbe": ("staerker", "schwaecher", "je_paar", "ohne"), "zu_wenig": bool,
                "stark_in": int, "schwach_in": int, "tipp": str}]}],
        "kennzahlen": {"rollen": int, "spanne_von": ZAHL, "spanne_bis": ZAHL,
            "achse_ab": int, "achse_ab_detail": int, "zu_wenig": int}},
    "test": {"anzahl": int},
}


def pruefe(wert, schema, ort="daten"):
    """Strikte Typen (bool ist keine Zahl), endliche Zahlen, zonierte ISO-Zeiten."""
    if isinstance(schema, tuple):
        for variante in schema:
            try:
                pruefe(wert, variante, ort)
                return
            except ValueError:
                continue
        raise ValueError(f"{ort}: kein erlaubter Wert/Typ")
    if isinstance(schema, dict):
        if type(wert) is not dict:
            raise ValueError(f"{ort}: Objekt erwartet")
        if str in schema:
            for k, v in wert.items():
                pruefe(k, str, ort)
                pruefe(v, schema[str], f"{ort}.{k}")
        else:
            for k, s in schema.items():
                if k not in wert:
                    raise ValueError(f"{ort}.{k}: Pflichtfeld fehlt")
                pruefe(wert[k], s, f"{ort}.{k}")
    elif isinstance(schema, list):
        if type(wert) is not list:
            raise ValueError(f"{ort}: Liste erwartet")
        for i, v in enumerate(wert):
            pruefe(v, schema[0], f"{ort}[{i}]")
    elif schema == ISO:
        if not isinstance(wert, str):
            raise ValueError(f"{ort}: ISO-Text erwartet")
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        if zeit.utcoffset() is None:
            raise ValueError(f"{ort}: Zeitzone fehlt")
    elif schema == TAG:
        if not isinstance(wert, str) or date.fromisoformat(wert).isoformat() != wert:
            raise ValueError(f"{ort}: Datum erwartet")
    elif isinstance(schema, type):
        if type(wert) is not schema:
            raise ValueError(f"{ort}: {schema.__name__} erwartet")
        if schema in (float, int) and not math.isfinite(wert):
            raise ValueError(f"{ort}: Zahl nicht endlich")
    elif wert != schema:
        raise ValueError(f"{ort}: {schema!r} erwartet")


def verlauf_pruefen(reihe, ort):
    """W12 E1: Fehler und leere Messreihe sind verschieden; keine Ersatznullen."""
    try:
        pruefe(reihe, {'fehler': str, 'punkte': [{'tag': TAG, 'wert': ZAHL}]}, ort)
        if reihe['fehler'] and reihe['punkte']:
            raise ValueError('Fehler mit Messpunkten')
        tage = [p['tag'] for p in reihe['punkte']]
        if tage != sorted(set(tage)):
            raise ValueError('Tage doppelt oder unsortiert')
    except ValueError as exc:
        raise ValueError(ort + ': ' + str(exc)) from exc


def schema_pruefen(quelle, daten):
    if quelle == "tests_quarantaene" and "defekte_anzahl" in daten:
        pruefe(daten, {"defekte_anzahl": int, "defekte_zeilen": [int], "hinweise": [str]})
        if daten["defekte_anzahl"] != len(daten["defekte_zeilen"]) or len(daten["hinweise"]) != daten["defekte_anzahl"]:
            raise ValueError("Quarantäne: widersprüchliche Defekt-Hinweise")
        if daten["defekte_anzahl"] and not (daten["datei_zeilen"] or daten["test_zeilen"]):
            raise ValueError("Quarantäne: keine lesbare Zeile; " + "; ".join(daten["hinweise"]))
    pruefe(daten, SCHEMATA[quelle])
    if quelle == 'realkosten':
        if 'konten_orca' in daten:
            pruefe(daten['konten_orca'], nullable(int), 'realkosten.konten_orca')
            if daten['konten_orca'] is not None and daten['konten_orca'] < 0:
                raise ValueError('realkosten.konten_orca: negative Kontenzahl')
        # E8b-6: additiv wie gruppen; alte Ausgaben bleiben gueltig.
        for feld, schema in (('cache_fehlt', {str: int}), ('aufschlag_offen_usd', {str: ZAHL}),
                             ('aufschlag_unbekannt', {str: int}), ('token_arten_tage', {str: [str]})):
            if feld in daten['uebrige']:
                pruefe(daten['uebrige'][feld], schema, 'realkosten.uebrige.' + feld)
        def hat_zahl(wert):
            if type(wert) in (int, float):
                return True
            if isinstance(wert, dict):
                return any(hat_zahl(v) for v in wert.values())
            if isinstance(wert, list):
                return any(hat_zahl(v) for v in wert)
            return False
        for name in ('preisliste', 'claude', 'uebrige', 'indiz'):
            teil = daten[name]
            pruefe(teil, {'lesbar': bool, 'hinweis': str}, 'realkosten.' + name)
            if not teil['lesbar'] and (not teil['hinweis'].strip() or hat_zahl(teil)):
                raise ValueError('realkosten.' + name + ': unlesbar braucht Hinweis ohne Zahl')
        if not daten['preisliste']['lesbar'] and (daten['verhaeltnisse'] or daten['annahme'] is not None):
            raise ValueError('realkosten: ohne Preisliste kein Verhaeltnis')
    if quelle == 'graph':
        # W14 E8: feste Lauf-Kennung additiv; alte Hüllen ohne `lauf_id` bleiben gültig.
        for i, lauf in enumerate(daten['laeufe']):
            if 'lauf_id' in lauf:
                pruefe(lauf['lauf_id'], str, f'graph.laeufe.{i}.lauf_id')
    if quelle == 'mutation_trend':
        # W14 E8: flache Verlaufsliste und Gruppen additiv; alte Hüllen bleiben gültig.
        if 'verlauf' in daten:
            pruefe(daten['verlauf'], [MUT_ZEILE_MIT_ZIEL], 'mutation_trend.verlauf')
        if 'gruppen' in daten:
            pruefe(daten['gruppen'], {'verlauf': [{'nr': str, 'titel': str, 'anzahl': int,
                                                   'pos': int, 'eintraege': [int]}]}, 'mutation_trend.gruppen')
    if quelle == 'routinen':
        # W14 E7: additive Felder; alte Hüllen bleiben gültig, neue Werte strikt.
        if 'faelle_gleich' in daten:
            pruefe(daten['faelle_gleich'], nullable(bool), 'routinen.faelle_gleich')
        if 'gruppen' in daten:
            pruefe(daten['gruppen'], {'faelle': [{'nr': str, 'titel': str, 'anzahl': int,
                                                 'pos': int, 'eintraege': [int]}]}, 'routinen.gruppen')
    if quelle == 'limits':
        zahlen = ('tatsache', 'nicht_zugeordnet', 'entfernte_konten')
        if daten['lesbar']:
            if any(daten[feld] is None for feld in zahlen):
                raise ValueError('limits: lesbare Quelle braucht Zahlen')
        elif (daten['konten'] or daten['anbieter'] or not daten['hinweis'].strip()
              or any(daten[feld] is not None for feld in zahlen)):
            raise ValueError('limits: unlesbare Quelle braucht Hinweis ohne Zahlen oder Listen')
    if quelle == 'system':
        verlauf_pruefen(daten['cpu_je_tag_14d'], 'system.cpu_je_tag_14d.verlauf')
    if quelle == 'langfuse' and 'zahlen' in daten:
        pruefe(daten['zahlen'], dict, 'langfuse.zahlen')
        for name, block in daten['zahlen'].items():
            ort = 'langfuse.zahlen.' + name
            pruefe(block, dict, ort)
            if ('fehler' in block) == ('daten' in block):
                raise ValueError(ort + ': genau Daten oder Fehler erwartet')
            if 'fehler' in block:
                pruefe(block, {'fehler': str}, ort)
                if not block['fehler']:
                    raise ValueError(ort + ': leerer Fehler')
            else:
                pruefe(block, {'daten': [dict]}, ort)
        pruefe(daten['kacheln'], dict, 'langfuse.kacheln')
        for name, k in daten['kacheln'].items():
            pruefe(k, {'text': str, 'fehler': str, 'nicht_lieferbar': bool, 'zeilen': [dict]},
                   'langfuse.kacheln.' + name)
            if 'detail' in k:
                pruefe(k['detail'], DETAIL, 'langfuse.kacheln.' + name + '.detail')
            if name in ('ke_woche', 'ke_merge', 'lf3'):
                pruefe(k, {'verlauf': dict}, 'langfuse.kacheln.' + name)
                verlauf_pruefen(k['verlauf'], 'langfuse.kacheln.' + name + '.verlauf')
    if quelle == "tickets" and "kommentare_eingeschraenkt" in daten:
        pruefe(daten["kommentare_eingeschraenkt"], bool)
        if daten["kommentare_eingeschraenkt"]:
            for ticket in daten["zuletzt"]:
                if {"wartet-auf-hans", "halte-offen", "laeuft"}.intersection(ticket["marken"]):
                    continue  # E8: aktive Tickets behalten ihre Kommentare.
                if not ticket.get("kommentare_hinweis") or ticket["kommentare"]:
                    raise ValueError("E8: ausgelassene Kommentare brauchen sichtbaren Hinweis")
    if quelle == "modell_hinweise":
        if daten["anzahl"] != len(daten["hinweise"]) or daten["von"] > daten["bis"]:
            raise ValueError("modell_hinweise: Anzahl oder Fenster widersprüchlich")
        for h in daten["hinweise"]:
            if h["k"] > h["n"] or h["n"] < daten["min_faelle"] or not h["gegen"]:
                raise ValueError("modell_hinweise: unglaubwürdige Hinweis-Zeile")
        paare, gruppen = daten["paare"], daten["gruppen"]
        if (daten["anzahl_paare"] != len(paare)
                or (daten["hinweise"] and not paare)
                or daten['anzahl_modelle'] != sum(len(g['modelle']) for g in gruppen)
                or sum(r["anzahl_paare"] for r in gruppen) != len(paare)):
            raise ValueError("modell_hinweise: widersprüchliche Paar-/Rollenzahl")
        from fractions import Fraction

        zellen, schluessel = {}, set()
        for p in paare:
            s, w = p["staerker"], p["schwaecher"]
            key = p["rolle"], p["aufgabenart"], s["modell"], w["modell"]
            if key in schluessel or not p["satz"].strip():
                raise ValueError("modell_hinweise: doppeltes oder leeres Paar")
            schluessel.add(key)
            if any(m["n"] < daten["min_faelle"] or m["n"] <= 0 or not 0 <= m["k"] <= m["n"] for m in (s, w)):
                raise ValueError("modell_hinweise: unglaubwürdige Paar-Zeile")
            if s["k"] * w["n"] <= w["k"] * s["n"]:
                raise ValueError("modell_hinweise: stärker muss strikt größere Quote haben")
            z = zellen.setdefault((p["rolle"], p["aufgabenart"]), {"paare": 0, "modelle": {}})
            z["paare"] += 1
            for m in (s, w):
                zahl = m["k"], m["n"]
                if m["modell"] in z["modelle"] and z["modelle"][m["modell"]] != zahl:
                    raise ValueError("modell_hinweise: widersprüchliche Modellzahlen")
                z["modelle"][m["modell"]] = zahl
        for h in daten["hinweise"]:
            z = zellen.get((h["rolle"], h["aufgabenart"]))
            if z is None or z["modelle"].get(h["modell"]) != (h["k"], h["n"]):
                raise ValueError("modell_hinweise: Paarzahlen widersprechen dem Hinweis")
        gesehen, alle = set(), []
        for g in gruppen:
            key = g['rolle'], g['aufgabenart']
            if key in gesehen:
                raise ValueError('modell_hinweise: doppelte Gruppe')
            gesehen.add(key)
            ps = [p for p in paare if (p['rolle'], p['aufgabenart']) == key]
            if g['anzahl_paare'] != len(ps):
                raise ValueError('modell_hinweise: Paarzahl der Gruppe widersprüchlich')
            namen = set()
            for m in g['modelle']:
                if m['modell'] in namen or m['n'] <= 0 or not 0 <= m['k'] <= m['n']:
                    raise ValueError('modell_hinweise: doppelte oder unglaubwürdige Modellzeile')
                namen.add(m['modell'])
                q = m['k'] / m['n']
                if not 0 <= m['von'] <= q <= m['bis'] <= 1:
                    raise ValueError('modell_hinweise: Bereich widerspricht Quote')
                wenig = m['n'] < daten['min_faelle']
                s = sum(p['staerker']['modell'] == m['modell'] for p in ps)
                w = sum(p['schwaecher']['modell'] == m['modell'] for p in ps)
                farbe = 'ohne' if wenig or not (s or w) else (
                    'je_paar' if s and w else 'staerker' if s else 'schwaecher')
                if (m['zu_wenig'] != wenig or m['farbe'] != farbe
                        or (m['stark_in'], m['schwach_in']) != (s, w)
                        or m['prozent'] != round(m['k'] / m['n'] * 100, 1) or not m['tipp'].strip()):
                    raise ValueError('modell_hinweise: widersprüchliche Modell-Darstellung')
                z = zellen.get(key, {'modelle': {}})['modelle']
                if m['modell'] in z and z[m['modell']] != (m['k'], m['n']):
                    raise ValueError('modell_hinweise: Gruppe widerspricht Paar')
                alle.append(m)
            if not set(zellen.get(key, {'modelle': {}})['modelle']) <= namen:
                raise ValueError('modell_hinweise: Paar-Modell fehlt in Gruppe')
            if g['modelle'] != sorted(g['modelle'], key=lambda m: (-Fraction(m['k'], m['n']), m['modell'])):
                raise ValueError('modell_hinweise: Modell-Reihenfolge widersprüchlich')
        if not set(zellen) <= gesehen:
            raise ValueError('modell_hinweise: Gruppe fehlt')
        gezeigt = [m for m in alle if not m['zu_wenig']]

        def achse(ms):
            q = min((Fraction(m['k'] * 100, m['n']) for m in ms), default=Fraction(0))
            return max(0, min(90, 10 * math.ceil(q / 10) - 10))

        erwartet = {'rollen': sum(any(not m['zu_wenig'] for m in g['modelle']) for g in gruppen),
            'spanne_von': min((m['prozent'] for m in gezeigt), default=0),
            'spanne_bis': max((m['prozent'] for m in gezeigt), default=0),
            'achse_ab': achse(gezeigt), 'achse_ab_detail': achse(alle),
            'zu_wenig': len(alle) - len(gezeigt)}
        if daten['kennzahlen'] != erwartet:
            raise ValueError('modell_hinweise: Kennzahlen oder Achse widersprüchlich')
    if quelle == "mutation_trend":
        from mutation_trend import FENSTER  # nicht neu getippt (Audit R1)
        gezeigt = sum(z["im_fenster"] + z["aelter"] for z in daten["ziele"])
        if daten["zeilen_gesamt"] != gezeigt or any(z["im_fenster"] != len(z["eintraege"]) for z in daten["ziele"]):
            raise ValueError("mutation_trend: Zeilenzahlen widersprechen sich")
        if any(z["im_fenster"] > FENSTER for z in daten["ziele"]):
            raise ValueError("mutation_trend: im_fenster größer als das Fenster")
        datums = [e["datum"] for z in daten["ziele"] for e in z["eintraege"]]
        if (daten["juengste_zeile"] is None) != (daten["zeilen_gesamt"] == 0) or (
                datums and daten["juengste_zeile"] != max(datums)):
            raise ValueError("mutation_trend: juengste_zeile passt nicht zu den Zeilen")
        for z in daten["ziele"]:
            for e in z["eintraege"]:
                if e["status"] != "ok" and (e["quote_text"] != "–" or any(
                        e[k] is not None for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler"))):
                    raise ValueError("mutation_trend: status != ok mit Zahlen")
    if quelle == 'tafel':
        from cockpit_quellen import tafel_konstanten
        k = tafel_konstanten()
        if [r['schluessel'] for r in daten['stellungen']] != list(k['SCHLUESSEL']):
            raise ValueError('tafel: Schalter fehlen, doppelt oder falsche Reihenfolge')
        if daten['fest_an'] != list(k['FESTE_SCHLUESSEL']):
            raise ValueError('tafel: feste Halte weichen vom Bestand ab')
    if quelle == "halte":
        # W14 E5: additive Wortfelder sind bei alten Hüllen optional;
        # vorhandene Felder werden dennoch streng als Text validiert.
        for i, zeile in enumerate(daten['protokolle']):
            for feld in ('halt_wort', 'halt_tipp', 'stellung_wort'):
                if feld in zeile:
                    pruefe(zeile[feld], str, f'halte.protokolle[{i}].{feld}')
        if daten["nicht_lesbar"] or len(daten["handgriffe"]) + len(daten["protokolle"]) != daten["offen_gesamt"]:
            raise ValueError("halte: unlesbare Zeilen oder Teilzahlen != offen_gesamt")
        from cockpit_quellen import ALTER_STUFEN
        sicht = daten['sicht']
        for key in ('handgriffe', 'protokolle'):
            s = sicht[key]
            offen, zu = daten['offen_tickets'][key], daten['geschlossen_tickets'][key]
            if (min(offen, zu, s['unbekannt'], s['anzeige']) < 0
                    or offen + s['unbekannt'] + zu != len(daten[key])
                    or s['anzeige'] != offen + s['unbekannt']):
                raise ValueError('halte: widersprüchliche Sicht-Zählung ' + key)
            kurz = s['kurz']
            def rang(r, key=key):
                alter = r['alter_tage']
                return (alter is None, 0 if alter is None else (
                    -alter if key == 'handgriffe' else alter), r['nr'])
            if (len(kurz) > 5 or any(r['ticket_offen'] is False for r in kurz)
                    or kurz != sorted(kurz, key=rang)):
                raise ValueError('halte: ungültige Sicht-Kurzliste ' + key)
        if sum(r['anzahl'] for r in sicht['halt_zeilen']) != sicht['protokolle']['anzeige']:
            raise ValueError('halte: Halt-Summe widerspricht Anzeige')
        stufen, zeilen = sicht['alter_stufen'], sicht['zeilen']
        if ([(r['name'], r['von'], r['bis']) for r in stufen] != list(ALTER_STUFEN)
                or sum(r['anzahl'] for r in stufen) + zeilen['alter_unbekannt'] != zeilen['anzeige']
                or zeilen['anzeige'] != sicht['handgriffe']['anzeige'] + sicht['protokolle']['anzeige']):
            raise ValueError('halte: Altersstufen oder Zeilensumme widersprüchlich')
    if quelle == "leitstand":
        wartet = daten['wartet']
        if (wartet is None) != (daten['wartet_grund'] is not None) or any(
                (i[feld] is None) != (wartet is None) for i in daten['initiativen'] for feld in ('wf', 'wm')):
            raise ValueError('leitstand: unbekanntes „wartet“ widerspricht Zahlen oder Grund')
        if wartet is not None and (wartet['frage'] + wartet['marke'] != wartet['anzahl'] or any(
                sum(i[feld] for i in daten['initiativen']) + wartet['aussen_' + art] != wartet[art]
                for art, feld in (('frage', 'wf'), ('marke', 'wm')))):
            raise ValueError('leitstand: Wartet-Teilzahlen != anzahl')
        if daten['datei']['fehler'] is not None and daten['schwerpunkte']:
            raise ValueError('leitstand: Datei-Fehler mit Schwerpunkten')
    if quelle == "review_bot":
        for name in ("schalter", "zuletzt", "github", "entscheide"):
            teil = daten[name]
            if teil["lesbar"] and teil["grund"] != "":
                raise ValueError(f"review_bot.{name}: lesbar mit Grund")
            if not teil["lesbar"] and not teil["grund"].strip():
                raise ValueError(f"review_bot.{name}: nicht lesbar ohne Grund")
        s = daten["schalter"]
        if s["lesbar"] and (s["stand"] is None or s["seit"] is None):
            raise ValueError("review_bot.schalter: lesbar ohne Stand/Seit")
        if not s["lesbar"] and (s["stand"] is not None or s["seit"] is not None):
            raise ValueError("review_bot.schalter: nicht lesbar mit Wert")
        z = daten["zuletzt"]
        if z["lesbar"] and (z["zeit"] is None or z["schritt"] is None):
            raise ValueError("review_bot.zuletzt: lesbar ohne Zeit/Schritt")
        if not z["lesbar"] and any(z[k] is not None for k in ("zeit", "schritt", "antrag_id")):
            raise ValueError("review_bot.zuletzt: nicht lesbar mit Wert")
        g = daten["github"]
        if g["lesbar"] and (g["tickets"] is None or g["tickets"] < 0):
            raise ValueError("review_bot.github: lesbar ohne gültige Ticketzahl")
        if not g["lesbar"] and g["tickets"] is not None:
            raise ValueError("review_bot.github: nicht lesbar mit Ticketzahl")
        ent = daten["entscheide"]
        if ent["fenster_tage"] <= 0:
            raise ValueError("review_bot.entscheide: fenster_tage muss > 0 sein")
        if not ent["lesbar"]:
            if any(ent[k] is not None for k in ("nicht_lesbar", "aeltere", "zahlen")) or ent["eintraege"]:
                raise ValueError("review_bot.entscheide: nicht lesbar mit Werten/Einträgen")
        else:
            if ent["nicht_lesbar"] is None or ent["nicht_lesbar"] < 0 or ent["aeltere"] is None or ent["aeltere"] < 0:
                raise ValueError("review_bot.entscheide: ungültige Zähler")
            zahlen = ent["zahlen"]
            if zahlen is None:
                raise ValueError("review_bot.entscheide: lesbar ohne Zahlen")
            if (zahlen["wartet"] is None) != (not g["lesbar"]):
                raise ValueError("review_bot.entscheide: wartet widerspricht GitHub-Zustand")
            if any(v is not None and v < 0 for v in zahlen.values()):
                raise ValueError("review_bot.entscheide: negative Zahl")
            eintraege = ent["eintraege"]
            ids = [e["antrag_id"] for e in eintraege]
            if len(set(ids)) != len(ids):
                raise ValueError("review_bot.entscheide: doppelte Antrag-Id")
            erwartet_zahlen = {k: 0 for k in RB_LAGEN}
            for e in eintraege:
                erwartet_zahlen[e["lage"]] += 1
                if e["lage"] == "wartet" and e["ticket_offen"] is not True:
                    raise ValueError("review_bot.entscheide: wartet nur bei offenem Ticket")
                if e["lage"] == "lag_bei_dir" and e["ticket_offen"] is not False:
                    raise ValueError("review_bot.entscheide: lag_bei_dir nur bei geschlossenem Ticket")
                if e["lage"] == "liegt_bei_dir" and e["ticket_offen"] is False:
                    raise ValueError("review_bot.entscheide: liegt_bei_dir nie bei geschlossenem Ticket")
                if not g["lesbar"] and any(e[k] is not None for k in ("ticket_offen", "art", "gegenstand")):
                    raise ValueError("review_bot.entscheide: ohne GitHub müssen Zusatzfelder null sein")
            if not g["lesbar"]:
                if erwartet_zahlen["wartet"] != 0:
                    raise ValueError("review_bot.entscheide: wartet-Eintrag ohne GitHub")
                erwartet_zahlen["wartet"] = None
            if zahlen != erwartet_zahlen:
                raise ValueError("review_bot.entscheide: Zahlen widersprechen den Einträgen")
    if quelle == "wartende" and daten["anzahl"] != len(daten["eintraege"]):
        raise ValueError("wartende: Teilzahl != anzahl")
    if quelle == "wiedervorlagen" and (daten["faellig"] != len(daten["eintraege"])
            or sum(daten["nach_quelle"].values()) != daten["faellig"]):
        raise ValueError("wiedervorlagen: Teilzahlen != faellig")
    if quelle == "tests_ci" and sum(daten["zaehlung"].values()) != len(daten["laeufe"]):
        raise ValueError("tests_ci: Zaehlung != Laeufe")
    if quelle == "routinen":
        h = daten["handlungsbedarf"]
        ampel = "gelb" if h or daten["ausgeblieben"] or daten["verspaetet_offen"] else "gruen"
        if any(e["art"] in ("fehler", "kein_ergebnis") for e in h):
            ampel = "rot"
        if daten["gesamt_ampel"] != ampel or daten["anzahl_routinen"] != len(daten["routinen"]):
            raise ValueError("routinen: Gesamt-Ampel/Anzahl widerspricht E21")
        routinen_kartendaten_pruefen(daten)


def routinen_kartendaten_pruefen(daten):
    """E21: identischer Karten-Vertrag an Prozessgrenze und beim Erzeugen."""
    pruefe(daten, {k: SCHEMATA["routinen"][k] for k in (
        "orca_erreichbar", "orca_grund", "alle_routinen", "nachholen_7d", "drift")})
    gelesen = daten["nachholen_7d"] is not None
    # E21: nicht_messbar ist Pflicht im gelesenen Zaehler; SCHEMATA prueft den Typ.
    if gelesen != (daten["orca_grund"] is None) or (
            daten["orca_erreichbar"] is False and daten["orca_grund"] is None):
        raise ValueError("routinen: Karten-Zustand/Grund widerspricht Erreichbarkeit")
    rows = daten["alle_routinen"]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("routinen: doppelte id")
    for r in rows:
        if (r["welt"] == "orca") != (r["ergebnis"] is not None):
            raise ValueError("routinen: Ergebnis nur bei Orca, dort Pflicht")
        if r["welt"] != "orca" and not r["grund"] and r["zustand"] != "nur Inventar":
            raise ValueError("routinen: Außerhalb-Zeile ohne Grund")
    drift = [f'{r["name"]} · {r["zustand"]}' for r in rows if r["welt"] != "orca" and
             r["zustand"] in ("unbekannte Aufgabe", "fehlt", "angekündigt, fehlt")]
    if daten["drift"] != drift:
        raise ValueError("routinen: drift widerspricht Zeilen")


def jetzt_iso():
    return datetime.now().astimezone().isoformat()


def ausgabeort():
    # V9: eigener Schalter; ablage_zustand.ordner ist der vorgegebene Pfad-Vertrag.
    # Dieses kleine Bestandsmodul importiert nur Standardbibliothek, niemals utils.
    gesetzt = os.environ.get("KS_COCKPIT_ORDNER")
    if gesetzt:
        return Path(gesetzt).resolve()
    import ablage_zustand
    return (Path(ablage_zustand.ordner()) / "cockpit").resolve()


@contextmanager
def atomarer_pfad(pfad):
    """V9/V9-R1: erst vollständig schreiben, dann mit Lesegriff-Retry ersetzen."""
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=pfad.parent, prefix=pfad.name + ".", suffix=".tmp")
    os.close(fd)
    try:
        yield temp
        for versuch in range(ERSETZEN_WIEDERHOLUNGEN + 1):
            try:
                os.replace(temp, pfad)
                break
            except PermissionError:
                if versuch == ERSETZEN_WIEDERHOLUNGEN:
                    raise
                print(f"V9-R1: {pfad}: Ersetzen gesperrt; Wiederholung "
                      f"{versuch + 1}/{ERSETZEN_WIEDERHOLUNGEN} nach {ERSETZEN_PAUSE_S} s",
                      file=sys.stderr, flush=True)
                time.sleep(ERSETZEN_PAUSE_S)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)  # nur eigene, nie versionierte Wegwerf-Datei


def atomar(pfad, text):
    with atomarer_pfad(pfad) as temp:
        with open(temp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())


def atomar_kopieren(quelle, ziel):
    """V9: unveränderte Assets bytegenau, niemals direkt ins sichtbare Ziel."""
    with atomarer_pfad(ziel) as temp:
        shutil.copyfile(quelle, temp)


def json_schreiben(pfad, daten):
    atomar(pfad, json.dumps(daten, ensure_ascii=False, allow_nan=False) + "\n")


@contextmanager
def lauf_sperre(ziel, name="laeufe.lock", warten=True, *, warte_s=None):
    """V26: OS-Sperre; ohne Warten meldet BlockingIOError sofort belegt."""
    fd = os.open(Path(ziel) / name, os.O_CREAT | os.O_RDWR)
    with os.fdopen(fd, "r+b") as f:
        # V26: genau ein Sperrbyte (Bestand pruefer_rotation); O_EXCL ist
        # keine Prozesssperre. Windows sperrt auch Bereiche hinter EOF
        # (Microsoft LockFile); initialisiert wird erst unter der Sperre.
        frist = None if warte_s is None else time.monotonic() + warte_s
        meldung = time.monotonic() + SPERR_MELDUNG_S
        while True:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if not warten or (frist is not None and time.monotonic() >= frist):
                    raise BlockingIOError(exc.errno, f"Sperre {name} belegt") from exc
                if time.monotonic() >= meldung:
                    print(f"V26: wartet auf Sperre {name}", file=sys.stderr, flush=True)
                    meldung = time.monotonic() + SPERR_MELDUNG_S
                time.sleep(SPERR_PAUSE_S)
        try:
            if os.fstat(f.fileno()).st_size == 0:
                f.seek(0)
                f.write(b"L")
                f.flush()
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def lauf_protokoll(ziel, zeile):
    """V23/E208: nur anhängen, nie lesen, ersetzen, kürzen oder löschen.

    Betroffen: sammeln/main -> Monatsdatei -> spätere P-Dauer/P-Z3-real.
    Nur eigener Ausgabeort; Browser-Schreibwege, Quellen/Z2/Z3: leer/unberührt.
    """
    monat = datetime.fromisoformat(zeile["start"]).strftime("%Y-%m")
    text = json.dumps(zeile, ensure_ascii=False, allow_nan=False) + "\n"
    with lauf_sperre(ziel), open(
            Path(ziel) / f"laeufe_{monat}.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def ticket_messung_lesen(pfad):
    """E8/V2: der Merkzettel ist eine geprüfte Eingabe nur der Ticket-Quelle."""
    messung = json.loads(Path(pfad).read_text(encoding="utf-8"))
    pruefe(messung, {"reissleine": bool}, "tickets_messung")
    # Der ursprüngliche Timeout-Merkzettel hat noch keinen Vollproben-Zeitpunkt.
    if "vollprobe_um" in messung:
        pruefe(messung["vollprobe_um"], ZAHL, "tickets_messung.vollprobe_um")
    return messung


def quellprozess(befehl, *, stdout, stderr, timeout):
    """V2 umfasst die Kind-Skripte der Quelle, nicht bloß deren Python-Hülle.

    Windows taskkill /T /F: bestehendes Betriebssystem-Werkzeug, kein Notweg.
    Ausgabe-Dateien statt PIPE verhindern Warten auf geerbte Rohre eines Enkels.
    """
    with subprocess.Popen(befehl, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=stdout,
                          stderr=stderr, start_new_session=os.name != "nt", **verborgen_kwargs()) as p:
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                # V2: Grenze für das Aufräum-Werkzeug ebenfalls 120 s; kein Retry.
                ende = subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=ZEITGRENZE_S,
                    **verborgen_kwargs())
                if ende.returncode != 0 and p.poll() is None:
                    p.kill()
                    p.wait()
                    raise OSError("V2: Prozessbaum konnte nicht beendet werden: "
                                  + ende.stderr.decode(errors="replace"))
            else:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    if p.poll() is None:
                        raise
            p.wait()
            raise
        return subprocess.CompletedProcess(befehl, p.returncode)


def sammeln_quelle(quelle, befehl, ziel, *, zeitgrenze=ZEITGRENZE_S, uhr=jetzt_iso, preis_laden=None):
    """E8c: Quelle ohne Dateisperre; kurzer gesperrter Lese-/Schreibschritt.

    preis_laden liest die Preisliste im eigenen Prozess (Dienst: unter Schloss).
    """
    return _sammeln_quelle(quelle, befehl, ziel, zeitgrenze=zeitgrenze, uhr=uhr, preis_laden=preis_laden)


def _alter_stand(quelle, daten):
    """Prüf-Sicht auf alte Daten: `leitstand` von vor W18 E4 kennt `nicht_eingeordnet` und `abnahme` nicht.

    Nur wenn beide Felder ganz fehlen, ist das ein gültiger alter Stand. Gespeichert bleibt das Original,
    die Seite nennt die Abnahme-Seiten dann unbekannt. Frisch gesammelte Daten gehen nicht hier durch."""
    if (quelle != "leitstand" or "nicht_eingeordnet" in daten
            or any("abnahme" in i for i in daten["initiativen"])):
        return daten
    return {**daten, "nicht_eingeordnet": [], "initiativen": [{**i, "abnahme": None} for i in daten["initiativen"]]}


def _alte_huelle(pfad, quelle):
    """Aufrufer haelt bei realkosten die kurze Dateisperre."""
    alt = None
    alt_fehler = None
    if pfad.exists():
        try:
            kandidat = json.loads(pfad.read_text(encoding="utf-8"))
            if kandidat["schema"] != 1 or kandidat["quelle"] != quelle:
                raise ValueError("unpassende alte Hülle")
            pruefe(kandidat, {"schema": int, "quelle": str, "erzeugt_um": nullable(ISO),
                "versuch_um": ISO, "zustand": ("ok", "ausgefallen"), "dauer_s": ZAHL,
                "fehler": nullable({"art": str, "text": str, "seit": ISO})})
            if kandidat["zustand"] == "ausgefallen" and kandidat["fehler"] is None:
                raise ValueError("ausgefallene alte Hülle ohne Fehler")
            if kandidat["daten"] is not None:
                schema_pruefen(quelle, _alter_stand(quelle, kandidat["daten"]))
                pruefe(kandidat["erzeugt_um"], ISO)
            elif kandidat["erzeugt_um"] is not None or kandidat["zustand"] == "ok":
                raise ValueError("alte Hülle mit widersprüchlicher Erzeugungszeit/Daten")
            alt = kandidat
        except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
            alt_fehler = f"Alte Hülle nicht lesbar: {exc}"
    return alt, alt_fehler


def _quell_dateisperre(quelle, ziel):
    return lauf_sperre(ziel, 'realkosten.lock') if quelle == 'realkosten' else nullcontext()


# Quellen-Grenze von realkosten: Import, beide Preisschritte und Sperre laufen im
# Sammler selbst; ihr Fehler faellt wie im Kindprozess nur diese Quelle aus.
PREIS_FEHLER = (ImportError, SyntaxError, ValueError, TypeError, KeyError, OSError, OverflowError)


def _sperre_ausfall(quelle, versuch, start, exc):
    """Ohne Sperre wird nichts geschrieben; Rueckgabe und Index tragen den Ausfall."""
    text = " ".join(f"Sperre: {exc}".splitlines())
    print(f"{quelle}: {text}", file=sys.stderr, flush=True)
    return {"schema": 1, "quelle": quelle, "erzeugt_um": None, "versuch_um": versuch,
            "zustand": "ausgefallen", "fehler": {"art": "exit", "text": text, "seit": versuch},
            "dauer_s": time.monotonic() - start, "daten": None, "schreibfehler": True}


def _sammeln_quelle(quelle, befehl, ziel, *, zeitgrenze=ZEITGRENZE_S, uhr=jetzt_iso, preis_laden=None):
    pfad = Path(ziel) / 'assets/daten' / (quelle + '.json')
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        try:
            stack.enter_context(_quell_dateisperre(quelle, ziel))
        except OSError as exc:
            return _sperre_ausfall(quelle, uhr(), time.monotonic(), exc)
        alt, alt_fehler = _alte_huelle(pfad, quelle)
    preis_fehler = None
    if quelle == 'realkosten':
        try:
            from cockpit_realkosten_quelle import preisteil, preisstand, preisteil_einsetzen, PREIS_WARNUNG
            preis_beginn = preisstand(preisteil(laden=preis_laden))
        except PREIS_FEHLER as exc:
            preis_fehler = exc
    versuch, start = uhr(), time.monotonic()
    if quelle in ("system", "leistung"):
        # E6/V13: Prometheus exakt zur späteren erzeugt_um-Zeit abfragen,
        # nicht den älteren Schnappschuss gegen ein bewegliches „jetzt“ prüfen.
        befehl = [*befehl, "--zeit", versuch]
    fehler = None
    daten = None
    quarantaene_diagnose = None
    diagnose = ""
    modus = None
    messpfad = Path(ziel) / "tickets_messung.json"
    try:
        if quelle == "tickets" and messpfad.exists():
            modus = ticket_messung_lesen(messpfad)
        if alt_fehler is not None:
            # §4/Z3: beschädigter Bestand ist nur ein Ausfall dieser Quelle.
            # Keine erfundene letzte gute Zahl, kein Abbruch des Laufindex.
            raise ValueError(alt_fehler)
        # Steht der Preisfehler fest, ist der Ausfall entschieden: kein Quellenlauf.
        if preis_fehler is None:
            # V2: quellprozess beendet/wartet bei Timeout den eigenen Prozessbaum.
            # stdout in Datei: Enkel können nach Abschuss keine geerbte PIPE offenhalten.
            # V9: auch die Prozess-Ausgaben bleiben ausschließlich im eigenen Ausgabeort.
            with tempfile.TemporaryFile(dir=pfad.parent) as aus, tempfile.TemporaryFile(dir=pfad.parent) as err:
                p = quellprozess(befehl, stdout=aus, stderr=err, timeout=zeitgrenze)
                aus.seek(0)
                err.seek(0)
                diagnose = err.read().decode("utf-8")
                if diagnose:
                    print(f"{quelle}: {diagnose}", end="", file=sys.stderr)
                if p.returncode:
                    raise subprocess.CalledProcessError(p.returncode, befehl, stderr=diagnose)
                daten = json.loads(aus.read().decode("utf-8"))
            if quelle == "tests_quarantaene" and isinstance(daten, dict) and "defekte_anzahl" in daten:
                pruefe(daten, {"defekte_anzahl": int, "defekte_zeilen": [int], "hinweise": [str]})
                quarantaene_diagnose = {k: daten[k] for k in ("defekte_anzahl", "defekte_zeilen", "hinweise")}
            schema_pruefen(quelle, daten)
            if quelle == 'langfuse':
                # W13 E6: Seitenzeilen aus den geprueften Kacheln; Import erst hier (Zyklus).
                from cockpit_realkosten_quelle import langfuse_details
                try:
                    langfuse_details(daten)
                    # W13 E6b: auch die neu erzeugte Projektion hat den Schema-Vertrag.
                    schema_pruefen(quelle, daten)
                except (ValueError, TypeError, KeyError) as exc:
                    # Nur die drei Seiten sperren, nicht die zuvor geprueften Kacheln.
                    for ident in ('ke_nein', 'ke_merge', 'ke_runden'):
                        if ident in daten.get('kacheln', {}):
                            kachel = daten['kacheln'][ident]
                            kachel.pop('detail', None)
                            kachel['detail_fehler'] = str(exc)
    except subprocess.TimeoutExpired:
        fehler = ("zeitgrenze", f"V2: Quelle nach {zeitgrenze} s beendet")
        if quelle == "tickets":
            # E8/V2: nach belegtem Timeout beim nächsten Lauf nur aktive Kommentare;
            # Vollproben-Termin erhalten, Merkzettel ausschließlich in V9.
            try:
                messung = ticket_messung_lesen(messpfad) if messpfad.exists() else {}
                if "vollprobe_um" not in messung:
                    messung["vollprobe_um"] = time.time()
                json_schreiben(messpfad, {**messung, "reissleine": True})
            except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
                fehler = ("ungueltig", f"Ticket-Merkzettel: {exc}")
    except subprocess.CalledProcessError as exc:
        fehler = ("exit", f"Exit {exc.returncode}: {exc.stderr}")
    except FileNotFoundError as exc:
        fehler = ("fehlt", str(exc))
    except OSError as exc:
        fehler = ("exit", str(exc))
    except (ValueError, UnicodeError, TypeError, KeyError) as exc:
        fehler = ("ungueltig", f"{exc} {diagnose}".strip())
    if quelle == "tickets" and messpfad.exists():
        try:
            modus = ticket_messung_lesen(messpfad)
        except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
            # E8/V2/V9: beschädigter Steuerzustand fällt nur hier aus.
            # Laut neu anlegen, eingeschränkt bis zur nächsten Vollprobe;
            # keine ungemessene schwere Vollabfrage nach einem Formfehler.
            modus = {"reissleine": True, "vollprobe_um": time.time()}
            json_schreiben(messpfad, modus)
            fehler = ("ungueltig", f"Ticket-Merkzettel: {exc}; Merkzettel neu angelegt (Reißleine aktiv)")
    with ExitStack() as stack:
        try:
            stack.enter_context(_quell_dateisperre(quelle, ziel))
        except OSError as exc:
            return _sperre_ausfall(quelle, versuch, start, exc)
        ueberholt = False
        if quelle == 'realkosten':
            # Ein Dienst kann waehrend der Quelle bereits neu geschrieben haben.
            # Auch im Fehlerweg zaehlt nur die JETZT gueltige letzte gute Huelle.
            alt, _ = _alte_huelle(pfad, quelle)
            # E8c: Takt und Dienst laufen nebeneinander. Das Ergebnis eines spaeter
            # begonnenen Versuchs bleibt; dieser Lauf erneuert nur den Preisteil.
            # Ein geglueckter eigener Lauf ersetzt auch einen spaeteren Ausfall.
            # Ein Versuch aus der Zukunft (Uhr zurueckgestellt) lief nicht nebenher:
            # sonst bliebe der alte Stand stehen, bis die Uhr ihn einholt.
            ueberholt = (alt is not None and (alt['zustand'] == 'ok' or fehler is not None)
                         and datetime.fromisoformat(versuch) < datetime.fromisoformat(alt['versuch_um'])
                         <= datetime.fromisoformat(uhr()))
        if ueberholt:
            huelle = dict(alt)
        elif fehler is None:
            huelle = {"schema": 1, "quelle": quelle,
                      "erzeugt_um": versuch if quelle in ("system", "leistung") else uhr(), "versuch_um": versuch,
                      "zustand": "ok", "fehler": None, "dauer_s": time.monotonic() - start, "daten": daten}
        else:
            seit = versuch
            if alt is not None and alt["zustand"] == "ausgefallen":
                seit = alt["fehler"]["seit"]
            huelle = {"schema": 1, "quelle": quelle, "erzeugt_um": None if alt is None else alt["erzeugt_um"],
                      "versuch_um": versuch, "zustand": "ausgefallen",
                      "fehler": {"art": fehler[0], "text": " ".join(fehler[1].splitlines()), "seit": seit},
                      "dauer_s": time.monotonic() - start, "daten": None if alt is None else alt["daten"]}
        if quelle == 'realkosten':
            # Die letzte gute Huelle bleibt bei einem Fehler im Preisschritt intakt.
            try:
                if preis_fehler is not None:
                    raise preis_fehler
                if huelle['daten'] is not None:
                    d = deepcopy(huelle['daten'])
                    p = preisteil(konten=d.get('konten_orca'), laden=preis_laden)
                    letzte_gute = fehler is not None or ueberholt
                    if letzte_gute:
                        # Die Daten stammen nicht aus diesem Lauf: ihr Stand entscheidet.
                        nachrechnen = (preisstand(p) != preisstand(d['preisliste']) or
                            PREIS_WARNUNG in d['kacheln']['rk_bringt']['pillen'])
                    else:
                        nachrechnen = preisstand(p) != preis_beginn
                    preisteil_einsetzen(d, p, nachrechnen=nachrechnen, letzte_gute=letzte_gute)
                    schema_pruefen(quelle, d)
                    huelle['daten'] = d
            except PREIS_FEHLER as exc:
                # Quellen-Grenze: nur realkosten faellt aus, Gesamtindex laeuft weiter.
                huelle.update(zustand='ausgefallen',
                    erzeugt_um=None if alt is None else alt['erzeugt_um'],
                    daten=None if alt is None else alt['daten'],
                    fehler={'art': 'ungueltig', 'text': ' '.join(('Preisteil: ' + str(exc)).splitlines()),
                            'seit': alt['fehler']['seit'] if alt is not None and alt['zustand'] == 'ausgefallen' else huelle['versuch_um']})
        if quarantaene_diagnose is not None:
            # Additive Diagnose der aktuellen Lesung, auch bei letzter guter Zahl.
            huelle.update(quarantaene_diagnose)
        if quelle == "tickets":
            # E8: Einschraenkung in der Huelle, auch bei Ausfall/letzter guter Zahl.
            huelle["kommentare_eingeschraenkt"] = (
                bool(huelle["daten"] is not None and huelle["daten"].get("kommentare_eingeschraenkt"))
                or bool(modus is not None and modus["reissleine"]))
        try:
            json_schreiben(pfad, huelle)
        except PermissionError as exc:
            # Datei nicht ersetzbar: Rueckgabe/Index tragen den Ausfall weiter.
            text = f"V9-R1: Quelldatei nach Wiederholungen nicht ersetzbar: {exc}"
            huelle.update(zustand="ausgefallen", erzeugt_um=None if alt is None else alt["erzeugt_um"],
                          daten=None if alt is None else alt["daten"],
                          fehler={"art": "exit", "text": text, "seit": versuch}, schreibfehler=True)
            print(f"{quelle}: {text}", file=sys.stderr, flush=True)
        return huelle


def tafel_lauf(ziel, *, befehl=None, uhr=jetzt_iso):
    """W9-A: einziger tafel.json-Schreiber; nie Index/Vorlagen/Gesamtprotokoll.

    Eigene OS-Sperre erlaubt Gleichzeitigkeit mit dem Gesamtlauf. Keine alte
    Huelle lesen: auch bei Schema-/Prozessfehlern niemals alte Stellungen zeigen.
    """
    ziel = Path(ziel)
    pfad = ziel / 'assets/daten/tafel.json'
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if befehl is None:
        befehl = [sys.executable, str(ROOT / 'scripts/cockpit_quellen.py'), 'tafel']
    with lauf_sperre(ziel, 'tafel.lock'):
        start, stamp = time.monotonic(), uhr()
        daten, fehler = None, None
        try:
            with tempfile.TemporaryFile(dir=pfad.parent) as aus, tempfile.TemporaryFile(dir=pfad.parent) as err:
                p = quellprozess(befehl, stdout=aus, stderr=err, timeout=TAFEL_ZEITGRENZE_S)
                aus.seek(0)
                err.seek(0)
                text = aus.read().decode('utf-8')
                diagnose = err.read().decode('utf-8')
                if diagnose:
                    print(diagnose, file=sys.stderr, end='')
                if p.returncode:
                    # Die Quelle kodiert genau die zwei S2-Lesefehler als JSON.
                    try:
                        meldung = json.loads(text)
                        pruefe(meldung, {'art': ('tafel', 'ticket'), 'text': str})
                    except (ValueError, TypeError):
                        raise subprocess.CalledProcessError(p.returncode, befehl, stderr=diagnose)
                    fehler = meldung
                else:
                    daten = json.loads(text)
                    schema_pruefen('tafel', daten)
        except subprocess.TimeoutExpired:
            fehler = {'art': 'zeitgrenze', 'text': 'Zeitgrenze 20 s'}
        except (OSError, subprocess.SubprocessError) as exc:
            fehler = {'art': 'exit', 'text': str(exc)}
        except (ValueError, TypeError, KeyError) as exc:
            fehler = {'art': 'ungueltig', 'text': str(exc)}
        if fehler is not None:
            daten = None
        h = dict(schema=1, quelle='tafel', erzeugt_um=uhr(), versuch_um=stamp,
                 zustand='ok' if fehler is None else 'ausgefallen', fehler=fehler,
                 dauer_s=time.monotonic() - start, daten=daten)
        json_schreiben(pfad, h)
        zeile = dict(start=stamp, ende=h['erzeugt_um'], dauer_s=h['dauer_s'],
                     zustand=h['zustand'], fehler=fehler)
        with open(ziel / f'tafel_laeufe_{stamp[:7]}.jsonl', 'a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(zeile, ensure_ascii=False, allow_nan=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
    return h


# Bauplan W13 E8c Schutz-Wertetabelle: einziger Vorgabe-Port fuer beide Wege.
ABO_PORT = 47932


def port_lesen(name, standard):
    """Leere optionale Umgebung ist ungesetzt; falsche Ports sind kein Ersatzwert."""
    roh = os.environ.get(name, '').strip()
    port = standard if not roh else int(roh)
    if not 1 <= port <= 65535:
        raise ValueError(name + ': Port muss zwischen 1 und 65535 liegen')
    return port


def vorlagen_kopieren(ziel, vorlagen, port):
    """V9: ausschließlich eigene Ausgabe; fehlende E1/E9-Vorlagen sind laut."""
    ziel, vorlagen = Path(ziel), Path(vorlagen)
    if not (vorlagen / "assets").is_dir():
        raise FileNotFoundError(f"Cockpit-Assets fehlen: {vorlagen / 'assets'}")
    assets = (ziel / "assets").resolve().as_posix()
    # V9: nur Platzhalter ersetzen, CRLF/LF der Vorlage unverändert lassen.
    # atomar schreibt mit newline="\n" ebenfalls ohne Zeilenumwandlung.
    with (vorlagen / "glance.yml").open(encoding="utf-8", newline="") as f:
        config = f.read()
    portfehler = None
    try:
        abo_port = port_lesen('KS_ABO_PORT', ABO_PORT)
        config = config.replace('@@ABO_PORT@@', str(abo_port))
    except ValueError:
        # Seiten-Systemgrenze: keine falsche Dienstadresse ausliefern, aber
        # Assets und alle Quellen weiter nachziehen; kein Ersatz-Port.
        portfehler = 'Abo-Eingabe nicht verbunden: KS_ABO_PORT ist ungültig.'
    config = config.replace("@@PORT@@", str(port)).replace("@@ASSETS@@", assets)
    json_daten = ziel / "assets" / "daten"
    json_daten.mkdir(parents=True, exist_ok=True)
    schreibfehler = {}
    if portfehler is not None:
        schreibfehler['seiten/glance/glance.yml'] = dict(art='ungueltig', text=portfehler, seit=jetzt_iso())
        print(portfehler, file=sys.stderr, flush=True)
    dateien = [(pfad, ziel / "assets" / pfad.relative_to(vorlagen / "assets"))
               for pfad in (vorlagen / "assets").rglob("*") if pfad.is_file()]
    if portfehler is None:
        dateien.append((None, ziel / "glance" / "glance.yml"))
    for pfad, ausgabe in dateien:
        try:
            if pfad is None:
                # 12 Hex-Zeichen SHA-256 (48 Bit), W3-E21-fix2-Auftrag:
                # kompakte Cache-Kennung, kein Sicherheitsbeweis; eine Kollision
                # koennte eine alte Browser-Kopie weiterverwenden lassen.
                # Zielbytes nach dem Kopieren hashen, nicht Zeitstempel/Quelle.
                for name, platzhalter in (("cockpit.js", "@@JS_V@@"),
                                          ("idiomorph.min.js", "@@IDIO_JS_V@@"),
                                          ("cockpit.css", "@@CSS_V@@"),
                                          ("abo_eingabe.js", "@@ABO_JS_V@@"),
                                          ("abo_eingabe.css", "@@ABO_CSS_V@@"),
                                          ("leitstand.js", "@@LS_JS_V@@"),
                                          ("leitstand.css", "@@LS_CSS_V@@")):
                    if platzhalter in config:
                        version = hashlib.sha256((ziel / "assets" / name).read_bytes()).hexdigest()[:12]
                        config = config.replace(platzhalter, version)
                atomar(ausgabe, config)
            else:
                atomar_kopieren(pfad, ausgabe)
        except OSError as exc:
            # V9: Dateisystem-Grenze; nur diese Seiten-Datei bleibt unverändert.
            name = "seiten/" + ausgabe.relative_to(ziel).as_posix()
            schreibfehler[name] = {"art": "exit", "text": " ".join(str(exc).splitlines()), "seit": jetzt_iso()}
            print(f"{name}: {exc}", file=sys.stderr, flush=True)
    return schreibfehler


def sammeln(ziel, befehle, *, zeitgrenze=ZEITGRENZE_S, parallel=PARALLEL, uhr=jetzt_iso,
            schreibfehler=None, ausloeser="hand"):
    start = time.monotonic()
    start_iso = uhr()
    huellen = {}
    befehle = dict(befehle)
    if 'tafel' in befehle:
        raise ValueError('tafel nur ueber --tafel: kein zweiter Schreiber im Gesamtlauf')
    schreibfehler = {} if schreibfehler is None else dict(schreibfehler)
    folge = {q: v for q, v in ABHAENGIG.items() if q in befehle}
    for vorher, _ in folge.values():
        befehle.setdefault(vorher, [sys.executable, "scripts/cockpit_quellen.py", vorher])
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        # V2/V3: Vorgänger zuerst einreihen, Folge-Quelle erst nach deren
        # fertiger Hülle starten (auch bei Timeout). Kein wartender Pool-Slot,
        # kein verschachteltes Zeitbudget; 21 Quellen ergeben fünf V2-Wellen.
        vorgaenger = {vorher for vorher, _ in folge.values()}
        reihenfolge = sorted(befehle, key=lambda q: q not in vorgaenger)
        jobs = [pool.submit(sammeln_quelle, q, befehle[q], ziel, zeitgrenze=zeitgrenze, uhr=uhr)
                for q in reihenfolge if q not in folge]
        nachlauf = []

        def uebernehmen(h):
            huellen[h["quelle"]] = h
            if h.get("schreibfehler"):
                schreibfehler[h["quelle"]] = h["fehler"]

        for job in as_completed(jobs):
            h = job.result()  # Andere Schreib-/Dateisystemfehler bleiben laut.
            uebernehmen(h)
            for q, (vorher, schalter) in folge.items():
                if vorher != h["quelle"]:
                    continue
                befehl = befehle[q]
                # Nicht ersetzte Datei = alter Lauf: nicht weiterreichen (W18: „unbekannt“).
                if not (q == "leitstand" and h.get("schreibfehler")):
                    befehl = [*befehl, schalter, str(Path(ziel) / f"assets/daten/{vorher}.json")]
                nachlauf.append(pool.submit(sammeln_quelle, q, befehl, ziel, zeitgrenze=zeitgrenze, uhr=uhr))
        for job in nachlauf:
            uebernehmen(job.result())
    index = {"schema": 1, "sammler_lauf_um": uhr(), "quellen": list(befehle),
              "dauer_s": time.monotonic() - start, "hinweise": []}
    zeile = {"start": start_iso, "ende": index["sammler_lauf_um"], "dauer_s": index["dauer_s"],
             "ausloeser": "takt" if ausloeser == "takt" else "hand",
             "quellen": {q: {"zustand": h["zustand"], "dauer_s": h["dauer_s"], **(
                 {"fehler": h["fehler"]} if h["fehler"] is not None else {})}
                 for q, h in huellen.items()}}
    try:
        lauf_protokoll(ziel, zeile)
    except OSError as exc:
        # V23/E170: Quellen bleiben nutzbar; Lücke laut in Index UND stderr.
        text = f"V23: Laufprotokoll nicht geschrieben: {exc}"
        index["hinweise"].append(text)
        print(text, file=sys.stderr, flush=True)
    if schreibfehler:
        index["schreibfehler"] = schreibfehler
    json_schreiben(Path(ziel) / "assets" / "daten" / "index.json", index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quellen", nargs="*", choices=(*QUELLEN, "test"))
    parser.add_argument("--tafel", action="store_true", help="W9-A: nur Tafel, eigener Minutentakt")
    parser.add_argument("--ausloeser", default="hand", help="takt für Aufgabenlauf, sonst hand (V25)")
    args = parser.parse_args(argv)
    try:
        ziel = ausgabeort()
        if args.tafel:
            if args.quellen:
                raise ValueError('--tafel erlaubt keine Gesamtquellen')
            h = tafel_lauf(ziel)
            return 0 if h['zustand'] == 'ok' else 1
        # V7/V9: leere Umgebungsvariable wie ungesetzt, keine zweite Port-Vorgabe.
        gesetzt = os.environ.get("KS_COCKPIT_PORT")
        port = int(gesetzt) if gesetzt else PORT
        try:
            schreibfehler = vorlagen_kopieren(ziel, ROOT / "tools" / "cockpit", port)
        except (OSError, UnicodeError) as exc:
            # V9: auch fehlende/unlesbare Vorlagen verhindern keine Quell-Läufe.
            schreibfehler = {"seiten": {"art": "exit", "text": " ".join(str(exc).splitlines()), "seit": jetzt_iso()}}
            print(f"seiten: {exc}", file=sys.stderr, flush=True)
        quellen = args.quellen if args.quellen else QUELLEN
        sammeln(ziel, {q: [sys.executable, "scripts/cockpit_quellen.py", q] for q in quellen},
                schreibfehler=schreibfehler, ausloeser=args.ausloeser)
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
