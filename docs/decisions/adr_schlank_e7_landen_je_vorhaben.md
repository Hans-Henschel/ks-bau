# ADR E7 — Landen je Ticket oder Initiative, nicht je Welle

**Status:** Accepted (2026-10-19)
**Quelle:** Hans 19.10.
**Löst ab:** Landung je Welle

## Kontext

Auf main liegen 426 Landungen in 14 Tagen (05.–19.10., ~30/Tag), davon 339 = 80 % reines Papier (`plan/` oder `docs/`); größte Einzelquelle ist W-PROT mit 58. Hans: „Was auch noch relevant ist, dass durch die ‚Wellen' eigentlich zu oft gemerged wird."

## Entscheidung

**Landen je Ticket/Initiative als EIN PR statt je Welle.** Mehrere Arbeitsrunden bleiben auf dem Zweig, nur das abnahmefähige Ergebnis geht nach main; Papier fährt im PR mit. Belegzahlen: Messwert 05.–19.10. 426 Landungen (~30/Tag), 339 = 80 % reines Papier (`plan/`/`docs/`), größte Einzelquelle W-PROT mit 58.

## Konsequenzen

- Positiv: der Rebase-Wettlauf schrumpft; eine reine Papier-Änderung landet im selben PR wie die Arbeit.
- Negativ: main bekommt das Ergebnis später als bei Landung je Welle; der Zweig trägt länger mehrere Arbeitsrunden.
- Offen: die Merge Queue ist damit voraussichtlich unnötig; Enterprise/Mergify erst nach Messung (W4); W6 bleibt bedingt.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:107` (Messwert), `:118` (ein PR je Ticket/Initiative), `:135` (Entscheid samt Hans-Zitat), `:153` (Landen je Ticket, Papier im PR); `BAUPLAN_SYS-SCHLANK-01.md:148-149` (W2-Ziel und Vorher/Nachher).
