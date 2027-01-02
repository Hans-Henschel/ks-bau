"""#6418: die drei abgenommenen Beispiele, gefahren ueber `ende --ticket` und `abnahme_seite.py`.

Faengt: Abweichung vom abgenommenen Verhalten (Stellung des Planers, Schutz der Initiativen, Eintrag und Bilanz).
Faengt nicht: echtes GitHub und echtes Orca; beide sind Attrappen mit einem gemeinsamen Ticket-Bestand.
Das Papier-Repo ist ein echtes kleines Git-Repo, sein `origin/main` gibt es erst nach einem Abruf.
Alle Texte und die Nummern ab 7001 sind erfunden.
"""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "scripts" / "orca_ticket.py").is_file())
for _ort in (ROOT, ROOT / "scripts", ROOT / "tests"):
    if str(_ort) not in sys.path:
        sys.path.insert(0, str(_ort))

import abnahme_seite as ab  # noqa: E402
import halte_tafel  # noqa: E402
import nachzug  # noqa: E402
import papier_pfade  # noqa: E402
import ticket_sitzung  # noqa: E402
import wartet_marke  # noqa: E402
import welle_merge  # noqa: E402
import wurzeln  # noqa: E402
from _gh_kommentar_seiten import rest_antwort  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from test_abnahme_seite import GitHub  # noqa: E402
from test_orca_ticket import Fake, ot  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der gelandete Hauptplan liegt in einem echten kleinen Git-Repo, damit der Test nicht "
                         "vorgibt, mit welchen Git-Befehlen er gelesen wird.",
    zustaendig="ticket-6418 / AB-3")

PLANER, ANDERER_PLANER, TAFEL = 878, 4565, int(halte_tafel.TAFEL_TICKET)
FERTIG, FREMD, MIT_KINDERN, ENKEL, NUR_HAUPTPLAN = 7001, 7002, 7003, 7004, 7005
CHAT = ("FERTIG: Erfundene Lampe leuchtet  \n\n**Gebaut:** Schirm | Fuß\n  eingerückt\n## Bei Dir\n> nichts\n"
        "Modelle je Rolle: erfunden")
HAUPTPLAN = ("# BAUPLAN — ERFUNDEN-01\n\n**Stand:** 2027-01-01 · **Bearbeiter:** Ticket-Sitzung\n\n"
             "## Ziel-Karte\n\n- **Ziel:** Erfundenes Ziel\n\n## Wellen\n\nnoch keine\n")

# Wert: 120 s; Quelle: tests/test_halte_tafel_w_ht_2_beispiele.py (ZEITGRENZE_S).
# Folge: Ein haengender Git-Aufruf wird als Timeout rot (testbau H6).
ZEITGRENZE_S = 120


def _git(ort, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=ort,
                          capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                          check=False, timeout=ZEITGRENZE_S, **verborgen_kwargs())


def _papier_repo(basis):
    """Papier-Repo ohne `origin/main`; im Ursprung liegt genau ein Hauptplan (Ticket NUR_HAUPTPLAN)."""
    ursprung, papier = basis / "papier-origin", basis / "papier"
    plan = ursprung / papier_pfade.VORHABEN_ROOT / "erfunden" / ("%d-probe" % NUR_HAUPTPLAN) / "BAUPLAN_ERFUNDEN-01.md"
    plan.parent.mkdir(parents=True)
    plan.write_text(HAUPTPLAN, encoding="utf-8")
    papier.mkdir()
    for ort, *args in ((ursprung, "init", "-q", "-b", "main"), (ursprung, "add", "."),
                       (ursprung, "commit", "-q", "-m", "Plan"), (papier, "init", "-q", "-b", "main"),
                       (papier, "remote", "add", "origin", str(ursprung))):
        p = _git(ort, *args)
        assert p.returncode == 0, p.stderr
    return papier


