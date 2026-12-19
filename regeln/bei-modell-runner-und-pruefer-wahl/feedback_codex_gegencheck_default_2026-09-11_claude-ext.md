---
name: Gegencheck Pflicht bei jeder Code-Substanz — modell-neutral (freigegebene Prüfer nach Prüf-Stufe)
description: "Adversarial-Gegencheck Pflicht bei jeder Code-Substanz-Welle, modell-neutral, Prüferzahl nach Prüf-Stufe (leicht einer, mittel und schwer zwei Familien)."
type: feedback
originSessionId: 42bb0863-6d2f-48be-accf-c7993417f48e
modified: 2026-07-23T23:50:03.139Z
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---
**Geltender Weg** (Prüferzahl nach Prüf-Stufe, `regel_pruef_stufe`: bei leicht ein Prüfer, bei mittel und schwer zwei aus zwei Familien): Plan-Arbeit: Kontra (`WFB-KONTRA-01`) und Plan-Gegenchecks der Stufe (`WFB-PLAN-01`); Code-Audit: die freigegebenen Prüfer der Stufe über `scripts/gegencheck.py --pruef-art audit` (`WFB-AUDIT-02`). Einzelurteile zählen, nicht der Gesamt-Exit allein. Codex ist kein Pflichtpfad; kein Subagent-/Companion-Weg für den Gegencheck.

Bei jeder Welle mit Code-Substanz gilt das modell-neutrale Audit-Tor; ein kleiner Edit ist keine Ausnahme. Grund: Ein zweiter Prüfer erkennt, was der Einzelgang übersieht.

> **Dispatch:** `scripts/gegencheck.py` fährt die freigegebenen Prüfer der Stufe als Direct-CLI. Die Modellwahl folgt dem aktuellen Adapter/der Registry, nicht einem festen Codex- oder Companion-Pfad.

Bei UX-berührenden Wellen den Prüfern explizit beschreiben, was Hans vorher und nachher sieht und was verschwinden soll. Technisch saubere Änderungen ohne dieses Ziel können die Bedienung dennoch brechen.

**How to apply:**

1. **Bei substanzieller Plan-Arbeit:** Kontra einmal pro Plan, danach die Plan-Gegenchecks der Prüf-Stufe (freigegebene Prüfer, `regel_pruef_stufe`) auf das selbsttragende Plan-Doc vor Hans-Präsentation; keine Rundenzahl hält an (Kern `AGENTS.md` §„Halte-Liste“, Halt (5); `regel_plan_gegencheck_dreizehn_regeln` Nr. 9).
2. **Anti-Bias-Brief:** „Du musst nicht zustimmen; nenne eine falsche Aussage und warum sie falsch ist." Relevante Quellen vollständig benennen; Suchen bleibt erlaubt.
3. **Bei Code-Substanz:** Audit nach dem Bau; kein Modell fest als Prüfer oder Bauverbot aus dieser Regel ableiten.

**Mess-Stab:** Code-Bau ohne Audit nach Bau verletzt die Pflicht; ein fehlender Codex-Lauf für sich ist kein Verstoß.

**Bei Mini-Wellen** darf der Brief knapp sein; Audit nach jedem Bau bleibt Pflicht. Der Plan-Gegencheck hat den substanziellen Plan-Trigger, keine Codex-Klassen-Schwelle.

**Verhältnis:** Der aktuelle Ablauf steht in `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md` (`WFB-KONTRA-01`, `WFB-PLAN-01`) und `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md` (`WFB-AUDIT-02`); ältere Codex-Plugin-Regeln sind kein Betriebsweg.

**Ausfall:** Ein Werkzeug-Ausfall ist kein inhaltlicher Plan-Einwand und kein GO. Fehlerbild melden; Wiederholung/Eskalation nach `WFB-PLAN-01` bzw. `WFB-AUDIT-02`, nie still überspringen oder ein Einzelurteil als gesamte Prüfkette ausgeben.

**Modellwahl:** Der Adapter wählt die Prüfer der Stufe mit Freigabe `pruefung` (bei mittel und schwer zwei aus zwei Familien) aus der aktuellen Registry; keine feste erste Wahl und keine eingefrorene Ersatzliste.

