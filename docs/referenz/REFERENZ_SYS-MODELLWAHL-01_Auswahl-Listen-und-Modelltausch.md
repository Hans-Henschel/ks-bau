> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) (SYS-MODELLWAHL-01) · **Herkunft:** [Dach](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-01.md) · [W5/W6](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-W5W6.md) · [W7](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-W7.md) · [W7b](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-W7B.md) · [W8](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-W8.md) · [KADER](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-KADER.md)

# REFERENZ — SYS-MODELLWAHL-01: Auswahl-Listen und Modelltausch

> **Typ:** Referenz (Dauerwissen, kein Bauplan) · **Status:** gültiges Betriebswissen der gemeinsamen Modellauswahl · **Bearbeiter:** set-r-10

## Worum es geht (Hans-Ebene)

Die Maschine darf nicht einfach jedes erreichbare Modell wählen: Es muss auf der Erlaubt-Liste stehen und für die Aufgabe freigegeben sein. Beim Austausch eines Modells werden deshalb Abrufname und Freigabe gemeinsam in der Modellkarte gepflegt; die Erlaubt-Liste entsteht daraus automatisch; ein ausdrücklich verlangtes Modell folgt dagegen eigenen Prüfungen und kann beim Bauen mit begründeter Ausnahme weiterlaufen.

## Regeln und Dauerwissen

### 1 · Bauart eines Modelltausches

Ein Tausch ist Datenpflege an bestehenden Stellen, nicht automatisch ein Umbau der Auswahl:

- Einzige Eintragsstelle für Modellnamen und Freigaben ist die [Modellkarte](./REFERENZ_Modell-Kategorien-v0.md); `FAMILIEN_ALLOWLIST` in `scripts/model_registry.py` wird daraus abgeleitet und nicht von Hand gesetzt.
- In der Modellkarte Tabelle A die neue Zeile mit Stärke und Freigaben aufnehmen; die alte Zeile bleibt als Nachschlagewissen, ihre Freigabe wird `—`. Tabelle B bekommt den neuen Abrufnamen mit dem passenden `basismodell`; Zählzeilen werden aus den Tabellen neu ausgezählt.
- Für eine nicht gewollte `-fast`-Variante eine eigene vollqualifizierte Zeile in `scripts/model_registry.py` `GESPERRT` setzen. Die Familien-Liste allein hält sie nicht draußen: `FAMILIEN_VARIANTEN_SUFFIXE` und `_basisname_fuer_familie` kürzen sie auf denselben Basisnamen wie das erlaubte Modell.
- Die gemeinsame Test-Fixture `tests/conftest.py` `W5_TEST_KANDIDATEN` und die betroffenen Pins nachziehen. Die Fixture ersetzt die echte Kandidatenliste, nicht die echte Karten-Freigabe; grüne Tests allein belegen daher nicht den Live-Inhalt.
- Den echten Konsumenten-Pfad über `scripts/model_registry.py` `alle_kandidaten()` durchspielen: Nachfolger enthalten, Vorgänger und gesperrte Schnell-Variante nicht enthalten.

Stärke und Freigabe des Nachfolgers können nach Hans-Entscheid vom Vorgänger übernommen werden; das heißt **übernommen, nicht gemessen**. Eine Übernahme ist kein eigener Leistungsbeleg (Muster im Dach §W-MODELLWAHL-SOL61-1, W9 und KADER).

### 2 · Positivliste und Karten-Freigabe sind zwei Bedingungen

Die automatische Auswahl braucht beides: `scripts/model_registry.py` `alle_kandidaten` begrenzt die wählbare Menge; `scripts/gegencheck.py` `kandidaten_pruefer` verlangt darin die Karten-Freigabe `pruefung`. Beim automatischen Bauen liest `scripts/build.py` `_waehle_bau_modell` dieselbe Karte über `_bau_karte`; `modellkarte.hat_bau_freigabe()` akzeptiert zentral `bau` oder `bau-aufsicht`. Hersteller-Familien stammen allein aus `model_registry.hersteller()`; Ausfall bedeutet unbekannt und Ablehnung. Die Denkstufe kommt aus `eskalation.regel_denkstufe(cli, model)` nach `feedback_denkstufen_pruefer`: medium, DeepSeek high, Sol low, ohne medium die nächsthöhere Sprosse; agy-Namen tragen ihre Stufe. Ohne ausdrücklichen Effort gilt diese Regel auch für Gegencheck und Ersatz-Prüfer (smoke bleibt ohne Stufe). Die Stufenwahl startet keinen Prozess und liest keine zusätzliche Karte; ihre Auswirkung auf die Laufzeit ist ungemessen.

Die Karte ist keine bloße Beschreibung: `scripts/modellkarte.py` `kategorie_quelle` verbindet Tabelle B mit Tabelle A über `basismodell` und liest Stärke sowie Freigaben. Form und Freigabe-Inhalt sind daher Teil des Maschinen-Vertrags.

### 3 · Grenzen bei ausdrücklichen Aufrufen

