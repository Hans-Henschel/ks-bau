# -*- coding: utf-8 -*-
"""GL-31 Beispiel-Tests (SYS-PCLAST-01 GL-31, Ticket #4046, Stufe B0).

Je Abnahme-Beispiel des Bauplans
`_archive/vorhaben/BAUPLAN_SYS-PCLAST-01_GL-31.md`
(Abschnitt „Beispiele zur Abnahme") ein Test; der Name traegt die Beispiel-Nummer.
Die Tests pruefen das NEUE Verhalten (Weg 1: Fern-Start per `orca agent launch
--environment`, Rueckweg per Kommentar) und sind auf dem Stand vor dem Bau von
E1/E2 rot (Verify RED); Beispiel 7 ist Absicherung des Altbestands und gruen.

Handproben ohne automatischen Test (Kopf-Pflicht des Auftrags):
- Beispiel 8: Handprobe, kein Test, weil die Handgriff-Probe P1+P4 am echten Mini
  von Hans vor dem Bau gefuehrt wird (echter Fern-Start, Folgeauftrag per
  `orca agent send`, Lesen im Orca-Baum); ein Ersatz-Programm kann einen echten
  Fern-Start nicht ersetzen (Testgrenze unten), und ein automatischer Test haette
  eine echte Sitzung gestartet und etwas gesendet — verboten.
- Beispiel 1: der Anteil „steht weiter im Orca-Baum (Sichtpruefung Hans)“ ist
  Handprobe und wird durch keinen Test hier ersetzt; getestet ist der
  automatisierte Anteil (kein Orca-Auftrag, kein `worker-start`, kein Dispatch).
- Beispiel 4: der Weckruf des Herzschlags am Haupt-PC (Probe P3) ist Handprobe
  (erster echter Fern-Start); getestet sind die Steuerzeilen der Anlage und der
  Kommentar-Weg des Melders.

Testgrenzen: faengt — die Naht-Aufrufe (`agent launch`, `agent list`,
`chat rename`, `terminal`), die Ergebnis-Form der gemessenen Probe
(Sitzungs-Id unter `result.outcome.sessionId`), die Ausgabe-Zeilen
(`Folgeauftrag:`, `Sitzung:`, `Host:`, kein `Dispatch-Id`), die Steuerzeilen in
`Auftrag.md` (`Starter-Ticket:`, `Meldeweg: kommentar`/`worker`) und den
Meldeweg `kommentar` (Kommentar am Starter-Ticket statt `orchestration send`,
ohne Starter-Ticket Kommentar am eigenen Ticket mit „kein Weckruf“).
Faengt NICHT — ob der echte Mini die Sitzung als Chat startet und sie im
Orca-Baum des Haupt-PCs zeigt (P1/P4, Handgriff-Probe Hans vor dem Bau), ob der
Herzschlag am Haupt-PC den Kommentar vom Host zustellt (P3, erster echter
Fern-Start), und ob das echte Orca `agent send` an eine fertige Sitzung
zustellt (P4, Handgriff-Probe/Wiederholung bei der Abnahme).

Fixtures der Bauart `tests/test_orca_ticket.py` (Fern-Fixture FERN_ORCA_3202)
und `tests/test_nachzug.py` (Meldung-Welt): V4, nur die Systemgrenzen
Orca/gh ersetzt — kein echtes Orca, kein echter Host, kein echtes GitHub, kein
Netz, keine Sitzung gestartet, nichts gesendet.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
for _ordner in (str(REPO), str(REPO / "scripts")):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

from scripts import orca_ticket as ot  # noqa: E402
from scripts import set_schalter  # noqa: E402
import abnahme_sicht  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402
from test_orca_ticket import FakeAuf  # noqa: E402
from test_nachzug import FERTIG, Meldung  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Fern-Beispiele laufen als echte Kindprozesse (Ersatz-Orca an der "
                         "Naht ORCA_BEFEHL), um den Fern-Weg samt JSON-Schema der Probe echt zu pruefen.",
    zustaendig="ticket-4046 / GL31-E3",
)

# Der Anlage-Ordner, den das Ersatz-Terminal am Fern-Rechner meldet (Bauart FERN_ORCA_3202).
ORDNER_KLON = r"C:\ticket ordner\2700"

# Ergebnis-Form der gemessenen Probe (Ticket #4046, 2026-12-10):
# `orca agent launch --environment hans-mini ... --json` liefert die Sitzungs-Id
# unter `result.outcome.sessionId` — NICHT direkt unter `result` (Befund-Basis).
GL31_ORCA = r'''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
spur = Path(os.environ["GL31_SPUR"])
with spur.open("a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
modus = os.environ["GL31_MODUS"]
if args[:2] == ["agent", "installed"]:
    result = {"agents": [{"id": "claude", "name": "Claude", "default": True}]}
elif args[:2] == ["repo", "list"]:
    # #6080: Ziel-Code-Wahl liest beide Repo-Herkuenfte; Beispiel-Aussagen bleiben unveraendert.
    result = {"repos": [
        {"id": "alt", "path": "D:/test/alt", "gitRemoteIdentity":
         {"canonicalKey": "github.com/Hans-Henschel/kalter-stern"}},
        {"id": "bau", "path": "D:/test/bau", "gitRemoteIdentity":
         {"canonicalKey": "github.com/Hans-Henschel/ks-bau"}}]}
elif args[:2] == ["worktree", "list"]:
    eintrag = {"id": os.environ["GL31_STARTER_WT"], "path": "X:/anderswo",
               "branch": "refs/heads/ticket/872-mini"}
    result = {"worktrees": [eintrag], "truncated": False, "hostScope": {"omittedHostIds": []}}
elif args[:2] == ["terminal", "create"]:
    result = {"terminal": {"handle": "terminal-gl31"}}
elif args[:2] == ["terminal", "read"]:
    zaehler = Path(os.environ["GL31_ZAEHLER"])
    n = int(zaehler.read_text()) if zaehler.exists() else 0
    zaehler.write_text(str(n + 1))
    assert args[args.index("--cursor") + 1] == str(n)
    terminal = {"handle": "terminal-gl31", "status": "running", "nextCursor": str(n + 1),
                "latestCursor": str(n + 1)}
    terminal["tail"] = [] if n < 2 else [r"Ticket-Ordner: C:\ticket ordner\2700", "KS_AUF_ENDE 0"]
    result = {"terminal": terminal}
elif args[:2] == ["terminal", "close"]:
    result = {"close": {"handle": "terminal-gl31", "ptyKilled": True}}
elif args[:2] == ["agent", "launch"]:
    ergebnis = {"outcome": {"kind": "structured", "sessionId": "fern-1"},
                "worktreeId": "r1::C:/ks/Bau_System.worktrees/2700",
                "receipt": {"mode": "structured"}, "operationId": "op-gl31"}
    if modus == "ohne-id":
        ergebnis["outcome"] = {"kind": "structured"}   # sessionId fehlt (Beispiel 6)
    result = ergebnis
elif args[:2] == ["chat", "rename"]:
    result = {}
elif args[:2] == ["agent", "list"]:
    fern = {"orcaSessionId": "fern-1", "kind": "chat", "state": "working",
            "worktreeId": "r1::C:/ks/Bau_System.worktrees/2700"}
    starter = {"orcaSessionId": "sess-mini-1", "state": "working",
               "worktreeId": os.environ["GL31_STARTER_WT"]}
    result = {"agents": [starter, fern]}
elif args[:2] == ["orchestration", "worker-start"]:
    # Alt-Weg (heute); die Beispiele weisen sein Fehlen ueber die Spur nach.
    result = {"dispatchId": "dispatch-gl31", "state": "ready"}
else:
    sys.exit("Unerwarteter Aufruf: " + repr(args))
print(json.dumps({"ok": True, "result": result}))
'''


@pytest.fixture
def auf_welt(tmp_path, monkeypatch):
    return FakeAuf(tmp_path, monkeypatch)


@pytest.fixture
def keine_sichtbare_landung(monkeypatch):
    """W17-1: Git-Antwort der Abnahme ist 'keine sichtbare Landung', unabhaengig von einem ks-bau-Klon."""
    monkeypatch.setattr(abnahme_sicht, "_juengste_sichtbare", lambda git, nr: None)


@pytest.fixture
def fern_gl31(auf_welt, tmp_path, monkeypatch):
    """Fern-Weg am Haupt-PC: ORCA_BEFEHL zeigt auf das Ersatzprogramm, jede Spur-Zeile
    ist ein json-Array der Orca-Argumente (Bauart der Fern-Fixture `fern_3202`)."""
    programm = tmp_path / "gl31_orca.py"
    programm.write_text(GL31_ORCA, encoding="utf-8")
    spur = tmp_path / "gl31_spur.jsonl"
    monkeypatch.setenv("GL31_SPUR", str(spur))
    monkeypatch.setenv("GL31_ZAEHLER", str(tmp_path / "zaehler"))
    monkeypatch.setenv("GL31_MODUS", "ok")
    # Starter sitzt in Ticket-Ordner 872 (Vorbild starter_wt in FakeAuf); Beispiel 5 setzt
    # einen Nicht-Ticket-Pfad, damit `starter_nummer()` keine Nummer liefert.
    monkeypatch.setenv("GL31_STARTER_WT", "repo-uuid::" + set_schalter.TICKET_DACH + "872")
    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))

    def prozess(argv, cwd, erlaubt=(0,), **kw):
        # H6: Ersatz-Programm begrenzt (30 s) und ohne Terminal-Eingabe.
        p = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                           check=False, stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p

    monkeypatch.setattr(auf_welt, "prozess", prozess, raising=False)
    # V4: Nur die Prozessgrenze ist ersetzt; JSON-/Fehlerbehandlung bleibt echt (Naht.orca).
    monkeypatch.setattr(auf_welt, "orca", ot.Naht.orca.__get__(auf_welt))
    # V3: die Polling-Pause der Fern-Anlage an der Zeit-Naht ersetzt, keine reale Wartezeit.
    monkeypatch.setattr(ot.time, "sleep", lambda sekunden: None)
    return auf_welt, spur


def spur_aufrufe(spur):
    return [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines() if z.strip()]


def launchs(spur):
    return [c for c in spur_aufrufe(spur) if c[:2] == ["agent", "launch"]]


# --- Beispiel 1 -------------------------------------------------------------------------------

def test_gl31_beispiel_1_fertig_kein_orca_auftrag(fern_gl31, capsys):
    """Gegeben ein Ticket am Razer, wenn die Sitzung fertig meldet: kein Orca-Auftrag
    (kein `worker-start`, kein Dispatch) — der automatisierte Anteil; die Sichtpruefung
    „steht weiter im Orca-Baum“ ist Hans' Handprobe (Kopf)."""
    w, spur = fern_gl31
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    calls = spur_aufrufe(spur)
    assert not any(c[:2] == ["orchestration", "worker-start"] for c in calls)
    assert len(launchs(spur)) == 1
    capture = capsys.readouterr()
    assert "Dispatch-Id" not in capture.out + capture.err


