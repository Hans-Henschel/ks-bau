"""#5594 L1a "Helfer bleiben still": Entscheidung von `nachzug.py --bericht` je Eingang.

Echter Eintritt `nachzug.main()`, gh und orca nur als Stub, Orca-Datenbank und Transkripte als Wegwerf-Dateien
in `tmp_path`. Faengt nicht, wann Orca ein Gespraech eintraegt, und keine Schema-Aenderung bei gleicher Version.
"""
import json
import sqlite3

import pytest

from tests import test_melde_weg_2_4403 as melde
from tests.test_melde_weg_2_4403 import SID, Welt, orca_db

keine_sichtbare_landung = melde.keine_sichtbare_landung     # Autouse-Fixture auch fuer diese Datei
BLOCKER = "BLOCKER: Der Shell-Befehl wurde gesperrt."
FELDER = {"zeit", "cwd", "session_id", "ereignis", "schritt", "orca", "orca_anbieter", "umgebungs_chat",
          "transcript_feld", "werkzeug"}


def transkript(pfad, *eintraege):
    pfad.write_text("".join(json.dumps(e) + "\n" for e in eintraege), encoding="utf-8")
    return pfad


def codex(pfad, source):
    return transkript(pfad, {"type": "session_meta", "payload": {"id": SID, "source": source}})


def claude(pfad, entrypoint):
    return transkript(pfad, {"type": "permission-mode"},
                      {"type": "user", "entrypoint": entrypoint, "message": {"content": "x"}})


def messzeilen(welt):
    pfad = welt.basis / "merk" / "nachzug_messung.jsonl"
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z["ereignis"] == "herkunft"]


def still(welt, out):
    return out == "" and welt.sendungen() == [] and welt.kommentare() == []


@pytest.mark.parametrize("source", ["exec", {"subagent": "review"}], ids=["exec", "subagent"])
def test_codex_exec_ohne_stille_marke_bleibt_still(tmp_path, monkeypatch, capsys, source):
    welt = Welt(tmp_path, monkeypatch)
    out, err = welt.hook(capsys, BLOCKER, transcript=codex(tmp_path / "rollout.jsonl", source))
    assert still(welt, out), err
    assert "Transkript: Codex" in err
    assert [z["schritt"] for z in messzeilen(welt)] == [4]


@pytest.mark.parametrize("datenbank", ["da", "fehlt"])
def test_agy_pruefer_feld_still_auch_ohne_datenbank(tmp_path, monkeypatch, capsys, datenbank):
    welt = Welt(tmp_path, monkeypatch)
    if datenbank == "fehlt":
        (welt.appdata / "orca" / "agent-session-domain.db").unlink()
    out1, err1 = welt.hook(capsys, "Die Prüfung ist durch.", agy_pruefer=True)   # ohne Marke: kein Zurueckschicken
    out2, err2 = welt.hook(capsys, BLOCKER, agy_pruefer=True)
    assert still(welt, out1 + out2), err1 + err2
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")                                # bleibt Umgebungs-Marke
    out3, err3 = welt.hook(capsys, BLOCKER)
    assert still(welt, out3), err3
    for err, marke in ((err2, "KS_AGY_PRUEFER"), (err3, "KS_SELBSTLAUF_STILL")):
        zeile, = [z for z in err.splitlines() if "Marke %s" % marke in z]
        assert ("Orca-Datenbank nicht lesbar" in zeile) is (datenbank == "fehlt")


@pytest.mark.parametrize("datenbank", ["da", "fehlt"])
@pytest.mark.parametrize("marke, wert", [("KS_AGY_PRUEFER", "1"), ("KS_OC_SITZUNG_ART", "sub")])
def test_geerbte_werkzeug_marke_in_fremdem_werkzeug_meldet(tmp_path, monkeypatch, capsys, marke, wert, datenbank):
    welt = Welt(tmp_path, monkeypatch)
    if datenbank == "fehlt":
        (welt.appdata / "orca" / "agent-session-domain.db").unlink()
    monkeypatch.setenv(marke, wert)                  # geerbt: der Anschluss dieses Werkzeugs gibt kein Feld mit
    out, err = welt.hook(capsys, BLOCKER)
    assert out == "" and len(welt.sendungen()) == 1, err


