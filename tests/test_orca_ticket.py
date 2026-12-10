"""E7.10a: echter Ablauf, ausschliesslich ersetzte Prozess-/Effektnaht.

V4: Fake statt echtem Git/Orca/GitHub, weil kein Loesch-/Schliesslauf erlaubt ist.
Schema: orca worktree list --json und rm --help, live abgerufen 2026-11-21:
ok/result.worktrees mit id/path/branch, truncated und hostScope.omittedHostIds.

SYS-TICKET-DOPPEL-01: `auf --titel` sucht vor dem Anlegen aehnliche offene Tickets und haelt ohne
`--eltern`/`--eigenstaendig` an (Exit 4). Alle bestehenden `auf --titel`-Aufrufe dieser Datei tragen
daher `--eigenstaendig`; ihre Erwartungen (Exit-Codes, Meldungen, log-Tupel) bleiben unveraendert, weil
`FakeAuf.gh()` fuer `issue list` eine leere Liste liefert (kein Treffer, kein Halt).
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import nachzug
from scripts import orca_ticket as ot
from scripts.start_hilfe import verborgen_kwargs

# Das Kindprozess-Tor verlangt zusaetzlich zur Test-Marke eine Datei-Marke.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Alt-Chat-Test braucht einen frischen Interpreter mit scripts/ als Suchpfad, um Wurzel-, Namensraum- und relative Importe echt zu pruefen.",
    zustaendig="ticket-2678 / E7.11h",
)


class Fake:
    def __init__(self, tmp_path, monkeypatch):
        self.caller = tmp_path / "mini"
        self.caller.mkdir()
        (self.caller / "Auftrag.md").write_text("## Rolle\nMini: Test\n", encoding="utf-8")
        monkeypatch.chdir(self.caller)
        self.target = tmp_path / "beliebiger alter Ort"
        self.target.mkdir()
        self.zweig = "ticket/2118-test"
        self.ziele = [(self.target, self.zweig)]
        self.st = "an"
        self.state = "OPEN"
        self.ancestor = 0
        self.status = ""
        self.ignored = []
        self.calls = []
        self.effects = []
        self.entry = True
        self.branch = True
        self.repos = []
        self.rm_fehler = False
        self.branch_bleibt = False
        self.gh_fehler = False
        self.orca_fehler = False
        # E7.12f: Sitzungen je (normiertem) Ordner; Vorgabe leer = keine Sitzung, also kein
        # "arbeitet wieder". Tests, die den Fall brauchen, tragen sie hier ein. `sitzungen_folge`
        # gibt je Ordner Folge-Antworten (Lesen 1/2/3); die letzte gilt weiter.
        self.sitzungen = {}
        self.sitzungen_folge = {}
        self.weitere_zweige = set()          # E7.12f: Zweige zusaetzlicher Sammel-Ordner

    def sitzungen_im(self, ordner, selektor=(), **kwargs):
        self.calls.append(("sitzungen", str(ordner)))
        folge = self.sitzungen_folge.get(ot.norm(ordner))
        wert = folge.pop(0) if folge else self.sitzungen.get(ot.norm(ordner), [])
        if isinstance(wert, BaseException):
            raise wert
        return [dict(s) for s in wert]

    def rolle(self, cwd):
        return nachzug._rolle(cwd)

    def werkstuecke(self, nr):
        return []

    def bekannt(self, p):
        from scripts import ticket_sitzung
        return ot.Naht.bekannt(SimpleNamespace(legacy=ticket_sitzung), p)

    def stellung(self, nr):
        self.calls.append(("stellung", nr))
        return self.st, "Test-Tafel"

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.calls.append(("git", *args))
        out, code = "", 0
        if args[:2] == ("worktree", "list"):
            out = "".join(f"worktree {p}\0HEAD test\0branch refs/heads/{z}\0\0" for p, z in self.ziele)
        elif args[0] == "rev-parse":
            out = str(self.caller.parent / "bau" / ".git")
        elif args[:2] == ("fetch", "origin"):
            self.calls.append(("fetch",))
        elif args[0] == "merge-base":
            code = self.ancestor
        elif args[0] == "status":
            out = self.status
        elif args[0] == "ls-files":
            out = "\0".join(self.ignored) + "\0"
        elif args[:2] == ("branch", "--list"):
            if len(args) > 2 and args[2] in self.weitere_zweige:
                out = args[2] if self.branch else ""
            else:
                out = self.zweig if self.branch else ""
        elif args[:2] == ("branch", "-D"):
            if args[2] not in {self.zweig, *self.weitere_zweige}:
                raise AssertionError(args[2])
            self.effects.append(("git", *args))
            self.branch = False
        else:
            raise AssertionError(args)
        if code not in erlaubt:
            raise ot.Abbruch(f"git: Exit {code}")
        return SimpleNamespace(stdout=out, returncode=code)

    def gh(self, *args):
        self.calls.append(("gh", *args))
        if args[:2] == ("pr", "list"):
            return "[]"
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                + " datum=2026-12-04 art=code", "createdAt": "2026-12-04T00:00:00Z"}]})
        if args[:2] == ("issue", "view"):
            return json.dumps({"state": self.state})
        if self.gh_fehler:
            raise ot.Abbruch("gh kaputt")
        self.effects.append(("gh", *args))
        if args[:2] == ("issue", "close"):
            self.state = "CLOSED"
        if args[:2] == ("issue", "reopen"):
            self.state = "OPEN"
        return ""

    def orca(self, *args):
        self.calls.append(("orca", *args))
        if self.orca_fehler:
            raise ot.Abbruch("Orca nicht erreichbar")
        if args[:2] == ("worktree", "list"):
            entries = [{"id": "repo-id::" + str(self.target), "path": str(self.target),
                        "branch": "refs/heads/" + self.zweig, "repoId": "repo-id",
                        "childWorktreeIds": [], "parentWorktreeId": None}] if self.entry else []
            return {"worktrees": entries, "truncated": False, "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": list(self.repos)}
        assert args == ("worktree", "rm", "--worktree", "id:repo-id::" + str(self.target), "--delete-branch")
        self.effects.append(("orca", *args))
        if self.rm_fehler:
            raise ot.Abbruch("Ordner belegt")
        # Nur selbst angelegte leere Wegwerf-Ordner; kein echter orca-/git-Aufruf.
        self.target.rmdir()
        self.branch = self.branch_bleibt
        self.entry = False
        return {}

    def protokoll(self, *args):
        self.effects.append(("protokoll", *args))

    def marke(self, nr):
        self.effects.append(("marke", nr))

    def board(self):
        self.effects.append(("board",))


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Fake(tmp_path, monkeypatch)


def run(welt, *args):
    return ot.main(["ende", "--ticket", "2118", *args], naht=welt)


@pytest.fixture
def fern_ende_3202(welt, tmp_path, monkeypatch):
    """V4: kompletter Terminal-/Python-Weg, nur Orca/gh/Git sind Ersatzprogramme.

    H6: 30 s pro Ersatzprogramm (Test-Sicherungsdeckel, keine Produkt-Zeitgrenze).
    """
    ziel = tmp_path / "razer-ordner"
    ziel.mkdir()
    stand = tmp_path / "razer.json"
    programm = tmp_path / "orca_ende_ersatz.py"
    programm.write_text('''import base64
import contextlib
import io
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, REPO)
sys.path.insert(0, str(Path(REPO) / "scripts"))
from scripts import orca_ticket as ot
sys.modules["orca_ticket"] = ot
STAND = Path(STAND_PFAD)
PROGRAMM = str(Path(__file__))

def lesen():
    return json.loads(STAND.read_text(encoding="utf-8"))

def schreiben(s):
    STAND.write_text(json.dumps(s), encoding="utf-8")

def effekt(*args):
    s = lesen()
    s["effects"].append(list(args))
    if args[:2] == ("issue", "close"):
        s["state"] = "CLOSED"
    schreiben(s)

class FernNaht:
    orca = ot.Naht.orca

    def prozess(self, argv, cwd, erlaubt=(0,), zeit=None):
        # H6: jeder echte Kindprozess ist begrenzt und ohne Terminal-Eingabe.
        import subprocess
        from scripts.start_hilfe import verborgen_kwargs
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p

    def git(self, *args, cwd=None, erlaubt=(0,)):
        s = lesen()
        out, code = "", 0
        if args[:2] == ("worktree", "list"):
            if s["present"]:
                out = "worktree " + s["path"] + "\\0branch refs/heads/ticket/2118-test\\0\\0"
        elif args[0] == "merge-base":
            code = s.get("ancestor", 0)
        elif args[0] == "status":
            out = s.get("dirty", "")
        elif args[0] == "ls-files":
            out = ""
        elif args[:2] == ("branch", "--list"):
            out = "ticket/2118-test" if s["branch"] else ""
        elif args[:2] == ("branch", "-D"):
            effekt("branch", "-D", args[2])
            s = lesen()
            s["branch"] = False
            schreiben(s)
        elif args[:2] != ("fetch", "origin"):
            raise AssertionError(args)
        return SimpleNamespace(stdout=out, returncode=code)

    def gh(self, *args):
        if args[:2] == ("pr", "list"):
            return "[]"
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                + " datum=2026-12-04 art=code", "createdAt": "2026-12-04T00:00:00Z"}]})
        if args[:2] == ("issue", "view"):
            return json.dumps({"state": lesen()["state"]})
        effekt(*args)
        return ""

    def werkstuecke(self, nr):
        return []

    def stellung(self, nr):
        return lesen().get("stellung", "an"), "Test-Tafel"

    def protokoll(self, *args):
        effekt("protokoll", *args)

    def marke(self, nr):
        effekt("marke", nr)

    def board(self):
        effekt("board")

    sitzungen_im = ot.Naht.sitzungen_im
    sitzung_offen = ot.Naht.sitzung_offen

ot.ORCA_BEFEHL = (sys.executable, PROGRAMM)
ot.Naht = FernNaht
args = sys.argv[1:]
s = lesen()
if s.get("vor_ort"):
    # Aufruf aus dem transportierten Quelltext: laeuft am Razer lokal, dort ist "razer"
    # kein gekoppelter Server (echtes Orca: ok:false, Unknown Orca server in --environment).
    s["lokal_calls"].append(args)
    schreiben(s)
    if "--environment" in args:
        print(json.dumps({"ok": False, "error": {"code": "invalid_argument", "message":
              "Unknown Orca server in --environment razer: no paired Orca server is named"
              " or has id razer"}}))
        raise SystemExit(0)
else:
    s["calls"].append(args)
    schreiben(s)
    assert "--environment" in args and args[args.index("--environment") + 1] == "razer", args
modus = s["modus"]
result = {}
if modus == "offline":
    print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable"}}))
    raise SystemExit(0)
if args[:2] == ["worktree", "list"]:
    entries = ([{"id": "remote-wt", "path": s["path"], "branch": "refs/heads/ticket/2118-test",
                 "repoId": "remote-repo", "childWorktreeIds": [], "parentWorktreeId": None}]
               if s["entry"] else [])
    result = {"worktrees": entries, "truncated": modus == "truncated",
              "hostScope": {"omittedHostIds": ["other"] if modus == "omitted" else []}}
elif args[:2] == ["agent", "list"]:
    # E7.12f (h3): `wechselt`/`wechselt_unlesbar` liefern die ersten zwei Lesungen leer und erst
    # die dritte ("arbeitet" bzw. unbekannter Zustand) - so wechselt der Zustand nach
    # der Vorpruefung im Fernweg und vor `beenden` (Lesen 1).
    n = s.get("agent_list_n", 0)
    s["agent_list_n"] = n + 1
    schreiben(s)
    if modus in ("wechselt", "wechselt_unlesbar") and n >= 2:
        zustand = "working" if modus == "wechselt" else "unbekannt"
        result = {"agents": [{"orcaSessionId": "remote-session", "state": zustand,
                              "worktreeId": "remote-wt"}], "truncated": False,
                  "hostScope": {"omittedHostIds": []}}
    else:
        zustaende = {"working": "working", "done-offen": "done", "done-zu": "done"}
        agents = ([{"orcaSessionId": "remote-session", "state": zustaende[modus],
                    "worktreeId": "remote-wt"}] if modus in zustaende else [])
        result = {"agents": agents, "truncated": modus == "agent-truncated",
                  "hostScope": {"omittedHostIds": ["other"] if modus == "agent-omitted" else []}}
elif args[:2] == ["agent", "show"]:
    result = {"places": [{"kind": "chat"}] if modus == "done-offen" else []}
elif args[:2] == ["repo", "list"]:
    result = {"repos": [{"id": "remote-repo", "path": s["path"]}] if modus == "repo-root" else []}
elif args[:2] == ["worktree", "rm"]:
    assert "--delete-branch" in args
    assert args[args.index("--worktree") + 1] == "id:remote-wt"
    effekt("worktree", "rm")
    Path(s["path"]).rmdir()  # eigener leerer Test-Ordner
    s = lesen()
    s.update(present=False, entry=False, branch=s.get("branch_bleibt", False))
    schreiben(s)
elif args[:2] == ["terminal", "create"]:
    s["command"] = args[args.index("--command") + 1]
    schreiben(s)
    result = {"terminal": {"handle": "test-ende"}}
elif args[:2] == ["terminal", "read"]:
    # Fuehrt GENAU den transportierten Funktionsquelltext aus (kein vorgefertigtes Gruen).
    kodiert = re.search(r"b64decode\\(''([A-Za-z0-9+/=]+)''\\)", s["command"]).group(1)
    aus = io.StringIO()
    exitcode = 0
    s["vor_ort"] = True
    schreiben(s)
    with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(aus):
        try:
            exec(base64.b64decode(kodiert), {})
        except Exception as exc:
            print(type(exc).__name__ + ": " + str(exc))
            exitcode = 1
    s = lesen()
    s["vor_ort"] = False
    schreiben(s)
    result = {"terminal": {"tail": aus.getvalue().splitlines() + ["KS_ENDE_EXIT " + str(exitcode)],
                           "nextCursor": 1, "status": "running"}}
elif args[:2] != ["terminal", "close"]:
    raise AssertionError(args)
print(json.dumps({"ok": True, "result": result}))
'''.replace("REPO)", repr(str(ot.ROOT)) + ")")
        .replace("Path(REPO)", "Path(" + repr(str(ot.ROOT)) + ")")
        .replace("Path(STAND_PFAD)", "Path(" + repr(str(stand)) + ")"), encoding="utf-8")
    daten = {"path": str(ziel), "present": True, "entry": True, "branch": True,
             "state": "OPEN", "modus": "ok", "effects": [], "calls": [], "lokal_calls": []}
    stand.write_text(json.dumps(daten), encoding="utf-8")
    original_prozess = ot.Naht.prozess

    def prozess(argv, cwd, erlaubt=(0,), zeit=None):
        # Test-Sicherungsdeckel fuer den gesamten verschachtelten Ersatz-Lauf: 60 s.
        return original_prozess(welt, argv, cwd, erlaubt, zeit=60)

    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))
    monkeypatch.setattr(welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(welt, "orca", ot.Naht.orca.__get__(welt))

    def konfigurieren(**werte):
        daten.update(werte)
        stand.write_text(json.dumps(daten), encoding="utf-8")
        if not daten["present"]:
            ziel.rmdir()

    return SimpleNamespace(welt=welt, ziel=ziel, konfigurieren=konfigurieren,
                           lesen=lambda: json.loads(stand.read_text(encoding="utf-8")))


@pytest.mark.parametrize("vorhanden", [False, True])
def test_3202_ende_rechner_raeumt_nur_am_razer_und_schliesst(fern_ende_3202, capsys, vorhanden):
    f = fern_ende_3202
    f.konfigurieren(present=vorhanden, entry=vorhanden, branch=vorhanden)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    assert s["state"] == "CLOSED" and not f.ziel.exists()
    assert (["worktree", "rm"] in s["effects"]) is vorhanden
    assert s["effects"][-2:] == [["marke", "2118"], ["board"]]
    assert f.welt.effects == [] and f.welt.target.is_dir()
    assert all("--environment" in a and a[a.index("--environment") + 1] == "razer" for a in s["calls"])
    assert s["lokal_calls"] and all("--environment" not in a for a in s["lokal_calls"])
    assert "Ticket zu" in capsys.readouterr().out


@pytest.mark.parametrize("modus", ["done-offen", "done-zu"])
def test_3202_ende_rechner_done_sitzung_sperrt_nicht(fern_ende_3202, capsys, modus):
    """done-Sitzung (Chat offen oder zu) sperrt wie lokal nicht: Razer-Ende schliesst und raeumt."""
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    assert s["state"] == "CLOSED" and not f.ziel.exists() and ["worktree", "rm"] in s["effects"]
    assert "laeuft noch" not in capsys.readouterr().err


@pytest.mark.parametrize("modus", ["omitted", "truncated", "agent-omitted", "agent-truncated", "offline",
                                  "working", "repo-root"])
def test_3202_ende_rechner_unsicher_bricht_ohne_aenderung_ab(fern_ende_3202, capsys, modus):
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    s = f.lesen()
    assert s["state"] == "OPEN" and s["effects"] == [] and f.ziel.is_dir()
    assert f.welt.effects == []
    err = capsys.readouterr().err
    assert "ABBRUCH" in err and "Ersatz:" in err
    if modus == "offline":
        assert "remote_runtime_unavailable" in err
        assert not any(a[:2] == ["terminal", "create"] for a in s["calls"])
    if modus == "working":
        assert "Kind arbeitet wieder" in err   # Schutz liegt in beenden() wie lokal


@pytest.mark.parametrize("modus", ["wechselt", "wechselt_unlesbar"])
def test_e712f_fernweg_zustand_wechselt_nach_sitzungen_teilen(fern_ende_3202, capsys, modus):
    """Test (h3): wechselt der Zustand nach der Vorpruefung auf `working` (oder wird unlesbar),
    bricht der ferne Weg mit "Kind arbeitet wieder" bzw. "Orca-Zustand nicht bestimmbar" vor jeder
    Wirkung ab - nicht mit "Sitzung am Ordner ... laeuft noch" (Vorgabe (d))."""
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    s = f.lesen()
    assert s["effects"] == [] and s["state"] == "OPEN" and f.ziel.is_dir()
    if modus == "wechselt_unlesbar":
        assert "Orca-Zustand nicht bestimmbar" in err
    else:
        assert "Kind arbeitet wieder" in err
        assert "laeuft noch" not in err


def test_e712f_fernweg_lesungen_tragen_umgebung(fern_ende_3202):
    """Test (h2): die Lesungen des fernen Wegs tragen `--environment <umgebung>`; die Lesungen
    innerhalb von `beenden` laufen am Klon lokal (ohne `--environment`, wie bisher)."""
    f = fern_ende_3202
    f.konfigurieren(modus="ok")
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    aussen = [a for a in s["calls"] if a[:2] in (["agent", "list"], ["worktree", "list"])]
    assert aussen and all(a[a.index("--environment") + 1] == "razer" for a in aussen)
    innen = [a for a in s["lokal_calls"] if a[:2] == ["agent", "list"]]
    assert len(innen) >= 1                      # `beenden` liest den Zustand selbst
    assert all("--environment" not in a for a in s["lokal_calls"])


@pytest.mark.parametrize("werte", [{"dirty": " M wichtig.py"}, {"ancestor": 1}, {"stellung": "an"}])
def test_3202_ende_rechner_bestehende_sicherungen(fern_ende_3202, werte):
    f = fern_ende_3202
    f.konfigurieren(**werte)
    wort = [] if werte == {"stellung": "an"} else ["--hans-wort", "schliessen"]
    assert run(f.welt, "--rechner", "razer", *wort) == 1
    assert f.lesen()["effects"] == [] and f.ziel.is_dir()


def test_3202_ende_rechner_restzweig_nach_frischem_beleg(fern_ende_3202):
    f = fern_ende_3202
    f.konfigurieren(branch_bleibt=True)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    assert ["branch", "-D", "ticket/2118-test"] in f.lesen()["effects"]


def test_3202_ende_rechner_pruefen_ohne_wirkung(fern_ende_3202):
    f = fern_ende_3202
    assert run(f.welt, "--rechner", "razer", "--pruefen") == 0
    assert f.lesen()["effects"] == [] and f.ziel.is_dir()


@pytest.mark.parametrize("modus", ["omitted", "truncated", "offline"])
def test_3202_ende_rechner_fehlender_ordner_ist_kein_vollstaendigkeitsersatz(fern_ende_3202, modus):
    f = fern_ende_3202
    f.konfigurieren(present=False, entry=False, branch=False, modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    assert f.lesen()["effects"] == [] and f.lesen()["state"] == "OPEN"


@pytest.mark.parametrize("ancestor,erwartet", [(0, 0), (1, 1)])
def test_3202_ende_rechner_fehlender_ordner_restzweig(fern_ende_3202, ancestor, erwartet):
    f = fern_ende_3202
    f.konfigurieren(present=False, entry=False, branch=True, ancestor=ancestor)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == erwartet
    s = f.lesen()
    if erwartet:
        assert s["effects"] == [] and s["state"] == "OPEN"
    else:
        assert ["branch", "-D", "ticket/2118-test"] in s["effects"] and s["state"] == "CLOSED"
    assert not any(a[:2] == ["worktree", "rm"] for a in s["calls"])


def test_b6_b14_schliessen_raeumt_und_meldet_eine_zeile(welt, capsys):
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()
    assert not welt.branch and not welt.entry
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 1
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in out
    assert welt.calls.index(("fetch",)) < next(i for i, c in enumerate(welt.calls) if c[0:2] == ("git", "merge-base"))


def test_b7_ungelandet_ohne_wirkung(welt, capsys):
    welt.ancestor = 1
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "ungelandet" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"


def test_ungesichert_liste_und_keine_wirkung(welt, capsys):
    welt.status = " M wichtige.py\n?? unbekannt.txt\n"
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "wichtige.py" in capsys.readouterr().out
    assert welt.effects == []


def test_ticket_sitzung_darf_nicht(welt, capsys):
    (welt.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    assert run(welt, "--hans-wort", "ja") == 1
    assert "nur Chef oder Mini" in capsys.readouterr().err
    assert welt.calls == [] and welt.effects == []


def test_eigener_ordner_abbruch(welt, capsys):
    welt.ziele = [(welt.caller, welt.zweig)]
    assert run(welt, "--hans-wort", "ja") == 1
    assert "eigener Ordner" in capsys.readouterr().err
    assert welt.effects == []


@pytest.mark.parametrize("st,wort,loescht", [("an", "ja", True), ("aus", None, True),
                                           ("semi", None, False), ("semi", "ja", True)])
def test_b15_tafel_stellungen(welt, capsys, st, wort, loescht):
    welt.st = st
    assert run(welt, *(["--hans-wort", wort] if wort else [])) == 0
    assert welt.state == "CLOSED"
    assert welt.target.is_dir() is not loescht
    assert any(c[0] == "protokoll" for c in welt.effects) is (st != "an")
    output = capsys.readouterr()
    if not loescht:
        kommentar = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))[-1]
        assert "Ticket zu, Ordner noch da" in kommentar
        assert "semi: Loeschen braucht --hans-wort; Hans muss abhaken" in kommentar
        assert kommentar in output.err
        assert "Ticket zu · Ordner noch da" in output.out


def test_b15_an_braucht_wort_vor_fetch(welt, capsys):
    assert run(welt) == 1
    assert "Schließen braucht Hans' Wort" in capsys.readouterr().err
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)
    assert welt.effects == []


def test_b8_alle_pruefen_ohne_fetch_oder_wirkung(welt, capsys):
    welt.state = "CLOSED"
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "raeumbar · Ticket CLOSED" in out and "kein Ticket-Zweig" in out
    assert "Zusammenfassung: raeumbar 1 · raeumbar-offen 0" in out
    assert out.splitlines()[-1] == "--tickets 2118"
    assert welt.effects == [] and not any(c[0:2] == ("git", "fetch") for c in welt.calls)


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_b8_sammel_wort_raeumt_nur_gelistete(welt, capsys, stellung):
    welt.st = stellung
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "--tickets 2118"
    spaeter = welt.caller.parent / "spaeter raeumbar"
    spaeter.mkdir()
    welt.ziele.append((spaeter, "ticket/2119-spaeter"))
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    welt.calls.clear()
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    assert not welt.target.exists()
    assert spaeter.is_dir()
    assert not any(c[:2] == ("stellung", "2119") for c in welt.calls)
    assert not any(c[:4] == ("gh", "issue", "close", "2119") for c in welt.effects)
    assert len([c for c in welt.effects if c[:3] == ("orca", "worktree", "rm")]) == 1
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.effects)
    assert ("fetch",) in welt.calls


def test_b8_sammel_ohne_tickets_bricht_vor_jeder_aenderung_ab(welt, capsys):
    with pytest.raises(SystemExit) as exc:
        ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben"], naht=welt)
    assert exc.value.code == 2
    assert "verlangt --tickets" in capsys.readouterr().err
    assert welt.calls == [] and welt.effects == []
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry


@pytest.mark.parametrize("tickets", ["", "0", "-1", "2118,", "2118,fremd"])
def test_b8_ungueltige_ticketliste_ohne_wirkung(welt, tickets):
    with pytest.raises(SystemExit) as exc:
        ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", tickets], naht=welt)
    assert exc.value.code == 2
    assert welt.calls == [] and welt.effects == [] and welt.target.is_dir()


def test_b8_gelistetes_nach_fetch_ungesichert_bleibt_stehen(welt, monkeypatch, capsys):
    welt.state = "CLOSED"
    git = welt.git

    def git_mit_aenderung(*args, **kwargs):
        if args[:2] == ("fetch", "origin"):
            welt.status = " M nachtraeglich.py\n"
        return git(*args, **kwargs)

    monkeypatch.setattr(welt, "git", git_mit_aenderung)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    assert "ungesichert; bleibt stehen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "CLOSED"


def test_b8_fehlendes_gelistetes_ticket_wird_laut_uebersprungen(welt, capsys):
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2119"], naht=welt) == 0
    assert "#2119: kein registrierter Ticket-Worktree; uebersprungen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir()


def test_pruefen_an_braucht_kein_wort_und_aendert_nichts(welt):
    assert run(welt, "--pruefen") == 0
    assert welt.effects == [] and ("fetch",) not in welt.calls


@pytest.mark.parametrize("stellung", ["an", "semi"])
@pytest.mark.parametrize("sammel", [False, True])
def test_b9_ignoriertes_mit_hans_wort_vollstaendig_listen(welt, monkeypatch, capsys, stellung, sammel):
    welt.st = stellung
    if sammel:
        welt.state = "CLOSED"
    wert = welt.target / "unbekannte Datei.bin"
    wert.write_bytes(b"abc")
    welt.ignored = [wert.name]
    orca = welt.orca

    def orca_mit_testdatei(*args):
        if args[:2] == ("worktree", "rm"):
            wert.unlink()  # Ausschliesslich die selbst angelegte tmp_path-Testdatei.
        return orca(*args)

    monkeypatch.setattr(welt, "orca", orca_mit_testdatei)
    if sammel:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                        "--tickets", "2118"], naht=welt) == 0
    else:
        assert run(welt, "--hans-wort", "schliessen") == 0
    assert any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)
    assert not welt.target.exists() and not wert.exists()
    output = capsys.readouterr()
    assert "unbekannte Datei.bin (3 Bytes; unbekannt)" in output.err
    assert "1 ignorierte Dateien" in output.out


def test_b16_unbekannt_aus_schliesst_ohne_loeschen(welt, capsys):
    welt.st = "aus"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert run(welt) == 0
    assert welt.state == "CLOSED" and welt.target.is_dir()
    comment = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
    assert "fremde.bin (5 Bytes; unbekannt)" in comment[-1]
    assert "fremde.bin (5 Bytes; unbekannt)" in capsys.readouterr().err
    assert not any(c[0] == "orca" for c in welt.effects)
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]


def test_b8_aus_unbekannt_vorschau_ist_nicht_raeumbar(welt, capsys):
    welt.st = "aus"
    welt.state = "CLOSED"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "Ordner bleibt stehen" in out and ": raeumbar ·" not in out
    assert "Ticket CLOSED" in out and "fremde.bin (5 Bytes; unbekannt)" in out
    assert welt.effects == [] and ("fetch",) not in welt.calls


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_b8_b16_sammelwort_aus_unbekannt_loescht_nicht(welt, capsys, state):
    welt.st, welt.state = "aus", state
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    assert welt.state == state and welt.target.is_dir() and p.read_bytes() == b"12345"
    assert welt.branch and welt.entry
    assert not any(c[0] == "orca" for c in welt.effects)
    output = capsys.readouterr()
    if state == "OPEN":
        assert welt.effects == []
        assert "übersprungen: Ticket offen" in output.out
        return
    kommentar = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
    assert "fremde.bin (5 Bytes; unbekannt)" in kommentar[-1]
    assert any(c[0] == "protokoll" for c in welt.effects)
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ticket zu · Ordner noch da" in output.out
    assert len(output.out.splitlines()) == 1
    assert "fremde.bin (5 Bytes; unbekannt)" in output.err


def test_b16_aus_unbekannt_einzelwort_erlaubt_loeschen(welt, monkeypatch, capsys):
    welt.st = "aus"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    # Nur den externen Loescheffekt simulieren, die Freigabe bleibt echt.
    monkeypatch.setattr(Path, "rmdir", lambda self: None)
    isdir = ot.os.path.isdir
    monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
    assert run(welt, "--hans-wort", "fremde.bin mitloeschen") == 0
    assert any(c[0] == "orca" for c in welt.effects)
    assert "Ordner weg" in capsys.readouterr().out


@pytest.mark.parametrize("p,bekannt", [("regeln/MEMORY.md", True),
    ("docs/referenz/REFERENZ_Regelkarte-Uebersicht.md", True), ("scripts/regeln_lagen.json", True),
    ("_runtime/test.txt", True), ("x/__pycache__/a.pyc", True), ("Auftrag.md", True),
    ("Uebergabe.md", True), (".write.lock", True), ("plan/_runtime/test.txt", False),
    ("wertvoll.txt", False), (".opencode/node_modules/pkg/x.js", True),
    ("vendor/node_modules/pkg/x.js", False), ("web/node_modules/pkg/x.js", False),
    ("__pycache__/x.bin", True),
    ("x/.pytest_cache/v/cache", True), ("x/.ruff_cache/data", True),
    ("x/.mypy_cache/data.json", True), ("x/compiled.pyc", True),
    ("plan/_runtime/x", False), ("x/not_node_modules/data", False),
    ("x/cache.pyc.txt", False)])
def test_bekanntheit_aus_echter_legacy_liste(welt, p, bekannt):
    assert welt.bekannt(p) is bekannt


@pytest.mark.parametrize("p", ["plan/_runtime/x.pyc", "plan/_runtime/__pycache__/a.pyc",
                               "plan/_runtime/node_modules/pkg/x.js", "plan/_runtime/.pytest_cache/v",
                               "plan/_runtime/e13/.mypy_cache/data.json",
                               "plan/_runtime/regeln/MEMORY.md", "plan/_runtime/unter/Auftrag.md",
                               "plan/_runtime/.write.lock"])
def test_plan_runtime_bleibt_trotz_zusatz_ausnahmen_unbekannt(welt, p):
    """Einwand 3 (Runde 3): `plan/_runtime/**` ist unbekannt, auch wenn die Zusatz- oder
    Legacy-Liste (node_modules, .pyc, Erzeugnisse, Auftrag.md) den Pfad sonst "bekannt" saehe -
    sonst loeschte die Tafel `abschluss=aus` eine Datei darunter ohne Einzelwort (M9 offen)."""
    assert welt.bekannt(p) is False


def test_bekanntheit_grenzt_plan_runtime_praefix_scharf(welt):
    """Gegenprobe: uebersteuert wird nur `plan/_runtime` selbst und alles darunter - ein
    Nachbarpfad ohne diesen Praefix folgt weiter der normalen Regel (`x.pyc` bleibt bekannt)."""
    assert welt.bekannt("plan/_runtime") is False
    assert welt.bekannt("plan/_runtime/a.pyc") is False
    assert welt.bekannt("plan/runtime_alt/a.pyc") is True
    assert welt.bekannt("planX/_runtime/a.pyc") is True


def test_node_modules_nur_am_opencode_praefix_bekannt(welt):
    """Einwand 2 (Runde 5): nur das gemessene, vom Werkzeug erzeugte `.opencode/node_modules` ist
    bekannt (Messung 2026-11-24: 3668 Dateien je Ordner, von OpenCode beim Start installiert);
    eigene Arbeit in einem beliebigen anderen node_modules bleibt unbekannt und wuerde bei
    Tafel `abschluss=aus` ohne Einzelwort nicht geloescht."""
    assert welt.bekannt(".opencode/node_modules/x") is True
    assert welt.bekannt("x/.opencode/node_modules/y") is True
    assert welt.bekannt("node_modules/x") is False
    assert welt.bekannt("web/node_modules/x") is False


@pytest.mark.parametrize("sammel", [False, True])
def test_b16_nur_bekannte_aus_darf_loeschen(welt, monkeypatch, sammel):
    welt.st = "aus"
    if sammel:
        welt.state = "CLOSED"
    welt.ignored = ["Auftrag.md"]
    (welt.target / "Auftrag.md").write_bytes(b"x")
    monkeypatch.setattr(Path, "rmdir", lambda self: None)
    isdir = ot.os.path.isdir
    monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
    if sammel:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                        "--tickets", "2118"], naht=welt) == 0
    else:
        assert run(welt) == 0
    assert any(c[0] == "orca" for c in welt.effects)


def test_orca_ausfall_vor_schliessen_laesst_alles(welt, capsys):
    welt.orca_fehler = True
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Orca nicht erreichbar" in capsys.readouterr().err
    assert welt.effects == []


def test_ende_an_repo_wurzel_bricht_ohne_wirkung_ab(welt, capsys):
    """Befund Chef #867: `ende --ticket` an einem Ordner, der in Orca als Repo-Wurzel angemeldet
    ist, bricht vor jeder Aenderung ab - kein Schliessen, kein Raeumen."""
    welt.repos = [{"id": "wurzel-1", "path": str(welt.target), "kind": "git"}]
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert "Repo-Wurzel angemeldet (wurzel-1)" in err
    assert "erst in Orca die Repo-Anmeldung umstellen" in err
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"
    assert not any(c[0] == "stellung" for c in welt.calls)


def test_ende_fremde_repo_wurzel_blockiert_nicht(welt, capsys):
    welt.repos = [{"id": "wurzel-1", "path": "X:/ganz-anderer-ort", "kind": "git"}]
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()


def test_alle_pruefen_zeigt_orca_repo_wurzel_und_sammelt_nicht(welt, capsys):
    welt.repos = [{"id": "wurzel-1", "path": str(welt.target), "kind": "git"}]
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "orca-repo-wurzel" in out
    assert "Keine Tickets zur Raeumung; keine --tickets-Zeile" in out
    assert welt.effects == [] and welt.target.is_dir()


def test_sammellauf_repo_wurzel_laut_uebersprungen_andere_geraeumt(welt, capsys):
    wurzel = welt.caller.parent / "repo-wurzel"
    wurzel.mkdir()
    welt.repos = [{"id": "wurzel-1", "path": str(wurzel), "kind": "git"}]
    welt.ziele.insert(0, (wurzel, "ticket/2119-wurzel"))
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2119,2118"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "#2119: übersprungen: Ordner ist in Orca als Repo-Wurzel angemeldet (wurzel-1)" in out
    assert "Handgriff: erst in Orca die Repo-Anmeldung umstellen" in out
    assert wurzel.is_dir() and not welt.target.exists()
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.effects)
    rm = [c for c in welt.effects if c[:3] == ("orca", "worktree", "rm")]
    assert len(rm) == 1 and rm[0][4] == "id:repo-id::" + str(welt.target)
    assert not any("2119" in c for c in welt.calls)
    assert "#2118: Ticket zu · Ordner weg · Zweig weg" in out


@pytest.mark.parametrize("daten", [
    {}, {"repos": None}, {"repos": {}}, {"repos": "ungueltig"}, None,
    {"repos": [None]}, {"repos": [{"id": "r-1", "kind": "git"}]},
    {"repos": [{"id": "r-1", "path": None}]},
    {"repos": [{"id": "r-1", "path": ""}]},
    {"repos": [{"id": "r-1", "path": 42}]},
    {"repos": [{"path": "irgendein-ort"}]},
])
@pytest.mark.parametrize("modus", ["repo_id", "ende", "sammel"])
def test_unlesbare_repo_liste_bricht_ohne_wirkung_ab(welt, monkeypatch, capsys, daten, modus):
    """Absichtlich fehlerhafte Orca-Antworten; kein stilles Freigeben durch leere Listen."""
    orca = welt.orca
    monkeypatch.setattr(welt, "orca", lambda *a: daten if a == ("repo", "list") else orca(*a))
    if modus == "repo_id":
        haupt = welt.caller
        welt.legacy = SimpleNamespace(wurzeln=SimpleNamespace(DEFAULT_MAIN_ROOT=str(haupt)))
        git = welt.git
        monkeypatch.setattr(welt, "git", lambda *a, **k:
                            SimpleNamespace(stdout=str(haupt / ".git")) if a[0] == "rev-parse"
                            else git(*a, **k))
        with pytest.raises(ot.Abbruch, match="Orca-Repo-Liste unlesbar"):
            ot.Naht.repo_id(welt)
    else:
        args = (["--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118"]
                if modus == "sammel" else ["--ticket", "2118", "--hans-wort", "ja"])
        assert ot.main(["ende", *args], naht=welt) == 1
        assert "Orca-Repo-Liste unlesbar" in capsys.readouterr().err
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"
    assert not any(c[0] == "stellung" for c in welt.calls)


@pytest.mark.parametrize("huelle", [True, False])
def test_gueltige_leere_repo_liste_bleibt_erlaubt(welt, monkeypatch, huelle):
    monkeypatch.setattr(welt, "orca", lambda *a: {"repos": []} if huelle else [])
    assert ot.orca_repo_wurzeln(welt) == {}


def test_rm_fehler_zwischenstand_und_wiederholbar(welt, capsys):
    welt.rm_fehler = True
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Ticket zu · Ordner unklar (Loeschung angefordert)" in capsys.readouterr().err
    welt.rm_fehler = False
    assert run(welt, "--hans-wort", "ja") == 0
    assert len([c for c in welt.effects if c[:3] == ("gh", "issue", "close")]) == 1


def test_zweig_rest_wird_nach_sicherung_1_entfernt(welt, capsys):
    welt.branch_bleibt = True
    assert run(welt, "--hans-wort", "ja") == 0
    assert ("git", "branch", "-D", welt.zweig) in welt.effects
    assert not welt.branch
    assert "Ordner weg · Zweig weg" in capsys.readouterr().out
    loeschindex = welt.calls.index(("git", "branch", "-D", welt.zweig))
    assert welt.calls[loeschindex - 1] == ("git", "merge-base", "--is-ancestor", welt.zweig, "origin/main")
    assert welt.calls[loeschindex + 1] == ("git", "branch", "--list", welt.zweig)


@pytest.mark.parametrize("lesend", [False, True])
def test_wiederholung_mit_zweig_rest(welt, capsys, lesend):
    welt.ziele = []
    welt.state, welt.entry = "CLOSED", False
    assert run(welt, *(["--pruefen"] if lesend else ["--hans-wort", "ja"])) == 0
    output = capsys.readouterr()
    if lesend:
        assert welt.branch and welt.effects == []
        assert ("fetch",) not in welt.calls
        assert "Zweig noch da" in output.out
    else:
        assert not welt.branch
        assert ("git", "branch", "-D", welt.zweig) in welt.effects
        assert "Zweig weg" in output.out
        assert welt.calls.index(("fetch",)) < welt.calls.index(("git", "branch", "-D", welt.zweig))


def test_zweig_rest_ohne_main_beleg_bleibt_mit_handgriff(welt, capsys):
    welt.ziele = []
    welt.state, welt.entry, welt.ancestor = "CLOSED", False, 1
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.branch and welt.effects == []
    err = capsys.readouterr().err
    assert "kein Beleg 'in origin/main'" in err
    assert f"git merge-base --is-ancestor {welt.zweig} origin/main" in err
    assert f"nur nach Exit 0: git branch -D {welt.zweig}" in err


def test_zweig_rest_nach_loeschung_ohne_erneuten_beleg_bleibt(welt, monkeypatch, capsys):
    welt.branch_bleibt = True
    orca = welt.orca

    def nach_rm_kein_beleg(*args):
        result = orca(*args)
        if args[:2] == ("worktree", "rm"):
            welt.ancestor = 1
        return result

    monkeypatch.setattr(welt, "orca", nach_rm_kein_beleg)
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.branch and not welt.target.exists()
    assert ("git", "branch", "-D", welt.zweig) not in welt.calls
    assert "kein Beleg 'in origin/main'" in capsys.readouterr().err


def test_zweig_rest_nach_branch_d_muss_wirklich_weg_sein(welt, monkeypatch, capsys):
    welt.branch_bleibt = True
    git = welt.git

    def bleibt(*args, **kwargs):
        result = git(*args, **kwargs)
        if args[:2] == ("branch", "-D"):
            welt.branch = True
        return result

    monkeypatch.setattr(welt, "git", bleibt)
    assert run(welt, "--hans-wort", "ja") == 1
    assert "nach git branch -D noch da" in capsys.readouterr().err


def test_git_fehler_nicht_ungelandet_oder_erfolg(welt, capsys):
    welt.ancestor = 128
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Exit 128" in capsys.readouterr().err
    assert welt.effects == []


def test_gh_repo_bindung_ueber_legacy_naht(monkeypatch):
    n = ot.Naht()
    calls = []

    def gh(*args):
        calls.append(args)
        if args[:2] == ("repo", "view"):
            return '{"nameWithOwner":"owner/bau"}'
        return ""

    monkeypatch.setattr(n, "_gh_original", gh)
    n.gh("issue", "close", "2118", "--comment", "ja")
    n.gh("issue", "comment", "2118", "--body", "Liste")
    assert calls[1][-2:] == ("--repo", "owner/bau")
    assert calls[2][-2:] == ("--repo", "owner/bau")


def test_importierte_marke_laueft_durch_naht(monkeypatch):
    n = ot.Naht()
    calls = []
    monkeypatch.setattr(n, "gh", lambda *a: calls.append(a) or "")
    n.marke("2118")
    assert calls == [("issue", "edit", "2118", "--remove-label", "laeuft")]


@pytest.mark.parametrize("nachzug", [False, True])
def test_board_echter_aufrufpfad_ohne_repo_flag(welt, monkeypatch, capsys, nachzug):
    """Nur die gh-Systemgrenze ersetzen, Project-Lesung und Mutation echt fahren.

    Wartet-/Zu-Hans-Abgleiche sind getrennte Workflows, nicht dieser Regressionstest.
    Beide Ende-Pfade muessen nach dem Board-Nachzug genau eine Ergebniszeile liefern.
    """
    n = ot.Naht()
    board = n.legacy.board_abgleich
    monkeypatch.delenv(board.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(n.legacy, "_wartet_abgleich", lambda: None)
    monkeypatch.setattr(n.legacy, "_zu_hans_abgleich", lambda: None)
    calls = []

    def gh(*args):
        calls.append(args)
        assert args[:2] == ("api", "graphql")
        assert "--repo" not in args
        if "query=" + board.QUERY_FELD in args:
            assert "org=" + board.ORGANISATION in args
            assert "nr=" + str(board.PROJEKT_NR) in args
            project = {"id": "project", "field": {"id": "status", "options": [
                {"name": board.FERTIG, "id": "done"}]}}
        elif "query=" + board.QUERY_ITEMS in args:
            project = {"items": {"pageInfo": {"hasNextPage": False}, "nodes": [{
                "id": "item", "isArchived": False, "fieldValueByName": None,
                "content": {"__typename": "Issue", "number": 2118, "state": "CLOSED",
                            "labels": {"nodes": []}, "blockedBy": {"nodes": []}},
            }]}}
        else:
            assert "query=" + board.MUTATION in args
            assert "p=project" in args and "i=item" in args
            assert "f=status" in args and "o=done" in args
            return json.dumps({"data": {"updateProjectV2ItemFieldValue": {
                "projectV2Item": {"id": "item"}}}})
        return json.dumps({"data": {"organization": {"projectV2": project}}})

    monkeypatch.setattr(n, "_gh_original", gh)
    monkeypatch.setattr(welt, "board", n.board)
    if nachzug:
        welt.ziele = []
        welt.state, welt.branch, welt.entry = "CLOSED", False, False
    assert run(welt, "--hans-wort", "schliessen") == 0
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 1
    assert "Ticket zu" in output.out
    assert not output.err
    assert len(calls) == 3
    assert "query=" + board.MUTATION in calls[-1]


def test_importierter_nachzug_fehler_wird_warnung(monkeypatch):
    n = ot.Naht()

    def fehler(*a):
        raise ot.Abbruch("gh Fehler")

    monkeypatch.setattr(n, "gh", fehler)
    meldung = n.marke("2118")
    assert "WARNUNG: Marke" in meldung and "gh Fehler" in meldung


def test_orca_json_error_auch_bei_exit_null(monkeypatch):
    n = ot.Naht()
    monkeypatch.setattr(n, "prozess", lambda *a: SimpleNamespace(stdout='{"ok":false,"error":"kaputt"}'))
    with pytest.raises(ot.Abbruch, match="kaputt"):
        n.orca("worktree", "list")


def test_truncated_ist_blocker(welt, monkeypatch):
    monkeypatch.setattr(welt, "orca", lambda *a: {"truncated": True})
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.effects == []


# Nachzug E7.11h (2026-11-29): `ende` brach ab, solange ein zweiter Orca-Rechner gekoppelt ist
# (`hostScope.omittedHostIds` ist laut `orca agent list --help` der Normalfall). Das Raeumen
# uebergeht den ausgelassenen Fremdhost nur je zu raeumendem Ordner: der Ordner ist lokal
# (`hostId: local`, Beleg `orca worktree list --environment razer --json` 2026-11-29: dort
# genau 1 Worktree unter C:\Users\<Name> - Fremdhosts arbeiten nicht in lokalen G:-Ordnern),  # benutzerpfad-ok: Beleg-Kommentar, reiner Text
# gekuerzte Listen und fehlender Beleg brechen vor jeder Wirkung ab.

def orca_mit_fremdhost(welt, host_id, *, doppelt=False, truncated=False):
    """Gekoppelter Fremdhost in der Worktree-Liste; die Eintraege tragen die gegebene hostId.
    `doppelt` listet den Steuer-Ordner zweimal, `truncated` kuerzt die Liste."""
    orca = welt.orca

    def mit_host(*args):
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            if truncated:
                daten["truncated"] = True
            if doppelt and daten["worktrees"]:
                daten["worktrees"].append(dict(daten["worktrees"][0]))
            for e in daten["worktrees"]:
                e["hostId"] = host_id
        return daten

    return mit_host


def test_ende_ausgelassener_host_raeumt_lokal_belegten_ordner(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local"))
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert not welt.target.is_dir() and not welt.branch and not welt.entry
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in capsys.readouterr().out


@pytest.mark.parametrize("fall", ["ordner-fehlt", "hostId-fremd", "doppelt", "truncated"])
def test_ende_ausgelassener_host_ohne_beleg_bricht_vor_wirkung_ab(welt, monkeypatch, capsys, fall):
    if fall == "ordner-fehlt":
        welt.target.rmdir()
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local"))
    elif fall == "hostId-fremd":
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "fremder-host"))
    elif fall == "doppelt":
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local", doppelt=True))
    else:
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local", truncated=True))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "unvollstaendig" in err
    assert "Liegt der Ordner am Razer? Dann `ende --ticket <nr> --rechner razer`." in err
    # Abbruch ohne Loeschung und ohne Schliessen.
    assert welt.effects == [] and welt.state == "OPEN" and welt.branch


def test_ende_sammel_beleg_je_ordner_nicht_einmal_fuer_alle(welt, monkeypatch, capsys):
    """Sammel-Lauf: jeder zu raeumende Ordner belegt sich selbst lokal; nur ein Beleg fuer
    alle Ordner gaebe es nicht (Nachzug 2026-11-29)."""
    zweiter_ort = welt.caller.parent / "zweites"
    zweiter_ort.mkdir()
    zweites = Fake(zweiter_ort, monkeypatch)
    welt.state = zweites.state = "CLOSED"
    zweites.zweig = "ticket/2119-test"
    welt.ziele.append((zweites.target, zweites.zweig))
    orca, git, gh = welt.orca, welt.git, welt.gh

    def beide_git(*args, **kwargs):
        if kwargs.get("cwd") == zweites.target or zweites.zweig in args:
            return zweites.git(*args, **kwargs)
        return git(*args, **kwargs)

    def beide_orca(*args):
        if args[:2] == ("worktree", "list"):
            daten = orca(*args)
            daten["worktrees"] += zweites.orca(*args)["worktrees"]
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            for e in daten["worktrees"]:
                e["hostId"] = "local"
            return daten
        if args[:2] == ("repo", "list"):
            return orca(*args)
        return zweites.orca(*args) if args[3].endswith(str(zweites.target)) else orca(*args)

    monkeypatch.setattr(welt, "git", beide_git)
    monkeypatch.setattr(welt, "gh", lambda *a: zweites.gh(*a) if "2119" in a else gh(*a))
    monkeypatch.setattr(welt, "orca", beide_orca)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118,2119"], naht=welt) == 0
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 2
    for nr in ("2118", "2119"):
        zeile = next(z for z in out.splitlines() if z.startswith(f"#{nr}:"))
        assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in zeile
    assert not welt.target.exists() and not zweites.target.exists()


def test_schon_zu_verlangt_bei_an_weiter_wort(welt):
    welt.state = "CLOSED"
    assert run(welt) == 1
    assert welt.effects == []


def test_fehler_nach_rm_kann_marken_nachziehen(welt, monkeypatch, capsys):
    def fehler(nr):
        raise ot.Abbruch("Marke nicht entfernt")

    monkeypatch.setattr(welt, "marke", fehler)
    assert run(welt, "--hans-wort", "ja") == 0
    output = capsys.readouterr()
    assert "Ticket zu · Ordner weg" in output.out
    assert "WARNUNG" in output.out and "Marke nicht entfernt" in output.out
    assert ("board",) in welt.effects
    welt.ziele = []
    monkeypatch.setattr(welt, "marke", lambda nr: welt.effects.append(("marke", nr)))
    assert run(welt, "--hans-wort", "ja") == 0
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ordner nicht registriert" in capsys.readouterr().out


@pytest.mark.parametrize("fehlerart", ["stderr", "systemexit", "abbruch"])
def test_board_warnung_nach_loeschung_sammellauf_geht_weiter(welt, monkeypatch, capsys, fehlerart):
    """Echter Sammel-Ablauf; nur GitHub/Orca/Git-Effekte sind ersetzt."""
    zweiter_ort = welt.caller.parent / "zweites"
    zweiter_ort.mkdir()
    zweites = Fake(zweiter_ort, monkeypatch)
    welt.state = zweites.state = "CLOSED"
    zweites.zweig = "ticket/2119-test"
    welt.ziele.append((zweites.target, zweites.zweig))
    n = ot.Naht()
    board = n.legacy.board_abgleich
    monkeypatch.delenv(board.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(n.legacy, "_wartet_abgleich", lambda: None)
    monkeypatch.setattr(n.legacy, "_zu_hans_abgleich", lambda: None)

    def gh_fehler(*args):
        raise SystemExit("Board offline")

    monkeypatch.setattr(n, "_gh_original", gh_fehler)

    def board_fehler():
        if fehlerart == "stderr":
            return n.board()  # Echte Legacy-Warnung bei gh-SystemExit.
        if fehlerart == "systemexit":
            raise SystemExit("Board offline")
        raise ot.Abbruch("Board offline")

    monkeypatch.setattr(welt, "board", board_fehler)
    git, gh, orca = welt.git, welt.gh, welt.orca
    def beide_git(*args, **kwargs):
        if kwargs.get("cwd") == zweites.target or zweites.zweig in args:
            return zweites.git(*args, **kwargs)
        return git(*args, **kwargs)

    monkeypatch.setattr(welt, "git", beide_git)
    monkeypatch.setattr(welt, "gh", lambda *a: zweites.gh(*a) if "2119" in a else gh(*a))

    def beide_orca(*args):
        if args[:2] == ("worktree", "list"):
            result = orca(*args)
            result["worktrees"] += zweites.orca(*args)["worktrees"]
            return result
        if args[:2] == ("repo", "list"):
            return orca(*args)
        return zweites.orca(*args) if args[3].endswith(str(zweites.target)) else orca(*args)

    monkeypatch.setattr(welt, "orca", beide_orca)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118,2119"], naht=welt) == 0
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 2
    for nr in ("2118", "2119"):
        zeile = next(z for z in output.out.splitlines() if z.startswith(f"#{nr}:"))
        assert "Ticket zu · Ordner weg · Zweig weg" in zeile
        assert "WARNUNG" in zeile and "Board offline" in zeile
        assert "Wert: Exit 0; Quelle: Legacy-Abschluss-Nachzug" in zeile
        assert "Konsequenz:" in zeile and "Sammel-Lauf geht weiter" in zeile
    assert not welt.target.exists() and not zweites.target.exists()
    # Einwand 5: der wirkende Sammel-Lauf meldet je Ordner Fortschritt und Urteil auf stderr.
    err_zeilen = output.err.splitlines()
    assert len(err_zeilen) == 4
    assert "[1/2] pruefe" in err_zeilen[0] and "[2/2] pruefe" in err_zeilen[2]
    assert err_zeilen[1].endswith(" s)") and err_zeilen[3].endswith(" s)")


def test_fehlender_worktree_ist_keine_freigabe_fuer_offenes_ticket(welt):
    welt.ziele = []
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.effects == []


def test_chef_ist_erlaubter_delegator(welt):
    (welt.caller / "Auftrag.md").write_text("## Rolle\nChef: Test\n", encoding="utf-8")
    assert run(welt, "--hans-wort", "ja") == 0


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_fremdwerkstueck_wird_nicht_per_sammelwort_geraeumt(welt, capsys, state):
    welt.state = state
    welt.ziele = [(welt.target, "ticket/1831-fremd")]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "1831"], naht=welt) == 0
    output = capsys.readouterr()
    assert "Fremd-Werkstueck" in output.out + output.err
    if state == "OPEN":
        assert "übersprungen: Ticket offen" in output.out
    assert welt.effects == []


def test_echte_tafel_lesung_und_protokoll_repo_gebunden(monkeypatch):
    n = ot.Naht()
    calls = []

    def gh(*args, zeit=None):
        calls.append((args, zeit))
        if args[:2] == ("repo", "view"):
            return '{"nameWithOwner":"owner/bau"}'
        if args[:2] == ("issue", "view"):
            return '{"body":"","comments":[]}'
        return "https://github.com/owner/bau/issues/2118#issuecomment-1"

    monkeypatch.setattr(n, "_gh_original", gh)
    assert n.stellung("2118")[0] == "an"
    n.protokoll("2118", "semi", "Test")
    assert any(a[:2] == ("issue", "comment") for a, _ in calls)
    assert all(a[-2:] == ("--repo", "owner/bau") for a, _ in calls if a[0] == "issue")
    assert all(t == n.tafel.LESE_ZEIT for a, t in calls if a[:2] == ("issue", "view"))


@pytest.mark.parametrize("st", ["an", "semi", "aus"])
def test_sammellauf_offenes_ticket_nie_schliessen_oder_loeschen(welt, capsys, st):
    welt.st = st
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    out = capsys.readouterr().out
    assert 'übersprungen: Ticket offen — Einzel-Wort nötig: ' in out
    assert 'python scripts/orca_ticket.py ende --ticket 2118 --hans-wort "…"' in out
    assert welt.effects == [] and welt.state == "OPEN"
    assert welt.target.is_dir() and welt.branch and welt.entry
    assert ("fetch",) not in welt.calls


def test_sammel_vorschau_raeumbar_offen_getrennt(welt, capsys):
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "raeumbar-offen · Ticket OPEN" in out
    assert "Arbeit in main, Ticket offen" in out
    assert "Zusammenfassung: raeumbar 0 · raeumbar-offen 1" in out
    assert "--tickets 2118" not in out
    assert welt.effects == [] and ("fetch",) not in welt.calls


def test_sammel_frisch_wieder_offen_bleibt_stehen(welt, monkeypatch, capsys):
    welt.state = "CLOSED"
    gh = welt.gh
    lesungen = 0

    def wieder_offen(*args):
        nonlocal lesungen
        if args[:2] == ("issue", "view"):
            lesungen += 1
            if lesungen == 2:
                welt.state = "OPEN"
        return gh(*args)

    monkeypatch.setattr(welt, "gh", wieder_offen)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    assert "übersprungen: Ticket offen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"


def test_beenden_sammel_offen_auch_bei_altem_raeumbar_befund(welt):
    b = ot.Befund(ot.Ziel(welt.target, welt.zweig), "raeumbar", "OPEN", "an", "Test")
    assert "übersprungen: Ticket offen" in ot.beenden(welt, b, "ja", sammel=True)
    assert welt.calls == [] and welt.effects == [] and welt.target.is_dir()


@pytest.mark.parametrize("modus", ["vorschau", "stehenlassen", "loeschen"])
def test_unbekannte_gruppierung_im_echten_ablauf(welt, monkeypatch, capsys, modus):
    """Gruppierung erreicht Vorschau, stderr vor Loeschen und Ticket-Kommentar;
    vollstaendige Dateiliste bleibt erhalten. Nur externe Loescheffekte ersetzt.
    """
    welt.st = "aus"
    welt.ignored = [f"g{i}/unter/tief/x.bin" for i in range(10)]
    welt.ignored += ["g9/unter/zweite.bin", "wurzel.bin", ".opencode/node_modules/p/x.js"]
    for i, pfad in enumerate(welt.ignored):
        p = welt.target / pfad
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("wb") as f:
            f.truncate((i + 1) * 1_000_000)
    if modus == "vorschau":
        assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    elif modus == "stehenlassen":
        assert run(welt) == 0
    else:
        monkeypatch.setattr(Path, "rmdir", lambda self: None)
        isdir = ot.os.path.isdir
        monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
        assert run(welt, "--hans-wort", "ja") == 0
    output = capsys.readouterr()
    text = output.out if modus == "vorschau" else output.err
    gruppen = text.split("MB = 1 000 000 Bytes):\n", 1)[1].splitlines()[:9]
    assert gruppen == ["g9/unter: 2 Dateien, 21.000 MB", ".: 1 Dateien, 12.000 MB",
                       "g8/unter: 1 Dateien, 9.000 MB", "g7/unter: 1 Dateien, 8.000 MB",
                       "g6/unter: 1 Dateien, 7.000 MB", "g5/unter: 1 Dateien, 6.000 MB",
                       "g4/unter: 1 Dateien, 5.000 MB", "g3/unter: 1 Dateien, 4.000 MB",
                       "übrige: 3 Dateien, 6.000 MB"]
    for pfad in welt.ignored:
        assert pfad + " (" in text
    if modus == "stehenlassen":
        kommentar = next(c[-1] for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
        assert "\n".join(gruppen) in kommentar
        assert all(p + " (" in kommentar for p in welt.ignored)
    elif modus == "vorschau":
        assert welt.effects == []
    else:
        assert any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)


# --- E7.10d: `auf` (Ticket-Start nur ueber Orca), ausschliesslich ersetzte Naht ---------------------------------

class FakeAuf(Fake):
    """Fake-Naht fuer `auf`; `log` haelt die Reihenfolge aller Wirkungen."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "sess-mini-1")
        self.basis_dir = tmp_path / "worktrees"
        self.ziele = []
        self.log = []
        self.projekt_name = None
        self.create_ort = None
        self.create_fehler = self.launch_fehler = False
        self.repo_fehler = False
        self.marke_fehler = self.board_fehler = self.list_fehler = False
        self.laufende = []
        self.offen = {}
        # SYS-TICKET-DOPPEL-01: offene Tickets fuer die Treffersuche (`gh issue list`); Vorgabe leer =
        # kein Treffer. Die Suche liest nur und schreibt nichts ins `log` (nur wie bisher in `calls`).
        self.offene_liste = []
        self.orca_liste_leer = False
        self.orca_liste_gekuerzt = False
        # E7.11a: die startende Sitzung und ihr Worktree, Feldform aus e7_10_f9_pull_probe.json.
        from scripts import set_schalter
        self.starter_wt = "repo-uuid::" + set_schalter.TICKET_DACH + "872"
        self.starter_agenten = [{"orcaSessionId": "fremd", "worktreeId": "repo-uuid::X:/anderswo"},
                                {"orcaSessionId": "sess-mini-1", "worktreeId": self.starter_wt}]
        self.starter_eintraege = [{"id": self.starter_wt, "path": str(self.caller),
                                   "branch": "refs/heads/ticket/872-mini"}]
        self.agenten_gekuerzt = False
        # E7.12-0: die acht IDs aus M25 (`orca agent installed --json`, 2026-11-28).
        self.installierte = [{"id": i, "name": i.title(), "default": i == "claude"} for i in (
            "claude", "codex", "opencode", "pi", "antigravity", "kimi", "hermes", "copilot")]
        self.installed_antwort = None       # None: die Liste oben; sonst die rohe Antwort
        # E7.12-0: `outcome.kind` der Launch-Antwort; `launch_ohne_outcome` laesst das Feld weg
        # (M25: "The result says which (`outcome.kind`) and why (`receipt.detail`)").
        self.launch_outcome = "chat"
        self.launch_ohne_outcome = False
        self.launch_receipt = None
        self.issue = {"number": "2700", "title": "Neuer Bau Test", "body": "Ziel X", "state": "OPEN",
                      "url": "https://github.com/o/r/issues/2700", "labels": []}
        # `_auftrag_offen` liest den `info/exclude`-Pfad ueber das Legacy-`git`; hier nur der Pfad
        # ohne echten Git-Aufruf (tmp-Ordner ist kein Repo).
        from scripts import ticket_sitzung
        self.legacy = ticket_sitzung
        monkeypatch.setattr(ticket_sitzung, "git",
                            lambda *a, cwd=None, check=True, **k:
                            SimpleNamespace(stdout=str(Path(cwd) / ".git" / "info" / "exclude"),
                                            returncode=0))

    def gh(self, *args):
        """SYS-TICKET-DOPPEL-01: `issue list` fuer die Treffersuche liefert `offene_liste` als JSON und ist
        eine reine Lesung (nur `calls`, kein `log`, kein `effects`)."""
        if args[:2] == ("issue", "list"):
            self.calls.append(("gh", *args))
            return json.dumps(self.offene_liste)
        return super().gh(*args)

    def ticket_holen(self, nr, titel, ziel, dringlichkeit, projekt, eltern=None):
        eintrag = ("ticket", nr, titel, ziel, dringlichkeit)
        if eltern is not None:
            eintrag += (("eltern", eltern),)
        self.log.append(eintrag)
        if nr:
            return dict(self.issue)
        return dict(self.issue, number="2701", title=titel, body=ziel or "")

    def projekt(self, issue):
        return self.projekt_name

    def kurzname(self, titel):
        from scripts import ticket_sitzung
        return ticket_sitzung.kurzname(titel)

    def basis(self):
        return self.basis_dir

    def repo_id(self):
        if self.repo_fehler:
            raise ot.Abbruch("Orca kennt den Hauptordner 0-mal (erwartet: 1)")
        return "repo-1"

    def auftrag_offen(self, ordner, nr):
        from scripts import ticket_sitzung
        return ticket_sitzung._auftrag_offen(Path(ordner), nr)

    def auftrag_schreiben(self, ordner, issue, rolle):
        """Einwand 5: laeuft ueber die ECHTE Naht-Huelle `Naht.auftrag_schreiben`, damit ein
        Produktionsfehler (z. B. ein Vertrauens-Aufruf) diesen Test rot macht."""
        self.log.append(("auftrag", rolle))
        ot.Naht.auftrag_schreiben(self, ordner, issue, rolle)

    def rolle_setzen(self, ordner, nr, rolle):
        from scripts import ticket_sitzung
        self.log.append(("rolle", str(nr), rolle))
        ticket_sitzung._rolle_setzen(Path(ordner), nr, rolle)

    def starter_setzen(self, datei, sitzung):
        """Einwand 1 (Runde 5): die Starter-Zeile ist eine Wirkung und steht im Reihenfolge-Log."""
        self.log.append(("starter",))
        ot.starter_setzen(datei, sitzung)

    def starter_ticket_setzen(self, datei, nummer):
        self.log.append(("starter-ticket", nummer))
        ot.starter_ticket_setzen(datei, nummer)

    def sitzungen_im(self, ordner):
        self.log.append(("sitzungen", str(ordner)))
        if self.list_fehler:
            raise ot.Abbruch("Orca-Sitzungsliste unvollstaendig; kein Launch auf ungepruefter Grundlage")
        return list(self.laufende)

    def sitzung_offen(self, sitzung):
        """Fake: `offen` sagt je Id, ob der Chat offen ist (Vorgabe offen: Messung 2026-11-24 zeigt
        fuer jede von `agent list` gefuehrte Sitzung genau einen Ort); ein Eintrag False heisst
        geschlossen und damit nicht mehr erreichbar."""
        self.log.append(("offen?", str(sitzung)))
        return self.offen.get(str(sitzung), True)

    def marke_setzen(self, nr):
        self.log.append(("marke", nr))
        return "gh kaputt" if self.marke_fehler else ""

    def board(self):
        self.log.append(("board",))
        return "Board offline" if self.board_fehler else ""

    def orca(self, *args):
        self.log.append(("orca", *args))
        if args == ("agent", "installed"):
            return ({"agents": [dict(a) for a in self.installierte]}
                    if self.installed_antwort is None else self.installed_antwort)
        if args == ("agent", "list"):
            return {"agents": list(self.starter_agenten), "truncated": self.agenten_gekuerzt,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("worktree", "list"):
            if self.orca_liste_gekuerzt:
                return {"worktrees": [], "truncated": True, "hostScope": {"omittedHostIds": []}}
            tickets = [] if self.orca_liste_leer else [
                {"id": "r::" + str(p), "path": str(p), "branch": "refs/heads/" + z} for p, z in self.ziele]
            return {"worktrees": self.starter_eintraege + tickets, "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("worktree", "create"):
            if self.create_fehler:
                raise ot.Abbruch("Orca kaputt")
            ordner = self.create_ort or self.basis_dir / args[args.index("--name") + 1]
            ordner.mkdir(parents=True)
            self.ziele.append((ordner, args[args.index("--branch") + 1]))
            return {"worktree": {"path": str(ordner)}}
        # E7.12l: der erfolgreiche Launch bekommt genau diesen neuen Chat-Namen.
        if args[:2] == ("chat", "rename"):
            assert args == ("chat", "rename", "--session", "neu-1", "--name",
                            self.launch_name)
            return {"ok": True}
        assert args[:2] == ("agent", "launch")
        auftrag = Path(args[args.index("--worktree") + 1][5:]) / "Auftrag.md"
        # E7.10c: Auftrag.md samt Starter-Zeile liegt vor dem Erwachen der Sitzung.
        assert "Starter: orca_session_id:" in auftrag.read_text(encoding="utf-8")
        if self.launch_fehler:
            raise ot.Abbruch("Start abgelehnt")
        self.launch_name = args[args.index("--prompt") + 1].split("\n", 1)[0]
        antwort = {"sessionId": "neu-1"}
        if not self.launch_ohne_outcome:
            antwort["outcome"] = {"kind": self.launch_outcome}
        if self.launch_receipt is not None:
            antwort["receipt"] = {"detail": self.launch_receipt}
        return antwort


@pytest.mark.parametrize("argumente", [
    ["--starter", "orca_session_id:mini"], ["--ohne-start"],
    ["--starter", "kaputt", "--ohne-start"],
    ["--rechner", "razer", "--starter", "orca_session_id:mini", "--ohne-start"],
    ["--rechner", "razer", "--ohne-start"],
    ["--rechner", ""], ["--starter", "", "--ohne-start"], ["--starter", ""],
    ["--rechner", "razer", "--titel", "Nicht anlegen"],
    ["--rechner", "razer", "--model", "ein-modell"],
    ["--rechner", "razer", "--agent", "opencode"],
])
def test_3202_argument_regeln_vor_wirkung(auf_welt, argumente):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", *argumente], naht=auf_welt)
    assert exc.value.code == 2
    assert auf_welt.log == [] and auf_welt.effects == []


def test_3202_fern_anlage_ohne_start(auf_welt, monkeypatch, capsys):
    w = auf_welt
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    def verboten(*a, **k):
        pytest.fail("Fern-Anlage darf weder Eltern-Sitzung noch Starter-Nummer ermitteln")
    monkeypatch.setattr(ot, "eltern_selektor", verboten)
    monkeypatch.setattr(ot, "starter_nummer", verboten)
    original_git = w.git
    def git(*a, **kw):
        if a == ("rev-parse", "--show-toplevel"):
            assert kw["cwd"] == Path.cwd()
            return SimpleNamespace(stdout=str(w.caller))
        return original_git(*a, **kw)
    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:mini-fern", "--ohne-start"], naht=w) == 0
    ordner = w.basis_dir / "2700"
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter: orca_session_id:mini-fern\n" in text
    assert "\nMeldeweg: worker\n" in text
    assert capsys.readouterr().out.splitlines()[-1] == f"Ticket-Ordner: {ordner.resolve()}"
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--parent-worktree") + 1] == "path:" + str(w.caller)
    assert not orca_calls(w, "agent", "launch")
    assert ("marke", "2700") in w.log and ("board",) in w.log
    assert [c for c in w.log if c[0] == "starter-ticket"] == [("starter-ticket", None)]


def test_3202_laufende_worker_sitzung_behaelt_auftrag(auf_welt, capsys):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text = datei.read_text(encoding="utf-8").replace(
        "Starter: orca_session_id:sess-mini-1", "Starter: orca_session_id:urspruenglicher-mini")
    text += "Meldeweg: worker\n"
    datei.write_text(text, encoding="utf-8")
    vorher = datei.read_bytes()
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    argumente = ["--starter", "orca_session_id:anderer-mini", "--ohne-start", "--rolle", "mini"]
    assert ot.main(["auf", "2700", *argumente], naht=w) == 1
    assert datei.read_bytes() == vorher
    assert len(orca_calls(w, "agent", "launch")) == 1
    capture = capsys.readouterr()
    assert "ist erreichbar (working)" in capture.out + capture.err
    assert "Ticket-Ordner:" not in capture.out


def test_3202_worker_bestandsordner_entfernt_starter_ticket(auf_welt, monkeypatch, capsys):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    assert "Starter-Ticket: #872\n" in datei.read_text(encoding="utf-8")
    capsys.readouterr()
    original_git = w.git
    def git(*a, **kw):
        if a == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original_git(*a, **kw)
    monkeypatch.setattr(w, "git", git)
    def verboten(*a, **kw):
        pytest.fail("Worker darf keine Eltern-/Starter-Nummer abfragen")
    monkeypatch.setattr(ot, "eltern_selektor", verboten)
    monkeypatch.setattr(ot, "starter_nummer", verboten)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:fern-mini", "--ohne-start"], naht=w) == 0
    text = datei.read_text(encoding="utf-8")
    assert "Starter-Ticket:" not in text
    assert "Starter: orca_session_id:fern-mini\n" in text and "Meldeweg: worker\n" in text
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert capsys.readouterr().out.splitlines()[-1] == f"Ticket-Ordner: {datei.parent.resolve()}"


def test_3202_normales_auf_entfernt_worker_meldeweg(auf_welt):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text = datei.read_text(encoding="utf-8")
    datei.write_text(text + "Meldeweg: worker\n", encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert datei.read_text(encoding="utf-8") == text
    assert len(orca_calls(w, "agent", "launch")) == 2


def test_3202_neustart_entfernt_worker_meldeweg(neustart_welt):
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "Meldeweg: worker\n", encoding="utf-8")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert "Meldeweg:" not in datei.read_text(encoding="utf-8")
    assert len(orca_calls(w, "agent", "launch")) == 1


# CLI-Grenze statt Orca: result.terminal aus dem lokalen Lauf in
# Ticket-Beleg pclast/gl11_e6_orca_json_roh.txt (2026-11-30, Ticket #3202).
# dispatchId: lokale Orca-CLI sowie K3/K5-Nutzlasten in
# Ticket-Beleg pclast/gl11_e6_k3k5_roh.txt:5-6,9-10,18-25.
FERN_ORCA_3202 = r'''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
spur = Path(os.environ["FERN_SPUR"])
with spur.open("a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
modus = os.environ["FERN_MODUS"]
if args[:2] == ["agent", "installed"]:
    if modus == "orca-fehlt":
        sys.exit("orca nicht gefunden")
    result = {"agents": [{"id": "claude", "name": "Claude", "default": True}]}
elif args[:2] == ["repo", "list"]:
    # GL25-E1: Klon-Abfrage fuer Nicht-Razer-Rechner (Form: gl25_orca_repo_list_razer.json).
    result = {"repos": [{"id": "r1", "path": "D:/ks/Bau_System", "kind": "git",
                         "gitRemoteIdentity": {"canonicalKey": "github.com/Hans-Henschel/kalter-stern"}}]}
elif args[:2] == ["terminal", "create"]:
    if modus == "unerreichbar":
        print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable",
            "message": "Could not connect to the remote Orca runtime at ws://razer:6768"}}))
        sys.exit(0)
    result = {"terminal": {"handle": "terminal-test"}}
elif args[:2] == ["terminal", "read"]:
    zaehler = Path(os.environ["FERN_ZAEHLER"])
    n = int(zaehler.read_text()) if zaehler.exists() else 0
    zaehler.write_text(str(n + 1))
    assert args[args.index("--cursor") + 1] == str(n)
    terminal = {"handle": "terminal-test", "status": "running", "nextCursor": str(n + 1),
                "latestCursor": str(n + 1)}
    if modus in ("echo", "echo-ohne-ende"):
        create = next(json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()
                      if json.loads(z)[:2] == ["terminal", "create"])
        befehl = create[create.index("--command") + 1]
        # Gemessene PSReadLine-Neuzeichnung: eine lange Zeile, zehn Befehls-Echos.
        terminal["tail"] = [r"PS C:\ks\Bau_System>" + befehl * 10, befehl,
                            r"PS C:\ks\Bau_System>", r"Ticket-Ordner: C:\ticket ordner\2700"]
        if modus == "echo":
            terminal["tail"] += ["WARNUNG: " + "w" * 230 + " ENDEWARN", "KS_AUF_ENDE 0"]
        else:
            terminal["status"] = "exited"  # KS_AUF_ENDE steht nur im Echo, kein echtes Ende.
    elif modus == "beendet":
        terminal.update(status="exited", tail=["ABBRUCH: Anlage kaputt"])
    elif modus == "schema":
        terminal["tail"] = None  # absichtlich ungueltiges Grenzschema
    elif modus == "lesen-weg" and n == 2:
        print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable",
            "message": "Could not connect to the remote Orca runtime at ws://razer:6768"}}))
        sys.exit(0)
    elif modus == "endfehler":
        terminal["tail"] = ["Set-Location: Pfad fehlt", "KS_AUF_ENDE 1"]
    elif modus == "spaeter-fehler":
        terminal["tail"] = [r"Ticket-Ordner: C:\ticket ordner\2700", "KS_AUF_ENDE 1"]
    elif n < 2:
        terminal["tail"] = []  # echtes auf druckt erst am Ende; running bleibt Lebenszeichen
    elif modus == "ohne-ende":
        terminal.update(status="exited", tail=[r"Ticket-Ordner: C:\ticket ordner\2700"])
    elif n == 2:
        terminal["tail"] = [r"Ticket-Ordner: C:\ticket ordner\2700"]
        if modus == "warnung":
            terminal["tail"][:0] = ["Ordner angelegt · WARNUNG: Board-Abgleich kaputt", "WARNUNG M5: falscher Ort"]
    else:
        terminal["tail"] = ["KS_AUF_ENDE 0"]
    result = {"terminal": terminal}
elif args[:2] == ["terminal", "close"]:
    if modus == "close":
        sys.exit("Schliessen kaputt")
    result = {"close": {"handle": "terminal-test", "ptyKilled": True}}
elif args[:2] == ["orchestration", "worker-start"]:
    result = {} if modus == "dispatch" else {"dispatchId": "dispatch-test", "state": "ready"}
    if modus == "bestaetigung":
        result.update(state="starting", blockedReason="turn_start_unobserved")
else:
    sys.exit("Unerwarteter Aufruf: " + repr(args))
print(json.dumps({"ok": True, "result": result}))
'''


@pytest.fixture
def fern_3202(auf_welt, tmp_path, monkeypatch):
    programm = tmp_path / "fern_orca.py"
    programm.write_text(FERN_ORCA_3202, encoding="utf-8")
    spur = tmp_path / "fern_spur.jsonl"
    monkeypatch.setenv("FERN_SPUR", str(spur))
    monkeypatch.setenv("FERN_ZAEHLER", str(tmp_path / "zaehler"))
    monkeypatch.setenv("FERN_MODUS", "ok")
    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))
    # V4: Nur Prozessgrenze ersetzt; produktive JSON-/Fehlerbehandlung bleibt echt.
    def prozess(argv, cwd, erlaubt=(0,), **kw):
        p = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=False,
                           stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p
    monkeypatch.setattr(auf_welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(auf_welt, "orca", ot.Naht.orca.__get__(auf_welt))
    # V3: Polling-Pause an der Zeit-Naht ersetzen; keine reale Wartezeit im Test.
    monkeypatch.setattr(ot.time, "sleep", lambda sekunden: None)
    return auf_welt, spur


@pytest.mark.parametrize("fehlt", ["sitzung", "rolle"])
def test_3202_rechner_prueft_mini_vor_orca(fern_3202, monkeypatch, capsys, fehlt):
    w, spur = fern_3202
    if fehlt == "sitzung":
        monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    else:
        monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert ("ORCA_AGENT_SESSION_ID fehlt" if fehlt == "sitzung" else "nur Chef oder Mini") in capture.err
    assert not spur.exists() and not w.effects and not w.ziele


def test_3202_close_fehler_nach_anlage_startet_worker(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "close")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "Anlage am Razer erfolgt (Ordner C:\\ticket ordner\\2700), Terminal-Schließen fehlgeschlagen:" in capture.out
    assert "Schliessen kaputt" in capture.out and "Dispatch-Id: dispatch-test" in capture.out
    assert not capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert calls[-2][:2] == ["terminal", "close"]
    assert calls[-1][:2] == ["orchestration", "worker-start"]
    assert not w.effects and not w.ziele


def test_3202_razer_warnungen_erreichen_mini(fern_3202, monkeypatch, capsys):
    w, _ = fern_3202
    monkeypatch.setenv("FERN_MODUS", "warnung")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "Dispatch-Id: dispatch-test" in capture.out
    assert capture.err.splitlines() == [
        "Ordner angelegt · WARNUNG: Board-Abgleich kaputt", "WARNUNG M5: falscher Ort"]


def test_3202_stream_echo_gefiltert_warnung_einmal(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "echo")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert capture.err.splitlines() == ["WARNUNG: " + "w" * 230 + " ENDEWARN"]
    assert "Dispatch-Id: dispatch-test" in capture.out
    assert r"Ticket-Ordner: C:\ticket ordner\2700" in capture.out
    assert "$ksExit" not in capture.out + capture.err
    assert "PS " not in capture.out + capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    reads = [c for c in calls if c[:2] == ["terminal", "read"]]
    assert len(reads) == 1 and reads[0][reads[0].index("--cursor") + 1] == "0"


def test_3202_ende_nur_im_echo_ist_kein_erfolg(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "echo-ohne-ende")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "ohne erfolgreiches Endsignal" in capture.err
    assert "$ksExit" not in capture.err and "PS " not in capture.err
    assert "    Ticket-Ordner:" in capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert not any(c[:2] == ["orchestration", "worker-start"] for c in calls)
    assert calls[-1][:2] == ["terminal", "close"]


@pytest.mark.parametrize("worker", [False, True])
def test_3202_meldeweg_im_ziel_bleibt_unveraendert(auf_welt, monkeypatch, worker):
    w = auf_welt
    w.issue["body"] = "Zieltext\nMeldeweg: worker\nMeldeweg: per Mail\nEnde"
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8").partition("## Erster Schritt\n")[0]
    if worker:
        original_git = w.git
        def git(*a, **kw):
            if a == ("rev-parse", "--show-toplevel"):
                return SimpleNamespace(stdout=str(w.caller))
            return original_git(*a, **kw)
        monkeypatch.setattr(w, "git", git)
    argumente = ["--starter", "orca_session_id:mini-fern", "--ohne-start"] if worker else []
    assert ot.main(["auf", "2700", *argumente], naht=w) == 0
    text = datei.read_text(encoding="utf-8")
    assert text.partition("## Erster Schritt\n")[0] == vorher
    assert "Meldeweg: worker\nMeldeweg: per Mail\n" in vorher
    steuer = text.partition("## Erster Schritt\n")[2]
    assert ("Meldeweg: worker\n" in steuer) == worker


def test_3202_werkstueck_endet_vor_meldeweg(tmp_path, monkeypatch):
    n = ot.Naht()
    datei = tmp_path / "Auftrag.md"
    datei.write_text("## Werkstück\nalt\nMeldeweg: worker\nStarter: orca_session_id:mini\n", encoding="utf-8")
    monkeypatch.setattr(n.legacy, "_werkstueck_abschnitt", lambda *a: "## Werkstück\nneu\n")
    n.werkstueck_eintragen(tmp_path, {"number": 2700, "url": "url"}, "spiel", tmp_path)
    assert datei.read_text(encoding="utf-8") == (
        "## Werkstück\nneu\nMeldeweg: worker\nStarter: orca_session_id:mini\n")


def test_3202_ersatz_behaelt_rolle():
    assert "--ohne-start --rolle mini" in ot.fern_ersatz("2700", "mini", "mini")


@pytest.mark.parametrize("modus,state", [("ok", "ready"), ("bestaetigung", "starting")])
def test_3202_rechner_terminal_und_worker(fern_3202, monkeypatch, capsys, modus, state):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    # Mehrere running-Antworten ohne neue Zeile sind Lebenszeichen, kein Stille-Abbruch.
    def keine_stoppuhr():
        pytest.fail("Fern-Anlage darf keine Gesamt- oder Stille-Stoppuhr verwenden")
    monkeypatch.setattr(ot.time, "monotonic", keine_stoppuhr)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert [c[:2] for c in calls] == [["agent", "installed"], ["terminal", "create"],
        ["terminal", "read"], ["terminal", "read"], ["terminal", "read"],
        ["terminal", "read"], ["terminal", "close"], ["orchestration", "worker-start"]]
    create = calls[1]
    assert create[create.index("--environment") + 1] == "razer"
    assert create[create.index("--shell") + 1] == "powershell.exe"
    assert create[create.index("--worktree") + 1] == "path:" + ot.RAZER_KLON
    command = create[create.index("--command") + 1]
    assert ot.RAZER_KLON in command and "'--starter' 'orca_session_id:sess-mini-1' '--ohne-start'" in command
    assert "try {" in command and "catch {" in command and "finally {" in command
    assert 'Write-Output ("KS_AUF_ENDE " + $ksExit)' in command
    reads = [c for c in calls if c[:2] == ["terminal", "read"]]
    assert [c[c.index("--cursor") + 1] for c in reads] == ["0", "1", "2", "3"]
    for c in calls[2:-1]:
        assert c[c.index("--environment") + 1] == "razer"
        assert c[c.index("--terminal") + 1] == "terminal-test"
    worker = calls[-1]
    for flag, wert in [("--on", "razer"), ("--worktree", r"path:C:\ticket ordner\2700"),
                       ("--agent", "claude"), ("--task-title", "ticket-2700")]:
        assert worker[worker.index(flag) + 1] == wert
    assert "--keep-open" in worker
    assert worker[worker.index("--spec") + 1] == ot.sitzungs_prompt(
        "ticket", "2700", w.issue["title"], r"C:\ticket ordner\2700")
    out = capsys.readouterr()
    assert "Dispatch-Id: dispatch-test" in out.out and "Ticket-Ordner:" in out.out and not out.err
    assert f"state={state}" in out.out
    if state != "ready":
        assert "wartet auf Bestätigung am Razer (state=starting)" in out.out
        assert "blockedReason=turn_start_unobserved" in out.out
    else:
        assert "wartet auf Bestätigung" not in out.out
    assert w.ziele == [] and not w.effects
    assert not any(c[0] in ("auftrag", "marke", "board") for c in w.log)


@pytest.mark.parametrize("modus,erwartet", [
    ("orca-fehlt", "orca nicht gefunden"),
    ("unerreichbar", "remote_runtime_unavailable"), ("beendet", "ABBRUCH: Anlage kaputt"),
    ("schema", "tail"), ("dispatch", "Start-Zustand unklar"),
    ("endfehler", "Exit 1"), ("spaeter-fehler", "Exit 1"),
    ("ohne-ende", "ohne erfolgreiches Endsignal"), ("lesen-weg", "remote_runtime_unavailable"),
])
def test_3202_fern_fehler_laut_ohne_lokale_aenderung(fern_3202, monkeypatch, capsys, modus, erwartet):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out  # insbesondere keine Ticket-Ordner-Erfolgszeile
    err = capture.err
    assert not any(z.startswith("Ticket-Ordner:") for z in err.splitlines())
    if modus in ("spaeter-fehler", "ohne-ende"):
        assert "Razer-Ausgabe:\n" in err and "    Ticket-Ordner:" in err
    if modus == "lesen-weg":
        assert "Razer-Stand unklar (Anlage evtl. teilweise erfolgt)" in err
    if modus == "dispatch":
        assert "Angelegter Razer-Ordner:" in err and "nichts geloescht" in err
        assert "Worker-Start von Hand: orca orchestration worker-start" in err
        assert "--spec" in err and "--on razer" in err
    assert erwartet in err and "Ersatz: ssh hansh@razer" in err and "worker-start von Hand" in err
    assert not w.effects and not w.ziele
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    if modus not in ("unerreichbar", "orca-fehlt"):
        assert any(c[:2] == ["terminal", "close"] for c in calls)
    if modus != "dispatch":
        assert not any(c[:2] == ["orchestration", "worker-start"] for c in calls)


@pytest.fixture
def auf_welt(tmp_path, monkeypatch):
    return FakeAuf(tmp_path, monkeypatch)


def orca_calls(welt, *praefix):
    return [c[1:] for c in welt.log if c[0] == "orca" and c[1:1 + len(praefix)] == praefix]


def test_auf_reihenfolge_flags_starter_und_ergebniszeile(auf_welt, capsys):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    # Reihenfolge: create < Auftrag + Starter-Zeile < Sitzungs-Pruefung < Marke < Board < launch
    # (Einwand 2: die Pruefung laeuft vor jedem Launch; Einwand 1 Runde 5: die Starter-Zeile liegt
    # zusammen mit Auftrag.md in Schritt (3), VOR Marke/Board)
    art = [c[0] if c[0] != "orca" else "orca:" + c[2] for c in w.log if c[0] != "orca" or c[2] in ("create", "launch")]
    assert art == ["ticket", "orca:create", "auftrag", "starter", "starter-ticket", "sitzungen", "marke", "board",
                   "orca:launch"]
    # E7.12-0: die Werkzeug-Pruefung ist der erste Orca-Aufruf, also vor jeder Aenderung.
    assert w.log[0] == ("orca", "agent", "installed")
    assert w.log.index(("orca", "agent", "installed")) < w.log.index(next(c for c in w.log if c[0] == "ticket"))
    create = orca_calls(w, "worktree", "create")[0]
    assert not {"--agent", "--prompt", "--activate"} & set(create)
    for flag, wert in (("--name", "2700"), ("--repo", "id:repo-1"), ("--branch", "ticket/2700-neuer-bau-test"),
                       ("--base-branch", "origin/main"), ("--issue", "2700"), ("--setup", "skip"),
                       ("--parent-worktree", "id:" + w.starter_wt)):
        assert create[create.index(flag) + 1] == wert
    ordner = w.basis_dir / "2700"
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--worktree") + 1] == f"path:{ordner}"
    assert launch[launch.index("--agent") + 1] == "claude" and launch[launch.index("--surface") + 1] == "chat"
    assert "ks-ticket.md" in launch[launch.index("--prompt") + 1]
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter: orca_session_id:sess-mini-1\n" in text and "Ticket-Sitzung:" in text
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and "Zweig ticket/2700-neuer-bau-test" in out.out
    assert "Marke laeuft gesetzt · Sitzung gestartet (neu-1)" in out.out and not out.err


def test_auf_fasst_claude_json_und_vertrauen_nicht_an(auf_welt, monkeypatch, tmp_path):
    """Echte Pruefung (Einwand 7): der ganze `auf` laeuft, waehrend ein Vertrauens-Aufruf und
    jeder Datei-Zugriff auf `.claude.json` laut fehlschlagen wuerden; seit E7.11d importiert
    `ticket_sitzung` das Vertrauens-Modul nicht mehr."""
    import sys

    from scripts import ticket_sitzung
    assert not hasattr(ticket_sitzung, "claude_vertrauen")

    class _Falle:
        def __getattr__(self, name):
            raise AssertionError("ein Vertrauens-Aufruf darf nicht laufen")

    monkeypatch.setitem(sys.modules, "claude_vertrauen", _Falle())
    home = tmp_path / "home"
    home.mkdir()
    cfg = home / ".claude.json"
    cfg.write_text('{"x": 1}', encoding="utf-8")
    vorher = cfg.stat().st_mtime_ns
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))

    def verweigert_fuer(methode):
        original = getattr(Path, methode)

        def verweigert(self, *a, **k):
            if self.name == ".claude.json":
                raise AssertionError(".claude.json wurde angefasst")
            return original(self, *a, **k)

        return verweigert

    for methode in ("read_text", "write_text", "is_file"):
        monkeypatch.setattr(Path, methode, verweigert_fuer(methode))
    assert ot.main(["auf", "2700"], naht=auf_welt) == 0
    assert cfg.stat().st_mtime_ns == vorher and cfg.read_bytes() == b'{"x": 1}'


