"""W4 (#3191, SYS-ZEILENZEIGER-WACHT-01): kein neues Konzept, Planform im Hauptplan.

Tests vor dem Bau (E4): Soll-Tests fuer E1/E2/E6, Regression fuer die Eingabe-
Aufteilung mit Bestands-Konzept. Kein Netz, kein Modell, kein Prozess; tmp_path
isoliert alle Proben. Nur Gruppe 2 liest den echten #915-Hauptplan (read-only).
"""
from pathlib import Path

import pytest

from scripts import gate_vorflug
from scripts import kontra
from scripts import papier_pfade as pp
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

ROOT = Path(__file__).resolve().parents[1]
# Bestands-Test: der echte Hauptplan; die Papier-Basis kommt aus `wurzeln`, nicht aus `__file__`.
HAUPTPLAN_915 = (Path(_ort_wurzeln.papier_basis()) / f"{_REL_VORHABEN}/bau-system/915-sys-zeilenzeiger-wacht-01"
                 / "BAUPLAN_SYS-ZEILENZEIGER-WACHT-01.md")

ZIEL_KARTE_OK = (
    "# BAUPLAN — Probe\n\n"
    "## Ziel-Karte\n\n"
    "**Von Hans abgenommen am 2026-11-29** — Z1 und Nicht-Ziel.\n\n"
    "| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Sets lesen Papier anders. |\n"
    "| **Prüftermin** | 14 Tage nach Landung. |\n"
    "| **Versuchsobjekt** | keins |\n\n"
    "- **Z1** Papier altert sichtbar.\n"
    "- Nicht-Ziel: kein neuer Wächter.\n\n"
    "## Vision-Anker\n\nSpaeter Text.\n"
)


def _plan(root, rel, text="# BAUPLAN — Probe\n"):
    pfad = root / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")
    return pfad


# ---------------------------------------------------------------- Gruppe 1 (E1)

def test_skelett_konzept_wird_abgelehnt_ohne_datei(tmp_path):
    ziel = tmp_path / "KONZEPT_NEU.md"
    rc, msg = gate_vorflug.write_skelett("konzept", str(ziel), ROOT)
    assert rc == 2, msg
    assert not ziel.exists()
    assert "Hauptplan" in msg


def test_skelett_konzept_ticket_weg_legt_keinen_ordner_an(tmp_path):
    ziel = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-probe/KONZEPT_probe.md"
    rc, msg = gate_vorflug.write_skelett("konzept", str(ziel), tmp_path, ordner_anlegen=True)
    assert rc == 2, msg
    assert not ziel.exists()
    assert not ziel.parent.exists()


@pytest.mark.parametrize("typ", ["hauptplan", "bauplan"])
def test_hauptplan_geruest_traegt_konzept_keines_und_hinweis(tmp_path, typ):
    ziel = tmp_path / "BAUPLAN_Probe.md"
    rc, msg = gate_vorflug.write_skelett(typ, str(ziel), ROOT)
    assert rc == 0, msg
    text = ziel.read_text(encoding="utf-8")
    assert "**Konzept:** keines" in text
    assert "**Konzept:** [K](" not in text
    assert "Alternativen und Entscheid" in text


