"""SYS-PCLAST-01 W2 — `scripts/ci_testweg.py`: Weg, Teile, Matrix, Teile-Pruefung, Hosted-Stand.

Ohne Netz und ohne gh: `stand-summe`/`stand-sammeln` arbeiten auf einem Ordner, den der
Workflow fuellt. Jede Gegenprobe zeigt, dass die Pruefung traegt (ohne sie waere gruen).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testweg as ctw  # noqa: E402
from _ort_hilfe import EIGEN_LABEL  # noqa: E402

JETZT = "2026-11-08T12:00:00+00:00"


@pytest.fixture(autouse=True)
def freier_sperrstand(monkeypatch):
    """Bestands-CLI-Faelle erhalten explizit den gesunden Vorlaufzustand."""
    monkeypatch.setenv("KS_HOSTED_SPERRE", "frei")


@pytest.fixture
def ausgaben(tmp_path, monkeypatch):
    out = tmp_path / "out.txt"
    summ = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    return out, summ


def _wahl(capsys, **kw):
    args = ["waehlen", "--variable", kw.get("variable", ""),
            "--eingabe", kw.get("eingabe", ""), "--budget", kw.get("budget", "")]
    if "stand" in kw:
        args += ["--stand", str(kw["stand"])]
    if "stand_fehler" in kw:
        args += ["--stand-fehler", kw["stand_fehler"]]
    code = ctw.main(args)
    return code, capsys.readouterr().err


def _werte(pfad):
    return dict(z.split("=", 1) for z in Path(pfad).read_text(encoding="utf-8").splitlines() if z.strip())


def _stand_datei(pfad: Path, inhalt: str) -> Path:
    pfad.write_text(inhalt, encoding="utf-8")
    return pfad


# --------------------------------------------------------------------------- #
# Weg, Teile, Matrix (Beispiel 1 / E-A)
# --------------------------------------------------------------------------- #

def test_github_fuenf_teile_und_hosted_matrix(ausgaben, capsys):
    out, summ = ausgaben
    code, err = _wahl(capsys, variable="github")
    werte = _werte(out)
    assert code == 0 and werte["weg"] == "github" and werte["teile"] == "5"
    matrix = json.loads(werte["matrix"])
    assert len(matrix) == 5
    assert all(e["runner"] == "windows-latest" and e["weg"] == "github" for e in matrix)
    assert [e["teil"] for e in matrix] == [1, 2, 3, 4, 5]
    assert "keine Budgetsperre" in werte["grund"] and "keine Budgetsperre" in summ.read_text(encoding="utf-8")
    assert "::warning::" not in err


def test_github_matrix_laesst_den_interpreter_beim_job(ausgaben, capsys):
    """Der Interpreter kommt nicht aus der Matrix: alle 5 hosted Teile tragen nur teil/runner/weg.
    Die Hosted-Einrichtung des Jobs legt je Teil ein venv an und setzt KS_PY auf dessen Python
    (SYS-PCLAST-01 W2 Nachbesserung Runde 2)."""
    out, _summ = ausgaben
    code, _err = _wahl(capsys, variable="github")
    assert code == 0
    matrix = json.loads(_werte(out)["matrix"])
    assert all(set(e) == {"teil", "runner", "weg"} for e in matrix)
    # Gegenprobe: ein Eintrag mit eigenem Interpreter ist nicht die gebaute Form; die Pruefung
    # oben wuerde ihn rot sehen.
    kaputt = [dict(e, python="python.exe") for e in matrix]
    assert not all(set(e) == {"teil", "runner", "weg"} for e in kaputt)


def test_lokal_zwei_teile_und_eigene_runner(ausgaben, capsys):
    out, _summ = ausgaben
    code, err = _wahl(capsys, variable="lokal")
    werte = _werte(out)
    assert code == 0 and werte["weg"] == "lokal" and werte["teile"] == "2"
    matrix = json.loads(werte["matrix"])
    assert [e["teil"] for e in matrix] == [1, 2]
    assert all(e["runner"] == [EIGEN_LABEL, "Windows", "ks-test"] and e["weg"] == "lokal" for e in matrix)
    assert err.strip() == ""


# `burst` ist seit W4 ein echter Weg (burst_waehlen), kein unbekannter Schalter mehr;
# Abdeckung in den burst-Tests (test_ci_testweg.py, test_ci_testweg_git_kette.py).
@pytest.mark.parametrize("variable,wort", [
    ("", "nicht gesetzt"),
    ("xyz", "unbekannt"),
])
def test_unbekannter_schalter_ist_lokal_mit_warnung(ausgaben, capsys, variable, wort):
    out, summ = ausgaben
    code, err = _wahl(capsys, variable=variable)
    werte = _werte(out)
    assert code == 0 and werte["weg"] == "lokal" and werte["teile"] == "2"
    assert "::warning::" in err and wort in err
    assert wort in summ.read_text(encoding="utf-8")


# W4b (Ticket 1438): burst folgt der Lastregel; die burst-Tests laufen daher je Last-Zweig neu parametrisiert (neue IDs).
@pytest.mark.parametrize("anzahl", [0, 1, 2, 3])
@pytest.mark.parametrize("last,weg_last", [(None, "github"), (10, "lokal"), (20, "lokal"),
                                           (44.9, "lokal"), (45.0, "github"), (80, "github")])
@pytest.mark.parametrize("form", ["#", "PR "])
def test_burst_kette(anzahl, last, weg_last, form):
    from types import SimpleNamespace
    calls = []
    def git(args, **kwargs):
        calls.append(args)
        text = "a" * 40 if args[1] == "merge-base" else "\n".join(
            [f"Merge of {form}{n + 1}" for n in range(anzahl)])
        return SimpleNamespace(returncode=0, stdout=text, stderr="")
    w = ctw.waehle("burst", "", "", None, sperre="frei",
                   last_zustand="gelesen", last_prozent=last,
                   zweig="mergify/merge-queue/8e0e33f7ab", git=git)
    weg = "github" if anzahl >= 2 else weg_last
    assert w["weg"] == weg
    assert w["teile"] == (2 if weg == "lokal" else 5)
    assert f"Zaehlwert {anzahl}" in w["grund"] and "mergify/merge-queue/8e0e33f7ab" in w["grund"]
    assert bool(w["warnung"]) == (anzahl == 0)
    assert w["grund"].count(f"Zaehlwert {anzahl}") == 1
    assert f"Wahl {'unbekannt' if last is None and anzahl < 2 else weg}" in w["grund"]
    if last is None:
        assert "Last: unbekannt" in w["grund"]
    else:
        assert f"Last: {last:.1f}".replace(".", ",") + " %" in w["grund"]
    assert calls[0] == ["git", "merge-base", "HEAD", "origin/main"]
    assert calls[1] == ["git", "log", "--first-parent", "--merges", "--format=%s", f"{'a' * 40}..HEAD"]


@pytest.mark.parametrize("zweig", ["main", "ticket/1438", "1438/merge", "", "ticket/{1438}"])
@pytest.mark.parametrize("last,weg", [(20, "lokal"), (80, "github")])
def test_burst_ohne_pruefzweig_ohne_git(zweig, last, weg):
    def verboten(*args, **kwargs):
        pytest.fail("kein Git ausserhalb Pruefzweig/ohne burst")
    w = ctw.waehle("burst", "", "", None, zweig=zweig, git=verboten,
                   last_zustand="gelesen", last_prozent=last, sperre="frei")
    assert w["weg"] == weg and not w["warnung"]
    assert "Zaehlwert n/a" in w["grund"] and f"Wahl {weg}" in w["grund"]
    for normal in ("lokal", "github", "kombi", "auto"):
        assert ctw.waehle(normal, "", "", None, zweig=zweig, git=verboten) == ctw.waehle(normal, "", "", None)


@pytest.mark.parametrize("fehler", ["exit", "os", "base", "log"])
@pytest.mark.parametrize("last,weg", [(20, "lokal"), (80, "github")])
def test_burst_git_fehler_warnung(fehler, last, weg):
    from types import SimpleNamespace
    def git(args, **kw):
        if fehler == "os":
            raise OSError("Git fehlt")
        return SimpleNamespace(returncode=int(fehler == "exit" or (fehler == "log" and args[1] == "log")),
                               stdout="kaputt" if fehler == "base" else "a" * 40, stderr="Git rot\nDetails\r\nEnde")
    w = ctw.waehle("burst", "", "", None, zweig="mergify/merge-queue/abc", git=git,
                   last_zustand="gelesen", last_prozent=last, sperre="frei")
    assert w["weg"] == weg and "Zaehlwert unbekannt" in w["warnung"]
    assert f"Wahl {weg}" in w["grund"]
    assert "\n" not in w["grund"] and "\r" not in w["grund"]


@pytest.mark.parametrize("anzahl,sperre,budget,weg,warnt", [
    (1, "unbekannt", "", "lokal", True),
    (2, "unbekannt", "", "github", True),
    (2, "gesperrt", "", "lokal", True),
    (2, "frei", "10", "lokal", True),
    (1, "frei", "10", "lokal", True),
])
def test_burst_sperre_und_budget_vor_last(tmp_path, anzahl, sperre, budget, weg, warnt):
    from types import SimpleNamespace

    def git(args, **kwargs):
        text = "a" * 40 if args[1] == "merge-base" else "\n".join(
            f"Merge of #{n + 1}" for n in range(anzahl))
        return SimpleNamespace(returncode=0, stdout=text, stderr="")

    stand = _stand_datei(tmp_path / "stand.txt", "9.00\n")
    w = ctw.waehle("burst", "", budget, str(stand), sperre=sperre,
                   last_zustand="gelesen", last_prozent=80,
                   zweig="mergify/merge-queue/abc", git=git)
    assert w["weg"] == weg
    assert w["teile"] == (2 if weg == "lokal" else 5)
    assert bool(w["warnung"]) == warnt
    if sperre == "unbekannt":
        assert "Sperrstand unbekannt" in w["warnung"]
    elif sperre == "gesperrt":
        assert "GitHub hat hosted abgelehnt" in w["warnung"]
    else:
        assert "Budgetstand" in w["warnung"]


def test_burst_handstart_unbekannter_sperrstand():
    def verboten(*args, **kwargs):
        pytest.fail("Handstart darf Git nicht brauchen")

    w = ctw.waehle("burst", "", "", None, zweig="main", git=verboten,
                   last_zustand="gelesen", last_prozent=80, sperre="unbekannt")
    assert w["weg"] == "lokal" and w["teile"] == 2
    assert "Sperrstand unbekannt" in w["warnung"]


def test_normalwerte_bytegleich_zum_w4_stand():
    """306 unveraenderte Faelle; GL-12 aendert auto mit unbekannter Last bewusst.

    Teilmengen-Digest aus HEAD vor GL-12 via git show berechnet, kein neuer Soll-Digest
    aus der geaenderten Implementierung. Die 54 geaenderten Faelle prueft GL-12 separat.
    """
    import hashlib
    import itertools

    rows = [ctw.waehle(weg, "", budget, None, last_zustand=zustand,
                      last_prozent=last, sperre=sperre)
            for weg, last, zustand, sperre, budget in itertools.product(
                ("lokal", "github", "kombi", "auto"), (None, 10, 44.9, 45, 80),
                ("gelesen", "unbekannt"), ("frei", "gesperrt", "unbekannt"), ("", "10", "x"))
            if not (weg == "auto" and (zustand == "unbekannt" or last is None))]
    assert hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest() == (
        "b7ae60b2eafced3eca5cf609289c6e8a2b82cfe5d377d851729fbe621c9810f9")


@pytest.mark.parametrize("schalter", ["auto", "burst"])
@pytest.mark.parametrize("budget,summe,fehler,sperre,weg", [
    ("", None, "", "frei", "github"),
    ("10", "2", "", "frei", "github"),
    ("10", "9", "", "frei", "lokal"),
    ("10", None, "", "frei", "lokal"),
    ("10", "2", "Stand kaputt", "frei", "lokal"),
    ("kaputt", "2", "", "frei", "lokal"),
    ("", None, "", "gesperrt", "lokal"),
    ("", None, "", "unbekannt", "lokal"),
])
def test_gl12_doppelausfall_staffel(tmp_path, schalter, budget, summe, fehler, sperre, weg):
    stand = tmp_path / "stand"
    if summe is not None:
        stand.write_text(summe, encoding="utf-8")
    w = ctw.waehle(schalter, "", budget, str(stand), stand_fehler=fehler,
                   last_zustand="unbekannt", last_grund="beide fehlen", sperre=sperre,
                   zweig="main")
    assert w["weg"] == weg
    assert bool(w["warnung"]) is (weg == "lokal")
    if weg == "github":
        assert "Last unbekannt, als hohe Last behandelt" in w["grund"]


def test_gl12_quelle_nur_in_log_und_summary(ausgaben, capsys, monkeypatch):
    import lastsicht
    import psutil
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", lambda **_: {
        "zustand": "gelesen", "werte": {}, "exporter_probe_alter_sekunden": 3.0})
    monkeypatch.setattr(psutil, "cpu_percent", lambda **_: 100.0)
    assert ctw.main(["last-lesen"]) == 0
    text = "Last: 100,0 % (gelesen, psutil; Prometheus: Wert fehlt (host_cpu_prozent))"
    assert text in capsys.readouterr().out
    assert text in ausgaben[1].read_text(encoding="utf-8")
    assert set(_werte(ausgaben[0])) == {"last_zustand", "last_prozent", "last_grund"}
    assert ctw.last_lesen(cpu_leser=lambda: 100.0)["exporter_probe_alter_sekunden"] == 3.0


@pytest.mark.parametrize("last,weg", [(20, "lokal"), (80, "github")])
def test_burst_cli_umgebung_und_fetchfehler(ausgaben, monkeypatch, capsys, last, weg):
    monkeypatch.setenv("GITHUB_HEAD_REF", "mergify/merge-queue/abc")
    monkeypatch.setenv("GITHUB_REF_NAME", "42/merge")
    monkeypatch.setenv("KS_BURST_GIT_FEHLER", "main-Fetch fehlgeschlagen")
    monkeypatch.setenv("KS_LAST_ZUSTAND", "gelesen")
    monkeypatch.setenv("KS_LAST_PROZENT", str(last))
    code, err = _wahl(capsys, variable="burst")
    assert code == 0 and "::warning::" in err and "main-Fetch fehlgeschlagen" in err
    assert "mergify/merge-queue/abc" in ausgaben[1].read_text(encoding="utf-8")
    assert _werte(ausgaben[0])["weg"] == weg


def test_eingang_uebersteuert_variable(ausgaben, capsys):
    out, _summ = ausgaben
    code, _err = _wahl(capsys, variable="lokal", eingabe="github")
    assert code == 0 and _werte(out)["weg"] == "github"
    code, _err = _wahl(capsys, variable="lokal", eingabe="variable")
    assert code == 0 and _werte(out)["weg"] == "lokal"
    code, _err = _wahl(capsys, variable="github", eingabe="variable")
    assert code == 0 and _werte(out)["weg"] == "github"


# --------------------------------------------------------------------------- #
# Budgetsperre (Beispiel 4 / E5)
# --------------------------------------------------------------------------- #

def test_budget_90_prozent_sperrt(ausgaben, capsys, tmp_path):
    out, summ = ausgaben
    stand = _stand_datei(tmp_path / "stand.txt", "9.00\n")
    code, err = _wahl(capsys, variable="github", budget="10", stand=stand)
    werte = _werte(out)
    assert code == 0 and werte["weg"] == "lokal" and werte["teile"] == "2"
    assert "::warning::" in err and "90 %" in err
    assert "90 %" in summ.read_text(encoding="utf-8")


def test_budget_knapp_darunter_bleibt_github(ausgaben, capsys, tmp_path):
    out, _summ = ausgaben
    stand = _stand_datei(tmp_path / "stand.txt", "8.99\n")
    code, _err = _wahl(capsys, variable="github", budget="10", stand=stand)
    assert code == 0 and _werte(out)["weg"] == "github"
    # Gegenprobe: derselbe Stand ohne Budget laesst github zu (die Sperre wirkt nur mit Budget).
    code, _err = _wahl(capsys, variable="github", budget="", stand=stand)
    assert code == 0 and _werte(out)["weg"] == "github"
    assert "keine Budgetsperre" in _werte(out)["grund"]


def test_budget_ohne_stand_ist_lokal(ausgaben, capsys, tmp_path):
    out, _summ = ausgaben
    code, err = _wahl(capsys, variable="github", budget="10", stand=tmp_path / "fehlt.txt")
    assert code == 0 and _werte(out)["weg"] == "lokal"
    assert "::warning::" in err and "kein Hosted-Stand" in err


@pytest.mark.parametrize("budget", ["0", "-5", "x"])
def test_ungueltiges_budget_ist_lokal(ausgaben, capsys, budget):
    out, _summ = ausgaben
    code, err = _wahl(capsys, variable="github", budget=budget)
    assert code == 0 and _werte(out)["weg"] == "lokal"
    assert "KS_HOSTED_BUDGET_USD ungueltig" in err


# --- Audit A3: Fehler der Budget-Kette macht den Lauf nicht rot -----------------------------------


def test_a3_budgetkette_fehler_auf_lokalem_weg_ist_warnung(ausgaben, capsys):
    out, summ = ausgaben
    code, err = _wahl(capsys, variable="lokal", budget="10", stand_fehler="gh api Exit 1")
    assert code == 0 and _werte(out)["weg"] == "lokal" and _werte(out)["teile"] == "2"
    assert "::warning::" in err and "Budgetsperre nicht lesbar" in err and "nicht rot" in err
    assert "Budgetsperre nicht lesbar" in summ.read_text(encoding="utf-8")


def test_a3_budgetkette_fehler_ohne_schalter_und_ohne_budget_ist_warnung(ausgaben, capsys):
    out, _summ = ausgaben
    code, err = _wahl(capsys, variable="", eingabe="", budget="", stand_fehler="gh fehlt")
    assert code == 0 and _werte(out)["weg"] == "lokal"
    assert "Budgetsperre nicht lesbar" in err and "nicht rot" in err


def test_a3_budgetkette_fehler_mit_budget_auf_github_wird_lokal(ausgaben, capsys, tmp_path):
    out, summ = ausgaben
    code, err = _wahl(capsys, variable="github", budget="10", stand_fehler="Download gescheitert")
    assert code == 0 and _werte(out)["weg"] == "lokal" and _werte(out)["teile"] == "2"
    assert "::warning::" in err and "fail-safe beim Geld" in err
    assert "fail-safe beim Geld" in summ.read_text(encoding="utf-8")     # sichtbar, nicht still
    # Gegenprobe: ohne Kettenfehler und mit lesbarem Stand bleibt github (die Sperre wirkt nur beim Fehler).
    stand = _stand_datei(tmp_path / "stand.txt", "0.00\n")
    code, _err = _wahl(capsys, variable="github", budget="10", stand=stand)
    assert code == 0 and _werte(out)["weg"] == "github"


def test_waehlen_liest_leeren_stand_fehler_aus_umgebung(ausgaben, capsys, monkeypatch, tmp_path):
    """Workflow-Form: kein `--stand-fehler`-Argument, der (leere) Grund kommt aus der Umgebung.

    Windows PowerShell 5.1 laesst ein leeres Argument beim Programmaufruf weg; ein uebergebenes
    `--stand-fehler ""` waere dort ein nacktes `--stand-fehler` und argparse braeche mit
    "expected one argument" ab (Review-Runde 1: jeder Lauf auf beiden Wegen rot). Der Normalfall
    ohne Kettenfehler muss deshalb ohne Argument gruen durchlaufen.
    """
    out, _summ = ausgaben
    monkeypatch.setenv("KS_TEST_WEG", "lokal")
    monkeypatch.setenv("KS_HOSTED_BUDGET_USD", "")
    monkeypatch.setenv("KS_STAND_FEHLER", "")
    code = ctw.main(["waehlen", "--stand", str(tmp_path / "fehlt.txt")])
    err = capsys.readouterr().err
    assert code == 0 and _werte(out)["weg"] == "lokal" and _werte(out)["teile"] == "2"
    assert "expected one argument" not in err and "Budgetsperre nicht lesbar" not in err


def test_waehlen_liest_stand_fehler_aus_umgebung(ausgaben, capsys, monkeypatch, tmp_path):
    """Derselbe Weg mit echtem Grund: die Umgebung traegt ihn bis zur Entscheidung (github+Budget -> lokal)."""
    out, summ = ausgaben
    monkeypatch.setenv("KS_TEST_WEG", "github")
    monkeypatch.setenv("KS_HOSTED_BUDGET_USD", "10")
    monkeypatch.setenv("KS_STAND_FEHLER", "gh api Exit 1")
    code = ctw.main(["waehlen", "--stand", str(tmp_path / "fehlt.txt")])
    err = capsys.readouterr().err
    assert code == 0 and _werte(out)["weg"] == "lokal"
    assert "Budgetsperre nicht lesbar" in err and "fail-safe beim Geld" in err
    assert "Budgetsperre nicht lesbar" in summ.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Teile je Job pruefen (Beispiel 1/2, A1/A3)
# --------------------------------------------------------------------------- #

def _jobs(teile):
    return {"jobs": [{"name": "ks-tests-teil %d" % n, "labels": labels,
                      "runner_name": runner, "conclusion": conclusion}
                     for n, labels, runner, conclusion in teile]}


HOSTED = [(n, ["windows-latest"], "GitHub Actions %d" % n, "success") for n in range(1, 6)]


def test_teile_pruefen_gruen_fuenf_hosted():
    ok, zeilen = ctw.pruefe_teil_jobs(_jobs(HOSTED), 5, "github")
    assert ok and "Teile je Job: ok" in zeilen[-1]
    assert any("Teil 1: GitHub Actions 1" in z for z in zeilen)


def test_teile_pruefen_rot_bei_self_hosted_auf_github():
    kaputt = list(HOSTED)
    kaputt[2] = (3, [EIGEN_LABEL, "Windows", "ks-test"], "ks-pc", "success")
    ok, zeilen = ctw.pruefe_teil_jobs(_jobs(kaputt), 5, "github")
    assert not ok and any("erwartet github" in z for z in zeilen)


def test_teile_pruefen_rot_bei_falscher_zahl_oder_rotem_teil():
    ok, _ = ctw.pruefe_teil_jobs(_jobs(HOSTED[:4]), 5, "github")
    assert not ok
    rot = list(HOSTED)
    rot[1] = (2, "windows-latest", "GitHub Actions 1", "cancelled")
    ok, zeilen = ctw.pruefe_teil_jobs(_jobs(rot), 5, "github")
    assert not ok and any("conclusion 'cancelled'" in z for z in zeilen)
    lokal_falsch = [(n, ["windows-latest"], "GitHub Actions 1", "success") for n in range(1, 3)]
    ok, zeilen = ctw.pruefe_teil_jobs(_jobs(lokal_falsch), 2, "lokal")
    assert not ok and any("erwartet lokal" in z for z in zeilen)


def test_teile_pruefen_als_cli(ausgaben, tmp_path, capsys):
    datei = tmp_path / "jobs.json"
    datei.write_text(json.dumps(_jobs(HOSTED)), encoding="utf-8")
    assert ctw.main(["teile-pruefen", "--jobs", str(datei), "--soll", "5", "--weg", "github"]) == 0
    assert ctw.main(["teile-pruefen", "--jobs", str(datei), "--soll", "4", "--weg", "github"]) == 2
    capsys.readouterr()


# --------------------------------------------------------------------------- #
# Hosted-Stand: Rohminuten, Vereinigung, Monatswechsel (P2)
# --------------------------------------------------------------------------- #

def _job(labels, start, ende, versuch=1, lauf=None):
    job = {"name": "x", "labels": labels, "started_at": start,
           "completed_at": ende, "run_attempt": versuch}
    if lauf is not None:
        job["run_id"] = lauf
    return job


def test_rohminuten_zaehlt_nur_hosted_und_rundet_auf():
    jobs = {"jobs": [
        _job(["windows-latest"], "2026-11-02T10:00:00Z", "2026-11-02T10:01:01Z"),   # 61 s -> 2
        _job(["windows-latest"], "2026-11-02T10:02:00Z", "2026-11-02T10:04:00Z"),   # 120 s -> 2
        _job([EIGEN_LABEL, "Windows", "ks-test"], "2026-11-02T10:00:00Z",
             "2026-11-02T10:10:00Z"),                                                # 600 s -> 0
    ]}
    assert ctw.rohminuten(jobs) == 4


def test_monatsstaende_werden_vereinigt_ohne_doppelzaehlung():
    staende = [
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 10, "2": 20}},
        {"format": 1, "monat": "2026-11", "laeufe": {"2": 20, "3": 30}},
        {"format": 1, "monat": "2026-10", "laeufe": {"9": 99}},
    ]
    # Alte Staende tragen nur die Lauf-Nummer; sie gilt als Versuch 1 (Audit Runde 3).
    assert ctw.monats_laeufe(staende, "2026-11") == {"1-1": 10.0, "2-1": 20.0, "3-1": 30.0}


def _artefakte(tmp_path):
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 10, "2": 20}}), encoding="utf-8")
    (ordner / "b.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"2": 20, "3": 30}}), encoding="utf-8")
    (ordner / "alt.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-10", "laeufe": {"9": 99}}), encoding="utf-8")
    return ordner


def test_stand_summe_nur_laufender_monat(tmp_path, capsys):
    ziel = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(_artefakte(tmp_path)),
                     "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    assert float(ziel.read_text(encoding="utf-8")) == pytest.approx(0.60)   # 60 min * 0,010
    capsys.readouterr()


def test_stand_summe_ohne_stand_schreibt_keine_datei(tmp_path, capsys):
    # Damit `waehlen` den fehlenden Stand erkennt und beim gesetzten Budget lokal bleibt.
    ziel = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    assert not ziel.exists() and "::warning::" in capsys.readouterr().err


def test_stand_summe_unlesbarer_minuten_wert_macht_stand_unbekannt(tmp_path, capsys):
    """K1 gilt auch fuer den Wert: ein still ignorierter Eintrag zaehlte zu wenig."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"600-1": "kaputt"}}), encoding="utf-8")
    ziel = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(ordner),
                     "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    assert not ziel.exists() and "unbekannt" in capsys.readouterr().err


