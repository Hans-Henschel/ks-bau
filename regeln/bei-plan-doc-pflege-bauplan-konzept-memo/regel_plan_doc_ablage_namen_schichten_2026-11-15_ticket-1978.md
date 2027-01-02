---
name: Plan-Doc — Ablage, Namen, Plan-Form, Schichten, Entscheid-Akte
description: "[P1] Vier Doc-Typen (Konzept, Bauplan, Memo, Referenz) mit Ort und Namen, Plan-Form, Schicht 1 / Ebene A / B, Navigationszeile, Zell-Disziplin, ADR-Form."
metadata:
  type: regel
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P1
maschinell geprüft: ""
---

# Plan-Doc: Ablage, Namen, Plan-Form, Schichten, Entscheid-Akte

Ab Welle W4 (#3191) entsteht kein neues Konzept mehr: Ziel-Karte, Nicht-Ziel, Alternativen/Entscheid und Abnahme stehen im Hauptplan; bestehende `KONZEPT_*.md` bleiben liegen und werden gelesen. Bestehende Konzepte und Baupläne werden als getrennte Dokumente geführt, plus eine Memo-Wartestube für offene Klärungs-Punkte; sonst kollidiert das Konzept mit Tech-Details und wird unleserlich. Dauerhaftes Nachschlagewissen gehört in ein eigenes Referenz-Doc (4. Typ); so kann die Initiative archiviert werden, ohne ihr weiterhin gültiges Wissen zu verlieren. Kein Welle-Bau ohne Bauplan.

## Ablage und Ort-Prüfung

Plan-Papier (Konzept, Bauplan, Memo) liegt in einem Ordner je Vorhaben: `docs/vorhaben/<bereich>/<nr>-<name>/`. `<bereich>` ist `bau-system` oder der Produktname (Marke `projekt:<name>`; Ausnahme: `projekt:ks-bau` bleibt `bau-system`, Konstante `PROJEKT_BEREICH` in `scripts/papier_pfade.py`); eine Initiative mit Unter-Tickets hat einen Ordner unter der Nummer ihres Initiative-Tickets, ihre Wellen-Dateien liegen darin. Der Papier-Typ steht im Dateinamen (`KONZEPT_*`, `BAUPLAN_*`, `MEMO_*`), nicht im Ordner. Ein Ordner entsteht nur, wenn ein Ticket Plan-Papier hat. Dauerwissen (`REFERENZ_*.md`) liegt in `docs/referenz/`, Messreihen in `docs/belege/<messreihe>/`, abgeschlossene Papiere im einen Archiv `_archive/`, Wegwerf-Ausgaben in `_runtime/` (Wurzel, nicht in Git). Flach in `docs/vorhaben/` stehen nur `RENOVATION_PLAN.md` und `RENOVATION_ARCHIV.md`; jedes andere Papier dort meldet das Werkzeug laut. Übersicht: das Ticket; `docs/vorhaben/RENOVATION_PLAN.md` ist eingefroren und nur noch Ziel der Rück-Links alter Pläne. Im Repo-Root liegt `AGENTS.md` als Plan-Anker.

**Ort-Prüfung:** Ordner-Tiefe und Namensformen: `docs/vorhaben/referenz/REFERENZ_Doc-Typen-und-Ordner.md`; die maschinelle Klassifikation liegt **allein** in `scripts/papier_pfade.py`. Ein Papier am falschen Ort meldet das Werkzeug laut mit Datei; `papier_check --gate` endet dann mit Exit ≠ 0, und `ticket_sitzung landen` hält an (Form-Halt wie die fehlende Ziel-Karte). Pfade unter `plan/` und die alten Ordner `docs/vorhaben/<typ>/` gelten nicht als aktiv (`scripts/papier_pfade.py`).

**Plan-Doc-Hausordnung:** `regeln/plan_doc_hausordnung.md` ist das verbindliche Regelwerk für alle Plan-Doc-Typen. Damit sie synchron bleibt, wird bei einem Edit an `AGENTS.md`, einem Skill-Body oder einer Memory-Datei im Regelfall geprüft, ob die Hausordnung noch passt.

## Namenskonvention pro Initiative

```
KONZEPT_<Initiative>.md    Vision + Pattern + Welt-Bild (Hans-lesbar) — Bestand, keine neuen
BAUPLAN_<Initiative>.md    Hauptplan: Wellen + Reihenfolge (Ebene A Hans + Ebene B Tech)
BAUPLAN_<Initiative>_<Welle>.md   Wellen-Bauplan: eigener Bauplan einer großen Welle (Prüf-Dokument)
MEMO_<Initiative>.md       offene Klärungs-Punkte vor Konzept-Update
REFERENZ_<Thema>.md        dauerhaftes Nachschlagewissen (altert nicht)
```

**Konzept-Doc** (`KONZEPT_*.md`) — **Bestand (keine neuen):** Vision · Problem · mentales Modell · Welten/Räume/Akteure · Pattern-Beschreibungen · offene Fragen. Schicht-Hinweis pro Pattern nur grob („Backend-Tool" / „Frontend-Komponente" / „Persona-Edit"). Stabil, selten gepflegt.

**Technische Belege im Konzept — bauplan-abhängig konditional:** Die Zuordnung zum gültigen Bauplan bestimmt, ob technische Belege im Konzept stehen dürfen.
- **Was zählt als Beleg:** die kanonische Marker-Menge des Wächters (`TECH_MARKERS`: Datei-Pfade, Zeilen-Refs, Reissleinen, Commit-SHAs, „Klasse N", Codex-Prozess-Marker) — EINE Quelle für Wächter (`hygiene_checks.py` Check 17) und die Docwacht-Regel R12 (`scripts/docwacht_bauplan_waechter.py`). Geltungsbereich und Ausnahmen (z. B. reine ASCII-Diagramme/Codeblöcke) legt `hygiene_checks.hans_ebene_befunde` fest, identisch von beiden genutzt.
- **Zuordnung:** `KONZEPT_<slug>.md` ↔ `BAUPLAN_<slug>.md` (gleicher Slug, im selben Vorhaben-Ordner, **nicht** in `_archive/`).
- **Modus:**
  - **Genau ein gültiger, nicht-archivierter Bauplan** (mit Hans-Übersicht-Gerüst, kein Skelett/leer/Parse-Fehler) → **STRENG + Umzug:** Belege gehören im Regelfall in dessen Ebene B, damit das Konzept lesbar bleibt; im Konzept bleibt nur ein grober Verweis, der **selbst keinen** Pfad / keine Zeile / keinen Dateinamen / keinen Marker enthält.
  - **Unzweifelhaft kein Bauplan** → **DULDUNG:** Belege im Konzept geduldet (frühe Recon-Phase). Endet **automatisch**, sobald ein gültiger Bauplan existiert.
  - **Alles andere** (mehrere / kaputt / unklare Zuordnung / Parse-Fehler) → **STRENG (fail-closed);** Abhilfe im Regelfall: **genau einen gültigen Bauplan herstellen und danach** in dessen Ebene B umziehen, damit der Umzug ein eindeutiges Ziel hat.
- **Durchsetzung nur weich:** Auf dem Ticket-Weg blockt kein Tor eine Arbeit, die ein STRENG-Konzept als Plan-Doc führt. Wächter Check 17 meldet STRENG-Konzept-Marker fortlaufend; beim Landen meldet die Docwacht-Regel R12 sie in geänderten Bauplänen als Hinweis, ohne anzuhalten.
- **Fail-closed umfassend:** jede Unsicherheit (Zuordnung / Modus / Status / Pfad / Parse / Mehrdeutigkeit) → **STRENG**, damit keine stille Duldung entsteht.

## Plan-Form — der Vertrag

Kopier-Quelle: `regeln/vorlage_bauplan_header.md`; Gerüst: `python scripts/gate_vorflug.py skelett` (Wellen-Bauplan mit `--hauptplan` und `--kernziele`). Der Plan sagt, was gilt, und führt den Stand der Wellen; den Verlauf tragen git und der PR-Text, den Status eines Tickets das Issue.

- **Hauptplan** (`BAUPLAN_<Initiative>.md`, eine je Initiative, die einzige Quelle für Wellen und Stand; das Konzept bleibt ein eigenes Dokument; wo ein Konzept besteht, trägt es die Ziel-Karte und der Hauptplan deren Kopie, den Fall ohne Konzept regelt `regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md` §Ziel-Karte). Reihenfolge: Rück-Link · 🧭-Navigationszeile · Titel · **eine** Kopfzeile (`**Stand:**`, dazu `**Ticket:** #<n>`, das Initiative-Ticket) · „Was die Initiative tut“ · **eine** Wellen-Tabelle · Legende · Als Nächstes · Bei Dir · Zuletzt geändert · Ziel-Abnahme · Ziel-Karte (Kernziele im Wortlaut, Feld „Nicht-Ziele“) · Vision-Anker (Schritte + Karte) · Ebene A (je erledigter Welle eine Ergebnis-Zeile, je offener kleiner Welle eine Karte mit Feld „Beispiele zur Abnahme“) · Ebene B (Technik zu offenen kleinen Wellen; `## Fremdlösung`); Prüf-Ergebnisse gehören nicht in den Plan (`## Prüfspur am Ticket`). Ein eigener Wellen-Bauplan braucht keine Hauptplan-Zeile, unabhängig davon, ob der Hauptplan eingefroren ist. Eine vorhandene Zeile mit Link ist zulässig, höchstens eine je Wellen-Plan; der Rück-Link im Wellen-Plan steht im Regelfall, damit die Navigation zum Hauptplan trägt. **Gehört nicht hinein:** Inhalt in der Kopfzeile, handgezählte Stände, „überholt“-Vermerke, alte Fassungen, Berichte fertiger Wellen, Unterpunkte einer Welle mit eigenem Wellen-Bauplan, eine abgehakte Checkliste, ein Abschnitt „Zuordnung Kernziel → Welle“ (das Kernziel ist ein Feld am Welle-Ticket), eine zweite Ziel-Karte, eine Akte.
- **Wellen-Bauplan** (`BAUPLAN_<Initiative>_<Welle>.md`) — nur, wo eine Welle eigenes Design-Detail braucht (Prüf-Schwelle `WFB-PLAN-01` Regel 1, `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`, oder Etappen mit eigener `notwendigkeit`); Wellen ohne Etappen bleiben Karten im Hauptplan. Gleiche Form in klein: Kopf (mit `**Hauptplan:**`) · „Was die Welle tut“ · Tabelle mit den Etappen der Welle (je Etappe eine Zeile mit `notwendigkeit` und Status; keine Entscheid-Zeilen) · Legende · Kurzfelder · Ziel-Abnahme-Zeile (`nicht erhoben · Grund: wird im Hauptplan geführt`) · Ziel-Karte als Verweis · Vision als Verweis · offene Entscheidungen · Karte der Welle · Beispiele zur Abnahme · Technik. Er ist das Dokument, das die Prüfer bekommen. Das Etappen-Ticket trägt Task-Liste und Link, nicht das Detail. **Erkennung:** die Kopfzeile trägt `**Hauptplan:**` mit Link auf einen vorhandenen `BAUPLAN_*.md`. Die Verweis-Form gilt nur, wenn dieser Hauptplan die volle Form selbst trägt (Ziel-Karte, Vision-Schritte, Vision-Karte). **Gehört nicht hinein:** Kopie der Ziel-Karte, eigene Vision-Schritte und -Karte, andere Wellen.
- **`notwendigkeit`** (`muss`/`soll`/`kann`, `SYS-TRIAGE-01`) bleibt Pflicht je Etappe: in der Wellen-Tabelle (Spalte `notwendigkeit`) des Haupt- und Wellen-Bauplans und als Feld am Etappen-Ticket. Zuordnung nach Kern: `muss` → bauen · `soll` → parken mit Trigger (Park-Form) · `kann` → verworfen, nur mit klarem Trigger geparkt. Jede Zeile trägt eine Marke; eine fehlende ist eine sichtbare Lücke, die der Router entscheidet. Die Docwacht prüft, dass die Spalte da ist (R9, `KANON_SPALTEN` in `scripts/docwacht_bauplan_waechter.py`). Ob jede Zeile eine Marke trägt, wäre eindeutig prüfbar, setzt aber noch kein Werkzeug durch (benannte Lücke; Check 24 in `scripts/hygiene_checks.py` meldet nur die erste ungültige Zeile der ersten Wellen-Tabelle als Hinweis und lässt `—` gelten); welcher Wert stimmt, urteilt der Router.
- **Größe je Etappe:** die Größenprüfung „passt in eine Sitzung“: in Ebene B trägt jede Etappe die Zeile `**Passt in eine Sitzung:** ja/nein, Grund`; bei „nein“ schlägt der Plan eine Teilung vor oder begründet die Mehrsitzungs-Größe. Das Maß (Anhalt: Dateizahl, ob die Draft-Abnahme in die Sitzung passt) ist ⚠ BAUCH und bleibt offen ausgewiesen, es ist Richtung und kein Tor. Die Docwacht meldet eine fehlende Zeile als Hinweis (R16), hält nicht an; das Gerüst `gate_vorflug.py skelett` legt die Zeile an. *Grund:* Hans sieht die Größe, bevor das Ticket startet; späte Teilung kostet Übergaben.
- **`## Fremdlösung`:** Der Fremdlösungs-Nachweis steht im Abschnitt `## Fremdlösung`, je Kandidat eine Zeile.
- **Ziel-Abnahme:** Die Zeile `**Ziel-Abnahme:**` steht im Plan (Hauptplan: Wert und Beleg; Wellen-Bauplan: `nicht erhoben · Grund: wird im Hauptplan geführt`); `hygiene_checks` Check 24 liest sie. Den Entscheid hält die Sitzung zusätzlich als Entscheid-Kommentar am Initiative-Ticket fest.
- **Akte** (`MEMO_<Initiative>_Akte.md`) entsteht nicht mehr; vorhandene Akten bleiben unverändert, gelöscht wird nichts.
- **Bestand und Nachzug:** Alle Pläne tragen diese Form. Pläne der kurzen Zwischenform (ohne `## Hans-Übersicht`) werden per Stand-Nachzug in die Form gebracht, sofern ihr Ticket offen ist; Pläne geschlossener Tickets gehen mit der Referenz-Ernte ins Archiv. Ein neues Papier ohne Hans-Übersicht, Stand-Kopf, Legende, Kurzfelder und Ziel-Abnahme-Zeile ist ein Mangel. Den Zustand der Zeile `**Ziel-Abnahme:**` meldet `hygiene_checks` Check 24 an jedem Plan; die Docwacht hält dafür nicht an.
- **Maschinell geprüft** (Präsenz, Form und Reihenfolge, nicht Inhalt): `papier_check` Check D (Hans-Übersicht und Vision-Anker an jedem Bauplan; an neuen Papieren zusätzlich Ziel-Karte und Kopf-Feld `**Ticket:**`) und die Docwacht `scripts/docwacht_bauplan_waechter.py`: R2 Kopfzeile (Entstehungsdatum, Code-Stand, Bearbeiter, Ticket, Verweise, Geltung/Zustand; alte Köpfe bleiben lesbar) · R3 Status-Zeichen, Legende, Park-Form · R4 Reihenfolge · R5b Kurzfelder · R5c Zeile `**Ziel-Abnahme:**` · R6 Rück-Link des Wellen-Plans · R7 höchstens eine Hauptplan-Zeile je Wellen-Plan (eine fehlende Zeile ist kein Befund) · R8 Abweichung zwischen Hauptplan-Zeile und Wellen-Bauplan (die Geltung steht am Ticket); R6, R7 und R8 melden nur, ohne Halt · R9 Wellen-Tabelle · R13 Längen-Hinweise · R16 fehlende Zeile „Passt in eine Sitzung“ je offener Etappe (Hinweis, hält nicht an) · R17 Park-Datum jenseits des gemessenen Tempo-Abstands mit Vorschlagsdatum; Messfehler als „ungemessen“ (Hinweis, hält nicht an). Ein Plan ist eine Momentaufnahme seines Stands; Geltung und Zustand stehen am Ticket und im Code. Die zusätzlichen Kopf-Zellen sind kein neues Tor; R2 verlangt sie am Altbestand nicht. Die Form des Prüf-Kommentars prüft `landen` (Kopfmarke, Pflichtzeilen, offene Füllstand-Marke).

## Prüfspur am Ticket

Je Station (Kontra, Treue, Plan-Gegencheck, Audit), Plan-Fassung und Prüfung genau ein Ticket-Kommentar `KS-PRUEFUNG v1` mit Prüf-Kennung, Graph-Lauf (reine Angabe), Prüfern und Urteilen, Einwänden im Wortlaut, Antwort, Plan-Pfad, Fingerabdruck und Füllstand. Der Graph schreibt den Kontra- und den Treue-Kommentar am Ende der jeweiligen Station, den Plan-Gegencheck-Kommentar bei der Freigabe; die Antwort folgt als Nachtrag (`ticket_sitzung.py pruefung <nr> --kommentar <id>`); ohne Graph schreibt die Sitzung mit `ticket_sitzung.py pruefung`. Ein Plan wird dafür nicht geändert; scheitert das Schreiben, gibt es keinen Ersatz im Plan. Tabellen in alten Plänen bleiben unverändert. Der Rohbefund bleibt unter `_runtime/<lauf>/`.

## Verweisform — Fundstellen in bleibendem Papier

- **Form:** `<symbol>() in <datei> @ <commit>` (Klasse/Konstante: `<Name>`; Text: `„<Abschnitt>“ in <datei> @ <commit>`). Code ohne Symbol: Abschnitt (Überschrift oder Marker-Kommentar) oder Commit-Permalink. `<commit>` ist der Kurz-Hash des Stands, an dem die Stelle gelesen wurde. Die Zeile steht höchstens als Zusatz (`…in <datei>:<zeile> @ <commit>`); eine Zeile allein ist nie eine Fundstelle. Grund: Eine Zeilennummer allein führt nach Änderungen ins Leere; Symbol und Commit öffnen die damalige Stelle und führen zum Nachfolger (siehe „Lesen“).
- **Lesen:** `git show <commit>:<datei>` öffnet die damalige Stelle, `git log -S'<symbol>'` führt zum Nachfolger; bei mehrfacher Umbenennung der Kette folgen (mit jedem neuen Namen erneut `git log -S'<neuer Name>'`), bis der Name am heutigen Stand steht (`git grep -n '<Name>'` am HEAD trifft); ein alter Plan wird nie blind übernommen.
- **Geltung:** bleibendes Papier (Plan, Regel, Befund-Akte, PR-Text, Ticket-Kommentar). Historisches Papier wird nicht umgeschrieben. Ebene A bleibt frei von Verweisen (`hans_ebene_befunde()` erkennt Datei, Zeilen-Ref und Commit-SHA weiter).
- **Benannte Ausnahmen:** (1) Zeilen im vorgelegten Papier (eingebettet oder zum Lesen bereitgestellt; an der geprüften Fassung festgemacht); (2) Rohberichte und Arbeitspapiere (Späher, Auditoren, Bau-Helfer, Sichter, Erklär-Bilder, Bau-Aufträge im Ticket-Ordner `_runtime/`) am genannten Stand, solange sie nicht in bleibendes Papier übernommen werden; (3) Belege des Befund-Werkzeugs (`datei:zeile` oder Commit, Akte datiert); weist `befunde.py` eine Verweisform ab (`[befunde] ABBRUCH: …`), schreibt das Set `datei:zeile` und legt eine Reibungs-Akte an (`python scripts/befunde.py add-befund --akte ticketweg --typ R --reibung "<Abbruch-Satz>"`).

## Bauplan-Doc: drei Schichten

- **Schicht 1 — Hans-Übersicht (PFLICHT, ganz oben):** Kopfzeile `**Stand:**` STRIKT 1-zeilig: Entstehungsdatum · `**Code-Stand:**` (Programmstand beim Schreiben) · Bearbeiter (kein Besitz-Owner) · Verweise (Memo, bei Bestand Konzept; Wellen-Bauplan zusätzlich `**Hauptplan:**`) · `**Ticket:** #<n>` · `**Geltung/Zustand:** siehe [Ticket #<n>](https://github.com/Hans-Henschel/kalter-stern/issues/<n>)`; kein Verlauf, keine Klasse, keine Zone. Ein Plan ist eine Momentaufnahme seines Stands; Geltung und Zustand stehen am Ticket und im Code. Bei Widerspruch zwischen Papier und Code gilt der Code; Widerspruch melden. Gemeint ist beschreibendes Papier (Pläne, Doku, Befunde). Regeln, Kern und Halte bleiben Vorschrift: Weicht Code von ihnen ab, ist das ein Code-Fehler und wird gemeldet; der Halt gilt weiter. + Wellen-Status-Tabelle in **kanonischer Form** (feste Spaltenreihenfolge, EINE Schreibweise) + Legende + drei Kurzfelder + Ziel-Abnahme-Zeile. Park-Wellen und `kann`-Punkte bleiben **sichtbar**, in derselben Tabelle (keine eigene Park-Tabelle); im Hauptplan nur Wellen, im Wellen-Bauplan deren Etappen, keine Entscheid-Zeilen. Copy-Vorlage: `regeln/vorlage_bauplan_header.md`.
- **Kurzfelder** unter der Tabelle: **Als Nächstes · Bei Dir · Zuletzt geändert** — Als Nächstes und Zuletzt geändert je höchstens drei kurze Zeilen, ersetzt statt verlängert. Bei Dir trägt jede offene Entscheidung als eine kurze nummerierte Zeile, ohne feste Zeilenzahl; Entschiedenes verschwindet aus dem Feld und steht unten bei den Entscheiden oder in einem ADR oder PR-Text. Für eine Welle mit Wellen-Bauplan nennt der Hauptplan nur „<Welle>: n Entscheidungen offen" mit Link. Neuigkeiten gehören dorthin, nicht in die Kopfzeile. Keine handgezählten „x von y".
- **Messbare Grenzen statt „ein Bildschirm":** Kopfzeile höchstens 250 sichtbare Zeichen (Hinweis, kein Stopp) · Als Nächstes und Zuletzt geändert höchstens drei kurze Zeilen · Bei Dir eine kurze nummerierte Zeile je offener Entscheidung, ohne feste Zeilenzahl · Zelle ein Satz.

**Kanonische Schicht-1-Tabelle (feste Reihenfolge, EINE Schreibweise):**

```
| Welle | Was sie tut (in einfach) | notwendigkeit | Status |
|---|---|---|---|
```

- **`notwendigkeit`** kleingeschrieben, **ohne** Doppelpunkt. Werte: `muss` · `soll` · `kann` · `—`.
- **`Was sie tut (in einfach)`** ist Laien-Sprache, kein Tech-Vokabular.
- **`Status`**-Legende: `✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht`. Als erledigt zählt **nur** ✅; ⭕ ist ein eigener End-Zustand (Ziel nicht erreicht), gilt damit nicht als erfüllt und wird im Regelfall nicht automatisch fertig gezählt — der Kern bleibt offen, bis eine Folge-Welle ✅ trägt oder Hans entscheidet. Nicht verwenden: 🟢/🔴 (Audit-Status), 🅿️, ⬜. Wächter, Fortschritts-Rechner und Ziel-Abnahme-Melder beziehen die sechs Zeichen aus `bauplan_lookup.BAUPLAN_STATUS_MARKER`.
- **Park-Form im `Status` (bei ⏸):** `⏸ Park · Auslöser: <Wort> · Review JJJJ-MM-TT` — das `Review JJJJ-MM-TT` ist die **einzige** Datums-Angabe in einer `Status`-Zelle, damit Zellen scanbar bleiben; ein anderes Datum steht im Regelfall nicht in einer Zelle.
- **Optionale Spalte `Hängt ab von`** steht, wenn genutzt, **rechts nach `Status`**: `| Welle | Was sie tut (in einfach) | notwendigkeit | Status | Hängt ab von |`. Keine weiteren Spalten ohne Regel-Deckung.
- **Schicht 2 — Set-Koordination (OPTIONAL):** Set-eigene Detail-Tabellen (Sub-Wellen, Pre-Welle-Stand, Cross-Set-Lock-Inventar). Hans-irrelevant.
- **Schicht 3 — Ebene A + Ebene B:**
  - **Ebene A — Hans-Bauplan:** Welle-für-Welle in 2-3 Sätzen Laien-Sprache. Reihenfolge + Welt-Konsequenz.
  - **Ebene B — Tech-Bauplan:** pro Welle Files+Pfade · Klasse · Reissleine · Abhängigkeiten · bei substanzieller Plan-Arbeit Kontra (`WFB-KONTRA-01`), Treue-Prüfung (`WFB-TREUE-01`) und Plan-Gegencheck mit den freigegebenen Prüfern der Stufe (`WFB-PLAN-01`, `regel_pruef_stufe`); deren Ergebnisse stehen am Ticket (`## Prüfspur am Ticket`). **Pflicht: 1-Zeilen-Laiennotiz** pro Welle als Brücke zu Ebene A.

**Schicht-Eigentum — gilt für ALLE Plan-Doc-Typen:**
- **Schicht 1 (Hans-Übersicht) + Ebene A (Hans-Bauplan) dienen NUR Hans:** Überblick + Laien-Sprache, sonst nichts. Clean halten ist Pflicht.
- **Ebene B (+ Schicht 2) ist der Arbeitsort der Sets.** ALLES, was ein Set für den Bau braucht oder im Detail dokumentieren muss — File-Pfade, Fundstellen (Verweisform), Klasse, Reissleinen, Abhängigkeiten, Commit-SHAs, Codex-Runden, Sub-/Pre-Welle-Stände, Status-Klein-Klein — gehört dorthin. **Ausnahmslos.**
- **Verboten:** technisches Klein-Klein in Schicht 1 / Ebene A. Wer Bau-Detail in Hans' Ebene findet, verschiebt es nach Ebene B, ersatzlos aus Hans' Ebene raus.
- **Erlaubt:** Die `notwendigkeit`-Marke ist **kein** verbotenes technisches Klein-Klein, sondern eine pflichtige Schicht-1-Spalte der Hans-Übersicht (siehe kanonische Tabelle oben).
- **Warum:** Technische Details verdecken Hans' Überblick. Der Hygiene-Check meldet Bau-Detail in der Hans-Ebene (Check 17); ein Tor, das bei mitgeführten STRENG-Konzepten blockiert, gibt es auf dem Ticket-Weg nicht.

## Navigationszeile

Jedes Plan-Doc trägt direkt unter dem Link nach oben `> ⬆ **Übersicht:**` (Zeile 1; Wellen-Plan: auf den Hauptplan, Hauptplan und Einzelplan: auf das Ticket, alte Pläne: auf RENOVATION_PLAN, gültig) eine 🧭-Navigationszeile, die die Seitwärts-Navigation zwischen den Docs einer Initiative herstellt. Form wie in der Vorlage `regeln/vorlage_bauplan_header.md`: im Hauptplan

```
> 🧭 **Konzept:** [K](…) · **Memo:** [M](…)
```

im Wellen-Bauplan beginnt sie mit `> 🧭 **Hauptplan:** [BAUPLAN_<Initiative>](…)` (das liest die Docwacht, R6/R7). Dies ist die **eine** Definition der 🧭-Zeile. `**Konzept:** keines` ist zulässig und für neue Pläne der Regelfall.

## Doc-Reihenfolge oben: Status → Tabelle → Vision → Rest

Ausnahme `docs/vorhaben/RENOVATION_PLAN.md` und `RENOVATION_ARCHIV.md`: seit 2026-12-01 Ein-Zeilen-Stubs (Inhalt unter `_archive/vorhaben/`), keine Plan-Docs; die Reihenfolge-Regel gilt für Konzept/Bauplan (einen Fahrplan gibt es nicht mehr, er liegt im Archiv).

1. **Status:** EINE schmale Zeile (die Kopfzeile), nur Information. Kein Fließtext-Block, keine Historie.
2. **Tabelle zuerst:** die Status-/Wellen-Tabelle steht **über** dem Vision-Anker, gefolgt von Legende, Kurzfeldern und Ziel-Abnahme. Wer das Doc öffnet, will zuerst den Stand sehen.
3. **Vision-Anker:** direkt darunter.
4. **Rest:** Problem/Pattern (Konzept) bzw. Ebene A/B (Bauplan).

Der Doc-Wächter prüft die **Präsenz** des Vision-Ankers, nicht seine Position. Im Bauplan steht die **Ziel-Karte** direkt **nach** der Hans-Übersicht (Tabelle bleibt das Erste) und **vor** dem Vision-Anker; in einem Bestands-Konzept steht sie vor dem Vision-Anker (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md`).

**Tabellen-Zell-Disziplin:** Spalten und Inhalt der Tabellen bleiben, **nur die Zellen werden kurz**. Eine Zelle trägt ein Label oder einen Marker — **keinen Absatz, keine Wellen-Historie, keinen Ablauf**. Reihenfolge chronologisch, **ohne Datum in der Zelle**. Die Historie gehört in Ebene B des Bauplans. Eine Zelle mit drei Sätzen Verlauf zerstört die Scanbarkeit, für die die Tabelle da ist.

**Übersichts-Docs zeigen nur AKTIV & OFFEN:** Erledigtes wandert ins Archiv, nicht in eine „fertig“-Sektion der Übersicht — **Ausnahme: Bauplan-Tabellen behalten die Zeile erledigter Wellen**, dort ist die Reihenfolge die Orientierung („wo stehen wir in der Kette“). Im Hauptplan bleibt je erledigter Welle eine Ergebnis-Zeile; Karte und Bericht der erledigten Welle tragen git und PR-Text. Den Status eines Tickets trägt das Issue.

**Plan→Doc-Verweise / Archivierung:** Jedes Plan-Doc verweist auf sein(e) Ziel-/Kinder-Doc(s) bzw. seine Übersicht (Plan→Doc-Richtung). Diese Verweis-Ziele werden **aufgelöst** geprüft — nur das echte Ziel zählt, nicht der bloße Datei-Name im Text. **Bei Archivierung wird die Plan→Doc-Verlinkung im selben Schritt nachgezogen.**

## Memo-Doc und Entscheid-Akte

**Memo-Doc** (`MEMO_*.md`): Sammel-Stelle für Hans-Punkte, die Klärung brauchen, bevor sie in den Hauptplan (bei Bestands-Konzept: ins Konzept) einfließen. Router schreibt offene Fragen/Verständnis-Brücken/Architektur-Drift-Befunde im Regelfall hier rein und **nicht direkt in Hauptplan oder Konzept**, damit der Plan bis zur Klärung synchron bleibt. Pro Punkt: Hans-Wortlaut + Code-/Quellen-Verifikation + offene Frage / Vorschlag. Nach Hans-Klärung wandert der Punkt in den Hauptplan (bzw. ins Bestands-Konzept), der Memo-Eintrag wird gestrichen oder als „erledigt“ markiert. Ein Memo darf leer sein — dann ist der Plan synchron.

**Entscheid-Akte (ADR, `docs/decisions/`):** Ein Entscheid ist groß und bleibend, wenn er Architektur, einen Vertrag oder eine Regel bindet und spätere Entscheide festlegt; er wird eine Datei `docs/decisions/adr_<thema>_<nr>.md` mit Kopf `Status` · `Quelle` · `Löst ab`, dann `Kontext` · `Entscheidung` · `Konsequenzen`. Vier Sätze: 1. Eine Nummer wird im Regelfall nicht neu vergeben, damit Verweise auf eine ADR eindeutig bleiben. 2. Ein überholter Eintrag wird ersetzt, nicht gelöscht (Status „abgelöst durch <nr>“). 3. Es gibt einen Index `docs/decisions/README.md`, eine Zeile je ADR. 4. Jede ADR verlinkt ihr Ticket und ihren PR. Kleine Entscheide bleiben Entscheid-Kommentar am Ticket (`regeln/uebergabe-zwischen-ticket-sitzungen/regel_uebergabe_stand_notiz_wiederaufnahme_2026-11-15_ticket-1978.md`, Punkt „Entscheid-Kommentar“). Im Hauptplan steht in Ebene B nur die Liste der ADR-Links.

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); das gilt nur für die angewendeten Teile (Hausordnungs-Pflege, Zuordnung und Umzug technischer Belege, Hauptplan- und Wellen-Bauplan-Sätze, Größe je Etappe, „Maschinell geprüft“, Kurzfelder, Status-Legende und Park-Form, Memo-Doc, Nummern-Satz der Entscheid-Akte); `notwendigkeit`, Verweisform, Schicht-Vorgaben, „Prüfspur am Ticket“, der Satz „Kein Welle-Bau ohne Bauplan“ und die Lösch-Sätze zu Akten und ADR bleiben wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-11-25):** Alter Wortlaut der Ort-Prüfung vor dem Stand-Nachzug: „Übergang bis E5e von `BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung`: Beide Pfad-Formen gelten, die neue und die bisherige (`plan/<typ>/`, die flache Ablage direkt unter `plan/` wie `plan/BAUPLAN_*.md`, `docs/vorhaben/<typ>/`); danach macht ein Test den alten Pfad rot.“
Alter Wortlaut (W6-E3b 2026-11-30): „Der Übergang ist beendet (E5a–E5e von `BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung` erledigt 2026-11-25): Pfade unter `plan/` und die alten Ordner `docs/vorhaben/<typ>/` gelten nicht als aktiv (`scripts/papier_pfade.py`).“
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel B 41 und Ausnahme (a)): Abgelöst am 2026-12-01, Grund: gelebte Praxis (`ls docs/vorhaben/bau-system/*/KONZEPT_*.md`: 16 Konzept-Dateien neben ihren Bauplänen, auch in `docs/vorhaben/bau-system/664-sys-regelschrift-01/`) und Satz :14 („Konzept und Bauplan werden als getrennte Dokumente geführt"); alter Wortlaut der Klammer im Hauptplan-Punkt: „(…die einzige Quelle; Konzept und Hauptplan sind ein Dokument)", Nachbesserung nach Audit R1: „einzige Quelle für Ziel“ widersprach der Ziel-Karten-Regel (Konzept trägt die Karte, Hauptplan die Kopie); Audit R2: Einzel-Welle ohne Konzept führt die Karte im Plan selbst (`regel_ziel_karte…`, Aufwands-Stufe :20); Audit R3: die „entfällt“-Zeile gilt nur bei Stufe klein, deshalb nur der Zeiger ohne Paraphrase, alter Wortlaut R2: „eine Einzel-Welle ohne Konzept führt Karte oder „entfällt“-Zeile im Plan selbst“" · Sperr-Etikett und Datum „(eingefroren seit 2026-11-01, keine neuen Zeilen)" hinter `RENOVATION_PLAN.md` (die Handlung steht in der Ausnahme selbst) · Besitz-Etikett „gehören AUSSCHLIESSLICH Hans" (Regelteil: „dienen NUR Hans")
Abgelöst am 2026-12-02 (W8), Grund: Ein lebendes Fahrplan-Papier gibt es nicht (`git ls-files | grep -i fahrplan` ohne die Pfade `_archive/`, `_veraltet/` und `tests/fixtures/`: 0 Treffer; Archiv-Pfade z. B. `_archive/plan/fahrplan/CLEANUP_STAPEL.md`); alter Wortlaut: „Ausnahme `docs/vorhaben/RENOVATION_PLAN.md` und `RENOVATION_ARCHIV.md`: seit 2026-12-01 Ein-Zeilen-Stubs (Inhalt unter `_archive/vorhaben/`), keine Plan-Docs; die Reihenfolge-Regel gilt für Konzept/Bauplan/Fahrplan.“
Abgelöst am 2027-01-01 (#6065), Grund: Hans' Liste C16 trennt R6/R7/R8 von den harten Regeln; alter Wortlaut: „R6 Rück-Link des Wellen-Plans · R7 höchstens eine Hauptplan-Zeile je Wellen-Plan (eine fehlende Zeile ist kein Befund) · R8 Abweichung zwischen Hauptplan-Zeile und Wellen-Bauplan (nur Hinweis, die Geltung steht am Ticket)“.
Zusatz am 2026-12-28 (#5825, W13-D6), Grund: Das Wellen-Gerüst prüft Kernziele und liest das Versuchsobjekt vor dem Schreiben aus dem vorhandenen Hauptplan; gespeicherte Ziel-Karten-Platzhalter entfallen.
