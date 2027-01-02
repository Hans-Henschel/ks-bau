"""Tests fuer den Uebergabe-Waechter (Ticket #4028, Plan BAUPLAN_4028.md).

Konsumenten-Test: der ECHTE Hook-Aufruf (`sh scripts/hooks/uebergabe_waechter.sh`, JSON auf
stdin wie bei Claude Code), `gh`/`orca` durch Aufzeichner ersetzt (KS_GH_BIN/KS_ORCA_BIN).
Kein echtes Senden: der Aufzeichner kennt nur Lesen; Tests pruefen, dass nie `comment` fiel.

Rueckverfolgung (Test-ID | BAUPLAN_4028.md | Satz wörtlich):
- test_b1_geschlossen_ohne_sitzung_sperre | Beispiele 1 | "Sperre, Meldung „geschlossen, keine Sitzung“, kein Kommentar."
- test_b2_offen_ohne_sitzung_warnung | Beispiele 2 | "Warnung, Kommentar geht raus."
- test_b3_offen_mit_sitzung_still | Beispiele 3 | "still, Kommentar geht raus."
- test_b4_kein_uebergabe_text_still_ohne_netz | Beispiele 4 | "still, kein Netz-Aufruf."
- test_b5_eigenes_ticket_still | Beispiele 5 | "Übergabe-Text an das eigene Ticket (aus Ordner 4028 an 4028) → still."
- test_b6_ziel_nicht_pruefbar_warnung_nie_sperre | Beispiele 6 | "Warnung „Ziel nicht prüfbar“, Kommentar geht raus, nie Sperre."
- test_b6_timeout_warnung_nie_sperre_in_grenzen | Zeitgrenzen | "bei Überlauf ... Kommentar geht raus" (Laufzeit gegen Grenzen)
- test_b7_anders_formuliert_still | Beispiele 7 | "Übergabe anders formuliert ... → still (bewusste Grenze)."
- test_b8_text_nicht_lesbar_totes_ziel_warnung | Beispiele 8 | "Warnung „Ziel geschlossen; Text nicht lesbar, Übergabe nicht ausschließbar“, nie Sperre"
- test_b9_text_nicht_lesbar_lebendes_ziel_still | Beispiele 9 | "Gleicher Aufruf, Ziel offen mit Sitzung → still."
- test_b10_nummer_nicht_lesbar_still | Beispiele 10 | "(Nummer nicht lesbar) → still, bewusste Grenze."
- test_ue_schreibung_wird_erkannt | Router-Entscheid #4028 (Nachbesserung 3) | "Uebergabe von ticket-" wird ebenfalls als Übergabe erkannt
- test_fremdes_repo_still | Testliste | "fremdes Repo still"
- test_body_file_vorhanden_text_gelesen_sperre | Testliste | "`--body-file` mit vorhandener Datei (Text gelesen, normale Wege)"
- test_stdin_heredoc_body_file_minus | Testliste | "stdin-Heredoc (`--body-file -`)"
- test_geschlossen_mit_sitzung_warnung | "Laut melden" konkret | "offen_ohne_sitzung, geschlossen_mit_sitzung: WARNUNG"
- test_sperre_nur_bei_geschlossen_ohne_sitzung | Testliste | "Exit 2 nur bei geschlossen_ohne_sitzung mit lesbarer Übergabe-Form"
- test_kommentare_standard_unveraendert | Testliste | "`kommentare()` ohne den neuen Schalter liefert unverändert"
- test_kommentare_mit_unlesbar_liefert_nummer | Text nicht lesbar | "liefern sie `(nr, None)` statt nichts, sobald nur der Text fehlt"
- test_kaputtes_json_und_fremdes_werkzeug_fail_open | "Laut melden" konkret | "fail-open an Systemgrenze"
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "scripts" / "hooks"))
from start_hilfe import verborgen_kwargs  # noqa: E402
import set_schalter  # noqa: E402
import absender_vormerker as av_hook  # noqa: E402

HOOK = REPO / "scripts" / "hooks" / "uebergabe_waechter.sh"
SH = shutil.which("sh")
# 60 s | Kindprozess-Haenger bricht den Test, kein Betriebs-Limit (Betrieb: Plan Zeitgrenzen).
TEST_TIMEOUT = 60


def test_uebergabe_waechter_erkennt_eigenes_ticket_im_ks_bau_ordner(tmp_path, monkeypatch):
    """B′6 Test 39: echter Hook-Leser mit neu importiertem Schalter."""
    import importlib.util
    import uebergabe_waechter
    from scripts import wurzeln
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(tmp_path / "ks-bau/_haupt"))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    spec = importlib.util.spec_from_file_location("ksbau_ue_schalter", set_schalter.__file__)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    monkeypatch.setattr(uebergabe_waechter, "set_schalter", probe)
    assert uebergabe_waechter._eigenes_ticket("9102", str(tmp_path / "Bau_System.worktrees/9102"))
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Konsumenten-Test: echter Hook-Aufruf (sh + python) mit JSON auf stdin; "
                         "ein Aufruf in-process belegte Exit-Code und stdout-Vertrag nicht",
    zustaendig="ticket-4028",
)

GH_FAKE = """\
import json, os, sys, time
# Je Aufruf eine eigene Datei: parallele Aufrufe (gh und orca, mehrere Ziele) haengen sonst in einer
# gemeinsamen Datei an und zerreissen sich unter Last gegenseitig die Zeilen (Rot-Tor-Befund #4028).
with open(os.path.join(os.environ["FAKE_MARKER"], "%d.jsonl" % os.getpid()), "a", encoding="utf-8") as f:
    f.write(json.dumps(["gh"] + sys.argv[1:]) + "\\n")
