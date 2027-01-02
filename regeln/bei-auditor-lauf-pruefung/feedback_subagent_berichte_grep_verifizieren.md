---
name: Subagent-Berichte mit Grep verifizieren — Datei-Stelle für Datei-Stelle
description: Subagent-Berichts-Behauptungen über durchgeführte Edits werden Datei-für-Datei + Stelle-für-Stelle per Grep verifiziert, nicht stichprobenartig.
type: feedback
originSessionId: b6052584-d5d3-4f7b-bc95-11fc6942ab69
lagen:
  - Bei Auditor-Lauf-Prüfung
bindung: P1
maschinell geprüft: ""
---
Damit unverifizierte Änderungen nicht ausgeliefert werden, wird bei einem Subagent-Bericht, der behauptet, dass an Datei X / Zeile Y ein bestimmter Code-Block eingefügt wurde, das im Regelfall **wörtlich per grep** verifiziert; eine Stichprobe fängt Bericht-Drift nicht.

**Why:** Ein Subagent-Bericht kann Edits behaupten, die nicht stattgefunden haben (Bericht-Drift); eine Stichprobe fängt das nicht, und unverifizierte Änderungen würden sonst ausgeliefert.

**How to apply:**

Nach jedem Subagent-Bau, vor dem Lauf des Audit-Tors (`WFB-AUDIT-02`):
1. Bericht-Sektion „Was geändert" Datei-für-Datei durchgehen.
2. Pro behauptete Datei + Stelle ein gezielter `grep -n` auf das spezifische Pattern (z.B. `result\["<feld>"\]` für Setting-Beweise, oder ein eindeutiges Code-Snippet aus der Behauptung).
3. **Die Treffer-Anzahl passt im Regelfall zur Bericht-Behauptung.** Kein Treffer wo Bericht „gesetzt" sagt → Bericht-Drift, zurück an Subagent.
4. Bei mehreren Pipelines / mehreren Dateien: jede einzeln, nicht „eine geprüft, andere wahrscheinlich auch ok".

Ergänzung zu `feedback_audit_pflicht_nicht_umgehen` — das Audit-Tor (`WFB-AUDIT-02`) greift nach dem Cross-Check, aber da der Audit-Auftrag nicht jeden Bericht-Satz mit Code abgleicht, fängt der **Cross-Check selbst** die Behauptungs-Drift im Regelfall ab.

**Praktischer grep-Pattern für Felder-Set-Behauptungen:**
```bash
grep -nE 'result\["(<feld1>|<feld2>)"\]' <datei>
grep -nE '"(<feld1>|<feld2>)":\s' <datei>
```
Beide Pattern (`result[...]`-Setter und Dict-Literal-Key) werden im Regelfall gecheckt — Subagent kann auf beide Arten setzen.

**File-Größen-Check als Cross-Check:**

Damit ein unbemerkter Full-File-Write auffällt, wird im Regelfall nach einem Subagent-Bau pro angefasster Datei `wc -l` geprüft, plus Vergleich mit `git show HEAD:<file> | wc -l`. Bei drastischer Abweichung (>20% kleiner als erwartet; ⚠ BAUCH, Schwelle ohne Messweg) → Drift-Alarm, Datei-Inhalt komplett lesen, dann STOP + neu briefen — NIEMALS `git checkout`/`restore` am uncommitteten Stand (`feedback_kein_git_restore_bei_fehler`).

**Hinweis für Subagent-Briefe bei Edits an bestehenden Files** (damit kein Full-File-Write den Bestand überschreibt):

