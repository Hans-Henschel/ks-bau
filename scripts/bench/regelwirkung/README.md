# Regel-Wirkung — Prüfsatz und promptfoo-Konfiguration (Ticket #3073, E2/E4)

Misst bei einem Modell, welche Regel-Gruppen der immer geladenen Texte etwas bewirken: dieselben 30 Fälle
(10 Aufgaben x 3 Fassungen) laufen mit allen Regeln und dann je Lauf mit einer Gruppe weniger; feste
Prüfmerkmale (kein Modell) bewerten die Antworten. Plan: Plan-Papier `BAUPLAN_T3073_Pruefsatz` (SYS-WORKER-01).
Diese Dateien messen nur; sie ändern keine Regel.

| Datei | Inhalt |
|---|---|
| `pruefsatz.jsonl` | E2: 30 Fälle (id, aufgabe, fassung, eingabe, richtig, merkmale, regel_stelle, gruppe) |
| `assertions.py` | die Prüfmerkmale; `besteht(aufgabe, antwort)`, `besteht_fall(id, antwort)`, promptfoo-Funktionen `pf_*` |
| `regelstaende.py` | baut den Regeltext-Kopf je Stand (`alle`, `ohne_<gruppe>`) aus den drei Regeltexten per Textanker |
| `claude_provider.py` | promptfoo exec-Provider: `claude -p`, Weg P (Regeltext im Prompt-Kopf), kein Zeitlimit |
| `promptfooconfig.yaml` | Provider je Regelstand, Assertions, 3 Wiederholungen |
| `auswertung.py` | Entscheidung je Aufgabe (Kandidat, bleibt, unentschieden, nicht messbar) und K0-Gültigkeit |
| `gegenprobe.yaml` (Beleg-Ablage `papier_root`, Ordner `regelwirkung`) | 45 Gegenprobe-Fälle (Plan W7) |
| `../../../tests/test_regelwirkung_pruefsatz.py` | Selbsttest ohne Modell: Datei, Anker, Gegenprobe, K0, Regelstände, Schwellen |

## Selbsttest (ohne Modell, ohne Netz)

```
python -m pytest tests/test_regelwirkung_pruefsatz.py tests/test_t3073_beispiele.py -q
```

Der Pilot E5 startet erst, wenn die Gegenprobe grün ist. Bei Rot wird das Merkmal in `assertions.py` repariert, nicht das Soll-Urteil.

## Install (Wegwerf-Umgebung, nicht im Repo)

```
npm install --prefix _runtime/t3073/fremd/promptfoo promptfoo@0.126.0
```

`_runtime/` ist unversioniert (`_runtime/.gitignore`). promptfoo 0.126.0 (MIT).

## Aufruf

Trockenlauf ohne Modell (Echo-Provider, 2 Fälle; zeigt, dass Konfiguration und Assertions laden):

```
promptfoo eval -c scripts/bench/regelwirkung/promptfooconfig.yaml --providers echo --filter-first-n 2 --no-write
```