def test_schritt5_wird_nur_gemessen_und_sendet(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    orca_db(welt.appdata, chats=[("chat-1", "anderes-gespraech", "antigravity")])
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "chat-1")
    welt.hook(capsys, BLOCKER)
    assert len(welt.sendungen()) == 1
    zeile, = messzeilen(welt)
    assert (zeile["schritt"], zeile["orca"], zeile["umgebungs_chat"]) == (5, "unbekannt", "anders")


def test_mess_zeile_nur_erlaubte_felder(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    orca_db(welt.appdata, chats=[("chat-1", SID, "codex")])
    monkeypatch.setenv("KS_HAKEN_WERKZEUG", "codex")
    monkeypatch.setenv("KS_AGY_PRUEFER", "umgebungswert-7f3a")
    pfad = transkript(tmp_path / "t.jsonl", {"type": "user", "message": {"content": "inhalt-aus-transkript"}})
    welt.hook(capsys, "BLOCKER: token password api_key geheimwort-91", transcript=pfad)
    zeile, = messzeilen(welt)
    assert set(zeile) == FELDER
    assert (zeile["schritt"], zeile["orca"], zeile["orca_anbieter"]) == (2, "bekannt", "codex")
    assert (zeile["transcript_feld"], zeile["werkzeug"], zeile["umgebungs_chat"]) == ("ja", "codex", "fehlt")
    roh = (welt.basis / "merk" / "nachzug_messung.jsonl").read_text(encoding="utf-8")
    for verboten in ("geheimwort", "password", "inhalt-aus-transkript", "umgebungswert"):
        assert verboten not in roh


def test_herkunft_auswertung_falsch_und_leer(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    welt.lauf(["--herkunft"], {})
    leer = capsys.readouterr().out
    assert "keine Messung" in leer and "falsch" not in leer

    chat = ("chat-1", "anderes-gespraech", "claude")
    orca_db(welt.appdata, chats=[chat])
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "chat-1")
    monkeypatch.setenv("KS_HAKEN_WERKZEUG", "codex")
    welt.hook(capsys, "ZWISCHENSTAND: x")
    welt.lauf(["--herkunft"], {})
    vorher = capsys.readouterr().out
    assert "Schritt-5-Treffer: 1, davon falsch: 0, nicht prüfbar: 0" in vorher

    orca_db(welt.appdata, chats=[chat], fruehere=[("chat-1", "claude", SID)])   # Orca kennt sie nachtraeglich
    welt.lauf(["--herkunft"], {})
    nachher = capsys.readouterr().out
    assert "Schritt-5-Treffer: 1, davon falsch: 1, nicht prüfbar: 0" in nachher
    assert "Zeitraum:" in nachher and "codex 1" in nachher
    assert "Codex-Zeilen: transcript_feld ja 0, leer 0, nein 1" in nachher

    (welt.appdata / "orca" / "agent-session-domain.db").unlink()
    welt.lauf(["--herkunft"], {})
    assert "Schritt-5-Treffer: 1, davon falsch: 0, nicht prüfbar: 1" in capsys.readouterr().out


def test_herkunft_prueft_schritt_3_und_4_nach(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    welt.hook(capsys, BLOCKER, session_id="per-marke", agy_pruefer=True)
    welt.hook(capsys, BLOCKER, session_id="per-transkript", transcript=codex(tmp_path / "r.jsonl", "exec"))
    welt.lauf(["--herkunft"], {})
    vorher = capsys.readouterr().out
    orca_db(welt.appdata, fruehere=[("chat-1", "antigravity", "per-marke"), ("chat-1", "codex", "per-transkript")])
    welt.lauf(["--herkunft"], {})                                    # Orca kennt beide nachtraeglich
    nachher = capsys.readouterr().out
    for schritt in (3, 4):
        assert "Schritt-%d-Treffer: 1, davon falsch: 0, nicht prüfbar: 0" % schritt in vorher
        assert "Schritt-%d-Treffer: 1, davon falsch: 1, nicht prüfbar: 0" % schritt in nachher


@pytest.mark.parametrize("bekannt", ["jetzt", "frueher"])
@pytest.mark.parametrize("marke", ["KS_SELBSTLAUF_STILL", "agy_feld", "oc_feld", "sdk-cli"])
def test_orca_bekannter_chat_meldet_trotz_geerbter_marke(tmp_path, monkeypatch, capsys, marke, bekannt):
    welt = Welt(tmp_path, monkeypatch)
    extra, pfad = {}, None
    if marke == "agy_feld":
        extra = {"agy_pruefer": True}
    elif marke == "oc_feld":
        extra = {"oc_sitzung_art": "sub"}
    elif marke == "sdk-cli":
        pfad = claude(tmp_path / "t.jsonl", "sdk-cli")
    else:
        monkeypatch.setenv(marke, "1")
    out, err = welt.hook(capsys, BLOCKER, transcript=pfad, **extra)      # Kennung unbekannt: still
    assert still(welt, out), err
    if bekannt == "jetzt":
        orca_db(welt.appdata, chats=[("chat-1", SID, "claude")])
    else:
        orca_db(welt.appdata, chats=[("chat-1", "neu", "claude")], fruehere=[("chat-1", "claude", SID)])
    out, err = welt.hook(capsys, BLOCKER, transcript=pfad, **extra)
    assert out == "" and len(welt.sendungen()) == 1, err


@pytest.mark.parametrize("zustand", ["fehlt", "gesperrt", "andere_version", "kein_sqlite"])
def test_datenbank_ausfall_meldet_wie_heute(tmp_path, monkeypatch, capsys, zustand):
    welt = Welt(tmp_path, monkeypatch)
    db = orca_db(welt.appdata, chats=[("chat-1", SID, "claude")], version=3 if zustand == "andere_version" else 2)
    sperre = None
    if zustand == "fehlt":
        db.unlink()
    elif zustand == "kein_sqlite":
        db.write_bytes(b"kein sqlite")
    elif zustand == "gesperrt":
        sperre = sqlite3.connect(db)
        sperre.execute("BEGIN EXCLUSIVE")
    try:
        with monkeypatch.context() as m:
            # Eine geerbte AGY-Marke ohne Feld des Anschlusses meldet.
            m.setenv("KS_AGY_PRUEFER", "1")
            out, err = welt.hook(capsys, BLOCKER)
            assert out == "" and len(welt.sendungen()) == 1, err
        out, err = welt.hook(capsys, BLOCKER + " Erneut.")          # anderer Text: sonst greift die Meldungs-Sperre
    finally:
        if sperre is not None:
            sperre.close()
    assert out == "" and len(welt.sendungen()) == 2, err
    assert "Orca-Datenbank nicht lesbar" in err
    assert messzeilen(welt)[-1]["orca"] == "unlesbar"


def test_maschinen_rolle_vor_orca_still(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    orca_db(welt.appdata, chats=[("chat-1", SID, "opencode")])
    out, err = welt.hook(capsys, BLOCKER, agent_name="ks-pruefer")
    assert still(welt, out), err
    assert "Maschinen-Rolle ks-pruefer" in err


@pytest.mark.parametrize("meldeweg, gemeldet", [("worker", True), (None, False)], ids=["worker", "ohne_zeile"])
def test_meldeweg_worker_sdk_cli_sendet(tmp_path, monkeypatch, capsys, meldeweg, gemeldet):
    welt = Welt(tmp_path, monkeypatch, meldeweg=meldeweg)
    out, err = welt.hook(capsys, BLOCKER, transcript=claude(tmp_path / "t.jsonl", "sdk-cli"))
    assert out == "", err
    assert bool(welt.sendungen() or welt.kommentare()) is gemeldet, err


def test_transcript_feld_zaehlt_den_schluessel(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    welt.hook(capsys, BLOCKER, transcript="")                          # Schluessel da, Wert leer
    welt.hook(capsys, BLOCKER)                                         # Schluessel fehlt
    welt.hook(capsys, BLOCKER, transcript=transkript(tmp_path / "t.jsonl", {"type": "user"}))
    assert [z["transcript_feld"] for z in messzeilen(welt)] == ["leer", "nein", "ja"]
