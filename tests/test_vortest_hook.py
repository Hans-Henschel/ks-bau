"""GL-5 Landung 3 E8: Pruefreihe in `.pre-commit-config.yaml`, Kleber `scripts/vortest_hook.py`,
`befunde_schutz.py --ohne-tests` und die Zeiten-Auswertung `scripts/vortest_zeiten.py`.

Die Git- und Pruefer-Aufrufe der Kleber sind ersetzt; der Bestands-Pfadfehler-Test faehrt einen echten
pytest-Kindprozess. Geprueft wird, WAS aufgerufen wird und dass nichts still gruen wird."""
import io
import re
import sys
from pathlib import Path

import pytest
import yaml

import befunde_schutz
import vortest_hook
import vortest_zeiten
from start_hilfe import verborgen_kwargs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

ROOT = Path(__file__).resolve().parents[1]
KONFIG = ROOT / ".pre-commit-config.yaml"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echter pytest-Kindprozess belegt Hook-Rot und Fundstelle; gemessen 2,10 s (#5578)",
    zustaendig="ticket-5578",
)


def test_secret_ausfall_haelt_budget_ausfall_warnt(tmp_path, monkeypatch, capsys):
    import ks_gate
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(ks_gate, "staged_entries", lambda: [("M", None, "AGENTS.md")])
    monkeypatch.setattr(ks_gate, "_SECRET_ERR", RuntimeError("Secret nicht ladbar"))
    monkeypatch.setattr(ks_gate, "_KERN_BUDGET_ERR", RuntimeError("Budget nicht ladbar"))
    assert ks_gate.main([]) == 1
    aus = capsys.readouterr()
    assert "Pruefung ausgefallen" in aus.err and "Geheimnis-Datei" not in aus.err
    monkeypatch.setattr(ks_gate, "_SECRET_ERR", None)
    assert ks_gate.main([]) == 3
    aus = capsys.readouterr()
    assert "::warning::" in aus.out + aus.err
    assert "kern_budget_ausfall" in summary.read_text(encoding="utf-8")
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("B", "K", "B"))
    monkeypatch.setattr(vortest_hook, "index_pruefen", lambda *a: None)
    for name in ("secret", "integritaet"):
        assert name not in vortest_hook.HINWEIS_PRUEFUNGEN
        for rc in (0, 1, 2, 3, 4, 10):
            monkeypatch.setattr(vortest_hook, "_py", lambda *a: rc)
            assert vortest_hook.main([name]) == (0 if rc == 3 else rc)
            meldung = capsys.readouterr().out
            assert ("::warning::" in meldung) is (rc == 3)
            if rc == 3 and name == "secret":
                assert "nur Kern-Budget-Pruefung ausgefallen" in meldung
                assert "Pruefung auf Zugangsdaten-Dateien gelaufen" in meldung
                assert "nur Kern-Budget-Pruefung ausgefallen" in summary.read_text(encoding="utf-8")
            elif rc == 3:
                assert "integritaet: Pruefung nicht pruefbar; haelt nicht an" in meldung


def test_papier_pruefer_melden_fund_und_ausfall(tmp_path, monkeypatch, capsys):
    """#6065: harte Fund-Codes bleiben; nur Docwacht 4 und Ausfall 3 warnen."""
    from types import SimpleNamespace
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("B", "K", "B"))
    monkeypatch.setattr(vortest_hook, "geaenderte_papiere", lambda *a: (["BAUPLAN_X.md"], ["docs/x.md"]))
    for name in ("docwacht", "papier-check", "befund-schutz"):
        for rc in (0, 1, 2, 3, 4, 7):
            summary = tmp_path / f"summary-{name}-{rc}.md"
            monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
            monkeypatch.setattr(vortest_hook.subprocess, "run", lambda *a, **k:
                                SimpleNamespace(returncode=rc, stdout="Fund eins\nFund zwei\n", stderr="Detail drei\n"))
            warnung = rc == 3 or (name == "docwacht" and rc == 4)
            assert vortest_hook.main([name]) == (0 if warnung else rc)
            aus = capsys.readouterr().out
            assert aus.count("::warning::") == int(warnung)
            if warnung:
                text = summary.read_text(encoding="utf-8")
                assert all(z in text for z in ("Fund eins", "Fund zwei", "Detail drei"))


@pytest.mark.parametrize("baum", [None, Path("papier-baum")])
def test_docwacht_kind_trennt_fund_und_ausfall(monkeypatch, capsys, baum):
    """Den tatsaechlichen -c-Abschnitt im Prozess fahren, Modulgrenze ersetzt."""
    from types import SimpleNamespace
    for erg, zeilen, code in (("weiter", ["sauber"], 0),
                              ("halt", ["[DOCWACHT] HALT (abschluss): R4"], 2),
                              ("weiter", ["[DOCWACHT] FORMFUND (abschluss): R6"], 4),
                              ("nicht_geprueft", ["nicht geprueft"], 3),
                              ("unbekannt", ["alt"], 1)):
        def tor(*a, **k):
            assert k == ({"schreiben": False} if baum is None else {"schreiben": False, "root": str(baum)})
            return erg, zeilen
        fake = SimpleNamespace(MELDE_PRAEFIX="[DOCWACHT] FORMFUND", __file__="eigener-kern.py", docwacht_tor=tor)
        with monkeypatch.context() as m:
            m.setitem(sys.modules, "docwacht_bauplan_waechter", fake)
            m.setattr(sys, "argv", ["-c", "BAUPLAN_X.md"])
            m.setattr(sys, "path", list(sys.path))
            with pytest.raises(SystemExit) as exc:
                exec(vortest_hook._docwacht_abschnitt(baum), {})
            assert exc.value.code == code
            assert all(z in capsys.readouterr().out for z in zeilen)
    def kaputt(*a, **k):
        raise RuntimeError("Lauf kaputt")
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "docwacht_bauplan_waechter", SimpleNamespace(__file__="eigener-kern.py", docwacht_tor=kaputt))
        m.setattr(sys, "path", list(sys.path))
        with pytest.raises(SystemExit) as exc:
            exec(vortest_hook._docwacht_abschnitt(baum), {})
        assert exc.value.code == 3
        assert "Lauf kaputt" in capsys.readouterr().err


