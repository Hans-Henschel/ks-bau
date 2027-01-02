#!/usr/bin/env python3
"""Beispiel-Tests W-GRAPH-ABSCHLUSS-KNOTEN-1 (Initiative SYS-GRAPH-PLANPHASE-01).

Geschrieben VOR dem Code-Bau vom Test-Schreiber (nicht der Bauer), nach
`WFB-BEISPIELE-01`. Quelle der 17 Beispiele: Bauplan
`BAUPLAN_W-GRAPH-ABSCHLUSS-KNOTEN-1.md` (Archiv), Abschnitt
"Beispiele zur Abnahme". Je Beispiel EIN Test, der Docstring zitiert den Satz.

Aufbau (ohne Netz, ohne Modell, ohne echtes `gh`, ohne echte Sperrtafel):
  * Ticket-Ordner = Git-Testordner `<tmp>/worktrees/42` mit Zweig
    `ticket/42-probe`. `graph_starter.REPO_ROOT` und
    `graph_prototype_w_graph2.REPO_ROOT` zeigen darauf, das Arbeitsverzeichnis
    ebenso (Knoten bekommen ihn zusaetzlich als `workspace_root`).
  * Sperrtafel/Stellung: Fixture-Ordner ueber `KS_TAFEL_ROOT`;
    `zustand_marker.json` darin wird byte-verglichen,
    `selbstlauf.json` liegt daneben. Die echte Tafel wird nie gelesen oder
    beschrieben (auch `DEFAULT_MAIN_ROOT` zeigt auf den Fixture-Ordner).
  * Attrappen fuer `gh` und `ticket_sitzung.py landen`: `subprocess.Popen` wird
    durch eine Unterklasse ersetzt, die genau diese zwei Aufrufe auf kleine
    Python-Skripte umlenkt und alle Aufrufe mitschreibt (`subprocess.run`
    laeuft ueber `Popen`; so ist es gleich, ob der Bauer `run` oder `Popen`
    benutzt). Alle anderen Aufrufe (git, pytest) laufen echt, aber nur im
    Test-Ticket-Ordner.
  * Graph-Exit: `graph_prototype_w_graph2.main()` mit ersetztem `run()`, das
    den Endzustand liefert (Knoten-Ergebnisse real berechnet). `run` MUSS dabei
    aufgerufen worden sein, sonst waere ein Exit-1-Test leer gruen.

ANNAHMEN (der Plan laesst diese Namen offen; hier an EINER Stelle, damit
Bauer/Abnehmer sie sehen — Bericht listet sie ebenfalls):
  A1  Ordner-Bestimmung des Starters: Arbeitsverzeichnis bzw. Modul-Konstante
      `graph_starter.REPO_ROOT`; im Graphen `workspace_root`/`REPO_ROOT`.
      Beide zeigen im Test auf denselben Ordner.
  A2  Kennung und Welle-ID eines Ticket-Laufs sind beide `ticket-<nr>`
      (Plan: "Kennung `ticket-42`", "`<nr>` passt zu `welle_id`").
  A3  Knoten heissen `commit_node` und `abschluss_node` (Plan, Abschnitt
      Technik); die Route nach dem Commit heisst `route_nach_commit`, liefert
      `END` bei gesetztem `commit_block_grund`, sonst `"test_node"`.
  A4  Zustandsfelder wie im Plan (`selbstlauf_start`/`selbstlauf_marke` sind mit W-RG-9
      gefallen, Altwerte bleiben ohne Wirkung): `freigegebener_plan_fp`,
      `plan_docs`, `commit_block_grund`, `abschluss_ergebnis`
      ("gelandet"|"nachzug_offen"), `abschluss_block_grund`, `abschluss_exit`.
  A5  "Abbruch vor jedem Unterprozess" heisst: Knoten wirft oder liefert einen
      nichtleeren `*block_grund`/`abbruch_grund`, und es lief kein Aufruf von
      Python (Bau, Test, Pruefung, landen) oder `gh`; `git` ist erlaubt (die
      Sicherung selbst darf den Zweig lesen).
  A6  Die Meldungen duerfen ae/oe/ue oder Umlaute tragen (Plan zitiert Umlaute,
      der Bestand schreibt ASCII); die Tests akzeptieren beide Schreibweisen.
  A7  Die Lauf-Zeile schreibt `graph_starter._lauf_intern`; die Ticket-Nummer
      folgt dort aus der Kennung in den Graph-Argumenten bzw. dem Zweig.
"""
import json
import os
import re
import subprocess
import sys
import textwrap
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
_TESTS = str(Path(__file__).resolve().parent)
if _TESTS not in sys.path:
    sys.path.insert(0, _TESTS)

from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import graph_starter as gs  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
import plan_fingerprint  # noqa: E402  (W-ABBAU-4D: frueher ueber ein geloeschtes Modul)
import wurzeln  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele laufen in einem echten Git-Ticket-Ordner mit echten Kindprozessen (git, pytest); nur gh und landen sind Attrappen, weil Sicherung und Abschluss-Knoten den echten Zweig-Stand lesen",
    zustaendig="SYS-GRAPH-PLANPHASE-01",
)

NR = "42"
KENNUNG = "ticket-42"
ZWEIG = "ticket/42-probe"
_ORIG_POPEN = subprocess.Popen

TICKET_TEXT = textwrap.dedent("""\
    # Ticket 42

    ## Ziel
    Eine kleine Aenderung.

    ## Wartet auf Hans
    Nichts

    ## Notizen
    Zeile A.
    Zeile B.
    """)

