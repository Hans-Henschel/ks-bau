---
name: Schwere Tests und Quarantäne — messen statt verbieten
description: "[P2] Wer einen Test baut, nennt die Gesamtzeit; schwere Tests tragen eine Begründungs-Marke; keine Pflicht-Listen, kein Laufzeit-Tor, kein Coverage-Zielwert."
type: regel
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---
# Schwere Tests und Quarantäne

Wer einen Test baut, nennt die Gesamtzeit; schwere Tests tragen eine Begründungs-Marke (Abschnitt (d)), und was bewusst nicht gilt, steht in (e). Ergänzt die harten Regeln und Vorgaben zum Test-Bau (`scripts/regeln_index.py lookup --situation "Skript"`).

## (d) Messen statt Verbieten

* Wer einen Test baut, schaut einmal `pytest <datei> --durations=10` an und nennt im Bau-Bericht die Gesamtzeit — kein Grenzwert, nur Sichtbarkeit.
* **Schwere Tests sind begründet.** Schwer ist ein Test, der im Median zweier aufeinanderfolgender Messfenster (je fünf grüne Vollläufe) über 10 s liegt (Grenze 10 s und Fenster von fünf grünen Vollläufen: `scripts/schwer_messung.py:58-64`), oder eine neue oder geänderte Testdatei, die Kindprozesse startet. Er trägt `pytest.mark.schwer(warum_nicht_leichter="…", zustaendig="…")`; bei Kindprozessen genügt die Marke je Datei. Gemessen wird außerhalb der Merge-Schlange aus den JUnit-Daten. Die Prüfung liest nur, ob die Marke da ist, und wird im direkten Aufruf nur für die Arbeit rot, die diese Datei ändert; in `ks-bau` meldet `vortest-schwer` am Antrag nur, ohne anzuhalten. Kein Test wird wegen seiner Dauer rot. Bestandsdateien werden erst markiert, wenn sie angefasst werden. Beispiel-Dateien bekommen die Marke mit ihrer nächsten Neu-Abnahme.

## (e) Was wir bewusst NICHT tun

| Nicht | Grund |
|---|---|
| **Keine Pflicht-Liste zum Eintragen neuer Tests** (keine Positiv-Liste, keine Test-Kategorien, kein Freigabe-Register) — erlaubt sind nur die Ausnahmen: die Quarantäne-Liste `scripts/testgate_ausnahmen.txt` | Listen werden vergessen und verursachen bei jeder Regel-Verschärfung Stopps. Jede Testdatei unter `tests/` läuft automatisch, eingetragen wird nur, was nicht laufen soll. Ganze Dateien nur, wenn sie vorher nicht liefen (in der Regel: eine neue Datei, die gleich rot ist). Ein Wackel-Test (rot, beim Neustart grün) steht als Test-Zeile mit Zuständigem und Frist 7 Tage (`scripts/testgate_klassen.py:454`): er läuft mit und blockiert nicht, nach Ablauf zählt er wieder blockierend; einmal verlängern kann das Set selbst, sichtbar im Plan. Ein dauerhaft roter Test aus einer Datei, die im Tor läuft und auch auf `main` rot ist, kommt nie hinein; ein Test, der auf `main` grün war und nur im Prüfzweig der Merge-Warteschlange rot ist, ist kein dauerhaft roter Test (Eintragen per Befehl: Abschnitt unter dieser Tabelle). Der eingetragene Zuständige repariert die Ursache in der Frist; wer vorher drauf stößt und davon blockiert ist, repariert nach `regel_pannenhilfe` (die Ursache, nicht den Test; ein selbst falscher Test: dort Punkt 5). Die Marke `schwer` steht im Test und ist keine Liste. |
| **Kein Laufzeit-Tor** (Test darf höchstens N s) | Eine vorgeschriebene Zahl wird ausgetrickst und taugt nur als Diagnose (Fowler, „TestCoverage“); unter xdist sind Zeiten lastverfälscht. Die Grenze aus (d) löst nur die Begründungspflicht aus; rot macht die fehlende Begründung, nie die Dauer. |
| **Keine Pflicht, jeden Test nach Größe (small/medium/large) einzustufen** | Google nennt 80/15/5 selbst „very rough guideline“; eine Einstufungspflicht wäre eine weitere Liste ohne belegten Schaden. Die Größen dienen nur als Denkhilfe (V1). Die Marke `schwer` tragen nur die schweren Tests. |
| **Kein pauschales Wiederholen roter Tests** (`pytest-rerunfailures` global) | Verdeckt Wackler, statt sie zu beheben; Wiederholen tauscht Rechenzeit gegen Entwicklerzeit (Google SWE-Book ch11). Erlaubt nur gezielt an Systemgrenzen, mit Begründung. |
| **Kein Coverage-Zielwert** | Fowler „TestCoverage“: vorgeschriebene Zahl wird ausgetrickst. |
| **Keine Umbau-Pflicht für Bestandstests** | Aufwand ohne belegten Schaden; angefasste Tests werden ausgerichtet. |

### Eintragen per Befehl

* **Wer trägt ein:** Die Sitzung, deren Pull-Request die Merge-Warteschlange wegen eines roten Tests hinausgeworfen hat, den die Sitzung nicht geändert hat. Sie trägt ihn selbst ein, ohne Rückfrage und ohne ein Wort von Hans.
* **Befehl:** `python scripts/quarantaene_eintrag.py eintragen --kennung <pfad::test> --grund "<Text>" --lauf <Nr> --lauf <Nr>`. Der Befehl prüft selbst, dass die Änderung des Zweigs den Test nicht berührt (Testdatei, Namens-Zuordnung, Import-Hülle, Gemeinsam-Dateien, fail-closed bei Prozess-Aufruf oder Datei-Zugriff) und dass der Test auf dem aktuellen `main` grün ist (bestanden, nicht übersprungen, nicht erwartet rot). Er verweigert sonst mit Grund (Exit 2); dann gilt der Handweg der Pannenhilfe.
* **Zeile:** Zuständig fest „Ticket-Sitzung #4565“, Frist 7 Tage, die Lauf-Nummern im Grund. Danach die Zeile in den eigenen Zweig committen und neu landen. Die Sitzung meldet es an #4565 (Test, Frist, PR-Nummer, Lauf-Nummern).
* **Kein automatisches Verlängern:** Eine abgelaufene Zeile desselben Tests bleibt stehen, der Befehl verweigert (Exit 2). Verlängern bleibt bei der Sitzung (einmal, sichtbar am Ticket); danach entscheidet Hans.

**Herkunft (ungeprüfte Praxis, 2026-10-16):** Messbeleg zur Zeile „Kein Laufzeit-Tor“ (JUnit 2026-10-16): eine Datei allein 0,3 s, im Tor 8 s.
Beleg-Zeiger ergänzt (W7-E2 2026-12-01, Ausnahme (e)): Quellen der Werte 10 s, fünf Läufe und 7 Tage.