# --- Beispiel 2 -------------------------------------------------------------------------------

def test_gl31_beispiel_2_folgeauftrag_zeile_agent_send(fern_gl31, capsys):
    """Gegeben die Sitzung ist fertig: der Folgeauftrag geht per `orca agent send
    --environment <host> orca_session_id:<id> "<Text>"`; der Start-Text nennt genau
    diesen Befehl mit eingesetzter Id und Host (der Versand selbst bleibt Probe P4)."""
    w, spur = fern_gl31
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    text = capture.out + capture.err
    zeilen = [z for z in text.splitlines() if z.startswith("Folgeauftrag:")]
    assert len(zeilen) == 1, text
    zeile = zeilen[0]
    assert zeile.startswith('Folgeauftrag: orca agent send --environment razer '
                            'orca_session_id:fern-1 "'), zeile
    assert zeile.endswith('"'), zeile
    assert "Sitzung: fern-1" in text and "Host: razer" in text


# --- Beispiel 3 -------------------------------------------------------------------------------

def test_gl31_beispiel_3_launch_aufruf_wie_haupt_pc(fern_gl31, capsys):
    """Gegeben `auf <nr> --rechner razer`, wenn der Start gelingt: derselbe Aufruf wie am
    Haupt-PC (`agent launch ... --surface chat --worktree path:<Ordner> --prompt ...`)
    plus `--environment razer`, ohne `--keep-open`, `--spec` und ohne Dispatch-Id."""
    w, spur = fern_gl31
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    starts = launchs(spur)
    assert len(starts) == 1
    launch = starts[0]
    for flag, wert in (("--environment", "razer"), ("--agent", "claude"), ("--surface", "chat"),
                       ("--worktree", "path:" + ORDNER_KLON)):
        assert launch[launch.index(flag) + 1] == wert
    assert launch[launch.index("--prompt") + 1] == ot.sitzungs_prompt(
        "ticket", "2700", w.issue["title"], ORDNER_KLON)
    assert "--keep-open" not in launch and "--spec" not in launch
    assert not any(c[:2] == ["orchestration", "worker-start"] for c in spur_aufrufe(spur))
    capture = capsys.readouterr()
    assert "Dispatch-Id" not in capture.out + capture.err


