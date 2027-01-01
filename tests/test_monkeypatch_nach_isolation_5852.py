"""#5852: echte zentrale Fixtures im selben Prozess, kein Kindprozess.

Faengt eigenes MonkeyPatch.context() im zentralen function/autouse-Scope;
keine Aussage ueber lokale Test-Fixtures oder Ersetzungen ohne monkeypatch.
V5: sequenzieller Auftrag; Lastprobe bleibt beim Router.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys
import types

import pytest

pytest_plugins = ("pytester",)
CONFTEST = Path(__file__).with_name("conftest.py")


def _fehlende_isolationen(quelltext):
    baum = ast.parse(quelltext)
    fixtures = {}
    isolationen = set()
    for funktion in baum.body:
        if not isinstance(funktion, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dekorator in funktion.decorator_list:
            aufruf = dekorator if isinstance(dekorator, ast.Call) else None
            ziel = aufruf.func if aufruf else dekorator
            if not (isinstance(ziel, ast.Attribute) and ziel.attr == "fixture"
                    and isinstance(ziel.value, ast.Name) and ziel.value.id == "pytest"):
                continue
            optionen = {k.arg: ast.literal_eval(k.value) for k in aufruf.keywords} if aufruf else {}
            name = optionen.get("name", funktion.name)
            fixtures[name] = {a.arg for a in funktion.args.posonlyargs + funktion.args.args
                              + funktion.args.kwonlyargs}
            eigener_kontext = any(
                isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
                and k.func.attr == "context" and isinstance(k.func.value, ast.Attribute)
                and k.func.value.attr == "MonkeyPatch"
                and isinstance(k.func.value.value, ast.Name)
                and k.func.value.value.id == "pytest"
                for k in ast.walk(funktion))
            if (optionen.get("autouse", False) and optionen.get("scope", "function") == "function"
                    and eigener_kontext):
                isolationen.add(name)

    def erreichbar(start):
        besucht = set()
        offen = list(fixtures[start])
        while offen:
            name = offen.pop()
            if name in besucht:
                continue
            besucht.add(name)
            if name in fixtures and name != start:
                offen.extend(fixtures[name])
        return besucht

    # Fixtures, die selbst (auch mittelbar) monkeypatch brauchen, waeren ein Kreis.
    return sorted(name for name in isolationen
                  if "monkeypatch" not in erreichbar(name)
                  and name not in erreichbar("monkeypatch"))


def test_jede_zentrale_umlenkung_steht_vor_monkeypatch():
    quelle = CONFTEST.read_text(encoding="utf-8")
    assert _fehlende_isolationen(quelle) == [], "Vergessene Fixture: " + ", ".join(
        _fehlende_isolationen(quelle))
    probe = """
import pytest
@pytest.fixture(autouse=True)
def vergessen():
    with pytest.MonkeyPatch.context():
        yield
@pytest.fixture
def zwischen(vergessen):
    pass
@pytest.fixture
def monkeypatch(zwischen, monkeypatch):
    return monkeypatch
"""
    assert _fehlende_isolationen(probe) == []
    assert _fehlende_isolationen(probe.replace("def zwischen(vergessen):", "def zwischen():")) == [
        "vergessen"]


def test_ersetzung_in_altwelt_bleibt_nicht_stehen(pytester):
    import ticket_sitzung

    original = ticket_sitzung._audit_funde_maengel
    zentral = sys.modules["conftest"]
    plugin = types.ModuleType("isolation_5852_plugin")
    # Echte Fixture-Definitionen, kein Nachbau ihrer Umlenkung oder Reihenfolge.
    for name in ("monkeypatch", "_5115_wegwerf_werkstatt", "_e9_altwelt_eingaben",
                 "_e3_auftrag_mit_diff_hermetisch", "_rot_tor_isoliert",
                 "_build_rohausgabe_isoliert", "_papier_ort_repo_vorgabe",
                 "_spuren_umgebung_je_test", "_isolate_sys_path",
                 "_isolate_process_wide_profile_slots", "_graph_checkpoint_je_test"):
        setattr(plugin, name, getattr(zentral, name))
    altname = "test_ticket_sitzung_fremd_gehostet"
    assert altname in zentral._E9_ALTWELTEN
    alt = pytester.makepyfile(**{altname: """
import ticket_sitzung as ts

def test_ersetzen(monkeypatch):
    assert ts._audit_funde_maengel.__module__ == '_e9_testwelt'
    monkeypatch.setattr(ts, '_audit_funde_maengel', lambda *a, **k: [])
"""})
    folge = pytester.makepyfile(test_folge_5852="""
import ticket_sitzung as ts

def test_original():
    assert ts._audit_funde_maengel is ORIGINAL
""")

    def original_mitgeben(items):
        for item in items:
            item.module.ORIGINAL = original

    plugin.pytest_collection_modifyitems = original_mitgeben
    try:
        # Die volle Suite hat die echte Altdatei bereits bei Collection geladen.
        # Nur fuer die Probe ihren Namen freigeben, danach exakt zurueckstellen.
        with pytest.MonkeyPatch.context() as patch:
            patch.delitem(sys.modules, altname, raising=False)
            patch.delitem(sys.modules, "test_folge_5852", raising=False)
            ergebnis = pytester.runpytest_inprocess(
                "-q", "-p", "no:cacheprovider", str(alt), str(folge), plugins=[plugin])
            ergebnis.assert_outcomes(passed=2)
    finally:
        # Auch die rote Gegenprobe darf keine Audit-Testwelt im Elternlauf lassen.
        ticket_sitzung._audit_funde_maengel = original