@pytest.mark.parametrize("baum", [None, Path("papier-baum")])
@pytest.mark.parametrize("ergebnis,erwartet", [("halt", 2), ("weiter", 3), ("nicht_geprueft", 3)])
def test_docwacht_kind_ausgabefehler_behaelt_halt(monkeypatch, capsys, baum, ergebnis, erwartet):
    """#6065 Runde 11: Ausgabe nach feststehendem Halt kann ihn nicht aufheben.

    Naechster Test: test_docwacht_kind_trennt_fund_und_ausfall; keine defekte Ausgabe.
    Rueckverfolgung: Auftrag Runde 11.2: Code direkt nach docwacht_tor bestimmen.
    V4: Nur die Ausgabe-Systemgrenze faellt aus, der echte Kindabschnitt laeuft.
    """
    from types import SimpleNamespace
    fake = SimpleNamespace(__file__="eigener-kern.py", MELDE_PRAEFIX="FORMFUND",
                           docwacht_tor=lambda *a, **k: (ergebnis, ["Fund-Zeile"]))
    def kaputt(*a, **k):
        raise OSError("Probe stdout kaputt")
    monkeypatch.setitem(sys.modules, "docwacht_bauplan_waechter", fake)
    monkeypatch.setattr(sys, "argv", ["-c", "BAUPLAN_X.md"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    # Herkunft vor dem Tor bleibt ausgebbar; erst die Ergebnis-Ausgabe scheitert.
    echt = print
    def ausgabe(*a, **k):
        if a == ("Fund-Zeile",):
            kaputt()
        echt(*a, **k)
    with pytest.raises(SystemExit) as exc:
        exec(vortest_hook._docwacht_abschnitt(baum), {"print": ausgabe})
    assert exc.value.code == erwartet
    assert "Probe stdout kaputt" in capsys.readouterr().err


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
    # #5578: zusaetzlich schnelle Bestands-Tests, nur ueber `bestand` und die Marke (keine zweite Testliste).
    for i, h in _hooks().items():
        if i.startswith("vortest-"):
            assert "pytest" not in h["entry"] and "pytest" not in " ".join(h.get("args", [])), i
    quelle = (ROOT / "scripts" / "vortest_hook.py").read_text(encoding="utf-8")
    # pytest darf NUR in den drei benannten Pruefern vorkommen (#5578), jeder andere Aufruf bleibt rot.
    import ast
    baum = ast.parse(quelle)
    orte = set()
    for f in ast.walk(baum):
        if isinstance(f, ast.FunctionDef):
            if any(isinstance(n, ast.Constant) and n.value == "pytest" for n in ast.walk(f)):
                orte.add(f.name)
    ausserhalb = [n for n in baum.body if not isinstance(n, ast.FunctionDef)
                  and any(isinstance(c, ast.Constant) and c.value == "pytest" for c in ast.walk(n))]
    assert orte == {"kerntest", "testliste_vergleich", "bestand"} and not ausserhalb, (orte, ausserhalb)
    # der Sammellauf in testliste_vergleich ist nur ein Collect: jede Argumentliste mit "pytest" traegt --collect-only
    for f in baum.body:
        if isinstance(f, ast.FunctionDef) and f.name == "testliste_vergleich":
            listen = [n for n in ast.walk(f) if isinstance(n, ast.List)
                      and any(isinstance(e, ast.Constant) and e.value == "pytest" for e in n.elts)]
            assert listen, "kein pytest-Aufruf gefunden"
            for n in listen:
                assert any(isinstance(e, ast.Constant) and e.value == "--collect-only" for e in n.elts)


def test_sperren_abgleich_gehoert_zur_reihe(monkeypatch):
    # #5809: in ks-gate laeuft der Abgleich erst im Pruefzweig; eine Abweichung soll schon am Antrag rot sein.
    h = _hooks()["vortest-sperren"]
    assert h["stages"] == ["manual"] and h["always_run"] is True and h["pass_filenames"] is False
    assert h["entry"].endswith("scripts/vortest_hook.py sperren")
    liste = []
    monkeypatch.setattr(vortest_hook, "_py", lambda *a: liste.append(a) or 7)
    assert vortest_hook.pruefe("sperren") == 7  # Exit-Code wird durchgereicht, kein Bereich noetig
    assert liste == [("scripts/sperren_abgleich.py",)]
    assert (ROOT / "scripts" / "sperren_abgleich.py").is_file()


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


# W13-C1a: Fehlergrenze ist der Kleber, Kindprozess-Funde bleiben hart.
def test_ausfall_warnt_nur_bei_hinweis_pruefungen(monkeypatch, capsys):
    hinweise = ("fenster", "testlisten", "schwer", "docwacht", "papier-check", "befund-schutz")
    # W13-C1c E1-E3, Hans 2026-12-29: gezielte Warnungen auch ohne pre-commit -v sichtbar.
    assert {name for name, hook in _hooks().items() if hook.get("verbose") is True} == {
        "vortest-" + name for name in (*hinweise, "testliste", "secret", "integritaet", "kerntest")
    }
    for fehler in (vortest_hook.HookFehler, ImportError, RuntimeError, OSError):
        def kaputt(name):
            raise fehler("Pruefer nicht ladbar")
        with monkeypatch.context() as m:
            m.setattr(vortest_hook, "pruefe", kaputt)
            for name in vortest_hook.PRUEFUNGEN:
                assert vortest_hook.main([name]) == (0 if name in hinweise else 1), name
                aus = capsys.readouterr()
                assert ("::warning::" in aus.out + aus.err) is (name in hinweise)
    # Echter merge-base-Ausfall an der Git-Grenze, nicht pruefe() ersetzt.
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "basis")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "kopf")
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (1, "", "keine merge-base"))
    assert vortest_hook.main(["fenster"]) == 0
    assert "::warning::" in capsys.readouterr().out
    assert vortest_hook.main(["secret"]) == 1
    assert vortest_hook.main(["unbekannt"]) == 1
    # W13-C1b E1/E3/E5: Code 3 wird uebersetzt, alle anderen Codes bleiben unveraendert.
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("basis", "kopf", "basis"))
    monkeypatch.setattr(vortest_hook, "index_pruefen", lambda *a: None)
    for rc in (0, 1, 2, 3, 7):
        monkeypatch.setattr(vortest_hook, "_py", lambda *a: rc)
        assert vortest_hook.main(["fenster"]) == (0 if rc == 3 else rc)
        # W13-C1c E1: nur Budget-Ausfall-Code 3 wird uebersetzt; Secret-Block 1 bleibt.
        assert vortest_hook.main(["secret"]) == (0 if rc == 3 else rc)
        assert vortest_hook.main(["testlisten"]) == (0 if rc == 3 else rc)
    # Auch ein Import-Fehler VOR main() folgt derselben Positivliste am Skript-Einstieg.
    import builtins
    import runpy
    import sys
    echter_import = builtins.__import__
    def importiere(name, *args, **kwargs):
        if name == "start_hilfe":
            raise ImportError("Start-Hilfe nicht ladbar")
        return echter_import(name, *args, **kwargs)
    with monkeypatch.context() as m:
        m.setattr(builtins, "__import__", importiere)
        for name, rc in (("fenster", 0), ("secret", 1), ("testliste", 1)):
            m.setattr(sys, "argv", [vortest_hook.__file__, name])
            with pytest.raises(SystemExit) as exc:
                runpy.run_path(vortest_hook.__file__, run_name="__main__")
            assert exc.value.code == rc