def test_auf_ohne_session_variable_bricht_vor_jedem_aufruf_ab(auf_welt, monkeypatch, capsys):
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "ORCA_AGENT_SESSION_ID fehlt" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == []


def test_auf_projekt_ohne_titel_bricht_vor_jedem_aufruf_ab(auf_welt, capsys):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", "--projekt", "spiel"], naht=auf_welt)
    assert exc.value.code == 2
    assert "--projekt gehoert nur zu --titel" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []


@pytest.mark.parametrize("projekt", ["", "../spiel", "spiel/repo", "spiel repo", "-spiel"])
def test_auf_projekt_name_ungueltig_ohne_wirkung(auf_welt, capsys, projekt):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "--titel", "Spiel", "--projekt=" + projekt, "--eigenstaendig"], naht=auf_welt)
    assert exc.value.code == 2
    assert "keinen gueltigen Projekt-Namen" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []


def test_auf_ticket_sitzung_darf_nicht(auf_welt, capsys):
    (auf_welt.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "nur Chef oder Mini" in capsys.readouterr().err and auf_welt.log == []


def test_auf_projekt_orca_ausfall_vor_anlage_ohne_legacy_rueckfall(auf_welt, monkeypatch, capsys):
    auf_welt.projekt_name = "fremd"
    original = auf_welt.orca

    def ausfall(*args):
        if args == ("repo", "list"):
            raise ot.OrcaAusfall("Fremd-Repo-Liste nicht erreichbar")
        return original(*args)

    monkeypatch.setattr(auf_welt, "orca", ausfall)
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "Fremd-Repo-Liste nicht erreichbar" in capsys.readouterr().err
    assert orca_calls(auf_welt, "worktree", "create") == [] and not auf_welt.basis_dir.exists()


def test_auf_titel_repo_liste_unbrauchbar_nennt_nummer_und_kein_doppel_anlegen(auf_welt, monkeypatch, capsys):
    """Audit 2918db6ca856/146201867a05: `--titel` legt das Ticket an, bevor die Orca-Repo-Liste
    geprueft wird. Ist sie danach unbrauchbar, nennt die Meldung die angelegte Nummer und den
    Fortsetzungsbefehl; der Lauf legt kein zweites Ticket und keinen Ordner an."""
    w = auf_welt
    w.projekt_name = "fremd"
    original = w.orca

    def unbrauchbar(*args):
        if args == ("repo", "list"):
            return {"repos": "kaputt"}
        return original(*args)

    monkeypatch.setattr(w, "orca", unbrauchbar)
    assert ot.main(["auf", "--titel", "Spiel", "--projekt", "fremd", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Repo-Liste unlesbar" in err
    assert "Ticket #2701 angelegt" in err
    assert "python scripts/orca_ticket.py auf 2701" in err
    assert len([e for e in w.log if e[0] == "ticket"]) == 1   # genau eine Anlage, kein Doppel
    assert orca_calls(w, "worktree", "create") == []


def test_auf_orca_fehler_bricht_laut_ab_ohne_rueckfall(auf_welt, capsys):
    auf_welt.create_fehler = True
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "Orca kaputt" in capsys.readouterr().err
    assert not [c for c in auf_welt.log if c[0] in ("auftrag", "marke", "board")]
    assert orca_calls(auf_welt, "agent", "launch") == []


def test_auf_ok_ohne_result_bricht_benannt_ab_vor_jeder_wirkung(auf_welt, monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): an der echten Huelle ist `ok:true` ohne `result` ein
    benannter Abbruch (kein KeyError); fuer `auf` bleibt es der Abbruch wie bisher - vor der
    ersten Wirkung, nichts ist geaendert. E7.12-0: die erste Orca-Abfrage ist `agent installed`."""
    w = auf_welt
    monkeypatch.setattr(w, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout='{"id": "e1", "ok": true}', stderr=""), raising=False)
    monkeypatch.setattr(FakeAuf, "orca", ot.Naht.orca)   # echte Huelle, Fake-Naht bleibt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "ABBRUCH: orca agent installed: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen" in err
    assert not [e for e in w.log if e[0] in ("auftrag", "starter", "marke", "board")]
    assert orca_calls(w, "worktree", "create") == [] and orca_calls(w, "agent", "launch") == []


def test_ende_ok_ohne_result_bricht_benannt_ab_vor_jeder_wirkung(welt, monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): fuer `ende` bleibt `ok:true` ohne `result` ein Abbruch -
    vor jeder Wirkung (Schliessen/Loeschen), nichts ist veraendert."""
    monkeypatch.setattr(welt, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout='{"id": "e1", "ok": true}', stderr=""), raising=False)
    monkeypatch.setattr(Fake, "orca", ot.Naht.orca)      # echte Huelle, Fake-Naht bleibt
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "ABBRUCH: orca repo list: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen" in err
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.is_dir()


def test_auf_launch_fehler_start_zustand_unklar_und_wiederholbar(auf_welt, capsys):
    """Einwand 2: nach einem Launch-Aufruf ist der Zustand unklar; die Starter-Zeile bleibt stehen
    (eine unlesbare oder ok:false-Antwort kann eine gestartete Sitzung meinen), und die
    Wiederholung prueft selbst auf laufende Sitzung, statt blind doppelt zu starten."""
    w = auf_welt
    w.launch_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start-Zustand unklar: Start abgelehnt" in err
    assert "Wiederholung prueft selbst auf laufende Sitzung" in err and "orca_ticket.py auf 2700" in err
    assert "Starter: orca_session_id:sess-mini-1" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    w.launch_fehler = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1  # nicht doppelt angelegt
    assert len(orca_calls(w, "agent", "launch")) == 2
    assert "Sitzung gestartet (neu-1)" in capsys.readouterr().out


def test_auf_laufende_sitzung_startet_nicht_nochmal(auf_welt, capsys):
    """Einwand 2: maessgeblich ist die Sitzungs-Pruefung in Orca, nicht die `Starter:`-Zeile."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung kind-1 ist erreichbar (working); nichts gestartet" in out
    assert "orca orchestration send" in out
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert len(orca_calls(w, "worktree", "create")) == 1


def test_auf_done_mit_offenem_chat_ist_erreichbar(auf_welt, capsys):
    """Einwand 1: `done` heisst nicht "nie wieder" - eine fertige Sitzung mit offenem Chat nimmt
    Nachrichten an (M14) und darf deshalb nicht zu einem zweiten Start fuehren."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]
    w.offen = {"alt-1": True}
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung alt-1 ist erreichbar (done); nichts gestartet" in out
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_done_mit_geschlossenem_chat_startet_wieder(auf_welt, capsys):
    """Einwand 1: nur eine beendete UND nicht mehr erreichbare Sitzung (geschlossener Chat, M15)
    laesst den Ordner wieder starten - sonst waere er fuer immer gesperrt."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]
    w.offen = {"alt-1": False}
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung gestartet (neu-1)" in out
    assert "alte Sitzung alt-1 (done) beendet und geschlossen" in out
    assert len(orca_calls(w, "agent", "launch")) == 2


@pytest.mark.parametrize("sitzung", [
    {"orcaSessionId": "k-1", "state": "done"},
    {"state": "done"},
    {"orcaSessionId": "k-1", "state": "blocked"},
    {"orcaSessionId": "k-1", "state": "waiting"},
])
def test_auf_grenzfaelle_ohne_id_oder_erreichbarer_zustand(auf_welt, capsys, sitzung):
    """Einwand 1: fehlt die Id, ist der Chat-Zustand nicht pruefbar -> erreichbar (nie doppelt
    starten) mit Grund; blocked/waiting heissen "Zug laeuft noch" und sind erreichbar."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [sitzung]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if "orcaSessionId" not in sitzung:
        assert "Sitzung ohne Id ist erreichbar (done; Chat-Zustand nicht prüfbar)" in out
    else:
        assert f"ist erreichbar ({sitzung['state']})" in out
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_unbekannter_sitzungszustand_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 1: ein Zustand ausserhalb der belegten vier ist ein Schema-Fehler - kein
    geratener Start."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "k-1", "state": "schlafend"}]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "unbekannter Zustand 'schlafend'" in err and "Sitzung nicht gestartet" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_sitzungspruefung_gescheitert_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 2: die Lese-Pruefung ist Voraussetzung - scheitert sie, gibt es kein Raten."""
    w = auf_welt
    w.list_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Sitzungsliste" in err and "Sitzung nicht gestartet" in err
    assert orca_calls(w, "agent", "launch") == []
    assert not any(c[0] == "marke" for c in w.log)


def test_auf_auftrag_pruefung_gescheitert_meldet_zwischenstand(auf_welt, capsys):
    """Einwand 2 (Runde 3): scheitert schon die Pruefung von `Auftrag.md`, bevor `stand` je
    gesetzt wurde, nennt die Fehlerbehandlung den echten Zwischenstand statt mit einem
    `UnboundLocalError` abzubrechen (frueher: `stand` erst im try zugewiesen)."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0   # Ordner mit Auftrag.md anlegen
    capsys.readouterr()
    w.log.clear()

    def kaputt(ordner, nr):
        raise OSError("Auftrag.md nicht lesbar")

    w.auftrag_offen = kaputt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Auftrag.md nicht lesbar" in err
    assert ("Zwischenstand: Ordner stand schon, Auftrag.md unklar (Prüfung oder Schreiben nicht "
            "abgeschlossen), Sitzung nicht gestartet") in err
    assert orca_calls(w, "agent", "launch") == []
    assert not any(c[0] in ("marke", "board") for c in w.log)


def test_auf_auftrag_schreiben_gescheitert_meldet_zwischenstand(auf_welt, capsys):
    """Einwand 2 (Runde 3), zweiter Zweig: auch ein Fehler im Schreiben von `Auftrag.md` meldet
    den Zwischenstand (kein ungefangener Fehler), und die Sitzung startet nicht."""
    w = auf_welt

    def kaputt(ordner, issue, rolle):
        raise OSError("Auftrag.md nicht schreibbar")

    w.auftrag_schreiben = kaputt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Auftrag.md nicht schreibbar" in err
    assert "Zwischenstand: Ordner angelegt, Auftrag.md unklar" in err
    assert orca_calls(w, "agent", "launch") == []



def test_auf_unlesbarer_sitzungszustand_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 3 (Runde 3), echter Start: meldet `orca agent show` keinen lesbaren Ort (`places`
    null/kein Array), bricht der Start vor dem Launch ab statt den Ordner als geschlossen zu
    lesen und doppelt zu starten."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]

    def unlesbar(sitzung):
        raise ot.Abbruch(f"Orca-Sitzung {sitzung}: Sitzungszustand nicht lesbar")

    w.sitzung_offen = unlesbar
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Sitzungszustand nicht lesbar" in err and "Sitzung nicht gestartet" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_marke_fehler_bricht_vor_launch_ab_und_ist_wiederholbar(auf_welt, capsys):
    """Einwand 1: die Marke ist Voraussetzung fuer den Launch - scheitert sie, bricht der Lauf
    vorher ab (Zwischenstand, wiederholbar); die Ergebnis-Zeile behauptet nichts Falsches."""
    w = auf_welt
    w.marke_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Marke laeuft nicht gesetzt: gh kaputt" in err
    assert ("Zwischenstand: Ordner angelegt, Auftrag.md geschrieben, Starter-Zeile gesetzt, "
            "Sitzung nicht gestartet") in err
    # Einwand 1 (Runde 5): die Starter-Zeile liegt in Schritt (3) - die Marke scheitert erst,
    # wenn Auftrag.md sie bereits traegt.
    assert "Starter: orca_session_id:sess-mini-1" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert orca_calls(w, "agent", "launch") == []
    w.marke_fehler = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1  # wiederholbar, nicht doppelt angelegt
    assert "Sitzung gestartet" in capsys.readouterr().out


def test_auf_wiederholung_setzt_starter_zeile_aktuell_und_einmal(auf_welt, capsys):
    """Einwand 1 (Runde 5): bei vorhandenem Auftrag setzt die Wiederholung die Starter-Zeile auf
    die aktuelle ORCA_AGENT_SESSION_ID - genau eine Zeile, nicht doppelt; eine alte Zeile eines
    frueheren Laufs wird ersetzt."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text_alt = datei.read_text(encoding="utf-8")
    datei.write_text(text_alt.replace("Starter: orca_session_id:sess-mini-1",
                                      "Starter: orca_session_id:alter-lauf-99"), encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=w) == 0
    danach = datei.read_text(encoding="utf-8")
    starter_zeilen = [z for z in danach.splitlines() if z.startswith("Starter: orca_session_id:")]
    assert starter_zeilen == ["Starter: orca_session_id:sess-mini-1"]
    assert danach.splitlines()[-2:] == ["Starter: orca_session_id:sess-mini-1", "Starter-Ticket: #872"]
    assert danach.count("Starter-Ticket:") == 1
    assert "alter-lauf-99" not in danach
    assert len(orca_calls(w, "agent", "launch")) == 2


def test_auf_board_fehler_ist_nur_warnung(auf_welt, capsys):
    """Einwand 1: ein Board-Abgleich-Fehler bricht nicht ab (wie Legacy) und steht laut in der Zeile."""
    w = auf_welt
    w.board_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "WARNUNG: Board-Abgleich: Board offline" in out.out and "Sitzung gestartet (neu-1)" in out.out


def test_auf_vorhandener_ordner_rolle_laeuft_schon_meldet_ohne_start(auf_welt, capsys):
    """Einwand 3: Bestandsordner mit voller Auftragsdatei - `--rolle` ersetzt NUR den Rollen-Abschnitt;
    laeuft schon eine Sitzung, meldet es das und startet nicht nochmal."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--rolle", "mini"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "chef"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in out
    assert "Sitzung kind-1 ist erreichbar (working); nichts gestartet" in out
    danach = datei.read_text(encoding="utf-8")
    unterschiede = [i for i, (a, b) in enumerate(zip(vorher.splitlines(), danach.splitlines())) if a != b]
    assert len(vorher.splitlines()) == len(danach.splitlines()) and len(unterschiede) == 1
    zeile = unterschiede[0]
    assert "Chef:" in danach.splitlines()[zeile] and "Mini:" not in danach.splitlines()[zeile]
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert not any(c[0] == "marke" for c in w.log[-2:])


def test_auf_vorhandener_ordner_rolle_gesetzt_und_startet_ohne_laufende(auf_welt, capsys):
    """Einwand 3: keine laufende Sitzung - derselbe Aufruf setzt nur die Rolle und startet."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "mini"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in out and "Sitzung gestartet (neu-1)" in out
    danach = datei.read_text(encoding="utf-8")
    unterschiede = [i for i, (a, b) in enumerate(zip(vorher.splitlines(), danach.splitlines())) if a != b]
    assert len(vorher.splitlines()) == len(danach.splitlines()) and len(unterschiede) == 1
    zeile = unterschiede[0]
    assert "Mini:" in danach.splitlines()[zeile] and "Ticket-Sitzung:" not in danach.splitlines()[zeile]
    assert danach.splitlines()[-2:] == ["Starter: orca_session_id:sess-mini-1", "Starter-Ticket: #872"]
    assert len(orca_calls(w, "agent", "launch")) == 2
    assert len(orca_calls(w, "worktree", "create")) == 1


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("laeuft_schon", [False, True])
@pytest.mark.parametrize("fall, grund", [
    pytest.param("kein-ticket-ordner", "ist kein Ticket-Ordner (X:/anderswo)",
                 id="kein-ticket-ordner"),
    ("unbekannte-sitzung", "fuehrt die startende Sitzung sess-mini-1 nicht"),
])
def test_auf_ohne_bestimmbare_starter_nummer_warnt_entfernt_alte_zeile_und_startet(
        auf_welt, capsys, fall, grund, laeuft_schon):
    """E7.11k: Bestandsordner ohne `--titel` - keine Nummer heisst keine Zeile, eine alte geht weg,
    WARNUNG in der Ergebniszeile (auch ohne Launch), kein neuer Abbruch."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    assert "Starter-Ticket: #872\n" in datei.read_text(encoding="utf-8")
    if fall == "unbekannte-sitzung":
        w.starter_agenten = []
    else:
        wt = "repo-uuid::X:/anderswo"
        w.starter_agenten = [{"orcaSessionId": "sess-mini-1", "worktreeId": wt}]
        w.starter_eintraege = [{"id": wt, "path": "X:/anderswo", "branch": "refs/heads/x"}]
    if laeuft_schon:
        w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    text = datei.read_text(encoding="utf-8")
    assert "Starter-Ticket:" not in text and text.splitlines()[-1] == "Starter: orca_session_id:sess-mini-1"
    assert "WARNUNG: Starter-Ticket nicht eingetragen: " in out and grund in out
    assert ("nichts gestartet" if laeuft_schon else "Sitzung gestartet (neu-1)") in out


def test_starter_nummer_liest_orcas_pfad_schreibweise():
    """Selektor-Form aus `e7_10_f9_pull_probe.json`: Vorwaerts-Schraegstriche, Gross/Klein wie Orca."""
    from scripts import set_schalter, wurzeln
    pfad = wurzeln.DEFAULT_MAIN_ROOT.replace("\\", "/") + ".worktrees/2388"
    assert ot.starter_nummer("id:2b6b55b1::" + pfad) == ("2388", None)
    assert ot.starter_nummer("id:2b6b55b1::" + set_schalter.TICKET_DACH + "mini")[0] is None


def test_auf_m5_warnung_wenn_ordner_nicht_unter_basis(auf_welt, tmp_path, capsys):
    auf_welt.create_ort = tmp_path / "anderswo" / "2700"
    assert ot.main(["auf", "2700"], naht=auf_welt) == 0
    err = capsys.readouterr().err
    assert f"WARNUNG M5: Ordner liegt nicht unter {auf_welt.basis_dir}/2700: {auf_welt.create_ort}" in err


def test_auf_titel_legt_ticket_an_und_rolle_mini(auf_welt, capsys):
    assert ot.main(["auf", "--titel", "Anderer Bau", "--ziel", "Z", "--dringlichkeit", "d2",
                    "--rolle", "mini", "--eigenstaendig"], naht=auf_welt) == 0
    # Vor dem Ticket nur die Lese-Aufrufe der Eltern-Bestimmung (E7.11a).
    assert next(c for c in auf_welt.log if c[0] != "orca") == ("ticket", None, "Anderer Bau", "Z", "d2")
    text = (auf_welt.basis_dir / "2701" / "Auftrag.md").read_text(encoding="utf-8")
    assert "Mini: Du führst dieses Ticket als Delegator" in text
    assert "ks-steuer.md" in orca_calls(auf_welt, "agent", "launch")[0][-1]
    assert "#2701:" in capsys.readouterr().out


def test_auf_titel_repo_fehler_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 4: nach Schritt (1) ist das neue Ticket da - die Meldung nennt es und den Weg weiter."""
    w = auf_welt
    w.repo_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Ticket #2701 angelegt, Ordner nicht; weiter mit `python scripts/orca_ticket.py auf 2701`" in err
    assert not (w.basis_dir / "2701").exists()


def test_auf_ohne_orca_eintrag_mit_titel_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 4 (auch am Orca-Eintrag-Mangel): die Meldung sagt nicht 'nichts angelegt'."""
    w = auf_welt
    folder = w.basis_dir / "2701"
    folder.mkdir(parents=True)
    w.ziele.append((folder, "ticket/2701-anderer-bau"))
    w.orca_liste_leer = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "steht ohne Orca-Eintrag" in err
    assert "Ticket #2701 angelegt" in err
    assert "weiter mit `python scripts/orca_ticket.py auf 2701`" in err


def test_auf_titel_create_fehler_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 2: `orca worktree create` liegt ausserhalb des try/hinweis-Pfads - bei `--titel` ist
    das Ticket schon angelegt; der Fehler nennt es und den Weg weiter, statt nur `orca: ...`."""
    w = auf_welt
    w.create_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca kaputt" in err
    assert "Ticket #2701 angelegt, Ordner unklar (Orca-Fehler) — prüfen" in err
    assert "weiter mit `python scripts/orca_ticket.py auf 2701`" in err
    assert not any(c[0] in ("auftrag", "marke", "board") for c in w.log)


def test_auf_create_fehler_ohne_titel_ohne_ticket_hinweis(auf_welt, capsys):
    """Einwand 2, Gegenprobe: ohne `--titel` gibt es kein neues Ticket - die Meldung behauptet keins."""
    w = auf_welt
    w.create_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca kaputt" in err and "angelegt" not in err


def test_auf_unvollstaendige_orca_liste_mit_zwischenstand(auf_welt, capsys):
    """Einwand 4: die Loesch-Meldung der gekuerzten Liste passt nicht in den Start; der Start nennt
    seinen Zwischenstand und den Wiederholweg."""
    w = auf_welt
    folder = w.basis_dir / "2700"
    folder.mkdir(parents=True)
    w.ziele.append((folder, "ticket/2700-neuer-bau-test"))
    w.orca_liste_gekuerzt = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollständig; Ordner stand schon — prüfen" in err
    assert "`python scripts/orca_ticket.py auf 2700` wiederholen" in err
    assert "Loeschung" not in err
    assert orca_calls(w, "agent", "launch") == []


def test_auf_unvollstaendige_orca_liste_nach_anlage_mit_zwischenstand(auf_welt, capsys):
    """Einwand 4 am Anlage-Pfad: `create` meldet keinen Pfad, die Liste danach ist gekuerzt - der
    Start sagt 'Ordner angelegt' statt einer Loesch-Meldung; bei `--titel` nennt er das angelegte
    Ticket."""
    w = auf_welt
    echt = w.orca

    def orca(*args):
        if args[:2] == ("worktree", "create"):
            w.log.append(("orca", *args))
            w.orca_liste_gekuerzt = True
            return {"worktree": {}}          # angelegt, Pfad nicht lesbar
        return echt(*args)

    w.orca = orca
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollständig; Ticket #2701 angelegt, Ordner angelegt — prüfen" in err
    assert "Loeschung" not in err
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("argv", [["auf"], ["auf", "2700", "--titel", "T"], ["auf", "2700", "--ziel", "Z"],
                                  ["auf", "abc"]])
def test_auf_argumentfehler_ohne_wirkung(auf_welt, argv):
    with pytest.raises(SystemExit) as exc:
        ot.main(argv, naht=auf_welt)
    assert exc.value.code == 2 and auf_welt.log == []


@pytest.fixture(params=[
    ({"hostScope": {"omittedHostIds": []}}, "truncated"),
    *[({"truncated": wert, "hostScope": {"omittedHostIds": []}}, "truncated")
      for wert in (None, 0, 1, "", "false", [], {}, True)],
    ({"truncated": False}, "hostScope"),
    *[({"truncated": False, "hostScope": wert}, "hostScope")
      for wert in (None, False, "", [])],
    ({"truncated": False, "hostScope": {}}, "hostScope.omittedHostIds"),
    *[({"truncated": False, "hostScope": {"omittedHostIds": wert}}, "hostScope.omittedHostIds")
      for wert in (None, False, 0, "", {}, ["anderer-host"])],
])
def unvollstaendige_sitzungsmetadaten(request):
    """Bewusste Schema-Abweichungen: fehlende/falsch typisierte Felder oder echte Luecke.

    Positivform laut Router-Lesemessung 2026-11-27: truncated=false und
    hostScope.omittedHostIds=[]; fehlende Metadaten beweisen keine Vollstaendigkeit.
    """
    return request.param


def test_auf_unvollstaendige_sitzungsmetadaten_vor_jeder_wirkung(
        auf_welt, monkeypatch, capsys, unvollstaendige_sitzungsmetadaten):
    metadaten, ursache = unvollstaendige_sitzungsmetadaten
    w = auf_welt
    echt = w.orca

    def orca(*args):
        daten = echt(*args)
        if args == ("agent", "list"):
            return {"agents": daten["agents"], **metadaten}
        return daten

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "--titel", "Kein Start ohne vollstaendige Liste", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Sitzungsliste unvollstaendig" in err and ursache in err
    assert "Eltern-Worktree nicht bestimmbar, nichts geaendert" in err
    # E7.12-0: die Werkzeug-Pruefung ist der erste Orca-Aufruf, danach die Eltern-Lesung.
    erwartet = [("orca", "agent", "installed"), ("orca", "agent", "list")]
    if isinstance(metadaten.get("hostScope"), dict) and metadaten["hostScope"].get("omittedHostIds"):
        erwartet.append(("orca", "worktree", "list"))
    assert w.log == erwartet
    assert w.effects == [] and w.calls == []
    assert not (w.basis_dir / "2701").exists()


def test_naht_sitzungen_im_verwirft_unvollstaendige_metadaten(
        monkeypatch, unvollstaendige_sitzungsmetadaten):
    metadaten, ursache = unvollstaendige_sitzungsmetadaten
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: {"agents": [], **metadaten})
    with pytest.raises(ot.Abbruch) as exc:
        n.sitzungen_im(Path("test-ordner"))
    assert "Orca-Sitzungsliste unvollstaendig" in str(exc.value)
    assert ursache in str(exc.value)
    assert "kein Launch auf ungepruefter Grundlage" in str(exc.value)


def test_naht_sitzungen_im_vollstaendige_leere_liste(monkeypatch):
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: {
        "agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}})
    assert n.sitzungen_im(Path("test-ordner")) == []


def test_naht_sitzungen_im_ruft_orca_agent_list_mit_path_selektor(monkeypatch):
    """Einwand 2, echte Naht: der Pruef-Befehl ist lesend (`agent list --worktree path:`); Feldnamen
    live geprueft 2026-11-24."""
    n = ot.Naht()
    aufrufe = []

    def orca(*args):
        aufrufe.append(args)
        if args[:2] == ("agent", "list"):
            return {"agents": [{"orcaSessionId": "s-1", "state": "working"}],
                    "truncated": False, "hostScope": {"omittedHostIds": []}}
        raise AssertionError(args)

    monkeypatch.setattr(n, "orca", orca)
    ordner = Path("X:/irgendein/ordner")
    assert n.sitzungen_im(ordner) == [{"orcaSessionId": "s-1", "state": "working"}]
    assert aufrufe == [("agent", "list", "--worktree", "path:" + str(ordner))]
    monkeypatch.setattr(n, "orca", lambda *a: {"agents": [], "truncated": True,
                                               "hostScope": {"omittedHostIds": ["x"]}})
    with pytest.raises(ot.Abbruch, match="unvollstaendig"):
        n.sitzungen_im(ordner)
    monkeypatch.setattr(n, "orca", lambda *a: {"kein agents": 1})
    with pytest.raises(ot.Abbruch, match="ohne agents-Liste"):
        n.sitzungen_im(ordner)
    for kaputt in ({}, "", None, {"a": 1}):
        monkeypatch.setattr(n, "orca", lambda *a, k=kaputt: {"agents": k})
        with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
            n.sitzungen_im(ordner)


def test_auf_wiederholungsbefehl_traegt_rolle_mit(auf_welt, capsys):
    """Runde 4: der ausgegebene Wiederholungsbefehl behaelt `--rolle`, sonst greift `ticket`."""
    w = auf_welt
    w.repo_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--rolle", "mini", "--eigenstaendig"], naht=w) == 1
    assert "auf 2701 --rolle mini`" in capsys.readouterr().err


# --- E7.12-0: Werkzeugwahl im Start-Befehl (`--agent`) -----------------------------------------------------------

M25_IDS = ["claude", "codex", "opencode", "pi", "antigravity", "kimi", "hermes", "copilot"]


def test_e7120_standardwerkzeug_claude_bleibt_chat(auf_welt, capsys):
    """Beispiel 27: ohne `--agent` startet wie bisher `claude` als Chat; die Ausgabe nennt Werkzeug
    und Oberflaeche."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "claude"
    assert launch[launch.index("--surface") + 1] == "chat"
    out = capsys.readouterr().out
    assert "Werkzeug claude · Oberfläche chat" in out


@pytest.mark.parametrize("kind", ["terminal", "chat"])
def test_e7120_anderes_werkzeug_ohne_surface_und_oberflaeche_gemeldet(auf_welt, capsys, kind):
    """Beispiel 27: `--agent codex` startet in Codex ohne erzwungene Oberflaeche - Orca entscheidet
    nach der Einstellung und meldet `outcome.kind` samt Grund (M25)."""
    w = auf_welt
    w.launch_outcome = kind
    w.launch_receipt = "user setting"
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "--surface" not in launch
    assert f"Werkzeug codex · Oberfläche {kind} (user setting)" in capsys.readouterr().out


def test_e7120_fehlende_oberflaeche_wird_nicht_geraten(auf_welt, capsys):
    """Fehlt `outcome.kind`, steht ausdruecklich "Oberfläche nicht gemeldet" - keine geratene
    Oberflaeche."""
    w = auf_welt
    w.launch_ohne_outcome = True
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Werkzeug codex · Oberfläche nicht gemeldet" in out
    assert "Oberfläche terminal" not in out and "Oberfläche chat" not in out


@pytest.mark.parametrize("antwort", [
    {},                                                  # agents fehlt
    {"agents": "claude"},                                # agents ist keine Liste
    {"agents": ["claude"]},                              # Eintrag ist kein Objekt
    {"agents": [{"id": "claude"}, {"name": "ohne id"}]},  # Eintrag ohne id
    {"agents": [{"id": ""}]},                            # leere id
    ["claude"],                                          # Antwort ist keine Liste von Eintraegen
])
def test_e7120_kaputte_installed_antwort_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, antwort):
    """Schema-Fehler der `installed`-Antwort ist Abbruch, kein Ratens und kein Rueckfall auf
    `claude`; vor jeder Aenderung."""
    w = auf_welt
    w.installed_antwort = antwort
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "installierte Werkzeuge nicht lesbar, nichts geaendert" in err
    assert w.log == [("orca", "agent", "installed")]
    assert w.effects == [] and not w.basis_dir.exists()


def test_e7120_unbekanntes_werkzeug_bricht_mit_installierten_ab(auf_welt, capsys):
    """Beispiel 27: ein nicht installierter Wert bricht vor jeder Aenderung mit der Liste ab - kein
    Ticket, kein create, kein Auftrag, keine Marke, kein Launch."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "gibtsnicht"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Werkzeug 'gibtsnicht' ist in Orca nicht installiert" in err
    for i in M25_IDS:
        assert i in err
    assert w.log == [("orca", "agent", "installed")]
    assert not [c for c in w.log if c[0] in ("ticket", "auftrag", "starter", "marke", "board")]
    assert orca_calls(w, "worktree", "create") == [] and orca_calls(w, "agent", "launch") == []
    assert w.effects == [] and not w.basis_dir.exists()


def test_e7120_wiederholungsbefehl_traegt_das_werkzeug(auf_welt, capsys):
    """Der Weg weiter nennt das gewaehlte Werkzeug, sonst startete die Wiederholung in `claude`."""
    w = auf_welt
    w.marke_fehler = True
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Wiederholen: python scripts/orca_ticket.py auf 2700 --agent codex" in err
    assert orca_calls(w, "agent", "launch") == []


# --- #2982: festes Modell im Start-Befehl (`--model`) -------------------------------------------------------------

KARTE_ROUTING = [("opencode", "openai/gpt-6.1-terra"), ("opencode", "opencode-go/deepseek-v4.1-flash"),
                 ("pi", "openai/gpt-6-luna")]


@pytest.fixture
def karte(monkeypatch):
    """Attrappe an der Karten-Grenze, damit die Faelle nicht an der gepflegten Referenz haengen."""
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene", lambda: list(KARTE_ROUTING))


def nichts_geaendert(w):
    assert w.log == [("orca", "agent", "installed")]
    assert w.effects == [] and not w.basis_dir.exists()


def test_2982_vorgabe_steht_in_der_echten_modellkarte():
    """Die Vorgabe-Konstante ist in der echten Karte freigegeben - sonst braeche jeder OpenCode-Start ab."""
    import modellkarte
    assert ("opencode", ot.OPENCODE_VORGABE_MODELL) in modellkarte.routing_freigegebene()


def test_2982_opencode_ohne_model_startet_mit_vorgabe(auf_welt, capsys, karte):
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--model") + 1] == "openai/gpt-6.1-terra"
    assert "--surface" not in launch
    assert "Werkzeug opencode · Modell openai/gpt-6.1-terra · Oberfläche" in capsys.readouterr().out


def test_2982_freigegebenes_model_wird_durchgereicht(auf_welt, capsys, karte):
    w = auf_welt
    modell = "opencode-go/deepseek-v4.1-flash"
    assert ot.main(["auf", "2700", "--agent", "opencode", "--model", modell], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch.count("--model") == 1 and launch[launch.index("--model") + 1] == modell
    assert f"Modell {modell}" in capsys.readouterr().out


@pytest.mark.parametrize("modell", ["opencode/big-pickle", "openai/gpt-6-luna", ""])
def test_2982_nicht_freigegebenes_model_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, karte, modell):
    """Auch ein nur fuer ein anderes Werkzeug freigegebener oder leerer Wert wird abgelehnt."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode", "--model", modell], naht=w) == 1
    err = capsys.readouterr().err
    assert f"Modell {modell!r} ist fuer das Werkzeug 'opencode' nicht freigegeben" in err
    assert "freigegeben: openai/gpt-6.1-terra, opencode-go/deepseek-v4.1-flash; nichts geaendert" in err
    nichts_geaendert(w)


def test_2982_entzogene_vorgabe_bricht_ab_statt_auszuweichen(auf_welt, capsys, monkeypatch):
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene",
                        lambda: [("opencode", "opencode-go/deepseek-v4.1-flash")])
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 1
    assert "'openai/gpt-6.1-terra' ist fuer das Werkzeug 'opencode' nicht freigegeben" in capsys.readouterr().err
    nichts_geaendert(w)


@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
def test_2982_model_ohne_karten_freigabe_des_werkzeugs_bricht_ab(auf_welt, capsys, karte, werkzeug):
    """Die Karten-Attrappe fuehrt fuer diese Werkzeuge nichts: kein stilles Ignorieren."""
    w = auf_welt
    argv = ["auf", "2700", "--agent", werkzeug, "--model", "openai/gpt-6.1-terra"]
    assert ot.main(argv, naht=w) == 1
    err = capsys.readouterr().err
    assert "kein Modell mit Freigabe `routing`; nichts geaendert" in err and repr(werkzeug) in err
    nichts_geaendert(w)


@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
def test_2982_andere_werkzeuge_ohne_model_unveraendert_und_ohne_karte(auf_welt, capsys, monkeypatch, werkzeug):
    """Ohne `--model` geht kein `--model` an Orca, und die Karte wird nicht gelesen."""
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene",
                        lambda: pytest.fail("Karte darf nicht gelesen werden"))
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", werkzeug], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    flags = [a for a in launch[:-1] if a.startswith("--")]
    erwartet = ["--agent"] + (["--surface"] if werkzeug == "claude" else []) + ["--worktree", "--prompt"]
    assert flags == erwartet
    assert "Modell" not in capsys.readouterr().out


@pytest.mark.parametrize("fehler", ["drift", "datei"])
def test_2982_karten_lesefehler_bricht_laut_ab(auf_welt, capsys, monkeypatch, fehler):
    import modellkarte
    exc = modellkarte.ModellkarteError("Drift") if fehler == "drift" else FileNotFoundError("Karte weg")

    def kaputt():
        raise exc

    monkeypatch.setattr(modellkarte, "routing_freigegebene", kaputt)
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 1
    err = capsys.readouterr().err
    assert f"Modellkarte nicht lesbar ({exc})" in err and "nicht freigegeben" not in err
    nichts_geaendert(w)


@pytest.mark.parametrize("modell", [None, "opencode-go/deepseek-v4.1-flash"])
def test_2982_wiederholungsbefehl_traegt_model_nur_wenn_gesetzt(auf_welt, capsys, karte, modell):
    w = auf_welt
    w.marke_fehler = True
    argv = ["auf", "2700", "--agent", "opencode"] + (["--model", modell] if modell else [])
    assert ot.main(argv, naht=w) == 1
    zusatz = f" --model {modell}" if modell else ""
    zeilen = capsys.readouterr().err.rstrip().splitlines()
    assert zeilen[-1].endswith(f"Wiederholen: python scripts/orca_ticket.py auf 2700 --agent opencode{zusatz}")


def test_naht_sitzung_offen_liest_places(monkeypatch):
    """Einwand 1, echte Naht: der Chat-Zustand kommt aus `orca agent show ... --json` (`places`);
    ein fehlendes Feld ist ein Schema-Fehler, kein stilles "geschlossen"."""
    n = ot.Naht()
    aufrufe = []

    def orca(*args):
        aufrufe.append(args)
        assert args[:2] == ("agent", "show")
        return {"places": [{"orcaSessionId": "s-1"}]} if args[2].endswith("s-1") else {"places": []}

    monkeypatch.setattr(n, "orca", orca)
    assert n.sitzung_offen("s-1") is True
    assert n.sitzung_offen("s-2") is False
    assert aufrufe == [("agent", "show", "orca_session_id:s-1"), ("agent", "show", "orca_session_id:s-2")]
    monkeypatch.setattr(n, "orca", lambda *a: {"kein places": 1})
    with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
        n.sitzung_offen("s-1")


@pytest.mark.parametrize("antwort", [{"places": None}, {"places": {}}, {"places": "offen"},
                                     {"places": 0}, {}, None, []])
def test_naht_sitzung_offen_nur_echte_liste_zaehlt(monkeypatch, antwort):
    """Einwand 3 (Runde 3): `null`, fehlend oder ein anderer Typ ist kein "geschlossen" (`[]`),
    sondern ein unlesbarer Zustand - Abbruch vor dem Launch statt doppeltem Start."""
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: antwort)
    with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
        n.sitzung_offen("s-1")


def test_naht_sitzungen_teilen_echter_ablauf(monkeypatch):
    """Einwand 1, echter Ablauf: laufende Zustaende gelten ohne `agent show` als erreichbar, `done`
    fragt den Chat-Zustand, eine fehlende Id wird nicht geprueft (nicht pruefbar -> erreichbar)."""
    n = ot.Naht()
    gelistet = [{"orcaSessionId": "a", "state": "working"},
                {"orcaSessionId": "b", "state": "done"},
                {"orcaSessionId": "c", "state": "done"},
                {"state": "done"}]
    monkeypatch.setattr(n, "sitzungen_im", lambda ordner: list(gelistet))
    gefragt = []

    def offen(sid):
        gefragt.append(sid)
        return sid == "b"

    monkeypatch.setattr(n, "sitzung_offen", offen)
    erreichbar, beendet = ot.sitzungen_teilen(n, Path("X:/irgendein/ordner"))
    assert [a.get("orcaSessionId") for a in erreichbar] == ["a", "b", None]
    assert [a.get("orcaSessionId") for a in beendet] == ["c"]
    assert gefragt == ["b", "c"]
    monkeypatch.setattr(n, "sitzungen_im", lambda ordner: [{"orcaSessionId": "x", "state": "fertig"}])
    with pytest.raises(ot.Abbruch, match="unbekannter Zustand"):
        ot.sitzungen_teilen(n, Path("X:/irgendein/ordner"))


def test_naht_auftrag_schreiben_echte_legacy_form(tmp_path, monkeypatch):
    """Einwand 7: die echte Naht-Huelle `Naht.auftrag_schreiben` schreibt die Legacy-Auftragsdatei
    (Rolle, erster Schritt, info/exclude-Eintrag) und fasst keinen Vertrauens-Haken an."""
    n = ot.Naht()
    monkeypatch.setattr(n.legacy, "_issue_projekt", lambda issue: None)  # keine gh-Marke-Lesung
    exclude = tmp_path / "info" / "exclude"
    monkeypatch.setattr(n.legacy, "git",
                        lambda *a, **k: SimpleNamespace(stdout=str(exclude)))  # git-path nur gestoert
    ordner = tmp_path / "ordner"
    ordner.mkdir()
    issue = {"number": 2700, "title": "Legacy Form", "url": "https://x/y/2700", "body": "Zieltext"}
    n.auftrag_schreiben(ordner, issue, "mini")
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.startswith("# Auftrag zu Ticket #2700: Legacy Form")
    assert "## Rolle\nMini: Du führst dieses Ticket als Delegator" in text
    assert "## Erster Schritt" in text
    assert "/Auftrag.md" in exclude.read_text(encoding="utf-8")


def test_naht_repo_id_ueber_git_common_dir(monkeypatch, tmp_path):
    """Befund Chef #867: Orca meldet das Repo am Anmelde-Ordner (Chef-Worktree 867), nicht am
    Hauptordner - die Zuordnung laeuft über das gemeinsame Git-Verzeichnis (git-common-dir),
    nicht über den Pfad."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    chef = tmp_path / "chef-867"
    chef.mkdir()
    gemeinsam = str(haupt / ".git")
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-1", "path": str(chef), "kind": "git"},
        {"id": "r-2", "path": str(tmp_path / "fehlt"), "kind": "git"}]})
    aufrufe = []

    def git(*args, cwd=None, erlaubt=(0,)):
        aufrufe.append((args, str(cwd)))
        verz = gemeinsam if str(cwd) in (str(haupt), str(chef)) else "C:/irgendwo/.git"
        return SimpleNamespace(stdout=verz, returncode=0)

    monkeypatch.setattr(n, "git", git)
    assert n.repo_id() == "r-1"
    assert aufrufe[0][0] == ("rev-parse", "--path-format=absolute", "--git-common-dir")
    assert [a[1] for a in aufrufe] == [str(haupt), str(chef)]  # fehlender Pfad: kein git-Aufruf


