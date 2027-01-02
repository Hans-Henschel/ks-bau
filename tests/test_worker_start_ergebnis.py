"""#3028 T2-I (Beispiel 8): der ERGEBNIS-Block am Ende jeder Routine, Inhalt aus der echten Wegwerf-Ablage."""
import re
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import worker_ablage as wa
import worker_start as ws
import worker_tafel as wt
import test_worker_start as tws
from test_worker_start import FALL_9009, SKRIPT_AUS, Fake, lauf

ort = tws.ort   # dieselbe Fixture (Hauptordner-Attrappe)


def block(ausgabe):
    """Der letzte Block der Ausgabe, der mit `ERGEBNIS ·` beginnt (so liest ihn der Bot)."""
    assert "ERGEBNIS · " in ausgabe
    return ausgabe[ausgabe.rindex("ERGEBNIS · "):].rstrip().splitlines()


def kern(text):
    return [z for z in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines() if z.strip()]


def test_neuer_fall_dann_bekannter_offener_fall(ort):
    skript = dict(SKRIPT_AUS, melden=[FALL_9009])
    rc, aus = lauf(ort, Fake(ort, modell="nein", skript=skript))
    zeilen = block(aus)
    gespeichert = wa.lage_lesen()["laeufe"][0]
    assert rc == 0 and "HANDLUNGSBEDARF: 1 neue Fälle" in aus
    assert zeilen[0] == ("ERGEBNIS · aufraeumen · Exit 0 · Handlungsbedarf ja (1 neue Fälle, 1 offen) · Lauf %d"
                         % gespeichert["id"])
    assert zeilen[1:] == kern(wa.berichte("aufraeumen")[-1]["body"]) and "<!--" not in "\n".join(zeilen)
    rc, aus = lauf(ort, Fake(ort, modell="nein", skript=skript))
    assert rc == 0 and block(aus)[0] == ("ERGEBNIS · aufraeumen · Exit 0 · Handlungsbedarf nein (1 offen) · Lauf %d"
                                         % (gespeichert["id"] + 1))


def test_ideenzeile_nur_bei_neuen_vorschlaegen_im_block():
    """E14a: `0 neu` faellt aus dem Block (vor der Zaehlung); `1 neu` steht oben drin."""
    ohne = "Ideen-Vorschl\u00e4ge: 0 neu, 3 offen insgesamt"
    mit = "Ideen-Vorschl\u00e4ge: 1 neu, 3 offen insgesamt"
    rumpf = "\n".join("Zeile %02d" % i for i in range(25))
    nr = wa.lauf_schreiben("wackler", "bericht", "Kopf\n\n" + ohne + "\n\n" + rumpf, None, False)
    block_ohne = ws.ergebnis_block("wackler", 0, nr, 0).splitlines()
    assert ohne not in "\n".join(block_ohne) and block_ohne[1] == "Kopf"
    nr = wa.lauf_schreiben("wackler", "bericht", "Kopf\n\n" + mit + "\n\n" + rumpf, None, False)
    block_mit = ws.ergebnis_block("wackler", 0, nr, 0).splitlines()
    assert block_mit[1:3] == ["Kopf", mit]
    assert block_mit[-1].startswith("\u2026 12 weitere Zeilen weggelassen")


@pytest.mark.parametrize("zeile,anzahl,gezeigt", [("kurz", 40, 15), ("x" * 400, 10, 3)])
def test_kuerzung_nennt_zahl_und_fundort(zeile, anzahl, gezeigt):
    body = "\n\n".join("%02d %s" % (i, zeile) for i in range(anzahl))
    nr = wa.lauf_schreiben("wackler", "bericht", body, None, False)
    zeilen = ws.ergebnis_block("wackler", 0, nr, 0).splitlines()
    assert zeilen[1:-1] == kern(body)[:gezeigt]
    assert zeilen[-1] == ("… %d weitere Zeilen weggelassen (voll: worker.sqlite, Lauf %d; "
                          "`worker_ablage.berichte('wackler')`)" % (anzahl - gezeigt, nr))


