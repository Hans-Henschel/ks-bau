---
name: feedback_zuordnung_ableiten_statt_tippen
description: "Wird ein Handzähl-Fehler bemängelt, darf die Reparatur keine handgeschriebene Tabelle sein — Zuordnungen aus der Messung ableiten."
lagen:
  - Bei Messungen, Spikes und Belegen
bindung: P2
maschinell geprüft: ""
---

Wenn ein Prüfer bemängelt „du hast von Hand gezählt statt gemessen", ist eine **handgeschriebene Korrektur-Tabelle derselbe Fehler eine Ebene höher**. Jede Zuordnung, die sich aus der Messung berechnen lässt (Datei → Welle, Verweis → Bearbeiter, Befund → Kategorie), wird per Skript abgeleitet und im Doc als abgeleitet gekennzeichnet — nicht getippt und nicht gepflegt.

**How to apply:** Vor dem Tippen einer Tabelle im Plan-Doc fragen: *kann ein Grep das ausrechnen?* Wenn ja — Skript schreiben, Ausgabe einfügen, Ableitungs-Regel danebenschreiben (z. B. „Skill-Name → Welle, pro Verweis"). Das Schreiben eines Skripts oder einer mehrzeiligen Ableitung geht an einen Helfer (Kern `AGENTS.md` §„Der Router erzeugt nichts“); ein einzelner Grep-Lauf ist Werkzeug bedienen und bleibt beim Router. Zusätzlich die **Zähl-Einheit** benennen, wenn zwei Zahlen kursieren (z. B. Zeilen vs. Nennungen), sonst wirkt die Ableitung selbst widersprüchlich. Verwandt: [[feedback_eigenmessung_verteidigen_2026-09-09_claude-ext]] · [[feedback_append_tabelle_ganz_lesen_2026-09-09_claude-ext]] · [[feedback_subagent_berichte_grep_verifizieren]].

**Herkunft (ungeprüfte Praxis, 2026-08-16):**
**Why:** Belegfall `SYS-SKILL-SKRIPT-01`, 2026-08-16, Set-R-1. Gegencheck Runde 4 fand: die Verweis-Menge war pro Welle handgezählt, nie summiert. Meine Reparatur war eine getippte Zuordnungs-Tabelle über 53 Dateien — Runde 5 fand darin vier Dateien bei der falschen Welle und drei fehlende. Zwei Prüfrunden für denselben Fehlertyp; das Prüf-Kontingent (`WFB-PLAN-01`, max. zwei Überarbeitungen) war danach verbraucht.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Zahlen ohne Messweg im Regelteil): „(237 Zeilen vs. 295 Nennungen)“.
Zusatz am 2026-12-02 (W8), Grund: „Skript schreiben“ nannte keinen Täter, der Router erzeugt nichts (Kern `AGENTS.md` §„Der Router erzeugt nichts“); ein Satz eingefügt, kein Satz ersetzt.
