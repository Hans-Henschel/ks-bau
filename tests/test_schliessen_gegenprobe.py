"""Eigene Tests zu `scripts/schliessen_gegenprobe.py` (SYS-ANGEBOT-03 E1, #2097): die 8 gemessenen Faelle als
eingebettete Kurzauszuege (ohne Netz), R5-Abgleich der Kennungen mit der Worker-Pruefliste, Form-Fehler,
Protokoll-Pfad des Anschlusses. Die abgenommenen Beispiele stehen in `test_beispiele_sys_angebot_03.py`."""
import datetime
import sys
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

import schliessen_gegenprobe as gp  # noqa: E402

HEUTE = datetime.date(2026, 11, 16)
TELEMETRIE = "LANDE-TELEMETRIE Ticket #1966: kein Pflicht-Testlauf."


def _t(*bodies):
    return {"title": "T", "body": "", "labels": [], "state": "OPEN",
            "comments": [{"author": {"login": "x"}, "body": b, "createdAt": "2026-11-13T10:00:00Z"} for b in bodies]}


def _urteil(*bodies):
    urteil, kennung, _ = gp.gegenprobe(_t(*bodies), HEUTE)
    return urteil, kennung


# --- die 8 gemessenen Faelle (Plan, Praxistest; Kurzauszuege) ---------------------------------------------------

@pytest.fixture
def marker_welt(tmp_path, monkeypatch):
    import json
    import worker_prueftermin as wp
    import worker_ablage as wa
    from datetime import datetime, timezone
    monkeypatch.setattr(wp, "ROOT", tmp_path)
    monkeypatch.setattr(gp, "_marker_jetzt", lambda: datetime(2026, 12, 15, 12, tzinfo=timezone.utc))
    rel = "docs/vorhaben/bau-system/571-test/BAUPLAN_Test.md"
    pfad = tmp_path / rel
    pfad.parent.mkdir(parents=True)
    text = "**Ticket:** #571\n## Ziel-Karte\n| **Prüftermin** | 2026-12-30 |\n"
    pfad.write_text(text, encoding="utf-8")
    plan = {"chats": {"system": {"ticket": 2388}, "newsfeed": {"ticket": 2389}},
            "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": "prueftermin", "gruppe": "system", "cron": "30 8 * * 2",
                          "seit": "2026-12-09", "aktiv": True, "lang": False, "befehl": "python worker_start.py prueftermin"}]}
    ziel = tmp_path / "docs/worker/zeitplan.json"
    ziel.parent.mkdir(parents=True)
    ziel.write_text(json.dumps(plan), encoding="utf-8")
    jetzt = datetime(2026, 12, 15, 9, tzinfo=timezone.utc)
    wa.lauf_schreiben("prueftermin", "bericht", "Text", [], False, gestartet=jetzt, beendet=jetzt)
    ticket = {"number": 571, "body": "", "comments": [{"body":
        "## Stand\nWartet auf Hans: Nichts\nPrüftermin bei Routine prueftermin: " + rel + " · 2026-12-30"}]}
    return ticket, pfad, ziel, plan


def marker_pruefen(welt, fehler=None):
    import json
    import worker_ablage as wa
    ticket, pfad, ziel, plan = welt
    if fehler == "pfad":
        pfad.rename(pfad.with_suffix(".verschoben"))
    elif fehler == "datum":
        pfad.write_text(pfad.read_text(encoding="utf-8").replace("2026-12-30", "2026-12-31"), encoding="utf-8")
    elif fehler == "unlesbar":
        pfad.write_text(pfad.read_text(encoding="utf-8").replace("2026-12-30", "setzt Hans"), encoding="utf-8")
    elif fehler == "fenster":
        ticket["comments"][0]["body"] = ticket["comments"][0]["body"].replace("2026-12-30", "2026-11-28")
        pfad.write_text(pfad.read_text(encoding="utf-8").replace("2026-12-30", "2026-11-28"), encoding="utf-8")
    elif fehler == "inaktiv":
        plan["routinen"][0]["aktiv"] = False
        ziel.write_text(json.dumps(plan), encoding="utf-8")
    elif fehler == "aktiv_fehlt":
        plan["routinen"][0].pop("aktiv")
        ziel.write_text(json.dumps(plan), encoding="utf-8")
    elif fehler == "lesemenge":
        neu = pfad.parents[4] / "BAUPLAN_Aussen.md"
        pfad.rename(neu)
        ticket["comments"][0]["body"] = ticket["comments"][0]["body"].replace(
            "docs/vorhaben/bau-system/571-test/BAUPLAN_Test.md", "BAUPLAN_Aussen.md")
    elif fehler == "fremd":
        ticket["number"] = 999
    elif fehler == "ausgeblieben":
        with wa._verbindung(schreiben=True) as db:
            db.execute("UPDATE laeufe SET gestartet='2026-12-01T09:00:00+00:00', beendet='2026-12-01T09:00:00+00:00'")
    elif fehler == "nie":
        # Routine ohne Lauf: vorhandene Wegwerf-Zeile umbenennen, keine Test-Loeschung.
        with wa._verbindung(schreiben=True) as db:
            db.execute("UPDATE laeufe SET routine='andere'")
    return gp.gegenprobe(ticket, datetime.date(2026, 12, 15))


