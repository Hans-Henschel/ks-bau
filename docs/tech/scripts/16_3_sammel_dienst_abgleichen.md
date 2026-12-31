### 16.3 Sammel-Dienst abgleichen — `scripts/otel_collector.py abgleichen` *(SYS-WORKER-01 #5849, E2)*

Der Langfuse-Sammel-Dienst soll mit der Einstellung aus der Werkzeug-Kopie laufen. `nachziehen()` in
`scripts/herzschlag_nachzug.py` ruft `abgleichen` nach jedem Nachziehen auf (alle 5 Minuten und bei der
Anmeldung, auch ohne Netz). `stop` ist unverändert; `ensure` ist nur um den Fehlschlag mit PID
(PID-Datei nicht schreibbar) ergänzt.

| Lage | Handlung |
|---|---|
| PID-Datei nennt einen lebenden `otelcol-contrib`, laut Befehlszeile mit dieser Einstellungsdatei, jünger als sie, Empfänger antwortet | nichts, keine Prozess-Abfrage |
| Abfrage: richtiger Dienst | Nummer in die PID-Datei |
| Abfrage: richtiger Dienst, Empfänger antwortet nicht | Nummer in die PID-Datei, nichts beenden, nichts starten, `dienst_fehler` |
| Abfrage: andere Einstellungsdatei, oder Datei jünger als der Prozess | prüfen (`validate`), sanft beenden, neu starten |
| Abfrage: kein Dienst | prüfen, aus der Kopie starten |
| Abfrage gescheitert, mehrere Dienste, `LF_BASIC` fehlt, `LANGFUSE_BASE_URL` fehlt beim Ersetzen und am Vorgabewert antwortet niemand (oder er ist nicht lesbar), Datei ungültig, Zustandsordner oder Log nicht beschreibbar, PID-Datei nicht entfernbar, `KS_OTEL_COLLECTOR_ENDPOINT` nicht auf `127.0.0.1`/`localhost` Port 4318 | nichts beenden, nichts starten |
| Abfrage: kein Dienst, aber unter der Nummer der PID-Datei läuft ein Prozess, der älter ist als die Datei (oder sein Zustand ist nicht feststellbar) | PID-Datei bleibt, nichts starten, `dienst_fehler` |

**Gesamtfrist:** `nachziehen()` wartet auf den ganzen Schritt (Import und `abgleichen`) höchstens `DIENST_FRIST_S`
170 s ([Zeitrechnung](16_herzschlag.md)), dann `dienst_fehler` und Prozess-Ende; der Daemon-Faden endet mit dem Prozess.
Bricht das mitten im Schritt ab, findet der nächste Takt einen schon gestarteten Dienst über die Abfrage.
Der Aufruf von Hand hat diese Gesamtfrist nicht.

**Sanftes Beenden:** Ein Hilfsprozess hängt sich an die Konsole des Dienstes und sendet `CTRL_BREAK`, nur wenn
dort allein Dienst und Helfer hängen. Das Ende wird am Prozess belegt. Läuft er nach 30 s noch (Messung
2026-12-30: 0,09 bis 0,39 s; Aufschlag BAUCH), wird nichts hart beendet; der nächste Takt versucht es wieder.

Der Helfer bekommt die erwartete Startzeit und prüft unmittelbar vor dem Senden erneut Programmname und Startzeit;
passt das nicht, sendet er nichts (Exit 6). Der Programmname folgt `_exe()` (auch `KS_OTELCOL_EXE`).

**Beendet nur mit Beleg:** keine Nummer (`OpenProcess` Fehler 87), lesbarer Exit-Code ungleich 259 oder unter der
Nummer eine andere Startzeit. Scheitert die Abfrage anders, wird bis zur Frist gewartet, dann „Ende nicht belegt“
ohne zweiten Start; ebenso gilt ein neuer Dienst ohne feststellbaren Zustand weder als beendet noch als gestartet.

**Vor dem Beenden** wird im Zustandsordner probeweise eine neue Datei angelegt, beschrieben und entfernt. Scheitert
nach dem Start nur das Schreiben der PID-Datei, nennt `dienst_fehler` die Nummer; der nächste Takt fragt sie ab.

**Nach dem Start** wartet `abgleichen` höchstens 30 s, bis der neue Prozess lebt und der Empfänger antwortet
(Messung 2026-12-30 am echten Dienst: 2,3 s einschließlich Beenden; Aufschlag BAUCH). Endet der Prozess vorher,
wird sofort gemeldet. In beiden Fällen `dienst_fehler` mit Grund; der nächste Takt fragt neu ab.

**PID-Datei:** Sie wird vor dem Beenden entfernt; endet der alte Dienst nicht, wird seine Nummer nur dann zurückgeschrieben, wenn unter ihr noch der Sammel-Dienst mit
derselben Startzeit läuft; sonst bleibt die Datei weg und `dienst_fehler` nennt das.
Die Befehlszeile liest die Schnellprüfung direkt vom Prozess (`NtQueryInformationProcess`, Messung 2026-12-30:
0,12 ms); ist sie nicht lesbar, folgt die Abfrage. Auch eine unerwartete Ausnahme steht als `dienst_fehler` im
Protokoll.

**Protokoll** (`herzschlag_runner.jsonl`, nur bei Anlass): `dienst_gestartet`, `dienst_ersetzt` (Grund
„Dienst mit fremder Einstellung ersetzt“ bzw. „… geaenderter Einstellung …“), `dienst_fehler` mit Grund.
**Ohne `LANGFUSE_BASE_URL`** sendet ein neuer Dienst an den Vorgabewert aus der Einstellung. Würde ein laufender Dienst
ersetzt, wird vorher gemessen: Der Vorgabewert wird aus der Einstellungsdatei gelesen und per TCP geprüft
(`ERREICHBAR_TIMEOUT` 1 s). Antwortet dort jemand, wird ersetzt; antwortet niemand oder ist der Wert nicht lesbar,
ist das ein Hindernis vor dem Beenden (`dienst_fehler`, der alte läuft weiter). Belegt ist damit nur, dass dort ein
Empfänger lauscht. Beim Erststart ohne laufenden Dienst wird ohne Messung gestartet. In beiden Startfällen wird
`dienst_hinweis` geschrieben. Protokolliert wird nur der Name der Variable, nie
ihr Wert. Ein **relativer** `--config`-Pfad eines laufenden Dienstes gilt als fremde Einstellung.
Von Hand: `python scripts/otel_collector.py abgleichen` (Exit 0 Dienst passt oder wurde gestartet, sonst 1).

**Werte:** Prozess-Abfrage und `validate` je höchstens 30 s. Die Abfrage kostet rund 1,1 s (Messung
2026-12-30), deshalb nur bei Anlass.

**Grenzen:** Alter Code kann nach Absturz oder Neustart einen Dienst mit alter Einstellung starten; im
Normalfall ersetzt ihn der nächste Takt. Ein gesetztes `KS_MAIN_ROOT` verschiebt auch hier den Bezugsort der
Einstellung. Nicht belegt: Beenden eines Dienstes, den eine andere Sitzung oder Aufgabe gestartet hat, mit
echter Einstellung und Rückstau; Überleben des Dienstes nach Aufgaben-Ende.
