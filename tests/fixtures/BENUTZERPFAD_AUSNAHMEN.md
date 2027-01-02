# Benutzerpfad-Ausnahmen (Ticket #3236)

Warum es diese Datei gibt: Code-Zeilen mit einem festen Benutzerpfad (`C:/Users/<Name>/...`)
brauchen den Marker `# benutzerpfad-ok: <Grund>` direkt an der Zeile (oder in der Zeile
darüber — beides formt der Wächter `tests/test_benutzerpfad_waechter.py` +
`scripts/testgate_klassen.py:finde_benutzerpfade`). Dateien, die keine Code-Zeilen tragen —
Dokument- und Datenkopien, die nur gelesen werden — können den Marker nicht tragen. Sie
stehen hier. Abnahme:

```
git grep -n -i -E "users[/\]+hansh" -- tests/ scripts/
```

Jede Zeile des Treffers ist danach markiert oder steht in einer der Dateien unten.

## Dateien ohne Kommentar-Möglichkeit

- `tests/fixtures/zaehlung_tickets.json` — Datenkopie von GitHub-Issue-Körpern
  (Ticket-Stände); wird nur von Tests gelesen, nie ausgeführt.
- `tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-LANGSTACK-01.md` — Dokumentkopie (Plan-Doc).
- `tests/fixtures/t5e6_doc_kopien/Kalter_Stern_Erledigt_Archiv.md` — Dokumentkopie (Archiv).
- `tests/fixtures/t5e6_doc_kopien/MEMO_Pruefer-Ausfaelle.md` — Dokumentkopie (Ausfall-Memo).
- `tests/fixtures/cli_struct_20260901_claude_stream_stdout.jsonl` — Datenkopie eines
  CLI-stdout-Mitschnitts; wird nur gelesen.

Alle fünf: Dokument-/Datenkopien, nur gelesen, kein Lauf liest daraus ein Benutzerprofil.

- `scripts/ks_paths.py` (Zeile 5) — der Docstring erklärt den alten festen Pfad; in einen
  Docstring passt kein Marker-Kommentar, und die Zeile darf sich nicht ändern.
- `tests/fixtures/BENUTZERPFAD_AUSNAHMEN.md` — diese Liste selbst (Markdown, kein Code).
- `scripts/po_auszaehlung/README.md` — Herkunfts-Hinweis des Wegwerf-Ordners (Markdown, kein
  Code). Die 25 `.py` daneben tragen je Treffer-Zeile den Marker
  `# benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)`.
