---
name: Helper-Skript-Encoding-Konvention (Windows cp1252)
description: Helper-Skripte + atomic_write_json caller_hint nur mit ASCII printen. Zeichen, die cp1252 nicht kodieren kann (z.B. Pfeil, Emoji), unter Windows-cmd → UnicodeEncodeError; bei solchem `caller_hint` bricht `atomic_write_json` vor dem Schreiben ab.
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---
# Helper-Skript-Encoding-Konvention (Windows cp1252)

## Regel

**In Helper-Skripten unter Windows: nur ASCII in `print()` und `atomic_write_json(caller_hint=...)`.**

- Statt `print("OK [gruen-marker]")`: `print("OK gruen")` oder ASCII-Marker `print("OK [GREEN]")`
- Statt `caller_hint="nach [gruen]-Audit"`: `caller_hint="nach gruenem Audit"`
- Statt `print(f"... {x} [pfeil-rechts] {y}")`: `print(f"... {x} -> {y}")` (ASCII-Pfeil) oder `print(f"... {x} to {y}")`
- Text mit Umlauten nie als inline `python3 -c`-Argument durch die Windows-Shell reichen — Skript-Datei schreiben und ausführen.

## Symptome

- Skript-Lauf druckt Stack-Trace mit `UnicodeEncodeError: 'charmap' codec can't encode character ...`
- Bei `caller_hint` mit einem Zeichen, das cp1252 nicht kodieren kann (z.B. `→` U+2192, Emoji; `é`, `ö`, `—` sind in cp1252 darstellbar), bricht `atomic_write_json` im Pre-Write-Log-`print` (`utils.py:554`, `caller_hint` eingesetzt bei `:551`) ab, **bevor** geschrieben wird (`tempfile.mkstemp` `utils.py:573`, Schreiben `:587`): die Zieldatei bleibt unverändert
- Skript-Exit-Code wird 1; unter Windows-cmd ist die Datei bereits korrekt geschrieben, wenn der Fehler in einem späteren `print()` des Skripts nach dem Aufruf liegt (der `OK`-Log in `atomic_write_json` enthält nur Dateiname und Größe, `utils.py:655`)

## Bezug

- `utils.py` `atomic_write_json` (Pre-Write-Log-`print`, Wurzel-Stelle `utils.py:554`, nicht angefasst)

## Wann diese Memory greift

Bei jeder Helper-Skript-Schreibung unter Windows ODER bei `atomic_write_json`-Aufruf mit `caller_hint`.

