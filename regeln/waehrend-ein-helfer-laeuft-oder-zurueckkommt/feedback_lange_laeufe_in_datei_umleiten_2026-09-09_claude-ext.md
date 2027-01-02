---
name: feedback-lange-laeufe-in-datei-umleiten
description: "Lange Fremd-CLI-Läufe (gegencheck/kontra/build) immer in eine Logdatei umleiten, nie durch einen Schwanz-Filter abholen"
lagen:
  - Während ein Helfer läuft oder zurückkommt
bindung: P2
maschinell geprüft: ""
---

Jeden langen Direct-CLI-Lauf mit `> _runtime/<welle>_<anlass>.log 2>&1` fahren und das Ergebnis
aus der Datei lesen — **nie** die Ausgabe eines Hintergrund-Laufs durch `Select-Object -Last N` /
`tail` / `head` abholen.

**Why:** Wird die Ausgabe eines langen Laufs beim Abholen durch einen Schwanz-Filter (`Select-Object -Last N`) gekürzt, enthält die Ausgabedatei nur den Schwanz; fertige Prüfer-Urteile können fehlen, und der Lauf muss komplett wiederholt werden. `gegencheck.py` legt sein Urteil zusätzlich selbst unter `_runtime/` ab (`scripts/lauf_log.py`, `scripts/gegencheck.py:82` und `:4874`); die Umleitung sichert den vollständigen Strom unabhängig davon.

**How to apply:** Beim Absetzen des Laufs die Umleitung mitschreiben, nicht beim Abholen filtern.
Das Filtern passiert danach beim Lesen der Datei (dort ist es verlustfrei). Gilt auch für
`cli_adapter.py run` und `build.py`. Siehe [[feedback_run_in_background_default_2026-09-11_claude-ext]] und
[[feedback_eigenmessung_verteidigen_2026-09-09_claude-ext]].

**Herkunft (ungeprüfte Praxis, 2026-08-15):** Am 2026-08-15 (W-TESTLEICHEN-A) habe ich einen Pflicht-Wiederholungslauf durch `Select-Object -Last 12` gefiltert: die Ausgabedatei war 313 Byte groß, enthielt nur den Aggregat-Schwanz, und beide fertigen Prüfer-Urteile waren weg. Der Lauf musste komplett wiederholt werden. Fehlerbild-Zwilling zu `SYS-PRUEFER-ERNTE-01` — dort lag die Ursache am Werkzeug, hier am Aufrufer.

Alter Wortlaut (W6-E3b 2026-11-30): „Siehe [[feedback-run-in-background-default]]“ (der Verweis zeigte auf keine Datei).
Abgelöst am 2026-12-01, Grund: `scripts/gegencheck.py:80` und `:4630` (Selbst-Ablage des Urteils nach `_runtime/` seit 2026-09-05, Commit `e9cb4af14e`; `kontra.py` erbt sie), alter Wortlaut der Why-Zeile: „`gegencheck.py` und `kontra.py` schreiben **keine** dauerhafte Mitschrift. Wird ein Pflicht-Wiederholungslauf beim Abholen durch einen Schwanz-Filter (`Select-Object -Last N`) gekürzt, enthält die Ausgabedatei nur den Aggregat-Schwanz, die fertigen Prüfer-Urteile sind weg und der Lauf muss komplett wiederholt werden.“
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger `scripts/gegencheck.py:4630` zeigte auf einen Kommentar zur Prompt-Datei; die Selbst-Ablage steht an `scripts/gegencheck.py:82` (`import lauf_log`) und `:4874` (`lauf_log.schreibe_lauf_log(`), gemessen mit `grep -n lauf_log scripts/gegencheck.py`; alter Wortlaut: „`gegencheck.py` legt sein Urteil zusätzlich selbst unter `_runtime/` ab (`scripts/lauf_log.py`, `scripts/gegencheck.py:4630`); die Umleitung sichert den vollständigen Strom unabhängig davon.“
