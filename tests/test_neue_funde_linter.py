"""#3236: Offline-Konfig-Vertrag; Verhaltens-Proben stehen im Beleg.

Naechstliegend: test_vortest_hook prueft die Stufenmenge, nicht den Aufruf.
Nur hier faellt ein Rueckfall auf graylint, falsche Regeln oder Revision auf.
Keine Linter-Imports, Netzaufrufe oder uebersprungenen Tests.
Die Bestands-Tests teilen einen git-Aufruf fuer die versionierte Dateiliste.
Die frueheren graylint-Pin- und entry-Tests sind mit der Umstellung auf den
zweiten ruff-Haken entfallen (abgemeldet per Commit-Zeile Test-entfernt).
"""
import io
import re
import subprocess
import tokenize
import tomllib
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

import pytest
import yaml
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
from scripts.ks_ort_git import git_umgebung
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Bestands-Tests teilen einen Kindprozess: git ls-files liefert die versionierten Python-Dateien ohne lokale Schmierdateien; alle anderen Tests lesen Dateien oder pruefen reine Funktionen.",
    zustaendig="ticket-3639",
)

_REL_BELEGE = _ort_wurzeln.REL_BELEGE
_ARCHIV_ORDNER = "_archive"
NEUE_S_REGELN = {"S103", "S108", "S301", "S310", "S314", "S324", "S501", "S506", "S602", "S608", "S605"}

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_EXCLUDE = r"^scripts/bench/review/(bench_v2/)?target_review(_v2)?\.py$"


def _haken(name):
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    return next((repo, hook) for repo in config["repos"] for hook in repo["hooks"]
                if hook.get("alias", hook["id"]) == name)


def test_bandit_haken_prueft_genau_b602():
    """#3639: Ruff-Vertrag prueft keinen berechneten shell-Ausdruck mit B602."""
    repo, hook = _haken("bandit")
    assert repo["repo"] == "https://github.com/PyCQA/bandit"
    assert repo["rev"] == "92ae8b82fb422a639f0ed8d99e96cea769594e08"
    assert hook["args"] == ["-q", "-t", "B602"]
    assert hook["stages"] == ["pre-commit", "manual"]
    assert set(hook) == {"id", "args", "stages", "exclude"}
    config = tomllib.loads((ROOT / "ruff_neue_funde.toml").read_text(encoding="utf-8"))
    muster = re.compile(hook["exclude"])
    ausnahmen = ["tests/x.py", f"{_ARCHIV_ORDNER}/x.py", f"neu/{_ARCHIV_ORDNER}/x.py"] + [
        name + ("/x.py" if not name.endswith(".py") else "")
        for name in config["extend-exclude"]]
    for name in ausnahmen:
        assert muster.search(name), name
    for name in ("scripts/x.py", "scripts/bench/pruefreihe2/r1_start.py",
                 "utils.py", ".github/x.py", f"neu/{_ARCHIV_ORDNER}_anders/x.py",
                 f"{_REL_BELEGE}_anders/x.py", "tests_anders/x.py"):
        assert not muster.search(name), name


def _nosec_verstoesse(text):
    """Bandit-Ausnahmen: Regelcode und Grund daneben oder direkt darueber."""
    zeilen = text.splitlines()
    funde = []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type != tokenize.COMMENT:
            continue
        for teil in token.string.split("#")[1:]:
            # Bandit 1.9.4: keine Wortgrenze, optionaler Doppelpunkt.
            match = re.match(r"\s*nosec:?\s*(.*)", teil)
            if match is None:
                continue
            codes, _, grund = match[1].strip().partition(" - ")
            vorher = zeilen[token.start[0] - 2].strip() if token.start[0] > 1 else ""
            begruendet = bool(re.search(r"\w+", grund)) or (
                vorher.startswith("#") and bool(re.search(r"\w+", vorher[1:]))
                and not re.search(r"#\s*nosec", vorher))
            if not re.fullmatch(r"B\d{3}(?:\s*,\s*B\d{3})*", codes) or not begruendet:
                funde.append(token.start[0])
    return funde


