# Orts-Liste — `scripts/orte.py`

W-A, Ticket #5427. Eingaben: `config/orte.json` (Produkt: Zwecke, Zone `<Ort>`) und `orte_rechner.json` (Werkstatt: Laufwerke dieses Rechners) in der rechnerweiten Ablage (`%LOCALAPPDATA%/ks-bau`, ohne `LOCALAPPDATA` `~/.cache/ks-bau`, umstellbar mit `KS_ABLAGE_ORDNER`), je Rechner einmal; eine Datei dieses Namens neben `orte.json` zählt nicht. Konsumenten: `scripts/ks_ort_abgleich.py` (Vorgabe-Ziel). Hooks und Settings: nicht betroffen. Dieser Katalogtext ist wie die Nachbarblätter eine eigene Datei.

## Zweck

Laien-Ebene: Eine Liste sagt, was auf den Laufwerken ganz oben liegen darf und wohin Temp-, Test-, Mess-, Sicherungs- und erzeugte Dateien gehören. Alles unterhalb eines erlaubten Ordners ist frei. Nichts wird gesperrt.

## Aufruf / Dry-run

```sh
python scripts/orte.py zeigen
python scripts/orte.py text
python scripts/orte.py grund "<pfad>" "<Grund>"
python scripts/orte.py aufgehalten "<was>"
```

`zeigen` und `text` lesen nur. `grund` und `aufgehalten` hängen eine Zeile an `orte_protokoll.jsonl` in der rechnerweiten Ablage (`ablage_zustand`, umstellbar mit `KS_ABLAGE_ORDNER`).

## Liste

Zone: `{"pfad", "eintraege": [{"name", "grund"}]}`; `name` ist ein `fnmatch`-Muster ohne Groß/Klein, `grund` ist Pflicht. `%TEMP%` und `<Ort>` löst der Leser auf, `KS_ORT_<ZWECK>` übersteuert einen Zweck. Gleiche Zonen-Pfade von `orte.json` und der Rechner-Liste werden zusammengelegt, `zwecke` der Rechner-Liste überschreiben; das gilt auch, wenn `laden` einen ausdrücklichen `orte.json`-Pfad bekommt. Fehlt die Rechner-Liste, gelten nur die Zonen aus `orte.json`: `laden` setzt `rechner_fehlt` (voller erwarteter Pfad) und schreibt je Prozess und Pfad einmal eine `ACHTUNG`-Zeile nach stderr; dieselbe Zeile steht in `text` als zweite und in `zeigen` als erste Zeile. Ist am Platz etwas, das sich nicht als gültige Liste lesen lässt, gibt es `OrteFehler`. `text` (`start_text`, damit auch der Start-Hook) gibt bei einer kaputten Liste statt des Abbruchs genau eine Zeile `ACHTUNG Orts-Liste: <Fehlertext>. Bis zur Reparatur gibt es keine Orts-Hinweise.` aus. Liegt ein Zweck auf einem fehlenden Laufwerk, gibt es keinen Ersatz: `OrteFehler` nennt Zweck, Pfad und Variable. Eine Zone ohne Laufwerk wird übersprungen. Ohne passende Zone gilt auf vorhandenen Laufwerken und im Benutzerordner die Grundregel: ganz oben nichts Neues. Ein vorhandener oberster Eintrag (auch ein Link) und alles darunter bleiben frei; im Benutzerordner bleiben außerdem Namen mit führendem Punkt frei. Wurzel und Benutzerordner selbst, UNC-Pfade und fehlende Laufwerke liefern kein Urteil. Die Grundregel fügt der Zonen-Liste nichts hinzu.

Die Meldung bei fehlender Rechner-Liste lautet: `ACHTUNG Orts-Liste: Rechner-Liste fehlt, erwartet <pfad>. Es gelten nur die Zonen aus config/orte.json; auf den Laufwerken und im Benutzerordner gilt sonst nur die Grundregel: ganz oben nichts Neues.` Liegt die Produkt-Zone `<Ort>` selbst auf einer Laufwerkswurzel oder im Benutzerordner, gilt für nicht gelistete Einträge ebenfalls die Grundregel, aber nur bei `rechner_fehlt`. Mit Rechner-Liste oder bei einer tieferen Zone bleibt das bisherige Urteil bestehen; gelistete Einträge gehen immer vor.

