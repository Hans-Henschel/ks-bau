"""#3646 E23: ausfuehrbare Beispiele 7, 8, 9 des Bauplans der Test-Initiative #3236 (vor dem Bau geschrieben).

Verify RED: auf dem Stand vor dem Bau sind alle Tests rot (Rueckverfolgungs-Pruefung,
`scripts/gegenprobe_test.py` und Typ U im Register der Ticket-Weg-Akte gibt es noch nicht).
Die Tests rufen nur die Befehle der Beispiele auf; die Modell-Erzeugung der Alternative
wird nie aufgerufen (Alternative immer per `--alternative`). Echte Akten werden nie geschrieben.

Testliste sind neue Test-IDs. Testgrenzen: fangen die drei Beispiel-Befehle und ihre Exit-Codes;
fangen nicht, ob ein Rueckverfolgungs-Satz den Test wirklich traegt, und nicht die echte
Modell-Erzeugung der Alternative.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Beispiele 7-9 sind Befehls-Beispiele, abgenommen als CLI-Aufruf mit Exit-Code; ein In-Prozess-Aufruf wuerde den abgenommenen Befehlsweg nicht pruefen",
    zustaendig="ticket-3646",
)

ROOT = Path(__file__).resolve().parents[1]
# H6: Kindprozess-Zeitgrenze wie tests/test_rot_vor_gruen.py (CHILD_TIMEOUT_S = 60): ein
# CLI-Beispielbefehl braucht Sekunden; 60 s fangen einen haengenden Kindprozess.
CHILD_TIMEOUT_S = 60
# Testmaterial: Kopie der Probe aus Beleg sys-test-reno-01 (Etappe 5.1b, #3547).
PROBE = ROOT / "tests" / "fixtures" / "ueberspezifiziert_probe_3646"


def _cli(argv, cwd=ROOT):
    return subprocess.run([sys.executable, *argv], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                          timeout=CHILD_TIMEOUT_S, **verborgen_kwargs())


# ---------------------------------------------------------------- Beispiel 7 (T1)

BERICHT_OHNE = (
    "Testliste:\n- test_neu\n"
    "Testgrenzen: faengt fehlende Zeilen / faengt nicht den Inhalt\n"
    "Nicht belegt: keine offenen Belege\n"
    "Nächstliegender vorhandener Test: test_neu | test_alt | "
    "Fehler, den nur der neue fängt: Zeile fehlt\n"
)
RUECK = "Rückverfolgung: test_neu | Bauplan E23, Beispiel 7 | „Der Bericht nennt die Fundstelle.“\n"


def test_beispiel_7_bericht_check_ohne_rueckverfolgung_exit_2(tmp_path):
    bericht = tmp_path / "bericht.md"
    bericht.write_text(BERICHT_OHNE, encoding="utf-8")
    r = _cli(["scripts/brief_preflight.py", "bericht-check", "--bericht-file", str(bericht)])
    assert r.returncode == 2, r.stdout + r.stderr
    assert "Rückverfolgung: test_neu" in r.stdout + r.stderr  # Ausgabekanal nicht vorgeschrieben

    bericht.write_text(BERICHT_OHNE + RUECK, encoding="utf-8")
    r = _cli(["scripts/brief_preflight.py", "bericht-check", "--bericht-file", str(bericht)])
    assert r.returncode == 0, r.stdout + r.stderr


def test_beispiel_7_self_check_auftrag_ohne_rueckverfolgung_exit_2(tmp_path):
    felder = ("Testliste:\n- test_neu\nTestgrenzen: faengt fehlende Zeilen / faengt nicht den Inhalt\n")
    rest = ("Nicht belegt: keine offenen Belege\n"
            "Nächstliegender vorhandener Test: test_neu | test_alt | "
            "Fehler, den nur der neue fängt: Zeile fehlt\n")

    def brief(rueck):
        return ("## Auftrag\nTest bauen\nRechnerlast/Zeit: entfällt, weil Fixture ohne Rechenlauf\n"
                + felder + rueck + "## CWD-Konvention\nWegwerf-Ort\n"
                "## Harte Regeln\nNur Tests\n## Bericht-Format\n" + rest)

    datei = tmp_path / "brief.md"
    argv = ["scripts/brief_preflight.py", "self-check", "--brief-file", str(datei),
            "--welle-id", "T-3646", "--set-id", "ticket-3646",
            "--repo-root", str(tmp_path), "--main-root", str(tmp_path), "--lese-lauf"]
    datei.write_text(brief(""), encoding="utf-8")
    r = _cli(argv)
    assert r.returncode == 2 and "Rückverfolgung: test_neu" in r.stdout + r.stderr, r.stdout + r.stderr
    datei.write_text(brief(RUECK), encoding="utf-8")
    r = _cli(argv)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- Beispiel 8 (T2)

ROTE_AUF_ALT_B = {"test_ueber_reihenfolge", "test_ueber_typ"}
ALLE_NEU = ["test_fair_eindeutig", "test_ueber_reihenfolge", "test_ueber_typ",
            "test_ueber_mock", "test_fair_summe", "test_unter_summe"]
TEST_ALT_FAIR = ("import kern\n\ndef test_vorhanden():\n"
                 "    assert sorted(kern.eindeutige([2, 1, 2])) == [1, 2]\n")
TEST_ALT_TYP = ("import kern\n\ndef test_vorhanden():\n"
                "    assert type(kern.eindeutige([1, 1])) is list\n")


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=probe", "-c", "user.email=probe@example.invalid",
                        "-C", str(repo), *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=CHILD_TIMEOUT_S, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _baue_probe(tmp_path, basis_test=None, kopf_test=None):
    """Wegwerf-Repo: Basis = Original `kern.py` (plus ggf. vorhandener Test `test_vorhanden.py`),
    Kopf = Basis plus die sechs neuen Tests (plus ggf. geaenderter Alt-Test)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copy(PROBE / "orig" / "kern.py", repo / "kern.py")
    if basis_test is not None:
        (repo / "test_vorhanden.py").write_text(basis_test, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "basis")
    basis = _git(repo, "rev-parse", "HEAD")
    shutil.copy(PROBE / "probe_tests.py", repo / "test_probe.py")
    if kopf_test is not None:
        (repo / "test_vorhanden.py").write_text(kopf_test, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "kopf")
    return repo, basis, _git(repo, "rev-parse", "HEAD")


