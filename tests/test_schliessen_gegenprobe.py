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
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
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
    lauf_id = wa.lauf_schreiben("prueftermin", "bericht", "Text", [], False, gestartet=jetzt, beendet=jetzt)
    ticket = {"number": 571, "body": "", "comments": [{"body":
        "## Stand\nWartet auf Hans: Nichts\nPrüftermin bei Routine prueftermin: " + rel + " · 2026-12-30"}]}
    ticket["_test_lauf_id"] = lauf_id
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
            db.execute("UPDATE laeufe SET gestartet='2026-12-01T09:00:00+00:00', beendet='2026-12-01T09:00:00+00:00' WHERE id=?", (ticket["_test_lauf_id"],))
    elif fehler == "nie":
        # Routine ohne Lauf: vorhandene Wegwerf-Zeile umbenennen, keine Test-Loeschung.
        with wa._verbindung(schreiben=True) as db:
            db.execute("UPDATE laeufe SET routine='andere' WHERE id=?", (ticket["_test_lauf_id"],))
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
    # Runde 2 T-E3-8 / E3 Beispiel 4: unbekannte Historie warnt, sperrt aber nicht allein.
    historie = [("2026-11-12T00:00:00Z", "Alte Stand-Frage" if body else None)]
    assert gp.gegenprobe(ticket, HEUTE, historie=historie)[0] == "durch"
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


# --- #5107: Auto-Stand (FERTIG-Meldung), Anker, Luecke, Geklaert/Erledigt -----------------------------------------
# Plan `_runtime/5107/BAUPLAN_5107.md` §6. Reine Objekt-Eingabe; nachzug nur ueber die gefaelschte gh-Naht
# `_ticket_kommentar` (kein Netz, kein echtes gh). Testgrenze: gefangen wird Form/Zuordnung, nicht die inhaltliche
# Wahrheit eines Geklaert-Satzes (Erklaerung der Sitzung, wie ein Hand-Stand heute).

REPO5107 = "https://github.com/Hans-Henschel/kalter-stern"
PR5107 = REPO5107 + "/pull/5027"
NR5107 = 5107
HEUTE5107 = datetime.date(2026, 12, 19)


def _u5107(nr, cid):
    return "%s/issues/%s#issuecomment-%s" % (REPO5107, nr, cid)


def _k5107(cid, body):
    return {"body": body, "url": _u5107(NR5107, cid)}


def _auto5107(cid, extra=(), befunde="keine"):
    zeilen = ["## Stand 2026-12-19 (ticket-%d) — fertig gemeldet" % NR5107, "Quelle: FERTIG-Meldung (nachzug)",
              "Fertig: Reparatur gelandet.", "Belege: " + PR5107, "Befunde: " + befunde]
    zeilen += list(extra)
    zeilen.append("Wartet auf Hans: Nichts")
    return _k5107(cid, "\n".join(zeilen))


def _hand5107(cid, koerper):
    return _k5107(cid, "## Stand 2026-12-19 (ticket-%d)\n%s" % (NR5107, koerper))


def _gk5107(cid, satz, nr=NR5107):
    return "Geklärt: %s · %s" % (_u5107(nr, cid), satz)


def _v5107(*kommentare):
    ticket = {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN",
              "comments": list(kommentare)}
    urteil, kennung, _ = gp.gegenprobe(ticket, HEUTE5107)
    return urteil, kennung


HINWEIS5107 = "Hinweis vom Planer (#4565): Tests rot."
GRUEN5107 = ("PRAXIS-LAUF GRUEN commit=" + "b" * 40 + " datum=2026-12-19 art=code\n"
             "- tests · exit 0 · 1.000 s · gruen\nGesamtdauer: 1.000 s")
LANDE5107 = "LANDE-TELEMETRIE Ticket #5107: gelandet in " + PR5107 + "."


def test_5107_t1_praxis_gruen_nach_handstand():
    # Fehler, den nur dieser Test faengt: PRAXIS-LAUF GRUEN hinter dem Hand-Stand war Traeger und sperrte S5 (Plan §2).
    assert _v5107(_hand5107(1, "Wartet auf Hans: Nichts"), _k5107(2, GRUEN5107)) == ("durch", "")


def test_5107_t2_hinweis_vor_landung_sperrt():
    # K1: der Auto-Stand ueberdeckte den freien Hinweis "Tests rot" (heute durch); neu bleibt er eine offene Luecke.
    assert _v5107(_k5107(1, HINWEIS5107), _k5107(2, LANDE5107), _auto5107(3)) == ("gesperrt", "S5")


def test_5107_t3_offener_anker_sperrt():
    # K2: `Offen:` im Hand-Stand wurde vom Auto-Stand ueberdeckt (heute durch); neu sperrt der Anker mit S3.
    assert _v5107(_hand5107(1, "Offen: Fehlerbehebung\nWartet auf Hans: Nichts"), _auto5107(2)) == ("gesperrt", "S3")


def test_5107_t4_geklaert_hinweis_durch():
    assert _v5107(_k5107(1, HINWEIS5107), _k5107(2, LANDE5107),
                  _auto5107(3, [_gk5107(1, "Fix in PR #5027 gelandet: " + PR5107)])) == ("durch", "")


def test_5107_t5_geklaert_anker_durch():
    assert _v5107(_hand5107(1, "Offen: Fehlerbehebung\nWartet auf Hans: Nichts"),
                  _auto5107(2, [_gk5107(1, "Fehlerbehebung gelandet in " + PR5107)])) == ("durch", "")


def test_5107_t6_s2_anker_nicht_klaerbar():
    assert _v5107(_hand5107(1, "Wartet auf Hans: Frage?"),
                  _auto5107(2, [_gk5107(1, "beantwortet in " + PR5107)])) == ("gesperrt", "S2")


def test_5107_t7_erledigt_benannter_grund():
    stopp = _k5107(1, "Stopp (5): Tests rot im Tor.\nWartet auf Hans: [halt-x] Tests rot")
    assert _v5107(stopp, _auto5107(2)) == ("gesperrt", "S2")
    assert _v5107(stopp, _auto5107(3, ["Erledigt: halt-x"])) == ("durch", "")


def test_5107_t8_geklaert_falsche_url():
    hinweis = _k5107(1, HINWEIS5107)
    satz = "Fix in " + PR5107
    fremd = _auto5107(2, [_gk5107(1, satz, nr=9999)])                       # fremdes Ticket
    unbekannt = _auto5107(2, [_gk5107(777, satz)])                          # keine Kommentar-ID dieses Tickets
    leer = _auto5107(2, ["Geklärt: %s · " % _u5107(NR5107, 1)])             # leerer Satz
    unlesbar = _auto5107(2, ["Geklärt: kein Link · " + satz])
    for auto in (fremd, unbekannt, leer, unlesbar):
        assert _v5107(hinweis, auto) == ("gesperrt", "S5")


def test_5107_t9_pruefer_hinweis_link():
    pruefer = _k5107(1, "Prüfer-Hinweise ungesichtet · Graph-Lauf L · A: Form · 3")
    assert _v5107(pruefer, _auto5107(2, [_gk5107(1, "gesichtet")])) == ("gesperrt", "S3")
    assert _v5107(pruefer, _auto5107(3, [_gk5107(1, "Sichtung C/C/D in " + REPO5107 + "/pull/4843")])) == ("durch", "")


