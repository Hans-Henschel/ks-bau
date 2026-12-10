---
name: Scope-Signal ernstnehmen — mehrere Verstöße deuten auf zu großen Brief
description: Macht ein Subagent in einem Brief >1 Regelverstoß, ist der Scope vermutlich zu groß (Ursache nicht gemessen). Nicht Router-Reparieren und weitermachen — abbrechen, kleiner schneiden, neu briefen.
type: feedback
originSessionId: 0032c231-e8fe-423e-b96a-b24ec860b13a
lagen:
  - Bei Scope-Verletzungen / >1 Subagent-Verstoß
bindung: P1
maschinell geprüft: ""
---
Subagent-Regelverstöße sind ein Scope-Signal, kein Einzelfehler-Pech. Wenn ein Subagent in einem einzigen Brief mehrere Verstöße produziert (Scope-Überschreitung + tote Imports + Runtime-Bug), ist der Brief vermutlich zu groß geschnitten (Ursache nicht gemessen; Erfahrungsregel, Herkunft). Die Antwort ist nicht Router-Reparatur-Marathon, sondern: Bau abbrechen, Auftrag halbieren, neu briefen.

**How to apply:**
- Subagent meldet >1 Regelverstoß / unsauberen Bau im Bericht → STOP, nicht reparieren, sondern Scope neu schneiden.
- Faustregel: Ein Subagent-Brief = eine klare Verantwortung + eine Pyflakes-grüne Datei-Gruppe + ein Runtime-Smoke-Test. Mehr als ~4 neue/geänderte Dateien pro Brief ist Warnsignal (⚠ BAUCH).
- Keine Router-Reparatur: auch eine einzelne kleine Korrektur (z.B. ein fehlender Import) ist Bau und geht nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.) als delegierter Auftrag raus. Mehrere Korrekturen in einem Brief → Auftrag war zu groß, neu schneiden.
- Große Refactorings (Template-Method über mehrere Klassen, Modul-Splits über 4+ Module) werden in explizite Einzel-Briefe zerschnitten, mit Audit-Tor-Lauf (`WFB-AUDIT-02`, Audit-Tor-Regel Phase AUDIT-TOR) dazwischen.

**Herkunft (ungeprüfte Praxis, 2026-04-26):** Datum: frühester Git-Beleg `006363a521` des Satzes „Subagent-Regelverstöße sind ein Scope-Signal, kein Einzelfehler-Pech". Umbau 2026-11-30.
Alter Wortlaut (W6-E3b 2026-11-30): „(safe_file_ops umgangen + Scope-Überschreitung + tote Imports + Runtime-Bug)“ (die Regel `regeln/feedback_safe_file_ops_encoding_workarounds.md` ist gelöscht, `docs/vorhaben/bau-system/486-sys-sperrabriss-01/BAUPLAN_SYS-SPERRABRISS-01.md:424`) · „— so wie es bei Item 46 Phase II/III/IV ab dem zweiten Anlauf gemacht wurde.“
Abgelöst am 2026-12-01 (W7-E3b), Grund: die Audit-Tor-Regel (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`) macht `WFB-AUDIT-02` (`scripts/gegencheck.py`) zum Pflicht-Weg und `WFB-AUDIT-01` (`ks-code-auditor`) zum optionalen werkzeugeigenen Zusatz; „der Auditor“ ließ offen, welcher Prüfweg Pflicht ist; alter Wortlaut (How to apply, letzte Zeile): „- Große Refactorings (Template-Method über mehrere Klassen, Modul-Splits über 4+ Module) werden in explizite Einzel-Briefe zerschnitten, mit Auditor-Runde dazwischen.“
Abgelöst am 2026-12-02 (W8), Grund: Die Ursache „Scope zu groß“ ist nicht belegt: Die Herkunft nennt Datum und Satz, keinen Fall mit Messung (die Archiv-Notiz `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md:2322` ist eine Erfahrungsnotiz ohne Messung); andere Ursachen (unklarer Brief, falsche Rolle) sind nicht ausgeschlossen; die Handlung (abbrechen, halbieren, neu briefen) bleibt; alter Wortlaut: „Scope-Signal ernstnehmen — Verstöße = zu großer Brief“
Abgelöst am 2026-12-02 (W8), Grund: gleiche Ursache-Aussage in der description unbelegt (siehe vorige Zeile); alter Wortlaut: „Wenn Subagent in einem Brief >1 Regelverstoß macht, ist der Scope zu groß. Nicht Router-Reparieren und weitermachen — abbrechen, kleiner schneiden, neu briefen.“
Abgelöst am 2026-12-02 (W8), Grund: gleiche Ursache-Aussage im Regelteil unbelegt (siehe erste Zeile); alter Wortlaut: „Wenn ein Subagent in einem einzigen Brief mehrere Verstöße produziert (Scope-Überschreitung + tote Imports + Runtime-Bug), ist der Brief zu groß geschnitten.“
