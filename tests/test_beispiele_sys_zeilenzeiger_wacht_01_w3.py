"""Beispiel-Tests SYS-ZEILENZEIGER-WACHT-01 W3 (Beispiel 1 -> E2/E3, Beispiel 2 -> E6/E3).

Geprueft wird nur ueber die Einstiegspunkte `ticket_sitzung._wieder_text(args, cwd)`
(= `wieder`), `ticket_sitzung._ersatz_landen(...)` und `ticket_sitzung._ersatz_kommentare(...)`
in einem Wegwerf-Repo unter `tmp_path`, das wie ein Ticket-Ordner liegt
(`<Dach>/<nr>`). Netz und GitHub sind Attrappen (`_wieder_ticket_lesen`, `_issue_kommentar`,
Starter- und Tafel-Zeile); `wieder` laeuft mit `kurz=True`, also ohne `git fetch`.
Das echte Repo bleibt unberuehrt.
"""
import os
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes git-Wegwerf-Repo (Commits, origin/main-Ref) fuer Alterszaehlung und Ersatz-Hinweis",
    zustaendig="ticket-3190",
)

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "scripts"))

import set_schalter
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

ZEITGRENZE_S = 60
IDENT = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
         "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}


def git(root, *args):
    return subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True, text=True,
                          encoding="utf-8", stdin=subprocess.DEVNULL, timeout=ZEITGRENZE_S,
                          env={**os.environ, **IDENT}, **verborgen_kwargs()).stdout.strip()


def commit(root, nachricht):
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", nachricht)
    return git(root, "rev-parse", "HEAD")


def plan_text(ticket, code=None, extra="", status="✅"):
    herkunft = f" · **Code-Stand:** `{code}`" if code else ""
    return (f"> ⬆ **Übersicht:** [Ticket](https://example.invalid/{ticket})\n\n"
            f"# BAUPLAN — Test {ticket}\n\n**Stand:** 2020-01-01{herkunft} · **Bearbeiter:** Test "
            f"· **Ticket:** #{ticket}{extra}\n\n## Hans-Übersicht\n\n"
            "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
            "|---|---|---|---|\n"
            f"| E1 | Ein Satz | muss | {status} |\n"
            "\n## EBENE B\n\nscripts/a.py\n")


@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    """Factory: legt `<Dach>/<nr>` als git-Repo an und lenkt das Ticket-Dach dorthin."""
    dach = tmp_path / "Bau_System.worktrees"
    dach.mkdir()
    text = str(dach).replace("\\", "/").rstrip("/")
    text = text.lower() if os.name == "nt" else os.path.realpath(text).replace("\\", "/")
    monkeypatch.setattr(set_schalter, "TICKET_DACH", text + "/")

    def neu(nr):
        root = dach / str(nr)
        root.mkdir()
        git(root, "init", "-q", "-b", "main")
        (root / "scripts").mkdir()
        (root / "scripts/a.py").write_text("a=0\n", encoding="utf-8")
        return root
    return neu


def rolle_eintragen(root):
    (root / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test.\n", encoding="utf-8")


def attrappen(monkeypatch, comments, kommentar_senke=None):
    """Netzfrei und uhrfrei: Ticket-Abruf, Starter-, Tafel-Zeile, ggf. Kommentar-Versand.

    `wieder` laeuft mit `kurz=True`; dort gilt das Zaehlbudget `PLAN_ZAEHL_BUDGET` (1,5 s). Auf
    langsamen Rechnern waere es erschoepft und die Zahl fremder Commits entfiele. Das Budget selbst
    prueft `test_w3_kopf_zustand` (Budget 0); diese Beispiele pruefen die Zahl, nicht die Uhr."""
    monkeypatch.setattr(ts, "PLAN_ZAEHL_BUDGET", 3600.0)
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: ({"body": "", "comments": list(comments)}, None))
    monkeypatch.setattr(ts, "_wieder_starter_zeile", lambda wurzel: "Starter: Attrappe")
    monkeypatch.setattr(ts, "_wieder_tafel_zeile", lambda *a: "Tafel: Attrappe")
    monkeypatch.setattr(ts, "_tafel_lesen_parallel", lambda kurz: (lambda: (None, "Attrappe")))
    if kommentar_senke is not None:
        monkeypatch.setattr(ts, "_issue_kommentar",
                            lambda nr, text, **kw: kommentar_senke.append((str(nr), text)) or True)


def wieder(root):
    return ts._wieder_text(Namespace(kurz=True), str(root))


