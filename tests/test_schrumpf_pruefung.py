"""W-INTEGRITY-WEGB-1 E4 - Schrumpf-Pruefung: Abnahme-Beispiele 1-6 im Wegwerf-git-Repo."""
import subprocess
import sys
from pathlib import Path

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

SKRIPT = Path(__file__).resolve().parent.parent / "scripts" / "schrumpf_pruefung.py"


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=repo, capture_output=True, text=True, encoding="utf-8",
                       timeout=300, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _text(n):
    return "".join(f"zeile {i}\n" for i in range(n))


def _schreibe(repo, pfad, n):
    p = Path(repo) / pfad
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_text(n), encoding="utf-8")


def _basis(tmp_path, dateien):
    _git(tmp_path, "init", "-q")
    for pfad, n in dateien.items():
        _schreibe(tmp_path, pfad, n)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "basis")
    return _git(tmp_path, "rev-parse", "HEAD")


def _pr(tmp_path, basis, aendern, nachricht="aenderung"):
    """Aenderung committen, dann wie der Job ks-gate: reset --soft auf die Basis."""
    aendern()
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", nachricht)
    kopf = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "reset", "-q", "--soft", basis)
    return f"{basis}..{kopf}"


def _lauf(tmp_path, bereich):
    r = subprocess.run([sys.executable, "-X", "utf8", str(SKRIPT), "--bereich", bereich], cwd=tmp_path,
                       capture_output=True, text=True, encoding="utf-8",
                       timeout=300, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def test_schrumpf_rot_und_mit_ausnahme_gruen(tmp_path):
    basis = _basis(tmp_path, {"scripts/beispiel.py": 200})
    bereich = _pr(tmp_path, basis, lambda: _schreibe(tmp_path, "scripts/beispiel.py", 80))
    rc, aus = _lauf(tmp_path, bereich)
    assert rc == 1 and "scripts/beispiel.py" in aus and "200" in aus and "80" in aus
    assert "Schrumpf-gewollt:" in aus
    _git(tmp_path, "reset", "-q", "--hard", basis)
    bereich = _pr(tmp_path, basis, lambda: _schreibe(tmp_path, "scripts/beispiel.py", 80),
                  "Rueckbau\n\nSchrumpf-gewollt: scripts/beispiel.py · Rückbau")
    rc, aus = _lauf(tmp_path, bereich)
    assert rc == 0 and "Ausnahme genutzt: scripts/beispiel.py" in aus and "Rückbau" in aus


def test_loeschen_rot_verschieben_gruen(tmp_path):
    basis = _basis(tmp_path, {"scripts/alt.py": 150})
    bereich = _pr(tmp_path, basis, lambda: (tmp_path / "scripts/alt.py").unlink())
    rc, aus = _lauf(tmp_path, bereich)
    assert rc == 1 and "scripts/alt.py" in aus and "150" in aus
    _git(tmp_path, "reset", "-q", "--hard", basis)
    (tmp_path / "andere").mkdir()
    bereich = _pr(tmp_path, basis, lambda: _git(tmp_path, "mv", "scripts/alt.py", "andere/alt.py"))
    rc, aus = _lauf(tmp_path, bereich)
    assert rc == 0, aus


def test_schwelle_genau(tmp_path):
    basis = _basis(tmp_path, {"a.py": 200, "b.py": 200, "c.py": 90})

    def aendern():
        _schreibe(tmp_path, "a.py", 101)
        _schreibe(tmp_path, "b.py", 99)
        _schreibe(tmp_path, "c.py", 10)
    rc, aus = _lauf(tmp_path, _pr(tmp_path, basis, aendern))
    assert rc == 1 and "b.py" in aus and "a.py" not in aus and "c.py" not in aus


def test_umfang_bauplan_gruen_regeldatei_rot(tmp_path):
    bauplan = f"{_REL_VORHABEN}/bauplaene/BAUPLAN_x.md"
    basis = _basis(tmp_path, {bauplan: 1300, "regeln/bei-scope/regel_scope_control.md": 200})
    bereich = _pr(tmp_path, basis, lambda: _schreibe(tmp_path, bauplan, 400))
    assert _lauf(tmp_path, bereich)[0] == 0
    _git(tmp_path, "reset", "-q", "--hard", basis)
    bereich = _pr(tmp_path, basis, lambda: _schreibe(tmp_path, "regeln/bei-scope/regel_scope_control.md", 90))
    rc, aus = _lauf(tmp_path, bereich)
    assert rc == 1 and "regeln/bei-scope/regel_scope_control.md" in aus


def test_git_fehler_ist_rot(tmp_path):
    rc, aus = _lauf(tmp_path, "a..b")
    assert rc == 1 and "fail-closed" in aus


@pytest.mark.parametrize("fall", ["schrumpf", "loeschen", "verschieben", "ausnahme", "neu"])
def test_ohne_index_gleicher_schrumpf_wie_index_ohne_spuren(tmp_path, fall):
    basis = _basis(tmp_path, {"alt.py": 200})
    if fall == "loeschen":
        (tmp_path / "alt.py").unlink()
    elif fall == "verschieben":
        _git(tmp_path, "mv", "alt.py", "neu.py")
    elif fall == "neu":
        _schreibe(tmp_path, "neu.py", 80)
    else:
        _schreibe(tmp_path, "alt.py", 80)
    _git(tmp_path, "add", "-A")
    nachricht = "Probe"
    if fall == "ausnahme":
        nachricht += "\n\nSchrumpf-gewollt: alt.py · Probe"
    _git(tmp_path, "commit", "-m", nachricht)
    kopf = _git(tmp_path, "rev-parse", "HEAD")
    bereich = f"{basis}..{kopf}"
    vorher = _git(tmp_path, "ls-files", "--stage")
    # V1: Huelle prueft bewusst den neuen Schalter gegen den CI-Aufruf im selben echten Repo.
    # H6: 300 s wie die Ticket-Testhelfer; ein haengender Prozess faellt rot aus, keine Eingabe.
    p = subprocess.run([sys.executable, "-X", "utf8", str(SKRIPT), "--bereich", bereich,
                        "--ohne-index"], cwd=tmp_path, capture_output=True, text=True,
                       encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    assert _git(tmp_path, "rev-parse", "HEAD") == kopf
    assert _git(tmp_path, "ls-files", "--stage") == vorher
    _git(tmp_path, "reset", "--soft", basis)
    rc, aus = _lauf(tmp_path, bereich)
    assert (p.returncode, p.stdout + p.stderr) == (rc, aus)
    assert rc == (1 if fall in ("schrumpf", "loeschen") else 0)