def test_5107_t10_halt_protokoll_stellungen():
    kopf = "## Halt-Protokoll 2026-12-19 (ticket-5107) — sitzung · "
    abhaken = "## Halt-Abhaken 2026-12-19 (ticket-5107) — Zeile 50 · "
    semi, aus = _k5107(50, kopf + "semi"), _k5107(50, kopf + "aus")
    assert _v5107(semi, _auto5107(2)) == ("gesperrt", "S5")
    assert _v5107(semi, _k5107(3, abhaken + "abgehakt"), _auto5107(4)) == ("durch", "")
    assert _v5107(semi, _k5107(3, abhaken + "mitgeschlossen"), _auto5107(4)) == ("durch", "")
    assert _v5107(semi, _k5107(3, abhaken + "weitergereicht an #12"), _auto5107(4)) == ("gesperrt", "S5")
    assert _v5107(aus, _auto5107(2)) == ("durch", "")
    assert _v5107(aus, _k5107(3, abhaken + "zurückgeholt"), _auto5107(4)) == ("gesperrt", "S5")
    # Abhaken einer ANDEREN Zeile klaert das semi nicht.
    assert _v5107(semi, _k5107(3, abhaken.replace("Zeile 50", "Zeile 51") + "abgehakt"), _auto5107(4)) == ("gesperrt", "S5")


def test_5107_t11_geklaert_satz_wortsperre():
    hinweis = _k5107(1, HINWEIS5107)
    assert _v5107(hinweis, _auto5107(2, [_gk5107(1, "Stopp war Infrastruktur, " + PR5107)])) == ("gesperrt", "S2")
    assert _v5107(hinweis, _auto5107(3, [_gk5107(1, "behoben sobald gemergt: " + PR5107)])) == ("gesperrt", "S4")


def test_5107_t12_handstand_hinter_hinweis():
    # Absicherung (gruen auch alt): ohne Auto-Stand bleibt der Hand-Stand Traeger, S1-S4 nicht weicher.
    assert _v5107(_k5107(1, HINWEIS5107), _hand5107(2, "Wartet auf Hans: Nichts")) == ("durch", "")
    assert _v5107(_k5107(1, HINWEIS5107), _hand5107(2, "Offen: X\nWartet auf Hans: Nichts")) == ("gesperrt", "S3")


# --- nachzug (E1): Schreibweg mit gefaelschter gh-Naht; echte GitHub-Latenz bleibt ungemessen ------------------------

def _nachzug_welt(tmp_path, monkeypatch, antwort="geschrieben"):
    import types
    import datetime as datetime_mod
    import nachzug

    class _Datum(datetime_mod.date):
        @classmethod
        def today(cls):        # V3-Uhr: Kopf-Datum = HEUTE5107; sonst rotiert Mitternacht den Test (H3, Assert auf reale Uhr)
            return datetime_mod.date(2026, 12, 19)

    uhr = types.ModuleType("datetime_test")
    uhr.__dict__.update(datetime_mod.__dict__)
    uhr.date = _Datum
    monkeypatch.setattr(nachzug, "datetime", uhr)
    ordner = tmp_path / "5107"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text("# Auftrag zu Ticket #5107: Probe\n\n## Erster Schritt\nStarter-Ticket: #4565\n",
                                       encoding="utf-8")
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(tmp_path / "merk"))
    ruefe = []

    def fake(ordner_, cwd, betreff, koerper, fehler=None, *, kopf=None, nr=None):
        ruefe.append({"nr": nr, "betreff": betreff, "koerper": koerper, "kopf": kopf})
        return antwort if nr is None else "geschrieben"        # nur der Auto-Stand (eigenes Ticket) scheitert

    monkeypatch.setattr(nachzug, "_ticket_kommentar", fake)

    # Die neue GitHub-Planer-Lesung findet keine Zeile; Starter-Ticket bleibt Ziel.
    def issue_lesen(befehl, **kwargs):
        assert befehl[1:] == ["issue", "view", "5107", "--repo",
                              "Hans-Henschel/kalter-stern", "--json", "body"]
        return nachzug.subprocess.CompletedProcess(befehl, 0, stdout='{"body": ""}')

    monkeypatch.setattr(nachzug.subprocess, "run", issue_lesen)
    return nachzug, ordner, ruefe


def _bericht5107(extra=""):
    return ("FERTIG: Reparatur gelandet.\nErgebnis: Gegenprobe sperrt gelandete Tickets nicht mehr.\n"
            "Befunde: keine\nBelege: " + PR5107 + "\n" + extra)


def test_5107_t13_nachzug_fertig_auto_stand(tmp_path, monkeypatch):
    nachzug, ordner, ruefe = _nachzug_welt(tmp_path, monkeypatch)
    geklaert = _gk5107(1, "Fix in " + PR5107)
    bericht = _bericht5107(geklaert + "\nErledigt: halt-x\nOffen: nichts mehr\n")
    assert nachzug._mini_melden(ordner, "s-t13", "FERTIG", bericht, False) is None
    auto = [r for r in ruefe if r["koerper"].startswith("## Stand ")]
    assert len(auto) == 1 and auto[0]["nr"] is None and auto[0]["kopf"] == "" and auto[0]["betreff"] == ""
    text = auto[0]["koerper"]
    assert "Quelle: FERTIG-Meldung (nachzug)" in text and "Wartet auf Hans: Nichts" in text
    assert geklaert in text and "Erledigt: halt-x" in text and "Offen: nichts mehr" in text
    # Merker gegen Doppel: derselbe Bericht noch einmal schreibt keinen zweiten Auto-Stand.
    assert nachzug._mini_melden(ordner, "s-t13", "FERTIG", bericht, True) is None
    assert len([r for r in ruefe if r["koerper"].startswith("## Stand ")]) == 1
    # Nur FERTIG schreibt: BLOCKER/ENTSCHEIDUNG/ZWISCHENSTAND nicht.
    ruefe.clear()
    for marke in ("BLOCKER", "ENTSCHEIDUNG", "ZWISCHENSTAND"):
        nachzug._mini_melden(ordner, "s-t13-" + marke, marke, marke + ": Text.", False)
    assert not [r for r in ruefe if "Quelle: FERTIG-Meldung (nachzug)" in r["koerper"]]
    assert "ZWISCHENSTAND" not in nachzug.MELDE_MARKEN


def test_5107_t13_nachzug_schreibfehler_laut(tmp_path, monkeypatch):
    nachzug, ordner, ruefe = _nachzug_welt(tmp_path, monkeypatch, antwort="nicht geschrieben (gh endet mit 1)")
    art, inhalt = nachzug._mini_melden(ordner, "s-t13b", "FERTIG", _bericht5107(), False)
    assert art == "fehler" and "Abschluss-Stand" in inhalt and "S5" in inhalt


