"""B3: Unterbefehl `wegwerf` (Räum-Ort O1); alle externen Effekte durch eine Fake-Naht mit mehreren Tickets ersetzt."""

# Rückverfolgung: test_b3_beispiel1_o1_raeumt_ohne_wort_und_kommentiert | Beispiel 1 (O1-Teil) | „sind Ordner, Zweig und Orca-Eintrag weg … ohne dass jemand ja sagt“
# Rückverfolgung: test_b3_beispiel2_unsauber_bleibt_und_wird_vorschlag | Beispiel 2 | „bleibt der Ordner unberührt und steht mit Grund und Dateiliste im Sammel-Kommentar“
# Rückverfolgung: test_b3_beispiel2_zweiter_lauf_wiederholt_nicht | Beispiel 2 | „ein zweiter Lauf wiederholt denselben Vorschlag nicht“
# Rückverfolgung: test_b3_dedup_kennung_aus_fremdem_kommentar | Beispiel 2 / Neu 2 Nr. 6 | „eine Kennung, die schon in einem Kommentar-Text steht, wird nicht erneut vorgeschlagen“
# Rückverfolgung: test_b3_beispiel4_wieder_offen_nicht_kandidat | Beispiel 4 | „Gegeben ein Ticket wurde wieder geöffnet“
# Rückverfolgung: test_b3_beispiel4_sitzung_arbeitet_nie_geraeumt | Beispiel 4 | „er erscheint höchstens als „arbeitet“ im Vorschlag, nie als geräumt“
# Rückverfolgung: test_b3_beispiel5_lose_reste_gezaehlt_nichts_geloescht | Beispiel 5 | „nichts davon ist gelöscht; x.log und y werden gezählt (Zusatzzahl 2)“
# Rückverfolgung: test_b3_beispiel7_sammel_vorschau_wegwerf_trockenlauf_dann_raeumen | Beispiel 7 | „räumt keinen … wegwerf ohne --ausfuehren räumt keinen (Trockenlauf)“
# Rückverfolgung: test_b3_beispiel9_unbekannte_ignorierte_datei_bleibt | Beispiel 9 | „bleibt der Ordner samt Datei stehen … nichts wird gelöscht“
# Rückverfolgung: test_b3_beispiel9_ende_ticket_gleiches_ergebnis | Beispiel 9 | „ende --ticket <nr> ohne Wort an demselben Ordner, dann dasselbe Ergebnis“
# Rückverfolgung: test_b3_gate_false_loescht_nichts_kern_wartet | Neu 2 Nr. 4 / Auftrag | „mit Gate False wegwerf --ausfuehren nichts löscht (Ergebnis kern-wartet)“
# Rückverfolgung: test_b3_vorfilter_limit_laut_abbruch | Neu 2 Nr. 2 | „Liefert er ≥ 5000 Treffer → laut Abbruch (Exit 1), kein stilles Abschneiden“
# Rückverfolgung: test_b3_vorfilter_gh_fehler_exit_1 | Neu 2 Nr. 7 | „Exit 1 bei Lauf-Fehler (… Vorfilter am Limit oder gh-Fehler …)“
# Rückverfolgung: test_b3_genau_ein_issue_list_aufruf | Neu 2 Nr. 2 | „genau ein Aufruf `gh issue list --state closed --limit 5000 --json number`“
# Rückverfolgung: test_b3_hoechstens_ein_kommentar_je_lauf | Neu 2 Nr. 6 | „höchstens einer je Lauf“
# Rückverfolgung: test_b3_kein_kommentar_ohne_inhalt | Neu 2 Nr. 6 | „keiner ohne Inhalt“
# Rückverfolgung: test_b3_trockenlauf_kommentar_nur_als_entwurf | Neu 2 Nr. 6 | „im Trockenlauf steht der Text als `kommentar_entwurf` in der Ausgabe“
# Rückverfolgung: test_b3_kommentar_lesen_unmoeglich_warnung_lauf_weiter | Neu 2 Nr. 6 | „Ist das Lesen der Kommentare nicht möglich → kein Kommentar, Warnung, Lauf geht weiter“
# Rückverfolgung: test_b3_json_ausgabe_schluessel | Neu 2 Nr. 7 | „ein JSON-Objekt auf stdout: {"routine": "orte-raeumen", …}“
# Rückverfolgung: test_b3_eigener_ordner_uebersprungen | Neu 2 Nr. 3 | „eigener Ordner (cwd) übersprungen“
# Rückverfolgung: test_b3_lebenszeichen_auf_stderr | Neu 2 Nr. 3 | „Lebenszeichen je Ordner auf stderr wie im Vorbild, keine Stoppuhr“
# Rückverfolgung: test_b3_nicht_raeumbar_erreicht_beenden_nie | Neu 2 Nr. 4 | „Jeder andere Kandidat (Urteil ≠ raeumbar) wird **nie** an `beenden()` gegeben“
# Rückverfolgung: test_b3_grund_kennungen_repo_wurzel_und_werkstueck | Neu 2 Nr. 4 | „Grund-Kennungen (fest, ASCII): … `repo-wurzel`, `werkstueck`“
# Rückverfolgung: test_b3_stellung_zaehlen_verhaelt_sich_wie_trockenlauf | Neu 2 Nr. 1 | „bei `zaehlen` verhält sich `--ausfuehren` wie Trockenlauf (laut vermerkt)“
# Rückverfolgung: test_b3_ungueltige_liste_exit_1_nichts_geraeumt | Neu 1 / Neu 2 Nr. 1 | „es wird **nichts** geräumt, Meldung laut (stderr bzw. `warnungen`), Exit 1“
# Rückverfolgung: test_b3_orca_liste_unvollstaendig_bricht_lauf_ab | Neu 2 Nr. 8 | „außer bei „Orca-Liste unvollstaendig“ (dann Abbruch des ganzen Laufs, Exit 1“
# Rückverfolgung: test_b3_abbruch_im_kandidat_wird_sonstig_lauf_geht_weiter | Neu 2 Nr. 8 | „Kandidat wird Vorschlag mit Grund `sonstig` und Text; der Lauf geht weiter“
# Rückverfolgung: test_b3_konstanten | Neu 2 Nr. 2 / Nr. 6 | „Konstante mit Kommentar Wert · Quelle · Konsequenz“ / „Sammel-Kommentar an Ticket #4125 (Konstante)“

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
import test_orca_ticket as alt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nutzt Fake aus tests/test_orca_ticket.py (Fake-Naht), deren Modul Kindprozesse startet; "
                         "diese Datei selbst startet keine. Die Fixture auszulagern hiesse die fremde Testdatei umbauen.",
    zustaendig="ticket-4362 / SYS-ENTRUEMPELN-01-B3",
)