def test_marker_mitten_im_satz_meldet_sperrgrund():
    # Fehler: der Hinweis nannte bei einem nicht alleinstehenden Marker keinen Grund.
    text = "Stand: Prüftermin bei Routine prueftermin: docs/BAUPLAN_Test.md · 2026-12-30"
    rest, grund, frei = gp.prueftermin_marker(text, 571)
    assert rest == text and frei is False
    assert "eigene Zeile" in grund


def test_marker_gueltig_gibt_frei(marker_welt):
    assert marker_pruefen(marker_welt)[0] == "durch"


def test_marker_archiv_ticket_hinter_stand_gibt_frei(marker_welt):
    # Fehler: E2-Bedingung 7 uebersah das Ticket hinter Stand im Archiv-Kopf.
    ticket, pfad, _, _ = marker_welt
    rel = "_archive/vorhaben/BAUPLAN_Test.md"
    ziel = pfad.parents[4] / rel
    ziel.parent.mkdir(parents=True)
    ziel.write_text(pfad.read_text(encoding="utf-8").replace(
        "**Ticket:** #571", "**Stand:** 2026-12-10 · **Ticket:** #571"), encoding="utf-8")
    ticket["comments"][0]["body"] = ticket["comments"][0]["body"].replace(
        "docs/vorhaben/bau-system/571-test/BAUPLAN_Test.md", rel)
    assert marker_pruefen(marker_welt)[0] == "durch"


def test_marker_falscher_pfad_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "pfad")[:2] == ("gesperrt", "S4")


def test_marker_falsches_datum_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "datum")[:2] == ("gesperrt", "S4")


def test_marker_datum_unlesbar_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "unlesbar")[:2] == ("gesperrt", "S4")


def test_marker_datum_vor_fenster_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "fenster")[:2] == ("gesperrt", "S4")


def test_marker_routine_inaktiv_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "inaktiv")[:2] == ("gesperrt", "S4")


def test_marker_routine_aktiv_fehlt_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "aktiv_fehlt")[:2] == ("gesperrt", "S4")


def test_marker_plan_ausserhalb_lesemenge_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "lesemenge")[:2] == ("gesperrt", "S4")


def test_marker_plan_fremdes_ticket_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "fremd")[:2] == ("gesperrt", "S4")


def test_marker_routine_ausgeblieben_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "ausgeblieben")[:2] == ("gesperrt", "S4")


def test_marker_routine_nie_gelaufen_sperrt(marker_welt):
    assert marker_pruefen(marker_welt, "nie")[:2] == ("gesperrt", "S4")


def test_marker_gegenprobe_echter_ticket_aufruf_uebergibt_nummer(marker_welt, monkeypatch):
    import ticket_sitzung as ts
    ticket = marker_welt[0]

    def lesen(*args):
        assert args[:2] == ("issue", "view")
        assert "number" in args[args.index("--json") + 1].split(",")
        return ticket

    monkeypatch.setattr(ts, "_lage_gh_json", lesen)  # GitHub-GET-Grenze
    monkeypatch.setattr(ts, "_angebote_gegenprobe_protokoll", lambda *a: None)  # kein externer Protokoll-Schreibweg
    angebote, fehler = ts._angebote_gegenprobe("1", {ts.ANGEBOT_SCHLIESSEN: ["571"]})
    assert fehler == [] and angebote == {ts.ANGEBOT_SCHLIESSEN: ["571"]}


