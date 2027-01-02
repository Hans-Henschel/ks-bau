"""W-KSBAU-6 B'4.1 (Entscheidung L8, Befund 17-t4422): Warten endet bei rotem
Pflicht-Check.

Plan: `BAUPLAN_SYS-KSBAU-01_W-KSBAU-6.md`, Abschnitt `B'4.1`, Tests 29 bis 33.

Fake `gh`/Fake `wm` (Testgrenzen B'4): faengt die Auswertung des
`statusCheckRollup` am Antrag-Kopf, die Namen aus den `queue_conditions` und
den Abbruch vor jedem weiteren Takt. Faengt NICHT, wie Mergify und GitHub bei
einem roten Check wirklich antworten und ob mehrere Laeufe gleichen Namens am
echten Antrag so erscheinen wie im Fake (Probe B'4.6 (d), von Hand).
Kein Netz, kein echtes `gh`.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import welle_merge as wm  # noqa: E402

KOPF = "a" * 40

# Form von `ks-bau` (.mergify.yml:16-23 @ ba1a14e): kein ks-vortest, drei Pflicht-Checks.
WARTESCHLANGE_KS_BAU = (
    "queue_rules:\n"
    "  - name: default\n"
    "    queue_conditions:\n"
    "      - check-success = ks-gate\n"
    "      - check-success = gitleaks\n"
    "      - check-success = ks-tests\n"
    "    merge_conditions:\n"
    "      - check-success = ks-tests\n")

# Form von `kalter-stern` (.mergify.yml): nur ks-vortest in den queue_conditions,
# die uebrigen Pflicht-Checks stehen in den merge_conditions.
WARTESCHLANGE_KALTER_STERN = (
    "queue_rules:\n"
    "  - name: default\n"
    "    queue_conditions:\n"
    "      - check-success = ks-vortest\n"
    "    merge_conditions:\n"
    "      - check-success = ks-gate\n"
    "      - check-success = gitleaks\n"
    "  - name: notweg\n"
    "    queue_conditions:\n"
    "      - label = ks-notweg\n"
    "    merge_conditions:\n"
    "      - check-success = ks-gate\n")


def _check(name, conclusion, status="COMPLETED"):
    return {"name": name, "conclusion": conclusion, "status": status}


def _pr_daten(rollup, **extra):
    daten = {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": KOPF,
             "labels": [], "comments": [], "statusCheckRollup": rollup}
    daten.update(extra)
    return daten


def _gh_json_fake(antworten, *, check_runs=None):
    """`gh pr view --json <Felder>`- und `api …/check-runs`-Attrappe: `gh pr view`
    liefert nur die angefragten Felder (Fordert der Code `statusCheckRollup`
    nicht an, fehlt es), `api` liefert die vorgegebenen Check-Runs."""
    folge = iter(antworten)

    def gh_json(args, cwd, gh=None):
        # SYS-FIXDIENST-01 W2: nimmt den wartenden gh-Aufrufer als zusaetzliches
        # Positions-Argument an, ignoriert ihn; Pruefung unveraendert.
        a = list(args)
        if a and a[0] == "api":
            return (check_runs if check_runs is not None else {"check_runs": []}), ""
        felder = a[a.index("--json") + 1].split(",") if "--json" in a else []
        return {k: v for k, v in next(folge).items() if k in felder}, ""
    return gh_json


@pytest.fixture(autouse=True)
def _bedingte_check_runs(monkeypatch):
    # E1: Check-Runs verlassen _gh_json; kein echtes gh in dieser Testwelt.
    monkeypatch.setattr(wm, "_gh_bedingt", lambda *a, **k: ({"check_runs": []}, True, ""))


# ---------------------------------------------------------------- Test 29

def test_pflichtcheck_rot_beendet_warten_mit_namen(tmp_path, monkeypatch):
    """Form `ks-bau`: `ks-tests` endet am Kopf mit FAILURE, ks-gate/gitleaks SUCCESS,
    Mergify bleibt bei „Waiting for queue conditions“ -> `('raus', 'Pflicht-Check
    ks-tests rot am Kopf <12>')`, hoechstens ein Schlaf. Faengt: Befund 17-t4422
    (Endlos-Warten bei rotem Pflicht-Check, weil nur `ks-vortest` gelesen wurde)."""
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KS_BAU, encoding="utf-8")
    rollup = [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
              _check("ks-tests", "FAILURE")]
    monkeypatch.setattr(wm, "_gh_json",
                        _gh_json_fake([_pr_daten(rollup)]))
    monkeypatch.setattr(wm, "_mergify_lauf", lambda *a: pytest.fail(
        "Mergify-Check-Run gelesen, obwohl der Pflicht-Check am Kopf schon rot ist"))
    schlaefe = []

    def schlafen(sek):
        schlaefe.append(sek)
        assert len(schlaefe) <= 3, "wartet weiter trotz rotem Pflicht-Check ks-tests"

    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlafen)
    assert ende == "raus", (ende, grund)
    assert "Pflicht-Check ks-tests rot am Kopf " + KOPF[:12] in grund, grund
    assert len(schlaefe) <= 1, schlaefe


# ---------------------------------------------------------------- Test 30

@pytest.mark.parametrize("fall, rollup", [
    ("laeuft", [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
                _check("ks-tests", None, "IN_PROGRESS")]),
    ("fehlt", [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS")]),
    ("cancelled", [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
                   _check("ks-tests", "CANCELLED")]),
    ("wiederholt", [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
                    _check("ks-tests", "FAILURE"), _check("ks-tests", None, "IN_PROGRESS")]),
])
def test_pflichtcheck_laeuft_fehlt_oder_wird_wiederholt_wartet_weiter(tmp_path, monkeypatch,
                                                                     fall, rollup):
    """`ks-tests` laeuft / fehlt / CANCELLED / FAILURE mit zweitem laufenden Lauf
    gleichen Namens (Wiederholung): kein `'raus'` wegen des Checks, es wird
    geschlafen und der naechste Takt gelesen (hier MERGED). Faengt: zu fruehes
    Abbrechen (falsche Rotmeldung)."""
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KS_BAU, encoding="utf-8")
    offen = _pr_daten(rollup)
    gemergt = _pr_daten(rollup, state="MERGED")
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([offen, gemergt]))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlaefe.append)
    assert ende == "merged", (fall, ende, grund)
    assert "Pflicht-Check" not in grund, grund
    assert len(schlaefe) >= 1, (fall, schlaefe)


# ---------------------------------------------------------------- Test 31

def test_kalter_stern_form_nur_vortest_zaehlt(tmp_path, monkeypatch):
    """Form `kalter-stern`: in den `queue_conditions` steht nur `ks-vortest`, die
    zweite Regel `label = ks-notweg`. `ks-gate` = FAILURE am Kopf (es steht nur in
    den `merge_conditions`) mit `ks-vortest` = SUCCESS -> kein `'raus'`; `ks-vortest`
    = FAILURE bleibt `'raus'` wie bisher (vorhandener Vertrag). Faengt:
    Ueberreaktion auf Merge-Bedingungen in `kalter-stern`."""
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KALTER_STERN, encoding="utf-8")
    # 1) ks-gate rot, ks-vortest gruen: kein 'raus'
    rollup = [_check("ks-gate", "FAILURE"), _check("gitleaks", "SUCCESS"),
              _check("ks-vortest", "SUCCESS")]
    offen = _pr_daten(rollup)
    gemergt = _pr_daten(rollup, state="MERGED")
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([offen, gemergt]))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("success", ""))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                            takt=0.0, schlafen=schlaefe.append)
    assert ende == "merged", (ende, grund)
    assert "Pflicht-Check" not in grund, grund
    assert len(schlaefe) == 1, schlaefe
    # 2) ks-vortest rot bleibt 'raus' wie bisher
    rollup_rot = [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
                  _check("ks-vortest", "FAILURE")]
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([_pr_daten(rollup_rot)]))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("failure", ""))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlaefe.append)
    assert ende == "raus", (ende, grund)
    assert "ks-vortest rot nach dem Einreihen am Kopf " + KOPF[:12] in grund, grund


# ---------------------------------------------------------------- Test 32

def test_ausreihen_bei_jeder_queue_bedingung_mit_check_namen(tmp_path, monkeypatch):
    """`_vortest_ausreihen` reiht bei jeder `queue_conditions`-Regel mit
    Check-Namen aus: Form `ks-bau` -> ein Kommentar `@mergifyio dequeue`, Form
    `kalter-stern` -> wie bisher einer; ohne Check-Namen oder ohne Datei -> keiner.
    Faengt: einen roten, eingereihten Antrag, der in der Schlange von `ks-bau`
    stehen bleibt."""
    aufrufe = []

    def gh(args, cwd):
        aufrufe.append((list(args), cwd))
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    monkeypatch.setattr(wm, "_gh", gh)
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KS_BAU, encoding="utf-8")
    wm._vortest_ausreihen(str(tmp_path), "7")
    assert aufrufe == [(["pr", "comment", "7", "--body", "@mergifyio dequeue"], str(tmp_path))], aufrufe

    aufrufe.clear()
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KALTER_STERN, encoding="utf-8")
    wm._vortest_ausreihen(str(tmp_path), "7")
    assert aufrufe == [(["pr", "comment", "7", "--body", "@mergifyio dequeue"], str(tmp_path))], aufrufe

    aufrufe.clear()
    (tmp_path / ".mergify.yml").write_text(
        "queue_rules:\n  - name: default\n    queue_conditions:\n      - label = ks-notweg\n",
        encoding="utf-8")
    wm._vortest_ausreihen(str(tmp_path), "7")
    assert aufrufe == [], aufrufe

    (tmp_path / ".mergify.yml").unlink()
    wm._vortest_ausreihen(str(tmp_path), "7")
    assert aufrufe == [], aufrufe


# ---------------------------------------------------------------- Test 33

def test_queue_pflicht_checks_liest_alle_namen_und_nur_queue_conditions(tmp_path):
    """Parser: alle `check-success = X` direkt unter `queue_conditions` (mit und
    ohne Anfuehrungszeichen, mit Zeilen-Kommentar), keine aus `merge_conditions`,
    keine aus `or:`-Bloecken, leere Liste ohne Datei oder bei unlesbarer Datei.
    Faengt: falsch gelesene Namen (zu viele: falsche Rotmeldung; zu wenige:
    Befund 17-t4422 bleibt)."""
    (tmp_path / ".mergify.yml").write_text(
        "# Mergify-Regeln\n"
        "queue_rules:\n"
        "  - name: default\n"
        "    queue_conditions:\n"
        "      - check-success = ks-gate  # Zeilen-Kommentar\n"
        "      - 'check-success = gitleaks'\n"
        "      - \"check-success = ks-tests\"\n"
        "      - check-success = build and test  # Name mit Leerzeichen\n"
        "      - 'check-success = build and lint'\n"
        "      - label = ks-notweg\n"
        "      - or:\n"
        "          - check-success = ks-papier\n"
        "          - check-skipped = ks-papier\n"
        "    merge_conditions:\n"
        "      - check-success = ks-nur-merge\n"
        "  - name: notweg\n"
        "    queue_conditions:\n"
        "      - label = ks-notweg\n"
        "    merge_conditions:\n"
        "      - check-success = gitleaks\n",
        encoding="utf-8")
    assert wm._queue_pflicht_checks(str(tmp_path)) == [
        "ks-gate", "gitleaks", "ks-tests", "build and test", "build and lint"]
    assert wm._vortest_pflicht(str(tmp_path)) is False

    assert wm._queue_pflicht_checks(str(tmp_path / "gibt-es-nicht")) == []
    (tmp_path / ".mergify.yml").write_bytes(b"\xff\xfe\x00kaputt")
    assert wm._queue_pflicht_checks(str(tmp_path)) == []

    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KALTER_STERN, encoding="utf-8")
    assert wm._queue_pflicht_checks(str(tmp_path)) == ["ks-vortest"]
    assert wm._vortest_pflicht(str(tmp_path)) is True


# --------------------------------------------- Nachbesserung Runde 2: Notweg

def test_notweg_label_ohne_alternative_beendet_warten_mit_namen(tmp_path, monkeypatch):
    """Form `ks-bau` kennt in den `queue_conditions` keine Alternative
    `label = ks-notweg`: ein gesetztes Notweg-Label schaltet die Auswertung der
    Pflicht-Checks nicht ab. Roter `ks-tests` beendet das Warten mit Namen.
    Faengt: ein Label, das die pruefenden Bedingungen einer fremden Repo-Form
    (ohne Notweg-Regel) still uebergeht."""
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KS_BAU, encoding="utf-8")
    rollup = [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
              _check("ks-tests", "FAILURE")]
    offen = _pr_daten(rollup, labels=[{"name": "ks-notweg"}])
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([offen]))
    monkeypatch.setattr(wm, "_mergify_lauf", lambda *a: (None, ""))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlaefe.append)
    assert ende == "raus", (ende, grund)
    assert "Pflicht-Check ks-tests rot am Kopf " + KOPF[:12] in grund, grund
    assert len(schlaefe) <= 1, schlaefe


def test_notweg_label_mit_alternative_wartet_weiter(tmp_path, monkeypatch):
    """Form `kalter-stern` hat die Alternative `label = ks-notweg` in den
    `queue_conditions` (eigene Notweg-Regel, die keinen Check verlangt): mit dem
    Label wartet das Setzen bei rotem `ks-vortest` weiter wie bisher. Faengt:
    einen Abbruch des zugelassenen Notwegs durch die Rollup-Pruefung."""
    (tmp_path / ".mergify.yml").write_text(WARTESCHLANGE_KALTER_STERN, encoding="utf-8")
    rollup = [_check("ks-gate", "SUCCESS"), _check("gitleaks", "SUCCESS"),
              _check("ks-vortest", "FAILURE")]
    notweg = [{"name": "ks-notweg"}]
    offen = _pr_daten(rollup, labels=notweg)
    gemergt = _pr_daten(rollup, labels=notweg, state="MERGED")
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([offen, gemergt]))
    monkeypatch.setattr(wm, "_mergify_lauf", lambda *a: (None, ""))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlaefe.append)
    assert ende == "merged", (ende, grund)
    assert "Pflicht-Check" not in grund, grund
    assert len(schlaefe) == 1, schlaefe


# ------------------------------------------------- Nachbesserung: fehlende Datei laut

def test_fehlende_mergify_datei_meldet_laut_und_wartet_mit_konsequenz(tmp_path, monkeypatch,
                                                                    capsys):
    """Fehlt die `.mergify.yml` oder ist sie unlesbar, ergibt `_queue_pflicht_checks`
    `[]` — aber nicht still: eine Meldung mit Pfad und Grund, und beim Weiterwarten
    die ausgewiesene Konsequenz „Pflicht-Checks nicht ueberwacht“ (Wert, Quelle,
    Konsequenz). Faengt: ein stilles `[]`, das einen roten Pflicht-Check unbemerkt
    bis zum Endlos-Warten laufen laesst."""
    fehlend = tmp_path / ".mergify.yml"
    gemergt = _pr_daten([], state="MERGED")
    monkeypatch.setattr(wm, "_gh_json", _gh_json_fake([_pr_daten([]), gemergt]))
    monkeypatch.setattr(wm, "_mergify_lauf", lambda *a: (None, ""))
    schlaefe = []
    ende, grund = wm._warteschlange_abwarten(str(tmp_path), "7", KOPF, zweig="ticket/7-x",
                                             takt=0.0, schlafen=schlaefe.append)
    assert ende == "merged", (ende, grund)
    assert len(schlaefe) == 1, schlaefe
    fehler = capsys.readouterr().err
    assert str(fehlend) in fehler, fehler
    assert "Pflicht-Checks nicht ueberwacht" in fehler, fehler
    assert "Wert" in fehler and "Quelle" in fehler and "Konsequenz" in fehler, fehler
    # unlesbare Datei: dieselbe laute Meldung mit Pfad und Grund
    fehlend.write_bytes(b"\xff\xfe\x00kaputt")
    assert wm._queue_pflicht_checks(str(tmp_path)) == []
    fehler = capsys.readouterr().err
    assert str(fehlend) in fehler and "Pflicht-Checks nicht ueberwacht" in fehler, fehler
