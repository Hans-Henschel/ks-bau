"""#5594 L3 "Marke nachreichen": Halt-Text, Merker, Zusammensetzen und Versand von `nachzug.py --bericht`.

Echter Eintritt `nachzug.main()`, gh und orca nur als Stub, Ticket- und Merk-Ordner in `tmp_path`.
Faengt nicht, ob ein Modell wirklich nur eine Zeile schreibt.
"""
import hashlib
import json

from tests import test_melde_weg_2_4403 as melde
from tests.test_melde_weg_2_4403 import SID, Welt

keine_sichtbare_landung = melde.keine_sichtbare_landung     # Autouse-Fixture auch fuer diese Datei
URL = "https://github.com/o/r/pull/1"
FELDER = "Ergebnis: alles grün\nBefunde: keine\nBelege: %s" % URL
OBEN = "Ich habe das Werkzeug gebaut.\n\n" + FELDER
TRENNER = "\n\n---\n\n"
NEUSCHREIBEN = "Schreibe die Antwort neu"


def halt(welt, capsys, text, **extra):
    """Erster Durchlauf; liefert den Grund der Rueckweisung."""
    out, err = welt.hook(capsys, text, **extra)
    antwort = json.loads(out)
    assert antwort["decision"] == "block", err
    assert welt.sendungen() == [] or extra
    return antwort["reason"]


def nachreichen(welt, capsys, text, **extra):
    out, err = welt.hook(capsys, text, aktiv=True, **extra)
    assert out == "", out + err


def koerper(welt):
    """Koerper der einzigen Orca-Nachricht."""
    ruf, = welt.sendungen()
    return ruf[ruf.index("--body") + 1]


def merker(welt, sid=SID):
    return welt.basis / "merk" / (hashlib.sha256(sid.encode("utf-8")).hexdigest()[:16] + ".oben.json")


