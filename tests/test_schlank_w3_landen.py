"""SYS-SCHLANK-01 W3 (E3.2) - `ticket_sitzung.py landen`: Rebase-Zaehler, Testpflicht nach
Konfliktloesung, Labels, PR-Text. Beispiel 14 so weit der Fake es ehrlich zulaesst.

Aufbau: Bare-origin + Klon (Hauptordner auf main) + Ticket-Ordner (`start`), `gh` ersetzt durch
den Fake aus test_schlank_w2_landung (KS_GH_BIN), erweitert um Labels (`pr edit`, `label create`).

Was der Fake NICHT beweist (ehrlich): CI-Lauf `ks-gate` + gitleaks sichtbar im PR, Schliessen von
das Offenbleiben von Issue #42 durch "Refs #42" nach dem Merge, echte Label-Verwaltung von GitHub. Das bleibt der
ersten echten Landung vorbehalten.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from _im_prozess import Schritt, Vorlage, im_prozess, lastsicht_zustand
from test_schlank_w2_landung import FAKE_GH
from test_schlank_w3_beispiele import git, WURZEL, SKRIPT, ts_argv

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Landung ueber pr_landen mit echtem git rebase samt Konflikt und Fake-gh; Rebase-Zaehler und Konflikt-Abbruch sind nur mit echtem git pruefbar",
        zustaendig="SYS-SCHLANK-01",
    ),
]

_NEU_ERSTELLT = '"headRefName": head, "mergeable": "UNKNOWN"})'
_VOR_READY = 'elif argv[:2] == ["pr", "ready"]:'
assert _NEU_ERSTELLT in FAKE_GH and _VOR_READY in FAKE_GH

FAKE = FAKE_GH.replace(
    _NEU_ERSTELLT,
    '"headRefName": head, "mergeable": "UNKNOWN", "labels": [],'
    ' "body": body_text(), "title": argv[argv.index("--title") + 1]})',
).replace(
    _VOR_READY,
    'elif argv[:2] == ["label", "create"]:\n'
    '    s.setdefault("labels", []).append(argv[2])\n'
    'elif argv[:2] == ["issue", "view"]:\n'
    '    if s.get("issue_fehler"):\n'
    '        print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1\n'
    '    elif s.get("issue_roh") is not None:\n'
    '        print(s["issue_roh"])\n'
    '    else:\n'
    '        vorgabe = {"labels": [], "body": "## Wartet auf Hans\\n\\n", "comments": []}\n'
    '        ist = dict(vorgabe, **s.get("issues", {}).get(argv[2], {}))\n'
    '        felder = argv[argv.index("--json") + 1].split(",")\n'
    '        print(json.dumps({k: ist.get(k) for k in felder}))\n'
    'elif argv[:2] == ["pr", "list"]:\n'
    '    if s.get("pr_list_fehler"):\n'
    '        print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1\n'
    '    else:\n'
    '        kopf = argv[argv.index("--head") + 1]\n'
    '        print(json.dumps([{"number": p["number"]} for p in s["prs"]\n'
    '                          if p["headRefName"] == kopf and p["state"] == "OPEN"]))\n'
    'elif argv[:2] == ["pr", "edit"] and "--body-file" in argv:\n'
    '    if s.get("pr_edit_fehler"):\n'
    '        print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1\n'
    '    else:\n'
    '        with open(argv[argv.index("--body-file") + 1], encoding="utf-8") as fh:\n'
    '            finden(argv[2])["body"] = fh.read()\n'
    'elif argv[:2] == ["pr", "edit"]:\n'
    '    pr = finden(argv[2])\n'
    '    namen = [l["name"] for l in pr["labels"]]\n'
    '    for i, a in enumerate(argv):\n'
    '        if a == "--add-label" and argv[i + 1] not in namen:\n'
    '            namen.append(argv[i + 1])\n'
    '        if a == "--remove-label" and argv[i + 1] in namen:\n'
    '            namen.remove(argv[i + 1])\n'
    '    pr["labels"] = [{"name": n} for n in namen]\n'
    + _VOR_READY,
)


def _welt_git_bauen(wurzel):
    """Git-Teil der Welt (bare origin + Klon auf main, gepusht). Fuer alle Tests gleich:
    einmal je Test-Prozess in der Vorlage gebaut (V2), je Test kopiert (`welt`)."""
    origin = wurzel / "origin.git"
    klon = wurzel / "klon"
    leer = wurzel / "keine_hooks"
    leer.mkdir()
    git(wurzel, "init", "--bare", "-b", "main", str(origin))
    git(wurzel, "clone", str(origin), str(klon))
    git(klon, "config", "core.hooksPath", str(leer))
    git(klon, "checkout", "-b", "main")
    (klon / "a.txt").write_text("a\n", encoding="utf-8")
    # Leere Ausnahme-Liste (macht den Baum zum Listen-Baum, legt scripts/ an) + eine
    # Stamm-Testdatei: ohne sie bildet testgate_klassen.bau_auswahl eine leere
    # Testauswahl, und `landen` bricht laut ab (W-TESTGATE-KLASSEN-1). Die
    # Stamm-Datei liegt in main, nie im Ticket-Diff.
    (klon / "scripts").mkdir()
    (klon / "scripts" / "testgate_ausnahmen.txt").write_text("", encoding="utf-8")
    # W11b: `landen` ruft Befund-Schutz und Docs-Erkennung immer; fehlen sie, bricht es mit
    # Werkzeugfehler ab. Platzhalter wie `_w11b_pruefer` in test_ticket_sitzung.py (gleicher
    # Inhalt, damit dessen Neuschreiben den Baum nicht veraendert).
    (klon / "scripts" / "befunde_schutz.py").write_text("print('befunde_schutz=entfaellt')\n", encoding="utf-8")
    (klon / "scripts" / "ci_nur_docs.py").write_text("print('nur_docs=false')\n", encoding="utf-8")
    (klon / "tests").mkdir()
    (klon / "tests" / "test_welt_stamm.py").write_text("def test_ok():\n    pass\n",
                                                      encoding="utf-8")
    (klon / ".github").mkdir()
    shutil.copy(WURZEL / ".github" / "pull_request_template.md",
                klon / ".github" / "pull_request_template.md")
    git(klon, "add", ".")
    git(klon, "commit", "-m", "start")
    git(klon, "push", "origin", "main")


_INTEGRITAET_STUB = "print(' Summe: 0 WARN, 0 FAIL')\n"


def _welt_mit_integritaet_bauen(wurzel):
    _welt_git_bauen(wurzel)
    klon = wurzel / "klon"
    (klon / "integrity_check.py").write_text(_INTEGRITAET_STUB, encoding="utf-8")
    git(klon, "add", "integrity_check.py")
    git(klon, "commit", "-m", "Integritaets-Stub auf main")
    git(klon, "push", "origin", "main")


# Git-Welt-Vorlagen (SYS-TESTBAU-01 W-TESTBAU-LEICHT-1, Richtlinie V2), ohne und mit
# Integritaets-Stub auf main. Modul-Objekt statt session-Fixture, weil vier Dateien
# (diese, test_ticketweg_e2, test_ticket_sitzung_nurpruefen, test_ticket_sitzung)
# `welt` importieren: eine importierte session-Fixture liefe je Datei neu
# (Kommentar zu `welt_vorlage`, tests/conftest.py). So baut jeder Test-Prozess
# (unter xdist: jeder Worker) jede Vorlage hoechstens einmal, beim ersten Bedarf.
# Je Kopie umgebogen: origin-url und core.hooksPath in klon/.git/config (2 Zeilen;
# sonst lauter Abbruch in `Vorlage.kopie`). Die Vorlage wird danach nur gelesen.
VORLAGE_WELT = Vorlage("w3_welt", _welt_git_bauen, ["klon/.git/config"], 2)
VORLAGE_WELT_INTEGRITAET = Vorlage("w3_welt_integritaet", _welt_mit_integritaet_bauen,
                                   ["klon/.git/config"], 2)


def _welt_aufbauen(tmp_path, tmp_path_factory, mit_stub):
    """Die Welt eines Tests: Vorlage-Kopie plus Tafel, gh-Fake und Umgebung. Auch der Aufbau
    der Schritt-Welt (`SCHRITT_START`) - dieselbe Funktion, damit beide gleich sind."""
    (VORLAGE_WELT_INTEGRITAET if mit_stub else VORLAGE_WELT).kopie(tmp_path_factory, tmp_path)
    klon = tmp_path / "klon"
    tafel = tmp_path / "tafel"
    tafel.mkdir()
    (tafel / "selbstlauf.json").write_text('{"locks": {}}', encoding="utf-8")
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE, encoding="utf-8")
    return {"klon": klon, "wt": tmp_path / "worktrees", "tafel": tafel, "tmp": tmp_path,
            "fabrik": tmp_path_factory, "mit_stub": mit_stub,
            "state": tmp_path / "gh_state.json", "origin": tmp_path / "origin.git",
            "env": dict(os.environ, KS_TAFEL_ROOT=str(tafel), PYTHONIOENCODING="utf-8",
                        KS_GH_BIN=json.dumps([sys.executable, str(fake)]),
                        KS_FAKE_GH_STATE=str(tmp_path / "gh_state.json"),
                        GIT_EDITOR="true",
                        # Hermetische Welt: der Pflicht-Testlauf und die Testlisten-Probe
                        # des Werkzeugs starten `pytest` in der Spiel-Welt; dort zaehlen die
                        # auf dem Rechner installierten Fremd-Plugins nicht. Gemessen
                        # 2026-11-02: ein Kind-pytest 3,6 s mit, 1,1 s ohne Autoload
                        # (langsmith-Plugin allein ~1,7 s Import).
                        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")}


@pytest.fixture
def welt(tmp_path, tmp_path_factory, request):
    # Steht die autouse-Fixture `integritaet_im_main` im Test (diese Datei und ihre
    # Importeure ausser test_ticket_sitzung), kommt die Welt gleich mit dem Stub auf
    # main aus der Vorlage; frueher Commit + Push je Test in `integritaet_im_main`.
    mit_stub = "integritaet_im_main" in request.fixturenames
    return _welt_aufbauen(tmp_path, tmp_path_factory, mit_stub)


@pytest.fixture(autouse=True)
def integritaet_im_main(welt):
    # Nur diese Nachbar-Tests erben einen sauberen Checker aus main.
    # welt wird auch von test_ticket_sitzung importiert; dort muss der
    # explizite Fehlfall "integrity_check.py fehlt" weiter pruefbar bleiben.
    # Der Stub kommt aus der Vorlage (`welt`); hier die Probe, dass er committet auf
    # main und origin/main steht (W5 E2: ein `rev-parse` fuer beide Zweige statt zwei).
    klon = welt["klon"]
    assert (klon / "integrity_check.py").read_text(encoding="utf-8") == _INTEGRITAET_STUB
    assert git(klon, "status", "--porcelain").stdout == ""
    spitzen = git(klon, "rev-parse", "main", "origin/main").stdout.split()
    assert len(spitzen) == 2 and spitzen[0] == spitzen[1]


def _gh_naht(modul, mp):
    # Wie der Vorspann SHIM (test_schlank_w3_beispiele): `gh issue edit` (Marke `laeuft`)
    # und `gh api graphql` (Board-Abgleich, #970) fassen im Test nie das echte Repo an.
    echt = modul._gh
    mp.setattr(modul, "_gh", lambda *a: "" if a[:2] in (("issue", "edit"), ("api", "graphql"))
               else echt(*a))


def tool(w, *argumente, echt=False):
    argv = [*argumente, "--worktrees-dir", str(w["wt"])]
    if echt:
        # Huellen-Test (V1): derselbe Aufruf als eigener Prozess ueber den Vorspann SHIM.
        p = subprocess.run(ts_argv(*argv), cwd=str(w["klon"]), env=w["env"],
                           capture_output=True, text=True, encoding="utf-8", timeout=300,
                           stdin=subprocess.DEVNULL)
    else:
        # V1: im Test-Prozess ueber main([...]) mit derselben Umgebung, demselben
        # Arbeitsordner und Mitschnitt von Ausgabe und Exit-Code (tests/_im_prozess.py).
        # Der gh-Fake (Systemgrenze) laeuft dabei ebenfalls im Test-Prozess; als eigener
        # Prozess nur im Huellen-Test (`echt=True`).
        vorher = lastsicht_zustand()
        p = im_prozess(SKRIPT, argv, cwd=w["klon"], env=w["env"], vorbereiten=_gh_naht,
                       fakes={w["tmp"] / "fake_gh.py": FAKE})
        # H4: Zaehlstelle lastsicht (Kontext, Zaehler, atexit-Export) wie vorher.
        assert lastsicht_zustand() == vorher, "lastsicht-Zustand nicht zurueckgebaut"
    # Testnaht E2b: Sitzungspapier beim Start, nicht beim Landen bereitstellen.
    # So greift auch in unveraenderten in-process-L5-Tests die echte Pruefung.
    if argumente[0] == "start" and p.returncode == 0:
        ordner = w["wt"] / argumente[1]
        text = (ordner / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
        text = "\n".join(z + ("\nkeine" if z.startswith("## ") else "")
                         for z in text.splitlines()[1:]) + "\n"
        (ordner / "Uebergabe.md").write_text(text, encoding="utf-8")
        exclude = w["klon"] / ".git" / "info" / "exclude"
        with exclude.open("a", encoding="utf-8") as fh:
            fh.write("\n/Uebergabe.md\n")
    return p


def gh_state(w):
    return json.loads(w["state"].read_text(encoding="utf-8"))


def gate_setzen(w, wert):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    s["ks_gate"] = wert
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def mergify_setzen(w, modus):
    # W6 B3: am PR wird nicht mehr geprueft; eine rote Pruefung zeigt sich erst im
    # Mergify-Pruefzweig (Fake-Modus ROT: Check-Run „Dequeued — checks failed").
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    s["mergify"] = modus
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def _start_schritt(w):
    p = tool(w, "start", "42", "--kurz", "probe")
    assert p.returncode == 0, p.stderr


# W5 E2: `start 42 --kurz probe` (rund 30 git-Starts) steht am Anfang fast jedes Landetests.
# Er laeuft einmal je Test-Prozess in einer eigenen Welt (mit und ohne Stub auf main); sein
# Dateien-Delta wird je Test auf die frische Welt gelegt (`_im_prozess.Schritt`).
SCHRITT_START = {mit_stub: Schritt("w3_start_" + ("stub" if mit_stub else "ohne"),
                                   lambda wz, fabrik, m=mit_stub: _welt_aufbauen(wz, fabrik, m),
                                   _start_schritt, ["klon/.git", "origin.git"])
                 for mit_stub in (True, False)}


def ticket(w, datei="b.txt", inhalt="b\n", nr="42", echt=False):
    # Der gemeinsame Anfang kommt aus `SCHRITT_START`, solange die Welt unberuehrt ist (kein
    # Ticket-Ordner, kein gh-Stand, Git-Zustand wie in der Vorlage - z. B. noch kein Commit
    # auf main) und Nummer 42 gilt; sonst (oder mit `echt=True`) laeuft `start` wirklich.
    if (nr == "42" and not echt and not w["wt"].exists() and not w["state"].exists()
            and SCHRITT_START[w["mit_stub"]].anwenden(w["fabrik"], w["tmp"])):
        pass
    else:
        p = tool(w, "start", nr, "--kurz", "probe")
        assert p.returncode == 0, p.stderr
    ordner = w["wt"] / nr
    (ordner / datei).write_text(inhalt, encoding="utf-8")
    git(ordner, "add", datei)
    git(ordner, "commit", "-m", "Ticket-Arbeit", "-m",
        "Verhaltensgleich: Test-Attrappe ohne Verhaltensänderung")
    return ordner


def origin_main_aendern(w, datei, inhalt):
    git(w["klon"], "fetch", "origin")
    (w["klon"] / datei).write_text(inhalt, encoding="utf-8")
    git(w["klon"], "add", datei)
    git(w["klon"], "commit", "-m", "main bewegt " + datei)
    git(w["klon"], "push", "origin", "main")


def labels(w, nr=1):
    pr = next(p for p in gh_state(w)["prs"] if p["number"] == nr)
    return sorted(l["name"] for l in pr["labels"])


def eigene_labels(w, nr=1):
    # W6 B3: ein Austritt in der Warteschlange hinterlaesst Mergifys eigenes Label
    # `dequeued` (Fake-Modus ROT wie M0); hier zaehlen nur die Labels des Werkzeugs.
    return [l for l in labels(w, nr) if l != "dequeued"]


def test_14_landen_ein_pr_mit_vorlage_refs_und_gelandet(welt):
    w = welt
    ordner = ticket(w, echt=True)         # dieser Test faehrt den Start wirklich (kein Delta aus der Vorlage)
    # Huellen-Test (V1): diese eine Landung faehrt `ticket_sitzung.py` als eigenen Prozess
    # (Exit-Code und Ausgabe ueber die echte Prozessgrenze); alle anderen im Test-Prozess.
    p = tool(w, "landen", "42", echt=True)
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert len(s["prs"]) == 1 and s["merges"] == [1]            # ein PR, gemerged
    # W6 E5 Beispiel 1 (Ticket-Weg): eingereiht statt `gh pr merge`.
    assert not [c for c in s["calls"] if c[:2] == ["pr", "merge"]]
    assert [c[:3] for c in s["calls"] if c[:2] == ["pr", "comment"]] == [["pr", "comment", "1"]]
    assert "LANDED" in p.stdout and "is-ancestor" in p.stdout
    pr = s["prs"][0]
    assert pr["body"].startswith("Refs #42\n") and "Closes" not in pr["body"]
    for abschnitt in ("## Was und warum", "## Abweichungen vom Plan", "## Werkzeug-Funde",
                      "## Offen bei Hans"):
        assert abschnitt in pr["body"], abschnitt
    assert "- Ticket-Arbeit" in pr["body"]
    # Beispiel 2 (W-TS-9 T1): Scope, Modelle je Rolle und Kontext-Füllstand kommen im PR an.
    for abschnitt in ("## ⚠ SCOPE-ÄNDERUNG", "## Modelle je Rolle", "## Kontext-Füllstand"):
        assert abschnitt in pr["body"], abschnitt
    for wert in ("- rein:", "- verworfen:", "- geparkt:", "- Bau:", "- Kontra:", "- Treue:",
                 "- Plan-Gegencheck:", "- Audit:"):
        assert wert in pr["body"], wert
    assert labels(w) == ["rebase:0", "weg:schlank"]
    assert pr["headRefName"] == "ticket/42-probe"
    spitze = git(ordner, "rev-parse", "HEAD").stdout.strip()
    assert git(w["klon"], "merge-base", "--is-ancestor", spitze, "origin/main",
               check=False).returncode == 0
    assert git(w["klon"], "rev-parse", "main").stdout == git(w["klon"], "rev-parse", "origin/main").stdout
    # Beispiel 15 (`weg`) ist mit E7.11d nach `test_schlank_w3_weg_auszug.py` (Test-Archiv)
    # gewandert; `weg` ist aus `ticket_sitzung.py` abgehaengt.


def test_rebase_zaehler_und_label(welt):
    w = welt
    ordner = ticket(w)
    origin_main_aendern(w, "c.txt", "c\n")                       # main bewegt sich, kein Konflikt
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert git(ordner, "config", "branch.ticket/42-probe.ks-rebase").stdout.strip() == "1"
    assert labels(w) == ["rebase:1", "weg:schlank"]


def test_halt_ks_gate_rot_setzt_wartet_auf_hans_mit_grund(welt):
    w = welt
    ticket(w)
    mergify_setzen(w, "ROT")                                     # W6 B3: rot im Pruefzweig
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "rot in der Warteschlange" in p.stdout + p.stderr
    assert gh_state(w)["merges"] == []
    assert eigene_labels(w) == ["grund:landung", "rebase:0", "wartet-auf-hans", "weg:schlank"]
    mergify_setzen(w, "MERGE")                                   # Wiederholung raeumt das Halt-Label
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert eigene_labels(w) == ["rebase:0", "weg:schlank"]


def test_konflikt_abbruch_label_und_testpflicht(welt):
    w = welt
    ordner = ticket(w, datei="a.txt", inhalt="ticket\n")
    zweig = "ticket/42-probe"
    (ordner / "tests").mkdir(exist_ok=True)
    (ordner / "tests" / "test_gruen.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (ordner / "tests" / "test_rot.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    # Beide neuen Dateien ausgenommen (neue Dateien duerfen, Regel R-Datei): so ergibt der
    # Diff keine automatische Testauswahl, und nach dem Konflikt ist --tests Pflicht.
    (ordner / "scripts" / "testgate_ausnahmen.txt").write_text(
        "tests/test_gruen.py | Probe | nie\ntests/test_rot.py | Probe | nie\n", encoding="utf-8")
    git(ordner, "add", "tests", "scripts")
    git(ordner, "commit", "-m", "tests")
    mergify_setzen(w, "ROT")                                     # W6 B3: rot im Pruefzweig
    assert tool(w, "landen", "42").returncode == 2               # PR #1 existiert nun, offen
    mergify_setzen(w, "MERGE")
    origin_main_aendern(w, "a.txt", "main\n")                    # echter Konflikt auf a.txt

    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "Konflikt" in p.stderr and "landen 42" in p.stderr
    assert gh_state(w)["merges"] == []
    # Hans 2026-11-01 (Frage 6): der Konflikt setzt selbst kein wartet-auf-hans/grund:konflikt.
    # Das wartet-auf-hans vom roten Pruefzweig oben (Halt davor) bleibt stehen, sein grund:-Label
    # ist als alt weggeraeumt.
    assert eigene_labels(w) == ["rebase:1", "wartet-auf-hans", "weg:schlank"]
    assert git(ordner, "config", "branch.%s.ks-konflikt" % zweig).stdout.strip() == "1"
    p = tool(w, "landen", "42")                                  # Rebase noch offen
    assert p.returncode != 0 and "Rebase" in p.stderr

    (ordner / "a.txt").write_text("geloest\n", encoding="utf-8")  # Konflikt loesen
    git(ordner, "add", "a.txt")
    assert git(ordner, "rebase", "--continue", check=False).returncode == 0

    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Nach der Konfliktlösung läuft der Vortest am neuen Push" in p.stdout
    assert gh_state(w)["merges"] == [1] and len(gh_state(w)["prs"]) == 1
    assert eigene_labels(w) == ["rebase:1", "weg:schlank"]
    assert git(ordner, "config", "branch.%s.ks-konflikt" % zweig, check=False).stdout.strip() == ""
    assert git(w["klon"], "show", "origin/main:a.txt").stdout == "geloest\n"


def test_e6_konflikt_in_der_warteschlange_setzt_halt_labels(welt):
    # W6 E6 / Beispiel 2 (Ticket-Weg): Mergify nimmt den PR wegen Konflikt aus
    # der Warteschlange -> BLOCKED „rebase noetig … main unberuehrt", main
    # unveraendert, Labels nur rebase + weg (Hans 2026-11-01, Frage 6: wartet-auf-hans
    # und grund:konflikt setzt die Sitzung selbst am echten Halt 5).
    w = welt
    ticket(w)
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    s["mergify"] = "KONFLIKT"
    w["state"].write_text(json.dumps(s), encoding="utf-8")
    git(w["klon"], "fetch", "origin")
    vorher = git(w["klon"], "rev-parse", "origin/main").stdout
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "BLOCKED: rebase noetig: Mergify meldet Konflikt" in p.stdout
    assert "main unberuehrt" in p.stdout
    assert gh_state(w)["merges"] == []
    git(w["klon"], "fetch", "origin")
    assert git(w["klon"], "rev-parse", "origin/main").stdout == vorher
    assert labels(w) == ["dequeued", "rebase:0", "weg:schlank"]


def test_testauswahl_aus_dem_diff_nimmt_bau_auswahl(welt):
    """Auswahl = testgate_klassen.bau_auswahl: test_foo laeuft ohne Eintrag, die als
    Datei-Zeile ausgenommene test_fremd nicht."""
    w = welt
    ordner = ticket(w, datei="x.txt")
    (ordner / "tests").mkdir(exist_ok=True)
    (ordner / "scripts" / "foo.py").write_text("X = 1\n", encoding="utf-8")
    (ordner / "tests" / "test_foo.py").write_text("def test_f():\n    assert True\n", encoding="utf-8")
    (ordner / "tests" / "test_fremd.py").write_text("def test_g():\n    assert True\n", encoding="utf-8")
    (ordner / "scripts" / "testgate_ausnahmen.txt").write_text(
        "tests/test_fremd.py | fremd | nie\n", encoding="utf-8")
    git(ordner, "add", ".")
    git(ordner, "commit", "-m", "foo")
    sys.path.insert(0, str(WURZEL / "scripts"))
    import ticket_sitzung
    assert ticket_sitzung._betroffene_tests(ordner) == ["tests/test_foo.py"]


def test_tests_ersetzen_die_automatische_auswahl_nicht(welt):
    w = welt
    ordner = ticket(w, datei="a.txt", inhalt="ticket\n")
    (ordner / "tests").mkdir(exist_ok=True)
    (ordner / "scripts" / "foo.py").write_text("X = 1\n", encoding="utf-8")
    (ordner / "tests" / "test_foo.py").write_text("def test_f():\n    assert False\n", encoding="utf-8")
    (ordner / "tests" / "test_fremd.py").write_text("def test_g():\n    assert True\n", encoding="utf-8")
    (ordner / "scripts" / "testgate_ausnahmen.txt").write_text(
        "tests/test_fremd.py | fremd | nie\n", encoding="utf-8")
    git(ordner, "add", ".")
    git(ordner, "commit", "-m", "foo")
    origin_main_aendern(w, "a.txt", "main\n")
    assert tool(w, "landen", "42").returncode == 2               # Konflikt
    (ordner / "a.txt").write_text("geloest\n", encoding="utf-8")
    git(ordner, "add", "a.txt")
    assert git(ordner, "rebase", "--continue", check=False).returncode == 0
    p = tool(w, "landen", "42", "--tests", "tests/test_fremd.py")  # sachfremd gruen darf nicht reichen
    assert p.returncode == 0, p.stdout + p.stderr
    assert "--tests seit GL-5c ohne Wirkung: Vortest läuft am PR" in p.stdout
    assert "Pflicht-Testlauf:" not in p.stdout
    assert gh_state(w)["merges"] == [1]


def test_nachzug_offen_hat_eigenen_exit(welt, monkeypatch):
    w = welt
    ticket(w)
    sys.path.insert(0, str(WURZEL / "scripts"))
    import ticket_sitzung
    import welle_merge as wm

    class Res:
        status = "NACHZUG_OFFEN"
        message = "PR #1 gelandet, Hauptordner-main nachziehen"
        pr = "1"

    monkeypatch.chdir(w["klon"])
    for k, v in w["env"].items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: Res())
    monkeypatch.setattr(ticket_sitzung, "_pr_lesen", lambda *a, **k: None)
    rc = ticket_sitzung.main(["landen", "42", "--worktrees-dir", str(w["wt"])])
    assert rc == ticket_sitzung.EXIT_NACHZUG_OFFEN == 4
