## Hans-Übersicht

| Welle | Was — und was sich für Dich ändert | Klasse | Status |
|---|---|---|---|
| **E0** | **Papier: die drei Türen aufschließen, die das Anhalten verbieten** — Konzept-Grenze, Wächter-Test, Vertrags-Abschnitt zur Zustands-Datei. Heilt dabei den Widerspruch im Ablauf-Vertrag (`SYS-WFB-LAUFPROTOKOLL-01`). *Für Dich: die Maschine **darf** jetzt anhalten und auf Deine Antwort warten — gebaut wird das Anhalten selbst erst in E2* | 1 | ✅ **gebaut 2026-08-20** (set-r-10) — alle drei Türen auf, Widerspruch geheilt, Folgepunkt „alle sechs Sets" mit erledigt. **Vier Festlegungen zur Pause-Datei** stehen im Vertrag (Bau-Notizen unten) |
| **E1** | **Der Drift-Melder:** eine Prüfung „jede Vertrags-Station hat einen Knoten **oder** eine schriftlich begründete Ausnahme". *Für Dich: künftige neue Stationen fallen nicht mehr still hinten runter — das ist einmal passiert und niemandem aufgefallen.* | 1 | ✅ **gebaut 2026-08-20** (set-r-10), **Audit-Nachbesserung am selben Tag** (drei Befunde zu, Bau-Notiz 4) — **zwei offene Punkte:** (a) **Nachzug:** die vierte Aufrufstelle `scripts/welle_locks.py` (Welle-Claim), fremd beansprucht · (b) **Befund ohne Bau:** `reno_orient orient` bricht bei abgeschnittener Anzeige weiterhin ab — Grund liegt außerhalb des Melders (alle Ausgaben des Befehls sind ungeschützt), eigener Schnitt |
| **E2** | **Die Maschine lernt anhalten — an genau EINEM Tor** (dem Bau-Go), bewiesen an einer Wegwerf-Welle. *Für Dich: die Maschine kann auf Deine Antwort warten, statt den Lauf wegzuwerfen.* | 2 | ✅ **gebaut 2026-09-05** (set-r-10, Welle `W-GRAPH-E2-HALT`) — dauerhafter Speicher (`SqliteSaver` im Worktree) + **ein** Halt am Bau-Go + Wiederaufsetz-Einstieg. Plan-Gegencheck 2×GO, Audit-Tor 2×GO nach einer Nachbesserung, Tests grün (Bau-Notizen unten). **Offen bleibt nur Fremdes:** der Startknopf `graph_starter.py` kennt den Fortsetz-Schalter noch nicht (set-r-4) — der Halt wirkt im Betrieb erst, wenn er ihn bekommt |
| **E3** | **Vertrag nach vorne verlängern** — die Station „Plan schreiben" gibt es auf dem Papier gar nicht. *Für Dich: der Ablauf-Vertrag beschreibt ab jetzt auch den Schritt, mit dem alles anfängt* | 1 | ✅ **gebaut 2026-08-20** (set-r-10) — neue Station **`WFB-PLANDOC-01`** vor `WFB-FVE-01`/`WFB-KONTRA-01`, in der Form der bestehenden Stationen |
| **E4** | **Drei Knoten für drei Skripte** — Kontra-Prüfung · Plan-Gegencheck · Brief-Preflight. Alle drei existieren bereits als Programm | 2 | 📋 **ohne Go** — wartet auf **E2**. *Zwei der drei Sperren sind gefallen: `--pruef-art` am 2026-08-20, `SYS-GRAPH-INBETRIEBNAHME-01` am 2026-08-19 (beide nachgemessen, Karten in Ebene B).* ***Es bleiben das Bau-Go und E2 — E4 ist nicht baubereit.***  |
| **E5a** | **Pläne sagen maschinenlesbar, woran man „fertig" erkennt** — ein fester Abnahme-Block an fester Stelle. Die Substanz steht heute meist schon da, nur als Fließtext. *Für Dich: nichts an der Maschine; Dein Plan-Text bleibt lesbar wie bisher und bekommt daneben eine Form, die ein Programm auswerten kann* | 1 (Muster + Regel) bzw. 2, sobald eine maschinelle Prüfung dazukommt — **Zuschnitt-Frage an Dich** | ⏸ **ohne Go** — vier offene Entscheidungen, Kontra neu zu fahren |
| **E5b** | **Plan-Schreiben als Knoten** — die Maschine stößt den Schritt „Plan schreiben" selbst an. *Für Dich: erst sinnvoll, wenn E5a steht und die Maschine anhalten kann — sonst wüsste der Knoten nicht, wann er fertig ist, und könnte Dich nicht fragen* | 2 | ⏸ **ohne Go** — setzt E5a · E2 voraus (`SYS-GRAPH-INBETRIEBNAHME-01` ✅ seit 2026-08-19 erfüllt); **seit 2026-08-28 zusätzlich ein festgehaltener, ungelöster Widerspruch im Start-Vertrag des Graphen** (E5b-Karte, letzter Block) |
| ~~E6~~ | ~~Autonomie-Stellrad~~ | ⛔ | **gestrichen** (Kontra 2/2) |

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park/Entscheid

