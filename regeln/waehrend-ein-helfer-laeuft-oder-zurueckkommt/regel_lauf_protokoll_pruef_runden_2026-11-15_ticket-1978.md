---
name: Lauf-Protokoll — kein Schatten-Ledger, vier benannte Zustandsdateien
description: "[P0] Jeder Versuch steht am Issue, nie in einer zweiten Datei; zulässig sind Puls-, Pause-Datei, Prüf-Runden-Buch, Bau-Bericht; das Buch wird nie gelöscht."
metadata:
  type: regel
lagen:
  - Während ein Helfer läuft oder zurückkommt
  - Bei Auditor-Lauf-Prüfung
bindung: P0
maschinell geprüft: ""
---

# Lauf-Protokoll — kein Schatten-Ledger, vier benannte Zustandsdateien

Jeder Versuch wird **am Issue** mitgeführt (Stand-Notiz, Kommentare, PR-Beschreibung), nicht in einer zweiten Datei (sonst gäbe es neben dem Issue eine zweite Welle-Wahrheit; Stand und Übergabe stehen nur am Issue, siehe „Kein Schatten-Ledger“ unten):
- **Bau-Dispatch-seitig gibt es KEIN persistentes Lauf-Protokoll** (`build.py` führt keine Job-/State-Dateien, mit denen ein Lauf fortgesetzt wird; es schreibt allein den Bau-Bericht, Vierte Ausnahme). Belegt wird ein Bau über sein **Ergebnis** (erzeugte Dateien + git-Diff) und den Vermerk am Issue.
- **Stand-Notiz, Kommentare am Issue und PR-Beschreibung** sind der menschenlesbare Niederschlag jedes Versuchs (Ergebnis, relevanter Fehlgrund, Fundort des vollständigen Laufbelegs; keine Vollabschrift — nicht in eine Maschinen-Datei).
- **Explizit KEIN zweiter Schatten-Ledger.** Ein Werkzeug, das mehr Feldtiefe braucht (z. B. den vollständigen Laufbeleg eines Schritts), schreibt dessen Fundort in einen Kommentar am Issue — nicht in eine neue JSON-Datei. **Zulässig sind allein die vier benannten Ausnahmen** (Puls-Datei · Pause-Datei · Prüf-Runden-Buch · Bau-Bericht): Puls- und Pause-Datei gehören genau EINEM Lauf, tragen keine Historie und keine Welle-Wahrheit; das Prüf-Runden-Buch trägt Historie und wird zum Zählen gelesen, aber keine Welle-Wahrheit. Eine weitere Zustandsdatei ist kein Grenzfall, sondern ein neuer Vertragspunkt — sie wird hier benannt oder sie existiert nicht.

## Erste Ausnahme: die Puls-Datei

`cli_adapter.py --puls-datei <PFAD>` schreibt im Takt (`adapter_puls.PULS_INTERVALL`, Standard 2 s) eine atomar ersetzte JSON-Datei mit `zustand` / `bytes_stdout` / `bytes_stderr` / `last_activity_at` / `ruhe_s` / `zeilen` / `treffer`. Sie ist **kein Schatten-Ledger**: sie gehört genau EINEM laufenden Prozess, wird pro Lauf frisch angelegt (`tempfile.mkstemp`, z. B. `build.py:399`, `gegencheck.py:2492`), trägt **keine** Historie und wird **nie** gelesen, um einen Lauf fortzusetzen — nur um ihm zuzusehen.

**Lebensdauer und Löschpunkt:** entsteht mit dem Spawn, endet mit dem Lauf. Gelöscht vom Aufrufer im `finally` (`adapter_puls.loesche_puls`, `build.py:454`, `gegencheck.py:2551`). Überlebt sie einen Absturz, bleibt sie liegen; kein Lauf liest sie wieder.

## Zweite Ausnahme: die Pause-Datei

