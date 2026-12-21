# Rollenwerte-Blatt — `scripts/sitzung_rolle.py`

Herkunft: E1d, #4834, neu 2026-12-18 (Hans' Wort, Ticket #4712).

- **Zweck:** die eine Stelle für die Rollenwerte einer Ticket-Sitzung: nur `manager`, `planer`, `ticket`, auch am Draht unverändert. `rolle_normalisieren` prüft Werte, `rolle_aus_auftragstext` liest nur die neuen Anfänge. Alte Anfänge liefern keine Rolle; `rolle_veraltet_aus_auftragstext` erkennt sie und `veraltet_zeile` nennt den gemeinsamen Hinweis samt gezieltem `sed -b -i`-Befehl. CLI-Schalter werden durch argparse `choices` geprüft. Nur Standard-Bibliothek (`re`, `shlex`), kein Git.
- **Aufruf:** kein eigener Aufruf; Import durch `nachzug.py`, `ticket_sitzung.py`, `orca_ticket.py`.
- **Dry-run:** entfällt (reine Funktionen).
- **Risiko:** ein unbekannter Wert endet laut (`ValueError`, am Schalter Exit 2); eine Auftragsdatei ohne bekannten Anfang liefert `None` (nie eine Rolle raten).
- **Rollback:** Datei und ihre Importe zurücknehmen (ein Commit, E1d).
- **Beispiel:** `python -c "import sys; sys.path.insert(0,'scripts'); import sitzung_rolle as s; print(s.rolle_normalisieren('planer'))"` → `planer`. Ein alter Wert löst `ValueError` mit der Liste `manager, planer, ticket` aus.
