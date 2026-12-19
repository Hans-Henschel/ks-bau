"""#3389: Pflichtfelder am echten CLI-Einstieg (Rot-vor-Gruen einmalig gegen origin/main gemessen, Bau-Bericht #3389).

Testliste sind neue Test-IDs, nicht alle ausgefuehrten Regressionstests.
Testgrenzen: faengt fehlende Nachweise; faengt nicht semantische Doppelungen.
"""
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def bp():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "path", list(sys.path))
        yield load_bp()


def load_bp():
    path = ROOT / "scripts/brief_preflight.py"
    spec = importlib.util.spec_from_file_location("brief_felder_3389", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FIELDS = (
    "Rechnerlast/Zeit: entfällt, weil reiner Leseauftrag\n"
    "Testliste: entfällt, weil reiner Leseauftrag\n"
    "Testgrenzen: entfällt, weil kein Verhalten gebaut wird\n"
    "Nicht belegt: keine offenen Belege\n"
    "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test\n"
)
BRIEF = (
    "## Auftrag\nLesen\n## CWD-Konvention\nWegwerf-Ort\n"
    "## Harte Regeln\nNur lesen\n## Bericht-Format\n"
)


def brief(fields=FIELDS):
    """Testdaten setzen Auftragsfelder vor die Bericht-Vorgaben."""
    auftrag = []
    bericht = []
    for line in fields.splitlines():
        target = auftrag if line.startswith(("Rechnerlast/Zeit:", "Testliste:", "Testgrenzen:")) else bericht
        target.append(line)
    return BRIEF.replace("## Bericht-Format\n", "\n".join(auftrag)
                         + "\n## Bericht-Format\n") + "\n".join(bericht)


def selfcheck(bp, tmp_path, text):
    path = tmp_path / "brief.md"
    path.write_text(text, encoding="utf-8")
    return bp.main(["self-check", "--brief-file", str(path),
                    "--welle-id", "T-3389", "--set-id", "ticket-3389",
                    "--repo-root", str(tmp_path), "--main-root", str(tmp_path),
                    "--lese-lauf"])


def reportcheck(bp, tmp_path, text):
    path = tmp_path / "bericht.md"
    path.write_text(text, encoding="utf-8")
    try:
        return bp.main(["bericht-check", "--bericht-file", str(path)])
    except SystemExit as exc:
        pytest.fail(f"bericht-check nicht als CLI erreichbar: {exc}")


def test_skelett_pflichtzeilen(bp, capsys):
    assert bp.main(["brief-skelett", "--klasse", "2"]) == 0
    text = capsys.readouterr().out
    for field in ("Testliste:", "Testgrenzen:", "Nicht belegt:",
                  "Nächstliegender vorhandener Test:"):
        assert field in text


@pytest.mark.parametrize("field", ["Testliste", "Testgrenzen", "Nicht belegt",
                                   "Nächstliegender vorhandener Test"])
def test_skelett_feld_hat_seine_vorgesehenen_abschnitte(bp, capsys, field):
    # Nachbar: test_skelett_pflichtzeilen prueft nur das Vorhandensein.
    # Neu: Auftragsvorgaben und eigenstaendige Berichtsfelder getrennt pruefen.
    assert bp.main(["brief-skelett", "--klasse", "2"]) == 0
    auftrag, bericht = capsys.readouterr().out.split("## Bericht-Format\n", 1)
    assert bericht.count(field + ":") == 1
    assert auftrag.count(field + ":") == (1 if field in ("Testliste", "Testgrenzen") else 0)


@pytest.mark.parametrize("field", ["Testliste", "Testgrenzen", "Nicht belegt",
                                      "Nächstliegender vorhandener Test"])
def test_brief_fehlendes_feld_rot(bp, tmp_path, capsys, field):
    text = "\n".join(line for line in FIELDS.splitlines()
                     if not line.startswith(field + ":"))
    assert selfcheck(bp, tmp_path, brief(text)) == 2
    assert field in capsys.readouterr().out


def test_brief_entfaellt_mit_grund_gruen(bp, tmp_path):
    assert selfcheck(bp, tmp_path, brief()) == 0


def test_brief_erwaehnung_im_fliesstext_reicht_nicht(bp, tmp_path):
    text = FIELDS.replace("Testliste:", "Bitte beachte Testliste:")
    assert selfcheck(bp, tmp_path, brief(text)) == 2


REPORT = (
    "Testliste:\n- test_neu_a\n- test_neu_b\n"
    "Testgrenzen: fängt fehlende Felder / fängt nicht Doppelungen\n"
    "Nicht belegt: semantischer Unterschied wird im Audit geprueft\n"
)


def nearest(test):
    return (f"Nächstliegender vorhandener Test: {test} | test_alt | "
            "Fehler, den nur der neue fängt: fehlendes Pflichtfeld wird gruen\n")


def test_bericht_ohne_nicht_belegt_rot(bp, tmp_path, capsys):
    text = FIELDS.replace("Nicht belegt: keine offenen Belege\n", "")
    assert reportcheck(bp, tmp_path, text) == 2
    assert "Nicht belegt" in capsys.readouterr().out


def test_beispiel_6_bericht_ohne_pflichtfeld_rot(bp, tmp_path, capsys):
    assert reportcheck(bp, tmp_path, REPORT) == 2
    assert "Nächstliegender vorhandener Test" in capsys.readouterr().out


def test_bericht_je_neuem_test_pflichtfeld(bp, tmp_path, capsys):
    assert reportcheck(bp, tmp_path, REPORT + nearest("test_neu_a")) == 2
    assert "test_neu_b" in capsys.readouterr().out


def test_bericht_nennung_ohne_unterschied_rot(bp, tmp_path, capsys):
    text = REPORT + nearest("test_neu_a") + (
        "Nächstliegender vorhandener Test: test_neu_b | test_alt\n")
    assert reportcheck(bp, tmp_path, text) == 2
    assert "Fehler, den nur der neue" in capsys.readouterr().out


def test_bericht_mit_feld_je_test_gruen(bp, tmp_path):
    # #3646 E23 T1: die neue Pflichtzeile `Rückverfolgung:` gehoert jetzt je neuem Test dazu.
    rueck = ("Rückverfolgung: test_neu_a | Beispiel 6 | „Ein neuer Test nennt seinen Nachbarn.“\n"
             "Rückverfolgung: test_neu_b | Beispiel 6 | „Ein neuer Test nennt seinen Nachbarn.“\n")
    assert reportcheck(bp, tmp_path, REPORT + nearest("test_neu_a")
                       + nearest("test_neu_b") + rueck) == 0


def test_bericht_ohne_neue_tests_gruen(bp, tmp_path):
    assert reportcheck(bp, tmp_path, FIELDS) == 0


@pytest.mark.parametrize("mit_tests", [False, True], ids=["ohne-tests", "neuer-test"])
def test_bericht_nach_erzeugtem_berichtsformat_besteht(bp, tmp_path, capsys, mit_tests):
    # Nachbar: test_bericht_mit_feld_je_test_gruen baut den Bericht von Hand.
    # Nur neu: Das echte Geruest muss alle vom Bericht-Check verlangten Felder
    # vorgeben; sonst scheitert ein Helfer trotz vollstaendig befolgtem Format.
    assert bp.main(["brief-skelett", "--klasse", "2"]) == 0
    format_text = capsys.readouterr().out.split("## Bericht-Format\n", 1)[1]
    values = {
        "Nicht belegt": "keine offenen Belege",
        "Testliste": "test_neu" if mit_tests else "entfällt, weil reiner Leseauftrag",
        "Testgrenzen": "fängt fehlende Felder / fängt nicht semantische Doppelungen",
        "Nächstliegender vorhandener Test": (
            "test_neu | test_alt | Fehler, den nur der neue fängt: unvollstaendiges Geruest"
            if mit_tests else "entfällt, weil kein neuer Test entsteht"),
        # #3646 E23 T1: das Geruest gibt die Rueckverfolgungs-Zeile jetzt auch im Bericht-Format vor.
        "Rückverfolgung": (
            "test_neu | Beispiel 6 | „Der Bericht nennt den Unterschied.“"
            if mit_tests else "entfällt, weil kein neuer Test entsteht"),
    }
    # Nur die vom Geruest selbst vorgegebenen Zeilen ausfuellen, keine ergaenzen.
    lines = []
    for line in format_text.splitlines():
        name, separator, _ = line.partition(":")
        lines.append(name + ": " + values[name] if separator and name in values else line)
    assert reportcheck(bp, tmp_path, "\n".join(lines)) == 0


@pytest.mark.parametrize("value", ["", "entfällt, weil", "entfällt, weil <Grund>"])
def test_leere_testliste_ist_keine_ausnahme(bp, tmp_path, value):
    text = FIELDS.replace("entfällt, weil reiner Leseauftrag", value)
    assert reportcheck(bp, tmp_path, text) == 2


def test_bericht_io_exit_3(bp, tmp_path):
    assert bp.main(["bericht-check", "--bericht-file", str(tmp_path / "fehlt")]) == 3


@pytest.mark.parametrize("checker", [selfcheck, reportcheck], ids=["brief", "bericht"])
@pytest.mark.parametrize("field", ["Testliste", "Testgrenzen", "Nicht belegt",
                                   "Nächstliegender vorhandener Test"])
@pytest.mark.parametrize("value", ["", "   ", "entfällt, weil",
                                   "entfällt, weil <Grund>",
                                   "entfällt, weil <Grund>.",
                                   "entfällt, weil [Grund]"])
def test_pflichtfeld_ohne_echten_inhalt_rot(bp, tmp_path, capsys, checker, field, value):
    # Nachbar: test_leere_testliste_ist_keine_ausnahme prueft nur Bericht/Testliste.
    # Neu: beide Tore muessen jeden leeren Wert und Platzhalter-Grund abweisen.
    text = "\n".join(field + ": " + value if line.startswith(field + ":")
                     else line for line in FIELDS.splitlines())
    assert checker(bp, tmp_path, brief(text) if checker is selfcheck else text) == 2
    assert field in capsys.readouterr().out


@pytest.mark.parametrize("field", ["Testliste", "Testgrenzen", "Nicht belegt",
                                   "Nächstliegender vorhandener Test"])
def test_brief_feld_nur_im_falschen_abschnitt_rot(bp, tmp_path, capsys, field):
    # Nachbar: test_brief_fehlendes_feld_rot entfernt das Feld ganz.
    # Neu: ein vorhandenes Feld darf den falschen Abschnitt nicht heilen.
    line = next(line for line in FIELDS.splitlines() if line.startswith(field + ":"))
    text = brief().replace(line, "")
    if field in ("Testliste", "Testgrenzen"):
        text += "\n" + line
    else:
        text = text.replace("## Bericht-Format", line + "\n## Bericht-Format")
    assert selfcheck(bp, tmp_path, text) == 2
    assert field in capsys.readouterr().out


def test_ungefuelltes_skelett_blockiert_an_22(bp, tmp_path, capsys):
    # Nachbar: test_skelett_pflichtzeilen prueft nur, ob Feldnamen vorkommen.
    # Nur neu: Das echte unausgefuellte Geruest darf #22 nicht bestehen.
    assert bp.main(["brief-skelett", "--klasse", "2"]) == 0
    skeleton = capsys.readouterr().out
    assert selfcheck(bp, tmp_path, skeleton) == 2
    output = capsys.readouterr().out
    row = next(line for line in output.splitlines() if "#22" in line)
    assert "BLOCK" in row
    assert "Platzhalter" in row


@pytest.mark.parametrize("checker", [selfcheck, reportcheck], ids=["brief", "bericht"])
@pytest.mark.parametrize("field", ["Testliste", "Testgrenzen", "Nicht belegt",
                                   "Nächstliegender vorhandener Test"])
@pytest.mark.parametrize("value", ["[Offene Belege oder keine.]", "<Grund>.",
                                   "[Grund]", "...", "Grund"])
def test_reiner_platzhalter_ist_kein_feldinhalt(bp, tmp_path, capsys, checker, field, value):
    # Nachbar: test_pflichtfeld_ohne_echten_inhalt_rot prueft Entfaellt-Gruende.
    # Nur neu: Platzhalter auch ohne Entfaellt-Praefix an beiden Toren abweisen.
    text = "\n".join(field + ": " + value if line.startswith(field + ":")
                     else line for line in FIELDS.splitlines())
    assert checker(bp, tmp_path, brief(text) if checker is selfcheck else text) == 2
    output = capsys.readouterr().out
    assert field in output
    assert "Platzhalter" in output
