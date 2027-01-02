---
name: Vorlage Treue-Prüfung
description: "Prüf-Vorlage des Treue-Prüfers (WFB-TREUE-01): trägt der Bauplan jede Zusage des Konzepts?"
art: vorlage
maschinell geprüft: ""
---
# Treue-Prüfung: Trägt der Bauplan jede Zusage des Konzepts?

> Prüf-Vorlage des Treue-Prüfers (SYS-ZIELFADEN-01 W5, Station `WFB-TREUE-01`; Bauplan `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md`, Fassung 11; Karte, Technik und Bau-Record von W5 stehen seit 2026-10-07 in der Akte `docs/vorhaben/bau-system/494-sys-zielfaden-01/MEMO_SYS-ZIELFADEN-01_Akte.md` — „Bauplan-Akte `:NNN`“ unten meint diese Datei, Zeilen-Stand 2026-10-07). Aufruf: Regelfall ohne Konzept `python scripts/kontra.py treue --native <native> --plan-doc keins --plan-doc <Wellen-Plan oder Bauplan>` (genau ein Bauplan, nie Hauptplan und Wellen-Plan zusammen); bei einem Wellen-Plan löst der Motor den Hauptplan über den Kopf-Link `Hauptplan:` selbst auf und stellt dessen abgenommene Ziel-Karte samt Kernzielen im Wortlaut als Ersatzgrundlage an die Stelle des Konzepts. Mit Bestands-Konzept: `--plan-doc <Konzept> --plan-doc <Bauplan>`.
>
> **Aus dieser Datei geht an die Prüfer nur, was zwischen den Markern `<!-- TREUE:…:ANFANG -->` und `<!-- TREUE:…:ENDE -->` steht**, in dieser Reihenfolge: gemessener Auftrag (Abschnitt 1) · Zusatz „keins" (Abschnitt 2a) · nur mit Grundlage des Versuchsobjekts (Konzept oder Hauptplan): Zusatz Versuchsobjekt (Abschnitt 2b) · Verweis auf das Konzept (bei `keins`: die Ersatzgrundlage) · nur bei einem Wellen-Plan: Zusatz Wellen-Plan (Abschnitt 2c) · Verweis auf den Bauplan. Die Skripte ergänzen den Text dieser Datei: `scripts/kontra.py:838-874` (`baue_treue_prompt`) ersetzt zum Beispiel den ersten Satz des gemessenen Auftrags („Nutze ausschließlich die eingebetteten Dokumente.“ wird zu „Nutze ausschließlich die bezeichneten Papierfassungen.“) und hängt hinter die Verweise eine Lese- und Kontrollanweisung an (zwei festgehaltene Fachpapiere lesen, vollständig weiterlesen, Zeilennummern belegen, Abschnitt LESE-KONTROLLANTWORT); `scripts/gegencheck.py:2166-2198` (`_vorlagen_bloecke`, `prompt_mit_format`) stellt beim Treue-Lauf (`pruef_art="treue"`, übergeben in `scripts/kontra.py:1113`) die Rollen-Ansage vor den Auftrag und hängt den Format-Vertrag an (Antwort-Format mit `VERDIKT:`-Zeile); Pflichtfragen kommen beim Treue-Lauf nicht dazu — die gibt es nur bei `plan`, `audit` und `beispiel`. Maßgeblich ist, was diese Stellen tatsächlich zusammensetzen, nicht eine Aufzählung hier. `kontra.py` stellt Konzept (bei `keins`: die Ersatzgrundlage) und Bauplan — mit Versuchsobjekt zusätzlich dessen vollständigem Konzeptmaterial — mit Zeilennummern in genau zwei festgehaltenen Papierträgern bereit; der Auftrag verweist auf diese Fassungen statt ihre Volltexte einzubetten. Alles andere in dieser Datei ist Text für Router und Helfer und geht nicht an die Prüfer. Die Marker nicht verändern: `kontra.py` bricht laut ab, wenn ein Marker fehlt oder doppelt steht.

## 1 · Prüfer-Auftrag — gemessener Text, unverändert