class Welt(Fake, ot.Naht):
    """Ordner/Orca/Code-Git wie in test_orca_ticket, Halte-Tafel echt, GitHub aus einem Bestand."""
    stellung = ot.Naht.stellung             # nicht die feste Stellung der Attrappe

    def __init__(self, tmp_path, monkeypatch):
        Fake.__init__(self, tmp_path, monkeypatch)
        self.legacy, self.tafel, self.nachzug, self.repo = ticket_sitzung, halte_tafel, nachzug, None
        self.github, self.schreibungen = GitHub(), []
        self.papier = _papier_repo(tmp_path)
        self.ticket(TAFEL, None)
        self.ticket(PLANER, None, "abschluss=aus", marken=["rolle:planer"])
        self.ticket(ANDERER_PLANER, None, "abschluss=an", marken=["rolle:planer"])
        self.ticket(FERTIG, PLANER, bilanz=CHAT)
        self.ticket(FREMD, ANDERER_PLANER, bilanz=CHAT)
        self.ticket(MIT_KINDERN, PLANER, bilanz=CHAT)
        self.ticket(ENKEL, MIT_KINDERN)
        self.ticket(NUR_HAUPTPLAN, PLANER, bilanz=CHAT)
        monkeypatch.delenv(halte_tafel.TAFEL_ENV, raising=False)
        monkeypatch.setattr(wurzeln, "hauptordner_ort", lambda **_: str(self.papier))
        monkeypatch.setattr(ab, "gh_prozess", self.gh_prozess)
        monkeypatch.setattr(halte_tafel, "_gh", lambda args, zeit, eingabe=None: (self.gh_prozess(args, eingabe)[1], None))
        monkeypatch.setattr(welle_merge, "_gh_befehl", self.prozess)

    def ticket(self, nr, eltern, tafel_zeile=None, marken=(), bilanz=None):
        t = self.github.ticket(nr, "Erfunden %d" % nr, eltern=eltern)
        t.update(body="Erfundener Text", parent=eltern, labels=[{"name": m} for m in marken])
        self.kommentar(nr, "PRAXIS-LAUF GRUEN commit=%s datum=2027-01-01 art=code" % ("a" * 40))
        if tafel_zeile:
            self.kommentar(nr, "Halte-Tafel: %s\nWortlaut Hans: „erfunden“\nFundort: Chat" % tafel_zeile)
        if bilanz:
            self.github.stand(t, bilanz)

    def kommentar(self, nr, text):
        kommentare = self.github.tickets[nr]["comments"]
        kommentare.append({"body": text, "createdAt": "2027-01-01T11:%02d:00Z" % len(kommentare),
                           "url": "https://example.test/%d#issuecomment-%d" % (nr, 100 + len(kommentare))})

    def zustand(self, nr):
        return self.github.tickets[nr]["state"]

    # --- GitHub: eine Antwort fuer alle Aufrufer ---
    def _verweis(self, nr):
        return {"id": "I_%d" % nr, "number": nr, "title": "Erfunden %d" % nr, "state": self.zustand(nr),
                "url": ab.ticket_url(nr)}

    def _ansicht(self, nr):
        t, kinder = self.github.tickets[nr], self.github.kinder.get(nr, [])
        return dict(t, url=ab.ticket_url(nr), stateReason="COMPLETED" if t["state"] == "CLOSED" else "",
                    parent=self._verweis(t["parent"]) if t["parent"] else None,
                    subIssues={"nodes": [self._verweis(k) for k in kinder], "totalCount": len(kinder)})

    def gh_prozess(self, args, eingabe=None):
        args = list(args)
        if "--repo" in args:
            i = args.index("--repo")
            assert args[i + 1] == ab.REPO
            del args[i:i + 2]
        if args[:2] == ["pr", "list"]:
            return 0, "[]", ""
        if args[:2] == ["issue", "view"]:
            assert args[3] == "--json" and len(args) == 5, args
            ansicht = self._ansicht(int(args[2]))
            return 0, json.dumps({f: ansicht[f] for f in args[4].split(",")}), ""
        if args[:2] in (["issue", "close"], ["issue", "comment"]):
            nr, text = int(args[2]), args[args.index("--comment" if args[1] == "close" else "--body") + 1]
            self.schreibungen.append((args[1], nr, text))
            self.kommentar(nr, text)
            if args[1] == "close":
                self.github.tickets[nr].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
            return 0, "", ""
        m = args[0] == "api" and re.fullmatch(r"repos/%s/issues/(\d+)(/parent|/comments\?per_page=100&page=\d+)?"
                                              % re.escape(ab.REPO), args[1])
        if m:
            t = self.github.tickets[int(m[1])]
            if m[2] == "/parent":
                return (0, json.dumps(self._rest(t["parent"])), "") if t["parent"] else (1, "", "gh: Not Found (HTTP 404)")
            antwort = rest_antwort(args, t)
            return 0, json.dumps(antwort if m[2] else dict(self._rest(int(m[1])), **antwort)), ""
        assert args[0] == "api" and ("/contents" in args[-1] + args[1] or "/sub_issues" in args[1] or "PUT" in args), (
            "GitHub-Attrappe kennt diesen Aufruf nicht: %s" % args)
        return self.github(args, eingabe)

    def _rest(self, nr):
        t, api = self.github.tickets[nr], "https://api.github.com/repos/" + ab.REPO
        return {"number": nr, "title": t["title"], "state": t["state"].lower(), "labels": t["labels"],
                "html_url": ab.ticket_url(nr), "repository_url": api,
                "parent_issue_url": "%s/issues/%d" % (api, t["parent"]) if t["parent"] else None,
                "sub_issues_summary": {"total": len(self.github.kinder.get(nr, []))}}

    def gh(self, *args, zeit=None):
        code, aus, fehler = self.gh_prozess(args)
        if code:
            raise ot.Abbruch(fehler)
        return aus

    # --- Git und Prozesse ---
    def grundkopie_pfad(self, projekt):
        return self.papier if projekt == "kalter-stern" else Fake.grundkopie_pfad(self, projekt)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), zeit=None, umgebung=None):
        if args[0] == "-C" and Path(args[1]) == self.papier:
            cwd, args = args[1], args[2:]
        if cwd is None or Path(cwd) != self.papier:
            return Fake.git(self, *args, cwd=ot.ROOT if cwd is None else cwd, erlaubt=erlaubt)
        p = _git(self.papier, *args)
        if p.returncode not in erlaubt:
            raise ot.Abbruch("git %s: Exit %d: %s" % (" ".join(args), p.returncode, p.stderr))
        return p

    def prozess(self, *args, **_):
        raise AssertionError("Kein echter Prozess im Test: %s" % (args,))

    # --- die zwei echten Einstiege ---
    def eintragen(self, nr, seite):
        assert ab.main(["text", str(seite), "--text", "Erfundener Kopf"]) == 0
        assert ab.main(["eintragen", str(nr), "--seite", str(seite), "--bereich", "Licht",
                        "--satz", "Die Lampe leuchtet", "--ziel", "ja"]) == 0

    def ende(self, nr, *mehr):
        self.zweig = "ticket/%d-test" % nr
        self.ziele = [(self.target, self.zweig)]
        return ot.main(["ende", "--ticket", str(nr), *mehr], naht=self)

    def unberuehrt(self, nr):
        """Offen, nichts geschrieben, nichts protokolliert, nichts geraeumt."""
        return (self.zustand(nr), self.schreibungen, self.effects, self.target.is_dir()) == ("OPEN", [], [], True)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


