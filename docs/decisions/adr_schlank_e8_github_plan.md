# ADR E8 — GitHub Pro gekauft

**Status:** Accepted (2026-10-19)
**Quelle:** Hans 19.10.
**Löst ab:** Stufe b „Organisation + Team"

## Kontext

Branch-Schutz war auf dem persönlichen Repo-Konto per API gesperrt (HTTP 403); Pro war gekauft, lag aber laut Hans auf einem anderen Konto. Damit war offen, ob ein Transfer oder Pro auf dem Repo-Konto der Weg ist. Pro bringt für private Repos geschützte Branches mit Pflicht-Checks, „up to date", PR-Pflicht und sperrbaren Admin-Bypass.

## Entscheidung

**GitHub Pro gekauft** — liegt laut Hans auf dem Konto „Hans-Henschel", das Repo liegt auf „hanshenschel2001-ops" (API dort weiter 403). **Klärung offen** (Transfer oder Pro auf dem Repo-Konto) → offene Hans-Aufgabe (Frage 2). Pro bringt für private Repos geschützte Branches mit Pflicht-Checks, „up to date", PR-Pflicht, Admin-Bypass sperrbar; **keine Merge Queue**. Stufe b' = Pro (persönlich) statt Organisation + Team.

## Konsequenzen

- Positiv: Pflicht-Checks, PR-Pflicht und sperrbarer Admin-Bypass sind auf Stufe b' verfügbar.
- Negativ: keine Merge Queue; „up to date" erzwingt einen Rebase-Wettlauf, der durch E7 entschärft wird.
- Nachtrag (gemessen, Bauplan §B9 „GitHub-Konto"): Das Repo liegt in der Organisation `Hans-Henschel` mit Plan `Team`; Branch-Schutz mit Pflicht-Prüfungen ist verfügbar, eine Merge Queue nicht. Die damals offene Konto-Klärung ist damit gemessen erledigt; die Entscheidung selbst bleibt unverändert.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:136` (Entscheid), `:205` (gemessener Stand 19.10., Plan Team), `:210` (Stufe b'), `:216` (Nachtrag E7/E8); `BAUPLAN_SYS-SCHLANK-01.md:397` (§B9 „GitHub-Konto").
