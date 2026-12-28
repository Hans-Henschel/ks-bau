"""Abnahme-Beispiele Ticket 5569 (Sperren-Abgleich, Plan W11).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer): `scripts/sperren_abgleich.py`
und `scripts/sperren_verzeichnis.json` baut ein anderer Helfer danach; bis dahin
laufen alle drei Tests ROT - erwartet, mit klarer Meldung.

Zugesagter Vertrag des Skripts:
  python scripts/sperren_abgleich.py --wurzel <ordner>
vergleicht `<ordner>/scripts/sperren_verzeichnis.json` mit den Dateien aus
`git ls-files` in `<ordner>`; Exit 0 = kein Befund, 1 = Befunde (je Befund eine
Zeile auf stdout oder stderr), 2 = Eingabe kaputt.

Fixture: kleine Kopie (tmp_path_factory, einmal je Modul) mit den Eingaben
`.claude/settings.json`, `.mergify.yml`, `opencode.json`,
`scripts/hooks/deny_policy.json`, `scripts/einordnung_regeln.json`,
`scripts/hooks/*_gate_adapter.py` plus jeder Repo-Datei, die irgendwo im
Verzeichnis als Pfad-Zeichenkette vorkommt und im Repo existiert (rekursiv ueber
alle Zeichenketten der JSON, damit der Test nicht an Feldnamen haengt); darin
`git init` und `git add -A`. Kein Klon des Repos - wenige Sekunden je Test.

Testgrenzen: fängt, dass der Abgleich eine der zwei Abweichungen übersieht oder
nicht benennt; fängt jetzt auch einen fehlenden, wirkungslosen oder
folgenlosen Schritt im Pull-Request-Job (Job `ks-gate` ohne Aufruf von
`sperren_abgleich.py --wurzel`; und - am Verhalten des run-Blocks, wie im
Workflow unter Windows PowerShell auf der Kopie gestartet - einen weitergegeben
Exit-Wert, der einen Befund nicht rot macht, oder einen Schritt, der die
Entschärfung des Skripts im Arbeitsordner durchwinkt statt die Fassung aus
`origin/main` zu laufen); fängt nicht den Lauf auf dem GitHub-Rechner.

Verhaltenstest des Pull-Request-Schritts: der run-Block des Abgleich-Schritts
wird aus dem Workflow geschnitten (Einrückung entfernt, als .ps1 mit UTF-8-BOM
geschrieben) und wie dort unter Windows PowerShell auf der Kopie gestartet
(Arbeitsordner = Kopie; KS_PY, RUNNER_TEMP, GITHUB_WORKSPACE gesetzt); die
Kopie ist vorher committet und `refs/remotes/origin/main` zeigt auf diesen
Stand - so prüft der Test, dass der Schritt die Fassung aus `origin/main`
läuft und eine Entschärfung im selben Pull-Request nicht durchwinkt.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKRIPTE = REPO / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Zugesagt ist das Verhalten des Programms (Exit-Wert und Ausgabe) auf einem"
    " echten Git-Index; beides gibt es nur im eigenen Prozess.",
    zustaendig="#5569")

VERZEICHNIS_REL = "scripts/sperren_verzeichnis.json"
SKRIPT_REL = "scripts/sperren_abgleich.py"
SKRIPT = SKRIPTE / "sperren_abgleich.py"

EINGABEN = [
    ".claude/settings.json",
    ".mergify.yml",
    "opencode.json",
    "scripts/hooks/deny_policy.json",
    "scripts/einordnung_regeln.json",
]
EINGABEN += sorted(
    os.path.relpath(p, REPO).replace("\\", "/")
    for p in glob.glob(str(REPO / "scripts" / "hooks" / "*_gate_adapter.py"))
)

#: Zeitgrenze je Skript-Lauf (H6): haengt der Abgleich, endet der Test nach
#: 60 s rot mit `TimeoutExpired` statt offen. Wert wie im Auftrag.
LAUF_ZEITGRENZE_S = 60

#: Beispiel 1: so heißt das Werkzeug, das es nicht gibt (nicht vorhanden in
#: der Kopie, darum Befund).
FEHLENDES_WERKZEUG = "scripts/hooks/nicht_vorhanden_werkzeug.py"

#: Beispiel 2: so heißt der neue, nicht gelistete Wächter.
NEUER_WAECHTER = "neuer_waechter"


@pytest.fixture(scope="module")
def grund_kopie(tmp_path_factory):
    """Kleine Wegwerf-Kopie mit den Eingaben + allen im Verzeichnis genannten
    Repo-Dateien; einmal je Modul (V2: teures Aufbauen nur einmal)."""
    verzeichnis_pfad = REPO / VERZEICHNIS_REL
    if not verzeichnis_pfad.is_file():
        pytest.fail(
            "Fixture scheitert: %s fehlt im Repo - das Skript"
            " scripts/sperren_abgleich.py und sein Verzeichnis sind noch nicht"
            " gebaut (Ticket 5569, anderer Helfer baut sie danach); die Tests"
            " bleiben bis dahin rot." % VERZEICHNIS_REL
        )
    if not SKRIPT.is_file():
        pytest.fail(
            "Fixture scheitert: %s fehlt im Repo - das Skript ist noch nicht"
            " gebaut (Ticket 5569, anderer Helfer baut es danach); die Tests"
            " bleiben bis dahin rot." % SKRIPT_REL
        )
    try:
        daten = json.loads(verzeichnis_pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        pytest.fail("Fixture scheitert: %s unlesbar: %s" % (VERZEICHNIS_REL, exc))

    dateien = set(EINGABEN)
    dateien.add(VERZEICHNIS_REL)
    dateien.add(SKRIPT_REL)
    for zeichen in _zeichenketten(daten):
        pfad = zeichen.replace("\\", "/")
        if not pfad or Path(pfad).is_absolute() or ".." in Path(pfad).parts:
            continue
        if (REPO / pfad).is_file():
            dateien.add(pfad)

    basis = tmp_path_factory.mktemp("sperren_abgleich_grund")
    for rel in sorted(dateien):
        ziel = basis / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, ziel)
    _git(basis, "init", "-b", "main")
    _git(basis, "add", "-A")
    return basis


@pytest.fixture
def kopie(grund_kopie, tmp_path):
    """Eigene Kopie der Grund-Kopie je Test, damit die Tests unabhaengig sind."""
    ziel = tmp_path / "kopie"
    shutil.copytree(grund_kopie, ziel)
    return ziel


def _zeichenketten(obj):
    """Alle Zeichenketten in JSON-Daten, rekursiv (Schluessel und Werte)."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for schluessel, wert in obj.items():
            yield from _zeichenketten(schluessel)
            yield from _zeichenketten(wert)
    elif isinstance(obj, list):
        for wert in obj:
            yield from _zeichenketten(wert)


