---
name: Initiative-Filter VOR Tech-Detail bei jedem Bauschritt
description: Bei Welle-Aufteilung, Wellen-Reihenfolge, Bauplan-Struktur, Sub-Brief und Konzept-Patch zuerst gegen Hans-Direktive prüfen. Tech-Detail verbirgt Konzept-Drift, Hans bemerkt es erst spät — systemisches Router-Problem.
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---
Bei jedem Bauschritt — Welle-Aufteilung, Wellen-Reihenfolge, Bauplan-Struktur, Sub-Brief, Konzept-Patch, Sub-Befund-Konsolidierung, Wellen-Bilanz — gilt diese Reihenfolge: **(1) Hans-Direktiven der Initiative auflisten, (2) Prio-Gewichtung anwenden („sekundär" / „geparkt" / „top-prio" / „bleibt"), (3) erst dann Tech-Detail bauen**. Wenn Tech-Detail zuerst kommt, verschwinden Hans-Direktiven hinter Anschluss-Logik die in sich konsistent klingt — und Konzept-Drift wird unsichtbar bis zu spät.

**Pflicht-Selbstcheck VOR jedem Hans-Output** (Bauplan, Welle-Plan, Sub-Brief, Konzept-Patch-Vorschlag, Wellen-Reihenfolge):
1. Welche Hans-Direktiven sind in dieser Initiative bisher ausgesprochen worden? (Liste, 2-5 Stichpunkte, Hans-Wortlaut wenn möglich)
2. Welche Direktive hat „Top-Prio" / „bleibt geparkt" / „sekundär" / „erste Priorität"-Marker?
3. Spiegelt meine Reihenfolge / Aufteilung / Substanz diese Prio-Gewichtung **explizit** wider — oder steht das geparkte Thema in meiner Top-Position weil das Konzept-Doc-Phasen-Schema das so vorsah?
4. Wenn nein: nochmal sortieren, **vor** dem Hans-Output.

**Anti-Pattern:** Konzept-Phasen-Schema (Phase A → B → C, oder ähnlich) unkritisch als Bau-Reihenfolge übernehmen. Phasen im Konzept-Doc sind Bau-Schichten-Logik (was-baut-auf-was), NICHT Hans-Prio-Reihenfolge. Wenn Hans „X ist sekundär" sagt, gehört X nicht in die erste Bauwelle, egal was die Konzept-Phasen-Reihenfolge sagt.

**Anti-Pattern 2:** Tech-Sprache vorschalten („Schema-Erweiterung in <datei>:<zeile>, dann State-Klasse in <datei>:<zeile>...") — Hans liest das, nickt die Anschluss-Logik ab, und merkt erst Tage später dass die Top-Welle eigentlich das geparkte Thema war. AGENTS.md P0 „Laien-Sprache zuerst“ ist genau dafür der Mechanismus — Laien-Sprache deckt Drift auf, Tech-Sprache verbirgt sie.

**Anti-Pattern 3 (Wurzelziel-Verengung durch Pre-Welle-Artefakt):** Ein vorhandener Prüfer-Output oder ausgearbeiteter Bauplan beweist nicht, dass das Ziel stimmt; er kann das Konzept-Wurzelziel verengt haben. Bei jedem Welle-Start vor Brief-Build, Pre-Welle und Hans-Präsentation Vision-§ und verankerte Hans-Direktiven im Volltext gegen den geplanten Scope abgleichen. Der Abgleich gehört in den Hans-Output. Ein eventueller Mechanik-Ausbau wird nur über ein offenes Ticket und betroffene Dateien zugewiesen.

**Why:** Tech-Detail zuerst verbirgt Konzept-Drift; Hans bemerkt sie meist zu spät, das Problem ist systemisch beim Router.

**How to apply:** Bei JEDEM Bau-/Plan-/Brief-Schritt der zu Hans geht, vorher 4-Schritt-Check durchlaufen. Wenn der Check zeigt dass das geparkte Thema in Top-Position steht: STOP, neu sortieren, dann erst Hans (Selbstkorrektur, kein Halt der Halte-Liste, Kern `AGENTS.md:14`). Verwandt zu — aber breiter als — `feedback_sub_konsolidierung_initiative_filter` (Sub-Befund-Spezialfall), `feedback_zwei_ebenen_immer_im_hauptchat` (Laien-Sprache als Drift-Aufdecker), `feedback_gross_zu_klein` (Architektur-Reihenfolge). Diese Memory ist die Generalisierung über alle Router-Bauschritte.

**Herkunft (Entscheidung mit Begründung, 2026-05-19):**
Hans-Wortlaut 2026-05-19 (Why-Zeile der Regel). Zwei dokumentierte Vorfälle am selben Tag:

- **V1 (Vier-Sub-Konsolidierung WR-Konzept):** Router aggregierte 9 Befunde, 5 davon WR-Mechanik/Bibel-Schraube trotz Hans-Direktive „bleibt geparkt". Hans-Rüge: „Wir müssen hier mal über prios reden... Nicht jeder Punkt hat den gleichen Wert." → Spezialfall-Memory `feedback_sub_konsolidierung_initiative_filter`.
- **V2 (Bauplan WR-Initiative, 30 Minuten später):** Bauplan-Sub baut Phase A (Bibel-Erweiterung) als erste 3 Wellen, obwohl Hans 30 Minuten vorher gesagt hatte „Bibel ist sekundär und bleibt geparkt". Router übernahm unkritisch das Konzept-Phasen-Schema. Hans bemerkte es erst beim Laien-Tabellen-Output („vier neue Schubladen im Aktenschrank" als 1. Welle).
Alter Wortlaut der Why-Zeile (stand im Regelteil, W6-E3b 2026-11-30 hierher verschoben):
**Why:** Hans-Wortlaut: „Schon so oft das Problem, dass du dich im klein klein verlierst und wir am Ende nur Murks bauen. Das ist ein systemisches Problem, was schon lange existiert. Durch das technische bemerke ich das meist erst zu spät."
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Beispiel und Fall, Ausnahme (c); `production_bible.py` und `creative_discussion.py` gibt es im Repo nicht, `git ls-files` 0): „Schema-Erweiterung in production_bible.py:43, dann State-Klasse in creative_discussion.py:105...“ · „, nicht pauschal Set-D“.
