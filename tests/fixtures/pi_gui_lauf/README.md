# Pi-GUI-Messlauf (Rezept)

Startet die installierte Desktop-App `pi-gui.exe` in einem eigenen, leeren Profil gegen einen lokalen Attrappen-Server und steuert sie per Chromium-Debug-Anschluss. Kein echter Anbieter, kein Schluessel. Es ist ein Messwerkzeug, kein Test der Pruefsuite.

Nicht anfassen: das Pi-Verzeichnis im Benutzerordner (`.pi`) und das Roaming-Verzeichnis `pi`; der Lauf nutzt eigene Ordner (`agentdir`, `userdata`). Nie `auth.json` oder andere Schluesseldateien oeffnen.

## Pfadlaenge (Falle)

Die App legt je Sitzung eine Datei `userdata\attachments\<ganzer Ordnerpfad, URL-codiert>:<id>.json.<pid>.<uuid>.tmp` an. Ist Basis-Ordner plus Ordnername zu lang (Gesamtpfad ueber 260 Zeichen), laeuft jede Sitzung lautlos ins Leere: Status "Working...", nie eine Modell-Anfrage, `lastError` zeigt `ENOENT ... attachments\...tmp`. Deshalb: **kurzer Basis-Ordner**, z. B. `%USERPROFILE%\pl`. Eine Junction hilft nicht (die App loest auf den echten Pfad auf).

## Umgebungsvariablen

| Name | Bedeutung | Vorgabe |
|---|---|---|
| `PI_LAUF_BASE` | Basis-Ordner des Laufs (Pflicht, kurz) | - |
| `PI_LAUF_MOCK_PORT` | Port der Attrappe | 18081 |
| `PI_LAUF_CDP_PORT` | Debug-Port der App, nur beim Start (danach steht er in `logs\port`, daraus lesen `cdp.js`/`act.js`) | 19222 |
| `PI_GUI_EXE` | Pfad der `pi-gui.exe` | `%LOCALAPPDATA%\Programs\@pi-guidesktop\pi-gui.exe` |

## Aufbau, Start, Steuerung (Reihenfolge)

Voraussetzungen: Node 22 oder neuer (globales `fetch` und `WebSocket`), `git`, `python` im PATH, installierte `pi-gui.exe`. Laeuft schon eine `pi-gui.exe` des Benutzers, in Ruhe lassen (der Lauf nutzt ein eigenes Profil, beide laufen nebeneinander).

**Der Basis-Ordner muss frisch sein** (nicht vorhanden oder leer): `setup.js` wiederholt sich nicht, ein zweiter Lauf im alten Ordner liefe auf alten Sitzungen und Dateien. `launch_app.js` bricht mit Exit 3 ab, wenn der Debug-Port belegt ist (andere Instanz); dann `PI_LAUF_CDP_PORT` aendern, nichts beenden.

**Shell: PowerShell. Arbeitsordner: Wurzel dieses Repos (der Ordner mit `tests`).** Alle Befehle setzen das voraus.

```powershell
# 1. Basis-Ordner (kurz!) und Kurzform
$env:PI_LAUF_BASE = "$env:USERPROFILE\pl"
$F = "tests\fixtures\pi_gui_lauf"
# 2. Test-Ordner bauen (ordnerA_set-a, ordnerB_set-b, ordnerC_plain, agentdir, userdata, mini_target.txt)
node "$F\setup.js"
# 3. Attrappe starten, Windows-PID merken, pruefen
$m = Start-Process node -ArgumentList "$F\mockserver.js" -PassThru -WindowStyle Hidden
$m.Id | Set-Content "$env:PI_LAUF_BASE\logs\mock.pid"; Start-Sleep 1
(Invoke-WebRequest http://127.0.0.1:18081/v1/models -UseBasicParsing).Content
# 4. App starten (schreibt logs\app.pid), warten, pruefen
node "$F\launch_app.js" "$env:PI_LAUF_BASE\ordnerA_set-a;$env:PI_LAUF_BASE\ordnerB_set-b"; if ($LASTEXITCODE -ne 0) { throw "launch_app.js abgebrochen (Exit $LASTEXITCODE)" }
Start-Sleep 12
node "$F\cdp.js" targets
# 5. Ein Lauf
node "$F\act.js" start A "[[S:plain]] hallo"; Start-Sleep 6; node "$F\act.js" state
```

