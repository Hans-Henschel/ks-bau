---
name: Session-Start, Session-Ende, Rehydrate, benannte Lücken
description: "[P1] Die Sitzungs-Abläufe (Start, landen, wieder), das Kernel-Zeiger-Prinzip und die benannten Lücken (Adapter-Bauweg, Konsumenten-Aufruf-Pfad)."
metadata:
  type: regel
lagen:
  - Vor jedem Bau-Schritt überhaupt
  - Während ein Helfer läuft oder zurückkommt
bindung: P1
maschinell geprüft: ""
---

# Session-Start, Session-Ende, Rehydrate, benannte Lücken

## Kernel-Zeiger

In einer Ticket-Sitzung ist der erste Weg **der Graph-Start**; die Kette steht in der Regel „Bau-Weg", die Landung ist ihr letzter Knoten. Auf dem Hand-Weg (Ausweichweg) lautet die Reihenfolge **`orca_ticket.py auf` → Plan-Gegencheck → Preflight/Brief → Bau → Audit-Tor → `ticket_sitzung landen`**.

**Wo das Go in der Kette liegt, regelt allein der Kern** (`AGENTS.md`, P0 „Go nur am echten Halt"): das Set baut ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Liste offen ist. Die relative Position des Preflights zur Go-Frage legt keine Quelle fest — hier wird keine erfunden. Verbindlich bleibt: **die Prüfungen laufen vor dem Bau.**

`AGENTS.md` verweist auf diese Regeln. Der Kern trägt die **Regeln** (P0/P1), aber keine vollständige **Ablauf-Choreografie**; Plan-Gegencheck und Angelpunkt-Karten tragen dort eine Kurzfassung mit Pflicht-Zeiger hierher. `docs/tech/SCRIPTS.md` bleibt das **Skript-Lexikon** (Verträge, Risiken, Rollback pro Skript), nicht die Ablauf-Autorität; für die Reihenfolge/Zustandsfrage gelten die Zustand-IDs der Regeln.

## Benannte Lücken (Router-Prüfpflicht; Nummern 3, 4, 6 sind feste Anker, z. B. „Punkt 4")

3. **Bewusst nicht abgedeckt — Schutz-Einordnung (präzise statt pauschal):** Der Adapter-Bauweg ist NICHT schutzlos — er liegt nur an anderer Stelle als bei CLI-internen Subs. (a) **Rollback gab es im realen Bauweg nie**; es gibt keine Sperrtafel, die ein Wächter lesen könnte. (b) **Geheimnis-Dateien und -Inhalte** prüfen heute **erst im Pull-Request-Job `ks-gate`** `ks_gate.py` (Geheimnis-Dateinamen) und gitleaks (Inhalte); `secret_scan.py` läuft nur noch von Hand (`.github/workflows/ks-bau-pruefung.yml`), set-blind, unabhängig davon wer geschrieben hat. Fällt der Secret-Dateinamen-Kern aus, hält `ks_gate.py` bei mindestens einem nicht gelöschten Pfad mit Exit 1 an (kein behaupteter Fund). Einen lokalen Git-pre-commit-Haken gibt es nicht (`scripts/githooks/` enthält nur `commit-msg`, den Kern-Budget-Wächter für `AGENTS.md`; Kern-Wachstum hält an, Auswege Kürzen oder Go-Zeile, ebenso feste Obergrenze und lokale Kette; Zeilenlänge und Budget-Ausfall melden nur). Folge: Ein Adapter-Lauf, der eine Secret-Datei committet, wird erst beim Pull-Request gestoppt, nicht beim Commit. (c) **Der Router-Schutz selbst ist unberührt:** der PreToolUse-Hook sperrt vorher den Hauptordner und den Stash (`scripts/hooks/checks/`); einen Secret-Hook gibt es nicht mehr (`scripts/hooks/checks/secret.py:5-7`), die Read-Sperre für `G:/config.txt` (Datei laut Hans (2026-12-18) längst gelöscht; der Sperre-Eintrag bleibt als Schutz, falls sie wieder entsteht) wirkt nur im Read-Werkzeug. Ehrliche Restposten: kein HEAD-/Vorzustands-Check und kein Transaktions-Rollback auf dem Adapter-Weg (Rückholung über git) — Härtung bei Bedarf; wer sie braucht, rüstet sie ausdrücklich nach.
4. **Plattform-/Angelpunkt-Karten: der Konsumenten-Aufruf-Pfad wird von keinem Tor geprüft.** Baut eine Welle ein Bauteil, das **andere Sets oder Rollen später benutzen**, muss vor „✅ komplett" der **echte Konsumenten-Aufruf-Pfad real durchgespielt** werden — nicht nur die Bauer-Sicht (Einzelteile isoliert getestet). **Warum kein Tor das fängt:** der Plan-Gegencheck (`WFB-PLAN-01`) prüft die Architektur-Wahl, der Code-Gegencheck (`WFB-AUDIT-02`) prüft geschriebenen Code — **beide sehen eine fehlende Zeile nicht**, etwa einen nie gebauten, wiederholbaren Auslöser-Mechanismus. Die Prüfung bleibt Router-Disziplin nach dieser Regel (eine eigene Prüf-Rolle ist verworfen).
6. **Immer-`0`-Befehle:** `ticket_sitzung.py wieder` (`WFB-REHYDRATE`) gibt per Design **immer `0`** zurück, auch bei Lesefehlern — das ist keine Lücke, aber damit ein Lesefehler nicht unbemerkt bleibt, schließt ein Werkzeug aus `0` im Regelfall nicht auf „Inhalt ist fehlerfrei", sondern inspiziert den gedruckten Inhalt selbst.

## Sitzungs-Choreografie (Sitzungs-Nebenkette)

Dies ist NICHT die Bau-Kette, sondern die drei Abläufe, die ein Router VOR und ZWISCHEN den Bau-Schritten fährt: Sitzungs-Start, Sitzungs-Ende, Wiedereinstieg. Der Start läuft über `scripts/orca_ticket.py auf`, Landen und Wiedereinstieg laufen über `scripts/ticket_sitzung.py` (`landen`, `wieder`). Der Stand steht nur am Issue (Stand-Notiz, Kommentare, PR-Beschreibung); eine Protokoll-Datei je Tag gibt es nicht (Regeln „Ticket-Start, Auftrag, Delegator (Manager und Planer)" und „Übergabe, Stand-Notiz, Wiederaufnahme").

### Phase SESSION-START

**Startsignal:** Hans startet ein Ticket (oder legt eine geplante Aufgabe der Claude-App an, deren Lauf als von Hans gestartet zählt). `orca_ticket.py auf` startet die Sitzung im Ticket-Ordner selbst, der Router öffnet keinen Chat von Hand (Kern, Ausnahmen zu „Sessions startet nur Hans"; Regel „Ticket-Start, Auftrag, Delegator (Manager und Planer)").

| Zustand-ID | Skript | Eingaben | Exit → Folge | Post-Zustand |
|---|---|---|---|---|
| `WFB-SESSION-START` | `python scripts/orca_ticket.py auf <nr>` (bzw. `auf --titel T --eltern <nr> [--trotz <Treffer-Nummern>]` (oder mit `--eigenstaendig`) für ein neues Ticket) | genau eins von `<nr>` oder `--titel` (mit `--titel` optional `--eltern <nr>` oder `--eigenstaendig`, `--trotz` nennt gesehene Treffer; fehlende Wahl und Such-Ausfall melden nur, ohne Wahl eigenes Ticket; optional `--ziel`, `--dringlichkeit`); optional `--rolle`; läuft nur aus einer Orca-Sitzung (Manager/Planer) mit gesetzter `ORCA_AGENT_SESSION_ID` · `--projekt` gehört zu `orca_ticket.py auf` | `0` = Ordner, Zweig und Auftragsdatei stehen, der nächste Schritt ist genannt · Fehler enden laut (`ABBRUCH: …`) mit dem, was lokal steht, und dem nächsten Schritt dorthin; ein schon angelegtes Ticket bleibt · unbekannt = `FAILED_UNKNOWN` | Ordner `<Hauptordner>.worktrees/<nr>` oder neu `<Ort>/ks-bau/<nr>` (Wurzel-Vertrag, „Alter und neuer Ort“), Zweig `ticket/<nr>-<kurz>` ab `origin/main`, `Auftrag.md` (untracked), Marke `laeuft` am Ticket; `auf <nr>` an einem vorhandenen Ordner setzt mit `--rolle` die Rolle und startet eine Sitzung nur, wenn keine erreichbare mehr da ist, sonst Wiedereinstieg über `WFB-REHYDRATE` |

### Phase SESSION-END

**Startsignal:** NL „Session beenden / Abschluss / Chat wechseln / wrap up / fertig für heute", ein Halt der Halte-Liste oder die Kontext-Halte-Schwelle.

| Zustand-ID | Skript | Eingaben | Exit → Folge | Post-Zustand |
|---|---|---|---|---|
| `WFB-SESSION-END` | Ticket fertig: `ticket_sitzung.py landen <nr>` (Regel „Audit-Tor, Landung, Abschluss"), danach `ticket_sitzung.py luecke <nr>` (nur lesend) und die dort genannten `Geklärt:`-/`Erledigt:`-Zeilen in den FERTIG-Bericht (Regel „Stand-Notiz“, Zustand „fertig gemeldet“; sonst bleibt die Schließen-Gegenprobe bei S5), dann meldet die Sitzung FERTIG nach oben; der Delegator schließt und räumt mit `orca_ticket.py ende --ticket <nr>` (Legacy, archiviert seit E7.11d: `ticket_sitzung.py weg <nr>`, Auszug `_archive/scripts/ticket_sitzung_auf_weg_auszug.py`) · Ticket nicht fertig: Stand-Notiz am Issue (**kein Skript-Schritt**) | `landen`: `<nr>`, optional `--nur-pruefen`, `--tests`, `--beispiele-hans-go`, `--papier`; `ende`: `<nr>`; der archivierte `weg`: `<nr>` | `landen`: `0`/`2`/`3`/`4` wie Phase LANDUNG · `ende`: räumt nur, wenn der Zweig in `origin/main` steckt, sonst „ungelandet“, nichts verändert (Regel „Abschluss-Halt“) · unbekannt = `FAILED_UNKNOWN` | gelandet: PR gemergt, Ticket offen (immer `Refs`); **Schließen und Löschen durch den Delegator (Halt (8), Tafel `abschluss`)**; nach `ende` ist das Ticket zu, Marke `laeuft` entfernt, Ordner und Zweig weg, außer bei `semi` ohne Hans' Wort und bei `aus` mit unbekannten ignorierten Dateien (dann Ticket zu, Ordner bleibt, Liste an Hans) sowie bei Praxis-Ausfall mit belegtem Vermerk (Ticket zu, alles bleibt; vor späterem Räumen Vermerk und freie Praxis-Prüfung belegen) · nicht fertig: genau ein Kommentar `## Stand <JJJJ-MM-TT> (ticket-<nr>) — …` am Issue; die jüngste Stand-Notiz gilt |

**Router-Urteil (NICHT Skript-Schritt):** Inhalt von `Uebergabe.md` und Stand-Notiz (Form: Regel „Übergabe, Stand-Notiz, Wiederaufnahme"), geprüfte Lehren als eigene Datei in `regeln/`. `landen` prüft nur die Form der Übergabe (Pflicht-Abschnitte), nicht deren Inhalt; ein maschinell erfundener Inhalt wäre Falsch-Grün.

**Zwei Abgrenzungen:**
1. „**Kein Skript-Schritt**" heißt nicht „Router-Eigenarbeit" — ein Subagent ist weder das eine noch das andere. Übergabe und Hans-Lehren sind genau die **Absichts-Sätze**, die nach der Kern-Regel beim Router bleiben.
2. **„Übergabe" hier ≠ „Sessions zusammenfassen" in der Antwort-Disziplin** (Regel „Welle-Bilanz und Stopp-Zusammenfassung“: *„Nie Sessions zusammenfassen"*; Kern, Antwort-Disziplin: „kein Nacherzählen der eigenen Arbeitsschritte“). Dort geht es um **Chat-Ausgabe an Hans** — den Verlauf nacherzählen ist verboten. Hier geht es um den **Abschluss-Eintrag der Sitzung** am Issue bzw. im PR.

### Phase REHYDRATE

**Startsignal:** NL „rehydrate / frisch starten / weiter / ich war weg" bzw. direkt nach `/compact`; fehlt die Zeile „Wieder:" im Kontext, zuerst dieser Befehl (Kern, Abschnitt „Ticket-Sitzung", „Wiedereinstieg").

| Zustand-ID | Skript | Eingaben | Exit → Folge | Post-Zustand |
|---|---|---|---|---|
| `WFB-REHYDRATE` | `ticket_sitzung.py wieder` (im Ticket-Ordner) | optional `--kurz` (eine gh-Abfrage, für Auslöser) | **Immer `0`** — nur lesend; auch ein Lesefehler endet als Zeile „Wieder: nicht lesbar (…)", nie als Exit ≠ 0. Der Router inspiziert den Inhalt, nicht den Exit | stdout: Rolle, jüngste Stand-Notiz, Kommentare seit der Notiz, Ordner-Stand (erste Marke `Wieder:`); im Regelfall vor jedem weiteren Schritt zusätzlich `python scripts/graph_starter.py status` (läuft noch ein Graph-Lauf?) und HEAD frisch prüfen, damit kein zweiter Schreiber startet und kein veralteter Stand gilt |

**Router-Urteil (NICHT Skript-Schritt):** **die Auswahl**, welche Abschnitte des Plans dieses Vorhaben jetzt braucht, bleibt Modell-Denken — der Befehl liefert nur den Stand als **Landkarte, nicht die Route**.

**Abgrenzung:** „kein Skript-Schritt" heißt auch hier nicht „Router-Eigenarbeit". Der Schnitt läuft **innerhalb** dieser Station:
- **Die Auswahl** — welche Abschnitte dieses Vorhaben braucht — ist das Urteil und **bleibt beim Router**.
- **Das Lesen selbst geht raus.** Lesen ist Recherche; die Kern-Regel delegiert es ausnahmslos. „Darf raus" wäre zu schwach — es **muss**.
- **Der Drift-Bericht geht ebenfalls raus.** Er vergleicht zwei Zustände und erzeugt damit Befund und Beleg — das ist Spuren-Arbeit. Beim Router bleibt allein das Urteil **über** die Drift: was sie bedeutet und was daraus folgt. Zuordnung: `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`.

Abweichung vom Regelfall von Punkt 6 und vom Prüfzusatz zu Graph-Lauf und HEAD in der Zeile `WFB-REHYDRATE` mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); Punkt 4, Abgrenzung 2 der Phase SESSION-END und die Abgrenzung der Phase REHYDRATE bleiben wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-11-15):**
Zusatz am 2026-12-28 (#5826, W13-D4), Grund: Titel-Prüfung meldet statt Halt, Praxis-Ausfall schließt nur mit belegtem Vermerk und ohne Räumen; alter Wortlaut: „mit `--titel` zwingend `--eltern <nr>` oder `--eigenstaendig`, bei Treffern `--trotz`“ · „`4` = Entscheidung fehlt bei `--titel` (`--eltern`/`--eigenstaendig` oder `--trotz` fehlt), nichts angelegt“.
Datum aus dem Dateinamen; erste Aufnahme unter diesem Namen `afcc2b36e0` (2026-11-15). Aus der Spalte „Exit → Folge“ der Zeile `WFB-SESSION-END` hierher verschoben (W7-E1 2026-12-01, Ausnahme (d)): „der archivierte `weg`: räumte Ordner und Zweig **nur**, wenn der Zweig in `origin/main` steckt, sonst Abbruch ohne Räumen" (die Skript-Spalte mit dem Paar `ticket_sitzung.py weg` bleibt stehen, `scripts/hygiene_checks.py:1387` zählt Paare aus dieser Spalte). Alter Wortlaut (W6-E3b 2026-11-30): „**Belegfall:** `W-NEU-1b` wurde als „komplett" markiert, aber nie geprüft, wie ein Agent den isolierten Bau-Nutzer **ohne Hans-Passworteingabe** tatsächlich startet.“ (Punkt 4, Plattform-/Angelpunkt-Karten) · „die früheren `--oeffnen`/`--worktrees-dir` sind mit dem Legacy-`auf` archiviert (`_archive/scripts/ticket_sitzung_auf_weg_auszug.py`)“ (Zeile `WFB-SESSION-START`, Spalte Eingaben) · „(der archivierte Legacy-`ticket_sitzung.py auf` holte nur die fehlende Auftragsdatei nach, startete nicht)“ (Zeile `WFB-SESSION-START`, Spalte Post-Zustand; `ticket_sitzung.py` kennt kein Unterkommando `auf`).
Abgelöst am 2026-12-02 (W8), Grund: F3: Verweis auf Archiviertes im Regelteil (`_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-Adapter-Achse.md` §B12) als Quelle für die Nachrüstung; der Satz sagt die Nachrüstung ohne den Archiv-Zeiger, der Zeiger steht hier im Herkunfts-Block; alter Wortlaut: „Ehrliche Restposten: kein HEAD-/Vorzustands-Check und kein Transaktions-Rollback auf dem Adapter-Weg (Rückholung über git) — Härtung bei Bedarf; wer sie braucht, rüstet sie ausdrücklich nach (`_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-Adapter-Achse.md` §B12).“
Abgelöst am 2026-12-02 (W8), Grund: F2: der Kern trägt den Satz „Nie Sessions zusammenfassen“ nicht (`grep -n "Sessions zusammenfassen" AGENTS.md` = keine Zeile); er steht in der Regel „Welle-Bilanz und Stopp-Zusammenfassung“ (`regeln/bei-stopp-zusammenfassung-welle-bilanz-an-hans/regel_welle_bilanz_stopp_inhalt_2026-11-15_ticket-1978.md:39`), der Kern sagt in der Antwort-Disziplin „kein Nacherzählen der eigenen Arbeitsschritte“; alter Wortlaut: „**„Übergabe" hier ≠ „Sessions zusammenfassen" in der Antwort-Disziplin** (Kern: *„Nie Sessions zusammenfassen"*). Dort geht es um **Chat-Ausgabe an Hans** — den Verlauf nacherzählen ist verboten.“
