"""W-MW-3: eine Karte fuer Namen, Freigaben und feste Zwecke (ohne Anbieter-Aufruf)."""
import ast
import builtins
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KARTE = ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md"


def _laden(name, monkeypatch):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name.rsplit(".", 1)[-1] + ".py"))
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
    import scripts
    tabellen = _laden("scripts.modellkarte_tabellen", monkeypatch)
    monkeypatch.setattr(scripts, "modellkarte_tabellen", tabellen, raising=False)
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


@pytest.mark.parametrize("fehler", ["leer_a", "leer_b", "token", "basis", "keine_freigabe", "abgeschnitten", "beschriftung"])
def test_leere_oder_widerspruechliche_karte_schaltet_filter_nicht_aus(monkeypatch, tmp_path, fehler):
    # Fehler vorab: leere Ableitung liefert {} und schaltet den Familienfilter aus;
    # unbekannte Freigabe wird sogar als Erlaubnis gewertet (Verify RED).
    text = KARTE.read_text(encoding="utf-8")
    mr, mk = _welt(monkeypatch, tmp_path, text)
    zeilen = text.splitlines()
    if fehler in {"leer_a", "leer_b"}:
        start = next(i for i, z in enumerate(zeilen) if z.startswith(
            "| basismodell |" if fehler == "leer_a" else "| cli | model |"))
        ende = start + 2
        while ende < len(zeilen) and zeilen[ende].startswith("|"):
            ende += 1
        zeilen[start + 2:ende] = []
    elif fehler == "token":
        zeilen = [z.replace("| code-review |", "| unbekannt |") for z in zeilen]
    elif fehler == "basis":
        zeilen = [z.replace("| claude-opus-5-6 | Claude Opus 5.6 |", "| claude-opus-5-6 | Fehlt |") for z in zeilen]
    elif fehler == "keine_freigabe":
        in_a = False
        for i, z in enumerate(zeilen):
            if z.startswith("| basismodell |"):
                in_a = True
            elif in_a and not z.startswith("|"):
                in_a = False
            elif in_a and z.startswith("| "):
                zeilen[i] = z.rsplit("|", 2)[0] + "| — |"
    elif fehler == "abgeschnitten":
        i = next(i for i, z in enumerate(zeilen) if z.startswith("| Claude Opus 5.6 |"))
        zeilen[i] = "| Claude Opus 5.6 | anthropic |"
    else:
        zeilen = [z.replace("| freigabe |", "| freigaben |") for z in zeilen]
    (tmp_path / "karte.md").write_text("\n".join(zeilen), encoding="utf-8")
    for lesen in (mr._kartenlisten, mk.kategorie_quelle,
                  lambda: _laden("model_registry", monkeypatch)):
        with pytest.raises(mk.ModellkarteError) as exc:
            lesen()
        assert KARTE.name in str(exc.value)
        assert len(str(exc.value).split(":", 1)[-1].strip()) > 10
    # Selbst bei einer kaputten Karte muss der Waechter laden und berichten.
    monkeypatch.delitem(sys.modules, "model_registry", raising=False)
    monkeypatch.delitem(sys.modules, "modellkarte", raising=False)
    mw = _laden("modellkarte_waechter", monkeypatch)
    erg = mw.pruefe()
    assert not erg["gelistet_ok"] and not erg["live_ok"]
    report = mw.render_report(erg)
    assert KARTE.name in report and "ausgefallen" in report
    assert not erg["tot"] and not erg["uneingeordnet"]
    # Nur die ausdrueckliche Prozess-Setzung darf die Reissleine betaetigen.
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {})
    assert mr._familie_erlaubt("claude-erfunden", "anthropic")


def test_registry_als_paket_importierbar(monkeypatch):
    # Unterprozess zwingend: conftest verdeckt den fehlenden scripts-Suchpfad.
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    code = '''
import sys
from pathlib import Path
root = Path.cwd()
assert str(root / "scripts") not in sys.path
from scripts import model_registry, langfuse_modelle
from scripts import modellkarte_tabellen as paket
import modellkarte
assert paket.ModellkarteError is modellkarte.ModellkarteError
assert paket.ModellkarteError is model_registry._kartentabellen.ModellkarteError
assert langfuse_modelle._register_modelle()
'''
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    # 60 s: grosszuegiger Haenger-Schutz des reinen Importtests, keine Betriebsgrenze.
    assert p.returncode == 0, p.stderr


