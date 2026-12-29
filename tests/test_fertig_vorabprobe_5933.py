"""5933: echter --bericht-Weg, kein Netz; Fremd-CLI an der Systemgrenze ersetzt.
V5: Lastprobe bleibt dem Landen vorbehalten; dieser Auftrag landet nicht.
"""
import copy
import datetime
import io
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
import nachzug
import schliessen_gegenprobe as sg
import welle_merge

URL = "https://github.com/example/project/issues/731#issuecomment-"
PR = "https://github.com/example/project/pull/42"
HAND = chr(10).join(["## Stand", "Fertig: gebaut", "Wartet auf Hans: Nichts"])
FERTIG = chr(10).join(["FERTIG: gebaut", "Ergebnis: gebaut", "Befunde: keine", "Belege: " + PR])
AUTO = chr(10).join(["## Stand 2026-01-01 (ticket-731) — fertig gemeldet", "Quelle: FERTIG-Meldung (nachzug)", "Wartet auf Hans: Nichts"])


def kommentar(text, kid):
    return {"body": text, "url": URL + str(kid), "createdAt": "2026-01-01T00:00:00Z"}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    ordner = tmp_path / "731"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(chr(10).join([
        "## Rolle", "Ticket-Sitzung: x", "## Erster Schritt", "Planer: #732",
        "Starter-Ticket: #732", "Meldeweg: kommentar", ""]), encoding="utf-8")
    monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["fake-gh"])
    w = SimpleNamespace(ticket={"number": 731, "title": "Beispiel", "body": "",
                               "comments": [kommentar(HAND, 1)], "labels": [], "state": "OPEN"},
                        reads=[], writes=[], fehler=None)

    def run(args, **kw):
        assert args[0] == "fake-gh", args
        if args[1:3] == ["issue", "comment"]:
            w.writes.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        w.reads.append((args, kw))
        if isinstance(w.fehler, Exception):
            raise w.fehler
        assert args[1:3] == ["issue", "view"], args
        roh = "kein JSON" if w.fehler == "json" else json.dumps(w.ticket)
        return subprocess.CompletedProcess(args, 1 if w.fehler == "gh" else 0, roh, "gh defekt")

    monkeypatch.setattr(nachzug.subprocess, "run", run)

    def bericht(capsys, text=FERTIG, **extra):
        daten = dict(cwd=str(ordner), session_id="probe-731", last_assistant_message=text, **extra)
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode("utf-8")), encoding="utf-8"))
        assert nachzug.main(["--bericht"]) == 0
        aus = capsys.readouterr()
        return json.loads(aus.out) if aus.out.strip() else {}, aus.err

    w.bericht = bericht
    return w


@pytest.mark.parametrize("fall", ["stopp", "messung", "sobald", "vor-anker", "uebergabe", "anker"])
def test_belegfaelle_blocken_vor_dem_schreiben(welt, capsys, fall):
    text = FERTIG
    erwartet = "neuer Stand"
    if fall in ("stopp", "messung"):
        satz = "Einreih-Stopp eingehalten" if fall == "stopp" else "Ursache gemessen, Test behoben"
        text = chr(10).join([text, f"Geklärt: {URL}1 · {satz} mit {PR}"])
    elif fall == "sobald":
        text = text.replace("Ergebnis: gebaut", "Ergebnis: gebaut, sobald freigegeben")
    elif fall == "vor-anker":
        welt.ticket["comments"].insert(0, kommentar("Alte Notiz", 9))
        text = chr(10).join([text, f"Geklärt: {URL}9 · repariert mit {PR}"])
        erwartet = URL + "9"
    elif fall == "uebergabe":
        welt.ticket["comments"].append(kommentar("Übergabe: Bitte Bauteil prüfen. Keine Antwort nötig", 2))
        erwartet = URL + "2"
    else:
        welt.ticket["comments"][0]["body"] = chr(10).join(["## Stand", "Fertig: gebaut"])
        erwartet = URL + "1"
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block", aus
    assert not welt.writes
    assert erwartet in aus["reason"]
    assert "Ersatz" in aus["reason"] and "Zeile" in aus["reason"]
    assert "Offenes nie umformulieren" in aus["reason"]
    assert "klären" in aus["reason"] and "als offen melden" in aus["reason"]


@pytest.mark.parametrize("offen", [
    "Messung offen", "ruht", "Ablese-Termin", "bleibt offen", "Blocker: fehlt",
    "sobald bereit", "Termin: 2026-01-02", "Offen: Bauteil fehlt",
    "Als Nächstes: Bauteil bauen", "E2 teilweise gelandet",
])
def test_offener_punkt_raet_nie_zum_umformulieren(offen):
    ticket = {"number": 731, "body": "", "comments": [kommentar(HAND, 1)]}
    text = chr(10).join([AUTO, offen])
    maengel = sg.stand_maengel(ticket, text, heute=datetime.date(2026, 1, 1))
    assert maengel
    for mangel in maengel:
        hinweis = mangel.split("Ersatz: ", 1)[1].lower()
        assert "klären" in hinweis and "nicht fertig melden" in hinweis
        for rat in ("umschreib", "weglass", "ohne das wort", "ohne kennung", "ermittelt", "abbruch", "ohne ‚"):
            assert rat not in hinweis
        if "2026-01-02" in offen:
            assert "falsches datum berichtigen" in hinweis


