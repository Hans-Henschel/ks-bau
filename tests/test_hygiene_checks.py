#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für scripts/hygiene_checks.py (Checks 2-26 samt Selbsttest-Teilen).

Check 1 und Check 16 (Fahrplan-Leser) sind mit W-ABBAU-5b entfallen, ihre Tests mit ihnen.
Ebenso entfielen die Fahrplan-/Cleanup-/IDEEN-Teile von Check 10 bis 14 samt Tests (abgemeldet je Test per Commit-Zeile `Test-entfernt:` im Commit „Ticket #1289: E1 Fahrplan-Leser abbauen“).

Lauffähig ohne pytest:  python3 tests/test_hygiene_checks.py
Nutzt echte Fixture-Dateien in einem Temp-MAIN_ROOT (MAIN_ROOT-Pfad-Vertrag real getestet).
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from unittest.mock import Mock

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import hygiene_checks as hc  # noqa: E402
import pytest  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV_ORDNER = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = [
    pytest.mark.usefixtures("temp_aufgeraeumt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Zwei Faelle starten hygiene_checks.py bzw. git als echten Kindprozess gegen einen Temp-MAIN_ROOT; der MAIN_ROOT-Pfad-Vertrag und die Git-Umgebung ohne Leck entstehen nur im echten Prozess",
        zustaendig="SYS-STATUS-001",
    ),
]


def test_git_umgebung_ohne_leck_und_eltern_unveraendert(monkeypatch):
    for name in hc._GIT_LEAK_VARS:
        monkeypatch.setenv(name, "fremder-worktree")
    vorher = dict(os.environ)
    sauber = hc._git_umgebung()
    assert not set(hc._GIT_LEAK_VARS).intersection(sauber)
    assert os.environ == vorher
    assert sauber is not os.environ


def test_check8_reicht_bereinigte_umgebung_durch(monkeypatch):
    monkeypatch.setenv("GIT_DIR", "fremder-worktree")
    spy = Mock(return_value=Mock(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(hc.subprocess, "run", spy)
    hc.check_8({})
    assert "GIT_DIR" not in spy.call_args.kwargs["env"]
    assert spy.call_args.args[0][:3] == ["git", "-C", hc.MAIN_ROOT]


def test_c21_schleife_tupel_ziel(tmp_path):
    script = tmp_path / "parser.py"
    script.write_text('for name, fn in (("start", start), ("weg", weg)):\n'
                      '    sub.add_parser(name)\n', encoding="utf-8")
    assert hc._check21_add_parser_names(script) == {"start", "weg"}


def test_c21_schleife_einfaches_ziel(tmp_path):
    script = tmp_path / "parser.py"
    script.write_text('for name in ["landen", "werkstueck"]:\n'
                      '    sub.add_parser(name)\n', encoding="utf-8")
    assert hc._check21_add_parser_names(script) == {"landen", "werkstueck"}


def _c21_vertrag(tmp_path, script_name, command):
    workflow = tmp_path / "WORKFLOW_BUILD.md"
    workflow.write_text(f'| WFB-TEST | `{script_name} {command}` |\n', encoding="utf-8")
    return {"WORKFLOW_BUILD": str(workflow), "MAIN_ROOT": str(tmp_path)}


def test_c21_unaufloesbare_variable_bleibt_drift(tmp_path, monkeypatch):
    script = tmp_path / "parser.py"
    script.write_text('for name in commands:\n    sub.add_parser(name)\n', encoding="utf-8")
    assert hc._check21_add_parser_names(script) == set()
    monkeypatch.setattr(hc, "CHECK21_MIN_PAIRS", 1)
    lines, findings = hc.check_21(_c21_vertrag(tmp_path, "parser.py", "start"), None)
    assert "Vertrag↔Skript-Drift" in "\n".join(lines)
    assert findings[0]["befund_typ"] == "Vertrag↔Skript-Drift"


def test_c21_echtes_ticket_sitzung():
    script = os.path.join(os.path.dirname(hc.__file__), "ticket_sitzung.py")
    # E7.11d (#2678): `weg` ist abgehaengt; registriert bleiben start/landen/werkstueck.
    assert {"landen", "start", "werkstueck"} <= hc._check21_add_parser_names(script)


@pytest.mark.parametrize("body", [
    '    name = dynamic_name()\n    sub.add_parser(name)\n',
    '    if condition:\n        name = dynamic_name()\n    sub.add_parser(name)\n',
    '    name += suffix\n    sub.add_parser(name)\n',
    '    del name\n    sub.add_parser(name)\n',
    '    for name in dynamic_names():\n        sub.add_parser(name)\n',
    '    def register(name):\n        sub.add_parser(name)\n',
    '    from constants import OTHER_COMMAND as name\n    sub.add_parser(name)\n',
    '    from constants import name\n    sub.add_parser(name)\n',
    '    import constants as name\n    sub.add_parser(name)\n',
    '    import name\n    sub.add_parser(name)\n',
    '    import name.commands\n    sub.add_parser(name)\n',
    '    match "actual":\n        case name:\n            sub.add_parser(name)\n',
    '    match "actual":\n        case str() as name:\n            sub.add_parser(name)\n',
    '    match ["actual"]:\n        case [*name]:\n            sub.add_parser(name)\n',
    '    match {"actual": "weg"}:\n        case {**name}:\n            sub.add_parser(name)\n',
])
def test_c21_neugebundene_schleifenvariable_bleibt_drift(tmp_path, monkeypatch, body):
    script = tmp_path / "parser.py"
    script.write_text("for name in ('start', 'weg'):\n" + body, encoding="utf-8")
    assert hc._check21_add_parser_names(script) == set()
    monkeypatch.setattr(hc, "CHECK21_MIN_PAIRS", 1)
    lines, findings = hc.check_21(_c21_vertrag(tmp_path, "parser.py", "start"), None)
    assert "Vertrag↔Skript-Drift" in "\n".join(lines)
    assert findings[0]["befund_typ"] == "Vertrag↔Skript-Drift"


@pytest.mark.parametrize("statement", [
    "from constants import OTHER_COMMAND as other",
    "from constants import name as other",
    "import constants as other",
    "import name.commands as other",
])
def test_c21_import_ohne_neubindung_erhaelt_literal(tmp_path, statement):
    script = tmp_path / "parser.py"
    script.write_text("for name in ('start', 'weg'):\n"
                      f"    {statement}\n    sub.add_parser(name)\n", encoding="utf-8")
    assert hc._check21_add_parser_names(script) == {"start", "weg"}


@pytest.mark.parametrize("pattern", ["other", "_", "[*other]", "{**other}"])
def test_c21_pattern_ohne_neubindung_erhaelt_literal(tmp_path, pattern):
    script = tmp_path / "parser.py"
    script.write_text("for name in ('start', 'weg'):\n"
                       f"    match value:\n        case {pattern}:\n"
                       "            pass\n    sub.add_parser(name)\n", encoding="utf-8")
    assert hc._check21_add_parser_names(script) == {"start", "weg"}


@pytest.mark.parametrize("body", [
    '    if name == "weg":\n        sub.add_parser(name)\n',
    '    if name != "start":\n        parser = sub.add_parser(name)\n',
    '    name == "weg" and sub.add_parser(name)\n',
    '    parser = sub.add_parser(name) if name == "weg" else None\n',
    '    match name:\n        case "weg":\n            sub.add_parser(name)\n',
    '    def register():\n        sub.add_parser(name)\n',
    '    for other in []:\n        sub.add_parser(name)\n',
    '    if name == "start":\n        continue\n    sub.add_parser(name)\n',
    '    if name == "start":\n        break\n    sub.add_parser(name)\n',
    '    if name == "start":\n        raise ValueError(name)\n    sub.add_parser(name)\n',
])
def test_c21_bedingte_registrierung_bleibt_drift(tmp_path, monkeypatch, body):
    script = tmp_path / "parser.py"
    script.write_text("for name in ('start', 'weg'):\n" + body, encoding="utf-8")
    assert hc._check21_add_parser_names(script) == set()
    monkeypatch.setattr(hc, "CHECK21_MIN_PAIRS", 1)
    lines, findings = hc.check_21(_c21_vertrag(tmp_path, "parser.py", "start"), None)
    assert "Vertrag↔Skript-Drift" in "\n".join(lines)
    assert findings[0]["befund_typ"] == "Vertrag↔Skript-Drift"


@pytest.mark.parametrize("call", [
    "sub.add_parser(name)",
    "parser = sub.add_parser(name)",
    "parser: object = sub.add_parser(name)",
])
def test_c21_direkte_registrierung_erhaelt_literal(tmp_path, call):
    script = tmp_path / "parser.py"
    script.write_text("for name in ('start', 'weg'):\n"
                      f"    {call}\n", encoding="utf-8")
    assert hc._check21_add_parser_names(script) == {"start", "weg"}


def test_c21_fehlendes_skript_bleibt_gelb(tmp_path, monkeypatch):
    monkeypatch.setattr(hc, "CHECK21_MIN_PAIRS", 1)
    lines, findings = hc.check_21(_c21_vertrag(tmp_path, "fehlt.py", "start"), None)
    assert "🟡" in lines[0]
    assert findings[0]["befund_typ"] == "SKRIPT-FEHLT"


def test_c21_unter_mindestzahl_rot(tmp_path):
    lines, findings = hc.check_21(_c21_vertrag(tmp_path, "fehlt.py", "start"), None)
    assert hc.CHECK21_MIN_PAIRS == 17
    assert "🔴" in lines[0]
    assert findings[0]["befund_typ"] == "Vertrag-Struktur-Defekt"


# --- Fixture-Helfer --------------------------------------------------------
def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# --- Checks 17-19 (Doc-Wächter SYS-DOCGUARD-01) ----------------------------
def _run_docguard(check_fn, konzepte=None, bauplaene=None, extra=None):
    """check_17/18/19 gegen Temp-MAIN_ROOT mit <Vorhaben>/bau-system/1500-t + <Vorhaben>/bau-system/1500-t."""
    root = tempfile.mkdtemp(prefix="hygDG_test_", dir=os.environ.get("KS_TEST_TMP") or None)
    try:
        for name, text in (konzepte or {}).items():
            _write(os.path.join(root, _ort_wurzeln.REL_VORHABEN, "bau-system", "1500-t", name), text)
        for name, text in (bauplaene or {}).items():
            _write(os.path.join(root, _ort_wurzeln.REL_VORHABEN, "bau-system", "1500-t", name), text)
        for relpath, text in (extra or {}).items():
            _write(os.path.join(root, relpath), text)
        R = hc._roots(root)
        _is_excluded = hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"])
        return check_fn(R, _is_excluded)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _typ(jb):
    return {(b["befund_typ"], b["datei"]) for b in jb}


# Check 17 — Hans-Ebenen-Vermüllung
def test_c17_code_file_in_ebene_a_flagged():
    bp = ("# BAUPLAN — Test\n\n## Hans-Übersicht\nAlles ruhig.\n\n"
          "## Ebene A — Hans-Bauplan\nWir bauen `server.py` um.\n\n"
          "## Ebene B — Tech\n`detail.py:12` Klasse 2 c5d1c09b\n")
    lines, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert jb, "Code-Datei in Ebene A muss gemeldet werden"
    assert all(b["check_id"] == 17 and b["severity"] == "🟡" for b in jb)
    assert any("server.py" in b["context"] for b in jb)


def test_c17_ebene_b_is_allowed():
    bp = ("# BAUPLAN\n\n## Hans-Übersicht\nAlles ruhig.\n\n"
          "## Ebene A — Hans-Bauplan\nWir verbessern die Ablage in zwei Sätzen.\n\n"
          "## Ebene B — Tech\n`server.py` Klasse 2, SHA c5d1c09b, Reißleine.\n")
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert not jb, f"Ebene B darf Tech enthalten, kein Befund erwartet: {jb}"


def test_c17_md_pointer_in_hans_uebersicht_is_ok():
    bp = ("# BAUPLAN\n\n## Hans-Übersicht\nKonzept: `KONZEPT_X.md` · Memo: `MEMO_X.md`\n\n"
          "## Ebene A — Hans-Bauplan\nKurz und einfach.\n\n## Ebene B\negal\n")
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert not jb, f".md-Doc-Pointer sind erlaubt, kein Befund: {jb}"


def test_c17_code_block_in_hans_ebene_is_scanned_when_not_vision_map():
    """W-BH-2: Ein normaler Fence im Hans-Bereich ist kein Bypass; nur Vision-Karte-Bloecke sind ausgenommen (s. scripts/hygiene_checks.py:1575-1580)."""
    bp = ("# BAUPLAN\n\n## Ebene A — Hans-Bauplan\nText.\n\n```\nserver.py Klasse 2\n```\n\n## Ebene B\negal\n")
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert jb, f"normale Hans-Ebenen-Code-Fence muss einen Befund liefern: {jb}"
    assert any("server.py" in b["context"] for b in jb)


def test_c17_vision_anchor_codeblock_map_is_exempt_from_scan():
    """W-BH-2 #9: Nur der Vision-Anker-Karten-Codeblock (Label+Diagramm) ist von check_17 ausgenommen, nicht andere Zonen (s. scripts/hygiene_checks.py:1575-1580)."""
    kz = (
        "# KONZEPT_T\n\n"
        "## Vision-Anker\n"
        "1. Schritt eins\n"
        "\n"
        "**Visuelle Karte:**\n"
        "```\nserver.py -> pipeline.py\nA → B\n```\n\n"
        "## Problem\nNo marker in normal text.\n"
    )
    bp = (
        "# BAUPLAN — T\n\n"
        "## Hans-Übersicht\n"
        "Diese Übersicht ist vollständig beschrieben, damit der Resolver den Plan als gültig akzeptiert.\n"
    )
    _, jb = _run_docguard(hc.check_17, konzepte={"KONZEPT_T.md": kz}, bauplaene={"BAUPLAN_T.md": bp})
    assert not jb, f"Vision-Karten-Code-Fence mit Diagrammzeichen darf nicht zählen: {jb}"


def test_c17_silent_when_no_hans_ebene():
    bp = "# BAUPLAN\n\nNur Fließtext mit server.py, keine Ebenen-Marker.\n"
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert not jb, "ohne Hans-Ebene schweigt check_17 (Check 9 entfiel mit W-ABBAU-6)"


def test_c17_h1_ebene_marker_tolerated():
    bp = ("# BAUPLAN\n\n# Ebene A — Hans-Bauplan\nWir bauen `server.py`.\n\n"
          "# Ebene B — Tech\n`other.py` egal\n")
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert any("server.py" in b["context"] for b in jb), "h1 # Ebene A muss erkannt werden"
    assert not any("other.py" in b["context"] for b in jb), "h1 # Ebene B bleibt erlaubt"


def test_c17_konzept_is_whole_hans_ebene_with_matching_bauplan():
    """W-BH-2: Mit eindeutig zugehörigem, gültigem BAUPLAN_ gilt das Konzept streng ganz als Hans-Ebene (s. scripts/hygiene_checks.py:1603-1609,1633-1647)."""
    kz = "# KONZEPT_T\n\nWir nutzen `pipeline.py` direkt im Konzept.\n"
    bp = (
        "# BAUPLAN — T\n\n"
        "## Hans-Übersicht\n"
        "Diese Übersicht ist vollständig beschrieben, damit der Resolver den Plan als gültig akzeptiert.\n"
    )
    _, jb = _run_docguard(hc.check_17, konzepte={"KONZEPT_T.md": kz}, bauplaene={"BAUPLAN_T.md": bp})
    assert any("pipeline.py" in b["context"] for b in jb), "konzeptioneller Marker muss gemeldet werden, wenn Bauplan vorhanden"


def test_c17_konzept_without_matching_bauplan_is_dulled():
    """W-BH-2: Fehlt eindeutig der zugehörige BAUPLAN_<slug>, ist ABSENT_CONFIRMED -> Duldung ohne Befund (s. scripts/hygiene_checks.py:1426-1431, 1605-1607)."""
    kz = "# KONZEPT_T\n\nWir nutzen `pipeline.py` direkt im Konzept.\n"
    _, jb = _run_docguard(hc.check_17, konzepte={"KONZEPT_T.md": kz})
    assert not jb, f"Konzept ohne zugehörigen Bauplan darf nicht streng gescannt werden: {jb}"


def test_c17_reissleine_sz_variant():
    bp = "# BAUPLAN\n\n## Ebene A — Hans-Bauplan\nReißleine zieht hier.\n\n## Ebene B\negal\n"
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert any("Reissleine" in b["beschreibung"] for b in jb), "ß-Variante muss greifen"


# Check 18 — Vision-Anker-Pflicht
def test_c18_missing_vision_anker_flagged():
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": "# KONZEPT\n\n## Problem\nx\n"})
    assert _typ(jb) == {("vision-anker-luecke", "KONZEPT_T.md")}
    assert "Sektion fehlt" in jb[0]["beschreibung"]


def test_c18_complete_anchor_clean():
    kz = ("# KONZEPT\n\n## Vision-Anker\n\n1. Schritt eins\n2. Schritt zwei\n\n"
          "![karte](m.svg)\n\n## Problem\nx\n")
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": kz})
    assert not jb, f"vollständiger Vision-Anker → clean: {jb}"


def test_c18_anchor_without_map_flagged():
    kz = "# KONZEPT\n\n## Vision-Anker\n\n1. Schritt eins\n\nKein Bild.\n\n## Problem\nx\n"
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": kz})
    assert any("ohne visuelle Karte" in b["beschreibung"] for b in jb)


def test_c18_ascii_code_map_counts():
    kz = ("# KONZEPT\n\n## Vision-Anker\n\n1. Schritt\n\n**Visuelle Karte:**\n```\nA → B → C\n```\n\n## Problem\nx\n")
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": kz})
    assert not any("Karte" in b["beschreibung"] for b in jb), "ASCII-Karte mit Pfeilen zählt als Karte"


def test_c18_prev_md_excluded():
    bp = "# BAUPLAN\n\n## Problem\nkein Anker\n"
    _, jb = _run_docguard(hc.check_18, bauplaene={"BAUPLAN_T.prev.md": bp})
    assert not jb, ".prev.md-Backups werden nicht geprüft"


# Check 19 — toter Karten-Link
def test_c19_dead_svg_link_flagged():
    kz = "# KONZEPT\n\n## Vision-Anker\n\n![k](fehlt.svg)\n"
    _, jb = _run_docguard(hc.check_19, konzepte={"KONZEPT_T.md": kz})
    assert _typ(jb) == {("totes-karten-bild", "KONZEPT_T.md")}


def test_c19_existing_svg_ok():
    kz = "# KONZEPT\n\n## Vision-Anker\n\n![k](da.svg)\n"
    _, jb = _run_docguard(hc.check_19, konzepte={"KONZEPT_T.md": kz},
                          extra={_REL_VORHABEN + "/bau-system/1500-t/da.svg": "<svg/>\n"})
    assert not jb, f"vorhandene SVG → kein Befund: {jb}"


def test_c19_external_url_ignored():
    kz = "# KONZEPT\n\n![k](https://example.com/x.svg)\n"
    _, jb = _run_docguard(hc.check_19, konzepte={"KONZEPT_T.md": kz})
    assert not jb, "externe URLs werden ignoriert"


def test_c19_uppercase_external_url_ignored():
    kz = "# KONZEPT\n\n![k](HTTPS://example.com/x.svg)\n"
    _, jb = _run_docguard(hc.check_19, konzepte={"KONZEPT_T.md": kz})
    assert not jb, "Großschreibung externer URL wird ignoriert (Codex #8)"


# Codex-Bau-Review-Fixes (2026-06-16)
def test_c17_zeilenref_not_double_counted():
    bp = "# BAUPLAN\n\n## Ebene A — Hans-Bauplan\nSiehe `graph_logger.py:313`.\n\n## Ebene B\negal\n"
    _, jb = _run_docguard(hc.check_17, bauplaene={"BAUPLAN_T.md": bp})
    assert len(jb) == 1, f"`foo.py:313` darf nur 1 Befund geben (kein Code-Datei+Zeilen-Ref-Doppel): {[b['beschreibung'] for b in jb]}"


def test_c18_h3_vision_anker_recognized():
    kz = "# KONZEPT\n\n### Vision-Anker\n\n1. Schritt\n\n![k](m.svg)\n\n## Problem\nx\n"
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": kz})
    assert not jb, f"### Vision-Anker (h3) muss erkannt werden: {jb}"


def test_c18_codeblock_before_label_does_not_count():
    kz = ("# KONZEPT\n\n## Vision-Anker\n\n1. Schritt\n\n```\nA → B\n```\n\n"
          "Kein Karten-Label hier.\n\n## Problem\nx\n")
    _, jb = _run_docguard(hc.check_18, konzepte={"KONZEPT_T.md": kz})
    assert any("ohne visuelle Karte" in b["beschreibung"] for b in jb), \
        "Codeblock ohne 'Visuelle Karte'-Label zählt nicht als Karte"


def _run_check11_bauplan(bauplan_text, name="BAUPLAN_T.md"):
    """check_11 gegen einen Temp-MAIN_ROOT mit einem Fixture-Bauplan in
    <Vorhaben>/bau-system/1500-t/ (glob-Vertrag BAUPLAN_*.md real getestet)."""
    root = tempfile.mkdtemp(prefix="hygC11_test_", dir=os.environ.get("KS_TEST_TMP") or None)
    try:
        _write(os.path.join(root, _ort_wurzeln.REL_VORHABEN, "bau-system", "1500-t", name), bauplan_text)
        R = hc._roots(root)
        _is_excluded = hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"])
        return hc.check_11(R, _is_excluded)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_c11_grosssuffix_welle_keine_reihenfolge_falschmeldung():
    """Check 11: Welle-IDs mit GROSS-Suffix (W-PPQ-1B/1C) in korrekter Doku-
    Reihenfolge dürfen KEINEN Reihenfolge-Bruch erzeugen (Regex-Fix [A-Za-z])."""
    bp = ("# BAUPLAN — Test\n\n"
          "### W-PPQ-1\nfoo\n\n"
          "### W-PPQ-1B\nbar\n\n"
          "### W-PPQ-1C\nbaz\n\n"
          "### W-PPQ-2\nqux\n")
    _, jb = _run_check11_bauplan(bp)
    assert not any(b["befund_typ"] == "Reihenfolge-Bruch" for b in jb), jb


def test_c11_echter_reihenfolge_bruch_wird_weiter_erkannt():
    """Check 11: echter Bruch (W-X-3 vor W-X-2) wird weiterhin als
    Reihenfolge-Bruch gemeldet (Nicht-Regression)."""
    bp = ("# BAUPLAN — Test\n\n"
          "### W-X-3\nfoo\n\n"
          "### W-X-2\nbar\n")
    _, jb = _run_check11_bauplan(bp)
    assert any(b["befund_typ"] == "Reihenfolge-Bruch" for b in jb), jb


def test_c11_befund_pfad_ist_der_echte_pfad_neue_tiefe():
    """Audit R1 (E5e-1a): der Befund traegt den tatsaechlichen repo-relativen Pfad der Datei,
    nicht `<Vorhaben>/bau-system/1500-t/` + Basisname."""
    root = tempfile.mkdtemp(prefix="hygC11_pfad_", dir=os.environ.get("KS_TEST_TMP") or None)
    try:
        rel = _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_Pfad.md"
        _write(os.path.join(root, rel), "# BAUPLAN — Test\n\n### W-X-3\nfoo\n\n### W-X-2\nbar\n")
        R = hc._roots(root)
        _l, jb = hc.check_11(R, hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    pfade = [b["datei"] for b in jb if b["befund_typ"] == "Reihenfolge-Bruch"]
    assert pfade == [rel], jb


# --- Check 20: die Skill-Haelfte (W-CHOREO-3a/3c, Plugin-Skills ks-welle-claim/
# ks-welle-abschluss + Session-Skills) ist mit W-ABBAU-9 (#941) entfallen; ihre
# Tests mit ihr. Die Docstring-Haelfte (W4b-4) steht weiter unten.


# ===========================================================================
# Check 22 — Park-Register-Wächter (W-NEU-ADAPTER-ZUSTAND-1, Maßstab §6.5)
#
# Belegt werden alle DREI erreichbaren Zustände. Ein Wächter, der nie grün
# werden kann, ist genauso falsch wie einer, der nie rot wird — und
# hygiene_checks.py hatte schon einmal Falsch-Grün-Wege.
# ===========================================================================
_C22_KOPF = ("# Park-Register\n\n"
             "| ID | Fähigkeit | geparkt in Welle | Fundort heute | Status | Review-Trigger |\n"
             "|---|---|---|---|---|---|\n")


def _c22_root(zeilen, archiv=(), readme_extra="", register=True):
    """Temp-MAIN_ROOT mit Register + (optional) Archiv-Ordner samt README.

    `zeilen`  = fertige Tabellenzeilen (ohne Kopf).
    `archiv`  = Dateinamen, die real unter scripts/<Archiv>/ angelegt UND im
                README gelistet werden.
    """
    root = tempfile.mkdtemp(prefix="ks_c22_")
    if register:
        _write(root + "/docs/referenz/REFERENZ_Park-Register.md", _C22_KOPF + "".join(zeilen))
    readme = "# _archive\n\n| Datei | War | Stillgelegt |\n|---|---|---|\n"
    for name in archiv:
        _write(root + ("/scripts/" + _ARCHIV_ORDNER + "/") + name, "# stillgelegt\n")
        readme += f"| `{name}` | irgendwas | irgendwann |\n"
    readme += readme_extra
    _write(root + ("/scripts/" + _ARCHIV_ORDNER + "/README.md"), readme)
    return root


def _c22(root):
    return hc.check_22(hc._roots(root.replace("\\", "/")), None)


def _c22_zeile(pid, status, pfade, faehigkeit="Irgendeine Fähigkeit"):
    fund = " · ".join("`%s`" % p for p in pfade)
    return f"| {pid} | {faehigkeit} | W-TEST-1 | {fund} | {status} | Trigger |\n"


def _c22_drei_gueltige(root_files=("docs/a.md", "docs/b.md", "docs/c.md")):
    return [_c22_zeile("PARK-01", "geparkt", [root_files[0]]),
            _c22_zeile("PARK-02", "wiederaufgegriffen", [root_files[1]]),
            _c22_zeile("PARK-03", "verworfen", [root_files[2]])]


def test_c22_gruen_wenn_alle_fundorte_existieren():
    root = _c22_root(_c22_drei_gueltige())
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    assert not jb, f"vollständig auflösbares Register muss 🟢 sein: {lines}"
    assert "🟢" in lines[0], lines
    shutil.rmtree(root, ignore_errors=True)


def test_c22_rot_wenn_fundort_eines_geparkten_eintrags_fehlt():
    # DER Vorfall dieser Welle, maschinell: geparkte Fähigkeit, Fundort weg.
    root = _c22_root(_c22_drei_gueltige())
    for rel in ("docs/b.md", "docs/c.md"):   # docs/a.md (PARK-01, geparkt) fehlt
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    typen = {b["befund_typ"] for b in jb}
    assert "Fundort verschwunden" in typen, f"fehlender Fundort muss 🔴 werfen: {lines}"
    assert all(b["severity"] == "🔴" for b in jb if b["befund_typ"] == "Fundort verschwunden")
    assert "PARK-01" in " ".join(lines)
    shutil.rmtree(root, ignore_errors=True)


def test_c22_fehlender_fundort_bei_nicht_geparkt_ist_kein_blocker():
    # Nur `geparkt` wird geprüft: eine wiederaufgegriffene/verworfene Fähigkeit
    # darf ihren alten Fundort verlieren, ohne Dauer-Alarm auszulösen.
    root = _c22_root(_c22_drei_gueltige())
    _write(root + "/docs/a.md", "x\n")       # nur der geparkte Fundort existiert
    lines, jb = _c22(root)
    assert not [b for b in jb if b["befund_typ"] == "Fundort verschwunden"], lines


def test_c22_gelb_wenn_archiv_datei_ohne_register_eintrag():
    root = _c22_root(_c22_drei_gueltige(), archiv=("alt_adapter.py",))
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    typen = {b["befund_typ"] for b in jb}
    assert "Archiv-Datei ohne Register-Eintrag" in typen, lines
    assert "🟡" in lines[0], lines
    assert all(b["severity"] == "🟡" for b in jb), jb
    shutil.rmtree(root, ignore_errors=True)


def test_c22_archiv_datei_mit_register_eintrag_bleibt_gruen():
    zeilen = _c22_drei_gueltige()
    zeilen.append(_c22_zeile("PARK-04", "geparkt", ["scripts/" + _ARCHIV_ORDNER + "/alt_adapter.py"]))
    root = _c22_root(zeilen, archiv=("alt_adapter.py",))
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    assert not jb, f"verbuchte Archiv-Datei darf nicht flaggen: {lines}"
    shutil.rmtree(root, ignore_errors=True)


def test_c22_fehlendes_register_ist_rot_nicht_still():
    # Dead-Green-Riegel: Register löschen darf den Wächter nicht verstummen lassen.
    root = _c22_root([], register=False)
    lines, jb = _c22(root)
    assert jb and jb[0]["severity"] == "🔴", lines
    assert "Register fehlt" == jb[0]["befund_typ"], jb
    shutil.rmtree(root, ignore_errors=True)


def test_c22_entkerntes_register_ist_rot():
    root = _c22_root([_c22_zeile("PARK-01", "geparkt", ["docs/a.md"])])
    _write(root + "/docs/a.md", "x\n")
    lines, jb = _c22(root)
    assert any(b["befund_typ"] == "Register-Struktur-Defekt" for b in jb), lines
    shutil.rmtree(root, ignore_errors=True)


def test_c22_unbekannter_status_ist_strukturdefekt():
    zeilen = _c22_drei_gueltige()
    zeilen.append(_c22_zeile("PARK-04", "vielleicht", ["docs/a.md"]))
    root = _c22_root(zeilen)
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    assert any("vielleicht" in b["beschreibung"] for b in jb), lines
    shutil.rmtree(root, ignore_errors=True)


def test_c22_fundort_ohne_backtick_pfad_ist_strukturdefekt():
    # Ein Eintrag, den keine Maschine nachprüfen kann, darf nicht still grün sein.
    zeilen = _c22_drei_gueltige()
    zeilen.append("| PARK-04 | X | W-TEST-1 | irgendwo im Bauplan | geparkt | T |\n")
    root = _c22_root(zeilen)
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    assert any("kein Fundort-Pfad" in b["beschreibung"] for b in jb), lines
    shutil.rmtree(root, ignore_errors=True)


def test_c22_prosa_backticks_zaehlen_nicht_als_pfad():
    # `start→status→collect` u.ä. sind Prosa, keine Datei — sonst wäre jeder
    # erklärende Backtick ein fehlender Fundort (Falsch-Rot).
    zeilen = _c22_drei_gueltige()
    zeilen.append("| PARK-04 | Automat `start→status→collect` | W-TEST-1 | "
                  "`docs/a.md` (Feld `run_marker`) | geparkt | T |\n")
    root = _c22_root(zeilen)
    for rel in ("docs/a.md", "docs/b.md", "docs/c.md"):
        _write(root + "/" + rel, "x\n")
    lines, jb = _c22(root)
    assert not jb, f"Prosa-Backticks dürfen keinen Fundort-Fehler erzeugen: {lines}"
    shutil.rmtree(root, ignore_errors=True)


# Check 7 (Skill-Source-vs-Cache-Sync) ist mit W-ABBAU-9 (#941) entfallen —
# es gibt keinen Plugin-Cache; die fuenf check_7-Tests sind mit ihm entfernt.


def test_check7_entfallen_nummer_frei():
    """W-ABBAU-9: Check 7 ist weder registriert noch im Default, die
    Nummer bleibt frei (kein Umnummerieren); ks_paths kennt keinen Cache."""
    import ks_paths
    assert 7 not in hc.CHECKS and 7 not in hc.DEFAULT_CHECKS
    assert 8 in hc.CHECKS and hc.DEFAULT_CHECKS[3:5] == [6, 8]
    assert not hasattr(hc, "check_7") and not hasattr(hc, "SKILL_CACHE_ROOTS")
    assert not hasattr(ks_paths, "plugin_skill_cache_roots")


def test_check10_liest_repo_skills_ohne_plugin(monkeypatch):
    """W-ABBAU-9B: Check 10 liest die Skills aus Repo-`.claude/skills`, nicht aus
    einem Plugin-Ordner; der Override heisst KS_CLAUDE_SKILL_ROOT."""
    import ks_paths
    monkeypatch.delenv("KS_CLAUDE_SKILL_ROOT", raising=False)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
    assert ks_paths.claude_skill_root() == repo + "/.claude/skills"
    assert hc.SKILL_SOURCE_ROOT == ks_paths.claude_skill_root()
    assert "plugins" not in hc.SKILL_SOURCE_ROOT
    monkeypatch.setenv("KS_CLAUDE_SKILL_ROOT", "X:/anders/skills")
    assert ks_paths.claude_skill_root() == "X:/anders/skills"

def _c15_root(bauplaene=None, locks=None,
              claude="", kernel="",
              prompts=None, aktiv_md="", mod_configs=None):
    root = tempfile.mkdtemp(prefix="hc15_")
    for sub in (_REL_VORHABEN + "/bau-system/1500-t", "regeln", "agents",
                "prompts/_archive", "prompts/blocks"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    for name, text in (bauplaene or {}).items():
        _w(root + ("/" + _REL_VORHABEN + "/bau-system/1500-t/") + name, text)
    _w(root + "/AGENTS.md", claude + kernel)
    for rel, text in (prompts or {}).items():
        path = root + "/prompts/" + rel
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _w(path, text)
    if aktiv_md:
        _w(root + "/prompts/AKTIV.md", aktiv_md)
    for block, src in (mod_configs or {}).items():
        os.makedirs(root + "/prompts/blocks/" + block, exist_ok=True)
        _w(root + "/prompts/blocks/" + block + "/_mod_config_default.yaml",
           "source_persona_file: " + src + "\n")
    return root


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)


# --- SYS-SKILL-SKRIPT-01 W4b-4: Check 20, zweite Quellenart (Modul-Docstrings) ---

def _c20_pyroot(**dateien):
    """Temp-Repo mit scripts/<name>.py; Wert = Modul-Docstring (None = ohne)."""
    root = tempfile.mkdtemp(prefix="hygC20_py_", dir=os.environ.get("KS_TEST_TMP") or None)
    os.makedirs(os.path.join(root, "scripts"), exist_ok=True)
    for name, doc in dateien.items():
        with open(os.path.join(root, "scripts", name + ".py"), "w", encoding="utf-8") as f:
            f.write(('"""' + doc + '"""\n') if doc is not None else "x = 1\n")
    return root


def test_c20_docstring_ohne_vertragsquelle_flagged():
    # Schritt-fuer-Schritt im Modul-Docstring OHNE Zeiger -> Nacherzaehlung.
    root = _c20_pyroot(treiber="Treiber.\n\nFaehrt Schritt 1, dann Schritt 2, dann Schritt 3.")
    _, jb = hc.check_20({}, repo_root=root,
                        docstring_files=("scripts/treiber.py",))
    assert len(jb) == 1, f"Docstring ohne Vertragsquelle muss flaggen: {jb}"
    assert jb[0]["befund_typ"] == "Re-Kodierung-Docstring"


def test_c20_docstring_mit_vertragsquelle_ist_clean():
    # Derselbe Text MIT Zeiger auf die Vertragsquelle -> Verweis, kein Befund.
    root = _c20_pyroot(treiber="Treiber.\n\nFaehrt Schritt 1, dann Schritt 2, dann Schritt 3.\n"
                               "Vertrag: regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md Phase CLAIM.")
    _, jb = hc.check_20({}, repo_root=root,
                        docstring_files=("scripts/treiber.py",))
    assert not jb, f"Zeiger auf die Vertragsquelle muss clean sein: {jb}"


def test_c20_fehlender_traeger_ist_befund_kein_stilles_continue():
    # Der Docstring-Zweig meldet einen verschwundenen Choreo-Traeger als Befund,
    # nicht still.
    root = _c20_pyroot()   # leeres scripts/
    _, jb = hc.check_20({}, repo_root=root,
                        docstring_files=("scripts/gibtsnicht.py",))
    assert len(jb) == 1 and jb[0]["befund_typ"] == "TRAEGER-FEHLT", jb


def test_c20_docstring_wurzel_kommt_aus_registry():
    """Audit-Auflage Runde 2: der geprüfte Baum kommt aus `R["MAIN_ROOT"]`.

    Nachbar-Check 21 loest seine Skript-Dateien ueber dieselbe Registry-Angabe
    auf. Zoege Check 20 den Baum stattdessen aus dem Standort der eigenen
    Datei, pruefte er bei `--main-root` einen anderen Bestand als sein Nachbar.
    """
    root = _c20_pyroot(treiber="Treiber.\n\nFaehrt Schritt 1, Schritt 2, Schritt 3.")
    # KEIN repo_root — die Wurzel muss aus der Registry kommen.
    _, jb = hc.check_20({"MAIN_ROOT": root},
                        docstring_files=("scripts/treiber.py",))
    assert len(jb) == 1 and jb[0]["befund_typ"] == "Re-Kodierung-Docstring", (
        f"die Wurzel muss aus R['MAIN_ROOT'] stammen: {jb}")


def test_c20_docstring_exitprosa_wird_bewusst_NICHT_gemeldet():
    """Hans-Entscheid 2026-08-27: Fall 3 ist fuer Docstrings gestrichen.

    Dieser Test haelt die LUECKE fest, nicht eine Faehigkeit — damit niemand
    sie fuer einen Bug haelt und still wieder zubaut, ohne die Messung zu
    kennen (drei Abgrenzungsversuche, alle gescheitert; Begruendung im
    Modul-Kopf von hygiene_checks.py). Die Skill-Haelfte, fuer die die Regel
    scharf war, ist mit W-ABBAU-9 (#941) entfallen.
    """
    doc = (
        "Treiber.\n\n"
        "Bei Erfolg exit 0, bei Konflikt exit 2, bei IO-Fehler exit 3."
    )
    root = _c20_pyroot(treiber=doc)
    _, jb = hc.check_20({}, repo_root=root,
                        docstring_files=("scripts/treiber.py",))
    assert not jb, (
        "Fall 3 ist fuer Docstrings bewusst gestrichen — meldet er wieder, "
        f"wurde die Entscheidung ohne die Messung umgedreht: {jb}")


def test_c20_gruenzeile_nennt_beide_quellenarten():
    # W4b-4 T2: ein Waechter, der ueber eine leere Menge gruen meldet, ist
    # derselbe Fehler wie ein grundlos roter. Die Gruen-Zeile muss sagen, WAS
    # geprueft wurde — sonst wandert der tote Gruen-Zustand nur mit um.
    root = _c20_pyroot(treiber="Treiber. Vertrag: regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md.")
    lines, jb = hc.check_20({}, repo_root=root, docstring_files=("scripts/treiber.py",))
    assert not jb, jb
    text = "\n".join(lines)
    assert "Modul-Docstring(s)" in text, text
    assert "treiber.py" in text, "die Gruen-Zeile muss den geprueften Traeger nennen: " + text


# --- Check 2 (Delegation an regeln_index) ----------------------------------

def _c2_root(index_text, dateien):
    root = tempfile.mkdtemp(prefix="hc2_")
    os.makedirs(root + "/regeln", exist_ok=True)
    _w(root + "/regeln/MEMORY.md", index_text)
    for name, text in dateien.items():
        _w(root + "/regeln/" + name, text)
    return root


def _c2_kopf(name):
    return "---\nname: %s\ndescription: eine Beschreibung\n---\n\nText\n" % name


@pytest.fixture
def _ohne_erzeugen(monkeypatch):
    """Diese Tests pruefen den Abgleich auf handgeschriebenen Baeumen, nicht das Erzeugen (W2-E2)."""
    import regeln_index
    monkeypatch.setattr(regeln_index, "stelle_erzeugnisse_bereit", lambda: False)


@pytest.mark.usefixtures("_ohne_erzeugen")
def test_c2_gruen_wenn_index_und_dateien_passen():
    root = _c2_root("# Index\n\n- [A](feedback_a.md) — hook\n",
                    {"feedback_a.md": _c2_kopf("feedback_a")})
    lines, jb = hc.check_2(hc._roots(root))
    assert any("🟢" in l for l in lines), lines
    assert not jb


@pytest.mark.usefixtures("_ohne_erzeugen")
def test_c2_rot_wenn_datei_ohne_index_zeile():
    """Mutations-Probe: Index-Zeile entfernen -> Befund."""
    root = _c2_root("# Index\n", {"feedback_a.md": _c2_kopf("feedback_a")})
    lines, jb = hc.check_2(hc._roots(root))
    assert any("🟡" in l for l in lines), lines
    assert jb and jb[0]["befund_typ"] == "Fehlt-im-Index", jb


@pytest.mark.usefixtures("_ohne_erzeugen")
def test_c2_rot_wenn_index_auf_fehlende_datei_zeigt():
    root = _c2_root("# Index\n\n- [Weg](feedback_weg.md) — hook\n", {})
    lines, jb = hc.check_2(hc._roots(root))
    assert jb and any(e["befund_typ"] == "Tote-Index-Zeile" for e in jb), jb


@pytest.mark.usefixtures("_ohne_erzeugen")
def test_c2_nutzt_den_uebergebenen_root_nicht_die_repo_wurzel():
    """Audit-Auflage: regeln_index bindet REGELN/INDEX beim Import fest an die
    eigene Repo-Wurzel. Ohne Umbiegen prueft Check 2 bei --main-root still den
    falschen Baum. Dieser Test haelt Umbiegung UND Rueckstellung fest."""
    import regeln_index
    vorher_regeln, vorher_index = regeln_index.REGELN, regeln_index.INDEX
    root = _c2_root("# Index\n", {"feedback_nur_hier.md": _c2_kopf("x")})
    lines, jb = hc.check_2(hc._roots(root))
    assert jb and "feedback_nur_hier.md" in jb[0]["datei"], jb
    assert regeln_index.REGELN == vorher_regeln
    assert regeln_index.INDEX == vorher_index


def test_c2_harter_abbruch_ist_rot_kein_stilles_gruen():
    """Fail-closed: fehlt MEMORY.md ganz und sind die Quellen nicht da, kann nichts erzeugt werden
    (W2-E2: ErzeugnisFehler mit dem Quellnamen). Das MUSS ein 🔴-Befund sein, kein stilles 'uebersprungen'."""
    root = tempfile.mkdtemp(prefix="hc2x_")
    os.makedirs(root + "/regeln", exist_ok=True)
    lines, jb = hc.check_2(hc._roots(root))
    assert any("🔴" in l for l in lines), lines
    assert jb and jb[0]["befund_typ"] == "Quelle-fehlt", jb
    assert jb[0]["severity"] == "🔴", jb
    assert not any("🟢" in l for l in lines), lines


# --- Check 3 ---------------------------------------------------------------

def test_c3_gruen_wenn_verweis_existiert():
    root = _c15_root(kernel="Detail: `regeln/feedback_da.md`\n")
    _w(root + "/regeln/feedback_da.md", "x")
    lines, jb = hc.check_3(hc._roots(root))
    assert any("🟢" in l for l in lines), lines


def test_c3_rot_wenn_verweis_ins_leere_zeigt():
    """Mutations-Probe: Datei entfernen -> Befund."""
    root = _c15_root(kernel="Detail: `regeln/feedback_weg.md`\n")
    lines, jb = hc.check_3(hc._roots(root))
    assert any("🟡" in l for l in lines), lines
    assert jb and jb[0]["befund_typ"] == "Toter-Verweis", jb


def test_c3_liest_agents_md():
    root = _c15_root(claude="siehe `regeln/feedback_nurclaude.md`\n", kernel="")
    lines, jb = hc.check_3(hc._roots(root))
    assert jb and "feedback_nurclaude.md" in jb[0]["beschreibung"], jb


def _c3_git_root(dateien):
    """Temp-Repo mit versionierten Dateien {rel: text} (W-RK-5: Check 3 liest den Git-Stand)."""
    root = tempfile.mkdtemp(prefix="hc3git_")
    for rel, text in dateien.items():
        _w(root + "/" + rel, text)
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    return root


def test_c3_alt_ort_meldet_flachen_verweis_auf_datei_im_ordner():
    """W-RK-5 E1: in der lebenden Zone zeigt `regeln/x.md` flach, die Datei liegt aber im Lage-Ordner."""
    root = _c3_git_root({
        "AGENTS.md": "Kern\n", "regeln/lage-a/x.md": "---\nname: x\n---\n",
        "docs/rules/r.md": "Siehe `regeln/x.md`.\n",
        _REL_VORHABEN + "/alt.md": "Geschichte: `regeln/x.md`.\n"})
    lines, jb = hc.check_3(hc._roots(root))
    assert any("Alt-Ort" in l and "🟡" in l for l in lines), lines
    assert [b["datei"] for b in jb if b["befund_typ"] == "Alt-Ort"] == ["docs/rules/r.md"], jb


def test_c3_alt_ort_gruen_ohne_alten_verweis():
    root = _c3_git_root({
        "AGENTS.md": "Kern\n", "regeln/lage-a/x.md": "---\nname: x\n---\n",
        "docs/rules/r.md": "Siehe `regeln/lage-a/x.md`.\n"})
    lines, jb = hc.check_3(hc._roots(root))
    assert any("Alt-Ort" in l and "🟢" in l for l in lines), lines
    assert not jb, jb


def test_c3_namensform_im_kern_muss_dateiname_im_repo_sein():
    root = _c3_git_root({
        "AGENTS.md": "Regel `da.md` und `weg.md`.\n", "regeln/da.md": "x"})
    lines, jb = hc.check_3(hc._roots(root))
    assert [b["befund_typ"] for b in jb] == ["Toter-Name"], jb
    assert "weg.md" in jb[0]["beschreibung"], jb


def test_c3_toter_relativer_link_unter_regeln_ist_befund():
    """Dauer-Absicherung: ein relativer Link in einer Regel-Datei ohne Ziel meldet Check 3."""
    root = _c3_git_root({
        "AGENTS.md": "Kern\n", "regeln/lage-a/x.md": "Siehe [Kern](../../AGENTS.md) und [weg](../weg.md).\n"})
    lines, jb = hc.check_3(hc._roots(root))
    assert [b["befund_typ"] for b in jb] == ["Toter-Link"], jb
    assert jb[0]["datei"] == "regeln/lage-a/x.md" and "../weg.md" in jb[0]["beschreibung"], jb


# --- Check 5 ---------------------------------------------------------------

_AKTIV_TABELLE = (
    "# Aktive Personas\n\n"
    "| Persona | Datei | Lader |\n"
    "|---|---|---|\n"
    "| Test | `{datei}` | `x.py` |\n"
)


def test_c5_gruen_wenn_index_datei_existiert():
    root = _c15_root(aktiv_md=_AKTIV_TABELLE.format(datei="Da_v1.md"),
                     prompts={"Da_v1.md": "x"})
    lines, jb = hc.check_5(hc._roots(root))
    assert any("🟢" in l for l in lines), lines


def test_c5_rot_wenn_index_auf_archiv_zeigt():
    """Mutations-Probe: Datei nach <Archiv>/ schieben -> Befund."""
    root = _c15_root(aktiv_md=_AKTIV_TABELLE.format(datei="Alt_v1.md"),
                     prompts={_ARCHIV_ORDNER + "/Alt_v1.md": "x"})
    lines, jb = hc.check_5(hc._roots(root))
    assert any("🟡" in l for l in lines), lines
    assert jb and jb[0]["befund_typ"] == "AKTIV-Filesystem-Drift", jb


def test_c5_chronik_prosa_zaehlt_nicht_als_aktiv_liste():
    """Fehlalarm-Probe: eine Backtick-Nennung im Fliesstext ist keine Index-Zeile."""
    md = (_AKTIV_TABELLE.format(datei="Da_v1.md")
          + ("\nHinweis: `Alt_v9.md` liegt seit W-X in `prompts/" + _ARCHIV_ORDNER + "/`.\n"))
    root = _c15_root(aktiv_md=md, prompts={"Da_v1.md": "x", _ARCHIV_ORDNER + "/Alt_v9.md": "x"})
    lines, jb = hc.check_5(hc._roots(root))
    assert any("🟢" in l for l in lines), lines


def test_c5_routing_schluessel_mit_baukasten_konfig_ist_kein_toter_pfad():
    """Fehlalarm-Probe: Lader-Konstante ohne Datei, aber mit Mod-Konfig -> gruen."""
    root = _c15_root(aktiv_md=_AKTIV_TABELLE.format(datei="Da_v1.md"),
                     prompts={"Da_v1.md": "x"},
                     mod_configs={"regie": "creative_regie_v14.md"})
    _w(root + "/regie_sidebar_stream.py",
       '_REGIE_PERSONA_FILE = "creative/creative_regie_v14.md"\n')
    lines, jb = hc.check_5(hc._roots(root))
    assert any("🟢" in l for l in lines), lines


def test_c5_rot_wenn_lader_weder_datei_noch_konfig_hat():
    """Mutations-Probe: Mod-Konfig weglassen -> 🔴."""
    root = _c15_root(aktiv_md=_AKTIV_TABELLE.format(datei="Da_v1.md"),
                     prompts={"Da_v1.md": "x"})
    _w(root + "/regie_sidebar_stream.py",
       '_REGIE_PERSONA_FILE = "creative/creative_regie_v14.md"\n')
    lines, jb = hc.check_5(hc._roots(root))
    assert any("🔴" in l for l in lines), lines
    assert jb and jb[0]["befund_typ"] == "Loader-Filesystem-Drift", jb


def test_c5_fehlende_aktiv_md_ist_skip_kein_crash():
    root = _c15_root()
    lines, jb = hc.check_5(hc._roots(root))
    assert any("übersprungen" in l for l in lines), lines
    assert not jb


# --- SYS-BETRIEBSBELEG-01 E2-leicht: Check 24 Ziel-Abnahme (Kern steht) ------

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _c24_plan(zeilen, extra="", ziel=None, vorspann=""):
    """Bauplan mit Hans-Übersicht-Tabelle (Anker-Form). zeilen = [(notw, status)]."""
    t = ("# BAUPLAN — Test\n\n" + vorspann + "## Hans-Übersicht\n\n"
         "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
         "|---|---|---|---|\n")
    for i, (notw, st) in enumerate(zeilen, start=1):
        t += f"| W-{i} | tut was | {notw} | {st} |\n"
    t += "\n**Stand-Phase:** x\n\n"
    if ziel is not None:
        t += ziel + "\n\n"
    return t + extra


def _c24_root(plaene):
    root = tempfile.mkdtemp(prefix="c24_").replace("\\", "/")
    for rel, text in plaene.items():
        _write(os.path.join(root, rel), text)
    return root


def _c24_run(plaene):
    root = _c24_root(plaene)
    try:
        R = hc._roots(root)
        return hc.check_24(R, hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"]))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _typen(jb):
    return sorted(b["befund_typ"] for b in jb)


def test_c24_klasse_a_ohne_wellen_tabelle():
    bw = hc.c24_bewerte("# BAUPLAN\n\n| Welle | Status |\n|---|---|\n| W-1 | ✅ |\n")
    assert bw["zustand"] == "nicht-auswertbar" and bw["klasse"] == "a", bw


def test_c24_tabelle_im_code_block_zaehlt_nicht():
    text = "```\n" + _c24_plan([("muss", "✅")]) + "```\n"
    bw = hc.c24_bewerte(text)
    assert bw["klasse"] == "a", bw


def test_c24_klasse_b_fremder_marker_mit_zeile():
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅"), ("soll", "❌ verworfen")]))
    assert bw["klasse"] == "b", bw
    assert bw["erste_zeile"] == 8 and "❌ verworfen" in bw["detail"], bw


def test_c24_klasse_b_fremdes_notwendigkeit_wort():
    bw = hc.c24_bewerte(_c24_plan([("muss (Teil 1)", "✅")]))
    assert bw["klasse"] == "b", bw


def test_c24_klasse_c_keine_muss_zeile():
    bw = hc.c24_bewerte(_c24_plan([("soll", "✅"), ("—", "📋")]))
    assert bw["klasse"] == "c", bw


def test_c24_klasse_e_zwei_ziel_zeilen():
    text = _c24_plan([("muss", "✅")], ziel="**Ziel-Abnahme:** offen\n\n**Ziel-Abnahme:** ja")
    bw = hc.c24_bewerte(text)
    assert bw["klasse"] == "e", bw


def test_c24_klasse_e_unlesbarer_wert():
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], ziel="**Ziel-Abnahme:** vielleicht"))
    assert bw["klasse"] == "e" and "unlesbar" in bw["detail"], bw


def test_c24_kern_offen_ist_kein_befund():
    lines, jb = _c24_run({_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_A.md":
                          _c24_plan([("muss", "✅"), ("muss", "🔜")])})
    assert jb == [], jb
    assert "🟢" in lines[0] and "1 Kern offen" in lines[0], lines[0]


def test_c24_geparktes_muss_haelt_kern_offen():
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅"), ("muss", "⏸ Park")]))
    assert bw["zustand"] == "kern-offen", bw


def test_c24_kern_steht_ohne_zeile_meldet_fehlt():
    lines, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan([("muss", "✅"), ("soll", "📋")])})
    assert _typen(jb) == ["Ziel-Abnahme-fehlt"], jb
    assert jb[0]["datei"] == (_REL_VORHABEN + "/BAUPLAN_X.md") and jb[0]["severity"] == "🟡", jb[0]
    assert "🟡 1 Befund(e)" in lines[0], lines[0]


