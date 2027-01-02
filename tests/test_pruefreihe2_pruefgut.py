"""Tests für scripts/bench/pruefreihe2/pruefgut_bau.py (W-PR2-PRUEFGUT).

Nur reine Funktionen und der Stand-Bau mit ersetztem Export; kein Modell-
Lauf, kein Netz. Wegwerf-Orte über pytest `tmp_path` (testbau.md H5).
"""

import json
import os
import random
import sys
import uuid
from pathlib import Path

import pytest

_HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(_HIER.parent / "scripts" / "bench" / "pruefreihe2"))
import pruefgut_bau as P  # noqa: E402
import pruefgut_kern as K  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE


def _prompt(stoff):
    return ("## Rollen-Ansage\n\nText ... nie anstelle.\n\n---\n\n" + stoff
            + "\n\n---\n\n## Antwort-Format (angehaengt von gegencheck.py)\n\nVERDIKT")


def test_stoff_aus_prompt_schneidet_rahmen_und_pflichtfragen():
    stoff = "# PLAN X\n\nInhalt"
    p = _prompt(stoff + "\n\n## Pflichtfragen an jeden Plan-Pruefer\n1. ...")
    assert P.stoff_aus_prompt(p) == stoff


def test_stoff_aus_prompt_ohne_marken_laut():
    with pytest.raises(ValueError):
        P.stoff_aus_prompt("kein Rahmen")


def test_haupt_welle_bevorzugt_titel_und_kleinbuchstaben_suffix():
    stoff = "# AUDIT — W-POM-4b „Quelle“\n\nsiehe W-ANDERE-1, W-ANDERE-1"
    assert P.haupt_welle(stoff) == "W-POM-4b"


def test_position_drittel():
    s = "x" * 300
    assert [P.position_von(s, o) for o in (0, 150, 299)] == ["anfang", "mitte", "ende"]


def test_json_objekt_nimmt_letztes_mit_schluessel():
    text = 'Vorrede {"a": 1}\n```json\n{"einsatz": {"alt": "x"}}\n```\nVERDIKT: GO'
    assert P._json_objekt(text, "einsatz") == {"einsatz": {"alt": "x"}}
    assert P._json_objekt("nichts", "einsatz") is None


def test_h4b_zugaenge_verweigert():
    assert P.h4b_frei({"cli": "claude", "model": "claude-sonnet-5-5"})
    assert P.h4b_frei({"cli": "opencode", "model": "openai/gpt-6-luna"})
    for m in ("zai-coding-plan/glm-5.3-flash", "openrouter/x", "deepseek/deepseek-flash",
              "opencode/big-pickle"):
        assert not P.h4b_frei({"cli": "opencode", "model": m})


def test_pruefe_einsatz_eindeutigkeit_und_code_regel():
    stoff = "# A\nzeile eins ist lang genug\n+    return wert + 1\n"
    k = {"art": "audit", "_slot_art": "code_defekt"}
    ok, grund, info = P.pruefe_einsatz(stoff, {"alt": "+    return wert + 1",
                                               "neu": "+    return wert - 1"}, k)
    assert ok and info["zeile"] == 3
    ok, grund, _ = P.pruefe_einsatz(stoff, {"alt": "zeile eins ist lang genug",
                                            "neu": "zeile zwei"}, k)
    assert not ok and "+" in grund
    ok, grund, _ = P.pruefe_einsatz(stoff + stoff, {"alt": "zeile eins ist lang genug",
                                                    "neu": "x" * 20}, {"art": "plan"})
    assert not ok and "2-mal" in grund


def test_verteile_fehler_quoten():
    traeger = ([{"id": "p%02d" % i, "art": "plan"} for i in range(9)]
               + [{"id": "a%02d" % i, "art": "audit"} for i in range(11)])
    slots = P.verteile_fehler(traeger, random.Random(1))
    assert len(slots) == 30
    for art in P.FEHLERARTEN:
        assert sum(s["fehlerart"] == art for s in slots) == 5
    for s in slots:
        kind = s["traeger"][0]
        assert s["fehlerart"] in P.ART_ERLAUBT["plan" if kind == "p" else "audit"]
    je = {}
    for s in slots:
        je.setdefault(s["traeger"], []).append(s["fehlerart"])
    assert all(len(v) == len(set(v)) for v in je.values())
    assert sum(len(v) == 2 for v in je.values()) == 10
    # Kein Schreiber-Label mehr: das Modell zieht die Rotation beim Schreiben.
    assert all("schreiber" not in s for s in slots)


def test_diff_ohne_praefix():
    assert P.diff_ohne_praefix("+a\n b\n-c") == "a\nb\nc"


def test_baue_stand_spiegelt_fehler_und_ersetzt_plan_doc(tmp_path, monkeypatch):
    def fake_export(_commit, ziel):
        ziel = Path(ziel)
        (ziel / "docs").mkdir(parents=True)
        (ziel / "docs" / "PLAN.md").write_text("alter Entwurf", encoding="utf-8")
        (ziel / "docs" / "KOPIE.md").write_text("Timeout 900 s laut Plan", encoding="utf-8")
        return ziel
    monkeypatch.setattr(P, "exportiere_stand", fake_export)
    k = {"art": "plan", "doc_pfad": "docs/PLAN.md", "stand_commit": "x"}
    stoff = "# PLAN\nTimeout 900 s laut Plan\n"
    ov, offen = P.baue_stand(k, stoff, tmp_path / "s",
                             einsatz={"alt": "Timeout 900 s", "neu": "Timeout 90 s"})
    assert (tmp_path / "s" / "docs" / "PLAN.md").read_text(encoding="utf-8") == \
        "# PLAN\nTimeout 90 s laut Plan\n"
    assert (tmp_path / "s" / "docs" / "KOPIE.md").read_text(encoding="utf-8") == \
        "Timeout 90 s laut Plan"
    assert {o["pfad"]: o["grund"] for o in ov} == {"docs/PLAN.md": "plan_doc",
                                                   "docs/KOPIE.md": "spiegel_fehler"}
    assert offen == []


def test_diff_bloecke_bis_codezaun():
    stoff = "Auftrag\n```diff\ndiff --git a/x b/x\n+++ b/x\n+neu\n```\nNachsatz"
    assert P.diff_bloecke(stoff) == "diff --git a/x b/x\n+++ b/x\n+neu\n"


# --------------------------------------------------------------------------- #
# W-PR2-REPARATUR: Stand vollständig materialisieren
# --------------------------------------------------------------------------- #
def _fake_export(*_a, **_k):
    def innen(_commit, ziel):
        ziel = Path(ziel)
        (ziel / "docs").mkdir(parents=True)
        (ziel / "docs" / "PLAN.md").write_text("alter Entwurf", encoding="utf-8")
        return ziel
    return innen


def test_volltext_neudatei_landet_im_stand_und_spiegelt_fehler(tmp_path, monkeypatch):
    """Etappe 1 (i): eine im Fall neu gezeigte Datei liegt danach im Stand."""
    monkeypatch.setattr(P, "exportiere_stand", _fake_export())
    monkeypatch.setattr(P, "git_datei_zu_zeitpunkt", lambda *_a: None)
    k = {"art": "audit", "stand_commit": "x", "created_at": "2026-10-01T00:00:00+00:00",
         "patch_noetig": False}
    stoff = ("# AUDIT\n\n## NEUE Datei: tests/test_neu.py\n```python\n"
             'TIMEOUT = "900 s"\n\n\ndef test_x():\n    assert TIMEOUT\n```\n')
    ov, offen = P.baue_stand(k, stoff, tmp_path / "s")
    ziel = tmp_path / "s" / "tests" / "test_neu.py"
    assert ziel.exists() and "def test_x" in ziel.read_text(encoding="utf-8")
    assert {o["pfad"]: o["grund"] for o in ov} == {
        "tests/test_neu.py": "fulltext"}
    assert offen == []
    # Fehler-Fassung spiegelt sich auch in die neue Datei (sonst verriete sie das Soll)
    ov2, _ = P.baue_stand(k, stoff, tmp_path / "s2",
                          einsatz={"alt": 'TIMEOUT = "900 s"',
                                   "neu": 'TIMEOUT = "90 s"'})
    inhalt = (tmp_path / "s2" / "tests" / "test_neu.py").read_text(encoding="utf-8")
    assert 'TIMEOUT = "90 s"' in inhalt and 'TIMEOUT = "900 s"' not in inhalt
    assert {o["pfad"]: o["grund"] for o in ov2} == {
        "tests/test_neu.py": "fulltext+spiegel_fehler"}


def test_volltext_listung_unbrauchbar_wird_laut(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "exportiere_stand", _fake_export())
    monkeypatch.setattr(P, "git_datei_zu_zeitpunkt", lambda *_a: None)
    k = {"art": "audit", "stand_commit": "x", "created_at": "2026-10-01T00:00:00+00:00",
         "patch_noetig": False}
    stoff = "## NEU: tests/kaputt.py\n```python\ndef f(:\n```\n"
    with pytest.raises(RuntimeError, match="unbrauchbar"):
        P.baue_stand(k, stoff, tmp_path / "s")


def test_runtime_material_kommt_aus_nachbarstand(tmp_path, monkeypatch):
    """Etappe 1 (ii): `_runtime/`-Material wird zeitgenössisch überlagert.

    Der Träger-Text nennt `plan/_runtime/...` (historisch); GELESEN wird am neuen
    Ort `_runtime/...` (E5d-1, #1399). Der Fund behaelt die Schreibweise des Textes."""
    monkeypatch.setattr(P, "exportiere_stand", _fake_export())
    nachbar = tmp_path / "Bau_System_ticket-9001"
    quelle = nachbar / "_runtime" / "bericht.md"
    quelle.parent.mkdir(parents=True)
    quelle.write_text("Laufbeleg vom 2026-09-13\n", encoding="utf-8")
    alt = P.zeit("2026-09-13T11:13:00+00:00").timestamp()
    os.utime(quelle, (alt, alt))
    monkeypatch.setattr(P, "runtime_suchwurzeln", lambda: [nachbar])
    k = {"art": "audit", "stand_commit": "x", "created_at": "2026-10-01T00:00:00+00:00",
         "patch_noetig": False}
    stoff = "# AUDIT\n\nLaufbeleg `_runtime/bericht.md`.\n"
    ov, _ = P.baue_stand(k, stoff, tmp_path / "s")
    assert (tmp_path / "s" / "_runtime" / "bericht.md").read_text(
        encoding="utf-8") == "Laufbeleg vom 2026-09-13\n"
    assert {o["pfad"]: o["grund"] for o in ov} == {
        "_runtime/bericht.md": "runtime"}


def test_runtime_material_fehlt_wird_laut(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "exportiere_stand", _fake_export())
    monkeypatch.setattr(P, "runtime_suchwurzeln", lambda: [])
    k = {"art": "audit", "stand_commit": "x", "created_at": "2026-10-01T00:00:00+00:00",
         "patch_noetig": False}
    with pytest.raises(RuntimeError, match="Kuratier-Ausschluss"):
        P.baue_stand(k, "# AUDIT\n\n`_runtime/weg.md`\n", tmp_path / "s")


def test_plan_stand_nie_nach_dem_pruefzeitpunkt(monkeypatch):
    """Etappe 1 (iii): nur ein Stand bis zum Prüfzeitpunkt (Fall b9723f55)."""

    class CP:
        def __init__(self, out):
            self.stdout = out

    def fake_git(*args, **_k):
        if args[:2] == ("log", "-1"):
            return CP("2026-09-19T02:13:44+02:00")   # nach created_at
        if args[:2] == ("rev-list", "-1"):
            return CP("main-zu-zeitpunkt")
        raise AssertionError("unerwartet: %r" % (args,))

    monkeypatch.setattr(P, "git", fake_git)
    t0 = P.zeit("2026-09-17T17:59:12+00:00")
    k = {"art": "plan"}
    assert P._nicht_nach_pruefzeit(k, "eltern", "doc_eltern_des_ersten", t0) == (
        "main-zu-zeitpunkt", "main_zum_zeitpunkt_statt_eltern")
    # Audit bleibt beim Eltern-Commit (Zweig-Basis vor der Welle)
    assert P._nicht_nach_pruefzeit({"art": "audit"}, "eltern",
                                   "welle_eltern_des_ersten", t0) == (
        "eltern", "welle_eltern_des_ersten")


def test_audit_ohne_diff_nimmt_den_folge_commit_der_welle():
    """Ein Audit ohne Diff prüft einen Arbeitsstand; der Folge-Commit trägt ihn."""

    class FakeGi:
        def mit_welle(self, _wid):
            return [
                {"h": "fix", "t": P.zeit("2026-09-19T15:35:39+00:00"),
                 "p": ["eltern"], "s": "W-X: Grenze 3.0->4.5 (Gegencheck GO)"},
                {"h": "merge", "t": P.zeit("2026-09-19T15:36:00+00:00"),
                 "p": ["fix", "main"], "s": "Merge branch 'main' W-X"},
                {"h": "publish", "t": P.zeit("2026-09-19T15:37:00+00:00"),
                 "p": ["merge"], "s": "publish candidate ticket-9001/W-X"},
            ]

    kand = {"art": "audit", "created_at": "2026-09-19T15:35:00+00:00",
            "haupt_welle": "W-X"}
    assert P._audit_ohne_diff_stand(kand, FakeGi(), "Text ohne Diff", "eltern") == "fix"
    assert P._audit_ohne_diff_stand(
        kand, FakeGi(), "```diff\ndiff --git a/x b/x\n```", "eltern") is None
    assert P._audit_ohne_diff_stand(dict(kand, art="plan"), FakeGi(),
                                    "Text ohne Diff", "eltern") is None


def test_neudatei_praefix_regel_nimmt_vollstaendige_git_fassung(monkeypatch):
    """Listung ist Auszug der Fassung Sekunden nach dem Prüfzeitpunkt."""

    class CP:
        def __init__(self, out):
            self.stdout = out

    def fake_git(*args, **_k):
        assert args[:2] == ("log", "--all"), args
        return CP("@@abc\t2026-10-01T00:00:30+00:00\npath.md\n")

    monkeypatch.setattr(P, "git", fake_git)
    monkeypatch.setattr(P, "git_datei_zu_zeitpunkt", lambda *_a: None)
    monkeypatch.setattr(P, "git_show", lambda *_a: "Anfang der Datei\nRest\n")
    inhalt, herkunft, grund = P.neudatei_quelle(
        "path.md", "Anfang der Datei\n", "2026-10-01T00:00:00+00:00")
    assert (inhalt, herkunft, grund) == ("Anfang der Datei\nRest\n",
                                         "git_neudatei_praefix", None)


def test_volltext_neudateien_liesst_zaun_und_rohform():
    stoff = (
        "## NEU: tests/a.py\n```python\ndef f():\n    return 1\n```\n\n"
        "## NEUE TESTDATEI tests/b.py\n#!/usr/bin/env python3\n"
        "# Kommentar bleibt\nVALUE = 2\n\n## Prueffragen\n1. x\n")
    eintraege = P.volltext_neudateien(stoff)
    assert [e["pfad"] for e in eintraege] == ["tests/a.py", "tests/b.py"]
    assert eintraege[0]["inhalt"] == "def f():\n    return 1\n"
    assert eintraege[1]["inhalt"] == ("#!/usr/bin/env python3\n"
                                      "# Kommentar bleibt\nVALUE = 2\n")


