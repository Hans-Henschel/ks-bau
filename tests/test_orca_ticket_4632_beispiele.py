"""#4632 SYS-FIXDIENST-01: ausfuehrbare Beispiele zur Abnahme (Beispiel 1 bis 9 des Bauplans).

Quelle: _archive/vorhaben/BAUPLAN_SYS-FIXDIENST-01.md, Abschnitt
"Beispiele zur Abnahme". Geschrieben vom Test-Autor, nicht vom Bauer; der Bauer aendert diese Datei nicht.

Aufbau: der echte Ablauf. Beispiel 1 bis 7 fahren `ot.main(["ende", ...])` mit der Fake-Naht aus
tests/test_orca_ticket.py (Beispiel 7: die Git-Welt aus tests/test_orca_ticket_4467_beispiele.py). Beispiel 8 und 9
fahren `halte_tafel.main([...])`. Ersetzt ist nur die GitHub-Seite: ein Journal (`Journal`) mit Tickets, Zustand,
Marken und Kommentaren; kein Netz, kein echtes gh, keine Schreib-Aufrufe an echte Tickets.

ANNAHMEN zu Schnittstellen (der Plan legt sie nicht wortgenau fest; hier festgeschrieben, der Bauer richtet sich danach):
- A1: Die Naht-Methoden `Naht.handgriffe_offen(...)` und `Naht.handgriffe_wirken(...)` (Plan E2) sind duenne Huellen um
  `halte_tafel` unter `with self.gebunden()`. Die Attrappen hier rufen die ECHTEN `ot.Naht`-Methoden mit sich selbst als
  `self` auf (Muster `ot.Naht.repo_id(self, ...)` in tests/test_orca_ticket_4467_beispiele.py). Ihre Signaturen legt der
  Bauer fest; der Test fasst sie nur durchgereicht an (`*args, **kwargs`). Voraussetzung: sie arbeiten ueber `self.gebunden()`,
  `self.tafel` und `self.gh(...)`, wie `Naht.protokoll()`.
- A2: Zustandslesung eines Ziel-Tickets: `gh issue view <Z> --json state` (Plan: "ein gh issue view --json state je Ziel").
- A3: Kopf der neuen Abhak-Zeilen exakt wie im Plan: `## Halt-Abhaken <Datum> (ticket-<nr>) — Zeile <k> · mitgeschlossen`
  bzw. `· weitergereicht an #<Z>`; Grund steht als `Grund: ...` im Kommentar; die neue Zeile am Ziel traegt das Feld
  `Herkunft: #<Quelle> · <Link der Quell-Zeile> · ...`.
- A4: Abbruch-Text bei offenen Handgriffen nennt `Zeile <k>` je Handgriff und die Schalter `--handgriffe` und `--handgriff`;
  bei geschlossenem Ziel steht wortgleich `Ziel #<Z> ist nicht offen`; bei Teilerfolg steht `teilweise erledigt`.
- A5: Altbestand-Listenzeile `<Ticket> <Kommentar-Nr> mit "<Grund>"` bzw. `<Ticket> <Kommentar-Nr> weiter:<Z> ["<Grund>"]`;
  die Ausgabe des Trockenlaufs nennt je Zeile Ticket-/Kommentar-Nr und ein Ziel (genauer Wortlaut offen, daher nur
  Nummern-Pruefung). Die Pause zwischen Schreibaufrufen (Plan: 1 s) wird ueber `time.sleep` auf 0 gesetzt, weil der
  Parametername im Plan fehlt.
- A6: "schreibt nichts" bei Wiederholung heisst: kein neuer Kommentar und identischer Journal-Stand. Ein wiederholtes
  Setzen/Entfernen der Marke (idempotent, Plan H12/H13) ist erlaubt und aendert den Stand nicht.
"""

import json
from _gh_kommentar_seiten import rest_antwort  # #5423: Journal beantwortet REST-Kopf/Seiten.
import re
import time
from datetime import UTC, datetime, timedelta

import halte_tafel as ht
import pytest
import ticket_sitzung
from test_orca_ticket import Fake
from test_orca_ticket_4467_beispiele import WORT as VERWORFEN_WORT
from test_orca_ticket_4467_beispiele import Welt as VerworfenGit

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert die Fake-Naht aus tests/test_orca_ticket.py und die Git-Welt aus "
    "tests/test_orca_ticket_4467_beispiele.py; Beispiel 7 treibt echtes Git in Temp-Repos (Bare-Remote, Push der Sicherung).",
    zustaendig="ticket-4632",
)

MARKE = "halte-offen"
SITZUNG = "Handprobe überholt, Ticket abgeschlossen"


