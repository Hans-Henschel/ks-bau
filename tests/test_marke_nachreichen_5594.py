"""#5594 L3 "Marke nachreichen": Halt-Text, Merker, Zusammensetzen und Versand von `nachzug.py --bericht`.

Echter Eintritt `nachzug.main()`, gh und orca nur als Stub, Ticket- und Merk-Ordner in `tmp_path`.
Faengt nicht, ob ein Modell wirklich nur eine Zeile schreibt.
"""
import hashlib
import json
import os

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
    assert NEUSCHREIBEN not in grund and "hänge nur an" not in grund and "`" not in grund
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
        assert koerper(welt) == "BLOCKER:\n\n" + oben


def test_wortgleiche_neufassung_ein_bericht(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "\n  Der Zugang fehlt.\n\n")
    nachreichen(welt, capsys, "BLOCKER: Der Zugang fehlt.  \n")
    assert koerper(welt) == "BLOCKER:\n\n  Der Zugang fehlt."      # das Ende kuerzt erst der Versand


def test_oberer_bericht_steht_zuerst_nachtrag_darunter(tmp_path, monkeypatch, capsys):
    oben = "Der Zugang zum Server fehlt."
    for i, neu in enumerate(("Ohne Server-Zugang geht es nicht.", "siehe oben. Dazu fehlt der Schlüssel.",
                             "**wichtig:** siehe oben  \nzweite Zeile")):
        welt = Welt(tmp_path / str(i), monkeypatch, starter_ticket="872")
        halt(welt, capsys, oben)
        nachreichen(welt, capsys, "BLOCKER: " + neu)
        assert "BLOCKER:\n" + oben + TRENNER + neu in welt.komm_text("872"), neu


def test_codebloecke_mit_gleichen_begrenzungen_bleiben(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch, starter_ticket="872")
    oben = "```\nstart\nalt\nende\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    neu = "```\nstart\nneu\nende\n```\n\n| a | b |\n|---|---|\n| 3 | 4 |"
    halt(welt, capsys, oben)
    nachreichen(welt, capsys, "BLOCKER:\n" + neu)
    assert "BLOCKER:\n" + oben + TRENNER + neu in welt.komm_text("872")


