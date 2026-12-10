---
name: Compact-Instructions — was `/compact` behält und verwirft
description: "[P3] Beim /compact bleiben Sub-Berichte, Bilanzen, Hans-Direktiven und offene Folge-Punkte im Fokus; Inventar-Tabellen, Listings und Logs fallen weg."
type: regel
lagen:
  - Bei Kontext-Füllstand und Compact
bindung: P3
maschinell geprüft: ""
---
# Compact-Instructions

Wozu: Ein `/compact` schrumpft den Hauptchat-Kontext (`regeln/bei-kontext-fuellstand-und-compact/feedback_compact_disziplin.md:17`); diese Auswahl steuert, was dabei erhalten bleibt (ebd. :23). Erhalten bleibt, was die Arbeit danach weiterführt (Berichte, Bilanzen, Direktiven, offene Punkte); verworfen wird, was nur Platz belegt (Listings, Logs, Diff-Tabellen).

Beim `/compact` im Fokus behalten:
- Sub-Notifications und Auditor-Berichte (Welle-Status, Deploy-Stand)
- Bilanzen (Token-Schätzungen pro Welle)
- Hans-Direktiven und geprüfte neue Erkenntnisse (eigene Datei in `regeln/`)
- Offene Folge-Punkte aus Live-Tests
- Aktive Spezialisten

Verwerfen:
- Inventar-Tabellen und Verzeichnis-Listings (Pre-Welle-Cross-Grep, Skelett-Listings)
- Boot-Logs, Notification-Dateipfade und lange Diff-Tabellen aus Sub-Berichten
- Volltext bestätigter Pflicht-Lese-Listen

**Herkunft (Entscheidung mit Begründung, 2026-12-02):**
Abgelöst am 2026-12-02 (W8), Grund: Zeile :19: im Repo gibt es keine Personas (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); alter Wortlaut: „- Aktuelle Persona-Version und aktive Spezialisten“
