---
name: Effizienz-Disziplin — Bauklassen, Auditor-Konsolidierung, Output-/Bericht-Limits, Sub-Bericht-Hygiene
description: "Gründlichkeit statt Reparatur-Marathon, aber bei Mini-Bauten die Mechanik straffen, ohne Sicherheit zu opfern; dazu Hauptchat-Output- und Bericht-Kurz-Form."
type: feedback
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

Verankerte Disziplinen — diese Pflichten bleiben (atomarer Write + `validate_code_write`, Schema-Reading, Anti-Pflaster, Audit nach Code-Bau in jeder Klasse (Kern), Cross-Grep nach Subagent-Bau). Was sich ändert: Pragmatik bei kleineren Bauten + kombinierten Wellen.

**How to apply:**

## 1. Bauklassen-Klassifikation vor jeder Welle

Pro neuer Welle 3-Sekunden-Klassifikation, dann passende Mechanik:

Klasse nach `BAUKLASSEN.md` (Schwellen und Merkmale dort). Effizienz-Mechanik je Klasse:

| Klasse | Mechanik |
|---|---|
| **0 (Trivial)** | Vor Dispatch Brief-Build (`scripts/brief_preflight.py`), kompakter Brief; kein voller Memory-Volltext. Bericht-Format minimal. |
| **1-2 (klein-mittel)** | ks-brief-build kompakt (Manifest-Pointer, Reminder-Auszug, situative Memories nur wenn präzise passend). Smoke-Tests: Richtwert höchstens 5 (⚠ BAUCH: ohne Messweg); nötige Prüfungen gehen vor. |
| **3-4 (Architektur, Cross-Domain)** | Voller Brief-Build wie heute. Smoke-Tests umfangreich erlaubt. Capabilities-Recherche-Pflicht. |

**Mess-Stab:** Brief-Build vor **jedem** Subagent-/Worker-Dispatch, auch für zwei Zeilen und Schablonen-Wellen; nur der Brief selbst darf kompakt sein.