def test_nosec_nennt_regel_und_grund(_versionierte_python_dateien):
    """#3639: noqa-Pruefung erfasst Bandits eigenstaendiges nosec nicht."""
    for text, erwartet in (
        ("x = 1  # nosec", [1]),
        ("x = 1  # nosec B602", [1]),
        ("x = 1  # nosecB602", [1]),
        ("x = 1  # nosec: B602 - Grund", []),
        ("x = 1  # nosec - Absicht", [1]),
        ("x = 1  # nosec B602 - !!!", [1]),
        ("x = 1  # nosec B602 - Feste Befehle", []),
        ("# Feste Befehle\nx = 1  # nosec B602", []),
        ('x = "# nosec"', []),
    ):
        assert _nosec_verstoesse(text) == erwartet
    _, hook = _haken("bandit")
    ausnahme = re.compile(hook["exclude"])
    funde = []
    for name in _versionierte_python_dateien:
        if not ausnahme.search(name):
            funde.extend(f"{name}:{nummer}" for nummer in _nosec_verstoesse(
                (ROOT / name).read_text(encoding="utf-8-sig")))
    assert not funde, "nosec ohne Regel/Grund: " + ", ".join(funde)


def test_ruff_erweitert_pin_und_abhaengigkeiten():
    repo, hook = _haken("ruff-erweitert")
    basis_repo, _ = _haken("ruff-basis")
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
            _ort_wurzeln.REL_BEFUNDE + "/openhands_leistungstest/belege",
            # Etappe 5.1b (#3547): eingefrorene Messskript-Kopien im Testmaterial (gleicher Grund wie Belege).
            "tests/fixtures/tempo_1169", "tests/fixtures/ueberspezifiziert_probe_3646",
            "scripts/bench/review/target_review.py",
            "scripts/bench/review/bench_v2/target_review_v2.py",
        ],
        "lint": {
            "select": ["F401", "F841", "F601", "F811", "B006", "B033", "S102", "S307", "S604", "S202",
                       "S103", "S108", "S301", "S310", "S314", "S324", "S501", "S506", "S602", "S608", "S605"],
            "per-file-ignores": {
                "tests/**": ["F811", "S102", "S307", "S604", "S202", "S103", "S108", "S301", "S310", "S314",
                             "S324", "S501", "S506", "S602", "S608", "S605"],
                "scripts/po_auszaehlung/**": ["S301", "S324"],
            },
        },
    }


def _noqa_verstoesse(text, regeln):
    if not regeln:
        return []
    funde = []
    # Ruff 0.17.4: noqa ist case-insensitiv, ruff/flake8 und Bereichswoerter nicht.
    muster = re.compile(
        r"\s*(?:(?P<datei>ruff|flake8)\s*:\s*)?(?i:noqa)\b(?P<noqa>.*)"
        r"|\s*ruff\s*:\s*(?:disable|ignore|file-ignore)\s*\[(?P<bereich>[^\]]*)\]"
    )
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type != tokenize.COMMENT:
            continue
        for teil in token.string.split("#")[1:]:
            unterdrueckung = muster.match(teil)
            if unterdrueckung is None:
                continue
            bereich = unterdrueckung.group("bereich")
            if bereich is not None:
                verstoss = bool(regeln.intersection(re.findall(r"[A-Z]+\d+", bereich)))
            else:
                inhalt = unterdrueckung.group("noqa").lstrip()
                codes, trenner, grund = inhalt[1:].partition(" - ")
                # Ruff akzeptiert auch zusammengeklebte Codes (mit Warnung).
                verstoss = not inhalt.startswith(":") or (
                    bool(regeln.intersection(re.findall(r"[A-Z]+\d+", codes)))
                    and (unterdrueckung.group("datei") or not trenner or not re.search(r"\w+", grund))
                )
            if verstoss:
                funde.append(token.start[0])
                break  # Jede Zeile hoechstens einmal; weitere # koennen im Grund stehen.
    return funde


