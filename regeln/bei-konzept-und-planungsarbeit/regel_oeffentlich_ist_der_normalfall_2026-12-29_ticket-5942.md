---
name: Öffentlich ist der Normalfall
description: "[P2] Bei neuen oder neu sortierten Dateien: im Regelfall nach ks-bau, draußen mit benanntem Grund, damit das System für Fremde vollständig nutzbar ist."
metadata:
  type: regel
lagen:
  - Bei Konzept- und Planungsarbeit
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

# Öffentlich ist der Normalfall

Eine Datei gehört im Regelfall nach `ks-bau`, damit dort das ganze System sauber und für Fremde nutzbar wird.

**Anlass:** bei einer neuen Datei, einer neuen Messung oder der Durchsicht der Sortier-Liste.

**Was im Regelfall zu tun ist:**

- **Hinein:** Werkzeug, Regeln, Routinen, Bots, Zeitpläne, Anleitungen, Wissens-Sammlungen.
- **Draußen, mit Grund und Art am Eintrag:** Baupläne, Ticket-Stände, Prüf- und Ausfall-Akten, Messbelege, Archiv, alte Messungen, Verlaufsspuren und Wegwerf-Dateien.
- **Universell:** Persönliche Namen, Rechnernamen, feste Pfade und Ticket-Nummern der Werkstatt einstellbar machen oder weglassen, damit das System für Fremde nutzbar und professionell ist. Eigene Werte liegen außerhalb der ausgelieferten Dateien.
- **Zugangsdaten:** Es gilt der Kern (`AGENTS.md`, „Halte-Liste“ und „Keine Schlüssel-Dateien öffnen oder kopieren“); die Geheimnis-Suche bleibt.
- **Draußen heißt nicht gelöscht:** Was die Art `umzug_offen` trägt, bleibt in der Werkstatt, damit vor dem Umzug nichts verloren geht. Auch die übrigen Arten sind keine Löschfreigabe: `muell` heißt nur „wird nie ausgeliefert“, und dort liegen auch Bestände, in die Werkzeuge noch schreiben.
- **Neue Messung oder Verlaufsspur:** nach `docs/belege/` oder `docs/befunde/`, nicht nach `docs/referenz/`.

Passt das im Einzelfall nicht, entscheidet das Set, nennt den Grund am Eintrag der Liste und weist die Abweichung in der Bilanz aus.

Werkzeug: `config/ks_bau_sortierung.json` und `scripts/ks_bau_sortierung.py`; Aufruf und Vertrag in `docs/tech/scripts/11y_ks_bau_sortierung.md`.

**Herkunft (Entscheidung mit Begründung, 2026-12-29):**
Der Auftraggeber will ein sauberes Repo für Fremde; Baupläne und Akten sind am Ende Müll.
