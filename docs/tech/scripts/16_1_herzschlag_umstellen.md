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

**Quelle der neuen Aufgabe** ist die vorhandene Aufgabe (samt Handänderungen); die Sicherung nur, wenn es
keine gibt oder eine ausgeschaltete noch auf die alte Kopie zeigt. Sonst dient sie `--zurueck`. Auch eine
Aufgabe, die schon auf den Klon zeigt, wird gesichert, wenn weder Sicherung noch Vermerk da ist.

**Vorprüfung** (ändert nichts): Ordner ist der `ks-bau`-Klon (Endung `ks-bau/_haupt`, `origin` endet auf
`ks-bau`), auf `main` und sauber, `KS_SYSTEM_ORT` **dauerhaft** (Benutzer- oder
Maschinen-Umgebung) und gleich dem Wert der Konsole, Orca erreichbar (`terminal list`; Orca vorher öffnen),
Argumente für den neuen Runner lesbar (zerlegt nach Windows-Regeln), das
Paket `psutil` im Python des Herzschlags (`python.exe` neben dem `pythonw.exe` der Aufgabe; fehlt es, nennt die
Meldung den Installationsbefehl), GitHub-Zugriff, Sperre, keine
virtuelle Python-Umgebung (weder Konsole noch Aufgabe). `--zurueck` prüft vorab, dass Interpreter und Skripte
der alten Aufgabe noch da sind und (mit Sicherung) die Sperre frei ist. Orca wird vor dem Beenden der Prozesse erneut
geprüft.

**Sperre:** Auf einem Rechner mit Aufgabe wird sie nie geändert; ist sie gesetzt, bricht der Befehl ab.
Freigegeben wird nur bei der Ersteinrichtung (keine Aufgabe und nie eingerichtet, oder nach `--zurueck`), gesperrt nur bei deren Rückweg. Sobald die neue Aufgabe eingeschaltet ist (auch bei Exit 3 oder
späterem Abbruch), ist der Vermerk als
`eingerichtet` gekennzeichnet; eine später ausgeschaltete Aufgabe wird nicht selbst freigegeben. `--zurueck`
erlaubt die erneute Ersteinrichtung. Bei erneuter Ersteinrichtung rückt der Startpunkt auf jetzt minus
120 s vor, nie zurück.

**Eingerichteter Rechner ohne Aufgabe** (Vermerk `eingerichtet`, Aufgabe gelöscht): Ist die Sperre frei,
richtet der Befehl die Aufgabe neu ein. Ist sie gesetzt oder fehlt die Sperrdatei, bricht die Vorprüfung
ohne Änderung ab. Weg: `python <Klon>\scripts\herzschlag_dauer.py sperre aus`, dann den Befehl erneut
eingeben.

**Laufende Prozesse:** Vor jeder Ersteinrichtung (auch nach `--zurueck`) darf kein Herzschlag-Prozess
laufen; sonst bricht die Vorprüfung ab. Den Prozess erst beenden.

**Abbruch (auch Strg+C):** Vor dem Beenden der Prozesse kommt der Stand von vorher zurück (eine
ausgeschaltete Aufgabe bleibt aus). Danach wird die geschriebene Aufgabe eingeschaltet, damit wieder ein
Herzschlag startet; die Meldung nennt welche. Dasselbe gilt, sobald die neue Aufgabe eingeschaltet wurde:
nach ihrem Start wird nie auf den alten Stand zurückgeschrieben. Auch ein zweites Strg+C zeigt die Handbefehle; lässt
sich beim Rückweg einer Ersteinrichtung die Sperre nicht wieder aufheben, steht der Befehl `sperre aus` dabei.
Scheitert beim Bestätigen eine Prozessabfrage, wird bis zur Grenze erneut gefragt; sind Prozesse nicht lesbar,
nennt die Schlusszeile ihre Zahl. Orca wird ohne alte Aufgabe wie im Herzschlag gefunden (`KS_ORCA_BIN`, PATH,
Standard-Installation) und absolut eingetragen. Nach dem Beenden ist ein nicht schließbares Terminal nur eine
Warnung.

**Fehlende Schreibrechte:** kein Prozess wird beendet; in einer PowerShell als Administrator wiederholen.

**Beendet werden** nur Python-Prozesse, deren gestartetes Skript `herzschlag_dauer.py schleife|lauf` oder
`herzschlag_runner.py` ist, nach erneuter Prüfung von PID und Startzeit. Endet ein Prozess dabei von selbst,
ist das kein Fehler.

**Werte:** Die neue Aufgabe bekommt `ExecutionTimeLimit` PT20M (20 s Sperre + 240 s Abruf + zweiter Abruf und
Merge + bis 504 s `anmelden`, rund 764 s; Reserve ist BAUCH). Warten auf eine laufende Aufgabe bis zu deren
Zeitgrenze, höchstens 1200 s; Bestätigung des Starts 1500 s (1200 s + Takt 300 s); Prozess-Ende 30 s (BAUCH);
Abfrage-Takt 5 s; je Fremdaufruf 60 s.

**Grenzen:** Taskplaner, Orca und Windows-Rechte sind in den Tests nachgestellt; belegt werden sie erst am
Rechner.