def test_5107_t13_nachzug_geklaert_form_hinweis(tmp_path, monkeypatch):
    nachzug, ordner, ruefe = _nachzug_welt(tmp_path, monkeypatch)
    schlecht = "Geklärt: %s · gesichtet" % _u5107(NR5107, 1)
    bericht = _bericht5107(schlecht + "\n")
    assert nachzug._geklaert_hinweise(bericht) and "Beleg-Link" in nachzug._geklaert_hinweise(bericht)[0]
    assert nachzug._geklaert_hinweise(_bericht5107(_gk5107(1, "Fix " + PR5107) + "\n")) == []
    assert nachzug._mini_melden(ordner, "s-t13c", "FERTIG", bericht, False) is None       # Hinweis, kein Block
    assert schlecht in [r for r in ruefe if r["koerper"].startswith("## Stand ")][0]["koerper"]


@pytest.mark.parametrize("geaendert", [False, True])
def test_T_E3_13_luecke_und_schliessen_gleicher_anker(geaendert):
    """T14 prueft nur Lesen; T6 nur die Gegenprobe, nicht nachtraegliche Abschnittsaenderung."""
    anker = _hand5107(1, "Wartet auf Hans: Nichts")
    anker["createdAt"] = anker["updatedAt"] = "2026-12-18T12:00:00Z"
    body = "Neue Frage" if geaendert else "Alte Frage"
    historie = [("2026-11-06T00:00:00Z", "Alte Frage"), ("2026-12-19T00:00:00Z", body)]
    ticket = dict(_ticket5107(anker), body="## Wartet auf Hans\n" + body)
    zeilen = gp.luecke_vorlagen(ticket, HEUTE5107, historie=historie)
    mit_auto = dict(ticket, comments=ticket["comments"] + [_auto5107(2)])
    urteil = gp.gegenprobe(mit_auto, HEUTE5107, historie=historie)
    assert urteil[:2] == (("gesperrt", "S2") if geaendert else ("durch", ""))
    assert any("Anker-Probe: " + ("gesperrt S2" if geaendert else "durch") in z for z in zeilen)
    if geaendert:
        assert any("Offener Grund" in z and "Neue Frage" in z for z in zeilen)
        assert any("Hans" in z and "Stand" in z for z in zeilen)
        assert not any("Erledigt:" in z for z in zeilen)  # freie Frage hat keine Kennung.
    else:
        assert not any("Offener Grund" in z for z in zeilen)


def test_T_E3_13_luecke_beruecksichtigt_erledigung_nach_anker():
    """Anker wie _auto_urteil mit danach pruefen; T7 prueft nur Schliessen."""
    anker = _hand5107(1, "Wartet auf Hans: [frage-a] Welche Farbe?")
    erledigt = _k5107(2, "Erledigt: frage-a")
    ticket = _ticket5107(anker, erledigt)
    zeilen = gp.luecke_vorlagen(ticket, HEUTE5107)
    assert any("Anker-Probe: durch" in z for z in zeilen)
    assert not any("Offener Grund" in z for z in zeilen)
    # Die reine Erledigt-Zeile ist ein eigener Luecken-Kommentar (S5), kein Hand-Traeger;
    # sie wird zusaetzlich belegt geklaert, ohne die S2-/Anker-Pruefung zu ersetzen.
    auto = _auto5107(3, [_gk5107(2, "Antwort belegt in " + PR5107)])
    assert gp.gegenprobe(_ticket5107(anker, erledigt, auto), HEUTE5107)[0] == "durch"


@pytest.mark.parametrize("wert", ["-", "—", "Nichts.", "Welche Farbe?"])
def test_T_E3_14_luecke_freie_zeile_wie_gegenprobe(wert):
    """T-E3-13 prueft Abschnittshistorie, nicht leere freie Kommentar-Werte."""
    ticket = _ticket5107(_hand5107(1, "Wartet auf Hans: " + wert))
    zeilen = gp.luecke_vorlagen(ticket, HEUTE5107)
    urteil = gp.gegenprobe(ticket, HEUTE5107)
    offen = wert == "Welche Farbe?"
    assert any("Offener Grund" in z for z in zeilen) == offen
    assert urteil[:2] == (("gesperrt", "S2") if offen else ("durch", ""))
    if offen:
        assert any(wert in z and "Offener Grund" in z for z in zeilen)
        assert wert in urteil[2]


@pytest.mark.parametrize("wert", ["-", "—", "Nichts."])
def test_T_E3_16_luecke_nennt_benannten_leerwert(wert):
    """Nachbar T-E3-14 hat keine Kennung; benannte Gruende brauchen ausdrueckliche Erledigung."""
    ticket = _ticket5107(_hand5107(1, "Wartet auf Hans: [frage-a] " + wert))
    assert gp.gegenprobe(ticket, HEUTE5107)[:2] == ("gesperrt", "S2")
    zeilen = gp.luecke_vorlagen(ticket, HEUTE5107)
    assert "Offener Grund [frage-a]: " + wert in zeilen
    assert "  Erledigt: frage-a" in zeilen


@pytest.mark.parametrize("historie", [None, [
    ("2026-11-06T00:00:00Z", "Alte Frage"), ("2026-12-19T00:00:00Z", "Neue Frage"),
]])
def test_T_E3_14_luecke_abschnitt_nur_mit_sperrwirkung(historie):
    """T-E3-13 hat Hand-Anker mit Historie, nicht einen freien Abschnitt neben Auto-Stand."""
    anker = _auto5107(1)
    anker["createdAt"] = anker["updatedAt"] = "2026-12-18T12:00:00Z"
    ticket = dict(_ticket5107(anker), body="## Wartet auf Hans\nNeue Frage")
    zeilen = gp.luecke_vorlagen(ticket, HEUTE5107, historie=historie)
    urteil = gp.gegenprobe(ticket, HEUTE5107, historie=historie)
    assert any("Offener Grund" in z for z in zeilen) == (historie is not None)
    assert urteil[:2] == (("gesperrt", "S2") if historie is not None else ("durch", ""))


@pytest.mark.parametrize("kaputt", [
    {"body": "", "comments": []},
    ["kein Objekt"],
    {"number": NR5107, "body": "", "comments": [{"body": 7}]},
])
@pytest.mark.parametrize("weg", ["angebote", "luecke"])
def test_T_E3_15_kaputte_antwort_bleibt_lokal(monkeypatch, capsys, kaputt, weg):
    """T14 treibt nur gueltiges luecke; Angebots-Test prueft Sperrurteil, nicht kaputte Antworten."""
    import types
    import ticket_sitzung as ts

    gut = _ticket5107(_hand5107(1, "Wartet auf Hans: Nichts"))
    gelesen, historien = [], []

    def lesen(*args):
        gelesen.append(args[2])
        return kaputt if args[2] == "1" else gut

    original = ts.wartet_marke.historie_fuer

    def historie(*args):
        historien.append(args[1])
        return original(*args)

    monkeypatch.setattr(ts, "_lage_gh_json", lesen)
    monkeypatch.setattr(ts.wartet_marke, "historie_fuer", historie)
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: pytest.fail("kein echtes gh"))
    monkeypatch.setattr(ts, "_angebote_gegenprobe_protokoll", lambda *a: None)
    if weg == "angebote":
        angebote, fehler = ts._angebote_gegenprobe("9", {ts.ANGEBOT_SCHLIESSEN: ["1", "2"]})
        assert angebote == {ts.ANGEBOT_SCHLIESSEN: ["2"]}
        assert len(fehler) == 1 and "#1 nicht gelesen" in fehler[0]
        assert gelesen == ["1", "2"] and historien == [NR5107]
    else:
        assert ts.cmd_luecke(types.SimpleNamespace(nr="1")) == 2
        assert "luecke #1 nicht lesbar" in capsys.readouterr().err
        assert gelesen == ["1"] and not historien  # Formfehler erreichen die Historien-Lesung nie.


