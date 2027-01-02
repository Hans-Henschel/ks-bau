"""Ruhende Ticket-Ordner verschieben und zurueck (`ks_struktur_migration.py verschieben`).

Testgrenze: faengt halb verschobene Tickets, Eingriff unter laufender Arbeit und Wirkung ohne Freigabe;
faengt nicht das Verhalten der echten Orca-App und andere Rechner. Echtes git an Mini-Repos in tmp_path
mit gesetztem KS_SYSTEM_ORT; Orca ist nachgebaut, die Prozess-Messung meist auch (echt im Sperr-Test).
"""
import base64
import io
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

import ks_struktur_migration as sm
from tests import test_umzug_zwei_orte as zwei_orte
from tests.test_umzug_zwei_orte import gleich, ordner, schalter
from tests.test_wurzeln_ticket_papier import git, repo

welt = zwei_orte.welt          # Fixture: `tmp_path` als <Ort> mit gesetztem KS_SYSTEM_ORT

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="verschiebt echte git-Arbeitsbaeume in tmp_path; Verweise, HEAD und Status nach "
                         "`git worktree move` sind nur an echtem git belegt",
    zustaendig="W-KSBAU-6-B8",
)


def powershell_liest_namen(zeile):
    """Wert hinter `--display-name`, wie der PowerShell-Parser ihn liest (nur Parser, nichts wird
    ausgefuehrt); None ohne PowerShell."""
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        return None
    skript = (
        "$a = [System.Management.Automation.Language.Parser]::ParseInput($env:KS_ZEILE, [ref]$null, [ref]$null);"
        "if ($a.EndBlock.Statements.Count -ne 1) { exit 2 };"
        "$e = $a.Find({ param($x) $x -is [System.Management.Automation.Language.CommandAst] }, $true).CommandElements;"
        "for ($i = 0; $i -lt $e.Count; $i++) { if ($e[$i].Extent.Text -eq '--display-name') {"
        "$w = $e[$i + 1]; if ($w -isnot [System.Management.Automation.Language.StringConstantExpressionAst])"
        " { exit 3 }; [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($w.Value)) } }"
    )
    lauf_ps = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", skript], capture_output=True,
                             text=True, stdin=subprocess.DEVNULL, timeout=60,
                             env={**os.environ, "KS_ZEILE": zeile})
    assert lauf_ps.returncode == 0, (lauf_ps.returncode, lauf_ps.stderr)
    return base64.b64decode(lauf_ps.stdout.strip()).decode("utf-8")


