# BAUPLAN — SYS-ENF-01 · Enforcement-Härtung (Scope-Schnitt)

> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)

> **Status (2026-07-02):** 🟢 Kern-Härtungen scharf auf main · **Initiative offen** (Rest aufgeschoben).
> - **Gebaut:** Persona-Schutz (W-ENF-1/1b/1c) + Hauptordner-Sperre (W-ENF-2) — beide Schreibkanäle dicht.
> - **⛔ Entfallen:** W-ENF-2b · W-ENF-3.
> - **✅ Aufgeräumt (Set-R):** W-ENF-5a — DOCGUARD-W1 **234 → 0** (11 Docs, 2 Wellen, auditiert; Pre-Welle verwarf das Delta-Gate, Hans: erst aufräumen, dann riegeln).
> - **✅ W-ENF-5 abgeschlossen (Set-R, 2026-07-02):** W-ENF-5b Bestands-Gate 5h scharf auf main (Codex 2R GO, Auditor 🟢, Live-Beweis am Hauptordner) + freie Docs geputzt 21→0. **Rest 55** (Timeout 41 · Voice 14, beide fremd-gelockt) putzt niemand mehr proaktiv — **das Gate erzwingt es beim nächsten Claim** (Hans-Entscheid 2026-07-02: kein Putz-Dienst, Mechanik trägt selbst).
> - **✅ W-Gate-Ebene-Fix-1 (Set-R, 2026-07-02):** zwei Claim-Gate-Bugs gefixt — Zwei-Ebenen-Fehlalarm im Ordnungs-Prüfer weg + die drei Doc-Tore lesen jetzt den Set-Arbeitsstand statt den Hauptordner (Codex GO-m-A, Auditor 🟢). Die Override-Ausweicherei (W-ML-1/2/3) ist damit nicht mehr nötig.
> - **Aufgeschoben (Set-R):** W-ENF-6+ (Quittungs-Gates); Set-D nur Owner-Hand-Spalte (W-ENF-4).
>
> Anker **IDEE-064** · erstellt 2026-06-25 · **→ Detail: Welle-Tabelle + Abschluss-Notizen unten.**
>
> **Konzept (WARUM/WAS):** [`KONZEPT_Bau_System_Enforcement_Haertung.md`](../konzepte/KONZEPT_Bau_System_Enforcement_Haertung.md) *(2026-06-26 in den Reno-Branch gespiegelt + §2-Korrektur „kein Integrity-Hook"; Publish nach main = Folge-Schritt)*.
>
> **Dieses Doc (WIE):** SYS-Nummer · 3-Topf-Sortierung · Welle-Reihenfolge · Welle-1-Design · Pre-Welle-Gate. Pro Welle eigene Plan-Karte + Pre-Welle + Hans-Go vor Bau.
>
> **Verhältnis:** **Nachfolger** der ✅ gebauten Härtungen SYS-GATE-HARD-01 (Set-D, Phase 1/1c/2a/2b) · SYS-PREFLIGHT-01 (Gate-Vorflug W-GV-0..3) · SYS-DOCGUARD · SYS-GOV — SYS-ENF-01 härtet die **restlichen** nur-Prosa-Regeln, die jene nicht angefasst haben. Kein Parallel-Strang, ihr gemeinsamer Nachfolger.

## Hans-Übersicht (worum es geht)

| Frage | Antwort in einem Satz |
|---|---|
| **Was?** | Die Bau-Regeln, die eine Maschine eindeutig prüfen kann, von „nur Text, den der Agent befolgen muss" in **echte automatische Sperren** verwandeln — und ihre Text-Kopien auf einen Pointer eindampfen. |
| **Warum jetzt?** | Der Brückenkopf steht (Gate-Vorflug, Governance, Claim-Gate), und der **Cockpit-Strang ist fertig** — seine „meldet aber blockt nicht"-Reste sind genau das, was hier gehärtet wird. |
| **Was bleibt weich?** | Geschmacks-Urteile (Laien-Sprache, Pflaster-vs-Wurzel, Scope A/B/C/D) — die kann kein Skript beurteilen. |
| **Erster Schritt?** | Welle 1 = **Persona-Schutz-Hook** — ein P0-„HARTER STOP", der heute nur als Text existiert, wird ein echter Hook. |
← Legende: ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park.

## Vision-Anker

**hart + wenig + automatisch** statt **weich + viel + manuell.** Drei gekoppelte Bewegungen: **hart** (objektiv prüfbar → blockt, nicht meldet) · **automatisch** (Laufzeit-Hook/Script mit Exit-Code, nicht Prosa, die der Router lesen muss) · **wenig** (sobald eine Regel ein Gate ist, ihre Prosa-Kopien → ein Pointer; „ein Invariant → ein Ort").

## Die 3-Topf-Sortierung (konsolidiert: Konzept §5 + Cockpit-Reste)

> Diese Liste vereint die Konzept-Kandidaten **und** die „Erzwingung offen"-Reste aus dem Cockpit-Strang (SET-D_COCKPIT_Sammlung). Final geschnitten wird nach Pre-Welle.

**Topf 1 — objektiv prüfbar → harter Gate/Hook:**

| # | Regel | Heute | Mechanik | Herkunft |
|---|---|---|---|---|
| 1 | **Persona-Schutz** (>50 %-Cut / fehlender YAML-Header an `prompts/*.md`) | P0 „HARTER STOP", **nur Prosa** | PreToolUse-Hook auf `prompts/*.md` | Konzept §5 (Welle 1) |
| 2 | **Hauptordner-Hand-Edit-Sperre** (`G:/01_Agent` direkt) | nur Prosa | PreToolUse-Hook (Pfad-objektiv) | Konzept §5 |
| 3 | **Integrity → Hook** (heute **manueller** Checkpoint, KEIN Hook) | ⚠ Konzept §2 „warn-Hook" **falsch** — existiert nicht | erst Hook **etablieren** (Edit\|Write-Klasse), DANN block; Tamper-vs-dokumentiert (IDEE-063) = **Topf-2-nah** | Konzept §5 (korr. 2026-06-26) |
| 4 | **ID-Kollisions-Check** (nächste `IDEE-`/`PC-`/`C-`-Nr existiert schon?) | nur Prosa | Gate/Hook | Konzept §5 |
| 5 | **Ein-Schreiber** (Check 16 Drift) | **meldet**, erzwingt nicht | Gate (melder→blocker) | Cockpit-Rest (Element F) |
| 6 | ~~**Owner-Single-Source**~~ **⛔ gegenstandslos seit SYS-SETMODELL-01 Phase A** (Owner/Owner-Spalte abgeschafft) | — (Drift-Alarm inert) | entfällt | Cockpit-Rest (Element C/F) — obsolet |
| 7 | **DOCGUARD-W1 ins Claim-Gate** (Tech-Müll in Hans-Schicht) | **214 🟡, in KEINEM Gate** | Claim-Gate-Säule: **Gate = Treffer-Existenz objektiv (Topf 1); Aufräum-*Wie* = Owner-Urteil (Topf 3)** trennen (Skeptiker) | Konzept §5 + Cockpit-Rest (Element E) |
| 8 | **main-Sync-vor-Doc-Edit** (Worktree behind origin/main?) | teils in `gate_vorflug check_frisch` (Claim-Zeit) | klären: edit-Zeit nötig oder durch Claim-Gate gedeckt? (Skeptiker — §5 listet es, war im Schnitt vergessen) | Konzept §5 |

> ⛔ **`W-ENF-6+` GESCHLOSSEN 2026-08-14** (Hans-Go, Ordnungs-Durchgang `W-ORDNUNG-1`, Fall F).
> **Grund:** Topf 2 will ein Gate bauen, das *„Abschluss/Dispatch ohne das Artefakt blockt"* —
> genau diese Sperre schließt `SYS-KONTRA-01` für dieselbe Familie ausdrücklich aus:
> *„**Kein Tor, keine Sperre, kein Claim-Gate.** Wie `WFB-PLAN-01`: Router-Disziplin."*
> (`BAUPLAN_SYS-KONTRA-01.md:168`) — dieselbe Linie wie der Hans-Entscheid 2026-07-29
> („über Disziplin angehen", `WORKFLOW_BUILD.md:155-156`).
>
> **Restbefunde, die NICHT mit geschlossen werden** — sie leben unter dieser Zeile weiter und
> sind der Grund, warum das Doc bleibt:
> 1. Die eigene **Freshness-Warnung** unten („Brief-vor-Dispatch ist durch `SYS-GATE-HARD-01`
>    W-GH-2a teilweise schon im Programm") — sie gilt unabhängig vom Gate-Gedanken.
> 2. **`idee-capture`** als früheste Lücke — ein Befund ohne Gate-Bezug.
>
> Wer die Quittungs-Idee je wieder aufgreifen will, braucht **zuerst** eine Umkehrung des
> Disziplin-statt-Schloss-Entscheids — das ist eine eigene Hans-Vorlage, kein Ticket-Aufgriff.

**Topf 2 — Urteil nötig, Ritual erzwingbar → ~~Quittungs-Gate~~ — geschlossen, s. Kasten:**
- Codex-Gegencheck-Pflicht · Audit-nach-Bau · Brief-vor-Dispatch · „keine stillen Limits"-Deklaration (Gate blockt Abschluss/Dispatch ohne das Artefakt).
- **idee-capture** (früheste Lücke, Cockpit-Rest) — Quittungs-Gate-Kandidat.
- ⚠ **Freshness:** „Brief-vor-Dispatch" ist durch SYS-GATE-HARD-01 W-GH-2a (`brief_preflight.py` 0c/0e/0f) **teilweise schon im Programm** — vor der Pre-Welle abgleichen, was hier noch offen ist (nicht doppelt planen).

**Topf 3 — reines Geschmacks-Urteil → bleibt Prosa (NICHT anfassen):**
- Laien-Sprache · Scope A/B/C/D · Pflaster-vs-Wurzel · Initiative-Filter · nicht-reflexhaft-kippen.

## Welle-Reihenfolge (groß-zu-klein, kein Big-Bang)

| Welle | Inhalt | Warum diese Position |
|---|---|---|
| **W-ENF-1** ✅ | **Persona-Schutz-Hook** (Edit/Write) — Canary-Spike + Hook gebaut, **auf main scharf** (2026-06-27, `9edff9eb`; Codex GO, 24 Selbsttest-Fälle + Live-Deny grün). *Eindampfen entfällt (2026-06-30 geprüft, s. Eindampfen-Notiz).* | Schärfster Anspruch-vs-Durchsetzung-Abstand, kleiner Blast-Radius, glasklar objektiv, Set-R sensible-Zone-Selbstbau |
| **W-ENF-1b** ✅ | Persona-Schutz: Bash/PowerShell-Schreibpfad — **auf main scharf** (2026-06-27, `c8799662`) | dokumentierte Lücke aus W-ENF-1 (Weiche d) — offensichtliche Schreibbefehle/Redirects geschlossen |
| **W-ENF-2** ✅ | **Hauptordner-Edit-Sperre** (`G:/01_Agent` direkt) — Edit/Write/MultiEdit + Shell-Schreiber | **GEBAUT + auf main scharf 2026-06-30** (`0145c627`). Codex R1–R4 + Audit 🟢; 141 Selbsttest-Fälle + Live-Deny grün. |
| **W-ENF-2b** ⛔ | **ID-Kollisions-Check** — ~~Melder→Blocker am Vergabe-Moment~~ | **ENTFÄLLT als Set-R-Welle (Hans 2026-07-01, Weg C — Proportionalität).** Pre-Welle lief voll (ECC + Codex GO-mit-Auflagen + Skeptiker BAUEN-mit-Auflagen), Kern objektiv-baubar bestätigt. Bewusst NICHT gebaut: seltener + selbstheilender Fall, schwächster Enforcement-Kandidat. Detektions-Lücke (PC/C ungesehen) → Set-D-Board-Vorschlag. Notiz unter der Tabelle. |
| **W-ENF-3** ⛔ | Integrity ~~erst als Hook etablieren, dann block~~ | **ENTFÄLLT als Set-R-Welle (Hans 2026-07-01, Weg C+B).** Grounding: urteils-nah (Topf-2, nicht objektiv) · der belegte Schmerz (IDEE-063) ist ein **Fehlalarm** durch legit Änderung, den ein Block-Hook verschärft · echter Fix = IDEE-063. Abschluss-Notiz unter der Tabelle. |
| **W-ENF-4** | Ein-Schreiber + Owner-Erzwingung **+ Andock: Doc-Selbst-Aufräumen** (Set-D-Spec-Übergabe `W-ENF-DocSelfClean-1`, Hans-Direktive 2026-07-02, quittiert 2026-07-02: Detektor Check13-Sub1 → Whitelist → Board-Vorschlag → Hans-Ein-Klick → Archiv via governance_engine; KEIN stiller Auto-Vollzug, Hans-Entscheidung B; Spec: `plan/memos/MEMO_Doc_Selbstaufraeumen_Spec.md`) | Cockpit-Reste; Owner-Spalte-Abschaltung mit Set-D koordinieren |
| **W-ENF-5a** ✅ | **Aufräumen** DOCGUARD-W1 (234 → 0) | Pre-Welle verwarf Weg-A-Delta-Gate; Hans: erst real aufräumen (löst die Delta-vs-Bestand-Spannung auf), dann riegeln. **Erledigt 2026-07-01** (11 Docs, 2 Wellen, auditiert). |
| **W-ENF-5b** ✅ | Riegel — Bestands-Gate @ Claim (Vision-Anker-Zwilling) | ✅ Gebaut + scharf auf main 2026-07-02 (`59e6f434`): Gate 5h `check-hans-ebene`; Codex 2 Runden GO + Auditor 🟢 + Live-Beweis. Freie Docs 21→0; Rest 55 erzwingt das Gate beim nächsten Claim (Hans: kein Putz-Dienst). |
| **W-Gate-Ebene-Fix-1** ✅ | Zwei Claim-Gate-Bugs gefixt (Set-D-Board-Vorschlag 2026-07-01, Hans-Go 2026-07-02) | Gebaut, Codex GO-m-A + Auditor 🟢, auf main. |
| **W-ML-4** ✅ | Merge-Block „Karte-Aktualität" (Set-D-Board-Vorschlag, Hans-Reihenfolge 2026-07-02) | ✅ Gebaut + auf main 2026-07-02 (Option A, Hans-Entscheid): Codex Post-Bau 4 Runden bis GO + Auditor 2× 🟢. |
| **W-ML-5** ✅ | Karte-Wächter auch am Set-R-Transport (Zwang-Pfad, Spec BAUPLAN_Mechanik_Landkarte Ebene A) | ✅ Gebaut + auf main 2026-07-02 (Hans-Go): Codex GO R1 + Auditor 🟢 — Karten-Wache damit lückenlos (A–F + Set-R). |
| **W-ENF-6+** ⛔ | ~~Topf-2-Quittungs-Gates~~ | **Geschlossen 2026-08-14** (Hans-Go, `W-ORDNUNG-1` Fall F): widerspricht „kein Tor, keine Sperre, kein Claim-Gate" (`BAUPLAN_SYS-KONTRA-01.md:168`). Restbefunde bleiben, s. Kasten bei Topf 2. |

**W-ENF-2b — Abschluss-Notiz (⛔ entfällt, Hans 2026-07-01, Weg C):**
- **Pre-Welle lief voll** (Pflicht-Gate): ECC konsultiert (s. ECC_REFERENZ Log) · Codex Direct-CLI **GO-mit-Auflagen** · `ks-plan-skeptiker` **BAUEN-mit-Auflagen**. Beide bestätigten: der Kern (objektiver **Delta-Test** — Nachher-Stand zählt Entry-Definitionen, neue Doppel-Definition → block) ist glasklar-objektiv baubar; die „heuristisch"-Sorge der alten Scope-Karte betraf nur die falsche Frage (Vergabe-*Moment* erkennen), nicht den Zustands-Delta. Codex-Kern-Auflage: **PC/C-Doppel gehören in Wurf 1** (der belegte reale Race war `C-97`, keine IDEE — PC-20 im CLEANUP_STAPEL).
- **Warum trotzdem NICHT gebaut (Proportionalität):** Beim Grounding frisch bewertet (ohne Alt-Akten-Autorität): Kollisionen sind **selten** (1 belegter Fall, längst geheilt, aktuell 0 aktive Doppel über 31 C + 25 PC) und **selbstheilend** (wer vergibt, liest die Tabelle frisch). Von allen Enforcement-Kandidaten der **schwächste Schmerz** (Doppel-Nummer = Umnummerier-Ärgernis, kein echter Schaden wie Persona-/Hauptordner-Überschreiben). Ein harter Hook auf **jeden** Plan-Doc-Edit aller 6 Sets = viel Maschine + neue Fail-open-Fläche für wenig Nutzen. Konzept §5 („illustrativ — Set-R schneidet final") deckt den Schnitt.
- **Was stattdessen passiert:** Die **eine reale Lücke** ist, dass PC/C heute **gar nicht** überwacht werden (Melder kennt nur IDEE-Hochwasser). Das ist billig zu schließen — aber Melder-Mechanik (`hygiene_checks.py`) ist **Set-D-Revier**. → **Board-Vorschlag an Set-D** (Melder auf PC/C-Doppel erweitern, kein harter Hook). Set-R baut hier nichts.
- **Wieder-Öffnen nur, wenn:** die Doppel-Vergabe-Frequenz messbar steigt ODER Hans die harte Linie „objektiv = immer blockieren" konsequent für alle Kandidaten will. Dann liegt der durchgeprüfte Weg-A-Plan (geteiltes `_plan_id_scan.py` + PreToolUse-Hook, IDEE+PC/C) startklar in dieser Notiz + im Chat-Verlauf.

**W-ENF-3 — Abschluss-Notiz (⛔ entfällt, Hans 2026-07-01, Weg C+B):**
- **Grounding (kein Pre-Welle nötig — Vision löst sich davor auf):** IST = `integrity_check.py` ist ein **manueller** CLI-Checkpoint (Prüfsummen über Personas/Wissen/Code/Configs, Drift gegen Baseline, A/B/C/D). Kein Hook existent (Konzept-§2-Korrektur 2026-06-26). Drei Befunde kippen die „Integrity → harter Hook"-Idee: **(1) nicht objektiv** — jeder legit Edit ändert eine Prüfsumme → Drift; Tamper-vs-legit braucht Urteil = **Topf 2**, nicht harter-Hook-Topf-1 (Skeptiker 2026-06-26 sagte schon „umetikettieren"). **(2) Der belegte Schmerz ist das Gegenteil eines Blockers:** [IDEE-063] — Set-B löschte legit eine Datei, Baseline nicht nachgestempelt → falscher globaler 🔴 für alle Sets, ~10 Tage unbemerkt. Ein Block-Hook **verstärkt** solche Fehlalarme. **(3) Echter Fix liegt im Debug-/Wartungs-Revier:** IDEE-063 („Baseline-Refresh an Welle-Flow koppeln") — Integrity-Baseline/Checkpoints sind Debug-/Wartungs-Revier, kein Set-R-Umbau.
- **Was stattdessen:** Kein neuer Board-Vorschlag (anders als W-ENF-2b) — der reale Fix **IDEE-063 existiert bereits** als offene, Set-D-owned Fahrplan-Idee (Set-D-PROT 2026-07-01: „gesehen"). „An Set-D pointen" = dieser verstärkende Verweis, keine Duplikat-Zeile.
- **Objektiver Rest (falls je gewünscht):** ein **Struktur-Bruch-Wächter** (blockt Edit, der eine getrackte `.py`/`.json`/`.yaml` un-parsebar macht) wäre der einzige sauber-objektive Set-R-Hook hier — bewusst nicht gebaut (bescheidener Nutzen, Audits fangen es, anderer Invariant als „Integrity").

**W-ENF-5 — Entscheidung + Zwei-Phasen-Schnitt (Hans 2026-07-01):**
- **Pre-Welle lief voll** (Pflicht-Gate): ECC konsultiert (s. ECC_REFERENZ Log) · Codex Direct-CLI **KEIN-GO** · `ks-plan-skeptiker` **NICHT-BAUEN**. Beide (anti-echo: Codex Code-Pfad, Skeptiker Konzept-Wortlaut) verwarfen den geplanten **Weg A (Delta-Gate @ Claim)** aus konvergenten Gründen: (1) **Delta @ Claim feuert nie** — beim Claim ist das Doc == committeter Stand, kein „vorher"; toter Wächter. (2) **Konzept §5 will das Gegenteil eines Deltas** — ein *Bestands*-Gate („kein Claim, solange W1-Treffer drin") mit dem erklärten Zweck, die 234 Alt-Treffer **aufzuräumen**; „Delta" grandfathered sie = verfehlt den Konzept-Zweck. (3) Das Bestands-Gate wiederum zieht Topf-3-Aufräum-Urteil rein (§6 „Geschmacks-Gate = Fehlbau") + **widerspricht der Hans-Akte 2026-06-16** (SYS-DOCGUARD-02: „check_17 bleibt weich, zu heuristisch" — dort war „echter Aufräum-Druck" bewusst geparkt). (4) Cross-Set-Schreibregel → braucht Governance, nicht Set-R-solo.
- **Hans-Entscheidung (frisch, nicht Akten-getrieben):** *„Ich will, dass das mal aufgeräumt wird. Wer = egal, und dass es nicht neu vermüllt. Wird immer hin- und hergeschoben, soll jetzt gemacht werden."* → **kein Gate-Philosophie-Streit, sondern: die 234 real auf 0 + Riegel gegen Neu-Müll.**
- **Auflösung:** Genau das löst die Prüfer-Spannung auf — **wird der Rückstand auf 0 geräumt, gibt es nichts zu grandfathern**, und der Riegel danach ist ein simpler Bestands-Gate-Zwilling (kein Delta-Streit mehr). Zwei Phasen:

**W-ENF-5a — Aufräumen (Phase A, in Arbeit ab 2026-07-01):**
- **Ziel:** `check_17` (DOCGUARD-01 W1) über alle Plan-Docs → **🟢 0**. Live-Start: **234 Treffer / 11 Docs**.
- **Fehlalarm-Check (2026-07-01, Pflicht vor Massen-Edit):** 22 gespreizte Treffer im Kontext gelesen → **niedrige Fehlalarm-Quote**, fast alle echte Verstöße (Tech im Laien-Teil); teils krass (KONZEPT_I_Schauspieler + BAUPLAN_Mechanik_Landkarte quasi als Tech-Doc geschrieben). Die 06-16-„zu heuristisch"-Sorge bestätigt sich **nicht**. → Arbeit ist legitim.
- **Aufräum-Regel (Umräumen, kein Löschen — Info bleibt erhalten):** BAUPLAN → Tech aus Hans-Schicht (Übersicht/Vision-Anker/Ebene A) **runter in Ebene B**. KONZEPT (hat keine Ebene B) → Tech-Refs raus, Laien-Formulierung + **Pointer zum Schwester-BAUPLAN** (dort lebt/gehört das Tech-Detail). Nie Information verwerfen.
- **Locks (2026-07-01):** `active_wellen`=0, `plan_doc_write_locks`=0 → **alle 11 Docs gefahrlos jetzt aufräumbar**, kein Cross-Set-Grätschen.
- **Worklist (11 Docs, groß-zu-klein):** BAUPLAN_I_NodeGraph 91 · KONZEPT_I_Schauspieler_System 43 · KONZEPT_Referenz_Slot_Vereinheitlichung 19 · BAUPLAN_Mechanik_Landkarte 16 · KONZEPT_Multi_Tenant_SaaS 14 · KONZEPT_Lokale_Version 14 · KONZEPT_Mechanik_Landkarte 11 · BAUPLAN_Video_Debug_Verlaesslichkeit 10 · BAUPLAN_Multishot_Modus_Schalter 8 · BAUPLAN_Pipeline_Frontend_Ueberarbeitung 4 · BAUPLAN_Debug_Konsole_Sichtbarkeit 4.
- **Ausführung:** per-Doc Aufräum-Sub (enger Hand-Brief) + Info-Verlust-Audit (git-diff) + `check_17`-für-das-Doc → 0. Kein Codex-Zwang (Doc-Edit, keine Code-Substanz). Transport Set-R→main nach Verifikation. **Fertig = alle 11 auf 0**, kein Rest geparkt.
- **✅ ERLEDIGT 2026-07-01:** `check_17` **🟢 234 → 0** (20 aktive Docs Hans-Ebene clean). Zwei Wellen à je-Doc-Sub: **Bauplan-Welle** (Debug-Konsole 4 · Pipeline-Frontend 4 · Video-Debug 10 · Multishot 8 · Mechanik-Landkarte 16 · NodeGraph 91 → je 0, Commit `6fbfef6e`) + **Konzept-Welle** (Schauspieler 43 · Referenz-Slot 19 · Multi-Tenant 14 · Lokale-Version 14 · Mechanik-Landkarte-Konzept 11 → je 0). Sammel-Audit grün: nur die 11 Ziel-Docs geändert, kein Fremd-File; Diff „Umräumen" (Einfügungen ≈ Löschungen); load-bearing Fakten (Commit-SHAs, Migrations-Zahlen, C-/IDEE-IDs) + konzeptionelle Aussagen (Schichten-Karten, Sequenzen, Andockpunkte) per Grep in Ebene B / Klartext belegt. Keine Information verworfen.

**W-ENF-5b — Riegel (Phase B):**
- **→ ✅ GEBAUT 2026-07-02 (Commit `59e6f434`, Set-R-Selbstbau):** Schritt-5h-Gate `check-hans-ebene` scharf am Welle-Claim (Dry-Run + echter Claim + Block-Bedingung). Melder-Kern `hans_ebene_befunde` aus check_17 geteilt — **Netto-Null byte-bewiesen** (62 echte Befunde, Output vor/nach identisch). Alle 8 Codex-Auflagen eingebaut (Golden-Test · Auflage-3-Matrix · kein Glob · fail-closed als Meldung · Voll-Verdrahtung · sichtbares Override-Label · geteilter Resolver, 5g darauf umgestellt ohne Regression). **Beleg:** Preflight-Selftest 36/36 + welle_locks-Selftest 73/73 grün (inkl. 12l–12o) · Live-Deny am echten 41-Marker-KONZEPT_Timeout_System (Dry-Run 🔴 Block) · CLI dirty exit 2 / clean exit 0 · Melder-fehlt → fail-closed Meldung. **Codex Post-Bau 2 Runden:** R1 KEIN-GO (Override still im Claim-Pfad + 12m-Schein-Beleg + SCRIPTS.md-Vertragsdrift) → alle 3 gefixt → R2 GO. **Auditor 🟢** auf dem Endstand (Netto-Null selbst nachbewiesen, 5g byte-gleich, Verdrahtung vollständig).
- **Was:** Hartes **Bestands-Gate beim Welle-Claim** — will ein Set eine Initiative claimen, deren KONZEPT/BAUPLAN noch W1-Marker in der Hans-Schicht hat → BLOCK (exit 2), bis aufgeräumt. Override sichtbar + PROT. **Struktureller Zwilling** zu `check_vision_anker` (das bei *Abwesenheit* eines Ankers blockt; dieses bei *Anwesenheit* von Markern). Skeptiker-Variante E1, konzept-treu **nachdem** 5a aufgeräumt hat.
- **Bau (3 Dateien, verifizierte Code-Wahrheit):**
  1. `scripts/hygiene_checks.py`: reine Funktion `hans_ebene_befunde(text, is_konzept)` aus der Inline-Schleife von `check_17` (Z.1425-1442) herausziehen; `check_17` konsumiert sie + formatiert nur. **Netto-Null** an check_17 (Selbsttest identisch). Analog `vision_anker_status`. → Ein Invariant, ein Ort.
  2. `welle_claim_preflight.py`: `_hans_ebene_status_for` + `check_hans_ebene(...)` (Zwilling zu `check_vision_anker` Z.843: gleiche Doc-Auflösung, Mehrdeutigkeits-Riegel zuerst, Override→PROT, `presence_optional` für Audit/Mini) + `cmd_` + Subcommand `check-hans-ebene`.
  3. `scripts/welle_locks.py`: importieren + an BEIDEN Stellen einhängen (Dry-Run Z.475, echter Claim Z.580) + `he_ok` in die Block-Bedingung (Z.584) + Dry-Run-Prognose (Z.479-487).
- **Pre-Welle:** ECC ✅ (Log; „Präzision vor Härte" + „Hooks dünn/geteilter Helfer") · Skeptiker ✅ (E1 abgesegnet) · **Codex ✅ GO-mit-Auflagen** (2026-07-01, VOR Bau, Log `scratchpad/wenf5b_codex_out.md`). Danach Selbstbau (sensible Zone: Claim-Gate) + Audit + Selbsttest + Live-Deny.
- **Codex-Auflagen (= Bau-Checkliste, alle einzuarbeiten):**
  1. **Helfer-Rückgabe formaterhaltend** — `hans_ebene_befunde` muss den Span-**Label** mitliefern (check_17 schreibt `{kat} in {label}`), also `(zeile, kat, label, snip)`, sonst driftet check_17.
  2. **Golden-Test Netto-Null** — neuer Test: Doc mit Hans-Übersicht + Ebene A + Codeblock + `graph_logger.py:313` + Ebene B → exakte Befundliste + check_17-JSON identisch (Reihenfolge/Zeilen/Codeblock-Skip/Überlapp-Entdopplung).
  3. **`presence_optional` NUR „kein Doc auflösbar"** — sobald ein KONZEPT/BAUPLAN aufgelöst ist, blockt JEDER Befund; Mini/Audit darf NICHT mit schmutzigem `--plan-doc` durch.
  4. **Scope strikt `claimed_plan_docs`** — den `--initiative`-Glob (5g Z.869) für HE weglassen/riegeln, sonst blockt ein Set wegen Altlasten in Docs, die es nicht claimt.
  5. **Fail-closed als MELDUNG, nicht Traceback** — Import-/Lesefehler (auch `ImportError` von hygiene_checks) → `(False, "…nicht prüfbar…")`, exit 2, kein Lock.
  6. **Voll-Verdrahtung** — Import (welle_locks Z.347), Dry-Run (471) + Prognose-Text (479), echter Claim (576) + Block-Ausgabe (584), CLI-Subcommand, Selftest-Fixtures (1317+).
  7. **Override explizit** — generischer `--gate-override` darf HE nicht STILL mitabschalten; eigener Grund/Label `DocGuard-W1-Override` sichtbar + PROT.
  8. **(DRY-Bonus) gemeinsamer Resolver** — `_initiative_docs()`+`_init_key()` aus 5g herausziehen, 5g + HE teilen sie (kein dritter Resolver-Klon → keine Drift).
- **Restputz (aufgelöst 2026-07-02):** Freie Docs geputzt **21→0** (Video-Kosten 19 per Sub, ohne Info-Verlust — Fundstellen-Sektion in Ebene B · Hygiene-PCC 1 + Referenz-Slot 1 manuell), auditiert + auf main. **Rest 55** = KONZEPT_Timeout_System 41 (Set-C-Lock W-Timeout-3) + KONZEPT_Voice_Casting 14 (Set-E-Lock W-Voice-1) — fremde Locks, nicht angefasst. **Hans-Entscheid:** kein proaktiver Putz-Dienst mehr; das Bestands-Gate zwingt den nächsten Claimer dieser Initiativen zum Aufräumen (laufende Wellen unberührt, Meldung selbsterklärend mit Ausweg aufräumen/Override). Kein offener Folgepunkt.

**W-ML-4 — ✅ GEBAUT + auf main (2026-07-02, Commit `5fa60bca`):**
- **Was (Hans-Ebene):** Die Mechanik-Landkarte erklärt zentrale Code-Stellen. Bisher konnte jeder erklärten Code ändern und mergen, ohne die Erklärung nachzuziehen — die Karte veraltete heimlich. Jetzt prüft das Merge-Tor bei **jeder** Welle (auch ohne Bauplan): Wurde seit dem Wellen-Start erklärter Code verändert? Dann muss der Karten-Abdruck neu gesegnet UND jeder erklärende Knoten-Text angefasst sein — sonst **Merge geblockt** (Ausnahme nur per `--gate-override` mit Grund + quittier-pflichtiger Meldung an Set-D). Anti-Schummel-Varianten alle zu: Abdruck erneuern ohne Text-Pflege → Block; Anker einfach aus der Karte löschen → Block; bei mehrfach erklärtem Code nur einen Knoten pflegen → Block. Nur echte Karten-Leichen (Code existierte nie) dürfen still entsorgt werden.
- **Gebaut (Ebene B, Option A per Hans-Entscheid):** `scripts/karte_frische.py` — `compute_symbol_fp` mit Cross-file-Callee-Resolver (`get_source`-Provider; repo-lokale Imports inkl. Alias-Formen; EINE Normalisierung für beide fp-Rollen), Sidecar versioniert (`FP_VERSION=2`, `parse_sidecar_strict` fürs Gate, lenienter Loader für den Live-Pfad), neu gesegnet (24 Symbole) · `scripts/gate_vorflug.py` — geteilter Anker-Range-Helfer `resolve_claim_range` (aus check_nachgezogen extrahiert, Semantik identisch) + `check_karte_frisch` (Vorfilter: nur `.py`-Diffs; Symbol-Union aus alter+neuer Karte; zwei fp-Rollen; Anti-Gaming pro referenzierendem Knoten; git-show-Fehlerklassifikation; Fehlerpfad-Matrix fail-closed: karte_stale/karte_gaming/karte_anker_weg/karte_tot/karte_alt/karte_sidecar/karte_render/karte_diff) · `scripts/welle_merge.py` — Einhängung nach dem Klasse-Block für jede Lock-Welle, Override-Pfad unverändert.
- **Beleg:** 17 neue gate_vorflug-Selftests + 4 welle_merge-Selftests (G7–G10, Ende-zu-Ende am Fixture-Repo) + tests/test_karte_frische.py 35/35 — alle Suiten grün. **Codex Post-Bau 4 Runden:** R1 KEIN-GO (Anker-Entfernung = stilles Grün · Anti-Gaming OR statt pro-Knoten · git-Fehler als „neu" gewertet) → gefixt; R2 KEIN-GO (3 Rand-Funde Entfernungs-Pfad/Inkonsistenz/Leichen-Über-Blockade) → gefixt; R3 KEIN-GO (Leiche-Bedingung zu breit) → gefixt; **R4 GO**. Auditor 2× 🟢 (Voll-Audit + Delta, finaler Hash `0f655b92e90e`).
- **Operative Folge (benannt):** Laufende Welle-Branches anderer Sets, die vor W-ML-4 abgezweigt sind, tragen noch den v1-Sidecar → bei `.py`-Diffs blockt das Tor mit klarem Ausweg („main mergen/rebasen, dann --bless"). Das ist der normale Frisch-Fluss, keine Sonderbehandlung.
- **Folgepunkt-Kandidaten (C, Beobachtung):** `is_new`/`absent_new`-Klassifikation matcht auf karte_frische-Fehlertexte (Fehlrichtung wäre fail-closed) → strukturierter Fehler-Code wäre sauberer · git-show dekodiert `errors=replace`, fs strikt utf-8 → bei nicht-utf-8-Quelldatei Block statt Drift (fail-closed, kosmetisch).
- **Folgepunkt-Kandidat (C, Beobachtung — Set-D, erste Live-Feuerung 2026-07-02, PROT §16):** Set-As `regie_sidebar_stream.py::stream`-Änderung (W-RegiePlan-2) segnete 8 referenzierende Knoten-Abdrücke neu, **ohne** deren Erklär-Text zu pflegen (nur C/exec gepflegt) → Anti-Gaming-Tor „Abdruck nachgesegnet ohne Text" feuerte. Der Zustand liegt auf main und **vererbt sich via merge-of-main**: Set-C (W-Aufr-14) + Set-F (W-Asset-Rail-1) zogen `stream` nur mit herein und wurden mit-geblockt (je `--gate-override` an Set-D quittiert). Offene Frage (Set-A/Set-D): über-feuert die Anti-Gaming-Prüfung, wenn die Code-Änderung die von den 8 Knoten erklärten *Aspekte* nicht berührt (Set-As Position) — oder sind die 8 Texte real veraltet? Kein Bau jetzt (N=1, Override-Ausweg wirkte; Z.124 rahmt geerbte Blocks als „normalen Frisch-Fluss"). **Wieder-Öffnen wenn:** Vererbungs-Blocks sich häufen ODER Hans Gewissheit über die 8 Knoten-Texte will → dann Read-only-Befund pro Knoten.

<details><summary>W-ML-4 Pre-Welle-Akte (Grounding + Plan-Rev v2 + Codex-R2-Checkliste, eingeklappt)</summary>

- **Was (ursprünglich):** Vor jedem Welle-Merge prüfen, ob seit dem Wellen-Start erklärter Code verändert wurde, ohne dass der Karten-Abdruck neu gesegnet ist → Merge geblockt. Quelle: Board-Vorschlag Set-D (W-ML-4, 2026-07-01, bestätigt; Voll-Spec `plan/bauplaene/BAUPLAN_Mechanik_Landkarte.md` Ebene A W-ML-4 + Ebene B Z.142); Hans-Reihenfolge 2026-07-02 (nach Gate-Fix).
- **Grounding (2026-07-02, IST-Code verifiziert):** `karte_frische.compute_symbol_fp(source_text, file_id, syms, mode)` existiert, `mode="git"` reserviert (Z.238-250; fs-Modus = same-file-Callees + gelesene Modul-Konstanten) · Sidecar `scripts/karte_anker_fp.json` = `{"B": {"<pfad>::<symbol>": "<sha256>"}, "C": {...}}`, getrennt vom Kurator-Text in `karte_render.py::NODES` (Anti-Gaming-Voraussetzung erfüllt) · Einhänge-Punkt `welle_merge.py::_nachgezogen_gate` (Z.231; blocks-Liste + Override-Notice-Fluss fertig, neuer Check hängt sich mit `blocks.append` daneben) · Anker-Disziplin (claim_base-Vorfahr / Legacy-MB-Rückfall / fail-closed `anchor_missing`) fertig in `gate_vorflug.check_nachgezogen` (Z.554-578) — wiederverwendbar.
- **Fix-Skizze (Ebene B):** Neuer Check `gate_vorflug.check_karte_frisch(welle_id, branch, repo_root, claim_base_sha, anchor_legacy)` im Defekt-Listen-Vertrag von check_nachgezogen: (1) Anker-Range wie check_nachgezogen (Extraktion in geteilten Helfer prüfen — Ein-Werkzeug); (2) `git diff --name-only <range>` geschnitten mit den Sidecar-Anker-Dateien; (3) pro geändertem Anker-Symbol fp an claim_base vs. branch (`git show <sha>:<datei>` → compute_symbol_fp `mode="git"`); Symbol geändert + Sidecar-Abdruck an branch NICHT nachgesegnet → block; (4) Anti-Gaming: Abdruck an branch erneuert ∧ Kurator-Text (NODES-Eintrag) zwischen den Zuständen unverändert → block; (5) Verdrahtung in `_nachgezogen_gate` für JEDE Welle (nicht nur mit Bauplan-Claim), Override-Pfad unverändert (bestehende Notice). Fail-closed: rebaster Branch / fehlender claim_base_sha (neues Schema) → block mit Override-Pflicht.
- **Plan-Rev v2 (2026-07-02, nach Codex R1 KEIN-GO + Skeptiker NACHSCHÄRFEN):**
  1. **Zwei fp-Rollen sauber getrennt (Codex-Blocker 1):** (i) *Änderungs-Erkennung* = fp an claim_base vs. fp an branch, beidseits identische Normalisierung → intern konsistent, wird NIE mit dem Sidecar verglichen. (ii) *Nachgesegnet-Beweis* = fp an branch vs. Sidecar-Eintrag an branch → MUSS `--bless`-kompatibel sein (heute fs-Normalisierung). Kein Äpfel-Birnen-Vergleich mehr möglich.
  2. **Cross-file = Hans-Entscheid (Skeptiker-DRIFT-Punkt, kein stiller Schnitt):** **Option A (Spec-wörtlich, Skeptiker-Default):** `compute_symbol_fp` lernt statisch auflösbare Cross-file-Callees; `--bless` + Gate + W-ML-3-Prüfpfad stellen GEMEINSAM um, Sidecar versioniert + in dieser Welle neu gesegnet (Codex-Auflage 1b). **Option B (Spec-Diff):** Normalisierung bleibt fs/same-file, Cross-file wird per sichtbarem Spec-Diff an `BAUPLAN_Mechanik_Landkarte.md` Z.128/138/142 als benannte Restgrenze herausgenommen (+ Board-Info an Set-D). Machbarkeit/Kosten Option A → Codex R2.
  3. **Anker-Range-Helfer extrahieren** (Codex-Auflage 3): Vorfahr/Legacy-MB-Rückfall/fail-closed aus `check_nachgezogen` in geteilten Helfer, beide Checks nutzen ihn — keine Spiegelkopie. Legacy-Lesart festgeschrieben (Skeptiker Befund 5): Legacy-Lock ohne claim_base_sha → MB-Rückfall + info (wie heute); neues Schema ohne Anker → block.
  4. **Anti-Gaming präzisiert** (Codex-Auflage 4): Vergleich der normalisierten semantischen Node-Felder (`title`, `role`, `laien`, `anchors`, `schutz`) zwischen claim_base und branch — Layout-/Maschinenfelder zählen nicht. Ehrlich benannt: das ist ein *Unverändertheits-Block*, keine semantische Review (1-Zeichen-Kosmetik passiert das Tor).
  5. **Fehlerpfad-Matrix fail-closed** (Codex-Auflage 5, alle in Selftests): `git show`/Parse-Fehler am alten Zustand bei bestehendem Symbol → block · Symbol an branch tot → block · NEUES Symbol → pass nur wenn branch-fp berechenbar ∧ Sidecar trägt ihn ∧ kuratierter Node-Text neu/geändert · Sidecar/`karte_render.py` an branch nicht lesbar bei betroffenem erklärten Code → block mit Override.
  6. **Verdrahtung + Vorfilter** (Codex-Auflage 6): Check für JEDE Lock-Welle (Skeptiker: Board-Wortlaut „vor jedem Welle-Merge", keine Scope-Erweiterung) — auch der Kein-Bauplan-Zweig; billiger Vorfilter `git diff --name-only <range>` ∩ (Sidecar-Anker-Dateien ∪ Karten-Dateien), Git-Inhalte pro Datei/Zustand gecacht (nicht pro Symbol). Tests: Karten-Block · Override-Notice · Nicht-Bauplan-Welle mit erklärtem Code.
  7. **Spec-Nachzüge beim Bau** (Skeptiker Befunde 1+2, 2 Einzeiler an `BAUPLAN_Mechanik_Landkarte.md`): Ebene A Z.92 „Anti-Gaming-Audit" → „Gate-Block" angleichen (Board-Fassung ist härter) · Z.142-Klammer „(im Karten-Daten-Satz)" → „(Sidecar)" (Hans-Entscheidung A aus W-ML-3).
- **Codex R2 ✅ GO-mit-Auflagen (2026-07-02, Log `scratchpad/wml4_codex_r2_out.md`) — Bau-Checkliste:**
  1. Der heutige `mode="git"`-Stub darf NIE gegen den Sidecar verglichen werden (Nachgesegnet-Beweis immer bless-kompatible Normalisierung).
  2. **Option-A-Vorfilter dependency-aware:** geänderte Helfer-Datei A ohne eigenen Anker muss den Check der abhängigen Anker-Symbole trotzdem auslösen — Vorfilter um statisch aufgelöste Cross-file-Dependency-Dateien erweitern ODER bei repo-lokalen `.py`-Diffs konservativ alle Karten-fps prüfen.
  3. **Sidecar strikt versionieren:** heutiger Loader schluckt fehlend/kaputt als `{}` (karte_frische.py:365) — fürs Merge-Gate strikter Loader: Sidecar fehlt/kaputt/falsche fp-Version bei betroffenem Code = block, nie leeres Grün.
  4. **Cross-file-Resolver-Grenzen:** `ast.Import`/`ImportFrom` repo-lokal (absolute+relative), Alias-Auflösung (`from x import f as g`, `import x as m; m.f()`); `_called_names` (Z.186-200) reicht nicht (verliert Attribut-Basis). Keine Third-party/stdlib, kein dynamisches `getattr` (benannte Restgrenze).
  5. **Einhänge-Stelle:** `check_karte_frisch` NACH dem Klasse-Block, außerhalb des heutigen `else` (welle_merge.py:266-280) — läuft für jede Lock-Welle.
  6. **NODES-Lesung an Git-Zuständen:** `ast.parse` + `literal_eval` der Literal-Dicts (`_B_NODES`/`_C_NODES`/`_CARD_SYMS`, karte_render.py:56/232/405), NIE Import; Nicht-Literale → fail-closed.
  7. Aufwands-Einschätzung: Option A ≈ 2× Bau / 3× Risiko von B (Gate + bless + W-ML-3-Live-Pfad migrieren gemeinsam, Neu-Segnung).
- **Codex-Empfehlung: Option A** („der Helfer-A→Datei-B-Fall ist der Kernnutzen; B nur vertretbar, wenn Hans bewusst sagt: dieses Loch bleibt sichtbar offen") — deckt sich mit Skeptiker-Default.
- **HANS-ENTSCHEID 2026-07-02: Option A + Bau-Go erteilt.** Cross-file wird gebaut (spec-wörtlich); Bau folgt der 7-Punkte-Codex-Checkliste oben + Plan-Rev v2 Punkte 1-7 (inkl. Spec-Nachzüge an BAUPLAN_Mechanik_Landkarte).
- **Klasse 3 · Set-R-Selbstbau (sensible Zone Merge-Gate).**

</details>

**W-ML-5 — ✅ GEBAUT + auf main (2026-07-02):**
- **Was (Hans-Ebene):** Set-Rs eigener Veröffentlichungs-Weg (Datei-Transport) hat jetzt denselben Karten-Wächter wie das Merge-Tor aller anderen Sets. Wer erklärten Code transportiert, muss die Landkarte im SELBEN Transport mitliefern (Abdruck neu gesegnet + Erklär-Knoten angefasst) — sonst stoppt der Transport hart, bevor der Hauptordner angefasst wird. Ausnahme nur per `--gate-override '<Grund>'` mit quittier-pflichtiger Meldung an Set-D (nie still). Damit ist die Karten-Wache lückenlos: alle Sets A–F + Set-R selbst.
- **Gebaut (Ebene B):** `scripts/renovation_transport.py::_karte_gate` — direkte Wiederverwendung von `gate_vorflug.check_karte_frisch` (NULL Änderung am Check; Zustands-Paar main_tip → dangling Transport-Commit), eingehängt nach der B4-Prüfung vor dem Dry-Run-Exit (beide Modi). Alle 3 Codex-Pre-Auflagen umgesetzt (Crash→sauberer STOP · Notice-welle_id eindeutig pro Commit · sys.path-Import-Absicherung). Selftests K1–K4 (Drift→STOP+main unberührt · Override→eindeutige Notice · Code+Karte zusammen→durch · Doku-only→prüf-frei); Bestands-Suite (13 Tests) unverändert grün.
- **Beleg:** Codex Post-Bau **GO in Runde 1** (kein Umgehungspfad; Log `scratchpad/wml5_post_out.md`) + Auditor 🟢 (Hash `2ee2531836903acd`; 2 C-Beobachtungen: Dry-Run+Execute-Override erzeugt zwei Notices — fail-safe Richtung · K2 ohne Alt-Notice-Fixture — konstruktiv gedeckt). Erster Ernstfall = der eigene Deploy-Transport (lief durchs Gate).

<details><summary>W-ML-5 Pre-Welle-Akte (eingeklappt)</summary>

**W-ML-5 — Karte-Wächter für Set-Rs Transport-Weg (Phase: Pre-Welle, ab 2026-07-02):**
- **Was (Hans-Ebene):** Set-R veröffentlicht nicht über das normale Merge-Tor, sondern über den eigenen Datei-Transport — dort greift der neue W-ML-4-Karten-Wächter also nicht: Set-R könnte erklärten Code ändern und publizieren, ohne die Karte nachzuziehen. Diese Welle hängt denselben Wächter in den Transport-Weg ein — Set-R prüft sich damit selbst genauso hart wie alle anderen Sets. Quelle: Spec `plan/bauplaene/BAUPLAN_Mechanik_Landkarte.md` Ebene A W-ML-5 (Park-Trigger „W-ML-4 steht" erfüllt 2026-07-02).
- **Grounding (2026-07-02, IST-Code verifiziert):** `scripts/renovation_transport.py::cmd_transport` baut in Dry-Run UND Execute einen dangling Transport-Commit auf `main_tip` (`_build_commit`, Z.297) — die zwei Vergleichs-Zustände sind exakt `main_tip` (alt) und dieser Commit (neu); `git diff main_tip..commit` = genau die transportierten Dateien. `check_karte_frisch` nimmt beliebige commit-ish (rev-parse/merge-base/git show funktionieren auf dangling Commits im geteilten Object-Store) → **direkte Wiederverwendung, NULL Änderung am Check** (Ein-Werkzeug). Einhänge-Punkt: nach der B4-Untracked-Prüfung (Z.343), VOR dem Dry-Run-Exit (Z.345) — Verdikt sichtbar in beiden Modi, wie W-GV-2.
- **Fix-Skizze (Ebene B):** (1) In `cmd_transport` nach B4: `gate_vorflug.check_karte_frisch("set-r-transport", <commit-sha>, main_root, claim_base_sha=main_tip, anchor_legacy=False)` — fail-closed Import-Guard wie in `welle_merge._nachgezogen_gate`; blocks → `[STOP]` + exit 2 mit Ausweg-Meldung („karte_render/Sidecar mit in `--files` aufnehmen + Knoten-Text pflegen" — erzwingt zugleich den atomaren Transport von Code+Karte, Deploy-Skew-Zwilling). (2) Override `--gate-override '<Grund>'` mit derselben quittier-pflichtigen Notice an Set-D (`welle_locks.append_proposal`, fail-closed wie im Merge-Tor — nie still). (3) Selftests am bestehenden Fixture: Code-Drift ohne Segnung → STOP · mit Segnung+Text im selben Transport → durch · Doku-only → prüf-frei · Override → Notice · Notice-Schreibfehler → STOP. (4) Ehrliche Folge: auch Set-R selbst muss künftig Karten-Pflege im SELBEN Transport mitliefern (der heutige W-ML-4-Transport wäre in Runde 1 geblockt worden — genau das ist der Zweck).
- **Pre-Welle ✅ (2026-07-02): Codex GO-mit-Auflagen (Log `scratchpad/wml5_codex_out.md`) + Skeptiker BAUEN (0 Drift, Lesart geklärt).** Skeptiker-Lesart (am Konzept-Wortlaut): „Denselben Block" = NUR die Karten-Wache (`check_karte_frisch` + Override-Notice) — der Bauplan-Commit-Zwang (`check_nachgezogen`) gehört zu W-GV-2 und wäre für Set-R Scope-Erfindung. Zustands-Paar main_tip→Transport-Commit = präzise Übersetzung von „was ändert diese Publikation am Ziel" (enger als claim_base, keine Fremd-Drift-Fehlalarme). **Codex-Bau-Auflagen:** (1) Check-Aufruf wie im Merge-Tor in try/except kapseln — Runtime-Crash wird sauberer `[STOP]`/exit 2, nie Traceback (welle_merge-Muster Z.290-299); (2) Override-Notice-`welle_id` EINDEUTIG (`set-r-transport::<commit12>::karte-gate-override`) — `append_proposal` ersetzt sonst offene Notices gleicher (welle_id, target_set), eine alte unquittierte Set-D-Notice würde überschrieben; `kind` wird nicht persistiert → Sichtbarkeit in welle_id/substance; (3) VOR `import gate_vorflug` Set-Rs `scripts/` an sys.path-Position 0 (`_import_find_conflicts` kann vorher main_root in den Pfad legen — falsche Modul-Quelle). Bestätigt: dangling-Commit-Mechanik trägt (Temp-Index-Commit mit Parent main_tip, Diff = exakt die Transportmenge inkl. Löschungen, common-dir vorab erzwungen); Doku-only prüf-frei; Karten-Pflege-only-Transport blockt nicht.
- **Klasse 2 · Set-R-Selbstbau (sensible Zone: eigener Publish-Pfad + Gate-Mechanik) · Hans-Go 2026-07-02.**

</details>

**W-Gate-Ebene-Fix-1 — ✅ GEBAUT (2026-07-02, Commit `59b31fe0`):**
- **Was (Hans-Ebene):** Beide Claim-Tor-Fehler behoben. (1) Der Ordnungs-Prüfer versteht jetzt die zwei Etagen eines Bauplans — kein Fehlalarm mehr, wenn die Wellen-Nummern in beiden Etagen von vorn zählen; echte Unordnung wird weiter gemeldet. (2) Die drei Dokument-Tore am Wellen-Start schauen jetzt auf den Arbeitsstand des Sets (Worktree) statt auf den Hauptordner; fehlt das Dokument dort, stoppen sie hart statt heimlich auszuweichen.
- **Gebaut (Ebene B):** `scripts/hygiene_checks.py` check_11 Reihenfolge-Check gruppiert `(Stamm, Ebene-Label)` + pos-Sort innerhalb der Gruppe (Codex-Auflage 1; Doppel-Check + JSON-Vertrag unangetastet, Auflage 2) · `welle_claim_preflight.py` geteilter Resolver `_resolve_doc` + `doc_root=None`-Param an 5d/5g/5h inkl. `_initiative_docs`-/5d-Glob (Auflage 3), fail-closed ohne Main-Fallback (Auflage 4) · `scripts/welle_locks.py` cmd_claim reicht `doc_root=worktree_root` durch (Dry-Run + echt) + Deploy-Skew-Guard (Capability-Check `doc_root`, Codex-Post-Bau-Auflage — halber Deploy-Stand stoppt kontrolliert statt TypeError).
- **Beleg:** 9 neue check_11-Golden-Tests + Selftest-Block 19 (11 doc_root-Tests, Skeptiker-B4-Fixture) + Claim-Selftests 15o/p/q (Doc nur im Worktree + Main-Pfad-Claim → läuft; alter Code hätte geblockt) — alle 4 Suiten grün (hygiene/preflight/welle_locks/gate_vorflug). check_11-Diff vor/nach an beiden Roots: W-ML-Fehlalarm (Mechanik_Landkarte) weg, echte Brüche (NodeGraph) bleiben, Rest byte-identisch. Post-Bau Codex GO-mit-1-Auflage (Guard → eingebaut) + Auditor 🟢 (alle 5 Auflagen verifiziert).
- **Klasse 2 · Set-R-Selbstbau (sensible Zone Claim-Gate) · Owner-Wellen W-ML-1/2/3 brauchen den Override nicht mehr.**

<details><summary>Pre-Welle-Akte (Grounding + Auflagen, eingeklappt)</summary>

**W-Gate-Ebene-Fix-1 — Claim-Gate-Bugs (Phase: Pre-Welle, ab 2026-07-02):**
- **Was (Hans-Ebene):** Zwei Fehler machen die Claim-Tore unglaubwürdig — (1) ein Prüfer wirft **Fehlalarm bei jedem normalen Zwei-Ebenen-Bauplan** (er ignoriert die Ebenen-Grenzen, obwohl der Nachbar-Prüfer sie kennt), (2) die Tore **schauen auf den Hauptordner statt auf den Arbeitsstand des Sets** — wer sein Plan-Doc im eigenen Worktree verbessert, wird trotzdem geblockt. Folge (belegt): Set-D musste W-ML-1 per `--gate-override` an den eigenen Toren vorbeischleusen — Override wird Gewohnheit, das Tor wertlos. Quelle: Board-Vorschlag `W-Gate-Ebene-Fix-1` (Set-D, 2026-07-01), bestätigt + priorisiert von Hans 2026-07-02.
- **Grounding (2026-07-02, IST-Code verifiziert):**
  1. **check_11 Reihenfolge-Bruch:** `scripts/hygiene_checks.py` — Doppel-Check gruppiert `(wid, ebene_label)` (Z.468-470), aber der Reihenfolge-Check darunter wirft das Label weg (`welle_seq` Z.476) und sortiert übers ganze Doc (`by_stem` Z.486-494) → W-X-1/2 in Ebene A + nochmal in Ebene B ⇒ Folge [1,2,1,2] ⇒ falscher „Reihenfolge-Bruch". Claim-relevant: `gate_vorflug.check_sauber` REUSEt check_11 (Z.324) → Fehlalarm blockt den Claim.
  2. **Root-Inkonsistenz:** Sauber-Säule liest den **Worktree** (`welle_locks.py` Z.416 `scan_root=worktree_root`), aber 5d/5g/5h lesen via `gate_root=_code_root(main_root)` (Produktion = `G:/01_Agent`, Z.100-105) den **Hauptordner** → in-Worktree-Verbesserungen am Plan-Doc sind für Bauplan-/Vision-/Hans-Ebene-Tor unsichtbar. Betroffen ist auch das neue 5h (erbt das Muster von 5g).
- **Fix-Skizze (Ebene B, Codex-Vorlage):** (1) Reihenfolge-Check pro `(Stamm, Ebene-Label)` gruppieren — `welle_seq` behält das Label, `by_stem`-Key erweitert; Doppel-Check unangetastet; Golden-Test: Zwei-Ebenen-Fixture ohne Fehlalarm + echter Bruch innerhalb EINER Ebene wird weiter gefunden. (2) Doc-Auflösung der drei Tore auf den Welle-Wahrheits-Stand: neuer Param `doc_root` (Default = bisheriges Verhalten, CLI netto-null); `cmd_claim` reicht `worktree_root` durch; absolute `G:/01_Agent/...`-Claims via bestehendem Sauber-Pfad-Mapping (W-GV-3) in den Worktree gemappt — Ein-Werkzeug, kein zweiter Mapper. Semantik-Entscheid: Worktree = Wahrheit der Welle (wie Sauber-Säule); Fallback ohne Worktree-Kontext = heutiges Verhalten.
- **Codex Pre-Welle ✅ GO-mit-Auflagen (2026-07-02, Log `scratchpad/wgatefix_codex_out.md`) — Bau-Checkliste:**
  1. **check_11 zusätzlich nach `pos` sortieren** innerhalb jeder `(Stamm, Ebene)`-Gruppe — `welle_hits` sammelt nach Regex-Art (H2→H3→Klartext), NICHT nach Dokument-Position; ohne pos-Sort meldet der Fix bei gemischten H2/H3 weiter falsch. Tests: Zwei-Ebenen · echter Bruch in EINER Ebene · `ebene_label=None` · `H2-virt`/`H3-virt` · gemischte H2/H3 in echter Ebene (Semantik per Test festgelegt, keine stille Änderung).
  2. **JSON-Vertrag stabil:** `befund_typ`/`datei`/Schema unverändert — Konsumenten sind breiter als check_sauber (`--json`/`collect_hygiene`, Board summarisch, `doc_sweep_engine` klassifiziert `Reihenfolge-Bruch` inhaltlich). Testbeleg Pflicht.
  3. **`doc_root` bis in die Auflösung durchziehen:** nicht nur `open()`, auch `_initiative_docs`-/5d-Glob-Fallbacks (sonst bleibt Bug 2 im `--initiative`-Pfad bestehen). Korrekter Ort: `welle_claim_preflight.py` liegt im Repo-Root.
  4. **Fail-closed, KEIN Main-Fallback:** absolute `G:/01_Agent/...`-Claims gegen `doc_root` mappen; Datei fehlt im gesetzten `doc_root` → Block (Main-Fallback brächte den Root-Mix zurück — Sauber-Säule ist bereits fail-closed). Nur `doc_root=None` behält heutiges CLI-Verhalten.
  5. **Claim-Selftests (Dry-Run + echt):** Main-Doc schmutzig + Worktree-Doc sauber ⇒ 🟢 (Worktree gewinnt) · absoluter Main-Pfad-Claim wird gemappt und passiert · Frisch-Gate deckt Bug 2 NICHT (ahead-only erlaubt, Codex-Prüfung Kette bestätigt).
- **Beweis Fix 2 (Skeptiker B4):** Selftest-Fixture (a) Doc nur im Worktree verbessert → Tore grün; (b) ohne Worktree-Kontext → Befundliste identisch zu heute (Netto-Null-Golden).
- **Skeptiker ✅ BAUEN (2026-07-02):** Plan deckt den Board-Auftrag wörtlich; „Worktree = Wahrheit" ist durch Hans-Direktive gedeckt (`docs/rules/parallel_chat.md`: im Worktree arbeiten, `G:/01_Agent/...`-Pfade dorthin mappen) und ist Präzisions-Härtung, keine Lockerung — die echte Aufweichung ist der IST-Zustand (3 dokumentierte Override-Notices W-ML-1/2/3). 5h-Einbezug ist Pflicht aus „ein Invariant → ein Ort". Ein-Wellen-Schnitt konform (Board-Auftrag ist EINE Welle). 0 Drift-Funde.
- **Klasse 2 · Set-R-Selbstbau (sensible Zone Claim-Gate) · Pre-Welle komplett ✅ (Codex GO-m-A + Skeptiker BAUEN) — Hans-Go erteilt, gebaut (siehe ✅-Record oben).**

</details>

**W-ENF-1c — ✅ GEBAUT + scharf auf main (2026-07-01, Transport `89a1da33`):**
- **Befund (war):** Der W-ENF-2-Shell-Scanner war von `persona_write_block.py` (W-ENF-1b) gespiegelt; die Codex-R1–R4-Härtungen (Multiline · nested `cmd /c`/`powershell -Command` · PowerShell `-Name:Wert` · Aliase `sc/ac/clc` · `_depth`-Cap 25 · `timeout 5s`-Wrapper · `mkdir/md` · Archiv-Erzeugung · `export-csv/-clixml` · `irm`) steckten nur im `mainfolder`-Hook — der live Persona-Hook (schützt alle `prompts/*.md` in A–F) war die ältere, weichere Kopie. Drei Bypässe am alten Code belegt (`timeout 5s`, `tar -cf prompts/X.md`, `Set-Content -Path:prompts/X.md`).
- **Lösung (gebaut, Ein-Werkzeug):** gehärteter Scanner **einmal** in `scripts/hooks/_shell_write_scan.py` (Klasse `ShellWriteScan`, per Ziel-Prädikat parametrisiert: `is_file_target` .md-exakt / `is_path_target` Segment-breit — Codex-Auflage: kein Ein-Prädikat-Kollaps). `persona_write_block.py` + `mainfolder_write_block.py` = dünne Adapter (eigene `main()`/Failure-Policy). Persona erbt alle Härtungen automatisch.
- **Beleg:** mainfolder-Selbsttest 100% unverändert grün · persona 132 Fälle (war 109), 0 Fehler · Gegenprobe git HEAD: 6 Bypässe „DURCH" → zu · Live-Deny beide geschlossenen Bypässe zur Laufzeit geblockt. Pre-Welle ECC+Codex+Skeptiker GO; Post-Bau Codex GO-mit-1-Auflage (Import-Fail-open → behoben in beiden Adaptern: kaputtes Modul = exit 0) + Auditor 🟢. **Ein Invariant → ein Ort** erreicht: nächste Scanner-Härtung wirkt automatisch für beide Hooks.
- **Selbstbau (sensible Zone):** Set-R, in-place.

## W-ENF-1 — Persona-Schutz-Hook (Welle-1-Design — FINAL nach Pre-Welle 2026-06-26)

**Schritt 0 — Canary-Spike (Pflicht VOR dem echten Hook):** Ein **temporärer** PreToolUse-Hook mit matcher `Edit|Write` auf eine **Testdatei**, der bei synthetischem Edit/Write `exit 2` liefert. Beweist **empirisch**, dass ein `Edit|Write`-Hook in dieser Umgebung feuert + blockiert (Codex-Auflage: Doku sagt ja, aber im Repo ist nur der `Bash|PowerShell`-Hook erprobt — Analogie `scripts/hooks/check_secret_block.sh`). **Grün → echter Bau; rot → Schwenk** auf den erprobten `Bash|PowerShell`-Pfad oder den Claim-Engpass.
>
> **→ ✅ DURCHGEFÜHRT 2026-06-26: 🟢 GRÜN.** Temporärer `Edit|Write`-Hook auf eine Sentinel-Datei bewies **empirisch**: Live-Write mit `exit 2` geblockt, harmloser Write durch, **mid-session sofort aktiv** (kein Neustart nötig). Codex-Blocker 1 (Doku≠Beleg) erledigt; Canary restlos entfernt (kein git-Diff). Echter Hook jetzt baubar.

- **Was (echter Hook):** PreToolUse-Hook auf `Edit|Write`, der bei Ziel `prompts/*.md` objektiv misst: (a) Zeilen-Cut > 50 % gegen die Vorversion · (b) fehlender/zerstörter `---`-YAML-Header → **block**, sonst pass.
- **Heute:** der P0 „prompts/*.md nie in-place; >50 %-Cut oder fehlender `---`-YAML-Header = HARTER STOP" existiert **nur als Prosa** (CLAUDE.md) — greift real nicht.

**Design-Auflagen (Codex + Skeptiker):**
- **Edit rekonstruieren:** `Write` liefert `content` (ganze Datei) → direkt messbar. `Edit` liefert `old_string`/`new_string` → Ist-Datei lesen, Ersatz rechnen (`replace_all` beachten), Zielinhalt bauen. Nicht-rekonstruierbares Persona-Ziel → **nicht blind durchlassen**.
- **Vorversions-Quelle:** alte Arbeitskopie auf Platte vs. rekonstruierter neuer Inhalt. **Leerfall:** neue Persona ohne Vorgänger → NICHT wegen Cut blocken, aber YAML-Header prüfen.
- **Block-Mechanik:** `exit 2` (stderr) oder JSON `permissionDecision: "deny"` (strukturiert, bevorzugt — Reason für den Router).
- **Failure-Mode:** selektiv **fail-closed** für erkannte `prompts/*.md`-Ziele, fail-open/ignore für irrelevante Tools.
- **Override (Weiche c):** einheitlich mit dem Gate-Vorflug-Override (sichtbar + Log + quittier-pflichtig), **nicht** still per ENV; besser `ask` / explizite Hans-Bestätigung + protokollierter Grund. **P0-Klausel:** der Override protokolliert den harten Stop nur sichtbar, **weicht ihn NICHT auf**.
- **Getrennt vom Secret-Hook:** NICHT in `secret_read_block.py` mischen (dessen fail-open-Semantik ist anders) — eigener Persona-Hook, ggf. gemeinsamer dünner Dispatcher, aber getrennte Exit-/Failure-Policy.

**Reichweite (Weiche d, Hans 2026-06-26):** W-ENF-1 deckt **Edit/Write** ab (Haupt-Pfad). Der **Bash/PowerShell-Schreibpfad** (`sed -i`, `echo >`, `cp`, `mv`) bleibt eine **bewusst dokumentierte Lücke** → Folge-Welle **W-ENF-1b** (Codex: Loch groß, Aufwand moderat für offensichtliche Schreibbefehle, hart für beliebige Skripte mit internem `open()` — Letzteres bleibt akzeptierter Rest). **Nicht still weggelassen.**

- **Sensible Zone:** Hook = Set-R-Selbstbau, in-place, **explizite Hans-Edit-Anweisung** + Settings-Deny-Test nötig.
- **Eindampfen — GEPRÜFT 2026-06-30, bewusst NICHT eingedampft (Set-R-Befund, Hans bestätigt):** Die Backstop-Bedingung (beide Schreibkanäle hook-gedeckt) ist zwar erfüllt — **aber die Prämisse „Prosa-Kopie zum Kürzen" trägt bei dieser Regel nicht.** Drei Gründe: (1) Die P0-Regel ist in [`CLAUDE.md:12`](../../../CLAUDE.md) bereits **eine einzige Zeile** (~30 Token), kein aufgeblähter Block — es gibt fast nichts zu dämpfen. (2) Sie ist **keine Doppelung des Hooks, sondern eine andere Schicht**: Absicht (der Agent versucht die Zerstörung gar nicht erst) vs. Erzwingung (der Hook blockt, falls doch). „Ein Invariant → ein Ort" zielt auf redundante Prosa über mehrere Docs, nicht auf die Absichts-Schicht im Kernel. (3) Sie deckt den **dokumentierten Hook-Rest** ab — beliebige Skripte mit internem `open()` (W-ENF-1b-Lücke, „akzeptierter Rest") — wo sonst **keine** Sperre steht; dämpft man die Zeile ein, steht dieser Pfad nackt da. → **Kernel-Zeile bleibt.** Reaktivierbar nur, falls echte Doppel-Kopien in anderen *aktiven* Docs auftauchen (dann jene → Pointer, Kernel intakt). *(Lehre: „Eindampfen" war aus dem Konzept-Vision-Anker als Schablone an jede gehärtete Regel gekoppelt — pro Regel gegen die Ziel-Datei prüfen, nicht reflexhaft anwenden.)*

**→ ✅ BAU-ERGEBNIS (2026-06-27):** `scripts/hooks/persona_protect_block.{py,sh}` + Selbsttest `check_persona_block.sh` gebaut (Muster `secret_read_block`, aber **selektiv fail-CLOSED** für erkannte `prompts/*.md`-Ziele). Verdrahtet in `.claude/settings.json` (PreToolUse `Edit|Write`). **Codex GO nach 3 Runden** — R1 fand 2 echte Funde (Fail-Closed-Bruch bei unlesbarer Vorversion + Zeilen-only-Cut-Umgehung), beide gefixt (`_UNREADABLE`-Sentinel via Exception-Typ statt `os.path.exists`-Maskierung + zusätzlicher Zeichen-Cut). **24 Selbsttest-Fälle grün** + **Live-Deny-Matrix grün** (Edit+Write; Block bei Header-Zerstörung UND >50%-Cut; durchgelassen bei Leerfall + harmlosem Edit; mid-session, kein Neustart). Block-Kanal: `exit 2`+Grund (Canary-bewiesen) plus JSON-`deny`-stdout. Override bewusst KEINER (Hans: erstmal hart).

## Owner-Split

- **Set-R:** alle Gate-/Hook-Mechanik (Topf 1 + 2). Sensible Zonen (Hooks/Integrity/Permissions) = Selbstbau.
- **Set-D:** die Reste, die Set-Ds Revier berühren — **Owner-Hand-Spalte abschalten** (sobald owner_sync die Quelle ist) · **Initiative-Inventur** (Cockpit-Ansicht, kein Enforcement). Als Empfehlung/Handoff, nicht Set-R-Bau.

## Pre-Welle-Gate (vor W-ENF-1-Bau, Pflicht)

**Vorab-Pflicht (Freshness-Abgleich, NEU 2026-06-25):** Vor der Pre-Welle die Topf-1/Topf-2-Listen gegen den IST-Stand abgleichen — SYS-GATE-HARD-01 (✅ Phase 1/1c/2a/2b: Claim-Tore 5d/5g + Brief-Tore in `brief_preflight.py`) und der Gate-Vorflug (✅ W-GV-0..3: Claim-/Merge-Gate) haben bereits gebaut, was hier **nicht doppelt** geplant werden darf (insb. Topf-2 „Brief-vor-Dispatch"). Sonst „zurückgestellte-Welle-überschätzt-Scope"-Muster.

**Codex** (Code-Pfad: Hook-Mechanik, Vorversions-Vergleich, Exit-Code-Vertrag, kein Block-Bypass, Leerfall) **+ Skeptiker** (ist der Topf-1-Schnitt konzept-treu? tastet er Topf 3 an? reitet die Härte auf einem Engpass statt neue Zeremonie? — und: ist nach dem Freshness-Abgleich oben wirklich nichts doppelt?) → Synthese an Hans → Go. Anti-Echo-Disziplin.

## Pre-Welle-Ergebnis (2026-06-26 — Codex + Skeptiker + Claude-Code-Guide, konvergent)

**Verdikt (Pre-Welle): W-ENF-1 baubar mit Auflagen — erster Schritt ist ein Canary-Spike, nicht der fertige Hook.** *(→ inzwischen erledigt: Canary 🟢 2026-06-26, Hook gebaut + Codex-GO + live 2026-06-27 — s. Status oben.)*

- **Claude-Code-Guide (Doku-Beleg):** `Edit|Write`-PreToolUse-Hooks werden offiziell unterstützt, feuern vor dem Schreiben, blocken via `exit 2` / JSON-`deny`; `tool_input` liefert `file_path` + `content`/`old_string`+`new_string`.
- **Codex (Code-Pfad — NO-GO bis Verifikation, 3 Blocker):** (1) Canary muss EMPIRISCH beweisen, dass der Hook in DIESER Umgebung feuert (Doku ≠ Beleg); (2) Bash/PowerShell-Schreibpfad mitabdecken oder ehrlich als Lücke markieren; (3) Override/Failure-Vertrag selektiv-fail-closed, nicht still umgehbar. Punkte 2/3/5/6 = GO-mit-Auflage (in der W-ENF-1-Karte verarbeitet). Punkt 7: „Integrity warn→block" ist Fehl-Formulierung (kein Hook existent).
- **Skeptiker (Konzept-Treue — bauen mit Auflagen):** Schnitt konzept-treu, Topf 3 unangetastet; Integrity-Kandidat umetikettieren (s. Topf-1 #3); DOCGUARD-W1 Gate/Aufräum-Wie trennen (#7); main-Sync-Zeile ergänzt (#8); Override mit P0-Klausel.
- **Roh-Log Codex:** `scratchpad/codex_wenf1_out3.txt` · Skeptiker-/Guide-Befund im Chat-Verlauf 2026-06-26.

## Was NICHT (Grenzen)

- **Topf 3 bleibt weich** — ein Gate, das ein Geschmacks-Urteil erzwingt, ist ein Fehlbau (Konzept §6).
- **Kein Big-Bang** — eine Regel nach der anderen, jede mit ihrem Eindampfen; das Dach darf nicht selbst zur Roadmap/Ritual-Schicht werden (Reno-Plan §11 Meta-Reissleine).
- **Ausgelassen:** WR-/Plugin-/MCP-Strang (Konzept §7, Hans-Direktive).

## Pre-Welle-Entscheidungen (Hans 2026-06-26 — abgeschlossen)

1. **Welle-Reihenfolge:** ✅ Persona-Schutz zuerst — **mit Canary-Spike als Schritt 0** (s. W-ENF-1-Karte).
2. **idee-capture:** ✅ in SYS-ENF-01 als **Topf-2-Quittungs-Gate** (kein eigener Strang — Konzept §7 „kein Parallel-Strang").
3. **Override-Mechanik:** ✅ einheitlich mit Gate-Vorflug-Override, **nicht** still per ENV umgehbar, P0-Stop nur sichtbar-quittiert (s. W-ENF-1-Auflagen).
4. **Reichweite (NEU aus Pre-Welle):** ✅ Edit/Write zuerst, Bash-Schreibpfad = dokumentierte Lücke + Folge-Welle **W-ENF-1b**.
5. ~~SYS-GATE-HARD-01-Verhältnis~~ — aufgelöst: SYS-ENF-01 ist **Nachfolger** der ✅ gebauten SYS-GATE-HARD-01, kein Falten.

## Berührte Dateien (Etappe A, 2026-08-04)

Topf-2-Quittungs-Gates. Zehn Dateien im Bauplan genannt, Aenderungsabsicht nicht von Beleg unterscheidbar ohne Durchgang.

<!-- reno:dateien -->
?
<!-- /reno:dateien -->
