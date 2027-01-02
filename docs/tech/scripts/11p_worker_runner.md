# Worker-Routine Runner — `scripts/worker_runner.py`

Auftrag und Werte: `docs/worker/runner.md`. `--json`, `--trocken`, `--nur-pruefen`;
liest Runner, Herzschlag-Läufe und Schlangen-Jobs ohne Statusfilter, meldet Episoden
über Ablage/ERGEBNIS-Block/Chef-Kurzlage. Nur eigenes Episoden-Gedächtnis und
quittiertes Fall-Schließen lokal; keine Tickets, kein Mergify-Schlüssel. Trocken
ohne Schreiben. Nicht durchlaufenes 24-h-Fenster nach 20 Seiten: Exit 1 statt Entwarnung.
Anmeldung dynamisch über Auftragskopf, Starter unverändert; Zeitplan-Eintrag `runner` seit 2026-12-09 aktiv.

W3-E12: zusätzlich der Zeitplan-Abschnitt `externe` (Mutations-Trend): `mutation_beobachte()` läuft nach
`beobachte()`, bewertet je Soll-Termin die Läufe-Liste (`Leser.liste(filter=…, hoechstens=1000)`), liest das
Artefakt je Lauf-Id einmal (`cockpit_quellen.mutation_trend(lauf_id=…)`) und schreibt je Termin eine Zeile in
`runner_workflow_pruefung` (`worker_ablage.workflow_pruefung_lesen()` liest). Eigener Fehlerfall
`mutation-trend-lesefehler`; `worker_tafel.py lage` zeigt den gespeicherten Stand (Werte: `docs/worker/runner.md`).

Abbruch nur nach `created_at` des letzten Laufs, nie nach `updated_at`.
Re-runs mit altem `created_at` sind eine bekannte Grenze (Plan: 0 von 2298 in
30 Tagen); Seiten, Re-runs und Job-Labels werden je Takt gezählt.

Nachbesserung #3028 W2 (E8): (R30) die Wartezeit eines wartenden Laufs mit `run_attempt > 1` zählt ab
`run_started_at` (GitHub: „Resets on re-run“), Erstläufe ab `created_at`; (R33) `beobachte()` verwirft
nur aus der Herzschlag-Liste Läufe mit `created_at` älter als 24 Stunden (`FENSTER_H`), die Grenzseite
der Schlangen-Prüfläufe (`ks-tests-pc.yml`) bleibt ungefiltert, `Leser.liste()` ist unverändert.
Ein über 24 Stunden alter Re-run bleibt damit unsichtbar (Hans-Entscheid B=1, 2026-12-10).

Schwesterroutine `schlange` (E3, Auftrag `docs/worker/schlange.md`, Skript `scripts/worker_schlange.py`,
Zeitplan `*/30`, `aktiv: false`): liest die Mergify-Schnittstelle; ihre Fälle zeigt `lage --kurz` wie die
von `runner` (`KURZ_FALL_ROUTINEN`).
