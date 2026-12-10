---
name: Hook-Text ändern — den Lauf prüfen, nicht nur die Syntax
description: "Ein Hook-Skript, das seinen Python-Teil in einfachen Anführungszeichen einbettet (disziplin_hook_ks.sh), bricht an Apostrophen im Text: gemessen bei einem und drei Apostrophen meldet schon bash -n einen Fehler (Exit 2, Lauf Exit 127), bei zwei und vier liefert der Hook stumm gar nichts mehr — Exit 0, bash -n grün. Kein Apostroph im Python-Teil; nach jeder Änderung den Hook mit Test-Eingabe laufen lassen und die Ausgabe prüfen."
lagen:
  - Bei Skill-Edits
bindung: P2
maschinell geprüft: ""
---

Ein Hook-Skript, das seinen Python-Teil als `python3 -c '…'` einbettet (so heute `~/.claude/disziplin_hook_ks.sh`), bricht an Apostrophen im Text vorzeitig ab. Gemessen am 2026-12-02 an einer Kopie der Sicherungskopie (`cmp` mit der aktiven Datei: bitgleich), je ein Versuch mit einer Kommentarzeile direkt nach `import json, re, sys`: bei einem und bei drei Apostrophen meldet `bash -n` „syntax error near unexpected token `(`“ (Exit 2) und der Lauf endet mit Exit 127 ohne Ausgabe; bei zwei und bei vier Apostrophen ist `bash -n` grün (Exit 0), der Lauf endet mit Exit 0 und 0 Byte Ausgabe (ohne Apostroph: 3968 Byte bei einem KS-Pfad als `cwd`) — der Hook liefert dann stumm keinen Inhalt mehr. Nicht gemessen: andere Stellen im Skript, mehr als vier Apostrophe, andere Hook-Skripte.

## How to apply

1. Im eingebetteten Python-Teil kein Apostroph; Klammern statt Anführungszeichen.
2. Nach jeder Änderung den Lauf prüfen, nicht nur die Syntax: den Hook mit einer Test-Eingabe (JSON auf stdin) aufrufen und die Ausgabe parsen — sie muss den erwarteten Inhalt tragen.
3. Beide Kopien bitgleich halten: die aktive Datei in `~/.claude/` und die Sicherungskopie im Repo (`docs/vorhaben/_hook_backup/disziplin_hook_ks.sh`, `scripts/papier_check.py:995`).

**Herkunft (ungeprüfte Praxis, 2026-08-04):** Beinahe-Schaden vom 2026-08-04; Volltext: Lehre „11az Apostrophe in Hook-Titelzeilen“ (neu 2026-08-04) in `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`, Zeile 4527 (nicht die ältere Lehre 11az, Zeile 150).
Ergänzt (W7-E2 2026-12-01, Ausnahme (e), Zeiger): Ort der Sicherungskopie `docs/vorhaben/_hook_backup/disziplin_hook_ks.sh` im Regelteil (Schritt 3).
Abgelöst am 2026-12-02 (W8), Grund: Messung am 2026-12-02 (Befehl: Kopie von `docs/vorhaben/_hook_backup/disziplin_hook_ks.sh`, Kommentarzeile „# it's a test“ usw. nach `import json, re, sys`, `bash -n <kopie>`, dann `printf '{"cwd":"x","prompt":"hallo","session_id":"1"}' | bash <kopie>`): 1 Apostroph: `bash -n` Exit 2, Lauf Exit 127; 2: Exit 0 / Exit 0, 0 Byte; 3: Exit 2 / Exit 127; 4: Exit 0 / Exit 0, 0 Byte; ohne Apostroph: Exit 0 (mit `cwd` `G:/00/Bau_System` 3968 Byte); der Satz „bricht an jedem Apostroph … endet trotzdem mit Exit 0, `bash -n` meldet keinen Fehler … in jeder Sitzung“ stimmte nur für die gerade Zahl; alter Wortlaut: „Ein Hook-Skript, das seinen Python-Teil als `python3 -c '…'` einbettet (so heute `~/.claude/disziplin_hook_ks.sh`), bricht an jedem Apostroph im Text vorzeitig ab. Das Skript endet trotzdem mit Exit 0, `bash -n` meldet keinen Fehler — der Hook liefert dann stumm keinen Inhalt mehr, in jeder Sitzung.“ · Beschreibung: „Ein Hook-Skript, das seinen Python-Teil in einfachen Anführungszeichen einbettet (disziplin_hook_ks.sh), liefert bei einem Apostroph im Text stumm gar nichts mehr — Exit 0, bash -n grün.“
