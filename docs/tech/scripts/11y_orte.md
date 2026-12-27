# Orts-Liste — `scripts/orte.py`

W-A, Ticket #5427. Eingaben: `config/orte.json` (Produkt: Zwecke, Zone `<Ort>`) und daneben, falls vorhanden, `config/orte_rechner.json` (Werkstatt: Laufwerke dieses Rechners). Konsumenten: `scripts/ks_ort_abgleich.py` (Vorgabe-Ziel). Hooks und Settings: nicht betroffen. Dieser Katalogtext ist wie die Nachbarblätter eine eigene Datei.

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

Zone: `{"pfad", "eintraege": [{"name", "grund"}]}`; `name` ist ein `fnmatch`-Muster ohne Groß/Klein, `grund` ist Pflicht. `%TEMP%` und `<Ort>` löst der Leser auf, `KS_ORT_<ZWECK>` übersteuert einen Zweck. Gleiche Zonen-Pfade beider Dateien werden zusammengelegt, `zwecke` überschreiben. Liegt ein Zweck auf einem fehlenden Laufwerk, gibt es keinen Ersatz: `OrteFehler` nennt Zweck, Pfad und Variable. Eine Zone ohne Laufwerk wird übersprungen; ein Laufwerk ohne Zone ist nicht geregelt.

## Funktionen

`laden` · `zonen(liste=None, *, ort=None)` (je erreichbarer Zone `(aufgelöster Pfad, Einträge)`, gleiche Orte zusammengelegt, `liste=None` heißt `laden()`, `OrteFehler` ohne `<Ort>`) · `zweck_ordner` · `beurteile` · `form_befund` · `protokoll_schreiben` · `protokoll_lesen` · `start_text` (höchstens 15 Zeilen, Kürzung sichtbar) · `angelegte_ziele` (nur, was ein Aufruf anlegt; bei Bash auch die Klebeform verlorener Backslashes).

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

Bewusst nicht erkannt (der Tagesbericht findet solche Einträge am nächsten Tag):

- Herunterlader (`curl`, `wget`, `Invoke-WebRequest`), Archive (`tar`, `zip`, `Compress-Archive`), `install`, `rsync`, `dd`
- seltene Schalter (`cp --parents`, `--backup`), Funktions-Rümpfe, `eval`
- Pfade mit Variable, `$(…)`, Muster (`*`, `?`, `{a,b}`), PowerShell-Provider (`HKCU:`, `env:`) oder nach einem nicht bestimmbaren Ordnerwechsel
- Bash-Feld-Zuweisungen (`x=(…)`, samt `$(…)` darin) und PowerShell-Splatting (`@p`)
- Text, dessen Ausführung nicht sicher ist: PowerShell-`{ … }` außer hinter `if`/`else`/`elseif`/`foreach`/`for`/`while`/`do`/`try`/`catch`/`finally`/`switch`, `&`, `.`, `ForEach-Object`/`%`; Kind-Shell außer `bash`/`sh` mit `-c`, `-lc`, `-l -c` (sowie PowerShell und `cmd /c`); `command -v`/`-V`
- relative Ziele nach einem Block, der den Ordner vielleicht gewechselt hat (`if`, Schleife, `case`); absolute zählen weiter
- unvollständige Anführung oder Klammer: der ganze Befehl liefert nichts
- `Copy-Item`/`Move-Item` hinter einer Pipe ohne `-Destination`; Quellen aus der Pipe auch mit `-Destination`
- Eingaben aus Pipe, `xargs`, `find -exec`, Skript-Dateien, Programm-Code und .NET-Aufrufe
- was `git` oder ein gestartetes Programm selbst anlegt
- `cd` hinter `&&`/`||` gilt als ausgeführt
- `cp <quellordner>/. <ziel>` (Inhalt-Kopie): die kopierten Einträge werden nicht genannt, höchstens der Zielordner
- PowerShell-Werte, die mit `-` beginnen oder ein Ausdruck mit Anhang sind (`Add-Content D:\x.md "- Punkt"`, `Set-Content D:\x (Get-Date).Year`)
- Bash-Eingabe-Umleitungen auf Kanäle (`<&-`, `<&3`), etwa an `cd` oder einem Block: der Ordner danach kann falsch zugeordnet sein
- Läuft der Aufruf schon und ist das Ziel inzwischen ein Ordner, meldet Kopieren oder Verschieben `<Ziel>/<Quell-Name>` (oberster Eintrag bleibt gleich)

In Bash gilt ein `cd` in einer Schleife oder einem Block, der in einer Pipe oder im Hintergrund läuft, nur darin; ebenso in einer `a && b &`-Kette.

`form_befund` prüft von schreibenden Befehlen außerhalb der Tabelle nur eindeutig verlorene Pfade: `C:Users…AppData…` oder in Bash einen auf diesem Rechner vorhandenen Laufwerksbuchstaben, der weder Wert eines Anmelde-Schalters (`-u`, `--user`) noch `host:pfad` (`rsync`, `scp`, `sftp`) ist. Git-Bash-Pfade in Programm-Code werden nur im Text hinter `-c`/`-e` gesucht. Bekannte Grenze: Text in einer Kind-Shell beurteilt `form_befund` nach den Regeln des äußeren Werkzeugs.

## Exit-Codes

0 = ok · 1 = Vermerk nicht geschrieben · 2 = ungültige Liste oder Aufruf-Fehler.

## Risiko / Rollback

Niedrig: außer dem Protokoll und `zweck_ordner(..., anlegen=True)` wird nichts geschrieben. Rückweg: Commit zurücknehmen. Grenze: Was ein gestartetes Programm selbst schreibt, sieht `angelegte_ziele` nicht.

## Beispiel

`python scripts/orte.py grund "D:/neu" "Zwischenablage für einen Messlauf"` · Tests: `python -m pytest -q tests/test_orte.py tests/test_orte_werkstatt.py tests/test_orte_beispiele.py`