def test_ueberlange_einzelzeile_nennt_abgeschnittene_zeichen():
    nr = wa.lauf_schreiben("wackler", "bericht", "y" * 1600, None, False)
    zeilen = ws.ergebnis_block("wackler", 0, nr, 0).splitlines()
    assert zeilen[1] == "y" * 1500 and zeilen[2].startswith("… 100 Zeichen einer Zeile abgeschnitten (voll: ")


def test_fehlerlauf_beginnt_mit_fehler(ort):
    rc, aus = lauf(ort, Fake(ort, skript=ws.WorkerFehler("Skript kaputt")))
    zeilen = block(aus)
    nr = wa.lage_lesen()["laeufe"][0]["id"]
    assert rc == 1 and zeilen[0] == ("ERGEBNIS · aufraeumen · Exit 1 · FEHLER · Handlungsbedarf ja "
                                     "(Fehlerlauf, 0 offen) · Lauf %d" % nr)
    assert "Skript kaputt" in zeilen[1]


def test_ablage_fehler_zeigt_keinen_alten_lauf_als_erfolg(ort, monkeypatch):
    wa.lauf_schreiben("aufraeumen", "bericht", "ALTER BERICHT", None, False)

    def kaputt(routine):
        raise ws.WorkerFehler("Ablage nicht beschreibbar: Test")

    monkeypatch.setattr(ws, "start_marke_schreiben", kaputt)
    rc, aus = lauf(ort, Fake(ort))
    zeilen = block(aus)
    assert rc == 1 and zeilen[0].startswith("ERGEBNIS · aufraeumen · Exit 1 · FEHLER · ")
    assert zeilen[0].endswith("Lauf nicht gespeichert") and "ALTER BERICHT" not in aus
    assert "Ablage nicht beschreibbar" in zeilen[1]


def test_trockenlauf_ohne_block(ort):
    rc, aus = lauf(ort, Fake(ort), trocken=True)
    assert rc == 0 and "ERGEBNIS ·" not in aus


# --- gekapselte Routinen: echte Huelle (echter Kindprozess), echter Handeintrag --------------------
@pytest.fixture
def kapsel(monkeypatch):
    """Ersetzt nur, WELCHES Programm laeuft: das Pruef-/Sicherungs-Skript wird ein Python-Kind."""
    echt = ws.Aussen.durchreichen
    kind = {"code": "", "tafel_rc": None}

    def durchreichen(self, argv):
        if "lauf-eintragen" in argv:
            return wt.main(argv[2:]) if kind["tafel_rc"] is None else kind["tafel_rc"]
        if "start-eintragen" in argv or "stichprobe" in argv:
            return 0
        return echt(self, [sys.executable, "-c", kind["code"]])

    monkeypatch.setattr(ws.Aussen, "durchreichen", durchreichen)
    monkeypatch.setattr(shutil, "which", lambda name: "PWSH-" + name)
    monkeypatch.setattr(sys, "path", list(sys.path))
    return kind


