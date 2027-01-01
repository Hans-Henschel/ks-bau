"""Ticket #4403 (SYS-WORKER-01 Melde-Weg 2): Tests T1-T15 vor dem Bau (Test-Helfer, nicht der Bauer).

Zwei Fehler, ein Auftrag (Bauplan Fassung 8/9, Ebene B, Abschnitt "Testliste"; Fassung 9: `Starter-Ticket:` vor GitHub-Eltern):
  A  Ein Pruef-Lauf (`claude -p`, von einer anderen Sitzung als Unterprozess gestartet) meldet FERTIG-Rohtext
     als FORMFEHLER an den Starter; die Herkunfts-Sperre im Stop-Hook liest `derived-from` im Transcript.
  B  Empfaenger: zuerst die Zeile `Starter-Ticket:` (kein Eltern-Aufruf), ohne sie das GitHub-Eltern
     (`gh api repos/<repo>/issues/<nr>/parent`); `Meldeweg: worker` bleibt Beleg-Kopie am eigenen Ticket.

Black-box: echte Hook-Eingabe (JSON auf stdin) an `nachzug.main(["--bericht"])` bzw. `["--fuellstand", ...]`,
Temp-Ordner mit Auftrag.md, Transcript-Fixture, gh und orca nur als Stub (`KS_GH_BIN`, `KS_ORCA_BIN`); das
echte gh laeuft nie. T13 faelscht die Uhr (`nachzug._monotonic`) und die Prozess-Aufrufe (`subprocess.run`),
es gibt keine echten Schlafzeiten und keine Modellaufrufe.

Annahmen an den Bauer (Naehte, im Bericht genannt):
  - `nachzug._monotonic()` ist die einzige Uhr der Hook-Frist (steht schon so im Code).
  - Eltern-Lesen: `gh api repos/<repo>/issues/<nr>/parent`; Antwort-JSON mit `number` und `state`
    (`open`/`closed`); "kein Eltern" laut Bauplan: Exit 1, stdout-JSON `status "404"` und
    `message "No parent issue found"`.
  - Aufrufe der Hook-Logik an gh/orca/git laufen ueber `subprocess.run(..., timeout=...)` (wie heute).
"""
# Fassung 9 (#4403 Welle 2): T6, T7 und T11 umbenannt (Starter-Ticket vor GitHub-Eltern).
import datetime
import inspect
import io
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import abnahme_sicht
import nachzug

SID = "s-4403"
EIGENE_ID = "kind-sitzung-0001"
ELTERN_ID = "eltern-sitzung-0002"
REPO_NAME = "Hans-Henschel/kalter-stern"

FERTIG = "FERTIG: gebaut\nErgebnis: alles grün\nBefunde: keine\nBelege: https://github.com/o/r/pull/1"
# Rohtext eines Pruef-Laufs: Marke, aber ohne Pflichtzeilen Ergebnis/Befunde/Belege.
FERTIG_ROH = "FERTIG: Prüfung abgeschlossen, Urteil GO, keine Einwände."
FERTIG_OHNE_BELEG = "FERTIG: gebaut\nErgebnis: alles gruen\nBefunde: keine\nBelege:\n- nichts Dauerhaftes\n"

FAKE_ORCA = r'''
import json, os, sys
with open(os.environ["KS_FAKE_ORCA_SPUR"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\n")
'''

# gh-Stub: schreibt jeden Aufruf mit; `api .../parent` antwortet je nach KS_FAKE_GH_PARENT:
#   keins            Exit 1, stdout 404-JSON "No parent issue found", stderr "gh: No parent issue found (HTTP 404)"
#   eltern:<nr>[:<state>]   Exit 0, JSON mit number/state (Vorgabe state open)
#   netz             Exit 1, stdout leer, stderr Netzfehler
#   http500          Exit 1, stdout-JSON status "500"
#   kaputt           Exit 0, stdout kein JSON
FAKE_GH = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + r'''
import json, os
from _spur_datei import zeile_anhaengen
a = sys.argv[1:]
# AB-1: Kommentar kommt ueber die Standard-Eingabe; die Spur haelt ihn wie bisher hinter `--body`.
if a[-2:] == ["--body-file", "-"]:
    a[-2:] = ["--body", sys.stdin.buffer.read().decode("utf-8")]
# #5933: Vorabprobe ist eine Lesung, kein Versand in der Bestandsspur.
if a[:2] == ["issue", "view"] and a[-2:] == ["--json", "number,title,body,comments,labels,state"]:
    sys.stdout.write(json.dumps({"number": int(a[2]), "title": "Beispiel",
                                "body": "", "comments": [], "labels": [], "state": "OPEN"}))
    sys.exit(0)
zeile_anhaengen(os.environ["KS_FAKE_GH_SPUR"], json.dumps(a, ensure_ascii=False))
if a[:2] == ["repo", "view"]:
    sys.stdout.write(json.dumps({"nameWithOwner": "Hans-Henschel/kalter-stern"}))
    sys.exit(0)
# V-1: fehlende oertliche Planer-Zeile wird am eigenen Issue nachgelesen.
if a[:2] == ["issue", "view"] and a[-1] == "body":
    sys.stdout.write(json.dumps({"body": ""}))
    sys.exit(0)
if a[:2] == ["issue", "comment"]:
    if os.environ.get("KS_FAKE_GH_FEHLER"):
        sys.stderr.write(os.environ["KS_FAKE_GH_FEHLER"] + "\n")
        sys.exit(1)
    sys.stdout.write("https://github.com/Hans-Henschel/kalter-stern/issues/1#issuecomment-1")
    sys.exit(0)
if a[:1] == ["api"] and len(a) > 1 and a[1].endswith("/parent"):
    modus = os.environ.get("KS_FAKE_GH_PARENT", "keins")
    if modus == "keins":
        sys.stdout.write(json.dumps({"message": "No parent issue found",
                                     "documentation_url": "https://docs.github.com/rest/issues/issues#get-parent-issue",
                                     "status": "404"}))
        sys.stderr.write("gh: No parent issue found (HTTP 404)\n")
        sys.exit(1)
    if modus.startswith("eltern:"):
        teile = modus.split(":")
        sys.stdout.write(json.dumps({"number": int(teile[1]), "state": teile[2] if len(teile) > 2 else "open",
                                     "title": "Eltern"}))
        sys.exit(0)
    if modus == "netz":
        sys.stderr.write("gh: error connecting to api.github.com\n")
        sys.exit(1)
    if modus == "http500":
        sys.stdout.write(json.dumps({"message": "Server Error", "status": "500"}))
        sys.stderr.write("gh: Server Error (HTTP 500)\n")
        sys.exit(1)
    if modus == "kaputt":
        sys.stdout.write("<html>kein json")
        sys.exit(0)
sys.stderr.write("unerwartet: %r" % (a,))
sys.exit(2)
'''


# --- Fixtures ---------------------------------------------------------------------------------------------------

def transcript_schreiben(pfad, via=None, eltern=ELTERN_ID):
    """Transcript-Kopf in der echten Form (Messung A): Zeile 1 Modus, optional Zeile 2 `derived-from`, dann Verlauf."""
    zeilen = [{"type": "permission-mode", "permissionMode": "default", "sessionId": EIGENE_ID}]
    if via is not None:
        zeilen.append({"type": "derived-from", "v": 1, "sessions": [
            {"type": "claude_code_session", "id": eltern, "via": via, "started": EIGENE_ID}]})
    zeilen.append({"type": "user", "message": {"role": "user", "content": "Pruefe den Plan."}})
    zeilen.append({"type": "assistant", "message": {"role": "assistant", "content": "ok"}})
    pfad.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    return pfad


