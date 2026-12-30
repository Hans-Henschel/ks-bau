---
name: Ideen-Gliederung, Lebenszyklus eines Plans, Referenz-Ernte
description: "[P2] Keine zweite Ideen-Gliederung neben der Ticket-Tabelle; Doc-Form-Durchsetzung, Lebens-Zyklus der Plan-Papiere, Referenz-Ernte (Dauerwissen, Verweise)"
metadata:
  type: regel
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

# Ideen-Gliederung, Lebenszyklus, Referenz-Ernte

## Ideen-Gliederung — nicht führen

(Inhalt seit 2026-12-01 unter `_archive/vorhaben/RENOVATION_PLAN.md`) Im `RENOVATION_PLAN` (`docs/vorhaben/`) gibt es keine zweite Ideen-Gliederung neben der Ticket-Tabelle; Doppelpflege führt zu auseinanderlaufenden Sichten. Die Ticket-Sicht (Issues; Ideen als Unter-Tickets von #2618 mit Marke `idee`, `regeln/uebergabe-zwischen-ticket-sitzungen/regel_ideen_tickets_sammelstelle_2026-11-19_ticket-2620.md`) ist die **EINE** Sicht und zeigt **nur aktiv · offen · geparkt**. Erledigtes steht im geschlossenen Ticket und, bei Papieren, im `_archive/` (Lebens-Zyklus unten), nicht in einer zweiten Tabelle — auch keine ✅-Historie innerhalb einer Zelle; für `RENOVATION_PLAN` und `docs/vorhaben/RENOVATION_ARCHIV.md` entfällt diese Archivpflege (nur Altquelle). Die Status-Spalte nennt **nur, was offen ist**; Doc-Links (Konzept/Bauplan/Memo) gehören in die Zeile. **Themen ohne eigene Initiative** werden in ein Park-Artefakt gelegt (eigenes Ticket oder benannte Welle einer Initiative; Kern, „Fund-Triage und Parken“) mit Grund, Nutzen, Risiko-wenn-nicht, Trigger und **Review-Datum**; `RENOVATION_PLAN` bekommt dafür keine Zeile, es bleibt nur Altquelle zum Lesen. Keine zweite Übersichts-Sicht (kanonisch `geparkt`).

## Durchsetzung der Doc-Form

Der Bau-Graph bricht beim Plan-Schreiben vor der Kontra-Prüfung ab, wenn ein Bauplan Hans-Übersicht oder Vision-Anker nicht trägt (`doc_form_pflicht_defekte`, `scripts/gate_vorflug.py`); er ist der erste Weg, nicht Pflicht — wer auf dem Ticket-Weg von Hand arbeitet, hat kein Tor, das den Start blockt. `papier_check --gate` Check D meldet fehlende Hans-Übersicht oder Vision-Anker an geänderten Bauplänen sowie Ziel-Karte und Kopf-Feld `**Ticket:**` an neuen Bauplänen. In ks-bau meldet der weiche Haken Funde und Ausfälle sichtbar ohne Halt; `landen` ruft die Papier-Prüfung nicht mehr. Beim Anfassen meldet `docwacht_tor()` alle Formfunde und gibt `weiter` zurück (R2, R3, R4, R5b, R5c, R6, R7, R9; `HALT_FREIGABE` bleibt als Auswahl unverändert); R8 (Abweichung Hauptplan/Wellen-Bauplan), R13 und die Hinweise halten ebenfalls nie. Die Geltung steht am Ticket.

**Hans-Übersicht-Konvertierung** in einem `BAUPLAN_*.md` (= Einfügen der Sektion + initiale Tabellen-Befüllung) ist ein Doku-Edit ohne Welle-Charakter und braucht KEINE eigene Sperre — eigenes Commit reicht (Subject-Konvention `Hans-Übersicht-Konvertierung für <initiative>`). Die Ausnahme gilt EXKLUSIV für diese eine Edit-Art, NICHT für andere Bauplan-Inhalts-Änderungen.

Der Bauplan lebt mit der Welle — Landen → Status-Update → wandert ins Archiv. Das Konzept wird beim Bauen nicht angefasst.

## Lebens-Zyklus

```
Ticket auf (Initiative)        →  Hauptplan mit `**Stand:**` und `**Ticket:** #<n>`
Welle mit Design-Bedarf        →  Wellen-Bauplan mit `**Ticket:** #<welle>` und `**Hauptplan:**`
Welle landet                   →  Tabellenzeile ✅ im Landen-PR der Welle, Stand-Kopf neu; der Status des Tickets steht am Issue
letzter PR eines Tickets       →  Dauerwissen retten, dann die eigenen Papiere nach `_archive/` (im selben PR); ein Plan mit offenen Etappen bleibt liegen
```

**Konzept-Archivierung:** Initiative-Konzepte wandern beim Initiative-Ende mit Bauplan + Memo ins `_archive/`. Sonst wächst das aktive Konzepte-Verzeichnis mit abgeschlossenen Initiativen zu. Vor dem Ablösen oder Archivieren eines Konzepts mit offener Zusage läuft `kontra.py treue --native <N> --plan-doc <Konzept> --plan-doc <Hauptplan>`; offene Zusagen, die der Hauptplan nicht trägt, werden dort aufgenommen oder vom Set sichtbar verworfen/geparkt (Scope-Markierung unter „⚠ SCOPE-ÄNDERUNG“; greift Hans ein, gilt sein Wort); berührt eine Zusage ein Kernziel oder Ziel-Karten-Feld, entscheidet Hans. Verschieben ins Archiv erst danach (Verschieben, nie Löschen).

**Dauerwissen getrennt archivieren:** Dauerwissen wird beim Initiative-Ende in ein `REFERENZ_*.md` **herausgelöst**; ein vorhandenes Konzept geht danach normal ins Archiv. So bleibt Nachschlagewissen zugänglich, ohne die abgeschlossene Initiative aktiv zu halten (Ablauf: unten).

## Die Referenz-Ernte

**Dauerwissen retten.** Der PR der abschließenden Landung (PR-Kopf immer `Refs #<n>`; Ticket ohne Marke `wartet-auf-hans` (außer nur `grund:aktivierung`) und ohne offene Unter-Tickets, kein `--papier`) trägt auch dessen Papiere-Umzug. Eigene Papiere eines Tickets sind die aktiven Papiere, deren Kopf-Feld `**Ticket:**` das landende Ticket nennt und deren übrige Tickets schon geschlossen sind. Führt die Hans-Übersicht eines solchen Papiers noch offene Etappen (📋/🔜/🔶), bleibt es liegen. Papiere, die nur andere, bereits geschlossene Tickets nennen, bleiben als Altbestand liegen. Die Sitzung
1. löst Dauerwissen (Verträge, Landkarten, Betriebswissen, das nach dem Ticket noch gilt) in ein `REFERENZ_*.md` heraus,
2. biegt alle Verweise auf die Papiere auf ihren neuen Ort um, in jedem Papier, und
3. verschiebt die Papiere mit `git mv` nach `_archive/vorhaben/`; gelöscht wird nichts.

`landen` erledigt den Umzug und das Umbiegen selbst über `papier_umzug.py archivieren --mit-archiv-verweisen`, einschließlich der Archiv-Verweise und der eigenen relativen Verweise der umgezogenen Papiere. Es zieht nur aktive Papiere um, deren Ticket-Feld das landende Ticket nennt und deren übrige Tickets schon geschlossen sind; Altbestand bleibt liegen. Kein Umzug, solange die Hans-Übersicht offene Etappen (📋/🔜/🔶) führt; Probelauf und Landen nennen sie, und die Dauerwissen-Pflicht greift für ein solches Papier erst beim späteren Umzug. Kommt nach der letzten fertigen Etappe keine Abschluss-Landung mehr, meldet der Nachziehende das dem Delegator, und der gibt den Umzug einer Ticket-Sitzung: offene Etappen prüfen, Dauerwissen retten, `python scripts/papier_umzug.py archivieren --liste <datei> --mit-archiv-verweisen` (zuerst mit `--trocken`), `python scripts/papier_umzug.py tote-links --mit-archiv` lesen, committen, landen. Bei eigenen Papieren verlangt es vor dem Umzug den nicht leeren Übergabe-Abschnitt `## Dauerwissen`: Pfad eines vorhandenen `REFERENZ_*.md` oder `keins`. Ein fehlender Abschnitt, ein fehlendes Referenz-Papier oder ein nach dem Umzug nicht auflösender Verweis hält die Landung an; Datei und Zeile werden bei Verweis-Befunden genannt. Nach dem Umzug-Commit läuft dieselbe Pflicht-Testauswahl erneut. `landen --nur-pruefen` zeigt die Umzugs-Liste und den Dauerwissen-Stand, ohne etwas zu ändern; bei nicht abschließender Landung (und mit `--papier`) und im Fremd-Repo-Weg entfällt der Umzug; er hängt an der abschließenden Landung, nicht am PR-Kopf. Schritt 1 bleibt Aufgabe der Sitzung: Was nach dem Ticket noch gilt und herausgelöst werden muss, ist ein Urteil, keine Inhaltsprüfung des Programms. F6 meldet weiterhin liegengebliebene Papiere geschlossener Tickets.

Umbiegen heißt: Der Verweis zeigt danach auf dasselbe Papier an seinem neuen Ort. Wer dabei mehr ändert, macht eine andere Aufgabe mit (`AGENTS.md`, „P0 — niemals verletzen“).

**Herkunft (ungeprüfte Praxis, 2026-11-15):** Datum aus dem Dateinamen; erste Aufnahme unter diesem Namen `afcc2b36e0` (2026-11-15). Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01): „Der Fahrplan (Sets A–F) liegt seit #1289 im Archiv und wird nicht mehr geführt." (Ausnahme (d)) · Sperr-Etikett „eingefroren, keine neuen Zeilen" in der Klammer hinter `RENOVATION_PLAN` und „eingefroren" in der Klammer „(eingefroren, nur Altquelle)" (Ausnahme (a); die Handlung steht weiter im Satz „bekommt dafür keine Zeile, es bleibt nur Altquelle zum Lesen"). Umbau 2026-11-30: Vorher-Wortlaut des überholten Wegs (W6-E2 Nachbesserung nach Audit R1, 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, `feedback_bugs_in_baupline.md:15`, `scripts/hygiene_checks.py:135` („nicht mehr gelesen“) und `:618` („kein Fahrplan mehr“); die Vorlage steht unter `docs/vorhaben/referenz/REFERENZ_Doc-Vorlagen.md` 5a nur noch als Altbeschreibung): „Das Übersichts-Doc, der Fahrplan (Sets A–F; Vorlage `REFERENZ_Doc-Vorlagen.md` 5a), führt **EINE** Tabelle, die **nur aktiv · offen · geparkt** zeigt. Erledigtes wandert vollständig ins Archiv des Fahrplans — auch ✅-Historie innerhalb einer Zelle; für `RENOVATION_PLAN` und `docs/vorhaben/RENOVATION_ARCHIV.md` entfällt diese Archivpflege (eingefroren, nur Altquelle).“
Alter Wortlaut (W6-E3b 2026-11-30): „eingefroren seit 2026-11-01, keine neuen Zeilen“ · „(`ruht` ist die abgekündigte Altform, kanonisch `geparkt`)“; die Belegzeile zu `scripts/hygiene_checks.py` lautete „`:135` „kein Fahrplan mehr““ (das Zitat steht in `:618`, Zeile 135 sagt „nicht mehr gelesen“).
Abgelöst am 2026-12-30 (#6065, W13-C2), Grund: Hans' Ja zu a, Formfunde und Ausfälle melden in ks-bau sichtbar; alter Wortlaut: „Beim Landen hält `ticket_sitzung.py landen` an, wenn ein geänderter Bauplan in `docs/vorhaben/` Hans-Übersicht oder Vision-Anker nicht trägt oder, falls es ihn auf `main` noch nicht gibt, die Ziel-Karte oder das Kopf-Feld `**Ticket:**` fehlt (`papier_check --gate` Check D). Beim Anfassen hält die Docwacht an einem Plan mit Form-Befund (R2, R3, R4, R5b, R5c, R6, R7, R9; `HALT_FREIGABE` bleibt unverändert); R8 (Abweichung Hauptplan/Wellen-Bauplan), R13 und die Hinweise halten nie.“
