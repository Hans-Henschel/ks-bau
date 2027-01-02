---
name: feedback_bauplan_eine_chronologische_tabelle
description: Bauplan-Hans-Übersicht trägt GENAU EINE chronologische Wellen-Tabelle — nie zwei getrennte, auch nicht als Phasen-Blöcke mit eigener Tabelle.
metadata:
  type: feedback
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

Die Hans-Übersicht eines Bauplans trägt **genau eine** Wellen-Tabelle, **chronologisch** über alle Wellen (Erst-Bau + Folge-Wellen + geparkte), in der kanonischen Form (`| Welle | Was sie tut (in einfach) | notwendigkeit | Status |`, optional mit `Hängt ab von` rechts nach `Status`). Neue Folge-Wellen werden **in dieselbe Tabelle einsortiert**, nicht als zweite Tabelle/Zwischenüberschrift angehängt.

**Why:** Hans liest die Übersicht als eine Liste; zwei getrennte Tabellen (z.B. „W-Wellen" + separater „F-Block") zwingen ihn, zwei Stellen zu lesen und die Reihenfolge selbst zu rekonstruieren.

**How to apply:** Beim Nachtragen neuer Wellen in einen bestehenden Bauplan die vorhandene Tabelle erweitern und chronologisch neu ordnen; geparkte Wellen und `kann`-Punkte stehen in **derselben** Tabelle. Im Hauptplan stehen nur Wellen, keine Etappen oder Entscheid-Zeilen. Hat eine Welle einen eigenen Wellen-Bauplan, stehen ihre Etappen nur dort. Eine Hauptplan-Zeile ist dann keine Pflicht, unabhängig davon, ob der Hauptplan eingefroren ist; eine vorhandene Zeile mit Link ist zulässig, höchstens eine je Wellen-Plan. Der Rück-Link im Wellen-Plan bleibt Pflicht. Offene Entscheidungen stehen kurz nummeriert unter „Bei Dir", ohne feste Zeilenzahl; bei eigenem Wellen-Bauplan stehen sie dort; wird im Hauptplan darauf verwiesen, dort nur Anzahl+Link. Entschiedenes geht nach unten oder in einen ADR oder PR-Text. Keine Unter-Unter-Pläne. Umbenannte/aufgegangene Wellen (z.B. W4→F2) verlieren ihre eigene Zeile; ein kurzer Hinweis-Satz unter der Tabelle erklärt Umbenennung/Streichung. Kanonische Form und Kopier-Gerüste: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Bauplan-Doc: drei Schichten (kanonische Tabelle) und §Plan-Form (Gerüste), `regeln/vorlage_bauplan_header.md`. Verwandt: [[feedback_bauplan_doc_vor_bau_nicht_nur_chat]] · [[feedback_menschen_lesbarkeit_erste_prio]].

**Herkunft (Entscheidung mit Begründung, 2026-09-11):**
Aus dem Regelteil hierher verschoben, Satz der Why-Zeile: „Wiederholte Korrektur (2026-09-11, „nicht zwei Tabellen … alles in eine und chronologisch")."
Abgelöst am 2026-12-01, Grund: Ziel-Regel `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md:75,83` (`Hängt ab von` ist optional), alter Wortlaut: „`| Welle | Was sie tut (in einfach) | notwendigkeit | Status | Hängt ab von |`“.
Abgelöst am 2026-12-02 (W8), Grund: Eine Akte entsteht nicht mehr (`regel_plan_doc_ablage_namen_schichten…:55`), Entschiedenes steht nach der Plan-Regel „unten bei den Entscheiden oder in einem ADR oder PR-Text“ (`:73`); alter Wortlaut: „Entschiedenes geht nach unten oder in die Akte.“
Abgelöst am 2026-12-02 (W8), Grund: Die Überschrift „Bauplan-Form“ gibt es in der Plan-Regel nicht (`grep -n "^## " regel_plan_doc_ablage…`: „Plan-Form — der Vertrag“ :46, „Bauplan-Doc: drei Schichten“ :70); die kanonische Tabelle steht unter „Bauplan-Doc: drei Schichten“, die Gerüste unter „Plan-Form“; alter Wortlaut: „Kanonische Form und Kopier-Gerüste: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Bauplan-Form, `regeln/vorlage_bauplan_header.md`.“
