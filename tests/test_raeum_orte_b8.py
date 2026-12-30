"""B8: Eintrag C1 in `scripts/raeum_orte.json` und Spiegel der Liste gegen die geprüfte ps1 (nur Textdateien, kein PowerShell)."""

# Rückverfolgung: test_b8_liste_ids_o1_c1 | Ticket-Text #4387 | „nichts darüber hinaus“
# Rückverfolgung: test_b8_liste_c1_inhalt | Hauptplan 5.1 (Tabelle, file Z. 144) | „C:-Temp: `raeumen` nach Bau und Trockenlauf (Hans' Go 7653422103, genau die 7-Tage-Regel mit Sitzungsschutz)“
# Rückverfolgung: test_b8_liste_c1_nie_chats_und_opencode_protokolle | Ticket-Text #4387 | „Chats und opencode-Protokolle nie“
# Rückverfolgung: test_b8_spiegel_alter_tage_gleich_ps1 | scripts/temp_aufraeumen_lib.ps1 Z. 108 | „$script:TAGE = 7“
# Rückverfolgung: test_b8_spiegel_nie_gleich_forbidden_der_lib | scripts/temp_aufraeumen_lib.ps1 Z. 122–123 | „$script:forbidden = @("$home_\.claude\projects", …)“
# Rückverfolgung: test_b8_spiegel_einheiten_der_lib_in_quelle | scripts/temp_aufraeumen_lib.ps1 Z. 256 | „foreach ($n in 'E1a-Temp-claude', 'E1b-Temp-opencode', 'E1c-Temp-rest', 'E1d-pytest')“
# Rückverfolgung: test_b8_spiegel_schutz_funktionen_existieren_in_lib | scripts/temp_aufraeumen_lib.ps1 Z. 181, 367 | „function Get-Schutzgrund“ und „function Get-Physisch“
# Rückverfolgung: test_b8_spiegel_ps1_parameter_fuer_worker | scripts/temp_aufraeumen.ps1 Z. 8–14 | „[switch]$Ausfuehren, [string]$TempRoot = $env:TEMP, … [string]$Protokoll = …“

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LISTE = ROOT / "scripts" / "raeum_orte.json"
PS1 = ROOT / "scripts" / "temp_aufraeumen.ps1"
LIB = ROOT / "scripts" / "temp_aufraeumen_lib.ps1"

# O1 so, wie er mit B3 ausgeliefert wurde (Stand tests/test_raeum_orte.py::test_b3_liste_o1_inhalt, ergänzt um die übrigen Felder).
O1_ERWARTET = {
    "id": "O1",
    "laufwerk": "D:",
    "wurzel": "D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees",
    "einheit": "worktree",
    "mechanik": "orca-worktree-rm",
    "alter_tage": None,
    "schutz": ["S1 Ticket CLOSED", "S2 git status leer", "S3 Zweig in origin/main",
               "S4 nur bekannte ignorierte Dateien", "S5 keine arbeitende Sitzung", "keine Orca-Repo-Wurzel",
               "Sonderfall 1831", "Fremd-Werkstueck nur Einzel-Lauf"],
    "nie": ["Bau_System", "Bau_System.fremd", "_gesichert", "_haupt"],
    "quelle": "O1, kein Alterslimit · Vorgabe B3 / Go #4220 · echtes Loeschen nur mit --ausfuehren und "
              "kern_raeum_orte_eingebaut(); Schutzkette bleibt verbindlich",
    "stellung": "raeumen",
    "go": "https://github.com/Hans-Henschel/kalter-stern/issues/4220#issuecomment-7660382890",
}
C1_GO = "https://github.com/Hans-Henschel/kalter-stern/issues/3516#issuecomment-7653422103"


def _orte():
    return json.loads(LISTE.read_text(encoding="utf-8"))["orte"]


def _c1():
    return {e["id"]: e for e in _orte()}["C1"]


def test_b8_liste_ids_o1_c1():
    # Fehler: C1 oder C2 fehlt, C2 steht nicht nach C1, oder es steht ein weiterer (z. B. D:-)Eintrag in der Liste, oder O1 wurde angefasst.
    # C2 ist Hans' Freigabe vom 2026-12-16 fuer D:\Temp (Ziel der Benutzer-Variable TEMP): https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404
    # E4b/E4-1: M1 ist Hans' Freigabe vom 2026-12-29 fuer alle Projekte
    # unter Bau_System.fremd ausser kalter-stern (Entschieden 1/5).
    # Fängt nicht: die Werte von C1 und C2.
    orte = _orte()
    assert [e["id"] for e in orte] == ["O1", "C1", "C2", "M1"]
    assert {e["id"] for e in orte if e["laufwerk"] == "D:"} == {"O1", "C2", "M1"}
    assert orte[0] == O1_ERWARTET
    m1 = orte[-1]
    assert m1["wurzel"] == "D:/00_AI_Projekte/01_Bau_System/Bau_System.fremd"
    assert m1["go"] == "https://github.com/Hans-Henschel/kalter-stern/issues/5401#issuecomment-8200766901"
    assert m1["nie"] == ["_haupt", "kalter-stern", "Bau_System", "_gesichert"]


