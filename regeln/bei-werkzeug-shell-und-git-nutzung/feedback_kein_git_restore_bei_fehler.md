---
name: KEIN `git restore` nach Schreib-Fehlfall (`ast_parse == False`)
description: "Bei AST-Parse-Fail: NIEMALS `git restore`/`checkout`/`reset --hard`/`stash` (zerstört uncommittete Working-Tree-Bauten). Im Regelfall anhalten und an den Router eskalieren."
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P1
maschinell geprüft: ""
---
# Sub-Disziplin nach validate_code_write-Fehlfall (ast_parse==False) — KEIN `git restore`

Bei einem `validate_code_write`-Fehlfall (`ast_parse == False`, `.py`) stoppt jeder Sub im Regelfall ohne Auto-Reparatur und eskaliert an den Router, damit kein Ersatz-Code über den Fehler gelegt wird; `git restore <file>` (bei uncommitteten Vorarbeiten, KS-Standard-Annahme), `git checkout <file>` und `git reset --hard` sind verboten. Das ist allgemeine Sub-Disziplin.

**Wurzel:** `git restore <file>` nimmt Index-Stand → bei Working-Tree-Bauten ohne committed-Stand zerstört das die ganze Welle-Arbeit.

**Regel:** Bei `validate_code_write`-Fehlfall (`ast_parse == False`, .py):
1. **Anhalten statt Auto-Reparatur:** Damit kein Ersatz-Code über den Fehler gelegt wird, repariert der Sub im Regelfall nicht selbst.
2. **NIEMALS `git restore <file>`** wenn der Working-Tree-Stand uncommittete Vorarbeiten enthält (Standard-Annahme bei KS).
3. **NIEMALS `git checkout <file>` / `git checkout HEAD <file>`** (synonym destruktiv).
4. **NIEMALS `git reset --hard`** (zerstört Working-Tree komplett).
5. **Im Regelfall sofort an den Router eskalieren,** damit die Recovery mit dem Soll-Stand beginnt, mit File-Pfad + Pattern + Kontext.
6. **Optional vor Eskalation:** `cp -n <file> <file>.muster-b-backup` für Forensik (`-n` überschreibt keine vorhandene Sicherung; bleibt die Sicherung aus, weil sie schon existiert, einen neuen Namen mit Zeitstempel wählen).

**Wenn Router-Recovery nötig:**
- Pre-Welle-Cross-Grep-Output des Routers zeigt Soll-Stand
- der Bericht der Vorgänger-Welle (`_runtime/<welle>_sub_bericht.md`, Regel „Audit-Tor, Landung und Abschluss“) zeigt Diff-Spec
- Rekonstruktive Sub-Welle Klasse 3-4 (je nach Diff-Größe)

**Anti-Pattern bei Welle-Schaden:**
- Sub baut "schnell mal ein bisschen Ersatz-Code" → erzeugt mehr Pflaster als Recovery
- Mehrere Recovery-Versuche ohne Eskalation → wachsendes Loch
- `git stash` als Recovery-Ersatz (gesperrt, weil der Stash-Stapel `refs/stash` allen Worktrees gehört, `feedback_kein_git_stash`; Wächter `scripts/hooks/stash_block.py`)

**Empfehlung Brief-Ergänzung:**
Bei Klasse-3+-Wellen mit Code-Writes: Brief erwähnt explizit „Bei `ast_parse==False`/`null_bytes>0` im Regelfall eskalieren, KEIN `git restore` / `git checkout` / `git reset` / `git stash`. Pre-Welle-Stand bewahren oder Router rufen."

Abweichung vom Regelfall der Hinweis-Teile (Anhalten statt Auto-Reparatur, Eskalation an den Router; nicht die Verbote von `git restore`/`checkout`/`reset --hard`/`stash`) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).

**Herkunft (ungeprüfte Praxis, 2026-05-10):**
> **Herkunft:** Ausgegliedert aus `regeln/_archive/feedback_codex_zombie_recovery.md` (W-NEU-CODEX-RAUS-1, 2026-07-29; Datei seit W3 Etappe 1c, 2026-09-27, in `regeln/_archive/`). Der Codex-spezifische Teil jener Datei wurde archiviert (Codex-CLI seit 2026-07-24 ausgegliedert, W-NEU-ARCHIV-1); dieser Abschnitt ist **allgemeine Sub-Disziplin**, nicht Codex-spezifisch, und bleibt gültig.

**Anlass:** S4.B.3-Welle 2026-05-10 — Sub-Agent hat nach Muster-B-Fehler (AST-Parse-Fail; heute: `validate_code_write` `ast_parse==False`) `git restore regie_tool_handlers/_story.py` versucht zur Recovery. Folge: Working-Tree-Stand mit S1A+S2-Vorarbeiten überschrieben mit HEAD-Commit-Stand (8 Welle-Bauten älter). Repo-State HEAD selbst war OK, aber File-Stand war 9 Wellen rückgesetzt. Recovery brauchte rekonstruktive Sub-Welle Klasse 4.
Aus dem Kopf und dem Regelteil hierher verschoben (Nachbesserung nach Audit R1: der Sicherungsname `.muster-b-backup` bleibt, nur mit `cp -n`) (W7-E1 2026-12-01, Zweifel C 6.4, Ausnahme (a)/(c)): description-Ende „Ausgegliedert aus der archivierten `feedback_codex_zombie_recovery.md` (W-NEU-CODEX-RAUS-1, 2026-07-29; Codex-CLI seit 2026-07-24 ausgegliedert, W-NEU-ARCHIV-1)." · name „KEIN `git restore` bei safe_file_ops Muster-B-Fehler" (`safe_file_ops` und „Muster-B" gibt es nicht mehr) · „nicht Codex-spezifisch" · „temp_reports/<vorgänger-welle>.md zeigt Diff-Spec" (`temp_reports/` gibt es nicht).
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (a), Beschriftung): „**Verschärfte Regel:**“ (Klassen-Sweep nach Audit R1).
Abgelöst am 2026-12-02 (W8), Grund: F2/F6: „wird genauso überschrieben bei restore“ war als Grund unbelegt und widersprach dem Grund der Stash-Regel (`feedback_kein_git_stash`: der Stash-Stapel `refs/stash` wird von allen Worktrees geteilt; gemessen: `git rev-parse --git-common-dir` im Ticket-Ordner zeigt den `.git` des Hauptordners, `git for-each-ref refs/stash` liefert dort den gemeinsamen Eintrag; Wächter `scripts/hooks/stash_block.py:10-15`); alter Wortlaut: „`git stash` als Recovery-Ersatz (wird genauso überschrieben bei restore)“
