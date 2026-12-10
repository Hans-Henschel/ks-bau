---
name: Scope-Disziplin gegen Overengineering und Folge-Bug-Marathons
description: "Ursprüngliches Welle-Ziel im Auge behalten. Folge-Bugs aus Live-Tests nicht stillschweigend in dieselbe Welle reinziehen wenn sie das Ziel erweitern. Pre-Welle-Wurzel-Heilung ja, Post-Welle-Marathon-Reparatur nein."
type: feedback
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

Bauten dürfen nicht zu Marathons werden weil mit jeder Welle etwa 3 Folge-Bugs „nebenbei" mitgebaut werden (Hans-Rüge 2026-05-07: „~3 Folge-Bugs pro Welle“, Herkunft).

Wurzel: zwei Patterns unterscheiden sich, werden aber vermischt:
- **Pre-Welle-Wurzel-Heilung** — Cross-Greps + Folge-Cross-Cuts vorab kartieren, in laufende Welle aufnehmen wenn <30 Min (⚠ BAUCH). Das ist gut.
- **Post-Welle-Marathon-Reparatur** — Live-Test entdeckt 3 unrelated Bugs, alle werden als „Sub-Welle 10.B.X" mit eingebaut, ursprüngliches Welle-Ziel ist längst durch. Das ist schlecht.

**How to apply:**

- **Welle-Ziel explizit am Welle-Anfang:** ein Satz, was das Welle-Endziel ist. Bei Welle-Verlauf alle 30-60 Min (⚠ BAUCH) reflektieren: arbeite ich noch am Ziel oder im Folge-Bug-Sumpf? Wenn Folge-Bug → STOP, eigene Welle, ggf. Hans informieren.

- **Folge-Bug-Klassifikation:**
  - **Live-Test-Bug derselben Funktion** (z.B. Whitelist-Fix nach einem Live-Test) — Klasse-1-Mini in eigener Sub-Welle, NICHT als „10.B.2" in derselben Welle weiterzählen. Saubere Trennung.
  - **Folge-Bug einer anderen Funktion** (z.B. Drift in einer anderen Datei, während eines Live-Tests entdeckt) — eigene Welle, anders nummeriert, Hans-Info.
  - **Architektur-Drift entdeckt** (z.B. ein Verweis zeigt auf eine veraltete Version) — Eintrag in einem Park-Artefakt (Kern `AGENTS.md:48`), eigene Aufräum-Welle wenn ≥3 Stellen (⚠ BAUCH).

- **Welle-Bilanz pro abgeschlossene Welle:** wieviele Sub-Wellen waren ursprünglich geplant? Wieviele wurden tatsächlich gebaut? Bei >2× Differenz (⚠ BAUCH): Memory greift, am Issue vermerken + analysieren.

- **Anti-„nebenbei-mitbauen":** keine Edits an unrelated Stellen mit Begründung „ist mir gerade aufgefallen". Wenn Stelle relevant → eigene Welle nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.).

