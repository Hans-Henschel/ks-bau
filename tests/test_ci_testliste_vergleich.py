"""E3b.4b / W-TESTGATE-ABMELDUNG-1 — scripts/ci_testliste_vergleich.py (T9–T16) und
Formtest ks-gate-push.yml (T18).

Listen-Dateien in tmp_path (kein pytest-Lauf im Test); die Abmeldung ist eine
Commit-Zeile `Test-entfernt: <ID oder Testdatei> | <Grund>` in echten Commits
eines `git init` in tmp_path (regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md H1–H6).
"""
from __future__ import annotations

import io
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testliste_vergleich as ctv  # noqa: E402

# H6: Wert 120 s · Quelle: GIT_ZEITGRENZE_S in tests/test_schlank_w2_landung.py ·
# Folge: ein haengender Git-Aufruf endet rot statt nie.
GIT_ZEITGRENZE_S = 120

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte git-Aufrufe (init, commit, log) in tmp_path-Repos; der Commit-Trailer-Vergleich ist ohne echtes Git nicht belegbar",
    zustaendig="ticket-1435")

TESTS_PC = ROOT / ".github" / "workflows" / "ks-tests-pc.yml"
GATE = ROOT / ".github" / "workflows" / "ks-gate-push.yml"
CO = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"

BASIS_IDS = [
    "tests/test_x.py::test_a",
    "tests/test_x.py::TestK::test_y[a-b]",
    "tests/test_x.py::TestK::test_y[c]",
    "tests/test_x.py::test_p[a|b]",
    "tests/test_x.py::test_q[a b]",
    "tests/test_z.py::test_z",
    "tests/test_z.py::test_z2",
]
OHNE_A = [i for i in BASIS_IDS if i != "tests/test_x.py::test_a"]


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S,
                         check=True)
    return out.stdout.strip()


def _liste(pfad: Path, ids) -> Path:
    # Form wie `pytest --collect-only -q`: IDs, Leerzeile, Zusammenfassung.
    pfad.write_text("\n".join(ids) + f"\n\n{len(ids)} tests collected in 0.10s\n",
                    encoding="utf-8")
    return pfad


@pytest.fixture
def welt(tmp_path: Path):
    """Repo mit Abzweigpunkt (tests/test_x.py, tests/test_z.py); `commit()` legt einen
    PR-Commit an (aendert die genannten Dateien) und setzt den Kopf."""
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    (r / "tests").mkdir()
    (r / "tests" / "test_x.py").write_text("# x\n", encoding="utf-8")
    (r / "tests" / "test_z.py").write_text("# z\n", encoding="utf-8")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "basis")
    w = {"repo": r, "basis": _git(r, "rev-parse", "HEAD"), "tmp": tmp_path, "n": 0}
    w["kopf"] = w["basis"]

    def commit(nachricht: str, *dateien: str, loeschen: bool = False) -> str:
        w["n"] += 1
        for d in dateien or ("docs/n.md",):
            p = r / d
            if loeschen:
                p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f"# stand {w['n']}\n", encoding="utf-8")
        msg = tmp_path / f"msg{w['n']}.txt"
        msg.write_text(nachricht, encoding="utf-8")
        _git(r, "add", "-A")
        _git(r, "commit", "-q", "-F", str(msg))
        w["kopf"] = _git(r, "rev-parse", "HEAD")
        return w["kopf"]

    w["commit"] = commit
    return w


def _lauf(welt, capsys, kopf_ids, *, basis_ids=BASIS_IDS):
    t = welt["tmp"]
    code = ctv.main([
        "--repo", str(welt["repo"]), "--basis", welt["basis"], "--kopf", welt["kopf"],
        "--basis-liste", str(_liste(t / "basis.txt", basis_ids)),
        "--kopf-liste", str(_liste(t / "kopf.txt", kopf_ids)),
    ])
    out = capsys.readouterr()
    return code, out.out, out.err


def _nachricht(*zeilen: str) -> str:
    return "Bau\n\nText.\n\n" + "\n".join([*zeilen, CO]) + "\n"


