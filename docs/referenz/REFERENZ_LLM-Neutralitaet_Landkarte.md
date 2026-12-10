> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Dieses Dokument ist bewusst bauplan- und konzeptunabhängig** — es beantwortet nur: *Was braucht LLM-Neutralität wirklich, was davon steht, was fehlt, und was wurde stattdessen gebaut.* Keine Bau-Anweisung, keine Wellen-Buchhaltung.

# LANDKARTE — Was KS wirklich braucht, um LLM-neutral zu sein

> **Stand:** 2026-09-09 (Korrektur-Lauf M3, SYS-NEUTRAL-NACHHOL-01 — Erstfassung 2026-07-20; die Abschnitte 4, 5 und 7 bleiben als historischer Stand vom 20.07. lesbar, nur nachweisbar falsche Aussagen sind korrigiert)
> **Einfach gesagt:** LLM-neutral heißt, dass jedes Werkzeug (Claude, Codex, OpenCode, Antigravity) dieselbe Arbeit machen kann, weil die Regeln und Rollen nicht in Claude-Sprache geschrieben sind. Dafür braucht es **drei Dinge**. Zwei davon standen bei der Erstfassung; das dritte — Skills — ist inzwischen ebenfalls gebaut (Korrektur 2026-09-09, siehe N3 in Abschnitt 1). Stattdessen wurde ein großer Sicherheitsapparat gebaut, der für Neutralität wenig beiträgt.

---

## 1 · Die drei Dinge, die Neutralität wirklich braucht

| # | Baustein | Warum unverzichtbar | Status |
|---|---|---|---|
| **N1** | **Neutraler Regel-Kern** — die Regeln stehen einmal, harness-frei, und jedes Werkzeug lädt sie | Ohne das steht die Substanz in `CLAUDE.md` und ist für Fremd-CLIs unlesbar | ✅ **steht** — `agents/_kernel.md` ist Single Source, `CLAUDE.md` und `AGENTS.md` sind nur noch Hüllen |
| **N2** | **Neutrale Rollen** — jede Agent-Rolle hat eine Beschreibung, die nicht von Claudes Dispatch-Mechanik abhängt | Ohne das kann nur Claude Rollen besetzen; jedes andere Werkzeug ist blind | ✅ **steht** — je Rolle eine kanonische Spec in `.opencode/agent/<rolle>.md` (kanonischer Ort am 2026-07-30 von `agents/` dorthin gezogen), Index in `AGENTS.md` |
| **N3** | **Neutrale Fähigkeiten (Skills)** — die Arbeitsschritte selbst (Brief bauen, Welle claimen, abschließen, Audit) | **Das ist der eigentliche Kern.** Solange die Arbeitsschritte Claude-Skills sind, ist alles andere Fassade | ✅ **steht** (Korrektur 2026-09-09 — die Zelle behauptete seit dem 24.07. Falsches): SYS-NEUTRAL-SKILLS erledigt 2026-07-24 (main `6abe7137`, `RENOVATION_ARCHIV.md:573`); die Arbeits-Schritte liegen seither schrittweise als neutrale Skripte (`docs/tech/SCRIPTS.md`), z. B. Brief-Memory-Lookup `scripts/brief_preflight.py:1450`; Claude-Skills sind dünne Adapter darüber |

**Das ist die ganze Liste.** Alles Weitere ist Komfort, Absicherung oder Vorbereitung auf einen automatischen Betrieb, den es heute nicht gibt.

---

## 2 · Was zusätzlich nötig ist — aber für Koordination, nicht für Neutralität

Diese Bausteine verhindern, dass sich mehrere Sets gegenseitig überschreiben. Sie sind **wichtig und stehen**, aber sie machen nichts neutral — sie sortieren nur die Arbeit.

| Baustein | Wofür | Status |
|---|---|---|
| **Welle-Claim + Welle-Locks** (`welle_locks.json`, `reno_claim.py`, `welle_claim_preflight.py`) | Ein Set beansprucht Dateien, andere sehen das und fassen sie nicht an. **Das ist der eigentliche Schutz, den du brauchst.** | ✅ steht |
| **Disziplin-Reminder** (Hook bei jeder Eingabe) | Hält die Verhaltensregeln präsent, egal wie lang die Sitzung läuft | ✅ steht |
| **Welle-Abschluss + Publish** (`reno_abschluss.py`, `welle_abschluss_engine.py`) | Geordnete Übergabe nach `main`, keine gegabelten Zweige | ✅ steht |

---

## 3 · Was gebaut wurde — nach echtem Neutralitäts-Wert sortiert

