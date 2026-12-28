"""GL-5 Landung 3 E8: Pruefreihe in `.pre-commit-config.yaml`, Kleber `scripts/vortest_hook.py`,
`befunde_schutz.py --ohne-tests` und die Zeiten-Auswertung `scripts/vortest_zeiten.py`.

Die Tests starten keinen Kindprozess: die Git- und Pruefer-Aufrufe der Kleber sind ersetzt, geprueft wird,
WAS aufgerufen wird (Argumente, Bereich, Stufe) und dass nichts still gruen wird."""
from pathlib import Path

import pytest
import yaml

import befunde_schutz
import vortest_hook
import vortest_zeiten
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

ROOT = Path(__file__).resolve().parents[1]
KONFIG = ROOT / ".pre-commit-config.yaml"


def _hooks():
    config = yaml.safe_load(KONFIG.read_text(encoding="utf-8"))
    return {h["id"]: h for repo in config["repos"] for h in repo["hooks"]}


# --- Konfiguration: Stufe manual, Warteschlange unveraendert ---------------------------------

def test_standardlauf_der_warteschlange_bleibt_ruff_und_grossdatei():
    hooks = _hooks()
    standard = {i for i, h in hooks.items() if "pre-commit" in h.get("stages", ["pre-commit"])}
    assert standard == {"ruff", "check-added-large-files", "bandit"}
    for i in ("ruff", "check-added-large-files", "bandit"):
        assert hooks[i]["stages"] == ["pre-commit", "manual"]


def test_jede_pruefung_des_klebers_hat_einen_hook_nur_in_der_stufe_manual():
    hooks = _hooks()
    for name in vortest_hook.PRUEFUNGEN:
        h = hooks["vortest-" + name]
        assert h["stages"] == ["manual"], name
        # Einzige Ausnahme: der Kern-Test laeuft nur bei geaenderter AGENTS.md (kein always_run, `files`).
        assert h["pass_filenames"] is False and h.get("always_run", False) is (name != "kerntest"), name
        assert h["language"] == "system", name
        assert h["entry"].endswith("scripts/vortest_hook.py " + name), name
    assert {i for i in hooks if i.startswith("vortest-")} == {"vortest-" + n for n in vortest_hook.PRUEFUNGEN}


def test_keine_testdatei_in_der_pruefreihe():
    # Aufnahme-Regel (Hans 2026-11-24, "kein Test aus dem Bau-Graphen"): kein Hook startet pytest.
    # Ausnahme (Hans 2026-11-25): der Kern-Test bei geaenderter AGENTS.md, nur ueber den Kleber `kerntest`.
    for i, h in _hooks().items():
        if i.startswith("vortest-"):
            assert "pytest" not in h["entry"] and "pytest" not in " ".join(h.get("args", [])), i
    quelle = (ROOT / "scripts" / "vortest_hook.py").read_text(encoding="utf-8")
    # pytest darf NUR in den zwei benannten Pruefern vorkommen (Kern-Test, E14-Sammellauf), jeder andere Aufruf bleibt rot.
    import ast
    baum = ast.parse(quelle)
    orte = set()
    for f in ast.walk(baum):
        if isinstance(f, ast.FunctionDef):
            if any(isinstance(n, ast.Constant) and n.value == "pytest" for n in ast.walk(f)):
                orte.add(f.name)
    ausserhalb = [n for n in baum.body if not isinstance(n, ast.FunctionDef)
                  and any(isinstance(c, ast.Constant) and c.value == "pytest" for c in ast.walk(n))]
    assert orte == {"kerntest", "testliste_vergleich"} and not ausserhalb, (orte, ausserhalb)
    # der Sammellauf in testliste_vergleich ist nur ein Collect: jede Argumentliste mit "pytest" traegt --collect-only
    for f in baum.body:
        if isinstance(f, ast.FunctionDef) and f.name == "testliste_vergleich":
            listen = [n for n in ast.walk(f) if isinstance(n, ast.List)
                      and any(isinstance(e, ast.Constant) and e.value == "pytest" for e in n.elts)]
            assert listen, "kein pytest-Aufruf gefunden"
            for n in listen:
                assert any(isinstance(e, ast.Constant) and e.value == "--collect-only" for e in n.elts)