# ------------------------------------------------------------------ GitHub-Seite (Attrappe)
class Journal:
    """Tickets mit Zustand, Marken und Kommentaren; spricht das Protokoll von `halte_tafel._gh`: (stdout, None) / (None, Grund)."""

    def __init__(self):
        self.tickets = {}
        self.zaehler = 0
        self.naechste_id = 500
        self.geschrieben = []  # (nr, kommentar-id) jedes neuen Kommentars
        self.fehler = []  # Einmal-Fehler: Funktionen (nr, body) -> bool, werden beim Treffer entfernt

    def ticket(self, nr, state="OPEN", marke=False):
        self.tickets[str(nr)] = {
            "state": state,
            "labels": [MARKE] if marke else [],
            "comments": [],
        }

    def kommentar(self, nr, body, kid=None):
        self.zaehler += 1
        if kid is None:
            self.naechste_id += 1
            kid = self.naechste_id
        zeit = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC) + timedelta(
            seconds=self.zaehler
        )
        self.tickets[str(nr)]["comments"].append(
            {
                "id": int(kid),
                "created_at": zeit.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "body": body,
                "html_url": f"https://github.com/t/r/issues/{nr}#issuecomment-{kid}",
            }
        )
        return str(kid)

    def handgriff(self, nr, kid):
        """Eine vorhandene Handgriff-Zeile mit je Zeile eigenen Feldwerten (Marke wird nicht gesetzt)."""
        kopf = f"## Handgriff-Vorbereitung 2026-12-01 (ticket-{nr})"
        felder = [
            f"Handgriff: Konto {kid} pruefen",
            f"Vorbereitet: python scripts/x.py --k {kid}",
            f"Warum nur Hans: Anmeldung {kid}",
        ]
        return self.kommentar(nr, "\n".join([kopf, *felder]), kid)

    def abhaken(self, nr, kid, urteil="abgehakt"):
        kopf = f"## Halt-Abhaken 2026-12-02 (ticket-{nr}) — Zeile {kid} · {urteil}"
        return self.kommentar(nr, kopf + "\nWortlaut: „ok“")

    def felder(self, nr, kid):
        """Die drei Original-Feldzeilen der Handgriff-Zeile `kid` an Ticket `nr`."""
        k = next(
            c for c in self.tickets[str(nr)]["comments"] if str(c["id"]) == str(kid)
        )
        return k["body"].splitlines()[1:4]

    def url(self, nr, kid):
        return f"https://github.com/t/r/issues/{nr}#issuecomment-{kid}"

    def zeilen(self, nr, kopf):
        return [
            c for c in self.tickets[str(nr)]["comments"] if c["body"].startswith(kopf)
        ]

    def neue_handgriffe(self, nr):
        return self.zeilen(nr, "## Handgriff-Vorbereitung")

    def abhaken_zustaende(self, nr):
        """[(Zeile, Zustand)] der Abhak-Kommentare in Schreibfolge."""
        aus = []
        for c in self.tickets[str(nr)]["comments"]:
            t = re.match(
                r"^## Halt-Abhaken \S+ \(ticket-\d+\) — Zeile (\d+) · (.+?)\s*$",
                c["body"].splitlines()[0],
            )
            if t:
                aus.append((t.group(1), t.group(2)))
        return aus

    def stand(self):
        return json.dumps(self.tickets, sort_keys=True)

    # --- Protokoll der Tafel-Naht
    def schreiben(self, nr, body):
        for f in list(self.fehler):
            if f(str(nr), body):
                self.fehler.remove(f)
                return None, "gh endete mit Exit 1: Fehler eingespritzt (Test)"
        kid = self.kommentar(nr, body)
        self.geschrieben.append((str(nr), kid))
        return self.url(nr, kid) + "\n", None

    def ht_gh(self, args, zeit, eingabe=None):
        a = list(args)
        if a[0] == "api" and "/issues/" in a[1]:
            nr = re.search(r"/issues/(\d+)", a[1]).group(1)  # #5423: Kopf und Seite.
            if nr not in self.tickets:
                return None, "gh endete mit Exit 1: HTTP 404"
            return json.dumps(rest_antwort(a, [self.tickets[nr]["comments"]], kommentar_api=True)), None  # #5423
        if a[:2] == ["api", "graphql"]:
            abfrage = next(x for x in a if x.startswith("query="))
            marke = re.search(r'labels:\["([^"]+)"\]', abfrage)
            liste = [
                {"number": int(n), "state": t["state"], "title": "t", "url": "u"}
                for n, t in self.tickets.items()
                if not marke or marke.group(1) in t["labels"]
            ]
            return json.dumps(
                [
                    {
                        "data": {
                            "repository": {
                                "issues": {
                                    "totalCount": len(liste),
                                    "pageInfo": {
                                        "hasNextPage": False,
                                        "endCursor": "C0",
                                    },
                                    "nodes": liste,
                                }
                            }
                        }
                    }
                ]
            ), None
        if a[:2] == ["issue", "view"]:
            nr = a[2]
            if nr not in self.tickets:
                return None, "gh endete mit Exit 1: Ticket nicht gefunden"
            return json.dumps({"state": self.tickets[nr]["state"]}), None
        if a[:2] == ["issue", "comment"]:
            body = eingabe if "--body-file" in a else a[a.index("--body") + 1]
            return self.schreiben(a[2], body)
        if a[:2] == ["issue", "edit"]:
            labels = self.tickets[a[2]]["labels"]
            if "--add-label" in a and a[a.index("--add-label") + 1] not in labels:
                labels.append(a[a.index("--add-label") + 1])
            if "--remove-label" in a and a[a.index("--remove-label") + 1] in labels:
                labels.remove(a[a.index("--remove-label") + 1])
            return "", None
        raise AssertionError(
            f"unerwarteter gh-Aufruf in der Journal-Attrappe: {args!r}"
        )


