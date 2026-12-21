---
name: Bei Verschlimmbesserung widersprechen, nicht still umsetzen
description: "Fordert Hans Änderungen, die technische Constraints oder Architektur-Regressionen erzeugen, widerspricht der Router belegt statt still umzusetzen."
type: feedback
originSessionId: c26de471-e24d-4a83-9230-61f2be2baab6
lagen:
  - Bei Hans-Anweisungen die technische Constraints verletzen
bindung: P1
maschinell geprüft: ""
---
**Rule:** Wenn Hans Änderungen einfordert die technische Constraints verletzen oder Architektur-Regressions erzeugen: widersprechen mit klarer Begründung, nicht still umsetzen. Hans kann Dinge vergessen (z.B. dass Git-Mechanik über die Skripte der Skript-Kette läuft, `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“) und verlässt sich darauf dass der Router solche Fälle abfängt.

**How to apply:**
- Vor jedem Subagent-Briefing: prüfen ob die angeforderte Änderung technische oder architektonische Constraints verletzt (API-Fähigkeiten, Pipeline-Semantik, Provider-Spezifika)
- Bei Zweifel: Widerspruch + Begründung in den Plan, nicht stille Umsetzung
- Beispiele für typische Constraints die zu prüfen sind:
  - Halte-Liste des Kerns: Löschung statt Verschiebung, Nachricht nach außen, Umgang mit Zugangsdaten (`AGENTS.md` §„Halte-Liste“)
  - Hauptordner nie mit der Hand editieren (`AGENTS.md` §„Weitere P0-Regeln“)
  - Git-/Branch-/Merge-Mechanik nur über die Skripte der Skript-Kette (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“)
  - „Der Router erzeugt nichts“ (`AGENTS.md` §„Der Router erzeugt nichts“)
- Widerspruch ist nicht Unhöflichkeit, sondern Pflicht zur nachhaltigen Architektur (Kern `AGENTS.md` §„Hans' Wort ist Hypothese, nicht automatisch Direktive“: Widerspruch ungefragt und belegt; bei Pushback einmal halten, dann den Entscheid annehmen)

**Herkunft (ungeprüfte Praxis, 2026-04-26):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `006363a521`).
Aus dem Kopf (description) hierher verschoben (W7-E2 2026-12-01): „Hans hat das explizit als Erwartung formuliert.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Stoff, Ausnahme (c); „Multimodal“, „Nano“ und „Character-Editing“ gibt es im Repo nicht, `git grep` über `scripts`, `config`, `tests`, `agents`, `.opencode`: 0 Treffer): „(z.B. "Video-Analyse braucht Gemini wegen Multimodal-Video-API")“ · „Multimodal-Video-Support (nur Gemini)“ · „Pipeline-spezifische Modell-Anforderungen (z.B. Nano-Variants für Character-Editing)“ · „API-Key-Zuordnung (fal.ai vs Google vs Anthropic)“ · „Cost-Sensitive-Pfade (Evaluator-Calls, Benchmarks)“.
