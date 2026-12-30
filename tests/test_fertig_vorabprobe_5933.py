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
import abnahme_sicht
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


@pytest.fixture(autouse=True)
def keine_sichtbare_landung(monkeypatch):
    """W17-1: Git-Antwort der Abnahme ist 'keine sichtbare Landung', unabhaengig von einem ks-bau-Klon."""
    monkeypatch.setattr(abnahme_sicht, "_juengste_sichtbare", lambda git, nr: None)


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


@pytest.mark.parametrize("fall", ["geklaert", "belege", "pfad", "semi", "etappe", "datum", "stopp", "luecken_url",
                                 "benannt", "anker-rest", "freie-frage", "anker-blocker"])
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
    elif fall in ("benannt", "anker-rest"):
        ticket["comments"][0]["body"] = HAND.replace("Nichts", "[wahl] Variante wählen")
        if fall == "anker-rest":
            ticket["comments"][0]["body"] = chr(10).join([ticket["comments"][0]["body"], "Als Nächstes: E2 bauen"])
    elif fall in ("freie-frage", "anker-blocker"):
        ticket["comments"][0]["body"] = (HAND.replace("Nichts", "Welche Variante?") if fall == "freie-frage"
                                           else chr(10).join([HAND, "Blocker: fehlt"]))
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
    elif fall in ("benannt", "anker-rest"):
        ersatz = next(m.split("Ersatz: ", 1)[1] for m in maengel if "Offener Grund [wahl]" in m)
        # Die eigene Zeile wortgetreu uebernehmen, nicht selbst eine gueltige Marke erfinden.
        text = chr(10).join([text, ersatz.split(chr(10))[-1]])
        if fall == "anker-rest":
            assert any("Als Nächstes" in m.split("; Ersatz:")[0] and
                       "Geklärt: " + URL + "1" in m for m in maengel)
            text = chr(10).join([text, f"Geklärt: {URL}1 · Arbeit abgeschlossen mit {PR}"])
    elif fall in ("freie-frage", "anker-blocker"):
        assert "neuen `## Stand` als Kommentar" in hinweis
        assert "`Wartet auf Hans: Nichts`" in hinweis and "Sonst nicht FERTIG melden" in hinweis
        # Erst nach der wirklichen Antwort/Reparatur den empfohlenen neuen Hand-Stand schreiben.
        ticket["comments"].append(kommentar(HAND, 2))
    else:
        assert "Geklärt:" in hinweis and URL + "2" in hinweis
        text = chr(10).join([text, f"Geklärt: {URL}2 · erledigt mit {PR}"])
    assert sg.stand_maengel(ticket, text, heute=heute) == []


@pytest.mark.parametrize("anker", [None, "benannt", "freie-frage", "anker-blocker"])
def test_alle_maengel_auf_einmal(welt, capsys, anker):
    if anker == "benannt":
        welt.ticket["comments"][0]["body"] = chr(10).join([
            HAND.replace("Nichts", "[wahl] Variante wählen"), "Als Nächstes: E2 bauen"])
    elif anker == "freie-frage":
        welt.ticket["comments"][0]["body"] = HAND.replace("Nichts", "Welche Variante?")
    elif anker == "anker-blocker":
        welt.ticket["comments"][0]["body"] = chr(10).join([HAND, "Blocker: fehlt"])
    welt.ticket["comments"] += [kommentar("Übergabe alpha", 2), kommentar("Übergabe beta", 3)]
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt, sobald bereit")
    text = chr(10).join([text, f"Geklärt: {URL}88 · ohne Beleg", f"Geklärt: {URL}89 · auch ohne Beleg",
                         "Offen:", "  - Bauteil alpha", "Als Nächstes: bauen"])
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block"
    for wort in ("Blocker", "sobald", URL + "88", URL + "89", URL + "2", URL + "3", "Bauteil alpha", "bauen"):
        assert wort in aus["reason"]
    assert not welt.writes
    korrigiert = chr(10).join([AUTO, f"Geklärt: {URL}2 · erledigt mit {PR}",
                               f"Geklärt: {URL}3 · erledigt mit {PR}"])
    if anker == "benannt":
        assert any("Als Nächstes" in m.split("; Ersatz:")[0] and
                   "Geklärt: " + URL + "1" in m for m in aus["reason"].split("Zeile "))
        ersatz = next(m.split("Ersatz: ", 1)[1] for m in aus["reason"].split("Zeile ")
                      if "Offener Grund [wahl]" in m)
        erledigt = ersatz.split(chr(10))[1] if chr(10) in ersatz else ersatz
        korrigiert = chr(10).join([korrigiert, erledigt, f"Geklärt: {URL}1 · Arbeit abgeschlossen mit {PR}"])
    elif anker is not None:
        assert "neuen `## Stand` als Kommentar" in aus["reason"]
        welt.ticket["comments"].append(kommentar(HAND, 4))
        # Die alten Uebergaben liegen nun vor dem neuen, geklaerten Hand-Stand.
        korrigiert = AUTO
    assert sg.stand_maengel(welt.ticket, korrigiert) == []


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


