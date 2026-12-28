#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer das Verb `lookup` in scripts/regeln_index.py (SYS-SKILL-SKRIPT-01 W3).

Fuer dieses Modul gab es bis W3 KEINE Test-Datei. Geprueft wird hier nur das neu
gebaute Verb — `check`/`sync` bleiben unberuehrt und sind weiter ueber
`tests/test_hygiene_checks.py` (Check 2 ruft `regeln_index._sammeln`) mitgedeckt.

Jede Faehigkeit hat einen GRUEN- und einen ROT-Fall, und der Rot-Fall entsteht
durch echte Mutation der Fixture (Datei loeschen, Marker einsetzen) — nicht durch
Monkeypatch des Ergebnisses. Sonst pruefte der Test die Attrappe statt den Code.

Die Fixture ist ein eigener Regel-Ordner + eine eigene Tabelle in `tmp_path`. Das
Verb nimmt beide Wurzeln als Argument entgegen (`--regeln-root`/`--tabelle`),
deshalb muss KEINE Modul-Konstante umgebogen werden — anders als bei `_sammeln`,
wo `hygiene_checks.check_2` `REGELN`/`INDEX` temporaer umhaengen muss.

Der wichtigste Test der Welle ist `test_check_weich_setzt_keinen_exit_code`: er
haelt die Trennung hart/weich fest. Ohne sie stuende der Lauf entweder dauerhaft
auf Rot (und niemand schaute mehr hin) oder er verschwiege eine tote Regel.