1. Im Brief explizit **natives Edit-Tool** (old_string/new_string) für Modifikationen verlangen, statt Full-File-`atomic_write_text`; `atomic_write_text` ist für NEUE Dateien / echten Volltext-Rewrite gedacht.
2. Im Brief Soll-Größe vor und nach Edit vorgeben (z.B. „Datei vor Edit: <n> Zeilen. Nach Edit erwartet: ~<n+k> Zeilen").
3. Der Subagent zitiert `wc -l` vor und nach Edit im Bericht.
4. Router-Cross-Check: `wc -l` und Stichproben-Funktions-Greps (3-5 Bestand-Funktionen) — bestätigen dass nichts verschwunden ist.

**Mount-Cache-Hinweis:** Linux-Sandbox-Mount kann nach Hans's Windows-`git restore` veraltet sein. Wenn Sandbox-Sicht und Hans's Sicht divergieren, ist Hans's Sicht die Wahrheit — Sandbox-Cache durch erneuten File-Read oder Wartezeit refreshen lassen.

## Smoke gegen echten Output bei Parser-/Pattern-Wellen

Bei Sub-Wellen, die Parser oder Pattern-Matching gegen den Output eines Erzeugers bauen (z.B. ein Markdown-Parser gegen das, was der Erzeuger wirklich schreibt): damit der Smoke echte Korruption fängt, testen Sub-Smoke-Tests im Regelfall gegen den ECHTEN Output des Erzeugers statt gegen selbst-konstruierte Test-Strings.

**Muster:** Der Smoke-Input kommt im Regelfall aus dem echten Erzeuger (Erzeuger-Funktion aufrufen, Ergebnis wieder einlesen), nicht selbst gepastet; der Parser matcht den echten Output (z.B. einen echten em-dash).

**Audit-Pflicht:** Der Prüfer des Audit-Tors (`WFB-AUDIT-02`) MUSS den Sub-Smoke nachstellen mit echten Test-Daten aus Dateien, die der Erzeuger geschrieben hat, nicht nur dem Sub-Bericht vertrauen.

Dieselbe Verifikation gilt im Regelfall, erweitert von Berichts-Edits auf JEDE konkrete fremde Behauptung (Existenz von Datei/Branch/Version, Pfad, Zahl, „X ist nicht implementiert"):

- Roter Faden: bei Fremd-Verdicts in den „der hat Repo-Zugriff, der weiß es besser"-Modus fallen statt selbst die Grep-Stichprobe zu machen (Richtwert 30 Sekunden, ⚠ BAUCH, ohne Messweg) (1–2 zielgerichtete Grep/Glob/Read-Aufrufe je konkreter Behauptung).
- die Einzelprüfung je Behauptung gilt im Regelfall bei JEDEM Bericht, bevor er in ein Plan-Update oder einen Brief geht — Korrekturen am eigenen Plan im Regelfall zuerst selbst per Grep/Read nachvollziehen, dann übernehmen; im Chat explizit „verifiziert" oder „Bericht lag falsch" sagen; eine Fremd-Aussage wird nicht als Eigenaussage getarnt.
- die WIDERLEGENDE Behauptung verifizieren, nicht nur die bestätigenden (bei „X ist nicht gebaut" im Regelfall X' Konsumenten greppen — die negative Behauptung ist die gefährlichere); „Konzept schweigt" ≠ „Code fehlt" (nur Grep entscheidet „ist gebaut", nicht der Konzept-Text); vor Umbau an eng verknüpften Systemen im Regelfall zuerst den Ist-Fluss end-to-end kartieren. Die Laien-Übersetzung glättet die tragende Unterscheidung im Regelfall nicht weg („gebaut, aber Agent-Knopf fehlt" → „nicht gebaut" = Gegenteil).
- verifiziertes Code-Faktum ≠ bestätigtes Problem — „Code tut X" belegt nicht „X ist falsch/schädlich/ein Bug"; die Verhaltens-Wirkung braucht einen empirischen/Hans-Check. Code-abgeleitete Verhaltens-Aussagen als „Verdacht (test-abhängig)" markieren, nicht als „Bug". Auch die tragende Prämisse eines Verdikts (z. B. ein Alarm des Plan-Gegenchecks) vor Weitergabe gegenprüfen — zwei je-in-ihrer-Spur-richtige Berater-Befunde nicht zu einer ungegengeprüften Schlussfolgerung stapeln.

Abweichung vom Regelfall der Hinweis-Teile (alle Teile außer den zwei wörtlich beibehaltenen Sätzen „NIEMALS `git checkout`/`restore`“ und „Audit-Pflicht“) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).

**Herkunft (ungeprüfte Praxis, 2026-04-24):**
**File-Größen-Check als Pflicht-Cross-Check (Verschärfung 2026-04-25 nach client.js-Desaster):**

**Anlass:** Phase 1B Mini-Korrektur sollte 6 Multi-Chat-Wrapper am Ende von `client.js` anhängen. Subagent hat stattdessen das gesamte 1575-Zeilen-File durch eine 365-Zeilen-axios-Boilerplate ersetzt (Full-File-Write mit komplettem neuen Inhalt statt In-Place-Edit mit old_string/new_string). Mein Cross-Check hat die 6 Wrapper gegrept (waren drin) aber nicht geprüft ob Bestand-Code noch existiert. Erst Hans's Vite-Crash mit `Failed to resolve import "axios"` hat den Drift offenbart.

Verschärfung 2026-05-11 (Smoke-gegen-echten-Backend-Output bei Parser/Pattern-Welle)

**Anti-Pattern (W-Bibel-Live C1-Sub 2026-05-11):** Sub-Smoke pasted Mojibake-Test-Strings in den Node-REPL → Mojibake-Regex matcht Mojibake-Input → Test grün trotz echter Korruption der Datei. Hans-Live-Test zeigte den Bug erst bei echter Datei-Verarbeitung.

C1-Sub-Audit war grün ohne echte Backend-Reproduktion → Mojibake-Bug erst Hans-Live-Test.

**Nachzug 2026-09-09 (claude-ext-Übernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_sub_aussagen_verifizieren_vor_weitergabe`) — die größere Fallhistorie dazu (Auszug):**

- **Hans-Episode 2026-05-07 (drei Verstöße in einer Session):** „Runway/Grok Backend-Branch fehlt" (falsch — `runway.py` existiert, Runway-Branch war im Video-Dispatch vorhanden, Grok lief via fal.ai) und „Cross-Cuts blockieren den Move" (falsch — handhabbar) wurden 1:1 an Hans weitergegeben; ein Brief-Beispielwert „v2 → v3" wurde nicht geprüft (v3 existierte nicht → Bau in die Leere).

**Verschärfung 2026-05-11 (Hans nach C-51):**

**Verschärfung 2026-06-14:**

**Verschärfung 2026-06-20:**
Alter Anfang der Why-Zeile: „**Why:** 2026-04-24_d Eintrag 18 — Subagent-Bericht behauptete“
Alte Why-Zeile (vollständig): „**Why:** Ein Subagent-Bericht behauptete „DirectPipeline Z.71, 152, 202: vor jedem return result die vier Felder setzen mit final_prompt als actual_prompt" und „TextPipeline Z.1026: vier Felder im Return-Dict". Router-Stichprobe prüfte nur MultiroomPipeline. Zweite Verifikations-Runde danach zeigte: DirectPipeline und TextPipeline waren tatsächlich **unverändert** — Bericht-Drift, weder Code noch Behauptung gegen-geprüft. Folge: dritte Korrektur-Runde nötig, weil Pipelines ohne `actual_prompt` deployed worden wären.“
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01), alter Wortlaut der Produkt-Beispielwerte, im Regelteil durch Platzhalter ersetzt (Ausnahme (c)); `actual_prompt`, `production_bible` und `Ost_02` gibt es im Repo nicht (`grep -rl` über `scripts` und `tests`: 0 Treffer außerhalb Archiv-Fixtures): `result\["actual_prompt"\]` · Feldliste `(actual_prompt|full_prompt|actual_image_count|uploaded_keys)` in beiden grep-Mustern · „Datei vor Edit: 1575 Zeilen. Nach Edit erwartet: ~1611 Zeilen" · Abschnitt in alter Fassung:

## Verschärfung (Smoke-gegen-echten-Backend-Output bei Parser/Pattern-Welle)

Bei Sub-Wellen die Parser/Pattern-Matching gegen Backend-Output bauen (z.B. Frontend-Markdown-Parser gegen Backend-Output): Sub-Smoke-Tests MÜSSEN gegen ECHTEN Backend-Output testen, NICHT gegen selbst-konstruierte Test-Strings.

**Pflicht-Pattern:**
```python
# Smoke-Input MUSS aus echtem Backend kommen, NICHT selbst-gepastet
from production_bible import ensure_bible, append_to_section, read_section
ensure_bible("test_recovery_smoke")
append_to_section("test_recovery_smoke", "charaktere", {...})
content = read_section("test_recovery_smoke", "charaktere")
# content enthält jetzt echten em-dash. parseSectionEntries muss matchen.
```

**Audit-Pflicht:** Auditor MUSS Sub-Smoke nachstellen mit echten Test-Daten aus Backend-Files (z.B. `output/Ost_02/production_bible/charaktere.md`), nicht nur Sub-Bericht vertrauen.
(Beschriftungen „Konkrete Pflicht … ab jetzt", „Verschärfung gegenüber" (jetzt „Ergänzung zu") und „**Verschärfung:**" vor drei Aufzählungspunkten entfallen im Regelteil, Ausnahme (a).)
Abgelöst am 2026-12-02 (W8), Grund: der Pflicht-Prüfweg ist `WFB-AUDIT-02`, `ks-code-auditor` nur optionaler Zusatz (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`); „Auditor“ ließ offen, welcher Weg gemeint ist (wie W7-E3b in `feedback_audit_pflicht_nicht_umgehen`); alter Wortlaut: „Nach jedem Subagent-Bau, vor Auditor-Lauf:“ · „Ergänzung zu `feedback_audit_pflicht_nicht_umgehen` — Auditor-Pflicht greift nach Cross-Check, aber der **Cross-Check selbst** muss Behauptungs-Drift fangen, weil Auditor-Manifest nicht jeden Bericht-Satz mit Code abgleicht.“ · „**Audit-Pflicht:** Auditor MUSS Sub-Smoke nachstellen mit echten Test-Daten aus Dateien, die der Erzeuger geschrieben hat, nicht nur Sub-Bericht vertrauen.“
Abgelöst am 2026-12-02 (W8), Grund: „Stichprobe“ stand im Regelteil für zwei Dinge (:11 „Stichproben reichen nicht“ gegen die Einzelprüfung je Behauptung, 1–2 Greps, im Satz davor) und der Zeitwert „30-Sekunden“ hat keinen Messweg (Kern `AGENTS.md:92 @ c14ca70f2a`); alter Wortlaut: „bei Fremd-Verdicts in den „der hat Repo-Zugriff, der weiß es besser"-Modus fallen statt selbst die 30-Sekunden-Grep-Stichprobe zu machen“ · „die Stichprobe gilt bei JEDEM Bericht, bevor er in ein Plan-Update oder einen Brief geht — Korrekturen am eigenen Plan erst selbst per Grep/Read nachvollziehen, dann übernehmen; im Chat explizit „verifiziert" oder „Bericht lag falsch" sagen, nie eine Fremd-Aussage als Eigenaussage tarnen.“.
Abgelöst am 2026-12-02 (W8), Grund: Zeile :58: die Rolle „Skeptiker“ besteht nicht mehr (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); Plan-Prüfweg ist der Plan-Gegencheck (Kern, Abschnitt „Plan-Gegencheck statt Solo-Plan“); alter Wortlaut: „Auch die tragende Prämisse eines Verdikts (z. B. ein Plan-Skeptiker-Alarm) vor Weitergabe gegenprüfen — zwei je-in-ihrer-Spur-richtige Berater-Befunde nicht zu einer nie-gegengeprüften Schlussfolgerung stapeln.“
