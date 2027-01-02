> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)

# BAUPLAN SYS-LANGSTACK-01 — Umstieg auf den LangChain-Stack

**Stand:** 2026-09-17 · E5-1 (`W-LANGSTACK-E5-BASIS`) gebaut+abgenommen+veröffentlicht (main `856ec001d`); modell-freier Bewerter benotet jeden echten Lauf, K5-Check 18.09. offen · E2 Doku-Audit bestanden · kein Gesamt-Abschluss.
**Konzept:** [KONZEPT_SYS-LANGSTACK-01](../konzepte/KONZEPT_SYS-LANGSTACK-01.md) · **Offene Fragen:** [MEMO_SYS-LANGSTACK-01](../memos/MEMO_SYS-LANGSTACK-01.md) · **Offene Hans-Entscheide:** [MEMO_…_Offene-Entscheide](../memos/MEMO_SYS-LANGSTACK-01_Offene-Entscheide.md) · **Regel + Belegakte:** [MEMO_Fremdloesung-vor-Eigenbau](../_archive/MEMO_Fremdloesung-vor-Eigenbau.md) · **Abbau-Liste:** [MEMO_Wertungsschicht-Restnutzen](../memos/MEMO_Wertungsschicht-Restnutzen.md) · **Vorgänger:** [BAUPLAN_SYS-SICHTBARKEIT-01](../_archive/BAUPLAN_SYS-SICHTBARKEIT-01.md) · **Bearbeiter:** Set-R

<!-- Fassungs-Historie steht in Ebene B (## Fassungs-Historie); der frühere „Historische Fassungskopf vom 02.09." vor der Übersicht ist am 2026-09-17 dorthin aufgelöst (Fassung #48). Form-Regel SYS-DOCWACHT-01: Stand-Zeile strikt 1-zeilig (<250 Z.), keine Historie vor der Hans-Übersicht. -->

---

## Hans-Übersicht

**Was die Initiative tut:** Wir haben über Monate eine eigene Werkstatt gebaut — eigene Mitschrift, eigene Testfälle, eigenen Richter, eigene Punktetafel. Das meiste davon gibt es fertig und besser bei LangSmith, LangGraph und LangChain. Diese Initiative steigt darauf um, Etappe für Etappe, und baut dabei so wenig wie möglich selbst.

**Legende:** ✅ fertig · 🔜 nächste · 📋 offen · ⏸ geparkt · 🔨 in Abnahme/Bau · 🔴 Deine Entscheidung · ⏭ abgetreten · ❌ gestrichen

### Alle Etappen — **eine Tabelle, nach Status gruppiert, innerhalb chronologisch**

> **Eine Tabelle, nicht zwei** (Hans-Anweisung 2026-08-17). Die technischen
> Bau-Angaben (Klasse · Vorbedingung · Dateien · Commit · Test/Audit) stehen
> gesammelt in **Schicht 2 — Bau-Angaben** weiter unten, damit diese Übersicht
> frei von technischem Detail bleibt.
>
> **Gliederung (2026-09-17 neu geordnet):** drei Blöcke — **✅ Fertig** ·
> **🔨 In Abnahme / Entscheidung** · **📋⏸ Geplant / geparkt**. Im Fertig-Block
> ist die **Datums-Spalte** das Veröffentlichungs-Datum und die Zeilen stehen
> **chronologisch** (echte Zeitleiste des Umstiegs); im dritten Block nach
> Handlungs-Nähe, nicht nach Datum. **Die Nummern sind Namen, keine Rangfolge.**

| Welle | Datum | Stand | Notw. | Kurz — was die Welle ist + was gebaut |
|---|---|---|---|---|
| **✅ FERTIG & VERÖFFENTLICHT** (Zeitleiste des Umstiegs) | | | | |
| **E0** | — | ✅ | — | Testfälle und ein Modell-Vergleich laufen jetzt beim Anbieter, nicht mehr in unserer eigenen Werkstatt. |
| **E1a-1** | 12.08. | ✅ | — | Jeder Modell-Start trägt jetzt Set, Welle und Anlass mit, so dass der Anbieter sie versteht. |
| **E1a-2** | 14.08. | ✅ | — | Der Übersetzer läuft als Dauerdienst — Token, Dauer, Modellname und Prompt kommen an, an einem echten Lauf gemessen. Ehrlich dazugesagt: Claude Code hängt seine Aufzeichnung neben unsere, nicht darunter. |
| **E1b** | 15.08. | ✅ komplett | — | Auch das zweite Werkzeug schreibt selbst mit; unsere Hülle steuert nur noch bei, zu welcher Welle ein Lauf gehörte. Ein ausgefallener Übersetzer wird jetzt laut gemeldet statt still verschluckt. |
| **E5-0** | 15.08. | ✅ | — | Gemessen, dass die Bewertung echter Arbeit funktioniert: ein Bau-Lauf trug nach gut einer Minute eine Note, die niemand angefordert hatte. |
| **E11-0** | 16.08. | ✅ | — | Jeder Prüflauf ist jetzt wiederfindbar — zu welchem Prüfvorgang, welche Runde, welcher Prüfer-Platz, der wievielte Anlauf. Erst damit sind die folgenden E11-Wellen überhaupt baubar. |
| **E11a-1** | 17.08. | ✅ | — | Welcher Prüfer, welches Modell, welches Urteil — und ob er überhaupt geantwortet hat. Die Ausfall-Akte führten wir bis dahin von Hand. |
| **E11b-0** | 20.08. | ✅ (gebaut 18.08.) | — | Prüfungen sagen jetzt, welcher Art sie sind — Plan, Bau, Kontra oder Werkzeug-Test. Vorher trugen alle dasselbe Etikett, deshalb hätte die E11b-Zahl nachweislich Falsches gezählt. Ehrliche Grenze: dass wirklich die richtige Art angegeben wird, prüft kein Programm nach. |
| **E11b** | 21.08. | ✅ | — | Sichtbar am Wellen-Abschluss: wie oft ein Bau nachgeprüft werden musste — der einzige Qualitätswert ganz ohne Modell-Urteil, der Massstab für jede spätere Modell-Note. Zwei Grenzen bleiben: ausgefallene Prüfer hinterlassen keine Spur, fehlende Wellen-Nummern fallen nicht auf. |
| **E1d** | 30.08. | ✅ · ⏸ ohne `.claude/settings.json` (eigenes Go) | — | Die Regie-Sitzung selbst wird mitgeschnitten — damit sichtbar wird, welches Modell welchen Abschnitt einer Welle gemacht hat, nicht nur die Bau-Arbeiter. Zuerst Claude, dann opencode; **Codex + agy geparkt** (Codex nach opencode, agy sobald es Regie führt). **Zeitanker = Weg A „leicht" (Dein Entscheid 28.08.):** die Zuordnung passiert beim Auswerten, das Zeitfenster beginnt beim Anspruch (Claim) — die Denkarbeit der Regie **davor** bleibt bewusst unzugeordnet (Park-Karte in Ebene A). **Neu am 30.08.:** die Mitschrift erfasst **jede** Claude-Sitzung im Repo, auch Sitzungen ohne Welle (sie sind am Rollen-Merkmal erkennbar) · **kein Filter** für den opencode-Zweig, erst bauen dann messen · und die Läufe bekommen **drei** neue durchsuchbare Angaben: **welches Modell, welche Rolle, welches Werkzeug**. **Gebaut am 30.08. und noch am selben Tag veröffentlicht** (Commit `be6894f72`): Prüfstand 86 grün, das Prüf-Tor brauchte **drei Runden** und ging am Ende **zweistimmig** durch. `opencode.json` blieb unverändert (Befund „Quelle schweigt", unten), `.claude/settings.json` unberührt (eigenes Go). **Am 02.09. beim Anbieter nachgemessen — die drei Angaben kommen an**; zwei Befunde daraus stehen unten in Ebene A. |
| **W-LANGSTACK-ZUORDNUNG-1** (E1e) | 03.09. | ✅ Commit `6c49c0a39` · 30.08. kleiner geschnitten | — | Läufe tragen ihre Kennzeichen künftig zuverlässig mit, damit Auswertungen nach Set, Prüf-Art und Runde nicht mehr auf zwei Dritteln blind sind (Daten-Defekt **D2**). ~~+ D3~~ — **die Modell-/Rollen-Achse (D3, dort Etappe `Z3`) ist am 30.08. entfallen und in E1d gebaut** (✅ 30.08., Commit `be6894f72`); damit fallen `cli_adapter.py` und sein Test aus dieser Welle heraus. **Auflage aus dem 30.08.:** Regie-Sitzungen werden aus ihrer Abnahme herausgerechnet — sie haben strukturell keine Wellen-Nummer und würden die Quote verfälschen. |
| **E1f** | 04.09. | ✅ | — | Die Regie-Sitzung wird in der Aufzeichnung sichtbar: die Mitschrift laeuft dauerhaft, jeder Arbeitsordner traegt sein Set und seine Rolle, zwei Merkmale bekommen die Namen, die der Empfaenger versteht, und der Wellen-Abschluss zeigt zusaetzlich, welche Modelle geplant, geprueft und gebaut haben. |
| **W-LANGSTACK-SETID-AUTO** (F2a) | 04.09. | ✅ | — | Zwei allgemeine Werkzeuge (`gegencheck`, `cli_adapter`) leiten die Set-Kennung künftig selbst aus dem Ordnernamen ab, wenn keine mitgegeben wurde — statt „unbekannt" in die Mitschrift zu schreiben. Schließt einen Teil von D2 (63 % „unbekannt") im Set-Worktree. Detailkarte unten. |
| **W-LANGSTACK-AUSWERT-1** | 07.09. | ✅ B1+B2 (Commit `f78e5ceb4`, 216 Tests, Audit 2×GO) · B4 ✅ · ⏸ B3 Nachmessung geparkt (otel/SAC-blockiert) | muss | Leitet die Welle-Nummer automatisch aus dem aktiven Anspruch ab und gibt `agy` seine Rolle als Merkmal; damit füllen sich die Auswertungs-Diagramme statt „unbekannt". Ebene A unten. |
| **E2** = **W-LANGSTACK-E2-URTEIL** | 14.09. | ✅ Abnahme empfohlen (14.09.) + **Doku-Audit bestanden 17.09.** (Code `3c172d439`, Merge `33995e4e3`) | **muss** | Echte Testfälle gesammelt, erneutes Speichern ohne Duplikat und Nutzung durch ein Modell belegt. 17 Lauf-Fehler bleiben ausgewiesen; der Vergleich misst Prüferübereinstimmung, keine Bauqualität. [Abnahme §8](BAUPLAN_W-LANGSTACK-E2-URTEIL.md). |
| **E5-1** = **W-LANGSTACK-E5-BASIS** | 17.09. | ✅ gebaut + abgenommen + veröffentlicht (main `856ec001d`, Weg B) · ✅ **K5-Folgetag-Check 18.09. PASS — Abnahme vollständig** | soll | Echte Arbeit bekommt eine Note, ohne dass jemand danach fragt — ab jetzt notiert ein **modell-freier** Bewerter (`e5_grundbetrieb`, score 1) automatisch **jeden** echten `cli_adapter.run`-Lauf in `ks-bau`, Rate 100 %. Abnahme am echten Lauf belegt (K1/K2/K3/K4/K6 PASS: zwei echte Läufe trugen je genau eine Note). Eine Konto-Störung (429, 01:56–15:50) blockierte den Vormittag, dokumentiert, Hans auf Pay-as-you-go umgestellt; Rückstau ohne Backfill verworfen (by design). **K5-Folgetag-Check 18.09. PASS** (echter Lauf trug automatisch genau eine Note `e5_grundbetrieb`) — kein offener Punkt mehr. |
| **🔨 IN ABNAHME / ENTSCHEIDUNG OFFEN** | | | | |
| **E3** (E3a-1/-2/-3) | 07.09. | 🔨 Gerüst (geprüft) — E3a-1 trägt (63 netzlose Tests); E3a-2/-3 je nur 1× live, netz-gebunden, kein Offline-Test → Wertung unbelegt | — | Bewertet wird mit ihren Bewertern auf echten Bau-Aufgaben — kein Modell stellt sich mehr selbst die Bestnote aus. Zwei Modelle treten direkt gegeneinander an; der Paarvergleich ist der einzige Weg zu einer Rangfolge. Ehrlich dazugesagt: wer aktiv sucht, findet die Testfälle auf der Platte. || **E11a-2** | — | 🔴 **Deine Entscheidung: Pflicht oder freiwillig?** | soll | Der Router trägt nach, ob ein Prüf-Fund zutraf — je Fund. Erst das sagt, ob ein Prüfer recht hatte. Blockiert den nächsten Bau nicht. |
| **📋⏸ GEPLANT / GEPARKT / ABGETRETEN / GESTRICHEN** (nach Handlungs-Nähe, nicht Datum) | | | | |
| **W-LANGSTACK-ZUORDNUNG-2** | — | ⛔ **verworfen 2026-09-18** — gegenstandslos | soll | Die entschiedene Substanz (F2a Set-Kennung aus Pfad · F3 Pflichtfeld · F9 sechs Durchreich-Stellen) ist im IST-Code bereits gebaut (`reno_orient.py:1809`, `gegencheck.py:3485`, `build.py:331`, `panel_plan_dispatch.py:343/523`, `abnahme_router_matrix.py:193/262`) — als Folge von ZUORDNUNG-1. Der separate Bauplan-Entwurf war inhaltlich fehlkonstruiert (beschrieb Doc-Filter/Kill/Flags, die ebenfalls schon existieren) und wurde entfernt. Verwerf-Go Hans 2026-09-18. |
| **W-LANGSTACK-BAUM-1** | 28.08. geplant | 📋 kein Bau-Go · ⏸ Trigger: nach `W-LANGSTACK-ZUORDNUNG-1` (Review 15.10.) | soll | Die zwei getrennten Aufzeichnungs-Stränge zusammenführen, damit Verbrauch und Prüf-Ergebnis derselben Welle zugeordnet werden können (Daten-Defekt D1). Von D2+D3 abgetrennt — Hans-Entscheid 28.08. |
| **E1c** | 15.08. neu | 📋 (erst messen, kein Bau) | kann | Auch das dritte Werkzeug (Antigravity) soll mitschreiben; heute verfällt seine Token-Zahl ungenutzt. Erst wird gemessen, ob es das überhaupt kann — kein Bau. |
| **E4** | — | 📋 offen | soll | Dein Urteil bekommt einen festen Platz — und der Richter lernt daraus. |
| **E5-2** | — | ⏸ Park-Grund entfallen 15.08. | soll | Der wertvollere Fall: hier gibt es mit dem Nachtrag einen echten Massstab gegen das Modell-Urteil. Sagt der Bewerter „gute Prüfung“ und der Router später „traf nicht zu“, ist er an echten Daten widerlegt. |
| **E6** | — | 📋 offen (Tarif-Klärung) | soll | Wiederkehrende Fehler fallen von selbst auf, statt dass jemand sie bemerken muss. |
| **E3b** | — | 📋 offen | kann | Ein Bewerter über den ganzen Datensatz statt je Aufgabe. |
| **E10** | — | 📋 offen | soll | Der abgelöste Eigenbau verschwindet, Datei für Datei. |
| **E12** · **letzte Welle** | 17.08. neu | 📋 bewusst grob (Zuschnitt am Initiative-Ende) | soll | Am Ende wird an echten Läufen geprüft, ob wirklich alles im Betrieb angeschlossen ist — und nicht nur auf Übungsaufgaben lief. Anlass: es gibt eine Abnahme je Etappe, aber keine für das Ganze. |
| **E7** | 14.08. | ⏸ ausgesetzt | kann | Personas und Anweisungen sollen echt versioniert werden, mit Freigabe und Rücksprung. Wartet, bis feststeht, welche Rolle die Personas in KS 2.0 spielen — samt der Frage, ob die harte Schutzregel noch passt. |
| **E8** | 12.09. | ⏭ **abgetreten** an SYS-RAGMEM-01 (set-r-4) | kann | Regeln, Lehren und Erfahrungen werden ein echtes Gedächtnis, statt Dateien in einem Ordner. Zu groß für eine Welle — Hans-Go 12.09.; E1-Verkopplung erfüllt, Vektorspeicher/LangMem/RAG-Richter bleiben verfolgte Abhängigkeiten ([Carve-out](../memos/MEMO_SYS-RAG-E8-CARVEOUT-01.md)). |
| ~~**E9**~~ | — | ❌ gestrichen (Kontra 12.08.) | — | LangGraph-Anschluss — in der Kontra-Prüfung als Sicherheitsbau ohne belegten Bedarf gestrichen. |
| ~~**E11c**~~ | — | ❌ gestrichen | — | Nachbesserungs-Spur — „Folge-Welle wegen Mangel“ ist von „wegen neuem Ziel“ nicht maschinell trennbar; die Zahl wäre wertlos und sähe präzise aus. |

> **Notwendigkeit** (Gesamt je Welle, Rollup): `muss` = ohne das kein Ziel · `soll` = wichtig, aber das Ziel trägt auch ohne (Absicherung/Härtung) · `kann` = verzichtbar, separat nachrüstbar · `—` = erledigt/gestrichen (rückblickend gegenstandslos). Vergeben 2026-09-04 (Router-Triage, Hans-Abnahme).

### 🔎 Auf einen Blick: was trägt wirklich (Aufnahme 07.09., E2 korrigiert 13.09.)

Die Marker in der Tabelle oben zeigen den **Bau-Status**. Was davon im echten Betrieb **trägt**, steht hier — geprüft 2026-09-07.

- **🟢 Trägt real (echter, getesteter Betrieb):** E1 Mitschrift/Übersetzer · E3a-1 Code-Bewerter · E11-Kern (Prüflauf-Kennung + Prüfvorgang-Zählung) · E0. — Grenze: E11-Zählwert durch fehlende Kennzeichen gedeckelt (63 % set_id unbekannt).
- **🟡 Halb (Code lebt, aber nur 1× live / netz-gebunden / kein Offline-Test):** E3a-2 LLM-Richter (trennte nicht) · E3a-3 Paarvergleich · E5-0 Bewertungs-Messung (Sonde danach aus).
- **E2, Nachtrag 14.09.:** neuer Haken gebaut + auditiert + auf main; 233 Beispiele aller drei Arten live belegt. Wiederholungsfall ohne Duplikat bestanden; echter Plan-Replay erfüllt den minimalen Nutzbar-Beleg (42 Treffer, 35 parsbare Abweichungen, drei unparsbar, 17 Lauf-Fehler). Abnahme empfohlen, unabhängiges Dokumentationsaudit offen. Zurückgezogen am 07.09. wurde der Altansatz, nicht das Ziel.
- **🔴 Gerüst / nicht angeschlossen (Aufnahme 07.09.):** E5-1/E5-2 · E4 · E6 · E7 · E8 · E10 · E11a-2 · E12. **Gestrichen:** E9, E11c. **Fassade in dieser Aufnahme:** `model_scores.json` (Juli-Seed). Spätere Status-/Abtretungsentscheidungen stehen in den Etappenkarten.
- **Update 2026-09-17:** **E5-1 trägt jetzt real** — der modell-freie Grundbetrieb-Bewerter benotet seit dem Abschluss von `W-LANGSTACK-E5-BASIS` automatisch jeden echten `cli_adapter.run`-Lauf (Rate 100 %); E5-2 bleibt Gerüst. E8 ist an SYS-RAGMEM-01 abgetreten (12.09.).

Kernbefund der Aufnahme: Mitschrift und Prüf-Buchhaltung tragen. **Korrektur 13.09.: E5-1 ist keine Voraussetzung des gebauten E2-Erfassungshakens**; laufendes Benoten und Prüfurteile ernten sind verschiedene Fähigkeiten. Historische [Soll-Ist-Landkarte](../referenz/REFERENZ_SYS-LANGSTACK-01_Soll-Ist-Landkarte.md) · aktueller [Faktenabgleich](../referenz/REFERENZ_SYS-LANGSTACK-01_Historie-und-Drift.md).

**Warum diese Reihenfolge:** Alles, was echte Arbeit bewertbar macht, hing an
**einer** fehlenden Sache — der Prüflauf-Kennung (E11-0, seit 16.08. da).
Danach zahlt E11a-1 sofort ein, dann E11b (der einzige Wert ohne Modell-Urteil),
dann E5-1.

**Stand-Phase (14.09.):** E2-Code/Audit abgeschlossen, §8.1–3 im bestehenden Umfang belegt; aktuelles Dokumentationsaudit (§8.4) und Gesamtfreigabe offen. Die frühere Reihenfolge „jetzt E5-1“ ist historisch; Hans begrenzte den Auftrag am 10.09. auf zunächst E2. Daraus folgt kein neues Go für E5 oder andere Etappen.

### 🔴 Was bei Dir liegt (Stand 2026-09-17)

**Was hier steht, sind Deine offenen Entscheidungen** — nichts davon blockiert
den laufenden Betrieb (E5-1 benotet seit 17.09. automatisch, E2 durch — Doku-Audit
am 17.09. bestanden). Erledigte Entscheidungen stehen als durchgestrichener Beleg darunter.

| Was zu entscheiden ist | Warum es Dich betrifft | Was hängt daran |
|---|---|---|
| **`W-LANGSTACK-ZUORDNUNG-2` bauen?** | ⛔ Beantwortet 2026-09-18 — NEIN: die entschiedene Substanz F2a/F3/F9 ist im IST-Code bereits gebaut (Folge von ZUORDNUNG-1); Welle verworfen, Bauplan-Entwurf entfernt | — |
| **Reicht `agy` seine Rolle durch?** (C2) | Alle `agy`-Prüf-Läufe kommen ohne Rolle an — wer nach Rolle gruppiert, sieht dieses Werkzeug gar nicht. Fix: `rolle` aus bedingtem in Platzhalter-Block; wartet, bis `cli_adapter.py` frei ist (set-r-9) | vollständige Modell-/Rollen-Auswertung |
| **Muss der Router nachtragen, ob ein Prüf-Fund zutraf — Pflicht oder freiwillig?** | Freiwillig heißt bei uns erfahrungsgemäß: passiert nicht. Vorschlag: an das Pflichtfeld koppeln (set-r-1) | **E11a-2** |
| **E5-2 wieder aufgreifen?** | Park-Grund ist weg (Messung 15.08.); braucht die Prüfer-Fund-Daten aus E11a-2. E5-1 ist bereits gebaut | E5-2 (Vorbedingung E11a-2) |
| **Wo wohnt eine freigegebene Rubrik?** | Der Modell-Richter beim Anbieter nimmt keinen Text, nur einen Verweis auf einen dort abgelegten Prompt — ein freigegebener Maßstab wanderte aus unserem Repo | E5-2 / E4 |
| **Konto aufräumen?** (auf Zuruf, nicht umkehrbar) | 10 %-Alt-Ernte-Regel + 2 Junk-Beispiele + Mess-Projekte am LangSmith-Konto löschen | Konto-Hygiene |
| **Kosten-Widersprüche klären?** | Base-Preis 0,0025 $ vs. 0,0005 $ (Faktor 5) und Extended-Spur gegen 10k-Freikontingent — Klärungsweg Invoice, noch nicht gegangen ([MEMO:32-36](../memos/MEMO_SYS-LANGSTACK-01.md)) | Kosten-Klarheit vor Dauerbetrieb |

**Bereits entschieden (Beleg):** ~~Prompts im Klartext zum Anbieter?~~ **JA, 2026-09-07** (PII/Secret-Beifang bewusst akzeptiert, Ablage MEMO) · ~~E5-1 wieder aufgreifen?~~ **gebaut + abgenommen 17.09.** · ~~Gemeinsamer Baum als eigene Etappe?~~ **JA → `W-LANGSTACK-BAUM-1`** (geplant, Trigger nach ZUORDNUNG-1) · ~~Aufbewahrung~~ **Extended/400 T, 28.08.**

### Drei Daten-Defekte in der Mitschrift (gemessen 2026-08-28)

**Warum das hier steht:** Die Initiative schickt seit Wochen Daten zum Anbieter. Am
2026-08-28 wurde zum ersten Mal am echten Konto ausgewertet, was dort ankommt — und
drei Defekte sind belegt, die nicht am Anbieter liegen, sondern daran, **wie wir
mitschreiben**. Sie begrenzen alles, was E5, E6 und E11 später aus diesen Daten holen
können. Vollständige Zahlen, Abfragen und Grenzen:
[REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md).

| # | Defekt (in einfach) | Gemessener Beleg | Was dadurch nicht geht |
|---|---|---|---|
| **D1** | **Urteil und Verbrauch stehen in zwei getrennten Spuren-Familien.** Der Lauf, der das Urteil trägt, weiß nichts von Token; der Lauf mit den Token weiß nichts von der Prüfung | `cli_adapter.run`: **451 Läufe** mit `set_id`/`welle_id`/`anlass`/`pruef_art`/`pruefung_id` und dem Urteil — aber **0 Token und 0 Kind-Läufe**. `opencode.session` + Kinder tragen Token und `ks_set`/`ks_welle`, aber **keine** Prüf-Merkmale | Token oder Kosten **je Welle** oder **je Prüf-Art** sind nicht auswertbar — betrifft die ganze Verbrauchs-Achse |
| **D2** | **Ein großer Teil der Läufe trägt seine Kennzeichen nicht mit** | **63 %** der Prüfläufe mit `set_id = unbekannt` · **43 %** ohne `pruef_art` · **47 %** der Läufe mit Prüfungs-Nummer ohne Runden-Nummer | Jede Auswertung nach Set, Prüf-Art oder Runde beschreibt nur den kleineren, gekennzeichneten Teil — auch die Zählung aus E11b |
| **D3** | **`model`, `rolle`, `cli` sind keine durchsuchbaren Merkmale**, sie stehen nur im Eingabe-Block | Je **0 Läufe** über diese Merkmale (`scripts/cli_adapter.py:283-286`, Konstante `TRACE_METADATA_FELDER`). LangSmith setzt selbst `ls_model_name` (**8.383 Läufe**) und `ls_provider` — die sitzen aber an den **Kind**-Läufen: Kombination mit dem Urteil ergibt `run_count = 0` | Der anbieter-eigene Modellname lässt sich nicht mit dem Urteil verbinden; jede Modell-Auswertung hängt an unserem eigenen Eingabefeld — **✅ behoben: E1d hat die drei Merkmale am 30.08. gebaut** (Commit `be6894f72`) und am 02.09. am Empfänger nachgemessen; offen bleibt allein, dass die CLI `agy` keine Rolle mitgibt (Befund in Ebene A unter E1d) |

**Der Kernbefund daneben:** **287 von 843 Prüfläufen (34,1 %) liefern kein inhaltliches
Urteil** — der Prüfer läuft nicht durch oder antwortet unlesbar. **Kein Fähigkeits-Urteil
über Modelle oder Zugangswege**: gezählt ist, dass kein Ergebnis ankam, nicht dass ein
Modell etwas nicht könnte. Dazu: **33 von 47 Wellen (70 %)** brauchten mehr als eine
Prüfrunde. Läufe, die als LAUF-FEHLER enden, brechen im Mittel nach **7 Sekunden** ab und
sind daran maschinell erkennbar.

~~**Kein Bau-Punkt, keine neue Welle** — das ist Befundmaterial. Ob und wo daraus ein
Zuschnitt entsteht, entscheidet Hans.~~

*Überholt am 2026-08-28, noch am selben Tag: **Hans hat den Schnitt entschieden.** Der
Satz stand hier, weil der Befund am Vormittag nur Befund war — er blieb keine acht
Stunden gültig und bleibt als Beleg stehen, statt gelöscht zu werden.* **D2 + D3 werden
als `W-LANGSTACK-ZUORDNUNG-1` geplant, D1 ist abgetrennt und wird eine eigene Welle
`W-LANGSTACK-BAUM-1`** (Abschnitt direkt darunter). Beides ohne Bau-Go.

### 🌳 `W-LANGSTACK-BAUM-1` — die zwei Aufzeichnungs-Bäume zusammenführen (Park-Artefakt)

> **Bearbeiter:** set-r-3 · **Kein Bau-Go, keine Bauklasse** — die legt die Planung dieser
> Welle fest, nicht dieser Eintrag. **Abgetrennt von `W-LANGSTACK-ZUORDNUNG-1` (D2+D3)
> durch Hans-Entscheid 2026-08-28.** Dieser Abschnitt ist zugleich das **Park-Artefakt**,
> das die Park-Regel (`agents/_kernel.md` P0 · `docs/rules/scope_control.md`) für D1
> verlangt — gepark ist nicht gleich Baupflicht.

**Was die Welle tut (Laien):** Wir schreiben heute in **zwei getrennten Strängen** mit.
Im einen Strang steht, **was geprüft wurde und wie es ausging**; im anderen steht, **was
es an Token gekostet hat**. Die zwei Stränge kennen einander nicht. Die Welle führt sie
zusammen, damit Verbrauch und Prüf-Ergebnis **derselben Welle** zugeordnet werden können.

**Der Befund (D1, gemessen 2026-08-28):** Die Hüllen-Läufe `cli_adapter.run` tragen alle
Merkmale und das Prüf-Urteil, haben aber **keine Token und keine Kind-Läufe**. Die Läufe
mit den Token — `opencode.session` samt Kindern sowie die Claude-Spuren — bilden einen
**eigenen Baum ohne Prüf-Merkmale**. Beleg:
[REFERENZ_…_Pruefdaten-Auswertung](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md)
§0c/D1.

**Warum es so ist — eine bewusste, gemessene Gegenentscheidung, kein Versehen:**

| Zweig | Stand heute | Beleg |
|---|---|---|
| `opencode` | **Faden bewusst nicht gesetzt** — wörtlich *„BEWUSST KEIN `OPENCODE_TRACEPARENT`“*. Das Plugin **kann** den Faden übernehmen; es scheitert an der **Reihenfolge**: die Hüllen-Spur wird erst am **Ende** des Laufs gesendet, die Kind-Spuren treffen vorher ein und werden von LangSmith **still als Waisen verworfen** | `scripts/cli_adapter.py:410-426` |
| — dieselbe Messung | *„4 Spuren beim Übersetzer angenommen, 4 gesendet, 0 Fehlschläge — und bei LangSmith keine einzige.“* Griff damals: *„Faden nicht setzen. Ankommen schlägt Verkettung.“* | Bauplan, **Messung XV**, `:822-846` |
| Claude Code | übernimmt den Faden **gar nicht** und trägt eine tote Eltern-Kennung; der Übersetzer **kappt den Faden deshalb aktiv** (Eltern-Kennung hart auf null, mit Begründung im Kommentar) | `config/otel_collector.yaml:92-114` |

**Die Lösung ist benannt, aber nie gebaut:** die Hüllen-Spur **früher senden**. Steht
wörtlich an der Messung-XV-Stelle — mit dem Zusatz, das berühre die Trace-Hülle aus
E1a-1 und gehöre **nicht** in jene Welle.

**Vorbedingung:** Der Umbau am **Sende-Zeitpunkt** der Hüllen-Spur muss geplant und
geprüft werden. Die frühere Messung zeigt: **ein bloßes Setzen des Fadens reicht nicht**
— es hat schon einmal alle Spuren verschwinden lassen, ohne dass irgendetwas Alarm schlug.

**Abgrenzung:** **Nicht** Teil von `W-LANGSTACK-ZUORDNUNG-1` (D2+D3) — Hans-Entscheid
2026-08-28.

**Park-Felder** (Pflicht nach `docs/rules/scope_control.md`):

| Feld | Wert |
|---|---|
| **Grund** | Belegte Gegenentscheidung — der Faden ist bewusst nicht gesetzt; nötig ist ein Umbau am Sende-Zeitpunkt, mit eigener Beweislast |
| **Nutzen** | Token und Kosten **je Welle** und **je Prüf-Art** würden auswertbar |
| **Risiko wenn nicht** | Die Frage „was kostet uns ein NO-GO“ bleibt **dauerhaft** unbeantwortbar |
| **Trigger** | Sobald `W-LANGSTACK-ZUORDNUNG-1` durch ist |
| **Review-Datum** | **2026-10-15** |
| **Wer** | set-r-3 |

### 🔧 `W-LANGSTACK-SETID-AUTO` (F2a) — Set-Kennung automatisch aus dem Worktree

> **Bearbeiter:** set-r-3 · **Bau-Go liegt vor · Bauklasse 2** · Kontra + Plan-Gegencheck
> gelaufen (2× GO) · **Status: gebaut + veröffentlicht 04.09. (Commit 70d962bf2), Kontra + Plan-Gegencheck 2×GO, Audit-Tor 2×GO, 10 Regressionstests grün**.

**Was gebaut (Laien):** Läuft ein allgemeines Prüf- oder Text-Lauf-Werkzeug ohne
`--set-id`, stand bisher „unbekannt" in der Mitschrift — obwohl der Ordnername die
Kennung schon verrät (`G:/01_Agent_set-r-3` → `set-r-3`). F2a lässt **genau zwei**
Werkzeuge die Kennung selbst ableiten, wenn keine mitgegeben wurde. Von Hand gesetzt
gewinnt weiterhin; Hauptordner/unbekannter Pfad bleibt beim sichtbaren Platzhalter
(fail-open, keine erfundene Kennung).

**Zwei Werkzeuge (Option A — lokaler Import, kein Shim):**

| Werkzeug | Haken | Import |
|---|---|---|
| `scripts/gegencheck.py` | in `main()` nach `parse_args`, vor `cmd_check` | `from reno_orient import set_id_from_worktree` (lazy, fail-open) |
| `scripts/cli_adapter.py` | in `main()` im `run`-Zweig, vor `_mit_trace` (deckt Trace-Feld :533 **und** Verbrauch :2033) | dito |

Quelle = `os.getcwd()` (der auslösende Ort), Präzedenz `welle_abschluss_engine.py:779-780`.

**Ausdrücklich draußen:** `build.py` (welle-gated, wirkungslos ohne `welle_id`) und
`kontra.py` (leitet nur an sein gegencheck-Kind weiter, das im selben Baum selbst
ableitet) — Kontra hat beide gestrichen. **Merker-Invariante unberührt:** der
Absturz-Merker bleibt an `bool(welle_id and set_id)` gekoppelt (`cli_adapter.py:2035`);
ein auto-gefülltes `set_id` allein armiert ihn nicht (mitgetestet).

**Abgetrennt (eigene Wellen):** **F3** (erzwungene Kennung/Pflichtfeld) · **F9**
(dieselbe Lücke an `panel_plan_dispatch.py`/`abnahme_router_matrix.py`).

**Konsolidierung:** Das Zusammenlegen der Funktion `set_id_from_worktree` (heute in
`reno_orient.py`) gehört zur offenen `muss`-Welle **W-SETWEGE-6** — F2a benutzt sie
nur per Import und greift dem nicht vor (Option B verworfen).

### ✅ Aufbewahrung — entschieden am 2026-08-28 (Hans)

**Der Entscheid:** Das Projekt `ks-bau` ist auf **„Extended" (400 Tage)** umgestellt.
Beleg am Konto: das `trace_tier` des Projekts steht jetzt auf **`longlived`**, vorher
`shortlived`. Der Punkt stand am selben Tag auf der Liste oben und ist von dort
heruntergenommen.

**Was das ändert — und was nicht:**

- **Offener Nachweis:** dass neue Läufe wirklich mit `ttl_seconds = 34560000` (400 Tage)
  ankommen, ist **noch nicht belegt** — seit 17:53:36 ist kein neuer Lauf eingetroffen.
  Der Beweis kommt mit dem nächsten echten Bau-/Prüflauf und wird dann nachgetragen.
- **Nicht rückwirkend, erneut bestätigt:** Stichproben vom 20. und 27.08. tragen weiter
  `ttl_seconds = 1209600` (14 Tage) und `trace_upgrade = False`. **Der ausgewertete
  Bestand vom 14.08.–28.08. verfällt weiterhin** — das Referenz-Papier bleibt der einzige
  Beleg, der ihn überlebt.
- **Kosten (aus der Anbieter-Doku):** Jede Spur erzeugt **zwei** Posten — Grundposten
  („Every trace … regardless of data retention tier") **0,05 ¢** und Aufschlag
  („in addition to the base charge") **0,45 ¢**, zusammen **0,50 ¢ je Spur**. Der
  Plus-Plan enthält laut Preisseite *„Up to 10k base traces / mo"*; unser Verbrauch
  liegt bei rund **2.200 Spuren im Monat** (eigene Messung: 662 Spuren in neun Tagen,
  20.–28.08.).
- **Zwei Widersprüche in den Anbieter-Quellen, bewusst nicht aufgelöst:** (i) ob eine
  Extended-Spur gegen das Freikontingent „10k base traces" zählt, sagt die Doku nicht —
  zwei vom Text gedeckte Lesarten, strittiger Betrag **0 bis rund 10 $ im Monat**;
  (ii) der Base-Preis je Spur steht im Projekt-Einstellungsdialog mit **0,0025 $**, in
  der Doku mit **0,0005 $** — Faktor fünf, zwei offizielle Quellen, keine Auflösung.
  **Klärungsweg, noch nicht gegangen:** Settings → Billing → Invoices zeigt einen
  Entwurf der laufenden Monatsrechnung; nach ein paar Tagen Betrieb steht dort die
  tatsächliche Abrechnung.
- **Für E4/E5 vorzumerken:** Experimente werden laut Doku von Haus aus langlebig
  aufgezeichnet, automatische Bewerter und Automatik-Regeln stufen Spuren standardmäßig
  hoch — je Regel abschaltbar.

Detail + Beleglage: [Memo, Punkt 1b](../memos/MEMO_SYS-LANGSTACK-01.md) ·
[REFERENZ_…_Pruefdaten-Auswertung](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md) §0b.

**Bereits entschieden und abgehakt:** ~~Modell-Schlüssel~~ 12.08. · ~~E3a-Neuschnitt~~ 14.08. · ~~E1a-2 Dauerdienst~~ 14.08. · ~~Persona-Schutz/E7~~ ausgesetzt 14.08. (Trigger „Rolle der Personas in KS 2.0 bestimmt") · ~~E11 aufnehmen~~ **angenommen 15.08.** · ~~E5-0 fahren~~ **gefahren 15.08.** · ~~Aufbewahrung 14 Tage oder anheben~~ **auf „Extended"/400 Tage umgestellt 28.08.** (Abschnitt oben) Alles Weitere im [Memo](../memos/MEMO_SYS-LANGSTACK-01.md).

## Vision-Anker

**In Schritten:**

1. Der Anbieter kennt unsere Testfälle und rechnet Experimente (E0) ✅
2. Die Mitschrift kommt fertig vom Werkzeug, statt aus unserer Handarbeit — bei beiden Werkzeugen, auf zwei verschiedenen Wegen (E1a, E1b)
3. Testfälle entstehen aus echten Läufen (E2)
4. Ihre Bewerter urteilen — inklusive Paarvergleich (E3)
5. Dein Urteil bekommt einen Platz, und der Richter lernt daraus (E4)
6. Der laufende Betrieb wird bewertet, nicht nur Testfälle (E5)
7. Fehlerbilder entstehen von selbst (E6)
8. Personas, Prompts, Skills sind versioniert und freigebbar (E7)
9. Regeln, Lehren und Erfahrungen werden ein echtes Gedächtnis (E8)
10. Der abgelöste Eigenbau verschwindet (E10)

**Visuelle Karte** — das stabile Gerüst: was heute bei uns liegt, was künftig zugekauft wird, und der schmale Rest, der unserer bleibt. (Zeigt bewusst **nicht** den Etappen-Stand, sonst veraltet sie mit jeder Welle.)

![Karte SYS-LANGSTACK-01: Eigenbau links, zugekaufter Stack rechts, schmaler eigener Rest in der Mitte](BAUPLAN_SYS-LANGSTACK-01.svg)

---

## Schicht 2 — Bau-Angaben (technisch, je Etappe)

> **Der vollständige Bau-Record je Etappe** — verschoben aus der Schicht-1-Übersicht
> (2026-08-24), damit die Übersicht für Hans frei von technischem Detail bleibt.
> Inhalt 1:1 übernommen, nur der Ort ist neu. Klasse nach `BAUKLASSEN.md`;
> Reihenfolge wie in Schicht 1.

| Welle | Klasse | Vorbedingung | Dateien | Commit / Ref | Test / Audit |
|---|---|---|---|---|---|
| **E0** | 2 | keine | `scripts/langstack_probe.py` (785, neu) · `tests/test_langstack_probe.py` (300, neu) | — | 43 Tests grün, **Prüf-Tor steht aus** |
| **E1a-1** | 2 | keine | `scripts/cli_adapter.py` · `tests/test_cli_adapter_trace.py` | — | 17 Tests neu, Prüf-Tor **1 von 2**, GO ohne Blocker |
| **E1a-2** | 2 | Hans-Entscheid Dauerdienst ✅ + Bau-Go ✅ | `config/otel_collector.yaml` (neu) · `scripts/otel_collector.py` (neu) · `scripts/cli_adapter.py` · `tests/test_otel_collector.py` | — | Audit-Tor 2 × GO |
| **E1b** | 2 | E1a (gemeinsame Merkmals-Namen) | `scripts/cli_adapter.py` · `tests/test_s1b_unterschritte.py` · Abfrage-Baustein (neu) | — | E1b-0/-1/-2/-3 |
| **E3** (E3a-1/-2/-3) | 2 · 2 · 1 | Modell-Konfiguration ✅ + Richter-Regel ✅ (seit 12.08. beim Anbieter) | `scripts/bench/build/build_bench.py` + `_ref1..6.py` · `_judge.py`-Testtafeln · `scripts/langstack_probe.py` — **`model_scores.py` NICHT** (vier lebende Aufrufer) | — | — |
| **E5-0** | 1 | E1 (Merkmale kommen an) | keine Datei — reine Messung (XVI) | — | — |
| **E11-0** | 2 | E1 | `scripts/gegencheck.py` · `scripts/cli_adapter.py` · `scripts/kontra.py` · Tests | — | 210 Tests grün, Audit-Tor 2 × GO |
| **E11a-1** | 2 | E11-0 | `scripts/gegencheck.py` · Tests | — | 132 Tests grün, Audit-Tor nach drei Runden GO |
| **E11b-0** | 1–2 | E11-0 | `scripts/gegencheck.py` · `scripts/cli_adapter.py` · `scripts/kontra.py` · `scripts/graph_prototype_w_graph2.py` · `scripts/adapter_smoke.py` · Tests · Nachzug **✅ erledigt**: `docs/rules/WORKFLOW_BUILD.md` (Stellen `:184`, `:330`, `:464`), `docs/tech/SCRIPTS.md` | main-Commit `86b74ff3b` | Audit-Tor **drei Runden** (NO-GO → GO → 2 × GO) |
| **E11b** | 2 | E11-0 **+ E11b-0 + E11a-1** | `scripts/pruefvorgang_zaehler.py` (neu, 571 Z) · `tests/test_pruefvorgang_zaehler.py` (neu, 748 Z) · von **beiden** Abschluss-Wegen `scripts/reno_abschluss.py` **und** `scripts/welle_abschluss_engine.py` **importiert** (nicht kopiert) | main-Commit `01f317a79` | **50 Tests grün** · Audit-Tor **zweistimmig GO** (`openai/gpt-5.6-terra` + `kimi-for-coding/k3`) nach drei behobenen Befunden |
| **E5-1** = **W-LANGSTACK-E5-BASIS** ✅ | 2 | E5-0 · Kontra + 2× Plan-Gegencheck + Hans-Bau-Go 16.09. | Anbieter-Konfiguration (Regel `KS E5 Grundbetrieb (set-r-3)`, inline Code-Bewerter, **kein Repo-Code**) + Aktivierungs-Skript `plan/_runtime/W-LANGSTACK-E5-BASIS_aktivierung.py` · Werte-Doku `config/langstack_bewerter_grundbetrieb.md` — **kein Abbau** (Kontra 12.08.) | main-Commit `856ec001d` (2026-09-17, Weg B) · [Bauplan](BAUPLAN_W-LANGSTACK-E5-BASIS.md) | **Audit-Tor R5 GO/GO** (`glm-5.2`/`gemini-3.7-flash-high`, 5 Runden) · Abnahme K1/K2/K3/K4/K6 PASS am echten Lauf · **K5-Folgetag 18.09. offen** |
| **E11a-2** | 1 | E11a-1 + Abstimmung mit set-r-1 (`SYS-BETRIEBSBELEG-01`) | dünner Klebecode | — | — |
| **E2** | 2 | Tracing aktiviert; Prompt + Urteil an der Gegencheck-Quelle, keine E5-1-Abhängigkeit | `scripts/gegencheck.py` · `scripts/langstack_ernte_urteil.py` · `tests/test_langstack_ernte_urteil.py` · `config/langstack_ernte_urteil.md` | Code `3c172d439`, Audit-/Statusdoku `c049e6e2d`, beide auf main | Historisch 11.09.: 217+ Tests, Audit GO/GO nach drei behobenen Befunden, Code-Auditor grün; [§8.1–3](BAUPLAN_W-LANGSTACK-E2-URTEIL.md) belegt · **Doku-Audit 17.09. bestanden** (read-only Prüf-Subagent; `pytest tests/test_langstack_ernte_urteil.py` → 22 passed, config-Form byte-genau, Cross-Doc konsistent; 2 kosmetische Anker-Korrekturen) |
| **E5-2** | 2 | E5-0 **und** E11a-2 (liefert die Daten) | Anbieter-Konfiguration + dünner Klebecode | — | Review 2026-09-15 |
| **E1c** | 1 (Messung), Bau danach offen | E1b | `scripts/cli_adapter.py` · dieser Bauplan — von set-r-5 per Deiner Abtretung | — | — |
| **E1d** ✅ | ~2 | ✅ **Bau-Go erteilt 2026-08-30** (~~eigenes Go, noch nicht erteilt~~) · **Zeitanker Weg A „leicht" entschieden 2026-08-28** (Zuordnung bei der Auswertung über Sitzungs-Kennung + Zeitfenster + Anspruchs-/Branch-Historie; Fenster ab **Claim**; **kein** Plan-Start-Anker) | ⏸ ~~`.claude/settings.json` (Enforcement-Fläche, eigenes Go)~~ **aus dem Bau-Umfang genommen 30.08. — eigenes Go ausstehend, samt Sperr-Test** · `config/otel_collector.yaml` · `scripts/cli_adapter.py` (~~mit set-r koordinieren~~ ⛔ **überholt: am 30.08. keine aktive Welle, kein fremder Anspruch**) · **`tests/test_cli_adapter_trace.py` (neu 30.08. — der exakte Merkmals-Test wird mitgezogen)** · **`tests/test_otel_collector.py` (30.08. mitgezogen)** · ~~opencode-Launch-Wrapper~~ **nicht gebaut** · ~~`opencode.json`~~ **unverändert** (Befund „Quelle schweigt", Ebene A) — **gebaut wurden genau diese vier Dateien** | **main-Commit `be6894f72`** (2026-08-30) · Plan-Doc `plan/temp_reports/PLAN_E1d.md` §3, §3b, §7, §9 (**nicht versioniert**) | **86 passed, 6 subtests passed** · Audit-Tor **drei Runden**, jede zweistimmig geprüft (NO-GO+GO → NO-GO+GO → **2 × GO**: `opencode/gpt-5.6-sol-fast` + `opencode/mimo-v2.5-free`); die zwei begründeten NO-GO behoben · **zwei Prüfer-Ausfälle** (Bild H, Kontingent) in [MEMO_Pruefer-Ausfaelle](../../befunde/MEMO_Pruefer-Ausfaelle.md), selbsttätig ersetzt, beide Runden blieben zweistimmig · **Bau-Modell** `opencode` / `zai-coding-plan/glm-5.3` · **Abnahme am Empfänger 2026-09-02 nachgeholt** (Abschnitt in Ebene A) · **Codex/agy geparkt** · **Plan-Start-Anker geparkt** (Karte in Ebene A, Review 2026-10-15) · **`.claude/settings.json` geparkt bis zum eigenen Go** (eigene Karte in Ebene A) · Umfang **30.08. erweitert:** `model` **+ `rolle` + `cli`** in `TRACE_METADATA_FELDER` |
| **E3b** | 1 | E3a | `scripts/langstack_probe.py` | — | — |
| **E4** | 1 | E3a | Anbieter-Konfiguration + dünner Klebecode | — | — |
| **E6** | 1 | **Tarif-Klärung** (Plus/Enterprise) | Anbieter-Konfiguration | — | — |
| **E8** ⏭ **ABGETRETEN** | **4** | eigener Fremdlösungs-Nachweis + eigener Wellen-Schnitt — **passt nicht in eine Welle** | `regeln/` (109 Dateien) · `docs/befunde/` · `regeln/MEMORY.md` · Claudes externer Erinnerungs-Ordner · Kandidat **LangMem** | — | ⏭ **ABGETRETEN 2026-09-12** an Initiative **SYS-RAGMEM-01** (set-r-4), Hans-Go 2026-09-12 (set-r-3-Chat). Verkopplung: E1 erfüllt; Vektorspeicher-Entscheid/LangMem-Nachweis/RAG-Richter bleiben verfolgte Abhängigkeiten. Beleg: [MEMO_SYS-RAG-E8-CARVEOUT-01](../memos/MEMO_SYS-RAG-E8-CARVEOUT-01.md), scope_control §3 (4 Punkte beantwortet) |
| **E10** | 1–2 | die jeweils ablösende Etappe + **je Datei ein Aufrufer-Nachweis** | 39 Kandidaten aus der [Restnutzen-Liste](../memos/MEMO_Wertungsschicht-Restnutzen.md); **`model_scores.py` vorerst heraus** | — | — |
| **E12** · **letzte Welle** | offen | alle Etappen, die etwas in Betrieb nehmen | offen — **Zuschnitt erst am Initiative-Ende** | Idee bei set-r-1 (`SYS-BETRIEBSBELEG-01`) | — |
| **E7** | 3 | **Hans-Entscheid Persona-Schutz** | `prompts/*.md` · `.opencode/agent/*.md` · Hub-Konfiguration | — | — |
| ~~**E11c**~~ | — | — | gestrichen (Kontra) | — | — |
| **E1f** | 2 | E1d, E1e | `config/otel_collector.yaml` · `tests/test_otel_collector.py` · `scripts/pruefvorgang_zaehler.py` · `scripts/reno_abschluss.py` · `scripts/welle_abschluss_engine.py` | — | — |

---

## Schicht 2 — Set-Koordination

> **Die Etappen-Tabelle steht EINMAL** — in Schicht 1 oben, mit Bau-Angaben in
> derselben Zeile (Klasse · Vorbedingung · Dateien). Hier stand früher eine
> zweite Fassung derselben Tabelle; sie ist am 2026-08-17 auf Hans-Anweisung
> aufgelöst worden, weil beim Anhaengen einer Etappe regelmässig eine der
> beiden vergessen wurde.

Diese Schicht trägt nur noch, was **nicht** je Etappe ist: Cross-Set-Berührung,
Zuschnitt-Begründungen, Mess-Protokolle und die Historie.

### Cross-Set-Berührung

| Fremdes Ticket | Berührung | Regel |
|---|---|---|
| `SYS-GRAPH-01` / `-STUFE1` / `-STUFE2` (set-r-2) | **E9 gestrichen** (Kontra) — der Anschluss wird Folgepunkt in jenem Ticket | Übergabe, kein Claim |
| `SYS-PANEL-PRUEFUNG-01` (Set-D) | die Hälfte „Sperre & Nachweis" (3.553 Z) hängt an deren Review 2026-09-30 | fremde Entscheidung, E5 fasst sie nicht an |
| `SYS-MEM-001` (Ladelast) | **Berührung entfällt (Kontra):** die Voll-Lade-Annahme trifft nicht zu | kein Handoff |
| `SYS-BENCH-01` / `SYS-BENCH-LIVE-01` | **nicht mehr fremd:** tot und Owner **set-r-3** (Hans-Entscheid 2026-08-12). Fünf ihrer sechs Ledger-Aufgaben haben ein Anbieter-Gegenstück | **unsere Sache** — Ablösung über E3a/E4/E6, Abbau über E10 |
---

## Kontra-Prüfung + Verteidigung (`WFB-KONTRA-01`, 2026-08-12)

**Gefahren:** `kontra.py run --native claude` über Bauplan **und** Konzept, zwei Läufe. Drei Prüfer lieferten (`openai/gpt-5.6-sol`, `openai/gpt-5.6-terra`, `zai-coding-plan/glm-5.2`), einer fiel aus (`opencode/longcat-2.0-free` — sauberer Lauf, leere Ausgabe, Bild F). **Der Ausfall zählt nicht als Runde** und ist im Ausfall-Memo zu vermerken.

**Die Frage war nicht „ist der Plan richtig", sondern „muss das gebaut werden".** Jeder zulässige Angriffspunkt bekommt hier eine Antwort — `gestrichen`, `gehalten mit Beleg`, oder `strittig an Hans`. Stilles Halten gibt es nicht.

### 1 · E5 — **GESTRICHEN**, der Angriff trifft doppelt

> *sol:* „Ein Online-Bewerter ersetzt nicht pauschal die vier genannten Dateien, denn darunter liegen ein Browser-Renderer sowie Producer für Review-Ereignisse und Referenzbefunde mit eigenständigen Aufgaben (`scripts/bench_render.py:3-18`, `scripts/bench_live_review_record.py:3-28`, `scripts/bench_live_finding_import.py:1-17`)."
>
> *glm:* „Die Wirkungsbehauptung ‚3.410 Zeilen werden überflüssig' stimmt nicht: die vier ausdrücklich genannten Dateien summieren sich auf **2.030 Z** (897 + 430 + 416 + 287, nachgemessen)."

**Beides bestätigt.** Nachgerechnet: 897 + 430 + 416 + 287 = **2.030**, nicht 3.410 — die Zahl stammte aus einer anderen Dateimenge und war nie geprüft. Und die Dateien gehören nachweislich zu **Set-Cs** `SYS-BENCH-LIVE-01` (Owner-Handoff Set-D→Set-C, 2026-07-23), nicht zu unserer Mess-Hälfte: es sind Zulieferer und eine Browser-Ansicht für ein Ereignis-Ledger.

**Die Abbau-Behauptung wird aus E5 gestrichen.** E5 baut weiter den Online-Bewerter — der löst ein eigenes Problem —, aber **ohne** Abbau-Versprechen.

**Was an die Stelle tritt: eine Übergabe an Set-C, keine eigene Welle.** Denn der Anbieter hat für das, was das Ledger tut, sehr wohl Gegenstücke:

| Was das Ledger tut | Anbieter-Gegenstück |
|---|---|
| Wettbewerbe zwischen Kandidaten aufzeichnen | Paarvergleich mit Reihenfolge-Zufall (E3a) |
| Korrektur-Ereignisse, die frühere ersetzen | Warteschlange + Korrektur-Datensatz (E4) |
| Ausführungs-Befunde erfassen | Fund-Board + Muster-Erkennung (E6) |
| Kosten je Kandidat | nativ je Lauf |
| Browser-Ansicht darauf | die Oberfläche des Anbieters |
| Reife-Ampel für eine spätere Eichung | **kein Gegenstück** — KS-eigenes Tor |

**Fünf von sechs haben ein Gegenstück.** Dazu der Befund aus dem Bauplan jener Initiative (Status-Korrektur 2026-07-25): vier Wellen sind **gebaut, aber nie angeschlossen** — die „eigene Aufgabe", mit der der Prüfer sie verteidigt, wird teilweise gar nicht erfüllt.

**Nachtrag 2026-08-12, Hans-Entscheid — die Übergabe entfällt, die Initiative ist unsere.** *„Sys bench ist generell eine tote Initiative und dieses ganze Thema ist jetzt bei dir, also damit auch die Initiative."* `SYS-BENCH-01` samt `SYS-BENCH-LIVE-01` steht damit auf **tot**, Owner **set-r-3**, kein Weiterbau. Damit ändert sich die Antwort auf den Angriff ein zweites Mal:

* Die **Zahl** bleibt korrigiert: **2.030 Zeilen**, nicht 3.410. Das war schlicht falsch gerechnet.
* Die **Zuordnung** bleibt korrigiert: nicht der Online-Bewerter löst sie ab, sondern **Paarvergleich (E3a) · Warteschlange (E4) · Fund-Board (E6)** — verteilt, nicht in einer Etappe.
* Der **Abbau kommt zurück**, aber an den richtigen Ort: **E10**, Datei für Datei, mit eigenem Go — nicht als Nebenwirkung von E5.

### 2 · E9 — **GESTRICHEN als Etappe**

> *sol:* „Der Plan bezeichnet die Etappe selbst als ‚kein eigener Bau'… ersatzlos gestrichen bleibt die bestehende Zustandsmaschine unverändert erhalten."
> *glm:* „ein Verweis ist keine Etappe… gehört als Folgepunkt in jenes Ticket (`SYS-GRAPH-STUFE2` bei set-r-2)."

**Zutreffend, und der Plan widerlegt sich hier selbst.** E9 verschwindet aus der Wellen-Liste. Der Anschluss wird ein **Folgepunkt im Graph-Ticket** bei set-r-2 — Übergabe, keine eigene Welle.

### 3 · E8 — **STRITTIG AN HANS**

> *sol:* „Die Problemannahme ‚alle Regel-Dateien werden vollständig geladen' trifft auf die aktive OpenCode-Konfiguration nicht zu, die nur den Index `regeln/MEMORY.md` lädt (`opencode.json:3-8`)."
> *terra:* „Der Sucher kann sinnvoll sein, aber nicht als Lösung einer behaupteten Voll-Lade-Last. Sein Anlass muss als eigenständiger Nutzen belegt werden."

**Nachgemessen, der Angriff trifft:** `opencode.json` lädt fünf Dateien, darunter `regeln/MEMORY.md` — **allein den Index** (rund 29 kB; die genaue Zahl wandert ständig, weil andere Sets den Index pflegen — sie trägt hier nichts und steht deshalb nicht mehr als Messwert), nicht die 109 Regel-Dateien. Die Begründung im Plan war aus `SYS-MEM-001` übernommen, ohne sie am heutigen Zustand zu prüfen.

**Nach der Regel wäre der Punkt damit gestrichen — ohne Beleg kein Halten.** Ich habe keinen gemessenen Nutzen-Beleg für E8. **Aber die Etappe steht auf einer Hans-Direktive:** *„Und RAG wird hier mitgedacht. Langchain gibt es ja auch und wird hier direkt mitgedacht in der neuen Initiative."* (2026-08-11). Eine Direktive ist kein Messbeleg, und ich entscheide nicht gegen sie.

**→ Entscheidungspunkt: E8 mit neuer, ehrlicher Begründung weiterführen — oder streichen, bis ein Nutzen gemessen ist.** Die falsche Begründung ist in jedem Fall entfernt.

### 4 · E7 — **GEHALTEN, Formulierung geschärft**

> *sol:* „Hub-Versionen lösen den genannten Persona-Schutz nicht, weil die bindende Regel weiterhin lokale In-place-Änderungen und starke Kürzungen verbietet (`agents/_kernel.md:19-20`)."

**Der Angriff trifft die Formulierung, nicht die Etappe.** Das Konzept schrieb, mit Umgebungen und Rücksprung wäre der Schutz „ein gelöstes Problem statt eines bewachten" — das ist zu viel. **Richtig ist:** der Hub **ersetzt die Regel nicht**; er macht Versionen und Rücksprung möglich, während die P0-Regel unverändert gilt, bis Hans sie ändert. Genau deshalb stand dort schon „braucht eine eigene Hans-Entscheidung". Formulierung korrigiert, Etappe bleibt.

### 5 · E1b — **GEHALTEN, Wirkung präzisiert**

> *sol:* „Die behauptete Schrumpfung auf eine Zuordnungszeile löst den notwendigen Abruf und die Übertragung der Sitzungsdaten nicht."
> *glm (gegenteilig):* „behalten — die Hülle schrumpft damit auf die Zuordnung Lauf→Welle/Anlass — eine echte Reduktion."

**Der Einwand trifft eine Übertreibung.** „Eine Zeile" unterschlägt, dass jemand die Datenbank abfragen und die Werte übertragen muss. **Richtig:** die **Aufzeichnungs-Schicht** entfällt, dazu kommt ein **kleiner Abfrage-Baustein**, und es bleibt die Zuordnung Lauf→Welle/Anlass. Netto weniger, aber nicht „eine Zeile". Bau-Karte entsprechend geändert.

### 6 · Bestätigt behalten, ohne Änderung

**E0 · E1a · E2 · E3a · E3b · E4 · E6 · E10** — von den Prüfern ausdrücklich als begründet bezeichnet, mit Beleg. Keine Verteidigung nötig.

### Bilanz der Station

**Zwei Etappen weg** (E5s Abbau-Versprechen, E9 als Welle), **eine an Hans** (E8), **zwei geschärft** (E7, E1b), **acht bestätigt**. Beide gestrichenen Punkte waren Behauptungen, die ich aus fremden Zusammenhängen übernommen und nie nachgerechnet hatte. **Kein Gegen-Angriff auf diese Verteidigung** — strittige Punkte entscheidet Hans.

---

## EBENE A — Welle-Details (Hans-Sprache)

### E0 — Der erste Anschluss ✅

Der Anbieter kennt jetzt eine Aufgabensammlung von uns, ruft dafür echte Modelle auf, bewertet die Antworten und stellt zwei Läufe nebeneinander. Das ist der Beweis, dass der Weg trägt — gebaut, gelaufen, sichtbar im Konto.

```
vorher:  Aufgaben in unseren Dateien -> unser Prüfstand -> unsere Punktetafel
nachher: Aufgaben beim Anbieter      -> echte Modelle   -> Vergleichsansicht dort
```

**Was dabei auffiel und noch offen ist:** Die Aufgabe selbst ist unterbestimmt — beide Modelle landeten nahe am Rateniveau, weil in der Aufgabenstellung die Angaben fehlen, aus denen die richtige Antwort folgt. Das ist ein Mangel unserer Aufgabe, nicht des Anbieters, und wird in E2 mit echten Läufen behoben.

### E1 — Die Mitschrift kommt fertig 🔜 (geteilt in E1a + E1b, 2026-08-12)

**Beide Werkzeuge geben die Handarbeit ab — auf zwei verschiedenen Wegen.** Das ist das Ergebnis eines Tages Messen: erst sah es aus, als könne nur eines der beiden, dann als könne keines, am Ende können beide.

```
vorher:  unsere Hülle schreibt bei BEIDEN Werkzeugen auf, was sie von außen sieht

nachher: Claude    -> das Werkzeug schreibt selbst, ein Übersetzer richtet die Namen
         opencode  -> das Werkzeug hat es längst gespeichert, wir holen es ab
         unsere Hülle -> nur noch: welcher Lauf gehörte zu welcher Welle
```

**E1a, der Claude-Zweig.** Bisher schreiben **wir** auf, was ein Modell-Lauf tut: unsere Hülle legt einen Eintrag an, hängt Felder dran und liest aus der Fehlerausgabe heraus, welche Werkzeuge gegriffen haben. Gemessen ist jetzt: das Werkzeug kann das selbst — und tiefer, als wir es je nachbauen würden.

```
vorher:  unsere Hülle schreibt auf, was sie von außen sieht
nachher: unsere Hülle spannt nur noch den Rahmen
         └─ das Werkzeug schreibt sein Innenleben selbst hinein
```

**Der Unterschied ist keine Kosmetik.** Heute sehen wir „ein Lauf, so lange, so teuer". Danach sehen wir jeden Werkzeug-Griff, jeden internen Helfer und jeden einzelnen Modell-Aufruf **innerhalb** des Laufs — alles in einem einzigen zusammenhängenden Baum unter unserer eigenen Spur.

**E1b, der `opencode`-Zweig — anderer Weg, gleiches Ziel.** Dort liefert derselbe Weg nur Motor-Innenleben, kein einziger Modell-Aufruf. Aber das Werkzeug **speichert alles ohnehin selbst**: Modell, Token, jeder Werkzeug-Griff mit Ein- und Ausgabe, Frage und Antwort — für alle sechs Sets, rückwirkend, abrufbar über dokumentierte Befehle. Statt mitzuschreiben holen wir ab.

**Was von unserer Hülle übrig bleibt: eine Zeile.** Die Datenbank weiß, *welches Set* und *welche Rolle*, aber nicht *welche Welle* und *welcher Anlass*. Genau diese zwei Angaben bleiben unsere Aufgabe. Aus einer Aufzeichnungs-Schicht wird eine Zuordnung.

*Rückfall, falls die Datenbank sich als zu wackelig erweist:* ein fertiges Zusatz-Programm erzeugt dieselben Angaben als Spuren. Belegt, ungeprüft — steht als zweiter Weg bereit.

**S6 würde sich mitlösen** — *wenn* die Werkzeug-Merkmale ankämen. Messung VI zeigt: sie kommen nicht an. Damit hängt auch S6 an derselben offenen Frage.

**🔁 Warum die Etappe neu geschnitten ist (2026-08-12).** Erst sah es aus, als käme die zugekaufte Mitschrift ohne Inhalt an und die Etappe wäre tot. Die Ursache ist gefunden: **beide Seiten reden, aber mit verschiedenen Vokabeln.** LangSmith nimmt nur bestimmte Merkmalsnamen an; die Kommandozeile benutzt eigene. Deshalb zwei Zusatzstücke im Schnitt: unsere drei Felder bekommen die richtigen Namen (Umbenennung, kein Bau), und zwischen Kommandozeile und Anbieter kommt ein **fertiger Übersetzer** (OpenTelemetry-Collector). Beleg: Ebene B, Messungen VI und VII.

### E2 — Testfälle aus echten Läufen

E2 soll echte Prüftexte samt beobachtetem Urteil als Testfälle verfügbar machen. Geliefert ist die Erfassung an der Gegencheck-Quelle; die frühere UI-Regel auf leere Lauf-Hüllen ist verworfen. Anbieter-Fähigkeit und nachgewiesener KS-Betrieb sind getrennt zu lesen.

```
vorher:  Aufgaben von Hand -> Datei -> Prüfstand
nachher: echter Lauf -> auf Zuruf zum Testfall -> Datensatz mit Versionen
```

**Betriebsabgleich 14.09.:** Echte Erfassung aller drei Arten und erneutes Speichern desselben Befunds ohne Duplikat sind belegt. Ein Modell hat anschließend die gespeicherten Texte tatsächlich erneut beurteilt: 42 Übereinstimmungen, 35 abweichende lesbare Urteile, drei unlesbare Antworten und 17 Lauf-Fehler. Damit trägt der vereinbarte minimale Nutzungsnachweis; umfassende Zuverlässigkeit oder Bauqualität sind damit nicht bewiesen. Abnahme im bestehenden Umfang empfohlen, unabhängiges Dokumentationsaudit offen; Messquelle, fehlende Einzelzuordnung und Grenzen im [Dossier, Plan-Replay 14.09.](../referenz/REFERENZ_SYS-LANGSTACK-01_Historie-und-Drift.md), maßgeblich [E2-Plan §8](BAUPLAN_W-LANGSTACK-E2-URTEIL.md), kein Gesamt-✅.

- **Wo:** additiver, fail-open Haken in `scripts/gegencheck.py` (am Aufruf-Ende von `cmd_check`, neben dem Feedback-Anhang), plus Helfer `scripts/langstack_ernte_urteil.py`.
- **Was:** 100 % geeigneter sauberer GO/NO-GO-Befunde bei Tracing-an, Arten **plan · audit · kontra**. Form `inputs.prompt → outputs.verdict`, je Art ein Datensatz. Dedup über `(pruefung_id, pruef_platz, pruef_versuch)`. **Rate 100 % freigegeben 11.09.** (`config/langstack_ernte_urteil.md:10-20`); nicht „alle Bauten“.
- **Form `prompt→urteil`:** der abgelegte Prompt ist die kanonische Prüfer-Fassung `prompt_mit_format(roh)` — dieselbe, die `--run` später wieder feuert.
- **Vergleichsmechanik (B3):** `--run` im Helfer wiederholt die gespeicherten Prompts und vergleicht `predicted == soll` mit demselben Urteilsparser; Lauf-Fehler separat. Das ist Übereinstimmung mit einem Prüferurteil, keine objektive Richtigkeits-/Bauqualitätsquote. Der echte Modelllauf bleibt als Abnahme-Nachweis offen.
- **Fail-open (hart):** jeder Fehler des Ernte-Wegs wird nur gemeldet; der Exit-Code des Gegenchecks bleibt unberührt (Verdikt-/Exit-Vertrag `WFB-AUDIT-02` nicht angetastet).

### E3 — Ihre Bewerter statt unser Richter

Vier Arten von Bewertern sind **Anbieter-Fähigkeiten**, nicht vier fertig abgenommene KS-Lieferungen: Code-Bewerter, Modell-Richter, Paarvergleich und Datensatz-Bewerter. Der jeweilige KS-Stand steht in der Etappentabelle (E3 Gerüst; E3b offen), nicht in diesem Funktionskatalog. Klarstellung 13.09.

**Der Paarvergleich löst unser Kernproblem.** Bei 215 von 240 Läufen mit voller Punktzahl sagt eine Einzelnote nichts. Ein direkter Vergleich „welche der beiden Antworten ist besser" sagt sehr wohl etwas.

**Was bleibt:** unsere versteckten Testtafeln sind **Inhalt**, kein Werkzeug — sie leben als Inhalt eines Code-Bewerters weiter. Was verschwindet, ist die Maschinerie drumherum.

**Stand 2026-08-14 — der Rahmen steht schon, der Inhalt fehlt.** Der Richter wurde am 12.08. beim Anbieter angelegt, zusammen mit der Modell-Konfiguration und der Ablage für Deine späteren Korrekturen. Was ihm fehlt, ist die Beschreibung, **wonach** er benoten soll — dort steht bis heute der Platzhaltertext des Anbieters. Würde man ihn so laufen lassen, gäbe er Noten ab, ohne dass ihm je jemand ein Maß genannt hat, und die Noten sähen echt aus.

**Dazu ein zweiter Punkt, der den Zuschnitt betrifft.** Auf den heutigen acht Testfällen gibt jedes Modell nur eine Zahl aus — die Klasse. Ob die stimmt, prüft unser einfacher Vergleich schon **exakt und ohne Modell-Aufruf**. Ein Richter, der dieselbe Frage beantwortet, wäre also eine Doppelung.

**Der Grund dafür liegt nicht am Richter, sondern am Ort.** Diese acht Fälle sind ein **Übungsstück** — sie wurden für E0 gewählt, weil ihre Lösung im Erledigt-Archiv aktenkundig ist, damit sich die Kette überhaupt beweisen ließ. Wo die Musterlösung eindeutig danebensteht, hat ein Modell-Richter nichts zu tun. Sein Platz ist dort, wo es etwas zu **beurteilen** statt zu **vergleichen** gibt: bei den echten Bau-Aufgaben des Prüfstands, wo heute 215 von 240 Läufen mit voller Punktzahl herauskommen und die Note nichts mehr trennt.

**Und was E3 ablösen sollte, ist gar kein Richter.** Unser `_judge.py` führt versteckte Testtafeln aus und meldet „so viele von so vielen bestanden". Beim Anbieter wird daraus ein **Code**-Bewerter. Der Modell-Richter kommt also nicht als Ersatz, sondern als etwas, das wir bisher nicht hatten.

**📥 Aufgenommen aus dem Board (set-r-4, 2026-08-14) — die Modell-Wertung kommt live von hier.**
Hans-Direktive vom 2026-08-13: *„Die Wertung ist wertlos, weil die Messung von damals nicht brauchbar war … sobald LangSmith ganz eingerichtet ist, wird das von LangSmith übernommen. Sobald das Wertungssystem steht, muss das LIVE da reinfließen."*
**Gemessener IST-Zustand (set-r-4):** die Wertungskarte (`model_scores.py` + `plan/model_scores.json`) führt 22 Modelle; die Rohdaten sind **fünf Seed-Dateien vom 2026-07-28**, einziger Erzeuger `bench_ingest.py` — **kein Live-Rekorder**. Die heute rotierenden Prüfer (`kimi-for-coding/k3`, `mimo-v2.5-free`, `laguna-s-2.1-free`) haben dort **keinen Eintrag** und gelten als ungemessen; die Rotation schiebt gemessene Modelle ans Ende und spült damit die **un**gemessenen nach vorn.
**Folge für diesen Plan:** E5 (Bewertung im laufenden Betrieb) ist damit **nicht** nur „nice to have" — es ist die Quelle, aus der die Wertung künftig gespeist wird. Und **E10** darf `model_scores.py` erst abbauen, wenn dieser Zufluss steht (die vier lebenden Aufrufer sind dort bereits vermerkt). **Kein eigener Bau in dieser Etappe — Anschluss-Vermerk.**

### E4 — Dein Urteil bekommt einen Platz

Eine Warteschlange, in der Du Fälle durchsiehst und nach eigenen Kriterien bewertest — an jedem Zwischenschritt, nicht nur am Endergebnis. Und der Teil, den wir nie gebaut bekommen hätten: **Deine Korrekturen wandern automatisch als Beispiele in den Richter-Prompt zurück.** Der Richter lernt von Dir.

### E5 — Der laufende Betrieb wird bewertet

Ein Bewerter hängt am Projekt und benotet **laufende** Arbeit, nicht nur Testfälle — mit einstellbarer Stichprobenrate. **Ohne Abbau-Versprechen** (Kontra 2026-08-12): E5 löst nichts ab, der Abbau des alten Rekorders läuft über E10.

```
vorher:  bewertet wird nur, was wir vorher als Testfall angelegt haben
nachher: jeder echte Lauf kann eine Note tragen, ohne dass jemand sie anfordert
```

**✅ Am 15.08. ist das kein Versprechen mehr, sondern gemessen.** Ein Bewerter
wurde angelegt, der auf „Anlass = Bau" hört; ein echter Bau-Lauf lief los und
**trug gut eine Minute später seine Note** — von niemandem angefordert. Danach
wurde der Bewerter wieder abgeschaltet, denn dies war eine Messung, kein Betrieb.

**Zwei Dinge, die dabei auffielen und vorher niemand wusste:**

* **Jeder Vorgang würde doppelt bewertet.** Ein Lauf besteht aus einem äußeren
  und einem inneren Teil; ohne eine Zusatz-Bedingung trifft der Bewerter beide.
  Bei einem Modell als Richter wäre das der doppelte Preis für dasselbe Urteil.
  Steht jetzt als Auflage im Plan.
* **Die lange Aufbewahrung schaltet sich selbst ein.** Wer bewerten lässt,
  behält die Spuren länger — ohne es anzufordern. Der Datenbestand wächst
  dadurch still mit.

**Was jetzt bei Dir liegt:** Der Modell-Richter beim Anbieter nimmt **keinen
Rubrik-Text**, sondern nur einen Verweis auf einen dort abgelegten Prompt. Ein
von Dir freigegebener Maßstab müsste also aus unserem Ordner in ein fremdes
Register wandern — dieselbe Frage wie bei E2.

### E11 — Der Rückblick-Beleg 📋 (neu 2026-08-15, angenommen)

**Deine Frage war: „sind das alles isolierte Tests?"** Sie waren es. E11 ist die
Antwort darauf.

Wir bewerten bisher, ob ein Modell **Testaufgaben** löst. Was niemand festhält:
ob seine **echte Arbeit** gut war. Dabei fällt dieses Urteil jeden Tag mehrfach
— an jedem Prüf-Tor entscheidet der Router, ob ein Prüfer-Befund zutrifft. Es
wird nur weggeworfen.

```
vorher:  "der Prüfer sagte NO-GO, es stimmte" steht als Fließtext im Bauplan
nachher: es steht als Zahl am Lauf — auswertbar über Wochen
```

**Zwei Werte, zwei Verlässlichkeiten:**

* **Wie viele Prüfrunden ein Bau bis zum Grün brauchte.** Eine Runde heißt
  sauber gebaut, drei heißt zweimal danebengelegen. **Völlig objektiv, kein
  Modell beteiligt** — deshalb der Maßstab, an dem sich alle anderen Noten
  messen lassen müssen.
* **Ob ein Prüfer-Fund zutraf.** Das kann kein Programm wissen, das trägt der
  Router nach. **Hier liegt eine Entscheidung bei Dir: Pflicht oder freiwillig?**

**Ehrlich dazugesagt:** Die Zahlen sind nie garantiert vollständig, und die
Lücke ist aus den Daten nicht erkennbar — fällt die Mitschrift aus, fehlt der
Vorgang unbemerkt. Dagegen steht nur der Laut-Melder aus E1b.

### E1c — Auch das dritte Werkzeug schreibt mit 📋 (neu 2026-08-15)

Zwei Werkzeuge schreiben inzwischen selbst mit, Antigravity nicht. Es liefert
seine Token-Zahl zwar in der eigenen Antwort — aber niemand liest sie, sie
verfällt.

**Erst wird gemessen, ob es überhaupt kann** — ob das Werkzeug dieselbe Art von
Mitschrift beherrscht, ist unbekannt. Kein Bau, bevor das feststeht. Kam von
set-r-5 über Deine Abtretung; das dortige Ticket ist damit geschlossen.

### E1d — Die Regie schreibt selbst mit ✅ (gebaut + veröffentlicht 2026-08-30, Commit `be6894f72`)

Heute schneidet die Aufnahme nur die Bau-Arbeiter mit, die ein einzelner Lauf
startet — die Regie-Sitzung selbst ist ein blinder Fleck. E1d schaltet ihre
Eigen-Mitschrift ein. **Gebaut am 2026-08-30** (`opencode` /
`zai-coding-plan/glm-5.3`, vier Dateien: `scripts/cli_adapter.py`,
`config/otel_collector.yaml`, `tests/test_cli_adapter_trace.py`,
`tests/test_otel_collector.py`; Prüfstand **86 passed, 6 subtests passed**),
**Audit-Tor drei Runden** — Runde 1 und 2 je ein begründetes NO-GO, beide
behoben, **Runde 3 zweistimmig GO** — und **noch am selben Tag als Commit
`be6894f72` auf `main` veröffentlicht**. Die Abnahme am echten Empfänger ist am
2026-09-02 nachgeholt (Abschnitt unten).

**✅ Hans-Entscheid 2026-08-30: Bau-Go erteilt — ohne die Claude-Einstellungsdatei.**
Sechs Entscheide an einem Tag, alle in `plan/temp_reports/PLAN_E1d.md` §9 im Wortlaut:

| # | Entschieden | Was das heißt |
|---|---|---|
| 1 | **Etappen-Kennung `E1d` bestätigt** | der Arbeitstitel ist jetzt endgültig |
| 2 | **Die Mitschrift bleibt breit** | sie erfasst **jede** Claude-Sitzung im Repo, auch Sitzungen ohne Welle. *Grund:* die Regie-Sitzungen tragen ohnehin ein eigenes Rollen-Merkmal und sind dadurch unterscheidbar. **Auflage:** solche Sitzungen haben strukturell keine Wellen-Nummer und würden die „unbekannt"-Quote erhöhen, die `W-LANGSTACK-ZUORDNUNG-1` senken will — **sie werden aus deren Abnahme herausgerechnet** (steht in beiden Plan-Docs) |
| 3 | **`.claude/settings.json` bekommt ein eigenes, separates Bau-Go** | die Datei fällt samt Sperr-Test **aus dem Umfang von E1d** heraus. **Nicht verworfen** — sie wartet auf ihr Go. Park-Karte direkt unten. **Folge, laut benannt:** ohne den Schalter-Block sendet die **Claude**-Regie-Sitzung noch nichts; gegengemessen wird in E1d über den opencode-Zweig und einen Prüf-Ausgang des Übersetzers |
| 4 | **Kein Filter, keine Ausdünnung für den opencode-Zweig** | erst bauen, dann messen. *Grund:* eine Ausdünnungs-Quote wäre eine stille Grenze und bräuchte Wert, Quelle und Konsequenz — beides ist unbekannt. Als **Folge-Punkt** festgehalten (nach dem Bau am Regie-Zweig messen), nicht als Bauteil |
| 5 | **Der Modellname wird in E1d gebaut**, nicht in `W-LANGSTACK-ZUORDNUNG-1` | dort **entfällt die Etappe `Z3` vollständig** (sichtbar als „nach E1d verschoben" geführt, nicht gelöscht). **Auflage:** E1d zieht den exakten Merkmals-Test `tests/test_cli_adapter_trace.py:761-763` mit — er vergleicht das Merkmals-Dict per `assertEqual` gegen eine exakte Erwartung und fällt bei **jeder** Erweiterung der Liste; ohne den Nachzug bliebe ein roter Test zurück |
| 6 | **Alle drei Angaben statt nur `model`** | `model`, `rolle` **und** `cli` werden durchsuchbare Merkmale. *Grund:* derselbe Handgriff an derselben Liste, zweimal anfassen wäre teurer |

**✅ Hans-Entscheid 2026-08-28: Weg A „leicht".** Die Mitschrift der Regie wird
**beim Auswerten** einer Welle zugeordnet — über Sitzungs-Kennung, Zeitfenster
und die Anspruchs-/Branch-Historie. Der laufenden Sitzung wird **keine**
Wellen-Nummer live angeheftet. Das Zeitfenster beginnt beim **Anspruch (Claim)**.

**Bewusst nicht gebaut: der Plan-Start-Anker.** Damit bleibt die Denkarbeit der
Regie **vor** dem Anspruch unzugeordnet. Der modell-schwere Teil der Planung —
die Gegenchecks — ist über die Prüfungs-Nummer (`pruefung_id`) ohnehin erfasst;
offen bleibt allein die Router-eigene Denkarbeit davor.

#### ⏸ Park-Karte E1d — Claude-Einstellungsdatei (`.claude/settings.json`) samt Sperr-Test

*(neu 2026-08-30 — die Scope-Herausnahme aus Entscheid 3 oben)*

| Park-Feld | Wert |
|---|---|
| **Was** | Der Schalter-Block (`env`) in `.claude/settings.json`, der die Claude-Regie-Sitzung überhaupt zum Mitschreiben bringt, plus das Rollen-Etikett darin — **und der zugehörige Sperr-Test** (Deny-Test: `integrity_check.py` Check 4b grün, Secret-/Guard-Hooks feuern) |
| **Grund** | **Hans-Entscheid 2026-08-30: eigenes, separates Bau-Go.** Die Datei ist eine **Enforcement-Fläche** — sie regelt, was das Werkzeug darf und was nicht. Ein Bau daran gehört nicht in dasselbe Go wie ein Telemetrie-Umbau. Belegt unkritisch ist nur die Mechanik: der Deny-Generator lässt fremde `env`-Blöcke stehen und prüft allein `permissions.deny` (`scripts/generate_deny_policy.py:117-130`) — die **Entscheidung** darüber bleibt trotzdem bei Hans |
| **Nutzen, falls gebaut** | Erst damit sendet die **Claude**-Regie-Sitzung ihre eigene Mitschrift. Ohne die Datei bleibt der Claude-Zweig von E1d gebaut, aber stumm |
| **Risiko, wenn nicht** | Der blinde Fleck „was hat die Regie selbst getan" bleibt für **Claude** bestehen; der opencode-Zweig deckt ihn nur für opencode ab. Kein Datenverlust, keine Fehlmessung — die Lücke ist sichtbar, nicht still |
| **Trigger** | **Das eigene, separate Bau-Go von Hans für `.claude/settings.json`.** Kein technischer Trigger — es ist eine Entscheidung, keine Bedingung |
| **Review** | 2026-10-15 |
| **Wer** | set-r-3 |
| **Park-Artefakt** | diese Karte in diesem Bauplan (E1d) |

#### ⏸ Park-Karte E1d — Router-Denkarbeit vor dem Claim (Plan-Start-Anker)

| Park-Feld | Wert |
|---|---|
| **Was** | Zuordnung der Router-eigenen Denkarbeit **vor** dem Claim (Plan-Start-Anker) |
| **Grund** | Weg A gewählt (Hans-Entscheid 2026-08-28). Ausschlaggebend war die Messung am Konto vom selben Tag: **63 % aller Läufe tragen als Set „unbekannt", 73 % kennen ihre Welle nicht** — und das sind Läufe **nach** dem Claim. Die Zuordnungs-Lücke der Hauptphase ist damit um ein Vielfaches größer als die Vorphasen-Lücke, die der Anker schließen würde ([REFERENZ_…_Pruefdaten-Auswertung](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md)). Dazu: der Anker bräche die per Vertrag **zustandslose** Plan-Station (`docs/rules/WORKFLOW_BUILD.md:202`) und verlangte eine Cross-Set-Welle mit ungeklärtem Owner — die Prämisse „den Anker baut ohnehin ein anderes Set" ist belegt widerlegt (`plan/temp_reports/PLAN_E1d.md` §3) |
| **Nutzen, falls je gebaut** | die Planungs-Spalte des Dirigenten wäre lückenlos statt erst ab dem Claim |
| **Risiko, wenn nicht** | die Frage „welches Modell hat die Planung gemacht" bleibt für die Phase **vor** dem Claim unbeantwortbar. Für „wer hat gebaut" ohne Wirkung — Bau liegt immer **nach** dem Claim |
| **Trigger** | die Zuordnungs-Defekte **D1–D3** sind behoben **und** die Vor-Claim-Phase fällt dann noch als Lücke auf — **oder** ein anderes Set baut aus eigenem Antrieb einen Plan-Phasen-Anker |
| **Review** | 2026-10-15 |
| **Wer** | set-r-3 |
| **Park-Artefakt** | diese Karte in diesem Bauplan (E1d) |

#### 🔍 E1d — Spike-Befund F1: Resource-Merkmale brauchen einen `transform`-Prozessor

Der `attributes`-Prozessor der Collector-Konfiguration arbeitet **nur auf
Span-Merkmalen**. `ks.set`/`ks.rolle`, per `OTEL_RESOURCE_ATTRIBUTES` am
Sitzungs-Prozess gesetzt, sind aber **Resource**-Merkmale und kämen dort nie an.
Nur ein `transform`-Prozessor kann Resource → Span kopieren. Gebaut als
`transform/ks_resource` in `config/otel_collector.yaml`.

*(Nicht zu verwechseln mit der Frage **F1** zum Persona-Schutz in Ebene B unter
E7 — gleiche Kennung, anderer Zusammenhang.)*

#### 🔍 E1d — Befund `opencode.json`: „Quelle schweigt" (Recherche 2026-08-30)

**Urteil.** Auf die Frage *„kann `opencode.json` Prozess-Umgebungsvariablen
setzen?"* lautet die Antwort **„Quelle schweigt"** — im Konfigurations-Schema
existiert kein solcher Schlüssel. **`opencode.json` bleibt in E1d deshalb
unverändert.**

**Geprüfte Stellen:**

| Stelle | Ergebnis |
|---|---|
| `opencode.json` selbst | Schlüssel `$schema`, `instructions`, `mcp`, `permission`, `tools`, `plugin` — **kein Umgebungs-Block** |
| Schema `https://opencode.ai/config.json`, `$defs.Config.properties` (vollständig geholt) | **kein** `env`/`environment`/`vars` auf oberster Ebene |
| **Vier** env-artige Schlüssel im Schema (systematisch über die ganze Struktur nach `env`/`environment`/`vars`/`variables` gesucht, nachgemessen 2026-08-30) | **keiner** meint die OpenCode-Prozess-Umgebung: `$defs.McpLocalConfig.properties.environment` (Schema-Beschreibung wörtlich: „Environment variables to set when running the MCP server" → **MCP-Server**-Unterprozess) · `$defs.Config.properties.lsp.anyOf[1].additionalProperties.anyOf[1].properties.env` (**LSP**-Unterprozess) · `$defs.Config.properties.formatter.anyOf[1].additionalProperties.properties.environment` (ohne Beschreibung; steht im selben Objekt wie `command: string[]` → Umgebung des **gestarteten Formatierers**) · `$defs.ProviderConfig.properties.env` (`array of string` — nur Namen für einen **Anbieter**, setzt nichts) |
| `{env:VAR}`-Ersetzung (Plugin-README Zeile 159) | **liest** eine Variable, setzt keine |

**Belegter Ersatzweg — NICHT gebaut, Entscheidung offen bei Hans.** Das
Telemetrie-Plugin akzeptiert in `opencode.json` die Tuple-Form
`["@devtheops/opencode-plugin-otel", { … }]`; **Plugin-Optionen schlagen die
Umgebungsvariablen.** Beleg: das Schema erlaubt `plugin` als
`array of (string | [string, object])`; der installierte Code
`node_modules/@devtheops/opencode-plugin-otel/dist/index.js` wertet
`resolvedOptions` aus und fällt erst danach auf `process.env` zurück
(`spanAttributes`, `enabled`, `endpoint`, `protocol`); die Options→Env-Tabelle
steht in `node_modules/@devtheops/opencode-plugin-otel/README.md:116-158`.

**Einschränkung, die die Entscheidung trägt:** `opencode.json` ist eine von
**allen Sets geteilte** Datei — ein festes `ks.set=<set>` stünde für alle
Arbeitsordner gleich; der set-eigene Wert bräuchte weiterhin die
`{env:VAR}`-Ersetzung und damit doch eine Start-Umgebungsvariable.

#### ✅ E1d — Abnahme am Empfänger nachgeholt (gemessen 2026-09-02)

**In einfach:** Der Bau vom 30.08. (veröffentlicht als Commit `be6894f72`) war
durch Tests gedeckt — aber Tests prüfen nur, was unser eigenes Programm
losschickt, nicht was beim Anbieter **ankommt**. Diese Abnahme fehlte. Am
2026-09-02 ist sie nachgeholt worden: rein lesend, am echten Konto, Projekt
`ks-bau`. **Die drei neuen Angaben kommen an.**

| Frage | Befund (2026-09-02, LangSmith-Projekt `ks-bau`, nur lesend) |
|---|---|
| Ist die Welle beim Anbieter überhaupt auffindbar? | Filter `welle_id = W-LANGSTACK-E1D` liefert **9 Läufe** (`cli_adapter.run`), alle vom 2026-08-30: **ein Bau-Lauf** (12:56:34 UTC) und **acht Prüf-Läufe** aus drei Audit-Runden (Prüfungs-Kennungen `bf3cc77d23c1`, `4a80b4ae2fa6`, `734cdc85c4bd`) |
| Trägt ein einzelner Lauf die neuen Merkmale vollständig? | Beispiel-Lauf `bf3cc77d23c1`, Platz 0, 13:06:36.610 UTC trägt: `anlass=pruefung` · **`cli=opencode`** · **`model=openai/gpt-5.5-fast`** · `pruef_art=audit` · `pruef_platz=0` · `pruef_runde=1` · `pruef_versuch=0` · `pruefung_id=bf3cc77d23c1` · **`rolle=ks-pruefer`** · `set_id=set-r-3` · `welle_id=W-LANGSTACK-E1D` — **acht alte plus drei neue Felder** |
| Ist der Unterschied wirklich **genau** die drei? | **Vor dem Bau:** 100 Läufe (28.08. 23:07 – 30.08. 12:56 UTC) tragen zwei Muster — **87 ×** die acht alten Felder, **13 ×** vier Felder ohne Prüf-Block. **Nach dem Bau:** dieselben zwei Muster **plus** `cli` und `model` (**139 von 148 Läufen**) und `rolle` (**66 von 148**). **Kein weiteres Feld kam dazu, keines verschwand** |

**Randnotiz ohne Handlungsbedarf:** Neun Läufe aus dem Arbeitsordner `set-r`
(Welle `W-BAUSYS-S3-1-ADRESSE`, 30.08. 13:01–15:00 UTC) kamen **ohne**
`cli`/`model` an — dieser Arbeitsordner hatte den neuen Stand noch nicht
gezogen. Ab 30.08. 15:00 UTC tritt es nicht mehr auf.

#### 🔍 E1d — Befund: die CLI `agy` reicht keine Rolle durch (gemessen 2026-09-02)

**In einfach:** Das Merkmal `rolle` kommt an — aber nicht überall. Ein ganzes
Werkzeug, `agy`, gibt gar keine Rolle mit. **Wer später nach Rolle gruppiert,
sieht den Runner `agy` gar nicht** — er verschwindet aus der Auswertung, statt
als „ohne Rolle" gezählt zu werden. Das gehört in jede Auswertung, die diese
Achse benutzt.

**Gemessen:** von **148 Läufen** nach dem Bau tragen **66** eine Rolle, **82**
keine, **null** einen leeren Wert oder `unbekannt`. Werte: `ks-pruefer`
**64 ×** · `ks-recon-empirie` **1 ×** · `ks-recon-historie` **1 ×**.

**Die Lücke ist systematisch, nicht zufällig:** **54 Bau-Läufe** (`opencode`)
und **alle 18 `agy`-Prüf-Läufe** reichen keine Rolle durch; `opencode`-Prüf-Läufe
tragen sie fast immer.

**Einordnung:** Das ist die beim Bau bereits benannte Eintrage-Regel — optionale
Felder werden **nur bei wahrem Wert** gesetzt, ein fehlender Wert lässt den
Schlüssel ganz weg (Kommentar an `TRACE_METADATA_FELDER`,
`scripts/cli_adapter.py:283-287`). Neu ist nicht die Regel, sondern ihre
**Reichweite**: sie war unbekannt und trifft ein **ganzes Werkzeug
vollständig**.

**Wo die Ursache liegt:** **vor** der Metadaten-Projektion, im Aufruf, der dort
keine Rolle mitgibt — nicht in der Merkmals-Liste selbst. **Nicht behoben, nicht
geplant** — als Folgepunkt festgehalten.

#### 🔍 E1d — Befund: Kontra-Läufe kommen als „unbekannt" an (Beleg-Ergänzung, gemessen 2026-09-02)

Die Kontra-Prüfung `1da81d5accc9` (2026-08-30, 16:29:03 UTC, **2 Läufe**)
**existiert** in `ks-bau`, trägt aber `welle_id = "unbekannt"` und fällt deshalb
aus **jedem** Wellen-Filter heraus.

**Was daran neu ist:** Der Punkt war bisher nur **am Code** belegt (Fassung 37,
Fund b: `scripts/kontra.py` gibt weder `--welle-id` noch `--set-id` mit — null
Treffer). Jetzt ist er **an echten Daten** bestätigt. Der Board-Vorschlag von
set-r-7 dazu heißt `W-LANGSTACK-KONTRA-WELLEID`.

### E6 — Fehlerbilder entstehen von selbst

Der Anbieter wertet bis zu tausend Spuren aus und gruppiert sie zu wiederkehrenden Mustern — auf Wunsch nach Zeitplan. Unsere Disziplin „Fehlerbilder sammeln" ist heute Handarbeit und greift erst, wenn jemand das Muster **bemerkt**. Genau das ist zuletzt viermal schiefgegangen.

### E7 — Personas und Anweisungen in den Hub

Personas, Prompts und Skills bekommen echte Versionen mit Freigabe-Stufen und Rücksprung. Heute liegen sie als Dateien im Repo, bewacht von einer Schutzregel gegen versehentliches Zerschneiden.

**⚠ Diese Etappe berührt eine P0-Regel** — den Persona-Schutz. Sie braucht dafür Deine eigene Entscheidung, getrennt vom Bau-Go.

**Stand 2026-08-14 — die Frage ist größer geworden als die Etappe.** Zwei Dinge kamen dazu: Du hast die Schutzregel selbst auf den Prüfstand gestellt, und die KS-App wird eingefroren, während **KS 2.0** gebaut werden soll — die Personas dienen dort als Grundlage, ihre Rolle im neuen System ist aber offen (Hans-Entscheid 2026-08-12, festgehalten in `KONZEPT_SYS-BAUSYSTEM-01.md:13`).

**✅ Hans-Entscheid 2026-08-14: E7 ist ausgesetzt — und der Regel-Prüfstand bleibt hier drin.**

| Park-Feld | Wert |
|---|---|
| **Grund** | E7 würde regeln, wie 8 Persona- und 17 Rollen-Dateien versioniert werden, bevor feststeht, ob und in welcher Form es sie in KS 2.0 noch gibt |
| **Nutzen** | kein Umzug von Dingen, die danach anders aussehen; keine Regel-Neufassung auf einen Bestand hin, der sich ändert |
| **Risiko, wenn nicht** | gering — heute geht nichts verloren: die Dateien liegen versioniert im Repo, der Prüfsummen-Wächter läuft weiter, der Werkzeug-Schutz greift unverändert |
| **Trigger** | die Rolle der Personas in **KS 2.0** ist bestimmt |
| **Review** | 2026-09-14 |
| **Park-Artefakt** | diese Welle (`W-LANGSTACK-E7`) in diesem Bauplan |

**Der Prüfstand für die Schutzregel selbst ist Teil von E7, nicht eines eigenen Tickets** (Hans-Entscheid 2026-08-14: *„kein eigenes Ticket, das gehört ja hier mit rein"*). Erkenntnisse und die offenen Fragen dazu stehen in Ebene B unter E7 — sie werden **mit** dem Trigger wieder aufgerufen, nicht davor.

### E8 — Aus Dateien wird ein Gedächtnis 📋 (neu geschnitten 2026-08-12)

**Die alte Begründung ist gefallen, die Etappe ist dafür größer geworden.** Der Prüfer hat belegt, dass beim Start nicht alles geladen wird — nur ein Inhaltsverzeichnis. Damit war die Rechtfertigung „wir sparen Ladelast" hinfällig.

**Hans hat entschieden, und den Grund umgedreht:** *„Wie das heute ist, ist mir zu rudimentär. Das ist eine der Mammutaufgaben, dass wir Regeln, Lehren, etc. in ein komplexeres Memory/RAG System überführen."*

**Was heute da ist:** 109 Regel-Dateien in einem Ordner, ein von Hand gepflegtes Inhaltsverzeichnis, Lehren und Fehlerbilder in weiteren Dateien, dazu ein zweiter Erinnerungs-Ordner außerhalb des Projekts, der mit dem ersten nur zu einem Bruchteil überlappt. Gefunden wird darin, indem jemand das Verzeichnis liest und rät, welche Datei passt.

```
vorher:  Ordner voller Dateien + Verzeichnis von Hand -> jemand sucht und rät
nachher: ein Gedächtnis, das gefragt wird -> es antwortet mit dem, was gilt
```

**Drei Arten von Gedächtnis, und wir haben von allen dreien etwas** — das ist der Grund, warum ein reiner Sucher zu wenig wäre:

| Art | Was das bei uns ist |
|---|---|
| **Wissen** (semantisch) | die Regeln, die Referenz-Docs, die Modellkarten |
| **Erfahrung** (episodisch) | die Lehren, die Fehlerbilder, die Protokolle — „das ist schon mal schiefgegangen, so" |
| **Verhalten** (prozedural) | der Disziplin-Kern, die P0-Regeln — das, was immer mitläuft |

**Das ist keine Welle, das ist eine eigene Baustelle.** Klasse 4, mit eigenem Wellen-Schnitt und eigenem Fremdlösungs-Nachweis. Sie bleibt in diesem Plan als Platzhalter mit Richtung; geplant wird sie getrennt, wenn Phase 1 und 2 stehen.

> ⏭ **ABGETRETEN 2026-09-12** an Initiative **SYS-RAGMEM-01** (set-r-4), Hans-Go 2026-09-12 (set-r-3-Chat). E8 „Gedächtnis-Umbau/RAG-Achse" wird aus SYS-LANGSTACK-01 herausgeschnitten und dort getrennt geplant. Verkopplung: E1 erfüllt; Vektorspeicher-Entscheid/LangMem-Nachweis/RAG-Richter bleiben verfolgte Abhängigkeiten. Der E8-Inhalt hier bleibt als Richtungs-Record stehen (nicht gelöscht). Beleg: [MEMO_SYS-RAG-E8-CARVEOUT-01](../memos/MEMO_SYS-RAG-E8-CARVEOUT-01.md), scope_control §3 (4 Punkte beantwortet).

### ~~E9 — Anschluss an den Ablauf~~ ❌ gestrichen (Kontra 2026-08-12)

**War keine Welle, sondern ein Verweis.** Der Plan gab selbst zu, dass hier nichts gebaut wird. Der Anschluss ans Graph-Ticket wird ein Folgepunkt **dort**, bei set-r-2 — nicht eine Etappe hier.

### E10 — Der Abbau

Datei für Datei aus der Restnutzen-Liste. **Sie ist eine Urteilsliste, keine Abriss-Genehmigung** — jede Löschung bekommt ihre eigene Welle und ihr eigenes Go. Die klarsten Fälle stehen fest: elf Dateien haben keinen einzigen Aufrufer.

```
vorher:  39 Dateien Werkstatt, teils ohne Aufrufer
nachher: nur noch, was KS ausmacht — Regie, Bild, Video, DNA
```

### E1f — Die Mitschrift läuft von selbst und sagt, wer wo gearbeitet hat 🔨 (Bau-Go 2026-09-02, S0 gemessen 2026-09-03, Bau läuft)

Heute muss die Mitschrift der Arbeit in jeder Sitzung von Hand eingeschaltet werden, und die Aufzeichnung sagt nicht, aus welchem Arbeitsordner und in welcher Rolle gearbeitet wurde. Diese Welle schaltet die Mitschrift dauerhaft ein und gibt jedem Arbeitsordner sein Set-Etikett und seine Rolle mit. Zwei Merkmale bekommen dabei Namen, die der Empfänger versteht, und am Wellen-Abschluss kommt eine zweite Auswertung dazu: welche Modelle haben geplant, geprüft und gebaut.

| Bestandteil | Was es tut | notwendigkeit: |
|---|---|---|
| S0 | Absicherungs-Messung an einer zweiten, wegwerfbaren Aufzeichnungs-Instanz: welche Merkmale erreichen den Empfänger überhaupt? | muss — **erledigt 2026-09-03** |
| S1a | Die sechs Telemetrie-Schalter plus die Empfänger-Adresse als dauerhafte Windows-Benutzer-Variablen | muss |
| S1b | Set und Rolle pro Arbeitsordner beim Sitzungsstart mitgeben, nicht dauerhaft | muss |
| S2a | `tool_name` auf den Namen umbenennen, den der Empfänger versteht | muss |
| S2c (halbiert) | `agent_id` umbenennen — die zweite Hälfte des Paares fällt, siehe unten | muss |
| S2f | Den Prüfstand `tests/test_otel_collector.py` um die neuen Paare nachziehen | muss |
| S4a | Zweiter Auswertungs-Block im selben Modul: welche Modelle haben geplant, geprüft, gebaut | muss |
| S4c | Das Anbieter-Limit von 100 in der Ausgabe benennen, statt es zu verschweigen | muss |
| S4d | Fail-soft: kein Fehler dieser Auswertung darf einen Wellen-Abschluss stoppen | muss |

**Bewusst nicht gebaut:**

* **S1c** — der Inhalts-Schalter im Dauerbetrieb; durch die Kontra-Prüfung vom 2026-09-02 gestrichen, weil Dateipfade und Befehle eine neue Kategorie wären.
* **S2b (`query_source`)** — **gemessen: kommt beim Empfänger nicht an** (0 Treffer in der S0-Mitschrift, auch in keiner Präfix-Variante). Fällt ersatzlos, so im Plan vorab festgelegt.
* **die `parent_agent_id`-Hälfte von S2c** — **gemessen: kommt nicht an** (0 Treffer). Fällt ersatzlos.
* **S3 (S3a bis S3e)** — der Nachtrag der Vergangenheit; **gestrichen, Hans-Entscheid H5 vom 2026-09-03**, weil der Bestand nur Läufe der Sets A bis F bis zum 12.08. enthält und keinen einzigen Reno-Lauf.
* **S1d** — Start-Wrapper-Skript; verzichtbar, verworfen nach der Bias-Regel.
* **S1e** — weitere Inhalts-Schalter; verworfen, kommt nur über E2 wieder.
* **S2e** — `langsmith.trace.name` aus `tool_name`; verworfen, drei Gründe im Plan.
* **S3f** — Subagent-Ebene als Kind-Läufe; verworfen.
* **S4e** — Blättern über 100 Läufe hinaus; verworfen.
* **S4f** — Kosten- und Token-Zeile; verworfen.

#### 🧾 E1f — Start-Rezept S1b: Set und Rolle pro Arbeitsordner (2026-09-04)

S1b ist bewusst **keine Datei, kein Skript und keine dauerhafte Variable**, sondern **eine Zeile, die vor dem Sitzungs-Start im Arbeitsordner gesetzt wird** — sie gilt für die Sitzung, die aus genau dieser Shell gestartet wird, und verschwindet mit ihr. Einen sauberen automatischen Ort gibt es nicht; die geprüften und verworfenen Kandidaten stehen unten. Das Rezept steht hier, weil das Plan-Papier (`plan/temp_reports/PLAN_REGIE-SICHTBAR.md`) nicht nach main reist.

**Die Zeile (PowerShell, im jeweiligen Arbeitsordner, vor dem Start der Sitzung):**

```powershell
$env:OTEL_RESOURCE_ATTRIBUTES = 'ks.set=set-r-3,ks.rolle=router'
```

`OTEL_RESOURCE_ATTRIBUTES` ist eine OpenTelemetry-Standard-Variable — dieselbe Zeile wirkt deshalb für Claude- wie für OpenCode-Sitzungen. Der Übersetzer kopiert `ks.set`/`ks.rolle` als Resource-Merkmale auf jede Spur (`transform/ks_resource`, `config/otel_collector.yaml:129`); ein `attributes`-Prozessor könnte das nicht (Spike-Befund F1, E1d).

**Set-Wert aus dem Ordnernamen — mit der vorhandenen Ableitung, keine zweite gebaut** (`set_id_from_worktree`, `scripts/reno_orient.py:1403`; Muster `_(set-[a-z0-9-]+)$` auf den Ordnernamen):

| Arbeitsordner | Wert für `ks.set` | ausgeführt am 2026-09-04 |
|---|---|---|
| `G:/01_Agent_set-r-3` | `set-r-3` | `set_id_from_worktree('G:/01_Agent_set-r-3')` → `set-r-3` |
| `G:/01_Agent_set-a` … `G:/01_Agent_set-f` | `set-a` … `set-f` | `set_id_from_worktree('G:/01_Agent_set-b')` → `set-b` |
| `G:/01_Agent` (Hauptordner) | **kein `ks.set`** — Zeile nur mit Rolle: `$env:OTEL_RESOURCE_ATTRIBUTES = 'ks.rolle=router'` | Funktion liefert `None` — ein falsches Etikett wäre schlechter als ein leeres |

**Rollen-Wert:** `router` — der Wert, an dem die Herausrechnungs-Regel Regie-Läufe erkennt. Eine Konstante dafür gibt es nicht: `--rolle` am Adapter (`scripts/cli_adapter.py:2229`) meint die Datei-Rollen aus `.opencode/agent/` (anderer Begriff, dort liegt keine `router.md`); die Merkmals-Namen selbst trägt der Adapter in `TRACE_METADATA_FELDER` (`scripts/cli_adapter.py:300`, darin `rolle`) und `OPENCODE_SPAN_MERKMALE` (`scripts/cli_adapter.py:379`, darin `ks.set`).

**Geprüfte und verworfene Kandidaten für einen automatischen Ort (2026-09-04):**

1. **`env`-Block in `.claude/settings.json` / `.claude/settings.local.json`.** Beide Dateien sind im Repo **getrackt** (`git ls-files .claude/` führt beide) und damit über Git geteilt — ein eingetragenes `ks.set=set-r-3` träte in jedem anderen Arbeitsordner als falsches Etikett auf. Dazu der E1d-Befund: der Datei-Wert **ersetzt** einen Start-Wert komplett, und auch der kopflose Lauf liest die Datei — jeder von `cli_adapter.py` gestartete Claude-**Arbeiter** bekäme `ks.rolle=router` und verlöre sein eigenes `ks.set`/`ks.welle`/`ks.anlass` aus `_kind_telemetrie` (`scripts/cli_adapter.py:453`; Beleg `plan/_runtime/KONTRA_E1dNATIVE_prompt.md:101-104`). Die Datei steht außerdem unter einem eigenen, noch nicht erteilten Bau-Go (`plan/_runtime/BAU_E1d_aufgabe.md:26`).
2. **`opencode.json`.** Kann keine Prozess-Umgebungsvariablen setzen — im Schema gibt es auf oberster Ebene kein `env` (Befund des E1d-Audits, Update-Log Zeile 41 dieses Bauplans); auch sie ist eine geteilte Datei.
3. **`direnv` o. ä.** Auf dieser Maschine nicht installiert (gemessen 2026-09-04: `Get-Command direnv` ohne Treffer).
4. **Start-Wrapper-Skript.** Verworfen als S1d (Bias-Regel; bereits `PLAN_E1d-NATIVE.md` B5) — eine zweite Bauart neben dem bestehenden Start-Weg.
5. **Startpunkt im Bau-System, der pro Ordner läuft** (`scripts/reno_orient.py orient`, `scripts/session_briefing.py briefing`). Beide laufen als Unterprozess **in** der bereits gestarteten Sitzung; ein Kindprozess kann die Umgebung des Eltern-Prozesses nicht mehr ändern — die Telemetrie liest sie beim Prozess-Start.

**Grenze, bewusst (H2):** Wer die Zeile vergisst, sendet trotzdem (S1a), aber ohne Set- und Rollen-Etikett. Das ist Disziplin, kein Schloss — die Alternative (fest eingetragenes Set) wäre in jedem anderen Ordner falsch, und falsch ist schlechter als leer.

> ⚠ **Lücken-Vermerk zur Vorgänger-Welle (selbst nachgeprüft):** Die Welle `E1e` / `W-LANGSTACK-ZUORDNUNG-1` ist laut `docs/renovation/RENOVATION_PLAN.md` gebaut und veröffentlicht (Commit `6c49c0a39`), kommt aber in diesem Bauplan **nicht vor** — der Bauplan ist an dieser Stelle nicht nachgezogen.

#### 🔍 E1f — Befund: die S0-Messung (2026-09-03)

Bevor Merkmale umbenannt werden, wurde gemessen, welche davon beim Empfänger überhaupt ankommen. Dazu lief eine zweite, wegwerfbare Aufzeichnungs-Instanz auf Port 4319 — ohne jede Filterung, ohne Ausgang nach außen, während die Produktiv-Instanz auf 4318 unberührt weiterlief. Was in der Mitschrift steht, ist damit genau das, was angekommen ist.

Lauf-Zahlen: 6 Sendeblöcke · **16 Spans** · keine unparsbare Zeile · ein Subagent-Lauf war belegt enthalten (das Werkzeug `Agent` rief `Explore`, darunter hängen die Arbeitsschritte des Subagenten).

| Merkmal | Ergebnis | Folge |
|---|---|---|
| `tool_name` | **kommt an**, 2× (Werte `Agent`, `PowerShell`), Span-Attribut auf `claude_code.tool` | **S2a wird gebaut** |
| `agent_id` | **kommt an**, 3× (ein Wert), auf `claude_code.llm_request` und `claude_code.tool` | **S2c wird gebaut, aber nur zur Hälfte** |
| `subagent_type` | **kommt an**, 1× (Wert `Explore`), sitzt am **aufrufenden** `Agent`-Span, nicht an den Spans des Subagenten | **S2d bleibt geparkt** — es kam nur an, weil der Inhalts-Schalter in dieser einen Sitzung lief |
| `query_source` | **kommt NICHT an**, 0 Treffer, auch in keiner Präfix-Variante | **S2b fällt ersatzlos** |
| `parent_agent_id` | **kommt NICHT an**, 0 Treffer | **zweite Hälfte von S2c fällt ersatzlos** |

Die Namen stehen **unpräfixiert** in der Mitschrift — kein `claude_code.`-Präfix.

**Warum das Fehlen belastbar ist:** Der Subagent-Lauf war nachweislich vorhanden, es lag also genau die Lage vor, in der die zwei fehlenden Merkmale hätten auftauchen müssen — es ist kein Messfehler. Der Ausgang war im Plan **vorab** festgelegt: bei einer Teilmenge werden nur die angekommenen Namen umbenannt, die übrigen fallen mit Namensnennung, ohne Ersatzbau und ohne zweite Runde.

**Was der Verlust kostet — geprüft: wenig.** Für `parent_agent_id` nennt das Plan-Papier selbst nur einen Komfort-Vorteil gegenüber der Span-Verschachtelung (wörtlich: *„ohne dass jemand Bäume zählt"*); die Verschachtelung funktioniert gemessen, und die wichtigere Hälfte `agent_id` kommt an. Für `query_source` nennt das Plan-Papier **keinen** konkreten Auswertungs-Nutzen — die eine benannte Frage, woher ein Aufruf kam, trägt das angekommene `llm_request.context` mit (beobachtete Werte `interaction` und `tool`). **Offene Restlücke, ausdrücklich benannt:** ob `llm_request.context` die Werte von `query_source` eins zu eins abbildet, ist **nicht gemessen**. **Kein Rückbau nötig:** repo-weit erwartet kein Skript, kein Test und keine Konfiguration die zwei Namen (`config/otel_collector.yaml`: null Treffer).

**Datenschutz-Befund:** Die Mitschrift enthielt neben den Merkmalen auch `user.email`, `user.account_uuid` und `user_prompt` im Klartext. Das ist der belegte Grund, warum der Inhalts-Schalter `OTEL_LOG_TOOL_DETAILS=1` **nicht** in den Dauerbetrieb geht (Hans-Entscheid H3: ja, aber nur einmalig). Mitschrift und Wegwerf-Konfiguration werden nach diesem Eintrag gelöscht; dieser Auszug ist der bleibende Beleg.

#### ⏸ Park-Karte E1f — subagent_type durchreichen (S2d)

| Park-Feld | Wert |
|---|---|
| **Was** | Das Merkmal `subagent_type` beim Übersetzer auf den Namen umbenennen, den der Empfänger versteht — damit im Konto sichtbar ist, welche Sorte Subagent gearbeitet hat. |
| **Grund** | **Gemessen 2026-09-03:** das Merkmal kommt an, aber **nur** solange der Inhalts-Schalter `OTEL_LOG_TOOL_DETAILS=1` läuft. Der bleibt im Normalbetrieb aus (Hans-Entscheid H3: ja, aber nur für die eine Messsitzung). Ohne ihn gäbe es nichts umzubenennen. |
| **Nutzen, falls gebaut** | Die Sorte des Subagenten wäre am Lauf filterbar, ohne die Verschachtelung auszuwerten. |
| **Risiko, wenn nicht** | Gering. Dass überhaupt ein Subagent lief, zeigt die Verschachtelung weiterhin; nur die Sortenbezeichnung fehlt. |
| **Trigger** | Ein **neuer, eigener** Hans-Entscheid zum Dauerbetrieb des Inhalts-Schalters — ausdrücklich nicht Teil von H3. |
| **Review** | 2026-12-03 |
| **Wer** | `set-r-3` |
| **Park-Artefakt** | Diese Welle-Karte `E1f` in diesem Bauplan. |

#### ⏸ Park-Karte E1f — Verhältnis Regie zu Subagents (S4b)

| Park-Feld | Wert |
|---|---|
| **Was** | Am Wellen-Abschluss zusätzlich ausweisen, wie sich die Arbeit auf Regie und Subagents verteilt hat. |
| **Grund** | Zwei unabhängige Gründe. Erstens hängt es an `parent_agent_id`, und das kommt **gemessen nicht an** (S0 vom 2026-09-03, 0 Treffer). Zweitens war es schon vorher geparkt, weil es **nicht aus derselben Abfrage** zu haben ist wie der übrige Auswertungs-Block. |
| **Nutzen, falls gebaut** | Eine Zeile am Wellen-Abschluss, die zeigt, wie viel Arbeit delegiert wurde. |
| **Risiko, wenn nicht** | Gering. Die Angabe ist nachträglich über die Baumtiefe oder über Gruppierung nach `agent_id` herstellbar — mehr Rechenarbeit, aber **keine fehlende Datenlage**. |
| **Trigger** | Ein eigenes Bau-Go, zusammen mit einer Abfrage, die Zeitfenster und Rolle am Konto auswertet. |
| **Review** | 2026-12-03 |
| **Wer** | `set-r-3` |
| **Park-Artefakt** | Diese Welle-Karte `E1f` in diesem Bauplan. |

#### ✅ E1f — Hans-Entscheide

| # | Frage | Stand | Blockiert |
|---|---|---|---|
| **H1** | Die Park-Karte `.claude/settings.json` auflösen — durch Wegfall | offen | nichts |
| **H2** | Die Zwei-Teilung von S1: Senden dauerhaft, Etikett pro Arbeitsordner | offen | nichts |
| **H3** | Darf der Inhalts-Schalter `OTEL_LOG_TOOL_DETAILS=1` in der einen S0-Messsitzung laufen? | **✅ ja, einmalig (2026-09-03)** — Dauerbetrieb bleibt aus | war S0 — erledigt |
| **H4** | Aus wie vielen Arbeitsordnern soll gleichzeitig gesendet werden? | **✅ dauerhaft eingeschaltet (2026-09-04)** — Menge wird nach einem Monat am Konto nachgemessen, statt jetzt eine Quote zu erfinden | nichts |
| **H5** | S3 (Nachtrag der Vergangenheit) bauen, parken oder streichen? | **✅ gestrichen (2026-09-03)** — kommt nicht wieder | war S3 — erledigt |
| **H6** | Etappen-Kennung `E1f` bestätigen | offen | nichts |

**H1, H2, H4 und H6 blockieren nichts** — sie betreffen Buchführung, Reichweite und Namen und können mit der Welle mitlaufen.

**S1a ist gesetzt — was das heißt (Hans-Entscheid 2026-09-04):**

- Sieben Telemetrie-Schalter stehen als dauerhafte Windows-Benutzer-Variablen. Keine davon war vorher belegt, es wurde nichts überschrieben. Sechs davon setzt der Bau-Adapter ohnehin bei jedem Modell-Aufruf (`scripts/cli_adapter.py:347`) — neu ist, dass sie jetzt auch für die **Regie-Sitzungen** gelten. Der siebte ist das Ziel: `http://127.0.0.1:4318/v1/traces` — die eigene Maschine, kein Zugangsschlüssel in den Variablen.
- Nicht gesetzt ist `OTEL_LOG_TOOL_DETAILS`. Dateipfade, ausgeführte Befehle und Fertigkeits-Namen bleiben draußen (Hans-Entscheid H3 — einmalig für die S0-Messung, kein Dauerbetrieb).
- Der Eingabe-Wortlaut geht mit. Der Übersetzer entfernt ihn nicht, sondern benennt ihn um und reicht ihn weiter (`config/otel_collector.yaml:55`). Das ist so gewollt und Hans bekannt: LangSmith ist Hans' eigenes Konto, die Inhalte sind Bau- und Regie-Entscheidungen — und Geheimnisse können ohnehin nicht mitgehen, sie stehen unter der Geheimnis-Sperre und werden nie in eine Sitzung geladen.
- Ein sachlicher Restpunkt: Die Variablen gelten maschinenweit. Damit laufen auch Sitzungen außerhalb der Set-Ordner (zum Beispiel der Writers Room) in dieselbe Auswertung. Erkannt werden sie am fehlenden Set-Etikett — der Hauptordner und fremde Ordner bekommen bewusst **kein** `ks.set` (siehe Start-Rezept S1b).

#### 🔍 E1f — Lehre: eine Muss-Marke ohne aufgeschriebenen Nutzen

Der Bestandteil `S2b` (`query_source`) trug im Plan die Marke **muss** — also unverzichtbar —, begründet mit neun Wörtern (*„Sagt, woher ein Modell-Aufruf kam. 65 Läufe betroffen."*) und **ohne** jeden benannten Auswertungs-Nutzen: nirgends stand, welche Werte das Merkmal annimmt oder welche Frage damit beantwortbar würde. Entfernt hat den Bestandteil am Ende die **Messung**, nicht die Triage.

**Für künftige Pläne heißt das:** Eine `muss`-Marke sollte benennen, **welche Frage** ohne den Bestandteil unbeantwortbar bliebe. Tut sie das nicht, prüft sie nichts — sie behauptet nur.

### W-LANGSTACK-AUSWERT-1 — Die Auswertung wird lesbar gemacht ✅ (B1+B2 gebaut + veröffentlicht 2026-09-07, Commit `f78e5ceb4`)

Bis hierher schicken wir seit Wochen Bau- und Prüf-Daten an den Anbieter, aber
Hans kann daraus **nichts ablesen** — nicht weil die Anzeige fehlt (die bringt
der Anbieter fertig mit), sondern weil zwei der Angaben, nach denen man
gruppieren müsste, in vielen Läufen „unbekannt" heißen. Diese Welle schließt die
zwei verbliebenen Löcher.

```
vorher:  Diagramm „GO-Quote je Welle" -> riesiger Balken „unbekannt" daneben -> wertlos
nachher: jeder Lauf trägt seine Welle automatisch -> agy trägt seine Rolle -> die Balken zählen
```

**Was gebaut wurde, in zwei Ebenen.**

- **Laien-Ebene:** Zwei Handgriffe. Erstens holt sich jeder Lauf seine
  Wellen-Nummer künftig **selbst** aus dem gerade laufenden Anspruch (Claim) —
  vorher musste sie mitgegeben werden und fehlte deshalb bei jedem Kontra-Lauf.
  Zweitens bekommt das Werkzeug `agy` endlich seine **Rolle** in die Mitschrift,
  statt aus jeder Rollen-Auswertung zu verschwinden.
- **Technik-Ebene:** **B1** — `welle_id` wird aus dem aktiven Claim abgeleitet
  (`scripts/welle_locks.py:544` `welle_id_from_claim`), eingehängt im
  Gegencheck- und Adapter-Pfad (`cli_adapter.py`, `gegencheck.py`) mit einer
  Merker-Reißleine, falls kein Claim greift. **B2** — die `agy`-Rolle wird als
  Trace-Label im Gegencheck-Pfad mitgeschrieben; die A4-Ausnahme dazu steht in
  `KONZEPT_SYS-NEUTRAL-REST.md`. **216 Tests grün.** Das Audit-Tor gab
  **zweimal GO** (gpt-5.5-fast, Runde 1 + 2, jede mit eigenem Testlauf); der
  zweite Prüfer-Platz fiel in beiden Runden werkzeugbedingt aus (otel-Ausfall +
  kimi-Kontingent, belegt `docs/befunde/MEMO_Pruefer-Ausfaelle.md:851`).
- **B4** (die Diagramm-Definitionen selbst) steht als Referenz in
  [REFERENZ_…_Pruefdaten-Auswertung §8](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md) — kein Bau.

**Was noch aussteht — B3 wartet auf laufende Trace-Infrastruktur.** Der letzte
Schritt wäre die **Nachmessung am Konto**: zu belegen, dass `welle_id` und die
`agy`-Rolle beim Anbieter wirklich als **durchsuchbares** Merkmal ankommen —
so wie es bei E1d am 02.09. gemacht wurde. Das ist **nicht gelaufen und
blockiert**: Windows **Smart App Control** (erzwingend) blockt die
**unsignierte** Übersetzer-Programmdatei `otelcol-contrib.exe` (WinError 4551),
damit steht der Trace-Dienst still und es kommt nichts am Konto an. Das trifft
**alle Sets**. Ein offiziell signiertes otel-Windows-Build gibt es nicht
(OTel-Issue #1672 offen); das signierte Vendor-MSI (Bindplane) ist da, aber ob
es an Smart App Control vorbeikommt, ist ungewiss. **Hans-Entscheid 2026-09-07:
Code jetzt abschließen, B3 samt otel/SAC als getrackten Folgepunkt parken.**

#### ⏸ Park-Karte B3 — Nachmessung am Konto (welle_id/agy-Rolle als durchsuchbares Merkmal)

*(neu 2026-09-07 — Hans-Entscheid „Code jetzt abschließen")*

| Park-Feld | Wert |
|---|---|
| **Was** | Die Abnahme am echten Empfänger: belegen, dass `welle_id` (aus B1) und die `agy`-Rolle (aus B2) beim Anbieter als **durchsuchbares** Merkmal ankommen, und dass die „unbekannt"-Quote der Welle-Achse dadurch fällt |
| **Grund** | Die Nachmessung am Konto braucht einen **laufenden Trace-Dienst** — und der steht: Smart App Control blockt die unsignierte `otelcol-contrib.exe` (WinError 4551), nichts erreicht das Konto |
| **Nutzen, falls gebaut** | Erst die Nachmessung belegt, dass „nutzbar gemacht" real ist — dass die Diagramme sich mit echten Werten füllen statt mit „unbekannt" |
| **Risiko, wenn nicht** | Die Wirkung von B1+B2 bleibt eine **Behauptung** am Code, nicht am Empfänger belegt |
| **Trigger** | otel wieder lauffähig / Smart App Control gelöst (signiertes Build durchgelassen oder Ausnahme gesetzt) |
| **Review** | 2026-10-15 |
| **Wer** | set-r-3 |
| **Park-Artefakt** | diese Karte in diesem Bauplan (W-LANGSTACK-AUSWERT-1) |

> **otel/SAC ist Shared-Infra.** Der blockierte Übersetzer trifft jede
> Nachmessung am Konto, nicht nur diese Welle — der Folgepunkt gehört allen Sets.

---

## EBENE B — Tech-Details

### E0 — was gebaut wurde (Bau-Record)

**Dateien:** `scripts/langstack_probe.py` (785 Z, neu) · `tests/test_langstack_probe.py` (300 Z, neu) · Klasse 2 · 43 Tests grün.

**Vier Unterbefehle**, jeder mit `--trocken`: `pruefen` (Verbindung + Konto) · `datensatz` (anlegen/füllen) · `experiment` (Ziel-Funktion gegen den Datensatz) · `vergleich` (zwei Experimente nebeneinander).

**Ziel-Funktion ruft echte Modelle** über `scripts/cli_adapter.py`; das Aufruf-Muster ist aus `scripts/gegencheck.py:1191-1210` und `scripts/cli_adapter.py:1316-1372`, `:212` übernommen, nicht neu erfunden. Datensatz-Name `DATENSATZ_NAME = "ks-bauklassen-einstufung"` (`scripts/langstack_probe.py:85`). Bewerter ist ein **Code-Bewerter** — deshalb ohne Modell-Schlüssel lauffähig.

**Bekannter Mangel, offen:** Die Aufgabe ist unterbestimmt. `regeln/BAUKLASSEN.md:13-40` definiert die Klassen über Zeilen- und Datei-Zahlen, die in der einzeiligen Archiv-Beschreibung der Beispiele **nicht vorkommen**. Gemessen: 0.250 und 0.375 gegen ein Rateniveau von 0.20 — beide Modelle nahe am Zufall. Fix gehört zu E2 (Testfälle aus echten Läufen) oder in eine Aufgabe, deren Antwort im Text steht.

**Reissleine:** Skript ist additiv, kein bestehender Aufrufer berührt — Datei entfernen genügt.

**Offen:** das Prüf-Tor (`scripts/gegencheck.py`, zwei nativ-fremde Prüfer) ist auf diesen Bau **noch nicht gelaufen**.

### E1 — die Umstellung

**Der IST-Stand, gemessen:** `scripts/cli_adapter.py` hat 1.380 Zeilen; die Trace-Hülle aus `SYS-SICHTBARKEIT-01` liegt zusammenhängend in `:150-589` — rund **440 Zeilen** über `_trace_an` · `_trace_felder` · `_trace_ergebnis` · `_opencode_ereignisse` · `_trace_unterschritte` · `_mit_trace`. Der Aus-Schalter ist `LANGSMITH_TRACING`.

**Zielbild, getrennt nach Zweig** (seit der Teilung in E1a/E1b, Fassung 6 — der frühere Satz „für den `opencode`-Zweig bleibt sie unverändert bestehen“ war der Stand **vor** der Teilung und widersprach der Bau-Karte; Gegencheck Runde 2, `gpt-5.6-sol`):

* **E1a — Claude-Zweig:** Eltern-Span über das OpenTelemetry-SDK (`langsmith[otel]`, bereits installiert), drei Merkmale (`ks.set`, `ks.welle`, `ks.anlass`) unter `langsmith.metadata.*`, `TRACEPARENT` an das Kind, Übersetzer (Collector) davor. Die Ereignis-Auswertung aus `stderr` (`_opencode_ereignisse` `:383`, `_trace_unterschritte` `:435`) **entfällt hier**.
* **E1b — `opencode`-Zweig:** dieselbe stderr-Auswertung **entfällt ebenfalls**, aber auf anderem Weg — nicht durch OpenTelemetry (der Schalter liefert nichts, Messung IX), sondern weil die Werte fertig in der Sitzungs-Datenbank liegen (Messung X/XI). An ihre Stelle tritt ein **Abfrage-Baustein**. Was **bleibt**, ist allein die Zuordnung Lauf→Welle/Anlass — die zwei Angaben, die der Datenbank fehlen.

**Beide Zweige bauen dieselbe Merkmals-Benennung**; das ist der Grund, warum E1b hinter E1a hängt.

**Klasse 2. Vorbedingung:** keine offene. **Reissleine:** derselbe Schalter wie heute — ohne die Umgebungs-Variable ändert sich am Verhalten nichts; der alte Pfad bleibt bis zum Abbau als Zweig erhalten.

**Pre-Welle-Pflicht:** zwei nativ-fremde Gegenchecks (Klasse 2), Audit nach dem Bau.

*Laiennotiz: die Hülle spannt künftig nur noch den Rahmen; was drinsteht, liefert das Werkzeug selbst.*

#### ⚡ Messung 2026-08-11 (I) — die Werkzeuge schreiben selbst mit

Die **fertige Claude-Anbindung von LangSmith passt nicht**: `integrations/claude_agent_sdk/__init__.py:23` hängt an `ClaudeSDKClient` aus `claude_agent_sdk`; das Paket ist hier nicht installiert und keine unserer Dateien importiert es. Wir starten `claude.cmd` als eigenen Prozess.

| Was | Ergebnis |
|---|---|
| Claude Code sendet OpenTelemetry-Spuren direkt an LangSmith | **ja** — vier Spuren angekommen, `claude_code.interaction` als `chain`, `claude_code.llm_request` als `llm`, korrekt ineinander |
| Nötig dafür | `CLAUDE_CODE_ENABLE_TELEMETRY=1` · `CLAUDE_CODE_ENHANCED_TELEMETRY_BETA=1` · `OTEL_TRACES_EXPORTER=otlp` · `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=https://api.smith.langchain.com/otel/v1/traces` · Kopfzeilen `x-api-key` + `Langsmith-Project` |
| Stolperstein 1 | **Metriken und Protokolle müssen auf `none`.** Mit `OTEL_METRICS_EXPORTER=otlp` antwortet LangSmith durchgehend `404 — The requested path does not exist` |
| Stolperstein 2 | Ohne `CLAUDE_CODE_OTEL_DIAG_STDERR=1` scheitert die Ausfuhr **stillschweigend** — der erste Versuch sah erfolgreich aus und hat nichts gesendet |
| Was das liefert, das wir heute nicht haben | jeder Werkzeug-Griff, jeder interne Subagent, jeder Modell-Aufruf **innerhalb** des Laufs |

#### ⚡ Messung 2026-08-11 (II) — der gemeinsame Baum steht

**Zuerst der Fehlschlag, weil er die Bedingung erklärt.** Ein Lauf mit vorgegebener Eltern-Kennung (`TRACEPARENT`) kam **zweimal nicht an** — beim zweiten Mal mit eingeschalteter Diagnose und **ohne** Fehlermeldung. Die Kommandozeile hat gesendet, LangSmith hat verworfen: **ein Span, dessen Elternteil LangSmith nicht kennt, hat keine Wurzel und wird weggeworfen.** Gezielte Suche nach der abgeleiteten Kennung: null Treffer.

*Nebenbefund:* LangSmith bildet die 16-Byte-Spurkennung von OpenTelemetry auf eine UUID ab und behält dabei **nur die letzten 8 Byte** (`00000000-0000-0000-0e82-8884dbd42801`).

**Bedingung: beide Seiten müssen OpenTelemetry sprechen.** LangSmith bringt den Weg selbst mit — der Zusatz `langsmith[otel]` (`opentelemetry-api`, `-sdk`, `-exporter-otlp-proto-http`, alle ≥1.30). Kein Eigenbau, der vom Anbieter vorgesehene Zusatz. **Installiert.**

Ergebnis der Wegwerf-Messung, eindeutig:

```
ks.welle                        [chain]   <- unsere eigene Spur, mit ks.set / ks.welle / ks.anlass
  +- claude_code.interaction    [chain]   <- der Lauf im Werkzeug
     +- claude_code.llm_request [llm]     <- der Modell-Aufruf darin
```

**Drei Läufe, eine einzige Spur-Kennung.** Unser Rahmen ist die Wurzel, das Innenleben der Kommandozeile hängt darunter.

**Nebengewinn:** OpenTelemetry ist ein **herstellerneutraler Standard**, kein LangSmith-Format — die Mitschrift ist damit nicht an einen Anbieter gebunden, was zur KS-Linie „LLM-neutral" passt.

**Vorbehalt:** die Spuren sind laut Doku ausdrücklich **Beta** — Span-Namen und Merkmale können sich zwischen Versionen ändern.

#### ⚡ Messung 2026-08-11 (III) — bei `opencode` trägt der Weg NICHT

Gleicher Aufbau, gleiche Umgebungsvariablen, ein Aufruf.

| Was | Claude Code | `opencode` 1.18.10 |
|---|---|---|
| Sendet überhaupt | ja | **ja — 119 Spuren aus einem Aufruf** |
| Ein zusammenhängender Baum | ja, **1** Spur-Kennung | **nein — 17 getrennte Wurzeln** |
| Hängt sich unter unsere Spur | **ja** | **nein** — `TRACEPARENT` wird ignoriert |
| Modell-Aufrufe erkennbar | ja, `claude_code.llm_request` als Typ `llm` | **nein — null Läufe vom Typ `llm`**, alle 119 sind `chain` |
| Was drinsteht | Vorgang, Modell-Aufruf, Werkzeug-Griff, Subagent | Motor-Innenleben: `sql.execute` (19×), `FileSystem.readFileStringSafe`, `Config.get`, `AppProcess.run`, `Git.repo.discover` |

**Folge, präzisiert:** Claude-Zweig umstellen · `opencode`-Hülle **bleibt notwendig** (Fremdlösungs-Nachweis nach `WFB-FVE-01` damit erbracht) · **der Schalter greift je Werkzeug**, sonst überschwemmt `opencode` die Mitschrift.

#### ⚡ Messung 2026-08-12 (IV) — `opencode` lässt sich nicht zähmen, und es gibt nichts zu zähmen

Zwei Fragen in einem Lauf: **gibt es einen Filter**, und **war der Negativ-Befund echt** — oder hatte der Stapel-Ausfuhrer beim Beenden nur nicht mehr geleert (die Spuren endeten bei `SessionHttpApi.create`, die Agenten-Arbeit fehlte)?

**Gegen-Erklärung ausgeschlossen.** Zweiter Lauf mit `OTEL_BSP_SCHEDULE_DELAY=200`, `OTEL_BSP_MAX_EXPORT_BATCH_SIZE=16`, `OTEL_BSP_EXPORT_TIMEOUT=20000` — also so dicht geleert wie der Standard es zulässt. Der Auftrag war diesmal einer **mit Werkzeug-Griff** („lies `package.json` und nenne die Version"); der Lauf hat gearbeitet und geantwortet.

| | Lauf 1 (2026-08-11) | Lauf 2 (2026-08-12, dichte Ausfuhr) |
|---|---|---|
| Spuren | 119 | **125** |
| Typ `llm` | 0 | **0** |
| Getrennte Wurzeln | 17 | **16** |
| Modell-Aufruf sichtbar | nein | **nein** |
| Werkzeug-Griff sichtbar | nein | **nein** — obwohl der Lauf nachweislich eine Datei gesucht hat |
| Letzte Spur der Kette | `SessionHttpApi.create` | `SessionHttpApi.create` |

**Vollständige Namensliste ausgewertet** (alle 119 bzw. 125 Läufe, nicht gestichprobt): 64 bzw. 70 verschiedene Namen, ausnahmslos Motor-Innenleben — `sql.execute` (19×), `AppProcess.run`, `Config.*`, `FileSystem.*`, `Git.*`, `Npm.*`, `Project.*`, `Session*.create`, `http.server GET/POST`, `Flock.*`. Der einzige Name mit Modell-Bezug ist `ModelsDev.refresh` / `.fetchApi` — das ist das **Nachladen des Modell-Katalogs**, kein Modell-Aufruf.

**Filter-Suche in der Binärdatei** (1.18.10, 174 MB): 41 verschiedene `OTEL_*`-Variablen, darunter `OTEL_TRACES_SAMPLER` / `-_ARG` und die Stapel-Grenzen. **Kein namensbasierter Filter** — der OpenTelemetry-Standard kennt keinen; ein Stichprobenzieher würfelt, er wählt nicht aus.

> ⚠ **Der Satz „kein opencode-eigener Schalter", der hier stand, ist falsch und durch Messung IX ersetzt.** Es gibt einen — ich hatte nach Filtern gesucht statt nach einem Einschalter.

#### ⚡ Messung 2026-08-12 (IX) — der Schalter existiert. Er allein reicht nicht.

**Ein Recherche-Auftrag hat gefunden, was ich übersehen hatte.** Nachgeprüft, drei unabhängige Belege:

| Beleg | Befund |
|---|---|
| Offizielles Schema [opencode.ai/config.json](https://opencode.ai/config.json) | `experimental.openTelemetry` (boolean), wörtlich: *„Enable OpenTelemetry spans for AI SDK calls (using the 'experimental_telemetry' flag)"* |
| Unsere Binärdatei 1.18.10 | `experimental_telemetry:{isEnabled:W.experimental?.openTelemetry, functionId:"session.llm", tracer:x, metadata:{…sessionId…}}` — dazu `ai.streamText` (4×), `ai.toolCall` (6×), `gen_ai.system` (3×), `recordInputs` (1×) einkompiliert |
| Unsere `opencode.json` | Schlüssel `$schema`, `instructions`, `permission`, `tools` — **kein `experimental`-Block.** Der Schalter stand nie an |

**Die Messung stimmte, der Schluss war unbelegt** — gesendet wurde tatsächlich kein Modell-Span, aber „es gibt dort nichts zu kaufen" folgte daraus nicht. Zweiter Fall derselben Art an einem Tag; gehört zur Belegakte von `WFB-FVE-01`.

**Mit eingeschaltetem Schalter gemessen — und trotzdem nichts.** Konfiguration über `OPENCODE_CONFIG_CONTENT` nur für den einen Lauf mitgegeben (Repo-Datei unangetastet), Wirksamkeit über `opencode debug config` bestätigt: `"experimental": {"openTelemetry": true}` steht in der zusammengeführten Konfiguration. Echter Lauf mit Werkzeug-Griff:

| | ohne Schalter | **mit Schalter** |
|---|---|---|
| Spuren | 125 | **125** |
| `ai.streamText` / `ai.toolCall` | 0 | **0** |
| Typ `llm` oder `tool` | 0 | **0** |

**Beide Rest-Zweifel ausgeräumt, Ergebnis bleibt negativ (Hans-Entscheid 2026-08-12, „erst den Faden zu Ende messen"):**

| Variante | Spuren | `ai.streamText` / `ai.toolCall` | Typ `llm`/`tool` |
|---|---|---|---|
| 1.18.10, Schalter über die Umgebung | 125 | 0 | 0 |
| 1.18.10, **Schalter in `opencode.json`** — vom Modell im selben Lauf bestätigt gelesen | 118 | **0** | **0** |
| **1.18.16**, Schalter in der Datei (isoliert installiert, gemeinsame Installation unangetastet) | 168 | **0** | **0** |

*Die Zeichenketten-Zählung in beiden Binärdateien ist identisch* (`experimental_telemetry` 6× · `openTelemetry` 5× · `ai.streamText` 4× · `ai.toolCall` 6× · `session.llm` 1×) — die Instrumentierung ist in beiden Fassungen gleich einkompiliert und in beiden gleich wirkungslos.

**Stand: der Schalter ist echt, dokumentiert, aktiv — und liefert nichts.** Die Zeile wurde nach der Messung wieder aus `opencode.json` **entfernt**: eine Einstellung, die nachweislich nichts bewirkt, gehört nicht in eine Datei, die alle Sets erben. Wird sie später gebraucht (das Langfuse-Plugin setzt sie voraus), kommt sie mit dem dann tragenden Weg zurück.

**Weitere Wege aus derselben Recherche, belegt, noch ungeprüft:**

| Weg | Quelle | Wofür |
|---|---|---|
| Plugin-Haken `tool.execute.before/after`, `message.updated` | [opencode.ai/docs/plugins](https://opencode.ai/docs/plugins/) | eigener Abgriff — wäre Eigenbau |
| Fertiges Plugin `@devtheops/opencode-plugin-otel` | [DEVtheOPS/opencode-plugin-otel](https://github.com/DEVtheOPS/opencode-plugin-otel) | generisches OTLP, spiegelt die Claude-Code-Signale |
| Fertiges Plugin für Langfuse | [langfuse.com](https://langfuse.com/integrations/developer-tools/opencode) | setzt **denselben** Schalter voraus — Beleg, dass der Weg gedacht ist |
| `opencode export <id>` · `opencode stats` · `opencode db "<SQL>"` | lokale `--help` | Kosten und Token **nachträglich** aus der Sitzungs-Datenbank (`session.cost`, `tokens_input/output/cache_*`) |

#### ⚡ Messung 2026-08-12 (X) — die Daten liegen längst da, nur nicht als Spur

**Anlass:** wenn der Spuren-Weg nicht trägt, was liegt sonst vor? Zwei Wege geprüft.

**Weg 1 — die lokale Sitzungs-Datenbank.** `opencode db` ist ein dokumentierter Unterbefehl (`opencode db path` · `opencode db "<SQL>" --format json|tsv`), dazu `opencode stats` und `opencode export`. Gemessen an der echten Datenbank:

| Tabelle | Umfang | Was drinsteht |
|---|---|---|
| `session` | je Lauf eine Zeile | `agent` (**die Rolle**, z. B. `ks-pruefer`/`build`) · `model` mit Anbieter und Variante · `tokens_input/_output/_reasoning/_cache_read/_cache_write` · `cost` · Zeitstempel · Titel · `directory` (**welches Set**) |
| `message` | **21.266** | Rolle, Betriebsart, Modell, Anbieter, Token je Nachricht, Arbeitsverzeichnis |
| `part` | **113.649** | `tool` 37.434 · `reasoning` 26.381 · `step-start/-finish` 34.593 · `text` 12.401 · `patch` 2.788 |

**Stichprobe, wörtlich belegt:** ein `text`-Teil enthält den vollständigen Prüfer-Prompt („Rollen-Ansage (vorangestellt von gegencheck.py — verbindlich)…"); ein `tool`-Teil enthält Werkzeugname, Aufruf-Kennung, **Eingabe** (`filePath`, `limit`, `offset`) und **Ausgabe** im Klartext.

**Das ist mehr, als der Spuren-Weg je geliefert hätte.** Prompt, Antwort, jeder Werkzeug-Griff mit Ein- und Ausgabe, Token je Nachricht, Rolle, Set — für **alle sechs Sets** in einer Datei, rückwirkend.

*Zwei Einschränkungen, offen benannt:* `cost` steht durchgehend auf **0** — die Abo-Modelle melden keinen Preis; Kosten müssten aus Token und Modell gerechnet werden. Und die Tabellenform ist opencode-intern, also **kein zugesicherter Vertrag**; `export`/`stats` sind der dokumentierte Zugang auf dieselben Daten.

*Nebenbefund:* die zwei Prüfer, die heute ausfielen (`k3-256k`, `kimi-for-coding-highspeed`), stehen dort mit **0/0/0 Token** — die Datenbank protokolliert die Ausfälle mit.

**Weg 2 — das fertige Plugin `@devtheops/opencode-plugin-otel`.** Laut [Repository](https://github.com/DEVtheOPS/opencode-plugin-otel) erzeugt es Spuren für **Sitzung, Modell-Aufruf und Werkzeug-Ausführung** plus Messwerte `opencode.token.usage` (nach Art: input/output/reasoning/cacheRead/cacheCreation), `opencode.cost.usage`, `opencode.tool.duration` und Ereignisse `user_prompt`, `api_request`, `tool_result`. Einbau über `"plugin": ["@devtheops/opencode-plugin-otel"]` in der Konfiguration, Einstellung über `OPENCODE_ENABLE_TELEMETRY` / `OPENCODE_OTLP_ENDPOINT` / `OPENCODE_OTLP_PROTOCOL`. Es hängt an den Plugin-Haken, **nicht** am wirkungslosen eingebauten Schalter. *Ungeprüft:* ob es in unserem Aufbau tatsächlich läuft — das wäre eine Installation.

**Folge für `SYS-OPENCODE-SPUR-01`:** der Befund „dort gibt es nichts zu holen" ist **zurückgezogen** — er war doppelt falsch. Es gibt **zwei** gangbare Fremdlösungen, und die naheliegendere braucht überhaupt keine Spuren.

#### ⚡ Messung 2026-08-12 (XI) — was die Datenbank weiß und was nicht

**Frage-Antwort-Paare je Lauf: vorhanden.** Über `session` → `message` (`role`) → `part` (`type='text'`) lässt sich je Lauf die erste Nutzer-Eingabe und die letzte Assistenz-Antwort ziehen. Gemessen: **3.486 Nutzer-Nachrichten**, **8.757 Assistenz-Textteile**, zusammen rund **64 Millionen Zeichen**. Stichprobe über drei Prüf-Läufe: Frage (die Rollen-Ansage aus `gegencheck.py`) und Antwort stehen vollständig da, mit Modell und Token-Zahlen daneben. **Ein Lauf hatte keine Antwort — genau einer der Prüfer-Ausfälle.**

**Was die Datenbank NICHT weiß — die ehrliche Lücke:**

| Angabe | in der Datenbank? |
|---|---|
| Welches **Set** | 🟢 ja, über `directory` — 3.027 Sitzungen, sauber je Worktree getrennt |
| Welche **Rolle** | 🟢 ja, `agent` (`ks-pruefer`, `build`, …) |
| Modell, Anbieter, Variante, Token | 🟢 ja |
| Frage und Antwort | 🟢 ja |
| **Welche Welle** | 🔴 **nein** |
| **Welcher Anlass** (Bau/Prüfung/Panel/Abnahme) | 🔴 **nein** — nur mittelbar über die Rolle |

Das Feld `metadata` ist bei **allen 3.027** Sitzungen leer. Genau die zwei Angaben, die unsere Hülle beisteuert, fehlen dort.

**Folge:** Die eigene `opencode`-Hülle wird **nicht überflüssig, aber winzig.** Sie muss nur noch festhalten, welcher Lauf zu welcher Welle und welchem Anlass gehörte; alles Übrige — Modell, Token, Werkzeug-Griffe, Frage, Antwort — kommt aus der Datenbank. Aus einer Aufzeichnungs-Schicht wird eine Zuordnungs-Zeile.

**Nebenfund, nicht weiterverfolgt:** `OPENCODE_DIRECT_TRACE` schreibt eine lokale JSONL-Spur nach `<log>/direct/`. Gesetzt und einen Lauf gefahren — **es entstand keine Datei**; der Ordner existiert nicht. Entweder inert in diesem Build oder an anderem Ort. Kein Weg nach vorn ohne weiteres Graben.

**Urteil: der Bau halbiert sich nicht.** Ein Filter würde nichts nützen, weil das, was wir brauchen — welches Modell, mit welchen Token, wie lange, welcher Werkzeug-Griff — **gar nicht erst instrumentiert ist**. Die eigene `opencode`-Hülle bleibt notwendig; der Fremdlösungs-Nachweis nach `WFB-FVE-01` ist damit zweifach belegt statt einfach.

#### 📐 E1b geplant (2026-08-14) — der Eigenbau fällt weg, wenn ein Plugin trägt

**Gemessen, nicht zitiert:** `opencode` 1.18.10 / Node 24.18.0 · **3.298** Sitzungen, **125.564** Teile in der lokalen Datenbank · `metadata` bei **0 von 3.298** gefüllt · **kein** `plugin`-Eintrag in `opencode.json` · die stderr-Auswertung läuft nur für `--cli opencode` (`cli_adapter.py:1496`, Auswertung `:563-667`). Die Lücke ist unverändert: **Welle und Anlass** kennt die Datenbank nicht.

**Was sich seit dem 12.08. geändert hat.** Die Bau-Karte führte E1b als **Abfrage-Baustein (neu)** — Eigenbau. Das war richtig, **solange es keinen Empfänger für Spuren gab**. Seit E1a-2 läuft einer. Damit greift `WFB-FVE-01`: gibt es die Fähigkeit fertig, entscheidet **Hans** über Eigenbau, nicht der Router.

**Fremdlösungs-Nachweis** (alle drei Pflicht-Quellen geprüft):

| Kandidat | Urteil |
|---|---|
| **`opencode-langsmith-tracing`** (npm 0.1.2, 20.04.2026) | **Am nächsten dran, mit Vorbehalt.** Sendet Sitzung, Modell-Aufruf, Werkzeug-Griff, Token und Kosten **direkt** an LangSmith, Spuren-Ordnung ausdrücklich **kompatibel zu den Claude-Code-Plugins**. Aber: nennt `opencode 1.4.x`, **wir fahren 1.18.10** · ein Beitragender, drei Veröffentlichungen · bekommt den **LangSmith-Schlüssel** |
| **`@devtheops/opencode-plugin-otel`** (npm 1.5.1, 09.08.2026) | **Passt zum Bestand.** Spricht nur OpenTelemetry und sendet an eine OTLP-Adresse — **genau die, die seit E1a-2 lokal läuft**; die Umbenennung macht unser Übersetzer. Frischer gepflegt |
| **`opencode db`/`export`/`stats`** | **Der Rückfall.** Alles liegt da, rückwirkend — aber die Abfrage wäre **Eigenbau** |
| **LangGraph · LangChain** | **Nicht zuständig** — sie führen Abläufe aus bzw. schreiben mit, was *innerhalb* einer eigenen Anwendung passiert; unsere Läufe sind fremde Prozesse |
| **Langfuse** | **Nein** — anderer Anbieter, widerspricht der Initiative |

**Schnitt:** **E1b-0** Messung ohne Bau (beide Plugins installieren, je ein echter Lauf — trägt die Fassungs-Angabe? kommen Modell, Token, Werkzeug-Griffe an?) · **E1b-1** den Gewinner **in der gemessenen Einbau-Form** verdrahten, Welle und Anlass mitgeben · **E1b-2** Abbau der stderr-Auswertung, **erst nach** belegtem scharfem Lauf.

**Prüfstand.** **Kontra-Prüfung** (`glm-5.2` GO · `gpt-5.4` NO-GO): alle drei Bauteile gehalten, **ein Treffer** — E1b-1 hatte die Einbau-Form (`plugin`-Eintrag in `opencode.json`) vorweggenommen, obwohl lokale Plugins ohne diesen Schlüssel laden (`.opencode/plugins/` existiert, Beleg `BAUPLAN_SYS-NEUTRAL-OC-Reminder.md:52`); korrigiert. **Plan-Gegencheck, zwei Runden, beide mit gebundenem NO-GO — beide trafen:** Runde 1 fehlende `⚠ SCOPE-ÄNDERUNG`-Markierung, Runde 2 unvollständiger Fremdlösungs-Nachweis (LangGraph und LangChain fehlten). Beides behoben. **Die Abbruchgrenze ist erreicht; die letzte Korrektur ist ungeprüft** — die Vorlage geht als **blockierter Entscheidungspunkt** an Hans.

**Was Hans entscheidet:** (1) Darf **Fremd-Code** in den Bau-Läufen mitlaufen? Er sieht Prompts und Werkzeug-Ein-/Ausgaben, und einer der Kandidaten bekommt den LangSmith-Schlüssel. (2) Welcher Weg, falls beide laufen?

**Anschluss, nicht Teil dieser Etappe:** `opencode-langsmith-tracing` beansprucht Kompatibilität zu den Claude-Code-Plugins. Trägt das, wäre es zugleich ein Kandidat für die offene E1a-2-Frage (Claudes Aufzeichnung steht neben unserer statt darunter).

##### ⚡ Messung 2026-08-14 (XIV) — E1b-0, erster Kandidat: er trägt

**Hans-Erlaubnis für die Installation erteilt.** Gemessen wurde
`@devtheops/opencode-plugin-otel` 1.5.1, eingetragen als `plugin`-Eintrag in
`opencode.json`, eingeschaltet über `OPENCODE_ENABLE_TELEMETRY` mit Ziel
`http://127.0.0.1:4318` — dem Übersetzer aus E1a-2.

| Frage | Ergebnis |
|---|---|
| Läuft es auf **unserer** Fassung (1.18.10)? | **Ja** — der Fassungs-Vorbehalt betraf den anderen Kandidaten |
| Kommen Spuren an? | **Ja** — 2 angenommen, 2 gesendet, 0 abgelehnt, 0 Fehlschläge |
| Erscheinen sie bei LangSmith? | **Ja** — `opencode.session` (chain) und `opencode.llm` (llm), **ohne** den Waisen-Griff, den Claude Code braucht |
| **Token?** | **Ja — 40.785 / 7.** Genau das, was heute fehlt (Messung VI: überall 0) |

**Damit ist der Eigenbau-Rückfall vorerst vom Tisch:** die Fähigkeit, die E1b
bauen wollte, liefert ein fertiges Zusatzprogramm — über denselben Übersetzer,
der für Claude Code schon läuft. Das Plugin spiegelt laut eigener Beschreibung
**dieselben Signale wie Claude Codes Mitschrift**; die Umbenennungs-Tabelle im
Collector gilt damit für beide Zweige.

##### E1b-0 abgeschlossen — beide Kandidaten gemessen

**Beide laufen auf `opencode` 1.18.10** — auch der zweite, trotz seiner
Fassungs-Angabe „1.4.x". Ein Lauf **mit** Werkzeug-Griffen (`glob` + `read`)
wurde je Kandidat gefahren.

| | **`@devtheops/opencode-plugin-otel`** | **`opencode-langsmith-tracing`** |
|---|---|---|
| Läuft auf 1.18.10 | ✅ | ✅ |
| Werkzeug-Griffe sichtbar | ✅ `glob`, `read` als eigene Einträge | ✅ dieselben, mit `call_id`, `preview` |
| **Token** | ✅ **40.785 / 7** | ❌ **0 / 0** in dieser Messung |
| Eigene Merkmale mitgebbar | ✅ `OPENCODE_SPAN_ATTRIBUTES` — **aber** LangSmith verwirft unbekannte Namen (Messung VII), also Umbenennung im Übersetzer nötig | reiche eigene Angaben (`thread_id`, `agent`), unsere zwei ungeprüft |
| **Eltern-Faden** | ✅ **`OPENCODE_TRACEPARENT`** — belegt: mit erfundenem Eltern-Wert wurden alle Spuren zu Waisen und verworfen, also **hat das Plugin ihn übernommen** | ungeprüft |
| LangSmith-Schlüssel nötig | **nein** — es spricht nur OpenTelemetry, den Schlüssel hängt unser Übersetzer an | **ja** |
| Pflege | 1.5.1 vom 09.08.2026 | 0.1.2 vom 20.04.2026, ein Beitragender |

**Der wichtigste Fund: der gemeinsame Baum ist auf diesem Zweig möglich.** Was
Claude Code **nicht** kann — den mitgegebenen Faden übernehmen (Messung XIII) —
kann `opencode` mit dem OTel-Plugin. Die Verkettung `unsere Hülle →
opencode.session → Modell-Aufruf → Werkzeug-Griff` ist damit erreichbar.

**Router-Empfehlung: `@devtheops/opencode-plugin-otel`** — Token kommen an, kein
Schlüssel wandert an fremden Code, frischer gepflegt, und er nutzt den
Übersetzer, der ohnehin läuft. **Die Wegwahl trifft Hans.**

**Offen für E1b-1:** unsere zwei Angaben (Welle, Anlass) brauchen eine
Umbenennungs-Regel im Übersetzer, damit LangSmith sie annimmt — derselbe
Mechanismus wie bei den Token, nur eine weitere Zeile.

**Ein Nebenbefund, der Hans' offene E2-Frage berührt:** das OTel-Plugin trägt
den Prompt **immer** in der Spur (`input.value`), unabhängig vom Schalter für
Protokoll-Ereignisse — abschaltbar nur, indem man die Spuren ganz abschaltet.
Wer diesen Weg wählt, entscheidet damit zugleich, dass Prompts beim Anbieter
landen.

**Messzustand zurückgesetzt:** `opencode.json` ist unverändert, beide
Installationen liegen unter `node_modules/` (ignoriert). **Kein Fremd-Code
läuft derzeit mit.**

**Messzustand zurückgesetzt:** der `plugin`-Eintrag ist wieder aus
`opencode.json` entfernt, die npm-Installation liegt unter `node_modules/`
(neu in `.gitignore`, gehört nicht ins Repo). **Kein Fremd-Code läuft derzeit
in unseren Bau-Läufen mit.**

#### ✅ E1b-1 gebaut (2026-08-14) — der `opencode`-Zweig hängt am Übersetzer

**Gebaut:** `opencode.json` (Plugin-Eintrag) · `scripts/cli_adapter.py`
(`opencode`-Ast der Kind-Telemetrie) · `config/otel_collector.yaml`
(Umbenennung der drei `ks.*`) · Tests. **Audit-Tor 2 × GO**
(`zai-coding-plan/glm-5.2`, `openai/gpt-5.6-luna`), **67 Tests grün**,
Konfiguration validiert.

**Scharf gemessen:** `opencode.session` und `opencode.llm` erscheinen bei
LangSmith mit **41.171 / 5 Token** — und mit **allen drei eigenen Angaben**:
`ks_welle=W-LANGSTACK-E1B-1`, `ks_set=set-r-3`, `ks_anlass=smoke`. Damit ist
die Lücke geschlossen, die Messung XI benannt hatte: die Datenbank kennt Welle
und Anlass nicht — jetzt trägt die Spur sie.

##### ⚡ Messung 2026-08-14 (XV) — der Eltern-Faden scheitert an der Reihenfolge

Der erste Bau setzte `OPENCODE_TRACEPARENT` auf unsere laufende Hüllen-Spur, um
den gemeinsamen Baum zu bekommen. Ergebnis: **4 Spuren beim Übersetzer
angenommen, 4 gesendet, 0 Fehlschläge — und bei LangSmith keine einzige.**

**Ursache: die Reihenfolge, nicht das Plugin.** Unsere Hüllen-Spur wird erst am
**Ende** des Laufs gesendet; die Kind-Spuren treffen vorher ein und sind in
diesem Moment Waisen. LangSmith verwirft sie still mit 2xx.

**Damit steht der Befund zum gemeinsamen Baum vollständig — beide Zweige
scheitern, aus verschiedenen Gründen:**

| Zweig | Warum kein gemeinsamer Baum |
|---|---|
| **Claude Code** | übernimmt den mitgegebenen Faden **gar nicht** (Messung XIII) |
| **`opencode`** | übernimmt ihn **korrekt** — aber der Elternteil kommt zu spät (Messung XV) |

**Griff:** Faden nicht setzen. Ankommen schlägt Verkettung; beide Zweige bilden
je einen eigenen Baum. **Der gemeinsame Baum ist damit eine eigene Etappe** —
und für `opencode` hätte sie eine benennbare Lösung: die Hüllen-Spur früher
senden. Das berührt die Trace-Hülle aus E1a-1 und gehört nicht in diese Welle.

**Offen, ohne Wirkung auf den heutigen Betrieb:** das Plugin muss als npm-Paket
vorliegen; die Messinstallation lief mit `--no-save` und ist flüchtig. Eine
feste Installation gehört in E1b-2 oder in den Betriebs-Aufbau.

#### ✅ E1b-2 gebaut (2026-08-15) — Abbau, und der stille Ausfall ist zu

**Anlass war ein echter Vorfall, kein Vorsichts-Bau.** Der Übersetzer-Dienst
lief eine Zeit lang nicht — **über zwei Stunden kam bei LangSmith nichts an, und
niemand hat es gemerkt.** Die Läufe liefen normal durch, die Mitschrift blieb
einfach leer. Erst Hans' Frage „warum sehe ich die Token nicht?" brachte es ans
Licht. Nach dem Neustart war der nächste Lauf sofort da (42.405 Token).

**Zweiter stiller Weg, im selben Zug gefunden:** ohne installiertes npm-Paket
greift der `plugin`-Eintrag in `opencode.json` **wirkungslos** — gemessen: Lauf
ohne `node_modules` erzeugte keine einzige Spur, ohne jede Meldung.

**Gebaut:**

* **Abbau restlos** — `_opencode_ereignisse`, `_trace_unterschritte`, die drei
  regulären Ausdrücke, der `ereignisse`-Slot und die Aufrufstelle sind aus
  `cli_adapter.py` verschwunden (`grep`: **0 Treffer**). Damit endet die
  Doppel-Aufzeichnung; die Etiketten ohne Nutzlast aus Messung VI sind Geschichte.
* **`package.json` (neu)** — die Abhängigkeit ist **deklariert** statt
  vorausgesetzt. Kein Notweg pro Aufruf.
* **`otel_collector.py ensure`** — startet den Dienst, wenn er nicht läuft, und
  prüft dabei **echte Erreichbarkeit** (Verbindung auf `127.0.0.1:4318`) statt
  nur die PID-Datei; eine verwaiste Datei sah vorher „gesund" aus. `status`
  zeigt jetzt Prozess **und** Erreichbarkeit.
* **Laute Meldung im Adapter** — fehlt der Dienst bei eingeschalteter
  Mitschrift, steht **eine** Zeile mit Folge und Abhilfe im Fehlerkanal:
  *„Übersetzer-Dienst antwortet nicht … die Mitschrift dieses Laufs geht
  verloren. Start: `python scripts/otel_collector.py ensure`."* **Fail-open** —
  der Lauf läuft weiter, die Mitschrift blockiert nie einen Bau.

**Abnahme:** 78 Tests grün · Abbau per `grep` belegt · Warn-Zeile im scharfen
Lauf nachgemessen · **Audit-Tor 2 × GO** (`openai/gpt-5.4`, `opencode/mimo-v2.5-free`).

**Bewusst nicht gebaut** (Hans-Entscheid „keine Ausfall-Erkennung vorbauen"):
kein Wächter, keine Neustart-Schleife, kein Dienst-Start aus dem Adapter heraus.
**Weiterhin offen:** der Dienst startet nicht beim Anmelden von selbst — wer die
Mitschrift will, ruft einmal `ensure`.

**Damit ist E1 komplett:** beide Werkzeuge schreiben selbst mit, unsere Hülle
trägt nur noch die Zuordnung, und ein Ausfall ist sichtbar statt still.

#### ✅ E1b-3 gebaut (2026-08-15) — der Lauf holt sich den Dienst selbst

**Hans-Entscheid:** *„ensure will auch nicht ich machen. Das sollten einfach die
Sets machen."* Seit E1b-2 meldete der Adapter nur, dass der Übersetzer fehlt —
jemand musste die Meldung lesen und einen Befehl tippen. Das entfällt.

**Gebaut:** die Start-Logik liegt als importierbare Funktion in
`otel_collector.py` (**eine** Logik, zwei Zugänge: Unterbefehl und Adapter); der
Adapter ruft sie **einmal** je Lauf, wenn die Mitschrift an ist und der Dienst
nicht antwortet. **Fail-open** — scheitert der Start, läuft der Lauf weiter, die
Meldung nennt den Grund. **Kein Wächter, kein Neustart-Automatismus** (Entscheid
vom 14.08. bleibt), **kein Eingriff außerhalb des Projekts** — bewusst kein
Autostart über die Windows-Anmeldung, der nur auf einem Rechner gälte und einen
späteren Absturz nicht auffängt.

**Scharf gemessen:** Dienst gestoppt → der nächste Lauf meldet *„Uebersetzer-Dienst
fehlte und wurde gestartet"*, und die Mitschrift **desselben** Laufs kommt an.
**83 Tests grün.**

##### Die Prüfkette — drei Runden, zwei Treffer, ein Rest

| Runde | Befund | Ausgang |
|---|---|---|
| 1 | „kein Warten in Runden" sei verletzt | **Meine Auflage war enger als gemeint** — ein begrenztes Warten auf Bereitschaft ist kein Wiederholungs-Versuch. Prüfpunkt präzisiert, Code unverändert |
| 2 | **Echter Mangel:** die benannte 5-Sekunden-Grenze deckte nur das Warten, **nicht den Start** — ein hängender Start (z. B. blockiertes Dateisystem auf `G:`) blockiert beliebig lange | **Behoben.** Die Frist umfasst jetzt den ganzen Vorgang; die Skizze des Prüfers selbst nachgefahren: **4,02 s statt 6 s**, mit benanntem Fehlschlag-Grund |
| 3 | **Restbefund:** der **letzte** Erreichbarkeits-Griff startet knapp vor Fristende und darf danach noch bis zu **0,2 s** blockieren — gemessen 0,297 s statt 0,1 s | **Offen.** Bagatelle gegen eine 5-Sekunden-Grenze (der zweite Prüfer derselben Runde nannte es *„begrenzt, nicht der beklagte Hänger"* und urteilte GO) — aber **Abbruchgrenze von drei Runden erreicht: Entscheid bei Hans** |

**Der Fix wäre klein:** dem letzten Griff die **Restfrist** als Zeitgrenze geben
statt der festen 0,2 s. — **Hans-Entscheid 2026-08-15: abgehakt.** Der Überhang bleibt als dokumentierte Bagatelle stehen; er ist begrenzt und trifft nur den ungünstigsten Moment. **E1b-3 gilt damit als abgeschlossen.**

#### 🚀 E3a-1 in Betrieb genommen (2026-08-15) — und der erste Lauf bestätigt das Kernproblem

**Anlass: Hans' Frage „wo stehen wir mit Tempo, Verbrauch, Qualität?"** Beim
Nachmessen kam heraus: der Datensatz `ks-bau-aufgaben` **existierte beim
Anbieter nicht**. E3a-1 hatte das Programm gebaut, seine Fälschungssicherheit
über sieben Runden geprüft — aber **nie ausgeführt**. Dasselbe Muster wie beim
Richter am 12.08.: Rahmen gebaut, Inhalt nie eingefüllt.

**Jetzt in Betrieb:** Datensatz `749482ed` mit **6 Beispielen** angelegt · erstes
Experiment `ks-bau-opencode-openai-gpt-5-5-7289a3b0` gefahren, **6 Aufgaben in
1:54 min**.

**Ergebnis: 6 von 6 volle Punktzahl.** Das ist kein Erfolg, sondern der Beleg
für die Prämisse dieser Etappe: **die Einzelnote trennt nicht.** Genau dieselbe
Lage wie im alten Prüfstand (215 von 240 mit voller Punktzahl) — und genau der
Grund, warum das Konzept den **Paarvergleich** (E3a-3) vorsieht. Ein erster Lauf
kann das nicht beweisen, aber er widerspricht der Annahme nicht.

**Was damit steht:** Tempo und Verbrauch je Modell kommen aus der Mitschrift
(E1a-2/E1b-1), die Qualitäts-Kette läuft nachweislich durch. Was fehlt, ist ein
Maß, das bei Gleichstand noch etwas sagt.

**Lehre, über diese Welle hinaus:** Die Regel „vor ✅ komplett den echten
Aufruf-Pfad real durchspielen" (`WORKFLOW_BUILD.md` §8 Punkt 4) existiert und
hat denselben Belegfall — sie griff hier nicht, weil sie **Disziplin ohne Tor**
ist und ihre Bedingung („Bauteil, das andere benutzen") als nicht erfüllt gelesen
wurde. **Kein Prüf-Tor der Kette fragt, ob das Gebaute in Betrieb ist.**

#### ✅ E3a-3 gebaut und in Betrieb (2026-08-15) — die erste echte Rangfolge

**Gebaut:** neuer Unterbefehl `vergleich --experiment-a --experiment-b`
(`scripts/langstack_bau.py:800-860`). Zwei bereits gelaufene Experimente über
denselben Datensatz treten paarweise gegeneinander an; der Vergleich selbst
kommt vom Anbieter (`evaluate_comparative`), **kein Eigenbau** (`WFB-FVE-01`).
Die Reihenfolge wird vertauscht (`randomize_order=True`) — Modelle bevorzugen
messbar das zuerst Gezeigte; ohne Tausch misst man die Position statt der
Qualität. **Die von Hans freigegebene Rubrik steht wörtlich als benannte
Konstante** (`:114-129`): allgemeine Lösung schlägt auf die Testfälle
getrickste, bei Gleichstand die einfachere.

**In Betrieb genommen (nicht nur gebaut):** zweites Experiment
`ks-bau-opencode-openai-gpt-5-4-2f155fcd` gefahren (6/6 in 1:57 min), dann der
Vergleich gegen `…gpt-5-5-7289a3b0`. **Ergebnis: 3 : 2 : 1 für gpt-5.5, null
nicht auswertbare Fälle.** Damit ist die Prämisse der Etappe belegt und
zugleich eingelöst: **beide Modelle hatten 6/6** — die Einzelnote sagte
nichts, der Paarvergleich liefert eine Rangfolge.

**Drei Prüfrunden, zwei echte Funde — beide an derselben Stelle:**

| Runde | Fund | Warum es zählt |
|---|---|---|
| 1 | Die Bilanz zählte die **Anzeigestelle** statt des Experiments | Da die Reihenfolge absichtlich vertauscht wird, war „A=4" eine beliebig gemischte Zahl. Die Punkte an den Anbieter waren korrekt (nach Lauf-Kennung) — **nur die Zahl, die Hans liest**, war falsch. Fix: Zuordnung über `run.session_id` |
| 2 | Nicht zuordenbarer Lauf fiel **aus der Zählung** und konnte **doppelt** als „nicht auswertbar" verbucht werden | Die Summe der drei Spalten stimmte dann nicht mehr mit der Zahl der Aufgaben überein. Fix: eine Regel überall — nicht auswertbar = Gleichstand + genau ein Vermerk |

Beide Funde kamen von den Prüfern, nicht aus dem Bau. **Runde 3: 2 × GO.**
39 Tests grün, `plan/temp_reports/AUDIT_E3A3_R3_out.log`.

**Werkzeug-Ausfall am Rand, zweiter Belegfall am selben Tag:**
`zai-coding-plan/glm-5.2` hing beim Bau 357 s ohne Ausgabe und lieferte beim
Experiment-Lauf in **über zehn Minuten kein einziges** von sechs Ergebnissen
(Lauf blieb auf `pending`). Beide Male auf `openai/gpt-5.5` bzw. `gpt-5.4`
ausgewichen. Gehört in `docs/befunde/MEMO_Pruefer-Ausfaelle.md` — **die Datei
ist derzeit von set-r-4 belegt**, Eintrag steht aus.

#### ✅ E3a-2 gebaut und scharf gefahren (2026-08-16) — der Richter trennt nicht, und das ist das Ergebnis

**Gebaut:** ein zweiter Bewerter neben den Testtafeln. Die Tafeln fragen *ist es
korrekt?*, der Richter fragt *ist es allgemein gelöst — oder auf die sichtbaren
Testfälle hin getrickst?* Vier Stufen 0..3, **Rubrik von Hans wörtlich
freigegeben** und als benannte Konstante abgelegt. Beide Bewerter laufen im
selben Experiment unter eigenem Schlüssel; der Code-Bewerter aus E3a-1 ist
unberührt.

**Scharfer Lauf (`ks-bau-opencode-openai-gpt-5-4-e28b1159`), 6 Aufgaben:**
**5 × Stufe 3, 1 × nicht auswertbar.** Keine einzige Abstufung.

**Damit ist der vorab genannte Einwand bestätigt.** Vor dem Bau stand als
Vorbehalt im Chat: *die Einzelnote hat bei uns ein Trennschärfe-Problem, ein
Richter könnte dasselbe tun.* Die vier Stufen waren der Versuch, das zu
umgehen — er ist gescheitert. **Der Schluss ist nicht „der Richter ist
kaputt", sondern: bei sechs sauber gelösten Aufgaben gibt es nichts zu
trennen.** Genau deshalb existiert der Paarvergleich, und genau deshalb bleibt
er das Mittel für eine Rangfolge.

**Was der Richter trotzdem beiträgt:** Er misst eine **andere Eigenschaft** als
die Tafeln. Sobald eine Lösung wirklich trickst — der belegte Fall aus dem alten
Prüfstand —, schlägt er an, wo die Tafeln grün melden. Der Wert zeigt sich am
schlechten Kandidaten, nicht am guten.

**Der eine nicht auswertbare Fall ist ein Beleg, kein Mangel:** Der Richter
antwortete ohne führende Stufe. Der Lauf hat **keine Note erfunden**, sondern
laut gemeldet und den Fall in der Bilanz geführt — genau wie gebaut. Eine
Mittelnote an dieser Stelle wäre eine stille Fälschung gewesen.

**Vier Prüfrunden:**

| Runde | Fund |
|---|---|
| 1 | Die Stufen-Erkennung war zu eng: `2) sauber` und `3— allgemein` galten als unlesbar, obwohl der Richter sauber geantwortet hatte. Fix: führenden **Ziffernblock** lesen statt am Wort-Ende Zeichen abschneiden — `10` bleibt dabei korrekt unlesbar statt zu „Stufe 1" zu werden |
| 2 | Drei vom Audit selbst verlangte Grenzfälle (`03`, `3 3`, `7`) hatten keinen Test |
| 3 | **NO-GO auf einen Spec-Fehler von mir:** die Prüf-Spec sagte „Produktionscode in dieser Runde unberührt", ohne den Vergleichspunkt zu nennen — der Prüfer verglich gegen `main` und sah dort erwartungsgemäß die ganze Welle. Kein Code-Mangel, Spec präzisiert |
| 4 | **2 × GO** auf den Gesamtstand, 63 Tests grün |

**Werkzeug-Ausfälle in dieser Welle:** `laguna-s-2.1-free` 445 s still ·
`glm-5.2` 538 s still — **dritter `glm-5.2`-Hänger desselben Tages** (zuvor Bau
357 s, Experiment-Lauf 0 von 6 in über 10 min). Bei n=3 gleichem Fehlerbild ist
das ein Betriebs-Signal, kein Einzelfall. Gehört in
`docs/befunde/MEMO_Pruefer-Ausfaelle.md`, **Datei weiterhin von set-r-4 belegt**.

#### 🔬 Messung XVI — E5-0 gefahren (2026-08-15): der laufende Betrieb **kann** bewertet werden

**Bau-Go Hans 2026-08-15.** Scharfe Messung im echten Konto, nicht am Papier.
Angelegt wurde eine **Messsonde** — bewusst ein **Code**-Bewerter, damit die
Messung selbst keine Modell-Kosten auslöst.

**Die vier Fragen, alle beantwortet:**

| Frage | Antwort | Beleg |
|---|---|---|
| **1. Wo entsteht die Bindungsregel?** | **Über einen REST-Weg**, den das Paket nur nicht abbildet: `GET/POST/PATCH /runs/rules`. **Keine Oberflächen-Klickerei nötig** — die Regel ist damit schreib- und versionierbar | POST → 200, Regel `796f9cfe` angelegt |
| **2. Kann der Filter auf unsere Merkmale zugreifen?** | **Ja.** Filter `and(eq(metadata_key,"ks_anlass"), eq(metadata_value,"bau"))` gesetzt, ein echter Bau-Lauf gefahren, **nach ~80 s trug er die Note** `e5_messsonde` — von niemandem angefordert | zwei Läufe getroffen, zwei Noten |
| **3. Kosten / Kostenbremse?** | **Feld `spend_limit` vorhanden**, aber **nicht scharf gemessen** — der Code-Bewerter kostet nichts. Bleibt offen für den ersten echten Modell-Bewerter | Feldliste der Regel |
| **4. Lange Aufbewahrung automatisch?** | **Ja, bestätigt.** Die neu angelegte Regel kam mit `extend_evaluator_trace_retention: true` zurück, **ohne dass es angefordert wurde** — genau die Nebenwirkung, die das Konzept vorab benannt hatte | Antwort des POST |

**Zwei Befunde, die niemand gefragt hat:**

* **Die Regel traf ZWEI Läufe, nicht einen.** Ohne Zusatz-Filter wird auch der
  Unter-Lauf bewertet — bei einem Modell-Richter wären das **doppelte Kosten je
  Vorgang**. Die vorhandene Fremd-Regel im Konto macht es richtig und filtert
  `eq(is_root, true)`. **Das gehört in jeden künftigen Bewerter.**
* **Die Paket-Messung aus dem E5-Plan war zu pessimistisch.** Der SDK-Typ kennt
  weder Filter noch Stichprobenrate — die **echte Schnittstelle kennt beides**,
  dazu `is_enabled`, `backfill_from` (rückwirkend nachfahren), `spend_limit` und
  die Aufbewahrungs-Schalter. **Lehre: ein unvollständiger SDK-Typ ist kein
  Beweis für eine fehlende Fähigkeit** — die Kontra-Prüfung hatte E5-1/E5-2
  deshalb zu Recht geparkt, aber die Sperre ist jetzt gefallen.

**Zustand danach:** Die Sonde ist **abgeschaltet** (`is_enabled: false`), nicht
gelöscht — sie bleibt als Beleg sichtbar. Löschen auf Zuruf.

**Folge für den Schnitt:** Der Park-Grund von **E5-1/E5-2** ist widerlegt; beide
sind jetzt normal schneidbar. **Das ist eine Scope-Änderung und liegt bei Hans**
— siehe Markierung unten.

#### 📋 E11 geschnitten und angenommen (2026-08-15) — der Rückblick-Beleg

**Anlass:** Hans-Wahl aus der Frage „sind das alles isolierte Tests?". Die
Antwort war nein — aber der Teil, der die **echte Arbeit** bewertet, war nicht
geplant. E11 schließt die Lücke von der ehrlichsten Seite her: **was tatsächlich
passiert ist**, nicht was ein Modell über ein Modell denkt.

**Die Beobachtung dahinter:** An jedem Prüf-Tor entscheidet der Router, ob ein
Prüfer-Befund zutrifft. Dieses Urteil über das Urteil fällt ohnehin und wird
**weggeworfen**. Belegfall aus derselben Sitzung (E3a-3): zwei NO-GOs, beide
zutreffend; dazu ein GO, obwohl der Fehler noch drin war — drei verwertbare
Datenpunkte, die nur als Fließtext existieren.

**Was gemessen wurde** (nicht angenommen): Der Anbieter kann rückwirkend Noten
an Läufe hängen (`create_feedback`, Signatur geprüft). Der Metadaten-Filter über
`ks_welle` funktioniert — Gegenprobe: 5 Treffer für `W-LANGSTACK-E3A-3`.
`gegencheck.py` verbindet sein Urteil heute **nicht** mit der Spur. Der
Wellen-Abschluss hinterlässt einen Eintrag, aber **kein Feld für „hat
gehalten"**.

**Prüf-Ergebnis: sieben Angriffe, alle zutreffend, alle eingearbeitet.**

| Runde | Fund | Folge |
|---|---|---|
| Kontra | „Nachbesserungs-Spur" nicht maschinell trennbar (beide Prüfer) | **E11c gestrichen** |
| Kontra | Der Auslöser hing komplett an Disziplin — *„ein Erfassungssystem, das nicht automatisch aus dem Workflow triggert, wird in der Praxis zwangsläufig scheitern"* | **E11a geteilt** in automatisch (a-1) und Nachtrag (a-2) |
| GC 1 | Es gibt **keinen Runden-Zähler**; welche Läufe zu einer Runde gehören, ist nicht erkennbar | **E11-0 neu** |
| GC 1 | Plan-Gegenchecks laufen **vor dem Claim** (`gegencheck.py:1442-1445`) → `welle_id=unbekannt`, über die Welle nicht auffindbar | Auffindbarkeit über `ks.pruefung_id` statt Welle |
| GC 1 | Eine Note je Lauf ist zu grob — ein Lauf hat mehrere Funde | **je Fund** statt pauschal |
| GC 2 | Zwei **gleichzeitige** Prüfer sind nicht auseinanderzuhalten; der Adapter gibt keine Lauf-Kennung zurück (`cli_adapter.py:709-716` verwirft sie) | dritter Wert `ks.pruef_platz` |
| GC 2 | „E11a-1 macht die Lücke sichtbar" ist falsch — fällt die Mitschrift aus, entsteht gar kein Datensatz | Zusage gestrichen, Grenze offen benannt |

**Alle sieben vom selben Typ:** der Plan nahm eine vorhandene Fähigkeit an, die
es nicht gibt. Der **Kern** der Etappe wurde von keinem Prüfer angegriffen —
angegriffen wurde jedes Mal die Annahme, es sei fast nichts zu bauen.
**Zwei Überarbeitungsrunden verbraucht, als blockierter Entscheidungspunkt an
Hans gegangen, dort angenommen.**

**Offen benannte Grenze:** Die Zahlen sind nie garantiert vollständig, und die
Lücke ist aus den Daten **nicht** messbar — die Mitschrift ist bewusst
fail-open. Dagegen steht allein der Laut-Melder aus E1b-2, der zur Laufzeit
warnt. Eine Trefferquote daraus ist eine Schätzung, keine Messung.

### ⚠ SCOPE-ÄNDERUNG (E5, 2026-08-15, **zweite Fassung am selben Tag**)

**Der Park von E5-1/E5-2 ist durch die eigene Messung widerlegt.** Er stand
wenige Stunden und beruhte auf einem unvollständigen SDK-Typ; die echte
Schnittstelle kann Filter und Stichprobenrate (Messung XVI).

* **Vorlage an Hans, nicht Vollzug:** bis zu seiner Zustimmung bleiben beide
  formal geparkt — der Trigger („E5-0 gefahren") ist erfüllt, die Entscheidung
  über das Wieder-Aufgreifen liegt bei ihm.
* **Wer:** set-r-3 · **Artefakt:** die Etappen-Zeilen E5-1/E5-2 in der Bau-Karte
  (dort auf `🔓 Park-Grund entfallen` gesetzt) · **Review** entfällt mit der
  Entscheidung.
* **Neu hinzugekommene Bau-Auflage** (aus Messung XVI, gilt für beide): jeder
  Bewerter filtert zusätzlich auf `eq(is_root, true)` — sonst wird jeder
  Unter-Lauf mitbewertet und ein Modell-Richter kostet doppelt.

### ⚠ SCOPE-ÄNDERUNG (E11, 2026-08-15)

**`rein`** — **E11 (Rückblick-Beleg) mit vier Teil-Etappen** (E11-0, E11a-1,
E11a-2, E11b). *Grund:* Hans-Wahl 2026-08-15 auf die vorgelegte Lücke; die
Initiative bewertet bisher nur Testfälle, nicht die echte Arbeit.
**`verworfen`** — **E11c (Nachbesserungs-Spur)**, gestrichen durch die
Kontra-Prüfung, kommt nicht wieder ohne ein tragfähiges Zuordnungs-Ereignis.

### ⚠ SCOPE-ÄNDERUNG (E1c, 2026-08-15)

**`rein`** — **E1c: Antigravity (`agy`) in die Mitschrift.** *Was:* die
Mess-Hälfte des Tickets `SYS-08-B` wird als neue Etappe E1c Teil dieser
Initiative; `SYS-08-B` wird damit geschlossen. *Grund:* Hans-Entscheid
2026-08-15 (Abtretung von set-r-5 an set-r-3), vollzogen über den
Board-Vorschlag `W-LANGSTACK-E1C-AGY` — hier nur nachgetragen, nicht neu
entschieden. Der Sache nach gehört es hierher: E1a/E1b haben genau diese
Mitschrift für die anderen beiden Werkzeuge gebaut.

### ⚠ SCOPE-ÄNDERUNG (E1b, 2026-08-14)

* **rein** — **Der Plugin-Weg wird Vorzugsweg, der Abfrage-Baustein Rückfall.** Grund: seit E1a-2 gibt es einen lokalen Empfänger; die Bedingung, unter der der Eigenbau alternativlos war, ist entfallen. **Vorlagepflichtig — Hans entscheidet.**
* **rein** — **Eine Mess-Etappe E1b-0 vor dem Bau.** Grund: beide Kandidaten sind nach Beschreibung beurteilt, nicht nach Messung — und genau dieser Schluss war hier schon einmal falsch (`:438`).
* **nicht verschoben, nur klargestellt:** die Zuordnung Lauf→Welle/Anlass bleibt unsere Aufgabe · der Abbau war schon vorher Teil von E1b · `SYS-OPENCODE-SPUR-01` bleibt ein eigenes Ticket.
* **geparkt:** nichts.

### E2 — Datensätze aus Spuren

> **Historischer Altansatz, Einordnung 13.09.:** Der Retrakt darunter dokumentiert den verworfenen Weg vom 07.09., keine Pause des E2-Ziels und keinen heutigen Status. Neuer Haken: Ebene A oben / [E2-Plan](BAUPLAN_W-LANGSTACK-E2-URTEIL.md); Chronologie und Beweisgrenzen: [Dossier](../referenz/REFERENZ_SYS-LANGSTACK-01_Historie-und-Drift.md).

**Anbieter-Fähigkeiten:** Beispiele mit Referenz-Antworten, automatische Version je Änderung, benannte Marken, Versions-Vergleich, Splits, Import/Export als CSV und JSONL, Befüllung aus echten Spuren (manuell oder per Regel mit Stichprobenrate).

**Ablösung:** `plan/bench_stats/` als Ablage · `scripts/bench_ingest.py` (237 Z) · die Task-Listen im Prüfstand.

**🔴 Zurück auf Konzept (2026-09-07, Hans-Entscheid).** Der E2-Ernte-Ansatz (LangSmith-Regel „Add to dataset", Filter `Name is cli_adapter.run`, Rate 10 %) ist am 2026-09-07 nach Live-Prüfung der zwei geernteten Examples **zurückgezogen**: der Filter erntet die **inhaltsleere Hülle** (`cli_adapter.run` trägt keinen Prompt/keine Antwort, `cli_adapter.py:195`; Inhalt sitzt am nativen `claude_code.interaction`-Baum), der **Ziel-Datensatz-Deckel ist falsch** (`ks-bauklassen-einstufung` will `beschreibung→klasse`, echte Läufe tragen `prompt→antwort`), und die **Einstuf-Aufgabe ist unterbestimmt** (gemessen 0.25/0.375 bei Rateniveau 0.20, `:970`). Neuschnitt nötig: **mehrere aufgaben-spezifische Datensätze** statt einem Topf, Testfall-Form passend zu `prompt→antwort`. Die heute veröffentlichten Ernte-Docs sind zurückgezogen; `config/langstack_ernte_regel.md` bleibt als historischer Beleg mit Zurückgezogen-Kasten. Beleglage + konzeptionelle Konsequenz: [MEMO_SYS-LANGSTACK-01](../memos/MEMO_SYS-LANGSTACK-01.md) → Abschnitt „E2-Retrakt". (Die Klartext-Freigabe Zeile 73 bleibt gültig.)

**Reissleine:** Datensatz-Version zurücksetzen; unsere Ablage bleibt bis E10 unangetastet.

**Nebenbefund beim Messen (nicht in dieser Welle zu beheben):** die jüngsten Wurzel-Einträge tragen `set_id: "unbekannt"` und `welle_id: "unbekannt"` — mindestens ein Aufrufer reicht die Kennung aus S1a-2 nicht durch. Als Beobachtung festgehalten, eigener Posten.

#### ⚡ Messung 2026-08-12 (VI) — die Spuren tragen keinen Inhalt. Weder unsere noch die zugekauften.

**Anlass:** E2 vorziehen und einen Datensatz aus echten Läufen ernten. **Ergebnis: nicht möglich**, und der Grund trifft auch E1.

**Schritt 1 — unsere eigene Mitschrift** (`ks-bau`, Stichprobe 400 Läufe):

| | Anzahl | mit Eingabe | mit Ausgabe |
|---|---|---|---|
| `llm` | 122 | **0** | **0** |
| `tool` | 264 | **0** | **0** |
| `chain` (`cli_adapter.run`) | 14 | 14 | 13 |

Nur die **Wurzeln** tragen Inhalt, und der besteht aus sechs Kennfeldern (`anlass`, `cli`, `model`, `rolle`, `set_id`, `welle_id`). Die 386 Unter-Einträge aus S1b sind **Etiketten ohne Nutzlast** — sie sagen *dass* ein Werkzeug griff, nicht *was* es tat. Token-Zahlen überall **0**.

*Das ist kein Fehler von S1b — die Welle war so geschnitten.* Für „welcher Modell-Start, wofür, wie tief" reicht es. Für einen Datensatz reicht es nicht.

**Schritt 2 — die zugekaufte Mitschrift, mit allen Inhalts-Schaltern.** Laut Anbieter-Doku ([code.claude.com/docs/en/monitoring-usage](https://code.claude.com/docs/en/monitoring-usage)) stehen Prompt (`user_prompt`, Schalter `OTEL_LOG_USER_PROMPTS`), Werkzeug-Details (`full_command`/`file_path`, Schalter `OTEL_LOG_TOOL_DETAILS`), Werkzeug-Inhalt (`OTEL_LOG_TOOL_CONTENT`) und **Token-Zahlen als Span-Merkmale** (`input_tokens`, `output_tokens`, `model`, `stop_reason`, `agent_id`, …) bereit. Alle drei Schalter gesetzt, echter Lauf, Spuren angekommen.

**Was in LangSmith ankommt — vollständige Liste:**

```
ls_model_name = claude-haiku-4-5 · ls_provider = anthropic · ls_run_depth
OTEL_SPAN_ID · OTEL_TRACE_ID · otel.resource.* (Betriebssystem, Dienstname, SDK-Version)
```

**Was NICHT ankommt:** Prompt · Antwort · `input_tokens`/`output_tokens` (Felder stehen auf **0**) · `stop_reason` · `request_id` · Werkzeug-Merkmale — **und unsere eigenen drei Felder** (`ks.set`, `ks.welle`) an der Eltern-Spur.

**Der Befund, präzise:** LangSmith übernimmt aus einer OpenTelemetry-Spur offenbar nur eine **feste Merkmalsliste** und verwirft den Rest. Was es kennt, benennt es um (`ls_model_name`, `ls_provider`); was es nicht kennt, fällt weg.

**Was damit widerlegt ist:** die E1-Folgerung aus Messung II — *„unsere Zusatzangaben bleiben als Merkmale an der Eltern-Spur"*. **Sie bleiben nicht.** Eine Umstellung auf reines OpenTelemetry würde heute **verlieren**, was S1a–S1c gebaut hat: Verursacher, Anlass und Welle sind nur sichtbar, weil unsere Hülle die nativen SDK-Felder benutzt.

**Was NICHT widerlegt ist:** der gemeinsame Baum. Eine Spur-Kennung, korrekte Verschachtelung `ks.welle` → `claude_code.interaction` → `claude_code.llm_request`, Typ `llm` richtig erkannt. Das steht.

**Was offen blieb — und in Messung VII beantwortet ist:** ob Claude Code die Merkmale gar nicht erst sendet oder ob LangSmith sie beim Empfang verwirft.

#### ⚡ Messung 2026-08-12 (VII) — die Ursache: LangSmith nimmt nur bestimmte Merkmalsnamen an

**Zwei Schritte, beide belegt.**

**Schritt 1 — eigener Lauschposten.** Ein selbstgeschriebener OTLP-Empfänger auf dem Rechner, der alles ausschreibt, was ankommt. Zwei Läufe, einmal mit ausdrücklich erlaubtem unverschlüsseltem Ziel. Ergebnis: **unsere eigene Spur kam vollständig an, mit beiden Merkmalen** (`ks.set`, `ks.welle`) — **von Claude Code kam nichts.** Die Kommandozeile exportiert an LangSmith über HTTPS, an `http://127.0.0.1` aber nicht; der Grund ist ungemessen (TLS-Zwang liegt nahe, ist aber nicht belegt). *Der Selbsttest des Empfängers war grün* — das SDK erreichte ihn problemlos.

Damit stand fest: **das Senden ist nicht das Problem.** Unsere Merkmale gehen raus und kommen bei LangSmith trotzdem nicht an.

**Schritt 2 — die Anbieter-Doku liest sich als Erklärung.** [LangSmith nimmt aus einer OpenTelemetry-Spur nur benannte Merkmals-Familien an](https://docs.langchain.com/langsmith/trace-with-opentelemetry): `langsmith.*` · `gen_ai.*` · `llm.*` · OpenInference · TraceLoop · Logfire. Alles andere fällt weg.

**Gegenprobe, gemessen — mit den richtigen Namen kommt alles an:**

| Gesendet als | In LangSmith |
|---|---|
| `ks.set` (unsere bisherige Form) | **verworfen** |
| `langsmith.metadata.ks_set` / `_ks_welle` / `_ks_anlass` | 🟢 `ks_set`, `ks_welle`, `ks_anlass` in den Merkmalen |
| `langsmith.span.tags` | 🟢 Etiketten gesetzt |
| `langsmith.span.kind = llm` | 🟢 Eintrag als Typ `llm` |
| `gen_ai.prompt.0.content` / `.completion.0.content` | 🟢 als Ein- und Ausgabe sichtbar |
| `gen_ai.usage.input_tokens` / `output_tokens` | 🟢 **123 / 45**, auch am Elternteil summiert |

**Damit ist alles erklärt.** Claude Code benennt seine Merkmale nach eigener Konvention — `input_tokens`, `output_tokens`, `model`, `user_prompt` — **nicht** nach `gen_ai.*`. LangSmith kennt diese Namen nicht und verwirft sie. Deshalb kam Modellname und Struktur an (das mappt LangSmith), Zahlen und Inhalt aber nicht.

**Folge für E1 — der Schnitt ändert sich, die Etappe fällt nicht:**

* **Unsere drei Felder sind gerettet** — sie brauchen nur den Namen `langsmith.metadata.*`. Der Verlust aus Messung VI ist damit **kein Blocker**, sondern eine Umbenennung.
* **Das zugekaufte Innenleben braucht einen Übersetzer.** Zwischen Kommandozeile und LangSmith gehört ein Baustein, der `input_tokens` → `gen_ai.usage.input_tokens` umbenennt. Das ist **kein Eigenbau**: der OpenTelemetry-Collector kann genau das von Haus aus (Transform-Prozessor). **Fremdlösungs-Nachweis nach `WFB-FVE-01` gehört in die E1-Planung.**
#### ⚡ Messung 2026-08-12 (VIII) — Claude Code sendet ALLES. Der Verlust liegt allein bei LangSmith.

**Zuerst ein eigener Messfehler, weil er das Zwischenergebnis aus VII verfälscht hat.** Der Lauschposten las den Rumpf nur über die Längenangabe `Content-Length`. Claude Code sendet **ohne Längenangabe in Stücken** (`Transfer-Encoding: chunked`). Der Posten las also 0 Bytes und meldete „nichts angekommen" — und die Folgerung „die CLI sendet nicht an einen örtlichen Empfänger" war **falsch**. Mit korrektem Rumpf-Leser kommen die Spuren sofort, auch unverschlüsselt.

**Was wirklich gesendet wird** — Span `claude_code.llm_request`, **26 Merkmale**:

| Was | Wert im Messlauf |
|---|---|
| Token | `input_tokens 10` · `output_tokens 283` · `cache_read_tokens 20453` · `cache_creation_tokens 25105` |
| Modell | `model` + `gen_ai.request.model = claude-haiku-4-5` · `gen_ai.system = anthropic` |
| Zeiten | `duration_ms 3724` · `ttft_ms 1374` |
| Ausgang | `stop_reason end_turn` · `gen_ai.response.finish_reasons` · `success` · `attempt` |
| Kennungen | `request_id` · `gen_ai.response.id` · `session.id` · `client_request_id` |

Span `claude_code.interaction`, **12 Merkmale** — darunter **`user_prompt` im Klartext** („Nenne mir in genau einem Satz, was OpenTelemetry ist.") und `interaction.duration_ms`.

**Damit ist der Befund abgeschlossen.** Alles, was wir für Kosten, Dauer, Modellwahl und Nachvollziehbarkeit brauchen, **verlässt die Kommandozeile vollständig**. LangSmith übernimmt davon **zwei** Merkmale (`gen_ai.request.model`, `gen_ai.system`) und verwirft die anderen 24 — weil sie `input_tokens` heißen und nicht `gen_ai.usage.input_tokens`.

**Der Übersetzer ist damit nicht nur nötig, sondern nachweislich hinreichend:** eine Umbenennungs-Tabelle im OpenTelemetry-Collector schließt die Lücke vollständig. Kein Eigenbau — Konfiguration eines fertigen Produkts.

**⚠ Nebenbefund, nicht sicherheitsrelevant im Sinne von Leitsatz 2, aber zu wissen:** die Spans tragen `user.email`, `user.account_id`, `user.account_uuid`, `organization.id`. Das geht mit an den Anbieter. Nach Leitsatz 3 („fremde Server sind in Ordnung") kein Blocker — hier als Tatsache festgehalten, damit sie niemanden später überrascht.

**Nichts mehr offen an dieser Stelle.** Die letzte Unbekannte aus Messung VII ist beantwortet, und zwar zugunsten der Etappe.

#### 🔍 Fremdlösungs-Nachweis nach `WFB-FVE-01` — der Übersetzer (2026-08-12)

**1 — Die Fähigkeit in einem Satz.** Merkmale einer OpenTelemetry-Spur **zwischen Sender und Empfänger umbenennen** und auf die GenAI-Konvention normieren, damit ein Empfänger sie erkennt.

**2 — Suchbegriffe, wörtlich.**
* `OpenTelemetry Collector transform processor rename span attributes OTTL set attributes gen_ai`
* `LangSmith OpenTelemetry collector exporter otlp attribute mapping setup guide`
* `openevals create_llm_as_judge custom judge` *(aus dem E3-Strang, hier nur der Vollständigkeit)*

**3 + 4 — Geprüfte Kandidaten, mit Quelle und Urteil.**

| Kandidat | Quelle | Reicht er? |
|---|---|---|
| **LangSmith selbst** (Empfangs-Seite umbenennen lassen) | [Trace with OpenTelemetry](https://docs.langchain.com/langsmith/trace-with-opentelemetry) — feste Namensliste `langsmith.*` · `gen_ai.*` · `llm.*` · OpenInference · TraceLoop · Logfire | **Nein.** Kein Umbenennen beim Empfang, nur Annehmen oder Verwerfen. Gemessen (VIII): 2 von 26 Merkmalen übernommen |
| **LangSmith-Collector-Seite** | [Configure your collector for LangSmith telemetry](https://docs.langchain.com/langsmith/langsmith-collector) | **Ja, als Weg** — der Anbieter sieht einen Collector davor ausdrücklich vor. Damit ist es kein Behelf, sondern der vorgesehene Aufbau |
| **LangChain / LangGraph** | Bibliotheken für Anwendungen, nicht für den Transportweg | **Nein** — nicht zuständig, keine Umbenennungs-Funktion |
| **OTel-Collector · `transformprocessor` (OTTL)** | [Transform Processor README](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/processor/transformprocessor/README.md) | **Ja.** Beliebige Merkmale per Anweisung umbenennen. Die Zuordnungstabelle pflegen wir selbst — das sind bei uns **zwei Zeilen** |
| **OTel-Collector · `attributesprocessor`** | [Attributes Processor README](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/processor/attributesprocessor/README.md) | **Ja**, einfacher als OTTL, für reines Umbenennen ausreichend |
| **OTel-Collector · `genainormalizerprocessor`** | [genainormalizerprocessor](https://github.com/open-telemetry/opentelemetry-collector-contrib/tree/main/processor/genainormalizerprocessor) — bringt Zuordnungen für OpenInference und OpenLLMetry **mit**, erlaubt eigene Quellen über `mappings` | **Ja, am nächsten dran** — genau für dieses Problem gebaut. **Vorbehalt: Reifegrad Alpha, nur Spuren.** Claude Code ist keine der mitgelieferten Quellen, also eigene `mappings`-Sektion |
| **Fertige Brücke Claude Code → LangSmith** | gesucht, **nichts gefunden** | — |

**Wie klein die Zuordnung wirklich ist.** Claude Code sendet schon heute **teilweise konventionskonform**: `gen_ai.request.model`, `gen_ai.system`, `gen_ai.response.finish_reasons`, `gen_ai.response.id` kommen richtig benannt an. Umzubenennen sind im Kern:

```
input_tokens   -> gen_ai.usage.input_tokens
output_tokens  -> gen_ai.usage.output_tokens
user_prompt    -> gen_ai.prompt.0.content        (an der interaction-Spur)
```

**Urteil: Fremdlösung, kein Eigenbau.** Gebaut wird eine **Konfigurationsdatei**, kein Programm. Der Preis, offen benannt: ein zusätzlicher Dienst läuft mit — der Collector ist ein eigener Prozess. Die Alternative wäre, den Empfänger selbst zu schreiben (an einem Tag machbar, wir haben heute einen Wegwerf-Prototyp gehabt) — **das ist genau der Eigenbau, den `WFB-FVE-01` ausschließt**, solange die Fremdlösung reicht. Sie reicht.

**Offene Entscheidung für die Bauphase:** `genainormalizerprocessor` (passgenau, Alpha) oder `attributesprocessor` (schlichter, reifer). Gehört in den Wellen-Schnitt, nicht hierher.

#### ✅ Hans-Entscheid 2026-08-14 — Dauerdienst

**Der Übersetzer läuft als Dauerdienst.** Hans wörtlich: *„laufen ja tausend Sachen im Hintergrund mit … falls das Probleme macht, kümmert man sich aber erst darum, wenn es Probleme macht, nicht vorher."* Damit ist auch entschieden, **keine** Ausfall-Erkennung vorzubauen — sie wäre genau der Sicherheitsbau gegen ein nie eingetretenes Ereignis, den `WFB-KONTRA-01` abwehrt.

**Gemessene Umschalt-Mechanik** (`scripts/cli_adapter.py:357-360`): der Adapter setzt `OTEL_EXPORTER_OTLP_ENDPOINT` **nur, wenn er nicht gesetzt ist**. Voreinstellung bleibt der Direktweg zum Anbieter; der Collector wird durch Setzen der Variablen davorgeschaltet. Folge, offen benannt: steht die Variable und läuft der Dienst nicht, kommt **gar nichts** an statt nur wenig. Der Umgang damit ist bewusst auf den Ereignisfall vertagt.

*Laiennotiz: Testfälle entstehen aus dem, was wirklich passiert ist.*

#### ✅ E1a-2 gebaut (2026-08-14) — mit einer offen benannten Grenze

**Gebaut:** `config/otel_collector.yaml` · `scripts/otel_collector.py` (`start`/`stop`/`status`, **kein** Wächter — Hans-Entscheid) · `scripts/cli_adapter.py` (Claude-Telemetrie einschalten und über den Dienst führen) · `tests/test_otel_collector.py`. **Das fremde Programm liegt außerhalb des Repos:** `C:/Users/<Name>/tools/otelcol/otelcol-contrib.exe` v0.158.0, offizielles OpenTelemetry-Release, Hans-Erlaubnis eingeholt. **Audit-Tor: 2 × GO** (`openai/gpt-5.6-luna`, `kimi-for-coding/k3` — Familien `openai`/`moonshot`), 60 Tests grün.

**Zwei Zuschnitt-Korrekturen, am Code gemessen — der Plan lag hier daneben:**

| Plan sagte | Gemessen |
|---|---|
| „Danach entfällt die stderr-Auswertung im Claude-Zweig" (`_opencode_ereignisse`, `_trace_unterschritte`) | **Nullposten.** Die Auswertung läuft schon heute nur für `opencode` (`cli_adapter.py:1440`, Bedingung `args.cli == "opencode"`). Im Claude-Zweig gab es nie etwas abzubauen |
| Datei-Liste nannte nur Konfiguration + Abbau | **Die Claude-eigene Mitschrift war nirgends eingeschaltet.** Grep über alle `.py/.json/.cmd/.ps1/.sh/.yaml` nach `CLAUDE_CODE_ENABLE_TELEMETRY`: **null Treffer**. Das Einschalten gehört zur Etappe — ohne es gibt es nichts zu übersetzen |

**Ein Sicherheits-Gewinn, der im Plan noch nicht stand.** Weil der Übersetzer lokal läuft, hängt **er** den LangSmith-Schlüssel an — das Kind bekommt ihn **nie**. Der Direktweg hätte `OTEL_EXPORTER_OTLP_HEADERS` mit dem Schlüssel im **Wert** gebraucht; die Geheimnis-Sperre in `clean_child_env.py` prüft aber **Namen**, nicht Werte, und hätte das durchgelassen. Der Collector-Weg vermeidet das strukturell.

##### ⚡ Messung 2026-08-14 (XIII) — die Übersetzung greift, und trotzdem kam nichts an

Zählwerke des Dienstes nach einem scharfen Lauf: **2 Spuren angenommen, 2 gesendet, 0 abgelehnt, 0 Fehlschläge.** Im Protokoll des Dienstes stand die Umbenennung schwarz auf weiß — `gen_ai.usage.input_tokens: Int(2)`, vorher `input_tokens`. **Bei LangSmith erschien trotzdem kein einziger Claude-Lauf.**

Ursache, an der durchlaufenden Spur abgelesen:

```
Span claude_code.interaction
    Trace ID  : 01a0006ee6f07432ac0325796838515c
    Parent ID : 01a0006ee6f07432        <- dieser Span existiert nirgends
```

**Claude Code übernimmt den mitgegebenen Faden (`TRACEPARENT`) nicht.** Es öffnet einen eigenen Baum und trägt darin eine Eltern-Kennung, zu der es keinen Span gibt (Muster: die ersten 8 Byte der eigenen Kennung). LangSmith antwortet auf so eine Waise mit **2xx und verwirft sie still** — dasselbe Bild wie Messung II, diesmal mit belegter Ursache.

**Der Griff:** ein `transformprocessor` leert genau bei `claude_code.interaction` die tote Eltern-Kennung. `claude_code.llm_request` behält seine — sonst ginge die Verschachtelung verloren. Gegenprobe gefahren: **danach kommen beide Spuren an.**

**Die Grenze, offen benannt.** Die Claude-Aufzeichnung steht damit als **eigener** Baum **neben** `cli_adapter.run`, nicht darunter. Der Plan versprach „ein einziger zusammenhängender Baum" (Messung II) — für den `opencode`-Zweig gilt das weiter, für Claude Code **nicht**. Ein Fallback an der Grenze zu einem fremden Programm, kein Pflaster im eigenen Code: an Claude Codes Verhalten kommen wir nicht heran. **Ob der gemeinsame Baum eine eigene Etappe wird, entscheidet Hans.**

*Kleiner Rest:* der Dienst startet nicht von selbst beim Anmelden, und `otlphttp` ist als Name veraltet (`otlp_http`) — beides notiert, beides ohne Wirkung auf den Betrieb.

### E3 — Bewerter

**E3a — Klasse 2, Vorbedingung: Modell-Schlüssel.** LLM-Richter (Prompt + Modell, auch aus dem Prompt-Hub) und Paarvergleich mit Reihenfolge-Zufall. Fertige Richter liegen im **separaten Paket `openevals`** (Korrektheit, Knappheit, Halluzination, exakter Treffer, JSON-Vergleich, Trajektorien, vier RAG-Richter); für Agenten `agentevals`. **Nicht im SDK:** `StringEvaluator`/`LLMEvaluator` sind abgekündigt.

#### ⚡ Messung 2026-08-12 (V) — Schlüssel-Lage: zwei Orte, nur einer ist besetzt

| Ort | Stand | Wofür gebraucht |
|---|---|---|
| **Schlüsselablage beim Anbieter** (`/workspaces/current/secrets`) | 🟢 `ANTHROPIC_API_KEY` liegt dort — nur der Name ist lesbar, nie der Wert | serverseitige Bewerter: Online-Bewertung (E5), UI-Richter, Spielwiese, Rückfluss aus der Warteschlange (E4) |
| **Modell-Konfiguration beim Anbieter** (`/playground-settings`) | 🟢 **angelegt 2026-08-12 (Hans):** `claude-opus-5-custom-0` → `ChatAnthropic`/`claude-opus-5`, `available_in_evaluators: true`; der Schlüssel steckt als Verweis auf den Namen drin, nie als Wert | dasselbe; ohne sie greift der Schlüssel nirgends |
| **Unsere Python-Umgebung** | 🔴 weder `ANTHROPIC_API_KEY` noch `OPENAI_API_KEY` gesetzt (nur Vorhandensein geprüft, keine Werte gelesen) | `openevals` im eigenen Skript |

**Warum das für den Schnitt zählt.** `openevals` nimmt laut Paket-Doku als `judge` **ein LangChain-Chatmodell oder einen OpenAI-Client** — keinen beliebigen Rückruf. Unser Weg über `cli_adapter.py` (Abo-Kommandozeilen, kein Schlüssel) passt dort **nicht** hinein. Damit zerfällt E3a in zwei Wege:

* **Weg A — serverseitig, kein Eigenbau.** Modell-Konfiguration beim Anbieter anlegen, Richter dort konfigurieren. Braucht **nur** Hans' zweiten Schritt in der Oberfläche, danach null Zeilen Code. **Bevorzugt nach `WFB-FVE-01`.**
* **Weg B — im Skript.** `openevals` installieren, Schlüssel in die lokale Umgebung. Braucht Paket-Installation und einen zweiten Schlüssel-Ort.

~~**Entscheidung offen — gehört Hans**~~ — **entschieden: Weg A**, siehe Messung XII direkt darunter. Weg B (`openevals` lokal, zweiter Schlüssel-Ort) ist damit gestrichen; er wird nicht gebraucht.

#### ⚡ Messung 2026-08-14 (XII) — der Richter steht seit zwei Tagen, aber ohne Inhalt

Live gegen die Anbieter-API abgefragt (read-only, keine Schlüsselwerte gelesen):

| Baustein | Angelegt | Stand |
|---|---|---|
| Datensatz `ks-bauklassen-einstufung` | 2026-08-11 | 🟢 8 Beispiele (E0-Bau) |
| Modell-Konfiguration `claude-opus-5-custom-0` | 2026-08-12 | 🟢 `available_in_evaluators: true` |
| Richter-Regel `Judge_Opus_01` | 2026-08-12, **15 min später** | 🟢 aktiv, `sampling_rate` 1.0, hängt am richtigen Datensatz |
| Ausrichtungs-Datensatz (Rückfluss für E4) | 2026-08-12, gleiche Sekunde | 🟢 angelegt, 0 Einträge |
| Richter-**Prompt** `eval_judge_opus_01_ehmaab41` | 2026-08-12 | 🔴 **genau 1 Commit, nie geändert — er trägt die unausgefüllte Vorlage des Anbieters** |

**Was in dem Prompt steht**, ist die Ausfüll-Anleitung, nicht unsere Aufgabe: *„First, describe the persona of your evaluator …"* · *„Provide bullet points for how the LLM should score …"*. Das Ausgabe-Schema ist dagegen brauchbar: `correctness` (bool) + `comment` (Begründung). Variablen-Zuordnung `input`/`output`/`referenceOutput` steht.

**Zwei Lücken, beide vor dem ersten Lauf zu schließen:**

1. **Die Rubrik fehlt.** Ein Lauf in diesem Zustand liefert Noten nach einem Maßstab, den nie jemand geschrieben hat — sie sähen echt aus. Dasselbe Fehlerbild wie beim fälschbaren Prüfstand (`W-PRUEFSTAND-FAELSCHBAR-1`, an Set-C).
2. **In der Regel ist kein Modell hinterlegt** (`model: null`, `playground_settings_id: null`). Welches Modell tatsächlich urteilt, ist trotz des Namens „Opus" **nicht belegt**. Die angelegte Modell-Konfiguration ist nicht verdrahtet.

#### ⚠ Zuschnitt-Befund: auf DIESEM Datensatz doppelt der LLM-Richter den Code-Bewerter

Am Code nachgemessen (2026-08-14):

* Die Ziel-Funktion gibt `{"klasse": …}` zurück (`scripts/langstack_probe.py:436-443`), der Prompt verlangt ausdrücklich **genau eine Zeile** `KLASSE: <0|1|2|3|4>`, „nichts davor und nichts danach" (`:360-374`).
* Der Code-Bewerter `klasse_trifft` (`:307-310`) vergleicht `outputs.klasse` mit `reference_outputs.klasse` — **exakt, deterministisch, ohne Modell-Aufruf**.
* Ein LLM-Richter mit `correctness: true/false` beantwortet auf dieser Ausgabe **dieselbe Frage** — nur teurer, langsamer und fehlbar. Es gibt keine Begründung in der Ausgabe, über die er urteilen könnte.

**Einordnung (Hans-Einwand 2026-08-14, am Code bestätigt): `ks-bauklassen-einstufung` ist ein Übungsstück, kein Zielort.** Der Quelltext sagt es selbst (`scripts/langstack_probe.py:155-176`): acht abgeschlossene Wellen, gewählt weil ihre richtige Antwort im Erledigt-Archiv **aktenkundig** ist — gebaut für E0, um zu beweisen, dass die Kette Anbieter↔eigene Modelle läuft. Damit ist die Doppelung oben **keine Eigenschaft des Richters, sondern des Ortes**: auf einem Übungsfall mit eindeutiger Musterlösung kann ein Modell-Richter grundsätzlich nichts leisten, was ein Abgleich nicht besser kann — unabhängig von der Rubrik.

**Zweite Korrektur derselben Prüfung: `_judge.py` ist gar kein Modell-Richter.** `scripts/bench/build/_judge.py` (142 Z) ist ein **Testtafel-Ausführer**: Aufruf `python _judge.py <kandidat.py> <task>`, Ausgabe genau eine Zeile `SCORE <bestanden> <gesamt>`; die Tafeln sind Daten-Listen im Dateikopf. Sein Gegenstück beim Anbieter ist deshalb ein **Code-Bewerter**, nicht ein LLM-Richter — genau wie es der Konzept-Text ohnehin vorsieht. Der LLM-Richter aus E3a ist damit **keine Ablösung, sondern eine neue Fähigkeit**; die Bau-Karten-Spalte „Ablösung" ist entsprechend zu lesen.

**Folge:** Eine Rubrik für den Richter auf `ks-bauklassen-einstufung` zu schreiben, wäre Arbeit an einer Doppelung. Der Mehrwert von E3a liegt woanders, und der Zuschnitt gehört Hans:

#### 📐 Neuschnitt-Vorschlag E3a (2026-08-14) — **Plan-Gegencheck 2 × GO, Hans-Entscheid offen**

**Kern: E3a wechselt den Datensatz.** Statt auf dem Übungsstück setzt E3a auf einem neuen Datensatz `ks-bau-aufgaben` auf, gespeist aus den **sechs Bau-Aufgaben des eigenen Prüfstands** (`scripts/bench/build/build_bench.py:36-155`, Zielfunktionsnamen `:150-152`, Referenzlösungen `_ref1.py`…`_ref6.py`).

| Teil-Etappe | Was | Klasse | Vorbedingung |
|---|---|---|---|
| **E3a-1** | Datensatz `ks-bau-aufgaben` (6 Beispiele: `inputs` = Aufgaben-Prompt + Zielfunktionsname, `outputs` = Referenzlösung; **Anker ist die Task-Kennung, keine Zeilennummer** — Lehre aus dem E0-Prüf-Tor) · Ziel-Funktion über `scripts/cli_adapter.py` · **Testtafeln aus `_judge.py` als Code-Bewerter beim Anbieter** | 2 | keine — steht ohne E1a-2 und ohne E2 (beide Prüfer bestätigt) |
| **E3a-2** ✅ **16.08.** | **LLM-Richter als neue Fähigkeit:** löst die Einreichung die Aufgabe allgemein, oder ist sie auf die sichtbaren Fälle hin getrickst? Rubrik-Inhalt **und** Modellzuordnung werden dabei ausdrücklich gesetzt (heute beides leer) | 2 | E3a-1 |
| **E3a-3** ✅ **15.08.** | **Paarvergleich:** zwei Modelle auf derselben Aufgabe, Reihenfolge vertauscht. Abnahme nach Konzept: eine Rangfolge dort, wo die Einzelnoten Gleichstand melden — **eingelöst:** beide Modelle 6/6, Vergleich 3 : 2 : 1 | 1 | E3a-1 |

**Die Nebenwirkung, die den Umzug trägt — der Prüfstand hört auf, fälschbar zu sein.** Heute lädt `_judge.py` den Kandidaten-Code per `importlib` in den **eigenen** Prozess (`:106-110`) und `build_bench.py:312-316` liest den Punktestand als **ersten** `SCORE`-Treffer aus dem gemeinsamen stdout. Ein Kandidat, der beim Import `print("SCORE 15 15")` ausführt, gilt als perfekt. Führt der Code-Bewerter beim Anbieter die Tafeln selbst aus und bildet die Note selbst, entfällt genau dieser Lesepfad. **Der Defekt sitzt in `build_bench.py:314`, nicht in den Testtafeln** — die wandern unbeschädigt mit. (Derselbe Defekt liegt als eigener Befund `W-PRUEFSTAND-FAELSCHBAR-1` bei Set-C; E3a repariert ihn nebenbei, ersetzt die dortige Entscheidung aber nicht.)

**Was ausdrücklich NICHT zu E3a gehört:** `scripts/model_scores.py` (vier lebende Aufrufer, Entscheidung gehört zu E10) · die Reparatur der unterbestimmten Bauklassen-Aufgabe (betrifft nur das Übungsstück, gehört zu E2) · der bereits angelegte Richter `Judge_Opus_01`, der unangetastet stehen bleibt und nur bei einem Experiment auf seinem Datensatz anliefe.

**Offen benannter Vorbehalt:** sechs Beispiele sind wenig. Der Vorschlag beansprucht keine statistische Aussagekraft, sondern eine **Rangfolge** — das deckt sich mit der Konzept-Abnahme (`KONZEPT_SYS-LANGSTACK-01.md:67-71`). Prüfer-Anmerkung `kimi-for-coding-highspeed`, kein Blocker.

#### ✅ E3a-1 gebaut (2026-08-14) — mit offen benannter Grenze

`scripts/langstack_bau.py` + `tests/test_langstack_bau.py`, **24 Tests grün**, **alle sechs Musterlösungen `_ref1`..`_ref6` je 15/15** (einzeln nachgemessen, nicht stichprobenartig). Datensatz `ks-bau-aufgaben`, task-basierte Anker, Zielfunktion über `cli_adapter.py`, Code-Bewerter aus den `_judge.py`-Testtafeln.

**Sechs Bau-/Prüfrunden, neun Fälschungswege — alle geschlossen:** stdout-`SCORE` · `atexit` über `sys.argv` · `atexit` über Temp-Suche · Monkeypatch der Schreib-Werkzeuge · `os._exit`-Abbruch · Tafel-Daten in `sys.modules` vertauschen · Ergebnis-Datei vorab schreibgeschützt anlegen · **Stack-Frame des Zählers auslesen** · `builtins.isinstance` ersetzen. Dazu ein echter Bewertungsfehler behoben (Ausnahmen wurden per Name statt per Klassenidentität verglichen).

**Der Umbau, der das Wettrennen beendet hat:** der Kandidaten-Prozess bekommt die **erwarteten Ergebnisse gar nicht** — er sieht nur die Eingaben, meldet Rückgabewerte, und verglichen wird außerhalb, wo kein fremder Code läuft. Vorher schützten alle Riegel nur die Ergebnis-Datei, nicht den Zählvorgang.

**⚠ Grenze, bewusst nicht geschlossen (Hans-Entscheid 2026-08-14):** ein Kandidat mit Lesezugriff auf die Platte kommt an `_judge.py` und damit an die Testfälle; und wer Python-Bordmittel manipuliert, findet weitere Wege. **Was diese Welle leistet:** ehrliche Lösungen werden korrekt gemessen, und die versehentliche Selbstbenotung — der Anlass des Set-C-Befunds `W-PRUEFSTAND-FAELSCHBAR-1` — ist strukturell weg. **Was sie nicht leistet:** Schutz gegen einen Kandidaten, der aktiv sucht. Das wäre echte Abschottung und ist eine eigene, später planbare Etappe. Belegkette: `plan/temp_reports/AUDIT_E3A1*.md`.

**Plan-Gegencheck (`WFB-PLAN-01`), Runde 1, zwei nativ-fremde Prüfer, beide verwertbar:** `opencode/openai/gpt-5.4` **GO** und `opencode/kimi-for-coding/kimi-for-coding-highspeed` **GO** — Familien `openai` / `moonshot`. Beide haben alle fünf vorgelegten Angriffspunkte am Code nachgemessen (Doppelung · `_judge.py`-Einordnung · Fälschbarkeit fällt weg · E3a-2 ist neue Fähigkeit · keine Abhängigkeit von E1a-2/E2). **Kein gebundenes NO-GO.** Prüf-Spec: `plan/temp_reports/PLAN_E3A_SCHNITT.md`.

**E3b — Klasse 1.** Zusammenfassungs-Bewerter über den ganzen Datensatz.

**Ablösung:** `_judge.py`-Anbindung. ~~`scripts/langsmith_bench_export.py` (1.053 Z) + Tests (1.008 Z)~~ — **am 2026-08-12 aus dem Zweig entfernt** (`W-S4-RUECKBAU-1`, Hans-Go). Der S4-Bau war **kein Weg nach vorn**, weil er auf `build_bench.py`/`_judge.py` aufbaut, und die Etappe ist verworfen. Er steht vollständig im Commit `c1e4d49ba` — der Beleg überlebt das Löschen, die Arbeitskopie musste nicht.

**⚠ `model_scores.py` wird von E3a NICHT abgelöst — Korrektur aus Gegencheck Runde 2** (`gpt-5.6-sol`, am Code nachgemessen). Die Datei ist **nicht nur ein Richter**: sie trägt den lokalen Wertungs-Vertrag, den **vier lebende Aufrufer** bei jedem Lauf lesen —

| Aufrufer | Was er daraus zieht |
|---|---|
| `scripts/eskalation.py:60` | `collect_model_scores()` + `collect_daten_integritaet()` — **die laufende Modellwahl** sortiert danach (`kandidaten()`) |
| `scripts/pruefer_rotation.py:373` | dieselbe Wertungskarte für die Prüfer-Rotation; fällt sie aus, gelten **alle Kandidaten als ungemessen** |
| `scripts/bench_ingest.py:49` | den Rohdaten-Vertrag |
| `scripts/bench_render.py:52` | Wertung, Schwellen, Integritäts-Wächter |

Ein LLM-Richter beim Anbieter urteilt über **einzelne Läufe**; er liefert keine abrufbare Modell-Wertungskarte an ein lokales Skript. **Würde `model_scores.py` mit E3a abgebaut, wäre die Eskalation blind** — genau der blinde Fleck, den die Kern-Regel „keine Pflaster, keine stillen Lücken“ meint.

**Offen, gehört in die E10-Planung, nicht hierher:** entweder bleibt die lokale Wertungs-Ableitung bestehen und wird künftig aus LangSmith-Daten statt aus `bench_ingest` gespeist, oder Eskalation und Rotation bekommen eine neue Quelle. **Bis das entschieden ist, steht `model_scores.py` samt Tests NICHT auf der Abbau-Liste.**

**Rest, der bewusst bleibt:** die versteckten Testtafeln in `_judge.py:63-98` sind Inhalt, kein Werkzeug.

**Reissleine:** Bewerter am Experiment abwählen; der Code-Bewerter aus E0 bleibt als Rückfall.

*Laiennotiz: statt einer Note, die alle gleich gut aussehen lässt, ein direkter Vergleich.*

### E4 — Warteschlange + Rückfluss

Warteschlangen mit eigener Kriterien-Rubrik; Bewertung an **jedem** Zwischenschritt; paarweise Warteschlangen für A/B; Feedback-Vorgaben je Arbeitsbereich (kontinuierlich, kategorial, Freitext). Rückfluss über `corrections_dataset_id`, `use_corrections_dataset`, `num_few_shot_examples`.

**Klasse 1** — überwiegend Konfiguration. **Vorbedingung: E3a** (der Rückfluss braucht einen LLM-Richter, das Urteilen selbst nicht). **Ablösung: nichts** — gibt es bei uns nicht. **Reissleine:** Warteschlange löschen.

*Laiennotiz: Deine Korrekturen landen im Richter, nicht in einer Datei.*

### E5 — Online-Bewerter

Bewerter (LLM oder Code) an ein Projekt gebunden, Stichprobenrate, Kostenbremse je Bewerter, rückwirkend anwendbar. Mehrturn-Bewerter beurteilen ganze Gespräche nach Leerlauf.

**Am Paket nachgemessen 2026-08-15 (`langsmith` 0.10.10) — drei Befunde, die den Absatz darüber einschränken:**

| Frage | Befund | Beleg |
|---|---|---|
| Bewerter per Programm anlegbar? | **Ja**, über `client.evaluators` (`create/update/list/delete/retrieve/spend`) — **nicht** `client.online_evaluators`, den Zugang gibt es nicht | `client.py:1520-1524` |
| Wie bekommt der Modell-Richter seine Rubrik? | **Nicht als Text** — nur als Verweis auf einen Prompt **beim Anbieter** (`prompt_repo_handle` + `commit_hash_or_tag` + `variable_mapping`) | `CreateOnlineLlmEvaluatorRequestParam` |
| Bindung an Läufe (Filter, Stichprobenrate)? | **Nicht im Paket.** Die Bindungsregel ist nur lesbar und trägt `dataset_*` · `session_*` · `group_by` · `spend_limit` · `spend_usd` · `trace_count` + Korrektur-Felder — **kein Filter-, kein Stichprobenfeld.** Die einzige `sampling_rate` betrifft die Mitschrift, nicht die Bewertung | `types/online_evaluator_run_rule.py` · `client.py:681-699` |

**Folge für den Schnitt:** E5 zerfällt in **E5-0** (Messung, planbar) und
**E5-1/E5-2** (die zwei Bewerter, **geparkt** — siehe Bau-Karte, dort stehen die
Park-Felder). Zwei Kontra-Prüfer und zwei Gegencheck-Runden haben den Schnitt
erzwungen: *„die Wirkungsbehauptung widerspricht der eigenen Messung."*

**Offene Frage an Hans, aus dem zweiten Befund:** Der Modell-Richter verlangt
seine Rubrik als Prompt beim Anbieter. Damit wandert ein von Hans freigegebener
Text aus unserem Repo in ein fremdes Register — **dieselbe Familie wie die
offene E2-Frage** (Prompts im Klartext).

**Keine Ablösung durch E5** (Kontra 2026-08-12, beide Prüfer bestätigt). Die vier Dateien `scripts/bench_render.py` (897) · `scripts/bench_g4_erhebung.py` (430) · `scripts/bench_live_review_record.py` (416) · `scripts/bench_live_finding_import.py` (287) = **2.030 Zeilen** (nachgemessen 2026-08-12; die frühere Angabe 3.410 war falsch gerechnet). Sie gehören zum Ereignis-Ledger von `SYS-BENCH-LIVE-01` und werden **nicht** vom Online-Bewerter abgelöst, sondern verteilt über **E3a (Paarvergleich) · E4 (Warteschlange) · E6 (Fund-Board)**; der Abbau selbst läuft über **E10**, Datei für Datei mit eigenem Go.

**Nicht dazugehörig:** die Hälfte „Sperre & Nachweis" (3.553 Z) hängt als Tor in der Git-Maschinerie und an der Panel-Review 2026-09-30 bei Set-D.

**Zwei Nebenwirkungen, vorab benannt:** Online-Bewertung stuft Spuren automatisch auf die **lange Aufbewahrung** hoch (voreingestellt an). Mehrturn-Bewerter: nur Läufe jünger als 7 Tage, höchstens 10 je Arbeitsbereich.

**Klasse 2. Vorbedingung: E1 + E3a. Reissleine:** Bewerter abschalten (Stichprobenrate 0).

*Laiennotiz: der Betrieb wird benotet, ohne dass jemand danach fragt.*

### E6 — Muster-Erkennung

Bis zu 1.000 Spuren, Gruppierung zu Mustern und Fehlerarten, Zeitplan täglich/wöchentlich/frei, Issue-Board je Projekt mit GitHub-Verknüpfung. **Verfügbarkeit: Plus- und Enterprise-Tarif — vor der Planung zu prüfen** ([Memo](../memos/MEMO_SYS-LANGSTACK-01.md), Punkt 2).

**Klasse 1** — Konfiguration. **Ablösung:** die Handarbeit im Fehlerbild-Memo, **nicht das Memo** — das bleibt Ort der Lehre.

*Laiennotiz: wiederkehrende Fehler fallen auf, bevor jemand sie sucht.*

### E7 — Hub

Prompt-Verwaltung mit Commits, benannten Marken, den reservierten Umgebungen `staging`/`production` samt Rücksprung, Eigentümer-Rechten, Spielwiese. **Seit SDK 0.7.35 auch Verzeichnisse:** `push_agent`/`pull_agent`, `push_skill`/`pull_skill`.

**⚠ Berührt P0.** Der Kern verbietet in-place-Änderungen an `prompts/*.md` und stoppt hart bei >50 % Kürzung oder fehlendem `---`-Kopf. **Diese Etappe braucht eine eigene Hans-Entscheidung, getrennt vom Bau-Go.**

**Klasse 3. Reissleine:** die Dateien im Repo bleiben Quelle, bis der Hub nachweislich trägt — kein Löschen vor dem Nachweis.

#### 📋 Faktenlage zum Persona-Schutz (erhoben 2026-08-14, für den Prüfstand-Entscheid)

| Was | Beleg |
|---|---|
| **Die Regel steht auf einem echten Schaden, nicht auf Vorsicht.** `Regie_Agent_v19.md` wurde mit 31 Zeilen Chat-Text überschrieben — statt 816 Zeilen Persona. Der Agent lief danach **monatelang ohne echte Persona**; es fiel nicht auf, weil der Kern viel auffing | `regeln/feedback_persona_schutz.md:11` |
| **Sie ist nicht absolut** — es gibt seit 2026-05-12 eine Ausnahme mit fünf Auflagen (Hans-Erlaubnis pro Welle · Pre-Audit der Kürzung · Integritäts-Prüfung vor/nach · Smoke-Test · Kopier-Muster) | ebd., Sektion B |
| **Sie greift nur an Werkzeug-Aufrufen.** `evaluate(tool_name, tool_input, prior_text)` prüft Schreib-/Änderungs-Befehle eines Agenten; ein Programm, das die Datei direkt öffnet, läuft daran vorbei — **genau das wäre der Hub-Rückweg** | `scripts/hooks/checks/persona.py:131` |
| **Sie ist auf `prompts/` verdrahtet** (`.md` unterhalb eines `prompts/`-Ordners), die 17 Rollen-Dateien unter `.opencode/agent/` fallen **nicht** darunter | `scripts/hooks/checks/persona.py:25-33` |
| **Zweiter, unabhängiger Wächter:** der Integritäts-Abgleich kennt die erwarteten Prüfsummen aller Personas und meldet Abweichungen | `regeln/feedback_persona_schutz.md:18` |

**Lesart, offen benannt:** die **Substanz** der Regel ist belegt, ihre **Form** ist prüfenswert — Werkzeug-gebunden statt am Dateisystem, auf einen Ordnernamen verdrahtet, mit einer Ausnahme-Prozedur, die auf die eingefrorene KS-App zugeschnitten ist. Das ist eine **Neufassung, keine Abschaffung** — und sie bleibt **Teil von E7** (Hans-Entscheid 2026-08-14, kein eigenes Ticket).

#### ❓ Die fünf offenen Fragen zum Persona-Schutz (aufzurufen mit dem E7-Trigger)

**F1 — Woran soll der Schutz hängen?** Heute an **Werkzeug-Aufrufen**: er sieht, was ein Agent per Schreib-/Änderungsbefehl vorhat (`persona.py:131`). Ein Programm, das die Datei direkt öffnet, ist unsichtbar für ihn. *Wollen wir diese Lücke schließen — etwa über einen Vorher-Nachher-Vergleich am Dateisystem, der jeden Schreibweg erfasst — oder ist sie tragbar, solange nur Agenten schreiben?* Für die Beantwortung zählt: der Hub-Rückweg aus E7 wäre genau so ein Programm gewesen.

**F2 — Was gehört überhaupt unter Schutz?** Heute: `.md` unterhalb eines `prompts/`-Ordners (`persona.py:25-33`). **Nicht** abgedeckt: die **17 Rollen-Dateien** unter `.opencode/agent/`, aus denen jede Bau-Rolle ihren Auftrag zieht. *Sind die Rollen-Dateien gleich schutzwürdig?* Die Schadensbilder unterscheiden sich: eine zerstörte Persona wirkt **schleichend** (der v19-Fall fiel monatelang nicht auf), eine zerstörte Rollen-Datei wirkt **sofort** — sie fällt beim nächsten Lauf auf.

**F3 — Ist die 50-%-Schwelle noch das richtige Maß?** Sie stammt aus einem Fall, in dem **96 %** wegfielen (816 → 31 Zeilen). Sie schlägt aber auch bei legitimen Umbauten an — deshalb existiert die Ausnahme mit fünf Auflagen. *Schwelle beibehalten, oder auf ein inhaltliches Kriterium umstellen* — etwa: Kopf intakt **und** eine gesicherte Vorfassung nachweisbar, statt einer Prozentzahl?

**F4 — Wofür gilt der Schutz nach dem Einfrieren?** Die geschützten Personas gehören zur **eingefrorenen** KS-App. *Wird er damit zum Archiv-Schutz für unveränderliche Artefakte — und was schützt dann die Artefakte von KS 2.0, die es noch nicht gibt?*

**F5 — Wer erteilt die Ausnahme, wenn niemand zusieht?** Die Ausnahme verlangt „explizite Hans-Erlaubnis **pro Welle**". Das setzt einen Menschen im Ablauf voraus. *Bleibt das so — und wenn ja, ist die Regel damit eine bewusste Bremse gegen unbeaufsichtigtes Arbeiten an Personas?* (Beobachtung, kein Befund: ein autonom laufender Bau hätte diese Erlaubnis nicht.)

*Laiennotiz: Personas bekommen Versionen und einen Rückwärtsgang.*

### E8 — Gedächtnis-Umbau (RAG-Achse)

> ⏭ **ABGETRETEN 2026-09-12** an Initiative **SYS-RAGMEM-01** (set-r-4), Hans-Go 2026-09-12 (set-r-3-Chat). E8 verlässt diese Initiative und wird in SYS-RAGMEM-01 mit eigenem Wellen-Schnitt und eigenem Fremdlösungs-Nachweis geplant. **Verkopplung:** E1 erfüllt; Vektorspeicher-Entscheid/LangMem-Nachweis/RAG-Richter bleiben verfolgte Abhängigkeiten. Der folgende E8-Inhalt bleibt als Richtungs-Record erhalten (NICHT gelöscht) — die Weiterplanung führt SYS-RAGMEM-01. Beleg: [MEMO_SYS-RAG-E8-CARVEOUT-01](../memos/MEMO_SYS-RAG-E8-CARVEOUT-01.md), scope_control §3 (4 Punkte beantwortet).

**Fremdlösungs-Kandidat, gefunden 2026-08-12: [LangMem](https://blog.langchain.com/langmem-sdk-launch/)** — LangChains eigenes Gedächtnis-Paket, gebaut auf genau die drei Arten oben (semantisch · episodisch · prozedural), eingebettet in LangGraph. Das ist deutlich näher an der Aufgabe als die nackten RAG-Bausteine, mit denen dieser Abschnitt bisher argumentierte. **Der vollständige Nachweis nach `WFB-FVE-01` gehört in die E8-Planung** — dort auch die Konkurrenz-Kandidaten und die Speicher-Wahl.

**Beleglage RAG-Bausteine (bleibt gültig):** LangSmith baut RAG **nicht** — null Treffer für Vektor-Speicher, Zerteiler, Dokument-Lader im ganzen Paket; „Sucher"/„Einbettung" nur als Etiketten für Beobachtetes. Die fünf Bausteine liegen bei **LangChain**.

**Dreizehn lokal betreibbare Vektor-Speicher dokumentiert:** Chroma · im Arbeitsspeicher · Milvus · Qdrant · pgvector · pgvectorstore · Elasticsearch · Weaviate · Redis · Valkey · Neo4j · MariaDB · CockroachDB. *(FAISS hat keine eigene Doku-Seite mehr.)* **Auswahl ist offen** ([Memo](../memos/MEMO_SYS-LANGSTACK-01.md), Punkt 5).

**IST-Zustand, gemessen 2026-08-12 — die frühere Behauptung war falsch:** `regeln/` wird beim Start **nicht** vollständig geladen. `opencode.json` → `instructions` lädt fünf Dateien (`agents/_kernel.md` · `AGENTS.md` · `docs/tech/SCRIPTS.md` · `regeln/MEMORY.md` · `docs/rules/regel_prioritaeten.md`); von `regeln/` kommt allein der **Index** `MEMORY.md` mit, nicht die 109 Einzeldateien. Damit ist die Ladelast-Begründung hinfällig und die Berührung mit `SYS-MEM-001` entfällt. Der Auftrag steht seither auf **Hans' Direktive** (2026-08-12), nicht auf Ladelast.

**Wirkung:** aus einem Ordner mit Dateien und einem handgepflegten Verzeichnis wird ein befragbares Gedächtnis über alle drei Arten (Wissen · Erfahrung · Verhalten, siehe Ebene A). Bewertbar über die vier RAG-Richter (Korrektheit, Relevanz, Belegtheit, Treffer-Güte).

**Klasse 4 — eigener Wellen-Schnitt, eigener Fremdlösungs-Nachweis, passt nicht in eine Welle.** Vorbedingung: E1 (für die Sichtbarkeit der Abrufe). **Reissleine:** der heutige Weg (Index lesen, Datei öffnen) bleibt unangetastet, bis das Gedächtnis belegt trägt — es wird nichts entfernt, sondern danebengestellt.

*Laiennotiz: das System wird gefragt und antwortet, statt dass jemand ein Verzeichnis liest und rät.*

### ~~E9 — Graph-Anschluss~~ ❌ gestrichen (Kontra 2026-08-12)

**Keine Etappe dieser Initiative** — die Kontra-Prüfung hat sie als Welle gestrichen, und dieser Abschnitt hat den Schnitt bis Fassung 11 nicht nachvollzogen (Gegencheck Runde 3, `gpt-5.5`). Er steht nur noch als **Verweis** hier, damit die Verbindung nicht verlorengeht:

Betroffene fremde Tickets: `SYS-GRAPH-01` (D1, W-GRAPH-1…5 ✅), `SYS-GRAPH-STUFE1` (erledigt, set-r-2), `SYS-GRAPH-STUFE2` (Phase 1 komplett), `SYS-GRAPH-RESUME` (ruht). Der Anschluss der Mitschrift an den Bau-Ablauf wird ein **Folgepunkt dort**, bei set-r-2 — Übergabe, keine Welle hier. **Diese Initiative schluckt die Tickets nicht.**

### E10 — Abbau

Quelle: [MEMO_Wertungsschicht-Restnutzen](../memos/MEMO_Wertungsschicht-Restnutzen.md) — 39 Dateien, sieben Gruppen, je Datei ein Urteil mit Beleg. **Urteilsliste, keine Abriss-Genehmigung.**

**Klarste Fälle:** elf Dateien ohne einen einzigen Aufrufer, darunter alle sechs Musterlösungen `_ref1..6.py`. **Gruppe 6** (6 Dateien / 3.912 Z) gehört gar nicht zur Modell-Wertung und ist eigenständig zu entscheiden.

**Je Datei eine eigene Teil-Welle, Klasse 1–2, mit eigenem Go. Reissleine:** Git — jede Löschung ist ein eigener Commit. **Abnahme je Welle:** Tests laufen, und die abgebaute Fähigkeit ist beim Anbieter belegbar vorhanden.

*Laiennotiz: erst wenn der Ersatz nachweislich läuft, verschwindet das Alte.*

---


#### ✅ E11-0 gebaut und in Betrieb (2026-08-16) — Rang 1 erledigt

**Was jetzt geht, was vorher nicht ging:** Ein Prüflauf beim Anbieter sagt jetzt
selbst, zu welchem Prüfvorgang er gehört. Vorher war das nur aus Fließtext im
Bauplan zu erschließen — und für Plan-Gegenchecks, die bewusst **vor** der
Wellen-Nummer laufen, überhaupt nicht.

| Wert | Sagt |
|---|---|
| `pruefung_id` | Welcher Prüfvorgang — ein Lauf von `gegencheck.py` = ein Vorgang |
| `pruef_runde` | Die wievielte Überarbeitungs-Runde des Routers; fehlt die Angabe, steht **sichtbar** `unbekannt` statt gar nichts |
| `pruef_platz` | Welcher der beiden Prüfer-Plätze — **ein Ersatz erbt den Platz** des Ausgefallenen |
| `pruef_versuch` | Anlauf auf genau diesem Platz — **`0` = Startbesetzung, `1` = erster Ersatz** (die Zählung beginnt bei null; gemessen 16.08.) |

**Der eigene Prüflauf war der erste Anwendungsfall.** Das Audit-Tor dieser Welle
lief mit `--pruef-runde 1` bzw. `2`, und in Runde 1 fiel ein Prüfer aus, während
ein Ersatz nachrückte — genau der Fall, den `pruef_platz`/`pruef_versuch`
auseinanderhalten sollen.

**Was die Prüfung kostete — vier Befunde, alle zutreffend:**

| Stelle | Befund | Antwort |
|---|---|---|
| Spec-Gegencheck R1 | `runde_nr` zählt **global**, nicht je Platz — bei zwei Ausfällen bekäme der erste Ersatz von Platz 1 die Zahl `2` | eigener Zähler je Platz; `runde_nr` unangetastet |
| Spec-Gegencheck R1 | Der Abnahme-Filter suchte einen Schlüssel, den es auf dem gewählten Weg nicht gibt — **zwei Namensschemata** nebeneinander | §3b neu: Rohname am Hüllen-Lauf, `ks_`-Präfix nur auf dem Collector-Weg |
| Spec-Gegencheck R2 | Die Spec verlangte an zwei Stellen **Gegensätzliches** zum fehlenden `--pruef-runde` | §3c: Adapter schreibt nur Gesetztes, den Platzhalter setzt `gegencheck.py` |
| Audit R1 | Der Bau entschied per **Parameter-Zählung**, ob die Gegenstelle die neue Form annimmt — eine Naht mit sechs Parametern in anderer Form wäre falsch gerufen worden | `Signature.bind` als Probe, einmal statt je Runde, `_nimmt_pruefkennungen` |

**Drei der vier sind derselbe Griff:** etwas Vorhandenes wiederverwenden, ohne
nachzusehen, was es wirklich tut.

**Nebenbefund, an set-r-4 gemeldet (`SYS-PULS-KANAL-01`):** Vier Prüfläufe
starben am **Wiederholungs-Riegel**, weil im Diff fünfmal eine neue
Test-Attrappe stand, die das Wort `error` enthält. `_ist_fehlerartig` stuft sie
als Fehlerzeile ein (selbst nachgemessen), `signatur()` normiert die Ziffern —
alle fünf Vorkommen tragen dieselbe Signatur. **Vier Modelle, zwei
Anbieter-Familien, wortgleicher Beleg.** Die W2-Fassung von `SYS-PULS-KANAL-01`
war installiert; sie trennt „wer spricht" am **Signal**-Riegel, der
**Wiederholungs**-Riegel daneben hat diese Trennung nicht. Akte:
`docs/befunde/MEMO_Pruefer-Ausfaelle.md`, neues Bild **J**.
**Folge für dieses Audit:** beide GO-Urteile kommen aus derselben
Anbieter-Familie — offen gesagt, nicht kaschiert.

### ⚠ SCOPE-ÄNDERUNG (E11-0, 2026-08-16)

**`rein`** — **ein vierter Wert `pruef_versuch`** neben den drei im E11-Konzept
genannten. *Grund:* „Runde" meint an zwei Stellen zwei verschiedene Dinge — die
Überarbeitungs-Runde des Routers und den Nachrück-Versuch eines Ersatz-Prüfers.
Mit drei Werten bekämen ein ausgefallener Prüfer und sein Ersatz dasselbe
Etikett, und E11a-1 könnte seine Note nicht zuordnen. *Umfang:* ein Feld auf
demselben Weg, kein neuer Mechanismus. Vorgelegt und mit dem Bau-Go am
2026-08-16 angenommen.

### ⚠ SCOPE-ÄNDERUNG (E11b-0, 2026-08-17)

**`rein`** — **eine neue Vorwelle `E11b-0`: Prüfungen sagen künftig, welcher Art
sie sind** (`plan` · `audit` · `kontra` · `smoke`). *Grund:* Heute tragen alle drei
dasselbe Etikett, und ohne Trennung zählt E11b **belegt Falsches** — an dieser
Initiative gemessen meldete der geplante Filter **2 Bau-Prüfvorgänge, obwohl null
Audits liefen** (`plan/temp_reports/MESS_E11B_SELBSTBELEG.md`). Der vierte Wert
`smoke` kam durch einen Prüf-Befund dazu: der Selbsttest des Prüfwerkzeugs ist
keine der drei Prüfarten. *Umfang:* `pruef_art` steht **neben** `anlass`, statt
`anlass` aufzuteilen; die Verbrauchs-Achse bleibt unverändert. Damit bleibt der
Hans-Entscheid vom 2026-08-07 gültig — er war ausdrücklich bedingt umkehrbar
(*„Umkehrbar, sobald die Zahlen etwas anderes sagen"*, `docs/renovation/bauplaene/BAUPLAN_SYS-SICHTBARKEIT-01.md:750-752`), musste am Ende aber gar nicht umgekehrt
werden. Vorgelegt als blockierter Entscheidungspunkt nach zwei verbrauchten
Prüfrunden; **Hans-Entscheid 2026-08-17: Weg 2, Trennmerkmal zuerst.** E11b-0 ist
seit 2026-08-18 gebaut und in Betrieb.

**Kein `verworfen`, kein `geparkt`.** E11b selbst bleibt vollständig im Scope,
nur die Bau-Reihenfolge ändert sich.

## Fassungs-Historie

| # | Datum | Was |
|---|---|---|
| 50 | 2026-09-18 | **K5-Folgetag-Check E5-BASIS PASS — Abnahme K1–K6 vollständig; reine Doku-Pflege, kein Bau.** Echter Lauf `00000000-0000-0000-aeea-32c62bf516b1` (01:12:34 lokal) trug automatisch genau eine Note `e5_grundbetrieb` score `1.0`; verifiziert ~5 Min nach Lauf-Ende per read-only Konto-Check (`note_verifikation.py`). Beleg: [BAUPLAN_W-LANGSTACK-E5-BASIS](BAUPLAN_W-LANGSTACK-E5-BASIS.md) §Abnahme. |
| 49 | 2026-09-17 | **E2-Dokumentationsaudit (§8.4) bestanden — reine Doc-Pflege, kein Bau.** Unabhängiger read-only Prüf-Subagent hat jede E2-Doku-Aussage gegen Code/Commit/Testlauf geprüft: §8.2/§8.3-Replay-Zahlen deckungsgleich mit den Laufberichten (`treffer=42`, 35 parsbar, 3 unparsbar, 17 Lauf-Fehler; Idempotenz-Tripel), config-Beispielform byte-genau gegen `langstack_ernte_urteil.py:187-213`, Konstanten/Fail-open belegt, `pytest tests/test_langstack_ernte_urteil.py` → **22 passed**, Verlinkung + Cross-Doc-Status konsistent, keine überzogenen Behauptungen. **Zwei kosmetische Korrekturen umgesetzt:** Aufruf-Anker `gegencheck.py:3215`→`:3318` (Haken `:3354`) im E2-Plan (§0/§0b/§1) nachgezogen; §8.1-`plan`-Wert „90/233" als 14.09.-Snapshot ausgewiesen (Datensätze wachsen weiter, Konto-Messung 17.09.: 143/160/61). E2 damit doku-seitig sauber — in Schicht 1 in den ✅-Block verschoben (Abnahme empfohlen + Doku-Audit bestanden); Zähler bewusst unverändert (kein Gesamt-✅). |
| 48 | 2026-09-17 | **Hans-Übersicht chronologisch neu geordnet + Kopf auf Bauplan-Form gebracht — reine Doc-Pflege, kein Bau.** Die Etappen-Tabelle war stale und ungeordnet: die am 17.09. abgenommene Welle `W-LANGSTACK-E5-BASIS` und die offene `W-LANGSTACK-ZUORDNUNG-2` fehlten ganz, die Reihenfolge war weder chronologisch noch klar. Tabelle jetzt in **drei Statusblöcke** (✅ Fertig chronologisch nach Veröffentlichungs-Datum · 🔨 in Abnahme/Entscheidung · 📋⏸ geplant/geparkt), **Datums-Spalte** ergänzt, `E5-1 = W-LANGSTACK-E5-BASIS`, `W-LANGSTACK-ZUORDNUNG-2` und die gestrichene `E9` aufgenommen; alte Beschreibungen wortgetreu erhalten. „Was bei Dir liegt" auf den 17.09.-Stand gebracht, Schicht-2-Zeile E5-1 nachgezogen, Legende erweitert. **Kopf formkonform (SYS-DOCWACHT-01 F2):** Stand-Zeile auf strikt 1-zeilig gekürzt, der „Historische Fassungskopf vom 02.09." (Fassung 44/43/… — ohnehin doppelt in dieser Historie) vor der Hans-Übersicht **aufgelöst**; sein einziger nur-dort-stehender Inhalt (Update-Log 13.09.) ist als Eintrag #46 gerettet. |
| 47 | 2026-09-17 | **E5-1 = W-LANGSTACK-E5-BASIS gebaut, abgenommen, veröffentlicht — Grundbetrieb (Ziel A) live.** Regel `KS E5 Grundbetrieb (set-r-3)` am Konto aktiv: **modell-freier** Code-Bewerter `e5_grundbetrieb` (score 1), Filter `cli_adapter.run`/`chain`, Rate **100 %**, kein Backfill. **Abnahme K1/K2/K3/K4/K6 PASS** an zwei echten Läufen (je genau eine Note), **K5-Folgetag-Check 18.09. offen**. Audit-Tor **R5 GO/GO** (`glm-5.2`/`gemini-3.7-flash-high`, 5 Runden). Konto-Störung 429 (01:56–~15:50) dokumentiert, Hans auf Pay-as-you-go umgestellt; Rückstau ohne Backfill verworfen (by design). Veröffentlicht **main `856ec001d`** (Weg B). Beleg: [BAUPLAN_W-LANGSTACK-E5-BASIS](BAUPLAN_W-LANGSTACK-E5-BASIS.md), PROT 2026-09-17. |
| 46 | 2026-09-14 | **E2 = W-LANGSTACK-E2-URTEIL: Code/Audit/Abnahme auf main berichtigt — Betriebsabnahme separat offen.** Neuer Erfassungshaken gebaut, auditiert, veröffentlicht (Code `3c172d439`, Statusdoku `c049e6e2d`, Merge `33995e4e3`); §8.1–3 im bestehenden Umfang belegt (233 Beispiele aller drei Arten, Wiederholungsfall ohne Duplikat, Plan-Replay 42 Treffer/35 parsbar/17 Lauf-Fehler). **Freigabedatum 11.09.**, Vergleich misst **Prüferübereinstimmung statt Bauqualität**, E5-Abhängigkeit korrigiert (E5-1 ist keine Voraussetzung); Alt-Retrakt (E2-ERNTE, 07.09.) historisch erhalten. **Unabhängiges Dokumentationsaudit (§8.4) offen**, kein Gesamt-✅, keine Statusmarker-Inflation. |
| 45 | 2026-09-07 | **W-LANGSTACK-AUSWERT-1 gebaut, geprüft, veröffentlicht — B3-Nachmessung geparkt.** B1 (`welle_id` leitet sich aus dem aktiven Claim ab, `welle_locks.py:544` `welle_id_from_claim`, eingehängt in `cli_adapter.py` + `gegencheck.py`) und B2 (`agy`-Rolle als Trace-Label im Gegencheck-Pfad; A4-Ausnahme in `KONZEPT_SYS-NEUTRAL-REST.md`) gebaut, **216 Tests grün**, **Audit-Tor 2×GO** (gpt-5.5-fast, Runde 1 + 2, je eigener Testlauf; der zweite Prüfer-Platz beide Runden werkzeugbedingt ausgefallen — otel + kimi-Kontingent, `MEMO_Pruefer-Ausfaelle.md:851`) und als Commit **`f78e5ceb4`** veröffentlicht. **B4** (Diagramm-Definitionen) steht in Referenz §8. **B3** (Nachmessung am Konto, dass `welle_id`/`agy`-Rolle als durchsuchbares Merkmal ankommen) **nicht gelaufen — blockiert:** Windows Smart App Control (erzwingend) blockt die unsignierte `otelcol-contrib.exe` (WinError 4551) → Trace-Dienst tot, nichts erreicht das Konto; trifft **alle Sets**, kein signiertes otel-Windows-Build (OTel-Issue #1672 offen). **Hans-Entscheid 2026-09-07: Code jetzt abschließen, B3 + otel/SAC als getrackter Folgepunkt** (Park-Karte B3 in Ebene A, Review 2026-10-15). Als Welle in Schicht 1 + Ebene A eingehängt; Gate-Records bleiben im Plan-Doc `BAUPLAN_W-LANGSTACK-AUSWERT-1.md` (§6/§8/§9). **Kein neuer Befund über den Bau hinaus.** |
| 44 | 2026-09-02 | **E1d ist überall als erledigt geführt — kein Bau, reiner Status-Nachzug.** Die Etappe war seit dem **2026-08-30** gebaut, durch das Audit-Tor und als Commit **`be6894f72`** auf `main` veröffentlicht; die Übersichts-Stellen dieses Bauplans führten sie trotzdem weiter als „🔨 Bau-Go erteilt". **Vier Stellen nachgezogen:** (1) die **Etappen-Tabelle** in Schicht 1 — Stand jetzt „✅ gebaut + veröffentlicht 30.08.", die Zeile steht im erledigten Block direkt hinter **E11b** statt zwischen den offenen Etappen; (2) die **Bau-Angaben** in Schicht 2 — Commit-Spalte jetzt `main-Commit be6894f72` (das Plan-Doc `plan/temp_reports/PLAN_E1d.md` bleibt als Verweis stehen, ausdrücklich als **nicht versioniert** gekennzeichnet), Test/Audit-Spalte mit **86 passed, 6 subtests passed** und dem **Audit-Tor über drei Runden** (Runde 1 und 2 je ein begründetes NO-GO — fehlender `opencode.json`-Befund; Beleg-Verweis auf ein nicht versioniertes Papier; falsche Zahl in der Schlüssel-Liste —, alle behoben, **Runde 3 zweistimmig GO** mit `opencode/gpt-5.6-sol-fast` + `opencode/mimo-v2.5-free`), dazu die **zwei Prüfer-Ausfälle** (Bild H, Kontingent) mit Verweis auf `docs/befunde/MEMO_Pruefer-Ausfaelle.md` — beide selbsttätig ersetzt, beide Runden blieben zweistimmig —, das Bau-Modell `opencode` / `zai-coding-plan/glm-5.3` und die **vier tatsächlich gebauten Dateien** (`scripts/cli_adapter.py`, `config/otel_collector.yaml`, `tests/test_cli_adapter_trace.py`, `tests/test_otel_collector.py`); der opencode-Launch-Wrapper und `opencode.json` sind dort jetzt ausdrücklich als **nicht gebaut** markiert (Befund „Quelle schweigt", Fassung 41/42), `.claude/settings.json` blieb unberührt (eigenes Go, Park-Karte); (3) die **Ebene-A-Überschrift** zu E1d — „✅ gebaut + veröffentlicht 2026-08-30" statt „🔨 Bau-Go erteilt", mit dem Bau-Satz im Einleitungsabsatz; (4) der Daten-Defekt **D3** in der Defekt-Tabelle („`model`, `rolle`, `cli` sind keine durchsuchbaren Merkmale", gemessen 28.08.) ist als **behoben** markiert — offen bleibt dort allein, dass die CLI `agy` keine Rolle mitgibt. Ebenso nachgezogen: die Zeile zu `W-LANGSTACK-ZUORDNUNG-1` sagt jetzt „in E1d gebaut" statt „wird in E1d gebaut", und die Stand-Phase nennt E1d. **Nichts inhaltlich Neues** — die Abnahme am Empfänger (Fassung 43) und die Befunde zu `agy` und Kontra stehen unverändert. |
| 43 | 2026-09-02 | **Die E1d-Abnahme am echten Empfänger ist nachgeholt — kein Bau, reiner Mess-Nachtrag.** Der Bau vom 30.08. (Commit `be6894f72`, drei Merkmale `cli`/`model`/`rolle` in `TRACE_METADATA_FELDER`, `scripts/cli_adapter.py:283-287`) war durch Tests gedeckt, aber **niemand hatte am Empfänger nachgemessen**, ob die Merkmale bei LangSmith ankommen. Am 2026-09-02 nachgeholt, **rein lesend**, Projekt `ks-bau`. **Ergebnis: sie kommen an.** Filter `welle_id = W-LANGSTACK-E1D` liefert **9 Läufe** (`cli_adapter.run`), alle vom 30.08.: ein Bau-Lauf (12:56:34 UTC) und acht Prüf-Läufe aus drei Audit-Runden (`bf3cc77d23c1`, `4a80b4ae2fa6`, `734cdc85c4bd`). Beispiel-Lauf `bf3cc77d23c1`, Platz 0, 13:06:36.610 UTC trägt vollständig `anlass=pruefung`, `cli=opencode`, `model=openai/gpt-5.5-fast`, `pruef_art=audit`, `pruef_platz=0`, `pruef_runde=1`, `pruef_versuch=0`, `pruefung_id=bf3cc77d23c1`, `rolle=ks-pruefer`, `set_id=set-r-3`, `welle_id=W-LANGSTACK-E1D` — acht alte plus drei neue Felder. **Vorher/nachher sauber getrennt:** 100 Läufe **vor** dem Bau (28.08. 23:07 – 30.08. 12:56 UTC) tragen zwei Muster (87 × die acht alten Felder, 13 × vier Felder ohne Prüf-Block); **nach** dem Bau dieselben zwei Muster **plus** `cli` und `model` (139 von 148 Läufen) und `rolle` (66 von 148) — **kein weiteres Feld kam dazu, keines verschwand**, der Unterschied ist exakt die drei. **Randnotiz ohne Handlungsbedarf:** neun Läufe aus dem Arbeitsordner `set-r` (Welle `W-BAUSYS-S3-1-ADRESSE`, 30.08. 13:01–15:00 UTC) kamen ohne `cli`/`model` an — der Ordner hatte den Stand noch nicht gezogen; ab 30.08. 15:00 UTC tritt es nicht mehr auf. **Erster Befund, neu und als Folgepunkt festgehalten: die CLI `agy` reicht keine Rolle durch.** Von 148 Läufen nach dem Bau tragen **66** eine Rolle, **82** nicht, **null** einen leeren Wert oder „unbekannt" (`ks-pruefer` 64 ×, `ks-recon-empirie` 1 ×, `ks-recon-historie` 1 ×). Die Lücke ist **systematisch**: 54 Bau-Läufe (`opencode`) und **alle 18 `agy`-Prüf-Läufe** geben keine Rolle mit, `opencode`-Prüf-Läufe tragen sie fast immer. **Folge für jede Auswertung: wer nach Rolle gruppiert, sieht den Runner `agy` gar nicht** — er verschwindet, statt als „ohne Rolle" gezählt zu werden. Das ist die beim Bau bereits benannte Eintrage-Regel (optionale Felder nur bei wahrem Wert, Kommentar an `TRACE_METADATA_FELDER`); **neu ist ihre Reichweite** — sie war unbekannt und trifft ein ganzes Werkzeug vollständig. Ursache liegt **vor** der Metadaten-Projektion, im Aufruf, der dort keine Rolle mitgibt — **nicht behoben, nicht geplant**. **Zweiter Befund, Beleg-Ergänzung zu einem bekannten Punkt: Kontra-Läufe kommen als „unbekannt" an.** Die Kontra-Prüfung `1da81d5accc9` (30.08., 16:29:03 UTC, 2 Läufe) **existiert** in `ks-bau`, trägt aber `welle_id = "unbekannt"` und fällt damit aus jedem Wellen-Filter heraus. Das bestätigt **an echten Daten**, was bisher nur am Code belegt war (Fassung 37, Fund b: `scripts/kontra.py` kennt weder `welle_id` noch `set_id`, null Treffer). Board-Vorschlag von set-r-7: `W-LANGSTACK-KONTRA-WELLEID`. |
| 42 | 2026-08-30 | **Zahl-Korrektur am E1d-Befund `opencode.json` — kein Bau, Urteil unveraendert.** Ein Pruefer wies nach, dass die in Fassung 41 genannten „drei env-artigen Schluessel" unvollstaendig sind. Nachgemessen am frisch geholten Schema `https://opencode.ai/config.json`, systematisch ueber die ganze Struktur nach `env`/`environment`/`vars`/`variables`: es sind **vier**. Neu benannt ist `$defs.Config.properties.formatter.anyOf[1].additionalProperties.properties.environment` — er steht im selben Objekt wie `command: string[]` und setzt damit die Umgebung eines **gestarteten Formatierers**, nicht die des OpenCode-Prozesses. Die Tabelle in Ebene A unter E1d fuehrt jetzt alle vier mit vollem Schema-Pfad und Einordnung. **Das Urteil „Quelle schweigt" haelt** — keiner der vier setzt die Prozess-Umgebung von OpenCode selbst. |
| 41 | 2026-08-30 | **Die zwei E1d-Bau-Befunde stehen jetzt im Papier — Nachtrag aus Audit-Runde 1, kein Bau.** **(1) Spike-Befund F1** als eigener Unterabschnitt in Ebene A unter E1d: ein `attributes`-Prozessor arbeitet nur auf **Span**-Merkmalen; ein per `OTEL_RESOURCE_ATTRIBUTES` gesetztes `ks.set`/`ks.rolle` ist ein **Resource**-Merkmal und kaeme dort nie an — nur ein `transform`-Prozessor kann Resource → Span kopieren (gebaut als `transform/ks_resource`). Der Kommentar in `config/otel_collector.yaml` verwies dafuer bis hierher auf `plan/temp_reports/PLAN_E1d.md` — ein Papier, das **nicht** in der Versionsverwaltung liegt; der Verweis zeigt jetzt auf diesen Bauplan. **(2) Befund `opencode.json`:** auf die Frage, ob die Datei Prozess-Umgebungsvariablen setzen kann, lautet das Urteil **„Quelle schweigt"** — im Schema `https://opencode.ai/config.json` gibt es auf oberster Ebene kein `env`/`environment`/`vars`; die drei env-artigen Schluessel meinen den **MCP**-Unterprozess, den **LSP**-Unterprozess bzw. nur Anbieter-**Namen**, und die `{env:VAR}`-Ersetzung liest, statt zu setzen. **`opencode.json` bleibt in E1d unveraendert.** Als **belegter Ersatzweg, nicht gebaut, Entscheidung offen bei Hans** festgehalten: die Tuple-Form `["@devtheops/opencode-plugin-otel", { … }]` — Plugin-Optionen schlagen die Umgebungsvariablen (`node_modules/@devtheops/opencode-plugin-otel/dist/index.js`, README `:116-158`); Einschraenkung: `opencode.json` ist eine von allen Sets geteilte Datei, der set-eigene Wert braeuchte weiterhin eine Start-Umgebungsvariable. |
| 40 | 2026-08-30 | **E1d bekommt sein Bau-Go — mit einer benannten Ausnahme, und um drei Merkmale groesser.** Sechs Hans-Entscheide an einem Tag, alle im Plan-Doc `plan/temp_reports/PLAN_E1d.md` §9 im Wortlaut: **(1)** die Etappen-Kennung **`E1d` ist bestaetigt** (bis dahin Arbeitstitel). **(2)** Die Claude-Mitschrift **bleibt breit** — sie erfasst jede Claude-Sitzung im Repo, auch Sitzungen ohne Welle; Begruendung: die Regie-Sitzungen tragen ohnehin ein eigenes Rollen-Merkmal. **Auflage daraus, in beiden Plan-Docs festgehalten:** diese Sitzungen haben strukturell keine Wellen-Nummer und wuerden die „unbekannt"-Quote erhoehen, die `W-LANGSTACK-ZUORDNUNG-1` gerade senken will — **sie werden aus deren Abnahme herausgerechnet**. **(3)** `.claude/settings.json` bekommt ein **eigenes, separates Bau-Go** und faellt samt Sperr-Test aus dem Umfang von E1d: eine **Scope-Herausnahme**, kein Verwerfen, mit eigener **Park-Karte** in Ebene A (Wer set-r-3, Review 2026-10-15, Trigger = das eigene Go). Praktische Folge, laut benannt: ohne den Schalter-Block sendet die **Claude**-Regie noch nichts; gegengemessen wird ueber den opencode-Zweig. **(4)** **Kein Filter und keine Ausduennung** fuer den opencode-Zweig — erst bauen, dann messen; eine Ausduennungs-Quote waere eine stille Grenze und braeuchte Wert, Quelle und Konsequenz, beides unbekannt. Als Folge-Punkt festgehalten, nicht als Bauteil. **(5)** Der **Modellname wird in E1d gebaut**, nicht in `W-LANGSTACK-ZUORDNUNG-1` — dort **entfaellt die Etappe `Z3` vollstaendig** (sichtbar als „nach E1d verschoben" gefuehrt, nicht geloescht), samt `scripts/cli_adapter.py`, `tests/test_cli_adapter_trace.py`, dem `model`-Abnahmekriterium und der Frage F1. **Auflage:** E1d zieht den exakten Merkmals-Test `tests/test_cli_adapter_trace.py:761-763` mit — er vergleicht das Merkmals-Dict per `assertEqual` gegen eine exakte Erwartung und faellt bei **jeder** Erweiterung der Liste; ohne den Nachzug bliebe ein roter Test zurueck. **(6)** Aufgenommen werden **alle drei** Angaben — `model`, `rolle`, `cli` —, nicht nur `model`: derselbe Handgriff an derselben Liste. **Nebenbefund, selbst gemessen:** in `G:/01_Agent/welle_locks.json` ist am 2026-08-30 **`active_wellen` leer** — die in beiden Plan-Docs gefuehrten Kollisionen (set-r auf `cli_adapter.py`, set-r-9 auf `build.py`) bestehen **nicht mehr**; die alten Angaben sind als ueberholt gekennzeichnet statt geloescht. **Kein Bau in dieser Fassung — reiner Entscheid-Nachzug in den Papieren.** |
| 39 | 2026-08-28 | **Erstmals am echten Konto gemessen — die Tarif-Frage ist beantwortet, drei Daten-Defekte sind belegt, und ein Drittel unserer Prüfungen liefert kein Urteil.** Die Initiative schickt seit Wochen Spuren zum Anbieter, ausgewertet wurde nie; am 2026-08-28 zum ersten Mal, nur lesend, Projekt `ks-bau`, Zeitraum 14.08.–28.08. **Vollerhebung, nicht Stichprobe:** 843 von 843 Läufen mit Urteil und 910 von 910 Läufen mit Prüfungs-Nummer geholt (Ist gleich Soll). **Kernzahl: 287 von 843 Prüfläufen (34,1 %) enden ohne inhaltliches Urteil** (GO 325 / NO-GO 231 / LAUF-FEHLER 225 / UNPARSBAR 62); der Ausfall liegt bei allen drei Prüf-Arten bei rund einem Drittel, am höchsten beim Plan-Gegencheck (41,7 %). Dazu: **33 von 47 Wellen (70 %) brauchten mehr als eine Prüfrunde**, 92 von 391 Prüfvorgängen (24 %) mindestens eine Wiederholung; LAUF-FEHLER brechen im Median nach **7 s** ab und sind daran maschinell erkennbar. **Tarif (Memo-Frage 1, seit 2026-08-11 offen):** war `free_07_2026`, am selben Tag auf **`plus_07_2026`** gehoben — dazugekommen sind drei Arbeitsbereiche, Mitglieder praktisch unbegrenzt, Sitze, LLM-Gateway; **nicht** dazugekommen sind der **Massen-Export** (`can_use_bulk_export` bleibt `False`, `GET /api/v1/bulk-exports` → **403**, wörtlich *„Bulk exports are not enabled for this organization."*, laut Doku Enterprise-only für Anmeldungen nach dem 2026-08-03) und die **Verbrauchs-Zahlen** (`/usage`, `/usage/current`, `/orgs/current/current-plan` alle drei **404**). Es existiert bisher **kein einziges Dashboard** (`GET /charts/section` → 200 mit `[]`). **Aufbewahrung — der Punkt mit Frist:** `ks-bau` steht auf `trace_tier: shortlived`, an **jedem** gemessenen Lauf `ttl_seconds = 1209600` (**14 Tage**) und `trace_upgrade = False`; das ist eine **Einstellung je Projekt, nicht am Tarif** (Rechte `projects:increase-trace-tier` / `decrease` / `rules:configure-retention`), eine Anhebung wirkt aber **nicht rückwirkend**. Was älter ist, ist weg: 29.07.–14.08. liefert **0 Läufe**, während der Summen-Zähler für denselben Zeitraum noch **29.287** meldet — und die Kante wandert mit der Uhr (zwischen zwei Messungen 3,5 h auseinander verschwanden ~5 h Historie). **Daraus eine Hans-Entscheidung — noch am selben Tag gefallen:** `ks-bau` ist auf **„Extended" (400 Tage)** umgestellt, belegt am Konto durch `trace_tier: longlived` (vorher `shortlived`). **Drei Vorbehalte stehen dazu:** (a) **noch nicht belegt**, dass neue Läufe wirklich mit `ttl_seconds = 34560000` ankommen — seit 17:53:36 traf kein neuer Lauf ein, der Beweis kommt mit dem nächsten echten Bau-/Prüflauf; (b) **nicht rückwirkend**, erneut bestätigt an Stichproben vom 20. und 27.08. (`ttl_seconds = 1209600`, `trace_upgrade = False`) — **der ausgewertete Bestand 14.08.–28.08. verfällt weiter**, das Referenz-Papier bleibt der einzige Beleg, der ihn überlebt; (c) die **Kostenlage ist nur teilweise geklärt**: laut Doku erzeugt jede Spur zwei Posten (Grundposten 0,05 ¢ *„regardless of data retention tier"* plus Aufschlag 0,45 ¢ *„in addition to the base charge"*, zusammen 0,50 ¢ je Spur), der Plus-Plan enthält *„Up to 10k base traces / mo"*, unser Verbrauch liegt bei rund 2.200 Spuren im Monat (eigene Messung: 662 Spuren in neun Tagen, 20.–28.08.) — **offen bleiben zwei Widersprüche in den Anbieter-Quellen, bewusst nicht aufgelöst:** ob eine Extended-Spur gegen das Freikontingent zählt (zwei vom Text gedeckte Lesarten, strittiger Betrag 0 bis rund 10 $/Monat) und der Base-Preis je Spur, der im Projekt-Einstellungsdialog mit 0,0025 $ und in der Doku mit 0,0005 $ steht (Faktor fünf). **Klärungsweg dokumentiert, noch nicht gegangen:** Settings → Billing → Invoices zeigt den Entwurf der laufenden Monatsrechnung. **Für E4/E5 vorgemerkt:** Experimente werden laut Doku von Haus aus langlebig aufgezeichnet, automatische Bewerter und Automatik-Regeln stufen Spuren standardmäßig hoch (je Regel abschaltbar). Festgehalten im Bauplan-Abschnitt „✅ Aufbewahrung — entschieden am 2026-08-28" und in Memo-Punkt **1b**. **Drei Daten-Defekte als eigener Abschnitt aufgenommen:** **D1** Urteil und Verbrauch in zwei getrennten Spuren-Familien (`cli_adapter.run` 451 Läufe mit allen Prüf-Merkmalen, aber 0 Token und 0 Kind-Läufe; `opencode.session` umgekehrt) → Token/Kosten je Welle oder Prüf-Art **nicht** auswertbar; **D2** fehlende Zuordnung (63 % ohne `set_id`, 43 % ohne `pruef_art`, 47 % ohne Runden-Nummer); **D3** `model`/`rolle`/`cli` sind keine durchsuchbaren Merkmale (je 0 Läufe, nur im `inputs`-Block, `scripts/cli_adapter.py:283-286`), und der anbieter-eigene `ls_model_name` (8.383 Läufe) sitzt an den Kind-Läufen — Kombination mit dem Urteil ergibt `run_count = 0`. **Ausdrücklich kein Fähigkeits-Urteil** über Modelle oder Zugangswege: gezählt ist „kein Ergebnis angekommen", nicht „kann es nicht". **Schnitt-Entscheid Hans 2026-08-28, noch am selben Tag:** **D2 + D3 gehen als `W-LANGSTACK-ZUORDNUNG-1` in die Planung, D1 wird abgetrennt und bekommt eine eigene Welle `W-LANGSTACK-BAUM-1`** — beide **ohne Bau-Go, ohne festgelegte Bauklasse**. Damit ist der Satz *Kein Bau-Punkt, keine neue Welle* aus dem Vormittag überholt; er steht durchgestrichen mit Nachtrag im Abschnitt, statt gelöscht zu werden. **D1 ist damit geparkt — mit Park-Artefakt**, wie die Park-Regel es verlangt (Grund: belegte Gegenentscheidung, Umbau am Sende-Zeitpunkt nötig · Nutzen: Token/Kosten je Welle und Prüf-Art wären auswertbar · Risiko-wenn-nicht: die Frage nach den Kosten eines NO-GO bleibt dauerhaft unbeantwortbar · Trigger: nach `W-LANGSTACK-ZUORDNUNG-1` · Review **2026-10-15** · set-r-3). **Warum D1 eine eigene Welle braucht, ist belegt und kein Versehen:** der Eltern-Faden ist **bewusst nicht gesetzt** — wörtlich *BEWUSST KEIN `OPENCODE_TRACEPARENT`* (`scripts/cli_adapter.py:410-426`), weil die Hüllen-Spur erst am **Ende** des Laufs gesendet wird und die Kind-Spuren als Waisen still verworfen werden (**Messung XV**, `:822-846`: *4 Spuren beim Übersetzer angenommen, 4 gesendet, 0 Fehlschläge — und bei LangSmith keine einzige*, Griff damals *Ankommen schlägt Verkettung*); im Claude-Zweig kappt der Übersetzer den Faden sogar aktiv (`config/otel_collector.yaml:92-114`). Die Lösung ist benannt, aber nie gebaut: die Hüllen-Spur früher senden — ein bloßes Setzen des Fadens reicht nachweislich nicht. **Nebenbefund beim Nachprüfen der Belege:** der Code-Kommentar in `scripts/cli_adapter.py:410-426` verweist auf *Bauplan, Messung XIII*, die dort zitierte 4/4/0-Messung ist aber **Messung XV** (XIII ist die Claude-Messung) — Doku-Fehlverweis im Code, nicht angefasst (kein Bau). Volltext, alle Kreuztabellen, Abfragen und der Abschnitt „Was diese Zahlen NICHT sagen können": [REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung](../referenz/REFERENZ_SYS-LANGSTACK-01_Pruefdaten-Auswertung.md); Verweis-Absatz in `docs/befunde/MEMO_Pruefer-Ausfaelle.md`. — **Nachtrag desselben Tages: E1d-Zeitanker entschieden (Hans): Weg A „leicht".** Die Router-Mitschrift wird bei der **Auswertung** einer Welle zugeordnet (Sitzungs-Kennung + Zeitfenster + Anspruchs-/Branch-Historie), das Zeitfenster beginnt beim **Claim**; **keine** Wellen-Nummer wird live an die laufende Sitzung geheftet. **Bewusst nicht gebaut: der Plan-Start-Anker** — die Router-eigene Denkarbeit vor dem Claim bleibt unzugeordnet (der modell-schwere Teil der Planung, die Gegenchecks, ist über `pruefung_id` ohnehin erfasst). Begründung dreiteilig: **(a)** dieselbe Messung zeigt **63 % der Läufe mit Set „unbekannt" und 73 % ohne bekannte Welle** — Läufe **nach** dem Claim; die Lücke der Hauptphase ist damit um ein Vielfaches größer als die Vorphasen-Lücke, die der Anker schlösse; **(b)** der Anker bräche die per Vertrag **zustandslose** Plan-Station (`docs/rules/WORKFLOW_BUILD.md:202`); **(c)** die Prämisse „den Anker baut ohnehin ein anderes Set" ist widerlegt (Belege in `plan/temp_reports/PLAN_E1d.md` §3). Folge: **E1d bau-reif** (kein Bau-Go erteilt), Etappen- und Bau-Angaben-Zeile nachgezogen, **Park-Karte** „Router-Denkarbeit vor dem Claim" in Ebene A unter E1d (Review 2026-10-15, wer: set-r-3) |
| 38 | 2026-08-21 | **E11b gebaut, dreifach geprüft, veröffentlicht — Rang 1 der Bau-Reihenfolge erledigt.** Neu ist die gemeinsame Zählfunktion `scripts/pruefvorgang_zaehler.py` (571 Z), die am Wellen-Abschluss je Welle die sichtbaren Audit-Prüfvorgänge aus der LangSmith-Mitschrift zählt — zweistufig (erst nach `welle_id` filtern, dann jeden Lauf an seinen Metadaten in fünf Töpfe), urteilsfrei; fehlende Prüfart (Topf D) oder eine fehlende `pruefung_id` am Audit-Lauf (Topf E) ergeben `nicht bestimmbar` mit Grund, nie eine Null. **Von beiden Abschluss-Wegen importiert, nicht kopiert:** `scripts/reno_abschluss.py:52,1800` und `scripts/welle_abschluss_engine.py:87,177`. Prüfstand `tests/test_pruefvorgang_zaehler.py` (748 Z), **50 Tests grün** (selbst gemessen). **Bau in zwei Anläufen:** erster über `opencode-go/gpt-5.6-luna` am Kontingent gescheitert (nichts geschrieben), zweiter über `zai-coding-plan/glm-5.3` gebaut. **Audit-Tor, drei behobene Befunde:** (1) die Nebenzahl `ohne_pruefung_id` zählte nur innerhalb `anlass=pruefung` statt über alle Töpfe — und der Test zementierte die falsche Erwartung; dazu hing die Ausgabe an einem Opt-in-Schalter und der zweite Abschluss-Weg fehlte (fremd geclaimt). (2) Beschriftung klarer gefasst (Hans-Entscheid). (3) Die zugesagte Zeitgrenze hielt nicht, weil die SDK-Standard-Wiederholung nicht abgeschaltet war (`_CLIENT_RETRY_TOTAL = 0` mit Konstruktor-Test), und die Beschriftung war im Topf-E-Fall falsch → neutral `Läufe ohne pruefung_id (alle Arten): N`. **Letzte Runde zweistimmig GO** (`openai/gpt-5.6-terra` + `kimi-for-coding/k3`, `plan/_runtime/AUDIT_E11b_R6.log`); `kimi` nannte drei Doku-Beobachtungen ohne Blocker (Modulkopf, Docstring-Fragment, veraltete Plan-Beispielzahl §9). **Publish** über `scripts/reno_abschluss.py` (`plan/_runtime/e11b_pub2.log`): Transport `Set-R fa6e04345 -> main`, Ergebnis **main-Commit `01f317a79`** (4 Dateien, 1450 Einfügungen, 1 Löschung, selbst gemessen). **Kontingent-Engpass:** der Abschluss war erschwert, Audit-Läufe über die Route `opencode-go` starben reihenweise an `kontingent_erschoepft`; erst ein Override auf zwei Routen unabhängig von `opencode-go` brachte das Audit wieder zum Laufen. Daraus ein am Werkzeug gegengemessener **Routen-Befund an set-r-9** (Board `W-KONTINGENT-ROUTE-BEFUND-R9`, Status `offen`): die Kontingent-Sperre buchführt pro **Anbieter-Familie** (`scripts/gegencheck.py:515-523`), der reale Ausfall hängt aber am **Zugangsweg** — eine Familie kann frei gemeldet sein und auf ihrer einzigen Route trotzdem tot. **Dazu zwei veraltete §9-Beispielzahlen im Plan nachgezogen** (A1 `0`→`3`, A4 `3`→`6`, jeweils belegt am Prüfstand). Tages-Beleglage vollständig in `plan/protokolle/PROT_2026-08-21_set-r-3.md` |
| 37 | 2026-08-20 | **E11b-0 veröffentlicht · zwei Befund-Akten nachgetragen · Bau-Go für E11b · Plan auf Fassung 5.** **Publish:** die Welle lag seit dem 18.08. fertig, aber komplett unveröffentlicht auf dem Set-Zweig, weil `set-r` `scripts/gegencheck.py` in `W-BAUSYS-S2-1` hielt; die Freigabe kam am 20.08. über das Board (`W-BAUSYS-S2-1-FREIGABE-GEGENCHECK`). Danach **drei Transporte** nach `main`: Haupt-Transport **23 Dateien** (`86b74ff3b`), die zwei Befund-Akten unter `W-AUSFALLAKTE-E11B-0` (`760679b14`) und ein Rest unter `W-LANGSTACK-E11B-0-REST` (`0f28a2454`, `RENOVATION.md` als Übersichts-Doc getrennt plus ein liegengebliebener `refs/`-Beleg). **Damit ist der Nachzug der zwei Vertrags-Dateien erledigt** — `docs/rules/WORKFLOW_BUILD.md` und `docs/tech/SCRIPTS.md` stecken im Haupt-Transport. **Doc-Tor-Zwischenfall:** der erste Transport wurde angehalten, weil `BAUPLAN_SYS-KONTRA-01.md:5` ein 15 Tage altes Stand-Datum trug — behoben statt übergangen (Protokoll §2). **Befund-Akten:** fünf Zeilen in `docs/befunde/MEMO_Pruefer-Ausfaelle.md` (vier aus dieser Welle, eine liegengebliebene vom 17.08. aus `W-REGISTRY-KATALOG-1`); **zwei Angaben am Beleg widerlegt** — der Audit-R1-Ausfall (`opencode-go/glm-5.3`) war **Kontingent** (`abbruch_grund "kontingent_erschoepft"`, Bild `H`), und der Audit-R2-Ausfall (`opencode/laguna-s-2.1-free`) meldet `kreist`, belegt aber eine **Anbieter-Absage**, deshalb Bild `?` statt eines erfundenen. Daraus feuerte der P1-Auslöser der Schwester-Akte: **neue Bauart 20** — *„Der Wächter, der aus Text auf Zustand schließt — und für jede Lage denselben Grund hinschreibt"*, drei Belegfälle (`docs/befunde/MEMO_Bau-Fehlerbilder.md:1134`). Kern: `GRUND_KREIST` wird an genau **einer** Stelle vergeben (`scripts/adapter_puls.py:801`), und `_FEHLERWORT` matcht die Wörter `error`, `fehler`, `exception`, `failure`, `failed` **ohne linke Wortgrenze** (`scripts/adapter_puls.py:441`) — eine gewöhnliche Python-Zeile mit `ValueError` gilt damit als fehlerartig. **Zweimal hat das einen fachlich fertigen Bau-Lauf abgeräumt** (set-r-5 16.08., set-r-3 17./18.08.). **E11b:** Hans hat am 2026-08-20 das **Bau-Go** gegeben; gebaut ist noch nichts. Fassung 4 stammte von **vor** E11b-0 und erklärte sich in §11/§14 selbst für nicht baureif — der Plan steht jetzt auf **Fassung 5** (`plan/temp_reports/PLAN_E11b.md`): §14 aufgelöst, Filter auf `pruef_art` umgeschrieben, Abnahme neu gefasst. **Drei Funde der Fassung 5:** (a) auf dem Normalweg hängt **auch `audit`** an der Aufruf-Disziplin, nicht nur `plan` — der Graph-Pfad, der `audit` automatisch setzt, ist ein **Prototyp** und verlangt eine `TEST-`-Wellennummer (`scripts/graph_prototype_w_graph2.py:1-7`, `:2824`); (b) die Prüf-Kommandozeile des Graphen gibt **weder `--welle-id` noch `--set-id`** mit (`:1359-1397`), `kontra.py` ebenfalls nicht — **es gibt damit heute keinen automatischen Pfad, der einen Lauf mit `pruef_art=audit` UND einer Wellen-Nummer erzeugt**; (c) `--pruef-art` ist am Adapter **optional** (`scripts/cli_adapter.py:1831`), Pflicht nur an `gegencheck.py` (`scripts/gegencheck.py:3002`) — daher überhaupt der Rückfallwert `unbekannt`. **Der Plan-Gegencheck Runde 1 auf Fassung 5 läuft** (`plan/_runtime/GC_E11b_F5_R1.log`), ein Ergebnis liegt noch nicht vor. Tages-Beleglage vollständig in `plan/protokolle/PROT_2026-08-20_set-r-3.md` |
| 36 | 2026-08-18 | **E11b-0 gebaut, geprüft, in Betrieb.** Neues Merkmal `pruef_art` mit vier Werten (`plan`, `audit`, `kontra`, `smoke`) neben `anlass`; **Pflicht-Parameter** an `gegencheck.py`; drei Skript-Aufrufer setzen ihren Wert fest; neun Aufruf-Stellen in Regel- und Vertragstexten nachgezogen. **Kern-Vertrag:** fehlender Wert = Aufruf-Fehler **Exit 1**, nicht NO-GO Exit 2 — sonst würde ein Tippfehler zu einem abgelehnten Prüfergebnis. **Kontra:** ein GO, ein NO-GO mit zwei zutreffenden Angriffen: Spec-Widerspruch (`kontra` fehlte in der eigenen Werteliste, die Abnahme wäre unerreichbar) und zu großes Versprechen zu Plan-Prüfungen. **Plan-Gegencheck:** zwei Runden, je ein GO und ein NO-GO, **vier zutreffende Befunde** — darunter ein **falsch behaupteter Exit-Code** und der Hinweis, dass die eigene Messquelle die Prüfart-Zuordnung nicht selbst belegt, sondern eine Router-Angabe war. Zwei Runden verbraucht → Entscheidungspunkt an Hans, Bau-Go 18.08. **Audit-Tor: drei Runden** (NO-GO → GO → 2 × GO). Wertvollster Fund: eine **Test-Lücke** — die Tests ersetzten genau den Teil, den sie prüfen sollten; man hätte die Weitergabe des Werts löschen können, ohne dass ein Test fiel. **Mutations-Probe des Routers:** Weitergabe entfernt → 1 rot / 7 grün, zurückgespielt → 8 grün. **Begründet gehalten:** Rückfall auf `unbekannt` im Adapter folgt dem Muster von `set_id`/`welle_id`/`anlass` und ist nötig, weil derselbe Adapter auch Bau-Läufe bedient, die keine Prüfart haben. **Test-Vergleich gegen den Vorher-Stand:** vorher **44** rot, nachher **43** — kein Test durch diesen Bau rot geworden, einer wurde grün. **Vier Prüfer-/Bau-Ausfälle**; der Bau-Lauf selbst wurde vom Wiederholungs-Riegel abgeräumt, **obwohl er fachlich fertig war**. **Offen:** `docs/rules/WORKFLOW_BUILD.md` (drei Stellen) und `docs/tech/SCRIPTS.md` — fremd gesperrt, **kein Publish ohne sie** |
| 35 | 2026-08-17 | **E11b geplant, geprueft — und als nicht baureif erkannt. Neue Vorwelle E11b-0 (Hans-Entscheid).** Der Plan durchlief die volle Kette: vier Messungen · Fremdloesungs-Nachweis (LangSmith-Dashboards koennen zaehlen und nach Merkmal gruppieren, Grenzen ein Attribut / Top 20; **Graphite** fuehrt die Kennzahl woertlich als *„Average number of review cycles until merge"*, haengt aber an Pull-Requests) · Kontra (zwei Pruefer, beide `falsch gedacht`) · zwei Plan-Gegencheck-Runden (je **ein GO, ein NO-GO**; `glm-5.2` rechnete zweimal alle Zahlen gegen die Rohdaten nach). **Sechs zutreffende Angriffe, davon zwei die den Zuschnitt kippten:** (a) der Bauplan verspricht einen Wert *„ganz ohne Modell-Urteil"*, der Plan liess das Gruen aber am Pruefer-Urteil haengen → Kennzahl in **Kernwert** (urteilsfrei) und **Zusatzwert** (urteilsgestuetzt) geteilt; (b) **der Filter zaehlt Falsches** — an dieser Initiative gemessen meldete er **2 Bau-Pruefvorgaenge bei null Audits** (`plan/temp_reports/MESS_E11B_SELBSTBELEG.md`). **Zwei Runden verbraucht → blockierter Entscheidungspunkt an Hans**, Entscheid: Trennmerkmal zuerst (Weg 2). **Eigener Mangel, vom Kontra gefunden:** die Messwerte lagen nur im Chat, in der Akte stand ein ueberholter Bericht mit *„NICHT MESSBAR"* — Rohdaten nachgereicht. **Nebenbefund:** ein `UNPARSBAR`-Pruefer vom 17.08. fehlt in der Ausfall-Akte; die Automatik aus E11a-1 hat ihn erfasst, die Handpflege nicht |
| 34 | 2026-08-17 | **Zwei Etappen-Tabellen zu EINER zusammengefuehrt — Hans-Anweisung.** Schicht 1 und Schicht 2 trugen dieselben Etappen doppelt: einmal in Laien-Sprache, einmal mit Klasse/Vorbedingung/Dateien. **Belegfall am selben Tag:** beim Anhaengen von E12 wurde die Zeile zweimal gebraucht und beinahe eine vergessen — genau das Fehlerbild, das Hans benannt hat. Die Bau-Angaben stehen jetzt in derselben Zeile ganz rechts; Schicht 2 verweist nach oben und traegt nur noch, was nicht je Etappe ist. **22 Etappen gezaehlt, keine verloren** (inkl. der gestrichenen E11c). Doc-Check D gruen. **Ausserdem E12 neu**: letzte Welle der Initiative, an echten Laeufen pruefen ob wirklich alles im Betrieb angeschlossen ist — **bewusst nur grob**, Zuschnitt erst am Initiative-Ende. Das dazu ausgearbeitete Werkzeug (Kontra + zwei Gegencheck-Runden, sechs Angriffspunkte, vier gestrichene Bauteile) ging als **Idee an set-r-1** — es ist allgemeine Bau-System-Mechanik und gehoert nicht in diese Initiative |
| 33 | 2026-08-17 | **E11a-1 gebaut, geprüft, in Betrieb — Rang 1 erledigt.** Jeder Prüflauf trägt sein Urteil (fünf Werte inkl. `SECRET` mit leerem Kommentar) als Feedback am Anbieter-Lauf; gefunden über Schlüssel UND Wert der `pruefung_id` (**selbst gemessen:** erfundener Wert → 0 Treffer, nur-Schlüssel → Limit erreicht). Kontra: eine Streichung. Plan-Gegencheck: vier Blocker in R1, GO in R2. Audit-Tor: drei Runden — R2 fand, dass ein gültiges NO-GO als Lauf-Fehler etikettiert wurde, und behauptete zugleich einen Filter, den es nicht gebe — **widerlegt durch eigene Messung**. 132 Tests grün. **Keine Scope-Änderung im Bau**; die Doku-Korrektur an `pruef_versuch` lief getrennt |
| 32 | 2026-08-16 | **E11-0 gebaut, geprüft, in Betrieb — Rang 1 der Bau-Reihenfolge erledigt.** Vier Kennungen je Prüflauf; Spec durch zwei Gegencheck-Runden (drei Befunde), Audit-Tor mit einer Nachbesserung (Parameter-Zählung → `Signature.bind`), 210 Tests grün. **Scope-Änderung `rein`:** vierter Wert `pruef_versuch`. **Nebenbefund an set-r-4:** der Wiederholungs-Riegel tötet Prüfer am Inhalt ihres eigenen Prüflings — n=4, neues Bild **J** in der Ausfall-Akte |
| 31 | 2026-08-16 | **Bauplan chronologisch geordnet — Hans-Anweisung.** Hans-Uebersicht und Bau-Karte sind nicht mehr nach Etappen-Nummer sortiert, sondern nach **Bau-Reihenfolge**: `✅ laeuft schon` · `🔨 so wird gebaut (Rang 1–4)` · `🔴 wartet auf Hans` · `📋 danach` · `❌ gestrichen`. **Anlass war eine berechtigte Ruege:** die Initiative fing an zu spreizen, weil vier Etappen gleichrangig nebeneinander vorgelegt wurden. **Die Reihenfolge folgt einem Engpass, nicht einer Vorliebe:** E11-0 (Pruefflauf-Kennung) schaltet E11a-1, E11b und spaeter E5-2 frei — ohne sie ist kein Lauf beim Anbieter einem Pruefvorgang zuzuordnen. Danach E11a-1 (zahlt sofort ein: die Ausfall-Akte wird heute von Hand gefuehrt), E11b (einziger Qualitaetswert ohne Modell-Urteil), E5-1. Die Etappen-Nummern bleiben Namen, keine Rangfolge. |
| 30 | 2026-08-16 | **E3a-2 gebaut und scharf gefahren — E3 damit komplett.** Modell-Richter für die Einzelnote, vierstufig, Rubrik von Hans wörtlich freigegeben; läuft als **zweite Spalte neben** den Testtafeln, nicht an ihrer Stelle. **Erster scharfer Lauf: 5 × Stufe 3, 1 × nicht auswertbar — keine Abstufung.** Damit ist der **vor dem Bau genannte Vorbehalt bestätigt**: auch der Richter trennt bei sechs sauber gelösten Aufgaben nicht; der Paarvergleich bleibt das Mittel für eine Rangfolge. Der Richter misst aber eine **andere** Eigenschaft (allgemein vs. getrickst) und schlägt dort an, wo die Tafeln grün melden — sein Wert zeigt sich am schlechten Kandidaten. **Vier Prüfrunden:** (1) Stufen-Erkennung zu eng, `2) sauber` galt als unlesbar → führender Ziffernblock, `10` bleibt korrekt unlesbar; (2) drei geforderte Grenzfälle ohne Test; (3) **NO-GO auf einen Spec-Fehler von mir** — der Diff-Bezugspunkt fehlte, der Prüfer verglich gegen `main`; (4) **2 × GO**, 63 Tests grün. **Der nicht auswertbare Fall ist ein Beleg:** keine Note erfunden, laut gemeldet, in der Bilanz geführt. **Drei Werkzeug-Ausfälle**, darunter der **dritte `glm-5.2`-Hänger desselben Tages** — n=3, Betriebs-Signal. |
| 29 | 2026-08-15 | **Hans-Übersicht nachgezogen — Hans-Rüge, sie traf.** Fassungen 27/28 hatten E11, E1c und den E5-0-Befund nur in Schicht 2 und Ebene B eingetragen; **Schicht 1 und Ebene A blieben auf dem Stand von gestern** — genau die zwei Ebenen, die Hans liest. Nachgezogen: E1c- und E11-Zeilen in der Übersicht, E5 mit dem Messergebnis, dazu die Ebene-A-Abschnitte zu **E11** und **E1c** neu und **E5** um Messung XVI ergänzt. **Der Satz „sonst liegen bei Dir nur noch Bau-Gos" war falsch geworden** und ist durch eine Entscheidungs-Tabelle ersetzt: fünf offene Punkte, vier davon inhaltlich. **Bauart:** *eine Tatsache in einer Schicht nachgezogen, in einer anderen stehen gelassen* — dasselbe Muster wie die sechs Funde der Plan-Gegenchecks vom 12.08. |
| 28 | 2026-08-15 | **E5-0 gefahren (Messung XVI) — der laufende Betrieb ist automatisch bewertbar, an einem echten Lauf belegt.** Messsonde als **Code**-Bewerter im echten Konto angelegt (keine Modell-Kosten), Filter auf `ks_anlass`, echter Bau-Lauf gefahren → **nach ~80 s trug er die Note**, von niemandem angefordert. Alle vier Fragen beantwortet: die Bindungsregel entsteht über `POST /runs/rules` (**keine Oberflächen-Klickerei**), der Filter greift auf unsere Merkmale, `spend_limit` existiert (nicht scharf gemessen), und die **lange Aufbewahrung schaltet sich selbst ein** (`extend_evaluator_trace_retention: true` ungefragt). **Zwei ungefragte Befunde:** die Regel traf **zwei** Läufe statt einem — ohne `eq(is_root, true)` kostet ein Modell-Richter doppelt; und **der SDK-Typ war unvollständig**, die echte Schnittstelle kann Filter und Stichprobenrate sehr wohl. **Damit ist der Park von E5-1/E5-2 nach zwei Stunden widerlegt** — Lehre: ein unvollständiger SDK-Typ ist kein Beweis für eine fehlende Fähigkeit. Sonde abgeschaltet, nicht gelöscht. |
| 27 | 2026-08-15 | **E11 angenommen, E5 neu geschnitten.** E11 (Rückblick-Beleg) aus Hans' Frage „sind das alles isolierte Tests?": Kontra + zwei Gegencheck-Runden, **sieben Angriffe, alle zutreffend** — E11c gestrichen, E11a in automatisch + Nachtrag geteilt, Vorwelle **E11-0** (Prüflauf-Kennung) neu. Alle sieben vom selben Typ: **der Plan nahm eine Fähigkeit an, die es nicht gibt** (kein Runden-Zähler · Plan-Gegenchecks laufen vor dem Claim und tragen keine Welle-ID · keine garantierte Vollständigkeit · parallele Prüfer nicht unterscheidbar · Lücke nicht sichtbar). **E5:** die Planung ergab, dass **nur die Messung planbar war** — E5-1/E5-2 geparkt, weil Filter und Stichprobenrate im SDK-Typ fehlten. Beide Gegencheck-Runden trafen dabei nicht die Technik, sondern die **Form der Scope-Herausnahme** (erst fehlte die Markierung, dann das Park-Artefakt). |
| 26 | 2026-08-15 | **E3a-3 gebaut und in Betrieb — die Qualitätsspalte hat zum ersten Mal eine Rangfolge.** Unterbefehl `vergleich` über `evaluate_comparative` mit vertauschter Reihenfolge, Rubrik wörtlich als Konstante. Scharf gefahren: zweites Experiment (`gpt-5.4`, 6/6) angelegt, Vergleich gegen `gpt-5.5` (ebenfalls 6/6) → **3 : 2 : 1**, null nicht auswertbare Fälle. **Drei Prüfrunden, zwei echte Funde, beide an der Bilanz:** (1) sie zählte die **Anzeigestelle** statt des Experiments — bei absichtlich vertauschter Reihenfolge war die Zahl damit gemischt; die Punkte an den Anbieter waren korrekt, nur die Zahl für Hans nicht. Fix über `run.session_id`. (2) Ein nicht zuordenbarer Lauf fiel aus der Zählung und konnte doppelt als „nicht auswertbar" gebucht werden. Beide Funde von den Prüfern, nicht aus dem Bau. Runde 3: **2 × GO**, 39 Tests grün. **Werkzeug-Ausfall:** `glm-5.2` hing zweimal am selben Tag (Bau 357 s still · Experiment-Lauf 0 von 6 in über 10 min) — Eintrag in die Ausfall-Akte steht aus, Datei von set-r-4 belegt. **Zwei Board-Vorschläge angenommen:** Dateilisten-Nachtrag (set-r-2) und **E1c Antigravity in die Mitschrift** (set-r-5, Hans-Abtretung 15.08.). |
| 17 | 2026-08-14 | **E1a-2 gebaut — der Übersetzer läuft.** Fremdes Programm geholt (offizielles OTel-Release v0.158.0, Hans-Erlaubnis) und als Dauerdienst verdrahtet; **Audit-Tor 2 × GO**, 60 Tests grün, an einem scharfen Lauf belegt. **Zwei Zuschnitt-Korrekturen am Code gemessen:** der geplante „Abbau der stderr-Auswertung im Claude-Zweig" ist ein **Nullposten** (sie lief nie dort, `cli_adapter.py:1440`), dafür war die Claude-eigene Mitschrift **nirgends eingeschaltet** (Grep: null Treffer) — das gehörte zur Etappe und stand in keiner Datei-Liste. **Messung XIII:** die Übersetzung greift nachweislich, trotzdem kam nichts an — Claude Code übernimmt den mitgegebenen Faden **nicht** und trägt eine tote Eltern-Kennung, die LangSmith still verwirft (2xx). Griff im Collector, Gegenprobe gefahren, seitdem kommen beide Spuren an. **Grenze offen benannt:** Claudes Aufzeichnung steht als eigener Baum **neben** unserer, nicht darunter — ob der gemeinsame Baum eine eigene Etappe wird, entscheidet Hans. **Nebengewinn:** über den lokalen Übersetzer bekommt das Kind **nie** den LangSmith-Schlüssel; der Direktweg hätte ihn im Wert eines Header-Feldes gebraucht, und die Geheimnis-Sperre prüft nur **Namen**. |
| 16 | 2026-08-14 | **E3a-1 gebaut** (`langstack_bau.py` + Tests, 24 grün, alle sechs Musterlösungen 15/15). Sechs Bau-/Prüfrunden, **neun Fälschungswege** geschlossen, dazu ein echter Bewertungsfehler behoben (Ausnahmen per Name statt per Klassenidentität). **Der Umbau war der Wendepunkt:** der Kandidaten-Prozess bekommt die erwarteten Ergebnisse gar nicht mehr — vorher schützten alle Riegel nur die Ergebnis-Datei, nicht den Zählvorgang. **Grenze offen benannt (Hans-Entscheid):** ehrliche Lösungen werden korrekt gemessen und die versehentliche Selbstbenotung ist strukturell weg; gegen einen Kandidaten, der aktiv sucht, hilft nur echte Abschottung — eigene Etappe. |
| 15 | 2026-08-14 | **E7 ausgesetzt, Regel-Prüfstand bleibt drin.** Hans: *„kein eigenes Ticket, das gehört ja hier mit rein."* E7 geparkt mit allen sechs Park-Feldern (Trigger: Rolle der Personas in KS 2.0 bestimmt · Review 2026-09-14 · Artefakt = diese Welle). Die Prüfung der Schutzregel selbst ist damit **Teil von E7** — dazu **fünf ausformulierte Fragen** in Ebene B: woran der Schutz hängen soll (Werkzeug vs. Dateisystem) · was überhaupt geschützt gehört (die 17 `.opencode/agent/`-Rollen sind heute draußen) · ob die 50-%-Schwelle das richtige Maß ist (der Anlassfall lag bei 96 %) · wofür der Schutz nach dem Einfrieren gilt · wer die Ausnahme erteilt, wenn niemand zusieht. **Damit liegen bei Hans nur noch Bau-Gos.** |
| 14 | 2026-08-14 | **Zwei Hans-Entscheide.** **(1) E3a-Neuschnitt angenommen** — E3a ist damit baureif geschnitten. **(2) E1a-2: Dauerdienst.** Hans wies die Preis-Darstellung zurück (*„laufen ja tausend Sachen im Hintergrund mit … kümmert man sich erst darum, wenn es Probleme macht"*) — damit ist auch entschieden, **keine** Ausfall-Erkennung vorzubauen. Gemessene Umschalt-Mechanik nachgetragen (`cli_adapter.py:357-360`: der Adapter setzt die Ziel-Adresse nur, wenn sie nicht gesetzt ist). **(3) E7 wird größer als die Etappe:** Hans stellt den Persona-Schutz selbst auf den Prüfstand und erinnert an KS 2.0, in dem die Rolle der Personas offen ist. Vorschlag: E7 **aussetzen** mit Trigger „Rolle in KS 2.0 bestimmt"; der Regel-Prüfstand gehört in ein **eigenes Ticket**, nicht in diese Initiative. Faktenlage zur Regel in Ebene B erhoben (Anlass = echter Datenverlust `Regie_Agent_v19`; Ausnahme mit fünf Auflagen existiert; Schutz hängt an Werkzeug-Aufrufen und liefe beim Hub-Rückweg ins Leere; `.opencode/agent/` ist gar nicht abgedeckt). |
| 13 | 2026-08-14 | **E3a neu geschnitten — der Richter zieht vom Übungsstück auf den Prüfstand um.** Hans-Einwand: *„das mit den Bauklassen ist doch nur so ein Testding"* — am Quelltext bestätigt (`langstack_probe.py:155-176`: acht Wellen, gewählt weil ihre Lösung aktenkundig ist, gebaut für E0). Damit war die Doppelung **keine Eigenschaft des Richters, sondern des Ortes**. Zweite Korrektur derselben Prüfung: **`_judge.py` ist gar kein Modell-Richter**, sondern ein Testtafel-Ausführer (`SCORE <bestanden> <gesamt>`) — sein Gegenstück beim Anbieter ist ein **Code**-Bewerter; der LLM-Richter ist damit **neue Fähigkeit statt Ablösung**. Neuschnitt: **E3a-1** Datensatz `ks-bau-aufgaben` aus den sechs Prüfstand-Aufgaben + Testtafeln als Code-Bewerter · **E3a-2** LLM-Richter (allgemeine Lösung vs. auf Testfälle getrickst) · **E3a-3** Paarvergleich. **Nebenwirkung:** die Fälschbarkeit des Prüfstands fällt weg — sie sitzt in `build_bench.py:314` (erster `SCORE`-Treffer aus geteiltem stdout), nicht in den Tafeln. **Plan-Gegencheck Runde 1: zwei verwertbare Urteile, `gpt-5.4` GO und `kimi-for-coding-highspeed` GO**, alle fünf Angriffspunkte am Code nachgemessen. |
| 12 | 2026-08-14 | **Messung XII — E3a-Stand geradegezogen, dazu ein Zuschnitt-Befund.** Der Richter steht seit dem 12.08. beim Anbieter (Modell-Konfiguration, Richter-Regel, Ausrichtungs-Datensatz — alle innerhalb einer Viertelstunde angelegt), sein Prompt trägt aber bis heute die **unausgefüllte Vorlage**: genau ein Commit, nie geändert. Der Plan führte das an **drei Stellen widersprüchlich** (Historie „Richter steht", Bau-Karte „Bewerter anlegen — offen", Ebene B „Weg A/B offen") — beim Nachziehen der Modell-Konfiguration am 12.08. hatte ich nur eine der drei Stellen mitgenommen. **Weg A ist damit durch Tatsachen entschieden, Weg B gestrichen.** Neuer Befund am Code: auf `ks-bauklassen-einstufung` **doppelt** ein LLM-Richter den Code-Bewerter `klasse_trifft` (`:307-310`) — die Ausgabe ist eine reine Klassenzahl (`:360-374`), es gibt keine Begründung zu beurteilen. Drei Zuschnitte (Begründung mitfordern · Paarvergleich · anderer Datensatz) als Hans-Entscheid vorgelegt; über allen der offene Mangel der unterbestimmten Aufgabe. |
| 13 | 2026-08-12 | **E1a geteilt und E1a-1 gebaut.** Vor dem Bau gemessen: das OpenTelemetry-Paket ist installiert, **der Collector aber nicht** — weder im PATH noch im Projekt. Der Fremdlösungs-Nachweis sagt zu Recht „Konfigurationsdatei, kein Programm“, aber die Konfiguration braucht ein **laufendes fremdes Programm als Dauerdienst**; das stand in keiner Datei-Liste. **Hans-Entscheid: Teilung.** E1a-1 (ohne Dienst) gebaut — und dabei am **installierten Paket** nachgelesen statt zu vermuten: `langsmith` 0.10.10 bringt den OTel-Weg fertig mit (`LANGSMITH_TRACING_MODE`, `client.py:126,162-215`), und sein Exporter benennt Metadaten selbst nach `langsmith.metadata.<name>` um (`_otel_exporter.py:101,588-595`). Statt eines Umbaus der Hülle also **drei Anschlüsse**. **Der erste scharfe Lauf deckte einen Fehler im Anbieter-Paket auf:** sein Helfer sendet an `<api_url>/otel` — gemessen **404**, während `<api_url>/otel/v1/traces` **400** liefert (Pfad existiert). Ohne Korrektur wäre die Mitschrift **still leer** geblieben. Griff: eine Zeile Konfiguration über die Variable, die der Anbieter-Code selbst zuerst liest. Prüf-Tor: drei Anläufe, sechs Prüfer-Plätze, **ein** verwertbares Urteil — `glm-5-turbo` **GO**, alle sechs Prüfpunkte an der Quelle nachgemessen, kein Blocker. Vermerk: **geprüft von 1 von 2**. |
| 12 | 2026-08-12 | **Plan-Gegencheck Runde 3 (Bestätigung) — wieder zwei Reste derselben Art, beide zutreffend.** `gpt-5.5` NO-GO: **(1)** E9 stand in Ebene B weiter als aktive Etappe (*„Klasse 1, reine Verweis-/Konfigurationsarbeit“*), obwohl Schicht 2 und Ebene A sie als gestrichen führen. **(2)** Die Bau-Karte nannte bei E3a weiterhin `model_scores.py` *„(Ablösung)“* — **derselbe Fund wie Runde 2, nur an einer Stelle, die ich beim Korrigieren nicht mitgezogen habe.** Beide korrigiert. Zweiter Prüfer-Platz ausgefallen (drei Modelle: zweimal Kontingent, einmal `still`). **Damit sind die zwei erlaubten Überarbeitungs-Runden verbraucht** (`WFB-PLAN-01` Regel 9): Fassung 12 geht als **blockierter Entscheidungspunkt** an Hans, nicht automatisch durch. **Muster über alle drei Runden:** sechs Funde, **alle sechs** vom selben Typ — eine Tatsache in einer Schicht korrigiert, in einer anderen stehen gelassen. Nicht der Inhalt ist strittig, sondern die Vielfach-Führung derselben Aussage über Schicht 1 / Ebene A / Ebene B / Bau-Karte / Kontra / Historie. |
| 11 | 2026-08-12 | **Plan-Gegencheck Runde 2 — ein GO, ein NO-GO, beide Befunde treffen.** `glm-5.2` GO nach vollständiger Nachmessung aller Zahlen (bis auf eine 1,2-%-Unschärfe an `MEMORY.md`). `gpt-5.6-sol` NO-GO mit zwei Funden, beide am Code bestätigt: **(1)** Ebene B E1 sagte weiter *„für den `opencode`-Zweig bleibt sie unverändert bestehen“* — Stand **vor** der E1a/E1b-Teilung, im Widerspruch zur Bau-Karte `:58`; Zielbild jetzt nach Zweigen getrennt. **(2)** `model_scores.py` stand als durch E3a abgelöst in der Liste, hat aber **vier lebende Aufrufer** — `eskalation.py:60` und `pruefer_rotation.py:373` lesen daraus die **laufende Modellwahl**, `bench_ingest.py:49` und `bench_render.py:52` den Rohdaten-Vertrag. Ein Anbieter-Richter urteilt über Läufe, er liefert keine Wertungskarte an ein lokales Skript — der Abbau hätte die Eskalation blind gemacht. Datei von der Abbau-Liste genommen, Entscheidung in die E10-Planung verschoben. **E10 bekommt zusätzlich einen Aufrufer-Nachweis je Datei.** |
| 10 | 2026-08-12 | **Plan-Gegencheck Runde 1 (`WFB-PLAN-01`), ein Urteil, zwei gebundene NO-GOs — beide bestehen zu Recht.** `gpt-5.6-luna`: (1) Ebene B E5 nannte weiterhin **3.410 Zeilen**, obwohl die Kontra-Sektion desselben Dokuments bereits **2.030** korrigiert hatte — nachgemessen 897+430+416+287 = 2.030; (2) Ebene B E8 behauptete weiterhin, `regeln/` werde beim Start **vollständig** geladen — `opencode.json` → `instructions` lädt fünf Dateien, davon aus `regeln/` allein den Index `MEMORY.md`. Beide Stellen waren Reste, die bei der Kontra-Korrektur nur in Ebene A und in der Kontra-Sektion nachgezogen wurden. Korrigiert; E8 in Ebene B zugleich auf den neuen Schnitt (Klasse 4) gebracht. **Zweiter Prüfer-Platz ausgefallen** (drei Modelle in Folge: Kontingent, Kontingent, Ratenbremse) — kein inhaltlicher Einwand. |
| 9 | 2026-08-12 | **E8 bleibt und wird größer** (Hans-Entscheid): *„Wie das heute ist, ist mir zu rudimentär. Das ist eine der Mammutaufgaben, dass wir Regeln, Lehren, etc. in ein komplexeres Memory/RAG System überführen.“* Aus dem Sucher über `regeln/` wird ein Gedächtnis-Umbau, Klasse 4, mit eigenem Wellen-Schnitt und eigenem Fremdlösungs-Nachweis. Kandidat gefunden: **LangMem**. |
| 8 | 2026-08-12 | **Hans-Entscheid: `SYS-BENCH-01` samt `SYS-BENCH-LIVE-01` ist tot, Owner set-c → set-r-3.** Damit ist die Ledger-Ablösung keine Übergabe mehr, sondern unsere Sache: Fähigkeiten über E3a/E4/E6, Abbau über E10. Die zwei Kontra-Korrekturen an E5 (Zahl 2.030 statt 3.410, Ablösung verteilt statt durch den Online-Bewerter) bleiben bestehen. |
| 7 | 2026-08-12 | **Kontra-Prüfung gelaufen und beantwortet.** Zwei Etappen weg (E5s Abbau-Versprechen — falsche Zuordnung UND falsche Zahl, 2.030 statt 3.410; E9 als Welle — der Plan sagte selbst „kein eigener Bau“), eine an Hans (E8 — die Voll-Lade-Begründung ist am Bestand widerlegt), zwei geschärft (E7, E1b), acht bestätigt. |
| 6 | 2026-08-12 | **E1 in E1a/E1b geteilt** (Messungen IX–XI). Der eingebaute `opencode`-Schalter liefert nichts — dafür liegen Modell, Token, Werkzeug-Griffe, Frage und Antwort **bereits vollständig** in der lokalen Sitzungs-Datenbank, für alle sechs Sets, rückwirkend. Die eigene Hülle fällt dort nicht weg, schrumpft aber auf die Zuordnung Lauf→Welle/Anlass — die zwei Angaben, die der Datenbank fehlen. |
| 5 | 2026-08-12 | **Fremdlösungs-Nachweis für den Übersetzer** nach `WFB-FVE-01`: sieben Kandidaten geprüft, drei taugen, einer ist passgenau (`genainormalizerprocessor`). Gebaut wird eine Konfigurationsdatei, kein Programm. E1 damit baureif. |
| 4 | 2026-08-12 | **Messung VIII**: eigener Messfehler korrigiert (der Lauschposten las den Rumpf nicht stückweise) — Claude Code sendet **alles**: 26 Merkmale am Modell-Aufruf inkl. Token, Dauer, Abbruchgrund, und den Prompt im Klartext an der Vorgangs-Spur. LangSmith übernimmt davon zwei und verwirft 24. Der Übersetzer ist damit nachweislich hinreichend; E1 ist baureif, sobald der Fremdlösungs-Nachweis steht. |
| 3 | 2026-08-12 | **Messung VII**: Ursache gefunden — LangSmith nimmt aus einer OpenTelemetry-Spur nur benannte Merkmals-Familien an (`langsmith.*`, `gen_ai.*`, `llm.*`, …) und verwirft den Rest. Gegenprobe grün: mit den richtigen Namen kommen unsere Felder, Etiketten, Ein-/Ausgabe und Token-Zahlen alle an. E1 lebt, mit geändertem Schnitt: Umbenennung plus fertiger Übersetzer. |
| 2 | 2026-08-12 | **Messung VI**: die Spuren tragen keinen Inhalt — weder unsere noch die zugekauften. E1 und E2 halten, E3 rückt vor. Die E1-Folgerung aus Messung II („unsere Felder bleiben als Merkmale an der Eltern-Spur“) ist damit widerlegt. Dazu: Modell-Konfiguration und Richter stehen beim Anbieter. |
| 1 | 2026-08-11 | Erstschnitt. Zehn Etappen aus dem Konzept in elf Wellen und vier Phasen geschnitten, E0 als Bau-Record nachgetragen. Die drei E1-Messblöcke aus dem Konzept hierher nach Ebene B verlagert (Doc-Architektur: Belege gehören in den Bauplan, sobald es einen gibt). **Prüf-Kette auf den Plan steht noch aus.** |

---

## Berührte Dateien (Kollisions-Sicht für andere Sets)

Die Liste nennt, was diese Initiative **über alle Etappen hinweg** anfasst — nicht, was eine einzelne Welle claimt. Für E7 (Personas/Skills in den Hub) und E8 (Sucher) steht der Datei-Schnitt erst mit der jeweiligen Wellen-Planung fest und fehlt hier bewusst, statt geraten zu werden.

<!-- reno:dateien -->
scripts/cli_adapter.py
scripts/langstack_probe.py
tests/test_langstack_probe.py
tests/test_cli_adapter_trace.py
tests/test_s1b_unterschritte.py
scripts/bench_ingest.py
scripts/bench_render.py
scripts/bench_g4_erhebung.py
scripts/bench_live_review_record.py
scripts/bench_live_finding_import.py
<!-- /reno:dateien -->
