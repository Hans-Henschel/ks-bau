"""E3a-Nachbesserung (Ticket #1397): Sitzung wählt den Ort, Marke aus dem Ticket,
unbekannte Tiefe vollständig, kein zweites Pfad-Muster.

Kein Netz: Marken kommen über `--marken-json`; tmp_path isoliert alle Proben.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import code_bild
from scripts import docwacht_bauplan_waechter as wd
from scripts import papier_pfade as pp
from scripts import park_wiedervorlage as pw
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(warum_nicht_leichter="Nachbesserung startet echte Teil-pytest-Kinder (>150 s)", zustaendig="ticket-1397")

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "scripts" / "gate_vorflug.py"


def skelett(tmp_path, *args):
    return subprocess.run([sys.executable, str(GATE), "--repo-root", str(tmp_path), "skelett", *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_ticket_weg_legt_plan_unter_bau_system_an(tmp_path):
    p = skelett(tmp_path, "--doc-typ", "bauplan", "--ticket", "1500", "--name", "probe",
                "--marken-json", "[]")
    assert p.returncode == 0, p.stdout + p.stderr
    ziel = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md"
    assert ziel.is_file()
    assert ziel.read_text(encoding="utf-8").splitlines()[0] == (
        "> ⬆ **Übersicht:** [Ticket #1500](https://github.com/Hans-Henschel/kalter-stern/issues/1500)")
    assert pp.vorhaben_ordner(f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md")


def test_ticket_weg_marke_waehlt_bereich(tmp_path):
    # W4 E1: ein Konzept entsteht nicht mehr; der Bereichs-Test laeuft ueber den Hauptplan.
    p = skelett(tmp_path, "--doc-typ", "bauplan", "--ticket", "1501", "--name", "po-probe",
                "--marken-json", '["laeuft", "projekt:po"]')
    assert p.returncode == 0, p.stdout + p.stderr
    assert (tmp_path / f"{_REL_VORHABEN}/po/1501-po-probe/BAUPLAN_po-probe.md").is_file()
    assert not (tmp_path / f"{_REL_VORHABEN}/bau-system").exists()


def test_ticket_weg_ohne_aufruf_kein_ordner_und_fehler_laut(tmp_path):
    # Mehrdeutige Marken: Exit 2, kein Ordner.
    p = skelett(tmp_path, "--doc-typ", "bauplan", "--ticket", "1502", "--name", "x",
                "--marken-json", '["projekt:po", "projekt:hmdi"]')
    assert p.returncode == 2 and "Mehrdeutig" in p.stderr
    # Ungültiger doc-typ: Exit 2 vor dem Anlegen des Ordners.
    p = skelett(tmp_path, "--doc-typ", "akte", "--ticket", "1502", "--name", "x", "--marken-json", "[]")
    assert p.returncode == 2
    assert not (tmp_path / "docs").exists()


@pytest.mark.parametrize("args", [
    ["--ziel", "a.md", "--ticket", "1", "--name", "x"],
    [],
    ["--ticket", "1"],
    ["--ziel", "a.md", "--marken-json", "[]"],
])
def test_ticket_weg_und_ziel_schliessen_sich_aus(tmp_path, args):
    p = skelett(tmp_path, "--doc-typ", "bauplan", *args)
    assert p.returncode == 2
    assert not list(tmp_path.glob("**/*.md"))


def test_ziel_bleibt_gueltig_und_legt_keinen_ordner_an(tmp_path):
    ziel = tmp_path / f"{_REL_VORHABEN}/bau-system/1503-a/BAUPLAN_a.md"
    p = skelett(tmp_path, "--doc-typ", "bauplan", "--ziel", str(ziel))
    assert p.returncode == 2 and "Parent-Ordner fehlt" in p.stdout
    ziel.parent.mkdir(parents=True)
    p = skelett(tmp_path, "--doc-typ", "bauplan", "--ziel", str(ziel))
    assert p.returncode == 0, p.stdout


def test_marken_ohne_json_kommen_aus_ticket_sitzung(tmp_path, monkeypatch):
    from scripts import gate_vorflug
    import ticket_sitzung  # dieselbe Modul-Identität, die gate_vorflug lädt
    monkeypatch.setattr(ticket_sitzung, "_ticket_projekt", lambda nr: "hmdi" if nr == "7" else None)
    assert gate_vorflug._ticket_marken(7, None) == ["projekt:hmdi"]
    assert gate_vorflug._ticket_marken("8", None) == []
    with pytest.raises(ValueError):
        gate_vorflug._ticket_marken(7, '{"a": 1}')


@pytest.mark.parametrize("rel", [
    f"{_REL_VORHABEN}/bau-system/1500-probe/zu/tief/plan.md",
    f"{_REL_VORHABEN}/bau-system/1500-probe/zu/tief/bild.png",
    f"{_REL_VORHABEN}/NOTIZ.png",
    f"{_REL_VORHABEN}/bauplaene/zu/tief/plan.md",
    f"{_REL_VORHABEN}/bauplaene/testdaten/ergebnis.md",
    f"{_REL_VORHABEN}/bau-system/x/plan.md",
    # E5e-1b: die abgeschafften Altform-Ordner melden laut, auch Nicht-.md-Anlagen
    f"{_REL_VORHABEN}/bauplaene/BAUPLAN_X.md",
    f"{_REL_VORHABEN}/bauplaene/BAUPLAN_X.svg",
    f"{_REL_VORHABEN}/{_ARCHIV}/x/y/z.md",
])
def test_unbekannte_tiefe_vollstaendig(rel):
    assert pp.unbekannte_vorhaben_tiefe(rel)


@pytest.mark.parametrize("rel", [
    f"{_REL_VORHABEN}/RENOVATION_PLAN.md",
    f"{_REL_VORHABEN}/RENOVATION_ARCHIV.md",
    f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md",
    f"{_REL_VORHABEN}/bau-system/1500-probe/ERKLAERUNG.md",
    f"{_REL_VORHABEN}/_hook_backup/a.sh",
    f"{_REL_VORHABEN}/bench_data/a/b.json",
    f"{_REL_VORHABEN}/repo_runtime_data/a.json",
    f"{_REL_VORHABEN}/referenz/REFERENZ_X.md",
    "docs/other/x.md",
])
def test_bekannte_orte_schweigen(rel):
    assert not pp.unbekannte_vorhaben_tiefe(rel)


@pytest.mark.parametrize("rel", [
    f"{_REL_VORHABEN}/bau-system/1500-probe/mockups/M.md",
    f"{_REL_VORHABEN}/bau-system/1500-probe/mockups/M.png",
])
def test_mockup_ort_im_ticket_ordner_schweigt(rel):
    assert not pp.unbekannte_vorhaben_tiefe(rel)
    assert not pp.ist_aktive_papier_doc(rel)


@pytest.mark.parametrize("rel", [
    f"{_REL_VORHABEN}/bau-system/1500-probe/sonstwas/X.md",
    f"{_REL_VORHABEN}/bau-system/1500-probe/mockups/tief/M.md",
    f"{_REL_VORHABEN}/bau-system/x/mockups/M.md",
])
def test_andere_unterordner_melden_weiter(rel):
    assert pp.unbekannte_vorhaben_tiefe(rel)


def test_ausnahmen_sind_benannte_konstanten():
    assert pp.TIEFE_AUSNAHME_DATEIEN == {"RENOVATION_PLAN.md", "RENOVATION_ARCHIV.md"}
    assert pp.TIEFE_REST_ORDNER == {"_hook_backup", "bench_data", "repo_runtime_data", "referenz"}


def test_park_wiedervorlage_nutzt_papier_pfade_und_liest_neue_tiefe(tmp_path):
    neu = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md"
    neu.parent.mkdir(parents=True)
    neu.write_text("x", encoding="utf-8")
    (tmp_path / f"{_REL_VORHABEN}/bau-system/zu-tief").mkdir()
    (tmp_path / f"{_REL_VORHABEN}/bau-system/zu-tief/BAUPLAN_x.md").write_text("x", encoding="utf-8")
    assert pw.DateisystemLeser(tmp_path).liste_vorhaben() == [
        f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md"]


def test_park_wiedervorlage_liest_plan_in_neuer_tiefe(tmp_path):
    neu = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md"
    neu.parent.mkdir(parents=True)
    neu.write_text("# P\n", encoding="utf-8")
    quellen = []
    pw._bauplaene(pw.DateisystemLeser(tmp_path), pw.datetime.date(2026, 11, 8), quellen)
    assert {"pfad": f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md",
            "status": "gelesen", "grund": None} in quellen


def test_docwacht_ordner_neue_tiefe_zaehlt_als_reno(tmp_path):
    root = str(tmp_path)
    assert wd._ordner(root, root + f"/{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_x.md")[0] == "reno"
    # E5e-1b: Altform-Ordner gelten nicht mehr als Papier-Ort
    assert wd._ordner(root, root + f"/{_REL_VORHABEN}/bauplaene/BAUPLAN_x.md")[0] == "bau"
    assert wd._ordner(root, root + "/plan/bauplaene/BAUPLAN_x.md")[0] == "bau"


def test_code_bild_findet_plan_in_beiden_tiefen(tmp_path):
    # E5e-1b: nur die Tiefe `<bereich>/<nr>-<name>/` zaehlt; ein Plan im Altform-Ordner wird nicht gefunden.
    alt = tmp_path / f"{_REL_VORHABEN}/bauplaene/BAUPLAN_A.md"
    neu = tmp_path / f"{_REL_VORHABEN}/po/1500-x/BAUPLAN_B.md"
    for f in (alt, neu):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
    assert code_bild.plan_rel_nach_name(tmp_path, "BAUPLAN_A.md") is None
    assert code_bild.plan_rel_nach_name(tmp_path, "BAUPLAN_B.md") == f"{_REL_VORHABEN}/po/1500-x/BAUPLAN_B.md"
    assert code_bild.plan_rel_nach_name(tmp_path, "BAUPLAN_C.md") is None


# --- dritte Überarbeitung (Audit 4) ---------------------------------------------------------

def test_rest_ordner_ausnahme_nur_erstes_segment():
    assert pp.unbekannte_vorhaben_tiefe(f"{_REL_VORHABEN}/bau-system/1500-probe/referenz/BAUPLAN_X.md")
    assert not pp.unbekannte_vorhaben_tiefe(f"{_REL_VORHABEN}/referenz/REFERENZ_X.md")
    assert not pp.unbekannte_vorhaben_tiefe(f"{_REL_VORHABEN}/bench_data/reihe/BAUPLAN_A.md")


def _messung_repo(tmp_path, monkeypatch):
    from scripts import papier_check as pc
    monkeypatch.setattr(pc, "REPO_ROOT", str(tmp_path))
    monkeypatch.setattr(pc, "DOCS", str(tmp_path / _REL_VORHABEN))
    return pc


def _papier(root, rel, text):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def test_messung_papier_ohne_ticket_feld_wird_ausgewiesen(tmp_path, monkeypatch):
    pc = _messung_repo(tmp_path, monkeypatch)
    _papier(tmp_path, f"{_REL_VORHABEN}/bau-system/1500-a/BAUPLAN_A.md", "# A\n")
    ist = pc.messung_vorhaben([{"number": 1500, "title": "Etwas anderes"}])
    assert ist["nicht_zuordenbar"] == 1
    assert ist["nenner"] == 0
    assert "nur über zuordenbare Papiere" in ist["hinweis"]


def test_messung_kennung_eindeutig_ordnet_zu_mehrdeutig_nicht(tmp_path, monkeypatch):
    pc = _messung_repo(tmp_path, monkeypatch)
    rel = f"{_REL_VORHABEN}/bau-system/1500-a/BAUPLAN_SYS-FOO-01_Name.md"
    _papier(tmp_path, rel, "# A\n")
    eindeutig = [{"number": 1500, "title": "SYS-FOO-01 E1"}, {"number": 1501, "title": "anderes"}]
    ist = pc.messung_vorhaben(eindeutig)
    assert ist["zugeordnet_ueber_kennung"] == {rel: 1500}
    assert (ist["nenner"], ist["zaehler"], ist["nicht_zuordenbar"]) == (1, 1, 0)
    mehrdeutig = [{"number": 1500, "title": "SYS-FOO-01 E1"}, {"number": 1501, "title": "SYS-FOO-01 E2"}]
    ist = pc.messung_vorhaben(mehrdeutig)
    assert ist["nicht_zuordenbar"] == 1 and ist["nenner"] == 0


def test_park_wiedervorlage_liest_neue_tiefe_ohne_alten_ordner(tmp_path):
    """E5e-4b/E5e-1b: der Leser liest nur die neue Tiefe; der abgeschaffte Ordner `bauplaene/` kommt
    in keiner Quelle vor."""
    neu = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md"
    neu.parent.mkdir(parents=True)
    neu.write_text("# P\n", encoding="utf-8")
    quellen = []
    pw._bauplaene(pw.DateisystemLeser(tmp_path), pw.datetime.date(2026, 11, 8), quellen)
    assert {"pfad": f"{_REL_VORHABEN}/bau-system/1500-probe/BAUPLAN_probe.md",
            "status": "gelesen", "grund": None} in quellen
    assert all("bauplaene" not in q["pfad"] for q in quellen)


def test_park_wiedervorlage_nutzt_zentrale_glob_quelle(monkeypatch, tmp_path):
    monkeypatch.setattr(pw.papier_pfade, "vorhaben_neu_globs", lambda: (f"{_REL_VORHABEN}/po/[0-9]*-*/*.md",))
    for rel in (f"{_REL_VORHABEN}/po/1500-x/BAUPLAN_a.md", f"{_REL_VORHABEN}/bau-system/1501-y/BAUPLAN_b.md"):
        _papier(tmp_path, rel, "x")
    assert pw.DateisystemLeser(tmp_path).liste_vorhaben() == [f"{_REL_VORHABEN}/po/1500-x/BAUPLAN_a.md"]
