# Probe-Export — `scripts/ks_bau_export.py`

W-KSBAU-3.2, Ticket #3545. Eingabe: versionierte Dateimenge einer Revision und `config/ks_bau_sortierung.json` aus dem Arbeitsbaum (wie beim Sortierwerkzeug). Konsumenten: Probe/Abnahme und Trefferklärung 3.3; keine automatische Übergabe oder Bereinigung. Abhängigkeiten: Stdlib, Git, gitleaks (belegt mit 8.30.1), `ks_bau_sortierung.py`, `start_hilfe.py`. Hooks, Settings und Regeln werden nicht geändert. Eine Datei ohne Ausschluss und ohne Einzelzeile ist Produkt und geht mit in den Export (Sortiervertrag: `11y_ks_bau_sortierung.md`).

## Zweck

Baut genau den Produkt-Satz in einem neuen/ leeren Ordner, ohne Quell-Historie. Beide gitleaks-Modi und eine unabhängige Benutzerpfad-Suche verhindern eine stille Freigabe mit Befunden. Ein Export mit Exit 1 bleibt ausdrücklich zur Untersuchung liegen; er ist keine Freigabe für W-KSBAU-5.

## Weitergabe-Auszug

`python scripts/ks_bau_export.py auszug --ziel <neuer-oder-leerer-ordner>` liest den Arbeitsstand der Git-Wurzel und schreibt ausschließlich `scripts/ks_einrichten.ps1` bytegleich und `config/rechner_soll.json` mit `_zweck`, `_schema` und `schichten.grund`. Für das Ziel gelten dieselben Schranken wie bei `export` (siehe unten). Vor dem Schreiben durchsucht der Befehl beide Inhalte im Speicher ohne Beachtung von Groß-/Kleinschreibung; Folgen aus Schräg- und Rückstrichen werden als ein Schrägstrich behandelt, auch bei JSON-Escapes. Zusätzlich gelten die vorhandene Benutzerpfad-Erkennung samt allen Platzhalter-Ausnahmen (siehe Schritt 5) sowie Git-Bash-Schreibweisen der gelisteten Projektpfade. Exit **0**: fertig; **1**: Treffer mit Datei, Zeile und Begriff, nichts geschrieben; **2**: Aufruf- oder Dateifehler, insbesondere fehlende Quelle oder unzulässiges beziehungsweise nicht leeres Ziel. Bei Schreibfehlern entfernt der Lauf seine selbst angelegten Dateien und leeren Ordner; schlägt ein Aufräum-Schritt fehl, werden trotzdem alle übrigen eigenen Dateien und Ordner versucht. Gemeldet werden sowohl die Aufräum-Fehler als auch der ursprüngliche Schreibfehler. Ein nicht vorhandenes Ziel-Laufwerk wird als Dateifehler mit „Fehler:“ und Exit 2 gemeldet, ohne rekursive Endlosschleife. Grenze: Die Begriffssuche beweist weder allgemeine Geheimnisfreiheit noch die Lauffähigkeit auf fremdem Windows; diese prüft E5. Ohne den neuen Schalter `--neutral` bleibt das Verhalten von `export` unverändert.

## Aufruf / Dry-run

```sh
python scripts/ks_bau_export.py export --ziel _runtime/w3/export_32 --bericht _runtime/w3/export_32.json
python scripts/ks_bau_export.py export --ziel <neuer-ordner> --revision HEAD --erwartet 1375 --scanner <gitleaks-pfad>
```

Kein Dry-run: der Befehl erzeugt einen Probe-Export, keine Veröffentlichung. `--revision` ist standardmäßig HEAD und wird einmal zu einer Commit-ID aufgelöst. Die Regeln müssen zu dieser Revision passen. `--erwartet` ist optional; ohne Parameter ist allein die aktuelle Produkt-Liste maßgeblich (keine fest verdrahtete historische Zahl 1.309). Der Bericht nennt die optionale Erwartung und die tatsächliche/listenbasierte Dateizahl getrennt.

