> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)
> 🧭 **Nachbar (Vergleichs-Matrix über alle CLIs):** [REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md) · **Herkunft der Substanz:** `docs/renovation/memos/MEMO_AGY-Faehigkeiten.md` · `docs/renovation/bauplaene/BAUPLAN_SYS-08-B_agy-Route.md` · `docs/renovation/konzepte/KONZEPT_SYS-08-B.md` — **alle drei werden in Welle R archiviert**

# agy-Betriebsvertrag — wie Antigravity im Kopfmodus zu bedienen ist

**Stand:** dauerhaft gültig (Referenz — kein Datum; Änderungen laufen über ein neues Ticket)

> **⚠ Versions-Zeile — dieses Blatt ist an einer Fremd-Version gemessen.**
> Alle Angaben unten sind an **`agy` 1.1.22** nachgemessen (`agy.exe --version`, selbst
> ausgeführt am **2026-08-28**; Programmdatei `%USERPROFILE%\AppData\Local\agy\bin\agy.exe`,
> Datum 2026-08-27). Die Erst-Erhebung lief an **1.1.11**; wo die Nachmessung ein anderes
> Ergebnis liefert, steht **die Nachmessung** in der Tabelle und die alte Aussage daneben.
>
> **Nachmess-Trigger:** **Bei jedem `agy`-Versionswechsel ist §3 vollständig neu zu messen,
> bevor eine Aussage dieses Blattes weiterverwendet wird.** Ein Referenz-Papier trägt kein
> Datum, weil sein Gegenstand nicht altert — der Gegenstand hier ist ein **Fremd-Werkzeug**,
> das mit jedem Patch altert. Die Versions-Zeile ist der Ersatz für das fehlende Datum;
> stimmt sie nicht mehr mit `agy.exe --version` überein, gilt §3 als **ungemessen**.

---

## 1. Worum es geht

**Einfach:** `agy` (Antigravity) ist ein fremdes Kommandozeilen-Werkzeug, das KS als **Leser
und Prüfer** benutzt — nie als Bauer *(Vorstand bis #3126; gilt seit dem Hans-Wort
2026-12-07 „agy baut wie pi“ so nicht mehr — siehe unten und §4.3/§5)*. Dieses Blatt sagt,
wie man es anfasst, damit es funktioniert, und wo seine harten Grenzen liegen. Die wichtigste Regel steht gleich am Anfang:
**eine leere Antwort ist ein Ausfall, nie ein GO.** `agy` meldet Fehlschläge als „erfolgreich".