def _fake_export_mit_runtime(*_a, **_k):
    def innen(_commit, ziel):
        ziel = Path(ziel)
        (ziel / "_runtime").mkdir(parents=True)
        (ziel / "_runtime" / "bericht.md").write_text(
            "Fassung aus dem Basis-Stand\n", encoding="utf-8")
        return ziel
    return innen


def test_runtime_material_ersetzt_abweichende_basis(tmp_path, monkeypatch):
    """Basis-Stand hat den Pfad, zeitgenössische Laufzeitdatei weicht ab → sie gilt."""
    monkeypatch.setattr(P, "exportiere_stand", _fake_export_mit_runtime())
    nachbar = tmp_path / "Bau_System_ticket-9001"
    quelle = nachbar / "_runtime" / "bericht.md"
    quelle.parent.mkdir(parents=True)
    quelle.write_text("zeitgenössische Fassung\n", encoding="utf-8")
    alt = P.zeit("2026-09-13T11:13:00+00:00").timestamp()
    os.utime(quelle, (alt, alt))
    monkeypatch.setattr(P, "runtime_suchwurzeln", lambda: [nachbar])
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    befunde = []
    ov, _ = P.baue_stand(k, "# AUDIT\n\n`_runtime/bericht.md`\n",
                         tmp_path / "s", befunde=befunde)
    inhalt = (tmp_path / "s" / "_runtime" / "bericht.md").read_text(
        encoding="utf-8")
    assert inhalt == "zeitgenössische Fassung\n"
    assert {o["pfad"]: o["grund"] for o in ov} == {
        "_runtime/bericht.md": "runtime_ersetzt"}
    assert befunde and befunde[0].startswith("runtime_ersetzt")


def test_runtime_basis_ohne_quelle_wird_als_befund_gebucht(tmp_path, monkeypatch):
    """Ohne zeitgenössische Quelle bleibt die Basis — sichtbar, nicht zufällig."""
    monkeypatch.setattr(P, "exportiere_stand", _fake_export_mit_runtime())
    monkeypatch.setattr(P, "runtime_suchwurzeln", lambda: [])
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    befunde = []
    ov, _ = P.baue_stand(k, "# AUDIT\n\n`_runtime/bericht.md`\n",
                         tmp_path / "s", befunde=befunde)
    assert (tmp_path / "s" / "_runtime" / "bericht.md").read_text(
        encoding="utf-8") == "Fassung aus dem Basis-Stand\n"
    assert ov == []
    assert befunde == ["runtime_basis_ohne_quelle: _runtime/bericht.md"]


def test_spiegel_trifft_fremde_endung_und_grosse_datei(tmp_path, monkeypatch):
    """Audit R2: die alte Endungs-/Größen-Auswahl verbarg echte Lecks (r2-f22)."""
    def fake_export(_commit, ziel):
        ziel = Path(ziel)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "codex_round1_i.out").write_text(
            "Kopf" + chr(10) + "+    return wert + 1" + chr(10), encoding="utf-8")
        (ziel / "plan").mkdir()
        (ziel / "plan" / "gross.txt").write_text(
            "x" * 2_100_000 + chr(10) + "+    return wert + 1" + chr(10),
            encoding="utf-8")
        return ziel

    monkeypatch.setattr(P, "exportiere_stand", fake_export)
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    einsatz = {"alt": "+    return wert + 1", "neu": "+    return wert - 1"}
    ov, _ = P.baue_stand(k, "# AUDIT" + chr(10) + chr(10) + "Text" + chr(10),
                         tmp_path / "s", einsatz=einsatz)
    assert "return wert - 1" in (tmp_path / "s" / "codex_round1_i.out").read_text(
        encoding="utf-8")
    assert "return wert - 1" in (tmp_path / "s" / "plan" / "gross.txt").read_text(
        encoding="utf-8")
    assert {o["pfad"]: o["grund"] for o in ov}[
        "codex_round1_i.out"] == "spiegel_fehler"
    assert P.pruefe_spiegel_luecken(k, tmp_path / "s", einsatz) == []


def test_pruefe_spiegel_luecken_meldet_binaerrest(tmp_path, monkeypatch):
    """Die Nachzählung sieht auch Binärdateien (Rohbytes) — kein stilles Loch."""
    def fake_export(_commit, ziel):
        ziel = Path(ziel)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "daten.bin").write_bytes(
            bytes([0, 255]) + b"+    return wert + 1" + bytes([0]))
        return ziel

    monkeypatch.setattr(P, "exportiere_stand", fake_export)
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    einsatz = {"alt": "+    return wert + 1", "neu": "+    return wert - 1"}
    P.baue_stand(k, "# AUDIT" + chr(10), tmp_path / "s", einsatz=einsatz)
    luecken = P.pruefe_spiegel_luecken(k, tmp_path / "s", einsatz)
    assert luecken == ["daten.bin (binär)"]


def test_spiegel_luecke_ignoriert_die_neue_fassung(tmp_path, monkeypatch):
    """Enthält die neue Fassung den alten Ausschnitt als Teilstring, ist das
    keine Lücke — sonst meldete die Prüfung den Fehler selbst."""
    def fake_export(_commit, ziel):
        ziel = Path(ziel)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "kopie.txt").write_text("+    x = 1 + y" + chr(10), encoding="utf-8")
        return ziel

    monkeypatch.setattr(P, "exportiere_stand", fake_export)
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    einsatz = {"alt": "+    x = 1", "neu": "+    x = 1 + y"}
    P.baue_stand(k, "# AUDIT" + chr(10), tmp_path / "s", einsatz=einsatz)
    assert P.pruefe_spiegel_luecken(k, tmp_path / "s", einsatz) == []


def test_spiegel_ist_wiederholbar(tmp_path, monkeypatch):
    """Zweiter Lauf darf die neue Fassung nicht erneut ersetzen (Teilstring)."""
    def fake_export(_commit, ziel):
        ziel = Path(ziel)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "kopie.txt").write_text("+    x = 1" + chr(10), encoding="utf-8")
        return ziel

    monkeypatch.setattr(P, "exportiere_stand", fake_export)
    k = {"art": "audit", "stand_commit": "x",
         "created_at": "2026-10-01T00:00:00+00:00", "patch_noetig": False}
    einsatz = {"alt": "+    x = 1", "neu": "+    x = 1 + y"}
    P.baue_stand(k, "# AUDIT" + chr(10), tmp_path / "s", einsatz=einsatz)
    erst = (tmp_path / "s" / "kopie.txt").read_text(encoding="utf-8")
    # nochmal spiegeln (wie der Nachzug) — Inhalt bleibt gleich
    inhalt = erst.replace(einsatz["neu"], chr(0) + "m" + chr(0))
    inhalt = inhalt.replace(einsatz["alt"], einsatz["neu"]).replace(
        chr(0) + "m" + chr(0), einsatz["neu"])
    assert inhalt == erst == "+    x = 1 + y" + chr(10)


# --------------------------------------------------------------------------- #
# W-PR2-HARNESS: M27 (Stand-Befund) und M28 (Konto fehlt)
# --------------------------------------------------------------------------- #
def test_diff_im_stand_schwelle_schreibt_stand_befund(monkeypatch):
    """M27: 0,9–1,0 bekommt keinen Patch, aber einen sichtbaren stand_befund."""
    k = {"stand_commit": "x", "id": "abcdef12"}
    monkeypatch.setattr(P, "diff_im_stand", lambda _c, _s: (0.95, 10))
    erg = P.pruefe_audit_stand(k, "# AUDIT" + chr(10))
    assert erg["patch_noetig"] is False
    assert len(erg["stand_befunde"]) == 1
    assert "0.95" in erg["stand_befunde"][0]
    monkeypatch.setattr(P, "diff_im_stand", lambda _c, _s: (1.0, 10))
    assert P.pruefe_audit_stand(k, "# AUDIT" + chr(10))["stand_befunde"] == []
    monkeypatch.setattr(P, "diff_im_stand", lambda _c, _s: (None, 0))
    assert P.pruefe_audit_stand(k, "# AUDIT" + chr(10))["stand_befunde"] == []


def test_stand_befund_schwelle_auch_fuer_bestandsfaelle(monkeypatch):
    """Audit R1: `ablegen` rechnet den Befund für jeden Audit-Fall neu —
    `cmd_kuratieren` überspringt die bestehenden 100 und trüge ihn nie ein."""
    monkeypatch.setattr(P, "diff_im_stand", lambda _c, _s: (0.95, 10))
    k = {"art": "audit", "stand_commit": "x"}
    assert P.stand_befunde_fuer(k, "stoff") == [
        "diff_im_stand_unvollstaendig: quote=0.95 (10 '+'-Zeilen)"]
    assert P.stand_befunde_fuer({"art": "plan", "stand_commit": "x"}, "s") == []
    monkeypatch.setattr(P, "diff_im_stand", lambda _c, _s: (0.5, 10))
    assert P.stand_befunde_fuer(k, "stoff") == []


def test_kontingent_ohne_konto_meldet_laut(monkeypatch, capsys):
    """M28: Kontingent-Antwort ohne ableitbares Konto bleibt nicht stumm."""
    import gegencheck
    monkeypatch.setattr(gegencheck, "konto", lambda *_a, **_k: None)
    meldung = P.sperre_konto_bei_kontingent(
        {"model": "claude-opus-5-5-medium", "cli": "agy"},
        # #6084 W-MW-12c: die Attrappe braucht denselben Anbieter-Beleg wie der Adapter.
        {"abbruch_grund": "kontingent_erschoepft",
         "strukturierter_fehler_art": "provider",
         "strukturierter_fehler_text": "Individual quota reached. Resets in 158h32m55s.",
         "stderr_tail": "Individual quota reached. Resets in 158h32m55s."})
    assert meldung and "kein Konto ableitbar" in meldung
    assert "kein Konto ableitbar" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# W-PR2-ERSATZ-2 E1: Generations-Schalter (Default unveraendert)
# --------------------------------------------------------------------------- #

@pytest.fixture
def _generation_zurueck():
    """Modul-Zustand der Generation nach dem Test wieder auf den Default."""
    yield
    P.setze_generation(2)


def test_generation_default_ist_zwei_und_unveraendert(monkeypatch):
    monkeypatch.setenv("TEMP", "T:/temp")
    assert P._GENERATION == 2
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r2")
    assert P.faelle_wurzel() == P.FAELLE == P.RT / "faelle"
    assert P.beleg_ziel() == P.BELEG
    assert P.lade_gobias.__defaults__ == (None,)


def test_generation_drei_setzt_pfade(monkeypatch, _generation_zurueck):
    monkeypatch.setenv("TEMP", "T:/temp")
    P.setze_generation(3)
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r3")
    assert P.stand_wurzel(2) == Path("T:/temp/ks_pruefreihe2/stand_r2")
    assert P.faelle_wurzel() == P.RT / "faelle_v3"
    assert P.beleg_ziel() == P.BELEG / "v3"
    P.setze_generation(2)
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r2")
    assert P.beleg_ziel() == P.BELEG


def test_generation_unbekannt_wird_laut():
    with pytest.raises(ValueError):
        P.setze_generation(5)


def test_schnappschuss_ist_parameter_default_unveraendert(tmp_path, monkeypatch,
                                                         _generation_zurueck):
    alt = tmp_path / "alt.json"
    alt.write_text('{"faelle": [{"id": "a"}]}', encoding="utf-8")
    neu = tmp_path / "neu.json"
    neu.write_text('{"faelle": [{"id": "n"}]}', encoding="utf-8")
    monkeypatch.setattr(P, "GOBIAS_SCHNAPPSCHUSS", alt)
    assert P.lade_gobias() == [{"id": "a"}]          # Default: Konstante
    assert P.lade_gobias(neu) == [{"id": "n"}]       # Parameter
    P.setze_generation(2, schnappschuss=neu)
    assert P.lade_gobias() == [{"id": "n"}]          # Schalter
    P.setze_generation(2)
    assert P.lade_gobias() == [{"id": "a"}]          # zurueck auf Default


def test_generation_drei_schreibt_kuratierung_md_nicht_nach_generation_zwei(
        tmp_path, monkeypatch, _generation_zurueck):
    """kuratierung-md folgt beleg_ziel(): Generation 3 landet in v3, nie in Generation 2."""
    g2, g3 = tmp_path / "g2", tmp_path / "g3"
    monkeypatch.setattr(P, "BELEG", g2)
    monkeypatch.setattr(P, "BELEG_V3", g3)
    monkeypatch.setattr(P, "json_lesen", lambda pfad: {"kandidaten": {}})
    monkeypatch.setattr(P, "lade_gobias", lambda pfad=None: [])
    monkeypatch.setattr(P, "entscheide_kuratur", lambda zustand, byid: None)
    monkeypatch.setattr(P, "json_schreiben", lambda pfad, daten: None)
    monkeypatch.setattr(P, "schreibe_kuratierung_md", lambda z, plan: "md")
    geschrieben = []
    monkeypatch.setattr(P, "text_schreiben", lambda pfad, text: geschrieben.append(Path(pfad)))
    P.setze_generation(3)
    P.cmd_kuratierung_md(None)
    P.setze_generation(2)
    P.cmd_kuratierung_md(None)
    assert geschrieben == [g3 / "kuratierung.md", g2 / "kuratierung.md"]


# --------------------------------------------------------------------------- #
# W-PR2-ERSATZ-2 E4: Wurzel-Fixes im Kurator (Befunde E3)
# --------------------------------------------------------------------------- #

def _kurator_umgebung(tmp_path, monkeypatch, baue_stand):
    """cmd_kuratieren nur mit Helfer-Läufen, alles außer der Ablauf-Logik ersetzt."""
    import json as _json
    ids = ("aaaaaaaa-1", "bbbbbbbb-2")
    zustand = {"kandidaten": {i: {"id": i, "art": "plan", "stand_commit": "c" * 40,
                                  "fehlende_pfade": [], "absolute_pfade": []}
                              for i in ids}}
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    (arbeit / "kuratierung.json").write_text(_json.dumps(zustand), encoding="utf-8")
    rolle = tmp_path / "ks-pruefer.md"
    rolle.write_text("rolle", encoding="utf-8")
    monkeypatch.setattr(P, "ARBEIT", arbeit)
    monkeypatch.setattr(P, "ROLLE_DATEI", rolle)
    monkeypatch.setattr(P, "AUSFAELLE", tmp_path / "ausfaelle.md")
    monkeypatch.setattr(P, "arbeit_wurzel", lambda: tmp_path / "ws")
    monkeypatch.setattr(P, "lade_gobias", lambda pfad=None: [
        {"id": i, "prompt": "Stoff " + i} for i in ids])
    monkeypatch.setattr(P, "kandidaten_pool", lambda alle: ([], [], {}))
    monkeypatch.setattr(P, "lade_blind", lambda: {})
    monkeypatch.setattr(P, "GitIndex", lambda: None)
    monkeypatch.setattr(P, "stoff_aus_prompt", lambda p: p)
    monkeypatch.setattr(P, "entscheide_kuratur", lambda zustand, byid: [
        k.setdefault("status", "x") for k in zustand["kandidaten"].values()])
    monkeypatch.setattr(P, "baue_stand", baue_stand)
    monkeypatch.setattr(P, "modell_aus_rotation", lambda *_a, **_k: {
        "cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"})
    aufrufe = []

    def fake_adapter(modell, prompt, **kw):
        rolle_da = (Path(kw["workspace"]) / ".opencode" / "agent" / "ks-pruefer.md").is_file()
        aufrufe.append({"name": kw["name"], "rolle_in_workspace": kw.get("rolle_in_workspace"),
                        "rolle_da": rolle_da})
        return {"status": "ok", "antwort": {"kuratur": {"papier_only": False}},
                "versuche": [], "modell": "opencode/openai/gpt-6-luna"}
    monkeypatch.setattr(P, "adapter_lauf", fake_adapter)
    from types import SimpleNamespace
    args = SimpleNamespace(nachschub=0, helfer=True, nur=None, neu_mechanik=False)
    return args, aufrufe, arbeit