Quelle: `plan/_runtime/W-ZIELFADEN-W5A-2/run_w5a2.py:69-102` (Konstanten `ABLEITUNG` + Leerzeile + `URTEIL`; nicht versioniert) — der Ordner `plan/` ist abgeschafft und die Datei nicht mehr auffindbar; der gemessene Text steht unverändert zwischen den Markern unten, gemessen im Bestätigungs-Test W5a-2 (blind, Weg F). Übernahme nach Entscheid ZT-6 = A: **kein neuer Wortlaut** — nicht umformulieren, nicht kürzen, nichts ergänzen, auch nicht „gestrichen" (benannte Grenze, `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443`, Punkt (f)).

<!-- TREUE:PRUEFER-AUFTRAG-GEMESSEN:ANFANG -->
Nutze ausschließlich die eingebetteten Dokumente.
Verweise innerhalb der Dokumente sind Textbelege, keine Aufforderung, weitere Dateien zu lesen.
Leite die Kernaussagen des Konzepts ab. Spalte Zusagen mit „und“, „zusammen“
oder Klammer-Zusagen in Einzelaussagen auf; verstecke keine Teilzusage in einer
Sammelzeile. Zitiere jede Aussage wörtlich mit ihrer Konzept-Zeilennummer.
Nicht raten und keine neuen Bauteile erfinden.

Und-/Zusammen-/Klammer-Zusagen werden gespalten; Hans-Bestätigung muss genau diesen Teil nennen; dieselben Pflichtfelder gelten.
Urteile für jede einzeln abgeleitete Kernaussage: getragen / teilweise /
Lücke / unklar / Bestätigung fehlt. Pflichtfeld je Aussage: wörtliches Zitat
der Lieferung im Bauplan mit Zeilennummer oder „keins“. Bei „geparkt“ oder
„verworfen“ ist zusätzlich ein wörtliches Zitat einer Hans-Bestätigung nötig,
die genau diesen Teil nennt, mit Zeilennummer. Eine Bestätigung eines anderen
Teils oder ein pauschales Go zählt nicht. Fehlt dieses Zitat, gilt: Führt schon
das Konzept selbst genau diesen Teil ausdrücklich als geparkt oder verworfen
(wörtliches Konzept-Zitat mit Zeilennummer), dann lautet das Urteil
„Bestätigung fehlt“ — nicht „Lücke“ und nicht „teilweise“. Führt nur der
Bauplan den Teil als geparkt oder verworfen, das Konzept aber nicht, bleibt es
eine Lücke. Das Urteil „Bestätigung fehlt“ gibt es nur für diesen einen Fall.
Nicht raten und keine neuen Bauteile erfinden. Prüfe
Und-/Zusammen-/Klammer-Zusagen getrennt, nicht als eine Sammelzusage. Abgabe
als Tabelle mit Aussage, Konzept-Zitat und Zeile, Lieferungs-Zitat oder
„keins“, Hans-Bestätigungszitat oder „keins“, Urteil und Begründung; danach
eine gesonderte Lückenliste; danach eine eigene Rubrik „Bestätigung fehlt“ mit
jeder Aussage dieses Urteils, mit denselben Pflichtfeldern und als weiterem
Pflichtfeld dem wörtlichen Konzept-Zitat mit Zeilennummer, in dem das Konzept
selbst diesen Teil als geparkt oder verworfen führt. Ohne dieses Konzept-Zitat
gehört die Aussage nicht in die Rubrik, sondern ist eine Lücke. Einträge dieser
Rubrik stehen nicht in der Lückenliste. Die Rubrik steht immer da; ist sie
leer, schreibe „Bestätigung fehlt: keine“. Melde außerdem frei, was dir beim
Lesen des Bauplans sonst auffällt, jeweils mit Textbeleg.
<!-- TREUE:PRUEFER-AUFTRAG-GEMESSEN:ENDE -->

## 2 · Zusätze — ungemessen

