> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md) (Zeile `SYS-GRAPH-KONTINGENT-01`, Kontingent-Bündel) · 🧭 **Navigation:** [Konzept SYS-KONTINGENT-ROUTE-01](../konzepte/KONZEPT_SYS-KONTINGENT-ROUTE-01.md) · **Nachbar:** [`KONZEPT_SYS-KONTINGENT-SPERRE-01`](../konzepte/KONZEPT_SYS-KONTINGENT-SPERRE-01.md) (baute den Merkzettel — diese Welle ändert nur seinen Schlüssel) · **Befund:** [`MEMO_Graph-Betriebsbefunde`](../../befunde/MEMO_Graph-Betriebsbefunde.md) (Board `W-KONTINGENT-ROUTE-BEFUND-R9`)

# BAUPLAN SYS-KONTINGENT-ROUTE-01 — die Sperre wandert vom Hersteller auf den Zugang

> **Bearbeiter:** set-r-9 · **Status:** 🔨 **Welle A erledigt · Welle B-a gebaut + geprüft (Hans-Bau-Go 2026-08-28) — Audit + Audit-Tor + Abschluss stehen aus.** Die Plan-Phase im [Konzept](../konzepte/KONZEPT_SYS-KONTINGENT-ROUTE-01.md) ist komplett (FVE §8, Kontra §9, Plan-Gegencheck §10 R2 = 2× GO, Scope-Erweiterung von Hans freigegeben). Welle A: Audit-Tor `WFB-AUDIT-02` **R2 = 2× GO**, 346 Tests grün, veröffentlicht nach main. Welle B-a: `scripts/eskalation.py` + Tests, 111+240 Tests grün, pyflakes sauber (Bau-Record unten). · **Stand:** 2026-08-28 · **Klasse (grob):** Welle A ~2 · Welle B-a ~2
>
> **Teil des „Kontingent-Bündels".** Der Nachbar `SYS-KONTINGENT-SPERRE-01` hat den Merkzettel gebaut (eine Anbieter-Absage wird über Läufe hinweg gemerkt). Er sperrt heute je **Hersteller-Familie** und klammerte den Graph-/Eskalations-Pfad aus. **Genau diese zwei Entscheidungen korrigiert diese Initiative** — die Sperre wandert auf den **Zugang (die Route)**, und der Merkzettel wird im Graph überhaupt erst wirksam. Alle Inhalte, Belege (`datei:zeile`) und Design-Entscheidungen dieses Bauplans sind **ausschließlich** aus dem Konzept abgeleitet.

---

## Hans-Übersicht — Wellen-Tabelle

**Was diese Initiative tut (Laien-Ebene):** Das Bau-System bezahlt seine Prüfer aus mehreren Geldbeuteln — jeder Anbieter-**Zugang** ein eigener Beutel mit eigenem Wochenlimit. Heute stellt eine „Limit erreicht"-Meldung die ganze **Hersteller-Familie** hinten an, also auch volle Beutel derselben Marke. Diese Initiative macht die Sperre am **Zugang** fest statt am Hersteller — und sorgt dafür, dass im automatischen Bau-Graphen ein leerer Beutel nur übersprungen wird, statt den ganzen Lauf abzureißen.

| Welle | Inhalt | Dateien | Klasse | Status |
|---|---|---|---|---|
| **A — Route-Schlüssel** | `providerID` als Konto-Feld (aus dem Präfix) + Sperre/Sortierung auf Konto umschlüsseln; **⚠ zzgl. Kontingent-Geschwister-Ausschluss `gegencheck.py:2191-2199` auf Konto** (Scope-Erweiterung, ✅ Hans `rein` 2026-08-23); Fremdheits-Ausschluss `:2182` bleibt Familie; **Sperr-Datei-Umstellung code-fest via Achsen-Marker-Migration** (statt Hand-Leerung — Audit-Tor R1) | `model_registry.py` · `pruefer_rotation.py` · `gegencheck.py` · `tests/*` | ~2 | ✅ |
| **B-a — Graph-Wirksamkeit** *(nach A)* | `gesperrt=` in den Graph durchreichen **+ Graph-Kandidaten mit `konto` anreichern** + Kontingent-Ausfall aus dem Infra-Deckel nehmen (überspringen/vertagen statt reißen) | `eskalation.py` · `adapter_puls.py` (nur Marker lesen) · Tests | ~2 | ✅ |

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park
**Reihenfolge fest A → B-a** (EIN Bauplan, Phasen-Blöcke, **nicht** parallel): B-a reicht das Konto-Feld weiter, das A erzeugt hat. **Beide Wellen erledigt** — Initiative baulich abgeschlossen (Bau-Kontingent bleibt Kandidat, eigene Initiative).

