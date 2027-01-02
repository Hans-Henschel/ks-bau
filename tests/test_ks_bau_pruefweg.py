"""Feste Regel zum Landeweg (BAUPLAN_SYS-KSBAU-01 W-KSBAU-6): Schlange getrennt, Testlauf durch den Einlass,
volle Reihe nur im Pruefzweig.

Liest nur .github/workflows/*.yml und *.yaml sowie .mergify.yml. Das Verhalten von Mergify selbst und Einstellungen am Repo
faengt der Test nicht.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.schwer(warum_nicht_leichter="test_ks_gate_fenster_schritt_meldet_fund_und_ausfall prueft echten PowerShell-Workflow-Schritt aus ks-bau-pruefung.yml", zustaendig="ticket-5872")

ROOT = Path(__file__).resolve().parents[1]
PRUEFUNG = ".github/workflows/ks-bau-pruefung.yml"
MERGIFY = ".mergify.yml"

# Immer geschuetzt, auch ohne pytest-Schritt; ks-zeitwerte ist Vorarbeit derselben Kette.
FEST_GESCHUETZT = ("ks-gate", "gitleaks", "ks-zeitwerte")
PFLICHT = ("ks-gate", "gitleaks", "ks-tests")
# Auch mit Pfad davor und als pytest.exe / py.test; nicht pytest-basetemp, pytest.ini, pytest-xdist.
PYTEST = re.compile(r"(?<![\w.-])(?:pytest|py\.test)(?:\.exe)?(?![\w.-])")
EIGEN_WENN = 'if [ "$KS_RECHNER" != "github-hosted" ]; then'


def test_ks_gate_schritt_uebersetzt_nur_budget_ausfall(tmp_path):
    schritt, = [s for s in yaml.safe_load(_echter_stand()[PRUEFUNG])["jobs"]["ks-gate"]["steps"]
                if s.get("name") == "PR-Diff als STAGED simulieren + ks_gate.py aufrufen"]
    shell = shutil.which("pwsh") or shutil.which("powershell")
    assert shell, "PowerShell fuer echten Workflow-Schritt erforderlich"
    # H6/V1: echte Huelle ohne main(); 30 s nur Haengerschutz, Git/Python als Systemgrenzen.
    for code, git_fehler in [(c, "") for c in (0, 1, 2, 3, 4, 10)] + [
            (0, "origin"), (0, "merge"), (0, "reset")]:
        summary = tmp_path / (str(code) + git_fehler + ".md")
        output = tmp_path / "output.txt"
        treiber = (
            f"$env:GITHUB_STEP_SUMMARY = '{summary.as_posix()}'\n"
            f"$env:GITHUB_OUTPUT = '{output.as_posix()}'\n"
            "function git {\n"
            "  $global:LASTEXITCODE = 0\n"
            f"  if (($args[0] -eq 'rev-parse' -and '{git_fehler}' -eq 'origin') -or "
            f"($args[0] -eq 'merge-base' -and '{git_fehler}' -eq 'merge') -or "
            f"($args[0] -eq 'reset' -and '{git_fehler}' -eq 'reset')) {{ $global:LASTEXITCODE = 1; return }}\n"
            "  if ($args[0] -eq 'merge-base') { 'BASE' }\n}\n"
            f"function Invoke-Probe {{ 'SECRET_LIEF'; $global:LASTEXITCODE = {code} }}\n"
            "$env:KS_PY = 'Invoke-Probe'\n" + schritt["run"]
        )
        lauf = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", treiber],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        assert lauf.returncode == (1 if git_fehler in ("merge", "reset") else 0 if code == 3 else code)
        if code == 3 or git_fehler == "origin":
            assert "::warning::" in lauf.stdout and "SECRET_LIEF" in lauf.stdout
            assert "haelt nicht an" in summary.read_text(encoding="utf-8")
        elif git_fehler in ("merge", "reset"):
            assert "SECRET_LIEF" not in lauf.stdout
        else:
            assert "::warning::" not in lauf.stdout


def _befehle(job: dict) -> list[str]:
    """Shell-Zeilen aller run-Schritte ohne Kommentare, Fortsetzungen zusammengezogen."""
    zeilen = []
    for schritt in job.get("steps", []):
        lauf = re.sub(r"[\\`]\n\s*", " ", str(schritt.get("run", "")))
        zeilen += [z.strip() for z in lauf.splitlines() if not z.strip().startswith("#")]
    return zeilen


def _liste(wert) -> list:
    if wert is None:
        return []
    return [wert] if isinstance(wert, str) else list(wert)


def _geschuetzt(jobs: dict) -> set[str]:
    namen = {n for n, j in jobs.items() if n in FEST_GESCHUETZT or any(PYTEST.search(z) for z in _befehle(j))}
    while True:
        sammler = {n for n, j in jobs.items() if n not in namen and namen & set(_liste(j.get("needs")))}
        if not sammler:
            return namen
        namen |= sammler


def _geschuetzte_jobs(dateien: dict[str, str]):
    """(Ort, Name, Job, Ausloeser) je geschuetztem Job aller Workflows."""
    for datei, text in dateien.items():
        if datei == MERGIFY:
            continue
        ablauf = yaml.safe_load(text)
        # YAML 1.1: der Schluessel `on` wird zu True.
        ausloeser = set(_liste(ablauf.get(True, ablauf.get("on"))))
        jobs = ablauf["jobs"]
        for name in sorted(_geschuetzt(jobs)):
            yield f"{datei}: Job {name}", name, jobs[name], ausloeser


def _pruefe_einlass(ort: str, job: dict) -> list[str]:
    """Eigene Rechner: pytest nur ueber testlast_erfassung.py, davor die Rechte-Probe."""
    fehler = []
    for schritt in job.get("steps", []):
        zeilen = _befehle({"steps": [schritt]})
        # Array-Zuweisungen mit den Argumenten enthalten kein pytest; jede Treffer-Zeile ist ein Aufruf.
        if not any(PYTEST.search(z) for z in zeilen):
            continue
        if schritt.get("env", {}).get("KS_RECHNER") != "${{ runner.environment }}" or EIGEN_WENN not in zeilen:
            fehler.append(f"{ort}: Testschritt ohne Zweig fuer eigene Rechner")
            continue
        anfang = zeilen.index(EIGEN_WENN)
        try:
            sonst = zeilen.index("else", anfang)
            ende = zeilen.index("fi", sonst)
        except ValueError:
            fehler.append(f"{ort}: Zweig fuer eigene Rechner unvollstaendig")
            continue
        eigen = zeilen[anfang + 1:sonst]
        aussen = zeilen[:anfang] + zeilen[ende + 1:]
        if not any("startkoordination.py rechteprobe" in z for z in eigen):
            fehler.append(f"{ort}: Rechte-Probe fehlt")
        if not any("testlast_erfassung.py" in z for z in eigen):
            fehler.append(f"{ort}: testlast_erfassung.py fehlt")
        if any(PYTEST.search(z) and "testlast_erfassung.py" not in z for z in eigen + aussen):
            fehler.append(f"{ort}: pytest am Einlass vorbei")
    return fehler


def _verstoesse_schlange_einlass(dateien: dict[str, str]) -> list[str]:
    fehler: list[str] = []
    geschuetzte_namen: set[str] = set()
    for ort, name, job, _ausloeser in _geschuetzte_jobs(dateien):
        geschuetzte_namen |= {name, str(job.get("name", name)).split("${{")[0].strip()}
        fehler += _pruefe_einlass(ort, job)

    regeln = yaml.safe_load(dateien[MERGIFY]).get("queue_rules") or []
    if not regeln:
        fehler.append(f"{MERGIFY}: queue_rules leer")
    for regel in regeln:
        ort = f"{MERGIFY}: Regel {regel.get('name')}"
        einreihen = [str(b) for b in regel.get("queue_conditions") or []]
        landen = [str(b) for b in regel.get("merge_conditions") or []]
        if regel.get("branch_protection_injection_mode") != "merge":
            fehler.append(f"{ort}: branch_protection_injection_mode ist nicht merge")
        if not einreihen:
            fehler.append(f"{ort}: queue_conditions leer")
        if set(einreihen) == set(landen):
            fehler.append(f"{ort}: queue_conditions gleich merge_conditions")
        if any("check-" in b and name in b for b in einreihen for name in geschuetzte_namen):
            fehler.append(f"{ort}: queue_conditions verlangen einen Check eines geschuetzten Jobs")
        if "-from-fork" not in einreihen:
            fehler.append(f"{ort}: -from-fork fehlt")
        fehler += [f"{ort}: merge_conditions ohne {n}" for n in PFLICHT if f"check-success = {n}" not in landen]
    return fehler


def _echter_stand() -> dict[str, str]:
    ablaeufe = ROOT / ".github" / "workflows"
    pfade = [*sorted([*ablaeufe.glob("*.yml"), *ablaeufe.glob("*.yaml")]), ROOT / MERGIFY]
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in pfade}


def _ersetzt(stand: dict[str, str], datei: str, alt: str, neu: str) -> dict[str, str]:
    assert alt in stand[datei], f"Gegenprobe greift nicht: {alt!r}"
    return {**stand, datei: stand[datei].replace(alt, neu, 1)}


def _verstoesse_reprocheck(text: str) -> list[str]:
    """GitHub-Rechner erhalten das gepinnte Werkzeug vor pytest, eigene Rechner nicht."""
    quelle = (ROOT / "scripts/rot_vor_gruen.py").read_text(encoding="utf-8")
    versionen = re.findall(r"@reneturcios/reprocheck@([0-9]+\.[0-9]+\.[0-9]+)", quelle)
    assert len(versionen) == 1, "reprocheck-Pin im Code nicht eindeutig"
    version = versionen[0]
    schritte = yaml.safe_load(text)["jobs"]["ks-tests-teil"]["steps"]
    tests = [i for i, s in enumerate(schritte) if any(PYTEST.search(z) for z in _befehle({"steps": [s]}))]
    werkzeug = [(i, s) for i, s in enumerate(schritte)
                if any("npm install" in z and "@reneturcios/reprocheck@" in z
                       for z in _befehle({"steps": [s]}))]
    if len(werkzeug) != 1:
        return ["reprocheck-Installation fehlt oder ist mehrfach"]
    index, schritt = werkzeug[0]
    fehler = []
    if not tests or index >= min(tests):
        fehler.append("reprocheck nicht vor pytest")
    if schritt.get("if") != "runner.environment == 'github-hosted'" or schritt.get("shell") != "bash":
        fehler.append("reprocheck nicht nur auf GitHub-Rechnern mit bash")
    if "continue-on-error" in schritt:
        fehler.append("reprocheck-Fehler wird uebergangen")
    lauf = "\n".join(_befehle({"steps": [schritt]}))
    pins = re.findall(r"@reneturcios/reprocheck@([^\s\"']+)", lauf)
    if pins != [version] or f'"$version" != "{version}"' not in lauf:
        fehler.append("reprocheck-Version anders als im Code oder ungeprueft")
    for pflicht in ('set -euo pipefail', '--no-audit --no-fund --ignore-scripts',
                    '"$RUNNER_TEMP/reprocheck"', 'node_modules/.bin/reprocheck.cmd',
                    'node_modules/.bin/reprocheck"', 'cygpath -w', '--version',
                    'echo "KS_REPROCHECK=$programm" >> "$GITHUB_ENV"'):
        if pflicht not in lauf:
            fehler.append(f"reprocheck ohne {pflicht}")
    return fehler


def test_reprocheck_kommt_vor_dem_testlauf():
    assert _verstoesse_reprocheck(_echter_stand()[PRUEFUNG]) == []


def test_gegenproben_reprocheck():
    text = _echter_stand()[PRUEFUNG]
    assert _verstoesse_reprocheck(text) == []
    ablauf = yaml.safe_load(text)
    schritte = ablauf["jobs"]["ks-tests-teil"]["steps"]
    index = next(i for i, s in enumerate(schritte) if "@reneturcios/reprocheck@" in s.get("run", ""))
    schritt = schritte[index]

    def probe(neue_schritte):
        return yaml.safe_dump({"jobs": {"ks-tests-teil": {"steps": neue_schritte}}})

    ohne = schritte[:index] + schritte[index + 1:]
    proben = {
        "fehlt": (probe(ohne), "Installation fehlt"),
        "zu spaet": (probe([*ohne, schritt]), "nicht vor pytest"),
        "anderer Pin": (probe([*schritte[:index], {**schritt, "run": schritt["run"].replace(
            "@reneturcios/reprocheck@", "@reneturcios/reprocheck@9")}, *schritte[index + 1:]]), "Version anders"),
        "eigene Rechner": (probe([*schritte[:index], {**schritt, "if": "true"}, *schritte[index + 1:]]),
                           "nicht nur auf GitHub"),
        "ohne Uebergabe": (text.replace('echo "KS_REPROCHECK=$programm"', 'echo "ANDERS=$programm"'),
                           "ohne echo"),
        "ohne Versionsprobe": (text.replace('--version', '--help'), "ohne --version"),
    }
    for titel, (stand, erwartet) in proben.items():
        fehler = _verstoesse_reprocheck(stand)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


def test_schlange_und_einlass():
    stand = _echter_stand()
    assert PRUEFUNG in stand
    assert _verstoesse_schlange_einlass(stand) == []


def test_gegenproben_schlange_und_einlass():
    stand = _echter_stand()
    bedingungen = yaml.safe_load(stand[MERGIFY])["queue_rules"][0]

    def schlange(**anders) -> dict[str, str]:
        return {**stand, MERGIFY: yaml.safe_dump({"queue_rules": [{**bedingungen, **anders}]})}

    proben = {
        "queue gleich merge": (
            schlange(queue_conditions=bedingungen["merge_conditions"]), "gleich merge_conditions"),
        "queue leer": (schlange(queue_conditions=[]), "queue_conditions leer"),
        "queue_rules leer": ({**stand, MERGIFY: "queue_rules: []"}, "queue_rules leer"),
        "queue mit ks-tests": (
            schlange(queue_conditions=["base = main", "-from-fork", "check-success = ks-tests"]),
            "Check eines geschuetzten Jobs"),
        "ohne -from-fork": (schlange(queue_conditions=["base = main"]), "-from-fork fehlt"),
        "injection_mode": (
            schlange(branch_protection_injection_mode="queue"), "branch_protection_injection_mode ist nicht merge"),
        "ohne Einlass": (
            _ersetzt(
                stand, PRUEFUNG,
                """scripts/testlast_erfassung.py --runner "$RUNNER_NAME" --textfile-dir "$KS_TOR_TEXTFILE_DIR" -- -X utf8 """,
                ""),
            f"{PRUEFUNG}: Job ks-tests-teil: testlast_erfassung.py fehlt"),
    }
    for titel, (probe, erwartet) in proben.items():
        fehler = _verstoesse_schlange_einlass(probe)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


# L2: die volle Reihe laeuft nur im Mergify-Pruefzweig.
KETTE = ("ks-gate", "gitleaks", "ks-zeitwerte", "ks-tests-teil", "ks-tests")


def _bausteine(ereignis: str, fork: bool) -> dict[str, bool]:
    """Werte eines Laufs: Antrag aus diesem Repo ausserhalb des Pruefzweigs, oder Fork-Antrag mit Pruefzweig-Namen."""
    return {
        "github.event_name == 'pull_request'": ereignis == "pull_request",
        "github.event_name == 'workflow_dispatch'": ereignis == "workflow_dispatch",
        "startsWith(github.head_ref, 'mergify/merge-queue/')": fork,
        "github.event.pull_request.head.repo.full_name == github.repository": not fork,
        "cancelled()": False,
        "always()": True,
    }


def _laeuft(bedingung, ereignis: str, fork: bool = False) -> bool:
    """Wahrheitstafel statt Teilstring; ein unbekannter Baustein zaehlt als 'laeuft' (rot)."""
    if bedingung is None:
        return True
    text = str(bedingung).strip()
    if text.startswith("${{") and text.endswith("}}"):
        text = text[3:-2]
    for baustein, wert in _bausteine(ereignis, fork).items():
        text = text.replace(baustein, str(wert))
    text = text.replace("&&", " and ").replace("||", " or ").replace("!", " not ").strip()
    if not re.fullmatch(r"(?:True|False|and|or|not|[()\s])+", text):
        return True
    return bool(eval(text, {"__builtins__": {}}))


def _pruefe_kette(text: str) -> list[str]:
    """Die Jobs der Kette sind da, ks-tests-teil testet, ks-tests sammelt ihn und wertet sein Ergebnis aus."""
    jobs = yaml.safe_load(text)["jobs"]
    fehler = [f"{PRUEFUNG}: Job {n} fehlt" for n in KETTE if n not in jobs]
    if "ks-tests-teil" in jobs and not any(PYTEST.search(z) for z in _befehle(jobs["ks-tests-teil"])):
        fehler.append(f"{PRUEFUNG}: Job ks-tests-teil: ruft pytest nicht auf")
    if "ks-tests" in jobs:
        if "ks-tests-teil" not in _liste(jobs["ks-tests"].get("needs")):
            fehler.append(f"{PRUEFUNG}: Job ks-tests: needs ohne ks-tests-teil")
        if "needs.ks-tests-teil.result" not in str(jobs["ks-tests"]):
            fehler.append(f"{PRUEFUNG}: Job ks-tests: wertet ks-tests-teil nicht aus")
    return fehler


def _verstoesse_pruefzweig(dateien: dict[str, str]) -> list[str]:
    fehler = _pruefe_kette(dateien[PRUEFUNG])
    for ort, _name, job, ausloeser in _geschuetzte_jobs(dateien):
        for ereignis in sorted(ausloeser & {"pull_request", "pull_request_target", "push"}):
            if _laeuft(job.get("if"), ereignis):
                fehler.append(f"{ort}: laeuft bei {ereignis} ausserhalb des Pruefzweigs")
            if ereignis != "push" and _laeuft(job.get("if"), ereignis, fork=True):
                fehler.append(f"{ort}: laeuft bei einem Fork-Antrag ({ereignis})")
    return fehler


def test_volle_reihe_nur_im_pruefzweig():
    stand = _echter_stand()
    assert PRUEFUNG in stand
    assert _verstoesse_pruefzweig(stand) == []


def test_gegenproben_rot():
    stand = _echter_stand()
    zweig = "startsWith(github.head_ref, 'mergify/merge-queue/')"
    repo = "github.event.pull_request.head.repo.full_name == github.repository"
    gate = f"if: github.event_name == 'pull_request' && {zweig} && {repo}"
    neu = "on: {%s:}\njobs:\n  neu:\n    steps:\n      - run: %s\n"

    proben = {
        "Zweig-Bedingung entfernt": (
            _ersetzt(stand, PRUEFUNG, gate, f"if: github.event_name == 'pull_request' && {repo}"),
            f"{PRUEFUNG}: Job ks-gate: laeuft bei pull_request"),
        "|| angehaengt": (
            _ersetzt(stand, PRUEFUNG, gate, f"{gate} || github.event_name == 'pull_request'"),
            f"{PRUEFUNG}: Job ks-gate: laeuft bei pull_request"),
        "neuer Workflow push": (
            {**stand, "neu.yml": neu % ("push", """'pytest "@auswahl"'""")}, "neu.yml: Job neu: laeuft bei push"),
        "neuer Workflow pull_request": (
            {**stand, "neu.yml": neu % ("pull_request", "pytest tests/")}, "neu.yml: Job neu: laeuft bei pull_request"),
    }
    jobs = yaml.safe_load(stand[PRUEFUNG])["jobs"]

    def im_job(name: str, alt: str, neu_text: str) -> dict[str, str]:
        kopf, marke, rest = stand[PRUEFUNG].partition(f"\n  {name}:\n")
        assert marke and alt in rest, f"Gegenprobe greift nicht: {name} {alt!r}"
        return {**stand, PRUEFUNG: kopf + marke + rest.replace(alt, neu_text, 1)}

    for name in KETTE:
        bedingung = jobs[name]["if"]
        ohne = bedingung.replace(f" && {repo}", "")
        assert ohne != bedingung, name
        proben[f"{name} ohne Repo-Bedingung"] = (
            im_job(name, bedingung, ohne), f"{PRUEFUNG}: Job {name}: laeuft bei einem Fork-Antrag")
        proben[f"{name} fehlt"] = (
            _ersetzt(stand, PRUEFUNG, f"\n  {name}:\n", f"\n  {name}-alt:\n"), f"Job {name} fehlt")
    proben["Testaufruf weg"] = (
        {**stand, PRUEFUNG: stand[PRUEFUNG].replace('-m pytest "${args[@]}"', '-c pass')},
        "ks-tests-teil: ruft pytest nicht auf")
    proben["needs weg"] = (
        im_job("ks-tests", "needs: ks-tests-teil", "needs: ks-zeitwerte"), "needs ohne ks-tests-teil")
    proben["Ergebnis nicht ausgewertet"] = (
        im_job("ks-tests", "needs.ks-tests-teil.result", "'success'"), "wertet ks-tests-teil nicht aus")
    for aufruf in (".venv/Scripts/pytest.exe tests/", r".venv\Scripts\pytest tests/", "pytest.exe", "py.test tests/",
                   "/usr/bin/py.test", "python -m pytest tests/"):
        proben[f"Aufruf {aufruf}"] = (
            {**stand, "neu.yml": neu % ("pull_request", aufruf)}, "neu.yml: Job neu: laeuft bei pull_request")

    kein_aufruf = neu % ("push", "pip install pytest-xdist && ls pytest.ini /tmp/pytest-basetemp-1")
    assert _verstoesse_pruefzweig({**stand, "neu.yml": kein_aufruf}) == []

    for titel, (probe, erwartet) in proben.items():
        fehler = _verstoesse_pruefzweig(probe)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


def _verstoesse_buendel(text: str) -> list[str]:
    """Ein Lauf traegt genau einen Antrag."""
    konfig = yaml.safe_load(text)
    fehler = []
    for regel in konfig.get("queue_rules") or []:
        # Fehlt batch_size, gilt 1: https://docs.mergify.com/merge-queue/batches/
        groesse = regel.get("batch_size", 1)
        if isinstance(groesse, dict):  # {min, max}
            groesse = groesse.get("max")
        if groesse != 1:
            fehler.append(f"{MERGIFY}: Regel {regel.get('name')}: batch_size ist nicht 1")
    return fehler


def test_ein_lauf_traegt_genau_einen_antrag():
    stand = _echter_stand()
    assert _verstoesse_buendel(stand[MERGIFY]) == []
    regel = yaml.safe_load(stand[MERGIFY])["queue_rules"][0]
    ohne_angabe = {k: v for k, v in regel.items() if k != "batch_size"}

    def befunde(*regeln: dict) -> list[str]:
        return _verstoesse_buendel(yaml.safe_dump({"queue_rules": list(regeln)}))

    zu_gross = "batch_size ist nicht 1"
    for titel, fehler, erwartet in (
            ("Zahl", befunde({**regel, "batch_size": 2}), zu_gross),
            ("min/max", befunde({**regel, "batch_size": {"min": 1, "max": 2}}), zu_gross),
            ("zweite Regel", befunde(regel, {**regel, "name": "zweite", "batch_size": 4}), "Regel zweite")):
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"
    assert befunde(ohne_angabe) == []
    assert befunde({**regel, "batch_size": {"min": 1, "max": 1}}) == []


# L1 (#5809): die kurze Pruefreihe laeuft am Antrag, nie im Pruefzweig und nie fuer einen Fork.
VORTEST = ".github/workflows/ks-vortest.yml"
PRUEFZWEIG = "startsWith(github.head_ref, 'mergify/merge-queue/')"
REPO_EIGEN = "github.event.pull_request.head.repo.full_name == github.repository"
# Ohne ready_for_review: der Vortest laeuft auch an Entwuerfen; ein zweiter Lauf beim Bereitsetzen braeche den ersten
# ab, und `landen` liest den Abbruch als rot.
VORTEST_TYPEN = ("opened", "synchronize", "reopened")
VORTEST_EIGEN_WENN = "if ($env:KS_RECHNER -cne 'github-hosted') {"
REIHE = "-m pre_commit run"


def _vortest_laeuft(bedingung, eigenes_repo: bool, pruefzweig: bool) -> bool | None:
    """Wie `_laeuft`, aber Herkunft und Zweigname unabhaengig; None = unbekannter Baustein."""
    if bedingung is None:
        return True
    text = str(bedingung).strip()
    if text.startswith("${{") and text.endswith("}}"):
        text = text[3:-2]
    text = text.replace(PRUEFZWEIG, str(pruefzweig)).replace(REPO_EIGEN, str(eigenes_repo))
    text = text.replace("&&", " and ").replace("||", " or ").replace("!", " not ").strip()
    if not re.fullmatch(r"(?:True|False|and|or|not|[()\s])+", text):
        return None
    return bool(eval(text, {"__builtins__": {}}))


# Jeder Schritt mit genau seiner Bedingung (None = keine erlaubt); ein fehlender Schritt ist ein Verstoss.
_GEHOSTET = "runner.environment == 'github-hosted'"
VORTEST_SCHRITTE = {
    "Checkout (voller Verlauf, Antrags-Kopf)": None,
    "Python 3.12.10": _GEHOSTET,
    "Umgebung GitHub-Rechner (venv, Pakete, PATH, Temp)": _GEHOSTET,
    "Umgebung eigener Rechner (git, Python, PATH, Temp)": "runner.environment != 'github-hosted'",
    "Projekt-Python pruefen": _GEHOSTET,
    "pre-commit-Cache GitHub-Rechner": _GEHOSTET,
    "Index herstellen": None,
    "gitleaks v8.30.1 laden und Pruefsumme pruefen": None,
    "Erzeugnisse bereitstellen": None,
    "Weiche Pruefungen ausfuehren": None,
    "Weiche Pruefungen melden": "${{ steps.weich.outcome == 'failure' }}",
    "Pruefreihe ausfuehren": None,
    "Sekunden je Pruefung": "${{ always() && steps.reihe.conclusion != 'skipped' }}",
}
VORTEST_RECHNER = """${{ fromJSON(vars.KS_RUNNER_VORTEST || vars.KS_RUNNER || '"windows-latest"') }}"""
ANTRAGS_KOPF = "${{ github.event.pull_request.head.sha }}"
BEREICH = "--from-ref origin/main --to-ref $env:KOPF_SHA"


def _vortest_schritte(job: dict) -> list[str]:
    """Kein Schritt darf still ausfallen: fremde `if`-Bedingung, fehlender Schritt oder continue-on-error."""
    schritte = job.get("steps", [])
    namen = [s.get("name") for s in schritte]
    fehler = [f"{VORTEST}: Schritt {n} fehlt" for n in VORTEST_SCHRITTE if n not in namen]
    for schritt in schritte:
        if "if" in schritt and schritt["if"] != VORTEST_SCHRITTE.get(schritt.get("name")):
            fehler.append(f"{VORTEST}: unbekannte Schritt-Bedingung an {schritt.get('name')}")
        if any(REIHE in z for z in _befehle({"steps": [schritt]})):
            continue
        # W13-C1a: ausschliesslich der Melde-Schritt darf neben weich Fehler durchlassen.
        if "continue-on-error" in schritt and schritt.get("name") != "Weiche Pruefungen melden":
            fehler.append(f"{VORTEST}: continue-on-error am Schritt {schritt.get('name')}")
    return fehler


def _vortest_reihe(job: dict) -> list[str]:
    """Die Pruefreihe: auf eigenen Rechnern durch den Einlass mit Rechte-Probe, ueberall mit Stufe manual."""
    fehler = []
    schritte = [s for s in job.get("steps", []) if any(REIHE in z for z in _befehle({"steps": [s]}))]
    if not schritte:
        return [f"{VORTEST}: Pruefreihe fehlt"]
    for schritt in schritte:
        if "if" in schritt:
            fehler.append(f"{VORTEST}: Schritt-Bedingung an der Pruefreihe")
        # W13-C1a: keine pauschale Lockerung; nur id weich ist weich, _trennung prueft die Zuordnung.
        if "continue-on-error" in schritt and schritt.get("id") != "weich":
            fehler.append(f"{VORTEST}: continue-on-error an der Pruefreihe")
        zeilen = _befehle({"steps": [schritt]})
        if any(REIHE in z and BEREICH not in z for z in zeilen):
            fehler.append(f"{VORTEST}: falscher Bereich")
        if [z for z in zeilen if z][-1] != "exit $LASTEXITCODE":
            fehler.append(f"{VORTEST}: Exit-Code der Reihe geht verloren")
        if any(REIHE in z and "--hook-stage manual" not in z for z in zeilen):
            fehler.append(f"{VORTEST}: Lauf ohne --hook-stage manual")
        if schritt.get("env", {}).get("KS_RECHNER") != "${{ runner.environment }}" or VORTEST_EIGEN_WENN not in zeilen:
            fehler.append(f"{VORTEST}: Reihe ohne Zweig fuer eigene Rechner")
            continue
        anfang = zeilen.index(VORTEST_EIGEN_WENN)
        try:
            sonst = zeilen.index("} else {", anfang)
            ende = zeilen.index("}", sonst)
        except ValueError:
            fehler.append(f"{VORTEST}: Zweig fuer eigene Rechner unvollstaendig")
            continue
        eigen = zeilen[anfang + 1:sonst]
        if not any("startkoordination.py rechteprobe" in z for z in eigen):
            fehler.append(f"{VORTEST}: Rechte-Probe fehlt")
        if not any(REIHE in z for z in eigen) or any(REIHE in z and "testlast_erfassung.py" not in z for z in eigen):
            fehler.append(f"{VORTEST}: eigene Rechner ohne testlast_erfassung.py")
        if not any(REIHE in z for z in zeilen[sonst + 1:ende]):
            fehler.append(f"{VORTEST}: GitHub-Rechner ohne Reihe")
        if any(REIHE in z for z in zeilen[:anfang] + zeilen[ende + 1:]):
            fehler.append(f"{VORTEST}: Reihe am Einlass vorbei")
    return fehler


def _vortest_rahmen(ablauf: dict, job: dict) -> list[str]:
    """Rechte, Rechner-Wahl, geprueftes Stueck (Antrags-Kopf) und kein SKIP, das Haken still auslaesst."""
    fehler = []
    if ablauf.get("permissions") != {"contents": "read"} or "permissions" in job:
        fehler.append(f"{VORTEST}: Rechte sind nicht nur contents: read")
    if job.get("runs-on") != VORTEST_RECHNER:
        fehler.append(f"{VORTEST}: andere Rechner-Wahl")
    checkouts = [s.get("with", {}) for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/checkout@")]
    if (job.get("env", {}).get("KOPF_SHA") != ANTRAGS_KOPF or len(checkouts) != 1
            or checkouts[0].get("ref") != ANTRAGS_KOPF or checkouts[0].get("fetch-depth") != 0):
        fehler.append(f"{VORTEST}: geprueft wird nicht der Antrags-Kopf mit vollem Verlauf")
    # W13-C1a: SKIP nur an den zwei Aufrufen, jeweils aus der Gegenliste; keine weiteren Ausnahmen.
    skip_falsch = "SKIP" in ablauf.get("env", {}) or "SKIP" in job.get("env", {})
    for s in job.get("steps", []):
        env = s.get("env", {})
        if "SKIP" not in env:
            continue
        erwartet = "${{ env.KS_HART }}" if s.get("id") == "weich" else "${{ env.KS_WEICH }}"
        if REIHE not in str(s.get("run", "")) or env["SKIP"] != erwartet:
            skip_falsch = True
    if skip_falsch or any(re.search(r"\bSKIP\b", z) for z in _befehle(job)):
        fehler.append(f"{VORTEST}: SKIP laesst Haken aus")
    return fehler


def _verstoesse_vortest(dateien: dict[str, str]) -> list[str]:
    if VORTEST not in dateien:
        return [f"{VORTEST}: Datei fehlt"]
    ablauf = yaml.safe_load(dateien[VORTEST])
    fehler = []
    ausloeser = ablauf.get(True, ablauf.get("on"))
    antrag = ausloeser.get("pull_request") if isinstance(ausloeser, dict) else None
    if isinstance(ausloeser, dict) and set(ausloeser) - {"pull_request"}:
        fehler.append(f"{VORTEST}: weiterer Ausloeser")
    if antrag and set(antrag) - {"branches", "types"}:
        fehler.append(f"{VORTEST}: Filter an pull_request")
    if antrag is None:
        fehler.append(f"{VORTEST}: Ausloeser pull_request fehlt")
    else:
        if _liste(antrag.get("branches")) != ["main"]:
            fehler.append(f"{VORTEST}: pull_request nicht auf main")
        fehler += [f"{VORTEST}: Typ {t} fehlt" for t in VORTEST_TYPEN if t not in _liste(antrag.get("types"))]
        fehler += [f"{VORTEST}: Typ {t} zu viel" for t in _liste(antrag.get("types")) if t not in VORTEST_TYPEN]
    job = ablauf["jobs"].get("ks-vortest")
    if job is None or job.get("name", "ks-vortest") != "ks-vortest":
        return [*fehler, f"{VORTEST}: Job ks-vortest fehlt"]
    if "continue-on-error" in job:
        fehler.append(f"{VORTEST}: continue-on-error am Job")
    for eigen in (True, False):
        for zweig in (True, False):
            ist = _vortest_laeuft(job.get("if"), eigen, zweig)
            if ist is None:
                return [*fehler, f"{VORTEST}: unbekannter Baustein in if"]
            if ist != (eigen and not zweig):
                lage = f"{'eigenes Repo' if eigen else 'Fork'}, {'Pruefzweig' if zweig else 'Antrag'}"
                fehler.append(f"{VORTEST}: falsch bei {lage}")
    if any(PYTEST.search(z) for z in _befehle(job)):
        fehler.append(f"{VORTEST}: direkter pytest-Aufruf")
    return fehler + _vortest_rahmen(ablauf, job) + _vortest_schritte(job) + _vortest_reihe(job)


def _trennung(dateien):
    fehler = []
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    haken = {h.get("alias", h["id"]) for r in config["repos"] for h in r["hooks"]}
    # E3/E6 (Hans: c/i): Zuordnung erweitert, Vollstaendigkeit und harte Schutz-Haken bleiben geprueft.
    # W13-C1b E3/E5, Hans 2026-12-29: testlisten/testliste melden, harter Rest unveraendert.
    weich_soll = {"ruff-erweitert", "bandit", "osv-scanner", "typ-tor", "vortest-schwer",
                  "vortest-fenster", "check-added-large-files", "vortest-testlisten", "vortest-testliste"}
    listen = []
    for datei, name in ((VORTEST, "ks-vortest"), (PRUEFUNG, "ks-gate")):
        ablauf = yaml.safe_load(dateien[datei])
        job = ablauf["jobs"][name]
        if "continue-on-error" in job or "SKIP" in ablauf.get("env", {}):
            fehler.append("Job oder Ablauf laesst Pruefungen aus")
        if any(re.search(r"\bSKIP\b", z) for z in _befehle(job)):
            fehler.append("SKIP im Shell-Code")
        env = job.get("env", {})
        weich = str(env.get("KS_WEICH", "")).split(",")
        hart = str(env.get("KS_HART", "")).split(",")
        listen.append((weich, hart))
        if (set(weich) != weich_soll or set(hart) != haken - weich_soll
                or len(weich) != len(set(weich)) or len(hart) != len(set(hart))):
            fehler.append("Listen nicht vollstaendig und getrennt")
        schritte = job["steps"]
        reihen = [s for s in schritte if REIHE in str(s.get("run", ""))]
        if len(reihen) != 2:
            fehler.append("nicht zwei Aufrufe")
            continue
        w, h = reihen
        if (w.get("id") != "weich" or w.get("continue-on-error") is not True or "if" in w
                or "if" in h or "continue-on-error" in h):
            fehler.append("weich vor hart ohne Bedingung")
        for schritt, skip in ((w, "KS_HART"), (h, "KS_WEICH")):
            if schritt.get("env", {}).get("SKIP") != "${{ env." + skip + " }}":
                fehler.append("SKIP nicht aus richtiger Liste")
        i = schritte.index(w)
        melde = schritte[i + 1]
        if (melde.get("name") != "Weiche Pruefungen melden"
                or melde.get("if") != "${{ steps.weich.outcome == 'failure' }}"
                or melde.get("continue-on-error") is not True
                or "scripts/vortest_zeiten.py weich --log" not in str(melde.get("run", ""))):
            fehler.append("Meldung fehlt")
        for s in schritte:
            if s not in (w, melde) and "continue-on-error" in s:
                fehler.append("fremdes continue-on-error")
            if s not in reihen and "SKIP" in s.get("env", {}):
                fehler.append("fremdes SKIP")
        if "SKIP" in env:
            fehler.append("SKIP am Job")
    if listen[0] != listen[1]:
        fehler.append("Listen nicht gleich")
    return fehler


def test_fenster_und_grossdatei_sind_weich():
    """E3/E6: beide Haken melden; die harte Reihe ueberspringt sie, nie Secret/Ruff."""
    stand = _echter_stand()
    # Anders als _trennung: kein harter Rest im Sperren-Verzeichnis fuer E3/E6.
    verzeichnis = json.loads((ROOT / "scripts/sperren_verzeichnis.json").read_text(encoding="utf-8"))
    for eintrag in verzeichnis["blockt_ohne_sperre"]:
        assert "check-added-large-files" not in eintrag["werkzeug"]
        assert "scripts/fenster_pruefung.py" not in eintrag["dateien"]
    # W13-C1b E3/E5, Hans 2026-12-29: genau zwei weitere Melde-Haken, keine harte Pruefung entfällt.
    erwartet = {"ruff-erweitert", "bandit", "osv-scanner", "typ-tor", "vortest-schwer",
                "vortest-fenster", "check-added-large-files", "vortest-testlisten", "vortest-testliste"}
    for datei, name in ((VORTEST, "ks-vortest"), (PRUEFUNG, "ks-gate")):
        job = yaml.safe_load(stand[datei])["jobs"][name]
        weich = set(job["env"]["KS_WEICH"].split(","))
        hart = set(job["env"]["KS_HART"].split(","))
        assert weich == erwartet, datei
        assert not weich & hart, datei
        assert {"vortest-secret", "vortest-gitleaks", "vortest-schrumpf", "vortest-bestand",
                "vortest-sperren", "vortest-integritaet", "vortest-kerntest", "ruff-basis"} <= hart, datei
        w, h = [s for s in job["steps"] if REIHE in str(s.get("run", ""))]
        assert w["env"]["SKIP"] == "${{ env.KS_HART }}"
        assert h["env"]["SKIP"] == "${{ env.KS_WEICH }}"
        assert w["continue-on-error"] is True
        assert "continue-on-error" not in h


def test_testlisten_funde_melden_nur(tmp_path, monkeypatch, capsys):
    """Beide Testlisten-Haken verlassen die harte Reihe und melden jeden Fund sichtbar."""
    import vortest_zeiten

    # W13-C1b E3/E5, Hans 2026-12-29: Zuordnung und echten Meldeweg gemeinsam absichern.
    stand = _echter_stand()
    ids = {"vortest-testlisten", "vortest-testliste"}
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    namen = {h["id"]: h["name"] for r in config["repos"] for h in r["hooks"] if h["id"] in ids}
    assert set(namen) == ids
    log = tmp_path / "weich.log"
    log.write_text("\n".join(
        f"{namen[hook]}....Failed\n- hook id: {hook}\n- exit code: 1"
        for hook in sorted(ids)
    ) + "\n", encoding="utf-8")
    for datei, name in ((VORTEST, "ks-vortest"), (PRUEFUNG, "ks-gate")):
        job = yaml.safe_load(stand[datei])["jobs"][name]
        weich, hart = [s for s in job["steps"] if REIHE in str(s.get("run", ""))]
        assert hart["env"]["SKIP"] == "${{ env.KS_WEICH }}", datei
        assert ids <= set(job["env"]["KS_WEICH"].split(",")), datei
        assert ids.isdisjoint(job["env"]["KS_HART"].split(",")), datei
        assert weich["env"]["SKIP"] == "${{ env.KS_HART }}", datei
        assert weich["continue-on-error"] is True, datei
        melde = job["steps"][job["steps"].index(weich) + 1]
        assert melde["name"] == "Weiche Pruefungen melden", datei
        assert "scripts/vortest_zeiten.py weich --log" in melde["run"], datei
        summary = tmp_path / f"{name}-summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
        assert vortest_zeiten.main(["weich", "--log", str(log)]) == 0, datei
        ausgabe = capsys.readouterr()
        assert ausgabe.err == "", datei
        assert ausgabe.out.splitlines() == [
            f"::warning::{namen[hook]}: haelt nicht an" for hook in sorted(ids)
        ], datei
        zusammenfassung = summary.read_text(encoding="utf-8")
        for hook in sorted(ids):
            assert f"- {namen[hook]}: haelt nicht an" in zusammenfassung, (datei, hook)


def test_ks_gate_fenster_schritt_meldet_fund_und_ausfall():
    """E3: echten Shell-Schritt fahren, nur den Python-Prozess an der Grenze ersetzen."""
    job = yaml.safe_load(_echter_stand()[PRUEFUNG])["jobs"]["ks-gate"]
    schritt, = [s for s in job["steps"]
                if s.get("name") == "Fenster-Pruefung (scripts/fenster_pruefung.py)"]
    assert "continue-on-error" not in schritt
    assert "if" not in schritt
    # H6/V1: Workflow ist PowerShell, kein main(); 30 s nur als Haengerschutz je Shell-Start.
    shell = shutil.which("pwsh") or shutil.which("powershell")
    assert shell, "PowerShell fuer den echten Workflow-Schritt erforderlich"
    for code in (0, 1, 3, 2, 4, 17, 255):
        treiber = (
            f"function Invoke-FensterProbe {{ $global:LASTEXITCODE = {code} }}\n"
            "$env:KS_PY = 'Invoke-FensterProbe'\n" + schritt["run"]
        )
        lauf = subprocess.run(
            [shell, "-NoProfile", "-NonInteractive", "-Command", treiber],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30,
        )
        assert lauf.returncode == (0 if code in (1, 3) else code), (code, lauf.stdout, lauf.stderr)
        meldung = lauf.stdout.lower()
        if code in (1, 3):
            assert "::warning::" in meldung and "haelt nicht an" in meldung, (code, meldung)
            assert ("funde" if code == 1 else "nicht pruefbar") in meldung
        else:
            assert "::warning::" not in meldung, (code, meldung)


def test_hart_und_weich_getrennt():
    assert _trennung(_echter_stand()) == []


def test_gegenproben_hart_und_weich():
    stand = _echter_stand()
    assert _trennung(stand) == []
    for datei, name in ((VORTEST, "ks-vortest"), (PRUEFUNG, "ks-gate")):
        # YAML-Objekte veraendern statt fragiler Teilstrings; jede Mutation muss anschlagen.
        for art in ("vertauscht", "luecke", "doppelt", "hart-weich", "meldebedingung", "hart-if", "skip", "weich-nach-hart", "job-weich", "skip-ablauf"):
            ablauf = yaml.safe_load(stand[datei])
            job = ablauf["jobs"][name]
            w, h = [s for s in job["steps"] if REIHE in str(s.get("run", ""))]
            if art == "vertauscht":
                job["env"]["KS_WEICH"], job["env"]["KS_HART"] = job["env"]["KS_HART"], job["env"]["KS_WEICH"]
            elif art == "luecke":
                job["env"]["KS_HART"] = job["env"]["KS_HART"].replace("vortest-bestand,", "")
            elif art == "doppelt":
                job["env"]["KS_HART"] += ",bandit"
            elif art == "hart-weich":
                h["continue-on-error"] = True
            elif art == "meldebedingung":
                job["steps"][job["steps"].index(w) + 1]["if"] = "false"
            elif art == "hart-if":
                h["if"] = "false"
            elif art == "weich-nach-hart":
                i, j = job["steps"].index(w), job["steps"].index(h)
                job["steps"][i], job["steps"][j] = h, w
            elif art == "job-weich":
                job["continue-on-error"] = True
            elif art == "skip-ablauf":
                ablauf["env"] = {"SKIP": "vortest-secret"}
            else:
                h["env"]["SKIP"] = "vortest-secret"
            assert _trennung({**stand, datei: yaml.safe_dump(ablauf)}), (datei, art)


def test_vortest_am_antrag():
    assert _verstoesse_vortest(_echter_stand()) == []


def test_gegenproben_vortest():
    stand = _echter_stand()
    assert _verstoesse_vortest(stand) == []

    def neu(alt: str, ersatz: str) -> dict[str, str]:
        return _ersetzt(stand, VORTEST, alt, ersatz)

    bedingung = yaml.safe_load(stand[VORTEST])["jobs"]["ks-vortest"]["if"]
    eigen_lauf = "-- -X utf8 -m pre_commit run --hook-stage manual"
    hosted_lauf = "$env:KS_PY -X utf8 -m pre_commit run --hook-stage manual"
    proben = {
        "Datei fehlt": ({k: v for k, v in stand.items() if k != VORTEST}, "Datei fehlt"),
        "Job umbenannt": (neu("\n  ks-vortest:\n", "\n  ks-vortest-alt:\n"), "Job ks-vortest fehlt"),
        "Check-Name anders": (neu("    name: ks-vortest\n", "    name: vortest\n"), "Job ks-vortest fehlt"),
        "Ausloeser push": (neu("  pull_request:\n", "  push:\n"), "Ausloeser pull_request fehlt"),
        "anderer Zielzweig": (neu("branches: [main]", "branches: [dev]"), "nicht auf main"),
        "ready_for_review wieder drin": (
            neu("reopened]", "reopened, ready_for_review]"), "Typ ready_for_review zu viel"),
        "ohne if": (neu(f"    if: {bedingung}\n", ""), "falsch bei Fork, Antrag"),
        "ohne Repo-Bedingung": (neu(f"{REPO_EIGEN} && ", ""), "falsch bei Fork, Antrag"),
        "ohne Pruefzweig-Bedingung": (neu(f" && !{PRUEFZWEIG}", ""), "falsch bei eigenes Repo, Pruefzweig"),
        "oder statt und": (neu(f"{REPO_EIGEN} && ", f"{REPO_EIGEN} || "), "falsch bei Fork, Antrag"),
        "Schalter KS_VORTEST": (
            neu(f" && !{PRUEFZWEIG}", f" && !{PRUEFZWEIG} && vars.KS_VORTEST == 'an'"), "unbekannter Baustein"),
        "eigen ohne manual": (neu(eigen_lauf, eigen_lauf.replace(" --hook-stage manual", "")), "ohne --hook-stage"),
        "gehostet ohne manual": (
            neu(hosted_lauf, hosted_lauf.replace(" --hook-stage manual", "")), "ohne --hook-stage"),
        "direkter pytest": (
            neu(hosted_lauf, "$env:KS_PY -m pytest tests/\n            & " + hosted_lauf), "direkter pytest-Aufruf"),
        "ohne testlast_erfassung": (neu("scripts/testlast_erfassung.py", "scripts/anderes.py"),
                                    "ohne testlast_erfassung.py"),
        "ohne Rechte-Probe": (neu("startkoordination.py rechteprobe", "startkoordination.py x"), "Rechte-Probe fehlt"),
        "ohne KS_RECHNER": (neu("KS_RECHNER: ${{ runner.environment }}", "KS_ANDERS: x"),
                            "ohne Zweig fuer eigene Rechner"),
        "Schritt-Bedingung an der Reihe": (
            neu("        id: reihe\n", "        id: reihe\n        if: false\n"), "Schritt-Bedingung an der Pruefreihe"),
        "continue-on-error an der Reihe": (
            neu("        id: reihe\n", "        id: reihe\n        continue-on-error: true\n"),
            "continue-on-error an der Pruefreihe"),
        "continue-on-error am Job": (
            neu("    name: ks-vortest\n", "    name: ks-vortest\n    continue-on-error: true\n"),
            "continue-on-error am Job"),
    }
    for typ in VORTEST_TYPEN:
        typen = [t for t in VORTEST_TYPEN if t != typ]
        proben[f"Typ {typ} weg"] = (
            neu(f"types: [{', '.join(VORTEST_TYPEN)}]", f"types: [{', '.join(typen)}]"), f"Typ {typ} fehlt")

    for titel, schritt, zusatz, erwartet in (
            ("Bedingung an einem anderen Schritt", "Index herstellen", "if: false", "unbekannte Schritt-Bedingung"),
            ("Zeitsumme abgeschaltet", "Sekunden je Pruefung", None, "unbekannte Schritt-Bedingung"),
            ("continue-on-error an anderem Schritt", "Erzeugnisse bereitstellen", "continue-on-error: true",
             "continue-on-error am Schritt")):
        anker = f"      - name: {schritt}\n"
        if zusatz is None:
            probe = neu("always() && steps.reihe.conclusion != 'skipped'", "false")
        else:
            probe = neu(anker, f"{anker}        {zusatz}\n")
        proben[titel] = (probe, erwartet)

    fremd = "if: runner.environment != 'github-hosted'"
    proben["Bedingung am falschen Schritt"] = (
        neu("      - name: Erzeugnisse bereitstellen\n", f"      - name: Erzeugnisse bereitstellen\n        {fremd}\n"),
        "Schritt-Bedingung an Erzeugnisse bereitstellen")
    proben["Zeitsumme mit Rechner-Bedingung"] = (
        neu("if: ${{ always() && steps.reihe.conclusion != 'skipped' }}", fremd),
        "Schritt-Bedingung an Sekunden je Pruefung")
    kopf = "${{ github.event.pull_request.head.sha }}"
    proben.update({
        "Schritt fehlt": (neu("      - name: Index herstellen\n", "      - name: Index\n"),
                          "Schritt Index herstellen fehlt"),
        "leerer Bereich": (
            {**stand, VORTEST: stand[VORTEST].replace("--to-ref $env:KOPF_SHA", "--to-ref origin/main")},
            "falscher Bereich"),
        "Kopf ist die Basis": (neu(f"KOPF_SHA: {kopf}", "KOPF_SHA: ${{ github.event.pull_request.base.sha }}"),
                               "nicht der Antrags-Kopf"),
        "Checkout ohne Antrags-Kopf": (neu(f"ref: {kopf}", "ref: main"), "nicht der Antrags-Kopf"),
        "Reihe ohne Exit-Code": (
            neu("          }\n          exit $LASTEXITCODE\n\n      - name: Sekunden", "          }\n\n      - name: Sekunden"),
            "Exit-Code der Reihe"),
        "Haken uebersprungen": (neu("SKIP: ${{ env.KS_WEICH }}", "SKIP: vortest-gitleaks"), "SKIP"),
        "zweiter Ausloeser": (neu("on:\n  pull_request:", "on:\n  pull_request_target:\n  pull_request:"),
                              "weiterer Ausloeser"),
        "Pfad-Filter": (neu("    branches: [main]\n", "    branches: [main]\n    paths-ignore: ['**.md']\n"),
                        "Filter an pull_request"),
        "Schreibrechte": (neu("  contents: read\n", "  contents: write\n"), "Rechte"),
        "feste eigene Rechner": (neu("""'"windows-latest"') }}""", """'["eigener-rechner"]') }}"""), "Rechner-Wahl"),
    })

    for titel, (probe, erwartet) in proben.items():
        fehler = _verstoesse_vortest(probe)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


# L2 (#5809): eingereiht wird nur mit gruenem Vortest; der Notweg ist sonst so streng wie die Regel default.
SPERRE = "check-success = ks-vortest"
# Aenderungen an den Pruefungen brauchen das Label `ks-pruefweg`, in beiden Regeln gleich.
PRUEFWEG_DATEIEN = [
    r"-files ~= ^(\.github/(workflows|actions)/|\.mergify\.yml$|scripts/welle_merge\.py$)",
    r"-files ~= ^(\.pre-commit-config\.yaml|(.*/)?(\.?ruff|pyproject)\.toml|scripts/(ks_gate|schrumpf_pruefung|"
    r"verschiebung_erkennen|sperren_abgleich)\.py|scripts/hooks/(checks/(__init__|secret|kern_budget)\.py|deny_policy\.json))$",
    r"-files ~= ^\.gitleaks(ignore|\.toml)$",
    r"-files ~= ^((tests/(.*/)?)?conftest\.py|(.*/)?(\.?pytest\.(ini|toml)|tox\.ini|setup\.cfg)|"
    r"requirements-ci-hosted\.txt|"
    r"scripts/(ci_teststufe|testgate|testgate_klassen|testlast_erfassung|pytest_lastriegel)\.py)$",
    r"-files ~= ^(integrity_check\.py|scripts/(vortest_hook|ci_meldung|ci_testliste_vergleich|papier_check|"
    r"docwacht_bauplan_waechter|gate_vorflug|hygiene_checks|befunde_schutz|befunde|pruef_sammlung|worker_neuerungen|"
    r"generate_deny_policy|bench_live_replay_validator)\.py|scripts/testgate_ausnahmen\.txt)$",
]
PRUEFWEG = {"or": ["label = ks-pruefweg", {"and": PRUEFWEG_DATEIEN}]}
EINORDNUNG = {"or": ["check-success = ks-einordnung", "label = weg:schlank", "label = ks-burst"]}
DEFAULT_EINREIHEN = ["base = main", "-from-fork", PRUEFWEG, SPERRE, EINORDNUNG]
NOTWEG_EINREIHEN = ["base = main", "-from-fork", PRUEFWEG, "label = ks-notweg", EINORDNUNG]


def _verstoesse_einreih(text: str) -> list[str]:
    regeln = yaml.safe_load(text).get("queue_rules") or []
    namen = [r.get("name") for r in regeln]
    if namen != ["default", "notweg"]:
        return [f"{MERGIFY}: Regeln {namen} statt default vor notweg"]
    default, notweg = regeln
    fehler = []
    if SPERRE not in default.get("queue_conditions", []):
        fehler.append(f"{MERGIFY}: default ohne {SPERRE}")
    if default.get("queue_conditions") != DEFAULT_EINREIHEN:
        fehler.append(f"{MERGIFY}: default queue_conditions sind nicht {DEFAULT_EINREIHEN}")
    if notweg.get("queue_conditions") != NOTWEG_EINREIHEN:
        fehler.append(f"{MERGIFY}: notweg queue_conditions sind nicht {NOTWEG_EINREIHEN}")
    for schluessel in sorted((default.keys() | notweg.keys()) - {"name", "queue_conditions"}):
        if default.get(schluessel) != notweg.get(schluessel):
            fehler.append(f"{MERGIFY}: notweg weicht bei {schluessel} von default ab")
    return fehler


def test_einreih_sperre_und_notweg(monkeypatch):
    """P01: beide Regeln brauchen den Block, landen wartet nicht darauf.

    Nachbar test_schlange_und_einlass prueft Job-Trennung, nicht diesen Status.
    Faengt nicht Mergify-Verhalten. Plan BAUPLAN_SYS-FIXDIENST-01_W-FIX-14.md,
    E3: „**beide** Regeln“; welle_merge bleibt unveraendert.
    """
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import welle_merge

    assert _verstoesse_einreih(_echter_stand()[MERGIFY]) == []
    # Derselbe Leser wie `landen`: ohne Label wartet es auf ks-vortest, mit ks-notweg auf keinen Check.
    assert welle_merge._queue_pflicht_checks(str(ROOT)) == ["ks-vortest"]
    assert welle_merge._queue_pflicht_checks(str(ROOT), notweg_label=True) == []


def test_gegenproben_einreih_sperre():
    """P02: Formpruefung sieht fehlenden Block und zusaetzliche Ausnahmen.

    Nachbar P01 prueft nur den richtigen Stand, nicht Blindheit des Pruefers.
    Faengt nicht von Hand gesetzte Label. Plan BAUPLAN_SYS-FIXDIENST-01_W-FIX-14.md,
    E3: „**beide** Regeln“.
    """
    text = _echter_stand()[MERGIFY]
    assert _verstoesse_einreih(text) == []
    default, notweg = yaml.safe_load(text)["queue_rules"]

    def mit(*regeln) -> str:
        return yaml.safe_dump({"queue_rules": list(regeln)})

    proben = {
        "ohne Bedingung": (
            mit({**default, "queue_conditions": [b for b in default["queue_conditions"] if b != SPERRE]}, notweg),
            "default ohne check-success = ks-vortest"),
        "ohne base = main": (
            mit({**default, "queue_conditions": DEFAULT_EINREIHEN[1:]}, notweg), "default queue_conditions sind nicht"),
        "ohne notweg": (mit(default), "statt default vor notweg"),
        "vertauschte Reihenfolge": (mit(notweg, default), "statt default vor notweg"),
        "notweg ohne Label": (
            mit(default, {**notweg, "queue_conditions": [b for b in NOTWEG_EINREIHEN if b != "label = ks-notweg"]}),
            "notweg queue_conditions"),
        "notweg ohne -from-fork": (
            mit(default, {**notweg, "queue_conditions": [b for b in NOTWEG_EINREIHEN if b != "-from-fork"]}),
            "notweg queue_conditions"),
        "Vortest auch im notweg": (
            mit(default, {**notweg, "queue_conditions": [*NOTWEG_EINREIHEN, SPERRE]}), "notweg queue_conditions"),
    }
    # P02: je Regel fehlender Einordnungs-Block, fremdes viertes Label,
    # fehlendes ks-burst und ersetztes Label; alte Gegenproben bleiben getrennt.
    for name, soll in (("default", DEFAULT_EINREIHEN), ("notweg", NOTWEG_EINREIHEN)):
        for titel, ersatz in (
                ("ohne Einordnung", []),
                ("viertes Label", [{"or": [*EINORDNUNG["or"], "label = fremd"]}]),
                ("ohne ks-burst", [{"or": EINORDNUNG["or"][:-1]}]),
                ("fremdes Label", [{"or": [*EINORDNUNG["or"][:2], "label = fremd"]}])):
            bedingungen = soll[:-1] + ersatz
            paar = ({**default, "queue_conditions": bedingungen}, notweg) if name == "default" else (
                default, {**notweg, "queue_conditions": bedingungen})
            proben[f"{name} {titel}"] = (mit(*paar), f"{name} queue_conditions")
    # Je Regel: Block ganz weg, ohne Label-Zweig und je eine Datei-Zeile weg.
    bloecke = {"ohne Block": [], "ohne Label-Zweig": [{"or": [{"and": PRUEFWEG_DATEIEN}]}]}
    for i in range(len(PRUEFWEG_DATEIEN)):
        rest = PRUEFWEG_DATEIEN[:i] + PRUEFWEG_DATEIEN[i + 1:]
        bloecke[f"ohne Datei-Zeile {i}"] = [{"or": ["label = ks-pruefweg", {"and": rest}]}]
    for titel, ersatz in bloecke.items():
        for name, soll in (("default", DEFAULT_EINREIHEN), ("notweg", NOTWEG_EINREIHEN)):
            bedingungen = soll[:2] + ersatz + soll[3:]
            paar = ({**default, "queue_conditions": bedingungen}, notweg) if name == "default" else (
                default, {**notweg, "queue_conditions": bedingungen})
            proben[f"{name} {titel}"] = (mit(*paar), f"{name} queue_conditions")
    abweichungen = {
        "merge_conditions": default["merge_conditions"][:-1],
        "batch_size": 2,
        "batch_max_failure_resolution_attempts": 1,
        "batch_max_wait_time": "1 seconds",
        "merge_method": "squash",
        "branch_protection_injection_mode": "none",
    }
    for schluessel, wert in abweichungen.items():
        proben[f"notweg {schluessel}"] = (
            mit(default, {**notweg, schluessel: wert}), f"notweg weicht bei {schluessel} ")

    for titel, (probe, erwartet) in proben.items():
        fehler = _verstoesse_einreih(probe)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


# L2 (#5809): der Speicher auf main nutzt nur, wenn Schluessel, Pfad, Python und Rechner zeichengleich sind; ein
# Speicher aus einem Antrag gilt nur fuer denselben Antrag.
SPEICHER = ".github/workflows/ks-cache-main.yml"
SPEICHER_PFADE = ("requirements-ci-hosted.txt", ".pre-commit-config.yaml", SPEICHER)


def _schritte(job: dict, aktion: str) -> list[dict]:
    return [s.get("with", {}) for s in job.get("steps", []) if str(s.get("uses", "")).startswith(aktion)]


def _verstoesse_zwischenspeicher(dateien: dict[str, str]) -> list[str]:
    if SPEICHER not in dateien:
        return [f"{SPEICHER}: Datei fehlt"]
    ablauf = yaml.safe_load(dateien[SPEICHER])
    fehler = []
    ausloeser = ablauf.get(True, ablauf.get("on"))
    push = ausloeser.get("push") if isinstance(ausloeser, dict) else None
    if push is None or _liste(push.get("branches")) != ["main"]:
        fehler.append(f"{SPEICHER}: kein Ausloeser push auf main")
    else:
        fehler += [f"{SPEICHER}: Pfad {p} fehlt" for p in SPEICHER_PFADE if p not in _liste(push.get("paths"))]
    fuellen = ablauf["jobs"]["cache-fuellen"]
    vortest = yaml.safe_load(dateien[VORTEST])["jobs"]["ks-vortest"]
    gate = yaml.safe_load(dateien[PRUEFUNG])["jobs"]["ks-gate"]
    if "if" in fuellen or fuellen.get("runs-on") != "windows-latest" or "'\"windows-latest\"'" not in vortest["runs-on"]:
        fehler.append(f"{SPEICHER}: anderer Rechner als der GitHub-Rechner des Vortests")
    for titel, job in (("Vortest", vortest), ("ks-gate", gate)):
        if _schritte(fuellen, "actions/cache@") != _schritte(job, "actions/cache@"):
            fehler.append(f"{SPEICHER}: Schluessel oder Pfad anders als {titel}")
    if not _schritte(fuellen, "actions/setup-python@") or (
            _schritte(fuellen, "actions/setup-python@") != _schritte(vortest, "actions/setup-python@")):
        fehler.append(f"{SPEICHER}: Python oder pip-Speicher anders als Vortest")
    befehle = _befehle(fuellen)
    if not any("-m pip install -r requirements-ci-hosted.txt" in z for z in befehle):
        fehler.append(f"{SPEICHER}: Pakete werden nicht installiert")
    ort = "$env:PRE_COMMIT_HOME = Join-Path $env:RUNNER_TEMP 'pre-commit'"
    if ort not in befehle or ort not in _befehle(vortest):
        fehler.append(f"{SPEICHER}: PRE_COMMIT_HOME passt nicht zum Speicher-Pfad")
    # install-hooks legt die Umgebungen aller Stufen an, auch manual.
    if not any("-m pre_commit install-hooks" in z for z in befehle):
        fehler.append(f"{SPEICHER}: Haken-Umgebungen werden nicht angelegt")
    return fehler


def test_zwischenspeicher_main_passt_zum_vortest():
    assert _verstoesse_zwischenspeicher(_echter_stand()) == []


def test_gegenproben_zwischenspeicher():
    stand = _echter_stand()
    assert _verstoesse_zwischenspeicher(stand) == []

    def neu(alt: str, ersatz: str, datei: str = SPEICHER) -> dict[str, str]:
        return _ersetzt(stand, datei, alt, ersatz)

    proben = {
        "Datei fehlt": ({k: v for k, v in stand.items() if k != SPEICHER}, "Datei fehlt"),
        "anderer Zweig": (neu("branches: [main]", "branches: [dev]"), "kein Ausloeser push auf main"),
        "anderer Schluessel": (neu("-py3.12.10-", "-py3.12-"), "anders als Vortest"),
        "anderer Pfad": (neu("path: ${{ runner.temp }}\\pre-commit", "path: ${{ runner.temp }}/pre-commit"),
                         "anders als Vortest"),
        "Schluessel in ks-gate": (neu("key: pre-commit-", "key: gate-", PRUEFUNG), "anders als ks-gate"),
        "anderes Python": (neu("python-version: '3.12.10'", "python-version: '3.12.9'"), "Python oder pip-Speicher"),
        "ohne pip-Speicher": (neu("          cache: pip\n", ""), "Python oder pip-Speicher"),
        "anderer Rechner": (neu("runs-on: windows-latest", "runs-on: ubuntu-latest"), "anderer Rechner"),
        "anderer Haken-Ort": (
            neu("$env:RUNNER_TEMP 'pre-commit'", "$env:RUNNER_TEMP 'anders'"), "PRE_COMMIT_HOME passt nicht"),
        "ohne install-hooks": (neu("pre_commit install-hooks", "pre_commit --version"), "nicht angelegt"),
        "ohne Pakete": (neu("-r requirements-ci-hosted.txt", "pre-commit==4.7.0"), "nicht installiert"),
    }
    for pfad in SPEICHER_PFADE:
        proben[f"Pfad {pfad} weg"] = (neu(f"      - {pfad}\n", ""), f"Pfad {pfad} fehlt")

    for titel, (probe, erwartet) in proben.items():
        fehler = _verstoesse_zwischenspeicher(probe)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"


# Jedes Skript, das ein Pflicht-Urteil faellt, steht in den Mustern oder hier mit Grund.
PRUEFWEG_AUSNAHMEN = {
    # Weiche Pruefung: Funde halten nicht an.
    "scripts/fenster_pruefung.py", "scripts/schwer_messung.py",
    # Melden, verteilen, vorbereiten: kein Urteil ueber den Antrag.
    "scripts/vortest_zeiten.py", "scripts/regeln_index.py", "scripts/startkoordination.py",
    # Allgemeine Hilfsmodule (Pfade, Git-Lesen, Prozess-Start, Schalter): liefern Eingaben an viele Werkzeuge.
    "bauplan_lookup.py", "utils.py", "scripts/git_lesen.py", "scripts/ks_paths.py", "scripts/lastsicht.py",
    "scripts/main_read.py", "scripts/papier_pfade.py", "scripts/pfadliste.py", "scripts/runner_namen.py",
    "scripts/set_schalter.py", "scripts/start_hilfe.py", "scripts/wurzeln.py",
    # Arbeitswerkzeuge, aus denen ein Pruefskript nur eine Hilfe holt.
    "scripts/absender_vormerkung.py", "scripts/ausfall_beleg.py", "scripts/bench_live_schema.py",
    "scripts/papier_umzug.py", "scripts/park_wiedervorlage.py", "scripts/programm_liste.py",
    "scripts/projekt_einrichten.py", "scripts/pruef_freigabe.py", "scripts/pruefer_rotation.py",
    "scripts/session_label.py", "scripts/tempo_ableitung.py", "scripts/ticket_sitzung.py",
    "scripts/worker_start.py", "scripts/worker_tafel.py", "scripts/worker_werte.py",
}
_SKRIPT = re.compile(r"(?<![\w./\\-])(?:scripts[/\\][\w/\\.-]*?\.py|integrity_check\.py)\b")
_STARTER = ("scripts/vortest_hook.py", "integrity_check.py")


def _lesen(pfad: str, anders: dict[str, str]) -> str:
    return anders[pfad] if pfad in anders else (ROOT / pfad).read_text(encoding="utf-8")


def _pruefweg_muster(anders: dict[str, str]) -> list[re.Pattern]:
    bedingungen = yaml.safe_load(_lesen(MERGIFY, anders))["queue_rules"][0]["queue_conditions"]
    block, = [b for b in bedingungen if isinstance(b, dict)
              and "label = ks-pruefweg" in b.get("or", [])]
    return [re.compile(z.split("~=", 1)[1].strip()) for z in block["or"][1]["and"]]


def _direkte_importe(pfad: str, baum: ast.AST) -> set[str]:
    """Repo-Dateien hinter allen Importen, auch in Funktionen."""
    namen = []
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen += [a.name for a in knoten.names]
        elif isinstance(knoten, ast.ImportFrom):
            modul = knoten.module or ""
            namen += [modul] if modul else []
            namen += [f"{modul}.{a.name}".lstrip(".") for a in knoten.names]
    orte = (Path(pfad).parent.as_posix(), "scripts", "scripts/hooks", ".")
    funde = set()
    for name in namen:
        teile = name.split(".")
        for ort in orte:
            # Mit dem Modul laufen die `__init__.py` der Pakete davor.
            pakete = [Path(ort, *teile[:i], "__init__.py") for i in range(1, len(teile) + 1)]
            funde |= {p.as_posix() for p in pakete if (ROOT / p).is_file()}
            datei = Path(ort, *teile).with_suffix(".py")
            if (ROOT / datei).is_file():
                funde.add(datei.as_posix())
                break
    return funde


def _gestartete(pfad: str, baum: ast.AST) -> set[str]:
    """Skripte aus Text-Konstanten (ohne Docstrings), auch Importe in eingebettetem Code."""
    docstrings = {id(k.body[0].value) for k in ast.walk(baum)
                  if isinstance(k, (ast.Module, ast.FunctionDef, ast.ClassDef)) and k.body
                  and isinstance(k.body[0], ast.Expr) and isinstance(k.body[0].value, ast.Constant)}
    funde = set()
    for knoten in ast.walk(baum):
        if not isinstance(knoten, ast.Constant) or not isinstance(knoten.value, str) or id(knoten) in docstrings:
            continue
        text = knoten.value
        funde |= {t.replace("\\", "/") for t in _SKRIPT.findall(text)}
        if re.fullmatch(r"\w+\.py", text):
            funde |= {o + text for o in ("scripts/", "") if (ROOT / (o + text)).is_file()}
        if re.search(r"\bimport \w", text):
            try:
                funde |= _direkte_importe(pfad, ast.parse(text))
            except SyntaxError:
                pass  # Meldungstext, kein Code
    return funde


def _pruefskripte(anders: dict[str, str]) -> set[str]:
    funde: set[str] = set()
    hart: set[str] = set()
    for datei in (PRUEFUNG, VORTEST):
        for name, job in yaml.safe_load(_lesen(datei, anders))["jobs"].items():
            if name in ("ks-gate", "gitleaks", "ks-vortest") or name.startswith("ks-tests"):
                funde |= {t.replace("\\", "/") for z in _befehle(job) for t in _SKRIPT.findall(z)}
                hart |= set(str(job.get("env", {}).get("KS_HART", "")).split(","))
    for repo in yaml.safe_load(_lesen(".pre-commit-config.yaml", anders))["repos"]:
        for haken in repo["hooks"]:
            if haken.get("alias", haken["id"]) in hart:
                funde |= set(_SKRIPT.findall(str(haken.get("entry", ""))))
    muster = _pruefweg_muster(anders)
    offen, fertig = set(funde), set()
    while offen:
        pfad = offen.pop()
        fertig.add(pfad)
        if not (pfad.endswith(".py") and any(m.search(pfad) for m in muster) and (ROOT / pfad).is_file()):
            continue
        baum = ast.parse(_lesen(pfad, anders))
        neu = _direkte_importe(pfad, baum) | (_gestartete(pfad, baum) if pfad in _STARTER else set())
        funde |= neu
        offen |= neu - fertig
    return funde


def _verstoesse_deckung(anders: dict[str, str], ausnahmen: set[str]) -> list[str]:
    muster = _pruefweg_muster(anders)
    offen = {f for f in _pruefskripte(anders) if not any(m.search(f) for m in muster)
             and not (f.startswith("tests/") and not f.endswith("/conftest.py"))}
    return ([f"{f}: weder im Muster noch ausgenommen" for f in sorted(offen - ausnahmen)]
            + [f"{f}: veralteter Ausnahme-Eintrag" for f in sorted(ausnahmen - offen)])


def test_pruefskripte_sind_im_pruefweg():
    assert _verstoesse_deckung({}, PRUEFWEG_AUSNAHMEN) == []
    haken, gate = _lesen("scripts/vortest_hook.py", {}), _lesen("scripts/ks_gate.py", {})
    vortest = _lesen(VORTEST, {})
    proben = {
        "neues Skript in pruefe()": (
            {"scripts/vortest_hook.py": haken + '\n\ndef _neu():\n    return _py("scripts/neuer_pruefer.py")\n'},
            "scripts/neuer_pruefer.py: weder"),
        "neuer Import im Pruefskript": (
            {"scripts/ks_gate.py": gate + "\n\ndef _neu():\n    import kontra\n"}, "scripts/kontra.py: weder"),
        "Haken von weich nach hart": (
            {VORTEST: vortest.replace("KS_HART: ruff-basis,", "KS_HART: typ-tor,ruff-basis,", 1)},
            "scripts/typ_tor.py: weder"),
    }
    for titel, (anders, erwartet) in proben.items():
        fehler = _verstoesse_deckung(anders, PRUEFWEG_AUSNAHMEN)
        assert any(erwartet in f for f in fehler), f"Gegenprobe '{titel}' ohne Befund '{erwartet}': {fehler}"
    fehler = _verstoesse_deckung({}, PRUEFWEG_AUSNAHMEN | {"scripts/gibt_es_nicht.py"})
    assert fehler == ["scripts/gibt_es_nicht.py: veralteter Ausnahme-Eintrag"]
    # Ein importiertes Paket zaehlt mit seiner `__init__.py`.
    assert "scripts/hooks/checks/__init__.py" in _pruefskripte({})
    # Von pytest gelesene Einstellungs-Dateien zaehlen in jedem Ordner.
    muster = _pruefweg_muster({})
    for ordner in ("", "tests/", "tests/unter/"):
        for name in ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg"):
            assert any(m.search(ordner + name) for m in muster), ordner + name
