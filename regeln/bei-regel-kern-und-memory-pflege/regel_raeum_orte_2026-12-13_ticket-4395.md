---
name: Räum-Orte — geschlossene Liste und Löschfreigabe
description: "[P0] Nur die Räum-Liste erlaubt Räumen ohne Einzel-Ja: O1 unter fünf Bedingungen, C1 (C:-Temp) und C2 (D:/Temp) nach 7 Tagen mit Sitzungsschutz, M1 alte Projekt-Messdaten auch bei offenen Tickets, D:-Reste nur zählen."
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P0
maschinell geprüft: ""
---

# Räum-Orte

Nur `scripts/raeum_orte.json` ist die Quelle der Räum-Orte für die Ausnahme in `AGENTS.md`, Halte-Liste (2), auch vom Löschungs-Tor und von (8). `ende` und `wegwerf` lesen die Liste; ohne sie räumt kein Programm auf dieser Grundlage.

fehlt die Liste oder ist sie unlesbar, räumt kein Programm etwas ohne Einzel-Ja. Unberührt bleibt der Bestand bei Tafel `abschluss=aus` (Hans' Entscheidung 9, Ticket #2678): dort gilt die Tafel-Stellung als stehendes Wort, nicht diese Liste.

Jeder Eintrag trägt die Stellung `zaehlen` (nur zählen und als Löschvorschlag melden) oder `raeumen` (ohne Einzel-Ja nur unter den Bedingungen des Eintrags) und das Feld `go`; bei `raeumen` enthält `go` den Fundort von Hans' ausdrücklicher Freigabe. Form-Mängel werden laut gemeldet und verhindern jedes Räumen (fail-closed). Was nicht in der Liste steht, bleibt Löschvorschlag an Hans (Halt 2).

## O1 — Ordner geschlossener Tickets

Unter `D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/<nr>` darf ein Ordner nur geräumt werden, wenn alle fünf Bedingungen gelten:

1. Das Ticket ist `CLOSED`, frisch je Ticket gelesen.
2. `git status --porcelain` ist leer; keine ungesicherte Arbeit.
3. Der Zweig ist nach `fetch` Vorfahr von `origin/main`.
4. Nur bekannte ignorierte Dateien im Steuer-Ordner und in jedem Werkstück; eine unbekannte ignorierte Datei lässt den Ordner stehen (fail-closed), mit Dateiliste als Löschvorschlag.
5. Keine arbeitende Sitzung im Ordner, vor jeder Wirkung geprüft.

Orca-Repo-Wurzeln werden nicht geräumt; der Sonderfall `1831` bleibt Einzel-Entscheid. Der Wächter räumt keine Ordner mit Fremd-Projekt-Werkstück; er nutzt dieselbe `pruefen()`/`beenden()`-Kette wie `ende`, im Sammel-Modus. O1 trägt `raeumen` mit Hans' Go zum Kern-Draft; scharfes Räumen setzt die gebaute Mechanik und zwei übereinstimmende Trockenläufe gegen die unabhängige Zählung voraus. Ein offenes Ticket wird nie auf dieser Grundlage geschlossen oder geräumt; Ausnahme M1 räumt nur alte Messdaten, schließt kein Ticket. Halt (8) bleibt dafür unverändert.

## C:-Temp und D:-Temp (C1, C2) — genau die 7-Tage-Regel mit Sitzungsschutz

C1 (`C:/Users/hansh/AppData/Local/Temp`, C:-Altbestand) und C2 (`D:\Temp`, Ziel der Benutzer-Variable TEMP, gemessen, keine Junction) stehen unter derselben 7-Tage-Regel mit Sitzungsschutz und derselben geprüften Mechanik `scripts/temp_aufraeumen.ps1`; C2 ruft sie mit `-TempRoot D:\Temp` auf.

Hans' stehendes Go (#3516, Kommentar 7653422103) deckt für C1 nur die vier Temp-Orte aus #3516: `Temp\claude\<hash>\<sitzung-uuid>` je Sitzung, `Temp\opencode` je Datei, Temp-Rest je Eintrag und `pytest-of-<Benutzer>` je Unterordner. Alter: 7 Tage an der jüngsten Datei; Sitzungsschutz: Verlauf ≤ 7 Tage oder Prozess mit UUID. Bei `opencode` müssen letzte Änderung und letzter Zugriff über 7 Tage zurückliegen. Reparse-/Physisch-Prüfung vor jeder Löschung und die Nie-Liste der geprüften Mechanik bleiben erhalten.

Für C2 gilt Hans' Freigabe vom 2026-12-16: https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404 — seine 7-Tage-Freigabe mit Sitzungsschutz (#3516, 7653422103) gilt auch für `D:\Temp`; über die vier Temp-Orte hinaus ist auch damit nichts gedeckt.

Die Ortsbeschreibung und Schutzlogik bleiben in `scripts/temp_aufraeumen.ps1` und `scripts/temp_aufraeumen_lib.ps1` maßgeblich; die C:- und D:-Listen-Einträge verweisen darauf, ein Spiegel-Test hält Liste und Mechanik gleich. Stellung vor Bau und Trockenlauf: `zaehlen`; erst danach `raeumen` mit dem Go-Link im Feld `go`. Die einmalige ClickHouse-Löschung, Größen-/Verkleinerungsaktionen und weitere C:-Orte sind nicht gedeckt und bleiben Einzel-Go.

## M1 — Projekt-Ticketordner: alte Messdaten, auch bei offenen Tickets

Gilt für jedes Projekt unter `Bau_System.fremd` außer `kalter-stern`, auch künftige: `Bau_System.fremd/<projekt>/<nr>` und `Bau_System.worktrees/<nr>/_runtime` eines Tickets mit Marke `projekt:<projekt>`. Nie `_haupt`. Ein Projekt schaltet sich mit `"nach_landen_raeumen": false` in `ks-projekt.json` auf main ab. Abweichend von O1 darf hier bei einem offenen Ticket geräumt werden, täglich und zusätzlich nach dem Landen bei Projekten, die das Feld als Objekt tragen, einzig durch `scripts/messdaten_raeumen.py`.

Weg dürfen: (a) Rohdateien ab 10 MB aus abgeschlossenen Läufen, (b) Spielkopien nach dem Lauf, (c) wieder erzeugbare Zwischenspeicher und Builds abgeschlossener Probe-Projekte.

Nie: alles mit Beleg-Verweis (Pfad, Lauf-Kennung, Prüfsumme; auf main, in offenen Zweigen, in Ticket-Kommentaren, in jedem Projekt-Repo; ein Verweis auf ein Probe-Projekt behält alle seine Zwischenspeicher und Builds; reine Zwischenspeicher werden nicht gegen Prüfsummen geprüft), die zwei jüngsten Läufe je Art, alles unter 24 Stunden, Ergebnisse, Bilder, Quellen, Ordner mit `BEHALTEN`, Ordner mit laufendem Lauf. Lässt sich eine Prüfung nicht ausführen, wird nicht gelöscht. Fehlt einem Projekt-Ordner die lesbare Grundkopie, ist ein vorhandenes Projekt-Repo nicht lesbar, fehlt eine laut Lösch-Protokollen schon gelesene Quelle oder ist ein Protokoll nicht lesbar, wird nirgends gelöscht. Aufgegeben ist ein Projekt nur, wenn sein Ordner die Datei `AUFGEGEBEN` und kein `_haupt` enthält; das legt nur eine Person an.

Ablauf: erst Liste, dann löschen, dann Platz messen; jede Datei steht im Protokoll. Freigabe: Feld `go` des Eintrags M1 ([Hans' Ja vom 2026-12-29](https://github.com/Hans-Henschel/kalter-stern/issues/5401#issuecomment-8200766901); Regel-Grundlage: Ja vom 2026-12-28).

## D:-Wurzel-Reste und Listen-Pflege

Lose Dateien, Proben, Scratch und Temp-Reste in der D:-Wurzel bleiben auf `zaehlen` (Hans 2026-12-13, „1“); ausgenommen ist `D:\Temp`, das als Eintrag C2 auf `raeumen` steht (siehe oben). Löschen ohne Einzel-Ja ist D6, geparkt im Hauptplan SYS-ENTRUEMPELN-01. `_gesichert`, Hauptordner, Geschwister-Ordner, Repo-Papiere, `_archive`, Chats und Protokolle werden durch diese Ausnahme nicht freigegeben.

jede Änderung der Liste ist eine Änderung am Löschungs-Tor: Draft, Hans' Go, Test (Spiegel der Liste) im selben Zug

**Zusatz am 2026-12-16 (#4425), Grund: Hans' Freigabe von `D:\Temp` als Eintrag C2 (Benutzer-Variable TEMP zeigt dorthin, gemessen, keine Junction; gleiche geprüfte Temp-Mechanik wie C1): https://github.com/Hans-Henschel/kalter-stern/issues/4425#issuecomment-7753432404.**

**Herkunft (Entscheidung mit Begründung, 2026-12-13):** Hans' „ja“ zum Kern-Draft am 2026-12-12: https://github.com/Hans-Henschel/kalter-stern/issues/4220#issuecomment-7660382890 (feste Räum-Orte statt Einzel-Ja, alles andere bleibt Löschvorschlag). Kern-Budget-Go am 2026-12-13, „A - ja.“: https://github.com/Hans-Henschel/kalter-stern/issues/4125#issuecomment-7681909742 (+55 Byte für den Kern-Zeiger). C:-Go, 2026-12-12: https://github.com/Hans-Henschel/kalter-stern/issues/3516#issuecomment-7653422103, „(b) tägliches Löschen nach der 7-Tage-Regel mit Sitzungsschutz (Halt 2, stehendes Go)“. D:-Reste nur zählen, Hans' „1“ vom 2026-12-13: Hauptplan Abschnitt 2, Frage 1, und Kern-Draft Nachtrag im Vorhaben `docs/vorhaben/bau-system/4125-sys-entruempeln-01/`.