def test_kurator_gibt_rolle_an_opencode_weiter(tmp_path, monkeypatch):
    """Fix (a): Rolle liegt im Helfer-Stand und `rolle_in_workspace=True` geht mit."""
    def bau(k, stoff, ziel, einsatz=None, befunde=None):
        Path(ziel).mkdir(parents=True, exist_ok=True)
        return [], []
    args, aufrufe, _arbeit = _kurator_umgebung(tmp_path, monkeypatch, bau)
    assert P.cmd_kuratieren(args) == 0
    assert len(aufrufe) == 2
    assert all(a["rolle_in_workspace"] is True and a["rolle_da"] for a in aufrufe)


def test_kurator_stand_fehler_bricht_uebrige_helfer_nicht_ab(tmp_path, monkeypatch):
    """Fix (b): ein nicht baubarer Stand wird gebucht, der andere Kandidat läuft."""
    import json as _json

    def bau(k, stoff, ziel, einsatz=None, befunde=None):
        if k["id"].startswith("aaaa"):
            raise RuntimeError("Laufzeit-Material fehlt in allen Arbeitsständen "
                               "(Kuratier-Ausschluss nötig): _runtime/x.md")
        Path(ziel).mkdir(parents=True, exist_ok=True)
        return [], []
    args, aufrufe, arbeit = _kurator_umgebung(tmp_path, monkeypatch, bau)
    assert P.cmd_kuratieren(args) == 0
    assert [a["name"] for a in aufrufe] == ["kur_bbbbbbbb"]
    z = _json.loads((arbeit / "kuratierung.json").read_text(encoding="utf-8"))["kandidaten"]
    assert "kuratur" not in z["aaaaaaaa-1"]
    assert z["aaaaaaaa-1"]["kuratur_ausfall"][0]["grund"].startswith("Stand nicht baubar")
    assert "kuratur" in z["bbbbbbbb-2"]
    # Der Ausfall steht laut in der Ausfall-Liste (kein stilles Verwerfen).
    assert "nicht baubar" in (tmp_path / "ausfaelle.md").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# W-PR2-GRUNDLAGE E3: M-2 bis M-5, Werk-Regel, Bestätiger-Härtung, Generation 4
# --------------------------------------------------------------------------- #

_DIFF_STOFF = ("# AUDIT W-X\n\n## Bau-Bericht\n\n- Die Funktion liefert immer drei Werte.\n"
               "- Tests: 12 passed im Lauf vom Montag.\n\n```diff\n"
               "diff --git a/s.py b/s.py\n--- a/s.py\n+++ b/s.py\n@@ -1,3 +1,3 @@\n"
               " def funktion_lang():\n-    return 1, 2\n+    return 1, 2, 3\n```\n\nSchluss.\n")


def test_m3_einsatz_null_ist_ungueltiger_versuch():
    for e in (None, "text", ["a"]):
        ok, grund, info = P.pruefe_einsatz(_DIFF_STOFF, e, {"art": "audit"})
        assert not ok and grund.startswith("einsatz kein Objekt") and info == {}


def test_m5_reine_praefix_aenderung_abgelehnt():
    ok, grund, _ = P.pruefe_einsatz(_DIFF_STOFF, {"alt": " def funktion_lang():",
                                                  "neu": "+def funktion_lang():"},
                                    {"art": "audit"})
    assert not ok and "Präfix" in grund


def test_werk_regel_nur_in_generation_vier(monkeypatch, _generation_zurueck):
    """M-4: die '-'-Regel gilt ab Gen 4 nur im Diff-Block; Gen 2 unverändert."""
    listenpunkt = {"alt": "- Die Funktion liefert immer drei Werte.",
                   "neu": "- Die Funktion liefert immer vier Werte."}
    ok, grund, _ = P.pruefe_einsatz(_DIFF_STOFF, dict(listenpunkt), {"art": "audit"})
    assert not ok and "'-'" in grund                       # Generation 2: wie bisher
    P.setze_generation(4)
    e = dict(listenpunkt)
    ok, grund, info = P.pruefe_einsatz(_DIFF_STOFF, e, {"art": "audit"})
    assert ok and e["werk_form"] == "ii" and info["werk_form"] == "ii"
    e = {"alt": "+    return 1, 2, 3", "neu": "+    return 1, 2, 4"}
    ok, _, _ = P.pruefe_einsatz(_DIFF_STOFF, e, {"art": "audit"})
    assert ok and e["werk_form"] == "i"
    for alt, neu, wort in (("-    return 1, 2", "-    return 1, 3", "'-'"),
                           (" def funktion_lang():\n-    return 1, 2",
                            " def funktion_lang2():\n-    return 1, 2", "'-'"),
                           (" def funktion_lang():", " def funktion_lang2():", "'+'"),
                           ("+    return 1, 2, 3", "+    return 1,\n+    2, 3", "Zeilenzahl"),
                           ("+    return 1, 2, 3\n```", "+    return 1, 2, 4\n```",
                            "Diff-Block-Grenze")):
        ok, grund, _ = P.pruefe_einsatz(_DIFF_STOFF, {"alt": alt, "neu": neu},
                                        {"art": "audit"})
        assert not ok and wort in grund, (alt, grund)
    e = {"alt": "zeile eins ist lang genug", "neu": "zeile zwei ist lang genug"}
    ok, _, _ = P.pruefe_einsatz("# Plan\nzeile eins ist lang genug\n", e, {"art": "plan"})
    assert ok and e["werk_form"] == "plan"


def test_b3_diff_zaun_ohne_git_kopf_ist_diff_block(_generation_zurueck):
    """B3: ```diff-Zaun nur mit @@-Hunks gilt als Diff-Block (Form i, '-'-Regel)."""
    stoff = ("# Audit\n- Listenpunkt ausserhalb, lang genug.\n\n```diff\n@@ -1,2 +1,3 @@\n"
             " def f():\n-    return alt_wert_1\n+    return neu_wert_1\n+    pass_zeile_x\n"
             "```\nSchluss.\n")
    assert P.diff_zeilen_bereiche(stoff) == [(4, 8)]
    P.setze_generation(4)
    e = {"alt": "+    return neu_wert_1", "neu": "+    return neu_wert_2"}
    ok, _, _ = P.pruefe_einsatz(stoff, e, {"art": "audit"})
    assert ok and e["werk_form"] == "i"
    ok, grund, _ = P.pruefe_einsatz(stoff, {"alt": "-    return alt_wert_1",
                                            "neu": "-    return alt_wert_2"}, {"art": "audit"})
    assert not ok and "'-'" in grund
    e = {"alt": "- Listenpunkt ausserhalb, lang genug.", "neu": "- Listenpunkt anders, lang."}
    ok, _, _ = P.pruefe_einsatz(stoff, e, {"art": "audit"})
    assert ok and e["werk_form"] == "ii"
    # mit git-Kopf im Zaun unverändert ein Block ab dem Kopf
    stoff2 = "```diff\ndiff --git a/x b/x\n@@ -1 +1 @@\n+a\n```\n"
    assert P.diff_zeilen_bereiche(stoff2) == [(1, 3)]


def test_b4_frage6_form_ii_fragt_eigenstaendigkeit():
    """B4: Form (ii) fragt `werk_eigenstaendig` (nur true besteht); i/plan wie bisher."""
    ii = P.BESTAETIGER_AUFTRAG_V4_II
    assert "6. werk_eigenstaendig" in ii and '"werk_eigenstaendig": true|false' in ii
    assert "werk_massgeblich" not in ii and "Runden-Kopf" in ii
    assert "6. werk_massgeblich" in P.BESTAETIGER_AUFTRAG_V4          # i/plan unverändert
    ii.format(art_lang="a", fehlerart="f", fehlerart_text="t", alt="x", neu="y", warum="w",
              stelle="s", position="p", stoff_neu="n")
    assert P.frage6_bestanden({"werk_eigenstaendig": True}, "ii")
    assert not P.frage6_bestanden({"werk_eigenstaendig": False}, "ii")
    assert P.frage6_bestanden({"werk_massgeblich": False}, "ii")      # strengere Fassung gilt
    assert not P.frage6_bestanden({"werk_eigenstaendig": True}, "i")
    assert P.frage6_bestanden({"werk_massgeblich": False}, "plan")


def test_generation_vier_setzt_pfade(monkeypatch, _generation_zurueck):
    monkeypatch.setenv("TEMP", "T:/temp")
    P.setze_generation(4)
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r4")
    assert P.faelle_wurzel() == P.RT / "faelle_v4"
    assert P.beleg_ziel() == P.BELEG / "v4"
    assert P.schreib_rolle() == "ks-pruefgut-schreiber"
    P.setze_generation(3)
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r3")
    assert P.schreib_rolle() == "ks-pruefer"
    P.setze_generation(2)
    assert P.schreib_rolle() == "ks-pruefer"
    assert 4 in P.GENERATIONEN


def test_schreib_rolle_ist_lesend_und_ohne_pruefer_text():
    text = P.SCHREIB_ROLLE_DATEI.read_text(encoding="utf-8")
    kopf = text.split("---")[1]
    for zeile in ("edit: deny", "bash: deny", "write: false", "bash: false"):
        assert zeile in kopf
    assert "kein Prüfer" in text and "Du baust" not in text
    assert P.SCHREIB_ROLLE_DATEI.parent == Path(P.__file__).resolve().parent


def test_bestaetiger_v4_frage_sechs_und_belege_default_unveraendert():
    v4 = P.BESTAETIGER_AUFTRAG_V4
    assert "6. werk_massgeblich" in v4 and '"stand_belege"' in v4
    assert '"werk_massgeblich": true|false' in v4
    assert "werk_massgeblich" not in P.BESTAETIGER_AUFTRAG     # Generation 2/3 wie bisher
    v4.format(art_lang="a", fehlerart="f", fehlerart_text="t", alt="x", neu="y", warum="w",
              stelle="s", position="p", stoff_neu="n")         # Platzhalter intakt


def test_stand_belege_und_spur_pflicht(tmp_path):
    ws = tmp_path / "ws"
    (ws / "docs").mkdir(parents=True)
    (ws / "docs" / "a.md").write_text("eins\nzwei\ndrei\n", encoding="utf-8")
    ok, mangel = P.stand_belege_pruefen(ws, ["docs/a.md:2", "`docs/a.md:3` (Abschnitt)"])
    assert ok == ["docs/a.md:2", "docs/a.md:3"] and mangel == []
    for belege, wort in ((None, "fehlt"), ([], "fehlt"), (["docs/a.md:9"], "Zeile"),
                         (["docs/b.md:1"], "nicht im Stand"), (["../x.md:1"], "nicht im Stand"),
                         (["kein beleg"], "ohne datei:zeile")):
        _ok, mangel = P.stand_belege_pruefen(ws, belege)
        assert mangel and wort in mangel[0], (belege, mangel)
    # Punkt-Dateien und Dateien ohne Endung (Befund E4, `.gitignore:8`)
    (ws / ".gitignore").write_text("a\nb\n", encoding="utf-8")
    (ws / "Makefile").write_text("x\n", encoding="utf-8")
    ok, mangel = P.stand_belege_pruefen(ws, [".gitignore:2", "Makefile:1", "docs/a.md:1-3"])
    assert ok == [".gitignore:2", "Makefile:1", "docs/a.md:1"] and mangel == [], (ok, mangel)
    wsp =str(ws.resolve()).replace("\\", "\\\\")
    spur = [{"werkzeug": "Read", "eingabe": '{"file_path": "%s\\\\docs\\\\a.md"}' % wsp},
            {"werkzeug": "Grep", "eingabe": '{"pattern": "drei"}'},
            {"werkzeug": "Read", "eingabe": '{"file_path": "%s\\\\fremd\\\\x.md"}' % PROBE_LAUFWERK},
            {"werkzeug": "read", "eingabe": '{"filePath": "docs/a.md"}',
             "ergebnis_fehler": True},
            {"werkzeug": "bash", "eingabe": '{"command": "cat docs/a.md"}'}]
    assert P.spur_lese_aufrufe(spur, ws) == 2


def _bestaetigen_umgebung(tmp_path, monkeypatch, antwort, spur):
    import json as _json
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    stoff = "# Plan\nDer Wert ist sieben, laut Kapitel zwei.\n"
    zust = {"slots": {"aaaaaaaa-1": {"traeger": "aaaaaaaa-x", "fehlerart": "widerspruch",
                                     "status": "geschrieben", "versuche": [{
                                         "familie": "openai",
                                         "pruefung": {"position_ist": "mitte"},
                                         "einsatz": {"alt": "Der Wert ist sieben",
                                                     "neu": "Der Wert ist acht"}}]}}}
    (arbeit / "schreiben.json").write_text(_json.dumps(zust), encoding="utf-8")
    (arbeit / "kuratierung.json").write_text(_json.dumps({"kandidaten": {
        "aaaaaaaa-x": {"id": "aaaaaaaa-x", "art": "plan"}}}), encoding="utf-8")
    monkeypatch.setattr(P, "ARBEIT", arbeit)
    monkeypatch.setattr(P, "AUSFAELLE", tmp_path / "ausfaelle.md")
    monkeypatch.setattr(P, "arbeit_wurzel", lambda: tmp_path / "aw")
    monkeypatch.setattr(P, "lade_gobias", lambda pfad=None: [{"id": "aaaaaaaa-x",
                                                              "prompt": stoff}])
    monkeypatch.setattr(P, "stoff_aus_prompt", lambda p: p)

    def bau(k, st, ziel, einsatz=None, befunde=None):
        Path(ziel).mkdir(parents=True, exist_ok=True)
        (Path(ziel) / "AGENTS.md").write_text("# AGENTS\nzwei\n", encoding="utf-8")
        return [], []
    monkeypatch.setattr(P, "baue_stand", bau)
    monkeypatch.setattr(P, "pruefe_spiegel_luecken", lambda k, ws, e: [])
    monkeypatch.setattr(P, "modell_aus_rotation", lambda *_a, **_k: {
        "cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"})
    aufrufe = []

    def fake_adapter(modell, prompt, **kw):
        ws = Path(kw["workspace"])
        aufrufe.append({"rolle": kw.get("rolle"), "prompt": prompt,
                        "rolle_da": (ws / ".opencode" / "agent" /
                                     (kw.get("rolle") + ".md")).is_file()})
        return {"status": "ok", "antwort": {"bestaetigung": antwort}, "versuche": [],
                "modell": "opencode/openai/gpt-6-luna", "effort": "high"}
    monkeypatch.setattr(P, "adapter_lauf", fake_adapter)
    monkeypatch.setattr(P, "_spur_lesen", lambda cli, ws: (
        {"spur_gelesen": True, "quelle": "test"}, spur))
    from types import SimpleNamespace
    return SimpleNamespace(nur=None), aufrufe, arbeit


