---
name: Tool-Output-Sichtung vor Hauptchat-Read/Bash
description: "Vor jedem Read/Bash mit erwartbar über 50 Zeilen prüfen, ob der Hauptchat das sehen muss; sonst Sub-Dispatch mit Filter-Auftrag, Hauptchat bekommt Destillat."
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

Vor jedem `Read` einer großen Datei (>50 Z.) oder `Bash` mit erwartbar großem Output (lange Greps, Volltext-Reads, Smoke-Test-Volltext-Output): pruefen ob der Hauptchat den Inhalt wirklich sehen muss. Bulk-Lesen geht an read-only Helfer (Kern `AGENTS.md` §„Der Router erzeugt nichts“); punktuelles Lesen zur eigenen Entscheidung bleibt beim Router (`AGENTS.md` §„Projekt“).

**How to apply:**

| Tool | Wenn Output ist... | Default-Aktion |
|---|---|---|
| Read mit limit nicht gesetzt | >50 Z. | offset+limit setzen ODER Sub mit Filter-Auftrag |
| Bash grep/find mit unklarem Volumen | erwartbar >100 Z. | head_limit setzen ODER Sub-Dispatch |
| Bash Smoke-Test/Verifikation | erwartbar mehrzeilig | tail-Filter ODER Sub-Dispatch |
| Read Hauptplan/Chronik-Archiv/Manifest | bekanntermaßen groß | offset+limit auf relevante Sektion |
| Sub-Notification | Sub-Bericht > 30 Z. | Sub mit Schreibwerkzeug schreibt den Volltext nach `_runtime/`, Hauptchat nur Kurz-Status; read-only Helfer liefern ihren Bericht im Rücklauf (`regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_sub_bericht_zuerst_datei_2026-09-06.md`, `AGENTS.md` §„Least Privilege für Agents“) |

**Mess-Stab:** "Wenn ich diesen Output in 3 Cycles nochmal cached re-einlese, kostet er mich Cache-Read. Ist der Inhalt das wert?" Bei Diagnose/Welle-Briefing meist nein - Sub-Filter spart 60-80 % Cache-Read fuer den Output (⚠ BAUCH, ohne Messweg).

**Herkunft (ungeprüfte Praxis, 2026-05-06):** Datum: frühester Git-Beleg `948033fb9b` des Satzes „Wenn ich diesen Output in 3 Cycles nochmal cached re-einlese". Umbau 2026-11-30: Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): Tabellenzeile „Read PROT/Chronik-Archiv/Manifest“.
Abgelöst am 2026-12-02 (W8), Grund: F1: „Sub muss Volltext in `_runtime/`“ nannte nicht die Ausnahme der Quelle: read-only Helfer haben kein Schreibwerkzeug und liefern ihren Bericht im Rücklauf (`regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_sub_bericht_zuerst_datei_2026-09-06.md:3`, `AGENTS.md:64 @ 24d112b3f1`); alter Wortlaut: „Sub muss Volltext in `_runtime/`, Hauptchat nur Kurz-Status“
