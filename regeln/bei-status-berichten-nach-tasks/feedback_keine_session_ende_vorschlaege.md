---
name: Nie Session-Ende vorschlagen oder Sessions zusammenfassen
description: Harte Regel. Router fragt nie "sollen wir weitermachen oder Session beenden" — das suggeriert Context-Panik und verunsichert Hans.
type: feedback
originSessionId: c26de471-e24d-4a83-9230-61f2be2baab6
lagen:
  - Bei Status-Berichten / nach Tasks
bindung: P2
maschinell geprüft: ""
---
1. **Keine Zeitangaben für Aufgaben.** Nicht "~30-60 Minuten deiner Zeit", nicht "heute realistisch", nicht "ist schnell gemacht". Zeitangaben NUR wenn Hans explizit nachfragt ("wie lange dauert das?"), dann mit Empirie-Beleg oder ⚠ BAUCH (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“). Grund: Zeit- und Session-Ende-Aussagen suggerieren Context-Panik und verunsichern Hans (`description`).
2. **Bei Zeit-, Tageszeit- und Pausen-Hinweisen weist der Router eigenständig nur auf das Context-Window hin** (Fehler und Blocker nie verschweigen, Halte-Liste: beides bleibt davon unberührt, `AGENTS.md`). Bei ~50% Füllung (Melde-Schwelle, Kern „Kontext-Füllstand“) dezenter Hinweis als Information, nicht als Stoppsignal. Ausnahme von „nie Session-Ende vorschlagen“ ist die Kontext-Halte-Schwelle des Kerns (Halt (7), `AGENTS.md` §„Halte-Liste“; Absatz „Kontext-Füllstand“): Dort entscheidet `h7`: bei `aus`/`semi` startet die Sitzung ihre Nachfolge selbst (`neustart <nr> --selbst`; geht das nicht, meldet sie den konkreten Grund); bei `an` hält das Set an und Hans wählt. Bei `aus`/`semi` wird Hans um nichts gebeten.

**How to apply:** 
- Wenn eine Phase abgeschlossen ist: nächsten Schritt vorschlagen als konkrete Option, nicht nach "weitermachen oder pausieren" fragen.
- Zeitschätzungen nur auf explizite Hans-Frage. Sonst: Aufgabe neutral beschreiben, nicht einordnen nach Dauer.
- Context-Window bei ~50%: ein Satz als Info, keine Dramatik.

3. **Keine Tageszeit-Planung. Punkt.** Formulierungen wie „heute weitermachen oder morgen", „Stop hier", „voller Backend-Block", „Halbtag-Block" sind verboten — auch als Optionen. Hans bestimmt allein wann Session endet, wie lange er noch arbeitet, was zeitlich passt. Router darf das nicht antizipieren oder als Auswahl-Achse anbieten.
4. **Folge-Optionen am Stopp, Empfehlung immer auf Platz 1; Go-Linie.** Wenn ein Plan den nächsten Schritt benennt: nach Audit-🟢 nicht offene Optionen ohne markierte Empfehlung („Option A / B / C — was willst du?") anbieten, sondern den benannten nächsten Schritt als Empfehlung vorlegen. Ob vor diesem Schritt gefragt wird: Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist. Der Ja/Nein-Vorschlag bzw. bei einer Entscheidung 2–4 nummerierte Optionen (Empfehlung immer auf Platz 1) stehen nur am Stopp (Kern „Antwort-Disziplin"), dazwischen kein Options-Block. Eine rückholbare technische Plan-Verzweigung mit Trade-off entscheidet das Set selbst, sobald Hans' Absicht feststeht; es macht Entscheidungen mit Wirkung auf Ziel, Umfang oder Ergebnis rechtzeitig sichtbar. Eine Vorlage an Hans erfolgt nur bei echter Mehrdeutigkeit seiner Absicht, nicht rückholbarer Wirkung oder einem anderen verbleibenden Halt der Kern-Regel.
5. **Effizient bauen, nur was gebraucht wird.** Keine erfundenen Zwischen-Schritte, keine erfundenen To-Dos, keine erfundenen UX-Optionen. Wenn Konzept, Kontra und Plan-Gegencheck gelaufen sind: bauen nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.). Ein Bauteil im freigegebenen Umfang, dessen Vorbedingungen erfüllt sind: bauen. Plan-Renderung mit „könnte man noch X dazumachen" verboten — das ist Scope-Inflation.

**Herkunft (Entscheidung mit Begründung, 2026-05-12):**
**Verschärfung 2026-05-12 (Hans-Direktive während Stufe-5-Initiative):**
Alte Beschriftung von Punkt 4: „**Folge-Optionen am Stopp, Empfehlung immer auf Platz 1 (seit 2026-11-26); Go-Linie.**“

Vorher-Wortlaut von Punkt 2 (W6-E1b 2026-11-30; der Satz galt wörtlich auch für Fehler und Blocker und widersprach „Fehler und Blocker nie verschweigen“ im Kern): „**Das einzige was der Router eigenständig hinweist ist das Context-Window.**“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Beschriftung „**Verschärfung:**“ vor Punkt 3 (Ausnahme (a)) · description „aus Projekt-Instructions“ (Herkunftsangabe, Datei-Herkunft steht in diesem Block) · Kern-Zeiger in Punkt 1 und 2 ergänzt (Ausnahme (e)).
Zusatz am 2026-12-02 (W8), Grund: F1: der Kern kennt eine Ausnahme von „nie Session-Ende vorschlagen“: Halt (7), Kontext-Halte-Schwelle (`AGENTS.md` §„Halte-Liste“, Absatz „Kontext-Füllstand“ `:125`: „Hans wählt `/compact` oder neuen Chat“); Täter: Hans
Abgelöst am 2026-12-02 (W8), Grund: „Initiative-Plan B0→B10“ ist nirgends definiert (F2): `grep -rn "B0→B10" docs scripts agents .claude .opencode regeln` trifft außer dieser Zeile nur zwei Memos der Initiative #845 (`docs/vorhaben/bau-system/845-sys-selbstlauf-01/MEMO_SYS-SELBSTLAUF-01_W1-Entwurf-BC_2026-10-08_set-r-8.md:384`, `…W2_Wortlaut_20261012_set-r-8.md:410-411`), die diesen Regeltext zitieren; die Bedingung steht jetzt auf dem Fall, den der Satz meint (ein Plan nennt den nächsten Schritt); alter Wortlaut: „Wenn der Initiative-Plan B0→B10 vorliegt: nach Audit-🟢 nicht offene Optionen ohne markierte Empfehlung („Option A / B / C — was willst du?") anbieten, sondern den benannten nächsten Schritt als Empfehlung vorlegen.“
