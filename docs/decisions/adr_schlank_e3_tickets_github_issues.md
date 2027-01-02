# ADR E3 — Tickets sind GitHub Issues

**Status:** Accepted (2026-10-19)
**Quelle:** Hans-Entscheid 6
**Löst ab:** Zielbild-Entscheid 1 „kein Träger gewählt" (`KONZEPT_SYS-ZIELBILD-01_Arbeit-am-Ticket.md:440`) — **revidiert**

**Nachtrag (W-ABBAU-7, #817):** Abgelöst durch #817: Die Ticket-Sitzung ist der einzige Weg, Protokoll-Dateien je Tag oder Set gibt es nicht mehr; der Stand steht nur am Issue.

## Kontext

Der Stand eines Vorhabens stand damals in täglichen Protokollen und in Stand-Köpfen; vom 1.10. bis zu dieser Entscheidung waren 1 716 Commits auf `plan/protokolle` gelaufen, gegen 247 auf `scripts`. „Bürokratie neu" setzte den Ticket-Ort auf das GitHub Issue und ersetzte damit die täglichen Protokolle, die Stand-Köpfe und die Zeilen im `RENOVATION_PLAN`.

## Entscheidung

**Tickets = GitHub Issues.**

## Konsequenzen

- Positiv: Ziel, Stand und „wartet auf Hans" stehen an einem Ort (Label, Kommentar); die Stand-Notiz wird ein Issue-Kommentar statt eines PROT.
- Positiv: der PR verknüpft das Issue („Closes #n"); Beschreibung und Kommentar tragen die Übergabe.
- Negativ: der frühere Zielbild-Entscheid 1 („kein Träger gewählt") gilt nicht mehr; er ist durch diesen Eintrag revidiert.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:105` (Papier-Messung), `:116` (Issue-Rolle im Modell), `:118` (PR verknüpft Issue), `:131` (Entscheid), `:147` (Stand-Notiz als Issue-Kommentar), `:255` (Bürokratie neu).
