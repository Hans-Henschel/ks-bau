---
name: Brief-Bau — kompakter Brief vor jedem Helfer-Start
description: "[P1] Vor jedem Helfer-Start einen kompakten Brief bauen, der auf Dateien zeigt statt sie einzupacken, und ihn von scripts/brief_preflight.py prüfen lassen."
type: regel
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P1
maschinell geprüft: ""
---
# Brief-Bau — Regel

Vor jedem Helfer-Start baut der Router einen kompakten Brief, der auf Dateien zeigt statt sie einzupacken, und lässt ihn von `scripts/brief_preflight.py self-check` prüfen. **Geltung:** jedes Werkzeug, vor jedem Helfer-Start (Subagent, Fremd-CLI-Lauf). Der Claude-Code-Skill `ks-brief-build` ist nur der Auslöser und zeigt auf diese Regel.

## Regel

Bevor der Router einen Helfer startet, baut er einen kompakten Brief nach dieser Regel und lässt ihn von `scripts/brief_preflight.py self-check` prüfen. Der Brief zeigt auf Dateien, statt sie einzupacken: Der Helfer liest Rollen-Spec, Pflicht-Reminder und Regeln selbst und bestätigt das Lesen im Bericht. Das Skript erzeugt und prüft Gerüst, Memory-Kandidaten und Self-Check selbst (`brief-skelett`, `memory-lookup --touches <t1,t2,…>`, `self-check`); welche Memory-Kandidaten in den Brief kommen, urteilt der Router. Wozu: Der Helfer liest die Dateien selbst im heutigen Stand, und der Brief bleibt kurz (`regeln/bevor-ein-subagent-gebrieft-wird/feedback_brief_kompaktheit.md`).

## Input vom Router

Vor dem Brief stehen fest:
- **Rolle** des Helfers (Lookup: `agents/_overview.md`; Spec `.opencode/agent/<rolle>.md`).
- **Auftrag in einer Zeile.**
- **Erwartete Datei-Touches** (Pfade, Module); sie stehen im Bau-Auftrag als Block `<!-- reno:dateien -->` (das Gerüst `brief-skelett --touches` schreibt ihn, `self-check` Punkt 23 meldet sein Fehlen).
- **Welle-ID und Klasse.**
- **Besondere Grenzen** des Auftrags.

Fehlt etwas davon, klärt der Router es selbst und macht die Annahme im Brief sichtbar; er rät nicht.

## Ablauf

