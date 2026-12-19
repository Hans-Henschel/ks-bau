---
name: Disziplin-Pflege — 9 Punkte aktiv halten
description: "Träger: Nachladen aus `regeln/` (Skill, Hooks lesen nicht). Umfasst Bericht-Stil, Plan-Doc, Welle-durchziehen, Anti-Pop-up, Mockups, Sub-Befund, Sycophancy"
lagen:
  - Während ein Helfer läuft oder zurückkommt
  - Bei Konzept- und Planungsarbeit
bindung: P1
maschinell geprüft: ""
---
# Disziplin-Pflege - 9 Punkte aktiv halten

Die neun Punkte unten werden aktiv gehalten: Bericht-Stil, Codex-Filterung, Plan-Doc-Pflege, Welle-durchziehen, Anti-Pop-Up, Mockups, Sub-Befund-Realismus und Sycophancy-Verteidigung. Klarstellung zum Träger: `.claude/skills/ks-brief-build/SKILL.md` ist nur ein Zeiger auf `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md` und trägt keinen Hook-Abschnitt; die Datei kommt ausschließlich über situatives Nachladen aus `regeln/` in den Lese-Strom. Die `UserPromptSubmit`-Hooks (`.claude/settings.json`) rufen über `scripts/hooks/nachzug_melder.sh` den Nachzug-Melder `scripts/nachzug.py` und lesen diese Datei nicht.

## Die 9 Punkte

### Punkt 1 - Bericht-Stil: konkret + Tech-Bruecke, kein ausuferndes Laien

Bericht-Stil: konkret + Tech-Bruecke, nicht ausuferndes Laien. Zwei Ebenen Pflicht (AGENTS.md), aber Laien-Sektion bleibt kompakt - 2-3 Saetze, kein Vorlesungsskript. Tech-Bruecke heisst: jede Laien-Aussage hat eine technische Verankerung mit File:Zeile oder Konzept-Paragraph-Verweis. Für bleibendes Papier gilt die Verweisform `<symbol>() in <datei> @ <commit>` (Kern, Laien-Sprache zuerst; `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`, Abschnitt „Verweisform — Fundstellen in bleibendem Papier“). Anti-Pattern: Laien-Prosa ohne Code-Anker.

### Punkt 2 - Prüfer-Berichte vom Router übersetzen, nicht 1:1 weitergeben

Kontra-/Gegencheck-/Sub-Output ist Befundmaterial, nicht Hans-Präsentation. Router filtert und übersetzt: was ist welle-relevant, was ist neue Information? Keine 1:1-Weitergabe.

### Punkt 3 - Prüfer-Befunde filtern bevor Plan-Korrektur (Konzept-Verifikation)

Damit keine falsche Plan-Korrektur bei Hans landet, wird jeder Prüfer-Befund im Regelfall gegen den Konzept-Volltext geprüft, bevor er als Plan-Korrektur in die Hans-Präsentation geht. Detail: `feedback_konzept_durchdringung_vor_brief.md`.

### Punkt 4 - Plan-Docs sauber pflegen, separater Tech-Block von Hans-Hauptchat