Lauffaehig via:  python -m pytest tests/test_regeln_index.py
"""
import json
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
from _ort_hilfe import ohne_orte  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte git-Kindprozesse (git init/commit in Wegwerf-Repos)",
    zustaendig="ticket-4766",
)


def test_regel_pfade_lassen_prev_sicherung_aus(tmp_path):
    # #5576 E2d: eine lokale Sicherung darf nicht als zweite Regel erscheinen.
    regel = tmp_path / "name.md"
    regel.write_text("Regel.\n", encoding="utf-8")
    (tmp_path / "name.prev.md").write_text("Sicherung.\n", encoding="utf-8")
    assert ri._regel_pfade(tmp_path) == [regel]


# W-RK-1: echter check-Pfad auf eigenen Dateien; Index/Regeln byte-treu pruefen.
FORM_KOPF = ('---\nname: Probe\ndescription: Eine Regel.\n'
             'maschinell geprüft: ""\nlagen: [Bau]\nbindung: P2\n---\nRegel.\n')


@pytest.mark.schwer(warum_nicht_leichter="ordnen mit echtem Git-Index und versiegelter Testdatei",
                     zustaendig="ticket-4766")
@pytest.mark.parametrize("ausfuehren", [False, True])
def test_ordnen_meldet_uebersprungene_siegel_dateien(tmp_path, monkeypatch, capsys, ausfuehren):
    # Fangt anders als die W-RK-5-Beispiele: stilles Auslassen einer gebundenen Testdatei.
    import subprocess

    import gate_vorflug as gv

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    ohne_orte(monkeypatch)
    root = tmp_path / "repo"
    regeln = root / "regeln"
    regeln.mkdir(parents=True)
    monkeypatch.setattr(ri, "REPO_ROOT", root)
    monkeypatch.setattr(ri, "REGELN", regeln)

    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "t@example.org")
    git("config", "core.autocrlf", "false")
    (regeln / "probe.md").write_bytes(FORM_KOPF.encode("utf-8"))
    rel = "tests/test_gebunden.py"
    datei = root / rel
    datei.parent.mkdir()
    vorher = b'"""Regel: regeln/probe.md"""\r\n'
    datei.write_bytes(vorher)
    ziffer = gv._beispiel_ziffer(vorher.decode("utf-8"))
    plan = root / "docs/BAUPLAN_Bindung.md"
    plan.parent.mkdir()
    plan.write_text("# Plan\n\n### Beispiele zur Abnahme\n\n1. Unberuehrt.\n\n"
                    f"**Test:** {rel} · Prüfziffer {ziffer}\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "Bindung")
    argv = ["ordnen", *(["--ausfuehren"] if ausfuehren else [])]
    assert ri.main(argv) == 0
    assert datei.read_bytes() == vorher
    assert git("diff", "--cached", "--", rel).stdout == b""
    assert (regeln / "bau/probe.md").exists() is ausfuehren
    assert (regeln / "probe.md").exists() is not ausfuehren
    assert (f"Siegel: 1 versiegelte Testdatei(en) unberührt (Prüfziffer-gebunden): {rel}"
            in capsys.readouterr().out)


@pytest.mark.schwer(warum_nicht_leichter="ordnen mit echtem Git-Umzug einer gebundenen Regeldatei",
                     zustaendig="ticket-4766")
@pytest.mark.parametrize("ausfuehren", [False, True])
@pytest.mark.parametrize("gebunden", [False, True])
def test_ordnen_eigene_verweise_versiegelte_regeldatei_unberuehrt(
        tmp_path, monkeypatch, capsys, ausfuehren, gebunden):
    # Fangt die eigene Umschreibung ausserhalb von umbiegen_lauf, nicht dessen Fremdverweise.
    import subprocess

    import gate_vorflug as gv

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    ohne_orte(monkeypatch)
    root = tmp_path / "repo"
    regeln = root / "regeln"
    regeln.mkdir(parents=True)
    monkeypatch.setattr(ri, "REPO_ROOT", root)
    monkeypatch.setattr(ri, "REGELN", regeln)

    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "t@example.org")
    git("config", "core.autocrlf", "false")
    alt, neu = "regeln/probe.md", "regeln/bau/probe.md"
    vorher = (FORM_KOPF + f"\n[Ziel](ziel.txt)\n\nEigener Pfad: `{alt}`.\n").encode("utf-8")
    (root / alt).write_bytes(vorher)
    (regeln / "ziel.txt").write_bytes(b"Ziel\n")
    # Beide Orte haben das Linkziel: dieser Test prueft das Siegel, nicht neue tote Links.
    (regeln / "bau").mkdir()
    (regeln / "bau/ziel.txt").write_bytes(b"Ziel\n")
    plan = root / "docs/BAUPLAN_Bindung.md"
    plan.parent.mkdir()
    ziffer = gv._beispiel_ziffer(vorher.decode("utf-8"))
    bindung = f"**Test:** {alt} · Prüfziffer {ziffer}\n" if gebunden else ""
    plan.write_text("# Plan\n\n### Beispiele zur Abnahme\n\n1. Unberuehrt.\n\n" + bindung,
                    encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "Eigene Verweise mit optionaler Bindung")

    assert ri.main(["ordnen", *(["--ausfuehren"] if ausfuehren else [])]) == 0
    ausgabe = capsys.readouterr().out
    datei = root / (neu if ausfuehren else alt)
    assert datei.exists()
    assert (root / alt).exists() is not ausfuehren
    assert (root / neu).exists() is ausfuehren
    if gebunden or not ausfuehren:
        assert datei.read_bytes() == vorher
    else:
        assert datei.read_bytes() == vorher.replace(b"(ziel.txt)", b"(../ziel.txt)").replace(
            alt.encode("utf-8"), neu.encode("utf-8"))
    meldung = ("Siegel: 1 versiegelte Testdatei(en) unberührt (Prüfziffer-gebunden): " + alt)
    assert (meldung in ausgabe) is gebunden


def _form_baum(tmp_path, monkeypatch, text, name="probe.md"):
    regeln = tmp_path / "regeln"
    regeln.mkdir()
    datei = regeln / name
    datei.write_bytes(text.encode("utf-8"))
    index = regeln / "MEMORY.md"
    index.write_text("- [Probe](%s)\n" % name, encoding="utf-8")
    monkeypatch.setattr(ri, "REGELN", regeln)
    monkeypatch.setattr(ri, "INDEX", index)
    # Diese Tests pruefen die Kopf-Form, nicht den Ort. Seit E3 (#1717) ist FLACH_ERLAUBT False; die
    # flache Probe-Regel soll hier nicht als Ort-Befund die Form-Aussage verdecken.
    monkeypatch.setattr(ri, "FLACH_ERLAUBT", True)
    # Geprueft wird der Kopf auf eigenen Dateien; das Erzeugen der Erzeugnisse (W2-E2) ist hier nicht Thema.
    monkeypatch.setattr(ri, "stelle_erzeugnisse_bereit", lambda: False)
    return datei, index


def _kopie_der_regel_welt(tmp_path, monkeypatch):
    """Regeln, Tabelle und Quellen des echten Repos in `tmp_path`; Verzeichnis, Lagen-Teil und Regelkarte fehlen."""
    import shutil
    shutil.copytree(_REPO / "regeln", tmp_path / "regeln")
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(_REPO / "scripts" / "regeln_lookup.json", tmp_path / "scripts" / "regeln_lookup.json")
    shutil.copytree(_REPO / "scripts" / "regeln_quellen", tmp_path / "scripts" / "regeln_quellen")
    (tmp_path / "docs" / "referenz").mkdir(parents=True)
    for pfad in ((tmp_path / "regeln" / "MEMORY.md"), (tmp_path / "scripts" / "regeln_lagen.json")):
        if pfad.exists():
            pfad.unlink()
    monkeypatch.setattr(ri, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ri, "REGELN", tmp_path / "regeln")
    monkeypatch.setattr(ri, "INDEX", tmp_path / "regeln" / "MEMORY.md")
    monkeypatch.setattr(ri, "LOOKUP_TABELLE", tmp_path / "scripts" / "regeln_lookup.json")
    monkeypatch.setattr(ri, "WEGWEISER_ORDNER", tmp_path / "regeln" / "_wegweiser")


def _wegweiser_stand(ordner):
    return {p.name: p.read_bytes() for p in sorted(ordner.rglob("*.md"))}


def test_nur_nicht_eingecheckt_schreibt_drei_erzeugnisse_und_keine_wegweiser(tmp_path, monkeypatch):
    _kopie_der_regel_welt(tmp_path, monkeypatch)
    wege = tmp_path / "regeln" / "_wegweiser"
    vorher = _wegweiser_stand(wege)
    assert ri.main(["erzeugen", "--nur-nicht-eingecheckt"]) == 0
    assert (tmp_path / "regeln" / "MEMORY.md").is_file()
    assert (tmp_path / "scripts" / "regeln_lagen.json").is_file()
    assert (tmp_path / "docs" / "referenz" / "REFERENZ_Regelkarte-Uebersicht.md").is_file()
    assert _wegweiser_stand(wege) == vorher


def test_stelle_erzeugnisse_bereit_nutzt_den_eingeschraenkten_erzeuger(tmp_path, monkeypatch):
    _kopie_der_regel_welt(tmp_path, monkeypatch)
    wege = tmp_path / "regeln" / "_wegweiser"
    vorher = _wegweiser_stand(wege)
    aufrufe = []
    echt = ri.cmd_erzeugen
    monkeypatch.setattr(ri, "cmd_erzeugen", lambda a: aufrufe.append(a.nur_nicht_eingecheckt) or echt(a))
    assert ri.stelle_erzeugnisse_bereit() is True
    assert aufrufe == [True]
    assert (tmp_path / "regeln" / "MEMORY.md").is_file()
    assert _wegweiser_stand(wege) == vorher
    assert ri.stelle_erzeugnisse_bereit() is False
    assert aufrufe == [True]


@pytest.mark.parametrize("art", ["vorlage", "chronik", "regelwerk"])
def test_form_werkzeug_gueltig(tmp_path, monkeypatch, capsys, art):
    text = FORM_KOPF.replace("lagen: [Bau]\nbindung: P2", "art: " + art)
    _, index = _form_baum(tmp_path, monkeypatch, text, "vorlage_kontra_angriff.md")
    index.write_text("", encoding="utf-8")
    assert ri.main(["check"]) == 0
    assert "(d) Kopf weicht von der festen Form ab: 0" in capsys.readouterr().out


@pytest.mark.parametrize("alt,neu,feld", [
    ("lagen: [Bau]\nbindung: P2", "art: vorlage\nlagen: [Bau]", "lagen"),
    ("lagen: [Bau]\nbindung: P2", "art: vorlage\nbindung: P2", "bindung"),
    ('maschinell geprüft: ""', 'maschinell geprüft: Gross', "maschinell geprüft"),
    ('maschinell geprüft: ""\n', '', "maschinell geprüft"),
    ("lagen: [Bau]", "lagen: []", "lagen"),
    ("lagen: [Bau]", 'lagen: [""]', "lagen"),
    ("bindung: P2", "bindung: P9", "bindung"),
    ("name: Probe", 'name: ""', "name"),
    ("description: Eine Regel.", "description: {text: falsch}", "description"),
    ("description: Eine Regel.", "description: |\n  Eine Regel.", "Blockskalar"),
    ("description: Eine Regel.", "description: [kaputt", "YAML"),
])
def test_form_fehler_und_bytegleich(tmp_path, monkeypatch, capsys, alt, neu, feld):
    datei, index = _form_baum(tmp_path, monkeypatch, FORM_KOPF.replace(alt, neu))
    vorher = [p.read_bytes() for p in (datei, index)]
    assert ri.main(["check"]) == 1
    ausgabe = capsys.readouterr().out
    assert datei.name in ausgabe
    assert feld in ausgabe
    assert "(d) Kopf weicht von der festen Form ab: 1" in ausgabe
    assert [p.read_bytes() for p in (datei, index)] == vorher


def test_form_leere_marke_und_zusatzfelder_gueltig(tmp_path, monkeypatch):
    datei, index = _form_baum(tmp_path, monkeypatch,
                            FORM_KOPF.replace("bindung: P2", "bindung: P2\ntype: feedback"))
    vorher = [p.read_bytes() for p in (datei, index)]
    assert ri.main(["check"]) == 0
    assert [p.read_bytes() for p in (datei, index)] == vorher


@pytest.mark.parametrize("text,erwartet", [("Kein Kopf.\n", "kein Frontmatter-Kopf"),
                                          ("---\n[]\n---\n", "Kopf")])
def test_form_ohne_objekt(tmp_path, monkeypatch, capsys, text, erwartet):
    _form_baum(tmp_path, monkeypatch, text)
    assert ri.main(["check"]) == 1
    assert erwartet in capsys.readouterr().out


def test_form_alle_fehler_je_datei(tmp_path, monkeypatch, capsys):
    _form_baum(tmp_path, monkeypatch, "---\nname: Probe\ndescription: Regel.\n---\n")
    assert ri.main(["check"]) == 1
    ausgabe = capsys.readouterr().out
    for feld in ("lagen", "bindung", "maschinell geprüft"):
        assert feld in ausgabe
    assert "Summe handlungsrelevanter Befunde: 1" in ausgabe


def test_form_archiv_ausgenommen(tmp_path, monkeypatch):
    datei, _ = _form_baum(tmp_path, monkeypatch, FORM_KOPF)
    archiv = datei.parent / "_archive"
    archiv.mkdir()
    (archiv / "alt.md").write_text("kein Kopf", encoding="utf-8")
    assert ri.main(["check"]) == 0


@pytest.mark.parametrize("paket", ["jsonschema", "yaml"])
def test_form_fehlendes_paket_exit_2(tmp_path, monkeypatch, capsys, paket):
    import builtins
    _form_baum(tmp_path, monkeypatch, FORM_KOPF)
    original = builtins.__import__

    def ohne_paket(name, *args, **kwargs):
        if name == paket:
            raise ModuleNotFoundError("Test: " + paket)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", ohne_paket)
    with pytest.raises(SystemExit) as exc:
        ri.main(["check"])
    assert exc.value.code == 2
    assert paket in capsys.readouterr().err


def test_form_doc_nennt_alle_pflichtfelder():
    doc = (_REPO / "regeln/bei-regel-kern-und-memory-pflege/regel_regeln_schreiben_kopf_kern_aufnahme_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    absatz = doc.split("**Kopf einer Regel-Datei.**", 1)[1].split(
        "`python scripts/regeln_index.py check`", 1)[0]
    for schema in (ri.REGEL_KOPF_SCHEMA, ri.WERKZEUG_KOPF_SCHEMA):
        for feld in schema["required"]:
            assert feld + ":" in absatz or "`" + feld + "`" in absatz


def test_form_doc_haelt_typen_werte_und_zusatzvertrag_fest():
    doc = (_REPO / "regeln/bei-regel-kern-und-memory-pflege/regel_regeln_schreiben_kopf_kern_aufnahme_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    absatz = doc.split("**Kopf einer Regel-Datei.**", 1)[1].split(
        "`python scripts/regeln_index.py check`", 1)[0]
    props = ri.REGEL_KOPF_SCHEMA["properties"]
    assert set(ri.REGEL_KOPF_SCHEMA["required"]) == {
        "name", "description", "lagen", "bindung", "maschinell geprüft"}
    assert set(props) == set(ri.REGEL_KOPF_SCHEMA["required"])
    assert set(ri.WERKZEUG_KOPF_SCHEMA["required"]) == {
        "name", "description", "art", "maschinell geprüft"}
    assert props["name"] == {"type": "string", "minLength": 1, "pattern": r"\S"}
    assert props["description"] == props["name"]
    assert props["lagen"] == {"type": "array", "minItems": 1, "items": props["name"]}
    assert props["bindung"] == {"enum": ["P0", "P1", "P2", "P3"]}
    assert props["maschinell geprüft"] == {"type": "string", "anyOf": [
        {"maxLength": 0}, {"pattern": r"^[a-z][a-z0-9_]*$"}]}
    werkzeug = ri.WERKZEUG_KOPF_SCHEMA["properties"]
    assert set(werkzeug) == set(props) | {"art"}
    for feld in ("name", "description", "maschinell geprüft"):
        assert werkzeug[feld] == props[feld]
    assert werkzeug["art"] == {"enum": ["vorlage", "chronik", "regelwerk"]}
    for feld in ("lagen", "bindung"):
        assert werkzeug[feld] == {"not": {}}
    for schema in (ri.REGEL_KOPF_SCHEMA, ri.WERKZEUG_KOPF_SCHEMA):
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is True
    for aussage in (
        '`name` und `description` sind nicht-leere Zeichenketten',
        '`description` steht vollständig auf einer Quelltext-Zeile',
        '`lagen` ist eine Liste mit mindestens einer nicht-leeren Zeichenkette',
        '`P0`, `P1`, `P2`, `P3`', '`^[a-z][a-z0-9_]*$`',
        'oder ist leer (`""`)', '`art` ist eine Zeichenkette',
        '`vorlage`, `chronik`, `regelwerk`', '`check` die Felder `lagen` und `bindung`',
        'einen aktiven Verzeichnis-Eintrag',
        'Weitere Felder bleiben erlaubt', 'einen zusätzlichen Treffer des Rückverweis-Suchmusters',
        '`check` meldet einen doppelten Feldnamen im Kopf',
        'einer unzitierten Kennung',
    ):
        assert aussage in absatz


@pytest.mark.parametrize("zusatz", [
    '\nmetadata:\n  text: |\n    maschinell geprüft: unbekannt',
    '\nmetadata: {text: "maschinell geprüft: unbekannt"}',
    '\n# maschinell geprüft: unbekannt',
])
def test_form_zusatzfeld_mit_gueltigem_vermerk_kein_falschgruener_kopf(
        tmp_path, monkeypatch, capsys, zusatz):
    text = FORM_KOPF.replace('\n---\nRegel.', zusatz + '\n---\nRegel.')
    _form_baum(tmp_path, monkeypatch, text)
    assert ri.main(["check"]) == 1
    assert "ausserhalb des Kopf-Felds" in capsys.readouterr().out


def test_form_rueckverweis_im_dateitext_ist_befund(tmp_path, monkeypatch):
    _form_baum(tmp_path, monkeypatch, FORM_KOPF + '\nmaschinell geprüft: unbekannt')
    assert ri.main(["check"]) == 1


def test_form_indexierte_regel_darf_nicht_werkzeug_werden(tmp_path, monkeypatch, capsys):
    text = FORM_KOPF.replace("lagen: [Bau]\nbindung: P2", "art: vorlage")
    _form_baum(tmp_path, monkeypatch, text)
    assert ri.main(["check"]) == 1
    assert "art: Werkzeug-Papier darf keinen Verzeichnis-Eintrag" in capsys.readouterr().out


@pytest.mark.parametrize("beschreibung", [
    '"Erste Zeile\n  zweite Zeile"', "'Erste Zeile\n  zweite Zeile'",
    'Erste Zeile\n  zweite Zeile',
])
def test_form_mehrzeilige_beschreibung_ist_befund(
        tmp_path, monkeypatch, capsys, beschreibung):
    _form_baum(tmp_path, monkeypatch,
               FORM_KOPF.replace("Eine Regel.", beschreibung))
    assert ri.main(["check"]) == 1
    assert "description: muss auf einer Quelltext-Zeile stehen" in capsys.readouterr().out


def test_form_abnehmer_muster_liest_keine_folgezeile(tmp_path, monkeypatch):
    datei, _ = _form_baum(tmp_path, monkeypatch, FORM_KOPF)
    # Wortgleich mit tests/test_einordnung.py; \s* darf keine Folgezeile fangen.
    muster = r"maschinell geprüft:\s*`?([a-z][a-z0-9_]*)`?"
    assert re.findall(muster, datei.read_text(encoding="utf-8")) == []
    datei.write_text(FORM_KOPF.replace('maschinell geprüft: ""',
                                     'maschinell geprüft: marke_ohne_zeile'), encoding="utf-8")
    assert ri.main(["check"]) == 0
    assert re.findall(muster, datei.read_text(encoding="utf-8")) == ["marke_ohne_zeile"]


@pytest.mark.parametrize("vermerk", [
    'maschinell geprüft: "unbekannt"',
    "maschinell geprüft: 'unbekannt'",
    '"maschinell geprüft": unbekannt',
    'maschinell geprüft: >-\n  unbekannt',
    'maschinell geprüft:\n  unbekannt',
    'maschinell geprüft: &marke unbekannt',
    'maschinell geprüft: "unbekannt"\nmetadata:\n  text: |\n'
    '    maschinell geprüft: unbekannt',
])
def test_form_rueckverweis_darf_textleser_nicht_umgehen(
        tmp_path, monkeypatch, capsys, vermerk):
    datei, index = _form_baum(tmp_path, monkeypatch,
                            FORM_KOPF.replace('maschinell geprüft: ""', vermerk))
    vorher = [p.read_bytes() for p in (datei, index)]
    assert ri.main(["check"]) == 1
    assert "maschinell geprüft: Schreibweise" in capsys.readouterr().out
    assert [p.read_bytes() for p in (datei, index)] == vorher


@pytest.mark.parametrize("feld", ["maschinell geprüft", "name", "lagen"])
def test_form_doppelte_felder_gehen_nicht_verloren(tmp_path, monkeypatch, capsys, feld):
    # Der erste leere Vermerk faengt beim Abnehmer die Folgezeile 'lagen'.
    text = FORM_KOPF.replace('maschinell geprüft: ""', 'maschinell geprüft:')
    if feld == "maschinell geprüft":
        text = text.replace('bindung: P2', 'bindung: P2\nmaschinell geprüft: ""')
    else:
        text = FORM_KOPF.replace('bindung: P2', 'bindung: P2\n' + feld + ': Probe')
    datei, index = _form_baum(tmp_path, monkeypatch, text)
    vorher = [p.read_bytes() for p in (datei, index)]
    assert ri.main(["check"]) == 1
    ausgabe = capsys.readouterr().out
    assert "doppelte Felder" in ausgabe
    assert feld in ausgabe
    assert [p.read_bytes() for p in (datei, index)] == vorher


# --- Fixture-Helfer --------------------------------------------------------

FIXTURE_SITUATIONEN = [
    {"situation": "Bevor ein Persona-File editiert wird",
     "ziele": ["feedback_persona_schutz.md"]},
    {"situation": "Bei Fahrplan-Pflege während Session",
     "ziele": ["feedback_session_rhythmus.md"]},
    {"situation": "Bei Skill-Edits",
     "ziele": ["feedback_skill_deploy_workflow.md"]},
]
FIXTURE_CLUSTER = [
    {"name": "Bauklassen", "dateien": ["BAUKLASSEN.md"],
     "wann_volltext": "Bei jedem neuen Welle-Briefing."},
]


def _md(text_nach_kopf):
    """Regel-Datei mit gueltigem Frontmatter-Kopf (wie im echten Bestand)."""
    return ("---\nname: Attrappe\ndescription: Fixture-Datei fuer den Lookup-Test.\n"
            "---\n\n" + text_nach_kopf)


def _fixture(tmp_path, situationen=None, cluster=None, inhalte=None):
    """(tabelle_pfad, regeln_pfad) — Tabelle + passender Regel-Ordner.

    `inhalte` erlaubt es, einer einzelnen Ziel-Datei einen abweichenden Koerper
    zu geben (z.B. den Ueberholt-Marker). Alles nicht Genannte bekommt einen
    unauffaelligen Koerper.
    """
    situationen = FIXTURE_SITUATIONEN if situationen is None else situationen
    cluster = FIXTURE_CLUSTER if cluster is None else cluster
    inhalte = inhalte or {}
    regeln = tmp_path / "regeln"
    regeln.mkdir(exist_ok=True)
    namen = {z for e in situationen for z in e["ziele"]}
    namen |= {d for c in cluster for d in c.get("dateien", [])}
    for name in namen:
        (regeln / name).write_text(
            _md(inhalte.get(name, "## Regel\n\nGanz normaler Inhalt.\n")),
            encoding="utf-8")
    tabelle = tmp_path / "regeln_lookup.json"
    tabelle.write_text(json.dumps(
        {"stand": "2026-08-16", "herkunft": "test-fixture",
         "situationen": situationen, "cluster": cluster},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return tabelle, regeln


def _lauf(tabelle, regeln, *args):
    return ri.main(["lookup", "--tabelle", str(tabelle),
                    "--regeln-root", str(regeln), *args])


# --- 1. --list -------------------------------------------------------------

def test_list_zeigt_jede_situation(tmp_path, capsys):
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--list")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    for eintrag in FIXTURE_SITUATIONEN:
        assert eintrag["situation"] in ausgabe
    assert "%s Situationen" % len(FIXTURE_SITUATIONEN) in ausgabe
    # Die Cluster stehen ausserhalb der Tabelle und duerfen nicht verlorengehen.
    assert "BAUKLASSEN.md" in ausgabe


def test_list_gekuerzte_tabelle_zeigt_weniger(tmp_path, capsys):
    """ROT-Fall zu --list: eine geloeschte Zeile taucht auch nicht mehr auf.

    Echte Mutation der Fixture — ohne diesen Gegenfall koennte `--list` alles
    Moegliche drucken und der Gruen-Fall waere blind.
    """
    tabelle, regeln = _fixture(tmp_path, situationen=FIXTURE_SITUATIONEN[:1])
    code = _lauf(tabelle, regeln, "--list")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "1 Situationen" in ausgabe
    assert "Bei Skill-Edits" not in ausgabe


# --- 2. --situation --------------------------------------------------------

def test_situation_findet_ueber_teilstring(tmp_path, capsys):
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--situation", "persona")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "Bevor ein Persona-File editiert wird" in ausgabe
    assert "feedback_persona_schutz.md" in ausgabe
    assert "Bei Skill-Edits" not in ausgabe


def test_situation_ist_umlaut_tolerant(tmp_path, capsys):
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--situation", "waehrend")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "Bei Fahrplan-Pflege während Session" in ausgabe


def test_situation_ohne_treffer_sagt_das_laut(tmp_path, capsys):
    """Ein stiller Nulltreffer sieht aus wie 'es gibt keine Regel dazu'."""
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--situation", "voellig-abwegiger-unsinn")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "kein Treffer" in ausgabe
    assert "--list" in ausgabe


# --- 3.-6. --check: die Ampel-Regel ---------------------------------------

def test_check_gruen_bei_intakter_fixture(tmp_path, capsys):
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "nicht in regeln vorhanden: 0" in ausgabe
    assert "fuer ueberholt: 0" in ausgabe


def test_check_hart_wenn_zieldatei_fehlt(tmp_path, capsys):
    """ROT: eine genannte Datei ist weg -> der Lookup zeigt ins Leere -> Exit 1."""
    tabelle, regeln = _fixture(tmp_path)
    (regeln / "feedback_session_rhythmus.md").unlink()
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_BEFUND
    assert "nicht in regeln vorhanden: 1" in ausgabe
    assert "feedback_session_rhythmus.md" in ausgabe
    # Die Fundstelle muss mit, sonst weiss niemand, WO die tote Zeile steht.
    assert "Bei Fahrplan-Pflege während Session" in ausgabe


def test_check_hart_auch_fuer_cluster_dateien(tmp_path, capsys):
    """Cluster stehen ausserhalb der Situations-Tabelle, verschwinden aber genauso."""
    tabelle, regeln = _fixture(tmp_path)
    (regeln / "BAUKLASSEN.md").unlink()
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_BEFUND
    assert "BAUKLASSEN.md" in ausgabe
    assert "Cluster: Bauklassen" in ausgabe


def test_check_weich_setzt_keinen_exit_code(tmp_path, capsys):
    """DER Test der Welle: 🟡 wird gemeldet, aber Exit bleibt 0.

    Waere das hart, stuende `--check` wegen `feedback_skill_deploy_workflow.md`
    ab Tag eins dauerhaft auf Rot — und niemand schaute mehr hin. Waere es gar
    kein Befund, zeigte die Tabelle stillschweigend auf eine tote Regel.
    """
    tabelle, regeln = _fixture(tmp_path, inhalte={
        "feedback_skill_deploy_workflow.md":
            "**ALT seit 2026-05-21 W-Vereinf-1:** Diese Memory ist obsolet.\n"})
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "nicht in regeln vorhanden: 0" in ausgabe
    assert "fuer ueberholt: 1" in ausgabe
    assert "feedback_skill_deploy_workflow.md" in ausgabe
    assert "ALT seit" in ausgabe


def test_check_marker_im_fliesstext_ist_kein_befund(tmp_path, capsys):
    """Fehlalarm-Riegel: 'ALT seit' weit unten redet ueber ETWAS ANDERES.

    Ein zu weites Muster wuerde jede Regel treffen, die ueber Veraltetes spricht
    — der Melder waere dann Rauschen und niemand laese ihn mehr.
    """
    weit_unten = "## Regel\n\n" + ("Fliesstext.\n" * 30) + \
                 "Der alte Weg gilt ALT seit 2026-01-01 als abgeloest.\n"
    tabelle, regeln = _fixture(tmp_path, inhalte={
        "feedback_persona_schutz.md": weit_unten})
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "fuer ueberholt: 0" in ausgabe


def test_check_faengt_auch_die_verankerte_variante(tmp_path, capsys):
    """"Veraltet seit …" ist dieselbe Selbst-Abmeldung wie "ALT seit …".

    Im Bestand steht heute nur die ALT-Form; das Muster deckt die verwandten
    verankerten Formen mit ab, damit die naechste Datei nicht durchrutscht.
    """
    tabelle, regeln = _fixture(tmp_path, inhalte={
        "feedback_persona_schutz.md":
            "**Veraltet seit 2026-08-01:** abgeloest vom Nachfolger.\n"})
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "fuer ueberholt: 1" in ausgabe
    assert "Veraltet seit" in ausgabe


def test_check_faengt_die_archiv_form_historisch(tmp_path, capsys):
    """Bestands-Beleg aus Audit-Runde 3: `feedback_codex_zombie_recovery.md`.

    Die Datei meldet sich zweifach ab — Titelzeile `*(HISTORISCH — …)*` und
    ARCHIV-MARKER `Diese Datei ist **historisch**`. Beide Formen werden hier
    einzeln geprueft, damit keine der zwei still wieder herausfaellt.
    """
    for koerper in ("# Titel  *(HISTORISCH — Codex ausgegliedert)*\n",
                    "> **ARCHIV-MARKER:** Diese Datei ist **historisch**.\n"):
        tabelle, regeln = _fixture(tmp_path, inhalte={
            "feedback_persona_schutz.md": koerper})
        code = _lauf(tabelle, regeln, "--check")
        ausgabe = capsys.readouterr().out
        assert code == ri.EX_SAUBER
        assert "fuer ueberholt: 1" in ausgabe, koerper


def test_kleingeschriebenes_historisch_ist_kein_befund(tmp_path, capsys):
    """Die naive Weitung haette in der ECHTEN Tabelle falsch gemeldet.

    Gemessen ueber `regeln/`: `\\bhistorisch\\w*\\b` trifft 7 Dateien, davon 4
    Fehlalarme — und zwei davon waren Lookup-Ziele (eines davon, `feedback_persona_schutz.md`,
    entfiel mit W-ABBAU-8; `feedback_gemeinsames_verstaendnis_zwei_ebenen.md`
    Kopfzeile 2 "historisches"). Nur die GROSS geschriebene bzw. am "ist"
    verankerte Form zaehlt.
    """
    tabelle, regeln = _fixture(tmp_path, inhalte={
        "feedback_persona_schutz.md":
            "Die Datei bleibt als historische Referenz erhalten.\n"})
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "fuer ueberholt: 0" in ausgabe


def test_nicht_abgeschafft_ist_kein_befund(tmp_path, capsys):
    """Der gemessene Fehlalarm der naiven Weitung — woertlich als Riegel.

    `regeln/panel_wettbewerb.md` sagt in Kopfzeile 5: "Dieses Regelwerk ist
    AUSGEGLIEDERT, nicht abgeschafft." Ein Muster auf blosse Einzelwoerter
    (veraltet|ueberholt|abgeschafft) meldet ausgerechnet dieses Doc — eines, das
    sich ausdruecklich fuer GUELTIG erklaert. Dieser Test haelt fest, dass die
    Verankerung bleibt.
    """
    tabelle, regeln = _fixture(tmp_path, inhalte={
        "feedback_persona_schutz.md":
            "> **Dieses Regelwerk ist AUSGEGLIEDERT, nicht abgeschafft.**\n"})
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "fuer ueberholt: 0" in ausgabe


def test_tabelle_ohne_situationen_ist_fehler_statt_falsch_gruen(tmp_path):
    """Dead-Green-Riegel, Fall 1: gar keine Situationen."""
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text(json.dumps({"stand": "x", "situationen": []}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER


def test_tabelle_mit_null_zielen_ist_fehler_statt_falsch_gruen(tmp_path):
    """Dead-Green-Riegel, Fall 2 — die Luecke aus Audit-Runde 1.

    Situationen VORHANDEN, `ziele` durchweg leer: die erste Fassung liess das
    durch und meldete "1 Situationen · 0 Ziel-Nennungen · 0 geprueft · hart 0 ·
    weich 0", Exit 0. Gruen gemeldet, nichts geprueft. Der Riegel haengt jetzt an
    der Zahl der ZIELE (Situations-Ziele + Cluster-Dateien), nicht an der Zahl
    der Situationen — dieser Test haelt das fest.
    """
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text(json.dumps(
        {"situationen": [{"situation": "x", "ziele": []}], "cluster": []}),
        encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER


def test_nur_cluster_dateien_reichen_als_pruefstoff(tmp_path, capsys):
    """Gegenprobe zum Riegel: er darf nicht ZU scharf sein.

    Eine Tabelle ohne Situations-Ziele, aber mit Cluster-Dateien hat sehr wohl
    etwas zu pruefen — sonst waere der Riegel selbst ein toter Gruen-Zustand von
    der anderen Seite (er blockierte einen gueltigen Lauf).
    """
    tabelle, regeln = _fixture(tmp_path, situationen=[{"situation": "x", "ziele": []}])
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "1 eindeutige Ziel-Dateien geprueft" in ausgabe


@pytest.mark.parametrize("rohdaten, was", [
    ({"situationen": ["x"], "cluster": []},
     "Situations-Eintrag ist ein String statt eines Objekts"),
    ({"situationen": [{"ziele": ["a.md"]}], "cluster": []},
     "Feld situation fehlt"),
    ({"situationen": [{"situation": "x", "ziele": "a.md"}], "cluster": []},
     "ziele ist ein String statt einer Liste"),
    ({"situationen": [{"situation": "x", "ziele": [42]}], "cluster": []},
     "Ziel-Eintrag ist kein Dateiname"),
    ({"situationen": [{"situation": "x", "ziele": ["a.md"]}], "cluster": ["y"]},
     "Cluster-Eintrag ist ein String statt eines Objekts"),
    ({"situationen": [{"situation": "x", "ziele": ["a.md"]}],
      "cluster": [{"name": "c", "dateien": "b.md"}]},
     "Cluster-dateien ist ein String statt einer Liste"),
])
def test_formkaputte_tabelle_endet_mit_exit_2(tmp_path, rohdaten, was):
    """Formbruch ist FATAL (2), NICHT Exit 1 und nicht Absturz — Audit-Runde 2.

    Reproduziert war: `{"situationen": ["x"], "cluster": []}` starb in
    `_lookup_ziele` an `'str' object has no attribute 'get'` und endete mit
    Exit 1. Im Vertrag dieses Moduls heisst 1 aber "Befunde vorhanden" — ein
    Aufrufer, der nur den Code liest, haelt eine kaputte Tabelle dann fuer einen
    normalen Melde-Lauf. Genau dafuer ist 2 da.
    """
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text(json.dumps(rohdaten), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER, was


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("ziel", [
    "../scripts/regeln_index.py",       # der reproduzierte Blocker
    "..",
    "sub/foo.md",
    "sub\\foo.md",
    "/etc/passwd",
    pytest.param("X:/01_Agent_set-r-1/scripts/regeln_index.py", id="laufwerks-absolut"),
    "C:foo.md",                          # laufwerksrelativ, ohne Trenner
    " feedback_persona_schutz.md",       # fuehrendes Leerzeichen
])
def test_ziel_darf_nicht_aus_regeln_ausbrechen(tmp_path, ziel):
    """BLOCKER aus Audit-Runde 3: Pfad-Ziele endeten GRUEN.

    Reproduziert war das Ziel `../scripts/regeln_index.py`: `--check` meldete
    "1 geprueft · hart 0 · weich 0", Exit 0 — obwohl keine einzige Regel-Datei
    angefasst wurde. Die harte Klasse heisst woertlich "nicht in `regeln`
    vorhanden"; genau das war die Datei, und sie zaehlte als vorhanden.

    Exit 2 (formkaputt), nicht Exit 1 (hart): eine Tabelle mit Pfad-Angaben ist
    FALSCH GEBAUT, nicht veraltet — und "veraltet" ist die Aussage, die 1
    transportiert.
    """
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text(json.dumps(
        {"situationen": [{"situation": "x", "ziele": [ziel]}], "cluster": []}),
        encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER


def test_cluster_datei_darf_ebenfalls_nicht_ausbrechen(tmp_path):
    """Cluster-Dateien gehen denselben Weg — derselbe Riegel muss greifen."""
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text(json.dumps(
        {"situationen": [{"situation": "x", "ziele": ["feedback_persona_schutz.md"]}],
         "cluster": [{"name": "c", "dateien": ["../scripts/regeln_index.py"]}]}),
        encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER


def test_aufgeloeste_schicht_greift_auch_ohne_verknuepfung(tmp_path):
    """Die zweite Schicht, deterministisch und ohne Sonderrechte geprueft.

    `lookup_pruefen` wird DIREKT gerufen (der Formfehler-Riegel aus
    `_lade_tabelle` laeuft dabei nicht mit) — genau die Lage, in der ein
    kuenftiger Aufrufer das Modul als Bibliothek nutzt, ohne die Tabelle durch
    `_lade_tabelle` geschickt zu haben. Dann muss die aufgeloeste Pruefung allein
    tragen. Der Symlink-Test darunter deckt denselben Zweig ueber den realen
    Anlass ab, braucht dafuer aber Windows-Sonderrechte und faellt sonst aus.
    """
    regeln = tmp_path / "regeln"
    regeln.mkdir()
    (tmp_path / "aussen.md").write_text(_md("Ausserhalb.\n"), encoding="utf-8")
    daten = {"situationen": [{"situation": "x", "ziele": ["../aussen.md"]}],
             "cluster": []}
    with pytest.raises(SystemExit) as exc:
        ri.lookup_pruefen(daten, regeln)
    assert exc.value.code == ri.EX_FEHLER


def test_aufgeloeste_schicht_faengt_verknuepfung_aus_regeln_heraus(tmp_path):
    """Die ZWEITE Riegel-Schicht, direkt geprueft.

    Ueber die Tabelle ist sie nicht erreichbar — der Formfehler-Riegel greift
    vorher. Sie existiert fuer den Fall, den eine Zeichen-Pruefung nicht sehen
    kann: ein gueltiger Dateiname in `regeln/`, der als Verknuepfung aus dem
    Ordner hinauszeigt. Ohne diesen Test waere der Zweig ungeprueft — und ein
    ungeprueftes Sicherheitsnetz ist keins.

    `lookup_pruefen` wird deshalb bewusst DIREKT mit einem Daten-Dict gerufen,
    nicht ueber `_lade_tabelle`.
    """
    regeln = tmp_path / "regeln"
    regeln.mkdir()
    aussen = tmp_path / "aussen.md"
    aussen.write_text(_md("Datei ausserhalb der Regel-Wurzel.\n"), encoding="utf-8")
    verknuepfung = regeln / "feedback_falle.md"
    try:
        verknuepfung.symlink_to(aussen)
    except (OSError, NotImplementedError):
        pytest.skip("bewusst: Verknuepfungen ohne Sonderrecht nicht anlegbar (Windows)")
    daten = {"situationen": [{"situation": "x", "ziele": ["feedback_falle.md"]}],
             "cluster": []}
    with pytest.raises(SystemExit) as exc:
        ri.lookup_pruefen(daten, regeln)
    assert exc.value.code == ri.EX_FEHLER


def test_echte_datei_in_der_wurzel_passiert_die_aufgeloeste_schicht(tmp_path):
    """Gegenprobe: die aufgeloeste Schicht darf den Normalfall nicht blocken."""
    tabelle, regeln = _fixture(tmp_path)
    daten = json.loads(tabelle.read_text(encoding="utf-8"))
    geprueft, hart, weich = ri.lookup_pruefen(daten, regeln)
    assert (geprueft, hart, weich) == (4, [], [])


def test_normaler_dateiname_laeuft_weiter_durch(tmp_path, capsys):
    """Gegenprobe zum Ausbruch-Riegel: er darf den Normalfall nicht treffen."""
    tabelle, regeln = _fixture(tmp_path)
    code = _lauf(tabelle, regeln, "--check")
    ausgabe = capsys.readouterr().out
    assert code == ri.EX_SAUBER
    assert "4 eindeutige Ziel-Dateien geprueft" in ausgabe


def test_kaputte_tabelle_bricht_hart_ab(tmp_path):
    tabelle, regeln = _fixture(tmp_path)
    tabelle.write_text("{ kein gueltiges json", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _lauf(tabelle, regeln, "--check")
    assert exc.value.code == ri.EX_FEHLER


# --- 7. Wach-Tests an der ECHTEN Tabelle -----------------------------------

def test_echte_tabelle_traegt_die_lagen_aus_den_koepfen():
    """Wach-Test: `situationen` ist seit W-RK-3 aus den Koepfen erzeugt, nicht von Hand.

    Die frueheren festen Zahlen (16 Lagen, 23 Zuordnungen, Skill-Ableitung W-ABBAU-8)
    gelten nicht mehr; die Soll-Werte kommen jetzt aus den Koepfen selbst. Zaehlen und
    Reihenfolge prueft `tests/test_regelkarte_w_rk_3_beispiele.py` ausfuehrlich.
    """
    daten = ri._lade_tabelle()
    regeln, _papiere, _texte = ri._lese_regel_koepfe(ri.REGELN)
    erwartet = ri._lagen_zu_regeln(regeln)
    assert [(e["situation"], e["ziele"]) for e in daten["situationen"]] == list(erwartet.items())
    assert [c["name"] for c in daten["cluster"]] == ["Bauklassen"]


def test_echte_tabelle_zeigt_auf_keine_fehlende_datei():
    """Gruen muss erreichbar sein: 🔴 = 0 ist die Zusage, 🟡 bleibt frei.

    Bewusst wird NICHT auf 'genau ein weicher Befund' festgenagelt — sonst
    wuerde der Test ausgerechnet dann rot, wenn jemand die ueberholte Zeile
    aufloest, also das Richtige tut.
    """
    daten = ri._lade_tabelle()
    geprueft, hart, _weich = ri.lookup_pruefen(daten)
    assert hart == []
    # EXAKT, nicht ">= x" (Audit-Runde 3): eine Untergrenze laesst Ziele verschwinden,
    # ohne dass ein Test rot wird. Seit W-RK-3 kommt die Zahl aus den Koepfen: jede Regel
    # (eindeutig) plus die Cluster-Dateien, die keine Regel sind (seit R6 #1980 gibt es keine:
    # BAUKLASSEN.md ist selbst eine Regel).
    regeln, _papiere, _texte = ri._lese_regel_koepfe(ri.REGELN)
    cluster_dateien = {d for c in daten["cluster"] for d in c["dateien"]}
    assert geprueft == len(set(regeln) | cluster_dateien)


# --- Die Ableitung selbst: B3 "abgeleitet, nicht abgetippt" ----------------

#: Die Ableitungs-Quelle als MITREISENDE Fixture.
#:
#: Sie ist eine wortgleiche Kopie von `_runtime/w3_tabelle_roh.json`, und
#: das mit Absicht doppelt: `_runtime/` ist Wegwerf-Bereich und komplett
#: git-ignoriert (`_runtime/.gitignore` beginnt mit `*` und laesst nur sich
#: selbst durch — ausdruecklich als "ein ganzer Ordner, keine Ausnahmen"
#: begruendet). Das Original reist also NIE mit. Ein Test, der dagegen prueft,
#: waere in jeder anderen Arbeitskopie und in jedem frischen Klon uebersprungen —
#: gruen gemeldet, nichts festgehalten. Genau die Fehlerklasse, gegen die diese
#: Welle gebaut ist, und genau die Haus-Regel "nicht-messbar nie gruen".
#:
#: Die Datei ist der BELEG, nicht Arbeitsmaterial: sie wurde mechanisch aus dem
#: Body des aufgeloesten Skills `ks-rules-load` extrahiert, nicht getippt. Wer
#: die Tabelle inhaltlich aendern will, aendert BEIDE — und der Test unten sagt
#: es, wenn nur eine wandert.
ABLEITUNGS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "regeln_lookup_ableitung.json"


def test_tabelle_ist_feld_fuer_feld_die_abgeleitete():
    """Riegel gegen Drift zwischen Koepfen und Auslieferung (seit W-RK-3).

    Quelle der Ableitung sind die Koepfe in `regeln/`, nicht mehr die Roh-Tabelle des
    aufgeloesten Skills `ks-rules-load` (Fixture `regeln_lookup_ableitung.json` gilt nur
    fuer den Stand bis W-RK-3). Geprueft wird woertlich und in Reihenfolge, Feld fuer Feld.
    """
    regeln, _papiere, _texte = ri._lese_regel_koepfe(ri.REGELN)
    soll = [{"situation": lage, "ziele": ziele}
            for lage, ziele in ri._lagen_zu_regeln(regeln).items()]
    ist = ri._lade_tabelle()["situationen"]
    assert len(ist) == len(soll)
    for nr, (a, b) in enumerate(zip(ist, soll)):
        assert a["situation"] == b["situation"], "Situations-Text %s gedriftet" % nr
        assert a["ziele"] == b["ziele"], "Ziel-Liste %s gedriftet" % nr


def test_cluster_sind_vollstaendig_und_zeigen_auf_echte_dateien():
    """Die zwei Sonder-Regeln ausserhalb der Tabelle duerfen nicht verlorengehen.

    Sie stehen NICHT in der Roh-Tabelle (die traegt nur die Situations-Zeilen),
    also gibt es fuer sie keine zweite Quelle zum Abgleich — deshalb hier
    namentlich, samt Dateien und nicht-leerer Auslöse-Bedingung.
    """
    daten = ri._lade_tabelle()
    cluster = {c["name"]: c for c in daten["cluster"]}
    assert list(cluster) == ["Bauklassen"]
    assert cluster["Bauklassen"]["dateien"] == ["BAUKLASSEN.md"]
    for c in daten["cluster"]:
        assert c["wann_volltext"].strip(), "%s ohne Auslöse-Bedingung" % c["name"]
        for name in c["dateien"]:
            # W-RK-5 E2: die Regel liegt im Ordner ihrer Lage; gesucht wird ueber den Namen (wie das Werkzeug).
            assert ri._finde_regel(name, ri.REGELN) is not None, "%s fehlt in regeln/" % name


# --- Verweis-Muster (W-RK-3 Runde 3): nur vollstaendige Dateinamen im Regel-Ordner zaehlen ---

_BEKANNT = {"regel.md", "ziel.md"}


@pytest.mark.parametrize("text", [
    "siehe regel.md im Text",
    "Link [x](regel.md) hier",
    "Link [x](./regel.md) hier",
    "Link [x](regel.md#abschnitt) hier",
    "Satzende nennt regel.md.",
    "Pfad regeln/regel.md zaehlt",
])
def test_verweis_gueltige_formen_zaehlen(text):
    assert ri._verweise({"von.md": text}, _BEKANNT) == [("von.md", "regel.md")]


@pytest.mark.parametrize("text", [
    "Sicherung regel.md.bak",
    "Endung regel.mdx",
    "andere Ordner andere\\regel.md",
    "anderer Ordner andere/regel.md",
])
def test_verweis_unvollstaendiger_name_oder_fremder_ordner_zaehlt_nicht(text):
    assert ri._verweise({"von.md": text}, _BEKANNT) == []


def test_ort_uebersicht_liegt_in_der_papier_wurzel(tmp_path, monkeypatch):
    """Faengt: die Regelkarte wird trotz `KS_PAPIER_ROOT` in den Code-Baum geschrieben/gelesen."""
    _kopie_der_regel_welt(tmp_path, monkeypatch)
    papier = tmp_path / "papier"
    papier.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    name = "REFERENZ_Regelkarte-Uebersicht.md"
    assert ri.stelle_erzeugnisse_bereit() is True
    assert (papier / "docs" / "referenz" / name).is_file()
    assert not (tmp_path / "docs" / "referenz" / name).exists()
    assert ri.stelle_erzeugnisse_bereit() is False


def test_ort_uebersicht_folgt_ohne_papier_variable_dem_arbeitsort(tmp_path, monkeypatch):
    """Faengt: die `__file__`-Wurzel wird als ausdruecklicher Arbeitsbaum durchgereicht und
    verdraengt die Arbeitsort-Aufloesung (Vertrag §7.1)."""
    ohne_orte(monkeypatch)
    (tmp_path / "Bau_System").mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)
    assert ri._uebersicht_pfad() == (
        tmp_path / "Bau_System" / "docs" / "referenz" / "REFERENZ_Regelkarte-Uebersicht.md")


def test_ort_unbrauchbare_einstellung_endet_mit_exit_2(tmp_path, monkeypatch, capsys):
    """Faengt: ein unbrauchbares `KS_SYSTEM_ORT` endet als Traceback statt als Meldung mit Exit 2."""
    _kopie_der_regel_welt(tmp_path, monkeypatch)
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", "relativ/kein_ort")
    assert ri.main(["erzeugen", "--dry-run"]) == 2
    assert "KS_SYSTEM_ORT" in capsys.readouterr().err


def test_ort_uebersicht_namen_kommen_aus_wurzeln(tmp_path, monkeypatch):
    """Faengt: Archiv-Zaehlung oder Papier-Ordner der Regelkarte behalten ein eigenes Literal."""
    monkeypatch.setattr(ri.wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    monkeypatch.setattr(ri.wurzeln, "PAPIER_DOCS", "probe_docs")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    (tmp_path / "_probe_archiv").mkdir()
    (tmp_path / "_probe_archiv" / "alt.md").write_text("x", encoding="utf-8")
    text = ri._uebersicht_text(tmp_path, {}, {}, {}, [])
    assert "- `regeln/_probe_archiv/`: 1 archivierte Dateien" in text
    assert ri._uebersicht_pfad() == tmp_path / "probe_docs" / "referenz" / ri.UEBERSICHT_NAME


def test_ort_lebende_zone_erkennt_das_archiv_aus_wurzeln(monkeypatch):
    """Faengt: Lebende Zone und Index-Pruefung behalten ein eigenes Archiv-Literal."""
    monkeypatch.setattr(ri.wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    assert ri.in_lebender_zone("regeln/_probe_archiv/alt.md") is False
    assert ri.in_lebender_zone("regeln/neu.md") is True


# ---------------------------------------------------------------------------
# O3 (#4093): Groessen-Warnung je Lage im Erzeuger — Warnung, Exit 0, nichts gekuerzt.
# Die Proben sind eigene Wegwerf-Lagen in einer kleinen Regel-Welt, weil die echten Lagen
# nach dem Kuerzen unter der Schwelle liegen (Nachher-Zustand, nicht pruefbar als Rot-Fall).
# ---------------------------------------------------------------------------
def _o3_welt(tmp_path, monkeypatch, lagen):
    """Kleine eigene Regel-Welt: `lagen` = {lage: [(name, description), ...]}.

    Kopiert nur die zwei Kopf-/Archiv-Quellen und die Nachschlage-Tabelle aus dem Repo, damit
    die Probe nicht am Zustand der echten `regeln/` haengt (Groesse der echten Lagen wechselt).
    """
    import shutil
    regeln = tmp_path / "regeln"
    regeln.mkdir()
    nr = 0
    for lage, eintraege in lagen.items():
        for name, beschreibung in eintraege:
            nr += 1
            (regeln / ("probe_regel_%s.md" % nr)).write_text(
                '---\nname: "%s"\ndescription: "%s"\nmaschinell geprüft: ""\nlagen: ["%s"]\n'
                'bindung: P2\n---\nRegel.\n' % (name, beschreibung, lage), encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(_REPO / "scripts" / "regeln_lookup.json",
                    tmp_path / "scripts" / "regeln_lookup.json")
    shutil.copytree(_REPO / "scripts" / "regeln_quellen", tmp_path / "scripts" / "regeln_quellen")
    (tmp_path / "docs" / "referenz").mkdir(parents=True)
    monkeypatch.setattr(ri, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ri, "REGELN", regeln)
    monkeypatch.setattr(ri, "INDEX", regeln / "MEMORY.md")
    monkeypatch.setattr(ri, "LOOKUP_TABELLE", tmp_path / "scripts" / "regeln_lookup.json")
    monkeypatch.setattr(ri, "WEGWEISER_ORDNER", regeln / "_wegweiser")
    return regeln


def _o3_warnzeilen(text, lage):
    """Die Warnzeilen des Laufs, die `lage` nennen (eine Zeile je Lage, O3)."""
    return [z for z in text.splitlines() if lage in z and "Warn-Schwelle" in z]


def _o3_lang(zeichen, stamm="Beschreibung"):
    """Eine Beschreibung mit genau `zeichen` Zeichen (kein Zeilenumbruch, kein Anfuehrungszeichen)."""
    return (stamm + " ").ljust(zeichen, "x")[:zeichen]


def test_o3_warnung_lage_ueber_schwelle(tmp_path, monkeypatch, capsys):
    """Faengt: fehlende Warnung, Warnung ohne Ist-Wert/Schwelle, Abbruch statt Warnung, stilles Kuerzen.

    Gegeben eine Lage ueber der Warn-Schwelle, wenn die Uebersicht erzeugt wird, dann nennt die
    Warnung Lage, Ist-Wert und Schwelle und der Lauf endet mit Exit 0.
    """
    lang = _o3_lang(400)
    regeln = _o3_welt(tmp_path, monkeypatch, {"Probe-Warnlage": [("Probe Warnregel", lang)]})
    assert ri.main(["erzeugen"]) == 0
    aus = capsys.readouterr()
    lage_text = (regeln / "_wegweiser" / "probe-warnlage.md").read_text(encoding="utf-8")
    # Nichts wird still gekuerzt: die lange Beschreibung steht vollstaendig im Wegweiser.
    assert lang in lage_text
    ist = len(lage_text)
    schwelle = ist - len(lang) + 160  # Untergrenze = Ist minus Beschreibung; + 160 je Regel
    zeilen = _o3_warnzeilen(aus.out + aus.err, "Probe-Warnlage")
    assert len(zeilen) == 1, aus.out + aus.err
    assert str(ist) in zeilen[0]
    assert str(schwelle) in zeilen[0]
    assert ist > schwelle


def test_o3_keine_warnung_kurze_beschreibung(tmp_path, monkeypatch, capsys):
    """Faengt: Warnung ohne Ueberschreitung (Dauer-Alarm) und einen Wegweiser, der die
    Beschreibung nicht woertlich traegt (Zeilen-Zerlegung/Umformung beim Erzeugen).

    Gegeben eine Regel mit gekuerzter Beschreibung, wenn die Uebersicht erzeugt wird, dann steht
    die kurze Beschreibung in der Uebersicht und die Lage liegt unter der Warn-Schwelle.
    """
    kurz = "Kurz: traegt die Regel in einem Satz."
    genau = _o3_lang(160)
    regeln = _o3_welt(tmp_path, monkeypatch, {"Probe-Kurzlage": [("Probe Kurz", kurz),
                                                               ("Probe Genau", genau)]})
    assert ri.main(["erzeugen"]) == 0
    aus = capsys.readouterr()
    lage_text = (regeln / "_wegweiser" / "probe-kurzlage.md").read_text(encoding="utf-8")
    assert "- " in lage_text and kurz in lage_text
    assert genau in lage_text
    assert len(kurz) <= 160 and len(genau) == 160
    assert _o3_warnzeilen(aus.out + aus.err, "Probe-Kurzlage") == []


def test_o3_schwelle_rechnung(tmp_path, monkeypatch, capsys):
    """Faengt: eine Schwelle ohne das Budget je Regel (nur Untergrenze), eine Schwelle ohne die
    Regel-Zahl (Lage mit wenigen, langen Beschreibungen kaeme ungewarnt durch) und ein `>=`
    statt `>` an der Grenze.

    Ebene B O3 Was: Schwelle = Darstellungs-Untergrenze der Lage + 160 Zeichen je Regel. Weil die
    Untergrenze in Ist und Schwelle gleich eingeht, entscheidet allein die Summe der
    Beschreibungslaengen gegen 160 x Regeln — reine Zeichen-Groessen, kein Format-Wissen.
    """
    regeln = _o3_welt(tmp_path, monkeypatch, {
        # genau an der Schwelle: 2 x 160 = 320 = 160 x 2 -> keine Warnung
        "Probe-Grenze": [("Probe A", _o3_lang(160)), ("Probe B", _o3_lang(160))],
        # ein Zeichen darueber -> Warnung
        "Probe-Drueber": [("Probe C", _o3_lang(160)), ("Probe D", _o3_lang(161))],
        # gleiche Zeichen-Summe wie Probe-Grenze, aber nur EINE Regel -> Warnung (Faktor Regeln)
        "Probe-Eine-Lang": [("Probe E", _o3_lang(320))],
    })
    assert ri.main(["erzeugen"]) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert _o3_warnzeilen(text, "Probe-Grenze") == []
    assert len(_o3_warnzeilen(text, "Probe-Drueber")) == 1
    assert len(_o3_warnzeilen(text, "Probe-Eine-Lang")) == 1
    # Der Erzeuger kuerzt nie: die 320-Zeichen-Beschreibung steht vollstaendig im Wegweiser.
    assert _o3_lang(320) in (regeln / "_wegweiser" / "probe-eine-lang.md").read_text(encoding="utf-8")