**Rechner-Liste anlegen:** Datei `orte_rechner.json` in den oben genannten Ablage-Ordner legen (den vollen Pfad nennt die `ACHTUNG`-Zeile), Form wie `config/orte.json`, etwa `{"version": 1, "zwecke": {}, "zonen": [{"pfad": "D:/", "eintraege": [{"name": "beispiel_ordner", "grund": "Beispiel"}]}]}`; danach zeigt `python scripts/orte.py zeigen` keine `ACHTUNG`-Zeile mehr. Die Datei bleibt auf dem Rechner und wird nicht versioniert.

## Funktionen

`laden` · `zonen(liste=None, *, ort=None)` (je erreichbarer Zone `(aufgelöster Pfad, Einträge)`, gleiche Orte zusammengelegt, `liste=None` heißt `laden()`, `OrteFehler` ohne `<Ort>`; ein Aufruf mit einer Liste merkt darin unter `_aufgeloeste_zonen` je rohem Zonen-Pfad den aufgelösten Pfad oder `None` für „nicht erreichbar“; ein weiterer Aufruf mit derselben Liste und ohne `ort` nimmt diese Auflösung, ohne `<Ort>` erneut aufzulösen, liest die Einträge aber bei jedem Aufruf frisch aus der Liste, auch nachträglich ergänzte Einträge und neue Zonen) · `zweck_ordner` · `beurteile(pfad, *, liste=None)` (reicht `liste` an `zonen` weiter und nutzt so die schon aufgelösten Zonen; `None` heißt frei, sonst `{zone, name, gelistet, grund, existiert}`; ein Grundregel-Urteil enthält zusätzlich `allgemein: True`, `gelistet: False`, `grund: None`, `existiert: False`; `zone` ist dann der Benutzerordner oder die Laufwerkswurzel und `name` der erste Pfadteil darunter; `<Ort>` nicht bestimmbar bleibt wie bisher frei mit Fehler-Vermerk) · `form_befund` · `protokoll_schreiben` (gibt `True` zurück, wenn die Zeile geschrieben wurde, sonst `False`; ein Ausfall wird gemeldet und bricht nichts ab) · `protokoll_lesen` · `start_text` (höchstens 15 Zeilen, Kürzung sichtbar; beginnt der `grund` eines Eintrags mit „abgelöst, nicht benutzen“, steht das in Klammern hinter dem Namen in „Oben in …“) · `angelegte_ziele` (nur, was ein Aufruf anlegt; bei Bash auch die Klebeform verlorener Backslashes). Die Bestimmung von `<Ort>` blendet `KS_MAIN_ROOT` und `MAIN_ROOT` aus der Umgebung aus (`wurzeln.systemorte(env=…)` ohne diese zwei Namen); der Ort hängt laut `systemorte()` nicht daran, und diese Pfade werden für die Orts-Frage nie abgefragt.