def test_c24_wert_offen_meldet_fehlt():
    _l, jb = _c24_run({_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X.md":
                       _c24_plan([("muss", "✅")], ziel="**Ziel-Abnahme:** offen — fällig, sobald …")})
    assert _typen(jb) == ["Ziel-Abnahme-fehlt"], jb
    assert jb[0]["zeile"] is not None, jb[0]


def test_c24_nicht_erhoben_mit_grund_ist_quittung_kein_befund():
    lines, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅")], ziel="**Ziel-Abnahme:** nicht erhoben · Grund: vor Einführung "
                               "von Check 24 abgeschlossen (2026-09-24)")})
    assert jb == [], jb
    assert "1 quittiert (nicht erhoben)" in lines[1], lines[1]


def test_c24_nicht_erhoben_ohne_grund_meldet():
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅")], ziel="**Ziel-Abnahme:** nicht erhoben")})
    assert _typen(jb) == ["Ziel-Abnahme-ohne-Beleg"], jb


def test_c24_ja_mit_beleg_und_passender_zahl_ist_gruen():
    lines, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅"), ("kann", "✅"), ("soll", "⏸ Park")],
        ziel="**Ziel-Abnahme:** ja · nach ✅ 2 · Beleg: Lauf 2026-09-24 grün")})
    assert jb == [], jb
    assert "1 abgenommen" in lines[1], lines[1]