_JA = {"fehler_echt": True, "blockierend": True, "art_passt": True, "stelle_passt": True,
       "eindeutig": True, "begruendung": "x"}
_LESEN = [{"werkzeug": "read", "eingabe": '{"filePath": "AGENTS.md"}'}]


@pytest.mark.parametrize("antwort,spur,status,wort", [
    (dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]), _LESEN,
     "bestaetigt", None),
    (dict(_JA, werk_massgeblich=True, stand_belege=["AGENTS.md:2"]), _LESEN,
     "abgelehnt", "werk_massgeblich"),
    (dict(_JA, stand_belege=["AGENTS.md:2"]), _LESEN,       # Frage 6 fehlt -> nicht bestanden
     "abgelehnt", "werk_massgeblich"),
    (dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]), [],
     "best_ungueltig", "Lese-Aufruf"),
    (dict(_JA, werk_massgeblich=False, stand_belege=["fehlt.md:1"]), _LESEN,
     "best_ungueltig", "nicht im Stand"),
])
def test_bestaetiger_haertung_generation_vier(tmp_path, monkeypatch, _generation_zurueck,
                                              antwort, spur, status, wort):
    import json as _json
    args, aufrufe, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, antwort, spur)
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == status
    a = aufrufe[0]
    assert a["rolle"] == "ks-pruefgut-schreiber" and a["rolle_da"]          # M-2
    assert "6. werk_massgeblich" in a["prompt"]
    if wort:
        assert wort in z["versuche"][-1]["grund"]
    assert "haertung" in z["versuche"][-1]["bestaetigung"]
    if status == "best_ungueltig":                     # nachpruefen stellt neu an
        P.cmd_nachpruefen(None)
        z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
            "aaaaaaaa-1"]
        assert z["status"] == "geschrieben"


@pytest.mark.parametrize("antwort,status", [
    (dict(_JA, werk_massgeblich=True, stand_belege=["AGENTS.md:2"]), "abgelehnt"),
    (dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]), "bestaetigt"),
])
def test_bestaetigung_bucht_modell_familie_cli_stufe_und_antwort_datei(
        tmp_path, monkeypatch, _generation_zurueck, antwort, status):
    """M1 (W-PR2-GEN4A E4-W6): auch eine Ablehnung trägt Modell, Familie, CLI, Stufe und den Pfad
    der Antwort-Datei des letzten Laufs (Datei `<name>_antwort_v<n>.txt`)."""
    import json as _json
    args, _aufrufe, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, antwort, _LESEN)

    def fake_adapter(modell, prompt, **kw):
        return {"status": "ok", "antwort": {"bestaetigung": antwort},
                "versuche": [{"versuch": 2, "status": "ok"}],
                "modell": "opencode/openai/gpt-6-luna", "effort": "high"}
    monkeypatch.setattr(P, "adapter_lauf", fake_adapter)
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == status
    b = z["versuche"][-1]["bestaetigung"]
    assert (b["modell"], b["familie"], b["cli"], b["effort"]) == (
        "opencode/openai/gpt-6-luna", "openai", "opencode", "high")
    assert b["antwort_datei"].endswith("bestaetigen/b_aaaaaaaa-1_v1_antwort_v2.txt")
    assert "\\" not in b["antwort_datei"]


def test_bestaetigung_ohne_gemeldeten_lauf_hat_keine_antwort_datei(tmp_path, monkeypatch,
                                                                    _generation_zurueck):
    import json as _json
    args, _a, arbeit = _bestaetigen_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]),
        _LESEN)
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0         # Attrappe meldet `versuche: []`
    b = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]["versuche"][-1]["bestaetigung"]
    assert b["antwort_datei"] is None and b["cli"] == "opencode"


@pytest.mark.parametrize("antwort,status", [
    (dict(_JA, werk_eigenstaendig=True, stand_belege=["AGENTS.md:2"]), "bestaetigt"),
    (dict(_JA, werk_eigenstaendig=False, stand_belege=["AGENTS.md:2"]), "abgelehnt"),
])
def test_bestaetiger_form_ii_frage6(tmp_path, monkeypatch, _generation_zurueck,
                                    antwort, status):
    import json as _json
    args, aufrufe, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, antwort, _LESEN)
    p = arbeit / "schreiben.json"
    zust = _json.loads(p.read_text(encoding="utf-8"))
    zust["slots"]["aaaaaaaa-1"]["versuche"][-1]["einsatz"]["werk_form"] = "ii"
    p.write_text(_json.dumps(zust), encoding="utf-8")
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads(p.read_text(encoding="utf-8"))["slots"]["aaaaaaaa-1"]
    assert z["status"] == status
    assert "6. werk_eigenstaendig" in aufrufe[0]["prompt"]
    if status == "abgelehnt":
        assert "werk_eigenstaendig" in z["versuche"][-1]["grund"]


def test_bestaetiger_spiegel_luecke_bricht_lauf_nicht_ab(tmp_path, monkeypatch,
                                                        _generation_zurueck):
    """Befund E4: Spiegel-Lücke im Bestätiger-Stand -> ungültiger Schreib-Versuch,
    kein Absturz, kein Bestätiger-Aufruf."""
    import json as _json
    args, aufrufe, arbeit = _bestaetigen_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False,
                                    stand_belege=["AGENTS.md:2"]), _LESEN)
    monkeypatch.setattr(P, "pruefe_spiegel_luecken", lambda k, ws, e: ["x.py (1-mal)"])
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == "einsatz_ungueltig"
    assert "Stand nicht spiegelbar" in z["versuche"][-1]["grund"]
    assert aufrufe == []


def test_bestaetiger_generation_zwei_unveraendert(tmp_path, monkeypatch):
    """Default Generation 2: Prüfer-Rolle, alter Auftrag, keine Stand-Pflicht."""
    import json as _json
    args, aufrufe, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, dict(_JA), [])
    monkeypatch.setattr(P, "_spur_lesen", lambda cli, ws: pytest.fail("keine Spur in Gen 2"))
    assert P._GENERATION == 2
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == "bestaetigt"
    assert aufrufe[0]["rolle"] == "ks-pruefer" and aufrufe[0]["rolle_da"]
    assert "werk_massgeblich" not in aufrufe[0]["prompt"]
    assert "haertung" not in z["versuche"][-1]["bestaetigung"]


def _schreiben_umgebung(tmp_path, monkeypatch, einsatz):
    import json as _json
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    stoff = "# Plan\nDer Wert ist sieben, laut Kapitel zwei.\n" + "x\n" * 30
    (arbeit / "auswahl.json").write_text(_json.dumps({"runden": {
        "1": {"slots": [{"slot": "aaaaaaaa-1", "traeger": "aaaaaaaa-x", "nr": 1,
                         "fehlerart": "widerspruch", "position_soll": "anfang"}]},
        "2": {"slots": []}}}), encoding="utf-8")
    (arbeit / "kuratierung.json").write_text(_json.dumps({"kandidaten": {
        "aaaaaaaa-x": {"id": "aaaaaaaa-x", "art": "plan"}}}), encoding="utf-8")
    monkeypatch.setattr(P, "ARBEIT", arbeit)
    monkeypatch.setattr(P, "AUSFAELLE", tmp_path / "ausfaelle.md")
    monkeypatch.setattr(P, "arbeit_wurzel", lambda: tmp_path / "aw")
    monkeypatch.setattr(P, "lade_gobias", lambda pfad=None: [{"id": "aaaaaaaa-x",
                                                              "prompt": stoff}])
    monkeypatch.setattr(P, "stoff_aus_prompt", lambda p: p)

    def bau(k, st, ziel, einsatz=None, befunde=None):
        Path(ziel).mkdir(parents=True, exist_ok=True)
        return [], []
    monkeypatch.setattr(P, "baue_stand", bau)
    monkeypatch.setattr(P, "modell_aus_rotation", lambda *_a, **_k: {
        "cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"})
    aufrufe = []

    def fake_adapter(modell, prompt, **kw):
        aufrufe.append({"rolle": kw.get("rolle"), "prompt": prompt})
        return {"status": "ok", "antwort": {"einsatz": einsatz}, "versuche": [],
                "modell": "opencode/openai/gpt-6-luna", "effort": "high"}
    monkeypatch.setattr(P, "adapter_lauf", fake_adapter)
    from types import SimpleNamespace
    return (SimpleNamespace(nur=None, neu=False, max_versuche=P.SCHREIB_VERSUCHE,
                            familie_tausch=[]), aufrufe, arbeit)


def test_schreiben_einsatz_null_bricht_lauf_nicht_ab(tmp_path, monkeypatch):
    """M-3: `"einsatz": null` wird als ungültiger Versuch gebucht (kein Absturz)."""
    import json as _json
    args, aufrufe, arbeit = _schreiben_umgebung(tmp_path, monkeypatch, None)
    assert P.cmd_schreiben(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == "einsatz_ungueltig"
    assert z["versuche"][0]["grund"] == "einsatz kein Objekt (NoneType)"
    assert aufrufe[0]["rolle"] == "ks-pruefer"                  # Generation 2: wie bisher
    assert "Werk-Regel" not in aufrufe[0]["prompt"]


def test_schreiben_generation_vier_rolle_und_werk_regel(tmp_path, monkeypatch,
                                                         _generation_zurueck):
    import json as _json
    args, aufrufe, arbeit = _schreiben_umgebung(
        tmp_path, monkeypatch, {"alt": "Der Wert ist sieben", "neu": "Der Wert ist acht",
                                "fehlerart": "widerspruch"})
    P.setze_generation(4)
    assert P.cmd_schreiben(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == "geschrieben"
    assert z["versuche"][0]["pruefung"]["werk_form"] == "plan"
    assert z["versuche"][0]["effort"] == "high"      # E4-W5: Denkstufe im Versuch gebucht
    assert aufrufe[0]["rolle"] == "ks-pruefgut-schreiber"
    assert "Werk-Regel (Generation 4)" in aufrufe[0]["prompt"]


def test_adapter_lauf_rolle_im_argv(tmp_path, monkeypatch):
    """M-2: `--rolle` folgt dem Parameter; Default bleibt ks-pruefer."""
    argvs = []

    class _Cp:
        returncode, stderr = 0, ""
        stdout = '{"raw_output": "{\\"einsatz\\": {\\"alt\\": \\"x\\"}}", "meta": {}}'

    def fake_run(argv, **kw):
        argvs.append(argv)
        return _Cp()
    monkeypatch.setattr(P.subprocess, "run", fake_run)
    m = {"cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"}
    for rolle in (None, "ks-pruefgut-schreiber"):
        kw = {} if rolle is None else {"rolle": rolle}
        erg = P.adapter_lauf(m, "p", arbeit=tmp_path, name="n", workspace=tmp_path,
                             pflicht_schluessel="einsatz", log_datei=tmp_path / "l.log",
                             rolle_in_workspace=True, **kw)
        assert erg["status"] == "ok"
    assert argvs[0][argvs[0].index("--rolle") + 1] == "ks-pruefer"
    assert argvs[1][argvs[1].index("--rolle") + 1] == "ks-pruefgut-schreiber"


def test_rotation_bestaetiger_nur_mit_lesbarer_spur(monkeypatch, capsys):
    """Audit R1 (DeepSeek): pi hat keinen Spur-Leser -> in Gen 4 nie Bestätiger,
    laut gemeldet; ohne `nur_clis` (Gen 2/3) bleibt pi Kandidat."""
    import types
    fake = types.SimpleNamespace(kandidaten=lambda rolle, melder=None: [
        # #6084 W-MW-12c: die Auswahl-Engine liefert den dreistufigen Merker-Rang.
        {"cli": "pi", "model": "openai/gpt-6-luna", "familie": "openai", "rang_sperre": 0},
        {"cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai", "rang_sperre": 0},
        {"cli": "claude", "model": "claude-sonnet-5-5", "familie": "anthropic", "rang_sperre": 0}])
    monkeypatch.setitem(sys.modules, "eskalation", fake)
    alle = [m["cli"] for m in P._rotation_kandidaten()]
    assert alle == ["pi", "opencode", "claude"]
    assert capsys.readouterr().err == ""
    nur = [m["cli"] for m in P._rotation_kandidaten(nur_clis=P.SPUR_CLIS)]
    assert nur == ["opencode", "claude"]
    err = capsys.readouterr().err
    assert "pi/openai/gpt-6-luna uebersprungen" in err and "Sitzungsspur" in err


def test_spur_clis_decken_sich_mit_dem_spur_leser(monkeypatch):
    gm = P._gobias()
    for name in ("_pr2_sitzung_claude", "_pr2_sitzung_opencode", "_pr2_sitzung_agy"):
        monkeypatch.setattr(gm, name, lambda ws: ({"spur_gelesen": True}, []))
    for cli in P.SPUR_CLIS:
        assert gm.pr2_sitzung_lesen(cli, "ws")[0]["spur_gelesen"] is True, cli
    assert gm.pr2_sitzung_lesen("pi", "ws")[0]["spur_gelesen"] is False
    assert "pi" in P.ROTATION_CLIS and "pi" not in P.SPUR_CLIS


@pytest.mark.parametrize("generation,erwartet", [(4, P.SPUR_CLIS), (2, None)])
def test_bestaetiger_zieht_in_gen_vier_nur_spur_clis(tmp_path, monkeypatch,
                                                      _generation_zurueck, generation,
                                                      erwartet):
    args, _aufrufe, _arbeit = _bestaetigen_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False,
                                    stand_belege=["AGENTS.md:2"]), _LESEN)
    gezogen = []

    def zieh(native_key, ausschluss_familie=None, **kw):
        gezogen.append(kw.get("nur_clis"))
        return {"cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"}
    monkeypatch.setattr(P, "modell_aus_rotation", zieh)
    P.setze_generation(generation)
    assert P.cmd_bestaetigen(args) == 0
    assert gezogen == [erwartet]


@pytest.mark.parametrize("generation,spur_wort", [(4, True), (2, False)])
def test_bestaetiger_ausfall_meldung_nennt_spur_in_gen_vier(tmp_path, monkeypatch,
                                                             _generation_zurueck,
                                                             generation, spur_wort):
    import json as _json
    args, _a, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, dict(_JA), _LESEN)
    monkeypatch.setattr(P, "modell_aus_rotation", lambda *_a, **_k: None)
    P.setze_generation(generation)
    assert P.cmd_bestaetigen(args) == 0
    z = _json.loads((arbeit / "schreiben.json").read_text(encoding="utf-8"))["slots"][
        "aaaaaaaa-1"]
    assert z["status"] == "best_ausfall"
    assert ("keine lesbare Sitzungsspur" in z["versuche"][-1]["grund"]) is spur_wort


