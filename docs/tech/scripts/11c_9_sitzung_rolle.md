# Rollenwerte-Blatt — `scripts/sitzung_rolle.py`

Herkunft: E1d, #4834, neu 2026-12-18 (Hans' Wort, Ticket #4712).

- **Zweck:** die eine Stelle für die Rollenwerte einer Ticket-Sitzung: innen gelten nur `manager`, `planer`, `ticket`; die alten Werte `chef`/`mini` und die Auftragsdatei-Anfänge „Chef:“/„Mini:“ werden an den Einlese-Grenzen gelesen und übersetzt (`rolle_normalisieren`, `rolle_normalisieren_schalter` für argparse, `rolle_aus_auftragstext`); `rolle_draht` ist die einzige Rück-Übersetzung (Draht zu einem anderen Rechner: Alt-Wert, Rückbau E1e). Nur Standard-Bibliothek (`re`, `argparse`), kein Git.
- **Aufruf:** kein eigener Aufruf; Import durch `nachzug.py`, `ticket_sitzung.py`, `orca_ticket.py`.
- **Dry-run:** entfällt (reine Funktionen).
- **Risiko:** ein unbekannter Wert endet laut (`ValueError`, am Schalter Exit 2); eine Auftragsdatei ohne bekannten Anfang liefert `None` (nie eine Rolle raten).
- **Rollback:** Datei und ihre Importe zurücknehmen (ein Commit, E1d).
- **Beispiel:** `python -c "import sys; sys.path.insert(0,'scripts'); import sitzung_rolle as s; print(s.rolle_normalisieren('mini'), s.rolle_draht('planer'))"` → `planer mini`.
