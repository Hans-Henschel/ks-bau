---
name: Pannenhilfe — wer drauf stößt, repariert die Ursache, nicht den Test
description: "[P1] Kleiner fremder Fehler, der eigene Arbeit oder Landen blockiert, wird an der Ursache repariert — nach Besitzer-Check, als `rein`, Vermerk am Fremdticket."
type: regel
lagen:
  - Bei Scope-Verletzungen / >1 Subagent-Verstoß
bindung: P1
maschinell geprüft: ""
---
# Pannenhilfe — wer drauf stößt, repariert die Ursache, nicht den Test

Wer bei der eigenen Arbeit auf einen blockierenden kleinen Fehler stößt, repariert die Ursache, nicht den Test (Bedingungen unten). Eigene Fehler fängt der Vortest am PR ohnehin. Zweck: ein roter Test wandert nicht in die Quarantäne, er wird repariert. „Repariert“ heißt: Das Set stößt den Fix an, ein Helfer baut ihn (Kern: Der Router erzeugt nichts, `AGENTS.md` §„Der Router erzeugt nichts“).

## Wann Pannenhilfe gilt (alle fünf zugleich)

1. **Blockiert die eigene Arbeit oder das Landen** — ein roter Test, ein kleiner Fehler oder eine Systembremse, auf die das Set bei der eigenen Arbeit stößt. Nur Gefundenes, das die Arbeit nicht blockiert, bleibt Fund-Triage (Kern).
2. **Die Ursache ist klar und der Fix klein** — Größengrenze unten.
3. **Es wird nur heil gemacht, nichts Neues:** keine neue Fähigkeit, kein Umbau, kein „könnte man noch verbessern“; Ziel und Umfang der fremden Arbeit bleiben unverändert.
4. **Besitzer-Check bestanden** (unten).
5. **Ursache statt Test:** Ein Test wird nicht an kaputten Code angepasst, nicht abgeschwächt, nicht gelöscht, nicht in die Quarantäne geschoben. Das ist keine Pannenhilfe. Ist der Test selbst die Ursache (falsche Erwartung, belegt), wird er als Ursache korrigiert; der Beleg (Quelle der richtigen Erwartung, Verweisform) steht im PR-Text und in der Zeile am fremden Ticket.

## Besitzer-Check (vorher)

Arbeitet ein offenes Ticket mit laufender Sitzung an genau dieser Datei, geht ein Kommentar an deren Ticket (Übergabe: `regeln/uebergabe-zwischen-ticket-sitzungen/feedback_uebergabe_nachricht_2026-11-10_ticket-1095.md`) statt eines eigenen Fixes (Kern: nie zwei Helfer an derselben Datei). Feststellen mit vorhandenen Befehlen: `git worktree list` (laufende Ticket-Zweige), `git diff --name-only origin/main...<zweig>` je Ticket-Zweig und `gh pr list --state open --json number,headRefName,files`; Treffer auf die Datei = Besitzer vorhanden. Der Check ist eine Näherung: `git worktree list` zeigt auch ruhende Worktrees, `gh pr list` nur offene PRs, ungepushte Arbeit bleibt unsichtbar; im Zweifel geht der Kommentar an deren Ticket statt eines Fixes. `ticket_sitzung.py lage <nr>` zeigt Ticket-Stand, aber keine Dateien.

## Größengrenze