def test_b8_liste_c1_inhalt():
    # Fehler: C1 hat falsches Laufwerk/Wurzel/Mechanik/Alter/Stellung oder einen anderen Go-Beleg als Hans' Kommentar 7653422103.
    c1 = _c1()
    assert c1["laufwerk"] == "C:"
    assert c1["wurzel"] == "C:/Users/hansh/AppData/Local/Temp"  # benutzerpfad-ok: Spiegel der festen C1-Wurzel aus scripts/raeum_orte.json
    assert c1["mechanik"] == "ps1-kindprozess"
    assert c1["alter_tage"] == 7
    assert c1["stellung"] == "raeumen"
    assert c1["go"] == C1_GO


def test_b8_liste_c1_nie_chats_und_opencode_protokolle():
    # Fehler: einer der drei Chat-/Protokoll-Orte fehlt in `nie` (Chats und opencode-Protokolle würden räumbar).
    nie = _c1()["nie"]
    for pfad in ("~/.claude/projects", "~/AppData/Roaming/orca/claude-profiles", "~/.local/share/opencode"):  # benutzerpfad-ok: Spiegel der festen Schutz-Pfade aus scripts/raeum_orte.json
        assert pfad in nie


def test_b8_spiegel_alter_tage_gleich_ps1():
    # Fehler: Liste sagt 7 Tage, die ps1 wurde auf einen anderen Wert gestellt (oder umgekehrt).
    # Fängt nicht: die Wirkung der ps1.
    treffer = re.findall(r"\$script:TAGE\s*=\s*(\d+)", LIB.read_text(encoding="utf-8"))
    assert len(treffer) == 1
    assert int(treffer[0]) == _c1()["alter_tage"]


def test_b8_spiegel_nie_gleich_forbidden_der_lib():
    # Fehler: Liste und ps1 laufen auseinander (neue verbotene Wurzel nur in einer der beiden).
    text = LIB.read_text(encoding="utf-8")
    block = re.search(r"\$script:forbidden\s*=\s*@\((.*?)\)", text, re.DOTALL)
    assert block
    pfade = {"~/" + p.replace("\\", "/") for p in re.findall(r'"\$home_\x5c([^"]+)"', block.group(1))}  # benutzerpfad-ok: Spiegel der festen Schutz-Pfade aus scripts/raeum_orte.json
    assert len(pfade) == 6
    assert pfade == set(_c1()["nie"])


def test_b8_spiegel_einheiten_der_lib_in_quelle():
    # Fehler: die ps1 sammelt eine fünfte (oder andere) Einheit, die `quelle` der Liste nicht nennt.
    text = LIB.read_text(encoding="utf-8")
    zeile = re.search(r"foreach\s*\(\$n\s+in\s+([^)]*)\)", text)
    assert zeile
    lib_namen = set(re.findall(r"'(E1[a-z]-[\w-]+)'", zeile.group(1)))
    assert len(lib_namen) == 4
    quelle = _c1()["quelle"]
    assert set(re.findall(r"E1[a-z]-\w+(?:-\w+)*", quelle)) == lib_namen


def test_b8_spiegel_schutz_funktionen_existieren_in_lib():
    # Fehler: `schutz` verweist auf eine Funktion, die es in der ps1-Bibliothek nicht (mehr) gibt.
    lib = LIB.read_text(encoding="utf-8")
    namen = {n for s in _c1()["schutz"] for n in re.findall(r"\(([A-Z][a-z]+-[A-Za-z]+)\)", s)}
    assert namen >= {"Get-Schutzgrund", "Get-Physisch"}
    for name in namen:
        assert re.search(rf"^function\s+{re.escape(name)}\b", lib, re.MULTILINE), name


def test_b8_spiegel_ps1_parameter_fuer_worker():
    # Fehler: die ps1 benennt einen Parameter um, den der Worker-Aufruf von C1 braucht (-TempRoot, -Ausfuehren, -Protokoll).
    # Hängt an C1 (mechanik ps1-kindprozess), weil nur dieser Eintrag die Parameter benutzt.
    assert _c1()["mechanik"] == "ps1-kindprozess"
    block = re.search(r"^param\((.*?)^\)", PS1.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert block
    for param in ("Ausfuehren", "TempRoot", "Protokoll", "VerlaufWurzeln"):
        assert re.search(rf"\$\s*{param}\b", block.group(1)), param