@pytest.fixture(autouse=True)
def keine_sichtbare_landung(monkeypatch):
    """W17-1: Git-Antwort der Abnahme ist 'keine sichtbare Landung', unabhaengig von einem ks-bau-Klon."""
    monkeypatch.setattr(abnahme_sicht, "_juengste_sichtbare", lambda git, nr: None)


def orca_db(appdata, chats=(), fruehere=(), version=2):
    """Wegwerf-Orca-Datenbank unter `<appdata>/orca/` in der echten Form (Schema gelesen 02.01.2027).

    `chats`: (Chat-Kennung, Gespraech oder None, Anbieter); `fruehere`: (Chat-Kennung, Anbieter, Gespraech)."""
    pfad = appdata / "orca" / "agent-session-domain.db"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.unlink(missing_ok=True)
    c = sqlite3.connect(pfad)
    c.execute("CREATE TABLE agent_session_records (session_id TEXT PRIMARY KEY, record_json TEXT NOT NULL, "
              "adopted_native_id TEXT GENERATED ALWAYS AS (CASE WHEN json_valid(record_json) THEN "
              "json_extract(record_json,'$.providerHandleChain[#-1].handle.sessionId') END) VIRTUAL)")
    c.execute("CREATE TABLE agent_session_past_conversations (session_id TEXT NOT NULL, provider TEXT NOT NULL, "
              "native_id TEXT NOT NULL, PRIMARY KEY (session_id, provider, native_id))")
    for chat, gespraech, anbieter in chats:
        kette = [] if gespraech is None else [{"handle": {"sessionId": gespraech}}]
        c.execute("INSERT INTO agent_session_records (session_id, record_json) VALUES (?, ?)",
                  (chat, json.dumps({"provider": anbieter, "providerHandleChain": kette})))
    c.executemany("INSERT INTO agent_session_past_conversations VALUES (?, ?, ?)", fruehere)
    c.execute("PRAGMA user_version = %d" % version)
    c.commit()
    c.close()
    return pfad


class Welt:
    """Ticket-Ordner `<nr>` mit Auftrag.md (Rolle Ticket-Sitzung), gh-/orca-Stub und Spur-Dateien."""

    def __init__(self, basis, monkeypatch, nr="2678", starter="orca_session_id:mini-1", starter_ticket=None,
                 meldeweg=None, parent="keins"):
        self.basis, self.monkeypatch, self.nr = basis, monkeypatch, nr
        self.ordner = basis / nr
        self.ordner.mkdir(parents=True)
        text = "## Rolle\nTicket-Sitzung: x\n\n## Erster Schritt\nx\n"
        if starter is not None:
            text += f"\nStarter: {starter}\n"
        if starter_ticket is not None:
            text += f"Starter-Ticket: #{starter_ticket}\n"
        if meldeweg is not None:
            text += f"Meldeweg: {meldeweg}\n"
        self.auftrag = self.ordner / "Auftrag.md"
        self.auftrag.write_text(text, encoding="utf-8")
        self.auftrag_text = text
        (basis / "fake_orca.py").write_text(FAKE_ORCA, encoding="utf-8")
        (basis / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
        self.orca_spur, self.gh_spur = basis / "orca_spur.jsonl", basis / "gh_spur.jsonl"
        monkeypatch.setenv("KS_ORCA_BIN", json.dumps([sys.executable, str(basis / "fake_orca.py")]))
        monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(basis / "fake_gh.py")]))
        monkeypatch.setenv("KS_FAKE_ORCA_SPUR", str(self.orca_spur))
        monkeypatch.setenv("KS_FAKE_GH_SPUR", str(self.gh_spur))
        monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(basis / "merk"))
        monkeypatch.setenv("KS_FAKE_GH_PARENT", parent)
        monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
        monkeypatch.delenv("KS_FAKE_GH_FEHLER", raising=False)
        monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)   # kein Absender-Stempel, kein Nachfolge-Merker
        for marke in ("KS_AGY_PRUEFER", "KS_OC_SITZUNG_ART", "KS_HAKEN_WERKZEUG"):
            monkeypatch.delenv(marke, raising=False)
        self.appdata = basis / "appdata"                 # nie die echte Orca-Datenbank
        monkeypatch.setenv("APPDATA", str(self.appdata))
        orca_db(self.appdata)

    def parent(self, modus):
        self.monkeypatch.setenv("KS_FAKE_GH_PARENT", modus)

    def lauf(self, argv, daten):
        """Echter Eintritt `nachzug.main(argv)` mit der Hook-Eingabe auf stdin."""
        roh = json.dumps(daten).encode("utf-8")

        class Stdin:
            buffer = io.BytesIO(roh)

            def isatty(self):
                return False

        self.monkeypatch.setattr(sys, "stdin", Stdin())
        assert nachzug.main(argv) == 0

    def hook(self, capsys, text, *, transcript=None, aktiv=False, **extra):
        daten = {"cwd": str(self.ordner), "session_id": SID, "last_assistant_message": text}
        if transcript is not None:
            daten["transcript_path"] = str(transcript)
        if aktiv:
            daten["stop_hook_active"] = True
        daten.update(extra)
        self.lauf(["--bericht"], daten)
        aus = capsys.readouterr()
        return aus.out, aus.err

    def _spur(self, pfad):
        if not pfad.exists():
            return []
        return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]

    def sendungen(self):
        return self._spur(self.orca_spur)

    def kommentare(self):
        """Alle `gh issue comment`-Aufrufe (Argumentliste)."""
        return [k for k in self._spur(self.gh_spur) if k[:2] == ["issue", "comment"]]

    def komm_nrs(self):
        return [k[2] for k in self.kommentare()]

    def komm_text(self, nr):
        """Der Melde-Kommentar an #nr (ohne den Auto-Stand, den prueft `auto_stand_pruefen` getrennt)."""
        texte = [k[k.index("--body") + 1] for k in self.kommentare() if k[2] == nr
                 and not k[k.index("--body") + 1].startswith("## Stand ")]
        assert len(texte) == 1, f"erwartet genau einen Kommentar an #{nr}, gefunden {len(texte)}"
        return texte[0]

    def auto_staende(self):
        """Alle Kommentare mit Stand-Kopf (Nummer, Text), egal an welchem Ticket."""
        return [(k[2], k[k.index("--body") + 1]) for k in self.kommentare()
                if k[k.index("--body") + 1].startswith("## Stand ")]

    def auto_stand_pruefen(self):
        """#5107 E1: bei FERTIG genau ein Auto-Stand am EIGENEN Ticket, mit Kopf und Quellzeile woertlich."""
        staende = self.auto_staende()
        assert len(staende) == 1, f"erwartet genau einen Auto-Stand, gefunden {len(staende)}"
        nr, text = staende[0]
        assert nr == self.nr                                        # eigenes Ticket, nicht Starter/Eltern
        assert _kopf(text) == f"## Stand {datetime.date.today().isoformat()} (ticket-{self.nr}) — fertig gemeldet"
        assert "Quelle: FERTIG-Meldung (nachzug)" in text.split("\n")
        return text

    def eltern_lesungen(self):
        return [k for k in self._spur(self.gh_spur) if k[:1] == ["api"] and k[1].endswith("/parent")]