Weiter mit `act.js` (`start`, `double`, `state`, `js`, `tx`, `shot`, `worktree`; Kopf der Datei). Die Attrappe waehlt ihr Skript per Tag `[[S:name]]` im Prompt (Liste in `rules.js`). Ein Fehler im Renderer (z. B. unbekanntes Modell in `startThread`) beendet `act.js` und `cdp.js` mit Exit ungleich 0 und zeigt den Text.

Besondere Messungen:

- **M5 (Ordner nach `git worktree remove`):** `node "$F\act.js" worktree` legt `ordnerD_wt` als Worktree des Test-Repos `ordnerA_set-a` an (nur dort). In die GUI aufnehmen: `node "$F\act.js" js "window.piApp.addWorkspacePath(String.raw``$env:PI_LAUF_BASE\ordnerD_wt``)"` (PowerShell: doppelter Backtick schuetzt die Zeichen im JS-Text; ersatzweise den Pfad ausgeschrieben einsetzen), Thread mit `act.js start D "[[S:plain]] x"`, dann `git -C "$env:PI_LAUF_BASE\ordnerA_set-a" worktree remove --force "$env:PI_LAUF_BASE\ordnerD_wt"` und beobachten (`act.js state`, `act.js shot`).
- **M1/M9 (Register):** Die Sitzungs-ID des Mini (Ausgabe von `act.js start A ...`) ohne Zeilenumbruch in `$env:PI_LAUF_BASE\mini_target.txt` schreiben (`setup.js` legt die Datei mit `none` an), danach `act.js start B "[[S:plain]] x"`.
- **M6 (`ctx.ui.notify`):** `act.js start A "[[S:parentM6]] x"`; die Erweiterung ruft `ctx.ui.notify("TOAST-MESSTEXT-M6")`. Sichtbar ist es als Zeile im Thread-Verlauf (Element `.timeline-activity__label`), nicht als Pop-up; per CDP-Abfrage des DOM pruefen, `probe_log.jsonl` (`probe_notify_result`) zeigt den gesendeten Text.
- **M7 (unbekanntes Modell):** `act.js start A "[[S:plain]] x" nope` bricht mit Exit 1 und `Unknown model mock:nope` ab; danach `act.js state` (keine neue Sitzung) und `requests.jsonl` (keine neue Anfrage) ansehen.
- **M2 mit per-repo:** nicht aus dem Rezept allein wiederholbar; der Schalter wird von Hand gesetzt: `act.js js "window.piApp.setModelSettingsScopeMode('per-repo')"` und `{"defaultProvider":"mock","defaultModel":"mock-b"}` nach `ordnerB_set-b\.pi\settings.json`. `double` nutzt trotzdem fest `mock-a`, prueft also den per-repo-Standard nicht.
- **M2:** `node "$F\act.js" double 6 "[[S:plain]]@@"` (je Durchgang A und B im selben Takt; `@@` wird je Thread ersetzt). Alle Threads nutzen fest `mock-a`.

Protokolle: in `$env:PI_LAUF_BASE\logs\` liegen `requests.jsonl` (jede Anfrage komplett inkl. Systemprompt), `server.log` (UTC, auch "connection closed; response ended=true/false") und `app_stdout.txt`; in der **Basis-Wurzel** `$env:PI_LAUF_BASE` liegen `probe_log.jsonl` und `reg_log.jsonl` (Erweiterungen im App-Prozess) sowie `mini_target.txt`.

## Aufraeumen

Beenden nur mit eigenen PIDs (PowerShell):

```powershell
taskkill /PID (Get-Content "$env:PI_LAUF_BASE\logs\app.pid") /T /F
Stop-Process -Id (Get-Content "$env:PI_LAUF_BASE\logs\mock.pid")
Remove-Item "$env:PI_LAUF_BASE\logs\port" -ErrorAction SilentlyContinue
```

Danach den Basis-Ordner loeschen (liegt ausserhalb des Repos). Nichts davon beruehrt das Repo.

## Grenzen / bekannte Fallen

- `cdp.js shot` braucht ein sichtbares Fenster; es setzt `bringToFront` und bricht nach 15 s ab.
- Ein leeres `userdata` genuegt; `attachments` legt die App selbst an.
- Zeitplan-Aufgaben: `userdata\scheduled-tasks.json` wird nur beim Start gelesen; ein einziger fehlerhafter Eintrag legt den ganzen Zeitplan still.
- Die Attrappe meldet Token selbst (`promptTokens` in `rules.js`), die Kontext-Anzeige zeigt diese Werte.
- Erweiterungs-Dateien (`probe_ext.js`, `reg_ext.js`) werden im App-Prozess zwischengespeichert: eine Aenderung wirkt erst nach App-Neustart, auch fuer neue Sitzungen.