`form_stellen(befehl, werkzeug, cwd=None)` → Liste aller Pfad-Fehlformen, gleiche Pfade einmal, je `{"regel", "pfad", "oben"}`. Reihenfolge: erst die Shell-Ziele in der Reihenfolge des Befehls, über beide Regeln hinweg (ein Durchlauf), danach die Pfade aus Programm-Code. Die Regel `laufwerk-als-ordner` für Pfade der Form `/x/…` gilt nur unter Windows (`os.name == "nt"`, abgefragt über `_ist_windows()`), bei Datei-Werkzeugen, Shell-Zielen und Programm-Code; `D:/d/…` bleibt überall. `oben` ist der oberste Eintrag als wörtlicher Pfad (Laufwerk plus erster Ordner, etwa `D:/w`), auch wenn der Rest nicht auflösbar ist (`D:/w/$NAME`, `D:/w/{a,b}`); `None`, wenn er sich nicht bestimmen lässt. Pfade aus Programm-Code werden wie von Python auf Windows gegen den Arbeitsordner an der Stelle des Programms aufgelöst (`/d/neu` mit `cwd` auf D: → `D:\d\neu`, über `_anfuegen()`; `cd C:/work && python -c …` → `C:\d\neu`); ohne Basis bleibt der rohe Pfad. Feste Pfadteile werden mit `ntpath.join` (Windows-Regeln) zusammengesetzt: `os.path.join('', 'd/neu')` bleibt still, `os.path.join('D:/basis', '/d/neu')` ergibt `D:/d/neu`. Der Interpreter zählt an jeder Stelle des Befehls (wie auf `origin/main`), außer der Befehl (nach `befehlswort()`) läuft woanders: `docker`, `podman`, `kubectl`, `ssh`, `wsl` und was `_FERN` nennt (`rsync`, `scp`, `sftp`) bleiben still; `uv run python -c …`, `timeout 5 python -c …` und `timeout -s KILL 5 python -c …` zählen. `form_stelle(befehl, werkzeug, cwd=None)` ist der erste Eintrag oder `None` (Schlüssel `regel` und `pfad` wie bisher); `form_befund` ruft sie und gibt nur `regel` zurück.

Der beanstandete Pfad ist bei Zielen aufgelöst wie in `angelegte_ziele()`, sonst das rohe Ziel ohne interne Marken — nicht auflösbare Teile bleiben lesbar, etwa `{a,b}` oder `${}`. Bei Shell-Zielen gilt das Bash-Merkmal des einzelnen Ziels (`ziel_bash`), nicht das äußere Werkzeug (PowerShell mit `bash -c …` schreibt richtig nach `D:`). Bei Programm-Code zählt nur ein Pfad aus einem schreibenden Aufruf selbst; der Laufwerks-Ordner selbst (`/d`, `D:/d` ohne Rest) zählt ebenfalls, relative Texte wie `d` nicht. Python (`python`/`py` mit `-c`) wird mit `ast.parse` zerlegt (`ast` erst dann geladen); schreibend sind `makedirs`, `mkdir`, `open(…)` mit Modus `w`/`a`/`x` (Position oder `mode=`) und `<Path-Ausdruck>.write_text|write_bytes|mkdir|touch|open('w')`. Vor `ast.parse` werden Shell-Platzhalter (`$NAME`, `${…}`, `$(…)` samt interner Marken) in einem linearen Schritt außerhalb von Python-Texten durch einen neutralen Namen ersetzt; ein Pfad-Text, der selbst einen Platzhalter enthält, gilt wie ein unbekannter Teil, und ein Platzhalter mitten im Ordnernamen macht den ganzen Namen unbekannt: fester Anfang ist nur der Teil bis zum letzten `/` vor dem Platzhalter (`os.makedirs('D:/w$VER/out')` bleibt still, `.parent` auf `/d/neu/a$X` ergibt `/d/neu`). Der Pfad ist der erste Parameter (Position, `name=`, `path=`, `file=`) bzw. der Path-Ausdruck, und wird nur gelesen, wenn er als Text feststeht: Text-Konstante, `os.path.join(…)`/`Path(…)` und `/`-Verknüpfung, deren erster Teil eine Text-Konstante ist, sowie `.parent` darauf; Variable, f-Text mit Werten und nicht zerlegbarer Code liefern nichts. Node-Code (`node -e`/`--eval`) wird nicht erkannt und bleibt still. Ein Lesepfad davor oder ein relativer Schreibpfad ist keine Fehlform.

Die private `_grundregel(voll)` entscheidet im Leser, nicht im Hook: so erhalten alle Konsumenten dasselbe Urteil. `zonen()`, `laden()`, `_datei()` und die Konfiguration werden dadurch nicht erweitert. Der Tagesbericht liest weiterhin nur echte Zonen; der Hinweis-Hook schreibt für `allgemein` keine Warnungs-Zeile. Zusätzliche Last: höchstens zwei Dateisystem-Abfragen (`isdir` der Wurzel, `lexists` des obersten Eintrags), nur ohne passende Zone bzw. im genannten `rechner_fehlt`-Zusatzfall; kein eigener Prozess und kein Zwischenspeicher. Quelle für die Laufwerks-Abfrage (höchstens 1 ms): `11y_orte_hinweis.md`, „Rechnerlast/Zeit“; schlafende Platten bleiben ungemessen.

