---
name: Zwei-Ebenen-Sprache gilt für JEDEN Hauptchat-Output
description: "Die Zwei-Ebenen-Pflicht gilt für jeden Hauptchat-Text, nicht nur für Plan und Diagnose: Status-Updates, Bericht-Zusammenfassungen, Welle-Bilanzen."
type: feedback
lagen:
  - Bevor ein Bau-Plan an Hans geht
  - Bei Status-Berichten / nach Tasks
  - Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans
bindung: P0
maschinell geprüft: ""
---

**Die Zwei-Ebenen-Pflicht gilt für ALLES, was im Hauptchat an Hans geht** — nicht nur Pläne; die Aufgriffs-Regeln stehen unten im Abschnitt „Rückspiegeln vor Deuten“.

> **Kanonische Quelle** der Zwei-Ebenen-Pflicht im Hauptchat. Verankert in AGENTS.md (P0 „Laien-Sprache zuerst").

**How to apply:**

- **Jede Antwort im Hauptchat:** prüfen ob sie für Hans lesbar ist. Wenn Begriffe wie „Whitelist", „Fallback", „Branch", „Showstopper", „Cache-Read", „Tool-Cycle", „Rebase", „Worktree" drinstehen → Laien-Übersetzung in 1-2 Sätzen direkt mit reinpacken. Nicht in eine Sektion verschieben oder „bei Bedarf erkläre ich gerne".
- **Codex-/Sub-Bericht-Zusammenfassungen:** technisch + immer kurze Übersetzung was das User-sichtbar bedeutet. Beispiel statt „der Wächter arbeitet `fail-closed`": „Das Werkzeug bricht im Zweifel ab, statt etwas Halbes zu tun."
- **Status-Updates:** „Codex Round 1 läuft" ist OK, aber „erkennt vier Probleme die alle gefixt werden müssen, sonst lässt sich der Plan nicht landen" ist Pflicht-Übersetzung.
- **Tabellen mit Welle-IDs / Klasse-Markern / Datei-Pfaden:** mindestens eine Spalte oder Footnote in einfacher Sprache was das macht.
- **Mess-Stab:** wenn Hans nach einer Antwort fragen muss „was bedeutet X" → Memory greift, Antwort war verletzt.

**Bestehende Stellen, auf die diese Regel wirkt:**
- `AGENTS.md` P0 „Laien-Sprache zuerst" — gilt jetzt explizit für alle Hauptchat-Outputs, nicht nur Pläne.

## Laien-Sprache ja, echte Namen bleiben stehen

- Erfundene Kosenamen verschleiern, welche echte Komponente gemeint ist, und wirken herablassend — Hans ist Bauherr, kein Kind. Laien-Sprache heißt: das *Verhalten* einfach erklären, NICHT den Namen durch Kindersprache ersetzen.
- In Laien-Erklärungen die echte Bezeichnung verwenden (z. B. **Plan-Gegencheck**, **Audit-Tor**, `ticket_sitzung.py landen`) und nur das Was/Warum/Wie einfach formulieren. Komponenten-Namen vorher per Grep im Repo belegen — nicht nach der Erinnerung nennen.

## Rückspiegeln vor Deuten; Hans-Wiederholung = vorige Lesart falsch

1. **Bei Hans-Worten, die vage klingen:** erst zurückspiegeln in eigenen Worten („du meinst X — also wenn Y, dann Z?"), dann die Lesart fragen — nicht annehmen und bauen. Gefragt wird nur bei echter Mehrdeutigkeit in Hans' Absicht (Kern `AGENTS.md` §„Weitere P0-Regeln“); eine reversible technische Wahl entscheidet das Set selbst.
2. **Bei Hans-Wiederholung:** schreibt Hans dasselbe zweimal oder öfter, war die vorige Lesart falsch — die Worte ernst nehmen, nicht nochmal anders deuten; `feedback_anti_raten.md` greift hart.

**Herkunft (Entscheidung mit Begründung, 2026-04-28):** **Kanonische Quelle nach Stab3d-Konsolidierung 2026-05-18.** Vereint Hans-Rüge 2026-05-07 (Verallgemeinerung auf alle Hauptchat-Texte). Vorgeschichte: `_archive/feedback_gemeinsames_verstaendnis_zwei_ebenen.md` (2026-04-28, Plan-/Diagnose-Spezialfall; seit W3 Etappe 1c, 2026-09-27, archiviert — die zwei geltenden Aufgriffs-Regeln stehen unten im Nachzug 2026-09-27).

Überschrift des Abschnitts „Laien-Sprache ja, echte Namen bleiben stehen“, alter Wortlaut: ## Nachzug 2026-09-09 (claude-ext-Übernahme W-NEUTRAL-M1BC-1, Quelle: `feedback_laien_sprache_keine_kindernamen`) — Laien-Sprache ja, echte Namen bleiben stehen

Hans-Rüge 2026-06-12: Ich nannte die Video-Persona im Reasoning-Schritt durchgehend „der Nachdenker". Hans: „Bitte nicht so bescheuerte Namen erfinden. Die Persona hat eine genaue Bezeichnung. Einfache Sprache ja, aber keine Kindersprache."
Alter Wortlaut der Überschrift des Abschnitts „Rückspiegeln vor Deuten“: ## Nachzug 2026-09-27 (W3 Etappe 1c, Quelle: `_archive/feedback_gemeinsames_verstaendnis_zwei_ebenen.md` `:27`/`:29` — zwei geltende Aufgriffs-Regeln vor deren Archivierung sinngleich hierher gerettet) — Rückspiegeln vor Deuten; Hans-Wiederholung = vorige Lesart falsch
Alter Wortlaut des Verweises im Absatz zur archivierten Vorgänger-Regel: „die geltenden Aufgriffs-Regeln tragen wir seit dem Nachzug 2026-09-27 unten“

Alter Wortlaut (W6-E3b 2026-11-30): Ende der Beschreibung „… Welle-Bilanzen, Briefing-Antworten. Hans-Rüge 2026-05-07 nach „Showstopper/Whitelist/Pfad-B"-Briefing.“ · Zeile zur archivierten Vorgänger-Regel: „— war als Plan-/Diagnose-Spezialfall Snapshot; archiviert (W3 Etappe 1c, 2026-09-27), diese Memory ist die Verallgemeinerung.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): description „Verschärfung der Zwei-Ebenen-Memory.“ und „Diese Memory verschärft:“ (Ausnahme (a)) · Verweis auf die archivierte Vorgänger-Regel `_archive/feedback_gemeinsames_verstaendnis_zwei_ebenen.md` in Absatz und Aufzählung (Ausnahme (c)) · Rollenwörter „Drehbuchautor“, „Regisseur“ (Kern: Bauherr, `AGENTS.md` §„Projekt“, Ausnahme (a)) · Produkt-Beispiele „Persona-Loader“, „Mode-Override“, „Doppel-Persona-Aufruf … fal_i2v.py:179 … seedance“, „Multi-Shot-Video mit Seedance“, „Video-Persona“, „Reasoning-Schritt“, `build_video_prompt`, „Backend-Grep“ (gibt es im Repo nicht, Ausnahme (c)).
Zusatz am 2026-12-02 (W8), Grund: K/F1: „Bei Hans-Worten, die vage klingen … dann die Lesart fragen“ ist weiter als der Kern, der nur bei echter Mehrdeutigkeit in Hans' Absicht fragen lässt und eine reversible technische Wahl dem Set überlässt (`AGENTS.md` §„Weitere P0-Regeln“); ein Satz ergänzt, der alte bleibt wörtlich