class Rechner:
    """Nachgebaute Naht: Orca leitet ihre Eintraege wie die App aus git ab (ein verschobener Ordner ist ein
    neuer Eintrag ohne Nummer, Namen und Eltern); git ist echt und wird mitgeschrieben."""

    def __init__(self, welt):
        self.welt = welt
        self.haupt = {"code": welt.ablage / "ks-bau" / "_haupt", "papier": welt.ort / "Bau_System"}
        for pfad in self.haupt.values():
            repo(pfad)
            (pfad / ".git" / "info").mkdir(exist_ok=True)
            (pfad / ".git" / "info" / "exclude").write_text("/Auftrag.md\n/_runtime/\n", encoding="utf-8")
        self.meta = {}              # normierter Pfad -> linkedIssue/displayName/parentWorktreeId
        self.sitzungen = []         # Pfade mit laufender Sitzung
        self.halter = {}            # normierter Pfad -> (treffer, fehler)
        self.orca_aus = False
        self.schluckt = False       # `worktree set` meldet Erfolg, setzt nichts
        self.git_bricht = None      # Repo-Name, dessen naechstes `worktree move` scheitert
        self.aufrufe = []
        self.gits = []
        self.liste_zusatz = {}      # normierter Pfad -> "prunable" | None (None: Block fehlt in der Liste)
        self.unsichtbar = set()     # normierte Pfade, die Orca (noch) nicht fuehrt
        self.spaeter = {}           # normierter Pfad -> so viele Listen fehlt der Eintrag noch
        self.ausgelassen = []       # nicht eingesehene andere Rechner (`omittedHostIds`)
        self.fremde = []            # Eintraege anderer Rechner
        self._naht = sm.ot.Naht()

    # --- git ---
    def git(self, *args, cwd=None, **kw):
        self.gits.append((args, str(cwd)))
        if args[:2] == ("worktree", "move") and self.git_bricht and gleich(cwd, self.haupt[self.git_bricht]):
            self.git_bricht = None
            raise sm.ot.Abbruch("git worktree move: verweigert")
        p = self._naht.git(*args, cwd=cwd, zeit=60, **kw)       # 60 s: Haenger wird rot (H6)
        if args[:2] == ("worktree", "list") and self.liste_zusatz:
            bloecke = []
            for block in p.stdout.split("\0\0"):
                pfad = block.split("\0")[0].partition(" ")[2]
                if pfad and sm.ot.norm(pfad) in self.liste_zusatz:
                    zusatz = self.liste_zusatz[sm.ot.norm(pfad)]
                    if zusatz is None:
                        continue
                    block += "\0" + zusatz
                bloecke.append(block)
            p.stdout = "\0\0".join(bloecke)
        return p

    def bewegungen(self):
        return [a for a, _ in self.gits if a[:2] == ("worktree", "move")]

    # --- Halter ---
    def halter_messen(self, pfad):
        raise AssertionError("die volle Messung (Restart Manager ueber jede Datei) ist unbezahlbar")

    def halter_prozesse(self, pfad, liste):
        befund = sm.ot.HalterBefund()
        treffer, fehler = self.halter.get(sm.ot.norm(pfad), ([], []))
        befund.treffer.extend(treffer)
        befund.fehler.extend(fehler)
        return befund

    # --- Orca ---
    def eintraege(self):
        erg = []
        for name, haupt in self.haupt.items():
            # Aus den Verwaltungsdateien von git gelesen: je Liste kein eigener Prozess.
            verweise = (haupt / ".git" / "worktrees").glob("*/gitdir")
            for pfad in [str(haupt)] + [str(Path(v.read_text(encoding="utf-8").strip()).parent) for v in verweise]:
                e = {"id": "%s::%s" % (name, pfad), "path": pfad, "hostId": "local",
                     "displayName": os.path.basename(pfad), "linkedIssue": None, "parentWorktreeId": None}
                e.update(self.meta.get(sm.ot.norm(pfad), {}))
                if sm.ot.norm(pfad) not in self.unsichtbar:
                    erg.append(e)
        return erg

    def eintrag(self, pfad):
        (e,) = [e for e in self.eintraege() if gleich(e["path"], pfad)]
        return e

    def orca(self, *args):
        assert args[-2:] == ("--environment", "local"), args
        args = args[:-2]
        self.aufrufe.append(args)
        if self.orca_aus is True or self.orca_aus == args[:2]:
            raise sm.ot.OrcaAusfall("antwortet nicht")
        if args == ("worktree", "list"):
            liste = []
            for e in self.eintraege():
                pfad = sm.ot.norm(e["path"])
                if self.spaeter.get(pfad):
                    self.spaeter[pfad] -= 1
                else:
                    liste.append(e)
            return {"worktrees": liste + self.fremde, "truncated": False,
                    "hostScope": {"omittedHostIds": list(self.ausgelassen)}}
        if args[:2] == ("agent", "list"):
            agenten = [{"orcaSessionId": "s1", "state": "working", "worktreeId": "x::%s" % p}
                       for p in self.sitzungen if args[-1] == "path:" + str(p) or gleich(args[-1][5:], p)]
            return {"agents": agenten, "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("worktree", "set", "--worktree") and args[3].startswith("path:"), args
        if self.schluckt:
            return {}
        daten = self.meta.setdefault(sm.ot.norm(args[3][5:]), {})
        rest = list(args[4:])
        while rest:
            schalt = rest.pop(0)
            if schalt == "--no-parent":
                daten["parentWorktreeId"] = None
            elif schalt == "--issue":
                daten["linkedIssue"] = int(rest.pop(0))
            elif schalt == "--display-name":
                daten["displayName"] = rest.pop(0)
            else:
                assert schalt == "--parent-worktree", args
                daten["parentWorktreeId"] = rest.pop(0).removeprefix("id:")
        return {}

    def setzungen(self):
        return [a for a in self.aufrufe if a[:2] == ("worktree", "set")]


def orte(welt, nr):
    """((Code alt, Code neu), (Papier alt, Papier neu))"""
    return ((welt.dach / nr, welt.ort / "ks-bau" / nr),
            (welt.ablage / "kalter-stern" / nr, welt.ort / "kalter-stern" / nr))


def paar(r, nr):
    (code, _), (papier, _) = orte(r.welt, nr)
    for name, ziel in (("code", code), ("papier", papier)):
        git(r.haupt[name], "worktree", "add", "-b", "ticket/%s-x" % nr, str(ziel))
    (code / "Auftrag.md").write_bytes(("# Auftrag\n\n## Papier\nPapier zu Ticket #%s: `%s`, Repo `r`.\n\n## Rest\n"
                                       "bleibt `%s`\n" % (nr, papier, papier)).encode("utf-8"))
    (code / "_runtime").mkdir()
    (code / "_runtime" / "merk.txt").write_text("unversioniert", encoding="utf-8")
    return code, papier


@pytest.fixture
def r(welt, monkeypatch):
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(welt.ort / "claude"))
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    for projekt in ("ks-bau", "kalter-stern"):
        schalter(welt, projekt)
    return Rechner(welt)