def test_weiche_funde_werden_als_warnung_gemeldet(tmp_path, monkeypatch, capsys):
    log = tmp_path / "weich.log"
    hart = tmp_path / "hart.log"
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    log.write_text("Ruff erweitert........Failed\n- hook id: ruff\n- duration: 0.1s\n"
                   "Bandit........Failed\n- hook id: bandit\n- duration: 0.2s\n"
                   "Basis........Skipped\n- hook id: ruff-basis\n", encoding="utf-8")
    assert vortest_zeiten.main(["weich", "--log", str(log)]) == 0
    aus = capsys.readouterr().out
    assert aus.count("::warning::") == 2
    assert "Ruff erweitert" in aus and "Bandit" in aus and "haelt nicht an" in aus
    assert "haelt nicht an" in summary.read_text(encoding="utf-8")
    hart.write_text("Ruff erweitert........Skipped\n- hook id: ruff\n"
                    "Bandit........Skipped\n- hook id: bandit\n"
                    "Basis........Passed\n- hook id: ruff-basis\n- duration: 0.3s\n", encoding="utf-8")
    assert vortest_zeiten.main(["summe", "--log", str(hart), "--log-weich", str(log)]) == 0
    aus = capsys.readouterr().out
    assert "**0.60**" in aus and aus.count("| Ruff erweitert |") == 1
    # Ein Job-Log enthaelt beide Laeufe; identische Deduplizierung wie summe.
    pruefungen = vortest_zeiten.lies_pruefungen(log.read_text() + hart.read_text())
    assert len(pruefungen) == 3
    assert vortest_zeiten.tabelle(pruefungen)[1] == pytest.approx(0.6)
    # Runde 2: ein fehlendes/unlesbares weiches Log darf den harten Lauf nicht rot machen.
    for optional in (tmp_path / "fehlt", tmp_path):
        assert vortest_zeiten.main(["summe", "--log", str(hart), "--log-weich", str(optional)]) == 0
        aus = capsys.readouterr().out
        assert aus.count("::warning::") == 1 and "**0.30**" in aus
    # Das optionale Log darf ein fehlendes/unlesbares/leeres hartes Log nicht ersetzen.
    leer = tmp_path / "leer.log"
    leer.write_text("Einrichtung fehlgeschlagen", encoding="utf-8")
    for pflicht in (tmp_path / "fehlt", tmp_path, leer):
        assert vortest_zeiten.main(["summe", "--log", str(pflicht), "--log-weich", str(log)]) == 1
        capsys.readouterr()
    import json
    def gh(args):
        if "workflows/" in args[0]:
            return json.dumps({"workflow_runs": [{"id": 1}]})
        if args[0].endswith("logs"):
            return log.read_text() + hart.read_text()
        return json.dumps({"jobs": [{"id": 2, "name": "ks-vortest", "conclusion": "success",
                                    "started_at": "2026-12-25T00:00:01Z",
                                    "created_at": "2026-12-25T00:00:00Z"}]})
    gesammelt = vortest_zeiten.sammle(1, "ks-vortest.yml", gh=gh)
    assert len(gesammelt[0]["pruefungen"]) == 3
    assert gesammelt[0]["summe_s"] == pytest.approx(0.6)
    for inhalt in ("", "Einrichtung fehlgeschlagen", "Basis........Passed\n"):
        log.write_text(inhalt, encoding="utf-8")
        assert vortest_zeiten.main(["weich", "--log", str(log)]) == 0
        aus = capsys.readouterr().out
        assert aus.count("::warning::") == 1 and "nicht gelaufen" in aus
    assert vortest_zeiten.main(["weich", "--log", str(tmp_path / "fehlt")]) == 0
    assert capsys.readouterr().out.count("::warning::") == 1


