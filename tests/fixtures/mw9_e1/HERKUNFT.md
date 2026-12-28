# W-MW-9 E1/E3 — Herkunft der nativen Vorlagen

## Herkunft
Native Quelle vom 2026-12-28: `_runtime/2657/e1_mitschnitt/`
`{opencode_A2,opencode_B,pi_A,pi_B,claude_A,claude_B}/vorlage.jsonl`.
Feldzuordnung und echter Git-Diff: `BERICHT.md` in derselben Mitschnittwurzel.
OpenCode/Pi: commandcode/deepseek/deepseek-v4.1-flash;
Claude: claude-sonnet-5-6 (Quelle: Mitschnittbericht). OpenCode_A stammt aus A2.

## Bereinigung
HOME/CAPTURE/CONTROL, SESSION_01 und Fremdtexte >1600 Zeichen wurden an der
Quelle bereinigt. Behaltene Zeilen wortgleich, keine zusätzliche Feldkürzung.
Zeilenauswahl: OpenCode komplett; Pi Sitzung, Werkzeugstart/-ende,
Assistant-message_end, agent_settled; Claude system.init, assistant, user, result.
Mutationen erfolgen nur im Test; `wiedergabe.py` ist Python-Transport,
kein Mitschnitt. Synthetische Endegründe sind keine real beobachteten Abbrüche.

## Quellen der Ende-Gründe
- Native Ströme: OpenCode letzter `step_finish.part.reason=stop`;
  Pi letzter Assistant-`message.stopReason=stop` und `agent_settled.aborted=false`;
  Claude `result.stop_reason=end_turn`. Werkzeugschritte sind keine Enden.
- Pi: installierte `docs/message-types.md` (AssistantMessage) und
  `docs/json.md:166-170` (auto_retry_start/end), abgerufen 2026-12-28.
  length/deferred/toolUse sind dokumentierte Testmutationen.
- Anthropic **Stop reasons**, abgerufen 2026-12-28:
  https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons.md
  end_turn, stop_sequence, max_tokens, refusal sowie Kontext-/Pausenenden.
- AI SDK **generateText / Returns / finishReason**, abgerufen 2026-12-28:
  https://ai-sdk.dev/docs/reference/ai-sdk-core/generate-text
  stop, length, content-filter, tool-calls, error, interrupted, other.
  OpenCode-Feldzuordnung ist nativ belegt; negative Gründe nur Testmutationen.
- Vorrangige Urteilszuordnung: `_runtime/2657/briefe/vertrag_e1e3.md`,
  einschließlich Nachtrag Runde 6; OpenCode unknown bleibt wie bisher unbestimmt.

## Audit-Nachbesserung 138161dba45b
Vier neue Testfunktionen fahren unveränderte native Vorlagen mit gezielten
Mutationen über main → Pipe → Parser → Hülle, die Pfad-Lücke auch über build:
Unterhelfer/alte Schritte; bestätigtes Schreiben ohne Pfad-Feld; leere Antworten
bei Exit 0/9; OSError nach EOF mit schon gelesenem stderr (Pi auch Treue).
Die überlangen Diagnose-/Lückentests enthalten zusätzliche Varianten, keine
zusätzlichen Testfunktionen. Pi-Leerlauf folgt dem gelesenen `git show
3d7abff:scripts/cli_adapter.py`: length/deferred/toolUse bleiben unvollständig.
Schreibnamen: vorhandenes `SCHREIB_TOOLS` in
`scripts/vergleichslauf_p0_pruefer.py`, ergänzt um bereits im Adapter belegte
MultiEdit/NotebookEdit. apply_patch ist durch
`scripts/hooks/tests/test_opencode_gate_adapter.sh` (native Quelle im Kommentar)
belegt; Patch-Pfade werden absichtlich nicht extrahiert.
Synthetische Unterhelfer-/Ende-/Pfadmutationen sind keine neuen Mitschnitte.
Pflichtfelder je neuer Test-ID: `_runtime/2657/e1e3_BAUBERICHT_AKTUELL.md`.
