---
name: feedback_achsenwechsel_tests_gruen_wie_vorher_falsch
description: "Bei einer Welle, die die Zähl-/Semantik-Achse eines Mechanismus wechselt, ist \"Testbestand grün wie vorher\" ein falsches Abnahmekriterium — Test-Migration gehört von Anfang in den Scope."
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

Wenn eine Welle die **Achse** ändert, nach der ein bewachter Mechanismus urteilt (Beispiel: der Wiederholungs-Riegel zählt statt „jede fehlerartige Zeile" nur noch „Werkzeug-Meldungen"), dann kodieren die bestehenden Tests die **alte** Achse. Der Bau lässt sie zwangsläufig rot werden; ob die roten Tests Alt-Achsen-Attrappen sind oder eine echte Lücke belegen, ist vor dem Umbau zu prüfen (siehe unten).

**Warum:** Das Abnahmekriterium „bestehender Testbestand grün wie vorher" ist bei einem Achsenwechsel **unmöglich und falsch**; Kontra-Prüfung und Plan-Gegencheck übersehen es leicht. Ein grüner Alt-Test, der die **alte** Achse kodiert, würde bedeuten, dass die Achse gar nicht gewechselt hat; Tests unveränderter Teilverträge dürfen grün bleiben.

**How to apply:**
- Beim Planen einer Welle, die Semantik/Achse eines getesteten Mechanismus ändert: die **Test-Migration** von Anfang als Scope-Bestandteil einplanen (die Testdatei in den Claim), nicht erst als Blocker im Bau entdecken.
- Das Abnahmekriterium heißt dann „Tests auf die **neue** Achse überführt (Prüfzweck erhalten, echte Wächter behalten) + voll grün + ein Regressions-Test, der die neue Achse gegen Zurückdrehen sichert" — nicht „grün wie vorher".
- Vor dem Test-Umbau read-only verifizieren, ob die roten Tests Alt-Achsen-Attrappen sind oder eine **echte** Lücke belegen (echter Mitschnitt gegen Testeingabe halten). Nur bei Artefakt migrieren; bei echter Lücke Rollback vorlegen.
Siehe [[feedback_zurueckgestellte_welle_scope_grounden_2026-09-09_claude-ext]], [[feedback_pruefer_gruen_muss_erreichbar_sein_2026-09-09_claude-ext]].

**Herkunft (ungeprüfte Praxis, 2026-08-21):** Alter Wortlaut mit dem Belegfall W-RIEGEL-2 (2026-08-21):
Wenn eine Welle die **Achse** ändert, nach der ein bewachter Mechanismus urteilt (Beispiel W-RIEGEL-2 2026-08-21: der Wiederholungs-Riegel zählt statt „jede fehlerartige Zeile" nur noch „Werkzeug-Meldungen"), dann kodieren die bestehenden Tests die **alte** Achse. Der Bau lässt sie zwangsläufig rot werden — im Belegfall 8 Tests, alle synthetische Alt-Achsen-Attrappen, **keine** echte Lücke.
**Warum:** Der Bauplan hatte als Abnahmefall „bestehender Testbestand grün wie vorher". Das ist bei einem Achsenwechsel **unmöglich und falsch** — und Kontra-Prüfung UND zwei Plan-Gegenchecks haben es übersehen. Ein grüner Alt-Test nach einem Achsenwechsel würde bedeuten, dass die Achse gar nicht gewechselt hat.
Alter Wortlaut (Stapel 7) der Einleitung: „Der Bau lässt sie zwangsläufig rot werden; das sind typischerweise synthetische Alt-Achsen-Attrappen, keine echte Lücke (zu prüfen, siehe unten).“
Abgelöst am 2026-12-01, Grund: zu absolut gegen den Geltungsbereich des ersten Absatzes (nur Tests, die die alte Achse kodieren; Router-Gegenlesung W6-E4 Z5-8), alter Wortlaut des Satzes im Regelteil: „Ein grüner Alt-Test nach einem Achsenwechsel würde bedeuten, dass die Achse gar nicht gewechselt hat."
