---
name: Subagent-Brief NIEMALS volltext in Hauptchat
description: Nach ks-brief-build im Hauptchat beim **Bau-Start** die Start-Meldung des Kerns (Plan-Kurzfassung, Scope, Entscheidungen mit Wirkung), sonst höchstens eine Zeile je Anstoß; am Stopp ein Ja/Nein-Vorschlag, bei Entscheidung Folge-Optionen mit der Empfehlung auf Platz 1, sonst kein Options-Block; bei Bau gilt die Go-Linie des Kerns. Brief-Volltext geht direkt an scripts/cli_adapter.py bzw. scripts/build.py (der eingebaute Helfer ist erlaubt, sein Modell wird immer ausdrücklich gesetzt), nicht zu Hans.
type: feedback
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

Nach `ks-brief-build`-Skill-Lauf wird der vollständige Brief-Text **NICHT im Hauptchat ausgegeben**. Beim **Bau-Start** bleibt die Start-Meldung des Kerns (selbsttragende Kurzfassung des Plans, **keine Frage, kein Warten**); für die übrigen Anstöße (z. B. Recherche-/Prüf-Dispatch, Folge-Schritte) gilt „höchstens eine Zeile je Anstoß". Der Ja/Nein-Vorschlag bzw. die Folge-Optionen (Empfehlung auf Platz 1) gibt es nur am Stopp (Kern „Antwort-Disziplin"); ob vor dem Dispatch eines Bau-Auftrags gefragt wird: Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.

**Why:**
Brief ist **Material für den Subagent**, nicht für Hans. Hans muss den Brief nicht lesen; er wird zum Bau-Start durch die Start-Meldung informiert und entscheidet nur an einem echten Halt der Halte-Liste (Kern `AGENTS.md:14`, z. B. Regel-Draft bei `h4` = `an`), nicht vor jedem Dispatch.

Die Regeln `feedback_plan_kompaktheit.md` + `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_zwei_ebenen_immer_im_hauptchat.md` regeln Pläne und Status; Subagent-Briefe deckt diese Regel ab.

**How to apply:**

Nach `ks-brief-build`-Skill-Lauf direkt:

1. Brief-Text als String vorbereiten (intern, nicht im Hauptchat ausgeben)
2. Im Hauptchat beim **Bau-Start** die Start-Meldung des Kerns (selbsttragende Kurzfassung des Plans, keine Frage, kein Warten); für die übrigen Anstöße (Recherche-/Prüf-Dispatch) höchstens **eine Zeile** je Anstoß (was jetzt läuft: Subagent-Domain, Welle-ID, Umfang; Kern „Antwort-Disziplin"). Ja/Nein-Vorschlag bzw. Folge-Optionen (Empfehlung auf Platz 1) nur am Stopp; Recherche-/Prüf-Aufträge brauchen kein eigenes Go.
3. Dispatch nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.): Brief direkt an `scripts/cli_adapter.py` bzw. `scripts/build.py` (im Hintergrund); der eingebaute Helfer des Werkzeugs ist ebenso erlaubt, sein Modell wird dabei immer ausdrücklich gesetzt.
4. Hans bekommt das Subagent-Resultat zurück, nicht den Brief

**Mess-Stab:** Wenn Hans nach Brief-Bau-Skill mehr als ~10 Zeilen (⚠ BAUCH, kein Messweg) lesen muss, bevor er **bei einem Regel-Draft (h4 `an`)** Go geben kann — Memory verletzt. Beim Bau-Start greift der Mess-Stab auf die Bau-Start-Meldung/Kurzfassung.

**Alle Techniker-Inhalte raus aus dem Chat.**

Auch eine „Brief-Übersicht für dich"-Sektion mit Achsen-Antworten, Reissleinen, Verboten, Render-Reihenfolgen ist **Techniker-Stoff** und gehört NICHT in den Chat.

**Konkret aus dem Chat raus:**
- Subagent-Brief-Volltext
- Brief-Übersichts-Sektionen mit Achsen-Antworten / Reissleinen / Verboten / Render-Reihenfolgen
- Codex-Output-Volltext (Adversarial Code-Pfad-Inventar)
- Plan-Gegencheck-Output-Volltext
- Audit-Bericht-Volltext (🟢 = 1 Zeile; Befunde nur bei 🟡/🔴)
- Diagnose-Volltexte mit Datei:Zeile-Tabellen, Render-Vertrag-Vergleiche, Helper-Signaturen
- Pre-Welle-Cross-Grep-Tabellen
- Pyflakes-Output, Pytest-Logs, Runtime-Smoke-Strings
- Bilanz-Tabellen mit Token-Splits außer auf direkte Hans-Frage

