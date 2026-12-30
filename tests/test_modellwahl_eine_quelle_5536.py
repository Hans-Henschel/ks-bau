"""W-MW-3 3b: Regel-Stufe und genau eine Quelle, ohne Kindprozesse.

Betroffen: eskalation/gegencheck, modellkarte/build, model_registry,
pruefer_messung, bench/pruefreihe2/pruefgut_bau, bench/gobias/gobias_messung;
Abhaengigkeiten: graph_starter/holdout_probe, Referenzen und deren Tests.
Verify RED: Gegencheck sendet bisher ohne --effort None statt medium.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import eskalation
    import gegencheck
    import model_registry
    return eskalation, gegencheck, model_registry


@pytest.fixture(scope="session")
def skript_quellen():
    # V2: einmal parsen; nur Fundlisten behalten, nicht alle ASTs im Speicher.
    bau, mengen, hersteller, familien = [], [], [], []
    for path in (ROOT / "scripts").rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in ("hat_bau_freigabe", "_hat_bau_freigabe"):
                    bau.append((rel, node.name))
                if node.name == "hersteller":
                    hersteller.append(rel)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == "MODEL_FAMILIE":
                familien.append(rel)
            if isinstance(node, (ast.Set, ast.List, ast.Tuple)) and len(node.elts) == 2 and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
                if {e.value for e in node.elts} == {"bau", "bau-aufsicht"}:
                    mengen.append(rel)
    return bau, mengen, hersteller, familien


def test_denkstufe_folgt_der_regel(monkeypatch):
    es, _, mr = _module(monkeypatch)
    # Kein Katalog-/Karten-Lesen zur Stufenwahl; Hersteller-Auskunft bleibt echt.
    monkeypatch.setattr(mr, "katalog", lambda *a, **k: pytest.fail("Katalog gelesen"))
    for cli, model, wert in [
        ("claude", "opus", "medium"),
        ("opencode", "zai-coding-plan/glm-5.3", "high"),
        ("pi", "openai/gpt-6-luna", "medium"),
        ("pi", "deepseek/deepseek-v4-pro", "high"),
        ("pi", "opencode-go/deepseek-neu", "high"),
        ("pi", "openai/gpt-6.1-sol-fast", "low"),
        ("pi", "openai/solarium", "medium"),
        ("agy", "agy/gemini-4-neon-high", "high"),
        ("agy", "agy/gemini-4-neon-xhigh", None),
    ]:
        assert es.regel_denkstufe(cli, model) == wert
    with pytest.raises(ValueError, match="unbekannte CLI"):
        es.regel_denkstufe("unbekannt", "opus")
    monkeypatch.setattr(mr, "hersteller", lambda *a, **k: ("deepseek", "Beleg"))
    assert es.regel_denkstufe("pi", "opencode/tarnname") == "high"


def test_gegencheck_ohne_effort_sendet_regel_stufe(monkeypatch, tmp_path):
    _, gc, _ = _module(monkeypatch)
    # Echter Slot->Adapter->argv-Weg, lediglich Prozess-Grenze ersetzt.
    efforts = gc._effort_je_slot([("claude", "opus"), ("pi", "openai/gpt-6-luna")], None, {})
    assert efforts == ["medium", "medium"]
    gesehen = []
    def warte(argv, *a, **kw):
        gesehen.append(argv)
        return 0, '{"raw_output":"VERDIKT: GO","meta":{"returncode":0}}', ""
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    for (cli, model), effort in zip([("claude", "opus"), ("pi", "openai/gpt-6-luna")], efforts):
        gc.run_adapter(cli, model, tmp_path / "auftrag.md", 0, effort=effort)
    assert all(argv[argv.index("--effort") + 1] == "medium" for argv in gesehen)
    assert len(gesehen) == 2
    assert gc._effort_je_slot([("pi", "openai/gpt-6-luna")], "high", {}) == ["high"]
    assert gc._effort_je_slot([("pi", "openai/gpt-6-luna")], "high", {0: "low"}) == ["low"]
    # Ersatz erbt nur explizite Werte, sonst gilt seine eigene Regel (Sol low).
    from types import SimpleNamespace
    alt = {"cli": "claude", "model": "opus", "adapter_exit": 1,
           "raw_output": "", "returncode": 1, "error": "x", "strukturierter_fehler": True,
           "strukturierter_fehler_art": "provider",
           "strukturierter_fehler_text": "Your plan does not yet include access to this model"}
    ok = {"cli": "opencode", "model": "zai-coding-plan/glm-5.3", "adapter_exit": 0,
          "raw_output": "VERDIKT: GO", "returncode": 0, "error": "", "verdict": "GO"}
    for art, explicit, erwartet in [("audit", None, "low"), ("audit", "high", "high"), ("smoke", None, None)]:
        gesendet = []
        def runde(pair, stufen, nr, erste):
            gesendet.extend(stufen)
            return [dict(ok, cli=pair[0][0], model=pair[0][1])]
        findings, verworfen, historie = gc._ersatz_kette(
            "claude", [("claude", "opus"), (ok["cli"], ok["model"])], ["medium", "high"],
            [alt, ok], [{"cli": "pi", "model": "openai/gpt-6.1-sol", "familie": "openai", "konto": "openai"}],
            runde, SimpleNamespace(pruef_art=art, effort=explicit, effort_slot=None), melder=lambda _: None)
        assert gesendet == [erwartet]
        assert findings[0]["model"] == "openai/gpt-6.1-sol"
        assert len(verworfen) == len(historie) == 1


def test_eskalation_zaehlt_ab_regel_stufe(monkeypatch):
    es, _, _ = _module(monkeypatch)
    state = {"pruefen_report": {"pruef_art": "audit", "findings": [
        {"cli": "pi", "model": "openai/gpt-6-luna"},
        {"cli": "opencode", "model": "zai-coding-plan/glm-5.3"}]}}
    assert es._effort_fuer_alle_slots(state, 1, "hoch", es.DEFAULT_POLICY) == [(0, "high"), (1, "max")]
    policy = dict(es.DEFAULT_POLICY, effort_start={"pi": "low", "opencode": "low"})
    assert es._effort_fuer_alle_slots(state, 1, "hoch", policy) == [(0, "medium"), (1, "high")]


def test_eine_bau_freigabe_fuer_alle(monkeypatch, skript_quellen):
    _module(monkeypatch)
    import modellkarte as mk
    import build
    import eskalation as es
    for freigabe in (None, [], ["pruefung"], ["bau"], {"bau-aufsicht"}):
        erwartet = freigabe in (["bau"], {"bau-aufsicht"})
        assert mk.hat_bau_freigabe(freigabe) == erwartet
        assert build.hat_bau_freigabe(freigabe) == erwartet
        assert es.hat_bau_freigabe(freigabe) == erwartet
    definitionen, mengen, _, _ = skript_quellen
    assert definitionen == [("scripts/modellkarte.py", "hat_bau_freigabe")]
    assert mengen == ["scripts/modellkarte.py"]


def test_familie_ohne_auskunft_ist_unbekannt(monkeypatch, capsys, skript_quellen):
    _, gc, mr = _module(monkeypatch)
    def ausfall(*a, **k):
        raise RuntimeError("Auskunft ausgefallen")
    monkeypatch.setattr(mr, "hersteller", ausfall)
    for model in ("opus", "claude-opus-5-6", "openai/gpt-6.1-sol", "zai-coding-plan/glm-5.3"):
        assert gc.familie(model) is None
    assert "unbekannt" in capsys.readouterr().err
    ok, grund = gc.assert_pairing_fremd("claude", [("pi", "openai/gpt-6.1-sol"),
        ("opencode", "zai-coding-plan/glm-5.3")], karte_fn=lambda: {})
    assert ok is False and "KEINER bekannten Familie" in grund
    _, _, definitionen, familien = skript_quellen
    assert familien == [], "zweite Familientabelle: %s" % familien
    assert definitionen == ["scripts/model_registry.py"]
    # Kein textueller Hersteller-Rueckfall in familie().
    tree = ast.parse((ROOT / "scripts/gegencheck.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "familie")
    assert not any(isinstance(n, (ast.Dict, ast.List, ast.Tuple, ast.Set)) for n in ast.walk(fn) if n is not fn)


def test_gesperrte_claude_cli_meldet_keinen_katalog_ausfall(monkeypatch, tmp_path):
    _module(monkeypatch)
    # Conftest ersetzt die Kandidatenquelle; hier wird bewusst die echte Funktion geladen.
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("registry_5536", ROOT / "scripts/model_registry.py")
    echt = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, echt)
    spec.loader.exec_module(echt)
    monkeypatch.setattr(echt, "gesperrte_clis", lambda *a: {"claude": "bewusst gesperrt"})
    katalog_lesen = echt.katalog
    monkeypatch.setattr(echt, "katalog", lambda **kw: {})
    monkeypatch.setattr(echt, "bekannte_namen", lambda **kw: {"pi": ["openai/gpt-6.1-sol"]})
    meldungen = []
    assert echt.alle_kandidaten(melder=meldungen.append)
    assert not any("KATALOG-AUSFALL" in m and "Claude" in m for m in meldungen)
    # Auch ein echt fehlender Katalog meldet nur die betroffene Durchreicher-Auskunft.
    monkeypatch.setattr(echt, "katalog", katalog_lesen)
    monkeypatch.setattr(echt, "KATALOG_PFAD", str(tmp_path / "fehlt.json"))
    meldungen.clear()
    assert echt.alle_kandidaten(melder=meldungen.append)
    assert not any("KATALOG-AUSFALL" in m and "Claude" in m for m in meldungen)
    monkeypatch.setattr(echt, "bekannte_namen", lambda **kw: {})
    meldungen.clear()
    assert echt.alle_kandidaten(melder=meldungen.append) == []
    assert any("REGISTRY-AUSFALL" in m for m in meldungen)
