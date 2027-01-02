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

**Exit:** 0 fertig bzw. bereit · 1 abgebrochen, Hindernis, übersprungene Aufgabe (`--zurueck`) oder ein Dauerläufer,
der mehrfach läuft bzw. sich nicht starten ließ.

**Geändert werden der Skript-Pfad** in den Argumenten (absolut in die Kopie) **und ein Arbeitsordner unter
einem alten Ort** (nach einem Umzug der Grundkopien): vom Hauptordner zum jetzigen Hauptordner, von der
Werkzeug-Kopie zur jetzigen Kopie, je mit Unterordner. Ein Arbeitsordner am jetzigen Ort oder außerhalb
beider bleibt, Auslöser und Konto auch. Ein Arbeitsordner des Hauptordners zieht nie in die Kopie:
`set_phase_prom.py` fragt `gh` ohne Repo-Angabe und läse dort die Tickets des falschen Repos.

**Voraussetzung `KS_SYSTEM_ORT` im laufenden Fenster:** Die Orte kommen allein aus dieser Variable und der
Regel alt/neu (`grundkopien()` in `scripts/wurzeln.py`); `KS_MAIN_ROOT`, `MAIN_ROOT`, `REPO_ROOT` und
`KS_FREMD_ABLAGE` zählen nicht. Liegt ein Arbeitsordner unter einem Ordnernamen der Grundkopien und fehlt die
Variable, sind Hauptordner und Kopie derselbe Ort oder steht an einem kein Klon, ist das ein Hindernis.
Handgriff: `KS_SYSTEM_ORT` als Benutzer-Variable setzen und ein neues Fenster öffnen.
`--zurueck` hängt nicht daran: Ist die Regel nicht bestimmbar, gilt beim Vergleich nur der gesicherte
Arbeitsordner als erwartet; eine abweichende jetzige Fassung wird gesichert und die Aufgabe zurückgestellt.

**Vor der ersten Änderung geprüft:** Ziel ist ein Werkzeug-Klon (`ist_werkzeug_klon()`), `KS_SYSTEM_ORT` ist
Benutzer- oder Rechner-Variable, jedes Skript liegt in der Kopie, jeder neue Arbeitsordner ist vorhanden,
je Aufgabe ist die Aufgaben-Datei zum
Schreiben zu öffnen (`%SystemRoot%\System32\Tasks\<Name>`; die `S4U`-Aufgaben darf das eigene Konto sonst nur
lesen).

**Dauerläufer** (`KS_lastwaechter`, `KS_kurzlebig`): beenden, Prozess-Ende belegen, anlegen, starten, genau
einen Prozess aus der Kopie zählen. Gezählt wird nur ein Prozess mit dem Skript und den Argumenten der
Aufgabe (ein `lastwaechter.py status` von Hand also nicht). Endet der alte nicht: Abbruch ohne zweiten Start.

**Unlesbare Python-Prozesse** (Befehlszeile nicht lesbar) werden nie als „läuft nicht“ gezählt: Gibt es vorher
welche und ist ein Dauerläufer betroffen, ist das ein Hindernis mit den PIDs. Taucht einer erst während des
Wechsels auf, wird wie bei „endet nicht“ abgebrochen, ohne zweiten Start. Gefragt wird erneut (Abstand ein Takt, 5 s), bis
jede unlesbare PID lesbar, verschwunden oder zweimal hintereinander unlesbar ist, höchstens fünfmal (BAUCH);
danach zählen alle zuletzt unlesbaren. Grund: Ein startender oder endender Prozess hat kurz keine Befehlszeile
(gemessen 2026-12-30).
Probelauf und Prüfung vor der ersten Änderung zählen alle aus **einer** gemeinsamen Aufnahme: Was darin
unlesbar ist, ist ein Hindernis. Nach jedem Ende und Start wird neu aufgenommen.
Ist vor einem Wechsel nicht feststellbar, ob der Dauerläufer lief, gilt er als gelaufen: Der Rückweg startet ihn.

**Nicht eindeutige Läufe** zählen wie unlesbare PIDs: Ist das erste Skript-Argument eines Python-Prozesses ein
Dauerläufer, weichen aber Interpreter-Schalter (z. B. `-X utf8`) oder Argumente ab, ist das ein Hindernis.
`lastwaechter.py status`/`lauf` und Aufrufe, die den Namen nur als Argument tragen (`-m pytest …`), zählen nicht.