@pytest.mark.parametrize("fall", ["geklaert", "belege", "pfad", "semi", "etappe", "datum", "stopp", "luecken_url"])
def test_ersatz_hinweis_fuehrt_ans_ziel(fall):
    # Naechster Bestand: test_belegfaelle_blocken_vor_dem_schreiben prueft nur die Sperre,
    # nicht, ob die empfohlene Korrektur anschliessend durchgeht.
    heute = datetime.date(2026, 1, 1)
    ticket = {"number": 731, "body": "", "comments": [kommentar(HAND, 1)]}
    text = AUTO
    if fall in ("geklaert", "belege", "pfad"):
        zeile = (f"Geklärt: {URL}1 · Ursache gemessen mit {PR}" if fall == "geklaert" else
                 "Belege: " + ("tests/messung.py" if fall == "pfad" else "Messung abgeschlossen mit " + PR))
        text = chr(10).join([text, zeile])
    elif fall == "semi":
        ticket["comments"].append(kommentar("## Halt-Protokoll 2026-01-01 (ticket-731) — sitzung · semi", 2))
    elif fall == "etappe":
        text = chr(10).join([text, "Ergebnis: E2 umgesetzt"])
    elif fall == "datum":
        text = chr(10).join([text, "Termin: 2026-01-02"])
    elif fall == "stopp":
        text = chr(10).join([text, "Einreih-Stopp eingehalten"])
    else:
        ticket["comments"].append(kommentar(f"Wartet auf Hans: [wahl] {URL}2 E2 umgesetzt", 2))
        text = chr(10).join([text, "Erledigt: wahl"])
    maengel = sg.stand_maengel(ticket, text, heute=heute)
    assert maengel
    hinweis = chr(10).join(maengel)
    if fall in ("geklaert", "belege", "pfad"):
        assert "erledigt" in hinweis.lower() and "mess…" in hinweis and "ables…" in hinweis
        assert hinweis.index("Noch offen") < hinweis.index("Nachweislich erledigt") < hinweis.index("ohne")
        assert "Pfaden" in hinweis
        if fall == "geklaert":
            assert URL + "1" in hinweis
        text = text.replace("gemessen", "ermittelt").replace("Messung abgeschlossen", "Ergebnis ermittelt").replace("messung.py", "ergebnis.py")
    elif fall == "semi":
        assert "abhaken" in hinweis and URL + "2" in hinweis
        assert "Ersatz: Geklärt:" not in hinweis
        ticket["comments"].append(kommentar("## Halt-Abhaken 2026-01-01 (ticket-731) — Zeile 2 · abgehakt", 3))
    elif fall == "etappe":
        assert "erledigt" in hinweis.lower() and "<Kennung> gelandet" in hinweis
        assert hinweis.index("Noch offen") < hinweis.index("Nachweislich erledigt") < hinweis.index("<Kennung>")
        text = text.replace("Ergebnis: E2 umgesetzt", "E2 gelandet")
    elif fall == "datum":
        assert "Datum" in hinweis.split("Ersatz: ", 1)[1]
        text = text.replace("2026-01-02", "2026-01-01")
    elif fall == "stopp":
        assert len(maengel) == 1, maengel
        assert "Stopp" in hinweis and "erledigt" in hinweis.lower()
        assert hinweis.index("Noch offen") < hinweis.index("Nachweislich erledigt") < hinweis.index("ohne")
        text = text.replace("Einreih-Stopp eingehalten", "Einreihung abgeschlossen")
    else:
        assert "Geklärt:" in hinweis and URL + "2" in hinweis
        text = chr(10).join([text, f"Geklärt: {URL}2 · erledigt mit {PR}"])
    assert sg.stand_maengel(ticket, text, heute=heute) == []


def test_alle_maengel_auf_einmal(welt, capsys):
    welt.ticket["comments"] += [kommentar("Übergabe alpha", 2), kommentar("Übergabe beta", 3)]
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt, sobald bereit")
    text = chr(10).join([text, f"Geklärt: {URL}88 · ohne Beleg", f"Geklärt: {URL}89 · auch ohne Beleg",
                         "Offen:", "  - Bauteil alpha", "Als Nächstes: bauen"])
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block"
    for wort in ("Blocker", "sobald", URL + "88", URL + "89", URL + "2", URL + "3", "Bauteil alpha", "bauen"):
        assert wort in aus["reason"]
    assert not welt.writes