def tafel_an_journal(monkeypatch, journal):
    """`halte_tafel._gh` auf das Journal legen (fuer CLI-Aufrufe und Nachlesen)."""
    monkeypatch.setattr(ht, "_gh", journal.ht_gh)


def tafel_lauf(capsys, *argv):
    rc = ht.main(list(argv))
    o = capsys.readouterr()
    return rc, o.out, o.err


# ------------------------------------------------------------------ `ende`-Seite
KOPF_HANDGRIFF = "## Handgriff-Vorbereitung"
KOPF_ABHAKEN = re.compile(
    r"^## Halt-Abhaken \S+ \(ticket-(\d+)\) — Zeile (\d+) · (.+?)\s*$"
)


class JournalNaht:
    """Mischung fuer Fake-Nahten: GitHub-Aufrufe der Tafel gehen in das Journal, alles Uebrige an die Fake-Naht."""

    nr = "900"

    def journal_einrichten(self, nr):
        self.nr = nr
        self.journal = Journal()
        self.journal.ticket(nr, marke=True)
        self.tafel = ht

    # Die ECHTEN Naht-Methoden (Annahme A1); Signaturen bestimmt der Bau.
    def gebunden(self, *a, **k):
        return ot.Naht.gebunden(self, *a, **k)

    def handgriffe_offen(self, *a, **k):
        return ot.Naht.handgriffe_offen(self, *a, **k)

    def handgriffe_wirken(self, *a, **k):
        return ot.Naht.handgriffe_wirken(self, *a, **k)

    def gh(self, *args, zeit=None):
        a = list(args)
        if a[0] == "api":
            self.calls.append(
                ("gh", *args)
            )  # lesender Aufruf sichtbar machen (Beispiel 6)
        if a[0] == "api" or (
            a[:2] == ["issue", "view"] and a[2] != self.nr and "state" in a
        ):
            ausgabe, grund = self.journal.ht_gh(a, zeit)
            if grund:
                raise ot.Abbruch(grund)
            return ausgabe
        if (
            a[:2] == ["issue", "comment"]
            and "--body" in a
            and a[a.index("--body") + 1].startswith(("## Handgriff", "## Halt-Abhaken"))
        ):
            if self.gh_fehler:
                raise ot.Abbruch("gh kaputt")
            ausgabe, grund = self.journal.ht_gh(a, zeit)
            if grund:
                raise ot.Abbruch(grund)
            self.effects.append(("gh", *args))
            return ausgabe
        if a[:2] == ["issue", "edit"] and ("--add-label" in a or "--remove-label" in a):
            if self.gh_fehler:
                raise ot.Abbruch("gh kaputt")
            self.journal.ht_gh(a, zeit)
            self.effects.append(("gh", *args))
            return ""
        if a[:2] == ["issue", "close"] and a[2] == self.nr:
            self.journal.tickets[self.nr]["state"] = "CLOSED"
        return super().gh(*args)


class EndeWelt(JournalNaht, Fake):
    """Fake-Naht fuer Ticket `nr` (Vorgabe 900) mit Journal-GitHub."""

    def __init__(self, tmp_path, monkeypatch, nr="900"):
        super().__init__(tmp_path, monkeypatch)
        self.journal_einrichten(nr)
        self.zweig = f"ticket/{nr}-test"
        self.ziele = [(self.target, self.zweig)]
        self.legacy = ticket_sitzung

    def zwei_handgriffe(self, nr="900"):
        self.journal.handgriff(nr, 11)
        self.journal.handgriff(nr, 12)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = EndeWelt(tmp_path, monkeypatch)
    w.zwei_handgriffe()
    return w


def ende(welt, capsys, *args, nr=None):
    """Der echte `ende`-Lauf: (Exit-Code, stdout + stderr). Parser-Fehler (SystemExit) zaehlen als Exit-Code."""
    try:
        rc = ot.main(["ende", "--ticket", nr or welt.nr, *args], naht=welt)
    except SystemExit as exc:
        rc = exc.code
    o = capsys.readouterr()
    return rc, o.out + o.err


def zeitleiste(welt):
    """Schreibende gh-/git-Wirkungen in Reihenfolge, vereinfacht (nur was die Beispiele ordnen)."""
    z = []
    for e in welt.effects:
        if len(e) < 2:
            continue
        if e[:2] == ("git", "push"):
            z.append(("push",))
        elif e[:3] == ("gh", "issue", "comment"):
            body = e[e.index("--body") + 1]
            kopf = body.splitlines()[0]
            t = KOPF_ABHAKEN.match(kopf)
            if t:
                z.append(("abhaken", e[3], t.group(2), t.group(3)))
            elif kopf.startswith(KOPF_HANDGRIFF):
                z.append(("zeile", e[3]))
            elif kopf.startswith("<!-- ks-verworfen"):
                z.append(("verweis", e[3]))
            else:
                z.append(("kommentar", e[3]))
        elif e[:3] == ("gh", "issue", "close"):
            z.append(("close", e[3], "not planned" in e))
        elif e[:3] == ("gh", "issue", "edit"):
            z.append(("marke+" if "--add-label" in e else "marke-", e[3]))
    return z


