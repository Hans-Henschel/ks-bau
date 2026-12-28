"""Feste Regel zum Landeweg (BAUPLAN_SYS-KSBAU-01 W-KSBAU-6): Schlange getrennt, Testlauf durch den Einlass.

Liest nur .github/workflows/*.yml und *.yaml sowie .mergify.yml. Das Verhalten von Mergify selbst und Einstellungen am Repo
faengt der Test nicht.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PRUEFUNG = ".github/workflows/ks-bau-pruefung.yml"
MERGIFY = ".mergify.yml"

# Immer geschuetzt, auch ohne pytest-Schritt; ks-zeitwerte ist Vorarbeit derselben Kette.
FEST_GESCHUETZT = ("ks-gate", "gitleaks", "ks-zeitwerte")
PFLICHT = ("ks-gate", "gitleaks", "ks-tests")
# Auch mit Pfad davor und als pytest.exe / py.test; nicht pytest-basetemp, pytest.ini, pytest-xdist.
PYTEST = re.compile(r"(?<![\w.-])(?:pytest|py\.test)(?:\.exe)?(?![\w.-])")
EIGEN_WENN = 'if [ "$KS_RECHNER" != "github-hosted" ]; then'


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