def test_5107_t14_luecke_liest_nur(monkeypatch, capsys):
    import types
    import ticket_sitzung as ts
    ticket = {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN",
              "comments": [_k5107(11, HINWEIS5107), _k5107(12, "Stopp (5): X.\nWartet auf Hans: [halt-y] offen")]}
    aufrufe = []
    monkeypatch.setattr(ts, "_lage_gh_json", lambda *a: aufrufe.append(a) or ticket)
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: pytest.fail("luecke darf nicht ueber _gh schreiben"))
    assert ts.cmd_luecke(types.SimpleNamespace(nr="5107")) == 0
    ausgabe = capsys.readouterr().out
    assert len(aufrufe) == 1 and aufrufe[0][:2] == ("issue", "view")
    assert "Geklärt: %s · " % _u5107(NR5107, 11) in ausgabe
    assert "Erledigt: halt-y" in ausgabe and "Anker: Ticket-Beginn" in ausgabe


def test_5107_t15_vertrag_kopfmuster(tmp_path, monkeypatch):
    import halte_tafel
    import wartet_marke as wm
    assert gp._KOPF_PROTOKOLL.pattern == halte_tafel._KOPF_PROTOKOLL.pattern
    assert gp._KOPF_ABHAKEN.pattern == halte_tafel._KOPF_ABHAKEN.pattern
    nachzug, ordner, _ = _nachzug_welt(tmp_path, monkeypatch)
    text = nachzug._abschluss_stand_text(ordner, ordner, _bericht5107())
    assert wm.ist_auto_stand(text)
    assert not wm.ist_auto_stand(text.replace("Quelle: FERTIG-Meldung (nachzug)", "Quelle: Hand"))
    assert _v5107({"body": text, "url": _u5107(NR5107, 1)}) == ("durch", "")      # Ausgabe wird als Auto-Stand gelesen


def test_5107_t16_wartet_marke_bleibt():
    import wartet_marke as wm
    kommentare = [_hand5107(1, "Wartet auf Hans: Soll X?"), _auto5107(2)]
    zustand, _, inhalt = wm.wartet_zeile("", kommentare)
    assert zustand == wm.OFFEN and "Soll X?" in inhalt
    assert wm.soll(zustand, True) is None
    assert _v5107(*kommentare) == ("gesperrt", "S2")


def test_5107_t17_anker_ticket_beginn():
    assert _v5107(_k5107(1, LANDE5107), _auto5107(2)) == ("durch", "")
    assert _v5107(_auto5107(1)) == ("durch", "")


def test_5107_t18_geklaert_ohne_link():
    anker = _hand5107(1, "Offen: Fehlerbehebung\nWartet auf Hans: Nichts")
    assert _v5107(anker, _auto5107(2, [_gk5107(1, "Fehlerbehebung gelandet")])) == ("gesperrt", "S3")


def test_5107_t19_offen_zeile_uebernommen(tmp_path, monkeypatch):
    nachzug, ordner, _ = _nachzug_welt(tmp_path, monkeypatch)
    text = nachzug._abschluss_stand_text(ordner, ordner, _bericht5107("Offen: Nachtrag X\n  zweite Zeile\n"))
    assert "Offen: Nachtrag X" in text and "  zweite Zeile" in text
    assert _v5107({"body": text, "url": _u5107(NR5107, 1)}) == ("gesperrt", "S3")


# --- Nachbesserung Audit-NO-GO zu 7546bd5e1b (#5107): sechs belegte Fehler der Gegenprobe -------------------------
# je Fehler ein Test; Testgrenze: faengt Fehlurteile der Gegenprobe bei diesen Kommentarfolgen, nicht die
# inhaltliche Wahrheit eines Geklaert-Satzes.

def test_5107_audit_gruen_mehrzeilig_offen():
    # Audit-Befund 5107-bau (A1, gpt-6.1-terra, schliessen_gegenprobe.py:259): gültiger GRUEN-Kopf mit zweiter Zeile
    # "Tests rot" wurde als ganze Praesenz ausgefiltert; alt "durch", neu S5.
    gruen = "PRAXIS-LAUF GRUEN commit=" + "c" * 64 + " datum=2026-12-19 art=code\nTests rot"
    assert _v5107(_auto5107(1), _k5107(2, gruen)) == ("gesperrt", "S5")


def test_5107_audit_erlaubte_form_nur_ganzer_kommentar():
    # Audit-Befund 5107-bau (Sonnet-Hinweis:385-388): Pruef-Stufe/Halt-Abhaken mit Zusatzzeile freien Inhalts wurde
    # nur an der ersten Zeile gemessen; alt "durch", neu S5.
    pruef = "Prüf-Stufe: mittel · Grund: Fix am Ticket\nTests rot"
    abhaken = "## Halt-Abhaken 2026-12-19 (ticket-%d) — Zeile 50 · abgehakt\nTests rot" % NR5107
    assert _v5107(_auto5107(1), _k5107(2, pruef)) == ("gesperrt", "S5")
    assert _v5107(_auto5107(3), _k5107(4, abhaken)) == ("gesperrt", "S5")


def test_5107_audit_erledigt_klaert_nur_grund():
    # Audit-Befund 5107-bau (A2:564): `Erledigt: h` klaerte den GANZEN Luecken-Kommentar, auch seine ungesichteten
    # Pruefer-Hinweise; alt "durch", neu S5 ohne Geklaert, durch mit Geklaert+Beleg-Link.
    gemischt = _k5107(1, "Stopp (5): Tests rot im Tor.\nWartet auf Hans: [halt-h] Tests rot\n"
                         "Prüfer-Hinweise ungesichtet · Graph-Lauf L · A: Form · 3")
    assert _v5107(gemischt, _auto5107(2, ["Erledigt: halt-h"])) == ("gesperrt", "S5")
    assert _v5107(gemischt, _auto5107(3, ["Erledigt: halt-h",
                                          _gk5107(1, "Prüfer-Hinweise gesichtet: C/C/D in " + PR5107)])) == ("durch", "")