def _git(cwd, *args):
    umgebung = dict(os.environ, GIT_TERMINAL_PROMPT="0",
                    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(
        ["git", *args], cwd=str(cwd), env=umgebung, capture_output=True,
        text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=LAUF_ZEITGRENZE_S, check=True, **verborgen_kwargs())


def _lauf(kopie):
    """Startet `sperren_abgleich.py --wurzel <kopie>` als Unterprozess."""
    umgebung = dict(os.environ, PYTHONUTF8="1", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        [sys.executable, str(SKRIPT), "--wurzel", str(kopie)],
        cwd=str(kopie), env=umgebung, capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=LAUF_ZEITGRENZE_S, **verborgen_kwargs())


def _ausgabe(lauf):
    return (lauf.stdout or "") + (lauf.stderr or "")


def _zeilen(lauf):
    return [z for z in _ausgabe(lauf).splitlines() if z.strip()]


def _job_klumpen(zeilen, job_name):
    """Zeilenblock des Jobs `job_name`: von `  <job>:` bis zum nächsten Job
    auf derselben Einrückung (oder zum Datei-Ende). Keine YAML-Bibliothek."""
    start = None
    for i, zeile in enumerate(zeilen):
        if zeile.rstrip() == "  %s:" % job_name:
            start = i
            break
    assert start is not None, (
        "Workflow ohne Job %r erwartet - der Pflicht-Job ist weg" % job_name)
    for ende in range(start + 1, len(zeilen)):
        if re.match(r"^  [A-Za-z0-9_-]+:\s*$", zeilen[ende]):
            return zeilen[start:ende]
    return zeilen[start:]


def _schritte(job_zeilen):
    """Schritt-Blöcke im Job: je von `      - name:` bis zum nächsten
    `      - name:` bzw. bis zum Ende des Job-Blocks."""
    anfaenge = [i for i, z in enumerate(job_zeilen)
                if z.startswith("      - name:")]
    schritte = []
    for n, i in enumerate(anfaenge):
        ende = anfaenge[n + 1] if n + 1 < len(anfaenge) else len(job_zeilen)
        schritte.append(job_zeilen[i:ende])
    return schritte


def _befehlszeilen(schritt):
    """Zeilen des Schritts ohne Kommentarzeilen und ohne Leerzeilen."""
    return [z for z in schritt
            if z.strip() and not z.strip().startswith("#")]


def _durchsetzer_objekte(eintrag):
    """`durchsetzer` als Liste von Objekten, egal ob Objekt oder Liste."""
    d = eintrag.get("durchsetzer")
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict)]
    if isinstance(d, dict):
        return [d]
    return []