def test_t9_fehlender_test_ohne_abmeldung_ist_rot(welt, capsys, tmp_path, monkeypatch):
    # W13-C1b E3/E5, Hans 2026-12-29: Tests erben kein echtes Actions-Summary.
    assert "GITHUB_STEP_SUMMARY" not in os.environ
    welt["commit"]("Bau ohne Zeile\n", "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, OHNE_A)
    assert code == 1
    assert "Test verschwunden ohne Abmeldung: tests.test_x::test_a" in out
    assert "Test-entfernt: tests/test_x.py::test_a | <Grund>" in out
    assert "Eine ganz geloeschte Testdatei deckt eine Zeile ab" in out
    # W13-C1b E3/E5, Hans 2026-12-29: eine Annotation, alle 12 Verluste im Summary.
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    weg = [f"tests/test_x.py::test_weg_{i}[gr\u00fcn__name__*````]" for i in range(12)]
    code, out, _err = _lauf(welt, capsys, BASIS_IDS, basis_ids=BASIS_IDS + weg)
    assert code == 1
    assert out.count("::warning::") == 1 and "::error::" not in out
    warnung = next(z for z in out.splitlines() if z.startswith("::warning::"))
    assert "12" in warnung and "tests.test_x::test_weg_0" in warnung
    assert warnung.isascii()
    # W13-C1b E3/E5, Hans 2026-12-29: IDs/Kopierzeilen bleiben UTF-8 und woertlich.
    assert weg[0] in out and "gr\u00fcn" in out
    text = summary.read_text(encoding="utf-8")
    for tid in weg:
        assert ctv.junit_id(tid) in text and f"Test-entfernt: {tid} | <Grund>" in text
    zaeune = re.findall(r"^`{3,}$", text, re.MULTILINE)
    assert len(zaeune) == 2 and zaeune[0] == zaeune[1] and len(zaeune[0]) > 4
    assert f"\n{zaeune[0]}\n" in text
    assert text.index(zaeune[0]) < text.index(f"Test-entfernt: {weg[0]} | <Grund>") < text.rindex(zaeune[0])
    # Nicht-UTF-8-Konsole: echter Vergleich darf weder escapen noch abstuerzen.
    puffer = io.BytesIO()
    konsole = io.TextIOWrapper(puffer, encoding="ascii")
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", konsole)
        assert _lauf(welt, capsys, BASIS_IDS, basis_ids=BASIS_IDS + weg)[0] == 1
        konsole.flush()
        assert f"Test-entfernt: {weg[0]} | <Grund>" in puffer.getvalue().decode("utf-8")
    # Optionales Actions-Ziel und Schreibfehler beeinflussen den Fund-Code nicht.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY")
    assert _lauf(welt, capsys, BASIS_IDS, basis_ids=BASIS_IDS + weg)[0] == 1
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path))
    code, out, err = _lauf(welt, capsys, BASIS_IDS, basis_ids=BASIS_IDS + weg)
    assert code == 1 and "nicht beschreibbar" in err


@pytest.mark.parametrize("tid", ["tests/test_x.py::test_a", "tests.test_x::test_a"])
def test_t10_gueltig_abgemeldet_ist_gruen(welt, capsys, tid):
    welt["commit"](_nachricht(f"Test-entfernt: {tid} | Gegenstand entfaellt"), "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, OHNE_A)
    assert code == 0, out
    assert "abgemeldet: tests.test_x::test_a" in out


def test_t10b_abgemeldet_aber_noch_vorhanden_ist_nur_hinweis(welt, capsys):
    welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a | g"), "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, BASIS_IDS)
    assert code == 0, out
    assert "Hinweis: tests.test_x::test_a ist abgemeldet, aber im PR-Kopf noch vorhanden" in out


