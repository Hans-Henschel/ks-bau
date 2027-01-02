---
name: feedback_n1_fehlschlag_kein_faehigkeitsurteil
description: Ein einzelner Fehlschlag ist kein Fähigkeits-Urteil; wann eine Messung zählt (Kontrolle, Latte vorher, bestanden / durchgefallen / nicht entschieden)
lagen:
  - Bei Messungen, Spikes und Belegen
bindung: P2
maschinell geprüft: ""
---

Aus **einem** empirischen Fehlschlag NIE ein Fähigkeits-Urteil („Modell/Tool kann X nicht") ableiten und schon gar nicht so landen (`ticket_sitzung.py landen`, Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“). Erst **wiederholen** (Reproduzierbarkeit klären: deterministischer Bug vs. intermittierendes Rauschen), und **vorhandene Messdaten als Quer-Check** ansehen, bevor man ein Modell/Tool abwertet. Live-Gegenstück zu [[feedback_eigene_erklaerung_ist_hypothese_2026-09-09_claude-ext]] (Kausal-Story) und [[feedback_eigenmessung_verteidigen_2026-09-09_claude-ext]] (Sub-vs-Eigenmessung): hier ist der Fehler die **Übergeneralisierung aus n=1**.

**Gegenprobe — wann Wiederholung DOCH etwas aussagt:** **Merksatz:** n=1 trägt kein Fähigkeits-Urteil · n≥3 mit **gleichem Fehlerbild** ist ein Betriebs-Signal für die Werkzeug-Wahl · ein Fähigkeits-Urteil braucht ein **ausgewertetes, falsches Ergebnis** — ein ausgebliebenes Ergebnis ist keins.

**Wie anwenden:** (1) Vor „Modell/Tool kann X nicht" den Lauf **mindestens 1–2×** (⚠ BAUCH, Faustwert) wiederholen — ein einzelner vertauschter Token/Wert ≠ Defizit. (2) Ein fast-perfektes Ergebnis mit **einer** Abweichung ist allein kein Fähigkeitsfund; ob es Rauschen/Sampling ist, zeigt erst die Wiederholung (1): verschwindet die Abweichung, spricht das für Rauschen/Sampling, bleibt sie bei gleicher Eingabe, spricht das für einen deterministischen Fehler. (3) Vor der Abwertung vorhandene Bench-/Score-Daten (`docs/belege/bench_data/`) gegenchecken — widersprechen sie, gilt die Ein-Lauf-Deutung als nicht belegt. (4) Fehl-Deutung, die schon gelandet ist, sofort korrigieren (Titel + Widerruf-Banner + betroffene Folgepunkte). Verwandt: [[feedback_spike_timeout_ist_das_resultat_2026-09-09_claude-ext]], [[feedback_subagent_berichte_grep_verifizieren]].

## Wann eine Messung zählt

Gilt für jede neue Messung, nach der ein Modell oder Werkzeug aufgenommen oder ausgeschlossen wird. Ältere Urteile werden nur berichtigt, wo ein Mangel der Messung belegt ist. Messen bleibt Pflicht; ein Probebetrieb ersetzt die Messung nicht.

1. **Erst die Messung prüfen.** Vor dem ersten Kandidaten gehen ein sicher guter und ein sicher schlechter Fall durch denselben Aufbau wie später die Kandidaten. Der gute muss als gut herauskommen, der schlechte als schlecht; dann ist die Kontrolle gelungen. Kommt einer falsch heraus oder lief keine solche Probe, zählt kein Ergebnis; erst den Aufbau reparieren. Eine fertige Musterlösung und eine absichtlich falsche prüfen nur die Auswertung, nicht den Aufruf. Lief nur das, fehlt noch ein leichter Fall mit bekannter Antwort durch den echten Aufruf.
2. **Latte vorher.** Vor dem ersten Ergebnis stehen schriftlich fest: was „gut“ und „schlecht“ ist, die Latte, die höchste Fallzahl und mit welcher Wahrscheinlichkeit ein guter Kandidat besteht. Liegt diese Wahrscheinlichkeit unter 80 % (Richtwert, ⚠ BAUCH; die Latte selbst darf niedriger sein), vor dem Start Fallzahl oder Verfahren ändern. Das gehört zur Planung: Ein klares Ergebnis, das schon vorliegt, macht eine fehlende oder kleine Wahrscheinlichkeit nicht ungültig. Nach dem ersten Ergebnis wird die Latte nie gesenkt; geschieht es doch, gilt die alte. Eine neue Latte gilt nur für eine neue Messung mit neuen Fällen und wird offen genannt.
3. **Drei Ergebnisse.**
   - **bestanden:** Die Kontrollen stimmen und die vorher festgelegte Regel für „bestanden“ ist erreicht.
   - **durchgefallen:** Die Kontrollen stimmen und die Zahlen tragen das Verfehlen: Auch der obere Rand der Unsicherheit liegt unter der Latte, oder der schrittweise Test hat seine untere Grenze erreicht.
   - **nicht entschieden:** alles andere, auch Abbruch, Zeitablauf, Ausfall, zu wenige Fälle, misslungene Kontrolle.

   Ein Mangel muss belegt sein. Fehlt im Bericht nur eine Angabe, ist das noch kein Mangel: nachsehen oder nachfragen, nicht auf „nicht entschieden“ ausweichen.
4. **„Nicht entschieden“ zählt nie als durchgefallen.** Bis zur neuen Messung bleibt alles, wie es war: Der Bestand bleibt; ein neuer Kandidat wird weder aufgenommen noch ausgeschlossen, er bleibt offen. Im Betrieb auf ein anderes Werkzeug auszuweichen ist kein Urteil.
5. **Aufwand klein halten.** Fall für Fall messen und aufhören, sobald es klar ist (sequentieller Test nach Wald), mit fester Obergrenze; ist sie ohne Entscheid erreicht: nicht entschieden. Beispiel: gut 90 %, schlecht 70 %, je 5 % Irrtum. Jeder Treffer zählt +0,251 (ln 0,9/0,7), jeder Fehler −1,099 (ln 0,1/0,3); ab +2,944 bestanden, ab −2,944 durchgefallen. Die Fälle müssen voneinander unabhängig sein und in zufälliger, vorher fester Reihenfolge kommen.

| Verfahren | Kandidat mit 90 % besteht | Kandidat mit 70 % besteht | Fälle im Mittel (90 %) |
|---|---|---|---|
| fest 30 Fälle, Latte: Wilson-Untergrenze 0,80 (29 Treffer) | 18 % | 0 % | 30 |
| fest 100 Fälle, gleiche Latte (88 Treffer) | 80 % | 0 % | 100 |
| schrittweise, höchstens 30 | 74 % | 3,5 % | 21 |
| schrittweise, höchstens 35 | 81 % | 4 % | 22 |

Die Verfahren sind **nicht gleich streng**: Die Wilson-Latte verlangt, dass 80 % sicher erreicht sind; der schrittweise Test entscheidet nur zwischen 90 % und 70 %, ein Kandidat mit 80 % bleibt oft unentschieden.
Rechenzeile für „mindestens k von n bei wahrer Quote p“: `python -c "from scipy.stats import binom; print(binom.sf(29-1, 30, 0.9))"` (Ergebnis 0,18).

**Herkunft (ungeprüfte Praxis, 2026-08-03):**
**Gegenprobe 2026-08-03/04 — wann Wiederholung DOCH etwas aussagt (Set-E, W-VidFund-12/13):** derselbe Prüfer `glm-5.2` fiel **dreimal in Folge** aus: W12 r7 Abbruch nach 901 s Stille · W13 r2 rc=1 mit 0 Zeichen Ausgabe · W13 r3 Abbruch nach 900 s Stille (11,9 kB erzeugt, dann blockiert). Der Partner-Prüfer las **denselben** 44-KB-Text zweimal vollständig und urteilte detailliert — der Text scheidet als Ursache aus. **Trotzdem ist das KEIN Fähigkeits-Urteil:** kein einziger Lauf lieferte ein falsches Urteil, alle drei lieferten **gar keins**. Das ist **Verfügbarkeit/Lauf-Stabilität in diesem Setup**, nicht Können — die Unterscheidung ist der ganze Punkt. Konsequenz war operativ (Ersatz-Prüfer per `--pruefer-override`, wie W12 r8), nicht bewertend.
Abgelöst am 2026-12-25 (#5576), Grund: Beschreibung um die Voraussetzungen gültiger Messurteile erweitert, alter Wortlaut: „description: Ein einzelner Fehlschlag ist kein Fähigkeits-Urteil — vor Modell-/Tool-Abwertung wiederholen + vorhandene Bench-Daten als Quer-Check konsultieren“.
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:91,103 @ 6bef3b4423` (gelandet wird über `ticket_sitzung.py landen`; direkt auf `main` committet niemand), alter Wortlaut: „und schon gar nicht so nach main pushen“ · „Fehl-Deutung, die schon nach main ging“.
Abgelöst am 2026-12-02 (W8), Grund: Binnenwiderspruch: dieselbe Datei verlangt „Reproduzierbarkeit klären: deterministischer Bug vs. intermittierendes Rauschen“ (Absatz 1) und „ein Fähigkeits-Urteil braucht ein ausgewertetes, falsches Ergebnis“; „Rauschen/Sampling“ ist ohne Wiederholung eine unbelegte Ursache, und „fast sicher falsch“ trägt keine Messung; alter Wortlaut: „Ein fast-perfektes Ergebnis mit **einer** Abweichung = Rauschen/Sampling, kein Fähigkeitsfund.“ · „(3) Vor der Abwertung vorhandene Bench-/Score-Daten (`docs/belege/bench_data/`) gegenchecken — widersprechen sie, ist die Ein-Lauf-Deutung fast sicher falsch.“ · Merksatz: „n=1 sagt nichts · n≥3 mit **gleichem Fehlerbild** ist ein Betriebs-Signal für die Werkzeug-Wahl · ein Fähigkeits-Urteil braucht ein **ausgewertetes, falsches Ergebnis** — ein ausgebliebenes Ergebnis ist keins.“