def test_naht_repo_id_zwei_repos_mit_gleichem_common_dir_bricht_ab(monkeypatch, tmp_path):
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *aufruf: {"repos": [
        {"id": "r-1", "path": str(a), "kind": "git"},
        {"id": "r-2", "path": str(b), "kind": "git"}]})
    monkeypatch.setattr(n, "git", lambda *args, cwd=None, erlaubt=(0,):
                        SimpleNamespace(stdout=str(haupt / ".git"), returncode=0))
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "2 Treffer" in text and "r-1" in text and "r-2" in text
    assert str(a) in text and str(b) in text


def test_naht_repo_id_fehlender_pfad_uebersprungen_und_genannt(monkeypatch, tmp_path):
    """Repo mit nicht vorhandener Pfadangabe: kein git-Aufruf, kein stiller Rückfall - der
    Abbruch nennt Id und Pfad mit dem Grund."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-9", "path": str(tmp_path / "weggeraeumt"), "kind": "git"}]})
    git_orte = []

    def git(*args, cwd=None, erlaubt=(0,)):
        git_orte.append(str(cwd))
        return SimpleNamespace(stdout=str(haupt / ".git"), returncode=0)

    monkeypatch.setattr(n, "git", git)
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "0 Treffer" in text and "r-9" in text and "nicht feststellbar" in text
    assert git_orte == [str(haupt)]


def test_naht_repo_id_nur_git_repos_zaehlen(monkeypatch, tmp_path):
    """Ein Repo ohne kind:git ist kein Kandidat; die Fehlermeldung nennt es mit Grund."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-x", "path": str(haupt), "kind": "anderes"}]})
    monkeypatch.setattr(n, "git", lambda *args, cwd=None, erlaubt=(0,):
                        SimpleNamespace(stdout=str(haupt / ".git"), returncode=0))
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "0 Treffer" in text and "r-x" in text and "nicht betrachtet" in text