def _kopf(text):
    return text.split("\n", 1)[0]


def _block(out):
    """stdout als Block-JSON oder None."""
    if not out.strip():
        return None
    antwort = json.loads(out)
    return antwort if antwort.get("decision") == "block" else None


# --- Ursache A: Herkunfts-Sperre (T1-T5) --------------------------------------------------------------------------

@pytest.mark.parametrize("text", [FERTIG_ROH, FERTIG], ids=["roh", "mit_pflichtzeilen"])
def test_t1_kindlauf_meldet_nichts(tmp_path, monkeypatch, capsys, text):
    # T1 | Bauplan § Testliste (Kind-Transcript derived-from/subprocess, FERTIG, 2. Durchlauf) / Beispiel 1 |
    #   „gibt es keinen Kommentar, keinen Neuschreib-Auftrag und keine Orca-Nachricht; nur eine Protokollzeile nennt den Grund.“
    # Faengt: Pruefer-Rohtext wird als FORMFEHLER gemeldet (Starter-Ticket #3023 bekaeme sonst den Kommentar).
    welt = Welt(tmp_path, monkeypatch, starter_ticket="3023")
    kind = transcript_schreiben(tmp_path / "kind.jsonl", via="subprocess")
    out1, err1 = welt.hook(capsys, text, transcript=kind)
    out2, err2 = welt.hook(capsys, text, transcript=kind, aktiv=True)
    assert out1 == "" and out2 == ""                              # kein Neuschreib-Auftrag
    assert welt.kommentare() == [] and welt.sendungen() == []     # kein Kommentar, keine Orca-Nachricht
    assert welt.auto_staende() == []                              # Kindlauf: auch kein Auto-Stand (E1)
    for err in (err1, err2):
        assert f"Kindlauf, abgeleitet von {ELTERN_ID}: keine Meldung" in err


def test_t2_kindlauf_erster_durchlauf_kein_block(tmp_path, monkeypatch, capsys):
    # T2 | Bauplan § Testliste (wie T1, 1. Durchlauf: kein Block in stdout) / Beispiel 1 |
    #   „keinen Neuschreib-Auftrag“
    # Faengt: das Kind bekommt „Schreibe die Antwort neu“.
    welt = Welt(tmp_path, monkeypatch)
    kind = transcript_schreiben(tmp_path / "kind.jsonl", via="subprocess")
    out, err = welt.hook(capsys, FERTIG_ROH, transcript=kind)
    assert out == "" and _block(out) is None
    assert "Schreibe die Antwort neu" not in out + err
    assert "Kindlauf" in err


def test_t3_haupt_sitzung_meldet_weiter(tmp_path, monkeypatch, capsys):
    # T3 | Bauplan § Testliste (Haupt-Transcript ohne Eintrag, gueltiges FERTIG: ein Kommentar) |
    #   „Sperre schluckt echte Meldung“ (Absicherung, gruen auf dem alten Stand)
    welt = Welt(tmp_path, monkeypatch, starter_ticket="872")
    haupt = transcript_schreiben(tmp_path / "haupt.jsonl", via=None)
    out, err = welt.hook(capsys, FERTIG, transcript=haupt)
    assert out == ""
    assert welt.komm_nrs() == ["872", "2678"] and welt.sendungen() == []   # Meldung am Starter + Auto-Stand (E1)
    welt.auto_stand_pruefen()
    assert "Kindlauf" not in err


def test_t4a_ohne_transcript_pfad_wie_heute_ohne_zeile(tmp_path, monkeypatch, capsys):
    # T4a | Bauplan § Testliste (Hook-Eingabe ohne Feld transcript_path: Verhalten wie heute, keine Protokollzeile) |
    #   „Fail-open Fall (a)“ (Absicherung, gruen auf dem alten Stand)
    welt = Welt(tmp_path, monkeypatch)                            # Orca-Weg (Starter:), kein Eltern
    out, err = welt.hook(capsys, FERTIG)                          # kein transcript_path
    assert out == "" and err == ""
    ruf, = welt.sendungen()
    assert ruf[:2] == ["orchestration", "send"]
    assert welt.komm_nrs() == ["2678"]                            # kein Melde-Kommentar; nur der Auto-Stand (E1)
    welt.auto_stand_pruefen()


@pytest.mark.parametrize("zustand", ["fehlt", "kaputt", "leer"])
def test_t4b_transcript_nicht_lesbar_wie_heute_mit_zeile(tmp_path, monkeypatch, capsys, zustand):
    # T4b | Bauplan § Testliste (Feld gesetzt, Datei fehlt, kaputt oder leer (0 Byte): wie heute, Zeile „Herkunft nicht lesbar“) |
    #   „Fail-open Fall (b)“
    welt = Welt(tmp_path, monkeypatch)
    pfad = tmp_path / "weg.jsonl"
    if zustand == "kaputt":
        pfad.write_text("das ist kein json\n{\"type\": \"derived-from\", \n", encoding="utf-8")
    elif zustand == "leer":
        pfad.write_bytes(b"")                                       # gesetzter Pfad, 0 Byte: keine Herkunft lesbar
    out, err = welt.hook(capsys, FERTIG, transcript=pfad)
    assert out == ""
    assert len(welt.sendungen()) == 1                               # Meldung geht wie heute hinaus
    assert welt.komm_nrs() == ["2678"]                              # kein Melde-Kommentar; nur der Auto-Stand (E1)
    welt.auto_stand_pruefen()
    assert "Herkunft nicht lesbar" in err


@pytest.mark.parametrize("via", ["clear", "launch"])
def test_t5_echte_sitzung_nach_clear_meldet_weiter(tmp_path, monkeypatch, capsys, via):
    # T5 | Bauplan § Testliste (Eintrag mit via clear oder launch: meldet weiter) / Beispiel 6 (Gegenseite) |
    #   „so dass ihr echtes FERTIG wird gemeldet“ (Beispiel 6: „enthält es keinen derived-from-Eintrag, und ihr echtes FERTIG wird gemeldet“)
    # Faengt: Sperre zu breit (schweigt jede Sitzung mit derived-from, nicht nur subprocess).
    welt = Welt(tmp_path, monkeypatch)
    echt = transcript_schreiben(tmp_path / "echt.jsonl", via=via)
    out, err = welt.hook(capsys, FERTIG, transcript=echt)
    assert out == "" and "Kindlauf" not in err
    assert len(welt.sendungen()) == 1


# --- Ursache B: Empfaenger (T6-T12) -------------------------------------------------------------------------------

