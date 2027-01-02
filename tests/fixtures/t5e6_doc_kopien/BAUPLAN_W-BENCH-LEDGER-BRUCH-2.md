# BAUPLAN W-BENCH-LEDGER-BRUCH-2 — Lager-Kette nach Block-Neuschrieb heilen

> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)

**Stand (ein Satz):** 2026-08-12 (nach W-BENCH-LEDGER-BRUCH-2) — Kette geheilt, Validator 🟢 39 Ereignisse ohne Brüche, Audit GO.

🧭 [Board-Vorschlag von set-d](../../../plan/protokolle/PROT_2026-08-12_set-c.md) · [Vorgänger-Reparatur W-SBL-Ledger-1](../../../scripts/_scratch/rechain_2026-07.py) · Owner **Set-C** (Bench-Eigentümer, Commit 452d70fe3)

| Welle | Klasse | Status | Dateien |
|---|---|---|---|
| W-BENCH-LEDGER-BRUCH-2 | 2 | ✅ gebaut, Audit GO | `docs/renovation/bench_data/live/2026-07.jsonl` · `scripts/bench_live_schema.py` (Reparatur-Chronik) · `scripts/_scratch/rechain_ledger_2026-08-12.py` |

---

## Hans-Übersicht

**Was die Initiative tut:** Im Bench-Protokoll hängt jeder Eintrag über eine
Prüfsumme am vorigen — reißt diese Kette, sperrt das Bau-System das Hochladen
auf GitHub für **alle** Sets. Beim Aufräum-Commit vom 12.08. ist eine alte Kopie
der Datei aus einem anderen Set mit hineingerutscht; dadurch stehen zwei
Einträge doppelt drin. Diese Welle räumt die Doppelten weg und hängt zwei echte
Einträge, die nie ordentlich eingetragen wurden, korrekt hinten an.

| Phase | Welle | Status | Was sich für Dich ändert |
|---|---|---|---|
| 1 — Heilung | W-BENCH-LEDGER-BRUCH-2 | ✅ | Veröffentlichen auf GitHub geht wieder — für jedes Set, nicht nur Set-C |
| 2 — Wurzel | offen, an Set-D | 📋 | Diese Datei kann dann nicht mehr versehentlich blockweise überschrieben werden |
← Legende: ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park.

**Stand-Phase:** Phase 1 (1/1 ✅) · **Nächste an:** Phase 2 liegt bei Set-D · **Park:** keine

---

## Vision-Anker

**Ein Satz:** Das Bench-Lager ist wieder eine lückenlose Kette, in der jedes
Ereignis genau einmal steht — und jeder Eingriff daran im Code nachlesbar ist.

**Schritte dorthin:**

1. Veraltete Zweitfassungen entfernen (`5f49d266`, `7c8dc8db`)
2. Verwaiste echte Ereignisse ans Kettenende nachtragen (`7a4a62c1`, `ae043b4d`)
3. Cutover-Anker unangetastet bei 27 lassen
4. Reparatur in `LEDGER_CHAIN_REPAIRS` eintragen
5. Validator 🟢 → `push-github` wieder offen für alle Sets

**Visuelle Karte:**

```
JETZT (41 Zeilen, Tor 🔴)                ZIEL (39 Zeilen, Tor 🟢)

 1..24  Alt-Bestand ungehasht             1..24  Alt-Bestand ungehasht
   25   7a4a62c1  ungehasht  ← schiebt     25..27  Alt-Bestand  (= 27 gesamt,
   26   f15065e3  ungehasht    den Anker            passt exakt zum Anker)
   27   fcdff859  ungehasht
   28   9fc5380f  ungehasht  ← BRUCH      28   b9cc5490 ──┐  Genesis der Kette
   29   b9cc5490  hash 6d7f              29   5f49d266 ──┤
   30   5f49d266  hash 35b4  (repariert)  30   7c8dc8db ──┤
   31   5f49d266  hash 8935  ← DOPPEL     31..36  ...    ──┤  durchgehend
   32   7c8dc8db  hash da1c  (repariert)  37   818fff72 ──┤  verkettet
   33   7c8dc8db  hash d195  ← DOPPEL     38   7a4a62c1 ──┤  neu angehängt
   34   ae043b4d  prev=null  ← BRUCH      39   ae043b4d ──┘  neu angehängt
   35..41 verkettet
```

## Ebene A — Was ist los, in einem Absatz

Im Bench-Lager hängt jeder Eintrag über eine Prüfsumme am vorigen — wie Glieder
einer Kette. Ein Tor im Veröffentlichungs-Ablauf prüft die Kette nach jedem Merge
und **sperrt bei Bruch das Hochladen auf GitHub für alle Sets**. Die Kette ist
gerissen. Repariert werden muss sie von Set-C, weil das Lager Set-C gehört.