**Im Regelfall höchstens 2 Dateien und 40 geänderte Zeilen insgesamt** (hinzugefügt + entfernt; Testdateien und Papier zählen mit, ein Test-Fix ist kein Nullfall), damit die Pannenhilfe ein kleiner Ursachen-Fix bleibt (`AGENTS.md` §„Keine unrelated Refactors. Keine erfundenen To-Dos“). Quelle: Messung 2026-11-28 an 730 Fix-Commits mit Code- oder Testdatei auf `origin/main` (Stand `5b6e2a69d`, Subjekt enthält „fix“, ohne Merges; Befehl, Rohausgabe und Zählskript: `docs/vorhaben/bau-system/1729-SYS-PANNENHILFE-01/messung_fix_commits*`): Median 3 Dateien / 172 Zeilen, unteres Viertel (p25) 2 Dateien / 49 Zeilen; 40 Zeilen und 2 Dateien sind eine Setzung knapp unter dem unteren Viertel, nicht aus der Messung abgeleitet — **⚠ BAUCH** im genauen Wert. Konsequenz: Rund 4 von 5 solcher Fix-Commits (78 % liegen über 40 Zeilen: 570 von 730) wären zu groß für Pannenhilfe; darüber meldet das Set den Fund im Regelfall als Befund (`scripts/befunde.py`) oder als Zeile am fremden Ticket und arbeitet an allem weiter, was nicht daran hängt. Blockiert er die eigene Arbeit oder das Landen, gilt Fund-Triage A (Blocker): Befund, Zeile am fremden Ticket, Blocker in der Stopp-Zusammenfassung. Ein fremder roter Test ist kein Werkzeug-Ausfall; ob ein Halt entsteht, folgt allein der Halte-Liste (Konflikt mit fremder Arbeit nur, wenn die Lösung Ziel oder Umfang einer fremden Arbeit ändert). Review der Grenze nach zehn Pannenhilfe-Fällen (⚠ BAUCH, Setzung ohne Messweg): zu eng zeigt sich an gemeldeten Blockern, zu weit an einem Fall, in dem Ziel oder Umfang einer fremden Arbeit sich änderte (dann sofort enger); Anhebung nur bis zum unteren Viertel (49 Zeilen).

## Sichtbar machen

- Der Fix liegt im eigenen PR.
- Scope-Markierung nach `regel_scope_aenderung_markieren_abtreten` §2: Wert bleibt `rein`, der Grund beginnt mit „Pannenhilfe“ — `- rein: Pannenhilfe · <was, Datei> · <Grund> · fremdes Ticket #<n>`. Die drei Werte bleiben drei.
- Das fremde Ticket bekommt eine Zeile (Kommentar: was, wo, warum, PR).
- In der Start-Meldung vor dem Fix, sobald die Panne bekannt ist (Meldung, kein Warten).

## Mechanik

Meldet `landen` „ks-vortest rot“, zeigt die Meldung den Hinweis „fremder Test, klein? Pannenhilfe“ (`scripts/welle_merge.py`, Konstante `VORTEST_ROT_HINWEIS`). Der Hinweis ist ein Text, kein Tor.

## Abgrenzung

- **Befristete Quarantäne-Zeilen:** Der eingetragene Zuständige (`scripts/testgate_ausnahmen.txt`, Test-Zeile) repariert die Ursache in der Frist; wer vorher drauf stößt und davon blockiert ist, repariert nach dieser Regel. Ein selbst falscher Test ist die Ausnahme in Punkt 5 oben. Blockiert ein fremder roter Test die Merge-Warteschlange, trägt die Sitzung die Zeile mit `python scripts/quarantaene_eintrag.py eintragen` ein (Regel `regel_schwere_tests_quarantaene` (e)); der Befehl prüft selbst „nicht berührt“ und „auf `main` grün“ und verweigert sonst mit Grund. Verweigert er, gilt der Handweg: die Zeile von Hand nur unter denselben Bedingungen (Test unberührt, auf `main` grün) setzen, sichtbar am Ticket.
- **Kern „Keine unrelated Refactors“:** Pannenhilfe ist eine benannte Ausnahme für das Heilen einer Panne, die die eigene Arbeit blockiert; Refactors, Verbesserungen und „nebenbei“ bleiben ausgeschlossen (`feedback_scope_disziplin_kein_overengineering` „Anti-nebenbei-mitbauen“).
- **Scope-Wert `mitgenommen`:** Pannenhilfe ist kein vierter Scope-Wert (die drei Werte bleiben drei); sie ist enger, an Blockade und Größe gebunden, und braucht ihn nicht.
- **Zuständigkeit für fremde rote Tests:** Die Frage „wer repariert?“ beantwortet diese Regel: der Finder; gemeldet wird am fremden Ticket („Sichtbar machen“, Zeile am fremden Ticket). Eine eigene Rolle, ein Verursacher-Finder und automatisches Neu-Einreihen gibt es nicht.

