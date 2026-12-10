# Bei Test-Empfehlungen für Hans

<!-- erzeugt von `regeln_index.py erzeugen`, nicht von Hand ändern -->

- [P2] Keine Test-Erinnerungen, kein „erst testen vor weiterbauen" — Hans testet nach einem Bau selbst, wann und was er will. Eine kurze konkrete Test-Empfehlung direkt nach Bau reicht. KEINE Test-Status-Sektionen am Session-Start, am Session-Ende, im Briefing, im Plan-Doc oder zwischendurch. Es gibt KEINE Regel „erst testen vor weiterbauen". Wenn Hans nicht testet, hat das seine Gründe und braucht keine Erinnerung. (`bei-test-empfehlungen-fuer-hans/feedback_keine_test_erinnerungen.md`)
- [P2] Keine manuellen Syntax-Checks in Test-Empfehlungen — Test-Empfehlungen sollen keine ast.parse-Kommandos enthalten. Claude prüft Syntax selbst (`validate_code_write` nach jedem Schreiben). (`bei-test-empfehlungen-fuer-hans/feedback_no_manual_syntax_checks.md`)