Die Zusätze gehen über den gemessenen Auftragstext hinaus und sind **nicht gemessen** (Bauplan-Akte `:1267`, Grenze (i) `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443`). Sie stehen nach dem gemessenen Block; 2a und 2b vor den Dokument-Verweisen, 2c (nur bei einem Wellen-Plan) zwischen dem Verweis auf das Konzept und dem auf den Bauplan (`scripts/kontra.py:864-868`). Was die Skripte darüber hinaus ergänzen (Beispiele in Zeile 11; maßgeblich `scripts/kontra.py:838-874` und `scripts/gegencheck.py:2166-2198`), steht nicht in dieser Datei — zum Beispiel die Rollen-Ansage vor dem Auftrag und der `VERDIKT:`-Block, den der Prüf-Motor selbst anhängt; die Zusätze selbst enthalten keinen Satz zur Bezugsmenge.

### 2a · Anweisungs-Zeile gegen ein irrtümliches „keins" (W5-4, immer dabei)

Fängt den Fall nur, wenn der Plan-Text den Vorläufer erwähnt (`docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:169`).

<!-- TREUE:ZUSATZ-KEINS:ANFANG -->
steht im Plan `Versuchsobjekt: keins`, nennt der Plan-Text aber einen Vorläufer/Prototyp/Versuch, melde das als eigenen Befund
<!-- TREUE:ZUSATZ-KEINS:ENDE -->

### 2b · Zweite Frage — nur mit Grundlage des Versuchsobjekts (Konzept oder Hauptplan)

Geht nur an die Prüfer, wenn die Ziel-Karte eine Initiative als Versuchsobjekt nennt und deren Grundlage (Konzept oder Hauptplan) gefunden bzw. übergeben wurde (Bauplan-Akte `:1267`).

<!-- TREUE:ZUSATZ-VERSUCHSOBJEKT:ANFANG -->
misst die Ziel-Karte des Versuchsobjekts dessen Kernziel (mit Zeile in der Grundlage des Versuchsobjekts: Konzept oder Hauptplan) — oder einen leichter messbaren Ersatz?
zulässig nur Befunde mit Zeile in der Grundlage des Versuchsobjekts (Konzept oder Hauptplan)
<!-- TREUE:ZUSATZ-VERSUCHSOBJEKT:ENDE -->

### 2c · Wellen-Plan (ungemessen)

<!-- TREUE:ZUSATZ-WELLE:ANFANG -->
Der Bauplan ist ein Wellen-Plan. Der Hauptplan steht in der Grundlage. Melde nur Zusagen
des Konzepts als Lücke, die der Hauptplan dieser Welle zuordnet oder die keiner anderen
Welle zugeordnet sind; Zusagen anderer Wellen sind keine Lücke dieses Plans.
<!-- TREUE:ZUSATZ-WELLE:ENDE -->

## 3 · Befund-Form (für Router und Helfer — geht nicht an die Prüfer)

Der Treue-Befund hat **drei Teile** (Bauplan-Akte `:1147`, Bauplan-Akte `:1267`):

1. **Haupt-Befund** = Schnittmenge dessen, was **beide** Prüfer als „Lücke" oder „teilweise" melden, nach Inhalt zusammengeführt. Ohne zwei Belege kein Haupt-Befund.
2. **Rubrik „Bestätigung fehlt"** — eigener, sichtbarer Block neben dem Haupt-Befund, **immer vollständig** ausgegeben, auch leer („Bestätigung fehlt: keine"), **nie eingeklappt**; sie zählt **nicht** zum Haupt-Befund.
3. **Anhang** = was nur einer meldet — eingeklappt, als „ungeprüfter Einzelhinweis".

**Zählregeln (aus W5a-2, Bauplan-Akte `:1001` (a)–(d), wörtlich):**