**Technisch:** Gegenstand ist der Kopfmodus (`agy -p …`, „headless"), so wie ihn
`scripts/cli_adapter.py` fährt (Route `CLIS["agy"]`, `:1095-1098`; Argument-Bau `:1027-1085`).
Der interaktive Modus ist **nicht** Gegenstand und in keiner Messung enthalten.

## 2. Herkunft

Die Substanz stammt aus dem erledigten Vorhaben `SYS-08-B` (agy-Route): der Mess-Akte
`docs/renovation/memos/MEMO_AGY-Faehigkeiten.md`, dem Bauplan
`docs/renovation/bauplaene/BAUPLAN_SYS-08-B_agy-Route.md` (Rechte-Profil, Belege B15/B16) und
dem Konzept `docs/renovation/konzepte/KONZEPT_SYS-08-B.md` (Auth-Plugin-Verbot). **Alle drei
werden in Welle R archiviert**; ihr Bau-Verlauf — Zuschnitt, Abtretungen, Abnahmen,
Prüfer-Ausfälle — geht mit, das Betriebswissen steht hier.

## 3. Was gemessen ist (agy 1.1.22, 2026-08-28)

| Punkt | Vertrag | Nachmessung an 1.1.22 |
|---|---|---|
| **Kein stdin** (B1) | Der Auftrag muss als Wert von `-p` kommen; über die Pipe geht nichts hinein | **bestätigt** — `echo … \| agy -p ""` liefert `status:"ERROR"`, `Error: empty prompt. Usage: agy --print "your prompt here"` |
| **Nur absolute Pfade** (B11) | `agy` bekommt ausschließlich absolute Pfade | **bestätigt und verschärft** — dieselbe Datei im Arbeitsverzeichnis: mit absolutem Pfad korrekt in **2,4 s** / 28.125 Eingabe-Tokens; mit relativem Pfad **nicht gefunden**, **261,3 s**, **706.343** Eingabe-Tokens. Ein relativer Pfad ist kein Schönheitsfehler, sondern ein Hundertfaches an Verbrauch |
| **Projektregeln greifen nicht** | `AGENTS.md` / `GEMINI.md` / `.agents/rules/*.md` wirken im Kopfmodus nicht | **bestätigt, in beiden Lagen** — in einem **nicht** vertrauten Arbeitsbereich und in einem **vertrauten** je die Antwort `KEINE-REGELN`, bei 13.816 bzw. 13.814 Eingabe-Tokens gegen einen Leerlauf-Grundwert von 13.745. Kein Regeltext wird eingespeist |
| **Haken feuern nicht** | `.agents/hooks.json` wirkt im Kopfmodus nicht | **bestätigt** — `PreToolUse` mit `matcher: "*"` und `decision: "deny"` ließ das Datei-Lesen **ungehindert** durch (4,8 s). Die Programm-Zeichenkette *„prompt hooks are not currently supported"* steckt weiterhin im Programmabbild (`grep -c` → 1 Treffer) |
| **Datei-Leserecht wirkt** (B4) | `permissions.allow: read_file(*)` schaltet `read_file` im Kopfmodus frei | **bestätigt** — beide Datei-Läufe oben haben gelesen |
| **`deny` schlägt `allow`** (B16) | Vorrang `deny > ask > allow` | **bestätigt** |
| **Stille Längen-Grenze bei ~16k** (B3) | über ~16.000 Zeichen `rc 0` + `SUCCESS` + leere Antwort + 0 Tokens | **widerlegt an 1.1.22** — 4k / 16k / 20k / 24k / 30k / 32k Zeichen je **korrekt** beantwortet. Die heutige Grenze ist die des **Betriebssystems**: oberhalb von 32.767 Zeichen scheitert schon `CreateProcess` — **laut** (`WinError 206`), nicht lautlos |
| **Erlaubte Lese-Kommandos laufen** (B15) | `command(git show\|diff\|log\|status\|grep)`, `rg`, `findstr` sind freigegeben | **widerlegt an 1.1.22** — `git status`, `git log` und `git log --oneline -1` werden alle drei abgewiesen: *„Permission denied for command(git log). Matches user-configured deny rule."* — auch im **vertrauten** Arbeitsbereich, obwohl `command(git log)` unverändert in `allow` steht. **Die Ursache ist nicht gemessen** und wird hier nicht geraten |

**Was daraus folgt, in einem Satz:** `agy` liest heute Dateien zuverlässig und schnell, kann
im Kopfmodus aber **kein Kommando ausführen** — die Zusage „vollwertiger Code-Prüfer, der sich
den Diff selbst aufschlägt" trägt an 1.1.22 **nicht mehr**.

## 4. Die Betriebs-Regeln, die daraus folgen

1. **Leere Antwort = Ausfall, nie ein GO.** `agy` meldet Fehlschläge mit `rc 0` und
   `status:"SUCCESS"`. Der Adapter prüft deshalb Ausgabe-Vertrag, `status`, nicht-leere
   `response`, `usage.total_tokens > 0` und den Fehlerkanal, jeweils mit lautem Abbruch
   (`scripts/cli_adapter.py:1420-1454`).
2. **Lange Aufträge gehen über eine Datei mit absolutem Pfad.** Oberhalb von
   `AGY_ARGV_MAX_ZEICHEN` (`scripts/cli_adapter.py:137`) schreibt der Adapter den Auftrag in
   eine Datei und gibt `agy` deren **aufgelösten absoluten** Pfad
   (`scripts/cli_adapter.py:1055-1066`). Dieser Weg braucht `read_file`-Erlaubnis und bricht
   ohne sie laut ab (`:1003-1024`).
3. **Stand #3126 (2026-12-07):** `agy` baut mit Inline-Satz `read_file(*)`/`write_file(*)`/
   `command(*)` auf pi-Stufe (Schutz gegen Versehen, nicht gegen Absicht); der Haken
   (E1a: feuert ab 1.5.x) sperrt zusätzlich den Hauptordner, wenn er im Arbeitsordner liegt.
   Seit #6530 gelten dazu `deny`-Regeln, die auch ohne Haken greifen (§5).
   Der folgende Text ist der **Vorstand** (Stand agy 1.1.22) und gilt so nicht mehr:

   **`agy` baut nicht.** Die vier KS-Wächter (Persona-Schutz, Hauptordner-Sperre,
   Geheimnis-Riegel, `git stash`-Verbot) sind Haken — und Haken feuern hier nicht (§3). Ein
   schreibendes `agy` liefe also ohne jeden Vor-Wächter. Was bleibt, ist die Rechte-Liste in
   `settings.json`: eine **Pfad**-Sperre ohne Inhalts-Prüfung. Sie kann `write_file` verbieten,
   aber nicht „diese Persona-Datei nur mit Kopfzeile schreiben".
4. **Nur Direct-CLI, nie das Auth-Plugin.** Das Antigravity-**Auth-Plugin** führt
   reproduzierbar zu Account-Sperren. **Erlaubt ist ausschließlich der direkte Aufruf von
   `agy`**; ein Plugin-Weg ist verboten. *(Diese Nebenbedingung steht heute an zwei Stellen im
   Bestand — `docs/renovation/konzepte/KONZEPT_SYS-08-B.md:95-100` und
   `docs/renovation/memos/MEMO_OpenCode-Oekosystem-Analyse_fuer_KS-Umbau.md:159` —, beide Male
   in einem Papier ohne Regel-Rang. Hier ist ihr dauerhafter Ort.)*

## 5. Das Rechte-Profil

**Stand #6530 (2027-01-02, Regelformen an `agy` 1.6.7 gemessen):** Der Adapter legt mit
`--settings` eine **zweite Sperr-Schicht**, die `agy` selbst anwendet, auch wenn der Haken
ausfällt oder hängt. Seit 1.5.25 lässt `agy` einen Aufruf bei Haken-Ausfall durch.
Die Zeitgrenze des Wächters in `.agents/hooks.json` ist 45 s (längster gemessener
Rechner-Hänger 28,0 s, #6530): im Hänger wartet `agy`, erst darüber greift nur noch `--settings`.

**Drei gemessene Eigenheiten:** `command(regex:…)` muss die **ganze** Befehlszeile treffen
(jede `deny`-Regex trägt `.*` an beiden Enden, `(?s)`). Eine Datei-Sperre auf einen fehlenden
Pfad kann jeden Shell-Befehl scheitern lassen, deshalb `read_file`/`write_file` nur für
Vorhandenes. `loaded <n> named hooks` zählt die Haken aus `~/.gemini/config/hooks.json` mit.

- **Prüfer (`lese`):** `agentMode: ""`; Shell nur über eine Regex aus den Positivlisten des
  Wächters (`scripts/hooks/agy_gate_adapter.py`); gesperrt sind Schreiben, URL, MCP, `..` als
  Pfadteil und Geheimnis-Namen. Ohne Haken `deny command(*)`.
- **Prüfer, `rg`:** gesperrt auf `.`, auf einen Wert mit `/` oder `\` am Ende oder ohne Punkt
  im letzten Pfadteil (sofern dieser einen Kleinbuchstaben oder eine Ziffer enthält).
- **Bauer (`bau`):** `command(*)` bleibt; gesperrt sind Schreiben in die vorhandenen
  Hauptordner (neben einem Eltern-Ordner oder laut `git rev-parse --git-common-dir` von
  Arbeitsordner bzw. Steuerbaum), schreibendes `git stash`, Schreibbefehle (auch
  schreibendes Git) mit Hauptordner-Pfad im selben Befehlsteil oder nach `cd` (auch
  `chdir`, `sl`, `pushd`, `push-location`, `set-location`) dorthin, und Lesebefehle auf
  Geheimnis-Namen, darunter die Namen der vorhandenen Geheimnis-Dateien.
- **Beide:** feste Schlüssel-Orte der `deny_policy.json` als `command`-Sperre und, wenn
  vorhanden, als `read_file`; dazu `read_file` auf vorhandene Geheimnis-Dateien (auch `.pem`) im
  Arbeitsordner, beim Fremd-Audit auch im Werkstück. Ohne Git Suche ohne `.git`, `node_modules`.
- **Ausfall sichtbar:** jeder Lauf schreibt sein eigenes Protokoll (`--log-file`),
  `meta.agy_waechter` trägt `ausfaelle`, `geladen`, `protokoll`; `build.py` meldet den Ausfall
  auf stderr und im Bau-Bericht. Ein Prüfer-Lauf endet bei Ausfall als `run_error`
  (`agy_waechter_ausfall`), ein Prüfer-Lauf mit Befehlen auch ohne Ladebeleg
  (`agy_waechter_nicht_messbar`). Der Bau-Lauf bleibt gültig.
- **Grenze:** Befehlszeilen über 32000 Zeichen (sehr viele Geheimnis-Dateien) starten nicht.
- **Bleibender Rest bei ausgefallenem Haken:** Web-Suche · Lesen von Schlüssel-Dateien
  außerhalb des Arbeitsordners, die nicht in `deny_policy.json` stehen · Schlüssel-Dateien,
  die erst im Lauf entstehen · Hauptordner fremder Projekte, zu denen weder Arbeitsordner
  noch Steuerbaum gehören · beim Prüfer `rg` auf einen Ordner mit Punkt im Namen · beim
  Prüfer `rg` auf einen Ordner nur aus Großbuchstaben oder auf `./.` · Schlüssel-Dateien in
  eingebetteten Git-Repos · beim Bauer alle Schreibbefehle außerhalb der aufgezählten Liste,
  die Liste deckt den Wächter nicht vollständig ab, etwa `cp -t <Hauptordner>`, Ziele mit
  Leerzeichen sowie `git revert`, `git rebase` und `commit`, `add`, `merge`, `pull` im
  Hauptordner (Git-Transport gibt auch der Wächter frei) · beim Bauer verschleierte
  Shell-Befehle (Skriptdatei, zusammengesetzter Pfad) und `git reset --hard`, `git clean`
  im eigenen Ordner.

**Stand #6477 (2027-01-02, `agy` 1.6.7): `agy` ist für die Treue-Prüfung zugelassen.**
Gemessen: Ein Haken mit `matcher: "*"` weist jeden verbotenen Aufruf ab; fällt er aus oder
überschreitet er seine Zeitgrenze, lässt `agy` durch. Deshalb:

- Der Wächter kennt einen Treue-Modus (`KS_AGY_TREUE_PAPIERE`, JSON-Liste absoluter Pfade):
  nur `read_file`/`view_file` auf genau diese Dateien, alles andere und jeder Fehler wird
  abgewiesen.
- Der Adapter schreibt `.agents/hooks.json` in den Jobordner, setzt die Liste nur am
  Kindprozess und startet ohne nachweisbaren Haken nicht. Zeitgrenze dieses Hakens: 45 s
  (#6530: bis 28 s ohne Programmstarts). Der Treue-Lauf bekommt kein `--add-dir`, sonst
  täuschte der Haken des Steuerbaums den Ladebeleg vor. `--settings`: `agentMode: ""`,
  `allow` nur die zwei Papiere, `deny` für Shell, Schreiben, URL, MCP; die Geheimnis-Sperren
  bleiben. Der Auftrag wird nie in eine Auftragsdatei ausgelagert.
- Haken-Ausfall oder fehlender Ladebeleg: das Urteil zählt nicht, auch neben einem
  unbekannten Ereignis. `gegencheck.py` wiederholt denselben Prüfer einmal, danach rückt der nächste nach (ohne Konto-Sperre).
- `go_nachpruefung` und `go_sichtung` (ganzer Stand-Ordner) bleiben ohne `agy`: nicht gemessen.

**Vorstand #3126 (2026-12-07; der Haken ist seit #6530 nicht mehr die einzige Sperre):** `agy` baut mit Inline-Satz `read_file(*)`/`write_file(*)`/
`command(*)` auf pi-Stufe; Haken (E1a: feuert ab 1.5.x) sperrt zusätzlich den Hauptordner,
wenn er im Arbeitsordner liegt. Die Home-Datei wird dafür nicht gelesen. Der Rest dieses
Abschnitts ist der **Vorstand** (Stand agy 1.1.22).

Der geltende `allow`/`deny`-Satz steht in `~/.gemini/antigravity-cli/settings.json`
(Pfad-Konstante `scripts/cli_adapter.py:153`). Er ist Hans' Konfigurationsdatei — geändert wird
er **nur** auf seinen Entscheid.

| | Einträge |
|---|---|
| **`allow`** | `read_file(*)` · `command(git show)` · `command(git diff)` · `command(git log)` · `command(git status)` · `command(git grep)` · `command(rg)` · `command(findstr)` |
| **`deny`** | `read_file(*.env)` · `read_file(*.key)` · `read_file(*.pem)` · `read_file(*id_rsa*)` · `command(git push)` · `command(git reset)` · `command(git checkout)` · `command(git stash)` · `command(git clean)` · `command(git commit)` · `command(rm)` · `command(del)` · `command(mv)` · `command(curl)` · `command(pip)` · `command(npm)` · `unsandboxed(*)` |

**Die Absicht:** lesendes `git` ja, schreibendes `git` nein; nichts Löschendes, nichts aus dem
Netz. `git stash` steht im Verbot, weil der Stapel über alle Arbeitsordner geteilt ist.
**Der gemessene Stand an 1.1.22:** die `read_file`-Hälfte wirkt, die `command`-Hälfte nicht —
auch die freigegebenen Lese-Kommandos werden abgewiesen (§3, letzte Zeile). **Das Profil ist
damit heute strenger als beabsichtigt, nicht lockerer** — es ist kein Sicherheits-Loch, sondern
ein Fähigkeits-Verlust.

## 6. Kürzel, die im Code stehen — nicht umbenennen

`scripts/cli_adapter.py` verweist in **Fehlermeldungen** wörtlich auf die Mess-Kürzel
**B3**, **B4** und **B11** (`:1008`, `:1023`, `:1432`, `:1447`, `:1453`) und begründet mit
**B3** die Konstante `AGY_ARGV_MAX_ZEICHEN` (`:140`). Die drei Kürzel bedeuten:

- **B3** — die stille Längen-Grenze *(an 1.1.22 widerlegt, §3; die Konstante bleibt damit ein
  konservativer Schwellwert, kein Messwert — sie schadet nicht, weil der Datei-Weg ohnehin
  trägt)*
- **B4** — Werkzeug-Erlaubnis: ohne `permissions.allow: read_file(*)` wird `read_file` im
  Kopfmodus automatisch verweigert, `rc 0`, leere Antwort
- **B11** — nur absolute Pfade

**Wer diese Kürzel abschafft, muss den Code mitziehen**, sonst laufen die Fehlermeldungen ins
Leere.

## 7. Was hier bewusst nicht steht

Angaben der Erst-Erhebung, die **nicht** an 1.1.22 nachgemessen wurden, sind nicht aufgenommen —
weder ungekennzeichnet noch mit Vorbehalt. Betroffen sind unter anderem das Verhalten **ohne**
`permissions`-Abschnitt, das Laden einer Rollendatei über `--agent`, und die maschinenlesbare
Modellliste. Sie stehen weiterhin in der Mess-Akte `MEMO_AGY-Faehigkeiten.md` (Punkte M2, M4,
M7, M9, O4) und sind dort als Messung an **1.1.11** zu lesen — nicht als geltender Vertrag.
