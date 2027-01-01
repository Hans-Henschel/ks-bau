"""Ruhende Ticket-Ordner verschieben und zurueck (`ks_struktur_migration.py verschieben`).

Testgrenze: faengt halb verschobene Tickets, Eingriff unter laufender Arbeit und Wirkung ohne Freigabe;
faengt nicht das Verhalten der echten Orca-App und andere Rechner. Echtes git an Mini-Repos in tmp_path
mit gesetztem KS_SYSTEM_ORT; Orca und Halter-Messung sind nachgebaut.
"""
import json
import os
from pathlib import Path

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
        self._naht = sm.ot.Naht()

    # --- git ---
    def git(self, *args, cwd=None, **kw):
        self.gits.append((args, str(cwd)))
        if args[:2] == ("worktree", "move") and self.git_bricht and gleich(cwd, self.haupt[self.git_bricht]):
            self.git_bricht = None
            raise sm.ot.Abbruch("git worktree move: verweigert")
        return self._naht.git(*args, cwd=cwd, zeit=60, **kw)    # 60 s: Haenger wird rot (H6)

    def bewegungen(self):
        return [a for a, _ in self.gits if a[:2] == ("worktree", "move")]

    # --- Halter ---
    def halter_messen(self, pfad):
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
            return {"worktrees": self.eintraege(), "truncated": False, "hostScope": {"omittedHostIds": []}}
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
        erg.extend((Path(wurzel) / n).as_posix() for n in namen if n != ".git")
    return sorted(erg)


def am_ort(r, nr, welcher):
    """Beide Ordner stehen am Ort `welcher` (0 alt, 1 neu), heil und auf ihrem Zweig; der andere ist leer."""
    for name, beide in zip(("code", "papier"), orte(r.welt, nr)):
        ist, weg = beide[welcher], beide[1 - welcher]
        assert ist.is_dir() and not weg.exists(), (name, ist)
        assert gleich(git(ist, "rev-parse", "--show-toplevel"), ist)
        assert git(ist, "rev-parse", "--abbrev-ref", "HEAD") == "ticket/%s-x" % nr
        assert git(ist, "rev-parse", "HEAD") == git(r.haupt[name], "rev-parse", "HEAD")
        assert git(ist, "status", "--porcelain") == ""


def test_paar_zieht_um_und_zurueck(r, welt, capsys):
    paar(r, "7")
    paar(r, "8")
    (welt.dach / "8" / "offen.txt").write_text("ungesichert", encoding="utf-8")
    assert lauf(r, "--ja-echt") == 0                       # ohne --ticket: 8 bleibt, kein Fehler
    am_ort(r, "7", 1)
    (welt.dach / "8" / "offen.txt").unlink()              # stand beim Lauf noch da
    am_ort(r, "8", 0)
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
    import graph_starter as gs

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

    def offener_halt():
        class Faden:
            @staticmethod
            def faden_steuere_stand(db, welle):
                return {"fehler": None, "next": ["go"]}
        mp = pytest.MonkeyPatch()
        mp.setattr(gs, "_gp", lambda: Faden)
        faden = datei(code / "_runtime" / "graph_checkpoints.sqlite")
        pfad = quittung(ende={"run_id": "l1", "exit_code": 2, "finished_at": "2000-01-01T00:01:00+00:00"},
                        pid=999999999)

        def zurueck():
            mp.undo()
            pfad.unlink()
            faden.unlink()
        return zurueck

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
    capsys.readouterr()
    assert lauf(r, "--ticket", "7", "--ja-echt") == 0, text(capsys)      # ohne Verletzung zieht es um
    am_ort(r, "7", 1)


def test_abbruch_zwischen_papier_und_code_wird_zu_ende_gefuehrt(r, welt, capsys):
    import ticket_sitzung as ts

    paar(r, "7")
    paar(r, "8")
    r.git_bricht = "code"
    assert lauf(r, "--ja-echt") == 1
    ausgabe = text(capsys)
    assert "verschieben --ticket 7 --nach neu --ja-echt" in ausgabe
    assert "verschieben --ticket 7 --nach alt --ja-echt" in ausgabe
    assert (welt.dach / "7").is_dir() and (welt.ort / "kalter-stern" / "7").is_dir()
    am_ort(r, "8", 0)                                      # nach einem Fehler kein naechstes Ticket
    assert gleich(ts.papier_pfad("7"), welt.ort / "kalter-stern" / "7")     # halb, aber auffindbar

    assert lauf(r, "--ticket", "7", "--ja-echt") == 0
    am_ort(r, "7", 1)
    auftrag = (welt.ort / "ks-bau" / "7" / "Auftrag.md").read_text(encoding="utf-8")
    assert "#7: `%s`" % (welt.ort / "kalter-stern" / "7") in auftrag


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
    assert stand(welt) == vorher and r.bewegungen() == [] and r.setzungen() == []
    assert not (welt.ort / "claude").exists()

    assert lauf(r, "--ticket", "7", "50", "--ja-echt") == 2          # ein genanntes geht nicht: keines
    assert stand(welt) == vorher and r.bewegungen() == []
    assert lauf(r, "--ja-echt") == 0
    am_ort(r, "7", 1)
    assert alt_weg.is_dir() and gleich(git(alt_weg, "rev-parse", "--show-toplevel"), alt_weg)
    assert len(r.bewegungen()) == 2


def test_orca_und_verlauf_werden_nachgezogen(r, welt, capsys):
    import ks_claude_verlauf as kv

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
    assert len(r.setzungen()) == zahl