def test_stand_sammeln_schreibt_lauf_fort(tmp_path, capsys):
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:05:00Z"),
        _job(["windows-latest"], "2026-11-08T10:06:00Z", "2026-11-08T10:07:00Z"),
        _job([EIGEN_LABEL, "ks-gate"], "2026-11-08T10:00:00Z", "2026-11-08T11:00:00Z"),
    ]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    assert ctw.main(["stand-sammeln", "--artefakte", str(_artefakte(tmp_path)),
                     "--jobs", str(jobs), "--lauf", "500", "--ausgabe", str(ziel),
                     "--jetzt", JETZT]) == 0
    stand = json.loads(ziel.read_text(encoding="utf-8"))
    assert stand["monat"] == "2026-11" and stand["laeufe"]["500-1"] == 6.0   # 5 + 1 Minute, Eigen-Runner 0
    assert {k: stand["laeufe"][k] for k in ("1-1", "2-1", "3-1")} == {"1-1": 10.0, "2-1": 20.0, "3-1": 30.0}
    assert stand["satz_usd_je_min"] == 0.010 and "Rechnung" in stand["art"]
    capsys.readouterr()


def test_stand_sammeln_zwei_versuche_zaehlen_zusammen(tmp_path, capsys):
    """Audit Runde 3, Test (a): zwei Versuche desselben Laufs mit 20 und 6 Rohminuten ergeben 26.

    Gegenprobe zum alten Verhalten: der Stand kannte nur den groessten Wert je Lauf-ID
    (`max(20, 6) = 20`), der zweite Versuch fiel unter den Tisch.
    """
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:20:00Z",
             versuch=1, lauf="600"),
        _job(["windows-latest"], "2026-11-08T11:00:00Z", "2026-11-08T11:06:00Z",
             versuch=2, lauf="600"),
    ]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    assert ctw.main(["stand-sammeln", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--jobs", str(jobs), "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    laeufe = json.loads(ziel.read_text(encoding="utf-8"))["laeufe"]
    assert laeufe == {"600-1": 20.0, "600-2": 6.0}
    assert sum(laeufe.values()) == 26.0
    capsys.readouterr()


def test_stand_sammeln_derselbe_versuch_zaehlt_einmal(tmp_path, capsys):
    """Audit Runde 3, Test (b): derselbe Versuch aus zwei Staenden bleibt beim groessten Wert."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"600-1": 20}}), encoding="utf-8")
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:20:00Z",
             versuch=1, lauf="600"),
        _job(["windows-latest"], "2026-11-08T11:00:00Z", "2026-11-08T11:06:00Z",
             versuch=2, lauf="600"),
    ]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    assert ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(jobs),
                     "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    assert json.loads(ziel.read_text(encoding="utf-8"))["laeufe"] == {"600-1": 20.0, "600-2": 6.0}
    capsys.readouterr()


def test_stand_sammeln_job_ohne_run_attempt_ist_ein_fehler(tmp_path, capsys):
    """Audit Runde 3, Test (c): ohne `run_attempt` ist der Versuch nicht bestimmbar - fail-closed."""
    jobs = tmp_path / "jobs.json"
    ohne = _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:05:00Z")
    del ohne["run_attempt"]
    jobs.write_text(json.dumps({"jobs": [ohne]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--jobs", str(jobs), "--lauf", "600", "--ausgabe", str(ziel),
                     "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 1 and not ziel.exists()
    assert "run_attempt" in err


def test_stand_sammeln_job_ohne_zeitstempel_ist_ein_fehler(tmp_path, capsys):
    """Audit Runde 1: ein hosted Job ohne Zeitstempel zaehlt nicht still 0, sondern bricht ab.

    Als 0 gezaehlt faellt der Budgetstand zu niedrig aus und ein spaeterer `github`-Lauf
    startete hosted trotz unvollstaendiger Zaehlerdaten.
    """
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], None, "2026-11-08T10:05:00Z", lauf="600"),
    ]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--jobs", str(jobs), "--lauf", "600", "--ausgabe", str(ziel),
                     "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 1 and not ziel.exists()
    assert "started_at" in err and "fail-closed" in err


def test_stand_sammeln_job_mit_unlesbarem_zeitstempel_ist_ein_fehler(tmp_path, capsys):
    """Audit Runde 1: ein unlesbarer Zeitstempel ist ebenfalls ein Fehler (fail-closed)."""
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "gestern", lauf="600"),
    ]}), encoding="utf-8")
    ziel = tmp_path / "neu.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--jobs", str(jobs), "--lauf", "600", "--ausgabe", str(ziel),
                     "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 1 and not ziel.exists()
    assert "unlesbare Zeitstempel" in err


def test_rohminuten_self_hosted_ohne_zeiten_bleibt_null():
    """Self-hosted zaehlt nie Geld; der noch laufende Sammel-Job hat kein `completed_at`."""
    jobs = {"jobs": [
        _job([EIGEN_LABEL, "ks-gate"], "2026-11-08T10:00:00Z", None),
    ]}
    assert ctw.rohminuten(jobs) == 0


def test_monats_laeufe_alter_stand_ist_versuch_eins():
    """Alte Artefakte (reine Lauf-Nummer) bleiben lesbar und doppeln keinen Versuch."""
    staende = [
        {"format": 1, "monat": "2026-11", "laeufe": {"700": 20}},
        {"format": 1, "monat": "2026-11", "laeufe": {"700-1": 20, "700-2": 6}},
    ]
    assert ctw.monats_laeufe(staende, "2026-11") == {"700-1": 20.0, "700-2": 6.0}   # 26, nicht 46


def test_stand_sammeln_aktuelle_versuche_ersetzen_altwerte(tmp_path, capsys):
    """W3 Fassung 5: aktuelle vollstaendige Jobs ersetzen auch zu hohe W2-Altwerte."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"500": 20}}), encoding="utf-8")
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:06:00Z")]}),
        encoding="utf-8")
    ziel = tmp_path / "neu.json"
    assert ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(jobs),
                     "--lauf", "500", "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    stand = json.loads(ziel.read_text(encoding="utf-8"))
    # Alter Schluessel gilt als Versuch 1; seine aktuelle Jobs-Antwort berichtigt auf 6.
    assert stand["laeufe"]["500-1"] == 6.0
    capsys.readouterr()


def test_stand_sammeln_ohne_vorstand_warnt_und_beginnt_bei_null(tmp_path, capsys):
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:01:00Z")]}),
        encoding="utf-8")
    ziel = tmp_path / "neu.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(tmp_path / "gibt-es-nicht"),
                     "--jobs", str(jobs), "--lauf", "501", "--ausgabe", str(ziel),
                     "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 0 and "::warning::Zaehlung beginnt jetzt" in err
    assert json.loads(ziel.read_text(encoding="utf-8"))["laeufe"] == {"501-1": 1.0}


