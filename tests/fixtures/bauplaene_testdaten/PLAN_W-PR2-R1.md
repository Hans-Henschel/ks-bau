# PLAN W-PR2-R1 — Runde 1 der Prüfreihe 2 auf Generation 4a

**Stand:** 2026-10-31 · set-r-7 · Plan-Zweig `welle/set-r-7/W-PR2-R1-PLAN` (Basis `35dab8c83`) · Klasse 3 ⚠ (Router-Einstufung im Auftrag: teuerste Messung der Reihe) · Initiative SYS-BEWERTUNG-01 Prüfreihe 2 · Bauplan: `docs/renovation/bauplaene/BAUPLAN_SYS-BEWERTUNG-01_Pruefreihe-2.md` (Kürzel **BP**) · Memo: `docs/renovation/memos/MEMO_SYS-BEWERTUNG-01_Pruefreihe-2.md` (**MEMO**) · Mess-Läufer `scripts/bench/gobias/gobias_messung.py` (**GM**) · Vor-Welle `plan/PLAN_W-PR2-ABDICHTUNG-AGLEICH-1.md` (**AGL**)
**Anlass:** Bauplan-Etappe W-PR2-R1 (`BP:25`) und Hans-Entscheid 2026-10-31 zur Schlüssel-Abnahme (4.1).
**Art:** Plan, nichts gebaut, nichts gemessen. Zahlen „(gelesen)" stammen aus den genannten Dateien; „(gezählt)" sind lesende Zählungen dieses Plan-Laufs über die vorhandenen Protokolle, mit dem Code des Läufers selbst. Zeilenangaben gelten für `35dab8c83`. Hochrechnungen tragen **⚠ BAUCH**. `tests/test_gobias_messung.py` auf diesem Stand: 134 grün (Lauf 2026-10-31).

## 1. Kurzfassung (Laien-Sprache)

Runde 1 ist die große Messung: Jedes verfügbare Modell-Werkzeug-Paar bekommt dieselben 50 Prüffälle, 10 davon doppelt. Das sind 26 Paare mit zusammen höchstens 1.560 Aufrufen. Die Cloud-Paare brauchen rund 16–19 Stunden, die vier lokalen Paare auf Deiner 3090 rund 40–47 Stunden, beides ⚠ BAUCH aus nur zwei kleinen Probefällen je Paar.

**Vier Dinge müssen vorher gebaut werden, sonst misst die Runde falsch oder verbrennt Tage:**

1. **Der Frühabbruch würde die Top-Modelle stoppen.** Der Läufer zählt heute nur „hat NO-GO gesagt". Auf den vorhandenen Protokollen wäre Opus nach 20 Fällen als „klar durchgefallen" ausgeschieden, Sol ebenso, obwohl beide die Fehler oft als Hinweis nennen. Du hast am 27.10. „erkannt" zum Hauptmaß gemacht; der Frühabbruch muss dasselbe zählen. Deine Schwelle 5 von 12 bleibt.
2. **Ein Absturz oder ein leeres Kontingent würde den Rest eines Laufs verbrennen.** Heute läuft der Läufer stur weiter, jeder weitere Fall zählt als fertig erledigt, und ein Neustart holt ihn nicht nach. Bei Bonsai wären das bis zu 15 Stunden Lauf für nichts. Der Läufer soll nach drei Ausfällen in Folge anhalten und danach genau die ausgefallenen Fälle nachholen.
3. **Der kaputte saubere Fall r1-f50 steckt im Prüfgut.** Du hast ihn für Generation 4a herausrechnen lassen („bereinigt werten“). Die Auswertung rechnet ihn deshalb ebenso heraus und zeigt beide Zahlen. Auf den vorhandenen Protokollen ändert er kein Urteil; er könnte nur bei einem Paar mit fast fehlerfreiem Fang (mindestens 29 von 30) und genau zwei Fehlalarmen „unklar“ zu „klar bestanden“ drehen (Abschnitt 2.6).
4. **Ein falsch gestarteter Lauf fiele erst hinterher auf.** Die Paare stehen deshalb in einer versionierten Liste, ein Starter führt sie, und vor jedem Start prüft ein Vorflug Modell, Abdichtung und bei lokalen Paaren den laufenden Server (Etappe E4).

**Was sich für Dich ändert:** Die Abnahme des Schlüssel-Scans über alle Ablagen fällt weg, geprüft wird nur noch das Prüfgut (Dein Entscheid). Du startest den lokalen Server und wechselst ihn einmal von Bonsai auf Qwen. Bei einem GPU-Absturz startest Du ihn neu; die Cloud-Paare laufen davon unberührt weiter.

**Was bei Dir liegt:** keine offene Entscheidung. Die Beweis-Schärfung zu Z6 (Abschnitt „Offene Hans-Frage“) blockiert nichts; sie ist nur ein Vermerk zu Deinem Entscheid vom 30.10. Beide Entscheide vom 31.10. (Antwort „1“) sind eingearbeitet: der Kostenhalt für bezahlte Zugänge liegt bei 100 USD (nicht bei 80), und Muse Spark `-contributor` wird gemessen, aber als eigenes Modell benannt (4.3).

**Erwartung, offen gesagt:** Auch die Top-Modelle lagen auf Generation 4a nur bei „unklar" (Abschnitt 2.1). Vermutlich wird kaum ein Paar in Runde 1 „klar bestanden" sein ⚠ BAUCH. Das ist die Folge Deiner strengen Linie (H-A vom 29.10.), kein Fehler der Messung.

## Ziel-Karte

Wörtliche Kopie aus dem Bauplan (`BP:53-74`, zeilengleich übernommen; Quelle ist der Bauplan, nicht das Konzept). Diese Welle trägt Z2, Z3 und Z4 (`BP:83-85`) und den Mess-Teil von Z9 (`BP:90`). Z6 wird in dieser Reihe nicht gemessen (agy raus, Hans 2026-10-30, `BP:87`, `BP:345`; Eintrag unter ⚠ SCOPE-ÄNDERUNG). Z8 läuft hier nur als Bonsai-Grundlinie; die Spekulation bleibt bei W-PR2-BONSAI Stufe B (`BP:22`, `BP:458-461`). **Dieser Plan ändert kein Ziel-Karten-Feld.** Das Feld „Ausgangswert" trägt gegenüber dem Konzept (`K:33`) Hans' Nachtrag vom 2026-10-30 (Paar-Liste ohne agy, dazu Mistral Large 4); den hat die Vor-Welle in den Bauplan übernommen (`BP:59`, AGL Abschnitt 3 „Nachtrag Hans 2026-10-30").

**Abgenommen 2026-10-24** (Hans: „a" = H1 wie empfohlen; Felder unverändert). Stufe groß (Klasse ≥3 möglich). Nach WFB-PLAN-01 Regel 1 je Entscheidungsfrage ein **klarer Favorit**, keine konkurrierenden Wege: Mess-Läufer = Erweiterung des GOBIAS-Läufers (Bauplan F1), Zugang Claude CLI = Einzel-Aufrufer statt Gateway (Bauplan F4); Praxisbeleg für Klasse ≥3 im Konzept-Abschnitt „Was der Prototyp gezeigt hat", die offenen praktisch prüfbaren Fragen klären die Wegwerf-Proben P1–P3. Ziel-Karten-Felder und Kernziele setzt nur Hans; die Kernziele unten sind sein Wortlaut vom 2026-10-24, nur in Abschnitte geteilt.

| Feld | Inhalt |
|---|---|
| **Wer tut danach was anders** | Hans entscheidet Prüf-Freigaben je **Modell und Harness** (nicht mehr nur je Modell) an Zahlen mit Unsicherheitsbereich aus einem gemeinsamen Prüfgut mit bekannten Fehlern und sauberen Fällen. Die Auswahl der Maschine zieht danach nur Paare, die so gemessen und von Hans freigegeben sind. Ein neues Modell wird künftig mit demselben Werkzeug in zwei Runden aufgenommen statt mit einem Einmal-Skript. |
| **Woran gemessen (eine Messgröße)** | Anteil der Modell-Harness-Paare der Prüfliste (Bauplan §B-1), für die auf dem gemeinsamen Prüfgut 2 ein Urteil **„klar bestanden" · „klar durchgefallen" · „nach Runde 2 nicht unterscheidbar"** vorliegt — jeweils mit Wilson-95-%-Bereich für Fehlerfang (mit richtiger Fehlerstelle) **und** Fehlalarm, gegen die von Hans gesetzten Schwellen. — *Die Messgröße folgt dem Ziel, nicht der Messbarkeit; kein Messweg → „Messweg fehlt", Messen wird Bauaufgabe.* **Grenze, offen benannt:** Für das Prüfen **mit Nachsehen im Projekt** gilt heute „Messweg fehlt" — ihn zu bauen ist Welle `W-PR2-MESSWEG`. |
| **Ausgangswert** | **0 von 23** Paaren (Hans 2026-10-30: ohne agy-Paare Gemini Argon und Opus, dazu Mistral Large 4 mit pi und opencode). Kein Modell ist heute auf gemeinsamem Prüfgut mit bekannter Wahrheit **und** Soll-GO-Fällen gemessen: GOBIAS maß nur alte Soll-NO-GO-Fälle (249, davon 204 von GPT-Prüfern), OpenCode-Modelle ohne Rollendatei, ohne Denkstufe, am heutigen Projektstand (`docs/belege/gobias/README.md` Abschnitt „Ergebnis 2026-09-25", Grenzen); Haiku-Blind maß drei Claude-Modelle nur am Text (`docs/renovation/bauplaene/BAUPLAN_SYS-BEWERTUNG-01_Haiku55.md` §B); Bonsai-2 maß 28 Fälle gegen DeepSeek (`docs/renovation/bauplaene/BAUPLAN_SYS-LOKAL-LLM-01.md` „Messergebnis W-LOKAL-LLM-QWEN"). Ein Harness-Vergleich mit gleichem Modell existiert nicht. |
| **Prüftermin** | 2026-12-15 ⚠ BAUCH (kein Empirie-Beleg; abhängig von Zugängen, der Adapter-Sperre eines anderen Sets und Kontingenten) |
| **Versuchsobjekt** | keins |
| **Kernziele** | Z1–Z9 im Block direkt unter dieser Tabelle |

**Kernziele Z1–Z9** — wörtliche Kopie aus [KONZEPT_SYS-BEWERTUNG-01_Pruefreihe-2](../../../konzepte/KONZEPT_SYS-BEWERTUNG-01_Pruefreihe-2.md); nichts gekürzt, nichts umformuliert:

- **Z1 — Prüfsystem erneuern:** *„Wir nehmen hier wieder die LLM Prüfungen auf. Das prüfsystem würde ich einmal aktualisieren und optimieren"*
- **Z2 — Reihe prüfen:** *„und dann eine Reihe von LLMs prüfen, zum Teil neu prüfen."*
- **Z3 — Harness gegeneinander:** *„Ich habe auch den Verdacht, dass Opencode als Harness schwächer ist, weshalb auch die verschiedenen Harness mit gleichen Modellen gegeneinander gemessen werden sollen. Das wird also eine größere und längere Prüfreihe."*
- **Z4 — zwei Runden:** *„Wichtig, dass wir nicht bei jeden Modell 200 Beispiele durchjagen. Wir konzentrieren uns auf zwei Runden. einmal mit zb 50 und bei bedarf wieder tiefer geprüft."*
- **Z5 — Profi-Verfahren, GO/NO-GO bleibt:** *„Hier ist mir wichtig, was es schon an Prüfsystem im Netz gibt, wie machen es Profis, wenn sie Modelle testen, was gibt es bereits für standartisierte effiziente Verfahren, auf denen wir zurückgreifen können. Wichtig bleibt trotzdem unsere GO/NOGO Prüfungslinie."*
- **Z6 — Gemini Argon:** *„Modelle die geprüft werden sollen: gemini argon sollte jetzt über agy verfügbar sein."*
- **Z7 — GLM 5.3 Flash und Zugangsweg:** *„GLM 5.3 Flash (opencode, Pi, Claude CLI - muss wie für claude-ds (deepseek) noch gebaut werden. Hier schauen ob Openrouter oder Opencode Zen als Api genutzt werden kann oder ob direkt vom Hersteller die API am besten ist. Thema, was hier ebenfalls mit bearbeitet wird oder zumindest angeschaut werden soll: bauen wir lieber ein Gateway davor oder bauen wir einzeln für jede API ein claude cli wie bei claude-ds?)"*
- **Z8 — Bonsai lokal und spekulative Dekodierung:** *„qwen 27b bonsai (ich habe jetzt eine 3090 im PC. pi und oc. Hier auch das Thema lokale llm. spekulative dekodierung für effizienz untersuchen und mittesten)"*
- **Z9 — warum scheitern freie und billige Modelle:** *„nemotron 3 ultra und 3.5 lighting, minimax m3, muse spark 1.3, mimo 2.6 Flash und andere free und billige Modelle nochmal genau anschauen. Warum scheitern sie bei KS zum Teil. Problem ist wahrscheinlich nicht das Modell, sondern die Konfiguration und das füttern und der Harness. --- hier vor allem pi vs opencode."*

## 2. Ausgangslage (belegt)

### 2.1 Was verlangt ist

- `BP:25`: „Alle 23 Paare je 50 Fälle, Abbruch nach festem Plan; dazu die 4 heute schon freigegebenen, ungemessenen Prüfer (Bestands-Paare)".
- Regeln: §B-2 (`BP:372-399`): Rauschblock 10 Fälle doppelt, also 60 Aufrufe je Paar (`BP:375`); Frühabbruch 5 von 12 (`BP:379`, `GM:942`); Ausfall-Abbruch 10 von 20 (`BP:380`, `GM:948`); Entscheidungsregel H2 (`BP:378`, `GM:2375-2384`).
- Hauptmaß ist „erkannt", „blockiert" wird zusätzlich ausgewiesen (Hans 27.10., `plan/PLAN_W-PR2-GRUNDLAGE.md:122`).
- Stand der Top-Modelle je Runde (`docs/belege/pruefreihe2/v4a/grundlage_v4a.md:38-43`, gelesen): Opus r1 erkannt 25/30 (0,66–0,93), Urteil erkannt „unklar", blockiert „klar durchgefallen"; Sol r1 erkannt 20/30 (0,49–0,81), „unklar" / „klar durchgefallen". S1 ist ein Messwert, keine Bestehens-Marke (Hans 29.10., `MEMO:244`).

### 2.2 Frühabbruch: Der Läufer zählt das falsche Maß (Blocker)

`pr2_block_entscheid` stoppt bei `z["verfehlt"] >= 5` (`GM:2532`). `verfehlt` zählt jeden bewertbaren Fehler-Fall ohne NO-GO mit Stelle (`GM:2491`), also auch „GO, aber Fehler als Hinweis benannt". Die Anpassung ist seit W-PR2-GRUNDLAGE als E8 geparkt: „Risiko, wenn nicht: Ein Top-Modell bricht in W-PR2-R1 früh ab, obwohl es die Fehler als Hinweis nennt. Trigger: vor dem ersten Lauf mit Frühabbruch an." und „Ob das Frühabbruch-Maß wechselt, ist eine Set-Entscheidung, keine Hans-Aussage." (`plan/PLAN_W-PR2-GRUNDLAGE.md:381`). Der Trigger greift. Das dort genannte Park-Artefakt fehlt: Im Bauplan und im Memo steht E8 nicht (gesucht nach `W-PR2-GRUNDLAGE` und „auf ‚erkannt'": kein Treffer).