@pytest.mark.parametrize("routine", sorted(ws.GEKAPSELTE_ROUTINEN))
@pytest.mark.parametrize("exit_code", [0, 3])
def test_gekapselt_traegt_letzte_ausgabezeilen(kapsel, capfdbinary, routine, exit_code, monkeypatch, tmp_path):
    monkeypatch.setenv("KS_LANGFUSE_ABLAGE", str(tmp_path))
    kapsel["code"] = ("import sys\nfor i in range(30): print('Zeile %%02d' %% i)\n"
                      "sys.stdout.write('-- Ergebnis: fertig'); sys.exit(%d)" % exit_code)
    assert ws.main([routine]) == exit_code
    zeilen = block(capfdbinary.readouterr().out.decode("utf-8"))
    gespeichert = wa.lage_lesen()["laeufe"][0]
    assert "-- Ergebnis: fertig" in gespeichert["body"] and "Zeile 11" in gespeichert["body"]
    assert "Zeile 10" not in gespeichert["body"]
    assert "(11 ältere Ausgabezeilen nicht gespeichert" in gespeichert["body"]
    stand = ("Handlungsbedarf nein (0 offen)" if not exit_code
             else "FEHLER · Handlungsbedarf ja (Fehlerlauf, 0 offen)")
    assert zeilen[0] == "ERGEBNIS · %s · Exit %d · %s · Lauf %d" % (routine, exit_code, stand, gespeichert["id"])
    assert zeilen[1:-1] == kern(gespeichert["body"])[-15:] and "-- Ergebnis: fertig" in zeilen
    if routine == "langfuse-sicherung" and exit_code == 3:
        # Gewollte Zusatzzeile zaehlt mit; alle anderen Faelle bleiben unveraendert.
        assert re.fullmatch(
            r"ABBRUCH Exit 3 \(0x00000003\) · Kind-Ende .+ · letzte Ausgabe: -- Ergebnis: fertig",
            zeilen[-2])
        weggelassen = 7
    else:
        weggelassen = 6
    assert zeilen[-1].startswith("… %d frühere Zeilen weggelassen (voll: worker.sqlite, Lauf " % weggelassen)


def test_gekapselt_ohne_ausgabe_erfindet_nichts(kapsel, capfdbinary):
    kapsel["code"] = "pass"
    assert ws.main(["langfuse-sicherung"]) == 0
    assert block(capfdbinary.readouterr().out.decode("utf-8"))[1:] == ["keine Ergebniszeile des Skripts"]


def test_gekapselt_eintrag_gescheitert_ist_fehler_ohne_alten_lauf(kapsel, capfdbinary):
    wa.lauf_schreiben("langfuse-sicherung", "bericht", "ALTER BERICHT", None, False)
    kapsel.update(code="print('Sicherung ok')", tafel_rc=1)
    assert ws.main(["langfuse-sicherung"]) == 1
    zeilen = block(capfdbinary.readouterr().out.decode("utf-8"))
    assert zeilen[0].startswith("ERGEBNIS · langfuse-sicherung · Exit 1 · FEHLER · ")
    assert zeilen[0].endswith("Lauf nicht gespeichert")
    assert zeilen[1:] == ["Ablage-Eintrag fehlgeschlagen (Exit 1)", "Sicherung ok"]


EINTRAG = {"quelle": "Job 4711", "grund": "Log nicht lesbar", "auswirkung": "Testnamen fehlen"}
EINTRAG_ZEILE = "Eingeschränkt: Job 4711: Log nicht lesbar (Testnamen fehlen)"


@pytest.mark.parametrize("neu", [0, 1])
def test_einschraenkung_steht_im_block_auch_bei_exit_0(neu):
    nr = wa.lauf_schreiben("wackler", "bericht", "Bericht", None, False, eingeschraenkt=[EINTRAG])
    zeilen = ws.ergebnis_block("wackler", 0, nr, neu).splitlines()
    assert zeilen[0].startswith("ERGEBNIS · wackler · Exit 0 · ")
    assert zeilen[1:] == ["Bericht", EINTRAG_ZEILE]


def test_starter_lauf_traegt_einschraenkung_im_block(ort):
    rc, aus = lauf(ort, Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, eingeschraenkt=[EINTRAG])))
    assert rc == 0 and block(aus)[-1] == EINTRAG_ZEILE


# Zur Laufzeit zusammengesetzt: der Commit-Riegel soll die Testdatei nicht fuer ein Geheimnis halten.
TOKEN = "ghp_" + "Ab1" * 12
PASSWORT = "Qz7" * 8
ZUWEISUNG = 'secret = "%s"' % PASSWORT


