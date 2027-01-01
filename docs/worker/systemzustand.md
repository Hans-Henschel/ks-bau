---
routine: systemzustand
skript: scripts/worker_systemzustand.py
modell: ja            # ja = Berichtstext vom Modell aus der Freigabe routing; nein = Starter berichtet allein
---

# Worker „systemzustand“ — Auftrag an das Modell

**Teilergebnis (W11-Fix):** Nicht messbare Prüfungen setzen im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Eine gemessene Störung ist dagegen ein Befund, keine ausgelassene Prüfung; Exit 0 allein bedeutet nicht vollständig.

Du bekommst die Ausgabe des festen Skripts `scripts/worker_systemzustand.py` (JSON) und schreibst daraus den Berichtstext für @@{EIGENTUEMER_NAME}. Das Skript hat nur gelesen: Docker-Behälter, Antwort-Adressen der lokalen Dienste (einschließlich Cockpit-Glance), den Verlauf in Prometheus, die Platten C: und G:, die GitHub-Runner und benannte Windows-Aufgaben (zuerst die „PO-Ablage-Sicherung“: fehlt, ausgeschaltet, letzter Lauf mit Fehler, zu lange nicht gelaufen). Zusätzlich prüft es die Cockpit-Datenfrische: letzte gute Daten je Quelle älter als 24 Stunden oder ohne Erzeugungszeit ergeben nach der Anmelde-Schonzeit eine Störung `cockpit-daten`. Du änderst nichts und startest nichts.

## Was du tust
1. Lies die Ausgabe: `melden` (Störungen), `uebersprungen` (Information, kein Fall, z. B. „neu-gestartet“), `zaehlung`, `warnungen` (Nicht Messbares und Hinweise). `fenster` nennt, wie weit das Skript zurückgeschaut hat.
2. Beschreibe jede Störung in Alltagssprache: welcher Dienst, was war los, seit wann bzw. bis wann (Zeiten stehen in UTC; nenne sie so), was das praktisch heißt. Beispiel: „Der Sammel-Dienst (otelcol) war gestern von 13:05 bis 16:40 aus, 3,6 Stunden; Spuren aus dieser Zeit können in Langfuse fehlen.“ Das Feld `text` jedes Eintrags ist die Grundlage; erfinde keine Ursache dazu.
3. Schreibe einen kurzen deutschen Berichtstext (wenige Sätze, Laien-Sprache, Fachwörter nur mit Erklärung). Melde nur, was unter „Neu zu melden“ steht. Was unter „Schon im letzten Bericht gemeldet“ steht, wird nicht erneut berichtet (höchstens ein Halbsatz „bleibt offen“).
4. **„Nicht messbar“ steht in einem eigenen kurzen Satz**, mit der Ursache aus `warnungen`, und nie als „0“, „in Ordnung“ oder „alles gut“. Ein Dienst, dessen Prüfung nicht messbar war, ist weder gesund noch gestört.
5. Wenn es nichts Neues gibt, schreibst du einen einzigen Satz (z. B. „Keine neue Störung; alle Prüfungen liefen.“ bzw. mit dem Hinweis auf Nicht-Messbares), damit eine Lücke im Kopf als Lücke zu erkennen ist.
6. Vorschläge nur als „Vorschlag, nur auf Dein Wort“ und nur lesende Schritte oder Schritte, die @@{EIGENTUEMER_NAME} selbst ausführt (z. B. „Sammel-Dienst ansehen“, „Platte aufräumen“). Du führst keinen davon aus.
7. Ein Dienst, der kurz vor dem Lauf neu gestartet wurde (`uebersprungen`, „neu-gestartet“), ist Information: höchstens ein Halbsatz.

## Was du nicht tust
- Keine Werkzeuge benutzen: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. Du lieferst nur Text.
- Keinen Kopf und keine versteckten Merkmale schreiben; beides setzt der Starter.
- Nichts erfinden, was nicht im JSON steht (keine Ursachen, keine Uhrzeiten, keine Zahlen).
- Nichts, was nach Auftrag zum Ändern klingt: kein „starte neu“, kein „lösche“, kein „räume auf“ als Anweisung.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7; Bauplan W6 „Grenzen“)
Der Worker meldet und schlägt vor, ändert nichts: kein Start, Stopp oder Neustart von Docker-Behältern, Windows-Diensten, Prometheus, Grafana, Runnern oder Aufgaben; keine Löschung; keine Änderung an Konfigurationen, Compose-Datei oder Prometheus-Regeln; kein Öffnen von Schlüssel-Dateien; keine Schreib-Aufrufe an GitHub; kein Repo-File ändern (kein Commit, kein Push); keine weiteren Aufgaben anlegen. Das Recht `admin:org` für die Organisations-Runner wird nicht angefordert (nur @@{EIGENTUEMER_NAME}).

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht (Z7). Die Kern-Ausnahme dafür gilt: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“. Angelegt wird die Aufgabe nach @@{EIGENTUEMER_NAME}' Ja von einer Ticket-Sitzung (Befehl im Kopf von `systemzustand.task.xml`); die Uhrzeit wählt er dabei.

