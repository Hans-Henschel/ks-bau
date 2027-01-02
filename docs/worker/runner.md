---
routine: runner
skript: scripts/worker_runner.py
modell: nein
---

# Runner-Wache — Rechner und wartende Prüfläufe

Der Starter ruft das feste Skript auf, ohne Bericht-Modell. Die Registrierung erfolgt
wie bei den bestehenden Routinen über diesen Auftragskopf, nicht über eine Liste im Starter.
Kein `meldeziel`: Fälle gehen in die lokale Ablage und den ERGEBNIS-Block. Der Chef-Bot
liest die vollständigen Fall-Zeilen aus `worker_tafel.py lage --kurz` bei seiner Wache.

Das Skript liest GitHub (nur GET, ohne Statusfilter) und bei beendeten Fällen die
Orca-Chef-Wache (nur `automations list/runs`). Es schreibt nur den eigenen Episoden-Zustand
und schließt eigene, bereits beendete Fälle nach einer erfolgreichen Chef-Wache.
Der Ende-Text nennt die Spanne zwischen letzter Messung mit und erster Messung
ohne den Anlass. Schließen darf erst eine Wache ermöglichen, deren Start nach
der ersten Ablage dieses Ende-Texts liegt, nicht bloß nach seiner Messzeit.
Die Ablage setzt `beendet_abgelegt_utc` und erhält die Marke beim Weiterführen;
bei älteren Texten ohne Marke gilt sicherheitshalber ihre letzte Ablagezeit.
Kein Ticket-Kommentar, kein Mergify-Schlüssel, kein Start/Neustart eines Prüflaufs.
Fehler sind laut, liefern keinen Teilbericht und beenden keine Episode.

Pipeline-Werte aus dem geprüften Plan #3028 W2d: Wartezeit strikt über 600 Sekunden
(Herzschlag: @@{EIGENTUEMER_NAME}' „≈10 min“, Schlangen-Job: ⚠ BAUCH daran angelehnt); offline ohne
Wartezeit. Beobachtungsfenster 24 Stunden (GitHub-Limit für wartende Erstläufe),
Abbruch nur bei altem `created_at` des letzten gelesenen Laufs; `updated_at`
ist kein Abbruch-Kriterium. Wartealter ab `created_at`; Re-runs mit altem
`created_at` bleiben eine bekannte Grenze (gemessen 0 von 2298 in 30 Tagen),
E8 zählt `run_attempt > 1` je Takt. Seiten mit 100 Läufen, maximal
20 Seiten je Workflow (gemessen rund 14 Seiten/Tag plus rund 40 Prozent Luft);
nicht durchlaufenes Fenster endet als `runner-liste-unvollstaendig`, nie als Entwarnung.
Je GitHub-Aufruf bestehende 60 Sekunden (`GH_ZEITLIMIT`); kein Retry, kein Ersatzweg.
Die Zählung nennt Seiten, Aufrufe, Re-runs samt Zeitfeldern und gelesene Job-Labels.

`--trocken` und `--nur-pruefen` schreiben und schließen nichts. Beispiel:
`python scripts/worker_start.py runner --trocken` (Auftragsdatei aus dem Arbeitsbaum).
Der geplante Takt `*/10 * * * *`, Europe/Berlin, ist ⚠ BAUCH aus dem Plan: bis rund
20 Minuten Schwelle plus Takt, 144 Bot-Starts/Tag; Kosten je Start ungemessen.
`modell: nein` spart das Bericht-Modell, nicht den Bot-Start des Orca-Weckers.
Die Routine ist `aktiv: true`: @@{EIGENTUEMER_NAME} hat diesen Wecker am 2026-12-09 eingeschaltet (#3028 W3-E12).

## Externer Eintrag: Mutations-Trend (W3-E12)

Neben Herzschlag und Schlange liest `runner` den Zeitplan-Abschnitt `externe` (Eintrag `mutation-trend`,
Workflow `ks-mutation-trend.yml`, Cron `41 1 * * 0` UTC, `seit` 2026-12-06). Je Soll-Termin T mit
`seit ≤ T ≤ jetzt − Toleranz` bewertet er die Läufe-Liste (`event=schedule`, nur lesend, ein von Hand
gestarteter Lauf zählt nicht) und speichert genau eine Zeile in `runner_workflow_pruefung`: Zustand
`läuft` · `ausgeblieben` · `fehlgeschlagen` · `artefakt-fehler` · `ok`, Lauf-Id, Artefakt-Urteil, Zeit.
Ein Lauf gehört zu T, wenn sein `created_at` zwischen T und dem nächsten Soll-Termin liegt (jüngster zählt).
Fälle (je Termin und Grund eine Episode): `mutation-trend-ausgeblieben`, `-fehlgeschlagen`,
`-mess-job-ausgefallen`, `-artefakt-nicht-lesbar`, `-lesefehler`. Ein früherer Termin ist erledigt, sobald
ein späterer Termin `ok` ist; Schließen nur über die Zwei-Stufen-Regel (Chef-Wache). Das Artefakt wird je
Lauf-Id einmal gelesen (`cockpit_quellen.mutation_trend(lauf_id=…)`, Weg `actions/runs/<Id>/artifacts`).
`lage` zeigt dazu eine Zeile mit dem gespeicherten Stand und ruft GitHub nie auf; sie ändert die Ampel nicht.

Pipeline-Werte (Wert · Quelle · Folge):
- Toleranz 720 min je Eintrag (`zeitplan.json` `externe`) · ⚠ BAUCH, ein Datenpunkt (Lauf 2026-12-06 begann
  465 min nach Soll) · ein fehlender Lauf wird frühestens Sonntag 13:41Z bewertet; auch ein früh gescheiterter Lauf.
- Abfrage-Fenster ab dem Beginn des ältesten nicht endgültigen Termins (nicht ab `seit`) · Plan R26 · Normallage
  ein bis zwei Termine je Takt; endgültig ist ein Termin mit abgelaufenem Fenster und Zustand nicht `läuft`/`artefakt-fehler`.
- Schwelle `>= 1000` Treffer (`MT_GRENZE`) · GitHub REST „List workflow runs for a workflow“, höchstens 1.000
  Treffer bei Filtern (abgerufen 2026-12-09) · Lesefehler `mutation-trend-lesefehler`, nie stilles Abschneiden;
  ob `total_count` bei der Kappung die wahre Zahl zeigt, ist ungemessen.
- Zeitgrenze je GitHub-Aufruf 60 s (`GH_ZEITLIMIT`), Artefakt-Abruf 30 s (Leser) · bestehende Werte · kein Retry.
- Artefakt nicht lesbar: Wiederholung jeden Takt (10 min) · ⚠ BAUCH · höchstens drei GitHub-Aufrufe je Takt.

Ein Lesefehler des Mutations-Teils lässt Herzschlag und Schlange normal laufen (Exit 0, Zeile „Hinweis: …“),
speichert nichts und beendet keine offene Mutations-Episode; er endet beim nächsten gelungenen Lesen.
