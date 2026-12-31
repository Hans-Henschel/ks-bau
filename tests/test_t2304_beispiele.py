"""Beispiele zur Abnahme, Ticket #2304 (Welle W1 Befund-Akten-Schutz, SYS-MERGE-RUND-01).

Quelle: `<Vorhaben>/bau-system/2304-merge-rund/BAUPLAN_SYS-MERGE-RUND-01_W1-Befund-Akten-Schutz.md`,
Karte W1 (Beispiele zur Abnahme) und Ebene B (Etappen E1-E3, Beispiel-Zuordnung).
Geschrieben vor dem Bau gegen die geplante Schnittstelle; heute duerfen Tests rot sein.

Beispiel 1 und 2: `scripts/befunde_schutz.py` (E1, Job `ks-papier`): Befund-Pfade -> `check` + Testdateien,
andere Pfade -> `entfaellt`; Befund-PRs bleiben fuer `ci_nur_docs.py` `nur_docs=true` (Wegwerf-Repo mit der
echten `scripts/code_eingang_docs.json`).
Beispiel 3: Rebase mit der echten `.gitattributes` (E3): kein `merge=union` mehr, Konflikt sichtbar.
Beispiel 4 und 5: `befunde.marker_fehler(basis)` (E2), Marker-Zeile trifft, Prosa-Erwaehnung nicht.
Beispiel 6 ist ein Lauf von Hand (kein Test): `python scripts/befunde.py check` und
`python -m pytest tests/test_t2019_beispiele.py tests/test_beispiele_sys_landeakte_01.py
tests/test_t2304_beispiele.py tests/test_akten_union.py -q` auf main nach PR #2309.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1-3 pruefen echtes git im Wegwerf-Repo (ci_nur_docs.py ueber Git-Diff, Rebase-Konflikt, check-attr); eine Attrappe belegte die Git-Grenze nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import befunde
import ci_nur_docs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

GIT_ZEITGRENZE_S = 120
MEMO_AKTEN = (
    f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md",
    f"{_REL_BEFUNDE}/MEMO_Bau-Fehlerbilder.md",
    f"{_REL_BEFUNDE}/MEMO_Graph-Betriebsbefunde.md",
    f"{_REL_BEFUNDE}/MEMO_Ticketweg-Befunde.md",
    f"{_REL_BEFUNDE}/MEMO_Fremdrepo-Befunde.md",
)
GRAPH_AKTE = f"{_REL_BEFUNDE}/MEMO_Graph-Betriebsbefunde.md"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true")
    return subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "commit.gpgSign=false",
         "-c", "rerere.enabled=false", "-c", "core.autocrlf=false", *args],
        check=False, cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=GIT_ZEITGRENZE_S)


def _ok(repo: Path, *args: str) -> str:
    result = _git(repo, *args)
    assert result.returncode == 0, (args, result.stdout, result.stderr)
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    _ok(r, "init", "-q", "-b", "main")
    _ok(r, "config", "user.email", "t@example.invalid")
    _ok(r, "config", "user.name", "t")
    (r / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "code_eingang_docs.json", r / "scripts" / "code_eingang_docs.json")
    (r / "docs").mkdir()
    (r / "docs" / "x.md").write_text("eins\n", encoding="utf-8")
    _ok(r, "add", "-A")
    _ok(r, "commit", "-q", "-m", "basis")
    return r


def _aendern(repo: Path, dateien: dict[str, str]) -> None:
    for rel, inhalt in dateien.items():
        pfad = repo / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")
    _ok(repo, "add", "-A")
    _ok(repo, "commit", "-q", "-m", "pr")


def _nur_docs(repo: Path, capsys) -> tuple[int, list[str], str]:
    code = ci_nur_docs.main(["--repo", str(repo), "--pr-basis", "HEAD~1", "--kopf", "HEAD"])
    out = capsys.readouterr()
    return code, out.out.splitlines(), out.err


# --- Beispiel 1 und 2: Befund-Schutz im Job ks-papier (E1) -------------------------------

def _schutz():
    import importlib
    return importlib.import_module("befunde_schutz")


def _marker_akte(tmp_path: Path, monkeypatch, marker: bool) -> None:
    akten = tmp_path / "befunde"
    akten.mkdir()
    text = "# X" + chr(10)*2 + ("<!-- befunde:graph -->" + chr(10) + "Block" if marker else "Nur Prosa.") + chr(10)
    (akten / "MEMO_X.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(befunde, "MARKER_BASIS", akten, raising=False)


def test_beispiel_1_befund_pfad_mit_marker_ist_rot_und_pytest_wird_nicht_gerufen(
        tmp_path, monkeypatch, capsys):
    schutz = _schutz()
    _marker_akte(tmp_path, monkeypatch, marker=True)
    gerufen = []
    code = schutz.lauf([f"{_REL_BEFUNDE}/graph/x.md"], pytest_fn=lambda d: gerufen.append(d) or 0)
    assert code == 2
    assert "befunde_schutz=rot" in capsys.readouterr().out
    assert gerufen == []


def test_beispiel_1_befund_pfad_sauber_ruft_pytest_mit_testdateien(tmp_path, monkeypatch, capsys):
    schutz = _schutz()
    _marker_akte(tmp_path, monkeypatch, marker=False)
    gerufen = []
    code = schutz.lauf([f"{_REL_BEFUNDE}/graph/x.md"], pytest_fn=lambda d: gerufen.append(d) or 0)
    assert code == 0
    assert "befunde_schutz=gruen" in capsys.readouterr().out
    assert len(gerufen) == 1 and tuple(gerufen[0]) == tuple(schutz.TESTDATEIEN)


def test_beispiel_1_umbenennung_nach_befunde_wird_als_befund_pfad_erkannt(repo):
    schutz = _schutz()
    _aendern(repo, {"docs/regeln_alt/y.md": "inhalt" + chr(10)})
    basis = _ok(repo, "rev-parse", "HEAD")
    (repo / _REL_BEFUNDE / "graph").mkdir(parents=True)
    _ok(repo, "mv", "docs/regeln_alt/y.md", f"{_REL_BEFUNDE}/graph/y.md")
    _ok(repo, "commit", "-q", "-m", "umbenannt")
    kopf = _ok(repo, "rev-parse", "HEAD")
    pfade = schutz.geaenderte_pfade(basis, kopf, repo=str(repo))
    assert f"{_REL_BEFUNDE}/graph/y.md" in pfade, pfade
    assert schutz.betrifft_befunde([f"{_REL_BEFUNDE}/graph/y.md"]) is True


def test_beispiel_1_cli_beide_formen_zugleich_ist_fehler(tmp_path):
    liste = tmp_path / "pfade.txt"
    liste.write_text("docs/x.md" + chr(10), encoding="utf-8")
    ergebnis = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "befunde_schutz.py"), "--basis", "a",
         "--kopf", "b", "--dateien", str(liste)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S, check=False)
    assert ergebnis.returncode == 1, (ergebnis.stdout, ergebnis.stderr)
    assert "befunde_schutz=fehler" in ergebnis.stdout + ergebnis.stderr


def test_beispiel_2_gewoehnliche_doku_pfade_entfallen(capsys):
    schutz = _schutz()
    pfade = ["docs/x.md", "docs/rules/y.md"]
    assert schutz.betrifft_befunde(pfade) is False
    gerufen = []
    code = schutz.lauf(pfade, check_fn=lambda: gerufen.append("check") or 0,
                       pytest_fn=lambda d: gerufen.append("pytest") or 0)
    assert code == 0 and gerufen == []
    assert "befunde_schutz=entfaellt" in capsys.readouterr().out


def test_beispiel_2_befund_pr_bleibt_nur_docs(repo, capsys):
    _aendern(repo, {f"{_REL_BEFUNDE}/graph/x.md": "neu" + chr(10)})
    code, zeilen, err = _nur_docs(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=true"], (zeilen, err)


# --- Beispiel 3: kein union mehr, Rebase endet mit Konflikt (E3) -------------------------

def test_beispiel_3_keine_der_fuenf_akten_hat_union():
    papier = Path(os.environ.get("KS_BEFUND_PAPIER") or ROOT)
    ausgabe = _ok(papier, "check-attr", "merge", "--", *MEMO_AKTEN)
    erhalten = {}
    for zeile in ausgabe.splitlines():
        pfad, attribut, wert = zeile.rsplit(": ", 2)
        assert attribut == "merge", zeile
        erhalten[pfad] = wert
    assert erhalten == {pfad: "unspecified" for pfad in MEMO_AKTEN}


def test_beispiel_3_rebase_loeschen_gegen_aendern_endet_mit_konflikt(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _ok(r, "init", "--initial-branch=main")
    _ok(r, "config", "user.name", "Akten-Test")
    _ok(r, "config", "user.email", "akten-test@example.invalid")
    # Nur befunde_schutz --repo setzt KS_BEFUND_PAPIER fuer seine Test-Kinder.
    # Ein geerbtes REPO_ROOT lenkt den normalen Lauf nicht um; Regeln bleiben bytegetreu.
    papier = Path(os.environ.get("KS_BEFUND_PAPIER") or ROOT)
    shutil.copyfile(papier / ".gitattributes", r / ".gitattributes")  # bytegetreu, echte Regeln
    akte = r / GRAPH_AKTE
    akte.parent.mkdir(parents=True)
    kopf = "# Graph\n\n## 1-a · Eins\n\nText eins.\n\n"
    block = "## 2-b · Zwei\n\nzeile eins\nzeile zwei\nzeile drei\n\n"
    rest = "## 3-c · Drei\n\nText drei.\n"
    akte.write_text(kopf + block + rest, encoding="utf-8", newline="\n")
    _ok(r, "add", ".gitattributes", GRAPH_AKTE)
    _ok(r, "commit", "-m", "Basis")
    _ok(r, "switch", "-c", "loescht")
    akte.write_text(kopf + rest, encoding="utf-8", newline="\n")
    _ok(r, "commit", "-am", "A loescht den Block")
    _ok(r, "switch", "main")
    _ok(r, "switch", "-c", "aendert")
    akte.write_text(kopf + block.replace("zeile zwei", "zeile ZWEI geaendert") + rest,
                    encoding="utf-8", newline="\n")
    _ok(r, "commit", "-am", "B aendert im Block")
    _ok(r, "switch", "main")
    _ok(r, "merge", "--ff-only", "loescht")
    _ok(r, "switch", "aendert")
    ergebnis = _git(r, "rebase", "main")
    assert ergebnis.returncode != 0, (ergebnis.stdout, ergebnis.stderr)
    assert GRAPH_AKTE in _ok(r, "ls-files", "--unmerged")


# --- Beispiel 4 und 5: Marker-Schutz (E2) ------------------------------------------------

def test_beispiel_4_marker_zeile_am_zeilenanfang_wird_mit_fundstelle_gemeldet(tmp_path):
    akten = tmp_path / "befunde"
    (akten / "graph").mkdir(parents=True)
    (akten / "MEMO_X.md").write_text("# X\n\n<!-- befunde:graph -->\nBlock\n", encoding="utf-8")
    (akten / "graph" / "x.md").write_text("a\nb\n<!-- /befunde:bilanz -->  \n", encoding="utf-8")
    treffer = befunde.marker_fehler(akten)
    assert any(t.endswith("MEMO_X.md:3") for t in treffer), treffer
    assert any(t.endswith("x.md:3") for t in treffer), treffer
    assert len(treffer) == 2, treffer


def test_beispiel_4_echte_akten_haben_keine_marker_zeile():
    assert befunde.marker_fehler(Path(_ort_wurzeln.papier_basis()) / _REL_BEFUNDE) == []


def test_beispiel_5_marker_nur_im_fliesstext_bleibt_gruen(tmp_path):
    akten = tmp_path / "befunde"
    akten.mkdir()
    (akten / "MEMO_X.md").write_text(
        "# X\n\nDer Marker `<!-- befunde:graph -->` steht nur in der Prosa.\n"
        "Auch eingerueckt: <!-- befunde:bilanz --> und danach Text.\n"
        "    <!-- befunde:bauarten -->\n",
        encoding="utf-8")
    assert befunde.marker_fehler(akten) == []


# --- Beispiel 4 und 5 ueber `check` (E2, Schnittstelle: Modul-Konstante MARKER_BASIS) -----
# `check` prueft die uebrigen Akten ueber KS_BEFUNDE_DIR (conftest: gruene Kopien); die
# Marker-Suche liest dagegen MARKER_BASIS (Default: echter Ordner <Befunde>/). Darum
# wird nur MARKER_BASIS auf tmp gelenkt; die uebrigen Pruefungen bleiben gruen.

def _check(capsys) -> tuple[int, str]:
    try:
        code = befunde.main(["check"])
    except SystemExit as exc:
        code = exc.code
    return int(code or 0), capsys.readouterr().out


def test_beispiel_4_check_endet_mit_exit_2_und_nennt_datei_zeile(tmp_path, monkeypatch, capsys):
    akten = tmp_path / "befunde"
    akten.mkdir()
    (akten / "MEMO_X.md").write_text("# X\n\n<!-- befunde:graph -->\nBlock\n", encoding="utf-8")
    monkeypatch.setattr(befunde, "MARKER_BASIS", akten, raising=False)
    code, ausgabe = _check(capsys)
    assert code == 2, ausgabe
    assert "MEMO_X.md:3" in ausgabe, ausgabe


def test_beispiel_5_check_meldet_keinen_marker_bei_fliesstext(tmp_path, monkeypatch, capsys):
    akten = tmp_path / "befunde"
    akten.mkdir()
    (akten / "MEMO_X.md").write_text(
        "# X\n\nDer Marker `<!-- befunde:graph -->` steht nur in der Prosa.\n", encoding="utf-8")
    monkeypatch.setattr(befunde, "MARKER_BASIS", akten, raising=False)
    code, ausgabe = _check(capsys)
    assert "MEMO_X.md" not in ausgabe, ausgabe
    assert code == 0, ausgabe
