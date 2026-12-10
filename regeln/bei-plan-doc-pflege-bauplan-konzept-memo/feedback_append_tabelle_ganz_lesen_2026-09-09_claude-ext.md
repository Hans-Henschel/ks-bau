---
name: feedback-append-tabelle-ganz-lesen
description: "Vor ID-Vergabe in wachsenden Append-Tracker-Tabellen (PC-NN, C-NN, IDEE-NNN) bis ans Tabellenende lesen — ein Teil-Read sieht die letzten Zeilen nicht und kann eine Doppel-ID erzeugen"
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

Beim Lesen einer wachsenden Append-Tracker-Tabelle (ID-Reihen wie `PC-NN`, C-Nummern, IDEE-NNN) zur **Vergabe der nächsten Nummer** oder zur Bestimmung des „letzten Eintrags" IMMER bis ans physische Tabellen-ENDE lesen — nie mit einem `Read limit=N` abschneiden. Grund: Ein Teil-Read sieht die letzten Zeilen nicht und kann deshalb eine schon vergebene ID noch einmal vergeben (Doppel-ID).

**How to apply:** Nächste freie ID via `grep -oE "^\| PC-[0-9]+" <datei> | grep -oE "[0-9]+" | sort -n | tail -1` (oder Read ohne `limit` bis Dateiende) statt auf einen Teil-Read zu vertrauen. Nach jeder ID-Vergabe + jedem Tabellen-Edit: Doppel-Check (`uniq -d`) + Pipe-Spalten-Integrität (jede Zeile gleiche Pipe-Zahl) verifizieren — **VOR dem Commit/Push, nicht danach.**

**Tabellenzeile ENTFERNEN (nicht nur anhängen):** Mit `old_string = "\n<zeile>"` + leerem `new_string` kann der Umbruch-Konsum Nachbarzeilen zusammenkleben (am Edit-Werkzeug am 2026-12-02 einmal geprüft: Zeile in der Dateimitte, kein Verkleben; die Ursache ist nicht belegt). Vorsorglich die Zeile MIT ihrem abschließenden Umbruch matchen, und unmittelbar danach `grep -nE "\| <ID>-[0-9].*\| <ID>-[0-9]"` (Soll: 0 Doppelzeilen) fahren. Verwandt: [[feedback_subagent_berichte_grep_verifizieren]] (vor Weitergabe per Grep gegenprüfen).

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
(Datum aus dem Dateinamen, erste Aufnahme `635bb38f1a` 2026-09-09.) Umbau 2026-11-30: Alter Wortlaut des Beispiels (W6-E3b 2026-11-30; das Ziel liegt nur noch als `_archive/plan/fahrplan/CLEANUP_STAPEL.md`): „(CLEANUP_STAPEL §I-PC `PC-NN`, C-Nummern, IDEE-NNN)“; in der description stand „(CLEANUP PC-NN, C-NN, IDEE-NNN)“.
Abgelöst am 2026-12-02 (W8), Grund: Die description nannte einen Vorfall („verursachte“), den die Datei nicht belegt: Die Herkunft nennt nur die Erstaufnahme `635bb38f1a` (`git show -s 635bb38f1a`: „W-NEUTRAL-M1BC-1 C1: 65 B-Klauder-Regeln aus externem Claude-Gedaechtnis uebernommen“), keinen Fall; belegt ist nur, dass ein Teil-Read die letzten Zeilen nicht sieht; alter Wortlaut: „Vor ID-Vergabe in wachsenden Append-Tracker-Tabellen (PC-NN, C-NN, IDEE-NNN) bis ans Tabellenende lesen — Teil-Read verursachte eine Doppel-ID“
Abgelöst am 2026-12-02 (W8), Grund: derselbe Grund: Ob ein Teil-Read die Doppel-ID „vergibt“, hängt davon ab, ob die letzten Zeilen fehlen; die Folge ist möglich, nicht bewiesen; alter Wortlaut: „Grund: Ein Teil-Read sieht die letzten Zeilen nicht und vergibt eine schon vergebene ID (Doppel-ID).“
Abgelöst am 2026-12-02 (W8), Grund: Messung 2026-12-02 am Edit-Werkzeug: Datei „A, B, C“ (je eine Zeile), `old_string` = Umbruch + „B“, leerer `new_string`, Ergebnis `od -c`: „A C“ mit Zeilenumbrüchen (kein Verkleben; eine Messung); die Aussage „klebt Nachbarzeilen zusammen“ ist nur bedingt belegt, die Handlung (Zeile mit Umbruch matchen, Doppelzeilen-Probe) bleibt; alter Wortlaut: „NIE `old_string = "\n<zeile>"` + leerer `new_string` — der Umbruch-Konsum klebt Nachbarzeilen zusammen. Stattdessen die Zeile MIT ihrem abschließenden Umbruch matchen, und unmittelbar danach `grep -nE "\| <ID>-[0-9].*\| <ID>-[0-9]"` (Soll: 0 Doppelzeilen) fahren.“
