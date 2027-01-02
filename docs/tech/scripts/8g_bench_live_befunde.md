# Feld-Vertrag Ausführungsbefunde — `scripts/bench_live_schema.py` (Ereignis `finding_recorded`)

Auffällige Plan-, Prüf- und Bau-Läufe werden so festgehalten, dass Beobachtung, Beleg und Hypothese getrennt bleiben. So lässt sich mit der Zeit unterscheiden: Modellverhalten, CLI-/Harness-Eigenheit, Prozessfehler oder Überschneidung. Ein Eintrag beweist noch keine Ursache und ändert weder Modellwertung noch Prozessregel.

## Lesart

| Feld | Bedeutung |
|---|---|
| Router | CLI und Modell, das den Ablauf geplant oder entschieden hat. |
| Ausführung | CLI, Modell und Adapter, die den konkreten externen Lauf ausgeführt haben. |
| Beobachtung | Was ist konkret passiert, ohne Deutung. |
| Kandidaten | Modell, CLI/Harness, Prozess oder unbekannt; mehrere sind erlaubt. |
| Belege | Logs, Tests, Zeitpunkte und reproduzierbare Schritte. |
| Gegenbeleg | Was im selben Umfeld funktioniert hat. |
| Wirkung | Zeit, Kosten, Blockade oder Nacharbeit. |
| Status | offen, eingegrenzt, bestätigt oder verworfen. |

**Regel:** Erst wiederholbare Belege über mehrere Läufe dürfen eine Kandidaten-Kategorie zur Ursache erheben. Einzelereignisse bleiben als Beobachtung markiert.

## Mindestfelder des Rekorders

Lauf-ID, Welle, Set, Aufgabe, Modell, CLI, Harness-Version, Zeit, Kosten/Quota falls messbar, Ergebnis, Kandidaten, Belege, Gegenbelege und Status. Die Datenerhebung darf keine Ursachen raten und keine Bauentscheidung automatisch auslösen.

Im Schema (`FINDING_REQUIRED_FIELDS`, `FINDING_OPTIONAL_FIELDS`) ist „Ergebnis“ in `beobachtung` und `wirkung` zerlegt; ein eigenes Feld `ergebnis` gibt es nicht.