def test_gekapselt_schwaerzt_geheimnis_verdacht_in_ablage_und_block(kapsel, capfdbinary):
    kapsel["code"] = ("import sys\nprint('davor')\nprint(%r, file=sys.stderr)\nsys.stderr.flush()\n"
                      "print(%r)\nprint('danach')" % ("Fehler mit " + TOKEN, ZUWEISUNG))
    assert ws.main(["langfuse-sicherung"]) == 0
    zeilen = block(capfdbinary.readouterr().out.decode("utf-8"))
    body = wa.lage_lesen()["laeufe"][0]["body"]
    for text in (body, "\n".join(zeilen)):
        assert TOKEN not in text and PASSWORT not in text
        assert "davor" in text and "danach" in text
    assert zeilen[-1] == "2 Zeile(n) geschwärzt: Geheimnis-Verdacht" and body.endswith(zeilen[-1])
    assert zeilen.count("[geschwärzt: Geheimnis-Verdacht]") == 2


@pytest.mark.parametrize("anfang,ende", [(True, True), (True, False), (False, True)])
def test_schluessel_block_faellt_ganz_weg(anfang, ende):
    rumpf = ["MIIEvQIBADANBg", "kqhkiG9w0BAQEF"]
    zeilen = ((["-----BEGIN " + "PRIVATE KEY-----"] if anfang else []) + rumpf
              + (["-----END " + "PRIVATE KEY-----"] if ende else []))
    text, n = ws.geheimnisse_schwaerzen("\n".join(zeilen))
    assert n == len(zeilen) and not any(z in text for z in rumpf)


@pytest.mark.parametrize("routine", sorted(ws.GEKAPSELTE_ROUTINEN))
def test_gekapselt_kindstart_oserror_traegt_fehlerlauf_und_block(kapsel, capfdbinary, monkeypatch, routine):
    def kaputt(self, argv):
        raise OSError("Kindstart verweigert " + TOKEN)

    monkeypatch.setattr(ws.Aussen, "durchreichen", kaputt)
    assert ws.main([routine]) == 1
    aus = capfdbinary.readouterr().out.decode("utf-8")
    zeilen = block(aus)
    gespeichert = wa.lage_lesen()["laeufe"][0]
    assert (gespeichert["art"], gespeichert["exit_code"], gespeichert["routine"]) == ("fehler", 1, routine)
    assert zeilen[0] == ("ERGEBNIS · %s · Exit 1 · FEHLER · Handlungsbedarf ja (Fehlerlauf, 0 offen) · Lauf %d"
                         % (routine, gespeichert["id"]))
    assert TOKEN not in aus and TOKEN not in gespeichert["body"]
    assert zeilen[-1] == "1 Zeile(n) geschwärzt: Geheimnis-Verdacht"


def test_gekapselt_oserror_ohne_ablage_nennt_beide_fehler(kapsel, capfdbinary, monkeypatch):
    def kaputt(self, argv):
        raise OSError("Kindstart verweigert")

    def ablage(self, *args, **kwargs):
        raise ws.WorkerFehler("Ablage nicht beschreibbar: Test")

    monkeypatch.setattr(ws.Aussen, "durchreichen", kaputt)
    monkeypatch.setattr(ws.Aussen, "bericht_ablegen", ablage)
    assert ws.main(["langfuse-sicherung"]) == 1
    aus = capfdbinary.readouterr().out.decode("utf-8")
    zeilen = block(aus)
    assert "Ablage nicht beschreibbar" in aus and zeilen[0].endswith("Lauf nicht gespeichert")
    assert "Kindstart verweigert" in zeilen[1]


