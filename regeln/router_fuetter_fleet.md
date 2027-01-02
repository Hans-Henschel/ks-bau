---
name: Router-Fütter-Fleet
description: Kanonisches Regelwerk der Späher-Rollen (SYS-RECON-01) mit Rollen-Menü; Payload-Vertrag und Verbots-Liste stehen im Späher-Teil.
art: regelwerk
maschinell geprüft: ""
---
# Router-Fütter-Fleet — kanonisches Regelwerk (SYS-RECON-01)

> Dies ist das **kanonische** Regelwerk der Router-Fütter-Fleet. Es lebt bei den Regeln, nicht in Skill-Prosa. Alle anderen Dokumente (Skill-Reminder, AGENTS.md-Pointer) **verweisen hierher**; die 8 Agent-Definitionen verweisen auf den Späher-Teil [`router_fuetter_fleet_spaeher.md`](router_fuetter_fleet_spaeher.md). Rollen-Menü wird NUR hier definiert, Payload-Vertrag und Verbots-Liste NUR im Späher-Teil.
>
> **Herkunft:** [`KLAERUNGSBLATT_v1_SYS-RECON-01.md`](../_archive/plan/temp_reports/panel/KLAERUNGSBLATT_v1_SYS-RECON-01.md) *(temp — Ur-Direktive)* · **Bauplan-Karte:** [`SYS-RECON-01_router-fuetter-fleet_bauplan.md`](../_archive/vorhaben/SYS-RECON-01_router-fuetter-fleet_bauplan.md)
>
> **Agents:** `ks-recon-kartograph` · `-existenz` · `-schema` · `-abhaengigkeit` · `-direktiven` · `-api` · `-historie` · `-empirie` (read-only, **lese-gerichtete** Tool-Allowlist — Späher-Teil §4.7).

## 1. Zweck (in einfach)

Der Router betritt oft ein Gebiet und kennt nicht, was schon existiert — dann baut er auf Falschannahmen (Leit-Beleg: er wusste nicht, dass Video-Slots längst im System sind). Deshalb schickt er **vor** dem Planen/Bauen mehrere **gezielte Nur-Lese-Späher** los, die Code + KS durchkämmen und ihm **belegtes Wissen** zurückgeben: „das gibt's schon, hier: `datei:zeile`" oder „⚠ Achtung, deine gängige Annahme ist falsch". Ein Späher = **eine** Rolle (kein überladener Generalist). Sie schreiben **nichts** in die Repo — sie geben nur ein Destillat in den Router-Turn.

**Warum das wirkt:** Nicht die Zahl der Späher stoppt Halluzination, sondern **wie** sie zurückmelden (Späher-Teil §3). (Subs = ~30 % des Token-Volumens über 49 gemessene Wellen; Messung im Bau-Plan der Initiative, Stand 2026-07, seither nicht neu gemessen). *Lieber mehr gezielte Subs als ein halluzinierender Router, der 5× nachfragt.*

## 2. Das 8-Rollen-Menü (situativ gefeuert)

Der Router feuert je Situation die **passende Teilmenge** parallel — **nicht** immer alle 8. Ein Späher pro Rolle.