def test_t6_starter_ticket_gewinnt_gegen_eltern(tmp_path, monkeypatch, capsys):
    # T6 | Bauplan § Testliste T6 (Fassung 9: Eltern 1321, Starter-Ticket 3023, Ticket 3517: Kommentar an 3023) / Beispiel 4 |
    #   „dann geht der Kommentar an #3023“ (Auftrag.md bleibt unveraendert)
    # Faengt: Eltern ueberstimmt die Starter-Zeile (#3517 -> #1321).
    welt = Welt(tmp_path, monkeypatch, nr="3517", starter_ticket="3023", parent="eltern:1321")
    out, err = welt.hook(capsys, FERTIG)
    assert err == ""                                              # Erfolg: keine Protokollzeile
    assert out == ""
    assert welt.komm_nrs() == ["3023", "3517"] and welt.sendungen() == []   # Meldung an 3023 + Auto-Stand am eigenen 3517
    kopf = _kopf(welt.komm_text("3023"))
    assert kopf.startswith("Übergabe von ticket-3517 (") and "an ticket-3023: FERTIG" in kopf, kopf
    welt.auto_stand_pruefen()
    assert welt.auftrag.read_text(encoding="utf-8") == welt.auftrag_text      # Auftrag.md unveraendert


def test_t7_starter_ticket_ohne_eltern_leise_ohne_zusatz(tmp_path, monkeypatch, capsys):
    # T7 | Bauplan § Testliste T7 (Fassung 9: Starter-Ticket 3023, GitHub-Eltern unbekannt 404: Kommentar an 3023, Kopf ohne „kein GitHub-Eltern“, keine Protokollzeile) / Beispiel 3 |
    #   „ohne Zusatz „kein GitHub-Eltern“ und ohne Protokollzeile“
    # Faengt: Hinweis-Zusatz und Eltern-Aufruf im Normalweg.
    welt = Welt(tmp_path, monkeypatch, starter_ticket="3023", parent="keins")
    _, err = welt.hook(capsys, FERTIG)
    assert welt.komm_nrs() == ["3023", "2678"] and welt.sendungen() == []   # Meldung + Auto-Stand (E1)
    welt.auto_stand_pruefen()
    assert "kein GitHub-Eltern" not in _kopf(welt.komm_text("3023"))
    assert "kein GitHub-Eltern" not in err and err == ""                       # keine Protokollzeile
    assert welt.eltern_lesungen() == []


def test_t8_kein_eltern_nur_starter_orca_nachricht_wie_heute(tmp_path, monkeypatch, capsys):
    # T8 | Bauplan § Testliste (kein Eltern 404, kein Starter-Ticket, aber Starter: Orca-Nachricht wie heute) / Beispiel 3b |
    #   „geht die Meldung wie heute als Orca-Nachricht an die Starter-Sitzung; es entsteht kein Kommentar.“
    # Faengt: Rueckfall-Zweig (b) kaputt (Absicherung, gruen auf dem alten Stand).
    welt = Welt(tmp_path, monkeypatch, parent="keins")
    haupt = transcript_schreiben(tmp_path / "haupt.jsonl")
    out, err = welt.hook(capsys, FERTIG, transcript=haupt)
    assert out == "" and err == ""
    ruf, = welt.sendungen()
    assert ruf[ruf.index("--to") + 1] == "orca_session_id:mini-1"
    assert ruf[ruf.index("--subject") + 1] == "FERTIG ticket-2678 — Meldung, keine Antwort nötig"
    assert welt.komm_nrs() == ["2678"]                            # kein Melde-Kommentar; nur der Auto-Stand (E1)
    welt.auto_stand_pruefen()


def test_t8b_meldeweg_kommentar_ohne_eltern_und_ohne_starter_ticket(tmp_path, monkeypatch, capsys):
    # T8b | Bauplan § Testliste (Meldeweg: kommentar ohne Starter-Ticket und ohne Eltern: eigenes Ticket, „kein Weckruf“) |
    #   Bestand `test_meldung_kommentar_ohne_starter_ticket_laut` (Absicherung, gruen auf dem alten Stand)
    welt = Welt(tmp_path, monkeypatch, meldeweg="kommentar", parent="keins")
    out, err = welt.hook(capsys, FERTIG)
    assert welt.sendungen() == []
    assert welt.komm_nrs() == ["2678", "2678"]                    # Melde-Kommentar + Auto-Stand (E1), beide am eigenen Ticket
    welt.auto_stand_pruefen()
    assert "kein Weckruf: Starter-Ticket unbekannt" in welt.komm_text("2678")
    assert "kein Weckruf" in out + err


@pytest.mark.parametrize("modus", ["netz", "http500", "kaputt"])
def test_t9_lesefehler_ersten_durchlauf_block_kein_starter(tmp_path, monkeypatch, capsys, modus):
    # T9 | Bauplan § Testliste (gh-Fehler beim Eltern-Lesen, Starter 3023: 1. Durchlauf Block ohne Kommentar am Starter) / Beispiel 5 |
    #   „geht im ersten Durchlauf nichts an den Starter und der Stop wird einmal mit Grund geblockt“
    # Faengt: Lesefehler fuehrt zum Starter-Rueckfall (Beispiel 4: Starter #3023, Eltern #1321).
    # Fassung 9: ohne `Starter-Ticket:` (nur `Starter:`); mit Starter-Zeile wird nichts gelesen (T16b).
    welt = Welt(tmp_path, monkeypatch, parent=modus)
    out, _ = welt.hook(capsys, FERTIG)
    block = _block(out)
    assert block is not None, f"erwartet einen Block, stdout={out!r}"
    assert "Eltern-Ticket nicht lesbar" in block["reason"] and "noch nicht zugestellt" in block["reason"]
    assert welt.kommentare() == [] and welt.sendungen() == []
    assert welt.auto_staende() == []                              # nicht zugestellt: kein Auto-Stand (E1)


def test_t9b_lesefehler_zweiter_durchlauf_eigenes_ticket_mit_hinweis(tmp_path, monkeypatch, capsys):
    # T9b | Bauplan § Testliste (wie T9, 2. Durchlauf scheitert erneut: Kommentar am eigenen Ticket mit Hinweis-Zeile, keiner am Starter) / Beispiel 5 |
    #   „liest auch der zweite Durchlauf nicht, steht die Meldung als Kommentar am eigenen Ticket mit Hinweis-Zeile, am Starter-Ticket entsteht kein Kommentar.“
    # Faengt: falscher Empfaenger bei Lesefehler.
    welt = Welt(tmp_path, monkeypatch, parent="netz")             # Fassung 9: ohne `Starter-Ticket:`
    out1, _ = welt.hook(capsys, FERTIG)
    assert _block(out1) is not None
    out2, err2 = welt.hook(capsys, FERTIG, aktiv=True)
    assert _block(out2) is None                                   # kein zweiter Block (Schleifen-Schutz)
    assert welt.komm_nrs() == ["2678"] and welt.sendungen() == []
    body = welt.komm_text("2678")
    assert "Ergebnis: alles grün" in body                         # die Meldung selbst steht da
    assert "Eltern" in body and "nicht lesbar" in body            # Hinweis-Zeile
    assert "Eltern" in err2                                       # Protokollzeile
    assert welt.auto_staende() == []                              # Zustellung gescheitert (Ausweg-Kommentar): kein Auto-Stand (E1)


