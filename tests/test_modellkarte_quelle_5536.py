"""W-MW-3: eine Karte fuer Namen, Freigaben und feste Zwecke (ohne Anbieter-Aufruf)."""
import ast
import builtins
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KARTE = ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md"


def _laden(name, monkeypatch):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, modul)
    spec.loader.exec_module(modul)
    return modul


def _welt(monkeypatch, tmp_path, text):
    """Frische Module statt reload: bestehende Klassen anderer Tests bleiben gleich."""
    kopie = tmp_path / "karte.md"
    kopie.write_text(text, encoding="utf-8")
    original_open = builtins.open

    def karten_open(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).resolve() == KARTE.resolve():
            file = kopie
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", karten_open)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    # Auch ein bereits importierter reiner Leser darf keine alte Karte behalten.
    monkeypatch.delitem(sys.modules, "modellkarte_tabellen", raising=False)
    mr = _laden("model_registry", monkeypatch)
    mk = _laden("modellkarte", monkeypatch)
    monkeypatch.setattr(mr, "gesperrte_clis", lambda melder=None: {})
    return mr, mk


def test_neues_modell_braucht_nur_die_karte(monkeypatch, tmp_path):
    # Verify RED: bisher ignoriert die Registry neue Karteneintraege vollstaendig.
    text = KARTE.read_text(encoding="utf-8")
    a = "| Claude Sonnet 5.6 |"
    zeile = next(z for z in text.splitlines() if z.startswith(a))
    neu = zeile.replace("Claude Sonnet 5.6", "Claude Test 5536").replace("claude-sonnet-5-6", "claude-test-5536")
    text = text.replace(zeile, zeile + "\n" + neu)
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    text = text.replace(b, b + "\n" + b.replace("claude-sonnet-5-6", "claude-test-5536").replace("Claude Sonnet 5.6", "Claude Test 5536"))
    mr, mk = _welt(monkeypatch, tmp_path, text)
    kandidaten = mr.alle_kandidaten(runner=lambda: "", katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)
    assert any(k["cli"] == "claude" and k["model"] == "claude-test-5536" for k in kandidaten)
    assert mk.bau_freigegeben("claude", "claude-test-5536")
    assert mr.pruefe_modellname("claude", "claude-test-5536")[0]


def test_claude_modelle_waehlbar_ohne_katalog(monkeypatch, tmp_path):
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    fehlt = str(tmp_path / "fehlt.json")
    namen, quelle = mr.claude_modelle(pfad=fehlt, cache=False)
    erwartet = {m for cli, m in mk.kategorie_quelle() if cli == "claude"} | set(mr.CLAUDE_ALIASE)
    assert set(namen) == erwartet
    assert quelle == "modellkarte"
    kandidaten = mr.alle_kandidaten(runner=lambda: "", katalog_pfad=fehlt, melder=lambda _: None)
    assert {k["model"] for k in kandidaten if k["cli"] == "claude"} == {"claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
    for name in erwartet:
        assert mr.pruefe_modellname("claude", name, katalog_pfad=fehlt)[0]


def test_unlesbare_karte_bricht_laut_ab(monkeypatch):
    original_open = builtins.open

    def unlesbar(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).resolve() == KARTE.resolve():
            raise PermissionError("Karte absichtlich unlesbar #5536")
        return original_open(file, *args, **kwargs)

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.setattr(builtins, "open", unlesbar)
    monkeypatch.delitem(sys.modules, "modellkarte_tabellen", raising=False)
    with pytest.raises((OSError, RuntimeError), match="Karte.*unlesbar"):
        _laden("model_registry", monkeypatch)


def _konstanten(datei):
    baum = ast.parse((ROOT / "scripts" / datei).read_text(encoding="utf-8"))
    return {n.targets[0].id: ast.literal_eval(n.value) for n in baum.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in {"REVIEW_MODELL", "MODELL", "STANDARD_MODELL", "OPENCODE_VORGABE_MODELL", "PRAXIS_PI_PRUEFER", "ROUTERS", "SUBS"}}


def test_feste_einzweck_modelle_stehen_in_der_karte(monkeypatch, tmp_path):
    _, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    erwartet = []
    for datei, name, cli in [
        ("audit_code_review.py", "REVIEW_MODELL", "claude"),
        ("cockpit_kurz.py", "MODELL", "claude"),
        ("langstack_bau.py", "STANDARD_MODELL", None),
        ("langstack_probe.py", "STANDARD_MODELL", None),
        ("orca_ticket.py", "OPENCODE_VORGABE_MODELL", "opencode"),
        ("praxis_lauf.py", "PRAXIS_PI_PRUEFER", None),
    ]:
        model = _konstanten(datei)[name]
        if cli is None:
            cli, model = model.split(":", 1)
        erwartet.append((f"scripts/{datei}:{name}", cli, model))
    # Pong liegt in einem echten argv, nicht in einer Modulkonstante.
    baum = ast.parse((ROOT / "scripts/praxis_lauf.py").read_text(encoding="utf-8"))
    pong = [n for n in ast.walk(baum) if isinstance(n, ast.List) and any(isinstance(v, ast.Constant) and v.value == "--model" for v in n.elts)]
    assert len(pong) == 1
    werte = [v.value if isinstance(v, ast.Constant) else None for v in pong[0].elts]
    erwartet.append(("scripts/praxis_lauf.py:cli_pong", werte[werte.index("--cli") + 1], werte[werte.index("--model") + 1]))
    for name in ("ROUTERS", "SUBS"):
        for kuerzel, cli, model, _ in _konstanten("abnahme_router_matrix.py")[name]:
            erwartet.append((f"scripts/abnahme_router_matrix.py:{name}/{kuerzel}", cli, model))
    saetze = mk.einzweck_modelle()
    assert all(s["zweck"] for s in saetze)
    assert {(s["fundstelle"], s["cli"], s["model"]) for s in saetze} == set(erwartet)
    assert len(saetze) == len(erwartet)


def test_klein_kennzeichen_gleicht_waechter(monkeypatch, tmp_path):
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("waechter_5536", ROOT / "scripts/hooks/helferstart_erinnerung.py")
    waechter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(waechter)
    for cli, model in mk.kategorie_quelle():
        assert mk.klein(cli, model) == waechter.ist_kleinliste(model), (cli, model)
    # Vorherige kuratierte Menge: kein Modell darf beim Ableiten hinzukommen/fehlen.
    assert mr.FAMILIEN_ALLOWLIST == {
        "anthropic": {"claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"},
        "openai": {"gpt-6.1-sol", "gpt-6-luna", "gpt-6.1-terra"},
        "google": {"gemini-4-neon"}, "deepseek": {"deepseek-v4.1-flash"},
        "zai": {"glm-5.3-flash"}, "alibaba": {"qwen3.8-flash"},
    }