# --- Kleber: Bereich und Argumente ------------------------------------------------------------

@pytest.fixture
def aufrufe(monkeypatch):
    liste = []
    # W13-C2 Runde 2: Pruefername wird ausdruecklich bis _lauf durchgereicht.
    monkeypatch.setattr(vortest_hook, "_py", lambda *a, **kw: liste.append(a) or 0)
    monkeypatch.setattr(vortest_hook, "_lauf", lambda befehl, **kw: liste.append(tuple(befehl)) or 0)
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("origin/main", "KOPF", "BASIS"))
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (0, "", ""))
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
                                  "testlisten", "schwer", "integritaet", "gitleaks", "kerntest", "bestand"])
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


def test_ohne_tests_check_ausfall_endet_mit_3(capsys):
    """Plan W13-C2 E4; frueher test_ohne_tests_check_rot_bleibt_rot."""
    code = befunde_schutz.lauf([f"{_REL_BEFUNDE}/x.md"], check_fn=lambda: 1, ohne_tests=True)
    # W13-C2 E4: unbekannter check-Code ist Ausfall, kein bewiesener Formfund.
    assert code == 3 and "befunde_schutz=ausfall" in capsys.readouterr().out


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


# --- Bestands-Tests im Vortest (#5578) ----------------------------------------------------------

@pytest.fixture
def bestand_bereich(monkeypatch):
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("VON", "KOPF", "BASIS"))
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (0, "", ""))


def test_bestand_startet_nur_markierte_tests(tmp_path, monkeypatch, bestand_bereich):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_markiert.py").write_text(
        "import pytest\n@pytest.mark.bestand\ndef test_ok(): pass\ndef test_anders(): pass\n",
        encoding="utf-8")
    (tests / "test_auch_markiert.py").write_text(
        "import pytest\n@pytest.mark.bestand\ndef test_ok(): pass\n", encoding="utf-8")
    (tests / "test_anders.py").write_text("def test_anders(): pass\n", encoding="utf-8")
    aufrufe = []
    monkeypatch.setattr(vortest_hook, "_lauf", lambda befehl, **kw: aufrufe.append((befehl, kw)) or 0)
    assert callable(getattr(vortest_hook, "bestand", None)), "Bestands-Pruefung fehlt"
    assert vortest_hook.bestand(tmp_path) == 0
    assert len(aufrufe) == 1
    befehl, _ = aufrufe[0]
    # #5578: zugesichert sind Auswahl/Filter und ein serieller pytest-Lauf,
    # nicht Ausgabeoptionen, deren Reihenfolge oder interne _lauf-Kwargs.
    assert sum(befehl[i:i + 2] == ["-m", "pytest"] for i in range(len(befehl) - 1)) == 1
    assert {arg for arg in befehl if arg.endswith(".py")} == {
        "tests/test_markiert.py", "tests/test_auch_markiert.py"}
    assert any(befehl[i:i + 2] == ["-m", "bestand"] for i in range(len(befehl) - 1))
    assert not any(arg.startswith("-n") or arg.startswith("--numprocesses") for arg in befehl)


def test_bestand_laesst_quarantaene_dateien_aus(tmp_path, monkeypatch, bestand_bereich):
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("test_aktiv.py", "test_quarantaene.py"):
        (tests / name).write_text(
            "import pytest\n@pytest.mark.bestand\ndef test_ok(): pass\n", encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "testgate_ausnahmen.txt").write_text(
        "tests/test_quarantaene.py | neuer Test noch rot | nach Ursachenreparatur\n", encoding="utf-8")
    aufrufe = []
    monkeypatch.setattr(vortest_hook, "_lauf", lambda befehl, **kw: aufrufe.append(befehl) or 0)

    assert vortest_hook.bestand(tmp_path) == 0
    assert len(aufrufe) == 1
    assert {arg for arg in aufrufe[0] if arg.endswith(".py")} == {"tests/test_aktiv.py"}


def test_bestand_ohne_markierte_datei_ist_laut(tmp_path, monkeypatch, bestand_bereich):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_anders.py").write_text("def test_anders(): pass\n", encoding="utf-8")
    assert callable(getattr(vortest_hook, "bestand", None)), "Bestands-Pruefung fehlt"
    with pytest.raises(vortest_hook.HookFehler, match="keine.*mark.bestand"):
        vortest_hook.bestand(tmp_path)
    (tests / "test_leer.py").write_text("# mark.bestand, aber kein Test\n", encoding="utf-8")
    monkeypatch.setattr(vortest_hook, "_lauf", lambda *a, **kw: 5)
    with pytest.raises(vortest_hook.HookFehler, match="keine.*Tests"):
        vortest_hook.bestand(tmp_path)