# --- E7.11a: Eltern-Zuordnung beim Start ------------------------------------------------------------------------

def test_auf_eltern_aus_sitzung_nicht_aus_cwd(auf_welt):
    """Der Selektor folgt der Sitzung: liegt ihr Worktree anderswo als das Arbeitsverzeichnis, zaehlt
    ihr Worktree; zwei Orte mit derselben worktreeId bleiben eindeutig."""
    w = auf_welt
    wt = "repo-uuid::X:/ganz/anderer/mini"
    w.starter_agenten = [{"orcaSessionId": "sess-mini-1", "worktreeId": wt}] * 2
    w.starter_eintraege = [{"id": wt, "path": "X:/ganz/anderer/mini", "branch": "refs/heads/ticket/872-mini"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--parent-worktree") + 1] == "id:" + wt
    assert "--no-parent" not in create


def test_auf_titel_uebergibt_eltern_und_bestimmt_sie_vor_dem_ticket(auf_welt):
    w = auf_welt
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--parent-worktree") + 1] == "id:" + w.starter_wt
    assert w.log.index(("orca", "agent", "list")) < next(i for i, c in enumerate(w.log) if c[0] == "ticket")


@pytest.mark.parametrize("feld,wert,ursache", [
    ("starter_agenten", [], "fuehrt die startende Sitzung sess-mini-1 nicht"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1"}], "ohne gueltige worktreeId"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1", "worktreeId": None}], "ohne gueltige worktreeId"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1", "worktreeId": "r::a"},
                         {"orcaSessionId": "sess-mini-1", "worktreeId": "r::b"}], "steht in mehreren Worktrees"),
    ("agenten_gekuerzt", True, "Orca-Sitzungsliste unvollstaendig"),
    ("starter_eintraege", [], "0-mal in `orca worktree list`"),
    ("starter_eintraege", "doppelt", "2-mal in `orca worktree list`"),
    ("orca_liste_gekuerzt", True, "Orca-Worktree-Liste unvollstaendig"),
])
@pytest.mark.parametrize("argv", [["auf", "2700"], ["auf", "--titel", "Anderer Bau", "--eigenstaendig"]])
def test_auf_eltern_nicht_eindeutig_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, feld, wert, ursache, argv):
    w = auf_welt
    setattr(w, feld, w.starter_eintraege * 2 if wert == "doppelt" else wert)
    assert ot.main(argv, naht=w) == 1
    err = capsys.readouterr().err
    assert ursache in err and "Eltern-Worktree nicht bestimmbar, nichts geaendert" in err
    # Nur Lese-Aufrufe (`agent installed`, `agent list`); bei `--titel` entsteht nicht einmal das Ticket.
    assert all(c[1:] == ("agent", "installed") or c[2] == "list" for c in w.log if c[0] == "orca")
    erwartet = [] if "--titel" in argv else [("ticket", "2700", None, None, None)]
    assert [c for c in w.log if c[0] != "orca"] == erwartet
    assert w.effects == [] and not w.basis_dir.exists()