def test_block_einmal_je_kette(welt, capsys):
    # Geaendertes Soll (Fund 1): Adapter verwerfen einen zweiten Block, daher nach Form-Block laut senden.
    aus, _ = welt.bericht(capsys, "ohne Marke")
    assert aus.get("decision") == "block"
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt")
    aus, err = welt.bericht(capsys, text, stop_hook_active=True)
    assert aus.get("decision") != "block"
    assert len(welt.writes) == 2 and "Mängel" in err
    welt.writes.clear()
    aus, _ = welt.bericht(capsys, text)
    # Fund 6: derselbe zugestellte Stand ist auch in einer neuen Kette kein neuer Versand.
    assert aus.get("decision") != "block" and not welt.writes
    aus, _ = welt.bericht(capsys, text.replace("fehlt", "noch offen"))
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


def test_zweiter_durchlauf_sendet_immer(welt, capsys):
    # Naechster Bestand: test_block_einmal_je_kette; hier direkt der Adapter-Zweitdurchlauf.
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: gebaut, sobald bereit")
    aus, err = welt.bericht(capsys, text, stop_hook_active=True)
    assert aus.get("decision") != "block", aus
    assert len(welt.writes) == 2
    assert "Mängel" in err


def test_langsames_lesen_laesst_versandzeit(welt, capsys, monkeypatch, tmp_path):
    # Naechster Bestand: test_lesefehler_laesst_meldung_laut_durch; dort verbraucht Lesen keine Zeit.
    auftrag = tmp_path / "731" / "Auftrag.md"
    auftrag.write_text(auftrag.read_text(encoding="utf-8").replace("Planer: #732", ""), encoding="utf-8")
    uhr, aufrufe = [0.0], []
    monkeypatch.setattr(nachzug, "_monotonic", lambda: uhr[0])

    def run(args, **kw):
        aufrufe.append(args)
        assert kw["timeout"] >= 1
        if args[1:3] == ["cat-file", "-t"]:
            uhr[0] += 0.1
            return subprocess.CompletedProcess(args, 0, "blob", "")
        if args[-1] == "number,title,body,comments,labels,state":
            uhr[0] += kw["timeout"]
            raise subprocess.TimeoutExpired(args, kw["timeout"])
        uhr[0] += 0.66
        if args[1:3] == ["issue", "comment"]:
            welt.writes.append(args)
            roh = ""
        else:
            assert args[1:3] == ["issue", "view"], args
            roh = json.dumps({"body": "## Erster Schritt" + chr(10) + "Planer: #732"}) if args[-1] == "body" else json.dumps({"state": "OPEN"})
        return subprocess.CompletedProcess(args, 0, roh, "")

    monkeypatch.setattr(nachzug.subprocess, "run", run)
    aus, err = welt.bericht(capsys, FERTIG.replace(PR, "docs/x.md"), stop_hook_active=True)
    assert aus.get("decision") != "block", aus
    assert "Vorabprobe" in err and "nicht abgeschlossen" in err
    assert len(welt.writes) == 2, (aufrufe, err)
    assert [a[3] for a in welt.writes] == ["732", "731"]
    assert any(a[-1] == "body" for a in aufrufe)
    assert any(a[-1] == "state" for a in aufrufe)
    assert uhr[0] < nachzug.HOOK_FRIST_SEKUNDEN


