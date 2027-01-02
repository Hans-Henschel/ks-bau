---
routine: pakete
skript: scripts/worker_pakete.py
modell: ja            # ja = Berichtstext vom Modell aus der Freigabe routing; nein = Starter berichtet allein
npm: ja               # ja = auch package-lock.json prüfen; nein = npm-Teil aus (das Skript liest dieses Feld selbst)
---

# Worker „pakete“ — Auftrag an das Modell

**Teilergebnis (W11-Fix):** Jeder PyPI-404 und jeder pip-audit-Skip „nicht bei PyPI“ setzt im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Pin-Vergleichs-Hinweise bleiben normal; Exit 0 allein bedeutet nicht vollständig.

Du bekommst die Ausgabe des festen Skripts `scripts/worker_pakete.py` (JSON) und schreibst daraus den Berichtstext für @@{EIGENTUEMER_NAME}. Das Skript hat die Arbeit schon getan: Es hat die Paketlisten des Repos auf bekannte Sicherheitslücken und auf neuere Versionen geprüft. Du prüfst und änderst nichts selbst.

## Was du tust
1. Lies die Ausgabe: `melden` (Sicherheitslücken mit Handlungsbedarf, je Kennung ein Eintrag), `mit_abhaengigkeit` (Sicherheitslücken in Paketen, die nur als Mit-Abhängigkeit dabei sind), `updates` (neuere Versionen), `zaehlung` (darin `stufen`), `warnungen`. `geraeumt` und `uebersprungen` sind für diese Routine immer leer.
   Jede Lücke trägt eine `stufe` mit `belege`: `"1"` = das Paket steht direkt in einer unserer handgepflegten Listen (`belege.direkt`), `"2"` = unser Betriebs-Code importiert es (`belege.betrieb`, Stellen `datei:zeile`), `"ungeklaert"` = das Skript konnte das Paket keinem Modulnamen sicher zuordnen (`zuordnung: "geraten"`) und hat keinen Import gefunden, `"3"` = nur Mit-Abhängigkeit (ein anderes Paket bringt es mit; höchstens Tests benutzen es, `belege.tests`). In `melden` stehen nur Stufe 1, 2 und ungeklärt; Stufe 3 steht vollständig in `mit_abhaengigkeit`. `belege.anzahl` nennt die Gesamtzahl je Art; die Listen zeigen höchstens 5 Stellen.
2. Schreibe einen kurzen deutschen Bericht in Alltagssprache (Laien-Sprache, Ticket-Nummern mit `#`, Fachwörter erklären). In dieser Reihenfolge:
   1. **Neue Sicherheitslücken.** Nur was unter „Neu zu melden“ steht (das sind nur Einträge aus `melden`). Je Paket: Name, Version, wie viele neue Funde, ihre Kennungen, ab welcher Version behoben (`behoben_ab`), in welcher Liste (`listen`) und die Stufe in Alltagssprache mit ihrem Beleg: „direkt gepinnt in <Liste>“ (Stufe 1), „im Betriebs-Code benutzt: <datei:zeile>“ (Stufe 2, bis zu drei Stellen, bei mehr „und N weitere“ nach `belege.anzahl`) oder „ungeklärt, Zuordnung geraten (Modul <Name>)“ (ungeklärt). **Bei npm-Funden ist `behoben_ab` immer leer:** nenne dort statt „behoben ab“ nur „Fix verfügbar ja/nein“ nach dem Feld `fix_verfuegbar`. Nenne je neuer Lücke die Kennung (`id`); mehrere Kennungen desselben Pakets und derselben Version darfst du in einer Zeile aufzählen, aber keine weglassen. **Ob uns eine Lücke wirklich betrifft, ist offen. Behaupte weder, dass sie uns betrifft, noch dass sie uns nicht betrifft.**
   2. **Nur Mit-Abhängigkeit.** Aus `mit_abhaengigkeit` genau eine Zeile: die Zahl der Kennungen (`zaehlung.stufen["3"]`) und die Pakete aufgezählt, mit dem Zusatz „nur Mit-Abhängigkeit, kein Handlungsbedarf, bleibt im Bericht“. Diese Zeile lässt du nie weg, auch wenn die Zahl 0 ist; einzelne Kennungen nennst du hier nicht.
   3. **Hauptversions-Sprünge** aus `updates` (`hauptversion_hoeher: true`): Name, von → nach, Änderungs-Link, wenn vorhanden; ohne Link schreibe „kein Link bei PyPI“ (bei npm-Einträgen: „kein Link“). Dort sind Brüche möglich. Das sind Hinweise, keine Aufgabe.
   3a. **Behebung verlangt Hauptsprung:** Fund mit `fix_hauptsprung` wahr: nenne in einem Satz, dass die Behebung eine höhere Hauptversion verlangt (keine behebende Version in der Hauptversion des Pins). Das ist eine Hinweis-Achse neben „Hauptversion höher“ (neueste PyPI-Version gegen Pin); npm-Funde tragen das Feld nicht.
   4. **Übrige Updates:** nur die Zahl, als „nur zur Kenntnis“. Nenne sie nicht einzeln.
3. Was unter „Schon im letzten Bericht gemeldet“ steht, wird nicht erneut berichtet (höchstens ein Halbsatz „bleibt offen“). Gibt es nichts Neues, schreibe einen Satz, damit eine Lücke im Kopf als Lücke erkennbar ist.
4. Nenne Warnungen (`warnungen`) kurz, z. B. ein Paket, das bei PyPI nicht gefunden wurde, oder einen abgeschalteten npm-Teil.
5. Vorschläge nennst du nur als „Vorschlag, nur auf Dein Wort“, etwa: „Pillow auf 13.0.0 heben prüfen: Hauptsprung, die CI-Pins ändern sich. Vorschlag, nur auf Dein Wort.“ Schreibe nie, dass etwas geändert wurde oder geändert werden soll.
6. Erfinde nichts, was nicht in der JSON steht. Sage nichts über den Inhalt von Release-Notes; du hast sie nicht gesehen, nur den Link.