def test_wellen_geruest_traegt_konzept_keines(tmp_path):
    haupt = tmp_path / "BAUPLAN_Probe.md"
    from test_docwacht_bauplan_waechter import haupt_text
    haupt.write_text(haupt_text(), encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_Probe_W1.md"
    rc, msg = gate_vorflug.write_skelett("wellenbauplan", str(ziel), ROOT,
                                        hauptplan=str(haupt), kernziele="Z1")
    assert rc == 0, msg
    text = ziel.read_text(encoding="utf-8")
    assert "**Konzept:** keines" in text
    assert "**Konzept:** [K](" not in text


# ---------------------------------------------------------------- Gruppe 2 (E2)


def test_ersatzgrundlage_synthetisch_ganzer_block_bis_blockende():
    grundlage = kontra.treue_ersatzgrundlage(ZIEL_KARTE_OK)
    assert "Wer tut danach was anders" in grundlage
    assert "Prüftermin" in grundlage
    assert "**Z1**" in grundlage
    assert "Nicht-Ziel: kein neuer Wächter" in grundlage
    assert "Vision-Anker" not in grundlage


def test_ersatzgrundlage_abnahme_zeile_unter_tabelle_und_kernzielen():
    # Form wie in BAUPLAN_SYS-TESTBAU-01.md und BAUPLAN_RTS-BR-01.md: Abnahme-Zeile steht
    # NACH Feldtabelle und Kernzielen im Ziel-Karten-Block; die Grundlage ist trotzdem der ganze Block.
    zeilen = ['# BAUPLAN — Probe', '', '## Ziel-Karte', '', '| Feld | Inhalt |', '|---|---|', '| **Wer tut danach was anders** | Sets testen anders. |', '| **Prüftermin** | 2026-11-30 |', '| **Versuchsobjekt** | keins |', '| **Nicht-Ziele** | kein starrer Rahmen. |', '', '**Kernziele Z1–Z2** — im Wortlaut:', '', '- **Z1 Code-Hebel:** Selbstabschuss vermeiden.', '- **Z2 Grundlage:** bessere Grundlage.', '- Nicht-Ziel: kein neuer Rahmen.', '', '**Von Hans abgenommen am 2026-10-23** · „A“', '', '## Vision-Anker', '', 'Spaeter Text.', '']
    grundlage = kontra.treue_ersatzgrundlage(chr(10).join(zeilen))
    for erwartet in ("Wer tut danach was anders", "Prüftermin", "**Z1 Code-Hebel:**",
                     "**Z2 Grundlage:**", "Nicht-Ziel: kein neuer Rahmen"):
        assert erwartet in grundlage, erwartet
    assert "Vision-Anker" not in grundlage


def test_ersatzgrundlage_ziel_karte_fehlt_bricht_laut():
    with pytest.raises(kontra.KontraFehler, match="Ziel-Karte fehlt"):
        kontra.treue_ersatzgrundlage("# BAUPLAN — Probe\n\n## Vision-Anker\n\nText\n")


def test_ersatzgrundlage_nicht_abgenommen_bricht_laut():
    text = ZIEL_KARTE_OK.replace("**Von Hans abgenommen am 2026-11-29** — ", "Entwurf — ")
    with pytest.raises(kontra.KontraFehler, match="nicht von Hans abgenommen"):
        kontra.treue_ersatzgrundlage(text)


# ---------------------------------------------------------------- Gruppe 3 (Regression)

def test_bestands_konzept_plus_bauplan_bleibt_grundlage():
    konzept = (Path(f"{_REL_VORHABEN}/konzepte/KONZEPT_SYS-ALT-01.md"), "# KONZEPT — Alt\n\nText\n")
    bauplan = (Path(f"{_REL_VORHABEN}/bau-system/1/BAUPLAN_SYS-ALT-01.md"), ZIEL_KARTE_OK)
    # Reihenfolge der Eingabe darf nichts aendern.
    for dokumente in ((konzept, bauplan), (bauplan, konzept)):
        k, b = kontra.teile_treue_eingabe(dokumente)
        assert k == konzept
        assert b == bauplan


def test_bestands_konzept_mit_kopf_ohne_ordner_wird_erkannt():
    konzept = (Path("KONZEPT_X.md"), "# KONZEPT — X\n")
    bauplan = (Path("BAUPLAN_X.md"), ZIEL_KARTE_OK)
    assert kontra.teile_treue_eingabe([konzept, bauplan])[0] == konzept


# ---------------------------------------------------------------- Gruppe 4 (E6)

def test_versuchsobjekt_ohne_konzept_nimmt_hauptplan_als_traeger(tmp_path):
    haupt = _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01.md"))
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01_W1.md"))
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01_W4.md"))
    assert kontra.finde_versuchsobjekt_konzept("SYS-PROBE-01", None, tmp_path) == haupt.resolve()


def test_versuchsobjekt_konzept_geht_vor_hauptplan(tmp_path):
    konzept = _plan(tmp_path, pp.plan_pfad(1500, "probe", "KONZEPT_SYS-PROBE-01.md"), "# KONZEPT\n")
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01.md"))
    assert kontra.finde_versuchsobjekt_konzept("SYS-PROBE-01", None, tmp_path) == konzept.resolve()


def test_versuchsobjekt_nur_wellen_plaene_bricht_laut(tmp_path):
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01_W1.md"))
    with pytest.raises(kontra.KontraFehler, match="fehlt"):
        kontra.finde_versuchsobjekt_konzept("SYS-PROBE-01", None, tmp_path)


def test_versuchsobjekt_weder_konzept_noch_hauptplan_bricht_laut(tmp_path):
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-ANDERS-01.md"))
    with pytest.raises(kontra.KontraFehler, match="fehlt"):
        kontra.finde_versuchsobjekt_konzept("SYS-PROBE-01", None, tmp_path)


def test_versuchsobjekt_mehrere_hauptplaene_brechen_laut(tmp_path):
    _plan(tmp_path, pp.plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01.md"))
    _plan(tmp_path, pp.plan_pfad(1501, "zweit", "BAUPLAN_SYS-PROBE-01.md"))
    with pytest.raises(kontra.KontraFehler, match="Mehrdeutig"):
        kontra.finde_versuchsobjekt_konzept("SYS-PROBE-01", None, tmp_path)


def test_versuchsobjekt_keins_bleibt_none(tmp_path):
    assert kontra.finde_versuchsobjekt_konzept("keins", None, tmp_path) is None
