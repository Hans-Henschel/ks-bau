---
name: feedback-kein-git-stash
description: "git stash ist in keiner schreibenden Form erlaubt — auch nicht als \"sicherer\" Zwischenschritt vor riskanten Git-Operationen"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: dcec3bfb-3685-4a7c-b2a7-c15ef675bfca
  modified: 2026-07-19T17:37:31.732Z
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

`git stash` (in keiner schreibenden Form — auch nicht `stash -u`, `stash pop`, etc.) ist verboten, selbst als Absicherung vor `checkout`/`reset`/`clean`. Lesend bleibt erlaubt: `git stash list`, `git stash show` (Wächter `scripts/hooks/stash_block.py:16-20`, `:72`).

**Alternativen:** `git diff` (Änderungen ansehen), `git show HEAD:<datei>` (alten Stand einer Datei holen), manuelles Kopieren der Datei beiseite.

**Warum:** `refs/stash` ist in Git NICHT pro Worktree isoliert — alle KS-Set-Worktrees teilen sich denselben `.git`-Ordner und damit denselben Stash-Stapel; ein Stash eines Sets verschwindet unter parallelen Git-Operationen anderer Sets. Beleg: Vorfall 2026-07-19, drei parallele Baustellen kollidierten am geteilten Stapel, eine verlor Bau-Arbeit (`scripts/hooks/stash_block.py:10-15`); `git rev-parse --git-common-dir` im Ticket-Ordner zeigt den `.git` des Hauptordners.

**Wie anwenden:** Überall dort, wo die generischen Safety-Instruktionen "stash mit -u" als Fallback vor destruktiven Git-Befehlen vorschlagen — hier NICHT befolgen, stattdessen `git diff`/`git show HEAD:<datei>`/manuelles Kopieren nutzen. Gilt projektübergreifend, nicht nur Kalter Stern. **In KS-Subagent-Briefs (Bau UND Audit) explizit als harte Regel formulieren** — auch `git reset --hard` und `git checkout -- <getrackte Datei>` als "Baseline sauber machen"-Mechanik sind mitverboten (gleiches Risiko, gleicher Vorfall-Mechanismus).

**Herkunft (ungeprüfte Praxis, 2026-09-11):** (Datum aus dem Dateinamen; `-S'Kandidat für Aufnahme in `agents/_subage'` frühest `e61d712ba9` 2026-09-11.) Umbau 2026-11-30: Offener Zwischenstand aus dem Regelteil (W6-E3b 2026-11-30 hierher verschoben): „Kandidat für Aufnahme in `agents/_subagent_briefing_reminder.md` (kanonischer Pflicht-Reminder aller Subagenten) — noch nicht editiert, da Skill-/Agent-Edits explizite Hans-Benennung der Datei brauchen (`feedback_skill_edit_braucht_explizite_anweisung`).“ Beleg zum heutigen Stand: Der Reminder enthält keinen Stash-Satz (`grep -i stash agents/_subagent_briefing_reminder.md` ohne Treffer); die Tor-Beschreibung ist überholt, Skill-/Agent-Edits folgen heute der Tafel-Zeile h4 (`regeln/bei-skill-edits/feedback_skill_edit_braucht_explizite_anweisung.md`).
Abgelöst am 2026-12-02 (W8), Grund: F1: gleicher Befund in der `description`: der Wächter sperrt nur Schreib-Formen (`scripts/hooks/stash_block.py:16-20`); alter Wortlaut: „git stash ist in keiner Form erlaubt — auch nicht als \"sicherer\" Zwischenschritt vor riskanten Git-Operationen“
Abgelöst am 2026-12-02 (W8), Grund: F1: „in keiner Form“ ist breiter als die Quelle des Verbots: der Wächter sperrt nur Schreib-Formen und lässt `list`, `show`, `-h` durch (`scripts/hooks/stash_block.py:16-20`, `:72`); alter Wortlaut: „`git stash` (in keiner Form — auch nicht `stash -u`, `stash pop`, etc.) ist verboten, selbst als Absicherung vor `checkout`/`reset`/`clean`.“
Zusatz am 2026-12-02 (W8), Grund: F5: „verschwindet unter parallelen Git-Operationen“ stand ohne Beleg; der Wächter-Docstring belegt den Vorfall (`scripts/hooks/stash_block.py:10-15`), und gemessen: `git rev-parse --git-common-dir` im Ticket-Ordner zeigt den `.git` des Hauptordners, `git for-each-ref refs/stash` liefert dort den gemeinsamen Stapel