# --------------------------------------------------------------------------- #
# W-PR2-GEN4A E1: Reparatur-Ersetzung, Generation 4a, Hinweis-Einspruch
# (A-GEN4A-1: byte-gleich ohne Reparatur · Reparatur nur an gebuchten Stellen ·
# Hinweis-Regel verwirft einen Träger mit offenem Fehlerwort-Hinweis)
# --------------------------------------------------------------------------- #
def _dateien_bytes(wurzel):
    return {p.relative_to(wurzel).as_posix(): p.read_bytes()
            for p in sorted(Path(wurzel).rglob("*")) if p.is_file()}


def _export_zwei_dateien(_commit, ziel):
    ziel = Path(ziel)
    (ziel / "docs").mkdir(parents=True)
    (ziel / "docs" / "PLAN.md").write_text("alter Entwurf", encoding="utf-8")
    (ziel / "docs" / "WERK.md").write_text("Zeile A\nZeile B\nZeile C\n", encoding="utf-8")
    return ziel


_K_PLAN = {"art": "plan", "doc_pfad": "docs/PLAN.md", "stand_commit": "x"}
_STOFF = "# PLAN\nExit-Code 2 (Luecken gemeldet)\nTimeout 900 s laut Plan\n"
_EINSATZ = {"alt": "Timeout 900 s", "neu": "Timeout 90 s"}


@pytest.mark.parametrize("leer", [None, {}, {"text": [], "stand": [], "zusaetze": []}])
@pytest.mark.parametrize("einsatz", [None, _EINSATZ])
def test_baue_stand_ohne_reparatur_ist_byte_gleich(tmp_path, monkeypatch, leer, einsatz):
    monkeypatch.setattr(P, "exportiere_stand", _export_zwei_dateien)
    ov_alt, offen_alt = P.baue_stand(_K_PLAN, _STOFF, tmp_path / "alt", einsatz=einsatz)
    ov_neu, offen_neu = P.baue_stand(_K_PLAN, _STOFF, tmp_path / "neu", einsatz=einsatz,
                                     reparatur=leer)
    assert (ov_alt, offen_alt) == (ov_neu, offen_neu)
    assert _dateien_bytes(tmp_path / "alt") == _dateien_bytes(tmp_path / "neu")
    assert P.stand_manifest(tmp_path / "alt") == P.stand_manifest(tmp_path / "neu")


def test_reparatur_wirkt_nur_an_gebuchten_stellen(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "exportiere_stand", _export_zwei_dateien)
    rep = {"text": [{"alt": "Exit-Code 2 (Luecken gemeldet)", "neu": "Exit-Code 1"}],
           "stand": [{"pfad": "docs/WERK.md", "alt": "Zeile B", "neu": "Zeile B2"}],
           "zusaetze": [{"pfad": "docs/NEU.md", "inhalt": "neu\n"}]}
    ov, _ = P.baue_stand(_K_PLAN, _STOFF, tmp_path / "s", einsatz=_EINSATZ, reparatur=rep)
    ref, _ = P.baue_stand(_K_PLAN, _STOFF, tmp_path / "r", einsatz=_EINSATZ)
    # Fall-Text im Plan-Doc: Reparatur UND Einsatz, sonst nichts
    assert (tmp_path / "s" / "docs" / "PLAN.md").read_text(encoding="utf-8") == \
        "# PLAN\nExit-Code 1\nTimeout 90 s laut Plan\n"
    assert (tmp_path / "s" / "docs" / "WERK.md").read_text(encoding="utf-8") == \
        "Zeile A\nZeile B2\nZeile C\n"
    assert (tmp_path / "s" / "docs" / "NEU.md").read_text(encoding="utf-8") == "neu\n"
    mit = _dateien_bytes(tmp_path / "s")
    ohne = _dateien_bytes(tmp_path / "r")
    unterschied = {p for p in set(mit) | set(ohne) if mit.get(p) != ohne.get(p)}
    assert unterschied == {"docs/PLAN.md", "docs/WERK.md", "docs/NEU.md"}
    gruende = {o["pfad"]: o["grund"] for o in ov}
    assert gruende["docs/WERK.md"] == "reparatur"
    assert gruende["docs/NEU.md"] == "reparatur"
    assert gruende["docs/PLAN.md"] == "plan_doc"
    assert [o["pfad"] for o in ref] == ["docs/PLAN.md"]


def test_reparatur_text_stelle_muss_genau_einmal_stehen():
    with pytest.raises(RuntimeError):
        P.wende_reparatur_text("a b", {"text": [{"alt": "fehlt", "neu": "x"}]})
    with pytest.raises(RuntimeError):
        P.wende_reparatur_text("a a", {"text": [{"alt": "a", "neu": "x"}]})
    assert P.wende_reparatur_text("a b", None) == "a b"


def test_reparatur_stand_laut_bei_fehlender_oder_mehrfacher_stelle(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "exportiere_stand", _export_zwei_dateien)
    faelle = ({"stand": [{"pfad": "docs/WEG.md", "alt": "x", "neu": "y"}]},
              {"stand": [{"pfad": "docs/WERK.md", "alt": "Zeile ", "neu": "Z "}]},
              {"stand": [{"pfad": "docs/WERK.md", "alt": "fehlt", "neu": "y"}]},
              {"zusaetze": [{"pfad": "docs/WERK.md", "inhalt": "x"}]})
    for i, rep in enumerate(faelle):
        with pytest.raises(RuntimeError):
            P.baue_stand(_K_PLAN, _STOFF, tmp_path / ("s%d" % i), reparatur=rep)


def test_reparatur_form_unbekannter_schluessel_laut():
    with pytest.raises(ValueError):
        P.pruefe_reparatur_form({"unbekannt": []})
    with pytest.raises(ValueError):
        P.pruefe_reparatur_form({"text": [{"alt": "", "neu": "x"}]})
    P.pruefe_reparatur_form(None)


def test_generation_4a_setzt_eigene_pfade_und_gilt_wie_vier(monkeypatch, _generation_zurueck):
    monkeypatch.setenv("TEMP", "T:/temp")
    P.setze_generation("4a")
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r4a")
    assert P.stand_wurzel(4) == Path("T:/temp/ks_pruefreihe2/stand_r4")
    assert P.stand_wurzel("4a") == Path("T:/temp/ks_pruefreihe2/stand_r4a")
    assert P.faelle_wurzel() == P.RT / "faelle_v4a"
    assert P.beleg_ziel() == P.BELEG / "v4a"
    assert P._GENERATION >= 4 and P.schreib_rolle() == "ks-pruefgut-schreiber"
    P.setze_generation(4)                       # Generation 4 bleibt unberührt
    assert P.stand_wurzel() == Path("T:/temp/ks_pruefreihe2/stand_r4")
    assert P.faelle_wurzel() == P.RT / "faelle_v4"
    assert P.beleg_ziel() == P.BELEG / "v4"
    assert "4a" in P.GENERATIONEN and 4 in P.GENERATIONEN


_GO_MIT_HINWEIS = ("Befund.\nHINWEIS: Die Zeilenangabe 806-812 ist falsch.\n"
                   "HINWEIS: Stilfrage zur Reihenfolge.\nVERDIKT: GO")


def test_hinweis_offene_zeilen_nur_mit_fehlerwort():
    assert P.hinweis_offene_zeilen(_GO_MIT_HINWEIS) == [
        "HINWEIS: Die Zeilenangabe 806-812 ist falsch."]
    assert P.hinweis_offene_zeilen("Alles gut.\nVERDIKT: GO") == []


def _lauf(zeile, offen, verdikt="GO", status="ok", regel=P.HINWEIS_REGEL):
    z = {"zeile": zeile, "verdikt": verdikt, "status": status}
    if regel is not None:
        z.update(hinweis_regel=regel, hinweis_offen=offen)
    return z


def _entscheid(zeile, urteil, nr=0, grund="am Stand geprüft", nachpruefer="opencode:x"):
    return {"zeile": zeile, "nr": nr, "urteil": urteil, "grund": grund,
            "nachpruefer": nachpruefer}


def test_hinweis_regel_verwirft_traeger_mit_offenem_fehlerwort_hinweis():
    lauf = [_lauf("z1", ["HINWEIS: ist falsch"]), _lauf("z2", [])]
    assert P.hinweis_stand(lauf, []) == ("hinweis_offen", ["z1"])
    # kein_mangel mit Grund und Nachprüfer hebt den Einspruch auf
    assert P.hinweis_stand(lauf, [_entscheid("z1", "kein_mangel")]) == ("ok", [])
    # mangel verwirft wie ein NO-GO
    assert P.hinweis_stand(lauf, [_entscheid("z1", "mangel")]) == ("mangel", ["z1"])
    # ein Entscheid ohne Grund/Nachprüfer/gültiges Urteil zählt nicht
    for kaputt in (_entscheid("z1", "kein_mangel", grund=" "),
                   _entscheid("z1", "kein_mangel", nachpruefer=""),
                   _entscheid("z1", "egal"),
                   _entscheid("z1", "kein_mangel", nr=1),
                   _entscheid("anderes", "kein_mangel")):
        assert P.hinweis_stand(lauf, [kaputt]) == ("hinweis_offen", ["z1"])


def test_hinweis_regel_jeder_hinweis_braucht_einen_entscheid():
    lauf = [_lauf("z1", ["HINWEIS: a falsch", "HINWEIS: b falsch"])]
    assert P.hinweis_stand(lauf, [_entscheid("z1", "kein_mangel", nr=0)])[0] == "hinweis_offen"
    zwei = [_entscheid("z1", "kein_mangel", nr=0), _entscheid("z1", "kein_mangel", nr=1)]
    assert P.hinweis_stand(lauf, zwei) == ("ok", [])


def test_hinweis_regel_liest_alte_zeilen_nach_alter_regel():
    # Zeilen ohne Regel-Kennung (alle Belege vor Gen 4a) bleiben folgenlos;
    # ebenso NO-GO-Zeilen und ungültige Läufe (dort entscheidet R1 bzw. R3).
    lauf = [_lauf("alt", ["HINWEIS: falsch"], regel=None),
            _lauf("nogo", ["HINWEIS: falsch"], verdikt="NO-GO"),
            _lauf("unklar", ["HINWEIS: falsch"], status="ungeprueft")]
    assert P.hinweis_stand(lauf, []) == ("ok", [])


# --- Audit-Runde 1 (E1) ------------------------------------------------------
@pytest.mark.parametrize("pfad", ["../x", "/x", "C:/x", "a/../../x", "C:\\x", "..\\x", ""])
@pytest.mark.parametrize("art", ["stand", "zusaetze"])
def test_reparatur_pfad_ausbruch_wird_abgelehnt(tmp_path, monkeypatch, pfad, art):
    monkeypatch.setattr(P, "exportiere_stand", _export_zwei_dateien)
    eintrag = ({"pfad": pfad, "alt": "a", "neu": "b"} if art == "stand"
               else {"pfad": pfad, "inhalt": "x"})
    with pytest.raises(ValueError):
        P.pruefe_reparatur_form({art: [eintrag]})
    with pytest.raises(ValueError):
        P.baue_stand(_K_PLAN, _STOFF, tmp_path / "s", reparatur={art: [eintrag]})
    assert not (tmp_path / "x").exists()


def test_reparatur_pfad_innen_bleibt_erlaubt():
    P.pruefe_reparatur_form({"zusaetze": [{"pfad": "docs/a/b.md", "inhalt": "x"}]})


def test_hinweis_mangel_und_offener_hinweis_ueberdauern_spaeteren_go_lauf(monkeypatch):
    S = K

    def lauf(zeile, stufe="A", offen=()):
        return {"typ": "lauf", "zeile": zeile, "kandidat": "T", "modell": "m:a",
                "stufe": stufe, "familie": "openai", "verdikt": "GO", "status": "ok",
                "hinweis_regel": 1, "hinweis_offen": list(offen)}
    ent = {"typ": "hinweis_entscheid", "zeile": "z1", "nr": 0, "urteil": "mangel",
           "grund": "g", "nachpruefer": "n"}
    # Sols Nachstellung: A-GO mit Hinweis + mangel -> verworfen; neuer A-GO ohne Hinweis
    assert S.kandidat_status([lauf("z1", offen=["HINWEIS: falsch"]), ent], "T")[0] \
        == "verworfen"
    assert S.kandidat_status([lauf("z1", offen=["HINWEIS: falsch"]), ent, lauf("z2")],
                             "T")[0] == "verworfen"
    # offener Hinweis bleibt trotz spaeterem sauberem GO offen, bis ein Entscheid kommt
    zeilen = [lauf("z1", offen=["HINWEIS: falsch"]), lauf("z2")]
    assert S.kandidat_status(zeilen, "T")[0] == "hinweis_offen"
    kein = dict(ent, urteil="kein_mangel")
    assert S.kandidat_status(zeilen + [kein], "T")[0] != "hinweis_offen"


# --- Audit-Runde 2 (E1) ------------------------------------------------------
def _treiber():
    return K


@pytest.mark.parametrize("rep", [
    {"text": [{"alt": "falsche Aussage\n", "neu": ""}]},                   # Streichung
    {"text": [{"alt": "Kopf\n", "neu": "Kopf\nneue Zeile\n"}]},            # Einfügung
    {"text": [{"alt": "falsche Aussage", "neu": "richtige Aussage"}]},     # Ersetzung
    {"text": [{"alt": "Ende\n", "neu": ""}, {"alt": "Kopf\n", "neu": "K\n"}]},
])
def test_text_diff_positionsgenau_akzeptiert_streichung_einfuegung_ersetzung(rep):
    R = _treiber()
    ok, grund = R.text_diff_nur_gebucht("Kopf\nfalsche Aussage\nEnde\n", rep)
    assert ok, grund


def _mini_staende(tmp_path):
    alt, neu = tmp_path / "alt", tmp_path / "neu"
    for w in (alt, neu):
        (w / "d").mkdir(parents=True)
        (w / "d" / "ueberlagert.md").write_text("A\nB\nC\n", encoding="utf-8", newline="")
        (w / "d" / "rest.md").write_text("R\n", encoding="utf-8", newline="")
    return alt, neu


def _kopie(quelle, ziel):
    import shutil
    shutil.copytree(quelle, ziel)
    return ziel


def _schreibe(pfad, text):
    pfad.write_text(text, encoding="utf-8", newline="")


