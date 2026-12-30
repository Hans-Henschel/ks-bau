> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) (Zeile `SYS-BAUMODELLWAHL-01`) · 🧭 **Bauplan:** [BAUPLAN_SYS-BAUMODELLWAHL-01](../../_archive/vorhaben/BAUPLAN_SYS-BAUMODELLWAHL-01.md) · **Konzept (warum/was):** [KONZEPT_SYS-BAUMODELLWAHL-01](../../_archive/vorhaben/KONZEPT_SYS-BAUMODELLWAHL-01.md)

# REFERENZ — SYS-BAUMODELLWAHL-01 Welle 0: Runner-Fähigkeits-Kartierung der KS-Rollen

> **Typ:** Referenz (Nachschlagewissen, kein Bauplan) · **Bearbeiter:** set-r-9 · **Stand:** 2026-08-28 · **Status:** Welle-0-Ergebnis (read-only, belegt).

## Worum es geht (Hans-Ebene)

Für Welle B (der native Claude-Dispatch soll sich auflösen) mussten wir belegen, welche KS-Rollen zwingend nativ auf Claude laufen und welche auf einem Fremd-CLI (OpenCode etc.) können. Ergebnis: **keine Rolle ist an Claude gebunden** — alle 16 sind am Spec-Stand Fremd-CLI-fähig. Der einzige reale Native-Vorteil ist kein Können, sondern eine Sicherheits-Garantie: die hook-erzwungene Geheimnis-Sperre bei Claude Code.

## Kern-Befund (⚠)

Die Annahme „native Claude-Subagents sind an Claude gebunden" ist **am Spec-Stand FALSCH**. Keine KS-Rolle nennt in ihrem Spec eine Claude-only-Fähigkeit (kein `computer`/Browser-Tool, kein `mcp__*`, kein Task-Tool, kein Artifact, kein Claude-Code-Skill als Rollen-Baustein).

**Beleg:** Grep nach `mcp__|computer_use|str_replace_editor|TextEditor|BrowserTool|artifacts|Task(` über `.opencode/` → keine Treffer. Alle Specs liegen in `.opencode/agent/*.md`, harness-neutral startbar (OpenCode: `--rolle <name>`) — Rollen-Index in `agents/_kernel.md` + `AGENTS.md`. Werkzeug-Rechte pro Rolle stehen im YAML-Frontmatter (`tools:` + `permission:`) und nutzen ausschließlich portable Primitive (`write/edit/patch/bash/webfetch` bzw. read-only) = die Fremd-CLI-Menge.

## Klassifikations-Tabelle

