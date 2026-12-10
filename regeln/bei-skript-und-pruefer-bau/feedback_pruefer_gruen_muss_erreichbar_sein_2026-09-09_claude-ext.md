---
name: feedback_pruefer_gruen_muss_erreichbar_sein
description: "Beim Bau von Prüfern/Gates/Wächtern: 'nicht messbar' darf nie grün sein — aber Grün MUSS erreichbar bleiben, sonst ist der Prüfer ein Dauer-Alarm und wird ignoriert"
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

Wer einen **Prüfer** baut (Gate, Wächter, Health-Check, Ausstiegs-Check, Doc-Tor), muss **beide** Fehlerrichtungen gleichzeitig schließen — sie sehen im Code völlig verschieden aus, sind aber dieselbe Krankheit:

1. **Fail-open / Falsch-Grün:** „konnte nicht messen" wird als „alles sauber" ausgegeben. Typische Bauformen: `except: return []` (kaputte Datei ununterscheidbar von leerer Datei) · ein Fehlerwert, der zufällig wie ein legitimer Abwesenheitswert aussieht (`None` für „git-Fehler" UND für „Datei existiert dort nicht") · `stderr`-Warnungen ignorieren, weil der Exit-Code 0 ist · strukturell defekte Einträge still wegfiltern · `str(x)`-Vergleich statt Typprüfung, wodurch ein falsch typisiertes Feld lautlos auf nichts passt.
2. **Dauer-Alarm / toter Grün-Zustand:** der Prüfer kann rechnerisch **nie** grün werden. Nach einigen Läufen ignoriert man ihn — womit er faktisch wieder falsch-grün ist, nur über den Menschen statt über den Code.

**Die Regel:** *Wer nicht messen konnte, gibt keine Entwarnung — aber echte Ruhe MUSS grün sein können.* Drei Zustände statt zwei: `sauber` / `offene Punkte` / `nicht vollständig prüfbar`, wobei „nicht prüfbar" immer sticht. Vor dem Abnehmen ausdrücklich prüfen und **belegen**: *unter welchen konkreten Bedingungen wird dieses Ding grün?* Findet man die Antwort nicht, ist der Prüfer kaputt.

Eine belegte Ursache des toten Grün-Zustands (ein Fall, Herkunft): **ein legitimer Ruhezustand wird mit einem Messfehler verwechselt.**

**Why:** Beide Richtungen kosten dasselbe — ein Prüfer, dem man nicht glauben kann, ist schlechter als keiner, weil man ihm trotzdem glaubt.

**How to apply:** Beim Prüfer-Bau in den Auftrag/Brief schreiben: drei Zustände · „nicht prüfbar" sticht · Grün-Erreichbarkeit belegen. In der Abnahme gezielt Falsch-Grün-Zustände konstruieren lassen (Direct-CLI über `scripts/gegencheck.py` mit den freigegebenen Prüfern der Prüf-Stufe, adversarisch), nicht nur „läuft's durch". Verwandt: [[feedback_codex_gegencheck_default]] · [[feedback_subagent_berichte_grep_verifizieren]] · [[feedback_keine_pflaster_niemals_still]].

**Herkunft (ungeprüfte Praxis, 2026-07-19):** Beispiel Sitzungs-Exit (2026-07-19): Codex fand den toten Grün-Zustand erst in der zweiten Abnahme-Runde, nachdem es in Runde 1 vor genau diesem Muster gewarnt hatte.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Fallbeispiel, Ausnahme (ii)): „Beispiel Sitzungs-Exit: „kein aktiver Claim" (= normaler Zustand nach jedem Abschluss) zählte als „Transport-Status nicht beweisbar" — dadurch war grün unmöglich.“
Abgelöst am 2026-12-02 (W8), Grund: Zahl „drei“ ohne Messweg (F5): die Datei belegt keinen Läufe-Zähler, die Herkunft nennt zwei Abnahme-Runden; alter Wortlaut: „Nach drei Läufen ignoriert man ihn — womit er faktisch wieder falsch-grün ist, nur über den Menschen statt über den Code.“
Abgelöst am 2026-12-02 (W8), Grund: Rangaussage „häufigste“ ohne Messweg (F7): die Herkunft nennt einen Fall (Sitzungs-Exit, 2026-07-19), keine Zählung; alter Wortlaut: „Die häufigste Ursache für den toten Grün-Zustand: **ein legitimer Ruhezustand wird mit einem Messfehler verwechselt.**“
Abgelöst am 2026-12-02 (W8), Grund: Der Prüfweg ist `scripts/gegencheck.py` mit den freigegebenen Prüfern der Stufe (Kern: Fremd-Modell-Gegenchecks laufen als Direct-CLI über `scripts/gegencheck.py`, `AGENTS.md:85`); die Regel `regeln/bei-modell-runner-und-pruefer-wahl/feedback_codex_gegencheck_default_2026-09-11_claude-ext.md` sagt: „Die Modellwahl folgt dem aktuellen Adapter/der Registry, nicht einem festen Codex- oder Companion-Pfad.“ (F2); alter Wortlaut: „In der Abnahme gezielt Falsch-Grün-Zustände konstruieren lassen (Codex-Direct-CLI, adversarisch), nicht nur „läuft's durch".“