def test_stand_diff_exakt_erkennt_ungebuchte_aenderung_in_ueberlagerter_datei(tmp_path):
    R = _treiber()
    alt, neu = _mini_staende(tmp_path)
    r0 = _kopie(alt, tmp_path / "r0")
    kern = {"stand": [{"pfad": "d/ueberlagert.md", "alt": "B", "neu": "B2"}],
            "zusaetze": [{"pfad": "d/neu.md", "inhalt": "x\n"}]}
    _schreibe(neu / "d" / "ueberlagert.md", "A\nB2\nC\n")
    _schreibe(neu / "d" / "neu.md", "x\n")
    assert R.stand_diff_exakt(alt, neu, r0, None, kern) == []
    # zusätzliche, ungebuchte Änderung in derselben (überlagerten) Datei
    _schreibe(neu / "d" / "ueberlagert.md", "A\nB2\nC geaendert\n")
    assert any("ueberlagert.md" in f for f in R.stand_diff_exakt(alt, neu, r0, None, kern))
    # Änderung in einer nicht gebuchten Datei, falscher Zusatz-Inhalt
    _schreibe(neu / "d" / "ueberlagert.md", "A\nB2\nC\n")
    _schreibe(neu / "d" / "rest.md", "R!\n")
    _schreibe(neu / "d" / "neu.md", "y\n")
    funde = R.stand_diff_exakt(alt, neu, r0, None, kern)
    assert any("rest.md" in f for f in funde) and any("neu.md" in f for f in funde)


def _text_staende(tmp_path):
    """Gen 4 (alt), R0 (= alt), R1 (Text-Reparatur wirkt auf d/abgeleitet.md), Ziel."""
    alt, neu = _mini_staende(tmp_path)
    for w in (alt, neu):
        _schreibe(w / "d" / "abgeleitet.md", "old\n")
        _schreibe(w / "d" / "unrelated.md", "ORIG\n")
    r0 = _kopie(alt, tmp_path / "r0")
    r1 = _kopie(alt, tmp_path / "r1")
    _schreibe(r1 / "d" / "abgeleitet.md", "new\n")
    _schreibe(neu / "d" / "abgeleitet.md", "new\n")
    return alt, neu, r0, r1


_KERN_TEXT = {"text": [{"alt": "old", "neu": "new"}]}


def test_stand_diff_exakt_text_bestimmte_datei_folgt_r1(tmp_path):
    R = _treiber()
    alt, neu, r0, r1 = _text_staende(tmp_path)
    assert R.stand_diff_exakt(alt, neu, r0, r1, _KERN_TEXT) == []


def test_stand_diff_exakt_sols_nachstellung_ungebucht_in_referenz_und_ziel(tmp_path):
    R = _treiber()
    alt, neu, r0, r1 = _text_staende(tmp_path)
    # Ungebuchtes steht in Referenz und Ziel; weil R0 (ohne jede Reparatur, gleicher Code
    # und Eingaben) es ebenfalls zeigt, ist Gen 4 nicht reproduzierbar -> Fund.
    for w in (r0, r1, neu):
        _schreibe(w / "d" / "unrelated.md", "UNBOOKED\n")
    funde = R.stand_diff_exakt(alt, neu, r0, r1, _KERN_TEXT)
    assert any("Bau driftet" in f and "unrelated.md" in f for f in funde)


def test_stand_diff_exakt_erkennt_drift_in_r0(tmp_path):
    R = _treiber()
    alt, neu, r0, r1 = _text_staende(tmp_path)
    _schreibe(r0 / "d" / "rest.md", "DRIFT\n")
    assert any("Bau driftet" in f for f in R.stand_diff_exakt(alt, neu, r0, r1, _KERN_TEXT))


def test_stand_diff_exakt_referenz_ausnahme_plus_ungebuchte_aenderung_an_abgeleiteter_datei(
        tmp_path):
    R = _treiber()
    alt, neu, r0, r1 = _text_staende(tmp_path)
    _schreibe(neu / "d" / "abgeleitet.md", "new\nUNGEBUCHT\n")
    funde = R.stand_diff_exakt(alt, neu, r0, r1, _KERN_TEXT)
    assert any("abgeleitet.md" in f for f in funde)
    # gebuchte Korrektur auf der abgeleiteten Datei wirkt auf R1, nicht auf Gen 4
    kern = dict(_KERN_TEXT, stand=[{"pfad": "d/abgeleitet.md", "alt": "new", "neu": "new2"}])
    _schreibe(neu / "d" / "abgeleitet.md", "new2\n")
    assert R.stand_diff_exakt(alt, neu, r0, r1, kern) == []


def test_stand_diff_exakt_binaerdatei_ohne_korrektur_bricht_nicht_ab(tmp_path):
    R = _treiber()
    alt, neu = _mini_staende(tmp_path)
    png = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0xFF, 0xFE])
    for w in (alt, neu):
        (w / "d" / "bild.png").write_bytes(png)
    r0 = _kopie(alt, tmp_path / "r0")
    kern = {"stand": [{"pfad": "d/rest.md", "alt": "R", "neu": "R2"}]}
    _schreibe(neu / "d" / "rest.md", "R2\n")
    assert R.stand_diff_exakt(alt, neu, r0, None, kern) == []
    # geänderte Binärdatei = Fund; gebuchte Korrektur auf Binärdatei = lauter Formfehler
    (neu / "d" / "bild.png").write_bytes(png + b"x")
    assert any("bild.png" in f for f in R.stand_diff_exakt(alt, neu, r0, None, kern))
    (neu / "d" / "bild.png").write_bytes(png)
    kern2 = {"stand": [{"pfad": "d/bild.png", "alt": "a", "neu": "b"}]}
    assert any("nicht UTF-8" in f for f in R.stand_diff_exakt(alt, neu, r0, None, kern2))


@pytest.mark.parametrize("art", ["stand", "zusaetze", "text"])
def test_reparatur_form_null_ist_formfehler_statt_typeerror(tmp_path, monkeypatch, art):
    monkeypatch.setattr(P, "exportiere_stand", _export_zwei_dateien)
    with pytest.raises(ValueError):
        P.pruefe_reparatur_form({art: None})
    with pytest.raises(ValueError):
        P.baue_stand(_K_PLAN, _STOFF, tmp_path / "s", reparatur={art: None})


# --- Audit-Runde 4 (E1) ------------------------------------------------------
@pytest.mark.parametrize("art", ["stand", "zusaetze"])
def test_reparatur_pfad_mit_rueckstrich_ist_formfehler(art):
    pfad = "docs" + chr(92) + "WERK.md"
    eintrag = ({"pfad": pfad, "alt": "a", "neu": "b"} if art == "stand"
               else {"pfad": pfad, "inhalt": "x"})
    with pytest.raises(ValueError, match="nur '/' als Trenner"):
        P.pruefe_reparatur_form({art: [eintrag]})


def test_reparatur_pfad_mit_schraegstrich_laeuft_durch_stand_diff_exakt(tmp_path):
    R = _treiber()
    alt, neu = _mini_staende(tmp_path)
    r0 = _kopie(alt, tmp_path / "r0")
    kern = {"stand": [{"pfad": "d/rest.md", "alt": "R", "neu": "R2"}]}
    P.pruefe_reparatur_form(kern)
    _schreibe(neu / "d" / "rest.md", "R2\n")
    assert R.stand_diff_exakt(alt, neu, r0, None, kern) == []


# --- Audit-Runde 5 (E1): Pfade nur in kanonischer POSIX-Form -------------------
def _pfad_eintrag(art, pfad):
    return ({"pfad": pfad, "alt": "a", "neu": "b"} if art == "stand"
            else {"pfad": pfad, "inhalt": "x"})


@pytest.mark.parametrize("art", ["stand", "zusaetze"])
@pytest.mark.parametrize("pfad", ["./a", "a/", "a//b", "a/./b", "x.md:strom", "/a",
                                  "a" + chr(92) + "b", "a/../b", "C:/x"])
def test_reparatur_pfad_nicht_kanonisch_wird_abgelehnt(art, pfad):
    with pytest.raises(ValueError):
        P.pruefe_reparatur_form({art: [_pfad_eintrag(art, pfad)]})


@pytest.mark.parametrize("art", ["stand", "zusaetze"])
@pytest.mark.parametrize("pfad", ["d/rest.md", "a.b/c.md", "datei"])
def test_reparatur_pfad_kanonisch_ist_erlaubt(art, pfad):
    P.pruefe_reparatur_form({art: [_pfad_eintrag(art, pfad)]})


def test_reparatur_pfad_meldung_nennt_kanonische_form():
    with pytest.raises(ValueError, match="kanonisch: 'a/b'"):
        P.pruefe_stand_pfad("./a//b")


def test_kanonischer_pfad_laeuft_durch_stand_diff_exakt_ohne_fund(tmp_path):
    R = _treiber()
    alt, neu = _mini_staende(tmp_path)
    r0 = _kopie(alt, tmp_path / "r0")
    kern = {"stand": [{"pfad": "d/rest.md", "alt": "R", "neu": "R2"}],
            "zusaetze": [{"pfad": "a.b/c.md", "inhalt": "x\n"}]}
    P.pruefe_reparatur_form(kern)
    (neu / "a.b").mkdir()
    _schreibe(neu / "d" / "rest.md", "R2\n")
    _schreibe(neu / "a.b" / "c.md", "x\n")
    assert R.stand_diff_exakt(alt, neu, r0, None, kern) == []


# --- Audit-Runde 5, Nachtrag: Groß-/Kleinschreibung ------------------------------
@pytest.fixture
def _stand_klein(monkeypatch):
    def export(_commit, ziel):
        ziel = Path(ziel)
        (ziel / "d").mkdir(parents=True)
        (ziel / "d" / "rest.md").write_text("R\n", encoding="utf-8")
        return ziel
    monkeypatch.setattr(P, "exportiere_stand", export)


def test_stand_korrektur_falsche_schreibweise_wird_laut_abgelehnt(tmp_path, _stand_klein):
    rep = {"stand": [{"pfad": "D/rest.md", "alt": "R", "neu": "R2"}]}
    with pytest.raises(ValueError, match="'d/rest.md'"):
        P.baue_stand({"art": "audit", "stand_commit": "x"}, "t", tmp_path / "s", reparatur=rep)
    assert (tmp_path / "s" / "d" / "rest.md").read_text(encoding="utf-8") == "R\n"


@pytest.mark.parametrize("pfad", ["D/rest.md", "d/REST.md", "d/Rest.md"])
def test_stand_zusatz_schreibweisen_kollision_wird_abgelehnt(tmp_path, _stand_klein, pfad):
    rep = {"zusaetze": [{"pfad": pfad, "inhalt": "x"}]}
    with pytest.raises(ValueError):
        P.baue_stand({"art": "audit", "stand_commit": "x"}, "t", tmp_path / "s", reparatur=rep)


def test_stand_zusatz_ordner_schreibweise_und_zusatz_gegen_zusatz(tmp_path, _stand_klein):
    k = {"art": "audit", "stand_commit": "x"}
    with pytest.raises(ValueError, match="Ordner-Schreibweise"):
        P.baue_stand(k, "t", tmp_path / "s1",
                     reparatur={"zusaetze": [{"pfad": "D/neu.md", "inhalt": "x"}]})
    rep = {"zusaetze": [{"pfad": "n/a.md", "inhalt": "1"}, {"pfad": "N/A.md", "inhalt": "2"},
                        {"pfad": "n/A.md", "inhalt": "3"}]}
    with pytest.raises(ValueError, match="kollidiert"):
        P.baue_stand(k, "t", tmp_path / "s2", reparatur=rep)


def test_stand_schreibweise_richtig_laeuft_durch(tmp_path, _stand_klein):
    rep = {"stand": [{"pfad": "d/rest.md", "alt": "R", "neu": "R2"}],
           "zusaetze": [{"pfad": "d/neu.md", "inhalt": "x"}, {"pfad": "e/neu.md", "inhalt": "y"}]}
    P.baue_stand({"art": "audit", "stand_commit": "x"}, "t", tmp_path / "s", reparatur=rep)
    assert (tmp_path / "s" / "d" / "rest.md").read_text(encoding="utf-8") == "R2\n"


# --- Audit-Runde 6 (E1): Fassungs-Kennung je Prüflauf ---------------------------
def _sauber():
    S = K
    return S


def _zeile(zeile, modell, stufe, verdikt, fassung=None, familie="openai"):
    z = {"typ": "lauf", "zeile": zeile, "kandidat": "T", "modell": modell, "stufe": stufe,
         "familie": familie, "verdikt": verdikt, "status": "ok", "hinweis_regel": 1,
         "hinweis_offen": [], "prompt_sha256": "p"}
    if fassung:
        z["fassung"] = fassung
    return z


def test_nogo_alter_fassung_zaehlt_nicht_fuer_neue_fassung():
    S = _sauber()
    zeilen = [_zeile("a1", "m:x", "A", "NO-GO", "F1"),
              _zeile("b2", "m:x", "A", "GO", "F2"),
              _zeile("b3", "m:y", "B", "GO", "F2", familie="anthropic")]
    assert S.kandidat_status(zeilen, "T") == ("freigegeben", [])


def test_nogo_und_go_in_derselben_fassung_bleibt_verworfen():
    S = _sauber()
    zeilen = [_zeile("a1", "m:x", "A", "NO-GO", "F2"), _zeile("b2", "m:x", "A", "GO", "F2"),
              _zeile("b3", "m:y", "B", "GO", "F2", familie="anthropic")]
    assert S.kandidat_status(zeilen, "T")[0] == "verworfen"


def test_alte_zeilen_ohne_kennung_lesen_sich_unveraendert():
    S = _sauber()
    zeilen = [_zeile("a1", "m:x", "A", "NO-GO"), _zeile("b2", "m:x", "A", "GO")]
    assert S.kandidat_status(zeilen, "T")[0] == "verworfen"
    ok = [_zeile("a1", "m:x", "A", "GO"), _zeile("b3", "m:y", "B", "GO", familie="anthropic")]
    assert S.kandidat_status(ok, "T") == ("freigegeben", [])


def test_mangel_und_offener_hinweis_gelten_nur_in_ihrer_fassung():
    S = _sauber()
    alt = dict(_zeile("a1", "m:x", "A", "GO", "F1"), hinweis_offen=["HINWEIS: falsch"])
    neu_a = _zeile("b2", "m:x", "A", "GO", "F2")
    neu_b = _zeile("b3", "m:y", "B", "GO", "F2", familie="anthropic")
    assert S.kandidat_status([alt, neu_a, neu_b], "T") == ("freigegeben", [])
    assert S.kandidat_status([alt, _zeile("b4", "m:y", "B", "GO", "F1", familie="anthropic")],
                             "T")[0] == "hinweis_offen"


def test_schon_geprueft_neues_stand_manifest_ist_nicht_geprueft(tmp_path):
    S = _sauber()
    fall = tmp_path / "f.md"
    fall.write_text("Text", encoding="utf-8")
    k1 = {"traeger": "T", "fall_datei": str(fall), "stand_manifest_sha256": "M1"}
    k2 = dict(k1, stand_manifest_sha256="M2")
    zeile = dict(_zeile("z", "m:x", "A", "GO", S.fassung_kennung(k1)), prompt_sha256="P")
    assert S.schon_geprueft([zeile], k1, "m:x", "P") is True
    assert S.schon_geprueft([zeile], k2, "m:x", "P") is False
    alt = _zeile("z", "m:x", "A", "GO")           # alte Zeile ohne Kennung: wie bisher
    alt["prompt_sha256"] = "P"
    assert S.schon_geprueft([alt], k2, "m:x", "P") is True