**Herkunft (ungeprüfte Praxis, 2026-05-17):**
**Wurzel (2026-05-17 W-PC-Stab0):** Helper-Skripte (temp_reports/*.py) und atomic_write_json caller_hint werden unter Windows-cmd via cp1252 enkodiert. Unicode-Sonderzeichen (Emoji gruen-Marker, Pfeil rechts, etc.) fuehren zu UnicodeEncodeError mit Exit-Code 1 - auch wenn das eigentliche atomic_write_json bereits durchgelaufen ist.

Alter Wortlaut der Bezug-Zeilen (W6-E3b 2026-11-30; Zeile verschoben, Ziel nur noch im Archiv): „`utils.py` atomic_write_json Z.467 print-Statement (Wurzel-Stelle, nicht angefasst)“ und „MEMO_Parallel_Chat_Stabilisierung D5/D6“.
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel C 5.6b; „geparkt" ohne Park-Artefakt zählt nicht als Parken, Kern `AGENTS.md:48`; Ausnahme (d)): Abschnitt in alter Fassung: „## Wurzel-Variante (geparkt fuer Stab2)  `utils.py` Top-Level koennte mit `sys.stdout.reconfigure(encoding='utf-8')` global gehaertet werden. Codex-Pre-Welle hat Skepsis geaeussert ob das alle Sub-Process-Calls abdeckt. Aktuell Konvention-Variante (diese Memory) statt Wurzel-Variante. Eskalation zu Wurzel-Variante wenn: - Pattern wiederkehrt trotz Konvention - Subprocess-Aufrufe ohne cp1252-Schutz auftauchen - Mehr als 3 Drift-Befunde gleicher Wurzel sammeln sich in MEMO_Stab"
Abgelöst am 2026-12-01 (W7-E3b), Grund: `utils.py:551-554` setzt `caller_hint` in das Pre-Write-Log-`print` ein, das vor `tempfile.mkstemp` (`utils.py:573`) und vor dem Schreiben (`utils.py:587`) läuft; ein UnicodeEncodeError dort bricht ab, bevor geschrieben wird, die Aussage „hat trotzdem geschrieben“ stimmt für den Auslöser `caller_hint` nicht; alter Wortlaut (Symptome): „- atomic_write_json hat **trotzdem geschrieben** (Atom-Operation lief durch print-Failure)“ · „- Skript-Exit-Code wird 1, obwohl File-Status korrekt“; der Herkunfts-Satz oben („auch wenn das eigentliche atomic_write_json bereits durchgelaufen ist“) bleibt als Chronik der Erstbeobachtung stehen und gilt für den `caller_hint`-Fall nicht.
Aus dem Regelteil hierher verschoben (W7-E3b 2026-12-01; Belegfall/Chronik gehört in den Herkunfts-Block, Schreibregel `regeln/bei-regel-kern-und-memory-pflege/regel_regeln_schreiben_kopf_kern_aufnahme_2026-11-15_ticket-1978.md`), Abschnitt „## Bezug“ in alter Fassung: „- `utils.py` `atomic_write_json` (print-Statement, Wurzel-Stelle, nicht angefasst)“ · „- `_archive/vorhaben/MEMO_Parallel_Chat_Stabilisierung.md` D5/D6“ · „- W-PC-Stab0 (erste Real-Befund-Symptome)“.
Abgelöst am 2026-12-01 (W7-E3b), Grund: `utils.py:551-554` druckt `caller_hint` im Pre-Write-Log vor `tempfile.mkstemp` (`:573`) und vor dem Schreiben (`:587`), „trotz erfolgreicher Schreibung“ stimmt für diesen Auslöser nicht; alter Wortlaut (Beschreibung): „Helper-Skripte + atomic_write_json caller_hint nur mit ASCII printen. Unicode-Sonderzeichen unter Windows-cmd cp1252 → UnicodeEncodeError trotz erfolgreicher Schreibung.“
Abgelöst am 2026-12-01 (W7-E3b Audit R1), Grund: empirisch `'\u00e9'.encode('cp1252')` = `b'\xe9'`, `'\u2014'.encode('cp1252')` = `b'\x97'`, `'\u2192'.encode('cp1252')` = UnicodeEncodeError (Zeichen als Codepunkt geschrieben, Ausgabe in Python-Darstellung): nicht jedes Nicht-ASCII-Zeichen scheitert, nur das von cp1252 nicht kodierbare; die Handlung „nur ASCII“ bleibt; alter Wortlaut (Beschreibung): „Helper-Skripte + atomic_write_json caller_hint nur mit ASCII printen. Unicode-Sonderzeichen unter Windows-cmd cp1252 → UnicodeEncodeError; bei nicht-ASCII `caller_hint` bricht `atomic_write_json` vor dem Schreiben ab.“ · alter Wortlaut (Symptome): „- Bei nicht-ASCII `caller_hint` bricht `atomic_write_json` im Pre-Write-Log-`print` (`utils.py:554`, `caller_hint` eingesetzt bei `:551`) ab, **bevor** geschrieben wird (`tempfile.mkstemp` `utils.py:573`, Schreiben `:587`): die Zieldatei bleibt unverändert“
Abgelöst am 2026-12-01 (W7-E3b Audit R2), Grund: „nur dann“ war absolut; der Nicht-Windows-Zweig mit Warn-Print nach dem Schreiben (`utils.py:600,608-613`) ist damit nicht ausgeschlossen, die Regel gilt für Windows-cmd; alter Wortlaut (Symptome): „- Skript-Exit-Code wird 1; die Datei ist nur dann schon korrekt geschrieben, wenn der Fehler in einem späteren `print()` des Skripts nach dem Aufruf liegt (der `OK`-Log in `atomic_write_json` enthält nur Dateiname und Größe, `utils.py:655`)“
