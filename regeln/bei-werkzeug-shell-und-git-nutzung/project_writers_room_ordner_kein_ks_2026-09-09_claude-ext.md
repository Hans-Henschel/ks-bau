---
name: project-writers-room-ordner-kein-ks
description: "G:/00_AI_Projekte/_Archiv/03_Writers_Room/ (ab 2026-10-21) ist Hans' eigener separater Ordner — bleibt bestehen, gehört NICHT zu KS, nie löschen/anfassen; KS muss unabhängig davon laufen."
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

**Ort:** Der Writers Room liegt unter `G:/00_AI_Projekte/_Archiv/03_Writers_Room/` (Pfad gültig ab 2026-10-21). Der Schutz gilt dort unverändert: nie löschen, nie von KS-Arbeit anfassen, kein Laufzeit-Zugriff aus KS. Das Writers-Room-Plugin (`wr-*`) ist abgeschaltet und nennt noch den alten Standard-Pfad; beim Wieder-Einschalten den Pfad nennen.

`G:/00_AI_Projekte/_Archiv/03_Writers_Room/` (externer Writers-Room-Plugin-Vault) ist **Hans' eigener, separater Ordner**. Er **bleibt bestehen**, gehört NICHT zu KS und wird von KS-Arbeit aus **nie gelöscht/verschoben/„stillgelegt"** (der Umzug nach `_Archiv/` am 2026-10-21 war Hans' eigener Entscheid). Der Ordner ist für Hans ein eigener Ordner, der mit KS nichts zu tun hat; KS muss unabhängig davon laufen.

**Why:** Hans nutzt den Ordner als eigene Stoff-Werkstatt unabhängig von KS. Ein Ziel „Vault stilllegen“ ist damit **gegenstandslos/falsch** — NICHT weiterverfolgen, niemals als „Vault löschbar machen" framen.

**How to apply:** Ziel ist nie „Vault wegwerfbar machen", sondern **KS unabhängig machen** — KS darf zur Laufzeit nicht in den Ordner greifen, der Ordner bleibt unangetastet Hans' Sache. In diesem Repo greift kein Skript, Test oder Hook auf den Ordner zu (`grep -rIl "Writers_Room" scripts tests AGENTS.md .claude .opencode agents config` trifft nur Fixture-Kopien unter `tests/fixtures/t5e6_doc_kopien/`).

**Herkunft (Entscheidung mit Begründung, 2026-06-12):**
Klärung Hans 2026-06-12 (was „WR eigenständig“ WIRKLICH heißt): Konsequenz: alle WR-Skill-Bodies + alles von WR Referenzierte physisch nach `G:/01_Agent` kopieren, alle Code- UND Persona-Verweise auf die KS-internen Kopien umbiegen. Wurzel: „von Anfang an missverständlich gebaut" (Bau las Initiative-Direktive „Skill-Bodies wandern wie sie sind" als Live-Read aus dem Vault statt als Kopie nach KS).
Ort (Hans-Entscheid 2026-10-21): Der Writers Room wurde von `G:/03_Writers_Room/` nach `G:/00_AI_Projekte/_Archiv/03_Writers_Room/` archiviert. Das Verschieben ist Hans' Entscheid; „nie verschoben" war für diesen einen Umzug aufgehoben, für jeden weiteren gilt es. Wo im Text `G:/03_Writers_Room/` stand, ist ab 2026-10-21 der neue Pfad gemeint; der alte Pfad bleibt als Historie stehen.
Alter Wortlaut des Hans-Zitats im Absatz zum Ordner (Hans-Wort, Set-E): „Mehrfach betont (2026-06-11/12, Set-E), zuletzt mit Nachdruck: „ich will das nicht löschen, hab ich doch schon geschrieben!!!!! Das ist für mich ein eigener Ordner, der hat aber mit KS einfach nichts zu tun. KS muss unabhängig davon laufen."“
Alte Beschriftung der Entkopplungs-Aussage: „**Status 2026-06-25 verifiziert: Entkopplung ERLEDIGT.**“

Vollzugs-Satz aus der Zeile „How to apply“ (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): „Der frühere offene Fix (Skill-Bodies reinkopieren + Pfade umbiegen) ist abgeschlossen.“

W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Produkt-Stoff und Entstehung, Ausnahme (c)/(ii); `prompts/`, `wr_subagent_brief.py`, `tests/test_wr_no_vault_reference.py` und `project_i_wr_initiative_direktive` gibt es in diesem Repo nicht, `G:/01_Agent` enthält keine Dateien, nur leere Ordner unter `docs/` und `plan/`):
- Absatz „Was „WR eigenständig" WIRKLICH heißt“: „**Was „WR eigenständig" WIRKLICH heißt:** NICHT „KS von WR trennen". WR ist ein **eigener Raum INNERHALB des KS-Systems** (eigener Loader/Stream/Tab — schon erreicht, bleibt so). Gemeint ist: **lokal/physisch muss alles in `G:/01_Agent` laufen** — KS/WR darf zur Laufzeit NICHT in `G:/03_Writers_Room` greifen.“
- Why-Zeile, zweiter Satz: „Das alte Konzept §8 („Vault wertlos, abschalten") + die geparkte Welle W-WR-VR-1 („externen Vault stilllegen") sind damit **gegenstandslos/falsch** — NICHT weiterverfolgen, niemals als „Vault löschbar machen" framen.“
- How to apply, Zeilenende: „**Entkopplung ERLEDIGT (verifiziert).** Kein Live-Verweis auf `03_Writers_Room` mehr im Laufzeit-Code; WR-Skill-Bodies liegen als KS-interne Kopie unter `prompts/wr_skill_bodies/` (`wr_subagent_brief.py:40` `WR_SKILL_BODIES_ROOT`); Personas in `prompts/writers_room/`; erzwungen durch `tests/test_wr_no_vault_reference.py` (Lint: kein `03_Writers_Room`-String in Laufzeit-Dateien). KS läuft komplett für sich. Verwandt: [[project_i_wr_initiative_direktive]].“
- Pfadangabe im Regelteil vorher: `G:/03_Writers_Room/` (Zeilen Ort, Ordner-Absatz); abgelöst am 2026-12-01, Grund: der Pfad existiert nicht mehr (`ls G:/03_Writers_Room` fehlt), der Ordner liegt unter `_Archiv/`.
Abgelöst am 2026-12-02 (W8), Grund: F1/F6: der Regelteil sagte „nie … verschoben“ ohne die Ausnahme, die die Herkunft nennt („nie verschoben“ war für den einen Umzug aufgehoben, Hans-Entscheid 2026-10-21); `test -e G:/00_AI_Projekte/_Archiv/03_Writers_Room` OK, `G:/03_Writers_Room` fehlt; alter Wortlaut: „Er **bleibt bestehen**, gehört NICHT zu KS und wird **nie gelöscht/verschoben/„stillgelegt"**.“