def test_waechter_prueft_claude_gegen_katalog(monkeypatch, tmp_path):
    # Naechster: test_toter_zugang_erkannt injiziert die Live-Liste; nur hier
    # muss der echte Default-Leser den unabhaengigen Katalog verwenden.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    mw = _laden("modellkarte_waechter", monkeypatch)
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {"claude-nur-katalog": {}}}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "_cli_namen", lambda: ("claude",))
    monkeypatch.setattr(mr, "cache_leeren", lambda: None)
    erg = mw.pruefe(kategorie_fn=lambda: {("claude", "claude-nur-karte"): {}})
    assert erg["tot"] == [("claude", "claude-nur-karte")]
    assert erg["uneingeordnet"] == [("claude", "claude-nur-katalog")]
    assert not erg["fehler"]
    pfad.write_text("{}", encoding="utf-8")
    erg = mw.pruefe(kategorie_fn=lambda: {("claude", "claude-nur-karte"): {}})
    assert not erg["live_ok"]
    assert not erg["tot"] and not erg["uneingeordnet"]
    assert "Claude" in mw.render_report(erg) and "nicht pruefbar" in mw.render_report(erg)


def test_ausdruecklicher_claude_name_aus_katalog_bleibt_erlaubt(monkeypatch, tmp_path):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {"claude-fable-5-2": {}}}}), encoding="utf-8")
    assert mr.pruefe_modellname("claude", "claude-fable-5-2", katalog_pfad=str(pfad))[0]
    assert "claude-fable-5-2" not in mr.claude_modelle()[0]
    kandidaten = mr.alle_kandidaten(runner=lambda: "", katalog_pfad=str(pfad), melder=lambda _: None)
    assert "claude-fable-5-2" not in {k["model"] for k in kandidaten}
    ok, meldung = mr.pruefe_modellname("claude", "claude-tippfehler", katalog_pfad=str(pfad))
    assert not ok and KARTE.name in meldung
    pfad.write_text("{}", encoding="utf-8")
    meldungen = []
    ok, meldung = mr.pruefe_modellname("claude", "claude-tippfehler", katalog_pfad=str(pfad), melder=meldungen.append)
    assert ok and "NICHT geprueft" in meldung
    assert any("KATALOG-AUSFALL" in m for m in meldungen)


@pytest.mark.parametrize("inhalt", ["{}", "[]", "null", '"text"'])
def test_leerer_katalog_wird_laut_gemeldet(monkeypatch, tmp_path, inhalt):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = tmp_path / "katalog.json"
    pfad.write_text(inhalt, encoding="utf-8")
    meldungen = []
    assert mr.katalog(str(pfad), meldungen.append) is None
    assert len(meldungen) == 1 and "KATALOG-AUSFALL" in meldungen[0]
    assert "leer oder kein Objekt" in meldungen[0]


def test_fehlender_preis_sperrt_andere_modelle_nicht(monkeypatch, tmp_path, capsys):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    lm = _laden("langfuse_modelle", monkeypatch)
    monkeypatch.setattr(lm, "model_registry", mr)
    altpreise = {n: json.dumps(v, sort_keys=True) for n, v in lm.MODELLE.items()}
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {"anthropic": {"claude-sonnet-5-6", "claude-ohne-preis"}})
    assert lm._register_modelle() == ["claude-sonnet-5-6"]
    err = capsys.readouterr().err
    assert "HINWEIS" in err and "claude-ohne-preis" in err and "Preis" in err
    assert {n: json.dumps(v, sort_keys=True) for n, v in lm.MODELLE.items()} == altpreise
    monkeypatch.setattr(lm, "_umgebung", lambda: {})
    monkeypatch.setattr(lm, "_kopf", lambda: None)
    monkeypatch.setattr(lm, "_alle_definitionen", lambda _: [])
    assert lm.main(["pruefen"]) == 1  # fehlende Definition, NICHT globaler Exit 3
    assert "claude-sonnet-5-6" in capsys.readouterr().out