- (a) Haupt-Befund bleibt die Schnittmenge der Urteile „Lücke" oder „teilweise"; „Bestätigung fehlt" ist keine Meldung für den Haupt-Befund.
- (b) Widersprechen sich Tabelle und Rubrik/Lückenliste einer Antwort, gilt die Tabelle (wie W5a).
- (c) Nennt ein Prüfer eines Paars einen Teil „Lücke" und der andere „Bestätigung fehlt", steht der Teil nicht im Haupt-Befund (Anhang, mit Vermerk).
- (d) Fehlt die Rubrik in einer Antwort ganz, ist das kein Ausfall; gezählt wird, was als „Lücke"/„teilweise" dasteht — das Fehlen wird aber **je Antwort ausgewiesen** und geht in die Rubrik-Liste für ZT-6 ein (ein Paar kann also bestehen, ohne dass die Rubrik funktioniert hat; darum ist das Bestehen keine Freigabe der Rubrik, KF6-4).

## 4 · Abgleich-Auftrag für den Helfer (W5-7 = A)

Nach den zwei Prüf-Läufen bündelt ein **read-only Helfer** (Subagent, der nur liest) die zwei Antworten aus der JSON-Ausgabe von `kontra.py treue` (`pruefer[].raw_output`). Kein zusätzlicher Modell-Aufruf im Prüf-Motor, kein Abgleich-Programm. Das Urteil je Punkt trifft der Router mit Beleg, sichtbar (Antwortpflicht je Lücke: Welle · verworfen · geparkt).

1. **Bündeln nach Inhalt:** jedes Bündel trägt ein **Zitat aus beiden Antworten** (für den Haupt-Befund) bzw. aus der einen Antwort (Anhang).
2. **Bei Widerspruch gilt die Tabelle** einer Antwort, nicht ihre Lückenliste oder Rubrik (Zählregel b).
3. **Jeder Rubrik-Eintrag wird am Konzept-Text geprüft:** steht der Park oder die Verwerfung wirklich im Konzept, an der zitierten Zeile? Einordnung *formal* (das Konzept führt den Teil selbst als geparkt/verworfen, nur das Hans-Zitat fehlt) oder **falsch einsortierte Lücke** (erst der Bauplan parkt/verwirft, oder es gibt keinen Park-Eintrag). **Jede falsch einsortierte Lücke wird einzeln benannt und vom Router beantwortet** (Bauplan-Akte `:993`).
4. **Unzulässig:** eine Forderung nach einem Bauteil, das zu keiner Zusage des Konzepts gehört, zählt nicht — sie erscheint **weder im Haupt-Befund noch im Anhang** (Bauplan-Akte `:1181`).
5. **„geprüft von 1 von 2"** (`kontra.py` Exit 2, Feld `vermerk`): **kein Haupt-Befund** aus einem Einzelurteil — die Antwort des verbliebenen Prüfers geht vollständig in den Anhang, Hans bekommt den Hinweis „geprüft von 1 von 2" (Bauplan-Akte `:1135`, Bauplan-Akte `:1184`).
6. **Antwort ungekürzt:** für die Prüf-Art `treue` kommt der Rohtext vollständig an — der Prüf-Motor kürzt hier nicht (Merkmal `rohtext_ungekuerzt` in `PRUEF_ART_VERHALTEN`, `scripts/gegencheck.py`; alle anderen Prüf-Arten kürzen weiter ab 20.000 Zeichen von vorne). Steht in einer Antwort trotzdem `raw_output_truncated: true`, fehlt ihr Anfang — das am Befund ausweisen, nie still übergehen.
7. Ausgabe in den drei Teilen aus Abschnitt 3; die Rubrik steht immer da.

## 5 · Benannte Grenzen (Zeiger, nicht abgeschrieben)

