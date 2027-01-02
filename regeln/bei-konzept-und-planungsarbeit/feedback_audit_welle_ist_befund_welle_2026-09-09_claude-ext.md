---
name: Audit-/Inspect-Welle ist Befund-Welle ohne Code-Edit
description: "Audit-Vorschlag ist Frage (\"ist das zu voll?\") — Antwort kann auch \"alles wird gebraucht\" sein. Router darf nicht direkt mit Edit-Welle planen."
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---
Bei jedem Audit-/Inspect-/Schlank-/Geschwafel-Vorschlag: erst Befund-Welle ohne Code-Edit, dann Hans entscheidet ob/wie Edit-Welle folgt.

**How to apply:**
1. Bei jedem Befund einer Audit-/Inspect-Welle (Persona zu groß, Modell-Drift, Code-Duplikat, Architektur-Bruch) ohne explizites Hans-"fix das" — Welle als Befund-Welle ohne Code-Edit planen. Die Einordnung eines neuen Fundes als A/B/C/D regelt der Kern (`AGENTS.md` §„Fund-Triage und Parken“); ein Fund der Klasse A (Blocker) wartet nicht auf eine Befund-Welle.
2. Welle-Ergebnis ist strukturierter Befund-Bericht: was existiert, wie groß, wo eingehängt, Hotspot-Kandidaten mit Begründung — und ausdrücklich offen lassen: "Antwort kann sein, dass alles bleibt."
3. Hans entscheidet nach Lesen ob Edit-Welle folgt (das „Was“ setzt Hans, Kern `AGENTS.md` §„Projekt“) — separate Welle mit eigenem Plan.
4. Klassifikations-Check VOR "Persona"-Label: prüfen wo die Datei geladen wird (grep filename in *.py). Der Dateiname ist oft schon ein Hinweis. Referenz-Dokumente sind NICHT Persona — vor jedem Persona-Audit anhand des Ladeorts gegenchecken.

**Erweiterung (gilt auch für reine Strategie-/„um die Ecke denken"-Gespräche, nicht nur Wellen):** Bei System-Review-/Reflexions-Anfragen (z.B. „prüf mal wo MCP/Plugin nützlich wäre"):
- **Realistische Randbedingungen LOGISCH mitdenken, bevor man Varianten durchspielt.** Bestehende Großbauten bleiben — Hans reißt einen „Riesen-Einbau" nicht für eine im-Rückblick-sauberere Architektur raus. Eine Option, die das ignoriert, ist keine ernsthafte Option. Vorhandene Einbauten gelten in diesen Reflexionsgesprächen als feste Randbedingung, ihre Folgen werden trotzdem benannt; verlangt Hans einen Umbau, gilt sein Wort (Kern `AGENTS.md` §„Projekt“: Hans setzt das Was).
- **Befund/Reflexion liefern, KEIN Bau-/Vorlage-/Feature-Menü am Ende.** Ein 4-Punkte-„soll ich X bauen / Vorlage machen / durchrechnen"-Schluss ist genau das „zu direkt/zu vorschlaghaft". Gültiger Abschluss = die Analyse selbst + max. eine analyse-gerahmte „willst du, dass ich Zone Y genauer anschaue"-Frage. Spannung mit dem Kern „Stopp-Ende“ (`AGENTS.md` §„Stopp-Ende“): bei expliziter „nur denken/prüfen"-Direktive hat Hans' Live-Wunsch Vorrang vor der Standard-Folge-Optionen-Regel.

**Herkunft (Entscheidung mit Begründung, 2026-05-28):** Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `feedback_persona_schutz.md` Z.18 (an der Stelle „`feedback_persona_schutz.md` Z.18 enumeriert Referenz-Dokumente die NICHT Persona sind — vor jedem Persona-Audit dort gegenchecken.“) — Ziel existiert nicht mehr.
Aus dem Kopf (description) hierher verschoben, alter Anfang: „Hans-Rüge 2026-05-28 bei I-Cost-Visible-Plan W-CV-4: Audit-Vorschlag ist Frage“.
Aus dem Regelteil hierher verschoben, alter Absatzanfang „Erweiterung“:
**Erweiterung 2026-06-25 (gilt auch für reine Strategie-/„um die Ecke denken"-Gespräche, nicht nur Wellen):** Hans-Rüge „du bist mir zu vorschlaghaft… nicht immer wild features vorschlagen".
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Stoff, Ausnahme (c); `Prompt_Bibliothek` und „WR-Strang“ gibt es im Repo nicht, `git grep` über `scripts`, `agents`, `.opencode`, `.claude`, `config`, `docs/tech`: 0 Treffer): „(`Prompt_Bibliothek` = Bibliothek, kein Persona-Body)“ · „(z.B. der native WR-Strang im Backend)“.
Verweise ohne Ziel (c): [[project_agent_freiheit_statt_regeln]] (aus dem Regelteil hierher verschoben); [[feedback_immer_naechster_schritt_vorschlag]] (im Regelteil durch den Kern-Zeiger „Stopp-Ende“ ersetzt).
Abgelöst am 2026-12-02 (W8), Grund: „Bei jedem Befund“ ließ die Fund-Triage des Kerns aus (`AGENTS.md:47 @ c14ca70f2a`: A Blocker / B Folgepunkt / C Beobachtung / D Verwerfen); alter Wortlaut: „1. Bei jedem Befund (Persona zu groß, Modell-Drift, Code-Duplikat, Architektur-Bruch) ohne explizites Hans-"fix das" — Welle als Befund-Welle ohne Code-Edit planen.“
Abgelöst am 2026-12-02 (W8), Grund: F8/F1: der Satz galt nach der Quelle (Hans-Rüge, Absatz „Erweiterung“: Hans reißt keinen Großbau für eine sauberere Architektur heraus) nur für Strategie-/Reflexionsgespräche und ließ Hans' Wort aus; alter Wortlaut: „Vorhandene Einbauten = fix annehmen.“