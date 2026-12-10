---
name: Skill- und Agent-Pfade, Skill-Inhaltsregeln
description: "[P2] Wo Skills und Rollen-Adapter im Repo liegen und was in einen operativen Skill-/Agent-Body gehört (schlank: Ziel, Trigger, Ablauf, Stop-Regeln, Output, Checks; Mechanik bleibt als Zeiger draußen)."
metadata:
  type: regel
lagen:
  - Bei Skill-Edits
bindung: P2
maschinell geprüft: ""
---

# Skill- und Agent-Pfade, Skill-Inhaltsregeln

**Ort im Repo:** Claude-Code-Skills liegen unter `.claude/skills/<name>/SKILL.md`, die Rollen-Adapter unter `.claude/agents/ks-*.md`. Claude Code lädt sie als Projekt-Skills und -Rollen ohne Namens-Vorsatz. Sie stehen in Git, kommen mit jedem Ticket-Ordner mit und sind über `git revert` rückholbar. Die kanonische Rollen-Substanz bleibt in `.opencode/agent/<rolle>.md`; der Adapter zeigt nur darauf.

**On-Demand-Werkzeuge:** Mechanik-Substanz liegt im Programm (Katalog: `docs/tech/SCRIPTS.md`); der genannte Claude-Skill ist der dünne Adapter darüber:
- Start einer Ticket-Sitzung → `orca_ticket.py auf <nr>` (Fremd-Weg: `orca_ticket.py auf --titel "<Titel>" --projekt <name> --eltern <nr>` (oder mit `--eigenstaendig`))
- Landen → `ticket_sitzung.py landen <nr>`
- Subagent-Briefing vor Dispatch → `brief_preflight.py` (Adapter: `ks-brief-build`)
- Session-Ende (Restkontrolle) → `ticket_sitzung.py landen` bzw. Stand-Notiz am Issue
- Plan-Start-Preflight/Skelett → `gate_vorflug.py`
- Hygiene-Wächter → `hygiene_checks.py`

## Skill-Inhaltsregeln

Was in einen operativen Skill-/Agent-Body gehört und was nicht:
- Operative Skill-/Agent-Prompts werden schlank gehalten. Grund: Der Skill ist nur der dünne Adapter; die Vertrags-Substanz steht in genau einer Regel (`AGENTS.md`, Kopf „Einzige Quelle“).
- Historische Begründungen, alte Vorfälle und lange Drift-Erklärungen gehören nicht in operative Skills/Agents.
- Operative Skills enthalten nur Ziel, Trigger, Ablauf, Stop-Regeln, Output und Checks. Alles andere — insbesondere Mechanik-/Vertrags-Substanz — bleibt draußen und wird als Vertrags-Zeiger auf die zuständige Regel in `regeln/` geführt (der Skill ist der dünne Adapter über der Vertrags-Substanz).
- Lange Begründungen werden ausgelagert (`docs/decisions/` · Archiv · `docs/vorhaben/`), nicht in den Skill-Body geschrieben.

**Herkunft (ungeprüfte Praxis, 2026-11-04):** (Datum: frühester Git-Beleg `e6431b2470` der Zeile „Start einer Ticket-Sitzung → `ticket_sitzung.py auf <nr>`“.) Umbau 2026-11-30: Abgelöster Start-Weg der Zeile „Start einer Ticket-Sitzung“: der frühere `ticket_sitzung.py auf <nr>` ist seit E7.11d archiviert (`scripts/ticket_sitzung.py` kennt kein Unterkommando `auf` mehr).