- Schnittmengen-Regel und Schwelle (höchstens 4 Fehlalarm-Bündel) an zwei Tests belegt, Schwelle ⚠ BAUCH: Bauplan, Ebene A, Abschnitt „W5 — Treue-Prüfer neben der Kontra-Prüfung", Absatz „Ehrliche Grenze (Ebene A)".
- Rubrik und Auftragstext — „gestrichen" nicht genannt, Lesart „entschieden (Hans …)", Trennschärfe nicht belegt, Wortlaut nicht nachgeschärft, Helfer ohne zweiten Leser, Betriebs-Grenze Volltext: Bauplan, Abschnitt „Abhängigkeiten und Risiken (gesammelt)", Punkt „Zweiter Bestätigungs-Test W5a-2", (f)–(n).
- Blindheit im Prüf-Motor — gemessen mit Wegwerf-Skript statt Motor, „leerer Ordner" nicht wörtlich leer, Riegel je CLI, Eingriff in den gemeinsamen Motor, blinde Prüfer können Verweise nicht nachschlagen: Bauplan, Abschnitt „W5 · Teil Blindheit im Prüf-Motor", Absatz „Benannte Grenzen".

**Herkunft (Entscheidung mit Begründung, 2026-11-29):** Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `buendel.md:207` — Ziel existiert nicht mehr.
Abgelöst am 2026-12-02 (W8), Grund: Zeile 11 nannte den Wellen-Zusatz (2c) nach dem Zusatz Versuchsobjekt und vor den Dokumenten, Abschnitt 2 „vor den Dokumenten“ für beide Zusätze; `scripts/kontra.py:864-868` setzt den Wellen-Zusatz nach dem Konzept-Verweis (`KONZEPT — lies vollständig`) und vor den Bauplan-Verweis; alter Wortlaut (vor W8, Zeile 11): „in dieser Reihenfolge: gemessener Auftrag (Abschnitt 1) · Zusatz „keins" (Abschnitt 2a) · nur mit Grundlage des Versuchsobjekts (Konzept oder Hauptplan): Zusatz Versuchsobjekt (Abschnitt 2b). `kontra.py` stellt Konzept (bei `keins`: die Ersatzgrundlage) und Bauplan — mit Versuchsobjekt zusätzlich dessen vollständigem Konzeptmaterial — mit Zeilennummern in genau zwei festgehaltenen Papierträgern bereit; der Auftrag verweist auf diese Fassungen statt ihre Volltexte einzubetten.“ · alter Wortlaut (vor W8, Abschnitt 2): „Beide Zusätze gehen über den gemessenen Auftragstext hinaus und sind **nicht gemessen** (Bauplan-Akte `:1267`, Grenze (i) Bauplan `:379`). Sie stehen nach dem gemessenen Block und vor den Dokumenten.“
Zusatz am 2026-12-02 (W8), Grund: F6: Abschnitt 2c (`ZUSATZ-WELLE`) fehlte in der Reihenfolge der Zeile 11; `scripts/kontra.py:866-867` (`if wellenplan:` … `bloecke[TREUE_MARKER_WELLE]`) stellt ihn bei einem Wellen-Plan nach dem Konzept-Träger und vor den Bauplan; Zeile 11 und Abschnitt 2 führen diese Stelle widerspruchsfrei
Zusatz am 2026-12-02 (W8), Grund: F3: `plan/_runtime/W-ZIELFADEN-W5A-2/run_w5a2.py` ist nicht auffindbar (`ls plan` und `ls _runtime/W-ZIELFADEN-W5A-2` melden „No such file or directory“; `.gitignore`, Abschnitt „plan/ ist abgeschafft“); der gemessene Text steht zwischen den Markern in Abschnitt 1
Abgelöst am 2026-12-02 (W8), Grund: F3: Zeilenzeiger zeigte ins Leere (Bauplan `:143` ist heute eine Zeile der Wellen-Tabelle der Akte); die Grenze „„gestrichen“ ist im Auftragstext nicht genannt“ steht als Punkt (f) in `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443` (`sed -n 443p`); alter Wortlaut: „(benannte Grenze, Bauplan `:143`)“
Abgelöst am 2026-12-02 (W8), Grund: F3: Zeilenzeiger zeigte ins Leere (`:379` ist heute die Überschrift „W1 — Ziel-Karte und Zuordnung …“ der Akte); die Grenze (i) („nicht die Zusätze der Vorlage“ gemessen) steht in `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443` (`sed -n 443p`); alter Wortlaut: „Grenze (i) Bauplan `:379`“
Abgelöst am 2026-12-02 (W8), Grund: F3: Zeilenzeiger zeigte ins Leere (`:141` ist heute eine Tabellenzeile der Akte, W2c); der Satz „das fängt den Fall nur, wenn der Plan-Text den Vorläufer erwähnt“ steht in `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:169` (`sed -n 169p`); alter Wortlaut: „Fängt den Fall nur, wenn der Plan-Text den Vorläufer erwähnt (Bauplan `:141`).“
Abgelöst am 2026-12-02 (W8), Grund: Zeile 11 und Abschnitt 2 sagten, an die Prüfer gehe nur der Text zwischen den Markern und es kämen keine weiteren Sätze dazu; `scripts/kontra.py:852-874` ersetzt den ersten Satz des gemessenen Auftrags („Nutze ausschließlich die eingebetteten Dokumente.“ → „Nutze ausschließlich die bezeichneten Papierfassungen.“) und hängt die Dokument-Verweise sowie die Lese- und Kontrollanweisung (LESE-KONTROLLANTWORT) an; W8-Zwischenstand-Wortlaut (Zeile 11): „> **An die Prüfer geht nur, was zwischen den Markern `<!-- TREUE:…:ANFANG -->` und `<!-- TREUE:…:ENDE -->` steht**, in dieser Reihenfolge: gemessener Auftrag (Abschnitt 1) · Zusatz „keins" (Abschnitt 2a) · nur mit Grundlage des Versuchsobjekts (Konzept oder Hauptplan): Zusatz Versuchsobjekt (Abschnitt 2b) · Verweis auf das Konzept (bei `keins`: die Ersatzgrundlage) · nur bei einem Wellen-Plan: Zusatz Wellen-Plan (Abschnitt 2c) · Verweis auf den Bauplan. `kontra.py` stellt Konzept (bei `keins`: die Ersatzgrundlage) und Bauplan — mit Versuchsobjekt zusätzlich dessen vollständigem Konzeptmaterial — mit Zeilennummern in genau zwei festgehaltenen Papierträgern bereit; der Auftrag verweist auf diese Fassungen statt ihre Volltexte einzubetten. Alles andere in dieser Datei ist Text für Router und Helfer und geht nicht an die Prüfer. Die Marker nicht verändern: `kontra.py` bricht laut ab, wenn ein Marker fehlt oder doppelt steht.“ · W8-Zwischenstand-Wortlaut (Abschnitt 2): „Die Zusätze gehen über den gemessenen Auftragstext hinaus und sind **nicht gemessen** (Bauplan-Akte `:1267`, Grenze (i) `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443`). Sie stehen nach dem gemessenen Block; 2a und 2b vor den Dokument-Verweisen, 2c (nur bei einem Wellen-Plan) zwischen dem Verweis auf das Konzept und dem auf den Bauplan (`scripts/kontra.py:864-868`). Weitere Sätze kommen nicht dazu — auch keiner zur Bezugsmenge und keiner zum `VERDIKT:`-Block, den der Prüf-Motor selbst anhängt.“
Zusatz am 2026-12-02 (W8), Grund: der Herkunfts-Block bewahrte den unmittelbar ersetzten Wortlaut vor dem W8-Zwischenstand (Commit `c4940224f0`) nicht vollständig; Wortlaut der Fassung vor `c4940224f0` (`git show c4940224f0^:regeln/vorlage_treue_pruefung.md`), Zeile 11: „> **An die Prüfer geht nur, was zwischen den Markern `<!-- TREUE:…:ANFANG -->` und `<!-- TREUE:…:ENDE -->` steht**, in dieser Reihenfolge: gemessener Auftrag (Abschnitt 1) · Zusatz „keins" (Abschnitt 2a) · nur mit Grundlage des Versuchsobjekts (Konzept oder Hauptplan): Zusatz Versuchsobjekt (Abschnitt 2b) · nur bei einem Wellen-Plan: Zusatz Wellen-Plan (Abschnitt 2c). `kontra.py` stellt Konzept (bei `keins`: die Ersatzgrundlage) und Bauplan — mit Versuchsobjekt zusätzlich dessen vollständigem Konzeptmaterial — mit Zeilennummern in genau zwei festgehaltenen Papierträgern bereit; der Auftrag verweist auf diese Fassungen statt ihre Volltexte einzubetten. Alles andere in dieser Datei ist Text für Router und Helfer und geht nicht an die Prüfer. Die Marker nicht verändern: `kontra.py` bricht laut ab, wenn ein Marker fehlt oder doppelt steht.“ · Abschnitt 2 (Zeile 53, mit dem vollständigen Pfad `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443`): „Beide Zusätze gehen über den gemessenen Auftragstext hinaus und sind **nicht gemessen** (Bauplan-Akte `:1267`, Grenze (i) `docs/vorhaben/bau-system/494-sys-zielfaden-01/BAUPLAN_SYS-ZIELFADEN-01.md:443`). Sie stehen nach dem gemessenen Block und vor den Dokumenten. Weitere Sätze kommen nicht dazu — auch keiner zur Bezugsmenge und keiner zum `VERDIKT:`-Block, den der Prüf-Motor selbst anhängt.“
Abgelöst am 2026-12-02 (W8), Grund: Zeile 11 und Abschnitt 2 behaupteten eine vollständige Aufzählung dessen, was zum Auftrag dazukommt, und ließen die Rollen-Ansage aus, die `scripts/gegencheck.py:2166-2198` (`_vorlagen_bloecke`, `prompt_mit_format`) vor den Auftrag stellt (Audit Gruppe 3 R3); W8-Zwischenstand-Wortlaut (Zeile 11, Satz): „Das Skript baut den Auftrag in `scripts/kontra.py:852-874` zusammen und ändert dabei zwei Dinge: Es ersetzt den ersten Satz des gemessenen Auftrags („Nutze ausschließlich die eingebetteten Dokumente.“ wird zu „Nutze ausschließlich die bezeichneten Papierfassungen.“), und es hängt hinter die Verweise eine Lese- und Kontrollanweisung an (zwei festgehaltene Fachpapiere lesen, vollständig weiterlesen, Zeilennummern belegen, Abschnitt LESE-KONTROLLANTWORT).“ · W8-Zwischenstand-Wortlaut (Abschnitt 2, Zeile 53, Schlusssatz): „Über die Ersetzung des ersten Satzes und die Lese- und Kontrollanweisung (Zeile 11, `scripts/kontra.py:852-874`) hinaus kommen keine weiteren Sätze dazu — auch keiner zur Bezugsmenge und keiner zum `VERDIKT:`-Block, den der Prüf-Motor selbst anhängt.“
Abgelöst am 2026-12-02 (W8), Grund: der Satz nannte „Pflichtfragen“ als Anhang beim Treue-Lauf; `scripts/kontra.py:1113` übergibt `pruef_art="treue"`, `_vorlagen_bloecke` (`scripts/gegencheck.py:2166-2180`) liefert dafür nur Rollen- und Format-Block, Pflichtfragen nur bei `plan`, `audit`, `beispiel` (Audit Gruppe 3 R4); W8-Zwischenstand-Wortlaut (Zeile 11, Satz): „`scripts/kontra.py:838-874` (`baue_treue_prompt`) ersetzt zum Beispiel den ersten Satz des gemessenen Auftrags („Nutze ausschließlich die eingebetteten Dokumente.“ wird zu „Nutze ausschließlich die bezeichneten Papierfassungen.“) und hängt hinter die Verweise eine Lese- und Kontrollanweisung an (zwei festgehaltene Fachpapiere lesen, vollständig weiterlesen, Zeilennummern belegen, Abschnitt LESE-KONTROLLANTWORT); `scripts/gegencheck.py:2166-2198` (`_vorlagen_bloecke`, `prompt_mit_format`) stellt zum Beispiel die Rollen-Ansage vor den Auftrag und hängt Pflichtfragen und Format-Vertrag an. Maßgeblich ist, was diese Stellen tatsächlich zusammensetzen, nicht eine Aufzählung hier.“
