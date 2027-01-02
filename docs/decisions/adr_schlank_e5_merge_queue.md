# ADR E5 — Merge Queue ist nicht mehr verworfen

**Status:** Accepted (2026-10-19)
**Quelle:** Hans-Entscheid 7
**Löst ab:** beide Verwerfungen (`KONZEPT_SYS-PUBLISHLOCK-01_W3_Merge-Queue.md:97-110`, `KONZEPT_SYS-TESTGATE-01_T6_testlast-und-ablauf.md:260`, `:393`)

## Kontext

Die Merge Queue war zweimal verworfen: „ohne PR/CI funktionslos" und „für ein Benutzerkonto nicht verfügbar … darf nicht als Weg zurückkommen". Beide Gründe hängen an fehlendem PR-Weg und fehlendem Bezahlplan.

## Entscheidung

Die Merge Queue ist **nicht mehr verworfen**; die beiden früheren Begründungen (`KONZEPT_SYS-PUBLISHLOCK-01_W3_Merge-Queue.md:97-110`, `KONZEPT_SYS-TESTGATE-01_T6_testlast-und-ablauf.md:260`, `:393`) sind überholt, weil E2 PR und CI einführt und Hans eine Organisation mit Bezahlplan bereitstellt.

## Konsequenzen

- Positiv: der Queue-Weg ist wieder prüfbar; als erste Probe ist c' (Mergify Free) vor jedem Kauf vorgesehen.
- Negativ: im Plan Team ist keine native Merge Queue enthalten.
- Offen: durch E7 schrumpft der Rebase-Wettlauf, die Queue ist damit voraussichtlich unnötig; Enterprise/Mergify erst nach Messung in W4. *(Stand 2026-10-28: überholt, siehe „Nachtrag 2026-10-28“ unten; Text bewusst nicht gelöscht.)*

## Belege

`KONZEPT_SYS-SCHLANK-01.md:133` (Entscheid), `:203-216` (GitHub-Stufen, Empfehlung), `:205` (Plan Team ohne Merge Queue), `:212-214` (c/c' und Quellen).

## Nachtrag 2026-10-28 (W-SCHLANK-W6-PAPIER-2)

Die Aussage „Queue voraussichtlich unnötig“ (Konsequenzen, Zeile „Offen“) ist überholt:

- **Queue gewollt:** Hans 2026-10-22 („Ich will eine Warteschlange bei Github haben …“, `docs/vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01.md:380`).
- **Zwei Zwecke:** (1) Prüfung am kombinierten Stand (der PR wird auf frischem `main` geprüft), (2) Reihenfolge ohne Wettlauf um `main` (Landungen stehen in einer Schlange).
- **Praxistest 2026-10-25** im Probe-Repo `Hans-Henschel/ks-mergify-probe` (E0, W-SCHLANK-W6-E3-1): Mergify landete zwei saubere PRs nacheinander und schickte den Konflikt-PR zurück; Mergify gewählt (Hans 2026-10-25).
- **Seit 2026-10-28 landet das Landewerkzeug über Mergify** (W-SCHLANK-W6-E5-2, PR #419): Einreihen per `@mergifyio queue`.
- **Strikte Schlange geplant:** am PR läuft keine Prüfung, jede Prüfung einmal im Prüfzweig, bei Bedarf gebündelt; Plan und Stand im Wellen-Bauplan `docs/vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01_W6-Warteschlange.md`.
