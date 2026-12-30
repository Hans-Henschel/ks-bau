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

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet selbst keine Kindprozesse; nutzt nur Lade-Helfer aus test_modellkarte_quelle_5536.py, deren Datei welche startet",
    zustaendig="#5536",
)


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
    # #5536 Audit: normale Hersteller-Auskunft darf den Katalog nutzen.
    monkeypatch.setattr(mr, "katalog", lambda *a, **k: {})
    for cli, model, wert in [
        ("claude", "opus", "medium"),
        ("opencode", "zai-coding-plan/glm-5.3", "high"),
        ("pi", "openai/gpt-6-luna", "medium"),
        ("pi", "deepseek/deepseek-v4-pro", "high"),
        ("pi", "opencode-go/deepseek-neu", "high"),
        ("pi", "openai/gpt-6.1-sol-fast", "low"),
        ("pi", "openai/solarium", "medium"),
        # #5536 Audit: alle Neon-Namen starten tatsaechlich medium.
        ("agy", "agy/gemini-4-neon-high", "medium"),
        ("agy", "agy/gemini-4-neon-xhigh", "medium"),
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


def test_karteneintrag_belegt_hersteller_hinter_durchreicher(monkeypatch, tmp_path):
    # Fehler vorab / Verify RED: Kartenname ohne Katalog verliert seine Familie.
    from test_modellkarte_quelle_5536 import KARTE, _welt
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    model = "opencode-go/kartentest-5536"
    text = text.replace(a, a + "\n" + a.replace("Claude Sonnet 5.6", "Kartentest 5536"))
    text = text.replace(b, b + "\n" + b.replace("| claude | claude-sonnet-5-6 |", "| opencode | " + model + " |").replace("Claude Sonnet 5.6", "Kartentest 5536"))
    mr, _ = _welt(monkeypatch, tmp_path, text)
    # V4: separate Konto-Politik ausnehmen; Hersteller- und Kartenfilter bleiben echt.
    monkeypatch.setattr(mr, "KONTO_ALLOWLIST", {})
    gelesen = []
    lese = mr._kartentabellen.lese_zeilen
    def lesen():
        gelesen.append(True)
        return lese()
    monkeypatch.setattr(mr._kartentabellen, "lese_zeilen", lesen)
    kandidaten = mr.alle_kandidaten(runner=lambda: model, katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)
    kandidat = next((k for k in kandidaten if k["model"] == model), None)
    assert kandidat is not None, "Kartenmodell fehlt trotz antwortender Zugangsliste"
    assert kandidat["hersteller"] == "anthropic"
    assert "Tabelle" in kandidat["quelle"]
    assert mr.hersteller(model, katalog_daten=None)[0] == "anthropic"
    assert len(gelesen) == 1
    monkeypatch.setitem(mr.HERSTELLER_NICHT_OFFENGELEGT, model, "nicht offengelegt")
    assert mr.hersteller(model, katalog_daten=None) == (None, "nicht offengelegt")
    monkeypatch.delitem(mr.HERSTELLER_NICHT_OFFENGELEGT, model)
    def kaputt():
        raise mr._kartentabellen.ModellkarteError("Karte unlesbar")
    monkeypatch.setattr(mr, "_kartenbestand", kaputt)
    fam, grund = mr.hersteller(model, katalog_daten={"opencode-go": {"models": {"kartentest-5536": {"family": "gpt"}}}})
    assert fam is None and "Karte unlesbar" in grund


def test_karten_hersteller_unabhaengig_von_gross_und_klein(monkeypatch, tmp_path):
    # Runde 6: Gross/Klein gilt nur fuer Abrufnamen; Hersteller bleiben kanonisch klein.
    # Fehler vorab / Verify RED: _teile() normalisiert den Abrufnamen, aber
    # _kartenlisten() legt Grossbuchstaben ab; ohne Katalog fehlt die Familie.
    # Naechster Test: test_karteneintrag_belegt_hersteller_hinter_durchreicher
    # verwendet nur Kleinbuchstaben und faengt diesen Schluessel-Fehler nicht.
    from test_modellkarte_quelle_5536 import KARTE, _welt
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    model = "opencode-go/Test/Neu-5536"
    text = text.replace(a, a + "\n" + a.replace("Claude Sonnet 5.6", "Kartentest 5536"))
    text = text.replace(b, b + "\n" + b.replace("| claude | claude-sonnet-5-6 |", "| opencode | " + model + " |").replace("Claude Sonnet 5.6", "Kartentest 5536"))
    mr, _ = _welt(monkeypatch, tmp_path, text)
    for name in (model, model.lower(), model.upper()):
        familie, quelle = mr.hersteller(name, katalog_daten=None)
        assert familie == "anthropic", quelle
        assert "Tabelle B" in quelle and "Tabelle A" in quelle
    assert model in (tmp_path / "karte.md").read_text(encoding="utf-8")


def test_unbelegter_karten_hersteller_ist_keine_familie(monkeypatch, tmp_path):
    # Fehler vorab / Verify RED: '?' wird als fremde Familie zugelassen.
    # Naechster Test test_karten_hersteller_unabhaengig_von_gross_und_klein
    # prueft den Abrufnamen, nicht Platzhalter oder die Hersteller-Zelle.
    from test_modellkarte_quelle_5536 import KARTE, _welt, _laden
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    model = "opencode-go/unbelegt-5536"
    # Runde 6: Freigaben mit ungueltigem Hersteller scheitern jetzt am Kartenvertrag
    # (test_karte_verlangt_echten_hersteller_bei_freigabe), nicht erst an hersteller().
    for wert in ("?", "—", "", "Unknown Vendor", "UnknownVendor", "Anthropic", "neues-haus"):
        karte = text.replace(a, a + "\n" + a.replace("Claude Sonnet 5.6", "Unbelegt 5536").replace("| anthropic |", "| " + wert + " |"))
        karte = karte.replace(b, b + "\n" + b.replace("| claude | claude-sonnet-5-6 |", "| opencode | " + model + " |").replace("Claude Sonnet 5.6", "Unbelegt 5536"))
        with monkeypatch.context() as mp:
            mr, _ = _welt(mp, tmp_path, karte)
            gc = _laden("gegencheck", mp)
            mp.setattr(mr, "katalog", lambda **kw: {})
            if wert != "neues-haus":
                with pytest.raises(mr._kartentabellen.ModellkarteError):
                    mr.alle_kandidaten(runner=lambda: model, katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)
                fam, grund = mr.hersteller(model, katalog_daten={})
                assert fam is None and grund
                ok, grund = gc.assert_pairing_fremd("claude", [("opencode", model), ("pi", "openai/gpt-6.1-sol")], karte_fn=lambda: {})
                assert not ok and "KEINER bekannten Familie" in grund
            else:
                # Ein echtes neues Haus braucht keine zweite Hersteller-Liste.
                fam, grund = mr.hersteller(model, katalog_daten={})
                assert fam == wert, grund


def test_karte_verlangt_echten_hersteller_bei_freigabe(monkeypatch, tmp_path):
    # Verify RED: bisher akzeptiert der Kartenleser unknown, Anthropic und ?
    # trotz Freigabe und Abrufname; die Wahl bricht nicht am Datenvertrag ab.
    # Naechster Test test_unbelegter_karten_hersteller_ist_keine_familie
    # pruefte die spaetere Hersteller-Auskunft, nicht die Pflicht im Kartenleser.
    from test_modellkarte_quelle_5536 import KARTE, _welt
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    for wert in ("unknown", "Anthropic", "?"):
        karte = text.replace(a, a.replace("| anthropic |", "| " + wert + " |"))
        with monkeypatch.context() as mp:
            mr, mk = _welt(mp, tmp_path, karte)
            with pytest.raises(mr._kartentabellen.ModellkarteError) as fehler:
                mr.alle_kandidaten(runner=lambda: "openai/gpt-6.1-sol", katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)
            assert "Claude Sonnet 5.6" in str(fehler.value)
            assert repr(wert) in str(fehler.value)
            assert "[a-z][a-z0-9-]*" in str(fehler.value)
            with pytest.raises(mr._kartentabellen.ModellkarteError):
                mk.kategorie_quelle()
    # Wie Jev: routing ohne B-Zeile bleibt lesbar, auch mit TypeSafe AI.
    jev = next(z for z in text.splitlines() if z.startswith("| Jev |"))
    assert "TypeSafe AI" in jev and "routing" in jev
    with monkeypatch.context() as mp:
        mr, mk = _welt(mp, tmp_path, text)
        assert mk.kategorie_quelle()
        zeilen = mr._kartentabellen.lese_zeilen()
        a, b = mr._kartentabellen.pruefe_tabellen(zeilen)
        assert not any(s["basismodell"] == "Jev" for s in b)
        b_zeile = next(z for z in zeilen if z.startswith("| claude | claude-sonnet-5-6 |"))
    jev_b = "| pi | opencode-go/jev-test-5536 | Jev | Test | — | — | — |"
    with monkeypatch.context() as mp:
        mr, mk = _welt(mp, tmp_path, text.replace(b_zeile, b_zeile + "\n" + jev_b))
        with pytest.raises(mr._kartentabellen.ModellkarteError, match="Jev.*TypeSafe AI"):
            mk.kategorie_quelle()


def test_platzhalter_ist_nie_zweite_familie(monkeypatch, tmp_path):
    # Verify RED: unknown bestaetigt sich bisher selbst als zweite Familie.
    # Naechster Test test_unbelegter_karten_hersteller_ist_keine_familie
    # hatte keine kleingeschriebenen Platzhalter ohne Freigabe.
    from test_modellkarte_quelle_5536 import KARTE, _welt, _laden
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    model = "opencode-go/platzhalter-5536"
    for wert in ("unknown", "unbekannt", "unbelegt", "tbd", "offen", "none", "null", "na", "n-a", "stealth", "test", "?", "—", "Anthropic", "UnknownVendor"):
        zellen = a.split("|")
        zellen[1], zellen[2], zellen[-2] = " Platzhalter 5536 ", " " + wert + " ", " — "
        neu_a = "|".join(zellen)
        neu_b = b.replace("| claude | claude-sonnet-5-6 |", "| opencode | " + model + " |").replace("Claude Sonnet 5.6", "Platzhalter 5536")
        with monkeypatch.context() as mp:
            mr, mk = _welt(mp, tmp_path, text.replace(a, a + "\n" + neu_a).replace(b, b + "\n" + neu_b))
            gc = _laden("gegencheck", mp)
            karte = mk.kategorie_quelle()
            assert not karte[("opencode", model)]["freigabe"]
            fam, grund = mr.hersteller(model, katalog_daten={})
            assert fam is None and "nicht belegt" in grund, (wert, fam, grund)
            ok, grund = gc.assert_pairing_fremd("claude", [("opencode", model), ("pi", "openai/gpt-6.1-sol")], karte_fn=mk.kategorie_quelle)
            assert not ok and "KEINER bekannten Familie" in grund


def test_widerspruechlicher_karten_hersteller_ist_unbelegt(monkeypatch, tmp_path):
    # Fehler vorab: letzter Hersteller gewinnt bei gleichem Namen zweier CLIs.
    # Naechster Test test_karteneintrag_belegt_hersteller_hinter_durchreicher
    # hat nur eine Zuordnung und kann den Widerspruch nicht erkennen.
    from test_modellkarte_quelle_5536 import KARTE, _welt
    text = KARTE.read_text(encoding="utf-8")
    a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    model = "opencode-go/widerspruch-5536"
    aa = a.replace("Claude Sonnet 5.6", "Widerspruch A")
    ab = a.replace("Claude Sonnet 5.6", "Widerspruch B").replace("| anthropic |", "| deepseek |")
    ba = b.replace("| claude | claude-sonnet-5-6 |", "| opencode | " + model + " |").replace("Claude Sonnet 5.6", "Widerspruch A")
    bb = b.replace("| claude | claude-sonnet-5-6 |", "| pi | " + model + " |").replace("Claude Sonnet 5.6", "Widerspruch B")
    for zeilen in ((ba, bb), (bb, ba)):
        with monkeypatch.context() as mp:
            mr, _ = _welt(mp, tmp_path, text.replace(a, a + "\n" + aa + "\n" + ab).replace(b, b + "\n" + "\n".join(zeilen)))
            fam, grund = mr.hersteller(model, katalog_daten={})
            assert fam is None
            assert "anthropic" in grund and "deepseek" in grund
            assert mr.hersteller("claude-sonnet-5-6", katalog_daten={})[0] == "anthropic"


def test_direkte_stufen_aufrufe_folgen_der_regel(monkeypatch, capsys):
    # Fehler vorab: direkte Aufrufe behandeln Standard-Leitern als Policy;
    # Neon-high kollidiert mit medium, effort_start null wirft AttributeError.
    # Naechste Tests test_fehlende_deepseek_stufe_bricht_ohne_policy_ab und
    # test_neon_stufe_folgt_dem_startnamen fahren diese direkten Wege nicht.
    es, _, mr = _module(monkeypatch)
    import pruefer_messung as pm
    monkeypatch.setattr(mr, "katalog", lambda **kw: {})
    assert es.effort_wert("opencode", 0, "hoch", model="zai-coding-plan/glm-5.3") == "high"
    assert capsys.readouterr().err == ""
    original = es.EFFORT_LEITER["pi"]
    for model, fehlt in (("deepseek/deepseek-v4-pro", "high"), ("openai/gpt-6.1-sol", "low")):
        monkeypatch.setitem(es.EFFORT_LEITER, "pi", tuple(s for s in original if s != fehlt))
        with pytest.raises(ValueError, match="Leiter"):
            es.effort_wert("pi", 0, "hoch", model=model)
    monkeypatch.setitem(es.EFFORT_LEITER, "pi", original)
    state = {"pruefen_report": {"pruef_art": "audit", "findings": [{"cli": "pi", "model": "openai/gpt-6-luna"}]}}
    assert es._effort_fuer_alle_slots(state, 1, "hoch", dict(es.DEFAULT_POLICY, effort_start=None)) == [(0, "high")]
    assert pm.denkstufe("agy:agy/gemini-4-neon-high") == "medium"
    with pytest.raises(pm.gm.Pr2Abbruch, match="[Ww]iderspruch|[Ss]tufe|[Ee]ffort"):
        pm.denkstufe("agy:agy/gemini-4-neon-high", "medium")


def test_smoke_reicht_ausdrueckliche_stufe_weiter(monkeypatch, tmp_path):
    # Fehler vorab: Smoke verwirft explizite Stufen (auch beim Ersatz).
    from types import SimpleNamespace
    _, gc, _ = _module(monkeypatch)
    pair = [("claude", "opus"), ("pi", "openai/gpt-6.1-sol")]
    assert gc._effort_je_slot(pair, "max", {1: "low"}, regel_default=False) == ["max", "low"]
    assert gc._effort_je_slot(pair, None, {}, regel_default=False) == [None, None]
    with pytest.raises(ValueError):
        gc._effort_je_slot(pair, "quatsch", {}, regel_default=False)
    with pytest.raises(ValueError, match="existiert nicht"):
        gc._effort_je_slot(pair, None, {7: "low"}, regel_default=False)
    alt = {"cli": "claude", "model": "opus", "adapter_exit": 1,
           "raw_output": "", "returncode": 1, "error": "x", "strukturierter_fehler": True,
           "strukturierter_fehler_art": "provider",
           "strukturierter_fehler_text": "Your plan does not yet include access to this model"}
    ok = {"cli": "pi", "model": "openai/gpt-6.1-sol", "adapter_exit": 0,
          "raw_output": "VERDIKT: GO", "returncode": 0, "error": "", "verdict": "GO"}
    gesehen = []
    def runde(pair, stufen, nr, erste):
        gesehen.extend(stufen)
        return [dict(ok, cli=pair[0][0], model=pair[0][1])]
    gc._ersatz_kette("claude", pair, ["max", "low"], [alt, ok],
        [{"cli": "opencode", "model": "zai-coding-plan/glm-5.3", "familie": "zai", "konto": "zai-coding-plan"}],
        runde, SimpleNamespace(pruef_art="smoke", effort="max", effort_slot=["0=low"]), melder=lambda _: None)
    assert gesehen == ["low"]
    argv_gesehen = []
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", lambda argv, *a, **k: (argv_gesehen.append(argv) or (0, '{"raw_output":"GO","meta":{"returncode":0}}', "")))
    gc.run_adapter("opencode", "zai-coding-plan/glm-5.3", tmp_path / "auftrag.md", 0, effort=gesehen[0])
    assert argv_gesehen[0][argv_gesehen[0].index("--effort") + 1] == "low"


def test_neon_stufe_folgt_dem_startnamen(monkeypatch):
    # Fehler vorab: gebuchte high/xhigh-Stufe widerspricht gestartetem medium.
    es, _, mr = _module(monkeypatch)
    for suffix in ("low", "medium", "high", "xhigh"):
        name = "agy/gemini-4-neon-" + suffix
        assert mr.startname(name).endswith("-medium")
        assert es.regel_denkstufe("agy", name) == "medium"
    # Hersteller kann nur im Katalog stehen; der Name verraet ihn nicht.
    monkeypatch.setattr(mr, "katalog", lambda **kw: {"opencode-go": {"models": {"tarnname": {"family": "deepseek"}}}})
    assert es.regel_denkstufe("pi", "opencode-go/tarnname") == "high"


def test_fehlende_deepseek_stufe_bricht_ohne_policy_ab(monkeypatch, capsys):
    # Fehler vorab: fehlendes high/low wird ohne Policy ersetzt statt abgebrochen,
    # auch im Slot-Weg, der die Standard-Leiter als explizite Policy weitergibt.
    es, _, mr = _module(monkeypatch)
    monkeypatch.setattr(mr, "katalog", lambda *a, **k: {})
    original = es.EFFORT_LEITER["pi"]
    for model, fehlt, ersatz in [
        ("deepseek/deepseek-v4-pro", "high", "xhigh"),
        ("openai/gpt-6.1-sol", "low", "medium"),
    ]:
        leiter = tuple(s for s in original if s != fehlt)
        monkeypatch.setitem(es.EFFORT_LEITER, "pi", leiter)
        with pytest.raises(ValueError, match="Leiter"):
            es.regel_denkstufe("pi", model)
        state = {"pruefen_report": {"pruef_art": "audit", "findings": [
            {"cli": "pi", "model": model},
            {"cli": "opencode", "model": "zai-coding-plan/glm-5.3"}]}}
        # Auch eine wertgleiche Kopie ist keine abweichende Policy-Leiter.
        policy = dict(es.DEFAULT_POLICY, effort_leiter=dict(es.EFFORT_LEITER))
        with pytest.raises(ValueError, match="Leiter"):
            es._effort_fuer_alle_slots(state, 1, "hoch", policy)
        assert capsys.readouterr().err == ""
        assert es.regel_denkstufe("pi", model, leiter=leiter) == ersatz
        assert "verwende " + ersatz in capsys.readouterr().err
    monkeypatch.setitem(es.EFFORT_LEITER, "pi", tuple(s for s in original if s != "medium"))
    assert es.regel_denkstufe("pi", "openai/gpt-6-luna") == "high"
    assert capsys.readouterr().err == ""


def test_policy_leiter_ohne_regel_stufe_bricht_nicht(monkeypatch, capsys):
    # Fehler vorab: Regel-Start high liegt nicht in Policy minimal/low.
    es, _, _ = _module(monkeypatch)
    state = {"pruefen_report": {"pruef_art": "audit", "findings": [
        {"cli": "pi", "model": "openai/gpt-6.1-sol"},
        {"cli": "opencode", "model": "zai-coding-plan/glm-5.3"}]}}
    leitern = dict(es.EFFORT_LEITER, opencode=("minimal", "low"))
    policy = dict(es.DEFAULT_POLICY, effort_leiter=leitern)
    assert es._effort_fuer_alle_slots(state, 1, "runter", policy) == [(0, "minimal"), (1, "minimal")]
    assert "low" in capsys.readouterr().err
    assert es.regel_denkstufe("pi", "openai/gpt-6.1-sol", leiter=("medium", "high")) == "medium"


def test_prueferwechsel_verwirft_alte_denkstufe(monkeypatch):
    # Fehler vorab: Slot 1 schleppt max zum neuen agy-Modell mit.
    es, _, _ = _module(monkeypatch)
    import graph_prototype_w_graph2 as gp
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a: None)
    monkeypatch.setattr(gp, "_check_test_gate", lambda *a: (True, "Test"))
    monkeypatch.setattr(es, "lade_policy", lambda: es.DEFAULT_POLICY)
    ent = es._ent(fingerprint="test", situation=es.Situation.PRUEF_INFRA_TIMEOUT, ziel="pruefen", achse="modell", slot="pruefer", neue_stufe=2,
        grund="Testwechsel", pruefer_override=[(1, "agy", "agy/gemini-4-neon-medium")])
    monkeypatch.setattr(es, "entscheide", lambda *a: ent)
    state = {"welle_id": "5536", "eskalation_aktiv": True,
        "effort_override": [(0, "high"), (1, "max")],
        "pruefer_override": [(0, "pi", "openai/gpt-6.1-sol"), (1, "opencode", "zai-coding-plan/glm-5.3")]}
    updates = gp.eskalation_node(state)
    assert updates["effort_override"] == [(0, "high")]
    assert updates["pruefer_override"][0] == state["pruefer_override"][0]