def test_nachgereichtes_feld_zaehlt_nur_wenn_es_oben_fehlt(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    assert halt(welt, capsys, "Ergebnis: alles grün\nBelege: %s" % URL).endswith("fehlt: Befunde:.")
    nachreichen(welt, capsys, "FERTIG: siehe oben\nErgebnis: anders\nBefunde: ein Fund")
    assert koerper(welt) == "Ergebnis: alles grün\nBelege: %s\nBefunde: ein Fund" % URL
    stand = welt.auto_stand_pruefen()
    assert "Fertig: alles grün" in stand and "Befunde: ein Fund" in stand


def test_normaler_bericht_mit_liste_bleibt_unveraendert(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    out, err = welt.hook(capsys, "FERTIG: x\nErgebnis: gebaut\n- Test fehlgeschlagen\nBefunde: keine\nBelege: %s" % URL)
    assert out == "", out + err
    assert koerper(welt) == "Ergebnis: gebaut\nBelege: %s\nBefunde: keine" % URL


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


def stoerung(monkeypatch, name, endungen):
    """`os.<name>` scheitert fuer Ziele mit einer der `endungen`."""
    echt = getattr(os, name)

    def kaputt(*args):
        if str(args[-1]).endswith(endungen):
            raise PermissionError("synthetisch")
        return echt(*args)

    monkeypatch.setattr(os, name, kaputt)


def test_merker_unlesbar_sendet_nie_nur_siehe_oben(tmp_path, monkeypatch, capsys):
    for i, neu in enumerate(("BLOCKER: siehe oben", "siehe oben", "FERTIG: **siehe oben**.")):
        welt = Welt(tmp_path / str(i), monkeypatch)
        halt(welt, capsys, "Der Zugang fehlt.")
        merker(welt).write_text("{kaputt", encoding="utf-8")
        out, err = welt.hook(capsys, neu, aktiv=True)
        meldung = json.loads(out)["systemMessage"]
        assert "nicht lesbar" in meldung and "nichts gesendet" in meldung and "nicht lesbar" in err
        assert welt.sendungen() == [] and welt.kommentare() == []
        assert merker(welt).exists()

    eigen = Welt(tmp_path / "eigen", monkeypatch)
    halt(eigen, capsys, "Der Zugang fehlt.")
    merker(eigen).write_text("{kaputt", encoding="utf-8")
    out, err = eigen.hook(capsys, "BLOCKER: Der Zugang fehlt ganz.", aktiv=True)
    assert "nicht lesbar" in json.loads(out)["systemMessage"], err
    assert koerper(eigen) == "BLOCKER: Der Zugang fehlt ganz."


def test_nicht_entfernbarer_alter_merker_gilt_nicht(tmp_path, monkeypatch, capsys):
    beleg_halt = "FERTIG: x\nErgebnis: a\nBefunde: keine\nBelege: keine"
    welt = Welt(tmp_path, monkeypatch)
    halt(welt, capsys, "Alter Text.")
    with monkeypatch.context() as m:                          # weder loeschen noch leeren
        stoerung(m, "remove", (".oben.json",))
        stoerung(m, "replace", (".oben.json",))
        halt(welt, capsys, beleg_halt)
        nachreichen(welt, capsys, "BLOCKER: Neuer Text.")
    assert koerper(welt) == "BLOCKER: Neuer Text."
    out, err = welt.hook(capsys, "Frischer Text.")         # ein neu abgelegter Text hebt die Sperre auf
    assert "nur die Marke fehlt" in json.loads(out)["reason"], err
    nachreichen(welt, capsys, "BLOCKER: siehe oben")
    assert welt.sendungen()[1][welt.sendungen()[1].index("--body") + 1] == "BLOCKER:\nFrischer Text."

    ganz = Welt(tmp_path / "ganz", monkeypatch)               # auch die Sperre scheitert: laut
    halt(ganz, capsys, "Alter Text.")
    with monkeypatch.context() as m:
        stoerung(m, "remove", (".oben.json",))
        stoerung(m, "replace", (".oben.json", ".sperre"))
        out, err = ganz.hook(capsys, beleg_halt)
        assert json.loads(out)["systemMessage"] and err        # der Ausfall der Sperre wird gemeldet
        ganz.hook(capsys, "BLOCKER: Neuer Text.", aktiv=True)
    assert koerper(ganz) == "BLOCKER: Neuer Text."


def test_siehe_oben_varianten_und_echter_inhalt(tmp_path, monkeypatch, capsys):
    rein = ("BLOCKER: **siehe oben**", "BLOCKER: _siehe oben_.", "BLOCKER: **siehe oben.**",
            "BLOCKER. siehe oben", "BLOCKER (5594): siehe oben")
    for i, neu in enumerate(rein):
        welt = Welt(tmp_path / str(i), monkeypatch)
        halt(welt, capsys, "Alt.")
        nachreichen(welt, capsys, neu)
        assert koerper(welt) == "BLOCKER:\nAlt.", neu

    for i, satz in enumerate(("siehe oben genannte Datei fehlt", "siehe oben (Zeile 3) fehlt der Schlüssel")):
        welt = Welt(tmp_path / ("satz%d" % i), monkeypatch)
        halt(welt, capsys, "Alt.")
        nachreichen(welt, capsys, "BLOCKER: " + satz)
        assert koerper(welt) == "BLOCKER:\nAlt." + TRENNER + satz


def test_eingerueckter_nachgereichter_text_bleibt_zeichengleich(tmp_path, monkeypatch, capsys):
    block = "    eingerueckt\n    zweite"
    for i, (neu, rest) in enumerate((("BLOCKER: siehe oben.\n" + block, "siehe oben.\n" + block),
                                     ("BLOCKER:\n\n  \n" + block, block))):
        welt = Welt(tmp_path / str(i), monkeypatch, starter_ticket="872")
        halt(welt, capsys, "Alt.")
        nachreichen(welt, capsys, neu)
        assert "BLOCKER:\nAlt." + TRENNER + rest in welt.komm_text("872"), neu


def test_feld_nur_siehe_oben_nimmt_den_oberen_wert(tmp_path, monkeypatch, capsys):
    for i, wert in enumerate(("siehe oben", "**siehe oben**.", "`siehe oben`")):
        welt = Welt(tmp_path / str(i), monkeypatch)
        halt(welt, capsys, OBEN)
        nachreichen(welt, capsys, "FERTIG: siehe oben\nErgebnis: %s\nBefunde: %s\nBelege: %s" % (wert, wert, wert))
        assert koerper(welt) == "Ergebnis: alles grün\nBelege: %s\nBefunde: keine" % URL, wert
        assert "Fertig: alles grün" in welt.auto_stand_pruefen()
