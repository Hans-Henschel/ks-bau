---
name: Keine manuellen Syntax-Checks in Test-Empfehlungen
description: Test-Empfehlungen sollen keine ast.parse-Kommandos enthalten. Claude prüft Syntax selbst (`validate_code_write` nach jedem Schreiben).
type: feedback
originSessionId: bb3907da-20d4-477f-8b1d-6a8e3a653271
lagen:
  - Bei Test-Empfehlungen für Hans
bindung: P2
maschinell geprüft: ""
---
Test-Empfehlungen am Ende jeder Bau-Session dürfen **keine manuellen Syntax-Check-Kommandos** enthalten (`python3 -c "import ast; ast.parse(...)"`).

**Why:** Claude prüft die Syntax jeder geänderten Python-Datei bereits beim Schreiben (`validate_code_write`, `agents/_subagent_briefing_reminder.md` Abschnitt 4.5) vor der Ausgabe. Wenn die Syntax dort durchläuft, läuft sie auch bei Hans. Ihn die Checks nochmal manuell abtippen zu lassen ist Doppelarbeit.

**How to apply:**
- Test-Empfehlungen starten direkt mit dem eigentlichen Test (z.B. Start, Build oder UI-Test des Zielprojekts).
- Bei Windows-spezifischen Encoding-Problemen gilt das weiterhin — aber nur wenn es ein Windows-Quirk ist, den ich zuvor entdeckt habe, nicht als Routine-Schritt.
- Gilt für Issue-Stand-Einträge, PR-Texte, Session-Inventarlisten und sonstige Ablauf-Listen.

**Herkunft (ungeprüfte Praxis, 2026-04-26):** (Datum: erste Aufnahme und frühester Git-Beleg `006363a521` 2026-04-26.) Umbau 2026-11-30: Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „Gilt für PROT-Einträge, Session-Inventarlisten und sonstige Ablauf-Listen.“

Vorher-Wortlaut (W6-E3b 2026-11-30): „in der Cowork-Sandbox“ (abgelöster Ort der Syntax-Prüfung, heute `validate_code_write` nach jedem Schreiben) und der Verweis „(siehe Session _d, Byte 0x9d)“ zum Windows-Encoding-Beispiel.
W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Ausnahme (ii)/(c)): „Hans hat das explizit klargestellt.“ (Why-Zeile) · „Test-Empfehlungen starten direkt mit Backend-Start / Frontend-Build / UI-Test.“ (Produkt-Begriffe; Backend und Frontend gibt es im Bau-System-Repo nicht).
Abgelöst am 2026-12-02 (W8), Grund: F2: die description nannte noch den abgelösten Ort „Sandbox“, den der Regelteil schon ersetzt hat (`validate_code_write` nach jedem Schreiben, `agents/_subagent_briefing_reminder.md:169` §4.5 „Post-Write-Validation“); alter Wortlaut: „Claude prüft Syntax selbst in der Sandbox.“