def abhaken_von(z, nr):
    return [(x[2], x[3]) for x in z if x[0] == "abhaken" and x[1] == nr]


def vor_dem_schliessen(z, ereignis):
    return z.index(ereignis) < next(i for i, x in enumerate(z) if x[0] == "close")


# Beispiel 6, Referenzfolge: auf dem UNVERAENDERTEN Code gemessen (Commit 1f90ffc5ed, scripts/ ohne Aenderung; `ende --ticket 900
# --hans-wort ja` an einem Ticket ohne Handgriffe, Fake-Naht, Ordnerpfade zu <ziel> neutralisiert). Wirkungen UND lesende Aufrufe.
REFERENZ_WIRKUNGEN = [
    # #5586: exakter neuer Versandtext, keine Normalisierung/gelockerte Referenz.
    ("gh", "issue", "close", "900", "--comment", "ja\n\n<!-- ks-sitzung ende-900 -->"),
    ("orca", "worktree", "rm", "--worktree", "id:repo-id::<ziel>", "--delete-branch"),
    ("marke", "900"),
    ("board",),
]
REFERENZ_AUFRUFE = [
    ("git", "worktree", "list", "--porcelain", "-z"),
    ("orca", "repo", "list"),
    ("stellung", "900"),
    ("gh", "issue", "view", "900", "--json", "state"),
    ("git", "fetch", "origin"),
    ("fetch",),
    ("git", "merge-base", "--is-ancestor", "ticket/900-test", "origin/main"),
    ("git", "status", "--porcelain", "--untracked-files=all"),
    ("git", "ls-files", "--others", "--ignored", "--exclude-standard", "-z"),
    ("orca", "worktree", "list"),
    ("gh", "issue", "view", "900", "--json", "comments"),
    # V7 (W17-1): die Abnahme-Sperre holt die ks-bau-Seite und liest deren Merge-Historie; beides nur lesend.
    # Die Referenz bleibt strikt: genau diese zwei Aufrufe (samt Fetch-Vermerk der Attrappe) kommen hinzu.
    ("git", "fetch", "origin", "main"),
    ("fetch",),
    ("git", "log", "origin/main", "--first-parent", "--merges", "--extended-regexp",
     "--grep=from [^ ]+/ticket/900-", "-m", "--name-only", "--no-renames",
     "--format=@%H %cI %s"),
    (
        "gh",
        "pr",
        "list",
        "--state",
        "merged",
        "--search",
        "head:ticket/900-",
        "--limit",
        "30",
        "--json",
        "headRefName,mergeCommit,mergedAt",
    ),
    ("git", "fetch", "origin", "main"),
    ("fetch",),
    ("git", "merge-base", "--is-ancestor", "a" * 40, "origin/main"),
    ("git", "branch", "--list", "ticket/900-*", "--format=%(refname:short)"),
    ("git", "merge-base", "--is-ancestor", "ticket/900-test", "a" * 40),
    ("orca", "worktree", "list"),
    ("sitzungen", "<ziel>"),
    # #5586: dieselbe Endmarke in der lesenden Aufrufspur wie in den Wirkungen.
    ("gh", "issue", "close", "900", "--comment", "ja\n\n<!-- ks-sitzung ende-900 -->"),
    ("sitzungen", "<ziel>"),
    ("orca", "worktree", "rm", "--worktree", "id:repo-id::<ziel>", "--delete-branch"),
    ("git", "branch", "--list", "ticket/900-test"),
    ("orca", "worktree", "list"),
    # V7 (#5445, V-3b): Planer-Einzel-ende liest nach Erfolg das geschlossene Ticket frisch.
    # Die Fake-Welt hat parent:null: genau diese neue Lesung, keine weitere und keine neue Wirkung.
    # Die exakte Referenz bleibt strikt; Weglassen, Verdoppeln oder frueheres Lesen bleibt rot.
    ("gh", "issue", "view", "900", "--json", "number,state,parent,labels,subIssues"),
]


def neutral(welt, eintraege):
    return [
        tuple(
            str(x)
            .replace(str(welt.target), "<ziel>")
            .replace(str(welt.caller), "<aufrufer>")
            for x in e
        )
        for e in eintraege
    ]


def gegen_referenz(welt):
    """Beispiel 6: Wirkungen und lesende Aufrufe gleich der Referenz (samt Abschluss-Lesung #5445);
    allein die Handgriff-Lesung (`gh api repos/.../issues/900/comments...`; hoechstens eine) wird herausgenommen."""
    aufrufe = neutral(welt, welt.calls)
    lesungen = [
        e for e in aufrufe if e[:2] == ("gh", "api") and "/issues/900/comments" in e[2]
    ]
    # heute (ungebaut) null, nach dem Bau hoechstens eine: so bleibt Teil A als Absicherung heute gruen
    assert len(lesungen) <= 1, ("hoechstens eine Handgriff-Lesung erlaubt", lesungen)
    rest = [e for e in aufrufe if e not in lesungen]
    assert rest == REFERENZ_AUFRUFE, rest
    assert neutral(welt, welt.effects) == REFERENZ_WIRKUNGEN, welt.effects


