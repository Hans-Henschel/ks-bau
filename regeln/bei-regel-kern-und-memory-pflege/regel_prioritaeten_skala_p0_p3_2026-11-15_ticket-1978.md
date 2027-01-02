---
name: Regel-Prioritäten P0-P3 — Schwere-Skala und Rangfolge bei Widerspruch
description: "[P0] Bindungs-Skala: P0 nie verletzen, P1 zwingend am Auslöser, P2 Standard, P3 Empfehlung; Einordnungstest P1/P2, Rangfolge bei Widerspruch, Tag-Konvention."
type: regel
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P0
maschinell geprüft: ""
---
# Regel-Prioritäten P0–P3 und Rangfolge

Schwere-/Bindungs-Skala für KS-Regeln: *wie verbindlich* ist die Regel, nicht wie relevant. Ziel: ermöglicht selektives Laden (P0/P1 immer, P2/P3 on-demand); wie heute geladen wird, regelt der Kern („Gedächtnis“). **Konvention: ohne Tag = P2** (Standard); P0/P1/P3 werden explizit getaggt.

| Stufe | Bedeutung | Verstoß | Lade-Default |
|---|---|---|---|
| **P0** | niemals verletzen — Sicherheit, Vertrauen, Irreversibles | Schaden / harter Stop | immer |
| **P1** | zwingend, sobald ein Auslöser eintritt (Prozess-Gate) | Prozess gebrochen | immer |
| **P2** | Standard-Erwartung / Default-Arbeitsweise (Hinweis mit Zweck und Anlass) | nur mit genanntem Grund abweichen; Ausweis als Bilanz-Zeile (`regel_hinweis_statt_grenze`) | Standard |
| **P3** | Empfehlung / situativ / Komfort | kein Vorwurf bei Auslassung | on-demand |

