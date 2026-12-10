"""Beispiele zur Abnahme, Ticket #2304 (Welle W11 Papier-Tests in der schnellen Spur, SYS-MERGE-RUND-01).

Quelle: `<Vorhaben>/bau-system/2304-merge-rund/BAUPLAN_SYS-MERGE-RUND-01_W11-Papier-Tests.md`,
Block "Beispiele zur Abnahme" (1-7), Etappen E1 (Schritt in `ks-papier`) und E2 (Archiv-Schnitt in
`_mess_treffer` von `tests/test_w_abbau_10_namen.py`).
Geschrieben vor dem Bau gegen die geplante Schnittstelle; heute duerfen Tests rot sein.

Beispiel 1, 2 und 7 (E1) werden als **Verhaltenstest** geprueft (Nacharbeit nach Machbarkeit R1: Form
allein genuegt nicht): der `run:`-Text des Schritts "Abbau-Waechter" wird aus `ks-papier.yml` geholt,
`${{ ... }}`-Ausdruecke werden durch feste Werte ersetzt und das Skript laeuft in Windows PowerShell wie
im Job (`powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command ". '{0}'"`). `$env:KS_PY`
und `python`/`pytest` im PATH zeigen auf Attrappen, die je Fall die Ausgabe von `ci_nur_docs.py` vorgeben,
den pytest-Aufruf mitschreiben und mit vorgegebenem Exit (0, 1, 5) enden. Damit ist geprueft: nur Text ->
genau die zwei Abbau-Dateien laufen, jeder Exit != 0 (auch 5) ist rot, 0 bleibt gruen; kein Text -> kein
pytest, Meldung "entfaellt: ks-tests laeuft voll", Exit 0; Fehler/unerwartete Ausgabe der Erkennung ->
pytest laeuft trotzdem. Die Formtests (Reihenfolge, `exit $LASTEXITCODE`, kein `continue-on-error`)
bleiben daneben stehen.

Das Skript wird als UTF-8 mit BOM geschrieben, damit Windows PowerShell 5.1 die Umlaute der Meldung
richtig liest (Harness-Wahl; die Meldung selbst wird tolerant geprueft). `KS_PAPIER_YML` erlaubt es, statt
der Repo-Datei eine Kopie zu lesen - nur fuer die Selbstprobe des Verhaltenstests gedacht.

Beispiel 2: die zwei Dateien umfassen 22 Tests (Sammel-Lauf, Zaehlung unten); dass der Schritt sie
wirklich ausfuehrt, deckt der Verhaltenstest ab. Gruen im PR und Ueberspringen von `ks-tests` bleiben
Runner-Pruefung (Abnahme A3, von Hand).
Beispiel 3-6 (E2): `_mess_treffer` mit Text-Faellen in einem Wegwerf-Repo (tmp_path; `REPO` des Moduls
wird auf das Wegwerf-Repo gelegt). Alte Namen sind aus Teilen zusammengesetzt (kein Selbsttreffer im
Messbefehl, der `tests/` mitliest).
Machbarkeit R2 (Nacharbeit): der Schritt "Abbau-Waechter" darf kein `if:` tragen, das ihn im Text-PR
ueberspringt (Formtest); fuer Beispiel 3/4 wird das Ergebnis der drei `_mess_treffer`-auswertenden
Tests beider Abbau-Dateien im Wegwerf-Repo selbst geprueft, nicht nur die Rueckgabe von `_mess_treffer`.
Von Hand (kein Test): Laufzeit und Exit-Verhalten des Schritts am Runner (A3).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1/2/7 starten echtes Windows PowerShell mit einem Skript aus ks-papier.yml, Beispiel 2-6 echtes git bzw. pytest im Kindprozess (git grep im Wegwerf-Repo, Sammel-Lauf); eine Attrappe belegte den Messbefehl nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
PAPIER = Path(os.environ.get("KS_PAPIER_YML") or (ROOT / ".github" / "workflows" / "ks-papier.yml"))
ABBAU_DATEIEN = ("tests/test_w_abbau_10_namen.py", "tests/test_w_abbau_11_sets.py")

# Alte Namen aus Teilen (kein Selbsttreffer).
ALTER_ORDNER = "reno" + "vation"
ALTER_SET = "set" + "-r"

if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))


# --- Beispiel 1, 2, 7: Schritt "Abbau-Waechter" in ks-papier (E1) --------------------------

def _schritte():
    daten = yaml.safe_load(PAPIER.read_text(encoding="utf-8"))
    return daten["jobs"]["ks-papier"]["steps"]


def _abbau_schritt():
    schritte = _schritte()
    for i, st in enumerate(schritte):
        if "Abbau" in str(st.get("name", "")):
            return schritte, i, st
    pytest.fail("kein Schritt 'Abbau-Waechter' in ks-papier.yml (E1 fehlt)")


def _code(st):
    return "\n".join(z for z in str(st.get("run", "")).splitlines() if not z.lstrip().startswith("#"))


# --- Beispiel 1, 7 als Verhaltenstest: den Schritt wirklich ausfuehren ----------------------

POWERSHELL = shutil.which("powershell")
AUSDRUCK = re.compile(r"\$\{\{[^}]*\}\}")
# Meldung tolerant: Umlaute koennen je nach Konsolen-Codepage verstuemmelt ankommen.
MELDUNG = re.compile(r"entf\S{0,3}llt: ks-tests l\S{0,3}uft voll")

# Attrappe fuer den Python-Aufruf ($env:KS_PY bzw. python/python3/pytest im PATH).
# Sie schreibt jeden Aufruf mit und gibt vor, was `ci_nur_docs.py` sagt bzw. was pytest liefert.
STUB_PY = r'''
import json
import os
import sys
from pathlib import Path

log = Path(os.environ["KS_STUB_LOG"])
args = list(sys.argv[1:])
if args and args[0] == "--ks-pytest":
    weg, args = "pytest", args[1:]
elif any(a.replace("\\", "/").endswith("ci_nur_docs.py") for a in args):
    weg = "nur_docs"
elif "pytest" in args:
    weg = "pytest"
else:
    weg = "sonstiger"
with (log / "aufrufe.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"weg": weg, "args": args}) + "\n")
if weg == "nur_docs":
    sys.stdout.write(os.environ.get("KS_STUB_AUSGABE", ""))
    sys.stdout.flush()
    sys.exit(int(os.environ.get("KS_STUB_CI_EXIT", "0")))
if weg == "pytest":
    sys.exit(int(os.environ.get("KS_STUB_PYTEST_EXIT", "0")))
sys.exit(0)
'''


def _cmd(zeile: str) -> bytes:
    return ("@echo off\r\n" + zeile + "\r\nexit /b %ERRORLEVEL%\r\n").encode("ascii")


def _stub_verzeichnis(tmp_path: Path) -> Path:
    stubdir = tmp_path / "stub"
    stubdir.mkdir()
    (stubdir / "stub.py").write_text(STUB_PY, encoding="utf-8")
    weiter = '"%KS_STUB_PYTHON%" "%KS_STUB_SCRIPT%" %*'
    for name in ("python.cmd", "python3.cmd", "ks_py.cmd"):
        (stubdir / name).write_bytes(_cmd(weiter))
    (stubdir / "pytest.cmd").write_bytes(_cmd('"%KS_STUB_PYTHON%" "%KS_STUB_SCRIPT%" --ks-pytest %*'))
    return stubdir


def _text(roh: bytes) -> str:
    for kod in ("utf-8", "cp1252", "cp850"):
        try:
            return roh.decode(kod)
        except UnicodeDecodeError:
            continue
    return roh.decode("utf-8", "replace")


def _lauf(tmp_path: Path, *, ausgabe: str, ci_exit: int, pytest_exit: int):
    """Fuehrt den `run:`-Text des Schritts aus; (Exit, Ausgabe, Aufruf-Liste)."""
    if POWERSHELL is None:
        pytest.skip("Systemgrenze: powershell fehlt auf dieser Maschine - der Schritt laesst sich hier nicht ausfuehren")
    _, _, st = _abbau_schritt()
    stubdir = _stub_verzeichnis(tmp_path)
    skript = tmp_path / "abbau_waechter.ps1"
    # BOM, damit Windows PowerShell 5.1 die Umlaute der Meldung richtig liest (Harness-Wahl).
    skript.write_text(AUSDRUCK.sub("kstoken", str(st.get("run", ""))), encoding="utf-8-sig")
    log = tmp_path / "log"
    log.mkdir()
    env = dict(os.environ)
    env.update({
        "KS_PY": str(stubdir / "ks_py.cmd"),
        "KS_STUB_PYTHON": sys.executable,
        "KS_STUB_SCRIPT": str(stubdir / "stub.py"),
        "KS_STUB_LOG": str(log),
        "KS_STUB_AUSGABE": ausgabe,
        "KS_STUB_CI_EXIT": str(ci_exit),
        "KS_STUB_PYTEST_EXIT": str(pytest_exit),
        "PATH": str(stubdir) + os.pathsep + env.get("PATH", ""),
        "GITHUB_OUTPUT": str(tmp_path / "github_output.txt"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "step_summary.md"),
        "RUNNER_TEMP": str(tmp_path),
    })
    # 120 s: PowerShell-Start plus Attrappe dauern rund 1 s (gemessen); >100-facher Kopf fuer einen
    # haengenden Schritt. Folge: ein Haenger wird als Testfehler gemeldet statt den Lauf zu blockieren.
    p = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", f". '{skript}'"],
                       capture_output=True, timeout=120, env=env, cwd=str(tmp_path), check=False)
    datei = log / "aufrufe.jsonl"
    aufrufe = [json.loads(z) for z in datei.read_text(encoding="utf-8").splitlines() if z.strip()] if datei.is_file() else []
    return p, _text(p.stdout) + _text(p.stderr), aufrufe


def _pytest_aufrufe(aufrufe):
    return [a for a in aufrufe if a["weg"] == "pytest"]


def _pytest_dateien(aufrufe):
    dateien = []
    for a in _pytest_aufrufe(aufrufe):
        for arg in a["args"]:
            norm = arg.replace("\\", "/").removeprefix("./")
            if norm in ABBAU_DATEIEN:
                dateien.append(norm)
    return sorted(dateien)


# --- Beispiel 3-6: Archiv-Schnitt in _mess_treffer (E2) -------------------------------------

def _git(repo, *args):
    p = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert p.returncode == 0, f"git {' '.join(args)}: {p.stderr.strip()}"


def _treffer(tmp_path, monkeypatch, datei, text):
    """Legt `datei` mit `text` in ein Wegwerf-Repo und liefert die Treffer von `_mess_treffer` dort.

    `_mess_treffer` reicht alle `MESS_PFADE` an `git grep`; im Wegwerf-Repo fehlen die meisten davon.
    Gemessen (Wegwerf-Repo, git 2026-11, Ticket #2304): git grep bleibt dabei bei Exit 0 (Treffer) bzw.
    Exit 1 (keine Treffer), fehlende Pfade allein machen keinen Werkzeugfehler - die Pfadliste bleibt.
    """
    import test_w_abbau_10_namen as t10
    _git(tmp_path, "init", "-q")
    pfad = tmp_path / datei
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    monkeypatch.setattr(t10, "REPO", tmp_path)
    return t10._mess_treffer()


BEFUND = f"{_REL_BEFUNDE}/x.md"


# --- R2 Einwand 2: Beispiel 3/4 pruefen das ERGEBNIS der Abbau-Tests -------------------------
#
# Beispiel 3 verspricht "beide Abbau-Dateien gruen", Beispiel 4 "mindestens einer rot und nennt
# die Datei" - geprueft wird jetzt das Ergebnis der Tests, nicht nur die Rueckgabe von
# `_mess_treffer`. Dazu laufen die drei `_mess_treffer`-auswertenden Tests beider Dateien direkt
# (Funktionen mit per monkeypatch umgelegtem `REPO`) im Wegwerf-Repo:
#   - `test_w_abbau_10_namen.test_messwert_hoechstens_so_gross_wie_die_liste` - nur Hoehstzahl,
#     bleibt in Beispiel 4 gruen (traegt nicht als Indikator, stoert aber nicht);
#   - `test_w_abbau_10_namen.test_jede_gezaehlte_datei_steht_in_der_liste` - fester Listen-Vergleich
#     des echten Repos: jeder Wegwerf-Treffer liegt ausserhalb, rot und nennt die Datei;
#   - `test_w_abbau_11_sets.test_beispiel_3_messbefehl_hoechstens_10_alle_in_teil2` - Teil-2-Vergleich,
#     gleiches Urteil. Beide Listen-Tests lesen die Liste unveraendert aus dem echten Repo
#     (`LISTE_W11` ist an den Import-Ort gebunden), die Aufloesung `_regel_ort` faellt im
#     Wegwerf-Repo auf die Roh-Zeile zurueck - fuer beide Tests identisch, der Vergleich bleibt.
# Die Abbau-Dateien selbst bleiben unveraendert; die `_mess_treffer`-Faelle oben bleiben daneben.

def _abbau_tests_im_wegwerf(tmp_path, monkeypatch):
    import test_w_abbau_10_namen as t10
    import test_w_abbau_11_sets as t11
    monkeypatch.setattr(t10, "REPO", tmp_path)
    pruefungen = (
        ("tests/test_w_abbau_10_namen.py::test_messwert_hoechstens_so_gross_wie_die_liste",
         t10.test_messwert_hoechstens_so_gross_wie_die_liste),
        ("tests/test_w_abbau_10_namen.py::test_jede_gezaehlte_datei_steht_in_der_liste",
         t10.test_jede_gezaehlte_datei_steht_in_der_liste),
        ("tests/test_w_abbau_11_sets.py::test_beispiel_3_messbefehl_hoechstens_10_alle_in_teil2",
         t11.test_beispiel_3_messbefehl_hoechstens_10_alle_in_teil2),
    )
    ergebnis = []
    for name, fn in pruefungen:
        try:
            fn()
        except (AssertionError, OSError, subprocess.SubprocessError) as meld:
            ergebnis.append((name, str(meld)))
        else:
            ergebnis.append((name, None))
    return ergebnis


B4_FORMEN = (
    f"Siehe docs/{ALTER_ORDNER}/x.md\n",                    # lebender Pfad
    f"Siehe docs/{ALTER_ORDNER}/{_ARCHIV}/x.md\n",           # vor <Archiv>/
    f"Der Branch welle/{ALTER_SET}/W-PO-48-BAU lebt\n",     # Fliesstext
)


