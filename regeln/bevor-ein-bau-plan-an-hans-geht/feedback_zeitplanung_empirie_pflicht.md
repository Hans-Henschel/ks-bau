---
name: Zeitplanung mit Empirie-Beleg — Pflicht
description: "Zeit-/Dauer-Aussage an Hans: Quelle ist das Tempo-Werkzeug, wo es misst, sonst Empirie-Beleg aus geschlossenen Tickets; ⚠ BAUCH nur ohne Vergleichswert."
lagen:
  - Bevor ein Bau-Plan an Hans geht
bindung: P1
maschinell geprüft: ""
---
# Zeitplanung mit Empirie-Beleg — Pflicht

## Regel

**Jede Zeit- oder Dauer-Aussage an Hans braucht im selben Satz einen Empirie-Beleg aus geschlossenen Tickets.** Grund: Ein Beleg verhindert aufgepumpte Dauer-Schätzungen ohne Messgrundlage (`description`). Ohne Vergleichswert steht an dieser Stelle **⚠ BAUCH** statt des Belegs (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“, Format unten); für laufende Welle-Updates gilt die Ausnahme unter „Wann diese Regel greift“. Quelle ist, wo das Tempo-Werkzeug (unten) keinen Wert liefert:
- Welle-Counts pro Klasse aus geschlossenen Tickets (Altbestand: `_archive/plan/fahrplan/Kalter_Stern_Erledigt_Archiv.md`)
- Durchlaufzeit geschlossener Tickets: `createdAt` ↔ `closedAt` am Issue (so rechnet `scripts/tempo_ableitung.py`, `_dauern`)
- Vergleich mit ähnlichen Initiativen (gleiche Klasse-Verteilung, ähnliches File-Volumen)

## Pflicht-Format

```
Vorhersage: X Stunden / N Wellen / Y Limit-Zyklen.
Empirie-Beleg: letzte M Klasse-K-Wellen brauchten median Z Stunden (Quelle: Archiv-Einträge YYYY-MM-DD..YYYY-MM-DD)
```

**Das Tempo-Werkzeug ist die Quelle** (`python scripts/tempo_ableitung.py messen` für Median und 80 %-Quantil der Durchlaufzeit und Landungen je Woche, `datum --von <Datum>` für ein vorgeschlagenes Datum, `pruefen --datum <Datum>` für ein genanntes Datum). Das gilt ausdrücklich auch für **Chat-Vorschläge** (jedes Datum oder jeder Abstand, den ich Hans im Chat nenne) und **Dauerschätzungen** (jede Stunden-, Tage- oder Wochen-Aussage): Sie nennen das Werkzeug als Quelle, nicht das Gefühl. Wo das Werkzeug nichts liefert, gilt der Ausweg unten.

Wenn KEIN Vergleichswert existiert (neue Initiative-Art, erste Klasse-4-Welle, neues bearbeitendes Set): explizit als **⚠ BAUCH** markieren + Kalibrierung nach erster Welle ankündigen.

## Anti-Pattern (verboten)

| ❌ Verboten | ✅ Erlaubt |
|---|---|
| „Das dauert 3 Sessions." | „Vorhersage: 1 Session. Letzte 5 Klasse-1-Wellen brauchten je 1 Session (Archiv-Einträge 2026-05-28..30)." |
| „Initiative I-X braucht 2 Wochen." | „6 offene Wellen Klasse-1+2. Vergleich I-Tok hatte 7 ähnliche Wellen in 5 Bautagen → ~5 Tage." |
| „Knapp eine Stunde Bau." | „Bauch: ~1h — keine Empirie für diese Art Skill-Edit. Kalibrierung nach Welle." |
| „Die SaaS-Phase ist groß." | „SaaS-Phase Bauch ~200-350 Wellen → 2-3 Limit-Zyklen. ⚠ BAUCH, brauche SaaS-Konzept für solide Schätzung." |

## Limit-Zyklus-Hochrechnung

Empirie 2026-05-28..30: 83 Bau-Wellen = 65% Wochenlimit → **~125 Wellen pro Vollzyklus**. ⚠ BAUCH: ein einzelner Messfall ohne auffindbare Quelle, kein Messwert.

Pro Initiative-Hochrechnung: Wellen-Bauch / 125 = grobe Zyklen-Zahl = grobe Kalenderwochen (Hans-Rhythmus 1 Limit-Zyklus = 1 Kalenderwoche).

