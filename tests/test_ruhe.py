"""SYS-RUHE-01 - Marken-Parser (`scripts/ruhe.py`, `marke_von`) und Marke-Pruefer beim Zug-Ende
(`nachzug._bericht`), Rollen-Datei. Abnahme-Beispiele 4, 8, 9 (Plan, Ebene A). In-Process mit capsys und
Temp-Ordnern; kein Git, kein Netz.

E7.11d (#2678): Die Weckruf-Faelle (Parser `notizen`/`nur_zwischenstand`/`lesbar`, der Ruhe-Filter und die
E2-Probe) sind mit dem abgehaengten Weckruf nach `test_ruhe_parser_auszug.py` (Test-Archiv) gewandert.
"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import nachzug  # noqa: E402
import ruhe  # noqa: E402


# Nur Repo-/Planer-/Eltern-Lesungen; kein Import einer anderen Testdatei.
FAKE_GH = r'''
import json, sys
# V-1: fehlende oertliche Planer-Zeile am Issue nachlesen.
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "body":
    sys.stdout.write(json.dumps({"body": ""}))
    sys.exit(0)
if sys.argv[1] == "api" and sys.argv[2].endswith("/parent"):
    sys.stdout.write(json.dumps({"message": "No parent issue found", "status": "404"}))
    sys.exit(1)
if sys.argv[1:3] == ["repo", "view"]:
    sys.stdout.write(json.dumps({"nameWithOwner": "Hans-Henschel/kalter-stern"}))
    sys.exit(0)
sys.stderr.write("unerwartet: %r" % (sys.argv[1:],))
sys.exit(2)
'''


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    """Ordner mit Auftrag.md (Rolle) und umgelenktem `_runtime`."""
    laufzeit = tmp_path / "runtime"
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(laufzeit))
    monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(tmp_path / "merk"))
    gh_py = tmp_path / "fake_gh.py"
    gh_py.write_text(FAKE_GH, encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(gh_py)]))
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(nachzug, "angebote_zeile", lambda cwd, nachmerken=None: "Angebot fällig (schließen): #7")
    monkeypatch.setattr(nachzug, "pruefe", lambda *a, **k: None)
    # Die Eltern-Abfrage braucht wie eine echte Ticket-Sitzung eine Ticket-Nummer.
    wo = tmp_path / "2678"
    wo.mkdir()

    class O:
        pfad = wo
        runtime = laufzeit

        @staticmethod
        def rolle(name):
            # E1e: Alt-Wert entfernt; Negativfaelle in test_nachzug_hinweis T9.
            anfang = {"mini": "Planer: x", "ticket": "Ticket-Sitzung: x", "chef": "Manager: x"}[name]
            (wo / "Auftrag.md").write_text("## Rolle\n%s\n\n## Erster Schritt\nx\n" % anfang, encoding="utf-8")

    O.rolle("mini")
    return O


# --- Parser ---------------------------------------------------------------------------------------------------

def test_parser_marken():
    assert ruhe.marke_von("ZWISCHENSTAND: x") == "ZWISCHENSTAND"
    assert ruhe.marke_von("  **FERTIG:** x") == "FERTIG"
    assert ruhe.marke_von("Wieder: x") is None
    assert ruhe.marke_von(None) is None
    assert ruhe.marke_von("Zugang fehlt; ich komme nicht weiter") is None


# --- Beispiel 4, 8, 9: Stop-Prüfer ------------------------------------------------------------------------------

def bericht(ordner, capsys, text, **extra):
    daten = {"cwd": str(ordner.pfad), "last_assistant_message": text}
    daten.update(extra)
    nachzug._bericht(daten)
    return capsys.readouterr().out


def test_b4_ohne_marke_einmal_zurueck(ordner, capsys):
    ordner.rolle("ticket")
    aus = json.loads(bericht(ordner, capsys, "Ich habe etwas getan."))
    # Ohne Sitzungs-Kennung gibt es keinen Merker: der Halt verlangt die Neufassung.
    assert aus["decision"] == "block" and "Marke zuerst" in aus["reason"]
    assert bericht(ordner, capsys, "Ich habe etwas getan.", stop_hook_active=True) == ""
    # #5594 L3: mit Sitzungs-Kennung verlangt er nur die Marke.
    aus = json.loads(bericht(ordner, capsys, "Ich habe etwas getan.", session_id="b4"))
    assert "nur die Marke fehlt" in aus["reason"] and "neu, die Marke" not in aus["reason"]


@pytest.mark.parametrize("text", ["ZWISCHENSTAND: x", "BLOCKER: y", "ENTSCHEIDUNG: z",
                                  "FERTIG: ok\nErgebnis: a\nBefunde: keine\nBelege: https://github.com/Hans-Henschel/kalter-stern/pull/1"])
def test_marke_da_laeuft_durch(ordner, capsys, text):
    ordner.rolle("ticket")
    assert bericht(ordner, capsys, text) == ""


def test_fertig_ohne_zeilen_zurueck(ordner, capsys):
    ordner.rolle("ticket")
    aus = json.loads(bericht(ordner, capsys, "FERTIG: ok\nErgebnis: a"))
    # W13-B2 H20: ohne Ziel gibt es keinen Versandfehler (HF33), nur einen Form-Hinweis.
    assert set(aus) == {"systemMessage"}
    assert "Befunde:" in aus["systemMessage"] and "kein Starter:" in aus["systemMessage"]


def test_b8_wieder_ausgenommen(ordner, capsys):
    ordner.rolle("ticket")
    assert bericht(ordner, capsys, "Wieder: ticket-42 · Rolle Ticket") == ""


def test_stop_nur_rolle_ticket_nicht_helfer(ordner, capsys):
    assert bericht(ordner, capsys, "ohne Marke") == ""                      # Rolle Mini
    ordner.rolle("ticket")
    assert bericht(ordner, capsys, "ohne Marke", agent_id="h1") == ""       # Helfer
    assert bericht(ordner, capsys, "") == ""                                # kein Text
    assert bericht(ordner, capsys, None) == ""


def test_bericht_ueber_main_exit_0(ordner, capsys, monkeypatch):
    ordner.rolle("ticket")
    # W13-B2 HF32: der Bericht fordert strenges Lesen an; Marken-Pruefung bleibt H19.
    monkeypatch.setattr(nachzug, "_eingabe_lesen", lambda **kw: {"cwd": str(ordner.pfad), "last_assistant_message": "x"})
    assert nachzug.main(["--bericht"]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "block"


# --- Beispiele 6, 7, E3: Rollen-Datei und Texte --------------------------------------------------------------

def test_b6_b7_rollen_datei_und_texte():
    rolle = (REPO / ".opencode" / "agent" / "ks-ticket.md").read_text(encoding="utf-8")
    assert "öffnest keine anderen Tickets" in rolle and "`ENTSCHEIDUNG:`" in rolle
    assert "steht nach der Marke nichts" not in rolle and "Eine Marke steht nie ohne Inhalt." in rolle
    assert "Antworte nur mit der verlangten Zeile, schreibe den Bericht nicht neu." in rolle
    assert "nennst weder ein Ticket noch einen Titel noch ein Ziel" in rolle
    kern = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "nennen die Folge-Optionen keine anderen Tickets und keinen Weiterweg mit ihnen" in kern
    ablauf = (REPO / "regeln/uebergabe-zwischen-ticket-sitzungen/regel_uebergabe_stand_notiz_wiederaufnahme_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    assert "Ist das Ticket zu groß, legt die Sitzung kein Ticket an" in ablauf
    assert "für den Rest **zuerst** ein neues Ticket" not in ablauf


def test_stop_gruppe_in_settings():
    settings = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    befehle = [h for g in settings["hooks"]["Stop"] for h in g["hooks"] if h["command"].endswith("--bericht")]
    assert befehle and befehle[0]["timeout"] == 10

# W2 #3189: entfernte bzw. umbenannte Test-IDs sind im Commit per Test-entfernt abgemeldet (E3 Leser, E4 Halt-Spur, E2 dauerhafter Beleg).
