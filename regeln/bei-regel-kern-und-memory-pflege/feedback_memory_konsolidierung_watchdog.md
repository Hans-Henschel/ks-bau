---
name: Memory-Konsolidierung-Watchdog
description: "Vor einer neuen Erkenntnis-Datei in regeln/ prüfen, ob dieselbe Erkenntnis schon vorhanden ist (dann keine Dublette) — verhindert Memory-Inflation."
type: feedback
originSessionId: cf83e0c3-235f-40f1-9238-c8fbcafc9678
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P2
maschinell geprüft: ""
---
Bevor eine geprüfte neue Erkenntnis als eigene Datei in `regeln/` festgehalten wird, bestehende Einträge auf Dopplung prüfen. Der externe Claude-Auto-Memory-Ordner ist eingefroren und kein Schreibziel.

**Why:** Memory-Inflation macht Memories schwerer auffindbar, und jede neue Regel-Datei fügt dem Wegweiser ihrer Lage eine Zeile hinzu, den jede Router-Sitzung liest (Kern `AGENTS.md` §„Gedächtnis“: `gilt-immer.md` und die Wegweiser der Lage; den Index `regeln/MEMORY.md` holt eine Sitzung nur bei Bedarf). Konsolidierung statt Inflation.

**How to apply:**

1. **Vor jedem Eintrag prüfen:** Gibt es bereits dieselbe Erkenntnis? Suche: `grep -rniI "<Stichwort>" regeln --include=*.md --exclude-dir=_archive --exclude-dir=_wegweiser` und `python scripts/regeln_index.py lookup --situation "<Lage>"`. Ist sie da, keinen doppelten Eintrag anlegen: Eine vorhandene Regel bekommt die Fundstelle im Herkunfts-Block oder wird geschärft; trifft der Fehler zum zweiten Mal auf eine vorhandene Erfahrung, folgt der Regel-Entwurf (`regel_regeln_schreiben_kopf_kern_aufnahme`, „Erfahrung, Wiederholung, Ausmisten“). Eine wirklich neue Erkenntnis bekommt eine **eigene** Datei mit Datum + Set-Kennung nach `regeln/MEMORY.md`.

2. **Schreibform:** Eine neue Regel nicht als datierten Nachsatz in einer fremden Datei unterbringen; aktuellen Auslöser, Handlung und Stop im neuen Eintrag knapp nennen.

3. **Eigene neue Datei nur bei neuem, geprüftem Inhalt**, nicht für eine Dublette oder eine bloße Vermutung.

4. **Konsolidierungs-Welle alle 10 neuen Memories (⚠ BAUCH, kein Messweg für den Wert 10):** den Index `regeln/MEMORY.md` durchgehen, ob Memories mergebar sind; mergebare Dubletten laufen als Kandidaten durch den Ausmist-Ablauf (`regel_regeln_schreiben_kopf_kern_aufnahme`, „Erfahrung, Wiederholung, Ausmisten“): verschoben, nicht gelöscht.

**Mess-Stab (⚠ BAUCH, kein Messweg für den Wert 2):** Legt ein Set in einer Session mehr als 2 neue Memories an, ist das ein Inflations-Vorzeichen — die letzten 2 nochmal prüfen, ob sie wirklich neu sind oder Erweiterungen wären.

**Herkunft (Entscheidung mit Begründung, 2026-05-07):**
Hans-Direktive 2026-05-07 nach W-A-Effizienz-Eval: in einer Welle wurden 4 neue Memories geschrieben (Zwei-Ebenen-immer, Fahrplan-Konsistenz, Scope-Disziplin, Compact-proaktiv). Mehrere ueberschneiden mit existierenden Memories - Compact-proaktiv ueberschneidet mit Compact-Disziplin.
**Verhaeltnis zu AGENTS.md (damals CLAUDE.md, heute AGENTS.md):** damals sagte CLAUDE.md explizit „check if there is an existing memory you can update".
**Materialisiert 2026-05-17 via W-PC-Stab1 Bewegung 2** (vorher nur als Auto-Memory existent; Brief-Build-Skill referenzierte ins Leere - Befund D4 aus W-PC-Stab0).
Alter Wortlaut (W6-E3b 2026-11-30): Ende der description „ Hans-Direktive 2026-05-07.“ (Datum und Direktive stehen im Kopf dieses Blocks). Aus dem Regelteil hierher verschoben, Stand-Beispiel zur Konsolidierungs-Welle: „Beispiele aktuell mergebar: zwei Compact-Memories (Compact-Disziplin + Compact-proaktiv), zwei Zwei-Ebenen-Memories (Plan-/Diagnose-zwei-Ebenen + Hauptchat-zwei-Ebenen).“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „Diese Memory macht die Pflicht-Pruefung sichtbar im Workflow + setzt Mess-Stab.“ (Selbstbeschreibung der Datei, Entstehung) · „durch Hans-Ruege-Verarbeitung“ (Ende der description, Anlass: die Rüge steht im Kopf dieses Blocks) · Formulierung in der Ich-Form „Wenn ich in einer Session >2 neue Memories anlege“ (Ausnahme (a), jetzt „Legt ein Set …“) · „Index-Lauf pruefen“ (jetzt „den Index `regeln/MEMORY.md` durchgehen“, Ausnahme (e)).
Abgelöst am 2026-12-02 (W8), Grund: Kern-Abschnitt Gedächtnis (`AGENTS.md:135 @ 104cba8e03`: „Kein Werkzeug lädt Regeln beim Start automatisch mit … `regeln/MEMORY.md` (ganz) holt sie nur bei Bedarf“); die Wegweiser führen je Regel-Datei eine Zeile (`grep -c "^- \[P" regeln/_wegweiser/*.md`); alter Wortlaut: „Memory-Inflation kostet Hauptchat-Tokens (Index in jeder Session geladen) und macht Memories schwerer auffindbar.“ · Beschreibung: „Bevor neue Memory geschrieben wird, pruefen ob existierende erweitert werden kann.“ (widersprach dem Regelteil: keine datierten Nachsätze in fremden Dateien, eigene neue Datei bei neuer Erkenntnis).
