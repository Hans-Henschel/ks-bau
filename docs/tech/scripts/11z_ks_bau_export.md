# Probe-Export — `scripts/ks_bau_export.py`

W-KSBAU-3.2, Ticket #3545. Eingabe: versionierte Dateimenge einer Revision und `config/ks_bau_sortierung.json` aus dem Arbeitsbaum (wie beim Sortierwerkzeug). Konsumenten: Probe/Abnahme und Trefferklärung 3.3; keine automatische Übergabe oder Bereinigung. Abhängigkeiten: Stdlib, Git, gitleaks (belegt mit 8.30.1), `ks_bau_sortierung.py`, `start_hilfe.py`. Hooks, Settings und Regeln werden nicht geändert.

## Zweck

Baut genau den Produkt-Satz in einem neuen/ leeren Ordner, ohne Quell-Historie. Beide gitleaks-Modi und eine unabhängige Benutzerpfad-Suche verhindern eine stille Freigabe mit Befunden. Ein Export mit Exit 1 bleibt ausdrücklich zur Untersuchung liegen; er ist keine Freigabe für W-KSBAU-5.

## Aufruf / Dry-run

```sh
python scripts/ks_bau_export.py export --ziel _runtime/w3/export_32 --bericht _runtime/w3/export_32.json
python scripts/ks_bau_export.py export --ziel <neuer-ordner> --revision HEAD --erwartet 1375 --scanner <gitleaks-pfad>
```

Kein Dry-run: der Befehl erzeugt einen Probe-Export, keine Veröffentlichung. `--revision` ist standardmäßig HEAD und wird einmal zu einer Commit-ID aufgelöst. Die Regeln müssen zu dieser Revision passen. `--erwartet` ist optional; ohne Parameter ist allein die aktuelle Produkt-Liste maßgeblich (keine fest verdrahtete historische Zahl 1.309). Der Bericht nennt die optionale Erwartung und die tatsächliche/listenbasierte Dateizahl getrennt.

Quelle ist die Git-Wurzel des CWD. Ziel muss fehlen oder leer sein; nie Quell-Wurzel oder deren Vorfahr. Innerhalb der Quelle sind ausschließlich Ziele unter `_runtime/` erlaubt, außerhalb der Quelle auch andere neue/leere Ordner. Diese Schranken gelten nach Auflösung der Pfade; ein Ziel-Symlink wird abgelehnt. Berichte liegen standardmäßig in `<ziel>/.git/ks-bau-export/bericht.json`; `--bericht` darf nach Quell-`_runtime/` oder Ziel-`.git/` zeigen, aber niemals in den Ziel-Arbeitsbaum (auch nicht bei einem Ziel unter `_runtime/`), damit keine Bericht-Datei den Produkt-Satz verschmutzt und nichts anderes im Quellbaum beschrieben wird. Ein vorhandener expliziter Bericht wird ersetzt; das Ziel selbst wird niemals geleert. Fehlender Scanner ist ein Fehler, kein Fallback.

## Ablauf / Ausgabe

1. Sortier-Modul direkt importieren, vollständige Dateiliste mit `pruefen()` kontrollieren und Produkt-Seite bilden. Zusätzliche feste Export-Schranken gegen jeden `_archive`-Pfad, lokale Claude-Settings und `.git`.
2. `git archive` pro Stück einzeln entpacken; Literal-Pfade bewahren Umlaute und Sonderzeichen. Stückgröße **150**, Quelle: erfolgreicher Lauf 3.1a; zusätzlich **24.000 UTF-16-Zeichen** Pfadbudget mit Reserve zur Windows-CreateProcess-Grenze 32.767 (Microsoft). Konsequenz: bei vielen oder langen Pfaden mehrere getrennte Archive statt Kommandozeilen-Überlauf. Ein zu langer Einzelpfad endet laut als Werkzeugfehler. Keine Tar-Strom-Verkettung. Nur reguläre Listendateien werden geschrieben; Links/Sonderdateien werden laut abgelehnt, nicht verfolgt.
3. Nur im Export die `.gitleaksignore` auf Fingerprints tatsächlich exportierter Pfade filtern (Form `[commit:]datei:regel:zeile`). Direkt vorangestellte Kommentarblöcke bleiben bei ihren Einträgen; ausgeschlossene Einträge und deren Kommentare entfallen. Die Werkstatt-Datei bleibt unverändert, es werden keine Freigaben ergänzt. Danach tatsächliche Dateimenge exakt gegen Liste prüfen (auch `export-ignore` darf keine Datei still verschwinden lassen). `git init -b main`, explizites `git add -f` nach Liste, genau ein Commit. Identität mit `-c user.name=ks-bau-export -c user.email=ks-bau-export@invalid` und ausdrücklich gesetzten `GIT_AUTHOR_NAME`/`GIT_COMMITTER_NAME` (`ks-bau-export`) sowie `GIT_AUTHOR_EMAIL`/`GIT_COMMITTER_EMAIL` (`ks-bau-export@invalid`) nur in der Kindprozess-Umgebung des Commit-Aufrufs; geerbte Runner-Werte werden dort überschrieben, die Elternprozess-Umgebung bleibt unverändert; Commit-Signatur und fremde Commit-Hooks sind für diesen Wegwerf-Commit deaktiviert, keine globale Git-Konfiguration wird geschrieben.
4. gitleaks `dir .` und `git .` aus dem Ziel-CWD mit `--redact --report-format json --report-path ...`. Die explizit relative Quelle `.` bewahrt repo-relative Fingerprints auch im `dir`-Modus. Damit gilt die `.gitleaksignore` des Exports, nicht diejenige der Werkstatt. Rohberichte liegen in Ziel-`.git/ks-bau-export/{dir,git}.json`, nicht im Produkt oder im Commit. Exit und JSON-Trefferzahl müssen zusammenpassen. Terminal und Gesamtbericht übernehmen nur Regel-ID, Datei und Zeile, nie Secret/Match/Inhalt oder rohe Scanner-Logs.
5. Benutzerpfade in den exportierten Dateien suchen: `C:\Users\Name`, `C:/Users/Name`, `/c/Users/Name`, `/home/Name` (Laufwerksbuchstaben allgemein, Groß-/Kleinschreibung unabhängig). Ausgabe nur Datei, Zeile und Pfadstück bis zum Benutzernamen. Platzhalter in `<...>`, `{...}`, Variablen mit `$`/`%` sowie generische Namen (`Name`, `username`, `user`, `Benutzer`, `Benutzername`, `Nutzer`, `Nutzername`) sind ausgenommen. Backticks und Tabellenstriche begrenzen den Namen; Markdown-Code mit Platzhaltern bleibt damit ohne Befund, während echte Namen weiterhin gefunden werden. Keine Inhaltszeilen ausgeben; `.git` wird nicht durchsucht. UTF-8 wird streng gelesen: nicht lesbare Dateien (auch UTF-16/32 mit BOM) werden unter `nicht_utf8_dateien` und als Befund mit Exit 1 gemeldet. Dateien mit NUL-Byte werden als nicht durchsuchbare Binärdateien gezählt (`binaerdateien`) und ebenfalls mit Exit 1 gemeldet; keine still grüne Suchlücke.
6. JSON-Bericht und Kurztext: tatsächliche/listenbasierte Dateizahl, Commit-Zahl, Treffer pro Scanner, Benutzerpfade, Befunde und Dauer pro Schritt. Jeder Schritt meldet Start/Ende, jedes Archiv-Stück seinen Fortschritt. **Keine Zeitgrenze**, keine automatische Wiederholung, kein Trefferdeckel und kein Ersatzscanner. Dauer ist eine Messung, keine Abschaltbedingung.