def test_t9c_lesefehler_zweiter_durchlauf_gelingt_kommentar_am_eltern(tmp_path, monkeypatch, capsys):
    # T9c | Bauplan § Testliste (wie T9, 2. Durchlauf liest erfolgreich: Kommentar am Eltern) / Beispiel 5 |
    #   „geht im ersten Durchlauf nichts an den Starter“ (zweiter Durchlauf liest erneut)
    welt = Welt(tmp_path, monkeypatch, parent="netz")             # Fassung 9: ohne `Starter-Ticket:`
    out1, _ = welt.hook(capsys, FERTIG)
    assert _block(out1) is not None and welt.kommentare() == []
    welt.parent("eltern:1321")
    out2, _ = welt.hook(capsys, FERTIG, aktiv=True)
    assert _block(out2) is None
    assert welt.komm_nrs() == ["1321", "2678"] and welt.sendungen() == []   # Meldung am Eltern + Auto-Stand (E1)
    welt.auto_stand_pruefen()


def test_t10_eltern_geschlossen_kommentar_mit_hinweis(tmp_path, monkeypatch, capsys):
    # T10 | Bauplan § Testliste (Eltern geschlossen: Kommentar mit Hinweis) | Entscheid B 1.: „Eltern #n geschlossen, kein Weckruf“
    # Faengt: fehlender Hinweis.
    welt = Welt(tmp_path, monkeypatch, parent="eltern:1321:closed")
    welt.hook(capsys, FERTIG)
    assert welt.komm_nrs() == ["1321", "2678"]                    # Meldung am Eltern + Auto-Stand (E1)
    welt.auto_stand_pruefen()
    assert "Eltern #1321 geschlossen, kein Weckruf" in _kopf(welt.komm_text("1321"))


def test_t11_formfehler_weg_starter_ticket_vor_eltern(tmp_path, monkeypatch, capsys):
    # T11 | Bauplan § Testliste T11 (Fassung 9: Formfehler-Weg, Ticket 4329, Starter-Ticket 3023, Eltern 3548: Kommentar an 3023) | Beispiel 4 „dann geht der Kommentar an #3023“
    # Faengt: Formfehler-Weg waehlt anders als der Bericht-Weg.
    welt = Welt(tmp_path, monkeypatch, nr="4329", starter_ticket="3023", parent="eltern:3548")
    _, _ = welt.hook(capsys, FERTIG_OHNE_BELEG, aktiv=True)
    assert welt.komm_nrs() == ["3023"] and welt.sendungen() == []
    assert _kopf(welt.komm_text("3023")).startswith("Übergabe von ticket-4329 (")
    assert welt.eltern_lesungen() == []


def test_t11b_formfehler_eltern_ohne_starter(tmp_path, monkeypatch, capsys):
    # T11b | Bauplan § Testliste T11b (Formfehler-Weg, Ticket 4329 ohne Starter-Ticket, Eltern 3548: Kommentar an 3548) |
    #   „Kommentar an 3548“
    # Faengt: Eltern-Ersatzweg im Formfehler-Weg bricht durch die Umstellung.
    welt = Welt(tmp_path, monkeypatch, nr="4329", parent="eltern:3548")
    assert "Starter-Ticket" not in welt.auftrag.read_text(encoding="utf-8")
    _, _ = welt.hook(capsys, FERTIG_OHNE_BELEG, aktiv=True)
    assert welt.komm_nrs() == ["3548"] and welt.sendungen() == []
    assert _kopf(welt.komm_text("3548")).startswith("Übergabe von ticket-4329 (")


def test_t12_eltern_ohne_starter_zeile_kommentar_statt_orca(tmp_path, monkeypatch, capsys):
    # T12 | Bauplan § Testliste (Ticket mit Eltern, ohne Starter-Zeile: Kommentar-Weg statt Orca-Nachricht) / Beispiel 2 |
    #   „entsteht genau ein Kommentar am GitHub-Eltern-Ticket mit dem Kopf „Übergabe von ticket-<nr> … an ticket-<Eltern>“.“
    # Faengt: falscher Meldeweg (Orca-Nachricht an die Starter-Sitzung trotz Eltern).
    welt = Welt(tmp_path, monkeypatch, starter=None, parent="eltern:1321")   # weder `Starter:` noch `Starter-Ticket:`
    assert "Starter" not in welt.auftrag.read_text(encoding="utf-8")        # Fall wirklich hergestellt
    haupt = transcript_schreiben(tmp_path / "haupt.jsonl")
    out, err = welt.hook(capsys, FERTIG, transcript=haupt)
    assert err == ""                                              # Erfolg: keine Protokollzeile
    assert out == ""
    assert welt.komm_nrs() == ["1321", "2678"] and welt.sendungen() == []   # Meldung am Eltern + Auto-Stand (E1)
    kopf = _kopf(welt.komm_text("1321"))
    assert kopf.startswith("Übergabe von ticket-2678 (") and "an ticket-1321: FERTIG" in kopf, kopf
    welt.auto_stand_pruefen()


# --- Fuellstand-Pfad: Herkunfts-Sperre (T14) ----------------------------------------------------------------------

def _fuellstand_argv(ordner, prozent=70, gemessen=1000.0):
    return ["--fuellstand", "--werkzeug", "opencode", "--sitzung", SID, "--cwd", str(ordner),
            "--prozent", str(prozent), "--tokens", str(prozent * 10), "--fenster", "1000",
            "--gemessen", str(gemessen)]


@pytest.mark.parametrize("herkunft,erwartet", [("kind", 0), ("haupt", 1)])
def test_t14_fuellstand_meldung_kindlauf_schweigt(tmp_path, monkeypatch, capsys, herkunft, erwartet):
    # T14 | Bauplan § Testliste (Fuellstand-Meldung eines Kindlaufs: kein Kommentar; Haupt-Transcript: Kommentar wie bisher) |
    #   „Füllstand-Fehlmeldung eines Prüf-Laufs“ (E3: „Prüf-Läufe lösen keine Meldung aus“ auch bei Füllstand-Kommentaren)
    welt = Welt(tmp_path, monkeypatch, starter_ticket="872", parent="keins")
    monkeypatch.setattr(nachzug, "_h7_lesen", lambda nr, zeit: ("aus", None))   # keine echte Tafel-/gh-Lesung
    transcript = transcript_schreiben(tmp_path / "t.jsonl", via="subprocess" if herkunft == "kind" else None)
    welt.lauf(_fuellstand_argv(welt.ordner), {"transcript_path": str(transcript)})
    capsys.readouterr()
    assert len(welt.kommentare()) == erwartet and welt.sendungen() == []
    if herkunft == "haupt":
        assert welt.komm_nrs() == ["872"]


def test_t12b_fuellstand_eltern_ohne_starter(tmp_path, monkeypatch, capsys):
    # T12b | Bauplan § Testliste (Eltern, ohne Starter-Zeile, Fuellstand ueber der Halteschwelle) / Beispiel 2 |
    #   „entsteht genau ein Kommentar am GitHub-Eltern-Ticket mit dem Kopf „Übergabe von ticket-<nr> … an ticket-<Eltern>“.“
    # Faengt: Fuellstand-Meldung erreicht das Eltern nicht, wenn die Auftrag.md keine `Starter:`-Zeile hat.
    welt = Welt(tmp_path, monkeypatch, starter=None, parent="eltern:1321")
    assert "Starter" not in welt.auftrag.read_text(encoding="utf-8")
    monkeypatch.setattr(nachzug, "_h7_lesen", lambda nr, zeit: ("aus", None))   # keine echte Tafel-/gh-Lesung
    transcript = transcript_schreiben(tmp_path / "t.jsonl")
    welt.lauf(_fuellstand_argv(welt.ordner), {"transcript_path": str(transcript)})
    capsys.readouterr()
    assert welt.komm_nrs() == ["1321"] and welt.sendungen() == []


