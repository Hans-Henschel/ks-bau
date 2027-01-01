---
name: Hans-Welle-Bilanz Pflicht-Format am Welle-Ende
description: "Der Hans-Bilanz-Block in Laien-Sprache entsteht erst am Stopp am Welle-Ende (Form: regel_welle_bilanz_stopp_inhalt) und ist die Stopp-Zusammenfassung."
type: feedback
lagen:
  - Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans
bindung: P1
maschinell geprüft: ""
---

# Hans-Welle-Bilanz Pflicht-Format am Welle-Ende

Die Bilanz ist die Stopp-Zusammenfassung am Welle-Ende (Kern „Antwort-Disziplin“).

## Was

**Pflicht-Felder, immer gleich, immer in Laien-Sprache.** Form (Blockkopf `**Hans-Welle-Bilanz:**`), die vier Feldnamen und die feste fünfte Zeile „Modelle je Rolle“ stehen allein im Pflicht-Template `regeln/bei-stopp-zusammenfassung-welle-bilanz-an-hans/regel_welle_bilanz_stopp_inhalt_2026-11-15_ticket-1978.md`, Abschnitt „Hans-Welle-Bilanz — Pflicht-Template“; diese Datei führt keine eigene Form, nur die Schreibhinweise je Feld.

Am Welle-Ende ist dieser Block die **Stopp-Zusammenfassung am Welle-Ende**, kein zusätzlicher Block (Kern „Antwort-Disziplin"). Den Tatsachen-Teil („Was wurde gebaut" / „Warum") liefert, wer die Welle fuhr; der Router schreibt die zwei Absichts-Sätze („Was ändert sich für Dich" / „Was jetzt bei Dir liegt") und legt den Block vor. Der Block entsteht am Stopp (Kern „Stopp-Zusammenfassung“, `AGENTS.md` §„Ein Stopp“ und `AGENTS.md` §„Stopp-Zusammenfassung“: alles steht, der Router wartet); dazwischen höchstens eine Zeile je Anstoß.

```
Schreibhinweise je Feld (Blockkopf und Feldliste: Pflicht-Template)

**Was wurde gebaut**
3-5 Sätze in Laien-Sprache. Welche Mechanik/Datei/Verhalten ist jetzt anders. KEINE
Variablennamen, KEINE Code-Pfade, KEINE Funktionsnamen, KEINE Zeilennummern. KEIN
Tech-Vokabular ohne sofortige 1-Satz-Übersetzung.

**Warum**
1-2 Sätze. Welcher Schmerz wurde geheilt, welche Hans-Direktive umgesetzt, welche
Lücke geschlossen. Konkrete Wurzel statt generisches "Verbesserung".

**Was ändert sich für Dich**
1-2 Sätze. Nächstes Mal wenn Hans XYZ tut, läuft es so statt so. Konkrete
Anwender-Wirkung. Wenn nichts ändert (Plan-Doc-Welle, Diagnose-Welle): ehrlich
"nichts mechanisch" sagen + was als Folge ansteht.

**Was jetzt bei Dir liegt**
1-2 Sätze. Was Hans als Nächstes tun/entscheiden muss oder was offen bleibt und
warum. Konkrete Hans-Aufgabe/-Entscheidung. Wenn nichts bei Hans liegt: ehrlich
"nichts — Welle ist geschlossen" sagen.
```

## Warum

**Hans hantiert mit mehreren Chats parallel und braucht Gedankenstützen**, wenn er beim Wiedereinsteigen in einen alten Chat oder beim Lesen des Issue-Stands sehen will was die Welle gebaut hat.

## Mess-Stab

**Vor jedem Hans-Welle-Bilanz-Block: Selbst-Check 3 Fragen.**

1. **Laien-Lesbarkeit:** Würde Hans ohne Code-Kenntnis nach Lesen der 4 Felder verstehen was passiert ist?
2. **Multi-Chat-Tauglichkeit:** Würde Hans nach 3 Tagen Pause beim Wiedereinsteigen in den Ticket-Stand durch den Block sofort wissen wo er stand?
3. **Anti-Tech:** Steht im Was-wurde-gebaut-Feld kein einziger Variablen-/Funktions-/Pfad-Begriff ohne sofortige Übersetzung?

Bei „nein" auf eine Frage → Block noch nicht klar, neu formulieren bevor an Hans senden.

## Anti-Pattern (was NICHT rein darf)

**Was-wurde-gebaut-Feld:**
- Variablennamen, Funktionsnamen, Klassen-Namen (zum Beispiel `_pr_text`)
- File-Pfade mit Zeilennummern (zum Beispiel `ticket_sitzung.py:1254`)
- Commit-Hashes, Branch-Namen, PR-Nummern
- Bytes-Zahlen, Tokens-Zahlen, Lines-of-Code-Zahlen
- Englische Tech-Wörter ohne deutsche Übersetzung („merged", „pushed", „released")

**Warum-Feld:**
- Generisches „Verbesserung", „Aufräumen", „Konsistenz" ohne konkrete Wurzel
- Welle-übergreifende Architektur-Erklärungen
- Aufzählung mehrerer Wurzeln (sollte eine konkrete sein)

**Was-ändert-sich-Feld:**
- Innen-Tech-Erklärung („Der Eintrag steht jetzt im JSON")
- Welle-übergreifende Folge-Initiative-Hinweise (gehören nicht in dieses Feld; in einer Ticket-Sitzung nennen die Folge-Optionen am Stopp-Ende keine anderen Tickets und keinen Weiterweg mit anderen Tickets, `AGENTS.md` §„Stopp-Zusammenfassung“)
- „Nichts" ohne Begründung warum nichts (bei reiner Plan-Doc-Welle: ehrlich „nichts mechanisch, diese Welle war Diagnose")

**Was-jetzt-bei-Dir-liegt-Feld:**
- Innen-Tech-To-Dos (Router-Diagnostik, gehört nicht in die Bilanz)
- Vage „irgendwann mal" ohne konkreten nächsten Hans-Schritt
- „Nichts" ohne Prüfung, ob wirklich keine Hans-Entscheidung offen ist

## Klasse-0-Klausel (Mini-Heilungen + 1-Zeilen-Edits)

Bei Klasse-0-Welle (Trivial-Edit, Mini-Heilung, Tippfehler-Fix) **darf** das Was-ändert-sich-Feld lauten:

> „Nichts wesentliches für Hans-Workflow — Mini-Heilung an interner Mechanik."

Plus 1 Satz was die Heilung tat. Was-wurde-gebaut bleibt in Laien-Sprache, aber kann kürzer sein (1-2 Sätze statt 3-5). Warum bleibt Pflicht-konkret.

**Anti-Pattern:** Bei Klasse 1+ ist „nichts wesentliches" nicht erlaubt — wenn die Welle mehr als Trivial ist, hat sie eine Hans-relevante Wirkung.

## Verankerung

**Welle-Ende-Status:** Bei Welle-Ende-Status im Hauptchat legt der Router den Hans-Welle-Bilanz-Block VOR die knappe Buchhaltungs-Meldung — Tatsachen-Teil von dem, der die Welle fuhr, zwei Absichts-Sätze vom Router. Die Buchhaltung bleibt darunter für Router-Diagnostik. Die Disziplin gilt unabhängig von einem Skill-Aufruf.

## Bezug zu anderen Memories

- `feedback_zwei_ebenen_immer_im_hauptchat.md` — Laien-Sprache-Wurzel für ALLE Hauptchat-Outputs. Dieses Memo wendet das auf das Welle-Ende an.
- `feedback_disziplin_pflege.md` — Punkt 1 (Bericht-Stil konkret + Tech-Brücke). Hans-Welle-Bilanz ist die Welle-Ende-Anwendung von Punkt 1.
- `feedback_router_autonomie_routine_tech.md` — Folge-Schritt-Optionen kommen nach Hans-Welle-Bilanz, NICHT statt.

## Wartung

Bei Änderung dieses Memos:
1. Hook-Skript `~/.claude/disziplin_hook_ks.sh` (Repo-Kopie `docs/vorhaben/_hook_backup/disziplin_hook_ks.sh`): Trägt es noch die lange Fassung mit Welle-Bilanz-Zeile, prüfen, ob sie zur geänderten Fassung dieses Memos passt; die kurze Fassung mit sechs Punkten trägt keine, dann entfällt der Schritt
2. Gedächtnis-Index `regeln/MEMORY.md` aktualisieren — das Projekt-Gedächtnis liegt allein im Projekt (`regeln/`), es gibt keinen Cache-Zwilling und keinen zweiten Schreibkanal
3. Bei Mess-Stab-Erweiterung: feedback_disziplin_pflege.md Punkt 1 ggf. verschärfen

**Herkunft (Entscheidung mit Begründung, 2026-05-28):** **Welle-Wurzel:** W-Disz-Hart-Bilanz (2026-05-28).
Hans-Direktive (wörtlich 2026-05-28 abends):
> „Am Ende eines Baus muss mir immer genau erklärt werden, was gebaut wurde. Ich hantiere mit 6 Chats parallel. Ich brauche gedankenstützen."
Pre-W-Disz-Hart-Bilanz-Lage (heute vor dieser Welle):
- Abschluss-Output an Hans = pure Buchhaltung (Welle abgeschlossen, Branch gemerged, Token-Bilanz)
- Ablage-Eintrag = Tech-Archiv mit Variablen, Pfaden, Code-Zeilen ("regie_specialist._build_specialist_system_prompt:601 bekommt keyword-only ...")
- Beides legitim für seine Funktion — aber Hans bekommt nichts dazwischen
Hans-Diagnose 2026-05-28 abends nach W-Disz-Hart-Diag: „Diagnose passt" → Pflicht-Format als Welle 2 abgesegnet.

Vorher-Wortlaut zu Form und Feldzahl (W6-E1b 2026-11-30; das Pflicht-Template `regeln/bei-stopp-zusammenfassung-welle-bilanz-an-hans/regel_welle_bilanz_stopp_inhalt_2026-11-15_ticket-1978.md` hat den Blockkopf `**Hans-Welle-Bilanz:**` und fünf Zeilen inklusive „Modelle je Rolle“): Beschreibung „… MUSS ein 4-Felder-Hans-Welle-Bilanz-Block in Laien-Sprache an Hans gehen …“ · „**Vier Pflicht-Felder, immer gleich, immer in Laien-Sprache.**“ · Blockkopf im Codeblock „## Hans-Welle-Bilanz <welle-id>“.

Vorher-Wortlaut Wartung Schritt 1 (W6-E3b 2026-11-30; der Hook-Kern trägt die Welle-Bilanz-Zeile inzwischen, ein Park-Artefakt für die Folge-Welle ist nicht belegt): „1. Hook-Skript `~/.claude/disziplin_hook_ks.sh` Disziplin-Kern ggf. ergänzen falls Welle-Bilanz dort hartcodiert werden soll (W-Disz-Hart-Mech-Folge-Welle, Cleanup-Stapel-Kandidat)“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): description-Ende „Hans hantiert mit 6 Chats parallel und braucht Gedankenstützen“ (Hans-Wortlaut steht oben im Block; die Wirkung „Gedankenstützen“ bleibt im Abschnitt „Warum“) · Rollenwort „Drehbuchautor“ (der Kern kennt Hans als Bauherrn, `AGENTS.md` §„Projekt“; jetzt „Hans“, Ausnahme (a)) · Beispiele `_build_specialist_system_prompt` und `regie_state.py:36-48` (gibt es im Repo nicht, jetzt `_pr_text` und `ticket_sitzung.py:1193`, Ausnahme (c)) · „verschärft auf Welle-Ende-spezifisch“ (Ausnahme (a)).
Zusatz am 2026-12-02 (W8), Grund: F1: die Pflicht „am Ende jeder Welle“ nennt nicht die Bedingung des Kerns: Zusammengefasst wird nur am Stopp (`AGENTS.md` §„Ein Stopp“ und `AGENTS.md` §„Stopp-Zusammenfassung“)
Abgelöst am 2026-12-02 (W8), Grund: F4: der Kern (`AGENTS.md:120 @ 94aa922d12`, Abschnitt Stopp-Zusammenfassung) lässt in einer Ticket-Sitzung keine Folge-Optionen mit anderen Tickets zu, die Klammer wies Folge-Initiative-Hinweise dorthin; alter Wortlaut: „- Welle-übergreifende Folge-Initiative-Hinweise (gehört in Folge-Schritt-Optionen)“
Abgelöst am 2027-01-01 (#4975), Grund: die kurze Fassung der Disziplin-Erinnerung trägt keine Welle-Bilanz-Zeile, Schritt 1 gilt nur noch für die lange; alter Wortlaut: „1. Hook-Skript `~/.claude/disziplin_hook_ks.sh` (Repo-Kopie: Pfad wie oben, Wartung Schritt 1): sein Disziplin-Kern trägt die Welle-Bilanz-Zeile bereits (Repo-Kopie `:59`); prüfen, ob sie zur geänderten Fassung dieses Memos passt“