def test_c24_ja_ohne_beleg_meldet_ohne_beleg():
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅")], ziel="**Ziel-Abnahme:** ja · nach ✅ 1 · Beleg: ")})
    assert _typen(jb) == ["Ziel-Abnahme-ohne-Beleg"], jb


def test_c24_weitere_haken_welle_macht_abnahme_veraltet():
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅"), ("soll", "✅")],
        ziel="**Ziel-Abnahme:** teilweise · nach ✅ 1 · Beleg: siehe PROT")})
    # W4-E2 meldet zusätzlich: `teilweise` ohne Hans-Entscheid (gleiche Zeile).
    assert _typen(jb) == ["Ziel-Abnahme-veraltet",
                          "verfehlt-ohne-Hans-Entscheid"], jb


def test_c24_ja_ohne_nach_zahl_ist_veraltet():
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan(
        [("muss", "✅")], ziel="**Ziel-Abnahme:** nein · Beleg: Messung fehlt")})
    # W4-E2 meldet zusätzlich: `nein` ohne Hans-Entscheid (gleiche Zeile).
    assert _typen(jb) == ["Ziel-Abnahme-veraltet",
                          "verfehlt-ohne-Hans-Entscheid"], jb


def test_c24_offenes_muss_in_spaeterer_tabelle_verhindert_falsch_gruen():
    extra = ("## Detail\n\n| Etappe | notwendigkeit | Status |\n|---|---|---|\n"
             "| E-1 | muss | 🔜 |\n")
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], extra=extra))
    assert bw["zustand"] == "kern-offen", bw


