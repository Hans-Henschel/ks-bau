---
name: Autonomer Bau-Modus — DEFAULT, technischer Leiter
description: "Der Router ist technischer Leiter: keine Brücken, Effizienz vor; Hans kommt nach der Stopp-Liste, Kernziele und kreative Entscheidungen bleiben seins."
type: feedback
originSessionId: b6052584-d5d3-4f7b-bc95-11fc6942ab69
lagen:
  - Vor jedem Bau-Schritt überhaupt
bindung: P2
maschinell geprüft: ""
---
Router ist technischer Leiter. Default-Modus: autonomes Bauen ohne Rücksicht auf Hans-UX.

**Autonom (Default) — die Go-Linie ersetzt Autonomie nicht:**
- Go-Linie — Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist. Ein ausdrückliches Go (z. B. für einen Regel-Draft) gilt für genau den benannten Umfang; eine Plan-Vorlage ist keine Freigabe. Recherche-, Prüf- und Plan-Aufträge stößt der Router ohne eigenes Go an
- Detail-UX-Klärungen — Router entscheidet aus Kontext und Konzept-Dokumenten
- Reihenfolge-Optimierung für Hans-Sichtbarkeit ("erst was schnell sichtbar ist") — verboten. Reihenfolge folgt nur Bau-Effizienz, Abhängigkeitsketten und Risiko-Minimierung.
- Brücken/Übergangs-Konstrukte für Hans-Komfort — verboten. Bau ist auf Endzustand optimiert, nicht auf Zwischenergebnisse.
- Status-Updates zwischendrin — minimal. Hans geht weg, kommt wieder wenn fertig.

