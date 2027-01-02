---
name: Kalter Stern — Projekt-Setup und Git-Workflow
description: Arbeitsordner, Git-Setup, was im Git ist und was nicht. Für Kalter-Stern-Sessions relevant.
type: project
originSessionId: c3ede42e-2379-4288-a9da-697fab5e158b
lagen:
  - Bei Orientierung im Projekt (Setup, Strategie, Hintergrund)
bindung: P2
maschinell geprüft: ""
---
**Arbeitsordner:** das Produkt-Repo der App (eigener Ordner unter `G:/00_AI_Projekte/`). Enthält das komplette Kalter-Stern-Repo.

**Git-Setup:**
- Branch `main`.
- Branch-/Merge-/Publish-Mechanik läuft über die Skripte der Skript-Kette (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“).

**Was NICHT im Git ist:**
- `config.txt` — laut Hans (2026-12-18) längst gelöscht; API-Keys heute in Benutzer-Umgebungsvariablen bzw. CLI-Anmeldungen im Home
- `output/`, `G:/00_AI_Projekte/Kalter_Stern_User/cost_log.json`
- **Alle Bilder in `refs/`** (PNG/WEBP/JPG) — gemessen: `G:/00_AI_Projekte/Kalter_Stern_User/` ist kein Git-Repo, die `dossier.json`-Register unter `<bereich>/` und die `pool_*.json` unter `projects/Dorf Ost/` sind deshalb nicht versioniert, und im Git des Produkt-Repos der App liegt keine `dossier.json`/`pool.json`. Dossier-Referenzbilder, Register und Quality-Pool-Bilder brauchen ein **separates Backup außerhalb Git**.
- `node_modules/`, `dist/`, `__pycache__/`

**How to apply:** Vor Bau-Sessions an Snapshot erinnern. Vor jedem Rollback-Vorschlag erst Snapshot empfehlen (als Git-Schritt: `regeln/bei-werkzeug-shell-und-git-nutzung/hans_git_commands.md:11`). Für Code-Rollbacks gilt `regeln/bei-werkzeug-shell-und-git-nutzung/hans_git_commands.md`: der Router nennt Hans den konkreten Befehl; Committen und Veröffentlichen laufen über das Landen der Ticket-Sitzung (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“). Nie annehmen, dass Bilder in `refs/` durch einen Git-Reset wiederkommen — tun sie nicht.

**Herkunft (ungeprüfte Praxis, 2026-11-28):** Alter Wortlaut vor der Messung (das Produkt-Repo der App hat keine `.gitignore`; `Kalter_Stern_User` ist kein Git-Repo): Überschrift „**Was NICHT im Git ist (via .gitignore):**“; Satz: „**Alle Bilder in `refs/`** (PNG/WEBP/JPG) — nur die `G:/00_AI_Projekte/Kalter_Stern_User/<bereich>/dossier.json` und `pool.json` Register werden versioniert. Dossier-Referenzbilder und Quality-Pool-Bilder brauchen ein **separates Backup außerhalb Git**.“ Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `test_images/` — Ziel existiert nicht mehr.
Abgelöst am 2026-12-01, Grund: `scripts/welle_merge.py:14` führt `push-github` als entfernt (W-ABBAU-4C), `docs/tech/SCRIPTS.md` hat keinen Abschnitt 4d, alter Wortlaut: „Remote-Sicherung läuft über den `push-github`-Schritt im Welle-Abschluss (`scripts/welle_merge.py push-github`, best-effort; `docs/tech/SCRIPTS.md` §4d).“ · „Branch-/Merge-/Publish-Mechanik läuft über die Welle-Skripte.“
Abgelöst am 2026-12-01, Grund: `ls /g/00_AI_Projekte` zeigt keinen Ordner `Lazy Sloth`, alter Wortlaut: „(nicht `Lazy Sloth/` — der ist leer)“.
Abgelöst am 2026-12-02 (W8), Grund: die Beschreibung nannte eine „Git-Snapshot-Mechanik“, die im Regelteil nicht steht (die Snapshot-Empfehlung selbst bleibt als Satz im Regelteil, Beleg `regeln/bei-werkzeug-shell-und-git-nutzung/hans_git_commands.md:11`); alter Wortlaut: description: „Arbeitsordner, Git-Snapshot-Mechanik, was im Git ist und was nicht.“
