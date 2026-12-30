# Chef-Lage — `scripts/chef_lage.py` (#4085, E1–E4)

`zeigen --json [--nr <nr>]` sammelt lesend höchstens drei neue Kandidaten (Rest bleibt neu).
`rueckstand` liest ausschließlich lokale Git-Stände. `vermerken <schluessel> --stand <s>
--urteil gemeldet|still|erledigt` schreibt nur den ausdrücklich beurteilten Meldestand.
`precheck` liefert 0 bei Neuem/Lesefehlern, 1 ausschließlich bei bestätigtem Nichts;
als letzte Handlung startet es den abgelösten `nachziehen`-Prozess. Dieser wartet das
Torende ab und nutzt unverändert `_pr_nachzug_unter_g` unter Sperre G. Tabellen
`chef_gemeldet`, `chef_nachzug`, `chef_weckbefund` sind additiv in worker.sqlite,
SCHEMA unverändert. Werte und Quellen stehen am Modulkopf. Keine Live-Umstellung (E5).

**Zwei Orte und Ticket-Repo (#5849):** Rückstand und Nachzug gelten für dieselben Orte wie die
Vorprüfung der übrigen Wecker (`worker_automationen._precheck_orte()`): Werkzeug-Ort (Schlüssel
`werkzeugort`), dann Auftrags-Ort (`hauptordner`); beim ersten nicht nachziehbaren Ort ist Schluss;
der Grund steht nur an dem Ort, der ihn verursacht hat, ein nicht erreichter Ort heißt „nicht versucht“.
Bei nur einem Ort bleibt alles wie bisher. Der Hintergrund-Nachzug wird je Ort nach 600 s (`NACHZUG_FRIST_S`, ⚠ BAUCH) beendet, bei zwei Orten also erst nach insgesamt 1200 s. Die Ticket-Abfragen nennen `--repo` mit
`welle_merge.TICKET_REPO`; alle Leser-Kinder erben `GH_REPO` mit demselben Wert.