def test_t11_nur_neue_tests_ist_gruen(welt, capsys):
    welt["commit"]("neu\n", "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, BASIS_IDS + ["tests/test_x.py::test_neu"])
    assert code == 0 and "neu 1, fehlend 0" in out


def test_t12_abbildung_und_pfad_ableitung():
    assert ctv.junit_id("tests/test_x.py::TestK::test_y[a-b]") == "tests.test_x.TestK::test_y[a-b]"
    assert ctv.junit_id("tests/test_x.py::test_y") == "tests.test_x::test_y"
    assert ctv.junit_id("tests/sub/test_q.py::A::B::test_c[x::y]") == "tests.sub.test_q.A.B::test_c[x::y]"
    dateien = {"tests/test_x.py", "tests/test_z.py"}
    for tid in ("tests.test_x::test_y", "tests.test_x.TestK::test_y", "tests.test_x.TestK::test_y[a-b]"):
        assert ctv.testdatei_der_id(tid, dateien) == "tests/test_x.py"
    assert ctv.testdatei_der_id("tests.test_q::test_y", dateien) is None


def test_t12a_trennregel():
    assert ctv.zerlege_zeile("tests/x.py::test_x[a|b] | Grund | mit Strich") == (
        "tests/x.py::test_x[a|b]", "Grund | mit Strich")
    assert ctv.zerlege_zeile("tests/x.py::test_x[a | b] | g") == ("tests/x.py::test_x[a | b]", "g")
    assert ctv.zerlege_zeile("tests/x.py::test_y[a b] | g") == ("tests/x.py::test_y[a b]", "g")
    assert ctv.zerlege_zeile("tests/x.py | weg [alt]") == ("tests/x.py", "weg [alt]")
    for falsch in ("tests/x.py::t", "tests/x.py::t |", "tests/x.py::t | ", "tests/x.py::t[a | b",
                   " | g"):
        with pytest.raises(ValueError):
            ctv.zerlege_zeile(falsch)
    assert ctv.ziel_der_id("tests/x.py") == ("tests/x.py", True)
    assert ctv.ziel_der_id("tests/x.py::K::t[p]") == ("tests.x.K::t[p]", False)
    assert ctv.ziel_der_id("tests.x.K::t[p q]") == ("tests.x.K::t[p q]", False)
    for falsch in ("tests/x", "irgendwas", "tests x::t"):
        with pytest.raises(ValueError):
            ctv.ziel_der_id(falsch)


def test_t12b_echte_parameter_id_passt():
    # Eine Parameter-ID aus dem frueheren Belegbuch hat dieselbe JUnit-Form wie die Abbildung.
    zeile = ("tests/test_schlank_w2b.py::test_ks_gate_zeitgrenze_blockt_kein_merge[IN_PROGRESS]"
             " | Gegenstand entfaellt")
    tid, grund = ctv.zerlege_zeile(zeile)
    assert grund == "Gegenstand entfaellt"
    assert ctv.ziel_der_id(tid) == (
        "tests.test_schlank_w2b::test_ks_gate_zeitgrenze_blockt_kein_merge[IN_PROGRESS]", False)


def test_t12c_fehlender_parameter_fehlt_genau(welt, capsys):
    welt["commit"]("ohne\n", "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, [i for i in BASIS_IDS if not i.endswith("[c]")])
    assert code == 1
    assert "tests.test_x.TestK::test_y[c]" in out and "test_y[a-b]" not in out.split("fehlend")[1]


def test_t12d_sonderzeichen_klasse_und_zwei_zeilen_in_einem_commit(welt, capsys):
    weg = ["tests/test_x.py::test_p[a|b]", "tests/test_x.py::test_q[a b]",
           "tests/test_x.py::TestK::test_y[c]"]
    welt["commit"](_nachricht(*(f"Test-entfernt: {t} | Umbau" for t in weg)), "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, [i for i in BASIS_IDS if i not in weg])
    assert code == 0, out
    for junit in ("tests.test_x::test_p[a|b]", "tests.test_x::test_q[a b]",
                  "tests.test_x.TestK::test_y[c]"):
        assert f"abgemeldet: {junit}" in out


def test_t12e_dateiweite_abmeldung(welt, capsys):
    welt["commit"](_nachricht("Test-entfernt: tests/test_z.py | Gegenstand entfaellt"),
                   "tests/test_z.py", loeschen=True)
    code, out, _err = _lauf(welt, capsys, [i for i in BASIS_IDS if "test_z.py" not in i])
    assert code == 0, out
    assert "abgemeldet: tests.test_z::test_z" in out and "abgemeldet: tests.test_z::test_z2" in out


def test_t12f_dateiweite_abmeldung_deckt_andere_datei_nicht(welt, capsys):
    welt["commit"](_nachricht("Test-entfernt: tests/test_z.py | weg"), "tests/test_z.py",
                   "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, [i for i in OHNE_A if "test_z.py" not in i])
    assert code == 1
    # W13-C1b E3/E5, Hans 2026-12-29: jede fehlende ID bleibt sichtbar, nur Annotation weich.
    assert "Test verschwunden ohne Abmeldung: tests.test_x::test_a" in out
    assert "::error::" not in out
    assert "verschwunden ohne Abmeldung: tests.test_z" not in out


def test_t13_umbenennung(welt, capsys):
    kopf = OHNE_A + ["tests/test_x.py::test_a_neu"]
    welt["commit"]("umbenannt\n", "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, kopf)
    assert code == 1 and "tests.test_x::test_a " in out
    welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a | umbenannt in test_a_neu"),
                   "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, kopf)
    assert code == 0, out


def test_t14_leere_liste_ist_rot(welt, capsys, tmp_path, monkeypatch):
    # W13-C1b E3/E5, Hans 2026-12-29: Eingabe-Fehler gehoert voll ins Summary.
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    code, _out, err = _lauf(welt, capsys, [])
    # W13-C1b E3/E5, Hans 2026-12-29: Eingabe-Fund warnt, Code 2 bleibt vom Ausfall getrennt.
    assert code == 2 and "Testliste leer" in err
    assert _out.count("::warning::") == 1 and "::error::" not in _out
    assert "Testlisten-Vergleich Eingabe-Fehler:" in summary.read_text(encoding="utf-8")
    assert "Testliste leer" in summary.read_text(encoding="utf-8")


def test_t14b_unlesbare_liste_und_git_fehler_sind_rot(welt, capsys, tmp_path, monkeypatch):
    code = ctv.main(["--repo", str(welt["repo"]), "--basis", welt["basis"], "--kopf", welt["kopf"],
                     "--basis-liste", str(tmp_path / "gibtsnicht.txt"),
                     "--kopf-liste", str(tmp_path / "gibtsnicht.txt")])
    # W13-C1b E1: Listen-/Git-Ausfall hat eigenen Code und neuen Ausfall-Text.
    assert code == 3 and "unlesbar" in capsys.readouterr().err
    welt["kopf"] = "0" * 40
    code, _out, err = _lauf(welt, capsys, BASIS_IDS)
    assert code == 3 and "git log" in err and "Testlisten-Vergleich Ausfall" in err
    # W13-C1b Runde 6: Rohbytes aus Collect sind Inhalt, kein Lese-Ausfall.
    roh = tmp_path / "roh.txt"
    roh.write_bytes(b"warnung: \xff\ntests/test_x.py::test_a\n")
    assert ctv.lies_liste(roh) == {"tests.test_x::test_a": "tests/test_x.py::test_a"}
    roh.write_bytes(b"warnung: \xff\n")
    with pytest.raises(ctv.VergleichsFehler) as fehler:
        ctv.lies_liste(roh)
    assert not isinstance(fehler.value, ctv.VergleichsAusfall)
    # Ein bereits bekannter Verlust bleibt bei spaeterem Git-Ausfall sichtbar.
    def git_ausfall(*args):
        raise ctv.VergleichsAusfall("git log gescheitert")
    with monkeypatch.context() as m:
        m.setattr(ctv, "_git", git_ausfall)
        kopf = [i for i in BASIS_IDS if i not in (BASIS_IDS[0], BASIS_IDS[-1])]
        code, out, err = _lauf(welt, capsys, kopf)
        assert code == 3
        assert "tests.test_x::test_a" in out + err
        assert "tests.test_z::test_z2" in out + err
        assert "2 fehlende Test-ID(s); Abmeldung nicht geprueft" in err
        code, out, err = _lauf(welt, capsys, BASIS_IDS)
        assert code == 3 and "Abmeldung nicht geprueft" not in out + err
    # W13-C1b E3/E5, Hans 2026-12-29: ungueltige Inhalte warnen, bleiben Code 2 statt Ausfall 3.
    monkeypatch.setattr(ctv, "_git", lambda *a: "unerwartete Satzform")
    code, out, err = _lauf(welt, capsys, BASIS_IDS)
    assert code == 2 and "git log: unerwartete Satzform" in err
    assert "::warning::" in out and "::error::" not in out
    code, out, err = _lauf(welt, capsys, ["tests/test_x.py::"])
    assert code == 2 and "keine Node-ID-Form" in err
    assert "::warning::" in out and "::error::" not in out


@pytest.mark.parametrize("fall, befund", [
    ("aendert_datei_nicht", "Commit aendert Datei nicht (tests/test_x.py)"),
    ("ohne_grund", "Grund fehlt"),
    ("form_falsch", "Form falsch"),
    ("datei_unbekannt", "Testdatei im Abzweigpunkt nicht vorhanden"),
    ("nicht_im_trailer", "nicht im letzten Absatz"),
], ids=["aendert_datei_nicht", "ohne_grund", "form_falsch", "datei_unbekannt", "nicht_im_trailer"])
def test_t15_ungueltige_zeile_ist_rot(welt, capsys, fall, befund, tmp_path, monkeypatch):
    # W13-C1b E3/E5, Hans 2026-12-29: jede ungueltige Zeile voll im Summary.
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    if fall == "aendert_datei_nicht":
        welt["commit"]("weg\n", "tests/test_x.py")
        welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a | g"), "docs/n.md")
    elif fall == "ohne_grund":
        welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a |"), "tests/test_x.py")
    elif fall == "form_falsch":
        welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a"), "tests/test_x.py")
    elif fall == "datei_unbekannt":
        welt["commit"](_nachricht("Test-entfernt: tests/test_q.py::test_a | g"), "tests/test_x.py")
    else:
        welt["commit"]("Bau\n\nTest-entfernt: tests/test_x.py::test_a | g\n\nNoch ein Absatz.\n",
                       "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, OHNE_A)
    # W13-C1b E3/E5, Hans 2026-12-29: Fund bleibt Code 1 mit Text, ohne rote Annotation.
    assert code == 1, out
    assert befund in out
    assert out.count("::warning::") == 1 and "::error::" not in out
    assert befund in summary.read_text(encoding="utf-8")
    assert "Test verschwunden ohne Abmeldung: tests.test_x::test_a" in summary.read_text(encoding="utf-8")


def test_t15a_ungueltige_zeile_ist_auch_ohne_fehlenden_test_rot(welt, capsys):
    welt["commit"](_nachricht("Test-entfernt: tests/test_x.py::test_a | g"), "docs/n.md")
    code, out, _err = _lauf(welt, capsys, BASIS_IDS)
    assert code == 1 and "Commit aendert Datei nicht" in out


def test_lies_liste_ueberspringt_warn_und_summenzeilen(tmp_path):
    p = tmp_path / "l.txt"
    p.write_text("tests/test_x.py::test_a\n  tests/test_x.py::eingerueckt\n"
                 "warnings summary ::\nC:\\pfad\\x.py:3: DeprecationWarning\n\n"
                 "1 test collected\n", encoding="utf-8")
    assert ctv.lies_liste(p) == {"tests.test_x::test_a": "tests/test_x.py::test_a"}


def test_t15b_zeile_fuer_datei_die_im_abzweigpunkt_fehlt_ist_nur_hinweis(welt, capsys):
    # main hat die Datei nach der Abmeldung geloescht: die Zeile ist wirkungslos, nicht falsch.
    welt["commit"](_nachricht("Test-entfernt: tests/test_weg.py | Gegenstand entfaellt"),
                   "docs/n.md")
    code, out, _err = _lauf(welt, capsys, BASIS_IDS)
    assert code == 0, out
    assert "Hinweis:" in out and "tests/test_weg.py" in out and "wirkungslos" in out
    assert "::error::" not in out


def test_t15c_wirkungslose_zeile_deckt_verschwundenen_basis_test_nicht(welt, capsys):
    welt["commit"](_nachricht("Test-entfernt: tests/test_weg.py | weg"), "tests/test_x.py")
    code, out, _err = _lauf(welt, capsys, OHNE_A)
    assert code == 1
    assert "Hinweis:" in out and "wirkungslos" in out
    assert "Test verschwunden ohne Abmeldung: tests.test_x::test_a" in out
