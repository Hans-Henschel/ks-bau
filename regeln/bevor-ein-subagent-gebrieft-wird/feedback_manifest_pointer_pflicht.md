---
name: Manifest-Pointer-Pflicht (1x pro Session statt pro Welle)
description: "Domain-Manifeste und Briefing-Reminder einmal pro Session lesen, danach Pointer auf die gelesene Fassung; Re-Read nur nach Manifest-Edit."
type: feedback
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

Domain-Manifeste (.opencode/agent/<domain>.md), _subagent_briefing_reminder.md werden **1x pro Session** voll gelesen - danach im Brief nur Pointer + Kern-Auszug aus der in der Session gelesenen Fassung; bei Zweifel an einem Satz gilt die Datei, nicht die Erinnerung (Kern `AGENTS.md` §„Projekt“, „Direkter Dateizugriff statt Gedächtnis“). Kein Re-Read pro Welle. Ausnahme: Manifest-Edit zwischen Wellen, dann ist der Re-Read Pflicht (siehe „How to apply“ und „Mess-Stab“).

**Why:** Wenn die Manifeste sich nicht zwischen Wellen aendern, ist Re-Read Verschwendung.

**How to apply:**
- Erste Welle einer Session: Manifeste voll lesen.
- Folge-Wellen derselben Session: Pointer + Kern-Auszug aus der gelesenen Fassung im Brief, Sub liest Manifest selbst (Pflicht-Lese-Bestaetigung greift unabhaengig).
- Bei Manifest-Edit zwischen Wellen: Re-Read Pflicht - Notiz im Hauptchat.
- Briefing-Reminder Re-Read nicht noetig (Sub liest selbst).

**Mess-Stab:** Hat sich der Manifest-Inhalt seit dem letzten Read in dieser Session geaendert? Wenn nein, kein Re-Read.

**Herkunft (ungeprüfte Praxis, 2026-05-05):** Welle 7 Beleg 2026-05-05_b: 4 Manifest-Reads (ks-knowledge-personas + Reminder + Auditor + ks-regie-agent). Wurzel: Welle 16d Hebel C (PROT_2026-05-05).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:8 @ 5858d81034` („Direkter Dateizugriff (`grep`/`ast.parse`/Read) statt Gedächtnis“), alter Wortlaut: „Kern-Auszug aus Erinnerung“ (Beschreibung, Regelsatz und Punkt „Folge-Wellen“).
Zusatz am 2026-12-02 (W8), Grund: F6: „Kein Re-Read pro Welle.“ (erster Absatz) gegen „Bei Manifest-Edit zwischen Wellen: Re-Read Pflicht“ (How to apply) und den Mess-Stab derselben Datei; die Ausnahme steht jetzt am Satz
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „Domain-Manifeste, Briefing-Reminder und Auditor-Manifest einmal pro Session lesen“ · „_subagent_briefing_reminder.md, ks-code-auditor.md werden“ · „- Auditor-Manifest: 1x pro Session reicht.“
