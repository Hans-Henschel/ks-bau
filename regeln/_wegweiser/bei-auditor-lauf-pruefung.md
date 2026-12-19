# Bei Auditor-Lauf-Prüfung

<!-- erzeugt von `regeln_index.py erzeugen`, nicht von Hand ändern -->

- [P1] Audit-Pflicht nicht umgehen + Post-Bau-Selbst-Evaluation — Audit bei Kern-Auslöser, auch nach Cross-Check; Stand-Nachzug aus feststehenden Ergebnissen frei, unklarer neuer Inhalt nie; je Bau-Schritt 3-Zeilen-Eval. (`bei-auditor-lauf-pruefung/feedback_audit_pflicht_nicht_umgehen.md`)
- [P2] feedback-review-funde-triagieren-belegter-effekt — Zeiger auf WFB-AUDIT-00: dort gilt die Triage von Prüfer-Einwänden, fehlende Messung schließt nie still aus; „belegter Effekt“ ist nur Herkunft. (`bei-auditor-lauf-pruefung/feedback_review_funde_triagieren_belegter_effekt_2026-09-11_claude-ext.md`)
- [P1] Subagent-Berichte mit Grep verifizieren — Datei-Stelle für Datei-Stelle — Subagent-Berichts-Behauptungen über durchgeführte Edits werden Datei-für-Datei + Stelle-für-Stelle per Grep verifiziert, nicht stichprobenartig. (`bei-auditor-lauf-pruefung/feedback_subagent_berichte_grep_verifizieren.md`)
- [P0] Audit-Tor, Landung und Abschluss — [P0] Nach Code-Bau öffnet allein das GO von WFB-AUDIT-02 das Tor; PR-Landung schließt kein Ticket (Halt 8); landen-Exit 3 = Write-Stopp; Naht: zwei Pflichten (`bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`)
- [P0] Lauf-Protokoll — kein Schatten-Ledger, vier benannte Zustandsdateien — [P0] Jeder Versuch steht am Issue, nie in einer zweiten Datei; zulässig sind Puls-, Pause-Datei, Prüf-Runden-Buch, Bau-Bericht; das Buch wird nie gelöscht. (`waehrend-ein-helfer-laeuft-oder-zurueckkommt/regel_lauf_protokoll_pruef_runden_2026-11-15_ticket-1978.md`)
- [P1] Prüf-Stufe — Einstufung, Klassen, Schwelle und Tore je Stufe — [P1] Jedes Bau-Ticket trägt eine Prüf-Stufe (leicht, mittel, schwer) nach Rückholbarkeit und Reichweite; sie bestimmt Prüferzahl und Einwände, nicht Runden. (`vor-jedem-bau-schritt-ueberhaupt/regel_pruef_stufe_2026-11-19_ticket-2595.md`)