def test_auf_bestandsordner_bricht_ohne_eltern_selektor_nicht_ab(auf_welt, capsys):
    """Ohne Neuanlage gibt es kein `create`; der Selektor wird nur lesend fuer `Starter-Ticket:`
    bestimmt (E7.11k) und sein Fehlen ist eine WARNUNG, kein Abbruch."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    w.log.clear()
    w.starter_agenten = []
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "agent", "list")) == 1 and orca_calls(w, "worktree", "create") == []
    warnung = capsys.readouterr().out.splitlines()[-1].split("WARNUNG: ", 1)[1]
    assert "Starter-Nummer nicht bestimmbar" in warnung and "nichts geaendert" not in warnung


def test_alle_pruefen_meldet_fortschritt_je_ordner_ohne_fetch(welt, capsys):
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    err = capsys.readouterr().err
    assert "[1/2] pruefe" in err and "[2/2] pruefe" in err and " s)" in err
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)


def test_alle_pruefen_nummeriert_nur_gepruefte_und_eigener_ordner_mit_urteil(welt, capsys):
    """Einwand 5: der Hauptordner zaehlt nicht mit; der eigene Ordner bekommt Fortschrittszeile
    und Urteil wie jeder andere."""
    welt.ziele = [(welt.caller, "ticket/2222-eigener"), (welt.target, welt.zweig),
                  (welt.caller.parent / "mainordner", "main"),
                  (welt.caller.parent / "detached", "fremder-zweig")]
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    err = capsys.readouterr().err
    zeilen = err.splitlines()
    assert f"[1/3] pruefe {welt.caller} ..." in zeilen[0]
    assert "    eigener Ordner, bleibt stehen (" in zeilen[1] and zeilen[1].endswith(" s)")
    assert f"[2/3] pruefe {welt.target} ..." in zeilen[2]
    assert "[4/" not in err  # der Hauptordner (`main`) ist uebersprungen und unnummeriert
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)


def test_alle_pruefen_wirkend_meldet_fortschritt(welt, capsys):
    """Einwand 5: auch der wirkende Sammel-Lauf bekommt dieselben Lebenszeichen."""
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    err = capsys.readouterr().err
    assert "[1/1] pruefe" in err and "    raeumbar (" in err and err.rstrip().endswith("s)")
    assert not welt.target.exists()  # der Lauf war wirkend, nicht nur lesend


# --- E7.11e: `lage` - Orca-Zustand je offenem Ticket, ausschliesslich ersetzte Naht ------------------------------

class FakeLage:
    """Fake-Naht fuer `lage`: nur die Orca-/gh-Grenze ersetzt; `sitzungen_im`/`sitzung_offen` sind die
    echten `Naht`-Methoden (so laeuft `agenten_aus` mit ihrer strengen Vollstaendigkeits-Pruefung mit)."""

    def __init__(self):
        self.worktrees = []
        self.truncated = False
        self.agenten = {}
        self.shows = {}
        self.tickets = []
        self.aufrufe = []
        self.worktree_fehler = None
        self.gh_fehler = None
        self.ausgelassen = []          # omittedHostIds der lokalen Liste
        self.selektoren = []           # omittedHostSelectors der lokalen Liste
        self.fremd = {}                # Selektor-Name -> Antwort-Felder von `worktree list --environment`
        self.fremd_fehler = None

    def werkstuecke(self, nr):
        return []

    def orca(self, *args):
        self.aufrufe.append(("orca", *args))
        if self.worktree_fehler is not None and args[:2] == ("worktree", "list"):
            raise ot.OrcaAusfall(self.worktree_fehler)
        if args[:3] == ("worktree", "list", "--environment"):
            if self.fremd_fehler is not None:
                raise ot.OrcaAusfall(self.fremd_fehler)
            antwort = {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
            antwort.update(self.fremd[args[3]])
            return antwort
        if args[:2] == ("worktree", "list"):
            scope = {"omittedHostIds": list(self.ausgelassen)}
            if self.selektoren:
                scope["omittedHostSelectors"] = list(self.selektoren)
            return {"worktrees": list(self.worktrees), "truncated": self.truncated,
                    "hostScope": scope}
        if args[:2] == ("agent", "list"):
            umgebung = ("--environment", args[3]) if args[2] == "--environment" else ()
            pfad = args[2 + len(umgebung) + 1][len("path:"):]
            return {"agents": list(self.agenten.get(pfad, [])), "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("agent", "show"):
            sid = args[-1][len("orca_session_id:"):]
            return self.shows[sid]
        raise AssertionError(args)

    def gh(self, *args):
        self.aufrufe.append(("gh", *args))
        if self.gh_fehler is not None:
            raise ot.Abbruch(self.gh_fehler)
        assert args[:3] == ("issue", "list", "--state")
        return json.dumps(self.tickets)


@pytest.fixture
def lage_welt(monkeypatch):
    w = FakeLage()
    # echte Sitzungs-/Chat-Logik der Naht (agenten_aus, chat_offen) auf dem Fake
    monkeypatch.setattr(FakeLage, "sitzungen_im", ot.Naht.sitzungen_im, raising=False)
    monkeypatch.setattr(FakeLage, "sitzung_offen", ot.Naht.sitzung_offen, raising=False)
    return w


def ordner_mit(w, nr, agents, *, zweig=None):
    pfad = f"X:/worktrees/{nr}"
    w.worktrees.append({"id": "r::" + pfad, "path": pfad,
                        "branch": "refs/heads/" + (zweig or f"ticket/{nr}-kurz")})
    w.agenten[pfad] = agents
    return pfad


def test_lage_arbeitet_fertig_geschlossen_in_einer_ausgabe(lage_welt, capsys):
    """Beispiel 23: zwei offene Tickets - eines arbeitet, eines hat einen geschlossenen Chat; je
    Ticket eine Zeile mit Nummer, Zustand und Marke."""
    w = lage_welt
    p1 = ordner_mit(w, 2700, [{"orcaSessionId": "s1", "state": "working",
                               "updatedAt": 2, "lastAssistantMessage": "ZWISCHENSTAND: baue"}])
    ordner_mit(w, 2701, [{"orcaSessionId": "s2", "state": "done", "updatedAt": 3,
                          "lastAssistantMessage": None}])
    w.shows = {"s2": {"places": []}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]},
                 {"number": 2701, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen == ["#2700 · arbeitet · ZWISCHENSTAND", "#2701 · geschlossen · -"]
    # je Ordner der path:-Selektor; kein Schreibaufruf
    assert ("orca", "agent", "list", "--worktree", "path:" + p1) in w.aufrufe
    # nur lesende Orca-Aufrufe (`worktree list`, `agent list`, `agent show`)
    lesend = {("worktree", "list"), ("agent", "list"), ("agent", "show")}
    assert all(a[1:3] in lesend for a in w.aufrufe if a[0] == "orca")


def test_lage_fertig_ist_done_mit_offenem_chat(lage_welt, capsys):
    w = lage_welt
    ordner_mit(w, 2702, [{"orcaSessionId": "s3", "state": "done", "updatedAt": 1,
                          "lastAssistantMessage": "FERTIG: gelandet"}])
    w.shows = {"s3": {"places": [{"orcaSessionId": "s3"}]}}
    w.tickets = [{"number": 2702, "labels": []}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2702 · fertig · FERTIG · Marke laeuft fehlt"


def test_lage_marke_kommt_von_der_juengsten_meldung(lage_welt, capsys):
    """F9: `lastAssistantMessage` der juengsten Sitzung (updatedAt) traegt die Marke; Markdown-Zeichen
    davor sind erlaubt (`ruhe.marke_von`), die Marke steht aber nur am Anfang."""
    w = lage_welt
    ordner_mit(w, 2703, [
        {"orcaSessionId": "alt", "state": "done", "updatedAt": 10,
         "lastAssistantMessage": "ZWISCHENSTAND: alt"},
        {"orcaSessionId": "neu", "state": "done", "updatedAt": 20,
         "lastAssistantMessage": "**BLOCKER:** Zugang fehlt"},
    ])
    w.shows = {"alt": {"places": [{"orcaSessionId": "alt"}]},
               "neu": {"places": [{"orcaSessionId": "neu"}]}}
    w.tickets = [{"number": 2703, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2703 · fertig · BLOCKER"


def test_lage_marke_aus_juengster_meldung_ueber_alle_zustaende(lage_welt, capsys):
    """Einwand 1 (Audit 5b9f6030a67d): der Zustand folgt weiter dem Rang, die Marke kommt aber vom
    Anfang der letzten Meldung ueber ALLE Sitzungen des Ordners - hier von der juengeren fertigen
    (`done`, Chat zu) Sitzung; der alte Weg haette die Marke nur unter dem ranghoechsten Zustand
    gesucht und "ZWISCHENSTAND" der aelteren arbeitenden Sitzung gezeigt."""
    w = lage_welt
    ordner_mit(w, 2712, [
        {"orcaSessionId": "alt", "state": "working", "updatedAt": 10,
         "lastAssistantMessage": "ZWISCHENSTAND: baue"},
        {"orcaSessionId": "neu", "state": "done", "updatedAt": 20,
         "lastAssistantMessage": "FERTIG: gelandet"},
    ])
    w.shows = {"neu": {"places": []}}
    w.tickets = [{"number": 2712, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2712 · arbeitet · FERTIG"


def test_lage_unbekannt_ohne_listeneintrag_ist_nicht_geschlossen(lage_welt, capsys):
    """M22: ein fehlender Listeneintrag heisst "unbekannt (keine Sitzung gelistet)", nie
    "geschlossen"; ebenso fehlende Sitzungs-Id und unbekannter Zustand - je Ticket, kein Abbruch."""
    w = lage_welt
    ordner_mit(w, 2704, [])                                     # keine Sitzung gelistet
    ordner_mit(w, 2705, [{"state": "done"}])                     # Id fehlt
    ordner_mit(w, 2706, [{"orcaSessionId": "y", "state": "fertig"}])  # Zustand unbekannt
    w.tickets = [{"number": n, "labels": []} for n in (2704, 2705, 2706)]
    assert ot.main(["lage"], naht=w) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen == [
        "#2704 · unbekannt (keine Sitzung gelistet) · - · Marke laeuft fehlt",
        ("#2705 · unbekannt (Sitzung ohne Id: Sitzungs-Id fehlt, Chat-Zustand nicht pruefbar) · - "
         "· Marke laeuft fehlt"),
        "#2706 · unbekannt (Sitzung y: unbekannter Zustand 'fertig') · - · Marke laeuft fehlt",
    ]


def test_lage_ticket_ohne_ordner_und_marke_ohne_ordner(lage_welt, capsys):
    """Kein Ticket-Ordner in Orca heisst "unbekannt (kein Ticket-Ordner in Orca)"; die Marke `laeuft`
    ohne Ordner wird ausdruecklich genannt (kein stilles Weglassen)."""
    w = lage_welt
    w.tickets = [{"number": 2707, "labels": [{"name": "laeuft"}]},
                 {"number": 2708, "labels": []}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [
        "#2707 · unbekannt (kein Ticket-Ordner in Orca) · - · Marke laeuft ohne Ticket-Ordner",
        "#2708 · unbekannt (kein Ticket-Ordner in Orca) · -",
    ]


def _razer_welt(w):
    """Lokal #2700 (arbeitet); Zweitrechner `razer` ist ausgelassen und fuehrt #2701."""
    ordner_mit(w, 2700, [{"orcaSessionId": "s1", "state": "working", "updatedAt": 2,
                          "lastAssistantMessage": "ZWISCHENSTAND: baue"}])
    w.ausgelassen = ["runtime:8b1cf16a"]
    w.selektoren = [{"hostId": "runtime:8b1cf16a", "selector": "--environment razer"}]
    fremd = {"id": "r::C:/razer/2701", "path": "C:/razer/2701", "branch": "refs/heads/ticket/2701-kurz"}
    w.agenten["C:/razer/2701"] = [{"orcaSessionId": "s2", "state": "working", "updatedAt": 3,
                                   "lastAssistantMessage": "FERTIG: ok"}]
    w.fremd = {"razer": {"worktrees": [fremd]}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]},
                 {"number": 2701, "labels": [{"name": "laeuft"}]}]


def test_lage_laedt_ausgelassenen_fremd_host_ueber_selektor_nach(lage_welt, capsys):
    """#3347: omittedHostIds mit Selektor bricht `lage` nicht ab; lokale und Razer-Tickets erscheinen,
    der Razer-Ordner wird ueber `--environment razer` abgefragt."""
    w = lage_welt
    _razer_welt(w)
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == ["#2700 · arbeitet · ZWISCHENSTAND",
                                                    "#2701 · arbeitet · FERTIG"]
    assert ("orca", "worktree", "list", "--environment", "razer") in w.aufrufe
    assert ("orca", "agent", "list", "--environment", "razer", "--worktree",
            "path:C:/razer/2701") in w.aufrufe
    assert all(a[1] in ("worktree", "agent") and a[2] in ("list", "show") for a in w.aufrufe
               if a[0] == "orca")


def test_lage_ausgelassener_host_ohne_selektor_bricht_laut_ab(lage_welt, capsys):
    w = lage_welt
    _razer_welt(w)
    w.selektoren = []
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "runtime:8b1cf16a" in aus.err and "ohne nutzbaren Selektor" in aus.err


@pytest.mark.parametrize("fremd", [
    {"truncated": True},
    {"hostScope": {"omittedHostIds": ["noch-einer"]}},
])
def test_lage_gekuerzte_nachlade_liste_bricht_laut_ab(lage_welt, capsys, fremd):
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"].update(fremd)
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "runtime:8b1cf16a" in aus.err and "Nachlade-Liste" in aus.err


def test_lage_fremd_host_nicht_erreichbar_ist_laut_unvollstaendig(lage_welt, capsys):
    """#3347 Runde 2: razer offline -> lokale Tickets normal, Ticket ohne Ordner `unbekannt (Host ...
    nicht erreichbar ...)`, Kopf/Fuss auf stdout, WARNUNG mit Host und Grund auf stderr, Exit 3."""
    w = lage_welt
    _razer_welt(w)
    w.fremd_fehler = "remote_runtime_unavailable"
    assert ot.main(["lage"], naht=w) == 3
    aus = capsys.readouterr()
    zeilen = aus.out.splitlines()
    assert zeilen[0].startswith("UNVOLLSTAENDIG") and zeilen[-1].startswith("UNVOLLSTAENDIG")
    assert zeilen[1:-1] == [
        "#2700 · arbeitet · ZWISCHENSTAND",
        ("#2701 · unbekannt (Host runtime:8b1cf16a (--environment razer) nicht erreichbar; "
         "Ordner kann dort liegen) · -"),
    ]
    assert "WARNUNG" in aus.err and "runtime:8b1cf16a" in aus.err and "remote_runtime_unavailable" in aus.err


def test_lage_orca_ausfall_nennt_grund_statt_leerer_liste(lage_welt, capsys):
    """Antwortet Orca nicht, steht ausdruecklich "Orca nicht erreichbar: <Grund>", Exit != 0, und es
    wird keine (leere) Liste ausgegeben."""
    w = lage_welt
    w.worktree_fehler = "orca: Exit 1: Verbindung abgelehnt"
    w.tickets = [{"number": 2700, "labels": []}]
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert aus.err.strip().startswith("Orca nicht erreichbar: orca: Exit 1: Verbindung abgelehnt")


def test_lage_naht_uebersetzt_orca_ausfall(monkeypatch, capsys):
    """Echte Naht: ein gescheiterter `orca`-Aufruf (Exit/kein JSON) erreicht `lage` als OrcaAusfall -
    kein Abbruch ueber eine halbe Lage."""
    n = ot.Naht()
    monkeypatch.setattr(n, "prozess", lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("Exit 127: orca fehlt")))
    assert ot.main(["lage"], naht=n) == 1
    err = capsys.readouterr().err
    assert "Orca nicht erreichbar: Exit 127: orca fehlt" in err


def _grenz_naht(monkeypatch, huelle):
    """Echte Naht mit gespielter Orca-Huelle: `huelle` liefert den rohen JSON-Text der
    vollstaendigen Umschlag-Antwort ({id, ok, result}; Beleg e7_10_f9_pull_probe.json)."""
    n = ot.Naht()
    monkeypatch.setattr(n, "werkstuecke", lambda nr: [])     # Platten-Suche: keine echte Ablage lesen
    monkeypatch.setattr(n, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout=huelle(argv[1:]), stderr=""))
    return n


def _umschlag(inhalt):
    return json.dumps({"id": "e0", "ok": True, "result": inhalt})


def test_lage_ok_ohne_result_trifft_nur_dieses_ticket(monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): `orca agent list` antwortet ok:true ohne `result` - an der
    echten Huelle ein benannter Abbruch (kein KeyError); `lage` zeigt nur dieses Ticket als
    "unbekannt (<Ursache>)", die Zeile des anderen Tickets steht."""
    def huelle(args):
        if args[:2] == ["worktree", "list"]:
            return _umschlag({"worktrees": [
                {"id": "r::X:/wt/2712", "path": "X:/wt/2712", "branch": "refs/heads/ticket/2712-kurz"},
                {"id": "r::X:/wt/2713", "path": "X:/wt/2713", "branch": "refs/heads/ticket/2713-kurz"}],
                "truncated": False, "hostScope": {"omittedHostIds": []}})
        assert args[:2] == ["agent", "list"]
        pfad = args[3][len("path:"):]
        if pfad.endswith("2712"):                      # ok:true ohne result
            return '{"id": "e1", "ok": true}'
        return _umschlag({"agents": [{"orcaSessionId": "w", "state": "working", "updatedAt": 1,
                                      "lastAssistantMessage": "ZWISCHENSTAND: laeuft"}],
                          "truncated": False, "hostScope": {"omittedHostIds": []}})
    n = _grenz_naht(monkeypatch, huelle)
    monkeypatch.setattr(n, "gh", lambda *a: json.dumps(
        [{"number": 2712, "labels": []}, {"number": 2713, "labels": []}]))
    assert ot.main(["lage"], naht=n) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[0] == ("#2712 · unbekannt (Sitzungsliste unlesbar: orca agent list --worktree "
                         "path:X:/wt/2712: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen)"
                         " · - · Marke laeuft fehlt")
    assert zeilen[1] == "#2713 · arbeitet · ZWISCHENSTAND · Marke laeuft fehlt"


def test_lage_ok_ohne_result_beim_chat_zustand_trifft_nur_dieses_ticket(monkeypatch, capsys):
    """Einwand 2, zweite Ticket-Naht: `orca agent show` antwortet ok:true ohne `result` - auch das
    bleibt je Ticket "unbekannt (<Ursache>)", die Nachbar-Zeile steht."""
    def huelle(args):
        if args[:2] == ["worktree", "list"]:
            return _umschlag({"worktrees": [
                {"id": "r::X:/wt/2714", "path": "X:/wt/2714", "branch": "refs/heads/ticket/2714-kurz"},
                {"id": "r::X:/wt/2715", "path": "X:/wt/2715", "branch": "refs/heads/ticket/2715-kurz"}],
                "truncated": False, "hostScope": {"omittedHostIds": []}})
        if args[:2] == ["agent", "list"]:
            pfad = args[3][len("path:"):]
            if pfad.endswith("2715"):                  # Nachbar: arbeitet, braucht kein agent show
                return _umschlag({"agents": [{"orcaSessionId": "w", "state": "working", "updatedAt": 1,
                                              "lastAssistantMessage": "ZWISCHENSTAND: laeuft"}],
                                  "truncated": False, "hostScope": {"omittedHostIds": []}})
            return _umschlag({"agents": [{"orcaSessionId": "d", "state": "done", "updatedAt": 1,
                                          "lastAssistantMessage": None}],
                              "truncated": False, "hostScope": {"omittedHostIds": []}})
        assert args[:2] == ["agent", "show"]
        sid = args[2][len("orca_session_id:"):]
        return '{"id": "e1", "ok": true}' if sid == "d" else _umschlag({"places": []})
    n = _grenz_naht(monkeypatch, huelle)
    monkeypatch.setattr(n, "gh", lambda *a: json.dumps(
        [{"number": 2714, "labels": []}, {"number": 2715, "labels": []}]))
    assert ot.main(["lage"], naht=n) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[0] == ("#2714 · unbekannt (Sitzung d: Chat-Zustand nicht lesbar "
                         "(orca agent show orca_session_id:d: ok:true, aber result fehlt; "
                         "Orca-Antwort-Schema pruefen)) · - · Marke laeuft fehlt")
    assert zeilen[1] == "#2715 · arbeitet · ZWISCHENSTAND · Marke laeuft fehlt"


def test_orca_grenze_result_unbrauchbar_ist_benannt(monkeypatch):
    """Echte Huelle: `ok:true` mit unbrauchbarem `result` ist ein benannter `Abbruch`, `ok` fehlt
    oder ist nicht true (auch bei nicht-Objekt-Antwort) ist `OrcaAusfall` - nie ein stilles KeyError."""
    for roh, art, stueck in (
        ('{"id": "e1", "ok": true}', ot.Abbruch, "result fehlt"),
        ('{"id": "e1", "ok": true, "result": "kaputt"}', ot.Abbruch, "result ist str, weder Objekt noch Liste"),
        ('{"id": "e1", "ok": true, "result": null}', ot.Abbruch, "result ist NoneType, weder Objekt noch Liste"),
        ('{"id": "e1"}', ot.OrcaAusfall, "orca:"),
        ('[]', ot.OrcaAusfall, "orca: []"),
    ):
        n = _grenz_naht(monkeypatch, lambda args, roh=roh: roh)
        with pytest.raises(art, match=re.escape(stueck)):
            n.orca("agent", "list")


def test_lage_nicht_startbares_orca_ist_nicht_erreichbar(monkeypatch, capsys):
    """Fehlt das Programm (OSError aus `subprocess.run`), antwortet Orca ebenfalls nicht."""
    n = ot.Naht()

    def fehlt(*a, **k):
        raise FileNotFoundError("orca nicht gefunden")

    monkeypatch.setattr(n, "prozess", fehlt)
    assert ot.main(["lage"], naht=n) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "Orca nicht erreichbar: orca nicht gefunden" in aus.err


@pytest.mark.parametrize(("agents", "zeile"), [
    (["kaputt"], "#2710 · unbekannt (Sitzungseintrag unlesbar: kein Objekt) · -"),
    ([{"orcaSessionId": "a", "state": "working", "updatedAt": 1},
      {"orcaSessionId": "b", "state": "working"}],
     "#2710 · arbeitet · mehrdeutig (juengste Meldung nicht bestimmbar: updatedAt unlesbar)"),
])
def test_lage_unlesbares_feld_trifft_nur_dieses_ticket(lage_welt, capsys, agents, zeile):
    """Ein unlesbares Feld bleibt je Ticket: Einwand 1 (Audit 5b9f6030a67d) zeigt den Zustand
    weiter und weist nur die Marke als "mehrdeutig" aus, wenn bei mehreren Sitzungen das
    Zeitfeld `updatedAt` unlesbar ist; eine einzelne Sitzung braucht kein Zeitfeld."""
    w = lage_welt
    ordner_mit(w, 2710, agents)
    ordner_mit(w, 2711, [{"orcaSessionId": "c", "state": "working"}])
    w.tickets = [{"number": n, "labels": [{"name": "laeuft"}]} for n in (2710, 2711)]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [zeile, "#2711 · arbeitet · -"]


def test_lage_unlesbare_ticketliste_bricht_laut_ab(lage_welt, capsys):
    """Der gh-Weg ist ebenfalls lesend und laut: keine Liste ist nie eine leere Lage."""
    w = lage_welt
    w.gh_fehler = "gh kaputt"
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "ABBRUCH: gh kaputt" in aus.err


def test_lage_mehrere_ordner_je_ticket_ist_unbekannt(lage_welt, capsys):
    w = lage_welt
    ordner_mit(w, 2709, [{"orcaSessionId": "a", "state": "working"}], zweig="ticket/2709-a")
    ordner_mit(w, 2709, [{"orcaSessionId": "b", "state": "working"}], zweig="ticket/2709-b")
    w.tickets = [{"number": 2709, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == \
        "#2709 · unbekannt (2 Ticket-Ordner in Orca, nicht eindeutig) · -"


def test_lage_fuehrt_nur_ticket_zweige(lage_welt):
    """Der Hauptordner (`main`) und fremde Zweige erzeugen keinen Ticket-Eintrag."""
    w = lage_welt
    w.worktrees = [{"id": "r::main", "path": "X:/haupt", "branch": "refs/heads/main"},
                   {"id": "r::fremd", "path": "X:/fremd", "branch": "fremd-zweig"}]
    assert ot.ticket_ordner(w.worktrees, w.werkstuecke) == {}


# E7.11b: Ausgang B (M21b) - Legacy legt das Werkstueck an, Orca bekommt es nachtraeglich.
# Nur Prozess-/Legacy-Effekte ersetzt (V4); Ordnername `<nr>` ist Teil der Zusage.
class FakeFremdAuf(FakeAuf):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.projekt_name = "spiel"
        self.issue["labels"] = [{"name": "projekt:spiel"}]
        self.ablage = tmp_path / "fremd"
        self.haupt = self.ablage / "spiel" / "_haupt"
        self.haupt.mkdir(parents=True)
        self.zweig = "ticket/2700-neuer-bau-test"
        self.fremd_repo = True               # Orca kennt die Grundkopie schon
        self.repo_sicht = "show"             # `repo add` meldet neu mit `hide` (M21)
        self.werkstueck_dir = None
        self.werkstueck_eintrag = None
        self.werkstueck_sichtbar = True      # False: Orca fuehrt den Ordner nicht
        self.werkstueck_fehler = False
        monkeypatch.setattr(self.legacy, "_ablage", lambda: self.ablage)
        monkeypatch.setattr(self.legacy, "_projekt_repo", lambda p: "owner/" + p)

    def grundkopie_pfad(self, projekt):
        assert projekt == "spiel"
        return self.haupt

    def werkstueck_anlegen(self, nr, projekt, zweig):
        self.log.append(("werkstueck", nr, projekt, zweig))
        if self.werkstueck_fehler:
            raise ot.Abbruch("Legacy-Anlage kaputt")
        pfad = self.ablage / projekt / nr
        pfad.mkdir(parents=True, exist_ok=True)
        self.werkstueck_dir = pfad
        if self.werkstueck_sichtbar:
            self.werkstueck_eintrag = {"id": "fremd-id::" + str(pfad), "path": str(pfad),
                                       "repoId": "fremd-id", "branch": "refs/heads/" + zweig,
                                       "parentWorktreeId": None, "childWorktreeIds": []}
        return pfad

    def repo_id(self, pfad=None, *, anlegen=False):
        if pfad is None:
            return super().repo_id()
        # Echte gemeinsame Git-Verzeichnis-Zuordnung samt `repo add`-Reihenfolge.
        return ot.Naht.repo_id(self, pfad, anlegen=anlegen)

    def repo_sichtbar(self, repo_id):
        return ot.Naht.repo_sichtbar(self, repo_id)

    def werkstueck_eintragen(self, *args):
        ot.Naht.werkstueck_eintragen(self, *args)

    def gebunden(self):
        from contextlib import nullcontext
        return nullcontext()

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        cwd = Path(cwd)
        if args[:2] == ("rev-parse", "--path-format=absolute"):
            # Gemeinsames Git-Verzeichnis: das Werkstueck gehoert zur Grundkopie (echte Lage).
            grund = self.haupt if str(cwd).startswith(str(self.ablage)) else self.caller
            return SimpleNamespace(stdout=str(grund / ".git"), returncode=0)
        if args[0] == "symbolic-ref":
            return SimpleNamespace(stdout=self.zweig, returncode=0)
        if args[:3] == ("worktree", "list", "--porcelain") and cwd == self.haupt:
            # Die Grundkopie fuehrt den Werkstueck-Ordner als registrierten Worktree.
            out = (f"worktree {self.werkstueck_dir}\0HEAD abc\0branch refs/heads/{self.zweig}\0\0"
                   if self.werkstueck_dir else "")
            return SimpleNamespace(stdout=out, returncode=0)
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        if args == ("repo", "list"):
            repos = [{"id": "repo-1", "path": str(self.caller), "kind": "git",
                      "externalWorktreeVisibility": "show"}]
            if self.fremd_repo:
                repos.append({"id": "fremd-id", "path": str(self.haupt), "kind": "git",
                              "externalWorktreeVisibility": self.repo_sicht})
            return {"repos": repos}
        if args[:2] == ("repo", "add"):
            self.log.append(("orca", *args))
            assert args == ("repo", "add", "--path", str(self.haupt))
            self.fremd_repo, self.repo_sicht = True, "hide"
            return {"repo": {"id": "fremd-id"}}
        if args[:2] == ("repo", "set"):
            self.log.append(("orca", *args))
            assert args == ("repo", "set", "--repo", "id:fremd-id",
                            "--external-worktree-visibility", "show")
            self.repo_sicht = "show"
            return {"repo": {"id": "fremd-id"}}
        if args[:2] == ("worktree", "set"):
            self.log.append(("orca", *args))
            assert self.werkstueck_eintrag is not None
            assert args == ("worktree", "set", "--worktree", "id:" + self.werkstueck_eintrag["id"],
                            "--parent-worktree", "id:r::" + str(self.basis_dir / "2700"))
            self.werkstueck_eintrag["parentWorktreeId"] = args[5][3:]
            return {"worktree": self.werkstueck_eintrag}
        daten = super().orca(*args)
        if args == ("worktree", "list"):
            steuer_id = None
            for e in daten["worktrees"]:
                e.update(repoId="repo-1", childWorktreeIds=[], parentWorktreeId=None)
                if e["path"] == str(self.basis_dir / "2700"):
                    steuer_id = e["id"]
            if self.werkstueck_eintrag:
                self.werkstueck_eintrag["repoId"] = "fremd-id"
                daten["worktrees"].append(dict(self.werkstueck_eintrag))
                for e in daten["worktrees"]:
                    if e["id"] == steuer_id and self.werkstueck_eintrag["parentWorktreeId"] == steuer_id:
                        e["childWorktreeIds"] = [self.werkstueck_eintrag["id"]]
        return daten


def test_auf_neues_projekt_ticket_marke_und_werkstueck(tmp_path, monkeypatch, capsys):
    """Echter Parser, Ticket-Anlage und Marken-Lesung; nur gh/Orca/Git-Effekte sind Fake."""
    w = FakeFremdAuf(tmp_path, monkeypatch)
    # Keine vorgegebene Projekt-Marke: nur die echte Anlage darf sie erzeugen.
    w.issue["labels"] = []
    w.projekt_name = None
    monkeypatch.setattr(w, "ticket_holen", ot.Naht.ticket_holen.__get__(w))
    monkeypatch.setattr(w, "projekt", ot.Naht.projekt.__get__(w))
    gh_calls = []

    def gh(*args):
        gh_calls.append(args)
        assert args[:2] == ("issue", "create")
        return "https://github.com/o/r/issues/2700\n"

    monkeypatch.setattr(w.legacy, "_gh", gh)
    assert ot.main(["auf", "--titel", "Neuer Bau Test", "--ziel", "Spielziel",
                    "--dringlichkeit", "d2", "--projekt", "spiel", "--eigenstaendig"], naht=w) == 0
    assert gh_calls == [("issue", "create", "--title", "Neuer Bau Test", "--body", "Spielziel",
                         "--label", "dringlichkeit:d2", "--label", "projekt:spiel")]
    assert ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test") in w.log
    assert w.werkstueck_dir == w.ablage / "spiel" / "2700"
    assert w.werkstueck_dir.is_dir()
    assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1 and str(w.werkstueck_dir) in text
    assert "Starter: orca_session_id:sess-mini-1" in text
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert "Sitzung gestartet" in capsys.readouterr().out


@pytest.mark.parametrize("repo_vorhanden", [True, False])
@pytest.mark.parametrize("sicht", ["show", "hide"])
def test_e711b_auf_ausgang_b_legacy_anlage_eltern_und_auftrag(tmp_path, monkeypatch, repo_vorhanden,
                                                               sicht, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.fremd_repo = repo_vorhanden
    w.repo_sicht = sicht
    assert ot.main(["auf", "2700"], naht=w) == 0
    # Genau EIN `worktree create`: der Steuer-Ordner. Kein zweiter Anlageweg fuer Werkstuecke.
    creates = orca_calls(w, "worktree", "create")
    assert len(creates) == 1
    assert creates[0][creates[0].index("--parent-worktree") + 1] == "id:" + w.starter_wt
    assert creates[0][creates[0].index("--name") + 1] == "2700"
    # Legacy-Anlage mit dem Zweig des Steuer-Ordners und Ordnernamen `<nr>`.
    assert ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test") in w.log
    assert w.werkstueck_dir == w.ablage / "spiel" / "2700"
    assert len(orca_calls(w, "repo", "add")) == int(not repo_vorhanden)
    # `repo set show` nur, wenn die Sicht nicht schon `show` ist; frisch angemeldet ist sie `hide`.
    assert len(orca_calls(w, "repo", "set")) == int(not repo_vorhanden or sicht != "show")
    setze = orca_calls(w, "worktree", "set")
    assert len(setze) == 1
    assert setze[0][:5] == ("worktree", "set", "--worktree", "id:" + w.werkstueck_eintrag["id"],
                             "--parent-worktree")
    # Eltern-Kette Mini -> Steuer -> Werkstueck, Kind ist der Fremd-Ordner.
    assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    assert w.werkstueck_eintrag["repoId"] == "fremd-id"
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1
    assert str(w.ablage / "spiel" / "2700") in text
    assert 'Repo `owner/spiel`' in text and "Starter: orca_session_id:sess-mini-1" in text
    assert "--workspace-root" in text and "--build-out-dir" in text
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and str(w.werkstueck_dir) in out.out
    # Wiederholung: nichts doppelt angelegt, derselbe Ordner als Kind bestaetigt.
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert [e for e in w.log if e[0] == "werkstueck"] == [
        ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test")]


def test_e711b_werkstueck_ohne_orca_eintrag_bricht_laut_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.werkstueck_sichtbar = False
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert (w.basis_dir / "2700").is_dir()
    assert orca_calls(w, "agent", "launch") == []
    assert "Orca fuehrt es aber nicht" in capsys.readouterr().err


def test_e711b_legacy_anlage_fehler_laesst_steuer_stehen_ohne_launch(tmp_path, monkeypatch, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.werkstueck_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert (w.basis_dir / "2700").is_dir()
    assert orca_calls(w, "agent", "launch") == []
    err = capsys.readouterr().err
    assert "Legacy-Anlage kaputt" in err and "nichts wird geloescht" in err


def test_e711b_werkstueck_anlegen_legt_ueber_legacy_bibliothek(tmp_path, monkeypatch):
    """Der einzige Anlageweg ist Legacy-`_werkstueck_anlegen`; waehrend des Aufrufs ist die
    Prozess-Naht als Legacy-`git` gebunden, und ein Legacy-`sys.exit` wird zum Abbruch."""
    n = ot.Naht()
    werk = tmp_path / "fremd" / "spiel" / "2700"
    git_calls = []
    monkeypatch.setattr(n, "git", lambda *a, **k: git_calls.append(a) or
                        SimpleNamespace(stdout=str(tmp_path / "exclude"), returncode=0))

    def anlegen(nr, projekt, zweig):
        n.legacy.git("rev-parse", "--git-common-dir", cwd=str(werk))
        werk.mkdir(parents=True)
        return werk

    monkeypatch.setattr(n.legacy, "_werkstueck_anlegen", anlegen)
    assert n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x") == werk
    assert git_calls[0][:2] == ("rev-parse", "--git-common-dir")

    def kaputt(*a):
        raise SystemExit("Legacy kaputt")

    monkeypatch.setattr(n.legacy, "_werkstueck_anlegen", kaputt)
    with pytest.raises(ot.Abbruch, match="Legacy kaputt"):
        n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x")


def test_e711b_werkstueck_eltern_ist_die_eine_erkennung():
    """`lage` und `ende` filtern mit derselben Funktion; ein Ordner mit Eltern-Eintrag im
    GLEICHEN Repo ist kein Werkstueck, ein einseitiger Verweis auch nicht."""
    steuer = {"id": "a::steuer", "path": "X:/steuer", "repoId": "a",
              "branch": "refs/heads/ticket/2700-x", "parentWorktreeId": None,
              "childWorktreeIds": ["b::kind"]}
    kind = {"id": "b::kind", "path": "X:/ablage/2700", "repoId": "b",
            "branch": "refs/heads/ticket/2700-x", "parentWorktreeId": "a::steuer",
            "childWorktreeIds": []}
    nach_id = {e["id"]: e for e in (steuer, kind)}
    assert ot.werkstueck_eltern(nach_id, kind) is steuer
    assert ot.werkstueck_eltern(nach_id, steuer) is None
    # Verweis nur einseitig: kein geratener Treffer.
    ohne = dict(kind, id="b::ohne", path="X:/ablage/ohne")
    assert ot.werkstueck_eltern({e["id"]: e for e in (steuer, ohne)}, ohne) is None
    # gleiches Repo: Sitzungs-/Geschwister-Ordner, kein Werkstueck.
    gleich = dict(kind, repoId="a")
    assert ot.werkstueck_eltern({"a::steuer": steuer, "b::kind": gleich}, gleich) is None
    # anderer Ticket-Zweig: fremdes Kind, kein Werkstueck dieses Tickets.
    fremd = dict(kind, branch="refs/heads/ticket/9999-y")
    assert ot.werkstueck_eltern({"a::steuer": steuer, "b::kind": fremd}, fremd) is None


class FakeFremdEnde(Fake):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.ablage = tmp_path / "fremd"
        self.haupt = self.ablage / "spiel" / "_haupt"
        self.haupt.mkdir(parents=True)
        self.werk = self.ablage / "spiel" / "2118"
        self.werk.mkdir(parents=True)
        self.w_entry = True
        self.w_entry_bleibt = False  # Orca fuehrt den Eintrag nach Git-Raeumung weiter
        self.w_branch = True
        self.w_ancestor = 0
        self.w_status = ""
        self.w_ignored = []
        self.extra_kinder = []
        self.extra_alt = []
        self.w_fehler = False

    def werkstuecke(self, nr):
        return ([self.werk] if self.werk.exists() else []) + self.extra_alt

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if Path(cwd) not in (self.haupt, self.werk):
            return super().git(*args, cwd=cwd, erlaubt=erlaubt)
        self.calls.append(("fremd-git", str(cwd), *args))
        out, rc = "", 0
        if args[0] == "symbolic-ref":
            out = self.zweig
        elif args[0] == "rev-parse":
            out = str(self.haupt / ".git")
        elif args[:2] == ("worktree", "list"):
            out = f"worktree {self.werk.as_posix()}\0branch refs/heads/{self.zweig}\0\0"
        elif args[0] == "merge-base":
            rc = self.w_ancestor
        elif args[0] == "status":
            assert args == ("status", "--porcelain")
            out = self.w_status
        elif args[0] == "ls-files":
            out = "\0".join(self.w_ignored)
        elif args[:2] == ("branch", "--list"):
            out = self.zweig if self.w_branch else ""
        elif args[:2] == ("branch", "-D"):
            self.effects.append(("fremd-git", str(cwd), *args))
            self.w_branch = False
        elif args[:2] == ("worktree", "remove"):
            self.effects.append(("fremd-git", str(cwd), *args))
            if self.w_fehler:
                raise ot.Abbruch("Werkstueck belegt")
            self.werk.rmdir()
            self.w_entry = self.w_entry_bleibt
        elif args[:2] != ("fetch", "origin"):
            raise AssertionError(args)
        assert rc in erlaubt
        return SimpleNamespace(stdout=out, returncode=rc)

    def orca(self, *args):
        daten = super().orca(*args)
        if args == ("worktree", "list"):
            kinder = ([{"id": "fremd-id::" + str(self.werk), "repoId": "fremd-id",
                        "path": str(self.werk), "branch": "refs/heads/" + self.zweig,
                        "parentWorktreeId": "repo-id::" + str(self.target), "childWorktreeIds": []}]
                      if self.w_entry else []) + self.extra_kinder
            for e in daten["worktrees"]:
                e["childWorktreeIds"] = [k["id"] for k in kinder]
            daten["worktrees"] += kinder
        return daten


def test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert not w.w_branch and not w.w_entry and not w.branch and not w.entry
    # Raeumweg ist Git im Fremd-Repo (kein Orca-Kommando fuer den Ordner).
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects
    assert ("fremd-git", str(w.haupt), "branch", "-D", w.zweig) in w.effects
    assert ("fremd-git", str(w.haupt), "merge-base", "--is-ancestor", w.zweig, "origin/main") in w.calls
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 1 and "Werkstuecke weg (Pfad, Zweig, Orca-Eintrag)" in out


@pytest.mark.parametrize("fehler", ["ungelandet", "ungesichert", "git", "orca_bleibt"])
def test_e711b_ende_schaden_laesst_das_paar_stehen(tmp_path, monkeypatch, capsys, fehler):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    if fehler == "ungelandet":
        w.w_ancestor = 1
    elif fehler == "ungesichert":
        w.w_status = " M arbeit.py\n"
    elif fehler == "git":
        w.w_fehler = True
    else:
        w.w_entry_bleibt = True
    assert run(w, "--hans-wort", "schliessen") == 1
    if fehler in ("ungelandet", "ungesichert"):
        # Vor jeder Wirkung: nichts angefasst, auch das Ticket bleibt offen.
        assert w.werk.is_dir() and w.w_branch and w.branch and w.state == "OPEN"
        assert w.effects == []
    assert w.target.is_dir() and w.branch
    erwartet = {"ungelandet": "ungelandet", "ungesichert": "ungesichert",
                "git": "Raeum-Zustand unklar", "orca_bleibt": "Handgriff in Orca"}[fehler]
    aus = capsys.readouterr()
    assert erwartet in aus.out + aus.err


@pytest.mark.parametrize("quelle", ["orca", "platte", "beide"])
def test_e711b_mehrfachtreffer_ueber_beide_quellen_bricht_ab(tmp_path, monkeypatch, capsys, quelle):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    if quelle in ("orca", "beide"):
        w.extra_kinder = [{"id": "fremd-id::zweites", "path": str(tmp_path / "zweites"),
                           "repoId": "fremd-id", "branch": "refs/heads/" + w.zweig,
                           "parentWorktreeId": "repo-id::" + str(w.target), "childWorktreeIds": []}]
    if quelle in ("platte", "beide"):
        w.extra_alt = [tmp_path / "zweites"]
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Mehrere Werkstuecke" in capsys.readouterr().err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def test_e711b_beide_quellen_gleicher_pfad_zaehlt_einmal(tmp_path, monkeypatch):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.extra_alt = [w.werk]          # derselbe Pfad zusaetzlich aus der Platten-Suche
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()


@pytest.mark.parametrize("wort", [False, True])
def test_e711b_sammellauf_listet_werkstuecke_raeumt_nie(tmp_path, monkeypatch, capsys, wort):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118"]
    assert ot.main(args, naht=w) == 0
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()
    assert "Fremd-Werkstueck" in capsys.readouterr().out


@pytest.mark.parametrize("st", ["an", "semi", "aus"])
def test_e711b_halt2_gilt_fuer_beide_ordner(tmp_path, monkeypatch, capsys, st):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.st = st
    (w.werk / "unbekannt.bin").write_bytes(b"Arbeit")
    w.w_ignored = ["unbekannt.bin"]
    assert run(w) == (1 if st == "an" else 0)
    assert w.werk.is_dir() and w.target.is_dir()
    assert not any(e[:3] == ("orca", "worktree", "rm") for e in w.effects)
    if st == "aus":
        aus = capsys.readouterr()
        assert "unbekannt.bin (6 Bytes; unbekannt)" in aus.err
        kommentar = next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "comment"))
        assert "unbekannt.bin" in kommentar


def test_e711b_lage_nimmt_steuer_statt_werkstueck(tmp_path, monkeypatch):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    eintraege = w.orca("worktree", "list")["worktrees"]
    assert ot.ticket_ordner(eintraege, w.werkstuecke) == {"2118": str(w.target)}


def test_e711b_alt_werkstueck_ohne_orca_eintrag_wird_geraeumt(tmp_path, monkeypatch, capsys):
    """Ein Alt-Werkstueck aus dem Legacy-Weg ohne Orca-Verweis kommt ueber die Platten-Suche."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.w_entry = False
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects


def test_e711b_ende_werkstueck_ausgelassener_host_lokal_geraeumt(tmp_path, monkeypatch, capsys):
    """Nachzug 2026-11-29: auch das Werkstueck raeumt bei gekoppeltem Fremdhost, wenn es
    nachweislich lokal ist (hostId: local, Ordner auf der Platte)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", orca_mit_fremdhost(w, "local"))
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects
    assert "Werkstuecke weg (Pfad, Zweig, Orca-Eintrag)" in capsys.readouterr().out


def test_e711b_ende_werkstueck_ohne_lokalen_beleg_bricht_vor_wirkung_ab(tmp_path, monkeypatch, capsys):
    """Nicht nachweislich lokales Werkstueck (hostId fremd) bei gekoppeltem Fremdhost:
    Abbruch vor jeder Wirkung - nichts geloescht, nichts geschlossen."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def gemischte_hosts(*args):
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            for e in daten["worktrees"]:
                e["hostId"] = "local" if e["id"].startswith("repo-id::") else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", gemischte_hosts)
    assert run(w, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollstaendig" in err and "nicht nachweislich lokal" in err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def fremd_eltern_orca(w, eltern_id):
    """Audit 16e680328530: der Orca-Eintrag des Platten-Funds haengt unter einem anderen
    Eltern-Eintrag; der Steuer-Ordner fuehrt ihn nicht als Kind (die Kinder-Pruefung oben
    in `werkstuecke_finden` deckt genau diesen Fall nicht)."""
    orca = w.orca

    def ersatz(*args):
        daten = orca(*args)
        if args == ("worktree", "list"):
            for e in daten["worktrees"]:
                if e["id"].startswith("fremd-id::"):
                    e["parentWorktreeId"] = eltern_id
                    e["childWorktreeIds"] = []
                elif e["id"] == "repo-id::" + str(w.target):
                    e["childWorktreeIds"] = []
        return daten

    return ersatz


def test_e711b_platten_fund_fremder_eltern_einzel_bricht_vor_wirkung_ab(tmp_path, monkeypatch, capsys):
    """Platten-Fund mit Orca-Eintrag unter anderem Eltern: Abbruch, nichts geloescht oder geschlossen."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, "r::anderer-steuer"))
    assert run(w, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Eltern-Konflikt" in err and "r::anderer-steuer" in err
    assert w.effects == []
    assert w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


@pytest.mark.parametrize("wort", [False, True])
def test_e711b_platten_fund_fremder_eltern_sammel_listet_nie_raeumt(tmp_path, monkeypatch, capsys, wort):
    """Sammel-Lauf listet den Eltern-Konflikt und raeumt nie - auch nicht mit Sammel-Wort."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, "r::anderer-steuer"))
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118"]
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert "Fremd-Werkstueck" in out and "Eltern-Konflikt" in out and "r::anderer-steuer" in out
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()


@pytest.mark.parametrize("eltern_id", [None, ""])
def test_e711b_platten_fund_ohne_eltern_verweis_bleibt_unveraendert(tmp_path, monkeypatch, capsys, eltern_id):
    """Platten-Fund mit Orca-Eintrag ohne Eltern-Verweis: unverändert raeumbar wie bisher."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, eltern_id))
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects


def test_e711b_widerspruechliche_elternkette_bricht_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def falsch(*args):
        result = orca(*args)
        if args == ("worktree", "list"):
            result["worktrees"][0]["childWorktreeIds"] = []
        return result

    monkeypatch.setattr(w, "orca", falsch)
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Eltern-Kette" in capsys.readouterr().err
    assert w.effects == [] and w.werk.exists() and w.target.exists()


def test_e711b_werkstueck_mit_kindern_wird_nicht_kaskadiert(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def mit_kind(*args):
        result = orca(*args)
        if args == ("worktree", "list"):
            result["worktrees"][-1]["childWorktreeIds"] = ["fremd-id::enkel"]
        return result

    monkeypatch.setattr(w, "orca", mit_kind)
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "kein kaskadierendes Raeumen" in capsys.readouterr().err
    assert w.effects == []


@pytest.mark.parametrize("wort", [False, True])
@pytest.mark.parametrize("rest,zeile", [("zwei", "Fremd-Werkstueck mehrdeutig: "),
                                        ("fremdzweig", "Fremd-Werkstueck unlesbar: ")])
def test_e711b_sammellauf_unklares_werkstueck_trifft_nur_sein_ticket(tmp_path, monkeypatch, capsys,
                                                                     wort, rest, zeile):
    """Wie live #2678: zwei Werkstuecke eines Tickets; die Liste geht fuer die uebrigen weiter."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    anderes = tmp_path / "anderes"
    anderes.mkdir()
    w.ziele.append((anderes, "ticket/2119-x"))
    zweites = tmp_path / "bau" / "2118-m21"
    zweig = w.zweig if rest == "zwei" else "ticket/9999-m21"
    w.extra_kinder = [{"id": "fremd-id::m21", "path": str(zweites), "repoId": "fremd-id",
                       "branch": "refs/heads/" + zweig,
                       "parentWorktreeId": "repo-id::" + str(w.target), "childWorktreeIds": []}]
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [w.werk] if nr == "2118" else [])
    gh = w.gh
    monkeypatch.setattr(w, "gh", lambda *a: json.dumps({"state": "OPEN"})
                        if a[:3] == ("issue", "view", "2119") else gh(*a))
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118,2119"]
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert zeile in out
    if rest == "zwei":
        assert str(zweites) in out and str(w.werk) in out
    assert ("#2119: übersprungen" if wort else f"{anderes}: raeumbar-offen") in out
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()


def test_e711b_sammellauf_unvollstaendige_orca_liste_bricht_weiter_ganz_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def gekuerzt(*args):
        daten = orca(*args)
        if args == ("worktree", "list"):
            daten["truncated"] = True
        return daten

    monkeypatch.setattr(w, "orca", gekuerzt)
    assert ot.main(["ende", "--alle-pruefen"], naht=w) == 1
    assert "unvollstaendig" in capsys.readouterr().err


@pytest.mark.parametrize("st,ignoriert,urteil", [
    ("an", False, "raeumbar"), ("semi", False, "raeumbar"),
    ("an", True, "raeumbar"), ("semi", True, "raeumbar"),
    ("aus", False, "raeumbar"), ("aus", True, ot.UNBEKANNT_BLEIBT),
])
def test_e711b_pruefen_urteil_wie_steuer_ordner(tmp_path, monkeypatch, capsys, st, ignoriert, urteil):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.st = st
    if ignoriert:
        (w.werk / "unbekannt.bin").write_bytes(b"Arbeit")
        w.w_ignored = ["unbekannt.bin"]
    assert run(w, "--pruefen") == 0
    assert f"{w.target}: {urteil} · Ticket OPEN" in capsys.readouterr().out
    assert w.effects == []


@pytest.mark.parametrize("auf_platte", [True, False])
def test_e711b_lage_erkennt_alt_werkstueck_ueber_platten_suche(lage_welt, capsys, monkeypatch, auf_platte):
    """Alt-Werkstueck ohne Eltern-Verweis, nach `repo set show` in der Orca-Liste sichtbar."""
    ordner_mit(lage_welt, 2118, [])
    alt = dict(lage_welt.worktrees[-1])
    alt.update(id="fremd::alt", path=alt["path"] + "-alt", repoId="fremd")
    lage_welt.worktrees.append(alt)
    monkeypatch.setattr(lage_welt, "werkstuecke",
                        lambda nr: [Path(alt["path"])] if auf_platte and nr == "2118" else [])
    monkeypatch.setattr(lage_welt, "gh",
                        lambda *a, **k: json.dumps([{"number": 2118, "labels": [{"name": "laeuft"}]}]))
    assert ot.main(["lage"], naht=lage_welt) == 0
    out = capsys.readouterr().out
    assert ("2 Ticket-Ordner" in out) is not auf_platte
    assert ("keine Sitzung gelistet" in out) is auf_platte


@pytest.mark.parametrize("exit_code", [0, 3])
def test_e711b_legacy_unterlauf_erbt_bau_repo_und_zeigt_stderr(tmp_path, monkeypatch, exit_code):
    """Echtes Legacy-`_werkstueck_anlegen` bis zum Kindprozess; nur Platte/Netz/Prozess ersetzt."""
    n = ot.Naht()
    werk = tmp_path / "fremd" / "spiel" / "2700"
    monkeypatch.setattr(n.legacy, "_werkstueck_pfad", lambda projekt, nr: werk)
    monkeypatch.setattr(n.legacy, "_ticket_ordner_zweig", lambda ordner, nr: None)
    monkeypatch.setattr(n.legacy, "_grundkopie_holen", lambda projekt, haupt: None)
    monkeypatch.setattr(n, "_gh_original", lambda *a, **k: json.dumps({"nameWithOwner": "wer/bau"}))
    monkeypatch.setenv("GH_REPO", "wer/fremd")
    laeufe = []

    def lauf(argv, **kw):
        laeufe.append((argv, kw))
        return SimpleNamespace(returncode=exit_code, stdout="Ausgabe", stderr="Marke kaputt")

    monkeypatch.setattr(ot.subprocess, "run", lauf)
    if exit_code:
        with pytest.raises(ot.Abbruch, match="Marke kaputt"):
            n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x")
    else:
        assert n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x") == werk
    (argv, kw), = laeufe
    assert argv[2:4] == ["start", "2700"] and kw["cwd"] == str(werk.parent / "_haupt")
    assert kw["env"]["GH_REPO"] == "wer/bau"


@pytest.mark.parametrize("eltern", ["fremd", "steuer", "leer"])
def test_e711b_vorhandenes_werkstueck_eltern_verweis(tmp_path, monkeypatch, capsys, eltern):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    steuer_id = "r::" + str(w.basis_dir / "2700")
    vorher = {"fremd": "r::anderer-ordner", "steuer": steuer_id, "leer": None}[eltern]
    w.werkstueck_eintrag["parentWorktreeId"] = vorher
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [w.werkstueck_dir])
    w.log.clear()
    rc = ot.main(["auf", "2700"], naht=w)
    assert len(orca_calls(w, "worktree", "set")) == int(eltern == "leer")
    if eltern == "fremd":
        assert rc == 1 and w.werkstueck_eintrag["parentWorktreeId"] == vorher
        assert "r::anderer-ordner" in capsys.readouterr().err
        assert orca_calls(w, "agent", "launch") == []
    else:
        assert rc == 0 and w.werkstueck_eintrag["parentWorktreeId"] == steuer_id


# --- E7.11h: `neustart` ohne Beenden, nur die Orca-Systemgrenze ist ersetzt ----------------


def chat_eintrag(sid, state="done", **felder):
    # Befund #1123 (2026-11-29): `orca agent list --json` fuehrt je Chat das Feld `agent`;
    # `neustart` liest daraus das Start-Werkzeug. Attrappen-Vorgabe claude (installiert).
    return {"orcaSessionId": sid, "kind": "chat", "state": state, "hostId": "local",
            "agent": "claude", "title": "Arbeit " + sid,
            "worktreeId": "r::" + str(felder.pop("ordner", "X:/x")), **felder}