def test_marker_gibt_andere_offene_messung_nicht_frei(marker_welt):
    marker_welt[0]["comments"][0]["body"] += "\nMessung offen"
    assert marker_pruefen(marker_welt)[:2] == ("gesperrt", "S4")


def test_fall_1966_stand_landungsbereit_dann_telemetrie_durch():
    stand = ("## Stand 2026-11-13 (ticket-1966)\nFertig: landungsbereit. W-ABW-1 gelandet. Logs lokal plan/_runtime/W-ABW-1_gegencheck_*.log\n"
             "Wartet auf Hans: Nichts\nAls Nächstes: Übergabe füllen und `landen`\n")
    assert _urteil(stand, TELEMETRIE) == ("durch", "")


@pytest.mark.parametrize("rolle", ["Mini", "Planer"])
def test_fall_1588_klammer_und_kennung_gesperrt_fail_closed(rolle):
    stand = ("## Stand 2026-11-13 (ticket-1588)\nFertig: angehalten.\nWartet auf Hans: Nichts\n"
             f"Als Nächstes: {rolle} #1358 entscheidet Abschluss (Antrag mit Refs, E12/E13 liegen bei #1358), danach archivieren und `weg 1588`\n")
    assert _urteil(stand)[0] == "gesperrt"


def test_fall_1972_entscheid_nichts_loest_offenen_stand_ab_durch():
    alt = "## Stand 2026-11-13 (ticket-1972)\nWartet auf Hans: Hans: zwei Formulierungen?\n"
    entscheid = "## Entscheid 2026-11-14 (ticket-1972)\nWortlaut: schärfen.\nWartet auf Hans: Nichts\n"
    assert _urteil(alt, entscheid) == ("durch", "")


def test_fall_2010_stopp_nicht_gelandet_dann_telemetrie_s5():
    assert _urteil("Stopp (5): nicht gelandet.\n", TELEMETRIE, TELEMETRIE) == ("gesperrt", "S5")


def test_fall_495_entscheid_bleibt_offen_sperrt_hinter_spaeterem_stand():
    entscheid = "## Entscheid 2026-11-13 (ticket-495)\n495 bleibt offen.\nWartet auf Hans: Nichts\n"
    stand = "## Stand 2026-11-14 (ticket-495)\nFertig: ok.\nWartet auf Hans: Nichts\n"
    assert _urteil(entscheid, stand) == ("gesperrt", "S2")


def test_fall_495_heutiger_stand_als_naechstes_nichts_fuer_d_bauen_gesperrt():
    stand = "## Stand 2026-11-14\nWartet auf Hans: Nichts\nAls Nächstes: nichts für D bauen\n"
    assert _urteil(stand)[0] == "gesperrt"


def test_fall_1750_stopp_mit_hans_frage_s2():
    stopp = "Stopp: Hans entscheidet: E2 trotzdem landen oder zurücknehmen.\n"
    assert _urteil("## Stand 2026-11-13\nWartet auf Hans: Nichts\n", stopp) == ("gesperrt", "S2")


def test_fall_1506_naechste_etappe_und_ablese_termin_s3_oder_s4():
    stand = ("## Stand 2026-11-12\nWartet auf Hans: Nichts\n"
             "Als Nächstes: W3-E2 sobald je Zelle 30 Läufe vorliegen; Ablese-Termin 2026-11-18\n")
    urteil, kennung = _urteil(stand)
    assert urteil == "gesperrt" and kennung in ("S3", "S4")


def test_fall_1882_messung_offen_dann_ruht_gesperrt_s4():
    stand = "## Stand 2026-11-13\nFertig: gelandet, Messung offen\nWartet auf Hans: Nichts\n"
    assert _urteil(stand) == ("gesperrt", "S4")
    assert _urteil("## Stand 2026-11-13\nFertig: gelandet\nWartet auf Hans: Nichts\nHans: ruht das Ticket.\n")[0] == "gesperrt"


# --- weitere Randfaelle ------------------------------------------------------------------------------------------

def test_wartet_offen_s2_und_wartet_zeile_fehlt_s5():
    assert _urteil("## Stand 1\nWartet auf Hans: Entscheid über X\n") == ("gesperrt", "S2")
    assert _urteil("## Stand 1\nFertig: ok.\n") == ("gesperrt", "S5")


