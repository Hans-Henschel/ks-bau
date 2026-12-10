---
name: Wer eine Fähigkeit ergänzt, korrigiert jede Textstelle, die den alten Zustand als gewollt nennt
description: Ein Kommentar oder Docstring, der einen überholten Zustand als Absicht ausgibt („bewusst ohne X"), beantwortet jede spätere Nachfrage im Voraus und hält die Lücke Monate am Leben. Im selben Bau alle solchen Textstellen korrigieren; ein Prüf-Text prüft die Kommentare, die er zitiert, am Code nach.
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

Ein Kommentar, ein Docstring, eine Test-Beschreibung oder eine Architektur-Notiz, die einen überholten Zustand als Absicht ausgibt („bewusst ohne X", „hat keinen Prüfschritt"), beantwortet jede spätere Nachfrage, bevor sie gestellt wird.

## How to apply

1. Der Brief für einen Bau, der eine Fähigkeit ergänzt, verlangt: im **selben** Bau jede Textstelle korrigieren, die den alten Zustand als gewollt beschreibt (Docstrings, Abschnitts- und Inline-Kommentare, Test-Beschreibungen, Regel- und Architektur-Texte).
2. Der Schluss-Sweep per Grep zielt auf die **Behauptung**, nicht auf den Bezeichner (z. B. `ohne Prüfschritt|bewusst ungesetzt`, nicht der Funktionsname).
3. Ein selbsttragender Prüf-Text erbt die Irrtümer der Kommentare, die er zitiert. Wer ihn baut, prüft zitierte Kommentare vorher am Code nach; sie sind Beweislage, kein Beiwerk.

**Herkunft (ungeprüfte Praxis, 2026-08-04):** Lehre „11bc Ein Kommentar, der einen überholten Zustand als Absicht ausgibt“ (neu 2026-08-04) in `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`, Zeile 4177 (nicht die anderen Lehren 11bc, Zeilen 178 und 4686); verwandt `feedback_doc_form_hat_code_konsumenten_2026-09-09_claude-ext.md`.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Entstehung, Ausnahme (ii)): „So blieb ein Umbau-Rest Monate unbemerkt, obwohl alle Schwester-Wege den Schritt hatten.“