1. **Konzept-Zitate (ab Klasse 2 und bei Pre-Welle-Prüfern).** Hat die Welle ein Konzept oder einen Bauplan als Anker, zitiert der Brief die welle-relevanten Abschnitte wörtlich unter `## Konzept-Zitate` direkt nach `## Kontext`. Der Helfer reproduziert sie am Berichtsanfang und ordnet jeden Befund ein: ✅ konform · ⚠ Drift · ❓ Lücke (⚠ und ❓ mit wörtlichem Zitat als Beleg) · 🚫 Code-Fach (eigener Schluss-Block, kein Plan-Diff). Ohne Anker sucht der Router im Bauplan und in den Memos; findet er nichts, entscheidet er sichtbar im Plan, ob eine Konzept-Welle vorgeschaltet wird. Nicht nötig bei Klasse 0–1 und bei reinen Audit-Briefs.
2. **Erdungs-Rückfall.** Bei Zweifel an Bezeichnern oder daran, ob etwas schon existiert, feuert der Router vor dem Bau-Helfer passende read-only Späher (`ks-recon-schema`, `ks-recon-existenz`; Menü `regeln/router_fuetter_fleet.md`). Situativ, kein Zwang.
3. **Rolle und Reminder als Zeiger.** Pointer auf `.opencode/agent/<rolle>.md` und auf `agents/_subagent_briefing_reminder.md`, je mit Pflicht-Lese-Bestätigung und einem kurzen Kern-Auszug (Rolle 5–10 Zeilen, Reminder 10–15 Zeilen). Das Gerüst (`brief-skelett`) setzt als erste Zeile den Wegweiser-Satz aus `scripts/cli_adapter.py` (`PI_HELFER_STARTSATZ`); `self-check` meldet sein Fehlen laut (⟳ BEDINGT); der Adapter stellt ihn Fremd-CLI-Läufen ohnehin voran (außer begrenztem Leseprofil).
4. **Gerüst und Memories** nach dem Skript (siehe „Regel"). Die sieben Sektionen: Auftrag · CWD-Konvention · Kontext · Was du tun sollst · Harte Regeln · Verifikation · Bericht-Format. Die CWD-Konvention nennt den echten Arbeitsordner (Ticket-Ordner, `git rev-parse --show-toplevel`), nie den Hauptordner.
5. **Beispiele.** Unter `### Beispiele (schreibgeschützt)` stehen die abgenommenen Beispiele aus dem Plan-Papier wörtlich, mit der Zeile „nicht ändern; nicht erfüllbar → abbrechen und melden“; ohne Beispiel-Pflicht genau eine Zeile „Beispiele: entfällt, weil <Grund>“ (`WFB-BEISPIELE-01`).
6. **Codex nur als Direct-CLI.** Codex-Läufe gehen über `scripts/gegencheck.py` bzw. `scripts/cli_adapter.py`, nie über Subagent- oder Companion-Wrapper (Kern, `WFB-AUDIT-02`). Gemeint ist Codex als Fremd-Modell, das der Router per Fremd-CLI startet; der eingebaute Helfer eines Codex-Routers für Lese-, Recherche- und Papier-Aufträge mit ausdrücklich gesetztem Modell bleibt erlaubt (`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md`, „Bau-Delegation“; Kern `AGENTS.md` §„Arbeitsmodus“).

## Längen-Maß

Klasse 0–1 etwa 800–1500 Tokens · Klasse 2 etwa 1500–2500 · Klasse 3–4 etwa 2500–4000. Deutlich mehr zeigt Volltext statt Zeiger. Die Token- und Zeilenwerte (hier und unter 3.) sind ⚠ BAUCH (kein Messweg).

## Bericht-Format im Brief

**Pflichtzeilen des Briefs (`self-check` #22).** Plan-Auftrag und Brief tragen `Testliste:` und `Testgrenzen:` als Vorgabe im Auftrags-Teil vor `## Bericht-Format`; je Grenze steht **fängt / fängt nicht**. Die Testliste nennt die geplanten neuen Tests und ihre Fehler. Ohne Tests steht in beiden Feldern `entfällt, weil <konkreter Grund>`. Im Abschnitt `## Bericht-Format` sind `Nicht belegt:` und `Nächstliegender vorhandener Test:` Pflicht. `self-check` blockiert, wenn eine Pflichtzeile in ihrem vorgesehenen Abschnitt fehlt, leer ist oder nur einen Platzhalter wie `[...]`, `<Grund>` oder `...` enthält; `entfällt, weil` braucht einen echten Grund statt eines Platzhalters. Das erzeugte Gerüst muss vor dem Self-Check ausgefüllt werden. Testliste und Testgrenzen im Bericht-Format ersetzen nicht die Vorgabe im Auftrags-Teil.

**Felder des Helfer-Berichts (`bericht-check`).** Der Bericht enthält die eigenen Zeilen `Nicht belegt:`, `Testliste:`, `Testgrenzen:` und je neuem Test `Nächstliegender vorhandener Test:`. Deshalb gibt `brief-skelett` im Abschnitt `## Bericht-Format` alle vier Bericht-Felder vor, zusätzlich zu Testliste und Testgrenzen als Auftragsvorgabe. `Nicht belegt:` nennt offene Nachweise oder `keine`. Die Bericht-Testliste nennt ausschließlich neue Test-IDs, eine je Zeile (optional mit `- `), nicht alle ausgeführten Regressionstests. Kanonische Nachbarzeile:

`Nächstliegender vorhandener Test: <neue Test-ID> | <vorhandener Test oder keiner mit Suchbeleg> | Fehler, den nur der neue fängt: <konkreter Fehler>`

Ohne neuen Test enthalten Testliste und Nachbarfeld je `entfällt, weil <konkreter Grund>`. Ein vorhandener Test allein genügt nicht: der Helfer prüft und beschreibt, welchen Fehler nur der neue fängt; der Prüfer bewertet den Unterschied. Die Formprüfung `python scripts/brief_preflight.py bericht-check --bericht-file <UTF-8-Datei>` verlangt diese Felder und den Nachweis je gelistetem neuen Test (Exit 0 vollständig, 2 Block, 3 Lesefehler). Sie bestätigt nicht den inhaltlichen Unterschied; dieses Urteil bleibt beim Prüfer. Feldnamen beginnen am Zeilenanfang mit Doppelpunkt, nicht im Fließtext oder in einem Codeblock.

Am Berichtsanfang: Rolle/Spec gelesen ✓ · Reminder gelesen ✓ · Memories gelesen (Liste) ✓ · Konzept-Zitate reproduziert ✓ (wenn im Brief). Danach, soweit zutreffend: was geändert · Dateien · Syntax-/pyflakes-Ergebnis · Tests (Header + Resultat) · Anti-Pflaster-Grep · Cross-Cuts (Pfad+Zeile+Empfehlung) · Eskalationen (Datei:Zeile, Frage, 2–3 Vorschläge) · Regeln verletzt · offene Punkte · Risiken · „Bereit für Auditor: ja/nein“. Bei 🟢 kompakt, bei 🟡/🔴 je Auffälligkeit ausführlich. „Bereit für Auditor“ heißt: bereit für das Audit nach dem Kern (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“, Prüfweg `WFB-AUDIT-02`); die Feldbezeichnung steht ebenso in `agents/_overview.md:89`.

**Herkunft (Entscheidung mit Begründung, 2026-12-02):**
Zusatz am 2026-12-02 (#3389, E6 von #3236), Grund: #3072 Stellen 2/3 fordert Verbotsliste und offene Belege; Beispiel 6 verlangt den unterscheidenden Fehler je neuem Test. Gemeinsamer Feldparser in `brief_preflight.py` statt einer zweiten Bericht-Grammatik in Graph oder Nachzug. Muster: obra/superpowers TDD (Abruf 2026-12-02, Verify RED/Verify GREEN); kein Fremdtext übernommen.
Zusatz am 2026-12-02 (W8), Grund: F1: „Codex-Läufe … nie über Subagent- oder Companion-Wrapper“ ohne die Abgrenzung zum eingebauten Helfer eines Codex-Routers, den `regel_bau_phasen_start_preflight_dispatch…` („Bau-Delegation“) für Lese-, Recherche- und Papier-Aufträge erlaubt (Kern `AGENTS.md` §„Arbeitsmodus“)
Zusatz am 2026-12-02 (W8), Grund: F4: „Bereit für Auditor“ nannte keinen Prüfweg; das Feld steht gleich in `agents/_overview.md:89`, der Prüfweg ist das Audit nach dem Kern (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“, `WFB-AUDIT-02`)
Zusatz am 2026-12-03 (#3389, E6 von #3236), Grund: Brief-Pflichtzeilen (Testliste, Testgrenzen im Auftrag; Nicht belegt, Nachbar-Test im Bericht-Format; Self-Check #22, Platzhalter zählen als fehlend) und Bericht-Felder (alle vier, geprüft von bericht-check) getrennt, damit ein Bericht nach dem Gerüst die eigene Formprüfung besteht.
