---
name: Sub-Bericht zuerst in Datei, dann Chat-Echo
description: "Ein Helfer mit Schreibwerkzeug schreibt den Abschlussbericht zuerst nach _runtime/<welle>_sub_bericht.md, dann den Chat-Rücklauf; read-only Helfer ausgenommen."
type: feedback
lagen:
  - Während ein Helfer läuft oder zurückkommt
bindung: P2
maschinell geprüft: ""
---

**Kern-Regel (set-übergreifend verbindlich):** Bei **jedem** Subagent-Dispatch an einen Helfer mit Schreibwerkzeug schreibt der Subagent seinen **vollständigen** Abschlussbericht **ZUERST in eine Datei** — erst danach gibt er an den Router zurück. Der Chat-Rücklauf eines solchen Helfers ist nur **Echo/Destillat**, nie der einzige Ort seines Berichts. **Die Reihenfolge ist der Kern:** Datei = Schritt 1, Chat = Schritt 2. Umgekehrt kann das Harness-Sitzungslimit den Bericht kappen, bevor er die Datei erreicht (belegt ein Fall: `PC-70`, siehe Herkunft). Ausnahme: Ein read-only Helfer ohne Schreibwerkzeug (Späher `ks-recon-*`; `AGENTS.md` §„Least Privilege für Agents“, `.claude/agents/*.md` `tools:`) schreibt keine Datei; sein Rücklauf an den Router ist sein Bericht, und der Router legt ihn nicht selbst ab (`AGENTS.md` §„Der Router erzeugt nichts“).

**Ort:** `_runtime/` — der **unversionierte** Wegwerf-Ort (SYS-REPO-RUNTIME-01/A1, `docs/tech/LIESMICH_runtime.md`). Sub-Berichte gehören nach `_runtime/` (Hausordnung `plan_doc_hausordnung.md` §1, Zeile `_runtime/*`).

**Namensschema:** `_runtime/<welle>_sub_bericht.md`.

**Chat = Echo:** Im Hauptchat nur Status (🟢/🟡/🔴) + 1-2 Zeilen Substanz + **Pointer auf die Datei**. Kein Volltext-Bericht im Chat.

**Why:** Wird der Bericht **zuerst** in die Datei geschrieben, erreicht ihn das Sitzungslimit nicht mehr.

**Abgrenzung / Verwandt:**
- `feedback_effizienz_disziplin.md` Sektion C regelt die **Token-/Hauptchat-Effizienz** (im Chat nur Kurz-Status statt Volltext). **Selbe Datei-Ablage (`_runtime/`), andere Wurzel:** dort Effizienz, **hier Persistenz + Reihenfolge** (Bericht überlebt das Sitzungslimit, weil er zuerst geschrieben wird).
- `feedback_subagent_brief_nicht_in_hauptchat.md` regelt die Gegenrichtung (Brief-Volltext geht in den Agent-Tool-Call, nicht in den Chat).
- `feedback_tool_output_sichtung.md` — Sub-Notification > 30 Z. → Volltext nach `_runtime/`, Hauptchat nur Destillat.
- `plan_doc_hausordnung.md` — `_runtime/` ist der unversionierte Wegwerf-Ort für flüchtige Sub-Berichte.