# --- Beispiel 4 -------------------------------------------------------------------------------

def test_gl31_beispiel_4_anlage_setzt_starter_ticket_und_meldeweg(auf_welt, monkeypatch, capsys):
    """Gegeben die Fern-Anlage am Host (der entfernte `auf --ohne-start`), wenn das
    Starter-Ticket bekannt ist: `Starter-Ticket: #872` und `Meldeweg: kommentar`, nie
    `Meldeweg: worker`. Ohne `--ohne-start` oder ohne `--starter` ist das Argument ein
    Argumentfehler (Exit 2). (Der Weckruf des Herzschlags bleibt Probe P3, Kopf.)"""
    w = auf_welt
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:starter-sitz",
                    "--starter-ticket", "872", "--ohne-start"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter: orca_session_id:starter-sitz\n" in text
    assert "\nStarter-Ticket: #872\n" in text
    assert "\nMeldeweg: kommentar\n" in text
    assert "Meldeweg: worker" not in text
    for argumente in (["--starter-ticket", "872"],
                      ["--ohne-start", "--starter-ticket", "872"],
                      ["--starter", "orca_session_id:starter-sitz", "--starter-ticket", "872"]):
        with pytest.raises(SystemExit) as exc:
            ot.main(["auf", "2700", *argumente], naht=w)
        assert exc.value.code == 2
        assert "--starter-ticket" in str(exc.value) or "starter-ticket" in str(exc.value)


