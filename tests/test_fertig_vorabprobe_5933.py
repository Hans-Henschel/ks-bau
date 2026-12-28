"""5933: echter --bericht-Weg, nur Fremd-CLI/Dateisystem an Systemgrenzen ersetzt.
V5: Lastprobe bleibt dem Landen vorbehalten; dieser Auftrag landet nicht.
"""
import copy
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
HAND = "## Stand
Fertig: gebaut
Wartet auf Hans: Nichts"
FERTIG = f"FERTIG: gebaut
Ergebnis: gebaut
Befunde: keine
Belege: {PR}"


def kommentar(text, kid):
    return {"body": text, "url": URL + str(kid), "createdAt": "2026-01-01T00:00:00Z"}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    ordner = tmp_path / "731"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(
        "## Rolle
Ticket-Sitzung: x
## Erster Schritt
Starter-Ticket: #732
Meldeweg: kommentar
",
        encoding="utf-8")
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
        if w.fehler:
            raise w.fehler
        assert args[1:3] == ["issue", "view"], args
        return subprocess.CompletedProcess(args, 0, json.dumps(w.ticket), "")

    monkeypatch.setattr(nachzug.subprocess, "run", run)

    def bericht(capsys, text=FERTIG, **extra):
        daten = dict(cwd=str(ordner), session_id="probe-731", last_assistant_message=text, **extra)
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(daten)))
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
        text += f"
Geklärt: {URL}1 · {satz} mit {PR}"
    elif fall == "sobald":
        text = text.replace("Ergebnis: gebaut", "Ergebnis: gebaut, sobald freigegeben")
    elif fall == "vor-anker":
        welt.ticket["comments"].insert(0, kommentar("Alte Notiz", 9))
        text += f"
Geklärt: {URL}9 · repariert mit {PR}"
        erwartet = URL + "9"
    elif fall == "uebergabe":
        welt.ticket["comments"].append(kommentar("Übergabe: Bitte Bauteil prüfen. Keine Antwort nötig", 2))
        erwartet = URL + "2"
    else:
        welt.ticket["comments"][0]["body"] = "## Stand
Fertig: gebaut"
        erwartet = URL + "1"
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block", aus
    assert not welt.writes
    assert erwartet in aus["reason"]
    assert "Ersatz" in aus["reason"] and "Zeile" in aus["reason"]


def test_alle_maengel_auf_einmal(welt, capsys):
    welt.ticket["comments"] += [kommentar("Übergabe alpha", 2), kommentar("Übergabe beta", 3)]
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt, sobald bereit")
    text += f"
Geklärt: {URL}88 · ohne Beleg
Geklärt: {URL}89 · auch ohne Beleg"
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block"
    for wort in ("Blocker", "sobald", URL + "88", URL + "89", URL + "2", URL + "3"):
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


@pytest.mark.parametrize("offen", ["Wartet auf Hans: [entscheidung] Wahl offen", "Fertig: Messung offen",
                                   "Fertig: Blocker: fehlt", "Wartet auf Hans: Welche Variante?"])
def test_offenes_bleibt_gesperrt(offen):
    ticket = {"number": 731, "body": "", "comments": [kommentar(HAND + "
" + offen, 1)]}
    auto = "## Stand — fertig gemeldet
Quelle: FERTIG-Meldung (nachzug)
Wartet auf Hans: Nichts"
    auto += f"
Geklärt: {URL}1 · erledigt mit {PR}"
    ticket["comments"].append(kommentar(auto, 2))
    assert sg.gegenprobe(ticket)[0] == "gesperrt"


def test_block_einmal_je_kette(welt, capsys):
    aus, _ = welt.bericht(capsys, "ohne Marke")
    assert aus.get("decision") == "block"
    text = FERTIG.replace("Ergebnis: gebaut", "Ergebnis: Blocker: fehlt")
    aus, _ = welt.bericht(capsys, text, stop_hook_active=True)
    assert aus.get("decision") == "block"
    assert not welt.writes
    aus, err = welt.bericht(capsys, text, stop_hook_active=True)
    assert aus.get("decision") != "block"
    assert welt.writes and "Mängel" in err
    welt.writes.clear()
    aus, _ = welt.bericht(capsys, text)
    assert aus.get("decision") == "block" and not welt.writes


@pytest.mark.parametrize("fehler", [OSError("Lesefehler"), TimeoutError("Zeit"), RuntimeError("Programmfehler"),
                                    "json", "form", "nummer"])
def test_lesefehler_laesst_meldung_laut_durch(welt, capsys, fehler):
    if isinstance(fehler, Exception):
        welt.fehler = fehler
        # Nur die Probe scheitert; die Schreib-Grenze bleibt erreichbar.
    elif fehler == "form":
        welt.ticket["comments"] = "unlesbar"
    elif fehler == "nummer":
        del welt.ticket["number"]
    else:
        welt.ticket = []
    aus, err = welt.bericht(capsys)
    assert aus.get("decision") != "block", aus
    assert welt.writes
    assert "Vorabprobe" in err and ("Fehler" in err or "nicht" in err)


@pytest.mark.parametrize("fall", ["traeger", "anker", "luecke", "grund"])
def test_sperrgrund_nennt_kommentar_link(fall):
    comments = [kommentar(HAND, 1)]
    if fall == "traeger":
        comments[0]["body"] += "
Blocker: fehlt"
    elif fall == "grund":
        comments.insert(0, kommentar("Wartet auf Hans: [wahl] Wahl nötig", 9))
    else:
        if fall == "anker":
            comments[0]["body"] = "## Stand
Fertig: gebaut"
        else:
            comments.append(kommentar("Übergabe: Arbeit nötig", 2))
        comments.append(kommentar("## Stand — fertig gemeldet
Quelle: FERTIG-Meldung (nachzug)
Wartet auf Hans: Nichts", 3))
    ticket = {"number": 731, "body": "", "comments": comments}
    urteil, _, beleg = sg.gegenprobe(ticket)
    assert urteil == "gesperrt"
    assert beleg.endswith(URL + {"traeger": "1", "anker": "1", "luecke": "2", "grund": "9"}[fall])
