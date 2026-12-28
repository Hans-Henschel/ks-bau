### 16.1 Herzschlag umstellen — `scripts/herzschlag_umstellen.py` *(SYS-WORKER-01 #5840, E2)*

Stellt je Rechner die Aufgabe `KS-Herzschlag-Anmeldung` auf den `ks-bau`-Klon um. **Nur ein Mensch führt
den Befehl aus** (PowerShell):

```powershell
git -C "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt" pull --ff-only; if ($?) { python "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt\scripts\herzschlag_umstellen.py" }
```

| Aufruf | Wirkung | Risiko | Rückweg |
|---|---|---|---|
| ohne Schalter | sichern, neue Aufgabe (Nachzug, dann `anmelden`), alten Herzschlag beenden, starten, prüfen | Zustell-Pause während der Umstellung; nur bei ruhigen Sitzungen | `--zurueck` |
| `--pruefen` | Probelauf: zeigt Aufgabe, Sicherung, Prozesse, Lebenszeichen, Sperre, Protokoll, Vorprüfung, Schritte; ändert nichts | keines | – |
| `--zurueck` | alte Aufgabe einspielen und starten; ohne alte Aufgabe: ausschalten, beenden, sperren | Zustell-Pause; braucht den alten Code | Befehl erneut eingeben |

**Exit:** 0 fertig · 1 abgebrochen (Schritt, Grund und Rückweg stehen da) · 3 noch nicht bestätigt, später
`--pruefen`. Die letzte Zeile nennt das Ergebnis.

**Ablage:** `%LOCALAPPDATA%\ks-bau\herzschlag_umstellung\` mit `aufgabe_vorher.xml` (enthält das Konto, nie
ins Repo) oder dem Vermerk `vorher_keine_aufgabe.txt`. Eine vorhandene Sicherung bleibt
bytegleich, solange die Aufgabe auf den Klon zeigt, ausgeschaltet ist oder dieselben Aktionen trägt. Wurde
sie von Hand geändert, liegt die alte Sicherung unter `aufgabe_vorher_<Zeitstempel>.xml` und die neue ersetzt sie
(Zwischendatei, Rücklesen, Umbenennen). Eine unlesbare Sicherung bricht die Vorprüfung ab.

**Sperre:** Auf einem Rechner mit Aufgabe wird sie nie geändert; ist sie gesetzt, bricht der Befehl ab.
Freigegeben wird nur bei der Ersteinrichtung (keine Aufgabe, oder nach `--zurueck` eine ausgeschaltete mit
Vermerk), gesperrt nur bei deren Rückweg.

**Fehlende Schreibrechte:** kein Prozess wird beendet, die alte Aufgabe wird wieder aktiv; in einer
PowerShell als Administrator wiederholen.

**Beendet werden** nur Python-Prozesse, deren gestartetes Skript `herzschlag_dauer.py schleife|lauf` oder
`herzschlag_runner.py` ist, nach erneuter Prüfung von PID und Startzeit.

**Werte:** Warten auf das Ende der alten Aufgabe 600 s (deren `ExecutionTimeLimit` PT10M); Bestätigung des
Starts 900 s (BAUCH: 600 s Lauf + 300 s Takt); Prozess-Ende 30 s (BAUCH); Abfrage-Takt 5 s; je
Fremdaufruf 60 s.

**Grenzen:** Taskplaner, Orca und Windows-Rechte sind in den Tests nachgestellt; belegt werden sie erst am
Rechner.
