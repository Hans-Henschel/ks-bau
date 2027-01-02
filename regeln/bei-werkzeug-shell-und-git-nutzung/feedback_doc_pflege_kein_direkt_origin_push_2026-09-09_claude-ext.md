---
name: feedback-doc-pflege-kein-direkt-origin-push
description: "Doc-Pflege niemals mit bloßem `git push origin <branch>:main` veröffentlichen — das gabelt origin vom Hauptordner-main ab."
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

**Why:** Ein direkter `push origin <branch>:main` aktualisiert NUR origin, nicht den lokalen Hauptordner-main → Divergenz. Bei Divergenz gilt: **die eigene Veröffentlichung stoppen, beide Stände bewahren, Bearbeitung über Ticket/Board klären**; an Hans geht sie nur nach Kern Halt (5) (die Vereinigung würde Ziel oder Umfang einer fremden Arbeit ändern, `AGENTS.md` §„Halte-Liste“) oder Halt (2) (Force-Push oder Verwerfen wäre nicht rückholbar, `AGENTS.md` §„Halte-Liste“).

**How to apply:** Doc-Pflege nie mit bloßem `git push origin <branch>:main` veröffentlichen. Den vorgesehenen Welle-Abschluss/Publish-Weg über die gemeinsame Engine nutzen (im Ticket-Weg `ticket_sitzung.py landen`, Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“); bei einer Gabelung weder automatisch mergen noch force-pushen, sondern beide Stände sichern und den konkreten Vereinigungsauftrag über Ticket/Board klären. Verwandt: [[feedback_hauptordner_nie_handedit]] · [[feedback_doc_pflege_sync_main_zuerst]].

**Herkunft (ungeprüfte Praxis, 2026-09-25):** (Datum: frühester Git-Beleg `3aa8847d88` des Satzes „Kein fester Set-D-Vereinigungsauftrag.“; Dateiname 2026-09-09 ist das Datum der Übernahme der Datei.) Umbau 2026-11-30: Satz mit Set-Etikett (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): „Kein fester Set-D-Vereinigungsauftrag.“
Abgelöst am 2026-12-01, Grund: Marker und Weg gibt es im Bau-System-Repo nicht mehr (`grep -rIn "KS_GH_DIVERGED\|Backup-Push" scripts tests .claude docs/tech AGENTS.md`: 0 Treffer), alter Wortlaut: description-Ende „und löst die KS_GH_DIVERGED-Divergenz aus“ · Why-Satz „der reguläre Backup-Push ist danach blockiert.“
Abgelöst am 2026-12-02 (W8), Grund: F1/F4: „Stopp“ nannte keinen Halt-Bezug; der Kern hält nur am echten Halt (Go nur am echten Halt, `AGENTS.md:14 @ 24d112b3f1`), Konflikt mit fremder Arbeit ist Halt (5) nur, wenn die Konfliktlösung Ziel oder Umfang einer fremden Arbeit ändert (`AGENTS.md:21 @ 24d112b3f1`), Verwerfen oder Force-Push wäre Halt (2) (`AGENTS.md:17 @ 24d112b3f1`); `sed -n 14p;17p;21p AGENTS.md`; alter Wortlaut: „Bei Divergenz gilt: **Stopp, beide Stände bewahren, Bearbeitung über Ticket/Board klären**.“
