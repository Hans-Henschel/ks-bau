#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Golden-Tests fuer scripts/brief_preflight.py (W-GH-2a, SYS-GATE-HARD-01 Phase 2).

Nagelt das Verhalten der Brief-Tore fest.

Stand W-SPERRABRISS-E5 + E5b (Hans 2026-10-23), W-ABBAU-3 und W-ABBAU-9: hart
sind #9 (Pflicht-Abschnitte) und Punkt 19 (abgenommene Beispiele). Punkt 18
(0e-IQ) laeuft noch mit, meldet ohne Sperrtafel aber nur „entfällt" und blockt
nie; die 0f-Leitfaden-Faelle, der Codex-Pfad-Check, #3 LOCKED-FILES und die
Lock-Verben sind geloescht.
NEU aus E5: Brief-Eruest-Tests mit der Pflicht-Teilmenge (vier Abschnitte →
Exit 0) — angepasst, weil #19 zurueck ist und dort ohne Beispiel-Block blockt.

Deckung:
  0e: ohne Sperrtafel immer exit 0 („entfällt") — auch bei offener Quittung in
      einer (nicht mehr gelesenen) Tafel.
  self-check: Pflicht-Abschnitte → exit 0 (#9 grün) · ohne LOCKED-FILES
      kein Block (#3 entfaellt, W-ABBAU-9) · ohne CWD-Konvention → exit 2 ·
      #13/#14 bedingt · guter Brief → exit 0.
  Punkt 19: gueltiger Auftrag → grün · fehlender/entfäellter Block ·
      Lesefehler → IO · CLI-Verbraucherweg · Lese-Lauf (Funktion)?

Lauffaehig ohne pytest:  python3 tests/test_brief_preflight.py
Temp-PROT-Fixtures (KEIN Touch des echten Hauptordners) —
--main-root/Override auf den Temp-Root. Respektiert KS_TEST_TMP."""

import json
import os
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import brief_preflight as bp  # noqa: E402
import pytest  # noqa: E402

pytestmark = [
    pytest.mark.usefixtures("temp_aufgeraeumt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Der CLI-Verbraucherweg von Punkt 19 laeuft als echter Kindprozess (subprocess.run auf brief_preflight.py) gegen Temp-Lock- und PROT-Fixtures; ein In-Prozess-Aufruf prueft Exit-Code und Aufrufweg nicht",
        zustaendig="SYS-GATE-HARD-01",
    ),
]

# utils-Modul fuer die _read_locks-Override-Semantik (Fixture-Root).
import utils as utils_mod  # noqa: E402

# --- Fixture-Helfer --------------------------------------------------------

def _tmp_root():
    root = tempfile.mkdtemp(prefix="brief_pf_", dir=os.environ.get("KS_TEST_TMP") or None)
    os.makedirs(os.path.join(root, "plan", "protokolle"), exist_ok=True)
    os.makedirs(os.path.join(root, "_runtime", "temp_reports"), exist_ok=True)
    return root.replace("\\", "/")


def _entry(welle_id="W-T-1", set_id="ticket-9004", pending=0,
           required_guides=("beispiel-leitfaden",), skip_reason=None,
           klasse=2, with_required_key=True):
    e = {"welle_id": welle_id, "chat_id": set_id, "klasse": klasse,
         "pending_idee_quittung": pending}
    if with_required_key:
        e["required_guides"] = list(required_guides) if required_guides is not None else []
        e["guide_skip_reason"] = skip_reason
    return e


def _write_prot(root, set_id, body):
    p = f"{root}/plan/protokolle/PROT_2026-06-19_{set_id}.md"
    with open(p, "w", encoding="utf-8") as f:
        f.write(body)
    return p


def _iq(root, welle_id, set_id, override=""):
    """check_ideen_quittung mit Fixture-Root als sowohl repo_root (PROT) als auch
    main_root. So fasst der Test nie den echten Hauptordner an."""
    return bp.check_ideen_quittung(welle_id, set_id, root, root,
                                   utils_mod, None, override)


# ===========================================================================
# 0e — IDEEN-Quittungs-Schranke
# ===========================================================================

def test_0e_pending_zero_noop():
    """W-ABBAU-3 (E6): ohne Sperrtafel kein `pending_idee_quittung` — die
    Schranke antwortet mit Exit 0 und „entfällt, keine Sperrtafel", auch bei
    einem Claim-Eintrag mit offener Quittung in der (nicht mehr gelesenen) Tafel."""
    root = _tmp_root()
    rc, msg = _iq(root, "W-T-1", "ticket-9004")
    assert rc == 0 and "entfällt, keine Sperrtafel" in msg, msg


# ===========================================================================
# Bauteil 1 — memory-lookup (SYS-SKILL-SKRIPT-01 W5b-1a)
# ===========================================================================

import regeln_index as ri  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


def _write_ml_table(root, name, obj):
    p = f"{root}/{name}"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return p


def test_memory_lookup_real_table_immer_and_match():
    """Echte scripts/regeln_lookup.json + echte regeln/: skill-Touch trifft +
    die 3 Immer-Memories sind immer dabei, alle Ziele existieren → exit 0."""
    rc, text = bp.memory_lookup("skill", ri)
    assert rc == 0, text
    assert "feedback_skill_edit_braucht_explizite_anweisung.md" in text
    for immer in ("feedback_bugfixes_immer_delegieren.md",
                  "feedback_keine_pflaster_niemals_still.md",
                  "feedback_fallback_philosophie.md"):
        assert immer in text, immer


def test_memory_lookup_empty_touches_only_immer():
    """Leere Touch-Eingabe: nur die 3 Immer-Memories, exit 0 (kein Dead-Green)."""
    rc, text = bp.memory_lookup("", ri)
    assert rc == 0, text
    assert "3 Immer-Memory(s)" in text


def test_memory_lookup_dead_green_exit1():
    """Totes Ziel (Datei existiert nicht im Regel-Ordner) → Dead-Green, exit 1."""
    root = _tmp_root()
    tab = _write_ml_table(root, "dead.json", {"brief_memory_situationen": [
        {"touch": "x", "immer": True, "ziele": ["gibt_es_nicht_xyz.md"], "bullet": "b"}]})
    empty = f"{root}/leer_regeln"
    os.makedirs(empty, exist_ok=True)
    rc, text = bp.memory_lookup("", ri, tabelle=tab, regeln_root=empty)
    assert rc == 1 and "DEAD-GREEN" in text, text


def test_memory_lookup_empty_table_exit2():
    """Leerer/entkernter Schluessel → kaputte Tabelle, exit 2 (nicht falsch-grün)."""
    root = _tmp_root()
    tab = _write_ml_table(root, "empty.json", {"brief_memory_situationen": []})
    rc, text = bp.memory_lookup("", ri, tabelle=tab)
    assert rc == 2, text


def test_memory_lookup_io_exit3():
    """Tabelle fehlt → IO, exit 3."""
    rc, text = bp.memory_lookup("", ri, tabelle="/nicht/vorhanden/xyz.json")
    assert rc == 3, text


def test_memory_lookup_toplevel_array_exit2():
    """Fix ②: valides JSON, das aber ein Array `[]` ist (kein Objekt) → exit 2,
    KEIN AttributeError-Crash am folgenden .get()."""
    root = _tmp_root()
    tab = _write_ml_table(root, "arr.json", [])
    rc, text = bp.memory_lookup("", ri, tabelle=tab)
    assert rc == 2, text


def test_lookup_check_catches_unmatched_dead_brief_memory_target():
    """Fix ①: der Voll-Scan von `lookup --check` fängt ein totes Ziel auch in
    einem NIE per --touches gematchten brief_memory-Eintrag (Exit 1)."""
    root = _tmp_root()
    regeln = f"{root}/regeln"
    os.makedirs(regeln, exist_ok=True)
    with open(f"{regeln}/vorhanden.md", "w", encoding="utf-8") as f:
        f.write("---\nname: x\ndescription: y\n---\nok\n")
    tab = f"{root}/tab.json"
    with open(tab, "w", encoding="utf-8") as f:
        json.dump({
            "situationen": [{"situation": "S", "ziele": ["vorhanden.md"]}],
            "brief_memory_situationen": [
                {"touch": "nie-gematcht", "match": ["zzz-kein-treffer"],
                 "ziele": ["totes_ziel_qwe.md"], "bullet": "b"}],
        }, f, ensure_ascii=False)
    code = ri.main(["lookup", "--check", "--tabelle", tab, "--regeln-root", regeln])
    assert code == ri.EX_BEFUND, code


def test_memory_lookup_match_entry_needs_match_list():
    """Form-Riegel: ein Nicht-Immer-Eintrag ohne match-Liste ist kaputt → exit 2."""
    root = _tmp_root()
    tab = _write_ml_table(root, "nomatch.json", {"brief_memory_situationen": [
        {"touch": "x", "ziele": ["feedback_skill_edit_braucht_explizite_anweisung.md"], "bullet": "b"}]})
    rc, text = bp.memory_lookup("persona", ri, tabelle=tab)
    assert rc == 2, text


# ===========================================================================
# Bauteil 2 — brief-skelett
# ===========================================================================

def test_brief_skelett_eight_sections():
    rc, text = bp.brief_skelett("3", domain="ks-dna-system", welle_id="W5b-1a")
    assert rc == 0
    for h in bp.BRIEF_SKELETT_HEADERS:
        assert f"## {h}" in text, h
    # Klasse/Domain/Welle in der Kommentar-Kopfzeile, keine Datei geschrieben.
    assert "Klasse 3" in text and "ks-dna-system" in text and "W5b-1a" in text


# ===========================================================================
# Bauteil 3 — self-check
# ===========================================================================

_GOOD_BRIEF = (
    bp.PI_HELFER_STARTSATZ + "\n\n"
    "Rechnerlast/Zeit: entfällt, weil Form-Fixture ohne Rechenlauf\n"
    "Testliste: entfällt, weil Form-Fixture\n"
    "Testgrenzen: entfällt, weil kein Bau\n"
    "## Auftrag\nX\n\n## CWD-Konvention\nY\n\n## Kontext\nZ\n\n"
    "## Was du tun sollst\nSchritte\n\n## Harte Regeln\nRegeln\n\n"
    "## Verifikation während des Baus\nChecks\n\n## Bericht-Format\n"
    "Nicht belegt: keine\n"
    "Nächstliegender vorhandener Test: entfällt, weil keine neuen Tests\n"
    "Manifest gelesen ✓\nPflicht-Reminder gelesen ✓\n"
    "Befunds-Klassifikation: ✅ Konzept-konform / ⚠ Konzept-Drift / ❓ Konzept-Lücke / 🚫 Code-Fach\n"
    "Bericht-Hygiene: Auditor max 50 Z. / Persona max 200 Z. / Code max 150 Z.\n"
    "## Disziplin-Punkt-Anwendung (Punkt 3+5+8+9)\nangewendet\n"
    "## I-PC-Drift-Eskalation (Pflicht — auch 🟢)\nmelden\n"
    "Beispiele: entfällt, weil Muster-Brief ohne Plan-Papier\n"
    "Memories: feedback_keine_pflaster_niemals_still.md, feedback_fallback_philosophie.md\n"
    "- Leitfaden gelesen: beispiel-leitfaden ✓ (Z. 1: Beispielpunkt)\n")


def _self_check(root, brief, welle_id="W-SC-1", set_id="ticket-9004", override="",
                lese_lauf=False):
    return bp.self_check(brief, welle_id, set_id, root, root, utils_mod, None, override,
                         lese_lauf=lese_lauf)


def _form_check(root, brief):
    """W-ABBAU-3 (E6): ohne Sperrtafel gibt es keinen Claim-Eintrag; der Temp-
    Ordner ist kein Ticket-Ordner. Die Form-Haekchen (#3/#9/#14, Urteile)
    laufen darum als Lese-Lauf (#19 bedingt) — #19 hat eigene Tests unten."""
    return _self_check(root, brief, lese_lauf=True)


def test_self_check_good_brief_exit0_with_urteil():
    root = _tmp_root()
    rc, rows = _form_check(root, _GOOD_BRIEF)
    assert rc == 0, [r for r in rows if r[1].startswith("🔴")]
    markers = [m for _n, m, _na, _t in rows]
    # Urteils-Haekchen bleiben ⟳ (weder grün noch rot), blocken nicht.
    assert bp._SC_URTEIL in markers
    # 6 reine Urteils-Haekchen (#1 #5 #6 #7 #12 #15).
    assert markers.count(bp._SC_URTEIL) == 6


def test_self_check_missing_sections_block_exit2():
    root = _tmp_root()
    rc, rows = _form_check(root, "## Auftrag\nnur teilweise\n")
    assert rc == 2, rc
    assert any(m == bp._SC_BLOCK for _n, m, _na, _t in rows)


def test_self_check_set_modus_from_active_wellen_not_fixed_count():
    """W-ABBAU-3 (E6): der Set-Modus kam aus `active_wellen` der Sperrtafel;
    ohne sie meldet #14 „entfällt" (grün, kein Block) — auch wenn die (nicht
    mehr gelesene) Tafel Eintraege traegt und der Brief keinen I-PC-Block hat."""
    root = _tmp_root()
    brief = _GOOD_BRIEF.replace("## I-PC-Drift-Eskalation (Pflicht — auch 🟢)\nmelden\n", "")
    rc, rows = _form_check(root, brief)
    r14 = next(r for r in rows if r[0] == 14)
    assert r14[1] == bp._SC_GREEN and "entfällt, keine Sperrtafel" in r14[3], r14
    assert rc == 0, [r for r in rows if r[1].startswith("🔴")]


# ===========================================================================
# Bauteil 4 — cross-grep (SYS-SKILL-SKRIPT-01 W5b-1b)
# ===========================================================================

def _mk_cross_grep_tree(root):
    """Legt einen Mini-Baum mit Aufrufern in .py + prompts/ + einem
    _runtime/temp_reports-Dump (der ausgeschlossen bleiben muss) an."""
    with open(f"{root}/caller.py", "w", encoding="utf-8") as f:
        f.write("y = save_to_slot(2)\n# save_to_slot Kommentar\n")
    os.makedirs(f"{root}/prompts", exist_ok=True)
    with open(f"{root}/prompts/regie.md", "w", encoding="utf-8") as f:
        f.write("Persona nutzt save_to_slot.\n")
    with open(f"{root}/_runtime/temp_reports/dump.py", "w", encoding="utf-8") as f:
        f.write("save_to_slot()  # DARF NICHT gefunden werden\n")


def test_cross_grep_hits_py_and_prompts_exit0():
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    rc, text = bp.cross_grep(root, ["save_to_slot"])
    assert rc == 0, text
    assert "caller.py" in text and "prompts/regie.md" in text
    # Urteils-Spalte bleibt ⟳, kein still-grünes Pflichtfeld-Urteil.
    assert "⟳ ROUTER-URTEIL" in text


def test_cross_grep_excludes_temp_reports():
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    rc, text = bp.cross_grep(root, ["save_to_slot"])
    assert rc == 0
    assert "_runtime/temp_reports/dump.py" not in text


def test_cross_grep_zero_hits_is_valid_exit0():
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    rc, text = bp.cross_grep(root, ["gibt_es_definitiv_nicht_xyz"])
    assert rc == 0 and "keine Aufrufer gefunden" in text, text


def test_cross_grep_multiple_tool_names():
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    with open(f"{root}/zweit.py", "w", encoding="utf-8") as f:
        f.write("load_dna()\n")
    rc, text = bp.cross_grep(root, ["save_to_slot", "load_dna"])
    assert rc == 0
    assert "### Tool: save_to_slot" in text and "### Tool: load_dna" in text
    assert "zweit.py" in text


def test_cross_grep_nonexistent_root_is_kein_root_exit2():
    """Defekt A (Gegencheck R2): nicht existierender --repo-root ist 'kein
    Repo-Root' → exit 2, konsistent mit mockup-check (nicht mehr exit 3)."""
    root = _tmp_root()
    rc, text = bp.cross_grep(f"{root}/existiert_nicht", ["x"])
    assert rc == 2 and "kein Repo-Root" in text, text


def test_cross_grep_excludes_dot_out_directory():
    """Defekt B (Gegencheck R2): eine Datei unter <root>/x.out/ darf NICHT im
    Ergebnis erscheinen — `.out` gilt als Verzeichnis-Ausschluss, nicht nur als
    Dateinamen-Suffix."""
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    os.makedirs(f"{root}/x.out", exist_ok=True)
    with open(f"{root}/x.out/caller.py", "w", encoding="utf-8") as f:
        f.write("save_to_slot()  # in .out-Dir\n")
    rc, text = bp.cross_grep(root, ["save_to_slot"])
    assert rc == 0
    assert "x.out/caller.py" not in text, text
    # Gegenprobe: der echte .py-Treffer ausserhalb bleibt.
    assert "caller.py" in text


def test_cross_grep_skips_non_utf8_file_but_scans_rest():
    root = _tmp_root()
    _mk_cross_grep_tree(root)
    # Nicht-UTF-8-Datei: wird uebersprungen (gemeldet), sprengt den Scan nicht.
    with open(f"{root}/binaer.py", "wb") as f:
        f.write(b"\xff\xfe save_to_slot \x00\x81")
    rc, text = bp.cross_grep(root, ["save_to_slot"])
    assert rc == 0
    # Der echte .py-Treffer ist weiterhin da.
    assert "caller.py" in text


# ===========================================================================
# Bauteil 5 — mockup-check (MELDEND)
# ===========================================================================

def test_mockup_check_found_exit0():
    root = _tmp_root()
    os.makedirs(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups", exist_ok=True)
    with open(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups/W-T-1_shoot.md", "w", encoding="utf-8") as f:
        f.write("mockup\n")
    rc, text = bp.mockup_check(root, "W-T-1", None)
    assert rc == 0 and "FOUND" in text and "W-T-1_shoot.md" in text, text


def test_mockup_check_none_exit0_never_blocks():
    root = _tmp_root()
    os.makedirs(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups", exist_ok=True)
    with open(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups/fremd.md", "w", encoding="utf-8") as f:
        f.write("mockup\n")
    rc, text = bp.mockup_check(root, "W-GIBTSNICHT", None)
    assert rc == 0 and "NONE" in text, text


def test_mockup_check_no_dir_is_none_exit0():
    root = _tmp_root()
    rc, text = bp.mockup_check(root, "W-T-1", None)
    assert rc == 0 and "NONE" in text, text


def test_mockup_check_nonexistent_root_is_kein_root_exit2():
    """Fix ②: ein nicht existierender --repo-root darf NICHT still als NONE/exit 0
    durchrutschen (P0 stiller Fallback) — er ist 'kein Repo-Root' → exit 2."""
    root = _tmp_root()
    rc, text = bp.mockup_check(f"{root}/gibt_es_nicht", "W-T-1", None)
    assert rc == 2 and "kein Repo-Root" in text, text


def test_mockup_check_existing_root_no_mockup_stays_exit0():
    """Gegenprobe zu Fix ②: existierende Wurzel ohne Mockup bleibt NONE/exit 0."""
    root = _tmp_root()  # existiert, aber kein mockups/-Ordner
    rc, text = bp.mockup_check(root, "W-T-1", None)
    assert rc == 0 and "NONE" in text, text


def test_mockup_check_initiative_slug_filter():
    root = _tmp_root()
    os.makedirs(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups", exist_ok=True)
    with open(f"{root}/{_REL_VORHABEN}/bau-system/1500-t/mockups/sys-skill-skript_ui.md", "w",
              encoding="utf-8") as f:
        f.write("mockup\n")
    rc, text = bp.mockup_check(root, "W-KEIN-MATCH", "sys-skill-skript")
    assert rc == 0 and "FOUND" in text and "sys-skill-skript_ui.md" in text, text


# ===========================================================================
# Brief-Geruest + Pflicht-Teilmenge (E5; E5b-Anpassung an Wortlaut vor e6d5ec1eb)
# ===========================================================================

def test_brief_skelett_traegt_beispiel_block_und_satz():
    """Das Geruest selbst bleibt unveraendert (SYS-SPERRABRISS-01/E5 kuerzt nur
    den Self-Check): Beispiel-Block „### Beispiele (schreibgeschützt)" samt
    Satz „nicht ändern; nicht erfüllbar → abbrechen und melden"."""
    rc, text = bp.brief_skelett("3", welle_id="W5b-1a")
    assert rc == 0
    assert "### Beispiele (schreibgeschützt)" in text
    assert "nicht ändern; nicht erfüllbar → abbrechen und melden" in text
    assert len(bp.BRIEF_SKELETT_HEADERS) == 7, len(bp.BRIEF_SKELETT_HEADERS)
    assert bp.BRIEF_PFLICHT_SEKTIONEN == (
        "CWD-Konvention", "Harte Regeln", "Bericht-Format")


# Die drei Pflicht-Abschnitte (#9): CWD-Konvention, Harte Regeln und
# Bericht-Format. LOCKED-FILES (#3) entfaellt seit W-ABBAU-9 (#941).
# Bewusst OHNE Immer-Memory-Namen, ohne „max N Z." und ohne Disziplin-Sektion — die prueft der Self-Check nicht mehr.
# E5b-Anpassung: die Beispiel-Ausnahme-Zeile kam hinzu — #19 (zurueckgeholt)
# blockt ohne Beispiel-Block UND ohne Ausnahme-Zeile mit Grund.
_GOOD_E5_BRIEF = (
    bp.PI_HELFER_STARTSATZ + "\n\n"
    "Rechnerlast/Zeit: entfällt, weil Form-Fixture ohne Rechenlauf\n"
    "Testliste: entfällt, weil Form-Fixture\n"
    "Testgrenzen: entfällt, weil kein Bau\n"
    "## CWD-Konvention\nCWD = der Welle-Worktree, im Bericht bestaetigt.\n\n"
    "## Harte Regeln\nSchreibrechte nur auf die genannten Dateien.\n\n"
    "## Bericht-Format\nBericht zuerst in die Datei, dann kurz antworten.\n\n"
    "Nicht belegt: keine\n"
    "Nächstliegender vorhandener Test: entfällt, weil keine neuen Tests\n"
    "Beispiele: entfällt, weil Muster-Brief ohne Plan-Papier\n"
)


def _row_marker(rows, nr):
    return next(m for n, m, _na, _t in rows if n == nr)


def test_skelett_startsatz_aus_adapter():
    import cli_adapter
    rc, text = bp.brief_skelett("2")
    assert rc == 0
    assert bp.PI_HELFER_STARTSATZ is cli_adapter.PI_HELFER_STARTSATZ
    assert text.splitlines()[0] == cli_adapter.PI_HELFER_STARTSATZ
    assert text.startswith(cli_adapter.PI_HELFER_STARTSATZ + "\n\n<!-- ks-brief-build")


def test_self_check_startsatz_fehlt_laut_bedingt_exit0():
    root = _tmp_root()
    for brief, expected in (
        (_GOOD_E5_BRIEF, bp._SC_GREEN),
        (_GOOD_E5_BRIEF.replace(bp.PI_HELFER_STARTSATZ, ""), bp._SC_BEDINGT),
        (_GOOD_E5_BRIEF.replace("Gedaechtnis", "Gedächtnis"), bp._SC_BEDINGT),
    ):
        rc, rows = _form_check(root, brief)
        row = next(r for r in rows if r[0] == 21)
        assert row[1] == expected
        assert "cli_adapter.PI_HELFER_STARTSATZ" in row[3]
        assert rc == 0
        if expected == bp._SC_BEDINGT:
            assert row[3] == (
                "Wegweiser-Satz fehlt im Brief (Quelle cli_adapter.PI_HELFER_STARTSATZ); "
                "brief-skelett setzt ihn selbst")
            assert row[1] == "⟳ BEDINGT"


def test_skelett_dateien_block_roundtrip():
    from pruef_stufe import block_pfade
    rc, text = bp.brief_skelett("3", touches="a.py\nb/c.py")
    assert rc == 0
    assert text.count("<!-- reno:dateien -->") == 1
    assert block_pfade(text) == ["a.py", "b/c.py"]
    assert [z[3:].split(" (")[0] for z in text.splitlines() if z.startswith("## ")] == list(bp.BRIEF_SKELETT_HEADERS)


def test_skelett_ohne_touches_platzhalter():
    from pruef_stufe import block_pfade
    _, text = bp.brief_skelett("3")
    assert "<!-- reno:dateien -->\n[Pfade, eine je Zeile]\n<!-- /reno:dateien -->" in text
    assert block_pfade(text) == []


def test_skelett_modul_touches_cli_und_env(monkeypatch, capsys):
    from pruef_stufe import block_pfade
    # Dieselbe Freitext-Eingabe wie memory-lookup, auch nackte Modulnamen.
    for per_env in (False, True):
        touches = "scripts, tests/ a.py\nb/c.py"
        args = ["brief-skelett", "--klasse", "3"]
        if per_env:
            monkeypatch.setenv("TOUCHES", touches)
        else:
            args += ["--touches", touches]
        monkeypatch.setattr(sys, "argv", ["brief_preflight.py", *args])
        assert bp.main() == 0
        text = capsys.readouterr().out
        assert block_pfade(text) == ["scripts/", "tests/", "a.py", "b/c.py"]
        _, rows = _form_check(_tmp_root(), text)
        assert next(r for r in rows if r[0] == 23)[1] == bp._SC_GREEN


def test_self_check_punkt22_nur_bedingt():
    root = _tmp_root()
    for inhalt in (None, "", "[Pfade, eine je Zeile]", "- a.py"):
        block = "" if inhalt is None else "\n<!-- reno:dateien -->\n" + inhalt + "\n<!-- /reno:dateien -->"
        rc, rows = _form_check(root, _GOOD_E5_BRIEF + block)
        row = next(r for r in rows if r[0] == 23)
        assert rc == 0
        assert row[1] == (bp._SC_GREEN if inhalt == "- a.py" else bp._SC_BEDINGT)
        if inhalt != "- a.py":
            assert row[3] == "Brief ohne Berührte Dateien: Messung E1 wird Leerfall"


def test_skelett_regel_pfad_loest_vorflug_aus(tmp_path, monkeypatch):
    import argparse
    import graph_starter as gs
    _, text = bp.brief_skelett("3", touches="regeln/beispiel.md")
    brief = tmp_path / "brief.md"
    brief.write_text(text, encoding="utf-8")
    monkeypatch.setattr(gs, "_plan_doc_liste", lambda args: [])
    args = argparse.Namespace(fortsetzen=None, build_task_file=str(brief),
                              steuer_profil="normal")
    fehler = gs._vorflug_regel_draft(args, None)
    assert fehler is not None and "vor_bau" in fehler


def test_self_check_drei_pflicht_abschnitte_ohne_immer_memories_exit0():
    """Brief ohne Immer-Memory-Namen, ohne „max N Z." und ohne Disziplin-
    Sektion, aber mit den drei Pflicht-Abschnitten → exit 0, #9 grün; #3
    (LOCKED-FILES) gibt es nicht mehr (W-ABBAU-9)."""
    root = _tmp_root()
    for weg in ("feedback_keine_pflaster_niemals_still",
                "feedback_fallback_philosophie", "max ", "Disziplin-Punkt"):
        assert weg not in _GOOD_E5_BRIEF, weg
    rc, rows = _form_check(root, _GOOD_E5_BRIEF)
    assert rc == 0, [r for r in rows if r[1].startswith("🔴")]
    assert all(n != 3 for n, _m, _na, _t in rows), rows
    assert _row_marker(rows, 9) == bp._SC_GREEN, rows


def test_self_check_ohne_locked_files_kein_block():
    """W-ABBAU-9 (#941, Abnahme A2): ein Brief ohne Sperrtafel-Abschnitt
    ist kein Formfehler mehr — kein Punkt #3, kein Block."""
    root = _tmp_root()
    assert "LOCKED-FILES" not in _GOOD_E5_BRIEF
    rc, rows = _form_check(root, _GOOD_E5_BRIEF)
    assert all(n != 3 for n, _m, _na, _t in rows), rows
    assert rc == 0, [r for r in rows if r[1].startswith("🔴")]


def test_skelett_ohne_locked_files():
    """W-ABBAU-9 (#941): das Geruest traegt keinen Sperrtafel-Abschnitt."""
    rc, text = bp.brief_skelett("2")
    assert rc == 0
    assert "LOCKED-FILES" not in text and "LOCKED-FILES" not in bp.BRIEF_SKELETT_HEADERS


def test_lock_verben_entfernt():
    """W-ABBAU-9 (#941): snapshot-lock, lock-refresh, check-ideen-quittung
    sind keine Verben mehr (argparse: ungueltige Wahl, exit 2)."""
    for verb in ("snapshot-lock", "lock-refresh", "check-ideen-quittung"):
        p = subprocess.run(
            [sys.executable, os.path.join(_REPO, "scripts", "brief_preflight.py"), verb],
            capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        assert p.returncode == 2 and "invalid choice" in p.stderr, (verb, p.stderr)
    assert not hasattr(bp, "write_snapshot") and not hasattr(bp, "lock_refresh")


def test_self_check_ohne_cwd_konvention_exit2():
    root = _tmp_root()
    brief = _GOOD_E5_BRIEF.replace(
        "## CWD-Konvention\nCWD = der Welle-Worktree, im Bericht bestaetigt.\n\n", "")
    rc, rows = _form_check(root, brief)
    r9 = next(r for r in rows if r[0] == 9)
    assert r9[1] == bp._SC_BLOCK and "CWD-Konvention" in r9[3], r9
    assert rc == 2, rc


# ===========================================================================
# SYS-ZIELFADEN-01 W3-1 — Lese-Funktion fuer abgenommene Beispiele
# (gate_vorflug.beispiel_bloecke: Block finden + Pruefziffern rechnen)
# ===========================================================================
import hashlib  # noqa: E402
import gate_vorflug as gv  # noqa: E402


def _beispiel_ziffer_hand(text):
    """Unabhaengige Nachrechnung mit hashlib — stellt mindestens eine von Hand
    gerechnete Ziffer gegen die Funktion (kein Selbstvergleich)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(z.rstrip() for z in text.split("\n"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _beispiel_tmp():
    return tempfile.mkdtemp(
        prefix="beispiele_", dir=os.environ.get("KS_TEST_TMP") or None)


def _beispiel_block_ueberschrift(beispiele, test_zeilen=None, abnahme=None):
    """Text mit EINEM `### Beispiele zur Abnahme`-Block (Ueberschrift-Form)."""
    zeilen = ["### Beispiele zur Abnahme", ""] + list(beispiele)
    if test_zeilen:
        zeilen += list(test_zeilen)
    if abnahme is not None:
        zeilen.append(abnahme)
    zeilen += ["", "### Naechster Abschnitt"]
    return "\n".join(zeilen) + "\n"


def _beispiel_block_feld(beispiele, test_zeilen=None, abnahme=None):
    """Text mit EINEM Fett-Feld-Block; das folgende Fett-Feld beendet ihn."""
    zeilen = ["**Beispiele zur Abnahme:**"] + list(beispiele)
    if test_zeilen:
        zeilen += list(test_zeilen)
    if abnahme is not None:
        zeilen.append(abnahme)
    zeilen += ["", "**Woran man im Alltag sieht, dass es laeuft:** egal"]
    return "\n".join(zeilen) + "\n"


def _beispiel_test_datei(root, relpfad, inhalt):
    voll = os.path.join(root, relpfad)
    os.makedirs(os.path.dirname(voll), exist_ok=True)
    with open(voll, "w", encoding="utf-8", newline="") as fh:
        fh.write(inhalt)
    return relpfad


def test_beispiel_block_ohne_abnahme_ist_entwurf():
    beispiele = [
        "1. **Gegeben** Apfel, **wenn** Birne, **dann** C.",
        "2. **Gegeben** D, **wenn** E, **dann** F.",
    ]
    bloecke = gv.beispiel_bloecke(
        _beispiel_block_ueberschrift(beispiele), _beispiel_tmp())
    assert len(bloecke) == 1, f"{len(bloecke)} Bloecke"
    assert bloecke[0]["beispiele"] == beispiele
    assert bloecke[0]["abnahme"] is None, "ohne Abnahme-Zeile muss Entwurf sein"


def test_beispiel_block_passende_ziffer_hand_gerechnet():
    root = _beispiel_tmp()
    inhalt = "# Beispiel-Test\n\ndef test_x():\n    assert True\n"
    relpfad = _beispiel_test_datei(root, "tests/test_beispiel_w.py", inhalt)
    test_ziffer = _beispiel_ziffer_hand(inhalt)
    beispiele = [
        "1. **Gegeben** Apfel, **wenn** Birne, **dann** C.",
        "2. **Gegeben** D, **wenn** E, **dann** F.",
    ]
    test_zeile = ("**Test:** %s · Prüfziffer %s" % (relpfad, test_ziffer))
    abn_ziffer = _beispiel_ziffer_hand(
        "\n".join(beispiele + [test_zeile, test_ziffer]))
    text = _beispiel_block_ueberschrift(
        beispiele, [test_zeile],
        '**Abnahme:** Hans 2026-10-07 · „Wortlaut" · Prüfziffer ' + abn_ziffer)
    b = gv.beispiel_bloecke(text, root)[0]
    assert b["test_zeilen"][0]["gerechnet"] == test_ziffer
    assert b["test_zeilen"][0]["abweichung"] is None, b["test_zeilen"][0]
    assert b["abnahme_ziffer"] == abn_ziffer, "Funktion != Hand-Rechnung"
    assert b["abnahme"]["abweichung"] is None, b["abnahme"]


def test_beispiel_block_wort_geaendert_ziffer_passt_nicht():
    beispiele_alt = [
        "1. **Gegeben** Apfel, **wenn** Birne, **dann** C.",
        "2. **Gegeben** D, **wenn** E, **dann** F.",
    ]
    abn_alt = _beispiel_ziffer_hand("\n".join(beispiele_alt))
    beispiele_neu = [
        "1. **Gegeben** Kirsche, **wenn** Birne, **dann** C.",
        "2. **Gegeben** D, **wenn** E, **dann** F.",
    ]
    text = _beispiel_block_ueberschrift(
        beispiele_neu, None,
        '**Abnahme:** Hans 2026-10-07 · „Wortlaut" · Prüfziffer ' + abn_alt)
    b = gv.beispiel_bloecke(text, _beispiel_tmp())[0]
    assert b["abnahme_ziffer"] != abn_alt
    assert b["abnahme"]["abweichung"] is not None
    assert "stimmt nicht" in b["abnahme"]["abweichung"]


def test_beispiel_zeilenenden_und_leerraum_aendern_ziffer_nicht():
    beispiele = [
        "1. **Gegeben** Apfel, **wenn** Birne, **dann** C.",
        "2. **Gegeben** D, **wenn** E, **dann** F.",
    ]
    text_lf = _beispiel_block_ueberschrift(beispiele)
    text_crlf = text_lf.replace("\n", "  \r\n")
    z_lf = gv.beispiel_bloecke(text_lf, _beispiel_tmp())[0]["abnahme_ziffer"]
    z_crlf = gv.beispiel_bloecke(text_crlf, _beispiel_tmp())[0]["abnahme_ziffer"]
    assert z_lf == z_crlf, "Zeilenende/Leerraum am Zeilenende darf nicht zaehlen"


def test_beispiel_test_zeile_mit_datei_feld_form():
    root = _beispiel_tmp()
    inhalt = "# noch ein Beispiel-Test\n"
    relpfad = _beispiel_test_datei(root, "tests/test_beispiel_f.py", inhalt)
    ziffer = _beispiel_ziffer_hand(inhalt)
    text = _beispiel_block_feld(
        ["1. **Gegeben** A, **wenn** B, **dann** C.",
         "2. **Gegeben** D, **wenn** E, **dann** F."],
        ["**Test:** %s · Prüfziffer %s" % (relpfad, ziffer)])
    b = gv.beispiel_bloecke(text, root)[0]
    assert b["art"] == "feld"
    assert b["test_zeilen"][0]["gerechnet"] == ziffer
    assert b["test_zeilen"][0]["abweichung"] is None, b["test_zeilen"][0]


def test_beispiel_test_zeile_mit_fehlender_datei_benannt():
    text = _beispiel_block_feld(
        ["1. **Gegeben** A, **wenn** B, **dann** C.",
         "2. **Gegeben** D, **wenn** E, **dann** F."],
        ["**Test:** gibt_es_nicht.py · Prüfziffer abc123def456"])
    tz = gv.beispiel_bloecke(text, _beispiel_tmp())[0]["test_zeilen"][0]
    assert tz["gerechnet"] is None, "kein Ersatzwert bei fehlender Datei"
    assert tz["abweichung"] is not None
    assert "nicht lesbar" in tz["abweichung"]


def test_beispiel_im_code_zaun_zaehlt_nicht():
    text = ("### Beispiele zur Abnahme\n\n"
            "```\n"
            "1. **Gegeben** im Zaun\n"
            "2. **Gegeben** auch im Zaun\n"
            "```\n\n"
            "## Naechster Abschnitt\n")
    bloecke = gv.beispiel_bloecke(text, _beispiel_tmp())
    assert len(bloecke) == 1, f"{len(bloecke)} Bloecke"
    assert bloecke[0]["beispiele"] == [], "Code-Zaun darf nicht zaehlen"


def test_beispiel_im_html_kommentar_zaehlt_nicht():
    text = ("### Beispiele zur Abnahme\n\n"
            "<!--\n1. **Gegeben** im Kommentar\n"
            "2. **Gegeben** auch im Kommentar\n-->\n\n"
            "1. **Gegeben** echt, **wenn** X, **dann** Y.\n"
            "2. **Gegeben** auch echt, **wenn** X, **dann** Y.\n\n"
            "## Naechster Abschnitt\n")
    bloecke = gv.beispiel_bloecke(text, _beispiel_tmp())
    assert len(bloecke) == 1, f"{len(bloecke)} Bloecke"
    assert len(bloecke[0]["beispiele"]) == 2, bloecke[0]["beispiele"]
    assert "echt" in bloecke[0]["beispiele"][0]


def test_beispiel_mehrere_bloecke_getrennt():
    text = ("### Beispiele zur Abnahme\n\n"
            "1. **Gegeben** eins\n2. **Gegeben** zwei\n\n"
            "## Mitte\n\n"
            "**Beispiele zur Abnahme:**\n1. **Gegeben** drei\n\n"
            "**Woran man im Alltag sieht, dass es laeuft:** egal\n")
    bloecke = gv.beispiel_bloecke(text, _beispiel_tmp())
    assert len(bloecke) == 2, f"{len(bloecke)} Bloecke"
    assert bloecke[0]["art"] == "ueberschrift"
    assert bloecke[1]["art"] == "feld"


def test_beispiel_beschaedigte_test_zeile_benannt_und_ziffer_anders():
    root = _beispiel_tmp()
    beispiele = ["1. **Gegeben** eins", "2. **Gegeben** zwei"]
    zeile = "**Test: ** tests/fehlt.py · Prüfziffer abc123def456"
    ohne = gv.beispiel_bloecke(_beispiel_block_ueberschrift(beispiele), root)[0]
    mit = gv.beispiel_bloecke(
        _beispiel_block_ueberschrift(beispiele, [zeile]), root)[0]
    tz = mit["test_zeilen"][0]
    assert tz["abweichung"] == "Test-Zeile nicht lesbar (Form: %s)" % gv._BEISPIEL_FORM_TEST
    assert tz["pfad"] is None and tz["gerechnet"] is None
    assert mit["abnahme_ziffer"] != ohne["abnahme_ziffer"]
    assert mit["abnahme_ziffer"] == _beispiel_ziffer_hand(
        "\n".join(beispiele + [zeile, "<Test-Zeile Formfehler>"]))


def test_beispiel_beschaedigte_abnahme_nicht_entwurf_oder_gueltig():
    text = _beispiel_block_ueberschrift(
        ["1. **Gegeben** eins", "2. **Gegeben** zwei"],
        abnahme="**Abnahme: ** Hans 2026-10-07 · okay · Prüfziffer abc123def456")
    abnahme = gv.beispiel_bloecke(text, _beispiel_tmp())[0]["abnahme"]
    assert abnahme is not None
    assert abnahme["eingetragen"] is None
    assert abnahme["abweichung"] == (
        "Abnahme-Zeile nicht lesbar (Form: %s)" % gv._BEISPIEL_FORM_ABNAHME)


def test_beispiel_beschaedigte_varianten_bleiben_im_fettfeld_block():
    root = _beispiel_tmp()
    varianten = [
        ("**Test: **", "test"), ("**Test**:", "test"),
        ("** Test:**", "test"), ("**test:**", "test"),
        ("**Abnahme: **", "abnahme"), ("**Abnahme**:", "abnahme"),
        (" \t** T e S t : **", "test"), ("\t** a B n A h M e : **", "abnahme"),
    ]
    for prefix, art in varianten:
        suffix = (" tests/fehlt.py · Prüfziffer abc123def456" if art == "test"
                  else " Hans 2026-10-07 · okay · Prüfziffer abc123def456")
        zeile = prefix + suffix
        for kopf in ("### Beispiele zur Abnahme", "**Beispiele zur Abnahme:**"):
            text = "\n".join([
                kopf, "1. **Gegeben** davor", zeile, "2. **Gegeben** danach",
                "**Test:** fehlt.py · Prüfziffer abc123def456",
                "**Anderes Feld:** Ende", "3. **Gegeben** ausserhalb"])
            b = gv.beispiel_bloecke(text, root)[0]
            eintrag = b["test_zeilen"][0] if art == "test" else b["abnahme"]
            assert eintrag is not None, zeile
            assert "Form:" in eintrag["abweichung"], zeile
            assert "2. **Gegeben** danach" in b["beispiele"], zeile
            assert b["test_zeilen"][-1]["pfad"] == "fehlt.py", zeile
            if kopf.startswith("**"):
                assert "3. **Gegeben** ausserhalb" not in b["beispiele"], zeile


def test_beispiel_none_text_laut_abgelehnt():
    try:
        gv.beispiel_bloecke(None, _beispiel_tmp())
    except TypeError as exc:
        assert str(exc) == "beispiel_bloecke: text darf nicht None sein"
    else:
        assert False, "None darf nicht still als leerer Text gelten"


def _beispiel_abnahme_zeile_text(ziffer, wortlaut="okay"):
    return ("**Abnahme:** Hans 2026-10-07 · %s · Prüfziffer %s"
            % (wortlaut, ziffer))


def test_beispiel_zwei_gueltige_abnahme_zeilen_gemeldet():
    beispiele = ["1. **Gegeben** eins", "2. **Gegeben** zwei"]
    ziffer = _beispiel_ziffer_hand("\n".join(beispiele))
    text = "\n".join(
        ["### Beispiele zur Abnahme", ""] + beispiele
        + [_beispiel_abnahme_zeile_text(ziffer),
           _beispiel_abnahme_zeile_text(ziffer),
           "", "### Naechster Abschnitt"]) + "\n"
    abnahme = gv.beispiel_bloecke(text, _beispiel_tmp())[0]["abnahme"]
    assert abnahme is not None, "mehrere Abnahme-Zeilen duerfen nicht Entwurf sein"
    assert abnahme["abweichung"] is not None
    assert "mehrere Abnahme-Zeilen" in abnahme["abweichung"]
    assert abnahme["anzahl"] == 2, abnahme
    assert abnahme["eingetragen"] is None, "keine Zeile darf als gueltig gelten"
    assert [_beispiel_abnahme_zeile_text(ziffer, "okay"),
            _beispiel_abnahme_zeile_text(ziffer, "okay")] == abnahme["zeilen"]


def test_beispiel_gueltige_und_beschaedigte_abnahme_gemeldet():
    beispiele = ["1. **Gegeben** eins", "2. **Gegeben** zwei"]
    ziffer = _beispiel_ziffer_hand("\n".join(beispiele))
    text = "\n".join(
        ["### Beispiele zur Abnahme", ""] + beispiele
        + [_beispiel_abnahme_zeile_text(ziffer),
           "**Abnahme: ** Hans 2026-10-07 · okay · Prüfziffer abc123def456",
           "", "### Naechster Abschnitt"]) + "\n"
    abnahme = gv.beispiel_bloecke(text, _beispiel_tmp())[0]["abnahme"]
    assert abnahme is not None
    assert "mehrere Abnahme-Zeilen" in abnahme["abweichung"], abnahme
    assert abnahme["anzahl"] == 2, abnahme


def test_beispiel_praefix_varianten_bleiben_im_block():
    root = _beispiel_tmp()
    praefixe = ["- ", "* ", "+ ", "> ", "  -  ", "> > ", "- * ", "\t- ",
                ">", "-  *  "]
    for praefix in praefixe:
        for art in ("test", "abnahme"):
            kern = ("**Test:** tests/fehlt.py · Prüfziffer abc123def456"
                    if art == "test" else
                    "**Abnahme:** Hans 2026-10-07 · okay · Prüfziffer abc123def456")
            zeile = praefix + kern
            for kopf in ("### Beispiele zur Abnahme", "**Beispiele zur Abnahme:**"):
                text = "\n".join([
                    kopf, "1. **Gegeben** davor", zeile, "2. **Gegeben** danach",
                    "**Test:** fehlt.py · Prüfziffer abc123def456",
                    "**Anderes Feld:** Ende", "3. **Gegeben** ausserhalb"])
                b = gv.beispiel_bloecke(text, root)[0]
                eintrag = (b["test_zeilen"][0] if art == "test"
                           else b["abnahme"])
                assert eintrag is not None, zeile
                assert "Form:" in eintrag["abweichung"], (zeile, eintrag)
                assert eintrag["eingetragen"] is None, (zeile, eintrag)
                assert "2. **Gegeben** danach" in b["beispiele"], (zeile, b)
                assert b["test_zeilen"][-1]["pfad"] == "fehlt.py", (zeile, b)
                if kopf.startswith("**"):
                    assert "3. **Gegeben** ausserhalb" not in b["beispiele"], zeile


def test_beispiel_nummerierte_zeile_mit_fett_testwort_bleibt_beispiel():
    for wort in ("Test", "Abnahme"):
        zeile = ("1. **Gegeben** ein **%s:**-Fall, **wenn** X, **dann** Y."
                 % wort)
        text = _beispiel_block_ueberschrift([zeile, "2. **Gegeben** zwei"])
        b = gv.beispiel_bloecke(text, _beispiel_tmp())[0]
        assert zeile in b["beispiele"], (wort, b)
        assert b["test_zeilen"] == [], (wort, b)
        assert b["abnahme"] is None, (wort, b)


def test_beispiel_test_datei_aenderung_aendert_abnahme_ziffer():
    root = _beispiel_tmp()
    relpfad = _beispiel_test_datei(root, "tests/test_beispiel_e.py",
                                   "inhalt A\n")
    beispiele = ["1. **Gegeben** eins", "2. **Gegeben** zwei"]
    text = _beispiel_block_ueberschrift(beispiele, [
        "**Test:** %s · Prüfziffer %s"
        % (relpfad, _beispiel_ziffer_hand("inhalt A\n"))])
    ziffer_a = gv.beispiel_bloecke(text, root)[0]["abnahme_ziffer"]
    with open(os.path.join(root, relpfad), "w", encoding="utf-8",
              newline="") as fh:
        fh.write("inhalt B\n")
    ziffer_b = gv.beispiel_bloecke(text, root)[0]["abnahme_ziffer"]
    assert ziffer_a != ziffer_b, "geaenderte Test-Datei muss die Ziffer aendern"


# ===========================================================================
# SYS-ZIELFADEN-01 W3-2 — Punkt 19 (Beispiele stehen wörtlich im Auftrag,
# WFB-BEISPIELE-01). Prueft self_check-Zeile #19 ueber den Befehl UND die
# Funktion; die Test-Papiere sind konstruierte Texte im Wegwerf-Ordner.
# ===========================================================================
import subprocess  # noqa: E402

_P19_UEBERSCHRIFT = "### Beispiele (schreibgeschützt)"
_P19_SATZ_TEST = "Diese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden."
_P19_ENTFAELLT = "Beispiele: entfällt, weil %s"


def _p19_papier(root, relpfad, text):
    voll = os.path.join(root, relpfad)
    os.makedirs(os.path.dirname(voll), exist_ok=True)
    with open(voll, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return relpfad


# Kurzfelder + Ziel-Abnahme-Zeile — seit R5b/R5c-Freigabe (BW5b-12) Pflicht in
# jedem Plan; ohne sie haelt der Bauplan-Waechter am Moment bau_auftrag.
_P19_KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
             "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
             "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")


def _p19_plan_gueltig(beispiele, test_zeilen=None):
    """Plan-Text mit EINEM gueltig abgenommenen Block. `test_zeilen`:
    Liste (Zeilen-Wortlaut, gerechnete Datei-Ziffer) — die Ziffer per Hand."""
    zeilen = ["### Beispiele zur Abnahme", ""] + list(beispiele)
    basis = list(beispiele)
    for wortlaut, ziffer in test_zeilen or []:
        zeilen.append(wortlaut)
        basis += [wortlaut, ziffer]
    zeilen.append(_beispiel_abnahme_zeile_text(_beispiel_ziffer_hand("\n".join(basis))))
    zeilen += ["", "## Naechster Abschnitt"]
    return "# BAUPLAN_TEST\n\n" + _P19_KURZ + "\n".join(zeilen) + "\n"


def _p19_plan_abweichung(beispiele_im_papier, alte_beispiele):
    """Plan-Text, dessen Abnahme-Ziffer aus `alte_beispiele` stammt, waehrend
    der Block die geaenderten `beispiele_im_papier` traegt (Beispiel 5)."""
    ziffer = _beispiel_ziffer_hand("\n".join(alte_beispiele))
    return ("# BAUPLAN_TEST\n\n" + _P19_KURZ + "### Beispiele zur Abnahme\n\n"
            + "\n".join(beispiele_im_papier) + "\n"
            + _beispiel_abnahme_zeile_text(ziffer) + "\n\n## Naechster\n")


def _p19_plan_entwurf(beispiele):
    """Plan-Text mit einem Block OHNE Abnahme-Zeile (Entwurf)."""
    return ("# BAUPLAN_ZWEI\n\n" + _P19_KURZ + "### Beispiele zur Abnahme\n\n"
            + "\n".join(beispiele) + "\n\n## Naechster\n")


def _p19_brief_text(block_zeilen=None, entfaellt=None, satz=True):
    """Vollstaendiger Muster-Auftrag; optional mit Beispiel-Block und/oder
    Ausnahme-Zeile. Traegt alle acht Sektionen und die Pflicht-Zeilen."""
    teile = [
        bp.PI_HELFER_STARTSATZ + "\n\n",
        "## Auftrag\nX\n\n",
        "Rechnerlast/Zeit: entfällt, weil Form-Fixture ohne Rechenlauf\n",
        "Testliste: entfällt, weil Form-Fixture\n",
        "Testgrenzen: entfällt, weil kein Bau\n",
        "## CWD-Konvention\nY\n\n",
        "## Kontext\nZ\n\n",
        "## Was du tun sollst\nSchritte\n\n",
        "## Harte Regeln\nRegeln\n",
    ]
    if entfaellt is not None:
        teile.append(entfaellt + "\n")
    if block_zeilen is not None:
        teile.append("\n" + _P19_UEBERSCHRIFT + "\n\n")
        teile += [z + "\n" for z in block_zeilen]
        if satz:
            teile.append(_P19_SATZ_TEST + "\n")
    teile += [
        "\n## Verifikation während des Baus\nChecks\n\n",
        "## Bericht-Format\n",
        "Nicht belegt: keine\n",
        "Nächstliegender vorhandener Test: entfällt, weil keine neuen Tests\n",
        "Manifest gelesen ✓\nPflicht-Reminder gelesen ✓\n",
        "Befunds-Klassifikation: ✅ Konzept-konform / ⚠ Konzept-Drift / "
        "❓ Konzept-Lücke / 🚫 Code-Fach\n",
        "Bericht-Hygiene: Auditor max 50 Z. / Persona max 200 Z. / Code max 150 Z.\n",
        "## Disziplin-Punkt-Anwendung (Punkt 3+5+8+9)\nangewendet\n",
        "## I-PC-Drift-Eskalation (Pflicht — auch 🟢)\nmelden\n",
        "Memories: feedback_keine_pflaster_niemals_still.md, feedback_fallback_philosophie.md\n",
        "- Leitfaden gelesen: beispiel-leitfaden ✓ (Z. 1: Beispielpunkt)\n",
    ]
    return "".join(teile)


def _p19_entry(plaene=(), welle_id="W-SC-1"):
    """Eintrag mit Plan-Menge (claimed_files) — die Form, die
    `_p19_beispiele` liest (auf dem Ticket-Weg baut `_p19_ticket` ihn aus den
    Commits des Tickets)."""
    return {"welle_id": welle_id, "chat_id": "ticket-9004",
            "claimed_files": list(plaene), "claimed_plan_docs": []}


def _p19_setup(root, papiere, welle_id="W-SC-1"):
    """Papiere schreiben; Rueckgabe der Eintrag mit ihrer Plan-Menge.

    W-ABBAU-3 (E6): `self_check` liest keine Sperrtafel mehr, ein Claim-
    Eintrag kommt dort nicht mehr an. Die Pruefung selbst (`_p19_beispiele`)
    bleibt und wird mit dem Eintrag direkt gefahren (`_p19_check`)."""
    for rel, text in papiere:
        _p19_papier(root, rel, text)
    return _p19_entry([rel for rel, _t in papiere], welle_id=welle_id)


def _p19_check(root, brief, entry, welle_id="W-SC-1"):
    """`_p19_beispiele` mit Eintrag; Rueckgabe (rc, rows) wie `self_check`
    (nur Zeile #19; rc nach demselben Vertrag: IO 3, Block 2, sonst 0)."""
    marker, text = bp._p19_beispiele(brief, entry, welle_id, "ticket-9004", root)
    rc = 3 if marker == bp._SC_IO else 2 if marker == bp._SC_BLOCK else 0
    return rc, [(19, marker, "Abgenommene Beispiele (WFB-BEISPIELE-01)", text)]


def _p19_row(rows):
    return next(r for r in rows if r[0] == 19)


_P19_B1 = "1. **Gegeben** Apfel, **wenn** Birne, **dann** C."
_P19_B2 = "2. **Gegeben** D, **wenn** E, **dann** F."
# Beispiel-Zeile, die den Satz „nicht ändern; nicht erfüllbar → abbrechen und
# melden" woertlich zitiert. Der Satz steht damit NUR in einer nummerierten
# Beispiel-Zeile, nicht in einer eigenen Block-Zeile (Fehler B1, Audit Runde 1).
_P19_B_MIT_SATZ = ("1. **Gegeben** Apfel, **wenn** Birne, **dann** gilt der Satz: "
                   "nicht ändern; nicht erfüllbar → abbrechen und melden.")
_P19_BEISPIELE = [_P19_B1, _P19_B2]
_P19_PLAN = "docs/plan/BAUPLAN_TEST.md"


def test_punkt19_sitzungszeile_aus_mit_vorlaeufig_ist_formfehler():
    """W-HT-6 Audit R1: `vorläufig` nur bei beispiele=semi; aus + vorläufig -> Block."""
    root = _tmp_root()
    ziffer = _beispiel_ziffer_hand("\n".join(_P19_BEISPIELE))
    zeile = ("**Abnahme:** Sitzung 2026-11-15 · Halte-Tafel beispiele=aus · Zeile 4711 · "
             "Prüfziffer %s · vorläufig" % ziffer)
    plan = ("# BAUPLAN_TEST" + "\n\n" + _P19_KURZ + "### Beispiele zur Abnahme" + "\n\n"
            + "\n".join(_P19_BEISPIELE) + "\n" + zeile + "\n\n## Naechster Abschnitt\n")
    e = _p19_setup(root, [(_P19_PLAN, plan)])
    rc, rows = _p19_check(root, _p19_brief_text(), e)
    assert rc == 2 and _p19_row(rows)[1] == bp._SC_BLOCK, rows


# --- Liste 1-12 ----------------------------------------------------------

def test_punkt19_guter_auftrag_gruen():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]
    assert r[1] == bp._SC_GREEN, r
    assert "BAUPLAN_TEST.md" in r[3] and "2 Beispiele" in r[3], r[3]


def test_punkt19_kein_block_keine_ausnahme_block():
    root = _tmp_root()
    e = _p19_entry()
    rc, rows = _p19_check(root, _p19_brief_text(), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "Beispiel-Block fehlt" in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_entfaellt_mit_grund_bedingt():
    root = _tmp_root()
    e = _p19_entry()
    rc, rows = _p19_check(root, _p19_brief_text(entfaellt=_P19_ENTFAELLT % "Selbsttest ohne Plan-Papier"), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "kein abgenommener Block" in r[3], r[3]
    assert "Router bestätigt" in r[3], r[3]
    assert rc == 0, rc


def test_punkt19_entfaellt_ohne_grund_block():
    root = _tmp_root()
    e = _p19_entry()
    rc, rows = _p19_check(root, _p19_brief_text(entfaellt="Beispiele: entfällt, weil "), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert rc == 2, rc


def test_punkt19_geruest_platzhalter_block():
    root = _tmp_root()
    e = _p19_entry()
    rc, text = bp.brief_skelett("3", welle_id="W-SC-1")
    assert rc == 0
    _rc2, rows = _p19_check(root, text, e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r


def test_punkt19_plan_wort_geaendert_block_mit_ziffern():
    root = _tmp_root()
    neu = ["1. **Gegeben** Kirsche, **wenn** Birne, **dann** C.", _P19_B2]
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_abweichung(neu, _P19_BEISPIELE))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=neu), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert _beispiel_ziffer_hand("\n".join(_P19_BEISPIELE)) in r[3], r[3]
    assert _beispiel_ziffer_hand("\n".join(neu)) in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_auftrag_wort_abweichung_block():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    abw = [_P19_B1.replace("Apfel", "Birne"), _P19_B2]
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=abw), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert rc == 2, rc


def test_punkt19_nur_leerraum_gruen():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=[_P19_B1 + "   ", _P19_B2 + " "]), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_GREEN, r
    assert rc == 0, rc


def test_punkt19_satz_fehlt_block():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE, satz=False), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "fehlt der Satz" in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_satz_nur_in_beispielzeile_block():
    # Fehler B1 (Audit Runde 1): der Satz steht nur in einer nummerierten
    # Beispiel-Zeile; der Block traegt keine eigene Satz-Zeile -> Block, Exit 2.
    root = _tmp_root()
    beispiele = [_P19_B_MIT_SATZ, _P19_B2]
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(beispiele))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=beispiele, satz=False), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "fehlt der Satz" in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_satz_in_beispielzeile_und_eigener_zeile_gruen():
    # Gegenfall: die Beispiel-Zeile zitiert den Satz UND der Block traegt die
    # eigene Satz-Zeile -> gruen.
    root = _tmp_root()
    beispiele = [_P19_B_MIT_SATZ, _P19_B2]
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(beispiele))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=beispiele, satz=True), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_GREEN, r
    assert rc == 0, rc


def test_punkt19_testzeile_datei_passt_gruen():
    root = _tmp_root()
    inhalt = "# Punkt-19-Test\n"
    relfe = _beispiel_test_datei(root, "tests/test_p19_a.py", inhalt)
    ziffer = _beispiel_ziffer_hand(inhalt)
    tz = "**Test:** %s · Prüfziffer %s" % (relfe, ziffer)
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE, [(tz, ziffer)]))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_GREEN, r
    assert rc == 0, rc


def test_punkt19_testzeile_ziffer_falsch_block():
    root = _tmp_root()
    inhalt = "# Punkt-19-Test b\n"
    relfe = _beispiel_test_datei(root, "tests/test_p19_b.py", inhalt)
    echt = _beispiel_ziffer_hand(inhalt)
    falsch = "aaaaaaaaaaaa"
    tz = "**Test:** %s · Prüfziffer %s" % (relfe, falsch)
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE, [(tz, echt)]))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert falsch in r[3] and echt in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_ein_einzelnes_beispiel_block():
    root = _tmp_root()
    eins = [_P19_B1]
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(eins))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=eins), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "weniger als zwei" in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_e10_abgenommen_getragen_gruen():
    root = _tmp_root()
    entwurf = ["1. **Gegeben** Entwurf eins", "2. **Gegeben** Entwurf zwei"]
    e = _p19_setup(root, [
        (_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE)),
        ("docs/plan/BAUPLAN_ZWEI.md", _p19_plan_entwurf(entwurf))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_GREEN, r
    assert "Entwurf" in r[3] and "BAUPLAN_ZWEI.md" in r[3], r[3]
    assert rc == 0, rc


def test_punkt19_e10_nur_entwurf_getragen_block():
    root = _tmp_root()
    entwurf = ["1. **Gegeben** Entwurf eins", "2. **Gegeben** Entwurf zwei"]
    e = _p19_setup(root, [
        (_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE)),
        ("docs/plan/BAUPLAN_ZWEI.md", _p19_plan_entwurf(entwurf))])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=entwurf), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert rc == 2, rc