@pytest.mark.parametrize("erledigt", [False, True])
def test_w2_benannter_grund_braucht_ausdrueckliche_erledigung(erledigt):
    alt = "## Stand\nWartet auf Hans: [frage-a] Welche Farbe?"
    stand = "## Stand\nWartet auf Hans: Nichts"
    if erledigt:
        stand += "\nErledigt: frage-a"
    urteil, kennung, beleg = gp.gegenprobe(_t(alt, stand), HEUTE)
    assert (urteil, kennung) == (("durch", "") if erledigt else ("gesperrt", "S2"))
    if not erledigt:
        assert "frage-a" in beleg and "Welche Farbe?" in beleg


@pytest.mark.parametrize("erledigt", [False, True])
def test_w2_alt_halt_aus_echtem_ticket_text(erledigt):
    stand = "## Stand\nWartet auf Hans: Nichts"
    if erledigt:
        stand += "\nErledigt: halt-lauf-1"
    ticket = _t(stand)
    ticket["body"] = "## Wartet auf Hans\nGraph-Abbruch lauf-1: Stopp (5) — Hans entscheidet"
    urteil, kennung, beleg = gp.gegenprobe(ticket, HEUTE)
    assert (urteil, kennung) == (("durch", "") if erledigt else ("gesperrt", "S2"))
    if not erledigt:
        assert "halt-lauf-1" in beleg and "Hans entscheidet" in beleg


def test_w2_wieder_offen_in_stand_notiz_sperrt_erneut():
    assert _urteil("## Stand\nWartet auf Hans: [a] Frage",
                   "## Stand\nWartet auf Hans: Nichts\nErledigt: a",
                   "## Stand\nWartet auf Hans: Nichts\nWieder offen: a") == ("gesperrt", "S2")
    assert gp._STAND_FELDER.match("Wieder offen: a")


def test_w2_reine_erledigung_ist_kein_traeger():
    assert _urteil("## Stand\nWartet auf Hans: [a] Frage", "Erledigt: a") == ("gesperrt", "S5")


@pytest.mark.parametrize("body", [None, "## Wartet auf Hans\nAlte Stand-Frage"])
def test_w2_ticket_stand_zaehlt_nicht_bei_gegenprobe(body):
    ticket = _t("## Stand\nWartet auf Hans: Nichts")
    ticket["body"] = body
    assert gp.gegenprobe(ticket, HEUTE)[0] == "durch"


def test_w2_nur_benannter_grund_im_traeger_nennt_kennung():
    urteil, kennung, beleg = gp.gegenprobe(_t("## Stand\nWartet auf Hans: [a] Frage"), HEUTE)
    assert (urteil, kennung) == ("gesperrt", "S2") and "[a]" in beleg


def test_datum_nach_heute_im_traeger_sperrt_s4_datum_davor_nicht():
    assert _urteil("## Stand 1\nFertig: Messung läuft bis 2026-12-01.\nWartet auf Hans: Nichts\n") == ("gesperrt", "S4")
    assert _urteil("## Stand 1\nFertig: Lauf vom 2026-11-01 ok.\nWartet auf Hans: Nichts\n")[0] == "durch"


def test_offen_abschnitt_als_ueberschrift_mit_folgezeilen_sperrt():
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\n## Offen\n- E2 bauen\n") == ("gesperrt", "S3")
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\nOffenbar alles gut.\n")[0] == "durch"      # kein Abschnitt


@pytest.mark.parametrize("fertig", ["E1 gelandet", "E1 gelandet. E2 gelandet.", "E1 ✅; E2 ✅", "Datei x_y.md angelegt"])
def test_erledigte_kennungen_und_dateinamen_sperren_nicht(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig)[0] == "durch"


@pytest.mark.parametrize("fertig", ["E2 noch nicht fertig", "Fertig sind E1, E2 offen"])
def test_nicht_erledigt_ausgewiesene_kennung_sperrt_s1(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig) == ("gesperrt", "S1")


@pytest.mark.parametrize("text", ["`landen 5`", "Übergabe.md füllen, landen und archivieren", "weg 12 aus anderem Ordner",
                                  "Ticket schließen und archivieren", "Hans entscheidet Abschluss"])
def test_enge_abschluss_formen_gehen_durch(text):
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\nAls Nächstes: %s\n" % text)[0] == "durch"


