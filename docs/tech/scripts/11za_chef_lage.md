# Chef-Lage — `scripts/chef_lage.py` (#4085, E1–E4)

`zeigen --json [--nr <nr>]` sammelt lesend höchstens drei neue Kandidaten (Rest bleibt neu).
`rueckstand` liest ausschließlich lokale Git-Stände. `vermerken <schluessel> --stand <s>
--urteil gemeldet|still|erledigt` schreibt nur den ausdrücklich beurteilten Meldestand.
`precheck` liefert 0 bei Neuem/Lesefehlern, 1 ausschließlich bei bestätigtem Nichts;
als letzte Handlung startet es den abgelösten `nachziehen`-Prozess. Dieser wartet das
Torende ab und nutzt unverändert `_pr_nachzug_unter_g` unter Sperre G. Tabellen
`chef_gemeldet`, `chef_nachzug`, `chef_weckbefund` sind additiv in worker.sqlite,
SCHEMA unverändert. Werte und Quellen stehen am Modulkopf. Keine Live-Umstellung (E5).
