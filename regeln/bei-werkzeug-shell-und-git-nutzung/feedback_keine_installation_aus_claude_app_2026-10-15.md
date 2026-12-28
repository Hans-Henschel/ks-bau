---
name: Keine Programm-Installation aus der Claude-Desktop-Sitzung — Installation landet in der App-Kopie
description: "Nur Claude-Desktop-Sitzungen installieren keine Programme für außerhalb der App (belegt: `npm install -g` landet in MSIX-Kopie); in Orca installiert die Sitzung selbst."
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

**Regel (gilt nur für Sitzungen, die in Claude Desktop laufen):** Programme und globale Pakete, die außerhalb der App laufen sollen, werden nicht aus einer Claude-Desktop-Sitzung installiert; das übernimmt eine Sitzung in Orca. In Orca gibt es die Umleitung nicht (gemessen 2026-12-25 auf einem Rechner: kein App-Paket, Schreiben nach `%APPDATA%` landet im echten Ordner): Die Sitzung installiert selbst. Scheitert es (z. B. fehlende Administrator-Rechte), folgt der Handgriff mit Fehlermeldung.

**Warum das zählt:** Die Claude-Desktop-App läuft unter Windows als MSIX-Paket. **Belegt:** Eine `npm install -g`-Installation aus einer Claude-Sitzung landete in der privaten Paket-Kopie `…\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\…` statt im echten `%APPDATA%`; die App meldete Erfolg, in Hans' PowerShell war das Programm nicht erreichbar. **Wahrscheinlich, nicht geprüft:** Andere Schreibwege nach `%APPDATA%` verhalten sich gleich (MSIX-Dateisystem-Umleitung).

**How to apply:**
- Vor einer Installation aus der App fragen: Soll das Programm außerhalb der App laufen? Dann nie aus der App installieren, sondern an eine Orca-Sitzung geben.
- **Prüfweg:** Ob etwas wirklich installiert ist, zeigt nur ein Aufruf außerhalb der App: Hans' Terminal (z. B. `Get-Command <name>`) oder ein Prozess, der nicht aus Claude Desktop gestartet wurde. Ein Treffer im Paket-Ordner `…\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming` ist nur ein Diagnose-Hinweis, kein Nachweis. Ein Erfolg in der App allein reicht nicht.
- Bei npm-Cache-Fehlern nicht die Paket-Kopie reparieren, sondern mit eigenem Cache-Pfad (`--cache`) arbeiten oder an eine Orca-Sitzung geben.
- OpenCode-Sitzungen außerhalb der App sind von dieser Regel nicht betroffen.

**Herkunft (Entscheidung mit Begründung, 2026-10-16):**
Abgelöst am 2026-12-25 (#5574), Grund: MSIX-Umleitung betrifft Claude Desktop, in Orca installiert die Sitzung selbst (Plan E3 Nr. 5); alter Wortlaut: „description: "Keine Installation von Programmen für außerhalb der App aus der Claude-App (belegt: `npm install -g` landet in MSIX-Kopie); Befehl gibt der Router Hans."“ · „**Regel (gilt für jede Sitzung, soweit sie in Claude Desktop laufen):** Programme und globale Pakete, die außerhalb der App laufen sollen, werden **nie** aus einer Claude-Desktop-Sitzung installiert (kein `npm install -g`, kein Installer). Der Installationsbefehl wird Hans im Chat gegeben (Handgriff, `AGENTS.md` §„Halte-Liste“); er führt ihn in seinem eigenen Terminal (PowerShell) aus.“ · „den Befehl für Hans' Terminal formulieren“ · „und Hans die Befehle geben“.
Regel (gilt für jede Sitzung, soweit sie in Claude Desktop laufen; von Hans abgenommen 2026-10-16).

Belegfall (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): Die `npm install -g`-Installation aus einer Claude-Sitzung fand am 2026-10-15 statt (Belegfall pi-coding-agent); der Zustand im Paket-Ordner galt zum Zeitpunkt der Installation, die Pi-Kopie wurde später entfernt.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): description „Belegt: npm install -g aus einer Claude-Desktop-Sitzung (2026-10-15) … (Belegfall pi-coding-agent)“ (Datum und Fall stehen im Belegfall oben im Block, Ausnahme (ii)) · Benutzerpfad `C:\Users\<Name>\` im Warum-Satz (gekürzt auf `…\AppData\`, Ausnahme (a)) · Kern-Zeiger `AGENTS.md` §„Halte-Liste“ ergänzt (Ausnahme (e)).
Abgelöst am 2026-12-01 (Audit R1 E2 S5–8), Grund: belegt ist nur `npm install -g` (Warum-Satz im Regelteil, andere Schreibwege „wahrscheinlich, nicht geprüft“); alter Wortlaut der description: „Keine Installation aus der Claude-Desktop-App: Sie landet in der MSIX-Paket-Kopie von %APPDATA% statt im echten Ordner. …“
Abgelöst am 2026-12-02 (W8), Grund: Binnenwiderspruch: Zeile „nie“ (Regel) gegen „Soll das Programm außerhalb der App laufen? Dann nie aus der App installieren“ (How to apply); der Beleg (die `npm install -g`-Installation landet in der Paket-Kopie, das Programm ist in Hans' PowerShell nicht erreichbar) betrifft Programme, die außerhalb der App laufen sollen; alter Wortlaut: „Programme und globale Pakete werden **nie** aus einer Claude-Desktop-Sitzung installiert (kein `npm install -g`, kein Installer).“ · Beschreibung: „Keine Programm-Installation aus der Claude-Desktop-App: Belegt ist nur `npm install -g` (landet in der MSIX-Paket-Kopie von %APPDATA% statt im echten Ordner); andere Schreibwege sind ungeprüft.“
