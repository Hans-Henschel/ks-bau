"""#3646 E23 T1: Pflichtzeile `Rückverfolgung:` je neuem Test in Bericht und Auftrag.

Testliste sind neue Test-IDs. Testgrenzen: faengt fehlende, leere und Platzhalter-Zeilen;
faengt nicht, ob der Satz den Test inhaltlich traegt oder in der Fundstelle steht (T5, geparkt).
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def bp():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "path", list(sys.path))
        spec = importlib.util.spec_from_file_location(
            "brief_rueckverfolgung_3646", ROOT / "scripts/brief_preflight.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module


FELDER = (
    "Testliste:\n- test_neu\n"
    "Testgrenzen: fängt fehlende Zeilen / fängt nicht den Inhalt\n"
    "Nicht belegt: keine offenen Belege\n"
    "Nächstliegender vorhandener Test: test_neu | test_alt | "
    "Fehler, den nur der neue fängt: Zeile fehlt\n"
)
GUT = "Rückverfolgung: test_neu | Bauplan E23, Beispiel 7 | „Der Bericht nennt die Fundstelle.“\n"


def test_bericht_check_ohne_rueckverfolgung_blockt(bp):
    rc, errors = bp.bericht_check(FELDER)
    assert rc == 2
    assert any("Rückverfolgung: test_neu" in e for e in errors), errors
    rc, errors = bp.bericht_check(FELDER + GUT)
    assert rc == 0, errors


@pytest.mark.parametrize("zeile", [
    "Rückverfolgung: test_neu | Bauplan E23 | „<Satz>“",
    "Rückverfolgung: test_neu | Bauplan E23 | „“",
    "Rückverfolgung: test_neu | Bauplan E23 |",
    "Rückverfolgung: test_neu | <Fundstelle> | „Ein echter Satz.“",
    "Rückverfolgung: test_neu | | „Ein echter Satz.“",
    "Rückverfolgung: [Je neuem Test eine Zeile]",
    "Rückverfolgung: test_andere | Bauplan E23 | „Ein echter Satz.“",
])
def test_rueckverfolgung_platzhalter_oder_leerer_satz_blockt(bp, zeile):
    rc, errors = bp.bericht_check(FELDER + zeile + "\n")
    assert rc == 2, errors
    assert any("Rückverfolgung" in e for e in errors), errors


def test_self_check_22_auftrag_ohne_rueckverfolgung_blockt(bp):
    def auftrag(rueck):
        return ("## Auftrag\nTest bauen\nRechnerlast/Zeit: entfällt, weil Fixture ohne Rechenlauf\n"
                "Testliste:\n- test_neu\n"
                "Testgrenzen: fängt fehlende Zeilen / fängt nicht den Inhalt\n" + rueck +
                "## CWD-Konvention\nWegwerf-Ort\n## Harte Regeln\nNur Tests\n"
                "## Bericht-Format\nNicht belegt: keine offenen Belege\n"
                "Nächstliegender vorhandener Test: test_neu | test_alt | "
                "Fehler, den nur der neue fängt: Zeile fehlt\n")

    assert any("Rückverfolgung: test_neu" in e for e in bp._brief_test_feld_fehler(auftrag("")))
    assert bp._brief_test_feld_fehler(auftrag(GUT)) == []
    # Eine Zeile nur im Bericht-Format heilt den Auftrag nicht.
    nur_bericht = auftrag("").replace("Nächstliegender", GUT + "Nächstliegender")
    assert any("Rückverfolgung: test_neu" in e for e in bp._brief_test_feld_fehler(nur_bericht))


def test_rueckverfolgung_gleicher_name_in_zwei_dateien_braucht_zwei_zeilen(bp):
    # Grenze: faengt gleichnamige Tests in zwei Dateien; nicht Parametrisierungs-IDs ohne Datei.
    felder = (
        "Testliste:\n- tests/a.py::test_x\n- tests/b.py::test_x\n"
        "Testgrenzen: fängt fehlende Zeilen / fängt nicht den Inhalt\n"
        "Nicht belegt: keine offenen Belege\n"
        "Nächstliegender vorhandener Test: tests/a.py::test_x | test_alt | "
        "Fehler, den nur der neue fängt: Zeile fehlt\n"
        "Nächstliegender vorhandener Test: tests/b.py::test_x | test_alt | "
        "Fehler, den nur der neue fängt: Zeile fehlt\n"
    )
    zeile = "Rückverfolgung: {} | Bauplan E23 | „Ein echter Satz.“\n"
    rc, errors = bp.bericht_check(felder + zeile.format("tests/b.py::test_x"))
    assert rc == 2, errors
    assert any("tests/a.py::test_x" in e for e in errors), errors
    # nackter Name ist bei zwei gleichnamigen Tests mehrdeutig und zaehlt fuer keinen
    rc, errors = bp.bericht_check(felder + zeile.format("test_x"))
    assert rc == 2, errors
    rc, errors = bp.bericht_check(felder + zeile.format("tests/a.py::test_x")
                                  + zeile.format("tests/b.py::test_x"))
    assert rc == 0, errors


def test_parametrisierte_id_mit_doppelpunkten(bp):
    # Fehler: `test_x[a::b]` wurde am `::` im Parameter getrennt und nicht als Test erkannt;
    # die Pflicht-Rueckverfolgung fehlte trotz Exit 0.
    felder = FELDER.replace("- test_neu", "- test_x[a::b]").replace(
        "test_neu | test_alt", "test_x[a::b] | test_alt")
    rc, errors = bp.bericht_check(felder)
    assert rc == 2 and any("test_x[a::b]" in e for e in errors), errors
    rc, errors = bp.bericht_check(
        felder + "Rückverfolgung: test_x[a::b] | Bauplan E23 | „Ein echter Satz.“\n")
    assert rc == 0, errors


def test_listenstrich_vor_rueckverfolgung_im_bericht(bp):
    # Fehler: `- Rückverfolgung: …` wurde als Fortsetzung von `Nächstliegender vorhandener Test`
    # geschluckt; ein korrekt gefuellter Bericht endete mit Exit 2.
    rc, errors = bp.bericht_check(FELDER + "- " + GUT)
    assert rc == 0, errors


# ------------------------------------------------------------------ Audit Runde 4 (#3646)
def _auftrag_mit_testlisten(testlisten):
    return ("## Auftrag\nTest bauen\n" + testlisten +
            "Testgrenzen: fängt fehlende Zeilen / fängt nicht den Inhalt\n"
            "## CWD-Konvention\nWegwerf-Ort\n## Harte Regeln\nNur Tests\n"
            "## Bericht-Format\nNicht belegt: keine offenen Belege\n"
            "Nächstliegender vorhandener Test: test_neu | test_alt | "
            "Fehler, den nur der neue fängt: Zeile fehlt\n")


def test_zweite_testliste_nach_entfaellt_verlangt_rueckverfolgung(bp):
    # Fehler: eine begruendete `entfällt`-Testliste leerte die ganze Namensliste; eine zweite
    # `Testliste:` mit `test_neu` blieb ohne Pflichtzeile (Exit 0).
    # Grenze: faengt entfaellt plus weitere Testliste mit Namen; nicht Namen ausserhalb von
    # Testliste-Zeilen.
    liste = "Testliste: entfällt, weil nur Papier geaendert wird\nTestliste:\n- test_neu\n"
    fehler = bp._brief_test_feld_fehler(_auftrag_mit_testlisten(liste))
    assert any("Rückverfolgung: test_neu" in e for e in fehler), fehler
    mit_zeile = _auftrag_mit_testlisten(liste).replace("Testgrenzen", GUT + "Testgrenzen", 1)
    assert not any("Rückverfolgung" in e for e in bp._brief_test_feld_fehler(mit_zeile))


def test_parametrisierte_id_mit_verschachtelten_klammern(bp):
    # Fehler: `test_x[a[b]]` wurde von der Namensgewinnung uebersehen (Exit 0 ohne Pflichtzeile).
    # Grenze: faengt verschachtelte eckige Klammern; unbalancierte Klammern werden laut gemeldet.
    felder = FELDER.replace("- test_neu", "- test_x[a[b]]").replace(
        "test_neu | test_alt", "test_x[a[b]] | test_alt")
    rc, errors = bp.bericht_check(felder)
    assert rc == 2 and any("test_x[a[b]]" in e for e in errors), errors
    rc, errors = bp.bericht_check(
        felder + "Rückverfolgung: test_x[a[b]] | Bauplan E23 | „Ein echter Satz.“\n")
    assert rc == 0, errors
    auftrag = _auftrag_mit_testlisten("Testliste:\n- test_y[a[b]\n")
    assert any("Klammer" in e for e in bp._brief_test_feld_fehler(auftrag))


# ------------------------------------------------------------------ Audit Runde 5 (#3646)
def test_parametrisierte_id_mit_leerzeichen(bp):
    # Fehler (R5 terra): `test_foo[param mit leerzeichen]` wurde als Test-ID verworfen; ein Auftrag
    # mit dieser ID und ohne Rueckverfolgung ergab keinen Fehler.
    # Grenze: faengt Leerraum innerhalb `[...]`; nicht Leerraum ausserhalb der Klammer (trennt Tokens).
    name = "tests/test_x.py::test_foo[param mit leerzeichen]"
    auftrag = _auftrag_mit_testlisten(f"Testliste:\n- {name}\n")
    fehler = bp._brief_test_feld_fehler(auftrag)
    assert any("param mit leerzeichen" in e for e in fehler), fehler
    rueck = f"Rückverfolgung: {name} | Bauplan E23 | „Ein echter Satz.“\n"
    mit_zeile = auftrag.replace("Testgrenzen", rueck + "Testgrenzen", 1)
    assert not any("Rückverfolgung" in e for e in bp._brief_test_feld_fehler(mit_zeile))


def test_nackter_name_nicht_durch_fremde_datei_erfuellt(bp):
    # Fehler (R5 deepseek): ein nackter Name `test_x` in der Testliste galt als erfuellt, sobald
    # irgendeine Zeile `<Datei>::test_x` stand, auch aus einer fremden Datei; bei zwei Dateien mit
    # diesem Namen blieb offen, welche gemeint ist.
    # Grenze: faengt nackten Namen bei mehreren vollen IDs gleichen Namens in der Rueckverfolgung
    # (Pflicht zur vollen ID, laut); fängt nicht den Fall genau einer vollen ID: die gilt weiter als
    # Treffer, weil die Testliste die Datei nicht nennt.
    felder = FELDER.replace("- test_neu", "- test_x").replace("test_neu | test_alt", "test_x | test_alt")
    zeilen = ("Rückverfolgung: tests/a.py::test_x | Bauplan E23 | „Ein echter Satz.“\n"
              "Rückverfolgung: tests/b.py::test_x | Bauplan E23 | „Ein anderer echter Satz.“\n")
    rc, errors = bp.bericht_check(felder + zeilen)
    assert rc == 2 and any("volle ID" in e and "test_x" in e for e in errors), errors
    rc, errors = bp.bericht_check(
        felder + "Rückverfolgung: tests/a.py::test_x | Bauplan E23 | „Ein echter Satz.“\n")
    assert rc == 0, errors


# ------------------------------------------------------------------ Audit Runde 6 (#3646)
@pytest.mark.parametrize("eintrag", ["tests/test_x.py", "tests/a.py::test_x.", "tests/a.py::"])
def test_testliste_mit_dateipfad_ist_laut(bp, eintrag):
    # Fehler (R6 terra + deepseek): `Testliste: tests/test_x.py` (Datei statt Test-ID) und
    # `tests/a.py::test_x.` wurden still verworfen; der Auftrag passierte ohne Rueckverfolgung.
    # Grenze: faengt Eintraege, die einen Testpfad oder `::` nennen, ohne gueltige `::test_…`-ID
    # als laute Meldung "volle Test-ID nötig"; nicht gefangen: Freitext ohne Pfad.
    fehler = bp._brief_test_feld_fehler(_auftrag_mit_testlisten(f"Testliste: {eintrag}\n"))
    assert any("volle Test-ID" in e and eintrag in e for e in fehler), fehler
    frei = bp._brief_test_feld_fehler(_auftrag_mit_testlisten("Testliste: Neue Tests folgen\n"))
    assert not any("volle Test-ID" in e for e in frei), frei


def test_bericht_check_nimmt_id_mit_leerzeichen(bp):
    # Fehler (R6 terra): der Bericht-Check lehnte `test_foo[param mit leerzeichen]` ab.
    # Grenze: Leerraum innerhalb `[...]` in allen Parsern (Auftrag, Bericht, Gegenprobe) nach einer
    # gemeinsamen Regel (`ist_test_id`); Leerraum ausserhalb der Klammer bleibt Trenner.
    name = "tests/test_x.py::test_foo[param mit leerzeichen]"
    felder = FELDER.replace("- test_neu", f"- {name}").replace("test_neu | test_alt", f"{name} | test_alt")
    rc, errors = bp.bericht_check(felder + f"Rückverfolgung: {name} | Bauplan E23 | „Ein echter Satz.“\n")
    assert rc == 0, errors
    assert not bp.ist_test_id("tests/a.py::test_x.")


# ------------------------------------------------------------------ Audit Runde 7 (#3646)
def test_id_mit_senkrechtstrich_in_klammern(bp):
    # Fehler (R7 terra): `test_neu[a|b]` wurde als ID abgelehnt, und die Feldtrennung am ersten `|`
    # zerschnitt die Rueckverfolgungs- und die Nachbarzeile in der Mitte der ID.
    # Grenze: `|` innerhalb `[...]` gehoert zur ID (Feldtrenner ist `|` ausserhalb von Klammern);
    # nicht gefangen: `|` ausserhalb der Klammer in einer ID (bleibt laut: keine gueltige Test-ID).
    name = "tests/test_x.py::test_neu[a|b]"
    felder = FELDER.replace("- test_neu", f"- {name}").replace("test_neu | test_alt", f"{name} | test_alt")
    rc, errors = bp.bericht_check(
        felder + f"Rückverfolgung: {name} | Bauplan E23 | „Ein echter Satz.“\n")
    assert rc == 0, errors
    assert bp.ist_test_id(name)
    assert not bp.ist_test_id("tests/test_x.py::test_neu|b")
    assert bp.felder_teilen("a[x|y] | b | c | d", 3) == ["a[x|y] ", " b ", " c | d"]


# ------------------------------------------------------------------ Audit Runde 9 (#3646)
@pytest.mark.parametrize("satz", [
    "Ein Satz ohne Anführungszeichen.",
    "„Nur öffnend.",
    "Nur schließend.“",
])
def test_satz_ohne_anfuehrungszeichen_blockt(bp, satz):
    # Audit R9: Pflichtform `„<Satz>“` (oder "<Satz>") wird durchgesetzt.
    zeile = f"Rückverfolgung: test_neu | Bauplan E23 | {satz}\n"
    rc, errors = bp.bericht_check(FELDER + zeile)
    assert rc == 2, errors
    assert any("Rückverfolgung: test_neu" in e for e in errors), errors
    rc, errors = bp.bericht_check(
        FELDER + 'Rückverfolgung: test_neu | Bauplan E23 | "Ein echter Satz."\n')
    assert rc == 0, errors


# ------------------------------------------------------------------ Audit Runde 10 (#3646)
@pytest.mark.parametrize("satz", [
    '„Ein echter Satz."',
    "„Ein echter Satz.“",
    "„Ein echter Satz.”",
    '"Ein echter Satz."',
])
def test_satz_in_mischform_anfuehrung_wird_angenommen(bp, satz):
    # Audit R10: der Bauplan (Beispiel 7, T1-Tabelle) druckt `„…"` (deutsch auf, gerade zu).
    rc, errors = bp.bericht_check(
        FELDER + f"Rückverfolgung: test_neu | Bauplan E23 | {satz}\n")
    assert rc == 0, errors
    assert not bp._satz_in_anfuehrung('„Nur öffnend.')
    assert not bp._satz_in_anfuehrung('Nur schließend."')
