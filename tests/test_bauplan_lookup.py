"""BF5: echter Tabellenleser und schreibender Abhak-Konsument."""
import bauplan_lookup as bl


def test_fortschritt_endzustand_ist_nicht_erfuellt(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n"
                 "| Welle | Was | Status |\n|---|---|---|\n"
                 "| Gut (W1) | x | ✅ |\n| Negativ (W2) | x | ⭕ |\n"
                 "| Entscheidung (W3) | x | 🔶 |\n| ↳ H1 | x | ✅ |\n",
                 encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (1, 3, None)


def test_abhaken_exakte_klammer_id_mit_link_ohne_datum(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n"
                 "| Welle | Was | Status |\n|---|---|---|\n"
                 "| Name (W-X-10) | x | 📋 |\n"
                 "| Name (W-X-1, [Wellen-Bauplan](BAUPLAN_W.md)) | x | 🔶 |\n",
                 encoding="utf-8")
    result = bl.set_welle_marker_to_done(str(p), "W-X-1", "2026-10-05", dry_run=False)
    assert result["status"] == "set"
    text = p.read_text(encoding="utf-8")
    assert "2026-10-05" not in text
    assert "| Name (W-X-10) | x | 📋 |" in text
    assert "BAUPLAN_W.md)) | x | ✅ |" in text
    assert bl.zaehle_welle_fortschritt(str(p)) == (1, 2, None)


def test_historische_lesemarker_zaehlen_nur_in_y_ohne_normalisierung(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    text = ("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
            "| W1 | ✅ |\n| W2 | ❓ |\n| W3 | ➡️ |\n| W4 | ⭕ |\n"
            "| ↳ H1 | ✅ |\n")
    p.write_text(text, encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (1, 4, None)
    assert p.read_text(encoding="utf-8") == text
    assert "❓" not in bl.BAUPLAN_STATUS_MARKER and "➡" not in bl.BAUPLAN_STATUS_MARKER


def test_fortschritt_label_link_wird_linktext(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
                 "| Bauplan-Form (BF, [Wellen-Bauplan](BAUPLAN_X.md)) | 🔜 |\n",
                 encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (
        0, 1, "Bauplan-Form (BF, Wellen-Bauplan)")


def test_fortschritt_kennungs_link_wird_linktext(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
                 "| **[W-LANGSTACK-ZAEHLEN-1](BAUPLAN_W-LANGSTACK-ZAEHLEN-1.md)** | 🔜 |\n",
                 encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (0, 1, "W-LANGSTACK-ZAEHLEN-1")


def test_fortschritt_nackte_kennung_bleibt_unveraendert(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
                 "| W-LANGSTACK-ZAEHLEN-1 | 🔜 |\n", encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (0, 1, "W-LANGSTACK-ZAEHLEN-1")


def test_unbekannter_ist_marker_ueberspringt_nur_seine_zeile(tmp_path):
    p = tmp_path / "BAUPLAN_Test.md"
    text = ("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
            "| W1 | ✅ |\n| W2 | unbekannt |\n| W3 | 📋 |\n")
    p.write_text(text, encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (1, 2, None)
    assert p.read_text(encoding="utf-8") == text


def test_unterpunkt_zaehlt_weder_erledigt_noch_offen(tmp_path):
    """A3 (Hans 2026-10-26): eine `↳`-Zeile ist keine Etappe — weder ✅ noch offen.
    Nur die echte Zeile zählt (Belege: PILOTREIHE :16/:20, Produktions_Ordnung)."""
    p = tmp_path / "BAUPLAN_Test.md"
    p.write_text("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n"
                 "| Echte Welle (W1) | ✅ |\n"
                 "| ↳ Geparkter Unterpunkt | ⏸ Park · Auslöser: X · Review 2026-12-01 |\n"
                 "| ↳ Erledigter Unterpunkt | ✅ |\n",
                 encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(p)) == (1, 1, None)