@pytest.mark.usefixtures("keine_sichtbare_landung")
def test_gl31_beispiel_4_fertig_meldung_kommentar_am_starter_ticket(tmp_path, monkeypatch, capsys):
    """Gegeben die Fern-Sitzung hat FERTIG zu melden, wenn das Starter-Ticket bekannt ist:
    ein Kommentar `Übergabe von ticket-<nr> ... an ticket-<Starter>` am Starter-Ticket,
    ohne `orchestration send`; der zweite Lauf desselben Berichts sendet nicht mehr."""
    welt = Meldung(tmp_path, monkeypatch, starter="orca_session_id:starter-sitz")
    datei = welt.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8")
                     + "\nStarter-Ticket: #872\nMeldeweg: kommentar\n", encoding="utf-8")
    aus, err = welt.bericht(capsys, FERTIG)
    # #4403 F9: Starter-Ticket ohne Eltern-Aufruf
    assert aus == ""
    assert err == ""
    assert welt.sendungen() == []                     # kein orchestration send vom Host
    kommentare = [k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]
    assert len(kommentare) == 1 and kommentare[0][2] == "872"
    erste_zeile = kommentare[0][kommentare[0].index("--body") + 1].split("\n", 1)[0]
    assert erste_zeile.startswith("Übergabe von ticket-2678"), erste_zeile
    assert "an ticket-872" in erste_zeile, erste_zeile
    assert "Ergebnis: alles grün" in kommentare[0][kommentare[0].index("--body") + 1]
    welt.bericht(capsys, FERTIG)
    assert len([k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]) == 1
    assert welt.sendungen() == []


# --- Beispiel 5 -------------------------------------------------------------------------------

def test_gl31_beispiel_5_start_ohne_starter_ticket_laut(fern_gl31, monkeypatch, capsys):
    """Gegeben der Starter ist in keinem Ticket-Ordner, wenn das Fern-Ticket gestartet
    wird: der Start meldet das laut (kein Abbruch) und reicht kein `--starter-ticket`
    an den entfernten `auf` weiter."""
    w, spur = fern_gl31
    monkeypatch.setenv("GL31_STARTER_WT", "repo-uuid::X:/anderswo")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "Starter-Ticket" in capture.out + capture.err     # laut, nicht still
    create = [c for c in spur_aufrufe(spur) if c[:2] == ["terminal", "create"]][0]
    befehl = create[create.index("--command") + 1]
    assert "'--starter' 'orca_session_id:sess-mini-1' '--ohne-start'" in befehl
    assert "--starter-ticket" not in befehl
    assert len(launchs(spur)) == 1                          # Start selbst laeuft weiter