def test_bestand_pfadfehler_macht_den_hook_rot(tmp_path, monkeypatch, capsys, bestand_bereich):
    import subprocess
    tests = tmp_path / "tests"
    tests.mkdir()
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n    bestand: Bestands-Test\n", encoding="utf-8")
    (tmp_path / "verbotener_pfad.txt").write_text("kaputt", encoding="utf-8")
    (tests / "test_pfad.py").write_text(
        "from pathlib import Path\nimport pytest\n@pytest.mark.bestand\n"
        "def test_keine_verbotenen_pfade():\n"
        "    funde = [p.name for p in Path('.').glob('verbotener_pfad*')]\n"
        "    assert not funde, funde\n"
        "def test_unmarkiert():\n    assert False, 'DARF_NICHT_LAUFEN'\n", encoding="utf-8")
    def mit_zeitgrenze(befehl, repo):
        # 60 s nur Haengerschutz des kleinen Kindprozesses (H6), kein Laufzeit-Tor des Hooks.
        p = subprocess.run(befehl, cwd=str(repo), stdin=subprocess.DEVNULL, timeout=60,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           **verborgen_kwargs())
        print(p.stdout)
        print(p.stderr)
        return p.returncode

    monkeypatch.setattr(vortest_hook, "_lauf", mit_zeitgrenze)
    assert callable(getattr(vortest_hook, "bestand", None)), "Bestands-Pruefung fehlt"
    bestand = vortest_hook.bestand
    monkeypatch.setattr(vortest_hook, "bestand", lambda: bestand(tmp_path))
    assert vortest_hook.main(["bestand"]) == 1
    aus = capsys.readouterr().out
    assert "test_keine_verbotenen_pfade" in aus and "verbotener_pfad.txt" in aus
    # #5578: Fundstelle und Nicht-Ausfuehrung zaehlen, nicht Zeilennummer
    # oder pytest-Wortlaut zur Deselektion.
    assert "test_pfad.py:" in aus
    assert "test_unmarkiert" not in aus and "DARF_NICHT_LAUFEN" not in aus


@pytest.mark.parametrize("status", ["A", "C100", "M", "R100"])
@pytest.mark.parametrize("fehler", ["benutzerpfad", "utf8"])
def test_bestand_prueft_geaenderte_dateien_mit_den_echten_suchen(tmp_path, monkeypatch, capsys, status, fehler):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_markiert.py").write_text(
        "import pytest\n@pytest.mark.bestand\ndef test_ok(): pass\n", encoding="utf-8")
    (tests / "test_alt.py").write_text("from pathlib import Path\nx = Path.home()\n", encoding="utf-8")
    (tests / "test_neu.py").write_text("from pathlib import Path\nx = Path.home()\n", encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "alt.md").write_bytes(b"\xff")
    (docs / "neu.md").write_bytes(b"\xff")
    ziel = "tests/test_neu.py" if fehler == "benutzerpfad" else "docs/neu.md"
    quelle = "tests/test_vorher.py" if fehler == "benutzerpfad" else "docs/vorher.md"
    git_aufrufe, laeufe = [], []

    def git(*args):
        git_aufrufe.append(args)
        # #5578: nur Attrappen-Format an Git --name-status -z angepasst; Erwartungen unveraendert.
        zeile = "\0".join([status, quelle, ziel, ""] if status[0] in "CR" else [status, ziel, ""])
        return 0, zeile, ""

    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("VON", "KOPF", "BASIS"))
    monkeypatch.setattr(vortest_hook, "_git", git)
    monkeypatch.setattr(vortest_hook, "_lauf", lambda *a, **kw: laeufe.append(a) or 0)
    assert vortest_hook.bestand(tmp_path) != 0, "Formfehler der geaenderten Datei blieb unbemerkt"
    aus = capsys.readouterr().out
    assert ziel in aus and "test_alt.py" not in aus and "alt.md" not in aus
    assert len(laeufe) == 1, "pytest muss auch nach Such-Funden laufen"
    assert any("BASIS..KOPF" in a and "--diff-filter=ACMR" in a and "core.quotePath=false" in a
               for a in git_aufrufe)
    # Unveraenderte Altlasten duerfen im Vortest nicht gelesen werden; leere Auswahl ist nicht None.
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (0, "", ""))
    assert vortest_hook.bestand(tmp_path) == 0
    monkeypatch.setattr(vortest_hook, "_lauf", lambda *a, **kw: 1)
    assert vortest_hook.bestand(tmp_path) == 1, "roter pytest-Lauf wurde verschluckt"
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (1, "", "Diff kaputt"))
    with pytest.raises(vortest_hook.HookFehler, match="Diff kaputt"):
        vortest_hook.bestand(tmp_path)


@pytest.mark.parametrize("status", ["A", "C100", "M", "R100"])
@pytest.mark.parametrize("name", ["mit\tTab.md", "\u00dcbung.md", 'mit"Zitat.md'])
def test_geaenderte_dateien_liest_sonderzeichen_unquotiert(monkeypatch, status, name):
    import json

    ziel = "docs/" + name
    quelle = "docs/vorher.md"

    def git(*args):
        pfade = [quelle, ziel] if status[0] in "CR" else [ziel]
        # Git-Systemgrenze: -z liefert rohe Namen, sonst C-quotierte Sonderzeichen.
        if "-z" in args:
            return 0, "\0".join([status, *pfade, ""]), ""
        return 0, "\t".join([status, *(json.dumps(p, ensure_ascii=False)
                                        if '\t' in p or '"' in p else p for p in pfade)]), ""

    monkeypatch.setattr(vortest_hook, "_git", git)
    assert vortest_hook.geaenderte_dateien("BASIS", "KOPF") == [(status, ziel)]
    plaene, papiere = vortest_hook.geaenderte_papiere("BASIS", "KOPF")
    assert plaene == []
    assert papiere == ([] if status.startswith("R") else [ziel])


