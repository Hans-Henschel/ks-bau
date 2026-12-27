# -*- coding: utf-8 -*-
"""W-B (#5428) - Start-Text fuer Claude-Sitzungen und Helfer (SessionStart/SubagentStart).

Reine Stdlib. Liest `hook_event_name` aus dem Hook-JSON auf stdin und gibt
`{"hookSpecificOutput": {"hookEventName": "<SessionStart|SubagentStart>", "additionalContext": <orte.start_text()>}}`
als ASCII-JSON aus. Andere Ereignisse, leerer Text und jeder Fehler bleiben stumm; immer Exit 0.

Anders als wieder_melder.py gibt dieser Melder auch fuer Unter-Agenten (`agent_id`) und bei
`KS_SELBSTLAUF_STILL=1` aus: die Orte sollen jede Sitzung und jeden Helfer erreichen.
Kein decision-Feld, kein systemMessage. Aufruf ueber scripts/hooks/orte_start.sh.
Selbsttest: tests/test_ort_waechter.py
"""
import contextlib
import io
import json
import os
import sys

_HOOKS = os.path.dirname(os.path.abspath(__file__))
_SKRIPTE = os.path.dirname(_HOOKS)
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

EREIGNISSE = ("SessionStart", "SubagentStart")


def _start_text():
    import orte
    text = orte.start_text()
    if isinstance(text, str) and text.strip():
        return text
    return None


def _protokoll_fehler(ereignis, daten, exc):
    """Stille Fehler-Notiz: auch waehrend `protokoll_schreiben` geht stderr ins Leere."""
    try:
        import orte
        with contextlib.redirect_stderr(io.StringIO()):
            orte.protokoll_schreiben(
                "fehler", None, werkzeug=ereignis, sitzung=daten.get("session_id"),
                helfer=daten.get("agent_id"), cwd=daten.get("cwd"), regel=None,
                grund=type(exc).__name__)
    except BaseException:
        pass


def _verarbeite():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        daten = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    if not isinstance(daten, dict):
        return 0
    ereignis = daten.get("hook_event_name")
    if ereignis not in EREIGNISSE:
        return 0
    try:
        text = _start_text()
    except BaseException as exc:
        _protokoll_fehler(ereignis, daten, exc)
        return 0
    if not text:
        return 0
    zeile = json.dumps(
        {"hookSpecificOutput": {"hookEventName": ereignis, "additionalContext": text}},
        ensure_ascii=True, separators=(",", ":"))
    sys.stdout.buffer.write((zeile + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


def main():
    try:
        return _verarbeite()
    except BaseException:
        return 0


if __name__ == "__main__":
    sys.exit(main())
