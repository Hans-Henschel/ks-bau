---
name: reference_cli_headless_stdin_devnull
description: opencode run + codex exec blockieren headless auf offenem stdin — Fütter-Weg via stdin schließen (< /dev/null / DEVNULL)
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

`opencode run` UND `codex exec` **lesen stdin** und **blockieren headless, solange stdin offen ist** — gemessen 2026-12-02 (opencode 1.19.6, codex-cli 0.172.0; offene Pipe, `timeout 25`): `opencode run` liefert nichts (`rc=124`), mit `< /dev/null` antwortet es nach 6 s (`rc=0`); `codex exec` meldet „Reading additional input from stdin...“ und kommt nicht weiter (`rc=124`), mit `< /dev/null` läuft es sofort weiter (im Test nach 1 s mit `rc=1`, weil das Testverzeichnis nicht vertraut war). Sieht aus wie „Modell/CLI-Unvermögen", ist bei offenem stdin aber ein **Aufruf-Fehler**.

**Fix beim manuellen Spike/Review über Bash:** stdin abklemmen — `opencode run -m … "PROMPT" < /dev/null` bzw. Codex per Pipe füttern (`cat BRIEF | codex exec -s read-only`). Belegt per kontrolliertem Experiment (nur stdin geändert → Sekunden-Antwort, RC=0); gemessen mit je einem Modell (opencode: `deepseek/deepseek-v4.1-flash`), ob andere Modelle oder Provider anders reagieren, ist nicht gemessen.

Der aktive `scripts/cli_adapter.py` führt headless CLIs mit geschlossenem stdin (Prompt per stdin, danach EOF: `scripts/cli_adapter.py:10,42`). Wenn eine Fremd-CLI headless „hängt/timeout", **zuerst stdin prüfen**, nicht Modell-Unvermögen annehmen ([[feedback_eigene_erklaerung_ist_hypothese_2026-09-09_claude-ext]]).

**Herkunft (ungeprüfte Praxis, 2026-09-25):** (Datum: frühester Git-Beleg `3aa8847d88` des Satzes „`backend_adapter.py` ist archiviert.“; Dateiname 2026-09-09 ist das Übernahme-Datum.) Umbau 2026-11-30: Abgelöster Zustand aus dem letzten Absatz (W6-E3b 2026-11-30, hierher verschoben; Beleg: `scripts/_archive/backend_adapter.py`): „`backend_adapter.py` ist archiviert.“
Abgelöst am 2026-12-02 (W8), Grund: F5: „kommt gar nicht bis zum Modell“ und „bricht nach Minuten mit rc=124 / 0 Byte ab“ hatten keinen Fundort; gemessen 2026-12-02 (`_runtime/W8/s8_messung.txt`): opencode 1.19.6 und codex-cli 0.172.0 liefern bei offener Pipe in 25 s nichts (`timeout` → rc=124), mit `< /dev/null` läuft opencode in 6 s (rc=0) und codex geht sofort weiter; alter Wortlaut: „`opencode run` UND `codex exec` **lesen stdin** und **blockieren headless, solange stdin offen ist** — der Prozess kommt gar nicht bis zum Modell, bricht nach Minuten mit `rc=124` / 0 Byte ab.“
Abgelöst am 2026-12-02 (W8), Grund: F7: „ist aber ein Aufruf-Fehler“ gilt gemessen für den Fall mit offenem stdin; andere Ursachen eines Hängens sind nicht ausgeschlossen (Zeile 14 sagt selbst „zuerst stdin prüfen“); alter Wortlaut: „Sieht aus wie „Modell/CLI-Unvermögen", ist aber ein **Aufruf-Fehler**.“
Abgelöst am 2026-12-02 (W8), Grund: F5: „modell-/provider-unabhängig“ ist breiter als die Messung (ein Modell je CLI: opencode mit `deepseek/deepseek-v4.1-flash`, `_runtime/W8/s8_messung.txt`); alter Wortlaut: „Belegt per kontrolliertem Experiment (nur stdin geändert → Sekunden-Antwort, RC=0); modell-/provider-unabhängig.“