# --- Signatur-Sicherung (T15) -------------------------------------------------------------------------------------

def test_t15_kommentar_meldeweg_ohne_eltern_wie_vorher(tmp_path, monkeypatch):
    # T15 | Bauplan § Testliste (Praedikat `_kommentar_meldeweg(ordner, weg)` ohne `eltern` verhaelt sich wie vorher; Konsument orca_ticket.py) |
    #   „Signatur-Bruch“ (Absicherung, gruen auf dem alten Stand)
    teile = list(inspect.signature(nachzug._kommentar_meldeweg).parameters.values())
    assert [p.name for p in teile[:2]] == ["ordner", "weg"]
    assert all(p.default is not inspect.Parameter.empty for p in teile[2:])   # jeder Zusatz hat einen Vorgabewert
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = Welt(tmp_path / "a", monkeypatch, starter_ticket="872")
    b = Welt(tmp_path / "b", monkeypatch)
    assert nachzug._kommentar_meldeweg(a.ordner, None) is True        # Starter-Ticket bekannt
    assert nachzug._kommentar_meldeweg(b.ordner, "kommentar") is True
    assert nachzug._kommentar_meldeweg(b.ordner, None) is False       # weder Eltern-Wert noch Starter-Ticket


# --- Zeitbudget (T13): gefaelschte Uhr, keine echten Schlafzeiten -----------------------------------------------

class Takt:
    """Gefaelschte Uhr plus gefaelschte Prozess-Aufrufe (gh, orca, git). Jeder Aufruf kostet `dauer` Sekunden,
    hoechstens aber seine Zeitgrenze `timeout`; laeuft er laenger, wirft er `TimeoutExpired` wie `subprocess.run`.
    `verbrauch()` ist der Frist-Konsum der Hook-Logik (Bauplan: <= 9 s), nicht die Wandzeit."""

    START = 1000.0

    def __init__(self, welt, monkeypatch):
        self.welt, self.t = welt, self.START
        self.start = self.t
        self.aufrufe = []                    # (art, argumente, timeout)
        self.dauer = {"planer": 0.66, "eltern": 0.66, "kommentar": 0.66, "orca": 0.5, "git": 0.1}
        self.eltern = None                   # None: wie `Welt(parent=...)` (KS_FAKE_GH_PARENT); sonst ("keins",) | ("eltern", nr, state)
        self.kommentar_fehler = 0            # die ersten n Kommentar-Aufrufe scheitern (Exit 1)
        self.git_blob = {}                   # Pfad -> True (blob) / False
        self.sprung_restfrist = None         # nach der h7-Lesung springt die Uhr auf Restfrist = Wert
        self.h7_dauer, self.sperre_dauer = 4.0, 0.0
        self.sperre_timeouts, self.h7_zeiten = [], []
        takt = self

        def run(befehl, *args, timeout=None, **kw):
            return takt._run(befehl, timeout)

        def h7(nr, zeit):
            takt.h7_zeiten.append(zeit)
            if zeit <= 0:
                return None, "Zeitgrenze erreicht"
            takt.t += min(takt.h7_dauer, zeit)
            # B'3 E15: repo view entfaellt; Uhrsprung vor dem Eltern-Lesen bleibt.
            if takt.sprung_restfrist is not None:
                takt.t = takt.start + nachzug.HOOK_FRIST_SEKUNDEN - takt.sprung_restfrist
                takt.sprung_restfrist = None
            return ("aus", None) if takt.h7_dauer <= zeit else (None, "Zeitgrenze erreicht")

        class Schloss:
            def __init__(self, pfad, timeout=4):
                self.timeout, self.hat = timeout, False

            def __enter__(self):
                takt.sperre_timeouts.append(self.timeout)
                takt.t += min(takt.sperre_dauer, self.timeout)
                self.hat = takt.sperre_dauer <= self.timeout
                return self

            def __exit__(self, *exc):
                return False

        import pruefer_rotation
        monkeypatch.setattr(nachzug, "_monotonic", lambda: takt.t)
        monkeypatch.setattr(nachzug.subprocess, "run", run)
        monkeypatch.setattr(nachzug, "_h7_lesen", h7)
        monkeypatch.setattr(pruefer_rotation, "_Schloss", Schloss)

    def _run(self, befehl, timeout):
        gh = json.loads(os.environ["KS_GH_BIN"])
        orca = json.loads(os.environ["KS_ORCA_BIN"])
        if befehl[:len(gh)] == gh:
            rest = befehl[len(gh):]
            if rest[:1] == ["api"] and rest[1].endswith("/parent"):
                art = "eltern"
                if self.eltern is None:                            # Vorgabe: die Welt steuert die Attrappe
                    modus = os.environ.get("KS_FAKE_GH_PARENT", "keins")
                    teile = modus.split(":")
                    self.eltern = ("eltern", teile[1], teile[2] if len(teile) > 2 else "open")                         if modus.startswith("eltern:") else ("keins",)
                if self.eltern[0] == "keins":
                    rc, out, err = 1, json.dumps({"message": "No parent issue found", "status": "404",
                                                  "documentation_url": "https://docs.github.com/rest"}), \
                        "gh: No parent issue found (HTTP 404)"
                else:
                    rc, out, err = 0, json.dumps({"number": int(self.eltern[1]), "state": self.eltern[2]}), ""
            elif rest[:2] == ["issue", "view"] and rest[-2:] == ["--json", "number,title,body,comments,labels,state"]:
                # Die Vorab-Lesung bleibt ausserhalb der Versand-Spur und ihrer Zeit-Attrappe.
                return subprocess.CompletedProcess(befehl, 0, json.dumps({
                    "number": int(rest[2]), "title": "Beispiel", "body": "",
                    "comments": [], "labels": [], "state": "OPEN"}), "")
            elif rest[:2] == ["issue", "view"] and rest[-1] == "body":
                # V-1: neue Lesung mit derselben gemessenen gh-Dauer, keine Frist-Aenderung.
                art = "planer"
                rc, out, err = 0, json.dumps({"body": ""}), ""
            elif rest[:2] == ["issue", "comment"]:
                art = "kommentar"
                versuche = sum(1 for a in self.aufrufe if a[0] == "kommentar")
                rc, out, err = (1, "", "gh: HTTP 502") if versuche < self.kommentar_fehler else (0, "ok", "")
            else:
                raise AssertionError(f"unerwarteter gh-Aufruf: {rest!r}")
            return self._kosten(art, rest, timeout, befehl, rc, out, err)
        if befehl[:len(orca)] == orca:
            return self._kosten("orca", befehl[len(orca):], timeout, befehl, 0, "", "")
        if befehl[0] == "git" and "cat-file" in befehl:
            pfad = befehl[-1].split(":", 1)[1]
            blob = self.git_blob.get(pfad, True)
            return self._kosten("git", [pfad], timeout, befehl, 0 if blob else 128, "blob\n" if blob else "", "")
        # Kein echter Prozess in T13: jeder andere Aufruf waere ein ungeplanter Programmstart.
        raise AssertionError(f"unerwarteter Prozess-Aufruf in T13: {befehl!r}")

    def _kosten(self, art, rest, timeout, befehl, rc, out, err):
        self.aufrufe.append((art, rest, timeout))
        dauer = self.dauer[art]
        if timeout is not None and dauer > timeout:
            self.t += timeout
            raise subprocess.TimeoutExpired(befehl, timeout)
        self.t += dauer
        return subprocess.CompletedProcess(befehl, rc, out, err)

    def fuellstand(self, prozent=70, gemessen=1000.0):
        self.start = self.t
        self.welt.lauf(_fuellstand_argv(self.welt.ordner, prozent, gemessen), {})

    def bericht(self, text, aktiv=False):
        self.start = self.t
        daten = {"cwd": str(self.welt.ordner), "session_id": SID, "last_assistant_message": text}
        if aktiv:
            daten["stop_hook_active"] = True
        self.welt.lauf(["--bericht"], daten)

    def verbrauch(self):
        return self.t - self.start

    def kommentar_nrs(self):
        return [a[1][2] for a in self.aufrufe if a[0] == "kommentar"]

    def zustand(self):
        pfad = nachzug._fuellstand_pfad(SID, str(self.welt.ordner))
        return json.loads(Path(pfad).read_text(encoding="utf-8"))

    def frist_ok(self):
        assert self.verbrauch() <= nachzug.HOOK_FRIST_SEKUNDEN + 1e-9, f"Frist-Konsum {self.verbrauch():.2f} s"
        for art, rest, timeout in self.aufrufe:                    # Untergrenze: nie ein Aufruf unter 1 s
            if art in ("planer", "eltern", "kommentar", "orca"):
                assert timeout is not None and timeout >= 1.0 - 1e-9, (art, timeout)