- **Atomarer Write + validate_code_write** für alle Code-Touches (Truncation-/Null-Byte-Schutz)
- **Schema-Reading-Pflicht** vor Schnittstellen-Bauten
- **Anti-Pflaster** (verboten: silent fallback, Magic-Default für Pflichtfelder)
- **Audit nach Code-Bau in jeder Klasse** (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“, Prozess-Gates; Prüfweg `WFB-AUDIT-02`; Tiefe je Klasse: `BAUKLASSEN.md`)
- **Cross-Grep nach jedem Subagent-Bau** (Router-Verifikation)
- **Capabilities-Recherche** vor externer API-Anbindung
- **Löschungs-Tor (Kern, `AGENTS.md`: Draft-first + Löschungs-Tor)** (>50% Zeilen-Reduktion = STOP; jeder >50 %-Cut und jede Löschung statt Verschiebung braucht Hans' ausdrückliches Go; Ausnahmen laut Halte-Liste (2), einschließlich der Räum-Orte laut `regel_raeum_orte`)

Diese Mechanismen gelten als Quelle der „0 Reparaturen"-Bilanz (⚠ BAUCH: Hans-Eval, ohne Messweg). Lockerung könnte den Reparatur-Marathon-Modus zurückbringen (Annahme, ohne Messweg).

## 6. Trade-off-Disziplin

Effizienz darf NICHT auf Kosten der Wurzel-Fix-Disziplin gehen:
- Eine schnellere Welle die ein Pflaster baut → schlechter als langsame Welle die Wurzel fixt
- Ein gespartes Audit das einen Cross-Cut-Bruch übersieht → Reparatur-Welle = Mehrkosten

**Mess-Stab pro Welle:** würde Hans den Fix in 6 Monaten (⚠ BAUCH, Faustfrage ohne Messweg) noch akzeptieren oder ist es Pflaster, das beim nächsten Touch bricht?

## Sektion B — Hauptchat-Output-Disziplin

**How to apply:**
- Sub-Bericht-Inhalt NIE im Hauptchat re-zitieren - Pointer auf `_runtime/` reicht (Grund: Nichts wiederholen, was schon im Chat steht, `AGENTS.md` Antwort-Disziplin; der Volltext liegt im Bericht-File)

## Sektion C — Sub-Agent-Berichte kurz im Hauptchat — Volltext in `_runtime/`

Sub-Agent-Berichte werden im Hauptchat ab jetzt nur als Kurz-Status gezeigt. Volltext bleibt im Bericht-File in `_runtime/`. Das gilt für Helfer mit Schreibwerkzeug; ein read-only Helfer (`ks-recon-*`) schreibt keine Datei, sein Rücklauf ist sein Bericht (`regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_sub_bericht_zuerst_datei_2026-09-06.md`, Zeile 3; Kern `AGENTS.md` §„Least Privilege für Agents“).

**Im Hauptchat-Output nach Subagent-Bericht:**

```
Welle X 🟢. [Kurze Was-Beschreibung in 1-2 Zeilen.]
- Verifikation: [Smoke-Test-Resultate kompakt, 1-2 Zeilen]
- Cross-Check: [grep-Bestätigung 1 Zeile]
- Bericht: _runtime/<bericht>.md
```

- Subagent schreibt Bericht in `_runtime/<auftrag>_<datum>.md` (Helfer mit Schreibwerkzeug; für einen read-only Helfer gilt die Ausnahme oben in Sektion C)

**Herkunft (Entscheidung mit Begründung, 2026-04-30):** Nach Hans' Effizienz-Eval 2026-04-30 verankerte Disziplinen — diese Pflichten bleiben (atomarer Write + `validate_code_write`, Schema-Reading, Anti-Pflaster, Auditor-Pflicht bei Klasse 3-4, Cross-Grep nach Subagent-Bau).
Hans-Direktive 2026-05-04: Sub-Agent-Berichte werden im Hauptchat ab jetzt nur als Kurz-Status gezeigt.
*(Ort umgezogen 2026-08-06, SYS-REPO-RUNTIME-01/A1 — der alte Pfad zeigte auf einen Ordner, den es nicht gibt. **Die Direktive selbst ist unverändert.**)*
Sektion B (aus W-Disz-4a Konsolidat 2026-05-22) — Hauptchat-Output-Disziplin (Quelle: feedback_hauptchat_output_disziplin.md 2026-05-05_b Welle 16d)
Sektion C (aus W-Disz-4a Konsolidat 2026-05-22) — Sub-Agent-Berichte kurz im Hauptchat — Volltext nur in temp_reports (Quelle: feedback_subagent_berichte_kurz_im_hauptchat.md, Hans-Direktive 2026-05-04)
Frühere Überschrift (Ort heute `_runtime/`, `.gitignore` „Wegwerf-Ort ist `/_runtime/`“): Sektion C — Sub-Agent-Berichte kurz im Hauptchat — Volltext nur in temp_reports
Vorher-Wortlaut des alten Namens (W6-E2 2026-11-30; „Persona-Schutz“ hieß der Halt bei Kürzung über 50 %, seine Quelle `feedback_persona_schutz.md` ist seit 2026-11-29 gelöscht, der Halt gilt im Kern weiter): „- **Persona-Schutz absolute** (>50% Zeilen-Reduktion = STOP)“

Alter Wortlaut (W6-E3b 2026-11-30): Beschreibung „Hans-Eval 2026-04-30: Gründlichkeit hat Reparatur-Marathons fast eliminiert, kostet aber Zeit. Bei Mini-Bauten Mechanik straffen ohne Sicherheit zu opfern. Konsolidiert 2026-05-22 (W-Disz-4a): vereint Hauptchat-Output-Disziplin (2026-05-05_b Welle 16d) + Sub-Agent-Bericht-Kurz-Form (Hans-Direktive 2026-05-04) als zusätzliche Sektionen.“ · „- **Auditor-Pflicht bei Klasse 3-4**“ (klassen-unabhängig gilt nach dem Kern das Audit nach Code-Bau) · Satz in Sektion 1: „Diese Mechanismen sind die Quelle der „0 Reparaturen“-Bilanz seit 2026-04-26.“

Abgelöst am 2026-12-01, Grund: Klassenschema und Schwellen stehen in `BAUKLASSEN.md` (Klasse 0 ≤5 Zeilen, Klasse 1 5-30, Klasse 2 10-50, Klasse 3 50-150, Klasse 4 über 150) und bei Widerspruch gilt der Kern, alter Wortlaut der Tabellenzeilen: „| **0 (Trivial)** | <50 Z. Single-File, klares Edit (PERSONA_FILE-Switch, _BLOCK_FILES-Eintrag, Comment-Fix, Rename) |“ · „| **1-2 (klein-mittel)** | 50-300 Z., single-Domain, klar abgegrenzt |“ (die Beispiele `PERSONA_FILE` und `_BLOCK_FILES` gehören zum Produkt-Projekt, im Bau-System-Repo nur in `scripts/hygiene_checks.py` und `scripts/tier1_smoke_template.py` als Prüf-Muster, Ausnahme (c)).

Abgelöst am 2026-12-01, Grund: Doppelung mit `BAUKLASSEN.md` (Schwellen und Merkmale stehen dort; die zweite Tabelle widersprach ihr), alter Wortlaut der Spalte „Indikator“: „**0 (Trivial)** → ≤5 Zeilen, 1 File, keine Logik-Änderung (Schema und Schwellen: `BAUKLASSEN.md`, Klasse 0; Beispiele Konstant-Wert-Korrektur, Kommentar-Fix, Rename)“ · „**1-2 (klein-mittel)** → 5-50 Zeilen als Anzeichen, 1-2 Files, single-Domain, klar abgegrenzt; Cross-File-Schnittstelle hebt auf Klasse 3 (`BAUKLASSEN.md`, Klasse 1 und 2)“ · „**3-4 (Architektur, Cross-Domain)** → mehrere Module, neue Klasse/Tool, Persona-Touch, Multi-Provider; die Zeilenzahl ist nur ein Anzeichen (Klasse 3: 50-150), eine neue Schnittstelle, Multi-Domain oder eine Architektur-Frage macht es zu Klasse 4, egal wie viele Zeilen (`BAUKLASSEN.md`, Klasse 3 und 4)“
Abgelöst am 2026-12-02 (W8), Grund: F7: „hat … fast eliminiert“ setzte die Ursache als gegeben; die Datei nennt die Quelle selbst als „⚠ BAUCH: Hans-Eval, ohne Messweg“ (Zeile 37); alter Wortlaut: „Gründlichkeit hat Reparatur-Marathons fast eliminiert, kostet aber Zeit.“
Abgelöst am 2026-12-02 (W8), Grund: F6: „Auditor-Pflicht bei Klasse 3-4“ widerspricht dem Kern, der das Audit nach Code-Bau in jeder Klasse verlangt (`AGENTS.md:90 @ f1df21055f`; dieselbe Datei sagt es in Zeile 32 selbst; Tiefe je Klasse `BAUKLASSEN.md:28,37,46,55,64`); alter Wortlaut: „Verankerte Disziplinen — diese Pflichten bleiben (atomarer Write + `validate_code_write`, Schema-Reading, Anti-Pflaster, Auditor-Pflicht bei Klasse 3-4, Cross-Grep nach Subagent-Bau).“
Abgelöst am 2026-12-02 (W8), Grund: F6/F4: „Auditor-Pflicht bei Klasse 3-4“ stand vor dem Halbsatz „nach dem Kern gilt das Audit nach Code-Bau in jeder Klasse“ und widersprach ihm; Prüfweg nach `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md` Phase AUDIT-TOR: `WFB-AUDIT-02`; alter Wortlaut: „**Auditor-Pflicht bei Klasse 3-4**; nach dem Kern gilt das Audit nach Code-Bau in jeder Klasse (`AGENTS.md`, Prozess-Gates; Tiefe je Klasse: `BAUKLASSEN.md`)“
Abgelöst am 2026-12-02 (W8), Grund: F7: „würde … zurückbringen“ setzte eine Prognose als gegeben; kein Messweg (Zeile 37 trägt selbst „⚠ BAUCH“); alter Wortlaut: „Lockerung würde Reparatur-Marathon-Modus zurückbringen.“
Zusatz am 2026-12-02 (W8), Grund: F1 (Nachzug aus Stapel 8, Variante von W7 Probe Z5-1): „Volltext bleibt im Bericht-File“ und „Subagent schreibt Bericht in `_runtime/…`“ gelten für Helfer mit Schreibwerkzeug; für read-only Helfer (`ks-recon-*`, `ks-code-auditor`) nennt `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_sub_bericht_zuerst_datei_2026-09-06.md` Zeile 3 die Ausnahme (Rücklauf = Bericht), Kern `AGENTS.md` §„Least Privilege für Agents“ (Prüf-Subs read-only); Sätze bleiben wörtlich
Zusatz am 2026-12-02 (W8), Grund: F1: Zeile „Subagent schreibt Bericht in `_runtime/…`“ ohne die Ausnahme für read-only Helfer (siehe Zusatz zu Sektion C); Satz bleibt wörtlich
Abgelöst am 2026-12-02 (W8), Grund: F5: „max 5“ war ein Limit ohne Messweg und konnte nötige Prüfungen abschneiden (Kern `AGENTS.md:67 @ ad0999756e`: „Keine stillen Limits“; `AGENTS.md:92 @ ad0999756e`: ⚠ BAUCH-Markierung; dieselbe Datei markiert ihre Heuristiken als „⚠ BAUCH“); alter Wortlaut: „Smoke-Tests max 5.“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „ein read-only Helfer (`ks-recon-*`, `ks-code-auditor`) schreibt keine Datei“