def lauf(r, *argv):
    return sm.main(["verschieben", *argv], naht=r)


def text(capsys):
    erfasst = capsys.readouterr()
    return (erfasst.out + erfasst.err).replace("\\", "/")


def stand(welt):
    """Alle Dateien unter <Ort> ohne git-Verwaltung und Schalter: Beleg fuer "nichts verschoben"."""
    erg = []
    for wurzel, unter, namen in os.walk(welt.ort):
        unter[:] = [u for u in unter if u not in (".git", "_betrieb", "claude")]
        erg.append(Path(wurzel).as_posix())
        # -wal/-shm legt SQLite auch beim nur lesenden Oeffnen an.
        erg.extend((Path(wurzel) / n).as_posix() for n in namen
                   if n != ".git" and not n.endswith(("-wal", "-shm")))
    return sorted(erg)


def graph_stand(code, monkeypatch, nach_knoten):
    """Echte Checkpoint-Datei des Graphen im Ticket-Ordner, Stand nach dem Knoten `nach_knoten`."""
    import graph_prototype_w_graph2 as gp

    db = code / "_runtime" / "graph_checkpoints.sqlite"
    with monkeypatch.context() as mp:
        mp.setattr(gp, "REPO_ROOT", code)       # der Graph legt nur im eigenen Ordner ab
        graph = gp.build_graph(str(db))
        try:
            graph.update_state({"configurable": {"thread_id": "ticket-7"}}, {"welle_id": "ticket-7"},
                               as_node=nach_knoten)
        finally:
            graph.checkpointer.conn.close()
    return db


def eltern_prozess(cwd, benutzer=None):
    """Nachgebauter Eltern-Prozess; `cwd=None`: Arbeitsordner nicht lesbar."""
    def lies_cwd():
        if cwd is None:
            raise psutil.AccessDenied(999999)
        return str(cwd)
    name = benutzer or psutil.Process().username()
    return SimpleNamespace(pid=999999, cwd=lies_cwd, username=lambda: name)


def am_ort(r, nr, welcher):
    """Beide Ordner stehen am Ort `welcher` (0 alt, 1 neu), heil und auf ihrem Zweig; der andere ist leer."""
    for name, beide in zip(("code", "papier"), orte(r.welt, nr)):
        ist, weg = beide[welcher], beide[1 - welcher]
        assert ist.is_dir() and not weg.exists(), (name, ist)
        assert gleich(git(ist, "rev-parse", "--show-toplevel"), ist)
        assert git(ist, "rev-parse", "--abbrev-ref", "HEAD") == "ticket/%s-x" % nr
        assert git(ist, "rev-parse", "HEAD") == git(r.haupt[name], "rev-parse", "HEAD")
        assert git(ist, "status", "--porcelain") == ""