FAKE_GH = textwrap.dedent('''\
    import json, os, sys
    pfad = os.environ["FAKE_GH_STATE"]
    z = json.load(open(pfad, encoding="utf-8"))
    args = sys.argv[1:]
    z["calls"].append(args)
    if z.get("fail"):
        json.dump(z, open(pfad, "w", encoding="utf-8"))
        sys.stderr.write("gh: simulierter Fehler\\n")
        sys.exit(1)

    def wert(flag):
        return args[args.index(flag) + 1] if flag in args else None

    if args[:2] == ["issue", "view"]:
        print(json.dumps({"number": int(args[2]), "title": "T", "state": "OPEN",
                          "url": "http://x", "body": z["body"],
                          "labels": [{"name": n} for n in z["labels"]],
                          "comments": [{"body": b} for b in z["comments"]]}))
    elif args[:2] == ["issue", "edit"]:
        datei = wert("--body-file")
        if datei is not None:
            z["body"] = (sys.stdin.read() if datei == "-"
                         else open(datei, encoding="utf-8").read())
        elif wert("--body") is not None:
            z["body"] = wert("--body")
    elif args[:2] == ["issue", "comment"]:
        datei = wert("--body-file")
        if datei is not None:
            text = (sys.stdin.read() if datei == "-"
                    else open(datei, encoding="utf-8").read())
        else:
            text = wert("--body") or ""
        z["comments"].append(text)
    json.dump(z, open(pfad, "w", encoding="utf-8"))
''')

FAKE_LANDEN = textwrap.dedent('''\
    import json, os, sys
    pfad = os.environ["FAKE_LANDEN_LOG"]
    z = json.load(open(pfad, encoding="utf-8"))
    z["aufrufe"].append(sys.argv[1:])
    json.dump(z, open(pfad, "w", encoding="utf-8"))
    print("landen-Attrappe")
    sys.exit(int(os.environ.get("FAKE_LANDEN_EXIT", "0")))
''')


# ---------------------------------------------------------------------------
# Umgebung
# ---------------------------------------------------------------------------
def _git(ordner, *args):
    p = subprocess.run(["git", *args], cwd=str(ordner), capture_output=True,
                       text=True, encoding="utf-8")
    assert p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr)
    return p.stdout


