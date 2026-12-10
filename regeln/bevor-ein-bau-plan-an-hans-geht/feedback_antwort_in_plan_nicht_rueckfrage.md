---
name: Wenn ich die Antwort weiß, in den Plan schreiben — nicht als Rückfrage
description: Hans will keine unnötigen Rückfragen am Planende zu Dingen die ich selbst entscheiden könnte. Wenn ich eine Empfehlung habe, gehört sie in den Bauplan. Hans korrigiert wenn nötig.
type: feedback
originSessionId: 4a153f72-a063-45b1-84a8-b47436c63328
lagen:
  - Bevor ein Bau-Plan an Hans geht
bindung: P2
maschinell geprüft: ""
---
Wenn ich bei Plan-Vorstellung eine klare Empfehlung zu einer Detail-Frage habe (z.B. der Name eines Modus), gehört die **in den Plan**, nicht als "Sind A und B okay?"-Rückfrage am Ende.

**Why:** Hans will keine unnötigen Fragen, wenn die Antwort schon bekannt ist; sieht er es anders, sagt er es. Passt zur bereits dokumentierten Autonomie-Level-Regel (Mikro-Entscheidungen selbst treffen). Gilt auch für Naming-Konventionen, Backward-Compat-Fragen, Detail-Parameter.

**How to apply:**
- Pläne enden mit der Start-Meldung (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.) — oder mit "Knoten X noch offen?"; nicht mit drei Mini-Fragen zu Naming-Details
- Wenn ich bei einem Detail eine klare Tendenz habe, schreibe ich: "Ich baue es als X, es sei denn du widersprichst." statt "Soll ich X oder Y?"
- Bei Architektur-Knoten weiterhin fragen, wenn die Wirkung nicht rückholbar ist oder Hans' Absicht echt mehrdeutig ist; eine rückholbare technische Architektur-Wahl entscheidet das Set sichtbar (Kern „Bei Mehrdeutigkeit fragen")
- Strukturell auseinander halten: Architektur-Entscheidungen mit nicht rückholbarer Wirkung oder echter Absichts-Mehrdeutigkeit (fragen) vs. rückholbare technische Wahlen, Naming/Default-Werte/Formatierung (selbst entscheiden + im Plan ausweisen)

**Herkunft (ungeprüfte Praxis, 2026-04-26):** (Datum: frühester Git-Beleg `006363a521` des Hans-Wortlauts, zugleich erste Aufnahme der Datei.) Umbau 2026-11-30: Hans-Wortlaut zum Why-Satz (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): Hans hat explizit gesagt: "wenn du die Antwort schon weißt, warum dann die Frage? keine unnötigen Fragen. Das ist eigentlich eine Regel. Du stellst mir den Plan ja eh vor und wenn ich es anders sehe, sage ich es." Redaktionsfehler in der Zeile „Pläne enden mit der Start-Meldung“ behoben: „(Go-Linie: Go-Linie: maßgeblich …“ stand doppelt.
W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Ausnahme (c), Produkt-Beispiel ohne Treffer im Repo, `grep -rIl "twostep_pilot" scripts tests docs`): „(z.B. Mode-Name `twostep_pilot` → `twostep_dna`)“.