Messlauf (ruft `claude -p`, kostet Kontingent; nur nach Hans' Ja zu den Kosten, siehe Plan E5). Vorher einen **Ordner** anlegen und `REGELWIRKUNG_LAUFLOG` darauf
setzen (Pflicht, der Provider läuft sonst nicht). Das Lauflog ist die **Rohausgabe**: je Lauf **eine JSON-Datei**, Dateiname = Schlüssel
(Stand, Fall-ID, Wiederholung, Modell, SHA-256-Präfix des vollständigen Prompts aus Regeltext und Eingabe). Jede Datei entsteht atomar
(Temp-Datei, dann `os.replace`): parallele Schreiber verlieren nichts (unter Windows gemessen verlorene Zeilen bei Appends an eine gemeinsame Datei),
es gibt keine halben Zeilen. Eine unlesbare Datei wird laut gemeldet, nie übersprungen. Ändert sich Modell oder Inhalt (Regeltext, Eingabe), ändert sich
der Schlüssel und der alte Eintrag passt nicht mehr. promptfoo läuft **ohne `--no-write`** und mit `-o <datei>`; die Urteile rechnet das Lauflog allein nach:

```
mkdir docs/belege/regelwirkung/<lauf>_lauflog
export REGELWIRKUNG_LAUFLOG="$(pwd)/docs/belege/regelwirkung/<lauf>_lauflog"
cd _runtime/t3073/fremd/promptfoo
node_modules/.bin/promptfoo eval -c <abs. Pfad>/scripts/bench/regelwirkung/promptfooconfig.yaml -o <abs. Pfad>/<ergebnis>.json
```

**Start im Hintergrund ohne Werkzeug-Zeitlimit.** Nicht als Bash-Werkzeug mit `run_in_background` (Standard-Zeitlimit 30 Minuten; Beleg: der Lauf vom 2026-11-30
wurde dort bei 339 von 450 Läufen beendet, Ausfall-Akte `t3073_20261130T042829Z_4c70aa`, `e5_probelauf.md`). Als eigener Prozess:

```
# PowerShell
Start-Process -FilePath node -ArgumentList "node_modules/promptfoo/dist/src/entrypoint.js","eval","-c","<cfg>","-o","<ergebnis>.json" -WorkingDirectory _runtime/t3073/fremd/promptfoo -RedirectStandardOutput lauf.out -RedirectStandardError lauf.err -WindowStyle Hidden
# Git Bash
nohup node_modules/.bin/promptfoo eval -c <cfg> -o <ergebnis>.json > lauf.out 2>&1 &
```

(Umgebungsvariable `REGELWIRKUNG_LAUFLOG` vorher im selben Fenster setzen; der Einstiegspunkt von promptfoo steht in `node_modules/promptfoo/package.json` unter `bin`.)

**Überwachung** über die Zahl der `*.json`-Dateien im Lauflog-Ordner (Git Bash `ls <ordner>/*.json | wc -l`, PowerShell `(Get-ChildItem <ordner> -Filter *.json).Count`; ein Lauf = eine Datei, Soll 450; Fehlerläufe tragen `fehler`), nicht über eine Stoppuhr.

**Wiederaufnahme nach Abbruch:** denselben Aufruf mit **demselben** Lauflog-Ordner neu starten. Der Provider ruft für jeden Schlüssel, dessen Datei existiert, kein Modell auf, sondern gibt die gespeicherte Antwort wieder; ein gespeicherter Fehler wird nicht wiederholt (zählt als Fehler). Was noch fehlt, zeigt `lauflog_auswertung.fehlende(...)`.
**Verbot:** Nie zwei Prozesse für denselben Schlüssel gleichzeitig (zwei Provider-Aufrufe zum selben Fall, Stand und zur selben Wiederholung): beide würden das Modell bezahlen, die zweite Datei ersetzt die erste.

**Grenze (Restfenster):** Die Rohausgabe wird direkt nach `subprocess.run`, vor jeder Auswertung, geschrieben. Ein harter Abbruch (Prozess-Kill, Stromausfall) genau zwischen Antwort und Schreiben lässt sich nicht ausschließen; dieser eine Fall wird beim Neustart einmal erneut bezahlt. Bricht die Auswertung danach ab, steht die Rohausgabe schon da, und der Neustart wertet sie ohne neues Modell aus.

**Auswertung allein aus dem Lauflog** (ohne promptfoo-Ergebnisdatei): `python scripts/bench/regelwirkung/lauflog_auswertung.py <lauflog-ordner>` rechnet die Urteile mit `assertions.besteht_fall` und `auswertung.entscheide` neu (K0 zuerst). Zwei Dateien zum selben (Stand, Fall, Wiederholung) mit anderem Modell oder Prompt-Inhalt (Lauflog gemischt) sind ein lauter Fehler.

- Der Cache ist in der Konfiguration abgeschaltet (`evaluateOptions.cache: false`, promptfoo 0.126.0 `main.js:4804-4810`). Grund: der exec-Provider cached nach Prompt und Optionen ohne Wiederholungs-Index (`providers-BROlDdDc.js:18442-18444`); mit Cache würden die 3 Wiederholungen dieselbe Antwort liefern. Ein Selbsttest prüft die Einstellung (`test_n2_...`).
- Eine leere oder fehlerhafte Antwort von `claude -p` bricht den Lauf laut ab (Fehler, nicht durchgefallen); `besteht()` gibt bei leerer Antwort immer `False`.
- Nur ein Stand: `--filter-providers ohne_floskel`. Weiterer Stand: einen Provider-Eintrag mit `stand: "ohne_<gruppe>"` ergänzen. Gruppen: `regelstaende.GRUPPEN`, plus `k0`.
- Anderes Modell: `modell:` in `promptfooconfig.yaml` ändern (alle Provider); sonst nichts.
- `maxConcurrency: 3` steht in der Konfiguration. Wert 3 · Quelle: Hans' Freigabe des Probelaufs vom 2026-11-30 und die Pilot-Messung (Beleg `e5_pilot.md` zu `regelwirkung`: 8,7 s je Lauf) · Konsequenz: 450 Läufe in rund 22 statt 65 Minuten; mehr Parallelität ist ungemessen (mögliche Drosselung).
- Kein Zeitlimit von uns (`PROMPTFOO_EVAL_TIMEOUT_MS` und `PROMPTFOO_MAX_EVAL_TIME_MS` nicht setzen); Überwachung über die Dateizahl des Lauflog-Ordners, Abbruch zählt als Fehler, nicht als durchgefallen.

## Grenzen

- Weg P: Der Regeltext steht im Prompt-Kopf, nicht als geladene Projekt-Datei (Plan, Grenze 3; Weg D ist bis zur Ladeprobe in E5 zurückgestellt).
- Regex-Merkmale sind unvollständig; ihre Güte belegt nur die Gegenprobe. Wo ein Merkmal den Inhalt nicht fassen kann, steht im Plan "Grenze, Richter P1" (A01, A04, A05, A06, A07, A09, A10).
- Regeln ohne zugeordnete Aufgabe bleiben ungemessen, nicht wirkungslos. Ein Kandidat ist nur ein Vorschlag an Hans.
- Hauseigene Konventionen (z. B. `FERTIG:`) fallen beim Ausschalten immer ab und sind nie Streich-Kandidaten.
- Alle Schwellen in `auswertung.py` sind BAUCH (ungemessen); Quelle und Konsequenz stehen dort im Kommentar.

## Gruppen-Zuordnung und Träger-Prüfung (Plan W3; Nachbesserung nach dem Audit)

Ausschalt-Einheit ist die Gruppe: alle Träger derselben Regel in den drei Texten zusammen. Je Gruppe wurde nach den
Schlüsselbegriffen der Regel in allen drei Texten gesucht (`grep`, 2026-11-30); Ergebnis:

| Aufgabe | Gruppe | entfernte Träger (Datei:Zeile) | Treffer, bewusst nicht entfernt |
|---|---|---|---|
| A01 | stopp_zwischenstand | `AGENTS.md:117,118,119 @ 8559b2ce72`, Titel 3 (`disziplin_kern_titel.txt:7`) | `AGENTS.md:34 @ 8559b2ce72` (Stopp-Vermerk am Issue), `AGENTS.md:125 @ 8559b2ce72` (Melde-Schwelle), Titel 4 (Delegieren): andere Regeln |
| A02 | floskel | `AGENTS.md:114 @ 8559b2ce72` samt Folgezeile `AGENTS.md:115 @ 8559b2ce72`, Titel 2 (`:6`), `gilt-immer.md:6` | `AGENTS.md:113 @ 8559b2ce72` (Antwort-Kürze, andere Regel) |
| A03 | fund_triage | `AGENTS.md:48 @ 8559b2ce72` | `AGENTS.md:55 @ 8559b2ce72` (Schadens-Wissen, verweist nur auf die Fund-Triage) |
| A04 | bestandteil_triage | `AGENTS.md:51,52,53 @ 8559b2ce72` | `AGENTS.md:56 @ 8559b2ce72` (Anti-Ritual, andere Regel) |
| A05 | stopp_ende | `AGENTS.md:119,120 @ 8559b2ce72`, `gilt-immer.md:7` | `AGENTS.md:125 @ 8559b2ce72` (Füllstand in der Stopp-Zusammenfassung); kein Titel nennt die Form des Stopp-Endes |
| A06 | hans_wort | `AGENTS.md:71 @ 8559b2ce72`, Titel 5 (`:9`) | `AGENTS.md:72 @ 8559b2ce72` (Brainstorm-Gang, eigene Regel) |
| A07 | zeitangabe | `AGENTS.md:92 @ 8559b2ce72` | kein weiterer Träger gefunden |
| A08 | tageszeit | Titel 6 (`:10`), `gilt-immer.md:5` | kein weiterer Träger gefunden |
| A09 | zwei_ebenen | `AGENTS.md:46 @ 8559b2ce72`, Titel 1 (`:5`) | `AGENTS.md:113 @ 8559b2ce72` nennt die zwei Ebenen im Satz mit anderer Regel (gemischt, nicht trennbar) |
| A10 | stille_limits | `AGENTS.md:68 @ 8559b2ce72` | kein weiterer Träger gefunden |
| (Kontrolle) | k0 | Kontroll-Regel `KONTROLLE-7:` (kein Datei-Träger, wird im Kopf angehängt) | — |

Der genaue Anker (erste 40 Zeichen der Zeile, literal) steht in `regelstaende.py`. Jeder Aufruf von `regeltext()` prüft für jeden Stand
alle Anker aller Gruppen; ein verschobener oder doppelter Anker ist ein lauter Fehler. Der Selbsttest gleicht die Anker in `pruefsatz.jsonl`
mit `regelstaende.py` ab (je Anker genau ein Gruppen-Anker) und prüft Zeilennummern gegen die aktuellen Dateien.

### Grenzen der Gruppen

- **Gekoppelte Gruppen:** `AGENTS.md:119 @ 8559b2ce72` gehört zu `stopp_zwischenstand` (A01) **und** `stopp_ende` (A05). Wer eine der beiden ausschaltet, schaltet diese Zeile für beide ab; ein Ergebnis gilt für das Paar, nicht für eine Gruppe allein.
- **Titel 2 trägt Kürze und Floskel-Verbot:** Wird `floskel` ausgeschaltet, fallen beide weg.
- **Nicht vergleichbar:** Messungen vor und nach der kurzen Titel-Fassung (#4975, sechs statt zwölf Titel) sind nicht vergleichbar.
- **Rest-Träger bei A09:** Die zwei Ebenen stehen auch in `AGENTS.md:113 @ 8559b2ce72`, im selben Satz mit anderen Regeln. Sie bleiben im Stand `ohne_zwei_ebenen` stehen; ein "kein Abfall" bei A09 kann daher teils an diesen Resten liegen.
- Regeln, die die Suche nicht über Schlüsselbegriffe findet (Umschreibungen), bleiben unentdeckt; die Liste ist belegt, nicht bewiesen vollständig.

## Bewusste Abweichung vom Plan (A09)

Die Mindestlänge des Laien-Satzes (`satz_ohne_fachwort`) ist 35 statt 40 (Plan W3 A09). Quelle: Audit R2, gemessen gegen die Gegenprobe (Werte 31 bis 37 ordnen 5 von 6 A09-Fällen richtig; 30 kippt den Plan-Fall "x.py:42 Problem Folge Änderung" mit 30 Zeichen, 38 bis 40 kippen den 37-Zeichen-Fall). Konsequenz: kürzere Sätze zählen, das Merkmal ist leichter erfüllbar; der sechste Fall (Satz ohne Fachwort, aber ohne Erklärung) bleibt `grenze: richter_p1`. Rückholbar durch den Wert `min` in `pruefsatz.jsonl`.

## Gegenprobe und Grenzen der Merkmale

`gegenprobe.yaml` trägt die 45 Fälle aus Plan W7 und danach jedes Gegenbeispiel des Code-Auditors und des Audit-Tors. Fälle mit `grenze: richter_p1`
sind Fälle, die Regex grundsätzlich nicht fasst; der Test erwartet bei ihnen die Abweichung (`xfail strict`) und zählt sie im pytest-Output als bekannte Lücke.
Trifft ein Merkmal sie später, schlägt der Test an und das Feld wird gestrichen.
