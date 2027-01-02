# ADR E1 — Sperren oder Zusammenführen: Zusammenführen

**Status:** Accepted (2026-10-19)
**Quelle:** Hans Z1
**Löst ab:** `BAUPLAN_SYS-ZIELBILD-01.md:58` „offen"

## Kontext

Die Weiche „Sperren oder Zusammenführen" war offen. Gemessen ist die Sperre teuer ohne belegten Nutzen: ≈ 20 Abweisungen/Woche, 13 an einer Akte; Konflikte (5/14 Tage) passierten trotz Sperre. Ein Nutzen der Sperre ist damit nicht belegt.

## Entscheidung

Die Weiche „Sperren oder Zusammenführen" = **Zusammenführen**. Zusammengeführt wird auf GitHub main (E2); eine Sperre gibt es nur in benannten Ausnahmen — **Sperre nur in benannten Ausnahmen, Liste leer**.

## Konsequenzen

- Positiv: kein Anmelde- und Sperr-Tor vor dem Bauen; Konflikte löst die Sitzung beim Landen, danach laufen die Tests erneut.
- Negativ: parallele Arbeit an derselben Zeile fällt erst beim Zusammenführen auf, nicht vorher; die Sitzung trägt Rebase und Konfliktlösung.
- Offen: Es ist keine Ausnahme benannt. Taucht eine auf, muss sie benannt werden, sonst gilt sie nicht.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:102` (Messbefund), `:128` (Entscheid-Tabelle), `:141-151` (Ablauf schlank), `:155` (Wechselwirkungen im Wegwerf-Ordner); `BAUPLAN_SYS-ZIELBILD-01.md:58`.