**Bau-Record Welle A (2026-08-28):** Gebaut nach Ebene B Schritte 1–7. Zwei Punkte aus dem Audit-Tor R1 (NO-GO gpt-5.6-sol) code-fest nachgezogen: (a) **Befund 1 code-fest** — statt Hand-Leerung ein Achsen-Marker `ACHSE_KONTO` in `pruefer_rotation.py`; `lies_sperren` gibt bei fehlendem Marker alte Familien-Keys nie als Konto-Sperre zurück und leert/markiert die `gesperrt`-Sektion einmalig (`_migriere_achse`, re-entrancy-sicher, `zuletzt` erhalten). (b) **Fail-soft konsistent** — `gegencheck.konto()`-Rückfall reproduziert `claude:anthropic` ohne Registry, Fehlerrichtung fail-open. Audit-Tor R2 = 2× GO (kimi + gpt-5.5-fast), interner Audit grün, 346 Tests grün, pyflakes sauber.

**Bau-Record Welle B-a (2026-08-28, Hans-Bau-Go):** Gebaut nach Ebene B Schritte 1–3, nur `scripts/eskalation.py` + `tests/test_eskalation.py` berührt (`adapter_puls.py`/`gegencheck.py`/`pruefer_rotation.py` nur gelesen). Änderungen mit `datei:zeile`:
- **Schritt 1 — `eskalation.py:669`/`:675`** (`kandidaten`): Kontingent-Sperre gelesen (`pruefer_rotation.lies_sperren(rotation_pfad)`, `:669`) und als `gesperrt=` an `sortiere` durchgereicht (`:675`; vorher ohne → `rang_gesperrt` konstant 0), fail-soft + P0-Hinweis wenn Sperre wirkt. Signatur (`:576-577`) um `rotation_pfad=None` erweitert (Test-Naht, rückwärtskompatibel).
- **Schritt 2 — `eskalation.py:645`** (`kandidaten`, roh-Bau): je Kandidat `"konto": gegencheck.konto(model, cli=cli)` (Plan-Korrektur, NICHT rohes `_teile`) — parallel zu `gegencheck.py:546`; präfixloser claude-Name → `claude:anthropic` statt Leerschlüssel.
- **Schritt 3 — `eskalation.py:1480`** (`entscheide`, Infra-Deckel): `PRUEF_INFRA_LIMIT` aus der `max_infra_versuche`-Grenze genommen (Variante A „überspringen, nicht zählen"). `zaehler="infra"` BLEIBT → jeder Versuch füttert weiter `gesamt` → `max_versuche_gesamt` bleibt globale Notbremse, wenn ALLE Konten leer. Echte Infra-Pannen (TIMEOUT/SERVER/LEERLAUF/TRANSIENT) bleiben bei `max_infra_versuche` gedeckelt (chirurgische Ausnahme).
- **Tests — `tests/test_eskalation.py`** +5: (a) `rang_gesperrt` im Graph nicht mehr konstant 0 + Fail-soft-Gegenprobe; (b) Graph-Kandidaten tragen `konto` inkl. präfixloses `sonnet`→`claude:anthropic`; (c) Kontingent reißt NICHT über `max_infra_versuche` (+ Gegenprobe echte Panne reißt weiter) + `gesamt`-Notbremse greift weiter.

**Test-Ergebnis:** `test_eskalation.py` 111 grün · Regression `test_pruefer_rotation.py`+`test_gegencheck.py`+`test_model_registry.py` 240 grün · pyflakes `eskalation.py` sauber. (Der eine rote `test_video_reader_single_source.py::test_paragraph_11hm_anker_verankert` ist ein vorbestehender, fremder JS-Doku-Anker-Test, von dieser Welle unberührt.)

**⚠ Offener Befund an Graph-Grenze (Schritt 3, Reichweite):** Die literale Ausnahme (nur `max_infra_versuche`) macht `max_versuche_gesamt`/`max_laufzeit_s` NOCH NICHT zur *einzigen* Notbremse bei „alle Konten leer". Ein reiner Kontingent-Loop reißt vorher an ZWEI weiteren lokalen Deckeln: **`max_stufen=2`** (`PRUEF_INFRA_LIMIT` liefert bei leeren Blockern einen stabilen Fingerabdruck → die Stufe klettert je Wiederholung → Abbruch beim 3.) und **`max_modell_wechsel=2`** (jedes Überspringen ist ein Modellwechsel). Sie ganz aus dem Kontingent-Fall zu nehmen wäre ein größerer Umbau der Eskalations-Leiter (Design-Frage 2, volle Auflösung) — bewusst NICHT auf Verdacht gebaut, Hans/Router-Entscheid.

---

## Vision-Anker

**In einem Satz:** Die Modell-Wahl entscheidet über jede Prüfung und jeden Bau — eine falsch gezogene Sperre schießt lebende Prüfer weg oder lässt tote durch; sie muss auf die Einheit zeigen, die wirklich das Limit teilt (den **Zugang/die Route**, nicht die Hersteller-Familie).

**In Schritten:**
1. Heute sperrt das System die **Hersteller-Familie** — die Einheit, die das Limit **nicht** teilt (ein leerer Geldbeutel schießt einen vollen mit weg).
2. Die Einheit, die das Limit **wirklich** teilt, ist der **Zugang/die Route** (`providerID` = ein Login = eine Wallet = ein Wochenlimit). Sie steckt schon im **Präfix** des qualifizierten Modellnamens — messbar, kein gepflegter Zettel.
3. Welle A stellt die Sperre auf die Route um; Welle B-a macht den Merkzettel im automatischen Bau-Graphen wirksam, ohne dass ein leeres Kontingent den ganzen Lauf reißt.
4. Prüfer-Fremdheit bleibt unverändert an der **Familie**: zwei Prüfer = zwei Häuser. Nur das *Zurückstellen* wandert auf den Zugang.

**Stabiles Gerüst (ASCII-Schnellskizze — SVG folgt bei Bau-Aufgriff, Gerüst bleibt):**

```
   gpt-luna (providerID "opencode-go") meldet "Limit"
        │  konto = _teile(model)[0] = "opencode-go"
        ▼
   Sperre-Key = "opencode-go" ──────────► trifft nur opencode-go/*
                                           openai/gpt-sol (Wallet voll) bleibt vorn ✓
   [Prüfer-Fremdheit bleibt an familie() — unberührt]

GRAPH (B-a):  eskalation.sortiere(...) ── liest KEINE Sperre → gesperrt= durchreichen
              leeres Kontingent ──zählt als──► Infra-Panne → Lauf reißt
                                                   └── überspringen/vertagen statt reißen
```

---

## EBENE A — Welle-Details (Hans-Sprache)

### Welle A · Die Sperre merkt sich den Geldbeutel, nicht den Hersteller

Das System merkt sich künftig „**dieser Zugang** war leer" statt „**dieser Hersteller** war leer". Damit bleibt ein volles Konto vorn, auch wenn ein Geschwister-Modell aus einem anderen Beutel derselben Marke gerade leer gemeldet hat. Der Zugang ist ablesbar — er steht schon im Modellnamen —, es wird also gemessen, nicht gepflegt. Wer zwei Prüfer paart, achtet weiterhin auf zwei verschiedene Häuser; nur das Zurückstellen wandert auf den Zugang.

### Welle B-a · Der Merkzettel wirkt endlich auch im automatischen Bau-Graphen

Zwei Teile: (1) der Graph liest den Merkzettel überhaupt (heute ignoriert er ihn komplett), und (2) ein leeres Kontingent reißt den Lauf nicht mehr ab, sondern wird übersprungen/vertagt — es ist keine kaputte Werkzeug-Panne, sondern ein „später nochmal". Heute zählt ein leerer Beutel wie eine Panne, und nach zwei Pannen bricht der ganze Lauf ab, obwohl der gebaute Code grün ist.

---

## EBENE B — Tech-Details

> **Bau-Lock-Sequenzierung (gilt für Welle A):** `scripts/gegencheck.py` steht unter **Fremd-Lock set-r `W-BAUSYS-S2-1`**. Der `gegencheck.py`-Anteil wird **übers Board mit set-r sequenziert**, nicht frei angefasst. **Kopplung, die den Lock zum Welle-Binder macht:** Die Konto-Umstellung in `pruefer_rotation.py` und das Konto-Feld in `gegencheck.py:494` sind **gekoppelt und müssen ZUSAMMEN landen** — sonst trägt der Kandidat kein `konto`, aber die Sortierung matcht darauf, und der Prüf-Pfad bricht. Der Fremd-Lock bindet damit **Welle A als Ganzes**, nicht nur die eine Datei.

### Welle A — Route-Schlüssel

*Laiennotiz: Die Sperre schlüsselt künftig auf den Zugang (den Geldbeutel) statt auf den Hersteller; der Zugang wird aus dem Modellnamen abgelesen.*

| | |
|---|---|
| **Dateien** | `scripts/model_registry.py` · `scripts/pruefer_rotation.py` · `scripts/gegencheck.py` (Fremd-Lock, s. o.) · `tests/test_pruefer_rotation.py` u. a. |
| **Klasse** | ~2 |
| **Abhängigkeiten** | baut auf dem bestehenden Merkzettel `pruefer_rotation.lies_sperren`/`merke_sperre` auf (Nachbar `SYS-KONTINGENT-SPERRE-01`, gebaut). Fremd-Lock `W-BAUSYS-S2-1` auf `gegencheck.py` → Board-Sequenzierung |
| **Abnahme** | Sperre/Sortierung/Detektion schlüsseln auf **Konto** statt `familie()`; ein volles Geschwister-Konto derselben Familie bleibt bei leerem Nachbar-Konto vorn (Belegfall Konzept §1); Test-Suite **auf die Konto-Achse überführt + grün** (nicht „grün wie vorher") |

**Schritte (Teil-Reihenfolge fest — Kopplung beachten):**

1. **`model_registry.py` — Konto aus dem Präfix bereitstellen.** Der `providerID` **ist** der Präfix des qualifizierten Modellnamens; [`_teile`](../../../scripts/model_registry.py) (`:248-264`) trennt ihn per `roh.split("/",1)` ab. **Kein `opencode models --verbose`-Abruf** (in Kontra §9/Angriff 1 gestrichen; gemessen: Präfix == `--verbose`-`providerID`, 51 Modelle, 0 Abweichungen). Der Präfix wird bereits unverstümmelt durch die Pipeline getragen (`_namen_fuer_cli` `:657-658`, `alle_kandidaten` `:730`). **Design-Frage 1 (Bau-Schritt, siehe unten)** betrifft den Sonderfall `claude`/`agy`, wo ein blanker Alias kein Präfix hat (`_teile("sonnet")` `:264` → `('','sonnet')`).
2. **`gegencheck.py:494` — Kandidaten um das Konto-Feld erweitern.** Heute hängt [`gegencheck.py:482-495`](../../../scripts/gegencheck.py) nur `eintrag["familie"] = fam` an (`:494`). **Zusätzlich `eintrag["konto"] = _teile(model)[0]`** (providerID aus dem Präfix, kein `--verbose`). Die Anreicherung sitzt in `_kandidaten_geordnet` bei `:494` (im Auftrags-Brief grob als `alle_kandidaten ~:718-731` bezeichnet — tatsächliche Stelle ist `:494`).
3. **`pruefer_rotation.py` — Schlüssel-Bedeutung auf Konto (Struktur bleibt), GEKOPPELT mit Schritt 2.** [`sortiere`/`rang_gesperrt`](../../../scripts/pruefer_rotation.py) (`:665`) matcht künftig auf **Konto** statt `eintrag.get("familie")`. Die Sperr-Datei-Struktur `{key:{bis,grund,beleg}}` **bleibt**, nur die Key-Bedeutung wechselt von Familie auf Konto ([`merke_sperre`](../../../scripts/pruefer_rotation.py) `:416`, [`lies_sperren`](../../../scripts/pruefer_rotation.py) `:251-290`). Leerstring-Wächter `:389-391` bleibt (relevant für Design-Frage 1).
4. **`gegencheck.py:2117` — Detektion auf Konto.** [`:2117`](../../../scripts/gegencheck.py) bildet heute `fam = familie(f.get("model"))` und ruft `merke_sperre(fam, …)` (`:2118-2121`). Künftig auf das **Konto** des Fundes schlüsseln statt `familie()`.
5. **⚠ `gegencheck.py:2191-2199` — Kontingent-Geschwister-Ausschluss auf Konto (Scope-Erweiterung, ✅ Hans `rein` 2026-08-23).** [`:2191-2192`](../../../scripts/gegencheck.py) legt beim Kontingent-Fall `familie(alt["model"])` in die Ausschlussmenge, Filter `:2199` matcht auf `k["familie"]` — dadurch wird ein volles `openai/gpt-sol` übersprungen, wenn `opencode-go/gpt-luna` an Kontingent scheitert (INNERHALB eines Laufs). Der **Kontingent**-Ausschluss wandert aufs **Konto** (providerID des ausgefallenen Slots). Der **Fremdheits**-Ausschluss [`:2182`](../../../scripts/gegencheck.py) und `assert_pairing_fremd` (`:299-326`) **bleiben Familie** — zwei Prüfer = zwei Häuser.
6. **Sperr-Datei beim Umstellungs-Bau EINMAL leeren (Gegencheck R1/Befund 1).** Die Sperr-Datei ist ein Laufzeit-Beiblatt mit Ablauf ≤24h (`lies_sperren` `:279-284`, `merke_sperre` `:340-342`/`:399`) und speichert namenlose String-Keys (`:285`/`:416`). Für `openai` und `anthropic` ist der **alte Familien-Key identisch mit dem neuen Konto-Präfix** (`model_registry.py:58`/`:61`). Ein vor dem Deploy geschriebener Familien-Eintrag `openai` würde nach der Umstellung bis zu 24h als **Konto-Sperre auf `openai/*`** gelesen — verlängert also genau den Fehlfall. **Fix (Teil von Welle A):** die Sperr-Datei beim Umstellungs-Bau einmal leeren (kein Umschreiben bestehender Einträge, kein Key-Namespace — sie trägt keinen bleibenden Wert). Für `zai-coding-plan→zai` und `kimi-for-coding→moonshot` kollidiert nichts (Präfix≠Familie).
7. **Test-Migration `tests/test_pruefer_rotation.py` u. a. — von Anfang im Scope.** Achsenwechsel Familie → Konto: die Tests werden von Familien- auf Konto-Keys überführt. **Abnahme-Kriterium: „auf die Konto-Achse überführt + grün", nicht „grün wie vorher".**

**Teil-Reihenfolge:** `model_registry` (`_teile` nutzbar) → **gemeinsam** `gegencheck.py:494` Konto-Feld **+** `pruefer_rotation` Konto-Umschlüsselung (Kopplung, s. o.) → `gegencheck.py:2117` Detektion → `gegencheck.py:2191-2199` Geschwister-Ausschluss → Sperr-Datei beim Deploy leeren → Test-Migration.

### Welle B-a — Graph-Wirksamkeit (NACH A)

*Laiennotiz: Der automatische Bau-Graph liest den Merkzettel jetzt wirklich, und ein leeres Kontingent überspringt statt den Lauf abzureißen.*

| | |
|---|---|
| **Dateien** | `scripts/eskalation.py` · `scripts/adapter_puls.py` (nur Erkennungs-Marker lesen) · Tests |
| **Klasse** | ~2 |
| **Abhängigkeiten** | **braucht Welle A** — reicht das `konto`-Feld weiter, das A erst erzeugt. Reihenfolge fest A → B-a |
| **Abnahme** | im Graph-Pfad ist `rang_gesperrt` nicht mehr konstant 0 (Sperre wirkt); die Graph-Kandidaten tragen `konto`; ein kontingent-erschöpftes Konto reißt den Lauf **nicht** über `max_infra_versuche` ab, sondern wird übersprungen/vertagt |

**Schritte:**

1. **`eskalation.py:652` — `gesperrt=` durchreichen (Teil a).** [`eskalation.py:652`](../../../scripts/eskalation.py) ruft `pruefer_rotation.sortiere(roh, rolle=rolle)` **ohne** `gesperrt=`, deshalb ist `rang_gesperrt` im Graph immer 0. `lies_sperren` lesen und `gesperrt=` durchreichen — **analog `gegencheck.py:519`/`:527`**.
2. **`eskalation.py:632-638` — Graph-Kandidaten mit `konto` anreichern (Teil b, Gegencheck R1/Befund 2).** Der Graph-Kandidatenbau [`eskalation.py:632-638`](../../../scripts/eskalation.py) hängt heute nur `familie: fam` an, **kein `konto`** — ohne dieses Feld matcht `sortiere` (das auf Konto umgeschaltet ist, `pruefer_rotation.py:665`) im Graph nichts. **⚠ Plan-Korrektur (2026-08-28, geht dem alten Wortlaut `konto = _teile(model)[0]` VOR):** je Kandidat `gegencheck.konto(model, cli=cli)` mittragen — den Konto-Helfer mit `cli`, **genau parallel zu `gegencheck.py:546`** (der ruft intern `model_registry.konto`, die kanonische Quelle). Rohes `_teile(model)[0]` würde regressieren: ein präfixloser Name (claude/`sonnet`) ergäbe einen LEEREN Schlüssel und der Graph-Pfad machte genau die Konten kaputt, die Welle A über das `cli`-Label (`claude:anthropic`) repariert hat. **Ohne (b) bliebe B-a wirkungslos.**
3. **Kontingent-Ausfall aus dem Infra-Deckel nehmen.** Heute landet die Absage als `PRUEF_INFRA_LIMIT` ([`eskalation.py:1010-1011`](../../../scripts/eskalation.py)), deren Reaktionen alle auf `zaehler="infra"` gehen (`:203-222`); der Deckel `max_infra_versuche=2` (`DEFAULT_POLICY` `:1045`) reißt bei `:1444-1451` (weitere Deckel im Umkreis: `max_versuche_gesamt=6` `:1042`/`:1435`, `max_laufzeit_s=3600` `:1049`/`:1426`). Der Erkennungs-Marker der Absage sitzt in [`adapter_puls.py:334-335`](../../../scripts/adapter_puls.py) (`usage limit`+`reach`, `KLASSE_BLEIBEND`, ohne Reset-Zeit). **Überspringen/vertagen statt den Lauf reißen.** Die **genaue** Zähler-Zuordnung ist **Design-Frage 2** (siehe unten).

---

## Design-Fragen als Bau-Schritte (aus Konzept §6 — im Bau belegt zu entscheiden, KEINE jetzt selbst entscheiden)

Diese drei Punkte sind **nicht vorab entschieden**. Sie werden im Bau, an belegter Stelle, Hans zur Entscheidung vorgelegt — hier stehen sie als geplante Bau-Schritte mit ihrem Verankerungspunkt.

1. **Konto-Schlüssel für die Nicht-opencode-CLIs (`claude`/`agy`).** Sie laufen **nicht** über eine opencode-`providerID`; ein blanker Alias `sonnet` hat kein Präfix ([`model_registry._teile`](../../../scripts/model_registry.py) `:264` → `('','sonnet')`), und `merke_sperre("")` verpufft am Leerstring-Wächter ([`pruefer_rotation.py:389-391`](../../../scripts/pruefer_rotation.py)). Ohne saubere Definition **regressiert** das Konto-Modell das heute über Familie `anthropic` sperrbare Router-Konto. **Eigener Recon-Schritt vor Bau (zu belegen):** wie startet `cli_adapter.py` claude/agy, welche Modell-IDs kommen dort an. Vorschlag zur Entscheidung: ein **pro-CLI-Konto-Label** (z. B. `claude:anthropic`, `agy:<konto>`) statt Präfix-Ableitung.
2. **Zähler-Zuordnung in der Eskalation (B-a Schritt 3).** Ein kontingent-erschöpftes Konto soll **nicht** gegen `max_infra_versuche` zählen — aber: eigener Topf? gar nicht zählen? Vertagung mit Wiedervorlage? Der genaue Weg ist offen und entscheidet, wie „überspringen/vertagen" sich zu den übrigen Deckeln (`max_versuche_gesamt`, `max_laufzeit_s`) verhält.
3. **Reset-genaue Sperrdauer statt blind ≤24h.** Trägt die Limit-Antwort eine `retry-after`/Reset-Zeit, könnte die Sperre **exakt bis dahin** gesetzt werden. Offene Option (Ja/Nein/„im Bau prüfen") — `adapter_puls.py:334` erkennt „usage limit" heute als **bleibend, ohne Reset-Zeit**.

---

## Bewusst draußen (Scope-Zaun, aus Konzept §5)

- **B-b (Audit vom `pruefen_node` entkoppeln) ist NICHT in diesem Bauplan.** Das ist Graph-Architektur (Klasse ~3) und teilt keine Datei mit A/B-a → **eigene spätere Welle.**
- **Kein Vorausschauen (Design bleibt reaktiv).** Weder `opencode` noch `claude` noch `agy` geben Rest/Wochenlimit/Reset ohne bezahlten Call her; das Rest-Kontingent ist **nicht auslesbar**. Es wird nicht vorhergesagt, wann ein Konto leer ist — nur reagiert, wenn es leer meldet.

---

## Kandidat — eigene Initiative: Modellwahl/Rotation fürs Bausystem (Hans-Entscheid 2026-08-28, breiter als Bau-Kontingent, KEIN Bau-Go)

*Laiennotiz: Die „leerer-Zugang"-Mechanik greift nur bei den Prüfern. Beim **Bau** selbst wird ein leeres Kontingent zwar erkannt, aber nicht gemerkt und nicht umgangen — und das Bau-Modell ist fest, nicht rotiert.*

**⚠ Scope broadened durch Hans 2026-08-28 (Disposition = eigene Initiative, nicht Kontingent-Bündel):** Der eigentliche Gegenstand ist nicht Bau-Kontingent allein, sondern **wie Bau-Modelle überhaupt gewählt werden**. Heute entscheidet der Router aus dem Bauch und nutzt vor allem native Subagents. Zielbild (wie bei den Prüfern): die Wahl stützt sich auf **Wertungen**, sobald `SYS-LANGSTACK-01` steht. **Zwischenlösung bis dahin:** die vorhandene Prüfer-Rotation auf das Bausystem ausdehnen — Modelle rotieren, aber mit **kleinerem Kandidaten-Pool** (nur bau-fähige Modelle). Belegter technischer Anschluss: die Rotations-Achse **`bauer` existiert bereits** (`eskalation.py:126/151/1667` rotiert Bau-Modelle mit `scores=`-Haken; `pruefer_rotation.py:621/638/644` kennt Bau-Note + Bau-Reißleine) — nur der manuelle Bau-Einstieg `build.py:694` schließt daran nicht an. Damit ist die Zwischenlösung **Verdrahtung an vorhandenes Gerüst**, kein Neubau, und der `scores`-Haken ist die spätere Brücke zu LangStack/`SYS-BENCH-01`.

**Anlass:** Hans-Frage 2026-08-28 („warum nur Prüfer?"), read-only am Code belegt. Der Merker/Ausweich-Mechanismus von Welle A/B-a sitzt allein im **Prüfer**-Pfad, weil nur dort die Modellwahl eine Rotation über viele Zugänge ist.

**Belegte Lücke (drei Teile, `datei:zeile`):**
1. **Bau merkt nichts:** `build.py`/`cli_adapter.py` erkennen die Kontingent-Erschöpfung (`abbruch_grund=kontingent_erschoepft`, benannt in `build.py:741`), rufen aber nie `merke_sperre` → ein Folgelauf zieht denselben leeren Zugang erneut.
2. **Bau weicht nicht aus:** harter Abbruch `EX_RUN_ERROR` (`build.py:730`), kein Modell-/Zugangswechsel; das Bau-Modell ist **fest** (`run_adapter(args.cli, args.model, …)` `build.py:694`) — eine Sperre würde hier gar nicht gelesen.
3. **Graph unterscheidet nicht:** ein leeres Bau-Kontingent wird nur als generisches `BAU_FEHLER` klassifiziert (`eskalation.py:964`); das Limit-Muster `_MUSTER_LIMIT` läuft **nur auf den Prüf-Bericht** (`:1010`), nie auf die Bau-Ausgabe → der Graph eskaliert Effort→Modellwechsel blind nach Score und reißt nach `max_modell_wechsel=2`.

**Vorbedingung vor Bau:** die Bau-Modellwahl muss überhaupt **mehrere Zugänge** kennen (heute festes `args.model`). Ohne rotierbaren Bau-Pfad nützt kein Merker → diese Welle ist **größer als A/B-a**, evtl. **eigene Initiative** wert. Zu klären beim Aufgriff: gehört sie ins Kontingent-Bündel oder in eine Bau-System-Initiative.

**Status:** 📋 Kandidat, **kein Bau-Go**, kein Claim. **Disposition Hans 2026-08-28: eigene Initiative** („Modellwahl/Rotation fürs Bausystem"), breiter als Bau-Kontingent. Graduiert zu eigenem `RENOVATION_PLAN`-Ticket, sobald der Plan frei ist (reist mit der B-a-Ticketzeile); wird beim Aufgriff sauber geschnitten (Zwischenlösung Rotation vs. Zielbild wertungsbasiert).

---

## Pflicht-Kette nach jeder Welle (kein Bau-Go = noch nicht ausgelöst)

Für **Welle A** und **Welle B-a** jeweils, in dieser Reihenfolge:

1. **Audit** — Reno-Audit (`ks-code-auditor` / Reno-Audit-Rolle, read-only) auf den gebauten Stand.
2. **Gegencheck** — `scripts/gegencheck.py` als Audit-Tor (`WFB-AUDIT-02`, zwei nativ-fremde Prüfer, Exit-Vertrag 0=GO/2=NO-GO).
3. **Abschluss** — `scripts/reno_abschluss.py` (Reno-Weg). **Publish nach `main` NUR über `reno_abschluss.py`** — kein Branch-Merge, kein direkter origin-Push.

---

> **Stand dieses Bauplans:** ✅ **Beide Wellen erledigt.** Welle A (Commit `69dc02941`, Audit-Tor R2 2× GO, nach main veröffentlicht) · Welle B-a (`scripts/eskalation.py` + Tests, 351 grün, pyflakes sauber, Audit 🟢, Audit-Tor 2× GO: kimi-k3 + gpt-5.5). Offener Reichweiten-Befund an Schritt 3 als späterer Feinschliff notiert (Stufen-/Modellwechsel-Deckel, siehe Bau-Record). **Bau-Kontingent** bleibt Kandidat für eine eigene Initiative.

## Berührte Dateien

Vereinigte Liste Welle A + B-a (Quelle: die `Dateien`-Zeilen der Wellen-Karte + §7 im [Konzept](../konzepte/KONZEPT_SYS-KONTINGENT-ROUTE-01.md)). Der Konzept-Zwilling trägt `(keine)` und zeigt hierher.

<!-- reno:dateien -->
- scripts/model_registry.py
- scripts/pruefer_rotation.py
- scripts/gegencheck.py
- scripts/eskalation.py
- scripts/adapter_puls.py
- tests/test_model_registry.py
- tests/test_pruefer_rotation.py
- tests/test_gegencheck.py
- tests/test_eskalation.py
<!-- /reno:dateien -->