@pytest.mark.parametrize("zweiter", [False, True])
def test_gueltiger_beleg_genuegt_bei_zeitnot(welt, capsys, monkeypatch, tmp_path, zweiter):
    # Naechster Bestand: test_beleg_je_lauf_einmal_geprueft hat nur zwei schnelle Pfade,
    # keine gueltige URL vor neun langsamen Pfaden und prueft daher nicht den Abbruch trotz Beleg.
    auftrag = tmp_path / "731" / "Auftrag.md"
    auftrag.write_text(auftrag.read_text(encoding="utf-8").replace("Planer: #732", ""), encoding="utf-8")
    uhr = [0.0]
    monkeypatch.setattr(nachzug, "_monotonic", lambda: uhr[0])

    def run(args, **kw):
        if args[1:3] == ["cat-file", "-t"]:
            uhr[0] += 0.7
            return subprocess.CompletedProcess(args, 0, "blob", "")
        if args[-1] == "number,title,body,comments,labels,state":
            uhr[0] += kw["timeout"]
            raise subprocess.TimeoutExpired(args, kw["timeout"])
        assert kw["timeout"] >= 1
        uhr[0] += 0.66
        if args[1:3] == ["issue", "comment"]:
            welt.writes.append(args)
            roh = ""
        else:
            roh = json.dumps({"body": "Planer: #732"} if args[-1] == "body" else {"state": "OPEN"})
        return subprocess.CompletedProcess(args, 0, roh, "")

    monkeypatch.setattr(nachzug.subprocess, "run", run)
    text = FERTIG.replace(PR, PR + " " + " ".join(f"docs/beleg{i}.md" for i in range(9)))
    aus, err = welt.bericht(capsys, text, stop_hook_active=zweiter)
    assert aus.get("decision") != "block", (aus, err)
    assert [a[3] for a in welt.writes] == ["732", "731"], err
    assert "nicht bestätigt" in err or "nicht bestaetigt" in err
    assert uhr[0] < nachzug.HOOK_FRIST_SEKUNDEN


@pytest.mark.parametrize("zweiter", [False, True])
def test_beleg_je_lauf_einmal_geprueft(welt, capsys, monkeypatch, tmp_path, zweiter):
    # Naechster Bestand: test_langsames_lesen_laesst_versandzeit; nur ein Beleg und nur Zweitdurchlauf.
    auftrag = tmp_path / "731" / "Auftrag.md"
    auftrag.write_text(auftrag.read_text(encoding="utf-8").replace("Planer: #732", ""), encoding="utf-8")
    uhr, aufrufe = [0.0], []
    monkeypatch.setattr(nachzug, "_monotonic", lambda: uhr[0])

    def run(args, **kw):
        aufrufe.append(args)
        assert kw["timeout"] >= 1
        if args[1:3] == ["cat-file", "-t"]:
            uhr[0] += 0.1
            return subprocess.CompletedProcess(args, 0, "blob", "")
        if args[-1] == "number,title,body,comments,labels,state":
            # Alle Pfad-Belege muessen bereits vor dem haengenden Lesen geprueft sein.
            assert [a[-1] for a in aufrufe if a[1:3] == ["cat-file", "-t"]] == [
                "origin/main:docs/x.md", "origin/main:docs/y.md"]
            uhr[0] += kw["timeout"]
            raise subprocess.TimeoutExpired(args, kw["timeout"])
        uhr[0] += 0.66
        if args[1:3] == ["issue", "comment"]:
            welt.writes.append(args)
            roh = ""
        else:
            assert args[1:3] == ["issue", "view"], args
            roh = json.dumps({"body": "Planer: #732"}) if args[-1] == "body" else json.dumps({"state": "OPEN"})
        return subprocess.CompletedProcess(args, 0, roh, "")

    monkeypatch.setattr(nachzug.subprocess, "run", run)
    text = FERTIG.replace(PR, "docs/x.md docs/y.md docs/x.md")
    for _ in range(2):  # Neuer Hook-Kontext: derselbe Beleg muss erneut frisch geprueft werden.
        aufrufe.clear()
        welt.writes.clear()
        uhr[0] = 0.0
        extra = {"stop_hook_active": True} if zweiter else {}
        aus, err = welt.bericht(capsys, text, **extra)
        assert aus.get("decision") != "block", aus
        assert "Vorabprobe" in err and "nicht abgeschlossen" in err
        assert [a[3] for a in welt.writes] == ["732", "731"], (aufrufe, err)
        assert [a[-1] for a in aufrufe if a[1:3] == ["cat-file", "-t"]] == [
            "origin/main:docs/x.md", "origin/main:docs/y.md"]
        assert uhr[0] < nachzug.HOOK_FRIST_SEKUNDEN
        # Wiederholte Zustellung erlauben, ohne den Hook-Kontext selbst zu ersetzen.
        monkeypatch.setattr(nachzug, "_merk_lesen", lambda pfad: None)


