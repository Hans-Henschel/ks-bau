"""Review: Hilfe ohne Lauf, Positions-Form und echter Einzellauf mit Fake-Modell."""
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def review(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from bench.gobias import gobias_messung as gm
    # Modellgrenze ist offline; das echte Repo darf nicht vom Temp-Laufwerk abhängen.
    laufwerk = "Z" if tmp_path.drive[:1].upper() != "Z" else "Y"
    monkeypatch.setattr(gm, "_REPO", Path(laufwerk + ":/fixture-repo"))
    return importlib.import_module("bench.review.review_bench2")


def test_hilfe_keine_datei_kein_prozess(review, monkeypatch, tmp_path):
    import subprocess
    monkeypatch.setattr(review, "HERE", str(tmp_path))
    def verboten(*a, **k):
        pytest.fail("Hilfe startete einen Prozess")
    monkeypatch.setattr(subprocess, "Popen", verboten)
    with pytest.raises(SystemExit) as exc:
        review.main(["--help"])
    assert exc.value.code == 0
    assert not list(tmp_path.iterdir())


def test_alte_positionsform(review, monkeypatch, tmp_path):
    monkeypatch.setattr(review, "HERE", str(tmp_path))
    monkeypatch.setattr(review, "FULL", [("opencode", "fixture", "fixture", "arg")])
    monkeypatch.setattr(review, "programm", lambda cli: "fixture-programm")
    aufrufe = []
    def laufen(argv, feed):
        aufrufe.append((argv, feed))
        return 0, '[]', 0.0
    monkeypatch.setattr(review, "run", laufen)
    assert review.main(["full", "3"]) == 0
    assert len(aufrufe) == 6  # Historisch: zwei Stufen mal drei Laeufe.
    assert (tmp_path / "review2_full.tsv").is_file()


@pytest.mark.parametrize("argumente, wiederholungen", [
    ([], 1),
    (["pilot"], 1),
    (["full"], 3),
    (["pilot", "--wiederholungen", "2"], 2),
    (["full", "2", "--wiederholungen", "4"], 2),
])
def test_positionsform_wiederholungen(review, monkeypatch, tmp_path, argumente, wiederholungen):
    monkeypatch.setattr(review, "HERE", str(tmp_path))
    monkeypatch.setattr(review, "FULL", [("claude", "haiku-4-5", "fixture", "stdin")])
    monkeypatch.setattr(review, "programm", lambda cli: "fixture-programm")
    aufrufe = []

    def laufen(argv, feed):
        aufrufe.append((argv, feed))
        return 0, '[]', 0.0

    monkeypatch.setattr(review, "run", laufen)
    assert review.main(argumente) == 0
    assert len(aufrufe) == 2 * wiederholungen  # Zwei echte Stufen, keine Subprozesse.


@pytest.mark.parametrize("vergleich", ["pilot", "full"])
def test_echte_vergleichsliste_ohne_direktkonten(review, monkeypatch, tmp_path, vergleich):
    import model_registry
    monkeypatch.setattr(review, "HERE", str(tmp_path))
    monkeypatch.setattr(review, "programm", lambda cli: "fixture-programm")
    aufrufe = []

    def laufen(argv, feed):
        aufrufe.append(argv)
        if "-m" in argv:
            name = argv[argv.index("-m") + 1]
            assert model_registry.konto(name) not in model_registry.CLI_KONTO_AUSSCHLUSS["opencode"]
        return 0, "[]", 0.0

    monkeypatch.setattr(review, "run", laufen)
    assert review.main([vergleich, "1"]) == 0
    erwartet = review.FULL if vergleich == "full" else [
        e for e in review.FULL if e[1] in {"gpt-5.4-mini", "haiku-4-5", "gemini-3.5-flash"}]
    assert len(aufrufe) == 2 * len(erwartet) > 0
    assert "glm-5.2" not in review.hilfe_ende()


def test_entfernte_zai_auswahl_ohne_lauf(review, monkeypatch, tmp_path):
    monkeypatch.setattr(review, "HERE", str(tmp_path))
    monkeypatch.setattr(review, "run", lambda *a: pytest.fail("Lauf trotz entfernter Auswahl"))
    with pytest.raises(SystemExit) as exc:
        review.main(["zai"])
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())
    assert not hasattr(review, "ZAI_NEW")