**Was im Chat bleibt:**
- Stand-Update in 2-5 Zeilen (auf „Update“; dazwischen höchstens eine Zeile je Anstoß, Kern „Stopp-Zusammenfassung“, `AGENTS.md:117`)
- Kreative/architekturelle Entscheidungen die Hans als Kreativer treffen muss
- Knappe Vor-Bau-Pläne in Laien-Sprache
- Am Stopp ein Ja/Nein-Vorschlag für den nächsten Schritt, bei Entscheidung 2-4 nummerierte Optionen mit der Empfehlung auf Platz 1 (Kern „Antwort-Disziplin"); bei Bau gilt die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.)
- Sub-Notification-Resultat: 🟢/🟡/🔴 + 1-2 Zeilen Substanz; eine Frage nur am Stopp
- Hans-Direktiven, Memory-Saves, kreative Klärungen

**Wo Techniker-Stoff hingehört:**
- Subagent-Briefs → direkt an `scripts/cli_adapter.py` bzw. `scripts/build.py`; eingebauter Helfer erlaubt, sein Modell immer ausdrücklich gesetzt
- Codex-/Gegencheck-Outputs → Plain-Text-Dateien unter `_runtime/` (der Wegwerf-Ort, `scripts/gegencheck.py:81`)
- Audit-Berichte → ggf. eine Datei unter `_runtime/`
- Bilanzen → Ticket-Stand am Issue
- Render-Reihenfolgen / Helper-Signaturen / Verifikations-Greps → Konzept-Doc oder Brief

**Mess-Stab Techniker-Stoff:** >20 Zeilen (⚠ BAUCH, kein Messweg) Techniker-Stoff (Tabellen, Code, Schritt-Anleitungen, Datei-Pfad-Listen, Render-Reihenfolgen) in einem Chat-Turn = Memory verletzt.

**Verhältnis zu anderen Memories:**
- `feedback_plan_kompaktheit.md` regelt Pläne im Hauptchat (Pläne dürfen umfangreicher sein, sind für Hans gemacht)
- `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_zwei_ebenen_immer_im_hauptchat.md` regelt Zwei-Ebenen-Sprache (gilt auch für die Highlights)
- `feedback_brief_build_pflicht.md` regelt **dass** Brief gebaut wird, nicht **dass er Hans gezeigt wird**
- `feedback_router_stil_kompakt.md` regelt Tonus, diese Memory regelt **welche Inhalte überhaupt rein dürfen**

**Herkunft (Entscheidung mit Begründung, 2026-05-07):**
Hans-Rüge 2026-05-07 nach W-A-Brief: „absolutes no go, mich hier so voll zu ballern. Man du hast doch dafür deine memos. Das nervt." Brief war ~250 Zeilen Volltext im Hauptchat.
Verschärfung 2026-05-14 — Scope breiter: alle Techniker-Inhalte raus aus Chat. Hans-Rüge: „Bitte hier keinen Briefs die für Subagetns sind in den Chat. Context hier schmal halten. Du bist der Techniker, ich der Kreative. Du sollst mich nur grob beim technischen auf dem Laufenden halten."
Verhältnis zu anderen Memories, Mess-Stab 2026-05-14: `feedback_memory_konsolidierung_watchdog.md` ist der Grund warum diese Memory erweitert wurde statt eine zweite anzulegen (Hans-Rüge 2026-05-14)
Alter Wortlaut der Abgrenzungs-Zeile: „Existierende Memories `feedback_plan_kompaktheit.md` + `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_zwei_ebenen_immer_im_hauptchat.md` regeln Pläne und Status, aber Subagent-Briefs waren nicht explizit abgedeckt. Lücke geschlossen.“
Alter Wortlaut des Listenpunkts: „Subagent-Brief-Volltext (Ur-Direktive 2026-05-07)“
Abgelöst am 2026-12-01, Grund: `scripts/gegencheck.py:81` (`wurzeln`: „der EINE Wegwerf-Ort: `_runtime/`“; eine Datei `audit_*.txt` im Repo-Wurzelordner gibt es nicht), alter Wortlaut: „Codex-/Skeptiker-Outputs → Plain-Text-Files im Repo-Root“ · „Audit-Berichte → ggf. `audit_*.txt`“.
Aus Beschreibung und Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (a), Beschriftungen): Beschreibung „(Stellung + Plan-Kurzfassung)“ (der Kern nennt „Plan-Kurzfassung, Scope und Entscheidungen mit Wirkung“, `AGENTS.md:32`) · Überschrift „**Scope breiter: alle Techniker-Inhalte raus aus Chat.**“. Zahlen „~10 Zeilen“, „>20 Zeilen“ tragen jetzt ⚠ BAUCH (kein Messweg).
Abgelöst am 2026-12-02 (W8), Grund: Kern `AGENTS.md:14` („Go nur am echten Halt“: gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt offen ist) und diese Datei oben (Absatz 1, Schritt 3: Dispatch nach der Go-Linie); der Satz trug den abgelösten Go-vor-Dispatch; alter Wortlaut: „Hans muss den Brief nicht lesen — er muss entscheiden ob der Dispatch losgeht.“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :37: Rolle „Skeptiker“ abgeschafft (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); alter Wortlaut: „- Plan-Skeptiker-Output-Volltext“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :54: Rolle „Skeptiker“ abgeschafft (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); alter Wortlaut: „- Codex-/Skeptiker-Outputs → Plain-Text-Dateien unter `_runtime/` (der Wegwerf-Ort, `scripts/gegencheck.py:81`)“