def test_zeiten_punktzeile_uebernimmt_keinen_schritt():
    log = """Bestands-Pruefung........[ATOMIC-WRITE] Beobachter
Beobachter wartet weiter...
Passed
- hook id: vortest-bestand
- duration: 2.10s
Naechster Schritt........Passed
- hook id: naechster
- duration: 0.30s
"""
    assert vortest_zeiten.lies_pruefungen(log) == [
        ("vortest-bestand", "Bestands-Pruefung", "Passed", 2.10),
        ("naechster", "Naechster Schritt", "Passed", 0.30),
    ]


def test_zeiten_ergebnis_in_eigener_zeile_zaehlt():
    log = """ruff........................Passed
- hook id: ruff
- duration: 0.38s
Schwer-Pruefung (Bestand).....[ATOMIC-WRITE] Beobachter
[ATOMIC-WRITE] weitere Ausgabe
Passed
- hook id: vortest-schwer
- duration: 2.10s
Integritaet..................[ATOMIC-WRITE] Beobachter
[ATOMIC-WRITE] weitere Ausgabe
Passed
- hook id: vortest-integritaet
- duration: 0.94s
Naechster Schritt...........Failed
- hook id: vortest-naechster
- duration: 61.86s
"""
    p = vortest_zeiten.lies_pruefungen(log)
    assert [(i, e, s) for i, _n, e, s in p] == [
        ("ruff", "Passed", 0.38), ("vortest-schwer", "Passed", 2.10),
        ("vortest-integritaet", "Passed", 0.94), ("vortest-naechster", "Failed", 61.86)]
    assert vortest_zeiten.tabelle(p)[1] == pytest.approx(65.28)
    # Ohne Ergebnis darf die folgende Dauer nicht rueckwaerts beim vorigen Schritt landen.
    p = vortest_zeiten.lies_pruefungen("Erster........Passed\nZweiter........[ATOMIC-WRITE] x\n"
                                       "- hook id: zweiter\n- duration: 3.0s\nPassed\n")
    assert [(i, s) for i, _n, _e, s in p] == [("Erster", None), ("zweiter", 3.0)]


@pytest.mark.parametrize("zusatz", [None, "collect_remove", "collect_prune", "fund_remove", "fund_prune",
                                   "basis_exit5", "kopf_exit5", "basis_exit5_kopf_collect",
                                   "basis_collect_kopf_exit5", "vergleich_diff", "vergleich_log",
                                   "vergleich_ohne_verlust"])