# --- Kern-Test bei geaenderter AGENTS.md (Hans 2026-11-25) -------------------------------------

def test_kerntest_hook_nur_bei_agents_md():
    h = _hooks()["vortest-kerntest"]
    assert h["stages"] == ["manual"] and h["language"] == "system" and h["pass_filenames"] is False
    assert h["files"] == r"^AGENTS\.md$"
    assert "always_run" not in h or h["always_run"] is False  # sonst liefe er auch ohne AGENTS.md
    assert h["entry"].endswith("scripts/vortest_hook.py kerntest")


def test_kerntest_ruft_den_kern_test_aus_testgate_klassen(monkeypatch):
    import testgate_klassen
    liste = []
    monkeypatch.setattr(vortest_hook, "_py", lambda *a: liste.append(a) or 7)
    assert vortest_hook.pruefe("kerntest") == 7  # Exit-Code wird durchgereicht, kein Bereich noetig
    assert liste == [("-m", "pytest", testgate_klassen.KERNTEST, "-q", "-p", "no:cacheprovider")]
    assert "test_kernumbau_beispiele" in testgate_klassen.KERNTEST


def test_lauf_ohne_agents_md_startet_den_kern_test_nicht():
    """pre-commit selbst filtert nach `files`: ein Bereich ohne AGENTS.md ueberspringt den Hook (Beleg im Klon,
    siehe Bauplan GL-5 Landung 3). Hier: das Filtermuster trifft genau AGENTS.md im Hauptordner."""
    import re
    muster = re.compile(_hooks()["vortest-kerntest"]["files"])
    assert muster.search("AGENTS.md")
    for fremd in ("docs/AGENTS.md", "AGENTS.md.bak", "scripts/vortest_hook.py", "agents/_overview.md"):
        assert not muster.search(fremd), fremd


# --- Kleber: Bereich und Argumente ------------------------------------------------------------

@pytest.fixture
def aufrufe(monkeypatch):
    liste = []
    monkeypatch.setattr(vortest_hook, "_py", lambda *a: liste.append(a) or 0)
    monkeypatch.setattr(vortest_hook, "_lauf", lambda befehl: liste.append(tuple(befehl)) or 0)
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("origin/main", "KOPF", "BASIS"))
    monkeypatch.setattr(vortest_hook, "index_pruefen", lambda kopf, basis: liste.append(("index", kopf, basis)))
    monkeypatch.delenv("KS_VORTEST_WEG", raising=False)
    return liste


def test_bereich_ohne_umgebung_ist_laut(monkeypatch):
    monkeypatch.delenv("PRE_COMMIT_FROM_REF", raising=False)
    monkeypatch.delenv("PRE_COMMIT_TO_REF", raising=False)
    assert vortest_hook.main(["secret"]) == 1


def test_index_pruefungen_pruefen_den_index_und_nehmen_den_bereich(aufrufe):
    for name, skript, option in (("secret", "ks_gate.py", "--msg-bereich"),
                                 ("schrumpf", "schrumpf_pruefung.py", "--bereich"),
                                 ("fenster", "fenster_pruefung.py", "--bereich")):
        aufrufe.clear()
        assert vortest_hook.pruefe(name) == 0
        assert aufrufe[0] == ("index", "KOPF", "BASIS")
        assert aufrufe[1] == ("scripts/" + skript, option, "BASIS..KOPF")


def test_schwer_fragt_gegen_den_von_ref_und_testlisten_braucht_keinen_bereich(aufrufe, monkeypatch):
    assert vortest_hook.pruefe("schwer") == 0
    assert aufrufe[-1][:4] == ("scripts/testgate_klassen.py", "schwer", "--gegen", "origin/main")
    monkeypatch.setattr(vortest_hook, "bereich", lambda: pytest.fail("testlisten/integritaet brauchen keinen Bereich"))
    aufrufe.clear()
    assert vortest_hook.pruefe("testlisten") == 0 and aufrufe == [("scripts/testgate_klassen.py", "check")]
    aufrufe.clear()
    assert vortest_hook.pruefe("integritaet") == 0 and aufrufe == [("integrity_check.py", "--check")]