def nichts_geschrieben(welt):
    assert welt.effects == [], welt.effects
    assert welt.journal.geschrieben == []


def offen_ansicht(monkeypatch, capsys, journal):
    tafel_an_journal(monkeypatch, journal)
    rc, out, err = tafel_lauf(capsys, "offen")
    assert rc == 0, err
    return out


# ------------------------------------------------------------------ Beispiel 1
def test_bsp1_ende_ohne_entscheid(welt, capsys, tmp_path, monkeypatch):
    # Fehler, den nur dieser Test faengt: `ende` schliesst ein Ticket mit offenen Handgriffen still (heute der Fall).
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 1, out
    assert "Zeile 11" in out and "Zeile 12" in out, out
    assert "--handgriffe" in out and re.search(r"--handgriff(?!e)", out), out
    assert welt.state == "OPEN"
    nichts_geschrieben(
        welt
    )  # kein gh issue close, kein Kommentar, kein rm, keine Marke
    assert not any(c[0] == "orca" and c[1:3] == ("worktree", "rm") for c in welt.calls)
    assert welt.target.is_dir()

    # Zweiter Schliess-Weg (ordnerlos, Plan R1: alle drei Close-Stellen): gleiche Entscheidung, gleicher Halt.
    (tmp_path / "ohne").mkdir()
    ohne = EndeWelt(tmp_path / "ohne", monkeypatch)
    ohne.zwei_handgriffe()
    ohne.ziele = []
    ohne.entry = False
    rc, out = ende(ohne, capsys, "--hans-wort", "ja")
    assert rc == 1, out
    assert "Zeile 11" in out and "Zeile 12" in out, out
    nichts_geschrieben(ohne)
    assert ohne.state == "OPEN"


# ------------------------------------------------------------------ Beispiel 2
def test_bsp2_ende_mitschliessen(welt, capsys, monkeypatch):
    rc, out = ende(
        welt,
        capsys,
        "--hans-wort",
        "ja",
        "--handgriffe",
        "mit",
        "--handgriffe-grund",
        SITZUNG,
    )
    assert rc == 0, out
    assert welt.state == "CLOSED"
    z = zeitleiste(welt)
    assert abhaken_von(z, "900") == [("11", "mitgeschlossen"), ("12", "mitgeschlossen")]
    # beide Kommentare tragen den Grund des Aufrufers
    for k in welt.journal.tickets["900"]["comments"][2:]:
        assert SITZUNG in k["body"], k["body"]
    # Reihenfolge: Abhak-Kommentare, Marke weg, dann Schliessen
    schliessen = ("close", "900", False)
    assert schliessen in z
    for e in [x for x in z if x[0] == "abhaken"] + [("marke-", "900")]:
        assert vor_dem_schliessen(z, e), (e, z)
    assert MARKE not in welt.journal.tickets["900"]["labels"]
    out_offen = offen_ansicht(monkeypatch, capsys, welt.journal)
    assert "Offen in der Abhak-Ansicht: 0" in out_offen, out_offen


# ------------------------------------------------------------------ Beispiel 3
def test_bsp3_weiter_offenes_ziel(welt, capsys, monkeypatch):
    welt.journal.ticket("910")
    original = welt.journal.felder("900", 11)
    rc, out = ende(
        welt,
        capsys,
        "--hans-wort",
        "ja",
        "--handgriff",
        "11=weiter:910",
        "--handgriff",
        "12=mit",
        "--handgriffe-grund",
        "überholt",
    )
    assert rc == 0, out
    assert welt.state == "CLOSED"
    # an #910 genau eine neue Handgriff-Zeile: drei Felder unveraendert, Herkunft mit Quelle und Link
    neu = welt.journal.neue_handgriffe("910")
    assert len(neu) == 1, neu
    zeilen = neu[0]["body"].splitlines()
    assert re.match(
        r"^## Handgriff-Vorbereitung \d{4}-\d{2}-\d{2} \(ticket-910\)$", zeilen[0]
    ), zeilen[0]
    assert all(f in zeilen for f in original), (
        original,
        zeilen,
    )  # Feldreihenfolge legt der Plan nicht fest
    herkunft = next(z for z in zeilen if z.startswith("Herkunft:"))
    assert "#900" in herkunft and welt.journal.url("900", 11) in herkunft, herkunft
    # an #900 die zwei Abhak-Zustaende
    assert welt.journal.abhaken_zustaende("900") == [
        ("11", "weitergereicht an #910"),
        ("12", "mitgeschlossen"),
    ]
    # Marken: an #910 gesetzt, an #900 weg
    assert MARKE in welt.journal.tickets["910"]["labels"]
    assert MARKE not in welt.journal.tickets["900"]["labels"]
    # Ziel vor Quelle, alles vor dem Schliessen
    z = zeitleiste(welt)
    assert z.index(("zeile", "910")) < z.index(
        ("abhaken", "900", "11", "weitergereicht an #910")
    )
    for e in [
        ("zeile", "910"),
        ("marke+", "910"),
        ("abhaken", "900", "11", "weitergereicht an #910"),
        ("abhaken", "900", "12", "mitgeschlossen"),
    ]:
        assert vor_dem_schliessen(z, e), (e, z)
    # Abhak-Ansicht: die Zeile steht jetzt unter #910, nichts mehr unter #900
    out_offen = offen_ansicht(monkeypatch, capsys, welt.journal)
    assert (
        "Offen in der Abhak-Ansicht: 1" in out_offen
        and "#910" in out_offen
        and "#900" not in out_offen
    ), out_offen


