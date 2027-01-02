---
name: feedback-gegencheck-abbruchgrenze
description: "Plan-Gegencheck: keine Rundenzahl hält an; Einwand nur bei Ziel-Änderung oder Nicht-Rückholbarem an Hans, sonst korrigieren/Gegenposition mit Beleg in Bilanz"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 7bcc0ba6-f698-468e-9edf-030cdd35dc1e
  modified: 2026-08-03T23:39:26.876Z
lagen:
  - Bevor ein Bau-Plan an Hans geht
bindung: P2
maschinell geprüft: ""
---

**Abbruchgrenze für den Plan-Gegencheck (nach Gewicht statt nach Rundenzahl):** Ein gebundener Einwand geht nur an Hans, wenn er ein Ziel ändern würde oder Nicht-Rückholbares auslöst (Kern, Halt (5)); jeden anderen entscheidet das Set (korrigieren oder belegte Gegenposition) und weist ihn in der Bilanz aus. Die Rundenzahl hält nichts mehr an, `gegencheck.py` warnt ab der vierten Fassung nur laut (`scripts/pruef_runden.py:24-27`, `FREIE_RUNDEN = 3`). Ein konkret begründetes Einzel-NO-GO bindet nur, wenn die Klasse des Einwands in der gesetzten Prüf-Stufe „bindet“ trägt (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_pruef_stufe_2026-11-19_ticket-2595.md`, Abschnitt „Klassen und Schwelle“: „Ziel“, „Nicht-rückholbar“, „Pflichtfrage“ und „Kern“ in jeder Stufe, „Schaden“ ab mittel, „Rand“ nur bei schwer, „Lücke“ nie); ein Werkzeug-Ausfall oder bloße Detailtiefe-Forderung (Klasse „Lücke“) ist kein Architektur-Veto (`WFB-PLAN-01`, `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`).

**Why:** Die Prüf-Stationen `WFB-KONTRA-01` + `WFB-PLAN-01` (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`) werten Einzel-Urteile aus, nicht den Exit-Code (Kern, `AGENTS.md` §„Plan-Gegencheck statt Solo-Plan“); ein gebundener Einwand verlangt Überarbeiten oder eine belegte Gegenposition (so oben) — nicht Iterieren bis grün. Zwei belegte Kreisel-Signale:
- Ein Prüfer urteilte auf **demselben unveränderten Text** einmal GO, einmal NO-GO. Ab da ist das Tor Rauschen, kein Maßstab.
- In späten Runden betrafen alle Funde nur noch Test-Konstruktion, mehrfach Fehler, die die Vorfassung erst eingebaut hatte, um den Vorwurf davor zu heilen. Prüfer finden immer etwas — das ist ihr Auftrag, kein Fortschrittsmaß.
Kosten: Ein Kreisel verbraucht Prüfer-Kontingente ohne Erkenntnisgewinn.

**How to apply:** Überarbeitungs-Runden zählen (die Warnung ab der vierten Fassung ist ein Kreisel-Signal, kein Halt), Einzelurteile prüfen und begründete Blocker benennen. Kein automatisches Durchlassen und kein Weiterschleifen: ein gewichtiger Einwand geht als Entscheidungspunkt an Hans, jeder andere mit belegter Gegenposition in die Bilanz. Bei Verdikt-Wechsel auf unverändertem Text erst den Befund prüfen, nicht aus dem Gesamt-Exit eine Zustimmung ableiten.

**Herkunft (ungeprüfte Praxis, 2026-08-04):**
Hans 2026-08-04, nach 17 Fassungen und 15 Gegencheck-Läufen an einem einzigen Plan-Doc (W-VidFund-10): „Wieso machst du 17 Fassungen für einen Plan? Spinnst du?"
**Abbruchgrenze für den Plan-Gegencheck (K1 #1981, 2026-11-15: nach Gewicht statt nach Rundenzahl):**
Alter Wortlaut (Bezug auf den Lauf mit 17 Fassungen): „Zwei belegte Kreisel-Signale aus diesem Lauf:“; „Kosten: zwei Prüfer-Kontingente (glm, kimi) liefen dabei leer.“

Alter Wortlaut des Verweises in der Abbruchgrenze (W6-E3b 2026-11-30; `WORKFLOW_BUILD.md` liegt nur noch unter `_archive/vorhaben/rules/`, die Kennung `WFB-PLAN-01` steht in der genannten Regel): „(`WORKFLOW_BUILD.md` `WFB-PLAN-01`)“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:40 @ 9cd47610e6` und `regel_plan_gegencheck_ablauf` (Zeile `WFB-PLAN-01`: „Nicht der Gesamt-Exit entscheidet, sondern die Einzel-Verdikte“; ein Satz „Exit ≠ 0 ⇒ Plan geht NICHT zu Hans“ steht dort nicht), alter Wortlaut: „Die Regel „Exit ≠ 0 ⇒ Plan geht NICHT zu Hans" (`WFB-KONTRA-01` + `WFB-PLAN-01`, …) verlangt Überarbeiten — nicht Iterieren bis grün.“
Aus dem Regelteil hierher verschoben (Fallzahl, Ausnahme (ii)): „Ab Runde 5“ (jetzt „In späten Runden“).
Abgelöst am 2026-12-02 (W8), Grund: `regel_pruef_stufe_2026-11-19_ticket-2595.md:45-53` (Klassen-Tabelle: nur Klassen mit „bindet“ halten auf, der Rest steht in der Bilanz); alter Wortlaut: „Ein konkret begründetes Einzel-NO-GO bleibt bindend; ein Werkzeug-Ausfall oder bloße Detailtiefe-Forderung ist kein Architektur-Veto (`WFB-PLAN-01`, `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`).“ · „Die Prüf-Stationen `WFB-KONTRA-01` + `WFB-PLAN-01` (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`) werten Einzel-Urteile aus, nicht den Exit-Code (Kern, `AGENTS.md:40 @ 9cd47610e6`); ein gebundener Einwand verlangt Überarbeiten — nicht Iterieren bis grün.“
Abgelöst am 2026-12-02 (W8), Grund: Zeilenangabe: `FREIE_RUNDEN = 3` steht in `scripts/pruef_runden.py:27` (`sed -n 24,27p`: Kommentar zur Warnung ab der vierten Fassung und die Konstante), alter Wortlaut: „`scripts/pruef_runden.py:25`“