# --------------------------------------------------------------------------- #
# K1 (Audit Runde 2): ein unlesbares Stand-Artefakt macht den Stand unbekannt
# --------------------------------------------------------------------------- #

def _artefakte_ein_kaputt(tmp_path):
    """Zwei Stand-Artefakte, das zweite ist kein JSON (Download/Parse gescheitert)."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 60}}), encoding="utf-8")
    (ordner / "b.json").write_text("{kaputt", encoding="utf-8")
    return ordner


def test_k1_stand_summe_ein_unlesbares_artefakt_ergibt_unbekannt(tmp_path, capsys):
    """Keine Summe aus dem lesbaren Artefakt: sonst startete der naechste github-Lauf hosted."""
    ziel = tmp_path / "summe.txt"
    code = ctw.main(["stand-summe", "--artefakte", str(_artefakte_ein_kaputt(tmp_path)),
                     "--ausgabe", str(ziel), "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 0 and not ziel.exists()
    assert "::warning::Hosted-Stand unbekannt" in err and "b.json" in err
    # Gegenprobe: ohne das kaputte Artefakt entsteht aus dem lesbaren die Summe
    # (60 min * 0,010 = 0,60 $) - genau die Teilsumme, die der Fix verhindert.
    ordner = tmp_path / "nur-lesbar"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 60}}), encoding="utf-8")
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(ziel),
                     "--jetzt", JETZT]) == 0
    assert float(ziel.read_text(encoding="utf-8")) == pytest.approx(0.60)


def test_k1_stand_sammeln_ein_unlesbares_artefakt_schreibt_keine_teilsumme(tmp_path, capsys):
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:05:00Z")]}),
        encoding="utf-8")
    ziel = tmp_path / "neu.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(_artefakte_ein_kaputt(tmp_path)),
                     "--jobs", str(jobs), "--lauf", "502", "--ausgabe", str(ziel),
                     "--jetzt", JETZT])
    err = capsys.readouterr().err
    assert code == 1 and not ziel.exists()
    assert "::error::Hosted-Stand unbekannt" in err and "b.json" in err


# --------------------------------------------------------------------------- #
# K2: Bootstrap-Ausweg nennt den lokalen Weg, Kopftext nennt "jeder Lauf"
# --------------------------------------------------------------------------- #

WORKFLOW = ROOT / ".github" / "workflows" / "ks-tests-pc.yml"


# --------------------------------------------------------------------------- #
# Audit Runde 3: Zaehler fragt alle Versuche ab, Teile-Pruefung nur den letzten
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Audit Runde 2 (Schreibfehler): fehlender Verbrauch wird in der Kette markiert
# --------------------------------------------------------------------------- #

MARKE = {"format": 1, "monat": "2026-11", "laeufe": {},
         "unbekannt": "Schreiben gescheitert"}


def test_stand_unbekannt_schreibt_lesbare_marke(tmp_path, capsys, monkeypatch):
    """Die Marke ist absichtlich lesbar (format 1), damit stand-sammeln sie weiterreicht."""
    monkeypatch.setenv("KS_STAND_GRUND", "Jobs-API gescheitert")
    ziel = tmp_path / "stand.json"
    assert ctw.main(["stand-unbekannt", "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    marke = json.loads(ziel.read_text(encoding="utf-8"))
    assert marke["format"] == 1 and marke["monat"] == "2026-11"
    assert marke["laeufe"] == {} and marke["unbekannt"] == "Jobs-API gescheitert"
    capsys.readouterr()


def test_stand_unbekannt_ohne_grund_ist_ein_fehler(tmp_path, capsys, monkeypatch):
    """Ohne Grund keine Marke: sonst stuende ein unbekannter Stand ohne Beleg in der Kette."""
    monkeypatch.delenv("KS_STAND_GRUND", raising=False)
    ziel = tmp_path / "stand.json"
    assert ctw.main(["stand-unbekannt", "--ausgabe", str(ziel), "--jetzt", JETZT]) == 1
    assert not ziel.exists()
    assert "KS_STAND_GRUND" in capsys.readouterr().err


def test_stand_unbekannt_summe_schreibt_keine_summe(tmp_path, capsys):
    """Ein lesbarer Altstand + Marke ergibt keine Teilsumme; der naechste Lauf bleibt lokal."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 60}}), encoding="utf-8")
    (ordner / "marke.json").write_text(json.dumps(MARKE), encoding="utf-8")
    ziel = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(ziel),
                     "--jetzt", JETZT]) == 0
    err = capsys.readouterr().err
    assert not ziel.exists()
    assert "unbekannt" in err and "Schreiben gescheitert" in err