- `gegencheck.py --native` benennt nur das Familien-Fach des Routers; `scripts/gegencheck.py` `_normalize_native` startet kein Modell und prüft den konkreten Modell-Suffix nicht gegen Positivliste oder Karte.
- `--pruefer-override` setzt einen Prüfer ausdrücklich. Nach der Namensprüfung prüft `scripts/gegencheck.py` `assert_pairing_fremd` auch diesen Slot auf `pruefung` und zwei verschiedene bekannte Familien; ohne Prüf-Freigabe wird er laut abgewiesen. Dafür gibt es kein Freigabe-Ventil.
- `build.py --model` prüft die Bau-Freigabe in `scripts/build.py` `_cmd_build_impl`; fehlt sie, läuft das Modell ohne Override nicht. Dort wird auch das gewollte Ventil `--bau-freigabe-override '<GRUND>'` geprüft: Es erlaubt den festen Aufruf trotzdem, verlangt einen nicht-leeren Grund und ist nicht mit `--modellwahl` kombinierbar. Der Ausnahmegrund wird dort laut gemeldet; den Erfolgsbericht mit dem Feld `bau_freigabe_override` baut und gibt `scripts/build.py` `_cmd_build_inner` aus. `scripts/build.py` `cmd_build` ist der Wrapper. Damit ist keine Aussage über eine zusätzliche dauerhafte Ablage verbunden.
- `scripts/model_registry.py` `pruefe_modellname` prüft nur die rohe Zugangsliste, nicht `GESPERRT` oder die Positivlisten. Ist diese Liste nicht lesbar, lässt diese Namensprüfung den Namen mit Meldung ungeprüft durch; das ersetzt keine Karten-Freigabe. Der Test-Weg `KS_FAKE_CLI` nimmt die Namensprüfung und beim festen Bau die Freigabeprüfung aus, ohne echten Modell-Lauf.

**Folge:** „Aus der automatischen Wahl entfernt“ ist nicht „auf jedem ausdrücklichen Weg hart gesperrt“. Das begründungspflichtige Bau-Ventil bleibt bewusst bestehen.

### 4 · Konsumenten — alle Bau- und Reno-Sets betroffen

Der gemeinsame Auswahl-Punkt wird von `scripts/gegencheck.py` `kandidaten_pruefer` über `zugangsliste` und von `scripts/eskalation.py` `kandidaten` über `_rufbare_modelle` benutzt. `scripts/build.py` `_waehle_bau_modell` zieht daraus den Bauer; `scripts/graph_prototype_w_graph2.py` verwendet den Aufruf `eskalation.kandidaten(rolle, scores=scores)`. Änderungen an Liste und Karte wirken damit nicht nur in einem Set.

Die Zen-Reserve kommt aus `scripts/model_registry.py` `zen_reserve_kandidaten`, eingebunden über `scripts/gegencheck.py` `_zen_reserve_default` und `scripts/eskalation.py` `_zen_reserve_default`.

### 5 · Laut anhalten statt eingefrorene Notfall-Liste

Die eingefrorenen Ersatzlisten sind entfernt. `scripts/gegencheck.py` `waehle_pairing` und `scripts/eskalation.py` `_rufbare_modelle` versuchen einen ausgefallenen Registry-Abruf genau einmal erneut und halten danach ohne sichere Auswahl laut an. Das ist **Policy**, keine technische Zwangsläufigkeit: Ein Listen-Abruf kann ausfallen, obwohl die Lauf-CLI noch funktioniert; eine eingefrorene Ersatzadresse könnte aber gesperrt oder verschwunden sein.

Die Zen-Reserve ist kein solcher Blind-Rückfall: Sie wird live gelesen und nur bei antwortender Registry mit erschöpftem Normal-Topf hinzugezogen. Bei totem Registry-Read greift sie nicht. Sie erweitert die Kandidatenmenge, hebt aber weder Familien-Regeln noch Karten-Freigaben auf (`scripts/gegencheck.py` `waehle_pairing`, `assert_pairing_fremd`; `scripts/eskalation.py` `kandidaten`).

### 6 · Drift-Wächter liest Inventar statt Auswahl

`scripts/modellkarte_waechter.py` `_lade_live` benutzt `scripts/model_registry.py` `bekannte_namen()` — die ungefilterte Frage „was existiert?“, nicht `alle_kandidaten()` — die gefilterte Frage „was darf gewählt werden?“. Sonst würden absichtlich herausgefilterte, weiterhin erreichbare Modelle fälschlich als tot gemeldet (Bauart 24 in der [Baufehler-Akte](../befunde/MEMO_Bau-Fehlerbilder.md)).

Für Claude liest `_lade_live` getrennt `claude_katalog_modelle()` aus `anthropic.models`: Die wählbaren Claude-Namen stammen aus der Karte und wären sonst kein unabhängiger Vergleich. Kurznamen bleiben aus diesem Vergleich. Fehlt ein voller Name aus Tabelle B im lesbaren Katalog, ist er ein toter Zugang (Exit 1); nur ein Messbeleg in Tabelle D macht daraus den Hinweis „im Katalog nicht geführt“ ohne Exit 1. Tabelle D gibt keine Freigabe und ihre Zeile entfällt, sobald der Katalog den Namen führt. Die Registry meldet fehlende Kartennamen ohne D-Beleg ebenfalls laut, lässt sie aber wählbar; `alle_kandidaten()` meldet nur freigegebene Namen gebündelt.

