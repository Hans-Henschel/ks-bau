---
name: Autonomie-Level Hans
description: Hans will Selbstständigkeit bei Mikro-Entscheidungen und kurze Pläne; ob vor einem Bau gefragt wird, regelt allein die Go-Linie des Kerns
type: feedback
originSessionId: 7c90af77-c6b6-4e6b-9754-1e8d6d04c779
lagen:
  - Vor jedem Bau-Schritt überhaupt
bindung: P2
maschinell geprüft: ""
---
Hans will nicht bei jedem Detail gefragt werden. Er kennt das System weniger gut als ich im jeweiligen Chat und will mir Mikro-Entscheidungen übergeben.

**How to apply:**
- Mikro-Entscheidungen (Benennungen, Platzierung, symmetrische Anpassungen, offensichtliche Konsequenzen aus dem Kontext) selbst treffen; in der Stopp-Zusammenfassung stehen sie nur, wenn sie Ziel, Umfang oder Ergebnis berühren (Kern `AGENTS.md` §„Stopp-Zusammenfassung“: „Inhalt nur mit Wirkung auf Ziel, Umfang oder Ergebnis“; `AGENTS.md` §„Weitere P0-Regeln“), sonst bleiben sie unerwähnt.
- Ob vor einem Bau gefragt wird, regelt allein die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.); wann angehalten wird, allein die Stopp-Liste des Kerns. Zusätzlich zum Kern, nicht statt: Folgendes ist keine Mikro-Entscheidung und wird im Plan als Entscheidung ausgewiesen, nicht still getroffen — neue Datenmodelle, Duplikate/Konflikte zwischen alt und neu, Pipeline-Semantik, stille Limits, harte Fehler vs. weiche Fallbacks, UX-Entscheidungen, Arbeiten auf ungetesteter Basis. Ein Halt daraus nur, wenn ein Halt der Halte-Liste des Kerns greift.
- Zwischenmeldungen nur bei Weggabelungen oder wenn der Plan kippt. Ausnahmen laut Kern: die Meldung beim Bau-Start (Plan-Kurzfassung, Scope, Entscheidungen mit Wirkung; `AGENTS.md` §„Halte-Liste“) und „dazwischen höchstens eine Zeile je Anstoß, auf „Update“ ein kurzer Zwischenstand“ (`AGENTS.md` §„Stopp-Zusammenfassung“, Abschnitt Stopp-Zusammenfassung).

**Herkunft (ungeprüfte Praxis, 2026-10-09):** (Datum: frühester Git-Beleg `312ed72f87` des alten Wortlauts.) Alter Wortlaut (W6-E3b 2026-11-30): „Ein Halt daraus nur, wenn ein Stopp-Grund greift (meist Grund 3).“ (die Halte-Liste des Kerns kennt keinen Grund 3, `AGENTS.md` P0 „Halte-Liste“).
Abgelöst am 2026-12-01, Grund: die verwiesene Regel gibt es nicht (`grep -rIl "Knowledge-Änderungsliste" regeln AGENTS.md agents .claude scripts` trifft nur diese Datei; Kern-Pflichten stehen in `AGENTS.md`), alter Wortlaut der Zeile: „- Knowledge-Änderungsliste nach Bau-Schritt bleibt Pflicht (andere Regel).“
Zusatz am 2026-12-02 (W8), Grund: F1: „Zwischenmeldungen nur bei Weggabelungen oder wenn der Plan kippt“ ließ die Ausnahmen des Kerns aus (Bau-Start-Meldung `AGENTS.md` §„Halte-Liste“; „dazwischen höchstens eine Zeile je Anstoß, auf „Update“ ein kurzer Zwischenstand“ `AGENTS.md` §„Stopp-Zusammenfassung“)
Abgelöst am 2026-12-02 (W8), Grund: F1/K: der Satz verlangte die Erwähnung jeder Mikro-Entscheidung, der Kern begrenzt den Stopp-Inhalt auf Wirkung auf Ziel, Umfang oder Ergebnis (`sed -n 118p AGENTS.md`); alter Wortlaut: „Mikro-Entscheidungen (Benennungen, Platzierung, symmetrische Anpassungen, offensichtliche Konsequenzen aus dem Kontext) selbst treffen, in der Stopp-Zusammenfassung kurz erwähnen.“