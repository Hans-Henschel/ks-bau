> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)

# BAUPLAN SYS-BEFUNDAKTEN-01 — Regeln, Werkzeug und Grundputz für die zwei Befund-Akten

> **Bearbeiter:** set-r-8 · **Stand:** 2026-09-22 · **Klasse:** 2 · **Zone:** `Z-PLAN` · **D-Stufe:** D2 (Hans, 2026-08-29) · ✅ **Initiative komplett (W1–W5)** · 🔜 **W6 (Nachtrag, set-r-7) offen** — Voll-Abschluss/Archivierung offen-unter-Beobachtung (lebende Zitate auf die Papiere; Archivierung nach Zeiger-Umlenkung)
> **Bau-Go:** **W1 erteilt 2026-08-17** · **W2+W3 erteilt 2026-08-17** (*„W2 + W3 freigeben — der Putz beider Akten"*), Freigabe auf den eingearbeiteten Stand 2026-08-18. **W4-Rest erteilt + gebaut 2026-08-28.** **W5 erteilt + gebaut 2026-08-29 — alle Wellen erledigt, Bau komplett.** Voll-Abschluss/Archivierung offen-unter-Beobachtung (Bauplan/Konzept werden lebend zitiert; Archivierung nach Zeiger-Umlenkung).
> 🧭 [KONZEPT_SYS-BEFUNDAKTEN-01](../konzepte/KONZEPT_SYS-BEFUNDAKTEN-01.md) (Begründung, Beleglage, beide Prüf-Stationen) · [`MEMO_Pruefer-Ausfaelle.md`](../../befunde/MEMO_Pruefer-Ausfaelle.md) · [`MEMO_Bau-Fehlerbilder.md`](../../befunde/MEMO_Bau-Fehlerbilder.md) · [RENOVATION_PLAN](../RENOVATION_PLAN.md)

---

## Wellen

| Welle | Inhalt | Zustand | Vorbedingung |
|---|---|---|---|
| **W1** | `scripts/befunde.py` + `tests/test_befunde.py` + die sechs Regeln und die `sync`-Marker in beide Akten | ✅ **fertig 2026-08-17** — Tests 50/50, Audit-Tor 3 Runden, 13 Befunde behoben, veröffentlicht | — |
| **W2+W3** | Putz **beider** Akten: P1 Normalisierung · P2 Etiketten-Kollision · P3 die kaputte Zeile · P4 Bilanz · P5 Abschnitts-Ordnung · P5a Bestandslücken | ✅ **fertig 2026-08-18** — 11 Audit-Runden, 22 Befunde eingearbeitet, Runde 10 mit vollem GO | W1 |
| **W4** | Kern-Zeile P6 · **P8/P9/P10 (Auffindbarkeit: Drei-Akten-Zeiger, Verlinkung der Graph-Akte, Form-Drift)** — Plan + Kontra (2/2 GO) + Plan-Gegencheck (2×GO) im Protokoll `PROT_2026-08-21_set-r-8.md` · **Rest (W4-Rest, Weiche 2):** Archiv P7 (belegt-gelöst statt Zeitschnitt) · Melder-Anschluss — **zwei Etappen** (WFB 2.1a Werkzeug ≠ Verdrahtung): **Etappe 1** = Werkzeug (`befunde.py` `loesen`/`archiv --geloest`, Rückkehr-Reopen, Leer-Guard, `reihe()`-Lockerung, Melde-Logik in `check`) + Akte-Regel + Kern-Zeile + `SCRIPTS.md`/KONZEPT/BAUPLAN-Nachzug · **Etappe 2** = advisory `check`-Anschluss in `reno_abschluss.py` + `welle_abschluss_engine.py` | 🟢 **P6/P8/P9/P10 gebaut 2026-08-21** (Kontra 2/2 GO, Plan-GC 2×GO) · 🟢 **W4-Rest Etappe 1 gebaut 2026-08-28** (Tests 68/68, `check` Exit 0) · 🟢 **Etappe 2 (Melder-Verdrahtung) gebaut + veröffentlicht 2026-08-28** (advisory `check` in reno_abschluss.py + welle_abschluss_engine.py, R4-3 stdout+stderr, Weiche 3; Audit 2/2 GO, 136 Tests grün, main `d2731cc97`) — **W4-Rest komplett** | W2+W3 + Hans-Entscheidungen 1-3 |
| **W5** | **Katalog-Erweiterung** (neu geschnitten: **4 Kategorien `M`/`N`/`O`/`P`** statt der ursprünglich vorgeschlagenen `L`–`P` — `L` war schon als `Rechte-Absage` vergeben) + **Umwidmung** der Ausfall-Akte auf „jeder Lauf ohne verwertbares Ergebnis (Prüf- **oder** Bau-Lauf)" + Einordnung der offenen `?`-Zeilen | ✅ **fertig 2026-08-29** — Kontra 2/2 (3 gehalten, 1 gestrichen), Plan-GC R1 NO-GO (2 Funde behoben) + R2 2/2 GO, Audit-Tor 4 Runden (2× GO, alle Funde behoben); 4 neue Kategorien `M · Riegel-Fehlalarm` / `N · Auftraggeber-Fehler` / `O · Ernte-Verlust` / `P · Falsch-Grün ohne Gegenstand`; **55 der 79** offenen `?`-Zeilen eingeordnet, **28** bleiben begründet `?` (24 unmatch + 4 aus Audit zurückgenommen). Bau-Commit `7cea6a42f`, veröffentlicht nach main 2026-08-29 (`c5f295609`) | W2+W3 |
| **W6** | **Selbst-Nachzug der erzeugten Blöcke**: jeder schreibende Subcommand (`add-ausfall` · `add-belegfall` · `loesen` · `archiv --geloest`) zieht die erzeugten Blöcke (Bilanz + Bauart-Liste) **nach dem Schreiben selbst** nach; auch der Automatik-Weg (`build.py` → `fuege_ausfall`) lässt den Block nicht veraltet zurück. Ziel: `befunde.py check` steht nach **jedem** Eintrag auf Exit 0 statt auf Exit 2, bis jemand `sync` fährt | 🔜 **offen** (Auslöser: belegter Formfehler 2026-09-22 — 3 Zeilen vom 2026-09-21 ohne Nachzug, 911→914; `add-ausfall` ruft `sync` nicht) | W1–W5 |

**W2 und W3 sind als EINE Welle gelaufen** (Zusammenlegung 2026-08-17, Grund im Bau-Record): `befunde.py sync` schreibt beide erzeugten Blöcke in einem Lauf — getrennte Wellen hätten den Block der jeweils anderen Akte veraltet zurückgelassen und den Check zwischendurch rot stehen lassen.

---

## Hans-Übersicht

**Was gebaut wird:** Ein kleines Werkzeug, das in die zwei Befund-Akten einträgt, ihre Form prüft, in ihnen sucht und ihre Zahlen zählt. Dazu sechs Regeln, die oben in beiden Akten stehen.

**Warum:** Die Akten sollen die Frage „gab es diesen Fehler schon?" beantworten. Sie können es nicht mehr — gemessen stehen 118 verschiedene Schreibweisen für rund elf Etiketten in einer Spalte, und die Zusammenfassung unten steht seit dem 2026-08-06 still.

**Was sich für Dich ändert:** an Deinem Lesestoff nichts. Die Sets bauen denselben Fehler seltener zweimal, und die Zahlen in beiden Akten widersprechen sich nicht mehr.

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park

### Offene Entscheidungen

Sie liegen im [Konzept](../konzepte/KONZEPT_SYS-BEFUNDAKTEN-01.md#offene-entscheidungen--alles-was-bei-dir-liegt) und betreffen **nur W4**: Archiv für eine oder beide Akten · Schnitt-Grenze · Check als Melder oder Tor · D-Stufe. **W1 läuft ohne sie.**

---

## Vision-Anker

Die zwei Akten existieren wegen eines belegten Vorfalls (2026-08-06): derselbe Datei-Defekt wurde **zweimal** gebaut, weil das Wissen nur als Kommentar in einer einzigen Datei stand. Ihr Zweck ist eine einzige Frage — **„kommt dieses Bild schon vor?"** —, und der Zweck ist verfehlt, sobald die Antwort teurer wird als das Übersehen. Diese Initiative bringt die Akten in einen Zustand, in dem sie diese Frage wieder beantworten: nicht durch mehr Text, sondern durch eine Form, die eine Maschine lesen kann. Sie zahlt damit auf das Bau-System ein, nicht auf die KS-App — weniger doppelt gebaute Fehler je Welle.

**In Schritten:**
1. **Werkzeug + Regeln (W1):** `befunde.py` mit `check`/`sync`/`add-ausfall`/`add-belegfall`/`suche` und die sechs Regeln in beiden Akten.
2. **Grundputz (W2+W3):** die 118 Schreibweisen auf die elf Etiketten normalisieren, Bilanz und Abschnitts-Ordnung richten.
3. **Auffindbarkeit + Archiv-Weg (W4):** Drei-Akten-Zeiger, Verlinkung der Graph-Akte, `loesen`/`archiv --geloest` als Werkzeug, Melder-Anschluss in den Abschluss-Skripten.
4. **Katalog + Einordnung (W5):** vier neue Kategorien `M`/`N`/`O`/`P`, Umwidmung der Ausfall-Akte, offene `?`-Zeilen einordnen.
5. **Selbst-Nachzug (W6):** jeder schreibende Weg zieht die erzeugten Blöcke selbst nach — `check` bleibt grün, ohne dass jemand `sync` nachfährt.

**Visuelle Karte** *(ASCII-Schnell-Fallback — begründet: Auftrag legt genau eine Datei an, die gerenderte SVG entsteht mit dem ersten Bau-Go. Regel: `dokument_architektur.md` §Vision-Anker):*

```
   EIN WEG, EIN WERKZEUG — "kommt dieses Bild schon vor?"
   ─────────────────────────────────────────────────────────
   add-ausfall · add-belegfall · loesen · archiv
                    │  schreibt die Zeile
                    ▼
   _bloecke_nachziehen()  ──►  Bilanz-Block + Bauart-Liste
                    │            (abgeleitet, nie getippt)
                    ▼
   befunde.py check  ──►  Exit 0
   (Gruen heisst: die Zustaende stimmen — nicht: "hat geklappt")
```

---

## W1 — Werkzeug, Tests, Regeln

### Was entsteht

| Datei | Inhalt |
|---|---|
| `scripts/befunde.py` | `check` · `sync` · `add-ausfall` · `add-belegfall` · `suche` · **`loesen`** · **`archiv --geloest`** *(W4-Rest; `archiv --behalte`/`--vor` entfernt)* |
| `tests/test_befunde.py` | Form-Prüfung, Ableitung, Maskierung, Bestandsschutz, Abweis-Wege |
| `MEMO_Pruefer-Ausfaelle.md` | die sechs Regeln im Kopf · Marker `<!-- befunde:bilanz -->` |
| `MEMO_Bau-Fehlerbilder.md` | die sechs Regeln im Kopf · Marker `<!-- befunde:bauarten -->` |

### Die tragenden Festlegungen

1. **Zwei Ableitungs-Muster, weil die Akten ihre Kataloge verschieden schreiben** — Ausfall: `^\*\*([A-Z]) · ` (Fettdruck-Absätze) · Fehlerbilder: `^## (\d+[a-z]?) · ` (H2). *In Runde 2 des Plan-Gegenchecks aufgedeckt; Fassung 2 hatte ein Muster beschrieben, das es in der Ausfall-Akte nicht gibt.*
2. **Leere Wertemenge = lauter Abbruch (Exit 3).** Findet das Muster nichts, urteilt das Werkzeug nicht — es meldet. Nie stilles Grün.
3. **Bestandsschutz über `STICHTAG = 2026-08-17`.** Hart geprüft wird ab diesem Datum; ältere Lücken erscheinen getrennt als Bestandshinweis und zählen **nicht** als Fehler. Sonst stünde der Check am ersten Tag rot und würde abgeschaltet.
4. **Maskierte Pipes gehören zum Text.** Die Spaltenzählung entfernt `\|` vor dem Zählen — sonst gilt eine korrekt maskierte Zeile fälschlich als kaputt (genau der Fehler, den der Plan-Gegencheck R2 gefunden hat). **Die zwei Bezugsfälle werden hier über ihren Inhalt benannt, nicht über eine Zeilennummer** — Zeilennummern in diesen Akten wandern bei jedem Eintrag, und ein veralteter Zeilen-Zeiger ist Bauart 7: *korrekt maskiert* = die Zeile vom **2026-08-13, set-r-4, „NEUES BILD — Selbst-Auslöser"** · *wirklich kaputt* = die Zeile vom **2026-08-16, set-r-4, `openai/gpt-5.6-luna`, „kreist — identischer Grep in Serie"** (Stand 2026-08-17: `:344` bzw. `:399`; der Anker ist der Inhalt). Zu finden mit `python scripts/befunde.py check`.
5. **Das Werkzeug urteilt nicht.** Es prüft Form. Welches Bild vorliegt, bleibt Menschen-/Agenten-Urteil — Grenze aus dem Hans-Entscheid 2026-08-06.
6. **Keine stillen Grenzen.** `archiv --geloest` verschiebt nur belegt-gelöste Buchstaben (kein eingebauter Zeit-/Zeilen-Schnitt — die früheren `--behalte N`/`--vor DATUM` sind mit W4-Rest als Wurzel-Fix entfernt, weil sie das Archivieren ungelöster Zeilen erlaubten, was Weiche 2 verbietet). Anzeige-Grenzen (`--max-hinweise`, `--max-treffer`) sind benannt und im Text sichtbar, wenn sie greifen.

### Prüf-Stationen dieser Welle

| Station | Zustand |
|---|---|
| Kontra-Prüfung `WFB-KONTRA-01` | ✅ gelaufen (Konzept), zwei Prüfer, alle Punkte beantwortet |
| Plan-Gegencheck `WFB-PLAN-01` | ✅ zwei Runden gelaufen, alle sieben Einwände eingearbeitet; **Grenze erreicht** — Hans hat auf den eingearbeiteten Stand freigegeben |
| Test-Lauf | ✅ **50/50** (`python tests/test_befunde.py`) — von 26 auf 50 gewachsen, jeder Zuwachs ist ein Audit-Befund |
| Audit-Tor `WFB-AUDIT-02` | ✅ **drei Runden gelaufen, 13 Befunde, alle zutreffend und behoben.** Hans hat auf den eingearbeiteten Stand freigegeben (2026-08-17) |

### Audit-Verlauf W1

| Runde | Prüfer | Urteil | Befunde |
|---|---|---|---|
| **1** | `openai/gpt-5.4` · `agy/gemini-3.5-flash-high` | NO-GO / **GO** | **3** — `check` grün trotz veralteter Zähl-Blöcke · `add-belegfall` schrieb bei doppelter Nummer still in den ersten Abschnitt · beide Akten-Köpfe widersprachen der neuen Regel 6 |
| **2** | `openai/gpt-5.6-sol` · `opencode/deepseek-v4-flash-free` | NO-GO / *kein Urteil* | **6** — neuer Belegfall ohne `datei:zeile` blieb grün · fehlender Marker blieb grün · verstümmeltes Datum umging den Stichtag · Handzahl im Kopf neben dem erzeugten Block · zweiter Archiv-Lauf zerriss die Tabelle · `suche` kürzte still |
| **3** | `openai/gpt-5.6-sol` · `opencode/laguna-s-2.1-free` | NO-GO / *Lauf-Fehler* | **4** — `0000-00-00` galt als Altbestand · vertauschte Marker konnten Inhalt verdoppeln · `archiv --behalte 0/-1` war zerstörerisch · Prosa-Zahlen widersprachen dem erzeugten Block |

**Die zwei Prüfer ohne Urteil stehen als Zeilen in der Ausfall-Akte** — eingetragen mit dem Werkzeug, das diese Welle gebaut hat. Das war zugleich sein erster Betriebstest.

**Beobachtung, die über diese Welle hinausgeht:** In allen drei Runden fand sich derselbe Befund-Typ — **eine Menge, die an zwei Orten von Hand geführt wird** (Bauart 17). Jedes Mal saß er in dem Papier, das ihn beschreibt: im Akten-Kopf, im Prosa-Absatz der Ausfall-Akte, und in den Zeilen-Ankern dieses Bauplans. Das ist kein Zufall, sondern die Bauart selbst.

---

## Berührte Dateien

<!-- reno:dateien -->
- scripts/befunde.py
- tests/test_befunde.py
- docs/befunde/MEMO_Pruefer-Ausfaelle.md
- docs/befunde/MEMO_Bau-Fehlerbilder.md
- docs/befunde/ARCHIV_Pruefer-Ausfaelle.md
- agents/_kernel.md
<!-- /reno:dateien -->

> Gesamtliste der Initiative. **W1 claimt** `scripts/befunde.py` · `tests/test_befunde.py` · die zwei Akten. `ARCHIV_Pruefer-Ausfaelle.md` und `agents/_kernel.md` gehören zu W4.

---

## Bau-Record

### W1 (2026-08-17, set-r-8) — abgeschlossen

- **Werkzeug gebaut** — `scripts/befunde.py`, sechs Befehle, Exit-Vertrag 0/2/3.
- **Tests** — `tests/test_befunde.py`, 50 Fälle. Fall 5 fand vor der Inbetriebnahme einen echten Fehler: die Datumsprüfung akzeptierte `2026-08-99`, weil sie nur die Ziffernform prüfte.
- **Regeln + Marker** in beide Akten; die Akten-Köpfe auf den Hans-Entscheid vom 2026-08-17 gezogen (Bearbeitung beim eintragenden Set).
- **Drei Grenz-Korrekturen, die den Bestandsschutz erst brauchbar gemacht haben:** (a) der Stichtag zählte den Einführungstag zunächst hart — die Prüfung stand am ersten Tag rot; (b) die erste Fassung von „unlesbares Datum = neu" machte 9 Bestandszeilen rot; (c) am Ende blieb: unlesbares Datum ist immer hart, **und** der eine Bestandsfall (`2026-08-16/17`) wurde bereinigt, statt eine Ausnahme in den Code zu bauen.
- **Bereinigt in dieser Welle:** die Datums-Spanne in der Ausfall-Reihe · die Handzahlen im Prosa-Absatz · die Bauart-Zahl im Kopf der Fehlerbilder-Akte · die Zeilen-Anker in Konzept und Bauplan.
- **Nicht angefasst** — bewusst: die eine kaputte Tabellenzeile (2026-08-16, `gpt-5.6-luna`) und die 107 Bestandshinweise. Das ist W2/W3, dafür gibt es kein Go.

### W2+W3 (2026-08-17, set-r-8) — gebaut, Audit-Tor offen bei Hans

**Bau-Go:** Hans 2026-08-17, *„W2 + W3 freigeben — der Putz beider Akten"*.

**Ausfall-Akte:** 94 Etiketten geputzt (`**A**` → `A`) · **21** Freitext-Etiketten eindeutig zugeordnet, die Katalog-Definition entschied · **63** auf `?`, weil der Katalog sie nicht trägt · **12** Zeilen des Endpunkts `laguna-s-2.1-free` umetikettiert (9 × `B`→`A`, weil Ausgabe vorhanden war und `B` *„ohne jede Modellausgabe"* verlangt; 2 × `B`→`F`; 1 × `?`) · fünf unmaskierte Pipes in der einen kaputten Zeile maskiert · Bilanz erzeugt. **Kein Rohwert ging verloren** — jeder steht als `**Bild-Vermerk:**` am Anfang der Beleg-Spalte.

**Fehlerbilder-Akte:** doppelt vergebene Bauart-Nummer **15** gefunden (Eintrag von set-r-6 vom selben Tag) und auf **18** gehoben · Abschnitte in Nummern-Reihenfolge 1…18 mit `5a` nach `5`, Schluss-Abschnitt ans Ende · **26** Bestands-Belegfälle ohne Fundstelle ausdrücklich beantwortet · der von Hand gezählte Schluss-Absatz (nannte **elf von achtzehn**) durch einen Zeiger auf den erzeugten Block ersetzt.

**Zwei Werkzeug-Lücken, die der Putz sichtbar gemacht hat** (beide auf Prüfer-Befund, beide mit Test): das feste Sieben-Zeilen-Fenster um einen Belegfall **las in den nächsten hinein** — zwei Belegfälle galten durch die Fundstelle des Nachbarn als beantwortet; jetzt Blockgrenze. Und eine dritte gleichwertige Antwortform `**Fundstelle:** … \`datei\`` als **Wortlaut-Anker**: ein nachgetragener Zeilen-Zeiger wäre in dieser Akte Bauart 7. Tests **50 → 54**.

#### Audit-Verlauf W2+W3

| Runde | Prüfer | Urteil | Befunde |
|---|---|---|---|
| **1** | `openai/gpt-5.5` · `opencode-go/deepseek-v4-flash` | NO-GO / *kein Urteil* | **3** — eine Zeile blieb unnormalisiert (das Putz-Skript sprang nach der Maskierung aus ihr heraus) · zwei Zeilen trugen `—` statt `?` · eine unsaubere Zahl in meinem Prüfauftrag |
| **2** | `openai/gpt-5.6-sol` · `opencode-go/grok-4.5` | NO-GO / NO-GO | **7** — `:255` stand falsch auf `D`, `:438` falsch auf `E` (beide Alteinträge) · `:377`/`:389` waren `I` und nicht `?` · eine Fundstelle nannte die Wirkung statt den Ort · Belegfall 8 war **nicht** behoben · das Belegfall-Fenster las in den Nachbarn |
| **3** | vier Prüfer über zwei Anläufe | **kein einziges Urteil** | 0 — alle vier `kreist` bzw. Abbruch nach Ankündigung |
| **4** | `agy`-Ausweichweg (`gemini-3.1-pro-high` · `gpt-oss-120b-medium`) | **beide unbrauchbar** | 0 — einer bewertete den **Prüfauftrag** auf Sicherheit statt den Gegenstand, einer fand das Repo nicht |
| **5, 6** | `opencode` mit verschärfter Lese-Auflage | kein Urteil | 0 — `kreist` und Kontingent-Sperre |
| **7** | `openai/gpt-5.6-sol` | NO-GO | **4** — alle vier am **Nachweis**: A2 ließ ein inhaltsleeres `**Fundstelle:** \`x.md\`` durch · I2 behauptete „reine Auszeichnung" ungeprüft · I5 zählte statt zu vergleichen · I6 summierte Wörter |
| **8** | `openai/gpt-5.6-luna` | NO-GO | **4** — `BELEGFALL_ENDE` kannte `*Richtiger Griff:*` nicht · A2 noch zu weich · zwei veraltete Angaben im Prüfauftrag |
| **9** | `openai/gpt-5.6-sol` · `agy/gemini-3.1-pro-low` | NO-GO / **Falsch-GO** | **4** — I2 paarte nach **Position** statt nach Identität und suchte in der ganzen Zeile statt in der Beleg-Zelle · I6 verglich gegen ein `set` · I5b prüfte Mitgliedschaft statt Häufigkeit. *Das `GO` daneben schrieb wörtlich, es habe keinen Zugriff gehabt* |
| **10** | `opencode/nemotron-3-ultra-free` · `openai/gpt-5.6-luna` | **GO** / NO-GO | **2** — `*Richtiger Griff:*` als Blockende war ein **Rückschritt aus Runde 8** (die Zeile ist Inhalt, nicht Grenze) · der Invarianten-Nachweis lag in einem ignorierten Ordner und war für **keinen** Prüfer sichtbar |
| **11** | `laguna-s-2.1-free` · `nemotron-3-ultra-free` | kein Urteil | 0 — Abbruch nach Ankündigung bzw. 0 Byte |

**Zwei Befunde aus Runde 2 wurden belegt NICHT übernommen** und stehen mit Begründung im Commit: `:450` bleibt `?` (Bild `H` verlangt den maschinell erkennbaren `abbruch_grund "kontingent_erschoepft"`; die Zeile meldet `still`) · `:241` bleibt `?` (die zwei Prüfer derselben Runde ordneten dieselbe Zeile **verschieden** ein, `E` bzw. `G` — genau das ist die Definition von nicht eindeutig).

#### Der Prüfweg, der schließlich getragen hat (Hans-Auftrag 2026-08-18)

Nach elf Runden steht die Ursache **belegt**, nicht vermutet: der Abbruch-Beleg war zweimal wörtlich eine Zeile **aus dem vorgelegten Material** — einmal aus dem Akten-Diff, einmal aus der eigenen Test-Datei, in der derselbe Aufruf **viermal identisch** stand (`WIEDERHOLUNG_MAX = 4`). Zwei Änderungen haben den Weg geöffnet:

1. **Der Prüfer liest nicht mehr die Akten, sondern einen Zahlen-Bericht** (`plan/temp_reports/invarianten_w23.py`, sechs Invarianten, kein Akten-Text) plus den Code-Diff. Dazu eine ausgeschriebene Lese-Auflage im Prüfauftrag: enge Zeilenbereiche, höchstens ein Zitat je Befund, Ausgaben in eine Datei im Arbeitsverzeichnis.
2. **Die vierfache Test-Zeile wurde ein Helfer** (`_offene_belegfaelle`). Das ist zugleich besserer Code.

**Ergebnis: fünf verwertbare Urteile in fünf Runden** (7-11), darunter in Runde 10 ein **vollständig durchgemessenes GO**, das A1-A3 einzeln mit Zeilen-Belegen und alle sechs Invarianten gegen ihre Behauptungen prüft. **Zwölf zutreffende Befunde** aus diesen Runden sind eingearbeitet — bemerkenswert: **alle zwölf betrafen die Beweisführung, keiner die Daten.** Der Nachweis misst inzwischen jede Kategorie einzeln und geht vollständig auf: 122 unverändert + 69 nur Auszeichnung + 5 Rausch-Wort + 118 Rohtext in der Beleg-Zelle = **314 Zeilen, UNGEKLÄRT 0, Alt-Zeilen ohne Partner 0**.

**Zwei Funde, die über diese Welle hinausgehen.** Der `agy`-Zweig gab an einem Tag **zweimal ein `GO` ohne den Gegenstand gesehen zu haben** — das ist der Kandidat `P` der Katalog-Vorlage. Und der Invarianten-Nachweis lag in `plan/temp_reports/`, das ignoriert wird: **kein Prüfer konnte ihn sehen**, der halbe Prüfauftrag lief ins Leere, ohne dass es auffiel. Beides ist eingetragen bzw. behoben.

**Warum die Runden 3-6 kein Urteil liefern konnten — struktureller Befund, kein Modell-Versagen.** Der Prüfgegenstand **ist** die Akte, die die Signalwörter des Wiederholungs-Riegels als Inhalt führt. Der `abbruch_beleg` des ersten Ausfalls ist wörtlich eine Zeile **aus dem vorgelegten Diff**. Das ist Bild `J` der Ausfall-Akte in Reinform, hier auf dem Diff, der `J` beschreibt. Der bekannte Griff — *„Audit pfad-begrenzt fahren und die Melde-Datei aus dem Auftrag nehmen"* (Zeile 2026-08-15, set-r-4) — trägt hier nicht, weil genau diese Dateien geprüft werden sollen. **Alle vier Ausfälle stehen als Zeilen in der Akte**, eingetragen mit dem Werkzeug dieser Initiative.

**Freigabe erteilt (Hans 2026-08-18):** erst den Prüfweg suchen, dann den Katalog vorlegen, dann veröffentlichen. Alle drei erledigt; die Welle geht mit dem letzten substanziellen Urteil **GO** und keinem offenen begründeten Einwand nach `main`.

### W5 (2026-08-29, set-r-8) — gebaut + veröffentlicht nach main 2026-08-29 (Transport-Commit `c5f295609`)

> Protokoll: [`PROT_2026-08-29_set-r-8.md`](../../../plan/protokolle/PROT_2026-08-29_set-r-8.md)

**Bau-Weg:** delegiert. **Der Schnitt hat sich gegenüber der W2-Vorlage geändert:** vorgeschlagen waren fünf neue Buchstaben `L`–`P`; `L` ist zwischenzeitlich als `Rechte-Absage` gebaut worden (= das damalige `M · Rechte-Wand`), also entfällt `Rechte-Wand` und `Riegel-Fehlalarm` wandert von `L` auf `M`. **Vier neue Kategorien:** `M · Riegel-Fehlalarm` · `N · Auftraggeber-Fehler` · `O · Ernte-Verlust` · `P · Falsch-Grün ohne Gegenstand`.

**Scope-Frage entschieden (Hans):** Die Ausfall-Akte wird **umgewidmet** — sie sammelt gemessen jeden Lauf ohne verwertbares Ergebnis (Prüf- **oder** Bau-Lauf), nicht nur Prüfer-Ausfälle. Damit ist der Titel-Widerspruch aufgelöst statt die Bau-Läufe auszulagern.

**Mengengerüst frisch gemessen:** von **79** offenen `?`-Zeilen sind **55** einer der Kategorien zugeordnet, **28** bleiben begründet `?` (24 ohne passendes Muster + 4 im Audit aus einer `M`-Zuordnung zurückgenommen).

**Prüf-Kette:** Kontra `WFB-KONTRA-01` 2/2 (3 Angriffspunkte gehalten, 1 gestrichen) · Plan-Gegencheck `WFB-PLAN-01` R1 NO-GO (2 Funde behoben) + R2 2/2 GO · Audit-Tor `WFB-AUDIT-02` vier Runden, 2× GO (`gpt-5.5`, `gemini-3.7-high`), alle konkreten Funde behoben (`:559` G→P · `:322`+`:326-328` M→`?` · N/O-Vorrangregel ergänzt · `P` Name/Definition geklärt). `befunde.py check` grün (Exit 0).

**Berührte Dateien:** `docs/befunde/MEMO_Pruefer-Ausfaelle.md` · `docs/befunde/MEMO_Graph-Betriebsbefunde.md:14-15` · `agents/_kernel.md:49`. **Kein Code.** Bau-Commit im Worktree `7cea6a42f`, **W5 veröffentlicht nach main 2026-08-29 (Transport-Commit `c5f295609`)**.

**Damit sind alle Wellen W1–W5 erledigt — die Initiative ist komplett.** Offener Folge-Schritt: nur die Archivierung der Ticket-Papiere.