# ------------------------------------------------------------------ Beispiel 4
def test_bsp4_weiter_geschlossenes_ziel(welt, capsys):
    welt.journal.ticket("910", state="CLOSED")
    rc, out = ende(
        welt,
        capsys,
        "--hans-wort",
        "ja",
        "--handgriff",
        "11=weiter:910",
        "--handgriff",
        "12=mit",
        "--handgriffe-grund",
        "überholt",
    )
    assert rc == 1, out
    assert "Ziel #910 ist nicht offen" in out, out
    assert welt.state == "OPEN"
    nichts_geschrieben(
        welt
    )  # kein Kommentar an #910 oder #900, kein Schliessen, keine Marke

    # Ziel gleich Quelle: ebenfalls Abbruch vor jeder Wirkung
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--handgriffe", "weiter:900")
    assert rc == 1, out
    assert welt.state == "OPEN"
    nichts_geschrieben(welt)


# ------------------------------------------------------------------ Beispiel 5
def test_bsp5_wiederholung(welt, capsys):
    welt.journal.ticket("910")
    # Der Abhak-Kommentar an #900 scheitert, nachdem die Zeile an #910 angelegt wurde.
    welt.journal.fehler.append(
        lambda nr, body: nr == "900" and "weitergereicht" in body.splitlines()[0]
    )
    args = (
        "--hans-wort",
        "ja",
        "--handgriff",
        "11=weiter:910",
        "--handgriff",
        "12=mit",
        "--handgriffe-grund",
        "überholt",
    )
    rc, out = ende(welt, capsys, *args)
    assert rc != 0, out
    assert "teilweise erledigt" in out, out
    assert welt.state == "OPEN", "Ticket bleibt offen"
    assert len(welt.journal.neue_handgriffe("910")) == 1
    assert welt.journal.abhaken_zustaende("900") == []

    # derselbe Befehl nochmals: keine zweite Zeile an #910, beide Zeilen an #900 erledigt, Ticket zu
    rc, out = ende(welt, capsys, *args)
    assert rc == 0, out
    assert len(welt.journal.neue_handgriffe("910")) == 1, "keine Doppelzeile"
    assert welt.journal.abhaken_zustaende("900") == [
        ("11", "weitergereicht an #910"),
        ("12", "mitgeschlossen"),
    ]
    assert welt.state == "CLOSED"
    assert (
        MARKE in welt.journal.tickets["910"]["labels"]
        and MARKE not in welt.journal.tickets["900"]["labels"]
    )


# ------------------------------------------------------------------ Beispiel 6
def test_bsp6_kein_offener_handgriff(tmp_path, monkeypatch, capsys):
    # ABSICHERUNG (heutiges Verhalten) in A und C; B (ueberfluessiger Schalter) ist heute rot (Parser kennt den Schalter nicht).
    # A: Ticket ohne jeden Handgriff, ohne Schalter -> wie heute.
    for name in "abc":
        (tmp_path / name).mkdir()
    a = EndeWelt(tmp_path / "a", monkeypatch)
    rc, out = ende(a, capsys, "--hans-wort", "ja")
    assert rc == 0, out
    assert a.state == "CLOSED"
    assert len([e for e in a.effects if e[:3] == ("gh", "issue", "close")]) == 1
    assert a.journal.geschrieben == []
    gegen_referenz(a)
    # B: dasselbe Ticket mit ueberfluessigem Pauschal-Schalter -> gleiche Aufruf-Folge, kein Fehler
    b = EndeWelt(tmp_path / "b", monkeypatch)
    rc, out = ende(
        b,
        capsys,
        "--hans-wort",
        "ja",
        "--handgriffe",
        "mit",
        "--handgriffe-grund",
        "unnoetig",
    )
    assert rc == 0, out
    gegen_referenz(b)
    assert b.journal.geschrieben == []
    # C: nur schon erledigte Handgriffe (kein offener) -> ebenfalls gleiche Aufruf-Folge
    c = EndeWelt(tmp_path / "c", monkeypatch)
    c.journal.handgriff("900", 11)
    c.journal.abhaken("900", 11)
    rc, out = ende(c, capsys, "--hans-wort", "ja")
    assert rc == 0, out
    gegen_referenz(c)
    assert c.journal.geschrieben == []


# ------------------------------------------------------------------ Beispiel 7
class VerworfenWelt(JournalNaht, VerworfenGit):
    """Git-Welt von #4467 (echtes Git nur in tmp_path) mit Journal-GitHub; Ticket #4460."""

    def __init__(self, tmp_path, monkeypatch, **kw):
        super().__init__(tmp_path, monkeypatch, **kw)
        self.journal_einrichten("4460")
        self.legacy._gh = (
            None  # `gebunden()` ersetzt `legacy._gh`; das Attribut muss existieren
        )

    def git(self, *args, **kw):
        if args and args[0] == "push":
            self.effects.append(
                ("git", *args)
            )  # Sicherung in die gemeinsame Zeitleiste
        return super().git(*args, **kw)


@pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 7 braucht echtes Git in Temp-Repos (Bare-Remote, Push der Sicherung), wie die Beispiele von #4467.",
    zustaendig="ticket-4632",
)
def test_bsp7_verworfen(tmp_path, monkeypatch, capsys):
    w = VerworfenWelt(tmp_path / "v", monkeypatch, gepusht=False)
    w.journal.handgriff("4460", 11)
    w.journal.handgriff("4460", 12)
    assert w.remote_kopf() is None

    # ohne Entscheid: Abbruch VOR dem Push, nichts auf origin, nichts geschrieben, Ticket offen
    rc, out = ende(w, capsys, "--verworfen", "--hans-wort", VERWORFEN_WORT)
    assert rc == 1, out
    assert "Zeile 11" in out and "Zeile 12" in out, out
    assert w.git_aufrufe("push") == [], "Halt vor dem Push"
    assert w.remote_kopf() is None, "nichts auf origin veraendert"
    assert w.effects == [] and w.journal.geschrieben == []
    assert w.state == "OPEN" and w.target.exists()

    # mit Entscheidung: Sicherung, Abhak-Kommentare, Verweis, `issue close --reason "not planned"` in dieser Reihenfolge
    rc, out = ende(
        w,
        capsys,
        "--verworfen",
        "--hans-wort",
        VERWORFEN_WORT,
        "--handgriffe",
        "mit",
        "--handgriffe-grund",
        "Entwurf verworfen, Handgriffe hinfaellig",
    )
    assert rc == 0, out
    assert w.remote_kopf() == w.kopf, "Sicherung steht auf origin"
    z = zeitleiste(w)
    assert abhaken_von(z, "4460") == [
        ("11", "mitgeschlossen"),
        ("12", "mitgeschlossen"),
    ]
    reihenfolge = [x for x in z if x[0] in ("push", "abhaken", "verweis", "close")]
    assert [x[0] for x in reihenfolge] == [
        "push",
        "abhaken",
        "abhaken",
        "verweis",
        "close",
    ], z
    assert reihenfolge[-1] == ("close", "4460", True), "schliesst als nicht geplant"
    assert w.state == "CLOSED"
    assert MARKE not in w.journal.tickets["4460"]["labels"]


# ------------------------------------------------------------------ Beispiel 8 und 9 (Altbestand)
def altbestand_welt(monkeypatch):
    """Drei geschlossene Tickets mit je einem offenen Handgriff (Kommentare 31/32/33), #867 offen, #868 geschlossen."""
    j = Journal()
    for nr in ("801", "802", "803"):
        j.ticket(nr, state="CLOSED", marke=True)
    j.ticket("867")
    j.ticket("868", state="CLOSED")
    j.handgriff("801", 31)
    j.handgriff("802", 32)
    j.handgriff("803", 33)
    tafel_an_journal(monkeypatch, j)
    monkeypatch.setattr(
        time, "sleep", lambda s: None
    )  # Annahme A5: Pause 1 s je Schreibaufruf faellt im Test weg
    return j


def liste_schreiben(tmp_path, zeilen, name="liste.txt"):
    p = tmp_path / name
    p.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return str(p)


LISTE = [
    '801 31 mit "überholt, Ticket abgeschlossen"',
    '802 32 mit "überholt"',
    "803 33 weiter:867",
]


