#!/bin/sh
# SYS-03a / W-SPERRABRISS-E4N: prueft, ob der Git-Hook-Pfad scharf ist (gegen "still toter Hook").
# Der fruehere Secret-Canary (Dummy-Secret durch den Pre-Commit-Wrapper) ist entfernt: er lief ueber
# den frueheren Zweig-Waechter und war vom aktuellen Zweig abhaengig. Geprueft wird nur noch, dass
# core.hooksPath gesetzt ist und der Kern-Budget-Waechter kern_budget.py vorhanden ist.
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "kein Git-Repo"; exit 1; }
cd "$ROOT" || exit 1

echo "== core.hooksPath =="
HP="$(git config --get core.hooksPath 2>/dev/null || true)"
if [ -n "$HP" ]; then
    echo "OK: core.hooksPath = $HP (Hook scharf)"
    ACTIVE=1
else
    echo "WARN: core.hooksPath = '<nicht gesetzt>' -> Hook NICHT aktiv."
    echo "      Scharfschalten: git config core.hooksPath scripts/githooks"
    ACTIVE=0
fi

echo "== Kern-Budget-Waechter =="
if [ -f scripts/hooks/checks/kern_budget.py ]; then
    echo "OK: scripts/hooks/checks/kern_budget.py vorhanden."
else
    echo "FEHLER: scripts/hooks/checks/kern_budget.py fehlt -> commit-msg-Waechter waere wirkungslos!"
    exit 1
fi

[ "$ACTIVE" -eq 1 ] && echo "ERGEBNIS: scharf + Waechter vorhanden." || echo "ERGEBNIS: Waechter vorhanden, aber Hook-Pfad NICHT scharf (siehe oben)."
