---
name: Ziel-Karte, abgenommene Beispiele, Abnahme-Block, Vision-Anker
description: "[P1] Neuer Bauplan: Ziel-Karte (Hans nimmt ab; Bestands-Konzepte tragen sie weiter), Beispiele mit Prüfziffer, Abnahme-Block, Vision-Anker; Referenz-Doc-Form."
metadata:
  type: regel
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
  - Bevor ein Bau-Plan an Hans geht
bindung: P1
maschinell geprüft: ""
---

# Ziel-Karte, Beispiele, Abnahme-Block, Vision-Anker

## Ziel-Karte — Pflicht in neuem Bauplan (Bestands-Konzepte tragen sie weiter)

Jeder neue `BAUPLAN_*.md` trägt einen Abschnitt `## Ziel-Karte` mit den Feldern **wer tut danach was anders · woran gemessen (eine Messgröße) · Ausgangswert · Prüftermin**, der Zeile **`Versuchsobjekt: <Initiative-ID> | keins`** und den **Kernzielen im Wortlaut**.
- **Im Hauptplan stehen die Kernziele im Wortlaut in der Ziel-Karte selbst, kein Zeiger** — ein „siehe Konzept" ließe ein gestrichenes Kernziel im Bauplan unsichtbar.
- **Die Messgröße folgt dem Ziel, nicht der Messbarkeit. Gibt es für das echte Ziel keinen Messweg, steht in der Ziel-Karte „Messweg fehlt", und das Messen wird zur Bauaufgabe; ein leichter messbarer Ersatz ist verboten.**
- **Aufwands-Stufe:** Stufe klein (Einzel-Welle ohne eigenen Hauptplan) → der Abschnitt bleibt, Inhalt ist EINE Zeile „entfällt, Stufe klein, weil <Grund>". Gibt es ein (Bestands-)Konzept oder einen Hauptplan mit Wellen — auch ohne Ziel-Karte, auch im Archiv —, ist „Stufe klein" nicht zulässig. Bestands-Papiere mit „Stufe klein" bleiben stehen, bis sie für substanzielle Plan-Arbeit aufgegriffen werden. Stufe mittel/groß → Karte ausfüllen.
- Im Wellen-Bauplan genügt unter `## Ziel-Karte` eine Verweiszeile: Link auf die Ziel-Karte des Hauptplans, der die Kopie trägt, die Kernziel-IDs, denen die Welle dient, und die Zeile `Versuchsobjekt: <Initiative-ID> | keins` — beides aus der Ziel-Karte des Hauptplans übernommen, keine zweite Quelle. Die Treue-Prüfung (`WFB-TREUE-01`) läuft bei einem Wellen-Bauplan mit der Ziel-Karte des Hauptplans (bei Bestands-Konzept: mit Konzept und Hauptplan).
- **Wer schreibt, wer nimmt ab:** Den Entwurf jeder Ziel-Karte lässt der Router von einem Subagenten schreiben und legt ihn vor (Kern-Regel „Der Router erzeugt nichts"); Hans nimmt die Karte ab und setzt die Kernziele — bei neuen Papieren wie beim Nachreichen.
- **Änderung an einem der Felder** braucht Hans' ausdrückliche Abnahme — Kernziele und Ziel-Karten-Felder sind seine Absicht, bei mehrdeutiger Absicht ist das ein Klärungsfall — und wird unter „⚠ SCOPE-ÄNDERUNG“ markiert (`regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md`).
- **Durchsetzung:** Geprüft wird die **Präsenz** (nie der Inhalt). `papier_check --gate` Check D meldet eine fehlende Ziel-Karte an geänderten Bauplänen in `docs/vorhaben/`, die es auf `main` noch nicht gibt; das prüft nur neue Baupläne, Konzepte nicht. In ks-bau meldet der weiche Haken Funde und Ausfälle sichtbar ohne Halt; `landen` ruft diese Prüfung nicht mehr. Der Bau-Graph prüft beim Plan-Schreiben Baupläne und Bestands-Konzepte (`zielfaden_tor_defekte`, `scripts/gate_vorflug.py`, mit Altbestand-Ausnahme) und bricht bei fehlender Ziel-Karte vor der Kontra-Prüfung ab (`scripts/graph_prototype_w_graph2.py`). Der Graph ist der erste Weg, nicht Pflicht (`AGENTS.md`, Skript-Kette): wer auf dem Ticket-Weg von Hand plant, hat für Konzepte kein Werkzeug, das die Präsenz prüft. **Altbestand:** Docs, die es auf `main` schon gibt, sind ausgenommen. Beginnt an ihnen substanzielle Plan-Arbeit, wird die Ziel-Karte vorher nachgereicht (`WFB-TREUE-01`, Geltung); reine Stand-Pflege löst nichts aus. Vorlage: `python scripts/gate_vorflug.py skelett --doc-typ hauptplan|bauplan|wellenbauplan --ziel <pfad> --uebersicht <vorhandene-übersichtsdatei>` bzw. `regeln/vorlage_bauplan_header.md`. `--uebersicht` nennt die konkrete Übersicht des Aufrufers (absolut oder CWD-relativ) und ist optional (`scripts/gate_vorflug.py:1913-1932`: ohne Angabe gilt der Rücklink auf `RENOVATION_PLAN.md`). Unter `docs/vorhaben/` kann die Angabe entfallen: In der Tiefe `docs/vorhaben/<bereich>/<nr>-<name>/` führt der Rücklink auf `docs/vorhaben/RENOVATION_PLAN.md` (relativ `../../RENOVATION_PLAN.md`), in der Tiefe `docs/vorhaben/<typ>/` bleibt er `../RENOVATION_PLAN.md`.

Ein Prüftermin hält kein Ticket offen, wenn die Schließ-Gegenprobe seinen Marker nach den E2-Bedingungen freigibt; dann trägt ihn die Routine `prueftermin`, Abnahme als Zeile `**Ziel-Abnahme:**` im Plan.

## Abgenommene Beispiele — Form des Blocks

Ort ist der Abschnitt `### Beispiele zur Abnahme` des Wellen-Bauplans bzw. das Feld **Beispiele zur Abnahme** der Karte im Hauptplan — keine eigene Datei-Art. Ein Block hat diese Reihenfolge:
1. die nummerierten Beispiel-Zeilen („**Gegeben** … **wenn** … **dann** …"), mindestens zwei; mehr als drei sind ein Hinweis, kein Fehler;
2. nur bei ausführbaren Beispielen je Beispiel-Test-Datei eine Zeile `**Test:** <pfad> · Prüfziffer <12 Zeichen>`; `<pfad>` ist relativ zum Ticket-Repo, absolut oder, für eine Datei eines Fremd-Projekts, `<Projekt>:<relativer Pfad>`;
3. zuletzt `**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Prüfziffer <12 Zeichen>`; steht die Halte-Tafel-Zeile `beispiele` auf `semi`/`aus`, stattdessen die Sitzungs-Zeile `**Abnahme:** Sitzung <JJJJ-MM-TT> · Halte-Tafel beispiele=<semi|aus> · Zeile <Kommentar-Nr> · Prüfziffer <12 Zeichen>`, bei `semi` mit dem Zusatz ` · vorläufig` am Ende.

- **Ohne Abnahme-Zeile sind es Entwürfe.**
- **Sitzungs-Zeile:** Bei `semi`/`aus` schreibt die Sitzung auch die Protokoll-Zeile (`halte_tafel.py protokoll`, `beispiele`); `<Kommentar-Nr>` ist deren Kommentar. Punkt 19 des `brief_preflight.py self-check` (`WFB-PRE-07c`) prüft Form und Prüfziffer, nicht die Tafel-Stellung zum Zeitpunkt.
- **Was ein Beispiel ist:** zuerst Text. Lässt es sich ausführen, schreibt ein Subagent, der nicht der Bauer der Welle ist, vor dem Bau einen Test dazu — in einer eigenen Datei je Welle, nicht in einer gemischten Test-Datei. Lässt es sich nicht ausführen, prüft es der Prüfer nach dem Bau von Hand; welche Beispiele nach welchem Bau-Schritt geprüft werden, regelt die Phase AUDIT-TOR (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`).
- **Prüfziffer:** die ersten 12 Zeichen eines SHA-256, Zeilenenden normalisiert, Leerraum am Zeilenende entfernt. Die Ziffer einer Test-Zeile rechnet über den Inhalt der Test-Datei in der Fassung, die zur Abnahme galt. Für einen Block, den das Landen-Ticket nicht geschrieben hat, gilt als diese Fassung genau eine: der Stand der Datei auf `main` am Abnahmetag (letzter Hauptlinien-Commit bis `<Abnahme-Datum> 23:59:59`, unter dem damaligen Pfad); passt die Ziffer dazu nicht, oder gab es die Datei dann nicht, ist die Fassung von damals nicht bestimmbar und es braucht eine neue Abnahme. Die Ziffer der Abnahme-Zeile rechnet über die Beispiel-Zeilen **und** die Test-Zeilen. Gerechnet wird sie von der Lese-Funktion in `scripts/gate_vorflug.py`; der Router nennt sie Hans mit der Vorlage, die Zeilen trägt ein Helfer von Hand ein (Papier-Nachzug aus feststehendem Ergebnis, Kern `AGENTS.md` §„Papier läuft beständig im Hintergrund mit“; der Router erzeugt nichts, `:80`).
- **Fremd-Projekt:** Bei `<Projekt>:<relativer Pfad>` gilt zuerst das Werkstück des laufenden Tickets, wenn es die Datei hat. Fehlt sie dort, aber Git kennt sie im Werkstück (Stand, Index, Zweig-Basis) oder der Zweig hat sie gelöscht, ist sie im Ticket gelöscht und das ist rot; die Grundkopie hilft dann nicht. Kennt Git sie dort nie, gilt die Grundkopie `_haupt` des Projekts, und nur wenn sie auf dem Stand von `origin/main` ist (lokal und auf dem Server); sonst ist es rot, mit dem Nachzieh-Befehl im Text. Ist ein Stand nicht lesbar, ist es ebenfalls rot. Gelesen wird von `scripts/gate_vorflug.py` (`beispiel_test_ort`), nur lesend, ohne Nachziehen; die Zeile nennt keine Ticket-Nummer, Text und Ziffer bleiben über alle Orte gleich. Fehlt die Datei an beiden Orten, ist das eine Abweichung, nie ein Grün. Ein Projektname hat mindestens zwei Zeichen; ein Pfadteil mit einem `..`-Segment oder mit Laufwerk (`C:/…`) wird abgelehnt. Beginnt der Rest mit `/` oder `\`, gilt die Zeile gar nicht als Projekt-Form und bleibt unverändert wie eine gewöhnliche Pfadangabe.
- **Wer schreibt, wer nimmt ab:** ein Planer-Subagent entwirft die Beispiele, der Router legt sie vor; bei `beispiele` `an` nimmt Hans ab, bei `semi`/`aus` die Sitzung mit der Sitzungs-Zeile. Der Bauer schreibt sie nicht und ändert sie nicht.
- **Nach der Abnahme:** Hans nimmt die Beispiele einmal mit dem Plan ab. Die Abnahme bleibt an die Fassung gebunden, für die sie gegeben wurde (Datum und Prüfziffer der Zeile). Lässt sich diese Fassung nach der Regel „Stand von `main` am Abnahmetag“ bestimmen und passt die Ziffer dazu, entwertet ein späterer Test in einem anderen Ticket sie nicht rückwirkend. Lässt sie sich nicht bestimmen (Ziffer passt nicht zu diesem Stand, etwa weil sie nachgezogen wurde oder der Test am Abnahmetag später noch geändert wurde), braucht es eine neue Abnahme, sobald ein Ticket den Plan anfasst. Änderungen an Beispiel-Zeilen, Test-Zeilen oder einer Beispiel-Test-Datei im selben Ticket ohne Bedeutungswechsel (etwa ein berichtigter Tippfehler) entscheidet das Set; ändert sich die Bedeutung, braucht es Hans' neue Abnahme in dem Ticket, das sie bringt.
- **Geltung, Geltungsbeginn und Ablauf:** Phase PREFLIGHT, `WFB-BEISPIELE-01` (`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md`).

## Abnahme-Block — maschinenlesbare Abnahme-Kriterien im Bauplan

- **Geltung und Auslöser:** Baupläne (`BAUPLAN_*.md`) unter `docs/vorhaben/`. Damit Abnahme-Kriterien maschinenlesbar vorliegen, trägt im Regelfall jeder neue Bauplan den Block und jeder vorhandene, sobald er bearbeitet wird — gezählt ab dem Tag nach dem Stichtag 2026-10-08. Unberührte Baupläne werden nicht nachgerüstet; Konzepte und andere Doc-Typen tragen keinen Block.
- **Ort:** unter der Abnahme-Überschrift des Plans bzw. der Karte (etwa `## Abnahme`, `### <Etappe> — Abnahme`), **zusätzlich** zum Abnahme-Text. Der Text bleibt; der Block ersetzt ihn nicht.
- **Form:** ein Code-Zaun auf oberster Ebene mit der Info-Zeichenkette `abnahme`. Darin je Kriterium ein Datensatz aus `feld: wert`-Zeilen, Datensätze durch eine Leerzeile getrennt. Feldnamen sowie die Werte von `art` und `zustand` stehen in ASCII ohne Umlaut (Maschinen-Vertrag); alle übrigen Werte (`id`, `sagt`, `nachweis`, `grund`, `etappe`) sind freier Text in normalem Deutsch.
  - Pflichtfelder: `id` · `sagt` (das Kriterium in einem Satz) · `art` · `nachweis` (Befehl, Fundstelle oder Beschreibung der Probe) · `zustand`. Optional: `etappe`.
  - `art`: `befehl` (ein Kommando sagt grün/rot) · `messung` (eine Zahl mit Einheit, vorher/nachher) · `fundstelle` (eine Stelle im Bestand zeigt etwas oder zeigt es nicht) · `gegenprobe` (ohne den Fix wird es rot) · `handprobe` (ein Mensch sieht es an, kein Kommando möglich) · `nicht-herstellbar` (es gibt kein prüfbares Kriterium, das wird ausgewiesen).
  - `zustand`: `offen` (noch nicht nachgewiesen) · `erfuellt` (nachgewiesen) · `nicht-herstellbar` (ausgewiesen, nicht geprüft) · `entfallen` (vom Bau überholt oder durch einen neuen Datensatz ersetzt).
  - `grund` steht bei `art: nicht-herstellbar`, `zustand: nicht-herstellbar` und `zustand: entfallen`, weil die Ausweisung sonst nicht nachvollziehbar ist (Check 25 meldet einen fehlenden `grund`).
- **Nicht herstellbar:** Ein Kriterium, das sich ehrlich nicht herstellen lässt, steht ausdrücklich so da, mit `grund`. Damit es nicht als Nachweis gelesen wird, wird es nicht `erfuellt` gesetzt. Wird es später prüfbar, kommt ein neuer Datensatz mit anderer `art`; der alte wird `entfallen` mit `grund`.
- **Beispiele** tragen die Info-Zeichenkette `abnahme-beispiel` oder stehen in einem äußeren Zaun und zählen nicht als Block. Alle echten `abnahme`-Blöcke eines Plans zählen, nicht nur der letzte.
- **Durchsetzung:** `scripts/hygiene_checks.py` Check 25 „Abnahme-Block" meldet gelb (i) jeden Form-Mangel eines vorhandenen Blocks — Pflichtfeld fehlt, unbekannter `art`- oder `zustand`-Wert, `grund` fehlt — und (ii) einen fehlenden Block bei einem Bauplan, den ein Commit nach dem Stichtag berührt hat (jede Änderung, auch Stand-Pflege); ist die Wurzel kein Git-Stand, steht für (ii) sichtbar „nicht prüfbar“ da. Er blockiert weder Start noch Landen einer Ticket-Sitzung. Geprüft wird die Form, nicht der Ort und nicht die Güte der Kriterien. Leser: `abnahme_form_maengel` in `scripts/gate_vorflug.py`.
- **Abgrenzung:** Der Abnahme-Block ist weder die Zeile `**Ziel-Abnahme:**` der Hans-Übersicht (Check 24, eine Zeile je Plan) noch der Abschnitt „Beispiele zur Abnahme“ (abgenommene Beispiele, Block oben).

````
```abnahme
id: A1
sagt: Check 25 läuft im Hygiene-Lauf und endet mit Exit 0, auch mit Befunden.
art: befehl
nachweis: python scripts/hygiene_checks.py --checks 25
zustand: offen

id: A2
sagt: Die Rollen-Ansage lässt Fälle dieser Klasse in den nächsten Läufen verschwinden.
art: nicht-herstellbar
grund: Ein Vorher-Nachher auf Kommando ist nicht herstellbar; der Effekt zeigt sich nur im Feld über mehrere Läufe.
nachweis: docs/befunde/MEMO_Pruefer-Ausfaelle.md - die Ausfall-Reihe ist der Messstand
zustand: nicht-herstellbar
```
````

## Vision-Anker — im Bauplan (und in Bestands-Konzepten) (Teil der Hans-Ebene, Laien-Sprache)

Im Regelfall trägt jeder `BAUPLAN_*.md` (und jedes Bestands-`KONZEPT_*.md`) einen **Vision-Anker**, damit Hans Idee und Zusammenhang sofort sieht, bevor er in Details geht. Er hat zwei Teile:
1. **Vision in Schritten** — was geplant ist und was die Idee ist, als kurze nummerierte Schritte (kein Fließtext-Block).
2. **Visuelle Karte (zusätzlich)** — ein Diagramm, das zeigt, *wie die Dinge verbunden sind* (Akteure / Bausteine / Datenfluss / Abhängigkeits-Kette). **Default-Form = gerendertes Diagramm** (SVG-Datei neben dem Doc, per `![…](datei.svg)` eingebunden; die SVG trägt einen self-contained `<style>`-Block). ASCII ist der erlaubte **Schnell-Fallback** (Viewer ohne SVG / Wegwerf-Skizze). Der **Hauptplan** (stabil) trägt die volle Karte, bei einem Bestands-**KONZEPT** bleibt sie dort; im **Wellen-Bauplan** zeigt die Karte nur das *stabile Gerüst*, NICHT den Wellen-Stand (sonst veraltet sie jede Welle).
   - **Pflege hat Vorrang:** Damit die Karte nicht veraltet, wird sie bei einer Änderung des Grundgerüsts — auch wenn selten — im Regelfall mitgepflegt oder neu erzeugt, auch wenn das Zeit kostet. Eine veraltete hübsche Karte ist schlimmer als gar keine.

**Im Wellen-Bauplan** genügt unter der Vision-Überschrift der Verweis auf den Vision-Anker des Hauptplans plus ein bis drei Sätze, was diese Welle daran ändert; Schritte und Karte stehen im Hauptplan. Platzierung: NACH Status + Tabelle, VOR Problem/Pattern bzw. Ebene A/B.

## Referenz-Doc

`REFERENZ_*.md`: dauerhaftes Nachschlagewissen — Verträge, Landkarten, Typ-/Ordner-Regeln, CLI-Betriebswissen. **Altert nicht:** die Status-Zeile nennt die Gültigkeit, **kein Datum**; die 14-Tage-Stand-Frist gilt hier ausdrücklich **nicht** (in `docs/vorhaben/` typ-basiert durchgesetzt, nicht per Namensliste). Kein Vision-Anker, keine Wellen-Tabelle — eine Referenz beschreibt einen Zustand, keinen Vorgang. Sie entsteht meist, indem Dauerwissen aus einem archivreifen Konzept/Bauplan **herausgelöst** wird, damit es mit dem Archivieren nicht verloren geht (Ablauf: Referenz-Ernte, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ideen_lebenszyklus_referenz_ernte_2026-11-15_ticket-1978.md`).

Abweichung vom Regelfall der Hinweis-Teile (Abnahme-Block, Vision-Anker, Referenz-Doc) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).

**Herkunft (ungeprüfte Praxis, 2026-11-15):** Datum aus dem Dateinamen; erste Aufnahme unter diesem Namen `afcc2b36e0` (2026-11-15). Abgelöst am 2026-12-01, Grund: `scripts/gate_vorflug.py:1913-1932` kennt keine Pflicht für `--uebersicht` (Ziel `plan/bauplaene` gibt es im Repo nicht; ohne Angabe gilt `RENOVATION_PLAN.md` über `papier_pfade.rueck_link_ziel`); alter Wortlaut: „bei Zielen unter `plan/bauplaene` Pflicht, sonst Exit 2 vor dem Schreiben“. Ergänzt (Ausnahme (e), Zeiger): „des `brief_preflight.py self-check` (`WFB-PRE-07c`)“ nach „Punkt 19“.
Abgelöst am 2026-12-02 (W8), Grund: Zuständigkeit: Der Kern sagt „Der Router erzeugt nichts“ (`sed -n 80p AGENTS.md`) und gibt Stand-Nachzug an einen Helfer (`sed -n 83p AGENTS.md`); der Satz ließ den Router die Zeilen eintragen (Ermessen des Sets, offen ausgewiesen im Stapel-Bericht); alter Wortlaut (Stand `origin/main`, vollständig): „**Prüfziffer:** die ersten 12 Zeichen eines SHA-256, Zeilenenden normalisiert, Leerraum am Zeilenende entfernt. Die Ziffer einer Test-Zeile rechnet über den Inhalt der Test-Datei in der Fassung, die zur Abnahme galt. Für einen Block, den das Landen-Ticket nicht geschrieben hat, gilt als diese Fassung genau eine: der Stand der Datei auf `main` am Abnahmetag (letzter Hauptlinien-Commit bis `<Abnahme-Datum> 23:59:59`, unter dem damaligen Pfad); passt die Ziffer dazu nicht, oder gab es die Datei dann nicht, ist die Fassung von damals nicht bestimmbar und es braucht eine neue Abnahme. Die Ziffer der Abnahme-Zeile rechnet über die Beispiel-Zeilen **und** die Test-Zeilen. Gerechnet wird sie von der Lese-Funktion in `scripts/gate_vorflug.py`; der Router nennt sie Hans mit der Vorlage und trägt die Zeilen von Hand ein.“
Abgelöst am 2026-12-30 (#6065, W13-C2), Grund: Hans' Ja zu a, Formfunde und Ausfälle melden in ks-bau sichtbar; alter Wortlaut: „Beim Landen hält `ticket_sitzung.py landen` an, wenn ein geänderter Bauplan in `docs/vorhaben/`, den es auf `main` noch nicht gibt, keine Ziel-Karte trägt (`papier_check --gate` Check D); das prüft nur neue Baupläne, Konzepte nicht.“