def _takt(tmp_path, monkeypatch, **welt):
    welt.setdefault("parent", "eltern:1321")
    w = Welt(tmp_path, monkeypatch, **welt)
    return Takt(w, monkeypatch)


def test_t13a_fuellstand_h7_4s_versand_gelingt(tmp_path, monkeypatch, capsys):
    # T13(a) | Bauplan § Testliste T13 (a) (h7 4 s, Eltern/Kommentar je 0,66 s: Versand gelingt, Zustand erledigt) |
    #   „Hook-Grenze gerissen, Füllstand-Versand dauerhaft offen“
    takt = _takt(tmp_path, monkeypatch)
    takt.fuellstand()
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt" and takt.kommentar_nrs() == ["1321"]
    takt.frist_ok()


def test_t13b_fuellstand_h7_5s_gelingt(tmp_path, monkeypatch, capsys):
    # T13(b) | Bauplan § Testliste T13 (b) (h7 5 s: gelingt)
    takt = _takt(tmp_path, monkeypatch)
    takt.h7_dauer = 5.0
    takt.fuellstand()
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt" and takt.kommentar_nrs() == ["1321"]
    takt.frist_ok()


def test_t13c_eltern_aufruf_in_die_2s_grenze_lesefehler_offen(tmp_path, monkeypatch, capsys):
    # T13(c) | Bauplan § Testliste T13 (c) (Eltern-Aufruf laeuft in die 2-s-Grenze: Lesefehler, offen, kein Kommentar am Starter) |
    #   Entscheid B 3.: Lesefehler fuehrt „nie zum Starter-Rueckfall“ (Fassung 9: ohne `Starter-Ticket:`, nur dort wird gelesen)
    takt = _takt(tmp_path, monkeypatch)
    takt.h7_dauer = 1.0
    takt.dauer["eltern"] = 3.0
    takt.fuellstand()
    capsys.readouterr()
    assert takt.zustand()["versand"] == "offen"
    assert takt.kommentar_nrs() == [] and takt.welt.sendungen() == []
    eltern = [a for a in takt.aufrufe if a[0] == "eltern"]
    assert eltern and all(a[2] <= 2.0 + 1e-9 for a in eltern)      # ELTERN_SEKUNDEN = 2
    takt.frist_ok()


def test_t13d_restfrist_unter_2s_vor_eltern_lesen_zeit_laut(tmp_path, monkeypatch, capsys):
    # T13(d) | Bauplan § Testliste T13 (d) (Restfrist unter 2 s vor dem Eltern-Lesen: „Zeit“, laut) |
    #   Zeitbudget „Untergrenze“: darunter gilt erst „Zeit“, nie ein Starter-Rueckfall
    takt = _takt(tmp_path, monkeypatch)
    takt.sprung_restfrist = 1.5                                    # B'3: nach h7 statt repo view; gleiche Restfrist 1,5 s
    takt.fuellstand()
    err = capsys.readouterr().err
    assert [a for a in takt.aufrufe if a[0] == "eltern"] == []     # kein Eltern-Aufruf unter 2 s Restfrist
    assert takt.kommentar_nrs() == [] and takt.welt.sendungen() == []
    assert takt.zustand()["versand"] == "offen"
    assert "Zeit" in err
    takt.frist_ok()


def test_t13e_wiederholter_stop_nach_c_erledigt(tmp_path, monkeypatch, capsys):
    # T13(e) | Bauplan § Testliste T13 (e) (wiederholter Stop nach (c) mit normalen Aufrufen: Zustand erledigt = Fortschritt)
    takt = _takt(tmp_path, monkeypatch)
    takt.h7_dauer = 1.0
    takt.dauer["eltern"] = 3.0
    takt.fuellstand(gemessen=1000.0)
    assert takt.zustand()["versand"] == "offen"
    takt.dauer["eltern"] = 0.66                                    # Netz wieder normal, frische Frist
    takt.fuellstand(gemessen=2000.0)
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt"
    assert takt.kommentar_nrs() == ["1321"]
    takt.frist_ok()


def test_t13f_bericht_mehrere_belege_kommentar_fehlschlag_zweiter_versuch(tmp_path, monkeypatch, capsys):
    # T13(f) | Bauplan § Testliste T13 (f) (`--bericht` mit mehreren Belegen und fehlschlagendem erstem Kommentar samt zweitem Versuch: Konsum <= 9 s) |
    #   „Hook-Grenze gerissen“ (`_bericht()` kennt heute keine Frist)
    takt = _takt(tmp_path, monkeypatch, starter_ticket="3023")     # Fassung 9: Starter-Ticket zuerst, kein Eltern-Aufruf
    takt.dauer.update(git=0.2, kommentar=1.5)
    takt.git_blob = {"docs/a.md": False, "docs/b.md": False, "docs/c.md": True}
    takt.kommentar_fehler = 1
    text = "FERTIG: gebaut\nErgebnis: alles grün\nBefunde: keine\nBelege:\n- docs/a.md\n- docs/b.md\n- docs/c.md"
    takt.bericht(text)
    capsys.readouterr()
    # Der erste Kommentar (am Starter 3023) scheitert, der zweite Versuch (eigenes Ticket) steht (alt: ["1321", "2678"]).
    assert takt.kommentar_nrs() == ["3023", "2678"]                # nie das Eltern 1321
    assert [a for a in takt.aufrufe if a[0] == "eltern"] == []
    assert len([a for a in takt.aufrufe if a[0] == "git"]) >= 3    # mehrere Belege wurden geprueft
    takt.frist_ok()