**⚠ Werkzeug-Fallstricke (empirisch — betrifft JEDEN Pflicht-Gegencheck):**
1. **Einzelurteile lesen:** `scripts/gegencheck.py` gibt `findings[]` je Prüfer aus; bei NO-GO die konkret falsche Aussage und Begründung prüfen, nicht nur den Gesamt-Exit.
2. **Unparsbares Verdikt ist kein GO.** Der Plan-Prüftext muss selbsttragend sein; Prüfer dürfen im Repo suchen. Werkzeug-Ausfälle werden laut benannt und nach dem Ablauf-Vertrag behandelt, nicht durch bloße Prompt-Kürzung wegdefiniert.
3. **Modell-Namen aus der autoritativen Registry holen** (`opencode models`), nicht aus der Paarungstabelle raten — die Kurzform dort (`opencode:kimi-k3`) ist **nicht** der Name der Zugangsliste (Belegfall B13 2026-08-04, `scripts/build.py:1684-1688`: die Zugangsliste führte damals `kimi-for-coding/k3`; Stand 2026-12-02 führt `opencode models` Kimi K3 als `opencode/kimi-k3` und `opencode-go/kimi-k3`, ein Eintrag `kimi-for-coding/` kommt nicht vor).
4. **Ein GO und ein NO-GO ist kein Patt.** Das NO-GO kann tiefer verifiziert haben und recht behalten. Bei Dissens den ausführlicheren Befund selbst am Code nachmessen, nicht mitteln. Das Nachmessen geht an einen read-only Helfer (Kern `AGENTS.md` §„Der Router erzeugt nichts“); der Router entscheidet nach dessen Beleg (Kern `AGENTS.md` §„Arbeitsmodus“).

**Live-Test-Hotfix:** Auch Klasse-0-Edits laufen über die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.), delegierten Bau, Audit, technisch mögliche Tests, Protokoll und Welle-Abschluss. Kein direkter Hauptchat-Edit und kein Codex-Sonderweg.

**Herkunft (Entscheidung mit Begründung, 2026-05-06):**
**Why:** Hans-Direktive 2026-05-06 nach Codex' starker Phase-3-Diagnose der KS-Verschlimmbesserung. Codex hat in einem Lauf erkannt was ich allein nicht klar sah: dass Phase 3 den Hauptagent gewachsen statt geschrumpft hat (+24 % Z. / +60 % Bytes), dass die Domain-Predigten doppelt zur Spezialist-Persona liegen, und dass ohne Vor-Lese-Verlagerung kein 50-70 %-Ziel erreichbar ist. Plus: Codex hat den Mess-Anker „80k → 35-40k" als Phase-2-Schätzung entlarvt, nicht Phase-3-Messung. Mein Einzelgang-Plan wäre überengineert weitergebaut ohne Codex-Cross-Cut.
Alte Beschriftung der Fallstricke-Liste: „**⚠ Werkzeug-Fallstricke 2026-07-24 (empirisch, Panel W-SKILLS-KERN — betrifft JEDEN Pflicht-Gegencheck):**“
Alter Wortlaut des Satzes in Punkt 4 (Bezug auf das Panel W-SKILLS-KERN): „Im Panel-Fall hatte das NO-GO tiefer verifiziert und behielt in allen nachgeprüften Punkten recht.“
Alter Wortlaut des Ablauf-Verweises (W6-E3b 2026-11-30; das Ziel liegt nur noch als `_archive/vorhaben/rules/WORKFLOW_BUILD.md`): „Der aktuelle Ablauf steht in `WORKFLOW_BUILD.md` (`WFB-KONTRA-01`, `WFB-PLAN-01`, `WFB-AUDIT-02`)“
Alter Wortlaut des Kopfes (W7-E1 2026-12-01, Änderungsgeschichte aus `name` und `description` hierher verschoben, Ausnahme (a)): name-Ende „, nicht mehr Codex-fixiert" · description „Seit 2026-07-23 modell-neutral: …, nicht mehr an Codex gebunden."
Abgelöst am 2026-12-01 (W7-E3 Audit R1), Grund: Der Regelteil trug ein Datum und einen Verweis in die Geschichte; beides steht im Herkunftsteil (Why-Zeile oben); alter Wortlaut des Grundes: „Grund: Ein zweiter Prüfer erkennt, was der Einzelgang übersieht (Hans-Direktive 2026-05-06, Why-Zeile unten).“
Abgelöst am 2026-12-02 (W8), Grund: Kern `AGENTS.md:20 @ ae4eb260e0` (Halt (5): „die Rundenzahl entscheidet nie“) und `regel_plan_gegencheck_dreizehn_regeln` Nr. 9 („keine Rundenzahl hält an“); alter Wortlaut: „; höchstens zwei Überarbeitungs-Runden.“
Abgelöst am 2026-12-02 (W8), Grund: `opencode models | grep -ci "kimi-for-coding"` = 0, die Zugangsliste heute führt `opencode/kimi-k3` und `opencode-go/kimi-k3`; alter Wortlaut: „(`opencode models`), nicht aus der Paarungstabelle raten — die Kurzform dort (`opencode:kimi-k3`) ist **nicht** der echte Modellname (`kimi-for-coding/k3`).“
Zusatz am 2026-12-02 (W8), Grund: „selbst am Code nachmessen“ nannte den Täter nicht, der Router erzeugt nichts und prüft nicht selbst (Kern `AGENTS.md` §„Der Router erzeugt nichts“ und `AGENTS.md` §„Arbeitsmodus“); ein Satz angefügt, kein Satz ersetzt.