class Umg:
    """Test-Umgebung: Ticket-Ordner, Fixture-Tafel, Attrappen, Aufruf-Liste."""

    def __init__(self, tmp_path, monkeypatch):
        self.mp = monkeypatch
        self.tmp = tmp_path
        self.wurzel = tmp_path / "worktrees"
        self.ticket = self.wurzel / NR
        self.ticket.mkdir(parents=True)
        self.tafel_dir = tmp_path / "tafel"
        self.tafel_dir.mkdir()
        self.aufrufe = []                      # jeder Popen-Aufruf (Original-argv)
        self.gh_state = tmp_path / "gh_state.json"
        self.landen_log = tmp_path / "landen_log.json"
        self.skripte = tmp_path / "attrappen"
        self.skripte.mkdir()
        (self.skripte / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
        (self.skripte / "fake_landen.py").write_text(FAKE_LANDEN, encoding="utf-8")
        self.setze_gh(body=TICKET_TEXT)
        self.landen_log.write_text(json.dumps({"aufrufe": []}), encoding="utf-8")
        self._git_env()
        self._ordner()
        self._tafel()
        self._umlenken()

    # -- Aufbau ----------------------------------------------------------
    def _git_env(self):
        for k, v in (("GIT_AUTHOR_NAME", "Test"), ("GIT_AUTHOR_EMAIL", "t@example.invalid"),
                     ("GIT_COMMITTER_NAME", "Test"), ("GIT_COMMITTER_EMAIL", "t@example.invalid"),
                     ("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_SYSTEM", os.devnull),
                     ("GIT_TERMINAL_PROMPT", "0")):
            self.mp.setenv(k, v)

    def _ordner(self):
        t = self.ticket
        _git(t, "init", "-q", "-b", ZWEIG)
        (t / "a.txt").write_text("alt\n", encoding="utf-8")
        (t / "plan").mkdir()
        (t / "plan" / "PLAN.md").write_text("# Plan\nEin Plan.\n", encoding="utf-8")
        (t / "tests").mkdir()
        (t / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n",
                                                encoding="utf-8")
        _git(t, "add", "-A")
        _git(t, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Anfang")
        # SYS-GRAPH-PFLEGE-01 E1: der Regel-Halt (4) liest den Zweig-Diff
        # `origin/main...HEAD` (fail-closed); die Produktion setzt eine echte
        # Referenz voraus, die Umgebung bildet sie mit dem Ausgangs-Commit ab.
        _git(t, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.mp.chdir(t)
        self.mp.setattr(gp, "REPO_ROOT", t)
        self.mp.setattr(gs, "REPO_ROOT", t, raising=False)

    def _tafel(self):
        self.tafel = self.tafel_dir / "zustand_marker.json"
        self.tafel.write_text(json.dumps({}, indent=2), encoding="utf-8")
        for name in ("KS_TAFEL_ROOT", "KS_MAIN_ROOT", "MAIN_ROOT"):
            self.mp.setenv(name, str(self.tafel_dir))
        self.mp.setattr(gp, "DEFAULT_MAIN_ROOT", str(self.tafel_dir))
        self.mp.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(self.tafel_dir))
        self.tafel_bytes = self.tafel.read_bytes()
        self.mp.setattr(gs, "_LAUF_DIR", str(self.tmp / "graph_laeufe"))

    def _umlenken(self):
        umg = self

        class UmlenkPopen(_ORIG_POPEN):
            def __init__(self, args, *a, **kw):
                neu = umg._umlenkung(args, kw)
                super().__init__(neu, *a, **kw)

        self.mp.setattr(subprocess, "Popen", UmlenkPopen)

    def _umlenkung(self, args, kw):
        liste = [str(x) for x in args] if isinstance(args, (list, tuple)) else [str(args)]
        self.aufrufe.append(liste)
        env = dict(kw.get("env") or os.environ)
        env["FAKE_GH_STATE"] = str(self.gh_state)
        env["FAKE_LANDEN_LOG"] = str(self.landen_log)
        env["FAKE_LANDEN_EXIT"] = str(getattr(self, "landen_exit", 0))
        if liste and Path(liste[0]).stem.lower() == "gh":
            kw["env"] = env
            return [sys.executable, str(self.skripte / "fake_gh.py"), *liste[1:]]
        if any(Path(x).name == "ticket_sitzung.py" for x in liste) and "landen" in liste:
            kw["env"] = env
            return [sys.executable, str(self.skripte / "fake_landen.py"), *liste]
        return args

    # -- gh-Zustand --------------------------------------------------------
    def setze_gh(self, body=TICKET_TEXT, labels=(), comments=(), fail=False):
        self.gh_state.write_text(json.dumps(
            {"body": body, "labels": list(labels), "comments": list(comments),
             "calls": [], "fail": fail}), encoding="utf-8")

    def gh(self):
        return json.loads(self.gh_state.read_text(encoding="utf-8"))

    # -- Aufruf-Auswertung ---------------------------------------------------
    def landen_aufrufe(self):
        return [a for a in self.aufrufe
                if any(Path(x).name == "ticket_sitzung.py" for x in a) and "landen" in a]

    def fremde_prozesse(self):
        """Aufrufe von Python (Bau/Test/Pruefung/landen) oder gh."""
        out = []
        for a in self.aufrufe:
            exe = Path(a[0]).stem.lower()
            if exe in ("gh", "python", "python3", "py") or a[0] == sys.executable:
                out.append(a)
        return out

    def sperrtafel_unveraendert(self):
        return self.tafel.read_bytes() == self.tafel_bytes

    def head(self):
        return _git(self.ticket, "rev-parse", "HEAD").strip()


@pytest.fixture
def umg(tmp_path, monkeypatch):
    return Umg(tmp_path, monkeypatch)


# ---------------------------------------------------------------------------
# Zustands- und Exit-Helfer
# ---------------------------------------------------------------------------
_SCHALTER = ("plan_tor_scharf", "test_tor_scharf", "eskalation_aktiv",
             "e2_rueckkanal_scharf", "e1_bau_ausgabe_scharf", "e3_laufzeit_melder")


def _plan_fp(umg):
    fp, grund, _a = plan_fingerprint.plan_fingerprint(str(umg.ticket), ["plan/PLAN.md"])
    assert fp, grund
    return fp


def _zustand(umg, **ov):
    """Ein produktiver Ticket-Zustand ohne Lock-/Claim-Felder (A2, A4)."""
    st = {
        "welle_id": KENNUNG, "set_id": KENNUNG,
        "build_cli": "opencode", "build_model": "m",
        "build_task_file": str(umg.ticket / "auftrag.md"),
        "build_out_dir": str(umg.ticket),
        "workspace_root": str(umg.ticket),
        "test_path": str(umg.ticket / "tests"),
        "native": "claude", "prompt_file": str(umg.ticket / "pruef.md"),
        "produktiv": True, "plan_docs": ["plan/PLAN.md"],
        "freigegebener_plan_fp": _plan_fp(umg),
        "build_returncode": 0, "pruefen_returncode": 0, "test_returncode": 0,
        "test_gate_ok": True, "test_commit_sha": umg.head(), "pruefen_verdict": "GO",
        "pruefen_report": {"router_lektuere_noetig": False},
        "naechstes_ziel": "ende", "letzte_quelle": "pruefung",
        "abbruch_grund": None, "eskalation_log": [],
        "versuche_inhalt": 0, "versuche_infra": 0, "versuche_stale": 0,
    }
    for s in _SCHALTER:
        st[s] = True
    st.update(ov)
    return st


def _kein_schutz(umg):
    """Die Zweig-/Freigabe-Sicherung der Knoten ist NICHT Gegenstand dieses
    Beispiels (nur 4 und 5 pruefen sie); hier wird sie neutralisiert."""
    umg.mp.setattr(gp, "_require_test_welle", lambda *a, **k: None)


def _graph_exit(umg, final_state, tmp_path):
    """Echter Graph-Exit: `gp.main()` mit ersetztem `run()` (Endzustand).
    `run` muss aufgerufen worden sein (sonst waere Exit 1 leer gruen)."""
    gerufen = []

    def fake_run(*a, **k):
        gerufen.append(1)
        return final_state

    umg.mp.setattr(gp, "run", fake_run)
    task = tmp_path / "t_auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "t_pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = ["--welle-id", final_state["welle_id"], "--set-id", final_state["set_id"],
            "--build-cli", "opencode", "--build-model", "m",
            "--build-task-file", str(task), "--build-out-dir", str(umg.ticket),
            "--test-path", str(umg.ticket / "tests"), "--produktiv",
            "--native", "claude", "--prompt-file", str(prompt),
            "--konzept-doc", "keins", "--hauptplan-doc", str(prompt)]
    rc = gp.main(argv)
    assert gerufen, "main() hat run() nicht erreicht (Aufruf-Vorspann lehnte ab)"
    return rc


def _status_text(umg, exit_code, capsys, welle_id=KENNUNG):
    """Was `graph_starter status` zu einem Lauf mit der Endmarke `exit_code` sagt."""
    lauf_id = "20261030T000000-abcd1234"
    dir_ = Path(gs._LAUF_DIR)
    dir_.mkdir(parents=True, exist_ok=True)
    q = {"run_id": lauf_id, "welle_id": welle_id, "set_id": KENNUNG, "pid": 999999,
         "started_at": "2026-10-30T00:00:00+00:00", "log": str(dir_ / "x.log"),
         "checkpoint_db": None, "main_root": str(umg.tafel_dir),
         "ende": {"run_id": lauf_id, "exit_code": exit_code,
                  "finished_at": "2026-10-30T00:05:00+00:00"}}
    (dir_ / ("%s__%s.json" % (welle_id, lauf_id))).write_text(json.dumps(q), encoding="utf-8")
    umg.mp.setattr(gs._pk(), "_marker_target_status", lambda *a, **k: "dead")
    umg.mp.setattr(gs._gp(), "checkpoint_stand", lambda *a, **k: {
        "fehler": None, "vorhanden": False, "ts": None, "abbruch_grund": None,
        "ende": False, "letzter_knoten": None})
    umg.mp.setattr(gs._gp(), "faden_steuere_stand", lambda *a, **k: {
        "fehler": None, "vorhanden": False, "next": [], "werte": {}, "halt_art": None})
    args = types.SimpleNamespace(welle_id=welle_id, set_id=KENNUNG, run_id=lauf_id,
                                 main_root=str(umg.tafel_dir), checkpoint_db=None)
    capsys.readouterr()
    gs.status(args)
    o = capsys.readouterr()
    return o.out + o.err


def _meldung(fn, *a, **k):
    """(Ausnahmetext, Rueckgabe) — Abbruch kann als Ausnahme oder Rueckgabe kommen."""
    try:
        r = fn(*a, **k)
    except BaseException as exc:  # noqa: BLE001 - Abbruch ist hier der Gegenstand
        return "%s: %s" % (type(exc).__name__, exc), None
    return "", r


def _hat_abbruch(text, ergebnis):
    if text:
        return True
    return isinstance(ergebnis, dict) and any(
        v for k, v in ergebnis.items()
        if k.endswith("block_grund") or k == "abbruch_grund")


def _alle_texte(text, ergebnis):
    teile = [text]
    if isinstance(ergebnis, dict):
        teile += [str(v) for v in ergebnis.values()]
    return "\n".join(teile)


def _basis_starter_argv(tmp_path, ohne_claim=True):
    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True, exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    # SYS-HELFER-FREIGABE-01 B.5 (E2): freigegebenes Bau-Modell (CLI opencode);
    # `kimi-for-coding/k3` traegt keine Bau-Freigabe mehr.
    argv = ["--plan-doc", "plan/PLAN.md", "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
            "--plan-modell", "claude-sonnet-5-5",
            "--build-task-file", str(task), "--prompt-file", str(prompt),
            "--build-out-dir", str(bau), "--test-path", str(bau / "tests"),
            "--konzept-doc", "keins", "--hauptplan-doc", str(prompt)]
    return argv


class _Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, python, log_pfad):
        self.calls.append(list(argv))
        return gs.LaufStart(4242, None)


# ===========================================================================
# 1 - 3: Starter
# ===========================================================================
def test_01_start_ausserhalb(umg, tmp_path, monkeypatch, capsys):
    """1. Start außerhalb: Gegeben der Ordner steht auf `ticket/9010-x`; wenn
    `graph_starter.py` startet; dann Abbruch vor jedem Lauf mit einer Zeile, die
    `Ticket-Ordner` und `ticket_sitzung auf <nr>` nennt, `zustand_marker.json`
    bleibt byte-gleich."""
    _git(umg.ticket, "checkout", "-q", "-b", "ticket/9010-x")
    rec = _Recorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    # Auch ein Aufrufer im alten Stil (mit Claim-Eingaben) muss abgewiesen werden.
    argv = _basis_starter_argv(tmp_path) + [
        "--set-id", "ticket-9010", "--welle-id", "W-X-1", "--files", "scripts/graph_starter.py",
        "--substance", "alt"]
    try:
        rc = gs.main(argv)
    except SystemExit as exc:
        rc = exc.code
    o = capsys.readouterr()
    text = o.out + o.err
    assert rc not in (0, None), text
    assert rec.calls == [], "es darf kein Lauf starten"
    assert "Ticket-Ordner" in text, text
    assert "ticket_sitzung auf" in text, text
    assert umg.sperrtafel_unveraendert()


def test_02_start_im_ticket(umg, tmp_path, monkeypatch, capsys):
    """2. Start im Ticket: Gegeben Zweig `ticket/42-probe` im Ordner `42`; wenn
    `graph_starter.py` ohne `--set-id`, `--welle-id`, `--files`, `--substance`
    startet; dann läuft der Graph mit Kennung `ticket-42`, und die Sperrtafel
    bleibt byte-gleich."""
    rec = _Recorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    rc = gs.main(_basis_starter_argv(tmp_path))
    o = capsys.readouterr()
    assert rc == 0, o.out + o.err
    assert len(rec.calls) == 1, rec.calls
    cmd = rec.calls[0]
    assert os.path.basename(cmd[0]) == "graph_prototype_w_graph2.py"
    assert cmd[cmd.index("--set-id") + 1] == KENNUNG
    assert umg.sperrtafel_unveraendert()


def test_03_doppelstart(umg, tmp_path, monkeypatch, capsys):
    """3. Doppelstart: Gegeben die jüngste Quittung nennt einen lebenden Prozess
    mit passender Startzeit; wenn der Starter erneut startet; dann Abbruch mit
    Lauf-ID und `status`-Befehl, der Faden bleibt unberührt."""
    import hashlib
    import sqlite3
    lauf_id = "20261030T010101-deadbeef"
    dir_ = Path(gs._LAUF_DIR)
    dir_.mkdir(parents=True, exist_ok=True)
    q = {"run_id": lauf_id, "welle_id": KENNUNG, "set_id": KENNUNG,
         "pid": os.getpid(), "started_at": gs._eigene_startzeit(),
         "log": str(dir_ / "x.log"), "checkpoint_db": None, "main_root": None,
         "angelegt_at": "2026-10-30T01:01:01+00:00"}
    (dir_ / ("%s__%s.json" % (KENNUNG, lauf_id))).write_text(json.dumps(q), encoding="utf-8")
    db = tmp_path / "faden.sqlite"
    con = sqlite3.connect(str(db))
    con.execute("create table t (x)")
    con.execute("insert into t values (1)")
    con.commit()
    con.close()
    vorher = hashlib.sha256(db.read_bytes()).hexdigest()
    rec = _Recorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    rc = gs.main(_basis_starter_argv(tmp_path) + ["--checkpoint-db", str(db)])
    o = capsys.readouterr()
    text = o.out + o.err
    assert rc not in (0, None), text
    assert rec.calls == [], "der Zweitstart darf nichts starten"
    assert lauf_id in text, text
    assert "status" in text, text
    assert hashlib.sha256(db.read_bytes()).hexdigest() == vorher, "Faden angefasst"


# ===========================================================================
# 4 - 5: Sicherungen je Runde
# ===========================================================================
def test_04_plan_nachtraeglich_geaendert(umg):
    """4. Plan nachträglich geändert: Gegeben die Freigabe ist gebunden und der
    Plan ändert sich nach dem Gegencheck; wenn der nächste Knoten ab `build_node`
    läuft; dann Abbruch vor jedem Unterprozess mit `Plan seit der Prüfung
    geändert`."""
    st = _zustand(umg)
    (umg.ticket / "plan" / "PLAN.md").write_text("# Plan\nGeaendert nach dem Check.\n",
                                                 encoding="utf-8")
    text, erg = _meldung(gp.build_node, st)
    alles = _alle_texte(text, erg)
    assert _hat_abbruch(text, erg), "kein Abbruch: %r" % (erg,)
    assert ("Plan seit der Prüfung geändert" in alles
            or "Plan seit der Pruefung geaendert" in alles), alles
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()


def test_05_zweig_gewechselt(umg):
    """5. Zweig gewechselt: Gegeben ein laufender Graph und der Arbeitsordner
    steht plötzlich auf einem anderen Zweig; wenn der nächste Knoten läuft; dann
    Abbruch vor jedem Unterprozess."""
    st = _zustand(umg)
    _git(umg.ticket, "checkout", "-q", "-b", "irgendein-anderer-zweig")
    text, erg = _meldung(gp.build_node, st)
    assert _hat_abbruch(text, erg), "kein Abbruch: %r" % (erg,)
    # Der Abbruch muss am Zweig liegen (nicht an einer anderen fehlenden Sicherung).
    alles = _alle_texte(text, erg).lower()
    assert "zweig" in alles or "ticket/42" in alles, alles
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()


# ===========================================================================
# 6: Abbruch der Eskalation
# ===========================================================================
def test_06_abbruch_der_eskalation(umg):
    """6. Abbruch der Eskalation: Gegeben die Obergrenze ist gerissen; wenn
    `abbruch_node` läuft; dann steht als Kommentar am Ticket die Zeile
    `Wartet auf Hans: [halt-<Stempel>] <Grund>`, der Ticket-Text bleibt
    unverändert, die Sperrtafel bleibt byte-gleich, ein erzählender
    Kommentar steht am Ticket, und `landen` hält an, auch wenn danach weitere
    Kommentare folgen. Ausnahme: Trägt das Ticket die Marke `wartet-auf-hans`,
    liest `landen` den Abschnitt nicht und landet mit `Refs`; das Ticket bleibt
    offen."""
    _kein_schutz(umg)
    grund = "Obergrenze gerissen GRUND-4711"
    st = _zustand(umg, abbruch_grund=grund, main_root=str(umg.tafel_dir))
    gp.abbruch_node(st)
    z = umg.gh()
    neu = z["body"]
    # W2 E4: der Ticket-Text bleibt unveraendert; der Halt steht als Kommentar
    # `Wartet auf Hans: [halt-<Stempel>] <Grund>` mit Kennung.
    assert neu.splitlines() == TICKET_TEXT.splitlines()
    halt = [c for c in z["comments"]
            if re.search(r"^Wartet auf Hans: \[halt-[0-9TZ_]+\] .*%s" % re.escape(grund), c, re.M)]
    assert len(halt) == 1, z["comments"]
    assert umg.sperrtafel_unveraendert()
    # erzaehlender Kommentar mit dem Grund
    assert any(grund in c for c in z["comments"]), z["comments"]
    # landen haelt an - auch nach weiteren Kommentaren
    assert ts._wartet_fund(neu, [{"body": c} for c in z["comments"]] +
                           [{"body": "ein spaeterer Kommentar"}]) is not None
    wm = types.SimpleNamespace(_gh=lambda a, c: types.SimpleNamespace(
        returncode=0, stdout=json.dumps({"labels": [], "body": neu,
                                         "comments": [{"body": b} for b in z["comments"]]
                                         + [{"body": "ein spaeterer Kommentar"}]}),
        stderr=""))
    schliessen, rc = ts._ticket_lage(wm, umg.ticket, NR)
    assert (schliessen, rc) == (None, 2)
    # Ausnahme: Marke wartet-auf-hans -> Refs, Ticket bleibt offen
    wm2 = types.SimpleNamespace(_gh=lambda a, c: types.SimpleNamespace(
        returncode=0, stdout=json.dumps({"labels": [{"name": "wartet-auf-hans"}],
                                         "body": neu, "comments": []}), stderr=""))
    assert ts._ticket_lage(wm2, umg.ticket, NR) == (False, 0)


# ===========================================================================
# 7 - 8: Commit vor dem Test
# ===========================================================================
def test_07_commit_vor_dem_test(umg):
    """7. Commit vor dem Test: Gegeben der Bau ändert zwei Dateien, eine davon
    neu; wenn `test_node` läuft; dann liegen beide im Commit, und
    `test_commit_sha` ist dieser Commit."""
    _kein_schutz(umg)
    (umg.ticket / "a.txt").write_text("neu\n", encoding="utf-8")
    (umg.ticket / "neu.txt").write_text("ganz neu\n", encoding="utf-8")
    vorher = umg.head()
    st = _zustand(umg)
    st.update(gp.commit_node(st))                 # Commit-Schritt vor dem Test
    erg = gp.test_node(st)
    nachher = umg.head()
    assert nachher != vorher, "kein neuer Commit"
    dateien = set(_git(umg.ticket, "show", "--name-only", "--pretty=format:", "HEAD").split())
    assert {"a.txt", "neu.txt"} <= dateien, dateien
    assert erg["test_commit_sha"] == nachher
    assert _git(umg.ticket, "status", "--porcelain").strip() == ""
    msg = _git(umg.ticket, "log", "-1", "--pretty=%s").strip()
    assert msg.startswith("Ticket #42: Bau Runde "), msg


def test_08_leerer_bau(umg, tmp_path):
    """8. Leerer Bau: Gegeben die erste Bau-Runde ändert nichts; wenn der
    Commit-Schritt läuft; dann endet der Lauf mit `Bau hat nichts geändert`, ohne
    Test, Audit und Landung; der Abschnitt `## Wartet auf Hans` bleibt
    unberührt, am Ticket steht nur die Lauf-Zeile."""
    _kein_schutz(umg)
    vorher = umg.head()
    st = _zustand(umg, build_returncode=0)
    erg = gp.commit_node(st)
    text = str(erg.get("commit_block_grund") or "")
    assert ("Bau hat nichts geändert" in text or "Bau hat nichts geaendert" in text), erg
    assert umg.head() == vorher
    # Lauf endet danach (Route) - weder Test noch Audit noch Landung
    st.update(erg)
    assert gp.route_nach_commit(st) == gp.END
    assert umg.landen_aufrufe() == []
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()
    # Graph-Exit 1; am Ticket-Text wurde nichts geaendert (kein edit)
    assert _graph_exit(umg, {**st, "naechstes_ziel": "ende"}, tmp_path) == 1
    z = umg.gh()
    assert z["body"] == TICKET_TEXT
    assert not [c for c in z["calls"] if c[:2] == ["issue", "edit"]]


# ===========================================================================
# 9 - 12, 16, 17: Abschluss und Stellung
# ===========================================================================
def test_09_landung(umg, tmp_path, capsys):
    """9. Landung: Gegeben Bau, Test und Audit sind sauber, Stellung unverändert;
    wenn der Abschluss läuft; dann wird `ticket_sitzung.py landen 42
    --worktrees-dir <Ordner-Wurzel>` genau einmal gerufen, Graph-Exit 0, `status`
    meldet `fertig`."""
    _kein_schutz(umg)
    st = _zustand(umg)
    st["naechstes_ziel"] = "ende"
    assert gp.route_nach_pruefung(st) == "abschluss_node"
    erg = gp.abschluss_node(st)
    aufrufe = umg.landen_aufrufe()
    assert len(aufrufe) == 1, aufrufe
    a = aufrufe[0]
    i = a.index("landen")
    assert a[i + 1] == NR
    assert "--worktrees-dir" in a
    assert Path(a[a.index("--worktrees-dir") + 1]).resolve() == umg.wurzel.resolve()
    assert erg.get("abschluss_ergebnis") == "gelandet"
    st.update(erg)
    rc = _graph_exit(umg, st, tmp_path)
    assert rc == 0
    assert "fertig" in _status_text(umg, rc, capsys)


def test_10_alte_stellungsfelder_ohne_wirkung(umg, tmp_path):
    """10. (W-RG-9, ersetzt „Stellung gewechselt“ und Halt (6)) Gegeben ein Lauf-Zustand aus
    der Zeit vor dem Abbau trägt noch `selbstlauf_start`/`selbstlauf_marke`, und es gibt
    keine `selbstlauf.json`; wenn der Abschluss läuft; dann wird gelandet, die Altfelder
    ändern nichts, und der Zustand lässt sich weiter mit Graph-Exit 0 beenden."""
    _kein_schutz(umg)
    assert not (umg.tafel_dir / "selbstlauf.json").exists()
    st = _zustand(umg, selbstlauf_start="an", selbstlauf_marke=1)
    erg = gp.abschluss_node(st)
    assert len(umg.landen_aufrufe()) == 1
    assert erg.get("abschluss_ergebnis") == "gelandet"
    assert not erg.get("abschluss_block_grund")
    st.update(erg)
    assert _graph_exit(umg, st, tmp_path) == 0


def test_11_go_lauf(umg):
    """11. Go-Lauf: Gegeben der Lauf startete bei „aus“, hat Go vor dem Bau, und
    `selbstlauf.json` ist seit Bau-Beginn unverändert; wenn der Abschluss läuft;
    dann wird gelandet, ohne weitere Frage."""
    _kein_schutz(umg)
    st = _zustand(umg)
    erg = gp.abschluss_node(st)
    assert len(umg.landen_aufrufe()) == 1
    assert erg.get("abschluss_ergebnis") == "gelandet"
    assert not erg.get("abschluss_block_grund")


def test_12_landung_haelt(umg, tmp_path, capsys):
    """12. Landung hält: Gegeben `landen` endet mit Exit 2; dann Graph-Exit 1, die
    Meldung nennt den Exit und den Befehl `ticket_sitzung.py landen 42` zum
    Wiederholen, und `status` meldet `Fehlerende`, nicht `Halt`."""
    _kein_schutz(umg)
    umg.landen_exit = 2
    st = _zustand(umg)
    erg = gp.abschluss_node(st)
    grund = str(erg.get("abschluss_block_grund") or "")
    assert re.search(r"\b2\b", grund), grund
    assert "ticket_sitzung.py landen 42" in grund, grund
    st.update(erg)
    rc = _graph_exit(umg, st, tmp_path)
    assert rc == 1
    text = _status_text(umg, rc, capsys)
    assert "Fehlerende" in text, text
    assert "Halt" not in text.replace("Haltepunkt", ""), text


# ===========================================================================
# 13 - 14: Audit, Testwelle
# ===========================================================================
def test_13_audit_nicht_bestanden(umg, tmp_path):
    """13. Audit nicht bestanden: Gegeben `pruefen_returncode` ist nicht 0; dann
    läuft der Abschluss nicht, auch wenn die Eskalation „ende“ meldet; der
    Abschnitt `## Wartet auf Hans` bleibt unberührt, am Ticket steht nur die
    Lauf-Zeile."""
    _kein_schutz(umg)
    gut = _zustand(umg)
    # Gegenprobe: bei sauberem Audit fuehrt die Route zum Abschluss.
    assert gp.route_nach_pruefung(gut) == "abschluss_node"
    rot = _zustand(umg, pruefen_returncode=1, naechstes_ziel="ende")
    assert gp.route_nach_pruefung(rot) != "abschluss_node"
    assert umg.landen_aufrufe() == []
    assert _graph_exit(umg, rot, tmp_path) == 1
    z = umg.gh()
    assert z["body"] == TICKET_TEXT
    assert not [c for c in z["calls"] if c[:2] == ["issue", "edit"]]


def test_14_testwelle(umg):
    """14. Testwelle: Gegeben `welle_id = TEST-…`; dann läuft weder Commit noch
    Abschluss, die Knotenfolge endet wie heute."""
    (umg.ticket / "a.txt").write_text("geaendert\n", encoding="utf-8")
    vorher = umg.head()
    st = _zustand(umg, welle_id="TEST-ABSCHLUSS-1", produktiv=False)
    assert gp.commit_node(st) == {}
    assert umg.head() == vorher, "TEST-Welle darf nichts committen"
    # Knotenfolge endet wie heute: nach der Pruefung END, nie der Abschluss
    assert gp.route_nach_pruefung(st) == gp.END
    assert umg.landen_aufrufe() == []
    # Gegenprobe (kein leerer Test): dieselbe Lage als Ticket-Welle fuehrt weiter
    assert gp.route_nach_pruefung(_zustand(umg)) == "abschluss_node"


# ===========================================================================
# 15: Lauf-Zeile
# ===========================================================================
def _lauf_intern_mit_exit(umg, code, tmp_path, lauf_id):
    graph = tmp_path / ("graph_exit_%d.py" % code)
    graph.write_text("import sys\nsys.exit(%d)\n" % code, encoding="utf-8")
    dir_ = Path(gs._LAUF_DIR)
    dir_.mkdir(parents=True, exist_ok=True)
    log = dir_ / ("%s__%s.log" % (KENNUNG, lauf_id))
    q = dir_ / ("%s__%s.json" % (KENNUNG, lauf_id))
    q.write_text(json.dumps({"run_id": lauf_id, "welle_id": KENNUNG, "set_id": KENNUNG,
                             "pid": None, "started_at": None, "log": str(log)}),
                 encoding="utf-8")
    keep = (sys.stdout, sys.stderr, sys.stdin, list(sys.argv), list(sys.path))
    try:
        rc = gs._lauf_intern([str(log), str(graph), "--welle-id", KENNUNG,
                              "--set-id", KENNUNG])
    finally:
        sys.stdout, sys.stderr, sys.stdin = keep[0], keep[1], keep[2]
        sys.argv[:] = keep[3]
        sys.path[:] = keep[4]
    return rc, log.read_text(encoding="utf-8", errors="replace")


def test_15_lauf_zeile(umg, tmp_path):
    """15. Lauf-Zeile: Gegeben ein Lauf endet mit Exit 0, 1 oder 2; dann steht am
    Ticket ein Kommentar `Graph-Lauf <Lauf-ID>: gelandet`, `Fehlerende` bzw.
    `Halt`. Scheitert `gh`, bleibt der Exit des Laufs unverändert, und das Log
    nennt den Fehlschlag."""
    for code, wort in ((0, "gelandet"), (1, "Fehlerende"), (2, "Halt")):
        lauf_id = "20261030T020202-%08d" % code
        rc, _log = _lauf_intern_mit_exit(umg, code, tmp_path, lauf_id)
        assert rc == code
        kommentare = umg.gh()["comments"]
        assert "Graph-Lauf %s: %s" % (lauf_id, wort) in " | ".join(kommentare), kommentare
    umg.setze_gh(body=TICKET_TEXT, fail=True)
    rc, log = _lauf_intern_mit_exit(umg, 1, tmp_path, "20261030T030303-00000001")
    assert rc == 1, "Exit des Laufs darf sich nicht aendern"
    klein = log.lower()
    assert "gh" in klein
    assert any(w in klein for w in ("fehlgeschlagen", "fehlschlag", "nicht geschrieben",
                                    "scheitert", "gescheitert")), log


# ===========================================================================
# 16+: Ticket #1863 - Plan-Papier im Bau geaendert (Sicherung (v)): benannter
# Halt + gesicherter Bau statt RuntimeError. OHNE `_kein_schutz`: (v) prueft echt.
# ===========================================================================
def _plan_im_bau_aendern(umg):
    (umg.ticket / "plan" / "PLAN.md").write_text("# Plan\nIm Bau geaendert.\n",
                                                 encoding="utf-8")
    (umg.ticket / "weitere.txt").write_text("vom Bau\n", encoding="utf-8")


def _nachfolger_sperren(umg):
    """commit_node/test_node/pruefen_node/abschluss_node duerfen nicht laufen."""
    def nein(name):
        def f(*a, **k):
            raise AssertionError("%s darf nach dem Halt nicht laufen" % name)
        return f
    for name in ("commit_node", "test_node", "pruefen_node", "abschluss_node"):
        umg.mp.setattr(gp, name, nein(name))


def test_16_plan_im_bau_geaendert_haelt_benannt_und_sichert(umg, tmp_path, capsys):
    """Gegeben ein produktiver Lauf mit gebundenem Plan-Papier und ein Bau, der es
    (und eine weitere Datei) ändert; wenn `uebernahme_node` läuft; dann kein
    RuntimeError, sondern benannter Halt, Sicherungs-Commit mit beiden Dateien,
    sauberer Baum, Route END, kein Folgeknoten, Graph-Exit 1."""
    st = _zustand(umg)
    vorher = umg.head()
    st["bau_start_head"] = vorher
    _plan_im_bau_aendern(umg)
    erg = gp.uebernahme_node(st)
    grund = str(erg.get("uebernahme_block_grund") or "")
    assert "Plan seit der Prüfung geändert" in grund, erg
    nachher = umg.head()
    assert nachher != vorher
    dateien = set(_git(umg.ticket, "show", "--name-only", "--pretty=format:", "HEAD").split())
    assert {"plan/PLAN.md", "weitere.txt"} <= dateien, dateien
    assert _git(umg.ticket, "status", "--porcelain").strip() == ""
    msg = _git(umg.ticket, "log", "-1", "--pretty=%s").strip()
    assert msg.startswith("Ticket #42: Bau Runde "), msg
    assert "gesichert" in msg and "nicht getestet" in msg, msg
    assert nachher[:9] in grund and "--von test" in grund
    st.update(erg)
    assert gp.route_nach_uebernahme(st) == gp.END
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()
    _nachfolger_sperren(umg)
    for feld in ("commit_block_grund", "abschluss_ergebnis", "abschluss_block_grund"):
        assert not st.get(feld)
    assert _graph_exit(umg, {**st, "naechstes_ziel": "ende"}, tmp_path) == 1
    assert "Plan seit der Prüfung geändert" in capsys.readouterr().err


def test_17_plan_unveraendert_laeuft_wie_heute(umg):
    """Gegeben dasselbe, aber das Plan-Papier bleibt unverändert; wenn der Graph
    von `uebernahme_node` bis `test_node` läuft; dann `{}`, Commit Bau Runde 1,
    der Test läuft."""
    st = _zustand(umg)
    (umg.ticket / "weitere.txt").write_text("vom Bau\n", encoding="utf-8")
    assert gp.plan_bruch_allein(st) is None
    erg = gp.uebernahme_node(st)
    assert erg == {}
    assert gp.route_nach_uebernahme({**st, **erg}) == "commit_node"
    st.update(gp.commit_node(st))
    assert st["bau_commits"] == 1
    assert _git(umg.ticket, "log", "-1", "--pretty=%s").strip() == "Ticket #42: Bau Runde 1"
    assert gp.test_node(st)["test_commit_sha"] == umg.head()


def test_18_plan_bruch_mit_zweiter_sicherung_bleibt_hart(umg):
    """Gegeben Plan im Bau geändert UND der Ordner steht auf einem anderen Zweig;
    wenn `uebernahme_node` läuft; dann harter RuntimeError vor jedem Unterprozess,
    kein Commit."""
    st = _zustand(umg)
    _git(umg.ticket, "checkout", "-q", "-b", "irgendein-anderer-zweig")
    vorher = umg.head()
    _plan_im_bau_aendern(umg)
    assert gp.plan_bruch_allein(st) is None
    with pytest.raises(RuntimeError, match="Plan seit der Prüfung geändert"):
        gp.uebernahme_node(st)
    assert umg.head() == vorher
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()


def test_19_sicherung_scheitert_am_hook_haelt_trotzdem_benannt(umg):
    """Gegeben der Sicherungs-Commit scheitert (pre-commit-Hook lehnt ab); wenn
    `uebernahme_node` läuft; dann benannter Halt `Sicherung scheiterte`, Arbeit
    unverändert im Ordner, kein Commit, kein --no-verify."""
    hook = umg.ticket / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    st = _zustand(umg)
    vorher = umg.head()
    st["bau_start_head"] = vorher
    _plan_im_bau_aendern(umg)
    erg = gp.uebernahme_node(st)
    grund = str(erg.get("uebernahme_block_grund") or "")
    assert "Sicherung scheiterte" in grund, erg
    assert "Arbeit liegt unverändert im Ordner" in grund, grund
    assert umg.head() == vorher
    assert (umg.ticket / "weitere.txt").exists()
    assert gp.route_nach_uebernahme({**st, **erg}) == gp.END
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()


def test_20_bau_rot_empfiehlt_bau_fehlerweg_statt_ab_test(umg):
    """Gegeben derselbe Plan-Bruch, der Bau kam aber rot zurück; wenn
    `uebernahme_node` läuft; dann Halt und Sicherung wie in 16, der Text
    empfiehlt `--von bau`, nicht `--von test`; bei Rückgabe 0 nennt er `--von test`."""
    st = _zustand(umg, build_returncode=2)
    st["bau_start_head"] = umg.head()
    _plan_im_bau_aendern(umg)
    grund = gp.uebernahme_node(st)["uebernahme_block_grund"]
    assert "Plan seit der Prüfung geändert" in grund
    assert "--von bau" in grund and "--von test" not in grund.replace("nicht `--von test`", "")
    assert _git(umg.ticket, "status", "--porcelain").strip() == ""
    assert "gesichert" in _git(umg.ticket, "log", "-1", "--pretty=%s")


def test_21_nichts_zu_sichern_ehrlich(umg):
    """Gegeben derselbe Plan-Bruch, aber es gibt nichts zu committen; wenn
    `uebernahme_node` läuft; dann benannter Halt mit `nichts zu sichern` (bzw.
    `Bau liegt bereits als Commit`), ohne den Satz `Arbeit liegt … im Ordner`,
    ohne neuen Commit."""
    # (a) gebundener Wert stimmt nicht mehr, Platte sauber, HEAD unverändert
    st = _zustand(umg, freigegebener_plan_fp="0" * 64)
    st["bau_start_head"] = umg.head()
    vorher = umg.head()
    grund = gp.uebernahme_node(st)["uebernahme_block_grund"]
    assert "Plan seit der Prüfung geändert" in grund
    assert "nichts zu sichern" in grund
    assert "Arbeit liegt" not in grund
    assert umg.head() == vorher
    # (b) der Bauer hat selbst committet: HEAD neu seit bau_start_head
    st2 = _zustand(umg)
    st2["bau_start_head"] = umg.head()
    _plan_im_bau_aendern(umg)
    _git(umg.ticket, "add", "-A")
    _git(umg.ticket, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Bauer selbst")
    selbst = umg.head()
    grund2 = gp.uebernahme_node(st2)["uebernahme_block_grund"]
    assert "Bau liegt bereits als Commit %s" % selbst[:9] in grund2, grund2
    assert "Arbeit liegt" not in grund2
    assert umg.head() == selbst
    assert umg.fremde_prozesse() == [], umg.fremde_prozesse()
