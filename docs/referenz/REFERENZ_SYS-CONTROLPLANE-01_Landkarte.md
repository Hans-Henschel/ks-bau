# Sammel-Dossier — KS Control Plane

> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · 🧭 [Reno-Rahmen](./REFERENZ_Renovierung-Rahmen.md) · [Pilot](../../_archive/vorhaben/MEMO_SYS-CONTROLPLANE-01_Pilot.md)

> **Zweck:** Alles, was zu „Control Plane" in Notion und in unseren Repo-Docs liegt, an *einer* Stelle — geordnet, gegen den heutigen Code geprüft, mit den offenen Entscheidungen für Hans. **Kein Bauplan, keine Bau-Freigabe.** Arbeitsgrundlage vor jeder Scope-Entscheidung.
> Stand: 2026-09-13 · Quellen: Notion (KS System Hub; die Notion-Box „KS Ideen-Inbox“ ist historisch, wird seit 2026-11-19 nicht mehr beschrieben und ist ersetzt durch das Sammel-Ticket #2618 — Ideen liegen dort als Unter-Tickets) + Repo `G:/01_Agent_set-r-2` · IST-Grounding gegen heutigen Code gelaufen.

---

## Scope-Entscheid (Hans, 2026-09-13)

**Ebene C ist gesetzter Scope.** Grund: Hans nutzt heute **Claude Desktop als Control Plane** — das funktioniert, ist aber **nicht sys-neutral** (an einen Anbieter gebunden) und darum unpraktisch. C soll Claude Desktop in dieser Rolle ablösen: eine runtime-neutrale Betriebszentrale über Claude/Codex/OpenCode. D (Attention Queue / Gate-Reform) bleibt eng gekoppelt, aber C trägt die Ablöse.

## 0 · In drei Sätzen

„Control Plane" ist bei uns **kein einheitliches Ding, sondern vier Ebenen**. Zwei davon existieren bereits (Organisation + Bau-Ablauf), eine ist erst Konzept (die Live-Betriebszentrale über alle Agent-Sitzungen), und die vierte — die **Attention Queue**, die aus vielen Ereignissen die wenigen Dinge filtert, die *Hans* wirklich vorgelegt werden müssen — ist das eigentliche Ziel: bessere Mensch-Maschine-Kommunikation und ein organischerer Ablauf. Der schärfste Hebel dafür ist die **Reform des starren Hans-Go**.

---

## 1 · Die Landkarte: vier Ebenen

| Ebene | Steuert (in einfachen Worten) | Stand heute |
|---|---|---|
| **A · Organisatorisch** | Wer plant, wer baut, was zuerst. Planungs-Zentrale, Fahrplan/Board als „Steuerpult", das GitHub-Issue als *die eine Wahrheit* (die Sperrtafel `welle_locks.json` ruht mit dem Weg „alt“ und ist kein Weg mehr; ihre Skripte baut #1004 ab, #817), Router als technischer Leiter. | **existiert** |
| **B · Bau-Ablauf (Laufzeit-Workflow)** | Eine einzelne Welle mechanisch durchsteuern: plan → bau → test → prüf → nachbessern. Der Bau-Graph (LangGraph-Zustandsmaschine). | **existiert — aber als eingezäunter PROTOTYP** (nur Test-Wellen, kein Produktiv-Pfad) |
| **C · Live-Betriebszentrale** | Alle *laufenden* Agent-Sitzungen live sehen und steuern: welche Session läuft, wie erreiche ich sie, Nachricht reinschicken, Stop/Resume — ein Cockpit über Claude/Codex/OpenCode. | **fehlt** — nur Notion-Konzept („Bausystem-OS") |
| **D · Attention Queue (menschliche Kontrollschicht)** | Aus der Event-Flut von C nur die wenigen Fälle herausfiltern, die *deinen* Eingriff brauchen — nach Interventionsbedarf sortiert. Der „Arbeitsleitstand". | **fehlt** — nur Notion-Konzept, **dein erklärtes Kernziel** |

**Merksatz aus dem Attention-Queue-Konzept:** *viele Agenten → viele Events → KS filtert → wenige echte Attention-Items → Hans entscheidet.*

Wichtig: C und D sind **nicht** dasselbe. C ist die Maschinen-Sicht (Betrieb), D ist die Menschen-Sicht (was muss vorgelegt werden). D sitzt über C.

> 🧭 **Ebene-D-Selbstbau hat jetzt ein eigenes Konzept:** [KONZEPT_SYS-DECISION-LAYER-01](../vorhaben/bau-system/903-sys-decision-layer-01/KONZEPT_SYS-DECISION-LAYER-01.md) — Decision Layer (billiger Vorfilter, Router-Zug-Verdrängung) + Attention Queue (lernende HITL-Eskalation, Auflösung des starren Hans-Go). Angelegt 2026-09-19 (set-r-2).

---

## 2 · Ebene C im Detail — die Notion-Anker-Seite „Bausystem-OS"

Die ausführlichste Quelle: **[Prüfpunkt: KS Control Plane / „Bausystem-OS"](https://app.notion.com/p/3c5bf647d9b3811c91c2e2324a17deac)** (2026-08-23, Prio Hoch, „Ausformuliert"). Kernhaltung: **neue Mitte bauen, alte tragfähige Fundamente behalten — keine zweite Wahrheit.**

**Was NEU gebaut werden soll (die echte Lücke):**
- **Session Registry** — ein Verzeichnis laufender Sitzungen (Session ≠ Welle!).
- **Command-Vertrag** — neutrale Sprache für Laufzeit-Aktionen (`session.send_message`, `.stop`, `.resume`, `.answer` …).
- **Event-Vertrag** — normalisierte Ereignisse (`session.started/activity/waiting/blocked/completed`).
- **Control-Core / kleiner Daemon** + **Subscription/Stream** für ein Live-UI.
- **Runtime-Control-Capabilities** je Werkzeug (kann Message-Injection? kann Stop? — ehrlich gemeldet, nicht vorgetäuscht).

**Was ausdrücklich NICHT getan werden soll:** keine zweite `daemon_state.json`, kein Event-Müll in `welle_locks.json`, kein 1-Sekunden-Polling als Hauptmechanik, kein Mega-Umbau von `board_server.py`, keine Router-/Graph-Logik im Daemon, `Session == Welle` verboten.

---

## 3 · IST-Grounding — was die Anker-Seite richtig sah, was nicht

Die Anker-Seite ist **3 Wochen alt** und behauptet, bestimmte Bausteine existierten schon als Fundament. Prüfung gegen den heutigen Code:

**Stimmt (Fundament ist real):**
- ✅ `scripts/board_render.py` — Read-only-Renderer, `collect_board_data()`, Markdown+HTML. Wie beschrieben.
- ✅ `scripts/board_server.py` — lokaler Server nur auf `127.0.0.1`, read-only, feste Allowlist, keine Zustands-Aktionen. Wie beschrieben.
- ✅ `scripts/welle_locks.py` + `welle_locks.json` (1,3 MB, `schema_version` „1.1", 1 aktive Welle, **923 proposals**) + `docs/tech/welle_locks_schema.md` — alle Felder da; das Schema **begründet wörtlich, warum keine Sekundentakt-Pulsdaten** hineingeschrieben werden (bräche die Set-Parallelität). Wie beschrieben.
- ✅ `scripts/adapter_puls.py` — die eine Funktion für Live-Prozesszustand (arbeitet/steht/blockiert, byte-Zähler, last_activity). Wie beschrieben.
- ✅ `scripts/cli_adapter.py` — schlanke Runtime-Grenze; Docstring hält fest „**Hier gibt es KEIN GO/NO-GO**" (keine höhere Politik). Wie beschrieben.

**Weicht ab (Anker-Seite überzeichnet / verortet falsch):**
1. ⚠ **Der „Bau-Graph" ist kein Fundament, sondern ein Prototyp.** `graph_prototype_w_graph2.py` läuft per Reissleine **nur gegen Test-Wellen** (`welle_id` muss mit `TEST-` beginnen), Docstring: „KEIN Produktiv-Pfad". Die Anker-Seite liest ihn als fertigen Produktivbaustein. **→ Ebene B ist unfertiger, als das Konzept annimmt.**
2. ⚠ **Handoff-Lebenszyklus falsch verortet:** `complete-proposal`/`dismiss-proposal`/`prune-proposals` liegen in `welle_locks.py`, nicht in `handoff_engine.py` (dort: `classify`/`preview`/`apply`).
3. ⚠ Lease/Bau-Freigabe (`run_lease`/`bau_freigabe`) sind **Schema-/`welle_locks.py`-Sache**, nicht im Graph gebaut.
4. ℹ `puls_datei` ist ein Zeigerfeld im `run_marker`, kein Rückgabewert von `adapter_puls`; Puls-Zählfelder liegen bewusst nur lauf-lokal.
5. ℹ `schema_version` steht auf „1.1" mit zusätzlicher `projekt`-Achse — von der Anker-Seite nicht erwähnt.

**Folgerung:** Das Fundament für C ist real und erstaunlich sauber — **außer** dass Ebene B (Graph) noch Prototyp ist. Wer C plant, darf sich nicht auf einen „fertigen Graphen" stützen.

---

## 4 · Ebene D im Detail — Attention Queue + die Gate-Reform (dein Kernziel)

**Quelle:** [Idee: Zentrale Attention Queue als Control-Plane-Übersicht](https://app.notion.com/p/3d9bf647d9b381e98a53e2a993a2ec42) (2026-09-12, Prio Hoch, „Ausformuliert").

**Kern:** Nicht jede Session ist gleich wichtig. Die zentrale Übersicht wird nicht nach Set/Runtime sortiert, sondern nach **Interventionsbedarf**:
1. blockierte Rückfrage / Entscheidung nötig
2. Sicherheits-/Permission-Blocker
3. festgefahrene / fehlgeschlagene Läufe
4. Prüf-NO-GO / Konflikt
5. fertige Arbeit wartet auf Freigabe
6. normale Arbeit nur sekundär

Jeder Eintrag trägt: Ticket/Welle · Set/Session · Runtime/Modell · Zustand · **Grund für Aufmerksamkeit** · Dringlichkeit · letzte Aktion · **vorgeschlagene nächste Aktion** · Direkt-Aktion (öffnen/antworten/freigeben/stoppen/neu routen/prüfen).

**Offene Fragen aus dem Konzept:** Welche Zustände erzwingen einen Eintrag? Welche bleiben still? Wie verhindert man Attention-Spam? Schließen sich Einträge selbst, wenn ein Agent das Problem selbst löst? Prioritäten/Alterung? Darf die Queue Aktionen direkt auslösen?

### 4.1 · Die Gate-Reform — der eigentliche Hebel

Dein Anliegen: das **starre, stumpfe Hans-Go** analysieren. In 9 von 10 Fällen folgst du der Empfehlung. Deine Devise: **Rückbau ist effizienter als ein Gate**, solange Ziel und Plan präzise sind.

**Go-Linie für diese Devise:** Go-Linie: maßgeblich ist der Kern (`agents/_kernel.md`, P0 „Go nur am echten Halt"); bei „Selbstlauf: aus" weiter ausdrückliches Go vor jedem Bau. Die Grenze der Devise ist zugleich der Grund der Regel:

| Wirkung | Rückrollbar? | Konsequenz für das Gate |
|---|---|---|
| Reiner Code im Worktree | **ja** (git) | Gate kann fallen — Rückbau trägt |
| Push nach main/origin | nein (draußen) | Gate nötig |
| Gesendeter Handoff / Nachricht nach außen | nein | Gate nötig |
| Externer API-/Generierungslauf (Kosten/Wirkung) | nein | Gate nötig |
| Löschung statt Verschiebung | teils | Gate nötig; ausgenommen eigene, nie versionierte Wegwerf-Dateien im eigenen Ticket-Ordner und Räum-Orte laut `regel_raeum_orte` (Halte-Liste (2)) |

**Saubere Achse:** *Gate nur noch dort, wo Wirkung nicht rückholbar ist; alles Rückrollbare läuft ohne Vorlage.* Das deckt deine 9-von-10-Beobachtung, ohne die Sicherheits-P0 zu brechen. **Wo genau die Linie liegt, ist dein Entscheid** — und wäre eine Scope-/Regel-Änderung am Kern (vorlagepflichtig, betrifft alle Bau-Sets A–F + Reno).

Die Attention Queue ist die **Umsetzung** dieser Reform: sie ist die Liste der wenigen Fälle, die die Linie überschreiten — statt alles vorzulegen.

---

## 4.2 · Kontext-Bewusstsein autonomer Sets (Detail, `notwendigkeit: kann/soll`)

**Idee (Hans, 2026-09-13):** Wenn Sets autonomer werden, müssen sie sich ihrer **Kontextfülle** bewusst sein — ein verlässliches Werkzeug, das ein Set bei ca. **50 % Füllstand** anhält und meldet, oder selbstständig `reno exit` fährt und eine neue Session startet. Gehört als Detail in C/D, nicht als eigene Initiative.

**IST-Grounding (belegt):**
- Für **Claude** existiert die Meldepflicht schon als Disziplin: `agents/_kernel.md` → Antwort-Disziplin „~50 % Füllstand an Hans melden". Sie ist aber **manuell/geschätzt**, kein verlässliches Werkzeug, und **nicht sys-neutral**.
- `reno exit` existiert als Skript-Trigger (`reno_orient.py exit`) — der „anhalten + Session-Ende" -Teil ist also da.

**Zwei belegte Einwände (kein Blockieren):**
1. **Sys-Neutralität ist der harte Teil.** Ein *verlässlicher* Füllstand-Wert setzt voraus, dass jede Runtime ihn hergibt. Claude/OpenCode/Codex melden Kontext-Auslastung unterschiedlich (oder gar nicht maschinenlesbar). Ohne belegte Quelle je Runtime wäre der 50 %-Wert ein *stilles Limit* — das verletzt die P0 „keine stillen Limits" (Wert + Quelle + Konsequenz nötig). **→ Erst messen, welche Runtime welchen Füllstand-Wert real exportiert.**
2. **Auto-Neustart trifft eine P0.** „Selbstständig eine neue Session starten" kollidiert mit `agents/_kernel.md` P0 *„Sessions startet nur Hans"* (der Agent eröffnet keine eigenständigen Sessions). Der **Anhalten+Melden**-Teil ist unkritisch; der **Auto-Neustart**-Teil braucht entweder einen Hans-Entscheid, der die Regel für diesen Fall öffnet, oder eine Grenze (Set hält an und meldet, Hans/‚Rückbau-statt-Gate' entscheidet den Neustart). Deckt sich mit der Gate-Reform-Achse aus §4.1.

**Einordnung:** `soll` für „Füllstand messen + anhalten + melden" (runtime-neutral, verlässlich) · `kann/geparkt` für „Auto-Neustart" (P0-berührend, Trigger = Hans-Entscheid zur Gate-Reform). Verwandt: der geparkte Autonomie-Loop `SYS-LOOP-01`.

Kontext-Füllstand: maßgeblich ist der Kern (`agents/_kernel.md`, Block „Kontext-Füllstand").

---

### 4.3 · Pilot-Erkenntnis (2026-09-13): die Lese-/Filter-Schicht ist KS-Eigenbau

Erster Praxis-Test (Herdr) hat einen strukturellen Punkt belegt, der für **alle** Kandidaten gilt: **Kein Control-Plane-Tool filtert oder verdichtet den Agenten-Chat in Lesetiefen** („tief/knapp", Bilanz, Zusammenfassung, Laien-Ebene). Diese Filterung entsteht heute im Chat selbst durch die KS-Antwort-Disziplin — sie ist **Ebene D** und bleibt **Eigenbau**, egal welches C zugekauft wird. Zwei konkrete Hans-Bedürfnisse, die ein reines Terminal (Herdr) nicht erfüllt und die zur Tool-Wahl gehören:
- **Dokument-Lesebereich** (Baupläne/Docs *parallel* zum Chat lesen — wie Claude Desktops Seitenpanel). Bei Web-/GUI-Tools (Rookery/Vicoa/Garcon/OpenHands) plausibel, bei Herdr nicht.
- **Lesbarkeit + Lesetiefe-Filter** (gerenderte, gefilterte Menschensicht statt roher Terminal-Flut). Lesbarkeit liefern GUI-Tools; den *Tiefen-Filter* liefert keiner → KS-Schicht.

**Folge für die Tool-Wahl:** Reine Terminal-Tools (Herdr) verlieren auf der Lesbarkeits-/Doc-Achse; die eigentliche D-Intelligenz (Filter nach Lesetiefe) planen wir ohnehin selbst auf das gewählte C.

## 5 · Fremdlösung vor Eigenbau (P0 — greift, bevor C/D gebaut wird)

Bevor C oder D selbst gebaut werden, verlangt der Kern einen Fremdlösungs-Nachweis. Hans' Notion-Rahmen ([Herdr + Foxl + Vicoa](https://app.notion.com/p/3dabf647d9b3814a9fb0dd1aa8cbc378), 2026-09-13) wurde **per Web-Recon unabhängig verifiziert** (Stand 2026-09-13). Kandidaten nach Passung zu C:

- **amux** ([github.com/mixpeek/amux](https://github.com/mixpeek/amux), amux.io) — *reifste, sauberste Lösung, im Notion-Rahmen nicht enthalten.* Ein Rust-Binary (Server Port 8824, SQLite + Event-Journal + SSE), Web-Dashboard + Phone-App, wörtlich „control plane for AI coding agents". **Deckt alle sechs Kern-Kriterien belegt:** Registry (durable worker identity, Live-Grid, Terminal-Peek) · Message-Injection (`amux send`, **origin-stamped** — Server verbürgt den echten Absender, deckt sich mit KS' Board/`handoff_engine`) · Live-Steering (aus Dashboard/Phone in laufende Session) · Attention/**Board mit atomarem Claim** (compare-and-swap) + Gates `done`/`verified` · Multi-Runtime (Claude/Codex/Gemini, OpenCode+Ollama genannt) · lokal/self-hosted, Bearer-Token. Reife: ~448 Stars, 5.500+ Commits, iOS-App, Watchdog. **Lizenz: MIT + Commons Clause** (interner KS-Eigengebrauch unkritisch). Offen: Worktree-Modell nicht dokumentiert.
- **Vicoa** ([github.com/vicoa-ai/vicoa](https://github.com/vicoa-ai/vicoa)) — *funktional vollständigstes Match.* Lokaler Daemon + FastAPI + WebSocket + **PostgreSQL**; Web/Electron/Flutter. Multi-Runtime am breitesten: **nativ** Claude Code/Codex/Pi, **über ACP** OpenCode/Cursor/Copilot/Kimi/Gemini — deckt die KS-Trias exakt (OpenCode via ACP). Registry/Steering/Injection/Attention alle belegt + **git-Worktree je Agent auf eigenem Branch** (passt zu KS' Set=Worktree). Schwächen: **jung (nur 71 Commits)**, Postgres schwerer als amux' Single-Binary, **AGPLv3**.
- **Herdr** ([github.com/herdrdev/herdr](https://github.com/herdrdev/herdr)) — *starke Session-/Terminal-Persistenz-Schicht* („tmux für Coding-Agents", ~10 MB Rust-Binary, überlebt Detach/SSH/Reboot, Sidebar-Status blocked/working/done/idle, Socket-API, Claude/Codex/OpenCode + ~17). **Aber: keine echte Attention-Queue, Message-Injection nicht belegt, keine Worktree-Logik** → deckt zwei C-Kern-Kriterien nicht. Bestes Muster für die *Prozess-Persistenz-Schicht*, nicht die Entscheidungs-Queue. **Faktisch das, was Notion als „Foxl" beschreibt.**
- **ACP (Zed, Apache-2.0)** + **OpenHands Agent Canvas** — *das runtime-neutrale Fundament*, kein Fertigprodukt. ACP = offener „LSP für Agents" (JSON-RPC über stdio); der saubere Weg, OpenCode + künftige CLIs anzubinden, **löst das Claude-Desktop-Lock-in prinzipiell**. Vicoa nutzt es bereits produktiv.
- **Zweitreferenzen:** Garcon (self-hosted, 7 CLIs, PR-Workflow) · Claude Command Center (nicht OSS) · Agterm (gutes Attention-Muster, aber macOS-only → für Win11 ungeeignet).

**⚠ Korrekturen an den Notion-Notizen (belegt):**
- **„Rookery" nicht auffindbar** (4 gezielte Suchen, kein Repo/Doku) — die Attention-Queue-Seite stützt sich auf ein nicht verifizierbares Projekt. Vor Nutzung Quelle klären.
- **„Foxl" als Terminal-Server-Tool nicht auffindbar** unter dem beschriebenen Verhalten; die Funktion ist real **Herdr**. (Notion nennt `github.com/foxl-ai/foxl` — der Web-Späher fand kein passendes Tool; Diskrepanz vor Ort prüfen.)

### 5.1 · Kurzurteil (FVE)

**Eigenbau der Control-Plane-Fähigkeit ist schwer zu rechtfertigen** — Registry, Live-Status, Message-Injection, Stop/Resume, Terminal-Persistenz gibt es von der Stange (amux/Vicoa), Runtime-Neutralität löst ACP. **Kein** Fremdtool kennt aber KS' Eigenlogik (Prozess-Gates Kontra/Gegencheck/Audit, `welle_locks.json`-Claim, PROT/Fahrplan). Zwei realistische Wege — **Entscheid ist Hans-Sache, nicht Router:**
- **(a) amux oder Vicoa adaptieren** + KS-Eigenlogik obendrauf (Gates + Lock-Bewusstsein).
- **(b) Nur die dünne KS-Schicht selbst bauen** (Gates + Lock-Awareness) **auf ACP** als neutralem Transport.

Nächster sinnvoller Schritt: ein **isolierter Fremdlösungs-Pilot** (amux und/oder Vicoa lokal, drei Sessions Claude/Codex/OpenCode parallel spiegeln, gegen KS' Set=Worktree + Lock messen) — **bevor** irgendein Eigenbau geplant wird.

---

## 6 · Der zweite Notion-Strang — „KS als agentenunabhängiges Betriebssystem"

**[Multi-LLM Router/ACP](https://app.notion.com/p/394bf647d9b381de8b49f1c2fc165928)** (2026-07, „Übernommen", an Set I): KS soll selbst Control Plane sein, Claude/Codex/Gemini/OpenCode nur austauschbare Motoren. Trennung **Rolle ≠ Modell ≠ Harness**, `/ks/system`-Core, `ks_dispatch.py`, ACP als Transport, A2A-artiges Ledger.

**Teils schon gebaut bei uns:** die Runner-Wahl (`SYS-BAUMODELLWAHL-01`, Engine `scripts/eskalation.py`) und die LLM-Neutralität (`SYS-NEUTRAL-01`, `SYS-NEUTRAL-NACHHOL-01`) sind Bausteine genau dieser Vision, die lokal bereits laufen. **→ Überlappung prüfen, bevor hier neu geplant wird.**

Angrenzend: [Native Agentenfähigkeiten → Rückbau (LangGraph als providerneutrale Control Plane)](https://app.notion.com/p/3afbf647d9b381c18402e2a26e66fb68) · [Höchste Priorität: Creative-Control-Plane, A2A](https://app.notion.com/p/3b0bf647d9b381f5ab6dd53fb4205f4a) · [Architektur-Triage LangChain-Stack (L0–L3)](https://app.notion.com/p/3abbf647d9b381169962e96ce57d5bf7) · [MCP in KS-App/Bausystem](https://app.notion.com/p/3bbbf647d9b381988ab7cafcf5aaade6) · [DeepSeek Harness als Agent-Runtime](https://app.notion.com/p/3cebf647d9b381f890a5e8acce0f86bc) · [Lokaler KS-Agent als Wächter/Vorprüfer](https://app.notion.com/p/3d3bf647d9b381e3ace2e25ac3ed9a92).

---

## 7 · Unsere Repo-Docs — die tragenden Dateien

**Ebene A (Organisation):**
- `plan/konzepte/KONZEPT_Set-D_Planung_Zentrale.md` — Set-D als Planungs-Zentrale (⚠ Memory: Set-D ist laut Hans 2026-08 kein Verteil-Instanz mehr — Doc ggf. veraltet)
- `agents/_kernel.md` — kanonische Router-Steuerregeln (Steuern vs. Ausführen)
- `docs/renovation/referenz/REFERENZ_SYS-NEUTRAL-01_Router-Vertrag.md` — harness-neutraler Router-Vertrag
- `docs/renovation/konzepte/KONZEPT_SYS-RENOPLAN-ORDNUNG-01.md` — „Plan wird Steuerpult"
- `plan/referenz/REFERENZ_Parallel-Chat-Architektur.md` — Steuer-Infrastruktur (Locks/Branches/Chat-IDs)

**Ebene B (Bau-Ablauf):**
- `docs/renovation/bauplaene/BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md` — Stamm-Bauplan des Graphen
- `docs/renovation/konzepte/KONZEPT_SYS-GRAPH-STUFE2.md` · `..._PLANPHASE-01.md` · `..._INBETRIEBNAHME-01.md`
- `docs/renovation/konzepte/KONZEPT_SYS-ABSCHLUSS-DIRIGENT-01.md` — „Dirigent" für die Abschluss-Phase
- `scripts/graph_starter.py` (Vorflug-Kontrolle) · `scripts/graph_prototype_w_graph2.py` (die Maschine, **Prototyp**) · `scripts/eskalation.py` (Entscheidungslogik)

**Begriffslage:** „Control Plane" fällt in unseren Docs **kein einziges Mal** wörtlich. Unsere Eigenbegriffe: **Steuerpult** (Plan/Board), **Planungs-Zentrale** (Set-D), **Bau-Graph/Zustandsmaschine** (Laufzeit). Für C und D gibt es **noch keinen** Repo-Doc — sie leben nur in Notion.

---

## 8 · Offene Entscheidungen für Hans

1. ~~**Scope**~~ **entschieden (2026-09-13): C ist Scope** (Ablösung Claude Desktop als Control Plane, sys-neutral). D bleibt gekoppelt. Offen bleibt nur, ob D gleich mit oder als Folge-Ebene.
2. **Gate-Reform:** Soll die Achse *reversibel = kein Gate / irreversibel = Gate* verfolgt werden? Wenn ja — das ist eine **Kern-Regel-Änderung** (P0), vorlagepflichtig, alle Sets betroffen.
3. **Fremdlösung zuerst:** Erst Herdr/Foxl/Vicoa/Rookery real bewerten (P0 „Fremdlösung vor Eigenbau"), bevor irgendetwas an C/D selbst geplant wird?
4. **Überlappung:** Wie viel von „KS als agentenunabhängiges Betriebssystem" ist durch `SYS-NEUTRAL-*` + `SYS-BAUMODELLWAHL-01` schon abgedeckt — was bleibt echte Lücke?
5. **Reifegrad B:** Der Bau-Graph ist Prototyp. Muss B produktiv sein, bevor C darauf aufsetzt — oder ist C unabhängig?
6. **Kontext-Bewusstsein (§4.2):** „Anhalten+Melden bei ~50 %" runtime-neutral bauen — ja? Und der **Auto-Neustart** (P0 „Sessions startet nur Hans"): öffnen oder bei „Set hält an, Hans/Rückbau entscheidet" belassen?

---

*Ende Dossier. Nächster natürlicher Schritt wäre — nach deiner Scope-Wahl — ein Konzept-Doc für die gewählte Ebene, das dann durch Kontra + Plan-Gegencheck läuft.*