## Exit-Codes

- **0:** Dateimenge/optionale Erwartung stimmen, ein Commit, beide Scanner und Benutzerpfad-Suche ohne Treffer.
- **1:** ungeklärte Scanner-Treffer, Benutzerpfade, nicht als UTF-8 durchsuchbare Dateien/Binärdateien, falsche Dateimenge/-zahl oder Commit-Zahl. Bericht und Export bleiben liegen.
- **2:** Aufruf-/Werkzeugfehler, unter anderem fehlender Scanner, nicht leeres Ziel, unsaubere Sortierprüfung, Git-Fehler, Link im Archiv, ungültiger `.gitleaksignore`-Fingerprint, ungültiger/fehlender Scanner-Bericht. Kein sauberer Abschlussbericht wird behauptet; ein teilweise erzeugtes Ziel bleibt liegen und darf nicht erneut als leer gelten.

## Risiko / Rückweg

Liest den Produkt-Satz inklusive zu prüfender Inhalte; keine Schlüsseldateien außerhalb dieses Satzes. Es werden keine Quell-Dateien, lokalen Settings, Ignore-Fingerprints oder Quell-Commits verändert. Berichte mit Dateinamen und Benutzerpfaden sind lokale Prüfartefakte, keine Nachricht nach außen. Der Scanner ist eine ausführbare Abhängigkeit und muss vertrauenswürdig sein. Neu-Init verhindert Alt-Historie, beweist aber keine Geheimnisfreiheit des Inhalts.

Rückweg: Ziel zur Untersuchung behalten oder nach gesondertem Löschungs-Go entfernen; für einen weiteren Lauf einen neuen leeren Zielordner wählen. Keine automatische Löschung. Trefferklärung/Allowlist und Benutzerpfad-Bereinigung bleiben Etappe 3.3.

## Tests / Grenzen

```sh
python -m pyflakes scripts/ks_bau_export.py tests/test_ks_bau_export.py scripts/ks_bau_sortierung.py tests/test_ks_bau_sortierung.py
python -m pytest tests/test_ks_bau_export.py tests/test_ks_bau_sortierung.py --durations=10 -q
```

Wegwerf-Mini-Repos mit echtem Git und Fake-Scanner als Programm; sämtliche Kindprozesse im Test sind begrenzt (120 s, Testbau H6), nicht im Produkt. Die Tests tragen die begründete Marke `schwer`. Fängt: exakte Dateimenge, feste Ausschlüsse, ein frischer Commit, beide Scanner-Modi, sichere Treffer-Ausgabe, Benutzerpfade/Platzhalter, fehlenden Scanner, nicht leeres Ziel, Stückelung, Umlaut, Erwartungsfehler, `export-ignore`-Verlust und Git-Fehler. Zusätzliche Regressionen prüfen die repo-relative Scanner-Quelle, Markdown-Platzhalter und den Selbstscan der Regex, MSYS-Laufwerk d, Ziel-/Bericht-Schranken samt erlaubtem `_runtime`-Ziel sowie Werkzeug-Exit, fehlendes/kaputtes JSON, fehlende Pflichtfelder und Exit-Trefferzahl-Widerspruch. `test_liste_schreibt_lf` prüft echte Ausgabe-Bytes mit simulierter Windows-Zeilenumsetzung (auf Altstand rot).

Fängt nicht: Erkennungsqualität des echten gitleaks, förmliche Klärung echter Produkt-Treffer, Lauffähigkeit aller exportierten Konsumenten oder beliebige Plattform-/Dateisystemeffekte. Ein erfolgreicher Fake-Scan ist keine Produkt-Freigabe. Audit und Landung bleiben beim Delegator.
