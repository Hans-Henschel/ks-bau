"""SYS-SCHLANK-01 W2 Teil A — Landen per Pull-Request (E2.1/E2.2/E2.4).

Aufbau (kein Netz, kein echtes GitHub). Seit SYS-TESTBAU-01 W3 E3 wird die
Git-Welt einmal je Test-Prozess als Vorlage gebaut (session-Fixture
`welt_vorlage`, tests/conftest.py; unter xdist je Worker) und je Test als
Ordner-Kopie bereitgestellt (`WeltVorlage.kopie`, Weg aus E4a):
  origin.git  (bare)  <- push/fetch wie GitHub
  haupt/      Hauptordner-Klon auf main, origin gesetzt
  set-*/      Set-Arbeitsordner als `git worktree` des Hauptordners (wie die echten Sets)
  fake_gh.py  ersetzt `gh` ueber KS_GH_BIN; `pr merge --merge` fuehrt im bare
              origin einen echten Merge-Commit (merge-tree + commit-tree, zwei Eltern)
              aus, Konflikt -> Exit 1 wie GitHub. Seit W6 E5b landet das Werkzeug
              ueber `pr comment … "@mergifyio queue"`: die Mergify-Attrappe im Fake
              antwortet sofort (landen, Konflikt, rote Pruefung, Schweigen,
              Ablehnung; Zeichen-Formen aus E5.0); `pr merge` bleibt nur fuer
              das Zusammenfuehren ohne Warteschlange (Rueckweg, Beispiel 9).

Was der Fake NICHT beweist (ehrlich): echte GitHub-API-Antworten und -Texte,
Branch-Schutz und Pflicht-Pruefung `ks-gate`, asynchron berechnetes
`mergeable`, GitHubs Merge-Algorithmus und `merge=union` (Beispiel 29; seit #2304 zurueckgebaut),
Netz-Ausfaelle/Zeitgrenzen, `delete_branch_on_merge`. Das bleibt der ersten
echten Landung vorbehalten (Bauplan B2 Pruefweg).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import welle_merge  # noqa: E402
from _im_prozess import KIND_ZEITGRENZE_S, _kinder_begrenzen  # noqa: E402
from _ort_hilfe import EIGEN_LABEL  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Landung per Pull-Request in einer echten Git-Welt mit Fake-gh im Test-Prozess (Python-Fake statt Kindprozess); Git bleibt echt, ersetzt sind nur gh und der Hauptordner (testbau.md V4)",
    zustaendig="SYS-SCHLANK-01",
)


FAKE_GH = r'''
import json, os, subprocess, sys
STATE = os.environ["KS_FAKE_GH_STATE"]
ENV = dict(os.environ, GIT_AUTHOR_NAME="fakegh", GIT_AUTHOR_EMAIL="fakegh@local",
           GIT_COMMITTER_NAME="fakegh", GIT_COMMITTER_EMAIL="fakegh@local")

# SYS-TESTBAU-01 E5b: nie Eingabe, Zeitgrenze 120 s je Git-Aufruf (Wert/Quelle/
# Folge: GIT_ZEITGRENZE_S in tests/test_schlank_w3_beispiele.py; der Fake ruft
# nur lokale Git-Befehle). Haengt Git selbst: TimeoutExpired = Fake endet mit
# Fehler = roter Test statt Haenger (Grenze bei haengenden Enkeln: dort).
def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", env=ENV, stdin=subprocess.DEVNULL,
                          timeout=120)

def laden():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {"prs": [], "calls": [], "merges": []}

def speichern(s):
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(s, fh)

argv = sys.argv[1:]

# Wie das echte gh: `--body <text>` oder `--body-file -` (Text aus stdin; _gh in welle_merge).
# Der Aufruf wird mit dem gelesenen Text als `--body <text>` protokolliert, damit Tests den
# Text weiter vergleichen; `via_stdin` haelt fest, dass er ueber stdin kam.
if "--body-file" in argv and argv[argv.index("--body-file") + 1] == "-":
    _i = argv.index("--body-file")
    _stdin_text = sys.stdin.read()
    argv[_i:_i + 2] = ["--body", _stdin_text]
    _via_stdin = True
else:
    _via_stdin = False

def body_text():
    if "--body" in argv:
        return argv[argv.index("--body") + 1]
    raise SystemExit("gh-Attrappe: weder --body noch --body-file -")

# #5423: parallele REST-Lesungen sind reine Reads; kein konkurrierendes Rueckschreiben
# der State-Datei. Der gemeinsame Helfer formt nur die bisherigen Attrappen-Daten um.
if argv[0] == "api" and __import__("re").fullmatch(
        r"repos/[^/]+/[^/]+/issues/\d+(?:/comments\?per_page=100&page=\d+)?", argv[1]):
    sys.path.insert(0, __KS_TEST_HELPER__)  # #5423: nur Test-Helfer, kein Netz.
    from _gh_kommentar_seiten import rest_antwort
    s = laden()
    nr = argv[1].split("/issues/")[1].split("/")[0]
    if s.get("issue_fehler") or s.get("ticket_kommentare_fehler"):
        sys.exit("HTTP 502: Bad Gateway")
    if s.get("issue_roh") is not None:
        print(s["issue_roh"])
    elif "ticket_kommentare" in s and nr != os.environ.get("KS_HALTE_TAFEL_TICKET", "1894"):
        print(json.dumps(rest_antwort(argv, [s["ticket_kommentare"]], kommentar_api=True)))  # #5423: Tafel hat eigenes Journal.
    else:
        ist = dict({"body": "## Wartet auf Hans\n\n", "comments": []}, **s.get("issues", {}).get(nr, {}))
        print(json.dumps(rest_antwort(argv, ist)))
    sys.exit(0)

s = laden()
s["calls"].append(argv)
if _via_stdin:
    s.setdefault("via_stdin", []).append(argv[:2])
bare = git("remote", "get-url", "origin", cwd=os.getcwd()).stdout.strip()

def finden(sel):
    if sel.isdigit():
        return next((p for p in s["prs"] if p["number"] == int(sel)), None)
    treffer = [p for p in s["prs"] if p["headRefName"] == sel]
    offen = [p for p in treffer if p["state"] == "OPEN"]
    return (offen or treffer or [None])[-1]

# W6 E5b: Fake-Uhr (eine Sekunde je Ereignis) fuer createdAt/created_at.
def zeit():
    s["uhr"] = s.get("uhr", 0) + 1
    u = s["uhr"]
    return "2026-10-28T%02d:%02d:%02dZ" % (u // 3600, u // 60 % 60, u % 60)

def kopf_von(pr):
    return git("-C", bare, "rev-parse", "refs/heads/" + pr["headRefName"]).stdout.strip()

def lauf_setzen(pr, kopf, status, schluss, titel, zusammen=""):
    # Check-Run „Mergify Merge Queue" am Kopf, Form aus E5.0 (i)/(v).
    s["lauf_id"] = s.get("lauf_id", 0) + 1
    t = zeit()
    pr.setdefault("mergify_laeufe", []).append({
        "id": s["lauf_id"], "name": "Mergify Merge Queue", "head_sha": kopf,
        "status": status, "conclusion": schluss, "app": {"slug": "mergify"},
        "output": {"title": titel, "summary": zusammen}, "started_at": t,
        "completed_at": t if status == "completed" else None})

def label_setzen(pr, name, t=None):
    pr.setdefault("labels", [])
    if name not in [l["name"] for l in pr["labels"]]:
        pr["labels"].append({"name": name})
    pr.setdefault("events", []).append({"event": "labeled", "label": {"name": name},
                                        "created_at": t or zeit(),
                                        "actor": {"login": "mergify[bot]"}})

def mergen(pr):
    # Merge-Commit (zwei Eltern) wie GitHub/Mergify (Merge-Art `merge`, I12).
    alt = git("-C", bare, "rev-parse", "refs/heads/main").stdout.strip()
    kopf = kopf_von(pr)
    mt = git("-C", bare, "merge-tree", "--write-tree", alt, kopf)
    if mt.returncode != 0:
        return False
    baum = mt.stdout.splitlines()[0].strip()
    neu = git("-C", bare, "commit-tree", baum, "-p", alt, "-p", kopf, "-m",
              "Merge pull request #%d from %s" % (pr["number"], pr["headRefName"])).stdout.strip()
    assert git("-C", bare, "update-ref", "refs/heads/main", neu, alt).returncode == 0
    pr["state"] = "MERGED"
    pr["headRefOid"] = kopf     # wie GitHub: der Kopf eines gemergten PR bleibt, auch ohne Zweig
    s["merges"].append(pr["number"])
    return True

def mergify_einreihen(pr):
    # W6 E5b: Mergify-Attrappe, antwortet sofort auf `@mergifyio queue`.
    # Modus je Kopf-Zweig (`mergify_je_zweig`) oder Vorgabe `mergify`:
    #   MERGE (Vorgabe): landet; Konflikt -> CONFLICTING + Label dequeued, der
    #     Check-Run bleibt „Waiting for queue conditions" (I9/I10);
    #   ROT: rote Pflicht-Pruefung `mergify_rot` (Vorgabe ks-tests) im
    #     Entwurfs-PR -> Check-Run neutral „Dequeued — checks failed" + Label;
    #   KONFLIKT: wie ein Konflikt, ohne main zu bewegen (fuer Subprozess-Tests);
    #   STILL: keine Antwort; ABLEHNEN: Bot-Kommentar „Cannot use the command".
    kopf = kopf_von(pr)
    s.setdefault("queued", []).append({"number": pr["number"], "kopf": kopf})
    modus = s.get("mergify_je_zweig", {}).get(pr["headRefName"], s.get("mergify", "MERGE"))
    if modus == "STILL":
        return
    if modus == "ABLEHNEN":
        pr["comments"].append({"author": {"login": "mergify"}, "createdAt": zeit(),
                               "body": "Cannot use the command `queue`\n> The product "
                                       "Merge Queue needs to be activated"})
        return
    if modus == "KONFLIKT":
        # Konflikt erst in der Warteschlange (main bewegte sich nach dem Push).
        pr["konflikt"] = True
        lauf_setzen(pr, kopf, "in_progress", None, "Waiting for queue conditions")
        label_setzen(pr, "dequeued")
        return
    if modus == "ROT":
        name = s.get("mergify_rot", "ks-tests")
        lauf_setzen(pr, kopf, "completed", "neutral", "Dequeued — checks failed",
                    "### Left the queue · `%s` fails with this pull request\n"
                    "The merge conditions cannot be satisfied due to failing checks" % name)
        label_setzen(pr, "dequeued")
        return
    lauf_setzen(pr, kopf, "in_progress", None, "In merge queue")
    if mergen(pr):
        pr["mergify_laeufe"][-1].update(status="completed", conclusion="success",
                                        completed_at=zeit(),
                                        output={"title": "Merged via merge queue",
                                                "summary": "Merged into main"})
    else:
        pr["mergify_laeufe"][-1]["output"]["title"] = "Waiting for queue conditions"
        label_setzen(pr, "dequeued")

rc = 0
if argv[:2] == ["pr", "view"]:
    pr = finden(argv[2])
    if s.get("pr_view_fehler"):
        print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1
    elif pr is None:
        print("no pull requests found", file=sys.stderr); rc = 1
    else:
        if pr["state"] == "OPEN":
            mt = git("-C", bare, "merge-tree", "--write-tree", "refs/heads/main",
                     "refs/heads/" + pr["headRefName"])
            pr["mergeable"] = ("MERGEABLE" if mt.returncode == 0 and not pr.get("konflikt")
                               else "CONFLICTING")
        felder = argv[argv.index("--json") + 1].split(",")
        # W2 Teil B: Kopf und Pruefungen wie GitHub (beide per State steuerbar:
        # SUCCESS | FAILURE | SKIPPED | IN_PROGRESS | FEHLT).
        if pr["state"] != "MERGED":
            pr["headRefOid"] = git("-C", bare, "rev-parse",
                                   "refs/heads/" + pr["headRefName"]).stdout.strip()
        pr["statusCheckRollup"] = []
        # W3b E3b.4a: ks-tests fehlt per Vorgabe (wie heute nicht Pflicht).
        for name, key, vorgabe in (("ks-gate", "ks_gate", "SUCCESS"),
                                   ("gitleaks", "gitleaks", "SUCCESS"),
                                   ("ks-tests", "ks_tests", "FEHLT")):
            gate = s.get(key, vorgabe)
            if gate == "FEHLT":
                continue
            if gate == "IN_PROGRESS":
                pr["statusCheckRollup"].append(
                    {"__typename": "CheckRun", "name": name,
                     "status": "IN_PROGRESS", "conclusion": ""})
            else:
                pr["statusCheckRollup"].append(
                    {"__typename": "CheckRun", "name": name,
                     "status": "COMPLETED", "conclusion": gate})
        print(json.dumps({k: pr.get(k) for k in felder}))
elif argv[:2] == ["pr", "create"]:
    head = argv[argv.index("--head") + 1]
    nr = len(s["prs"]) + 1
    s["prs"].append({"number": nr, "state": "OPEN", "isDraft": "--draft" in argv,
                     "headRefName": head, "mergeable": "UNKNOWN"})
    print("https://github.com/fake/repo/pull/%d" % nr)
elif argv[:2] == ["pr", "ready"]:
    finden(argv[2])["isDraft"] = "--undo" in argv
elif argv[:2] == ["pr", "comment"]:
    pr = finden(argv[2])
    text = body_text()
    if s.get("kommentar_fehler"):
        print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1
    else:
        pr.setdefault("comments", []).append({"author": {"login": "hans"}, "body": text,
                                              "createdAt": zeit()})
        if text.strip() == "@mergifyio queue":
            mergify_einreihen(pr)
elif argv[:2] == ["pr", "merge"]:
    # Seit W6 E5b ruft das Werkzeug das nie; die Tests nutzen es als „das Set
    # fuehrt ohne Warteschlange zusammen" (Rueckweg, Beispiel 9).
    pr = finden(argv[2])
    assert "--merge" in argv, argv
    soll = (argv[argv.index("--match-head-commit") + 1]
            if "--match-head-commit" in argv else None)
    if soll is not None and soll != kopf_von(pr):
        print("Head branch was modified. Review and try the merge again.", file=sys.stderr)
        rc = 1
    elif pr["isDraft"]:
        print("Pull request #%d is still a draft" % pr["number"], file=sys.stderr)
        rc = 1
    elif not mergen(pr):
        pr["mergeable"] = "CONFLICTING"
        print("Pull request #%d is not mergeable: the merge commit cannot be cleanly created."
              % pr["number"], file=sys.stderr)
        rc = 1
elif argv[:1] == ["api"]:
    # W3b E3b.4a: lesende API-Abfragen der Warte-Schleife (per State steuerbar).
    # schutz: Liste der Pflicht-Pruefungen im Ruleset von main | "FEHLER" (Abfrage
    # scheitert) | "KEINE_REGEL" (Ruleset ohne Regel required_status_checks);
    # workflows: {datei: state}; runner: "online" | "offline" | "FEHLER".
    teile = iter(argv[1:])
    pfad = None
    for a in teile:
        if a == "-H":
            next(teile)
        elif not a.startswith("-"):
            pfad = a
            break
    if "-i" in argv:
        print('HTTP/2.0 200 OK\nEtag: "e1"\n')
    if pfad.endswith("/rules/branches/main"):
        # W6 E5a: Form wie `gh api repos/Hans-Henschel/kalter-stern/rules/branches/main`
        # (live gelesen 2026-10-28): Liste der wirksamen Regeln.
        schutz = s.get("schutz", ["gitleaks"])
        quelle = {"ruleset_source_type": "Repository",
                  "ruleset_source": "Hans-Henschel/kalter-stern", "ruleset_id": 25991558}
        regeln = [dict({"type": "non_fast_forward"}, **quelle),
                  dict({"type": "deletion"}, **quelle)]
        if schutz == "FEHLER":
            print("HTTP 403: Resource not accessible", file=sys.stderr); rc = 1
        else:
            if schutz != "KEINE_REGEL":
                regeln.insert(0, dict({"type": "required_status_checks", "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": n, "integration_id": 15368}
                                               for n in schutz]}}, **quelle))
            print(json.dumps(regeln))
    elif "/check-runs" in pfad:
        # W6 E5b: Check-Runs am Kopf (Form `commits/<sha>/check-runs`, E5.0 (i)).
        sha = pfad.split("/commits/")[1].split("/")[0]
        laeufe = [l for p in s["prs"] for l in p.get("mergify_laeufe", [])
                  if l["head_sha"] == sha]
        if s.get("checkruns") == "FEHLER":
            print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1
        else:
            print(json.dumps({"total_count": len(laeufe), "check_runs": laeufe}))
    elif "/issues/" in pfad and pfad.split("?")[0].endswith("/events"):
        # W6 E6: Ereignis-Liste (`--paginate --slurp` = Liste der Seiten).
        ev = finden(pfad.split("/issues/")[1].split("/")[0]).get("events", [])
        print(json.dumps([ev] if "--slurp" in argv else ev))
    elif "/issues/" in pfad and pfad.split("?")[0].endswith("/comments"):
        # W-HT-3: Ticket-Kommentare fuer die PR-Zeile `Offene Halte-Zeilen` (`--paginate --slurp`;
        # State `ticket_kommentare` = Liste von {id, created_at, body, html_url}, ohne Eintrag leer;
        # `ticket_kommentare_fehler` = gh scheitert).
        if s.get("ticket_kommentare_fehler"):
            print("HTTP 502: Bad Gateway", file=sys.stderr); rc = 1
        else:
            print(json.dumps([s.get("ticket_kommentare", [])]))
    elif "/actions/workflows/" in pfad:
        datei = pfad.rsplit("/", 1)[1]
        print(json.dumps({"path": ".github/workflows/" + datei,
                          "state": s.get("workflows", {}).get(datei, "active")}))
    elif pfad.endswith("/actions/runners"):
        runner = s.get("runner", "online")
        if runner == "FEHLER":
            print("HTTP 403: Must have admin rights", file=sys.stderr); rc = 1
        else:
            # E3b.4b: zweiter Runner ks-pc-gate (Label ks-gate) fuer ks-gate/gitleaks.
            print(json.dumps({"total_count": 2, "runners": [
                {"name": "ks-pc", "status": runner, "busy": False,
                 "labels": [{"name": n} for n in ("__EIGEN_LABEL__", "Windows", "X64", "ks-test")]},
                {"name": "ks-pc-gate", "status": runner, "busy": False,
                 "labels": [{"name": n} for n in ("__EIGEN_LABEL__", "Windows", "X64", "ks-gate")]}]}))
    else:
        print("fake gh: unbekannt " + " ".join(argv), file=sys.stderr); rc = 2
else:
    print("fake gh: unbekannt " + " ".join(argv), file=sys.stderr); rc = 2
speichern(s)
sys.exit(rc)
'''.replace("__EIGEN_LABEL__", EIGEN_LABEL).replace("__KS_TEST_HELPER__", repr(str(Path(__file__).resolve().parent)))


# H6 (regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md): nie Eingabe, Zeitgrenze je Git-Aufruf.
# Wert 120 s · Quelle: GIT_ZEITGRENZE_S in tests/test_schlank_w3_beispiele.py
# (gleiche lokale Git-Befehle, dort begruendet) · Folge: haengt ein Git-Aufruf,
# endet der Test mit TimeoutExpired rot statt nie.
GIT_ZEITGRENZE_S = 120


def _git(root, *args, check=True) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                       text=True, encoding="utf-8", check=False,
                       stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S)
    if check:
        assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


def _rc(root, *args) -> int:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S).returncode


class Welt:
    def __init__(self, base: Path):
        self.base = base
        self.bare = base / "origin.git"
        self.haupt = base / "haupt"
        self.state = base / "fake_gh_state.json"

    def gh_state(self) -> dict:
        if not self.state.exists():
            return {"prs": [], "calls": [], "merges": []}
        return json.loads(self.state.read_text(encoding="utf-8"))

    def set_ordner(self, wid: str, dateien: dict[str, str], von: str = "main") -> Path:
        wt = self.base / f"set-{wid}"
        _git(self.haupt, "worktree", "add", "-b", f"ticket/9005-{wid}", str(wt), von)
        for rel, inhalt in dateien.items():
            (wt / rel).write_text(inhalt, encoding="utf-8")
        _git(wt, "add", ".")
        _git(wt, "commit", "-m", f"source {wid}")
        return wt

    def marke(self, wert: str | None):
        """Legt eine alte Marke `landeweg` in selbstlauf.json ab (oder entfernt die
        Datei). Seit W-ABBAU-4C liest der Code sie nicht mehr; Tests nutzen sie
        als Beleg, dass sie wirkungslos ist und unberuehrt bleibt."""
        pfad = self.haupt / "selbstlauf.json"
        if wert is None:
            pfad.unlink(missing_ok=True)
        else:
            pfad.write_text(json.dumps({"landeweg": wert}), encoding="utf-8")


def welt_basis(tmp_path: Path, request) -> Path:
    """Welt im pytest-Wegwerf-Ort: kein Benutzerprofil erforderlich (#3127)."""
    return tmp_path


# --- Vorlage-Welt (SYS-TESTBAU-01 W3 E3, Richtlinie V2) -------------------------
# Die Git-Welt (bare origin + Hauptordner-Klon auf M0, gepusht, Testgate-Python
# registriert) ist fuer alle Tests der Familie gleich. Sie wird einmal je
# Test-Prozess gebaut (session-Fixture `welt_vorlage` in tests/conftest.py —
# dort, damit die vier Familien-Dateien EINE Fixture-Definition teilen; eine in
# jede Datei importierte session-Fixture liefe je Datei neu) und je Test als
# Ordner-Kopie bereitgestellt. Weg: Ordner-Kopie samt `.git`, 0 Git-Starts je
# Test (E4a-Praxistest, _runtime/W-TESTBAU-PERF-1_e4a_bericht.md (c):
# Median ~100 ms gegen ~255 ms fuer clone --local / init --template).
# Trennung: die Kopie zeigt mit `origin` auf IHRE kopierte bare origin; der
# Textersatz in `.git/config` ist die einzige Stelle, die das herstellt (findet
# er die Zeile nicht genau einmal, bricht er laut ab). Die Vorlage wird nach
# dem Bau nur noch gelesen (Beispiel 8, tests/test_testbau_w3_beispiele.py).
#
# Varianten: eine Familien-Datei, deren Welt auf main mehr traegt, meldet beim
# Import eine Variante an (`vorlage_variante_anmelden`); die Vorlage baut alle
# angemeldeten Varianten mit (Kopie der Basis + Aufbau-Funktion, die committet
# und pusht), damit auch deren Tests im setup nur kopieren. Angemeldet wird beim
# Sammeln, also vor dem ersten Test; eine spaeter angemeldete Variante fehlt in
# der Vorlage -> lauter Fehler in `kopie`, kein stiller Nachbau.

VORLAGE_VARIANTEN: dict[str, Callable[[Path], None]] = {}


def vorlage_variante_anmelden(name: str, aufbau: Callable[[Path], None]) -> None:
    """`aufbau(haupt)` aendert den Hauptordner-Klon einer Basis-Kopie (mit
    eigener origin) und committet/pusht selbst."""
    if name == "basis" or name in VORLAGE_VARIANTEN:
        raise ValueError(f"Vorlage-Variante {name!r} schon vergeben")
    VORLAGE_VARIANTEN[name] = aufbau


def _config_wert(pfad: Path) -> str:
    # Git schreibt Werte in .git/config mit verdoppeltem Backslash.
    return str(pfad).replace("\\", "\\\\")


def _origin_umbiegen(haupt: Path, alt: Path, neu: Path) -> None:
    config = haupt / ".git" / "config"
    text = config.read_bytes()
    alt_zeile = f"\turl = {_config_wert(alt)}\n".encode("utf-8")
    anzahl = text.count(alt_zeile)
    if anzahl != 1:
        raise AssertionError(f"origin-url der Vorlage {alt} steht {anzahl}-mal in {config} "
                             "(erwartet genau einmal) — Kopie wuerde nicht getrennt")
    config.write_bytes(text.replace(alt_zeile,
                                    f"\turl = {_config_wert(neu)}\n".encode("utf-8")))


def _welt_kopieren(quelle: Path, ziel: Path) -> None:
    """Ordner-Kopie von `origin.git` + `haupt` nach `ziel` (0 Git-Starts)."""
    shutil.copytree(quelle / "origin.git", ziel / "origin.git")
    shutil.copytree(quelle / "haupt", ziel / "haupt")
    _origin_umbiegen(ziel / "haupt", quelle / "origin.git", ziel / "origin.git")


class WeltVorlage:
    def __init__(self, ordner: Path):
        self.ordner = ordner

    def kopie(self, ziel: Path, variante: str = "basis") -> None:
        quelle = self.ordner / variante
        if not quelle.is_dir():
            raise RuntimeError(f"Vorlage-Variante {variante!r} fehlt in {self.ordner} "
                               "(nach dem Bau der Vorlage angemeldet?)")
        _welt_kopieren(quelle, ziel)


def vorlage_bauen(ordner: Path) -> WeltVorlage:
    """Baut Basis + alle angemeldeten Varianten unter `ordner` (einmal je Prozess)."""
    basis = ordner / "basis"
    bare, haupt = basis / "origin.git", basis / "haupt"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True,
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S)
    haupt.mkdir()
    _git(haupt, "init", "-b", "main")
    _git(haupt, "config", "user.name", "fixture")
    _git(haupt, "config", "user.email", "fixture@local")
    (haupt / "akte.txt").write_text("eins\nzwei\ndrei\nvier\nfuenf\n", encoding="utf-8")
    (haupt / ".gitignore").write_text(
        "_runtime/\nselbstlauf.json\n", encoding="utf-8")
    (haupt / "scripts").mkdir()
    (haupt / "scripts/code_eingang_docs.json").write_text(json.dumps({
        'code_eingang': [{
            'pfad': 'regeln/vorlage_kontra_angriff.md', 'leser': ['scripts/kontra.py:26'],
            'grund': 'Die Vorlage ist Eingabe fuer die Kontra-Pruefung.',
            'warum_md': 'Sie ist auch die fuer Menschen lesbare Pruefvorlage.'}]}),
        encoding='utf-8')
    _git(haupt, "add", ".")
    _git(haupt, "commit", "-m", "M0")
    _git(haupt, "remote", "add", "origin", str(bare))
    _git(haupt, "push", "-u", "origin", "main")
    for name, aufbau in VORLAGE_VARIANTEN.items():
        ziel = ordner / name
        ziel.mkdir()
        _welt_kopieren(basis, ziel)
        aufbau(ziel / "haupt")
    return WeltVorlage(ordner)