def test_testliste_ausfall_warnt_und_fund_haelt(tmp_path, monkeypatch, capsys, zusatz):
    import ci_testliste_vergleich as cv
    import testgate_klassen as tk

    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "B")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "K")
    # W13-C1b E4: echter Kleber-Ablauf, nur Git/Prozess-Systemgrenzen ersetzt.
    vergleich = vortest_hook.testliste_vergleich
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests/test_probe.py").write_text("def test_bleibt(): pass\n", encoding="utf-8")
    # W13-C1b E3/E5, Hans 2026-12-29: Fund warnt, Rueckgabecode bleibt vom Ausfall getrennt.
    # W13-C1b Runde 5: Exit 5 ist leer, kein Ausfall; Aufraeumen verdeckt kein Ergebnis.
    faelle = (("baum", 0), ("collect", 0), ("auswahl", 1), ("fund", 1), ("kopf_leer", 2))
    if zusatz is not None:
        faelle = ((zusatz, 0 if zusatz.startswith(("collect_", "vergleich_")) else 1),)
    for fall, erwartet in faelle:
        with monkeypatch.context() as m:
            def git(*args):
                if args[0] == "merge-base":
                    return 0, "B", ""
                if ("remove" in args and fall.endswith("_remove")) or (
                        "prune" in args and fall.endswith("_prune")):
                    raise OSError("Aufraeumen git nicht startbar")
                if "add" in args:
                    if fall == "baum":
                        return 1, "", "Arbeitsbaum nicht anlegbar"
                    baum = Path(args[-2])
                    if fall != "auswahl":
                        (baum / "tests").mkdir(parents=True)
                        (baum / "tests/test_probe.py").write_text(
                            "def test_bleibt(): pass\ndef test_weg(): pass\n", encoding="utf-8")
                return 0, "", ""
            class Collect:
                def __init__(self, befehl, *, cwd, stdout, stderr, **kw):
                    self.returncode = 1 if fall.startswith("collect") else 0
                    seite = "kopf" if Path(cwd) == repo else "basis"
                    if seite + "_exit5" in fall:
                        self.returncode = 5
                    elif seite + "_collect" in fall:
                        self.returncode = 2
                    ids = "tests/test_probe.py::test_bleibt\n"
                    if Path(cwd) != repo and fall != "vergleich_ohne_verlust":
                        ids += "tests/test_probe.py::test_weg\n"
                    if fall == "kopf_leer" and Path(cwd) == repo:
                        ids = "1 test collected in 0.01s\n"
                    stdout.write(ids.encode("utf-8"))
                    stdout.flush()  # Kindprozess schreibt direkt, nicht in den Eltern-Puffer.
                def wait(self):
                    return self.returncode
                def poll(self):
                    return self.returncode
            m.setattr(vortest_hook, "_git", git)
            m.setattr(cv, "testliste_verdacht", lambda *a: (True, ""))
            def vergleich_git(*args):
                if fall.startswith("vergleich_") and (
                        (fall == "vergleich_diff" and args[1] == "diff-tree")
                        or (fall != "vergleich_diff" and args[1] == "log")):
                    raise cv.VergleichsAusfall("git log/diff nicht lesbar")
                return ""  # keine Abmeldung oder Verschiebung
            m.setattr(cv, "_git", vergleich_git)
            m.setattr(vortest_hook.subprocess, "Popen", Collect)
            m.setattr(vortest_hook, "testliste_vergleich", lambda b, k: vergleich(b, k, repo=repo))
            assert vortest_hook.main(["testliste"]) == erwartet, fall
            aus = capsys.readouterr()
            aufraeumfehler = fall.endswith(("_remove", "_prune"))
            # W13-C1b E3/E5, Hans 2026-12-29: nur Auswahlfehler ohne Aufraeum-Ausfall bleibt ohne Warnung.
            assert ("::warning::" in aus.out) is (fall != "auswahl" or aufraeumfehler), fall
            assert "::error::" not in aus.out, fall
            if aufraeumfehler:
                assert "Aufraeumen git nicht startbar" in aus.out
                assert "Aufraeumen git nicht startbar" in summary.read_text(encoding="utf-8")
            if "exit5" in fall:
                assert "::warning::" in aus.out and "Testliste leer" in aus.out
                assert "pytest Exit 5" in aus.out
                # W13-C1b E3/E5, Hans 2026-12-29: Eingabe-Fund auch voll im Summary.
                assert "Testliste leer" in summary.read_text(encoding="utf-8")
                assert "pytest Exit 5" in summary.read_text(encoding="utf-8")
            if fall.startswith("vergleich_"):
                # W13-C1b Runde 6: Verlust trotz Ausfall im Log, Zahl auch in Annotation/Summary.
                warnung = next(z for z in aus.out.splitlines() if z.startswith("::warning::"))
                zusammenfassung = summary.read_text(encoding="utf-8")
                if fall == "vergleich_ohne_verlust":
                    assert "Abmeldung nicht geprueft" not in warnung + zusammenfassung
                else:
                    assert "tests.test_probe::test_weg" in aus.out + aus.err
                    assert "1 fehlende Test-ID(s); Abmeldung nicht geprueft" in warnung
                    assert "1 fehlende Test-ID(s); Abmeldung nicht geprueft" in zusammenfassung
            elif erwartet == 0:
                assert ("Arbeitsbaum" if fall == "baum" else "Collect") in summary.read_text(encoding="utf-8")
            elif fall.startswith("fund"):
                assert "verschwunden ohne Abmeldung" in aus.out
                assert "tests.test_probe::test_weg" in summary.read_text(encoding="utf-8")
            elif fall == "kopf_leer":
                assert "::warning::" in aus.out and "Testliste leer" in aus.out
                assert "Testliste leer" in summary.read_text(encoding="utf-8")
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (1, "", "git kaputt"))
    assert vortest_hook.main(["testliste"]) == 0
    assert "::warning::" in capsys.readouterr().out
    assert "merge-base" in summary.read_text(encoding="utf-8")
    assert vortest_hook.main(["secret"]) == 1
    monkeypatch.setattr(vortest_hook, "_git", lambda *a: (0, "B", ""))
    monkeypatch.setattr(cv, "testliste_verdacht", lambda *a: (False, "Vorfilter kaputt"))
    assert vortest_hook.main(["testliste"]) == 0
    assert "Vorfilter kaputt" in summary.read_text(encoding="utf-8")
    monkeypatch.delenv("PRE_COMMIT_FROM_REF")
    assert vortest_hook.main(["testliste"]) == 1
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "B")
    for fehler in (tk.ListenFehler, ImportError, RuntimeError, vortest_hook.HookFehler):
        def kaputt(*a):
            raise fehler("hart")
        with monkeypatch.context() as m:
            m.setattr(vortest_hook, "testliste_vergleich", kaputt)
            assert vortest_hook.main(["testliste"]) == 1
    assert "testliste" not in vortest_hook.HINWEIS_PRUEFUNGEN


