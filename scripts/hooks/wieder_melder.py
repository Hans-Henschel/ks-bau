#!/usr/bin/env python3
"""W-WIEDEREINSTIEG-1 E2 - Start-Ausloeser Claude (SessionStart): Wiedereinstieg ohne Tippen.

Reine Stdlib, kein Fremd-SDK. Matcher im Eintrag (.claude/settings.json): startup|resume|clear|compact.

Zweck: Nach Start, /clear und /compact legt die Claude-App die Kurzform von
`python scripts/ticket_sitzung.py wieder --kurz` (erste Zeile beginnt mit "Wieder:") als
additionalContext in den Kontext - Rolle, juengster Stand und Ordner-Stand der Ticket-Sitzung.
Der Text kommt unveraendert aus ticket_sitzung.py; der Melder erzeugt keinen eigenen Inhalt.
Der Melder HAELT NICHTS AN: kein decision-Feld, kein stderr im Normalfall - IMMER exit 0.

Schweigen (stumm, exit 0):
  * stdin traegt agent_id (Unter-Agent; Helfer bekommen keine Rollen-Zeile)
  * Umgebungs-Marke KS_SELBSTLAUF_STILL=1 (Fremd-CLI-Kindlauf, gesetzt in scripts/cli_adapter.py _spawn;
    Pruefer- und Bau-Laeufe ueber die Kommandozeile bekommen keine Rollen-Zeile)
  * keine Ticket-Kennung (`ticket-<nr>`) aus dem cwd der Hook-Eingabe (fehlt es: Prozess-cwd)
  * Rueckgabecode != 0 oder leere Ausgabe des Unterlaufs
  * JEDER Fehler
FAIL-OPEN ist hier ausdruecklicher Auftrag (Systemgrenze): der Melder haengt am Sitzungsstart und darf nie
stoeren.

Grenze: keine eigene Zeitgrenze. Die Grenze ist `timeout: 15` des Eintrags in .claude/settings.json (Plan B8:
0,7 s bash + 1,7 s Start + drei Git-Aufrufe + 8 s Netz = 13,1 s, aufgerundet); `wieder --kurz` hat sein eigenes
8-s-Netzlimit. Laeuft der Hook ueber die Grenze, verwirft die App ihn, die Sitzung startet trotzdem.

Werkzeug-Wahl (SYS-OPENHANDS-01 E7.12a): `--werkzeug codex` gibt denselben Text als Klartext-Stdout aus,
fest UTF-8 kodiert (Codex liest UTF-8; die Windows-Konsolen-Codepage wuerde Bytes mischen). Codex dokumentiert
Klartext-Stdout bei SessionStart als Entwickler-Kontext (learn.chatgpt.com/docs/hooks, 2026-11-28); JSON
`hookSpecificOutput.additionalContext` ist dort ungemessen. Ohne das Argument bleibt die Claude-Form (genau
ein JSON mit additionalContext) unveraendert.
`--werkzeug antigravity` (E7.12d) gibt dieselbe Klartext-Form; gerufen wird es von
scripts/hooks/agy_lifecycle_adapter.py, das den Text in die Antigravity-Form uebersetzt. Ein Unter-Agent
kommt dort als nicht leeres `parentConversationId` und schweigt wie bei `agent_id`.

Ticket-Kennung: scripts.set_schalter.ticket_kennung_aus_cwd (Ticket-Ordner `<Hauptordner>.worktrees/<nr>`).
Keine Orient-/Briefing-Importe (Abnahme A2 grept diese Datei).
Selbsttest: tests/test_wieder_melder.py
"""
import json
import os
import subprocess
import sys

HOOKS_ORDNER = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HOOKS_ORDNER))
SKRIPT = os.path.join(REPO_ROOT, "scripts", "ticket_sitzung.py")

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

try:
    from scripts.set_schalter import ticket_kennung_aus_cwd  # noqa: E402 (eine Quelle der Ticket-Kennung)
except Exception:  # fail-open Systemgrenze: fehlt er, bleibt der Melder stumm
    ticket_kennung_aus_cwd = None

STILL_ENV = "KS_SELBSTLAUF_STILL"


def hole_text(cwd):
    """Kurzform von `ticket_sitzung.py wieder` im Ticket-Ordner; der Text, sonst leer. Keine eigene Zeitgrenze."""
    p = subprocess.run([sys.executable, SKRIPT, "wieder", "--kurz"], cwd=cwd,
                       capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return ""  # Fehler im Unterlauf: kein (womoeglich unvollstaendiger) Text, der Melder bleibt stumm
    return p.stdout.decode("utf-8", errors="replace").strip()


def schreibe_zeile(text):
    """Genau ein JSON auf stdout. ASCII-Escapes (ensure_ascii=True): byte-gleich unter jeder stdout-Kodierung,
    Umlaute und Sonderzeichen des Texts bleiben als JSON-Escapes erhalten."""
    zeile = json.dumps(
        {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}},
        ensure_ascii=True, separators=(",", ":"))
    sys.stdout.write(zeile + "\n")


def schreibe_klartext(text):
    """Codex: der Text selbst als Klartext-Stdout (dokumentierter Entwickler-Kontext), kein JSON.

    Der Strom wird VORHER fest auf UTF-8 gestellt. Ein Ausweichen erst nach `UnicodeEncodeError` genuegt
    nicht: Windows-cp1252 kann `·` und `—` darstellen, Umlaute ebenso - der Text kaeme dann als cp1252-Bytes
    heraus, die kein gueltiges UTF-8 sind, und Codex liest UTF-8. Kann der Strom nicht umgestellt werden,
    bleibt der Melder stumm (FAIL-OPEN des Anlasses)."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _verarbeite(werkzeug=None):
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")  # UTF-8 unabhaengig von der Konsolen-Kodierung
    try:
        daten = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    if not isinstance(daten, dict):
        return 0
    if "agent_id" in daten or daten.get("parentConversationId"):
        return 0  # Unter-Agent: schweigt
    if os.environ.get(STILL_ENV) == "1":
        return 0  # Fremd-CLI-Kindlauf: schweigt
    if ticket_kennung_aus_cwd is None:
        return 0
    cwd = daten.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        cwd = os.getcwd()
    if not ticket_kennung_aus_cwd(cwd):
        return 0  # kein Ticket-Ordner: nichts zu melden
    text = hole_text(cwd)
    if text:
        if werkzeug in ("codex", "antigravity"):
            schreibe_klartext(text)
        else:
            schreibe_zeile(text)
    return 0


def _werkzeug_wahl(argv):
    """Wert hinter `--werkzeug` (z. B. "codex"); None ohne Argument."""
    for index, arg in enumerate(argv):
        if arg == "--werkzeug" and index + 1 < len(argv):
            return argv[index + 1]
    return None


def main(argv=None):
    werkzeug = _werkzeug_wahl(sys.argv[1:] if argv is None else argv)
    # FAIL-OPEN-Vertrag (ausdruecklicher Auftrag, Systemgrenze): jeder eigene Fehler -> exit 0, stumm.
    try:
        return _verarbeite(werkzeug)
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