def test_punkt19_e16_mit_abgenommenem_block_bedingt():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    rc, rows = _p19_check(root, _p19_brief_text(entfaellt=_P19_ENTFAELLT % "reine Papier-Welle"), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "BAUPLAN_TEST.md" in r[3], r[3]
    assert _beispiel_ziffer_hand("\n".join(_P19_BEISPIELE)) in r[3], r[3]
    assert rc == 0, rc


def test_punkt19_e16_ohne_abgenommenen_block_bedingt():
    root = _tmp_root()
    entwurf = ["1. **Gegeben** Entwurf eins", "2. **Gegeben** Entwurf zwei"]
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_entwurf(entwurf))])
    rc, rows = _p19_check(root, _p19_brief_text(entfaellt=_P19_ENTFAELLT % "keine Beispiel-Pflicht"), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "kein abgenommener Block" in r[3], r[3]
    assert rc == 0, rc


def test_punkt19_plan_nicht_lesbar_mit_block_io():
    root = _tmp_root()
    e = _p19_entry(["docs/plan/BAUPLAN_FEHLT.md"])
    rc, rows = _p19_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_IO, r
    assert "BAUPLAN_FEHLT.md" in r[3], r[3]
    assert rc == 3, rc


def test_punkt19_plan_nicht_lesbar_mit_ausnahme_io():
    root = _tmp_root()
    e = _p19_entry(["docs/plan/BAUPLAN_FEHLT.md"])
    rc, rows = _p19_check(root, _p19_brief_text(entfaellt=_P19_ENTFAELLT % "Grund"), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_IO, r
    assert rc == 3, rc


def test_punkt19_kein_claim_eintrag_block():
    root = _tmp_root()
    rc, rows = _self_check(root, _p19_brief_text(block_zeilen=_P19_BEISPIELE),
                           welle_id="W-SC-1")
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert r[3] == "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(root), r[3]
    assert "kein Lock-Entry" not in r[3] and "gilt 'alt'" not in r[3]
    assert rc == 2, rc


def test_punkt19_geruest_hat_block_und_satz():
    rc, text = bp.brief_skelett("3", welle_id="W5b-1a")
    assert rc == 0
    assert _P19_UEBERSCHRIFT in text
    assert _P19_SATZ_TEST in text
    assert len(bp.BRIEF_SKELETT_HEADERS) == 7, len(bp.BRIEF_SKELETT_HEADERS)


# --- Rand-Proben O1-O4 ---------------------------------------------------

def test_punkt19_o1_kein_repo_root_mit_papier_io():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    rc, rows = _p19_check(None, _p19_brief_text(block_zeilen=_P19_BEISPIELE), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_IO, r
    assert "kein Repo-Root" in r[3], r[3]
    assert rc == 3, rc


def test_punkt19_o1_kein_repo_root_ohne_papier_bedingt():
    e = _p19_entry()
    rc, rows = _p19_check(None, _p19_brief_text(entfaellt=_P19_ENTFAELLT % "Grund"), e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert rc == 0, rc


def test_punkt19_o3_zweiter_block_fremde_zeile_block():
    root = _tmp_root()
    e = _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    brief = (_p19_brief_text(block_zeilen=_P19_BEISPIELE)
             + "\n" + _P19_UEBERSCHRIFT + "\n1. **Gegeben** fremd\n")
    rc, rows = _p19_check(root, brief, e)
    r = _p19_row(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "fremde" in r[3] or "gehören zu" in r[3], r[3]
    assert rc == 2, rc


def test_punkt19_o4_formvarianten_keine_ausnahme():
    for variante in ("   Beispiele: entfällt, weil Grund",
                     _P19_ENTFAELLT % "<Grund>",
                     "Beispiele: entfaellt, weil Grund"):
        root = _tmp_root()
        e = _p19_entry()
        _rc, rows = _p19_check(root, _p19_brief_text(entfaellt=variante), e)
        r = _p19_row(rows)
        assert r[1] == bp._SC_BLOCK, (variante, r)


# --- Verbraucher-Weg: der Befehl selbst --------------------------------

def _p19_umgebung():
    return {k: v for k, v in os.environ.items()
            if k not in ("REPO_ROOT", "MAIN_ROOT", "WELLE_ID", "SET_ID",
                         "BRIEF_FILE", "KS_IDEEN_QUITTUNG_OVERRIDE")}


def _p19_befehl(root, brief_path):
    env = _p19_umgebung()
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, os.path.join(_REPO, "scripts", "brief_preflight.py"),
         "self-check", "--brief-file", brief_path, "--welle-id", "W-SC-1",
         "--set-id", "ticket-9004", "--repo-root", root, "--main-root", root],
        capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, env=env)


def _p19_brief_datei(root, name, text):
    p = os.path.join(root, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def test_punkt19_befehl_verbraucherweg():
    # (i) W-ABBAU-3 (E6): der Befehl liest keine Sperrtafel mehr — ein Claim-
    # Eintrag samt gueltig abgenommenem Plan-Papier kommt nicht an;
    # am unbekannten Arbeitsort bleibt #19 Block mit dem Kontextfehler.
    # Den gruenen Befehlsweg prueft test_brief_preflight_l6 (Ticket-Ordner).
    root = _tmp_root()
    _p19_setup(root, [(_P19_PLAN, _p19_plan_gueltig(_P19_BEISPIELE))])
    p1 = _p19_befehl(root, _p19_brief_datei(
        root, "brief_block.md", _p19_brief_text(block_zeilen=_P19_BEISPIELE)))
    assert p1.returncode == 2, p1.stdout + p1.stderr
    assert "  #19 [🔴 BLOCK]" in p1.stdout, p1.stdout
    assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(root) in p1.stdout
    assert "kein Lock-Entry" not in p1.stdout and "gilt 'alt'" not in p1.stderr
    assert "Traceback" not in p1.stdout + p1.stderr
    assert "und Punkt 19" in p1.stdout, p1.stdout

    # (ii) ohne Block und ohne Ausnahme-Zeile → Exit 2, #19 BLOCK.
    root2 = _tmp_root()
    p2 = _p19_befehl(root2, _p19_brief_datei(root2, "brief_ohne.md",
                                             _p19_brief_text()))
    assert p2.returncode == 2, p2.stdout + p2.stderr
    assert "  #19 [🔴 BLOCK]" in p2.stdout, p2.stdout
    assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(root2) in p2.stdout
    assert "kein Lock-Entry" not in p2.stdout and "gilt 'alt'" not in p2.stderr
    assert "Traceback" not in p2.stdout + p2.stderr


# ===========================================================================
# Standalone-Runner (ohne pytest)
# ===========================================================================

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  🟢 {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  🔴 {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  🔴 {fn.__name__}: UNERWARTET {type(exc).__name__}: {exc}")
    print(f"[test_brief_preflight] {'🟢 alle gruen' if not failed else f'🔴 {failed} FEHLER'}")
    sys.exit(1 if failed else 0)


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_skelett_nennt_hauptordner_aus_einstellung(tmp_path, monkeypatch):
    """Faengt: das Brief-Geruest nennt weiter einen festen Haupt-/Ticket-Ordner."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/brief_preflight.py")
    rc, text = modul.brief_skelett("3")
    ort = str(tmp_path).replace("\\", "/")
    assert rc == 0
    assert f"`{ort}/Bau_System`" in text and f"`{ort}/Bau_System.worktrees/<nr>`" in text
    assert modul._default_main_root() == f"{ort}/Bau_System"


def test_ort_mockup_check_sucht_unter_papier_root(tmp_path, monkeypatch):
    """Faengt: der Mockup-Check sucht trotz KS_PAPIER_ROOT im Code-Baum."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    papier, code = tmp_path / "papier", tmp_path / "code"
    code.mkdir()
    ordner = papier / _ort_wurzeln.REL_VORHABEN / "bau-system" / "1500-t" / "mockups"
    ordner.mkdir(parents=True)
    (ordner / "W-ORT-1_shoot.md").write_text("mockup\n", encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    modul = frisch(monkeypatch, "scripts/brief_preflight.py")
    rc, text = modul.mockup_check(str(code), "W-ORT-1", None)
    assert rc == 0 and "FOUND" in text and "W-ORT-1_shoot.md" in text


# --- GL-37 #4261: Pflichtzeile Rechnerlast/Zeit ---
def test_bauer_slices_rechnerlast_zeit_nicht_im_bericht_format():
    """Das Feld gehoert zur Gruppe Auftrag; ein Bericht traegt es nicht."""
    assert bp.TEST_PFLICHT_FELDER[-1] == "Rechnerlast/Zeit"
    bericht = ("Testliste: entfällt, weil kein neuer Test\n"
               "Testgrenzen: entfällt, weil kein Verhalten\n"
               "Nicht belegt: keine\n"
               "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test\n"
               "Rückverfolgung: entfällt, weil kein neuer Test\n")
    rc, errors = bp.bericht_check(bericht)
    assert rc == 0, errors
    auftrag = ("## Auftrag\nTestliste: entfällt, weil x\nTestgrenzen: entfällt, weil x\n"
               "Rückverfolgung: entfällt, weil x\n\n## Bericht-Format\n"
               "Nicht belegt: keine\nTestliste: entfällt, weil x\nTestgrenzen: entfällt, weil x\n"
               "Nächstliegender vorhandener Test: entfällt, weil x\n"
               "Rückverfolgung: entfällt, weil x\n")
    fehler = bp._brief_test_feld_fehler(auftrag)
    assert any("Auftrag: Pflichtzeile fehlt oder leer: Rechnerlast/Zeit:" in e for e in fehler)
    assert not any(e.startswith("Bericht-Format:") and "Rechnerlast" in e for e in fehler)
    mit = auftrag.replace("## Auftrag\n", "## Auftrag\nRechnerlast/Zeit: entfällt, weil kein Rechenlauf\n")
    assert bp._brief_test_feld_fehler(mit) == []
    platz = auftrag.replace("## Auftrag\n", "## Auftrag\nRechnerlast/Zeit: <Wert>\n")
    assert any("Rechnerlast/Zeit" in e for e in bp._brief_test_feld_fehler(platz))


def test_bauer_selftest_fixture_values_traegt_rechnerlast_zeit(capsys):
    """Der Selbsttest laeuft mit dem neuen Feld gruen (kein Geruest-Platzhalter im guten Brief)."""
    assert "Rechnerlast/Zeit:" in bp.BRIEF_SKELETT_SEKTIONEN
    rc = bp.run_selftest()
    assert rc == 0, capsys.readouterr().out
