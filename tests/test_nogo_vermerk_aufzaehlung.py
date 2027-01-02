"""E14 (Ticket #2232): NO-GO-Vermerke als Aufzaehlung (`- `, `* `, `+ `) werden gelesen.

Datenquelle: Abschnitt "## NO-GO-Vermerke" im PR-Text von PR #1942 (Ticket #1861),
Befund 55-t2008. Ohne Netz; die PR-Zeilen stehen als Literal im Test.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ticket_sitzung as ts

ZEILEN_MIT_STRICH = [
    "- 869bfeac2ad1 0 stimmte Index-Vormerkung wurde mitcommittet",
    "- 869bfeac2ad1 1 stimmte gestagte Fremddatei empirisch belegt",
    "- 25c91e2227e2 0 stimmte Runden-Brief-Prüfung nur in einem Zweig",
    "- 25c91e2227e2 1 stimmte-nicht Umbenennung durch den Bauer ist Bau-Arbeit",
    "- 316d3eea9475 0 stimmte Datei-zu-Ordner zog Runden-Brief mit",
    "- 316d3eea9475 1 stimmte Selbst-Commit meldete Vorab-Fremddatei nicht",
    "- 91c04462cf63 0 stimmte Randfälle, gelöst über die laute Schlussprobe",
]
ZEILEN_OHNE_STRICH = [z[2:] for z in ZEILEN_MIT_STRICH]

ERWARTET = [
    ("869bfeac2ad1", 0, "stimmte"),
    ("869bfeac2ad1", 1, "stimmte"),
    ("25c91e2227e2", 0, "stimmte"),
    ("25c91e2227e2", 1, "stimmte-nicht"),
    ("316d3eea9475", 0, "stimmte"),
    ("316d3eea9475", 1, "stimmte"),
    ("91c04462cf63", 0, "stimmte"),
]


def _kern(vermerke):
    return [(v[0], v[1], v[2]) for v in vermerke]


def test_beispiel1_sieben_zeilen_mit_strich_gelesen():
    vermerke, unlesbar = ts._nogovermerke_lesen(ZEILEN_MIT_STRICH)
    assert unlesbar == []
    assert _kern(vermerke) == ERWARTET
    # fund_bestaetigt-Zaehlung wie Gegenprobe #1863: 6 stimmte, 1 stimmte-nicht
    assert sum(1 for v in vermerke if v[2] == "stimmte") == 6
    assert sum(1 for v in vermerke if v[2] == "stimmte-nicht") == 1


def test_beispiel2_zeilen_ohne_strich_gleiches_ergebnis():
    vermerke, unlesbar = ts._nogovermerke_lesen(ZEILEN_OHNE_STRICH)
    assert unlesbar == []
    assert _kern(vermerke) == ERWARTET


def test_beispiel3_falscher_platz_bleibt_unlesbar_und_wird_gemeldet(monkeypatch, capsys):
    falsch = "- abc123 2 stimmte"
    vermerke, unlesbar = ts._nogovermerke_lesen([falsch])
    assert vermerke == []
    assert len(unlesbar) == 1 and "abc123 2 stimmte" in unlesbar[0]

    # Meldeweg ohne Netz/Langfuse: Schreib- und Luecken-Schritt stillgelegt.
    monkeypatch.setattr(ts, "_vermerke_schreiben", lambda v, s: None)
    monkeypatch.setattr(ts, "_fehlende_vermerke", lambda nr, v: None)
    uebergabe = f"## NO-GO-Vermerke\n{falsch}\n\n## Folge von\nkeins\n"
    ts._landen_vermerke(1, uebergabe, schreiben=False)
    err = capsys.readouterr().err
    assert "NO-GO-Vermerk nicht lesbar" in err
    assert "abc123 2 stimmte" in err


def test_stern_und_plus_varianten_werden_gelesen():
    for marke in ("* ", "+ "):
        zeilen = [marke + z for z in ZEILEN_OHNE_STRICH]
        vermerke, unlesbar = ts._nogovermerke_lesen(zeilen)
        assert unlesbar == [], marke
        assert _kern(vermerke) == ERWARTET, marke


def test_strich_keine_no_go_ergibt_leer():
    assert ts._nogovermerke_lesen(["- keine NO-GO"]) == ([], [])