if os.environ.get("FAKE_GH_SCHLAF"):
    time.sleep(float(os.environ["FAKE_GH_SCHLAF"]))
modus = os.environ.get("FAKE_GH_MODUS", "OPEN")
if modus == "FEHLER":
    sys.stderr.write("gh: kaputt\\n")
    sys.exit(1)
sys.stdout.write(json.dumps({"state": modus}))
"""

ORCA_FAKE = """\
import json, os, sys
# Je Aufruf eine eigene Datei: parallele Aufrufe (gh und orca, mehrere Ziele) haengen sonst in einer
# gemeinsamen Datei an und zerreissen sich unter Last gegenseitig die Zeilen (Rot-Tor-Befund #4028).
with open(os.path.join(os.environ["FAKE_MARKER"], "%d.jsonl" % os.getpid()), "a", encoding="utf-8") as f:
    f.write(json.dumps(["orca"] + sys.argv[1:]) + "\\n")
sys.stdout.write(open(os.environ["FAKE_ORCA_AGENTEN"], encoding="utf-8").read())
"""

MIT_SITZUNG = [{"orcaSessionId": "ses-1", "state": "working", "updatedAt": 1795975977908}]
UEBERGABE = "Übergabe von ticket-867 an ticket-2678: Bau X"
GH_UEBERGABE = 'gh issue comment 2678 --body "%s"' % UEBERGABE


class Welt:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.mp = monkeypatch
        self.marker = tmp_path / "aufrufe"
        self.marker.mkdir()
        self.agenten_datei = tmp_path / "agenten.json"
        self.worktrees = tmp_path / "worktrees"
        self.worktrees.mkdir()
        self.arbeit = tmp_path / "arbeit"
        self.arbeit.mkdir()
        gh = tmp_path / "fake_gh.py"
        gh.write_text(GH_FAKE, encoding="utf-8")
        orca = tmp_path / "fake_orca.py"
        orca.write_text(ORCA_FAKE, encoding="utf-8")
        for name, wert in {
            "KS_GH_BIN": json.dumps([sys.executable, str(gh)]),
            "KS_ORCA_BIN": json.dumps([sys.executable, str(orca)]),
            "KS_WORKTREES_ROOT": str(self.worktrees),
            "FAKE_MARKER": str(self.marker),
            "FAKE_ORCA_AGENTEN": str(self.agenten_datei),
        }.items():
            monkeypatch.setenv(name, wert)
        for name in ("KS_SYSTEM_ORT", "FAKE_GH_MODUS", "FAKE_GH_SCHLAF", "GH_REPO"):
            monkeypatch.delenv(name, raising=False)
        # Abweichung (Begruendung, V7): Zustands- und Stillheits-Tests pruefen die Zuordnung, nicht
        # die Zeit. Die Wanduhr-Frist zaehlt die Startkosten der Kindprozesse (sh, python, gh/orca-
        # Attrappen) mit und riss auf ausgelasteten Rechnern. Hier gelten grosszuegige Fristen ueber
        # die Naht; die Tests der Produktionswerte rufen `produktionsfristen()` auf.
        monkeypatch.setenv("KS_UEBERGABE_AUFRUF_S", "60")
        monkeypatch.setenv("KS_UEBERGABE_GESAMT_S", "120")
        self.agenten([])

    def produktionsfristen(self):
        """Pinnt die Produktionswerte (4 s je Aufruf, 8 s gesamt): Naht aus, Standard gilt."""
        self.mp.delenv("KS_UEBERGABE_AUFRUF_S", raising=False)
        self.mp.delenv("KS_UEBERGABE_GESAMT_S", raising=False)

    def agenten(self, liste):
        self.agenten_datei.write_text(json.dumps({"result": {"agents": liste}}), encoding="utf-8")

    def ziel(self, state="OPEN", ordner=False, sitzung=False, nr=2678):
        self.mp.setenv("FAKE_GH_MODUS", state)
        if ordner:
            (self.worktrees / str(nr)).mkdir(exist_ok=True)
        self.agenten(MIT_SITZUNG if sitzung else [])

    def aufrufe(self):
        return [json.loads(z) for datei in sorted(self.marker.glob("*.jsonl"))
                for z in datei.read_text(encoding="utf-8").splitlines()]

    def sendeaufrufe(self):
        return [a for a in self.aufrufe() if "comment" in a or "send" in a or "edit" in a]

    def hook(self, befehl, cwd=None, tool="Bash", roh=None):
        daten = {"tool_name": tool, "tool_input": {"command": befehl},
                 "cwd": str(cwd if cwd is not None else self.arbeit)}
        eingabe = roh if roh is not None else json.dumps(daten, ensure_ascii=False).encode("utf-8")
        p = subprocess.run([SH, str(HOOK)], input=eingabe, capture_output=True,
                           timeout=TEST_TIMEOUT, **verborgen_kwargs())
        return (p.returncode, p.stdout.decode("utf-8", "replace"),
                p.stderr.decode("utf-8", "replace"))


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


def warnung_text(stdout):
    """Die eine erlaubte Warn-Ausgabe: JSON mit systemMessage und additionalContext, ohne Entscheidung."""
    daten = json.loads(stdout)
    assert set(daten) == {"systemMessage", "hookSpecificOutput"}
    innen = daten["hookSpecificOutput"]
    assert innen["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in innen
    assert innen["additionalContext"] == daten["systemMessage"]
    return daten["systemMessage"]


def test_b1_geschlossen_ohne_sitzung_sperre(welt):
    welt.ziel("CLOSED", ordner=False)
    rc, out, err = welt.hook(GH_UEBERGABE)
    # W13-B2 H16: geschlossene Ziele melden statt sperren, Schaden/Ausweg bleiben.
    assert rc == 0
    text = warnung_text(out)
    assert "geschlossen, keine Sitzung" in text
    assert "2678" in text and "Kommentar geht raus" in text
    assert "zugestellt" in text
    assert "wieder oeffnen" in text or "wieder öffnen" in text
    assert welt.sendeaufrufe() == []


def test_b2_offen_ohne_sitzung_warnung(welt):
    welt.ziel("OPEN", ordner=True, sitzung=False)
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert rc == 0
    text = warnung_text(out)
    assert "keine Sitzung" in text
    assert welt.sendeaufrufe() == []


def test_b3_offen_mit_sitzung_still(welt):
    welt.ziel("OPEN", ordner=True, sitzung=True)
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert (rc, out) == (0, "")
    assert welt.sendeaufrufe() == []


def test_b4_kein_uebergabe_text_still_ohne_netz(welt):
    welt.ziel("CLOSED")
    rc, out, err = welt.hook('gh issue comment 5000 --body "Zwischenstand: Test grün"')
    assert (rc, out) == (0, "")
    assert welt.aufrufe() == []


def test_b5_eigenes_ticket_still(welt):
    eigen = set_schalter.TICKET_DACH + "4028"
    welt.ziel("CLOSED", nr=4028)
    rc, out, err = welt.hook(
        'gh issue comment 4028 --body "Übergabe von ticket-4028 an ticket-4028: x"', cwd=eigen)
    assert (rc, out) == (0, "")
    assert welt.aufrufe() == []


def test_b6_ziel_nicht_pruefbar_warnung_nie_sperre(welt):
    welt.ziel("FEHLER", ordner=True)
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert rc == 0
    assert "Ziel nicht prüfbar" in warnung_text(out)
    assert welt.sendeaufrufe() == []


def test_b6_timeout_warnung_nie_sperre_in_grenzen(welt):
    welt.produktionsfristen()
    welt.ziel("CLOSED", ordner=True)
    welt.mp.setenv("FAKE_GH_SCHLAF", "60")
    start = time.monotonic()
    rc, out, err = welt.hook(GH_UEBERGABE)
    dauer = time.monotonic() - start
    assert rc == 0
    assert "Ziel nicht prüfbar" in warnung_text(out)
    # Plan: je Aufruf 4 s, Wächter gesamt 8 s, settings-timeout 10 s; hier mit Startkosten < 9.5 s.
    assert dauer < 9.5, dauer


def test_b7_anders_formuliert_still(welt):
    welt.ziel("CLOSED")
    rc, out, err = welt.hook('gh issue comment 2678 --body "Hier eine Übergabe an #2678: Bau X"')
    assert (rc, out) == (0, "")
    assert welt.aufrufe() == []


HEREDOC_UND_DATEI = ("cat > neu.md <<'EOF'\n" + UEBERGABE + "\nEOF\n"
                     "gh issue comment 2678 --body-file neu.md")
UNLESBARE_DATEI = 'printf X > neu.md; gh issue comment 2678 --body-file neu.md'


def test_b8_text_nicht_lesbar_totes_ziel_warnung(welt):
    welt.ziel("CLOSED", ordner=False)
    rc, out, err = welt.hook(UNLESBARE_DATEI)
    assert rc == 0
    text = warnung_text(out)
    assert "Ziel geschlossen; Text nicht lesbar, Übergabe nicht ausschließbar" in text
    assert welt.sendeaufrufe() == []


def test_b9_text_nicht_lesbar_lebendes_ziel_still(welt):
    welt.ziel("OPEN", ordner=True, sitzung=True)
    rc, out, err = welt.hook(UNLESBARE_DATEI)
    assert (rc, out) == (0, "")
    assert welt.sendeaufrufe() == []


def test_b10_nummer_nicht_lesbar_still(welt):
    welt.ziel("CLOSED")
    rc, out, err = welt.hook("gh issue comment $(cat nr.txt) --body-file x.md")
    assert (rc, out) == (0, "")
    assert welt.aufrufe() == []


def test_ue_schreibung_wird_erkannt(welt):
    # Begruendung (Router-Entscheid #4028): im Projekt wird "Uebergabe" oft ASCII geschrieben; ein
    # Wächter, der nur den Umlaut erkennt, liesse genau diese Übergaben still durch.
    welt.ziel("CLOSED")
    rc, out, err = welt.hook('gh issue comment 2678 --body "Uebergabe von ticket-867 an ticket-2678: x"')
    # W13-B2 H16: ASCII-Anfang bleibt erkannt, nun nur Warnung.
    assert rc == 0
    assert "geschlossen, keine Sitzung" in warnung_text(out)
    assert welt.sendeaufrufe() == []


def test_fremdes_repo_still(welt):
    welt.ziel("CLOSED")
    rc, out, err = welt.hook(GH_UEBERGABE + " --repo andere/projekt")
    assert (rc, out) == (0, "")
    assert welt.aufrufe() == []


def test_body_file_vorhanden_text_gelesen_sperre(welt):
    welt.ziel("CLOSED")
    (welt.arbeit / "vorhanden.md").write_text(UEBERGABE + "\nmehr", encoding="utf-8")
    rc, out, err = welt.hook("gh issue comment 2678 --body-file vorhanden.md")
    # W13-B2 H16: lesbare Datei bleibt erkannt, nun nur Warnung.
    assert rc == 0
    assert "geschlossen, keine Sitzung" in warnung_text(out)
    assert welt.sendeaufrufe() == []


def test_stdin_heredoc_body_file_minus(welt):
    welt.ziel("CLOSED")
    rc, out, err = welt.hook("gh issue comment 2678 --body-file - <<'EOF'\n" + UEBERGABE + "\nEOF\n")
    # W13-B2 H16: lesbarer Heredoc bleibt erkannt, nun nur Warnung.
    assert rc == 0
    assert "geschlossen, keine Sitzung" in warnung_text(out)


def test_geschlossen_mit_sitzung_warnung(welt):
    welt.ziel("CLOSED", ordner=True, sitzung=True)
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert rc == 0
    assert "geschlossen" in warnung_text(out)


@pytest.mark.parametrize("state,ordner,sitzung,rc_erwartet", [
    # W13-B2 H16: kein Zielzustand sperrt mehr, keine Ausnahme fuer geschlossen.
    ("CLOSED", False, False, 0),
    ("CLOSED", True, False, 0),
    ("CLOSED", True, True, 0),
    ("OPEN", False, False, 0),
    ("OPEN", True, True, 0),
    ("FEHLER", True, False, 0),
])
def test_sperre_nur_bei_geschlossen_ohne_sitzung(welt, state, ordner, sitzung, rc_erwartet):
    welt.ziel(state, ordner=ordner, sitzung=sitzung)
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert rc == rc_erwartet


def test_kaputtes_json_und_fremdes_werkzeug_fail_open(welt):
    assert welt.hook("", roh=b"{kaputt")[0] == 0
    assert welt.hook("", roh=b"\xff\xfe")[0] == 0
    assert welt.hook(GH_UEBERGABE, tool="Read")[:2] == (0, "")
    assert welt.aufrufe() == []


# ---- Vertrag der erweiterten Bibliotheksfunktion (Standard bleibt unveraendert)


def _liste(befehl, **kw):
    return list(av_hook.kommentare(befehl, str(Path.cwd()), **kw))


def test_kommentare_standard_unveraendert():
    assert _liste(UNLESBARE_DATEI) == []
    assert _liste("gh issue comment 2678 --body-file $X") == []
    assert _liste(GH_UEBERGABE) == [("2678", UEBERGABE)]


def test_kommentare_mit_unlesbar_liefert_nummer():
    assert _liste(UNLESBARE_DATEI, mit_unlesbar=True) == [("2678", None)]
    assert _liste("gh issue comment 2678 --body-file $X", mit_unlesbar=True) == [("2678", None)]
    assert _liste(GH_UEBERGABE, mit_unlesbar=True) == [("2678", UEBERGABE)]
    # Nummer selbst nicht lesbar: weiterhin nichts.
    assert _liste("gh issue comment $(cat nr.txt) --body-file x.md", mit_unlesbar=True) == []
    # Fremdes Repo: weiterhin nichts.
    assert _liste(GH_UEBERGABE + " --repo andere/projekt", mit_unlesbar=True) == []


def test_settings_traegt_den_waechter_neben_dem_nachbarn():
    """Rueckverfolgung: 'Eintrag in .claude/settings.json (PreToolUse, Matcher wie Nachbar, timeout 10)'."""
    daten = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    gruppen = [g for g in daten["hooks"]["PreToolUse"]
               if any("absender_vormerker.sh" in h["command"] for h in g["hooks"])]
    assert len(gruppen) == 1 and gruppen[0]["matcher"] == "Bash|PowerShell"
    eintraege = [h for h in gruppen[0]["hooks"] if "uebergabe_waechter.sh" in h["command"]]
    assert len(eintraege) == 1 and eintraege[0]["timeout"] == 10


# T11a | Plan W11.4 Testliste „T11a“ | `kommentare(HEREDOC_UND_DATEI, cwd)` (Form B, `neu.md` nicht vorhanden) liefert `[('2678', <Übergabe-Text>)]`;
def test_kommentare_standard_form_b_liefert_text(welt):
    assert list(av_hook.kommentare(HEREDOC_UND_DATEI, str(welt.arbeit))) == [('2678', UEBERGABE + '\n')]


# T11b | Plan W11.4 Testliste „T11b“ | `kommentare(..., mit_unlesbar=True)` liefert den Text statt `('2678', None)`;
def test_kommentare_mit_unlesbar_form_b_liefert_text(welt):
    assert list(av_hook.kommentare(HEREDOC_UND_DATEI, str(welt.arbeit), mit_unlesbar=True)) == [
        ('2678', UEBERGABE + '\n')]


# T11c | Plan W11.4 Testliste „T11c“ | der Wächter behandelt den Form-B-Text wie jeden lesbaren Übergabe-Text (Ziel ohne Sitzung: Sperre statt Warnung „Text nicht lesbar“, so wie `test_body_file_vorhanden_text_gelesen_sperre :297`);
def test_b8_form_b_text_lesbar_totes_ziel_sperre_wie_lesbarer_text(welt):
    welt.ziel('CLOSED', ordner=False)
    rc, out, err = welt.hook(HEREDOC_UND_DATEI)
    # W13-B2 H16: lesbarer Form-B-Text bleibt erkennbar, nun mit Warnung.
    assert rc == 0
    assert 'geschlossen, keine Sitzung' in warnung_text(out)
    assert welt.sendeaufrufe() == []


# T11d | Plan W11.4 Testliste „T11d“ | bei lebendem Ziel bleibt es still wie bei lesbarem Text.
def test_b9_form_b_text_lesbar_lebendes_ziel_still(welt):
    import uebergabe_waechter

    # Naechster Bestandstest: B9 prueft nur Stille bei UNLESBARE_DATEI.
    # Nur T11d belegt hier: der echte Waechter prueft den lesbaren Form-B-Text
    # auch bei lebendem Ziel als Uebergabe, statt still den None-Zweig zu nehmen.
    # T11b prueft den Parser allein, nicht die Weitergabe an _ist_uebergabe().
    gesehen = []
    original = uebergabe_waechter._ist_uebergabe

    def beobachte(text):
        gesehen.append(text)
        return original(text)

    welt.mp.setattr(uebergabe_waechter, '_ist_uebergabe', beobachte)
    welt.ziel('OPEN', ordner=True, sitzung=True)
    assert uebergabe_waechter.pruefe_befehl(
        HEREDOC_UND_DATEI, str(welt.arbeit), start=time.monotonic()) == (0, '', '')
    assert gesehen == [UEBERGABE + '\n']
    rc, out, _err = welt.hook(HEREDOC_UND_DATEI)
    assert (rc, out) == (0, '')
    assert welt.sendeaufrufe() == []


# T34 | dieser Auftrag, F5 | T34: fehlender Ordner, altes `f` im Ausgangsordner, `gh` nach Zeilenumbruch → gesperrt, auch für den Wächter.
def test_w114_t34_waechter_fehlendes_cd_liefert_keinen_falschen_text(welt):
    # Naechster: T11c; nur neu: fehlendes cd darf keine lesbare Uebergabe vortaeuschen.
    import uebergabe_waechter

    (welt.arbeit / 'f').write_text('ALT', encoding='utf-8')
    befehl = (f'cd "{(welt.arbeit / "fehlt").as_posix()}" && cat > f <<\'EOF\'\n'
              + UEBERGABE + '\nEOF\ngh issue comment 2678 --body-file f')
    welt.ziel('CLOSED', ordner=False)
    rc, _out, err = uebergabe_waechter.pruefe_befehl(
        befehl, str(welt.arbeit), start=time.monotonic())
    assert rc == 0  # Unlesbar warnt, eine nur vorgestellte Uebergabe sperrt nicht.
    assert 'Text nicht lesbar' in err
    assert welt.sendeaufrufe() == []


# T40 | dieser Auftrag, H2 | T40: `mkdir -p "<abs>/neu" && cd "<abs>/neu" && echo x > log.txt && gh issue comment 3119 --body-file "<abs>/a.md"` mit vorhandener `a.md` → markiert wie vor W11.4 (auf Commit cde9766fb4 grün), und der Übergabe-Wächter liest den Text.
def test_w114_t40_waechter_mkdir_cd_liest_text(welt):
    # Naechster T34-Waechter: nur neu: Bestandsdatei bleibt bei geplantem mkdir lesbar.
    import uebergabe_waechter

    datei = welt.arbeit / 'a.md'
    datei.write_text(UEBERGABE, encoding='utf-8')
    befehl = (f'mkdir -p "{(welt.arbeit / "neu").as_posix()}" && '
              f'cd "{(welt.arbeit / "neu").as_posix()}" && echo x > log.txt && '
              f'gh issue comment 2678 --body-file "{datei.as_posix()}"')
    gesehen = []
    original = uebergabe_waechter._ist_uebergabe

    def beobachte(text):
        gesehen.append(text)
        return original(text)

    welt.mp.setattr(uebergabe_waechter, '_ist_uebergabe', beobachte)
    welt.ziel('CLOSED', ordner=False)
    rc, _out, err = uebergabe_waechter.pruefe_befehl(
        befehl, str(welt.arbeit), start=time.monotonic())
    assert gesehen == [UEBERGABE]
    # W13-B2 H16: pruefe_befehl behaelt seine Tupel-API, nur noch Warntext.
    assert rc == 0
    assert _out == ''
    assert 'geschlossen, keine Sitzung' in err
    assert welt.sendeaufrufe() == []


# ---- Nachbesserung 1: eine Gesamtfrist fuer alle Ziele eines Aufrufs


def test_mehrere_uebergaben_langsames_ziel_endet_unter_9_5_s(welt):
    welt.produktionsfristen()
    """Rueckverfolgung: 'eine gemeinsame Frist für alle Ziele eines Aufrufs' (Audit-Nachbesserung 1)."""
    welt.ziel("CLOSED", ordner=True)
    welt.mp.setenv("FAKE_GH_SCHLAF", "60")
    befehl = "; ".join('gh issue comment %d --body "Übergabe von ticket-867 an ticket-%d: x"' % (n, n)
                       for n in (2678, 2679, 2680, 2681))
    start = time.monotonic()
    rc, out, err = welt.hook(befehl)
    dauer = time.monotonic() - start
    assert rc == 0, err
    text = warnung_text(out)
    for n in (2678, 2679, 2680, 2681):
        assert "ticket-%d" % n in text
    assert text.count("Ziel nicht prüfbar") == 4
    assert dauer < 9.5, dauer


# ---- Nachbesserung 2: Fehlerpfade sind laut (Warn-JSON auf stdout, Exit 0)


def test_kaputtes_json_liefert_warnung_auf_stdout(welt):
    for roh in (b"{kaputt", b"\xff\xfe"):
        rc, out, err = welt.hook("", roh=roh)
        assert rc == 0
        assert "Prüfung fehlgeschlagen" in warnung_text(out) or "Pruefung fehlgeschlagen" in warnung_text(out)


def test_werfender_pfad_liefert_warnung_auf_stdout(welt, monkeypatch, capsysbinary):
    import io
    import uebergabe_waechter as w

    def wirft(*a, **kw):
        raise RuntimeError("absichtlich")

    monkeypatch.setattr(w, "pruefe_befehl", wirft)
    daten = {"tool_name": "Bash", "tool_input": {"command": GH_UEBERGABE}, "cwd": str(welt.arbeit)}
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode("utf-8"))))
    assert w.main() == 0
    assert "fehlgeschlagen" in warnung_text(capsysbinary.readouterr().out.decode("utf-8"))


def _sh_mit_pfad(welt, pfad):
    eingabe = json.dumps({"tool_name": "Bash", "tool_input": {"command": GH_UEBERGABE},
                          "cwd": str(welt.arbeit)}).encode("utf-8")
    env = dict(os.environ, PATH=pfad)
    p = subprocess.run([SH, str(HOOK)], input=eingabe, capture_output=True, timeout=TEST_TIMEOUT,
                       env=env, **verborgen_kwargs())
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def test_sh_python_bricht_ab_liefert_warnung(welt):
    fake = welt.tmp / "fakebin"
    fake.mkdir()
    for name in ("python3", "python", "py"):
        (fake / name).write_bytes(b"#!/bin/sh\nexit 1\n")
        os.chmod(fake / name, 0o755)
    rc, out, err = _sh_mit_pfad(welt, str(fake) + os.pathsep + os.environ["PATH"])
    assert rc == 0, err
    assert "Pruefung nicht gestartet" in warnung_text(out)


def test_sh_python_fehlt_liefert_warnung(welt):
    leer = welt.tmp / "leerbin"
    leer.mkdir()
    # Ohne jedes Programm im PATH fehlt Python (und dirname): beide Wege enden in der Warnung.
    rc, out, err = _sh_mit_pfad(welt, str(leer))
    assert rc == 0, err
    assert "Pruefung nicht gestartet" in warnung_text(out)


def test_huelle_ohne_python_datei_warnt_und_laesst_durch(tmp_path):
    # W13-B2 HF27: echte kopierte Huelle; fehlende .py erzeugt bislang Exit 2.
    huelle = tmp_path / HOOK.name
    shutil.copyfile(HOOK, huelle)
    p = subprocess.run([SH, str(huelle)], input=b"{}", capture_output=True, timeout=TEST_TIMEOUT, **verborgen_kwargs())
    assert p.returncode == 0
    assert "Pruefung nicht gestartet" in warnung_text(p.stdout)


@pytest.mark.parametrize("code", [1, 2, 7, 127, 255])
def test_huelle_macht_aus_exit_2_eine_warnung(tmp_path, code):
    # V1: mehrere Prozessfaelle sind noetig, um die echte Shell-Exit-Grenze zu pruefen.
    # W13-B2 HF27/F-g: Fehler-stdout darf nicht als zweite Entscheidung durchrutschen.
    huelle = tmp_path / HOOK.name
    shutil.copyfile(HOOK, huelle)
    (tmp_path / "uebergabe_waechter.py").write_text(
        'import sys\nprint(\'{"decision":"block"}\')\nsys.exit(%d)\n' % code, encoding="utf-8")
    p = subprocess.run([SH, str(huelle)], input=b"{}", capture_output=True, timeout=TEST_TIMEOUT, **verborgen_kwargs())
    assert p.returncode == 0
    assert "Pruefung nicht gestartet" in warnung_text(p.stdout)


def test_frist_naht_wirkt_auf_den_hook(welt):
    """Die Naht ist echt: mit KS_UEBERGABE_*=1 s endet ein haengendes Ziel schon nach rund 1 s."""
    welt.ziel("CLOSED", ordner=True)
    welt.mp.setenv("FAKE_GH_SCHLAF", "60")
    welt.mp.setenv("KS_UEBERGABE_AUFRUF_S", "1")
    welt.mp.setenv("KS_UEBERGABE_GESAMT_S", "1.5")
    start = time.monotonic()
    rc, out, err = welt.hook(GH_UEBERGABE)
    assert rc == 0
    assert "Ziel nicht prüfbar" in warnung_text(out)
    assert time.monotonic() - start < 4.0