def test_c24_ausreisser_spaeterer_tabelle_ignoriert_und_gezaehlt():
    extra = ("## Detail\n\n| Etappe | notwendigkeit | Status |\n|---|---|---|\n"
             "| E-1 | muss | ❌ verworfen |\n| E-2 | muss | ✅ |\n")
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], extra=extra))
    assert bw["zustand"] == "kern-steht" and bw["ignoriert"] == 1, bw
    assert bw["muss_gesamt"] == 2, bw
    lines, _jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan([("muss", "✅")], extra=extra)})
    assert any("Ignorierte Zeilen" in ln and "(1)" in ln for ln in lines), lines


def test_c24_sammel_befund_nicht_auswertbar_nie_still_gruen():
    lines, jb = _c24_run({
        # W-ABBAU-6: Stand-Kopf hält A in alter Form (neue Form lässt Check 24 aus).
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_A.md": "# ohne Tabelle\n\n**Stand:** 2026-10-01\n",
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_B.md": _c24_plan([("muss", "❓")]),
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_C.md": _c24_plan([("soll", "✅")]),
    })
    sammel = [b for b in jb if b["befund_typ"] == "Bauplan-nicht-auswertbar"]
    assert len(sammel) == 1 and len(jb) == 1, jb
    s = sammel[0]
    assert s["datei"] is None and s["severity"] == "🟡", s
    assert "3 von 3" in s["beschreibung"] and "a=1 · b=1 · c=1" in s["beschreibung"], s
    for rel in ("BAUPLAN_A.md", "BAUPLAN_B.md", "BAUPLAN_C.md"):
        assert rel in s["context"], s["context"]
    assert "🟡" in lines[0] and "3 nicht auswertbar" in lines[0], lines[0]
    assert any("Klasse b (1)" in ln for ln in lines), lines


