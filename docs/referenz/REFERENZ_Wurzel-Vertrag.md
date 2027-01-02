> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Bauplan:** [BAUPLAN_SYS-BAUSYSTEM-01](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01.md) · **Konzept:** [KONZEPT_SYS-BAUSYSTEM-01](../../_archive/vorhaben/KONZEPT_SYS-BAUSYSTEM-01.md)

# Wurzel-Vertrag — die Wurzeln des Bau-Systems

> **Nachtrag 2026-12-05 (Welle `W-KSBAU-2`, Etappen 2.1/2.1a, #3544):** Es gibt eine **fünfte Wurzel `papier_root`** und die **eine Ort-Einstellung `KS_SYSTEM_ORT`** — §7. Die §§2–6 sprechen weiter von den vier ursprünglichen Wurzeln.

> **Status:** Geltend ab 2026-08-14 (Welle `W-BAUSYS-S0-1`, Hans-Bau-Go 2026-08-14). **Reine Festlegung, kein Code.**
> **✅ Vollständig entschieden.** Der letzte offene Punkt — der Standardwert von `control_root` — ist am 2026-08-15 von Hans entschieden (§3.1).
> **Zweck:** Das Bau-System sagt heute „das Repo" und meint damit **vier** verschiedene Dinge, die zufällig meist zusammenfallen. Dieser Vertrag benennt die vier, grenzt sie ab und legt fest, wer jede beantwortet. Alle späteren Wellen von `SYS-BAUSYSTEM-01` sprechen diese Begriffe.
> **Stand:** 2026-08-14 · **Prüfkette vollständig, beide zulässigen Runden verbraucht.** Runde 1: NO-GO/NO-GO (Zählung falsch → §2 und §6 neu). Runde 2: NO-GO/GO — zwei Einwände, einer eingearbeitet (§2.1 dritte Antwort), einer als Entscheidung an Hans (§3.1).

## Für Hans in drei Sätzen

Wenn ein Werkzeug „das Repo" sagt, meint es in Wahrheit vier verschiedene Dinge: **welches Bau-System läuft**, **welcher Baum wird bearbeitet**, **worin wird geprüft**, **wo liegen Schlösser und Protokolle**. Solange alles im selben Ordner liegt, fällt das nicht auf. **Bei uns fällt es schon auf** — dieselbe Frage „welches Bau-System läuft" wird an drei Stellen anders beantwortet als an sieben anderen, und das hat bereits einmal das ganze Reno-Team blockiert (§2).

---

## 1. Die vier Wurzeln

| Wurzel | Die Frage, die sie beantwortet | Heute beantwortet durch | Nach S0-2 beantwortet durch |
|---|---|---|---|
| **`control_root`** | Welche **Fassung des Bau-Systems** gilt gerade — Module **und** Rollen **und** Regeln? | **drei konkurrierende Antworten** (§2) | **eine** Antwort, benannt als `--control-root`; **Vorgabe = veröffentlichte Fassung** (Hans 2026-08-15, §3.1) |
| **`workspace_root`** | Welcher Baum wird **bearbeitet**? | gar nicht — es gibt keinen Begriff dafür | Auflöser: Parameter > Umgebung > Vorgabe |
| **`test_root`** | Worin wird **geprüft**? | `pytest.ini` (`testpaths = tests`), relativ zum Aufruf-Verzeichnis | Auflöser, Vorgabe = `workspace_root` |
| **`state_root`** | Wo liegen **Schlösser und Protokolle**? | feste Zeichenkette `G:/01_Agent` in den Modulen, in **drei** verschiedenen Bauarten (§4) | Auflöser, Vorgabe = heutiger Hauptordner |
| **`papier_root`** *(2026-12-05, §7)* | Wo liegen die **Papiere**? | `__file__`-Wurzeln und feste Pfade je Skript (Umstellung: Etappe 2.2) | Auflöser: Parameter > `KS_PAPIER_ROOT` > Vorgabe = `workspace_root` |

> **✅ Die rechte Spalte ist gebaut (2026-08-15, Welle `W-BAUSYS-S0-2`):**
> `scripts/wurzeln.py` · `aufloesen(__file__, …)` liefert alle vier Werte **samt
> Herkunft** (`parameter`/`umgebung`/`vorgabe`). **Der Vertrag beschreibt damit
> keinen Plan mehr, sondern lauffähigen Code.** Was er weiterhin NICHT
> entscheidet, steht unverändert in §5 — insbesondere: **wer die Wurzeln
> durchreicht** (Phase B). Der Auflöser hat heute **keinen Konsumenten**.
> Ausgeführte Ketten + die beim Bau gemessenen Abweichungen:
> [BAUPLAN §S0-2](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01.md).

> **Nachtrag 2026-10-09 (Welle `W-ZIELBILD-ORT-1`, [BAUPLAN_SYS-ZIELBILD-01](../../_archive/vorhaben/BAUPLAN_SYS-ZIELBILD-01.md)) — woher die Vorgabe kommt:**
> Die Vorgabe für `control_root` (veröffentlichte Fassung) und `state_root` (Hauptordner) steht **nicht mehr als Pfad in einer Datei**.
> `scripts/wurzeln.py` **findet** sie (`_finde_bau_system_standort`): Ort der Datei `wurzeln.py` → gemeinsamer Git-Ordner (`git rev-parse --path-format=absolute --git-common-dir`, Git ≥ 2.31.0) → dessen Elternordner. Die zwei Bau-System-Zeilen der Bereichs-Tabelle `scripts/hooks/schreibbereiche.json` tragen dafür weder `standort` noch `rolle`.
> Für diesen einen Git-Aufruf werden die Git-Variablen der Umgebung ausgeblendet (`GIT_DIR`, `GIT_COMMON_DIR` und die übrigen fünf Leck-Variablen, `wurzeln._GIT_LEAK_VARS`; Hans 2026-10-09, O10).
> Ist der Ort nicht bestimmbar (git fehlt, kein Git-Bestand, Git-Ordner ausgelagert), bricht das Laden laut ab — kein Rückfall auf Tabelle, Literal oder Umgebung.
> **Grundsatz: nur finden, nie setzen — mit genau einer benannten Ausnahme** (Hans 2026-10-09, O9), **nur für die Prüf-Kopie beim Veröffentlichen:** `scripts/welle_merge.py` (`_make_isolated_candidate`) legt beim Anlegen der Kopie eine Vermerk-Datei mit dem echten Hauptordner in den Git-Ordner der Kopie (`<Kopie>/.git/ks_hauptordner`, eine Zeile; Name: `wurzeln.HAUPTORDNER_VERMERK`). Die Orts-Stelle liest sie im gefundenen Git-Ordner; ist sie da, gilt ihr Inhalt statt des Elternordners. Ein vorhandener, aber leerer oder unbrauchbarer Vermerk bricht laut ab. Grund der Ausnahme: Der Elternordner des Git-Ordners der Kopie ist ein Wegwerf-Ordner ohne Dateien und ohne Sperrtafel. Der Vermerk verschwindet mit der Kopie; kein anderes Werkzeug schreibt ihn.
> Die Vorrang-Ketten der vier Wurzeln (Parameter > Umgebung > Vorgabe, `KS_TAFEL_ROOT`) sind unverändert.

**Die Reihenfolge ist keine Rangfolge.** Die vier sind unabhängig; jede darf auf einen anderen Ort zeigen. Der heutige Zustand ist der Sonderfall, in dem drei von vieren zufällig gleich sind.

## 2. Warum das kein Gedankenspiel ist — `control_root` hat heute **zwei** Antworten

*(Dieser Abschnitt ist die Fassung nach dem Prüflauf vom 2026-08-14. Die erste Fassung behauptete, `control_root` sei bei Set-R schlicht der Renovierungs-Baum. **Das war falsch** — beide Prüfer wiesen die Zählung zurück, und beim Nachmessen kam ein schärferer Befund heraus als der, den der Vertrag beschreiben wollte.)*

Im Bau-System stehen **drei verschiedene Mechanismen** nebeneinander, die dieselbe Frage beantworten — welche Fassung des Bau-Systems gerade gilt:

| Mechanismus | Antwort im Normalbetrieb | Wer so arbeitet |
|---|---|---|
| `code_root.repo_root(__file__)` | der Baum, in dem die **aufrufende Datei** liegt | **sieben** Dateien (§6.1) |
| eigenes `_code_root(main_root)` | der **Hauptordner** `G:/01_Agent` | **drei** Dateien (§6.2) |
| **Arbeitsverzeichnis** (Rollen + Regeln) | der Ordner, aus dem **gestartet** wurde | Rollen-Auflösung + `opencode.json` (§2.1) |

Die zweite Bauart ist wörtlich das, wogegen `code_root` gebaut wurde. Ihr Kopf verbietet die Ableitung *„aus `sys.path`, CWD, ENV oder einer `MAIN_ROOT`-Konstante"* (`scripts/code_root.py:11-13`) — und genau eine `MAIN_ROOT`-Konstante ist die Bedingung in `scripts/welle_locks.py:188-193`, `scripts/reno_claim.py:57-60` und `scripts/renovation_transport.py:105-110`.

**Das ist kein Schönheitsfehler — es hat bereits zugeschlagen.** `scripts/reno_claim.py:76-83` hält den Fall im Klartext fest: das Skript läuft aus dem Worktree, lädt sein Prüf-Modul aber aus dem Hauptordner, und zwischen Bau und Veröffentlichung klafft ein Fenster, in dem der neue Aufruf auf die alte Fassung trifft:

> *„Ohne diesen Rückfall ist JEDER Reno-Claim tot — einschließlich des Claims, den man braucht, um den Fix zu veröffentlichen."*

**Für Hans in zwei Sätzen:** Ein Werkzeug führt seinen eigenen Code aus dem Renovierungs-Baum aus, holt sich sein Prüfteil aber aus dem Hauptordner. Solange beide gleich sind, merkt es niemand; sobald sie auseinanderlaufen, blockiert sich das Set selbst.

**Und `state_root` fällt zusätzlich auseinander:** Dieselbe Ausführung schreibt ihre Schlösser fest nach `G:/01_Agent/welle_locks.json` (`utils.py:901`, `welle_claim_preflight.py:78`, `safe_plan_doc_edit.py:52` — alle drei im Repo-Wurzelverzeichnis, nicht unter `scripts/`).

**Damit ist der Vertrag keine Vorratshaltung für ein zweites Projekt**, sondern die Sprache für einen Bruch, der heute schon Schaden anrichtet.

### 2.1 Die dritte Antwort — `control_root` ist mehr als der Python-Ladeort

*(Nachgetragen 2026-08-14 auf Einwand des Prüfers `gpt-5.6-sol` in Runde 2, nachgemessen und übernommen.)*

**`code_root` beantwortet ausdrücklich nur den Code-Ladeort** — es grenzt sich in seinem eigenen Kopf gegen Nachbar-Themen ab (`scripts/code_root.py:23-30`). Zum Bau-System gehören aber zwei weitere Dinge, die aus einer *anderen* Fassung stammen können:

- **Rollen.** `scripts/cli_adapter.py:999` löst gegen das **Arbeitsverzeichnis** auf, nicht gegen die Datei. Der Code sagt es selbst in Großbuchstaben: *„MASSGEBLICH IST DAS ARBEITSVERZEICHNIS, nicht diese Datei"* (`:985`) — weil OpenCode `.opencode/agent/` gegen sein CWD auflöst.
- **Regeln.** `opencode.json:3-7` benennt die Start-Lektüre (`agents/_kernel.md`, `AGENTS.md`, `regeln/bei-regel-kern-und-memory-pflege/regel_prioritaeten_skala_p0_p3_2026-11-15_ticket-1978.md`) — und zwar die Fassung, die im Arbeitsverzeichnis liegt.

**Folge für den Vertrag:** `control_root` ist **nicht** gleich `code_root`. Es ist die Frage nach der Fassung des **ganzen** Apparats — Python-Module *und* Rollen *und* Regeln. `code_root` beantwortet heute nur den ersten Teil; die anderen beiden folgen dem Arbeitsverzeichnis.

**Praktisch heißt das:** Ein Lauf kann seine Python-Mechanik aus dem einen Baum ziehen und seine Rolle plus Regelwerk aus einem anderen — ohne dass irgendwo ein Widerspruch gemeldet würde. **Wer `control_root` durchreicht, muss alle drei Teile meinen.** Wie das mechanisch geht, ist S0-2 und Phase B (S1-3 legt die Verzeichnis-Verknüpfung genau dafür).

## 3. Weg C — die Festlegung für `control_root`

**Hans-Entscheid 2026-08-12, Punkt 3** (`KONZEPT_SYS-BAUSYSTEM-01:298`):

> `control_root` wird ein **benannter Parameter**; Standard = stabile Fassung, `--control-root .` für die Renovierung des Bau-Systems selbst.

**Unstrittig:**

- **`--control-root <pfad>`** ist der ausdrückliche Griff auf eine andere Fassung — der einzige Weg, die Vorgabe zu verlassen.
- **Verworfen bleiben** die beiden Alternativen aus der Konzeptphase: `control_root` aus der Umgebung zu ziehen (unsichtbar im Aufruf, nicht nachvollziehbar im Protokoll) und `control_root` fest an `workspace_root` zu koppeln (macht die Renovierung des Bau-Systems selbst unmöglich).

### 3.1 ✅ Entschieden 2026-08-15 — die Vorgabe ist die **veröffentlichte Fassung**

> **Hans-Entscheid 2026-08-15:** Ohne Angabe gilt das Werkzeug in der **veröffentlichten** Fassung. Wer das Bau-System selbst umbaut, sagt es ausdrücklich per `--control-root`.
>
> **Was sich dadurch ändert:** §4.1 Punkt 3 unten ist nachgezogen — `code_root` bleibt der Weg, die Fassung zu **finden**, ist aber nicht mehr die Vorgabe. **Was bleibt:** die `__file__`-Verankerung (Punkt 1) und die Rolle von `code_root` für `control_root` (§4).
>
> **Warum so entschieden:** Ein Set, das mit halbfertigem Werkzeug arbeitet, merkt es nicht — ein Set, das den Schalter setzen muss, weiß, was es tut. Der Preis (eigene Werkzeug-Änderungen nur über den Schalter testbar) ist sichtbar und benannt; der Preis der Gegenrichtung wäre unsichtbar.
>
> Die Herleitung und die Gegenlage stehen unverändert unten — sie bleiben lesbar, damit die Entscheidung nachvollziehbar ist und nicht als Selbstverständlichkeit erscheint.

*(Aufgeworfen vom Prüfer `gpt-5.6-sol` in Runde 2 des S0-1-Prüflaufs; beide zulässigen Runden waren verbraucht, deshalb ging der Punkt als blockierter Entscheidungspunkt an Hans.)*

Eine erste Fassung dieses Abschnitts setzte als Vorgabe *„die Fassung, in der die aufrufende Datei liegt"* — also `code_root` — und nannte das *„kein Verhaltenswechsel"*. **Beides trifft nicht:**

- Der Hans-Entscheid sagt *„Standard = **stabile** Fassung"*, und `--control-root .` als Sonderweg für die Selbst-Renovierung heißt im Umkehrschluss: **die Vorgabe ist nicht das aktuelle Verzeichnis.**
- Drei Skripte laden im Normalbetrieb **absichtlich** aus dem Hauptordner (`scripts/reno_claim.py:53-68` und die zwei Spiegel, §6.2). Eine Vorgabe „Ort der aufrufenden Datei" würde deren Normalbetrieb umdrehen — das **ist** ein Verhaltenswechsel.

**Der Kern des Konflikts:** Zwei berechtigte Vorgaben stoßen aufeinander.

| Vorgabe | Gut für | Schlecht für |
|---|---|---|
| **Baum der Datei** (`code_root` heute) | ein Set testet den Code, den es **selbst** gerade ändert — dafür wurde `code_root` gebaut | ein Set arbeitet unbemerkt mit halbfertiger Bau-Mechanik |
| **Hauptordner** (die drei Skripte heute) | verlässliche, veröffentlichte Fassung; keine halbfertigen Werkzeuge | genau der Ausrollungs-Riss aus §2 — die Reparatur erreicht sich selbst nicht |

**Beide Antworten sind heute im Einsatz, und beide haben einen belegten Grund.** Welche die Vorgabe wird — oder ob sie sich nach Lage unterscheidet (Selbst-Renovierung vs. Fremdprojekt-Bau) —, entscheidet **Hans**. Bis dahin bleibt Weg C hier ohne Vorgabe festgeschrieben: der **Parameter** steht, sein **Standardwert** ist offen.

## 4. Pflicht-Abschnitt: das Verhältnis zu `scripts/code_root.py`

*(Lücke gemeldet von set-r-2 am 2026-08-13, nachgemessen und angenommen.)*

**`code_root` ist kein Vorgänger, den S0-2 ablöst — es ist bereits die Antwort auf `control_root`.** Sein eigener Kopf zieht die Grenze:

> *„WAS SICH NICHT ÄNDERT: nur der CODE-Ladeort. Die DATEN-Pfade (`welle_locks.json`, Fahrplan, Erledigt-Archiv) stehen als Konstanten in den Modulen selbst (`MAIN_ROOT`/`DEFAULT_MAIN_ROOT`) und bleiben unverändert auf dem Hauptordner."*

In der Sprache dieses Vertrags: **`code_root` beantwortet `control_root`, die `MAIN_ROOT`-Konstanten beantworten `state_root`.** Über `workspace_root` und `test_root` sagt es nichts — dafür wurde es nie gebaut.

### 4.1 Vier bindende Folgerungen

1. **Die `__file__`-Verankerung bleibt unangetastet.** Sie ist gegen Henne-Ei gebaut: *„nie aus `sys.path`, CWD, ENV oder einer `MAIN_ROOT`-Konstante. Sonst hinge die Reparatur an genau dem Mechanismus, den sie repariert."* Wer sie durch einen Parameter ersetzt, holt den Fehler zurück, gegen den sie entstand — **ein Set testete sonst nie den Code, den es gerade selbst geändert hat** (`scripts/code_root.py:8`).
2. **Die Auflösung aus Parameter/Umgebung/Vorgabe gilt `workspace_root`, `test_root` und `state_root` — nicht `control_root`.** Der scheinbare Widerspruch („dasselbe Modul mit gegenteiliger Regel") ist keiner: es sind zwei Fragen, nicht zwei Antworten auf dieselbe.
3. **`code_root` wird umhüllt, nicht ersetzt** — aber es ist **nicht** die Vorgabe *(nachgezogen 2026-08-15 nach dem Hans-Entscheid in §3.1; die frühere Fassung setzte `code_root.repo_root(__file__)` als Vorgabe und ist damit überholt)*. Der Auflöser aus S0-2 liefert für `control_root` die **veröffentlichte** Fassung; `code_root` bleibt der henne-ei-freie Weg, einen Baum überhaupt zu **finden**, und ist die Antwort im Schalter-Fall `--control-root .`.
4. **`code_root` ist die kanonische Quelle — die drei Neben-Antworten sind der Fehler, nicht die Vielfalt.** Wo heute ein eigenes `_code_root(main_root)` steht (§6.2), gilt es abzulösen, nicht zu erhalten. Welche Welle das tut, entscheidet der Bauplan; dieser Vertrag hält nur fest, dass es **eine** Antwort geben muss.
5. **Sieben Konsumenten hängen daran, drei weitere Stellen konkurrieren mit ihm** (gemessen 2026-08-14, §6). Jede Änderung an seinem Vertrag trifft sie alle — deshalb steht die Datei in der Datei-Liste des Bauplans.

### 4.2 Was `code_root` ausdrücklich **nicht** ist

Sein eigener Kopf grenzt zwei Nachbarn ab, die leicht verwechselt werden:

| Modul | Beantwortet | Gehört zu |
|---|---|---|
| `scripts/ks_paths.py` | benutzer-/profilabhängige Pfade (`~/.claude/…`, Plugin-Skills, Codex-Zustand) | **keine** der vier Wurzeln — Maschinen-Umgebung |
| `scripts/doc_paths.py` | Erlaubnis-Liste der Doc-Anzeige-Wurzeln | Konsument von `state_root`, keine eigene Wurzel |

## 5. Was dieser Vertrag **nicht** entscheidet

Ausdrücklich offen, damit keine spätere Welle sich auf eine Festlegung beruft, die hier nicht steht:

- **Wie der Auflöser gebaut wird** — Modulname, Signatur, Vorrang-Prüfung: S0-2.
- **Wer die Wurzeln durchreicht** — Adapter, Bau-Funktion, Ablauf-Graph: Phase B.
- **Wie `state_root` seine drei Bauarten vereinheitlicht** — S3.
- **Ob das Bau-System ein eigenes Repo bekommt** — Phase E, zuletzt.

## 6. Beleglage (gemessen 2026-08-14)

### 6.1 Sieben echte Konsumenten von `code_root`

Gezählt wurde, wer das Modul **importiert** — nicht, wer den Namen erwähnt:

`scripts/brief_preflight.py` · `scripts/doc_sweep_engine.py` · `scripts/handoff_engine.py` · `scripts/hygiene_checks.py` · `scripts/session_briefing.py` · `scripts/welle_abschluss_engine.py` · `welle_claim_preflight.py` *(im Repo-Wurzelverzeichnis)*

**Zwei frühere Zählungen waren falsch, beide auf dieselbe Weise.** Der Bauplan nannte „zwölf Dateien", die erste Fassung dieses Vertrags „elf Konsumenten". Beide zählten **Text-Treffer** auf die Zeichenfolge `code_root` statt Importe. Vier der so mitgezählten Dateien konsumieren das Modul **nicht** — sie sind das Gegenteil davon (§6.2). Beide Prüfer haben das unabhängig voneinander beanstandet; der Befund ist nachgemessen und übernommen.

### 6.2 Die vier Mitzähler — und warum sie ein Befund sind, kein Zählfehler

| Datei | Was sie stattdessen hat | Antwort im Normalbetrieb |
|---|---|---|
| `scripts/welle_locks.py:188-193` | eigenes `_code_root(main_root)` | **Hauptordner** |
| `scripts/reno_claim.py:57-60` | eigenes `_code_root(main_root)` | **Hauptordner** |
| `scripts/renovation_transport.py:105-110` | eigenes `_code_root(main_root)` | **Hauptordner** |
| `scripts/reno_doc_paths.py:263-266` | eigenes `_repo_root()` über `__file__` | Baum der Datei — inhaltlich wie `code_root`, nur als Zweitausführung |

Die ersten drei sind der zweite Mechanismus aus §2. Die vierte ist eine Kopie dessen, was `code_root` bereits leistet.

**Für S0-2 heißt das:** Der Auflöser hat nicht ein Modul zu umhüllen, sondern **vier Stellen zusammenzuführen** — und drei davon beantworten `control_root` heute anders als die kanonische Quelle.

### 6.3 `state_root` in drei Bauarten

Dieselbe Zeichenkette `G:/01_Agent`, drei verschiedene Grade von Übersteuerbarkeit. **Alle Pfade repo-relativ** — was ohne `scripts/` steht, liegt im Repo-Wurzelverzeichnis:

| Bauart | Beispiele | Übersteuerbar |
|---|---|---|
| aus der Umgebung | `scripts/board_render.py:52` · `scripts/doc_paths.py:25` · `scripts/cost_render.py:42` · `scripts/gate_vorflug_backtest.py:44` | `KS_MAIN_ROOT` |
| aus der Umgebung, **zweiter Name** *(nachgetragen 2026-08-15 beim Bau von S0-2)* | `scripts/brief_preflight.py` · `scripts/reno_claim.py` · `scripts/reno_abschluss.py` · `scripts/session_briefing.py` · `scripts/welle_locks.py` · `scripts/welle_merge.py` · `scripts/welle_abschluss_engine.py` · `safe_plan_doc_edit.py` | **`MAIN_ROOT`** |
| Vorgabe + Schalter „nur für Tests" | `scripts/doc_sweep_engine.py:83-84` · `scripts/handoff_engine.py:60-61` · `scripts/brief_preflight.py:78` | `--main-root` |
| feste Zeichenkette | `utils.py` · `welle_claim_preflight.py:78` · `safe_plan_doc_edit.py:52` · `scripts/hygiene_checks.py:51` | **gar nicht** |

*(`utils.py:901` ist eine Besonderheit: die Konstante steht **innerhalb einer Funktion**, nicht auf Modulebene — sie ist damit auch für einen Umbau schlechter auffindbar als die übrigen.)*

**Der zweite Umgebungs-Name ist ein Fund von 2026-08-15, kein Schreibfehler oben.** Gemessen beim Bau von S0-2 (gezählt wurde, wer die Variable **liest** — nicht, wer den Namen erwähnt): **acht Dateien** lesen `MAIN_ROOT`, **sieben** lesen `KS_MAIN_ROOT`. Beide Gruppen halten sich für die einzige. Wer heute `KS_MAIN_ROOT` setzt, verschiebt die Anzeige-Kette und lässt die Workflow-Kette stehen — **ohne dass irgendwo etwas gemeldet würde**. Der Auflöser aus S0-2 liest deshalb beide und meldet den Widerspruch; die **Vereinheitlichung** bleibt bei S3 (§5).

**`test_root` heute:** `pytest.ini` setzt `testpaths = tests` und schließt vierzehn Bäume von der Suche aus. Die Angabe ist **relativ** — sie folgt dem Verzeichnis, in dem `pytest` startet, und ist damit heute schon an `workspace_root` gekoppelt, ohne dass es so heißt.

## 7. Fünfte Wurzel `papier_root` und die Ort-Einstellung `KS_SYSTEM_ORT` (2026-12-05, `W-KSBAU-2`, #3544)

Entscheide: K5 = (a) eigene Wurzel in `scripts/wurzeln.py` ([Vergleichslauf](../belege/3544_vergleich_2_0/README.md)); K6 = (A) **eine** Einstellung.

### 7.1 Code-Ort gegen Arbeits- und Papier-Ort

**Die Rolle „`tool_root`" (Ort des Codes, aus `__file__`) trägt `control_root`; es gibt keinen zweiten Namen.** `control_root` ist nach §3.1 die Fassung des Werkzeugs, wird nur aus dem Ort der Datei bestimmt (veröffentlichte Fassung über Git; `--control-root .` = Baum der Datei), hat keinen Umgebungs-Weg und wird von `KS_SYSTEM_ORT` **nicht** bewegt. Ort der Arbeit sind `workspace_root` und `papier_root`.

| Wurzel | Vorrang |
|---|---|
| `workspace_root` | Parameter > `REPO_ROOT` > Git-Baum um das Arbeitsverzeichnis > `<Ort>/Bau_System` (nur mit Einstellung) > Arbeitsverzeichnis |
| `test_root` | Parameter > `KS_TEST_ROOT` > `workspace_root` |
| `state_root` | Parameter > `KS_MAIN_ROOT` > `MAIN_ROOT` > `<Ort>/Bau_System` > über Git gefundener Hauptordner |
| `papier_root` | Parameter > `KS_PAPIER_ROOT` > `workspace_root` |

**Ein vorhandener Arbeitsbaum wird von der Einstellung nie umgelenkt** — sonst arbeitete eine Ticket-Sitzung still im Hauptordner. Liegt der Baum außerhalb des Orts, steht das in `meldungen`.

### 7.2 Die Ort-Einstellung

**Restzeilen-Register der Welle W-KSBAU-2** (Stand Abnahme 2026-12-07, gemessen mit der Messlatte, Abgleich je Datei in [`abgleich.md`](../belege/3544_abnahme/abgleich.md)). Jede Zeile der roten Zählarten in `scripts/` und `tests/` gehört zu genau einer Liste unten oder ist als OFFEN ausgewiesen; Dateien/Zeilen sind die Listen-Summen im Test (`tests/test_ks_bau_lauf_messung.py`).

| Teilbaum / Liste im Test | Dateien / Zeilen | Hauptgrund | Folgewelle |
|---|---|---|---|
| `RESTZEILEN_2_2_A` | 2 / 2 | `herzschlag.WORKTREES_VORGABE` (Runner-Teilkopie ohne `wurzeln.py`); `laufwerke.ZUSATZ_LAUFWERKE` (überwachtes Zusatz-Laufwerk G:, Hans 2026-12-12, #4205) | W-KSBAU-8 / keine |
| `RESTZEILEN_2_2_B1` | 1 / 1 | `papier_pfade.VORHABEN_ROOT` ist erklärte Quelle der Papier-Ordnung | W-KSBAU-3 |
| `RESTZEILEN_2_2_B2` | 2 / 2 | `pruef_freigabe.BESTAND` (Werkzeug-Belege), Runner-Label in `schlank_messung.py` | W-KSBAU-3 / W-KSBAU-5 |
| `RESTZEILEN_2_2_C` | 6 / 32 | Bench-Skript, Daten-Feldwerte, Runner-Label, Shell-Hinweise (kein reiner Text) | W-KSBAU-5 (Label), sonst keine |
| `RESTZEILEN_2_2_H` | 1 / 1 | Shell-Test nennt den festen Schutzpfad wörtlich (K4) | keine |
| `RESTZEILEN_2_3_B` | 1 / 8 | Node-Test: Eingabedaten (Sitzungs-Verzeichnisse) | keine |
| `RESTZEILEN_2_3_C12` (enthält `_FIXTURES`) | 20 / 303 | Testfälle und eingefrorene Papier-Kopien unter `tests/fixtures` (Docwacht, nie ändern) | keine |
| `RESTZEILEN_2_3_C34` | 6 / 7 | Tests nageln festen Ordner einer versionierten Datei fest; Schutzpfad K4 | keine (Task-Vorlagen seit W-KSBAU-8 Platzhalter) |
| `RESTZEILEN_2_3_A12` | 1 / 1 | Test bildet den Kern-Wortlaut mit Schutzpfad ab | keine |
| `RESTZEILEN_2_3_A34` | 2 / 16 | Messlatte-Test (Zähler-Eingaben) und Regelkarte-Test | keine |
| `RESTZEILEN_2_4_DX` | 21 / 47 | historische Belege in `docs/referenz`, Regeln (Schutz-/Herkunftszeilen), CI, Tools | keine (Belege) / Halt 4 |
| `RESTZEILEN_2_4_KR` | 10 / 38 | Kern-/Regel-/Hook-Texte mit Schutzpfad (Halt 4) | keine |
| `RESTZEILEN_2_5` | 1 / 1 | ein alter Bericht (`newsfeed.quellen_bericht.md`, historischer Beleg); die `*.task.xml` tragen seit W-KSBAU-8 den Platzhalter `{KS_SYSTEM_ORT}` | keine |

Zuordnung der weiteren Restzeilen, je Liste richtig genannt: `self_hosted` (Runner-Label, kein Ort; 22 Dateien / 52 Zeilen gesamt) → **W-KSBAU-5**; in `scripts/` und `tests/` stehen davon 8 Dateien / 13 Zeilen in `RESTZEILEN_2_2_B2` (`schlank_messung.py`), `RESTZEILEN_2_2_C` (`ci_testweg.py`, `schwer_messung.py`), `RESTZEILEN_2_3_C12` (`tests/_ort_hilfe.py` und drei Fixtures) und `RESTZEILEN_2_3_A34` (Messlatte-Test); die 14 Dateien / 39 Zeilen außerhalb (`.github` 9, `docs` 4, `tools` 1) sind im Abgleich nur als Summe ausgewiesen. Der `herzschlag.py`-Runner-Rückfall (`WORKTREES_VORGABE`) steht in `RESTZEILEN_2_2_A` → **W-KSBAU-8**; Task-Vorlagen (`docs/worker/*.task.xml`) in `RESTZEILEN_2_5` → **W-KSBAU-8**. In **keiner** Liste stehen nur die Harness-Konfiguration (`.claude/settings.json` mit 19 Hook-Aufrufen und 2 C23-Zeilen, `opencode.json` 4 Zeilen, `scripts/hooks/deny_policy.json` 5 Zeilen) → **W-KSBAU-6/8** (Halt 4) und `docs/tech/scripts/11s_lastwaechter.md` (1 Zeile C3): das sind die **OFFEN**-Dateien des Abgleichs.

`KS_SYSTEM_ORT` (Parameter `system_ort`, `--system-ort`) = der Ordner, der das ganze System trägt. Öffentliche Funktion: `wurzeln.systemorte()`; Herkunft je Ort (`parameter` · `umgebung` · `system_ort` · `vorgabe`). Wer nur den Hauptordner braucht, nimmt `wurzeln.hauptordner_ort()`: dieselbe Vorrang-Kette und Widerspruchsmeldung (auf stderr) für diesen einen Ort, ohne Dach und Fremd-Ordner zu lesen oder zu prüfen — deren noch nicht angelegte oder ungültige Werte stören nicht.

| Ort | mit Einstellung | ohne Einstellung (Lage des Hauptordners) | spezifische Variable |
|---|---|---|---|
| `system_ort` | der gesetzte Wert | Elternordner des Hauptordners | — |
| `hauptordner` | `<Ort>/Bau_System` | über Git gefunden | `KS_MAIN_ROOT`, `MAIN_ROOT` |
| `arbeitsordner_dach` | `<Hauptordner>.worktrees` | ebenso | `KS_WORKTREES_ROOT`, `KS_TICKET_WORKTREES` |
| `fremd_ordner` | `<Hauptordner>.fremd` | ebenso | `KS_FREMD_ABLAGE` |
| `installierte_kopie` | `<Ort>/ks-bau-installiert` | `<Elternordner>/ks-bau-installiert` | keine (`KS_BAU_HOME` ist nur der abgeleitete Name, nie Eingabe) |

- **Vorrang:** Parameter > spezifische Variable > `KS_SYSTEM_ORT` > Lage des Hauptordners. Eine spezifische Variable, die dem Ort widerspricht, gewinnt **und** steht in `meldungen`. `<Hauptordner>` in Dach und Fremd-Ordner ist der abgeleitete, nicht der per `KS_MAIN_ROOT` gesetzte.
- **Laut statt still:** `KS_SYSTEM_ORT` relativ, nicht laufwerks-absolut oder kein Verzeichnis → `WurzelFehler` beim ersten Gebrauch (`aufloesen`, `systemorte`, `hauptordner_ort`, `worktree_prefix_re`; Anzeige-Lauf exit 2); leer → wirkt nicht, wird gemeldet (`worktree_prefix_re` auf stderr). Ausdrücklich gesetzte spezifische Werte müssen Verzeichnisse sein, auch `KS_WORKTREES_ROOT` in `herzschlag.py` (absolut und vorhanden, sonst Umgebungsfehler, exit 2); abgeleitete Orte sind reine Adressen.
- **Fest eingebaute Vorgaben:** `wurzeln._WORKTREE_DAECHER` (für `worktree_prefix_re`) folgt beim Laden dem Ort. `herzschlag.py` leitet sein Arbeitsordner-Dach mit gesetzter Einstellung aus dem Ort ab (zweite Schreibung mit Gleichschritt-Test, weil der Runner nur eine Teil-Kopie ohne `wurzeln.py` holt). Ohne Einstellung gilt im vollen Baum die Lage aus `wurzeln.systemorte()`. **Restzeile:** ohne Einstellung **und** ohne `wurzeln.py` gilt weiter das Literal `herzschlag.WORKTREES_VORGABE`, denn `ks-herzschlag.yml` holt nur die Teil-Kopie, setzt keine Orts-Variable, und die Lage des Hauptordners ist daraus nicht ableitbar. Die Messlatte zählt diese Zeile weiter; Auflösung in W-KSBAU-8 (die Runner-Umgebung bekommt `KS_SYSTEM_ORT`). **Zweite Restzeile:** `papier_pfade.VORHABEN_ROOT` trägt das Literal `docs/vorhaben` offen, denn `papier_pfade.py` ist die erklärte Quelle der inneren Papier-Ordnung (Ort aus `wurzeln.papier_root`, Ordnung aus `papier_pfade`); die Messlatte zählt sie als ausgewiesene Restzeile (`RESTZEILEN_2_2_B1`, Zählart C5). **Dritte Restzeile:** `scripts/schlank_messung.py` vergleicht das GitHub-Runner-Label des Eigen-Runners wörtlich; es ist ein Bezeichner, kein Ort, und `wurzeln` kann es nicht liefern (`RESTZEILEN_2_2_B2`, Zählart SH). **Vierte Restzeile:** `pruef_freigabe.BESTAND` trägt das Literal unter `docs/belege` offen. Es sind Werkzeug-Belege der Modellkarte: ohne Wurzel-Parameter werden Karte, Bestand und Mess-Belege aus derselben Quelle gelesen (Werkzeug-Ort wie `modellkarte.py`), unabhängig von Arbeitsverzeichnis, `KS_PAPIER_ROOT` und `KS_SYSTEM_ORT`; die Seite klärt W-KSBAU-3 (`RESTZEILEN_2_2_B2`, Zählart C5). **Fünfte Restzeile:** `laufwerke.ZUSATZ_LAUFWERKE` trägt das überwachte Zusatz-Laufwerk G: offen als Ein-Tuple in Laufwerks-Schreibweise (`RESTZEILEN_2_2_A`, Zählart C24): es ist ein überwachtes Laufwerk, kein Werkstatt-Pfad; Quelle Hans 2026-12-12 (#4205), Konsequenz: die alte Platte bleibt überwacht, solange sie steckt, und ein fehlendes Laufwerk liefert in Prometheus nur keine Reihe; zum Abziehen die Leere-Tuple. **Blindstelle der Zählart C5:** `wurzeln.PAPIER_DOCS` mit `REL_VORHABEN`, `REL_BEFUNDE` und `REL_BELEGE` ist ebenfalls erklärte Quelle der Papier-Namen, setzt sie aber zusammen und ist deshalb für C5 unsichtbar, während das wertgleiche Literal in `papier_pfade.py` als Restzeile zählt. Eine Null dieser Zählart sagt über diese Quelle nichts.
- **Restzeilen aus Teilbaum 2.2-C** (`RESTZEILEN_2_2_C`; keine ist reiner Text, deshalb offen ausgewiesen statt zerlegt):

| Datei | Zählart (Zeilen) | Grund |
|---|---|---|
| `scripts/bench/pruefreihe2/lokal_server_start.ps1` | C3 (3), C5 (1) | feste Modell-Orte und der Vorlagen-Pfad sind Code |
| `scripts/bench/regelwirkung/README.md` | C5 (2) | zwei Shell-Befehle, die dem Nutzer den echten Pfad nennen |
| `scripts/code_eingang_docs.json` | C5 (16) | die Feldwerte `pfad` sind Daten, die ein Test gegen den Baum prüft |
| `scripts/regeln_quellen/MEMORY_archiv.md` | C5 (3) | Eingabe des erzeugten Regel-Verzeichnisses; eine Änderung verlangt dessen Neu-Erzeugung unter `regeln/` (Halt 4) |
| `scripts/ci_testweg.py` | SH (6) | GitHub-Runner-Label wörtlich im Code, ein Bezeichner, kein Ort |
| `scripts/schwer_messung.py` | SH (1) | GitHub-Runner-Label wörtlich im Code, ein Bezeichner, kein Ort |

- **Restzeile aus Teilbaum 2.2-H** (`RESTZEILEN_2_2_H`): `scripts/hooks/tests/test_generate_deny_policy.sh` (Zählart C3, 1 Zeile) prüft, dass genau der feste Schutzpfad aus §7.3 (K4) als Schlüssel-Ort erkannt wird; die Test-Eingabe muss ihn wörtlich nennen. Aus `deny_policy.json` abgeleitet, bliebe der Test auch dann grün, wenn der Eintrag sich dort verschöbe.
- **Restzeilen aus den Teilbäumen 2.3-B** (`RESTZEILEN_2_3_B`, 66 Testdateien): `tests/opencode_alltag.test.mjs` (Zählart C3, 8 Zeilen) übergibt dem Plugin feste Sitzungs-Verzeichnisse als Testdaten (Klasse iv: Fixture-Literal, kein Text); die Texte der übrigen Dateien nennen Rolle oder Kennung statt Pfad.
- **Restzeilen aus den Teilbäumen 2.3-C1/C2** (`RESTZEILEN_2_3_C12`, 48 Testdateien und `tests/_ort_hilfe.py`; Klasse iv/vi). Die übrigen Tests nehmen Probe-Orte aus `tests/_ort_hilfe.py` oder die Quelle, die auch der Code nutzt (`wurzeln`); eingefrorene Doku-Kopien tragen Platzhalter (`tests/fixtures/t5e6_doc_kopien/HERKUNFT.md`). **Ausnahme:** die `.md`-Papier-Kopien unter `tests/fixtures/` stehen unverändert auf dem Stand von `origin/main` (eingefrorene Kopie, die Docwacht prüft ihre Form bei jeder Änderung); ihre Literale sind als `RESTZEILEN_2_3_FIXTURES` ausgewiesen und gehen in `RESTZEILEN_2_3_C12` ein.

| Datei | Zählart (Zeilen) | Grund |
|---|---|---|
| `tests/test_agy_hooks_e712d.py` | C3 (1) | prüft die Sperre genau des festen Schutzpfads (§7.3, K4) |
| `tests/_ort_hilfe.py` | SH (1) | GitHub-Runner-Label, einmal wörtlich für alle Tests; ein Bezeichner, kein Ort |
| `tests/fixtures/ci_testweg/run{42498213290,42687992336,42937970910}_jobs.json` | SH (je 1) | aufgezeichnete GitHub-Antworten, deren Labels der geprüfte Code liest |
| `tests/fixtures/bauplaene_testdaten/liste_w-abbau-11.txt` | C5 (7) | echte Dateipfade, gegen die der Abbau-Wächter den Baum prüft |
| `tests/fixtures/worker_deadcode/dead.txt` | C5 (2) | aufgezeichnete Werkzeug-Ausgabe; der Archiv-Anteil ist der geprüfte Ausschluss |

- **Restzeilen aus den Teilbäumen 2.3-C3/C4** (`RESTZEILEN_2_3_C34`, 45 Testdateien; Klasse iv/vi). Die übrigen Tests nehmen Probe-Orte aus `tests/_ort_hilfe.py`, ein Probe-Laufwerk oder die Papier-Namen aus `wurzeln`. Geänderte `parametrize`-Werte tragen feste, ortsneutrale `ids`. Seit W-KSBAU-8 (8.3/8.5) entfallen: `tests/test_worker_{newsfeed_auftrag,neuerungen_beispiele,pr_tag,urteile,wackler}.py` (prüfen den Platzhalter `{KS_SYSTEM_ORT}`) und `tests/test_runner_namen.py` (liest den festen Sperrpfad aus der Workflow-Zeile, kein eigenes Literal).

| Datei | Zählart (Zeilen) | Grund |
|---|---|---|
| `tests/test_mainfolder.py` | C3 (1), C23 (1) | der feste Schutzpfad (§7.3, K4) und sein Sperr-Eintrag, je einmal wörtlich; die übrigen Schreibweisen der Fälle leiten sich daraus ab |
| `tests/test_pi_gate_adapter_shell.py` | C3 (1) | derselbe Schutzpfad als Eingabe der Shell-Lesegrenze |
| `tests/test_nachzug.py` | C23 (1) | die Sperr-Liste wird Eintrag für Eintrag mit `.claude/settings.json` verglichen |
| `tests/test_namensliste_register_konsistenz.py` | C3 (1) | geprüft wird, dass genau dieser beschlossene Ort nicht vorab als Produktions-Standort gilt |
| `tests/test_set_schalter.py` | C3 (1) | geprüft wird, dass genau der alte Arbeitsordner-Ort nicht mehr als Ticket-Ordner gilt |
| `tests/test_worker_systemzustand.py` | C24 (1) | pinnt die überwachten Laufwerke C:, Ort-Laufwerk, G: (Hans 2026-12-12, #4205) |

- **Restzeile aus den Teilbäumen 2.3-A1/A2** (`RESTZEILEN_2_3_A12`, 42 Testdateien; Klasse ii): `tests/test_kernumbau3_beispiele.py` (Zählart C3, 1 Zeile) nennt den festen Schutzpfad (§7.3, K4) einmal wörtlich, weil der Test den Kern-Wortlaut abbildet, der ihn nennt. Tests, deren Urteil nicht am Bestand hängen soll, legen ihre Plan-Papiere als Testdaten an (Naht: `REPO_ROOT` des Starters); Bestands-Tests lesen weiter die echten Papiere, nehmen die Basis aus `wurzeln.papier_basis()` (nie aus dem `__file__`-Ort des Tests) und bilden den Pfad aus den Papier-Namen in `wurzeln` (`REL_VORHABEN`, `REL_BEFUNDE`, `REL_BELEGE`, `ARCHIV_ORDNER`); in den Testbäumen der Wegwerf-Daten stehen dieselben Namen statt handgeteilter Literale.
- **Restzeilen aus den Teilbäumen 2.3-A3/A4** (`RESTZEILEN_2_3_A34`, 42 Testdateien; Klasse ii): `tests/test_ks_bau_lauf_messung.py` (C3 7, C23 3, C24 2, C5 2, SH 1) ist die Messlatte selbst; ihre Eingaben der Zähler-Tests müssen das Muster wörtlich tragen (Selbstausnahme). `tests/test_regelkarte_w_rk_2_beispiele.py` (C3, 1 Zeile) vergleicht die Beschreibung einer echten Regel, die den Hauptordner wörtlich nennt; aus `wurzeln` abgeleitet, lieferte die CI einen anderen Ort. Sonst gilt das Muster aus 2.3-A1/A2: Namen aus `wurzeln` (`REL_VORHABEN`, `REL_BEFUNDE`, `REL_BELEGE`, `ARCHIV_ORDNER`), Bestands-Tests mit `papier_basis()`, das Linux-Protokoll der Strace-Auswertung als eingefrorene Kopie `tests/fixtures/ks_bau_strace_auswertung/strace_echt.txt`.
- **Restzeilen aus den Teilbäumen 2.4-D1..D4 / 2.4-X** (`RESTZEILEN_2_4_DX`, 123 Papier- und Config-Dateien; je Datei Zählart, Zahl, Grund):
  - `.github/workflows/ks-tests-pc.yml`: (C3, 2): beabsichtigter Sperrpfad des Haupt-PC (Klasse K4) als letztes Glied der Kette `KS_RUNNER_SPERRPFAD` > `KS_SYSTEM_ORT` > fester Sperrpfad; die Probe nennt laut, welche Quelle griff (W-KSBAU-8 A2; auf dem Runner ist heute keine der Variablen gesetzt; `runs-on` gehört zu W-KSBAU-5).
  - `docs/referenz/REFERENZ_Fremd-Integritaet.md` (C3, 7): Ausgabe von `git worktree list` des App-Speichers als Beleg.
  - `docs/referenz/REFERENZ_Riegel_Fremdloesungs-Nachweis.md` (C3, 1): als bestätigte `Get-Location`-Ausgabe ausgewiesene historische Adresse; ein Beleg wird nicht umgeschrieben.
  - `docs/referenz/REFERENZ_Riegel_IST-Lage.md` (C3, 1): als bestätigte `pwd`-Ausgabe ausgewiesene historische Adresse; ein Beleg wird nicht umgeschrieben.
  - `docs/referenz/REFERENZ_Runner-Zustand.md` (C3, 2): Beispiel-Ausgabe des Runner-Zustands; der Schlüssel ist der gemessene Sperrpfad.
  - `docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_E3-Messung-Handarbeit.md`, `…_E3-Messung-zaehlbare-Sorten.md`, `docs/referenz/REFERENZ_SYS-HERKUNFT-01_Waechter-Historie.md` (je C3, 1): wörtliche CWD-Bestätigung (`git rev-parse`/`pwd`) alter Messberichte; ein Beleg wird nicht umgeschrieben.
  - `docs/referenz/REFERENZ_SYS-KREISERKENNUNG-01_Kontra-Pruefung.md` (C3, 1): wörtlich abgelegter Prüf-Auftrag.
  - `docs/referenz/REFERENZ_SYS-HERKUNFT-01_Herkunfts-Messung-1.md`, `…_Herkunfts-Messung-2.md` (je C3, 2): wörtliche CWD-Bestätigung und Lauf-Ort der gemessenen Läufe (historischer Beleg, aus `origin/main` wiederhergestellt; ein Beleg wird nicht umgeschrieben).
  - `docs/referenz/REFERENZ_SYS-TESTGATE-01_Ausgangslage-2026-08-16.md` (C3, 2), `…_Eichung-2026-08-17.md` (C3, 7): Arbeitsordner der Messläufe, Mess-Tabelle je Arbeitsordner, beobachteter Suchpfad-Eintrag des Beobachters und zwei Befund-Orte, md5-Pfad der Sperrliste (historischer Beleg, wiederhergestellt).
  - `docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_Zielort-Entscheid.md` (C3, 1): Messlauf `git rev-parse --git-common-dir` samt Ausgabe (historischer Beleg, wiederhergestellt).
  - `docs/referenz/REFERENZ_SYS-CONTROLPLANE-01_Landkarte.md` (C3, 1): Quellen-Ort des damaligen IST-Groundings im Kopf (historischer Beleg, wiederhergestellt).
  - `docs/referenz/REFERENZ_SYS-TESTGATE-01_Messung-2026-08-28.md` (C3, 1): gemessener fester, geteilter Pfad eines Tests außerhalb des Repos (historischer Beleg, wiederhergestellt).
  - `docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Betrieb.md` (C3, 1): am 2026-07-13 selbst getestete Arbeitsordner des Codex-Schreib-Bugs (historischer Beleg, wiederhergestellt).
  - Fundstellen ohne Laufwerksbuchstaben, die die Messlatte nicht zählt und die als zitierter Beleg oder Gegenstand der Aussage stehen bleiben: `docs/referenz/REFERENZ_Pruefer-Auswahl-und-Wechsel.md` (Zeile 251: die gemessen wirkungslose Konfigurationszeile `*/01_Agent/welle_locks.json: allow`, Messung 2026-08-15) · `docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_E3-Messung-zaehlbare-Sorten.md` (Zeilen 59 und 191: zitierte Fundstelle `python3 /g/01_Agent/integrity_check.py` aus `.claude/settings.local.json:6`; die Zeile 17, CWD-Bestätigung, ist die gezählte C3-Zeile) · `docs/referenz/REFERENZ_W-NEU-5_Codex-Hook-Enforcement.md` (Zeilen 50 und 55: Konfigurations-Fragment und Beobachtung der Codex-Config in der dort gebrauchten Schreibweise; Zeile 202: der Befund nennt `01_Agent`-Pfade als Gegenstand) · `docs/referenz/REFERENZ_Bausystem-Kartierung-2026-09.md` (Zeilen 102, 155, 156: der Befund-Katalog nennt die festen `01_Agent/`-Pfade als Gegenstand der Bündel) · `docs/tech/scripts/16_herzschlag.md` (Zeile 12: `/g/…` nur als Beispiel der Git-Bash-Umsetzung, kein Werkstatt-Ort).
  - `docs/referenz/REFERENZ_Wurzel-Vertrag.md` (C3 5, C23 1): der Vertrag nennt die festen Zeichenketten als Gegenstand und den Schutzpfad.
  - `docs/tech/SCRIPTS.md` (C3 3, C23 1, C24 1): Schutzpfad der Anmeldedatei, Muster der Messlatte selbst und zwei historische CWD-Belegzeilen alter Befund-Katalog-Einträge.
  - `tools/monitoring/grafana/einrichten_clickhouse.ps1` (C3, 1): beabsichtigter fester Ort der veröffentlichten Fassung (Hauptordner des Haupt-PC); ein Papier-Paket ändert kein Code-Verhalten.
  - `tools/po_kontext_messung/e6_messung.py` (C3, 1): fester Ort des Fremd-Projekts Produktions_Ordnung im Code; Verhalten bleibt, Ablösung gehört in die Code-Etappe.
  - `tools/monitoring/grafana/dashboards/provider.yaml`: der Pfad ist seit #4205 fest auf den D:-Hauptordner gesetzt (Dashboard-Ordner der versionierten Grafana-Konfiguration); die Messlatte zählt nur G:-Muster (C3: G: mit folgendem Schrägstrich, C24: G: in Anführungszeichen), den D:-Pfad also nicht — der feste Maschinen-Pfad bleibt und ist hier vermerkt; ein Ersatz bräuchte weiter eine Maschinen-Variable (andere Etappe).
- **Restzeilen aus den Teilbäumen 2.4-K / 2.4-R1..R4** (`RESTZEILEN_2_4_KR`, 91 Dateien: Kern, Agent-Specs, Plugins, `regeln/`; Zählart C3, dazu C23 2; Halt 4 mit Halte-Tafel h4=aus, Draft-first durch Diff und Audit). Die Rolle `ks-code-auditor` ist seit #3639 (W-AR-7) archiviert und zählt nicht mehr. Umgestellt (Klasse B, ortsneutral): in `feedback_hauptordner_nie_handedit.md` die Ticket-Ordner-, `git -C`- und Pfad-Formen (`<Hauptordner>`, `<Hauptordner>.worktrees/<nr>`; die Datei nennt den Hauptordner einmal mit seinem festen Schutzort) sowie in `regel_bau_phasen_start_preflight_dispatch`, `regel_bau_weg_ticket_graph`, `regel_session_start_ende_rehydrate` die Angabe `<Hauptordner>.worktrees/<nr>`. **Restzeilen nach Klasse:** (S) Schutz auf festen Ort, den der Hook `.claude/settings.json` fest schützt (Set-Entscheid: Auflösung W-KSBAU-6/8): `AGENTS.md` (2: Schlüssel-Datei und Hauptordner), Wegweiser `bei-werkzeug-shell-und-git-nutzung.md` (2: die erzeugte Hauptordner-Zeile und der Writers-Room-Ordner), `feedback_hauptordner_nie_handedit.md` (13: Beschreibung, Kern-Regel-Satz, Herkunfts- und Ablöse-Zeilen), `reference_ks_enforcement_surface` (C3 1, C23 2: Sperrliste und Hauptordner-Sperre), `regel_session_start_ende_rehydrate` (1: Read-Sperre der Schlüssel-Datei), `project_writers_room_ordner_kein_ks` (9: Hans' eigener Ordner als Schutz, dazu Herkunft). (H) historische Herkunft/Beleg: `project_kalter_stern_setup.md` (4: gemessener Befund, Herkunft und Ablöse-Zeile über den Fremd-Ordner des Produkt-Repos und `Kalter_Stern_User`, der keinen Bezug zum System-Ort hat; ⚠ Ermessen: die Zeilen zum Ort „Arbeitsordner“ und `cost_log.json` sind Beschreibung eines fremden Orts, nicht ortsneutral formulierbar), `feedback_hook_text_lauf_pruefen` (1: gemessene Ablöse-Zeile). (R) Regel über Pfad-Formen: `agents/_subagent_briefing_reminder.md` (1). **Fundstellen ohne Laufwerksbuchstaben, die die Messlatte nicht zählt und die stehen bleiben:** `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/feedback_konzept_bauliste_pflicht.md` Zeile 123, `regeln/bei-schnittstellen-architektur-bauten/feedback_recherche_first_bei_api_specs.md` Zeile 72 und `regeln/bevor-ein-subagent-gebrieft-wird/feedback_brief_kompaktheit.md` Zeile 86 (alter Wortlaut mit `01_Agent`, historisch) · `feedback_brief_kompaktheit.md` Zeile 36 (Regel über Pfad-Formen: der `/g/…`-Pfad auf Windows als Phantom-Pfad). Das Plugin `.opencode/plugins/ks_wieder.js`, `.pi/extensions/ks_sitzung.js`, `.opencode/agent/ks-recon-historie.md`, `ks-steuer.md` und die übrigen Dateien der Teilbäume tragen kein Werkstatt-Literal.
- **Restzeilen aus Etappe 2.5** (`RESTZEILEN_2_5`, zur Abnahme von W-KSBAU-2 19 Dateien, seit W-KSBAU-8 nur noch 1 Datei / 1 Zeile unter `docs/worker/` — die Summen stammen aus der Liste im Test; Zählart C3). **Umgestellt:** die Code-Leser (`worker_start`, `worker_pakete`, `worker_regeln`, `worker_automationen`, `worker_newsfeed`) bilden den Ort von `docs/worker/*` nach EINER Regel (`worker_tafel.werkstatt_wurzel()`): ausdrücklicher Ort `REPO_ROOT` > Hauptordner aus `wurzeln.systemorte()` (Einstellung `KS_SYSTEM_ORT`, sonst Lage des Hauptordners), nie der `__file__`-Ort und nie das Arbeitsverzeichnis; kein Umschalten nach „liegt dort `docs/worker`?“ — fehlt es am gewählten Ort, bricht `werkstatt_pruefen` laut mit dem Ort ab. Der Zeitplan (`worker_tafel.zeitplan_pfad()`, `plan_lesen`) und die Startort-Prüfung in `worker_start.starten` (Hauptordner aus `systemorte()` statt festem `DEFAULT_MAIN_ROOT`) folgen derselben Regel. Die drei Bot-Rollen (`bots/*.SOUL.md`) tragen den Platzhalter `<Hauptordner>`; `worker_automationen.soul_angleichen()` setzt beim Kopieren in den Bot-Ordner den Hauptordner aus `wurzeln.systemorte()` ein (die Kopie trägt denselben absoluten Pfad wie vorher, Hans-Entscheid #2678 bleibt erfüllt); die Quelle der Rollen-Datei und die Sicherung liegen in der Werkstatt-Wurzel (`REPO_ROOT` > Hauptordner aus `systemorte()`), nicht im Arbeitsbaum, aus dem das Skript läuft; die Tests setzen `REPO_ROOT` in `tests/conftest.py` auf ihren eigenen Baum (ein Test prüft den Baum, in dem er liegt, nicht den Stand des Hauptordners); der eingesetzte Pfad steht in den Befehlen in Anführungszeichen (Ort mit Leerzeichen); Meldungen der Ort-Bestimmung gehen als Warnung an `ausgabe`; ohne bestimmbaren Hauptordner bricht sie laut mit `WorkerFehler` ab. **Restzeilen:** (1) entfallen seit W-KSBAU-8 (8.3): die zehn `*.task.xml` tragen in `WorkingDirectory` den Platzhalter `{KS_SYSTEM_ORT}`; der Abgleich (`ks_ort_abgleich.py erzeugen`) rendert sie, registriert wird die gerenderte Datei (Handgriff je Rechner). (2) `zeitplan.json` trägt seit Runde 4 den Platzhalter `<Hauptordner>` in den 12 `befehl`-Zeilen (keine Restzeile mehr); `worker_automationen.soll_wecker()` setzt ihn ein (ausdrücklich `REPO_ROOT` > Hauptordner aus `systemorte()`, in Anführungszeichen, ohne bestimmbaren Ort `WorkerFehler`). Die Chat-Wecker-Seite folgt derselben Ort-Regel: `worker_tafel.anleitung` (`wecker_hauptordner`, `worker_tafel.py`) und der Hook `popup_block.py` (`_hauptordner`) setzen den Platzhalter ein (ausdrücklich `REPO_ROOT` > Hauptordner aus `systemorte()`, `/`-Schreibweise); Meldungen der Ort-Bestimmung gehen dort seit Runde 7 als Warnung auf stderr (`worker_tafel.systemorte_gemeldet`, Hook `_orte`), die Sperr-Entscheidung des Hooks bleibt unverändert. (3) `newsfeed.quellen_bericht.md` (1): wörtliche CWD-Bestätigung eines alten Berichts (Beleg). **Nicht umgestellt:** `programm_liste.sammeln(root)` (Wurzel kommt vom Aufrufer) stehen außerhalb der Dateiliste dieser Etappe.

- **Noch nicht umgestellt:** `DEFAULT_MAIN_ROOT`, `VEROEFFENTLICHTE_FASSUNG`, `STATE_ROOT_VORGABE`, `ist_produktions_main_root` und `BAU_SYSTEM_DACH` bleiben die gefundene Lage; die übrigen Konsumenten folgen in Etappe 2.2.

#### Alter und neuer Ort (W-KSBAU-6 B′8.1)

Ticket-Ordner und Grundkopien werden in `scripts/wurzeln.py` am alten und am neuen Ort gesucht. `ticket_orte()` nennt beide Orte eines Ticket-Ordners: Code (`ks-bau`) alt `<Basis>/<nr>`, Papier (`kalter-stern`) alt `<Fremd-Ablage>/kalter-stern/<nr>`, neu jeweils `<Ort>/<projekt>/<nr>`. `ticket_ordner()` wählt den vorhandenen; stehen beide, folgt `WurzelFehler`; steht keiner, entscheidet der Schalter (`umzug_aktiv()`). „Steht nicht“ heißt nur: der Pfad fehlt. Ist er nicht lesbar, folgt `WurzelFehler` mit dem Pfad (`pfad_steht()`). Für Grundkopien wirft die Ableitung nicht: `grundkopie_ort()` nimmt den neuen Pfad nur, wenn er ein Klon ist (`.git` steht) und der alte keiner; in jedem anderen Fall gilt der alte (bei zwei Klonen, bei keinem, bei nicht lesbarem `.git`; ein leerer Rest-Ordner zählt nicht). Der Abbruch bei zwei echten Ordnern steht in der Zustands-Tabelle des Umzugs-Werkzeugs (B′8.2b) und gilt dort. Darauf bauen `code_grundkopie()` (`ks-bau`, neu `<Ort>/ks-bau/_haupt`) und, mit Einstellung, der abgeleitete Hauptordner (`<Ort>/Bau_System`, neu `<Ort>/kalter-stern/_haupt`); `neues_dach()` liefert `<Ort>/<projekt>`. Bei gesetztem Parameter `hauptordner` fragen `systemorte()` und `hauptordner_ort()` die Platte nicht.

Der Schalter-Eintrag je Projekt ist `<Ort>/_betrieb/umzug/<projekt>.json` mit `version` (Zahl 1), `projekt` (derselbe Name) und `neue_ordner` (`"neu"` oder `"alt"`). Er sagt nur, wo ein neuer Ordner entsteht. Fehlt er, gilt der alte Ort; ist er unlesbar oder unbrauchbar, folgt `WurzelFehler` (Abbruch). Die Such-, Ruhe- und Räum-Wege des Papier-Ordners lesen ihn nicht: Sie nehmen den vorhandenen Ordner, sonst den bei Git registrierten Ort, sonst den alten (`papier_bestand()`); nur der Anlage-Weg von `auf` nimmt den Ort nach Schalter. Steht beim Ruhen oder Beenden eines Tickets am anderen Ort ein zweiter Code-Ordner derselben Nummer, wird vor jeder Wirkung abgebrochen; der Sammel-Lauf führt ihn als unklar, räumt ihn nicht und läuft weiter.

Der neue Ort eines Ticket-Ordners oder der `ks-bau`-Grundkopie zählt nur, wenn `<Ort>` ausdrücklich gesetzt ist (Parameter oder `KS_SYSTEM_ORT`) **und** die alte Basis das daraus abgeleitete Dach selbst ist (Gleichheit nach Normalisierung; Dach ist `<Ort>/Bau_System.worktrees` für Code, `<Ort>/Bau_System.fremd` für Papier und Grundkopie). Jede Basis darunter (Proben, Tests, Klone) liest den neuen Ort nicht mit. Eine Basis `<Dach>/<Repo>` (Orca `nestWorkspaces` auf einem anderen Rechner) bekommt deshalb keinen neuen Ort; dort bleibt alles beim Alten. Dieselbe Regel bilden `herzschlag._ticket_daecher()` und `ticketDach()` in `.pi/extensions/ks_sitzung.js` nach; Pi ergänzt den neuen Ort nur, wenn der eigene Ordner direkt unter dem alten Dach eine Ziffernfolge heißt.

`ks_ort_git.ort_von()` weitet die Grenze ohne übergebenen Ort nur für die Grundkopie genau unter `<Ort>/ks-bau/_haupt` oder `<Ort>/kalter-stern/_haupt` zum gesetzten Ort.

### 7.3 Klassen der Orts-Variablen und festen Pfade

**abgeleitet** = systemort-abhängig, im Betrieb nicht mehr vom Menschen gesetzt · **Naht** und **Rechner-/Betriebs-Pfad** = erlaubter Rechner-Pfad · **Schutzpfad** = beabsichtigter fester Fremd-Ort. Die Liste ist nicht als vollständig belegt.

| Variable / Pfad | Klasse | Fundstelle |
|---|---|---|
| `KS_MAIN_ROOT`, `MAIN_ROOT` | abgeleitet (Hauptordner) | `scripts/wurzeln.py` `ENV_STATE_ROOT` |
| `REPO_ROOT` | abgeleitet (Arbeitsbaum) | `scripts/wurzeln.py` `ENV_WORKSPACE_ROOT` |
| `KS_PAPIER_ROOT` | spezifische Variable zu `papier_root` (Naht für Tests; Vorrang wie §7.1: Parameter `papier_root` > `KS_PAPIER_ROOT` > `workspace_root`) | `scripts/wurzeln.py` `ENV_PAPIER_ROOT` |
| `KS_WORKTREES_ROOT` | abgeleitet (Arbeitsordner-Dach) | `scripts/herzschlag.py` `WORKTREES_ENV` |
| `KS_TICKET_WORKTREES` | abgeleitet (Arbeitsordner-Dach) | `scripts/ticket_sitzung.py`, `scripts/orca_ticket.py`, `scripts/worker_vorschlaege.py`, `scripts/code_bild.py`, `scripts/set_schalter.py` |
| `KS_FREMD_ABLAGE` | abgeleitet (Fremd-Ordner) | `scripts/ticket_sitzung.py:171-172` |
| `KS_RUNNER_SPERRPFAD` | abgeleitet (Vorgabe: `KS_SYSTEM_ORT`; ohne beide gilt der feste Sperrpfad des Haupt-PC, Klasse K4, mit lauter Quellen-Zeile) | `.github/workflows/ks-tests-pc.yml:310-313,1020-1025` |
| `KS_TEST_ROOT` | Naht (Test/Sandbox) | `scripts/wurzeln.py` `ENV_TEST_ROOT` |
| `KS_BEFUNDE_DIR` | Naht (Test/Sandbox) | `scripts/befunde.py:71-77` |
| `KS_RUHIG_DIR` | Naht (Test); Vorgabe `%LOCALAPPDATA%` = Rechner-Ort | `scripts/hooks/ruhig_marke.py:31` |
| `KS_ABLAGE_ORDNER` | Naht (Test); Vorgabe Rechner-Ort | `scripts/ablage_zustand.py:24` |
| `KS_ORCA_BIN`, `KS_GH_BIN` | Naht (Programm-Ort) | `scripts/herzschlag.py`, `scripts/nachzug.py`, `scripts/welle_merge.py:253` |
| `KS_TEST_PYTHON` | Naht (Programm-Ort, Interpreter für den Dienst-Benutzer, Rechner-Ort) | `.github/actions/ks-runner-python/action.yml:33,72-73` |
| `KS_CLAUDE_PROJECTS_DIR` | Naht (Rechner-Override, Vorgabe im Home) | `scripts/ks_paths.py:40-45` |
| `KS_TOR_TEXTFILE_DIR` | Betriebs-Pfad der Überwachung; hängt an deren Ort, wird nicht abgeleitet | `scripts/lastsicht.py:137`, `scripts/tor_metrik.py:115`, `.github/workflows/ks-tests-pc.yml:1084`, `ks-vortest.yml:298` |
| Basis-Interpreter `home` | Rechner-Pfad | `pyvenv.cfg` |
| `%LOCALAPPDATA%/ks-bau` | Rechner-Pfad | `scripts/ablage_zustand.py:13,45` |
| `~/.orca/bots` | Rechner-Pfad | `scripts/worker_automationen.py:406` |
| `G:/config.txt` samt `_note` | Schutzpfad (K4): nicht gezählt, nicht migriert, Schutz unverändert (Datei laut Hans (2026-12-18) längst gelöscht; der Schutz bleibt, falls sie wieder entsteht) | `scripts/hooks/deny_policy.json:45,47,51` |
| `Edit(//g/…/Bau_System/**)` (Hauptordner-Schutz) | systemort-abhängig (K1): zieht mit dem Ort (2.2/2.4 und Abgleich; Hook-Policy ist Halt 4, Diff zuerst) | `scripts/hooks/deny_policy.json:60`, `.claude/settings.json:18` |