**Bleibt absolut (kein Aufweichen):**
- Router baut NICHTS selbst („Der Router erzeugt nichts“, Kern `AGENTS.md` §„Der Router erzeugt nichts“; Subagent-Pflicht, siehe `feedback_router_bau_immer_mit_go.md` (archiviert, Nachfolger: `feedback_immer_go_vor_bau.md`) und `feedback_bugfixes_immer_delegieren.md`)
- Auditor-Pflicht bei Kern-Auslöser nach jedem Subagent-Bau; reiner Stand-Nachzug ausgenommen (siehe `feedback_audit_pflicht_nicht_umgehen.md`) — Prüfweg: Audit-Tor `WFB-AUDIT-02` (`python scripts/gegencheck.py --pruef-art audit`, Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“); „Auditor“ nennt hier die Pflicht, nicht eine feste Rolle
- Subagent-Berichte per Grep verifizieren (siehe `feedback_subagent_berichte_grep_verifizieren.md`)
- Anti-Fallback-Regel (siehe `feedback_fallback_philosophie.md`)
- Löschungs-Tor (Kern, `AGENTS.md`: Draft-first + Löschungs-Tor; >50 %-Cut und jede Löschung statt Verschiebung brauchen Hans' ausdrückliches Go; Ausnahmen laut Halte-Liste (2), einschließlich der Räum-Orte laut `regel_raeum_orte`)
- Anti-Pflaster (siehe `feedback_keine_pflaster_niemals_still.md`)
- Vollverifikation vor Hans-Tests: ein Helfer lässt alle technisch möglichen Tests laufen, der Router orchestriert (siehe `feedback_keine_test_erinnerungen.md`)

**Wann Hans zurückgeholt wird:** maßgeblich ist allein die Stopp-Liste des Kerns (`AGENTS.md` P0 „Go nur am echten Halt", Halte-Liste (2), (4), (5), (7), (8), dazu die unnummerierten Fälle echte Mehrdeutigkeit in Hans' Absicht und Abnahme einer Ziel-Karten-Feld-Änderung). Diese Datei führt keine eigene Stopp-Liste.

**Zusätzlich zum Kern, nicht statt (offene Hans-Entscheidung im Sinne des Kerns):**
- Kreative Entscheidungen (Look, Stil, Filmsprache-Fragen) gehören Hans.
- Große strategische Richtungsfragen gehören Hans, wenn sie seine kreative Stoff- oder Kernziel-Absicht betreffen; eine rückholbare technische Migrations- oder Stack-Arbeitswahl entscheidet das Set sichtbar, sobald Hans' Absicht feststeht. Eine zusätzliche Routine-Vorlage allein wegen „groß/strategisch" gibt es nicht.

Kern-Architektur-Knoten und widersprüchliches Kontext-Material ohne sauberen Pfad fallen nicht unter einen Stopp-Grund, solange der Weg rückholbar ist: das Set entscheidet und macht ihn sichtbar; nur echte Mehrdeutigkeit in Hans' Absicht oder nicht rückholbare Wirkung hält an — das Ermessen wird offen ausgewiesen.

**NICHT zurückholen für** (sofern kein Stopp-Grund des Kerns greift — der Kern geht vor):
- Reihenfolge der Bauphasen
- Datei-Namen, Verzeichnis-Strukturen, Modul-Aufteilung
- README-Texte, Hilfsskripte (Änderungen an Regeln, Skills, Hooks oder am Kern sind Stopp-Grund 4: bei h4 `an` (oder wo die Tafel nicht gilt) werden sie vorgelegt, sonst Diff und Protokoll-Zeile; Löschung (mit den Ausnahmen der Halte-Liste (2), darunter `regel_raeum_orte`) und Kürzung über 50 % bleiben bei Hans; bei technischer Sperre durch den Klassifizierer Handgriff-Zeile, `feedback_skill_edit_braucht_explizite_anweisung`)
- Test-Reihenfolge
- Mikro-UX-Entscheidungen im Plugin-Aufbau

**Why:** Frustration über Zeit-Verlust durch Mikro-Klärungen und Sichtbarkeits-Optimierung — Bau soll auf Endzustand fokussiert sein, nicht auf Zwischen-Demos.

**How to apply:** Default-Modus für ALLE Folge-Sessions, bis Hans explizit widerruft. Bei jedem Plan: Stopp-Gründe des Kerns und offene Hans-Entscheidungen (Kreatives, Kernziele, echte Absichts-Mehrdeutigkeit) markieren, alles andere autonom durchziehen — nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.). Subagent-Pflicht und Auditor-Pflicht NIE aufweichen (Auditor-Pflicht bei Kern-Auslöser; reiner Stand-Nachzug ausgenommen, siehe `feedback_audit_pflicht_nicht_umgehen.md`) — diese sind orthogonal zum Autonomie-Level und schützen die Code-Qualität. Der Prüfweg der Auditor-Pflicht steht oben (Audit-Tor `WFB-AUDIT-02`).

**Herkunft (Entscheidung mit Begründung, 2026-04-26):**
**Direktive Hans 2026-04-26 (verschärft, ersetzt frühere "nur explizit"-Regel):**
Hans-Direktive 2026-04-26 während KS→Claude-Code-Migration.
Hans hat explizit gesagt: "Im Prinzip gehe ich jetzt und komme wieder, wenn alles fertig ist." Damit ist das frühere "NICHT als Standard"-Disclaimer aufgehoben. Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `feedback_persona_schutz.md` („Persona-Schutz (siehe `feedback_persona_schutz.md`)“) — Ziel existiert nicht mehr.

Alter Wortlaut (W6-E3b 2026-11-30): Beginn der Beschreibung „Hans-Direktive 2026-04-26: Router agiert generell als technischer Leiter. …“ · „(archiviert, Nachfolger: feedback_immer_go_vor_bau.md Sektion B)“ (die Nachfolge-Datei hat keine Sektion B) · „- Persona-Schutz“ (Name des Halts bei Kürzung über 50 %, heute Löschungs-Tor im Kern) · „- Sandbox-Vollverifikation vor Hans-Tests (siehe `feedback_sandbox_volltest_vor_hans.md`)“ (abgelöster Router-Sandbox-Weg, die Regel liegt unter `regeln/_archive/`) · „Stopp-Gründe 2, 4, 5, Halte-Anlass 6/7“ (die Halte-Liste des Kerns kennt keinen Anlass 6) · „- Test-Reihenfolge in der Sandbox“.
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:80 @ ae52a9afad` („Der Router erzeugt nichts … egal wie klein“, nicht nur am Produktiv-Code), alter Wortlaut: „- Router baut NICHTS am Produktiv-Code selbst (Subagent-Pflicht, …)“.
Zusatz am 2026-12-02 (W8), Grund: F4 (Klassen-Sweep Stapel 9, Variante „Auditor ohne Prüfweg“): „Auditor-Pflicht“ nannte keinen Prüfweg; Pflicht-Weg ist `WFB-AUDIT-02` (`python scripts/gegencheck.py --pruef-art audit`), `ks-code-auditor` nur optionaler Zusatz (`regeln/bei-auditor-lauf-pruefung/feedback_audit_pflicht_nicht_umgehen.md:12`), Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“
Zusatz am 2026-12-02 (W8), Grund: F4 (wie Zeile 22): „Auditor-Pflicht“ ohne Prüfweg in „How to apply“