def test_c24_archiv_und_prev_fallen_raus():
    _l, jb = _c24_run({
        _REL_VORHABEN + "/bau-system/1500-t/" + _ARCHIV_ORDNER + "/BAUPLAN_ALT.md": "# ohne Tabelle\n",
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_Y.prev.md": "# ohne Tabelle\n",
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_Z.md": _c24_plan([("muss", "🔜")]),
    })
    assert jb == [], jb


def test_c24_leere_plan_menge_ist_befund_kein_gruen():
    lines, jb = _c24_run({})
    assert _typen(jb) == ["Bauplan-Menge-leer"], jb
    assert "🟢" not in lines[0], lines[0]


def test_c24_glob_menge_gleich_session_label():
    import session_label
    assert hc.C24_BAUPLAN_GLOBS == tuple(session_label._BAUPLAN_GLOBS)


def test_c24_zu_kurze_zeile_erste_tabelle_ist_klasse_b():
    """Audit R1 #1: eine Zeile mit zu wenig Zellen wird nie still verworfen."""
    text = _c24_plan([("muss", "✅")]).replace(
        "| W-1 | tut was | muss | ✅ |\n", "| W-1 | tut was | muss | ✅ |\n| W-2 | kurz |\n")
    bw = hc.c24_bewerte(text)
    assert bw["klasse"] == "b" and bw["erste_zeile"] == 8, bw
    assert "zu wenig Zellen" in bw["detail"], bw