def test_befund_schutz_laeuft_ohne_tests(aufrufe):
    assert vortest_hook.pruefe("befund-schutz") == 0
    assert aufrufe[-1] == ("scripts/befunde_schutz.py", "--basis", "BASIS", "--kopf", "KOPF", "--ohne-tests")


def test_gitleaks_fehlt_ist_laut(aufrufe, monkeypatch):
    monkeypatch.delenv("KS_GITLEAKS", raising=False)
    monkeypatch.setattr(vortest_hook.shutil, "which", lambda name: None)
    assert vortest_hook.main(["gitleaks"]) == 1
    monkeypatch.setenv("KS_GITLEAKS", "C:/x/gitleaks.exe")
    assert vortest_hook.pruefe("gitleaks") == 0
    assert aufrufe[-1][:5] == ("C:/x/gitleaks.exe", "git", "--redact", "--no-banner", "--verbose")
    assert aufrufe[-1][5] == "--log-opts=BASIS..KOPF"


def test_papier_pruefer_nehmen_die_geaenderten_papiere(aufrufe, monkeypatch):
    monkeypatch.setattr(vortest_hook, "geaenderte_papiere", lambda b, k: (["docs/a/BAUPLAN_X.md"], []))
    assert vortest_hook.pruefe("docwacht") == 0
    assert aufrufe[-1][-1] == "docs/a/BAUPLAN_X.md" and "docwacht_bauplan_waechter" in aufrufe[-1][4]
    aufrufe.clear()
    assert vortest_hook.pruefe("papier-check") == 0       # keine Papiere unter docs/: nichts zu pruefen
    assert aufrufe == []


# --- hosted: nichts wird uebersprungen (E11-Folge) ----------------------------------------------

def test_kein_ueberspring_mechanismus_mehr():
    """Messung E11 Phase B (Lauf 45504543941): Docwacht, papier_check und Befund-Schutz-check liefen hosted wirklich
    und gruen, `wurzeln` scheiterte nicht; die Ueberspring-Liste ist zurueckgebaut."""
    for name in ("NUR_VORTEST_RUNNER", "hosted", "uebersprungen"):
        assert not hasattr(vortest_hook, name), name


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "befund-schutz", "secret", "schrumpf", "fenster",
                                  "testlisten", "schwer", "integritaet", "gitleaks", "kerntest"])
def test_hosted_ruft_jeden_pruefer_wirklich_auf(aufrufe, monkeypatch, capsys, name):
    monkeypatch.setenv("KS_VORTEST_WEG", "github")
    monkeypatch.setenv("KS_GITLEAKS", "gitleaks.exe")
    monkeypatch.setattr(vortest_hook, "geaenderte_papiere",
                        lambda b, k: (["docs/a/BAUPLAN_X.md"], ["docs/a/x.md"]))
    assert vortest_hook.pruefe(name) == 0
    assert aufrufe, name
    assert "uebersprungen" not in capsys.readouterr().out


# --- Index-Wache: kein stilles Gruen bei leerem Index ------------------------------------------

def _git_antworten(monkeypatch, head, diff_rc):
    def fake(*args):
        if args[0] == "rev-parse" and args[-1] == "HEAD":
            return 0, head, ""
        if args[0] == "rev-parse":
            return 0, "KOPFSHA", ""
        if args[0] == "diff":
            return diff_rc, "", ""
        raise AssertionError(args)
    monkeypatch.setattr(vortest_hook, "_git", fake)


def test_index_wache_gruen_nur_bei_basis_und_kopf_im_index(monkeypatch):
    _git_antworten(monkeypatch, "BASIS", 0)
    vortest_hook.index_pruefen("KOPF", "BASIS")
    for head, rc in (("KOPFSHA", 0), ("BASIS", 1)):
        _git_antworten(monkeypatch, head, rc)
        with pytest.raises(vortest_hook.HookFehler) as exc:
            vortest_hook.index_pruefen("KOPF", "BASIS")
        assert "git reset --soft BASIS" in str(exc.value)


