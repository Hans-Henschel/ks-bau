"""Private Vorbau-Verträge der drei unveränderten Grob-Beispiele (F8).

Kein Feature-Bau, keine Hans-Abnahme. Schreibziel allein diese Testdatei;
temporäre Gerüste/Kopien liegen in eigenen eingehegten Runtime-Proben. Verbraucher:
gate_vorflug (CLI/write_skelett/Copy-Anker/Formpunkt),
bauplan_lookup (echte Hans-Tabelle/Fortschritt), park_wiedervorlage (JSON).
Alle Produktionsquellen und die drei DOCWACHT-Papiere bleiben read-only.
O3: drei kurze Zeilen nur für Als Nächstes und Zuletzt geändert; keine neue
Grenze für Bei Dir. Hans' Öffnen/ohne Scrollen bleibt eine separate Handprobe.
Baseline ist der ausdrücklich gepinnte Claim-Commit, nicht der spätere HEAD.
"""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import pytest

from bauplan_lookup import (
    _find_hans_uebersicht_table,
)
from scripts import wurzeln
from scripts.start_hilfe import verborgen_kwargs
from utils import atomic_write_text, validate_code_write
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)


ROOT = Path(__file__).resolve().parents[1]
# Papier-Basis (Bestands-Tests): KS_PAPIER_ROOT bzw. Arbeitsbaum, nicht der Code-Ort aus __file__.
PAPIER = Path(wurzeln.papier_basis())
BASE_OID = "4840e9ae1b9faf09eb7c494b0d418f0784d84053"
# E4 (#1398): die DOCWACHT-Papiere liegen im Vorhaben-Ordner #498.
PLAN_DIR = _REL_VORHABEN + "/bau-system/498-sys-docwacht-01"
MAIN = f"{PLAN_DIR}/BAUPLAN_SYS-DOCWACHT-01.md"
FORM = f"{PLAN_DIR}/BAUPLAN_SYS-DOCWACHT-01_Bauplan-Form.md"
GROB = f"{PLAN_DIR}/BAUPLAN_SYS-DOCWACHT-01_Uebersicht-Grob.md"
PAPERS = (MAIN, FORM, GROB)
CAP = r"(?:höchstens|hoechstens|maximal|max\.?|≤)\s*(?:3|drei)\s*(?:kurze\s*)?Zeilen"


def _run(argv, cwd):
    result = subprocess.run(
        argv, cwd=cwd, env={**os.environ, "PYTHONIOENCODING": "utf-8",
                               "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, encoding="utf-8", check=False, **verborgen_kwargs(),
    )
    assert result.returncode == 0, (
        "CLI/Fixture-Fehler", argv, result.returncode, result.stdout, result.stderr
    )
    return result


def _baseline(rel):
    # W-ABBAU-10 (#1008) + E4 (#1398): BASE_OID kennt den Plan-Ordner unter seinem alten Namen und Ort.
    rel = rel.replace(PLAN_DIR, "docs/" + "reno" + "vation/bauplaene", 1)
    return _run(["git", "show", f"{BASE_OID}:{rel}"], ROOT).stdout


def _save(path, text):
    assert path.resolve().is_relative_to(ROOT), f"Fixture außerhalb Proof: {path}"
    assert path.parent.is_dir()
    assert not path.exists(), f"Kein Überschreiben: {path}"
    atomic_write_text(path, text, caller_hint="grob-beispiel-fixture")
    result = validate_code_write(path)
    assert result["ok"], result


@pytest.fixture
def proof():
    # Je Test/xdist-Worker exklusiv angelegt; pytest-basetemp darf extern liegen.
    # TemporaryDirectory räumt nur die selbst erzeugte Probe nach dem yield auf.
    runtime = wurzeln.runtime_pfad(ROOT)
    assert runtime.is_dir(), runtime
    with tempfile.TemporaryDirectory(prefix="grob-beispiel-", dir=runtime) as directory:
        probe = Path(directory).resolve()
        assert probe.is_relative_to(runtime.resolve()) and probe.is_relative_to(ROOT), probe
        print("EIGENE ROOT-PROBE", str(probe))
        yield probe


def _field(text, name):
    match = re.search(
        rf"^\*\*{re.escape(name)}:\*\*\s*(.*?)(?=^\*\*[^\n]+:\*\*|^## |\Z)",
        text, re.MULTILINE | re.DOTALL,
    )
    assert match is not None, f"Fixture/Quelle: Feld {name} fehlt"
    return match.group(1).strip()


def _rows(text):
    table = _find_hans_uebersicht_table(text)
    assert table is not None, "Keine echte Hans-Wellentabelle"
    assert table["header_cols"][:4] == [
        "Welle", "Was sie tut (in einfach)", "notwendigkeit", "Status"
    ], table
    assert table["header_cols"][4:] in ([], ["Hängt ab von"]), table
    lines = text[table["header_start"]:table["body_end"]].splitlines()[2:]
    return [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in lines if line.strip().startswith("|")]


def _wave_name(cell):
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cell.replace("**", ""))