def test_c24_zu_kurze_zeile_spaetere_tabelle_wird_ignoriert_gezaehlt():
    extra = ("## Detail\n\n| Etappe | notwendigkeit | Status |\n|---|---|---|\n"
             "| E-1 | muss |\n")
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], extra=extra))
    assert bw["zustand"] == "kern-steht" and bw["ignoriert"] == 1, bw


def test_c24_wert_muss_exakt_sein():
    """Audit R1 #2: `ja?` / `ja/vielleicht` sind unlesbar (Klasse e)."""
    for wert in ("ja?", "ja/vielleicht", "offenbar", "nein!"):
        bw = hc.c24_bewerte(_c24_plan([("muss", "✅")],
                                      ziel=f"**Ziel-Abnahme:** {wert} · nach ✅ 1 · Beleg: x"))
        assert bw["klasse"] == "e", (wert, bw)
    for zeile in ("**Ziel-Abnahme:** ja · nach ✅ 1 · Beleg: x",
                  "**Ziel-Abnahme:** offen",
                  "**Ziel-Abnahme:** offen — fällig, sobald alle muss-Wellen ✅ sind",
                  "**Ziel-Abnahme:** nicht erhoben · Grund: y"):
        bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], ziel=zeile))
        assert bw["zustand"] == "kern-steht", (zeile, bw)


def test_c24_status_mit_zwei_markern_ist_ungueltig():
    """Audit R1 #3: Status-Zelle muss mit GENAU einem Marker beginnen."""
    for st in ("✅ 🔜", "✅✅", "🔜 später ✅"):
        bw = hc.c24_bewerte(_c24_plan([("muss", st)]))
        assert bw["klasse"] == "b", (st, bw)
    extra = ("## Detail\n\n| Etappe | notwendigkeit | Status |\n|---|---|---|\n"
             "| E-1 | muss | ✅ 📋 |\n")
    bw = hc.c24_bewerte(_c24_plan([("muss", "✅")], extra=extra))
    assert bw["zustand"] == "kern-steht" and bw["ignoriert"] == 1, bw
    assert hc.c24_bewerte(_c24_plan([("muss", "✅️")]))["zustand"] == "kern-steht"  # VS16


def test_c24_tilde_zaun_tabelle_zaehlt_nicht():
    """Audit R2 #1: eine Tabelle nur in einem ~~~-Zaun ist ein Beispiel →
    nicht auswertbar (a), nie kern-steht (Zaun-Helfer wie Check 23)."""
    for zaun in ("~~~", "~~~~ markdown", "````"):
        z = zaun.split()[0]
        text = zaun + "\n" + _c24_plan([("muss", "✅")]) + z + "\n"
        bw = hc.c24_bewerte(text)
        assert bw["zustand"] == "nicht-auswertbar" and bw["klasse"] == "a", (zaun, bw)


def test_c24_ziel_zeile_im_tilde_zaun_zaehlt_nicht():
    text = _c24_plan([("muss", "✅")], ziel="**Ziel-Abnahme:** offen",
                     extra="~~~\n**Ziel-Abnahme:** ja · nach ✅ 1 · Beleg: Beispiel\n~~~\n")
    bw = hc.c24_bewerte(text)
    assert bw["zustand"] == "kern-steht" and bw["ziel"]["wert"] == "offen", bw


def test_c24_backtick_zaun_schliesst_nicht_mit_tilde():
    """CommonMark: nur gleiche Zaunart (Länge ≥ öffnende) schließt."""
    text = "```\n~~~\n" + _c24_plan([("muss", "✅")]) + "```\n"
    assert hc.c24_bewerte(text)["klasse"] == "a"


def test_c24_registriert_default_und_dispatch_tupel():
    """Check 24 ist registriert, im Default und in _run_hygiene verdrahtet."""
    assert hc.CHECKS[24] is hc.check_24 and 24 in hc.DEFAULT_CHECKS
    root = _c24_root({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan([("muss", "✅")])})
    try:
        lines, befunde, had_error = hc._run_hygiene(root, [24])
        assert had_error is False, lines
        assert lines[0].startswith(hc.C24_KOPF), lines
        assert [b["befund_typ"] for b in befunde] == ["Ziel-Abnahme-fehlt"], befunde
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_dispatch_falle_nicht_verdrahteter_check_ist_laut():
    """Dispatch-Falle (Wurzel-Fix): ein in CHECKS registrierter, im Dispatch
    nicht verdrahteter Check erzeugt eine CHECK-FEHLER-Zeile + had_error —
    statt still Zeilen/Befunde des vorigen Checks doppelt anzuhängen."""
    root = _c24_root({_REL_VORHABEN + "/BAUPLAN_X.md": _c24_plan([("muss", "✅")])})
    hc.CHECKS[99] = hc.check_24
    try:
        l24, b24, _e = hc._run_hygiene(root, [24])
        lines, befunde, had_error = hc._run_hygiene(root, [24, 99])
        assert had_error is True, lines
        assert any(ln.startswith("Check 99 — ⚠ CHECK-FEHLER") and "nicht verdrahtet" in ln
                   for ln in lines), lines
        assert len(befunde) == len(b24), befunde
        assert sum(1 for ln in lines if ln.startswith(hc.C24_KOPF)) == 1, lines
    finally:
        del hc.CHECKS[99]
        shutil.rmtree(root, ignore_errors=True)


# --- SYS-ZIELFADEN-01 W4-E1/E2: Prüftermin + Hans-Entscheid (Check 24) ------

_C24_ZK = "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"


def _c24_zk_plan(abnahme=("offen",), termin="2020-01-01", karte=True):
    """Plan mit Wellen-Tabelle (Kern offen) + Ziel-Karte mit Prüftermin-Zeile."""
    t = _c24_plan([("muss", "🔜")])
    for zeile in abnahme:
        t += f"**Ziel-Abnahme:** {zeile}\n\n"
    if karte:
        t += _C24_ZK
        if termin is not None:
            t += f"| **Prüftermin** | {termin} |\n"
        t += "| **Ausgangswert** | 0 |\n\n"
    return t


def test_c24_e1_termin_vorbei_ohne_ablesung_meldet():
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_ZIEL.md": _c24_zk_plan()})
    assert "Prüftermin-überschritten" in _typen(jb), jb
    assert [b["datei"] for b in jb
            if b["befund_typ"] == "Prüftermin-überschritten"] == [_REL_VORHABEN + "/BAUPLAN_ZIEL.md"], jb


def test_c24_e1_am_termin_selbst_und_zukunft_kein_befund():
    text = _c24_zk_plan()
    assert hc.c24_termin_befund(text, "2020-01-01") is None       # am Termin selbst
    assert hc.c24_termin_befund(text, "2020-01-02") is not None   # einen Tag später
    zukunft = _c24_zk_plan(termin="2099-12-31")
    assert hc.c24_termin_befund(zukunft, "2026-10-18") is None
    assert hc.c24_termin_befund(zukunft, "2099-12-31") is None


def test_c24_e1_abgelesene_werte_ohne_befund():
    for abnahme in ("ja · nach ✅ 1 · Beleg: Messung = 0",
                    "teilweise · nach ✅ 1 · Beleg: Messung = 1",
                    "nein · nach ✅ 1 · Beleg: Messung = 5 · Hans-Entscheid: zurückbauen",
                    "nicht erhoben · Grund: vor Einführung von Check 24"):
        text = _c24_zk_plan(abnahme=(abnahme,))
        assert hc.c24_termin_befund(text, "2026-10-18") is None, abnahme


def test_c24_e1_fehlende_mehrfache_unlesbare_ablesung_meldet():
    faelle = {
        "keine Zeile": _c24_zk_plan(abnahme=()),
        "mehrere Zeilen": _c24_zk_plan(abnahme=("offen", "ja · nach ✅ 1 · Beleg: x")),
        "unlesbar": _c24_zk_plan(abnahme=("vielleicht",)),
        "nicht erhoben ohne Grund": _c24_zk_plan(abnahme=("nicht erhoben",)),
        "offen": _c24_zk_plan(abnahme=("offen — fällig, sobald …",)),
    }
    for name, text in faelle.items():
        bef = hc.c24_termin_befund(text, "2026-10-18")
        assert bef is not None and bef[0] == "Prüftermin-überschritten", (name, bef)


def test_c24_e1_meldet_auch_bei_nicht_auswertbarer_tabelle():
    klasse_a = ("## Hans-Übersicht\n\nText.\n\n**Ziel-Abnahme:** offen\n\n"
                + _C24_ZK + "| **Prüftermin** | 2020-01-01 |\n")
    klasse_b = _c24_zk_plan().replace("| muss | 🔜 |", "| muss | ❌ kaputt |")
    for name, text, klasse in (("a", klasse_a, "a"), ("b", klasse_b, "b")):
        assert hc.c24_bewerte(text)["klasse"] == klasse, name
        assert hc.c24_termin_befund(text, "2026-10-18")[0] == \
            "Prüftermin-überschritten", name
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_A.md": klasse_a})
    typen = _typen(jb)
    assert "Prüftermin-überschritten" in typen, jb
    assert "Bauplan-nicht-auswertbar" in typen, jb


def test_c24_e1_prueftermin_im_code_zaun_zaehlt_nicht():
    for zaun in ("```", "~~~"):
        text = (_c24_plan([("muss", "🔜")])
                + "**Ziel-Abnahme:** offen\n\n" + zaun + "\n" + _C24_ZK
                + "| **Prüftermin** | 2020-01-01 |\n" + zaun + "\n")
        assert hc.c24_prueftermin(text) is None, zaun
        assert hc.c24_termin_befund(text, "2026-10-18") is None, zaun


def test_c24_e1_kurzform_ohne_prueftermin_zeile_kein_befund():
    text = (_c24_plan([("muss", "🔜")])
            + "**Ziel-Abnahme:** offen\n\n## Ziel-Karte\n\n"
            + "**Verweis:** Ziel-Karte im Hauptplan · **Kernziele:** Z5, Z7\n")
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_K.md": text})
    assert jb == [], jb


def test_c24_e1_termin_ohne_datum_ist_ein_sammelbefund():
    ohne = _c24_zk_plan(termin="zwei Wochen nach dem Rollout")
    mit = _c24_zk_plan(termin="2099-12-31")
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_OHNE.md": ohne,
                       _REL_VORHABEN + "/BAUPLAN_MIT.md": mit})
    assert _typen(jb) == ["Prüftermin-ohne-Datum"], jb
    assert "1 Bauplan" in jb[0]["beschreibung"], jb[0]
    assert "BAUPLAN_OHNE.md" in jb[0]["context"], jb[0]
    assert "BAUPLAN_MIT.md" not in jb[0]["context"], jb[0]


def test_c24_e1_mehrere_daten_spaetestes_gilt():
    text = _c24_zk_plan(termin="2020-01-01 · 2026-10-07")
    assert hc.c24_prueftermin(text)["datum"] == date(2026, 10, 7)
    assert hc.c24_termin_befund(text, "2026-10-07") is None
    assert hc.c24_termin_befund(text, "2026-10-08") is not None
    # Entscheid-Datum vorn, Termin hinten (BAUPLAN_SYS-REGELSCHRIFT-01-Fall).
    text2 = _c24_zk_plan(termin="2026-10-07 · Termin 2026-11-06")
    assert hc.c24_prueftermin(text2)["datum"] == date(2026, 11, 6)


def test_c24_e2_nein_und_teilweise_ohne_entscheid_melden():
    for wert in ("nein · nach ✅ 1 · Beleg: x", "teilweise · nach ✅ 1 · Beleg: x"):
        bef = hc.c24_entscheid_befund(_c24_zk_plan(abnahme=(wert,)))
        assert bef is not None and bef[0] == "verfehlt-ohne-Hans-Entscheid", (wert, bef)


