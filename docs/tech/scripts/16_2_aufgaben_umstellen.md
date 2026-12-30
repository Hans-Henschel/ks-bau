### 16.2 Geplante Aufgaben umstellen — `scripts/aufgaben_umstellen.py` *(SYS-WORKER-01 #5849, E1)*

Stellt je Rechner die Aufgaben `KS-Modell-Hinweise`, `KS_set_phase`, `KS_lastwaechter`, `KS_wartezeit` und
`KS_kurzlebig` auf den `ks-bau`-Klon um. Eine Aufgabe, die es auf dem Rechner nicht gibt, wird übersprungen.
**Nur ein Mensch führt den ändernden Befehl aus.** Zuerst der Probelauf; seine letzte Zeile ist der fertige
Befehl für das Administrator-Fenster:

```powershell
python "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt\scripts\aufgaben_umstellen.py" --pruefen
```

| Aufruf | Wirkung | Rückweg |
|---|---|---|
| ohne Schalter, `--pruefen` | Probelauf: je Aufgabe alter und neuer Skript-Pfad, Hindernisse; ändert nichts | – |
| `--ausfuehren` | sichert alle betroffenen Aufgaben als XML, ersetzt je Aufgabe den Skript-Pfad | `--zurueck` |
| `--zurueck` | spielt die gesicherten Aufgaben ein | Befehl erneut eingeben |

**Exit:** 0 fertig bzw. bereit · 1 abgebrochen oder Hindernis.

**Geändert wird nur der Skript-Pfad** in den Argumenten (absolut in die Kopie). Auslöser, Konto und
Arbeitsordner bleiben: `set_phase_prom.py` fragt `gh` ohne Repo-Angabe und läse aus der Kopie als
Arbeitsordner die Tickets des falschen Repos.

**Vor der ersten Änderung geprüft:** Ziel ist ein Werkzeug-Klon (`ist_werkzeug_klon()`), `KS_SYSTEM_ORT` ist
Benutzer- oder Rechner-Variable, jedes Skript liegt in der Kopie, je Aufgabe ist die Aufgaben-Datei zum
Schreiben zu öffnen (`%SystemRoot%\System32\Tasks\<Name>`; die `S4U`-Aufgaben darf das eigene Konto sonst nur
lesen).

**Dauerläufer** (`KS_lastwaechter`, `KS_kurzlebig`): beenden, Prozess-Ende belegen, anlegen, starten, genau
einen Prozess aus der Kopie zählen. Gezählt wird nur ein Prozess mit dem Skript und den Argumenten der
Aufgabe (ein `lastwaechter.py status` von Hand also nicht). Endet der alte nicht: Abbruch ohne zweiten Start.

**Fehler:** Die betroffene Aufgabe bekommt ihr vorheriges XML zurück, ein beendeter Dauerläufer startet
wieder. Vorher schon gewechselte Aufgaben bleiben gewechselt; die Meldung nennt sie.

**Ablage:** `%LOCALAPPDATA%\ks-bau\aufgaben_umstellung\<Aufgabe>.xml` (enthält das Konto, nie ins Repo).

**Werte:** Prozess-Ende 30 s (BAUCH, wie beim Herzschlag), Start 60 s (BAUCH), Abfrage-Takt 5 s.

**Grenzen:** Aufgabenplaner und Rechte sind in den Tests nachgestellt. Nicht belegt: ob das Ändern ohne
Administrator scheitert und ob `S4U`-Aufgaben die Benutzer-Variable sehen. `KS-Modell-Hinweise` gilt als
gelungen, wenn das Skript aus der Kopie dasselbe Ergebnis liefert wie vorher.

### Kurze Prozesse messen — `scripts/kurzlebig_messen.py` *(#5849, E1)*

Zählt CPU-Zeit und Starts von Prozessen, die kürzer als 15 s leben (`ks_kurzlebig_*`, genutzt von der Regel
`ks:cpu_prozesse_kerne`). Gleiche Schalter und Reihen-Namen wie das frühere Messskript; Werte und Grenzen
stehen im Kopf der Datei. Läuft als Aufgabe `KS_kurzlebig`.

Hält ein Leser die Zieldatei offen (`PermissionError` beim Ersetzen), meldet das Programm es auf stderr,
läuft weiter und schreibt beim nächsten Takt. Jeder andere Fehler beendet es.