**Gegenrechnung (gezählt):** `pr2_block_entscheid` und `pr2_erkannt` aus GM auf den Gen-4a-Protokollen `laeufe/*_v4a.jsonl`, die ohne Frühabbruch liefen, also keine neue Messung:

| Arm | Fehler im Block bewertbar | `verfehlt` heute | Entscheid heute | `pr2_erkannt` = False vor Zweitbewertung | nach Zweitbewertung |
|---|---|---|---|---|---|
| Opus r1 | 12 | 6 | **klar durchgefallen (Frühabbruch)** | 0 → weiter | 1 |
| Sol low r1 | 12 | 7 | **klar durchgefallen (Frühabbruch)** | 4 → weiter | 4 |
| DeepSeek high r1 | 10 | 3 | weiter | 0 → weiter | 0 |
| Opus r2 | 12 | 6 | **klar durchgefallen (Frühabbruch)** | 3 → weiter | 5 |
| Sol low r2 | 12 | 5 | **klar durchgefallen (Frühabbruch)** | 3 → weiter | 4 |
| DeepSeek high r2 | 10 | 4 | weiter | 3 → weiter | 3 |

Der Block steht in der Kennliste fest (`v4a/kennliste_r1.json`, Feld `fruehabbruch_block`). Offene Einträge zählen heute schon nicht als verfehlt (`GM:2491`, „lieber weiterlaufen als falsch stoppen", `BP:165`); die neue Zählung behält das bei.

### 2.3 Ausfälle: Der Läufer hält nicht an, und die Wiederaufnahme holt nichts nach (Blocker)

- **Wiederholung:** Nur `betrieb` wird einmal wiederholt (`GM:2857`, `GM:955`). `lauf_fehler` ist sofort endgültig (Memo M32). Ein toter Server ist `lauf_fehler`, nicht `betrieb`: Gemessen in den Läufen `_o32k` mit `abbruch_grund` `opencode_strukturierter_fehler` und `pi_assistant_error` (gezählt). `PR2_BETRIEB_MUSTER` (`GM:960-967`) kennt keinen Verbindungsfehler.
- **Kein Anhalten:** Der Ausfall-Abbruch wird nur einmal nach dem Block geprüft (`GM:3063-3066`). Nach dem Block läuft der Lauf bis zum Ende. Stirbt der Server bei Fall 25, laufen 35 Aufrufe gegen den toten Server, je rund 50–276 s (gezählt, `_o32k`). Dasselbe gilt für ein leeres Kontingent: nach einer Wiederholung ist der Fall `betrieb` und endgültig, der nächste folgt.
- **Wiederaufnahme:** Gleicher Suffix setzt fort (M35), aber „erledigt" heißt jeder endgültige Satz (`GM:3049-3051`), auch ein Laufausfall. Ein Ausfall wird also nicht nachgeholt. Ein neuer Suffix fängt bei null an. Bei Bonsai opencode kostet das bis zu 15 h.
- **Mischung:** Ein vorhandenes Protokoll wird bei geänderten Bedingungen abgewiesen (`GM:3037-3042`, Feldliste `GM:2962-2966`, darunter `rolle_sha256`). Das schützt die Messung; `ks-pruefer.md` darf sich innerhalb der Reihe nicht ändern (letzte Änderung 2026-08-11, gelesen).
- **Suffix-Falle:** Die Kalibrier-Protokolle tragen den Suffix `v4a` (`laeufe/claude_claude-opus-5-5_r1_v4a.jsonl`). Runde 1 braucht einen eigenen Suffix: `paar_v4a`.

### 2.4 Lokale Paare

- **Einstellung (Hans):** Undervolt 1800 MHz, 90 % Stromlimit (315 W) bleiben (Memo M34).
- **Beleg der Einstellung:** Bonsai 43 min, Qwen 25 min ohne Absturz (`docs/belege/pruefreihe2/bonsai_3090.md:107-108`). Das sind rund 1,1 h gegen hier geplante 40–47 h. **Ursache der zwei früheren Abstürze offen** (M34). Ein Absturz in Runde 1 ist also möglich und wird eingeplant, nicht ausgeschlossen.
- **Speicher:** Qwen-Spitze 24.078 von 24.576 MiB, frei rund 500 MiB (`bonsai_3090.md:108`). Bonsai 21.846 MiB.
- **Verwechslungs-Gefahr:** Der Lauf-Ordner trägt nur die Adresse `127.0.0.1:8080` (`GM:1607`, `:1620-1624`). Läuft der falsche Server, misst das Paar still das falsche Modell. Der Kopf weist die Adresse und den gewollten `modell`-Namen aus (`GM:2915-2917`), aber keinen Abgleich mit dem laufenden Server. Abhilfe in E4.
- **Server-Start:** Hans führt `scripts/bench/pruefreihe2/lokal_server_start.ps1` selbst aus, das Set startet ihn nicht (AGL 6.2). Ist der Port belegt, bricht das Skript ab (Skript-Kopf `.PARAMETER Port`). Beenden mit Strg+C (Skript-Kopf Z. 20). Ladedauer Bonsai 1 min 40 s (`bonsai_3090.md:22`); Qwen nicht gelesen.
- **Fallgröße:** Die Trockenlauf-Fälle sind klein: r1-f01 und r1-f04 je rund 3.800 Token. Alle 50 Fälle im Mittel 8.718, der Block 10.835, Größter 28.191 (`kennliste_r1.json`, gezählt). Darum unterschätzen die Trockenlauf-Dauern die Runde; Abschnitt 7 rechnet das ein.

### 2.5 Pflicht-Einstellungen sind gebaut

- **Ausgabe-Grenze lokal 32768:** für opencode in GM, heute `GM:1623` (der Verweis `:1597` in `bonsai_3090.md:112` und M34 ist durch spätere Merges verschoben). Für pi steht sie in `~/.pi/agent/models.json` Z. 23/41 (M34, in diesem Plan nicht neu gelesen; Vorflug E4).
- **Mistral `top_p`:** `PR2_OPENCODE_MODELL_OPTIONEN` (`GM:1633-1635`) schreibt `agent.ks-pruefer.top_p = 1` in die Lauf-`opencode.json` (`GM:1704-1706`), nur für `opencode/mistral-large-4`; der Kopf trägt das Feld `opencode_modell_optionen` (`GM:2908-2910`). Rollendatei unverändert.
- Die opencode-Grenze ist im Lauf-Kopf belegt: `opencode_lokaler_provider` in `_PR2_KOPF_GLEICH` (`scripts/bench/gobias/gobias_messung.py:2962-2966`). Die pi-Grenze steht nicht im Lauf-Kopf, sondern nur in `~/.pi/agent/models.json`; sie prüft der Vorflug E4. Keine Bau-Arbeit.

### 2.6 Prüfgut r1-f50 und `pruefgut_mangel`

- r1-f50 ist ein ungültiger sauberer Fall, Ermessens-Urteil (`v4a/grundlage_v4a.md:110`, `:208`, `v4a/s4_v4a.md:82`). Hans 29.10.: „1" = bereinigt werten, keine Generation 4b (`grundlage_v4a.md:5`). Der Fall steht in der Kennliste, im Block **und** im Rauschblock (`kennliste_r1.json`, gezählt).
- **Wirkung auf das Urteil (gezählt mit `pr2_wilson` und `pr2_urteil` aus GM, Lauf 2026-10-31):** Fehlalarm 2/20 hat Obergrenze 0,301 und verfehlt ≤ 0,25 (0,15 + Spielraum 0,10); bereinigt 1/19 hat 0,246 und hält. „Klar bestanden“ verlangt aber zugleich eine Fang-Untergrenze ≥ 0,80 (`GM:975`), und die hat in Runde 1 erst ab 29 von 30 erkannt (29/30: 0,833; 28/30: 0,787). Opus r1 (25/30: 0,664–0,927) und Sol r1 (20/30: 0,488–0,808) bleiben deshalb mit und ohne r1-f50 bei „unklar“; Opus r2 und Sol r2 bleiben „klar durchgefallen“ (alle vier Arme, beide Rechnungen, mit dem Läufer-Code nachgezogen). **Ein Urteil dreht r1-f50 nur bei einem Paar mit mindestens 29 von 30 erkannt und genau 2 Fehlalarmen auf 20 sauberen Fällen** (davon r1-f50): dann „unklar“ unbereinigt, „klar bestanden“ bereinigt. Auf der Fehlalarm-Seite dreht er bei keiner Zahl 1–8 von 20 ein Urteil nach „klar durchgefallen“. Die Berichtigung dieses Absatzes folgt dem Plan-Gegencheck Runde 1 (Antworten unten, P-1).
- **Warum E3 trotzdem bleibt:** Grund ist Dein Entscheid „bereinigt werten“ (`grundlage_v4a.md:5`) und der Befund, dass ein bekannt kaputter Fall in 26 Protokollen je einen Fehlalarm erzeugen kann. Die behauptete Urteils-Kippung der Top-Modelle trägt E3 nicht.
- Die Park-Zeile `BP:32`: Auslöser „W-PR2-R1 startet" greift. Heute zählt `pr2_zaehle` jedes NO-GO auf sauberem Fall als Fehlalarm (`GM:2482-2485`); eine Bereinigung kennt der Läufer nicht.

### 2.7 Weitere Lücken des Läufers

- **Harness-Vergleich misst nur „blockiert":** `pr2_vergleich` zählt `kat == "treffer"` (`GM:2647-2648`) und hält nur bei `stelle_pruefen` offen (`GM:2657`). Das Hauptmaß fehlt, obwohl dieser Vergleich über die Weiterleitung in Runde 2 entscheidet (`BP:386`).
- **„Kopf an Kopf" für zwei Modell-Paare** ist an diese Welle gebunden (`BP:880`, L2) und noch nicht gefasst.
- **Kopf-Zeile:** `urteil` ist das Maß „blockiert", `urteil_erkannt` steht daneben (`GM:3094-3097`). Die Auswertungs-Tabelle liest `urteil_erkannt`.

### 2.8 Offene 15 Zweitbewertungen aus dem Trockenlauf: blockieren nicht

AGL 6.3 nennt 15 offene Einträge. **Wirkung auf Runde 1: keine.** Beleg: (a) Runde-1-Protokolle sind eigene Dateien; die Trockenlauf-Protokolle tragen `nur_faelle` und gehen wegen `_PR2_KOPF_GLEICH` nie in sie ein (`GM:2963`, `:3037-3042`). (b) `pr2_entscheide_laden` liest nur `<stem>_stellen.json` des eigenen Protokolls (`GM:2537-2541`). (c) r1-f01 und r1-f04 werden in Runde 1 neu gemessen und neu bewertet. (d) `A-GLEICH` verlangt ein lesbares Urteil (`BP:573`), keine Zweitbewertung; AGL 6.3 hält fest, dass zwei Fälle kein Fähigkeitsurteil sind.
**Entscheid:** Die 15 bleiben offen und werden nicht nachgeholt (Fund-Triage D, kein belegter Nutzen).

## 3. Paar-Liste

Stufen und Zugänge wie im Trockenlauf (AGL Abschnitt 3, `plan/_runtime/pruefreihe2/e6_laeufe.json`, gelesen). Dauer = Mittel der zwei gewerteten Trockenlauf-Aufrufe je Paar samt rund 30 s Aufbau (gezählt aus `laeufe/*_trocken_v4a*.jsonl`). „h ×60" = 60 Aufrufe nacheinander, geteilt durch die Parallelität, **ohne** Fallgrößen-Faktor.

| # | Paar | `--modell` | `--effort` | Gruppe | Parallel | ∅ s je Aufruf | h ×60 | Vermerk |
|---|---|---|---|---|---|---|---|---|
| 2 | Opus 5.5 · claude | `claude:claude-opus-5-5` | medium | claude | 4 | 66 | 0,3 | Kalibrier-Modell; zuerst (5.) |
| 6 | GLM · claude-glm | `claude-glm:glm-5.3-flash` | medium | claude | 4 | 285 | 1,2 | Stufe nicht angeglichen |
| 23 | DeepSeek · claude-ds | `claude-ds:deepseek-flash` | medium | claude | 4 | 164 | 0,7 | Stufe nicht angeglichen (HP-DS = 1) |
| B1 | Sonnet 5.5 · claude | `claude:claude-sonnet-5-5` | medium | claude | 4 | 46 | 0,2 | Bestand |
| B2 | Haiku 5.5 · claude | `claude:claude-haiku-5-5` | medium | claude | 4 | 58 | 0,2 | Bestand |
| 4 | GLM · opencode · Z.ai | `opencode:zai/glm-5.3-flash` | high | opencode | 4 | 224 | 0,9 | Stufe nicht angeglichen |
| 7 | GLM · opencode · go | `opencode:opencode-go/glm-5.3-flash` | high | opencode | 4 | 256 | 1,1 | Zugangs-Vergleich mit #4 |
| 21 | DeepSeek · opencode | `opencode:deepseek/deepseek-flash` | high | opencode | 4 | 291 | 1,2 | Stufe gleich #22 |
| 15 | MiniMax M3 · opencode | `opencode:opencode-go/minimax-m3` | high | opencode | 4 | 462 | 1,9 | Stufe nicht angeglichen |
| 17 | Muse contributor · opencode | `opencode:opencode-go/muse-spark-1.3-contributor` | high | opencode | 4 | 128 | 0,5 | gemessen als eigenes Modell „Muse Spark 1.3 contributor“ (HP-MUSE entschieden, Hans 2026-10-31) |
| 19 | MiMo · opencode | `opencode:opencode-go/mimo-v2.6-flash` | high | opencode | 4 | 263 | 1,1 | Stufe nicht angeglichen |
| 24 | Mistral · opencode | `opencode:opencode/mistral-large-4` | high | opencode | 4 | 296 | 1,2 | `top_p` im Lauf-Ordner |
| 11 | Nemotron Super VL · opencode | `opencode:opencode/nemotron-3.5-super-vl-free` | high | opencode | 4 | 513 | 4,3 | Free, Limit unbelegt; ersetzt Nemotron 3 Ultra (Hans 2026-10-30, `BP:351`); Parallel 2 → 4 im Lauf E5 (Commit 93bd113e4) |
| 13 | Nemotron Lightning · opencode | `opencode:opencode/nemotron-3.5-lightning-free` | high | opencode | 4 | 128 | 1,1 | Free, Limit unbelegt; Parallel 2 → 4 im Lauf E5 (Commit 93bd113e4) |
| B4 | Sol · opencode | `opencode:openai/gpt-6.1-sol` | low | opencode | 4 | 93 | 0,4 | Bestand, Kalibrier-Modell |
| 5 | GLM · pi · Z.ai | `pi:zai/glm-5.3-flash` | medium | pi | 2 | 239 | 2,0 | Stufe nicht angeglichen |
| 22 | DeepSeek · pi | `pi:deepseek/deepseek-flash` | high | pi | 2 | 117 | 1,0 | Stufe gleich #21 |
| 16 | MiniMax M3 · pi | `pi:opencode-go/minimax-m3` | medium | pi | 2 | 288 | 2,4 | Stufe nicht angeglichen |
| 18 | Muse contributor · pi | `pi:opencode-go/muse-spark-1.3-contributor` | medium | pi | 2 | 74 | 0,6 | gemessen als eigenes Modell „Muse Spark 1.3 contributor“ (HP-MUSE entschieden, Hans 2026-10-31) |
| 20 | MiMo · pi | `pi:opencode-go/mimo-v2.6-flash` | medium | pi | 2 | 796 | 6,6 | Streuung groß: 480 und 1112 s, ein Ausfall nach 3731 s |
| 25 | Mistral · pi | `pi:opencode/mistral-large-4` | medium | pi | 4 | 108 | 0,9 | `[object Object]`-Reste im Antworttext (AGL 6.3); Parallel 2 → 4 im Lauf E5 (Commit 93bd113e4) |
| B3 | Luna · pi | `pi:openai/gpt-6-luna` | medium | pi | 4 | 54 | 0,5 | Bestand; Parallel 2 → 4 im Lauf E5 (Commit 93bd113e4) |
| 8 | Bonsai-2 · opencode | `opencode:bonsai/bonsai-2` | high | lokal | 1 | 913 | 15,2 | Server `--reasoning-effort medium` |
| 9 | Bonsai-2 · pi | `pi:bonsai-lokal/bonsai-2` | medium | lokal | 1 | 449 | 7,5 | wie #8 |
| K1 | Qwen K · opencode | `opencode:qwen/qwen` | high | lokal | 1 | 573 | 9,5 | außerhalb der 23; q8-KV |
| K2 | Qwen K · pi | `pi:qwen-lokal/qwen` | medium | lokal | 1 | 175 | 2,9 | außerhalb der 23; q8-KV |

**Zählung:** 23 Paare der Prüfliste, davon 3 „nicht verfügbar" (unten) = **20 gemessen**, dazu 2 K und 4 Bestand = **26 Paare × 60 = 1.560 Aufrufe** Obergrenze. Das ersetzt die Bauplan-Zahl 1.620 aus 27 Paaren (`BP:396`; Nachzug E8). Untergrenze mit Frühabbruch überall: 26 × 20 = 520. Dazu Wiederholungen nach E2, rund 5 % ⚠ BAUCH (3 von 52 Fällen brauchten im Trockenlauf einen Nachfahr-Lauf, AGL 6.3).

**Nicht gemessen, je mit Befund:**
- #12 Nemotron Super VL · pi und #14 Nemotron Lightning · pi: `429 Free models work in OpenCode` (AGL 6.3). Endurteil nach `BP:388`: „klar durchgefallen (nicht verfügbar)", Bereich „nicht bestimmbar (0 Beobachtungen)". Die Tabelle nennt ausdrücklich den Grund: Anbieter-Regel, keine Aussage über das Modell.
- #10 Bonsai-2 + n-gram: Probe P2 nicht gelaufen (AGL 6.3). **Set-Entscheid:** #10 bekommt in dieser Welle **kein** Endurteil, weil „nicht verfügbar" hier nur „noch nicht geprobt" heißt und nichts über den Zugang sagt. Es bleibt offen bis W-PR2-BONSAI (`BP:22`). Z-M1 zählt damit nach R1 höchstens 20 von 23, weil auch die zwei Muse-Paare #17 und #18 unbeantwortet bleiben (4.3); davon tragen #12 und #14 ein Urteil „nicht verfügbar" ohne Wilson-Bereich (`BP:388`, Grenze der Messgröße offen benannt), und die Auswertung weist diese zwei getrennt aus.

**Vergleichsgruppen für `pruefreihe-vergleich`:** GLM #4 ↔ #5 ↔ #6; Zugang #4 ↔ #7; DeepSeek #21 ↔ #22 ↔ #23; MiniMax #15 ↔ #16; Muse #17 ↔ #18; MiMo #19 ↔ #20; Mistral #24 ↔ #25; Bonsai #8 ↔ #9; Qwen K1 ↔ K2. Nur #21 ↔ #22 haben gleiche Stufe. **Grenze (AGL Abschnitt 3):** Jeder Vergleich mit Vermerk „Stufe nicht angeglichen" trennt den Harness nicht allein von der Stufe; ein Urteil „Harness A schwächer" steht immer mit Vermerk.

**Weitere Ungleichheiten pi ↔ opencode (AGL 6.3, tragen mit):** Sperrlisten-Zusatzdatei nur bei Nicht-pi; pi liefert keine Token und Kosten; Mistral opencode mit `top_p`, pi mit verschmutztem Antworttext; Bonsai f16, Qwen q8.

**Aufruf-Vorlage je Paar** (`GM:3910-3937`):
`python scripts/bench/gobias/gobias_messung.py pruefreihe --modell <…> --runde 1 --suffix paar_v4a --effort <…> --parallel <…> --pruefgut-ordner plan/belege/pruefreihe2/v4a --messauftrag ohne-pf1 [--abdichtung-teilweise-zulassen]`. Der Schalter gilt für opencode und pi (Abdichtung `teilweise`), nicht für claude-Arme. Kein `--ohne-fruehabbruch`, kein `--nur-faelle`.

## 4. Entscheide

### 4.1 Hans-Entscheide

1. **2026-10-31, Antwort „1":** Die Abnahme des Schlüssel-Scans über alle Ablagen entfällt ab Runde 1; der Scan des Prüfguts bleibt. Begründung: Der Prüfgut-Scan schützt, was nach außen geht, und trägt die Freigabe H4/H4b; die Abnahme über alle Ablagen ging über den Normalbetrieb hinaus (Sperrabriss 22.–24.10.). Umgesetzt in `A-SCHLUESSEL` (`BP:602`) und M36.
2. **Undervolt** 1800 MHz, 90 % Stromlimit bleiben (M34, Auftrag).
3. **Geltend aus früheren Entscheiden:** H2 Schwellen, H3 USD-Rahmen ≤ 100 USD Runde 1 (Halt dort jetzt bei 100 USD, siehe Punkt 4), Zusatz „Kontingent egal" (streicht den 80-%-Halt der Abo-Kontingente), H4/H4b, H5 mitmessen (`BP:297-301`); H-A S1 als Messwert, H-B bereinigt werten; 27.10. „erkannt" Hauptmaß; agy raus; F3 = 2 „Stufe nicht angeglichen"; HP-DS = 1.
   - **F3 = 2, wörtlich (Hans 2026-10-30, AGL 4.1 Punkt 2):** „Im Harness-Vergleich läuft jeder Harness auf seiner Regel-Stufe, mit dem Vermerk „Stufe nicht angeglichen"." Das ist Hans' Entscheid gegen die Konzept-Zeile „im Harness-Vergleich gleiche Denkstufe" (`K:58`); die Spalte `--effort` in Abschnitt 3 ist die Regel-Stufe je Harness.
   - **agy raus (Hans 2026-10-30, später):** Gemini Argon und Opus über agy fallen aus der Reihe; Grund Kontingent-Limit (`BP:87`, `BP:345`, `BP:584`, `plan/protokolle/PROT_2026-10-30_set-r-7.md` §9). Ein wörtliches Zitat steht nur als Übertragung des Routers im Protokoll („agy und Gemini Argon raus"); das ist offen als Beweis-Schärfung geführt (Treue-Antworten, Z6).
   - **Nemotron 3.5 Super VL statt Nemotron 3 Ultra (Hans 2026-10-30, `BP:351`):** Ultra fehlt in der Zen-Liste.
4. **H-USD (Hans 2026-10-31, Antwort „1“):** Der Halt für bezahlte Zugänge in Runde 1 liegt bei **100 USD**, nicht bei 80 USD; wird er erreicht, stoppen nur die bezahlten Zugänge. Damit löst Hans den Widerspruch zwischen `BP:299` und `BP:310` auf (Halt bei 80 % entfällt auch für den USD-Rahmen in Runde 1); der Bauplan ist angeglichen.
5. **HP-MUSE (Hans 2026-10-31, Antwort 2):** `-contributor` wird gemessen, aber als eigenes Modell benannt; das Paar der Prüfliste „Muse Spark 1.3“ bleibt unbeantwortet (4.3).

### 4.2 Set-Entscheide (rückholbar, sichtbar; Dein Wort gilt sofort)

- **Frühabbruch zählt „erkannt" (E1).** „verfehlt" = bewertbarer Fehler-Fall, für den `pr2_erkannt` False liefert. Offene Einträge zählen nicht. Gezählt wird zur Laufzeit auf den Lauf-Sätzen des Blocks, also **vor** jeder Zweitbewertung dieses Protokolls (`pr2_block_entscheid` ruft `pr2_zaehle(saetze)` ohne Entscheide, `GM:2523`; ein `stelle_pruefen`-Satz ist offen, `GM:2403-2406`). Die Schwelle 5 von 12 bleibt unverändert (H2). Ausgelöst durch den Trigger von GRUNDLAGE E8, dort als Set-Entscheidung benannt. Beleg 2.2. Alternative „Frühabbruch ganz aus" verworfen: Das wäre Dein Konzept-Punkt K60 und nähme jedem klar schwachen Paar den Stopp.
- **`lauf_fehler` einmal wiederholen, Serien-Stopp, Nachfahren (E2).** M32-Trigger „W-PR2-R1 startet" greift. Triage von B nach `muss`, weil 2.3 zeigt, dass Wiederaufnahme und GPU-Plan sonst nicht tragen. Beide Versuche stehen im Protokoll und zählen für das Betriebs-Fehlerbild. §B-2 „Wiederholung" (`BP:382`) ist ein Router-Vorschlag, kein H2-Wert; `unparsbar`/leer wird weiter nicht wiederholt.
- **`pruefgut_mangel` auf Fall-Ebene (E3).** Trigger `BP:32` greift. Ein Mangel ist eine Eigenschaft des Falls, nicht des Paars. Deshalb gibt es eine Bereinigungs-Datei je Prüfgut-Ordner statt einer neuen Kategorie je Lauf-Satz. **Triage:** `muss` = Bereinigung r1-f50 und r2-f24 nach H-B plus Sammelprüfung; **verworfen** = Kategorie je Paar und Zweitbewertung je NO-GO (Grund: bis zu 26-fache Arbeit für dieselbe Frage).
- **r1-f50 läuft weiter mit.** Kennliste und Block bleiben unverändert (Hans: keine Gen 4b; `GM:937-940` verlangt 20 Block-Fälle). Herausgerechnet wird nur in der Auswertung, bereinigt und unbereinigt nebeneinander wie in `grundlage_v4a.md:5`. H2-Urteil bereinigt.
- **Harness-Vergleich in beiden Maßen (E3).** Regel und Schwelle unverändert (`BP:386`). Hauptzeile „erkannt", „blockiert" daneben, wie H2.
- **Kopf an Kopf für Modell-Paare (L2, `BP:880`):** Je Harness wird das Paar mit dem höchsten „erkannt" gegen jedes andere nicht durchgefallene Paar desselben Harness verglichen, gleiche Regel `BP:386` (exakter gepaarter Test auf den Fällen, in denen sich zwei Arme unterscheiden, über scipy). p ≥ 0,05 → Kopf an Kopf → Runde 2. Grund: Alle 26 gegeneinander wären 325 Tests ohne Entscheidungsfrage.
- **`--messauftrag ohne-pf1`** wie Gen 4a und Trockenlauf. Vorbehalt in jeder Auswertung: Bei Plan-Fällen fehlt Pflichtfrage 1 des Live-Auftrags (`grundlage_v4a.md:30`).
- **Opus und Sol laufen normal mit, mit Vermerk „Kalibrier-Modell"** (`BP:391`). Die Kalibrierzahlen zählen dort ausdrücklich nicht als Paar-Messung; ihr Lauf hatte Frühabbruch aus.
- **Zweitbewertung aus der anderen Hersteller-Familie** als der gemessene Arm (AGL 6.3). Bei claude-Armen ohne Anthropic-Modell. Grenze aus M30 bleibt benannt.
- **Keine neue Doppelbewertungs-Stichprobe.** Gen 4a S5 steht bei 22/24 (`MEMO:241`). Trigger für eine neue: Wechsel des Zweitbewerter-Modells.
- **Reihenfolge:** Opus zuerst (Gegenprobe zu 2.2). Danach die Gruppen; lokal unabhängig davon. Cloud-Gruppen laufen gleichzeitig, weil sie verschiedene Harnesses nutzen, je Gruppe Paar für Paar.
- **Parallelität:** claude 4, opencode 4 (belegt: 4 gleichzeitig in 242 Aufrufen, ein Lock-Ereignis, M24), pi 2 (4 ist ⚠ BAUCH, `BP:383`, nie gemessen), Free-Modelle 2 (Limit unbelegt), lokal 1. Hochsetzen bei pi ist eine Router-Wahl am ersten fertigen pi-Paar.

### 4.3 HP-MUSE (entschieden, Hans 2026-10-31)

**HP-MUSE (aus `BP:40`):** „Ist Muse Spark 1.3 als `-contributor` für Dich dasselbe Modell? Go führt nur diese Fassung." Beleg: Zen führt `muse-spark-1.3`, Go nur `muse-spark-1.3-contributor`; ob es dasselbe Modell ist, ist nicht belegt (`plan/_runtime/W-PR2-ABDICHTUNG-AGLEICH-1_E4go_sub_bericht.md:10`, AGL 6.3). H4 nennt „Muse Contributor" schon als Gratis-Zugang (`BP:311`).
1. `-contributor` zählt als Muse Spark 1.3 für die Paare #17, #18.
2. `-contributor` wird gemessen, aber als eigenes Modell benannt; das Paar der Prüfliste „Muse Spark 1.3" bleibt dann unbeantwortet.
3. Muse fällt aus Runde 1.

**Entschieden: Antwort 2** (Hans 2026-10-31). `-contributor` wird in den Paaren #17 und #18 gemessen und in jeder Auswertung als eigenes Modell „Muse Spark 1.3 contributor“ benannt; ein Urteil gilt nicht als Urteil über „Muse Spark 1.3“ der Prüfliste (Z9), diese Zeile bleibt unbeantwortet. Kein Paar wartet; keine Freigabe auf „Muse Spark 1.3“ aus dieser Messung.

## 5. Etappen

| # | Etappe | notwendigkeit | Inhalt | Dateien |
|---|---|---|---|---|
| E1 | Frühabbruch auf „erkannt" | `muss` | `pr2_zaehle` bekommt `verfehlt_erkannt`; `pr2_block_entscheid` nutzt es (`GM:2532`). Block-Satz und Auswertung nennen beide Zählungen, das Lauf-Kopf-Feld `werte` nennt das Maß. Test mit synthetischem Block: 6 GO mit Hinweis-Kandidat → weiter; 5 GO ohne Kandidat → Stopp. | `GM`, `tests/test_gobias_messung.py`, Mitlauf `tests/test_pruefreihe2_pruefgut.py`, `tests/test_langstack_probe.py` |
| E2 | Laufausfall-Weg | `muss` | (a) `lauf_fehler` einmal wiederholen wie `betrieb` (`GM:2857`). (b) Serien-Stopp: 3 Fälle in Folge mit Endergebnis Laufausfall → keine neuen Fälle mehr, Satz `unterbrochen`, Ende-Satz ohne Urteil, eigener Exit-Code; laufende Aufrufe enden normal. Schalter `--serienstopp-aus` für den Fall, dass der Router die H2-Regel „nicht messbar" erreichen will (Zugang kaputt, nicht Server). (c) Schalter `--laufausfaelle-nachfahren`: Fälle mit endgültigem Laufausfall gelten als offen, neue Sätze hängen an, alte bleiben; der Block wird neu entschieden, wenn er davon betroffen ist. Ohne Schalter bleibt der Ablauf gleich. Tests je Teil. | `GM`, `tests/test_gobias_messung.py`, `docs/belege/pruefreihe2/README.md`, Mitlauf `tests/test_pruefreihe2_pruefgut.py`, `tests/test_langstack_probe.py` |
| E3 | Auswertung | `muss` | (a) `v4a/bereinigung.json` (Fall · Grund · Quelle · wer): r1-f50, r2-f24 nach H-B; `pr2_statistik` rechnet bereinigt und unbereinigt, H2-Urteil bereinigt. (b) Sammelliste: je sauberem Fall die Paare mit NO-GO, über alle Protokolle der Runde. (c) `pr2_vergleich` in beiden Maßen, offen auch bei offenen `erkannt`-Einträgen. | `GM`, `tests/test_gobias_messung.py`, `docs/belege/pruefreihe2/v4a/bereinigung.json`, Mitlauf `tests/test_pruefreihe2_pruefgut.py`, `tests/test_langstack_probe.py` |
| E4 | Reihen-Liste und Vorflug | `muss` | Paar-Liste versioniert `docs/belege/pruefreihe2/r1_laeufe.json`. Starter nach Muster `plan/_runtime/pruefreihe2/e6_lauf.py` mit `--liste`, aber versioniert unter `scripts/bench/pruefreihe2/r1_start.py` (der Ticket-Ordner ist ein Wegwerf-Ordner, ein gitignorierter Starter ginge mit ihm verloren); bei Exit „unterbrochen" hält er die Gruppe an. Vorflug je Start: Katalog und Abdichtung wie `vorpruefen`; Rollen-sha; bei lokalen Paaren `/health`, `/props` `model_path` und `build_info` gegen das Paar, `/slots` `n_ctx`, Stromlimit über `nvidia-smi`, Ausgabe-Grenze pi. Prüfgut-Scan `A-SCHLUESSEL` (gitleaks `--redact`). Stände vorhanden: 50/50 je Runde (gezählt 2026-10-31). | `docs/belege/pruefreihe2/r1_laeufe.json`, Starter in `plan/_runtime/pruefreihe2/` |
| — | Audit-Tor E1–E4 | `muss` | Code-Audit vor dem ersten Mess-Lauf (`WFB-AUDIT-02`). Kein Lauf auf ungeprüftem Läufer. | — |
| E5 | Cloud-Läufe | `muss` | Opus zuerst, allein. Halt H-OPUS prüfen. Danach Gruppen claude, opencode, pi je Paar für Paar. Nach jedem Paar: Ausfälle sichten, Harness-Fix-Zeile bei Bedarf (`BP:389`), `pruefreihe-auswerten`. Kosten-Summe je Paar nachhalten. | Lauf-Protokolle `laeufe/*_r1_paar_v4a*`, `ausfaelle.md` |
| E6 | Lokale Läufe | `muss` | Reihenfolge und Ablauf Abschnitt 5.1. | Lauf-Protokolle, `bonsai_3090.md`, Memo M34 |
| E7 | Zweitbewertung | `muss` | Je Protokoll `pruefreihe-stellen`, read-only Helfer, Entscheide in `<stem>_stellen.json`. Umfang: Abschnitt 7, Zeile „Zweitbewertung“. Danach Sammelprüfung: jeder saubere Fall mit mindestens einem NO-GO wird einmal am Stand geprüft (höchstens 19), Gegenlesen aus zweiter Familie. | `laeufe/*_stellen.json`, `v4a/bereinigung.json` |
| E8 | Auswertung und Papier | `muss` | Tabelle `docs/belege/pruefreihe2/r1_auswertung.md`: je Paar beide Maße mit Wilson, bereinigt und unbereinigt, Urteil, Fehlerbild, Dauer, Rauschblock (gleich von bewertbaren Paaren, wie `pr2_statistik` ihn schon ausgibt, `GM:3215`), Betriebs-Fehlerbild getrennt vom Modell-Urteil, Kosten (gemessener Teil und geschätzter Rest getrennt), Vermerke; Block „Bestands-Paare" und Block K getrennt. `pruefreihe-vergleich` je Gruppe (schließt M25). Liste für W-PR2-URSACHE und W-PR2-R2. Bauplan: `BP:396-398`, Kopf, A-GLEICH-Zustand, A-BESTAND. Memo M32, M34, M24, M31. Audit-Tor (Papier mit neuem Befund). | Bauplan, Memo, PROT, `r1_auswertung.md` |

**Tests je GM-Änderung:** `tests/test_gobias_messung.py` (Etappen-Tests) und, weil `pruefgut_bau.py` und `test_langstack_probe.py` GM laden (Abschnitt 8), `tests/test_pruefreihe2_pruefgut.py` und `tests/test_langstack_probe.py` als Mitlauf. **Audit E1–E4:** Pflicht, Code-Bau. **Kein Bau:** E5–E7 sind Läufe und Hand-Bewertung.

### 5.1 Ablauf lokale Paare

1. **Vorbereitung bei Hans:** GPU-Einstellung prüfen, Server Bonsai starten: `lokal_server_start.ps1` (Standard: Bonsai, Fenster 204.800, f16). PC darf nicht schlafen oder neu starten ⚠ BAUCH (Dauer über Nacht).
2. **Bonsai:** Vorflug, dann #9 pi, dann #8 opencode. pi zuerst, weil es halb so lange braucht und ein Fehlerbild früher zeigt.
3. **Server-Wechsel bei Hans:** Strg+C im Server-Fenster; `lokal_server_start.ps1 -Modell qwen -Fenster 204800 -KvTyp q8_0` (`bonsai_3090.md:64`); auf `/health` warten. Das Set meldet den Zeitpunkt und wartet; ein Wechsel im Lauf ist ausgeschlossen, der Vorflug prüft `/props` `model_path`.
4. **Qwen K:** Vorflug, K2 pi, K1 opencode. Während Qwen keine GPU-lastigen Programme bei Hans, weil nur rund 500 MiB frei sind (2.4) ⚠ BAUCH.

**Bei einem GPU-Absturz:**
1. Ein Fall wird `lauf_fehler`, einmal wiederholt, nach 3 Fällen in Folge hält der Lauf an (E2). Verlust: bis zu 6 Versuche, je 50–276 s wie in den gezählten Ausfällen (`_o32k`), also rund 5–28 min. Das ist eine Erfahrungsrechnung, keine Obergrenze: `--timeout 0` hat keine Stoppuhr, ein MiMo-Lauf lief 3731 s (Wert 7 „Notbremse").
2. Der Starter hält die Gruppe lokal an. Die Cloud-Gruppen laufen weiter. Das Set meldet Hans eine Zeile und sichert Zeitpunkt, `server_*.log`-Stelle und Windows-Ereignis in M34 (Trigger von M34).
3. Hans startet den Server neu. Das Set ändert nichts an der GPU-Einstellung.
4. Wiederaufnahme mit **gleichem Suffix** und `--laufausfaelle-nachfahren`: Erledigte Fälle bleiben, nur die ausgefallenen und offenen laufen. Ein Lauf-Protokoll geht nicht verloren.
5. **Zweiter Absturz in Runde 1 → Halt H-GPU.** Die Einstellung ist Hans' Wort, die Ursache offen; das Set legt die Lage vor.

Ausfälle durch den Absturz sind keine Aussage über das Modell und zählen nicht für den Ausfall-Abbruch, weil das Nachfahren sie ersetzt. Beide Sätze stehen im Protokoll.

## 6. Abnahme

```abnahme
id: A-R1-FRUEH
sagt: Der Frühabbruch zählt verfehlt nach dem Maß erkannt mit unveränderter Schwelle 5 von 12, auf den Lauf-Sätzen vor jeder Zweitbewertung; offene Einträge zählen nicht als verfehlt.
art: befehl
nachweis: python -m pytest tests/test_gobias_messung.py -k "fruehabbruch" grün; Gegenprobe aus Abschnitt 2.2 auf den Gen-4a-Protokollen: Opus r1 und Sol r1 stoppen nicht mehr
zustand: offen
etappe: W-PR2-R1 E1

id: A-R1-AUSFALL
sagt: Ein lauf_fehler wird genau einmal wiederholt, nach 3 Laufausfällen in Folge startet kein neuer Fall, und ein Neustart mit gleichem Suffix und Schalter holt nur ausgefallene und offene Fälle nach, ohne eine Zeile zu löschen.
art: befehl
nachweis: python -m pytest tests/test_gobias_messung.py -k "lauf_fehler or serienstopp or nachfahren" grün
zustand: offen
etappe: W-PR2-R1 E2

id: A-R1-BEREINIGT
sagt: Die Auswertung weist Fehlalarm und Urteil bereinigt und unbereinigt aus, und die Bereinigung steht je Prüfgut-Ordner in einer Datei mit Fall, Grund, Quelle und wer.
art: befehl
nachweis: python -m pytest tests/test_gobias_messung.py -k "bereinigung" grün; plan/belege/pruefreihe2/v4a/bereinigung.json
zustand: offen
etappe: W-PR2-R1 E3

id: A-R1-VERGLEICH
sagt: pruefreihe-vergleich liefert das Urteil in beiden Maßen und bleibt offen, solange ein Eintrag des jeweiligen Maßes offen ist.
art: befehl
nachweis: python -m pytest tests/test_gobias_messung.py -k "vergleich" grün
zustand: offen
etappe: W-PR2-R1 E3

id: A-R1-VORFLUG
sagt: Vor jedem Start stimmen Modell-Katalog, Abdichtung und Rollen-sha; bei lokalen Paaren stimmen model_path, build_info, n_ctx und Stromlimit mit dem Paar überein, sonst startet das Paar nicht.
art: handprobe
nachweis: plan/belege/pruefreihe2/r1_laeufe.json und Vorflug-Ausgabe je Gruppe im Protokoll; Gegenprobe mit absichtlich falsch benanntem Paar gegen den laufenden Server
zustand: offen
etappe: W-PR2-R1 E4

id: A-R1-LAEUFE
sagt: Für jedes der 26 Paare liegt ein Protokoll mit Kopf ohne-pf1, Prüfgut v4a und Frühabbruch an vor, das vollständig ist oder einen Abbruch mit Grund trägt; für #17 und #18 mit dem Modellnamen „Muse Spark 1.3 contributor“ (HP-MUSE entschieden).
art: fundstelle
nachweis: plan/belege/pruefreihe2/laeufe/*_r1_paar_v4a*.jsonl, Zählung der Köpfe und Ende-Sätze
zustand: offen
etappe: W-PR2-R1 E5, E6

id: A-R1-TABELLE
sagt: Die Auswertungs-Tabelle nennt je Paar beide Maße mit Wilson-Bereich, Urteil, Fehlerbild und Vermerke, ohne offene Zweitbewertung; je Vergleichsgruppe steht ein Vergleichs-Ergebnis, und die Listen für W-PR2-URSACHE und W-PR2-R2 stehen darunter.
art: fundstelle
nachweis: plan/belege/pruefreihe2/r1_auswertung.md
zustand: offen
etappe: W-PR2-R1 E7, E8
```

Dazu aus dem Bauplan: `A-SCHLUESSEL` (neu gefasst, E4), `A-BESTAND` (`BP:675`, E8) und der Runde-1-Teil von `Z-M1` (`BP:551`).

### 6.1 Halt-Fälle

- **H-OPUS — unnummeriert, Messgrundlage:** Opus stoppt trotz E1 im Frühabbruch. Das widerspräche 2.2. Das Set hält vor allen weiteren Paaren und legt vor, ob Fehler im Bau, Schwelle oder Prüfgut die Ursache ist.
- **H-GPU — unnummeriert, Hans' Einstellung:** zweiter GPU-Absturz in Runde 1 (5.1).
- **H-USD — Rahmen Hans (H3), Halt bei 100 USD (Hans 2026-10-31, Antwort „1“):** Summe bezahlter Zugänge erreicht **100 USD** (der Rahmen für Runde 1). Hans hat den Halt von 80 USD auf 100 USD gesetzt und damit den Widerspruch zwischen `BP:299` („Halt bei 80 %“) und der H3-Zeile `BP:310` aufgelöst; Bauplan und Plan sagen jetzt dasselbe. Beim Erreichen stoppen nur die bezahlten Zugänge; das Set legt die Summe vor, lokal, Abo und Free laufen weiter. Die Summe ist unvollständig, weil pi und claude-Fremdarme keine Kosten liefern (Wert 7); der Halt greift auf den gemessenen Teil.
- **H-ZUGANG — Halt (5):** Ein Zugang fällt nach einer Wiederholung ohne Ausweg aus, und ein kleiner Fix nach `BP:389` reicht nicht. Größere Fixes werden eigene Arbeit; W-PR2-URSACHE.
- **H-SCHLUESSEL — Halt (2):** Ein Schlüssel wird zufällig in Datei oder Ausgabe sichtbar. Es gibt keinen Scan über Ablagen mehr (4.1), die P0-Pflicht bleibt. Effekt: Zugangsdaten offengelegt.
- **H-ROLLE — unnummeriert:** Der Läufer verweigert die Wiederaufnahme, weil sich eine Bedingung geändert hat (`GM:3041`). Die Reihe darf nicht gemischt werden; Vorlage statt neuer Suffix.
- **Halt (5)** nach zwei Überarbeitungs-Runden mit gebundenem Einwand; **Halt (6), (7)** wie im Kern.
- **Kein Halt:** Kontingent leer → Serien-Stopp, Warten auf den Reset, eine Zeile im Protokoll (H3-Zusatz). Einzelner GPU-Absturz → 5.1. `zugriff_aussen` bei pi → M31-Trigger, Punkt in der Auswertung. „database is locked" gehäuft → M24-Trigger an `SYS-OPENCODE-DB-01`. Frühabbruch oder Ausfall-Abbruch eines Paars außer Opus → Regel-Ergebnis.

| Halt | wartet | läuft weiter |
|---|---|---|
| H-OPUS | E5, E6 | E7 für fertige Protokolle |
| H-GPU | lokale Paare | Cloud, E7 |
| H-USD | bezahlte Zugänge | lokal, Abo, Free |
| H-ZUGANG | Paare des Zugangs | alle anderen |
| H-SCHLUESSEL | Läufe des Zugangs | alle anderen |
| H-ROLLE | Paare der betroffenen Bedingung | prüfen, ob alle betroffen sind |

### 6.2 Bei Hans (Handgriffe, kein Entscheid)

- Server Bonsai starten, auf Qwen wechseln, nach einem Absturz neu starten (5.1). Das Set meldet jeweils den Zeitpunkt und wartet.
- PC während der lokalen Läufe wach lassen, kein Neustart.
- Während Qwen die GPU freihalten.

## 7. Werte (Wert · Quelle · Konsequenz)

| Größe | Wert | Quelle | Konsequenz |
|---|---|---|---|
| Aufrufe | 1.560 Obergrenze · 520 Untergrenze · + ≈ 5 % Wiederholungen ⚠ BAUCH | Abschnitt 3; `BP:375` | 60 je Paar; bei Frühabbruch 20 |
| Fallgrößen-Faktor | 1,15–1,35 | gezählt: Opus 66 s Trockenlauf gegen Median 88,6 s Gen 4a r1, Sol 93 gegen 106,9 s | Trockenlauf-Fälle sind klein (2.4); nur Cloud belegt, lokal ⚠ BAUCH |
| Zeit claude | 2,6 h → 3,0–3,5 h ⚠ BAUCH | Abschnitt 3 | wenig |
| Zeit opencode | 11,1 h ohne Free-Drossel, 14 h mit Parallel 2 für Free → 16–19 h ⚠ BAUCH | Abschnitt 3 | parallel zu pi möglich |
| Zeit pi | 14,0 h → 16–19 h ⚠ BAUCH | Abschnitt 3, Parallel 2 | MiMo allein 6,6 h, große Streuung |
| Zeit lokal | 35,1 h → 40–47 h ⚠ BAUCH, davon Bonsai 26–31 h, Qwen 14–17 h; mit Frühabbruch mindestens 11,7 h | Abschnitt 3; nur 2 Fälle je Paar | Parallel 1, eine GPU; läuft parallel zur Cloud |
| Gesamtdauer | rund 2 Tage Wanduhr ⚠ BAUCH, ohne Wartezeit auf Hans und Kontingent | oben | deckt sich mit der Bauplan-Spanne 35–51 h (`BP:397`) |
| Notbremse | `--timeout 0` | `GM:992`, `BP:381` | Ende nur über Lebenszeichen; ein MiMo-Lauf lief 3731 s |
| Wiederholung `lauf_fehler` | genau 1 | Set, M32 | Trockenlauf MiMo pi: Nachfahr-Lauf lieferte ein Urteil (AGL 6.3); deterministische Fehler kosten einen Versuch |
| Serien-Stopp | 3 Fälle in Folge ⚠ BAUCH | Set | Zählregel, keine Stoppuhr. 1–2 Fälle können Zufall sein; bei 3 liegt der Verlust nach den gezählten Ausfall-Dauern bei rund 5–28 min lokal (Erfahrungswert, keine Obergrenze, siehe Notbremse). Es entsteht kein Urteil, nur ein Anhalten |
| Frühabbruch | 5 von 12, Maß erkannt | H2; Hans 27.10.; `GM:942` | Abschnitt 2.2 |
| Ausfall-Abbruch | 10 von 20 | H2, `GM:948` | Schwelle unverändert; **Zählbasis ändert sich**: gezählt werden die nach dem Nachfahren verbliebenen endgültigen Laufausfälle. Ersetzte Ausfälle stehen im Protokoll und im Betriebs-Fehlerbild, aber nicht im Abbruchmaß. Betriebsstabilität und Modellfähigkeit stehen in E8 getrennt |
| Parallelität | claude 4 · opencode 4 · pi 2 · Free 2 · lokal 1 | 4.2 | Zwillinge laufen nie gleichzeitig (`GM:2849`); senkt das Tempo leicht |
| Ausgabe-Grenze lokal | 32.768 | `GM:1623`, M34 | sonst Leerlauf wie Läufe mit 8192 |
| Fenster lokal | 204.800, 1 Slot | `bonsai_3090.md:20`, `:70` | Rest für Eingabe rund 172.000 (M34) |
| Suffix | `paar_v4a` | 2.3 | trennt von Kalibrier `v4a` |
| Zweitbewertung | rund 520–910 Einträge ⚠ BAUCH | gezählt: Opus r1 35, Sol r1 21 Einträge; hochgerechnet 20–35 × 26 | größter Hand-Posten der Welle; je Protokoll ein read-only Helfer |
| USD bezahlt | rund 60–80 USD ⚠ BAUCH | gezählt aus Trockenlauf `kosten_usd` je Aufruf: Z.ai 0,044, DeepSeek 0,026, MiniMax 0,19, Mistral 0,14, MiMo 0,017, Muse 0,012, GLM go 0,048; pi und claude-Fremdarme gleichgesetzt, mal Faktor | innerhalb des Rahmens 100 USD; der Halt liegt bei 100 USD (H-USD, Hans 2026-10-31): Er kann in Runde 1 nur am oberen Ende der Schätzung greifen; Reihenfolge der Paare nach Kosten beobachten; nur als Rahmen geführt, kein Entscheidungsgrund |

### 7.1 Kontingente je Zugang (soweit belegt)

| Zugang | Paare | Aufrufe max | Beleg | Folge |
|---|---|---|---|---|
| Anthropic-Abo | #2, B1, B2 | 180 | Wochenkontingent: 92 % und später 0 % am 30.10. (`plan/protokolle/PROT_2026-10-30_set-r-7.md:47`, `:67`); Anteil je Aufruf nicht gemessen | Geteilt mit allen Sets. Bei Erschöpfung Serien-Stopp, Warten auf Reset |
| opencode go | #7, #15–#20 | 420 | Monatslimit gibt es (`BP:310`; Ausfälle `docs/renovation/bauplaene/BAUPLAN_SYS-BAUSYSTEM-01_PE5-PE6-Umbiegung.md:73`); Höhe nicht belegt. Stiller Wechsel Go → Zen im Lauf nicht erkennbar (`…E4go_sub_bericht.md:29`, `:39`) | Größter Einzelposten; go ist auch Prüfer-Zugang der Sets. Nach Limit können deren Gegenchecks ausfallen. Das steht in der Start-Meldung |
| Z.ai direkt | #4, #5, #6 | 180 | Limits nicht öffentlich (`plan/temp_reports/R7_EVAL_C_bericht.md:74`) | erster Lauf zeigt es |
| DeepSeek direkt | #21, #22, #23 | 180 | kein Limit belegt | — |
| OpenCode Zen | #11, #13 Free · #24, #25 bezahlt | 240 | Free „begrenzt", Höhe nicht belegt (`R7_EVAL_C_bericht.md:46-47`); nur in OpenCode | Free Parallel 2 |
| OpenAI | B3, B4 | 120 | nicht belegt | — |
| lokal | #8, #9, K1, K2 | 240 | keines | GPU-Plan 5.1 |

Kontingent ist kein Halt (H3-Zusatz). Ein 429 ist `betrieb`, nach einer Wiederholung greift der Serien-Stopp; die Wiederaufnahme holt die Fälle nach dem Reset nach.

## 8. Betroffene Dateien und Abhängigkeiten

| Datei | Änderung | Sperre (`welle_locks.json`, gelesen 2026-10-31) |
|---|---|---|
| `scripts/bench/gobias/gobias_messung.py` | E1–E3 | frei; in die Sperre aufnehmen |
| `tests/test_gobias_messung.py` | E1–E3 | frei |
| `scripts/bench/pruefreihe2/r1_start.py`, `tests/test_pr2_r1_start.py` | E4: Starter und Vorflug, versioniert (Wegwerf-Ticket-Ordner), nicht unter `plan/_runtime/` | frei |
| `scripts/bench/pruefreihe2/pruefgut_bau.py` | **leer**; lädt GM per `importlib` (`:2496-2505`) für `pr2_sitzung_lesen`; läuft als Leser mit, nur zu prüfen, dass das Laden hält | frei |
| `tests/test_pruefreihe2_pruefgut.py`, `tests/test_langstack_probe.py` | **leer**; laufen nach jeder GM-Änderung mit (laden GM, `test_langstack_probe.py:133-134`) | frei |
| `scripts/bench/pruefreihe2/lokal_server_start.ps1` | **leer** | — |
| `plan/belege/pruefreihe2/` (`README.md`, `r1_laeufe.json`, `r1_auswertung.md`, `v4a/bereinigung.json`, `laeufe/`, `ausfaelle.md`, `harness_fixes.md`, `bonsai_3090.md`) | Belege | frei |
| Bauplan, Memo, PROT | Papier E8 | diese Welle |
| `scripts/cli_adapter.py`, `scripts/claude_fremd.py`, `scripts/langstack_probe.py` | **leer**; Fix nur nach `BP:389` und mit Sperre | frei |
| `scripts/model_registry.py` | **leer** (`git diff` bleibt leer; `BP:468` W-PR2-FREIGABE) | — |
| `.opencode/agent/ks-pruefer.md`, `scripts/gegencheck.py` | **leer**, dürfen sich in der Reihe nicht unbemerkt ändern; Rollen-sha im Vorflug | — |
| Stände `%TEMP%\ks_pruefreihe2\…` | nur gelesen; 50/50 je Runde vorhanden | — |
| Außerhalb Repo: `~/.pi/agent/models.json`, Server-Ordner | **leer** | Hans |

**Wirkung auf andere Sets:** Mess-Läufe ändern nichts an Auswahl oder Registry. Geteilt sind Claude-Wochenkontingent, go-Monatslimit und `opencode.db` (M24). Änderungen an GM betreffen den Mess-Läufer und **vier weitere Ladestellen** (heute vorhanden; der E4-Starter kommt als fünfte dazu). Suche (`gobias_messung` in `scripts/`, `tests/` und `plan/_runtime/`, 2026-10-31, nach Plan-Gegencheck P-2 und R3 berichtigt): Im Repo nutzt kein Skript `import gobias_messung`/`from gobias_messung`; drei Stellen im Repo laden GM per `importlib.util.spec_from_file_location`: (1) `tests/test_gobias_messung.py` (der eigene Test), (2) `scripts/bench/pruefreihe2/pruefgut_bau.py:2496-2505` (`_gobias()`, ruft `pr2_sitzung_lesen`, `:2562-2564`), (3) `tests/test_langstack_probe.py:133-134` (`_gobias_modul()`). Außerhalb des Repos lädt das Wegwerf-Skript `plan/_runtime/pruefreihe2/e6_lauf.py:74` GM per `import gobias_messung as gm`; nach diesem Muster baut der E4-Starter. E1–E3 berühren `pr2_sitzung_lesen` nicht (Funktion `GM:2021`, Zählung und Ablauf liegen in `pr2_zaehle`, `pr2_block_entscheid`, dem Lauf-Ablauf), aber ein Fehler beim Laden von GM träfe alle diese Stellen; `e6_lauf.py` wird von keinem Test mitgeprüft. Darum laufen nach jeder GM-Änderung `tests/test_pruefreihe2_pruefgut.py` und `tests/test_langstack_probe.py` mit (Stand 2026-10-31: 198 grün). Erwähnungen in `claude_fremd.py`, `langstack_probe.py`, `pc_aus_wenn_fertig.py` sind Kommentare und Muster, kein Laden; sie ändern nichts.

**Abhängigkeiten:** Sichtung W-PR2-SICHTUNG, W-PR2-URSACHE und W-PR2-R2 folgen; keine davon ist hier Teil. Die Stand-Ablagen liegen im Temp-Ordner; ein Aufräumen dort stoppt die Reihe laut über die Manifest-Prüfung (`GM:1668-1671`).

## 9. Fremdlösungs-Nachweis (WFB-FVE-01)

Keine neue Fähigkeit. E1–E3 ändern Zähl- und Ablaufregeln im vorhandenen Läufer; die Fähigkeiten sind in F1–F3 geprüft und entschieden (`BP:505-529`: Mess-Läufer, scipy, jsonl-Ablage). Der Starter E4 ist Klebecode an den eigenen Läufer und vorhandene Programme, Muster `e6_lauf.py`; die Vorflug-Abfragen nutzen `/health`, `/props`, `/slots` des Fremd-Servers und `nvidia-smi`. Kein Kandidat nötig. **Zwei Gründe, getrennt:** (a) E1–E3 bauen keine Fähigkeit, sondern ändern Zählregeln und Ablauf im vorhandenen Läufer; dafür braucht es keine Ausnahme. (b) E4 (Starter und Vorflug) ist „Anbindungs- und Klebecode **an** ein Fremdprodukt“ (`docs/rules/WORKFLOW_BUILD.md`, `WFB-FVE-01`, Abschnitt „Auslöser“): eingehängt werden die Fremdprogramme `llama-server` (`/health`, `/props`, `/slots`) und `nvidia-smi` in den eigenen Läufer, ohne dass ein Merkmal gebaut wird, das ein Produkt am Markt führt. Das ist dieselbe Ausnahme wie in F7 (`BP:544`, agy-Abdichtung als Anbindung eines Fremdprogramms), nicht der Inhalt von F7. Die frühere Kurzform „Ausnahme wie F7“ war unscharf (Plan-Gegencheck, GLM-Hinweis). Der Router entscheidet das sichtbar; die Kontra-Prüfung kann den Punkt angreifen.

## 10. Risiken

- **Hochrechnung aus zwei kleinen Fällen:** Die Dauer kann deutlich abweichen, besonders lokal. Gegenmittel: Nach den ersten 20 Fällen je Paar liegt eine echte Zahl vor; das Set meldet sie.
- **Weniger Trennschärfe als erhofft:** n = 50 trennt nur Unterschiede ab etwa 20 Punkten (`BP:374`). Viele Vergleiche werden Kopf an Kopf; das ist die vorgesehene Weiterleitung nach Runde 2.
- **Frühabbruch wird milder:** Vor Zweitbewertung zählt ein Hinweis-Kandidat nicht als verfehlt, auch wenn er die Stelle nur streift. Ein schwaches Paar läuft dann die 60 Fälle zu Ende und fällt erst in der Auswertung. Kosten: mehr Aufrufe, kein falsches Urteil.
- **Bereinigung ist Ermessen:** r1-f50 ist ein Ermessens-Urteil (2.6). Beide Zahlen stehen immer nebeneinander. Neue Mängel aus E7 werden als Vorschlag ausgewiesen, Hauptzahl bleibt bis zu Deinem Wort unbereinigt für diesen Fall.
- **Zweitbewerter-Fehler:** gehen in jede Zahl ein. Ein read-only Helfer ist kein Orakel; Gen 4a S5 lag bei 0,92, Untergrenze 0,74 (`MEMO:241`).
- **Mistral pi:** verschmutzter Antworttext macht die Stellen-Erkennung unsicher (AGL 6.3); mehr Zweitbewertung, Befund für W-PR2-URSACHE.
- **Kostenhalt auf unvollständiger Messung:** Die 100-USD-Summe (H-USD-Halt, Hans 2026-10-31) enthält nur Aufrufe mit gemessenen Kosten; pi und claude-Fremdarme liefern keine (Wert 7). E8 weist „gemessener Teil" und „geschätzter Rest" getrennt aus; die Schätzung gilt nie als belegte Einhaltung des Rahmens.
- **Offene pi- und opencode-Abdichtung:** Die Spur-Erkennung findet relative Ausbrüche nicht (M31, `BP:164`). Jede Auswertung nennt die Grenze.

## ⚠ SCOPE-ÄNDERUNG

- `rein` Frühabbruch auf „erkannt" · Grund: Trigger GRUNDLAGE E8, Opus und Sol würden sonst stoppen (2.2).
- `rein` Wiederholung `lauf_fehler`, Serien-Stopp, Nachfahren · Grund: Trigger M32, Wiederaufnahme trägt sonst nicht (2.3).
- `rein` Fall-Bereinigung und Sammelprüfung `pruefgut_mangel` · Grund: Trigger `BP:32`, Hans' Entscheid „bereinigt werten“ (H-B); r1-f50 kann ein Urteil nur in einem engen Fall drehen (2.6).
- `rein` Harness-Vergleich in beiden Maßen · Grund: Hauptmaß Hans 27.10. (2.7).
- `rein` Vorflug mit Server-Abgleich · Grund: stille Modell-Verwechslung (2.4).
- `rein` Kontrollgruppe K (K1, K2) in Runde 1 · Grund: Hans 30.10., AGL Abschnitt 3; außerhalb der 23.
- `verworfen` Kernziel Z6 (Gemini Argon über agy) in dieser Reihe, einschließlich Opus über agy · wer: Hans 2026-10-30 · Grund: schnelles Kontingent-Limit (`BP:87`, `BP:345`). Der Kernziel-Text bleibt unverändert; Hans' Wortlaut liegt nur als Router-Übertragung vor (`PROT_2026-10-30_set-r-7.md` §9), siehe Treue-Antworten.
- `verworfen` Abnahme des Schlüssel-Scans über alle Ablagen · Grund: Hans 2026-10-31.
- `verworfen` Token-Zahlen für pi (Zeit ist gemessen) · Grund: Token sind keine Messgröße der Ziel-Karte; die Lieferung hängt am gesperrten Adapter (`BP:389`), der Vermerk „pi liefert keine Token" steht in jeder Auswertung (Abschnitt 3).
- `verworfen` Kategorie `pruefgut_mangel` je Paar und Lauf-Satz · Grund: Mangel gehört zum Fall (4.2).
- `verworfen` Nachholen der 15 Zweitbewertungen des Trockenlaufs · Grund: ohne Wirkung auf Runde 1 (2.8).
- `verworfen` neue Doppelbewertungs-Stichprobe · Grund: 4.2; Trigger Wechsel des Zweitbewerter-Modells.
- `geparkt` n-gram-Paar #10 (Z8 „spekulative Dekodierung mittesten") · wer: set-r-7 · Trigger: Probe P2 läuft · Park-Artefakt: Welle W-PR2-BONSAI, notwendigkeit `muss`, Status 🔶 (`BP:22`, Stufe B `BP:458-461`). Das Kernziel bleibt bei dieser Welle, nur dieser Teil kommt später.
- `geparkt` Gateway-Bau (Z7 „Gateway oder Einzel-Aufrufer": entschieden Einzel-Aufrufer, F4 `BP:531`) · wer: Konzept `K:131`, Hans H1 „a" `BP:297`, `BP:308` · Trigger: mehr als 3 Anbieter ohne eigenen Anthropic-Zugang · Park-Artefakt: Welle W-PR2-GATEWAY (`BP:30`). Diese Welle ändert daran nichts.
- `geparkt` Bau-Rolle messen · wer: Konzept `K:130`, Hans H1 „a" `BP:297`, `BP:308` · Trigger: Bau-Freigabe für ein Reihen-Modell wird verlangt · Park-Artefakt: Welle W-PR2-BAUROLLE (`BP:31`, `BP:334`). Diese Welle misst nur die Prüfer-Rolle.
- `geparkt` echte pi-Pfad-Sperre · wer: set-r-7 · Trigger: `zugriff_aussen` bei pi in R1 oder Hans will pi `belegt` · Park-Artefakt: Memo M31.
- `geparkt` Ursache der GPU-Abstürze · wer: set-r-7 · Trigger: erneuter Absturz oder Hans ändert die GPU-Einstellung · Park-Artefakt: Memo M34.
- `geparkt` falscher Name des pi-Startfehlers · wer: set-r-7 · Trigger: unklarer pi-Fehlstart · Park-Artefakt: Memo M33.

## Offene Punkte für die Prüfer

Kontra- und Treue-Antworten stehen unten, die Plan-Gegencheck-Antworten (Runde 1 und 2) stehen am Ende. Ausdrücklich zu prüfen war (beantwortet in „Kontra-Antworten"): ob E2 (b) Serien-Stopp nötig ist oder das Nachfahren allein reicht; ob `paar_v4a` für Opus und Sol statt Wiederverwendung der Kalibrier-Protokolle richtig bleibt, obwohl Fälle und Bedingungen bis auf den Frühabbruch gleich sind (120 Aufrufe).

## Kontra-Antworten

**Lauf:** `plan/_runtime/W-PR2-R1-PLAN_kontra.log` (Prüfung `2f08eae3b393`; Urteil `plan/_runtime/W-PR2-R1-PLAN_gegencheck_2f08eae3b393.log`; Angriffs-Datei `plan/_runtime/W-PR2-R1-PLAN_kontra_angriffe.md`). Prüfer: `opencode/opencode-go/glm-5.3-flash` (zai) **GO**, `pi/openai/gpt-6-luna` (openai) **GO**; auswertbar 2 von 2. Kein Bauteil gestrichen. GLM hat die Gegenrechnungen mit dem Läufer-Code selbst nachgezogen (Opus r1 6, Sol r1 7, Opus r2 6, Sol r2 5 `verfehlt`; Wilson 2/20 → 0,301, 1/19 → 0,246); das bestätigt die Zahlen in Abschnitt 2.2 und die Wilson-Werte in 2.6. **Berichtigt (Plan-Gegencheck P-1):** GLM hat die Wilson-Werte bestätigt, nicht eine Urteils-Kippung von r1-f50; die frühere Kurzfassung „von GLM nachgerechnet“ zur Kippung überzog.

| Bauteil | GLM 5.3 Flash | GPT-6 Luna | Antwort |
|---|---|---|---|
| E1 Frühabbruch auf „erkannt" | behalten | behalten | **gehalten** — Beleg: `pr2_block_entscheid` stoppt bei `verfehlt >= 5` (`GM:2532`); die Gegenrechnung (2.2) stoppt vier der sechs Arme, `pr2_erkannt` ließe sie weiter (`GM:2401`). Eine fertige Lösung gibt es nicht (Suche `verfehlt_erkannt` in `scripts/`: leer, GLM). |
| E2 (a) Wiederholung, (c) Nachfahren | behalten | behalten | **gehalten** — Beleg: im Modus `pruefreihe` ist jeder endgültige Satz „erledigt" (`GM:2391-2397`, `GM:3049-3051`), nur `betrieb` wird wiederholt (`GM:2857`); `ausfaelle.md:24,28,52,54,66,74,87` zeigen eingetretene `lauf_fehler`. **Berichtigung zu Luna:** ihre Zeilen `GM:508-510`, `:561-563` stehen im alten GOBIAS-Modus (`laufen`); die Aussage stimmt, der Beleg gehört zu `GM:2391-2397`. |
| E2 (b) Serien-Stopp | behalten, schwächster Punkt (Schaden nur Zeit und Kontingent) | behalten, Nutzen neben dem Nachholen „nicht belegt" | **gehalten, Gesamt-Einwand unten beantwortet** |
| E3 Auswertung (Bereinigung, Sammelliste, Vergleich) | behalten | behalten | **gehalten** — Beleg: Hans' Entscheid „bereinigt werten“ (`grundlage_v4a.md:5`); r1-f50 dreht ein Urteil nur bei ≥ 29/30 erkannt und genau 2 Fehlalarmen (2.6, berichtigt nach Plan-Gegencheck P-1; die frühere Aussage „kippt das Urteil eines Spitzen-Paars“ war falsch); `pr2_zaehle` kennt keine Bereinigung (`GM:2482-2485`); `pr2_vergleich` zählt nur `treffer` (`GM:2647-2648`). |
| E4 Reihen-Liste, Starter, Vorflug | behalten | behalten | **gehalten** — Beleg: der Kopf trägt nur die Adresse (`GM:1607`, `GM:2915-2917`), ein Abgleich mit dem Server fehlt (GLM: `/health`, `/props`, `/slots` nicht im Läufer). |
| Audit-Tor E1–E4 | behalten | — | **gehalten** — der Auslöser „Audit nach Code-Bau" greift mit dem Bau; stehende Tore sind `muss`. |
| E5 Cloud-Läufe | — | behalten | **gehalten** — das ist die Messung (Z2–Z4), `A-R1-LAEUFE`. |
| E6 Lokale Läufe | — | behalten | **gehalten** — Bonsai und Qwen K stehen in der Paar-Liste (Z8, `BP:22`). |
| E7 Zweitbewertung | — | behalten | **gehalten** — ohne sie bleiben `stelle_pruefen`-Einträge offen und die Zahlen unvollständig (`GM:2403-2406`). |
| E8 Auswertung und Papier | — | behalten | **gehalten** — ergibt die Paar-Urteile der Ziel-Karte; Papier-Nachzug aus feststehenden Ergebnissen. |

**Gesamt-Einwand (beide Prüfer, kein Streichen):** Der Serien-Stopp sei neben dem Nachfahren nicht als `muss` belegt; ohne ihn bleibe jede Messung durch das Nachfahren gerettet, der Schaden sei Zeit und Kontingent (GLM), und der Plan belege nicht, dass er zusätzlich nötig ist (Luna).

**Antwort: gehalten, `muss` bleibt, mit drei Belegen.**
1. **Der Schaden trifft Fremde, nicht nur diese Messung.** Das Anthropic-Wochenkontingent stand am 30.10. bei 92 %, später bei 0 % (`plan/protokolle/PROT_2026-10-30_set-r-7.md:47`, `:67`) und ist mit allen Sets geteilt; opencode go ist auch Prüfer-Zugang der anderen Sets (7.1). Ohne Serien-Stopp verbrennt ein leeres Kontingent ab Fall 20 noch 40 Fälle × 2 Versuche (`betrieb` wird einmal wiederholt, `GM:2857`) = rechnerisch 80 Aufrufe gegen den toten Zugang, mit Stopp höchstens 6.
2. **Die Pfade des Plans hängen daran.** „Kontingent leer → Serien-Stopp, Warten auf den Reset" (6.1 „Kein Halt", 7.1) und der GPU-Pfad (5.1 Schritt 1–2: der Starter hält die Gruppe an) brauchen ein Anhalten; das Nachfahren holt nach, hält aber nichts an.
3. **Lokal Zeit ohne Nutzen:** 35 Aufrufe à 50–276 s (gezählt, `_o32k`) sind rund 0,5–2,7 h gegen einen toten Server.

Es ist eine Zählregel (3 in Folge), keine Stoppuhr, und klein. Der Schaden ist belegt (geteilte Kontingente), darum nicht `soll`. Sieht der Router das anders, wäre Umstufung auf `soll` mit Park-Artefakt der saubere Weg; der Plan ändert das nicht.

**Offener Punkt aus dem Plan, von keinem Prüfer angegriffen:** `paar_v4a` statt Wiederverwendung der Kalibrier-Protokolle bleibt. Beleg: `fruehabbruch` steht in `_PR2_KOPF_GLEICH` (`GM:2962`); ein Kalibrier-Protokoll ohne Frühabbruch wird bei Frühabbruch an abgewiesen (`GM:3037-3042`). Wiederverwendung ginge nur mit einer Läufer-Änderung. Der Mehraufwand sind 120 Aufrufe (Opus und Sol je 60) und sie sind zugleich die Gegenprobe zu 2.2.

**Nicht-bindende Hinweise:** keine.

## Treue-Antworten

**Lauf:** `plan/_runtime/W-PR2-R1-PLAN_treue.log`, Urteil `plan/_runtime/W-PR2-R1-PLAN_gegencheck_289e77a38f00.log`, gegen `docs/renovation/konzepte/KONZEPT_SYS-BEWERTUNG-01_Pruefreihe-2.md` (K). Prüfer: `claude/claude-sonnet-5-5` **NO-GO**; `pi/openai/gpt-6.1-sol` **NO-GO**. Geprüft von 2 von 2. Treue ist Beweislast, kein Tor; jeder Punkt ist einzeln beantwortet. Zeilenangaben „P…" und „K…" der Prüfer beziehen sich auf die Prüf-Fassung des Plans (vor diesen Berichtigungen).

**Vorbehalt zur Prüfgrundlage:** Beide Prüfer haben nur Konzept und Plan gelesen, nicht den Bauplan. Deshalb steht in fast jeder Zeile „Hans-Zitat: keins". Hans' Entscheide stehen im Bauplan (H1 `BP:297`, `BP:308`; Paar-Liste und Zugänge `BP:59`, `BP:87`, `BP:345`, `BP:351`) und in AGL 4.1; ein Teil davon ist jetzt im Plan wörtlich nachgetragen (4.1 Punkt 3).

### Ablehnungsgründe (bindend, beantwortet)

| # | Befund | Antwort |
|---|---|---|
| T-1 | Sol Weitere Befunde 2, Sonnet Auffälligkeit 2: „Kein Ziel-Karten-Feld wird geändert" und „zeilengleich" stimmen nicht; „Ausgangswert" trägt den Zusatz zu agy und Mistral, der in `K:33` fehlt. | **berichtigt, Prüfer-Satz zur Hälfte falsch:** Die Kopie ist wörtlich aus dem **Bauplan** (`BP:59` trägt denselben Zusatz); Quelle der Ziel-Karte ist der Bauplan. Gegenüber dem **Konzept** unterscheidet sich das Feld durch Hans' Nachtrag vom 2026-10-30 (AGL Abschnitt 3 „Nachtrag Hans 2026-10-30 … Ziel-Karte auf 25 abgenommen"; danach auf 23 gesetzt, `PROT_2026-10-30_set-r-7.md` §9). Dieser Plan ändert das Feld nicht. Der Satz in der Ziel-Karte ist so gefasst und gegen `K:33` abgegrenzt. |
| T-2 | Sol, Sonnet: Z6 (Gemini Argon über agy) fällt ohne wörtliche Hans-Bestätigung weg und fehlt im SCOPE-Block. | **berichtigt, Beweis-Schärfung offen (kein Halt):** (a) Eintrag `verworfen` Z6 im SCOPE-Block ergänzt. (b) Hans' Entscheid vom 2026-10-30 steht dreifach im Bauplan (`BP:87`, `BP:345`, `BP:584`) und im Protokoll (§9). Ein **wörtliches** Hans-Zitat liegt nicht vor, nur die Übertragung „agy und Gemini Argon raus (Kernziel Z6 in dieser Reihe nicht gemessen)". Der Kernziel-Text bleibt unverändert. Gleiche Lage wie bei den Parks `BP:850`, `BP:882`: Hans' Entscheid ist dokumentiert, die Strengregel-Rubrik bleibt formal. Als offene Hans-Frage geführt (unten), nicht blockierend. |
| T-3 | Sol: der Teil „spekulative Dekodierung" von Z8 fällt weg. | **Welle, kein Wegfall:** `W-PR2-BONSAI` ist `muss`, Status 🔶, enthält Stufe B (`ngram-mod`, `ngram-simple`) und die Probe P2 (`BP:22`, `BP:458-461`). Diese Welle misst nur die Grundlinie; die SCOPE-Zeile für #10 nennt jetzt Kernziel, Trigger und Welle. |

### Weitere Befunde (Sol, Sonnet)

| # | Befund | Antwort |
|---|---|---|
| T-4 | Sol: „Versuchsobjekt: keins" trotz Vorversuchen. | **gehalten:** Das Feld steht wörtlich in der abgenommenen Ziel-Karte; Hans hat „keins" mit der Begründung abgenommen, die Proben seien Wegwerf-Proben und GOBIAS ein Praxisbeleg (H1, `BP:308`). Ziel-Karten-Felder setzt nur Hans. |
| T-5 | Sol: „Ausfall-Abbruch unverändert" ist irreführend, die Zählbasis ändert sich durch das Nachfahren. | **berichtigt:** Wert 7 sagt jetzt „Schwelle unverändert, Zählbasis ändert sich"; Modell-Urteil und Betriebs-Fehlerbild stehen in E8 getrennt. Der Prüfer-Satz stimmt. |
| T-6 | Sol: „höchstens rund 30 min" ist keine belastbare Obergrenze (`--timeout 0`, ein Lauf 3731 s). | **berichtigt:** 5.1 und Wert 7 nennen „rund 5–28 min" als Erfahrungsrechnung aus den gezählten Ausfall-Dauern, ausdrücklich ohne Obergrenze. Der Prüfer-Satz stimmt. |
| T-7 | Sol: Kostenhalt auf unvollständiger Messung (pi, claude-Fremdarme). | **berichtigt:** Risiken und E8: gemessener Teil und geschätzter Rest getrennt, die Schätzung gilt nie als Beleg für das Einhalten des Rahmens. Die Offenlegung stand schon in 6.1 und Wert 7. |
| T-8 | Sonnet 6: Ob die Frühabbruch-Zählung vor oder nach der Zweitbewertung gilt, steht nur im Risikoabschnitt. | **berichtigt:** 4.2 (E1) und `A-R1-FRUEH` nennen es jetzt; Beleg `GM:2523`. |
| T-9 | Sonnet 5: #12/#14 haben ein Endurteil ohne Beobachtung, #10 nicht; „höchstens 22" zählt sie mit. | **gehalten und ausgeschrieben:** #12/#14 folgen der Regel `BP:388` („nicht verfügbar", Zugang, nicht Modell; Hans 2026-10-30), #10 ist „noch nicht geprobt" (Abschnitt 3). Die Zählung sagt jetzt, dass #12/#14 ohne Wilson-Bereich zählen und getrennt ausgewiesen werden. |
| T-10 | Sonnet 7: Ressourcenrisiko Kontingent. | **gehalten:** steht offen in 7.1 und in der Start-Meldung; kein Treuebruch (Sonnet selbst). |
| T-11 | Sol 17, 18, 20: OpenRouter, Zen und Gateway nicht bewertet. | **gehalten:** OpenRouter fällt weg (Hans 2026-10-30, AGL 4.1 Punkt 3); Z.ai direkt gegen go ist #4 ↔ #7; Zen trägt Mistral und die Nemotron-Paare (`BP:351`); die Gateway-Frage ist mit F4 entschieden (`BP:531`); `claude-glm` ist in der Vor-Welle gelaufen (#6, `BP:20`), W-PR2-GLM selbst steht auf 🔶 (`BP:21`). Die Prüfer sahen den Bauplan nicht. |

### Lücken beider Prüfer (Zuordnung)

Elf Lücken-Gruppen: **6 Welle · 3 geparkt · 2 verworfen · 0 offen.** Keine wird in dieser Welle gebaut.

| Lücke (Sonnet # / Sol #) | Ausgang | Antwort |
|---|---|---|
| Runde 2 durchführen, 50 neue Fälle, gepoolt, Urteil „nach Runde 2 nicht unterscheidbar" (Sonnet 9b, 33, 39; Sol 6, 8, 59, 61, 62) | **Welle** | W-PR2-R2 (`BP:28`, `BP:466`); diese Welle liefert die Weiterleitungs-Regel und die Liste (E3, E8). |
| Weitere freie und billige Modelle sichten (Sonnet 19f, 31; Sol 54) | **Welle** | W-PR2-SICHTUNG (`BP:26`, `BP:280`). |
| Ursachen klären, eine Einstellung ändern (Sonnet 20, 32; Sol 55, 58) | **Welle** | W-PR2-URSACHE (`BP:27`, `BP:464`). |
| Freigabe-Karte pflegen, Auswahl zieht nur freigegebene Paare (Sonnet 35, 41; Sol 63–66) | **Welle** | W-PR2-FREIGABE (`BP:29`, `BP:468`); Hans setzt die Freigaben. |
| Messweg für das Prüfen mit Nachsehen im Projekt (Sonnet 40; Sol 68) | **Welle, erledigt** | W-PR2-MESSWEG ✅ (`BP:18`); R1 misst mit eingefrorenen Ständen. |
| Gleiche Denkstufe im Harness-Vergleich (Sol 26; Sonnet 6, 21, 24) | **Welle** | Hans-Entscheid F3 = 2 vom 2026-10-30 jetzt wörtlich in 4.1; die Trennung von Harness und Stufe bei Paaren mit Vermerk gehört zu W-PR2-URSACHE (`BP:27`: „genau eine Einstellung ändern"). Nur #21 ↔ #22 sind in R1 rein. |
| Spekulative Dekodierung (Sonnet 18; Sol 24, 25) | **geparkt** | W-PR2-BONSAI Stufe B (`BP:22`, `BP:458-461`), SCOPE-Zeile geschärft. |
| Gateway anschauen und entscheiden (Sonnet 16; „Bestätigung fehlt" bei Sonnet und Sol) | **geparkt** | W-PR2-GATEWAY (`BP:30`); Entscheid Einzel-Aufrufer F4 `BP:531`; Hans H1 „a" (`BP:297`, `BP:308`). SCOPE-Zeile neu. |
| Bau-Rolle (Sonnet „Bestätigung fehlt"; Sol 69) | **geparkt** | W-PR2-BAUROLLE (`BP:31`, `BP:334`); Hans H1 „a". SCOPE-Zeile neu. |
| Gemini Argon über agy (Sonnet 12) | **verworfen** | Hans 2026-10-30; SCOPE-Zeile neu; Beweis-Schärfung siehe T-2. |
| Token für pi (Sol 32) | **verworfen** | Token sind keine Messgröße der Ziel-Karte; die Lieferung hängt am gesperrten Adapter; der Vermerk bleibt. SCOPE-Zeile neu. |

### Teilweise und unklar (Zuordnung)

| Punkt | Antwort |
|---|---|
| Sonnet 10, 11; Sol 9–11, 44, 45 (Profi-Verfahren, Statistik, GO/NO-GO) | **gehalten:** Fremdlösungs-Nachweis F1–F6 (`BP:500-541`) und W-PR2-MESSWEG ✅; Wilson und exakter Binomialtest über scipy (`BP:386`, `GM:903-905`), in 4.2 jetzt benannt. GO/NO-GO-Linie: `scripts/gegencheck.py` bleibt unberührt (Abschnitt 8); Hauptmaß „erkannt" mit „blockiert" daneben (Hans 27.10.). |
| Sonnet 14, 15; Sol 16–19 (Zugänge) | **gehalten:** siehe T-11. |
| Sonnet 19a, 19b, 28b; Sol 49, 50 (Nemotron) | **berichtigt/gehalten:** Super VL ersetzt Ultra (Hans 2026-10-30, `BP:351`), jetzt in der Tabelle; die pi-Arme sind „nicht verfügbar" wegen der Anbieter-Regel. |
| Sonnet 19d; Sol 52 (Muse) | **gehalten/entschieden:** HP-MUSE (4.3) von Hans am 2026-10-31 entschieden (Antwort 2); #17 und #18 laufen als eigenes Modell „Muse Spark 1.3 contributor“, das Paar „Muse Spark 1.3“ der Prüfliste bleibt unbeantwortet. |
| Sonnet 22; Sol 35, 36, 38, 39 (Prüfgut) | **gehalten:** W-PR2-PRUEFGUT ✅ und W-PR2-REPARATUR ✅ (`BP:17`, `BP:24`); r1-f50 ist ein Ermessens-Rest, Hans H-B „bereinigt werten"; Stände 50/50 gezählt, Manifest-Prüfung `GM:1668-1671`. |
| Sol 37 (Lösungsschlüssel getrennt) | **gehalten:** der Kopf trägt `schluessel_sha256` (`GM:2963`), der Scan `A-SCHLUESSEL` schützt das Prüfgut (4.1); die Verwahrung ist Ergebnis von W-PR2-PRUEFGUT ✅. |
| Sonnet 25 (Betriebs-Stufe) | **gehalten:** `--effort` in Abschnitt 3 ist die Regel-Stufe je Harness (F3 = 2). |
| Sonnet 26; Sol 30, 32 (Kosten) | **gehalten/berichtigt:** Zeit ist gemessen; Kosten für pi und claude-Fremdarme fehlen und sind offen ausgewiesen (T-7). |
| Sonnet 30 (Rauschmaß-Auswertung) | **berichtigt:** E8 nennt den Rauschblock, `GM:3215`. |
| Sonnet 38 (Urteil ohne Wilson) | **berichtigt:** siehe T-9. |
| Sonnet 42; Sol 67 (Starter, Einmal-Skript) | **gehalten:** Das Werkzeug ist der Läufer im Repo (`pruefreihe`, `-auswerten`, `-vergleich`) mit versionierter Liste `r1_laeufe.json`; der Starter orchestriert nur die Liste. Neue Modelle laufen über denselben Aufruf (Abschnitt 3). |
| Sonnet 43; Sol 48 (unlesbares Urteil nie GO) | **gehalten:** ein `unparsbar`-Satz zählt bei Fehler-Fällen als nicht erkannt (`GM:2409-2410`) und auf sauberen Fällen als Fehlalarm; die Linie liegt im Leser `gegencheck.extract_verdict` (`BP:403`), nicht berührt. |
| Sonnet 45 (Betriebs-Zugang der Bestands-Paare) | **gehalten:** B1 und B2 Anthropic-Abo, B3 OpenAI direkt, B4 Sol auf opencode (Abschnitt 3, 7.1, `BP:312`, `BP:360`). |
| Sol 12 (Hauptmaß „erkannt") | **gehalten:** der Unterschied ist im Plan benannt (4.2, Vorbehalt `ohne-pf1`). |
| Sol 27, 28 (Zugang gleich, Rolle gleich) | **gehalten:** der stille Wechsel Go → Zen steht als Grenze in 7.1; Rollen-sha im Vorflug (E4); Fütterungs-Ungleichheiten pi ↔ opencode stehen in Abschnitt 3. |

### Offene Hans-Frage (Beweis-Schärfung, blockiert nichts)

**Z6 in dieser Reihe nicht messen.** Du hast agy und Gemini Argon am 2026-10-30 gestrichen (Grund: schnelles Kontingent-Limit). Das Protokoll hält nur die Übertragung fest; Sol hat seine Ablehnung teilweise darauf gestützt. Vorschlag zur Antwort: „Ja, Z6 bleibt in der Prüfreihe 2 unbemessen; Wiederaufnahme erst auf ein neues Wort von Hans." **Wenn Du nichts sagst: nichts, das Set arbeitet nach Deinem Entscheid vom 30.10. weiter.** Die Parks Gateway und Bau-Rolle stehen wie in `BP:850` und `BP:882` als formale Rubrik „Bestätigung fehlt"; ein Wort von Dir je Teil wäre auch dort nur Beweis-Schärfung.

## Plan-Gegencheck-Antworten

**Lauf Runde 1:** `plan/_runtime/W-PR2-R1-PLAN_plancheck.log` (Urteil `plan/_runtime/W-PR2-R1-PLAN_gegencheck_ed50fcc15611.log`). Prüfer: `opencode/deepseek/deepseek-flash` **NO-GO** (zwei falsche Aussagen, ein offener Widerspruch), `opencode/opencode-go/glm-5.3-flash` **GO** (2 Hinweise). Pflichtfrage „nicht ausgewiesene Entscheidung der Halte-Liste": DeepSeek Nein, mit dem Zusatz, dass eine verschobene Hans-Schwelle (P-3) sonst still eine wäre; GLM Nein. Das NO-GO bindet, weil es benennt, welche Aussage falsch ist. Alle Einwände sind am Läufer-Code (`pr2_wilson`, `pr2_urteil`, `GM:975-978`, Lauf 2026-10-31), an den Dateien und am Bauplan nachgeprüft; **drei von vier stimmen im Kern, einer ist zur Hälfte zu präzisieren.** Nach dieser Überarbeitung (Runde 1 von höchstens zwei) geht der Plan in Runde 2 des Gegenchecks.

| # | Einwand (Prüfer) | Klasse | Antwort |
|---|---|---|---|
| P-1 | DeepSeek: „r1-f50 kippt kein Urteil“ (Plan 15, 102, 417); Kontra-Satz „von GLM nachgerechnet“ überzieht | A, **berichtigt, Prüfer stimmt** | Nachgerechnet mit `pr2_urteil` auf den vier Gen-4a-Armen, je unbereinigt und bereinigt: Opus r1 `unklar`/`unklar`, Sol r1 `unklar`/`unklar`, Opus r2 und Sol r2 `klar durchgefallen`/`klar durchgefallen`. Grund: „klar bestanden“ verlangt Fang-Untergrenze ≥ 0,80 (`GM:975`); Opus r1 hat 0,664, Sol r1 0,488. Was r1-f50 tatsächlich ändert: nur bei ≥ 29 von 30 erkannt (Untergrenze 0,833; 28/30: 0,787) und genau 2 Fehlalarmen auf 20 (Obergrenze 0,301 gegen 0,246 bereinigt) dreht „unklar“ zu „klar bestanden“; sonst bei 1–8 Fehlalarmen nichts (nachgerechnet für Fang 29/30 und 24/30). Plan 1 (Punkt 3), 2.6, SCOPE-Zeile und Kontra-Zeile E3 sind berichtigt, der Kontra-Satz zu GLM auf „bestätigte die Wilson-Werte“ gesetzt. **E3 bleibt aus dem tragenden Grund:** Dein Entscheid „bereinigt werten“ (`docs/belege/pruefreihe2/v4a/grundlage_v4a.md:5`). Die Folgerung „Top-Modell-Urteil hängt an r1-f50“ ist gestrichen. Beleg Wilson-Zahlen: 0,301 und 0,246 stimmen (Prüfer und Lauf). |
| P-2 | DeepSeek, GLM: Abhängigkeitsanalyse falsch; `pruefgut_bau.py:2496-2505` und `tests/test_langstack_probe.py:133-134` laden GM | A, **berichtigt, Prüfer stimmt** | Gelesen: `pruefgut_bau.py:2496-2505` (`_gobias()`, lazy per `importlib`), benutzt über `pr2_sitzung_lesen` (`:2562-2564`); `test_langstack_probe.py:133-134` (`_gobias_modul()`). Es sind drei Ladestellen mit dem eigenen Test. Abschnitt 8: Satz berichtigt, `pruefgut_bau.py` (leer, Leser) und die Tests `test_pruefreihe2_pruefgut.py` und `test_langstack_probe.py` in die Tabelle und als Mitlauf in die Etappen E1–E3 aufgenommen. Lauf 2026-10-31 vor der Änderung: 198 grün. Sperrtafel: keine der Dateien ist belegt (nur `completed_log`). E1–E3 berühren `pr2_sitzung_lesen` weiterhin nicht (GLM bestätigt die Schlussfolgerung); gefordert ist die Nennung und der Mitlauf, nicht mehr Umfang. |
| P-3 | DeepSeek: H-USD 100 USD ist nicht mit H3 (`BP:309`) und `BP:398` („Halt bei 80 %“) versöhnt | A, **berichtigt, Prüfer stimmt; durch Hans-Entscheid aufgelöst (2026-10-31)** | Wortlaut gelesen: `BP:299` und H3-Zeile `BP:310` (der Prüfer-Verweis `BP:309` liegt eine Zeile daneben): „Halt bei 80 %“ stand am Kosten- und Kontingent-Rahmen; der Zusatz „Kontingent egal“ strich den Halt ausdrücklich nur „bei 80 % der Abo-Kontingente“; `BP:398` wandte den 80-%-Halt auf den USD-Rahmen an. Der Plan setzte deshalb in Runde 1 den Halt auf 80 USD und legte die Lesart offen vor. **Hans hat am 2026-10-31 (Antwort „1“) entschieden: Halt für bezahlte Zugänge in Runde 1 bei 100 USD.** Der Widerspruch ist damit Hans' Wort; Plan (4.1, 6.1 H-USD, Wert 7, Risiken) und Bauplan (`BP:299`, `BP:310`, `BP:398`) sind angeglichen. |
| P-4 | GLM Hinweis: `BP:402` zeigt auf eine Leerzeile, Inhalt `BP:403` | B, **berichtigt** | Die Zeile `GO/NO-GO-Linie` steht auf `BP:403`; Treue-Antwort Zeile „Sonnet 43; Sol 48“ berichtigt. |
| P-5 | DeepSeek, GLM: „Ausnahme wie F7“ in §9 unscharf (F7 ist die agy-Abdichtung) | B, **berichtigt, Prüfer stimmt zur Hälfte** | Der Prüfer-Satz stimmt für die Etikettierung. Sachlich gilt: E1–E3 brauchen keine Ausnahme (keine neue Fähigkeit, nur Zähl- und Ablaufregeln im Vorhandenen). Die Ausnahme „Anbindungs- und Klebecode **an** ein Fremdprodukt“ (`docs/rules/WORKFLOW_BUILD.md` §WFB-FVE-01 „Auslöser“) trägt nur E4 (Starter und Vorflug an `llama-server` und `nvidia-smi`). §9 nennt das jetzt getrennt, mit dem Hinweis, dass F7 dieselbe Ausnahme für einen anderen Gegenstand benutzt. |

**Kein Streichen, keine neuen Bauteile, keine Änderung an Ziel-Karte oder Kernzielen.** Berichtigt sind Aussagen und Zuordnungen; die Entscheidungen E1–E4 und ihre `notwendigkeit` bleiben. Die Wortlaut-Lesart zu H-USD (80 USD) ist durch Hans' Entscheid vom 2026-10-31 ersetzt: **H-USD bei 100 USD** (P-3).

**Lauf Runde 2** (nach Überarbeitung Runde 1; zweite und letzte erlaubte Runde): `claude-haiku-5-5` **NO-GO**, `gpt-6-luna` **GO**. **Haiku NO-GO** bezog sich auf die Lesart des Halts (H-USD bei 80 USD aus dem Wortlaut statt Hans' Wort); das bindet als Einwand, ist aber **durch Hans' Entscheid vom 2026-10-31 beantwortet**: Der Halt liegt bei 100 USD, Plan und Bauplan sind angeglichen, die Lesart ist nicht mehr die des Plans. **Luna GO.** Es bleibt kein gebundener Einwand offen; keine dritte Runde nötig. Hans' Entscheide stehen in 4.1 (Punkte 4 und 5).

**Lauf Runde 3** (nach Halt (5), `plan/_runtime/W-PR2-R1-PLAN_plancheck_r3.log`): `opencode/opencode-go/deepseek-v4.1-flash` **NO-GO**, `pi/openai/gpt-6-luna` **GO**. Das NO-GO bindet, weil es zwei konkret falsche Aussagen benennt; beide sind berichtigt, der Prüfer stimmt. Die Hinweise sind nicht bindend.

| # | Einwand (Prüfer) | Klasse | Antwort |
|---|---|---|---|
| R3-1 | DeepSeek: §8 falsch, `plan/_runtime/pruefreihe2/e6_lauf.py:74` lädt GM per `import gobias_messung as gm`; E4-Starter folgt diesem Muster; „ein Fehler beim Laden träfe beide Stellen“ und P-2 „drei Ladestellen“ unvollständig | A, **berichtigt, Prüfer stimmt** | Gelesen: `e6_lauf.py:74`. Das Skript liegt außerhalb des Repos. §8 nennt es jetzt als Ladestelle, „beide Stellen“ ist durch „alle diese Stellen“ ersetzt, die Zahl ist vier (plus E4-Starter). P-2 der Runde 1 bleibt als Verlauf stehen; die Zahl gilt in §8 jetzt. |
| R3-2 | DeepSeek: §2.5 „im Protokoll belegt“ falsch für die pi-Ausgabe-Grenze; `_PR2_KOPF_GLEICH` (`GM:2962-2966`) enthält nur `opencode_lokaler_provider` | A, **berichtigt, Prüfer stimmt** | §2.5 trennt jetzt: opencode im Lauf-Kopf belegt; pi nur in `~/.pi/agent/models.json`, geprüft von E4. „Keine Bau-Arbeit“ bleibt. |
| R3-3 | DeepSeek: §2.4 „Der Kopf weist nur die Adresse aus“ zu eng; `GM:2915-2917` schreibt auch den `modell`-Namen | B, **berichtigt, Prüfer stimmt** | Satz genauer gefasst: Adresse und `modell`-Name stehen im Kopf, ein Abgleich mit dem laufenden Server fehlt. |
| R3-4 | DeepSeek: Kurzfassung „keine offene Frage“ (Z. 19) widerspricht „Offene Hans-Frage“ | B, **berichtigt, Prüfer stimmt** | Kurzfassung: „keine offene Entscheidung“; Z6 ist nur ein Vermerk. |
| R3-5 | DeepSeek: Hinweis „Drei Dinge“ (Kurzfassung) lässt E4 als vierten `muss`-Bau weg; Hinweis „Z-M1 … 22 von 23“ nennt die Muse-Zeile nicht (engere Obergrenze 21); „Umfang Wert 7“ (E7) ist ein hängender Verweis | C, **berichtigt in Ticket #883** | Eingearbeitet: Kurzfassung nennt vier Dinge, E7 verweist auf Abschnitt 7. Z-M1: Obergrenze ist 20, nicht die im Hinweis genannte 21, weil die Muse-Zeile der Prüfliste zwei Paare trägt (#17, #18, `BP:354`). |
| R3-6 | Luna: GO, keine Einwände | — | Keine Antwort nötig. |

**Hans-Entscheid 2026-10-31** (nach Halt (5), Antwort „1“): berichtigen, **keine weitere Prüfrunde**, Plan veröffentlichen, Bau in neuem Chat. Damit gilt die Grenze „höchstens zwei Überarbeitungs-Runden“ als erreicht; R3 ist die letzte Prüfung dieses Plans.