def test_paar_zieht_um_und_zurueck(r, welt, monkeypatch, capsys):
    paar(r, "7")
    paar(r, "8")
    (welt.dach / "8" / "offen.txt").write_text("ungesichert", encoding="utf-8")
    assert lauf(r, "--ja-echt") == 0                       # ohne --ticket: 8 bleibt, kein Fehler
    am_ort(r, "7", 1)
    (welt.dach / "8" / "offen.txt").unlink()              # stand beim Lauf noch da
    am_ort(r, "8", 0)
    # Nur ein Nachzug am Ziel ist schon Wirkung: scheitert danach das naechste Ticket, nie Exit 2.
    auftrag = welt.ort / "ks-bau" / "7" / "Auftrag.md"
    neu_papier = welt.ort / "kalter-stern" / "7"
    auftrag.write_bytes(auftrag.read_bytes().replace(str(neu_papier).encode("utf-8"),
                                                     str(welt.ablage / "kalter-stern" / "7").encode("utf-8")))
    echt = sm.nachziehen

    def dann_schmutz(*args):
        ergebnis = echt(*args)
        (welt.dach / "8" / "offen.txt").write_text("ungesichert", encoding="utf-8")
        return ergebnis

    with monkeypatch.context() as mp:
        mp.setattr(sm, "nachziehen", dann_schmutz)
        assert lauf(r, "--ticket", "7", "8", "--ja-echt") == 1
    assert str(neu_papier) in auftrag.read_text(encoding="utf-8")
    (welt.dach / "8" / "offen.txt").unlink()
    assert (welt.ort / "ks-bau" / "7" / "_runtime" / "merk.txt").read_text(encoding="utf-8") == "unversioniert"
    assert [gleich(cwd, r.haupt[n]) for (a, cwd), n in
            zip([g for g in r.gits if g[0][:2] == ("worktree", "move")], ("papier", "code"))] == [True, True]

    zahl, setzungen = len(r.bewegungen()), len(r.setzungen())
    capsys.readouterr()
    assert lauf(r, "--ticket", "7", "--ja-echt") == 0      # schon am Ziel: keine Wirkung
    assert len(r.bewegungen()) == zahl and len(r.setzungen()) == setzungen

    for projekt in ("ks-bau", "kalter-stern"):             # Rueckweg braucht keinen Schalter auf neu
        schalter(welt, projekt, "alt")
    assert lauf(r, "--ticket", "7", "--nach", "alt", "--ja-echt") == 0
    am_ort(r, "7", 0)
    assert (welt.dach / "7" / "_runtime" / "merk.txt").is_file()


def test_verletzte_bedingung_laesst_alles_stehen(r, welt, monkeypatch, capsys):
    code, papier = paar(r, "7")
    neu_code = orte(welt, "7")[0][1]

    def datei(pfad, inhalt="x"):
        ordner(Path(pfad).parent)
        Path(pfad).write_text(inhalt, encoding="utf-8")
        return Path(pfad)

    def quittung(**felder):
        daten = {"run_id": "l1", "welle_id": "ticket-7", "set_id": "ticket-7", "pid": os.getpid(),
                 "started_at": "2000-01-01T00:00:00+00:00"}
        daten.update(felder)
        return datei(code / "_runtime" / "graph_laeufe" / "ticket-7__l1.json", json.dumps(daten))

    def schmutz(wo):
        pfad = datei(wo / "offen.txt")
        return pfad.unlink

    def sitzung(wo):
        r.sitzungen.append(wo)
        return r.sitzungen.clear

    def schalter_alt(projekt):
        schalter(welt, projekt, "alt")
        return lambda: schalter(welt, projekt)

    def gesperrt():
        git(r.haupt["papier"], "worktree", "lock", str(papier))
        return lambda: git(r.haupt["papier"], "worktree", "unlock", str(papier))

    def fehlt():
        papier.rename(welt.ort / "weggelegt")
        return lambda: (welt.ort / "weggelegt").rename(papier)

    def orca_stumm(was):
        r.orca_aus = was
        return lambda: setattr(r, "orca_aus", False)

    def graph(**felder):
        pfad = quittung(**felder)
        return pfad.unlink

    def halt_quittung():
        return quittung(ende={"run_id": "l1", "exit_code": 2, "finished_at": "2000-01-01T00:01:00+00:00"},
                        pid=999999999)

    def offener_halt():
        faden = graph_stand(code, monkeypatch, "plan_node")
        pfad = halt_quittung()

        def zurueck():
            pfad.unlink()
            faden.unlink()
        return zurueck

    def liste(wo, zusatz):
        r.liste_zusatz[sm.ot.norm(wo)] = zusatz
        return r.liste_zusatz.clear

    def eltern(prozess):
        return mit_patch(psutil.Process, "parents", lambda self: [prozess])

    def halter(wo, befund):
        r.halter[sm.ot.norm(wo)] = befund
        return r.halter.clear

    def ziel_steht():
        pfad = datei(neu_code / "fremd.txt")

        def zurueck():
            pfad.unlink()
            neu_code.rmdir()
        return zurueck

    def mit_patch(*patch, cwd=None):
        mp = pytest.MonkeyPatch()
        if patch:
            mp.setattr(*patch)
        if cwd is not None:
            mp.chdir(cwd)
        return mp.undo

    faelle = {
        "schalter code": lambda: schalter_alt("ks-bau"),
        "schalter papier": lambda: schalter_alt("kalter-stern"),
        "gesperrt": gesperrt,
        "ordner fehlt": fehlt,
        "schmutz code": lambda: schmutz(code),
        "schmutz papier": lambda: schmutz(papier),
        "sitzung code": lambda: sitzung(code),
        "sitzung papier": lambda: sitzung(papier),
        "orca stumm": lambda: orca_stumm(True),
        "orca liste stumm": lambda: orca_stumm(("worktree", "list")),
        "graph unsafe": graph,
        "graph unlesbar": lambda: datei(code / "_runtime" / "graph_laeufe" / "ticket-7__l2.json", "{").unlink,
        "graph halt": offener_halt,
        "halter code": lambda: halter(code, ([(1, "bash.exe")], [])),
        "halter papier unmessbar": lambda: halter(papier, ([], ["Restart Manager: aus"])),
        "ziel steht": ziel_steht,
        "anderes laufwerk": lambda: mit_patch(sm, "_laufwerk", lambda p: str(p)),
        "aufrufer steht drin": lambda: mit_patch(cwd=code),
        "skript liegt drin": lambda: mit_patch(sm, "_SKRIPTE", str(papier / "scripts")),
        "prunable": lambda: liste(code, "prunable weg"),
        "nicht in der git-liste": lambda: liste(papier, None),
        "eltern-prozess drin": lambda: eltern(eltern_prozess(code / "_runtime")),
        "eltern-prozess unlesbar": lambda: eltern(eltern_prozess(None)),
    }
    for name, setzen in faelle.items():
        zuruecksetzen = setzen()
        try:
            vorher = stand(welt)
            assert lauf(r, "--ticket", "7", "--ja-echt") == 2, name
            assert r.bewegungen() == [] and r.setzungen() == [], name
            assert stand(welt) == vorher, name
        finally:
            zuruecksetzen()
    # Ein beendeter Graph und ein unlesbarer Prozess eines anderen Benutzers halten nichts auf.
    graph_stand(code, monkeypatch, "abschluss_node")
    halt_quittung()
    monkeypatch.setattr(psutil.Process, "parents",
                        lambda self: [eltern_prozess(None, benutzer="anderer-benutzer")])
    capsys.readouterr()
    assert lauf(r, "--ticket", "7", "--ja-echt") == 0, text(capsys)      # ohne Verletzung zieht es um
    am_ort(r, "7", 1)


