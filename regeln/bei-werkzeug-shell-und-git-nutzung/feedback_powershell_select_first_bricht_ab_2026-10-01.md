---
name: PowerShell — laufendes Werkzeug nie mit Select-Object -First kürzen
description: In Windows PowerShell kann `| Select-Object -First N` den vorgeschalteten nativen Prozess abbrechen, sobald N Zeilen da sind — gemessen 2026-12-02 beendet Windows PowerShell 5.1 ihn sofort (Exit -1 bzw. 255), PowerShell 7.6 lässt ihn weiterlaufen, bis er wieder schreibt, und dieser Schreibversuch scheitert dann (`$LASTEXITCODE` leer), die Ausgabe wird also nicht nur gekürzt. Bei zustandsändernden Werkzeugen (ticket_sitzung.py landen, build.py, gegencheck.py) nur `-Last N`, `Select-String` ohne `-First` oder Umleitung in eine Datei verwenden. Gilt für alle Sitzungen unter Windows.
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

**Regel (gilt für alle Sitzungen unter Windows PowerShell):** Die Ausgabe eines laufenden Werkzeugs wird **nie** mit `| Select-Object -First N` gekürzt. Sobald `-First` seine N Zeilen hat, stoppt PowerShell die Pipeline. Gemessen am 2026-12-02 (Python-Prozess, der am Ende eine Marker-Datei schreibt): Windows PowerShell 5.1 beendet den vorgeschalteten nativen Prozess sofort (Marker fehlt, `$LASTEXITCODE` = `-1`, als Byte gelesen `255`); PowerShell 7.6 lässt ihn weiterlaufen, bis er wieder schreibt, dann scheitert sein Schreibversuch (Marker fehlt, `$LASTEXITCODE` leer). In beiden Fällen kann das Werkzeug **abgebrochen** werden, nicht nur seine Ausgabe abgeschnitten.

**Sicher sind:** `| Select-Object -Last N`, ein `Select-String` ohne nachgeschaltetes `-First`, oder die Ausgabe zuerst in eine Datei umleiten (`> _runtime/<lauf>.txt 2>&1`) und danach filtern.

**Warum das zählt:** Bei zustandsändernden Läufen (`ticket_sitzung.py landen`, `build.py`, `gegencheck.py`) bricht der Lauf an einer beliebigen Stelle der Kette ab. Liegt die Stelle vor Merge oder Push, bleibt ein halber Zustand stehen. Der Exit-Code 255 sieht dann wie ein Werkzeug-Defekt aus und führt zu falschen Befund-Meldungen an andere Sitzungen.

**Wie anwenden:** Vor jedem `| Select-Object -First` an einem Programmaufruf fragen: Ändert dieses Programm Zustand? Wenn ja, `-Last` oder Datei-Umleitung nehmen. Für reine Lese-Befehle wie `git log` oder `Get-Content` ist `-First` unschädlich.

**Herkunft (ungeprüfte Praxis, 2026-10-01):** Belegfall 2026-10-01 (aus dem Kopf-Feld `description` hierher verschoben, W6-E3b 2026-11-30).
Abgelöst am 2026-12-02 (W8), Grund: F5: die Aussage „beendet … den vorgeschalteten nativen Prozess (Exit -1 bzw. 255)“ gilt gemessen nur für Windows PowerShell 5.1; PowerShell 7.6 lässt den Prozess weiterlaufen, bis er wieder schreibt (Messung `_runtime/W8/s8_messung.txt`, Skripte `_runtime/W8/s8_ps/`); alter Wortlaut: „In Windows PowerShell beendet `| Select-Object -First N` den vorgeschalteten nativen Prozess, sobald N Zeilen da sind — der Prozess wird abgebrochen, nicht nur seine Ausgabe gekürzt (Exit -1 bzw. 255).“
Abgelöst am 2026-12-02 (W8), Grund: F5: „beendet PowerShell den vorgeschalteten nativen Prozess“ und „meldet Exit-Code -1“ gelten gemessen nur für Windows PowerShell 5.1 (Marker-Datei fehlt, `$LASTEXITCODE` = -1); in PowerShell 7.6 läuft der Prozess weiter, bis sein nächster Schreibversuch scheitert, `$LASTEXITCODE` ist leer (`_runtime/W8/s8_messung.txt`); alter Wortlaut: „Sobald `-First` seine N Zeilen hat, beendet PowerShell den vorgeschalteten nativen Prozess. Das Werkzeug wird dabei **abgebrochen**, nicht nur seine Ausgabe abgeschnitten, und meldet Exit-Code `-1`, als Byte gelesen `255`.“