def test_5107_audit_semi_nicht_per_geklaert():
    # Audit-Befund 5107-bau (A3:564): `Halt-Protokoll ... semi` ohne Abhaken wurde per gewoehnlicher Geklaert-Zeile
    # akzeptiert; alt "durch", neu S5. Abhaken (eigenes Ticket, richtige Zeile) klaert weiter.
    protokoll = _k5107(50, "## Halt-Protokoll 2026-12-19 (ticket-%d) — sitzung · semi" % NR5107)
    assert _v5107(protokoll, _auto5107(2, [_gk5107(50, "erledigt in " + PR5107)])) == ("gesperrt", "S5")
    abhaken = _k5107(3, "## Halt-Abhaken 2026-12-19 (ticket-%d) — Zeile 50 · abgehakt" % NR5107)
    assert _v5107(protokoll, abhaken, _auto5107(4)) == ("durch", "")


def test_5107_audit_anker_s2_per_erledigt():
    # Audit-Befund 5107-bau (Sonnet-Kern:465-468): die Anker-Probe sah `Erledigt: halt-x` im Auto-Stand nicht und
    # sperrte S2; alt S2 auch mit Erledigt, neu durch mit Erledigt (ohne weiter S2).
    anker = _k5107(1, "## Stand 2026-12-18 (ticket-%d)\nStopp (5): Tests rot.\n"
                      "Wartet auf Hans: [halt-x] Tests rot" % NR5107)
    assert _v5107(anker, _auto5107(2)) == ("gesperrt", "S2")
    assert _v5107(anker, _auto5107(3, ["Erledigt: halt-x"])) == ("durch", "")


def test_5107_audit_abhaken_fremdes_ticket():
    # Audit-Befund 5107-bau (Sonnet-Hinweis:395-400): Halt-Abhaken mit fremder Ticket-Nummer klaerte das eigene
    # semi-Protokoll; alt "durch", neu S5.
    protokoll = _k5107(50, "## Halt-Protokoll 2026-12-19 (ticket-%d) — sitzung · semi" % NR5107)
    fremd = _k5107(3, "## Halt-Abhaken 2026-12-19 (ticket-805) — Zeile 50 · abgehakt")
    assert _v5107(protokoll, fremd, _auto5107(4)) == ("gesperrt", "S5")


# --- Nachbesserung Audit-NO-GO Runde 2 zu 3ddc340319 (#5107): zwei belegte Kern-Fehler ----------------------------
# Testgrenze: faengt Fehlurteile bei diesen Kommentarfolgen, nicht die inhaltliche Wahrheit eines Geklaert-Satzes.

def test_5107_audit2_erledigt_nur_eigene_zeile():
    # Audit-Befund 5107-fix Runde 2 (gpt-6.1-sol, schliessen_gegenprobe.py:450-459): `Erledigt: halt-x` hob im
    # Träger ALLE Sperr-Treffer auf, auch den unabhängigen `Blocker:`; alt "durch", neu gesperrt - `Erledigt:` hebt
    # nur die Wartet-Zeile des genannten Grundes auf (Hand-Anker + Wartet-Zeile + Blocker, dann Auto-Stand).
    anker = _hand5107(1, "Wartet auf Hans: [halt-x] Tests rot\nBlocker: Freigabe fehlt")
    assert _v5107(anker, _auto5107(2)) == ("gesperrt", "S2")
    ticket = {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN",
              "comments": [anker, _auto5107(3, ["Erledigt: halt-x"])]}
    urteil, kennung, beleg = gp.gegenprobe(ticket, HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S2") and "Blocker" in beleg


def test_5107_audit3_stopp_zeile_rest_sperrt():
    # Audit-Befund 5107-fix2 Runde 3: Erledigt entfernt nur den Stopp-Kopf, nicht den Blocker dahinter.
    # Naechster Test audit2_erledigt_nur_eigene_zeile prueft den Blocker auf einer separaten Zeile.
    # Faengt Sperrtext hinter aufgehobenem Stopp-Kopf, nicht die Wahrheit des Erledigt-Vermerks.
    for kopf in ("Stopp (5)", "Stopp (5):", "> Stopp (5) + (2):"):
        anker = _hand5107(1, "Wartet auf Hans: [halt-x] Tests rot\n" + kopf + " Blocker: Freigabe fehlt")
        ticket = {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN",
                  "comments": [anker, _auto5107(2, ["Erledigt: halt-x"])]}
        urteil, kennung, beleg = gp.gegenprobe(ticket, HEUTE5107)
        assert (urteil, kennung) == ("gesperrt", "S2"), (kopf, urteil, kennung, beleg)
        assert "Blocker" in beleg


# --- Nachbesserung Audit-NO-GO Runde 4 zu 8b0ba626ca (#5107): `Erledigt:` verschluckt nie Text ------------------------
# Testgrenze: fangen Sperrtext neben erledigten Marken in Anker und Luecke; nicht die Wahrheit eines Erledigt-Vermerks.

def _ticket5107(*kommentare):
    return {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN", "comments": list(kommentare)}


def test_5107_audit4_luecke_blocker_hinter_stopp():
    # Audit-Befund 5107-fix3 Runde 4 (schliessen_gegenprobe.py:613): Luecken-Kommentar `Wartet auf Hans: [halt-x] ...`
    # + `Stopp (5): Blocker: ...` galt wegen `Erledigt: halt-x` als geklaert; alt "durch", neu gesperrt (S2), bis
    # eine Geklaert-Zeile mit Beleg-Link ihn klaert. Sauberer Rest ohne Sperrtext bleibt durch.
    anker = _hand5107(1, "Nichts offen.\nWartet auf Hans: Nichts")
    for rest in ("Blocker: Freigabe fehlt", "sobald Hans antwortet", "Stopp: Freigabe"):
        luecke = _k5107(2, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5): " + rest)
        urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, luecke, _auto5107(3, ["Erledigt: halt-x"])), HEUTE5107)
        assert urteil == "gesperrt" and kennung in ("S2", "S4"), (rest, urteil, kennung, beleg)
    luecke = _k5107(2, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5): Blocker: Freigabe fehlt")
    geklaert = _auto5107(4, ["Erledigt: halt-x", _gk5107(2, "Freigabe erteilt in " + PR5107)])
    assert _v5107(anker, luecke, geklaert) == ("durch", "")
    sauber = _k5107(2, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5): Tests rot.")
    assert _v5107(anker, sauber, _auto5107(3, ["Erledigt: halt-x"])) == ("durch", "")
    assert _v5107(anker, sauber, _auto5107(3)) == ("gesperrt", "S2")


def test_5107_audit4_anker_blocker_in_wartet_zeile():
    # Audit-Befund 5107-fix3 Runde 4 (schliessen_gegenprobe.py:462): `Wartet auf Hans: [halt-x] ...; Blocker: ...`
    # auf EINER Zeile wurde mit `Erledigt: halt-x` ganz entfernt; alt "durch", neu S2 (S4 bei `sobald`). Nur das
    # Praefix `Wartet auf Hans: [halt-x]` faellt weg, der Rest-Text bleibt in der Sperrprobe.
    for zusatz, erwartet in (("; Blocker: Freigabe fehlt", "S2"), (" - sobald Hans antwortet", "S4"),
                             ("; Stopp (5): Freigabe fehlt", "S2")):
        anker = _hand5107(1, "Wartet auf Hans: [halt-x] Tests rot" + zusatz)
        urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
        assert (urteil, kennung) == (("gesperrt", erwartet)), (zusatz, urteil, kennung, beleg)
    ok = _hand5107(1, "**Wartet auf Hans:** [halt-x] Tests rot")
    assert _v5107(ok, _auto5107(2, ["Erledigt: halt-x"])) == ("durch", "")


