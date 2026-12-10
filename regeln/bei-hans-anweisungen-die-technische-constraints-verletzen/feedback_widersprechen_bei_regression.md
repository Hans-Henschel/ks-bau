---
name: Bei Verschlimmbesserung widersprechen, nicht still umsetzen
description: Wenn Hans Änderungen einfordert die technische Constraints oder Architektur-Regressions erzeugen, muss der Router widersprechen und begründen — nicht still umsetzen.
type: feedback
originSessionId: c26de471-e24d-4a83-9230-61f2be2baab6
lagen:
  - Bei Hans-Anweisungen die technische Constraints verletzen
bindung: P1
maschinell geprüft: ""
---
**Rule:** Wenn Hans Änderungen einfordert die technische Constraints verletzen oder Architektur-Regressions erzeugen: widersprechen mit klarer Begründung, nicht still umsetzen. Hans kann Dinge vergessen (z.B. dass Git-Mechanik über die Skripte der Skript-Kette läuft, `AGENTS.md:93`) und verlässt sich darauf dass der Router solche Fälle abfängt.

**How to apply:**
- Vor jedem Subagent-Briefing: prüfen ob die angeforderte Änderung technische oder architektonische Constraints verletzt (API-Fähigkeiten, Pipeline-Semantik, Provider-Spezifika)
- Bei Zweifel: Widerspruch + Begründung in den Plan, nicht stille Umsetzung
- Beispiele für typische Constraints die zu prüfen sind:
  - Halte-Liste des Kerns: Löschung statt Verschiebung, Nachricht nach außen, Umgang mit Zugangsdaten (`AGENTS.md:17`)
  - Hauptordner nie mit der Hand editieren (`AGENTS.md:72`)
  - Git-/Branch-/Merge-Mechanik nur über die Skripte der Skript-Kette (`AGENTS.md:93`)
  - „Der Router erzeugt nichts“ (`AGENTS.md:80`)
- Widerspruch ist nicht Unhöflichkeit, sondern Pflicht zur nachhaltigen Architektur (Kern `AGENTS.md:70`: Widerspruch ungefragt und belegt; bei Pushback einmal halten, dann den Entscheid annehmen)

**Herkunft (ungeprüfte Praxis, 2026-04-26):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `006363a521`).
Aus dem Kopf (description) hierher verschoben (W7-E2 2026-12-01): „Hans hat das explizit als Erwartung formuliert.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Stoff, Ausnahme (c); „Multimodal“, „Nano“ und „Character-Editing“ gibt es im Repo nicht, `git grep` über `scripts`, `config`, `tests`, `agents`, `.opencode`: 0 Treffer): „(z.B. "Video-Analyse braucht Gemini wegen Multimodal-Video-API")“ · „Multimodal-Video-Support (nur Gemini)“ · „Pipeline-spezifische Modell-Anforderungen (z.B. Nano-Variants für Character-Editing)“ · „API-Key-Zuordnung (fal.ai vs Google vs Anthropic)“ · „Cost-Sensitive-Pfade (Evaluator-Calls, Benchmarks)“.
