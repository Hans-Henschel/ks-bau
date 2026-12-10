> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)
> 🧭 **Konzept (warum/was):** [KONZEPT_SYS-PLANORDNUNG-01](../konzepte/KONZEPT_SYS-PLANORDNUNG-01.md) · **Herkunfts-Ticket (behält seinen Ursprungsauftrag):** [KONZEPT_SYS-DOCWACHT-01](../konzepte/KONZEPT_SYS-DOCWACHT-01.md) · **Mutter-Ticket:** [KONZEPT_SYS-HAERTE-01](../konzepte/KONZEPT_SYS-HAERTE-01.md) · **Detail-Etappen:** [STAND-OWNER (Sicherheits-Fix Hand-Verb, ✅ audit-bestanden)](BAUPLAN_SYS-PLANORDNUNG-01_STAND-OWNER.md) · [W7B (Auto-Nachrechnen, ✅)](BAUPLAN_SYS-PLANORDNUNG-01_W7B.md) · **Verträge, die dieser Plan ändert:** [REFERENZ_Ticketzeilen-Vertrag](../referenz/REFERENZ_Ticketzeilen-Vertrag.md) · [REFERENZ_Doc-Vorlagen](../referenz/REFERENZ_Doc-Vorlagen.md) · **Vorgänger (verwarf, was hier wiederkommt):** [BAUPLAN_SYS-RENOPLAN-ORDNUNG-01](BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md) §6 · **Sperre bei fremden Zeilen:** [KONZEPT_SYS-ZEIGERPFLEGE-01](../konzepte/KONZEPT_SYS-ZEIGERPFLEGE-01.md) §3

# BAUPLAN SYS-PLANORDNUNG-01 — die Übersichts-Tabelle wieder lesbar machen

> **Bearbeiter:** set-r-6 · **Status:** Bauplan **Fassung 2 — BAU-GO Hans 2026-08-28** auf alle sieben Empfehlungen aus §12; **in der Welle `W-PLANORDNUNG-1` gebaut wird nur W1a + W1b**, die übrigen Etappen kommen in eigenen Wellen · **Stand:** 2026-08-29 · **D-Stufe:** `D1` (Hans-Entscheid 2026-08-28, §12 Frage 4) · **Zone:** Z-PLAN · **Welle:** `W-PLANORDNUNG-UMZUG` (Papier-Umzug, reine Plan-Arbeit) · **entstanden in:** `W-DOCWACHT-PLAN` (2026-08-28, unter dem alten Namen) · **Grundlage:** Hans-Vorgaben 2026-08-28 + sechs eigene Messungen am Bestand, alle unten mit Fundstelle · **Stand: 2026-09-04** — W1a/W1b/W2/W3/W6 **und W7** (`W-PLANORDNUNG-W7`, audit-grün 2×GO) gebaut; **offen:** W4 (gesperrt, Abtretung an set-r-7) · W7B (geparkt, Trigger = reno_abschluss.py frei) · W7-Altbestand (1d verboten) · zuletzt berührt 2026-09-19 (W-A-6 Owner-Tilgung)

### Herkunft — dieser Plan hieß bis zum 2026-08-28 `SYS-DOCWACHT-01`

**Was passiert ist.** Dieser Bauplan wurde am 2026-08-28 in der Welle `W-DOCWACHT-PLAN` unter dem Ticket `SYS-DOCWACHT-01` geschrieben und trug damals den Titel *„Teil 2: die Übersichts-Tabelle wieder lesbar machen"*. Am selben Tag hat Hans gefragt, ob `SYS-DOCWACHT-01` nicht ursprünglich etwas anderes war — und eine Erhebung hat ihm recht gegeben.

**Warum umgezogen — belegt, nicht behauptet.** Hans' Auftrag vom **2026-08-18** lautet wörtlich: *„Es braucht einen Wächter für die Baupläne und Konzepte, da besonders die Reno Sets sich fast nie an die Regeln halten und ich ständig korrigieren muss."* (`KONZEPT_SYS-DOCWACHT-01.md:20`). **Null von sieben Bau-Etappen dieses Plans bauen diesen Auftrag** — der Plan sagt es unten selbst (§8: *„Kein Teil 1 des Konzepts … bleibt offen"*). Der Gegenstand war unbemerkt gewachsen: die Aufnahme der Ticketzeilen-Seite am 2026-08-28 (Commit `3c34bbfbd`) trug **keine** „⚠ SCOPE-ÄNDERUNG"-Markierung, obwohl `docs/rules/scope_control.md` §2 sie verlangt. **Hans-Entscheid 2026-08-28, wörtlich:** *„Kannst du den Plan hier nicht einfach umbenennen?"*

**Was der Umzug ändert und was nicht.** Geändert hat sich der **Name** und die Zugehörigkeit: die Plan-Ordnungs-Arbeit ist seither das eigene Ticket `SYS-PLANORDNUNG-01`, `SYS-DOCWACHT-01` behält seinen Ursprungsauftrag (Form-Wächter für Reno-Baupläne und -Konzepte, Griffe a/b/c) und ist auf ihn zurückgeführt. **Nicht geändert hat sich der Stoff**: jede Messung, jede Fundstelle, jede Bau-Etappe und jeder offene Hans-Entscheid stehen unverändert unten.

> **Deshalb gelten Kontra-Prüfung und Plan-Gegencheck weiter — beide sind unter dem alten Namen gelaufen.** Die **Kontra-Prüfung** (`WFB-KONTRA-01`, 2026-08-28, zwei fremde Prüfer, elf Angriffspunkte) und der **Plan-Gegencheck** (`WFB-PLAN-01`, 2026-08-28, Runde 1, `gpt-5.6-sol` NO-GO mit vier bindenden Einwänden) haben **diesen Stoff** geprüft, nur unter der Überschrift `SYS-DOCWACHT-01`. Angriffe, Einwände und Antworten stehen im Wortlaut in **§10** und **§11**. **Der Umzug ist ein Ortswechsel, keine neue Fassung des Stoffs** — er löst weder Kontra noch Gegencheck erneut aus (`WFB-KONTRA-01`: genau einmal pro Plan). Ohne diesen Absatz sähe ein späterer Leser einen ungeprüften Plan.