## Schreib-Ziele im Shell-Befehl

Der Leser zerlegt den Befehl selbst (Anführung, Escapes, Kommentare, Heredoc mit vorhandenem Endzeichen, Here-Strings, Rechnungen, Unter-Shells, Schlüsselwörter; Funktions-Rümpfe liefern nichts). Die Ziele bestimmt eine kleine Erlaubt-Tabelle; aus `_shell_write_scan.py` kommen nur Namens-Mengen (Hüllen, Shell-Programme, für `form_befund` die Schreiber). Grundsatz: lieber kein Ziel als ein erfundenes.

| Shell | Befehle |
|---|---|
| Bash | `mkdir`, `touch`, `cp`, `mv`, `tee`; Kurz-Bündel (`-pm 755`) werden aufgelöst |
| PowerShell | `New-Item`/`ni`, `mkdir`/`md`, `Copy-Item`, `Move-Item`, `Rename-Item`, `Set-Content`, `Add-Content`, `Out-File`, `Tee-Object`, `Export-Csv` mit üblichen Kurznamen, gemeinsamen Schaltern und eindeutigen Präfixen |
| `cmd /c` | `mkdir`/`md` ohne Schalter |

Umleitungen (`>`, `>>`) zählen für jeden Befehl. Ein Befehl außerhalb der Tabelle oder ein dort nicht genannter Schalter liefert für diesen Befehl nichts. Beim Kopieren oder Verschieben in einen Ordner zählt `<Ordner>/<Quell-Name>`. `Copy-Item`/`Move-Item` ohne `-Destination` legen in den aktuellen Ordner (nur bei sicher bekannter Quelle; liegt sie schon dort, entsteht nichts). Fehlt der genannte Ziel-Ordner, gilt das an der Shell gemessene Verhalten: Bash legt ihn nur beim Kopieren oder Verschieben eines einzelnen Ordners an, PowerShell legt `<Ziel>` selbst an (nicht beim Kopieren einer Datei nach `<Ziel>/`). Bei `Write`/`Edit` gilt der Pfad wörtlich.

Gemeldet, obwohl nichts Neues entsteht (bewusst offen, je an der Shell nachgestellt):

- Das Ziel gibt es schon (`mkdir zone`, `touch datei`, `tee zone`, `Set-Content zone`): es wird genannt; ob es neu ist, sagt `existiert` aus `beurteile`
- Eine Voraussetzung fehlt und der Befehl scheitert (Eltern-Ordner bei `mkdir fehlt/neu`, `touch`, `tee`, `New-Item`, `Set-Content`, `Out-File`, `Export-Csv`; Quelle bei `cp`, `Rename-Item`; Ordner bei `cp -t`): geprüft wird nicht, weil beides erst im selben Befehl entstehen kann
- `Out-File -Path` gilt nur in PowerShell 7; Windows PowerShell 5.1 weist den Namen ab

Bewusst nicht erkannt (der Tagesbericht findet solche Einträge am nächsten Tag; die Erkennung in Programm-Code ist ein Hinweis nach bestem Wissen, was sie nicht erkennt, findet der Tagesbericht):