Hält der Bau-Graph an einem Hans-Tor an, kann er nicht als laufender Prozess stehenbleiben; die Antwort kommt vielleicht am nächsten Tag. Er legt seinen Stand deshalb auf die Platte. Sie steht nach **derselben** Schablone wie die Puls-Datei, mit **einem** Unterschied: **sie WIRD gelesen, um einen Lauf fortzusetzen** — das ist ihr Zweck. **Kein Schatten-Ledger ist sie aus drei Gründen:** sie gehört genau EINEM Lauf · sie trägt **keine** Welle-Wahrheit (Stand und Übergabe stehen am Issue; sie trägt nur den Merkzettel des Graphen) · sie trägt **keine** Historie (ein fortgesetzter Lauf ersetzt sie, er hängt nicht an).

Die vier Festlegungen:
1. **Lebensdauer: entsteht am Halt, endet mit dem Fortsetzen** — nicht mit dem Lauf. **Wert: keine Zeitgrenze, kein TTL. Quelle:** der Halt wartet auf einen Menschen. **Konsequenz:** eine nie beantwortete Pause bleibt liegen, bis Punkt 2 oder 3 greift — eine Frist würde genau die Antwort wegwerfen, auf die gewartet wird.
2. **Lösch-Punkt: der nächste neue Lauf im selben Ordner** räumt den Faden; ein wartender Halt weist ihn laut ab. Der anhaltende Lauf löscht nicht, sein Ende nähme den Wiederaufsetz-Punkt mit. **Zweiter Lösch-Punkt: `orca_ticket.py ende`** — die Datei liegt im Ticket-Ordner und geht mit ihm.
3. **Aufräumen nach Absturz: keines nötig.** Die Datei bleibt bis zu einem Lösch-Punkt liegen.
4. **Zeiger: keiner.** Der Ablageort ist fest.

**Ablage und Format:** `_runtime/graph_checkpoints.sqlite` im Ticket-Ordner, git-ignoriert, Format des LangGraph-Checkpointers.

## Dritte Ausnahme: das Prüf-Runden-Buch

