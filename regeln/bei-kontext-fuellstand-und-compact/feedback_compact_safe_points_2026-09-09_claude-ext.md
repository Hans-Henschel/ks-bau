---
name: Compact-Safe-Points — niemals mid-Subagent compacten
description: "Ein Compact ist nur an Safe-Points unschädlich; der Router schlägt keins vor (Hans 2026-12-10), nie zwischen Subagent-Dispatch und Sub-Notification."
lagen:
  - Bei Kontext-Füllstand und Compact
bindung: P2
maschinell geprüft: ""
---
`/compact` darf nur an Safe-Points laufen; der Router schlägt es nicht vor, ob es läuft, entscheidet Hans (Kern `AGENTS.md` §„Kontext-Füllstand“ (Halte-Schwelle)). Niemals zwischen einem Subagent-Dispatch (Tool-Call) und der Sub-Notification (Tool-Result), weil das Tool-Use/Tool-Result-Paar sonst auseinanderbrechen kann und der zurückkehrende Sub-Bericht keine Anker mehr im komprimierten Kontext findet.

**How to apply:**

1. **Safe-Points (ein Compact durch Hans oder Auto-Compact ist nur hier unschädlich; der Router schlägt keins vor):**
   - Nach Audit-🟢 einer Welle, VOR nächstem `ks-brief-build`
   - Nach Hans-Live-Test-OK, VOR Folge-Welle
   - Vor Session-Pause (>30 Min absehbar; ⚠ BAUCH) als Cache-Schutz
   - Vor Phase-Wechsel (z.B. Phase 4 → Phase 5)

2. **Kein Compact an diesen Punkten:**
   - Zwischen `Agent`-Dispatch und Sub-Notification (Tool-Call ohne Tool-Result)
   - Während laufender Pflicht-Lese-Liste-Verifikation
   - Mitten in einem Schreibvorgang
   - Vor Audit (Sub-Bericht muss vollständig in Volltext da sein für Grep-Verifikation per `feedback_subagent_berichte_grep_verifizieren.md`)

3. **Auto-Compact:** es gilt die Standard-Schwelle des Werkzeugs; eine eigene Prozent-Einstellung ist nicht gesetzt. Auto-Compact ist Notbremse, nicht Routine.

4. **Mess-Stab:** Schlägt der Router ein `/compact` vor, während ein Tool-Use ohne Tool-Result im Konversations-Tail steht, ist das ein Disziplin-Verstoß des Routers. Wenn Hans fragt „compact jetzt?" während Subagent läuft, antwortet der Router „erst nach Sub-Notification".

**Verhältnis zu `regeln/bei-kontext-fuellstand-und-compact/feedback_compact_disziplin.md`:** Diese Datei ergänzt die Compact-Disziplin um die Mid-Bau-Schutz-Klausel. Beide gelten parallel. Es gibt **kein** starres Minuten-Fenster; Halte-Punkt ist die Kontext-Schwelle (Kern-Block „Kontext-Füllstand").
**Herkunft (ungeprüfte Praxis, 2026-09-09):** Datum aus dem Dateinamen. Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Ausnahme (d), `safe_file_ops` gibt es als Regel nicht mehr): „Mitten in `safe_file_ops`-Schreibvorgang"
Abgelöst am 2026-12-02 (W8), Grund: die Zeilen nannten keinen Täter und ließen `/compact` als Handlung des Sets lesen (Kern `AGENTS.md:125 @ c14ca70f2a`: „Hans wählt `/compact` oder neuen Chat“; `feedback_compact_disziplin.md` Sektion B: der Router nennt die Empfehlung; der Slash-Befehl ist nicht vom Set auslösbar); alter Wortlaut: Beschreibung „Manuelles /compact nur an Safe-Points (nach Audit-🟢, vor nächstem Brief-Build).“ · „`/compact` darf nur an Safe-Points laufen. Niemals zwischen einem Subagent-Dispatch (Tool-Call) und der Sub-Notification (Tool-Result), weil das Tool-Use/Tool-Result-Paar sonst auseinanderbrechen kann und der zurückkehrende Sub-Bericht keine Anker mehr im komprimierten Kontext findet.“ · „1. **Manuelles `/compact` nur an diesen Punkten:**“ · „2. **Niemals manuell compacten:**“ · „Wenn ich `/compact` manuell aufrufe während ein Tool-Use ohne Tool-Result im Konversations-Tail steht, ist das ein Disziplin-Verstoß. Wenn Hans fragt „compact jetzt?" während Subagent läuft, antworte „erst nach Sub-Notification".“
Abgelöst am 2026-12-10 (#4033), Grund: Hans' Wort 2026-12-10 („ich will kein compact irgendwo zu stehen haben“); alter Wortlaut: Beschreibung „Der Router empfiehlt /compact nur an Safe-Points (Hans führt aus; nach Audit-🟢, vor nächstem Brief-Build).“ · „Der Router empfiehlt es nur dort, ausführen kann es nur Hans“ · „1. **Der Router empfiehlt `/compact` nur an diesen Punkten (Hans führt aus):**“ · „2. **Der Router empfiehlt `/compact` niemals:**“.