## Wann diese Regel greift

- **Pflicht:** Bei jeder Antwort an Hans, die Stunden, Tage, Wochen, Monate, Wellen oder Zyklen nennt — Quelle ist das Tempo-Werkzeug, wo es den Wert liefert (Durchlaufzeit, Tempo, Datum); für Angaben, die es nicht misst (etwa Dauer oder Zahl einer bestimmten Welle), gilt der Empirie-Beleg nach Format oben oder ⚠ BAUCH. Diese Regel verlangt nie, ungefragt Zeiten zu nennen (`feedback_keine_session_ende_vorschlaege.md`); sie legt nur fest, woher eine genannte Zeit kommt.
- **Pflicht:** Bei jeder Roadmap-Update / Fortschritts-Bericht.
- **Pflicht:** Bei jedem Initiative-Eröffnungs-Vorschlag mit Aufwand-Hinweis.
- **Nicht-Pflicht:** Bei laufenden Welle-Updates innerhalb eines Bautag-Flows (Sub-Bericht-Zusammenfassung etc.) — da reicht Klasse-Angabe.

## Beziehung zu anderen Memories

- `feedback_keine_tageszeit_vorschlaege.md` — komplementär. Tageszeit-blind bedeutet: nicht „lass das morgen liegen". Diese Regel hier ist orthogonal: wenn ich Dauer SAGE, dann mit Beleg.
- `feedback_zwei_ebenen_immer_im_hauptchat.md` — Laien-Sprache zuerst. Zeit-Aussagen sind sehr Hans-relevant, müssen besonders klar formuliert sein. Tech-Detail (Welle-IDs, Klassen) gehört in den Empirie-Beleg-Teil.
- AGENTS.md Prozess-Gate „Zeitangaben“: kanonische Verankerung dieser Disziplin.

**Herkunft (ungeprüfte Praxis, 2026-05-31):** Vorher-Wortlaut der überholten Wege (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „`completed_at` ↔ `started_at` Differenzen aus PROT/Lock-File (ab 2026-05-31 systematisch)“ · Beispiel „(PROT 2026-05-28..30)“.

Alter Wortlaut (W6-E3b 2026-11-30): „- AGENTS.md Prozess-Gate „Zeitangaben“ (Regel eingefügt 2026-05-31): kanonische Verankerung dieser Disziplin.“
Abgelöst am 2026-12-02 (W8), Grund: F1/F6: „Jede Zeit- oder Dauer-Aussage … braucht … einen Empirie-Beleg“ ließ die Alternative des Kerns aus („Bei Zeitangaben: Empirie-Beleg nennen oder ⚠ BAUCH markieren“, `AGENTS.md:92 @ f1df21055f`; dieselbe Datei nennt sie unter „Pflicht-Format“ und „Wann diese Regel greift“ mit der Nicht-Pflicht für laufende Welle-Updates), und „Quelle ist immer:“ widersprach der Zeile „Das Tempo-Werkzeug ist die Quelle“ (`scripts/tempo_ableitung.py` hat die Unterbefehle `messen`, `datum`, `pruefen`, `stand`); alter Wortlaut: „Quelle ist immer:“
Abgelöst am 2026-12-02 (W8), Grund: F2: ein Lock-File mit `completed_at`/`started_at` liest kein Ticket-Skript (`grep -rln completed_at scripts/*.py` trifft nur `ci_testweg.py`, `schlank_messung.py`, `welle_merge.py`, dort Felder von CI-Läufen); die Durchlaufzeit geschlossener Tickets rechnet `scripts/tempo_ableitung.py` aus `createdAt` und `closedAt` der Issues (`_dauern`, :123-136, Abruf :101); alter Wortlaut: „`completed_at` ↔ `started_at` Differenzen aus Lock-File und Ticket-Stand am Issue (ab 2026-05-31 systematisch)“
Zusatz am 2026-12-02 (W8), Grund: F5: der Messfall „83 Bau-Wellen = 65% Wochenlimit“ ist ein einzelner Wert; eine Quelle dazu ist nicht auffindbar (`grep -rn "83 Bau" _archive regeln` trifft nur diese Zeile), die Hochrechnung „~125 Wellen pro Vollzyklus“ ist deshalb als ⚠ BAUCH gekennzeichnet; der datierte Satz bleibt wörtlich
