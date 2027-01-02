---
name: feedback_modellwahl_unbelegt_sofort_recherchieren
description: "Meldet das System ein Modell ohne belegten Hersteller, wird sofort recherchiert und mit Quelle in HERSTELLER_BELEGT eingetragen — kein stiller Ausschluss."
metadata:
  type: feedback
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P1
maschinell geprüft: ""
---

**[P1] Unbelegtes Modell → im selben Zug recherchieren + mit Quelle eintragen.**

Trifft ein Set oder der Router ein Modell, dessen Hersteller-Haus nicht belegt ist, meldet die Auswahl-Maschine das bereits **laut** — sie fällt nicht still aus. Die Regel schließt die Handlungs-Lücke danach: Wer die Meldung sieht, lässt im Regelfall **sofort** das Hersteller-Haus recherchieren, damit das Modell nicht dauerhaft draußen bleibt (die Recherche geht an einen Helfer, Kern `AGENTS.md` §„Der Router erzeugt nichts“) und trägt es **mit Quelle** in `model_registry.HERSTELLER_BELEGT` ein (die `regeln/`- bzw. Quellen-Konvention wie bei jedem bestehenden Eintrag). Wird es auf „später" geschoben, bleibt das Modell Lauf für Lauf draußen: ein **stiller Dauer-Ausschluss** trotz lauter Meldung; deshalb der Regelfall „im selben Zug“. Der Eintrag in `HERSTELLER_BELEGT` (`scripts/model_registry.py:140`) ist eine Skript-Änderung und geht wie die Recherche an einen Helfer (Kern `AGENTS.md` §„Der Router erzeugt nichts“).

**Warum:** Eine reine Empfehlung verhallt — die Prüfer-Ausfall-Akte belegt am 2026-08-15, dass Ausschluss-Empfehlungen aus drei Sets die Auswahl nicht erreichten (`docs/befunde/MEMO_Pruefer-Ausfaelle.md:461/:462`). Deshalb hängt die Regel an einem **konkreten Auslöser** statt an gutem Willen.

**Wie anwenden (Trigger wörtlich benannt):** Der Handlungsanlass ist der bereits vorhandene, laute HINWEIS —
- `model_registry.recherche_meldung` (`scripts/model_registry.py:671`) nennt Modell + Grund + Eintragsort (`HERSTELLER_BELEGT — mit Quelle`) und wird im Betrieb von keinem Skript aufgerufen (`grep -rn "recherche_meldung" scripts`: die `def` und zwei Text-Verweise in den HINWEISEN; Aufrufe nur in `tests/`);
- gefeuert im Block `if unbelegt:` in `scripts/eskalation.py:877-884` (Bauer-Weg, `melder` :880) und `scripts/gegencheck.py:884-890` (Prüfer-Weg, Sammel-HINWEIS, `melder` :887), Stand `4058a6011a`.

Siehst Du diesen HINWEIS → im Regelfall im selben Zug recherchieren und eintragen. Damit kein Eintrag auf einer erfundenen Quelle ruht, wird nur mit belegter URL eingetragen: findet sich keine belegbare Quelle, bleibt der Eintrag aus und das Modell bleibt draußen.

**Harte Grenze (fail-closed bleibt):** Die Fremdheits-Garantie sitzt fail-closed in `gegencheck.assert_pairing_fremd` — ein wirklich unattributierbares Modell bleibt draußen, und diese Regel hebt die Härte **nicht** auf. „Kein Ausschluss mehr" heißt nur „kein **stiller, dauerhafter** Ausschluss", nicht „gar kein Ausschluss".

**Nicht Teil dieser Regel:** eine Voll-Automatik (Recherche-Roboter), die den Eintrag ohne Mensch schreibt. Die Disziplin-Regel ist der Erst-Griff.

Abweichung vom Regelfall der Hinweis-Teile (alles außer dem Absatz „Harte Grenze“) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).