def _gegenprobe(repo, basis, kopf, alt):
    return _cli(["scripts/gegenprobe_test.py", "--base", basis, "--head", kopf, "--repo", str(repo),
                 "--tests", *[f"test_probe.py::{n}" for n in ALLE_NEU],
                 "--alternative", str(alt)])


def _genannte(ausgabe):
    return {n for n in ALLE_NEU if n in ausgabe}  # Namen sind untereinander keine Teilstrings


def test_beispiel_8_gegenprobe_nennt_genau_die_roten_tests(tmp_path):
    repo, basis, kopf = _baue_probe(tmp_path)
    r = _gegenprobe(repo, basis, kopf, PROBE / "alt_b_tupel")
    assert r.returncode == 2, r.stdout + r.stderr
    # genau die auf der Alternative roten Tests, weder fair noch Mock noch unterspezifiziert
    assert _genannte(r.stdout + r.stderr) == ROTE_AUF_ALT_B, r.stdout + r.stderr


def test_beispiel_8_alternative_die_vorhandenen_test_bricht_ist_exit_3(tmp_path):
    # Der vorhandene Test steht schon im Basis-Commit und ist am Kopf unveraendert.
    repo, basis, kopf = _baue_probe(tmp_path, basis_test=TEST_ALT_TYP, kopf_test=TEST_ALT_TYP)
    r = _gegenprobe(repo, basis, kopf, PROBE / "alt_b_tupel")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "keine gültige Alternative" in r.stdout + r.stderr


def test_beispiel_8_geaenderter_alt_test_zaehlt_in_kopf_fassung_gueltig(tmp_path):
    # Basis-Fassung waere auf alt_b_tupel rot, die Kopf-Fassung (vom PR geaendert) ist grün:
    # nach der Kopf-Fassung ist die Alternative gueltig -> Exit 2 mit genau den roten neuen Tests.
    repo, basis, kopf = _baue_probe(tmp_path, basis_test=TEST_ALT_TYP, kopf_test=TEST_ALT_FAIR)
    r = _gegenprobe(repo, basis, kopf, PROBE / "alt_b_tupel")
    assert r.returncode == 2, r.stdout + r.stderr
    assert _genannte(r.stdout + r.stderr) == ROTE_AUF_ALT_B, r.stdout + r.stderr


def test_beispiel_8_geaenderter_alt_test_zaehlt_in_kopf_fassung_verworfen(tmp_path):
    # Basis-Fassung waere auf alt_b_tupel grün, die Kopf-Fassung (vom PR geaendert) ist rot:
    # nach der Kopf-Fassung bricht die Alternative einen vorhandenen Test -> Exit 3.
    repo, basis, kopf = _baue_probe(tmp_path, basis_test=TEST_ALT_FAIR, kopf_test=TEST_ALT_TYP)
    r = _gegenprobe(repo, basis, kopf, PROBE / "alt_b_tupel")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "keine gültige Alternative" in r.stdout + r.stderr


# ---------------------------------------------------------------- Beispiel 9 (T3)

KOERPER = ("**Befund (Technik):** Test auf zweiter Umsetzung rot; Beleg `lauf.log`.\n\n"
           "**Befund (Laie):** Ein Test verlangt mehr, als die Anforderung sagt.\n")


def _t_zahl(out):
    m = re.search(r"(?m)^\|\s*U\s*\|\s*(\d+)\s*\|", out)
    return int(m.group(1)) if m else 0


