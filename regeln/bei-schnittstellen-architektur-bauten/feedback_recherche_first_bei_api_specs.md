---
name: Recherche-First bei externen API-Specs
description: "[P2] Bei einem Mapping/Adapter/Constraint-Bau gegen externe API im Regelfall die offizielle Doku vor dem Brief konsultieren, damit keine Annahme zur Pflaster-Quelle wird."
type: feedback
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P2
maschinell geprüft: ""
---

Bei einem Bau, der gegen externe API-Werte/Strings/Formate arbeitet (image_size, aspect_ratio, Modell-Namen, Endpoint-Konventionen, Header-Format etc.): Damit der Brief auf dem echten Vertrag steht, wird im Regelfall **vor dem Subagent-Brief** die offizielle Provider-Doku per WebFetch oder WebSearch abgerufen. Annahmen aus Bestand-Code, Memory-Erinnerung oder Analogie zu ähnlichen Providern sind unzuverlässig.

**How to apply:**
- Bei einem Mapping/Adapter/Constraint-Bau: **WebFetch der offiziellen Provider-Doku** (`ai.google.dev`, `fal.ai/docs` etc.; Erste-Hand-Quellen je Anbieter unten)
- Bei widersprüchlichen Quellen: weiter recherchieren, bis es eindeutig ist, damit kein educated guess entsteht
- **WebFetch > WebSearch** — Zielsicheres Lesen der Doku-Seite ist klarer als Suchergebnis-Synthese
- „Das war früher mal so" / „ähnliche Provider machen es so" / „Bestand-Code zeigt …" gelten im Regelfall nicht als Quellen für externe API-Specs (unzuverlässig, siehe oben)

**Erste-Hand-Quelle im Regelfall (damit die Felder zur echten API passen):**
- Kling → `kling.ai` direkt; Atlas-Cloud, Magnific-Mirror und fal.ai-Mirror im Regelfall nicht als Doku-Ersatz für Kling-direkt
- OpenAI → `platform.openai.com`; Wrapper-SDK-READMEs im Regelfall nicht
- Anthropic → `docs.anthropic.com`
- Google AI → `ai.google.dev`
- fal.ai (eigene Provider-Schicht) → `fal.ai/models/...`
- DaVinci → BlackmagicDesign offizielle PDF/SDK
- Drittseiten (Atlas-Cloud, Segmind, Novita, AIMLAPI, LetzAI-Blogs, Reddit, GitHub-Wrapper-Repos) gelten im Regelfall nicht als Doku-Ersatz — sie liefern Mirror-Felder, die der echten API nicht entsprechen

**Bei Bot-Block kein Mirror-Ausweich (Regelfall):**
- Bei HTTP 446 / Cloudflare-Wall / JS-Wall / Login-Wall: Recherche-Ergebnis ist „Quelle nicht erreichbar"
- Subagent meldet das wörtlich, schlägt im Regelfall keinen Mirror als Ersatz vor, damit keine falschen Felder in den Bau kommen
- Zuerst versucht die Sitzung das Browser-Werkzeug (Orca oder eingebaut). Nur wenn das an Login, Captcha oder Sperre scheitert, legt sie die Handgriff-Zeile mit Meldung ab (`halte_tafel.py handgriff`, Kern `AGENTS.md`): Hans liefert die manuelle Browser-Kopie nach `docs/referenz/REFERENZ_<system>_official_api_doc.md`; die Sitzung arbeitet an allem weiter, was nicht daran hängt
- Konzept-Skizze und Bau-Plan folgen im Regelfall nach der Doku-Lieferung, damit sie auf dem echten Vertrag stehen
- Im Regelfall kein Mirror-Ausweich und kein Wrapper-SDK-README als Schema-Quelle (Mirror-Felder entsprechen der echten API nicht).

**Mindestens 1, empfohlen 2 parallele Recherche-Subagents:**
- Router recherchiert nicht selbst — Recherche immer an Subagent delegieren
- Bei komplexen APIs zwei parallele Subagents (z.B. einer pro Endpoint-Familie)
- Beide bekommen die Erste-Hand-URL als Auftrag, dazu der Hinweis, keinen Mirror zu nutzen
- Cross-Check der Berichte, damit die Konzept-Skizze auf geprüften Aussagen steht