def test_beispiel_1_planer_aus_eingetragenes_kind_schliesst(welt, capsys):
    vorher = ab.jetzt()
    welt.eintragen(FERTIG, PLANER)
    nachher = ab.jetzt()

    code = welt.ende(FERTIG)

    assert code == 0, capsys.readouterr().err
    assert welt.zustand(FERTIG) == "CLOSED"
    schliessen = [text for art, nr, text in welt.schreibungen if (art, nr) == ("close", FERTIG)]
    assert len(schliessen) == 1 and schliessen[0].startswith("Halte-Tafel abschluss=aus")   # kein Hans-Wort

    zeilen = welt.github.dateien["%d.md" % PLANER].split("\n")
    zeile = next(z for z in zeilen if "[#%d]" % FERTIG in z and z.startswith("|"))
    assert zeile.startswith("| neu |")
    zeit = datetime.fromisoformat(re.search(r"(\S+) -->", zeile)[1])
    assert vorher <= zeit <= nachher and zeit.strftime("| %d.%m. %H:%M ") in zeile

    # Dem Link „Bilanz“ der Zeile folgen: die Zitat-Zeilen unter seiner Ueberschrift sind der Chat-Text.
    ziel = re.search(r"\[Bilanz[^\]]*\]\(#([^)]+)\)", zeile)[1]
    start = next(i for i, z in enumerate(zeilen) if z.startswith("#") and ab.anker(z.lstrip("# ")) == ziel)
    zitat = []
    for z in zeilen[start + 1:]:
        if z.startswith(">"):
            zitat.append(wartet_marke.aus_zitat(z))
        elif zitat:
            break
    assert "\n".join(zitat) == CHAT


@pytest.mark.parametrize("tafel", [None, "abschluss=aus"], ids=["tafel_leer", "tafel_aus"])
def test_beispiel_2_anderer_planer_an_bleibt_offen(welt, capsys, tafel):
    if tafel:       # Der Schalter des Planers geht der Tafel vor.
        welt.kommentar(TAFEL, "Halte-Tafel: %s\nWortlaut Hans: „erfunden“\nFundort: Chat" % tafel)
    welt.eintragen(FREMD, ANDERER_PLANER)

    assert welt.ende(FREMD) == 1
    assert welt.unberuehrt(FREMD)
    assert "Hans' Wort" in capsys.readouterr().err

    assert welt.ende(FREMD, "--hans-wort", "ja, zu") == 0
    assert welt.zustand(FREMD) == "CLOSED"


@pytest.mark.parametrize("nr,grund", [
    pytest.param(PLANER, "Initiative|Planer", id="planer_selbst"),
    pytest.param(MIT_KINDERN, "Initiative|Unter-Ticket", id="kind_mit_unter_tickets"),
    pytest.param(NUR_HAUPTPLAN, "Initiative|Hauptplan", id="kind_nur_hauptplan"),
])
def test_beispiel_3_planer_und_initiative_bleiben_offen(welt, capsys, nr, grund):
    if nr != PLANER:    # Eingetragen: ein fehlender Eintrag darf nicht der Grund des Abbruchs sein.
        welt.eintragen(nr, PLANER)

    code = welt.ende(nr)

    fehler = capsys.readouterr().err
    assert code == 1 and welt.unberuehrt(nr), (code, welt.zustand(nr), welt.schreibungen)
    assert re.search(grund, fehler), "Grund fehlt in der Meldung: " + fehler
