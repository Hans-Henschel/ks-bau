---
name: feedback-doc-form-hat-code-konsumenten
description: "Vor jeder Doc-FORM-Änderung greppen, welche Skripte das Doc parsen — Überschriften/Tabellen sind Maschinen-Verträge, nicht nur Layout."
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

Eine Doc-**Form**-Änderung (Überschrift umbenennen/entfernen, Tabelle umbauen, Sektion verschieben) ist eine **Schnittstellen-Änderung**, wenn ein Skript das Doc parst. Vor dem Edit `grep` auf den Doc-Namen über `*.py`/`*.js` — nicht nur die Links prüfen.

**How to apply:** (1) Vor Doc-Form-Edit: `grep -rln "<DOC_NAME>" --include=*.py` — Treffer = Konsument, Form ist Vertrag. (2) Maschinen-Semantik an **explizite Marker** hängen (`<!-- reno:dateien -->`, `scripts/graph_starter.py:1996`), nie an Überschriften-Nummern/-Texte — dann darf die Form sich frei ändern. (3) Kein Legacy-Fallback als Übergang — das ist eine Brücke ([[feedback_keine_bruecken_in_initiativen_2026-09-09_claude-ext]]). (4) Prüfen, ob Parser und Doc aus **derselben Wurzel** geladen werden: lädt ein Werkzeug den Parser aus main, das Doc aber aus dem Ticket-Ordner → beide müssen im selben Landen ankommen. (5) Einen Check bauen, der Marker-Verlust **meldet**, damit ein fail-closed-Riegel nie still zuschlägt. Verwandt: [[feedback_subagent_berichte_grep_verifizieren]] (die Subs meldeten grün), [[feedback_scope_disziplin_kein_overengineering]].

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `635bb38f1a`).
Abgelöst am 2026-12-01, Grund: den Marker `reno:tickets` gibt es im Repo nicht (`git grep -n "reno:tickets" -- scripts docs/tech` 0), der gelesene Marker heißt `reno:dateien` (`scripts/graph_starter.py:1996`), alter Wortlaut: „(`<!-- reno:tickets -->`)“.