def welt_aufbauen(tmp_path: Path, monkeypatch, request, variante: str = "basis") -> Welt:
    """Stellt die Welt je Test bereit (auch fuer tests/test_schlank_w2b.py,
    tests/test_schlank_w2c.py):
    Ordner-Kopie der Vorlage, danach nur noch Dateien und monkeypatch."""
    tmp_path = welt_basis(tmp_path, request)
    vorlage = request.getfixturevalue("welt_vorlage")
    w = Welt(tmp_path)
    vorlage.kopie(tmp_path, variante)
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE_GH, encoding="utf-8")
    monkeypatch.setenv(welle_merge.GH_BIN_ENV, json.dumps([sys.executable, str(fake)]))
    monkeypatch.setenv("KS_FAKE_GH_STATE", str(w.state))
    # W5 E2: der gh-Fake (Systemgrenze) laeuft im Test-Prozess statt als Kind (je gh-Aufruf sonst ein
    # Python-Start); Kinder des Werkzeugs, die ihn selbst starten, nutzen weiter die Datei.
    _kinder_begrenzen(monkeypatch, KIND_ZEITGRENZE_S, {fake: FAKE_GH})
    return w


@pytest.fixture()
def welt(tmp_path: Path, monkeypatch, request) -> Welt:
    return welt_aufbauen(tmp_path, monkeypatch, request)