def test_gekapselt_ohne_geheimnis_pruefung_wird_nichts_fremdes_gespeichert(kapsel, capfdbinary, monkeypatch):
    def kaputt(text):
        raise RuntimeError("Pruefung kaputt " + TOKEN)

    kapsel["code"] = "print(%r)" % TOKEN.replace("ghp_", "roh-")
    monkeypatch.setattr(ws, "geheimnisse_schwaerzen", kaputt)
    assert ws.main(["langfuse-sicherung"]) == 1
    zeilen = block(capfdbinary.readouterr().out.decode("utf-8"))
    gespeichert = wa.lage_lesen()["laeufe"][0]
    assert zeilen[0].startswith("ERGEBNIS · langfuse-sicherung · Exit 1 · FEHLER · ")
    assert "Geheimnis-Prüfung nicht möglich" in gespeichert["body"]
    for text in (gespeichert["body"], "\n".join(zeilen)):
        assert TOKEN not in text and "roh-" not in text


def test_gekapselt_ablagefehler_mit_geheimnis_wird_in_der_ausgabe_geschwaerzt(kapsel, capfdbinary, monkeypatch):
    def kaputt(self, argv):
        raise OSError("Kindstart verweigert")

    def ablage(self, *args, **kwargs):
        raise ws.WorkerFehler("Ablage nicht beschreibbar\nZugang " + TOKEN)

    monkeypatch.setattr(ws.Aussen, "durchreichen", kaputt)
    monkeypatch.setattr(ws.Aussen, "bericht_ablegen", ablage)
    assert ws.main(["langfuse-sicherung"]) == 1
    aus = capfdbinary.readouterr().out.decode("utf-8")
    assert TOKEN not in aus and "Ablage nicht beschreibbar [geschwärzt: Geheimnis-Verdacht]" in aus


def test_block_lesefehler_mit_geheimnis_wird_geschwaerzt(monkeypatch):
    def kaputt(routine):
        raise OSError("Ablage unlesbar\nZugang " + TOKEN)

    monkeypatch.setattr(ws, "_letzter_lauf", kaputt)
    text = ws.ergebnis_block("wackler", 0, 1, 0)
    assert TOKEN not in text
    assert "Berichtszeilen nicht gelesen: OSError: Ablage unlesbar [geschwärzt: Geheimnis-Verdacht]" in text


@pytest.mark.parametrize("fehlerart", [ws.WorkerFehler, RuntimeError])
def test_starter_fehlerlauf_schwaerzt_ausnahmetext_in_ausgabe_block_und_ablage(ort, fehlerart):
    rc, aus = lauf(ort, Fake(ort, skript=fehlerart("Skript kaputt\nZugang " + TOKEN)))
    body = wa.lage_lesen()["laeufe"][0]["body"]
    assert rc == 1 and TOKEN not in aus and TOKEN not in body
    assert "Skript kaputt" in body and "1 Zeile(n) geschwärzt: Geheimnis-Verdacht" in block(aus)


def test_starter_ablagefehler_beim_fehlerlauf_wird_geschwaerzt(ort, monkeypatch):
    def ablage(self, *args, **kwargs):
        raise ws.WorkerFehler("Ablage nicht beschreibbar\nZugang " + TOKEN)

    monkeypatch.setattr(Fake, "bericht_ablegen", ablage)
    rc, aus = lauf(ort, Fake(ort, skript=ws.WorkerFehler("Skript kaputt")))
    assert rc == 1 and TOKEN not in aus and "Ablage nicht beschreibbar" in aus


def test_classifier_fehlertext_wird_geschwaerzt():
    antwort = type("Antwort", (), {"fehler": "Ausfall\nZugang " + TOKEN, "wert": None})()
    grund = ws.urteile_auswerten({}, antwort, {})["grund"]
    assert TOKEN not in grund and grund.startswith("Ausfall")


def test_adapter_fehlertext_wird_vor_dem_kuerzen_geschwaerzt():
    class Adapter:
        def adapter(self, argv):
            return 1, "", "Zugang " + TOKEN + " " + "x" * 280     # der Schnitt laege mitten im Token

    with pytest.raises(ws.WorkerFehler) as info:
        ws._modell_text(Adapter(), "cli", "modell", "frage", lambda c, m, pfad: [])
    assert TOKEN[-8:] not in str(info.value)