**Herkunft (ungeprüfte Praxis, 2026-09-19):**
Aus dem Regelteil hierher verschoben, Überschrift-Zusatz: „(SYS-MODELLWAHL-01 W3, 2026-09-19)“.
Alter Wortlaut der Fundstellen (verrutscht, W6-E3b 2026-11-30 gegen den Code nachgemessen: `recherche_meldung` steht in `scripts/model_registry.py:671`, der HINWEIS-Aufruf in `scripts/eskalation.py:741` und `scripts/gegencheck.py:867`): `scripts/model_registry.py:470` · `scripts/eskalation.py:724`.
Alter Wortlaut des Absatzes zur Voll-Automatik: „**Nicht in dieser Welle (bewusst `kann`, geparkt):** eine Voll-Automatik (Recherche-Roboter), die den Eintrag ohne Mensch schreibt. Die Disziplin-Regel ist der Erst-Griff; der Pilot H1 misst, ob sie im Betrieb trägt, bevor Automatik gebaut wird.“
Abgelöst am 2026-12-01, Grund: Fundstellen verrutscht (`grep -n "Rotations-Befund" docs/befunde/MEMO_Pruefer-Ausfaelle.md` zeigt die Zeilen 461/462; die HINWEIS-Meldung steht in `scripts/gegencheck.py:878`), alter Wortlaut: `docs/befunde/MEMO_Pruefer-Ausfaelle.md:449/:450` · `scripts/gegencheck.py:867`.
Abgelöst am 2026-12-01, Grund: das Zitat „nie raten“ steht im Kern nicht (`grep -c "nie raten" AGENTS.md` = 0), alter Wortlaut: „Keine URL erfinden (P0 „nie raten“)“.
Verweis auf eine archivierte Regel (c), aus dem Regelteil hierher verschoben (W7-E2 2026-12-01; archiviert 2026-11-15, `regeln/_archive/feedback_modellkarte_einzige_faehigkeits_quelle_2026-09-11_claude-ext.md`): „Verwandt: [[feedback_modellkarte_einzige_faehigkeits_quelle]] (kein Modellnamen-Hardcode, Fähigkeit nur aus der Registry — ein Modell, das nicht belegt werden kann, meldet sich laut statt geraten zu werden).“
Abgelöst am 2026-12-02 (W8), Grund: Die HINWEISE in `scripts/eskalation.py:880` und `scripts/gegencheck.py:887` tragen den Text „Modell(e) ohne belegten Hersteller“; der Text „RECHERCHE NOETIG“ steht nur in `recherche_meldung` (`scripts/model_registry.py:671`, von keinem Skript aufgerufen), `grep -rn "RECHERCHE-NOETIG" scripts` ist leer; alter Wortlaut (description): „(lauter RECHERCHE-NOETIG-HINWEIS)“
Abgelöst am 2026-12-02 (W8), Grund: `docs/befunde/MEMO_Pruefer-Ausfaelle.md:461` nennt zwei Sets, `:462` „Ausschluss-Empfehlungen aus drei Sets erreichen die Auswahl nicht“ (Stand 2026-08-15); von Aufnahme-Hinweisen und „nie“ steht dort nichts; alter Wortlaut: „Eine reine Empfehlung verhallt — die Prüfer-Ausfall-Akte belegt dreifach, dass Ausschluss-/Aufnahme-Hinweise aus mehreren Sets die Auswahl nie erreichten (`docs/befunde/MEMO_Pruefer-Ausfaelle.md:461/:462`).“
Abgelöst am 2026-12-02 (W8), Grund: Fundstellen verrutscht (`sed -n 880p scripts/eskalation.py` und `sed -n 887p scripts/gegencheck.py` zeigen die `melder`-Aufrufe der HINWEISE; `:741` und `:878` zeigen andere Zeilen); alter Wortlaut: „gefeuert an `scripts/eskalation.py:741` (Bauer-Weg) und `scripts/gegencheck.py:878` (Prüfer-Weg, Sammel-HINWEIS).“
Zusatz am 2026-12-02 (W8), Grund: „trägt es ein“ nannte keinen Täter (Kern `AGENTS.md` §„Der Router erzeugt nichts“) und die Aufrufbeziehung von `recherche_meldung` war nicht belegt; zwei Ergänzungen, kein Satz ersetzt.
