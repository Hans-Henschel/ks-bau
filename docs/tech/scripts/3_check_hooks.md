
- **Zweck:** meldet, ob der Git-Hook-Pfad scharf ist (`core.hooksPath` gesetzt, sonst Warnung mit dem Befehl zum Scharfschalten) und ob der Kern-Budget-Wächter `scripts/hooks/checks/kern_budget.py` vorhanden ist (fehlt er: Fehler, Exit 1, der commit-msg-Wächter wäre wirkungslos). Schutz gegen „Hook tut still gar nichts". Der frühere Secret-Canary und die Prüfung des Zweig-Wächters sind entfernt.
- **Aufruf:** `sh scripts/check_hooks.sh` · **Risiko:** keine (read-only).