@pytest.mark.parametrize("text", ["landen und weiter beobachten", "E3", "landen (später)", "prüfen und landen"])
def test_alles_andere_in_als_naechstes_sperrt(text):
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\nAls Nächstes: %s\n" % text)[0] == "gesperrt"


def test_maschinenzeilen_zaehlen_nicht_als_inhalt():
    stand = "## Stand 1\nWartet auf Hans: Nichts\n"
    assert _urteil(stand, TELEMETRIE, "Graph-Lauf 2026-11-13: ok", "Wiederaufnahme bestätigt: ok") == ("durch", "")


def test_heute_none_nimmt_das_tagesdatum():
    assert gp.gegenprobe(_t("## Stand 1\nWartet auf Hans: Nichts\n"), None)[0] == "durch"


@pytest.mark.parametrize("ticket", [None, [], {}, {"comments": None}, {"comments": ["x"]}, {"comments": [{"body": None}]}])
def test_unlesbares_ticket_ist_ein_fehler_kein_durch(ticket):
    with pytest.raises(ValueError):
        gp.gegenprobe(ticket, HEUTE)


# --- R5: Kennungen stimmen mit der Worker-Pruefliste ueberein -----------------------------------------------------

def test_r5_kennungen_passen_zur_worker_pruefliste():
    import worker_vorschlaege as wv
    schliessen = set(wv.NEIN_KENNUNGEN[wv.ART_SCHLIESSEN])
    assert set(gp.KENNUNGEN) == schliessen | {"S5"}                          # S1-S4 = nein-Kennungen, S5 = unklar
    assert wv._SCHLIESSEN_UNKLAR.startswith("S5")
    for kennung in schliessen:
        assert wv._SCHLIESSEN_NEIN.count(kennung + " ") == 1
    # jede Kennung, die der Baustein liefern kann, ist eine der fuenf
    for ticket in ([], ["Stopp.\n"], ["## Stand 1\nWartet auf Hans: X\n"], ["## Stand 1\nWartet auf Hans: Nichts\nOffen: x\n"],
                   ["## Stand 1\nWartet auf Hans: Nichts\nFertig: E2 offen\n"], ["## Stand 1\nWartet auf Hans: Nichts\nruht\n"]):
        urteil, kennung = _urteil(*ticket)
        assert urteil == "gesperrt" and kennung in gp.KENNUNGEN


# --- Nachbesserung Audit: Abschnitte vollstaendig lesen, Dateiname ohne Pfad ist kein Pfad ----------------------

@pytest.mark.parametrize("zusatz", [
    "## Offene Punkte\n\n- Freigabe ausstehend\n",
    "Als Nächstes: landen\n- Integration implementieren\n",
    "Offen: landen\n\n- Freigabe ausstehend\n",
    "## Als Nächstes\n\n\n- E3 bauen\n",
    "Als Nächstes: Übergabe.md füllen\n\n- Messung ablesen\n",
], ids=["offene_punkte_leerzeile", "naechstes_folgezeile", "offen_inhalt_plus_leerzeile", "ueberschrift_mehrere_leerzeilen",
        "naechstes_leerzeile_folgezeile"])
def test_abschnitt_reicht_ueber_leerzeilen_und_folgezeilen(zusatz):
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\n" + zusatz)[0] == "gesperrt"


def test_abschnitt_endet_am_naechsten_feld_kopf():
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\nOffen: nichts\nFertig: ok.\n")[0] == "durch"


def test_dateiname_ohne_pfad_ist_kein_pfad_e2_md_offen_sperrt():
    assert _urteil("## Stand 1\nFertig: E2.md offen\nWartet auf Hans: Nichts\n") == ("gesperrt", "S1")


def test_pfad_in_backticks_und_mit_trenner_bleibt_ausgenommen():
    stand = "## Stand 1\nFertig: Datei `W-ABW-1_gegencheck_*` und plan/_runtime/W-ABW-1_x.log.\nWartet auf Hans: Nichts\n"
    assert _urteil(stand)[0] == "durch"


# --- Nachbesserung Audit Runde 2 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("zusatz", [
    "## Offen\nFreigabe: ausstehend\n",
    "Als Nächstes: landen\nRest: Doku nachziehen\n",
    "Offene Frage: Freigabe?\n",
    "**Offene Punkte**\n- Freigabe\n",
    "Fertig: ok, Messung noch offen\n",
], ids=["offen_mit_unbekanntem_feld", "naechstes_mit_unbekanntem_feld", "offene_frage_singular", "fette_ueberschrift",
        "messung_noch_offen"])