Quelle ist die Git-Wurzel des CWD. Ziel muss fehlen oder leer sein; nie Quell-Wurzel oder deren Vorfahr. Innerhalb der Quelle sind ausschließlich Ziele unter `_runtime/` erlaubt, außerhalb der Quelle auch andere neue/leere Ordner. Diese Schranken gelten nach Auflösung der Pfade; ein Ziel-Symlink wird abgelehnt. Berichte liegen standardmäßig in `<ziel>/.git/ks-bau-export/bericht.json`; `--bericht` darf nach Quell-`_runtime/` oder Ziel-`.git/` zeigen, aber niemals in den Ziel-Arbeitsbaum (auch nicht bei einem Ziel unter `_runtime/`), damit keine Bericht-Datei den Produkt-Satz verschmutzt und nichts anderes im Quellbaum beschrieben wird. Ein vorhandener expliziter Bericht wird ersetzt; das Ziel selbst wird niemals geleert. Fehlender Scanner ist ein Fehler, kein Fallback.

## Neutrale Kopie (`export --neutral`, RV-5a E1/E2, #5769)

```sh
python scripts/ks_bau_export.py export --neutral --ziel <neuer-ordner>
```

Nur auf ausdrücklichen Aufruf: Die Quelle bleibt unverändert, bearbeitet wird ausschließlich der entpackte Commit im Ziel. **Der Abgleich nach ks-bau läuft immer ohne `--neutral`.** Ohne Schalter bleiben exportierte Bytes, Ausgabezeilen und Bericht-Orte unverändert (abgesehen von den unten genannten zwei Such-Fehlalarmen). `--erwartet` zählt mit Schalter die verbleibende Produkt-Liste nach den Ausschlüssen.

Vor dem Archiv entfallen alle Dateien unter dem Wurzelordner `tests/` und `scripts/ks_bau_export.py`; ein verschachtelter Ordner wie `scripts/tests/` bleibt. Ausgabe: `ausgelassen: tests/ (n Dateien), scripts/ks_bau_export.py`. Das Bericht-Feld `ausgelassen` führt Pfad, Dateizahl und Grund: Die Tests sind an die Quelldaten gebunden; das Export-Werkzeug gehört nicht in die neutrale Kopie (unveränderter Ausschluss). Die neutralisierte Kopie enthält daher keine KS-Tests und kein Export-Werkzeug; zum Mitbauen dient ks-bau.

Nach `_export_ignore()`, vor Dateiliste, Anfangs-Commit und Scans entstehen vier Daten-Dateien als UTF-8 mit LF und abschließendem Zeilenende, ausschließlich aus den bereits entpackten Dateien (nicht dem Arbeitsstand der Quelle):

- `config/rechner_soll.json`: derselbe Grund-Teil wie beim Auszug (`_zweck`, Quell-`_schema`, inhaltsgleiches `schichten.grund`), dazu `schichten.verbund = {}` und `rechner = {"mein-rechner": {"rollen": ["worker"]}}`.
- `config/rechner.json`: neutraler Zweck, `mein-rechner` mit `runner_praefix = "mein-rechner-"` und leeren Listen `runner_test`, `runner_vortest`, `runner_gate`.
- `config/rechner_abweichungen.json`: neutraler Zweck, Quell-`_schema`, `rechner = {"mein-rechner": []}`, `feste_stellen = []`.
- `scripts/raeum_orte.json`: ausschließlich Quell-`version` und `orte = []`. Die leere Räum-Liste ist absichtlich ohne freigegebene Lösch-Orte; `raeum_liste_lesen()` nimmt sie an. Kein Räum-Werkzeug wird gestartet.

Fehlt eine der vier Dateien in der Produkt-Liste oder fehlt `schichten.grund`, endet der Lauf als Fehler (Exit 2). Die Lader werden nicht gelockert. Das Cockpit meldet bei fehlendem Mini-Eintrag „Mini-Job: unbekannt / kein Eintrag in config/rechner.json“, ohne Prometheus abzufragen; ein Lesefehler bleibt laut.

### Externe Namensliste und Ersetzungen

`export --neutral` und `auszug` lesen unmittelbar nach der Ziel-Prüfung `export_namen.json` über `ablage_zustand.pfad()`. Der Ort liegt außerhalb des Projekts: `KS_ABLAGE_ORDNER` überschreibt den Ablageordner; ohne diese Variable gilt `%LOCALAPPDATA%/ks-bau/`, sonst `<echtes Heim>/.cache/ks-bau/` (Standard von `scripts/ablage_zustand.py`). Den vollständigen Dateipfad zeigt (ohne Schreiben):

```sh
python -c "from scripts import ablage_zustand; print(ablage_zustand.pfad('export_namen.json'))"
```

Diesen Ordner bei Bedarf anlegen und dort eine UTF-8-JSON-Datei `export_namen.json` mit einer eigenen Liste speichern. Keine Liste im Projekt anlegen. Erfundener, minimaler Startpunkt (kein vollständiger Schutz für eine fremde Installation):