def _abgleich_schritt():
    """Der genau eine Schritt im Job `ks-gate`, der `sperren_abgleich.py` mit
    `--wurzel` aufruft (Wort-Prüfung; vom Verdrahtungs- und vom Verhaltens-
    Test gemeinsam benutzt)."""
    workflow = REPO / ".github" / "workflows" / "ks-bau-pruefung.yml"
    zeilen = workflow.read_text(encoding="utf-8").splitlines()
    job = _job_klumpen(zeilen, "ks-gate")

    schritte = _schritte(job)
    assert schritte, (
        "Job ks-gate ohne Schritte - der Abgleich wird im Pull-Request"
        " nie aufgerufen")

    passende = [s for s in schritte
                if (lambda b: "sperren_abgleich.py" in b and "--wurzel" in b)
                ("\n".join(_befehlszeilen(s)))]
    assert len(passende) == 1, (
        "Genau ein Schritt im Job ks-gate muss sperren_abgleich.py UND"
        " --wurzel nennen (der Schritt \"Ergebnis\" zaehlt nicht, wenn er das"
        " Skript nur im Hinweistext nennt); gefunden: %d" % len(passende))
    return passende[0]


def _schritt_run_text(schritt):
    """Text unter `run: |` des Schritts, Einrückung entfernt."""
    run_i = None
    for i, zeile in enumerate(schritt):
        if re.match(r"^\s+run:\s*\|\s*$", zeile):
            run_i = i
            break
    assert run_i is not None, (
        "Der Abgleich-Schritt hat keinen run-Block (`run: |`) - ohne ihn"
        " kann er nicht ausgeführt werden")
    run_einzug = len(schritt[run_i]) - len(schritt[run_i].lstrip())
    block = []
    for zeile in schritt[run_i + 1:]:
        if not zeile.strip():
            block.append("")
            continue
        if len(zeile) - len(zeile.lstrip()) <= run_einzug:
            break
        block.append(zeile)
    while block and not block[-1].strip():
        block.pop()
    assert any(z.strip() for z in block), (
        "Der run-Block des Abgleich-Schritts ist leer")
    mindzug = min(len(z) - len(z.lstrip()) for z in block if z.strip())
    return "\n".join(
        "" if not z.strip() else z[mindzug:] for z in block)