def test_bericht_ohne_marke_dann_eine_zeile(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    grund = halt(welt, capsys, OBEN)
    assert grund.startswith("Deine Antwort steht schon im Chat, nur die Marke fehlt.")
    assert NEUSCHREIBEN not in grund and "hänge nur an" not in grund
    assert welt.sendungen() == []
    nachreichen(welt, capsys, "FERTIG: siehe oben")
    assert koerper(welt) == "Ergebnis: alles grün\nBelege: %s\nBefunde: keine" % URL
    assert "Fertig: alles grün" in welt.auto_stand_pruefen()
    assert not merker(welt).exists()

    # Der Halt nennt, was oben fehlt; bleibt auch die zweite Antwort ohne Marke, ist das sichtbar.
    grund = halt(welt, capsys, "Gebaut.\nBefunde: keine", session_id="s-2")
    assert grund.endswith("hänge nur an, was oben fehlt: Ergebnis:, Belege:.")
    out, err = welt.hook(capsys, "siehe oben", aktiv=True, session_id="s-2")
    assert "nichts gesendet" in json.loads(out)["systemMessage"], err
    assert len(welt.sendungen()) == 1


def test_blocker_nachgereicht_beginnt_mit_inhalt(tmp_path, monkeypatch, capsys):
    oben = "Der Zugang zum Server fehlt."
    orca = Welt(tmp_path / "orca", monkeypatch)
    halt(orca, capsys, oben)
    nachreichen(orca, capsys, "**BLOCKER:** siehe oben.")
    assert koerper(orca) == "BLOCKER:\n" + oben

    komm = Welt(tmp_path / "komm", monkeypatch, starter_ticket="872")
    halt(komm, capsys, oben)
    nachreichen(komm, capsys, "BLOCKER")
    text = komm.komm_text("872")
    assert text.split("\n")[0].endswith("BLOCKER — " + oben)
    assert "siehe oben" not in text and "---" not in text


def test_ueberschrift_und_codeblock_bleiben_am_zeilenanfang(tmp_path, monkeypatch, capsys):
    for i, oben in enumerate(("## Stand\nalles rot", "```\nFehler 1\n```", "    eingerückt\n    weiter")):
        welt = Welt(tmp_path / str(i), monkeypatch)
        halt(welt, capsys, "\n" + oben)
        nachreichen(welt, capsys, "BLOCKER: siehe oben")
        assert koerper(welt) == "BLOCKER:\n" + oben


def test_wortgleiche_neufassung_ein_bericht(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "\n  Der Zugang fehlt.\n\n")
    nachreichen(welt, capsys, "BLOCKER: Der Zugang fehlt.  \n")
    assert koerper(welt) == "BLOCKER: Der Zugang fehlt."


def test_umformulierte_neufassung_beide_vollstaendig(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "Der Zugang zum Server fehlt.")
    nachreichen(welt, capsys, "BLOCKER: Ohne Server-Zugang geht es nicht.")
    assert koerper(welt) == "BLOCKER: Ohne Server-Zugang geht es nicht." + TRENNER + "Der Zugang zum Server fehlt."

    zweite = Welt(tmp_path / "siehe", monkeypatch)
    halt(zweite, capsys, "Alt.")
    nachreichen(zweite, capsys, "BLOCKER: siehe oben. Dazu fehlt der Schlüssel.")
    assert koerper(zweite) == "BLOCKER:\nDazu fehlt der Schlüssel." + TRENNER + "Alt."


def test_codebloecke_mit_gleichen_begrenzungen_bleiben(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch, starter_ticket="872")
    oben = "```\nstart\nalt\nende\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    neu = "```\nstart\nneu\nende\n```\n\n| a | b |\n|---|---|\n| 3 | 4 |"
    halt(welt, capsys, oben)
    nachreichen(welt, capsys, "BLOCKER:\n" + neu)
    assert "BLOCKER:\n" + neu + TRENNER + oben in welt.komm_text("872")


def test_nachgereichtes_feld_gewinnt(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, OBEN)
    nachreichen(welt, capsys, "FERTIG: siehe oben\nBefunde: ein Fund")
    assert koerper(welt) == "Ergebnis: alles grün\nBelege: %s\nBefunde: ein Fund" % URL
    assert "Befunde: ein Fund" in welt.auto_stand_pruefen()

    alle = Welt(tmp_path / "alle", monkeypatch)
    halt(alle, capsys, OBEN)
    neu = "https://github.com/o/r/pull/2"
    nachreichen(alle, capsys, "FERTIG: siehe oben\nErgebnis: neu\nBefunde: neue\nBelege:\n- %s" % neu)
    assert koerper(alle) == "Ergebnis: neu\nBelege: %s\nBefunde: neue" % neu
    stand = alle.auto_stand_pruefen()
    assert "Fertig: neu" in stand and "Belege: " + neu in stand and "Befunde: neue" in stand


def test_oben_fertig_neu_blocker(tmp_path, monkeypatch, capsys):
    # Ein oberer Text mit gueltiger Marke entsteht erst durch einen spaeteren Halt; hier direkt abgelegt.
    welt = Welt(tmp_path, monkeypatch)
    oben = "FERTIG: gebaut\n" + FELDER
    merker(welt).parent.mkdir(parents=True)
    merker(welt).write_text(json.dumps({"stand": oben}), encoding="utf-8")
    nachreichen(welt, capsys, "BLOCKER: Der Zugang ist weg.")
    assert welt.sendungen()[0][welt.sendungen()[0].index("--subject") + 1].startswith("BLOCKER ")
    assert koerper(welt) == "BLOCKER: Der Zugang ist weg." + TRENNER + oben
    assert welt.auto_staende() == []


def test_abbruch_dann_neuer_zug_ohne_alten_text(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "Alter Text vor dem Abbruch.")
    # Neuer Zug ohne `stop_hook_active`, der aus anderem Grund haelt (Beleg), dann dessen zweiter Durchlauf.
    halt(welt, capsys, "FERTIG: x\nErgebnis: a\nBefunde: keine\nBelege: keine")
    nachreichen(welt, capsys, "BLOCKER: Neuer Text.")
    assert koerper(welt) == "BLOCKER: Neuer Text."


def test_zwei_sitzungen_im_selben_ordner(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "Text der ersten Sitzung.", session_id="s-a")
    halt(welt, capsys, "Text der zweiten Sitzung.", session_id="s-b")
    nachreichen(welt, capsys, "BLOCKER: siehe oben", session_id="s-a")
    assert koerper(welt) == "BLOCKER:\nText der ersten Sitzung."
    nachreichen(welt, capsys, "BLOCKER: siehe oben", session_id="s-b")
    assert welt.sendungen()[1][welt.sendungen()[1].index("--body") + 1] == "BLOCKER:\nText der zweiten Sitzung."


def test_merker_nicht_schreibbar_alter_halt_text(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    merker(welt).mkdir(parents=True)                      # Ordner an der Stelle der Datei: Schreiben scheitert
    assert halt(welt, capsys, "Der Zugang fehlt.").endswith(NEUSCHREIBEN + ", die Marke zuerst.")
    welt.hook(capsys, "BLOCKER: Der Zugang fehlt ganz.", aktiv=True)
    assert koerper(welt) == "BLOCKER: Der Zugang fehlt ganz."

    ohne = Welt(tmp_path / "ohne", monkeypatch)           # ohne Sitzungs-Kennung gibt es keinen Merker
    assert halt(ohne, capsys, "Der Zugang fehlt.", session_id="").endswith(NEUSCHREIBEN + ", die Marke zuerst.")


def test_zweiter_durchlauf_ohne_merker_wie_heute(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    out, err = welt.hook(capsys, "Immer noch ohne Marke.", aktiv=True)
    assert out == "" and "ohne Marke im zweiten Durchlauf" in err
    assert welt.sendungen() == []
    nachreichen(welt, capsys, "BLOCKER: siehe oben")
    assert koerper(welt) == "BLOCKER: siehe oben"
