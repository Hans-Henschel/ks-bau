"""E25 (#4260): "verschoben, unveraendert" - Merkmal und Anschluss an fuenf Wachen, die 14 Beispiele.

Echtes Git in `tmp_path`; nur `reprocheck` (Rot-Tor) ist an der Aussengrenze ein Fake.
Naechstliegende vorhandene Tests (Suchbeleg: grep `rot_vor_gruen|ci_testliste|fenster_pruefung|schrumpf_pruefung|
testgate_klassen` in tests/): test_rot_vor_gruen.py (Fixture `world`, `head`, `invoke`), test_ci_testliste_vergleich.py,
test_testgate_klassen_schwer.py, test_fenster_pruefung.py, test_schrumpf_pruefung.py. Sie kennen keinen Umzug von
Funktionen; nur diese Datei faengt, dass ein unveraenderter Umzug nicht als neu, verschwunden oder geschrumpft gilt
und dass eine Kopie, eine geaenderte Funktion oder ein Hilfsdatei-Umbau weiter rot bleiben.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testliste_vergleich as civ
import fenster_pruefung as fp
import rot_vor_gruen as rv
import schrumpf_pruefung as sp
import testgate_klassen as tk
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "Echte Wegwerf-Git-Repos in tmp_path: das Merkmal liest Git (cat-file, ls-tree) und die Wachen "
        "vergleichen echte Staende; ein gefaelschtes Git waere schein-gruen."
    ),
    zustaendig="#4260",
)

# 60 s je Kindprozess (H6): grosszuegig fuer kleine lokale Git- und Fake-Aufrufe; ueberschritten faellt der
# Test, nicht die Produktions-Pruefung.
CHILD_TIMEOUT_S = 60


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
        encoding="utf-8", stdin=subprocess.DEVNULL, timeout=CHILD_TIMEOUT_S, **verborgen_kwargs(),
    ).stdout.strip()


def neues_repo(pfad):
    pfad.mkdir(parents=True)
    git(pfad, "init", "-q")
    git(pfad, "config", "user.name", "Test")
    git(pfad, "config", "user.email", "test@example.invalid")
    git(pfad, "config", "commit.gpgsign", "false")
    return pfad


def schreibe(repo, dateien, loeschen=()):
    for rel in loeschen:
        (repo / rel).unlink()
    for rel, text in dateien.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def commit(repo, dateien, loeschen=(), nachricht="c"):
    schreibe(repo, dateien, loeschen)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", nachricht)
    return git(repo, "rev-parse", "HEAD")


def fuell(name, n=30):
    """Eigene Kommentarzeilen je Datei: Git paart so keine Umzuege/Kopien (aendert keinen Funktions-Hash)."""
    return "".join(f"# {hashlib.sha1(f'{name}-{i}'.encode()).hexdigest()}\n" for i in range(n))


KOPF_IMPORT = "from pkg import core\n\n\n"
FUNKTIONEN = {
    "add_one": "def test_add_one():\n    assert core.add(1, 0) == 1\n",
    "add_two": "def test_add_two():\n    assert core.add(1, 1) == 2\n",
    "add_big": "def test_add_big():\n    assert core.add(10**6, 1) == 10**6 + 1\n",
    "mul_one": "def test_mul_one():\n    assert core.mul(1, 1) == 1\n",
    "sub_move": "def test_sub_move():\n    assert core.sub(2, 1) == 1\n",
    "sub_keep": "def test_sub_keep():\n    assert core.sub(3, 1) == 2\n",
    "move_alt": "def test_move_changed():\n    assert core.add(2, 2) == 4\n",
    "move_neu": "def test_move_changed():\n    assert core.add(2, 2) == 4 and True\n",
    "new": "def test_new():\n    assert core.add(0, 0) == 0\n",
}


def tdatei(tag, *namen):
    return KOPF_IMPORT + "\n\n".join(FUNKTIONEN[n] for n in namen) + "\n" + fuell(tag)


CORE = "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n\n\ndef sub(a, b):\n    return a - b\n"


def std_basis(mit_d1=True):
    d = {"pkg/core.py": CORE, "app.py": "value = 0\n",
         "tests/test_a.py": tdatei("a", "add_one", "add_two"),
         "tests/test_big.py": tdatei("big", "add_big", "mul_one"),
         "tests/test_c1.py": tdatei("c1", "sub_move", "sub_keep")}
    if mit_d1:
        d["tests/test_d1.py"] = tdatei("d1", "move_alt")
    return d


def std_kopf(d2=True, n=True, mit_d1=True):
    """Kopf-Dateien und Loeschungen der Standard-Welt."""
    d = {"app.py": "value = 1\n",
         "tests/test_a_renamed.py": tdatei("a", "add_one", "add_two"),
         "tests/test_big_add.py": tdatei("big_add", "add_big"),
         "tests/test_big_mul.py": tdatei("big_mul", "mul_one"),
         "tests/test_c1.py": tdatei("c1k", "sub_keep"),
         "tests/test_c2.py": tdatei("c2", "sub_move")}
    loeschen = ["tests/test_a.py", "tests/test_big.py"]
    if d2:
        d["tests/test_d2.py"] = tdatei("d2", "move_neu")
        loeschen.append("tests/test_d1.py")
    if n:
        d["tests/test_n.py"] = tdatei("n", "new")
    return d, loeschen


def std_welt(tmp_path, name="repo", d2=True, n=True, mit_d1=True):
    repo = neues_repo(tmp_path / name)
    basis = commit(repo, std_basis(mit_d1), nachricht="basis")
    dateien, loeschen = std_kopf(d2, n, mit_d1)
    kopf = commit(repo, dateien, loeschen, nachricht="kopf")
    return repo, basis, kopf


# ---------------------------------------------------------------------------------------------
# E25.1 Merkmal
# ---------------------------------------------------------------------------------------------
UMZUEGE_BEISPIEL_1 = {
    "tests/test_a_renamed.py::test_add_one": "tests/test_a.py::test_add_one",
    "tests/test_a_renamed.py::test_add_two": "tests/test_a.py::test_add_two",
    "tests/test_big_add.py::test_add_big": "tests/test_big.py::test_add_big",
    "tests/test_big_mul.py::test_mul_one": "tests/test_big.py::test_mul_one",
    "tests/test_c2.py::test_sub_move": "tests/test_c1.py::test_sub_move",
}


def test_beispiel_1_merkmal_erkennt_umbenennung_split_umzug(tmp_path):
    import verschiebung_erkennen as ve
    repo, basis, kopf = std_welt(tmp_path)
    namen = git(repo, "diff", "-M", "--name-status", basis, kopf).splitlines()
    assert [z for z in namen if z.startswith("R")] == ["R100\ttests/test_a.py\ttests/test_a_renamed.py"]
    erg = ve.verschoben(ve.lies_funktionen(repo, ve.Ref(basis)), ve.lies_funktionen(repo, ve.Ref(kopf)))
    for neu, alt in UMZUEGE_BEISPIEL_1.items():
        assert erg.kopf_zu_basis[neu] == alt
        assert erg.umzuege[neu] == alt
    for nicht in ("tests/test_d2.py::test_move_changed", "tests/test_n.py::test_new"):
        assert nicht not in erg.kopf_zu_basis and nicht not in erg.umzuege
    assert set(erg.umzuege) == set(UMZUEGE_BEISPIEL_1)


def test_beispiel_2_pytest_id_wird_auf_funktion_abgebildet():
    import verschiebung_erkennen as ve
    assert ve.funktion_der_id("tests/test_p.py::test_x[1-a]") == "tests/test_p.py::test_x"
    assert ve.funktion_der_id("tests/test_k.py::TestK::test_y[p::q]") == "tests/test_k.py::TestK::test_y"
    assert ve.funktion_der_id("tests/test_k.py::TestK::test_z") == "tests/test_k.py::TestK::test_z"
    assert ve.parameter_teil("tests/test_k.py::TestK::test_y[p::q]") == "[p::q]"


def _schnappschuss(repo):
    baum = {str(p.relative_to(repo)): p.read_bytes() for p in sorted(repo.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(repo).parts}
    return git(repo, "status", "--porcelain"), baum, (repo / ".git" / "index").read_bytes()


def test_beispiel_3_index_und_arbeitsbaum_als_kopf_ohne_checkout(tmp_path):
    import verschiebung_erkennen as ve
    repo = neues_repo(tmp_path / "repo")
    basis_dateien = std_basis()
    basis_dateien["tests/test_u1.py"] = tdatei("u1", "sub_move")
    commit(repo, basis_dateien, nachricht="basis")
    dateien, loeschen = std_kopf()
    schreibe(repo, dateien, loeschen)
    (repo / "tests" / "test_u1.py").unlink()
    git(repo, "add", "-A")                      # Kopf nur im Index, kein Commit
    (repo / "tests" / "test_u2.py").write_text(tdatei("u2", "sub_move"), encoding="utf-8")
    vorher = _schnappschuss(repo)
    index = ve.verschoben_stand(repo, ve.Ref("HEAD"), ve.INDEX)
    baum = ve.verschoben_stand(repo, ve.Ref("HEAD"), ve.ARBEITSBAUM)
    assert _schnappschuss(repo) == vorher
    # test_sub_move stand in c1 und u1 (beide weg): ein Ursprung je Kopf-Schluessel, Sortier-Reihenfolge.
    assert index.umzuege == UMZUEGE_BEISPIEL_1
    assert baum.umzuege == UMZUEGE_BEISPIEL_1 | {"tests/test_u2.py::test_sub_move": "tests/test_u1.py::test_sub_move"}
    assert "tests/test_u2.py::test_sub_move" not in index.kopf_zu_basis


def test_beispiel_4_unlesbare_datei_gilt_nie_als_verschoben(tmp_path):
    import verschiebung_erkennen as ve
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, {"tests/test_f.py": tdatei("f", "sub_move")})
    kopf = commit(repo, {"tests/test_bad.py": KOPF_IMPORT + FUNKTIONEN["sub_move"] + "def kaputt(:\n"},
                  loeschen=["tests/test_f.py"])
    erg = ve.verschoben_stand(repo, ve.Ref(basis), ve.Ref(kopf))
    assert "tests/test_bad.py" in erg.unlesbar
    assert erg.umzuege == {} and erg.kopf_zu_basis == {}
    assert "tests/test_bad.py" in ve.lies_funktionen(repo, ve.Ref(kopf)).unlesbar


# ---------------------------------------------------------------------------------------------
# E25.2 Rot-Tor (nur `reprocheck` ist ein Fake)
# ---------------------------------------------------------------------------------------------
FAKE = (
    "import json, os, sys\n"
    "a = sys.argv[1:]\n"
    "file = a[a.index('--test-file') + 1]\n"
    "with open(os.environ['FAKE_LOG'], 'a', encoding='utf-8') as f:\n"
    " f.write(json.dumps({'file': file}) + '\\n')\n"
    "mode = os.environ.get('FAKE_MODE', 'by_file')\n"
    "if mode == 'second_head_red' and 'b_' in file:\n mode = 'head_red'\n"
    "v = 'VERIFIED' if 'red' in file else 'NOT-REPRODUCED'\n"
    "b = {'exitCode': int(v != 'NOT-REPRODUCED'), 'timedOut': False,\n"
    " 'outputTail': '1 failed in 0.01s' if v == 'VERIFIED' else '1 passed in 0.01s'}\n"
    "h = {'exitCode': 0, 'timedOut': False, 'outputTail': '1 passed in 0.01s'}\n"
    "if mode == 'head_red':\n h['exitCode'] = 1\n"
    "print(json.dumps({'verdict': v, 'base': b, 'head': h}))\n"
    "sys.exit(0 if v == 'VERIFIED' else 1)\n"
)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    programm = tmp_path / "fake_reprocheck.py"
    programm.write_text(FAKE, encoding="utf-8")
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("KS_REPROCHECK", str(programm))
    monkeypatch.setenv("FAKE_LOG", str(log))
    return log


def aufrufe(log):
    return [json.loads(z)["file"] for z in log.read_text().splitlines()] if log.exists() else []


def rot_tor(repo, basis, kopf, capsys, *extra):
    code = rv.main(["--repo", str(repo), "--base", basis, "--head", kopf, "--json", *extra])
    return code, json.loads(capsys.readouterr().out)["message"]


def nur_a_ist_r100(repo, basis, kopf):
    zeilen = git(repo, "diff", "--name-status", "-M", "-C", "--find-copies-harder", basis, kopf).splitlines()
    assert [z for z in zeilen if z[0] in "RC"] == ["R100\ttests/test_a.py\ttests/test_a_renamed.py"]


def test_beispiel_5_rot_tor_nur_verschobene_tests_kein_reprocheck_aufruf(tmp_path, fake, capsys):
    repo, basis, kopf = std_welt(tmp_path, d2=False, n=False)
    nur_a_ist_r100(repo, basis, kopf)
    code, meldung = rot_tor(repo, basis, kopf, capsys)
    assert code == 2
    assert meldung.startswith("kein neuer Test")
    assert "3 verschobene unveraenderte Tests uebersprungen" in meldung
    assert aufrufe(fake) == []


def test_beispiel_6_rot_tor_gemischt_prueft_nur_datei_mit_neuem_test(tmp_path, fake, capsys):
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, std_basis(), nachricht="basis")
    dateien, loeschen = std_kopf(d2=False, n=False)
    dateien["tests/test_zz_red.py"] = KOPF_IMPORT + "def test_zz_bug():\n    assert core.add(0, 1) == 1\n" + fuell("zz")
    kopf = commit(repo, dateien, loeschen, nachricht="kopf")
    code, meldung = rot_tor(repo, basis, kopf, capsys)
    assert code == 0, meldung
    assert aufrufe(fake) == ["tests/test_zz_red.py"]
    fake.unlink()
    # Gegenprobe: eine Kopie (Ursprung bleibt in tests/test_c1.py) ist kein Umzug und bleibt Kandidat.
    repo2 = neues_repo(tmp_path / "repo2")
    basis2 = commit(repo2, std_basis(), nachricht="basis")
    dateien2, loeschen2 = std_kopf(d2=False, n=False)
    dateien2["tests/test_copy_red.py"] = tdatei("copy", "sub_keep")
    kopf2 = commit(repo2, dateien2, loeschen2, nachricht="kopf")
    code, meldung = rot_tor(repo2, basis2, kopf2, capsys)
    assert code == 0, meldung
    assert aufrufe(fake) == ["tests/test_copy_red.py"]


def test_beispiel_7_rot_tor_endet_beim_ersten_verified_in_pfad_reihenfolge(tmp_path, fake, capsys):
    for name, reihenfolge in (("vor", ("a", "b")), ("rueck", ("b", "a"))):
        fake.unlink(missing_ok=True)
        repo = neues_repo(tmp_path / name)
        basis = commit(repo, {"app.py": "value = 0\n"}, nachricht="basis")
        for tag in reihenfolge:
            kopf = commit(repo, {f"tests/test_{tag}_red.py": f"def test_{tag}_bug():\n    assert True\n",
                                 "app.py": "value = 1\n"}, nachricht=f"datei {tag}")
        code, meldung = rot_tor(repo, basis, kopf, capsys)
        assert code == 0, meldung
        assert aufrufe(fake) == ["tests/test_a_red.py"]
        assert "1 Datei(en) geprueft, 1 nach dem ersten Beleg nicht mehr geprueft" in meldung


def test_beispiel_8_rot_tor_umzug_mit_geaendertem_rumpf_bleibt_neu(tmp_path, fake, capsys):
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, {"app.py": "value = 0\n", "pkg/core.py": CORE,
                          "tests/test_d1.py": tdatei("d1", "move_alt")}, nachricht="basis")
    kopf = commit(repo, {"app.py": "value = 1\n", "tests/test_d2.py": tdatei("d2", "move_neu")},
                  loeschen=["tests/test_d1.py"], nachricht="kopf")
    zeilen = git(repo, "diff", "-M", "-C", "--find-copies-harder", "--name-status", basis, kopf).splitlines()
    assert sorted(z[0] for z in zeilen if z[0] in "ADRC") == ["A", "D"] and not any(z[0] in "RC" for z in zeilen)
    code, meldung = rot_tor(repo, basis, kopf, capsys)
    assert code == 2
    assert "nicht rot auf der Basis" in meldung and "uebersprungen" not in meldung
    assert aufrufe(fake) == ["tests/test_d2.py"]


def test_rot_tor_unpruefbare_umzugsdatei_vor_beweisdatei_gefiltert(tmp_path, fake, capsys, monkeypatch):
    # Ticket #4260, Ziel 1: eine nicht pruefbare Datei, die als echter Umzug herausfaellt, kippt den Lauf
    # nicht mehr (alter Stand: Exit 3 nach 1 Aufruf fuer die Umzugsdatei). Fake wie second_head_red.
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, {"app.py": "value = 0\n", "pkg/core.py": CORE,
                          "tests/test_c1.py": tdatei("c1", "sub_move", "sub_keep")}, nachricht="basis")
    kopf = commit(repo, {"app.py": "value = 1\n",
                         "tests/test_c1.py": tdatei("c1k", "sub_keep"),
                         "tests/test_b_moved.py": tdatei("bm", "sub_move"),
                         "tests/test_c_red.py": KOPF_IMPORT + "def test_neu_bug():\n    assert True\n" + fuell("cr")},
                  nachricht="kopf")
    monkeypatch.setenv("FAKE_MODE", "second_head_red")
    code, meldung = rot_tor(repo, basis, kopf, capsys)
    assert code == 0, meldung
    assert aufrufe(fake) == ["tests/test_c_red.py"]


# ---------------------------------------------------------------------------------------------
# E25.3 Testliste
# ---------------------------------------------------------------------------------------------
def liste(pfad, ids):
    pfad.write_text("\n".join(ids) + "\n", encoding="utf-8")
    return str(pfad)


def vergleich(repo, basis, kopf, basis_ids, kopf_ids, tmp_path, capsys):
    code = civ.main(["--basis-liste", liste(tmp_path / "basis.txt", basis_ids),
                     "--kopf-liste", liste(tmp_path / "kopf.txt", kopf_ids),
                     "--basis", basis, "--kopf", kopf, "--repo", str(repo)])
    cap = capsys.readouterr()
    return code, cap.out + cap.err


def test_beispiel_9_testliste_verschoben_gilt_nicht_als_verschwunden(tmp_path, capsys):
    repo, basis, kopf = std_welt(tmp_path, d2=False, n=False, mit_d1=False)
    code, aus = vergleich(
        repo, basis, kopf,
        ["tests/test_a.py::test_add_one", "tests/test_a.py::test_add_two", "tests/test_big.py::test_add_big",
         "tests/test_big.py::test_mul_one", "tests/test_c1.py::test_sub_move", "tests/test_c1.py::test_sub_keep"],
        ["tests/test_a_renamed.py::test_add_one", "tests/test_a_renamed.py::test_add_two",
         "tests/test_big_add.py::test_add_big", "tests/test_big_mul.py::test_mul_one",
         "tests/test_c2.py::test_sub_move", "tests/test_c1.py::test_sub_keep"], tmp_path, capsys)
    assert code == 0, aus
    assert "Testlisten-Vergleich gruen" in aus and "5 verschoben" in aus
    assert "Test verschwunden ohne Abmeldung" not in aus


def test_beispiel_10_testliste_echt_weg_und_geaenderter_umzug_bleiben_rot(tmp_path, capsys):
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, {"pkg/core.py": CORE,
                          "tests/test_k.py": tdatei("k", "sub_keep", "sub_move"),
                          "tests/test_d1.py": tdatei("d1", "move_alt")}, nachricht="basis")
    kopf = commit(repo, {"tests/test_k.py": tdatei("kk", "sub_move"),
                         "tests/test_d2.py": tdatei("d2", "move_neu")}, loeschen=["tests/test_d1.py"],
                  nachricht="kopf")
    code, aus = vergleich(
        repo, basis, kopf,
        ["tests/test_k.py::test_sub_keep", "tests/test_k.py::test_sub_move", "tests/test_d1.py::test_move_changed"],
        ["tests/test_k.py::test_sub_move", "tests/test_d2.py::test_move_changed"], tmp_path, capsys)
    assert code == 1, aus
    verschwunden = [z for z in aus.splitlines() if "Test verschwunden ohne Abmeldung" in z]
    assert len(verschwunden) == 2
    assert any("tests/test_k.py::test_sub_keep" in z for z in verschwunden)
    assert any("tests/test_d1.py::test_move_changed" in z for z in verschwunden)


PARAM_TEST = ('import pytest\n\nPARAMS = {params}\n\n\n@pytest.mark.parametrize("v", PARAMS)\n'
              "def test_x(v):\n    assert v\n")


def test_beispiel_11_testliste_fehlender_parameter_bleibt_verschwunden(tmp_path, capsys):
    repo = neues_repo(tmp_path / "repo")
    basis = commit(repo, {"tests/test_p.py": PARAM_TEST.format(params="[1, 2]") + fuell("p")}, nachricht="basis")
    kopf = commit(repo, {"tests/test_q.py": PARAM_TEST.format(params="[1]") + fuell("q")},
                  loeschen=["tests/test_p.py"], nachricht="kopf")
    code, aus = vergleich(repo, basis, kopf, ["tests/test_p.py::test_x[1]", "tests/test_p.py::test_x[2]"],
                          ["tests/test_q.py::test_x[1]"], tmp_path, capsys)
    assert code == 1, aus
    assert any("Test verschwunden ohne Abmeldung" in z and "tests/test_p.py::test_x[2]" in z
               for z in aus.splitlines())
    assert "verschoben: tests.test_p::test_x[1]" in aus
    # Gegenprobe (verbrauchende Zuordnung): zwei gleiche Basis-Funktionen, nur eine Kopie im Kopf.
    gleich = "def test_x():\n    assert 1 + 1 == 2\n"
    repo2 = neues_repo(tmp_path / "repo2")
    basis2 = commit(repo2, {"tests/test_a.py": gleich + fuell("a"), "tests/test_b.py": gleich + fuell("b")},
                    nachricht="basis")
    kopf2 = commit(repo2, {"tests/test_c.py": gleich + fuell("c")}, loeschen=["tests/test_a.py", "tests/test_b.py"],
                   nachricht="kopf")
    code, aus = vergleich(repo2, basis2, kopf2, ["tests/test_a.py::test_x", "tests/test_b.py::test_x"],
                          ["tests/test_c.py::test_x"], tmp_path, capsys)
    assert code == 1, aus
    assert len([z for z in aus.splitlines() if z.startswith("verschoben: ")]) == 1
    assert len([z for z in aus.splitlines() if "Test verschwunden ohne Abmeldung" in z]) == 1


# ---------------------------------------------------------------------------------------------
# E25.4 Schwer
# ---------------------------------------------------------------------------------------------
MARKE = ('pytestmark = pytest.mark.schwer(warum_nicht_leichter="echter Kindprozess ist der Pruefgegenstand", '
         'zustaendig="#4260")\n')
PROZESS_TEST = ('def test_start():\n    subprocess.run([sys.executable, "-c", "pass"], check=True)\n')
KOPF_IMP = "import subprocess\nimport sys\n\n"


def schwer(repo, basis, capsys):
    code = tk.main(["schwer", "--gegen", basis, "--repo", str(repo)])
    return code, capsys.readouterr().out


def umzug_welt(tmp_path, name, basis_dateien, kopf_dateien, loeschen):
    repo = neues_repo(tmp_path / name)
    basis = commit(repo, basis_dateien, nachricht="basis")
    schreibe(repo, kopf_dateien, loeschen)
    git(repo, "add", "-A")
    return repo, basis


def test_beispiel_12_schwer_verschoben_ohne_marken_verlust_nicht_geprueft(tmp_path, capsys):
    ohne_marke = KOPF_IMP + PROZESS_TEST
    # Hauptfall: unveraenderter Umzug ohne Marke (Altlast) -> nicht als neu geprueft.
    repo, basis = umzug_welt(tmp_path, "r", {"tests/test_proc.py": ohne_marke},
                             {"tests/test_proc_neu.py": ohne_marke}, ["tests/test_proc.py"])
    code, aus = schwer(repo, basis, capsys)
    assert code == 0, aus
    assert "1 verschobene unveraenderte(r) Test(s) nicht als neu geprueft" in aus
    # a: der Ursprung trug eine Datei-Marke, der neue Ort nicht -> Marke schlechter.
    mit_marke = "import pytest\n" + KOPF_IMP + MARKE + "\n" + PROZESS_TEST
    ohne = "import pytest\n" + KOPF_IMP + PROZESS_TEST
    repo, basis = umzug_welt(tmp_path, "a", {"tests/test_proc.py": mit_marke},
                             {"tests/test_proc_neu.py": ohne}, ["tests/test_proc.py"])
    assert schwer(repo, basis, capsys)[0] == 2
    # b: ein echt neuer Test mit Kindprozess ohne Marke bleibt rot.
    repo, basis = umzug_welt(tmp_path, "b", {"tests/test_alt.py": "def test_alt():\n    assert True\n"},
                             {"tests/test_neu.py": ohne_marke}, [])
    assert schwer(repo, basis, capsys)[0] == 2
    # c: Umzug in eine Datei mit zusaetzlichem Import -> wie neu geprueft.
    repo, basis = umzug_welt(tmp_path, "c", {"tests/test_proc.py": ohne_marke},
                             {"tests/test_proc_neu.py": "import os\n" + ohne_marke}, ["tests/test_proc.py"])
    assert schwer(repo, basis, capsys)[0] == 2
    # d: gleich geschriebener relativer Import, anderes aufgeloestes Ziel (b/helper.py startet einen Prozess).
    test_x = "from . import helper\n\n\ndef test_x():\n    assert helper.ok() == 1\n"
    repo, basis = umzug_welt(
        tmp_path, "d",
        {"tests/a/test_x.py": test_x, "tests/a/helper.py": "def ok():\n    return 1\n",
         "tests/b/helper.py": "import subprocess\n\n\ndef ok():\n    subprocess.run(['x'])\n    return 1\n"},
        {"tests/b/test_x.py": test_x}, ["tests/a/test_x.py"])
    assert schwer(repo, basis, capsys)[0] == 2
    # e: Kopie (Ursprung bleibt) wird wie neu geprueft.
    repo, basis = umzug_welt(tmp_path, "e", {"tests/test_orig.py": ohne_marke},
                             {"tests/test_kopie.py": ohne_marke}, [])
    assert schwer(repo, basis, capsys)[0] == 2
    # f: eine erreichbare Importziel-Datei ist im selben PR geaendert (startet den Prozess erst jetzt).
    mit_helfer = "import helper_proc\n\n\ndef test_x():\n    assert helper_proc.go() == 1\n"
    repo, basis = umzug_welt(
        tmp_path, "f", {"tests/test_proc.py": mit_helfer, "tests/helper_proc.py": "def go():\n    return 1\n"},
        {"tests/test_proc_neu.py": mit_helfer,
         "tests/helper_proc.py": "import subprocess\n\n\ndef go():\n    subprocess.run(['x'])\n    return 1\n"},
        ["tests/test_proc.py"])
    assert schwer(repo, basis, capsys)[0] == 2
    # g: zusaetzlicher Code auf Modulebene in der Kopf-Datei, nicht in der Ursprungs-Datei.
    harmlos = "import subprocess\n\n\ndef test_x():\n    assert subprocess.__name__ == 'subprocess'\n"
    repo, basis = umzug_welt(
        tmp_path, "g", {"tests/test_proc.py": harmlos},
        {"tests/test_proc_neu.py": harmlos + "\nsubprocess.run(['x'])\n"}, ["tests/test_proc.py"])
    assert schwer(repo, basis, capsys)[0] == 2


# ---------------------------------------------------------------------------------------------
# E25.5 Fenster
# ---------------------------------------------------------------------------------------------
START = 'def start():\n    subprocess.run(["x"])\n'


def index_welt(tmp_path, monkeypatch, name, basis_dateien, kopf_dateien, loeschen=()):
    """HEAD = Basis, Index = Kopf (Vertrag des Jobs `ks-gate`: `git reset --soft <merge-base>`)."""
    repo = neues_repo(tmp_path / name)
    basis = commit(repo, basis_dateien, nachricht="basis")
    kopf = commit(repo, kopf_dateien, loeschen, nachricht="kopf")
    git(repo, "reset", "-q", "--soft", basis)
    monkeypatch.chdir(repo)
    return f"{basis}..{kopf}"


def test_beispiel_13_fenster_verschobener_aufruf_nicht_gezaehlt(tmp_path, monkeypatch):
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    bereich = index_welt(tmp_path, monkeypatch, "r", {"scripts/a.py": "import subprocess\n\n\n" + START},
                         {"scripts/a.py": kopf_a, "scripts/b.py": "import subprocess\n\n\n" + START})
    rc, aus = fp.pruefe(bereich)
    assert rc == 0, aus
    assert any("1 Stelle(n) als verschoben-unveraendert uebergangen" in z for z in aus)
    # a: der Rumpf ruft zusaetzlich subprocess.Popen ohne Flags -> geaendert, rot.
    geaendert = ('import subprocess\n\n\ndef start():\n    subprocess.run(["x"])\n    subprocess.Popen(["y"])\n')
    bereich = index_welt(tmp_path, monkeypatch, "a", {"scripts/a.py": "import subprocess\n\n\n" + START},
                         {"scripts/a.py": kopf_a, "scripts/b.py": geaendert})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus)
    # b: `subprocess` ist im Ziel anders gebunden als im Ursprung -> bleibt gezaehlt.
    anders = "import subprocess as _sp\nsubprocess = _sp\n\n\n" + START
    bereich = index_welt(tmp_path, monkeypatch, "b", {"scripts/a.py": "import subprocess\n\n\n" + START},
                         {"scripts/a.py": kopf_a, "scripts/b.py": anders})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus)
    # c: Kopie (a.py behaelt die Funktion unveraendert, ist aber sonst geaendert) -> rot.
    a_mit_start = "import subprocess\n\n\n" + START
    bereich = index_welt(tmp_path, monkeypatch, "c", {"scripts/a.py": a_mit_start},
                         {"scripts/a.py": a_mit_start + "\n\ndef weiter():\n    return 2\n",
                          "scripts/b.py": "import subprocess\n\n\n" + START})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus)


def test_fenster_abweichende_konstante_gleich_gebundenes_subprocess_entfaellt(tmp_path, monkeypatch):
    # Runde 3 (E25.5 "Start-Namen der Aufrufe"): nur Start-Namen der Aufrufe zaehlen; eine Modul-Konstante
    # und lokale Variablen mit anderer Bindung in der Ziel-Datei aendern daran nichts.
    start = ('def start():\n    r = subprocess.run([WURZEL])\n    return r.returncode\n')
    bereich = index_welt(
        tmp_path, monkeypatch, "k",
        {"scripts/a.py": "import subprocess\nWURZEL = 'x'\n\n\n" + start},
        {"scripts/a.py": "import subprocess\n\n\ndef rest():\n    return 1\n",
         "scripts/b.py": "import subprocess\nWURZEL = 'y'\n\n\n" + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 0, aus
    assert any("1 Stelle(n) als verschoben-unveraendert uebergangen" in z for z in aus)


def test_fenster_anders_gebundener_helfer_ohne_prozessstart_zaehlt_nicht(tmp_path, monkeypatch):
    # Runde 4 (E25.5): verglichen werden nur die Start-Namen der Prozessstart-Aufrufe. Die umgezogene Funktion
    # ruft subprocess.run (gleich gebunden) und `_block` (Helfer ohne Prozessstart, im Ziel anders importiert).
    start = 'def start():\n    _block()\n    subprocess.run(["x"])\n'
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    bereich = index_welt(
        tmp_path, monkeypatch, "h",
        {"scripts/a.py": "import subprocess\nfrom helfer import _block\n\n\n" + start},
        {"scripts/a.py": kopf_a,
         "scripts/b.py": "import subprocess\nfrom anderer import _block\n\n\n" + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 0, aus
    assert any("1 Stelle(n) als verschoben-unveraendert uebergangen" in z for z in aus)
    # Gegenprobe: `subprocess` selbst ist im Ziel anders gebunden -> bleibt gezaehlt.
    bereich = index_welt(
        tmp_path, monkeypatch, "h2",
        {"scripts/a.py": "import subprocess\nfrom helfer import _block\n\n\n" + start},
        {"scripts/a.py": kopf_a,
         "scripts/b.py": "import subprocess as _sp\nsubprocess = _sp\nfrom helfer import _block\n\n\n" + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus)


def test_fenster_innere_zuweisung_verdeckt_modul_bindung_nicht(tmp_path, monkeypatch):
    # Runde 7 (Audit-Einwand): eine unbenutzte innere Funktion, die `subprocess = None` zuweist, macht
    # `subprocess` nicht zum lokalen Namen der umgezogenen Funktion; Ursprung `import harmless as subprocess`,
    # Ziel `import subprocess` -> Bindung anders, die Stelle bleibt gezaehlt (rot).
    start = ('def start():\n    def _unbenutzt():\n        subprocess = None\n        return subprocess\n'
             '    subprocess.run(["x"])\n')
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    bereich = index_welt(
        tmp_path, monkeypatch, "i",
        {"scripts/a.py": "import harmless as subprocess\n\n\n" + start},
        {"scripts/a.py": kopf_a, "scripts/b.py": "import subprocess\n\n\n" + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus


def test_fenster_annotierter_alias_verdeckt_modul_bindung_nicht(tmp_path, monkeypatch):
    # Runde 8: `run: object = subprocess.run` bindet `run` lokal (AnnAssign); die Modul-Bindung von `subprocess`
    # wechselt von `import harmless as subprocess` zu `import subprocess` -> die Stelle bleibt gezaehlt (rot).
    start = 'def start():\n    run: object = subprocess.run\n    run(["x"])\n'
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    bereich = index_welt(
        tmp_path, monkeypatch, "an",
        {"scripts/a.py": "import harmless as subprocess\n\n\n" + start},
        {"scripts/a.py": kopf_a, "scripts/b.py": "import subprocess\n\n\n" + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus


def test_fenster_tausch_modul_import_und_hilfsfunktions_import_zaehlt(tmp_path, monkeypatch):
    # Runde 8: Ursprung `import harmless as subprocess` auf Modulebene und `import subprocess` in einer
    # Hilfsfunktion, Ziel umgekehrt; `start()` unveraendert -> Modul-Bindung anders, die Stelle bleibt rot.
    start = 'def start():\n    subprocess.run(["x"])\n'
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    ursprung = "import harmless as subprocess\n\n\ndef _h():\n    import subprocess\n    return subprocess\n\n\n"
    ziel = "import subprocess\n\n\ndef _h():\n    import harmless as subprocess\n    return subprocess\n\n\n"
    bereich = index_welt(tmp_path, monkeypatch, "ta", {"scripts/a.py": ursprung + start},
                         {"scripts/a.py": kopf_a, "scripts/b.py": ziel + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus


def test_fenster_mehrfach_gebundener_start_name_vertauschte_reihenfolge_zaehlt(tmp_path, monkeypatch):
    # Runde 9: `subprocess` ist auf Modulebene zweimal gebunden, Ursprung und Ziel in vertauschter Reihenfolge;
    # die wirksame Bindung ist verschieden (die letzte gewinnt) -> mehrfache Bindung gilt nie als gleich, rot.
    start = 'def start():\n    subprocess.run(["x"])\n'
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    ursprung = "import subprocess\nimport harmless as subprocess\n\n\n"
    ziel = "import harmless as subprocess\nimport subprocess\n\n\n"
    bereich = index_welt(tmp_path, monkeypatch, "mb", {"scripts/a.py": ursprung + start},
                         {"scripts/a.py": kopf_a, "scripts/b.py": ziel + start})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus


def test_fenster_klassen_bindung_des_start_namens_zaehlt(tmp_path, monkeypatch):
    # Runde 10: Default-Werte einer Methode werden im Klassenrumpf ausgewertet. Bindet die Ursprungs-Klasse
    # `subprocess` selbst und die Ziel-Klasse nicht (gleicher Modul-Import), ist die Bindung anders -> rot.
    methode = '    def start(self, p=subprocess.run(["x"])):\n        return p\n'
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    ursprung = ("import subprocess\n\n\nclass K:\n    subprocess = SimpleNamespace(run=lambda *a: None)\n\n"
                + methode)
    ziel = "import subprocess\n\n\nclass Z:\n    x = 1\n\n" + methode
    bereich = index_welt(tmp_path, monkeypatch, "kb", {"scripts/a.py": ursprung},
                         {"scripts/a.py": kopf_a, "scripts/b.py": ziel})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus
    # Gegenprobe: keine der Klassen bindet den Namen, gleicher Modul-Import -> entfaellt.
    bereich = index_welt(tmp_path, monkeypatch, "kb2",
                         {"scripts/a.py": "import subprocess\n\n\nclass K:\n    y = 2\n\n" + methode},
                         {"scripts/a.py": kopf_a, "scripts/b.py": ziel})
    rc, aus = fp.pruefe(bereich)
    assert rc == 0, aus
    assert any("1 Stelle(n) als verschoben-unveraendert uebergangen" in z for z in aus)


def test_fenster_unlesbare_basis_datei_des_ziels_ist_kein_umzug(tmp_path, monkeypatch):
    # Runde 8: `scripts/b.py` hat auf der Basis einen Syntaxfehler -> Basis-Inhalt unbekannt, kein Umzug,
    # die Stelle bleibt gezaehlt (rot).
    kopf_a = "import subprocess\n\n\ndef rest():\n    return 1\n"
    bereich = index_welt(
        tmp_path, monkeypatch, "ul",
        {"scripts/a.py": "import subprocess\n\n\n" + START, "scripts/b.py": "def kaputt(:\n"},
        {"scripts/a.py": kopf_a, "scripts/b.py": "import subprocess\n\n\n" + START})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any(z.startswith("ROT: scripts/b.py") for z in aus), aus


# ---------------------------------------------------------------------------------------------
# E25.6 Schrumpf
# ---------------------------------------------------------------------------------------------
def kopfzeilen(n):
    return "".join(f"KONSTANTE_{i} = {i}\n" for i in range(n))


def funktion(name, zeilen=30):
    return f"def {name}():\n" + "".join(f"    {name}_{i} = {i}\n" for i in range(zeilen - 2)) + "    return 1\n"


def schrumpf_welt(tmp_path, monkeypatch, name, basis_dateien, kopf_dateien):
    repo = neues_repo(tmp_path / name)
    basis = commit(repo, basis_dateien, nachricht="basis")
    kopf = commit(repo, kopf_dateien, nachricht="kopf")
    git(repo, "reset", "-q", "--soft", basis)
    monkeypatch.chdir(repo)
    return f"{basis}..{kopf}"


def beide_wege(bereich):
    rc_index, aus_index = sp.pruefe(bereich)
    rc_direkt, aus_direkt = sp.pruefe(bereich, ohne_index=True)
    return (rc_index, aus_index), (rc_direkt, aus_direkt)


def test_beispiel_14_schrumpf_split_gilt_nicht_als_schrumpf(tmp_path, monkeypatch):
    vier = "".join(funktion(f"fn{i}") for i in range(4))
    bereich = schrumpf_welt(tmp_path, monkeypatch, "r", {"scripts/gross.py": kopfzeilen(30) + vier},
                            {"scripts/gross.py": kopfzeilen(20), "scripts/gross_neu.py": vier})
    for rc, aus in beide_wege(bereich):
        assert rc == 0, aus
    # a: die vier Funktionen sind nirgends mehr da -> rot wie bisher.
    bereich = schrumpf_welt(tmp_path, monkeypatch, "a", {"scripts/gross.py": kopfzeilen(30) + vier},
                            {"scripts/gross.py": kopfzeilen(20)})
    for rc, aus in beide_wege(bereich):
        assert rc == 1 and any("schrumpft von 150 auf 20" in z for z in aus)
    # b: zwei gleich-hashende Methoden, nur eine Kopie im Kopf -> nur 30 Zeilen angerechnet (20 + 30 < 75).
    methode = "    def run(self):\n" + "".join(f"        x{i} = {i}\n" for i in range(28)) + "        return 1\n"
    zwei = "class A:\n" + methode + "class B:\n" + methode
    bereich = schrumpf_welt(tmp_path, monkeypatch, "b", {"scripts/gross.py": kopfzeilen(88) + zwei},
                            {"scripts/gross.py": kopfzeilen(20), "scripts/gross_neu.py": "class C:\n" + methode})
    for rc, aus in beide_wege(bereich):
        assert rc == 1 and any("schrumpft von 150 auf 20" in z for z in aus)
    # c: beim Umzug fehlen die 80 Kommentarzeilen (gleicher Hash) -> nur 50 Zeilen angerechnet, 20 + 50 < 75.
    code = "".join(f"    v{i} = {i}\n" for i in range(49))
    lang_mit = "def lang():\n" + "".join(f"    # kommentar {i}\n" for i in range(80)) + code
    bereich = schrumpf_welt(tmp_path, monkeypatch, "c", {"scripts/gross.py": kopfzeilen(20) + lang_mit},
                            {"scripts/gross.py": kopfzeilen(20), "scripts/gross_neu.py": "def lang():\n" + code})
    for rc, aus in beide_wege(bereich):
        assert rc == 1 and any("schrumpft von 150 auf 20" in z for z in aus)
    # d: 80 ersetzte Kommentarzeilen (gleicher Hash, 130 Zeilen) -> auch hier nur die 50 Codezeilen erhalten.
    lang_anders = "def lang():\n" + "".join(f"    # anderer {i}\n" for i in range(80)) + code
    bereich = schrumpf_welt(tmp_path, monkeypatch, "d", {"scripts/gross.py": kopfzeilen(20) + lang_mit},
                            {"scripts/gross.py": kopfzeilen(20), "scripts/gross_neu.py": lang_anders})
    for rc, aus in beide_wege(bereich):
        assert rc == 1 and any("schrumpft von 150 auf 20" in z for z in aus)


def test_schrumpf_duplikat_loeschung_zwilling_im_kopf_zaehlt_nicht_als_schrumpf(tmp_path, monkeypatch):
    # Runde 4 (E25.6 Testgrenze "Duplikat-Loeschung"): `lang()` steht in der Basis in gross.py UND in zweit.py;
    # gross.py verliert sie, der unveraenderte Zwilling in zweit.py bleibt -> kein Schrumpf.
    lang = funktion("lang", 130)
    basis = {"scripts/gross.py": kopfzeilen(20) + lang, "scripts/zweit.py": "ZEIT = 1\n\n" + lang}
    kopf = {"scripts/gross.py": kopfzeilen(20), "scripts/zweit.py": "ZEIT = 2\n\n" + lang}
    bereich = schrumpf_welt(tmp_path, monkeypatch, "z", basis, kopf)
    for rc, aus in beide_wege(bereich):
        assert rc == 0, aus
        assert any("Zeilen als verschoben-unveraendert gerechnet" in z for z in aus)


def test_schrumpf_eine_kopf_fundstelle_deckt_nur_eine_ursprungsdatei(tmp_path, monkeypatch):
    # Runde 6 (E25.6 verbrauchende Zuordnung ueber den ganzen Lauf): zwei Basis-Dateien tragen je dieselbe
    # 130-zeilige Funktion, beide verlieren sie (150 -> 20), nur EINE Ziel-Datei enthaelt sie danach ->
    # genau eine Ursprungsdatei bekommt die Gutschrift, die andere bleibt Schrumpf.
    lang = funktion("lang", 130)
    basis = {"scripts/gross_a.py": kopfzeilen(20) + lang, "scripts/gross_b.py": kopfzeilen(20) + lang}
    kopf = {"scripts/gross_a.py": kopfzeilen(20), "scripts/gross_b.py": kopfzeilen(20), "scripts/ziel.py": lang}
    bereich = schrumpf_welt(tmp_path, monkeypatch, "v", basis, kopf)
    for rc, aus in beide_wege(bereich):
        assert rc == 1, aus
        assert sum("schrumpft von 150 auf 20" in z for z in aus) == 1, aus
        assert sum("Zeilen als verschoben-unveraendert gerechnet" in z for z in aus) == 1, aus