```json
{
  "version": 1,
  "suchen": {
    "immer": ["pc-anna"],
    "git_bash_laufwerke": [],
    "ganzes_wort": [],
    "teilwort": [],
    "wortanfang": []
  },
  "ersetzen": [["@ANFANG@pc-anna", "rechner-a"]]
}
```

Alle Schlüssel sind Pflicht; zusätzliche und doppelte JSON-Schlüssel werden auf jeder Ebene abgelehnt (auch bei identischen Werten). `version` ist die Ganzzahl 1, kein boolescher Wert. `suchen.immer` und `ersetzen` dürfen nicht leer sein; die vier übrigen Such-Listen dürfen leer sein. Jeder Such-Eintrag ist eine nicht leere Zeichenkette, jedes Ersetz-Paar besteht aus genau zwei nicht leeren Zeichenketten; reine Leerzeichen sind ungültig. Such-Einträge und Ersatztexte dürfen auch keine Rand-Leerzeichen haben; in Mustern bleiben Rand-Leerzeichen erlaubt. Steuerzeichen (Unicode-Klasse `Cc`, etwa Zeilenumbruch, Tab, Rückschritt oder NUL) sind in allen Such-Einträgen, rohen Mustern und Ersatztexten ungültig. Die vom Werkzeug eingesetzten Muster-Bausteine sind davon nicht betroffen. In JSON müssen Rückstriche doppelt geschrieben werden: `"c:\\neu"` enthält einen wörtlichen Rückstrich; `"c:\neu"` ist zwar gültiges JSON, enthält nach dem Lesen aber einen Zeilenumbruch und wird abgelehnt. Das gilt ebenso für `\b` (Rückschritt) in einem rohen Muster oder Ersatz. Doppelte Schlüssel werden als `JSON-Objekt (doppelter Schluessel)` gemeldet, ohne den Schlüssel oder andere Datei-Inhalte zu nennen. Suchwerte werden wörtlich behandelt. Jeder Eintrag in `immer`, `ganzes_wort`, `teilwort` und `wortanfang` muss bei einer Selbstprobe allein seinen eigenen Text finden; `immer` wird mit und ohne `neutral` geprüft. Damit sind etwa Rückstriche und doppelte Schrägstriche in `teilwort` ungültig, weil die Suche den Text vereinheitlicht, den Eintrag aber wörtlich vergleicht. Das ist keine Prüfung, ob eine Ersetz-Regel die gemeinten Namen trifft. `suchen` und `ersetzen` werden **getrennt geschrieben** und nie voneinander abgeleitet: Ein nur gesuchter Name bleibt ein Befund.

Fehlt die Datei, lautet die Meldung `Namensliste fehlt: <voller Pfad>`. Lese-, JSON- und Schemafehler ergeben `Namensliste ungueltig: <voller Pfad>: <Stelle>`; fehlerhafte Muster nennen die Nummer der Ersetz-Zeile. Meldungen enthalten keinen Listen-Inhalt. Beide Befehle enden dann mit **Exit 2, vor jedem Schreiben**; Ziel und alte Berichte bleiben unverändert. `export` ohne `--neutral` liest die Liste nicht, auch nicht bei einer kaputten Datei. Es gibt keine eingebauten Ersatzwerte.

Danach werden ausschließlich die **übrigen** Dateien der Kopie ersetzt; die vier Daten-Dateien werden nicht textuell umgeschrieben, sondern nur unabhängig durchsucht. Muster sind Python-Regex und gelten in Listen-Reihenfolge ohne Beachtung der Groß-/Kleinschreibung. Spezifische Regeln gehören vor allgemeine. Unübersetzbare Muster (auch unvereinbare ASCII-/Unicode-Flags), unbekannte Marken und Muster, die leeren Text treffen, werden abgelehnt. `\g<striche>` im Ersatz setzt eine benannte Gruppe `striche` im Muster voraus; ohne sie ist die Liste ungültig. Auch diese Fehler nennen nur Pfad und Stelle, nie Listen-Inhalte. Marken im Muster stehen für feste technische Bausteine:

- `@ANFANG@`: davor kein Buchstabe und keine Ziffer oder unmittelbar davor ein Escape aus Rückstrich/PowerShell-Gravis und einem der Zeichen `a`, `b`, `f`, `n`, `r`, `t`, `v`, `0`.
- `@TRENNER@`: eine oder mehrere Schräg-/Rückstriche. Einzelne Rückstriche dürfen keine Anführungszeichen-Escapes oder `\n`, `\r`, `\t` ohne folgenden Pfadnamen verschlucken; doppelte Rückstriche bleiben Pfadtrenner.
- `@BASH@`: Grenze vor der gesamten Git-Bash-Trennerfolge. Davor weder Buchstabe, Ziffer, Punkt, `<`, Schräg-/Rückstrich noch `*`, `}`, `)`, `]`, `_` oder `-`.
- `@NAME@`: ein zulässiges Pfadnamen-Zeichen (nicht etwa Trenner, Leerzeichen oder Anführungszeichen).

Die Escape-Grenze wird im Rohtext geprüft. Ersatztexte sind wörtlich; nur bei einer benannten Mustergruppe `striche` wird `\g<striche>` im Ersatz zu ebenso vielen Schrägstrichen wie im Treffer. So bleibt `//` in absoluten Claude-Regeln erhalten. Beispiel für eine zusätzliche Regel: `["@BASH@(?P<striche>/+)q/+(?=@NAME@)", "\\g<striche>x/<ort>/"]` (als JSON). Relative Pfade `a/q/b`, Globs `**/q/config.txt`, HTML `</q>`, sed-Endungen und Regex-Endungen ohne folgenden Pfadnamen bleiben bei diesem Muster unverändert.

Bytes werden streng als UTF-8 gelesen und nur bei Treffern zurückgeschrieben; BOM und Zeilenenden bleiben erhalten, Ersatztexte werden nicht als Regex-Vorlage ausgewertet. Jede geänderte `.json`- und `.py`-Datei wird vor dem Schreiben mit `json.loads` beziehungsweise `ast.parse` gegen ihre ursprüngliche Lesbarkeit geprüft. War sie vorher lesbar und nachher nicht, endet der Lauf mit `ValueError`, Dateiname und Exit 2; die betroffene Datei wird nicht beschädigt geschrieben. Bereits unlesbare Quellen erhalten dadurch keine neue Freigabe. NUL-Bytes und nicht als UTF-8 lesbare Dateien bleiben bytegleich und werden vom bestehenden Scan als nicht durchsuchbar gemeldet (Exit 1). Ausgabe `ersetzt: n Stellen in m Dateien`, Bericht-Feld `ersetzt` mit `stellen` und `dateien`.

### Unabhängige Suche, Bericht und Grenzen

Nach den bisherigen Scans sucht ein von den Ersetzungen unabhängiger Prüfer in **Inhalt und Dateinamen** jeder exportierten Datei, einschließlich der vier Daten-Dateien. Die Reihenfolge folgt den fünf Such-Listen: `immer` gilt auch für `auszug`; `git_bash_laufwerke` (je Eintrag genau ein Kleinbuchstabe `a` bis `z`, ohne Trenner; andere Werte sind ungültig, Exit 2), `ganzes_wort` (Anfangsgrenze und danach kein Buchstabe), `teilwort` und `wortanfang` nur für den neutralen Export. Folgen aus Schräg-/Rückstrichen werden für die Teilwort-Suche vereinheitlicht. Laufwerks-Begriffe verwenden die Anfangsgrenze im Rohtext; Git-Bash-Begriffe der allgemeinen Form „Schrägstrich, ein Buchstabe, Schrägstrich“ verwenden beim neutralen Export die Git-Bash-Grenze. Im Auszug bleiben gelistete Git-Bash-Projektpfade ausdrücklich Teilwort-Suche, auch in relativen Pfaden und Globs. Escape-Grenzen gelten vor der Vereinheitlichung. Grenzfall: Ein echter Ordner `\nq:` ist von Escape plus Laufwerks-Begriff nicht unterscheidbar; dort ist Melden richtig. Gemeldet werden `Hans-Begriffe: n Zeilen in m Dateien` und je Fund Datei, Zeilennummer (Dateiname: 0) und Begriff, **nie die Inhaltszeile**; entsprechend enthält `hans_begriffe` im Bericht diese drei Felder. Mehrere Begriffe derselben Zeile zählen als eine Zeile.

Mit Schalter gilt: **0** sauber · **1** jeder bisherige Befund (Scanner, Benutzerpfad, Dateimenge, nicht durchsuchbar) · **2** Fehler · **3** nur Hans-Begriffe. Exit 1 geht vor 3: Ein Benutzerpfad mit `annak` im unveränderten Grund-Teil bleibt Benutzerpfad-Befund und erscheint zusätzlich in der Begriffs-Liste. Ohne Schalter gibt es weder die neue Begriffs-Suche noch Exit 3 oder neue Ausgabezeilen.