# --- befunde_schutz --ohne-tests ---------------------------------------------------------------

def test_ohne_tests_startet_keine_testdatei_und_meldet_es(capsys):
    gerufen = []
    code = befunde_schutz.lauf([f"{_REL_BEFUNDE}/x.md"], check_fn=lambda: 0,
                               pytest_fn=lambda d: gerufen.append(d) or 0, ohne_tests=True)
    assert code == 0 and gerufen == []
    assert capsys.readouterr().out.splitlines()[-1] == "befunde_schutz=gruen-ohne-tests"


def test_ohne_tests_check_rot_bleibt_rot(capsys):
    code = befunde_schutz.lauf([f"{_REL_BEFUNDE}/x.md"], check_fn=lambda: 1, ohne_tests=True)
    assert code == 2 and "befunde_schutz=rot" in capsys.readouterr().out


def test_standard_startet_weiter_die_testdateien():
    gerufen = []
    assert befunde_schutz.lauf([f"{_REL_BEFUNDE}/x.md"], check_fn=lambda: 0,
                               pytest_fn=lambda d: gerufen.append(d) or 0) == 0
    assert tuple(gerufen[0]) == befunde_schutz.TESTDATEIEN


def test_ohne_tests_ist_ein_kommandozeilenschalter(tmp_path, monkeypatch, capsys):
    liste = tmp_path / "liste.txt"
    liste.write_text("README.md\n", encoding="utf-8")
    assert befunde_schutz.main(["--dateien", str(liste), "--ohne-tests"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "befunde_schutz=entfaellt"


# --- Zeiten -----------------------------------------------------------------------------------

LOG = """\
[INFO] Installing environment for https://github.com/astral-sh/ruff-pre-commit.
ruff.....................................................................Passed
- hook id: ruff
- duration: 0.38s

check for added large files..............................................Passed
- hook id: check-added-large-files
- duration: 0.86s

Secret-Datei-Schutz und Kern-Budget (scripts/ks_gate.py).................Passed
- hook id: vortest-secret
- duration: 1.25s

Docwacht (nur Vortest-Runner)............................................Failed
- hook id: vortest-docwacht
- duration: 2.50s
- exit code: 2

ks_docwacht: HALT

Befund-Schutz check ohne Tests (nur Vortest-Runner)......(no files to check)Skipped
"""


def test_zeiten_aus_dem_pre_commit_log():
    p = vortest_zeiten.lies_pruefungen(LOG)
    assert [(i, e, s) for i, _n, e, s in p] == [
        ("ruff", "Passed", 0.38), ("check-added-large-files", "Passed", 0.86),
        ("vortest-secret", "Passed", 1.25), ("vortest-docwacht", "Failed", 2.5),
        ("Befund-Schutz check ohne Tests (nur Vortest-Runner)", "Skipped", None)]
    zeilen, summe = vortest_zeiten.tabelle(p)
    assert summe == pytest.approx(4.99) and "Summe der Pruefschritte" in zeilen[-1]


def test_zeiten_aus_job_log_mit_zeitstempel():
    log = "\n".join("2026-11-24T10:00:0%d.1234567Z %s" % (i % 10, z) for i, z in enumerate(LOG.splitlines()))
    assert [s for *_x, s in vortest_zeiten.lies_pruefungen(log)] == [0.38, 0.86, 1.25, 2.5, None]


def test_summe_ohne_pruefung_ist_laut_und_schreibt_zusammenfassung(tmp_path, monkeypatch, capsys):
    leer = tmp_path / "leer.txt"
    leer.write_text("nichts\n", encoding="utf-8")
    assert vortest_zeiten.main(["summe", "--log", str(leer)]) == 1
    log = tmp_path / "lauf.txt"
    log.write_text(LOG, encoding="utf-8")
    ziel = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(ziel))
    assert vortest_zeiten.main(["summe", "--log", str(log)]) == 0
    assert "| ruff | Passed | 0.38 |" in ziel.read_text(encoding="utf-8")
    assert "UEBER DER GRENZE" not in capsys.readouterr().out


def test_zeiten_auswertung_mit_attrappe_der_jobs_schnittstelle():
    import json

    def gh(args):
        pfad = args[0]
        if "/workflows/" in pfad:
            return json.dumps({"workflow_runs": [{"id": 1}, {"id": 2}]})
        if pfad.endswith("per_page=100"):
            lauf = pfad.split("/runs/")[1].split("/")[0]
            return json.dumps({"jobs": [{"id": int(lauf) * 10, "name": "ks-vortest-test", "conclusion": "success",
                                         "runner_name": "ks-vortest-1", "created_at": "2026-11-24T10:00:00Z",
                                         "started_at": "2026-11-24T10:00:0%dZ" % (int(lauf) * 2)}]})
        return LOG
    ergebnisse = vortest_zeiten.sammle(20, "ks-vortest.yml", gh=gh)
    assert [e["wartezeit_s"] for e in ergebnisse] == [2.0, 4.0]
    text = "\n".join(vortest_zeiten.auswerten(ergebnisse))
    assert "Summe der Pruefschritte: Median 4.99 s" in text and "ruff" in text


def test_zeiten_findet_den_einen_job_ks_vortest():
    # #5809 N2: in ks-bau heisst der Pruef-Job `ks-vortest`. Wo es `ks-vortest-test` gibt (kalter-stern), ist
    # `ks-vortest` nur der Ergebnis-Job ohne Pruefzeilen und zaehlt nicht.
    import json

    def job(nr, name):
        return {"id": nr, "name": name, "conclusion": "success", "runner_name": "r",
                "created_at": "2026-11-24T10:00:00Z", "started_at": "2026-11-24T10:00:02Z"}

    jobs = {"1": [job(10, "ks-vortest")], "2": [job(21, "ks-vortest"), job(20, "ks-vortest-test")]}
    logs = []

    def gh(args):
        pfad = args[0]
        if "/workflows/" in pfad:
            return json.dumps({"workflow_runs": [{"id": 1}, {"id": 2}]})
        if pfad.endswith("per_page=100"):
            return json.dumps({"jobs": jobs[pfad.split("/runs/")[1].split("/")[0]]})
        logs.append(pfad.split("/jobs/")[1].split("/")[0])
        return LOG

    assert len(vortest_zeiten.sammle(20, "ks-vortest.yml", gh=gh)) == 2
    assert logs == ["10", "20"]


# --- geaenderte Papiere (Auswahl wie frueher `ticket_sitzung._papier_pruefen`) ---------------------

def test_geaenderte_papiere_umlaut_pfad_und_inhaltsgleiche_verschiebung(monkeypatch):
    # Audit R1 A2 (frueher test_l2b_umlaut_pfad...): ohne core.quotePath=false fiele ein Umlaut-Pfad durch den
    # Filter; eine inhaltsgleiche Verschiebung (R100) ist kein geaendertes Papier.
    aufrufe = []
    ausgabe = "\n".join([
        f"A\t{_REL_VORHABEN}/memos/MEMO_\u00dcbung.md",
        f"M\t{_REL_VORHABEN}/bau-system/1-x/BAUPLAN_X.md",
        "R100\tdocs/alt/MEMO_A.md\tdocs/neu/MEMO_A.md",
        "M\tscripts/x.py",
        "A\tREADME.md",
    ])
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: aufrufe.append(a) or (0, ausgabe, ""))
    plaene, docs = vortest_hook.geaenderte_papiere("BASIS", "KOPF")
    assert "core.quotePath=false" in aufrufe[0] and "--find-renames=100%" in aufrufe[0]
    assert aufrufe[0][-1] == "BASIS..KOPF"
    assert f"{_REL_VORHABEN}/memos/MEMO_\u00dcbung.md" in docs
    assert plaene == [f"{_REL_VORHABEN}/bau-system/1-x/BAUPLAN_X.md"]
    assert "docs/neu/MEMO_A.md" not in docs and "README.md" not in docs