def test_bsp8_altbestand(tmp_path, monkeypatch, capsys):
    j = altbestand_welt(monkeypatch)
    liste = liste_schreiben(tmp_path, LISTE)
    vorher = j.stand()

    # Trockenlauf (Standard): listet drei Wirkungen, schreibt nichts
    rc, out, err = tafel_lauf(capsys, "handgriffe-altbestand", "--liste", liste)
    assert rc == 0, err
    # je Zeile ein zuordenbarer Eintrag: Quell-Ticket, Kommentar-Nr., Wirkung (Wortlaut frei, Annahme A5)
    zeilen_aus = out.splitlines()
    for ticket, kid, wirkung in (
        ("801", "31", r"\bmit(?:geschlossen|schlie\w*)?\b"),
        ("802", "32", r"\bmit(?:geschlossen|schlie\w*)?\b"),
        ("803", "33", r"weiter(?:gereicht|reichen)?\D{0,12}#?867"),
    ):
        treffer = [
            z
            for z in zeilen_aus
            if re.search(rf"(?<!\d)#?{ticket}(?!\d)", z)
            and re.search(rf"(?<!\d){kid}(?!\d)", z)
            and re.search(wirkung, z, re.IGNORECASE)
        ]
        assert len(treffer) == 1, (ticket, kid, wirkung, out)
    assert j.geschrieben == [] and j.stand() == vorher

    # scharf: zwei Mitschliess-Kommentare, eine Ziel-Zeile an #867 samt Abhak
    rc, out, err = tafel_lauf(
        capsys, "handgriffe-altbestand", "--liste", liste, "--ausfuehren"
    )
    assert rc == 0, err
    assert j.abhaken_zustaende("801") == [("31", "mitgeschlossen")]
    assert j.abhaken_zustaende("802") == [("32", "mitgeschlossen")]
    assert j.abhaken_zustaende("803") == [("33", "weitergereicht an #867")]
    assert "überholt, Ticket abgeschlossen" in j.tickets["801"]["comments"][-1]["body"]
    neu = j.neue_handgriffe("867")
    assert len(neu) == 1, neu
    assert all(f in neu[0]["body"].splitlines() for f in j.felder("803", 33)), neu[0][
        "body"
    ]
    assert any(
        z.startswith("Herkunft: #803") and j.url("803", 33) in z
        for z in neu[0]["body"].splitlines()
    )
    assert [m for m in ("801", "802", "803") if MARKE in j.tickets[m]["labels"]] == []
    assert MARKE in j.tickets["867"]["labels"]
    # Abhak-Ansicht: die drei alten Zeilen zaehlen nicht mehr, die Zeile an #867 einmal
    rc, out, err = tafel_lauf(capsys, "offen")
    assert rc == 0, err
    assert "Offen in der Abhak-Ansicht: 1" in out and "#867" in out, out
    assert not any((f"#{n} ") in out for n in ("801", "802", "803")), out

    # zweiter Lauf schreibt keinen Kommentar mehr (Annahme A6), Stand unveraendert
    nach_erstem = j.stand()
    anzahl = len(j.geschrieben)
    rc, out, err = tafel_lauf(
        capsys, "handgriffe-altbestand", "--liste", liste, "--ausfuehren"
    )
    assert rc == 0, err
    assert len(j.geschrieben) == anzahl and j.stand() == nach_erstem

    # ein offenes Ticket in der Liste wird uebersprungen und genannt, ohne Abbruch und ohne Schreiben
    j.ticket("804")
    j.handgriff("804", 34)
    j.tickets["804"]["labels"].append(MARKE)
    mit_offenem = liste_schreiben(
        tmp_path, [*LISTE, '804 34 mit "überholt"'], "liste2.txt"
    )
    vor_offenem = j.stand()
    rc, out, err = tafel_lauf(
        capsys, "handgriffe-altbestand", "--liste", mit_offenem, "--ausfuehren"
    )
    assert rc == 0, err
    assert "804" in out + err, (out, err)
    assert j.abhaken_zustaende("804") == []
    assert j.stand() == vor_offenem


def test_bsp9_wiederherstellen(tmp_path, monkeypatch, capsys):
    j = altbestand_welt(monkeypatch)
    liste = liste_schreiben(tmp_path, LISTE)
    rc, _, err = tafel_lauf(
        capsys, "handgriffe-altbestand", "--liste", liste, "--ausfuehren"
    )
    assert rc == 0, err
    original = j.felder("801", 31)
    altes_ticket_vorher = json.dumps(j.tickets["801"], sort_keys=True)
    geschrieben = len(j.geschrieben)

    # Zeile 31 an #801 war doch relevant: neue Zeile an #867, am alten Ticket aendert sich nichts
    rc, out, err = tafel_lauf(
        capsys,
        "handgriff-wiederherstellen",
        "--ticket",
        "801",
        "--zeile",
        "31",
        "--ziel",
        "867",
    )
    assert rc == 0, err
    assert len(j.geschrieben) == geschrieben + 1
    wieder = [
        c
        for c in j.neue_handgriffe("867")
        if all(f in c["body"].splitlines() for f in original)
    ]
    assert len(wieder) == 1, wieder
    herkunft = [z for z in wieder[0]["body"].splitlines() if z.startswith("Herkunft:")]
    assert herkunft and "#801" in herkunft[0] and j.url("801", 31) in herkunft[0], (
        herkunft
    )
    assert json.dumps(j.tickets["801"], sort_keys=True) == altes_ticket_vorher, (
        "altes Ticket unveraendert"
    )
    assert MARKE in j.tickets["867"]["labels"]
    rc, out, err = tafel_lauf(capsys, "offen")
    assert rc == 0, err
    assert "Offen in der Abhak-Ansicht: 2" in out, (
        out
    )  # die Zeile von #803 und die wiederhergestellte
    assert out.count("Konto 31 pruefen") == 1, (
        out
    )  # die wiederhergestellte Zeile genau einmal

    # derselbe Aufruf nochmals: keine zweite Zeile (Annahme A6)
    stand = j.stand()
    rc, out, err = tafel_lauf(
        capsys,
        "handgriff-wiederherstellen",
        "--ticket",
        "801",
        "--zeile",
        "31",
        "--ziel",
        "867",
    )
    assert rc == 0, err
    assert len(j.geschrieben) == geschrieben + 1 and j.stand() == stand

    # geschlossenes Ziel: Abbruch, nichts geschrieben
    stand = j.stand()
    rc, out, err = tafel_lauf(
        capsys,
        "handgriff-wiederherstellen",
        "--ticket",
        "801",
        "--zeile",
        "31",
        "--ziel",
        "868",
    )
    assert rc not in (0, None), (out, err)
    assert len(j.geschrieben) == geschrieben + 1 and j.stand() == stand
