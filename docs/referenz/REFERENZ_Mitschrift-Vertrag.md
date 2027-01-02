> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)
> 🧭 **Gegenstand:** die Trace-/Mitschrift-Schicht in `scripts/cli_adapter.py` · **Herkunft der Substanz:** `docs/renovation/bauplaene/BAUPLAN_SYS-SICHTBARKEIT-01.md` (Schicht 4 + Feld-Vertrag), **archiviert in Welle R** · **Nachfolge-Initiative für die offenen Stufen:** `SYS-LANGSTACK-01`

# Mitschrift-Vertrag — was bei jedem Modell-Start mitgeschrieben wird

**Stand:** dauerhaft gültig (Referenz — kein Datum; Änderungen laufen über ein neues Ticket)

---

## 1. Worum es geht

**Einfach:** Startet das Bau-System ein fremdes Modell — für einen Bau, eine Prüfung, einen
Plan-Wettbewerb, eine Abnahme oder einen Rauch-Test —, entsteht nebenbei ein Eintrag: **wer**
lief, **welches Modell**, **für welches Set und welche Welle**, **wofür**. Ohne Zutun, niemand
trägt etwas ein. Dieses Blatt sagt, was drinsteht, was ausdrücklich **nicht**, und woran man
merkt, dass ein Aufrufer vergessen wurde.

**Technisch:** Gegenstand ist die Trace-Hülle um `cmd_run` in `scripts/cli_adapter.py`
(Sammel-Kommentar `:171-193`, Felder `:633-662`, Ergebnis-Werte `:240-245`, `:769-785`). Sie ist der Engpass:
alle Aufrufer starten ihre Läufe über dieselbe Datei, deshalb genügt **eine** Hülle für alle.

## 2. Herkunft — und warum dieses Blatt kurz ist

Die Substanz stammt aus dem Bauplan des erledigten Vorhabens `SYS-SICHTBARKEIT-01`
(`docs/renovation/bauplaene/BAUPLAN_SYS-SICHTBARKEIT-01.md`, Schicht 4 und Feld-Vertrag).
**Dieser Bauplan wird in Welle R archiviert**; sein Bau-Verlauf — Messreihen, Audit-Runden,
Plan-Gegenchecks — geht mit, weil er den Weg beschreibt und nicht den Zustand.

**Die Mechanik wird hier bewusst nicht abgeschrieben.** Hüllen-Felder, Aus-Weiche, Spät-Import,
Fehlerverhalten und die Begründung jedes Feldes stehen vollständiger am ausführenden Code
(`scripts/cli_adapter.py:171-193`, `:195-224`, `:462-495`), gehalten von 50 Tests in
`tests/test_cli_adapter_trace.py`. Dieses Blatt trägt, was **dort nicht steht**: den Wertevorrat
als Vertrag, die Vollständigkeits-Bedingung über die Aufrufer, die ehrliche Betriebs-Grenze und
den Aus-Schalter.

## 3. Was ein Eintrag trägt — und was nicht

**Einfach:** Der Eintrag ist eine **Hülle**, kein Inhalt. Er sagt, dass ein Lauf stattgefunden hat
und unter welchen Umständen — nicht, was gefragt und was geantwortet wurde.