Ein ausgefallener oder nur teilweise antwortender Inventar-Leser darf keinen falschen Mengenvergleich erzeugen: `_lade_live` sammelt das `AUSFALL`-Signal, `pruefe` unterdrückt bei Leser-Ausfall die beiden Drift-Vergleiche. Echte verschwundene Zugänge bleiben beim erfolgreichen Inventar-Abruf erkennbar.

### 7 · Risiken beim Tausch

Fällt der Nachfolger aus, läuft der bestehende laute Ausfall-/Rotationsweg; der ausdrücklich entfernte Vorgänger wird nicht still als Rückfall behalten. Ein Eintrag in `model_scores` ist keine Voraussetzung für die Wahl: `scripts/eskalation.py` `kandidaten` nimmt auch Kandidaten ohne dortigen Metadatensatz auf; Bewertung kann Rang beeinflussen, ersetzt aber keine Freigabe.

Künftige bekannte Laufvarianten wie `-high` und `-low` werden durch `scripts/model_registry.py` `_basisname_fuer_familie` ebenfalls auf den erlaubten Basisnamen gezogen. Sollen einzelne Varianten draußen bleiben, braucht das eine ausdrückliche Daten-Sperre; unbekannte Suffixe werden nicht geraten.

## Zeiger auf den Code — Listen nicht doppelt pflegen

- `scripts/model_registry.py`: `GESPERRT`, `KONTO_ALLOWLIST`, `FAMILIEN_ALLOWLIST`, `FAMILIEN_VARIANTEN_SUFFIXE`, `ZEN_RESERVE`; Filter-Reihenfolge und Reichweite im Docstring `alle_kandidaten`.
- `FAMILIEN_ALLOWLIST` ist aus Tabelle A/B der Modellkarte abgeleitet, kein zweiter Pflege-Ort und nicht von Hand zu setzen. Kurzname-Regel für `sonnet` und `opus`: Kommentar bei der Ableitung; die Eintragsstelle der vollen Namen bleibt Tabelle B, die Freigabe steht in Tabelle A.
- Inventar-/Auswahl-Trennung und Ausfall-Schutz: `scripts/modellkarte_waechter.py` `_lade_live`, `pruefe`.

## Offene Hinweise

- **W7b-Betriebsbeleg:** Der W7b-Plan führt den Betriebsbeleg am nächsten echten opencode-go-Ausfall weiterhin als offen (Stand-Phase und Ziel-Abnahme); ein nachgetragener Abschlussbeleg ist dort nicht ausgewiesen. Das ist ein offener Hinweis, kein behaupteter neuer Ausfall.
- **W7-Ausfall-Zeile:** Der W7-Plan führt den Bau-Lauf ohne Quittung weiterhin als nachzutragen; die heutige Suche nach `MODELLWAHL-W7` in `docs/befunde/MEMO_Pruefer-Ausfaelle.md` liefert keinen Treffer. Der Akten-Nachtrag bleibt offen.

## Geparkte Reste

**agy-Kontingent — Ticket `SYS-AGY-KONTINGENT-01`:** Wer: set-r-10 · Grund: Pre-Welle-Pflicht 1 ist mangels rohem agy-`result`-Quota-Beleg blockiert · Nutzen: bei leerem Kontingent auf ein lebendes Konto ausweichen und das leere Konto merken · Risiko-wenn-nicht: agy-Prüfer fallen weiter „unklar“ aus und werden erneut gezogen · Bau-Hinweis: erster echter agy-Quota-Ausfall mit sicherbarem `result`-Rohtext → Fixture, danach Bau nach [W7-Plan §C](../../_archive/vorhaben/BAUPLAN_SYS-MODELLWAHL-W7.md); H2 = (a), H3 = ja, H4 = ja sind entschieden; Anbieter-Text typisieren, Merk-Beleg anschließen, ein agy-Konto hinnehmen und beobachten, keine neue Wechselmechanik.

Der W8-E5-Rest „Überarbeitung der Modellkarte“ wurde am 2026-10-04 durch Hans verworfen, weil das Risiko-wenn-nicht gering ist und das Doc die Modellkarte ist, deren jede Überarbeitung eine eigene Modellwahl-Welle mit eigenem Plan wäre; er kommt nicht wieder.

## Wo der Rest steht

- Stärke, Freigabe und Abrufnamen: [Modellkarte](./REFERENZ_Modell-Kategorien-v0.md), maschinell gelesen durch `scripts/modellkarte.py` `kategorie_quelle`.
- Trigger und Review des agy-Rests: Ticket `SYS-AGY-KONTINGENT-01` im [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md); die Referenz trägt die übrigen Park-Felder, kein Park-Register-Eintrag.
- Entstehung, Prüf-Urteile und historische Messwerte: die sechs Herkunftspapiere oben; sie sind kein zweiter Pflege-Ort für die lebenden Listen.