def test_fake_gh_liefert_gueltigen_http_kopf_check_run_daten(welt, monkeypatch):
    """N11: Fake-Kindprozess liefert lesbare Check-Runs, auch mit If-None-Match.

    Rueckverfolgung: Bauplan, Bestands-Attrappen je Datei: bei -i Statuszeile
    und Kopf ausgeben; Check-Runs. V1-Abweichung: nur der echte Kindprozess
    durchlaeuft Windows-Textmodus; StringIO verdeckt den CRLF-Fehler.
    """
    sha = _git(welt.haupt, "rev-parse", "HEAD")
    lauf = {"id": 11, "name": "Mergify Merge Queue", "head_sha": sha,
            "status": "completed", "conclusion": "success"}
    state = welt.gh_state()
    state["prs"] = [{"mergify_laeufe": [lauf]}]
    welt.state.write_text(json.dumps(state), encoding="utf-8")
    # -u laesst die Textmodus-Zeilenenden unveraendert, umgeht aber die
    # Python/Fake-Erkennung von _kinder_begrenzen: echter Prozess statt exec.
    # Dessen bestehende KIND_ZEITGRENZE_S und DEVNULL gelten weiterhin.
    monkeypatch.setenv(welle_merge.GH_BIN_ENV, json.dumps(
        [sys.executable, "-u", str(welt.base / "fake_gh.py")]))
    url = f"repos/fake/repo/commits/{sha}/check-runs?check_name=Mergify%20Merge%20Queue"
    merker = {}
    erwartet = {"total_count": 1, "check_runs": [lauf]}

    assert welle_merge._gh_bedingt(url, merker, cwd=str(welt.haupt)) == (
        erwartet, True, "")
    assert merker[url] == ('"e1"', erwartet)
    assert welle_merge._gh_bedingt(url, merker, cwd=str(welt.haupt)) == (
        erwartet, True, "")
    assert welt.gh_state()["calls"] == [
        ["api", "-i", url],
        ["api", "-i", "-H", 'If-None-Match: "e1"', url],
    ]


