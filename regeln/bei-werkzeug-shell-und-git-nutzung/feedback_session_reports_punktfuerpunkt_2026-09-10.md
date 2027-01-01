---
name: session-reports punktfür-punkt-abarbeit
description: "Session-Reports (`ticket_sitzung`-Ausgaben) sind Befund-Listen: jede Zeile beheben (mit Beleg) oder laut benennen; nie komprimieren, danach der Kontroll-Lauf."
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P1
maschinell geprüft: ""
---

# Session-Reports — Punkt-für-Punkt-Arbeit

**Priorität:** P1 — zwingend an jedem Session-Report-Lauf (`ticket_sitzung`-Ausgaben der Ticket-Sitzung).

**Wann greift die Regel:** Jedes Mal, wenn ein Session-Report fährt (`python scripts/orca_ticket.py auf <nr>`, `python scripts/ticket_sitzung.py wieder|landen <nr>`) — am Session-Start wie am Session-Ende.

**Die Regel (vier Griffe):**
1. **Report = Befund-Liste, kein Prosatext.** Jede Sektion/Zeile wird **abgearbeitet**: behoben (Commit/Beleg) oder **laut benannt** mit Grund, warum sie bleibt. Antwort-Kürze gilt für die *Erzählung*, nie für die *Befund-Abdeckung* — der Kern („Inhalt nur mit Wirkung auf Ziel, Umfang oder Ergebnis“, Abschnitt Stopp-Zusammenfassung, `AGENTS.md` §„Stopp-Zusammenfassung“) meint Leerfelder, nie Funde.
2. **Neu gegenüber dem Vorlauf = sofort untersuchen.** Eine Ampel, die von 🟢 auf 🟡/🔴 kippt oder ein Zähler, der sich erhöht (z. B. A 0→1), ist der wichtigste einzelne Punkt im Report — er bedeutet „etwas Neues ist kaputt", im belegten Vorfall (Herkunft) durch die eigene Session.
3. **Kontroll-Lauf Pflicht:** Nach dem Aufräumen den Report **erneut und ungefiltert** fahren; Gesamt-Ampel + verbleibende Punkte wörtlich berichten. Die Kontrolle nach tatsächlichem Aufräumen bleibt. Grund: Ein komprimierter Report lässt neue Befunde unbemerkt; erst der ungefilterte Lauf zeigt, ob der Stand wirklich sauber ist.
4. **Skript-Aufträge an den Agenten (z. B. Session-Titel setzen) werden laut ausgeführt oder laut abgelehnt** (mit Grund, z. B. „Werkzeug in diesem Harness nicht vorhanden") — nie still übersprungen. Grund: Ein still übersprungener Auftrag fällt erst auf, wenn jemand nachfragt.

**Tech-Anker:** `scripts/orca_ticket.py auf` (Start), `scripts/ticket_sitzung.py wieder|landen` und das Session-Briefing (die Ampel trägt die Nachricht, der Exit-Code schützt nicht)

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
**Der Vorfall (2026-09-09/10):** Der Router fuhr den damaligen Sitzungs-Exit (heute entfallen), komprimierte den 12-Sektionen-Report auf drei Zeilen und ließ dabei still unter den Tisch: einen **neuen toten Link** (A=1 — neu gegenüber allen Vorgänger-Läufen, verursacht durch den Karten-Platzhalter des eigenen neuen Plan-Docs), den **Session-Titel-Auftrag** des Skripts, die **Handoff-Beleg-🟡-Notiz** und die präzise Liste der committet-unveröffentlichten Dateien. Hans musste nachfragen („hast du das was übersprungen?"), dann nachbohren („warum hast du das gemacht?"). Mehrere frühere Wellen hatten genau diese Sorgfalt bereits erzwungen — die Lehre lag also schon als Disziplin vor und wurde trotzdem gebrochen.

· Vorfall-Beleg (historisch, Sitzungs-Exit): PROT 2026-09-09 (Exit 2026-09-10 00:20, A=1 `BAUPLAN_SYS-BAUSYSTEM-01_S41-Auslieferung.md:41` → behoben `814a4c3e2`).

Alte Überschrift (W6-E3b 2026-11-30): „# Session-Reports — Punkt-für-Punkt-Arbeit (2026-09-10)“. Abgelöster Start-Weg aus der Zeile „Tech-Anker“: „(der frühere Start `scripts/ticket_sitzung.py auf` ist seit E7.11d archiviert)“.
Abgelöst am 2026-12-01 (W7-E3 Audit R1), Grund: Der Regelteil trug einen konkreten Vorfall; Geschichte steht nur im Herkunftsteil (Vorfall oben); alter Wortlaut der Gründe: „Grund: Ein auf drei Zeilen komprimierter Report ließ einen neuen toten Link still unter den Tisch fallen (Vorfall unten).“ und „Grund: Ein still übersprungener Skript-Auftrag (der Session-Titel im Vorfall unten) fiel erst auf Hans' Nachfrage auf.“
Abgelöst am 2026-12-02 (W8), Grund: F2/F3: das Zitat „inhaltslose Punkte entfallen“ (Antwort-Disziplin) steht im Kern nicht mehr (`grep -n "inhaltslos" AGENTS.md`: 0 Treffer); die Kern-Zeile ist `AGENTS.md:118 @ 24d112b3f1` („Inhalt nur mit Wirkung auf Ziel, Umfang oder Ergebnis“, Abschnitt Stopp-Zusammenfassung); alter Wortlaut: „Antwort-Kürze gilt für die *Erzählung*, nie für die *Befund-Abdeckung* — „inhaltslose Punkte entfallen" (Antwort-Disziplin) meint Leerfelder, nie Funde.“
Abgelöst am 2026-12-02 (W8), Grund: F7: „meist durch die eigene Session“ ist eine Häufigkeit, die nur ein Vorfall trägt (Herkunft: der tote Link kam vom eigenen neuen Plan-Doc); eine Häufigkeit ist nicht gemessen; alter Wortlaut: „Eine Ampel, die von 🟢 auf 🟡/🔴 kippt oder ein Zähler, der sich erhöht (z. B. A 0→1), ist der wichtigste einzelne Punkt im Report — er bedeutet „etwas Neues ist kaputt", meist durch die eigene Session.“
Abgelöst am 2027-01-01 (#4975), Grund: die kurze Fassung der Disziplin-Erinnerung hat keinen Punkt 12 mehr; alter Wortlaut: „(`ticket_sitzung`-Ausgaben der Ticket-Sitzung; Titel 12 im Disziplin-Hook).“
