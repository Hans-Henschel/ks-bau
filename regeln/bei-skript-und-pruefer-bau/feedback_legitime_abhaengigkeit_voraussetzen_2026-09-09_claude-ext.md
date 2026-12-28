---
name: feedback_legitime_abhaengigkeit_voraussetzen
description: "Vor einem Notweg für ein fehlendes Programm prüfen, ob das System es ohnehin zwingend braucht; dann ist Voraussetzen die Wurzel, kein Sonderweg."
lagen:
  - Bei Skript- und Prüfer-Bau
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

Bei einem „Programm/Binary nicht im PATH"-Absturz NICHT reflexhaft einen graceful-degrade-Notweg für die eine Aufrufstelle bauen. Erst greppen, ob dieselbe Abhängigkeit anderswo im System **schon zwingend** gebraucht wird. Ist sie dort unvermeidbar (kein serverseitiger Ersatz), dann ist die Wurzel: die Abhängigkeit **sauber voraussetzen** — dokumentieren / mitliefern / auto-installieren + EIN freundlicher Start-Check — statt eine Aufrufstelle absturzsicher zu machen. Der Sonderweg wäre Über-Bau und ließe die echte Abhängigkeit weiter undeklariert. Eine legitim benötigte Abhängigkeit zu installieren ist KEIN Pflaster. Soll das Programm außerhalb der App laufen und läuft die Sitzung in Claude Desktop, installiert die Sitzung es nicht selbst, sondern gibt es an eine Orca-Sitzung (`regeln/bei-werkzeug-shell-und-git-nutzung/feedback_keine_installation_aus_claude_app_2026-10-15.md`).

**Why:** Ein „graceful degrade" kann selbst der Über-Bau sein — manchmal ist „einfach voraussetzen" der Wurzel-Fix.

**How to apply:** Bei „missing binary"-Crash zuerst `grep` das ganze Repo nach dem Tool. ≥1 unvermeidbare Nutzung → Wurzel = Abhängigkeit deklarieren (Doku/Bundle/Auto-Install) + freundlicher Startup-Check, KEINE Per-Aufrufstelle-Fallbacks. Nur wenn das Tool überall echt optional ist, ist ein Degrade richtig. Verwandt: [[feedback_keine_pflaster_niemals_still]] (Wurzel ist Default), [[feedback_nicht_reflexhaft_kippen_2026-09-09_claude-ext]] (Position halten, aber bei echtem Recht mitgehen), [[feedback_recherche_first_bei_api_specs]] (Vertrag doc-belegt, nicht raten).

**Herkunft (ungeprüfte Praxis, 2026-07-09):**
Abgelöst am 2026-12-25 (#5574), Grund: Installation außerhalb von Claude Desktop an eine Orca-Sitzung statt an Hans geben (Plan E3 Nr. 20, Audit `613c8ee49a36`); alter Wortlaut: „installiert die Sitzung es nicht selbst, sondern gibt Hans den Befehl“.
Bei #4 (ffprobe/Audio, 2026-07-09) schlug ich einen soft-degrade nur für die Audio-Stelle vor; Hans zeigte, dass ffmpeg an ~6 Stellen ohnehin Pflicht ist (Video-Maße/Einzelbilder/Vorschau, kein Server-Ersatz). Mein Fallback wäre eine halbe Sache gewesen.
Ersetzt im Regelteil (W7-E2 2026-12-01, Ausnahme (c)): „das ganze Backend“ (ein Backend-Ordner gibt es im Repo nicht) durch „das ganze Repo“.
Zusatz am 2026-12-02 (W8), Grund: Zeiger auf die Installationsregel (F1/F6): „auto-installieren“ und „installieren ist KEIN Pflaster“ nannten ihre Ausnahme nicht; `regeln/bei-werkzeug-shell-und-git-nutzung/feedback_keine_installation_aus_claude_app_2026-10-15.md:11,16` (Befehl an Hans, `test -e` OK)