@pytest.fixture
def bau_bench(review, monkeypatch):
    import importlib.util
    import os
    import sys
    pfad = Path(review.__file__).parents[1] / "build/build_bench.py"
    spec = importlib.util.spec_from_file_location("bau_bench_fixture", pfad)
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    # Nur die Import-Schreibgrenze ersetzen: kein _cand/_clean im echten Repo anlegen.
    with monkeypatch.context() as grenze:
        grenze.setattr(os, "makedirs", lambda *a, **k: None)
        spec.loader.exec_module(modul)
    return modul


@pytest.mark.parametrize("vergleich", ["pilot", "full", "v3", "v3pilot", "v4", "v4pilot"])
def test_bau_vergleichsliste_ohne_direktkonten(bau_bench, monkeypatch, tmp_path, vergleich):
    import model_registry
    monkeypatch.setattr(bau_bench, "HERE", str(tmp_path))
    aufrufe = []

    def laufen(argv, feed, task, tmo):
        aufrufe.append(argv)
        if "-m" in argv:
            name = argv[argv.index("-m") + 1]
            assert model_registry.konto(name) not in model_registry.CLI_KONTO_AUSSCHLUSS["opencode"]
        return 0, "", 0.0

    monkeypatch.setattr(bau_bench, "run", laufen)
    monkeypatch.setattr(bau_bench, "judge", lambda *a: (0, 15, "nocode"))
    bau_bench.main([vergleich, "1"])
    assert len(aufrufe) == 4 * (3 if vergleich.endswith("pilot") else len(bau_bench.FULL))


def test_bau_entfernte_zai_auswahl_ohne_lauf(bau_bench, monkeypatch, tmp_path):
    monkeypatch.setattr(bau_bench, "HERE", str(tmp_path))
    monkeypatch.setattr(bau_bench, "run", lambda *a: pytest.fail("Lauf trotz entfernter Auswahl"))
    with pytest.raises(SystemExit) as exc:
        bau_bench.main(["zai"])
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())
    assert not hasattr(bau_bench, "ZAI_NEW")


def test_review_v1_vergleichslisten_ohne_direktkonten(review):
    import model_registry
    modul = importlib.import_module("bench.review.review_bench")
    for vergleich in ("pilot", "full"):
        eintraege = modul.build_set(vergleich)
        assert eintraege
        for cli, label, argv, feed in eintraege:
            if cli == "opencode":
                name = argv[argv.index("-m") + 1]
                assert model_registry.konto(name) not in model_registry.CLI_KONTO_AUSSCHLUSS[cli]


def test_matrix_vergleichslisten_ohne_direktkonten(review):
    import abnahme_router_matrix as matrix
    import model_registry
    for eintraege in (matrix.ROUTERS, matrix.SUBS):
        assert eintraege
        for label, cli, name, beschreibung in eintraege:
            assert model_registry.konto(name) not in model_registry.CLI_KONTO_AUSSCHLUSS.get(cli, ())


def test_einzelmodell_standard_drei_lauefe(review, monkeypatch):
    gesehen = []
    monkeypatch.setattr(review, "messe", lambda *a: gesehen.append(a) or {})
    assert review.main(["--modell", "opencode:fixture"]) == 0
    assert gesehen == [("opencode:fixture", 3, None)]


