"""C2: Eintrag C2 (`D:/Temp`) in `scripts/raeum_orte.json` und Spiegel gegen C1 (nur Textdateien, kein PowerShell)."""

# Rückverfolgung: test_c2_liste_ids_o1_c1_c2 | https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404 | „`D:\Temp` (Ziel der Benutzer-Variable TEMP, keine Junction) wird als Eintrag C2 der Räum-Liste aufgenommen“
# Rückverfolgung: test_c2_inhalt | https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404 | „Deckt genau die 7-Tage-Regel mit Sitzungsschutz, nichts darüber hinaus.“
# Rückverfolgung: test_c2_spiegelt_c1_schutz_nie_quelle | regeln/bei-regel-kern-und-memory-pflege/regel_raeum_orte_2026-12-13_ticket-4395.md Abschnitt C:-Temp | „ein Spiegel-Test hält Liste und Mechanik gleich“

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LISTE = ROOT / "scripts" / "raeum_orte.json"

C2_GO = "https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404"
MUSTER_EINHEIT = r"E1[a-z]-\w+(?:-\w+)*"


def _orte():
    return json.loads(LISTE.read_text(encoding="utf-8"))["orte"]


def _eintrag(eid):
    orte = {e["id"]: e for e in _orte()}
    assert eid in orte, f"{eid} fehlt in scripts/raeum_orte.json; vorhanden: {sorted(orte)}"
    return orte[eid]


def test_c2_liste_ids_o1_c1_c2():
    # Auftrag Einschalten M1: M1 steht zuletzt, D:-Eintraege sind genau O1/C2/M1.
    # C2 ist Hans' Freigabe vom 2026-12-16 fuer D:\Temp (Ziel der Benutzer-Variable TEMP): https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404
    # Fängt nicht: die Wirkung des Eintrags.
    orte = _orte()
    assert [e["id"] for e in orte] == ["O1", "C1", "C2", "M1"]
    assert {e["id"] for e in orte if e["laufwerk"] == "D:"} == {"O1", "C2", "M1"}


def test_m1_echte_liste_und_freigabe(monkeypatch):
    # Auftrag Punkte 1/3, E3-1: fehlendes/falsches M1 oder nicht wirksame Freigabe.
    # Naechster: test_c2_inhalt; neu: echter Parser und Messdaten-Freigabe.
    # Nur Lesen, keine Prozesse, keine Wirkung in echten Ticket-Ordnern.
    from types import SimpleNamespace

    from scripts import messdaten_raeumen, orca_ticket

    m1 = _eintrag("M1")
    fremd = Path(m1["wurzel"])
    monkeypatch.setattr(messdaten_raeumen.wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd, arbeitsordner_dach=fremd.parent / "Bau_System.worktrees"))
    assert m1["wurzel"] == "D:/00_AI_Projekte/01_Bau_System/Bau_System.fremd"
    assert m1["mechanik"] == "messdaten"
    assert m1["stellung"] == "raeumen"
    assert m1["go"] == "https://github.com/Hans-Henschel/kalter-stern/issues/5401#issuecomment-8200766901"
    assert m1["nie"] == ["_haupt", "kalter-stern", "Bau_System", "_gesichert"]
    orte = orca_ticket.raeum_liste_lesen(LISTE)
    assert orte == _orte()
    assert messdaten_raeumen.freigegeben(orte, True)
    assert not messdaten_raeumen.freigegeben(orte, False)


def test_m1_alter_und_nie_an_mechanik(tmp_path):
    # Auftrag 4 / E3-1. Naechster: test_m1_echte_liste_und_freigabe;
    # nur neu: Listenalter gegen echte Ruhezeit, Nie-Namen durch echten Ticket-Selektor.
    import pytest

    from scripts import messdaten_raeumen as mr
    m1 = _eintrag("M1")
    assert m1["alter_tage"] * 24 * 60 * 60 == mr.TAG == 86400
    assert "kalter-stern" in m1["nie"]  # E4b: Papiername bleibt auch als Ticket unwaehlbar.
    for name in m1["nie"]:
        (tmp_path / "RTS-BR" / name).mkdir(parents=True)
        (tmp_path / "Bau_System.worktrees" / name / "_runtime").mkdir(parents=True)
        with pytest.raises(mr.NichtPruefbar, match="Nicht-Nummer"):
            mr._tickets_orte({name}, tmp_path / "RTS-BR", tmp_path / "Bau_System.worktrees")