**P0 — Beispiele:** Go-Linie („Go nur am echten Halt") · keine Secrets · Hauptordner nie handeditieren · keine Pflaster · bei Mehrdeutigkeit fragen · Plan-Gegencheck statt Solo-Plan.
**P1 — Beispiele:** Brief-Build vor Dispatch · Audit bei Kern-Auslöser (Stand-Nachzug ausgenommen) · Landen · Abhängigkeitsanalyse vor Änderung · Konzept-Verifikation · Aufgaben-/Modell-Zuordnung nach der Papier-Hintergrund-Regel (`regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`).
**P2 — Beispiele:** Pläne kompakt · parallele Tool-Calls · Prüfer-Familie nach Prüf-Stufe wählen (`regeln/bei-modell-runner-und-pruefer-wahl/feedback_pruefer_familie_router_egal_2026-10-02.md`) · Bericht-Hygiene.
**P3 — Beispiele:** inkrementelle Varianten-Anzeige.

**Einordnungstest P1 vs P2** (häufigster Streitfall): **P1** = konkreter Auslöser + Pflicht-Gate, dessen Auslassung den Prozess *ungültig* macht. **P2** = Default-Arbeitsweise, Abweichung mit genanntem Grund erlaubt. Ob eine Regel P0/P1 oder P2 trägt, entscheidet die Prüffrage in `regel_hinweis_statt_grenze`: Eine neue Regel trägt P0/P1 nur mit fester Klasse; eindeutig Prüfbares mit durchsetzendem Programm zählt als feste Klasse (Bindung P1).

## Rangfolge bei Widerspruch

Widersprechen sich zwei geltende Stellen, gilt in dieser Reihenfolge:

1. **Kern vor allem:** `AGENTS.md` geht jeder Regel-Datei und jedem Detail-Doc vor (die festen Halte des Kerns gelten damit immer). Zum Kern gehört auch, was der Kern als Hans' stehendes Wort einsetzt, also die Stellungen der Halte-Tafel. Erzeugte Stellen (die Wegweiser in `regeln/_wegweiser/`, `regeln/MEMORY.md`, die Regelkarte-Übersicht) sind Abschriften ohne eigene Stimme. Weicht eine ab, gilt ihre Quelle, und die Abschrift wird neu erzeugt.
2. **Höhere Bindung vor niedrigerer:** P0 vor P1 vor P2 vor P3; ohne Tag = P2.
3. **Bei gleicher Bindung die ausdrücklich ersetzende:** Nennt eine Stelle die andere und sagt, dass sie sie ersetzt oder einschränkt, gilt sie.
4. **Sonst die engere Geltung:** die für die konkrete Lage oder den Auslöser geschriebene Stelle vor der allgemeinen.

Entscheidet keine Stufe, hat keine Stelle Vorrang: Der Widerspruch ist echt und geht in den Konflikt-Weg; ihn aufzulösen ist eine Änderung an Regeln und damit Halt (4) des Kerns (Stellung nach Halte-Tafel `h4`). Bis dahin führt das Set die Handlung aus, die beide Stellen erfüllt; gibt es keine, gilt der Fall sofort als dieser Halt.

Archivierte Stellen (`regeln/_archive/`, `_archive/`, `regeln/_wegweiser/_veraltet/`) nehmen nicht teil und gelten nicht. Die Rangfolge entscheidet nur, was jetzt gilt: Der Widerspruch wird laut benannt und die unterlegene Stelle zur Korrektur gemeldet (Fund-Triage des Kerns; Weg: Konflikt-Weg in `regeln/bei-regel-kern-und-memory-pflege/regel_regelhaltung_hinterfragen_halt4_2026-11-15_ticket-1978.md`), nie still aufgelöst.

## Tag-Konvention

- **Regel-Datei** (`regeln/<lage>/*.md`): `bindung: P0|P1|P2|P3` im Kopf und `[Px]` als Präfix der `description`.
- **Regel-Index** (`regeln/MEMORY.md`): `**[P0]**` / `**[P1]**` / `**[P3]**` als Präfix am Eintrag. Ohne Präfix ⇒ **P2**.

**Herkunft (ungeprüfte Praxis, 2026-11-04):**
(Datum: frühester Git-Beleg `e6431b2470` der P1-Zeile „· Landen · Codex-Gegencheck · Abhängigkeitsanalyse“; die P2-Zeile mit „atomic_edit-Default“ steht seit `5ce9b21a6b` 2026-10-11.) Umbau 2026-11-30: Alter Wortlaut der Beispiel-Zeilen (W6-E3b 2026-11-30): P1 „… · Landen · Codex-Gegencheck · …“ (der Gegencheck läuft werkzeugneutral über `scripts/gegencheck.py`, `AGENTS.md`, „Plan-Gegencheck statt Solo-Plan“) · P2 „… · atomic_edit-Default · …“ (die Regel-Datei `regeln/feedback_atomic_edit_default.md` ist gelöscht, `docs/vorhaben/bau-system/486-sys-sperrabriss-01/BAUPLAN_SYS-SPERRABRISS-01.md:424`).
Zusatz am 2026-12-02 (W8), Grund: „Plan-Gegencheck statt Solo-Plan“ ist Kern-P0 (`AGENTS.md` §„Plan-Gegencheck statt Solo-Plan“) und steht deshalb in der P0-Beispiel-Zeile; aus der P1-Zeile ist er verschoben (siehe „Abgelöst“ oben)
Abgelöst am 2026-12-02 (W8), Grund: Der Kern (`AGENTS.md:10,36,37 @ 1a6bac7d6e`) führt „Plan-Gegencheck statt Solo-Plan“ im Block „P0 — niemals verletzen“, nicht unter „Prozess-Gates (P1)“ (`AGENTS.md:88 @ 1a6bac7d6e`); die Regel `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md` trägt `bindung: P0` (`grep -n "^bindung"`); der Kern geht vor (Rangfolge Punkt 1 dieser Datei); die Beispiel-Zeile P1 nannte ihn als P1; alter Wortlaut: „Brief-Build vor Dispatch · Audit bei Kern-Auslöser (Stand-Nachzug ausgenommen) · Landen · Plan-Gegencheck · Abhängigkeitsanalyse vor Änderung · Konzept-Verifikation · Aufgaben-/Modell-Zuordnung nach der Papier-Hintergrund-Regel (`regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`).“