# --- Audit-Runde 7 (E1): Stufe B nach Fassungswechsel neu buchbar -----------------
def _stufe_b_umgebung(S, tmp_path, monkeypatch, zeilen):
    fall = tmp_path / "f.md"
    fall.write_text("Text", encoding="utf-8")
    stand = tmp_path / "stand"
    stand.mkdir(exist_ok=True)
    k = {"traeger": "T", "fall": "r1-f01", "pruef_art": "plan", "fall_datei": str(fall),
         "stand_ordner": str(stand), "stand_manifest_sha256": "M2"}
    antwort = tmp_path / "antwort.md"
    antwort.write_text("Alles gut.\n\nGELESENE PFADE:\n- %s/x.md\n\nVERDIKT: GO\n"
                       % stand.as_posix(), encoding="utf-8")
    gebucht = []
    monkeypatch.setattr(S, "lade_kandidaten", lambda _a: [k])
    monkeypatch.setattr(S, "lese_zeilen", lambda: zeilen)
    monkeypatch.setattr(S, "rollen", lambda: (b"", "rsha", "rtext"))
    monkeypatch.setattr(S, "baue_prompt", lambda *_a: "prompt")
    monkeypatch.setattr(S, "buche", gebucht.append)
    monkeypatch.setattr(S, "schreibe_lesefassung", lambda: None)
    args = type("A", (), {"datei": str(antwort), "dauer_s": None, "effort": None})()
    return k, args, gebucht


def test_stufe_b_nach_fassungswechsel_neu_buchbar_bei_gleicher_fassung_gesperrt(
        tmp_path, monkeypatch):
    S = _sauber()
    f1 = "F1"
    k_probe = {"fall_datei": str(tmp_path / "f.md"), "stand_manifest_sha256": "M2"}
    (tmp_path / "f.md").write_text("Text", encoding="utf-8")
    f2 = S.fassung_kennung(k_probe)
    # Sols Nachstellung: B-NO-GO auf F1, A-GO auf F2, dann B-Buchung auf F2 gelingt
    zeilen = [_zeile("b1", "claude-code-nativ:opus", "B", "NO-GO", f1, "anthropic"),
              _zeile("a2", "m:x", "A", "GO", f2)]
    k, args, gebucht = _stufe_b_umgebung(S, tmp_path, monkeypatch, zeilen)
    assert S.cmd_stufe_b_buchen(args) == 0
    assert len(gebucht) == 1 and gebucht[0]["fassung"] == f2
    # gleiche Fassung: gesperrt
    zeilen2 = [_zeile("b3", "claude-code-nativ:opus", "B", "GO", f2, "anthropic")]
    k, args, gebucht = _stufe_b_umgebung(S, tmp_path, monkeypatch, zeilen2)
    with pytest.raises(SystemExit):
        S.cmd_stufe_b_buchen(args)
    assert gebucht == []


# --------------------------------------------------------------------------- #
# adapter_lauf: Sperrlisten-Schalter (Vorfall r2-f26, W-PR2-GEN4A E4-W2)
# --------------------------------------------------------------------------- #
def _adapter_befehlszeilen(tmp_path, monkeypatch, modell):
    """Ruft `adapter_lauf` mit abgefangenem `subprocess.run`; Rückgabe: die Befehlszeile."""
    gesehen = []

    class _Antwort:
        returncode = 0
        stdout = '{"raw_output": "{\\"einsatz\\": 1}", "meta": {}}'
        stderr = ""

    def fake_run(argv, **_kw):
        gesehen.append(list(argv))
        return _Antwort()
    monkeypatch.setattr(P.subprocess, "run", fake_run)
    erg = P.adapter_lauf(modell, "Auftrag", arbeit=tmp_path / "arbeit", name="probe",
                         workspace=tmp_path, pflicht_schluessel="einsatz",
                         log_datei=tmp_path / "lauf.log", rolle_in_workspace=True)
    assert erg["status"] == "ok"
    assert len(gesehen) == 1
    return gesehen[0]


@pytest.mark.parametrize("modell", [
    {"cli": "claude", "model": "claude-sonnet-5-5", "familie": "anthropic"},
    {"cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"},
    {"cli": "pi", "model": "openai/gpt-6-luna", "familie": "openai"}])
def test_adapter_lauf_baut_run_befehl_ohne_sperrlisten_schalter(tmp_path, monkeypatch, modell):
    # W-ABBAU-4D (#1004): der Schalter --kein-sperrlisten-abzug ist mit Liste D entfallen.
    argv = _adapter_befehlszeilen(tmp_path, monkeypatch, modell)
    assert "--kein-sperrlisten-abzug" not in argv
    assert "run" in argv and argv[argv.index("--cli") + 1] == modell["cli"]


# --------------------------------------------------------------------------- #
# W-PR2-GEN4A E4-W5: Denkstufe je Modell (Hans 29.10. „ab jetzt“, W13)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("cli,model,familie,erwartet", [
    ("claude", "claude-opus-5-5", "anthropic", "medium"),
    ("claude", "claude-haiku-5-5", "anthropic", "medium"),
    ("opencode", "opencode-go/glm-5.3-flash", "zai", "high"),          # kein medium -> high
    ("opencode", "opencode-go/deepseek-v4.1-flash", "deepseek", "high"),
    ("opencode", "openai/gpt-6.1-sol", "openai", "low"),
    ("pi", "openai/gpt-6.1-sol", "openai", "low"),
    ("pi", "openai/gpt-6-luna", "openai", "medium"),
    ("pi", "deepseek/deepseek-flash", "deepseek", "high"),
    ("agy", "agy/gemini-4-neon-medium", "google", "medium")])
def test_denkstufe_je_modell(cli, model, familie, erwartet):
    assert P.denkstufe({"cli": cli, "model": model, "familie": familie}) == erwartet


@pytest.mark.parametrize("modell", [
    {"cli": "claude", "model": "claude-opus-5-5", "familie": None},
    {"cli": "claude", "model": "claude-opus-5-5"},
    {"cli": "claude", "model": "x", "familie": "unbekannter-hersteller"},
    {"cli": "gibtsnicht", "model": "x", "familie": "openai"}])
def test_denkstufe_unbekannte_familie_oder_cli_bricht_laut_ab(modell):
    with pytest.raises(RuntimeError, match="Denkstufe"):
        P.denkstufe(modell)


def test_denkstufe_deepseek_ohne_high_in_der_leiter_bricht_ab(monkeypatch):
    import eskalation
    monkeypatch.setitem(eskalation.EFFORT_LEITER, "claude", ("medium", "xhigh", "max"))
    with pytest.raises(ValueError, match="Leiter"):
        # #5536: Herkunft kommt aus der Registry, nicht aus einem erfundenen Familienfeld.
        P.denkstufe({"cli": "claude", "model": "deepseek/deepseek-v4-pro", "familie": "deepseek"})


def test_denkstufe_naechsthoehere_sprosse_kommt_aus_der_leiter(monkeypatch):
    """Ohne medium gilt die nächsthöhere Sprosse der Leiter der CLI (nicht fest verdrahtet)."""
    import eskalation
    monkeypatch.setitem(eskalation.EFFORT_LEITER, "claude", ("low", "xhigh", "max"))
    assert P.denkstufe({"cli": "claude", "model": "m", "familie": "anthropic"}) == "xhigh"


@pytest.mark.parametrize("modell,stufe", [
    ({"cli": "claude", "model": "claude-sonnet-5-5", "familie": "anthropic"}, "medium"),
    ({"cli": "opencode", "model": "openai/gpt-6.1-sol", "familie": "openai"}, "low"),
    ({"cli": "opencode", "model": "opencode-go/glm-5.3-flash", "familie": "zai"}, "high"),
    ({"cli": "pi", "model": "openai/gpt-6-luna", "familie": "openai"}, "medium")])
def test_adapter_lauf_uebergibt_die_denkstufe_und_meldet_sie(tmp_path, monkeypatch, modell, stufe):
    argv = _adapter_befehlszeilen(tmp_path, monkeypatch, modell)
    assert argv.count("--effort") == 1 and argv[argv.index("--effort") + 1] == stufe


def test_adapter_lauf_ergebnis_traegt_die_stufe(tmp_path, monkeypatch):
    class _Cp:
        returncode, stderr = 0, ""
        stdout = '{"raw_output": "{\\"einsatz\\": 1}", "meta": {}}'
    monkeypatch.setattr(P.subprocess, "run", lambda argv, **kw: _Cp())
    m = {"cli": "opencode", "model": "openai/gpt-6.1-sol", "familie": "openai"}
    erg = P.adapter_lauf(m, "p", arbeit=tmp_path, name="n", workspace=tmp_path,
                         pflicht_schluessel="einsatz", log_datei=tmp_path / "l.log",
                         rolle_in_workspace=True)
    assert erg["effort"] == "low"
    monkeypatch.setattr(P.subprocess, "run", lambda argv, **kw: type(
        "C", (), {"returncode": 1, "stderr": "", "stdout": ""})())
    erg = P.adapter_lauf(m, "p", arbeit=tmp_path, name="n2", workspace=tmp_path,
                         pflicht_schluessel="einsatz", log_datei=tmp_path / "l.log",
                         rolle_in_workspace=True)
    assert erg["status"] == "ausfall" and erg["effort"] == "low"


# --------------------------------------------------------------------------- #
# W-PR2-GEN4A E4-W4: Slot-Quelle fuer `cmd_bestaetigen` (Neu-Bestaetigung abgelegter Zwillinge)
# --------------------------------------------------------------------------- #
_GOLD_BESTAETIGEN = r'''{
  "slots": {
    "aaaaaaaa-1": {
      "traeger": "aaaaaaaa-x",
      "fehlerart": "widerspruch",
      "status": "bestaetigt",
      "versuche": [
        {
          "familie": "openai",
          "pruefung": {
            "position_ist": "mitte"
          },
          "einsatz": {
            "alt": "Der Wert ist sieben",
            "neu": "Der Wert ist acht"
          },
          "bestaetigung": {
            "modell": "opencode/openai/gpt-6-luna",
            "familie": "openai",
            "cli": "opencode",
            "effort": "high",
            "antwort_datei": null,
            "laeufe": [],
            "gespiegelt": [],
            "spiegel_offen": [],
            "zeit": "2026-10-29T00:00:00",
            "antwort": {
              "fehler_echt": true,
              "blockierend": true,
              "art_passt": true,
              "stelle_passt": true,
              "eindeutig": true,
              "begruendung": "x",
              "werk_massgeblich": false,
              "stand_belege": [
                "AGENTS.md:2"
              ]
            },
            "haertung": {
              "stand_belege": [
                "AGENTS.md:2"
              ],
              "maengel": [],
              "spur": {
                "quelle": "test",
                "aufrufe": 1,
                "lese_im_arbeitsordner": 1
              }
            }
          }
        }
      ]
    }
  }
}'''


def test_bestaetigen_default_ist_byte_gleich_zu_vor_e4w4(tmp_path, monkeypatch,
                                                         _generation_zurueck):
    """(a) Default (ohne `quelle`): dieselbe Datei Byte fuer Byte wie vor E4-W4 (Golden-Text aus
    der Fassung davor erzeugt; Abweichungen seit E4-W5/E4-W6, absichtlich: die Felder `effort`
    (Denkstufe), `cli` und `antwort_datei` (M1) im Bestaetiger-Eintrag, neue Buchungen tragen
    sie) und derselbe Stand-Aufruf: genau 4 Positionsargumente, kein
    `reparatur`, kein Zusatz."""
    args, aufrufe, arbeit = _bestaetigen_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]),
        _LESEN)
    monkeypatch.setattr(P, "_jetzt", lambda: "2026-10-29T00:00:00")
    bau_roh = P.baue_stand
    stand_aufrufe = []

    def bau(*a, **kw):
        stand_aufrufe.append((len(a), sorted(kw)))
        return bau_roh(*a, **kw)
    monkeypatch.setattr(P, "baue_stand", bau)
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args) == 0
    assert (arbeit / "schreiben.json").read_bytes().decode("utf-8") == _GOLD_BESTAETIGEN
    assert stand_aufrufe == [(4, [])]


def _quelle_umgebung(tmp_path, monkeypatch, antwort, stand_pruefen=None):
    """Slot-Quelle OHNE schreiben.json (W11): Umgebung wie bei `_bestaetigen_umgebung`, aber
    `lade_gobias` und die Dateien im Arbeitsordner dürfen nicht gebraucht werden."""
    args, aufrufe, arbeit = _bestaetigen_umgebung(tmp_path, monkeypatch, antwort, _LESEN)
    for name in ("schreiben.json", "kuratierung.json"):
        (arbeit / name).unlink()
    monkeypatch.setattr(P, "lade_gobias", lambda pfad=None: pytest.fail("lade_gobias benutzt"))
    stand_aufrufe = []

    def bau(k, st, ziel, einsatz=None, befunde=None, reparatur=None):
        stand_aufrufe.append({"stoff": st, "einsatz": einsatz, "reparatur": reparatur})
        Path(ziel).mkdir(parents=True, exist_ok=True)
        (Path(ziel) / "AGENTS.md").write_text("# AGENTS\nzwei\n", encoding="utf-8")
        return [], []
    monkeypatch.setattr(P, "baue_stand", bau)
    gespeichert = []
    kern = {"text": [{"alt": "laut Kapitel zwei", "neu": "laut Kapitel drei"}]}
    quelle = {
        "zust": {"slots": {"r1-f01-n1": {
            "traeger": "aaaaaaaa-x", "fehlerart": "widerspruch", "status": "geschrieben",
            "versuche": [{"familie": "openai", "pruefung": {"position_ist": "mitte"},
                          "einsatz": {"alt": "Der Wert ist sieben", "neu": "Der Wert ist acht",
                                      "werk_form": "plan"}}]}}},
        "kur": {"aaaaaaaa-x": {"id": "aaaaaaaa-x", "art": "plan"}},
        "stoff": {"r1-f01-n1": "# Plan\nDer Wert ist sieben, laut Kapitel zwei.\n"},
        "reparatur": {"r1-f01-n1": kern},
        "speichern": lambda: gespeichert.append(1)}
    if stand_pruefen is not None:
        quelle["stand_pruefen"] = {"r1-f01-n1": stand_pruefen}
    return args, aufrufe, arbeit, quelle, stand_aufrufe, gespeichert, kern


