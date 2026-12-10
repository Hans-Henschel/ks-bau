---
name: feedback-dossier-statt-lebende-karte
description: Für die Planung eines Groß-Umbaus (nicht für die Pflege der Bauplan-Docs) wird die Doc-Form um Wellen-Tabelle und Bild gebaut; ein einmaliges HTML-Dossier mit vielen Schemata statt einer fortlaufend gepflegten Karte ist dafür die ungeprüfte Praxis
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

Für die Planung eines Groß-Umbaus (Architektur-Umwälzung) wird die Doc-Form um Wellen-Tabelle und Bild gebaut (Why unten, selbst ungeprüfte Praxis); ein einmaliges HTML-Dossier mit vielen Schemata statt einer fortlaufend gepflegten Karte ist dafür die ungeprüfte Praxis (Herkunft), kein belegter Zwang. Geltungsbereich: die Planung eines Groß-Umbaus, nicht die laufende Pflege der Bauplan-Docs; für sie gilt die Plan-Doc-Regel (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`).

**Why:** Bei Bauplänen liest Hans faktisch nur die Wellen-Tabelle, alles andere kaum. Eine Doc-Form
für Architektur-Umwälzungen muss deshalb um Tabelle + Bild herum gebaut sein, nicht um Fließtext.
Maschinenwissen (Dateipfade, Verträge, Belege) gehört in getrennte Dateien, nicht in seine Ebene.

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `635bb38f1a`).
Aus dem Kopf (description) hierher verschoben (W7-E2 2026-12-01): „will Hans“ · „die lebende /karte lehnt er als unpraktikabel ab“ (eine Karte `/karte` gibt es im Repo nicht: `git grep -n "/karte"` über `scripts`, `.claude`, `.opencode`, `agents`, `AGENTS.md`, `docs/tech` 0 Treffer).
Abgelöst am 2026-12-02 (W8), Grund: F1/F2: die Formvorschrift stand ohne Geltungsbereich und ohne Beleg; die Datei begründet die Doc-Form nur mit dem Why-Satz (Hans liest bei Bauplänen faktisch nur die Wellen-Tabelle; Doc-Form um Tabelle und Bild), und dieser Satz ist selbst ungeprüfte Praxis (Herkunft: „ungeprüfte Praxis“); außerdem `git grep -n "/karte"` über `scripts`, `.claude`, `.opencode`, `agents`, `AGENTS.md`, `docs/tech` hat 0 Treffer (Beschreibung); alter Wortlaut: „Für Groß-Umbau-Planung ein einmaliges HTML-Dossier mit vielen Schemata statt einer fortlaufend gepflegten Karte“
Abgelöst am 2026-12-02 (W8), Grund: F1/F2: die Formvorschrift stand ohne Geltungsbereich und ohne Beleg; die Datei begründet die Doc-Form nur mit dem Why-Satz (Hans liest bei Bauplänen faktisch nur die Wellen-Tabelle; Doc-Form um Tabelle und Bild), und dieser Satz ist selbst ungeprüfte Praxis (Herkunft: „ungeprüfte Praxis“); außerdem `git grep -n "/karte"` über `scripts`, `.claude`, `.opencode`, `agents`, `AGENTS.md`, `docs/tech` hat 0 Treffer (Regelteil); alter Wortlaut: „Für Groß-Umbau-Planung wird ein einmaliges HTML-Dossier mit vielen Schemata erstellt, keine fortlaufend gepflegte Karte.“
Abgelöst am 2026-12-02 (W8), Grund: Audit R2: „(Why unten)“ stellte den Why-Satz als Begründung hin, obwohl er selbst ungeprüfte Praxis ist (Herkunft); W8-Zwischenstand-Wortlaut: „Für die Planung eines Groß-Umbaus (Architektur-Umwälzung) wird die Doc-Form um Wellen-Tabelle und Bild gebaut (Why unten); ein einmaliges HTML-Dossier mit vielen Schemata statt einer fortlaufend gepflegten Karte ist dafür die ungeprüfte Praxis (Herkunft), kein belegter Zwang.“
