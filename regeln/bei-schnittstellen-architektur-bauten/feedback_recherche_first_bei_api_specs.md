---
name: Recherche-First bei externen API-Specs
description: Bei jedem Mapping/Adapter/Constraint-Bau gegen externe API erst offizielle Doku per WebFetch oder WebSearch konsultieren bevor Brief rausgeht. Annahmen über akzeptierte Werte/Formate sind die häufigste Pflaster-Quelle.
type: feedback
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P1
maschinell geprüft: ""
---

Bei jedem Bau der gegen externe API-Werte/Strings/Formate arbeitet (image_size, aspect_ratio, Modell-Namen, Endpoint-Konventionen, Header-Format etc.): **vor dem Subagent-Brief** offizielle Provider-Doku abrufen via WebFetch oder WebSearch. Annahmen aus Bestand-Code, Memory-Erinnerung oder Analogie zu ähnlichen Providern sind unzuverlässig.

**How to apply:**
- Vor jedem Mapping/Adapter/Constraint-Bau: **WebFetch der offiziellen Provider-Doku** (`ai.google.dev`, `fal.ai/docs` etc.; Erste-Hand-Quellen je Anbieter unten)
- Bei widersprüchlichen Quellen: weiter recherchieren bis eindeutig — kein educated guess
- **WebFetch > WebSearch** — Zielsicheres Lesen der Doku-Seite ist klarer als Suchergebnis-Synthese
- „Das war früher mal so" / „ähnliche Provider machen es so" / „Bestand-Code zeigt …" sind KEINE gültigen Quellen für externe API-Specs

**Erste-Hand-Quelle Pflicht:**
- Kling → `kling.ai` direkt. NICHT Atlas-Cloud, NICHT Magnific-Mirror, NICHT fal.ai-Mirror als Doku-Ersatz für Kling-direkt
- OpenAI → `platform.openai.com`. Nicht Wrapper-SDK-READMEs
- Anthropic → `docs.anthropic.com`
- Google AI → `ai.google.dev`
- fal.ai (eigene Provider-Schicht) → `fal.ai/models/...`
- DaVinci → BlackmagicDesign offizielle PDF/SDK
- Drittseiten (Atlas-Cloud, Segmind, Novita, AIMLAPI, LetzAI-Blogs, Reddit, GitHub-Wrapper-Repos) sind VERBOTEN als Doku-Ersatz — sie liefern Mirror-Felder die der echten API nicht entsprechen

**Bot-Block ist Stop, kein Mirror-Ausweich:**
- Bei HTTP 446 / Cloudflare-Wall / JS-Wall / Login-Wall: Recherche-Ergebnis ist „Quelle nicht erreichbar"
- Subagent meldet das wörtlich, schlägt KEINEN Mirror als Ersatz vor
- Router legt die Handgriff-Zeile ab (`halte_tafel.py handgriff`, Kern `AGENTS.md:28`): Hans liefert die manuelle Browser-Kopie nach `docs/referenz/REFERENZ_<system>_official_api_doc.md`; die Sitzung arbeitet an allem weiter, was nicht daran hängt
- Erst nach Doku-Lieferung: Konzept-Skizze + Bau-Plan
- **Kein Mirror-Ausweich. Kein Wrapper-SDK-README als Schema-Quelle. Niemals.**

**Mindestens 1, empfohlen 2 parallele Recherche-Subagents:**
- Router recherchiert nicht selbst — Recherche immer an Subagent delegieren
- Bei komplexen APIs zwei parallele Subagents (z.B. einer pro Endpoint-Familie)
- Beide bekommen die Erste-Hand-URL als bindenden Auftrag mit Mirror-Verbot
- Cross-Check der Berichte vor Konzept-Skizze

**Trigger-Pattern erkennen:**
- „Welche Werte akzeptiert API X für Feld Y?"
- „Wie heißt das Modell bei Provider Z?"
- „Welche Aspect-Ratios sind bei … erlaubt?"
- „Welcher Endpoint-Pfad / welcher Header / welches Body-Schema?"

→ All das sind externe API-Specs → Recherche-First Pflicht.

**HART FESTGESETZT — Code INKL. jeder Fähigkeits-Tabelle kann FALSCH sein; die API-Doc ist die EINZIGE Wahrheit über Modell-Fähigkeiten:**
- „Was kann Modell X pro Provider" kommt **immer** aus den offiziellen API-Docs — **nie** aus dem, was im Code steht. Auch eine Fähigkeits-Tabelle (Modellkarte) ist Code und **kann falsch sein**. Grundannahme: was du im Code/in der Karte findest, ist eine **Hypothese**, kein Fakt, bis die Doc es bestätigt.
- **Bei Code-vs-Code-Widerspruch** (alter Hardcode sagt „kann", Karte sagt „kann nicht" — oder umgekehrt): NIEMALS per Bauch/Analogie/„welcher sieht richtiger aus" einen Sieger küren. **Die API-Doc entscheidet.** Die Karte gegen die Doc belegen, nie die Doc gegen die Karte oder gegen den Bestand-Code.
- **Vor jedem Umzug von Hardcode in eine zentrale Fähigkeits-Tabelle (Karte)** jede sichtbare Fähigkeits-Änderung (alt≠neu) gegen die Doc prüfen: ist es ein **Karten-Fehler** (→ Karte an der Doc korrigieren, DANN umziehen) oder war der **Hardcode falsch** (→ bewusster, an Hans angekündigter Bugfix)? **Nie stillschweigend eine Fähigkeit wegnehmen, nur weil „die Karte es so sagt"** — die Karte ist erst Wahrheit, wenn sie doc-belegt ist.
- Reihenfolge dieser Prüfung ist read-only + doc-first: erst Doc-Späher (`ks-recon-api`) → Widerspruch belegt aufgelöst → dann erst Bau-Plan. Verwandt: [[feedback_eigene_erklaerung_ist_hypothese]].