**Technisch — die Hülle:** `cli` · `model` · `set_id` · `welle_id` · `anlass` · `pruef_art`, dazu
wahlweise `rolle` und `effort` (Feldliste `scripts/cli_adapter.py:633-662`). **Zwei Klassen, und
der Unterschied ist Vertrag:** `cli` und `model` sind Pflichtargumente und bekommen **keinen**
Platzhalter — ein fehlender Wert wäre dort ein Aufruf-Fehler und darf nicht kosmetisch zugedeckt
werden; die übrigen fallen auf `TRACE_UNBEKANNT` (`:231`), also auf ein **sichtbares** `unbekannt`
statt auf ein fehlendes Feld. Aus dem Lauf-Ergebnis kommen vier Pflicht-Werte hinzu
(`TRACE_ERGEBNIS_FELDER`, `:240`) und zwei wahlweise (`TRACE_ERGEBNIS_OPTIONAL`, `:245`:
`verbrauch_quelle` = woher die Token-Zahlen stammen bzw. warum keine da sind, `verbrauch_cache`
= `fehlt`, wenn der Anbieter Cache-Zahlen nicht durchgehend meldete), beide als Positiv-Liste
durchgesetzt (`_trace_ergebnis`, `:769-785`). **Einfach:** Bei pi- und agy-Läufen mit echten Zahlen
hängt unter der Hülle eine Generation `cli_adapter.verbrauch` (Modell, Tokens; Ticket #1508 W6,
`_verbrauch_in_spur`, `:812`).

**Ausdrücklich NICHT im Eintrag:** Prompt-Text, Prompt-Pfad, Modell-Antwort
(`scripts/cli_adapter.py:178-182`) — keine Nachlässigkeit, sondern die Grenze der Stufe:
Modelltext braucht eine eigene Größen-Entscheidung nach der Regel „keine stillen Limits".

**Die Ergebnis-Werte stehen nur da, wenn der Modell-Lauf stattgefunden hat.** Bricht der Adapter
vorher ab (fehlende Prompt-Datei, unbekannte CLI, Rollen-Fehler, Secret-Riegel), trägt der
Eintrag nur den Exit-Code — Werte zu erfinden wäre die unehrliche Antwort.

## 4. `anlass` — ein geschlossener Wertevorrat, kein Freitext

**Einfach:** Das Feld „wofür lief das" hat genau fünf erlaubte Antworten. Ein sechster Wert wird
nicht still eingetragen, sondern lässt den Aufruf scheitern.

**Technisch:** `TRACE_ANLAESSE = ("bau", "pruefung", "panel", "abnahme", "smoke")`
(`scripts/cli_adapter.py:467`). Ein Fremdwert prallt an der Argument-Annahme mit **Exit 2** ab
(`--anlass` mit `choices`, `:1859`) — dieselbe Haltung wie bei `--rolle`. **Kein Default auf
`bau`:** ein falscher Wert wäre schlimmer als ein sichtbar leerer; fehlt der Schalter, steht
`unbekannt` im Eintrag. Die Begründung für die Geschlossenheit steht am Code (`:474-477`) und
stützt sich auf das Bau-Fehlerbild „Der positionsblinde Leser"
(`docs/befunde/MEMO_Bau-Fehlerbilder.md` §2), zweimal belegt.

Daneben steht der zweite geschlossene Vorrat `TRACE_PRUEF_ARTEN` (`:488`): `anlass` erklärt den
**Verbrauch**, `pruef_art` die **Qualitäts-Station**.

## 5. Die Vollständigkeits-Bedingung — hier hängt der Wert der Mitschrift

**Einfach:** Die Mitschrift ist nur so vollständig wie die Liste derer, die ihre Kennung
mitgeben. Es gibt **keinen Automaten**, der das prüft — der Melder ist der Eintrag selbst.

**Technisch — der Vertrag:** Jeder Aufrufer von `cli_adapter.py run` reicht `--set-id`,
`--welle-id` und `--anlass` durch. Wer das nicht tut, erscheint in der Mitschrift als
`set_id=unbekannt` / `anlass=unbekannt`, in derselben Tabelle wie alle anderen — **das ist der
Melder für einen vergessenen Aufrufer**, ausdrücklich so gebaut
(`scripts/cli_adapter.py:479-482`).

**Warum kein Automat:** Zwei Versuche, dieselbe Vollständigkeit über Quelltext-Analyse zu
garantieren (erst Grep, dann AST), sind an den gemischten Pfad-Bauformen der Aufrufer
gescheitert und wurden gestrichen (`scripts/cli_adapter.py:483-485`). Die Bedingung ist damit
**Disziplin plus sichtbarer Melder**, nicht Mechanik — wer einen neuen Aufrufer baut, trägt die
drei Schalter selbst nach.