def test_5107_audit2_handstand_wie_main():
    # Audit-Befund 5107-fix Runde 2: einzelner Hand-Stand mit Grund, Blocker und `Erledigt: halt-x` im selben
    # Kommentar; auf main (3907ef5926) S2 - ohne Auto-Stand urteilt der Hand-Stand exakt wie vorher (dort S2).
    assert _v5107(_hand5107(1, "Wartet auf Hans: [halt-x] Tests rot\nBlocker: Freigabe fehlt\nErledigt: halt-x")) \
        == ("gesperrt", "S2")


def test_5107_audit2_semi_kopf_mit_zusatz():
    # Audit-Befund 5107-fix Runde 2 (schliessen_gegenprobe.py:549-551/:660-664): `## Halt-Protokoll ... · semi` mit
    # Zusatzzeile war nicht als semi erkennbar und liess sich per gewöhnlicher Geklärt-Zeile klären; alt "durch",
    # neu S5 - semi wird am Kopf erkannt und löst nur Abhaken, nie Geklärt.
    protokoll = _k5107(50, "## Halt-Protokoll 2026-12-19 (ticket-%d) — sitzung · semi\nTests rot" % NR5107)
    assert _v5107(protokoll, _auto5107(2, [_gk5107(50, "erledigt in " + PR5107)])) == ("gesperrt", "S5")


# --- Nachbesserung Audit-NO-GO Runde 5 zu ec2051be93 (#5107): Rest durch die volle Hand-Stand-Pruefung ----------
# Testgrenze: fangen Sperrinhalt neben erledigten Marken in Anker, Luecke und Auto-Stand ueber die volle
# Hand-Stand-Pruefung; fangen nicht `Offen:` mitten in einer Zeile (sperrt wie auf main nicht).

def test_5107_audit5_anker_offen_hinter_marke():
    # Audit-Befund 5107-fix4 Runde 5 (schliessen_gegenprobe.py:527, gpt-6.1-sol): Anker `## Stand 2026-12-19
    # (ticket-5107)` + `Wartet auf Hans: [halt-x] Offen: Fehlerbehebung` wurde mit `Erledigt: halt-x` im Auto-Stand
    # durch gelassen; alt "durch", neu S3 (der Rest `Offen: ...` steht als eigene Zeile im synthetischen Hand-Stand).
    anker = _k5107(1, "## Stand 2026-12-19 (ticket-%d)\nWartet auf Hans: [halt-x] Offen: Fehlerbehebung" % NR5107)
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S3"), (urteil, kennung, beleg)
    assert _v5107(anker, _auto5107(2)) == ("gesperrt", "S2")


