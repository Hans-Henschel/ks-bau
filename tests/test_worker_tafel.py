"""W11 Beispiele 9–12: echte Wegwerf-Ablage, lokale Uhr explizit injiziert."""
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import worker_ablage as wa
import worker_tafel as wt

ZONE = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 11, 16, 8, tzinfo=ZONE)


@pytest.fixture
def plan():
    return {"chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}},
            "toleranz_min": 120, "lauf_frist_min": 240, "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": "pr-tag", "gruppe": "system", "cron": "0 5 * * *",
                          "befehl": "python starter.py pr-tag", "lang": False,
                          "seit": "2026-11-16", "aktiv": True}]}


def schreibe(zeit, *, art="bericht", faelle=(), handlung=False, text="Text"):
    return wa.lauf_schreiben("pr-tag", art, text, faelle, handlung,
                            gestartet=zeit, beendet=zeit, exit_code=int(art == "fehler"))


def datei(tmp_path, plan):
    ziel = tmp_path / "zeitplan.json"
    ziel.write_text(json.dumps(plan), encoding="utf-8")
    return ziel


def test_beispiel_9_utc_wird_lokal_und_toleranz(plan):
    schreibe("2026-11-14T04:01:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert "AUSGEBLIEBEN\npr-tag · letzter Lauf 2026-11-14 05:01 · fällig 2026-11-16 05:00" in text
    schreibe("2026-11-16T04:20:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert "AUSGEBLIEBEN" not in text
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    assert "letzter Lauf 2026-11-16 05:20" in text


def test_beispiel_10_nie_gelaufen_und_seit(plan):
    assert "pr-tag · noch nie gelaufen · fällig 2026-11-16 05:00" in wt.lage(plan, jetzt=JETZT)
    assert "AUSGEBLIEBEN" not in wt.lage(plan, jetzt=datetime(2026, 11, 15, 12, tzinfo=ZONE))
    assert "AUSGEBLIEBEN" not in wt.lage(plan, jetzt=datetime(2026, 11, 16, 6, 59, tzinfo=ZONE))


def test_handlung_und_fehler_vor_ausbleiben(plan):
    fall = {"kennung": "offen", "text": "Bitte ansehen"}
    schreibe("2026-11-14T04:01:00Z", faelle=[fall], handlung=True)
    vorher = wa.lage_lesen()["faelle"]
    schreibe("2026-11-15T04:00:00Z", art="fehler", text="Skript kaputt")
    text = wt.lage(plan, jetzt=JETZT)
    assert text.startswith("HANDLUNGSBEDARF")
    assert text.index("Bitte ansehen") < text.index("AUSGEBLIEBEN")
    assert "pr-tag · FEHLER · Skript kaputt" in text
    assert wa.lage_lesen()["faelle"] == vorher
    schreibe("2026-11-16T04:20:00Z")
    text = wt.lage(plan, jetzt=JETZT)
    assert "FEHLER" not in text and "Bitte ansehen" in text   # Lauf schliesst den Fall nicht
    wa.fall_erledigt("pr-tag", fall)
    assert "Bitte ansehen" not in wt.lage(plan, jetzt=JETZT)


def test_fall_erscheint_in_lage_kurz_wortlaut(plan):
    # Fehler: ohne Kurz-Freigabe ersetzt die Tafel den konkreten Fall durch eine Zahl.
    plan["routinen"][0]["routine"] = "prueftermin"
    fall = {"kennung": "docs/vorhaben/BAUPLAN_Test.md · 2026-11-29", "ticket": 571}
    wa.lauf_schreiben("prueftermin", "bericht", "Text", [fall], True,
                      gestartet="2026-11-16T04:20:00Z", beendet="2026-11-16T04:20:00Z")
    text = wt.lage(plan, jetzt=JETZT, kurz=True)
    assert ("prueftermin · kennung: docs/vorhaben/BAUPLAN_Test.md · 2026-11-29"
            " · ticket: 571 · seit 2026-11-16 05:20") in text


def test_textbericht_handlung_ohne_faelle(plan):
    schreibe("2026-11-16T04:20:00Z", handlung=True, text="Drift: handeln <!-- geheim -->")
    text = wt.lage(plan, jetzt=JETZT)
    assert text.startswith("HANDLUNGSBEDARF\npr-tag · Drift: handeln")
    assert "geheim" not in text


@pytest.mark.parametrize("body", [
    "pr-tag · Lauf 2026-11-16 · FEHLER · Skript kaputt",
    "FEHLER · pr-tag · Skript kaputt",
    "Skript kaputt",
])
def test_fehlerkopf_nicht_verdoppelt(plan, body):
    schreibe("2026-11-16T04:20:00Z", art="fehler", text=body)
    assert wt.lage(plan, jetzt=JETZT).splitlines()[1] == "pr-tag · FEHLER · Skript kaputt"


def test_falltext_lesbar_ohne_json_klammern(plan):
    schreibe("2026-11-16T04:20:00Z", faelle=[{
        "nr": 9009, "grund": "ungesichert", "detail": "1 fremde Datei"}])
    zeile = wt.lage(plan, jetzt=JETZT).splitlines()[1]
    assert zeile == ("pr-tag · nr: 9009 · grund: ungesichert · detail: 1 fremde Datei"
                     " · seit 2026-11-16 05:20")


def test_beispiel_11_invalid_keine_teilausgabe(plan, tmp_path, capsys):
    plan["routinen"].append(dict(plan["routinen"][0], routine="kaputt", cron="61 5 * * *"))
    assert wt.main(["lage"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 1
    text = capsys.readouterr().out
    assert text.startswith("FEHLER · Zeitplan · kaputt · Cron-Ausdruck ungültig")
    assert "AUSGEBLIEBEN" not in text and "HANDLUNGSBEDARF" not in text


def test_cronsim_fehlt_kein_ersatz(plan, tmp_path, capsys, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "cronsim", None)
    assert wt.main(["lage"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 1
    assert "python -m pip install -r requirements-worker.txt" in capsys.readouterr().out


@pytest.mark.parametrize("cron,datum,erwartet", [
    ("30 2 * * *", (2026, 3, 29, 6), "2026-03-29T03:00:00+02:00"),
    ("30 2 * * *", (2026, 10, 25, 6), "2026-10-25T02:30:00+02:00"),
])
def test_dst_cronsim_messung(cron, datum, erwartet):
    # CronSim 2.8: übersprungene 02:30 werden 03:00; im Herbst kein Doppellauf.
    # Messung der Bibliothek, kein Ausweichen über Toleranz oder feste UTC-Offsets.
    soll = wt.soll_zeit(cron, datetime(*datum, tzinfo=ZONE), "probe")
    assert soll.isoformat() == erwartet


def test_dst_ausbleiben_zeitvergleich(plan):
    plan["routinen"][0].update(cron="30 2 * * *", seit="2026-03-29")
    jetzt = datetime(2026, 3, 29, 6, tzinfo=ZONE)
    assert "fällig 2026-03-29 03:00" in wt.lage(plan, jetzt=jetzt)
    schreibe("2026-03-29T01:20:00Z")
    assert "AUSGEBLIEBEN" not in wt.lage(plan, jetzt=jetzt)


def test_lauf_eintragen_fehler_bis_erfolg(plan, capsys):
    assert wt.main(["lauf-eintragen", "pr-tag", "--exit", "3", "--text", "Probe"], jetzt=JETZT) == 0
    assert capsys.readouterr().out.startswith("FEHLER · pr-tag · Exit 3 · Probe")
    lauf = wa.lage_lesen()["laeufe"][0]
    assert lauf["art"] == "fehler" and lauf["handlung"] == 1 and lauf["exit_code"] == 3
    assert "HANDLUNGSBEDARF" in wt.lage(plan, jetzt=JETZT)
    assert wt.main(["lauf-eintragen", "pr-tag", "--exit", "0"], jetzt=JETZT) == 0
    assert "HANDLUNGSBEDARF" not in wt.lage(plan, jetzt=JETZT)


def test_beispiel_12_anleitung_gruppen_inaktiv_erneuern(plan, tmp_path, capsys):
    plan["routinen"][0]["lang"] = True
    plan["routinen"].extend([
        dict(plan["routinen"][0], routine="aus", aktiv=False),
        dict(plan["routinen"][0], routine="andere", gruppe="newsfeed")])
    assert wt.main(["anleitung", "--gruppe", "system"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 0
    text = capsys.readouterr().out
    assert "CronList, nur Fehlendes anlegen" in text
    assert "CronCreate: Zeitplan `0 5 * * *`, Text `KS-Worker:pr-tag · python starter.py pr-tag`" in text
    assert "run_in_background" in text and "keine Stoppuhr" in text
    assert "KS-Worker:tafel" in text and "KS-Worker:erneuern" in text
    assert "KS-Worker:andere" not in text
    assert "Vorhandenen Wecker `KS-Worker:aus` löschen, nicht neu anlegen" in text
    assert "OFFEN · Chat-Ticket system" in text
    assert "FEHLER, EINGESCHRÄNKT und HANDLUNGSBEDARF nie zusammenfassen oder weglassen" in text
    erneuern = wt.anleitung(plan, "system", erneuern=True)
    assert "mit CronDelete löschen" in erneuern and "einschließlich erneuern und tafel" in erneuern


def test_anleitung_setzt_hauptordner_statt_platzhalter(plan, monkeypatch, tmp_path):
    """Runde 5: der Zeitplan traegt `<Hauptordner>`; die Anleitung gibt ausfuehrbare Befehle aus (zitierter
    Hauptordner der Werkstatt-Wurzel-Regel), keinen Platzhalter, und die Tafel-Zeile nutzt denselben Ort."""
    ort = (tmp_path / "Ort").as_posix()
    monkeypatch.setenv("REPO_ROOT", ort)
    plan["routinen"][0]["befehl"] = 'python "<Hauptordner>/scripts/worker_start.py" pr-tag --abgekoppelt'
    text = wt.anleitung(plan, "system")
    assert "<Hauptordner>" not in text
    assert 'Text `KS-Worker:pr-tag · python "%s/scripts/worker_start.py" pr-tag --abgekoppelt`' % ort in text
    assert 'KS-Worker:tafel · python "%s/scripts/worker_tafel.py" lage --gruppe system' % ort in text


def test_aktiv_false_kein_ausfall_standard_true(plan):
    plan["routinen"][0]["aktiv"] = False
    assert "AUSGEBLIEBEN" not in wt.lage(plan, jetzt=JETZT)
    del plan["routinen"][0]["aktiv"]
    assert "AUSGEBLIEBEN" in wt.lage(plan, jetzt=JETZT)


@pytest.mark.parametrize("feld,wert", [("seit", "neulich"), ("lang", 1), ("aktiv", "nein"),
                                      ("cron", "0 0 5 * * *"), ("gruppe", "fremd")])
def test_schemafehler_laut(plan, tmp_path, feld, wert):
    plan["routinen"][0][feld] = wert
    with pytest.raises(wa.WorkerFehler, match="Zeitplan"):
        wt.zeitplan_lesen(datei(tmp_path, plan), jetzt=JETZT)


def test_gruppe_filter_auch_faelle(plan):
    wa.lauf_schreiben("fremd", "fehler", "unsichtbarer Fehler", [], True)
    assert "unsichtbarer Fehler" not in wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert "OFFEN · Chat-Ticket newsfeed" not in wt.lage(plan, gruppe="system", jetzt=JETZT)


def test_lesen_ohne_anlage(plan):
    import ablage_zustand
    ziel = Path(ablage_zustand.pfad("worker.sqlite"))
    wt.lage(plan, jetzt=JETZT)
    wt.anleitung(plan, "system")
    assert not ziel.exists()


def uhr_einfrieren(monkeypatch, utc_text):
    """Ersetzt nur die Systemuhr in worker_tafel; Zeitzone kommt weiter aus dem Produktivcode."""
    fest = datetime.fromisoformat(utc_text.replace("Z", "+00:00"))

    class FesteUhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return fest.astimezone(tz)

    monkeypatch.setattr(wt, "datetime", FesteUhr)


def test_audit_produktivweg_ohne_jetzt_sommerzeitfest(plan, tmp_path, monkeypatch, capsys):
    # Audit W11: kein fester Versatz; Tafel am 26.10.2026 (nach der Umstellung am 25.10.) über main() ohne jetzt=.
    plan["routinen"][0].update(cron="30 5 * * *", seit="2026-10-01")
    uhr_einfrieren(monkeypatch, "2026-10-26T05:00:00Z")  # 06:00 MEZ
    assert wt.lokale_zeit(None).tzinfo == ZONE
    schreibe("2026-10-26T04:31:00Z")  # 05:31 MEZ, also nach dem Soll 05:30 MEZ
    assert wt.main(["lage", "--gruppe", "system"], zeitplan=datei(tmp_path, plan)) == 0
    text = capsys.readouterr().out
    assert "AUSGEBLIEBEN" not in text
    # Wochenroutine: letzter Lauf vor der Umstellung (Mo 19.10. 05:01 MESZ), Tafel Mo 26.10. 06:00 MEZ.
    plan["routinen"][0]["routine"] = "wochen"
    plan["routinen"][0]["cron"] = "0 5 * * 1"
    wa.lauf_schreiben("wochen", "bericht", "Text", [], False, gestartet="2026-10-19T03:01:00Z",
                      beendet="2026-10-19T03:01:00Z", exit_code=0)  # 05:01 MESZ
    assert wt.main(["lage", "--gruppe", "system"], zeitplan=datei(tmp_path, plan)) == 0
    text = capsys.readouterr().out
    assert "AUSGEBLIEBEN" not in text and "wochen · letzter Lauf 2026-10-19 05:01" in text


def test_zeitzone_aus_zeitplan_und_unbekannt_laut(plan, tmp_path, monkeypatch, capsys):
    uhr_einfrieren(monkeypatch, "2026-10-26T05:00:00Z")
    plan["zeitzone"] = "Europe/Nirgendwo"
    assert wt.main(["lage"], zeitplan=datei(tmp_path, plan)) == 1
    assert "Zeitzone 'Europe/Nirgendwo' unbekannt" in capsys.readouterr().out


def test_w12_ideen_ohne_ablage_legt_nichts_an(capsys):
    """W12 E4: `ideen` liest ohne Zeitplan und ohne Ablage; nichts wird angelegt."""
    import ablage_zustand
    ziel = Path(ablage_zustand.pfad("worker.sqlite"))
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    text = capsys.readouterr().out
    assert "Keine Ideen-Vorschläge" in text
    assert not ziel.exists()


# --- T5 (#1846): Start-Marke und Erkennung pünktlich / verspätet / ausgeblieben ---------------

def marke(zeit, routine="pr-tag"):
    return wa.start_schreiben(routine, gestartet=zeit)


def test_lage_daten_verspaeteter_start_bleibt_verspaetet_offen_und_gelb_auch_bei_ueberlappendem_lauf(plan):
    marke('2026-11-16T07:00:00Z')
    schreibe('2026-11-16T07:30:00Z')
    d = wt.lage_daten(plan, jetzt=datetime(2026, 11, 16, 9, tzinfo=ZONE))
    assert d['gesamt_ampel'] == 'gelb' and len(d['verspaetet_offen']) == 1
    assert 'nachgeholt' not in d


def test_lage_daten_fuehrt_verspaetet_offen_ohne_verspaetet_ohne_nachgeholt_und_ohne_offen_chats(plan):
    d = wt.lage_daten(plan, jetzt=JETZT)
    assert d['verspaetet_offen'] == []
    assert not {'verspaetet', 'nachgeholt', 'offen_chats'}.intersection(d)


def test_lage_text_ohne_offen_chats_ohne_keyerror_kopf_nachgeholt_fusszeile_bleibt(plan):
    marke('2026-11-16T07:00:00Z')
    d = wt.lage_daten(plan, jetzt=datetime(2026, 11, 16, 9, tzinfo=ZONE))
    text = wt.lage_text(d)
    assert 'VERSPÄTET (NICHT BESTÄTIGT)\npr-tag · gestartet' in text
    assert 'OFFEN · Chat-Ticket' not in text
    assert text.endswith('Rest-Risiko: Ist der Chat geschlossen, feuert nichts; die Lage wird erst beim Öffnen sichtbar.')


def test_t5_puenktlich_marke_im_fenster(plan):
    marke("2026-11-16T04:05:00Z")                      # 05:05 lokal, Soll 05:00, Toleranz 120 min
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    assert "AUSGEBLIEBEN" not in text and "VERSPÄTET" not in text


def test_t5_verspaetet_marke_nach_toleranz(plan):
    marke("2026-11-16T07:00:00Z")                      # 08:00 lokal = Soll + 3 h, nicht ausgeblieben
    jetzt = datetime(2026, 11, 16, 9, tzinfo=ZONE)
    text = wt.lage(plan, gruppe="system", jetzt=jetzt)
    assert "AUSGEBLIEBEN" not in text
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    assert "VERSPÄTET (NICHT BESTÄTIGT)\npr-tag · gestartet 2026-11-16 08:00 · fällig 2026-11-16 05:00 · kein Handlungsbedarf (App war evtl. zu)" in text


def test_t5_ausgeblieben_ohne_marke_und_ohne_ablage(plan):
    marke("2026-11-15T04:05:00Z", routine="anderer")   # Marke einer fremden Routine zählt nicht
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert text.startswith("AUSGEBLIEBEN\npr-tag · noch nie gelaufen · fällig 2026-11-16 05:00")


def test_t5_marke_des_naechsten_termins_entschuldigt_den_alten_nicht(plan):
    marke("2026-11-17T04:05:00Z")                      # gehört zum Termin 17.11., nicht zum 16.11.
    jetzt = datetime(2026, 11, 17, 8, tzinfo=ZONE)
    text = wt.lage(plan, gruppe="system", jetzt=jetzt)
    assert text.startswith("Kein Handlungsbedarf") and "VERSPÄTET" not in text   # Termin 17.11. pünktlich
    jetzt = datetime(2026, 11, 17, 4, tzinfo=ZONE)     # jüngster Termin 16.11. ohne eigene Marke
    assert "AUSGEBLIEBEN" in wt.lage(plan, gruppe="system", jetzt=jetzt)


def test_t5_langlaeufer_marke_im_fenster_ablage_drei_stunden_spaeter(plan):
    marke("2026-11-16T04:00:00Z")                      # Start 05:00 lokal
    jetzt = datetime(2026, 11, 16, 7, 30, tzinfo=ZONE)  # Soll + 150 min: Lauf läuft noch, keine Ablage-Zeile
    assert "AUSGEBLIEBEN" not in wt.lage(plan, gruppe="system", jetzt=jetzt)
    schreibe("2026-11-16T07:00:00Z")                   # Ablage-Zeile 3 h nach dem Start
    jetzt = datetime(2026, 11, 16, 9, tzinfo=ZONE)
    text = wt.lage(plan, gruppe="system", jetzt=jetzt)
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.") and "VERSPÄTET" not in text


def test_t5_altlauf_ohne_marke_zaehlt_ueber_ablage_zeile(plan):
    schreibe("2026-11-16T04:20:00Z")                   # keine Start-Marke, nur Ablage-Zeile
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.") and "VERSPÄTET" not in text


def test_t5_db_ohne_tabelle_starts_bricht_nicht_und_sagt_es(plan):
    schreibe("2026-11-16T04:20:00Z")
    import os
    import sqlite3
    ziel = Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite"
    with sqlite3.connect(ziel) as db:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("DROP TABLE starts")
    text = wt.lage(plan, gruppe="system", jetzt=JETZT)
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    assert "HINWEIS · Start-Marken-Tabelle fehlt" in text
    marke("2026-11-16T04:05:00Z")                      # Anlage beim ersten Schreiben
    assert "HINWEIS" not in wt.lage(plan, gruppe="system", jetzt=JETZT)


def test_t5_start_eintragen_befehl(plan, capsys):
    rc = wt.main(["start-eintragen", "pr-tag"], jetzt=datetime(2026, 11, 16, 5, 2, tzinfo=ZONE))
    assert rc == 0
    ausgabe = capsys.readouterr().out
    assert ausgabe.startswith("Start eingetragen · pr-tag · 2026-11-16 05:02 · Kennung ")
    (eintrag,) = wa.lage_lesen()["starts"]
    assert eintrag["routine"] == "pr-tag" and eintrag["gestartet"] == "2026-11-16T04:02:00+00:00"
    assert eintrag["kennung"] in ausgabe
    assert wt.main(["start-eintragen", "Böse Name"], jetzt=JETZT) == 1


def test_t5_verspaetete_marke_bleibt_nach_ende_des_laufs_verspaetet(plan):
    # Audit E1: Ablage-Zeile darf eine bekannte späte Marke nicht verdrängen.
    marke("2026-11-16T07:00:00Z")                      # 08:00 lokal = Soll + 3 h
    schreibe("2026-11-16T07:30:00Z")                   # Lauf ist fertig
    text = wt.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 9, tzinfo=ZONE))
    assert "VERSPÄTET (NICHT BESTÄTIGT)\npr-tag · gestartet 2026-11-16 08:00" in text
    assert "AUSGEBLIEBEN" not in text and "kein Ergebnis" not in text


def test_t5_absturz_nach_frist_ist_handlungsbedarf(plan):
    marke("2026-11-16T04:00:00Z")                      # 05:00 lokal, nie eine Ablage-Zeile
    text = wt.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 9, 1, tzinfo=ZONE))  # +241 min
    assert text.startswith("HANDLUNGSBEDARF\npr-tag · gestartet, kein Ergebnis · Start 2026-11-16 05:00 · seit 241 min")
    assert "Lauf-Frist 240 min" in text and "AUSGEBLIEBEN" not in text


def test_t5_innerhalb_der_frist_laeuft(plan):
    marke("2026-11-16T04:00:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 8, 59, tzinfo=ZONE))   # +239 min
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    assert "LÄUFT\npr-tag · läuft · Start 2026-11-16 05:00 (Lauf-Frist 240 min)" in text


def test_t5_ende_nach_der_marke_beendet_den_laeuft_zustand(plan):
    marke("2026-11-16T04:00:00Z")
    schreibe("2026-11-16T04:30:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 12, tzinfo=ZONE))
    assert "kein Ergebnis" not in text and "LÄUFT" not in text


def test_t5_alte_ablage_zeile_vor_der_marke_zaehlt_nicht_als_ergebnis(plan):
    schreibe("2026-11-15T04:30:00Z")
    marke("2026-11-16T04:00:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 12, tzinfo=ZONE))
    assert "pr-tag · gestartet, kein Ergebnis" in text


def test_t5_ablage_zeile_des_folgetermins_entschuldigt_alten_termin_nicht(plan):
    # Termin 16.11. fiel aus; der Lauf vom 17.11. (mit Marke) ist schon fertig, die Tafel prüft noch 16.11.
    marke("2026-11-17T04:00:00Z")
    schreibe("2026-11-17T04:30:00Z")
    jetzt = datetime(2026, 11, 17, 6, 30, tzinfo=ZONE)     # jüngster fälliger Termin: 16.11. 05:00
    text = wt.lage(plan, gruppe="system", jetzt=jetzt)
    assert text.startswith("AUSGEBLIEBEN") and "fällig 2026-11-16 05:00" in text


def test_t5_altlauf_folgetermin_ohne_marken_zaehlt_wie_bisher(plan):
    schreibe("2026-11-17T04:30:00Z")                       # nur Ablage-Zeile, nie eine Marke
    jetzt = datetime(2026, 11, 17, 6, 30, tzinfo=ZONE)
    assert "AUSGEBLIEBEN" not in wt.lage(plan, gruppe="system", jetzt=jetzt)


# --- BOT-T4 S1: lage --kurz --------------------------------------------------------------------

@pytest.mark.parametrize("start,sichtbar", [
    ("2026-11-15T07:00:00Z", True),            # genau 24 h vor JETZT (07:00 UTC): drin
    ("2026-11-15T06:59:59.999999Z", False),    # eine Mikrosekunde älter: draußen
])
def test_kurz_fenster_grenze(plan, start, sichtbar):
    schreibe(start, art="fehler", text="Skript kaputt")
    schreibe("2026-11-16T04:20:00Z")
    assert ("FRÜHERER FEHLER" in wt.lage(plan, jetzt=JETZT, kurz=True)) is sichtbar


@pytest.mark.parametrize("argv,meldung", [
    (["lage", "--fenster-h", "24"], "--fenster-h gilt nur mit --kurz"),
    (["lage", "--kurz", "--fenster-h", "0"], "ganze Zahl > 0 erwartet"),
    (["lage", "--kurz", "--fenster-h", "-1"], "ganze Zahl > 0 erwartet"),
    (["lage", "--kurz", "--fenster-h", "1.5"], "ganze Zahl > 0 erwartet"),
])
def test_kurz_falscher_aufruf_laut(plan, tmp_path, capsys, argv, meldung):
    with pytest.raises(SystemExit) as ende:
        wt.main(argv, zeitplan=datei(tmp_path, plan), jetzt=JETZT)
    assert ende.value.code == 2
    ausgabe = capsys.readouterr()
    assert meldung in ausgabe.err and ausgabe.out == ""


def test_kurz_gruppe_filtert_faelle_und_fruehere_fehler(plan, tmp_path, capsys):
    plan["routinen"].append(dict(plan["routinen"][0], routine="andere", gruppe="newsfeed"))
    for name in ("pr-tag", "andere"):
        wa.lauf_schreiben(name, "fehler", "kaputt " + name, [], True,
                          gestartet="2026-11-16T04:10:00Z", beendet="2026-11-16T04:10:00Z")
        wa.lauf_schreiben(name, "bericht", "Text", [{"kennung": "k"}], True,
                          gestartet="2026-11-16T04:20:00Z", beendet="2026-11-16T04:20:00Z")
    assert wt.main(["lage", "--gruppe", "newsfeed", "--kurz"],
                   zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 0
    assert capsys.readouterr().out.splitlines() == [
        "HANDLUNGSBEDARF",
        "andere · 1 offene Fälle · Liste: worker_tafel.py lage",
        "andere · FRÜHERER FEHLER · Lauf 2026-11-16 05:10 · kaputt andere"
        " · jüngster Lauf: bericht 2026-11-16 05:20",
        # E21: OFFEN-Zeilen entfallen; alle anderen Zeilen bleiben bytegleich.
        "Rest-Risiko: Ist der Chat geschlossen, feuert nichts; die Lage wird erst beim Öffnen sichtbar.",
    ]


def test_kurz_leere_ablage_ohne_anlage(plan):
    import ablage_zustand
    text = wt.lage(plan, gruppe="system", jetzt=JETZT, kurz=True)
    assert text.splitlines()[:2] == ["AUSGEBLIEBEN", "pr-tag · noch nie gelaufen · fällig 2026-11-16 05:00"]
    assert len(text.splitlines()) == 3     # E21: nur Rest-Risiko, kein offener Chat
    assert not Path(ablage_zustand.pfad("worker.sqlite")).exists()


def test_kurz_traegt_die_ideenzeile(plan):
    """E14b: `lage --kurz` nennt offene Ideen-Vorschlaege in genau einer Zeile."""
    wa.lauf_schreiben("pr-tag", "bericht", "Text", None, False,
                      gestartet="2026-11-16T04:20:00Z", beendet="2026-11-16T04:20:00Z",
                      vorschlaege=[{"schluessel": "pakete:p==1", "routine": "pakete",
                                    "titel": "Titel", "text": "Kerninhalt",
                                    "lauf_datum": "2026-11-16"}])
    zeilen = wt.lage(plan, jetzt=JETZT, kurz=True).splitlines()
    assert "IDEEN-VORSCHL\u00c4GE \u00b7 1 offen \u00b7 python scripts/worker_tafel.py ideen" in zeilen


def test_fruehere_fehler_nur_ueberdeckte_mit_juengstem_stand():
    for stunde, art, text in ((4, "fehler", "alt"), (5, "fehler", "neu"), (6, "fehler", "juengster")):
        schreibe("2026-11-16T0%d:00:00Z" % stunde, art=art, text=text)
    assert wa.fruehere_fehler("2026-11-16T04:00:00Z") == [
        {"routine": "pr-tag", "gestartet": "2026-11-16T0%d:00:00+00:00" % stunde, "body": text,
         "juengste_art": "fehler", "juengster_start": "2026-11-16T06:00:00+00:00"}
        for stunde, text in ((4, "alt"), (5, "neu"))]
    with pytest.raises(wa.WorkerFehler, match="ohne Zeitzone"):
        wa.fruehere_fehler("2026-11-16T04:00:00")


def test_kurz_routine_ohne_fehler(plan):
    schreibe("2026-11-16T04:10:00Z")
    schreibe("2026-11-16T04:20:00Z")
    text = wt.lage(plan, gruppe="system", jetzt=JETZT, kurz=True)
    assert text.splitlines()[0] == "Kein Handlungsbedarf, nichts ausgeblieben."
    assert "FEHLER" not in text and "letzter Lauf" not in text


def test_w13_fall_fix_reicht_nur_an_die_ablage_durch(monkeypatch, capsys):
    aufrufe = []
    monkeypatch.setattr(wt.ablage, "fall_fix",
                        lambda test, commit: aufrufe.append((test, commit)) or ("abc", "2026-11-20T12:00:00+00:00"))
    assert wt.main(["fall-fix", "t::a", "abc"]) == 0
    assert aufrufe == [("t::a", "abc")] and "Fix gesetzt" in capsys.readouterr().out
# E21 (#2818): ersetzt tests/test_worker_tafel.py::test_cockpit_ampel_echter_fachpfad[verspaetet-gelb]
@pytest.mark.parametrize("fall,ampel", [
    ("fehler", "rot"), ("kein_ergebnis", "rot"), ("fall", "gelb"),
    ("bericht", "gelb"), ("eingeschraenkt", "gelb"), ("ausgeblieben", "gelb"),
    ("verspaetet_offen", "gelb"), ("leer", "gruen"), ("laeuft", "gruen"),
])
def test_cockpit_ampel_echter_fachpfad(plan, fall, ampel):
    jetzt = JETZT
    if fall == "fehler":
        schreibe("2026-11-16T04:20:00Z", art="fehler")
    elif fall == "fall":
        schreibe("2026-11-16T04:20:00Z", faelle=[{"kennung": "offen", "text": "prüfen"}])
    elif fall == "bericht":
        schreibe("2026-11-16T04:20:00Z", handlung=True)
    elif fall == "eingeschraenkt":
        wa.lauf_schreiben("pr-tag", "bericht", "Text", [], False,
            gestartet="2026-11-16T04:20:00Z", beendet="2026-11-16T04:20:00Z", exit_code=0,
            eingeschraenkt=[{"quelle": "Probe", "grund": "nicht erreichbar", "auswirkung": "keine Zahl"}])
    elif fall in ("kein_ergebnis", "laeuft"):
        marke("2026-11-16T04:00:00Z")
        jetzt = datetime(2026, 11, 16, 9, 1, tzinfo=ZONE) if fall == "kein_ergebnis" else JETZT
    elif fall == "verspaetet_offen":
        marke("2026-11-16T07:00:00Z")
        jetzt = datetime(2026, 11, 16, 9, tzinfo=ZONE)
    elif fall == "leer":
        schreibe("2026-11-16T04:20:00Z")
    d = wt.lage_daten(plan, jetzt=jetzt)
    assert d["gesamt_ampel"] == ampel
    if fall in ("fehler", "kein_ergebnis", "fall", "bericht", "eingeschraenkt"):
        assert fall in {h["art"] for h in d["handlung"]}
    if fall in ("ausgeblieben", "verspaetet_offen", "laeuft"):
        assert d[fall]


def test_cockpit_text_bytegleich_und_json(plan, tmp_path, capsys):
    # Vollständiger Referenztext des alten Fachpfads, keine eigene Nachrechnung.
    schreibe("2026-11-16T04:20:00Z", art="fehler", text="Skript kaputt")
    erwartet = ("HANDLUNGSBEDARF\npr-tag · FEHLER · Skript kaputt\n"
        "pr-tag · letzter Lauf 2026-11-16 05:20 · fehler · Exit 1\n"
        # E21: nur die OFFEN-Zeilen entfallen aus der Referenz.
        "Rest-Risiko: Ist der Chat geschlossen, feuert nichts; die Lage wird erst beim Öffnen sichtbar.\n")
    pfad = datei(tmp_path, plan)
    assert wt.main(["lage"], zeitplan=pfad, jetzt=JETZT) == 0
    assert capsys.readouterr().out.encode("utf-8") == erwartet.encode("utf-8")
    assert wt.main(["lage", "--json"], zeitplan=pfad, jetzt=JETZT) == 0
    d = json.loads(capsys.readouterr().out)
    assert d == wt.lage_daten(plan, jetzt=JETZT)
    assert (wt.lage_text(d) + "\n").encode("utf-8") == erwartet.encode("utf-8")


@pytest.mark.parametrize("kurz", [False, True])
@pytest.mark.parametrize("gruppe", [None, "system", "newsfeed"])
@pytest.mark.parametrize("fall", ["leer", "fehler", "fall", "bericht", "ideen", "frueher", "marke"])
def test_rebase_text_bytegleich_origin_main(plan, kurz, gruppe, fall):
    """E4: feste Rebase-Referenztexte statt beweglichem origin/main und Kindprozess.

    Der Testname bleibt fuer die bestehenden Testkennungen erhalten.
    """
    if fall == "fehler":
        schreibe("2026-11-16T04:20:00Z", art="fehler", text="Skript kaputt")
    elif fall == "fall":
        schreibe("2026-11-16T04:20:00Z", faelle=[{"kennung": "offen", "text": "prüfen"}])
    elif fall == "bericht":
        schreibe("2026-11-16T04:20:00Z", handlung=True)
    elif fall == "ideen":
        wa.lauf_schreiben("pr-tag", "bericht", "Text", None, False,
            gestartet="2026-11-16T04:20:00Z", beendet="2026-11-16T04:20:00Z",
            vorschlaege=[{"schluessel": "pakete:p==1", "routine": "pakete",
                         "titel": "Titel", "text": "Kerninhalt", "lauf_datum": "2026-11-16"}])
    elif fall == "frueher":
        schreibe("2026-11-16T04:10:00Z", art="fehler", text="alt")
        schreibe("2026-11-16T04:20:00Z")
    elif fall == "marke":
        marke("2026-11-16T04:00:00Z")
    argumente = dict(gruppe=gruppe, jetzt=JETZT, kurz=kurz)
    # Festgeschriebener Textvertrag: keine zweite Implementierung als Referenz laden.
    kopf = {
        "leer": ["AUSGEBLIEBEN", "pr-tag · noch nie gelaufen · fällig 2026-11-16 05:00"],
        "fehler": ["HANDLUNGSBEDARF", "pr-tag · FEHLER · Skript kaputt"],
        "fall": ["HANDLUNGSBEDARF", *(
            ["pr-tag · 1 offene Fälle · Liste: worker_tafel.py lage"] if kurz else [
                "pr-tag · kennung: offen · text: prüfen · seit 2026-11-16 05:20",
                "Fall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt ROUTINE --kennung K` "
                "oder `--nr N --grund G [--detail D]` (Werte aus der Fall-Zeile oben)."]
        )],
        "bericht": ["HANDLUNGSBEDARF", "pr-tag · Text"],
        "ideen": ["Kein Handlungsbedarf, nichts ausgeblieben."],
        "frueher": (["HANDLUNGSBEDARF",
            "pr-tag · FRÜHERER FEHLER · Lauf 2026-11-16 05:10 · alt · jüngster Lauf: bericht 2026-11-16 05:20"]
            if kurz else ["Kein Handlungsbedarf, nichts ausgeblieben."]),
        "marke": ["Kein Handlungsbedarf, nichts ausgeblieben."],
    }
    zeilen = ["Kein Handlungsbedarf, nichts ausgeblieben."] if gruppe == "newsfeed" else list(kopf[fall])
    if fall == "ideen":
        zeilen.append("IDEEN-VORSCHLÄGE · 1 offen · python scripts/worker_tafel.py ideen")
    if gruppe != "newsfeed":
        if fall == "marke":
            zeilen += ["LÄUFT", "pr-tag · läuft · Start 2026-11-16 05:00 (Lauf-Frist 240 min)"]
        if not kurz:
            zeilen.append("pr-tag · noch nie gelaufen" if fall in ("leer", "marke") else
                          "pr-tag · letzter Lauf 2026-11-16 05:20 · %s · Exit %d" % (
                              "fehler" if fall == "fehler" else "bericht", int(fall == "fehler")))
    # E21: OFFEN-Zeilen entfallen; uebriger Referenztext unveraendert.
    zeilen.append("Rest-Risiko: Ist der Chat geschlossen, feuert nichts; die Lage wird erst beim Öffnen sichtbar.")
    erwartet = "\n".join(zeilen).encode("utf-8")
    daten = wt.lage_daten(plan, **argumente)
    assert wt.lage(plan, **argumente).encode("utf-8") == erwartet
    assert wt.lage_text(daten).encode("utf-8") == erwartet
    assert json.loads(json.dumps(daten, ensure_ascii=False)) == daten


def test_anleitung_tafel_befehle_sind_zitiert_auch_mit_leerzeichen_im_ort(plan, monkeypatch, tmp_path):
    """Runde 6: jeder Tafel-Befehl der Anleitung (lage, anleitung, fall-erledigt, Jetzt-Zeile) nennt den
    Skript-Pfad in Anfuehrungszeichen wie die Routine-Wecker; ein Ort mit Leerzeichen bleibt ein Befehl."""
    ort = (tmp_path / "Ort mit Leerzeichen").as_posix()
    monkeypatch.setenv("REPO_ROOT", ort)
    text = wt.anleitung(plan, "system")
    tafel = 'python "%s/scripts/worker_tafel.py"' % ort
    assert "KS-Worker:tafel · %s lage --gruppe system" % tafel in text
    assert "KS-Worker:erneuern · %s anleitung --gruppe system --erneuern" % tafel in text
    assert "`%s fall-erledigt ROUTINE --kennung K`" % tafel in text
    assert "Jetzt `%s lage --gruppe system` ausführen." % tafel in text
    assert "python %s/scripts/worker_tafel.py" % ort not in text


def test_werkstatt_wurzel_gibt_widerspruchsmeldung_auf_stderr_aus(tmp_path, capsys):
    """Runde 7. Faengt: verschluckte Widerspruchs-Meldung von `wurzeln.systemorte()` (KS_MAIN_ROOT gegen
    KS_SYSTEM_ORT). Faengt nicht: den Inhalt der Meldung (kommt aus `wurzeln`)."""
    ort, anderer = tmp_path / "ort", tmp_path / "anderer"
    ort.mkdir()
    anderer.mkdir()
    env = {"KS_SYSTEM_ORT": str(ort), "KS_MAIN_ROOT": str(anderer)}
    assert wt.werkstatt_wurzel(env=env) == anderer
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "KS_MAIN_ROOT" in err and "KS_SYSTEM_ORT" in err
    # ohne Widerspruch bleibt stderr leer
    wt.werkstatt_wurzel(env={"KS_SYSTEM_ORT": str(ort)})
    assert capsys.readouterr().err == ""


def test_wecker_hauptordner_folgt_der_meldung(tmp_path, capsys):
    """Runde 7. Faengt: `wecker_hauptordner` umgeht die Meldungs-Ausgabe von `werkstatt_wurzel`."""
    ort, anderer = tmp_path / "ort", tmp_path / "anderer"
    ort.mkdir()
    anderer.mkdir()
    wt.wecker_hauptordner(env={"KS_SYSTEM_ORT": str(ort), "KS_MAIN_ROOT": str(anderer)})
    assert "widerspricht" in capsys.readouterr().err


# ---------------------------------------------------------------- #3028 W3-E12: externer Eintrag in der Routinen-Übersicht
#
# Gefangener Fehler: GitHub-Aufruf beim Anzeigen; `ok` der Vorwoche als jüngster Stand; Zustand und Artefakt-Urteil
# vermischt; geänderte Ausgabe ohne Abschnitt `externe`; geänderte Ampel. Echte Wegwerf-Ablage (conftest), kein Netz.
EXTERN = {"name": "mutation-trend", "workflow": "ks-mutation-trend.yml", "cron": "41 1 * * 0", "zone": "UTC",
          "toleranz_min": 720, "seit": "2026-12-06", "aktiv": True}
E12_JETZT = datetime(2026, 12, 14, 12, tzinfo=ZONE)
E12_ZEILE = ("mutation-trend · extern · Termin %s · %s · Lauf %s · letztes Artefakt-Urteil: Lauf %s · %s · "
             "geprüft %s · gespeicherter Stand, nicht live")


def e12_plan(plan, **felder):
    return dict(plan, externe=[dict(EXTERN, **felder)])


def e12_reihe(termin, zustand, lauf_id, urteil, wann="2026-12-07T10:00:00+00:00"):
    with wa._verbindung(schreiben=True) as db:
        db.execute("INSERT OR REPLACE INTO runner_workflow_pruefung VALUES (?,?,?,?,?,?)",
                   (EXTERN["workflow"], termin, zustand, lauf_id, urteil, wann))


def test_e12_externe_zeile_zeigt_gespeicherten_stand_ohne_gh(plan, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("GitHub/Prozess beim Anzeigen")

    monkeypatch.setattr("subprocess.run", boom)
    monkeypatch.setattr("subprocess.Popen", boom)
    e12_reihe(20261206, "ok", 47633136908, "ok")
    erwartet = E12_ZEILE % (20261206, "ok", 47633136908, 47633136908, "ok", "2026-12-07 11:00")
    p = e12_plan(plan)
    daten = wt.lage_daten(p, None, E12_JETZT)
    assert erwartet in daten["zeilen"]
    eintrag = [r for r in daten["routinen"] if r["routine"] == "mutation-trend"]
    assert eintrag == [{"routine": "mutation-trend", "status": erwartet, "letzter_lauf": None, "art": "extern",
                        "exit": None, "eingeschraenkt": False}]
    assert erwartet in wt.lage(p, gruppe="system", jetzt=E12_JETZT)
    assert "mutation-trend" not in wt.lage(p, gruppe="newsfeed", jetzt=E12_JETZT)
    assert daten["gesamt_ampel"] == "gelb"      # pr-tag aus dem Fixture ist ausgeblieben; die Zeile ändert das nicht


def test_e12_externe_ohne_gespeicherten_termin_noch_nie_geprueft(plan):
    zeilen = wt.lage_daten(e12_plan(plan), None, E12_JETZT)["zeilen"]
    assert "mutation-trend · extern · noch nie geprüft" in zeilen
    e12_reihe(20261206, "läuft", 5, None)
    zeile = [z for z in wt.lage_daten(e12_plan(plan), None, E12_JETZT)["zeilen"] if z.startswith("mutation-trend")][0]
    assert zeile.endswith("Lauf 5 · noch kein Artefakt-Urteil · geprüft 2026-12-07 11:00 · gespeicherter Stand, nicht live")


def test_e12_externe_juengerer_termin_zustand_getrennt_vom_letzten_urteil(plan):
    e12_reihe(20261206, "ok", 47633136908, "ok")
    for zustand, lauf in (("ausgeblieben", None), ("fehlgeschlagen", 8), ("artefakt-fehler", 8), ("läuft", 8)):
        e12_reihe(20261213, zustand, lauf, None, "2026-12-14T09:00:00+00:00")
        zeilen = wt.lage_daten(e12_plan(plan), None, E12_JETZT)["zeilen"]
        assert E12_ZEILE % (20261213, zustand, "–" if lauf is None else lauf, 47633136908, "ok", "2026-12-14 10:00") in zeilen
    e12_reihe(20261213, "ok", 8, "ok", "2026-12-14 11:00:00+00:00")
    zeilen = wt.lage_daten(e12_plan(plan), None, E12_JETZT)["zeilen"]
    assert E12_ZEILE % (20261213, "ok", 8, 8, "ok", "2026-12-14 12:00") in zeilen


def test_e12_externe_inaktiv_ohne_abschnitt_und_ampel_unveraendert(plan):
    e12_reihe(20261206, "ausgeblieben", None, None)
    ohne = wt.lage_daten(plan, None, E12_JETZT)
    inaktiv = wt.lage_daten(e12_plan(plan, aktiv=False), None, E12_JETZT)
    aktiv = wt.lage_daten(e12_plan(plan), None, E12_JETZT)
    assert inaktiv == ohne and wt.lage(e12_plan(plan, aktiv=False), jetzt=E12_JETZT) == wt.lage(plan, jetzt=E12_JETZT)
    for feld in ("gesamt_ampel", "handlung", "ausgeblieben", "verspaetet_offen", "laeuft", "faelle", "fall_zahl"):
        assert aktiv[feld] == ohne[feld]
    assert len(aktiv["zeilen"]) == len(ohne["zeilen"]) + 1
    assert wt.lage_daten(e12_plan(plan), None, E12_JETZT, kurz=True)["zeilen"] == []