def test_beispiel_1_neues_set_sieht_alter_und_heutigen_stand(ticket_ordner, monkeypatch):
    """Beispiel 1 (E2/E3): gebauter Plan + spaetere fremde Programmaenderung -> `wieder` zeigt
    Herkunft, Zustand (Ticket), die Zahl fremder Commits und den heutigen Stand am Ticket."""
    root = ticket_ordner(3190)
    basis = commit(root, "Basis")
    code = git(root, "rev-parse", "--short=9", "HEAD")
    pfad = root / (_REL_VORHABEN + "/test/3190-test/BAUPLAN_Test.md")
    pfad.parent.mkdir(parents=True)
    pfad.write_text(plan_text(3190, code=code), encoding="utf-8", newline="\n")
    commit(root, "Ticket #3190: Plan")
    git(root, "update-ref", "refs/remotes/origin/main", basis)
    (root / "scripts/a.py").write_text("a=1\n", encoding="utf-8")        # spaetere fremde Aenderung
    fremd = commit(root, "Ohne Ticketnummer: Programm geaendert")
    git(root, "update-ref", "refs/remotes/origin/main", fremd)
    rolle_eintragen(root)
    plan_vorher = pfad.read_bytes()
    comments = [
        {"author": {"login": "bauer"}, "createdAt": "2026-12-01T10:00:00Z",
         "body": "Stand: heutiger Stand am Ticket, Welle gebaut"},
        {"author": {"login": "bauer"}, "createdAt": "2026-12-01T11:00:00Z",
         "body": "Zustand: BAUPLAN_Test.md · gebaut"},
    ]
    attrappen(monkeypatch, comments)

    text = wieder(root)

    assert "Plan: BAUPLAN_Test.md" in text, text
    assert f"entstanden 2020-01-01 auf Code-Stand {code}" in text, text
    assert "Zustand (Ticket): gebaut" in text, text
    assert "1 fremde Commits an den genannten Dateien seither" in text, text
    assert "Hinweis, kein Gültigkeitsurteil" in text, text
    assert "heutiger Stand am Ticket" in text, text                       # Ticket-Stand wird mitgelesen
    assert pfad.read_bytes() == plan_vorher                               # `wieder` schreibt den Plan nie um


def test_beispiel_1_ohne_code_stand_steht_ungeprueft(ticket_ordner, monkeypatch):
    """Beispiel 1, Randfall E3: fehlt der Code-Stand im Kopf, steht laut `Gültigkeit ungeprüft`,
    und ohne Zustandszeile am Ticket `nicht gesetzt` (nichts wird erraten)."""
    root = ticket_ordner(3190)
    pfad = root / (_REL_VORHABEN + "/test/3190-test/BAUPLAN_Test.md")
    pfad.parent.mkdir(parents=True)
    pfad.write_text(plan_text(3190), encoding="utf-8", newline="\n")
    commit(root, "Ticket #3190: Plan")
    rolle_eintragen(root)
    attrappen(monkeypatch, [])

    text = wieder(root)

    assert "Gültigkeit ungeprüft" in text, text
    assert "Zustand (Ticket): nicht gesetzt" in text, text


def test_beispiel_2_ersatz_findet_man_am_alten_ohne_umschreiben(ticket_ordner, monkeypatch):
    """Beispiel 2 (E6/E3): Ersatzplan landet -> alter Plan traegt genau eine Hinweis-Zeile (Rest
    bytegleich, auch CRLF), das alte Ticket bekommt `ersetzt durch`, und `wieder` am alten Ticket zeigt es."""
    root = ticket_ordner(3189)
    basis = commit(root, "Basis")
    code = git(root, "rev-parse", "--short=9", "HEAD")
    ordner = root / (_REL_VORHABEN + "/test/3189-test")
    ordner.mkdir(parents=True)
    alt, neu = ordner / "BAUPLAN_Alt.md", ordner / "BAUPLAN_Neu.md"
    alt.write_bytes(plan_text(3189, code=code).replace("\n", "\r\n").encode("utf-8"))
    alt_rel, neu_rel = alt.relative_to(root).as_posix(), neu.relative_to(root).as_posix()
    neu_text = plan_text(3190, code=code, extra=f" · **Ersetzt:** `{alt_rel}`", status="📋")
    neu.write_text(neu_text, encoding="utf-8", newline="\n")
    commit(root, "Pläne")
    git(root, "update-ref", "refs/remotes/origin/main", basis)
    vorher = alt.read_bytes()
    stand = {"fremd": False, "papiere": {}, "plaene": {neu_rel: {"text": neu_text}}}

    auftraege = ts._ersatz_landen(root, "3190", stand)

    nachher = alt.read_bytes()
    assert b"**Ersetzt durch:**" in nachher and b"BAUPLAN_Neu.md" in nachher
    rest = b"".join(z for z in nachher.splitlines(keepends=True) if b"**Ersetzt durch:**" not in z)
    assert rest == vorher                                                 # alter Inhalt unveraendert
    assert neu.read_text(encoding="utf-8") == neu_text
    assert auftraege and auftraege[0][0] == 3189 and auftraege[0][1] == "BAUPLAN_Alt.md"

    gesendet = []
    attrappen(monkeypatch, [], gesendet)
    ts._ersatz_kommentare(auftraege)
    assert len(gesendet) == 1 and gesendet[0][0] == "3189", gesendet
    assert gesendet[0][1].startswith("Zustand: BAUPLAN_Alt.md · ersetzt durch "), gesendet
    assert "/blob/main/" in gesendet[0][1] and "BAUPLAN_Neu.md" in gesendet[0][1]

    # Jemand oeffnet den alten Plan: `wieder` am alten Ticket nennt den Ersatz.
    rolle_eintragen(root)
    attrappen(monkeypatch, [{"author": {"login": "bauer"}, "createdAt": "2026-12-02T10:00:00Z",
                             "body": gesendet[0][1]}])
    text = wieder(root)
    assert "Zustand (Ticket): ersetzt durch " in text, text
    assert "BAUPLAN_Neu.md" in text, text
