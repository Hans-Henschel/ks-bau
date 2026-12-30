---
name: Vorlage Plan-Form
description: Kopier-Gerüste für neue Pläne (Hauptplan und Wellen-Bauplan).
art: vorlage
maschinell geprüft: ""
---
# Vorlage — Plan-Form (zwei Kopier-Gerüste: Hauptplan · Wellen-Bauplan)

> Die **eine Kopier-Quelle** für neue Pläne. Der Vertrag (Namen, Reihenfolge, Zell-Disziplin) steht in `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Plan-Form; diese Datei trägt nur die Gerüste und die Zeichen-Liste.
> Durchsetzung: `scripts/papier_check.py` Check D (Hans-Übersicht, Vision-Anker; neue Papiere: Ziel-Karte und `**Ticket:**`) · Docwacht `scripts/docwacht_bauplan_waechter.py` R2/R3/R4/R5b/R5c/R6/R7/R8/R9/R13/R16 (R8: Abweichung zwischen Hauptplan-Zeile und Wellen-Bauplan, nur Hinweis ohne Halt; Geltung am Ticket) · `scripts/hygiene_checks.py` Check 24 · in ks-bau melden Docwacht und der weiche Haken `papier_check --gate` Funde und Ausfälle sichtbar ohne Halt; `landen` ruft beide nicht mehr.
> **Bearbeiter** nennt das Set, das gerade daran arbeitet, keinen Besitzer; Übernahme folgt `regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md` §3.
> **Werkzeug-Stand:** `gate_vorflug.py skelett --doc-typ hauptplan|wellenbauplan` liefert die zwei Gerüste (`bauplan` bleibt der Hauptplan-Alias); der Wellen-Bauplan verlangt `--hauptplan <Pfad>` (vorhandene Datei) und `--kernziele "Z1, Z3"`; das Gerüst prüft die Kennungen gegen den Hauptplan, übernimmt das Versuchsobjekt von dort und schreibt sonst nichts (Exit 2). Platzhalter müssen vor dem Landen ausgefüllt werden.
> **Verweise** in Ebene B: `<symbol>() in <datei> @ <commit>`, Zeile nur Zusatz (§Verweisform in `regel_plan_doc_ablage_namen_schichten`).

Welches Gerüst: **Hauptplan** je Initiative (immer, die einzige Quelle; Konzept und Hauptplan sind ein Dokument) · **Wellen-Bauplan**, nur wo eine Welle eigenes Design-Detail braucht (Prüf-Schwelle `WFB-PLAN-01` Regel 1 oder Etappen mit eigener `notwendigkeit`). Der Plan trägt beim Schreiben einmal Datum, Code-Stand und Ticket; Zustand und Geltung stehen am Ticket. Der Plan bleibt eine Momentaufnahme; den Verlauf tragen git und der PR-Text. Eine Akte entsteht nicht.

---

## Gerüst 1 — Hauptplan (`BAUPLAN_<Initiative>.md`)

```markdown
> ⬆ **Übersicht:** [Ticket #<n>](https://github.com/Hans-Henschel/kalter-stern/issues/<n>)   ← die Nummer ist die des Kopf-Felds `**Ticket:** #<n>`; die Datei `docs/vorhaben/RENOVATION_PLAN.md` ist eingefroren und nur noch Ziel der Links alter Pläne
> 🧭 **Konzept:** keines · **Memo:** [M](…)

# BAUPLAN — <Initiative-Name>

**Stand:** <JJJJ-MM-TT> · **Code-Stand:** `<9 Zeichen>` · **Bearbeiter:** <Set-X> · **Ticket:** #<n> · **Konzept:** keines · **Memo:** [<Memo>](…) · **Geltung/Zustand:** siehe [Ticket #<n>](https://github.com/Hans-Henschel/kalter-stern/issues/<n>)   ← EINE Zeile, höchstens 250 sichtbare Zeichen (Hinweis, kein Stopp), nur Herkunft/Bearbeiter/Verweise/Ticket/Geltung — kein Verlauf, keine Klasse, keine Zone

---

## Hans-Übersicht

**Was die Initiative tut:** <1-2 Sätze Laien-Sprache. Kein Tech-Vokabular ohne sofortige Übersetzung. Wenn nicht in 2-3 Sätzen klar formulierbar → Plan ist noch nicht klar genug.>

| Welle | Was sie tut (in einfach) | notwendigkeit | Status |
|---|---|---|---|
| <Klartext-Name> (W-X-1) | <1 Satz Laien-Sprache> | muss | ✅ |
| <Klartext-Name> (W-X-2, [Wellen-Bauplan](BAUPLAN_<Initiative>_<Welle>.md)) | <1 Satz> | muss | 🔜 |
| <Klartext-Name> (W-X-3) | <1 Satz> | muss | 📋 |
| <Klartext-Name> (W-X-4) | <1 Satz + warum geparkt> | soll | ⏸ Park · Auslöser: <Wort> · Review JJJJ-MM-TT |

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht

**Als Nächstes:** <höchstens 3 kurze Zeilen — ersetzen, nie verlängern>

**Bei Dir:** <je offene Entscheidung eine kurze nummerierte Zeile, ohne feste Zeilenzahl; Entschiedenes nach unten oder in einen ADR; bei eigenem Wellen-Bauplan nur „Welle: n Entscheidungen offen" mit Link>

**Zuletzt geändert:** <höchstens 3 kurze Zeilen mit Datum — ersetzen, nie verlängern>

**Ziel-Abnahme:** offen — fällig, sobald alle muss-Wellen ✅ sind; danach nach jeder weiteren ✅-Welle erneuern   ← genau 1 Zeile; Werte: ja · teilweise · nein (je mit `· nach ✅ <n> · Beleg: <Messgröße> = <Wert>`; bei nein/teilweise zusätzlich `· Hans-Entscheid: <nachbessern oder zurückbauen>`) · offen · nicht erhoben (mit `· Grund: …`); Melder: `hygiene_checks.py` Check 24

---

## Ziel-Karte

← Direkt NACH der Hans-Übersicht, VOR dem Vision-Anker. Kernziele im Wortlaut in der Ziel-Karte selbst — kein Zeiger „siehe Konzept". Änderung an einem der Felder braucht Hans' ausdrückliche Abnahme (seine Absicht; `regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md`).
← **Stufe klein** (Einzel-Welle ohne eigenen Hauptplan; mit (Bestands-)Konzept oder Hauptplan mit Wellen nicht zulässig): Tabelle + Kernziele durch EINE Zeile ersetzen — `entfällt, Stufe klein, weil <Grund>`. Stufe mittel/groß: Tabelle ausfüllen.

| Feld | Inhalt |
|---|---|
| **Wer tut danach was anders** | <wer handelt nach dem Bau anders, und wie> |
| **Woran gemessen (eine Messgröße)** | <eine Messgröße> — *Die Messgröße folgt dem Ziel, nicht der Messbarkeit; kein Messweg → „Messweg fehlt", Messen wird Bauaufgabe.* |
| **Ausgangswert** | <heutiger Wert der Messgröße, mit Quelle> |
| **Prüftermin** | <JJJJ-MM-TT> |
| **Versuchsobjekt** | <Initiative-ID> \| keins |
| **Kernziele** | Z1–Zn im Block direkt unter dieser Tabelle |
| **Nicht-Ziele** | <was das Vorhaben ausdrücklich nicht tut> |

**Kernziele Z1–Zn** — im Wortlaut; nichts gekürzt, nichts umformuliert:

- **Z1 — <Name>:** *„<Wortlaut>"*

← Präsenz-Prüfung nur für Baupläne, die es auf `main` noch nicht gibt (nie Inhalt; `papier_check --gate` Check D); in ks-bau meldet der weiche Haken, ohne anzuhalten. Für ältere Baupläne wird die Ziel-Karte nachgereicht, sobald an ihnen substanzielle Plan-Arbeit beginnt (`WFB-TREUE-01`).

---

## Vision-Anker

**In Schritten:** 1. <was geplant ist> 2. <…>   ← kurze nummerierte Schritte, kein Fließtext-Block
**Visuelle Karte:** ![<Beschriftung>](<Initiative>.svg)   ← nur das STABILE Gerüst, NICHT den Wellen-Stand; ASCII ist der Schnell-Fallback

---

## EBENE A — Welle-Details (Hans-Sprache)

← Je erledigter Welle EINE Ergebnis-Zeile (Karte und Bericht tragen git und der PR-Text). Je offener kleiner Welle eine Karte (ASCII Vorher/Nachher + Konsequenz für die Welt) mit dem Feld **Beispiele zur Abnahme** — nach Hans' Abnahme mit Abnahme-Zeile und Prüfziffer (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md`, „Abgenommene Beispiele"). Unterwellen einer Welle mit eigenem Wellen-Bauplan stehen nur dort.

## EBENE B — Tech-Details

### Alternativen und Entscheid

<Warum in Hans-Sprache>

**Vorhandenes — prüfe, ob es taugt:** <Fundstellen in Verweisform oder „keins gefunden“>; der Bauer nutzt, verbessert oder baut neu und begründet jede dieser Wahlen im Feld `bericht`, nicht nur den Neubau; ein begründetes „taugt nicht“ geht in die Fund-Triage A–D.
**Bauweise vorgegeben (Auftrag/Router):** ja: <welche> | nein

#### <Klartext-Name> (W-X-1)

**Passt in eine Sitzung:** <ja/nein, Grund; bei nein Teilung oder Begründung>

← Technik zu offenen kleinen Wellen: Dateien/Pfade · Abhängigkeiten · Reißleine · 1-Zeilen-Laiennotiz je Welle. Bei substanzieller Plan-Arbeit Kontra (`WFB-KONTRA-01`), Treue-Prüfung (`WFB-TREUE-01`) und Plan-Gegencheck (`WFB-PLAN-01`). Prüf-Ergebnisse stehen am Ticket; `## Fremdlösung` bleibt eigener Abschnitt (Form: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`, `## Prüfspur am Ticket`).
```

---

## Gerüst 2 — Wellen-Bauplan (`BAUPLAN_<Initiative>_<Welle>.md`)

Gültig nur, wenn der Hauptplan die volle Pflichtform trägt (Ziel-Karte, Vision-Schritte, Vision-Karte). Das Papier ist das Prüf-Dokument der Welle; Prüf-Ergebnisse stehen am Ticket, der Rohbefund bleibt unter `_runtime/<lauf>/`.

```markdown
> ⬆ **Übersicht:** [Hauptplan](BAUPLAN_<Initiative>.md)
> 🧭 **Hauptplan:** [BAUPLAN_<Initiative>](BAUPLAN_<Initiative>.md) · **Konzept:** keines · **Memo:** [M](…)

# BAUPLAN — <Initiative-Name> · Welle <Klartext-Name>

**Stand:** <JJJJ-MM-TT> · **Code-Stand:** `<9 Zeichen>` · **Bearbeiter:** <Set-X> · **Ticket:** #<welle> · **Hauptplan:** [BAUPLAN_<Initiative>](BAUPLAN_<Initiative>.md) · **Konzept:** keines · **Geltung/Zustand:** siehe [Ticket #<welle>](https://github.com/Hans-Henschel/kalter-stern/issues/<welle>)   ← EINE Zeile, höchstens 250 sichtbare Zeichen; `**Hauptplan:**` mit Link ist das Erkennungsfeld des Wellen-Bauplans

---

## Hans-Übersicht

**Was die Welle tut:** <1-2 Sätze Laien-Sprache>

| Welle | Was sie tut (in einfach) | notwendigkeit | Status |
|---|---|---|---|
| <Klartext-Name> (<Kennung>) | <1 Satz> | muss | 🔜 |

← Die Etappen dieser Welle stehen hier (je Etappe eine Zeile mit `notwendigkeit` und Status; keine Entscheid-Zeilen), nicht zusätzlich im Hauptplan. Eine Hauptplan-Zeile mit Link auf dieses Papier ist optional, unabhängig davon, ob der Hauptplan eingefroren ist; höchstens eine je Wellen-Plan. Der Rück-Link im Wellen-Plan bleibt Pflicht. Offene Entscheidungen stehen unter „Bei Dir".

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht

**Als Nächstes:** <höchstens 3 kurze Zeilen — ersetzen, nie verlängern>

**Bei Dir:** <je offene Entscheidung eine kurze nummerierte Zeile, ohne feste Zeilenzahl; Entschiedenes nach unten oder in einen ADR>

**Zuletzt geändert:** <höchstens 3 kurze Zeilen mit Datum — ersetzen, nie verlängern>

**Ziel-Abnahme:** nicht erhoben · Grund: wird im Hauptplan geführt

---

## Ziel-Karte

**Verweis:** [Ziel-Karte im Hauptplan](BAUPLAN_<Initiative>.md#ziel-karte) · **Kernziele:** <Z1, Z2 — aus der Ziel-Karte des Hauptplans> · **Versuchsobjekt:** <Initiative-ID> \| keins

← Kein Kopierzwang. Kernziel-IDs und Versuchsobjekt stammen aus dem Hauptplan; hier entsteht keine zweite Ziel-Karten-Quelle. Die Treue-Prüfung läuft mit der Ziel-Karte des Hauptplans.

## Vision-Anker

**Verweis:** [Vision-Anker im Hauptplan](BAUPLAN_<Initiative>.md#vision-anker) · <1-3 Sätze: was diese Welle an der Vision ändert>

← Schritte und Karte bleiben Pflicht im Hauptplan; hier keine eigenen.

---

## EBENE A — Welle-Details (Hans-Sprache)

### Offene Entscheidungen bei Dir

### Karte der Welle

### Beispiele zur Abnahme

← Nummerierte Beispiele (Gegeben / wenn / dann), mindestens zwei. Nach Hans' Abnahme darunter: je Beispiel-Test-Datei eine Zeile `**Test:** <pfad> · Prüfziffer <12 Zeichen>` (nur bei ausführbaren Beispielen), zuletzt `**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Prüfziffer <12 Zeichen>`. Ohne Abnahme-Zeile sind es Entwürfe.

## EBENE B — Tech-Details

### Technik

**Vorhandenes — prüfe, ob es taugt:** <Fundstellen in Verweisform oder „keins gefunden“>; der Bauer nutzt, verbessert oder baut neu und begründet jede dieser Wahlen im Feld `bericht`, nicht nur den Neubau; ein begründetes „taugt nicht“ geht in die Fund-Triage A–D.
**Bauweise vorgegeben (Auftrag/Router):** ja: <welche> | nein

#### <Klartext-Name> (W-X-1)

**Passt in eine Sitzung:** <ja/nein, Grund; bei nein Teilung oder Begründung>

← Prüf-Ergebnisse stehen am Ticket; `## Fremdlösung` bleibt eigener Abschnitt.
```

---

## Zeichen-Liste und Tabellen-Regeln

### Zeichen-Liste (Status-Zelle)

| Marker | Bedeutung | Wann |
|---|---|---|
| ✅ | erledigt | Ziel der Welle erreicht — **Marker allein, kein Datum in der Zelle**. Nur ✅ gilt als erledigt. |
| 🔜 | nächste | Welle ist als nächste an, Pre-Welle ggf. läuft |
| 📋 | offen | Welle geplant, nicht priorisiert oder wartet auf Vorgänger |
| ⏸ | Park | bewusst aufgeschoben; Pflichtform unten |
| 🔶 | wartet auf Dich | Hans-Entscheid oder -Zug steht aus |
| ⭕ | Lauf beendet, Ziel nicht erreicht | End-Zustand, **nie** erfüllt und nie automatisch fertig gezählt; der Kern bleibt offen, bis eine Folge-Welle ✅ trägt oder Hans entscheidet |

**Legende (eine Zeile):** `✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht`

**Park-Form (Pflicht bei ⏸):** `⏸ Park · Auslöser: <Wort> · Review JJJJ-MM-TT` — das `Review JJJJ-MM-TT` ist die **einzige** erlaubte Datums-Angabe in einer `Status`-Zelle. Der Auslöser-Text nennt, woran sein Eintreten erkannt wird (Befehl, Fundstelle, Ticket, Quelle, „Hans entscheidet am Review-Tag“) oder offen „Messweg fehlt“ plus Bauteil; kein zweites Segment, kein Datum. Geparkte Wellen stehen in derselben Tabelle, chronologisch (keine eigene Park-Tabelle).

**Nicht verwenden:** 🟢 / 🔴 (Audit-Status, kein Wellen-Status) · 🅿️ (Doppler zu ⏸) · ⬜ (mehrdeutig).

### Tabellen-Regeln

- **Genau eine** Wellen-Tabelle je Papier, chronologisch: im Hauptplan je Welle ohne eigenen Wellen-Bauplan eine Zeile, auch Park und `kann`, keine Etappen- oder Entscheid-Zeilen; im Wellen-Bauplan die Etappen dieser Welle, keine Entscheid-Zeilen. Bei eigenem Wellen-Bauplan ist eine Hauptplan-Zeile mit Link optional, unabhängig davon, ob der Hauptplan eingefroren ist; höchstens eine je Wellen-Plan. Der Rück-Link im Wellen-Plan bleibt Pflicht. Neues wird einsortiert, nicht als zweite Tabelle angehängt. Erledigte Wellen bleiben als **Zeile** stehen; ihre Karte und ihr Bericht werden gekürzt oder entfernt; den Verlauf tragen git und der PR-Text, Dauerwissen steht in einem ADR oder Detail-Doc.
- **Spalten:** `Welle · Was sie tut (in einfach) · notwendigkeit · Status`; optional `Hängt ab von` rechts nach `Status`. Keine weiteren Spalten ohne Regel-Deckung.
- **Welle-Zelle:** Klartext-Name, Kennung in Klammern. Hat die Welle einen eigenen Wellen-Bauplan, steht in der Klammer die exakte Kennung **und** der Link (`(W-X-2, [Wellen-Bauplan](…))`) — ein Link-Dateiname allein trägt keine Kennung, und die Abhak-Funktion liest die Kennung. Offene Entscheidungen stehen kurz nummeriert unter „Bei Dir", nicht in der Tabelle.
- **`notwendigkeit`** klein, ohne Doppelpunkt (Kernel-Vokabel `SYS-TRIAGE-01`): `muss` → bauen · `soll` → parken mit Trigger (Park-Form) · `kann` → verworfen, nur mit klarem Trigger geparkt · `—` = kein Bau-Bestandteil.
- **Größe je Etappe (Ebene B):** je Etappe die Größenprüfung „passt in eine Sitzung“ als Zeile `**Passt in eine Sitzung:** ja/nein, Grund`; bei „nein“ steht dort die Teilung oder die begründete Mehrsitzungs-Größe, das Maß ist ⚠ BAUCH und wird offen ausgewiesen. *Grund:* Hans sieht die Größe, bevor das Ticket startet.
- **Zell-Disziplin:** eine Zelle trägt ein Label oder einen Marker — kein Absatz, keine Wellen-Historie, kein Ablauf, kein Datum (Ausnahme: das `Review` im Park-Marker). Historie gehört in git und den PR-Text oder in Ebene B.
- **Hans-Spalte:** ein Satz Laien-Sprache, kein Variablen-Name, kein Code-Pfad, kein Tech-Vokabular ohne Übersetzung (Mess-Stab: versteht ein Drehbuchautor ohne Code-Kenntnis das?).
- **Maße:** Kopfzeile höchstens 250 sichtbare Zeichen (Hinweis, kein Stopp) · Als Nächstes und Zuletzt geändert höchstens 3 kurze Zeilen · Bei Dir ausgenommen: je offener Entscheidung eine kurze nummerierte Zeile, ohne feste Zeilenzahl · Zelle = ein Satz.

**Herkunft (ungeprüfte Praxis, 2026-11-25):** Alter Wortlaut der Übersicht-Zeile im Gerüst 1 vor dem Stand-Nachzug (E5a–E5e erledigt 2026-11-25): „← bisherige Tiefe `../RENOVATION_PLAN.md` bis E5e (aus `docs/vorhaben/bauplaene/`); neue Tiefe `docs/vorhaben/<bereich>/<nr>-<name>/`: `../../RENOVATION_PLAN.md`; unter `plan/`: Rück-Link auf ihre Übersicht“ (Pfade unter `plan/` gelten nicht mehr als aktiv: `scripts/papier_pfade.py`)
Seit 2026-11-30 (Hans-Entscheid, Ticket #915): neue Pläne verlinken Zeile 1 auf den Hauptplan (Wellen-Plan) oder das Ticket (Hauptplan); alte Pläne behalten ihren Link auf RENOVATION_PLAN.md (seit der Räumung ein Ein-Zeilen-Stub, der Link bleibt gültig).
Zusatz am 2026-12-28 (#5825, W13-D6), Grund: Das Wellen-Gerüst prüft Kernziele und liest das Versuchsobjekt vor dem Schreiben aus dem vorhandenen Hauptplan; gespeicherte Ziel-Karten-Platzhalter entfallen.
Abgelöst am 2026-12-30 (#6065, W13-C2), Grund: Hans' Ja zu a, Formfunde und Ausfälle melden in ks-bau sichtbar; alter Wortlaut: „· beim Landen `ticket_sitzung.py landen` (Docwacht und `papier_check --gate`).“ · „← Beim Landen Pflicht nur für Baupläne, die es auf `main` noch nicht gibt (Präsenz, nie Inhalt; `papier_check --gate` Check D).“