Abweichung vom Regelfall der Größengrenze mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); Punkt 5 („Ursache statt Test“) und die Abgrenzung zu „Keine unrelated Refactors“ bleiben wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-11-27):** Alter Wortlaut der Abgrenzung zu #2304 W6 vor dem Stand-Nachzug: „#2304 W6 „Zuständiger für fremde rote Tests“ (offen, nicht gebaut)“. Alter Wortlaut des Rest-Satzes (Stand-Nachzug 2026-11-28): „ergänzt, nicht ersetzt. Die Frage „wer repariert?“ beantwortet diese Regel; Verursacher-Finder, Pflicht-Meldung ans Verursacher-Ticket und automatisches Neu-Einreihen bleiben W6.“
**Ersetzt den Wert `mitgenommen`** (W-SELBSTLAUF-7, verworfen 2026-11-16): Pannenhilfe ist enger, an Blockade und Größe gebunden und braucht keinen vierten Wert.
Alter Wortlaut des Einleitungs-Satzes (W6-E3b 2026-11-30): „Ersetzt den Satz „der Verursacher repariert ihn“ (`regel_schwere_tests_quarantaene` §(e), `scripts/testgate_ausnahmen.txt`). Eigene Fehler fängt der Vortest am PR ohnehin; der Satz wurde als „nicht mein Scope“ gelesen und ließ kleine fremde Fehler liegen. Zweck bleibt: ein roter Test wandert nicht in die Quarantäne, er wird repariert.“
Alter Wortlaut der Abgrenzung zu #2304 W6 (W6-E3b 2026-11-30): „**#2304 W6 „Zuständiger für fremde rote Tests“ (verworfen 2026-11-28):** Diese Regel ersetzt W6: Die Frage „wer repariert?“ beantwortet sie; die Rolle und die Pflicht-Meldung ans Verursacher-Ticket ersetzt sie, Verursacher-Finder und automatisches Neu-Einreihen sind verworfen (Beleg: `docs/vorhaben/bau-system/2304-merge-rund/BAUPLAN_SYS-MERGE-RUND-01_W1-Befund-Akten-Schutz.md`, Zeile „Zuständiger für fremde rote Tests (W6“). Verhältnis und Vorschlag: Plan `docs/vorhaben/bau-system/1729-SYS-PANNENHILFE-01/BAUPLAN_SYS-PANNENHILFE-01.md`, Abschnitt „Verhältnis zu #2304 W6“.“
Alter Wortlaut der Abgrenzung (Stand W6-E3b, vor Audit R1): „Die Frage „wer repariert?“ beantwortet diese Regel: der Finder. Eine eigene Rolle, eine Pflicht-Meldung ans Verursacher-Ticket, ein Verursacher-Finder und automatisches Neu-Einreihen gibt es nicht.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Beschriftung „#2304 W6 „Zuständiger für fremde rote Tests“:“ (Plan-Kennung, Ausnahme (a)) · „Die frühere Pflicht-Meldung ans Verursacher-Ticket ist ersetzt durch die Pannenhilfe-Meldung am fremden Ticket („Sichtbar machen“, Zeile am fremden Ticket);“ (abgelöster Zustand mit belegtem Ende, Ausnahme (d)).
Zusatz am 2026-12-02 (W8), Grund: Zuständigkeit: „Wer drauf stößt, repariert“ nannte den Ausführenden nicht; Kern `AGENTS.md` §„Der Router erzeugt nichts“ „Der Router erzeugt nichts … planen · recherchieren · prüfen · bauen gehen ausnahmslos an einen Subagent — egal wie klein“ (`sed -n 80p AGENTS.md`)
