"""#3399 (E16 von #3236): Vertrag von .github/workflows/ks-mutation-trend.yml und scripts/mutation_trend.py.

(a) YAML-Asserts nach Muster tests/test_gl5_cache_main_workflow.py: nur schedule+dispatch, keine Schreibrechte,
poodle==1.4.0 gepinnt, Schritt-Timeout < Job-Timeout < 360, Plan-Vorgabe ohne die langen Ziele, jede Ziel-Datei da.
(b) Einheitstests der Unterbefehle ueber main() mit Wegwerf-Dateien in tmp_path. Die Beispiel-Berichte haben die
Form des poodle-1.4.0-JSON (poodle/data_types/data.py:151-227: {"mutant_trials": [...], "summary": {trials, tested,
found, not_found, timeout, errors, success_rate, coverage_display}}); die Summary-Zahlen sind die der E15-Akte.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/ks-mutation-trend.yml"
KONFIG = ROOT / "config/mutation"
sys.path.insert(0, str(ROOT / "scripts"))
import mutation_trend as mt  # noqa: E402

GITHUB_JOB_LIMIT_MIN = 360
LANGE_ZIELE = {"welle_merge_voll", "ticket_sitzung"}


@pytest.fixture(scope="module")
def workflow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _schritt(schritte, name):
    treffer = [s for s in schritte if s.get("name") == name]
    assert len(treffer) == 1, name
    return treffer[0]


# ---------------------------------------------------------------- (a) Workflow


@pytest.mark.parametrize("ziel", ["welle_merge_schmal", "welle_merge_voll", "ticket_sitzung"])
def test_welle_merge_und_ticket_sitzung_kopieren_git_mit(ziel):
    # wurzeln.py:470-480 verlangt ein eigenes Git in der poodle-Kopie (Lauf 47228371770)
    text = (KONFIG / f"{ziel}.toml").read_text(encoding="utf-8")
    zeile = next(z for z in text.splitlines() if z.startswith("file_copy_filters"))
    assert ".git" not in zeile
    assert "16704" in text


def test_schrumpf_pruefung_filtert_git_weiter():
    text = (KONFIG / "schrumpf_pruefung.toml").read_text(encoding="utf-8")
    zeile = next(z for z in text.splitlines() if z.startswith("file_copy_filters"))
    assert '".git/**"' in zeile


# ---------------------------------------------------------------- (b) Skript


def _bericht(found, not_found, timeout, errors=0):
    trials = found + not_found + timeout + errors
    versuch = {"mutant": {"mutator_name": "Compare", "lineno": 48, "col_offset": 7, "end_lineno": 48,
                          "end_col_offset": 20, "text": "a < b", "source_folder": ".",
                          "source_file": "scripts/schrumpf_pruefung.py", "unified_diff": None},
               "result": {"found": False, "reason_code": "Mutant Not Found", "reason_desc": None},
               "duration": 3.2}
    return {"mutant_trials": [versuch],
            "summary": {"trials": trials, "tested": trials, "found": found, "not_found": not_found,
                        "timeout": timeout, "errors": errors, "success_rate": found / trials,
                        "coverage_display": f"{found / trials * 100:.1f}%"}}


def _zeilen(pfad):
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def _eintragen(tmp_path, bericht_pfad, verlauf, ziel="schrumpf_pruefung", commit="abc123", dauer="198"):
    argv = ["eintragen", "--ziel", ziel, "--bericht", str(bericht_pfad), "--commit", commit,
            "--verlauf", str(verlauf)]
    if dauer is not None:
        argv += ["--dauer-s", dauer]
    return mt.main(argv)


def test_eintragen_gueltiger_bericht(tmp_path):
    bericht = tmp_path / "bericht.json"
    bericht.write_text(json.dumps(_bericht(182, 60, 4)), encoding="utf-8")
    verlauf = tmp_path / "zeile.jsonl"
    assert _eintragen(tmp_path, bericht, verlauf) == 0
    (zeile,) = _zeilen(verlauf)
    assert list(zeile) == list(mt.FELDER)
    assert (zeile["mutanten"], zeile["getoetet"], zeile["ueberlebt"], zeile["zeitueberschreitung"],
            zeile["fehler"]) == (246, 182, 60, 4, 0)
    assert zeile["quote"] == pytest.approx(182 / 246)
    assert zeile["status"] == "ok" and zeile["dauer_s"] == 198.0 and zeile["commit"] == "abc123"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", zeile["datum"])


def test_eintragen_fehlender_bericht_laut(tmp_path, capsys):
    verlauf = tmp_path / "zeile.jsonl"
    assert _eintragen(tmp_path, tmp_path / "fehlt.json", verlauf, dauer=None) == 0
    (zeile,) = _zeilen(verlauf)
    assert zeile["status"] == "kein_bericht"
    assert all(zeile[f] is None for f in mt.ZAHL_FELDER + ("quote", "dauer_s"))
    fehler = capsys.readouterr().err
    assert "kein poodle-Bericht" in fehler and "kein --dauer-s" in fehler


@pytest.mark.parametrize("inhalt", ["{kaputt", json.dumps({"mutant_trials": [], "summary": None}),
                                    json.dumps({"summary": {"trials": 3, "found": "x", "not_found": 0,
                                                            "timeout": 0, "errors": 0}})])
def test_eintragen_unlesbarer_bericht_laut(tmp_path, capsys, inhalt):
    bericht = tmp_path / "bericht.json"
    bericht.write_text(inhalt, encoding="utf-8")
    verlauf = tmp_path / "zeile.jsonl"
    assert _eintragen(tmp_path, bericht, verlauf) == 0
    (zeile,) = _zeilen(verlauf)
    assert zeile["status"] == "unlesbar" and zeile["quote"] is None and zeile["mutanten"] is None
    assert "unlesbar" in capsys.readouterr().err


def _zeile(datum, quote, ziel="schrumpf_pruefung", commit="c1", status="ok"):
    ok = status == "ok"
    return {"datum": datum, "commit": commit, "ziel": ziel, "mutanten": 100 if ok else None,
            "getoetet": round(quote * 100) if ok else None, "ueberlebt": 100 - round(quote * 100) if ok else None,
            "zeitueberschreitung": 0 if ok else None, "fehler": 0 if ok else None,
            "quote": quote if ok else None, "dauer_s": 10.0, "status": status}


def _schreibe(pfad, zeilen):
    pfad.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")


def test_zusammenfuehren_duplikat_nur_einmal(tmp_path, capsys):
    alt = tmp_path / "verlauf.jsonl"
    _schreibe(alt, [_zeile("2026-12-01T01:41:00Z", 0.74)])
    neu1 = tmp_path / "a.jsonl"
    neu2 = tmp_path / "b.jsonl"
    _schreibe(neu1, [_zeile("2026-12-01T01:41:00Z", 0.74), _zeile("2026-12-02T01:41:00Z", 0.75)])
    _schreibe(neu2, [_zeile("2026-12-02T01:41:00Z", 0.75), _zeile("2026-12-02T01:41:00Z", 0.5, ziel="welle_merge_schmal")])
    assert mt.main(["zusammenfuehren", "--verlauf", str(alt), "--neu", str(neu1), str(neu2)]) == 0
    zeilen = _zeilen(alt)
    assert [(z["datum"][:10], z["ziel"]) for z in zeilen] == [
        ("2026-12-01", "schrumpf_pruefung"), ("2026-12-02", "schrumpf_pruefung"), ("2026-12-02", "welle_merge_schmal")]
    assert capsys.readouterr().err.count("Duplikat") == 2


def test_zusammenfuehren_unlesbarer_verlauf_exit_2(tmp_path):
    alt = tmp_path / "verlauf.jsonl"
    alt.write_text("keine json-zeile\n", encoding="utf-8")
    neu = tmp_path / "a.jsonl"
    _schreibe(neu, [_zeile("2026-12-02T01:41:00Z", 0.75)])
    assert mt.main(["zusammenfuehren", "--verlauf", str(alt), "--neu", str(neu)]) == 2
    assert mt.main(["zusammenfuehren", "--verlauf", str(tmp_path / "fehlt.jsonl"), "--neu", str(neu)]) == 2


@pytest.mark.parametrize("feld,wert,status", [
    ("quote", "kaputt", "ok"), ("mutanten", "100", "ok"), ("getoetet", 1.5, "ok"), ("fehler", True, "ok"),
    ("dauer_s", "schnell", "ok"), ("ziel", 7, "ok"), ("quote", 0.5, "kein_bericht"), ("mutanten", 3, "unlesbar")])
def test_verlauf_typverstoss_exit_2_mit_zeilennummer(tmp_path, capsys, feld, wert, status):
    verlauf = tmp_path / "verlauf.jsonl"
    schlecht = _zeile("2026-12-02T01:41:00Z", 0.75, status=status)
    schlecht[feld] = wert
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 0.74), schlecht])
    assert mt.main(["zeigen", "--verlauf", str(verlauf)]) == 2
    err = capsys.readouterr().err
    assert f"{verlauf}:2:" in err and f"Feld {feld}" in err
    neu = tmp_path / "a.jsonl"
    _schreibe(neu, [_zeile("2026-12-03T01:41:00Z", 0.75)])
    assert mt.main(["zusammenfuehren", "--verlauf", str(verlauf), "--neu", str(neu)]) == 2


def test_verlauf_gueltige_typen_werden_gelesen(tmp_path):
    verlauf = tmp_path / "verlauf.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 1), _zeile("2026-12-02T01:41:00Z", None, status="kein_bericht")])
    assert len(mt.verlauf_lesen(verlauf)) == 2
    assert mt.main(["zeigen", "--verlauf", str(verlauf)]) == 0


def test_zeigen_delta_zum_vorlauf(tmp_path):
    verlauf = tmp_path / "verlauf.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-02T01:41:00Z", 0.75), _zeile("2026-12-01T01:41:00Z", 0.74),
                        _zeile("2026-12-03T01:41:00Z", None, status="kein_bericht"),
                        _zeile("2026-12-04T01:41:00Z", 0.70),
                        _zeile("2026-12-01T01:41:00Z", 0.5, ziel="welle_merge_schmal")])
    md = tmp_path / "summary.md"
    md.write_text("vorher\n", encoding="utf-8")
    assert mt.main(["zeigen", "--verlauf", str(verlauf), "--md", str(md)]) == 0
    text = md.read_text(encoding="utf-8")
    assert text.startswith("vorher\n")                                 # angehaengt, nicht ueberschrieben
    assert "Δ Quote zum Vorlauf" in text and "## schrumpf_pruefung" in text and "## welle_merge_schmal" in text
    zeilen = [z for z in text.splitlines() if z.startswith("| 2026-12-0")]
    schrumpf = [z for z in zeilen if "74.00 %" in z or "75.00 %" in z or "70.00 %" in z or "kein_bericht" in z]
    assert [z.split("|")[1].strip()[:10] for z in schrumpf] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
    zellen = [[c.strip() for c in z.split("|")] for z in schrumpf]
    assert [c[10] for c in zellen] == ["–", "+1.00 pp", "–", "–"]    # Vorlauf ohne Quote -> kein Delta
    for wort in ("Ampel", "Zielwert erreicht", "bestanden", "durchgefallen"):   # kein Urteil
        assert wort not in text


def test_zeigen_fenster_30(tmp_path):
    verlauf = tmp_path / "verlauf.jsonl"
    _schreibe(verlauf, [_zeile(f"2026-10-{t:02d}T01:41:00Z", 0.5 + t / 1000) for t in range(1, 32)]
              + [_zeile(f"2026-11-{t:02d}T01:41:00Z", 0.6) for t in range(1, 5)])
    md = tmp_path / "s.md"
    assert mt.main(["zeigen", "--verlauf", str(verlauf), "--md", str(md)]) == 0
    text = md.read_text(encoding="utf-8")
    assert len([z for z in text.splitlines() if z.startswith("| 2026-")]) == mt.FENSTER
    assert "5 ältere Einträge" in text


def test_schreibfehler_exit_2_mit_pfad(tmp_path, capsys):
    fehlt = tmp_path / "gibt_es_nicht" / "datei"
    bericht = tmp_path / "bericht.json"
    bericht.write_text(json.dumps(_bericht(10, 2, 0)), encoding="utf-8")
    assert _eintragen(tmp_path, bericht, fehlt) == 2
    assert str(fehlt) in capsys.readouterr().err
    verlauf = tmp_path / "verlauf.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 0.74)])
    neu = tmp_path / "a.jsonl"
    _schreibe(neu, [_zeile("2026-12-02T01:41:00Z", 0.75)])
    assert mt.main(["zusammenfuehren", "--verlauf", str(tmp_path / "x" / "v.jsonl"), "--neu", str(neu)]) == 2
    assert mt.main(["zeigen", "--verlauf", str(verlauf), "--md", str(fehlt)]) == 2
    assert str(fehlt) in capsys.readouterr().err


# ---------------------------------------------------------------- (c) Budget-Sperre und Kosten (Mini #1321)

import ci_testweg as ci  # noqa: E402


def test_eintragen_job_ausgefallen_zahlen_leer(tmp_path, capsys):
    verlauf = tmp_path / "zeile.jsonl"
    assert mt.main(["eintragen", "--ziel", "schrumpf_pruefung", "--job-ausgefallen", "--commit", "abc",
                    "--verlauf", str(verlauf)]) == 0
    (zeile,) = _zeilen(verlauf)
    assert zeile["status"] == "job_ausgefallen"
    assert all(zeile[f] is None for f in mt.ZAHL_FELDER + ("quote", "dauer_s"))
    assert "Mess-Job ausgefallen" in capsys.readouterr().err
    assert len(mt.verlauf_lesen(verlauf)) == 1                            # status gilt im Verlauf als gueltig
    assert mt.main(["eintragen", "--ziel", "x", "--job-ausgefallen", "--budget-gesperrt", "--commit", "c",
                    "--verlauf", str(tmp_path / "z2.jsonl")]) == 2


def test_zeigen_job_ausgefallen_ohne_delta(tmp_path):
    verlauf = tmp_path / "v.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 0.74), _zeile("2026-12-02T01:41:00Z", 0, status="job_ausgefallen")])
    md = tmp_path / "s.md"
    assert mt.main(["zeigen", "--verlauf", str(verlauf), "--md", str(md)]) == 0
    assert "job_ausgefallen" in md.read_text(encoding="utf-8")


def test_eine_quelle_fuer_satz_und_schwelle():
    text = (ROOT / "scripts/mutation_trend.py").read_text(encoding="utf-8")
    assert "0.010" not in text and "0.9" not in text                     # keine zweite Konstante
    assert "SATZ_USD_JE_MIN" in text and "BUDGET_SCHWELLE" in text


def test_eintragen_budget_gesperrt_zahlen_leer(tmp_path, capsys):
    verlauf = tmp_path / "zeile.jsonl"
    assert mt.main(["eintragen", "--ziel", "schrumpf_pruefung", "--budget-gesperrt", "--commit", "abc",
                    "--verlauf", str(verlauf)]) == 0
    (zeile,) = _zeilen(verlauf)
    assert zeile["status"] == "budget_gesperrt"
    assert all(zeile[f] is None for f in mt.ZAHL_FELDER + ("quote", "dauer_s"))
    assert "Budget-Sperre" in capsys.readouterr().err
    assert len(mt.verlauf_lesen(verlauf)) == 1                            # status gilt im Verlauf als gueltig


def test_eintragen_ohne_bericht_und_ohne_sperre_exit_2(tmp_path):
    assert mt.main(["eintragen", "--ziel", "x", "--commit", "c", "--verlauf", str(tmp_path / "z.jsonl")]) == 2


def test_zeigen_budget_gesperrt_ohne_delta(tmp_path):
    verlauf = tmp_path / "v.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 0.74), _zeile("2026-12-02T01:41:00Z", 0, status="budget_gesperrt")])
    md = tmp_path / "s.md"
    assert mt.main(["zeigen", "--verlauf", str(verlauf), "--md", str(md)]) == 0
    assert "budget_gesperrt" in md.read_text(encoding="utf-8")


class FalschesGh:
    """Ersetzt `gh`: Antworten je Aufruf-Muster; Downloads schreiben die Stand-Dateien."""

    def __init__(self, staende=(), liste=None, sperrlaeufe=None, jobs=None, fehler_bei=None):
        self.staende, self.liste, self.sperrlaeufe, self.jobs, self.fehler_bei = staende, liste, sperrlaeufe, jobs, fehler_bei
        self.aufrufe = []

    def __call__(self, argumente):
        self.aufrufe.append(argumente)
        if self.fehler_bei and self.fehler_bei in " ".join(argumente):
            raise mt.GhFehler("gescheitert")
        if argumente[0] == "run":                                           # run download
            ziel = Path(argumente[argumente.index("--dir") + 1])
            ziel.mkdir(parents=True, exist_ok=True)
            (ziel / "ks-hosted-stand.json").write_text(json.dumps(self.staende[0]), encoding="utf-8")
            return ""
        url = argumente[1]
        if "name=ks-hosted-stand" in url:
            return json.dumps(self.liste if self.liste is not None else {"total_count": 0, "artifacts": []})
        if "/workflows/" in url:
            return json.dumps(self.sperrlaeufe if self.sperrlaeufe is not None else {"total_count": 0, "workflow_runs": []})
        if "/jobs" in url:
            return json.dumps(self.jobs)
        raise AssertionError(url)


def _stand(minuten):
    monat = datetime.now(timezone.utc).strftime("%Y-%m")
    return {"format": 1, "monat": monat, "laeufe": {"1": float(minuten)}, "monate": {monat: {"1": float(minuten)}},
            "satz_usd_je_min": ci.SATZ_USD_JE_MIN, "art": ci.STAND_ART}


def _liste_mit_stand():
    return {"total_count": 1, "artifacts": [{"id": 5, "name": "ks-hosted-stand", "expired": False,
                                             "created_at": "2026-12-03T10:00:00Z", "workflow_run": {"id": 77}}]}


def _entscheiden(tmp_path, budget, gh, monkeypatch):
    monkeypatch.setattr(mt, "_gh", gh)
    return mt.budget_entscheiden(budget, "o/r", tmp_path / "arbeit")


def test_budget_frei_unter_schwelle(tmp_path, monkeypatch):
    e = _entscheiden(tmp_path, "100", FalschesGh([_stand(1000)], _liste_mit_stand()), monkeypatch)   # 10 $ von 100 $
    assert e["messen"] is True and e["sperre"] == "frei" and e["summe_usd"] == pytest.approx(10.0)


def test_budget_gesperrt_ab_schwelle(tmp_path, monkeypatch):
    # 90 % von 100 $ = 90 $ = 9000 Minuten: Schwelle aus ci_testweg.BUDGET_SCHWELLE, nicht neu erfunden
    minuten = ci.BUDGET_SCHWELLE * 100 / ci.SATZ_USD_JE_MIN
    e = _entscheiden(tmp_path, "100", FalschesGh([_stand(minuten)], _liste_mit_stand()), monkeypatch)
    assert e["messen"] is False and "Budgetstand" in e["grund"] and "lokal" in e["grund"]


def test_budget_von_github_abgelehnt_gesperrt(tmp_path, monkeypatch):
    stand = _stand(10)
    monat = stand["monat"]
    stand["sperre"] = {"monat": monat, "grund": "Spending limit", "erkannt_um": f"{monat}-02T01:00:00Z", "lauf": "9"}
    e = _entscheiden(tmp_path, "", FalschesGh([stand], _liste_mit_stand()), monkeypatch)             # auch ohne Budget-Variable
    assert e["messen"] is False and e["sperre"] == "gesperrt"


def test_budget_ohne_variable_misst_mit_hinweis(tmp_path, monkeypatch):
    e = _entscheiden(tmp_path, "", FalschesGh([_stand(10)], _liste_mit_stand()), monkeypatch)
    assert e["messen"] is True and "KS_HOSTED_BUDGET_USD nicht gesetzt" in e["grund"]


def test_budget_stand_nicht_lesbar_mit_budget_gesperrt_ohne_budget_misst(tmp_path, monkeypatch):
    kaputt = FalschesGh(fehler_bei="name=ks-hosted-stand")
    e = _entscheiden(tmp_path, "100", kaputt, monkeypatch)
    assert e["messen"] is False and e["stand_fehler"] and "fail-safe beim Geld" in e["grund"]
    e = _entscheiden(tmp_path, "", FalschesGh(fehler_bei="name=ks-hosted-stand"), monkeypatch)
    assert e["messen"] is True and "nicht lesbar" in e["grund"]


def test_budget_kein_stand_mit_budget_gesperrt(tmp_path, monkeypatch):
    e = _entscheiden(tmp_path, "100", FalschesGh(), monkeypatch)                         # keine Stand-Artefakte
    assert e["messen"] is False and "kein Hosted-Stand lesbar" in e["grund"]


def test_befehl_budget_schreibt_ausgabe_und_summary(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(mt, "budget_entscheiden", lambda b, r, a: {
        "messen": False, "grund": "Budgetstand 95.00 $ >= 90 %", "sperre": "frei", "stand_fehler": "",
        "summe_usd": 95.0, "budget": "100", "schwelle": 0.9})
    ausgabe, summary = tmp_path / "out", tmp_path / "sum.md"
    assert mt.main(["budget", "--budget-usd", "100", "--repo", "o/r", "--arbeit", str(tmp_path / "a"),
                    "--ausgabe", str(ausgabe), "--summary", str(summary)]) == 0
    assert ausgabe.read_text(encoding="utf-8").splitlines() == ["messen=nein", "grund=Budgetstand 95.00 $ >= 90 %"]
    text = summary.read_text(encoding="utf-8")
    assert "ausgefallen (Budget-Sperre)" in text and "Kein lokaler Ausweichweg" in text
    assert "::warning::" in capsys.readouterr().out


def _job(name, start, ende, labels=("ubuntu-latest",)):
    return {"name": name, "status": "completed", "conclusion": "success", "labels": list(labels),
            "started_at": start, "completed_at": ende}


def test_kosten_je_job_summe_und_hochrechnung():
    jobs = {"jobs": [_job("vorbereiten", "2026-12-04T01:41:00Z", "2026-12-04T01:46:00Z"),
                     _job("messen schrumpf_pruefung", "2026-12-04T01:47:00Z", "2026-12-04T02:54:30Z", ("windows-latest",))]}
    text = mt.kosten_text(jobs, datetime(2026, 12, 4, 3, 0, tzinfo=timezone.utc))
    assert "| vorbereiten | 5 | 0.05 |" in text
    assert "| messen schrumpf_pruefung | 68 | 0.68 |" in text              # 67,5 min -> 68 volle Minuten
    assert "| **Summe** | **73** | **0.73** |" in text
    assert f"{0.73 * 4.35:.2f} $" in text and "4.35 Läufen" in text


def test_kosten_laufender_job_bis_jetzt_und_unbestimmbarer_job_laut():
    laufend = {"name": "trend", "status": "in_progress", "labels": ["ubuntu-latest"], "started_at": "2026-12-04T02:55:00Z"}
    kaputt = {"name": "x", "status": "completed", "conclusion": "success", "labels": ["ubuntu-latest"]}
    text = mt.kosten_text({"jobs": [laufend, kaputt]}, datetime(2026, 12, 4, 3, 0, tzinfo=timezone.utc))
    assert "| trend | 5 | 0.05 | läuft noch" in text
    assert "| x | nicht bestimmbar" in text and "ohne 1 nicht bestimmbare(n) Job(s)" in text


def test_befehl_kosten_lesefehler_laut_exit_0(tmp_path, capsys, monkeypatch):
    md = tmp_path / "s.md"

    class A:
        repo, lauf, md = "o/r", "1", str(tmp_path / "s.md")

    monkeypatch.setattr(mt, "_gh", FalschesGh(fehler_bei="/jobs"))
    assert mt.befehl_kosten(A) == 0
    assert "Kosten nicht lesbar" in md.read_text(encoding="utf-8")
    assert "::warning::Kosten nicht lesbar" in capsys.readouterr().out


def test_befehl_kosten_liest_jobs_ueber_gh(tmp_path, monkeypatch):
    jobs = {"total_count": 1, "jobs": [_job("vorbereiten", "2026-12-04T01:41:00Z", "2026-12-04T01:43:00Z")]}

    class A:
        repo, lauf, md = "o/r", "1", str(tmp_path / "s.md")

    monkeypatch.setattr(mt, "_gh", FalschesGh(jobs=jobs))
    assert mt.befehl_kosten(A) == 0
    assert "| vorbereiten | 2 | 0.02 |" in (tmp_path / "s.md").read_text(encoding="utf-8")


def test_main_zusammenfuehren_ueber_cli(tmp_path):
    verlauf, neu = tmp_path / "v.jsonl", tmp_path / "n.jsonl"
    _schreibe(verlauf, [_zeile("2026-12-01T01:41:00Z", 0.74)])
    _schreibe(neu, [_zeile("2026-12-01T01:41:00Z", 0.74), _zeile("2026-12-02T01:41:00Z", 0.75)])
    assert mt.main(["zusammenfuehren", "--verlauf", str(verlauf), "--neu", str(neu)]) == 0
    assert len(_zeilen(verlauf)) == 2                                    # Duplikat nur einmal


def test_main_kosten_lauf_ueber_cli_mit_gefaelschtem_gh(tmp_path, monkeypatch):
    """Regression #3399: `kosten --lauf` ueberschrieb die Befehlsfunktion (TypeError: 'str' object is not callable)."""
    jobs = {"total_count": 1, "jobs": [_job("vorbereiten", "2026-12-04T01:41:00Z", "2026-12-04T01:43:00Z")]}
    fals = FalschesGh(jobs=jobs)
    monkeypatch.setattr(mt, "_gh", fals)
    md = tmp_path / "s.md"
    assert mt.main(["kosten", "--repo", "o/r", "--lauf", "123", "--md", str(md)]) == 0
    assert "| vorbereiten | 2 | 0.02 |" in md.read_text(encoding="utf-8")
    assert any("123" in " ".join(a) for a in fals.aufrufe)               # --lauf kam als Lauf-ID an