@pytest.mark.parametrize(("text", "erwartet"), [
    ("# list[int]  # noqa: S301", [1]),
    ("# ruff: ignore[F811]  # noqa", [1]),
    ("# ruff: enable[S301]  # noqa: S301", [1]),
    ("# noqa: E402 - x  # ruff: ignore[S301]", [1]),
    ("x = 1  # noqa: S310 - siehe #3639", []),
    ("x = 1  # noqa", [1]),
    ("x = 1  #noqa:S301", [1]),
    ("x = 1  # NoQa: S301", [1]),
    ("x = 1  # noqa : S301", [1]),
    ("x = 1  # noqa: E402,S301", [1]),
    ("x = 1  # noqa: E402 S301", [1]),
    ("x = 1  # noqa: F401S301", [1]),
    ("x = 1  # noqa extra", [1]),
    ("x = 1  # noqa: S301 - !!!", [1]),
    ("# ruff: noqa\nx = 1", [1]),
    ("#ruff : NOQA:S301\nx = 1", [1]),
    ("# ruff: noqa: S301 - Absicht\nx = 1", [1]),
    ("# flake8: noqa\nx = 1", [1]),
    ("# flake8: NOQA: S301 - Absicht\nx = 1", [1]),
    ("# ruff: disable [ S301, S310 ] - Absicht\nx = 1", [1]),
    ("# ruff: disable[S301,]\nx = 1", [1]),
    ("x = 1  # ruff: ignore[S301]", [1]),
    ("# ruff: file-ignore[S301]\nx = 1", [1]),
    ("# noqa: S301  # noqa: S310", [1]),
    ("# ruff: enable[S301]\nx = 1", []),
    ("# ruff: ignore[F811]\nx = 1", []),
    ("# ruff: ignore[suspicious-pickle-usage]", []),
    ("# ruff: file-ignore[suspicious-pickle-usage]", []),
    ("# ruff: ignore[S3]", []),
    ("# ruff: file-ignore[S3]", []),
    ("x = 1  # noqa: suspicious-pickle-usage", []),
    ("x = 1  # noqa: S3", []),
    ("\nx = 1  # noqa\n# ruff: noqa", [2, 3]),
    ("x = 1  # noqa: S301 - Eigene Daten", []),
    ("x = 1  #NOQA:S310 - Fester Host", []),
    ("x = 1  # noqa: E402 S301 - Eigene Daten", []),
    ("# ruff: noqa: F811", []),
    ("# flake8: noqa: F811", []),
    ("# ruff: disable[F811]", []),
    ("x = 1  # noqa: E402", []),
    ('x = "# noqa: S301"', []),
    ('x = """\n# ruff: noqa\n# ruff: disable[S301]\n"""', []),
    ("# RUFF: NOQA: S301", []),
    ("# ruff: DISABLE[S301]", []),
    ("# ruff: disable", []),
    ("# ruff: disable[]", []),
    ("# ruff: disable[ALL]", []),
])
def test_noqa_pruefung_erkennt_alle_formen(text, erwartet):
    """#3639: Varianten fehlen im Bestand; nur der String-Test entlarvt die Luecke."""
    assert _noqa_verstoesse(text, NEUE_S_REGELN) == erwartet


def _geltende_regeln(name, config):
    """Alle elf Regeln unabhaengig von select, minus Tor-Ausnahmen; git-POSIX-Pfade."""
    def passt(pfad, muster):
        return fnmatchcase(pfad.as_posix() if "/" in muster else pfad.name, muster)

    pfad = PurePosixPath(name)
    if re.match(BENCHMARK_EXCLUDE, name) or any(
        passt(teil, muster) for muster in config["extend-exclude"]
        for teil in (pfad, *pfad.parents)
    ):
        return set()
    regeln = NEUE_S_REGELN.copy()
    for muster, ignoriert in config["lint"]["per-file-ignores"].items():
        if passt(pfad, muster):
            regeln.difference_update(ignoriert)
    return regeln