@pytest.mark.skipif(os.name != "nt", reason="nur Windows verweigert das Umbenennen bei offener Datei")
def test_gesperrter_ordner_bleibt_ganz_am_alten_ort(r, welt, monkeypatch, capsys):
    import ctypes
    from ctypes import wintypes

    code, papier = paar(r, "7")
    paar(r, "8")
    gesperrt = papier / "_runtime" / "offen.bin"       # `_runtime/` ist in den Mini-Repos ignoriert
    ordner(gesperrt.parent)
    gesperrt.write_bytes(b"x")

    # Steht schon ein Grund fest, entfaellt die Prozess-Messung.
    (code / "schmutz.txt").write_text("x", encoding="utf-8")
    gemessen = []
    r.halter_prozesse = lambda pfad, liste: gemessen.append(pfad) or sm.ot.HalterBefund()
    assert lauf(r, "--ticket", "7") == 2 and gemessen == []
    (code / "schmutz.txt").unlink()

    # Die echte schnelle Messung, mit EINER Prozess-Liste fuer alle Ordner eines Laufs.
    r.halter_prozesse = sm.halter_prozesse
    echt, gelesen = psutil.process_iter, []
    monkeypatch.setattr(psutil, "process_iter", lambda *a, **k: gelesen.append(1) or echt(*a, **k))
    assert lauf(r) == 0 and len(gelesen) == 1

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    griff = kernel.CreateFileW(str(gesperrt), 0x80000000, 0, None, 3, 0, None)     # ohne Freigabe
    assert griff not in (None, wintypes.HANDLE(-1).value)
    try:
        for _, neu in orte(welt, "7"):
            ordner(neu.parent)              # das leere Eltern-Dach legt der Umzug vorher an; es bleibt
        vorher = stand(welt)
        assert lauf(r, "--ticket", "7", "--ja-echt") == 1, text(capsys)
        assert stand(welt) == vorher and r.setzungen() == []
        am_ort(r, "7", 0)
    finally:
        kernel.CloseHandle(griff)
    assert lauf(r, "--ticket", "7", "--ja-echt") == 0, text(capsys)
    am_ort(r, "7", 1)


