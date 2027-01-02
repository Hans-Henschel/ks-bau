#!/bin/sh
# W4 PreToolUse-Anlasser. Python ist eine bestehende Systemvoraussetzung.
# __file__-Pendant: Ort der Huelle, nie ein fremdes Git-Verzeichnis.
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if [ -z "$SCRIPT_DIR" ]; then
    printf '%s\n' 'vormerkung_fehler: Hook-Ort fehlt; weckt wie bisher' >&2
    exit 0
fi
# W9.6: stdout unveraendert zum Hook-Konsumenten, Meldungen nur auf stderr.
python "$SCRIPT_DIR/absender_vormerker.py"
STATUS=$?
if [ "$STATUS" -ne 0 ]; then
    printf '%s\n' 'vormerkung_fehler: Hook nicht gestartet; weckt wie bisher' >&2
fi
exit 0