def test_geltende_regeln_je_datei_folgen_der_tor_konfiguration():
    """#3639: Neue Pfade und entschiedene Ausnahmen fehlen als Bestands-Gegenprobe."""
    config = {
        "extend-exclude": ["_archive", "eingefroren", "neu/einzel.py"],
        "lint": {"per-file-ignores": {
            "scripts/po_auszaehlung/**": ["S301", "S324"],
            "tests/**": sorted(NEUE_S_REGELN),
        }},
    }
    for name in ("neu/modul.py", ".claude/x.py", ".github/x.py", "wurzel.py"):
        assert _geltende_regeln(name, config) == NEUE_S_REGELN
    for name in ("scripts/po_auszaehlung/x.py", "scripts/po_auszaehlung/tief/x.py"):
        regeln = _geltende_regeln(name, config)
        assert regeln == NEUE_S_REGELN - {"S301", "S324"}
        assert _noqa_verstoesse("x = 1  # noqa: S301", regeln) == []
        assert _noqa_verstoesse("x = 1  # noqa: S310", regeln) == [1]
    for name in (_ort_wurzeln.ARCHIV_ORDNER + "/x.py", "neu/eingefroren/x.py", "neu/einzel.py",
                 "tests/x.py", "scripts/bench/review/target_review.py",
                 "scripts/bench/review/bench_v2/target_review_v2.py"):
        regeln = _geltende_regeln(name, config)
        assert regeln == set()
        assert _noqa_verstoesse("# noqa: S301", regeln) == []
    assert _geltende_regeln("neu/einzel_anders.py", config) == NEUE_S_REGELN


@pytest.fixture(scope="module")
def _versionierte_python_dateien():
    # H6-Abweichung: ls-files liest nur den lokalen Index, ohne Editor/Netz;
    # keine Stoppuhr fuer diesen endlichen Leseaufruf (Auftrag: genau ein git).
    liste = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py"], cwd=ROOT, env=git_umgebung(), check=True,
        stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, **verborgen_kwargs(),
    ).stdout.decode("utf-8").split("\0")
    assert {"utils.py", "tests/test_neue_funde_linter.py"} <= set(liste), "git ls-files: bekannte Dateien fehlen; Bestand nicht geprueft"
    return list(filter(None, liste))


def test_noqa_der_neuen_s_regeln_traegt_einen_grund(_versionierte_python_dateien):
    """#3639 W-AR-11: Unterdrueckungen duerfen nicht still Funde verbergen."""
    config = tomllib.loads((ROOT / "ruff_neue_funde.toml").read_text(encoding="utf-8"))
    funde = []
    for name in _versionierte_python_dateien:
        regeln = _geltende_regeln(name, config)
        if regeln:
            funde.extend(f"{name}:{nummer}" for nummer in _noqa_verstoesse(
                (ROOT / name).read_text(encoding="utf-8-sig"), regeln))
    assert not funde, "noqa ohne Grund: " + ", ".join(funde)


def test_bestehender_ruff_haken_bleibt_unveraendert():
    # W13-C1a: nur der Alias aendert sich; Regeln, Stufen und Ausnahmen bleiben exakt.
    repo, hook = _haken("ruff-basis")
    assert repo["rev"] == "f368fb366ff7f2f808dd324b83a6d32267799e19"
    assert hook == {
        "id": "ruff", "alias": "ruff-basis", "args": ["--select", "E9,F63,F7,F82"],
        "stages": ["pre-commit", "manual"], "exclude": BENCHMARK_EXCLUDE,
    }
    for name in ("ruff.toml", ".ruff.toml", "pyproject.toml"):
        assert not (ROOT / name).exists(), name