def test_gl31_beispiel_5_meldung_ohne_starter_ticket_kommentar_am_eigenen_ticket(
        tmp_path, monkeypatch, capsys):
    """Gegeben `Meldeweg: kommentar` ohne `Starter-Ticket:`-Zeile: ein Kommentar am
    eigenen Ticket mit dem Satz „kein Weckruf“, kein `orchestration send`."""
    welt = Meldung(tmp_path, monkeypatch, starter="orca_session_id:starter-sitz")
    datei = welt.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: kommentar\n",
                     encoding="utf-8")
    aus, err = welt.bericht(capsys, FERTIG)
    assert welt.sendungen() == []
    kommentare = [k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]
    assert len(kommentare) == 1 and kommentare[0][2] != "872"
    koerper = kommentare[0][kommentare[0].index("--body") + 1]
    assert "kein Weckruf" in koerper, koerper
    assert "Ergebnis: alles grün" in koerper
    assert "kein Weckruf" in aus + err or "kein Weckruf" in koerper


# --- Beispiel 6 -------------------------------------------------------------------------------

def test_gl31_beispiel_6_start_ohne_sitzungs_id_laut(fern_gl31, monkeypatch, capsys):
    """Gegeben die Antwort des Starts hat keine Sitzungs-Id (Probe-Form
    `result.outcome.sessionId` fehlt), wenn `auf` endet: „Start-Zustand unklar“ mit dem
    Hinweis auf `agent list --environment`, kein zweiter Start, kein rename."""
    w, spur = fern_gl31
    monkeypatch.setenv("GL31_MODUS", "ohne-id")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "Start-Zustand unklar" in capture.err
    assert "agent list --environment" in capture.err
    assert len(launchs(spur)) == 1                          # kein zweiter Start
    assert not any(c[:2] == ["chat", "rename"] for c in spur_aufrufe(spur))


# --- Beispiel 7 -------------------------------------------------------------------------------

@pytest.mark.usefixtures("keine_sichtbare_landung")
def test_gl31_beispiel_7_meldeweg_worker_altbestand_unveraendert(tmp_path, monkeypatch, capsys):
    """Gegeben ein Fern-Ticket mit `Meldeweg: worker`, wenn es FERTIG meldet: Beleg-Kommentar
    am eigenen Ticket wie bisher (Absicherung; der Zweig bleibt beim E2-Umbau unveraendert).
    Naechstliegender vorhandener Test: `test_3202_worker_beleg_statt_direktnachricht`
    (tests/test_nachzug.py) — faengt denselben Zustand heute; dieser Test bleibt als
    Beispiel-Abnahme des Altfalls stehen und waechlt den E2-Umbau, der den Zweig anfasst."""
    welt = Meldung(tmp_path, monkeypatch)
    datei = welt.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: worker\n", encoding="utf-8")
    aus, err = welt.bericht(capsys, FERTIG)
    assert aus == "" and err == ""
    assert welt.sendungen() == []
    kommentare = [k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]
    assert len(kommentare) == 1
    koerper = kommentare[0][kommentare[0].index("--body") + 1]
    assert koerper.startswith("Meldung als Worker-Bericht an den Planer (Beleg-Kopie)\n\n"), koerper
    assert "Ergebnis: alles grün" in koerper
    welt.bericht(capsys, FERTIG)                            # Merker: keine Doppelsendung
    assert len([k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]) == 1
    assert welt.sendungen() == []


# Beispiel 8: Handprobe, kein Test, weil die Handgriff-Probe P1+P4 am echten Mini von Hans
# vor dem Bau gefuehrt wird (echter Fern-Start, Folgeauftrag per `orca agent send`, Lesen
# im Orca-Baum) und ein automatischer Test eine echte Sitzung starten oder etwas senden
# muesste — verboten; P2/P3 folgen beim ersten echten Fern-Start nach dem Landen (Kopf).