Die Zählung der Überarbeitungs-Runden (Regel 9; keine Rundenzahl hält an, ab der vierten neuen Fassung nur eine laute Warnung, keine Sperre) braucht ein Gedächtnis über Prozessgrenzen und Hand-/Graph-Weg hinweg; die Issue-Spur trägt es nicht (Lauf-Kommentare des Graph-Starters kennen weder Plan-Pfad noch Fassung noch Zahl der Urteile, `gegencheck.py` und `kontra.py` schreiben keinen Kommentar). Das Buch steht nach derselben Schablone wie Puls- und Pause-Datei, mit **zwei** Unterschieden: **es trägt Historie** und **es wird gelesen, um den nächsten Lauf zu zählen**. Die Festlegungen:
1. **Ort:** `<git-common-dir>/ks_pruef_runden/` (`git rev-parse --path-format=absolute --git-common-dir`), ein Ordner im gemeinsamen git-dir, damit alle Worktrees dasselbe Buch sehen; unversioniert, nur lokal; als Beleg dient im Regelfall der Vermerk am Issue bzw. im Prüf-Kommentar am Ticket und nicht das Buch, weil das Buch nur die Zählung der Überarbeitungs-Runden trägt.
2. **Inhalt:** **eine** JSON-Datei **je Prüflauf** (Name = `pruefung_id`) mit Kette (Prüf-Art + Ursprungs-Papier-Pfade), Plan-Doc der Kette, Fassungs-Hash, Start- und Endzeit, den **Prüfer-Plätzen mit auswertbarem Urteil** (Slot/Modell, kein Urteilstext), Ergebnis (alle GO ja/nein), Exit und Wortlaut der Hans-Go-Marke; **keine** Welle-Wahrheit, keine Prüfer-Texte, keine Befund-Inhalte. **Zählung:** eine Fassung einer Kette zählt als **eine** Runde, sobald über alle ihre Versuche hinweg mindestens ein auswertbares Urteil (GO oder NO-GO) auf ihr liegt; weitere Versuche derselben Fassung zählen nicht neu; eine Fassung nur mit Total-Ausfall oder Exit 3 zählt nicht; zurückgesetzt wird nur durch die Freigabe der Plan-Kette (eine Fassung mit den Prüfer-Plätzen der Stufe (ab W3) über ihre Versuche, alle auswertbaren Urteile GO), deren Pfad-Menge dem Plan-Doc der Kette genau entspricht. Dafür trägt das Buch je Lauf die Plätze mit auswertbarem Urteil und das eine Feld „alle GO" (kein Urteil je Platz, kein Text).
3. **Wer schreibt:** allein `scripts/gegencheck.py` (über `scripts/pruef_runden.py`), je Lauf genau seine eigene Datei (gestartet, dann beendet); kein anderer Schreiber; getrennte Dateien verhindern den Schreibkonflikt, nicht den Wettlauf gleichzeitiger Läufe derselben Kette (benanntes Restrisiko, geparkt als P-5, Park-Artefakt `docs/vorhaben/bau-system/495-sys-haerte-01/BAUPLAN_SYS-HAERTE-01_W-HAERTE-B.md`). **Wer liest:** `gegencheck.py` (Zählung vor der Prüfer-Wahl, nur das Zählen, nie ein Fortsetzen eines Laufs) und die Warnung ab der vierten Fassung (Liste der gezählten Läufe).
4. **Kein Löschen:** kein Aufräumer, keine Rotation, keine Frist; eine Löschung wäre Löschung statt Verschiebung (Halte-Liste 2) und braucht Hans' Go. Ein verlorenes Buch lässt die Zählung bei null beginnen (sichtbare Folge: die Warnung kommt später); `orca_ticket.py ende` löscht es nicht, weil es im gemeinsamen git-dir liegt.
5. **Grund:** ohne Gedächtnis zählt die Rundenzahl (Warnung ab der vierten Fassung) nur durch Erinnern; ein Zähler in Langfuse zählt ohne Schalter still zu wenig, die Issue-Spur trägt keine Kette.
6. **Ausfall:** ist das Buch nicht lesbar oder schreibbar, läuft der Prüflauf weiter mit lauter Zeile (die Warnung entfällt dann, sichtbar); das Buch blockiert nie einen Lauf.

## Vierte Ausnahme: der Bau-Bericht

`scripts/build.py` (`_schreibe_bau_bericht`, `build.py:1546-1585`) hängt je Bau-Lauf mit `--welle-id` und `--set-id` eine JSON-Zeile (Zeitpunkt, Welle, Set, CLI, Modell, Exit, Quittung, gemeldete Repo-Pfade, Erfolg) und, vom Graphen nach dem Lauf in dieselbe Zeile nachgetragen, das Feld `umfang` (Messung des Bau-Umfangs, nur Beobachtung) an `_runtime/bau_berichte/<welle_id>.jsonl` im Arbeitsbaum an. Sie ist **kein Schatten-Ledger der Welle:** sie trägt **keine** Welle-Wahrheit (Stand und Übergabe stehen am Issue) und wird **nie** gelesen, um einen Lauf fortzusetzen; gelesen wird sie nur von zwei Berichten: die Bilanz (`scripts/bilanz_belege.py:155-180`, `bau_berichte`) nimmt aus den erfolgreichen, quittierten Zeilen der Welle die Paare aus Modell und CLI sowie die gemeldeten Repo-Pfade; der Verlustbericht (`scripts/langfuse_verlust_bericht.py:396-419`, `bau_berichte_lesen`) liest alle Zeilen im Zeitfenster ohne Erfolgsfilter (Zeit, Welle, Set, CLI, Modell und `datei`, `langfuse_verlust_bericht.py:417-418`). Sie trägt Historie (je Welle eine Datei, angehängt) und liegt im Wegwerf-Ort `_runtime/`; ein Schreibfehler ändert den Bau-Exit nie (Warnung auf stderr, `build.py:1583-1585`).