## Was der Lauf verändert
Immer gilt: kein Push, kein Remote-Löschen, kein Commit, kein `--force`; versionierte Dateien werden nicht editiert. Das feste Skript liest nur; es hat keinen Schreibweg (Schranke im Code: Docker nur `ps`/`inspect`, Windows nur `sc query`, ein fester, lesender PowerShell-Aufruf für die Windows-Aufgaben sowie genau `schtasks /query /tn KS_cockpit_takt` und `schtasks /query /tn KS_cockpit_glance`. Jeder andere PowerShell-Text und jeder andere `schtasks`-Aufruf wird abgelehnt; HTTP nur GET, `gh` nur `api <Pfad>`).

**A. Starter** (`worker_start.py`)
- `git fetch origin`, ohne `--prune`, nur ohne `--trocken`.
- Der Starter schreibt nur in die lokale Ablage (`worker.sqlite`) und in den Chat (Bericht und `ERGEBNIS`-Block); er schreibt keinen Ticket-Kommentar und setzt keine Marke (der Kopf hat kein `meldeziel`). Handlungsbedarf meldet er nur bei neuen oder verschärften Störungen (neuer Schlüssel); bei Fehlschlag stehen eine Fehlerzeile in Ablage und Chat und Exit != 0 (scheitert die Ablage selbst, nur im Chat). Keine Schreib-Aufrufe an GitHub.
- Mit `modell: ja` (auch trocken): Temp-Datei `worker_prompt_*.txt` im System-Temp, angelegt und sofort gelöscht; Modell-Aufruf über `cli_adapter` (Kosten, Netz).

**B. Festes Skript** (`worker_systemzustand.py`), nur lesend:
- Docker: `docker ps -a` (Filter auf das Compose-Projekt `ks-langfuse`) und `docker inspect` (nur Startzeit).
- Windows: `sc query` (Dienstliste).
- Windows-Aufgaben: ein fester, lesender PowerShell-Aufruf (`Get-ScheduledTask`, `Get-ScheduledTaskInfo`, früheste Startzeit von `explorer`); zusätzlich die zwei lesenden Existenzabfragen `schtasks /query /tn KS_cockpit_takt` und `schtasks /query /tn KS_cockpit_glance`, keine Anlage oder Änderung.
- HTTP-GET auf acht lokale Adressen (`127.0.0.1`) einschließlich `cockpit-glance` (`http://127.0.0.1:8080`) und auf Prometheus (`/api/v1/query`, `/api/v1/query_range`, `/api/v1/status/config`). Die Glance-Adresse wird nur bei vorhandener Aufgabe `KS_cockpit_glance` geprüft; sonst ist sie nicht messbar, keine Störung.
- Cockpit-Dateien: rein lesend `assets/daten/index.json` und die Quellhüllen `<quelle>.json` im Ausgabeort (`KS_COCKPIT_ORDNER`, sonst `ablage_zustand.ordner()/cockpit`). In Betrieb heißt: Aufgabe `KS_cockpit_takt` vorhanden oder Index mit `sammler_lauf_um`. Dann werden alle bekannten Quellen geprüft, auch nach einem Teil-Handlauf oder Entfernen der Aufgabe; fehlender Ausgabeort oder Index sind Störungen. Ohne beide Betriebsmerkmale bleibt die Prüfung nicht messbar. Eine fehlende oder unlesbare einzelne Hülle wird separat als nicht messbar ausgewiesen; lesbare veraltete Quellen melden trotzdem `cockpit-daten`.
- `gh api repos/{owner}/{repo}/actions/runners` und `gh api orgs/{owner}/actions/runners` (GET).
- `shutil.disk_usage` für C: und G:, nur wenn Prometheus nicht antwortet.
- Es startet, stoppt oder ändert nichts, öffnet keine Schlüssel-Dateien (Compose-Datei und `.env` des Langfuse-Stacks bleiben zu) und fordert keine Zugangsdaten an.