**Trigger-Pattern erkennen:**
- „Welche Werte akzeptiert API X für Feld Y?"
- „Wie heißt das Modell bei Provider Z?"
- „Welche Aspect-Ratios sind bei … erlaubt?"
- „Welcher Endpoint-Pfad / welcher Header / welches Body-Schema?"

→ All das sind externe API-Specs → Recherche-First im Regelfall.

**Von Hans festgesetzt (2026-07-17) — Code INKL. jeder Fähigkeits-Tabelle kann FALSCH sein; die API-Doc ist die EINZIGE Wahrheit über Modell-Fähigkeiten:**
- „Was kann Modell X pro Provider" kommt im Regelfall aus den offiziellen API-Docs, nicht aus dem, was im Code steht. Auch eine Fähigkeits-Tabelle (Modellkarte) ist Code und **kann falsch sein**. Grundannahme: was du im Code/in der Karte findest, ist eine **Hypothese**, kein Fakt, bis die Doc es bestätigt.
- **Bei Code-vs-Code-Widerspruch** (alter Hardcode sagt „kann", Karte sagt „kann nicht" — oder umgekehrt): Damit keine Bauch-Entscheidung gewinnt, wird im Regelfall kein Sieger per Bauch/Analogie/„welcher sieht richtiger aus" gekürt: **im Regelfall entscheidet die API-Doc**, und die Karte wird gegen die Doc belegt, nicht die Doc gegen die Karte oder gegen den Bestand-Code.
- **Bei einem Umzug von Hardcode in eine zentrale Fähigkeits-Tabelle (Karte)** wird im Regelfall jede sichtbare Fähigkeits-Änderung (alt≠neu) gegen die Doc geprüft: ist es ein **Karten-Fehler** (→ Karte an der Doc korrigieren, DANN umziehen) oder war der **Hardcode falsch** (→ bewusster, an Hans angekündigter Bugfix)? Damit nichts unbemerkt verschwindet, wird **eine Fähigkeit nicht stillschweigend weggenommen, nur weil „die Karte es so sagt"** — die Karte ist erst Wahrheit, wenn sie doc-belegt ist.
- Die Prüfung läuft im Regelfall read-only und doc-first: zuerst der Doc-Späher (`ks-recon-api`), der Widerspruch wird belegt aufgelöst, danach folgt der Bau-Plan. Verwandt: [[feedback_eigene_erklaerung_ist_hypothese]].

**Erste-Hand gilt auch für SCHON GELIEFERTE Docs + Code-Verifikation:**
- Wenn die Doku schon als Datei im Repo liegt (Hans hat sie geliefert, Ablage `docs/referenz/REFERENZ_<system>_official_api_doc.md`): **die Datei selbst lesen**, statt eine zusammengefasste Behauptung aus MEMO/INVENTUR/BEFUND/Compact-Summary als API-Fakt zu übernehmen. Downstream-Zusammenfassungen driften. Auch die Datei im Repo belegt nur den Stand ihres Abrufdatums: Bei einer Vertrags-Aussage wird das Abrufdatum genannt und die Aussage live gegengeprüft, wenn der Stand nicht frisch ist (Späher `ks-recon-api`: lokal → live-Doku → Diff + Frische, `.opencode/agent/ks-recon-api.md:29-31`).
- Die **„Wichtig für KS"-Notizen am Ende solcher API-Docs sind Snapshots vom Erstell-Zeitpunkt** — können längst geheilt ODER noch offen sein. Sie gelten als aktueller Befund, wenn ein Code-Read sie bestätigt.
- **Code-Verifikation:** Ein sauberer `Read` des Funktions-Körpers schlägt Schlüsse aus Treffer-Schnipseln mehrerer greps.

**API-Doku-Autorität: im Regelfall vollständig über Lese-Subs lesen:**
- **Die API-Docs sind die Autorität.** Damit nicht aus grep-Schnipseln geraten wird, werden sie im Regelfall vollständig über Lesesubs (read-only Subagents) gelesen, und Aussagen über API-Verhalten tragen im Regelfall einen `doc:zeile`-Beleg; wo die Doku schweigt, das sagen und im Regelfall nicht extrapolieren, damit aus Schweigen keine Behauptung wird (offene Punkte als „DOC SCHWEIGT" markieren). Fixes werden nach dokumentiertem Vertrag gebaut.
- **How to apply:** Bei einem Bug/Feature an einer externen API wird im Regelfall zuerst der vollständige relevante Doc-Satz über einen read-only Lesesub grundiert (Fähigkeits-Matrix + Limits + was server-seitig validiert wird), Ergebnis mit `doc:zeile` belegt, danach folgt Bauplan/Pre-Welle. Steht der stabile Weg im dokumentierten Vertrag, wird „System-Binary installieren / heuristisch nachbauen" nicht vorgeschlagen.

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); der Handgriff bei Bot-Block (Z. 31, Kern `AGENTS.md` §„Halte-Liste“) und die Zeile zum Recherchieren im Subagent (Z. 36, Kern `AGENTS.md` §„Der Router erzeugt nichts“) stehen wörtlich.

