---
name: Fallback-Philosophie — Systemgrenzen ja, interne Shape-Panik nein
description: Fallbacks sind nur an echten Systemgrenzen zulässig. Innerhalb der eigenen Pipeline sind sie Bug-Versteck. Bei Umbauten keine Brücken zum alten System.
type: feedback
originSessionId: c26de471-e24d-4a83-9230-61f2be2baab6
lagen:
  - Bei Skript- und Prüfer-Bau
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---
Fallbacks sind Architektur an echten Systemgrenzen, kein Lückenfüller bei Shape-Unsicherheit.

**How to apply:**

Zulässige Fallbacks (Systemgrenzen):
- Externe API-Provider-Ausfälle (fal.ai → Google, Kling → fal, Anthropic → Gemini)
- Netzwerk-Timeouts mit Retry
- Drittsystem-Eigenheiten (DaVinci-Handle-Cache, Thread-Sensitivität)
- Hardware/OS-Besonderheiten

Unzulässig (interne Shape-Panik):
- `field || default` für Daten aus der eigenen Pipeline
- Conditional Rendering basierend auf vermuteten Shape-Varianten
- `try/catch` als "falls was Unerwartetes passiert"
- Coalescing-Ketten für selbst erzeugte Daten
- Parallele Lookup-Strategien für dasselbe Konzept in verschiedenen Komponenten
- **Ternäre Default-Patterns** wie `f"X: {join(values)}" if values else other_value` für selbst erzeugte Daten. Wenn ein Wert berechnet wird und der Berechnung etwas „fehlt", ist die Lösung den Berechnungs-Fluss zu fixen — nicht ein Else-Default.
- **Default-Parameter in Funktions-Signaturen** wie `function Foo({ items = [], flag = false })` für selbst erzeugte Daten. Defaults verstecken Bugs wenn der Caller die Prop vergisst — dann arbeitet die Komponente still mit leerem State weiter statt zu crashen. Bei Mock-Daten + festem Caller sind Defaults nutzlos und versteckt-Fehler-anfällig. Ausnahme: Public-API-Komponenten die explizit Optionalität dokumentieren — nicht für interne Single-Caller-Komponenten.

**Plus: „Kommentar dokumentiert" ist KEIN Code-Umbau:** Subagents tendieren in Bestand-Bereinigungs-Briefen dazu, `data.get(k, default)`-Patterns mit einem Kommentar zu versehen statt sie umzubauen — als „Klassifikation B/C dokumentiert". **Falsch.** Brief-Klassifikation A/B/C/D/E verlangt **Code-Umbau in die jeweilige Form** (`if "x" not in data: raise` / `if "x" in data: x = data["x"] else: x = default`), nicht einen Kommentar drüber. Code-Form ist die Klassifikation, nicht der Comment. Subagent-Brief-Pflicht: explizit „Kommentar als Klassifikations-Form ist verboten — verlangter Code-Umbau" + Anti-Fallback-Grep nach Bau zeigt 0 Restmuster (außer dokumentierte Boolean-Logik).

Jeder Fallback-Einbau im Plan braucht explizite Systemgrenzen-Begründung. "Falls Feld leer ist" / "zur Sicherheit" sind keine Begründungen, sondern Bug-Verstecke.

**Umbau-Regel (Sub-Regel):** Bei Refactoring keine Übergangs-Brücken und Parallel-Fallbacks die das alte System am Laufen halten. Hans toleriert Bugs während Umbauten (Zuschreibung aus einer Notiz vom 2026-04-24, siehe Herkunft; sein Wortlaut ist im Repo nicht belegt). Sauberer Schnitt vor permanenter Parallelstruktur. Warnsignal-Formulierungen im Plan: "Übergangsweise...", "zur Sicherheit behalten wir...", "damit das alte System nicht bricht" — alle triggern STOP und den sauberen Schnitt im Plan (`agents/_subagent_briefing_reminder.md` §3).

**Herkunft (ungeprüfte Praxis, 2026-04-24):** Belegfälle aus Session 2026-04-24_d. Eintrag 16: Ein Subagent baute das ternäre Default-Pattern im actual_prompt-Wurzelfix für MultiroomPipeline ein, direkt nach expliziter Hans-Direktive. Eintrag 30: `HubAssetPool.jsx` Z.3 hatte `onlyFavorites = false, pipelineOutputs = []` als Default-Parameter. Eintrag 41: der Satz „Kommentar dokumentiert“ ist KEIN Code-Umbau wurde verschärft (Überschrift lautete „verschärft 2026-04-24_d Eintrag 41“).
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „wie Z.666 in routes_dossier.py“ (`routes_dossier.py` gibt es im Repo nicht, Ausnahme (c)).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:14 @ 85375dc621` und Reminder `agents/_subagent_briefing_reminder.md` §3 (STOP, sauberen Schnitt planen; keine Rückfrage außer bei echter Mehrdeutigkeit), alter Wortlaut: „alle triggern Rückfrage vor dem Bau.“
Zusatz am 2026-12-02 (W8), Grund: Die Zuschreibung „Hans toleriert Bugs während Umbauten“ steht im Repo nur als Notiz vom 2026-04-24 (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md:4777`, Wortlaut von Hans nicht belegt); Handlung (sauberer Schnitt) hängt nicht daran
