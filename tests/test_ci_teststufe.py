"""E3b.3a — scripts/ci_teststufe.py: Teststufe fuer den GitHub-Testlauf.

Abnahme (5) der Karte: Skript-Ausgabe fuer voll, fehlend, leicht, unbekannt;
leicht = echte Teilmenge der vollen Liste ohne LEICHT_AUSSCHLUSS; fehlende
Ausschluss-Datei -> Exit 1. Ohne Netz; Temp-Ordner und GITHUB_OUTPUT in tmp_path.
Seit W-TESTGATE-KLASSEN-1 ist die volle Liste `testgate_klassen.bau_auswahl(ROOT)`,
geschrieben als Datei im (umgelenkten) KS-Temp.
W-TESTBAU-LAUF-1: Teilung je Datei nach Dauer auf zwei Haelften (`teile_nach_dauer`, `lies_dauern`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_teststufe  # noqa: E402
import testgate  # noqa: E402
import testgate_klassen  # noqa: E402

VOLL = testgate_klassen.bau_auswahl(ROOT)


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(testgate, "_ks_temp_root", lambda: str(tmp_path))
    ausgabe = tmp_path / "github_output.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(ausgabe))
    monkeypatch.delenv("KS_TESTSTUFE", raising=False)
    monkeypatch.delenv("KS_TEILE", raising=False)
    monkeypatch.delenv("KS_TEIL", raising=False)
    monkeypatch.delenv("KS_TEILE_SCHWER", raising=False)
    return ausgabe


def _lauf(capsys):
    code = ci_teststufe.main()
    out = capsys.readouterr()
    return code, out.out.strip(), out.err


def _zeilen(pfad):
    return [z.strip() for z in Path(pfad).read_text(encoding="utf-8").splitlines() if z.strip()]


def _ist_voll(out, tmp_path):
    pfad = Path(out)
    return pfad.parent == tmp_path and pfad.name.startswith("auswahl_voll_") and _zeilen(pfad) == VOLL


def test_voll(umgebung, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_TESTSTUFE", "voll")
    code, out, err = _lauf(capsys)
    assert code == 0 and _ist_voll(out, tmp_path)
    assert "Stufe voll" in err and "KS_TESTSTUFE nicht gesetzt" not in err
    assert "KS_TEILE nicht gesetzt - 2 (lokaler Weg)" in err
    zeilen = umgebung.read_text(encoding="utf-8").splitlines()
    assert zeilen[0] == f"auswahl={out}"
    assert [z.split("=", 1)[0] for z in zeilen[1:]] == ["auswahl_teil_1", "auswahl_teil_2"]
    teil_1, teil_2 = (_zeilen(z.split("=", 1)[1]) for z in zeilen[1:])
    assert sorted(teil_1 + teil_2) == sorted(VOLL) and not set(teil_1) & set(teil_2)


def test_fehlend(umgebung, capsys, tmp_path):
    code, out, err = _lauf(capsys)
    assert code == 0 and _ist_voll(out, tmp_path)
    assert "Stufe voll (KS_TESTSTUFE nicht gesetzt)" in err


def test_unbekannt_warnt_und_faehrt_voll(umgebung, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_TESTSTUFE", "quatsch")
    code, out, err = _lauf(capsys)
    assert code == 0 and _ist_voll(out, tmp_path)
    assert "::warning::KS_TESTSTUFE='quatsch' unbekannt" in err


def test_leicht_ist_echte_teilmenge_ohne_ausschluss(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "leicht")
    code, out, err = _lauf(capsys)
    assert code == 0 and Path(out).name.startswith("auswahl_leicht_")
    leicht, voll = _zeilen(out), VOLL
    assert set(leicht) < set(voll)
    assert not set(leicht) & set(testgate.LEICHT_AUSSCHLUSS)
    assert set(voll) - set(leicht) == set(testgate.LEICHT_AUSSCHLUSS)
    assert f"Stufe leicht: {len(testgate.LEICHT_AUSSCHLUSS)} Dateien ausgelassen" in err
    for name in testgate.LEICHT_AUSSCHLUSS:
        assert name in err


def test_leicht_fehlende_ausschlussdatei_ist_exit_1(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "leicht")
    monkeypatch.setattr(testgate, "LEICHT_AUSSCHLUSS",
                        testgate.LEICHT_AUSSCHLUSS + ("tests/test_gibt_es_nicht.py",))
    code, out, err = _lauf(capsys)
    assert code == 1 and out == ""
    assert "tests/test_gibt_es_nicht.py" in err
    assert not umgebung.exists()


def test_unlesbare_ausnahme_liste_ist_exit_1(umgebung, monkeypatch, capsys, tmp_path):
    """Ist die Ausnahme-Liste unlesbar, bildet bau_auswahl keine Liste -> Exit 1, kein stiller Lauf."""
    baum = tmp_path / "baum"
    (baum / "tests").mkdir(parents=True)
    (baum / "tests" / "test_x.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    (baum / "scripts").mkdir()
    (baum / "scripts" / "testgate_ausnahmen.txt").write_bytes(b"\xff\xfe\x00kaputt")
    monkeypatch.setattr(ci_teststufe, "ROOT", baum)
    code, out, err = _lauf(capsys)
    assert code == 1 and out == ""
    assert "unlesbar" in err
    assert not umgebung.exists()


# --- W-TESTBAU-LAUF-1: Haelften je Datei nach Dauer --------------------------------------------


def test_teilung_jede_datei_genau_einmal_und_deterministisch():
    dateien = [f"tests/test_{i:03d}.py" for i in range(40)]
    dauern = {d: (i * 7) % 23 + 0.5 for i, d in enumerate(dateien)}
    erste, summen = ci_teststufe.teile_nach_dauer(dateien, dauern)
    assert sorted(erste[0] + erste[1]) == sorted(dateien) and not set(erste[0]) & set(erste[1])
    # Eingabe-Reihenfolge egal: beide Matrix-Jobs rechnen unabhaengig dieselbe Teilung
    zweite, summen2 = ci_teststufe.teile_nach_dauer(list(reversed(dateien)), dict(reversed(dauern.items())))
    assert zweite == erste and summen2 == summen
    assert summen == [sum(round(dauern[d] * 10) for d in h) for h in erste]


def test_teilung_groesste_zuerst_in_die_leichtere_haelfte():
    dauern = {"tests/test_a.py": 10, "tests/test_b.py": 7, "tests/test_c.py": 5, "tests/test_d.py": 3}
    haelften, summen = ci_teststufe.teile_nach_dauer(sorted(dauern), dauern)
    # a(10)->1; b(7)->2; c(5)->2 (7<10); d(3)->1 (10<12)
    assert haelften == [["tests/test_a.py", "tests/test_d.py"], ["tests/test_b.py", "tests/test_c.py"]]
    assert summen == [130, 120]


def test_teilung_gleichstand_nach_pfad_und_haelfte_1():
    dauern = {"tests/test_b.py": 4, "tests/test_a.py": 4}
    haelften, _ = ci_teststufe.teile_nach_dauer(["tests/test_b.py", "tests/test_a.py"], dauern)
    assert haelften == [["tests/test_a.py"], ["tests/test_b.py"]]


def test_teilung_unbekannte_datei_zaehlt_mit_dem_mittelwert():
    dauern = {"tests/test_a.py": 10, "tests/test_b.py": 2, "fremd/nicht_in_auswahl.py": 1000}
    haelften, summen = ci_teststufe.teile_nach_dauer(
        ["tests/test_a.py", "tests/test_b.py", "tests/test_neu.py"], dauern)
    # Mittelwert nur der bekannten Dateien der Auswahl: (10 + 2) / 2 = 6
    assert haelften == [["tests/test_a.py"], ["tests/test_b.py", "tests/test_neu.py"]]
    assert summen == [100, 80]


def test_teilung_ohne_dauern_nach_anzahl():
    dateien = [f"tests/test_{c}.py" for c in "abcde"]
    haelften, summen = ci_teststufe.teile_nach_dauer(dateien, {})
    assert [len(h) for h in haelften] == [3, 2] and summen == [30, 20]


def test_teilung_doppelte_datei_ist_fehler():
    with pytest.raises(ci_teststufe.StufenFehler):
        ci_teststufe.teile_nach_dauer(["tests/test_a.py", "tests/test_a.py"], {})


def test_dauer_datei_fehlt_oder_leer_warnt_und_teilt_nach_anzahl(tmp_path, capsys):
    assert ci_teststufe.lies_dauern(tmp_path / "gibt_es_nicht.json") == {}
    leer = tmp_path / "leer.json"
    leer.write_text("", encoding="utf-8")
    assert ci_teststufe.lies_dauern(leer) == {}
    ohne = tmp_path / "ohne.json"
    ohne.write_text('{"quelle": {}, "sekunden": {}}', encoding="utf-8")
    assert ci_teststufe.lies_dauern(ohne) == {}
    assert capsys.readouterr().err.count("::warning::Dauer-Datei") == 3


@pytest.mark.parametrize("inhalt", ["{kaputt", "[]", '{"sekunden": []}', '{"sekunden": {"tests/test_a.py": "x"}}',
                                    '{"sekunden": {"tests/test_a.py": -1}}', '{"sekunden": {"tests/test_a.py": true}}'])
def test_dauer_datei_kaputt_ist_fehler(tmp_path, inhalt):
    pfad = tmp_path / "d.json"
    pfad.write_text(inhalt, encoding="utf-8")
    with pytest.raises(ci_teststufe.StufenFehler):
        ci_teststufe.lies_dauern(pfad)


def test_dauer_datei_im_repo_ist_gueltig_und_sortiert():
    daten = json.loads(ci_teststufe.DAUER_DATEI.read_text(encoding="utf-8"))
    assert daten["quelle"]["laeufe"] and list(daten["sekunden"]) == sorted(daten["sekunden"])
    assert ci_teststufe.lies_dauern() == {k: float(v) for k, v in daten["sekunden"].items()}


def test_main_dauer_datei_kaputt_ist_exit_1(umgebung, monkeypatch, capsys, tmp_path):
    kaputt = tmp_path / "kaputt.json"
    kaputt.write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(ci_teststufe, "DAUER_DATEI", kaputt)
    code, out, err = _lauf(capsys)
    assert code == 1 and out == "" and "kein JSON" in err
    assert not umgebung.exists()


def test_main_leere_haelfte_ist_exit_1(umgebung, monkeypatch, capsys):
    """Eine einzige Testdatei: Teil 2 waere leer -> Exit 1 (eine leere @-Datei liesse pytest alles sammeln)."""
    monkeypatch.setattr(testgate_klassen, "bau_auswahl", lambda _root: ["tests/test_ci_teststufe.py"])
    code, out, err = _lauf(capsys)
    assert code == 1 and out == "" and "Teil 2 waere leer" in err
    assert not umgebung.exists()


def test_main_haelften_der_leichten_stufe(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "leicht")
    code, out, err = _lauf(capsys)
    assert code == 0
    werte = dict(z.split("=", 1) for z in umgebung.read_text(encoding="utf-8").splitlines())
    assert Path(werte["auswahl_teil_1"]).name.startswith("auswahl_leicht_teil1_")
    teil_1, teil_2 = _zeilen(werte["auswahl_teil_1"]), _zeilen(werte["auswahl_teil_2"])
    assert sorted(teil_1 + teil_2) == sorted(_zeilen(out)) and not set(teil_1) & set(teil_2)
    assert "Teil 1:" in err and "Teil 2:" in err


# --- SYS-FIXDIENST-01 #6512 E1: Uebergang bis zur Ursachen-Reparatur ----------------------------


@pytest.mark.parametrize("anzahl,teile_schwer", [(20, 0), (5, 0), (20, 3)])
def test_6512_protokoll_nennt_verteiler_nicht_mit_mittelwert(umgebung, capsys, anzahl, teile_schwer):
    verteiler = "tests/test_verteiler.py"
    unbekannt = "tests/test_neu.py"
    bekannt = [f"tests/test_{i:03d}.py" for i in range(39)]
    dauern = {d: 70 if i < 3 else 10 for i, d in enumerate(bekannt)}
    ci_teststufe.haelften_schreiben(
        [*bekannt, verteiler, unbekannt], "probe", dauern, anzahl, teile_schwer)
    meldungen = [z for z in capsys.readouterr().err.splitlines() if "Dateien ohne Dauer" in z]
    erwartet = [unbekannt] if anzahl == 20 and not teile_schwer else sorted([unbekannt, verteiler])
    assert meldungen == [
        f"Teile: {len(erwartet)} Dateien ohne Dauer (zaehlen mit dem Mittelwert): " + ", ".join(erwartet)
    ]


@pytest.mark.parametrize("anzahl", [20, 21])
@pytest.mark.parametrize("dauer_bekannt", [True, False])
def test_6512_verteiler_laeuft_ab_zwanzig_teilen_allein(umgebung, anzahl, dauer_bekannt):
    verteiler = "tests/test_verteiler.py"
    rest = [f"tests/test_{i:03d}.py" for i in range(39)]
    auswahl = [*rest, verteiler]
    dauern = {d: 10 for d in auswahl if d != verteiler or dauer_bekannt}
    pfade = ci_teststufe.haelften_schreiben(auswahl, "probe", dauern, anzahl)
    teile = [_zeilen(p) for p in pfade]
    assert len(teile) == anzahl
    assert teile[0] == [verteiler]
    assert teile[1:] == ci_teststufe.teile_nach_dauer(rest, dauern, anzahl - 1)[0]
    flach = [d for teil in teile for d in teil]
    assert sorted(flach) == sorted(auswahl)
    assert len(flach) == len(set(flach))
    # Kein exakter Protokollwert: Abnahme verlangt Isolation, nicht geschaetzte Worker-Sekunden.
    for doppelt in (verteiler, rest[0]):
        with pytest.raises(ci_teststufe.StufenFehler, match="doppelte Testdateien"):
            ci_teststufe.haelften_schreiben([*auswahl, doppelt], "probe", dauern, anzahl)


def test_6512_echte_auswahl_teil_1_ist_nur_verteiler(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "voll")
    monkeypatch.setenv("KS_TEILE", "20")
    monkeypatch.setenv("KS_TEIL", "1")
    code, out, _err = _lauf(capsys)
    assert code == 0
    werte = dict(z.split("=", 1) for z in umgebung.read_text(encoding="utf-8").splitlines())
    assert werte["auswahl_mein_teil"] == werte["auswahl_teil_1"]
    assert _zeilen(werte["auswahl_mein_teil"]) == ["tests/test_verteiler.py"]
    teile = [_zeilen(werte[f"auswahl_teil_{i}"]) for i in range(1, 21)]
    flach = [d for teil in teile for d in teil]
    assert sorted(flach) == sorted(_zeilen(out)) == sorted(VOLL)
    assert len(flach) == len(set(flach))


@pytest.mark.parametrize("anzahl,mit_verteiler", [(2, True), (5, True), (20, False)])
def test_6512_sonst_bleibt_die_verteilung(umgebung, anzahl, mit_verteiler):
    auswahl = [f"tests/test_{i:03d}.py" for i in range(40)]
    if mit_verteiler:
        auswahl.append("tests/test_verteiler.py")
    dauern = {d: (i * 7) % 23 + 0.5 for i, d in enumerate(auswahl)}
    pfade = ci_teststufe.haelften_schreiben(auswahl, "probe", dauern, anzahl)
    teile = [_zeilen(p) for p in pfade]
    assert teile == ci_teststufe.teile_nach_dauer(auswahl, dauern, anzahl)[0]
    flach = [d for teil in teile for d in teil]
    assert sorted(flach) == sorted(auswahl)
    assert len(flach) == len(set(flach))


# --- SYS-PCLAST-01 W2 E1: Teilezahl aus KS_TEILE, eigene Datei aus KS_TEIL ------------------------


def test_fuenf_teile_aus_ks_teile(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "voll")
    monkeypatch.setenv("KS_TEILE", "5")
    code, out, err = _lauf(capsys)
    assert code == 0
    assert "KS_TEILE nicht gesetzt" not in err
    werte = dict(z.split("=", 1) for z in umgebung.read_text(encoding="utf-8").splitlines())
    assert [k for k in werte if k.startswith("auswahl_teil_")] == [f"auswahl_teil_{i}" for i in range(1, 6)]
    assert "auswahl_mein_teil" not in werte                      # ohne KS_TEIL keine eigene Datei
    teile = [_zeilen(werte[f"auswahl_teil_{i}"]) for i in range(1, 6)]
    flach = [d for teil in teile for d in teil]
    assert sorted(flach) == sorted(VOLL)
    assert len(flach) == len(set(flach))                          # jede Datei genau einmal
    assert "Teil 5:" in err


def test_ks_teil_gibt_eigene_datei(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_TESTSTUFE", "voll")
    monkeypatch.setenv("KS_TEILE", "5")
    monkeypatch.setenv("KS_TEIL", "3")
    code, _out, _err = _lauf(capsys)
    assert code == 0
    werte = dict(z.split("=", 1) for z in umgebung.read_text(encoding="utf-8").splitlines())
    assert werte["auswahl_mein_teil"] == werte["auswahl_teil_3"]


@pytest.mark.parametrize("wert", ["0", "-1", "x", "2.5"])
def test_ks_teile_ungueltig_ist_exit_1(umgebung, monkeypatch, capsys, wert):
    monkeypatch.setenv("KS_TEILE", wert)
    code, out, err = _lauf(capsys)
    assert code == 1 and out == "" and "KS_TEILE" in err
    assert not umgebung.exists()


@pytest.mark.parametrize("wert", ["6", "0", "x"])
def test_ks_teil_ausserhalb_ist_exit_1(umgebung, monkeypatch, capsys, wert):
    monkeypatch.setenv("KS_TEILE", "5")
    monkeypatch.setenv("KS_TEIL", wert)
    code, out, err = _lauf(capsys)
    assert code == 1 and out == "" and "KS_TEIL" in err
    assert not umgebung.exists()


@pytest.mark.parametrize("nummer", [1, 2, 3, 4, 5])
def test_kombi_echte_auswahl_partition_und_mein_teil(umgebung, monkeypatch, capsys, nummer):
    monkeypatch.setenv("KS_TEILE", "5")
    monkeypatch.setenv("KS_TEILE_SCHWER", "3")
    monkeypatch.setenv("KS_TEIL", str(nummer))
    dauern = ci_teststufe.lies_dauern()
    schwer = {d for d in VOLL if d in dauern and dauern[d] >= 60}
    assert len(schwer) >= 3  # Invariante gegen echte Dauer-Datei, keine eingefrorene Zahl.
    code, out, _err = _lauf(capsys)
    assert code == 0
    w = dict(z.split("=", 1) for z in umgebung.read_text(encoding="utf-8").splitlines())
    teile = [_zeilen(w[f"auswahl_teil_{n}"]) for n in range(1, 6)]
    flach = [d for teil in teile for d in teil]
    assert sorted(flach) == sorted(_zeilen(out)) == sorted(VOLL)
    assert len(flach) == len(set(flach))
    assert set(teile[0] + teile[1]).isdisjoint(schwer)
    assert set(teile[2] + teile[3] + teile[4]) == schwer
    assert w["auswahl_mein_teil"] == w[f"auswahl_teil_{nummer}"]


def test_kombi_datei_ohne_dauer_ist_leicht(umgebung):
    dauern = {"a": 60, "b": 61, "c": 100, "d": 59.99, "e": 1}
    pfade = ci_teststufe.haelften_schreiben([*dauern, "neu"], "probe", dauern, 5, 3)
    teile = [_zeilen(p) for p in pfade]
    assert "neu" in teile[0] + teile[1]
    assert set(teile[2] + teile[3] + teile[4]) == {"a", "b", "c"}


@pytest.mark.parametrize("wert", ["-1", "5", "6", "x", "2.5"])
def test_kombi_ungueltige_teile_schwer_exit1(umgebung, monkeypatch, capsys, wert):
    monkeypatch.setenv("KS_TEILE", "5")
    monkeypatch.setenv("KS_TEILE_SCHWER", wert)
    code, _out, err = _lauf(capsys)
    assert code == 1 and "KS_TEILE_SCHWER" in err and not umgebung.exists()


@pytest.mark.parametrize("dauern,wort", [({"a": 60, "b": 61, "c": 1, "d": 1}, "schwere"),
    ({"a": 60, "b": 61, "c": 62, "d": 1}, "leer")])
def test_kombi_zu_wenig_schwere_oder_leerer_lokaler_teil_exit1(umgebung, monkeypatch, capsys, dauern, wort):
    monkeypatch.setattr(testgate_klassen, "bau_auswahl", lambda root: list(dauern))
    monkeypatch.setattr(ci_teststufe, "lies_dauern", lambda: dauern)
    monkeypatch.setenv("KS_TEILE", "5")
    monkeypatch.setenv("KS_TEILE_SCHWER", "3")
    code, _out, err = _lauf(capsys)
    assert code == 1 and wort in err and not umgebung.exists()