def test_c24_e2_mit_entscheid_kein_befund():
    for entscheid in ("Hans-Entscheid: nachbessern",
                      "Hans-Entscheid: zurückbauen",
                      "hans-entscheid: ZURÜCKBAUEN",
                      "Hans-Entscheid: zurueckbauen"):
        zeile = f"nein · nach ✅ 1 · Beleg: x · {entscheid}"
        assert hc.c24_entscheid_befund(_c24_zk_plan(abnahme=(zeile,))) is None, entscheid
    assert hc.c24_entscheid_befund(_c24_zk_plan(
        abnahme=("teilweise · Hans-Entscheid: nachbessern",))) is None


def test_c24_e2_ja_und_uebrige_werte_nie():
    for zeile in ("ja · nach ✅ 1 · Beleg: x", "offen",
                  "nicht erhoben · Grund: x"):
        assert hc.c24_entscheid_befund(_c24_zk_plan(abnahme=(zeile,))) is None, zeile


def test_c24_e2_entscheid_in_anderer_zeile_zaehlt_nicht():
    text = (_c24_zk_plan(abnahme=("nein · nach ✅ 1 · Beleg: x",))
            + "Hans-Entscheid: nachbessern\n")
    bef = hc.c24_entscheid_befund(text)
    assert bef is not None and bef[0] == "verfehlt-ohne-Hans-Entscheid", bef


def test_c24_e2_entscheid_nur_hinter_pfeil_zaehlt_nicht():
    hinter = ("nein · nach ✅ 1 · Beleg: x   ← genau 1 Zeile; bei nein/teilweise "
              "zusätzlich · Hans-Entscheid: nachbessern")
    bef = hc.c24_entscheid_befund(_c24_zk_plan(abnahme=(hinter,)))
    assert bef is not None and bef[0] == "verfehlt-ohne-Hans-Entscheid", bef
    vor = "nein · Hans-Entscheid: nachbessern   ← Erläuterung dahinter"
    assert hc.c24_entscheid_befund(_c24_zk_plan(abnahme=(vor,))) is None


def test_c24_e2_laeuft_ohne_ziel_karte_und_ohne_tabelle():
    text = "## Hans-Übersicht\n\n**Ziel-Abnahme:** nein · Beleg: x\n"
    _l, jb = _c24_run({_REL_VORHABEN + "/BAUPLAN_A.md": text})
    assert "verfehlt-ohne-Hans-Entscheid" in _typen(jb), jb


# --- W-GRAPH-E5A-BAU-1: Check 25 Abnahme-Block (Form) ------------------------

_C25_RENO = _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X.md"
_C25_BAU = _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_Y.md"
_C25_KOPFTEXT = "# BAUPLAN — Test\n\nText.\n\n"          # Block beginnt in Zeile 5, Datensatz in 6


def _c25_block(weg=(), **felder):
    f = {"id": "A-1", "sagt": "Es läuft.", "art": "befehl",
         "nachweis": "pytest -q", "zustand": "offen"}
    f.update(felder)
    zeilen = [f"{k}: {v}" for k, v in f.items() if k not in weg]
    return "```abnahme\n" + "\n".join(zeilen) + "\n```\n"


def _c25_plan(block=""):
    return _C25_KOPFTEXT + block


def _c25_tag(tage, uhr="T12:00:00"):
    stichtag = datetime.strptime(hc.C25_STICHTAG, "%Y-%m-%d")
    return (stichtag + timedelta(days=tage)).strftime("%Y-%m-%d") + uhr