def _status_sb(root) -> str:
    return _git(root, "status", "-sb").splitlines()[0]


def test_beispiel_11_nachzug_nach_fremdem_merge_bricht_bei_dirty_ab(welt):
    # Rennen: origin ist weiter (gelandet), der Hauptordner wird zwischenzeitlich dirty.
    welt.marke("pr")
    helfer = welt.base / "helfer"
    subprocess.run(["git", "clone", str(welt.bare), str(helfer)], check=True,
                   capture_output=True)
    (helfer / "akte.txt").write_text("X\nzwei\ndrei\nvier\nfuenf\n", encoding="utf-8")
    _git(helfer, "-c", "user.name=f", "-c", "user.email=f@l", "commit", "-am", "fremd")
    _git(helfer, "push", "origin", "main")
    (welt.haupt / "akte.txt").write_text("lokal\n", encoding="utf-8")
    locks_vorher = (welt.haupt / "selbstlauf.json").read_bytes()
    main_vorher = _git(welt.haupt, "rev-parse", "main")
    ok, grund = welle_merge._hauptordner_nachziehen(str(welt.haupt))
    assert not ok and "nicht vorspulbar" in grund
    assert _git(welt.haupt, "rev-parse", "main") == main_vorher
    assert (welt.haupt / "akte.txt").read_text(encoding="utf-8") == "lokal\n"
    assert (welt.haupt / "selbstlauf.json").read_bytes() == locks_vorher