- Herunterlader (`curl`, `wget`, `Invoke-WebRequest`), Archive (`tar`, `zip`, `Compress-Archive`), `install`, `rsync`, `dd`
- seltene Schalter (`cp --parents`, `--backup`), Funktions-Rümpfe, `eval`
- Pfade mit Variable, `$(…)`, Muster (`*`, `?`, `{a,b}`), PowerShell-Provider (`HKCU:`, `env:`) oder nach einem nicht bestimmbaren Ordnerwechsel
- Bash-Feld-Zuweisungen (`x=(…)`, samt `$(…)` darin) und PowerShell-Splatting (`@p`)
- Text, dessen Ausführung nicht sicher ist: PowerShell-`{ … }` außer hinter `if`/`else`/`elseif`/`foreach`/`for`/`while`/`do`/`try`/`catch`/`finally`/`switch`, `&`, `.`, `ForEach-Object`/`%`; Kind-Shell außer `bash`/`sh` mit `-c`, `-lc`, `-l -c` (sowie PowerShell und `cmd /c`); `command -v`/`-V`
- relative Ziele nach einem Block, der den Ordner vielleicht gewechselt hat (`if`, Schleife, `case`); absolute zählen weiter
- unvollständige Anführung oder Klammer: der ganze Befehl liefert nichts
- `Copy-Item`/`Move-Item` hinter einer Pipe ohne `-Destination`; Quellen aus der Pipe auch mit `-Destination`
- Eingaben aus Pipe, `xargs`, `find -exec`, Skript-Dateien, Programm-Code und .NET-Aufrufe (im Programm-Code ist ein Schreib-Aufruf mit Pfad in einer Variablen nicht erkennbar)
- was `git` oder ein gestartetes Programm selbst anlegt
- Node-Code (`node -e`/`--eval`) und andere Programmsprachen außer Python (`python`/`py` mit `-c`)
- `cd` hinter `&&`/`||` gilt als ausgeführt
- `cp <quellordner>/. <ziel>` (Inhalt-Kopie): die kopierten Einträge werden nicht genannt, höchstens der Zielordner
- PowerShell-Werte, die mit `-` beginnen oder ein Ausdruck mit Anhang sind (`Add-Content D:\x.md "- Punkt"`, `Set-Content D:\x (Get-Date).Year`)
- Bash-Eingabe-Umleitungen auf Kanäle (`<&-`, `<&3`), etwa an `cd` oder einem Block: der Ordner danach kann falsch zugeordnet sein
- Läuft der Aufruf schon und ist das Ziel inzwischen ein Ordner, meldet Kopieren oder Verschieben `<Ziel>/<Quell-Name>` (oberster Eintrag bleibt gleich)

In Bash gilt ein `cd` in einer Schleife oder einem Block, der in einer Pipe oder im Hintergrund läuft, nur darin; ebenso in einer `a && b &`-Kette.

`form_befund` prüft von schreibenden Befehlen außerhalb der Tabelle nur eindeutig verlorene Pfade: `C:Users…AppData…` oder in Bash einen auf diesem Rechner vorhandenen Laufwerksbuchstaben, der weder Wert eines Anmelde-Schalters (`-u`, `--user`) noch `host:pfad` (`rsync`, `scp`, `sftp`) ist. Git-Bash-Pfade in Programm-Code werden nur im Python-Text hinter `-c` gesucht (auch mitten im Befehl, etwa `uv run python -c`, nicht bei Befehlen, die woanders laufen, etwa `docker` oder `ssh`), und nur, wenn der Pfad im schreibenden Aufruf selbst steht. Grenze: nicht erkannt werden ein Schreib-Aufruf mit Pfad in einer Variablen oder einem berechneten Ausdruck (etwa `p = '/d/neu'; makedirs(p)`) sowie Schreibwege außerhalb der genannten Formen (andere Funktionen, `shutil`, fremde Programme). Bei einer Kind-Shell gilt das Bash-Merkmal ihres Ziels (`ziel_bash`), nicht das äußere Werkzeug.

## Exit-Codes

0 = ok · 1 = Vermerk nicht geschrieben · 2 = ungültige Liste oder Aufruf-Fehler.

## Risiko / Rollback

Niedrig: außer dem Protokoll und `zweck_ordner(..., anlegen=True)` wird nichts geschrieben. Rückweg: Commit zurücknehmen. Grenze: Was ein gestartetes Programm selbst schreibt, sieht `angelegte_ziele` nicht.

## Beispiel

`python scripts/orte.py grund "D:/neu" "Zwischenablage für einen Messlauf"` · Tests: `python -m pytest -q tests/test_orte.py tests/test_orte_werkstatt.py tests/test_orte_beispiele.py`