**Weitere Hindernisse vor der ersten Änderung:** Eine Dauerläufer-Aufgabe nutzt ein Python aus einer virtuellen
Umgebung (`pyvenv.cfg`), oder eine noch umzustellende läuft mehr als einmal.

**Start nur nach frischer Zählung:** Läuft direkt vor `schtasks /run` schon genau ein Prozess der gewünschten
Fassung, wird nicht gestartet. Bei mehreren, unlesbaren oder einer anderen Fassung: kein Start, Exit 1 (beim
Wechsel greift der Rückweg).

**Schon umgestellt** (bei `--zurueck`: „schon wie gesichert“): Ein aktivierter Dauerläufer muss genau einmal
laufen. Der Probelauf nennt einen fehlenden als Hinweis, einen mehrfachen als Hindernis; `--ausfuehren` und
`--zurueck` starten den fehlenden und melden den mehrfachen (nichts wird beendet, Exit 1). Läuft genau einer,
aber aus einem anderen Ordner als dem der Aufgabe, wird er belegt beendet und der richtige gestartet. Diese
Befunde (`Befund: …`) erscheinen auch bei einem Abbruch; scheitert der Wechsel einer Aufgabe, werden die übrigen
Befunde trotzdem behandelt, auch wenn er schon an einer Abfrage zu Beginn scheitert. Strg+C beim Behandeln:
der betroffene Dauerläufer wird wieder gestartet bzw. mit `schtasks /run`-Befehl gemeldet, die übrigen werden
behandelt, dann steht `ABBRUCH` in der Ausgabe (Exit 1).

**Spätere Änderungen:** Weicht eine Aufgabe außer in Skript-Pfad, Ein/Aus und dem Arbeitsordner, den der
Umsteller selbst aus der Sicherung macht, von der Sicherung ab, nennt `--zurueck`
die Bereiche (Auslöser, Einstellungen, Konto, Aktion, Sonstiges) und legt die jetzige Fassung vorher als
`<Aufgabe>_vor_rueckweg_<Zeit>_<Nr>.xml` in die Ablage (gelingt das nicht: Aufgabe übersprungen, Exit 1);
`--pruefen` nennt die Abweichung ebenso.

**Ein/Aus bei `--zurueck`:** Ob eine Aufgabe jetzt ein- oder ausgeschaltet ist, bleibt; weicht das von der
Sicherung ab, nennt es ein Hinweis.

**Deaktivierte Aufgabe, Dauerläufer läuft:** Hindernis vor der ersten Änderung; er wird nicht beendet.

**`--zurueck`:** Fehlt eine Aufgabe, ihr altes Skript oder der gesicherte Arbeitsordner, auf den sie zurück
müsste, wird nur diese übersprungen (`UEBERSPRUNGEN: …`): Sie bleibt unverändert, ihr Dauerläufer wird nicht
beendet. Die übrigen werden zurückgestellt, Exit 1. Fehlende Rechte brechen weiter vor der ersten Änderung ab.

**Fehler:** Die betroffene Aufgabe bekommt ihr vorheriges XML zurück (nur wenn sie nicht schon darauf steht), ein
beendeter Dauerläufer startet wieder, auch wenn das Zurückschreiben scheitert und die Aufgabe nachweislich die alte
ist. Vorher schon gewechselte Aufgaben bleiben gewechselt; die Meldung nennt sie. Ist im Rückweg das Ende der
neuen Fassung nicht belegt, wird das vorherige XML trotzdem eingespielt; nur der Neustart entfällt, mit `ACHTUNG` und Befehl.

**Scheitert schon das Beenden:** Die Aufgabe ist noch unverändert. Läuft der Dauerläufer noch genau einmal,
bleibt es dabei (erst nach zwei Sichtungen im Abstand eines Takts); läuft er nachweislich nicht und lief er vorher, wird er mit der alten Aufgabe gestartet; ist
beides nicht feststellbar, kommt `ACHTUNG` mit dem Befehl `schtasks /run /tn <Aufgabe>`.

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
läuft weiter und schreibt beim nächsten Takt. Ist auch die Zwischendatei gesperrt, bleibt sie liegen und wird
beim nächsten erfolgreichen Schreiben entfernt. Jeder andere Fehler beendet es.
