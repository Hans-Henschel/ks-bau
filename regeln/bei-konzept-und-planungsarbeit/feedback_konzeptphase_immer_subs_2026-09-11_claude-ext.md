---
name: feedback_konzeptphase_immer_subs
description: "In Konzept-/Brainstorm-Phasen immer Subs zur kritischen Prüfung + Ideenfindung losschicken, bevor eine Empfehlung steht (Regel, nicht optional)"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: ad187383-b6fe-495c-8799-9bc6a7f905fe
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

In **Konzeptphasen** (Brainstorm/Design, vor jedem Bau) IMMER mehrere read-only Denk-Subs in verschiedene Richtungen losschicken — **kritische Prüfung UND Ideenfindung** — bevor der Router eine Empfehlung/Synthese vorlegt. Das ist **Regel**, nicht optional. Im Brainstorm-Gang (`AGENTS.md`, Zeile „Brainstorm-Gang", Detail `regel_brainstorm_gang_ruhe_ausnahmen`) greift sie beim Wechsel zur Planung oder bevor aus dem Gang eine Konzept-Empfehlung wird, auf Hans' Wunsch jederzeit.

**Why:** Mehrere unabhängige Blickwinkel triangulieren den Schmerz, decken Risiken + Vorbilder auf, die ein einzelner Denkpfad verpasst.

**How to apply:** Pro Konzept-/Design-Phase einen Mix aus **Kritikern** (Ballast/Pflege/Failure-Modes) + **Ideenfindern** (Vorbilder, neue Winkel) dispatchen, jeder mit eigener Brille, `run_in_background`, read-only (nur Denken, kein Bau). Quellen-Recherche fährt mit kleinen Modellen, Ideen- und Prüf-Aufträge nach der Auswahl-Engine mit ihren Freigaben; Versand-Standard ist der Adapter — Detail: `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`. Danach verdichten — Sub-Output ist Befundmaterial, Router entscheidet. Hans steuert die Richtungen mit, bevor sie fliegen, wenn er will.

**Abgrenzung:** Die unabhängigen Denk-Subs für Konzept/Brainstorm ergänzen, ersetzen aber nicht Kontra und Plan-Gegenchecks (freigegebene Prüfer nach Prüf-Stufe) bei substanzieller Plan-Arbeit (`WFB-KONTRA-01`/`WFB-PLAN-01`). Ein einzelner kritischer Sub ist keine Pflichtstation.

**Herkunft (Entscheidung mit Begründung, 2026-06-26):**
Hans-Direktive 2026-06-26: In **Konzeptphasen** (Brainstorm/Design, vor jedem Bau) IMMER mehrere read-only Denk-Subs in verschiedene Richtungen losschicken — **kritische Prüfung UND Ideenfindung** — bevor der Router eine Empfehlung/Synthese vorlegt. Ab jetzt die **Regel**, nicht optional.
Beleg: die 5-Sub-Runde zur Feature-Landkarte (Bausystem-Visualisierung) konvergierte hart auf denselben Kern + grub Hans' eigenen `_archive/docs/renovation/konzepte/KONZEPT_Feature-Landkarte.md`-Anker (15.06.) wieder aus, den der Router solo übersehen hätte.
Abgelöst am 2026-12-02 (W8), Grund: Zeile :20: Rolle „Skeptiker“ abgeschafft (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); die Pflichtprüfung benennt der Satz davor (Kontra und Plan-Gegencheck); alter Wortlaut: „Ein einzelner Skeptiker-Sub ist keine Pflichtstation.“