def test_runde2_unbekannte_feldkoepfe_gehoeren_zum_abschnitt_und_namensvarianten(zusatz):
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\n" + zusatz)[0] == "gesperrt"


def test_runde2_bekannter_feldkopf_beendet_den_abschnitt():
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\nOffen: nichts\nPR: keiner\n")[0] == "durch"


@pytest.mark.parametrize("wortlaut", ["Der Beschluss ist nicht ausdrücklich aufgehoben", "kein Grund zu schließen"])
def test_runde2_verneinung_im_satz_hebt_bleibt_offen_nicht_auf(wortlaut):
    bodies = ["## Entscheid 1\n495 bleibt offen.\nWartet auf Hans: Nichts\n", "## Stand 2\nWartet auf Hans: Nichts\n",
              "## Entscheid 3\nWortlaut: %s\nWartet auf Hans: Nichts\n" % wortlaut]
    assert _urteil(*bodies) == ("gesperrt", "S2")


@pytest.mark.parametrize("zusatz", ["Blocker: Freigabe fehlt\n", "Fertig: weiter sobald Hans zustimmt\n"])
def test_runde2_blocker_und_sobald_im_ganzen_traeger_sperren(zusatz):
    assert _urteil("## Stand 1\nWartet auf Hans: Nichts\n" + zusatz)[0] == "gesperrt"
    assert _urteil("## Stand 1 Stopp (5)\nWartet auf Hans: Nichts\n")[0] == "gesperrt"


def test_runde2_echte_formen_von_1966_mit_ascii_uebergabe_und_nur_im_ordner_bleiben_durch():
    stand = ("## Stand 2026-11-13 (ticket-1966) — landungsbereit\nFertig: gebaut.\nAls Nächstes: Uebergabe.md füllen und `landen 1966`.\n"
             "Nur im Ordner (nicht committet): keine\nLäuft noch: nichts\nPR: keiner\nWartet auf Hans: Nichts\n")
    assert _urteil(stand, TELEMETRIE) == ("durch", "")


# --- Nachbesserung Audit Runde 3: positive enge Formen --------------------------------------------------------------

STAND0 = "## Stand 1\nWartet auf Hans: Nichts\n"


@pytest.mark.parametrize("fertig", ["E1 gelandet. E2 wird erst nach Freigabe fertig.", "E1 gelandet, E2 fertig nach Freigabe"])
def test_runde3_kennung_nur_in_enger_erledigt_form(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig) == ("gesperrt", "S1")


@pytest.mark.parametrize("fertig", ["E1 gelandet.", "E1, E2 gelandet", "E1/E2 erledigt", "E1 gelandet und E2 gemergt", "✅ E1"])
def test_runde3_enge_erledigt_formen_gehen_durch(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig)[0] == "durch"


def test_runde3_unterueberschrift_gehoert_zum_abschnitt():
    assert _urteil(STAND0 + "## Offen\n### Freigabe\nGenehmigung ausstehend\n") == ("gesperrt", "S3")
    assert _urteil(STAND0 + "## Offen\n### Freigabe\nGenehmigung ausstehend\n## Fertig\nok\n") == ("gesperrt", "S3")
    assert _urteil(STAND0 + "## Offen\n## Rest\nGenehmigung ausstehend\n")[0] == "durch"      # gleiche Ebene beendet


@pytest.mark.parametrize("wortlaut", ["Ticket erst nach der Messung schließen.", "Ticket schließen, wenn Hans zustimmt.",
                                      "bleibt offen ist aufgehoben, sobald E2 landet."])
def test_runde3_bedingte_aufhebung_hebt_nicht_auf(wortlaut):
    bodies = ["## Entscheid 1\n495 bleibt offen.\nWartet auf Hans: Nichts\n", STAND0,
              "## Entscheid 3\nWortlaut: %s\nWartet auf Hans: Nichts\n" % wortlaut]
    assert _urteil(*bodies)[0] == "gesperrt"