@pytest.mark.parametrize("fall", ["abschnitt", "luecke", "mehrfach", "entscheid", "entscheid-ohne-wartet"])
def test_liste_nennt_nur_echte_sperren(fall):
    # Naechster Bestand: test_alle_maengel_auf_einmal; keine freien Gruende, Hans-Entscheide oder Mehrfach-Saetze.
    ticket = {"number": 731, "body": "", "comments": [kommentar(HAND, 1)]}
    text = AUTO
    if fall in ("abschnitt", "luecke"):
        ticket["body"] = chr(10).join(["## Wartet auf Hans", "Welche Variante?"])
        ticket["comments"].append(kommentar("Übergabe: Arbeit nötig" if fall == "abschnitt" else "Wartet auf Hans: Welche Variante?", 2))
    elif fall == "mehrfach":
        text = chr(10).join([text, "Ergebnis: Ursache gemessen; Wert abgelesen; Termin 2027-02-01 und 2028-03-02; E2 umgesetzt; E3 umgesetzt; E4 und E5 umgesetzt; Messung abgeschlossen 2029-04-03"])
    else:
        entscheid = chr(10).join(["## Entscheid", "bleibt offen"] + (["Wartet auf Hans: Nichts"] if fall == "entscheid" else []))
        ticket["comments"].insert(0, kommentar(entscheid, 9))
        if fall == "entscheid-ohne-wartet":
            ticket["comments"][1]["body"] = chr(10).join(["## Stand", "Fertig: gebaut"])
    maengel = sg.stand_maengel(ticket, text, heute=datetime.date(2026, 1, 1))
    hinweis = chr(10).join(maengel)
    assert maengel
    assert "[None]" not in hinweis
    if fall in ("abschnitt", "luecke"):
        assert len(maengel) == 1, maengel
        assert URL + "2" in hinweis
    elif fall == "mehrfach":
        for treffer in ("Ursache gemessen", "Wert abgelesen", "2027-02-01", "2028-03-02", "E2", "E3"):
            assert any(treffer in m.split("; Ersatz:")[0].split("): ", 1)[-1] for m in maengel), treffer
        for treffer in ("Datum 2027-02-01", "Datum 2028-03-02", "E3 nicht eng", "E4, E5 nicht eng", "nicht als erledigt ausgewiesen: Wert abgelesen", "nicht als erledigt ausgewiesen: Messung abgeschlossen 2029-04-03", "Datum 2029-04-03"):
            assert treffer in hinweis
    else:
        assert "Nur ein neuer `## Entscheid` von Hans hebt das auf; sonst nicht FERTIG melden." in hinweis
        assert "Ersatz: neuer Hand-Stand" not in hinweis
        assert "Sperrwort ‚Stopp‘" not in hinweis
        ticket["comments"].append(kommentar(chr(10).join(["## Entscheid", "aufgehoben", "Wartet auf Hans: Nichts"]), 10))
        assert sg.stand_maengel(ticket, text, heute=datetime.date(2026, 1, 1)) == []


def test_schon_zugestellt_blockt_nicht(welt, capsys):
    # Naechster Bestand: test_block_einmal_je_kette; dort war ein erneuter Block bislang Soll.
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: gebaut, sobald bereit")
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block"
    welt.bericht(capsys, text, stop_hook_active=True)
    assert len(welt.writes) == 2
    welt.writes.clear()
    welt.reads.clear()
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") != "block", aus
    assert not welt.writes and not welt.reads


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
    # URL-loser Grund darf den bekannten Link des gesperrten Auto-Stands nicht loeschen.
    ohne_url = {"number": 731, "body": "", "comments": [
        {"body": "Wartet auf Hans: [wahl] Wahl nötig"},
        kommentar(AUTO.replace(chr(10), zeilenende), 1),
    ]}
    urteil, _, beleg = sg.gegenprobe(ohne_url)
    assert urteil == "gesperrt"
    assert beleg.endswith(URL + "1")