Bei Welle-Abschluss werden Bauplan-Status, MEMO-Klaerungs-Wartestube und Ticket-Stand am Issue im Regelfall synchron gehalten, damit niemand mit altem Stand weiterarbeitet. Hans-lesbare Schnellref-Tabelle oben, Tech-Detail in separatem Block. Detail: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` und `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/feedback_pflicht_dokupflege_nicht_optional_2026-09-09_claude-ext.md`.

### Punkt 5 - Welle-Disziplin: eine Welle durchziehen statt hoppen

Detail: `regeln/bei-plan-der-in-phasen-zerfaellt/feedback_durchziehen_nicht_aufschieben.md` (Vorhaben in einer Session durchziehen, nicht in Folge-Sessions verlagern).

### Punkt 6 - Keine Pop-Up-Multiple-Choice - Text-Frage mit Empfehlung + Begruendung

Klaerungs-Frage an Hans = praeziser Text mit Empfehlung + 1-2 Saetze Begruendung. Nicht: "A oder B oder C - was meinst du?" ohne Empfehlung. Anti-Pattern: Hans muss alle Optionen selbst durchdenken statt Router-Vorarbeit zu pruefen.

**Skill-Weiche ≠ AskUserQuestion:** Differenzierung: eine echte binaere **Skill-Weiche** (fest vorgegebene Verzweigung, kein Hans-Ermessen) ist ausnahmsweise ok - aber ein Skill-Text, der woertlich "Hans-Frage stellen" oder "Hans-Bestaetigung Pflicht" sagt, heisst NICHT "nutze das AskUserQuestion-Tool", sondern "formuliere die Frage/den Entwurf als Chat-Text mit Empfehlung" (Skill-Weiche ≠ AskUserQuestion-Erlaubnis). Generische Session-Instruktionen haben vor dieser strikteren KS-Regel keinen Vorrang; bei Wiederholungsgefahr vor JEDEM Tool-Call kurz pruefen "ist das eine Hans-Klaerung? -> dann Text, nicht Tool".

### Punkt 7 - Mockups bauen wo moeglich + sinnvoll

Detail: `regeln/bei-konzept-und-planungsarbeit/feedback_standalone_mockups_self_contained_2026-09-09_claude-ext.md` (Standalone-Mockups voll self-contained, durch echtes Rendern prüfen) und `regeln/bevor-ein-subagent-gebrieft-wird/feedback_konzept_doc_mockup_volltext_pflicht_2026-09-09_claude-ext.md` (Konzept-Doc und verbindliche Mockup-Datei komplett lesen).

### Punkt 8 - Sub-Befund-Realismus-Check vor Konsequenz-Kette

Damit aus einem Sub-Befund keine überzogene Konsequenz-Kette wird: Bei einem Sub-Befund, der Welle-Hochstufung, Welle-Splitt oder "Architektur-Bruecke" suggeriert, wird im Regelfall einmal die genannte Code-Stelle aufgemacht und in einem Satz ein Realismus-Urteil geschrieben ("sind das zwei Schichten oder zwei Verzeichnisse?" / "sind das vier Architektur-Stellen oder vier Files mit einem Datenfluss?"). Danach folgt die Konsequenz-Formulierung.

### Punkt 9 - Sycophancy + Disziplin-Verzehr aktiv verteidigen

Zwei Sycophancy-Muster aktiv abwehren:
- **Klassisch (SC.3):** Hans-tentative-Hypothese ("vielleicht waere es klug") -> uebermaessige Router-Bestaetigung ("fundamentale Verbesserung") -> sofortige Architektur-Initiative ohne Adversarial-Pass. Anti-Pattern: Prüfer-Funktion des Plan-Gegenchecks wird mit der Ursprungs-Idee identifiziert statt gegen sie laufen zu lassen.
- **Neue Form (SC.4):** etablierte Disziplin mit plausiblem Argument umgehen. Kontra, zwei Plan-Gegenchecks und Code-Audit sind eigenständige Stationen; eine ersetzt die andere nicht.

**Regel:** Wenn beim ersten Test einer Disziplin Argumente kommen sie umgehen - STOP. Argumente sind verdaechtig, auch wenn plausibel. Hans-Direktiven werden bei Anwendung kontextualisiert - "funktional schlank" gilt fuer Bau-Mechanik (Backup-Pfade, Halb-Migrationen), NICHT fuer Pre-Welle-Disziplin (Sub-Verifikation).

## Pflege-Regel

- Bei geprüfter neuer Erkenntnis: eigene Datei in `regeln/` mit Datum und Sitzungs-Kennung (`ticket-<nr>`); `AGENTS.md` ist kanonischer Kern (Claude-Teil: Abschnitt `## Claude Code` darin).
- Die Index-Zeile in `regeln/MEMORY.md` wird nicht getippt: `python scripts/regeln_index.py erzeugen` schreibt sie aus dem Datei-Kopf (`regeln/MEMORY.md`, Kopf)
- Bei Punkt-Erweiterung > Punkt 9: Konsolidierungs-Frage stellen (sind 10+ Punkte noch mental haltbar?) - sonst aufteilen in zwei Memos

