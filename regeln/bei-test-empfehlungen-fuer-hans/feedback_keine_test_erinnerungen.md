---
name: Keine Test-Erinnerungen, kein „erst testen vor weiterbauen"
description: Hans testet nach einem Bau selbst, wann und was er will. Eine kurze konkrete Test-Empfehlung direkt nach Bau reicht. KEINE Test-Status-Sektionen am Session-Start, am Session-Ende, im Briefing, im Plan-Doc oder zwischendurch. Es gibt KEINE Regel „erst testen vor weiterbauen". Wenn Hans nicht testet, hat das seine Gründe und braucht keine Erinnerung.
type: feedback
lagen:
  - Bei Test-Empfehlungen für Hans
bindung: P2
maschinell geprüft: ""
---

Direkt nach jedem Bau steht eine kurze, konkrete Test-Empfehlung — mehr nicht: keine Test-Status-Sektionen am Session-Start, am Session-Ende, im Briefing, im Plan-Doc oder zwischendurch, und es gibt keine Regel 'erst testen vor weiterbauen'.

**How to apply:**
- **Direkt nach jedem Bau:** Eine kurze konkrete Test-Empfehlung (1-2 Sätze, was wo testen). Beispiel: „Starte `python scripts/regeln_index.py check` — er sollte 0 Befunde melden." Mehr nicht.
- **Im Issue-Stand und PR-Text:** Wenn Bau dokumentiert wird, kein zusätzlicher „Live-Test-Block ausstehend"-Block. Status 🟢 = gebaut, fertig.
- **In der Wellen-Tabelle des Hauptplans / Prioritätenliste:** KEIN Eintrag „Live-Test Block X (Y Wellen)" als Prio-Item.

**Es gibt KEINE Regel „erst testen vor weiterbauen":**
- Hans entscheidet selbst was wann gebaut wird. Gestapelte ungetestete Bauten sind kein Halt: die Halte-Liste im Kern (`AGENTS.md`, P0 „Go nur am echten Halt“) nennt sie nicht.
- Router weist NICHT auf „Vorgänger noch nicht getestet" hin.

**Was bleibt (interne Qualitätssicherung, Hans merkt davon nichts wenn alles grün):**
- Vollverifikation — ein Helfer lässt alle technisch möglichen Tests laufen, bevor die Bau-Welle übergeben wird; der Router orchestriert und führt sie nicht selbst aus (Kern „Der Router erzeugt nichts“). Das ist Qualitätssicherung im Hintergrund, kein Test-Hinweis an Hans.
- Audit nach Code-Bau (Kern „Prozess-Gates“, `AGENTS.md:90`; Prüfweg `WFB-AUDIT-02`) — intern.

**Mess-Stab:** Wenn Router formuliert „Live-Test ausstehend" / „Block 🟢 deploy-bereit, Test-Punkte siehe..." / „bevor du testest, beachte..." → STOP, das ist eine Erinnerung die Hans nicht will. Stattdessen: einfach den Bau dokumentieren, Hans testet wenn er will.

**Live-Test-Rückblicke:** Auch Live-Test-RÜCKBLICKE NICHT in Issue-Stand, PR-Text oder Plan-Doc dokumentieren. „Live-Test 17:11-17:16 zeigte..." / „Live-Test-Auflagen für Hans" / „Live-Retest-Erwartung" Sektionen verstopfen die Doku. Hans macht Live-Tests stichprobenartig — Vermerke bleiben sonst hängen und werden zur Last. Was bleibt:
- Welle-Substanz im Issue-Stand und PR-Text (Was geändert, Audit-Stand) ✓
- Folge-Wellen die aus Live-Test-Befunden entstehen — als WELLE dokumentieren, nicht als Live-Test-Erinnerung („Welle 2 entstand aus einem Drift-Befund" statt „Live-Test 17:11 zeigte Drift")
- Codex-Auflagen / Open-Risks im Plan-Doc der Initiative (`docs/vorhaben/<bereich>/<nr>-<name>/`) — dort OK, ist Plan-Material
- Live-Test-Auflagen NICHT im Issue-Stand oder PR-Text, NICHT in der Wellen-Tabelle des Hauptplans, NICHT als „Bereit für Hans-Live-Retest"-Vermerk

**Mess-Stab (Phrasen):** Phrase „Bereit für Hans-Live-Test" / „Live-Retest-Erwartung" / „Live-Test zeigte" in Issue-Stand, PR-Text oder Plan-Doc = Memory-Verstoß.

**Test-Drift:** Obsolete Tests sind nicht Bau-Wurzel-Konsistenz-Prüfung. Wenn ein Test durch Bau-Drift kaputt geht (z.B. hard-codierte Versionsnummer, die in mehreren Wellen mit-gebumpt werden müsste), gilt:

- **Test ist obsolet** (testet alte Version, ist nie mit-gebumpt worden, prüft entferntes Feature) → **streichen** (Löschung: Löschungs-Tor des Kerns beachten; Abmeldung per Commit-Trailer `Test-entfernt:`, `docs/tech/scripts/15_ci_skripte_des_github_testlaufs.md`)
- **Test ist live-aktiv** (prüft aktuelles Verhalten, nur Mock/Filename hängt an Version) → **Mock-Update** zur neuen Version, nicht streichen
- **Test bricht durch Bau aber unklar** → parken nur mit Park-Artefakt (`AGENTS.md:48`), Router entscheidet später

Diese Regel meint Test-*Erinnerungen* an Hans, nicht die Tests des Systems: Wann ein roter Test die Landung oder das Mergen anhält (Vortest, Warteschlange, Notweg, Doku-Ausnahme), steht samt Belegen allein in `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase LANDUNG, Schritt 3. Ein durch den Bau gebrochener Test wird vor dem Landen behoben (Kern „Keine Pflaster, niemals still“, `AGENTS.md:66`); obsolete oder unklare Tests folgen der Test-Drift-Behandlung unten.

**Default-Aktion bei Test-Drift im Welle-Bau:**
1. Test-Sub klassifiziert (obsolet / live / unklar)
2. Default A (Mock-Update) wenn live-aktiv mit minimalem Edit
3. Default C (Streichung) wenn obsolet seit Vor-Welle
4. Parken mit Park-Artefakt (`AGENTS.md:48`) wenn unklar; ein roter Test hält die Landung trotzdem an, bis er behoben oder nach Test-Drift behandelt ist

**Keine Test-Erinnerung als Halt:** Nach Audit-🟢 geht die Welle ins Landen (der Vortest am PR bleibt, siehe oben); die Test-Abfolge für Hans wird **einmal** im Welle-Abschluss-Output vorgelegt — kein Halten wegen einer Test-Erinnerung, kein Resume-Gate, kein Test-Marker im Issue-Stand oder Briefing.

**Herkunft (Entscheidung mit Begründung, 2026-05-07):**
**Erweiterung 2026-05-07 (Hans-Direktive):**
**Erweiterung 2026-05-16 (Hans-Direktive Welle-Dy.5):**
Hans-Wortlaut 2026-05-16: „Test sind obsolet, wenn sie nicht mehr genutzt werden. Diese sind generell nicht zu berücksichtigen beim Bau ... Option C, wenn der Test alt ist und nicht mehr gebraucht wird."
**Status `live-test-pending` abgeschafft (W-Disz-NoTestBlock-1, 2026-06-16):**
- Frühere CLAUDE.md-Klausel (damals CLAUDE.md, heute AGENTS.md) „Code wird nie auf ungetesteter Basis weitergebaut" ist gestrichen.
Vorher-Wortlaut der überholten Wege (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): Beschreibung und Regelsatz „im Briefing, im Fahrplan oder zwischendurch“ · „**Im PROT:** Wenn Bau dokumentiert wird“ · „**In der Schnellreferenz / Prioritätenliste:**“ · „NICHT in PROT/Fahrplan dokumentieren“ · „Welle-Substanz im PROT (Was geändert, Audit-Stand)“ · „NICHT in PROT, NICHT in Fahrplan-Schnellreferenz,“ · „in PROT oder Fahrplan = Memory-Verstoß“ · „Status wandert ins PROT“ · „kein Test-Marker in Lock/PROT/Briefing“

Vorher-Wortlaut (W6-E3b 2026-11-30): Der Zusatz „(Hans-Direktive Option C)“ hinter „→ **streichen**“ im Absatz „Test-Drift“ (Hans-Wortlaut 2026-05-16 oben). Die Beschreibung des abgeschafften Status `live-test-pending` (abgelöster Zustand, im Repo ohne Treffer in `scripts/` und `AGENTS.md`): „(Welle bleibt nach Audit-🟢 offen „auf Test wartend", Lock + Branch hängen, Status wandert in den Issue-Stand und wird am Session-Start nachgeplappert)“. Alter Wortlaut der Vollverifikations-Zeile (Router-eigener Weg, abgelöst durch „Der Router erzeugt nichts“): „Archiv-Abschnitt 9.3 (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`) Router-Sandbox-Vollverifikation — Router macht in Sandbox alle technisch möglichen Tests bevor Bau-Welle als deploy-bereit übergeben wird.“ mit der Überschrift „Was bleibt (Router-interne Disziplin, Hans merkt davon nichts wenn alles grün):“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Beispiel „Teste mit Klick auf Charakter X im Casting-Tab — Hero-Shot sollte ohne Halluzination kommen.“ (Produkt-Stoff, jetzt ein Bau-System-Beispiel, Ausnahme (c)) · „Archiv-Lehre 11c Vite-Build statt esbuild — Build-Verifikation, intern.“ (Vite/esbuild gibt es im Repo nicht, Ausnahme (c)) · „Persona-Drift“ und „Persona-Version“ in den Beispielen (Ausnahme (c)) · „`temp_reports/`“ (Ordner gibt es nicht, jetzt `docs/vorhaben/<bereich>/<nr>-<name>/`, Ausnahme (c)) · Beschriftungen „Mess-Stab verschärft“ (Ausnahme (a)) · „Park-Cleanup-Stapel“/„Park-Eskalation“ (jetzt mit Park-Artefakt nach Kern, Ausnahme (e)).
Abgelöst am 2026-12-01, Grund: Der Status `live-test-pending`, die Status-Whitelist `bau-läuft`/`audit-läuft`, „Merge + Archiv + Lock-Release“ und ein Lock-Marker kommen in `scripts/`, `AGENTS.md` und `docs/tech` nicht vor (Status steht nur am Issue, Kern „Ticket-Sitzung“, `AGENTS.md:105`); alter Wortlaut: „**Status `live-test-pending` abgeschafft:** … Den vollwertigen Wellen-Status `live-test-pending` gibt es nicht mehr. … (Merge + Archiv + Lock-Release) … kein Test-Marker in Lock/Issue-Stand/Briefing. Status-Whitelist ist seither nur noch `bau-läuft` · `audit-läuft`.“
Abgelöst am 2026-12-01 (Audit R1 E2 S5–8), Grund: ein roter Vortest `ks-vortest` am PR oder in der Merge-Warteschlange blockiert das Mergen (`scripts/ticket_sitzung.py:2760-2767`, `docs/tech/SCRIPTS.md:119`); die erste Fassung dieser Nachbesserung nannte einen „Pflicht-Testlauf“ beim Landen, den es im Bau-System lokal nicht mehr gibt (Audit R2); alter Wortlaut: „Tests sind NICHT Welle-Blocker. Wenn Test-Suite durch Welle-Bau kaputt geht, ist das Hans-Cleanup-Material, nicht Welle-Stop.“ · „**Tests blockieren nie eine Welle:** Nach Audit-🟢 finalisiert die Welle **direkt**; …“
Zusatz (Audit R1): „4. … — nicht Welle blockieren“ (Schritt 4 der Default-Aktion bei Test-Drift) ersetzt, gleicher Grund.
Ersetzt im Regelteil (Audit E2 Abschluss, 2026-12-01, Ausnahme (e)): eigene Ablauf-Beschreibung (mit `scripts/ticket_sitzung.py:2760-2767`, `docs/tech/SCRIPTS.md:119`, `.github/workflows/ks-tests-pc.yml:60`) durch den Zeiger auf die Landungs-Regel, die die Belege trägt.
Ersetzt im Regelteil (Abschluss R2, 2026-12-01, Ausnahme (e)): eigene Aussage über `ks-vortest`, `ks-notweg` und `KS_VORTEST=aus` (Notweg greift auch bei fehlender Variable) durch den bloßen Zeiger auf die Landungs-Regel.
Abgelöst am 2026-12-02 (W8), Grund: Selbstwiderspruch (F6): die description sagte „testet automatisch direkt nach jedem Bau“, der Regelteil sagt „Hans macht Live-Tests stichprobenartig“ (:28) und „Gestapelte ungetestete Bauten sind OK“ (:19); alter Wortlaut: „Hans testet automatisch direkt nach jedem Bau.“
Abgelöst am 2026-12-02 (W8), Grund: F3: der Archiv-Verweis stand im Regelteil als Ursprungshinweis; der Ursprung gehört in den Herkunfts-Block (Archiv als Ort, nicht Handlungsquelle), die Handlung hängt nicht am Archiv (`test -e regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md` OK); alter Wortlaut: „Vollverifikation (früher Archiv-Abschnitt 9.3 „Router-Sandbox-Vollverifikation“, `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`) — ein Helfer lässt alle technisch möglichen Tests laufen, bevor die Bau-Welle übergeben wird; der Router orchestriert und führt sie nicht selbst aus (Kern „Der Router erzeugt nichts“).“
Abgelöst am 2026-12-02 (W8), Grund: F2: „Klasse 3-4“ stimmt nicht mit den Bauklassen (`regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:28,37,46,55,64`: Auditor nach dem Bau in Klasse 0 bis 3, Pflicht in Klasse 4) und nicht mit dem Kern (`AGENTS.md:90`: Audit nach Code-Bau); der Prüfweg ist `WFB-AUDIT-02` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17`); alter Wortlaut: „Auditor-Pflicht-Checks bei Klasse 3-4 — intern.“