def test_e4b_echte_liste_projektumfang_und_rechnerort(tmp_path, monkeypatch):
    # E4-1/E4-7, Entschieden 1/5: alte M1-Wurzel gibt kein zweites Projekt frei.
    # Naechster: test_m1_echte_liste_und_freigabe; nur neu: Projektumfang
    # mit echtem Listeneintrag und beiden abweichenden Rechner-Orten.
    # Abhaengigkeiten: echte Liste -> Parser -> Freigabe/Projekt-Guard;
    # Systemorte an Wegwerf-Grenze ersetzt; Netz/Prozesse/Loeschung: leer.
    from types import SimpleNamespace

    from scripts import messdaten_raeumen as mr
    from scripts import orca_ticket

    orte = orca_ticket.raeum_liste_lesen(LISTE)
    m1 = next(o for o in orte if o["id"] == "M1")
    fremd = tmp_path / "Bau_System.fremd"
    dach = tmp_path / "Bau_System.worktrees"
    fremd.mkdir()
    dach.mkdir()
    # Nur die Rechner-Basis umsetzen, alten RTS-BR-Suffix nicht verschlucken.
    relativ = Path(m1["wurzel"]).relative_to(
        Path("D:/00_AI_Projekte/01_Bau_System/Bau_System.fremd"))
    m1["wurzel"] = str(fremd / relativ)
    monkeypatch.setattr(mr.wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd, arbeitsordner_dach=dach))
    assert mr.freigabe_ort_fehler(orte) is None
    assert mr.projekt_freigegeben(orte, True, "RTS-BR")
    assert mr.projekt_freigegeben(orte, True, "Neu-Spiel")
    assert not mr.projekt_freigegeben(orte, True, "kalter-stern")
    assert not mr.projekt_freigegeben(orte, False, "Neu-Spiel")
    for falsche_orte in (
        SimpleNamespace(fremd_ordner=tmp_path / "falscher-ort", arbeitsordner_dach=dach),
        SimpleNamespace(fremd_ordner=fremd, arbeitsordner_dach=tmp_path / "falsches-dach"),
    ):
        monkeypatch.setattr(mr.wurzeln, "systemorte", lambda orte=falsche_orte: orte)
        assert "Abweichung" in mr.freigabe_ort_fehler(orte)
        assert not mr.freigegeben(orte, True)
        for projekt in ("RTS-BR", "Neu-Spiel", "kalter-stern"):
            assert not mr.projekt_freigegeben(orte, True, projekt)


def test_c2_inhalt():
    # Fehler: C2 hat falsche Wurzel, falsches Laufwerk, falsche Mechanik, falsches Alter, falsche Stellung oder einen anderen Go-Beleg als Hans' Kommentar 7753432404.
    # Fängt nicht: ob scripts/temp_aufraeumen.ps1 auf D:\Temp richtig zaehlt.
    c2 = _eintrag("C2")
    assert c2["laufwerk"] == "D:"
    assert c2["wurzel"] == "D:/Temp"
    assert c2["einheit"] == "ordner"
    assert c2["mechanik"] == "ps1-kindprozess"
    assert c2["alter_tage"] == 7
    assert c2["stellung"] == "raeumen"
    assert c2["go"] == C2_GO


def test_c2_spiegelt_c1_schutz_nie_quelle():
    # Fehler: C2 weicht in `schutz`, `nie`, `alter_tage` oder den Einheiten E1a-E1d der `quelle` von C1 ab (Liste und Mechanik laufen auseinander).
    # Fängt nicht: echtes Loesch-Verhalten.
    c1 = _eintrag("C1")
    c2 = _eintrag("C2")
    assert c2["schutz"] == c1["schutz"]
    assert c2["nie"] == c1["nie"]
    assert c2["alter_tage"] == c1["alter_tage"]
    c1_einheiten = set(re.findall(MUSTER_EINHEIT, c1["quelle"]))
    assert len(c1_einheiten) == 4
    assert set(re.findall(MUSTER_EINHEIT, c2["quelle"])) == c1_einheiten
