Closes #

## Was und warum
<!-- Was ändert sich, in Laien-Sprache, und warum. -->

## Abweichungen vom Plan
<!-- Was wurde anders gebaut als geplant, und warum? "keine" ist eine gültige Antwort. -->

## Werkzeug-Funde
<!-- Fehler, Ausfälle, Überraschungen bei Skripten, Hooks, Prüfern. "keine" ist gültig. -->

## Dauerwissen
<!-- Nur Pflicht, wenn eigene Papiere umziehen: Pfad eines vorhandenen REFERENZ_*.md oder keins.
     Was Dauerwissen ist und herausgelöst werden muss, bleibt Urteil der Sitzung. -->

## Offen bei Hans + nächste Schritte
<!-- Fragen im Wortlaut mit Empfehlung; was als Nächstes folgt. -->

- [ ] Konfliktlösung (falls es einen Rebase-Konflikt gab) ändert **nicht** Ziel oder Umfang einer fremden Arbeit. Andernfalls: Label `wartet-auf-hans` + `grund:konflikt` und hier erklären.

## ⚠ SCOPE-ÄNDERUNG
<!-- Pflicht, nie weglassen. Genau drei Werte (regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md §2), je Punkt eine Zeile:
     `rein` · `verworfen` · `geparkt` (bei geparkt: wer · Auslöser · Ticket mit Marke `geparkt`; ohne Ticket kein `geparkt`).
     Keine Scope-Änderung: "keine". Nie ein pauschales "raus". -->
- rein:
- verworfen:
- geparkt:

## Modelle je Rolle
<!-- Pflicht. Je Rolle das Urteil aus der Tor-Ausgabe: GO · NO-GO · Ausfall (Treue: "geprüft von N von 2").
     Nicht gelaufene Rolle: "nicht gelaufen" mit Grund. -->
- Bau:
- Kontra:
- Treue:
- Plan-Gegencheck:
- Audit:

## NO-GO-Vermerke
<!-- Pflicht. Je NO-GO-Prüferlauf dieses Tickets eine Zeile:
     `<pruefung_id> <platz> stimmte|stimmte-nicht|beobachtung [Grund]`
     (platz = Prüfplatz 0 oder 1, Merkmal `pruef_platz`). Gab es kein NO-GO: "keine NO-GO".
     Beispiel (Form, nicht abschreiben): `<pruefung_id> 1 stimmte-nicht Befund war schon im Test abgedeckt` -->

## Prüf-Funde
<!-- Pflicht (#3236). Vor dem Landen jeden Fund aller Audit-Läufe genau einmal:
     `<quelle> · <fund-id> · <einordnung A|B|C|D|G> · <beleg>`
     Quellen: code-review oder cli/modell; die IDs stammen aus den Audit-Inventaren am Ticket.
     A: behoben mit Commit/Prüfbeleg. B: Park-Artefakt, Grund, Nutzen, Risiko, Trigger, Review.
     C: Messlage/Wirkweg. D: begründet verworfen, auch "behoben in <commit>" für frühere Funde.
     G: Gegenposition zu einem gebundenen Einwand, mit Fundstelle.
     Kein Fund: "keine Funde" nur bei entsprechendem Inventar.
     Auditfreier Stand-Nachzug: "entfällt, weil <belegter Grund>".
     Ein neuer leerer oder ausgefallener Review schließt frühere Funde nicht. -->

## Folge von
<!-- Pflicht. Räumt dieses Ticket einen früheren Fehler auf: eine Zeile je Quelle,
     `PR #N uebersehen|umfeld` oder `Ticket #N uebersehen|umfeld`. Sonst: "keins".
     uebersehen = der Fehler stand schon im geprüften Stand und war dort sichtbar.
     umfeld = später entstanden, z. B. Dienstwechsel, Fremddienst, neue Anforderung.
     Beispiel (Form, nicht abschreiben): `PR #<N> uebersehen` -->

## Kontext-Füllstand
<!-- Pflicht. Wert + Quelle, z. B. Ausgabe von `python scripts/kontext_fuellstand.py`
     (oder `get_usage` bzw. Plugin-Zeile). Nicht bestimmbar: "nicht messbar" + Ursache, nie schätzen. -->
- Wert:
- Quelle:

<!--
Labels: weg:schlank / weg:alt (setzt `landen`), rebase:<n> (Rebase-Wiederholungen),
wartet-auf-hans + grund:<sperre|konflikt|landung|ziel|aktivierung> bei Halt.
-->