class FakeNeustart(FakeAuf):
    """Naht fuer `neustart`: der echte Auftragsinhalt und Zustand bleiben ueber Laeufe erhalten."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.nr = "2700"
        self.ordner = self.basis_dir / self.nr
        self.ordner.mkdir(parents=True, exist_ok=True)
        (self.ordner / "Auftrag.md").write_text(
            "# Auftrag zu Ticket #2700: Neuer Bau Test\n\n## Erster Schritt\nx\n", encoding="utf-8")
        self.zweig = "ticket/2700-neuer-bau-test"
        self.ziele = [(self.ordner, self.zweig)]
        self.h7 = "aus"
        self.chat_agenten = [chat_eintrag("alt-1")]
        self.rename_fehler = False
        # Ist 2026-11-29: agent list nennt hostId auch fuer den Starter.
        self.starter_agenten[1].update(hostId="local", kind="chat")
        ausschluss = self.ordner / ".git" / "info" / "exclude"
        ausschluss.parent.mkdir(parents=True, exist_ok=True)
        ausschluss.write_text("/Auftrag.md\n", encoding="utf-8")

    def halte_stellung(self, nr, schluessel):
        self.calls.append(("halt", str(nr), schluessel))
        return self.h7, "Test-Tafel"

    def kennung(self, pid=None):
        return {"pid": 101 if pid is None else pid, "startzeit": "test-start"}

    def prozess_lebt(self, eigner):
        return eigner.get("pid") in (101, 202)

    def sitzungen_im(self, ordner):
        self.log.append(("sitzungen", str(ordner)))
        return [dict(a) for a in self.chat_agenten]

    def orca(self, *args):
        # E7.12l: das neue Chat-Rename ist vom Alt-Chat-Zustand getrennt.
        if args[:2] == ("chat", "rename") and args[3] == "neu-1" and args[5].startswith("#"):
            return super().orca(*args)
        if args[:2] == ("chat", "rename"):
            self.log.append(("orca", *args))
            if self.rename_fehler:
                raise ot.OrcaAusfall("Umbenennen kaputt")
            assert args[2] == "--session" and args[4] == "--name"
            ziel = next(a for a in self.chat_agenten if a["orcaSessionId"] == args[3])
            ziel["title"] = args[5]
            return {"ok": True}
        daten = super().orca(*args)
        if args == ("agent", "list"):
            daten["agents"].extend(dict(a) for a in self.chat_agenten)
        return daten


@pytest.fixture
def neustart_welt(tmp_path, monkeypatch):
    return FakeNeustart(tmp_path, monkeypatch)


def test_neustart_normalfall_markiert_und_startet(neustart_welt, capsys):
    w = neustart_welt
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert w.chat_agenten[0]["title"] == "alt – nicht benutzen · Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert (w.ordner / "Auftrag.md").read_text(encoding="utf-8").count(
        "Alt-Chat: orca_session_id:alt-1\n") == 1
    # E7.12l: Alt-Chat markieren, danach neuen Chat benennen.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert orca_calls(w, "chat", "rename")[0][2:4] == ("--session", "alt-1")
    assert len(orca_calls(w, "agent", "launch")) == 1
    out = capsys.readouterr().out
    assert "alt-1" in out and "neu-1" in out and "alter Titel: 'Arbeit alt-1'" in out
    assert "alter Tab bleibt, bitte bei Gelegenheit schließen" in out


def test_neustart_zweiter_lauf_beispiel_35(neustart_welt, capsys):
    """Beide Laeufe echt treiben: die erste Alt-Zeile entsteht nicht durch eine Test-Abkuerzung."""
    w = neustart_welt
    assert ot.main(["neustart", "2700"], naht=w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1", "neu-1"}
    assert len(orca_calls(w, "agent", "launch")) == 2
    renames = orca_calls(w, "chat", "rename")
    # E7.12l: jeder der beiden Launches benennt zusaetzlich den neuen Chat.
    assert [(a[3], a[5]) for a in renames] == [
        ("alt-1", "alt – nicht benutzen · Arbeit alt-1"),
        ("neu-1", "#2700 Neuer Bau Test"),
        ("neu-1", "alt – nicht benutzen · Arbeit neu-1"),
        ("neu-1", "#2700 Neuer Bau Test")]

    assert w.chat_agenten[0]["title"] == "alt – nicht benutzen · Arbeit alt-1"
    assert w.chat_agenten[1]["title"] == "alt – nicht benutzen · Arbeit neu-1"
    assert "alter Tab bleibt" in capsys.readouterr().out


def test_neustart_geschlossener_alt_tab_nicht_mehr_gelistet_sperrt_nicht(neustart_welt):
    """Hans schliesst den alten Tab und Orca listet ihn nicht mehr: die Zeile bleibt, der
    naechste Neustart laeuft."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "weg")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"weg", "alt-1"}
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.schwer(
    warum_nicht_leichter="Nur ein frischer Interpreter mit scripts/ als Suchpfad zeigt Wurzel-Importe einschliesslich Namensraum- und relativer Importe.",
    zustaendig="ticket-2678 / E7.11h",
)
def test_alt_chat_zeile_ohne_nebendatei_aus_frischem_prozess(tmp_path):
    """Echter Aufrufweg: nur `scripts/` im Suchpfad (wie `python scripts/orca_ticket.py`), und im
    Ticket-Ordner entsteht keine zweite Datei, die `ende` als unbekannt wertete."""
    (tmp_path / "Auftrag.md").write_text("x\n", encoding="utf-8")
    code = ("import sys; sys.path[0] = sys.argv[1]; import orca_ticket as o; "
            "o.alt_chat_setzen(sys.argv[2], 'a'); o.alt_chat_setzen(sys.argv[2], 'b'); "
            "o.alt_chat_setzen(sys.argv[2], 'a', entfernen=True)")
    p = subprocess.run([sys.executable, "-B", "-c", code, str(ot.ROOT / "scripts"), str(tmp_path)],
                       capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    assert [d.name for d in tmp_path.iterdir()] == ["Auftrag.md"]
    assert (tmp_path / "Auftrag.md").read_text(encoding="utf-8") == "x\nAlt-Chat: orca_session_id:b\n"


@pytest.mark.parametrize("state", ["working", "waiting", "blocked"])
def test_neustart_eingetragener_alt_chat_arbeitet_wieder(neustart_welt, capsys, state):
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "vorher")
    w.chat_agenten.append(chat_eintrag("vorher", state=state))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "alter Chat vorher arbeitet wieder" in err
    assert "fertig werden lassen oder schließen" in err
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_titel_marke_allein_ist_keine_ausnahme(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten.append(chat_eintrag("nur-titel", title="alt – nicht benutzen · Arbeit"))
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "2 erreichbare Chat-Sitzungen" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_umbenennen_scheitert_kein_start(neustart_welt, capsys):
    """Beispiel 24 "bricht ab, aendert nichts": Auftrag.md byte-gleich, keine Marke, kein gh."""
    w = neustart_welt
    w.rename_fehler = True
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    gh_vorher = [c for c in w.calls if c[0] == "gh"]
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Umbenennen nicht erfolgreich" in err and "von Hand umbenennen oder schließen" in err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert [c for c in w.log if c[0] in ("auftrag", "rolle", "starter", "starter-ticket", "marke", "board")] == []
    assert [c for c in w.calls if c[0] == "gh"] == gh_vorher == []
    assert len(orca_calls(w, "chat", "rename")) == 1 and orca_calls(w, "agent", "launch") == []


def test_neustart_alt_zeile_schreiben_scheitert_benennt_zurueck(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    schreiben = ot.alt_chat_setzen

    def scheitert(ordner, sid, *, entfernen=False):
        if not entfernen:
            raise OSError("Auftrag schreibgeschuetzt")
        return schreiben(ordner, sid, entfernen=True)

    monkeypatch.setattr(ot, "alt_chat_setzen", scheitert)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "alter Titel wiederhergestellt" in capsys.readouterr().err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("fehler", ["umbenennen", "zeile"])
def test_neustart_rueckweg_fehler_laut_ohne_wiederholung(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    original = w.orca
    schreiben = ot.alt_chat_setzen

    def rename(*args):
        if args[:2] == ("chat", "rename") and args[5] == "Arbeit alt-1" and fehler == "umbenennen":
            w.log.append(("orca", *args))
            raise ot.OrcaAusfall("Rueckname kaputt")
        return original(*args)

    def zeile(ordner, sid, *, entfernen=False):
        if entfernen and fehler == "zeile":
            raise OSError("Rueckzeile kaputt")
        return schreiben(ordner, sid, entfernen=entfernen)

    def prompt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    monkeypatch.setattr(w, "orca", rename)
    monkeypatch.setattr(ot, "alt_chat_setzen", zeile)
    monkeypatch.setattr(ot, "sitzungs_prompt", prompt)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Handgriff" in err and "gescheitert" in err
    if fehler == "umbenennen":
        assert "orca chat rename --session alt-1 --name" in err
        assert ot.alt_chats_lesen(w.ordner) == set()
    else:
        assert "Alt-Chat: orca_session_id:alt-1 entfernen" in err
        assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("state", ["working", "waiting", "blocked"])
def test_neustart_alt_chat_wacht_nach_markierung_auf(neustart_welt, monkeypatch, capsys, state):
    w = neustart_welt
    schreiben = ot.alt_chat_setzen

    def aufwecken(ordner, sid, *, entfernen=False):
        schreiben(ordner, sid, entfernen=entfernen)
        if not entfernen:
            w.chat_agenten[0]["state"] = state

    monkeypatch.setattr(ot, "alt_chat_setzen", aufwecken)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "alter Chat alt-1 arbeitet wieder" in capsys.readouterr().err
    assert orca_calls(w, "agent", "launch") == []
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1" and ot.alt_chats_lesen(w.ordner) == set()


def test_auf_ignoriert_alt_chat_zeile_nicht_und_erhaelt_auftrag(neustart_welt, capsys):
    """Echte Legacy-Auftragspruefung und Starter-Schreiber; `auf` bleibt ohne Ausnahme-Menge."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "alt-1")
    assert not w.auftrag_offen(w.ordner, "2700")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "ist erreichbar" in capsys.readouterr().out
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert orca_calls(w, "agent", "launch") == [] and orca_calls(w, "chat", "rename") == []
    w.offen["alt-1"] = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert "## Erster Schritt\nx" in (w.ordner / "Auftrag.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("modus", [["--pruefen"], []])
def test_neustart_prueft_startwerkzeug_wie_auf(neustart_welt, capsys, modus):
    w = neustart_welt
    w.installierte = [a for a in w.installierte if a["id"] != "claude"]
    assert ot.main(["neustart", "2700", *modus], naht=w) == 1
    ausgabe = capsys.readouterr()
    text = ausgabe.out if modus else ausgabe.err
    assert "in Orca nicht installiert" in text and "codex" in text
    assert ("orca", "agent", "installed") in w.log
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


# --- Befund #1123 (2026-11-29): Start-Werkzeug aus dem Feld `agent` des alten Chats ----------


def test_neustart_werkzeug_aus_altem_chat_opencode_mit_vorgabe_modell(neustart_welt, capsys, karte):
    """Der alte Chat lief opencode: der Neustart startet opencode mit dem Vorgabe-Modell nach
    derselben Regel wie `auf` (`modell_aufloesen`, gemeinsam genutzt, nicht kopiert)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "opencode"
    assert launch[launch.index("--model") + 1] == ot.OPENCODE_VORGABE_MODELL
    assert "--surface" not in launch
    out = capsys.readouterr().out
    assert f"Werkzeug opencode · Modell {ot.OPENCODE_VORGABE_MODELL}" in out


def test_neustart_werkzeug_aus_altem_chat_codex_ohne_modell(neustart_welt, capsys):
    """`agent: codex` startet codex, ohne Modell und ohne `--surface` (wie `auf`)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "codex"
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "--model" not in launch and "--surface" not in launch


def test_neustart_ohne_agent_feld_bricht_vor_wirkung_ab(neustart_welt, capsys):
    """Fehlt das Feld `agent`, bricht der Lauf vor jeder Wirkung ab; Handgriff: `--agent` angeben."""
    w = neustart_welt
    w.chat_agenten[0].pop("agent")
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "nennt kein Werkzeug" in err and "--agent" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


def test_neustart_werkzeug_des_alten_chats_nicht_installiert_bricht_ab(neustart_welt, capsys):
    """Ein alter Chat mit nicht installiertem Werkzeug bricht vor jeder Wirkung ab, mit der
    Liste der installierten und dem Handgriff `--agent` - kein stiller Rueckfall."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "pi"
    w.installierte = [a for a in w.installierte if a["id"] != "pi"]
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "in Orca nicht installiert" in err and "--agent" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


def test_neustart_agent_ueberschreibt_mit_hinweis(neustart_welt, capsys):
    """`--agent` ueberschreibt das Werkzeug des alten Chats; die Ausgabe nennt die Abweichung
    ausdruecklich (keine stille Aenderung)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--agent", "claude"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "claude"
    assert "--surface" in launch and "--model" not in launch
    assert "Start-Werkzeug claude per --agent statt opencode aus dem alten Chat" \
        in capsys.readouterr().out


def test_neustart_agent_gleich_altem_werkzeug_ohne_hinweis(neustart_welt, capsys):
    """`--agent` mit dem Werkzeug des alten Chats: Start ohne Abweichungs-Hinweis."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "codex"
    assert ot.main(["neustart", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    out = capsys.readouterr().out
    assert "per --agent statt" not in out


def zwei_alt_chats(w, erster, zweiter):
    """Zwei vermerkte Alt-Chats (Fortsetzung ohne Umbenennen). `updatedAt` ist wie in Orca eine
    Ganzzahl (Millisekunden) und steht nur an einem Eintrag: es darf nicht entscheiden."""
    ot.alt_chat_setzen(w.ordner, "alt-1")
    ot.alt_chat_setzen(w.ordner, "alt-2")
    w.chat_agenten = [chat_eintrag("alt-1", agent=erster),
                      chat_eintrag("alt-2", agent=zweiter, updatedAt=1795942800000)]
    if erster is None:
        del w.chat_agenten[0]["agent"]


@pytest.mark.parametrize("erster,grund", [("codex", "verschiedene Werkzeuge"),
                                          (None, "alt-1 nennt kein Werkzeug")])
def test_neustart_fortsetzung_uneinheitliches_werkzeug_bricht_ab(neustart_welt, capsys, erster, grund):
    w = neustart_welt
    zwei_alt_chats(w, erster, "opencode")
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert grund in err and "`--agent <Werkzeug>` angeben" in err
    assert "orca_ticket.py auf 2700 --agent <Werkzeug>`" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


@pytest.mark.parametrize("erster", ["codex", None])
def test_neustart_fortsetzung_agent_loest_uneinheitlichkeit(neustart_welt, capsys, erster):
    w = neustart_welt
    zwei_alt_chats(w, erster, "opencode")
    assert ot.main(["neustart", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "per --agent statt" in capsys.readouterr().out


@pytest.mark.parametrize("alt,extra,wahl", [
    ("opencode", [], f" --agent opencode --model {ot.OPENCODE_VORGABE_MODELL}"),
    ("codex", [], " --agent codex"),
    ("claude", [], " --agent claude"),
    ("claude", ["--agent", "codex"], " --agent codex"),
])
@pytest.mark.parametrize("fall", ["vor-launch", "unklar", "h7-an"])
def test_neustart_handgriff_traegt_werkzeug_und_modell(
        neustart_welt, monkeypatch, capsys, karte, fall, alt, extra, wahl):
    w = neustart_welt
    w.chat_agenten[0]["agent"] = alt

    def prompt_kaputt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    if fall == "vor-launch":
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    elif fall == "unklar":
        w.launch_fehler = True
    else:
        w.h7 = "an"
    assert ot.main(["neustart", "2700", *extra], naht=w) == 1
    err = capsys.readouterr().err
    befehl = "neustart" if fall == "unklar" else "auf"
    assert f"`python scripts/orca_ticket.py {befehl} 2700{wahl}`" in err
    assert "orca_ticket.py auf 2700`" not in err and "orca_ticket.py neustart 2700`" not in err


@pytest.mark.parametrize("extra,wahl", [([], " --agent <Werkzeug>"),
                                        (["--agent", "codex"], " --agent codex")])
def test_neustart_handgriff_ohne_bestimmten_chat(neustart_welt, capsys, extra, wahl):
    """Ohne alten Chat steht das ausdrueckliche `--agent` bzw. der Platzhalter im Befehl."""
    w = neustart_welt
    w.chat_agenten = []
    assert ot.main(["neustart", "2700", "--pruefen", *extra], naht=w) == 1
    assert f"`python scripts/orca_ticket.py auf 2700{wahl}`" in capsys.readouterr().out


@pytest.mark.parametrize("extra,wahl", [
    (["--agent", "gibtsnicht"], " --agent <Werkzeug>"),
    (["--agent", "opencode", "--model", "gesperrt/x"], " --agent opencode"),
])
def test_neustart_handgriff_empfiehlt_nichts_abgelehntes(neustart_welt, capsys, karte, extra, wahl):
    w = neustart_welt
    assert ot.main(["neustart", "2700", *extra], naht=w) == 1
    assert f"`python scripts/orca_ticket.py auf 2700{wahl}`" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_fortsetzung_gleiches_werkzeug_gilt(neustart_welt, capsys, karte):
    w = neustart_welt
    zwei_alt_chats(w, "opencode", "opencode")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "opencode"
    assert launch[launch.index("--model") + 1] == ot.OPENCODE_VORGABE_MODELL
    # E7.12l: keine Alt-Markierung, nur der neue Chat-Name nach Launch.
    assert orca_calls(w, "chat", "rename") == [
        ("chat", "rename", "--session", "neu-1", "--name", "#2700 Neuer Bau Test")]
    assert "kein erneutes Umbenennen" in capsys.readouterr().out


def test_neustart_pruefen_nennt_werkzeug_modell_und_quelle(neustart_welt, capsys, karte):
    """`--pruefen` nennt das gewaehlte Werkzeug, das Modell und dessen Quelle (alter Chat)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    out = capsys.readouterr().out
    assert (f"Start-Werkzeug: opencode · Quelle: alter Chat alt-1 · "
            f"Modell: {ot.OPENCODE_VORGABE_MODELL}") in out
    assert orca_calls(w, "agent", "launch") == []


def test_neustart_pruefen_nennt_agent_als_quelle(neustart_welt, capsys):
    """`--pruefen --agent` nennt `--agent` als Quelle des Werkzeugs."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--pruefen", "--agent", "claude"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Start-Werkzeug: claude · Quelle: --agent" in out
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("modus", [["--pruefen"], []])
def test_neustart_geschlossenes_terminal_wird_uebergangen(neustart_welt, capsys, modus):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1"),
                      {"orcaSessionId": "term-1", "kind": "terminal", "state": "done",
                       "hostId": "local"}]
    w.offen["term-1"] = False
    assert ot.main(["neustart", "2700", *modus], naht=w) == 0
    out = capsys.readouterr().out
    if modus:
        assert "wuerde den einen Chat umbenennen" in out
        assert orca_calls(w, "chat", "rename") == []
    else:
        assert "alter Chat umbenannt" in out
        assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_neu_erschienenes_erreichbares_terminal_bricht_ab(
        neustart_welt, monkeypatch, capsys):
    """Gegenprobe zu Einwand 2: ein nach der Vorbereitung erreichbar auftauchendes Terminal
    steht nicht in der Ausnahme-Menge und bricht vor dem Umbenennen ab."""
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    board = w.board

    def board_fertig():
        ergebnis = board()
        w.chat_agenten.append({"orcaSessionId": "term-neu", "kind": "terminal",
                               "state": "done", "hostId": "local"})
        return ergebnis

    monkeypatch.setattr(w, "board", board_fertig)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Terminal-Sitzung term-neu ist erreichbar" in err
    assert_zurueckgenommen(w)


def test_neustart_zwei_erreichbare_chats_bricht_vor_aenderung_ab(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1"), chat_eintrag("alt-2")]
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "2 erreichbare Chat-Sitzungen" in err and "Handgriff" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_kein_erreichbarer_chat_nennt_handgriff(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = []
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    out = capsys.readouterr().out
    assert "0 erreichbare Chat-Sitzungen" in out and "Chat der Sitzung ticket-2700" in out


def test_neustart_starter_ist_nicht_das_ziel(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("sess-mini-1")]
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    assert "Starter-Sitzung" in capsys.readouterr().out


def test_neustart_state_working_wartet_auf_das_zugende(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1", state="working")]
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    assert "laeuft noch (state: working)" in capsys.readouterr().out


def test_neustart_h7_an_verweigert_sich(neustart_welt, capsys):
    w = neustart_welt
    w.h7 = "an"
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Tafel h7 steht auf an" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_start_unklar_startet_keinen_zweiten_chat(neustart_welt, capsys):
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "neuer Chat nicht gefunden" in err and "kein zweiter Start" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("nachpruefung", ["leer", "ausfall", "mehrere", "ohne-id"])
def test_neustart_unklar_handgriff_erst_pruefen_dann_erneut(neustart_welt, monkeypatch, capsys, nachpruefung):
    w = neustart_welt
    w.launch_fehler = nachpruefung != "ohne-id"
    lesen, orca = w.sitzungen_im, w.orca

    def sitzungen(ordner):
        eintraege = lesen(ordner)
        if orca_calls(w, "agent", "launch"):
            if nachpruefung == "ausfall":
                raise ot.OrcaAusfall("Nachpruefung ausgefallen")
            if nachpruefung == "mehrere":
                return eintraege + [chat_eintrag("neu-a"), chat_eintrag("neu-b")]
        return eintraege

    def antwort(*args):
        ergebnis = orca(*args)
        if nachpruefung == "ohne-id" and args[:2] == ("agent", "launch"):
            return {"ok": True}
        return ergebnis

    monkeypatch.setattr(w, "sitzungen_im", sitzungen)
    monkeypatch.setattr(w, "orca", antwort)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "kein zweiter Start" in err
    assert "Wiederholen:" not in err
    assert "Handgriff: in Orca pruefen, ob ein neuer Chat im Ordner" in err
    assert ("erst wenn keiner laeuft, `python scripts/orca_ticket.py neustart 2700 "
            "--agent claude` erneut") in err
    assert "python scripts/orca_ticket.py auf" not in err
    assert "Wiederholung prueft selbst" not in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_start_unklar_verweist_weiter_auf_die_sitzungs_pruefung(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten, w.launch_fehler = [], True
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Wiederholung prueft selbst auf laufende Sitzung" in capsys.readouterr().err


@pytest.mark.parametrize("alter_tab", ["offen", "geschlossen"])
def test_neustart_zweiter_lauf_nach_unklarem_start_startet_genau_einmal(neustart_welt, capsys, alter_tab):
    """Der Handgriff traegt: erster Lauf unklar, kein neuer Chat; zweiter echter Lauf startet."""
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    capsys.readouterr()
    w.launch_fehler = False
    w.offen["alt-1"] = alter_tab == "offen"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    assert "ohne erneutes Umbenennen" in capsys.readouterr().out
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "kein erneutes Umbenennen (eingetragene Alt-Chats: alt-1)" in out and "neu-1" in out
    assert len(orca_calls(w, "agent", "launch")) == 2
    # E7.12l: eine Alt-Markierung plus Name nach dem erfolgreichen zweiten Launch.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert (w.ordner / "Auftrag.md").read_text(encoding="utf-8").count("Alt-Chat: ") == 1


@pytest.mark.parametrize("neuer", [
    chat_eintrag("neu-doch-da", state="working"),
    {"orcaSessionId": "neu-term", "kind": "terminal", "state": "done", "hostId": "local"},
])
def test_neustart_zweiter_lauf_mit_neuem_chat_startet_nicht_nochmal(neustart_welt, capsys, neuer):
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    capsys.readouterr()
    w.launch_fehler = False
    w.chat_agenten.append(dict(neuer))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert neuer["orcaSessionId"] in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert len(orca_calls(w, "chat", "rename")) == 1
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher


@pytest.mark.parametrize("ausgang", ["vor-launch", "unklar", "aufgewacht", "neue-sitzung"])
def test_neustart_fortsetzung_fehlerfaelle_lassen_alt_chats_stehen(neustart_welt, monkeypatch, capsys, ausgang):
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "alt-1")
    board = w.board

    def board_fertig():
        ergebnis = board()
        if ausgang == "aufgewacht":
            w.chat_agenten[0]["state"] = "working"
        elif ausgang == "neue-sitzung":
            w.chat_agenten.append(chat_eintrag("dazu"))
        return ergebnis

    def prompt_kaputt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    monkeypatch.setattr(w, "board", board_fertig)
    if ausgang == "vor-launch":
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    w.launch_fehler = ausgang == "unklar"
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    if ausgang == "unklar":
        assert "eingetragene Alt-Chats bleiben markiert (Sitzungen alt-1)" in err
        assert "kein zweiter Start" in err
    else:
        assert "Start vor Launch gescheitert" in err and "nichts umbenannt" in err
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert orca_calls(w, "chat", "rename") == []
    assert len(orca_calls(w, "agent", "launch")) == int(ausgang == "unklar")


def test_neustart_unvollstaendiger_auftrag_behaelt_alt_chat_zeilen(neustart_welt):
    """Die Nachhol-Schreibung nach dem Umbenennen verwirft keine Alt-Chat-Zeile."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "frueher")
    (w.ordner / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
    assert w.auftrag_offen(w.ordner, "2700")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ("auftrag", "ticket") in w.log
    assert ot.alt_chats_lesen(w.ordner) == {"frueher", "alt-1"}
    assert len(orca_calls(w, "agent", "launch")) == 1


def assert_zurueckgenommen(w):
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1" and ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


def test_neustart_markenfehler_nimmt_umbenennen_zurueck(neustart_welt, capsys):
    w = neustart_welt
    w.marke_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start vor Launch gescheitert" in err and "gh kaputt" in err and "Handgriff" in err
    assert_zurueckgenommen(w)


def test_neustart_pruefen_zeigt_fund_ohne_wirkung(neustart_welt, capsys):
    w = neustart_welt
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Trockenlauf neustart #2700" in out and "ruhender Chat" in out
    assert "Echter Lauf: wuerde den einen Chat umbenennen" in out
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_pruefen_bei_h7_an_meldet_verweigerung(neustart_welt, capsys):
    w = neustart_welt
    w.h7 = "an"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    out = capsys.readouterr().out
    assert "verweigert sich bei Tafel h7 = an" in out and orca_calls(w, "chat", "rename") == []


def neustart_bereit(w, monkeypatch):
    w.chat_agenten = [chat_eintrag("alt-1")]


def test_neustart_launch_ohne_id_ist_unklar(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def ohne_id(*args):
        antwort = orca(*args)
        return {"ok": True} if args[:2] == ("agent", "launch") else antwort

    monkeypatch.setattr(w, "orca", ohne_id)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "kein zweiter Start" in err and "Handgriff" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_umbenennen_ist_erste_schreibende_wirkung(neustart_welt, monkeypatch):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    original = w.orca
    gesehen = []

    def pruefen(*args):
        if args[:2] == ("chat", "rename"):
            gesehen.append(((w.ordner / "Auftrag.md").read_bytes(),
                            [c[0] for c in w.log if c[0] in ("auftrag", "starter", "marke", "board")]))
        return original(*args)

    monkeypatch.setattr(w, "orca", pruefen)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    # E7.12l: auch der neue Name wird gesetzt, aber erst nach Vorbereitung und Launch.
    assert gesehen == [(vorher, []), ((w.ordner / "Auftrag.md").read_bytes(),
                                     ["starter", "marke", "board"])]
    assert ("marke", "2700") in w.log and len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("fehler", ["auftrag", "werkstueck", "worktree-liste", "sitzungsliste"])
def test_neustart_vorbereitungsfehler_nie_gestartet(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)

    def scheitert(*a, **k):
        raise ot.Abbruch("Vorbereitungsfehler " + fehler)

    if fehler == "auftrag":
        monkeypatch.setattr(w, "starter_setzen", scheitert)
    elif fehler == "werkstueck":
        w.projekt_name = "probe"
        # V4: Projektanlage ist die Fremdrepo-Grenze dieses Ablauf-Tests.
        monkeypatch.setattr(w, "grundkopie_pfad", scheitert, raising=False)
    elif fehler == "worktree-liste":
        w.orca_liste_gekuerzt = True
    else:
        monkeypatch.setattr(w, "sitzungen_im", scheitert)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert capsys.readouterr().err
    if fehler == "auftrag":        # erst die schreibende Vorbereitung, also nach dem Umbenennen
        assert_zurueckgenommen(w)
    else:                          # lesende Pruefung vor dem Umbenennen
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("kind,state,host", [
    ("terminal", "working", "local"), ("chat", "working", "local"),
    ("chat", "done", "fremder-host"),
])
def test_neustart_rest_muss_done_und_lokal_sein(neustart_welt, monkeypatch, capsys, kind, state, host):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    w.chat_agenten.append(chat_eintrag("rest", state=state, hostId=host, kind=kind))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Handgriff" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


@pytest.mark.parametrize("fehlt", ["starter", "host"])
def test_neustart_starter_host_muss_belegt_sein(neustart_welt, monkeypatch, capsys, fehlt):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    if fehlt == "starter":
        w.starter_agenten.pop()
    else:
        w.starter_agenten[1].pop("hostId")
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Starter-Sitzung" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and ("marke", "2700") not in w.log


def test_neustart_nichts_gestartet_ist_abbruch(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    lesen = w.sitzungen_im

    def terminal_kommt_dazu(ordner):
        eintraege = lesen(ordner)
        if any(c[0] == "starter" for c in w.log):
            eintraege.append({"orcaSessionId": "terminal", "kind": "terminal", "state": "working"})
        return eintraege

    monkeypatch.setattr(w, "sitzungen_im", terminal_kommt_dazu)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "nichts gestartet" in capsys.readouterr().err
    assert_zurueckgenommen(w)


def test_neustart_unklare_nachpruefung_nennt_teilwirkung(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    w.launch_fehler = True

    def scheitert():
        raise ot.OrcaAusfall("Nachpruefung ausgefallen")

    lesen = w.sitzungen_im
    monkeypatch.setattr(w, "sitzungen_im", lambda o: scheitert()
                        if orca_calls(w, "agent", "launch") else lesen(o))
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    for text in ("alter Chat bleibt markiert", "Start unklar", "kein zweiter Start", "Handgriff", "Nachpruefung ausgefallen"):
        assert text in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_unklar_findet_neuen_chat_ohne_zweiten_launch(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def gestartet_antwort_verloren(*a):
        if a[:2] == ("agent", "launch"):
            w.chat_agenten.append(chat_eintrag("neu-trotz-fehler"))
            w.launch_fehler = True
        return orca(*a)

    monkeypatch.setattr(w, "orca", gestartet_antwort_verloren)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "neuer Chat gefunden (neu-trotz-fehler)" in out and "kein zweiter Start" in out
    assert "alter Chat bleibt markiert" in out and len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("befehl", ["auf", "neustart"])
@pytest.mark.parametrize("lokal", [True, False])
def test_start_ausgelassener_host_nur_mit_lokalem_ordner(neustart_welt, monkeypatch, capsys, befehl, lokal):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def fremdhost(*a):
        daten = orca(*a)
        if a[:2] in (("agent", "list"), ("worktree", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            if a[:2] == ("worktree", "list"):
                for eintrag in daten["worktrees"]:
                    eintrag["hostId"] = "local" if lokal else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", fremdhost)
    # Naht.sitzungen_im echt ausfuehren: genau hier war die Vollstaendigkeits-Luecke.
    def mit_ordner(*a):
        if a[:2] == ("agent", "list") and "--worktree" in a:
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": ["fremder-host"]}}
        return fremdhost(*a)

    monkeypatch.setattr(w, "orca", mit_ordner)
    if befehl == "auf":
        monkeypatch.setattr(w, "sitzungen_im", lambda o: ot.Naht.sitzungen_im(w, o))
        assert ot.main(["auf", "2700"], naht=w) == (0 if lokal else 1)
        assert len(orca_calls(w, "agent", "launch")) == int(lokal)
    else:
        assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == (0 if lokal else 1)
    if not lokal:
        assert "unvollst" in capsys.readouterr().err
    # E7.12l: nur ein tatsaechlicher lokaler auf-Launch benennt den neuen Chat.
    assert orca_calls(w, "chat", "rename") == ([
        ("chat", "rename", "--session", "neu-1", "--name", "#2700 Neuer Bau Test")
    ] if lokal and befehl == "auf" else [])


@pytest.mark.parametrize("zeitpunkt", ["ticket", "starter", "board"])
@pytest.mark.parametrize("zustand", ["working", "waiting", "blocked", None])
def test_neustart_frischer_zustand_verhindert_umbenennen(
        neustart_welt, monkeypatch, capsys, zeitpunkt, zustand):
    """Wechsel vor dem Umbenennen bzw. in der Vorbereitung: nur Systemgrenzen ersetzt."""
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    methode = {"ticket": "ticket_holen", "starter": "starter_setzen", "board": "board"}[zeitpunkt]
    original = getattr(w, methode)
    vorher = (w.ordner / "Auftrag.md").read_bytes()

    def aufwecken(*args):
        ergebnis = original(*args)
        w.chat_agenten[0]["state"] = zustand
        return ergebnis

    monkeypatch.setattr(w, methode, aufwecken)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    if zeitpunkt == "ticket":
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
        assert (w.ordner / "Auftrag.md").read_bytes() == vorher
        assert ("starter",) not in w.log and ("marke", "2700") not in w.log
    else:
        assert_zurueckgenommen(w)


@pytest.mark.parametrize("fehler", ["fehlt", "doppelt", "ausfall"])
def test_neustart_zustand_vor_umbenennen_nicht_lesbar(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    holen, lesen = w.ticket_holen, w.sitzungen_im
    geplant = []                       # ab hier ist die Plan-Liste gelesen

    def ticket_gelesen(*args):
        ergebnis = holen(*args)
        geplant.append(True)
        if fehler == "fehlt":
            w.chat_agenten.clear()
        elif fehler == "doppelt":
            w.chat_agenten.append(dict(w.chat_agenten[0]))
        return ergebnis

    def frisch(ordner):
        if fehler == "ausfall" and geplant:
            raise ot.OrcaAusfall("Frische Sitzungsliste nicht lesbar")
        return lesen(ordner)

    monkeypatch.setattr(w, "ticket_holen", ticket_gelesen)
    monkeypatch.setattr(w, "sitzungen_im", frisch)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("zeitpunkt", ["ticket_holen", "board"])
@pytest.mark.parametrize("kind", ["chat", "terminal"])
def test_neustart_neue_sitzung_seit_dem_plan_bricht_ab(neustart_welt, monkeypatch, capsys, kind, zeitpunkt):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    original = getattr(w, zeitpunkt)

    def dazu(*args):
        ergebnis = original(*args)
        neuer = chat_eintrag("neu-2")
        neuer["kind"] = kind
        w.chat_agenten.append(neuer)
        return ergebnis

    monkeypatch.setattr(w, zeitpunkt, dazu)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    if zeitpunkt == "board":
        assert_zurueckgenommen(w)
    else:
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_fehler_vor_launch_nimmt_markierung_zurueck(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)

    def prompt_kaputt(*args):
        raise ot.Abbruch("Lesepflicht nicht lesbar")

    monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    err = capsys.readouterr().err
    assert "Start vor Launch gescheitert" in err and "Handgriff" in err
    assert "alter Titel wiederhergestellt" in err and "Alt-Chat-Zeile entfernt" in err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


class FakeFremdNeustart(FakeNeustart, FakeFremdAuf):
    """Orca-/Git-/Legacy-Naht fuer Projekt-Tickets, gleicher Start- und Neustart-Code."""


def test_projekt_zweiter_neustart_erhaelt_alt_zeilen_hinter_werkstueck(tmp_path, monkeypatch):
    """Beispiel 35 am Projekt-Ticket: der Werkstueck-Abschnitt steht am Dateiende, sein Ersetzen
    laesst die `Alt-Chat:`-Zeile dahinter stehen."""
    w = FakeFremdNeustart(tmp_path, monkeypatch)
    neustart_bereit(w, monkeypatch)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.index("## Werkstück") < text.index("Alt-Chat: orca_session_id:neu-1")
    w.chat_agenten.append(chat_eintrag("neu-2"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1", "neu-1", "neu-2"}
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1 and text.count("Starter: orca_session_id:") == 1
    assert len(orca_calls(w, "agent", "launch")) == 3


@pytest.mark.parametrize("modus", ["auf", "neustart", "pruefen"])
@pytest.mark.parametrize("lokal", [True, False])
def test_projekt_start_ausgelassener_host(tmp_path, monkeypatch, capsys, modus, lokal):
    w = FakeFremdNeustart(tmp_path, monkeypatch)
    neustart_bereit(w, monkeypatch)
    if modus == "auf":
        w.chat_agenten = []
    orca = w.orca

    def fremdhost(*args):
        daten = orca(*args)
        if args[:2] in (("agent", "list"), ("worktree", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
        if args[:2] == ("worktree", "list"):
            for eintrag in daten["worktrees"]:
                eintrag["hostId"] = "local" if lokal else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", fremdhost)
    argv = ["neustart", "2700", "--pruefen"] if modus == "pruefen" else [modus, "2700"]
    assert ot.main(argv, naht=w) == (0 if lokal else 1)
    ausgabe = capsys.readouterr()
    if modus == "pruefen":
        assert w.werkstueck_dir is None and orca_calls(w, "chat", "rename") == []
        assert orca_calls(w, "agent", "launch") == [] and ("marke", "2700") not in w.log
        if lokal:
            assert "Werkstueck" in ausgabe.out and "nicht geprueft" in ausgabe.out
            assert "wuerde den einen Chat umbenennen" not in ausgabe.out
    elif lokal:
        assert w.werkstueck_dir.is_dir()
        assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.ordner)
        assert len(orca_calls(w, "agent", "launch")) == 1
        # E7.12l: neuer Chat-Name bei auf und neustart, Alt-Markierung nur bei neustart.
        assert len(orca_calls(w, "chat", "rename")) == 1 + int(modus == "neustart")
    else:
        assert "unvollst" in ausgabe.err
        assert w.werkstueck_dir is None and orca_calls(w, "chat", "rename") == []
        assert orca_calls(w, "agent", "launch") == []


# --- E7.12f: Kind arbeitet nach FERTIG wieder (Beispiele 43 bis 46) ------------------------------------

ARBEITET = {"orcaSessionId": "kind-1", "state": "working"}
FERTIG = {"orcaSessionId": "kind-1", "state": "done"}


def _arbeitet(w, wert, *ordner):
    for p in ordner or (w.target,):
        w.sitzungen[ot.norm(p)] = wert


def _wieder_offen(w):
    return [e for e in w.effects if e[:2] == ("gh", "issue") and e[2] == "reopen"]


def test_e712f_lesen1_arbeitet_bricht_vor_jeder_wirkung_ab(welt, capsys):
    """Beispiel 43: Kind arbeitet wieder - `ende` endet, bevor irgendetwas geschieht."""
    _arbeitet(welt, [ARBEITET])
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "nichts geschlossen, nichts ger" in err
    assert "erst fertig werden lassen" in err
    assert welt.effects == [] and welt.calls != []
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry
    assert not any(c[:2] == ("gh", "issue", "close") for c in welt.calls)
    assert not any(c[0] == "protokoll" for c in welt.calls)


@pytest.mark.parametrize("zustand", ["working", "blocked", "waiting"])
def test_e712f_lesen1_jeder_arbeitende_zustand(welt, capsys, zustand):
    _arbeitet(welt, [dict(ARBEITET, state=zustand)])
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert f"Zustand {zustand}" in capsys.readouterr().err
    assert welt.effects == []


@pytest.mark.parametrize("sitzungen", [[], [FERTIG]])
def test_e712f_lesen1_ruht_oder_fertig_laeuft_wie_bisher(welt, capsys, sitzungen):
    """Beispiel 43 Schluss: ruht das Kind oder ist sein Chat geschlossen, laeuft `ende` wie bisher."""
    _arbeitet(welt, sitzungen)
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()


@pytest.mark.parametrize("wert", [[{"orcaSessionId": "k", "state": None}],
                                   [{"orcaSessionId": "k"}],
                                   [{"orcaSessionId": "k", "state": "schlafend"}]])
def test_e712f_lesen1_unlesbarer_zustand_bricht_ab(welt, capsys, wert):
    """Beispiel 45 (Lesen 1): kein Raeumen auf ungepruefter Grundlage, nichts geschlossen."""
    _arbeitet(welt, wert)
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Orca-Zustand nicht bestimmbar" in capsys.readouterr().err
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.is_dir()


def test_e712f_lesen1_orca_ausfall_bricht_ab(welt, capsys):
    _arbeitet(welt, ot.OrcaAusfall("Orca nicht erreichbar"))
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Orca-Zustand nicht bestimmbar" in capsys.readouterr().err
    assert welt.effects == []


def test_e712f_werkstueck_arbeitet_bricht_ab(tmp_path, monkeypatch, capsys):
    """Beispiel 43: auch ein arbeitendes Kind im Werkstueck-Ordner haelt den Lauf an."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.sitzungen[ot.norm(w.werk)] = [ARBEITET]
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Kind arbeitet wieder" in capsys.readouterr().err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def test_e712f_lesen2_arbeitet_raeumt_nicht_und_oeffnet_wieder(welt, capsys):
    """Beispiel 43, zweiter Satz: Zustandswechsel nach Lesen 1 - `ende` bricht mit ehrlichem
    Stand ab und oeffnet das in diesem Lauf geschlossene Ticket wieder."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "Räumen abgebrochen" in err
    assert "in diesem Lauf geschlossen und wieder geöffnet" in err
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)
    offen = _wieder_offen(welt)
    assert offen and "Kind arbeitet wieder" in offen[-1][-1] and "kind-1" in offen[-1][-1]


def test_e712f_lesen2_arbeitet_schon_zu_ohne_reopen(welt, capsys):
    """Beispiel 46: im Sammel-Lauf war das Ticket schon zu - kein `gh issue reopen`."""
    welt.state = "CLOSED"
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118"],
                   naht=welt) == 0
    out = capsys.readouterr().out
    assert "#2118: übersprungen: Kind arbeitet wieder" in out and "war schon zu" in out
    assert welt.target.is_dir() and not _wieder_offen(welt)
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)


def test_e712f_lesen2_unlesbar_oeffnet_wieder_mit_kommentar(welt, capsys):
    """Beispiel 45 (Lesen 2): "nicht bestimmbar" gilt wie "arbeitet" (Vorgabe (d))."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], ot.OrcaAusfall("Zeitgrenze")]
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Orca-Zustand nicht bestimmbar" in err and "Zeitgrenze" in err
    offen = _wieder_offen(welt)
    assert offen and "Orca-Zustand nicht bestimmbar" in offen[-1][-1]
    assert welt.state == "OPEN" and welt.target.is_dir()
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)


def test_e712f_lesen3_arbeitet_nennt_schon_geraeumte_werkstuecke(tmp_path, monkeypatch, capsys):
    """Beispiel 43: Wechsel erst vor `orca worktree rm` - Meldung nennt die schon geraeumten
    Werkstuecke."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.sitzungen_folge[ot.norm(w.werk)] = [[], []]
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], [ARBEITET]]
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "Werkstücke schon geräumt" in err
    assert str(w.werk) in err
    assert not w.werk.exists() and w.target.is_dir() and w.state == "OPEN"
    assert not any(e[:2] == ("orca", "worktree") for e in w.effects)
    assert _wieder_offen(w)


def test_e712f_reopen_scheitert_nennt_handgriff(welt, monkeypatch, capsys):
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    gh = welt.gh

    def gh_kaputt(*args):
        if args[:2] == ("issue", "reopen"):
            raise ot.Abbruch("Netz weg")
        return gh(*args)

    monkeypatch.setattr(welt, "gh", gh_kaputt)
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Handgriff: `gh issue reopen 2118`" in err and "Netz weg" in err


def test_e712f_sammel_lesen1_ueberspringt_und_raeumt_andere(welt, capsys):
    """Beispiel 46 (g1): Kind arbeitet bei Lesen 1 - eine Zeile, Exit 0, die anderen laufen."""
    welt.state = "CLOSED"
    zweiter = welt.caller.parent / "spaeter raeumbar"
    zweiter.mkdir()
    welt.ziele.append((zweiter, "ticket/2119-spaeter"))
    welt.weitere_zweige.add("ticket/2119-spaeter")
    orca = welt.orca

    def orca_mit_zweitem(*args):
        if args[:2] == ("worktree", "rm") and str(zweiter) in args[3]:
            welt.effects.append(("orca", *args))
            zweiter.rmdir()
            return {}
        daten = orca(*args)
        if args[:2] == ("worktree", "list") and zweiter.exists():
            daten["worktrees"].append({"id": "repo-id::" + str(zweiter), "path": str(zweiter),
                                       "branch": "refs/heads/ticket/2119-spaeter", "repoId": "repo-id",
                                       "childWorktreeIds": [], "parentWorktreeId": None})
        return daten

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(welt, "orca", orca_mit_zweitem)
    _arbeitet(welt, [ARBEITET])
    try:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118,2119"],
                       naht=welt) == 0
    finally:
        monkeypatch.undo()
    out = capsys.readouterr().out
    assert "#2118: übersprungen: Kind arbeitet wieder" in out
    assert "nichts geschlossen, nichts geräumt" in out
    assert welt.target.is_dir() and not zweiter.exists()


def test_e712f_sammel_lesen2_bleibt_kindarbeitet(tmp_path, monkeypatch):
    """Beispiel 46 (g2): der Untertyp kommt aus `beenden` heraus (nicht der pauschale Abbruch)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    b = ot.Befund(ot.Ziel(w.target, w.zweig), "raeumbar", "CLOSED", "aus", "Test",
                  werkstuecke=[ot.Werkstueck(ot.Ziel(w.werk, w.zweig), w.haupt, None)])
    w.sitzungen_folge[ot.norm(w.werk)] = [[], [ARBEITET]]
    with pytest.raises(ot.KindArbeitet) as exc:
        ot.beenden(w, b, "ja", sammel=True)
    assert "Kind arbeitet wieder" in str(exc.value)
    assert w.werk.is_dir()  # Lesen 2 kam vor dem ersten Werkstueck-Raeumen
    assert not any(e[:2] == ("orca", "worktree") for e in w.effects)


def test_e712f_sammel_anderer_abbruch_bleibt_exit1(welt, capsys):
    """Beispiel 46 (g3): Orca-Ausfall bei Lesen 1 beendet den Lauf wie bisher (Exit 1)."""
    welt.state = "CLOSED"
    zweiter = welt.caller.parent / "spaeter raeumbar"
    zweiter.mkdir()
    welt.ziele.append((zweiter, "ticket/2119-spaeter"))
    _arbeitet(welt, ot.OrcaAusfall("Orca nicht erreichbar"))
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118,2119"],
                   naht=welt) == 1
    assert "ABBRUCH" in capsys.readouterr().err


def test_e712f_einzel_lesen2_bleibt_abbruch_exit1(welt, capsys):
    """Beispiel 43/46 (g4): Einzel-Lauf bleibt ein Abbruch mit Exit 1."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Kind arbeitet wieder" in capsys.readouterr().err


def test_e712f_zwei_lesungen_ohne_werkstueck(welt):
    """2 Abfragen je Ordner ohne Werkstueck (Lesen 2 faellt mit Lesen 3 zusammen)."""
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert len([c for c in welt.calls if c[0] == "sitzungen"]) == 2


def test_e712f_lesen1_vor_close_und_lesen3_vor_rm(welt):
    """Test (4): Lesen 1 vor `gh issue close`, die letzte Lesung vor `worktree rm`."""
    ereignisse = []
    orca, gh = welt.orca, welt.gh

    def orca_spur(*args):
        if args[:2] == ("worktree", "rm"):
            ereignisse.append("rm")
        return orca(*args)

    def gh_spur(*args):
        if args[:2] == ("issue", "close"):
            ereignisse.append("close")
        return gh(*args)

    welt.sitzungen[ot.norm(welt.target)] = []
    sitz = welt.sitzungen_im

    def sitzungen_spur(*args, **kwargs):
        ereignisse.append("lesen")
        return sitz(*args, **kwargs)

    welt.orca, welt.gh, welt.sitzungen_im = orca_spur, gh_spur, sitzungen_spur
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert ereignisse[0] == "lesen" and "close" in ereignisse
    assert ereignisse.index("close") > 0 and ereignisse[-2:] == ["lesen", "rm"]


def test_e712f_orca_abfrage_bekommt_zeitgrenze_vom_aufrufer():
    """Der Hook-Aufruf reicht die Zeitgrenze an die Orca-Abfrage (Attrappe zaehlt mit)."""
    gesehen = []

    class N:
        def sitzungen_im(self, ordner, selektor=(), zeit=None):
            gesehen.append(zeit)
            return []

    ot.arbeitende_sitzungen(N(), "X:/x", zeit=2.5)
    assert gesehen == [2.5]


# E7.12i: neue Ablauftests ersetzen nur Prozesse/CLI/Uhr durch die Naht.
# Keine Schlafzeit, keine echte Orca-Sitzung, alle Merker unter tmp_path (H1–H7).
class FakeSelbst(FakeNeustart):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        monkeypatch.chdir(self.ordner)
        monkeypatch.setenv(ot.SESSION_VAR, "alt-1")
        self.role = "ticket"
        self.pid = 101
        self.tote = set()
        self.nt = True
        self.folge = []
        self.pausen = 0
        self.start_argv = []
        self.beim_pause = None
        self.start_fehler = None
        self.gh_fehler = False
        self.send_fehler = False
        self.chat_agenten[0].update(state="working", updatedAt="stand-1")
        ot.starter_setzen(self.ordner / "Auftrag.md", "ursprung")
        ot.starter_ticket_setzen(self.ordner / "Auftrag.md", "872")

    @property
    def merker(self):
        return ot.selbst_pfad(self.ordner, self.nr)

    def windows(self):
        return self.nt

    def rolle(self, cwd):
        return self.role

    def prozess_beenden(self, eigner):
        assert ot.selbst_lesen(self.merker)["zustand"] == "zurueckgezogen"
        self.tote.add(eigner["pid"])

    def kennung(self, pid=None):
        return {"pid": self.pid if pid is None else pid, "startzeit": "test-start"}

    def prozess_lebt(self, eigner):
        return eigner.get("pid") in (101, 202) and eigner["pid"] not in self.tote

    def orca_pfad(self):
        return "C:/Test Orca/orca.exe"

    def git(self, *args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(self.ordner))
        return super().git(*args, **kw)

    def abgekoppelt_starten(self, argv, cwd):
        self.start_argv.append((argv, cwd))
        if self.start_fehler:
            raise self.start_fehler
        self.tote.discard(202)
        return 202

    def pause(self):
        self.pausen += 1
        if self.beim_pause:
            self.beim_pause()
        elif self.start_argv:
            daten = ot.selbst_lesen(self.merker)
            ot.selbst_wechsel(self.merker, daten["zeichen"], {"anmeldung"}, "wartet",
                              eigner=self.kennung(202), erster_herzschlag="test-herzschlag")
        else:
            # Nur die Testattrappe hat einen Sicherheitswaechter gegen Endlosfehler.
            assert self.pausen < 100, "Warte-Schleife erreicht keinen beobachtbaren Endzustand"

    def sitzungen_im(self, ordner):
        if self.folge:
            schritt = self.folge.pop(0)
            if isinstance(schritt, Exception):
                raise schritt
            if isinstance(schritt, tuple):
                self.chat_agenten[0].update(state=schritt[0], updatedAt=schritt[1])
            else:
                self.chat_agenten[0]["state"] = schritt
        return super().sitzungen_im(ordner)

    def gh(self, *args, **kw):
        if args[:2] == ("issue", "comment"):
            self.log.append(("kommentar", *args))
            if self.gh_fehler:
                raise ot.Abbruch("gh offline")
            return "ok"
        return super().gh(*args, **kw)

    def orca(self, *args):
        if args[:2] == ("orchestration", "send"):
            self.log.append(("orca", *args))
            if self.send_fehler:
                raise ot.OrcaAusfall("Versand offline")
            return {"accepted": True}
        return super().orca(*args)


@pytest.fixture
def selbst_welt(tmp_path, monkeypatch):
    return FakeSelbst(tmp_path, monkeypatch)


def selbst_vormerken(w):
    """Eingabe fuer Teil B, wie sie Teil A vor dem WMI-Aufruf hinterlaesst."""
    daten, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
    return ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "anmeldung",
                            nr=w.nr, ordner=str(w.ordner), alt="alt-1", starter="ursprung",
                            rolle=w.role, agent=None, model=None, orca_pfad=w.orca_pfad())


def selbst_lauf(w):
    daten = selbst_vormerken(w)
    w.pid = 202
    return ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker),
                    "--zeichen", daten["zeichen"]], naht=w)


@pytest.mark.parametrize("h7", ["an", None])
def test_selbst_a_tafel_verweigert_ohne_merker(selbst_welt, monkeypatch, capsys, h7):
    w = selbst_welt
    w.h7 = h7
    if h7 is None:
        def unlesbar(*args):
            assert ot.selbst_lesen(w.merker)["zustand"] == "anmeldung"
            raise ot.Abbruch("unlesbar")
        monkeypatch.setattr(w, "halte_stellung", unlesbar)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert "--selbst verweigert sich" in capsys.readouterr().err
    assert not w.merker.exists() and not w.start_argv
    assert not orca_calls(w, "agent", "launch")


@pytest.mark.parametrize("h7", ["semi", "aus"])
def test_selbst_b_anmeldung_erst_herzschlag_keine_wirkung(selbst_welt, capsys, h7):
    w = selbst_welt
    w.h7 = h7
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "wartet" and daten["erster_herzschlag"]
    assert daten["orca_pfad"] == w.orca_pfad()
    assert len(w.start_argv) == 1 and "--selbst-lauf" in w.start_argv[0][0]
    assert w.pausen == 1
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert not orca_calls(w, "chat", "rename") and not orca_calls(w, "agent", "launch")
    aus = capsys.readouterr().out
    assert "Nachfolge angemeldet" in aus and str(w.merker) in aus and "202" in aus


@pytest.mark.parametrize("fehler", ["zwei", "fremd", "starter", "ordner", "terminal", "host"])
def test_selbst_b_ungueltige_anmeldung_raeumt_eigenen_merker(selbst_welt, monkeypatch, fehler):
    w = selbst_welt
    if fehler == "zwei":
        w.chat_agenten.append(chat_eintrag("zweiter"))
    elif fehler == "fremd":
        monkeypatch.setenv(ot.SESSION_VAR, "fremd")
    elif fehler == "starter":
        (w.ordner / "Auftrag.md").write_text("# Kein Starter\n", encoding="utf-8")
    elif fehler == "ordner":
        monkeypatch.chdir(w.caller)
    elif fehler == "terminal":
        w.chat_agenten[0]["kind"] = "terminal"
    else:
        w.chat_agenten[0].pop("hostId")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.merker.exists() and not w.start_argv


def test_selbst_c_entprellung_sechs_updated_reset_starter_mini_bleibt(selbst_welt):
    w = selbst_welt
    w.role = "mini"
    vorher = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    w.folge = ["working", "done", "done", "working"] + [("done", "a")] * 5 + [("done", "b")] * 6
    assert selbst_lauf(w) == 0
    assert w.pausen == 14  # alle 15 Lesungen, kein Start beim Flackern/updatedAt-Wechsel
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "erledigt" and daten["neue_sitzung"] == "neu-1"
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    for z in vorher.splitlines():
        if z.startswith(("Starter:", "Starter-Ticket:")):
            assert z in text
    assert w.orca_befehl == (w.orca_pfad(),)
    assert len(orca_calls(w, "agent", "launch")) == 1
    # E7.12l: Alt-Markierung und neuer Chat-Name auch beim Selbst-Neustart.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert not orca_calls(w, "orchestration", "send")
    assert ".opencode/agent/ks-steuer.md" in orca_calls(w, "agent", "launch")[0][-1]
    # Derselbe Warte-Aufruf startet nie zweimal.
    assert ot.selbst_warten(w, w.merker, daten["zeichen"]) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_selbst_c2_updated_at_als_zahl_zaehlt_ruhige_done_lesung(selbst_welt):
    """Orca liefert `updatedAt` als Zahl (gemessen 2026-12-09: 1796785780966). Fangt: Typ-Pruefung nur auf str."""
    w = selbst_welt
    w.folge = [("done", 1796785780966)] * 5 + [("done", 1796785780967)] * 6
    assert selbst_lauf(w) == 0
    assert w.pausen == 10  # 11 Lesungen: Zahlenwechsel setzt den Zaehler zurueck, Start erst nach sechs gleichen
    assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_selbst_d_h7_waehrend_warten_an(selbst_welt):
    w = selbst_welt
    w.h7 = "an"
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "abgebrochen"
    assert not orca_calls(w, "agent", "launch")
    assert orca_calls(w, "orchestration", "send")[0][3] == "orca_session_id:alt-1"
    assert [a for a in w.log if a[0] == "kommentar"]


@pytest.mark.parametrize("anzahl", [1, 2])
@pytest.mark.parametrize("gh_fehler", [False, True])
def test_selbst_e_r_orca_wiederholung_lokaler_befund(selbst_welt, anzahl, gh_fehler, capsys):
    w = selbst_welt
    w.gh_fehler = gh_fehler
    w.folge = [ot.OrcaAusfall("offline")] * anzahl + ["done"] * 6
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert selbst_lauf(w) == (0 if anzahl == 1 else 1)
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == ("erledigt" if anzahl == 1 else "fehler")
    if anzahl == 2:
        assert not orca_calls(w, "orchestration", "send")
        assert not orca_calls(w, "chat", "rename")
        assert (w.ordner / "Auftrag.md").read_bytes() == vorher
        assert "offline" in w.merker.with_suffix(".log").read_text(encoding="utf-8")
        assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
        aus = capsys.readouterr().out
        assert "Nachfolge: fehler" in aus and "Starter-Weg frei: ja" in aus
        if gh_fehler:
            assert "gh offline" in aus and "gh offline" in daten["meldefehler"]


def test_selbst_f_chat_geschlossen_ohne_meldung(selbst_welt):
    w = selbst_welt
    w.offen["alt-1"] = False
    assert selbst_lauf(w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "chat_geschlossen"
    assert not orca_calls(w, "orchestration", "send")
    assert not [a for a in w.log if a[0] == "kommentar"]


@pytest.mark.parametrize("zustand", ["anmeldung", "wartet", "startet", "starter", "unklar", "ruecknahme_offen"])
@pytest.mark.parametrize("tot", [False, True])
def test_selbst_g_o_zustandstabelle_beide_wege(selbst_welt, monkeypatch, capsys, zustand, tot):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, zustand, eigner=w.kennung(202))
    if tot:
        w.tote.add(202)
    frei = tot and zustand in ("anmeldung", "wartet")
    assert ("Starter-Weg frei: ja" in ot.selbst_bericht(w, w.merker)) is frei
    if not frei:
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
        w.role = "mini"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
        assert ot.main(["neustart", w.nr], naht=w) == 1
        assert not orca_calls(w, "agent", "launch") and not w.start_argv
        if tot and zustand in ("startet", "starter"):
            assert ot.selbst_lesen(w.merker)["zustand"] == "unklar"
            assert "Start unklar" in capsys.readouterr().err
    else:
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
        assert len(w.start_argv) == 1


def test_selbst_h_abbrechen_beendet_wartenden_und_starter_frei(selbst_welt, monkeypatch):
    w = selbst_welt
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    def ende():
        assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
        w.tote.add(202)
    w.beim_pause = ende
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
    w.role = "mini"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    w.chat_agenten[0]["state"] = "done"
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("fehler", ["sicher", "titel", "zeile", "unklar", "ohne_id"])
def test_selbst_i_q_ruecknahme_und_unklar(selbst_welt, monkeypatch, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    original, schreiben = w.orca, ot.alt_chat_setzen
    if fehler in ("sicher", "titel", "zeile"):
        def prompt(*args):
            raise ot.Abbruch("vor Launch kaputt")
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt)
    def orca(*args):
        if args[:2] == ("chat", "rename") and args[5] == "Arbeit alt-1" and fehler == "titel":
            raise ot.OrcaAusfall("Rueckname kaputt")
        if args[:2] == ("agent", "launch") and fehler == "ohne_id":
            w.log.append(("orca", *args))
            return {"outcome": {"kind": "chat"}}
        return original(*args)
    def zeile(ordner, sid, *, entfernen=False):
        if entfernen and fehler == "zeile":
            raise OSError("Rueckzeile kaputt")
        return schreiben(ordner, sid, entfernen=entfernen)
    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(ot, "alt_chat_setzen", zeile)
    w.launch_fehler = fehler == "unklar"
    assert selbst_lauf(w) == 1
    daten = ot.selbst_lesen(w.merker)
    erwartet = "fehler" if fehler == "sicher" else "ruecknahme_offen" if fehler in ("titel", "zeile") else "unklar"
    assert daten["zustand"] == erwartet
    ziel = "ursprung" if erwartet == "fehler" else "alt-1"
    assert orca_calls(w, "orchestration", "send")[0][3] == "orca_session_id:" + ziel
    assert len(orca_calls(w, "agent", "launch")) == (1 if erwartet == "unklar" else 0)
    if erwartet == "unklar":
        assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
        assert w.chat_agenten[0]["title"].startswith("alt –")
    elif erwartet == "fehler":
        assert ot.alt_chats_lesen(w.ordner) == set()
        assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    if erwartet != "fehler":
        assert daten["handgriff"]
        assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w) == 1
        assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 0
        assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"


def test_selbst_j_herzschlag_ohne_frist(selbst_welt):
    w = selbst_welt
    def spaet():
        if w.pausen == 12:
            daten = ot.selbst_lesen(w.merker)
            ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "wartet",
                              eigner=w.kennung(202), erster_herzschlag="spaet")
        assert not orca_calls(w, "agent", "launch")
    w.beim_pause = spaet
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    assert w.pausen == 12


@pytest.mark.parametrize("unklar", [False, True])
def test_selbst_k_wmi_start_sicher_oder_unklar(selbst_welt, unklar):
    w = selbst_welt
    w.start_fehler = ot.SelbstStartUnklar("WMI Antwort verloren") if unklar else ot.Abbruch("WMI ReturnValue=21")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == ("unklar" if unklar else "fehler")
    assert len(w.start_argv) == 1 and not orca_calls(w, "agent", "launch")


def test_selbst_m_windows_verlangt(selbst_welt):
    w = selbst_welt
    w.nt = False
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.merker.exists() and not w.start_argv


def test_selbst_n_os_sperre_serialisiert_auch_tote_uebernahme(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "wartet", eigner=w.kennung(303))
    with ot.selbst_sperre(w.merker), pytest.raises(ot.Abbruch, match="Merker gesperrt"):
        ot.selbst_reservieren(w, w.merker, "starter")
    erster, _ = ot.selbst_reservieren(w, w.merker, "starter")
    with pytest.raises(ot.Abbruch, match="Neustart laeuft schon"):
        ot.selbst_reservieren(w, w.merker, "anmeldung")
    assert ot.selbst_lesen(w.merker)["zeichen"] == erster["zeichen"]


def test_selbst_o_pruefen_lokal_vor_orca_ohne_wirkung(selbst_welt, monkeypatch, capsys):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "fehler", grund="Start scheiterte")
    vorher = w.merker.read_bytes()
    original = w.orca
    def offline(*args):
        if args[:2] == ("worktree", "list"):
            raise ot.OrcaAusfall("offline")
        return original(*args)
    monkeypatch.setattr(w, "orca", offline)
    assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
    aus = capsys.readouterr()
    assert "Nachfolge: fehler" in aus.out and "Starter-Weg frei: ja" in aus.out
    assert "offline" in aus.err and w.merker.read_bytes() == vorher


def test_selbst_erledigt_nachfolge_done_sperrt_starter_bis_trotzdem(selbst_welt, monkeypatch, capsys):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role = "mini"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", w.nr, "--trotzdem"], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 2


@pytest.mark.parametrize("fehler", ["working", "h7", "orca", "vor_launch"])
def test_selbst_erledigt_nachweis_ueberlebt_starter_abbruch(selbst_welt, monkeypatch, capsys, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role, w.pid = "mini", 101
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    vorher = ot.selbst_lesen(w.merker)
    with monkeypatch.context() as m:
        if fehler == "working":
            w.chat_agenten[-1]["state"] = "working"
        elif fehler == "h7":
            w.h7 = "an"
        elif fehler == "orca":
            original = w.orca
            def offline(*args):
                if args[:2] == ("agent", "list"):
                    raise ot.OrcaAusfall("offline")
                return original(*args)
            m.setattr(w, "orca", offline)
        else:
            def prompt(*args):
                raise ot.Abbruch("vor Launch kaputt")
            m.setattr(ot, "sitzungs_prompt", prompt)
        # --trotzdem hebt nur den Doppelstart-Schutz auf, nicht die anderen Gates.
        extra = ["--trotzdem"] if fehler in ("h7", "vor_launch") else []
        assert ot.main(["neustart", w.nr, *extra], naht=w) == 1
    nachher = ot.selbst_lesen(w.merker)
    for feld in ("zustand", "art", "zeichen", "neue_sitzung", "selbststart_zeit"):
        assert nachher[feld] == vorher[feld]
    w.chat_agenten[-1]["state"], w.h7 = "done", "semi"
    capsys.readouterr()
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


@pytest.mark.parametrize("fehler", ["h7", "rolle", "starter", "orca", "werkstueck"])
def test_selbst_erledigt_nachweis_ueberlebt_selbst_vorpruefung(selbst_welt, monkeypatch, capsys, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.pid = 101
    monkeypatch.setenv(ot.SESSION_VAR, "neu-1")
    vorher = ot.selbst_lesen(w.merker)
    auftrag = (w.ordner / "Auftrag.md").read_bytes()
    with monkeypatch.context() as m:
        if fehler == "h7":
            w.h7 = "an"
        elif fehler == "rolle":
            w.role = "unbekannt"
        elif fehler == "starter":
            (w.ordner / "Auftrag.md").write_text("# Kein Starter\n", encoding="utf-8")
        elif fehler == "orca":
            def offline(*args):
                raise ot.OrcaAusfall("offline")
            m.setattr(w, "sitzungen_im", offline)
        else:
            def vorpruefung(*args, **kwargs):
                raise ot.Abbruch("Werkstueck nicht startbar")
            m.setattr(ot, "neustart_plan", vorpruefung)
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    nachher = ot.selbst_lesen(w.merker)
    for feld in ("zustand", "art", "zeichen", "neue_sitzung", "selbststart_zeit"):
        assert nachher[feld] == vorher[feld]
    (w.ordner / "Auftrag.md").write_bytes(auftrag)
    w.role, w.h7 = "mini", "semi"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    capsys.readouterr()
    assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
    assert "Starter-Weg frei: nein" in capsys.readouterr().out
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert not w.start_argv
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


@pytest.mark.parametrize("fall", ["nachfolge", "working", "offline", "anderer", "trotzdem"])
def test_selbst_erledigt_pruefen_entspricht_starter_weg(selbst_welt, monkeypatch, capsys, fall):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role, w.pid = "mini", 101
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    if fall == "working":
        w.chat_agenten[-1]["state"] = "working"
    elif fall == "offline":
        original = w.orca
        def offline(*args):
            if args[:2] == ("agent", "list"):
                raise ot.OrcaAusfall("offline")
            return original(*args)
        monkeypatch.setattr(w, "orca", offline)
    elif fall == "anderer":
        w.offen["neu-1"] = False
        w.chat_agenten.append(chat_eintrag("anderer"))
    extra = ["--trotzdem"] if fall == "trotzdem" else []
    frei = fall in ("anderer", "trotzdem")
    vorher = w.merker.read_bytes()
    capsys.readouterr()
    assert ot.main(["neustart", w.nr, "--pruefen", *extra], naht=w) == (0 if frei else 1)
    aus = capsys.readouterr().out
    assert aus.count("Starter-Weg frei:") == 1
    assert "Starter-Weg frei: " + ("ja" if frei else "nein") in aus
    assert w.merker.read_bytes() == vorher
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", w.nr, *extra], naht=w) == (0 if frei else 1)
    assert len(orca_calls(w, "agent", "launch")) == (2 if frei else 1)


@pytest.mark.parametrize("phase", ["pruefung", "wmi_start"])
def test_selbst_abbruch_anmeldung_beendet_nie_den_aufrufer(selbst_welt, monkeypatch, capsys, phase):
    w = selbst_welt
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    original = w.halte_stellung if phase == "pruefung" else w.abgekoppelt_starten
    abbrueche = []
    def unterbrechen(*args):
        monkeypatch.setattr(w, "halte_stellung" if phase == "pruefung" else "abgekoppelt_starten", original)
        merker = ot.selbst_lesen(w.merker)
        assert merker["zustand"] == "anmeldung" and merker["eigner"] == w.kennung(101)
        abbrueche.append(ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w))
        assert 101 not in w.tote  # Der Anmelde-Aufruf darf geordnet zurueckkehren.
        if phase == "wmi_start":
            w.pid = 202
            try:
                assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker),
                                "--zeichen", merker["zeichen"]], naht=w) == 0
            finally:
                w.pid = 101
        return original(*args)
    monkeypatch.setattr(w, "halte_stellung" if phase == "pruefung" else "abgekoppelt_starten", unterbrechen)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert abbrueche and all(code == 0 for code in abbrueche)
    assert "zurueckgezogen" in capsys.readouterr().err
    assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
    assert not w.tote
    assert not orca_calls(w, "agent", "launch") and not orca_calls(w, "chat", "rename")
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher


@pytest.mark.parametrize("selbst", [False, True])
def test_selbst_posix_sperre_starter_bleibt_nutzbar(selbst_welt, monkeypatch, capsys, selbst):
    import builtins
    w = selbst_welt
    w.nt = False
    sperren = []
    # OS-Grenze auf Windows nachbilden; kein POSIX-Prozessstart und kein Orca.
    monkeypatch.setitem(sys.modules, "fcntl", SimpleNamespace(
        LOCK_EX=2, LOCK_NB=4, LOCK_UN=8,
        flock=lambda fd, operation: sperren.append(operation)))
    original = builtins.__import__
    def ohne_msvcrt(name, *args, **kwargs):
        if name == "msvcrt":
            raise ModuleNotFoundError("Kein msvcrt auf POSIX")
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", ohne_msvcrt)
    if not selbst:
        w.role = "mini"
        w.chat_agenten[0]["state"] = "done"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr] + (["--selbst"] if selbst else []), naht=w) == int(selbst)
    assert sperren and sperren == [6, 8] * (len(sperren) // 2)
    assert not w.start_argv
    assert len(orca_calls(w, "agent", "launch")) == (0 if selbst else 1)
    if selbst:
        assert "--selbst braucht den Windows-Start ueber WMI" in capsys.readouterr().err
        assert not w.merker.exists()
    else:
        assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"


@pytest.mark.parametrize("selbst_zuerst", [False, True])
def test_selbst_n_verschraenkte_echte_aufrufe(selbst_welt, monkeypatch, selbst_zuerst):
    w = selbst_welt
    original = w.halte_stellung
    anderer = []
    def verschraenkt(*args):
        monkeypatch.setattr(w, "halte_stellung", original)
        rolle = w.role
        sitzung = ot.os.environ[ot.SESSION_VAR]
        w.role = "mini" if selbst_zuerst else "ticket"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1" if selbst_zuerst else "alt-1")
        anderer.append(ot.main(["neustart", w.nr] + ([] if selbst_zuerst else ["--selbst"]), naht=w))
        w.role = rolle
        monkeypatch.setenv(ot.SESSION_VAR, sitzung)
        return original(*args)
    monkeypatch.setattr(w, "halte_stellung", verschraenkt)
    if not selbst_zuerst:
        w.role = "mini"
        w.chat_agenten[0]["state"] = "done"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr] + (["--selbst"] if selbst_zuerst else []), naht=w) == 0
    assert anderer == [1]
    assert len(orca_calls(w, "agent", "launch")) == (0 if selbst_zuerst else 1)
    assert len(w.start_argv) == (1 if selbst_zuerst else 0)


@pytest.mark.parametrize("zustand", ["fehler", "abgebrochen", "unklar", "ruecknahme_offen",
                                     "chat_geschlossen", "zurueckgezogen", "erledigt"])
def test_selbst_p_lage_zeigt_fehlerzustand(lage_welt, tmp_path, monkeypatch, capsys, zustand):
    w = lage_welt
    pfad = str(tmp_path)
    w.worktrees.append({"id": "r::" + pfad, "path": pfad, "branch": "refs/heads/ticket/2700-kurz"})
    w.agenten[pfad] = [{"orcaSessionId": "alt-1", "state": "done", "updatedAt": "stand"}]
    w.shows = {"alt-1": {"places": [{"orcaSessionId": "alt-1"}]}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]}]
    merker = ot.selbst_pfad(tmp_path, "2700")
    with ot.selbst_sperre(merker):
        ot.selbst_schreiben(merker, {"zustand": zustand, "zeichen": "test-zeichen", "eigner": {}})
    vorher = merker.read_bytes()
    assert ot.main(["lage"], naht=w) == 0
    aus = capsys.readouterr().out
    if zustand in ("fehler", "abgebrochen", "unklar", "ruecknahme_offen"):
        assert "Nachfolge: " + zustand in aus
    else:
        assert "Nachfolge:" not in aus
    assert merker.read_bytes() == vorher


@pytest.mark.parametrize("antwort,exitcode,erwartet", [
    ("ReturnValue=0 ProcessId=202", 0, None),
    ("ReturnValue=21 ProcessId=0", 0, ot.Abbruch),
    ("unlesbar", 0, ot.SelbstStartUnklar),
    ("FEHLER", 1, ot.SelbstStartUnklar),
    (None, None, ot.SelbstStartUnklar),
])
def test_selbst_wmi_naht_parameter_und_antwort_ohne_prozess(selbst_welt, monkeypatch, antwort, exitcode, erwartet):
    w = selbst_welt
    gesehen = []
    def prozess(argv, cwd, erlaubt, zeit):
        gesehen.append(argv)
        param = json.loads(Path(argv[-1]).read_text(encoding="utf-8"))
        assert param["cwd"] == str(w.ordner) and param["show_window"] == 0
        assert param["commandline"] == subprocess.list2cmdline(["C:/Test Python/python.exe", "warte.py"])
        assert "Win32_Process" in Path(argv[-2]).read_text(encoding="utf-8-sig")
        assert zeit == 60 and "powershell.exe" == argv[0]
        if antwort is None:
            raise subprocess.TimeoutExpired(argv, zeit)
        return SimpleNamespace(stdout=antwort, stderr="", returncode=exitcode)
    monkeypatch.setattr(w, "prozess", prozess, raising=False)
    if erwartet:
        with pytest.raises(erwartet):
            ot.Naht.abgekoppelt_starten(w, ["C:/Test Python/python.exe", "warte.py"], w.ordner)
    else:
        assert ot.Naht.abgekoppelt_starten(w, ["C:/Test Python/python.exe", "warte.py"], w.ordner) == 202
    assert len(gesehen) == 1 and not orca_calls(w, "agent", "launch")


def test_selbst_merker_unlesbar_sperrt(selbst_welt):
    w = selbst_welt
    w.merker.parent.mkdir(parents=True)
    w.merker.write_text("{kaputt", encoding="utf-8")
    assert "Starter-Weg frei: nein" in ot.selbst_bericht(w, w.merker)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.start_argv
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 0


def test_selbst_wmi_kind_ohne_session_variablen(selbst_welt, monkeypatch):
    w = selbst_welt
    daten = selbst_vormerken(w)
    w.pid = 202
    monkeypatch.delenv(ot.SESSION_VAR)
    w.starter_agenten = []  # urspruenglicher Starter ist nicht mehr erreichbar
    w.folge = ["done"] * 6
    assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]], naht=w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"
    assert w.orca_befehl == ("C:/Test Orca/orca.exe",)
    assert "Starter: orca_session_id:ursprung" in (w.ordner / "Auftrag.md").read_text(encoding="utf-8")


def test_selbst_m53_voller_orca_pfad_am_echten_aufrufweg(selbst_welt, monkeypatch):
    w = selbst_welt
    original = w.orca
    programme = []
    def prozess(argv, cwd, **kw):
        programme.append(argv[0])
        assert argv[-1] == "--json"
        result = original(*argv[1:-1])
        return SimpleNamespace(stdout=json.dumps({"ok": True, "result": result}))
    monkeypatch.setattr(w, "prozess", prozess, raising=False)
    monkeypatch.setattr(w, "orca", lambda *a: ot.Naht.orca(w, *a))
    monkeypatch.setenv("PATH", "")
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    assert programme and set(programme) == {w.orca_pfad()}
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("lebt,start,erwartet", [
    (False, None, False), (None, None, None), (True, None, None),
    (True, "alte-startzeit", True), (True, "neue-startzeit", False),
])
def test_selbst_prozess_kennung_keine_freigabe_bei_unbestimmbar(monkeypatch, lebt, start, erwartet):
    import prozess_kennung as pk
    monkeypatch.setattr(pk, "_pid_alive", lambda pid: lebt)
    monkeypatch.setattr(pk, "_pid_start_time_iso", lambda pid: start)
    assert ot.Naht.prozess_lebt(None, {"pid": 202, "startzeit": "alte-startzeit"}) is erwartet


def test_selbst_abbruch_quittiert_nie_lebenden_startet(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "startet")
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "startet"


def test_selbst_warteprozess_vor_herzschlag_tot(selbst_welt, capsys):
    w = selbst_welt
    w.beim_pause = lambda: w.tote.add(202)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert "vor erstem Herzschlag gestorben" in capsys.readouterr().err
    assert ot.selbst_lesen(w.merker)["zustand"] == "fehler"
    assert not orca_calls(w, "agent", "launch")


def test_selbst_marker_zurueckgezogen_oder_fremdes_zeichen_startet_nichts(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    vorher = w.merker.read_bytes()
    assert ot.selbst_warten(w, w.merker, "fremdes-zeichen") == 0
    assert w.merker.read_bytes() == vorher
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "zurueckgezogen")
    assert ot.selbst_warten(w, w.merker, daten["zeichen"]) == 0
    assert not orca_calls(w, "agent", "launch")


@pytest.mark.parametrize("gleiche_startzeit", [False, True])
def test_selbst_abbrechen_kill_nur_am_identischen_griff(selbst_welt, monkeypatch, gleiche_startzeit):
    import prozess_kennung as pk
    w = selbst_welt
    aufrufe = []
    ticks = 10_000_000  # selbst gesetzte Test-Startzeit, keine echte PID/Uhr
    start = (pk._FILETIME_EPOCHE + pk.timedelta(microseconds=ticks // 10)).isoformat()
    def warten(handle, zeit):
        aufrufe.append(("warten", handle, zeit))
        return pk._WAIT_TIMEOUT if zeit == 0 else pk._WAIT_OBJECT_0
    def kill(handle, code):
        aufrufe.append(("kill", handle, code))
        return True
    k = SimpleNamespace(WaitForSingleObject=warten, TerminateProcess=kill,
                        CloseHandle=lambda h: aufrufe.append(("close", h)))
    monkeypatch.setattr(pk, "_win_handle", lambda pid, rechte: "gehaltener-griff")
    monkeypatch.setattr(pk, "_win_start_filetime", lambda h: ticks)
    monkeypatch.setattr(pk, "_win_api", lambda: {"k": k})
    eigner = {"pid": 202, "startzeit": start if gleiche_startzeit else "andere-startzeit"}
    if gleiche_startzeit:
        ot.Naht.prozess_beenden(w, eigner)
        assert ("kill", "gehaltener-griff", 1) in aufrufe
        assert ("warten", "gehaltener-griff", 0xFFFFFFFF) in aufrufe
    else:
        with pytest.raises(ot.Abbruch, match="andere Startzeit, kein Kill"):
            ot.Naht.prozess_beenden(w, eigner)
        assert not any(a[0] == "kill" for a in aufrufe)
    assert aufrufe[-1] == ("close", "gehaltener-griff")


def test_selbst_meldewege_versuch_genau_einmal_fehler_lokal(selbst_welt):
    w = selbst_welt
    w.h7, w.gh_fehler, w.send_fehler = "an", True, True
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "abgebrochen"
    assert "gh offline" in daten["meldefehler"] and "Versand offline" in daten["meldefehler"]
    assert len(orca_calls(w, "orchestration", "send")) == 1
    assert len([a for a in w.log if a[0] == "kommentar"]) == 1
    assert "Versand offline" in w.merker.with_suffix(".log").read_text(encoding="utf-8")


def test_selbst_starter_abbruch_ohne_behandelten_ausgang_bleibt_gesperrt(neustart_welt, monkeypatch):
    w = neustart_welt
    def unterbrochen(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(ot, "neustart_starter_ausfuehren", unterbrochen)
    with pytest.raises(KeyboardInterrupt):
        ot.main(["neustart", w.nr], naht=w)
    assert ot.selbst_lesen(ot.selbst_pfad(w.ordner, w.nr))["zustand"] == "starter"


def test_selbst_nach_launch_abschluss_schreibfehler_ist_nie_fehler_frei(selbst_welt, monkeypatch):
    w = selbst_welt
    original = Path.write_text
    fehler = []
    def schreiben(pfad, text, *args, **kw):
        if pfad == w.merker and '"zustand": "erledigt"' in text and not fehler:
            fehler.append("einmaliger Schreibfehler")
            raise OSError("Abschluss nicht gespeichert")
        return original(pfad, text, *args, **kw)
    monkeypatch.setattr(Path, "write_text", schreiben)
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "unklar"
    assert "Starter-Weg frei: nein" in ot.selbst_bericht(w, w.merker)
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert w.chat_agenten[0]["title"].startswith("alt –")
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


# --- GL25-E1: Klon-Pfad aus Orca (Ticket #3806) --------------------------------------------------

KS_KENNUNG = "github.com/Hans-Henschel/kalter-stern"


class _KlonNaht:
    """Minimal-Naht: gibt eine feste `repo list`-Antwort zurueck und merkt sich jeden Aufruf."""

    def __init__(self, repos=None, fehler=None):
        self.repos, self.fehler, self.aufrufe = repos, fehler, []

    def orca(self, *args, **kw):
        self.aufrufe.append(args)
        if self.fehler:
            raise ot.Abbruch(self.fehler)
        return {"repos": self.repos}


def _repo(pfad, kennung=KS_KENNUNG):
    return {"id": pfad, "path": pfad, "kind": "git", "gitRemoteIdentity": {"canonicalKey": kennung}}


def test_razer_klon_und_ssh_unveraendert_ohne_abfrage():
    naht = _KlonNaht(repos=[_repo("X:/falsch")])
    assert ot.klon_pfad(naht, "razer") == ot.RAZER_KLON == r"C:\ks\Bau_System"
    assert naht.aufrufe == []
    text = ot.fern_ersatz("9", "sess-1", None, "razer", ot.RAZER_KLON)
    assert text == ('Ersatz: ssh hansh@razer "cd C:\\ks\\Bau_System && python scripts/orca_ticket.py '
                    'auf 9 --starter orca_session_id:sess-1 --ohne-start" und danach worker-start von Hand')


def test_klon_aus_orca_repo_list_genau_ein_treffer():
    naht = _KlonNaht(repos=[_repo("D:/ks/Bau_System"), _repo("D:/anderes", "github.com/x/y")])
    assert ot.klon_pfad(naht, "mini") == "D:/ks/Bau_System"
    assert naht.aufrufe == [("repo", "list", "--environment", "mini")]  # Naht.orca haengt --json selbst an


@pytest.mark.parametrize("worktrees", ["D:/ks/Bau_System.worktrees/867", "D:\\ks\\Bau_System.worktrees\\867"])
def test_klon_abfrage_schliesst_worktrees_pfade_aus(worktrees):
    naht = _KlonNaht(repos=[_repo(worktrees), _repo("D:/ks/Bau_System")])
    assert ot.klon_pfad(naht, "mini") == "D:/ks/Bau_System"


def test_klon_abfrage_mehrdeutig_bricht_laut_ab_mit_kandidaten_und_hinweis():
    naht = _KlonNaht(repos=[_repo("D:/a/Bau_System"), _repo("E:/b/Bau_System")])
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "mini")
    text = str(exc.value)
    assert "D:/a/Bau_System" in text and "E:/b/Bau_System" in text
    assert "Registrierung in Orca berichtigen" in text and "orca repo add/remove --environment mini" in text


def test_klon_abfrage_null_treffer_bricht_laut_ab():
    naht = _KlonNaht(repos=[_repo("D:/ks/Bau_System.worktrees/1"), _repo("D:/x", "github.com/x/y")])
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "mini")
    assert "Registrierung in Orca berichtigen" in str(exc.value)


def test_klon_abfrage_fehler_bricht_laut_ab():
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(_KlonNaht(fehler="orca weg"), "mini")
    assert "orca weg" in str(exc.value) and "Registrierung in Orca berichtigen" in str(exc.value)


def test_klon_option_gibt_es_nicht():
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "1", "--rechner", "mini", "--klon", "D:/x"], naht=_KlonNaht())
    assert exc.value.code == 2


def test_ersatz_hinweis_nicht_razer_lokale_anmeldung_ohne_ssh():
    text = ot.fern_ersatz("9", "sess-1", None, "mini", "D:/ks/Bau_System")
    assert "ssh" not in text.lower()
    assert "mini" in text and "D:/ks/Bau_System" in text and "python scripts/orca_ticket.py" in text


# --- GL25-E1 Nachbesserung (Audit Runde 1): Meldungen nennen den tatsaechlichen Rechner -----------

@pytest.mark.parametrize("modus,erwartet", [
    ("close", "Anlage am mini erfolgt (Ordner C:\\ticket ordner\\2700), Terminal-Schließen fehlgeschlagen:"),
    ("bestaetigung", "wartet auf Bestätigung am mini (state=starting)"),
    ("dispatch", "Angelegter mini-Ordner:"),
    ("lesen-weg", "mini-Stand unklar (Anlage evtl. teilweise erfolgt)"),
    ("spaeter-fehler", "mini-Ausgabe:\n"),
])
def test_gl25_fern_texte_nennen_mini_statt_razer(fern_3202, monkeypatch, capsys, modus, erwartet):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    ot.main(["auf", "2700", "--rechner", "mini"], naht=w)
    capture = capsys.readouterr()
    text = capture.out + capture.err
    assert erwartet in text
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    create = next(c for c in calls if c[:2] == ["terminal", "create"])
    assert create[create.index("--worktree") + 1] == "path:D:/ks/Bau_System"
    # Eigene Meldungen des Programms: kein Razer-Festtext (Orca-Rohtext der Fake-Fehler ausgenommen).
    eigen = [z for z in text.splitlines() if "ws://razer" not in z]
    assert not any("Razer" in z for z in eigen), eigen


def test_gl25_fern_beenden_vor_ort_nennt_ort():
    class _N:
        orca = None

    def unvollstaendig(*a, **kw):
        return {"truncated": True, "worktrees": [], "hostScope": {"omittedHostIds": []}}

    for ort, name in [("mini", "mini-Worktree-Liste unvollstaendig"),
                      (None, "Razer-Worktree-Liste unvollstaendig")]:
        n = _N()
        n.orca = unvollstaendig
        kw = {} if ort is None else {"ort": ort}
        with pytest.raises(ot.Abbruch) as exc:
            ot.fern_beenden_vor_ort(n, "1", "", True, **kw)
        assert name in str(exc.value)


def _orca_mit_selektor(welt, selektor):
    basis = orca_mit_fremdhost(welt, "fremder-host")

    def f(*args):
        daten = basis(*args)
        if args[:2] == ("worktree", "list") and selektor is not None:
            daten["hostScope"]["omittedHostSelectors"] = [{"hostId": "fremder-host", "selector": selektor}]
        return daten
    return f


@pytest.mark.parametrize("selektor,erwartet,verboten", [
    ("--environment razer", " Liegt der Ordner am Razer? Dann `ende --ticket <nr> --rechner razer`.", "mini"),
    ("--environment mini", " Liegt der Ordner am mini? Dann `ende --ticket <nr> --rechner mini`.", "Razer"),
])
def test_gl25_ende_hinweis_nennt_rechner_aus_ausgelassenem_host(welt, monkeypatch, capsys, selektor, erwartet, verboten):
    monkeypatch.setattr(welt, "orca", _orca_mit_selektor(welt, selektor))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert err.endswith(erwartet + "\n")
    assert verboten not in err
    assert welt.effects == [] and welt.state == "OPEN"


def test_gl25_ende_hinweis_ohne_selektor_nennt_kandidaten_laut(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt, "orca", _orca_mit_selektor(welt, None))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    # keine feste Rechnerliste: kein `mini` geraten; Host-Id und Verweis auf die Orca-Liste stehen laut da
    # (der alte Razer-Satz bleibt, weil tests :1135 ihn ohne Selektor erwartet)
    assert "mini" not in err
    assert "Rechner nicht bestimmbar" in err and "fremder-host" in err and "orca host list" in err and "--rechner <name>" in err
