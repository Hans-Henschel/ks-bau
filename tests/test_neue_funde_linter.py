"""#3236: Offline-Konfig-Vertrag; Verhaltens-Proben stehen im Beleg.

Naechstliegend: test_vortest_hook prueft die Stufenmenge, nicht den Aufruf.
Nur hier faellt ein Rueckfall auf graylint, falsche Regeln oder Revision auf.
Keine Linter-Imports, Kindprozesse, Netzaufrufe oder uebersprungenen Tests.
Die frueheren graylint-Pin- und entry-Tests sind mit der Umstellung auf den
zweiten ruff-Haken entfallen (abgemeldet per Commit-Zeile Test-entfernt).
"""
import re
import tomllib
from pathlib import Path

import yaml
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_EXCLUDE = r"^scripts/bench/review/(bench_v2/)?target_review(_v2)?\.py$"


def _haken(name):
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    return next((repo, hook) for repo in config["repos"] for hook in repo["hooks"]
                if hook.get("alias", hook["id"]) == name)


def test_ruff_erweitert_pin_und_abhaengigkeiten():
    repo, hook = _haken("ruff-erweitert")
    basis_repo, _ = _haken("ruff")
    assert repo["repo"] == "https://github.com/astral-sh/ruff-pre-commit"
    assert re.fullmatch(r"[0-9a-f]{40}", repo["rev"])
    assert repo == basis_repo
    assert "additional_dependencies" not in hook


def test_ruff_erweitert_prueft_dateien_ohne_graylint():
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    assert "graylint" not in (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    hooks = [hook for repo in config["repos"] for hook in repo["hooks"] if hook["id"] == "ruff"]
    assert len(hooks) == 2
    _, hook = _haken("ruff-erweitert")
    assert hook["id"] == "ruff"
    assert hook["name"]
    assert hook["args"] == ["--config", "ruff_neue_funde.toml"]
    assert "entry" not in hook and "files" not in hook
    assert hook["exclude"] == BENCHMARK_EXCLUDE
    assert hook["stages"] == ["pre-commit", "manual"]


def test_regelauswahl_und_ausnahmen_sind_genau_der_entwurf():
    pfad = ROOT / "ruff_neue_funde.toml"
    assert pfad.is_file()
    config = tomllib.loads(pfad.read_text(encoding="utf-8"))
    assert config == {
        "force-exclude": True,
        "extend-exclude": [
            "_archive", _REL_BELEGE,
            # Etappe 5.1b (#3547): eingefrorene Messskript-Kopien im Testmaterial (gleicher Grund wie Belege).
            "tests/fixtures/tempo_1169", "tests/fixtures/ueberspezifiziert_probe_3646",
            "scripts/bench/review/target_review.py",
            "scripts/bench/review/bench_v2/target_review_v2.py",
        ],
        "lint": {
            "select": ["F401", "F841", "F601", "F811", "B006", "B033", "S102", "S307", "S604", "S202"],
            "per-file-ignores": {"tests/**": ["F811", "S102", "S307", "S604", "S202"]},
        },
    }


def test_bestehender_ruff_haken_bleibt_unveraendert():
    repo, hook = _haken("ruff")
    assert repo["rev"] == "f368fb366ff7f2f808dd324b83a6d32267799e19"
    assert hook == {
        "id": "ruff", "args": ["--select", "E9,F63,F7,F82"],
        "stages": ["pre-commit", "manual"], "exclude": BENCHMARK_EXCLUDE,
    }
    for name in ("ruff.toml", ".ruff.toml", "pyproject.toml"):
        assert not (ROOT / name).exists(), name