def test_stand_unbekannt_wird_in_den_neuen_stand_weitergetragen(tmp_path, capsys):
    """Die Marke faellt nicht nach drei Laeufen aus dem Fenster: sie wandert in den neuen Stand."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    (ordner / "marke.json").write_text(json.dumps(MARKE), encoding="utf-8")
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"400-1": 12}}), encoding="utf-8")
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"jobs": [
        _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:05:00Z", lauf="500")]}),
        encoding="utf-8")
    ziel = tmp_path / "neu.json"
    assert ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(jobs),
                     "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
    stand = json.loads(ziel.read_text(encoding="utf-8"))
    assert stand["unbekannt"] == "Schreiben gescheitert"
    assert stand["laeufe"] == {"400-1": 12.0, "500-1": 5.0}
    # Der fortgeschriebene Stand haelt den Monat unbekannt (keine Summe).
    neu = tmp_path / "neu"
    neu.mkdir()
    (neu / "stand.json").write_text(ziel.read_text(encoding="utf-8"), encoding="utf-8")
    summe = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(neu), "--ausgabe", str(summe),
                     "--jetzt", JETZT]) == 0
    assert not summe.exists() and "Schreiben gescheitert" in capsys.readouterr().err


def test_stand_unbekannt_kette_waechst_nicht(tmp_path, capsys):
    """GL-28 (#3969): verkettete Gruende werden zerlegt; die Marke bleibt ueber Laeufe gleich lang.

    Vorher zaehlte jede Verkettung aus dem Drei-Stand-Fenster als neuer Grund: die Marke
    wuchs je Lauf etwa aufs Doppelte (2 GB Artefakt, Haenger in "Hosted-Stand holen").
    """
    fenster = [
        dict(MARKE, unbekannt="A"),
        dict(MARKE, unbekannt="B"),
        dict(MARKE, unbekannt="A | B"),
    ]
    jobs = tmp_path / "jobs.json"
    for runde in range(6):
        jobs.write_text(json.dumps({"jobs": [_job(
            ["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:01:00Z",
            lauf=str(600 + runde))]}), encoding="utf-8")
        ordner = tmp_path / f"r{runde}"
        ordner.mkdir()
        for i, stand in enumerate(fenster[-3:]):
            (ordner / f"{i}.json").write_text(json.dumps(stand), encoding="utf-8")
        ziel = tmp_path / f"neu{runde}.json"
        assert ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(jobs),
                         "--ausgabe", str(ziel), "--jetzt", JETZT]) == 0
        fenster.append(json.loads(ziel.read_text(encoding="utf-8")))
        assert fenster[-1]["unbekannt"] == "A | B"
    capsys.readouterr()


def test_stand_unbekannt_alter_monat_zaehlt_nicht_mehr(tmp_path, capsys):
    """Mit dem Monatswechsel faellt die Marke aus der Summe (Budget ist monatlich)."""
    ordner = tmp_path / "alt"
    ordner.mkdir()
    alt = dict(MARKE, monat="2026-10")
    (ordner / "marke.json").write_text(json.dumps(alt), encoding="utf-8")
    (ordner / "a.json").write_text(json.dumps(
        {"format": 1, "monat": "2026-11", "laeufe": {"1": 60}}), encoding="utf-8")
    ziel = tmp_path / "summe.txt"
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(ziel),
                     "--jetzt", JETZT]) == 0
    assert float(ziel.read_text(encoding="utf-8")) == pytest.approx(0.60)
    capsys.readouterr()


# Die Test-IDs tragen den erwarteten Weg; mit W3-E6 (Schwelle 45 %, #1437) wurden alte IDs wie [80-kombi] abgemeldet.
@pytest.mark.parametrize("wert,wunsch", [(44.99, "lokal"), (44.96, "lokal"), (45, "github"),
    (79.99, "github"), (80, "github"), (85, "github"), (89.99, "github"), (90, "github"), (None, "unbekannt"),
    (float("nan"), "unbekannt"), (-1, "unbekannt"), (101, "unbekannt")])
def test_auto_ungerundete_grenzen(tmp_path, wert, wunsch):
    stand = _stand_datei(tmp_path / "summe", "0")
    w = ctw.waehle("auto", "", "10", str(stand), last_zustand="gelesen", last_prozent=wert, sperre="frei")
    assert w["auto_wunsch"] == wunsch
    assert (w["auto_wunsch"] == "unbekannt") == (w["last_zustand"] == "unbekannt")
    assert w["weg"] == ("github" if wunsch == "unbekannt" else wunsch)
    if wert in (44.99, 44.96):
        assert "45,0" in ctw._last_text(w)


@pytest.mark.parametrize("schalter,weg", [("lokal", "lokal"), ("kombi", "kombi"),
    ("github", "github"), ("auto", "github"), ("", "lokal"), ("xyz", "lokal")])
def test_wunsch_bei_jedem_schalter(tmp_path, schalter, weg):
    stand = _stand_datei(tmp_path / "summe", "0")
    w = ctw.waehle(schalter, "", "10", str(stand), last_zustand="gelesen", last_prozent=85, sperre="frei")
    assert w["auto_wunsch"] == "github" and w["weg"] == weg
    if weg == "github":
        assert w["teile"] == 5 and w["teile_schwer"] == 0
        assert [m["runner"] for m in w["matrix"]] == ["windows-latest"] * 5
        assert [m["weg"] for m in w["matrix"]] == ["github"] * 5
    if weg == "kombi":
        assert w["teile_schwer"] == 3 and w["teile"] == 5
        assert [m["weg"] for m in w["matrix"]] == ["lokal"] * 2 + ["github"] * 3
        assert w["matrix"][0]["runner"] == [EIGEN_LABEL, "Windows", "ks-test"]
        assert w["matrix"][2]["runner"] == "windows-latest"


@pytest.mark.parametrize("schalter", ["auto", "kombi"])
# E6: ohne Budgetsperre folgt auto dem github-Wunsch, der Handschalter bleibt kombi.
@pytest.mark.parametrize("budget,summe,fehler,erwartet", [("", "0", "", None),
    ("10", "9", "", "lokal"), ("10", "0", "Kette kaputt", "lokal"),
    ("kaputt", "0", "", "lokal"), ("10", None, "", "lokal"), ("10", "0", "", None)])
def test_auto_und_kombi_budget(tmp_path, schalter, budget, summe, fehler, erwartet):
    stand = tmp_path / "summe"
    if summe is not None:
        _stand_datei(stand, summe)
    w = ctw.waehle(schalter, "", budget, str(stand), fehler, "gelesen", 85, sperre="frei")
    if erwartet is None:
        erwartet = "github" if schalter == "auto" else "kombi"
    assert w["weg"] == erwartet and w["auto_wunsch"] == "github"
    if schalter == "auto" and not budget:
        assert "keine Budgetsperre" in w["grund"]


@pytest.mark.parametrize("schalter,grund", [("lokal", "Schalter lokal"),
    ("", "KS_TEST_WEG nicht gesetzt - lokal | KS_TEST_WEG nicht gesetzt - lokal"),
    ("xyz", "KS_TEST_WEG='xyz' unbekannt - lokal | KS_TEST_WEG='xyz' unbekannt - lokal")])
def test_w2_lokale_ausgabe_bytegleich(schalter, grund):
    w = ctw.waehle(schalter, "", "", None, last_zustand="gelesen", last_prozent=95)
    assert w["weg"] == "lokal" and w["teile"] == 2 and w["grund"] == grund
    assert json.dumps(w["matrix"]) == json.dumps([
        {"teil": 1, "runner": [EIGEN_LABEL, "Windows", "ks-test"], "weg": "lokal"},
        {"teil": 2, "runner": [EIGEN_LABEL, "Windows", "ks-test"], "weg": "lokal"}])


def test_auto_unbekannt_im_echten_cli_eingang(ausgaben, monkeypatch, capsys):
    for k, v in {"KS_TEST_WEG": "auto", "KS_LAST_ZUSTAND": "unbekannt",
                 "KS_LAST_PROZENT": "", "KS_LAST_GRUND": "Quelle aus"}.items():
        monkeypatch.setenv(k, v)
    assert ctw.main(["waehlen"]) == 0
    w = _werte(ausgaben[0])
    assert w["weg"] == "github" and w["teile"] == "5" and w["auto_wunsch"] == "unbekannt"
    assert "unbekannt" in capsys.readouterr().out


def test_dispatch_kombi_und_auto_uebersteuern():
    assert ctw.waehle("github", "kombi", "", None)["weg"] == "kombi"
    assert ctw.waehle("github", "auto", "", None)["weg"] == "lokal"


KOMBI = [(n, [EIGEN_LABEL, "Windows", "ks-test"], f"ks-pc-{n}", "success")
         if n < 3 else HOSTED[n - 1] for n in range(1, 6)]


@pytest.mark.parametrize("fall", ["gut", "teil3_lokal", "teil1_hosted", "vier", "rot"])
def test_kombi_teile_fail_closed(fall):
    jobs = list(KOMBI)
    if fall == "teil3_lokal":
        jobs[2] = (3, [EIGEN_LABEL], "ks-pc", "success")
    elif fall == "teil1_hosted":
        jobs[0] = HOSTED[0]
    elif fall == "vier":
        jobs = jobs[:4]
    elif fall == "rot":
        jobs[4] = (5, ["windows-latest"], "GitHub Actions 5", "failure")
    assert ctw.pruefe_teil_jobs(_jobs(jobs), 5, "kombi")[0] == (fall == "gut")


def test_last_lesen_einmal_mit_oeffner():
    import io
    aufrufe = []
    def oeffner(url, timeout):
        aufrufe.append((url, timeout))
        return io.BytesIO(json.dumps({"status": "success", "data": {"result": [
            {"metric": {"ks_wert": "host_cpu_prozent"}, "value": [1, "79.96"]}]}}).encode())
    last = ctw.last_lesen(url="http://quelle", oeffner=oeffner, cpu_leser=lambda: 10.0)
    assert len(aufrufe) == 1 and aufrufe[0][1] == 2.0
    assert last["last_prozent"] == 79.96 and last["auto_wunsch"] == "github"


def test_last_toter_port_und_absturz(ausgaben, capsys, monkeypatch):
    import psutil
    def cpu_aus():
        raise OSError("psutil kaputt")
    monkeypatch.setattr(psutil, "cpu_percent", lambda **_: cpu_aus())
    assert ctw.main(["last-lesen", "--prometheus-url", "http://127.0.0.1:9"]) == 0
    assert _werte(ausgaben[0])["last_zustand"] == "unbekannt"
    assert "unbekannt" in capsys.readouterr().out
    import lastsicht
    def absturz(**kwargs):
        raise RuntimeError("Probeabsturz")
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", absturz)
    assert "Probeabsturz" in ctw.last_lesen()["last_grund"]


@pytest.mark.parametrize("anzahl", [0, 1, 2, 5])
def test_buendel_dokumentiertes_schema(anzahl):
    from types import SimpleNamespace
    def lauf(cmd, **kw):
        assert cmd == ["mergify", "ci", "queue-info"]
        return SimpleNamespace(returncode=0, stdout=json.dumps({"pull_requests": [
            {"number": i + 1, "scopes": ["backend"]} for i in range(anzahl)]}), stderr="")
    assert ctw.buendel_lesen("pull_request", "mergify/merge-queue/main/x", lauf=lauf)[0] == anzahl


@pytest.mark.parametrize("fall", ["kaputt", "fehlt", "notiz", "dispatch"])
def test_buendel_unlesbar_ist_null_mit_grund(fall):
    from types import SimpleNamespace
    def lauf(*args, **kw):
        if fall == "dispatch":
            pytest.fail("Dispatch darf mergify nicht starten")
        if fall == "fehlt":
            raise FileNotFoundError("mergify fehlt")
        return SimpleNamespace(returncode=1 if fall == "notiz" else 0, stdout="kaputt", stderr="Notiz fehlt")
    n, grund = ctw.buendel_lesen("workflow_dispatch" if fall == "dispatch" else "pull_request",
                                "mergify/merge-queue/main/x", lauf=lauf)
    assert n is None and grund


def test_befund_cli(ausgaben, tmp_path, monkeypatch, capsys):
    env = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1",
           "KS_BEFUND_ZWEIG": "ticket/probe", "KS_BEFUND_SCHALTER": "auto", "KS_WEG": "lokal",
           "KS_TEILE": "2", "KS_TEILE_SCHWER": "0", "KS_AUTO_WUNSCH": "unbekannt",
           "KS_STAND_FEHLER": "", "KS_LAST_ZUSTAND": "unbekannt", "KS_LAST_PROZENT": "",
           "KS_LAST_GRUND": "Quelle aus"}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    ziel = tmp_path / "befund.json"
    assert ctw.main(["befund", "--ausgabe", str(ziel)]) == 0
    b = json.loads(ziel.read_text(encoding="utf-8"))
    assert set(b) == {"format", "lauf", "versuch", "ereignis", "zweig", "schalter", "weg", "auto_wunsch",
                      "last_zustand", "last_prozent", "last_grund", "stand_fehler", "teile", "teile_schwer",
                      "buendel", "buendel_grund"}
    assert b["buendel"] is None and b["buendel_grund"] and b["auto_wunsch"] == "unbekannt"
    capsys.readouterr()


def _monatsprobe(tmp_path, jobs, alt, jetzt=JETZT):
    ordner = tmp_path / "staende"
    ordner.mkdir()
    for i, stand in enumerate(alt):
        (ordner / f"{i}.json").write_text(json.dumps(stand), encoding="utf-8")
    datei, ziel = tmp_path / "jobs.json", tmp_path / "neu.json"
    datei.write_text(json.dumps({"total_count": len(jobs), "jobs": jobs}), encoding="utf-8")
    code = ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(datei),
                     "--lauf", "800", "--ausgabe", str(ziel), "--jetzt", jetzt])
    return code, json.loads(ziel.read_text(encoding="utf-8")) if ziel.exists() else None


def test_e4c_a_ohne_rerun_nichts_verloren(tmp_path, capsys):
    jobs = [_job(["windows-latest"], "2026-10-31T23:50:00Z", "2026-10-31T23:57:00Z") for _ in range(3)]
    jobs.append(_job([EIGEN_LABEL], "2026-11-01T00:20:00Z", None))
    code, s = _monatsprobe(tmp_path, jobs, [], "2026-11-01T00:21:00+00:00")
    assert code == 0 and s["monate"] == {"2026-10": {"800-1": 21}, "2026-11": {"800-1": 0}}
    assert ctw.monats_laeufe([s], "2026-10") == {"800-1": 21}
    assert s["laeufe"] == {"800-1": 0}
    capsys.readouterr()


@pytest.mark.parametrize("falscher_november", [False, True])
def test_e4c_b_h_rerun_ersetzt_falsch_gezaehlten_altstand(tmp_path, capsys, falscher_november):
    jobs = [_job(["windows-latest"], "2026-10-31T10:00:00Z", "2026-10-31T10:20:00Z", 1),
            _job(["windows-latest"], "2026-11-08T10:00:00Z", "2026-11-08T10:06:00Z", 2)]
    alt = [{"format": 1, "monat": "2026-11" if falscher_november else "2026-10",
            "laeufe": {"800-1": 26 if falscher_november else 20}},
           {"format": 1, "monat": "2026-11", "laeufe": {"999-1": 9}}]
    code, s = _monatsprobe(tmp_path, jobs, alt)
    assert code == 0 and s["monate"]["2026-10"] == {"800-1": 20}
    assert s["laeufe"] == {"800-2": 6, "999-1": 9}
    assert sum(v for m in s["monate"].values() for v in m.values()) == 35
    if falscher_november:
        assert max(26, 6) == 26  # Gegenprobe: altes Maximum kann den W2-Fehler nicht berichtigen.
    capsys.readouterr()


def test_e4c_c_job_ueber_grenze_und_utc(tmp_path, capsys):
    code, s = _monatsprobe(tmp_path, [_job(["windows-latest"],
        "2026-11-01T00:59:30+01:00", "2026-11-01T01:03:00+01:00")], [])
    assert code == 0 and s["monate"] == {"2026-10": {"800-1": 4}, "2026-11": {}}
    capsys.readouterr()


def test_e4c_d_e_g_w2_fortfuehrung_und_marke(tmp_path, capsys):
    alt = [{"format": 1, "monat": "2026-11", "laeufe": {"999": 9}, "unbekannt": "Verbrauch fehlt"}]
    code, s = _monatsprobe(tmp_path, [_job(["windows-latest"],
        "2026-11-08T10:00:00Z", "2026-11-08T10:06:00Z")], alt)
    assert code == 0 and s["unbekannt"] == "Verbrauch fehlt"
    # W2 identische JSON-Repräsentation von laeufe im selben Monat.
    assert json.dumps(s["laeufe"]) == json.dumps({"800-1": 6.0, "999-1": 9.0})
    assert ctw.unbekannte_staende([s], "2026-11") == ["Verbrauch fehlt"]
    capsys.readouterr()


@pytest.mark.parametrize("monate", ["Text", {"2026-11": "Text"}, {"": {}},
    {"2026-11": {"800-1": "Text"}}, {"2026-11": {"800-1": float("nan")}}, {"2026-11": {"": 2}}])
def test_e4c_f_unlesbare_monate_kein_stand(tmp_path, capsys, monate):
    code, s = _monatsprobe(tmp_path, [_job([EIGEN_LABEL], None, None)],
        [{"format": 1, "monat": "2026-11", "laeufe": {}, "monate": monate}])
    assert code == 1 and s is None and "unbekannt" in capsys.readouterr().err


def test_kombi_doppelte_teilnummer_rot():
    assert not ctw.pruefe_teil_jobs(_jobs(KOMBI + [KOMBI[0]]), 5, "kombi")[0]


@pytest.mark.parametrize("roh", ["nan", "inf", "-1"])
def test_auto_nicht_endlicher_budgetstand_ist_nicht_lesbar(tmp_path, roh):
    stand = _stand_datei(tmp_path / "summe", roh)
    w = ctw.waehle("auto", "", "10", str(stand), last_zustand="gelesen", last_prozent=85, sperre="frei")
    assert w["weg"] == "lokal" and "kein Hosted-Stand lesbar" in w["grund"]


def test_monat_von_jetzt_ist_utc():
    from datetime import datetime
    assert ctw._monat(datetime.fromisoformat("2026-11-01T00:30:00+01:00")) == "2026-10"


# E5: unveraenderte Rohantworten, Abruf 2026-11-11, Quelle im Teilplan/Praxisbeleg.
E5_FIXTURES = ROOT / "tests/fixtures/ci_testweg"


def _e5_roh(lauf):
    return json.loads((E5_FIXTURES / f"run{lauf}_jobs.json").read_text(encoding="utf-8"))


def _e5_ablehnung(**aenderungen):
    # Konstruiert: gezielte Abweichung von der gemessenen Form fuer Negativ-/Grenztests.
    job = next(j for j in _e5_roh(42583847375)["jobs"] if j["id"] == 129048779338)
    return dict(job, **aenderungen)


@pytest.mark.parametrize("lauf,conclusion", [(42498213290, "success"),
    (42937970910, "skipped"), (42583847375, "skipped"), (42687992336, "cancelled")])
def test_e5_gemessene_nicht_ablehnungen(lauf, conclusion):
    jobs = [j for j in _e5_roh(lauf)["jobs"] if j["conclusion"] == conclusion
            and (conclusion == "cancelled" or EIGEN_LABEL not in j["labels"])]
    assert jobs
    assert all(not ctw.nicht_gestartet(j) for j in jobs)
    if conclusion == "cancelled":
        assert len(jobs) == 2 and all(j["steps"] and j["runner_id"] for j in jobs)
        # Rohbefund weicht vom Plan-Kontext ab: diese beiden Jobs liefen auf eigenen Runnern,
        # kein gemessener hosted-cancelled-Fall. Nicht durch Feldveraenderung kaschieren.
        assert all(EIGEN_LABEL in j["labels"] for j in jobs)


@pytest.mark.parametrize("aenderung,erwartet", [({}, True),
    ({"runner_id": None, "runner_name": None, "steps": None}, True),
    ({"started_at": None, "created_at": None, "completed_at": None}, True),
    ({"name": "ks-tests-teil ${{ matrix.teil }}"}, True),
    ({"conclusion": "cancelled"}, False), ({"conclusion": "skipped"}, False),
    ({"conclusion": "timed_out"}, False), ({"status": "queued"}, False),
    ({"steps": [{"name": "Set up job", "started_at": "2026-11-09T08:08:54Z"}]}, False),
    ({"steps": [{"name": "Tests", "conclusion": "failure"}], "runner_id": 23,
      "runner_name": "GitHub Actions 23"}, False),
    ({"labels": [EIGEN_LABEL]}, False), ({"runner_id": 1}, False),
    ({"runner_name": "Runner"}, False)])
def test_e5_signatur_konstruierte_varianten(aenderung, erwartet):
    assert ctw.nicht_gestartet(_e5_ablehnung(**aenderung)) is erwartet


def test_e5_zahler_bleibt_fail_closed_und_ablehnung_zaehlt():
    for lauf, minuten in [(42583847375, 1), (42572487639, 2)]:
        roh = _e5_roh(lauf)
        assert ctw.rohminuten(roh) == minuten
        assert sum(ctw.versuchs_minuten(roh).values()) == minuten
        monate = ctw.versuchs_minuten_nach_monat(roh, str(lauf), ctw._jetzt("2026-11-09"))
        assert sum(monate["2026-11"].values()) == minuten
    with pytest.raises(ctw.WegFehler, match="Zeitstempel|started_at"):
        ctw.rohminuten({"jobs": [_e5_ablehnung(started_at=None, conclusion="success")]})
    # Negative Zeiten gestarteter Jobs bleiben Fehler, nicht auf 0 begrenzen.
    with pytest.raises(ctw.WegFehler, match="endet vor seinem Start"):
        ctw.rohminuten({"jobs": [_e5_ablehnung(completed_at="2026-11-01T00:00:00Z")]})


def test_e5_gemessene_skipped_zaehlen_null_ohne_sperre():
    for lauf in (42583847375, 42937970910):
        jobs = [j for j in _e5_roh(lauf)["jobs"] if j["conclusion"] == "skipped"]
        assert jobs
        assert any(j["completed_at"] < j["started_at"] for j in jobs)
        assert ctw.rohminuten({"jobs": jobs}) == 0
        assert ctw.sperre_erkennen({"jobs": jobs}, ctw._jetzt("2026-11-09")) is None


@pytest.mark.parametrize("aenderung", [
    {"conclusion": "cancelled"}, {"conclusion": "timed_out"},
    {"conclusion": "failure"}, {"status": "queued"},
    {"steps": [{"name": "Set up job"}]}, {"runner_id": 23}, {"runner_name": "Runner"},
])
def test_e5_nullminuten_nur_fuer_tatsaechlich_skipped(aenderung):
    # Konstruiert: negative Zeit mit abweichender Ausfuehrungsform bleibt fail-closed.
    job = _e5_ablehnung(conclusion="skipped", completed_at="2026-11-01T00:00:00Z")
    job.update(aenderung)
    with pytest.raises(ctw.WegFehler, match="endet vor seinem Start"):
        ctw.rohminuten({"jobs": [job]})


@pytest.mark.parametrize("lauf,jetzt,erwartet", [(42583847375, "2026-11-09", "gesperrt:"),
    (42564653207, "2026-11-09", "frei"), (42567527001, "2026-11-09", "gesperrt:"),
    (42567527001, "2026-12-01", "frei")])
def test_e5_gegenprobe_g1_bis_g4(tmp_path, lauf, jetzt, erwartet):
    ziel = tmp_path / "sperre.txt"
    assert ctw.main(["sperre-gegenprobe", "--jobs", str(E5_FIXTURES / f"run{lauf}_jobs.json"),
                     "--ausgabe", str(ziel), "--jetzt", jetzt]) == 0
    text = ziel.read_text(encoding="utf-8").strip()
    assert text.startswith(erwartet)
    assert ("(Gegenprobe)" in text) == (erwartet == "gesperrt:")


@pytest.mark.parametrize("daten", ["kein JSON", "[]", '{"jobs": null}',
    '{"jobs": [null]}', '{"total_count": 2, "jobs": []}'])
def test_e5_gegenprobe_unlesbar_keine_datei(tmp_path, daten):
    quelle = _stand_datei(tmp_path / "jobs.json", daten)
    ziel = tmp_path / "sperre.txt"
    assert ctw.main(["sperre-gegenprobe", "--jobs", str(quelle), "--ausgabe", str(ziel)]) == 1
    assert not ziel.exists()


@pytest.mark.parametrize("stand", ["gesperrt: Stand", "frei", "", None])
@pytest.mark.parametrize("probe", ["gesperrt: Probe", "frei", "", None])
def test_e5_zustand_g5_g6(tmp_path, stand, probe):
    zustand = ctw.sperre_zustand(stand, probe)
    if stand == "gesperrt: Stand":
        assert zustand == stand
    elif probe == "gesperrt: Probe":
        assert zustand == probe
    elif stand == probe == "frei":
        assert zustand == "frei"
    else:
        assert zustand == ""
    wahl = ctw.waehle("auto", "", "", None, last_zustand="gelesen", last_prozent=85, sperre=zustand)
    assert wahl["weg"] == ("github" if zustand == "frei" else "lokal")
    if zustand.startswith("gesperrt"):
        assert "GitHub hat hosted abgelehnt" in wahl["grund"]
    elif not zustand:
        assert "Sperrstand unbekannt" in wahl["grund"]


def test_e5_restluecke_r3_ohne_marke_neuerer_roter_testfehler():
    # Kein Gedächtnis + neuerer roter Lauf verdeckt Ablehnung; bewusst OFFENE Restluecke.
    neuerer_roter = {"jobs": [_e5_ablehnung(steps=[{"name": "Test", "conclusion": "failure"}],
                                         runner_id=100, runner_name="GitHub Actions 100")]}
    assert ctw.sperre_erkennen(neuerer_roter, ctw._jetzt(JETZT)) is None
    assert ctw.sperre_zustand("frei", "frei") == "frei"


def _e5_stand_cli(tmp_path, jobs, staende, jetzt=JETZT):
    alt = tmp_path / "alt"
    alt.mkdir()
    for n, stand in enumerate(staende):
        _stand_datei(alt / f"{n}.json", json.dumps(stand))
    quelle = _stand_datei(tmp_path / "jobs.json", json.dumps({"jobs": jobs, "total_count": len(jobs)}))
    ziel = tmp_path / "stand.json"
    code = ctw.main(["stand-sammeln", "--artefakte", str(alt), "--jobs", str(quelle),
                     "--ausgabe", str(ziel), "--jetzt", jetzt])
    return code, ziel


@pytest.mark.parametrize("dezember_abgelehnt", [True, False])
def test_e5_monatsgrenze_zwei_versuche_cli(tmp_path, dezember_abgelehnt):
    # Konstruiert: gemessene Form an der von Kontra geforderten Monatsgrenze.
    november = _e5_ablehnung(started_at="2026-11-30T23:50:00Z", completed_at="2026-11-30T23:50:01Z")
    dezember = _e5_ablehnung(started_at="2026-12-01T08:10:00Z", completed_at="2026-12-01T08:10:01Z",
                           run_attempt=2)
    if not dezember_abgelehnt:
        dezember.update(conclusion="success", steps=[{"name": "Tests"}], runner_id=100, runner_name="Runner")
    marke = ctw.sperre_erkennen({"jobs": [november, dezember]}, ctw._jetzt("2026-12-01"))
    assert marke["monat"] == ("2026-12" if dezember_abgelehnt else "2026-11")
    assert marke["erkannt_um"] == (dezember if dezember_abgelehnt else november)["started_at"]
    code, ziel = _e5_stand_cli(tmp_path, [november, dezember], [], "2026-12-01")
    assert code == 0
    stand = json.loads(ziel.read_text(encoding="utf-8"))
    assert ("sperre" in stand) is dezember_abgelehnt
    if dezember_abgelehnt:
        assert stand["sperre"] == marke
    sperre = tmp_path / "sperre"
    # Nur den Stand in einem eigenen Artefaktordner lesen, nicht die Jobs-Datei.
    ordner = tmp_path / "neu"
    ordner.mkdir()
    _stand_datei(ordner / "stand.json", ziel.read_text(encoding="utf-8"))
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(tmp_path / "summe"),
                     "--sperre-ausgabe", str(sperre), "--jetzt", "2026-12-01"]) == 0
    assert sperre.read_text(encoding="utf-8").startswith("gesperrt" if dezember_abgelehnt else "frei")


@pytest.mark.parametrize("altmonat,unbekannt", [("2026-11", False), ("2026-10", False), ("2026-11", True)])
def test_e5_stand_fortfuehren_frueheste_marke(tmp_path, altmonat, unbekannt):
    jobs = [_e5_ablehnung(name=f"ks-tests-teil {n}", id=n) for n in (3, 4, 5)]
    jobs += [_e5_ablehnung(labels=[EIGEN_LABEL], conclusion="success", name=f"ks-tests-teil {n}") for n in (1, 2)]
    marke = ctw.sperre_erkennen({"jobs": jobs}, ctw._jetzt(JETZT))
    assert marke["teile"] == [3, 4, 5] and len(marke["beleg"]) == 3
    assert marke["lauf"] == "42583847375-1"
    altmarke = dict(marke, monat=altmonat, erkannt_um=f"{altmonat}-01T00:00:00Z")
    alt = dict(format=1, monat="2026-11", laeufe={}, sperre=altmarke)
    if unbekannt:
        alt["unbekannt"] = "Upload/Kette ausgefallen"
    code, ziel = _e5_stand_cli(tmp_path, jobs, [alt])
    assert code == 0
    stand = json.loads(ziel.read_text(encoding="utf-8"))
    assert stand["sperre"] == (altmarke if altmonat == "2026-11" else marke)
    assert ("unbekannt" in stand) is unbekannt


@pytest.mark.parametrize("fall", ["kein_stand", "altformat", "marke", "vormonat", "unbekannt", "text", "grund_leer", "monat_falsch", "json_kaputt"])
def test_e5_stand_summe_vertrag_und_k1(tmp_path, fall):
    ordner = tmp_path / "alt"
    ordner.mkdir()
    marke = ctw.sperre_erkennen(_e5_roh(42583847375), ctw._jetzt(JETZT))
    stand = dict(format=1, monat="2026-11", laeufe={"100-1": 10})
    if fall not in ("kein_stand", "altformat", "json_kaputt"):
        stand["sperre"] = marke
    if fall == "vormonat":
        marke["monat"] = "2026-10"
    elif fall == "unbekannt":
        stand["unbekannt"] = "Verbrauch verloren"
    elif fall == "text":
        stand["sperre"] = "gesperrt"
    elif fall == "grund_leer":
        marke["grund"] = ""
    elif fall == "monat_falsch":
        marke["monat"] = "2026-13"
    if fall != "kein_stand":
        _stand_datei(ordner / "stand.json", "kaputt" if fall == "json_kaputt" else json.dumps(stand))
    sperre, summe = tmp_path / "sperre", tmp_path / "summe"
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(summe),
                     "--sperre-ausgabe", str(sperre), "--jetzt", JETZT]) == 0
    if fall in ("text", "grund_leer", "monat_falsch", "json_kaputt"):
        assert not sperre.exists() and not summe.exists()
        jobs = _stand_datei(tmp_path / "jobs.json", json.dumps({"jobs": [_e5_ablehnung()]}))
        assert ctw.main(["stand-sammeln", "--artefakte", str(ordner), "--jobs", str(jobs),
                         "--ausgabe", str(tmp_path / "neu"), "--jetzt", JETZT]) == 1
    else:
        assert sperre.read_text(encoding="utf-8").startswith(
            "gesperrt:" if fall in ("marke", "unbekannt") else "frei")
        assert summe.exists() is (fall not in ("kein_stand", "unbekannt"))


def test_e5_teile_hinweis_nur_ablehnung():
    abgelehnt = _e5_ablehnung(name="ks-tests-teil 1")
    ok, zeilen = ctw.pruefe_teil_jobs({"jobs": [abgelehnt]}, 5, "github")
    assert not ok and any("conclusion 'failure'" in z for z in zeilen)
    assert any("von GitHub nicht gestartet" in z and "PR neu einreihen" in z for z in zeilen)
    abgelehnt.update(steps=[{"name": "Tests", "conclusion": "failure"}], runner_id=100, runner_name="Runner")
    ok, zeilen = ctw.pruefe_teil_jobs({"jobs": [abgelehnt]}, 5, "github")
    assert not ok and not any("von GitHub nicht gestartet" in z for z in zeilen)


@pytest.mark.parametrize("schalter", ["auto", "kombi", "github", "lokal", "", "xyz"])
@pytest.mark.parametrize("budget", ["", "10", "kaputt"])
@pytest.mark.parametrize("sperre", ["frei", "gesperrt: Grund", "unbekannt", None])
@pytest.mark.parametrize("last", [30, 44.9, 45.0, 85, 95, 70, None])
def test_e5_wegewahl_kreuzprodukt(tmp_path, schalter, budget, sperre, last):
    stand = _stand_datei(tmp_path / "summe", "0")
    w = ctw.waehle(schalter, "", budget, str(stand), last_zustand="gelesen", last_prozent=last, sperre=sperre)
    erwartung = {"auto": "lokal" if last is not None and last < 45 else "github",
                 "kombi": "kombi", "github": "github", "lokal": "lokal", "": "lokal", "xyz": "lokal"}[schalter]
    if erwartung != "lokal":
        if sperre == "gesperrt: Grund" or (schalter == "auto" and sperre != "frei") or budget == "kaputt":
            erwartung = "lokal"
    assert w["weg"] == erwartung
    if erwartung == "kombi":
        assert w["teile_schwer"] == 3 and [m["weg"] for m in w["matrix"]] == ["lokal"] * 2 + ["github"] * 3
    elif erwartung == "github":
        assert w["teile"] == 5
    if schalter in ("lokal", "", "xyz"):
        original = ctw.waehle(schalter, "", budget, str(stand), last_zustand="gelesen", last_prozent=last, sperre="frei")
        assert {k: v for k, v in w.items() if k != "sperre"} == {k: v for k, v in original.items() if k != "sperre"}


def test_e5_cli_leere_umgebung_und_ohne_budget(ausgaben, monkeypatch, capsys):
    for k, v in {"KS_TEST_WEG": "auto", "KS_LAST_ZUSTAND": "gelesen", "KS_LAST_PROZENT": "85",
                 "KS_HOSTED_BUDGET_USD": "", "KS_HOSTED_SPERRE": ""}.items():
        monkeypatch.setenv(k, v)
    assert ctw.main(["waehlen"]) == 0
    assert _werte(ausgaben[0])["weg"] == "lokal"
    assert "Sperrstand unbekannt" in capsys.readouterr().out
    monkeypatch.setenv("KS_HOSTED_SPERRE", "frei")
    assert ctw.main(["waehlen"]) == 0
    assert _werte(ausgaben[0])["weg"] == "github"


def test_e5_juengste_ablehnung_selber_monat_und_api_null_grenze():
    roh = _e5_roh(42572487639)
    abgelehnte = [j for j in roh["jobs"] if ctw.nicht_gestartet(j)]
    assert len(abgelehnte) == 2
    marke = ctw.sperre_erkennen(roh, ctw._jetzt(JETZT))
    assert marke["erkannt_um"] == max(j["started_at"] for j in abgelehnte)
    # Konstruiert: im Plan zugelassene null/fehlende API-Felder, keine Pipeline-Defaults.
    job = _e5_ablehnung()
    for k in ("started_at", "completed_at", "steps", "runner_id", "runner_name", "labels"):
        del job[k]
    assert ctw.nicht_gestartet(job)
    assert ctw.sperre_erkennen({"jobs": [job]}, ctw._jetzt(JETZT))["erkannt_um"] == job["created_at"]
    del job["created_at"]
    assert ctw.sperre_erkennen({"jobs": [job]}, ctw._jetzt(JETZT))["erkannt_um"] == "2026-11-08T12:00:00Z"


def test_e5_konsumenten_kette_mit_unveraendertem_abgelehnten_job(tmp_path, ausgaben, monkeypatch):
    # L5-0: vollstaendige, unveraenderte Rohantwort direkt an den CLI-Konsumenten.
    ziel = tmp_path / "stand.json"
    quelle = E5_FIXTURES / "run42583847375_jobs.json"
    assert ctw.main(["stand-sammeln", "--jobs", str(quelle), "--lauf", "42583847375",
                     "--artefakte", str(tmp_path / "leer"), "--ausgabe", str(ziel),
                     "--jetzt", "2026-11-09"]) == 0
    marke = json.loads(ziel.read_text(encoding="utf-8"))["sperre"]
    assert marke["teile"] == [] and marke["beleg"][0]["name"] == "Static checks"
    assert marke["beleg"][0]["id"] == 129048779338
    assert marke["beleg"][0]["schritte"] == 0
    ordner = tmp_path / "neu"
    ordner.mkdir()
    _stand_datei(ordner / "stand.json", ziel.read_text(encoding="utf-8"))
    sperre, summe = tmp_path / "sperre", tmp_path / "summe"
    assert ctw.main(["stand-summe", "--artefakte", str(ordner), "--ausgabe", str(summe),
                     "--sperre-ausgabe", str(sperre), "--jetzt", "2026-11-09"]) == 0
    assert float(summe.read_text(encoding="utf-8")) == pytest.approx(0.01)
    assert sperre.read_text(encoding="utf-8").startswith("gesperrt:")
    probe = tmp_path / "probe"
    assert ctw.main(["sperre-gegenprobe", "--jobs", str(quelle), "--ausgabe", str(probe),
                     "--jetzt", "2026-11-09"]) == 0
    assert probe.read_text(encoding="utf-8").startswith("gesperrt:")
    assert "(Gegenprobe)" in probe.read_text(encoding="utf-8")
    for k, v in {"KS_TEST_WEG": "auto", "KS_LAST_ZUSTAND": "gelesen", "KS_LAST_PROZENT": "85",
                 "KS_HOSTED_BUDGET_USD": "", "KS_HOSTED_SPERRE": sperre.read_text(encoding="utf-8").strip()}.items():
        monkeypatch.setenv(k, v)
    assert ctw.main(["waehlen", "--stand", str(summe)]) == 0
    assert _werte(ausgaben[0])["weg"] == "lokal"
    assert "GitHub hat hosted abgelehnt" in _werte(ausgaben[0])["grund"]
    monkeypatch.setenv("KS_HOSTED_SPERRE", "frei")
    assert ctw.main(["waehlen", "--stand", str(summe)]) == 0
    assert _werte(ausgaben[0])["weg"] == "github"

# GL-12 (#2986): Fall "Last unbekannt" umgestellt (burst_kette None -> github, Wahl unbekannt); alte IDs [..-None-lokal-N] ersetzt durch [..-None-github-N].


# #3643: KS_BURST_ORT. Ort github waehlt im Burst github unabhaengig von Kette und Last.
@pytest.mark.parametrize("anzahl", [0, 1, 2])
@pytest.mark.parametrize("last", [10, 44.9, 80])
@pytest.mark.parametrize("zweig", ["mergify/merge-queue/abc", "main", ""])
def test_burst_ort_github_waehlt_github_ohne_kette_und_last(anzahl, last, zweig):
    from types import SimpleNamespace

    def git(args, **kwargs):
        text = "a" * 40 if args[1] == "merge-base" else "\n".join(
            [f"Merge of #{n + 1}" for n in range(anzahl)])
        return SimpleNamespace(returncode=0, stdout=text, stderr="")
    w = ctw.waehle("burst", "", "", None, sperre="frei", last_zustand="gelesen",
                   last_prozent=last, zweig=zweig, git=git, burst_ort="github")
    assert w["weg"] == "github" and w["teile"] == 5
    assert "Ort github" in w["grund"] and not w["warnung"]


@pytest.mark.parametrize("ort", [None, "", "  ", "auto", "AUTO"])
def test_burst_ort_leer_oder_auto_ist_bestand(ort):
    from types import SimpleNamespace
    git = lambda args, **kw: SimpleNamespace(  # noqa: E731
        returncode=0, stdout="a" * 40 if args[1] == "merge-base" else "", stderr="")
    w = ctw.waehle("burst", "", "", None, sperre="frei", last_zustand="gelesen",
                   last_prozent=10, zweig="mergify/merge-queue/abc", git=git, burst_ort=ort)
    assert w["weg"] == "lokal" and w["teile"] == 2 and "Ort" not in w["grund"]
    assert "KS_BURST_ORT" not in w["warnung"]


def test_burst_ort_unbekannt_warnt_und_wirkt_wie_auto():
    from types import SimpleNamespace
    git = lambda args, **kw: SimpleNamespace(  # noqa: E731
        returncode=0, stdout="a" * 40 if args[1] == "merge-base" else "", stderr="")
    w = ctw.waehle("burst", "", "", None, sperre="frei", last_zustand="gelesen",
                   last_prozent=10, zweig="mergify/merge-queue/abc", git=git, burst_ort="hosted")
    assert w["weg"] == "lokal"
    assert "KS_BURST_ORT='hosted' unbekannt - wie auto" in w["warnung"]


@pytest.mark.parametrize("sperre,budget,erwartet", [
    ("gesperrt:2026-12", "", "GitHub hat hosted abgelehnt"),
    ("unbekannt", "", "Sperrstand unbekannt"),
    ("frei", "abc", "KS_HOSTED_BUDGET_USD ungueltig"),
])
def test_burst_ort_github_sperre_und_budget_fallen_auf_lokal(sperre, budget, erwartet):
    w = ctw.waehle("burst", "", budget, None, sperre=sperre, last_zustand="gelesen",
                   last_prozent=10, zweig="mergify/merge-queue/abc", burst_ort="github")
    assert w["weg"] == "lokal" and w["teile"] == 2 and erwartet in w["warnung"]


def test_burst_ort_nur_im_burst_wirksam():
    w = ctw.waehle("lokal", "", "", None, sperre="frei", burst_ort="github")
    assert w["weg"] == "lokal"


def test_burst_ort_cli_liest_umgebung(ausgaben, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_HEAD_REF", "mergify/merge-queue/abc")
    monkeypatch.setenv("KS_BURST_ORT", "github")
    monkeypatch.setenv("KS_HOSTED_SPERRE", "frei")
    monkeypatch.setenv("KS_LAST_ZUSTAND", "gelesen")
    monkeypatch.setenv("KS_LAST_PROZENT", "10")
    code, _err = _wahl(capsys, variable="burst")
    assert code == 0 and _werte(ausgaben[0])["weg"] == "github"
    assert "Ort github" in ausgaben[1].read_text(encoding="utf-8")
