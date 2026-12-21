---
name: Konzept-Pflege — Bauliste-Übersicht-Pflicht + Cross-Cut-Inventar bei Klasse-4
description: "Ein KONZEPT_*.md ab 3 Sub-Wellen trägt oben eine Bauliste mit Status-Markern (Wellen-Übersicht im Hauptplan genügt); Cross-Cut-Inventur bei Klasse-4-Bau."
type: feedback
originSessionId: i-x-1-komplex
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P1
maschinell geprüft: ""
---

# Bauliste (Wellen-Übersicht) — ab 3 Sub-Wellen, an genau einem Ort

Gilt für Bestands-Konzepte; neue Pläne führen ihre Wellen in der Wellen-Tabelle des Bauplans (Regel Plan-Doc).

**Ein Konzept-Doc einer Initiative mit mindestens 3 Sub-Wellen bekommt im Regelfall eine Bauliste-Sektion oben, damit Hans schnell sieht, wo die Initiative steht (Tabelle „Wann eine Bauliste sinnvoll ist" unten); steht die Wellen-Übersicht schon als Tabelle im Hauptplan (`Welle | Was sie tut (in einfach) | notwendigkeit | Status`, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Bauplan-Doc: drei Schichten), genügt sie (Kern „Kein Prozess zum Selbstzweck", `AGENTS.md` §„Kein Prozess zum Selbstzweck (Anti-Ritual-Reissleine)“).**

## How to apply

### Bauliste-Sektion im KONZEPT_*.md (ab 3 Sub-Wellen)

Steht die Wellen-Übersicht nicht schon als Tabelle im Hauptplan: direkt nach „Vision" + „Endziel-Anker" (typisch Sektion 1.5), VOR Detail-Sektionen, eine neue Sektion `## X.Y Bauliste — Übersicht` mit:

```markdown
## 1.6 Bauliste <Initiative-Kürzel> (Übersicht)

**Status-Marker:** ✅ fertig | 🟡 in Live-Test/🟡-Befund | 🔵 nächste Welle | ⚪ wartet | 🔴 blockiert

| # | Welle | Status | Klasse | Vorbedingung |
|---|---|---|---|---|
| I-X.0 | Konzept-Doc | ✅ (YYYY-MM-DD) | — | — |
| I-X.1 | Refactor Modul A | ✅ 🟢 (YYYY-MM-DD, 5 Sub-Wellen) | 3 | Konzept |
| I-X.2a | Modul B NEU | 🔵 nächste | 3 | I-X.1 ✅ |
| ... | ... | ... | ... | ... |

---

## Update-Log

| Datum | Änderung | Welle |
|---|---|---|
| YYYY-MM-DD | NEU. Bauliste angelegt. | — |
```

### Beim Welle-Abschluss

Bei einem Welle-Abschluss in einer Initiative mit Bauliste **im Konzept-Doc** gilt im Regelfall, damit die Bauliste keine Drift-Quelle wird:

1. **Bauliste-Status updaten** — Welle ✅ markieren, Sub-Wellen-Klammer dranschreiben (z.B. „5 Sub-Wellen"), nächste Welle 🔵 markieren
2. **Update-Log-Eintrag** mit Datum + Welle + 1-2 Sätze Substanz

Steht die Wellen-Übersicht als Tabelle im Hauptplan, folgen Punkt 1 und 2 (Status-Form, Update-Log) dem Hauptplan-Vertrag (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`: Status-Zeichen `🔜` für die nächste Welle :85, Kurzfelder ohne handgezählte Stände :73); 🔵 und Sub-Wellen-Klammer gelten nur für die Bauliste im Konzept.

Unabhängig davon, wo die Bauliste steht, gilt beim Welle-Abschluss:
- **Folge-Ideen:** Sind neue Folge-Ideen als Ideen-Ticket unter #2618 angelegt bzw. gemeldet (`regeln/uebergabe-zwischen-ticket-sitzungen/regel_ideen_tickets_sammelstelle_2026-11-19_ticket-2620.md`)?
- **Geparktes:** Hat ein geparkter Punkt seinen Trigger erreicht? Park-Artefakte stehen nach dem Kern (`AGENTS.md` §„Fund-Triage und Parken“, „Fund-Triage und Parken“) in einem eigenen Ticket oder einer benannten Welle der Initiative, im Hauptplan als Wellen-Zeile `⏸` (Park-Form `regel_plan_doc_ablage…:86`); eine eigene Park-Tabelle gibt es nicht (:72).

Die Bauliste ist die initiative-interne Übersicht und steht an **genau einem** Ort: im Konzept-Doc oder als Wellen-Tabelle im Hauptplan; eine zweite Tabelle daneben gibt es nicht, damit zwei Stände nicht auseinanderlaufen.

### Wann eine Bauliste sinnvoll ist

| Konzept-Doc-Typ | Bauliste |
|---|---|
| Initiative ≥3 Sub-Wellen (z.B. I-X, I-B) | **im Regelfall ja** |
| Initiative 1-2 Sub-Wellen (z.B. Mini-Refactor) | optional, dann inline-Tabelle in Detail-Sektion reicht |
| Reines Brainstorm-Doc ohne Welle-Plan | nicht nötig |
| Bug-Diagnose-Doc | nicht nötig |
| Architektur-Vergleichs-Doc | nicht nötig |

### Beziehung Hauptplan und Bauliste

- **Hauptplan** `BAUPLAN_<Initiative>.md` = die einzige Quelle für Wellen und Stand der Initiative, eine je Initiative (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Plan-Form)
- **Konzept-Doc-Bauliste** = Initiative-interne Sub-Welle-Reihenfolge (z.B. I-X.0 bis I-X.10)
- Die Bauliste (Konzept-Doc oder Hauptplan-Tabelle) detailliert die Initiative, je an genau einem Ort gepflegt

## Anti-Pattern

- ❌ Konzept-Doc startet mit Vision + Detail-Sektionen ohne Bauliste und ohne Wellen-Tabelle im Hauptplan — Hans scrollt durch das ganze Detail für die Stand-Übersicht
- ❌ Bauliste am Ende des Doc — wer scrollt das ganze Doc für die Übersicht?
- ❌ Bauliste-Status nicht gepflegt nach Welle-Abschluss — wird Drift-Quelle
- ❌ Neue Folge-Ideen oder geparkte Punkte ohne Ideen-Ticket bzw. Park-Artefakt (Kern „Fund-Triage und Parken“) — geraten in Vergessenheit

## Pro-Pattern

- ✅ Bauliste direkt nach Vision/Endziel-Anker (Sektion 1.5 oder 1.6)
- ✅ Status-Marker einheitlich (✅/🟡/🔵/⚪/🔴) innerhalb der Bauliste im Konzept; die Wellen-Tabelle im Hauptplan führt die Legende ✅/🔜/📋/⏸/🔶/⭕ (Plan-Regel, Schicht 1)
- ✅ Update-Log am Ende der Bauliste-Sektion (Datum + Welle + 1-Satz)
- ✅ Folge-Ideen als Ideen-Ticket unter #2618, Geparktes als Park-Artefakt mit Trigger (Kern „Fund-Triage und Parken“)
- ✅ Bei Welle-Abschluss: Bauliste-Pflege in der Abschluss-Routine mit-erledigen

---

## Sektion B — Klasse-4-KONZEPT-Cross-Cut-Inventar

Damit keine Reparatur-Iterationen entstehen, weil Folge-Cleanup unter den Tisch fällt, enthält der Hauptplan (bei Bestands-Konzept: das Konzept) bei einem Klasse-4-Bau im Regelfall eine vollständige **Cross-Cut-Inventur** — nicht nur die Vision-Frage und Hauptbau-Architektur.

**How to apply:**

Der Hauptplan (bei Bestands-Konzept: das Konzept) für einen Klasse-4-Bau enthält im Regelfall eine eigene Sektion „Cross-Cut-Inventar" mit diesen Punkten:

1. **Regel-/Wissens-Drift:** Welche Dateien in `regeln/`, `docs/`, `AGENTS.md`, `.claude/skills/` oder Prompt-Dateien referenzieren alte Tool-Namen, alte Schema-Felder, alte Konzepte? Konkrete Grep-Liste + welche Dateien mit-anzupassen sind.
2. **Aufrufer:** Welche `scripts/*.py` (Wrapper, Adapter) rufen Funktionen oder Schalter, die in dieser Welle entsorgt werden? Vollständige Liste, nicht „die zwei die mir einfallen".
3. **Andere Module:** Welche Module außerhalb des Hauptbau-Targets lesen entsorgte Schema-Felder oder rufen entsorgte Funktionen?
4. **Bestand-Daten-Migration:** Welche Konfigurations- und Datendateien (z.B. `scripts/*.json`) haben Felder/Inhalte, die mit dem Schema-Cleanup mit-entsorgt werden?
5. **Tests:** Tests unter `tests/`, die auf entsorgte Symbole zugreifen.
6. **Versionierung:** Wenn eine versionierte Datei (Vertragswert, Persona-Datei) betroffen ist → im Regelfall eine neue Version.

**Grep-Vorlauf vor dem Schreiben des Hauptplans (bei Bestands-Konzept: des Konzepts)** — damit keine Nachtrags-Welle entsteht — für jeden Tool-Namen / Schema-Feld / Funktions-Namen der entsorgt/umbenannt wird:
```bash
grep -rn "<symbol>" scripts tests regeln docs .claude AGENTS.md
```
Die Treffer-Liste steht im Regelfall vollständig im Hauptplan (bei Bestands-Konzept: im Konzept) — pro Treffer wird entschieden „mit weg" oder „bleibt mit Begründung"; sonst entsteht eine Nachtrags-Welle.

**Plus: Brief-Build-Skill bei Klasse 4 nicht überspringen.** Memory `feedback_brief_build_pflicht` hält Klasse 4 Pflicht. Pragmatischer Direkt-Brief beim Router fühlt sich schneller an, fängt aber genau die Inventar-Lücken nicht — Skill liest Domain-Manifest + Memories systematisch + zwingt zu vollständiger Cross-Cut-Berücksichtigung.

**Plus: Cleanup-Sweep-Briefe tragen im Regelfall eine Cross-Grep-Klausel.** Wenn ein Subagent „X aus einem Modul entsorgen" bekommt, fordert der Brief damit explizit: „Cross-Grep ALLER verwandten Funktionen im Modul (nicht nur die 2 hier genannten) + entsorge alle, die auf entsorgte Ziele zeigen". Sonst macht Subagent brav genau was der Brief sagt → Nachtrag nötig.

**Mess-Stab beim Plan-Aufstellen:** Wenn ich beim Schreiben des Hauptplans (Bestand: KONZEPT) merke „eigentlich gehört X auch dazu, aber das ist Folge-Welle" → STOP. Folge-Wellen gehören in den Hauptplan (Bestand: ins KONZEPT) mit `notwendigkeit` (Kern „Bestandteil-Triage“, `AGENTS.md` §„Bestandteil-Triage (Router-Pflicht, `SYS-TRIAGE-01`)“): `muss` baut der Plan, `soll` steht als Park-Zeile `⏸` mit Trigger, `kann` wird verworfen; nichts bleibt unmarkiert in Vergessenheit. Lieber ein Hauptplan, der alle `muss`-Wellen trägt, als ein Plan mit Nachträgen.

Abweichung vom Regelfall der Hinweis-Teile mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); der Satz „Brief-Build-Skill bei Klasse 4 nicht überspringen“ bleibt wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-04-27):**
Sektion B (aus W-Disz-4a Konsolidat 2026-05-22) — Klasse-4-KONZEPT-Cross-Cut-Inventar Pflicht (Quelle: feedback_konzept_cross_cut_inventar.md, E2-Cutter-Architektur-Lehre 2026-04-27_b)
Alter Wortlaut (W6-E3b 2026-11-30): Ende der description „ Konsolidiert 2026-05-22 (W-Disz-4a).“ · „Memory `feedback_brief_build_pflicht` (modifiziert 2026-04-26_c) hält Klasse 4 Pflicht.“
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Produkt-Projekt-Stoff und tote Pfade, Ausnahme (c)): `01_Agent`, `ks-frontend/`, `regie_tool_handlers/`, `prompts/`, `routes_*.py`, `refs/`, `output/`, `temp_reports/` gibt es im Repo nicht (`ls`-Prüfung). Alter Wortlaut der Cross-Cut-Punkte: „1. **Persona/Knowledge-Drift:** Welche `prompts/*.md` + `prompts/knowledge/*.md` + `injection_registry.yaml` referenzieren alte Tool-Namen, alte Schema-Felder, alte Konzepte? … 2. **Frontend-Wrapper:** Welche `client.js`-Funktionen rufen Routes die in dieser Welle entsorgt werden? … 3. **Andere Routes-Module:** Welche `routes_*.py` außerhalb des Hauptbau-Targets … 4. **Bestand-Daten-Migration:** Welche `refs/`/`output/`-Files … 5. **Tests/Sandbox-Skripte:** `temp_reports/sandbox_test_*` … 6. **Persona-Versionierung:** Wenn Persona-Datei betroffen → neue Version Pflicht (Persona-Schutz)." · Pflicht-Grep: „cd 01_Agent && grep -rn "<symbol>" *.py prompts/ ks-frontend/src/ regie_tool_handlers/" · Cleanup-Sweep-Beispiel „X aus client.js entsorgen … Cross-Grep ALLER Cutter-bezogenen Funktionen in client.js … die auf entsorgte Routes zeigen" · Beispielzeilen der Bauliste-Tabelle „Produzent_v1 Refactor (2026-05-12, 5 Sub-Wellen)", „creative_regie_v1 NEU", „Drehbuch-Persistenz", Tabellenzeile „(z.B. I-X, I-B, Stufe 5)".
Abgelöst am 2026-12-01, Grund: Binnenwiderspruch (Z5-6): „Jedes Konzept-Doc bekommt eine Bauliste-Sektion" gegen die Tabelle „Wann Bauliste-Pflicht greift" (nur ab 3 Sub-Wellen; bei 1-2 optional, sonst nicht nötig) und gelebte Praxis (`grep -l Bauliste docs/vorhaben/bau-system/*/KONZEPT_*.md`: 0 von 16 Konzept-Dateien; die Wellen-Tabelle steht im Hauptplan). Alter Wortlaut: „**Jedes Konzept-Doc bekommt eine Bauliste-Sektion oben, analog `KONZEPT_Bauplan_2026-05-11.md`.**" · „### Pflicht-Sektion in jedem KONZEPT_*.md".
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Nachbesserung nach Audit R1, Ausnahme (ii), Zahlen ohne Messweg): „durch 369 Zeilen Detail scrollen zu müssen" · „durch 300+ Zeilen für Stand-Übersicht" · „wer scrollt 300 Zeilen für Übersicht?" Abgelöst am 2026-12-01, Grund: Binnenwiderspruch zur Ausnahme „Wellen-Tabelle im Hauptplan genügt" (Audit R1; Praxis: `grep -l Bauliste docs/vorhaben/bau-system/*/KONZEPT_*.md` = 0 von 16, `regel_plan_doc_ablage…:50` führt „eine Wellen-Tabelle" im Hauptplan), alter Wortlaut: „# Konzept-Doc-Bauliste — Pflicht in jedem KONZEPT_*.md" · „Konzept-Doc-Bauliste ist **zusätzlich** für die initiative-interne Übersicht." · „Beide werden parallel gepflegt — Bauplan-Karte verweist auf Konzept-Doc, Konzept-Doc-Bauliste detailliert die Initiative".
Abgelöst am 2026-12-01, Grund: Nachbesserung nach Audit R2 (Abschluss-Pflicht 🔵/Sub-Wellen-Klammer galt auch für die Hauptplan-Tabelle, die nach `regel_plan_doc_ablage…:50,69,81` 🔜 und keine handgezählten Stände führt), alter Wortlaut: „Bei jedem Welle-Abschluss in einer Initiative mit Bauliste (im Konzept-Doc oder als Wellen-Tabelle im Hauptplan):"
Abgelöst am 2026-12-01, Grund: Nachbesserung nach Audit R3 (Folge-Initiativen- und Parkplatz-Prüfung dürfen bei einer Hauptplan-Tabelle nicht entfallen), alter Wortlaut: „Steht die Wellen-Übersicht als Tabelle im Hauptplan, gilt statt dieser Punkte der Hauptplan-Vertrag (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`: Status-Zeichen `🔜` für die nächste Welle :81, Kurzfelder ohne handgezählte Stände :69); 🔵 und Sub-Wellen-Klammer gelten nur für die Bauliste im Konzept."
Abgelöst am 2026-12-01, Grund: Nachbesserung nach Audit R4 (die Hauptplan-Übersicht führt nur Wellen, keine eigene Park-Tabelle, `regel_plan_doc_ablage…:68`; die Orte stehen im Kern und in `regel_ideen_tickets_sammelstelle…`; kein `KONZEPT_*.md` nutzt die Blöcke: `grep -l "Parkplatz\|Folge-Initiativen" docs/vorhaben/bau-system/*/KONZEPT_*.md` = 0). Alter Wortlaut der Bauliste-Form: „### Folge-Initiativen (nach Audit-🟢) | I-B.1 | Persistenz Modul C | ⚪ | 3-4 | I-X-B 🟢 |  ### Parkplatz (Trigger-Bedingung) | Punkt | Reaktivierungs-Trigger | |---|---|" · Punkte 3 und 4: „3. **Folge-Initiativen-Block** prüfen — neue Folge-Idee aufgetaucht? rein. 4. **Parkplatz-Block** prüfen — neuer Trigger erfüllt? Reaktivierung.  Steht die Wellen-Übersicht als Tabelle im Hauptplan, folgen Punkt 1 und 2 (Status-Form, Update-Log) dem Hauptplan-Vertrag (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`: Status-Zeichen `🔜` für die nächste Welle :81, Kurzfelder ohne handgezählte Stände :69); 🔵 und Sub-Wellen-Klammer gelten nur für die Bauliste im Konzept. Die Prüfung von Folge-Initiativen und Parkplatz (Punkt 3 und 4) gilt in beiden Fällen." · Anti-Pattern: „Folge-Initiativen + Parkplatz nicht in Bauliste — geraten in Vergessenheit" · Pro-Pattern: „Folge-Initiativen-Block + Parkplatz mit Trigger-Bedingung"
Aus dem Regelteil hierher verschoben (W8 2026-12-02, Archiv als Handlungsquelle): „Vorbild: das archivierte `_archive/plan/konzepte/_archive/KONZEPT_Bauplan_2026-05-11.md`.“ (die Datei liegt im Archiv).
Abgelöst am 2026-12-02 (W8), Grund: Archiv-Verweis als Handlungsquelle; die Plan-Regel kennt keine Top-Level-Karte über alle Initiativen (`grep -c "über alle Initiativen\|Bauplan-Karte" regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` = 0; der Hauptplan ist „eine je Initiative“, :50); alter Wortlaut: „### Beziehung zum archivierten `KONZEPT_Bauplan_2026-05-11.md`“ · „- **Bauplan-Karte** = Top-Level-Welle-Reihenfolge über alle Initiativen (Phase 1–4)“ · „- Die Bauplan-Karte verweist auf die Initiative; die Bauliste (Konzept-Doc oder Hauptplan-Tabelle) detailliert sie, je an genau einem Ort gepflegt“
Abgelöst am 2026-12-02 (W8), Grund: Zeilenangaben zur Plan-Regel verschoben (`grep -n "🔜\|Park-Form\|handgezählt\|eigene Park-Tabelle" regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` = :73, :85, :86, :72); alter Wortlaut: „Steht die Wellen-Übersicht als Tabelle im Hauptplan, folgen Punkt 1 und 2 (Status-Form, Update-Log) dem Hauptplan-Vertrag (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`: Status-Zeichen `🔜` für die nächste Welle :81, Kurzfelder ohne handgezählte Stände :69); 🔵 und Sub-Wellen-Klammer gelten nur für die Bauliste im Konzept.“ · „**Geparktes:** Hat ein geparkter Punkt seinen Trigger erreicht? Park-Artefakte stehen nach dem Kern (`AGENTS.md:48 @ 184bf1bb82`, „Fund-Triage und Parken“) in einem eigenen Ticket oder einer benannten Welle der Initiative, im Hauptplan als Wellen-Zeile `⏸` (Park-Form `regel_plan_doc_ablage…:82`); eine eigene Park-Tabelle gibt es nicht (:68).“
Abgelöst am 2026-12-02 (W8), Grund: Binnenwiderspruch: Zeile „dieselben wie Bauplan-Karte“ (🔵 und ⚪ stehen in der Plan-Legende nicht) gegen „🔵 und Sub-Wellen-Klammer gelten nur für die Bauliste im Konzept“ (Welle-Abschluss-Pflicht); alter Wortlaut: „- ✅ Status-Marker einheitlich (✅/🟡/🔵/⚪/🔴) — dieselben wie Bauplan-Karte“
Abgelöst am 2026-12-02 (W8), Grund: Kern „Bestandteil-Triage“ (`AGENTS.md:50 @ 104cba8e03`: nur `muss` geht in den Bau, `soll` parken mit Trigger, `kann` verwerfen; „kein unmarkierter Zuwachs“); die Zeile hieß Folge-Wellen pauschal in den Hauptplan; alter Wortlaut: „Folge-Wellen gehören in den Hauptplan (Bestand: ins KONZEPT), nicht in Vergessenheit. Lieber 1 großer Hauptplan mit 6 Sub-Wellen als 1 Plan mit 4 Nachträgen.“ (die Zahlen 1, 6, 4 ohne Messweg)
Abgelöst am 2026-12-02 (W8), Grund: Die Überschrift „Bauplan-Form“ gibt es in der Plan-Regel nicht (`grep -n "^## " regel_plan_doc_ablage…`: „Plan-Form — der Vertrag“ :46, „Bauplan-Doc: drei Schichten“ :70); die kanonische Tabelle steht unter „Bauplan-Doc: drei Schichten“; alter Wortlaut: „**Ein Konzept-Doc einer Initiative mit mindestens 3 Sub-Wellen bekommt eine Bauliste-Sektion oben (Tabelle „Wann Bauliste-Pflicht greift" unten); steht die Wellen-Übersicht schon als Tabelle im Hauptplan (`Welle | Was sie tut (in einfach) | notwendigkeit | Status`, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Bauplan-Form), genügt sie (Kern „Kein Prozess zum Selbstzweck", `AGENTS.md:55 @ a272888bb9`).**“