def _header_checks(text, label, errors):
    rows = _rows(text)
    if any(row[0].startswith("↳ Entscheid") for row in rows):
        errors.append(f"{label}: Entscheid-Tabellenzeile vorhanden")
    bei = _field(text, "Bei Dir")
    if re.search(CAP, bei, re.IGNORECASE):
        errors.append(f"{label}: alte Drei-Zeilen-Grenze bei Bei Dir: {bei}")
    if re.search(r"(?:jeder Punkt|jede Entscheidung).*?(?:Tabelle|Tabellenzeile)",
                 bei, re.IGNORECASE):
        errors.append(f"{label}: Bei Dir verlangt Tabellenzeile: {bei}")
    if not re.search(r"nummeriert", bei, re.IGNORECASE):
        errors.append(f"{label}: nummerierte offene Entscheidungen nicht angewiesen")
    for field in ("Als Nächstes", "Zuletzt geändert"):
        if not re.search(CAP, _field(text, field), re.IGNORECASE):
            errors.append(f"{label}: positive ≤3-Grenze für {field} fehlt")


def _formpoint_checks(text, label, errors):
    # Semantische Bausteine, nicht ein selbst kopierter Soll-Erfolgsstring.
    normalized = text.casefold()
    requirements = {
        "Hauptplan/Wellen": r"hauptplan.*?wellen",
        "Wellenplan/Etappen": r"wellen[- ]?(?:bau)?plan.*?etappen",
        "Park/kann": r"park.*?kann",
        "Bei Dir nummeriert": r"bei dir.*?nummeriert",
        "Bei Dir ohne feste Grenze": r"(?:ohne.*?(?:zeilenzahl|grenze)|keine.*?dreier)",
        "Anzahl und Link": r"(?:anzahl|\bn\b).*?link",
        "keine Entscheid-Zeilen": r"keine.*?entscheid.*?(?:zeilen|tabelle)",
    }
    for requirement, pattern in requirements.items():
        if not re.search(pattern, normalized, re.DOTALL):
            errors.append(f"{label}: {requirement} nicht eindeutig beschrieben")
    if "mit allen wellen und entscheiden" in normalized:
        errors.append(f"{label}: alte operative Phrase mit allen Wellen und Entscheiden")


def _park_json(root):
    result = _run([sys.executable, str(ROOT / "scripts/park_wiedervorlage.py"),
                   "--json", "--root", str(root), "--stichtag", "2026-12-31"], ROOT)
    data = json.loads(result.stdout)
    assert data["stichtag"] == "2026-12-31"
    for rel in (MAIN, FORM):
        sources = [source for source in data["quellen"] if source["pfad"] == rel]
        assert len(sources) == 1 and sources[0]["status"] == "gelesen", sources
    # SYS-PARKTRIGGER-01 (#1602): Messweg-Arten sind eigene Meldungen, nicht Teil der Park-Identität
    entries = [entry for entry in data["eintraege"]
               if entry["quelle"] == "bauplan" and entry["datei"] in (MAIN, FORM)
               and not str(entry["art"]).startswith("messweg_")]
    # Identität ohne Zeilennummer: der echte Readervertrag fall_id(:314–318).
    identities = sorted((entry["quelle"], entry["datei"], entry["id"],
                         entry["art"], entry["review"]) for entry in entries)
    print("DOCWACHT-PARK-READER", str(root), json.dumps(entries, ensure_ascii=False))
    return identities


