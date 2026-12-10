> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) (Zeile `SYS-TRIAGE-01`) · **Herkunft:** [KONZEPT_SYS-TRIAGE-01](../../_archive/vorhaben/KONZEPT_SYS-TRIAGE-01.md) (archiviert) · Bauplan: Ticket `SYS-TRIAGE-01`

# REFERENZ — SYS-TRIAGE-01: die Notwendigkeits-Marke `muss` / `soll` / `kann`

> **Typ:** Referenz (Dauerwissen, kein Bauplan) · **Bearbeiter:** set-r-8 · **Stand:** 2026-10-03 · **Herkunft:** aus dem Konzept von SYS-TRIAGE-01 gerettet (W-DOCARCHIV-W9-1, Hans-Entscheid F3 a); Abschnitts-Angaben „§" beziehen sich auf dieses Konzept.

## Worum es geht (Hans-Ebene)

Jeder Bestandteil eines Plans bekommt eine Marke: `muss`, `soll` oder `kann`. Die Grundregel steht im Kern. Hier steht nur, was der Kern nicht sagt: warum die Marke eine eigene Sache ist, für welche Pläne sie gilt, worauf genau sie sitzt, warum das Feld so heißt und warum die vorhandenen Werkzeuge die Lücke nicht schließen.

## Die fünf Regeln

**1 · Eigene Achse.** Die Marke misst, ob ein Bestandteil **fürs Ziel nötig** ist. Das ist nicht dieselbe Frage wie „was zuerst" (Priorität, Dringlichkeit) und nicht die Regel-Skala P0–P3. Beide Achsen sind unabhängig: Ein Bestandteil kann `muss` sein und trotzdem nicht eilig (Grundlage), oder `kann` und dringend (Kleinigkeit, die gerade jemanden blockiert). P0–P3 wird deshalb nicht für die Marke wiederverwendet. Vorbild ist MoSCoW (`Must`/`Should`/`Could`). *Herkunft: §3.1, §9b.*

**2 · Nur für neuen Zuwachs.** Alte Pläne werden nicht rückwirkend markiert. Die Regel greift für das, was neu in einen Plan kommt. *Herkunft: §3.2.*

**3 · Eine Marke je Bau-Etappe.** Die Einheit ist die Bau-Etappe: genau eine Marke je Etappe. „Bestandteil" ist das Alltagswort (Etappe, Bauteil, Absatz) und wird auf die Etappe abgebildet. Feinere Ebenen, etwa ein Absatz innerhalb einer Etappe, beurteilt der Router; sie bekommen keine eigene Marke. *Herkunft: §3.4.*

**4 · Das Feld heißt `notwendigkeit`.** Nicht `art`: Dieser Schlüssel ist in Bauplänen schon vergeben, er trägt dort das Abnahme-Kriterium (`befehl`/`messung`/`fundstelle`/`gegenprobe`/`handprobe`/`nicht-herstellbar`). Zwei Bedeutungen unter einem Schlüssel wären ein Vertragsbruch. Nicht `schwere`: Die Marke misst Notwendigkeit, nicht Schwere (Severity), siehe Regel 1. *Herkunft: §3.4.*

**5 · Warum die vorhandenen Werkzeuge die Lücke nicht schließen.**
- **Kontra-Prüfung:** kennt heute drei Urteile (`streichen`, `behalten`, `falsch gedacht`) samt Router-Urteil `strittig` (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`, Abschnitt `WFB-KONTRA-01`). Was weder nötig noch falsch ist, wird gehalten. Genau dieser Mittelfall bläht Pläne auf. Sie läuft einmal pro Plan, nicht pro Fassung: Was danach wächst, läuft an ihr vorbei. Und sie steht im Kontra-Abschnitt des Plan-Docs, den Hans nicht liest. Triage ersetzt die Kontra nicht, sie schließt diese drei Löcher. Eine fehlende Messung dreht die Marke `muss`/`soll`/`kann` nicht automatisch: bei `ungemessen` kommt zuerst der billigste Erkenntnisschritt oder „Messweg fehlt" (Evidenz-Maßstab, `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`), ohne dass daraus eine Park- oder Verwerfen-Einstufung folgt. *Herkunft: §2, §7; Standkorrektur SYS-SICHTBARKEIT-01 W1 (2026-11-10).*
- **Scope-Control:** regelt Änderungen am Umfang (rein/raus); das Set entscheidet sie und macht sie sichtbar (Start-Meldung, „⚠ SCOPE-ÄNDERUNG"). Bei der Erst-Anlage eines Plans gibt es keine Änderung, also greift sie dort nicht. Triage regelt die Notwendigkeit jedes Bestandteils, auch bei der Erst-Anlage. *Herkunft: §2, §7.*
- **MVP-Regel** (MVP-Reduktion → Folge-Strang-Pflicht): arbeitet am Schnitt zwischen Wellen einer Initiative, nicht an der Notwendigkeit eines einzelnen Bestandteils innerhalb eines Plans. *Herkunft: §2.*

## Wo der Rest steht

- **Die drei Werte, ihre Zuordnung (`muss` → bauen · `soll` → parken mit Trigger · `kann` → verwerfen) und „keine eigene Prüfung":** [`agents/_kernel.md`](../../AGENTS.md), P0-Zeile Bestandteil-Triage.
- **Schreibweise, Spalte in der Hans-Übersicht, „Erkennung/Durchsetzung nicht gebaut":** [`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`](../../regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md).
- **Wirksamkeits-Pilot:** Ticket `SYS-TRIAGE-PILOT-01`, Park-Eintrag PARK-18 im [Park-Register](./REFERENZ_Park-Register.md).