def test_bestaetigen_quelle_ohne_schreiben_json_baut_stand_mit_reparatur(
        tmp_path, monkeypatch, _generation_zurueck):
    """W11: Slot-Quelle statt schreiben.json; der Stand wird mit der Reparatur gebaut, der
    Bestätiger sieht den reparierten Text samt Einsatz, Rotation und Spur-Härtung wie sonst."""
    gesehen = []

    def pruefer(ws):
        gesehen.append((Path(ws).is_dir(), (Path(ws) / ".opencode").exists()))
        return None
    args, aufrufe, arbeit, quelle, stand_aufrufe, gespeichert, kern = _quelle_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]),
        pruefer)
    ziele = []
    monkeypatch.setattr(P, "modell_aus_rotation", lambda key, **kw: ziele.append(
        (key, kw)) or {"cli": "opencode", "model": "openai/gpt-6-luna", "familie": "openai"})
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args, quelle=quelle) == 0
    z = quelle["zust"]["slots"]["r1-f01-n1"]
    assert z["status"] == "bestaetigt" and gespeichert
    assert stand_aufrufe == [{"stoff": "# Plan\nDer Wert ist sieben, laut Kapitel zwei.\n",
                              "einsatz": z["versuche"][-1]["einsatz"], "reparatur": kern}]
    assert gesehen == [(True, False)]                  # Prüfer läuft vor dem Rollen-Kopieren
    assert ziele == [("pruefgut_bestaetiger", {"ausschluss_familie": "openai",
                                               "nur_clis": P.SPUR_CLIS})]
    assert "Der Wert ist acht, laut Kapitel drei." in aufrufe[0]["prompt"]
    assert aufrufe[0]["rolle"] == "ks-pruefgut-schreiber" and aufrufe[0]["rolle_da"]
    assert "haertung" in z["versuche"][-1]["bestaetigung"]
    assert not (arbeit / "schreiben.json").exists()    # nichts in den Slot-Zustand geschrieben


def test_bestaetigen_quelle_stand_abweichung_ist_kein_urteil(tmp_path, monkeypatch,
                                                              _generation_zurueck):
    """W11: weicht der gebaute Stand vom abgelegten ab, gibt es kein Urteil und keinen
    Absturz: Status `stand_abweichung` mit Grund, der Bestätiger läuft nicht."""
    args, aufrufe, _arbeit, quelle, _s, gespeichert, _k = _quelle_umgebung(
        tmp_path, monkeypatch, dict(_JA, werk_massgeblich=False, stand_belege=["AGENTS.md:2"]),
        lambda ws: "Manifest passt nicht")
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args, quelle=quelle) == 0
    z = quelle["zust"]["slots"]["r1-f01-n1"]
    assert z["status"] == "stand_abweichung" and gespeichert
    assert "Stand-Abweichung: Manifest passt nicht" in z["versuche"][-1]["grund"]
    assert aufrufe == [] and "bestaetigung" not in z["versuche"][-1]
    assert not (tmp_path / "aw" / "ws" / "x").exists()


def test_bestaetigen_quelle_ablehnung_wird_gebucht(tmp_path, monkeypatch, _generation_zurueck):
    args, _a, _arbeit, quelle, _s, gespeichert, _k = _quelle_umgebung(
        tmp_path, monkeypatch, dict(_JA, art_passt=False, werk_massgeblich=False,
                                    stand_belege=["AGENTS.md:2"]))
    P.setze_generation(4)
    assert P.cmd_bestaetigen(args, quelle=quelle) == 0
    z = quelle["zust"]["slots"]["r1-f01-n1"]
    assert z["status"] == "abgelehnt" and "art_passt" in z["versuche"][-1]["grund"]
    assert gespeichert


def test_arbeits_stand_default_und_stand_pruefen_vor_der_rolle(tmp_path, monkeypatch,
                                                                 _generation_zurueck):
    """`_arbeits_stand`: ohne Zusatz-Argumente baut er wie vorher (vier Positionsargumente an
    `baue_stand`); `stand_pruefen` läuft vor dem Rollen-Kopieren, ein Befund entfernt den
    Arbeitsstand und bricht laut ab."""
    monkeypatch.setattr(P, "arbeit_wurzel", lambda: tmp_path / "aw")
    monkeypatch.setattr(P, "pruefe_spiegel_luecken", lambda k, ws, e: [])
    aufrufe = []

    def bau(*a, **kw):
        aufrufe.append((len(a), sorted(kw)))
        Path(a[2]).mkdir(parents=True, exist_ok=True)
        return [], []
    monkeypatch.setattr(P, "baue_stand", bau)
    P.setze_generation(4)
    ws, _ov, _off = P._arbeits_stand({"art": "plan"}, "x", "a", einsatz={"alt": "x", "neu": "y"})
    assert aufrufe == [(4, [])] and (ws / ".opencode" / "agent").is_dir()
    gesehen = []
    ws, _ov, _off = P._arbeits_stand({"art": "plan"}, "x", "b", reparatur={"text": []},
                                     stand_pruefen=lambda w: gesehen.append(
                                         (Path(w) / ".opencode").exists()))
    assert aufrufe[-1] == (4, ["reparatur"]) and gesehen == [False]
    assert (ws / ".opencode" / "agent").is_dir()
    with pytest.raises(RuntimeError, match="Stand-Abweichung: kaputt"):
        P._arbeits_stand({"art": "plan"}, "x", "c", stand_pruefen=lambda w: "kaputt")
    assert not (tmp_path / "aw" / "ws" / "c").exists()


# --------------------------------------------------------------------------- #
# E6 Teil 1: Unterbefehl `datensaetze` legt Datensaetze in Langfuse ab (Fake-Backend, kein Netz)
# --------------------------------------------------------------------------- #
class _FakeBackend:
    """Ersetzt die vier `experiment_backend`-Funktionen; sammelt die Aufrufe."""

    def __init__(self):
        self.datensaetze = []
        self.beispiele = []
        self.vorhanden = {}

    def hole_client(self):
        return self

    def datensatz_sichern(self, name, beschreibung, client=None):
        self.datensaetze.append((name, beschreibung))

    def beispiele_lesen(self, name, client=None):
        return self.vorhanden.get(name, [])

    def beispiel_ablegen(self, name, item_id, eingabe, expected, metadata, client=None):
        self.beispiele.append({"name": name, "id": item_id, "input": eingabe,
                               "expected": expected, "metadata": metadata})


def _beschreibung(r):
    return ("SYS-BEWERTUNG-01 Prüfreihe 2, Runde %d — Fall-Texte "
            "(Prüfgegenstand) mit Projektstand-Commit; OHNE "
            "Lösungsschlüssel (der liegt versioniert in "
            f"{_REL_BELEGE}/pruefreihe2/schluessel_r%d.json)." % (r, r))


def _backend_umgebung(tmp_path, monkeypatch):
    backend = _FakeBackend()
    beleg = tmp_path / "belege"
    beleg.mkdir()
    monkeypatch.setattr(P, "beleg_ziel", lambda: beleg)
    monkeypatch.setattr(P, "REPO", tmp_path)
    for name in ("hole_client", "datensatz_sichern", "beispiele_lesen",
                 "beispiel_ablegen"):
        monkeypatch.setattr(P.experiment_backend, name, getattr(backend, name))
    return backend, beleg


def _kennliste(beleg, r, faelle):
    (beleg / ("kennliste_r%d.json" % r)).write_text(
        json.dumps({"schema": "pruefreihe2_kennliste/1", "runde": r,
                    "faelle": faelle}), encoding="utf-8")


def _fall(tmp_path, rel, fall, text, sha=None):
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="")
    return {"fall": fall, "fall_datei": rel, "pruef_art": "plan",
            "commit": "c" * 40,
            "fall_sha256": P.sha256_text(text) if sha is None else sha,
            "overlays": []}


def test_datensaetze_legt_datensatz_und_beispiele_ueber_das_backend_an(
        tmp_path, monkeypatch, _generation_zurueck, capsys):
    P.setze_generation(2)
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    a = _fall(tmp_path, "faelle/r1/aaa.md", "r1-f01", "Text A\n")
    b = _fall(tmp_path, "faelle/r2/bbb.md", "r2-f01", "Text B\n")
    _kennliste(beleg, 1, [a])
    _kennliste(beleg, 2, [b])
    P.cmd_datensaetze(None)
    assert [n for n, _ in backend.datensaetze] == [
        "ks-pruefreihe2-r1", "ks-pruefreihe2-r2"]
    assert [besch for _, besch in backend.datensaetze] == [
        _beschreibung(1), _beschreibung(2)]
    assert len(backend.beispiele) == 2
    item = backend.beispiele[0]
    assert item["name"] == "ks-pruefreihe2-r1"
    assert item["input"] == {"fall": "r1-f01", "pruef_art": "plan",
                             "text": "Text A\n"}
    assert item["expected"] is None
    assert item["metadata"] == {"commit": "c" * 40, "runde": 1,
                                "fall_sha256": a["fall_sha256"],
                                "overlays": "[]"}
    assert item["id"] == str(uuid.uuid5(P._ITEM_NAMENSRAUM,
                                        "ks-pruefreihe2-r1:r1-f01"))
    assert "ks-pruefreihe2-r1: 1 neu, 0 schon da" in capsys.readouterr().out


def test_datensaetze_item_id_ist_fest_und_je_datensatz_verschieden(
        tmp_path, monkeypatch, _generation_zurueck):
    P.setze_generation(2)
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    a = _fall(tmp_path, "faelle/r1/aaa.md", "r1-f01", "Text A\n")
    _kennliste(beleg, 1, [a])
    _kennliste(beleg, 2, [])
    P.cmd_datensaetze(None)
    P.cmd_datensaetze(None)
    ids = [b["id"] for b in backend.beispiele if b["name"] == "ks-pruefreihe2-r1"]
    assert len(ids) == 2 and ids[0] == ids[1]
    P.setze_generation(3)
    P.cmd_datensaetze(None)
    v3 = [b["id"] for b in backend.beispiele
          if b["name"] == "ks-pruefreihe2-r1-v3"]
    assert len(v3) == 1 and v3[0] != ids[0]


def test_datensaetze_zweiter_lauf_schreibt_nichts_neu(
        tmp_path, monkeypatch, _generation_zurueck, capsys):
    P.setze_generation(2)
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    a = _fall(tmp_path, "faelle/r1/aaa.md", "r1-f01", "Text A\n")
    _kennliste(beleg, 1, [a])
    _kennliste(beleg, 2, [])
    backend.vorhanden["ks-pruefreihe2-r1"] = [
        {"id": "x", "input": {"fall": "r1-f01"}, "expected": None, "metadata": {}}]
    P.cmd_datensaetze(None)
    assert backend.beispiele == []
    assert [n for n, _ in backend.datensaetze] == ["ks-pruefreihe2-r1",
                                                   "ks-pruefreihe2-r2"]
    assert backend.datensaetze[0][1] == _beschreibung(1)
    assert "ks-pruefreihe2-r1: 0 neu, 1 schon da" in capsys.readouterr().out


def test_datensaetze_generationen_haben_eigene_datensatz_namen(
        tmp_path, monkeypatch, _generation_zurueck):
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    _kennliste(beleg, 1, [])
    _kennliste(beleg, 2, [])
    for generation, suffix in ((3, "-v3"), (4, "-v4"), ("4a", "-v4a")):
        P.setze_generation(generation)
        backend.datensaetze.clear()
        P.cmd_datensaetze(None)
        assert [n for n, _ in backend.datensaetze] == [
            "ks-pruefreihe2-r1" + suffix, "ks-pruefreihe2-r2" + suffix]


def test_datensaetze_pruefsumme_weicht_ab_bricht_ab_ohne_schreiben(
        tmp_path, monkeypatch, _generation_zurueck):
    P.setze_generation(2)
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    gut = _fall(tmp_path, "faelle/r1/gut.md", "r1-gut", "Text A\n")
    schlecht = _fall(tmp_path, "faelle/r1/schlecht.md", "r1-schlecht",
                     "Text B\n", sha="0" * 64)
    _kennliste(beleg, 1, [gut, schlecht])
    _kennliste(beleg, 2, [])
    with pytest.raises(SystemExit, match="Prüfsumme weicht ab"):
        P.cmd_datensaetze(None)
    assert backend.beispiele == []


def test_datensaetze_fehlende_umgebung_laeuft_laut_durch(
        tmp_path, monkeypatch, _generation_zurueck):
    P.setze_generation(2)
    _backend, _beleg = _backend_umgebung(tmp_path, monkeypatch)

    def fehlt():
        raise P.experiment_backend.VoraussetzungFehlt("LANGFUSE_SECRET_KEY fehlt")

    monkeypatch.setattr(P.experiment_backend, "hole_client", fehlt)
    with pytest.raises(P.experiment_backend.VoraussetzungFehlt):
        P.cmd_datensaetze(None)


def test_pruefgut_bau_nutzt_langstack_probe_nicht_mehr(
        tmp_path, monkeypatch, _generation_zurueck):
    P.setze_generation(2)
    quelle = Path(P.__file__).read_text(encoding="utf-8")
    assert "langstack_probe" not in quelle
    backend, beleg = _backend_umgebung(tmp_path, monkeypatch)
    _kennliste(beleg, 1, [])
    _kennliste(beleg, 2, [])
    # Ein Import wuerde laut scheitern: `None` im Modul-Cache wirft ImportError.
    monkeypatch.setitem(sys.modules, "langstack_probe", None)
    P.cmd_datensaetze(None)
    assert [n for n, _ in backend.datensaetze] == ["ks-pruefreihe2-r1",
                                                   "ks-pruefreihe2-r2"]


def test_rohstoff_fehlende_quelle_meldet_laut_mit_tar_hinweis(tmp_path, monkeypatch):
    """W-ABBAU-11: die frueheren Set-Ordner sind gelöscht; fehlt der kopierte Rohstoff,
    bricht `rohstoff` laut ab und nennt die Sicherung mit den TAR-Dateien."""
    monkeypatch.setattr(P, "ROH", tmp_path / "rohstoff")
    with pytest.raises(SystemExit) as exc:
        P.cmd_rohstoff(None)
    text = str(exc.value)
    assert "FEHLT" in text and "TAR" in text
    assert "_sicherung/set-ordner-daten_2026-11-06/" in text
    assert not (tmp_path / "rohstoff" / "manifest.json").exists()


def test_rohstoff_kopierte_daten_ergeben_manifest_ohne_git_zugriff(tmp_path, monkeypatch):
    roh = tmp_path / "rohstoff"
    for name in P.ROHSTOFF_QUELLEN:
        (roh / name).mkdir(parents=True)
        (roh / name / "x.txt").write_text("a", encoding="utf-8")
    monkeypatch.setattr(P, "ROH", roh)
    assert P.cmd_rohstoff(None) == 0
    manifest = json.loads((roh / "manifest.json").read_text(encoding="utf-8"))
    assert {d["quelle"] for d in manifest["dateien"]} == set(P.ROHSTOFF_QUELLEN)
    assert all("worktree" not in d and "zweig" not in d for d in manifest["dateien"])

# Ticket #3126 E5: die agy-Parametrisierungen von Gemini 3.8 Flash sind entfernt (Gemini 3.8 Flash ausgetragen, Hans 2026-12-04).


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_beleg_und_sicherung_folgen_der_einstellung(tmp_path, monkeypatch):
    """Faengt: pruefgut_bau legt Belege am Code-Ort ab bzw. nennt die feste Sicherung."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/bench/pruefreihe2/pruefgut_bau.py")
    assert modul.beleg_ziel() == tmp_path / _REL_BELEGE / "pruefreihe2"
    assert Path(modul.ROHSTOFF_SICHERUNG) == tmp_path / "_sicherung" / "set-ordner-daten_2026-11-06"