def test_t13g_h7_5s_sperre_1s_kommentar_gelingt(tmp_path, monkeypatch, capsys):
    # T13(g) | Bauplan § Testliste T13 (g) (h7 5 s, Sperrwartezeit 1 s, Kommentar 0,66 s: Versand gelingt)
    takt = _takt(tmp_path, monkeypatch)
    takt.h7_dauer, takt.sperre_dauer = 5.0, 1.0
    takt.fuellstand()
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt" and takt.kommentar_nrs() == ["1321"]
    takt.frist_ok()


def test_t13h_aufruf_wiederholt_1_5s_offen_laut_nie_starter(tmp_path, monkeypatch, capsys):
    # T13(h) | Bauplan § Testliste T13 (h) (langsamer Aufruf wiederholt: offen, laut, nie an den Starter) |
    # B'3 E15: repo view entfaellt; Eltern-Lesung kostet 2,5 s bei unveraenderter 2-s-Grenze.
    # So bleibt ein belegter Zeitbudget-Fehlschlag statt eines nun erfolgreichen 1,5-s-Aufrufs.
    # Die bestehende Test-ID behaelt den historischen 1,5-s-Wert, damit die Rueckverfolgung bleibt.
    takt = _takt(tmp_path, monkeypatch)
    takt.h7_dauer, takt.sperre_dauer = 5.0, 1.0
    takt.dauer["eltern"] = 2.5
    for gemessen in (1000.0, 2000.0):                              # zwei Stops, beide mit frischer Frist
        takt.fuellstand(gemessen=gemessen)
        err = capsys.readouterr().err
        assert takt.zustand()["versand"] == "offen"
        assert err.strip() != ""                                   # laut
    assert "3023" not in takt.kommentar_nrs() and takt.welt.sendungen() == []
    takt.frist_ok()


def test_t13i_stop_unter_schwelle_dann_uebergang_ohne_vorab_lesung(tmp_path, monkeypatch, capsys):
    # T13(i) | Bauplan § Testliste T13 (i) (erster Stop nach einem Stop unter der Schwelle: Versand laeuft ohne Vorab-Lesung durch)
    takt = _takt(tmp_path, monkeypatch)
    takt.fuellstand(prozent=50, gemessen=1000.0)
    assert takt.zustand()["lage"] == "unter" and takt.kommentar_nrs() == []
    takt.fuellstand(prozent=70, gemessen=2000.0)
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt" and takt.kommentar_nrs() == ["1321"]
    takt.frist_ok()


def test_t13j_fuellstand_starter_ticket_ohne_eltern_aufruf(tmp_path, monkeypatch, capsys):
    # T13(j) | Bauplan § Testliste T13 (j) (`--fuellstand` mit Starter-Ticket 3023 und Eltern-Stub, der 3 s braeuchte: Versand gelingt, erledigt, kein Eltern-Aufruf, Konsum kuerzer als in (a)) |
    #   „Hook-Grenze gerissen, Füllstand-Versand dauerhaft offen“ (Neu-Bestaetigung des Zeitbudgets)
    takt = _takt(tmp_path, monkeypatch, starter_ticket="3023")
    takt.dauer["eltern"] = 3.0                                     # wuerde in die 2-s-Grenze laufen, wird aber nie gerufen
    takt.fuellstand()
    capsys.readouterr()
    assert takt.zustand()["versand"] == "erledigt" and takt.kommentar_nrs() == ["3023"]
    assert [a for a in takt.aufrufe if a[0] == "eltern"] == []
    # (a) kostet h7 4 s + Repo + Eltern + Kommentar = 5,98 s; ohne Eltern-Aufruf um 0,66 s weniger.
    assert takt.verbrauch() <= 4.0 + 0.66 * 2 + 1e-6, takt.verbrauch()
    takt.frist_ok()


# --- Fassung 9: Starter-Ticket vor GitHub-Eltern (T16, T16b, T16c, T17) -------------------------------------------

def test_t16_starter_vor_eltern_abnahme_mini(tmp_path, monkeypatch, capsys):
    # T16 | Bauplan § Testliste T16 / Beispiel 4 (Abnahme des Mini) | „dann geht der Kommentar an #3023“
    # Faengt: Eltern wird trotz Starter-Zeile gelesen / ueberstimmt (Spur enthaelt `api …/parent`).
    welt = Welt(tmp_path, monkeypatch, nr="3517", starter_ticket="3023", parent="eltern:1321")
    welt.hook(capsys, FERTIG)
    assert welt.komm_nrs() == ["3023", "3517"]                     # Meldung an 3023 + Auto-Stand am eigenen 3517 (E1)
    welt.auto_stand_pruefen()
    assert welt.eltern_lesungen() == []                            # keine gh-Spur `api …/parent`
    assert welt.auftrag.read_text(encoding="utf-8") == welt.auftrag_text


def test_t16b_starter_eltern_netzfehler_kein_block(tmp_path, monkeypatch, capsys):
    # T16b | Bauplan § Testliste T16b | „kein Block, Kommentar an 3023“
    # Faengt: Eltern-Ausfall haelt eine Meldung auf, die den Starter gar nicht braucht.
    welt = Welt(tmp_path, monkeypatch, starter_ticket="3023", parent="netz")
    out, err = welt.hook(capsys, FERTIG)
    assert _block(out) is None and out == ""
    assert welt.komm_nrs() == ["3023", "2678"] and welt.sendungen() == []   # Meldung + Auto-Stand (E1)
    welt.auto_stand_pruefen()
    assert err == ""                                               # Lesefehler gibt es mit Starter-Zeile nicht
    assert welt.eltern_lesungen() == []


def test_t16c_fuellstand_starter_vor_eltern(tmp_path, monkeypatch, capsys):
    # T16c | Bauplan § Testliste T16c (Fuellstand-Pfad ueber der Schwelle, Starter-Ticket 3023, Eltern 1321) | „Kommentar an 3023“
    # Faengt: Fuellstand waehlt anders als Bericht.
    welt = Welt(tmp_path, monkeypatch, starter_ticket="3023", parent="eltern:1321")
    monkeypatch.setattr(nachzug, "_h7_lesen", lambda nr, zeit: ("aus", None))   # keine echte Tafel-/gh-Lesung
    transcript = transcript_schreiben(tmp_path / "t.jsonl")
    welt.lauf(_fuellstand_argv(welt.ordner), {"transcript_path": str(transcript)})
    capsys.readouterr()
    assert welt.komm_nrs() == ["3023"] and welt.sendungen() == []
    assert welt.eltern_lesungen() == []


def test_t17_worker_mit_starter_beleg_kopie(tmp_path, monkeypatch, capsys):
    # T17 | Bauplan § Entscheid B, Sonderfall worker / T17 | „der worker-Meldeweg bleibt wie vor #4443“
    # Faengt: Worker-Sonderfall kippt mit der Reihenfolge (Kommentar am Starter oder Eltern statt Beleg-Kopie).
    welt = Welt(tmp_path, monkeypatch, starter_ticket="3023", meldeweg="worker", parent="eltern:1321")
    out, _ = welt.hook(capsys, FERTIG)
    assert out == ""
    assert welt.komm_nrs() == ["2678", "2678"] and welt.sendungen() == []   # Beleg-Kopie + Auto-Stand (E1), nur eigenes Ticket
    welt.auto_stand_pruefen()
    assert "Worker-Bericht" in welt.komm_text("2678")
    assert welt.eltern_lesungen() == []
