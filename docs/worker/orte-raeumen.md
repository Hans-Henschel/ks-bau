---
routine: orte-raeumen
skript: scripts/worker_orte_raeumen.py
modell: nein
ausfuehren: ja
---

# Orte-Räumen — Ordner geschlossener Tickets räumen, den Rest vorschlagen

Der Starter ruft das feste Skript auf, ohne Bericht-Modell. Die Registrierung erfolgt
wie bei den bestehenden Routinen über diesen Auftragskopf, nicht über eine Liste im Starter.
Kein `meldeziel`: Fälle gehen in die lokale Ablage und den ERGEBNIS-Block; der Starter
schreibt nichts nach GitHub.

Das Skript liest die Räum-Liste `scripts/raeum_orte.json` und ruft je Eintrag seine Mechanik.
Für O1 (Ordner geschlossener Tickets unter `Bau_System.worktrees`) ist das
`scripts/orca_ticket.py wegwerf --json`; C1 und C2 (`ps1-kindprozess`) rufen
`scripts/temp_aufraeumen.ps1` mit `-Ausfuehren` auf, wenn die Stellung `raeumen`
ist, der Kern eingebaut ist und der Lauf `--ausfuehren` erhält; C2 richtet dieselbe
Mechanik mit `-TempRoot @@{TEMP_RAEUM_ORT}` auf `@@{TEMP_RAEUM_ORT}` aus (#4425).
Mit `ausfuehren: ja` reicht der Starter neben `--json` auch `--ausfuehren` weiter;
bei `--nur-pruefen` oder im Trockenlauf nie. Gelöscht wird nur, was
`scripts/raeum_orte.json` auf `raeumen` stellt, und nur mit eingebautem Kern.
Nicht räumbare Kandidaten bleiben als Vorschläge im JSON (`uebersprungen`);
den Sammel-Kommentar am Ticket #4125 schreibt `wegwerf` nur mit `--ausfuehren`.
Exit 0: Lauf durchgelaufen, auch mit Vorschlägen. Exit 1: Liste ungültig, Kindfehler oder
unlesbares Kind-JSON (laut). Jeder Fehler-Exit bleibt in der Starter-Ablage `art=fehler` und macht die Tafel rot. Der Fehlertext enthält den vollständigen JSON-Bericht (auch mit leeren `eintraege`) samt stderr; ohne JSON enthält er Parse-Ursache, stdout und stderr. Warnungen und Ergebnisse der anderen Orte bleiben so sichtbar, ohne den Fehler als normalen Bericht abzulegen.

Am Ende ruft das Skript mit `--ausfuehren` zusätzlich `scripts/kommentar_sperre.py` auf (#5842, FS-6),
auch wenn ein Räum-Ort vorher scheiterte. Es verlängert die Sperre gegen fremde Kommentare in `ks-bau`
um sechs Monate, sobald sie weniger als 150 Tage gilt, also etwa einmal im Monat. Fehlt sie, ist sie
abgelaufen oder hat sie eine andere Art, setzt es sie nicht selbst: Exit 1, die Tafel wird rot, zuerst
@@{EIGENTUEMER_NAME} fragen. Das Ergebnis steht im JSON unter `eintraege["kommentar-sperre"]`.

Die optionale Mechanik `messdaten` startet `scripts/messdaten_raeumen.py --json`,
mit `--ausfuehren` nur bei Stellung `raeumen`. M1-Freigabe und Kern-Einbau bleiben
Pflicht. M1 ist in `ks-bau` eingeschaltet; der Wecker aus `@@{WERKSTATT_NAME}` räumt Messdaten
erst nach #5849. Alte Probe-Projekt-Caches werden unter
denselben Schutzregeln wie Messläufe geräumt. `geraeumt` nennt je Ticket und Einheit
Dateizahl und belegte Bytes; die Einzel-Dateien stehen nur im Löschprotokoll.
Die Routine läuft mit `--abgekoppelt`, `laufzeit_min: 62`, `lang: false`:
längster belegter Lauf, Wecker 2027-01-01; kein Zeitlimit. Erster scharfer Lauf am 2026-12-29
(von Hand aus der installierten `ks-bau`-Kopie) 2271 s (38 Minuten), frische Zählung davor 1305 s.
Der Wert ist eine Anzeige, kein Abbruchlimit.

Der Takt `30 5 * * *`, Europe/Berlin, ist ⚠ BAUCH (Plan #4220, Abschnitt 5.4); Quelle und
Konsequenz stehen in `docs/worker/zeitplan.json`, Feld `quellen.orte_raeumen`. Die Routine
ist seit 2026-12-15 eingeschaltet (`aktiv: true`, `seit: 2026-12-16`; Planer-Entscheid #4388); den Wecker `KS-Worker-orte-raeumen` legt `worker_automationen.py anlegen` an.
Die beiden B5-Trockenläufe am 2026-12-14 lieferten auf D: dasselbe Ergebnis.
Der Auftragskopf ist für die Ausführung vorbereitet; der Starter kann `--ausfuehren`
weiterreichen. Räum-Liste und eingebauter Kern bleiben die Voraussetzungen für das Löschen.