Vorgabe-Bericht mit Schalter: `_runtime/ks-bau-export/neutral.json` unter der Quelle; Rohberichte daneben als `neutral.dir.json` und `neutral.git.json`. Ein eigener `--bericht` muss ebenfalls unter Quell-`_runtime` und außerhalb des gesamten Ziels liegen; auch Ziel-`.git` ist verboten (Exit 2). Die Rohberichte folgen dem eigenen Berichtsnamen als `<Berichtsname>.dir.json` und `<Berichtsname>.git.json` (anstelle der Endung `.json`). Das zusätzliche Feld `neutral: true` kennzeichnet diesen Weg. Sobald Ziel, Scanner, Bericht-Ort, Erwartungszahl, Stückgröße, Revision und Produkt-Liste geprüft sind, entfernt der neutrale Lauf **genau diese drei alten Bericht-Dateien** am gewählten Ort unter Quell-`_runtime`, noch bevor er im Ziel arbeitet. Ein Abbruch danach lässt somit keinen alten Erfolgsbericht stehen; benachbarte Dateien bleiben unberührt. Bei Fehlern ab Beginn des Archiv-Schreibschritts wird zusätzlich gewarnt: „Ziel ist NICHT neutral, nicht weitergeben; Ordner bleibt liegen“. Exit bleibt 2, das möglicherweise noch echte Daten enthaltende Ziel wird nicht gelöscht. Bei ungültigen Eingaben bleiben alte Berichte erhalten. Ohne Schalter bleiben die bisherigen Orte gültig.

Für **beide** Export-Wege und den Auszug nimmt die Benutzerpfad-Erkennung zusätzlich genau die Namen `[^` und `…` aus; `[x` und echte Namen bleiben Befunde. Diese Änderung betrifft nur Fehlalarme, keine exportierten Bytes.

Grenzen: Ein Laufwerkspräfix wie `Q:` direkt gefolgt von `\\n` plus Wort ist von einem echten Pfad nicht unterscheidbar. Prüf-Code, der nach einem ersetzten Laufwerk sucht, sucht in der neutralen Kopie nach dem Platzhalter, nicht mehr nach dem ursprünglichen Laufwerk. Zeichen als `\x22` oder `\u0022` werden nicht dekodiert. Die Begriffs-Liste findet keine beliebigen weiteren Namen, Konten oder Pfade; insbesondere „Hans“ als Rollenname, nicht gelistete Projektnamen mit Leerzeichen, alte Ordnernamen, Ticket-Nummern und Zitate bleiben. Ein sauberer Lauf beweist weder allgemeine Geheimnisfreiheit noch die Lauffähigkeit aller Skripte oder eine fertige Einrichtung; den echten Konsumenten-Lauf übernimmt E3. Konto-/Repo-Platzhalter müssen vor Ticket-Befehlen eingerichtet werden.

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

Wegwerf-Mini-Repos mit echtem Git und Fake-Scanner als Programm; sämtliche Kindprozesse im Test sind begrenzt (120 s, Testbau H6), nicht im Produkt. Die Tests tragen die begründete Marke `schwer`. Fängt: exakte Dateimenge, feste Ausschlüsse, ein frischer Commit, beide Scanner-Modi, sichere Treffer-Ausgabe, Benutzerpfade/Platzhalter, fehlenden Scanner, nicht leeres Ziel, Stückelung, Umlaut, Erwartungsfehler, `export-ignore`-Verlust und Git-Fehler. Zusätzliche Regressionen prüfen die repo-relative Scanner-Quelle, Markdown-Platzhalter und den Selbstscan der Regex, MSYS-Laufwerk v, Ziel-/Bericht-Schranken samt erlaubtem `_runtime`-Ziel sowie Werkzeug-Exit, fehlendes/kaputtes JSON, fehlende Pflichtfelder und Exit-Trefferzahl-Widerspruch. `test_liste_schreibt_lf` prüft echte Ausgabe-Bytes mit simulierter Windows-Zeilenumsetzung (auf Altstand rot).

Fängt nicht: Erkennungsqualität des echten gitleaks, förmliche Klärung echter Produkt-Treffer, Lauffähigkeit aller exportierten Konsumenten oder beliebige Plattform-/Dateisystemeffekte. Ein erfolgreicher Fake-Scan ist keine Produkt-Freigabe. Audit und Landung bleiben beim Delegator.