def _c25_git(root, *args, datum=None):
    env = dict(hc._git_umgebung())
    if datum:
        env["GIT_AUTHOR_DATE"] = datum
        env["GIT_COMMITTER_DATE"] = datum
    r = subprocess.run(
        ["git", "-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "core.hooksPath=", "-c", "commit.gpgsign=false", *args],
        capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, (args, r.stderr)


@contextlib.contextmanager
def _c25_wurzel(plaene, schritte=None):
    """Temp-Wurzel. Ohne `schritte`: kein Repository. Mit `schritte` =
    [(datum, {rel: text})]: ein Temp-Repository, je Schritt ein Commit."""
    with tempfile.TemporaryDirectory(prefix="c25_", ignore_cleanup_errors=True) as t:
        root = t.replace("\\", "/")
        if schritte is None:
            for rel, text in plaene.items():
                _write(os.path.join(root, rel), text)
        else:
            _c25_git(root, "init", "-q")
            for datum, dateien in schritte:
                for rel, text in dateien.items():
                    _write(os.path.join(root, rel), text)
                _c25_git(root, "add", "-A")
                _c25_git(root, "commit", "-q", "-m", "schritt", datum=datum)
        yield root


def _c25_run(root):
    R = hc._roots(root)
    return hc.check_25(R, hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"]))


def _c25_kein_git_darueber(monkeypatch, root):
    """Die Temp-Wurzel darf nie in einem umgebenden Repository landen."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.path.dirname(root))


def test_c25_registriert_default_und_dispatch_tupel(monkeypatch):
    assert hc.CHECKS[25] is hc.check_25 and 25 in hc.DEFAULT_CHECKS
    assert hc.DEFAULT_CHECKS[-3:] == [25, 26, 27]   # #3299: neuer Beleg-Waechter
    assert hc.C25_NAME == "Abnahme-Block" and hc.C25_KOPF == "Check 25 — Abnahme-Block (Form)"
    with _c25_wurzel({_C25_RENO: _c25_plan(_c25_block())}) as root:
        _c25_kein_git_darueber(monkeypatch, root)
        lines, befunde, had_error = hc._run_hygiene(root, [25])
        assert had_error is False, lines
        assert lines[0].startswith(hc.C25_KOPF), lines
        assert all(b["check_id"] == 25 and b["check_name"] == "Abnahme-Block" for b in befunde)


def test_c25_gueltiger_block_ist_kein_kaputt(monkeypatch):
    with _c25_wurzel({_C25_RENO: _c25_plan(_c25_block())}) as root:
        _c25_kein_git_darueber(monkeypatch, root)
        lines, jb = _c25_run(root)
    assert "Abnahme-Block-kaputt" not in _typen(jb), jb
    assert "1 mit Block · 1 Blöcke · 1 Datensätze" in lines[0], lines[0]


def test_c25_je_form_mangel_genau_ein_gelber_befund_mit_datei_und_zeile(monkeypatch):
    faelle = {
        "pflichtfeld-fehlt": _c25_block(weg=("nachweis",)),
        "art-unbekannt": _c25_block(art="test"),
        "zustand-unbekannt": _c25_block(zustand="fertig"),
        "grund-fehlt": _c25_block(zustand="entfallen"),
    }
    for typ, block in faelle.items():
        with _c25_wurzel({_C25_BAU: _c25_plan(block)}) as root:
            _c25_kein_git_darueber(monkeypatch, root)
            lines, jb = _c25_run(root)
        kaputt = [b for b in jb if b["befund_typ"] == "Abnahme-Block-kaputt"]
        assert len(kaputt) == 1, (typ, jb)
        b = kaputt[0]
        assert b["severity"] == "🟡" and b["datei"] == _C25_BAU and b["zeile"] == 6, (typ, b)
        assert typ in b["beschreibung"] and "A-1" in b["beschreibung"], (typ, b)
        assert lines[0].startswith(hc.C25_KOPF) and "🟡" in lines[0], lines[0]


def test_c25_beispiel_zaeune_zaehlen_nicht(monkeypatch):
    kaputt = _c25_block(zustand="fertig")
    text = _c25_plan(
        "````markdown\n" + kaputt + "````\n\n"
        + kaputt.replace("```abnahme", "```abnahme-beispiel") + "\n")
    with _c25_wurzel({_C25_RENO: text}) as root:
        _c25_kein_git_darueber(monkeypatch, root)
        lines, jb = _c25_run(root)
    assert "Abnahme-Block-kaputt" not in _typen(jb), jb
    assert "0 mit Block · 0 Blöcke · 0 Datensätze" in lines[0], lines[0]


def test_c25_ohne_git_stand_ist_nicht_pruefbar_nie_fehlt_nie_absturz(monkeypatch):
    with _c25_wurzel({_C25_RENO: _c25_plan(), _C25_BAU: _c25_plan()}) as root:
        _c25_kein_git_darueber(monkeypatch, root)
        lines, jb = _c25_run(root)
    assert _typen(jb) == ["Abnahme-Block-Stichtag-nicht-pruefbar"], jb
    b = jb[0]
    assert b["severity"] == "🟡" and b["datei"] is None, b
    assert "nicht prüfbar" in b["beschreibung"], b
    assert "berührt: nicht prüfbar" in lines[0] and "🟡" in lines[0], lines[0]


def test_c25_git_nicht_startbar_ist_nicht_pruefbar(monkeypatch):
    def kein_git(*_a, **_k):
        raise FileNotFoundError("git")
    with _c25_wurzel({_C25_RENO: _c25_plan(_c25_block(art="test"))}) as root:
        monkeypatch.setattr(hc.subprocess, "run", kein_git)
        lines, jb = _c25_run(root)
    assert _typen(jb) == ["Abnahme-Block-Stichtag-nicht-pruefbar", "Abnahme-Block-kaputt"], jb
    assert any("git nicht startbar" in b["beschreibung"] for b in jb), jb


def _c25_szenario(vorspann):
    """Vier Baupläne einer Welt; Rückgabe (schritte, pfade)."""
    p = {k: f"{vorspann}/BAUPLAN_{k}.md" for k in ("VOR", "NACH", "MIT", "AM")}
    alt = _c25_plan("")
    schritte = [
        (_c25_tag(-5), {p["VOR"]: alt, p["NACH"]: alt, p["MIT"]: _c25_plan(_c25_block()),
                        p["AM"]: alt}),
        (_c25_tag(0), {p["AM"]: alt + "Stand-Pflege am Stichtag.\n"}),
        (_c25_tag(3), {p["NACH"]: alt + "Stand-Pflege nach dem Stichtag.\n",
                       p["MIT"]: _c25_plan(_c25_block()) + "Stand-Pflege.\n"}),
    ]
    return schritte, p


def test_c25_git_stand_je_bauplan_nur_nach_stichtag_ohne_block_gemeldet():
    for vorspann in (_REL_VORHABEN + "/bau-system/1500-t", _REL_VORHABEN):
        schritte, p = _c25_szenario(vorspann)
        with _c25_wurzel(None, schritte) as root:
            lines, jb = _c25_run(root)
        assert _typen(jb) == ["Abnahme-Block-fehlt"], (vorspann, jb)
        b = jb[0]
        assert b["datei"] == p["NACH"] and b["zeile"] is None and b["severity"] == "🟡", b
        assert "nach Stichtag" in lines[0] and "berührt: 2 " in lines[0] + " ", lines[0]


def test_c25_plan_nur_vor_dem_stichtag_beruehrt_ist_gruen():
    with _c25_wurzel(None, [(_c25_tag(-5), {_C25_RENO: _c25_plan(),
                                            _C25_BAU: _c25_plan()})]) as root:
        lines, jb = _c25_run(root)
    assert jb == [], jb
    assert "🟢 0 Befunde" in lines[0] and "berührt: 0" in lines[0], lines[0]


def test_c25_commit_am_stichtag_zaehlt_nicht_naechster_tag_schon():
    for tag, uhr, erwartet in ((0, "T23:30:00", []), (0, "T23:59:59", []),
                               (1, "T00:00:00", ["Abnahme-Block-fehlt"]),
                               (1, "T00:30:00", ["Abnahme-Block-fehlt"])):
        with _c25_wurzel(None, [(_c25_tag(-5), {_C25_RENO: _c25_plan()}),
                                (_c25_tag(tag, uhr),
                                 {_C25_RENO: _c25_plan() + "x\n"})]) as root:
            _l, jb = _c25_run(root)
        assert _typen(jb) == erwartet, (tag, uhr, jb)


def test_c25_unterordner_und_fremde_dateien_nach_stichtag_zaehlen_nicht():
    with _c25_wurzel(None, [
            (_c25_tag(-5), {_C25_RENO: _c25_plan(), _REL_VORHABEN + "/bau-system/1500-t/" + _ARCHIV_ORDNER + "/BAUPLAN_ALT.md": "a\n",
                            _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X.prev.md": "a\n"}),
            (_c25_tag(3), {_REL_VORHABEN + "/bau-system/1500-t/" + _ARCHIV_ORDNER + "/BAUPLAN_ALT.md": "b\n",
                           _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X.prev.md": "b\n",
                           "docs/rules/anderes.md": "b\n"})]) as root:
        _l, jb = _c25_run(root)
    assert jb == [], jb


def test_c25_git_sammelaufruf_laeuft_einmal_je_lauf(monkeypatch):
    schritte, _p = _c25_szenario(_REL_VORHABEN + "/bau-system/1500-t")
    schritte2, _p2 = _c25_szenario(_REL_VORHABEN)
    # Commit-Daten müssen monoton laufen: `git log --since` lässt einen zu alten Commit samt Vorfahren aus.
    gemeinsam = [(d, {**dateien, **schritte2[i][1]}) for i, (d, dateien) in enumerate(schritte)]
    assert [d for d, _ in gemeinsam] == [d for d, _ in schritte2]
    with _c25_wurzel(None, gemeinsam) as root:
        aufrufe = []
        echt = subprocess.run

        def zaehler(*a, **k):
            aufrufe.append(a[0])
            return echt(*a, **k)
        monkeypatch.setattr(hc.subprocess, "run", zaehler)
        _lines, jb = _c25_run(root)
    assert len(aufrufe) == 1, aufrufe
    cmd = aufrufe[0]
    assert cmd[:2] == ["git", "-C"] and cmd[2] == root, cmd
    assert "log" in cmd and "--name-only" in cmd, cmd
    folgetag = (datetime.strptime(hc.C25_STICHTAG, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    assert f"--since={folgetag}T00:00:00" in cmd, cmd
    assert len([b for b in jb if b["befund_typ"] == "Abnahme-Block-fehlt"]) == 2, jb


def test_c25_keine_andere_strenge_als_gelb():
    with _c25_wurzel(None, [
            (_c25_tag(-5), {_C25_RENO: _c25_plan(), _C25_BAU: _c25_plan(_c25_block(art="x"))}),
            (_c25_tag(3), {_C25_RENO: _c25_plan() + "y\n"})]) as root:
        _l, jb = _c25_run(root)
    assert _typen(jb) == ["Abnahme-Block-fehlt", "Abnahme-Block-kaputt"], jb
    assert {b["severity"] for b in jb} == {"🟡"}, jb


def test_c25_cli_endet_mit_exit_0_trotz_befunden(monkeypatch):
    with _c25_wurzel({_C25_RENO: _c25_plan(_c25_block(zustand="fertig"))}) as root:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["GIT_CEILING_DIRECTORIES"] = os.path.dirname(root)
        r = subprocess.run(
            [sys.executable, os.path.join(_REPO, "scripts", "hygiene_checks.py"),
             "--main-root", root, "--checks", "25"],
            capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert hc.C25_KOPF in r.stdout and "Abnahme-Block-kaputt" in r.stdout, r.stdout


# --- Check 26 — Bauplan-Wächter-Übersicht (SYS-DOCWACHT-01 BW5-5) ----------

_C26_TABELLE = ("| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
                "|---|---|---|---|\n| A | tut a | muss | 📋 |\n")
# Sechs-Zeichen-Legende (dokument_architektur.md:62) — seit R3-Freigabe Pflicht
# in der Hans-Übersicht; ohne sie trägt jeder Probe-Plan einen R3-Befund.
_C26_LEGENDE = ("**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · "
                "🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht\n")
# Kurzfelder + Ziel-Abnahme-Zeile — seit R5b/R5c-Freigabe Pflicht in jedem Plan;
# ohne sie trägt der saubere Probe-Plan R5-Befunde.
_C26_KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
             "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
             "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")
_C26_SAUBER = ("# BAUPLAN — Sauber\n\n## Hans-Übersicht\n\n" + _C26_TABELLE
               + "\n" + _C26_LEGENDE + "\n" + _C26_KURZ + "## Vision-Anker\n\nText\n")
# W-ABBAU-6: R9 entfiel; R6 (Kopf-Link auf fehlenden Hauptplan) und R4 (Vision vor
# Ziel-Karte) bleiben freigegeben.
_C26_R6 = ("# BAUPLAN — R6\n\n**Stand:** 2026-10-01 · **Hauptplan:** [H](BAUPLAN_Fehlt.md)\n\n"
           "## Hans-Übersicht\n\n" + _C26_TABELLE + "\n" + _C26_LEGENDE + "\n" + _C26_KURZ
           + "## Vision-Anker\n\nText\n")
_C26_R4 = ("# BAUPLAN — R4\n\n## Vision-Anker\n\nText\n\n## Hans-Übersicht\n\n"
           + _C26_TABELLE + "\n" + _C26_LEGENDE + "\n" + _C26_KURZ + "## Ziel-Karte\n\nText\n")


def _c26_run(root):
    R = hc._roots(root)
    return hc.check_26(R, hc.make_is_excluded(R["SELF_EXCLUDE_PATHS"]))


def _c26_root(tmp_path, plaene):
    root = str(tmp_path).replace("\\", "/")
    for rel, text in plaene.items():
        _write(os.path.join(root, rel), text)
    return root


def test_check_26_meldet_gelb_nie_rot(tmp_path):
    root = _c26_root(tmp_path, {
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_SAUBER.md": _C26_SAUBER,
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_R6.md": _C26_R6,
        _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_R4.md": _C26_R4})
    lines, jb = _c26_run(root)
    assert hc.CHECKS[26] is hc.check_26 and 26 in hc.DEFAULT_CHECKS
    assert lines[0].startswith(hc.C26_KOPF) and "🟡" in lines[0], lines[0]
    assert "2 von 3 aktiven Plänen haben Formfunde beim Anfassen" in lines[0], lines[0]
    assert jb and all(b["severity"] == "🟡" and b["check_id"] == 26 for b in jb), jb
    assert {b["datei"] for b in jb} == {_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_R6.md",
                                         _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_R4.md"}, jb
    assert {b["befund_typ"] for b in jb} == {"Würde-anhalten-R6", "Würde-anhalten-R4"}
    # W13-C2: bestehender JSON-Vertrag bleibt; Anzeige verspricht keinen Halt.
    assert "Formfunde, nur gemeldet" in lines[0]
    assert not any("würde beim Anfassen anhalten" in z or "Halt erst" in z for z in lines)
    assert not any("set-" in b["beschreibung"] for b in jb)        # keine Set-Zuteilung
    lines2, befunde2, had_error = hc._run_hygiene(root, [26])
    assert had_error is False, lines2
    assert all(b["severity"] != "🔴" for b in befunde2)


def test_check_26_sauber_gruen(tmp_path):
    root = _c26_root(tmp_path, {_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_SAUBER.md": _C26_SAUBER})
    lines, jb = _c26_run(root)
    assert jb == [] and "🟢 0 Befunde" in lines[0], lines


def test_check_26_kern_nicht_ladbar_meldet_laut_gelb(tmp_path, monkeypatch):
    import docwacht_bauplan_waechter as dw

    def kaputt(*a, **k):
        raise ImportError("kern weg")
    monkeypatch.setattr(dw, "uebersicht_halt_regeln", kaputt)
    lines, jb = _c26_run(_c26_root(tmp_path, {}))
    assert [b["befund_typ"] for b in jb] == ["Übersicht-nicht-verfügbar"]
    assert jb[0]["severity"] == "🟡" and "kern weg" in lines[0]


# --- Registry --------------------------------------------------------------

def test_checks_1_bis_5_sind_registriert_und_default():
    """W-ABBAU-5b: Check 1 und 16 sind entfallen (Nummern frei), 2 bis 5 bleiben."""
    for cid in (2, 3, 5):
        assert cid in hc.CHECKS, cid
        assert cid in hc.DEFAULT_CHECKS, cid
    for cid in (1, 4, 14, 16):
        assert cid not in hc.CHECKS and cid not in hc.DEFAULT_CHECKS, cid
        assert not hasattr(hc, f"check_{cid}")


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} grün")
    return 1 if failed else 0


def test_c20_prueft_keine_skills_mehr():
    """W-ABBAU-9 (#941): Check 20 nimmt keine Skill-Wurzel mehr an und nennt
    keine geloeschten Plugin-Skills — sonst meldete er nach der Loeschung von
    ks-welle-claim/ks-welle-abschluss nur noch SKILL-FEHLT."""
    import inspect
    assert "skill_source_root" not in inspect.signature(hc.check_20).parameters
    for name in ("CHOREO_SKILLS", "SESSION_CHOREO_SKILLS"):
        assert not hasattr(hc, name), name
    root = _c20_pyroot(treiber="Treiber. Vertrag: regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md.")
    lines, jb = hc.check_20({}, repo_root=root, docstring_files=("scripts/treiber.py",))
    assert not jb, jb
    assert "ks-welle" not in "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(_run())


# --- W-ABBAU-6 (E6): Stand-Teile der Hygiene, neue Plan-Form ------------------

_NEU_DESIGN = ("# BAUPLAN — Neu\n\n**Ticket:** #1\n\n## Ziel-Karte\n\nx\n\n## Vision-Anker\n\nx\n")
_NEU_WELLE = ("# BAUPLAN — Neu · W1\n\n**Ticket:** #2 · **Hauptplan:** [H](BAUPLAN_NEU.md)\n\n"
              "## Ziel\n\nx\n")


def test_w_abbau_6_check_9_und_15_entfallen():
    assert 9 not in hc.CHECKS and 15 not in hc.CHECKS
    assert 9 not in hc.DEFAULT_CHECKS and 15 not in hc.DEFAULT_CHECKS


def test_reha_e2b_check24_liest_alle_formen():
    """Reha E2b (D3/Weg A): Check 24 wertet alle Pläne aus; die „neue Form"
    gibt es nicht mehr. Ein Plan ohne Ziel-Abnahme-Zeile ist 'nicht auswertbar'
    (voller Sammel-Befund)."""
    lines, jb = _c24_run({_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_NEU.md": _NEU_DESIGN})
    assert jb and all(b["befund_typ"] == "Bauplan-nicht-auswertbar" for b in jb), jb


def test_reha_e2b_check18_prueft_alle_bauplaene(tmp_path):
    """Reha E2b (Weg A): Check 18 prüft alle Baupläne; die Wellen-Datei-Ausnahme
    ist entfallen. Ein Bauplan ohne Vision-Anker trägt die Mahnung."""
    ordner = tmp_path / _ort_wurzeln.REL_VORHABEN / "bau-system" / "1500-t"
    ordner.mkdir(parents=True)
    (ordner / "BAUPLAN_ALT.md").write_text("# BAUPLAN — Alt\n\n**Stand:** 2026-10-01\n",
                                           encoding="utf-8")
    R = {"PLAN_ROOT": str(tmp_path / _ort_wurzeln.REL_VORHABEN)}
    lines, jb = hc.check_18(R, lambda _p: False)
    assert [b["datei"] for b in jb] and all(b["datei"] == "BAUPLAN_ALT.md" for b in jb), jb


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_hauptordner_und_papiere_folgen_der_einstellung(tmp_path, monkeypatch):
    """Faengt: hygiene_checks prueft den gefundenen Hauptordner bzw. dessen Papiere trotz Einstellung."""
    from pathlib import Path
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/hygiene_checks.py")
    ort = str(tmp_path).replace("\\", "/")
    assert modul.MAIN_ROOT == f"{ort}/Bau_System"
    papier = tmp_path / "papier"
    doc = papier / _ort_wurzeln.REL_VORHABEN / "bau-system" / "1500-t" / "BAUPLAN_Ort.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Ort\n", encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    roots = modul._roots(modul.MAIN_ROOT)
    assert [Path(p) for p in modul._papier_docs(roots, "bauplan")] == [doc]
    assert roots["ARCHIVE_DIR"] == f"{ort}/Bau_System/scripts/_archive"