| Gebaut | Kategorie | Neutralitäts-Wert | Status |
|---|---|---|---|
| **Neutraler Regel-Kern** (`agents/_kernel.md`) | **Kern** | ⭐⭐⭐ hoch — ohne ihn geht gar nichts | ✅ |
| **Neutrale Rollen-Specs** (`.opencode/agent/*.md` — Ort am 2026-07-30 aus `agents/` gezogen) | **Kern** | ⭐⭐⭐ hoch | ✅ |
| **Bau-Adapter** (`backend_adapter.py` — stillgelegt + archiviert 2026-07-24, jetzt `scripts/_archive/backend_adapter.py`; Nachfolger `scripts/build.py` + `scripts/cli_adapter.py`) | **Kern** | ⭐⭐⭐ hoch — der produktive Bau-Weg; das Modell schreibt selbst in den Zielordner, es gibt keinen Inhalts-Umschlag mehr (große Dateien kein Blocker mehr) | ✅ ersetzt (W-NEU-ARCHIV-1 / W-NEU-ADAPTER-SLIM-1) |
| **Choreografie** (SYS-NEUTRAL-CHOREO) | Kern | ⭐⭐ mittel | ✅ |
| **Modell-Wahl-Quelle** (W-NEU-MODELLQUELLE) | Kern | ⭐⭐ mittel — Router zieht Modellwahl aus einer Karte statt Hardcode | ✅ steht (anders gelöst als 2026-07-20 geplant): Auswahl-Engine `scripts/eskalation.py` (`kandidaten`, SYS-BAUMODELLWAHL-01 Welle B) + `build.py --modellwahl` (`build.py:665`); Datenquelle `model_scores.py` (Set-C, `75b8d5f6`) |
| **Skills neutralisieren** (SYS-NEUTRAL-SKILLS) | **Kern — der wichtigste** | ⭐⭐⭐ hoch | ✅ erledigt 2026-07-24 (main `6abe7137`; `BAUPLAN_SYS-NEUTRAL-Skills.md:305` — „alle 6 Phasen + beide Folgepunkte durchlaufen") |
| Deny-Policy-Quelle (W-NEU-PERM-PROJ) | Sicherheit | ⭐ gering — verhindert Drift zwischen zwei Sperrlisten | ✅ |
| Pro-CLI-Wächter (W-NEU-5) | Sicherheit | ⭐ gering — für Codex nachweislich wirkungslos | ✅ (halb) |
| OS-Nutzer-Trennung (W-NEU-1b) | Sicherheit | ⭐ gering für Neutralität, aber **einmal gebaut und nutzbar** | ✅ |
| Backend-Registry-Riegel (W-NEU-4b) | Sicherheit | ⭐ gering | ✅ |
| Git-Backstop `ks_gate` (W-NEU-3) | Sicherheit | ⭐ gering — selbsterklärt „Guardrail, kein Tresor" | ✅ |
| Adapter-Härtung (W-AH-1..6, ~2384 Z.) | Sicherheit | ⭐ gering für Neutralität — Absturzsicherheit für einen Bauweg, der nie produktiv lief | ✅ |

---

## 4 · Die Schieflage, in Zahlen

> ⚠ **Nachtrag 2026-09-09 (M3-Korrektur):** Diese Zahlen beschreiben den Alt-Adapter (`backend_adapter.py`), der am 24.07. stillgelegt und nach `scripts/_archive/` verschoben wurde (W-NEU-ARCHIV-1). Sie bleiben als Historie stehen. Der produktive Bau-Weg ist heute `build.py` + `cli_adapter.py` und wird produktiv gerufen (Bau-Graph `graph_prototype_w_graph2.py:554,1420`; Router-Dispatch, `docs/tech/SCRIPTS.md` §9). „Skills nicht begonnen" ist überholt — siehe N3-Korrektur in Abschnitt 1.

- Von den drei Kern-Bausteinen sind **zwei fertig**, der **wichtigste (Skills) ist nicht begonnen**. *(überholt 2026-09-09: auch der dritte ist gebaut — siehe N3-Korrektur.)*
- Der Bau-Adapter umfasst **2970 Zeilen**, davon **~2384 (80 %) reine Härtung** aus sechs Absicherungs-Wellen.
- Nachgewiesene Produktivleistung dieses Apparats: **ein einziger erfolgreicher Durchlauf**, eine 24-Byte-Datei in einem Wegwerf-Projekt.
- **Kein produktives Skript ruft den Adapter auf.** Er existiert als Vertrag in vier Dokumenten und in seinen eigenen Tests.
- Der Adapter entstand als **Mess-Aufbau** einer Benchmark-Initiative und wurde danach ohne Neu-Bemessung zum Produktiv-Rückgrat erklärt.

**Nüchtern:** Der größte Einzelposten der Initiative sichert einen Bauweg ab, der noch nie echte Arbeit geleistet hat — während der Baustein, der Neutralität tatsächlich herstellt, unangetastet ist.

---

## 5 · Das ehrliche Bedrohungsmodell

Wogegen der Sicherheitsapparat tatsächlich gebaut wurde — belegt aus dem Code selbst (heute `scripts/_archive/backend_adapter.py:237`; die Zeilen haben sich beim Archivieren 2026-07-24 verschoben, der Kommentar steht wörtlich dort):

> Der genannte Haupt-Bedrohungsfall ist ein **„versehentlicher Spend-Loop über die echten Keys"** — also ein Unfall, bei dem ein Agent in einer Schleife kostenpflichtige Aufrufe macht. Der Kommentar bezeichnet das Ausspähen anderer Dateien ausdrücklich als **bewusst geparktes Rest-Risiko**, nicht als Grund des Riegels.

Daraus folgt:

| Szenario | Wahrscheinlichkeit | Bereits abgedeckt durch |
|---|---|---|
| **Versehentliche Kostenschleife** | real, aber selten | Go-Linie („Go nur am echten Halt"; Absende-Go für Kostenläufe bleibt); kein automatischer Loop im Betrieb |
| **Sets überschreiben sich gegenseitig** | **real und häufig** | Welle-Claim + Locks — der Schutz, der wirklich zählt |
| **Agent zerstört eine Persona-Datei** | real | Persona-Schutz-Regel + Git-Rücknahme |
| **Bösartiger Eindringling / feindliches Verhalten** | sehr unwahrscheinlich | — kein realistisches Szenario in einem Ein-Personen-Projekt auf einem lokalen Rechner |

**Und ein Maßstab, der bisher fehlte:** Claude selbst läuft heute **nicht** unter einem eingeschränkten Konto. Der native Weg hat kein Journal, keine Rücknahme, keine Ausgabe-Prüfung. Wenn dieser Standard für das Werkzeug gut genug ist, das den größten Teil der Arbeit macht, dann ist ein deutlich strengerer Standard für die anderen Werkzeuge **nicht begründet** — außer man kann benennen, warum sie gefährlicher sind. Diese Begründung wurde nie geschrieben.

---

## 6 · Was fehlt

| # | Fehlend | Wirkung, solange es fehlt |
|---|---|---|
| **1** | ~~**Skills neutralisieren** (SYS-NEUTRAL-SKILLS)~~ — erledigt 2026-07-24 (main `6abe7137`, siehe N3 oben) | — entfällt |
| **2** | ~~**Ein funktionierender Bauweg für große Dateien**~~ — erledigt durch den Adapter-Wechsel: das Modell schreibt selbst in den Zielordner, kein Inhalts-Umschlag mehr (`docs/tech/SCRIPTS.md` §9, W-NEU-ADAPTER-SLIM-1) | — entfällt |
| **3** | ~~**Eine Zündung für den Bauweg**~~ — entfällt: der Bau-Graph ruft `build.py` produktiv (`graph_prototype_w_graph2.py:554,1420`) | — entfällt |
| **4** | ~~**Modell-Wahl-Quelle** (W-NEU-MODELLQUELLE)~~ — erledigt: Auswahl-Engine `scripts/eskalation.py` (`kandidaten`) + `build.py --modellwahl` (`build.py:665`) | — entfällt |

---

## 7 · Empfehlung — was das für die Reihenfolge heißt

> *(Historie vom 20.07. — inzwischen teils anders gelöst: Skills erledigt 2026-07-24 statt „zuerst"; Bauweg ersetzt statt repariert (`build.py`/`cli_adapter.py`); siehe Nachtrag in Abschnitt 4. Die Maßstab-Regel in Punkt 4 bleibt unverändert gültig.)*

1. **Skills zuerst.** Das ist der einzige Baustein, ohne den Neutralität definitionsgemäß nicht existiert. Er hätte am Anfang stehen müssen.
2. **Bauweg reparieren, nicht weiter härten.** Der Adapter braucht keinen weiteren Schutz, sondern einen funktionierenden Rückkanal für große Dateien — und einen Aufrufer.
3. **Sicherheit ab hier nur noch bedarfsgetrieben.** Kein weiterer Absicherungs-Bau ohne benannten, realistischen Schadensfall. Der vorhandene Bau-Nutzer `ks-builduser` wird genutzt, **wo er nicht blockiert** — aber er wird nicht zur Voraussetzung für neue Bauwege gemacht.
4. **Maßstab-Regel für künftige Entscheidungen:** Eine Schutzmaßnahme für Fremd-CLIs braucht eine Begründung, warum sie **strenger** sein muss als das, was für Claude selbst gilt. Fehlt die Begründung, ist sie nicht nötig.

---

## Anhang · Wo die Details stehen

- Adapter-Problem, Panel-Ergebnis, offene Wege → [BAUPLAN_SYS-NEUTRAL-Adapter-Achse](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-Adapter-Achse.md)
- Initiative-Gesamtstand → [BAUPLAN_SYS-NEUTRAL-01](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-01.md)
- Skills-Bestandsaufnahme → [BAUPLAN_SYS-NEUTRAL-Skills](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-Skills.md) · [MEMO_KS-Skills-Inventur](../../_archive/vorhaben/MEMO_KS-Skills-Inventur.md)
- OS-Nutzer-Trennung → [BAUPLAN_SYS-NEUTRAL-1b](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-1b_OS-User-Trennung.md)
- Erledigtes → [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md)