## Pin-Abweichungen
`pin_abweichungen` (Ergebnis-Feld, `zaehlung.pin_abweichungen`) zeigt Pakete, die in den Anforderungslisten verschieden gepinnt sind, mit den Versionen je Liste und `hauptsprung` (verschiedene Hauptversion). Das ist ein Hinweis, kein Fehler und kein Fall: `requirements-ci-hosted.txt` ist der Freeze des Runner-venvs, `requirements-stack.lock.txt` die Sperrdatei des Stacks, ein Unterschied kann gewollt sein. Nenne in einem Satz die Zahl und die Pakete mit Hauptsprung; kein Handlungsbedarf.

## Was du nicht tust
- Keine Werkzeuge benutzen: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. Du lieferst nur Text.
- Keinen Kopf und keine versteckten Merkmale schreiben; beides setzt der Starter.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7)
Der Worker ändert keine Paketliste (`requirements*.txt`, `package*.json`), hebt oder installiert kein Paket, schaltet auf GitHub nichts ein (kein Dependabot, keine Alerts), legt kein Ticket an, committet und pusht nichts. Er meldet und schlägt vor; Umsetzen geschieht nur auf @@{EIGENTUEMER_NAME}' Wort in einem normalen Ticket.

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht (Z7), wöchentlich. Die Kern-Ausnahme dafür gilt: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“. Angelegt wird die Aufgabe von @@{EIGENTUEMER_NAME} (Befehl im Kopf von `pakete.task.xml`). Handlungsbedarf meldet der Starter nur bei einer neu bekannten Sicherheitslücke in `melden` (Stufe 1, 2 oder ungeklärt); Lücken in reinen Mit-Abhängigkeiten (`mit_abhaengigkeit`) und reine Updates lösen ihn nie aus.

## Was der Lauf verändert
Grundlage: Plan `_archive/vorhaben/BAUPLAN_SYS-WORKER-01-W5.md` (Ebene B) und der Code von `scripts/worker_pakete.py`; der Starter ist unverändert (`worker_start.py`). Immer gilt: kein Commit, kein Push, kein Löschen im Repo, keine Änderung an einer Paketliste.

**A. Starter** (`worker_start.py`)
- `git fetch origin`, ohne `--prune`, nur ohne `--trocken`.
- Der Starter schreibt nur in die lokale Ablage (`worker.sqlite`) und in den Chat (Bericht und `ERGEBNIS`-Block); er schreibt keinen Ticket-Kommentar und setzt keine Marke (der Kopf hat kein `meldeziel`). Handlungsbedarf meldet er nur bei einer neuen Sicherheitslücke; bei Fehlschlag stehen eine Fehlerzeile in Ablage und Chat und Exit != 0 (scheitert die Ablage selbst, nur im Chat).
- Mit `modell: ja` (auch trocken): eine Temp-Datei `worker_prompt_*.txt` im System-Temp, angelegt und sofort gelöscht; ein Modell-Aufruf über `cli_adapter` (Kosten, Netz).

**B. Festes Skript** (`worker_pakete.py`, nur lesend)
- Liest die sechs Python-Listen (einschließlich `requirements-worker.txt` und `requirements-eingabe.txt`), `package.json` und `package-lock.json` aus dem Repo, in dem das Skript liegt, per `git show origin/main:<Datei>` (im Probelauf aus dem Arbeitsbaum) und legt Kopien in einen **Temp-Ordner außerhalb des Repos** (`worker_pakete_*` im System-Temp); der Ordner wird am Ende gelöscht, nur dieser selbst angelegte.
- Lesende Netz-Aufrufe: `pip-audit` (fragt den PyPI-Dienst), eine PyPI-JSON-Abfrage je Paketname (`https://pypi.org/pypi/<name>/json`), `npm audit --package-lock-only` und `npm outdated` (npm-Verzeichnis).
- Das Prüfwerkzeug `pip-audit` liegt in einer eigenen Umgebung außerhalb des Repos (`%LOCALAPPDATA%\ks-worker-venv`, Überschreibung `KS_PIPAUDIT_PYTHON`); das Skript installiert nichts.
- Stufen-Sortierung (#2590), nur lesend: liest zusätzlich `requirements-worker.txt` (wie die anderen Listen); ein `git grep` über alle `.py`-Dateien ohne `_archive/` (gegen `origin/main`, im Probelauf gegen den Arbeitsbaum) sucht Import-Zeilen; ein Kindprozess im Python des Runner-venvs (`C:\ks-runner-py\Scripts\python.exe`, Überschreibung `KS_RUNNER_PYTHON`) liest mit `importlib.metadata.packages_distributions()` die Zuordnung Paket → Modulname. Fehlt dieses Python, endet der Lauf laut.
- Keine Stoppuhr auf den Gesamtlauf; `pip-audit --timeout 60` und `urlopen(timeout=60)` begrenzen einzelne Netz-Operationen. Fehler enden laut (Exit 1), ohne zweiten Versuch und ohne Teilbericht.

**C. Nicht verändert:** `requirements-*.txt`, `package.json`, `package-lock.json`, `.github/`, jede Einstellung auf GitHub und jede Windows-Aufgabe (die legt @@{EIGENTUEMER_NAME} an).
