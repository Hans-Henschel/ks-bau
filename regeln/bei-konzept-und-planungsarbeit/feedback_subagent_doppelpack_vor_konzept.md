---
name: Subagent-Doppelpack vor Konzept-Bau
description: "Vor jedem Konzept-Bau (Klasse 3-4) zwei parallele Subagents: A externe API-Doku aus Erste-Hand-Quelle, B Bestand-Code-Read; kein Konzept ohne diesen Check."
type: feedback
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P1
maschinell geprüft: ""
---

Bei jedem Konzept-Bau (Klasse 3-4 nach BAUKLASSEN) und bei jeder größeren Aufgabe sind vor der Konzept-Phase zwei parallele Subagents Pflicht.

- **A — externe-API-Doku-Recherche** von Erste-Hand-Quelle (siehe `feedback_recherche_first_bei_api_specs`)
- **B — Bestand-Code-Read** (Was macht unser Code tatsächlich? Welche Felder werden gesetzt? Wo klafft die Lücke zur Erwartung?)

Beide Berichte gehen an den Router. Router liefert dann erst die knackige Analyse an Hans (als Meldung ohne Warten, kein Halt der Halte-Liste, Kern `AGENTS.md` §„Go nur am echten Halt“), dann erst Konzept-Skizze; danach gilt die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.).

**Why:** Konzepte, die auf Halbwissen über externe API-Felder oder auf eigenen Code-Annahmen gebaut werden, tragen Fehler in den Bau. Zwei unabhängige Subagent-Berichte (Doku und Code) decken diese eigenen Fehler auf, bevor der Router rät: Er muss das Programm sicher verstanden haben, nicht raten.

**How to apply:**
- **Klasse 0-2:** Doppelpack nur wenn externe API berührt wird
- **Klasse 3-4:** Doppelpack ist Pflicht, auch ohne externe API (Bestand-Code-Read deckt eigene Halluzinationen auf)
- **Konzept-Phase:** Doppelpack nach den zwei Klassen-Zeilen oben (Klasse 3-4 Pflicht, Klasse 0-2 nur bei externer API), weil ein Konzept eine Realitäts-Verankerung braucht; Klasse 0-2 ohne externe API: kein Doppelpack (`regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:22-47` nennt für Klasse 0-2 keine Konzept-Phase und keine Doppelpack-Pflicht)
- **Subagent-Briefing:** A bekommt Erste-Hand-URL + Mirror-Verbot; B bekommt konkrete Code-Pfade + Frage-Liste „was schickt der Code an die API?"
- **Router-Aufgabe:** Beide Berichte gegeneinander cross-checken vor Konzept-Skizze. Bei Widerspruch zwischen A und B: dritter Subagent; eine Hans-Rückfrage nur bei echter Mehrdeutigkeit in Hans' Absicht (Kern `AGENTS.md` §„Weitere P0-Regeln“).

Wer den Doppelpack überspringt, baut blind.

Subagent A muss strikt Erste-Hand-Quelle nutzen + bei Bot-Block stop melden, sonst trägt der Doppelpack das Mirror-Problem nur weiter.

**Konzeptphasen immer mit Denk-Subs:**
- In **Konzeptphasen** (Brainstorm/Design, vor jedem Bau) IMMER mehrere read-only Denk-Subs in verschiedene Richtungen losschicken — **kritische Prüfung UND Ideenfindung** — bevor der Router eine Empfehlung/Synthese vorlegt. Regel, nicht optional. Pro Konzept-/Design-Phase ein Mix aus **Kritikern** (Ballast/Pflege/Failure-Modes) + **Ideenfindern** (Vorbilder, neue Winkel), jeder mit eigener Brille, read-only (nur Denken, kein Bau); danach verdichten — Sub-Output ist Befundmaterial, Router entscheidet. Hans steuert die Richtungen mit, bevor sie fliegen, wenn er will.
- **Why:** Mehrere unabhängige Blickwinkel triangulieren den Schmerz und decken Risiken + Vorbilder auf, die ein einzelner Denkpfad verpasst.
- Einordnung: diese Ergänzung ist die **divergente Konzept-Seite** des hier geregelten Realitäts-Doppelpacks (A Doku + B Code, konvergent) — sie ersetzt ihn nicht.

**Herkunft (Entscheidung mit Begründung, 2026-04-30):**
**Konkret-Vorfall 2026-04-30_c (Multishot-Diagnose):** Doppelpack ausgeführt. Subagent A lieferte Mirror-Halluzination (`guidances` aus Atlas-Cloud), Subagent B lieferte korrekten Code-Read. Cross-Check Router fand die Diskrepanz nicht — Hans korrigierte mit echter Kling-Direkt-Doku.
**Nachzug 2026-09-09 (claude-ext-Übernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_konzeptphase_immer_subs`) — Konzeptphasen immer mit Denk-Subs:**
Alter Wortlaut der Why-Zeile: „Mehrfach-Vorfälle 2026-04-30_b/c wo Konzepte auf Halbwissen über externe API-Felder oder eigene Code-Annahmen gebaut wurden. Hans-Direktive 2026-04-30_c: „Bei größeren Aufgaben, mindestens mit Konzepten, musst du es mit Subagents gegenchecken, um deine eigenen Fehler aufzudecken." Hans-Direktive 2026-04-30_b Archiv-Lehre 11j (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`): „Du musst hier im Programm fest vom Verständnis sein und nicht halluzinieren und rumraten."“
Alter Wortlaut des Satzanfangs unter „Konzeptphasen immer mit Denk-Subs“: „Hans-Direktive 2026-06-26: In **Konzeptphasen** (Brainstorm/Design, vor jedem Bau) IMMER“
Aus der Why-Zeile „Konzeptphasen immer mit Denk-Subs“ hierher verschoben (W6-E3b 2026-11-30): (Beleg: eine 5-Sub-Runde zur Feature-Landkarte konvergierte hart auf denselben Kern und grub einen Hans-IDEE-Anker wieder aus, den der Router solo übersehen hätte).
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (c)): „Er muss im Programm fest vom Verständnis sein, nicht halluzinieren.“ (Hans-Wortlaut steht oben in „Alter Wortlaut der Why-Zeile“) · Beschriftung „Lehre:“ (a).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:73 @ 71321c3d7c` (Rückfrage nur bei echter Mehrdeutigkeit in Hans' Absicht), alter Wortlaut: „Bei Widerspruch zwischen A und B: dritter Subagent oder Hans-Rückfrage.“
Abgelöst am 2026-12-01, Grund: kein Träger belegbar (`.opencode/agent/ks-code-auditor.md` kennt keinen Prüfpunkt „Doppelpack“, `git grep -i doppelpack -- .opencode .claude agents scripts AGENTS.md` 0 Treffer), alter Wortlaut: „Disziplinbruch wird im Auditor-Bericht als 🟡 markiert.“
Abgelöst am 2026-12-02 (W8), Grund: Widerspruch zur Zeile „Klasse 0-2: Doppelpack nur wenn externe API berührt wird“ (schon vor W8 vorhanden; Klassen-Quelle `regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:22-47`, `sed -n 22,47p … | grep -ci konzept` = 0), alter Wortlaut: „**Konzept-Phase generell:** Doppelpack Pflicht, weil jedes Konzept eine Realitäts-Verankerung braucht“.