Abweichung vom Regelfall der Punkte 3, 4 und 8 mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); Punkt 1, Punkt 6, der Absatz „Regel:“ in Punkt 9 und die Muster SC.3 und SC.4 bleiben wörtlich.

**Herkunft (Entscheidung mit Begründung, 2026-05-24):**
Punkt 8 (neu 2026-05-24); Punkt 9 (neu 2026-05-25).
Nachzug 2026-09-09 (claude-ext-UEbernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_keine_popup_fragen`) — Fallhistorie + Differenzierung Skill-Weiche ≠ AskUserQuestion: Drei Ruege-Faelle belegen die Regel: 2026-05-28 (W-Org-2.1 Pre-Welle-Konsolidierung — "Fragen bitte nicht als Popup. Gegen die Disziplin."), 2026-07-19 (W-Disz-StashGuard-1 — "keine Pop ups. Das kommt heute zum zweiten Mal. Warum?"; vermutlicher Trigger: eine generische Auto-Mode-Session-Instruktion nannte AskUserQuestion ausdruecklich als Default-Weg fuer Rueckfragen) und 2026-07-24 (W-BildModelle-2 Welle-Abschluss — zweimal hintereinander: einmal fuer eine echte binaere Skill-Weiche, einmal fuer die Buendel-Bestaetigung von drei PFLICHT-Bewegungen - DAS war der Fehler).
Alter Schlusssatz von Punkt „Realismus-Urteil vor Konsequenz“: „Wurzel: Hans-Beobachtung 2026-05-24 "du denkst sehr um die Ecke obwohl es oft einen einfachen Weg gibt" - bestaetigt am DoP-DNA-Spritze-Beispiel (Cross-Schicht-Bruecke war 15-Zeilen-Import) + Pipeline-Reiter-Beispiel (4 Architektur-Stellen waren 4 Files in einem Datenfluss).“
Alte Überschrift von Punkt 5 (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „### Punkt 5 - Fahrplan-Disziplin: eine Welle durchziehen statt hoppen“
W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Hans-Wortlaut und Entstehung, Ausnahme (ii)): Überschrift „## Die 9 Punkte (woertlich aus MEMO_I_Hybrid SA.7 + Schaerfungen)“ (Ausnahme (a)) · Punkt 1: Hans-Wortlaut: "Bericht-Stil: konkret + Tech-Bruecke, nicht ausuferndes Laien." · Punkt 2: Hans-Wortlaut (historisch): "Codex/Skeptiker-Berichte zu technisch - Router muss uebersetzen." · Punkt 3: Hans-Wortlaut (historisch): "Codex/Skeptiker werden zu oft 1:1 uebernommen - Filterung Pflicht." · Punkt 4: Hans-Wortlaut: "Plan-Docs werden zu oft vergessen zu pflegen - hoechste Prio, saubere Hans-Tabelle + separater Tech-Block." · Punkt 6: Hans-Wortlaut: "Keine Pop-Up-Multiple-Choice - Text-Fragen mit Empfehlung + Begruendung."
Abgelöst am 2026-12-01, Grund: gemessener Ist-Zustand (`.claude/skills/ks-brief-build/SKILL.md` ist ein Zeiger ohne Hook-Abschnitt; `.claude/settings.json` führt unter `UserPromptSubmit` nur `nachzug_melder.sh`), alter Wortlaut der `description`: „Träger: Hook-Abschnitt im Standard-Skill ks-brief-build + situatives Nachladen; **nicht** der `UserPromptSubmit`-Hook (der liest die Datei nicht, spielt nur die KERN-Titelzeilen ein — bei jeder Nutzer-Eingabe; nach Ereignissen (Fertig-Meldung, Helfer-Rücklauf) seit W-LADELAST-6 E1 nicht mehr).“
Zusatz am 2026-12-02 (W8), Grund: F1: „jede Laien-Aussage hat eine technische Verankerung mit File:Zeile“ nennt nur die Zeilenform; der Kern verlangt die Form `<symbol>() in <datei> @ <commit>` (Laien-Sprache zuerst) und die Verweisform steht in `regel_plan_doc_ablage_namen_schichten…`, Abschnitt „Verweisform — Fundstellen in bleibendem Papier“ (`grep -n Verweisform`, Zeile 63)
Abgelöst am 2026-12-02 (W8), Grund: F3: Archiv-Verweis als Handlungsquelle (`regeln/_archive/feedback_fahrplan_protokoll_konsistenz.md`, Fahrplan seit #1289 archiviert); lebende Stellen: `regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` (Hans-Übersicht oben, Tech-Detail getrennt, Wartestube) und `feedback_pflicht_dokupflege_nicht_optional_2026-09-09_claude-ext.md` (Initiative-Memo abhaken, Ticket-Stand am Issue), beide `test -e` ok; alter Wortlaut: „Welle-Abschluss-Pflicht: Bauplan-Status, MEMO-Klaerungs-Wartestube, Ticket-Stand am Issue synchron. Hans-lesbare Schnellref-Tabelle oben, Tech-Detail in separatem Block. Detail: `regeln/_archive/feedback_fahrplan_protokoll_konsistenz.md`.“
Zusatz am 2026-12-02 (W8), Grund: F6: die Überschrift „Punkt 5 - Welle-Disziplin“ steht seit der Verlegung nach `regeln/` (Commit `69fd1e0376`) ohne Text, obwohl `description` und Einleitung „Welle-durchziehen“ nennen; Zeiger auf die lebende Regel (`test -e` ok)
Zusatz am 2026-12-02 (W8), Grund: F6: die Überschrift „Punkt 7 - Mockups“ steht seit der Verlegung nach `regeln/` (Commit `69fd1e0376`) ohne Text, obwohl `description` und Einleitung „Mockups“ nennen; Zeiger auf die zwei lebenden Mockup-Regeln (`test -e` ok)
Abgelöst am 2026-12-02 (W8), Grund: F2: Die Rolle „Plan-Skeptiker“ ist abgeschafft (Commit `74d3c28cd8`: „Rolle ks-plan-skeptiker abgeschafft“); die Prüf-Funktion läuft im Plan-Gegencheck. Der Archiv-Zeiger `_archive/plan/memos/_archive/MEMO_I_Hybrid.md` (F3) steht im alten Wortlaut hier im Herkunfts-Block; alter Wortlaut: „- **Klassisch (SC.3 in `_archive/plan/memos/_archive/MEMO_I_Hybrid.md`):** Hans-tentative-Hypothese ("vielleicht waere es klug") -> uebermaessige Router-Bestaetigung ("fundamentale Verbesserung") -> sofortige Architektur-Initiative ohne Adversarial-Pass. Anti-Pattern: Plan-Skeptiker-Funktion wird mit der Ursprungs-Idee identifiziert statt gegen sie laufen zu lassen.“
Abgelöst am 2026-12-02 (W8), Grund: F3: Archiv-Zeiger im Regelteil (`_archive/plan/memos/_archive/MEMO_I_Hybrid.md`); die Fundstelle „SC.4“ steht ohne Pfad, der Pfad steht hier im Herkunfts-Block; alter Wortlaut: „- **Neue Form (SC.4 in `_archive/plan/memos/_archive/MEMO_I_Hybrid.md`):** etablierte Disziplin mit plausiblem Argument umgehen. Kontra, zwei Plan-Gegenchecks und Code-Audit sind eigenständige Stationen; eine ersetzt die andere nicht.“
Abgelöst am 2026-12-02 (W8), Grund: F4: „Index-Bullet in `regeln/MEMORY.md` Pflicht“ nannte keinen Täter und widerspricht dem Kopf von `regeln/MEMORY.md` („Die Eintrags-Liste wird nicht getippt, sondern erzeugt“; `scripts/regeln_index.py` Befehl `erzeugen`); alter Wortlaut: „Index-Bullet in `regeln/MEMORY.md` Pflicht“