def test_ausfall_code_der_testlisten_pruefer_warnt(tmp_path, monkeypatch, capsys):
    echte_py = vortest_hook._py
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("B", "K", "B"))
    monkeypatch.setattr(vortest_hook, "index_pruefen", lambda *a: None)
    for rc in (0, 1, 2, 3, 4, 7):
        monkeypatch.setattr(vortest_hook, "_py", lambda *a: rc)
        monkeypatch.setattr(vortest_hook, "testliste_vergleich", lambda *a: rc)
        for name in ("testlisten", "schwer", "testliste"):
            assert vortest_hook.main([name]) == (0 if rc == 3 else rc)
            aus = capsys.readouterr()
            assert ("::warning::" in aus.out) is (rc == 3)
            if rc == 3:
                assert name in summary.read_text(encoding="utf-8")
        # W13-C1c E1: Kindprozess-Code 3 ist Budget-Ausfall, nicht Secret-Fund.
        assert vortest_hook.main(["secret"]) == (0 if rc == 3 else rc)
        assert ("::warning::" in capsys.readouterr().out) is (rc == 3)
    # W13-C1b E3/E5, Hans 2026-12-29: echten Kleber mit check-Ausgabe fahren.
    from types import SimpleNamespace
    befund = "    ? tests/test_gr\u00fcn__name__*.py -> <Grund> ```` Zeile nachziehen"
    def check_lauf(befehl, **kwargs):
        assert befehl[-2:] == ["scripts/testgate_klassen.py", "check"]
        return SimpleNamespace(returncode=2, stdout=befund + "\nSumme Befunde: 1\n", stderr="")
    # Die vorigen Code-Tests ersetzen _py; hier echten _py/_lauf nutzen.
    monkeypatch.setattr(vortest_hook, "_py", echte_py)
    monkeypatch.setattr(vortest_hook.subprocess, "run", check_lauf)
    assert vortest_hook.main(["testlisten"]) == 2
    aus = capsys.readouterr().out
    assert aus.count("::warning::") == 1 and "::warning::testlisten: 1 Befund(e)" in aus
    assert befund in aus and befund in summary.read_text(encoding="utf-8")
    # W13-C1b E3/E5, Hans 2026-12-29: Details woertlich und sicher eingezaeunt.
    text = summary.read_text(encoding="utf-8")
    zaeune = re.findall(r"^`{3,}$", text, re.MULTILINE)
    assert len(zaeune) == 2 and zaeune[0] == zaeune[1] and len(zaeune[0]) > 4
    assert text.index(zaeune[0]) < text.index(befund) < text.rindex(zaeune[0])
    puffer = io.BytesIO()
    konsole = io.TextIOWrapper(puffer, encoding="ascii")
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", konsole)
        assert vortest_hook.main(["testlisten"]) == 2
        konsole.flush()
        assert befund in puffer.getvalue().decode("utf-8")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY")
    assert vortest_hook.main(["testlisten"]) == 2
    capsys.readouterr()
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path))
    assert vortest_hook.main(["testlisten"]) == 2
    assert "nicht beschreibbar" in capsys.readouterr().err
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    # Derselbe Warnweg fuer Kleber-Fehler: ASCII und Actions-Escaping, kein Zeilen-Injizieren.
    def kaputt(name):
        raise OSError("100%\n\r\u2192")
    monkeypatch.setattr(vortest_hook, "pruefe", kaputt)
    assert vortest_hook.main(["fenster"]) == 0
    aus = capsys.readouterr().out
    assert "%25%0A%0D" in aus and aus.isascii()
    assert "100%" in summary.read_text(encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path))
    assert vortest_hook.main(["fenster"]) == 0
    assert "summary" in capsys.readouterr().err.lower()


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


def test_zeiten_ueberspringt_laeufe_ohne_pruefzeilen(monkeypatch, capsys):
    # #5809 L2: ein abgebrochener Lauf ohne Pruefzeilen zaehlte sonst als 0 s in Median und Maximum.
    import functools
    import json
    logs = {"10": LOG, "20": "Error: The operation was canceled."}

    # Lauf 3: durch den naechsten Push abgebrochen; 4: Job uebersprungen; 5: kein Pruef-Job.
    ende = {3: "cancelled", 4: "skipped"}

    def gh(args):
        pfad = args[0]
        if "/workflows/" in pfad:
            return json.dumps({"workflow_runs": [{"id": n} for n in range(1, 6)]})
        if pfad.endswith("per_page=100"):
            lauf = int(pfad.split("/runs/")[1].split("/")[0])
            if lauf == 5:
                return json.dumps({"jobs": []})
            return json.dumps({"jobs": [{"id": lauf * 10, "name": "ks-vortest",
                                         "conclusion": ende.get(lauf, "failure"),
                                         "runner_name": "r", "created_at": "2026-11-24T10:00:00Z",
                                         "started_at": "2026-11-24T10:00:02Z"}]})
        return logs[pfad.split("/jobs/")[1].split("/")[0]]

    sammle = functools.partial(vortest_zeiten.sammle, gh=gh)
    leer = []
    assert [e["lauf"] for e in sammle(20, "ks-vortest.yml", leer=leer)] == [1]
    assert leer == [2, 3, 4, 5]
    monkeypatch.setattr(vortest_zeiten, "sammle", sammle)
    assert vortest_zeiten.main(["zeiten"]) == 0
    aus = capsys.readouterr().out
    assert "Laeufe: 1" in aus and "Ohne verwertbare Pruefzeilen uebersprungen: 4" in aus
    logs["10"] = logs["20"]
    assert vortest_zeiten.main(["zeiten"]) == 0
    aus = capsys.readouterr().out
    assert "keine auswertbaren Laeufe" in aus and "Ohne verwertbare Pruefzeilen uebersprungen: 5" in aus


# --- geaenderte Papiere (Auswahl wie frueher `ticket_sitzung._papier_pruefen`) ---------------------

def test_geaenderte_papiere_umlaut_pfad_und_inhaltsgleiche_verschiebung(monkeypatch):
    # Audit R1 A2 (frueher test_l2b_umlaut_pfad...): ohne core.quotePath=false fiele ein Umlaut-Pfad durch den
    # Filter; eine inhaltsgleiche Verschiebung (R100) ist kein geaendertes Papier.
    aufrufe = []
    # #5578: nur Attrappen-Format an Git --name-status -z angepasst; Erwartungen unveraendert.
    ausgabe = "\0".join([
        "A", f"{_REL_VORHABEN}/memos/MEMO_\u00dcbung.md",
        "M", f"{_REL_VORHABEN}/bau-system/1-x/BAUPLAN_X.md",
        "R100", "docs/alt/MEMO_A.md", "docs/neu/MEMO_A.md",
        "M", "scripts/x.py",
        "A", "README.md", "",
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