@pytest.mark.parametrize("cli", ["claude", "opencode", "pi", "agy"])
def test_messe_nutzt_score_und_lieferart(review, monkeypatch, tmp_path, cli):
    import hashlib
    import tempfile
    import langstack_probe
    from bench.gobias import gobias_messung as gm
    monkeypatch.setattr(review, "__file__", str(tmp_path / "scripts/bench/review/review_bench2.py"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    prompts = []
    def rufen(cli, name, prompt, **optionen):
        prompts.append((prompt, optionen))
        assert (Path(optionen["workspace_root"]) / "target_review_v2.py").is_file()
        rolle = Path(optionen["workspace_root"]) / ".opencode/agent/ks-pruefer.md"
        assert hashlib.sha256(rolle.read_bytes()).hexdigest() == hashlib.sha256(
            gm.PR2_ROLLE.read_bytes()).hexdigest()
        if cli in ("opencode", "pi"):
            assert optionen["rolle"] == gm.PR2_ROLLE_NAME
        else:
            assert "rolle" not in optionen
        if cli == "claude":
            assert (Path(optionen["workspace_root"]) / ".claude/settings.local.json").is_file()
        return '[{"line": 5}]', {"meta": {"adapter_exit": 0, "returncode": 0}}
    monkeypatch.setattr(langstack_probe, "rufe_modell", rufen)
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lambda *a, **k: ({"kosten_usd": 0.2}, []))
    r = review.messe(cli + ":fixture", 3, "medium")
    assert r["recall"] == [review.score({5})[0]] * 3
    assert r["laeufe_auswertbar"] == 3
    assert r["kosten_usd"] == pytest.approx(0.6)
    erwartet = review.PROMPT_INLINE if cli == "claude" else review.PROMPT_READ
    assert all(p == erwartet and o["timeout_s"] == 0 for p, o in prompts)


def test_gueltige_leere_antwort_ist_auswertbar(review):
    assert review.extract_lines("[]") == (set(), "json")


def test_claude_adapter_und_verbrauch(review, monkeypatch, tmp_path):
    import langstack_probe
    from bench.gobias import gobias_messung as gm
    monkeypatch.setattr(review, "__file__", str(tmp_path / "scripts/bench/review/review_bench2.py"))
    gesehen = []
    def rufen(cli, name, prompt, **optionen):
        assert (cli, name, prompt) == ("claude", "fixture", review.PROMPT_INLINE)
        assert optionen["effort"] == "medium"
        gesehen.append("adapter")
        return "[]", {"meta": {"adapter_exit": 0, "returncode": 0}}
    def lesen(cli, ws, huelle):
        assert cli == "claude"
        gesehen.append("verbrauch")
        return {"kosten_usd": 0.2}, []
    monkeypatch.setattr(langstack_probe, "rufe_modell", rufen)
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lesen)
    r = review.messe("claude:fixture", 1, "medium")
    assert gesehen == ["adapter", "verbrauch"]
    assert r["kosten_usd"] == 0.2


@pytest.mark.parametrize("konto", [False, True])
def test_review_s5_ausfall_ohne_konto(review, monkeypatch, tmp_path, konto):
    import langstack_probe
    import gegencheck
    from bench.gobias import gobias_messung as gm
    monkeypatch.setattr(review, "__file__", str(tmp_path / "scripts/bench/review/review_bench2.py"))
    monkeypatch.setattr(langstack_probe, "rufe_modell", lambda *a, **k: (
        "", {"meta": {"adapter_exit": 1, "returncode": 1}}))
    monkeypatch.setattr(gegencheck, "ist_anbieter_absage", lambda meta: (konto, "fixture"))
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lambda *a, **k: ({"kosten_usd": 0.0}, []))
    r = review.messe("claude:fixture", 1, "medium")
    assert r["ausfaelle"] == int(not konto)
    assert r["konto_ausfaelle"] == int(konto)


@pytest.mark.parametrize("timeout", [False, True])
def test_altweg_timeout_und_taskkill(review, monkeypatch, timeout):
    import subprocess
    kommunikation, kills = [], []

    class Prozess:
        pid = 123  # Attrappe, nie an einen echten Prozess-Aufruf weitergeben.
        returncode = 0

        def communicate(self, **kw):
            kommunikation.append(kw)
            if timeout and len(kommunikation) == 1:
                raise subprocess.TimeoutExpired("fixture", kw["timeout"])
            return "Rest", None

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: Prozess())
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: kills.append((a, k)))
    rc, out, _dauer = review.run(["fixture"], "stdin")
    assert review.T == 360
    assert kommunikation[0] == {"input": review.PROMPT_INLINE, "timeout": 360}
    if timeout:
        assert rc == -9 and out == "TIMEOUT Rest"
        assert kills == [((["taskkill", "/F", "/T", "/PID", "123"],), {"capture_output": True})]
        assert kommunikation[1] == {"timeout": 10}
    else:
        assert rc == 0 and out == "Rest"
        assert kills == []


