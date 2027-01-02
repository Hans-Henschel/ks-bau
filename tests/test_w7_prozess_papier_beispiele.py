"""W7-Prüfhilfen zu den zwei schreibgeschützten Beispielen, keine eigene Abnahme.

Die echte Fehlerakte wird nur gelesen. Park-Proben schreiben nur in tmp_path;
beide Werkzeuge laufen in-process, ohne Netz und ohne ersetzten Prüf-Kern.
"""
import json

from scripts import park_wiedervorlage as pw
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


AKTE = f"{_REL_BEFUNDE}/graph/142-t915_20261129T221957Z_265e8f.md"


def test_beispiel_2_ausloeser_ohne_zweiten_absatz_bleibt_sichtbar(tmp_path, capsys):
    ziel = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_Probe.md"
    ziel.parent.mkdir(parents=True)
    ziel.write_text(
        "# Probe\n\n## Hans-Übersicht\n\n"
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
        "|---|---|---|---|\n"
        "| W1 | Probe | soll | ⏸ Park · Auslöser: Hans entscheidet am Review-Tag · Review 2026-12-01 |\n"
        "| W2 | Offen | soll | ⏸ Park · Auslöser: Messweg fehlt plus benötigtes Bauteil Eintrittsleser · Review 2026-12-01 |\n"
        "| W3 | Leer | soll | ⏸ Park · Auslöser: · Review 2026-12-01 |\n"
        "| W4 | Ohne Datum | soll | ⏸ Park · Auslöser: Quelle nennt den Eintritt |\n"
        "\n## Vision-Anker\n",
        encoding="utf-8",
    )
    assert pw.main(["--root", str(tmp_path), "--stichtag", "2026-12-01",
                    "--json", "--alle"]) == 0
    ausgabe = capsys.readouterr()
    assert "GitHub-Tickets nicht gelesen" in ausgabe.err
    daten = json.loads(ausgabe.out)
    assert len(daten["parks"]) == 4
    assert not any(e["art"].startswith("messweg_") for e in daten["eintraege"])
    assert all("messweg" not in p for p in daten["parks"])
    assert all("messweg_klasse" not in e for e in daten["eintraege"])
    faellig = {e["id"]: e for e in daten["eintraege"] if e["art"] == "review_faellig"}
    assert set(faellig) == {"W1", "W2", "W3"}
    assert faellig["W1"]["ausloeser"] == "Auslöser: Hans entscheidet am Review-Tag"
    assert "Messweg fehlt plus benötigtes Bauteil Eintrittsleser" in faellig["W2"]["ausloeser"]
    assert {e["id"] for e in daten["eintraege"] if e["art"] == "ausloeser_fehlt"} == {"W3"}
    assert {e["id"] for e in daten["eintraege"] if e["art"] == "review_fehlt"} == {"W4"}