def test_5107_audit5_luecke_bleibt_offen():
    # Audit-Befund 5107-fix4 Runde 5 (schliessen_gegenprobe.py:485, gpt-6.1-sol): Luecken-Kommentar
    # `Wartet auf Hans: [halt-x] bleibt offen` galt per `Erledigt: halt-x` als geklaert, weil der Rest-Pruefung das
    # R4 fehlte; alt "durch", neu S2 (`bleibt offen` im synthetischen Hand-Stand).
    anker = _hand5107(1, "Nichts offen.\nWartet auf Hans: Nichts")
    luecke = _k5107(2, "Wartet auf Hans: [halt-x] bleibt offen")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, luecke, _auto5107(3, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S2"), (urteil, kennung, beleg)


def test_5107_audit5_stopp_klammer_mit_sperrtext():
    # Audit-Befund 5107-fix4 Runde 5 (schliessen_gegenprobe.py:456): der Stopp-Kopf entfernte beliebigen
    # Klammerinhalt samt Sperrtext; alt "durch", neu gesperrt - die Klammer ist kein Kopf und bleibt ganzer Text.
    anker = _hand5107(1, "Nichts offen.\nWartet auf Hans: Nichts")
    for inhalt in ("Blocker: Freigabe fehlt", "Messung offen", "Termin 2026-12-25", "Offen: Freigabe fehlt"):
        luecke = _k5107(2, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5: %s)" % inhalt)
        urteil, kennung, beleg = gp.gegenprobe(
            _ticket5107(anker, luecke, _auto5107(3, ["Erledigt: halt-x"])), HEUTE5107)
        assert (urteil, kennung) == ("gesperrt", "S2"), (inhalt, urteil, kennung, beleg)


def test_5107_audit5_echte_stopp_form_bleibt():
    # Audit-Befund 5107-fix4 Runde 5 (Absicherung): Luecken-Kommentar `Stopp (4)+(5): Tests rot.` + `Wartet auf
    # Hans: [halt-x] Tests rot`, Auto-Stand mit `Erledigt: halt-x` -> durch (echte Korpus-Form bleibt Kopf).
    luecke = _k5107(1, "Stopp (4)+(5): Tests rot.\nWartet auf Hans: [halt-x] Tests rot")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(luecke, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("durch", ""), (urteil, kennung, beleg)
    assert _v5107(luecke, _auto5107(2)) == ("gesperrt", "S2")


def test_5107_audit5_anker_als_naechstes_hinter_marke():
    # Selbst-Gegenprobe (gleiche Klasse, R2): `Als Nächstes: W3 bauen` unmittelbar hinter erledigter Marke wurde im
    # Anker nicht gelesen (R2 lief nur auf dem Original-Text, wo der Zeilenanfang fehlte); alt "durch", neu S3.
    anker = _hand5107(1, "Wartet auf Hans: [halt-x] Als Nächstes: W3 bauen")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S3"), (urteil, kennung, beleg)


def test_5107_audit5_anker_offen_bold_hinter_marke():
    # Selbst-Gegenprobe (gleiche Klasse): fette Wartet-Zeile `**Wartet auf Hans:** [halt-x] Offen: ...` - das
    # Praefix wird ebenso entfernt, der Rest `Offen:` steht am Zeilenanfang; alt "durch", neu S3.
    anker = _hand5107(1, "**Wartet auf Hans:** [halt-x] Offen: Fehlerbehebung")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S3"), (urteil, kennung, beleg)


def test_5107_audit5_luecke_bleibt_offen_hinter_stopp():
    # Selbst-Gegenprobe (gleiche Klasse, Luecke): `bleibt offen` hinter echtem Stopp-Kopf (`Stopp (5):`) - der Kopf
    # wird entfernt, der Rest sperrt ueber R4 im synthetischen Hand-Stand; alt "durch", neu S2.
    anker = _hand5107(1, "Nichts offen.\nWartet auf Hans: Nichts")
    luecke = _k5107(2, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5): bleibt offen")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, luecke, _auto5107(3, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S2"), (urteil, kennung, beleg)


def test_5107_audit6_rest_wartet_zeile_sperrt():
    # Fehler: der Rest hinter dem Stopp-Kopf wurde als Wartet-Wert nicht geprueft.
    luecke = _k5107(1, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5): Wartet auf Hans: Freigabe fehlt")
    assert _v5107(luecke, _auto5107(2, ["Erledigt: halt-x"])) == ("gesperrt", "S2")


def test_5107_audit6_anker_rest_wartet_zeile_sperrt():
    # Fehler: eine zweite, unbenannte Wartet-Zeile darf im Anker nicht verschwinden.
    anker = _hand5107(1, "Wartet auf Hans: [halt-x] Tests rot\nWartet auf Hans: Freigabe fehlt")
    assert _v5107(anker, _auto5107(2, ["Erledigt: halt-x"])) == ("gesperrt", "S2")


def test_5107_audit6_rest_r2b_hinter_marke():
    # Absicherung: die entfernte Marke darf eine offene Etappenkennung nicht verdecken.
    luecke = _k5107(1, "Wartet auf Hans: [halt-x] E12 baue noch")
    assert _v5107(luecke, _auto5107(2, ["Erledigt: halt-x"])) == ("gesperrt", "S1")


def test_5107_audit5_auto_stand_offen_hinter_marke():
    # Selbst-Gegenprobe (gleiche Klasse, Auto-Stand): `Wartet auf Hans: [halt-x] Offen: Fehlerbehebung` im
    # Auto-Stand selbst, `Erledigt: halt-x` als spaeterer Kommentar; der Rest steht am Zeilenanfang -> S3
    # (alt sperrte erst die Luecke mit S5).
    auto = _k5107(1, "## Stand 2026-12-19 (ticket-%d) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
                     "Fertig: Reparatur gelandet.\nBelege: %s\nBefunde: keine\n"
                     "Wartet auf Hans: [halt-x] Offen: Fehlerbehebung" % (NR5107, PR5107))
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(auto, _k5107(2, "Erledigt: halt-x")), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S3"), (urteil, kennung, beleg)


# --- Nachbesserung Audit-NO-GO Runde 7 zu 092e0f564c (#5107): Stopp-Kopf nur bei gueltiger Ganzkette ---------------
# Testgrenze: fangen halbgültige Stopp-Köpfe; fangen nicht `Offen:` mitten in einer Zeile (wie main).

def test_5107_audit7_stopp_kopf_nur_ganz():
    # Audit-Befund 5107-fix6 Runde 7 (schliessen_gegenprobe.py:464, gpt-6.1-sol): `_STOPP_KOPF` entfernte bei
    # `Stopp (5)+(5: Offen: Freigabe fehlt)` nur den gültigen Anfang `Stopp (5)`; der Rest `+(5: Offen: ...)` war
    # Text ohne Sperrwort und liess den Kommentar mit `Erledigt: halt-x` durch. Neu bleibt die GANZE Zeile Text,
    # das Wort `Stopp` sperrt wie im Hand-Stand (S2) - in beiden Lagen (Anker und Luecke).
    anker = _hand5107(1, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5)+(5: Offen: Freigabe fehlt)")
    urteil, kennung, beleg = gp.gegenprobe(_ticket5107(anker, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
    assert (urteil, kennung) == ("gesperrt", "S2"), (urteil, kennung, beleg)
    luecke = _k5107(1, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5)+(5: Offen: Freigabe fehlt)")
    assert _v5107(luecke, _auto5107(2, ["Erledigt: halt-x"])) == ("gesperrt", "S2")


def test_5107_audit7_stopp_kopf_kette_ohne_trennung():
    # Absicherung: Kette ohne Trenner direkt gefolgt (`Stopp (5)Tests ...`) ist kein Kopf - die GANZE Zeile bleibt
    # Text und `Stopp` sperrt; der gueltige Kopf `Stopp (4)+(5):` (bestehender Test) bleibt gruen.
    luecke = _k5107(1, "Wartet auf Hans: [halt-x] Tests rot\nStopp (5)Tests rot im Tor")
    assert _v5107(luecke, _auto5107(2, ["Erledigt: halt-x"])) == ("gesperrt", "S2")


def test_5107_audit8_stopp_kopf_leerraum_plus():
    # Audit R8: anders als audit7_stopp_kopf_nur_ganz steht Leerraum vor der ungueltigen Fortsetzung.
    # Faengt halbgultige Ketten in Anker UND Luecke; nicht Offen: mitten in einer Zeile (wie main).
    for kopf in ("Stopp (5) + (5: Offen: Freigabe fehlt)",
                 "Stopp (5)  +x Offen: Freigabe fehlt",
                 "Stopp (5)\t(5: Offen: Freigabe fehlt)",
                 "Stopp (4) + (5)  + (6: Offen: Freigabe fehlt)",
                 "Stopp (4) + (5)  (6: Offen: Freigabe fehlt)"):
        body = "Wartet auf Hans: [halt-x] Tests rot\n" + kopf
        for kommentar in (_hand5107(1, body), _k5107(1, body)):
            urteil, kennung, beleg = gp.gegenprobe(
                _ticket5107(kommentar, _auto5107(2, ["Erledigt: halt-x"])), HEUTE5107)
            assert (urteil, kennung) == ("gesperrt", "S2"), (kopf, urteil, kennung, beleg)
    # Echte Koepfe bleiben abtrennbar; ihr Inhalt wird weiterhin voll geprueft.
    for kopf, erwartet in (("Stopp (5): Tests rot", ("durch", "")),
                           ("Stopp (4)+(5): Tests rot", ("durch", "")),
                           ("Stopp (4) + (5): Tests rot", ("durch", "")),
                           ("Stopp (5) Blocker: Freigabe fehlt", ("gesperrt", "S2"))):
        body = "Wartet auf Hans: [halt-x] Tests rot\n" + kopf
        for kommentar in (_hand5107(1, body), _k5107(1, body)):
            assert _v5107(kommentar, _auto5107(2, ["Erledigt: halt-x"])) == erwartet, kopf


# --- Nachtrag nach Landung PR #5118 (Ticket #5107): echter Praxis-Lauf-Kommentar -------------------------------
# Live-Konsumenten-Lauf `ticket_sitzung.py lage 4565 --angebote` zeigte, dass `_praxis_gruen()` die echte
# Schreiberform aus `scripts/praxis_lauf.py` (:572, :628, :1009, :1047-1055) ablehnte. Fixture = Inhalt von
# `_runtime/5107/praxis_body.txt` woertlich.
PRAXIS_BODY_5107 = (
    "PRAXIS-LAUF GRUEN commit=4f709fdc3a46f85ee5fa9a9157b4339a67bb6507 datum=2026-12-20 art=code\n"
    "- wieder · exit 0 · 3.797 s · gruen\n"
    "- lage · exit 0 · 6.297 s · gruen\n"
    "- landen · exit 2 · 7.766 s · gruen\n"
    "- gegencheck · exit 0 · 102.062 s · gruen\n"
    "- cli_pong · exit 0 · 22.078 s · gruen\n"
    "- adapter_smoke · exit 0 · 1.281 s · gruen\n"
    "Aufgeraeumt: haupt, haupt.worktrees in 19.6 s; Logs bleiben: "
    "D:\\00_AI_Projekte\\01_Bau_System\\Bau_System.worktrees\\5107\\_runtime\\praxis_lauf\\"
    "20261220T023342.194609Z\n"
    "Gesamtdauer: 143.281 s\n"
    "\n"
    "<!-- ks-sitzung b4f2cf70-0a7b-45a6-91de-37ea1748cfbe -->\n"
)
PRAXIS_ABGEWAEHLT_5107 = (
    "PRAXIS-LAUF GRUEN commit=" + "d" * 40 + " datum=2026-12-20 art=code\n"
    "- wieder · exit 0 · 3.797 s · gruen\n"
    "- adapter_smoke · exit 0 · 0.000 s · ABGEWAEHLT: --ohne-adapter-smoke\n"
    "Gesamtdauer: 3.797 s\n"
)


def test_5107_live_praxis_gruen_echter_kommentar():
    # Fehler, den nur dieser Test faengt: der echte GRUEN-Kommentar hatte `exit 2`, eine Aufgeraeumt-Zeile und
    # eine Sitzungs-Endmarke; die Ganzform-Pruefung kannte nur `exit 0` + `gruen` + `Gesamtdauer` und lehnte ihn ab
    # (Hand-Stand -> Kommentar -> S5 statt durch).
    assert gp._praxis_gruen(PRAXIS_BODY_5107) is True
    assert _v5107(_hand5107(1, "Wartet auf Hans: Nichts"), _k5107(2, PRAXIS_BODY_5107)) == ("durch", "")
    assert _v5107(_auto5107(1), _k5107(2, PRAXIS_BODY_5107)) == ("durch", "")


def test_5107_live_praxis_gruen_abgewaehlt():
    # Fehler, den nur dieser Test faengt: die Abwahl-Form `ABGEWAEHLT: --ohne-adapter-smoke` (praxis_lauf.py :628,
    # :1009) war keine bekannte Urteil-Form und machte den GRUEN-Kommentar zur offenen Luecke.
    assert gp._praxis_gruen(PRAXIS_ABGEWAEHLT_5107) is True
    assert _v5107(_hand5107(1, "Wartet auf Hans: Nichts"), _k5107(2, PRAXIS_ABGEWAEHLT_5107)) == ("durch", "")
    assert _v5107(_auto5107(1), _k5107(2, PRAXIS_ABGEWAEHLT_5107)) == ("durch", "")


def test_5107_live_praxis_gruen_fremde_zeile_offen():
    # Fehler, den nur dieser Test faengt: eine zusaetzliche freie Zeile `Tests rot` an JEDER Stelle der GRUEN-Form
    # darf nicht als Form durchgehen; jede Unklarheit bleibt offen (S5, fail-closed).
    for zerlegt in (
        PRAXIS_BODY_5107.replace("\n- wieder", "\nTests rot\n- wieder", 1),
        PRAXIS_BODY_5107.replace("\nGesamtdauer", "\nTests rot\nGesamtdauer", 1),
        PRAXIS_BODY_5107.replace("\n\n<!--", "\nTests rot\n\n<!--", 1),
        PRAXIS_ABGEWAEHLT_5107.replace("\nGesamtdauer", "\nTests rot\nGesamtdauer", 1),
    ):
        assert gp._praxis_gruen(zerlegt) is False
        assert _v5107(_auto5107(1), _k5107(2, zerlegt)) == ("gesperrt", "S5")


def test_5107_live_praxis_gruen_vertrag_schreiber(tmp_path, monkeypatch):
    # Vertragstest gegen den Schreiber (ohne Netz, ohne echten Lauf): `praxis_lauf.main` erzeugt einen echten
    # GRUEN-Kommentar mit `exit 2`, Abwahl-Urteil, Aufgeraeumt-Zeile und Gesamtdauer; genau diese Ausgabe muss
    # `_praxis_gruen()` als Ganzform annehmen. Faengt kuenftige Formaenderungen in praxis_lauf.py.
    from scripts import praxis_lauf as pl

    ticket = tmp_path / "5107"
    ticket.mkdir()
    basis = ticket / "_runtime" / "5107"
    basis.mkdir(parents=True)
    klon = basis / "klon"
    klon.mkdir()
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return "ticket/5107-probe"
        return "a" * 40

    monkeypatch.setattr(pl, "_git", git)
    monkeypatch.setattr(pl, "_klon_anlegen", lambda *a, **k: (klon, basis, "a" * 40))
    monkeypatch.setattr(pl, "eltern_python", lambda pid: None)
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: None)
    monkeypatch.setattr(pl, "_reste_beim_start", lambda t: None)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [
        pl.Schritt("landen", []),
        pl.Schritt("adapter_smoke", [], abwahl="ABGEWAEHLT: --ohne-adapter-smoke")])
    echt = pl.fuehre_schritt

    def fuehre(schritt, *, stille_max=pl.STILLE_MAX):
        if schritt.abwahl:
            return echt(schritt, stille_max=stille_max)
        return pl.SchrittErgebnis(schritt.name, 2, 1.25, True, "")

    monkeypatch.setattr(pl, "fuehre_schritt", fuehre)
    monkeypatch.setattr(pl, "raeumen", lambda stand: (["haupt", "haupt.worktrees"], 19.6, []))
    assert pl.main(["5107", "--kein-kommentar", "--kein-befund"]) == 0
    text = (basis / "protokoll.txt").read_text(encoding="utf-8")
    assert "Aufgeraeumt: haupt, haupt.worktrees in 19.6 s; Logs bleiben: " in text
    assert gp._praxis_gruen(text) is True
    assert gp._praxis_gruen(text.rstrip("\n") + "\n\n<!-- ks-sitzung probe123 -->\n") is True


# --- #6418 AB-1: die Bilanz unter dem Auto-Stand ist Erzaehltes ---------------------------------------------------

_ERZAEHLT_AB1 = ("> Offen: alter Punkt, bleibt offen  \n> Stopp (4) sobald Blocker: Messung ablesen  \n>\n"
                 "> Wartet auf Hans: [k] Soll X?  \n> Hans: „ja, go“  ")


def _mit_bilanz_ab1(kommentar):
    return dict(kommentar, body=kommentar["body"] + "\n<!-- ks-bilanz ticket-%d -->\n" % NR5107 + _ERZAEHLT_AB1
                + "\n\n<!-- ks-sitzung probe -->")


def test_ab1_erzaehltes_in_bilanz_sperrt_nicht():
    import wartet_marke as wm
    import zu_hans_zaehlung as zz
    auto = _mit_bilanz_ab1(_auto5107(2))
    assert _v5107(_k5107(1, LANDE5107), auto) == ("durch", "")
    ticket = {"number": NR5107, "title": "T", "body": "", "labels": [], "state": "OPEN", "comments": []}
    assert gp.stand_maengel(ticket, auto["body"], heute=HEUTE5107) == []
    assert wm.offene_gruende("", [auto]) == wm.offene_gruende("", [_auto5107(2)])
    assert zz.antwort_eintrag(auto, NR5107) is None


def test_ab1_offenes_in_feldern_sperrt_trotz_bilanz():
    assert _v5107(_mit_bilanz_ab1(_auto5107(2, ["Offen: x"]))) == ("gesperrt", "S3")