Reine Sperr-Dateien zählen nicht als Zustandsdateien: `ks_main_txn.lock` und `ks_zweig_<Hash>.lock` im gemeinsamen git-dir (`scripts/welle_merge.py:85,192-205`) tragen nur die Sperre am Betriebssystem-Griff, keinen Stand.

Abweichung vom Regelfall des Teils „Prüf-Runden-Buch“ (Ort und Beleg-Stellung) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); das Löschen des Buchs (Festlegung 4) bleibt wörtlich beim Halt (2).

**Herkunft (ungeprüfte Praxis, 2026-11-28):** (Datum: frühester Git-Beleg `2fdf19ad9e` des alten Wortlauts.) Alter Wortlaut (W6-E3b 2026-11-30): „**Zweiter Lösch-Punkt: `orca_ticket.py ende`** (der frühere `ticket_sitzung weg` ist seit E7.11d archiviert) — die Datei liegt im Ticket-Ordner und geht mit ihm.“ (Pause-Datei, Festlegung 2) · „`orca_ticket.py ende` löscht es nicht, weil es im gemeinsamen git-dir liegt (der frühere `ticket_sitzung weg` ist seit E7.11d archiviert).“ (Prüf-Runden-Buch, Festlegung 4) · „(benanntes Restrisiko, geparkt als P-5)“ (Festlegung 3; das Park-Artefakt mit Trigger und Review steht im Wellen-Plan, Zeile P-5).
Zeilenverweise `gegencheck.py:2388` und `gegencheck.py:2447` (Ausnahme (c), Zeilen verschoben) auf `:2436` und `:2495` umgebogen (W7-E1 2026-12-01).
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger verschoben (`sed -n 2436p scripts/gegencheck.py` = Kommentarzeile; `grep -n "mkstemp" scripts/gegencheck.py` = `:2492` für die Puls-Datei); alter Wortlaut: „Sie ist **kein Schatten-Ledger**: sie gehört genau EINEM laufenden Prozess, wird pro Lauf frisch angelegt (`tempfile.mkstemp`, z. B. `build.py:399`, `gegencheck.py:2436`), trägt **keine** Historie und wird **nie** gelesen, um einen Lauf fortzusetzen — nur um ihm zuzusehen.“
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger verschoben (`sed -n 2495p scripts/gegencheck.py` = `argv += ["--puls-datei", …]`; `finally: adapter_puls.loesche_puls(puls_datei)` steht an `scripts/gegencheck.py:2550-2551`); alter Wortlaut: „Gelöscht vom Aufrufer im `finally` (`adapter_puls.loesche_puls`, `build.py:454`, `gegencheck.py:2495`).“
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger verschoben (`grep -n "def _schreibe_bau_bericht" scripts/build.py` = :1546, Funktionsende :1585); alter Wortlaut: „`scripts/build.py` (`_schreibe_bau_bericht`, `build.py:1540-1580`) hängt je Bau-Lauf mit `--welle-id` und `--set-id` eine JSON-Zeile (Zeitpunkt, Welle, Set, CLI, Modell, Exit, Quittung, gemeldete Repo-Pfade, Erfolg) an `_runtime/bau_berichte/<welle_id>.jsonl` im Arbeitsbaum an.“
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger verschoben (die Warnung „Bau-Bericht nicht geschrieben“ steht an `scripts/build.py:1583-1585`, `sed -n 1583,1585p`); alter Wortlaut: „Sie trägt Historie (je Welle eine Datei, angehängt) und liegt im Wegwerf-Ort `_runtime/`; ein Schreibfehler ändert den Bau-Exit nie (Warnung auf stderr, `build.py:1577-1579`).“