# Festgelegte Namen (Bauer übernimmt): ot.raeum_liste_lesen(pfad=None), ot.RAEUM_LISTE_PFAD, (WEGWERF_WURZEL entfiel in RV-3),
# ot.WEGWERF_KOMMENTAR_TICKET ("4125"), ot.WEGWERF_VORFILTER_LIMIT (5000). `wegwerf` ruft `beenden` und `pruefen`
# über die Modul-Globals von orca_ticket (die Tests ersetzen `ot.beenden` zum Mitschreiben).

SAUBER = "Auftrag.md"          # bekannte ignorierte Datei (WEG_WEGWERF_DATEIEN)
EIN_JSON_SCHLUESSEL = {"routine", "ausfuehren", "eintrag", "geraeumt", "uebersprungen", "melden", "warnungen",
                       "zusatzzahl", "kandidaten", "kommentar_entwurf"}
SAMMEL = ("gh", "issue", "comment", "4125", "--body-file")


class Welt(alt.Fake):
    """Mehrere Ticket-Ordner unter einer tmp-Wurzel; je Ticket eigener Stand."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.target.rmdir()
        self.wurzel = tmp_path / "wurzel"
        self.wurzel.mkdir()
        self.haupt = tmp_path / "haupt"
        self.haupt.mkdir()
        self.t = {}
        self.geschlossen_extra = []
        self.vorfilter_anzahl = None
        self.vorfilter_fehler = False
        self.kommentare = []                 # Texte der Kommentare an #4125
        self.kommentar_lesen_fehler = False
        self.orca_truncated = False

    def ticket(self, nr, *, state="CLOSED", status="", ignored=(SAUBER,), ancestor=0, rm_fehler=False):
        pfad = self.wurzel / str(nr)
        pfad.mkdir()
        for rel in ignored:
            (pfad / rel).parent.mkdir(parents=True, exist_ok=True)
            (pfad / rel).write_bytes(b"x")
        self.t[str(nr)] = SimpleNamespace(nr=str(nr), pfad=pfad, zweig=f"ticket/{nr}-t", state=state, status=status,
                                          ignored=list(ignored), ancestor=ancestor, entry=True, branch=True,
                                          rm_fehler=rm_fehler)
        return pfad

    def _von(self, cwd):
        for t in self.t.values():
            if ot.norm(t.pfad) == ot.norm(cwd):
                return t
        raise AssertionError(("kein Ticket-Ordner", str(cwd)))

    def rm_calls(self):
        return [e for e in self.effects if e[:3] == ("orca", "worktree", "rm")]

    def sammel_kommentare(self):
        return [e for e in self.effects if e[:5] == SAMMEL]

    # --- Naht ---
    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        self.calls.append(("git", *args))
        out, code = "", 0
        if args[:2] == ("worktree", "list"):
            out = f"worktree {self.haupt}\0HEAD t\0branch refs/heads/main\0\0"
            out += "".join(f"worktree {t.pfad}\0HEAD t\0branch refs/heads/{t.zweig}\0\0" for t in self.t.values())
        elif args[0] == "rev-parse":
            out = str(self.caller.parent / "bau" / ".git")
        elif args[:2] == ("fetch", "origin") or args[0] == "log":
            pass  # W17-1 wie main: Abnahme-Historie ist lesbar, keine sichtbare Landung.
        elif args[0] == "merge-base":
            code = next(t.ancestor for t in self.t.values() if t.zweig == args[2])
        elif args[0] == "status":
            out = self._von(cwd).status
        elif args[0] == "ls-files":
            out = "\0".join(self._von(cwd).ignored) + "\0"
        elif args[:2] == ("branch", "--list"):
            out = args[2] if any(t.zweig == args[2] and t.branch for t in self.t.values()) else ""
        elif args[:2] == ("branch", "-D"):
            self.effects.append(("git", *args))
            next(t for t in self.t.values() if t.zweig == args[2]).branch = False
        else:
            raise AssertionError(args)
        if code not in erlaubt:
            raise ot.Abbruch(f"git: Exit {code}")
        return SimpleNamespace(stdout=out, returncode=code)

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        self.calls.append(("gh", *args))
        if args[:2] == ("issue", "list"):
            if self.vorfilter_fehler:
                raise ot.Abbruch("gh kaputt")
            if self.vorfilter_anzahl is not None:
                return json.dumps([{"number": i} for i in range(1, self.vorfilter_anzahl + 1)])
            nummern = [int(t.nr) for t in self.t.values() if t.state == "CLOSED"] + list(self.geschlossen_extra)
            return json.dumps([{"number": n} for n in nummern])
        if args[:2] == ("issue", "view") and args[2] == "4125":
            if self.kommentar_lesen_fehler:
                raise ot.Abbruch("Kommentare nicht lesbar")
            return json.dumps({"comments": [{"body": k} for k in self.kommentare]})
        if args[:2] == ("issue", "view") and "comments" in args:
            # #5826: auch Tickets ohne Kommentare liefern das echte gh-Objekt.
            return json.dumps({"comments": []})
        if args[:2] == ("issue", "view") and "comments" not in args:
            return json.dumps({"state": self.t[args[2]].state})
        if args[:2] == ("pr", "list"):
            return "[]"
        if args[:2] == ("issue", "comment"):
            self.effects.append(("gh", *args))
            if args[2] == "4125":
                assert args[3] == "--body-file"
                self.kommentare.append(Path(args[4]).read_text(encoding="utf-8"))
            return ""
        self.effects.append(("gh", *args))
        return ""

    def orca(self, *args):
        self.calls.append(("orca", *args))
        if args[:2] == ("worktree", "list"):
            eintraege = [{"id": "repo-id::" + str(t.pfad), "path": str(t.pfad), "branch": "refs/heads/" + t.zweig,
                          "repoId": "repo-id", "childWorktreeIds": [], "parentWorktreeId": None}
                         for t in self.t.values() if t.entry]
            return {"worktrees": eintraege, "truncated": self.orca_truncated,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": list(self.repos)}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("worktree", "rm", "--worktree") and args[4] == "--delete-branch", args
        self.effects.append(("orca", *args))
        t = next(t for t in self.t.values() if "id:repo-id::" + str(t.pfad) == args[3])
        if t.rm_fehler:
            raise ot.Abbruch("Ordner belegt")
        shutil.rmtree(t.pfad)            # nur selbst angelegte Ordner unter tmp_path
        t.entry = t.branch = False
        return {}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Welt(tmp_path, monkeypatch)
    _liste(monkeypatch, w, tmp_path)
    _gate(monkeypatch, True)
    return w


def _gate(monkeypatch, wert):
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: wert, raising=False)


def _liste(monkeypatch, w, tmp_path, stellung="raeumen"):
    """Räum-Liste mit O1 auf der tmp-Wurzel; gelesen über die echte Lese-Funktion (tmp-Datei)."""
    echt = getattr(ot, "raeum_liste_lesen", None)    # fehlt auf dem alten Stand: Tests bleiben ladbar, Wirkung rot
    p = tmp_path / "raeum_orte_test.json"
    o1 = {"id": "O1", "laufwerk": "D:", "wurzel": str(w.wurzel), "einheit": "worktree",
          "mechanik": "orca-worktree-rm", "alter_tage": None, "schutz": ["S1"], "nie": ["_gesichert"],
          "quelle": "Wert · Quelle · Konsequenz", "stellung": stellung,
          "go": "https://x/1" if stellung == "raeumen" else None}
    p.write_text(json.dumps({"version": 1, "orte": [o1]}), encoding="utf-8")
    w._echt_lesen = echt                             # echte Lese-Funktion vor dem Ersetzen merken
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda *a, **k: echt(p), raising=False)


# #5826 E1 R2, notwendigkeit muss: Hinweis auf stdout zerstoert den JSON-Vertrag.
# Abhaengigkeiten: wegwerf -> beenden -> praxis_raeum_vorpruefung; neue: leer.
@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR"])
@pytest.mark.parametrize("ausfall", [False, True])
def test_e1_r2_wegwerf_hinweis_im_detail(welt, monkeypatch, capsys, status, ausfall):
    pfad = welt.ticket(2118)
    gh, git = welt.gh, welt.git
    kommentare = [
        {"body": "<!-- ks-praxis-ausfall #2118 " + "d" * 32 + " -->", "createdAt": "2026-12-28T00:00:00Z"},
        {"body": f"PRAXIS-LAUF {status} commit=" + "a" * 40 + " datum=2026-12-28 art=code",
         "createdAt": "2026-12-28T12:00:00Z"},
    ]

    def praxis_gh(*args):
        # R3: die zentrale Projekt-Seite liest auch im Alt-Weg die Labels.
        # Fake liefert das echte leere Labels-Schema, keinen state-Platzhalter;
        # Erwartungen an Raeumen/Ausfall bleiben unveraendert.
        if args[:2] == ("issue", "view") and args[2] == "2118" and "labels" in args:
            return json.dumps({"labels": []})
        if args[:2] == ("issue", "view") and args[2] == "2118" and "comments" in args:
            return json.dumps({"comments": kommentare})
        if ausfall and args[:2] == ("pr", "list"):
            raise ot.Abbruch("Antraege ausgefallen")
        return gh(*args)

    def praxis_git(*args, **kw):
        if args[:2] == ("branch", "--list") and args[2] == "ticket/2118-*":
            return SimpleNamespace(stdout="ticket/2118-t", returncode=0)
        if args[:2] == ("ls-remote", "--heads"):
            return SimpleNamespace(stdout="", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] == "a" * 40:
            return SimpleNamespace(stdout="", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "gh", praxis_gh)
    monkeypatch.setattr(welt, "git", praxis_git)
    assert lauf(welt, "--json", "--ausfuehren") == 0
    ausgabe = capsys.readouterr()
    teil = json.loads(ausgabe.out)  # echter CLI-Vertrag, kein Abtrennen von Hinweiszeilen
    eintrag = (teil["uebersprungen"] if ausfall else teil["geraeumt"])[0]
    assert "Hinweis:" in eintrag["detail"]
    assert "Hinweis:" in teil["kommentar_entwurf"]
    assert "Hinweis:" in welt.kommentare[-1]
    assert pfad.exists() is ausfall


# #5826 E1 R10, notwendigkeit muss: Rueckweg uebernimmt Marken-Hinweis mit
# Zeilenumbruch; der einzeilige Leser verliert damit den Hinweis im Rueckweg.
# Betroffen: _wegwerf.vorschlag -> Sammel-Kommentar -> vorhandene Dedup-Lesung.
# Neue Abhaengigkeiten: leer. Wurzel-Fix an der Kommentar-Serialisierung.
def test_e1_r10_wegwerf_rueckweg_mit_markenhinweis_einzeilig(welt, monkeypatch, capsys):
    pfad = welt.ticket(2118)
    gh, git = welt.gh, welt.git

    def praxis_gh(*args):
        if args[:2] == ("issue", "view") and args[2] == "2118":
            if "labels" in args:
                return json.dumps({"labels": []})
            if "comments" in args:
                return json.dumps({"comments": [
                    {"body": "<!-- ks-praxis-ausfall #2118 " + "d" * 32 + " -->",
                     "createdAt": "2026-12-28T00:00:00Z"},
                    {"body": "PRAXIS-LAUF ROT commit=" + "a" * 40 + " datum=2026-12-28 art=code",
                     "createdAt": "2026-12-28T12:00:00Z"},
                ]})
        if args[:2] == ("pr", "list"):
            raise ot.Abbruch("Antraege ausgefallen")
        return gh(*args)

    def praxis_git(*args, **kw):
        if args[:2] == ("branch", "--list") and args[2] == "ticket/2118-*":
            return SimpleNamespace(stdout="ticket/2118-t", returncode=0)
        if args[:2] == ("ls-remote", "--heads"):
            return SimpleNamespace(stdout="", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] == "a" * 40:
            return SimpleNamespace(stdout="", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "gh", praxis_gh)
    monkeypatch.setattr(welt, "git", praxis_git)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and pfad.is_dir() and welt.rm_calls() == []
    detail = teil["uebersprungen"][0]["detail"]
    assert "Räumen ausgesetzt: " in detail and "\nHinweis:" in detail
    text = welt.kommentare[-1]
    assert text == teil["kommentar_entwurf"]
    assert len(text.splitlines()) == 1
    # Derselbe einzeilige Leser wie test_zweiter_lauf_raeumt_nach_ausfall_nicht.
    rueckweg = text.splitlines()[0].split("Rueckweg: ", 1)[1]
    assert rueckweg == " / ".join(detail.split("Räumen ausgesetzt: ", 1)[1].splitlines())
    assert "Hinweis:" in rueckweg and "Praxis" in rueckweg
    # Der echte vorhandene Kommentar-Leser erkennt die Kennung im zweiten Lauf.
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and teil["kommentar_entwurf"] is None
    assert len(welt.sammel_kommentare()) == 1 and pfad.is_dir() and welt.rm_calls() == []


# #5826 E1 R11, notwendigkeit muss: geraeumtes Ticket zerreisst bei einem
# Marken-Hinweis die KS-RAEUMEN-Zeile und trennt den Rueckweg ab (Verify RED).
# Naechster: test_e1_r2_wegwerf_hinweis_im_detail prueft Inhalt, nicht Zeilenform;
# test_e1_r10_wegwerf_rueckweg_mit_markenhinweis_einzeilig prueft nur Uebersprungene.
# Faengt: Mehrzeilen-Kommentar trotz erfolgreichem Raeumen; nicht: echte gh-Antworten.
@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR"])
def test_e1_r11_wegwerf_geraeumt_mit_markenhinweis_einzeilig(welt, monkeypatch, capsys, status):
    pfad = welt.ticket(2118)
    gh, git = welt.gh, welt.git

    def praxis_gh(*args):
        if args[:2] == ("issue", "view") and args[2] == "2118":
            if "labels" in args:
                return json.dumps({"labels": []})
            if "comments" in args:
                return json.dumps({"comments": [
                    {"body": "<!-- ks-praxis-ausfall #2118 " + "d" * 32 + " -->",
                     "createdAt": "2026-12-28T00:00:00Z"},
                    {"body": f"PRAXIS-LAUF {status} commit=" + "a" * 40 + " datum=2026-12-28 art=code",
                     "createdAt": "2026-12-28T12:00:00Z"},
                ]})
        return gh(*args)

    def praxis_git(*args, **kw):
        if args[:2] == ("branch", "--list") and args[2] == "ticket/2118-*":
            return SimpleNamespace(stdout="ticket/2118-t", returncode=0)
        if args[:2] == ("ls-remote", "--heads"):
            return SimpleNamespace(stdout="", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] == "a" * 40:
            return SimpleNamespace(stdout="", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "gh", praxis_gh)
    monkeypatch.setattr(welt, "git", praxis_git)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and not pfad.exists() and len(welt.rm_calls()) == 1
    detail = teil["geraeumt"][0]["detail"]
    assert "\nHinweis:" in detail  # JSON behaelt das mehrzeilige Original.
    text = teil["kommentar_entwurf"]
    assert text == welt.kommentare[-1]
    assert len(text.splitlines()) == 1
    assert text.startswith("KS-RAEUMEN 2118 geraeumt | ")
    assert " / ".join(detail.splitlines()) in text
    assert text.endswith(" | Rueckweg: Ticket-Zweig aus origin/main")


def lauf(w, *args):
    return ot.main(["wegwerf", *args], naht=w)


def lauf_json(w, capsys, *args):
    rc = lauf(w, "--json", *args)
    ausgabe = capsys.readouterr()
    return rc, json.loads(ausgabe.out), ausgabe.err


def eintraege(teil, liste):
    return {str(e["nr"]): e for e in teil[liste]}


def _beenden_mitschreiben(monkeypatch):
    echt = ot.beenden
    aufrufe = []

    def spion(naht, b, wort, **kw):
        aufrufe.append((b.ziel.nr, b.urteil, wort, kw))
        return echt(naht, b, wort, **kw)
    monkeypatch.setattr(ot, "beenden", spion)
    return aufrufe


# --- Beispiel 1 ------------------------------------------------------------------------------------------


def test_b3_beispiel1_o1_raeumt_ohne_wort_und_kommentiert(welt, capsys):
    # Fehler: wegwerf --ausfuehren räumt einen sauberen geschlossenen Ordner nicht, schließt/fragt oder
    # schreibt keinen Sammel-Kommentar mit der Ticket-Nummer.
    p = welt.ticket(101)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and not p.exists()
    assert len(welt.rm_calls()) == 1
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)
    assert "101" in eintraege(teil, "geraeumt") and not teil["uebersprungen"]
    kommentare = welt.sammel_kommentare()
    assert len(kommentare) == 1 and "101" in welt.kommentare[0]


# --- Beispiel 2 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("fall,grund,sichtbar", [
    ("ungesichert", "ungesichert", "x.py"),
    ("unbekannt", "unbekannt", "bild.png"),
    ("ungelandet", "ungelandet", None),
])
def test_b3_beispiel2_unsauber_bleibt_und_wird_vorschlag(welt, capsys, fall, grund, sichtbar):
    # Fehler: ein unsauberer/ungelandeter Ordner wird angefasst, oder der Vorschlag fehlt im Kommentar.
    kw = {"ungesichert": {"status": " M x.py\n"}, "unbekannt": {"ignored": (SAUBER, "bild.png")},
          "ungelandet": {"ancestor": 1}}[fall]
    p = welt.ticket(201, **kw)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir() and welt.rm_calls() == []
    assert eintraege(teil, "uebersprungen")["201"]["grund"] == grund and not teil["geraeumt"]
    kommentare = welt.sammel_kommentare()
    assert len(kommentare) == 1
    assert f"KS-RAEUMEN 201 {grund}" in welt.kommentare[0]
    if sichtbar:
        assert sichtbar in welt.kommentare[0]
    if fall == "unbekannt":
        assert (p / "bild.png").read_bytes() == b"x"


def test_b3_beispiel2_zweiter_lauf_wiederholt_nicht(welt, capsys):
    # Fehler: derselbe Vorschlag wird bei jedem Lauf erneut kommentiert (Kommentar-Flut).
    welt.ticket(201, status=" M x.py\n")
    assert lauf(welt, "--ausfuehren") == 0
    assert len(welt.sammel_kommentare()) == 1
    capsys.readouterr()
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and len(welt.sammel_kommentare()) == 1
    assert teil["kommentar_entwurf"] is None


def test_b3_dedup_kennung_aus_fremdem_kommentar(welt, capsys):
    # Fehler: die Dedup liest nur eigene Kommentare dieses Laufs, nicht die Kennung im Ticket.
    welt.ticket(301, status=" M x.py\n")
    welt.kommentare = ["Früher: KS-RAEUMEN 301 ungesichert — Größe 5 Bytes"]
    assert lauf(welt, "--ausfuehren") == 0
    assert welt.sammel_kommentare() == []


# --- Beispiel 4 ------------------------------------------------------------------------------------------


def test_b3_beispiel4_wieder_offen_nicht_kandidat(welt, capsys):
    # Fehler: ein wieder geöffnetes Ticket (Vorfilter-Menge ohne es) wird geprüft oder geräumt.
    p = welt.ticket(401, state="OPEN")
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir() and welt.rm_calls() == []
    assert teil["kandidaten"] == 0 and "401" not in eintraege(teil, "geraeumt")
    assert not any(c[:3] == ("gh", "issue", "view") and c[3] == "401" for c in welt.calls)


def test_b3_beispiel4_sitzung_arbeitet_nie_geraeumt(welt, capsys):
    # Fehler: ein Ordner mit arbeitender Sitzung wird geräumt oder die KindArbeitet-Ausnahme beendet den Lauf.
    arbeitet = welt.ticket(402)
    frei = welt.ticket(403)
    welt.sitzungen[ot.norm(arbeitet)] = [{"orcaSessionId": "s1", "state": "working"}]
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and arbeitet.is_dir() and not frei.exists()
    assert eintraege(teil, "uebersprungen")["402"]["grund"] == "arbeitet"
    assert "402" not in eintraege(teil, "geraeumt") and "403" in eintraege(teil, "geraeumt")


# --- Beispiel 5 ------------------------------------------------------------------------------------------


def test_b3_beispiel5_lose_reste_gezaehlt_nichts_geloescht(welt, capsys):
    # Fehler: lose Reste werden gelöscht, falsch gezählt (_gesichert mitgezählt) oder fehlen im Kommentar.
    x = welt.wurzel / "x.log"
    x.write_bytes(b"1234567")
    y = welt.wurzel / "y"
    y.mkdir()
    (y / "inhalt.txt").write_bytes(b"abc")
    g = welt.wurzel / "_gesichert"
    g.mkdir()
    (g / "alt.zip").write_bytes(b"zz")
    welt.ticket(501)                      # ein echter Worktree zählt nie als Rest
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and teil["zusatzzahl"] == 2
    assert x.read_bytes() == b"1234567" and (y / "inhalt.txt").exists() and (g / "alt.zip").exists()
    namen = {str(e["nr"]) for k in ("uebersprungen", "melden") for e in teil[k]}
    assert {"x.log", "y", "_gesichert"} <= namen
    text = "\n".join(welt.kommentare)
    for kennung in ("KS-RAEUMEN rest x.log", "KS-RAEUMEN rest y", "KS-RAEUMEN rest _gesichert"):
        assert kennung in text
    zeile = next(z for z in text.splitlines() if "KS-RAEUMEN rest x.log" in z)
    assert "7" in zeile                   # Größe in Bytes


# --- Beispiel 7 ------------------------------------------------------------------------------------------


def test_b3_beispiel7_sammel_vorschau_wegwerf_trockenlauf_dann_raeumen(welt, capsys, monkeypatch):
    # Fehler: Vorschau oder Trockenlauf räumt; wegwerf --ausfuehren lässt einen der drei Ordner stehen.
    pfade = [welt.ticket(n) for n in (601, 602, 603)]
    aufrufe = _beenden_mitschreiben(monkeypatch)
    # a) ende --alle-pruefen ohne Sammel-Wort: nennt die drei, räumt keinen
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    assert "--tickets 601,602,603" in capsys.readouterr().out
    assert all(p.is_dir() for p in pfade) and welt.rm_calls() == []
    # b) wegwerf ohne --ausfuehren: Trockenlauf
    rc, teil, _ = lauf_json(welt, capsys)
    assert rc == 0 and all(p.is_dir() for p in pfade) and welt.rm_calls() == []
    assert welt.sammel_kommentare() == [] and aufrufe == []
    assert teil["ausfuehren"] is False and teil["kandidaten"] == 3 and teil["geraeumt"] == []
    # c) wegwerf --ausfuehren: alle drei weg, ohne Hans-Wort
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and not any(p.exists() for p in pfade) and len(welt.rm_calls()) == 3
    assert set(eintraege(teil, "geraeumt")) == {"601", "602", "603"}
    assert [a[2] for a in aufrufe] == [None, None, None] and all(a[3] == {"sammel": True} for a in aufrufe)


# --- Beispiel 9 ------------------------------------------------------------------------------------------


def test_b3_beispiel9_unbekannte_ignorierte_datei_bleibt(welt, capsys):
    # Fehler: S4 fehlt im Sammelweg; Ordner samt unbekannter Datei wird geräumt oder die Datei fehlt im Kommentar.
    welt.st = "an"
    p = welt.ticket(701, ignored=(SAUBER, "refs/locations/bild.png"))
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and (p / "refs/locations/bild.png").read_bytes() == b"x" and welt.rm_calls() == []
    assert eintraege(teil, "uebersprungen")["701"]["grund"] == "unbekannt"
    assert "bild.png" in welt.kommentare[0]


def test_b3_beispiel9_ende_ticket_gleiches_ergebnis(welt):
    # Absicherung: derselbe Ordner bleibt bei `ende --ticket` ohne Wort ebenfalls stehen (Bestand B2).
    welt.st = "an"
    p = welt.ticket(701, ignored=(SAUBER, "refs/locations/bild.png"))
    assert ot.main(["ende", "--ticket", "701"], naht=welt) == 0
    assert (p / "refs/locations/bild.png").is_file() and welt.rm_calls() == []


# --- Gate, Vorfilter, Zählung ---------------------------------------------------------------------------


def test_b3_gate_false_loescht_nichts_kern_wartet(welt, capsys, monkeypatch):
    # Fehler: wegwerf --ausfuehren räumt vor dem Kern-Einbau (Scharf-Gate umgangen).
    _gate(monkeypatch, False)
    p = welt.ticket(801)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir() and welt.rm_calls() == []
    assert eintraege(teil, "uebersprungen")["801"]["grund"] == "kern-wartet" and teil["geraeumt"] == []


def test_b3_vorfilter_limit_laut_abbruch(welt, capsys):
    # Fehler: ≥ 5000 geschlossene Tickets werden still abgeschnitten, der Lauf räumt trotzdem.
    p = welt.ticket(901)
    welt.vorfilter_anzahl = 5000
    rc = lauf(welt, "--ausfuehren")
    ausgabe = capsys.readouterr()
    assert rc == 1 and p.is_dir() and welt.rm_calls() == [] and welt.sammel_kommentare() == []
    assert "5000" in ausgabe.err


def test_b3_vorfilter_gh_fehler_exit_1(welt):
    # Fehler: ein gh-Fehler beim Vorfilter wird zur leeren Kandidatenliste (Lauf „grün“).
    p = welt.ticket(901)
    welt.vorfilter_fehler = True
    assert lauf(welt, "--ausfuehren") == 1 and p.is_dir() and welt.rm_calls() == []


def test_b3_genau_ein_issue_list_aufruf(welt):
    # Fehler: je Ticket ein gh-Listenaufruf (langsam) oder falsche Argumente.
    for n in (1001, 1002, 1003):
        welt.ticket(n)
    assert lauf(welt, "--ausfuehren") == 0
    listen = [c for c in welt.calls if c[:2] == ("gh", "issue") and c[2] == "list"]
    assert len(listen) == 1
    assert listen[0][2:8] == ("list", "--state", "closed", "--limit", "5000", "--json")
    assert listen[0][8] == "number"


def test_b3_hoechstens_ein_kommentar_je_lauf(welt):
    # Fehler: je Vorschlag/Ordner ein eigener Kommentar an #4125.
    welt.ticket(1101)
    welt.ticket(1102, status=" M a.py\n")
    welt.ticket(1103, ancestor=1)
    (welt.wurzel / "lose.txt").write_bytes(b"q")
    assert lauf(welt, "--ausfuehren") == 0
    assert len(welt.sammel_kommentare()) == 1
    text = welt.kommentare[0]
    assert "1101" in text and "KS-RAEUMEN 1102 ungesichert" in text and "KS-RAEUMEN 1103 ungelandet" in text


def test_b3_kein_kommentar_ohne_inhalt(welt, capsys):
    # Fehler: bei leerem Lauf (nichts geräumt, nichts zu melden) wird trotzdem ein Kommentar geschrieben.
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and welt.sammel_kommentare() == [] and teil["kommentar_entwurf"] is None
    assert teil["kandidaten"] == 0 and teil["zusatzzahl"] == 0


def test_b3_trockenlauf_kommentar_nur_als_entwurf(welt, capsys):
    # Fehler: der Trockenlauf schreibt den Kommentar wirklich oder liefert keinen Entwurf.
    welt.ticket(1201, status=" M a.py\n")
    rc, teil, _ = lauf_json(welt, capsys)
    assert rc == 0 and welt.sammel_kommentare() == [] and welt.rm_calls() == []
    assert teil["ausfuehren"] is False and "KS-RAEUMEN 1201 ungesichert" in teil["kommentar_entwurf"]


def test_b3_kommentar_lesen_unmoeglich_warnung_lauf_weiter(welt, capsys):
    # Fehler: Lesefehler an #4125 bricht den Lauf ab, oder es wird ohne Dedup-Grundlage kommentiert.
    welt.kommentar_lesen_fehler = True
    p = welt.ticket(1301)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and welt.sammel_kommentare() == [] and teil["warnungen"]
    assert not p.exists()


def test_b3_json_ausgabe_schluessel(welt, capsys):
    # Fehler: Ausgabe weicht vom Vertrag ab (Schlüssel, Typen, mehr als ein JSON-Objekt auf stdout).
    welt.ticket(1401)
    welt.ticket(1402, status=" M a.py\n")
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and set(teil) == EIN_JSON_SCHLUESSEL
    assert teil["routine"] == "orte-raeumen" and teil["eintrag"] == "O1" and teil["ausfuehren"] is True
    assert teil["kandidaten"] == 2 and teil["zusatzzahl"] == 0
    for k in ("geraeumt", "uebersprungen", "melden", "warnungen"):
        assert isinstance(teil[k], list)
    for e in teil["geraeumt"] + teil["uebersprungen"]:
        assert {"nr", "grund", "detail"} <= set(e)
    assert eintraege(teil, "geraeumt")["1401"]["detail"].strip()


def test_b3_eigener_ordner_uebersprungen(welt, capsys, monkeypatch):
    # Fehler: der Ordner der laufenden Sitzung (cwd) wird geräumt.
    eigener = welt.ticket(1501)
    fremd = welt.ticket(1502)
    # E1e: Alt-Wert entfernt; Negativfaelle in test_orca_ticket T16.
    (eigener / "Auftrag.md").write_text("## Rolle\nPlaner: Test\n", encoding="utf-8")
    monkeypatch.chdir(eigener)
    rc, _, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and eigener.is_dir() and not fremd.exists() and len(welt.rm_calls()) == 1


def test_b3_lebenszeichen_auf_stderr(welt, capsys):
    # Fehler: der Lauf schweigt während der Prüfung (kein Lebenszeichen je Ordner).
    p = welt.ticket(1601)
    rc, _, err = lauf_json(welt, capsys)
    assert rc == 0 and f"pruefe {p}" in err and "[1/1]" in err


def test_b3_nicht_raeumbar_erreicht_beenden_nie(welt, monkeypatch):
    # Fehler: ein Kandidat mit Urteil ≠ raeumbar (ungesichert/ungelandet/unbekannt) geht an beenden().
    welt.ticket(1701, status=" M a.py\n")
    welt.ticket(1702, ancestor=1)
    welt.ticket(1703, ignored=(SAUBER, "bild.png"))
    welt.ticket(1704)
    aufrufe = _beenden_mitschreiben(monkeypatch)
    assert lauf(welt, "--ausfuehren") == 0
    assert [a[0] for a in aufrufe] == ["1704"] and aufrufe[0][1] == "raeumbar"
    assert not (welt.wurzel / "1704").exists()


@pytest.mark.parametrize("nr,grund", [("1831", "werkstueck"), ("1801", "repo-wurzel")])
def test_b3_grund_kennungen_repo_wurzel_und_werkstueck(welt, capsys, nr, grund):
    # Fehler: Fremd-Werkstueck 1831 oder Orca-Repo-Wurzel wird geräumt / bekommt eine falsche Grund-Kennung.
    p = welt.ticket(nr)
    if grund == "repo-wurzel":
        welt.repos = [{"id": "r1", "path": str(p)}]
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir() and welt.rm_calls() == []
    assert eintraege(teil, "uebersprungen")[nr]["grund"] == grund


def test_b3_stellung_zaehlen_verhaelt_sich_wie_trockenlauf(welt, capsys, monkeypatch, tmp_path):
    # Fehler: bei Stellung `zaehlen` räumt --ausfuehren trotzdem, oder der Vermerk fehlt.
    _liste(monkeypatch, welt, tmp_path, stellung="zaehlen")
    p = welt.ticket(1901)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir() and welt.rm_calls() == [] and welt.sammel_kommentare() == []
    assert teil["geraeumt"] == [] and teil["warnungen"]


@pytest.mark.parametrize("inhalt", ["{ kein json", json.dumps({"version": 1, "orte": [{"id": "O1"}]})])
def test_b3_ungueltige_liste_exit_1_nichts_geraeumt(welt, capsys, monkeypatch, tmp_path, inhalt):
    # Fehler: bei ungültiger Räum-Liste räumt wegwerf trotzdem oder endet mit Exit 0.
    echt = welt._echt_lesen    # die echte Funktion, nicht die von _liste() gesetzte Lambda
    kaputt =tmp_path / "kaputt.json"
    kaputt.write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda *a, **k: echt(kaputt), raising=False)
    p = welt.ticket(2001)
    rc = lauf(welt, "--ausfuehren")
    assert rc == 1 and p.is_dir() and welt.rm_calls() == [] and "ABBRUCH" in capsys.readouterr().err


def test_b3_orca_liste_unvollstaendig_bricht_lauf_ab(welt, capsys):
    # Fehler: eine gekürzte Orca-Liste wird als Einzelfall übergangen und der Lauf „grün“ beendet.
    a, b = welt.ticket(2101), welt.ticket(2102)
    welt.orca_truncated = True
    rc = lauf(welt, "--ausfuehren")
    assert rc == 1 and a.is_dir() and b.is_dir() and welt.rm_calls() == []
    assert "Orca-Liste unvollstaendig" in capsys.readouterr().err


def test_b3_abbruch_im_kandidat_wird_sonstig_lauf_geht_weiter(welt, capsys):
    # Fehler: ein Räum-Fehler an einem Ordner beendet den ganzen Lauf oder wird verschwiegen.
    kaputt = welt.ticket(2201, rm_fehler=True)
    gut = welt.ticket(2202)
    rc, teil, _ = lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and kaputt.is_dir() and not gut.exists()
    e = eintraege(teil, "uebersprungen")["2201"]
    assert e["grund"] == "sonstig" and "Ordner belegt" in e["detail"]


def test_b3_konstanten():
    # Fehler: Kommentar-Ticket oder Vorfilter-Grenze weichen von der Vorgabe ab.
    assert str(ot.WEGWERF_KOMMENTAR_TICKET) == "4125"
    assert ot.WEGWERF_VORFILTER_LIMIT == 5000
    assert not hasattr(ot, "WEGWERF_WURZEL")   # RV-3: die Wurzel kommt nur aus der Raeum-Liste (O1), keine zweite Konstante