def test_geaenderte_papiere_git_fehler_ist_laut(monkeypatch):
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (128, "", "kaputt"))
    with pytest.raises(vortest_hook.HookFehler):
        vortest_hook.geaenderte_papiere("B", "K")


# --- E14: Testlisten-Vergleich nur bei entfernten/umbenannten Tests (Hans 2026-11-25 "ja") -------

def test_testliste_hook_ohne_files_filter_aber_always_run():
    # `files: ^tests/` waere falsch: pre-commit verwirft geloeschte Dateien (Klon-Probe), ein reiner Test-Abbau liefe nicht.
    h = _hooks()["vortest-testliste"]
    assert h["stages"] == ["manual"] and h["language"] == "system" and h["pass_filenames"] is False
    assert h["always_run"] is True and "files" not in h
    assert h["entry"].endswith("scripts/vortest_hook.py testliste")


def _lauf_aus(antworten):
    def lauf(*args):
        return antworten.pop(0)
    return lauf


def test_vorfilter_gemeinsame_quelle_ticket_sitzung_zeigt_darauf():
    import inspect
    import ticket_sitzung
    assert "ci_testliste_vergleich.testliste_verdacht" in inspect.getsource(ticket_sitzung._testliste_verdacht)


@pytest.mark.parametrize("antworten,erwartet", [
    ([(0, "M\ttests/a.py\n", ""), (0, "+def test_neu():\n", "")], (False, "")),
    ([(0, "D\ttests/a.py\n", "")], (True, "")),
    ([(0, "R100\ttests/a.py\ttests/b.py\n", "")], (True, "")),
    ([(0, "M\ttests/a.py\n", ""), (0, "-def test_alt():\n", "")], (True, "")),
    ([(0, "M\ttests/a.py\n", ""), (0, "-    async def test_alt():\n", "")], (True, "")),
    ([(0, "", ""), (0, "", "")], (False, "")),
])
def test_vorfilter_regeln(antworten, erwartet):
    import ci_testliste_vergleich
    assert ci_testliste_vergleich.testliste_verdacht(_lauf_aus(list(antworten)), "B", "K") == erwartet