@pytest.mark.parametrize("wortlaut", ["Ticket schließen.", "Ticket kann jetzt geschlossen werden.", "bleibt offen ist aufgehoben."])
def test_runde3_enge_aufhebung_hebt_auf(wortlaut):
    bodies = ["## Entscheid 1\n495 bleibt offen.\nWartet auf Hans: Nichts\n", STAND0,
              "## Entscheid 3\nWortlaut: %s\nWartet auf Hans: Nichts\n" % wortlaut]
    assert _urteil(*bodies)[0] == "durch"


# --- Nachbesserung Audit Runde 4 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("fertig", ["`E1/E2` offen", "`E1` offen", "`W-ABW-1` offen"])
def test_runde4_kennungsliste_in_backticks_ist_kein_pfad(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig) == ("gesperrt", "S1")


def test_runde4_fragesatz_hebt_nicht_auf():
    bodies = ["## Entscheid 1\n495 bleibt offen.\nWartet auf Hans: Nichts\n", STAND0,
              "## Entscheid 3\nWortlaut: Ticket schließen?\nWartet auf Hans: Nichts\n"]
    assert _urteil(*bodies) == ("gesperrt", "S2")
    bodies[2] = bodies[2].replace("?", ".")
    assert _urteil(*bodies)[0] == "durch"


# --- Nachbesserung Audit Runde 5 ---------------------------------------------------------------------------------

def _mit_entscheid(wortlaut):
    return ["## Entscheid 1\n495 bleibt offen.\nWartet auf Hans: Nichts\n", STAND0,
            "## Entscheid 3\nWortlaut: %s\nWartet auf Hans: Nichts\n" % wortlaut]


def test_runde5_aufhebung_mit_weiterem_satz_hebt_nicht_auf():
    assert _urteil(*_mit_entscheid("Ticket schließen. Aber erst nach Freigabe.")) == ("gesperrt", "S2")
    assert _urteil(*_mit_entscheid("Ticket schließen."))[0] == "durch"


def test_runde5_aufhebung_mit_echten_zusatzfeldern_nach_dem_wortlaut():
    bodies = _mit_entscheid("Ticket schließen.")
    bodies[2] = bodies[2].replace("Wartet auf Hans", "Folge: Halt 5 aufgehoben\nWartet auf Hans")
    assert _urteil(*bodies)[0] == "durch"


@pytest.mark.parametrize("wert", ["Nichts entschieden, Freigabe ausstehend", "Nichts, außer X", "Nichts mehr offen"])
def test_runde5_wartet_wert_muss_ganz_nichts_sein(wert):
    assert _urteil("## Stand 1\nWartet auf Hans: %s\n" % wert) == ("gesperrt", "S2")


@pytest.mark.parametrize("wert", ["Nichts", "nichts.", "—", "-", "**Nichts**"])
def test_runde5_wartet_wert_nichts_in_formen_ist_erledigt(wert):
    assert _urteil("## Stand 1\nWartet auf Hans: %s\n" % wert)[0] == "durch"


@pytest.mark.parametrize("fertig,erwartet", [("E1 gelandet sowie E2 gelandet", "durch"), ("E1 gelandet während E2 gelandet", "durch"),
                                             ("E1 gelandet sowie E2 offen", "gesperrt")])
def test_runde5_verbinder_sowie_waehrend(fertig, erwartet):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig)[0] == erwartet


# --- Nachbesserung Audit Runde 6 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("fertig", ["gelandet, Messung läuft noch", "Messung steht aus", "Ablesung am Montag", "wir messen weiter"])
def test_runde6_jede_messung_im_traeger_sperrt_s4(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig) == ("gesperrt", "S4")


@pytest.mark.parametrize("fertig", ["Messung abgeschlossen", "Messung bestanden.", "Messung abgelesen (12,5)"])
def test_runde6_enge_messung_erledigt_form_geht_durch(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig)[0] == "durch"


def test_runde6_kennung_mit_schraegstrich_ohne_endung_ist_kein_pfad():
    assert _urteil("## Stand 1\nFertig: E2/offen\nWartet auf Hans: Nichts\n") == ("gesperrt", "S1")


@pytest.mark.parametrize("fertig", ["weitergemessen", "die abgelesenen Werte", "Werte abgelesen"])
def test_runde7_messung_als_teilwort_sperrt_s4(fertig):
    assert _urteil("## Stand 1\nFertig: %s\nWartet auf Hans: Nichts\n" % fertig) == ("gesperrt", "S4")