def test_abbruch_zwischen_papier_und_code_wird_zu_ende_gefuehrt(r, welt, capsys):
    import ticket_sitzung as ts

    code, papier = paar(r, "7")
    paar(r, "8")
    neu_papier = welt.ort / "kalter-stern" / "7"
    r.meta[sm.ot.norm(papier)] = {"displayName": "Papier sieben", "parentWorktreeId": r.eintrag(code)["id"]}
    r.git_bricht = "code"
    assert lauf(r, "--ja-echt") == 1
    ausgabe = text(capsys)
    assert r.eintrag(neu_papier)["displayName"] == "Papier sieben"         # sofort nachgezogen
    assert "verschieben --ticket 7 --nach neu --ja-echt" in ausgabe
    assert "verschieben --ticket 7 --nach alt --ja-echt" in ausgabe
    assert (welt.dach / "7").is_dir() and (welt.ort / "kalter-stern" / "7").is_dir()
    am_ort(r, "8", 0)                                      # nach einem Fehler kein naechstes Ticket
    assert gleich(ts.papier_pfad("7"), welt.ort / "kalter-stern" / "7")     # halb, aber auffindbar

    assert lauf(r, "--ticket", "7", "--ja-echt") == 0
    am_ort(r, "7", 1)
    auftrag = (welt.ort / "ks-bau" / "7" / "Auftrag.md").read_text(encoding="utf-8")
    assert "#7: `%s`" % (welt.ort / "kalter-stern" / "7") in auftrag
    neu_code = r.eintrag(welt.ort / "ks-bau" / "7")["id"]
    assert r.eintrag(neu_papier)["parentWorktreeId"] == neu_code

    # Gelingt der sofortige Nachzug nicht: fertige Befehle, und der erste Fehler bleibt sichtbar.
    neu_acht = welt.ort / "kalter-stern" / "8"
    r.meta[sm.ot.norm(welt.ablage / "kalter-stern" / "8")] = {"displayName": "Papier acht"}
    r.git_bricht, r.orca_aus = "code", ("worktree", "set")
    capsys.readouterr()
    assert lauf(r, "--ticket", "8", "--ja-echt") == 1
    ausgabe = text(capsys)
    assert "orca worktree set --worktree path:%s" % neu_acht.as_posix() in ausgabe
    assert "git worktree move: verweigert" in ausgabe
    r.orca_aus = False
    r.git_bricht = "code"                   # auch eine stumme Orca-Liste nimmt die Befehle nicht weg
    assert lauf(r, "--ticket", "8", "--nach", "alt", "--ja-echt") == 0
    r.meta[sm.ot.norm(welt.ablage / "kalter-stern" / "8")] = {"displayName": "Papier acht"}
    echt = r.git

    def git_dann_stumm(*args, **kw):
        if args[:2] == ("worktree", "move") and r.git_bricht == "code" and gleich(kw["cwd"], r.haupt["code"]):
            r.orca_aus = True
        return echt(*args, **kw)

    r.git = git_dann_stumm
    r.git_bricht = "code"
    capsys.readouterr()
    assert lauf(r, "--ticket", "8", "--ja-echt") == 1
    ausgabe = text(capsys)
    assert "orca worktree set --worktree path:%s" % neu_acht.as_posix() in ausgabe
    assert "git worktree move: verweigert" in ausgabe


def test_vorschau_und_alter_weg_bleiben_unberuehrt(r, welt, capsys):
    paar(r, "7")
    alt_weg = welt.dach / "50"
    git(r.haupt["papier"], "worktree", "add", "-b", "ticket/50-x", str(alt_weg))
    vorher = stand(welt)
    capsys.readouterr()
    assert lauf(r) == 0
    ausgabe = text(capsys)
    for beide in orte(welt, "7"):
        assert beide[1].as_posix() in ausgabe
    assert alt_weg.as_posix() in ausgabe and "auf 50 --weg ks-bau" in ausgabe
    assert 'ruhen --ticket 50 --hans-wort "<Wortlaut>"' in ausgabe and "ende --ticket 50" in ausgabe
    assert stand(welt) == vorher and r.bewegungen() == [] and r.setzungen() == []
    assert not (welt.ort / "claude").exists()

    assert lauf(r, "--ticket", "7", "50", "--ja-echt") == 2          # ein genanntes geht nicht: keines
    assert stand(welt) == vorher and r.bewegungen() == []
    assert lauf(r, "--ja-echt") == 0
    am_ort(r, "7", 1)
    assert alt_weg.is_dir() and gleich(git(alt_weg, "rev-parse", "--show-toplevel"), alt_weg)
    assert len(r.bewegungen()) == 2


