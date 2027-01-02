---
name: feedback_pflicht_dokupflege_nicht_optional
description: "Pflicht-Doku-Pflege (erledigte Initiative-Punkte im Initiative-Memo abhaken, Ticket-Stand am Issue) nie als Folge-Option anbieten — einfach tun"
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

**How to apply:** Erledigte Initiative-Punkte im zugehörigen `MEMO_<Initiative>.md` als ✅ markieren (analog der schon erledigten Punkte) ist Pflicht-Pflege — sofort tun, den Nachzug an einen Hintergrund-Helfer beauftragen; nie als Option auflisten. Grund: Reiner Stand-Nachzug aus feststehenden Ergebnissen ist kein Bau und läuft lautlos, nie als Entscheidung im Chat (`AGENTS.md` §„Halte-Liste“). Das bearbeitende Set pflegt sein Memo im eigenen Ticket-Ordner; auf dem Ticket-Weg gibt es keine Dateisperren. Der Papier-Nachzug läuft als Teil des Ticket-PR und ersetzt keine inhaltlichen Entscheidungen. Veröffentlichung über den Welle-Abschluss, kein direkter origin-Push. Sibling zu [[feedback_router_autonomie_routine_tech]].

**Initiative-Abschluss als Trigger-Ereignis:** Wird eine Initiative vollständig (auch durch Verwerfen letzter offener Punkte), sind Referenz-Ernte, Archivierung und Plan-Nachzug fällige Pflichtarbeit — nicht als „später" vertagen. Das bearbeitende Set führt Referenz-Ernte, Archivierung und Plan-Nachzug seiner Initiative aus (Stand-Nachzug am Issue); das Schließen des Tickets macht der Delegator mit `python scripts/orca_ticket.py ende --ticket <nr>` (Halt 8, Kern `AGENTS.md` §„Halte-Liste“: bei Tafel `abschluss` `an` nur auf Hans' Wort), die Ticket-Sitzung meldet FERTIG nach oben. Braucht eine andere Ticket-Sitzung eine Übergabe, geht sie als Kommentar am Ziel-Ticket, die Zustellung macht der Herzschlag (`regeln/uebergabe-zwischen-ticket-sitzungen/feedback_uebergabe_nachricht_2026-11-10_ticket-1095.md`).

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
How-to-apply-Zeile, alter Wortlaut eines Satzes (überholt: `doc_sweep_engine.py` am 2026-11-04 entfernt): `doc_sweep_engine.py` ist set-frei, aber kein Ersatz für inhaltliche Entscheidungen.
Alter Wortlaut (überholt: `doc_sweep_engine.py` und `governance_engine.py` sind gelöscht, auf dem Ticket-Weg gibt es keine Dateisperren, Übergaben laufen als Ticket-Kommentar): „Das bearbeitende Set pflegt sein nicht fremd-gesperrtes Memo über den vorgesehenen Doc-Edit-Weg.“ und „Das bearbeitende Set führt seinen Abschluss über die geltende Engine aus; bei fremdem Lock wird die nötige Übergabe als konkreter Board-Vorschlag an das betroffene Set adressiert, nicht pauschal an Set-D.“
Aus dem Regelteil hierher verschoben, Beleg-Klammer: „(`doc_sweep_engine.py` ist entfernt, Beleg `docs/tech/scripts/6_doc_sweep_engine_entfernt_mit_w_abbau_4c.md`)“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „und [[_archive/feedback_fahrplan_protokoll_konsistenz]]“ (Verweis auf eine archivierte Regel, Ausnahme (c)) · „Set-D“ in „nicht als „Set-D später" vertagen“ und „, nicht pauschal an Set-D“ (Besitz-Etikett eines Sets, das es als Rolle nicht mehr gibt, Ausnahme (a)).
Zusatz am 2026-12-02 (W8), Grund: Der Satz nannte das Schließen durch den Delegator ohne den Halt des Kerns (`sed -n 23p AGENTS.md`: „(8) Schließen und Löschen eines Tickets durch den Delegator … bei Tafel `abschluss` `an` nur auf Hans' Wort“); ein Zeiger auf Halt 8 in den Satz eingefügt, kein Wort entfernt.