**Erste-Hand gilt auch für SCHON GELIEFERTE Docs + Code-Verifikation:**
- Wenn die Doku schon als Datei im Repo liegt (Hans hat sie geliefert, Ablage `docs/referenz/REFERENZ_<system>_official_api_doc.md`): **die Datei selbst lesen**, niemals eine zusammengefasste Behauptung aus MEMO/INVENTUR/BEFUND/Compact-Summary als API-Fakt übernehmen. Downstream-Zusammenfassungen driften. Auch die Datei im Repo belegt nur den Stand ihres Abrufdatums: Vor einer Vertrags-Aussage das Abrufdatum nennen und die Aussage live gegenprüfen lassen, wenn der Stand nicht frisch ist (Späher `ks-recon-api`: lokal → live-Doku → Diff + Frische, `.opencode/agent/ks-recon-api.md:29-31`).
- Die **„Wichtig für KS"-Notizen am Ende solcher API-Docs sind Snapshots vom Erstell-Zeitpunkt** — können längst geheilt ODER noch offen sein. NIE als aktuellen Befund übernehmen ohne Code-Read.
- **Code-Verifikation:** Ein sauberer `Read` des Funktions-Körpers schlägt Schlüsse aus Treffer-Schnipseln mehrerer greps.

**API-Doku-Autorität: vollständig über Lese-Subs lesen:**
- **Die API-Docs sind die Autorität. Vollständig lesen — über Lesesubs (read-only Subagents) — statt aus grep-Schnipseln zu raten.** Jede Aussage über API-Verhalten mit `doc:zeile` belegen; wo die Doku schweigt, das sagen und NICHT extrapolieren (offene Punkte als „DOC SCHWEIGT" markieren). Fixes strikt nach dokumentiertem Vertrag bauen.
- **How to apply:** Bei jedem Bug/Feature an einer externen API: ZUERST den vollständigen relevanten Doc-Satz über einen read-only Lesesub grundieren (Fähigkeits-Matrix + Limits + was server-seitig validiert wird), Ergebnis mit `doc:zeile` belegt — DANN Bauplan/Pre-Welle. Nie „System-Binary installieren / heuristisch nachbauen" vorschlagen, wenn der stabile Weg im dokumentierten Vertrag steht.

**Herkunft (Entscheidung mit Begründung, 2026-04-30):**
- Erste-Hand-Quelle Pflicht (verschärft 2026-04-30_c)
- Bot-Block ist Stop, kein Mirror-Ausweich (neu 2026-04-30_c)
- Mindestens 1, empfohlen 2 parallele Recherche-Subagents (neu 2026-04-30_c)
- Verschärfung 2026-06-01 (Set-C, Seedance-Wiederholungsfehler)
- Hans-Direktive 2026-07-03 (API-Doku-Autorität)
- Verschärfung 2026-07-17 (Hans, mehrfach gesagt — HART FESTGESETZT)
- Nachzug 2026-09-09 (claude-ext-Übernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_api_docs_autoritaet_lesesubs`)
Alter Wortlaut des Ablageorts (W6-E3b 2026-11-30; ⚠ Ermessen: der Ordner `01_Agent/refs/` gibt es in diesem Repo nicht, Dauerwissen liegt nach `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` in `docs/referenz/`): „Router fragt Hans nach manueller Browser-Kopie nach `01_Agent/refs/<system>_official_api_doc.md`“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „`docs.kie.ai`, `runwayml.com/docs`, `elevenlabs.io/docs`, `suno.com/docs`“ (Anbieter-Adressen ohne Bezug im Repo, Beispiele der Liste, Ausnahme (c)) · „[[feedback_modellkarte_einzige_faehigkeits_quelle]] · [[feedback_kartenwerte_doppelt_belegt]]“ (Verweise auf archivierte Regeln unter `regeln/_archive/`, Ausnahme (c)) · „Modellkarte (`video_capabilities.py`)“ (die Datei gibt es im Repo nicht; jetzt „Fähigkeits-Tabelle (Modellkarte)“, Ausnahme (c)) · „`refs/`“ (der Ordner gibt es im Repo nicht; Ablage jetzt `docs/referenz/`, Ausnahme (c)) · Beschriftung „Hans-Direktive:“ vor „Die API-Docs sind die Autorität.“ (Hans-Etikett, Datum steht in der Liste oben; Ausnahme (a)).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:28` (Handgriff-Zeile statt Frage an Hans), alter Wortlaut: „Router fragt Hans nach manueller Browser-Kopie nach `docs/referenz/REFERENZ_<system>_official_api_doc.md`“.
Abgelöst am 2026-12-01, Grund: widerspricht `regeln/bei-werkzeug-shell-und-git-nutzung/feedback_parallel_tool_calls.md` (Bash-Cross-Checks in eine Message) und ist nicht belegt, alter Wortlaut: „**Code-Verifikation per Read/Grep-Tool, nicht per bash-grep im Mehrfach-Bündel.** Parallele bash-greps canceln sich/liefern Teilausgaben → falsche Schlüsse. Ein sauberer `Read` des Funktions-Körpers schlägt zehn flaky greps.“
Zusatz am 2026-12-02 (W8), Grund: `.opencode/agent/ks-recon-api.md:29-31` prüft den lokalen Stand gegen die Live-Doku mit Diff und Frische-Flag („lokal veraltet / deckungsgleich“); die Überschrift „die API-Doc ist die EINZIGE Wahrheit“ sagt das nicht, eine im Repo liegende Doku-Datei ist ein Snapshot (:57 derselben Datei nennt das für die Notizen)