## Ebene B — Befund, gemessen

### Was gemessen wurde

| Prüfung | Ergebnis |
|---|---|
| Validator im Set-C-Worktree | 🟢 37 Ereignisse, keine Brüche |
| Validator im Hauptordner | 🔴 41 Ereignisse, **6 Brüche** |
| Stand vor Commit `de9adae36` | 🟢 37 Ereignisse, keine Doppelungen |
| Tor-Aufruf | `welle_merge.py:1833`, läuft **vor** `push-github` |

### Die vier zusätzlichen Zeilen

`de9adae36` (2026-08-12, Autor Hans, „10 nie angekommene Panel-/Bench-Dateien
nachgereicht") hat die Datei als **einen Block** neu geschrieben — Diff-Hunk
`@@ -1,33 +1,37 @@`. Dabei kam eine **veraltete Kopie aus einem set-r-1-Worktree**
herein (Ursprung `f53cd07a7`, „W-SKILLS-6 Housekeeping … bench-jsonl committen").
Diese Kopie war älter als die Reparatur vom 2026-07-24.

| Zeile | event_id | Welle · Set | Art |
|---|---|---|---|
| 25 | `7a4a62c1` | W-SKILLS-6 · set-r-1 | echtes Ereignis, **ungehasht** eingefügt |
| 31 | `5f49d266` | W-VidRef-3 · set-b | **veraltete Doppelung** (Fassung vor der Reparatur) |
| 33 | `7c8dc8db` | W-VidCard-AudioAxis-1 · set-e | **veraltete Doppelung** (dito) |
| 34 | `ae043b4d` | W-SKILLS-KERN · set-r-1 | echtes Ereignis, gehasht aber **unverkettet** |

**Kernbefund, abweichend vom Board-Vorschlag:** set-d ordnet es als *Kettenbruch*
ein und nennt `rechain_2026-07.py` als Vorlage. Gemessen ist es eine
**Verdopplung**: `5f49d266` und `7c8dc8db` stehen je **zweimal** in der Datei,
einmal repariert und einmal in der Ursprungsform. Die Meldung „mehrere
Genesis-Ereignisse" ist die Folge, nicht die Ursache. Die Vorlage von damals
passt deshalb nicht — sie verkettet neu, hier muss zuerst entdoppelt werden.

**Verloren ist nichts:** alle 37 heilen Zeilen sind unverändert vorhanden
(Vergleich Hauptordner gegen Set-C-Worktree über `event_id`+`event_hash`).

**Zweiter Fall derselben Art:** `111d065ca` (2026-07-31) heilte bereits eine
Ketten-Gabelung in derselben Datei. Das Fehlerbild ist damit wiederholt.

## Vorgehen

1. **Zwei veraltete Doppelungen entfernen** (`5f49d266`@`89359295`,
   `7c8dc8db`@`d195ffdd`). Kein Informationsverlust: beide Ereignisse bleiben in
   ihrer reparierten Fassung im Lager. Es verschwindet keine Tatsache, nur ein
   zweiter Abzug derselben.
2. **Die zwei echten set-r-1-Ereignisse ans Kettenende nachtragen**
   (`7a4a62c1`, `ae043b4d`), Inhalt **unverändert**, neu gehasht über
   `schema.compute_event_hash` gegen den jeweiligen Kettenkopf, sortiert nach
   ihrem eigenen `datum`.
3. **Cutover-Anker bleibt bei 27** — ausdrücklich nicht nachgeführt.
   `bench_live_schema.py:428-441` begründet den festen Anker damit, dass er genau
   das Einschmuggeln ungehashter Zeilen verhindern soll. Ihn zu erhöhen hieße,
   den Wächter für seinen eigenen Anlassfall abzuschalten. Durch Schritt 2 fällt
   die ungehashte Zeile aus dem Alt-Bestand heraus, der Anker passt wieder exakt.
4. **Keine fremden Hashes anfassen.** Kein Ereignis von set-b/set-e/set-f wird neu
   berechnet — nur die zwei nachgetragenen bekommen erstmals eine gültige
   Verkettung.
5. **Eintrag in die Reparatur-Chronik** `LEDGER_CHAIN_REPAIRS`
   ([bench_live_schema.py:471](../../../scripts/bench_live_schema.py)) — **Pflicht,
   nicht Kür.** Der Kopf der Konstante (Z. 450-460) verlangt sie für **JEDE**
   nachträgliche Ketten-Feld-Korrektur an bereits geschriebenen Lager-Zeilen,
   damit der Beleg auch **ohne Git-Historie** einsehbar bleibt. Betroffen sind
   alle vier Ereignisse: `ae043b4d` (vorhandene Hash-Felder werden neu berechnet),
   `7a4a62c1` (bekommt erstmals Hash-Felder) sowie `5f49d266` und `7c8dc8db`
   (veraltete Zweitfassung entfernt — eine Entfernung wiegt schwerer als eine
   Korrektur und gehört erst recht in die Chronik). Zweiter Eintrag im Tupel,
   der bestehende von 2026-07-24 bleibt unverändert.

   *Nachgetragen nach Plan-Gegencheck Runde 1 (`gpt-5.6-terra`, begründetes
   NO-GO): der Plan schloss `bench_live_schema.py` zuvor aus und hätte die
   Reparatur damit unvollständig dokumentiert zurückgelassen.*

## Belegte Simulation (bereits gefahren, nichts geschrieben)

Reparatur im Zwischenspeicher nachgebaut und gegen den **echten Validator**
geprüft:

```
Ereignisse gesamt: 39 (gehasht: 12, ungehasht/vor Cutover: 27)
Kette verifiziert: keine Brueche gefunden.
```

27 ungehashte Zeilen = **exakt** der Anker. Nachgetragen: `7a4a62c1` →
`417e0357`, `ae043b4d` → `a8d968d9`.

## Bewusst anders

- **Kein dauerhafter Reparatur-Schalter** im Schreiber — Einmal-Skript unter
  `scripts/_scratch/`, wie beim Vorgänger (`bench_live_record.append_event`
  bleibt der einzige produktive Schreiber).
- **Kein Auto-Repair im Tor.** Ein Rewrite während des Merges würde den
  Nachweis-Zweck der Kette untergraben.
- **Kein Löschen echter Ereignisse.** Entfernt werden ausschließlich zwei
  Doppelungen, deren Inhalt woanders in der Datei erhalten bleibt.

## Bau-Bericht (2026-08-12)

**Gebaut** über `scripts/_scratch/rechain_ledger_2026-08-12.py`, Commit `6724a34e1`.

| Nachweis | Ergebnis |
|---|---|
| Validator | 39 Ereignisse · 12 gehasht · **27 ungehasht = exakt der Anker** · keine Brüche |
| Ereignis-Verlust | keiner — jede `event_id` aus dem Vorher-Stand ist noch da |
| Nutzdaten | unverändert, nur Kettenfelder der zwei nachgetragenen Ereignisse |
| Fremde Hashes | keiner neu berechnet |
| Tests | 6 rot vorher → 4 rot nachher; `test_e` + `test_e2` geheilt, **keiner neu kaputt** |
| Audit | 🟢 GO (`glm-5.2`, alle acht Prüfpunkte bestätigt) · `gpt-5.6-sol` abgebrochen |

Nachgetragen: `7a4a62c1` → `417e0357`, `ae043b4d` → `a8d968d9`.

### Zwischenfall: der Audit-Lauf hat den Prüfling verändert

Der Audit-Prüfer stellte den im Auftrag geforderten Vorher/Nachher-Test **selbst
nach** und schrieb dafür die unreparierte Fassung ins Arbeitsverzeichnis zurück
— und ließ sie dort liegen. Der unmittelbar folgende PROT-Commit `2e02a1309` nahm
sie mit und revertierte die Heilung **still** (zurück auf 41 Zeilen, 6 Brüche).

**Der Prüfer hat es selbst gemeldet** („Der Commit tituliert *Lager-Heilung*,
bewirkt aber das Gegenteil"). Ohne diesen Hinweis wäre ein kaputtes Lager nach
main gegangen — der Merge wäre am Tor gescheitert, aber die Ursache wäre im
Dunkeln geblieben. Wiederhergestellt in `3e6a7e9a3`.

**Fehlerbild für die Sammlung:** Ein Audit-Lauf **mit Schreibrecht** auf den
geprüften Arbeitsordner kann den Zustand des Prüflings verändern. Audits gehören
read-only oder in eine Kopie. Verschärfend: der Prüf-Auftrag hat den Prüfer
ausdrücklich zum Nachstellen des Tests aufgefordert — die Aufforderung war
richtig, der fehlende Schreibschutz nicht.

## Offen / nicht in dieser Welle

Die **Wurzel** ist nicht mitrepariert: Die Datei geht zum zweiten Mal kaputt,
weil eine hash-verkettete Anhäng-Datei wie eine gewöhnliche Datei mit-committet
und dabei blockweise überschrieben werden kann. Solange das so bleibt, passiert
es ein drittes Mal. Gehört als eigener Punkt an Set-D (Bau-System-Mechanik).
