---
name: Skill-/Agent-Edit folgt h4; bei an explizite Hans-Anweisung
description: "Skill-/Agent-Datei editieren folgt der Tafel-Zeile h4: bei `an` (oder wo die Tafel nicht gilt) verlangt es einen ausdrücklichen Hans-Satz, der die Aktion benennt (in drei belegten Versuchen am 2026-06-14 genügte eine Menü-Wahl nicht), bei `semi`/`aus` entscheidet das Set wie bei Regel-Entwürfen; nie via Bash umgehen. Realer Skill-Ort: Repo-`.claude/`."
type: feedback
originSessionId: e8a71f57-3636-455e-b847-0fb30ebb8c89
lagen:
  - Bei Skill-Edits
bindung: P2
maschinell geprüft: ""
---

**Kern:** Eine verhaltenssteuernde Skill-/Agent-Datei (`.claude/skills/*/SKILL.md`, `.claude/agents/*.md`) zu editieren folgt der Tafel-Zeile h4: bei `an` (oder wo die Tafel nicht gilt) verlangt es eine **ausdrückliche, direkte Hans-Anweisung, die die Aktion benennt** (z.B. „Editiere die ks-erklaeren SKILL.md: …"). In drei belegten Versuchen am 2026-06-14 blockierte der Claude-Code-Auto-Mode-Klassifizierer solche Edits als „Self-Modification", bis Hans den Edit ausdrücklich benannte (Herkunft); eine konversationelle Menü-Auswahl („a"/„c") genügte in diesen Versuchen nicht (zum heutigen Verhalten liegt keine Messung vor). Bei `semi`/`aus` entscheidet das Set wie bei Regel-Entwürfen (Diff zuerst, Gegencheck, Protokoll-Zeile `halte_tafel.py protokoll --schluessel h4`, Löschungs-Tor). Blockiert der Auto-Mode-Klassifizierer den Edit dennoch technisch, legt die Sitzung eine Handgriff-Zeile ab (`python scripts/halte_tafel.py handgriff`) und arbeitet am Rest weiter.

**Nie via Bash umgehen** (Out-File/sed/`>`/`cp`): das wäre das Aushebeln der Self-Modification-Sicherung, nicht ihre Erfüllung.

## Der eine reale Skill-Ort

Die KS-Skills und Rollen-Adapter für Claude Code liegen im Repo: Skills unter `.claude/skills/<name>/SKILL.md`, Rollen-Adapter unter `.claude/agents/ks-*.md`. Sie stehen in Git und kommen mit jedem Ticket-Ordner mit; es gibt keinen zweiten Ort, keinen Cache-Spiegel und keine Junction.

## Warum

Belegt in drei Versuchen (Herkunft): Der Auto-Mode-Klassifizierer blockierte die Edits, bis Hans den Edit ausdrücklich benannte; ein angeklickter Menüpunkt genügte in diesen Versuchen nicht. Zum heutigen Verhalten liegt keine Messung vor; deshalb wird die direkte Anweisung eingeholt.

## How to apply

- Skill-/Agent-Edit nötig? Bei h4 `an` (oder wo die Tafel nicht gilt): Hans NICHT als Menü-Option anbieten (in den belegten Versuchen wurde das geblockt), sondern direkt um die explizite Anweisung bitten: „dafür brauche ich von Dir den Satz ‚Editiere die Datei X: …'". Bei `semi`/`aus` entscheidet das Set selbst (Diff, Gegencheck, Protokoll-Zeile); bei technischer Sperre Handgriff-Zeile.
- Nach dem erlaubten Edit: den geänderten Skill am realen Ort oben verifizieren (Read) — kein Cache-Sync, weil es keinen Cache-Zwilling gibt.
**Herkunft (ungeprüfte Praxis, 2026-06-14):** Belegt 2026-06-14 (SYS-STATUS-001 B2 Skill-Doku-Refresh; gilt für h4 `an`): drei blockierte Versuche, bis Hans „Editiere die … SKILL.md: …" explizit schrieb. Die drei Archiv-Regeln der Verwandt-Zeile wurden am 2026-08-17 als überholt geschlossen (SYS-SKILL-SKRIPT-01 W7).
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Abschnitt „Verwandt“: „`_archive/feedback_skill_deploy_workflow.md` · `_archive/feedback_skill_cache_pfad_lookup.md` · `_archive/feedback_cache_via_junction.md` — alle drei überholt und im Archiv; sie beschrieben Deploy-/Cache-Orte, die es real nicht mehr gibt. Diese Datei trägt den geltenden Stand.“ (Verweise auf archivierte Regeln, Ausnahme (c); die Verwandt-Zeile oben in diesem Block bezieht sich darauf) · Beispiel „Editiere die ks-doc-sweep SKILL.md: …“ (Skill gibt es nicht, jetzt `ks-erklaeren`, Ausnahme (c)).
Abgelöst am 2026-12-02 (W8), Grund: `ls skills` im Repo-Wurzelordner: Pfad fehlt (`test -e skills` → nicht vorhanden); Skills liegen unter `.claude/skills/`, Rollen-Adapter unter `.claude/agents/` (`ls .claude/skills .claude/agents`; Abschnitt „Der eine reale Skill-Ort“ derselben Datei); alter Wortlaut: „Eine verhaltenssteuernde Skill-/Agent-Datei (`skills/*/SKILL.md`, `agents/*.md`) zu editieren folgt der Tafel-Zeile h4: bei `an` (oder wo die Tafel nicht gilt) verlangt es eine **ausdrückliche, direkte Hans-Anweisung, die die Aktion benennt** (z.B. „Editiere die ks-erklaeren SKILL.md: …").“
Abgelöst am 2026-12-02 (W8), Grund: Herkunft belegt drei blockierte Versuche (2026-06-14, SYS-STATUS-001 B2, bis Hans den Edit ausdrücklich benannte); eine Messung zur Zahl der Fälle oder zum heutigen Klassifizierer-Verhalten liegt nicht vor, der Satz war allgemeiner als der Beleg; alter Wortlaut: „Der Claude-Code-Auto-Mode-Klassifizierer blockiert solche Edits sonst als „Self-Modification"; eine konversationelle Menü-Auswahl („a"/„c") **erfüllt den Guard NICHT**.“
Abgelöst am 2026-12-02 (W8), Grund: gleiche Begrenzung auf die drei belegten Versuche (siehe vorige Zeile); alter Wortlaut: „Der Guard greift nur bei einer benannten, direkten Anweisung — ein Menüpunkt, den Hans anklickt, zählt nicht.“
Abgelöst am 2026-12-02 (W8), Grund: F5: Fettdruck „erfüllt den Guard NICHT“ war allgemeiner als der Beleg (drei Versuche, Herkunft; keine Messung zum heutigen Klassifizierer); alter Wortlaut: „Der Claude-Code-Auto-Mode-Klassifizierer blockiert solche Edits (belegt: drei blockierte Versuche am 2026-06-14, bis Hans den Edit ausdrücklich benannte, Herkunft) als „Self-Modification"; eine konversationelle Menü-Auswahl („a"/„c") **erfüllt den Guard NICHT**.“
Abgelöst am 2026-12-02 (W8), Grund: F5: „(wird geblockt)“ war allgemeiner als der Beleg (drei Versuche am 2026-06-14); alter Wortlaut: „Skill-/Agent-Edit nötig? Bei h4 `an` (oder wo die Tafel nicht gilt): Hans NICHT als Menü-Option anbieten (wird geblockt), sondern direkt um die explizite Anweisung bitten: „dafür brauche ich von Dir den Satz ‚Editiere die Datei X: …'".“
Abgelöst am 2026-12-02 (W8), Grund: Audit R1: Satz behauptete das heutige Guard-Verhalten allgemein; Beleg sind nur drei Versuche am 2026-06-14, keine Messung zum heutigen Verhalten (Zeile „Kern“ derselben Datei); alter Wortlaut: „Belegt in drei Versuchen (Herkunft): Der Guard greift nur bei einer benannten, direkten Anweisung — ein Menüpunkt, den Hans anklickt, zählt nicht.“ (W8-Zwischenstand-Wortlaut)
Abgelöst am 2026-12-02 (W8), Grund: Audit R1: `description` behauptete allgemein „Menü-Wahl reicht nicht“; Beleg nur drei Versuche am 2026-06-14; alter Wortlaut (Vor-W8-Fassung und W8-Zwischenstand): „Skill-/Agent-Datei editieren folgt der Tafel-Zeile h4: bei `an` (oder wo die Tafel nicht gilt) verlangt es einen ausdrücklichen Hans-Satz, der die Aktion benennt (Menü-Wahl reicht nicht), bei `semi`/`aus` entscheidet das Set wie bei Regel-Entwürfen; nie via Bash umgehen. Realer Skill-Ort: Repo-`.claude/`.“
