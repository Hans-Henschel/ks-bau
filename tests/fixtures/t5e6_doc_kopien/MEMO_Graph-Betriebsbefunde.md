# MEMO — Graph-Betriebsbefunde (gekürzte Form-Vorlage)

## Wie eintragen

Bestandsgrenze: 47. Diese Vorlage enthält drei nummerierte Bestandsbefunde.

<!-- befunde:graph -->

*Erzeugt von `scripts/befunde.py sync` — nicht von Hand aendern. Gezaehlt, nicht fortgeschrieben.*

**Befunde gesamt:** 3

Gelöst: 0 · ohne Typ: 1

| Typ | Befunde |
|---|---|
| A | 1 |
| D | 1 |

<!-- /befunde:graph -->

## Die Betriebs-Befund-Typen

**A · Prüf-Phase reißt den ganzen Lauf.**
**B · Sperr-Tafel falsch befragt.**
**C · Anspruch bleibt stehen.**
**D · Test-Phase reißt an bau-fremdem Rot.**
**E · Abschluss blockiert sauberen Bau.**
**F · Nebenläufigkeit.**
**G · Leerer Kandidat.**
**H · Stilles Warten.**
**I · Widersprüchliche Vorschau.**
**J · Kommando-Argument überschreibt.**
**K · Gate an zwei Stationen.**
**L · Sicherheitsereignis nicht terminal.**
**M · Teil-Zustand bleibt stehen.**
**N · Vor-Bau-Gate widerspricht Ablauf.**
**O · Regel-Kopplung fehlt.**
**P · Konsolenfenster.**
**Q · Begleit-Dienst fehlt.**
**R · Reibung / Vereinfachung.**

---

## 1 · Prüf-Phase bricht ab

**Datum 2026-08-20 · Set set-r-4 · Welle W-TEST-1**

**Typ:** A

**Befund (Technik):** pruefen_node bricht ab; Beleg `zustand.json`.

**Befund (Laie):** Das Fließband hält trotz fertigem Bau.

## 4 · Typ in der Datumszeile

**Datum:** 2026-09-03 · **Set:** set-r-4 · **Welle:** W-TEST-4 · **Typ:** D

**Technisch:** test_node meldet fremdes Rot; Beleg `test.log`.

**Laien:** Fremde Fehler verhindern den Abschluss.

## Betriebsbefund Claim-/Transport-Mechanik (2026-09-17, set-r-9) — Befund, kein Bau-Go, an set-r

**Anlass:** Bestandsabschnitt ohne Nummer, gekürzt auf die Form.

**Drei Befunde an der Wurzel:**
1. Argument falsch gelesen.
2. Zweig falsch geprüft.
3. Transport blockiert.

## 15 · Noch nicht eingeordneter Befund

**Datum 2026-10-07 bis 2026-10-08 · Set set-r-8 · Wellen:** W-TEST-15.

**Einordnung:** *(noch nicht eingeordnet — kein Typ erfunden.)*

**Befund (Technik):** Adapter meldet Fehler trotz Dateien; Beleg `lauf.log`.

**Befund (Laie):** Die Arbeit liegt da, aber der Lauf meldet keinen Erfolg.
