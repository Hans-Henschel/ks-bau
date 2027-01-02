---
name: Links an Hans — nur über link_fuer_hans.py, nie Rechner-Pfade
description: "[P1] Jeder Link, den eine Sitzung Hans nennt, öffnet sich mit einem Klick an seinem Rechner: https unverändert, Dateien und lokale Dienste über scripts/link_fuer_hans.py, nie file:///, C:\ oder D:\ als Link."
metadata:
  type: regel
lagen:
  - Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans
  - Bei Status-Berichten / nach Tasks
bindung: P1
maschinell geprüft: ""
---

# Links an Hans

Ein Link, den eine Sitzung Hans nennt, muss sich mit einem Klick an dem Rechner öffnen, an dem Hans gerade sitzt, egal auf welchem Rechner die Sitzung läuft. Ein Pfad wie `C:\…` öffnet sich nur auf dem Rechner der Sitzung und ist für Hans kein Link.

- **(i) https-Links** (GitHub, Issues, Web) werden unverändert genannt.
- **(ii) Lokale Dateien:** Der Link kommt von `python scripts/link_fuer_hans.py <pfad>` (GitHub-Link bei gepushter, unveränderter Datei, sonst Tailnet-Link auf eine geprüfte Kopie). Die Ausgabe (stdout, eine Zeile) wird als Link genannt.
- **(iii) Lokale Dienste** (`http://127.0.0.1:<port>`, `localhost`): ebenso über den Befehl.
- **(iv) `file:///`, `C:\…`, `D:\…` und andere Rechner-Pfade** nie als Link an Hans. Als Technik-Verweis zusätzlich zum Link sind sie erlaubt; die Verweisform `<symbol>() in <datei> @ <commit>` bleibt.
- **Lehnt der Befehl ab** (Exit 2: Sperrliste, Geheimnis, Kollision) oder scheitert (Exit 1), nennt die Sitzung den Grund statt eines Links, nie einen Rechner-Pfad als Ersatz.
- **Grenze:** Eine Kopie ist ein Stand zum genannten Zeitpunkt, keine lebende Datei; die Sitzung sagt das, wenn es für Hans zählt.

Werkzeug und Exit-Codes: `docs/tech/scripts/11c_4b_link_fuer_hans.md`.

**Herkunft (Entscheidung mit Begründung, 2026-12-18):** Ziel Z7 von #4930 (RV-10, Bauplan `docs/vorhaben/bau-system/3964-rechner-verbund/BAUPLAN_SYS-RECHNERVERBUND-01.md`), von Hans abgenommen; Halte-Tafel h4 stand auf `aus`.