**Warum E5a und E5b in einer Initiative stehen — der Zusammenhang, den man sonst aus beiden
Karten zusammensuchen muss:** Der Knoten aus E5b beauftragt einen Subagenten, einen Plan zu
schreiben, und muss danach entscheiden, ob er fertig ist. Solange nirgends in maschinenlesbarer
Form steht, woran „fertig" zu erkennen ist, kann er das nicht — **E5a liefert genau das.**
Deshalb gehört die Papier-Form hierher, obwohl sie selbst nichts am Graphen baut.

**Nächste an:** — **alle drei freigegebenen Etappen sind gebaut** (E0 · E1 · E3, 2026-08-20,
set-r-10). Was jetzt offen ist, hat **kein Bau-Go**: bei E2 · E4 ist die Bedingung
`SYS-GRAPH-INBETRIEBNAHME-01` seit 2026-08-19 erfüllt — es fehlt allein das Go (E4 zusätzlich E2);
E5a · E5b liegen bei Hans. **Was Hans entscheiden kann:** ob E2 (der
eine Halt) jetzt an die Reihe kommt — die drei Papier-Vorbedingungen dafür stehen seit heute —,
und wie **E5a** geschnitten wird (vier benannte Entscheidungen in der E5a-Karte).
**Bau-Go lag vor (Hans 2026-08-20) für E0 · E1 · E3**, also genau für die
drei Papier-Etappen. Reihenfolge-Entscheid Hans 2026-08-16: **Papier zuerst (E0 · E1 · E3), Code
später (E2 · E4)**, weil die Papier-Etappen gar nicht am Graphen hängen und der Angriff der
Kontra-Prüfung sie nicht trifft. **E2 · E4 haben weiterhin kein Go**; ihre Vorbedingung
`SYS-GRAPH-INBETRIEBNAHME-01` ist seit 2026-08-19 erfüllt (E2-Karte); **E5a · E5b** haben kein Go — die D-Stufe liegt bei Hans, und für
E5a ist zusätzlich die **Kontra-Prüfung neu zu fahren** (die alte deckte nur die Messung, Befund
in der E5a-Karte).
**Die zweite, eigenständige Sperre von E4 aus dem Plan-Gegencheck Runde 1 ist am 2026-08-20
gefallen:** der Pflicht-Parameter `--pruef-art` ist angekommen (nachgemessen, E4-Karte, Ebene B).
**Auch die dritte Sperre ist gefallen** — `SYS-GRAPH-INBETRIEBNAHME-01` ist seit 2026-08-19
erfüllt (nachgemessen 2026-08-27, Beleg in der E2-Karte). **Damit ist E4 trotzdem nicht
baubereit** — es fehlen weiterhin das Bau-Go und E2.

> ⚠ **Der neue Plan-Gegencheck ist gelaufen (Runde 1, 2026-08-20) — ein NO-GO, eingearbeitet.**
> Das Doc war nach der letzten Prüfrunde verändert worden; `WFB-PLAN-01` Regel 7
> (`docs/rules/WORKFLOW_BUILD.md:184`) sagt: *„Neue Fassung = neue Prüfung; Urteile
> verschiedener Fassungen nie zusammenrechnen."* **Das NO-GO traf ausschließlich E4** — eine
> Etappe ohne Bau-Go —, nicht die freigegebenen E0 · E1 · E3; beide Punkte sind trotzdem
> eingearbeitet, weil ein begründetes Einzel-NO-GO bindet. Prüfer-Plätze, Urteile und die
> beiden Befunde stehen im [Konzept](../konzepte/KONZEPT_SYS-GRAPH-PLANPHASE-01.md), Abschnitt
> „Plan-Gegencheck". Das Bau-Go ersetzt die Prüfung nicht — es ist die andere Bedingung.

---
