---
name: feedback_kalibrierung_darf_verfallen
description: "In-Session-Kalibrierung DARF bei /compact verfallen — die Basis (Kernel/Regeln) muss die Disziplin tragen, nicht manuelles Nachziehen."
lagen:
  - Bei Kontext-Füllstand und Compact
bindung: P2
maschinell geprüft: ""
---

In-Session-Kalibrierung (seine mid-Session-Korrekturen: „kürzer", „keine Floskel", „lies nur das Ende") **darf bei `/compact` verfallen** — das ist gewollt, nicht zu verhindern. Sessions sollen aus der **Basis** funktionieren (Kernel + Regeln), nicht weil Hans die Disziplin manuell immer wieder nachzieht. Was er nachzieht, darf wieder wegfallen — weil dadurch Basis-Probleme **schneller spürbar** werden.

**Why:** Anti-Crutch-Prinzip. Wenn transiente Patches den Compact silent überleben würden, würden sie eine Basis-Deffizienz **maskieren**. Verfallen-Lassen hält die Lücke sichtbar → sie wird dann richtig behoben (an der Basis als Regel) oder bewusst akzeptiert. Der Kernel selbst überlebt Compact ohnehin (AGENTS.md wird pro Anfrage neu aufgelöst; die Regeln aus `regeln/` lädt kein Werkzeug von selbst, sie kommen über den Wegweiser neu hinein, Kern „Gedächtnis“) — die Basis ist also da; die Frage ist nur, ob sie GUT GENUG ist.

**How to apply:** (1) Hans-Korrekturen NICHT reflexhaft in Memory persistieren, um sie compact-fest zu machen — das ist der Crutch, den er nicht will. (2) Wiederkehrt eine Korrektur, ist das das Signal einer echten Basis-Lücke → an der **Basis** beheben (Regel im Kern/antwort_disziplin, über die Plan→Kontra→Gegencheck-Kette), nicht als Memory-Pflaster. (3) Durable Meta-Prinzipien und bestätigte Basis-Lücken gehören trotzdem codifiziert (Regel/Ticket) — nur die transiente Ton-Kalibrierung einer einzelnen Session nicht. Verwandt: [[feedback_memory_konsolidierung_watchdog]].

**Herkunft (Entscheidung mit Begründung, 2026-08-20):**
Why-Zeile, alter Wortlaut der Klammer zum Kernel: (damals: Root-`CLAUDE.md` + `@agents/_kernel.md`-Import; heute AGENTS.md werden pro Anfrage neu aufgelöst; 12 Titel via `UserPromptSubmit`-Hook bei jeder Nutzer-Eingabe; nach Ereignissen — Fertig-Meldung, Helfer-Rücklauf — seit W-LADELAST-6 E1 nicht mehr)
Abgelöst am 2026-12-01, Grund: gemessener Ist-Zustand (`.claude/settings.json:114`: `UserPromptSubmit` ruft `scripts/hooks/nachzug_melder.sh`, keinen Titel-Hook; `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_disziplin_pflege.md:12`: die Hooks lesen die Disziplin-Datei nicht), alter Wortlaut: „12 Titel via `UserPromptSubmit`-Hook bei jeder Nutzer-Eingabe; nach Ereignissen — Fertig-Meldung, Helfer-Rücklauf — nicht“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (d), erledigt und archiviert): „Genau darum ist SYS-KOPFBILANZ-01 der richtige Weg: Basis-Regel statt Patch.“ (`_archive/vorhaben/BAUPLAN_SYS-KOPFBILANZ-01.md`, `docs/vorhaben/RENOVATION_ARCHIV.md:273`: erledigt 2026-10-03).
Verweis ohne Ziel, aus dem Regelteil hierher verschoben (c): [[feedback_kopfzusammenfassung_vor_optionen]].