def test_sauberer_stand_geht_durch(welt, capsys):
    vorher = copy.deepcopy(welt.ticket)
    aus, _ = welt.bericht(capsys)
    assert aus.get("decision") != "block", aus
    assert len(welt.writes) == 2  # Uebergabe und eigener Abschluss-Stand
    assert len(welt.reads) == 1
    assert welt.reads[0][1]["timeout"] <= 5
    assert welt.ticket == vorher
    assert sg.stand_maengel(welt.ticket, AUTO) == []
    assert welt.ticket == vorher


@pytest.mark.parametrize("offen", ["Wartet auf Hans: [entscheidung] Wahl offen", "Fertig: Messung offen",
                                   "Fertig: Blocker: fehlt", "Wartet auf Hans: Welche Variante?"])
def test_offenes_bleibt_gesperrt(offen):
    hand = HAND.replace("Wartet auf Hans: Nichts", offen) if offen.startswith("Wartet") else HAND
    ticket = {"number": 731, "body": "", "comments": [kommentar(hand, 1)]}
    auto = chr(10).join([AUTO, f"Geklärt: {URL}1 · erledigt mit {PR}"] + ([offen] if offen.startswith("Fertig") else []))
    ticket["comments"].append(kommentar(auto, 2))
    assert sg.gegenprobe(ticket)[0] == "gesperrt"
    # Erst die tatsaechliche Klaerung ersetzt den offenen Stand; keine Wortkosmetik.
    if "[entscheidung]" in offen:
        geklaert = chr(10).join([AUTO, "Erledigt: entscheidung", "Ergebnis: Variante gewählt"])
    else:
        geklaert = chr(10).join([HAND, "Ergebnis: Bauteil geprüft, Variante gewählt und freigegeben"])
    ticket["comments"].append(kommentar(geklaert, 3))
    assert sg.gegenprobe(ticket)[0] == "durch"


@pytest.mark.parametrize("merker_schreibbar", [True, False])
def test_block_einmal_je_kette(welt, capsys, monkeypatch, merker_schreibbar):
    aus, _ = welt.bericht(capsys, "ohne Marke")
    assert aus.get("decision") == "block"
    if not merker_schreibbar:
        echt = nachzug._merk_schreiben
        monkeypatch.setattr(nachzug, "_merk_schreiben", lambda v, p, s: False if "vorabprobe" in str(p) else echt(v, p, s))
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt")
    aus, _ = welt.bericht(capsys, text, stop_hook_active=True)
    assert (aus.get("decision") == "block") == merker_schreibbar
    if merker_schreibbar:
        assert not welt.writes
    aus, err = welt.bericht(capsys, text, stop_hook_active=True)
    assert aus.get("decision") != "block"
    assert welt.writes and "Mängel" in err
    welt.writes.clear()
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block" and not welt.writes


@pytest.mark.parametrize("fehler", [OSError("Lesefehler"), TimeoutError("Zeit"), RuntimeError("Programmfehler"),
                                    "json", "gh", "form", "nummer"])
def test_lesefehler_laesst_meldung_laut_durch(welt, capsys, fehler):
    if isinstance(fehler, Exception) or fehler in ("json", "gh"):
        welt.fehler = fehler
    elif fehler == "form":
        welt.ticket["comments"] = "unlesbar"
    else:
        del welt.ticket["number"]
    aus, err = welt.bericht(capsys)
    assert aus.get("decision") != "block", aus
    assert welt.writes
    assert "Vorabprobe" in err and ("Fehler" in err or "nicht" in err)


@pytest.mark.parametrize("fall", ["traeger", "anker", "luecke", "grund"])
@pytest.mark.parametrize("zeilenende", [chr(10), chr(13) + chr(10)])
def test_sperrgrund_nennt_kommentar_link(fall, zeilenende):
    comments = [kommentar(HAND, 1)]
    if fall == "traeger":
        comments[0]["body"] = chr(10).join([HAND, "Blocker: fehlt"])
    elif fall == "grund":
        comments.insert(0, kommentar("Wartet auf Hans: [wahl] Wahl nötig", 9))
    else:
        if fall == "anker":
            comments[0]["body"] = chr(10).join(["## Stand", "Fertig: gebaut"])
        else:
            comments.append(kommentar("Übergabe: Arbeit nötig", 2))
        comments.append(kommentar(AUTO, 3))
    for k in comments:
        k["body"] = k["body"].replace(chr(10), zeilenende)
    ticket = {"number": 731, "body": "", "comments": comments}
    urteil, _, beleg = sg.gegenprobe(ticket)
    assert urteil == "gesperrt"
    assert beleg.endswith(URL + {"traeger": "1", "anker": "1", "luecke": "2", "grund": "9"}[fall])