> **Der Zuschnitt bleibt derselbe wie am 28.08.** Dieser Plan trägt die **Ticketzeile**. Der Form-Wächter für Reno-Baupläne und -Konzepte (Hans-Direktive 2026-08-18, drei Kandidaten-Griffe a/b/c) ist **nicht** Gegenstand dieses Bauplans und bleibt bei `SYS-DOCWACHT-01` offen. Warum getrennt: die zwei Seiten sitzen an zwei verschiedenen Werkzeug-Familien (Doc-Form am `reno_claim` · Ticketzeile am `reno_doc_check`/Abschluss-Tor) — das war schon vor dem Umzug die Beobachtung des Konzepts ([`KONZEPT_SYS-PLANORDNUNG-01`](../konzepte/KONZEPT_SYS-PLANORDNUNG-01.md) §„Offen bei Hans", Punkt 1).

> **Bau-Stand: BAU-GO am 2026-08-28.** Kontra-Prüfung und Plan-Gegencheck sind gelaufen (§10, §11); die danach strittigen **sieben Hans-Entscheide** in §12 sind **alle sieben entschieden** — jede Frage trägt ihren Entscheid über der Wege-Tabelle, die ausgepreisten Wege bleiben stehen. Frage 1 ist damit **nicht mehr blockierend**: Weg **(B+)** erlaubt die Handgriffe 1a/1b/1c/1e, **1d bleibt verboten**.
>
> **Zwei Dinge sind vom Go NICHT gedeckt — ausdrücklich, damit sie niemand mitliest:** **(1)** die **Abtretung von W4** an `set-r-7` (`SYS-ABSCHLUSS-DIRIGENT-01`) liegt weiter bei Hans; W4 ist deshalb **blockiert** (§3 W4, Folge dort ausgeschrieben). **(2)** Der **Altbestands-Teil von W7** bleibt gesperrt, weil 1d (fremde Stand-Zelle kürzen) verboten geblieben ist.
>
> **W7-Bau-Stand 2026-09-04:** der **vorwärtsgerichtete Teil** von W7 ist gebaut (Welle `W-PLANORDNUNG-W7`, Audit R3 2×GO) — die gerechnete Zielform „X von Y Wellen" für **neue/eigene** Schreibvorgänge (B1/B2/B4/B5) und der F2-Melder auf die **Stand-Zelle** (160/240, B6). Das **Neu-Zeilen-Tor B3** wurde abgetrennt (die neue Park-Welle **W7B**), weil `scripts/reno_abschluss.py` beim Bau fremd-gesperrt war.

## Hans-Übersicht

### Die Wellen

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park

| Welle | Was sie tut (in einfach) | `notwendigkeit:` | Zustand | Hängt ab von |
|---|---|---|---|---|
| **W1a** | Die Werkzeuge lernen das Wort **„geparkt"**, ohne das alte „ruht" zu verlernen | `muss` | ✅ | — |
| **W1b** | Alle 15 ruhenden Zeilen und die zwei Verträge schreiben ab jetzt **„geparkt"** | `muss` | ✅ | W1a |
| **W2** | Die Tabelle wird **wirklich sortiert**: erst offen, dann geparkt; darin D1 vor D2 vor D3; darin alphabetisch — und bleibt es | `muss` | ✅ | W1b |
| **W3** | Wer ein Ticket neu parkt, **muss einen Auslöser hinschreiben** — sonst geht die Veröffentlichung nicht durch | `muss` | ✅ | W1b |
| **W4** | Ist ein Ticket fertig, **zieht die Maschine die Zeile aus dem Plan** — heute bleibt sie liegen. **Vorher wird die Schreibreihenfolge repariert** (Schritt 0), sonst könnte ein Ticket bei einer Störung spurlos verschwinden | `muss` | 📋 | Hans: Abtretung an `set-r-7` |
| **W6** | Der **Altbestand wird richtig etikettiert**: die 7 Zeilen, die `erledigt` heißen, aber offene Arbeit tragen, werden `geparkt` bzw. `offen` mit Auslöser; dazu 6 Park-Zeilen ohne Auslöser nachziehen. **Keine Zeile wird gezogen, die am 28.08. bewusst behalten wurde** | `muss` | ✅ | W1b (Frage 1 = **B+**, W6 damit vollständig frei) |
| **W7** | Die Spalte **Stand** trägt künftig nur noch „**X von Y Wellen**", die laufende Welle, und bei geparkt den Auslöser — der Rest zieht ins verlinkte Papier | `muss` (Teil) | ✅ | W1b |
| **STAND-OWNER** | **Sicherheits-Fix am Hand-Verb `--stand-rechnen`:** Owner identitätsgebunden aus dem Worktree (nicht mehr fest set-r-6, nicht frei wählbar) + StaleGuard gegen Falschzahl aus veraltetem Bauplan (DOCWACHT-01) — der **sichere Motor**, auf dem W7B aufsetzt. [Detail-Bauplan](BAUPLAN_SYS-PLANORDNUNG-01_STAND-OWNER.md) | `muss` | ✅ | W1b |
| **W7B** | **Auto-Nachrechnen:** beim plan-berührenden Veröffentlichen (das ≥1 Ticket schließt) rechnet reno_abschluss die eigenen Stand-Zellen selbst frisch nach (Option A, in die Ticket-Buchhaltung gefaltet) + Zählfix (führendes Marker-Zeichen) + Tests. B-Netz geparkt. [Detail-Bauplan](BAUPLAN_SYS-PLANORDNUNG-01_W7B.md) | `muss` | ✅ | Freigabe von `scripts/reno_abschluss.py` (set-r-3) · **Vor-Welle STAND-OWNER ✅** |
| **S1** | Ein zusätzlicher Melder auf die 160-Zeichen-Grenze der Stand-Zelle | `soll` | ⏸ Park | nach W7 |
| **S2** | Die Zahl „davon 2 zurückgestellt" in der Stand-Zelle sichtbar machen (Verbindung nach unten) | `soll` | ⏸ Park · **Form entschieden** (Frage 5 = Weg i) | nach W7 |
| **S3** | Ein Tor, das anhält, wenn wieder eine `erledigt`-Zeile im aktiven Plan liegt — **war W5, nach der Kontra-Prüfung herabgestuft** (§10, §7) | `soll` | ⏸ Park | nach W4+W6 |
| **S4** | Ampel-Status-Baupläne: die Fortschritts-Rechnung zählt Wellen mit Ampel- statt Wellen-Marker zu niedrig — **Nebenbefund aus dem W7-Bau** (§9 Nr. 11) | `soll` | ⏸ Park · **nachgetragen 2026-09-04** | nach W7 |

**Drei Bestandteile sind ausdrücklich `kann` und damit verworfen, nicht geparkt** — Begründungen in §7. Verworfen heißt: sie kommen nicht wieder, außer mit neuem Beleg.

### Was Du gesagt hast, und was daraus wird

Du hast am 2026-08-28 sieben Dinge gesagt. Sechs davon setzt dieser Plan um, eines widerspricht sich mit einer geltenden Regel und liegt deshalb wieder bei Dir:

| Deine Vorgabe | Wird zu |
|---|---|
| „eine bessere Rangfolge … oben was offen ist, dann was geparkt ist" (mit Deiner Korrektur: **kein `aktiv`**) | **W2.** Der Vertrag verbietet `aktiv` ohnehin, aus demselben Grund, den Du genannt hast — es wäre eine zweite Wahrheit neben der Sperrliste (`REFERENZ_Ticketzeilen-Vertrag.md:84-87`). Deine Korrektur und der Vertrag sagen dasselbe |
| „Erledigt gehört ohne Ausrede ins Archiv. Wenn dort noch etwas geparkt ist, dann ist es geparkt und wenn dort Infos drin sind, werden diese in Referenzen überführt und es dann archiviert" | **W4** (die Maschine zieht die Zeile, die sie selbst archiviert hat) + **W6** (die 7 Altfälle — **nach Deinem Dreisatz etikettiert, nicht gezogen**, §2.4). Der zusätzliche Melder dafür ist nach der Kontra-Prüfung auf `soll` herabgestuft und geparkt (S3) |
| „geparkte Tickets klare Auslöser … unter Status kurz benannt" | **W3** (Pflicht für neue) + **W6** (die 6 Altfälle ohne Auslöser) |
| „Ruht ist in dem Sinne einfach geparkt" | **W1a/W1b.** Du hast recht, und die einzige Definition im Haus gibt Dir recht: sie lautet wörtlich *„`ruht` — bewusst **geparkt**"* (`REFERENZ_Ticketzeilen-Vertrag.md:80`). Das ist keine Abgrenzung, das ist eine Gleichsetzung |
| „In Stand … nur sehen, dass noch zb 7/10 Wellen erledigt … falls geparkt, nur der Auslöser" | **W7.** Nachgemessen: **0 von 65** Zeilen tragen heute so eine Angabe |
| „Wirklich wichtige Tickets sind nur ein paar, das muss der Plan durch seine Ordnung ausdrücken" | **W2 + W7 zusammen.** Es sind **6 von 65** (9,5 %) — und drei davon stehen heute unten |
| „Wenn ich von unten (Router Triage) etwas parke, will ich das im Renoplan sehen" | **Nicht sauber lösbar ohne Deine Entscheidung.** §12 Frage 5. Ein Vorschlag liegt bei, aber er zeigt nur eine **Zahl**, nicht das Ereignis |

### Was Du heute siehst — und was Du stattdessen sehen wirst

**Heute** öffnest Du den Plan und findest 65 Zeilen. Die Datei behauptet in ihrem eigenen Kopf, sie sei nach Dringlichkeit sortiert (`RENOVATION_PLAN.md:18`) — sie ist es nicht: gegen den vertraglichen Schlüssel liegen **518 Zeilen-Paare in der falschen Reihenfolge**, und Deine wichtigste Kategorie steht verstreut, eine der sechs D1-Zeilen an Position **60 von 65**. In der Spalte, die Dir den Stand sagen soll, steht im Mittel ein Absatz von **373 Zeichen** statt der vertraglichen 160; die längste hat **1.600**. Und sieben Zeilen tragen das Etikett `erledigt` und stehen trotzdem noch im aktiven Plan — **zu Recht**, denn jede trägt noch etwas Offenes; nur sagt ihr Etikett das Gegenteil. Bis zum 28.08. waren es 23 von 79.

**Danach** stehen oben die offenen Tickets, D1 zuerst, alphabetisch; darunter die geparkten mit je einem Auslöser-Halbsatz. Fertige Zeilen sind nicht mehr da — die Maschine zieht sie, und wenn jemand von Hand daran vorbeigeht, hält das Abschluss-Tor an. In der Spalte Stand steht bei einem Ticket mit Bauplan „5 von 8 Wellen · läuft: W6", bei einem ohne Bauplan ein Zustandswort, bei einem geparkten der Auslöser. Alles andere wohnt im verlinkten Papier.

### Was bei Dir liegt

**Alle sieben Entscheidungen aus §12 hast Du am 2026-08-28 getroffen** — sie stehen dort einzeln über ihrer Wege-Tabelle. **Was noch bei Dir liegt, ist genau eines:**

**Die Abtretung von W4** („die Maschine zieht die fertige Zeile aus dem Plan") an `set-r-7` / `SYS-ABSCHLUSS-DIRIGENT-01`. Das war keine der sieben Fragen, und ohne Deinen Entscheid baut es niemand. **Die Folge in einem Satz:** bis dahin bleibt Dein Satz *„Erledigt gehört ohne Ausrede ins Archiv"* Handarbeit — die Buchhaltung **stempelt** eine fertige Zeile weiter auf `erledigt`, **zieht** sie aber nicht, und sie bleibt in Deiner Tabelle liegen, bis ein Mensch sie entfernt. Ausführlich in §3 W4.

**Vom Kürzen fremder Zellen (W7, Altbestand) bleiben bis zu 36 Zeilen gesperrt**, weil Du Handgriff **1d** bewusst verboten hast — das ist kein offener Punkt, sondern eine getroffene Entscheidung mit bekanntem Preis.

---

## Vision-Anker

**In Schritten:**

1. **Ein Wort statt zwei.** `ruht` verschwindet, `geparkt` bleibt — im Vertrag, im Code, in den 15 Zeilen. Der Zustand hat damit zwei Werte statt drei plus einen unklaren.
2. **Die Reihenfolge wird gerechnet, nicht getippt.** Ein Verb sortiert die Tabelle nach dem Vertrags-Schlüssel; das Abschluss-Tor hält an, wenn die Datei nicht sortiert ist. Der Schlüssel steht schon geschrieben — bisher nur als Behauptung.
3. **Parken braucht einen Auslöser.** Wie das Review-Datum heute: geprüft, formal, ohne Inhalts-Urteil.
4. **Fertig heißt weg.** Die Buchhaltung, die heute schon archiviert und stempelt, zieht am Ende die Zeile — in derselben Reihenfolge wie bisher (Archiv zuerst, Zeile zuletzt).
5. **Die Stand-Zelle hört auf, Ablage zu sein.** Sie trägt eine **gerechnete** Fortschritts-Zahl und höchstens einen Halbsatz. Was heute drinsteht, wird nach Sorten verteilt (§3, W7).

**Visuelle Karte** — das stabile Gerüst, nicht der Wellen-Stand:

```
                    docs/renovation/RENOVATION_PLAN.md
                    (Team-Hotspot, 65 Zeilen, 9 Spalten)
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        │                           │                           │
   WER SCHREIBT                WAS STEHT DRIN              WER PRUEFT
        │                           │                           │
  Einzeldatei-Publish        Spalte 6 Zustand            reno_doc_check
  reno_abschluss             offen | geparkt             F2 Zeilenlaenge  --> MELDER (bleibt)
  --files <plan>                    │                    F3 Pflichtfelder --> MELDER (bleibt)
        │                           │                    F3neu Ausloeser  --> TOR (neu, eng)
        │                    Spalte 7 Stand              F7neu Sortierung --> TOR (neu)
        │                    X von Y Wellen              F8 erledigt-Zeile--> GEPARKT (S3)
        │                    + 1 Halbsatz                       │
        │                           │                           │
        │                    Spalte 3 Detail                    │
        │                    ---> hier wohnen die Belege        │
        │                                                       │
        └──────────────► reno_abschluss --gate ◄────────────────┘
                              exit 2 = STOP
                         (haelt heute nur bei A/B/C/D/H;
                          F2/F3/F4/F5/F6 zaehlen NICHT mit
                          -- reno_doc_check.py:2827)

  BUCHHALTUNG (laeuft heute, SYS-ABSCHLUSS-DIRIGENT-01 D1, Commit 8bd6edfbf):
     Papiere ins _archive  ->  Archiv-Eintrag schreiben  ->  Zeile stempeln
                                                             ^^^^^^^^^^^^^^
                                                             hier endet sie heute
                                                             W4 haengt an: Zeile ZIEHEN
```

*Warum ASCII und keine SVG: `dokument_architektur.md:68` nennt die gerenderte SVG als Default und ASCII als erlaubten Schnell-Fallback. Diese Welle ist auf genau zwei Dateien angemeldet; eine `.svg` wäre eine dritte. Beim Bau-Go wird die Karte als SVG nachgezogen.*

---

# Ebene A — die Wellen in Laien-Sprache

**W1a/W1b — ein Wort statt zwei.** Heute heißt „geparkt" in der Tabelle `ruht`, in den Regeltexten aber „geparkt", und in dreizehn Zeilen, die `offen` heißen, steht trotzdem „geparkt" im Text. Das Wort `ruht` ist nie aus einer Bedeutung entstanden, sondern aus einem Tabellen-Zwang, den es nicht mehr gibt. Es wird zusammengeführt. Erst lernen die Werkzeuge das neue Wort und verstehen das alte weiter (sonst brechen die Arbeitsordner der anderen Reno-Sets), dann wird umgeschrieben.

**W2 — die Reihenfolge.** Ein Programm sortiert die Tabelle nach der Regel, die schon im Vertrag steht. Ab dann prüft das Abschluss-Tor beim Veröffentlichen, ob die Datei sortiert ist, und hält an, wenn nicht. Das darf es, weil die Reparatur genau ein Befehl ist — kein Nachdenken, kein Urteil.

**W3 — Parken braucht einen Grund zum Wiederkommen.** Wer eine Zeile neu auf „geparkt" setzt und keinen Auslöser hinschreibt, kommt nicht durch die Veröffentlichung. Nur bei **neu** geparkten Zeilen — alte werden davon nicht getroffen, sonst würde das Tor Zeilen anmahnen, die niemand anfassen darf.

**W4 — fertig heißt weg.** Beim Welle-Abschluss räumt heute schon eine Maschine die Papiere ins Archiv, schreibt den Archiv-Eintrag und stempelt die Zeile ab. Der letzte Handgriff fehlt: die Zeile aus dem Plan zu ziehen. Er kommt dazu, an derselben Stelle, in derselben Reihenfolge.

**W6 — der Altbestand bekommt die richtigen Etiketten.** Sieben Zeilen im Plan heißen `erledigt`, tragen aber jede noch etwas Offenes — deshalb wurden sie am 28.08. bewusst nicht mitgezogen, als sechzehn andere ins Archiv gingen. Diese Entscheidung war richtig; falsch ist nur das Wort in der Zelle. Nach Deiner eigenen Regel ist ein Ticket mit offener Arbeit **nicht erledigt, sondern geparkt** — also bekommen die sieben das Etikett `geparkt` (bzw. `offen`) und je einen Auslöser. **Es wird keine Zeile gezogen, die jemand bewusst behalten hat.** Dazu sechs Park-Zeilen ohne Auslöser nachziehen; drei Zeilen ohne Dringlichkeitsstufe gehen als Frage an Dich.

*Ein Melder, der anhält, wenn trotzdem wieder eine fertige Zeile liegen bleibt, war als W5 geplant. Die Kontra-Prüfung hat ihm die Begründung entzogen — er ist jetzt geparkt (S3) und wird erst gebaut, wenn der Fall wirklich eintritt.*

**W7 — die Spalte Stand.** Sie hört auf, Ablage für Belege zu sein, und wird zu dem, was Du beschrieben hast. Für Tickets mit Bauplan lässt sich „X von Y Wellen" **ausrechnen** statt tippen — die Wellen-Tabelle im Bauplan hat die Zahlen schon. Für Tickets ohne Bauplan gibt es keine Wellen zu zählen; dort steht ein Zustandswort.

---

# Ebene B — Bau-Detail

## 1 · Die Beleglage — alles am 2026-08-28 selbst gemessen

**Messweg, damit jede Zahl nachfahrbar ist:** gelesen wurde `docs/renovation/RENOVATION_PLAN.md` ab dem Marker `<!-- reno:tickets -->` (`:20`); als Ticketzeile zählt eine Tabellenzeile, deren erste Zelle mit einer **fetten ID** beginnt — dieselbe Bedingung, die `reno_doc_check` Check F stellt (`REFERENZ_Ticketzeilen-Vertrag.md:214`). Die Zeilenlänge ist die **rohe Zeile**, dieselbe Größe, die `check_f2` misst (`reno_doc_check.py:679-682`).

### 1.1 Menge, Zustände, Dringlichkeit

| Frage | gemessen 2026-08-28 (set-r-6) | im Auftrags-Brief stand | Fundstelle |
|---|---|---|---|
| Ticketzeilen | **65** | 63 | `RENOVATION_PLAN.md:23-87` |
| `offen` · `ruht` · `erledigt` | **43 · 15 · 7** | 41 · 15 · 7 | dito |
| `D1` | **6** = **9,2 %** | 6 = 9,5 % | dito |
| Zeilen ohne D-Stufe (`?`) | **3** | 3 | `:85`, `:86`, `:87` |

**Die Abweichungen sind nicht geglättet — und ihre Ursache ist erst durch die Kontra-Prüfung sichtbar geworden.** Der Plan hat sich am 2026-08-28 zweimal bewegt, git-nachgemessen:

| Stand | Commit | Zeilen | davon `erledigt` |
|---|---|---|---|
| bis zum Ordnungs-Durchgang | `59a6ae170` | **79** | **23** (29 %) |
| nach dem Zug von 16 Zeilen | `ff8f4a928` → `768f95166` | **63** | 7 |
| nach zwei neuen Befund-Tickets | `624beb7f8` (heute) | **65** | 7 |

Die zwei neuen sind `SYS-SETMENGE-01` `:25` und `SYS-RENOPFAD-RIEGEL-01` `:26` (beide „geparkt aus `SYS-BAUSYSTEM-01` S2-2, Hans-Entscheid 2026-08-28"). **Maßgeblich sind meine Zahlen** — sie sind die jüngsten. **Und die 79 aus dem Konzept waren richtig**, nicht falsch: sie beschreiben den Stand vor dem Zug (§9, Punkt 6 berichtigt).

**Die sechs D1 — und dass ihr Belegpräfix funktioniert:** `SYS-ANSPRUCH-01` · `SYS-BAUSYSTEM-01` · `SYS-TRIAGE-01` · `SYS-BETRIEBSBELEG-01` · `SYS-LANGSTACK-01` · `SYS-RENO-ROLLE-01`. **Alle sechs tragen das `D1:`-Präfix im Feld `Stand`** — gemessen: 0 Verstöße. Das ist der Kontrollfall für §2: eine formale Pflicht, die eine Prüfung bewacht (`reno_doc_check.py:725-726`), wird eingehalten.

### 1.2 Die Sortierung, die der Plan behauptet, existiert nicht

Der Plan sagt in seinem Kopf: *„Sortiert nach Dringlichkeit — **D1 zuerst, `offen` vor `ruht` vor `erledigt`.**"* (`RENOVATION_PLAN.md:18`), der Vertrag sagt dasselbe und ergänzt „dann nach ID" (`REFERENZ_Ticketzeilen-Vertrag.md:27-28`).

| Frage | gemessen | Brief |
|---|---|---|
| Zeilen-Paare in falscher Reihenfolge (Inversionen gegen `(D, Zustand, ID)`) | **518** | 469 |
| harte D-Stufen-Brüche (auf eine niedrigere Stufe folgt direkt eine höhere) | **6** | 5 |
| Gruppen `(D, Zustand)`, die intern alphabetisch sind | **1 von 8** (nur `D2/ruht`, 3 Zeilen — bei drei Elementen ist das kein Befund, sondern Zufall) | 0 von 7 |
| Position der sechs D1 | Rang **1 · 2 · 5 · 20 · 21 · 60** von 65 | „u. a. Rang 18 und Zeile 80 von 85" |

**Die letzte Zeile ist die, die Deine Beobachtung trägt:** `SYS-RENO-ROLLE-01`, Dringlichkeit **D1**, steht auf **Rang 60 von 65** — `RENOVATION_PLAN.md:82`, also die sechstletzte Zeile der Tabelle. Zwei weitere D1 (`SYS-BETRIEBSBELEG-01` `:42`, `SYS-LANGSTACK-01` `:43`) stehen hinter zwölf D2- und sechs D3-Zeilen.

**Die Ursache, am Code belegt: es sortiert niemand, und es prüft niemand.**

* **Kein Sortierer:** ein Grep über `scripts/reno_doc_check.py`, `scripts/reno_orient.py` und `scripts/reno_abschluss.py` nach `sortier`/`Reihenfolge` findet keine Ticket-Sortierung. Die einzige Sortierung in `reno_orient` ist eine **Anzeige**-Sortierung nach Greifbarkeits-Rang (`reno_orient.py:2560-2561`, Schlüssel `(_rang, wert, id)`) — sie berührt die Datei nicht.
* **Kein Prüfer:** keine der Prüfungen A–H/F2–F6 misst die Reihenfolge. Die Regel steht ausschließlich als Prosa in zwei Papieren (`REFERENZ_Ticketzeilen-Vertrag.md:27`, `REFERENZ_Doc-Vorlagen.md:181`).
* Ab etwa Zeile 77 ist die Tabelle reine Anfüge-Chronologie: die letzten zehn Zeilen lauten D2 · D3 · D3 · D3 · **D1** · D2 · D2 · ? · ? · ?.

### 1.3 Die Stand-Zelle — 160 vertraglich, 373 gemessen

Der Vertrag: **160 Zeichen**, *„Ampel + höchstens ein Halbsatz Freitext für Menschen"* (`REFERENZ_Ticketzeilen-Vertrag.md:19`).

| Frage | gemessen | Brief |
|---|---|---|
| Mittelwert | **373** | 358 |
| Median | **330** | 309 |
| längste | **1.600** — `SYS-BAUSYSTEM-01`, `RENOVATION_PLAN.md:24` | 1.502 (`SYS-HOOK-LANDKARTE-01`) |
| über 160 Zeichen | **47 von 65** (72 %) | 45 von 63 |

**Abweichung benannt:** der Brief nennt `SYS-HOOK-LANDKARTE-01` als längste Stand-Zelle; ich messe `SYS-BAUSYSTEM-01` mit 1.600 vor `SYS-HOOK-LANDKARTE-01`. `SYS-BAUSYSTEM-01` hat am 28.08. einen Absatz dazubekommen (S2-2-Bau + ein Folgepunkt) — das ist derselbe Zuwachs-Vorgang, den §2 beschreibt, live beim Messen.

**Die 160er-Grenze prüft niemand.** Ein Grep nach `160` und `240` in `scripts/reno_doc_check.py` liefert **null Treffer**; in `reno_orient.py` kommt `[:160]` nur als Anzeige-Kürzung beim Drucken vor (u. a. `:2442`, `:2450`), in `reno_abschluss.py` gar nicht. Bewacht wird ausschließlich die **Zeilen**-Grenze 700 (`F2_MAX_ZEILENLAENGE`, `reno_doc_check.py:634`) — und die nur meldend.

### 1.4 Was in der Stand-Zelle stattdessen steht — nach Sorten gezählt

Das ist die Grundlage für W7. Gezählt wurde, wie viele der 65 Stand-Zellen eine Sorte enthalten (Mehrfachnennung möglich):

| Inhaltssorte | Zeilen | Beispiel |
|---|---|---|
| Etappen-/Wellen-Kürzel (`E4b`, `W6`, `S2-1`, `PL-1a`, `Phase C`) | **33** | `SYS-ANSPRUCH-01` `:23` |
| irgendein Datum | **57** | überall |
| Ampel-/Zustands-Emoji | **62** | überall |
| Test-/Audit-/Gegencheck-Bilanz (`Audit 2/2 GO`, `35 Tests`) | **18** | `SYS-GRAPH-INBETRIEBNAHME-01` `:38` |
| Commit-SHA | **10** | `SYS-KOPFBILANZ-01` `:83` (`main 98ccee93f`) |
| Datei-Beleg mit `.py` | **10** | `SYS-SETMENGE-01` `:25` (`welle_locks.py:972`) |
| eine offene Frage, die an Hans gerichtet ist | **10** | `SYS-MELDER-BEREICH-01` `:85` (*„🔴 **Hans:** Owner + D"*) |
| vier oder mehr durch ` · ` getrennte Blöcke | **31** | — |
| **„X von Y Wellen"** — die Form, die Du lesen willst | **0** | — |

**Die letzte Zeile ist die entscheidende: null von 65.** Die Angabe, die Du als einzige willst, kommt im ganzen Plan nicht vor.

### 1.5 Die Zeilenlänge

| Frage | gemessen | Brief |
|---|---|---|
| über 700 Zeichen | **14** | 12 |
| längste | **1.887** — `SYS-BAUSYSTEM-01` `:24` | 1.881 |
| Mittelwert der Zeile | **671** (Grenze 700) | 658 |
| zwischen 600 und 700 | **27** | 37 von 66 |
| zwischen 690 und 699 | **6** — `SYS-LAUFBERICHT-01` 699 · `SYS-BENCH-01` 698 · `SYS-MELDER-BEREICH-01` 695 · `SYS-ORCHESTRATOR-01` 693 · `SYS-ZEIGERPFLEGE-01` 693 · `SYS-ROUTER-ROLLE-01` 691 | fünf bei 696–699 |
| **Eigene set-r-6-Zeilen über 700** | **0 von 14** | keine einzige |

Der Mittelwert **671 bei einer Obergrenze von 700** ist der eigentliche Befund: die Tabelle liegt als Ganzes knapp unter ihrer Grenze. Sechs Zeilen liegen im Fenster 691–699. Ein einziger Commit, der eine zehnte Spalte einführte, schöbe sie gemeinsam darüber. Das ist die Sachlage hinter der offenen Frage „ist 700 noch richtig" (§12 Frage 3).

> **Ein Befund, der erst aus dem Vorher/Nachher-Vergleich fällt und den §2.2 braucht.** Im 79-Zeilen-Stand (`59a6ae170`) waren **12** Zeilen über 700. Der Zug von 16 erledigten Zeilen hat **keine einzige davon** entfernt — die zwölf stehen unverändert. Auf **14** stieg die Zahl allein dadurch, dass am selben Tag **zwei neue Tickets angelegt wurden, die schon bei ihrer Geburt über der Grenze lagen**: `SYS-SETMENGE-01` mit **705** und `SYS-RENOPFAD-RIEGEL-01` mit **807** Zeichen, beide am 28.08. erstmals geschrieben. **Es ist also nicht nur so, dass Zeilen wachsen — neue Zeilen kommen bereits zu lang zur Welt.** Das trifft W7 im Kern: eine Form, die erst beim Nachziehen greift, käme bei diesen zwei zu spät; sie muss bei der **Anlage** gelten.

### 1.6 Selbst gefahren: das Tor sagt „keine Befunde" und „14 Zeilen zu lang" im selben Lauf

`python scripts/reno_doc_check.py --gate --files docs/renovation/RENOVATION_PLAN.md`, 2026-08-28:

| Ausgabe | Wert |
|---|---|
| `Check F2 — Ticket-Zeilenlänge (Plan)` | **⚠ warn (advisory) — 14 Ticket-Zeile(n) über 700 Zeichen** |
| `Check F3 — Ticket-Pflichtfelder (Plan)` | 🟢 ok (advisory) — **65 Ticket(s) mit vollständigen Pflichtfeldern** |
| `Check F6 — Nachhut: Papier erledigt (Plan)` | 🟢 ok (advisory) — **7 erledigte(s) Ticket(s), kein Papier liegt aktiv** |
| Schlusszeile | **`OK — 1 aktive Docs geprüft, keine Befunde.`** |
| **Exit-Code** | **0** |

**Drei Dinge stehen in diesem einen Lauf nebeneinander:** vierzehn zu lange Zeilen, sieben fertige Tickets im aktiven Plan, und das Urteil *„keine Befunde"*.

**Warum, am Code:**

* Die Tor-Rechnung ist `objektiv = len(a) + len(b) + len(c_alt) + len(d) + len(h)` und `return 2 if objektiv > 0 else 0` (`reno_doc_check.py:2827-2828`).
* Der Kommentar darüber lautet *„Check F/F2/F3/G zählen bewusst NICHT mit — advisory, siehe deren Köpfe."* (`reno_doc_check.py:2826`). **Der Kommentar ist unvollständig:** F4, F5 und F6 zählen ebenfalls nicht mit — sie stehen schlicht nicht in der Summe. Das ist ein Fehler in einer Datei, die diese Welle nicht schreibt; er steht als Nebenbefund in §9.
* Das Abschluss-Tor ruft genau diese Summe (`reno_abschluss.py:1782-1783`) und stoppt nur bei `returncode == 2` (`:1790-1797`) — und selbst der ist per `--override '<grund>'` übergehbar (`:1778`).

### 1.7 `ruht` — ein Wort ohne eigene Bedeutung

* **Die einzige Definition im Haus ist eine Gleichsetzung:** *„**`ruht`** — bewusst **geparkt** · **verlangt zusätzlich ein Review-Datum** im Feld `Stand`"* (`REFERENZ_Ticketzeilen-Vertrag.md:80`). Es gibt keinen Satz im Repo, der `ruht` von `geparkt` abgrenzt.
* **Herkunft: ein Tabellen-Zwang, den es nicht mehr gibt.** Die frühere getrennte Geparkt-Tabelle hatte andere Spalten; bei ihrer Auflösung wanderten ihre Zeilen mit `Zustand = ruht` in die Haupttabelle (`BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:95`, Etappe B2, 2026-08-04).
* **Das andere Regelwerk sagt längst „geparkt":** `docs/rules/dokument_architektur.md:77` — *„**EINE** Tabelle, die **nur aktiv · offen · geparkt** führt"*. Dieselbe Datei, die den Plan-Aufbau regelt, benutzt das Wort, das Du willst. Der Widerspruch steht seit 2026-07-25 im Bestand.
* **Das alte Wort lebt weiter im Freitext:** **15 Stand-Zellen** enthalten „geparkt", „vertagt" oder `⏸`, **davon 13 in Zeilen mit Zustand `offen`** (`:23`, `:24`, `:25`, `:26`, `:27`, `:28`, `:35`, `:38`, `:42`, `:52`, `:80`, `:83`, `:84`).

### 1.8 Der Park-Beweis: bewachte Felder werden gefüllt, unbewachte nicht

Das ist der stärkste einzelne Befund dieses Plans, weil er ein **kontrolliertes Experiment im selben Feld** ist: zwei Pflichtangaben, dieselbe Zelle, dieselben Autoren — eine wird geprüft, die andere nicht.

| Park-Pflichtfeld (Kern-P0, `agents/_kernel.md`) | vorhanden bei den 15 `ruht` | wird geprüft? |
|---|---|---|
| **Review-Datum** | **15 von 15** | **ja** — `reno_doc_check.py:722`, Regex `_F3_REVIEW_RE` `:643` |
| **Trigger / Auslöser** | **7 von 15** (großzügig gezählt 9) | **nein** — kein Vorkommen in `_f3_maengel` (`:707-729`) |
| Nutzen | 2 von 15 | nein |
| Risiko-wenn-nicht | 2–3 von 15 | nein |
| Grund | 0 von 15 als benanntes Feld | nein |

**15/15 gegen 7/15 — der einzige Unterschied ist die Prüfung.**

**Die sechs ohne jeden Auslöser, wörtlich nachgelesen:** `SYS-SEC-SECRET-TIEF-01` (`:55`, *„🟠 aus SYS-SEC0 Loch 2 herausgelöst · Review 2026-09-15"*) · `SYS-COSTVIEW-001-TEIL2` (`:68`) · `SYS-DISPATCH-01-B` (`:69`, sagt sogar ausdrücklich *„**ohne neuen Trigger** auf 2026-09-30 gesetzt"*) · `SYS-SEC-ISO-01` (`:73`) · `SYS-STATUS-001-RESTE` (`:74`) · `W-NEU-6` (`:76`).

> **Ein Fund, der im Brief nicht stand und der die Zuständigkeits-Frage entschärft: alle sechs sind ownerlos.** Ihre Owner-Zelle trägt `—`. Es gibt bei keiner dieser sechs Zeilen ein fremdes Set, dessen Revier man beträte. Damit hängt der schwierigste Teil des Altbestands **nicht** an der blockierenden Vorbedingung. (Eine siebte ownerlose Park-Zeile, `SYS-PANEL-PRUEFUNG-01` `:72`, nennt ihren Auslöser nur per Verweis in ein fremdes Papier.)

**Der Gegenbeweis in derselben Tabelle:** die **einzige** Zeile im ganzen Plan, die alle fünf Park-Felder ausgeschrieben trägt — Grund, Nutzen, Risiko-wenn-nicht, Trigger, Review — ist `SYS-HOOKEOL-01` (`RENOVATION_PLAN.md:84`). Ihr Zustand lautet **`offen`**. Der beste Park-Eintrag des Hauses steht in einer Zeile, die nicht „geparkt" sagt, während die fünfzehn Zeilen, die es sagen, fast nichts davon tragen. Deutlicher lässt sich nicht zeigen, dass das Feld `ruht` und die Park-Disziplin nichts miteinander zu tun haben.

**Das `REFERENZ_Park-Register.md` hilft hier nicht:** es existiert (15 Einträge `PARK-01`…`PARK-15`, Wächter `hygiene_checks.py check_22` `:2453`), führt aber **geparkte Fähigkeiten**, nicht geparkte Tickets. Überschneidung mit den 15 `ruht`-Tickets nachgezählt: **1 von 15** (`SYS-GRAPH-RESUME`).

### 1.9 Die Archivier-Kette — der mechanische Kern

* **Es hat nie eine Automatik gegeben, die eine Ticketzeile aus dem Plan zieht.** Grep über das gesamte Repo: nur vier `.py` lesen den Marker `<!-- reno:tickets -->`, und nur `reno_abschluss` schreibt in den Plan — per **Index-Ersetzung** (`reno_abschluss.py:1199-1205`, `neue_plan_zeilen[i] = …`). Kein `del`, kein `pop`, kein Filter. Das Verb `--ticket-archivieren` existiert im Code **nicht**; es kommt nur in Doku vor, und dort als **verworfen** (`RENOVATION_ARCHIV.md:409`).
* **Die Buchhaltung läuft und funktioniert.** Gebaut mit `8bd6edfbf` (2026-08-18, `SYS-ABSCHLUSS-DIRIGENT-01` D1, +714 Zeilen `reno_abschluss.py`, +895 Zeilen Test). **Belegter Lauf: `bf9e39b04` (2026-08-28)** — Archiv-Eintrag `+9`, drei Papiere per Rename ins `_archive/`, `RENOVATION_PLAN.md | 2 +-`, also exakt **eine Zeile ersetzt**. Sie setzt den Zustand (`:1067-1068`) und stempelt den Stand (`:1074`). **Und hört dort auf.**
* **Der Stempel ist die Idempotenz-Marke:** `BUCHHALTUNG_STEMPEL_RE = re.compile(r"📦 \*\*Papiere archiviert \d{4}-\d{2}-\d{2}\.\*\*")` (`reno_abschluss.py:885`), gelesen bei `:1070`.
* **Weg B ist als Regel Pflicht** (Hans-Entscheid 2026-08-18): Archiv zuerst, Zeile zuletzt (`RENOVATION_ARCHIV.md:32`). **Der Code hält diese Reihenfolge heute NICHT ein — nachgemessen nach dem Gegencheck-Einwand 1:** `buchhaltung_anwenden` schreibt in der Folge **(1) Papiere verschieben → (2) `plan_neu` schreiben → (3) `archiv_neu` schreiben** (`reno_abschluss.py:1265-1281`). **Der Plan wird vor dem Archiv geschrieben.** Der eigene Docstring begründet nur die Trennung *Umzüge vor Doc-Texten* (`:1245-1249`) und sagt zur Reihenfolge der beiden Doc-Texte untereinander nichts. **Heute ist das folgenlos**, weil der Plan-Schritt die Zeile nur *stempelt* — sie bleibt stehen, nichts kann verloren gehen. **Für W4 ist es der entscheidende Punkt** (§3, W4).
* **Der Abbruch bei verschwundener Zeile ist kein Abbruch des Laufs.** `buchhaltung_planen` setzt `exit = 2` (`reno_abschluss.py:1035-1040` über `stop()`, `:1014-1017`) — der **Aufrufer fängt das ab**: er druckt *„⚠ AUSGELASSEN (Urteil 2) … Es wird nichts geschrieben und nichts verschoben — die Buchhaltung von Hand nachziehen. Der Abschluss läuft weiter (Publish der Welle bleibt unberührt)."* und gibt `None, False` zurück (`:1375-1381`). **Auch das ist eine Berichtigung nach dem Gegencheck** — die erste Fassung nannte es einen harten Abbruch.
* **Die Einbahnstraße.** Die Rettungs-Rechnung erkennt ein Ticket nur, solange es auf `main` noch `offen`/`ruht` ist: `_RETTUNG_OFFEN = ("offen", "ruht")` (`reno_abschluss.py:442`), Filter `if _rettung_zustand(t) not in _RETTUNG_OFFEN: continue` (`:539`, in `_rettung_geschlossene_tickets` `:519`, aufgerufen vom Tor `_rettung_tor` `:623` über `:676`). *Korrektur zum Brief: die Zeilennummer 539 stimmt, die Funktion heißt `_rettung_geschlossene_tickets`, nicht `_rettung_tor`.* Sobald `erledigt` einmal nach `main` transportiert ist — was die Maschine selbst tut —, ist das Ticket für diese Kette dauerhaft unsichtbar.
* **Kein Melder sieht die Zeile.** `check_f6` **liest** die erledigten Tickets sehr wohl (`reno_doc_check.py:1287`, `erledigt = [t for t in voll if _f6_zustand(t) == F6_ZUSTAND]`) — aber sein Befund betrifft ausschließlich das **Papier** im falschen Ordner (`:1379-1382`), nie die **Zeile**. Deshalb steht F6 auf 🟢, während sieben erledigte Zeilen im Plan liegen.

### 1.9a Der Handbetrieb — nachgemessen, nachdem die Kontra-Prüfung widersprochen hat

> **Berichtigung.** Die erste Fassung dieses Bauplans schrieb, der Handbetrieb sei *„git-gemessen nicht eingetreten"*. **Das ist falsch.** Er ist eingetreten: zuletzt am **2026-08-10** und erneut am **2026-08-28**, und der Durchgang vom 28.08. hat **16 von 23** erledigten Zeilen gezogen (`RENOVATION_ARCHIV.md:28-41`, Commit `ff8f4a928` *„RENOVATION_PLAN: 16 erledigte Ticketzeilen ins Archiv gezogen (23 → 7)"*). Die sieben verbliebenen wurden **einzeln geprüft und mit je benanntem Grund behalten** — nicht übersehen. Der Satz ist ersatzlos gestrichen; was stattdessen trägt, steht unten.

**Was die Zeilen-Historie wirklich zeigt** (je letzter Plan-Commit des Tages, alle 487 Plan-Commits verfügbar):

| Tag | Zeilen | davon `erledigt` |
|---|---|---|
| 2026-08-04 | 41 | 2 (5 %) |
| 2026-08-10 | 52 | 7 (13 %) |
| 2026-08-15 | 67 | 15 (22 %) |
| 2026-08-16 | 66 | 18 (27 %) |
| **2026-08-17** | 72 | **22 (31 %)** |
| 2026-08-18 … 2026-08-27 | 71 → 77 | **22, elf Tage unverändert** |
| 2026-08-28 *(nach dem Durchgang)* | 65 | 7 (11 %) |

**Das ist der Befund, und er ist ein anderer als der erste.** Der Handbetrieb **funktioniert**, aber er ist eine **Kampagne**: 05.08. → 10.08. → 28.08. Zwischen den Kampagnen wächst der Bestand an erledigten Zeilen auf knapp ein Drittel der Tabelle und **liegt dort elf Tage flach** — 22 Zeilen vom 17.08. bis zum 27.08., ohne dass sich etwas bewegt. **Nicht die Zeile, die einmal liegen bleibt, ist das Problem, sondern die Halde zwischen zwei Aufräumtagen.**

**Was daraus für W4 folgt — enger als vorher.** Der Vorgänger hatte in einem Punkt recht, den die erste Fassung übergangen hat: **die Entscheidung, ob eine Zeile gezogen werden darf, ist Menschenarbeit** und war es am 28.08. nachweislich (sieben Einzelurteile). **W4 automatisiert diese Entscheidung nicht und darf es nicht.** W4 zieht die Zeile **ausschließlich in dem Lauf, in dem die Buchhaltung selbst gerade archiviert hat** — die Entscheidung ist dort bereits gefallen, der Archiv-Eintrag steht, die Papiere sind verschoben. Es ist der letzte Schritt einer Kette, die die Entscheidung schon getroffen hat, nicht ein Verb, das sie trifft. Für Zeilen, die nie durch die Maschine liefen, bleibt der Handbetrieb zuständig — und richtig.

### 1.10 Zwei Zeilen, die die Kette selbst offenhält, und fünf Grenzfälle

Nicht alle sieben `erledigt`-Zeilen sind Nachlässigkeit, und nicht alle fertigen Tickets stehen auf `erledigt`. Zwei sind **fertig und werden ausdrücklich offengehalten, weil die Archivierung Schaden anrichten würde**:

| Ticket | Zustand | wörtlich in der Zelle | Fundstelle |
|---|---|---|---|
| `SYS-KOPFBILANZ-01` | `offen` | *„🟢 Gebaut + publiziert 2026-08-28 … **Bewusst `offen` (Hans 2026-08-28):** `erledigt` archiviert die Papiere, doch Zeile 98 zeigt für ihre Herkunft hierher — Verweis liefe ins Archiv."* | `RENOVATION_PLAN.md:83` |
| `SYS-CLAUDE-SCHREIB-01` | `offen` | *„**Voll-Archiv AUFGESCHOBEN** — Ticket-Papiere noch lebend zitiert (u. a. fremd/gelockt: `BAUPLAN_SYS-DATEILISTE-01`, `test_dateiliste_e2`)"* | `:33` |

**Das ist ein eigener Befund, kein Randfall:** die Kette erzeugt einen **dritten, unbenannten Zustand** — *fertig, aber nicht archivierbar*. Er hat kein Feld, also wird er als `offen` getippt, und damit steht ein fertiges Ticket unter Deinen offenen. Zwei von 43 offenen Tickets sind in Wahrheit fertig. Dieser Zustand ist **kein Gegenstand dieses Bauplans** — er gehört zur Frage, ob Verweise beim Archivieren umgebogen werden (`SYS-DOCARCHIV-01`, `SYS-ZEIGERPFLEGE-01`). Er steht hier, weil W7 sonst zwei Zeilen falsch beschreiben würde.

**Nebenbefund, der in den Plan gehört — der Archiv-Stempel bei `SYS-SKILL-SKRIPT-01` ist zerstört.** Am 2026-08-28 setzte die Maschine mit `bf9e39b04` den Stempel:
`| erledigt | 📦 **Papiere archiviert 2026-08-28.** ✅ **Inhaltlich FERTIG 2026-08-27** — …`
Danach schrieb `1fd476ef7` (Handarbeit, set-r-6, derselbe Tag) dieselbe Zeile neu:
`| erledigt | ✅ **2026-08-27 — alle Wellen gebaut** (W0–W7 …`
**Der Stempel ist weg.** Da `BUCHHALTUNG_STEMPEL_RE` (`reno_abschluss.py:885`) die Wiedererkennung trägt, hält die Buchhaltung diese Zeile bei einem erneuten Lauf für ungestempelt. *Die saubere Reparatur ist nicht, den Stempel von Hand nachzutragen, sondern W4+W6 zu Ende zu führen: eine Zeile, die aus dem Plan gezogen ist, braucht keine Idempotenz-Marke mehr.* Der Vorfall ist zugleich der beste Beleg für W5 — **Handarbeit umgeht die Maschine, und niemand merkt es**.

### 1.11 Wem die Zeilen gehören — die Zahl hinter der Vorbedingung

| Owner | Zeilen |
|---|---|
| **set-r-6** (Owner dieses Tickets) | **5** — `SYS-HAERTE-01` · `SYS-KODIERUNG-01` · `SYS-DOCARCHIV-01` · `SYS-ZEIGERPFLEGE-01` · `SYS-DOCWACHT-01` |
| andere Reno-Sets, namentlich | **36** (`set-r` 9 · `set-r-4` 7 · `set-r-2` 6 · `set-r-3` 3 · `set-r-5` 3 · `set-r-1`/`set-r-8`/`set-r-9` je 2 · `set-r-7`/`set-r-10` je 1) |
| **ohne Owner (`—`)** | **24** |

**60 von 65 Zeilen gehören nicht set-r-6.** Der Brief nennt 57 von 63 — die Größenordnung stimmt, meine Zahl ist die jüngere. **Wichtiger als die Zahl ist die Aufteilung:** 24 Zeilen sind **ownerlos**. Bei ihnen gibt es kein fremdes Set, das man fragen könnte oder dessen Revier man beträte — die Sperre aus `SYS-ZEIGERPFLEGE-01` §3 Fall 6 spricht von *„eine Aussage über **fremde Arbeit**"* (`KONZEPT_SYS-ZEIGERPFLEGE-01.md:100`), und bei einer ownerlosen Zeile gibt es keine. Das ist eine **Auslegungsfrage, keine Feststellung** — sie gehört als Teilfrage in §12 Frage 1.

> 📄 **Mess-Vermerk zum Papier-Umzug (2026-08-28, `W-PLANORDNUNG-UMZUG`) — die Zahlen oben sind der Stand VOR dem Umzug.** Alle Messungen dieses Kapitels wurden am 2026-08-28 an einem Plan mit **65** Ticketzeilen erhoben, in dem `SYS-DOCWACHT-01` **eine** Zeile war. Der Umzug legt für diesen Plan die eigene Zeile `SYS-PLANORDNUNG-01` an; danach sind es **66** Zeilen, davon **6** mit Owner `set-r-6` und **60** fremd/ownerlos. **Die Zahlen im Text bleiben unverändert stehen** — sie sind eine datierte Messung, und ihre Aussage („der Altbestand gehört fast vollständig nicht set-r-6") ändert sich um keinen Deut. Wer sie nachfährt, misst gegen den Stand vor dem Umzug. **Nicht nachgemessen, weil der Umzug reine Papier-Arbeit ist und keine Zelle fremder Zeilen anfasst.**

### 1.12 Was Hans lesen will, ist nur zur Hälfte rechenbar

Für W7 entscheidend, und im Brief nicht enthalten:

| | Zeilen |
|---|---|
| Detail-Zelle verlinkt einen **Bauplan** → „X von Y Wellen" ist **rechenbar** | **32 von 65** |
| verlinkt Papiere, aber keinen Bauplan | **24** |
| Detail-Zelle ohne jeden Link (`—`) | **9** |
| von den 32 verlinkten Bauplänen: tragen ≥3 Wellen-Marker (`✅🔜📋⏸`) | **30** (die zwei Ausreißer zeigen beide auf denselben archivierten Bauplan `_archive/BAUPLAN_SYS-SEC0_waechter-wirksam.md`) |

**Folge:** „X von Y Wellen" ist für **32 Zeilen (49 %)** aus dem verlinkten Bauplan ableitbar, für die anderen 33 nicht — dort gibt es keine Wellen, weil dort noch nichts geplant ist (Befund-Tickets, Ideen, kein Bau-Go). Die Zielform braucht deshalb **zwei Ausprägungen**, nicht eine (§3, W7). Das ist im Bauplan entschieden und geht nicht an Hans.

---

## 2 · Der Wurzel-Befund — warum der Plan zuwächst

**Die Lesart aus dem Auftrag war: es fehlen zwei Orte.** Belege haben keinen Platz außer der Stand-Zelle, und Erledigtes hat keinen Weg hinaus außer Handarbeit. **Ich habe beide Hälften geprüft. Die zweite trägt vollständig. Die erste trägt nicht — und das ändert, was gebaut werden muss.**

### 2.1 Erledigtes: die Lesart trägt, wörtlich

Belegt in §1.9: kein Code entfernt je eine Planzeile; die Buchhaltung stempelt und hört auf; `check_f6` liest die erledigten Tickets und meldet trotzdem nichts über die Zeile; die Rettungs-Rechnung sieht ein Ticket nach dem ersten `erledigt`-Transport nie wieder.

**Die Lesart trägt — aber nach der Kontra-Prüfung mit einer Einschränkung, die sie schärfer macht statt schwächer.** *„Es gibt keinen Ausgang"* ist zu grob: es gibt einen, und er heißt Handbetrieb (§1.9a). Richtig ist: **es gibt keinen Ausgang im Werkzeug.** Der vorhandene Ausgang ist eine Kampagne, die ein Mensch startet — und zwischen zwei Kampagnen liegt die Halde elf Tage bei 22 Zeilen. **Der Maschinen-Ausgang fehlt genau dort, wo die Maschine ohnehin schon steht:** die Buchhaltung hat archiviert, den Eintrag geschrieben, gestempelt — und lässt die Zeile liegen, obwohl in diesem Lauf niemand mehr etwas zu entscheiden hat.

### 2.2 Belege: „es fehlt ein Ort" stimmt nicht — es fehlt ein **Sog**

**Der Ort existiert.** Die Spalte `Detail` führt seit der Hans-Anpassung vom 2026-08-04 **alle** zugehörigen Papiere (`REFERENZ_Ticketzeilen-Vertrag.md:15,33`). Der Plan sagt es in seinem eigenen Kopf: *„Begründungen gehören ins Detail-Doc der Zeile (Spalte `Detail`)"* (`RENOVATION_PLAN.md:14-15`). 56 von 65 Zeilen verlinken mindestens ein Papier. Es gibt also seit vier Wochen einen benannten, verlinkten, vorgeschriebenen Platz — **und die Zelle wächst trotzdem**.

**Woran es wirklich liegt — drei Gründe, jeder belegt:**

1. **Die Zeile ist die einzige Fläche, von der ein Set weiß, dass Hans sie liest.** Empirisch: **10 Stand-Zellen richten eine offene Frage direkt an Hans** (§1.4) — `SYS-MELDER-BEREICH-01` `:85` schreibt wörtlich *„🔴 **Hans:** Owner + D"*, `SYS-ZEIGERPFLEGE-01` `:81` *„🔴 **Bei Hans:** Wohnort · Regel-Doc-Halter · Anspruch · wer räumt"*. Das sind keine Standsmeldungen, das ist ein **Posteingang**. Eine Zelle, die als Posteingang benutzt wird, lässt sich nicht durch Kürzen leeren.
2. **Der Weg in die Zelle ist billiger als der Weg ins Papier.** Ein Halbsatz in die Zeile plus Einzeldatei-Publish (`reno_abschluss --files <plan>`, `RENOVATION.md:220`) ist ein Vorgang, der ohne Anspruch auskommt. Ein Absatz ins verlinkte Papier verlangt, dass das Papier existiert, dem eigenen Set gehört und nicht fremd gesperrt ist. Bei 9 Zeilen gibt es überhaupt kein Papier (§1.12).
3. **Nichts widerspricht.** Die 160er-Grenze prüft kein Programm (§1.3, null Treffer). Die 700er meldet und hält nichts an (§1.6). Die Zell-Disziplin aus `dokument_architektur.md:61` hat keinen Prüfer.

**Und die Fremd-Messung vom 17.08. sagt genau das:** *„Die Ticketzeile wird als Beleg-Ablage benutzt."* — drei von drei gekürzten Zeilen waren binnen 24 Stunden wieder über der Grenze, nach **2h49**, **5h15** und **21h** (`BAUPLAN_SYS-DOCARCHIV-01.md:1870-1877`, `set-r`, Welle `W-PLANZEILEN-2`, 96 Commits einzeln nachgezählt). **Die Selbst-Einschränkung dieses Befunds gehört mit:** *„drei der vier gemessenen Zuwächse stammen von `set-r-6`. Die Messung belegt damit **keine** Set-Eigenschaft"* (`:1876`). Der Befund trägt „Kürzen hält nicht"; er trägt **nicht** „ein Set ist schuld".

### 2.3 Mein Urteil, in einem Satz

> **Der Plan wächst zu, weil die Ticketzeile zwei Aufgaben trägt, die einander widersprechen — sie ist gleichzeitig Übersicht und Posteingang —, und weil es für die eine Aufgabe keinen Ausgang gibt.**

Daraus folgen die Bau-Etappen nicht als „Wächter aufstellen", sondern als **drei Griffe**:

* **Den Ausgang bauen** (W4/W6) — das Fehlende ergänzen. *Der zugehörige Melder (W5) ist nach der Kontra-Prüfung geparkt, §10.*
* **Der zweiten Aufgabe einen anderen Ort geben** (W7) — nicht kürzen, sondern **verlagern und den Rest ausrechnen statt tippen**. Eine gerechnete Zahl kann nicht als Ablage missbraucht werden; ein gekürzter Freitext schon, und genau das hat die Messung vom 17.08. gezeigt.
* **Die Ordnung rechnen statt behaupten** (W1/W2/W3) — der Vertrag beschreibt eine Sortierung, die niemand herstellt.

### 2.4 „Erledigt, aber Rest offen" — Hans hat den Fall schon entschieden

**Das ist nach der Kontra-Prüfung der Kern des Plans.** Beide Prüfer haben unabhängig denselben Einwand erhoben, und er trifft: die sieben `erledigt`-Zeilen im Plan sind **kein Altbestand, den jemand übersehen hat**, sondern das Ergebnis einer dokumentierten Einzelfall-Entscheidung vom **2026-08-28** — demselben Tag, an dem 16 andere Zeilen gezogen wurden. Der Archiv-Eintrag schreibt es aus:

> *„**Sieben von 23 bleiben stehen — jede trägt offene Arbeit ohne anderes Zuhause.** Eine Zeile zu Unrecht zu ziehen ist teurer, als eine zu viel stehen zu lassen."* — `RENOVATION_ARCHIV.md:34`

**Die Entscheidung war richtig. Falsch ist nur das Wort in der Zelle.** Das ist die ganze Korrektur, und sie kommt aus Hans' eigener Vorgabe vom 2026-08-28, wörtlich:

> *„Erledigt gehört ohne Ausrede ins Archiv. Wenn dort noch etwas geparkt ist, dann ist es geparkt und wenn dort Infos drin sind, werden diese in Referenzen überführt und es dann archiviert."*

**Das ist ein Dreisatz, und er beantwortet den Fall vollständig:**

| Der Rest ist … | dann ist das Ticket … | und der Weg lautet |
|---|---|---|
| **Arbeit** | **nicht erledigt** | `geparkt` mit Auslöser — oder der Rest bekommt ein eigenes Zuhause (Ticket/Welle) und das Ticket wird erledigt |
| **Wissen** | erledigt, sobald das Wissen gerettet ist | Wissen in ein `REFERENZ_*.md` überführen, **dann** archivieren |
| **kein Rest** | erledigt | sofort ins Archiv |

**Die Antwort auf Prüfer 2 („der Plan braucht eine sauberere Zustandslogik") lautet damit: es braucht keinen neuen Zustand** — *und er hält auch nach dem Plan-Gegencheck, aber nur für die sieben Zeilen dieses Abschnitts; für zwei weitere Tickets reicht er nicht, siehe §2.4b.* „Erledigt mit offenem Rest" ist nach Hans' Regel schlicht **kein erledigtes Ticket**. Der Zustand, den die sieben Zeilen heute abbilden, ist ein **de-facto-Park ohne Park-Etikett** — und der Vertrag hat für ihn längst ein Feld. **Die sieben sind sieben falsch etikettierte Zeilen, keine Ausnahme, die ein Tor umgehen müsste.**

**Und das ist der Grund, warum die Korrektur nichts von der Entscheidung des 28.08. wegnimmt:** kein einziges der sieben Tickets wird gezogen. Sie bleiben **alle** im aktiven Plan — genau dort, wo sie hingehören, sichtbar mit ihrer Restarbeit. Was sich ändert, ist ein Wort in Spalte 6 und ein Auslöser-Halbsatz in Spalte 7. **Damit fällt zugleich das Weg-B-Problem weg**, an dem W6 in der ersten Fassung gescheitert wäre: drei der sieben haben gar keinen Archiv-Eintrag (§2.4a) — sie werden aber auch nicht archiviert, also kann nichts spurlos werden.

### 2.4a Die sieben, jede einzeln gegen den Dreisatz

Gelesen aus `RENOVATION_ARCHIV.md:35-41` (dort steht je Ticket der Grund) plus der Prüfung, ob ein **eigener Archiv-Eintrag** existiert — nachgemessen, weil Weg B daran hängt:

| # | Ticket (Owner) | Der Rest, wörtlich aus dem Archiv-Eintrag | Sorte | Archiv-Eintrag? | Weg nach dem Dreisatz |
|---|---|---|---|---|---|
| 1 | `SYS-PRUEFER-ROLLE-01` (set-r) | *„offen: Vorlage `task: false` — PROT 2026-08-11 §3"*, kein Nachfolge-Ticket | **Arbeit** | ja (`:96`) | **`geparkt`** + Auslöser *„sobald die Prüfer-Vorlage angefasst wird"* — **oder** der Rest bekommt ein eigenes Ticket, dann `erledigt`. Owner ist fremd → **Wahl gehört dem Owner**, nicht set-r-6 |
| 2 | `SYS-SCHEMA-PUBLISH-01` (set-r-2) | *„Offener Rest, ausdrücklich NICHT mit erledigt"*: `gate_vorflug` behandelt „Datei fehlt/leer" weiter als sauber — **Hans-Entscheid nötig**; unbesetzt | **Arbeit + eine Hans-Frage** | ja (`:379`) | **`geparkt`** + Auslöser *„Hans entscheidet das `gate_vorflug`-Verhalten"*. Das Ticket sagt seinen Auslöser schon selbst |
| 3 | `SYS-TESTLEICHEN-01` (set-r-5) | *„⚠ set-r-2: eure `W6-KRIT`-Zählfolge ist damit offen"* — ein Auftrag an ein **anderes** Set ohne eigene Ticketzeile | **Arbeit, die einem Dritten gehört** | ja (`:141`) | **Der Rest gehört nicht hierher.** Sauber wäre: der Auftrag bekommt bei `set-r-2` ein Zuhause, dann ist dieses Ticket `erledigt`. Bis dahin **`geparkt`** + Auslöser *„sobald set-r-2 die Zählfolge aufnimmt"*. **Zwei fremde Sets betroffen → Entscheidung, nicht Handgriff** |
| 4 | `SYS-ROUTER-ROLLE-01` (set-r-8) | *„Offen bei Hans: D-Stufe"* | **weder Arbeit noch Wissen** | ja (`:195`) | **Meine Lesart: kein Rest.** Eine Dringlichkeitsstufe ordnet die *Baureihenfolge* eines offenen Tickets (`REFERENZ_Ticketzeilen-Vertrag.md:64-66`); an einem fertigen Ticket hat sie keinen Adressaten und stirbt mit der Zeile. Ehrlicher Weg: **`erledigt` und ziehen**. *Das ist eine Auslegung an fremdem Ticket — sie gehört vorgelegt, nicht ausgeführt* |
| 5 | `SYS-AKTENMAENGEL-01` (set-r-4) | unbehobener Nebenbefund (C): der Zustand von `SYS-08-B` lautet in Plan-Zelle und Konzept-Kopf unterschiedlich. **„Ohne Owner — und ohne Archiv-Eintrag, die Zeile bliebe sonst spurlos"** | **Arbeit** | **nein** | **`geparkt`** + Auslöser *„sobald `SYS-08-B` angefasst wird"*. **Ziehen ist ohnehin ausgeschlossen** — ohne Archiv-Eintrag verstieße es gegen Weg B |
| 6 | `SYS-KERNEL-SCHLANK-01` (set-r) | Abnahme *„1 GO / 1 ohne Urteil"*, halbe Abnahme. **Ohne Archiv-Eintrag** | **Wissen** (ein Abnahme-Vorbehalt, kein To-Do) | **nein** | **Zweiter Zweig des Dreisatzes:** der Vorbehalt wird festgehalten — als Satz im Archiv-Eintrag, den es noch zu schreiben gilt —, **dann** `erledigt` und ziehen. **Reihenfolge zwingend: erst der Eintrag, dann die Zeile** |
| 7 | `SYS-SKILL-SKRIPT-01` (set-r-1) | mindestens **drei ungelöste** Punkte ohne Zuhause, namentlich der **Reno-Blindfleck in `rehydrate-index`** (`session_briefing.py:1373-1376`, belegter Effekt, reproduziert mit `--set-id set-r-1`), dazu Punkt 11 und 13. **Ohne Archiv-Eintrag** | **Arbeit mit belegtem Effekt** | **nein** | **`geparkt`** + Auslöser — **und** der Blindfleck gehört als eigenes Ticket in den Plan, nicht in eine Fußnote eines abgeschlossenen. Fremdes Set → **Vorlage** |

**Die Bilanz des Dreisatzes:** **fünf** der sieben sind *Arbeit* → sie bleiben im Plan, mit dem Etikett `geparkt` und einem Auslöser. **Eine** ist *Wissen* (Nr. 6) → Vorbehalt sichern, dann archivieren. **Eine** ist nach meiner Lesart *kein Rest* (Nr. 4) → archivieren, und die D-Frage stirbt mit der Zeile. **Keine einzige** wird gezogen, ohne dass ihr Rest vorher ein Zuhause hat.

**Wo der Weg nicht gangbar ist — ausdrücklich benannt statt erzwungen:**

* **Nr. 1, 3, 4, 7 gehören fremden Sets** (`set-r`, `set-r-5`, `set-r-8`, `set-r-1`). Ob der Rest ein eigenes Ticket bekommt oder das Ticket geparkt wird, ist eine **Sachentscheidung über fremde Arbeit** — genau das, was `SYS-ZEIGERPFLEGE-01` §3 Fall 6 der Reno-Fassung verbietet. **Die Hans-Befugnis vom 28.08. deckt sie nicht**: sie gilt wörtlich für *„fremde Tickets **umziehen**, wenn diese **erledigt** sind"* — und nach dem Dreisatz sind genau diese nicht erledigt. **Das ist der Kern der offenen Frage 1 in §12 (dort Fall `1e`).**
* **Nr. 3** braucht zusätzlich eine Zusage von `set-r-2` (der Auftrag gehört dorthin) — ein drittes Set, das niemand hier verpflichten kann.
* **Nr. 6** braucht einen Archiv-Eintrag, den es noch nicht gibt. Ihn zu schreiben ist Arbeit am fremden Ticket (Owner `set-r`), nicht am Plan.
* **Nur Nr. 5** ist ownerlos (`—` in der Plan-Zelle, so auch im Archiv vermerkt) und damit ohne fremdes Revier — sie ist die einzige der sieben, bei der set-r-6 ohne neue Befugnis handeln könnte.

**Das Ergebnis ist unbequemer als die erste Fassung und ehrlicher:** von den sieben ist **eine** ohne weitere Entscheidung anfassbar. Die anderen sechs sind **Vorlage**, nicht Handgriff.

### 2.4b Der vierte Fall — fertig, kein Rest, und trotzdem nicht archivierbar

**Nachgetragen nach dem Plan-Gegencheck (Einwand 3).** Der Dreisatz oben deckt die sieben Zeilen aus §2.4a, aber er deckt **zwei andere Tickets nicht**, die dieser Plan selbst als *fertig-aber-offengehalten* führt (§1.10):

| Ticket | Zustand | warum nicht archivierbar, wörtlich | Fundstelle |
|---|---|---|---|
| `SYS-KOPFBILANZ-01` (set-r-2) | `offen` | *„Bewusst `offen` (Hans 2026-08-28): `erledigt` archiviert die Papiere, doch Zeile 98 zeigt für ihre Herkunft hierher — Verweis liefe ins Archiv."* Review 2026-09-09 | `RENOVATION_PLAN.md:83` |
| `SYS-CLAUDE-SCHREIB-01` (set-r-4) | `offen` | *„Voll-Archiv AUFGESCHOBEN — Ticket-Papiere noch lebend zitiert (u. a. fremd/gelockt: `BAUPLAN_SYS-DATEILISTE-01`, `test_dateiliste_e2`)."* | `RENOVATION_PLAN.md:33` |

**Die Bauarbeit ist bei beiden fertig und veröffentlicht. Was fehlt, ist keine Bau-Arbeit, sondern das Umbiegen fremder Verweise.**

**Meine Prüfung des Dreisatzes an diesem Fall — er trägt, aber nur zur Hälfte:**

* **Verweisbereinigung IST Arbeit.** Damit greift Weg 1: das Ticket ist nicht erledigt, es wird `geparkt` mit dem Auslöser *„sobald die zitierenden Papiere umgebogen sind"*. **Ein vierter Zustand ist dafür nicht nötig** — und wäre auch unerwünscht, weil Hans am selben Tag genau das beanstandet hat (*„hier werden wieder neue Begriffe erfunden"*). **Insofern hält meine Lesart aus §2.4: drei Wege, kein vierter Zustand.**
* **Aber der Auslöser hat keinen Adressaten.** Bei `SYS-CLAUDE-SCHREIB-01` gehören die zitierenden Papiere `set-r-2` bzw. sind ein Test (`test_dateiliste_e2`); bei `SYS-KOPFBILANZ-01` liegt der blockierende Verweis ebenfalls außerhalb des eigenen Tickets. **Niemand ist beauftragt, sie umzubiegen.** Ein Park, dessen Auslöser von einer Handlung abhängt, die niemandem gehört, ist nach der Park-Regel **kein gültiger Park** — sie verlangt einen Trigger, und *„sonst verwerfen"* (`agents/_kernel.md`). **Verwerfen wäre hier absurd:** die Arbeit ist gebaut, geprüft und auf `main`.

**Damit ist der Einwand des Prüfers zur Hälfte übernommen und zur Hälfte gehalten.** *Gehalten:* es braucht keinen vierten Zustand — Verweisbereinigung ist Arbeit, und die Zustandslogik bleibt bei drei Wegen. *Übernommen:* der Plan hat behauptet, die Logik sei damit vollständig; sie ist es nicht, weil ein gültiger Park einen erreichbaren Auslöser braucht und dieser hier keinen Eigentümer hat.

**Deshalb geht der Fall als eigene Frage an Hans (§12 Frage 7), statt hier entschieden zu werden.** Es ist kein Zustands-Problem, sondern ein Zuständigkeits-Problem — dieselbe Sorte wie Frage 1, und genau die, die dieser Plan nicht selbst entscheiden darf.

**Der Zusammenhang, ohne ihn in den Scope zu ziehen:** Es ist derselbe Defekt, den `SYS-DOCARCHIV-01` **W8** behandelt — *„Beim Archivieren bleiben Verweise **außerhalb** des Renovierungs-Ordners stehen — gemessen **22 Stück in 18 lebenden Regel-, Werkzeug- und Test-Dateien**"* (`BAUPLAN_SYS-DOCARCHIV-01.md:30`; Owner **set-r-6**, Zustand *📋 geplant, kein Bau-Go*, wartet auf eine Hans-Wegwahl). **W8 deckt den Fall nur teilweise:** es zielt auf Verweise *außerhalb* `docs/renovation/` — `test_dateiliste_e2` fiele darunter, `BAUPLAN_SYS-DATEILISTE-01` nicht. **Diese Welle nimmt W8 nicht auf und schlägt auch keine Kopplung vor** — das wäre eine Scope-Änderung ohne Hans-Entscheid. Sie nennt die Verbindung nur, weil Hans sie bei Frage 7 kennen muss.

**Was daraus ausdrücklich NICHT folgt: F2 zu einem Tor zu machen.** F2 misst das Symptom. Solange die Zelle Posteingang ist, produziert ein hartes F2 vierzehn blockierende Befunde auf fremden Zeilen, die niemand anfassen darf. Begründung ausgeschrieben in §4.

---

## 3 · Die Bau-Etappen

> Jede Etappe: Ziel · betroffene Dateien mit Pfad · was sich ändert · Erfolgsmessung · `notwendigkeit:`.
> **Reihenfolge-Regel für alle:** kein Schritt fasst eine fremde `Detail`- oder `Stand`-Zelle **inhaltlich** an, solange §12 Frage 1 offen ist. Wo eine Etappe das doch bräuchte, ist sie unten als **⚠ blockiert** markiert und endet dort.

### W1a — die Werkzeuge lernen „geparkt", ohne „ruht" zu verlernen · `notwendigkeit: muss`

**Ziel:** alle Leser des Zustands-Feldes akzeptieren `geparkt` **und** `ruht` als denselben Wert, bevor irgendein Datenbestand umgeschrieben wird.

**Warum zwingend und nicht bequem:** Das Zustands-Feld ist ein **Maschinen-Vertrag über Repo-Grenzen hinweg**. `_rettung_geschlossene_tickets` vergleicht die Ticketliste **auf `main`** gegen die **im set-r-Arbeitsbaum** (`reno_abschluss.py:1226-1231` für den analogen F6-Fall; Rettung `:519-540`). Es gibt mindestens elf Reno-Arbeitsordner (`set-r`, `set-r-1`…`set-r-10`), jeder mit einer eigenen Kopie des Plans. Wird zuerst der Datenbestand umgeschrieben, sieht jedes noch nicht nachgezogene Set einen unbekannten Zustandswert — F3 meldet, die Greifbarkeits-Rechnung stuft falsch ein, und im schlimmsten Fall verschwindet ein geparktes Ticket aus der Rettungs-Rechnung. **Leser zuerst, Daten danach** — die Reihenfolge ist nicht verhandelbar.

**Betroffene Dateien** (alle Fundstellen erhoben, keine geschätzt):

| Datei | Stellen | was dort steht |
|---|---|---|
| `scripts/reno_doc_check.py` | `:639` `F3_ZUSTAENDE = ("offen", "ruht", "erledigt")` · `:722` `if zustand.casefold() == "ruht"` · `:723-724` Befundtext · `:786` Kommentar F4 · `:921` `F5_RUHT = ("ruht", "erledigt")` · `:1010`, `:1016` Docstring F5 | Vokabel-Liste + zwei Vergleiche |
| `scripts/reno_orient.py` | `:680`, `:684` `GREIFBAR_RUHT = "ruht"` · `:706`, `:717` Docstring · `:802` `if zustand.get(tid) == "ruht":` · `:2609`, `:2621` Ausgabetexte | zweiter harter Vergleich |
| `scripts/reno_abschluss.py` | `:442` `_RETTUNG_OFFEN = ("offen", "ruht")` · `:523` Docstring | **die eine Tor-relevante Stelle** |
| Selbsttest-Fixtures in denselben Dateien | `reno_doc_check.py:2453,2461,2467-2473,2511-2512` · `reno_orient.py:3204,3211,3214,3342,3346,3365,3485,3487,3495,3528,3543` | 22 Stellen |
| `tests/test_dateiliste_e2.py` | `:11`, `:61`, `:64` | |
| `tests/test_zonen.py` | `:211`, `:316`, `:388` | |

**Was sich ändert:** eine benannte Auflösungs-Funktion (etwa `_zustand_kanonisch(wert)`), die `ruht` auf `geparkt` abbildet; alle Vergleiche gehen durch sie. `F3_ZUSTAENDE` wird `("offen", "geparkt", "erledigt")` **plus** eine getrennte Alt-Liste. **Genau eine** Auflösungsstelle — nicht drei Meinungen in drei Dateien, das ist derselbe Fehler, den der Vorgänger beim Tabellen-Leser schon einmal vermieden hat (`BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:109`).

**Erfolgsmessung:** ein Plan-Bestand mit gemischten Werten (`ruht` und `geparkt` nebeneinander) läuft durch F3 🟢, durch `reno_orient greifbarkeit` mit identischer Einstufung beider, und durch `_rettung_geschlossene_tickets` mit identischem Ergebnis. Selbsttests grün. **Kein Verhaltensunterschied bei reinem Alt-Bestand** — das ist die Abnahme.

#### W1a — gebaut am 2026-08-29 (Welle `W-PLANORDNUNG-1`)

**Wo die eine Auflösungsstelle liegt: `scripts/reno_orient.py`, direkt über `parse_tickets`** — `ZUSTAND_OFFEN`/`ZUSTAND_GEPARKT`/`ZUSTAND_ERLEDIGT` · `ZUSTAENDE_KANONISCH` · `ZUSTAND_ALTFORMEN = {"ruht": "geparkt"}` · `ZUSTAENDE_ERLAUBT` · `zustand_kanonisch(wert)`.

**Warum dort — am Bestand entschieden, nicht nach Geschmack:**

1. **`parse_tickets` ist der eine Ticket-Leser des Hauses.** Die Zustands-Zelle entsteht dort; die Vokabel, die sie deutet, gehört daneben. `reno_doc_check` holt den Leser über `_parse_tickets_fn()`, `reno_abschluss` über `from reno_orient import parse_tickets` (`:646`) — **die Vokabel wandert damit auf eine vorhandene Abhängigkeit, nicht auf eine neue.**
2. **Die Gegenrichtung wäre schlechter gewesen.** `reno_orient` holt `reno_doc_check` nur **fail-soft** (`_import_reno_doc_check` → `None`), und `greifbarkeit` hängt heute an gar nichts davon. Eine Vokabel in `reno_doc_check` hätte eine neue Kante in eine Kernfunktion gezogen — und bei einem `None` genau die zweite Meinung erzwungen, gegen die W1a gebaut ist.
3. **Zirkulär wird nichts.** Keines der drei Module importiert eines der anderen im Modulkörper; alle drei Griffe sind lazy und innerhalb von Funktionen. `reno_abschluss` und `reno_orient` hängen nur in einer Richtung (`abschluss` → `orient`).

**Die drei Vergleiche laufen jetzt über die Vokabel** (`scripts/reno_doc_check.py` F3 + F5 · `scripts/reno_orient.py` `greifbarkeit` Schritt 4 · `scripts/reno_abschluss.py` `_rettung_geschlossene_tickets`). Die Listen im Code sind **kanonisch** geschrieben (`_RETTUNG_OFFEN = ("offen", "geparkt")`, `F5_OHNE_ZONE = ("geparkt", "erledigt")`) — die Altform steht nur noch an der einen Stelle.

**Keine stillen Grenzen — was hier festgelegt wurde, mit Wert, Quelle und Folge:**

| Festlegung | Wert | Quelle | Folge |
|---|---|---|---|
| Was passiert, wenn `reno_orient` die Vokabel nicht trägt (Fassung älter als W1a) | F3 und F5 geben **`skip`** mit Grund zurück — kein Befund, kein Grün | die eigene Lesart des Moduls bei fehlendem `_roh` in F2: *„nicht messbar, nicht geraten"* (`reno_doc_check.py` check_f2) | ein alter Leser urteilt **nicht** über ein Wort, das er nicht kennt. Praktisch unerreichbar: F2–F6 kommen ohne `reno_orient` gar nicht an Tickets, und beide Dateien reisen im selben Manifest |
| Was passiert, wenn `reno_abschluss` die Vokabel nicht laden kann | **ImportError fliegt nach oben**, kein Transport | gleiche Lesart wie der `parse_tickets`-Import zwei Ebenen darüber (`reno_abschluss.py:646`, dort wörtlich begründet) | am Tor gilt fail-closed: ohne auflösbare Vokabel ist *„kein Ticket geschlossen"* keine Aussage |
| Ob `zustand_kanonisch` Fettschrift/Emoji mitwäscht | **nein** — nur `strip` + `casefold` | die drei Aufrufer haben bereits je eine eigene Vorbehandlung (`reno_abschluss._rettung_zustand` schält Markdown, die anderen nicht) | W1a ändert die **Vokabel**, nicht die **Strenge**: `**ruht**` bleibt für F3 ein Defekt wie vorher |
| Ob der Anzeige-Wert `GREIFBAR_RUHT = "ruht"` schon jetzt umbenannt wird | **nein** | die Abnahme von W1a lautet *„kein Verhaltensunterschied bei reinem Alt-Bestand"* | die Umbenennung gehört zu W1b (dort Erfolgsmessung: *„`reno_orient` gibt `geparkt` aus"*) |

**Gemessen vorher/nachher** (identisch, wie die Abnahme verlangt): `python scripts/reno_doc_check.py` → exit 0, **70 objektive Befunde** (A=0 · B=0 · C=70 · D=0 · H=0), F2 13 · F3 0 · F4 5 · F5 1 · F6 0 — **Zeichen für Zeichen dieselbe Ausgabe wie vor dem Bau.** Selbsttests: `reno_doc_check --selftest` 🟢 (132 Prüfsätze, +8) · `reno_abschluss selftest` 🟢 (137, +4) · `reno_orient selftest` 133 grün (+10), unverändert 2 rot — **beide rot schon vor dem Bau** und nicht von W1a: die zwei `parse_tickets`-Goldens tragen das Feld `zone` nicht, das `SYS-ZONEN-01` eingeführt hat (Nebenbefund, §9). Pytest über die 26 berührenden Test-Dateien: **783 grün / 4 rot / 1 übersprungen — dieselben vier wie vorher.**

**Keine Testdatei angefasst.** Die vorhandenen `ruht`-Tests (`tests/test_dateiliste_e2.py:61-64`, `tests/test_zonen.py:211,316,388`) bleiben grün, ohne geändert zu werden — genau das ist der Beweis, dass `ruht` seine Gültigkeit nicht verloren hat. Die neuen `geparkt`-Prüfsätze liegen in den Selbsttests der drei berührten Module, je einer pro Leser plus je einer, der **beide Wörter im selben Lauf** durchschiebt und auf identische Einstufung prüft.

### W1b — Datenbestand und Verträge umschreiben · `notwendigkeit: muss`

**Ziel:** im Plan und in den Verträgen steht nur noch `geparkt`.

**Betroffene Dateien:**

* `docs/renovation/RENOVATION_PLAN.md` — 15 Zellen der Spalte `Zustand`. **Das ist kein Fall von Zeigerpflege Fall 6:** eine Vokabel-Migration nach entschiedener Regel ändert nicht die **Aussage** der Zelle (das Ticket ruht/ist geparkt — dasselbe Ticket, derselbe Sachverhalt), sondern nur ihre Schreibweise. **Diese Auslegung ist meine, nicht Hans'** — sie steht in §12 Frage 1 als Teilfrage mit auf der Vorlage, weil sie sonst dieselbe Sperre trifft.
* `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md` — `:17` (Zone leer bei ruht/erledigt) · `:18` (Spalten-Definition) · `:27` (Sortierregel) · **`:80`** (die Definition selbst) · `:93` (Stand-Lesevertrag) · `:134` (Zonen-Leer-Regel) · `:238`, `:239` (Deckungstabelle E2c).
* `docs/renovation/referenz/REFERENZ_Doc-Vorlagen.md` — `:47`, `:181`, `:189`, `:191`.

**Was sich am Vertragstext ändert — inhaltlich, nicht nur das Wort.** Die Definition `:80` lautet heute *„`ruht` — bewusst geparkt · verlangt zusätzlich ein Review-Datum"*. Sie wird zu: *„`geparkt` — bewusst zurückgestellt · verlangt zusätzlich ein **Review-Datum** und einen **Auslöser** im Feld `Stand`"* (der Auslöser kommt aus W3). Und: die Deckungstabelle `:238-239` hält fest, dass `ruht` die Altform ist und die Werkzeuge sie weiterhin lesen.

**Erfolgsmessung:** `grep -c "ruht" docs/renovation/RENOVATION_PLAN.md` in der Spalte Zustand = 0; F3 🟢 mit 65 Tickets; die zwei Verträge nennen `ruht` nur noch als benannte Altform; `reno_orient` gibt `geparkt` aus.

**⚠ Abhängigkeit:** darf erst nach W1a **und erst nach einem Transport von W1a auf `main`** laufen, sonst greift genau das Problem, gegen das W1a gebaut wird.

#### W1b — gebaut am 2026-08-29 (Welle `W-PLANORDNUNG-1`)

> **⚠ TRANSPORT-AUFLAGE, bindend — zwei Veröffentlichungen, nicht eine.** Diese Welle trägt W1a **und** W1b, aber sie dürfen **nicht in einem Zug** nach `main`. Grund, am Code: `reno_doc_check` liest den Plan **von `main`** (`_read_plan_for_check_f` → `main_read`), nicht aus dem eigenen Arbeitsbaum. Ein Reno-Set, das seine Skripte noch nicht nachgezogen hat, läse also ab dem Publish **neue Daten mit altem Leser** — F3 meldete 15-mal *„Zustand `geparkt` ist keines von …"*, und schlimmer: das alte `_RETTUNG_OFFEN = ("offen", "ruht")` zählte ein auf `main` geparktes, im Arbeitsbaum erledigtes Ticket **nicht** mehr als geschlossen. Es verschwände lautlos aus der Rettungs-Rechnung — genau der Schaden, gegen den W1a gebaut ist. **Reihenfolge: erst die drei Skripte (Commit W1a) veröffentlichen, dann Plan + Vertrag (Commit W1b).** Das ist keine Empfehlung, das ist die Abnahmebedingung von W1a.

**Was geschrieben wurde:**

* **`docs/renovation/RENOVATION_PLAN.md` — die 15 Zustands-Zellen, sonst kein Zeichen.** Belegt statt behauptet: `git diff --word-diff=porcelain` über die Datei liefert **genau 15 × `-ruht` und 15 × `+geparkt`**, sonst nichts. Handgriff **1b** nach Hans-Entscheid vom 2026-08-28 (Weg B+); 14 der 15 Zeilen gehören fremden Sets, keine Stand-, Detail- oder Owner-Zelle wurde angefasst.
* **`docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md`** — `geparkt` ist Kanon (Spalten-Tabelle · Sortierregel · Zustands-Definition · Stand-Lesevertrag · Zonen-Leer-Regel · Deckungstabelle E2c), `ruht` steht als **benannte Altform mit Umstellungsdatum 2026-08-29**. Die alte Definition *„`ruht` — bewusst geparkt"* ist zur Definition von `geparkt` geworden; sie war ohnehin eine Gleichsetzung, keine Abgrenzung.
* **`scripts/reno_orient.py`** — der **Anzeige-Wert** heißt jetzt `geparkt` (`GREIFBAR_GEPARKT`), damit `reno_orient` das ausgibt, was W1b als Erfolgsmessung verlangt. Der alte Name `GREIFBAR_RUHT` bleibt als **Alias auf denselben Wert** stehen: ein Wert, zwei Namen — nicht zwei Werte.

**Wer den Vertrag liest — vor dem Anfassen erhoben** (`grep -rn "Ticketzeilen-Vertrag"`): **kein Programm** liest ihn als Datei; die einzige Code-Erwähnung ist ein Kommentar (`scripts/reno_doc_halter.py:283`) und zwei Test-Erwähnungen (`tests/test_docarchiv_halter.py:587` als Pfad-Fixture, `tests/test_zonen.py:129` als Begründungstext) — alle drei ohne Vokabel-Bezug. **Die Vokabel selbst ist der Maschinen-Vertrag, und ihre drei Leser sind die drei Skripte aus W1a.** Auf Papier-Ebene zeigen 24 lebende Docs auf den Vertrag; sie zitieren ihn, sie parsen ihn nicht.

**Keine stillen Grenzen — was hier festgelegt wurde:**

| Festlegung | Wert | Quelle | Folge |
|---|---|---|---|
| Die Auslöser-Pflicht wird in dieser Welle **nicht** in den Vertrag geschrieben | zurückgestellt auf W3 | Hans-Entscheid §12 Frage 2 (Tor kommt), Bauplan W3 | stünde sie heute drin, verletzten sie **8 von 15** Park-Zeilen sofort, und kein Werkzeug prüfte sie — eine Pflicht ohne Griff. Der Vertrag sagt das an der Stelle ausdrücklich |
| `SYS-BENCH-01` überschreitet nach der Migration die 700er-Zeilengrenze | **698 → 701 Zeichen**, ein **neuer F2-Befund** (13 → 14) | `REFERENZ_Ticketzeilen-Vertrag.md:23-25`; gemessen 2026-08-29 | **gemeldet, nicht versteckt.** Die Zeile gehört `set-r-3`, ihre Stand-Zelle misst 247 Zeichen — sie unter 700 zu bringen hieße **kürzen**, also Handgriff **1d**, den Hans verboten hat. Es ist exakt der Fall, den Hans mit Frage 3 entschieden hat: *„eine Spaltenerweiterung erzeugt schlagartig Befunde, die niemand verursacht hat"* — hier drei Zeichen Vokabel statt einer Spalte. Löst sich mit der Zell-Grenze (W7) auf; bis dahin steht der Befund und wird nicht wegdefiniert |
| Der Alt-Name `GREIFBAR_RUHT` wird **nicht** gelöscht | bleibt als Alias | kein Aufrufer außerhalb `reno_orient` benutzt ihn (erhoben) | ein Arbeitsbaum, der die Datei noch nicht nachgezogen hat, scheitert nicht am **Namen**; der **Wert** ist überall `geparkt` |

**Gemessen vorher/nachher:** `python scripts/reno_doc_check.py` → exit 0 · **70 objektive Befunde unverändert** (A=0 · B=0 · C=70 · D=0 · H=0) · **F2 13 → 14** (der eine oben) · F3 **0**, unverändert 🟢 mit 67 Tickets · F4 5 · F5 1 · F6 0 — alle unverändert. `grep` über die Zustands-Spalte: **0 × `ruht`**. Selbsttests: `reno_doc_check --selftest` 🟢 (132) · `reno_abschluss selftest` 🟢 (137) · `reno_orient selftest` 134 grün (+1), unverändert 2 rot (Nebenbefund 7, vorbestehend). Pytest über die 26 berührenden Dateien: **782 grün / 5 rot / 1 übersprungen** — die vier bekannten plus `test_docarchiv_altpfad::test_3`, dessen Vorbestehen **kontrolliert belegt** ist (Nebenbefund 8).

**Keine Testdatei angefasst.**

### W2 — Sortierung: gerechnet, mit einem Tor · `notwendigkeit: muss`

**Ziel:** die Tabelle steht in der Reihenfolge, die der Vertrag behauptet, und bleibt darin.

**Die Frage aus dem Auftrag — gerechnet oder von Hand? Antwort: gerechnet, und zwar von einem Verb, das an einem Moment hängt, den es schon gibt.**

* **Von Hand scheidet aus.** Nicht wegen des Aufwands, sondern weil die Reihenfolge bei **jedem Anfügen** zerfällt: eine neue Zeile wird ans Ende geschrieben, und ihr richtiger Platz hängt von zwei Feldern ab, die der Schreiber nicht überblickt. Genau das ist passiert — ab Zeile 77 ist die Tabelle Anfüge-Chronologie (§1.2).
* **Gerechnet, ohne mit dem Grundsatz zu kollidieren.** Der Vertrag sagt: *„In der Tabelle steht nur, was ein Mensch entscheiden muss. Alles Ableitbare wird gerechnet und nirgends getippt."* (`REFERENZ_Ticketzeilen-Vertrag.md:41-42`). Die **Reihenfolge** ist ableitbar aus `(Zustand, D, ID)` — drei Feldern, die der Mensch ohnehin tippt. Sie wird also gerade **nicht** gespeichert, sondern hergestellt. Der Unterschied zum verworfenen Konfliktgruppen-Block ist scharf: **jener wollte eine abgeleitete Aussage als neuen Inhalt in die Datei schreiben; hier wird kein Inhalt erzeugt, nur die Reihenfolge vorhandener Zeilen hergestellt.** Die Datei behauptet diese Reihenfolge bereits (`RENOVATION_PLAN.md:18`) — die Ableitung ist längst gespeichert, sie ist nur falsch.

**Was gebaut wird:**

1. **Ein Verb** `python scripts/reno_doc_check.py --plan-sortieren` (Ort zur Diskussion in der Bauphase — `reno_doc_check` liest den Plan bereits und trägt den Tabellen-Leser). Es liest den Block zwischen `<!-- reno:tickets -->` und dem Tabellen-Ende, sortiert die **Zeilen als Ganzes** (byte-identisch, keine Zelle wird angefasst) nach dem Schlüssel und schreibt sie zurück. Nichts außerhalb des Blocks wird berührt.
2. **Der Schlüssel, ausgeschrieben** — Hans' Vorgabe, ohne `aktiv`:
   * **Stufe 1 — Zustand:** `offen` (0) · `geparkt` (1) · `erledigt` (2, existiert nach W4/W6 nicht mehr, bleibt als Notnagel definiert)
   * **Stufe 2 — Dringlichkeit:** `D1` (1) · `D2` (2) · `D3` (3) · alles andere inkl. `?` (9, ans Ende seiner Gruppe)
   * **Stufe 3 — ID**, alphabetisch aufsteigend (`str.casefold`, damit `W-NEU-6` und `SYS-…` deterministisch fallen)
3. **Ein Tor** — eine neue Prüfung (Arbeitsname **F7**) meldet **exit-relevant**, wenn der Plan nicht in dieser Reihenfolge steht, und wird in die Tor-Summe `reno_doc_check.py:2827` aufgenommen. Begründung und Falsch-Alarm-Behandlung: §4.

**Betroffene Dateien:** `scripts/reno_doc_check.py` (Verb + F7 + Tor-Summe `:2827`) · `docs/renovation/RENOVATION_PLAN.md` (einmalige Sortierung) · `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md:27-28` (der Schlüssel wird von Prosa zu Spezifikation, inklusive `?`-Behandlung) · Selbsttests in `reno_doc_check.py`.

**Erfolgsmessung:** nach dem Lauf **0 Inversionen** (heute 518), **0 D-Stufen-Brüche** (heute 6), alle 8 Gruppen intern alphabetisch (heute 1); die sechs D1 stehen auf Rang 1–6; `--plan-sortieren` zweimal hintereinander erzeugt beim zweiten Lauf einen leeren Diff (Idempotenz); F7 exit 2 auf einer künstlich vertauschten Datei, exit 0 danach.

**Bau-Fallstrick, benannt:** die Sortierung verschiebt **fremde Zeilen**. Sie ändert kein Zeichen in ihnen. Ob eine byte-identische Verschiebung unter die Zeigerpflege-Sperre fällt, ist meine Auslegung (nein — Fall 6 spricht von *„nachziehen"*, also inhaltlich ändern) und steht in §12 Frage 1 mit auf der Vorlage. **Falls Hans sie verneint, ist W2 blockiert wie W6.**

#### W2 — gebaut am 2026-09-01 (Welle `W-PLANORDNUNG-W2W3`)

**Sortier-Richtung Zustand zuerst — Hans-Entscheid 2026-09-01.** Der Schlüssel `(Zustand, D, ID)` ist bestätigt; Vertrag `REFERENZ_Ticketzeilen-Vertrag.md:27-28` und Kopf `RENOVATION_PLAN.md:18` sagten wörtlich „nach **Dringlichkeit**, D1 zuerst" (Gegenrichtung) und wurden **umformuliert** (Richtungs-Änderung, nicht bloße Schärfung).

**Was gebaut wurde — vier `muss`-Etappen, alle in `reno_doc_check.py`, plus zwei Doku:**
* **W2-a Verb** `--plan-sortieren`: `_plan_sortieren_text` + `_plan_sortieren_datei` (byte-identisch über `parse_tickets` `_zeile`→Rohtext-Index, idempotent, nur innerhalb zusammenhängender Datenzeilen-Läufe).
* **W2-b Tor F7** `check_f7`: manifest-scoped in `run()` (greift nur, wenn `RENOVATION_PLAN.md ∈ args.files`), zählt **hart** in die Tor-Summe (`objektiv`-Zeile, heute `reno_doc_check.py`-Gate-Handler; der Kommentar „F/F2/F3/G zählen NICHT mit" ist um „F7 zählt MIT" ergänzt).
* **Gemeinsamer Schlüssel** `_sortier_schluessel`: EINE Funktion für Verb UND Tor, damit sie nie auseinanderlaufen. Zustand-Rang aus `ZUSTAENDE_KANONISCH` (Altform `ruht`→`geparkt`), D-Rang D1<D2<D3<9, ID `casefold`.
* **W2-c Einmal-Sortierung** auf `RENOVATION_PLAN.md`: **1031 Inversionen → 0** (die „518" der Alt-Fassung war gegen einen anderen Schlüssel gemessen), 29 Adjazenz-Brüche → 0, 7 D-Stufen-Brüche → 0. Pure Umordnung belegt: identische Zeilen-Menge vor/nach (kein Zeichen geändert).
* **W2-d Vertrag+Kopf** auf „Zustand zuerst" umgeschrieben (`:27-28` + `RENOVATION_PLAN.md:18`).

**Selbsttests grün:** `reno_doc_check.py --selftest` (Schlüssel-Rangfolge, F7 sortiert/unsortiert/None, Verb-Idempotenz + byte-identisch). Idempotenz am echten Plan verifiziert (zweiter Lauf 0 Zeilen bewegt).

### W3 — Auslöser-Pflicht bei `geparkt` · `notwendigkeit: muss`

**Ziel:** eine Zeile, die **neu** auf `geparkt` gesetzt wird, trägt einen benannten Auslöser — sonst kommt sie nicht durch die Veröffentlichung.

**Warum das trägt: der Kontrollfall steht schon in derselben Zelle** (§1.8). Review-Datum bewacht → 15/15. Auslöser unbewacht → 7/15. Und ein zweiter Kontrollfall in derselben Datei: das `D1:`-Belegpräfix, bewacht seit B3b → **6/6**.

**Form, ausdrücklich nur formal geprüft:** die Stand-Zelle eines `geparkt`-Tickets muss zusätzlich zum `Review JJJJ-MM-TT` die Zeichenfolge `Auslöser:` (alternativ `Trigger:` als Altform) gefolgt von mindestens einem Wort tragen. **Kein Inhalts-Urteil.** Der Code hat den Präzedenzfall und schreibt seine Grenze selbst hin: *„Bewusst nur FORMAL geprüft"* (`reno_doc_check.py:644-645`, zum `D1:`-Präfix). Dasselbe Muster, dieselbe Grenze.

**Betroffene Dateien:** `scripts/reno_doc_check.py` — `_f3_maengel` `:707-729` (neue Prüfung), Regex neben `_F3_REVIEW_RE` `:643`, Tor-Anschluss; `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md:80` (die Pflicht in die Definition); Selbsttests.

**Tor oder Melder: Tor, aber eng geschnitten.** Es feuert **nur**, wenn der Zustand einer Zeile **in diesem Publish** neu auf `geparkt` wechselt — verglichen wird der Wert im Arbeitsbaum gegen den auf `main`. Diese Vergleichs-Mechanik existiert bereits (`reno_abschluss.py:519-540` liest beide Listen). Alte Park-Zeilen ohne Auslöser lösen **nichts** aus; sie sind Sache von W6. **Damit entsteht keine Schuld, für die es keinen zulässigen Griff gibt** — die Kern-Sorge aus `KONZEPT_SYS-PLANORDNUNG-01.md` §2.6 *(bis zum Umzug am 2026-08-28: `KONZEPT_SYS-DOCWACHT-01.md:210`)*. Falsch-Alarm-Risiko und Entschärfung: §4.

**Erfolgsmessung:** eine Testzeile, die von `offen` auf `geparkt` wechselt und keinen Auslöser trägt → exit 2; mit Auslöser → exit 0; eine Zeile, die auf `main` schon `geparkt` war und keinen Auslöser hat → **exit 0** (unberührt). Nach W6: alle 15 Park-Zeilen tragen einen Auslöser.

#### W3-b — gebaut am 2026-09-01 (Welle `W-PLANORDNUNG-W2W3`); W3-c geparkt

**Was gebaut wurde:**
* **W3-a Auslöser-Regex** `_AUSLOESER_RE` + `_ausloeser_fehlt(stand)` in `reno_doc_check.py`, direkt neben `_F3_REVIEW_RE`. Zwei Härtungen aus dem Plan-Gegencheck: (R1) ein **echtes Wort** als Wert verlangt (`Auslöser: —`/`Auslöser: .` gelten als fehlend), (R2) Markdown-Auszeichnung um Label UND Wert toleriert (`**Trigger:**`, `*Auslöser:*`). Reine Formprüfung, kein Zustands-/main-Wissen.
* **W3-b Neu-geparkt-Tor** `_neu_geparkt_ohne_ausloeser(tickets_main, tickets_setr)` in `reno_abschluss.py`, eingehängt **innerhalb `_rettung_tor` direkt nach der `_rettung_geschlossene_tickets`-Zeile** (dort liegen beide Listen main+Arbeitsbaum vor). Trifft nur, wenn eine ID im Arbeitsbaum kanonisch `geparkt` ist UND auf `main` nicht — **Altbestand bleibt unberührt**. STOP über `_rettung_tor`s `return 2`, überstimmbar über das bestehende **`--rettung-override`** (kein neues Flag; Override schreibt eine eigene Notice `neu-geparkt-override`). Import von `_ausloeser_fehlt` aus `reno_doc_check` (Ein-Werkzeug, kein zweiter Regex).
* **Minimale Vertrags-Ehrlichkeit** an `REFERENZ_Ticketzeilen-Vertrag.md:95-99` (`muss`, aus W3-c gezogen): das enge Publish-Tor prüft ab jetzt neu Geparkte; volle Aufnahme in die `geparkt`-Definition folgt mit W3-c/W6.

**Verworfen (Kontra 2026-09-01):** die advisory-Zeile in `_f3_maengel` — war `kann`, bei hartem W3-b-Tor kein notwendiger Bauteil, **nicht gebaut**.

**Geparkt: W3-c** (Vertrags-Volltext in die `geparkt`-Definition `:80`). *Trigger:* W6 gebaut (misst den exakten Altbestand und zieht ihn mit Auslösern nach). *Park-Artefakt:* diese Welle-Zeile im Bauplan. Grund: vor W6 verletzten die noch auslöser-losen Altzeilen eine frisch im Vertrag stehende Pflicht.

**Selbsttests grün:** `reno_doc_check.py --selftest` (`_ausloeser_fehlt`: die sechs Pflicht-Fälle inkl. Markdown-fett/kursiv) · `reno_abschluss.py selftest` (`_neu_geparkt_ohne_ausloeser`: neu-ohne-Auslöser getroffen, mit Auslöser/schon-geparkt/`ruht`-auf-main unberührt).

### W4 — der fehlende Schritt „Zeile ziehen" · `notwendigkeit: muss`

> **⚠ BLOCKIERT — vom Bau-Go des 2026-08-28 nicht gedeckt.** Hans hat die sieben Fragen aus §12 entschieden; die **Abtretung von W4 an `set-r-7`** (`SYS-ABSCHLUSS-DIRIGENT-01`, unter `SYS-ANSPRUCH-01`) war keine davon und liegt weiter bei ihm. W4 wird deshalb **nicht gebaut** — auch nicht von set-r-6, dessen Welle `W-PLANORDNUNG-1` ausschließlich W1a und W1b trägt.
>
> **Die Folge, ausgeschrieben, weil sie sonst niemand liest:** solange W4 nicht gebaut ist, bleibt Hans' Satz *„Erledigt gehört ohne Ausrede ins Archiv"* **Handarbeit**. Die Buchhaltung **stempelt** die Ticketzeile weiter auf `erledigt` und **zieht** sie nicht aus dem aktiven Plan — genau der eine Schritt, der in der Archivier-Kette fehlt (§1.9, §1.9a). Jede Zeile, die ab heute fertig wird, bleibt liegen, bis ein Mensch sie entfernt; der Zuwachs, gegen den dieser ganze Plan gebaut ist, läuft an dieser Stelle unverändert weiter. **Das ist ein bekanntes Loch, kein vergessenes** — und es ist der Grund, warum S3 (der Melder auf liegengebliebene `erledigt`-Zeilen, §7) **geparkt und nicht gestrichen** ist: ohne W4 hätte er nichts, worauf er sich stützen könnte, mit W4 wird er die Rückfallebene.

**Ziel:** die Buchhaltung entfernt am Ende die Ticketzeile aus dem aktiven Plan.

**⚠ Weg B ist die Regel — der Code fährt sie heute nicht. Das ist der schwerste Einzelbefund dieses Bauplans und kam aus dem Gegencheck.**

Die erste Fassung schrieb, die Kette laufe bereits *„Archiv zuerst, Zeile zuletzt"*. **Nachgemessen: sie tut es nicht.** `buchhaltung_anwenden` schreibt in dieser Folge (`reno_abschluss.py:1265-1281`):

```
1.  Papiere verschieben        os.replace(alt -> neu)        :1266-1270
2.  RENOVATION_PLAN schreiben  _buchhaltung_schreibe(...)    :1271-1275   <-- Plan VOR Archiv
3.  RENOVATION_ARCHIV schreib. _buchhaltung_schreibe(...)    :1276-1280
```

**Heute ist die Reihenfolge folgenlos**, weil Schritt 2 die Zeile nur *stempelt*: fällt Schritt 3 aus, steht die Zeile noch da, gestempelt, und der nächste Lauf holt den Archiv-Eintrag nach — genau das beschreibt der Docstring als *„den WIEDERHOLBAREN Fall"* (`:1250-1254`).

**Sobald W4 den Stempel durch ein Löschen ersetzt, kippt das ins Gegenteil.** Ein `OSError` zwischen Schritt 2 und 3 hinterlässt: Papiere im Archiv, **Zeile gelöscht, kein Archiv-Eintrag** — das Ticket ist spurlos. Und die Selbstheilung des Docstrings greift nicht mehr, denn sie braucht die Zeile, um sie zu stempeln. **Das ist wörtlich der Zustand, den Weg B ausschließen soll:** *„Plan-zuerst hätte den gefährlichen Zwischenzustand — Zeile weg, Archiv-Eintrag fehlt, das Ticket ist spurlos verschwunden. Ein Doppel-Eintrag ist laut, ein verlorenes Ticket ist still."* (`BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:127`).

**Damit hat W4 einen Schritt mehr, und er steht vor dem eigentlichen Zug:**

> **W4 Schritt 0 — die Schreibreihenfolge in `buchhaltung_anwenden` umstellen: `archiv_neu` VOR `plan_neu`** (`reno_abschluss.py:1271-1280`, die zwei Blöcke tauschen). Der Umzug der Papiere bleibt vorne — seine Begründung (`:1245-1249`) ist unberührt. **Erst danach darf der Zeilen-Zug gebaut werden.** Wer die Reihenfolge nicht umstellt, baut den verbotenen Verlustzustand ein.
>
> **Der verbleibende Zwischenzustand nach der Umstellung ist der harmlose:** Archiv-Eintrag geschrieben, Zeile noch da. Das ist der Doppel-Eintrag — laut, sichtbar, und beim nächsten Lauf über `schon_archiviert` (`:1252-1254`) selbstheilend. **Genau die Eigenschaft, die der Vorgänger als Bedingung formuliert hat** (`BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:119-127`).
>
> **Nebenwirkung, benannt:** die Umstellung ändert das Verhalten der Buchhaltung auch für den heutigen Stempel-Fall — der Doppel-Eintrag wird zum Normal-Zwischenzustand statt der gestempelten Zeile. `tests/test_dirigent_d1.py` prüft die heutige Folge; die Tests sind mitzuziehen, nicht zu umgehen.

**Betroffene Dateien:** `scripts/reno_abschluss.py` — **`buchhaltung_anwenden` `:1265-1281` (Schritt 0: Schreibreihenfolge)**, `buchhaltung_planen` `:977-1205` (Planung des Zeilen-Zugs), `:1035-1040` (der Abbruch bei verschwundener Zeile), `:1070` (Stempel-Idempotenz), `:1199-1205` (die Index-Ersetzung), `:1375-1381` (der Aufrufer, der `exit 2` als „ausgelassen" abfängt); `tests/test_dirigent_d1.py` (895 Zeilen, mitzuziehen).

**Was sich ändert:**

1. **Schritt 0** (oben): `archiv_neu` wird vor `plan_neu` geschrieben.
2. Nach dem Papier-Umzug **und** dem Archiv-Eintrag wird die Zeile **entfernt** statt gestempelt.
3. **Im selben Schreibvorgang** werden alle `Blockiert durch`-Einträge entfernt, die auf diese ID zeigen. Das ist keine Zutat — der Vertrag verlangt es ausdrücklich und begründet es: *„Bevor eine `erledigt`-Zeile ins Archiv verschoben wird, werden **im selben Arbeitsgang** alle `Blockiert durch`-Einträge entfernt, die auf sie zeigen"* (`REFERENZ_Ticketzeilen-Vertrag.md:191-193`). Beides betrifft dieselbe Datei; hier ist Atomarität erreichbar (dasselbe Argument wie `BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:123`).

**Der zweite Bau-Fallstrick — schwächer als in der ersten Fassung behauptet, aber vorhanden:**

> Die erste Fassung schrieb, ein Wiederholungslauf *„bricht jeden Abschluss"*. **Das ist falsch, nachgemessen nach Gegencheck-Einwand 2:** `buchhaltung_planen` setzt zwar `exit = 2` bei verschwundener Zeile (`:1035-1040`), aber der Aufrufer behandelt das als *„AUSGELASSEN"* und lässt den Abschluss weiterlaufen (`:1375-1381`). **Der Lauf bricht nicht — die Buchhaltung setzt aus.**
>
> **Was bleibt, ist trotzdem ein Defekt, nur ein leiserer.** Läuft der Abschluss ein zweites Mal, **bevor** der erste nach `main` transportiert ist, hat `main` die Zeile noch (`offen`/`ruht`), der Arbeitsbaum nicht mehr — das Ticket gilt als geschlossen, die Zeile ist „verschwunden", und die Maschine fordert auf, *„die Buchhaltung von Hand nachzuziehen"*: **für Arbeit, die sie selbst schon vollständig erledigt hat.** Ein Falschalarm auf einer sonst korrekten Maschine — und der Bestand kennt den Befund, dass so etwas routinemäßig übergangen wird.
>
> **Der dritte Fall bleibt deshalb im Bau, mit korrigierter Begründung:** *Zeile weg **und** ID steht im Archiv* → **„fertig", nicht „verschwunden"** → still überspringen. Nur *Zeile weg **und** ID **nicht** im Archiv* bleibt der Befund. **Er ist jetzt eine Sauberkeits-Anforderung, keine Sicherheitsbedingung** — die Sicherheitsbedingung ist Schritt 0.

**Was W4 nebenbei schließt: die Einbahnstraße.** Der Filter `_RETTUNG_OFFEN = ("offen", "ruht")` (`reno_abschluss.py:442`) macht ein Ticket unsichtbar, sobald `erledigt` auf `main` liegt. Nach W4 **entsteht dieser Zustand auf `main` nicht mehr** — die Zeile wird im selben Lauf gezogen, in dem sie erledigt wird. **`:442` muss also nicht geändert werden**; das Loch ist geschlossen, ohne das Rettungs-Tor anzufassen. *Vorbehalt, ehrlich: das gilt für alles, was ab W4 durch die Maschine geht. Die sieben Altfälle sind bereits an `:442` vorbei und sind Handarbeit (W6).*

**Trägt W4 ohne die widerlegte Stütze? Ja — ausdrücklich.** Die Begründung „sonst bricht jeder zweite Lauf" ist gefallen (siehe Fallstrick). W4 steht danach auf **zwei** Beinen, die beide unberührt sind: **(a) die Halde** — der Bestand erledigter Zeilen lag **elf Tage bei 22 von 71–77** (17.–27.08., §1.9a), weil zwischen zwei Handbetriebs-Kampagnen niemand räumt; **(b) die Maschine steht ohnehin da** — sie hat archiviert, den Eintrag geschrieben und gestempelt, und lässt die Zeile liegen, obwohl in diesem Lauf niemand mehr etwas zu entscheiden hat. **Bein (a) allein würde tragen.**

**Erfolgsmessung:** **(0)** ein Abbruch nach dem Plan-Schreiben lässt **nie** einen Zustand *„Zeile weg, kein Archiv-Eintrag“* zurück — nachweisbar, indem der Archiv-Schreibschritt künstlich zum Fehlschlagen gebracht wird und der Baum danach den Doppel-Eintrag zeigt, nicht das verlorene Ticket. **(1)** ein Test-Abschluss archiviert ein Ticket → Archiv-Eintrag da, Papiere im `_archive/`, **Zeile weg**, `Blockiert durch`-Verweise darauf weg. **(2)** derselbe Lauf ein zweites Mal vor dem Transport → **keine** Meldung *„AUSGELASSEN … von Hand nachziehen“*, kein Diff. **(3)** ein Lauf auf ein Ticket, dessen Zeile fehlt und das **nicht** im Archiv steht → weiterhin `exit 2` mit dem alten Text. `python scripts/reno_doc_check.py --gate --files …RENOVATION_PLAN.md` danach: 0 Zeilen mit `erledigt`.

### ~~W5~~ — entfallen als Bau-Etappe, herabgestuft auf `soll` und geparkt als **S3**

**Was W5 sein sollte:** eine Prüfung, die anhält, wenn eine Zeile mit Zustand `erledigt` im aktiven Plan liegt.

**Warum sie fällt — der Beleg, auf dem ihr `muss` stand, ist widerlegt.** Die erste Fassung begründete `muss` so: *„Die Handarbeit umgeht die Maschine nachweislich … Die sieben liegengebliebenen Zeilen sind ausnahmslos so entstanden."* **Der zweite Satz ist falsch.** Die sieben sind nicht durch Umgehung entstanden, sondern durch eine dokumentierte Einzelfall-Prüfung am 2026-08-28, bei der sechzehn andere gezogen und diese sieben mit je benanntem Grund behalten wurden (`RENOVATION_ARCHIV.md:34-41`, §2.4a). **Damit trägt die Empirie das `muss` nicht mehr.**

**Was übrig bleibt:** genau ein Vorfall — `1fd476ef7` hat den Archiv-Stempel bei `SYS-SKILL-SKRIPT-01` entfernt (§1.10). Er fand **innerhalb** derselben dokumentierten Kampagne statt und ist ein Flüchtigkeitsfehler, kein Umgehungsmuster. **Ein Vorfall ist kein Fähigkeits-Urteil.**

**Neue Einordnung: `soll`.** Der Kern beschreibt genau diesen Fall — *„wichtig, aber aufschiebbar; das Ziel trägt auch ohne — typisch Absicherung/Härtung"* (`agents/_kernel.md`). Nach W4 und W6 gibt es den Zustand, den die Prüfung fangen soll, nicht mehr; sie wäre ein Wächter für ein Haus, in dem nichts kaputt ist — **derselbe Satz, mit dem der Vorgänger 2026-08-05 recht hatte** (§6). Park-Eintrag mit allen fünf Feldern: §7, **S3**.

**Was das für §4 heißt:** dieser Plan schlägt damit **zwei** neue Tore vor, nicht drei — die Auslöser-Pflicht (W3) und die Sortierung (W2). Das dritte ist geparkt.

### W6 — der Altbestand richtig etikettieren · `notwendigkeit: muss` (der gedeckte Teil)

> **Neu geschnitten nach der Kontra-Prüfung.** Die erste Fassung hieß *„7 erledigte Zeilen aus dem Plan ziehen"* und hätte damit eine dokumentierte Gleichtags-Entscheidung umgeworfen. **Sie zieht jetzt keine einzige dieser Zeilen** — sie korrigiert ihr Etikett nach Hans' Dreisatz (§2.4). Die Substanz der Entscheidung vom 28.08. bleibt vollständig erhalten: alle sieben bleiben im aktiven Plan, mit ihrer Restarbeit sichtbar.

> **⚠ VERALTET (Deckungs-Tabelle unten, vor Hans-Entscheid Frage 1 = B+, 2026-08-28):** Die „NICHT gedeckt"-/„wahrscheinlich gedeckt"-Spalte spiegelt den Stand **vor** dem B+-Entscheid. Maßgeblich ist heute der Wellen-Tabellen-Kopf `:37` (*„Frage 1 = **B+**, W6 damit vollständig frei"*). Die **Neubewertung der Deckung erfolgt beim Bau der Welle W6** — die Vor-B+-Analyse bleibt unten als Historie stehen, wird aber nicht mehr als geltende Deckungslage gelesen.

| Posten | Menge | Deckung |
|---|---|---|
| (a) die 7 `erledigt`-Zeilen mit offenem Rest auf `geparkt`/`offen` + Auslöser umstellen | **7** | ❌ **NICHT gedeckt für 6 von 7.** Die Hans-Befugnis vom 28.08. lautet wörtlich *„du darfst auch fremde Tickets **umziehen**, wenn diese **erledigt** sind"* (`RENOVATION_ARCHIV.md:31`) — nach dem Dreisatz sind diese sechs **nicht erledigt**, und umgestellt statt umgezogen wird auch nicht. Nur **Nr. 5** (`SYS-AKTENMAENGEL-01`, ownerlos) ist ohne neue Befugnis anfassbar. **§12 Frage 1** |
| (b) Park-Zeilen ohne Auslöser nachziehen | **6** | 🟡 **wahrscheinlich gedeckt, weil ownerlos** — alle sechs tragen Owner `—` (§1.8). Auslegung, gehört auf die Vorlage |
| (c) Zeilen ohne D-Stufe (`?`) | **3** | ❌ **nicht Handarbeit** — bei allen dreien sagt die Zelle selbst, die Entscheidung liege bei Hans. Gehört in §12, nicht in eine Etappe |
| (d) fertig-aber-offen (§1.10) | **2** | ❌ **ausdrücklich nicht anfassen** — `SYS-KOPFBILANZ-01` steht per Hans-Entscheid auf `offen`; `SYS-CLAUDE-SCHREIB-01` hält lebende Zitate |

**Zu (a), Ablauf — je Ticket der Weg aus §2.4a, nicht ein Sammel-Handgriff:**

1. **Fünf Zeilen (Nr. 1, 2, 3, 5, 7): Rest ist Arbeit** → Spalte `Zustand` von `erledigt` auf `geparkt`, Spalte `Stand` bekommt `Auslöser: <Halbsatz> · Review JJJJ-MM-TT`. Der Auslöser steht bei allen fünf schon im Archiv-Eintrag und wird **von dort gelesen, nicht erfunden**. **Keine Zeile verlässt den Plan.**
2. **Eine Zeile (Nr. 6, `SYS-KERNEL-SCHLANK-01`): Rest ist Wissen** → der Abnahme-Vorbehalt *„1 GO / 1 ohne Urteil"* wird in einem Archiv-Eintrag festgehalten, den es für dieses Ticket **noch nicht gibt**; **danach** `erledigt` und ziehen. Weg B in Reinform.
3. **Eine Zeile (Nr. 4, `SYS-ROUTER-ROLLE-01`): nach meiner Lesart kein Rest** → archivieren; die offene D-Frage stirbt mit der Zeile. **Auslegung an fremdem Ticket — vorlegen.**
4. **`SYS-SKILL-SKRIPT-01` (Nr. 7) trägt einen zweiten Defekt:** sein Archiv-Stempel wurde von `1fd476ef7` entfernt (§1.10). **Er wird nicht nachgetragen** — die Zeile bleibt ohnehin im Plan und wird auf `geparkt` gestellt; eine Idempotenz-Marke für einen Zug, der nicht stattfindet, wäre sinnlos. Der Stempel wird erst gebraucht, wenn dieses Ticket später wirklich archiviert wird.

**Der Weg-B-Konflikt aus der ersten Fassung ist damit aufgelöst, nicht umgangen:** die drei Zeilen ohne Archiv-Eintrag (Nr. 5, 6, 7) werden nicht gezogen. Nr. 5 und 7 bleiben als `geparkt` im Plan, Nr. 6 bekommt zuerst seinen Eintrag.

**Zu (b), Ablauf:** je Zeile einen Auslöser-Halbsatz ergänzen. **Nicht erfinden** — der Auslöser wird aus dem verlinkten Papier gelesen; wo keiner belegbar ist, geht die Zeile als benannter Einzelfall an Hans, nicht als geratener Satz in den Plan. Vier der sechs haben **kein verlinktes Papier** (`SYS-COSTVIEW-001-TEIL2`, `SYS-DISPATCH-01-B`, `SYS-STATUS-001-RESTE` tragen `—` in `Detail`) — bei ihnen ist die ehrliche Antwort wahrscheinlich **verwerfen statt parken**: die Park-Regel verlangt fünf Felder und ein Park-Artefakt, *„sonst verwerfen"* (`agents/_kernel.md`). Das ist eine Vorlage, keine Router-Entscheidung.

**Erfolgsmessung:** **0 Zeilen mit Zustand `erledigt`** im aktiven Plan (heute 7) · F3 meldet **0 Park-Zeilen ohne Auslöser** (heute wären es 6+5=11, sobald die fünf umetikettiert sind) · die Tabelle hat **63 statt 65** Zeilen (nur Nr. 4 und Nr. 6 gehen ins Archiv, und Nr. 6 erst nach seinem Eintrag) · kein `Blockiert durch` zeigt auf eine gezogene ID · **jede der fünf umetikettierten Zeilen trägt denselben Rest wie vorher, wörtlich** — nachprüfbar am Diff.

**Die härteste Abnahme dieser Etappe ist eine Verneinung:** der Zug vom 28.08. darf durch W6 **nicht rückgängig gemacht oder erweitert** werden. Keine der 16 gezogenen Zeilen kehrt zurück, und keine der 7 behaltenen verschwindet ohne dass ihr Rest vorher ein Zuhause hat.

### W7 — die Stand-Zelle auf die Zielform · `notwendigkeit: muss` (der vorwärts gerichtete Teil)

> **✅ Gebaut 2026-09-04 (Welle `W-PLANORDNUNG-W7`, Audit R3 2×GO).** Der **vorwärtsgerichtete Teil** ist gebaut: Rechen-Kern B1 (`bauplan_lookup.zaehle_welle_fortschritt`), Schreib-Verb `--stand-rechnen` B2 (owner-hart set-r-6), Vertrag B4 (Zielform + 160/240 + Stand-Lese-Ausnahmen), die 3 eigenen Zellen B5, F2 Zeile→Zelle B6 (advisory). Belege + Prüf-Runden: §11a. **Das Neu-Zeilen-Tor B3 ist abgetrennt** (Park-Welle **W7B**, Trigger = `reno_abschluss.py` frei). Der **Altbestands-Teil** (Kürzen fremder Zellen) bleibt gesperrt (1d verboten) — der „⚠ Blockiert, zweiter Teil"-Absatz unten gilt unverändert für ihn.

> **Nachtrag 2026-09-06 — der Hand-Verb-Motor ist jetzt sicher (Etappe STAND-OWNER, ✅ audit-bestanden).** W7 baute `--stand-rechnen` mit **fest set-r-6** als Owner und ohne Regressions-Schutz. Die Etappe [STAND-OWNER](BAUPLAN_SYS-PLANORDNUNG-01_STAND-OWNER.md) hat beide belegten Defekte behoben: der Owner wird jetzt **aus dem Worktree (REPO_ROOT) abgeleitet** (jedes Set rechnet nur eigene Zellen, fremde byte-identisch), und ein **StaleGuard** verhindert das stille Kaputtrechnen eines reichen Status durch eine Falschzahl aus veraltetem Bauplan (DOCWACHT-01). **W7B setzt auf diesem sicheren Motor auf** (owner-scoped + regressions-sicher) — STAND-OWNER ist damit die erledigte Vor-Welle von W7B.

**Ziel:** die Spalte `Stand` trägt, was Hans lesen will, und hört auf, Ablage zu sein.

**Die Zielform — zwei Ausprägungen, weil nur die Hälfte rechenbar ist (§1.12):**

| Fall | Zeilen | Form |
|---|---|---|
| Ticket **mit** verlinktem Bauplan | **32** | `<Ampel> X von Y Wellen · läuft: <Welle-ID>` — beide Zahlen **gerechnet** aus der Wellen-Tabelle des verlinkten Bauplans (`✅` = X, alle Marker = Y), nicht getippt |
| Ticket **ohne** Bauplan | **33** | ein Zustandswort, höchstens ein Halbsatz: `🟠 Befund, kein Bau-Go` · `🟡 Konzept steht, kein Bau-Go` |
| zusätzlich bei `geparkt` | 15 | `Auslöser: <Halbsatz> · Review JJJJ-MM-TT` — sonst nichts |
| zusätzlich bei `D1` | 6 | das `D1:`-Belegpräfix bleibt (Vertrag `:68-71`) |

**Warum das den Zerfall aufhält, und Kürzen es nicht tat:** eine **gerechnete** Zahl lässt sich nicht als Beleg-Ablage benutzen. Wer einen Commit-Hash unterbringen will, findet in `3 von 8 Wellen` keinen Platz dafür. Das ist der Unterschied zum Kürzen, das dreimal binnen 24 Stunden zurückgewachsen ist (§2.2): dort blieb die Zelle ein Freitextfeld und wurde wieder gefüllt. Die Mechanik existiert bereits — die Wellen-Tabelle mit der Vier-Marker-Legende ist in jedem Bauplan **Pflicht** (`dokument_architektur.md:38`), und 30 der 32 verlinkten Baupläne haben sie (§1.12).

**Wohin mit dem, was heute drinsteht — pro Inhaltssorte, mit Zielort:**

| Sorte (Zählung §1.4) | Zielort | Belegstelle für den Zielort |
|---|---|---|
| Etappen-/Wellen-Kürzel (**33**) | **verschwindet** — wird zur gerechneten Zahl `X von Y` | dieser Plan |
| Test-/Audit-/Gegencheck-Bilanz (**18**) | **Ebene B des Bauplans** | `dokument_architektur.md:46` — *„Commit-SHAs, Codex-Runden, Sub-/Pre-Welle-Stände, Status-Klein-Klein … gehört dorthin. **Ausnahmslos**"* |
| Commit-SHA (**10**) | Ebene B des Bauplans | dito |
| Datei-Beleg `.py` (**10**) | Ebene B des Bauplans | dito |
| **offene Frage an Hans (10)** | **eigener Ort — heute gibt es keinen.** Vorschlag: ein benannter Abschnitt „Offen bei Hans" im Bauplan/Konzept des Tickets, den die Zeile über `Detail` verlinkt | `dokument_architektur.md:84` führt `MEMO_*.md` als *„Sammel-Stelle für Hans-Punkte die Klärung brauchen"* — der Typ existiert, er wird nur nicht so benutzt |
| Historie („Owner-Wechsel", „D1 → D3 am …") | **`RENOVATION_ARCHIV.md`** bzw. Ebene B | `dokument_architektur.md:61` — *„Die Historie gehört in Ebene B des Bauplans, nicht in ein Tabellenfeld"* |
| Ampel-Emoji (**62**) | **bleibt** — der Vertrag nennt sie ausdrücklich (`REFERENZ_Ticketzeilen-Vertrag.md:19`, „Ampel + höchstens ein Halbsatz") | |

> **Die Sorte, die keinen Zielort hat, ist die wichtigste: die zehn offenen Fragen an Hans.** Solange es keinen Ort gibt, von dem Hans weiß, dass er ihn liest, wandert diese Sorte **zurück** in die Zeile — sie ist der Sog aus §2.2. Der Vorschlag oben (benannter Abschnitt im verlinkten Papier) ist ein **Vorschlag, keine Feststellung**; ob Hans einen zweiten Ort liest, weiß nur Hans. **Diese Frage entscheidet, ob W7 hält oder wie das Kürzen vom 17.08. zurückrollt** — sie steht als §12 Frage 2b auf der Vorlage.

**Betroffene Dateien:** `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md:19` und `:92-94` (die Zielform wird spezifiziert; der Satz *„Kein Erzeuger liest jemals `Stand`"* wird falsch, sobald `X von Y` gerechnet wird — **der Vertrag muss diese Änderung ausdrücklich tragen**, sonst entsteht genau die stille Vertragsverletzung, gegen die dieser Plan gebaut ist) · `scripts/reno_doc_check.py` bzw. `scripts/reno_orient.py` (die Rechnung aus der Bauplan-Wellen-Tabelle) · `docs/renovation/RENOVATION_PLAN.md` (die Zellen selbst).

> **⚠ VERALTET (vor Hans-Entscheid Frage 1 = B+, 2026-08-28):** Der folgende Absatz macht die Ausführbarkeit von Hans' Antwort auf §12 Frage 1 abhängig. Diese Antwort liegt inzwischen vor (**B+**, siehe Wellen-Tabellen-Kopf `:37`). Maßgeblich ist der Kopf; die **Neubewertung der Ausführbarkeit erfolgt beim Bau der Welle W7**. Der Absatz bleibt als Historie stehen, nicht als geltende Sperre.

**⚠ Blockiert, zweiter Teil.** Die Zielform für **neue** Schreibvorgänge und die Rechnung sind buildbar. Das **Umschreiben der 47 zu langen Zellen** ist Fall 6 der Zeigerpflege in Reinform — Substanz aus einer fremden Stand-Zelle ins Papier ziehen — und für 60 von 65 Zeilen ohne Hans' Antwort auf §12 Frage 1 nicht ausführbar. **Die eigenen fünf Zeilen kann set-r-6 jederzeit umstellen; das wäre ein Muster, kein Ergebnis.**

**Erfolgsmessung:** Stand-Zellen über 160 Zeichen: heute 47, Ziel 0 · Zeilen mit `X von Y Wellen`: heute 0, Ziel 32 · Mittelwert der Zeilenlänge: heute 671, erwartet deutlich unter 400 · F2-Befunde: heute 14, erwartet 0. **Der wichtigste Messwert kommt später:** eine Nachmessung **21 Tage** nach W7, die zeigt, ob die Zellen wieder wachsen — das ist die direkte Wiederholung der Messung vom 17.08. und die einzige, die „hält es?" beantwortet.

---

## 4 · Was anhält und was nur meldet — je Prüfung, mit Begründung

Der Vorgänger hat hier **alles** auf „meldet" gestellt, mit einer Begründung, die damals stimmte (§6). Das Ergebnis ist die heutige Lage. Dieser Plan stellt **nicht alles** auf „hält an" — er trennt nach einem benannten Kriterium:

> **Ein Tor ist zulässig, wenn (1) sein Befund objektiv ist, (2) die Reparatur dem Blockierten offensteht, und (3) die Reparatur kein Urteil verlangt. Fehlt eine der drei, wird es ein Melder.** **Vierte Bedingung, aus der Kontra-Prüfung nachgetragen: (4) es darf keinen belegten, dokumentierten Zustand geben, in dem der Befund richtig und die Zeile trotzdem korrekt ist.** Genau daran ist das dritte Tor gescheitert: die sieben `erledigt`-Zeilen waren ein solcher Zustand (`RENOVATION_ARCHIV.md:34`). **Und die Antwort darauf ist nicht eine Ausnahme im Tor, sondern das Auflösen des Zustands** (W6) — eine benannte Ausnahme wäre der Anfang der Liste, die man später routinemäßig übergeht. Kriterium (2) ist das, was `KONZEPT_SYS-PLANORDNUNG-01.md` §2.6 als *„Befunde, für die es keinen zulässigen Griff gibt"* benennt *(bis zum Umzug am 2026-08-28: `KONZEPT_SYS-DOCWACHT-01.md:210`)*. Kriterium (3) ist die Lehre aus dem Bestand: **ein Tor, das ein Urteil verlangt, wird routinemäßig übergangen** — belegt an der P1-Rettungsregel, *„bei vierzehn von fünfzehn Abschlüssen ausgelassen"* (`KONZEPT_SYS-HAERTE-01.md:22`).

| Prüfung | heute | künftig | Begründung | Falsch-Alarm-Risiko + Entschärfung |
|---|---|---|---|---|
| **F2** Zeilenlänge > 700 | Melder | **bleibt Melder** | Misst das Symptom, nicht die Ursache. Als Tor produziert es **heute 14 Befunde auf fremden Zeilen** — Kriterium (2) verletzt. Nach W7 sollte es von selbst auf 0 fallen; **ob es dann ein Tor wird, entscheidet die Nachmessung plus Hans' Antwort auf die 700er-Frage** — nicht dieser Plan | — |
| **F3** Pflichtfelder (bestehend) | Melder | **bleibt Melder** | Heute **65/65 grün**. Der Vorgänger-Satz *„Ein Wächter für ein Haus, in dem nichts kaputt ist"* (`RENOVATION_ARCHIV.md:408`) trägt hier **unverändert**. Ihn zu härten wäre genau der Reflex, den §6 kritisiert | — |
| **F3neu** Auslöser bei neu-`geparkt` | — | **TOR**, eng | (1) objektiv (Zeichenfolge da/nicht da) · (2) der Blockierte ist derselbe, der gerade parkt — er kann es · (3) kein Urteil, nur formal | **Risiko:** eine Zeile, die auf `main` schon `geparkt` war, wird aus anderem Grund neu geschrieben und sieht „neu" aus. **Entschärfung:** verglichen wird der **Zustandswert** vor/nach, nicht die Zeilen-Bytes — eine Zeile, die auf `main` schon `geparkt` trägt, kann nie „neu geparkt" sein |
| **F7neu** Sortierung | — | **TOR** | (1) objektiv (Reihenfolge ist rechenbar) · (2)+(3) **die Reparatur ist ein einziger Befehl ohne jedes Urteil** — `--plan-sortieren`. Das ist der Grund, warum dieses Tor nicht übergangen werden wird: Übergehen kostet mehr als Beheben | **Risiko A:** ein Arbeitsordner hinter `main` erzeugt eine andere Reihenfolge → **Entschärfung:** das Verb sortiert vollständig, der nächste Lauf heilt · **Risiko B:** zwei Sets sortieren gleichzeitig → Merge-Konflikt im Plan. **Das ist das bestehende Hotspot-Risiko, nicht neu** (`RENOVATION.md:218-220`) — aber es **verschärft sich**, weil eine Sortierung viele Zeilen verschiebt statt einer. **Ehrlich benannt, nicht gelöst**: Entschärfung ist das vorhandene Gebot, häufig zu transportieren |
| **F8** `erledigt`-Zeile im Plan | — | **GEPARKT (S3), kein Tor in diesem Plan** | Nach der Kontra-Prüfung herabgestuft: der Beleg für „Handarbeit umgeht die Maschine" ist widerlegt (§2.4a, `RENOVATION_ARCHIV.md:34-41`). Nach W4+W6 gibt es den Zustand nicht mehr, den die Prüfung fangen soll — **ein Wächter für ein Haus, in dem nichts kaputt ist**, und damit derselbe Grund, mit dem der Vorgänger recht hatte | entfällt, weil nicht gebaut |
| **F4** Herkunft Dateiliste | Melder | **unverändert** | nicht Gegenstand | — |
| **F5** Zone | Melder | **unverändert** | nicht Gegenstand | — |
| **F6** Papier erledigt | Melder | **unverändert** (F8 kommt daneben) | nicht Gegenstand | — |

**Die Tor-Summe ändert sich damit von `a+b+c_alt+d+h` auf `a+b+c_alt+d+h+f3neu+f7`** (`reno_doc_check.py:2827`) — **zwei neue Summanden, nicht drei.** **Und der Kommentar darüber (`:2826`) muss dabei korrigiert werden** — er ist schon heute falsch (§9).

**Der `--override`-Ausweg bleibt** (`reno_abschluss.py:1778`). Er abzuschaffen ist nicht Gegenstand dieses Plans; er gehört ins Mutter-Ticket `SYS-HAERTE-01`. **Eine Beobachtung dazu, ohne Vorschlag:** ein Tor, dessen Reparatur ein Befehl ist, macht den Override unattraktiv — das ist der eigentliche Schutz, nicht seine Abschaffung.

---

## 5 · Fremdlösungs-Nachweis (`WFB-FVE-01`)

**Die Fähigkeit in einem Satz** (ohne Bezug auf unsere Architektur): *Eine Markdown-Tabelle als Datensatz mit benannten Spalten behandeln — ihre Zeilen nach einem fachlichen Mehr-Schlüssel sortieren, pro Spalte Längen- und Wertregeln prüfen, und bei Verstoß einen Exit-Code liefern, ohne die umgebende Datei zu verändern.*

Vier Teilfähigkeiten: **(A)** mehrstufig sortieren · **(B)** Zellen-/Zeilen-Längen prüfen · **(C)** Feld-Schema prüfen (Wertebereich + Kreuz-Spalten-Bedingung) · **(D)** Exit-Code in einer CI-/Abschluss-Kette.

**Wörtliche Suchbegriffe:** `markdownlint table rules` · `markdownlint MD013 tables` · `markdownlint custom rules` · `remark-lint table` · `remark-sort-table` · `remark-lint-table-*` · `mdast-util-gfm-table` · `prettier markdown table sort` · `prettier-plugin-sort-markdown-table` · `mdformat gfm table plugin` · `markdown-table-formatter` · `markdown-table-prettify` · `markdown table sort vscode extension` · `markdown-it-table-sort` · `obsidian table sorting plugin` · `vale table cell scope` · `remark-lint-frontmatter-schema` · `skeemas-markdown-validation` · `markdown-it-py markdown renderer` · `marko MarkdownRenderer` · `pandas read_markdown` · `markdown table linter schema` · `validate markdown table columns cli` · `sort markdown table rows by column cli` · `validate markdown table against JSON schema` · `sort markdown table bash`.

**Geprüfte Kandidaten** (Abruf 2026-08-28; die drei Haus-Produkte LangSmith/LangGraph/LangChain sind Lauf-/Agenten-Werkzeuge und tragen keine Markdown-Tabellen-Fähigkeit — sie sind hier gegenstandslos, das ist die Antwort, nicht eine Auslassung):

| Kandidat | Quelle | Was es kann | Warum es nicht reicht |
|---|---|---|---|
| **markdownlint / -cli2** | github.com/DavidAnson/markdownlint · `doc/md013.md` | Tabellen-Regeln MD055 (Pipe-Stil), MD056 (Spaltenzahl), MD058 (Leerzeilen); MD013 `line_length` mit `tables`-Schalter; **Custom Rules in JavaScript** über `customRules`; **Exit 0/1/2 + pre-commit** | **(A) gar nicht** — Linter, keine Umschreib-Maschine, kein Modus ordnet Zeilen um. **(B) halb** — MD013 misst die **Zeile**, kein Spalten-Limit; die 700er wäre abbildbar, die 160er nicht. **(C) gar nicht** — keine Regel kennt Spalten-**Werte**. **(D) voll** |
| **remark / remark-lint / remark-gfm** | github.com/remarkjs/remark-lint · syntax-tree/mdast-util-gfm-table | Echter Tabellen-AST (`table`→`tableRow`→`tableCell`); `remark-lint-table-cell-padding` / `-pipe-alignment` / `-pipes`; `remark-cli --frail` → Exit 1 | **(A)** gesucht nach `remark-sort-table`, `remark-table-sort`, `remark-lint-table-*` — **kein Sortier-Plugin gefunden**. **(B)/(C)** keine Längen-/Wertregel im Katalog. **Zusatz-Risiko:** `remark-stringify` **normalisiert beim Zurückschreiben die ganze Datei** — verletzt die Auflage „nur die Tabelle anfassen" |
| **prettier** + `prettier-plugin-sort-markdown-table` | github.com/SevenOutman/prettier-plugin-sort-markdown-table | Formatiert Tabellen; das Plugin sortiert annotierte Tabellen | **(A) nur ansatzweise — ausschließlich erste Spalte, alphabetisch.** Kein mehrstufiger Schlüssel, keine Wert-Rangfolge (`offen` vor `geparkt`). Repo sehr klein (21 Commits). **(B)/(C)** gar nicht. Formatiert die ganze Datei um |
| **mdformat + mdformat-gfm** | mdformat.readthedocs.io | GFM-Tabellen formatieren; Plugin-API `update_mdit` + `RENDERERS` | **(A)** kein Sortieren, und die Plugin-API hat **keinen AST-Umbau-Hook** für Zeilen-Umordnung. **(B)/(C)** keine Prüf-Logik |
| **markdown-table-formatter** (npm) · **markdown-table-prettify** · **markdown-table-fixer** (PyPI) | npmjs.com/package/markdown-table-formatter · /markdown-table-prettify · pypi.org/project/markdown-table-fixer | Tabellen formatieren; **`--check` → Exit 1** | **(D) ja.** (A)/(B)/(C) gar nicht — reine Formatierung |
| **Editor-Sortierer** (VS Code `markdown-table-sort`, Obsidian `sortable-tables`, Joplin, `markdown-it-table-sort`) | github.com/simonguo/vscode-markdown-table-sort u. a. | Sortieren per Spaltenkopf-Klick, teils mehrspaltig (Shift-Klick) | **Alle interaktiv, kein CLI, kein Exit-Code, nicht einhängbar.** Und: **Standard-Vergleich** (alphabetisch/numerisch/Datum) — eine **Wert-Rangfolge** nimmt keines entgegen. `markdown-it-table-sort` sortiert nur die **gerenderte HTML-Ansicht**, nicht die Quelle |
| **Vale** | vale.sh/features/markup · docs.vale.sh/topics/scopes | Echte Tabellen-Scopes `table.header` / `table.cell` / `table.caption`; YAML-Regeln; Exit über `--minAlertLevel` | **Keine Spalten-Adressierung** — die Doku kennt nur Kopf-/Datenzelle, **keine Indizes**. „Spalte 6 ∈ {offen, geparkt}" ist nicht ausdrückbar, eine Kreuz-Spalten-Bedingung erst recht nicht. **(A)** schreibt nicht um |
| **remark-lint-frontmatter-schema** · **skeemas-markdown-validation** | github.com/JulianCataldo/… · github.com/Prestaul/… | JSON-Schema auf **YAML-Frontmatter** bzw. auf **JSON-Codeblöcke** | Beide greifen **ausdrücklich nicht auf Tabellen**. Für (C) auf einer Tabelle unbrauchbar |
| **markdown-it-py · marko · mistune · pandas/tabulate** | markdown-it-py.readthedocs.io · marko-py.readthedocs.io · pandas-Doku `to_markdown` | Parser-Unterbau; `marko` hat einen `MarkdownRenderer` | markdown-it-py: **Renderer erzeugt HTML, kein Markdown-Rückweg** (offenes Issue #10). marko: der MarkdownRenderer **normalisiert**. mistune: kein belegter Roundtrip-Renderer gefunden — **nicht bestätigt**, zählt nicht als Kandidat. **`pandas.read_markdown()` existiert nicht**; `to_markdown` ist ein Ausgabe-Formatierer ohne Lese-Weg |
| **Shell** (`tail -n +3 … \| sort -t'\|' -k4`) | christiantietze.de/posts/2017/05/sort-markdown-tables-shell · therootcompany.com/blog/… | sortiert eine ausgeschnittene Tabelle | Schneidet die Tabelle aus der Datei; die Wert-Rangfolge braucht trotzdem eine Übersetzung. **Das ist kein Werkzeug, das ist derselbe Eigenbau in Bash** |
| **Genereller Fall** | vier Suchen (s. o.) | — | **Kein Treffer.** Was zurückkommt, ist Formatierer mit `--check`, Struktur-Linter (Spalten**zahl**, nicht Spalten**inhalt**), Frontmatter-Schema oder JSON→Markdown-Konverter. **Ein Werkzeug, das eine GFM-Tabelle als Datensatz mit benannten Spalten aufnimmt, Feld-Regeln anwendet und einen Exit-Code liefert, wurde nicht gefunden** |

### 5.1 Und das ehrliche Ergebnis: das meiste ist im Haus und nur falsch eingestellt

**Das ist der wichtigste Teil dieses Nachweises**, und es ist kein Eigenbau-Argument, sondern das Gegenteil:

| Teilfähigkeit | im Haus vorhanden? | Zustand |
|---|---|---|
| **(B)** Zeilenlänge 700 | **ja** — `check_f2`, `F2_MAX_ZEILENLAENGE = 700` (`reno_doc_check.py:634,674`) | **gebaut, gemessen, funktioniert — nur nicht in der Tor-Summe** (`:2827`) |
| **(C)** Feld-Schema | **ja, zu drei Vierteln** — `_f3_maengel` prüft Pflichtfelder, Wertebereich (`F3_ZUSTAENDE`), Review-Datum bei `ruht`, `D1:`-Präfix (`:707-729`). **Das sind bereits Kreuz-Spalten-Bedingungen** | **gebaut — es fehlt genau eine Regel (Auslöser), und es zählt nicht in die Tor-Summe** |
| **(D)** Exit-Code in der Kette | **ja** — `--gate`, `return 2`, `reno_abschluss.py:1790-1797` | **gebaut und scharf — F2/F3 hängen nur nicht dran** |
| **(A)** mehrstufig sortieren | **nein** | **Die einzige echte Lücke.** Und für sie gibt es am Markt nichts, was einen Wert-Rang entgegennimmt |

**Der Nachweis lautet damit: von vier Teilfähigkeiten sind drei im Haus vorhanden und lediglich zu eng eingestellt** — sie hängen nicht in der Tor-Summe und es fehlt eine einzelne Regel. **Der Bau ist zum größeren Teil eine Konfiguration, kein Neubau.** Nur (A) ist echter Zuwachs, und dort ist die Suche belegt leer: der einzige nicht-interaktive Sortierer am Markt kann erste Spalte alphabetisch.

**Was dieser Nachweis NICHT hergibt:** er sagt nichts darüber, ob (A) selbst gebaut werden soll. Das entscheidet Hans, nicht der Router (`WFB-FVE-01`: *„Der Router darf ‚wir bauen selbst' nicht selbst entscheiden"*). §12 Frage 6.

---

## 6 · Der Vorgänger-Bezug — was `SYS-RENOPLAN-ORDNUNG-01` verwarf und was davon heute noch trägt

Dieser Plan nimmt Dinge wieder auf, die am **2026-08-05** ausdrücklich **verworfen und nicht geparkt** wurden. Die dortige Rückkehr-Klausel lautet wörtlich:

> *„**Wenn der Bedarf je belegt auftritt** — ein echter Ringschluss, ein toter Verweis, ein Archivier-Fehler von Hand —, ist das ein **neues Ticket mit dem Beleg im Rücken**, nicht die Wiederbelebung dieses Entwurfs."* — `BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:245`

**Der Beleg, Zeile für Zeile gegen die damalige Messung** (`BAUPLAN_SYS-RENOPLAN-ORDNUNG-01.md:208-218`, echter Plan, 42 Tickets; der tragende Satz steht im Archiv-Eintrag `RENOVATION_ARCHIV.md:408`):

| Verworfen 2026-08-05 | Begründung damals | Messung 2026-08-28 | Gilt der Grund noch? |
|---|---|---|---|
| **Härte für F2** (Zeilenlänge) | **F2 = 0** — *„Ein Wächter für ein Haus, in dem nichts kaputt ist"* (`RENOVATION_ARCHIV.md:408`) | **F2 = 14** bei 65 Tickets, längste 1.887 (2,7-fach) | **NEIN — überholt.** Der Grund war eine Zahl, und die Zahl hat sich gedreht. **Aber:** dieser Plan härtet F2 trotzdem nicht, aus einem **anderen** Grund (§4) |
| **`--ticket-archivieren`** (Zeile ziehen) | *„automatisiert den billigen Teil (Zeile verschieben) und kann den teuren nicht (den Volleintrag schreiben). Handbetrieb ~2 Minuten, besseres Ergebnis. Zugleich Quelle fast der gesamten Komplexität — drei gleichzeitig veränderliche Dateien ohne gemeinsame Transaktion"* (`:241`) | **Der Handbetrieb IST eingetreten** — 2026-08-10 und 2026-08-28, letzterer zog 16 von 23 Zeilen (`ff8f4a928`). *Die erste Fassung dieses Bauplans behauptete das Gegenteil; berichtigt in §1.9a.* Zugleich: der maschinelle Teil ist seit `8bd6edfbf` (2026-08-18) gebaut und läuft (belegter Lauf `bf9e39b04`), und zwischen den Kampagnen lag der Bestand **elf Tage bei 22 erledigten Zeilen** (17.–27.08.) | **TEILS — und der tragende Teil gilt weiter.** Der Vorgänger hatte **recht** darin, dass der *teure* Teil Menschenarbeit ist: welche Zeile gezogen werden darf, wurde am 28.08. in sieben Einzelurteilen entschieden, und keine Maschine hätte das gekonnt. **Deshalb baut W4 kein `--ticket-archivieren`.** Es entscheidet nichts; es hängt einen Schritt an einen Lauf, in dem die Entscheidung schon gefallen ist und der Archiv-Eintrag schon steht. Überholt ist nur die andere Hälfte: der *billige* Teil bleibt liegen, obwohl die Maschine an genau dieser Stelle bereits steht. Die Transaktions-Sorge ist erledigt — **Weg B ist entschieden und gebaut**, und beides betrifft **dieselbe Datei**, auf der Atomarität erreichbar ist (`:123`) |
| **Härte-Marker** `<!-- reno:haerte: … -->` | *„würde ein von Hand gepflegtes Dokument zum Sperrgrund für jeden Reno-Abschluss machen; erzeugte alle vier Runden Blocker"* (`:240`) | — | **JA — gilt unverändert.** Dieser Plan **übernimmt den Grund** und baut deshalb **keinen Umschalt-Marker**. Härte wird je Prüfung im Code festgelegt, nicht in einer pflegbaren Zeile. Und die Zusage *„Umschalten auf hart, sobald der Plan einmal vollständig sauber war"* (`:113`) wird **nicht wiederholt** — sie ist mit dem Marker gefallen und war ein Versprechen ohne Träger. Wo dieser Plan eine Reihenfolge braucht (W5 nach W6), ist sie eine **Bau-Abhängigkeit**, kein Versprechen |
| **F4** toter `Blockiert durch`-Verweis | *„0 Fundstellen, kein erlebter Schaden"* (`:236`) | F4 existiert heute wieder (anderer Inhalt) und meldet 4 Herkunfts-Fälle — nicht dieselbe Prüfung | **nicht Gegenstand** |
| **F5** Ringschluss (hart) | *„0 Ringe in 42 Tickets; als hartes Tor zugleich Quelle sämtlicher Falsch-Grün-Risiken"* (`:237`) | nicht nachgemessen | **JA, soweit erkennbar — und dieser Plan baut ihn nicht** |
| **F7** totes Detail-Ziel | *„0 Fundstellen; Check A meldet tote Links bereits — wäre Doppelmeldung"* (`:239`) | Check A ist grün | **JA — und dieser Plan baut ihn nicht.** *(Namens-Kollision: mein „F7neu" ist die Sortier-Prüfung, nicht der damalige F7. Der Arbeitsname wird im Bau vergeben.)* |

**Das Fazit, nach der Kontra-Prüfung berichtigt:** von sechs Verwerfungen ist **eine überholt** (F2-Härte: 0 → 14), **eine halb** (Archivier-Verb: der billige Teil ja, der teure nein — und der teure bleibt beim Menschen) und **vier tragen unverändert**. Die vier werden hier **übernommen, nicht übergangen**. Insbesondere die stärkste: **der Härte-Marker kommt nicht zurück**, und mit ihm nicht das Versprechen „später hart". *Die erste Fassung schrieb „zwei überholt" und stützte das beim Archivier-Verb auf eine falsche Messung; das ist berichtigt.*

**Ein Nebenbefund, der die Bauart bestätigt** (aus dem Konzept, nachgemessen): die 2026-08-05 verworfenen Checks **F4, F5 und F6 existieren heute wieder** — und **alle drei sind erneut advisory** (`reno_doc_check.py:775`, `:1008`, `:1222`). *Der Melder kommt wieder, die Zähne bleiben draußen.* Das ist das Muster, das dieser Plan an genau drei benannten Stellen durchbricht — und nur dort.

---

## 7 · Bestandteil-Triage — was nicht gebaut wird

**Regel:** `muss` → bauen · `soll` → parken mit Trigger · `kann` → **verworfen**, nur mit klarem Trigger geparkt (`agents/_kernel.md`, `SYS-TRIAGE-01`). **Nur `muss` geht in den Bau.**

**Zur Verteilung — nachgezählt, nachdem der Plan-Gegencheck einen Zählfehler gefunden hat (Einwand 4).** Die erste Fassung führte sieben Bau-Etappen mit `muss` und zwei `soll` und nannte W5 als den Grenzfall, der *„im Gegencheck am ehesten fällt“*. **Er ist gefallen** — und weil **W1a und W1b zwei** Etappen sind, bleiben es trotzdem **sieben**. Marke für Marke aus den Etappen-Überschriften gezählt: **sieben `muss`** (W1a · W1b · W2 · W3 · W4 · W6 · W7) und **drei `soll`** (S1 · S2 · S3). *Die Zwischenfassung schrieb hier „sechs“ und unterschlug W7 in der Aufzählung — das ist der Zählfehler, den der Prüfer gefunden hat; die Etappen-Menge selbst war nie sechs.*

* **W5 → `soll` (S3).** Der Beleg für „Handarbeit umgeht die Maschine" ist widerlegt (§2.4a). Ohne ihn ist die Prüfung Absicherung gegen einen Fall, der einmal und innerhalb einer dokumentierten Kampagne auftrat — **genau die Kategorie, die der Kern als `soll` beschreibt.** Herabgestuft, mit allen fünf Park-Feldern unten.
* **W6** und **W7** sind nur **teilweise** `muss`: ihr vorwärtsgerichteter Teil ist es, ihr Altbestands-Teil hängt an Hans' Antwort (§12 Frage 1). Bei W6 ist dieser Anteil nach der Neuordnung **größer** als gedacht — sechs der sieben Zeilen sind Vorlage, nicht Handgriff.
* **Alle sieben `muss` einzeln gegen *„ohne das kein Ziel“* nachgeprüft:** **W1a**+**W1b** setzen Hans’ Vokabel-Entscheid um (ohne W1a bricht W1b die Arbeitsordner der anderen Reno-Sets) · **W2** die Rangfolge · **W3** die Auslöser-Pflicht · **W4** schließt die Halde · **W6** ist die Vorbedingung dafür, dass der Plan überhaupt sagt, was er meint · **W7** ist Hans’ wörtliche Vorgabe zur Stand-Zelle, deren Zielform in **0 von 65** Zeilen vorkommt. **Keine weitere fällt** — und ich schreibe das hin, statt vorsorglich noch eine herabzustufen, damit die Zahl gefälliger aussieht.

### Geparkt (`soll`) — mit allen fünf Park-Feldern; Park-Artefakt ist **diese Bauplan-Zeile**

| | **S1 — 160-Zeichen-Melder für die Stand-Zelle** | **S2 — „davon N zurückgestellt" in der Stand-Zelle** | **S3 — Tor auf `erledigt`-Zeilen im Plan** *(war W5)* |
|---|---|---|---|
| **Grund** | Nach W7 ist die Zelle durch ihre Form kurz; ein zusätzlicher Längen-Melder misst dann etwas, das nicht mehr passieren kann | Hans will sehen, wenn unten (Router-Triage) etwas zurückgestellt wird. Ob eine **Zahl** das leistet, weiß nur Hans | Der Beleg, auf dem das `muss` stand, ist widerlegt: die sieben Zeilen entstanden **nicht** durch Umgehung, sondern durch eine dokumentierte Einzelfall-Prüfung (`RENOVATION_ARCHIV.md:34-41`). Nach W4+W6 existiert der Zustand nicht mehr, den das Tor fangen soll |
| **Nutzen** | fängt einen Rückfall früher als F2 (160 statt 700) | die Verbindung nach unten wird sichtbar, ohne die Marken zu importieren | fängt einen Rückfall in die Halde (22 Zeilen über elf Tage, §1.9a), bevor die nächste Kampagne fällig wird |
| **Risiko-wenn-nicht** | gering — F2 fängt den Rückfall weiterhin, nur später | gering — die ⏸-Wellen stehen im Bauplan sichtbar, nur nicht in der Zeile | **mittel** — die Halde ist der einzige belegte Rückfall-Pfad; ohne Tor bleibt sie sichtbar nur für den, der zählt. Getragen, weil W4 sie für alles Maschinelle bereits verhindert |
| **Trigger** | eine Nachmessung nach W7 findet eine Stand-Zelle über 160 Zeichen | Hans beantwortet §12 Frage 5 mit „ja, als Zahl" | **nach W4+W6 liegt erneut eine Zeile mit Zustand `erledigt` im aktiven Plan**, ohne dass die Buchhaltung sie gerade gesetzt hat |
| **Review** | 2026-10-15 | 2026-10-15 | 2026-10-15 |

### Nachtrag S4 (`soll`) — Ampel-Status-Baupläne, nachgetragen 2026-09-04

**Herkunft:** Nebenbefund aus dem W7-Bau (§9 Nr. 11), belegt im W7-Audit (`glm-5.2`). Der Rechen-Kern `zaehle_welle_fortschritt` (`bauplan_lookup.py:344`, Marker-Liste `_CANON_MARKER` `:337`, Prüfung `:392`) zählt eine Wellenzeile nur, wenn ihre Status-Zelle einen der kanonischen Marker (✅🔜📋⏸🔶❓➡️) trägt. Baupläne, die ihre Wellen-Tabelle stattdessen mit **Ampel-Emoji** (🟢🟡🔴 u. a.) führen, liefern für diese Zeilen kein Y — die gerechnete „X von Y"-Zahl fällt **still zu niedrig** aus. Gemessen: **14 solcher Zellen im Bestand** (z. B. `BEFUNDAKTEN` „3 von 3" statt sachlich 4/4, weil dessen W4-Zelle 🟢 trägt). Betrifft **alle Bau-Sets**, deren Baupläne so aufgebaut sind — nicht nur Reno. Die drei eigenen Stand-Zellen dieses Plans sind korrekt (sie tragen kanonische Marker), deshalb `soll` und nicht `muss`: das W7-Ziel trägt auch ohne.

**Park-Artefakt ist diese Bauplan-Zeile** (S4 in der Wellen-Tabelle).

| Park-Feld | Wert |
|---|---|
| **Grund** | Die Fortschritts-Rechnung ist für Ampel-Baupläne still falsch-niedrig |
| **Nutzen** | ehrliche „X von Y"-Zahl auch für andere Sets |
| **Risiko-wenn-nicht** | andere Sets bekommen bei `--stand-rechnen` (`reno_doc_check.py:933`) auf ihre eigenen Ampel-Baupläne falsch-niedrige Zahlen, ohne Warnung |
| **Trigger** | ein Bau-Set stößt sich an einer falsch-niedrigen Zahl **oder** die Zielform (Stand-Zelle „X von Y Wellen") wird auf Bau-Sets ausgerollt |
| **Review** | 2026-10-31 |

**Zwei mögliche Richtungen — hier nur benannt, nicht entschieden:** **(a)** die Rechen-Logik erkennt Ampel-only-Status-Zeilen und meldet sie als *„nicht sauber rechenbar"* statt sie still niedrig zu zählen · **(b)** eine Form-Konvention verlangt kanonische Wellen-Marker in Wellen-Tabellen — näher an `SYS-DOCWACHT-01` (Form-Wächter). Welcher Weg: offen, gehört in die S4-Welle selbst.

### Verworfen (`kann`) — kommt nicht wieder ohne neuen Beleg

| Verworfen | Grund |
|---|---|
| **W1c — die Altform `ruht` aus dem Code entfernen** | Kein belegter Schaden. Der Alias steht in keinem Text, den Hans liest. Ihn zu entfernen riskiert genau den Bruch, gegen den W1a gebaut wird — elf Reno-Arbeitsordner mit eigenen Plan-Kopien. **Rückkehr nur, wenn ein Werkzeug `ruht` je *schreibt* statt liest** |
| **F2 zum Tor machen** | §4: misst das Symptom; erzeugt heute 14 Befunde ohne zulässigen Griff. Nach W7 fällt es voraussichtlich auf 0 — **dann ist die Frage eine Messung plus Hans' 700er-Entscheid, keine Bau-Etappe** |
| **Sortier-Verb auch für den Fahrplan der Sets A–F** (`plan/fahrplan/`) | Fremdes Revier (Set-D-Welt, `dokument_architektur.md:15`: getrennte Ordner, getrennte Werkzeug-Verträge). Ein Übergriff, kein Zuwachs |

---

## 8 · Was diese Welle NICHT tut

* **Keine Übertragung der Marken `muss`/`soll`/`kann` auf Ticketzeilen.** `SYS-TRIAGE-01` legt seine Maschinen-Einheit ausdrücklich fest: *„**Maschinen-Einheit = die Bau-Etappe im Bauplan-Ebene-B-Format** — **genau eine `notwendigkeit:`-Marke je Etappe**"* (`KONZEPT_SYS-TRIAGE-01.md:116`). Dieselbe Tabelle ordnet die **D-Stufen** der Ebene *„Ticket / Initiative"* zu und beantwortet die Spalte *„Reicht bis zum Plan-Bestandteil?"* mit **nein** (`:71`) — die zwei Achsen sind dort bewusst getrennt. Und das Konzept begründet die Trennung namentlich: *„Die Marke misst **Notwendigkeit fürs Ziel** — das ist eine **andere Achse** als **Priorität/Dringlichkeit** (P0–P3, „was zuerst")… die beiden Achsen sind unabhängig"* (`:102`, klassische Severity-vs-Priority-Trennung). **Die Ticketzeile führt bereits die Dringlichkeits-Achse in Spalte `D`.** Eine zweite Marke daneben brächte genau die zwei Achsen in eine Tabelle, die das Konzept auseinanderhält. Nachgemessen: **kein Code liest `notwendigkeit`** — die zwei Treffer im Repo stehen in `scripts/adapter_puls.py:1098` und `:2024` und meinen ein anderes Wort.
* **Kein `aktiv`-Feld.** Hans hat es zurückgezogen (*„aktiv kann auch wieder raus … Halten wir es einfach"*), und der Vertrag verbietet es begründet: *„Ein von Hand gepflegtes `aktiv` wäre eine zweite Wahrheit neben dem Claim, und bei Widerspruch wüsste niemand, welche gilt"* (`REFERENZ_Ticketzeilen-Vertrag.md:84-87`). **Beides sagt dasselbe.**
* **Kein Härte-Marker, keine Umschalt-Zusage.** §6.
* **Keine Änderung an der Claim-Mechanik** und keine an der Team-Hotspot-Regel (`RENOVATION.md:218-220`).
* **Kein Form-Wächter für Reno-Baupläne/-Konzepte** (Hans-Direktive 2026-08-18, Griffe a/b/c) — er bleibt bei `SYS-DOCWACHT-01` offen. *Bis zum Umzug am 2026-08-28 hieß das hier „kein Teil 1 des Konzepts"; seither ist Teil 1 ein eigenes Ticket, der Satz gilt unverändert.*
* **Kein Anfassen fremder Papiere.** Nur die Zeile, und die nur im gedeckten Umfang.
* **Keine Reparatur der in §9 gemeldeten Fremd-Befunde.**

### ⚠ SCOPE-ÄNDERUNG

*Neu geschrieben beim Papier-Umzug am 2026-08-28 (`W-PLANORDNUNG-UMZUG`). Die vorherige Markierung deckte nur einen Teilaspekt (`RENOVATION_PLAN` als Änderungsziel) und ließ die **Herausnahme** unmarkiert, obwohl `docs/rules/scope_control.md` §2 sie ausdrücklich verlangt.*

**`rein` — was `SYS-PLANORDNUNG-01` von jetzt an trägt.**
Die **sieben Bau-Etappen** dieses Plans (W1a · W1b · W2 · W3 · W4 · W6 · W7, alle `notwendigkeit: muss`) und die drei geparkten Bestandteile (S1 · S2 · S3). **Der Datei-Zuwachs, benannt:** `docs/renovation/RENOVATION_PLAN.md` wird vom **Prüfgegenstand** zum **Änderungsziel** — vier Etappen fassen den Plan an (W1b 15 Zustands-Zellen · W2 Zeilen-Reihenfolge · W6 7+6 Zeilen · W7 Stand-Zellen). Dazu `scripts/reno_doc_check.py` · `scripts/reno_abschluss.py` · `scripts/reno_orient.py` · `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md` · `docs/renovation/referenz/REFERENZ_Doc-Vorlagen.md` plus Tests. Vollständige Liste mit Mit-Führern: §„Berührte Dateien".
**Grund:** Hans' Vorgaben vom 2026-08-28 verlangen genau das — Rangfolge, Auslöser, Erledigtes raus, Stand-Zelle neu. Ohne den Plan als Änderungsziel ist keine davon ausführbar. Das Vorgänger-Konzept hielt bis dahin fest: *„Auch `docs/renovation/RENOVATION_PLAN.md` bleibt draußen — bewusst. Teil 2 macht die Ticketzeile zum **Prüfgegenstand**, nicht zum Änderungsziel dieses Tickets"* (heute `KONZEPT_SYS-PLANORDNUNG-01.md` §„Berührte Dateien"; bis zum Umzug `KONZEPT_SYS-DOCWACHT-01.md:260`).
**Das ist vorlagepflichtig und wird hiermit vorgelegt** — keine Router-Entscheidung. Sie hängt mit §12 Frage 1 zusammen und wird sinnvoll mit ihr zusammen entschieden.

**Herausnahme — was hier ausdrücklich NICHT gebaut wird (ebenfalls markierungspflichtig, `scope_control.md` §2).**
Der **Form-Wächter für Reno-Baupläne und -Konzepte** — Hans' Ursprungsauftrag vom 2026-08-18 mit den drei Kandidaten-Griffen a/b/c — ist **aus dem Scope dieses Tickets heraus** und bleibt bei **`SYS-DOCWACHT-01`** (Zustand `offen`, kein Bau-Go).
**Wert: `rein` bei `SYS-DOCWACHT-01`, `raus` hier** — kein `verworfen` und kein `geparkt`: der Auftrag lebt weiter, nur an anderer Stelle, mit eigenem Konzept und eigener Ticketzeile. **Kein Park-Artefakt nötig**, weil nichts geparkt wird.
**Grund:** Hans-Entscheid 2026-08-28 (*„Kannst du den Plan hier nicht einfach umbenennen?"*), gestützt auf den Befund, dass null von sieben Etappen dieses Plans den Ursprungsauftrag bauen. Herleitung: §„Herkunft" im Kopf.

**⚠ Strittig — Abtretung liegt bei Hans: die W4-Änderung an `scripts/reno_abschluss.py`.**
W4 (Schritt 0 Schreibreihenfolge + Zeilen-Zug) fasst `scripts/reno_abschluss.py` **genau dort** an, wo `SYS-ABSCHLUSS-DIRIGENT-01` D1 die Buchhaltung gebaut hat (`8bd6edfbf`, `buchhaltung_anwenden`/`buchhaltung_planen`). **Sachlich gehört diese Änderung zu `SYS-ABSCHLUSS-DIRIGENT-01` — Owner `set-r-7`, also fremd.**
**Wert: `strittig`.** set-r-6 **entscheidet das nicht selbst**: eine Abtretung gilt erst mit Hans-Zustimmung **und** abgesetztem Handoff (`handoff_engine`). Bis dahin steht W4 in diesem Plan, ohne Anspruch auf die Datei.
**Zwei Wege, ausgepreist:** **(A)** W4 bleibt hier und wird vor dem Claim über das Board mit `set-r-7` sequenziert — kurzer Weg, aber zwei Sets an derselben Funktion. **(B)** W4 wird an `SYS-ABSCHLUSS-DIRIGENT-01` abgetreten — sauberer Schnitt, aber dieser Plan verliert seine tragende Etappe und hängt an einem fremden Fahrplan. **Hans entscheidet.**

*Kein `verworfen`, kein `geparkt` an Scope-Substanz. Die drei `kann`-Verwerfungen in §7 sind **Bestandteil**-Triage, nicht Scope.*

---

## 9 · Nebenbefunde — gemeldet, nicht repariert

Beim Lesen gefunden. **Keiner dieser Punkte wird hier angefasst** — 1–6 stammen aus der Plan-Phase (die nur zwei Papiere schreiben durfte), 7–10 aus dem Bau von W1a/W1b, 11 aus dem Bau von W7.

1. **Der Tor-Summen-Kommentar ist falsch.** `reno_doc_check.py:2826` sagt *„Check F/F2/F3/G zählen bewusst NICHT mit"* — tatsächlich zählen **auch F4, F5 und F6** nicht mit; sie stehen schlicht nicht in `objektiv = len(a)+len(b)+len(c_alt)+len(d)+len(h)` (`:2827`). Wer den Kommentar liest, hält drei Prüfungen für scharf, die es nicht sind. **Triage: B — Folgepunkt.** Wird von W4/W5 ohnehin berührt und ist dort mitzuziehen.
2. **Der Archiv-Stempel bei `SYS-SKILL-SKRIPT-01` ist von Hand entfernt worden** (§1.10, `1fd476ef7`). **Triage: B** — löst sich mit W6(a) auf.
3. **`F3` akzeptiert `?` als Dringlichkeit.** Drei Zeilen tragen `D = ?`, und F3 meldet trotzdem *„65 Ticket(s) mit vollständigen Pflichtfeldern"* — die Prüfung testet auf **leer**, nicht auf **gültig** (`:710-712`, `F3_PFLICHTFELDER` `:637`). Bei `Zustand` prüft sie den Wertebereich (`:717-719`), bei `Dringlichkeit` nicht. **Triage: C — Beobachtung.** Ein Wertebereich für `D` wäre ein Einzeiler, gehört aber nicht in diese Welle, solange Hans die drei `?` nicht entschieden hat (§12 Frage 4).
4. **`SYS-KODIERUNG-01` trägt Zone `?`** und wird von F5 gemeldet (`RENOVATION_PLAN.md:79`) — `?` ist keiner der sechs zulässigen Werte. Owner ist set-r-6; die Zeile gehört uns. **Triage: B — Folgepunkt**, eigene Zeilenpflege, kein Bau.
5. **Der Vertrags-Satz *„Kein Erzeuger liest jemals `Stand`"*** (`REFERENZ_Ticketzeilen-Vertrag.md:92-94`) ist bereits heute nur mit zwei Ausnahmen wahr (Review-Datum, `D1:`) — und W7 fügt eine dritte hinzu. **Triage: B** — wird in W7 als Vertragsänderung mitgezogen, nicht stillschweigend übergangen.
6. **Die Zahl „79 Ticketzeilen" im Konzept war RICHTIG — meine erste Korrektur war der Fehler.** Die erste Fassung dieses Bauplans erklärte sie für falsch und *„nicht rekonstruierbar"*. Beim Nachmessen für die Kontra-Prüfung ist sie rekonstruiert: Der Plan trug bis Commit `59a6ae170` (2026-08-28) **exakt 79 Ticketzeilen mit 23 erledigten**; erst der Ordnungs-Durchgang desselben Tages zog 16 davon (`ff8f4a928`, 79 → 63), zwei neue Tickets brachten ihn auf 65. **Das Konzept hat lediglich zwei Messmomente vermischt** — die Grundgesamtheit 79 vor dem Zug, den Zähler 14 danach. Vor dem Zug waren es **12 von 79**. **Triage: A für dieses Ticket** — im Konzept berichtigt, samt Rücknahme meiner eigenen Falsch-Korrektur.

7. **Zwei Selbsttests von `reno_orient` sind seit `SYS-ZONEN-01` rot, unbemerkt.** `parse_tickets Golden byte-genau` und `parse_tickets Golden 8-Spalten byte-genau` vergleichen die Leser-Ausgabe **byte-genau** gegen eine Erwartung, die das Feld `zone` nicht kennt — `_TICKET_FELDER` trägt es aber seit E3. `reno_orient selftest` meldet seither exit 1, unabhängig von jeder späteren Änderung. **Belegt:** die zwei Goldens stehen im W1a-Diff nachweislich nicht (`git diff -U0 scripts/reno_orient.py | grep golden` → leer), und `zone` steht schon auf `HEAD` in `_TICKET_FELDER:127`. **Triage: B — Folgepunkt**, gehört dem Test-Eigentümer von `SYS-ZONEN-01`, nicht dieser Welle: Fixture-Schuld, kein Vokabel-Problem. **Folge, solange es steht:** `reno_orient selftest` taugt nicht als Grün-Signal — wer ihn benutzt, muss die zwei Namen kennen.
8. **`tests/test_docarchiv_altpfad.py::test_3_ohne_umbenennung_bit_gleich_wie_vorher` ist flatterig.** Im ersten vollen Durchlauf nach W1a rot, einzeln grün, im zweiten vollen Durchlauf wieder grün — der Test byte-vergleicht zwei Läufe gegen **echtes git**. **Kontrolliert nachgemessen 2026-08-29** statt vermutet: derselbe 11-Datei-Ausschnitt (`test_af_dirigent` … `test_docarchiv_altpfad`) fällt in einem Arbeitsbaum auf dem Commit **vor** W1a **genauso** um (3 rot, davon dieser Test) wie im gebauten Stand. Der Test ist also **reihenfolge-abhängig**, nicht W1a-abhängig. Im Fehlerbild ist `alt_lauf.ausgabe` **leer** und `neu_lauf.ausgabe` voll — ein Fassungs-Problem des Test-Gerüsts (`capsys`), kein Unterschied im Ablauf. **Triage: C — Beobachtung**, gehört dem Eigentümer von `test_docarchiv_altpfad.py`. Wer ihn rot sieht, prüft zuerst den Ausschnitt, nicht den Code.
9. **`REFERENZ_Doc-Vorlagen.md` §5b bleibt bei `ruht` — die Kurzfassung läuft dem Volltext davon.** W1b nennt die Datei ausdrücklich (`:47`, `:181`, `:189`, `:191`), sie steht aber **nicht in der Anmeldung dieser Welle**; angefasst wird sie deshalb nicht. Das Muster *Kurzfassung + Volltext* ist im Haus gewollt (`REFERENZ_Ticketzeilen-Vertrag.md` §E2c) — genau deshalb ist die Divergenz eine Schuld: der Vertrag sagt `geparkt`, die **normative** Kurzfassung sagt `ruht`. **Triage: A für dieses Ticket — W1b ist damit unvollständig** (zwei der drei Papiere umgestellt). Nachzuziehen in einer Welle, die `REFERENZ_Doc-Vorlagen.md` mit anmeldet. — **✅ ERLEDIGT 2026-09-01 (Welle `W-NACHZUG-KONSISTENZ`):** `REFERENZ_Doc-Vorlagen.md` `:47/:181/:189/:191` auf `geparkt` umgestellt, `ruht` als dokumentierter Alias; W1b damit vollständig (3/3 Papiere).
10. **Eine Stand-Zelle des eigenen Tickets ist nach den Entscheiden vom 28.08. veraltet.** `SYS-DOCWACHT-01` trägt weiter *„D-Stufe bei Hans"*, obwohl sie mit `D2` entschieden ist. Die Auflage dieser Welle deckt nur die Zustands- und die zwei D-Stufen-Zellen (plus das `D1:`-Präfix), also bleibt der Satz stehen. **Triage: B — Folgepunkt**, eigene Zeilenpflege in W7.
11. **Baupläne mit Ampel-Status statt kanonischer Marker rechnen zu niedrig.** Der Rechen-Kern (B1, `bauplan_lookup.py:337` `_CANON_MARKER`) zählt eine Wellenzeile nur, wenn ihre Status-Zelle einen der kanonischen Marker (`✅ 🔜 📋 ⏸ 🔶 ❓ ➡`) trägt; ein Bauplan, der seine Wellen-Tabelle stattdessen mit **Ampel-Emoji** (🟢🟡🔴) führt, liefert für diese Zeilen kein Y — die gerechnete Zahl fiele zu niedrig aus. Bei den heute verlinkten Baupläne unkritisch (sie tragen die kanonischen Marker), aber ein Rückfall-Pfad, sobald ein neuer Bauplan die Ampel-Form wählt. **Triage: B — Folgepunkt** (eigenes Ticket): entweder Ampel-Emoji in `_CANON_MARKER` aufnehmen oder ein Melder, der Ampel-only-Wellen-Tabellen anmahnt. Gefunden beim W7-Bau, nicht repariert.

---

## 10 · Kontra-Prüfung `WFB-KONTRA-01` — Angriff und Verteidigung

**Gelaufen:** 2026-08-28, zwei nativ-fremde Prüfer, beide mit auswertbarem Urteil. **Elf Angriffspunkte** (neun Bau-Bestandteile, zwei Park-Bestandteile, dazu je ein Gesamt-Einwand). **Kontra ist kein Tor, sondern Beweislast:** jeder Punkt wird hier schriftlich beantwortet — `gestrichen` · `gehalten` (mit Beleg) · `strittig an Hans`. **Genau einmal pro Plan; nach dieser Überarbeitung läuft sie nicht erneut.**

**Bilanz: 1 gestrichen · 9 gehalten · 1 strittig an Hans.** Der eine gestrichene Punkt hat den Plan an seiner wichtigsten Stelle verändert — er hat aus „Altbestand räumen" ein „Altbestand richtig etikettieren" gemacht.

### 10.1 Der bindende Einwand — beide Prüfer unabhängig, zu W5 und W6

**Angriff, Prüfer 1 (`kimi k3`), zu W6 — wörtlich:**

> *„W6 → **falsch gedacht** — Die Problemannahme ‚sieben fertige Zeilen liegen unbemerkt im Plan, der Handbetrieb ist nicht eingetreten' ist belegt falsch: `RENOVATION_ARCHIV.md:29-41` dokumentiert, dass der Handbetrieb zuletzt am 2026-08-10 und erneut **am selben Messtag 2026-08-28** lief, 16 Zeilen zog und genau diese sieben **nach Einzelprüfung bewusst stehen ließ**, weil jede offene Arbeit ohne anderes Zuhause trägt (`:34`); drei davon ausdrücklich ‚**ohne Archiv-Eintrag**' (`:39`, `:40`, `:41` — u. a. `SYS-SKILL-SKRIPT-01` mit drei ungelösten Punkten inkl. belegtem `rehydrate-index`-Blindfleck `session_briefing.py:1373-1376`), sodass W6(a) an seiner eigenen Weg-B-Vorbedingung scheitert oder dokumentierte offene Arbeit verwaist."*

**Angriff, Prüfer 1, Gesamt-Einwand — wörtlich:**

> *„Die Falsifikation des Vorgängers (§6) und die `muss`-Begründung von W6 stehen auf der Behauptung, sieben `erledigt`-Zeilen lägen seit bis zu zwölf Tagen unbemerkt herum, weil der Handbetrieb nicht stattfinde — dabei lief er am 2026-08-28 selbst und hat genau diese sieben Zeilen mit je benanntem Grund bewusst behalten (`RENOVATION_ARCHIV.md:29-41`), ein Eintrag, den der Plan für die Befugnis (`:31`) sogar **zitiert, dessen Zeilen 34–41 aber übersieht**. Damit ist W6 in seiner jetzigen Form nicht ‚Altbestand räumen', sondern **das Umwerfen einer dokumentierten Gleichtags-Entscheidung**, und die Vorgänger-Verworfen-Tabelle ist für den Archivier-Punkt nur halb so eindeutig überholt, wie der Plan behauptet."*

**Angriff, Prüfer 2 (`gpt-5.5`), zu W5 und W6 — wörtlich:**

> *„W5 → **falsch gedacht** — Ein Tor ‚jede `erledigt`-Zeile im Plan ist Fehler' würde heute sieben bewusst stehen gelassene Zeilen blockieren, obwohl das Archiv sie ausdrücklich wegen offener Arbeit ohne Zuhause ausnimmt (`RENOVATION_ARCHIV.md:34-41`)."*
> *„W6 → **falsch gedacht** — Der Altbestand ‚7 erledigte Zeilen raus' ist nicht gedeckt: dieselben sieben wurden nach dem 16-Zeilen-Durchgang bewusst nicht gezogen, weil ihre Restarbeit sonst spurlos würde."*
> *„Der Plan braucht **vor Bau eine sauberere Zustandslogik für ‚erledigt, aber Rest offen'**, sonst ist der Tor-Bauteil sachlich falsch."*

#### Antwort — `gestrichen`, in drei Teilen

**Teil 1 — die Tatsachenbehauptung: `gestrichen`, ersatzlos.** Der Satz *„der Handbetrieb ist git-gemessen nicht eingetreten"* ist falsch und steht nicht mehr im Papier. **Nachgemessen** (§1.9a): er lief am 2026-08-10 und am 2026-08-28; der Durchgang vom 28.08. zog **16 von 23** Zeilen (`ff8f4a928`, *„RENOVATION_PLAN: 16 erledigte Ticketzeilen ins Archiv gezogen (23 → 7)"*) und behielt die sieben nach Einzelprüfung. Die Prüfer haben belegt widersprochen; der Beleg steht gegen mich. **Der Fehler ist keine Auslegungsfrage, sondern eine nicht gelesene Stelle in einem Dokument, das dieser Plan an anderer Stelle zitiert.**

**Teil 2 — die Folge für W6: der Etappen-Zuschnitt hat sich geändert.** W6 hieß *„7 fertige Zeilen raus"*. Das hätte, wie Prüfer 1 schreibt, eine Gleichtags-Entscheidung umgeworfen und wäre bei dreien an Weg B gescheitert. **W6 zieht jetzt keine dieser sieben Zeilen.** Es korrigiert ihr **Etikett** nach Hans' eigenem Dreisatz (§2.4): Rest ist Arbeit → `geparkt` mit Auslöser · Rest ist Wissen → Wissen retten, dann archivieren · kein Rest → archivieren. Fünf der sieben bleiben als `geparkt` im Plan, eine braucht zuvor einen Archiv-Eintrag, eine ist nach meiner Lesart restlos. **Die Substanz der Entscheidung vom 28.08. bleibt damit vollständig erhalten — kein Ticket verliert seine Restarbeit aus dem Blickfeld.**

**Teil 3 — die Zustandslogik, die Prüfer 2 verlangt: sie ist da, sie braucht keinen neuen Zustand.** *„Erledigt, aber Rest offen"* ist nach Hans' Vorgabe **kein erledigtes Ticket**, sondern ein geparktes. Der Vertrag hat das Feld dafür. Die sieben Zeilen sind damit **kein Ausnahmezustand, den ein Tor umgehen müsste, sondern sieben falsch etikettierte Zeilen**. Ausgeschrieben in §2.4 und §2.4a, Ticket für Ticket, samt der vier Fälle, in denen der Weg **nicht** gangbar ist, weil der Rest einem fremden Set gehört.

**Und die Folge für W5: `gestrichen` als Bau-Etappe.** Prüfer 2 hat recht, dass ein Tor nicht gegen einen dokumentierten Zustand laufen darf. **Ich löse das nicht mit einer benannten Ausnahme im Tor** — eine Ausnahmeliste ist der Anfang dessen, was der Bestand als *„routinemäßig übergangen"* kennt (`KONZEPT_SYS-HAERTE-01.md:22`). Ich löse es, indem W6 den Zustand auflöst. **Damit fällt zugleich die `muss`-Begründung von W5**: sie stand auf der Behauptung, die sieben seien durch Umgehung entstanden. Das ist widerlegt. W5 ist auf `soll` herabgestuft und als **S3** geparkt (§7) — mit Trigger und Review. **Der Plan schlägt jetzt zwei neue Tore vor, nicht drei.**

**Was ich nicht kippe, obwohl es naheläge:** W4 bleibt `muss`. Prüfer 1 zeigt, dass der Handbetrieb funktioniert — er zeigt nicht, dass er ausreicht. Die Halde zwischen zwei Kampagnen lag **elf Tage bei 22 erledigten Zeilen von 71–77** (17.–27.08., §1.9a). W4 rührt an die Entscheidung nicht: es zieht die Zeile **nur** in dem Lauf, in dem die Buchhaltung gerade selbst archiviert hat und die Entscheidung schon gefallen ist. *Der Vorgänger-Satz „der teure Teil ist Menschenarbeit" ist damit nicht widerlegt, sondern übernommen* — §6 ist entsprechend von „beide Hälften überholt" auf **„eine Hälfte"** berichtigt.

### 10.2 Die neun gehaltenen Punkte

**Zu diesen neun haben beide Prüfer den Bestandteil `behalten` — es liegt kein Angriffstext vor, der zu zitieren wäre.** Das steht hier trotzdem, weil Kontra Beweislast ist und ein stilles „kein Einwand" nicht nachprüfbar wäre. Aufgeführt ist jeweils der Beleg, den die Prüfer **selbst nachgemessen** haben:

| Bestandteil | Urteil | Beleg, den die Prüfer nachgemessen haben |
|---|---|---|
| **W1a** tolerante Zustands-Auflösung | `gehalten` | `reno_doc_check.py:639` — `F3_ZUSTAENDE = ("offen", "ruht", "erledigt")` ist eine harte Vokabel-Liste; `reno_abschluss.py:442` — `_RETTUNG_OFFEN = ("offen", "ruht")` ist die tor-relevante zweite. Zwei Leser, ein Wort |
| **W1b** Daten + Verträge migrieren | `gehalten` | die Definition selbst ist eine Gleichsetzung (`REFERENZ_Ticketzeilen-Vertrag.md:80`), und das Regel-Doc schreibt längst „geparkt" (`dokument_architektur.md:77`) |
| **W2** Sortierung als gerechnetes Verb + Tor | `gehalten` | `reno_orient.py:2560` — die einzige Sortierung im Haus ist eine **Anzeige**-Sortierung nach Greifbarkeits-Rang und berührt die Datei nicht. Es sortiert niemand, und es prüft niemand |
| **W3** Auslöser-Pflicht, eng geschnitten | `gehalten` | der Kontrollfall in derselben Zelle: Review-Datum bewacht (`reno_doc_check.py:722`) → 15/15 · Auslöser unbewacht → 7/15 |
| **W4** Buchhaltung zieht die Zeile | `gehalten` | kein Code entfernt je eine Planzeile; `buchhaltung_anwenden` ersetzt per Index (`reno_abschluss.py:1199-1205`) |
| **W6** Altbestand *(Zuschnitt geändert, Bestandteil gehalten)* | `gehalten` | siehe 10.1 — der Bestandteil bleibt, sein Inhalt ist neu |
| **W7** Stand-Zelle auf die Zielform | `gehalten` | 0 von 65 Zeilen tragen „X von Y Wellen"; 47 von 65 Stand-Zellen liegen über der vertraglichen 160er-Grenze, die niemand prüft |
| **S1** 160-Zeichen-Melder (`soll`, geparkt) | `gehalten` als Park | keine eigene Prüfung; F2 fängt den Rückfall später |
| **S2** „davon N zurückgestellt" (`soll`, geparkt) | `gehalten` als Park | die ⏸-Marker existieren als Pflicht (`dokument_architektur.md:38`); nur die Anzeige fehlt |

**Ein Beleg der Prüfer, der den Plan an einer Stelle bestätigt, die er selbst gefunden hatte:** `reno_doc_check.py:1364-1370` — der F6-Befund lautet *„`{papier}` liegt aktiv, das Ticket ist `{F6_ZUSTAND}`"*. Er meldet ausschließlich über das **Papier**, nie über die **Zeile**. Deshalb steht F6 auf 🟢, während sieben `erledigt`-Zeilen im Plan liegen (§1.9). **Dieser Befund überlebt die Kontra-Prüfung unverändert** — er ist nur nicht mehr die Begründung für ein Tor, sondern für den Park-Eintrag S3.

### 10.3 Was strittig an Hans geht

**`strittig an Hans` — die Befugnis, und zwar in einer schärferen Form als vor der Kontra-Prüfung.** Der Einwand hat eine Deckung zerstört, auf die sich die erste Fassung gestützt hatte: sie las die Hans-Befugnis vom 28.08. (*„du darfst auch fremde Tickets umziehen, wenn diese erledigt sind"*, `RENOVATION_ARCHIV.md:31`) als Deckung für alle sieben Zeilen. **Nach dem Dreisatz sind sechs von ihnen nicht erledigt — damit greift die Befugnis für sie nicht**, und außerdem wird nicht *umgezogen*, sondern *umetikettiert*, was die Befugnis wörtlich nicht nennt. Vier der sieben gehören fremden Sets, eine berührt zusätzlich ein drittes. **Nur eine einzige (`SYS-AKTENMAENGEL-01`, ownerlos) ist ohne neue Befugnis anfassbar.** Das ist keine Formalie mehr, sondern die Sperre, an der W6 zu 6/7 hängt — ausformuliert als **§12 Frage 1**, dort um den Fall *„umetikettieren statt umziehen"* erweitert.

---

## 11 · Plan-Gegencheck `WFB-PLAN-01` — Runde 1, Einwände und Antworten

**Gelaufen:** 2026-08-28, Runde 1. **Ein Prüfer mit auswertbarem Urteil (`gpt-5.6-sol`): NO-GO mit vier Einwänden.** Der zweite Prüfer fiel **ohne Urteil** aus (Prozessfehler, Bild C) und ist in `docs/befunde/MEMO_Pruefer-Ausfaelle.md` eingetragen — **ein Ausfall ist kein Einwand** und zählt weder für noch gegen den Plan (`agents/_kernel.md`: *„Werkzeug-Ausfall ist kein Einwand"*).

**Gelesen werden die Einzel-Urteile, nicht der Gesamt-Exit.** Alle vier Einwände nennen eine konkret falsche Aussage mit Code-Beleg und binden damit. **Die vorliegende Fassung ist Runde 2 — die letzte, die die Regel erlaubt.** Was danach strittig bleibt, geht als blockierter Entscheidungspunkt an Hans (§12), nicht in eine dritte Runde.

**Bilanz: 2 übernommen · 1 zur Hälfte übernommen, zur Hälfte gehalten + an Hans · 1 übernommen (Konsistenz).**

### 11.1 Was der Prüfer bestätigt hat — Beleglage, die dem Plan gehört

Das steht hier, weil es geprüfte Substanz ist und nicht noch einmal erhoben werden muss:

* **Alle Kernzahlen stimmen**, gegen den Bestand nachgemessen: **65** Ticketzeilen · **43/15/7** (`offen`/`ruht`/`erledigt`) · **6** D1 · **518** Inversionen gegen den Vertrags-Schlüssel · **47** Stand-Zellen über 160 Zeichen · **14** Zeilen über 700 · längste Stand-Zelle **1.600** · längste Zeile **1.887**.
* **Die `ruht`-Leser sind vollständig gefunden** — `reno_doc_check.py:639,722,921` · `reno_orient.py:684,802` · `reno_abschluss.py:442`. **Kein übersehener produktiver Leser.** Das ist die Abnahme-Bedingung von W1a, und sie ist damit fremd bestätigt.
* **Für das Sortier-Tor (W2/F7neu) sind am heutigen Bestand keine Falschalarme erkennbar.**

### 11.2 Einwand 1 — die Schreibreihenfolge · **übernommen**

**Wörtlich:**

> *„Der Plan behauptet ‚Archiv-Eintrag zuerst, Papiere, Zeile zuletzt' und sagt, die Kette laufe bereits so (`BAUPLAN_SYS-DOCWACHT-01.md:506-512`). Tatsächlich verschiebt `buchhaltung_anwenden` **zuerst die Papiere, schreibt danach den Plan und erst anschließend das Archiv** (`reno_abschluss.py:1265-1279`). Ersetzt W4 den Plan-Stempel dort durch Löschen, kann die Zeile bei einem Fehler **vor** dem Archiv-Schreiben verschwinden. Die notwendige Umstellung der realen Schreibreihenfolge fehlt somit im Plan."*

*Zitat-Vermerk (Umzug 2026-08-28): Der Prüfer las das Papier unter seinem damaligen Namen und zitiert es als `BAUPLAN_SYS-DOCWACHT-01.md:506-512`. **Das Zitat bleibt wörtlich stehen** — gemeint ist diese Datei, Abschnitt §3, Etappe W4. Zeilennummern aus Prüfer-Zitaten beziehen sich auf den Prüfstand vom 2026-08-28.*

**Antwort: `übernommen`, vollständig — das ist der schwerste der vier und er trifft.** Selbst nachgemessen: `buchhaltung_anwenden` schreibt **(1) Papiere → (2) `plan_neu` → (3) `archiv_neu`** (`reno_abschluss.py:1265-1281`). **Der Plan wird vor dem Archiv geschrieben.** Der Docstring begründet ausschließlich die Trennung *Umzüge vor Doc-Texten* (`:1245-1249`) und schweigt zur Reihenfolge der zwei Doc-Texte untereinander. Heute ist das folgenlos, weil Schritt 2 nur stempelt; mit W4 wäre es genau der Verlustzustand, den Weg B ausschließen soll.

**Was sich im Plan geändert hat:** W4 hat einen **Schritt 0** bekommen — *die Schreibreihenfolge umstellen, `archiv_neu` vor `plan_neu`* —, und er steht **vor** dem Zeilen-Zug, mit dem ausdrücklichen Satz, dass ohne ihn der verbotene Zustand eingebaut würde (§3, W4). Die Falschaussage *„eine Kette, die genau so schon läuft"* ist gestrichen; die tatsächliche Reihenfolge steht als Code-Block im Papier und zusätzlich als berichtigter Befund in §1.9. Die Erfolgsmessung hat eine neue Bedingung (0) bekommen, die genau diesen Ausfall provoziert. **Nebenwirkung benannt:** `tests/test_dirigent_d1.py` prüft die heutige Folge und ist mitzuziehen.

### 11.3 Einwand 2 — die W4-Begründung · **übernommen**

**Wörtlich:**

> *„Die Aussage, ein Wiederholungslauf breche wegen der verschwundenen Zeile ab, ist falsch. `buchhaltung_planen` erzeugt zwar intern Exit 2 (`reno_abschluss.py:1035-1040`), doch **der Aufrufer behandelt das ausdrücklich als ‚Buchhaltung ausgelassen' und lässt den Abschluss weiterlaufen** (`reno_abschluss.py:1375-1380`). Damit ist die zentrale Begründung von W4 in `:515-521` nicht der tatsächliche Ablaufvertrag."*

**Antwort: `übernommen`.** Beide Stellen selbst gelesen. `buchhaltung_planen` setzt `exit = 2` über `stop()` (`:1014-1017`, `:1035-1040`) — der Aufrufer druckt *„⚠ AUSGELASSEN (Urteil 2) … die Buchhaltung von Hand nachziehen. Der Abschluss läuft weiter (Publish der Welle bleibt unberührt)."* und gibt `None, False` zurück (`:1375-1381`). **Der Lauf bricht nicht.** Meine Formulierung *„ohne den W4 jeden Abschluss bricht"* war falsch und ist gestrichen.

**Trägt W4 ohne diese Stütze? Ja — und das steht jetzt ausdrücklich im Papier.** W4 stand nie allein auf ihr. Es trägt auf **(a) der Halde** — der Bestand erledigter Zeilen lag **elf Tage bei 22 von 71–77** (17.–27.08., git-gemessen, §1.9a), weil zwischen zwei Handbetriebs-Kampagnen niemand räumt — und **(b) darauf, dass die Maschine an dieser Stelle ohnehin steht**: sie hat archiviert, den Eintrag geschrieben und gestempelt und lässt die Zeile liegen, obwohl in diesem Lauf niemand mehr etwas zu entscheiden hat. **Bein (a) allein würde tragen.**

**Der dritte Fall bleibt trotzdem im Bau, mit korrigierter Begründung:** ein Wiederholungslauf **vor** dem Transport meldet *„AUSGELASSEN … von Hand nachziehen"* für Arbeit, die die Maschine selbst schon vollständig erledigt hat. Das ist ein **Falschalarm auf einer korrekten Maschine** — und der Bestand kennt den Befund, dass solche Alarme routinemäßig übergangen werden. **Er ist damit eine Sauberkeits-Anforderung, keine Sicherheitsbedingung; die Sicherheitsbedingung ist Schritt 0.**

### 11.4 Einwand 3 — der vierte Fall · **zur Hälfte übernommen, zur Hälfte gehalten — und an Hans**

**Wörtlich:**

> *„Der Plan weist selbst zwei Tickets als ‚fertig, aber nicht archivierbar' aus, weil lebende Verweise sonst brechen (`:303-306`; Bestand `RENOVATION_PLAN.md:33,83`). Diese fallen **nicht** sauber unter ‚kein Rest → sofort archivieren', trotzdem behauptet der Plan anschließend, es brauche keinen weiteren Zustand (`:389`, `:777`). Entweder ist die notwendige Verweisbereinigung Restarbeit und die Tickets werden `geparkt`, oder der vierte Zustand muss geregelt werden; derzeit bleibt die Zustandslogik widersprüchlich."*

**`gehalten` — der Teil zum vierten Zustand.** Verweisbereinigung **ist** Arbeit; damit greift Weg 1 des Dreisatzes und es braucht **keinen** vierten Zustand. Einen zu bauen wäre zudem gegen Hans' Vorgabe vom selben Tag (*„hier werden wieder neue Begriffe erfunden"*). **Beleg: der Dreisatz ist Hans' eigener Wortlaut** (§2.4), und `geparkt` ist das Feld, das der Vertrag dafür führt.

**`übernommen` — der Teil zur Widersprüchlichkeit.** Der Plan hat behauptet, die Zustandslogik sei damit vollständig. **Sie ist es nicht.** Ein gültiger Park verlangt einen **Trigger** (`agents/_kernel.md`, fünf Pflichtfelder), und bei diesen zwei Tickets hängt der Auslöser an einer Handlung, die **niemandem gehört**: die zitierenden Papiere liegen bei `set-r-2` bzw. sind ein Test (`test_dateiliste_e2`). Ein Park ohne erreichbaren Auslöser ist nach der Regel kein Park — und *„sonst verwerfen"* ist hier absurd, weil die Arbeit gebaut, geprüft und auf `main` ist. Neue Sektion **§2.4b** schreibt beides aus.

**`strittig an Hans`:** damit ist es kein Zustands-Problem mehr, sondern ein Zuständigkeits-Problem — **§12 Frage 7**, mit zwei ausgepreisten Wegen. **Die Verbindung zu `SYS-DOCARCHIV-01` W8 ist benannt und ausdrücklich NICHT in den Scope gezogen** (das wäre eine Scope-Änderung ohne Hans-Entscheid); W8 deckt den Fall ohnehin nur teilweise, weil es auf Verweise *außerhalb* `docs/renovation/` zielt.

### 11.5 Einwand 4 — der Plan zählt sich falsch · **übernommen**

**Wörtlich:**

> *„Sieben Etappen tragen ausdrücklich `notwendigkeit: muss` (`:427,448,464,488,502,535,561`), während §7 **sechs** behauptet und W7 bei der Aufzählung unterschlägt (`:689-693`). Ebenso legt §4 **zwei** Tore fest (`:610`, `:779`), die Hans-Frage behauptet aber weiterhin **drei** (`:839`). Damit würde Hans über eine andere Bau- und Sperrmenge entscheiden als tatsächlich geplant."*

**Antwort: `übernommen`, und der Einwand ist schärfer, als er klingt** — Hans entscheidet anhand dieser Zahlen.

**Erst entschieden, dann gleichgezogen — nicht umgekehrt.** Die Frage war, ob W7 zu Recht `muss` ist. **Ja:** Hans hat die Stand-Zelle wörtlich beauftragt, und die Zielform kommt in **0 von 65** Zeilen vor — ohne W7 bleibt seine Hauptbeschwerde unerledigt. **Also sind es sieben, und §7 war der Fehler**, nicht die Etappen-Menge. Ursache: W1a und W1b sind **zwei** Etappen, und die Zwischenfassung hatte sie beim Zählen als eine geführt und dabei W7 aus der Aufzählung verloren.

**Alle Mengenangaben im ganzen Papier nachgezählt und gleichgezogen:**

| Größe | verbindlicher Wert |
|---|---|
| Bau-Etappen mit `notwendigkeit:` | **7 `muss`** (W1a · W1b · W2 · W3 · W4 · W6 · W7) |
| geparkte Bestandteile | **3 `soll`** (S1 · S2 · S3) |
| verworfene Bestandteile | **3 `kann`** (Alt-Alias `ruht` entfernen · F2 zum Tor · Sortier-Verb für den Fahrplan A–F) |
| **neue Tore** | **2** — F3neu (Auslöser bei neu-`geparkt`) · F7neu (Sortierung) |
| Prüfungen, die Melder bleiben | **F2** (700 Zeichen) · **F3** (bestehende Pflichtfelder) |
| offene Hans-Entscheide | **7** (§12) |
| Änderungsziele des Baus | **6 Dateien** (`reno_doc_check.py` · `reno_abschluss.py` · `reno_orient.py` · `RENOVATION_PLAN.md` · zwei Referenz-Verträge) plus Tests |

---

## 11a · Audit-Tor `WFB-AUDIT-02` — W1a + W1b, nachgetragen 2026-09-01

**Warum dieser Nachtrag.** Das Audit-Tor lief für die gebauten Etappen **W1a + W1b**, aber `scripts/gegencheck.py` schreibt **keine Mitschrift** — der Bauplan trug den Lauf bislang nicht (Grep über die Datei: 0× `WFB-AUDIT-02`). Belegt ist er über das Bau-Protokoll [`PROT_2026-08-29_set-r-6.md` §5.4](../../../plan/protokolle/PROT_2026-08-29_set-r-6.md) und den auf der Platte liegenden **Auftrags-Text an den `agy`-Slot** (`plan/temp_reports/agy/auftrag_bca0fee42b764d6f9e57b135f88bc04f.txt`, Zeitstempel **2026-08-29 00:53**, Kopf *„AUDIT-TOR (WFB-AUDIT-02) — SYS-PLANORDNUNG-01 W1a + W1b"*).

### Prüf-Runden-Bilanz

| Welle | Kontra | Plan-Gegencheck | Audit-Tor | Ergebnis |
|---|---|---|---|---|
| **W1a + W1b** | §10: 1 gestrichen · 9 gehalten · 1 strittig | §11: R1 NO-GO (4 Einwände), Fassung = R2 | **R1 2 von 2 GO** | ✅ |
| **W2 + W3-b** (`W-PLANORDNUNG-W2W3`) | R1: Sortier-Richtung strittig → **Hans-Entscheid Zustand-zuerst** (§0a); Advisory gestrichen, W3-a/b/c-Vertrag gehalten | R1 NO-GO (3 Befunde: Triage/Anschluss/Regex) → R2 GO (Fassung nachgezogen; glm-5.2 GO, gpt-5.5-Punkte eingearbeitet) | R1 NO-GO (4: Regression/F7-fail-open/Test/Doc), behoben → **R2 2 von 2 GO** | ✅ |
| **W3-a-Regex-Härtung** (`W-PLANORDNUNG-W3A-REGEX`, 2026-09-02) | — (im W6-Sammelplan mitgelaufen) | im W6-Plan-Gegencheck mitgeprüft — der Regex-Teil unbeanstandet (der NO-GO betraf den W6-Kern-Wortlaut) | **R1 2 von 2 GO** (gpt-5.5 + gemini-3.7-flash-medium) | ✅ |
| **W6 Altbestand-Etikettierung** (`W-PLANORDNUNG-W6`, 2026-09-02) | im W6-Sammelplan gelaufen (2 Runden) | dito — Wortlaut quell-verifiziert (Recon), 4 Verwerfen + 2 SEC-Trigger von Hans entschieden | R1 NO-GO (1: W-NEU-6 struktureller Rückverweis in `BAUPLAN_SYS-NEUTRAL-01`), behoben → **R2 2 von 2 GO** | ✅ |
| **W3-c Vertrags-Volltext** (`W-PLANORDNUNG-W3C`, 2026-09-02) | im W6-Sammelplan mitgelaufen (Grounding-Recon) | Recon: 4-teiliger Edit, kein Parser betroffen | R1→R3 je 1 gpt-5.5-NO-GO (Herkunftssatz · Abgleichzeile+Kurzfassung · `:47`), alle behoben, gemini 3× GO. Abbruchgrenze; **Konsistenz per Grep belegt** (alle 4 Anforderungs-Stellen tragen den Auslöser, Gegenprobe leer) statt 4. Runde. Hans-Freigabe zum Durchlassen | ✅ |
| **W7 Stand-Zelle Zielform** (`W-PLANORDNUNG-W7`, 2026-09-04) | Kontra gelaufen, Angriffspunkte beantwortet | **R1→R2 je 1 gebundenes NO-GO behoben** (WFB-PLAN-01), danach **Hans-Go Weg 1** (F2-Umbau Zeile→Zelle in W7 statt eigener Welle) | **R1 2 NO-GO** (Durchstreich-Bug + 1d-Loch) → behoben → **R3 2 von 2 GO** (`gpt-5.5` + `glm-5.2`, Paarung erzwungen wegen Fremd-CLI-Ausfällen Bild A, protokolliert `MEMO_Pruefer-Ausfaelle.md:740-742`) | ✅ (B3 → W7B abgetrennt) |
| **STAND-OWNER** Sicherheits-Fix Hand-Verb (`W-PLANORDNUNG-STAND-OWNER`, 2026-09-06) | Kontra: **1 NO-GO** (`gpt-5.6-sol-fast`) → B-Owner von „frei wählbar" auf identitätsgebunden (REPO_ROOT) korrigiert; B-StaleGuard/B-Test gehalten (glm-5.3 stiller Ausfall Bild A) | **2 von 2 GO** (`openai/gpt-5.5` + `zai/glm-5.2`) | **4 Runden** — R1 (Owner ohne `_is_reno_set`), R2 (Teil-Schreibung → atomar), R3 (Owner aus `os.getcwd()` spoofbar → REPO_ROOT) nacheinander behoben; R4 kein Code-Befund → **inhaltlich bestanden** (Ausfälle `MEMO_Pruefer-Ausfaelle.md:800-804`). Detail: [Audit-Register](BAUPLAN_SYS-PLANORDNUNG-01_STAND-OWNER.md) | ✅ (Vor-Welle für W7B) |

### Slot/Verdikt-Register

**Lauf-Daten (soweit belegt).** Runde 1, **GO**, beide Prüfer mit eigener Nachmessung am Bestand, kein Ausfall. **Die Prüfer-Modellnamen sind im Protokoll nicht festgehalten** — mangels Mitschrift `?` statt geraten (Regel: Kartenwerte doppelt belegt, fehlt der Beleg → `?`).

| Slot | Prüfer | Verdikt |
|---|---|---|
| **0** | `?` (nicht belegt) | **GO** |
| **1** | `?` (nicht belegt) | **GO** |

**Belegte Spur:** der Auftrags-Text an den `agy`-Slot (oben); ein Datei-Beleg der beiden Einzel-Urteile existiert nicht.

**W2 + W3-b Audit-Tor (`WFB-AUDIT-02`, 2026-09-01) — belegt, mit Modellnamen:**

| Slot | Prüfer | R1 | R2 |
|---|---|---|---|
| **0** | `opencode/openai/gpt-5.6-sol-fast` (R1) · `openai/gpt-5.5` (R2) | NO-GO (Regression + Doc-Nachzug) | **GO** |
| **1** | `zai-coding-plan/glm-5.3` | NO-GO (Regression + fehlender Verdrahtungstest) | **GO** |

R1-Befunde alle behoben (test_doc_tor_exitcode 8-Tupel, F7 fail-closed, W3-b-Integrationstest, Veraltet-Marker). Selbsttests nach Bau: `reno_doc_check` 152 · `reno_abschluss` 123 · `reno_orient` 136 grün; Inversionen im Plan **1031 → 0**.

**W3-a-Regex-Härtung Audit-Tor (`WFB-AUDIT-02`, 2026-09-02) — belegt:**

| Slot | Prüfer | R1 |
|---|---|---|
| **0** | `opencode/openai/gpt-5.5` | **GO** |
| **1** | `agy/gemini-3.7-flash-medium` | **GO** |

**Was:** `_AUSLOESER_RE` erlaubte vor dem Wert nur `[*_ ]`, lehnte Backtick-/Anführungs-umschlossene Trigger (`` **Trigger:** `agy` ``) fälschlich als „Auslöser fehlt" ab (2 belegte Falschmeldungen: AGY `:81`, PROZESSKISTE `:88`). Wert-Präfix-Zeichenklasse um Backtick + gerade/typografische Anführung erweitert — verhaltens-erweiternd, Wort-Anker bleibt. 2 neue Selbsttests. Beide Prüfer prüften Regex-Sicherheit, Monotonie, Blast-Radius (beide Konsumenten F3-Tor + `reno_abschluss` Neu-geparkt-Tor), Testdeckung; kein Defekt. Veröffentlicht `main` `8b6896b31`.

**W6 Altbestand-Etikettierung Audit-Tor (`WFB-AUDIT-02`, 2026-09-02) — belegt:**

| Slot | Prüfer | R1 | R2 |
|---|---|---|---|
| **0** | `opencode/openai/gpt-5.5` | NO-GO (W-NEU-6-Rückverweis) | **GO** |
| **1** | `agy/gemini-3.7-flash-medium` | GO | **GO** |

**Was:** 2 Relabel `erledigt`→`geparkt` + Auslöser aus Archiv (SYS-PRUEFER-ROLLE-01, SYS-SCHEMA-PUBLISH-01, B+ 1e); 5 Auslöser an geparkte Zeilen; 3 ownerlose papierlose Zeilen verworfen (COSTVIEW-001-TEIL2, DISPATCH-01-B, STATUS-001-RESTE). **R1-Fund (gpt-5.5, belegt):** W-NEU-6 wird in `BAUPLAN_SYS-NEUTRAL-01.md:10/:34` als „eigenes Geparkt-Ticket im RENOVATION_PLAN" geführt — Verwerfen hätte den Verweis hängen lassen. Behoben: W-NEU-6 geparkt statt verworfen, Auslöser aus dem Bauplan abgeleitet. Die 3 anderen Verwerfen ohne strukturellen Rückverweis (nur historische Vertagt-Liste). Wortlaut quell-verifiziert (Recon 2026-09-02). Verwerfen + SEC-Trigger von Hans entschieden.

**W7 Stand-Zelle Zielform Audit-Tor (`WFB-AUDIT-02`, 2026-09-04) — belegt:**

| Slot | Prüfer | R1 | R3 |
|---|---|---|---|
| **0** | `opencode/openai/gpt-5.5` | NO-GO (Durchstreich-Bug / 1d-Loch) | **GO** |
| **1** | `zai-coding-plan/glm-5.2` | NO-GO | **GO** |

**Was gebaut (delegiert, Router hat angestoßen/geprüft) — fünf Bestandteile:**

* **B1 — Rechen-Kern (lesend).** Heading-first-Finder der „Die Wellen"-Tabelle + `zaehle_welle_fortschritt` (`bauplan_lookup.py:344`): X = `✅`, Y = jeder kanonische Marker inkl. `➡️`, `❌`/`~~`-Durchstreichung **nur auf die Welle-ID-Zelle** fällt raus (der R1-Durchstreich-Bug: eine Historien-Streichung `~~🔨 Bau-Go~~` neben lebendem `✅` hätte sonst die Welle verschluckt), `läuft:` nur bei genau einer `🔜`-Welle.
* **B2 — Schreib-Verb `--stand-rechnen`** (`reno_doc_check.py:933`), **owner-hart auf set-r-6**: fremde Owner-Zeilen bleiben byte-identisch unberührt, idempotent (zweiter Lauf 0 Diff), nur die Stand-Zelle wird berührt.
* **B4 — Vertrag** (`REFERENZ_Ticketzeilen-Vertrag.md`): Zielform spezifiziert, 160 (weich) / 240 (hart) Zeichen, **beide Stand-Lese-Ausnahmen** benannt (`X von Y` gerechnet + der Satz „Kein Erzeuger liest `Stand`" entsprechend korrigiert).
* **B5 — die 3 eigenen rechenbaren Zellen** auf die Zielform gebracht (Muster am eigenen Bestand, kein Griff in fremde Zeilen).
* **B6 — F2 Zeile→Zelle** (`reno_doc_check.py`): der Längen-Melder misst künftig die **Stand-Zelle** (160/240) statt nur die Rohzeile (700) — **advisory** (Melder, kein Tor). **Hans-Go Weg 1** (2026-09-04): dieser F2-Umbau läuft in W7 mit, nicht als eigene Welle.
* **Abgetrennt: B3 (Neu-Zeilen-Tor)** → eigene Park-Welle **W7B**, weil `scripts/reno_abschluss.py` beim Bau fremd-gesperrt war (nicht anfassbar).

**Pflicht-Tore:** Plan-Gegencheck 2 Runden (`WFB-PLAN-01`, beide gebundenen NO-GO behoben), dann **Hans-Go Weg 1**. Audit R1 2 NO-GO (Durchstreich-Bug in B1 + ein 1d-Loch) → behoben → **R3 2 von 2 GO** (`gpt-5.5` + `glm-5.2`; die Paarung war **erzwungen** wegen Fremd-CLI-Ausfällen Bild A, protokolliert in `docs/befunde/MEMO_Pruefer-Ausfaelle.md:740-742`).

**Nebenfund — NICHT gebaut (eigener Folgepunkt):** Baupläne mit **Ampel-Status** (🟢🟡🔴 statt der kanonischen Marker in der Wellen-Tabelle) rechnen zu niedrig, weil die Ampel-Emoji nicht in `_CANON_MARKER` stehen. Gemeldet, nicht repariert (§9).

---

## 12 · Offene Hans-Entscheide

> **Sieben Fragen — alle sieben am 2026-08-28 von Hans entschieden.** Jede Frage steht **unverändert** mit ihren ausgepreisten Wegen da; der Entscheid steht als eigener Block **direkt über** der Wege-Tabelle. Die Alternativen bleiben absichtlich stehen — sie belegen, dass eine Wahl getroffen wurde und keine Vorauswahl vorlag.
>
> **Nicht entschieden und ausdrücklich nicht Teil dieser sieben:** die **Abtretung von W4** an `set-r-7` (`SYS-ABSCHLUSS-DIRIGENT-01`). Sie liegt weiter bei Hans; W4 ist blockiert (§3 W4).

### Frage 1 (⚠ blockierend) — Wer darf eine fremde Ticketzeile anfassen, und was heißt „anfassen"?

> **✅ Entscheid Hans, 2026-08-28: Weg (B+).** Erlaubt sind **1a** (fremde Zeile byte-identisch verschieben), **1b** (`ruht` → `geparkt` schreiben), **1c** (Auslöser in einer **ownerlosen** Zeile ergänzen) und **1e** (fremde Zeile von `erledigt` auf `geparkt` umetikettieren). **1d bleibt verboten** — eine fremde Stand-Zelle mit benanntem Owner wird **nicht** gekürzt.
>
> **Auflage zu 1e, die zur Befugnis gehört:** der Auslöser wird aus dem Archiv-Eintrag des jeweiligen Tickets **gelesen** (`RENOVATION_ARCHIV.md:35-41`), **nie erfunden**. Steht dort keiner, bleibt die Zeile unberührt und die Frage geht an Hans. Das ist der Punkt, an dem (B+) sich von (C) unterscheidet: es wird keine **Aussage über fremde Arbeit** erzeugt, sondern eine bereits belegte Aussage an die richtige Stelle geschrieben.
>
> **Damit bekommt `KONZEPT_SYS-ZEIGERPFLEGE-01` §3 Fall 6 (`:100`) seine zweite benannte Ausnahme.** Sie steht hier im Wortlaut, damit ein anderes Set sie als Präzedenz zitieren kann:
>
> > **Ausnahme 2 zu Fall 6** *(Hans-Entscheid 2026-08-28, `BAUPLAN_SYS-PLANORDNUNG-01` §12 Frage 1, Weg B+)*. Ein Reno-Set darf in einer **fremden** Ticketzeile des `RENOVATION_PLAN` ohne Rückfrage beim Owner: **(1)** die Zeile als Ganzes **byte-identisch verschieben**; **(2)** die **Zustands-Zelle** auf eine durch eine benannte Initiative entschiedene neue **Schreibweise desselben Wertes** migrieren; **(3)** bei Owner `—` einen **Auslöser** in der Stand-Zelle ergänzen; **(4)** die Zustands-Zelle von `erledigt` auf `geparkt` umetikettieren, **wenn** der Auslöser aus einem bereits bestehenden Archiv- oder Papier-Eintrag **wörtlich abgelesen** werden kann. — **Nicht gedeckt bleibt:** eine fremde Stand-Zelle inhaltlich kürzen, umschreiben oder um eine eigene Einschätzung ergänzen (Fall 6 im Übrigen), sowie Fall 5 (Link in der fremden Detail-Zelle). **Die Grenze in einem Satz:** die Ausnahme deckt **Schreibweise, Reihenfolge und Etikett** — nie eine **Aussage über den Arbeitsstand**, die nicht schon anderswo belegt steht. *(Die erste Ausnahme ist die Umzugs-Befugnis für **erledigte** fremde Tickets vom 2026-08-28, `RENOVATION_ARCHIV.md:31`.)*
>
> **Was das Go freigibt:** W1b und W6 vollständig, W2 ohne Vorbehalt. **Was gesperrt bleibt:** der Altbestands-Teil von W7 (bis zu 36 Zeilen).

**Warum die Frage überhaupt kommt:** `KONZEPT_SYS-ZEIGERPFLEGE-01` §3 zählt zwei Handgriffe ausdrücklich zur Substanz und verbietet sie der Reno-Fassung: **Fall 5** (Link in der `Detail`-Zelle eines fremden Tickets, `:99`) und **Fall 6** (*„Stand-Zeile oder Zustands-Zelle eines fremden Tickets nachziehen … Auch wenn es offensichtlich richtig wäre: es ist eine Aussage über fremde Arbeit"*, `:100`). **60 von 65 Zeilen gehören nicht set-r-6.** Für **erledigte** Zeilen hast Du am 2026-08-28 bereits eine Befugnis erteilt (`RENOVATION_ARCHIV.md:31`) — für alles andere nicht.

**Die Frage zerfällt in vier, die verschieden schwer sind:**

| | Handgriff | betrifft | Ist es Fall 6? |
|---|---|---|---|
| **1a** | eine fremde Zeile **byte-identisch verschieben** (Sortierung, W2) | 65 | Meine Auslegung: **nein** — es ändert kein Zeichen und keine Aussage. Aber es ist Auslegung |
| **1b** | in einer fremden Zeile `ruht` → `geparkt` schreiben (W1b) | 15 | Auslegung: **nein**, Vokabel-Migration nach entschiedener Regel. Aber es ändert ein Zeichen in einer fremden Zelle |
| **1c** | in einer **ownerlosen** Zeile (Owner `—`) einen Auslöser ergänzen (W6b) | 6 | Auslegung: **nein** — Fall 6 spricht von *„fremder Arbeit"*, und bei Owner `—` gibt es keine |
| **1d** | in einer fremden Zeile mit **benanntem Owner** die Stand-Zelle kürzen (W7, Altbestand) | bis zu 36 | **Ja, klar Fall 6.** Hier gibt es keine Auslegung |
| **1e** | eine fremde Zeile von `erledigt` auf `geparkt` **umetikettieren** und einen Auslöser eintragen (W6a, neu nach der Kontra-Prüfung) | **6 der 7** | **Ja, Fall 6** — es ist eine Aussage darüber, dass fremde Arbeit noch offen ist. **Und Deine Befugnis vom 28.08. deckt es nicht:** sie erlaubt wörtlich, fremde Tickets zu **umziehen**, *„wenn diese **erledigt** sind"* — nach Deinem eigenen Dreisatz sind genau diese sechs **nicht** erledigt, und umetikettiert wird auch nicht umgezogen |

**Die Wege, ausgepreist:**

| Weg | Preis | Was danach geht |
|---|---|---|
| **(A) Nur der Owner darf** | Am saubersten, ändert nichts an geltenden Regeln. **Preis: der Altbestand wird nie geräumt.** 24 Zeilen haben gar keinen Owner, den man fragen könnte; die 36 fremden müssten 10 Sets einzeln nachziehen | W1a, W4, W5 (nach 1a/1c). **Nicht** W1b, W6b, W7-Altbestand |
| **(B) 1a+1b+1c ja, 1d+1e nein** | Deine Auslegung für die drei „berührt-keine-Aussage"-Fälle, Fall 6 bleibt sonst unangetastet. **Preis: die 47 zu langen Stand-Zellen bleiben — und die sechs falsch etikettierten `erledigt`-Zeilen auch.** Damit bleibt der Plan an genau der Stelle unehrlich, die Du beanstandet hast | Alles außer W6a (6 von 7) und W7-Altbestand |
| **(B+) wie (B), plus 1e** — Umetikettieren nach Deinem Dreisatz ausdrücklich erlaubt, Kürzen (1d) weiter nicht | Der schmalste Weg, der W6 vollständig macht: **keine Zeile verlässt den Plan, keine Aussage über fremde Arbeit wird erfunden** — der Auslöser wird aus dem Archiv-Eintrag des jeweiligen Tickets gelesen, wo er schon steht (`RENOVATION_ARCHIV.md:35-41`). **Preis: Fall 6 bekommt eine zweite benannte Ausnahme neben der vom 28.08.** | Alles außer W7-Altbestand |
| **(C) Jedes Reno-Set darf, unter Auflagen** (Zeile nicht fremd gesperrt · eigener sichtbarer Commit · Owner wird im Commit genannt) | Der Altbestand wird räumbar. **Preis: Fall 6 ist damit für die Ticketzeile aufgehoben** — und `SYS-ZEIGERPFLEGE-01` hat mit §7 Frage 3 bereits eine offene, verwandte Frage bei Dir. Zwei Regeln, die auseinanderlaufen können | Alles |
| **(D) Ein benannter Pfleger der Plan-Ebene** (ein Set räumt für alle) | Klare Zuständigkeit, ein Verantwortlicher. **Preis: neue Rolle, die es heute nicht gibt; und wer sie hat, muss 60 fremde Sachstände verstehen** | Alles, aber langsam |

**Ohne Antwort ist der Bau nicht blockiert — aber der Altbestand, und zwar stärker als in der ersten Fassung.** Unabhängig sind **W1a** und **W4**. **W6a ist NICHT mehr durch die 28.08.-Befugnis gedeckt** (Fall `1e`): sie gilt wörtlich für *erledigte* fremde Tickets, und sechs der sieben sind nach Deinem Dreisatz nicht erledigt. **Anfassbar ohne neue Befugnis: genau eine Zeile** (`SYS-AKTENMAENGEL-01`, ownerlos). Alles andere wartet.

### Frage 2 — Was hält an: die Grundsatzfrage

> **✅ Entscheid Hans, 2026-08-28: beide neuen Tore werden gebaut** — die **Sortierung** (W2) **und** die **Auslöser-Pflicht** (W3). Hans' Begründung wörtlich übernommen: **das bewachte Feld ist 15/15 gefüllt, das unbewachte 7/15** (§1.8) — das Review-Datum steht in jeder Park-Zeile, weil F3 es prüft; der Auslöser fehlt in acht von fünfzehn, weil ihn niemand prüft. F2 und F3 bleiben **Melder** (§4). *(Gebaut wird beides in eigenen Wellen — W2 und W3, nicht hier.)*

Der Vorgänger hat alles auf „meldet" gestellt, und die Folge steht in §1.6: das Tor sagt *„keine Befunde"* und *„14 Zeilen zu lang"* im selben Lauf. Dieser Plan schlägt **zwei neue Tore** vor (Auslöser bei neu-`geparkt`, Sortierung, `erledigt`-Zeile im Plan) und **lässt F2 und F3 ausdrücklich als Melder** (§4).

**(a) Trägt das Kriterium?** — *Tor nur, wenn der Befund objektiv ist, die Reparatur dem Blockierten offensteht und kein Urteil verlangt.*

| Weg | Preis |
|---|---|
| **Ja, so bauen** | Drei neue Sperrstellen im Reno-Abschluss aller elf Sets. Jede mit einer Reparatur, die ein Befehl ist |
| **Nein, alles bleibt Melder** | Nichts blockiert je jemanden. **Preis: der belegte Zustand von heute schreibt sich fort** — das ist keine Vermutung, das ist die Messung |
| **Nur eines davon** (welches?) | Zu diskutieren. Das mit dem klarsten Kosten-Nutzen ist die Sortierung (Reparatur = ein Befehl); das mit dem größten Wirkungsgrad ist die Auslöser-Pflicht (der 15/15-gegen-7/15-Beleg) |

**(b) Und die Frage, die darüber entscheidet, ob W7 hält: gibt es einen zweiten Ort, den Du liest?** Zehn Stand-Zellen richten heute eine offene Frage direkt an Dich (§1.4). Solange die Zeile die einzige Fläche ist, von der ein Set weiß, dass Du sie liest, wandert diese Sorte zurück hinein — und W7 rollt zurück wie das Kürzen vom 17.08. **Wege:** (i) ein benannter Abschnitt „Offen bei Hans" im verlinkten Papier, den Du bei Bedarf öffnest · (ii) eine eigene Sammel-Seite über alle Tickets · (iii) es bleibt in der Zeile, dann ist die 160er-Grenze für diese Zeilen nicht haltbar und der Vertrag muss die Ausnahme benennen statt sie zu verschweigen.

### Frage 3 — Ist 700 Zeichen bei neun Spalten noch die richtige Grenze?

> **✅ Entscheid Hans, 2026-08-28: Grenze pro Zelle statt pro Zeile.** Die Wache misst künftig die **Zellen** (Stand 160, Was 240 — beide stehen bereits im Vertrag, geprüft hat sie nur nie jemand) statt die ganze Zeile. Grund: das trifft die Ursache und ist spaltenzahl-unabhängig; eine zehnte Spalte erzeugt dann keine Befunde mehr, die niemand verursacht hat.
>
> **⚠ Das ist W7-Gebiet und wird hier nicht gebaut.** **Bis F2 umgebaut ist, gilt die 700 unverändert weiter** — Wert **700** · Quelle `REFERENZ_Ticketzeilen-Vertrag.md:23-25` · Folge: **jede Zeilen-Verlängerung, auch die in W1b, ist gegen 700 zu messen**, sonst entsteht ein Befund, den der Entscheid erst später auflöst.

**Der Vertrag setzt 700 für die ganze Zeile** (`REFERENZ_Ticketzeilen-Vertrag.md:23-25`). Seit dieser Zahl ist eine Spalte dazugekommen (`Z` aus `SYS-ZONEN-01`); der Vertrag führt heute **neun** (`:11-21`).

**Die Sachlage, gemessen (§1.5):** Mittelwert **671** bei Grenze 700. **27 Zeilen** liegen zwischen 600 und 700, **sechs** zwischen 691 und 699 (`SYS-LAUFBERICHT-01` 699 · `SYS-BENCH-01` 698 · `SYS-MELDER-BEREICH-01` 695 · `SYS-ORCHESTRATOR-01` 693 · `SYS-ZEIGERPFLEGE-01` 693 · `SYS-ROUTER-ROLLE-01` 691). **Eine zehnte Spalte schöbe diese sechs gemeinsam darüber, ohne dass jemand einen Satz geschrieben hätte.**

| Weg | Preis |
|---|---|
| **700 bleibt** | Die Zahl hat sich als Größenordnung bewährt. **Preis: eine Spaltenerweiterung erzeugt schlagartig Befunde**, die niemand verursacht hat |
| **Grenze pro Zelle statt pro Zeile** (z. B. Stand 160, Was 240 — beide stehen schon im Vertrag, prüft nur niemand) | Trifft die Ursache genauer und ist spaltenzahl-unabhängig. **Preis:** F2 misst dann etwas anderes als bisher; die Prüfung ist neu zu bauen statt nur zu konfigurieren |
| **Zahl anheben** (z. B. 800) | Einfachste Änderung. **Preis: sie verschiebt das Problem und sagt nichts über die Ursache** — nach der Messung vom 17.08. wäre 800 in wenigen Tagen die neue 700 |

**Das ist eine Vertrags-Änderung und liegt bei Dir**, nicht beim Router. Dieser Plan setzt **nichts** davon voraus.

### Frage 4 — Die D-Stufe für `SYS-PLANORDNUNG-01` selbst

> **✅ Entscheid Hans, 2026-08-28: `SYS-PLANORDNUNG-01` = `D1` · `SYS-DOCWACHT-01` = `D2`.** Beide `?` in `RENOVATION_PLAN.md` werden ersetzt. `SYS-PLANORDNUNG-01` bekommt zusätzlich das vom Vertrag verlangte **`D1:`-Belegpräfix** in der Stand-Zelle (`REFERENZ_Ticketzeilen-Vertrag.md:68-71`) — ohne das Präfix wäre die neue D1-Stufe selbst ein F3-Befund.
>
> **Nicht mitentschieden:** die `?` bei `SYS-MELDER-BEREICH-01` und `SYS-BEFUNDAKTEN-01`. Das sind fremde Zeilen; ihre D-Stufe ist keine Schreibweise und keine Sortierung, sondern eine Aussage über fremde Arbeit — von der Ausnahme aus Frage 1 also **nicht** gedeckt. Sie bleiben `?`.

Steht auf `?`, laut Zelle bei Dir. **Weitere Zeilen stehen ebenfalls auf `?`** und sagen dasselbe: `SYS-MELDER-BEREICH-01` (*„🔴 Hans: Owner + D"*) und `SYS-BEFUNDAKTEN-01` — **und seit dem Umzug am 2026-08-28 auch `SYS-DOCWACHT-01`**, das seine `?` behalten hat. Solange sie `?` tragen, sortiert W2 sie ans Ende ihrer Gruppe — das ist eine Notlösung, keine Aussage. **Vier Entscheidungen, die zusammengehören.** *(Bis zum Umzug stand hier „drei" und die Frage lief auf `SYS-DOCWACHT-01`; der Umzug hat die Zeile geteilt, nicht die Frage beantwortet. Die Zeilennummern `RENOVATION_PLAN.md:85/:86/:87` sind mit der neuen Zeile verschoben und deshalb hier nicht mehr genannt.)*

### Frage 5 — Die Verbindung nach unten

> **✅ Entscheid Hans, 2026-08-28: Weg (i) — nur eine Zahl.** In der Stand-Zelle steht künftig `· 2 zurückgestellt`, **keine `notwendigkeit:`-Marke** in der Ticketzeile. Damit ist Weg (iii) ausdrücklich **verworfen**: die Achsen `notwendigkeit` (Bau-Etappe) und `D` (Dringlichkeit des Tickets) bleiben getrennt, wie `KONZEPT_SYS-TRIAGE-01:102` es verlangt.
>
> **Bleibt geparkt als S2** (§7) — jetzt aber mit **entschiedener Form** statt offener Frage; der Auslöser ist unverändert `nach W7`. **Der Preis steht und wird nicht wegentschieden:** die Zahl zeigt einen **Bestand**, kein **Ereignis**, und nur bei den 32 Zeilen mit Bauplan.

**Deine Vorgabe:** *„Wenn ich von unten (Router Triage) etwas parke … dann will ich das im Renoplan sehen."*

**Der Konflikt, belegt:** `SYS-TRIAGE-01` markiert **Bau-Etappen** — *„genau eine `notwendigkeit:`-Marke je Etappe"* (`KONZEPT_SYS-TRIAGE-01.md:116`) —, nicht Tickets; die Ticket-/Initiative-Ebene ist in seiner eigenen Mechanik-Tabelle mit **nein** beantwortet (`:71`). Die Begründung ist eine Achsen-Trennung: Notwendigkeit ist *„eine **andere Achse** als Priorität/Dringlichkeit"* (`:102`). **Die Ticketzeile trägt die Dringlichkeits-Achse bereits in Spalte `D`.** Kein Code liest `notwendigkeit` (nachgemessen). **Die Marke in die Ticketzeile zu holen, hieße zwei unabhängige Achsen nebeneinander in eine Tabelle zu setzen, die das Triage-Konzept ausdrücklich auseinanderhält.**

**Ein Weg, der die Achsen trennt — als Vorschlag, nicht als Empfehlung:** eine zurückgestellte Etappe ist im Bauplan eine Welle mit `⏸`, und die Vier-Marker-Legende ist in jedem Bauplan **Pflicht** (`dokument_architektur.md:38`, mit dem ausdrücklichen Zusatz *„Park-Wellen bleiben sichtbar (Anti-Park-Disziplin)"*). W7 rechnet ohnehin aus dieser Tabelle. Die Stand-Zelle könnte also lauten `3 von 7 Wellen · 2 zurückgestellt` — **eine Zahl, keine Marke.** Die Mechanik existiert; es wäre S2 (§7).

**Was dieser Weg NICHT leistet, ehrlich:** er zeigt einen **Bestand** („zwei sind zurückgestellt"), kein **Ereignis** („gerade eben wurde etwas zurückgestellt"). Wenn Du das Ereignis sehen willst, leistet die Zeile es nicht — dafür bräuchte es eine Meldung, und die gehört nicht in eine Übersichtstabelle.

| Weg | Preis |
|---|---|
| **(i) Zahl in der Stand-Zelle** (`· 2 zurückgestellt`) | Achsen bleiben getrennt, Mechanik existiert. **Preis: Du siehst den Bestand, nicht den Moment**; und nur bei den 32 Zeilen mit Bauplan |
| **(ii) Nichts in der Zeile, der Bauplan trägt es** (heutiger Zustand) | Kein Zuwachs. **Preis: Du siehst es nur, wenn Du den Bauplan öffnest** |
| **(iii) Die Marke in die Ticketzeile holen** | Du siehst es direkt. **Preis: Achsen-Vermischung, gegen die ausdrückliche Warnung des Triage-Konzepts.** Ich rate davon ab und sage es hier, statt es als Weg zu verstecken |

### Frage 6 — Eigenbau für die Sortierung?

> **✅ Entscheid Hans, 2026-08-28: Eigenbau.** Grund, aus dem Fremdlösungs-Nachweis übernommen: **die geprüften fremden Werkzeuge (`remark-gfm`, `marko`) schreiben die ganze Datei normalisiert zurück** — der Plan sähe nach dem ersten Lauf anders aus, als ihn jemand geschrieben hat, und das an 65 fremden Zeilen. Damit ist `WFB-FVE-01` erfüllt: über den Eigenbau hat **Hans** entschieden, nicht der Router. *(Gebaut in W2, nicht hier.)*

Der Fremdlösungs-Nachweis (§5) sagt: **drei von vier Teilfähigkeiten sind im Haus vorhanden und nur zu eng eingestellt.** Die vierte — mehrstufig sortieren nach einem **Wert-Rang** — gibt es am Markt nicht in einer nicht-interaktiven Form. **Ob wir sie selbst bauen, entscheidest Du** (`WFB-FVE-01`: der Router darf „wir bauen selbst" nicht selbst entscheiden).

| Weg | Preis |
|---|---|
| **Selbst bauen** (Zeilen-Umordnung im Block zwischen den Markern, ohne Parser) | Klein und genau passend. **Preis: eine weitere Eigenbau-Stelle im Haus** |
| **Auf `remark-gfm`/`marko` aufsetzen** | Echter AST. **Preis belegt: beide schreiben die ganze Datei normalisiert zurück** — der Plan sähe nach dem ersten Lauf anders aus, als ihn jemand geschrieben hat |
| **Gar nicht sortieren, nur melden** | Kein Zuwachs. **Preis: die Reparatur ist dann Handarbeit an 65 Zeilen, und der Zerfall beginnt beim nächsten Anfügen** — das ist die heutige Lage |

---

### Frage 7 — Wer biegt die Verweise um, die zwei fertige Tickets im Plan festhalten?

> **✅ Entscheid Hans, 2026-08-28: Weg (B).** Beide Tickets (`SYS-KOPFBILANZ-01`, `SYS-CLAUDE-SCHREIB-01`) werden `geparkt` mit dem Auslöser *„sobald `SYS-DOCARCHIV-01` W8 gebaut ist"*.
>
> **Mit dem Vorbehalt, der im Plan schon steht und durch den Entscheid nicht verschwindet:** **(1)** W8 hat **selbst kein Bau-Go** und wartet auf eine Wegwahl — solange ist der Park **unbefristet**. **(2)** W8 deckt nur **die Hälfte**: es zielt auf Verweise *außerhalb* `docs/renovation/`, also auf `test_dateiliste_e2`, **nicht** auf `BAUPLAN_SYS-DATEILISTE-01`. Für die zweite Hälfte ist damit weiterhin niemand beauftragt. *(Umsetzung in W6, nicht hier.)*

*Neu nach dem Plan-Gegencheck (§11.4). Hintergrund und Belege: §2.4b.*

Zwei Tickets sind **gebaut, geprüft und auf `main`** — und stehen trotzdem als `offen` in Deiner Tabelle, weil ihre Papiere von anderen Papieren zitiert werden und beim Archivieren tote Verweise entstünden:

* **`SYS-KOPFBILANZ-01`** (`RENOVATION_PLAN.md:83`) — Du hast am 2026-08-28 selbst entschieden, es auf `offen` zu lassen; Review 2026-09-09.
* **`SYS-CLAUDE-SCHREIB-01`** (`:33`) — *„Ticket-Papiere noch lebend zitiert (u. a. fremd/gelockt: `BAUPLAN_SYS-DATEILISTE-01`, `test_dateiliste_e2`)"*.

**Nach Deinem eigenen Dreisatz sind sie `geparkt`, nicht `offen`** — Verweisbereinigung ist Arbeit. **Aber:** ein Park braucht einen Auslöser, und dieser hier hängt an Papieren, die anderen Sets gehören. **Niemand ist beauftragt, sie umzubiegen.** Ein Park mit einem Auslöser, den niemand auslösen kann, ist nach der Park-Regel kein gültiger Park.

| Weg | Preis |
|---|---|
| **(A) Du benennst, wer umbiegt** — ein Set bekommt den Auftrag, die zitierenden Papiere anzupassen; danach werden beide Tickets normal archiviert | Klarste Lösung, kürzester Weg. **Preis: eine Zuweisung an ein fremdes Set für Arbeit, die aus einem anderen Ticket stammt** — und `test_dateiliste_e2` ist eine Testdatei, also ein Code-Griff, kein Papier-Griff |
| **(B) Der Auslöser wird an `SYS-DOCARCHIV-01` W8 gekoppelt** — dort ist bereits geplant, die Archiv-Mechanik Verweise umbiegen zu lassen (*„22 Verweise in 18 lebenden Dateien"*, `BAUPLAN_SYS-DOCARCHIV-01.md:30`). Auslöser: *„sobald W8 gebaut ist"* | Der Auslöser ist **benannt und erreichbar**, das Vorhaben existiert bereits im Plan. **Preis: W8 hat selbst kein Bau-Go und wartet auf Deine Wegwahl** — bis dahin ist der Park unbefristet. **Und W8 deckt nur die Hälfte:** es zielt auf Verweise *außerhalb* `docs/renovation/`, also auf `test_dateiliste_e2`, **nicht** auf `BAUPLAN_SYS-DATEILISTE-01` |
| **(C) Beide bleiben `offen`, wie heute** | Kein Zuwachs, nichts zu entscheiden. **Preis: zwei von 43 offenen Tickets sind in Wahrheit fertig** — genau die Unschärfe, wegen der Du gesagt hast, der Plan sehe *„überbordend nach Tickets aus"*. Und die Neu-Sortierung (W2) stellt sie damit zwischen echte offene Arbeit |
| **(D) Ein vierter Zustand** (*„fertig, Archivierung blockiert"*) | Beschreibt den Fall genau. **Preis: eine neue Vokabel — und Du hast am 2026-08-28 wörtlich beanstandet, dass „hier wieder neue Begriffe erfunden" werden.** Ich führe den Weg nur auf, weil er vollständig sein soll |

**Was dieser Plan von sich aus nicht tut:** W8 in seinen Scope ziehen. Das wäre eine Scope-Änderung ohne Deinen Entscheid.

## Berührte Dateien

**Die Welle `W-PLANORDNUNG-UMZUG` (2026-08-28, Papier-Umzug) schreibt vier Papiere plus zwei Zeilen:**
`docs/renovation/bauplaene/BAUPLAN_SYS-PLANORDNUNG-01.md` (dies, umbenannt aus `BAUPLAN_SYS-DOCWACHT-01.md`) · `docs/renovation/konzepte/KONZEPT_SYS-PLANORDNUNG-01.md` (neu) · `docs/renovation/konzepte/KONZEPT_SYS-DOCWACHT-01.md` (auf den Ursprungsauftrag zurückgeführt) — dazu **ausschließlich die zwei Ticketzeilen** `SYS-DOCWACHT-01` und `SYS-PLANORDNUNG-01` in `docs/renovation/RENOVATION_PLAN.md`.

**Die vorangegangene Welle (`W-DOCWACHT-PLAN`, 2026-08-28, reine Plan-Arbeit) schrieb genau zwei Dateien:**
`docs/renovation/konzepte/KONZEPT_SYS-DOCWACHT-01.md` · `docs/renovation/bauplaene/BAUPLAN_SYS-DOCWACHT-01.md` (heute `BAUPLAN_SYS-PLANORDNUNG-01.md`)

**Der Block unten nennt die Änderungsziele des *Baus* — als Absichtserklärung, nicht als Anspruch.** Er ist die Eingabe der Kollisions-Rechnung (`SYS-DATEILISTE-01`) und soll die Überschneidungen **vor** einem Claim sichtbar machen. Erhoben, wer dieselben Dateien führt:

| Datei | wird auch geführt von |
|---|---|
| `scripts/reno_doc_check.py` | `SYS-DOCARCHIV-01` (set-r-6, eigen) · `SYS-RENOPLAN-ORDNUNG-01` (erledigt) · `SYS-ZONEN-01` (archiviert) |
| `scripts/reno_abschluss.py` | `SYS-DOCARCHIV-01` (eigen) · `SYS-TESTGATE-01` (set-r-5) · `SYS-ABSCHLUSS-DIRIGENT-01` (unter `SYS-ANSPRUCH-01`, set-r-7) |
| `scripts/reno_orient.py` | `SYS-TESTGATE-01` (set-r-5) · `SYS-ZONEN-01` (archiviert) |
| `docs/renovation/RENOVATION_PLAN.md` | `SYS-KOPFBILANZ-01` (set-r-2) · `SYS-REPO-RUNTIME-01` · `SYS-ZONEN-01` (archiviert) — **und als Team-Hotspot ohnehin alle** |
| `docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md` | `SYS-ZONEN-01` (archiviert) |

**Bau-Vorbedingung daraus:** die Überschneidung mit `SYS-ABSCHLUSS-DIRIGENT-01` (W4 fasst `reno_abschluss.py` genau dort an, wo D1 gebaut wurde) und mit `SYS-TESTGATE-01` ist **vor dem Claim** über das Board zu sequenzieren, nicht im Bau zu entdecken. `RENOVATION_PLAN.md` wird **nicht geclaimt**, sondern per Einzeldatei-Publish geschrieben (`RENOVATION.md:218-220`) — außer bei W2/W7, die den Plan im Ganzen umbauen; dafür ist das Ventil `--plan-hotspot-grund "<Grund>"` vorgesehen (`RENOVATION.md:219`).

<!-- reno:dateien -->
scripts/reno_doc_check.py
scripts/reno_abschluss.py
scripts/reno_orient.py
docs/renovation/RENOVATION_PLAN.md
docs/renovation/referenz/REFERENZ_Ticketzeilen-Vertrag.md
docs/renovation/referenz/REFERENZ_Doc-Vorlagen.md
docs/renovation/konzepte/KONZEPT_SYS-PLANORDNUNG-01.md
docs/renovation/bauplaene/BAUPLAN_SYS-PLANORDNUNG-01.md
<!-- /reno:dateien -->