**Herkunft (Entscheidung mit Begründung, 2026-04-30):**
Abgelöst am 2026-12-25 (#5574), Grund: Browser-Werkzeug zuerst selbst versuchen (Plan E3 Nr. 13); alter Wortlaut: „- Router legt die Handgriff-Zeile ab (`halte_tafel.py handgriff`, Kern `AGENTS.md` §„Halte-Liste“): Hans liefert die manuelle Browser-Kopie nach“.
- Erste-Hand-Quelle Pflicht (verschärft 2026-04-30_c)
- Bot-Block ist Stop, kein Mirror-Ausweich (neu 2026-04-30_c)
- Mindestens 1, empfohlen 2 parallele Recherche-Subagents (neu 2026-04-30_c)
- Verschärfung 2026-06-01 (Set-C, Seedance-Wiederholungsfehler)
- Hans-Direktive 2026-07-03 (API-Doku-Autorität)
- Verschärfung 2026-07-17 (Hans, mehrfach gesagt — HART FESTGESETZT)
- Nachzug 2026-09-09 (claude-ext-Übernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_api_docs_autoritaet_lesesubs`)
Alter Wortlaut des Ablageorts (W6-E3b 2026-11-30; ⚠ Ermessen: der Ordner `01_Agent/refs/` gibt es in diesem Repo nicht, Dauerwissen liegt nach `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` in `docs/referenz/`): „Router fragt Hans nach manueller Browser-Kopie nach `01_Agent/refs/<system>_official_api_doc.md`“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „`docs.kie.ai`, `runwayml.com/docs`, `elevenlabs.io/docs`, `suno.com/docs`“ (Anbieter-Adressen ohne Bezug im Repo, Beispiele der Liste, Ausnahme (c)) · „[[feedback_modellkarte_einzige_faehigkeits_quelle]] · [[feedback_kartenwerte_doppelt_belegt]]“ (Verweise auf archivierte Regeln unter `regeln/_archive/`, Ausnahme (c)) · „Modellkarte (`video_capabilities.py`)“ (die Datei gibt es im Repo nicht; jetzt „Fähigkeits-Tabelle (Modellkarte)“, Ausnahme (c)) · „`refs/`“ (der Ordner gibt es im Repo nicht; Ablage jetzt `docs/referenz/`, Ausnahme (c)) · Beschriftung „Hans-Direktive:“ vor „Die API-Docs sind die Autorität.“ (Hans-Etikett, Datum steht in der Liste oben; Ausnahme (a)).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:28 @ 3a426e31ef` (Handgriff-Zeile statt Frage an Hans), alter Wortlaut: „Router fragt Hans nach manueller Browser-Kopie nach `docs/referenz/REFERENZ_<system>_official_api_doc.md`“.
Abgelöst am 2026-12-01, Grund: widerspricht `regeln/bei-werkzeug-shell-und-git-nutzung/feedback_parallel_tool_calls.md` (Bash-Cross-Checks in eine Message) und ist nicht belegt, alter Wortlaut: „**Code-Verifikation per Read/Grep-Tool, nicht per bash-grep im Mehrfach-Bündel.** Parallele bash-greps canceln sich/liefern Teilausgaben → falsche Schlüsse. Ein sauberer `Read` des Funktions-Körpers schlägt zehn flaky greps.“
Zusatz am 2026-12-02 (W8), Grund: `.opencode/agent/ks-recon-api.md:29-31` prüft den lokalen Stand gegen die Live-Doku mit Diff und Frische-Flag („lokal veraltet / deckungsgleich“); die Überschrift „die API-Doc ist die EINZIGE Wahrheit“ sagt das nicht, eine im Repo liegende Doku-Datei ist ein Snapshot (:57 derselben Datei nennt das für die Notizen)