@pytest.mark.parametrize("modell", ["pi:commandcode/google/gemini-4-neon",
                                    "pi:commandcode/google/gemini-3.8-flash",
                                    "opencode:opencode-go/gemini-4-neon"])
def test_konto_liste_sperrt_vor_dem_lauf(review, monkeypatch, modell):
    monkeypatch.setattr(review, "messe", lambda *a: pytest.fail("Lauf trotz Konto-Sperre"))
    with pytest.raises(SystemExit) as exc:
        review.main(["--modell", modell])
    assert exc.value.code == 2


@pytest.mark.parametrize("modell", ["pi:commandcode/deepseek/deepseek-v4.1-flash",
                                    "pi:commandcode/z-ai/glm-5.3-flash",
                                    "opencode:openai/gpt-6.1-sol"])
def test_konto_liste_laesst_erlaubtes_durch(review, modell):
    assert review.pruefe_modell(modell)[0] == modell.split(":")[0]


def test_effort_wert_pi_gegen_adapter_quelle(review, monkeypatch):
    import cli_adapter
    monkeypatch.setattr(review, "messe", lambda *a: pytest.fail("Lauf trotz ungueltigem Effort"))
    with pytest.raises(SystemExit) as exc:
        review.main(["--modell", "pi:openai/gpt-6.1-sol", "--effort", "ungueltig"])
    assert exc.value.code == 2
    gesehen = []
    monkeypatch.setattr(review, "messe", lambda *a: gesehen.append(a) or {})
    assert review.main(["--modell", "pi:openai/gpt-6.1-sol",
                        "--effort", cli_adapter.PI_DENKSTUFEN[0]]) == 0
    assert len(gesehen) == 1


def test_messe_selbst_sperrt_konto_und_effort_ohne_lauf(review, monkeypatch):
    def verboten(*a, **k):
        pytest.fail("Lauf trotz Sperre")
    monkeypatch.setattr(review, "run", verboten)
    with pytest.raises(ValueError, match="KONTO_ALLOWLIST"):
        review.messe("pi:commandcode/google/gemini-4-neon", 1)
    with pytest.raises(ValueError, match="PI_DENKSTUFEN"):
        review.messe("pi:openai/gpt-6.1-sol", 1, "ungueltig")


def test_hilfe_laedt_cli_adapter_nicht(review, monkeypatch):
    import sys
    monkeypatch.delitem(sys.modules, "cli_adapter", raising=False)
    review.hilfe_ende()
    assert "cli_adapter" not in sys.modules


def test_gueltige_clis_aus_adapter_quelle(review):
    import cli_adapter
    assert review.gueltige_clis() == sorted(cli_adapter.CLIS)


@pytest.mark.parametrize("cli", ["opencode", "pi"])
def test_konto_ausschluss_vor_cli_und_direktem_lauf(review, monkeypatch, cli, capsys):
    import langstack_probe
    import model_registry

    def verboten(*a, **k):
        pytest.fail("Modellaufruf trotz Konto-Ausschluss")

    monkeypatch.setattr(langstack_probe, "rufe_modell", verboten)
    for konto in model_registry.CLI_KONTO_AUSSCHLUSS[cli]:
        modell = cli + ":" + konto + "/fixture"
        with pytest.raises(ValueError, match="CLI_KONTO_AUSSCHLUSS"):
            review.messe(modell, 1)
        with pytest.raises(SystemExit) as exc:
            review.main(["--modell", modell])
        assert exc.value.code == 2
        assert "CLI_KONTO_AUSSCHLUSS" in capsys.readouterr().err


@pytest.mark.parametrize("modell", ["fixture", ":fixture", "pi:", "unbekannt:fixture"])
def test_ungueltiger_modellparameter_ohne_lauf(review, monkeypatch, modell):
    monkeypatch.setattr(review, "messe", lambda *a: pytest.fail("Lauf trotz ungueltigem Zugang"))
    with pytest.raises(SystemExit) as exc:
        review.main(["--modell", modell])
    assert exc.value.code == 2