- **Plan-Gegencheck VOR Welle-Bau** (modell-neutral: `WFB-PLAN-01`, Prüfer nach Prüf-Stufe über `scripts/gegencheck.py`; Weg und Grenze in `regeln/bei-modell-runner-und-pruefer-wahl/feedback_codex_gegencheck_default_2026-09-11_claude-ext.md`, dort „Codex ist kein Pflichtpfad“) — der Plan-Gegencheck soll Folge-Bugs vorab erkennen. Wenn ein Prüfer 2 🔴 Showstopper findet, sind das jetzt Plan-Pflicht-Punkte für die Hauptwelle, nicht 2 Folge-Wellen danach. Das gilt für Einwände, deren Klasse in der gesetzten Prüf-Stufe „bindet“ trägt (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_pruef_stufe_2026-11-19_ticket-2595.md`, Abschnitt „Klassen und Schwelle“); eine belegte Gegenposition bleibt zulässig und steht in der Bilanz (Kern `AGENTS.md:20`).

- **Mess-Stab Disziplin-Bruch:** wenn eine Session-Bilanz zeigt „ursprünglich 1 Welle geplant, gebaut wurden 4 Wellen" → Memory greift, Pre-Welle-Plan-Schärfe verstärken, Plan-Gegencheck vorziehen.

**Abgrenzung:** Das Mitnehmen von Cross-Cuts (<30 Min, ⚠ BAUCH) gilt für Cross-Cuts, die im **selben Wurzel-Bug** liegen, NICHT für unrelated Drift-Befunde während eines Live-Tests. Trennung Wurzel-Heilung (mitnehmen) vs. Folge-Bug-Marathon (eigene Welle).

**Verhältnis zu `feedback_scope_signal_ernstnehmen.md`:** Jene Datei misst Scope am Subagent-Brief (>1 Regelverstoß = halbieren). Diese Datei misst Scope am Welle-Verlauf: bei Folge-Bug → STOP, eigene Welle (:19); bei >2× Differenz zwischen geplanten und gebauten Sub-Wellen (⚠ BAUCH) greift die Memory, am Issue vermerken + analysieren (:26).

**Klarstellung "minimal":**

"Minimal" heißt:
- ✅ Keine Extra-Features die nicht abgesprochen sind
- ✅ Kein Overengineering von Features die niemand braucht
- ✅ Keine spekulativen Hypothetik-Bauten ("könnte später nützlich sein")
- ✅ Konsequente Folge-Bug-Trennung (siehe oben)

"Minimal" heißt NICHT:
- ❌ Aufschieben was nötig ist mit dem Argument "kann später"
- ❌ Übergangs-Pflaster bauen wo Wurzel-Heilung möglich ist (Memory `feedback_keine_pflaster_niemals_still.md` greift)
- ❌ Cross-Cut-Items die in nächster Welle ohnehin gebraucht werden in eigene Mini-Wellen aufteilen
- ❌ Die Gesamtarchitektur ignorieren weil "diese Welle nur X macht"

**Mess-Stab vor jedem Plan:** Steht Item X im Konzept als nötig für Stufe N+1? Dann gehört es nach Möglichkeit in Stufe N (vorausschauend bauen, sonst Pflaster). Ausnahme: echte Hypothesen-Items ohne Konzept-Verankerung.

**Herkunft (ungeprüfte Praxis, 2026-05-07):** Hans-Rüge 2026-05-07 (Wortlaut siehe unten, aus dem Kopf verschoben). Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „Bei >2× Differenz: Memory greift, im PROT vermerken + analysieren.“
Aus dem Kopf (description) hierher verschoben: „Hans-Rüge 2026-05-07: ursprünglich Persona-Split, jetzt 4-Tage-Marathon mit ~3 Folge-Bugs pro Welle.“
Aus dem Regelteil hierher verschoben, alter Wortlaut der Überschrift: **Klarstellung "minimal" (Hans-Direktive 2026-05-08 nacht, vor S1-Bau):**
Hans-Wortlaut: "Nichts aufschieben, was nötig ist. Das ist nicht die Definition von minimal. Immer das Gesamtkonstrukt im Auge behalten und vorausschauend planen und bauen."
Alter Wortlaut des Welle-Bau-Punkts (abgelöst: Gegencheck ist modell-neutral, `regeln/bei-modell-runner-und-pruefer-wahl/feedback_codex_gegencheck_default_2026-09-11_claude-ext.md`, „Codex ist kein Pflichtpfad“):
- **Codex-Adversarial-Round VOR Welle-Bau** (Memory `regeln/bei-modell-runner-und-pruefer-wahl/feedback_codex_gegencheck_default_2026-09-11_claude-ext.md` schon vorhanden) — Codex-Round soll Folge-Bugs vorab erkennen. Wenn Codex 2 🔴 Showstopper findet, sind das jetzt Plan-Pflicht-Punkte für die Hauptwelle, nicht 2 Folge-Wellen danach.
Alter Wortlaut der Mess-Stab-Folge: „Pre-Welle-Plan-Schärfe verstärken, Codex-Round-Pflicht vorziehen.“
Alter Wortlaut der Verweis-Beschriftung „Verhältnis zu `feedback_keine_park_kultur.md`:“ (die Regel liegt archiviert; die Beschriftung nennt jetzt den Archiv-Pfad).
Abgelöst am 2026-12-01, Grund: die verglichene Regel liegt archiviert (Z2-12; Kern `AGENTS.md:48`, Parken nur mit Park-Artefakt), alter Wortlaut des Absatzes: „**Verhältnis zu `feedback_keine_park_kultur.md`** (archiviert: `regeln/_archive/feedback_keine_park_kultur.md`): Park-Kultur-Memory sagt „Folge-Cross-Cuts <30 Min mitnehmen". Diese Memory verschärft: gilt für Cross-Cuts die im **selben Wurzel-Bug** liegen, NICHT für unrelated Drift-Befunde während eines Live-Tests. Trennung Wurzel-Heilung (mitnehmen) vs. Folge-Bug-Marathon (eigene Welle)."
Alter Wortlaut der Produkt-Beispiele und des Verweises (W7-E1 2026-12-01, im Regelteil durch allgemeine Beispiele ersetzt, Ausnahme (c)): „(z.B. Whitelist-Fix nach delegate_to_video Live-Test)" · „(z.B. video_v1.md Kling-Range-Drift während delegate_to_video Live-Test entdeckt)" · „(z.B. parent_persona zeigt auf v62 statt v74) — Cleanup-Stapel-Eintrag" (`CLEANUP_STAPEL.md` liegt nur noch unter `_archive/plan/fahrplan/`) · „Die alte Memory misst Scope am Subagent-Brief"
Nachbesserung nach Audit R1 (2026-12-01): alter Wortlaut der Zusammenfassung „Diese Datei misst Scope am Welle-Verlauf (>2 unplanmäßige Sub-Wellen = STOP/eigene Welle; ⚠ BAUCH)." (vertauschte Schwelle und Folge gegenüber :19 und :26).
Abgelöst am 2026-12-02 (W8), Grund: belegt ist nur „~3 Folge-Bugs pro Welle“ (Hans-Rüge 2026-05-07, oben in diesem Block); „3-5“ hat keinen Beleg; alter Wortlaut: „mit jeder Welle 3-5 Folge-Bugs „nebenbei" mitgebaut werden“.