def test_vorfilter_git_fehler_ist_mangel_nie_gruen():
    import ci_testliste_vergleich
    ok, grund = ci_testliste_vergleich.testliste_verdacht(_lauf_aus([(128, "", "kaputt")]), "B", "K")
    assert ok is False and "kaputt" in grund


def test_testliste_ohne_verdacht_ist_uebersprungen_ohne_baum(monkeypatch, capsys):
    import ci_testliste_vergleich
    monkeypatch.setattr(ci_testliste_vergleich, "testliste_verdacht", lambda lauf, b, k: (False, ""))
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: pytest.fail("kein git-Baum ohne Verdacht"))
    assert vortest_hook.testliste_vergleich("B", "K") == 0
    assert "uebersprungen: kein entfernter/umbenannter Test" in capsys.readouterr().out


def test_testliste_vorfilter_fehler_ist_laut(monkeypatch):
    import ci_testliste_vergleich
    monkeypatch.setattr(ci_testliste_vergleich, "testliste_verdacht", lambda lauf, b, k: (False, "git kaputt"))
    with pytest.raises(vortest_hook.HookFehler):
        vortest_hook.testliste_vergleich("B", "K")


def test_testliste_pruefer_nimmt_basis_und_kopf(aufrufe, monkeypatch):
    gerufen = []
    monkeypatch.setattr(vortest_hook, "testliste_vergleich", lambda b, k: gerufen.append((b, k)) or 0)
    assert vortest_hook.pruefe("testliste") == 0
    assert gerufen == [("BASIS", "KOPF")]


def test_zeiten_ausloeser_pruefer_zaehlen_nicht_gegen_die_grenze():
    import vortest_zeiten
    zeilen, summe = vortest_zeiten.tabelle([("vortest-secret", "Secret", "Passed", 2.0),
                                            ("vortest-testliste", "Testliste", "Passed", 65.0)])
    assert summe == pytest.approx(2.0)
    assert any("Ausloeser" in z and "65.00" in z for z in zeilen)