| Rolle | Betriebsart | Werkzeug-Rechte | Einstufung | Beleg |
|---|---|---|---|---|
| `ks-recon-kartograph` | read-only Späher | Read/Grep/Glob | Fremd-CLI-fähig | ks-recon-kartograph.md:5-15,43 — nur portable Leser-Tools |
| `ks-recon-existenz` | read-only Späher | Read/Grep/Glob | Fremd-CLI-fähig | ks-recon-existenz.md:5-15,42 |
| `ks-recon-schema` | read-only Späher | Read/Grep/Glob | Fremd-CLI-fähig | ks-recon-schema.md:5-15,42 |
| `ks-recon-abhaengigkeit` | read-only Späher | Read/Grep/Glob (bash=false) | Fremd-CLI-fähig | ks-recon-abhaengigkeit.md:5-15,42 — liest seit W-ABBAU-9 keine Sperrtafel mehr |
| `ks-recon-direktiven` | read-only Späher | Read/Grep/Glob | Fremd-CLI-fähig | ks-recon-direktiven.md:5-15,42 |
| `ks-recon-historie` | read-only + lese-git | Read/Grep/Glob + Bash (nur git log/show/diff/blame) | Fremd-CLI-fähig | ks-recon-historie.md:5-15,42-43 — Standard-git, portabel |
| `ks-recon-empirie` | read-only + Mess-Lauf | Read/Grep/Glob + Bash (nur Test/Mess) | Fremd-CLI-fähig | ks-recon-empirie.md:5-15,42-43 — pytest/python |
| `ks-recon-api` | read-only + nur Fetch | Read/Grep/Glob + WebFetch/WebSearch | Fremd-CLI-fähig | ks-recon-api.md:5-15,41 — webfetch existiert im OpenCode-Frontmatter |
| `ks-code-auditor` | archiviert (#3639 W-AR-7, 2026-12-30) | — | — | Rolle im Archiv des Papier-Repos; Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02` |
| `ks-plan-skeptiker` | Konzept-Verifikator, read-only + Shell | Bash=true, write/edit/patch=false | Fremd-CLI-fähig | ks-plan-skeptiker.md:5-15; Panel-Judge-JSON (:151-155) tool-neutral, von panel_tally.py geparst |
| `ks-pruefer` | Prüfer f. gegencheck/kontra | Bash=true, write/edit/patch=false | Fremd-CLI-REQUIRED (de facto) | ks-pruefer.md:1-15,23-24 — von gegencheck.py/kontra.py als Direct-CLI gestartet; Kern verlangt zwei nativ-FREMDE Prüfer, läuft schon nicht-nativ |
| `ks-backend-generation` | Builder | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-backend-generation.md:5-15 — portable |
| `ks-regie-agent` | Builder | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-regie-agent.md:5-15 |
| `ks-dna-system` | Builder | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-dna-system.md:5-15 |
| `ks-knowledge-personas` | Builder (Sprache) | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-knowledge-personas.md:5-15 — Persona-Schutz ist Prosa-Regel, kein Tool-Binding |
| `ks-dossier-composite` | Builder | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-dossier-composite.md:5-15 |
| `ks-cutter-resolve` | Builder | write/edit/patch/bash/webfetch=true | Fremd-CLI-fähig | ks-cutter-resolve.md:5-15 — DaVinci-Bridge ist Python/Bash-seitig |

**Zähl-Übersicht:** Claude-only (harness-gebunden): **0** · Fremd-CLI-fähig: **16** · unklar: 0 harte Fälle, 0 Adaptions-Vorbehalte (archivierte Rolle nicht mitgezählt).

## Zwei Vorbehalte (die Welle B lösen muss)

1. **Auditor-Env-Var:** Gegenstand entfallen, `ks-code-auditor` ist archiviert (#3639 W-AR-7). Der Park `SYS-AUDITOR-ENVVAR-01` ([PARK-29](./REFERENZ_Park-Register.md)) ist damit ohne Gegenstand.

2. **Enforcement-Delta (der einzige echte Native-Vorteil):** Die read-only-/Secret-/Persona-/Mainfolder-Garantien sind bei Claude Code über PreToolUse-Hooks in `.claude/settings.json` mechanisch erzwungen (secret_read_block, persona_protect_block, mainfolder_write_block, stash_block, popup_block). Beim Fremd-CLI-Dispatch tragen das allein die OpenCode-Frontmatter-`permission:`-Blöcke. Für read-only-Rollen deckt das Frontmatter die Sperre; **die P0-Geheimnis-Sperrliste (`.env`/`*.key`/`*.pem`) ist bei Claude Code hook-erzwungen, im OpenCode-Frontmatter aber nicht explizit gelistet** — dort hängt sie an der Prosa. **Beantwortet (2026-08-29, Welle B): mechanisch, nicht Prosa.** Die Sperrmuster stehen an einer SSOT (`scripts/hooks/deny_policy.json`) und werden daraus für **beide** Werkzeuge generiert (`generate_deny_policy.py` → `.claude/settings.json` + `opencode.json` `permission.read`/`bash`, drift-gewacht); beim Fremd-Runner erzwingt der projekt-globale `opencode.json`-Block den Lese-Kanal nativ — er hängt nicht an der Rollen-Prosa —, der Shell-Kanal zusätzlich über das Plugin-Gate mit demselben Erkennungs-Kern. Laufzeit-Beweis ist der E3-Canary: ein (Runner, Rolle)-Paar gilt erst als secret-gehärtet, wenn der Canary den Block für `read` **und** `bash` real belegt hat (Quelle: Docstring `scripts/secret_haertung.py`).

## Was das für Welle B heißt

Der Dispatch ist **NICHT durch Fähigkeiten an Claude gebunden** — er kann sich auflösen. Die reale Hürde ist das Enforcement-Delta: Welle B verschiebt sich von „welche Rollen können weg?" (Antwort: **alle**) zu „wie garantieren wir die Secret-Härte auf dem Fremd-CLI?".

## Grenze des Befunds (ehrlich benannt)

Klassifiziert ist die **Tool-/Fähigkeits-Bindung am Spec-Stand** — NICHT die Modell-Qualität. Ob ein Fremd-CLI für Persona-Arbeit oder den Panel-Judge gleichwertigen Output liefert, ist Benchmark-/Router-Entscheidung, kein Capability-Binding, und liegt außerhalb dieser Kartierung.
