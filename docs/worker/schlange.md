---
routine: schlange
skript: scripts/worker_schlange.py
modell: nein
---

# Schlangen-Wache — Austritte und Stau der Merge-Schlange

Der Starter ruft das feste Skript auf, ohne Bericht-Modell. Die Registrierung erfolgt
wie bei den bestehenden Routinen über diesen Auftragskopf, nicht über eine Liste im Starter.
Kein `meldeziel`: Fälle gehen in die lokale Ablage und den ERGEBNIS-Block. Der Chef-Bot
liest die vollständigen Fall-Zeilen aus `worker_tafel.py lage --kurz` bei seiner Wache
(`schlange` steht in `KURZ_FALL_ROUTINEN`).

Das Skript liest nur: die Mergify-Schnittstelle (Austritte aus der Merge-Schlange, Länge der
Schlange; der Schlüssel `MERGIFY_KEY` kommt nur aus der Umgebung, nie aus einer Datei), GitHub
(nur GET) und bei beendeten Fällen die Orca-Chef-Wache (nur `automations list/runs`). Es meldet
je Austritt einen Fall (mit gemeinsamer Ursache als Gruppe), einen Fall je Stau (mehr als fünf
Pull-Requests in der Schlange) und beendet eigene Fälle selbst. Geschlossen wird erst, nachdem
eine erfolgreiche Chef-Wache nach dem Ende-Text lief; das Schließen geht über das Bericht-Feld
`schliessen` und geschieht in derselben Transaktion wie der Bericht. Es startet keinen Lauf neu,
schreibt keinen Ticket-Kommentar und löst nichts aus. Fehler (zum Beispiel fehlender Schlüssel)
sind laut, liefern keinen Teilbericht und beenden keine Episode.

Ein Prüflauf (`--nur-pruefen`) über den Starter legt Bericht und offene Fälle mit unverändertem
Text ab, schreibt aber nie die Marke (`marke_bis`), Schließungen (`schliessen`) oder neue Fälle.
`--trocken` schreibt keinen Lauf. Beispiel:
`python scripts/worker_start.py schlange --trocken` (Auftragsdatei aus dem Arbeitsbaum).
Der geplante Takt `*/30 * * * *`, Europe/Berlin, ist ⚠ BAUCH aus dem Plan #3028 (48 Bot-Starts
je Tag, Kosten je Start ungemessen). Die Routine ist seit 2026-12-12 `aktiv: true` (@@{EIGENTUEMER_NAME}' Ja nach dem Trockenlauf E4, #3028); der
Wecker `KS-Worker-schlange` ist eingeschaltet.