def test_alle_unterbefehle_haben_eine_befehlsfunktion():
    parser = mt.parser_bauen()
    unter = next(a for a in parser._actions if getattr(a, "choices", None) and "kosten" in a.choices)
    for name, p in unter.choices.items():
        assert callable(p.get_default("funktion")), name


def _budget_args(tmp_path):
    return ["budget", "--budget-usd", "100", "--repo", "o/r", "--arbeit", str(tmp_path / "a"),
            "--ausgabe", str(tmp_path / "out")]


def _e(**kw):
    e = {"messen": True, "grund": "Schalter github", "warnung": "", "sperre": "frei", "stand_fehler": "",
         "summe_usd": 10.0, "budget": "100", "schwelle": 0.9}
    e.update(kw)
    return e


def test_befehl_budget_frei_ohne_warnung_nur_summary(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(mt, "budget_entscheiden", lambda b, r, a: _e())
    summary = tmp_path / "sum.md"
    assert mt.main(_budget_args(tmp_path) + ["--summary", str(summary)]) == 0
    assert "::warning::" not in capsys.readouterr().out
    text = summary.read_text(encoding="utf-8")
    assert "Messung laeuft" in text and "Hinweis" not in text


def test_befehl_budget_warnfaelle_warnen(tmp_path, capsys, monkeypatch):
    for e in (_e(warnung="Sperrstand unbekannt"), _e(budget="", grund="keine Budgetsperre"), _e(messen=False)):
        monkeypatch.setattr(mt, "budget_entscheiden", lambda b, r, a, e=e: e)
        assert mt.main(_budget_args(tmp_path)) == 0
        assert "::warning::" in capsys.readouterr().out