**Herkunft (ungeprüfte Praxis, 2026-09-06):**
Belegfall `PC-70` — ein fertiger Subagent-Bericht starb am Harness-Sitzungslimit („session limit reached" statt Inhalt), das anschließende Audit lief ins Leere.
Alter Wortlaut der Wurzel-Zeile: „**Wurzel:** SYS-LAUFBERICHT-01 W4 (Strang C), 2026-09-06.“
Alter Wortlaut der Orts-Zeile (`plan/` ist abgeschafft, Ort heute `_runtime/`): „**Ort:** `_runtime/` — der **unversionierte** Wegwerf-Ort (SYS-REPO-RUNTIME-01/A1, `docs/tech/LIESMICH_runtime.md`). **AUSDRÜCKLICH NICHT `plan/temp_reports/`** — auch dieser Ort ist seit A2 gitignoriert (`.gitignore:97`); neue Dateien dort reisen nicht mit, verfolgt bleiben nur Alt-Dateien. Sub-Berichte gehören nach `_runtime/` (Hausordnung `plan_doc_hausordnung.md:17-18`).“
Alter Wortlaut der Hausordnungs-Zeile unter Abgrenzung: „- `plan_doc_hausordnung.md` — beide Orte sind gitignoriert; `_runtime/` trägt flüchtige Sub-Berichte, `temp_reports/` nur noch verfolgte Alt-Dateien und neue lokale Wegwerf-Dateien.“

Alter Wortlaut (W6-E3b 2026-11-30): Ende der Beschreibung „… sonst kappt das Harness-Sitzungslimit den Bericht (Belegfall PC-70). SYS-LAUFBERICHT-01 W4, 2026-09-06.“ · Why-Zeile: „Wurzel-Analyse: `_archive/vorhaben/KONZEPT_SYS-LAUFBERICHT-01.md` §1c (Strang C).“ · Zeile „`plan_doc_hausordnung.md`“ unter Abgrenzung: „… flüchtige Sub-Berichte; den Ordner `plan/` mit `temp_reports/` gibt es nicht mehr.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Fallgeschichte im Konjunktiv, Ausnahme (ii)): „Wäre der Bericht **zuerst** in die Datei geschrieben worden, hätte das Limit ihn nicht mehr erreicht.“ (Fall `PC-70` oben).
Abgelöst am 2026-12-01 (W7-E3b), Grund: Schreibwerkzeug fehlt den read-only Helfern: Späher `ks-recon-*` und `ks-code-auditor` führen nur Lese-Werkzeuge (`Read`/`Grep`/`Glob`, teils `Bash` oder `WebFetch`/`WebSearch`), kein `Write`/`Edit` (`.claude/agents/ks-recon-*.md` und `.claude/agents/ks-code-auditor.md`, Zeile `tools:`; `regeln/router_fuetter_fleet_spaeher.md`, Abschnitt „4. Verbots-Liste“ Punkt 7: „kein Schreiben“, „Sub-Output bleibt Befund“), der Kern verlangt „Auditoren/Prüf-Subs read-only“ (`AGENTS.md:64 @ c99e320a8c`) und „Der Router erzeugt nichts“ (`AGENTS.md:80 @ c99e320a8c`); ein Bericht-zuerst-in-Datei „bei jedem Subagent-Dispatch“ ist für sie nicht erfüllbar und nennt keinen Schreiber; alter Wortlaut (Beschreibung, Satzanfang): „Bei jedem Subagent-Dispatch (set-übergreifend) schreibt der Sub seinen vollständigen Abschlussbericht ZUERST nach _runtime/<welle>_sub_bericht.md, erst danach der Chat-Rücklauf (nur Echo/Destillat + Pointer).“ · alter Wortlaut (Kern-Regel, erster Satz): „Bei **jedem** Subagent-Dispatch schreibt der Subagent seinen **vollständigen** Abschlussbericht **ZUERST in eine Datei** — erst danach gibt er an den Router zurück.“
Abgelöst am 2026-12-01 (W7-E3b Audit R1), Grund: die Ausnahme für read-only Helfer stand vor „Der Chat-Rücklauf ist nur Echo/Destillat, nie der einzige Ort des Berichts“ und widersprach ihm für diese Helfer; die Echo-Pflicht gilt jetzt ausdrücklich für schreibende Helfer; alter Wortlaut (Kern-Regel): „**Kern-Regel (set-übergreifend verbindlich):** Bei **jedem** Subagent-Dispatch an einen Helfer mit Schreibwerkzeug schreibt der Subagent seinen **vollständigen** Abschlussbericht **ZUERST in eine Datei** — erst danach gibt er an den Router zurück. Ausnahme: Ein read-only Helfer ohne Schreibwerkzeug (Späher `ks-recon-*`, `ks-code-auditor`; `AGENTS.md:64 @ c99e320a8c`, `.claude/agents/*.md` `tools:`) schreibt keine Datei; sein Rücklauf an den Router ist sein Bericht, und der Router legt ihn nicht selbst ab (`AGENTS.md:80 @ c99e320a8c`). Der Chat-Rücklauf ist nur **Echo/Destillat**, nie der einzige Ort des Berichts. **Die Reihenfolge ist der Kern:** Datei = Schritt 1, Chat = Schritt 2. Umgekehrt kappt das Harness-Sitzungslimit den Bericht, bevor er die Datei erreicht.“
Abgelöst am 2026-12-02 (W8), Grund: die Ursache stützt sich auf einen Belegfall (`PC-70`, Herkunft oben); „kappt“ gilt für diesen Fall, nicht als Regelmäßigkeit; alter Wortlaut: „Umgekehrt kappt das Harness-Sitzungslimit den Bericht, bevor er die Datei erreicht.“ · Beschreibung: „Datei = Schritt 1, Chat = Schritt 2 — sonst kappt das Harness-Sitzungslimit den Bericht.“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „(Späher `ks-recon-*`, `ks-code-auditor`; `AGENTS.md`“
