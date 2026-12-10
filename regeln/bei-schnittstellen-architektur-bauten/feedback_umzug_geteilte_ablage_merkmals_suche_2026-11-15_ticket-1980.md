---
name: Umzug in eine geteilte Ablage — auch nach Verbrauchern suchen, die ein Merkmal prüfen
description: Zieht ein Inhalt in eine geteilte Ablage (Ordner, Tabelle, Speicher), reicht das Inventar der Verbraucher seiner Namen nicht. Wer die Ablage durchläuft und nach einem Merkmal filtert („alles mit Vorschau", „jede Datei in diesem Ordner"), erbt den Neuzugang still. Zusätzlich zur Namens-Suche eine Merkmals-Suche fahren.
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P2
maschinell geprüft: ""
---

Bei einem Umzug in eine geteilte Ablage fragt das Verbraucher-Inventar üblicherweise: „Wer kennt den Schlüssel oder Namen, der umzieht?" Das übersieht Verbraucher, die keinen Namen kennen, sondern ein **Merkmal** prüfen — sie erben jeden Neuzugang automatisch.

## How to apply

1. Namens-Suche wie bisher: wer liest oder schreibt die umziehenden Schlüssel?
2. Zusätzlich Merkmals-Suche: wer iteriert die Ablage (Schleife, `glob`, Index, Scan) und entscheidet über ein Feld, eine Endung oder die Form statt über einen Namen? Leitfrage: „Wer nimmt alles, was die Form erfüllt?"

**Herkunft (ungeprüfte Praxis, 2026-08-02):** Lehre „11dt Ein Umzug in eine geteilte Ablage erbt ALLE Verbraucher“ (neu 2026-08-02) in `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`, Zeile 4165 (nicht die ältere Lehre 11dt, Zeile 2715); verwandt `feedback_doc_form_hat_code_konsumenten_2026-09-09_claude-ext.md`.

Belegfall (Vorher-Wortlaut, W6-E1a 2026-11-30): Eine Sammelstelle nahm „jeden Eintrag mit Vorschau" als Eingabebild an; nach dem Umzug einer zweiten Dateiart in dieselbe Ablage landeten deren große Vorschauen bei jedem Lauf im Anwendungs-Zustand.