def test_orca_und_verlauf_werden_nachgezogen(r, welt, monkeypatch, capsys):
    import ks_claude_verlauf as kv

    pausen = []
    monkeypatch.setattr(sm.time, "sleep", pausen.append)

    code, papier = paar(r, "7")
    kind_code, _ = paar(r, "8")
    neu_code, neu_papier = orte(welt, "7")[0][1], orte(welt, "7")[1][1]
    eltern = r.eintrag(r.haupt["code"])["id"]
    r.meta[sm.ot.norm(code)] = {"linkedIssue": 7, "displayName": "Name sieben", "parentWorktreeId": eltern}
    r.meta[sm.ot.norm(kind_code)] = {"parentWorktreeId": r.eintrag(code)["id"]}
    projekte = welt.ort / "claude"
    for pfad, inhalt in ((code, "c"), (papier, "p"), (neu_papier, "schon da")):
        ordner(projekte / kv.kodiere(str(pfad)))
        (projekte / kv.kodiere(str(pfad)) / "a.jsonl").write_text(inhalt, encoding="utf-8")

    def verlauf(pfad):
        return (projekte / kv.kodiere(str(pfad)) / "a.jsonl").read_text(encoding="utf-8")

    assert lauf(r, "--ticket", "7", "--ja-echt") == 0
    neu = r.eintrag(neu_code)
    assert (neu["linkedIssue"], neu["displayName"], neu["parentWorktreeId"]) == (7, "Name sieben", eltern)
    assert r.eintrag(kind_code)["parentWorktreeId"] == neu["id"]
    assert verlauf(neu_code) == "c" and verlauf(code) == "c" and verlauf(neu_papier) == "schon da"
    auftrag = (neu_code / "Auftrag.md").read_text(encoding="utf-8")
    assert "#7: `%s`" % neu_papier in auftrag and "bleibt `%s`" % papier in auftrag

    r.schluckt = True                                      # Nachzug scheitert: verschoben, Exit 1, Handgriff
    capsys.readouterr()
    assert lauf(r, "--ticket", "8", "--ja-echt") == 1
    am_ort(r, "8", 1)
    neu_acht = orte(welt, "8")[0][1]
    assert "orca worktree set --worktree" in text(capsys)
    r.schluckt = False
    assert lauf(r, "--ticket", "8", "--ja-echt") == 0
    assert r.eintrag(neu_acht)["linkedIssue"] == 8
    zahl = len(r.setzungen())
    assert lauf(r, "--ticket", "7", "8", "--ja-echt") == 0
    assert len(r.setzungen()) == zahl and pausen == []

    # Wen Orca am alten Ort nicht fuehrte, verlangt am neuen niemand.
    neun = [paar(r, "9"), orte(welt, "9")]
    r.unsichtbar.update(sm.ot.norm(p) for beide in neun[1] for p in beide)
    assert lauf(r, "--ticket", "9", "--ja-echt") == 0
    assert pausen == []

    # Fehlt der neue Eintrag trotz dreimaligem Lesen: Handgriff, naechstes Ticket, am Ende Exit 1.
    zehn, _ = paar(r, "10")
    paar(r, "11")
    r.meta[sm.ot.norm(zehn)] = {"displayName": "Name zehn"}
    r.unsichtbar.add(sm.ot.norm(orte(welt, "10")[0][1]))
    capsys.readouterr()
    assert lauf(r, "--ticket", "10", "11", "--ja-echt") == 1
    am_ort(r, "10", 1)
    am_ort(r, "11", 1)
    assert pausen == [2, 2]
    ausgabe = text(capsys)
    assert "orca worktree list --json" in ausgabe
    assert "orca worktree set --worktree path:%s" % orte(welt, "10")[0][1].as_posix() in ausgabe

    # Gekoppelte andere Rechner, Orca zeigt den neuen Ordner verspaetet, dort derselbe Pfad: kein Abbruch.
    zwoelf, _ = paar(r, "12")
    neu_zwoelf = orte(welt, "12")[0][1]
    r.meta[sm.ot.norm(zwoelf)] = {"displayName": "Name zwoelf"}
    r.ausgelassen = ["ssh:anderer"]
    r.spaeter[sm.ot.norm(neu_zwoelf)] = 1
    r.fremde = [{"id": "fremd::x", "path": str(neu_zwoelf), "hostId": "ssh:anderer"}]
    del pausen[:]
    assert lauf(r, "--ticket", "12", "--ja-echt") == 0, text(capsys)
    assert pausen == [2]
    r.fremde = []
    assert r.eintrag(neu_zwoelf)["displayName"] == "Name zwoelf"

    # Scheitert schon das Lesen nach dem Verschieben: fertige Befehle aus den alten Eintraegen.
    dreizehn, _ = paar(r, "13")
    r.meta[sm.ot.norm(dreizehn)] = {"displayName": "Name dreizehn"}
    echt = r.git

    def dann_stumm(*args, **kw):
        if args[:2] == ("worktree", "move") and gleich(kw["cwd"], r.haupt["code"]):
            r.orca_aus = ("worktree", "list")
        return echt(*args, **kw)

    r.git = dann_stumm
    capsys.readouterr()
    assert lauf(r, "--ticket", "13", "--ja-echt") == 1
    assert "orca worktree set --worktree path:%s" % orte(welt, "13")[0][1].as_posix() in text(capsys)
    r.git, r.orca_aus = echt, False

    def befehlszeile(ausgabe, pfad):
        (zeile,) = [z for z in ausgabe.splitlines() if "orca worktree set --worktree path:%s " % pfad.as_posix() in z]
        assert zeile.endswith("--environment local"), zeile        # wie die ausgefuehrten Aufrufe
        return zeile

    # Orca antwortet, fuehrt den verschobenen Ordner aber noch nicht: Ersatz-Befehl auch nach dem Abbruch;
    # der Anzeigename bleibt einfuegbar und wird von der Einfuege-Shell PowerShell nicht ausgewertet.
    paar(r, "14")
    papier_14 = orte(welt, "14")[1]
    name = "Gr\u00fcn $(Write-Output MARKER) & 'vier' \u2019zehn\u2018 \u201a\u201b `n; x"
    r.meta[sm.ot.norm(papier_14[0])] = {"displayName": name}
    r.unsichtbar.add(sm.ot.norm(papier_14[1]))
    r.git_bricht = "code"
    capsys.readouterr()
    assert lauf(r, "--ticket", "14", "--ja-echt") == 1
    zeile = befehlszeile(text(capsys), papier_14[1])
    wort = ("'Gr\u00fcn $(Write-Output MARKER) & ''vier'' \u2019\u2019zehn\u2018\u2018 \u201a\u201a\u201b\u201b `n; x'")
    assert "--display-name %s " % wort in zeile, zeile
    gelesen = powershell_liest_namen(zeile.partition("Handgriff: ")[2])   # wie eingefuegt
    assert gelesen in (None, name)                          # None: kein PowerShell auf diesem Rechner
    for unpassend in ('a "b"', "a\nb", "a\rb"):             # nicht sicher einfuegbar: Schalter faellt weg
        zeile = sm.orca_zeile(sm.set_aufruf("C:/x", ["--issue", "14", "--display-name", unpassend]))
        befehl, _, hinweis = zeile.partition("  # ")
        assert befehl == "orca worktree set --worktree path:C:/x --issue 14 --json --environment local" and hinweis
        assert "\n" not in zeile and "\r" not in zeile
    roh = io.BytesIO()                                     # Konsole ohne Umlaut: kein Absturz
    with io.TextIOWrapper(roh, encoding="ascii") as konsole:
        sm.sag("Gr\u00fcn", konsole)
        konsole.flush()
        assert roh.getvalue().startswith(b"Gr")

    # Eltern ist der andere Ordner desselben Tickets: dessen neue Id, und unbekannt gar keine.
    for nr, bekannt in (("15", True), ("16", False)):
        paar(r, nr)
        (code_alt, code_neu), (papier_alt, papier_neu) = orte(welt, nr)
        r.meta[sm.ot.norm(code_alt)] = {"parentWorktreeId": r.eintrag(papier_alt)["id"]}
        r.unsichtbar.add(sm.ot.norm(code_neu))
        if not bekannt:
            r.unsichtbar.add(sm.ot.norm(papier_neu))
        capsys.readouterr()
        assert lauf(r, "--ticket", nr, "--ja-echt") == 1
        zeile = befehlszeile(text(capsys), code_neu)
        if bekannt:
            assert "--parent-worktree id:papier::%s " % papier_neu.as_posix() in zeile
        else:
            assert "--parent-worktree" not in zeile
