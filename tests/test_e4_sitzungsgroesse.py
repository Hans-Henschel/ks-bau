"""E4-Nachbesserung (#4809): Gerüst-Zeile „Passt in eine Sitzung“ und Docwacht-Hinweis R16.

Fängt: fehlende Größen-Zeile bleibt ungemeldet; Gerüst ohne Größen-Zeile; falsches Halten;
       Zuordnung Etappe -> Abschnitt (Kennung, nicht Anfangswort; Erwähnung zählt nicht).
Fängt nicht: ob die Größen-Schätzung inhaltlich stimmt (⚠ BAUCH); Tabellenzeilen ohne Kennung
             (Grenze, T-E4B-12).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import docwacht_bauplan_waechter as w  # noqa: E402
import gate_vorflug as gv  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402


class t:  # noqa: N801
    """Lokale Nachbildung der Bauplan-Bausteine aus test_docwacht_bauplan_waechter.py (Werte
    unveraendert; die Quelle ist eine schwere Testdatei mit Kindprozessen und darf hier nicht
    importiert werden)."""

    VORHABEN = _ort_wurzeln.REL_VORHABEN + "/bau-system/1500-t"
    HAUPT = "BAUPLAN_Probe.md"
    WELLE = "BAUPLAN_Probe_W1.md"
    LEGENDE = ("**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · "
               "🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht")
    KOPF_WELLE = ("**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · **Hauptplan:** [P](%s)"
                  % HAUPT)
    KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
            "**Zuletzt geändert:** 2026-10-13: Probe.\n\n"
            "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")
    TABELLE_KOPF = ("| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
                    "|---|---|---|---|\n")

    @staticmethod
    def schreibe(tmp_path, ordner, name, text):
        ziel = tmp_path / ordner
        ziel.mkdir(parents=True, exist_ok=True)
        datei = ziel / name
        datei.write_text(text, encoding="utf-8")
        return datei

    @staticmethod
    def befunde(datei):
        return w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))

ZEILE = "**Passt in eine Sitzung:** ja, drei Dateien"


def _plan(tmp_path, tabellenzeilen, abschnitte):
    """Wellen-Bauplan; Ebene B hat je (Überschrift, Text) einen Abschnitt `### <Überschrift>`."""
    text = ("# BAUPLAN — Probe · Welle\n\n" + t.KOPF_WELLE + "\n\n## Hans-Übersicht\n\n"
            "**Was die Welle tut:** Probe.\n\n" + t.TABELLE_KOPF + tabellenzeilen + "\n"
            + t.LEGENDE + "\n\n" + t.KURZ
            + "## Ziel-Karte\n\n**Verweis:** [Ziel-Karte im Hauptplan](%s#ziel-karte) · "
              "**Kernziele:** Z1 · **Versuchsobjekt:** keins\n\n" % t.HAUPT
            + "## Vision-Anker\n\n**Verweis:** [Vision-Anker im Hauptplan](%s#vision-anker) · "
              "Die Welle trägt den Zahlableselauftrag.\n\n" % t.HAUPT
            + "## EBENE B — Tech-Details\n\n"
            + "".join("### %s\n\n%s\n\n" % (k, g) for k, g in abschnitte))
    return t.schreibe(tmp_path, t.VORHABEN, t.WELLE, text)


def _r16(datei):
    return [b for b in t.befunde(datei) if b["regel"] == "R16"]


def _zeilen(*paare):
    return "".join("| %s | tut etwas | muss | %s |\n" % p for p in paare)


def test_e4b_1_fehlende_zeile_meldet_hinweis(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "📋"), ("E2", "🔜")),
                  [("E1 — Etappe", ZEILE), ("E2 — Etappe", "ohne Größenzeile")])
    liste = _r16(datei)
    assert len(liste) == 1 and liste[0]["art"] == "hinweis" and liste[0]["etappe"] == "E2", liste


def test_e4b_2_alle_zeilen_da_kein_hinweis(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "📋"), ("E2", "🔜"), ("E3", "🔶")),
                  [("E1 — Etappe", ZEILE), ("E2 — Etappe", ZEILE.lower()), ("E3: Etappe", ZEILE)])
    assert _r16(datei) == []


def test_e4b_3_hinweis_haelt_nie(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "📋")), [("E1 — Etappe", "leer")])
    liste = _r16(datei)  # nur R16: andere Fixture-Befunde dürfen das Urteil nicht färben
    assert liste
    assert "R16" not in w.HALT_FREIGABE
    erg = w.entscheide_weitergabe(liste, "neu", "abschluss", w.HALT_FREIGABE + ("R16",))
    assert erg["weiter"] is True and erg["haelt_an"] is False


@pytest.mark.parametrize("doc_typ", ["bauplan", "wellenbauplan"])
def test_e4b_4_geruest_enthaelt_zeile(doc_typ):
    text = gv._rendere_skelett(doc_typ, "Probe", "2026-12-18", "kopf",
                               hauptplan="HP.md", uebersicht="U.md", ticket="1")
    assert "**Passt in eine Sitzung:**" in text


def test_e4b_5_erledigte_und_park_etappen_loesen_nichts_aus(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "✅"), ("E2", "⏸ Park"), ("E3", "✅")), [])
    assert _r16(datei) == []


def test_e4b_6_zeile_erledigter_etappe_verdeckt_offene_nicht(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "✅"), ("E2", "📋")),
                  [("E1 — Etappe", ZEILE), ("E2 — Etappe", "ohne Größenzeile")])
    liste = _r16(datei)
    assert len(liste) == 1 and liste[0]["etappe"] == "E2", liste


def test_e4b_7_beschreibung_mit_wellen_bauplan_ohne_link_zaehlt_offen(tmp_path):
    datei = _plan(tmp_path, "| E1 | Wellen-Bauplan prüfen | muss | 📋 |\n",
                  [("E1 — Etappe", "ohne Größenzeile")])
    assert len(_r16(datei)) == 1


def test_e4b_8_gleiches_anfangswort_unterscheidet_die_klammer_kennung(tmp_path):
    zeilen = ("| Daten lesen (E1) | tut | muss | ✅ |\n"
              "| Daten schreiben (E2) | tut | muss | 📋 |\n")
    datei = _plan(tmp_path, zeilen, [("Daten lesen (E1)", ZEILE), ("Daten schreiben (E2)", "leer")])
    liste = _r16(datei)
    assert len(liste) == 1 and liste[0]["etappe"] == "E2", liste


def test_e4b_9_ueberschrift_mit_erwaehnung_deckt_andere_etappe_nicht(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E2", "📋"), ("E3", "📋")),
                  [("E2 — Etappe", "ohne Größenzeile"),
                   ("E3 — Link (in E2 aufgegangen)", ZEILE)])
    liste = _r16(datei)
    assert len(liste) == 1 and liste[0]["etappe"] == "E2", liste


def test_e4b_10_abgebrochene_etappe_kein_hinweis(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "⭕")), [])
    assert _r16(datei) == []


def test_e4b_11_zeile_mit_md_link_kein_hinweis(tmp_path):
    zeilen = "| E1 | [Wellen-Plan](BAUPLAN_X_E1.md) | muss | 📋 |\n"
    assert _r16(_plan(tmp_path, zeilen, [])) == []


def test_e4b_12_zeile_ohne_kennung_wird_nicht_geprueft(tmp_path):
    # Grenze: ohne Kennung (führend oder letzte Klammer) keine Zuordnung, daher kein Hinweis
    zeilen = "| Daten lesen | tut | muss | 📋 |\n"
    assert _r16(_plan(tmp_path, zeilen, [])) == []


def test_e4b_13_ueberschrift_ausserhalb_ebene_b_zaehlt_nicht(tmp_path):
    datei = _plan(tmp_path, _zeilen(("E1", "📋")), [("E1 — Etappe", "leer")])
    text = datei.read_text(encoding="utf-8").replace(
        "## EBENE B", "### E1 — Ebene A\n\n" + ZEILE + "\n\n## EBENE B")
    datei.write_text(text, encoding="utf-8")
    assert len(_r16(datei)) == 1


LEITUNG_NEU = (Path(__file__).resolve().parents[1] / "docs/vorhaben/bau-system/1839-sys-worker-01/"
               "BAUPLAN_SYS-WORKER-01_LEITUNG-NEU.md")


def test_e4b_14_echter_leitung_neu_plan_kein_hinweis():
    text = LEITUNG_NEU.read_text(encoding="utf-8")
    assert [b for b in w.pruefe_plan(text, str(LEITUNG_NEU)) if b["regel"] == "R16"] == []


def test_e4b_15_echter_plan_ohne_e4_zeile_genau_ein_hinweis_fuer_e4():
    text = LEITUNG_NEU.read_text(encoding="utf-8")
    start = text.index("#### E4 — Ticket-Größe beim Planen")
    zeile = text.index("**Passt in eine Sitzung:**", start)
    ende = text.index("\n", zeile)
    text = text[:zeile] + text[ende:]  # nur im Speicher
    liste = [b for b in w.pruefe_plan(text, str(LEITUNG_NEU)) if b["regel"] == "R16"]
    assert len(liste) == 1 and liste[0]["etappe"] == "E4", liste


# --- Runde 4: Gerüst-Etappenüberschrift und nur Wellen-Bauplan-Links ---------------------------

def _geruest_etappe(doc_typ, mit_zeile):
    """Etappen-Abschnitt aus dem echten Gerüst, Platzhalter konsistent ausgefüllt (Kennung E7)."""
    text = gv._rendere_skelett(doc_typ, "Probe", "2026-12-18", "kopf",
                               hauptplan="HP.md", uebersicht="U.md", ticket="1")
    teil = text[text.index("#### <Klartext-Name> (W-X-1)"):]
    teil = teil.replace("<Klartext-Name> (W-X-1)", "Daten lesen (E7)")
    if not mit_zeile:
        teil = "\n".join(z for z in teil.split("\n") if "Passt in eine Sitzung" not in z)
    return teil


@pytest.mark.parametrize("doc_typ", ["bauplan", "wellenbauplan"])
def test_e4b_16_geruest_etappe_wird_von_r16_erkannt(tmp_path, doc_typ):
    zeilen = "| Daten lesen (E7) | tut | muss | 📋 |\n"
    mit = _plan(tmp_path, zeilen, [])
    mit.write_text(mit.read_text(encoding="utf-8") + _geruest_etappe(doc_typ, True), encoding="utf-8")
    assert _r16(mit) == []
    ohne_ordner = tmp_path / "ohne"
    ohne_ordner.mkdir()
    ohne = _plan(ohne_ordner, zeilen, [])
    ohne.write_text(ohne.read_text(encoding="utf-8") + _geruest_etappe(doc_typ, False), encoding="utf-8")
    liste = _r16(ohne)
    assert len(liste) == 1 and liste[0]["etappe"] == "E7", liste


def test_e4b_17_regel_link_unterdrueckt_pruefung_nicht(tmp_path):
    zeilen = "| E1 | siehe [Regel](regeln/regel_x.md) | muss | 📋 |\n"
    datei = _plan(tmp_path, zeilen, [("E1 — Etappe", "ohne Größenzeile")])
    liste = _r16(datei)
    assert len(liste) == 1 and liste[0]["etappe"] == "E1", liste


def test_e4b_18_wellen_bauplan_link_unterdrueckt_pruefung(tmp_path):
    zeilen = "| E1 | [Plan](BAUPLAN_X_W1.md) | muss | 📋 |\n"
    assert _r16(_plan(tmp_path, zeilen, [])) == []


# --- Runde 5: Kopiergerüste der Vorlage tragen die Größenzeile unter Etappen-Überschrift -------

def _vorlage_bloecke():
    vorlage = Path(__file__).resolve().parents[1] / "regeln" / "vorlage_bauplan_header.md"
    teile = vorlage.read_text(encoding="utf-8").replace("\r\n", "\n").split("```markdown\n")[1:]
    return [t_.split("\n```")[0] for t_ in teile]


def test_e4b_19_vorlage_hat_zwei_kopiergeruest_bloecke_mit_ebene_b():
    bloecke = [b for b in _vorlage_bloecke() if "## EBENE B" in b]
    assert len(bloecke) == 2, len(bloecke)


@pytest.mark.parametrize("nr", [0, 1])
def test_e4b_20_vorlage_geruest_ohne_r16_hinweis(tmp_path, nr):
    block = [b for b in _vorlage_bloecke() if "## EBENE B" in b][nr]
    ebene_b = block[block.index("## EBENE B"):].split("\n", 1)[1]
    ebene_b = ebene_b.replace("<ja/nein, Grund; bei nein Teilung oder Begründung>", "ja, Probe")
    zeilen = "| <Klartext-Name> (W-X-1) | tut | muss | 🔜 |\n"
    datei = _plan(tmp_path, zeilen, [])
    datei.write_text(datei.read_text(encoding="utf-8") + ebene_b, encoding="utf-8")
    assert "Passt in eine Sitzung" in datei.read_text(encoding="utf-8")
    assert _r16(datei) == []