**Die Aufrufer, gemessen** (`grep -rn '"--anlass"' --include="*.py" scripts/`): `build.py:289`
(`bau`) · `gegencheck.py:1538` (`pruefung`) · `panel_plan_dispatch.py:338` (`panel`) ·
`abnahme_router_matrix.py:190` (`abnahme`) · `adapter_smoke.py:253` (`smoke`) ·
`langstack_bau.py:271` und `langstack_probe.py:385` (beide `pruefung`, aus der
Nachfolge-Initiative). **Die Zahl ist kein Vertragsbestandteil** — sie wächst mit jedem neuen
Aufrufer; der Vertrag ist die Bedingung darüber, und der Grep-Befehl ist die Nachmessung.

## 6. Die drei Riegel — der Mitschreiber darf nie einen Bau verhindern

`scripts/cli_adapter.py` ist P0-Infrastruktur **aller** Sets. Deshalb ist die Hülle dreifach
fail-open gebaut — Aus-Weiche (ohne Schalter gar keine Hülle) · bewachter Spät-Import (das
Fremd-Paket wird **nie** auf Modulebene geholt, weil `cli_adapter.py:2` wörtlich „Reine Stdlib"
zusichert) · Ausführungs-Riegel (jeder Fehler wird gemeldet, nie an den Aufrufer durchgereicht).
Begründung im Einzelnen: `scripts/cli_adapter.py:184-192`.

**Die Zusage lautet: in allen drei Fällen läuft der Lauf genau einmal und liefert denselben
Exit-Code.** Genau das nagelt die Testreihe fest — sie prüft die **Unschädlichkeit**, nicht das
Ankommen beim Fremddienst, und schießt in keinem Fall gegen den echten Dienst
(`tests/test_cli_adapter_trace.py:1-12`).

## 7. Die ehrliche Betriebs-Grenze — und der Aus-Schalter

**Die Einträge stehen nebeneinander, nicht ineinander.** Ein Bau-Lauf und die zwei Prüfungen
derselben Welle sind **drei getrennte Vorgänge**, kein gemeinsamer. Der Grund ist gemessen: jeder
Modell-Start läuft als eigenes Programm und weiß nichts von dem, der ihn gerufen hat. Wer
auswertet, gruppiert über `welle_id`/`set_id` — eine Verschachtelung gibt es nicht.

**Der Aus-Schalter:** Ohne die Umgebungs-Variable `LANGSMITH_TRACING` (erlaubte Werte
`1`/`true`/`yes`/`on`, `scripts/cli_adapter.py:200`) ändert sich am Verhalten nichts —
byte-gleicher Lauf, byte-gleicher Exit. Damit lässt sich die Mitschrift jederzeit abschalten,
ohne den Bau anzufassen; `LANGSMITH_TRACING_MODE` (`:219`) wählt den Modus des Anbieters.

**Nicht Gegenstand dieses Blattes:** Modelltext im Eintrag (Prüfer-Urteil, geschriebene Dateien),
das Zusammenführen mehrerer Läufe zu einem Vorgang — eigene Stufen der Nachfolge-Initiative — und
die Wertung selbst (welches Modell taugt, was es kostet).

## 8. Offene Punkte, benannt statt verschwiegen

- **Zwei Befunde aus dem Herkunfts-Bauplan betreffen fremdes Gebiet (Set-C)** — die fälschbare
  Note im bestehenden Prüfstand und ein Zeit-Riegel, der nur den direkten Prozess beendet. Sie
  gehen per Handoff und sind hier bewusst **nicht** aufgenommen: ob sie in eine Referenz oder in
  den Handoff gehören, ist nicht entschieden.
- **Drei Park-Karten des Herkunfts-Bauplans** sind vor dessen Archivierung gegen das
  `REFERENZ_Park-Register.md` abzugleichen — nach der Park-Regel braucht `geparkt` ein
  Park-Artefakt.