| Agent | Frage | Auslöser | Besonderheit |
|---|---|---|---|
| `ks-recon-kartograph` | Welche Pipelines/Fähigkeiten gibt es hier **überhaupt**? | Neue Domäne betreten | Live-erprobt (52-Pipeline-Landkarte) |
| `ks-recon-existenz` | Gibt's **diese** Fähigkeit/diesen Slot schon? | Feature-Bau-Start | Live-erprobt (Voice/Video-Slot-Halbwahrheit) |
| `ks-recon-schema` | Echte Feld-/Endpoint-/*aktive*-Persona-Namen? | vor Bezeichner-Griff | ohne persistiertes Artefakt |
| `ks-recon-abhaengigkeit` | Wer ruft's, was bricht? | vor Touch | greppt Aufrufer und Bruch-Kandidaten |
| `ks-recon-direktiven` | Was ist wörtlich entschieden, welche P0 gilt? | Scope-Entscheid | KS-Memory/Plan |
| `ks-recon-api` | Was sagt die Provider-Doku **live** (nicht nur lokal)? | Provider berühren | **dreischichtig** (s.u.) |
| `ks-recon-historie` | Schon versucht/verworfen — warum? | Wieder-Aufgriff | greppt Git-Historie (KS-Eigenbau) |
| `ks-recon-empirie` | Zahl frisch? Test grün? Pins synchron? | vor Zahl/Persona-Bau | KS-Eigenbau (kein Metrik-Scraper) |

**`ks-recon-api` arbeitet dreischichtig** (Hans-Beobachtung: nur-lokal ist zu wenig, Provider-Docs ändern sich ständig): (a) lokaler Doku-Stand als Basis · (b) **Live-Doku** des Providers ziehen · (c) **Diff + Frische-Flag** — „lokal sagt X, live sagt Y [Stand DATUM] → lokal veraltet".

## 3. Der Payload-Vertrag

Der Payload-Vertrag steht im Späher-Teil [`router_fuetter_fleet_spaeher.md`](router_fuetter_fleet_spaeher.md), Abschnitt „3. Der Payload-Vertrag“.

## 4. Verbots-Liste

Die Verbots-Liste steht im Späher-Teil [`router_fuetter_fleet_spaeher.md`](router_fuetter_fleet_spaeher.md), Abschnitt „4. Verbots-Liste“.

## 5. Wann der Router feuert (Auslöser — Prinzip; Verankerung in W-REC-3)

Kein Zwang, situative Router-Entscheidung — aber die Erinnerung hängt **phasen-gerecht** dort, wo die Erdung am meisten zählt:

- **Planungsphase (Haupt)** — beim Anfangen eines Konzepts/Bauplans: Kartograph · Existenz · Direktiven · API-live. Hier baut der Router sein Weltbild; hier bricht Halluzination am teuersten.
- **Vor Bau-Sub-Dispatch (schlanker Rückfall)** — letzter Namens-/Existenz-Check (Schema · Existenz-Rest), bevor Geld in den Bau-Sub fließt.
- **Vor Touch (schmal)** — nur der Abhängigkeits-Scout (wer ruft's, was bricht).

Die konkrete Verankerung (AGENTS.md-Pointer Haupt, `AGENTS.md` §„IST-Grounding vor Plan/Bau/Scope (`SYS-RECON-01`)“ · `ks-brief-build` Rückfall, `.claude/skills/ks-brief-build/SKILL.md:11`; der Skill `ks-plan-start` existiert nicht mehr, archiviert unter `_archive/vorhaben/ARCHIV_ks-plan-start_SKILL.md`) ist mit W-REC-3 gebaut (erledigt 2026-07-04, Beleg: `_archive/vorhaben/SYS-RECON-01_router-fuetter-fleet_bauplan.md` Zeilen 5 und 81); nötige Übernahme entscheidet das Set und macht sie sichtbar; Übergaben an ein anderes Ticket laufen als Kommentar am Ziel-Ticket, Zustellung durch den Herzschlag (Kern, `AGENTS.md` §„Weitere P0-Regeln“) — Verlauf der Verankerung: Bauplan-Karte W-REC-3.

## 6. Herkunft der Schnitte (Prior-Art, gestohlen — kein Paket übernommen)

- **Fresh-Isolation** (ECC `council`) — nur Frage+Rolle, kein Transcript → Anti-Anchoring.
- **Self-Contained-Payload** (ECC `blueprint`) — das Destillat IST die Nachricht → löst Drift strukturell.
- **Evidence-Labels + Frische** (ECC `research-ops`/`deep-research`) — Fakt vs. Vermutung auf einen Blick.
- **Zwei ECC-Lücken = KS-Eigenbau:** Historie-Scout (ECC greppt bewusst nie Git-Historie) + Empirie-Messer (kein Metrik-Scraper).

**Herkunft (ungeprüfte Praxis, 2026-07-04):**
Alter Wortlaut der Verankerungs-Angabe in Abschnitt 5: „für Set-R) wird nach offenem Ticket geplant;“
Alter Wortlaut der Verankerungs-Aufzählung in Abschnitt 5 (überholt: Skill `ks-plan-start` entfernt): „Die konkrete Verankerung (`ks-plan-start` Haupt · `ks-brief-build` Rückfall · AGENTS.md-Pointer · `docs/referenz/REFERENZ_Renovierung-Rahmen.md` für Set-R)“
Abgelöst am 2026-12-02 (W8), Grund: F5: Messzahl ohne Stand: `sed -n 27p _archive/vorhaben/SYS-RECON-01_router-fuetter-fleet_bauplan.md` trägt dieselbe Zahl („~30 % des Token-Volumens über 49 gemessene Wellen“) im Bau-Plan der Initiative vom Juli 2026 (W-REC-1 bis W-REC-3, 2026-07-03/04); seither nicht neu gemessen (kein Messbefehl in der Datei); alter Wortlaut: „(Subs = ~30 % des Token-Volumens über 49 gemessene Wellen).“
Abgelöst am 2026-12-02 (W8), Grund: F1/F5: „garantiert“ hat keinen Beleg in der Datei (`grep -n garantiert regeln/router_fuetter_fleet.md` = diese Zeile; kein Messweg), der Satz trägt ohne das Wort; alter Wortlaut: „(Snapshot driftet garantiert vom Code)“
Abgelöst am 2026-12-02 (W8), Grund: F2/F3/F4: (a) `docs/referenz/REFERENZ_Renovierung-Rahmen.md` nennt die Fleet nicht (`grep -n -i "späher\|ks-recon\|IST-Grounding"` = keine Zeile); die Anker sind `AGENTS.md:86 @ a3460fd9f7` („IST-Grounding vor Plan/Bau/Scope (`SYS-RECON-01`)“) und `.claude/skills/ks-brief-build/SKILL.md:11` („Ab Klasse 2: … Späher (`ks-recon-schema`, `ks-recon-existenz`)“); (b) „Board-Vorschlag an das übernehmende Set“ ist überholt: Kern `AGENTS.md:76 @ a3460fd9f7` („Übergaben zwischen Tickets: Kommentar am Ziel-Ticket als Beleg, Zustellung durch den Herzschlag“), das Board zeigt nur an (`scripts/board_abgleich.py`, Kopf); alter Wortlaut: „Die konkrete Verankerung (AGENTS.md-Pointer Haupt · `ks-brief-build` Rückfall · `docs/referenz/REFERENZ_Renovierung-Rahmen.md` für Set-R; der Skill `ks-plan-start` existiert nicht mehr, archiviert unter `_archive/vorhaben/ARCHIV_ks-plan-start_SKILL.md`) ist mit W-REC-3 gebaut (erledigt 2026-07-04, Beleg: `_archive/vorhaben/SYS-RECON-01_router-fuetter-fleet_bauplan.md` Zeilen 5 und 81); nötige Übernahme entscheidet das Set und macht sie sichtbar; tatsächliche Übergaben laufen über einen Board-Vorschlag an das übernehmende Set und werden vom Empfänger angenommen — s. Bauplan-Karte W-REC-3.“