def _schritt_lauf(ps1, kopie, runner_temp):
    """Startet den run-Block des Abgleich-Schritts wie der Workflow: Windows
    PowerShell mit `. '<datei>'`, Arbeitsordner = Kopie; Umgebung wie dort
    (KS_PY, RUNNER_TEMP, GITHUB_WORKSPACE) plus PYTHONUTF8,
    GIT_TERMINAL_PROMPT."""
    umgebung = dict(os.environ)
    umgebung.update(
        KS_PY=sys.executable,
        RUNNER_TEMP=str(runner_temp),
        GITHUB_WORKSPACE=str(kopie),
        PYTHONUTF8="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "Bypass", "-Command", ". '%s'" % ps1],
        cwd=str(kopie), env=umgebung, capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=LAUF_ZEITGRENZE_S, **verborgen_kwargs())


def _beispiel_1_anwenden(kopie):
    """Wendet Beispiel 1 auf die Kopie an: ersetzt den Pfad eines Durchsetzers
    durch FEHLENDES_WERKZEUG; gibt die Kennung der Sperre zurück."""
    verzeichnis = kopie / VERZEICHNIS_REL
    daten = json.loads(verzeichnis.read_text(encoding="utf-8"))
    treffer = None
    for eintrag in daten.get("sperren", []):
        for durchsetzer in _durchsetzer_objekte(eintrag):
            datei = durchsetzer.get("datei")
            if isinstance(datei, str) and "scripts/" in datei.replace("\\", "/"):
                treffer = (eintrag, durchsetzer)
                break
        if treffer:
            break
    assert treffer is not None, (
        "Fixture-Annahme verletzt: keine Sperre mit einem Durchsetzer, dessen"
        " 'datei' unter scripts/ liegt, im Verzeichnis gefunden")
    eintrag, durchsetzer = treffer
    kennung = eintrag.get("kennung")
    durchsetzer["datei"] = FEHLENDES_WERKZEUG
    verzeichnis.write_text(json.dumps(daten, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    return kennung


# Der Pull-Request-Job `ks-gate` muss den Abgleich wirklich aufrufen (wenn der
# Abgleich im Pull-Request läuft, sagt der Satz - der Test belegt die
# Verdrahtung): genau ein Schritt ruft `sperren_abgleich.py --wurzel`, ohne
# continue-on-error und ohne if (auch andere Werte als true). Ob der Schritt
# den Exit-Wert wirklich weitergibt und rot macht, prüft der Verhaltens-Test
# unten am Verhalten des run-Blocks. Der Workflow läuft als `pull_request`,
# und Mergify verlangt `check-success = ks-gate`.
def test_pull_request_ruft_den_abgleich_im_pflicht_job_auf():
    befehle = "\n".join(_befehlszeilen(_abgleich_schritt()))
    assert not re.search(r"^\s+continue-on-error:", befehle, re.M), (
        "Der Abgleich-Schritt darf kein continue-on-error haben (auch andere"
        " Werte als true nicht) - ein roter Abgleich wuerde den Job nicht"
        " rot machen")
    assert not re.search(r"^\s+if:\s", befehle, re.M), (
        "Der Abgleich-Schritt darf keine if-Bedingung haben - sie koennte"
        " den Schritt ueberspringen (auch andere Werte als true)")

    zeilen = (REPO / ".github" / "workflows" / "ks-bau-pruefung.yml").read_text(
        encoding="utf-8").splitlines()
    assert any(zeile.rstrip() == "  pull_request:" for zeile in zeilen), (
        "Der Workflow ks-bau-pruefung.yml muss als pull_request laufen - sonst"
        " laeuft der Abgleich nicht im Pull-Request")

    mergify = (REPO / ".mergify.yml").read_text(encoding="utf-8")
    assert "check-success = ks-gate" in mergify, (
        ".mergify.yml muss `check-success = ks-gate` verlangen - sonst"
        " landet eine PR auch, wenn der Abgleich im Pull-Request rot ist")


# Beispiel 1: **Gegeben** das Verzeichnis nennt eine Sperre mit einem Werkzeug,
# das es nicht gibt, **wenn** der Abgleich im Pull-Request läuft, **dann** ist
# er rot und nennt die Zeile.
def test_beispiel_1_fehlendes_werkzeug_ist_rot_und_nennt_die_zeile(kopie):
    gegenprobe = _lauf(kopie)
    assert gegenprobe.returncode == 0, (
        "Gegenprobe ungueltig: unverändert muss der Abgleich ohne Befund"
        " sein (Exit 0); Ausgabe:\n" + _ausgabe(gegenprobe))

    kennung = _beispiel_1_anwenden(kopie)

    lauf = _lauf(kopie)
    assert lauf.returncode == 1, (
        "Abgleich muss rot sein (Exit 1), wenn eine Sperre ein Werkzeug"
        " nennt, das es nicht gibt; Exit %r, Ausgabe:\n%s"
        % (lauf.returncode, _ausgabe(lauf)))
    assert any(
        isinstance(kennung, str) and kennung in zeile.replace("\\", "/")
        and FEHLENDES_WERKZEUG in zeile.replace("\\", "/")
        for zeile in _zeilen(lauf)
    ), ("Die Befund-Zeile muss die Kennung %r UND den falschen Pfad %r"
        " nennen; Ausgabe:\n%s" % (kennung, FEHLENDES_WERKZEUG, _ausgabe(lauf)))


# Verhaltenstest des Pull-Request-Schritts: der run-Block des Abgleich-Schritts
# wird wie im Workflow ausgeführt (Windows PowerShell, `. '<datei>'`,
# Arbeitsordner = Kopie, KS_PY/RUNNER_TEMP/GITHUB_WORKSPACE gesetzt).
# **Gegeben** die Kopie ist committet und `refs/remotes/origin/main` zeigt auf
# diesen Stand, **dann** ist der Schritt unverändert grün (Exit 0), und mit
# Beispiel 1 im Arbeitsordner rot (Exit ungleich 0, Ausgabe nennt Kennung und
# falschen Pfad) - auch wenn der Pull-Request das Skript im Arbeitsordner
# durch `raise SystemExit(0)` entschärft (eine Entschärfung im selben
# Pull-Request); das belegt zugleich, dass der Schritt die Fassung aus
# `origin/main` läuft. Beide Läufe zusammen unter 15 s.
@pytest.mark.skipif(sys.platform != "win32", reason="CI-Schritt benötigt Windows PowerShell")
def test_schritt_im_pull_request_ist_rot_bei_abweichung_und_gruen_ohne(
        kopie, tmp_path):
    text = _schritt_run_text(_abgleich_schritt())
    ps1 = tmp_path / "pr_schritt.ps1"
    ps1.write_bytes(text.encode("utf-8-sig"))  # UTF-8 mit BOM
    runner_temp = tmp_path / "runner_temp"
    runner_temp.mkdir()

    # Pull-Request-Basis: Kopie committen (Name/Mail über Umgebung),
    # origin/main auf diesen Stand setzen.
    _git(kopie, "add", "-A")
    _git(kopie, "commit", "-m", "Grundstand (Ticket 5569, Verhaltenstest)")
    _git(kopie, "update-ref", "refs/remotes/origin/main", "HEAD")

    ohne = _schritt_lauf(ps1, kopie, runner_temp)
    assert ohne.returncode == 0, (
        "Ohne Abweichung muss der Schritt gruen sein (Exit 0); Exit %r,"
        " Ausgabe:\n%s" % (ohne.returncode, _ausgabe(ohne)))

    kennung = _beispiel_1_anwenden(kopie)
    (kopie / SKRIPT_REL).write_text("raise SystemExit(0)\n", encoding="utf-8")

    abweichung = _schritt_lauf(ps1, kopie, runner_temp)
    assert abweichung.returncode != 0, (
        "Mit Beispiel 1 im Arbeitsordner muss der Schritt rot sein (Exit"
        " ungleich 0) - auch wenn der Pull-Request das Skript im Arbeitsordner"
        " durch `raise SystemExit(0)` entschaerft (eine Entschaerfung im"
        " selben Pull-Request darf nicht durchwinken); Exit %r, Ausgabe:\n%s"
        % (abweichung.returncode, _ausgabe(abweichung)))
    assert any(
        isinstance(kennung, str) and kennung in zeile.replace("\\", "/")
        and FEHLENDES_WERKZEUG in zeile.replace("\\", "/")
        for zeile in _zeilen(abweichung)
    ), ("Die Ausgabe muss die Kennung %r UND den falschen Pfad %r nennen -"
        " das belegt zugleich, dass die Fassung aus origin/main laeuft;"
        " Ausgabe:\n%s"
        % (kennung, FEHLENDES_WERKZEUG, _ausgabe(abweichung)))


# Beispiel 2: **Gegeben** in `.claude/settings.json` ist ein Wächter
# eingehängt, der in keiner Liste des Verzeichnisses steht, **wenn** der
# Abgleich im Pull-Request läuft, **dann** ist er rot und nennt den Wächter.
def test_beispiel_2_nicht_gelisteter_waechter_ist_rot_und_wird_genannt(kopie):
    gegenprobe = _lauf(kopie)
    assert gegenprobe.returncode == 0, (
        "Gegenprobe ungueltig: unverändert muss der Abgleich ohne Befund"
        " sein (Exit 0); Ausgabe:\n" + _ausgabe(gegenprobe))

    settings = kopie / ".claude" / "settings.json"
    daten = json.loads(settings.read_text(encoding="utf-8"))
    hooks = daten.get("hooks", {})
    pretooluse = hooks.get("PreToolUse")
    assert isinstance(pretooluse, list) and pretooluse, (
        "Fixture-Annahme verletzt: .claude/settings.json hat keinen"
        " PreToolUse-Haken-Block nach dem Muster der vorhandenen Einträge")
    erste_gruppe = pretooluse[0]
    assert isinstance(erste_gruppe.get("hooks"), list), (
        "Fixture-Annahme verletzt: der erste PreToolUse-Eintrag hat keine"
        " hooks-Liste")
    erste_gruppe["hooks"].append({
        "type": "command",
        "command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/%s.sh"' % NEUER_WAECHTER,
        "timeout": 10,
    })
    settings.write_text(json.dumps(daten, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    waechter_datei = kopie / "scripts" / "hooks" / (NEUER_WAECHTER + ".sh")
    waechter_datei.parent.mkdir(parents=True, exist_ok=True)
    waechter_datei.write_text(
        '#!/usr/bin/env bash\n# Test-Waechter (Ticket 5569, Beispiel 2).\nexit 0\n',
        encoding="utf-8")
    _git(kopie, "add", "scripts/hooks/%s.sh" % NEUER_WAECHTER)

    lauf = _lauf(kopie)
    assert lauf.returncode == 1, (
        "Abgleich muss rot sein (Exit 1), wenn .claude/settings.json einen"
        " Wächter einhängt, der in keiner Liste des Verzeichnisses steht;"
        " Exit %r, Ausgabe:\n%s" % (lauf.returncode, _ausgabe(lauf)))
    assert any(NEUER_WAECHTER in zeile for zeile in _zeilen(lauf)), (
        "Die Befund-Zeile muss den Wächter %r nennen; Ausgabe:\n%s"
        % (NEUER_WAECHTER, _ausgabe(lauf)))

