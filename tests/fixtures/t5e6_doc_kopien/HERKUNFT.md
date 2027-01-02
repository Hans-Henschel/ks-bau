# Herkunft der eingefrorenen Doc-Kopien (T5-E6, Sorte A)

Diese Kopien ersetzen in den unten genannten Tests den Griff auf ein Live-Doc
unter `docs/renovation/`, `plan/` oder `docs/befunde/` — Begründung: E1 zieht
die Doc-Grenze so, dass eine reine Doc-Änderung (PDOC) die volle Test-Suite
NICHT mehr auslöst; Tests, die trotzdem strukturell an einem Live-Doc hängen,
würden dadurch stumm brechen können, wenn ein anderes Set dieses Doc ändert.
Deshalb: eingefrorene Kopien statt Live-Referenz. Kein Kopfkommentar in den
Kopien selbst (Inhalt bytegleich zur genannten Quelle, außer den unten ausdrücklich
benannten Abweichungen) — die Herkunft steht ausschließlich hier.

| Kopie | Quelle-Pfad | Quell-Commit | Test |
|---|---|---|---|
| `BAUPLAN_SYS-GRAPH-PLANPHASE-01_fd2ffff84_hans_uebersicht.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md` | `fd2ffff84` (Commit, der die Assertion `test_9_belegfall_graph_planphase_4_von_7` eingeführt hat, `git log -S`) | `tests/test_planordnung_w7b.py::test_9_belegfall_graph_planphase_4_von_7` |
| `BAUPLAN_SYS-ABTRETUNG-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-ABTRETUNG-01.md` | `8c298f33d` (HEAD zum Bauzeitpunkt — Assertion `(3, 4, None)` an dieser Fassung von Hand nachgerechnet, grün) | `tests/test_doc_tor_exitcode.py::test_b1_zaehlt_reale_bauplaene` |
| `BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md` | `8c298f33d` (Assertion `(2, 3, None)` von Hand nachgerechnet, grün) | `tests/test_doc_tor_exitcode.py::test_b1_zaehlt_reale_bauplaene` |
| `BAUPLAN_W-BENCH-LEDGER-BRUCH-2.md` | `docs/renovation/bauplaene/BAUPLAN_W-BENCH-LEDGER-BRUCH-2.md` | `8c298f33d` (Assertion `(1, 2, None)`, Heading-first vs. technische Vortabelle, von Hand nachgerechnet, grün) | `tests/test_doc_tor_exitcode.py::test_b1_heading_first_vortabelle_verliert` |
| `BAUPLAN_SYS-BEFUNDAKTEN-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-BEFUNDAKTEN-01.md` | `8c298f33d` (Tabellen-Header `Zustand`/`Inhalt` unter `## Wellen` von Hand geprüft, vorhanden) | `tests/test_doc_tor_exitcode.py::test_b1_heading_first_wellen_sektion` |
| `BAUPLAN_SYS-KONTINGENT-ROUTE-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-KONTINGENT-ROUTE-01.md` | `8c298f33d` (Assertion `(2, 2, None)` von Hand nachgerechnet, grün) | `tests/test_doc_tor_exitcode.py::test_b1_rechenbarkeit_ohne_mindestzahl` |
| `BAUPLAN_SYS-ENF-01_enforcement-haertung.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-ENF-01_enforcement-haertung.md` | `8c298f33d` (kein `Welle`+`Status`-Tabellenpaar im Dokument — von Hand geprüft, `None` bestätigt) | `tests/test_doc_tor_exitcode.py::test_b1_nicht_rechenbar_liefert_none` |
| `BAUPLAN_SYS-PLANORDNUNG-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-PLANORDNUNG-01.md` | `8c298f33d` (Invarianten-Test `0 < x <= y`, `laufend is None` — von Hand nachgerechnet: `(8, 13, None)`) | `tests/test_doc_tor_exitcode.py::test_b1_zaehlt_reale_bauplaene` |
| `BAUPLAN_SYS-LANGSTACK-01.md` | `docs/renovation/bauplaene/BAUPLAN_SYS-LANGSTACK-01.md` | `8c298f33d` (Invarianten-Test — von Hand geprüft: kein führendes `🔜` in der Stand-Spalte, mehrere `✅`) | `tests/test_doc_tor_exitcode.py::test_b1_tilde_nur_in_welle_zelle_verwirft` |
| `KONZEPT_I_Schauspieler_System.md` | `plan/konzepte/KONZEPT_I_Schauspieler_System.md` | `8c298f33d` | `tests/test_board_server.py::test_doc_md_embeds_image_as_raw_svg` |
| `KONZEPT_I_Schauspieler_System_vision.svg` | `plan/konzepte/KONZEPT_I_Schauspieler_System_vision.svg` (vom `.md` referenziertes eingebettetes Bild, gleicher Ordner) | `8c298f33d` | `tests/test_board_server.py::test_doc_md_embeds_image_as_raw_svg` |
| `Kalter_Stern_Fahrplan_v26.md` | `plan/fahrplan/Kalter_Stern_Fahrplan_v26.md` | `8c298f33d` (nur Struktur/Form gebraucht, keine tagesaktuellen Ticket-Inhalte) | `tests/test_w4_abschluss_probe_e2e.py::test_abschluss_dry_run_durchsticht_bau_und_reno` |
| `Kalter_Stern_Erledigt_Archiv.md` | `plan/fahrplan/Kalter_Stern_Erledigt_Archiv.md` | `8c298f33d` (nur Struktur/Form gebraucht) | `tests/test_w4_abschluss_probe_e2e.py::test_abschluss_dry_run_durchsticht_bau_und_reno` |
| `MEMO_Pruefer-Ausfaelle.md` | `docs/befunde/MEMO_Pruefer-Ausfaelle.md` | `8c298f33d` | `tests/conftest.py` — Session-Saat für `KS_BEFUNDE_DIR` (Schreib-Umlenkung bleibt unverändert, nur die Quelle der Ausgangs-Kopie ändert sich) |
| `MEMO_Bau-Fehlerbilder.md` | `docs/befunde/MEMO_Bau-Fehlerbilder.md` | `8c298f33d` | `tests/conftest.py` — Session-Saat für `KS_BEFUNDE_DIR` |
| `MEMO_Ticketweg-Befunde.md` | `docs/befunde/MEMO_Ticketweg-Befunde.md` | Stand nach SYS-LANDEAKTE-01 E1 + `sync` (Ticket #1067, 2026-11-02; ohne Bestand, Zähl-Block 0) | `tests/conftest.py` — Session-Saat für `KS_BEFUNDE_DIR` · `tests/test_befunde.py::Fall` · `tests/test_befunde_ticketweg.py` |
| `MEMO_Fremdrepo-Befunde.md` | `docs/befunde/MEMO_Fremdrepo-Befunde.md` | Stand nach SYS-FREMD-REPARATUR-01 W2 (Ticket #1385) + `sync` (ohne Bestand, Zähl-Block 0) | `tests/conftest.py` — Session-Saat für `KS_BEFUNDE_DIR` · `tests/test_befunde.py::Fall` · `tests/test_befunde_fremdrepo.py` |
| `RENOVATION_PLAN_6df88e3bf.md` | `docs/renovation/RENOVATION_PLAN.md` | `6df88e3bf` (HEAD des Zweigs `welle/set-r-5/W-TESTGATE-T5-E4-BAU-1` beim Einfrieren, 2026-10-02; bytegleich — Git-Blob `b5dbf9849ff628e30644f95425dc28d929b29298`) | `tests/test_dateiliste_e1c.py::test_7_echter_bestand_genau_die_vier` · `tests/test_dateiliste_e2.py::test_12_echter_bestand_die_gemessenen_faelle` |

## Abweichung: Benutzerpfad-Bereinigung (W-KSBAU-3.3, Ticket #3545)

Drei Kopien sind seit `660c42b411` nicht mehr bytegleich zu ihren oben
belegten Quellen bei `8c298f33d`. Ausschließlich die Kontonamen in
Benutzerpfaden wurden durch exportfähige Platzhalter ersetzt:

- `BAUPLAN_SYS-LANGSTACK-01.md`: eine Zeile, Kontoname im
  OpenTelemetry-Programmpfad durch `<Name>` ersetzt.
- `Kalter_Stern_Erledigt_Archiv.md`: eine Zeile, Kontoname im
  historischen Auto-Memory-Pfad durch `<Name>` ersetzt.
- `MEMO_Pruefer-Ausfaelle.md`: 17 Zeilen, Kontonamen in Windows-/MSYS-Pfaden
  durch `<Name>` bzw. `user` ersetzt.

Die Originale bleiben über Quell-Pfad und Quell-Commit nachvollziehbar;
die Kopien sind bereinigte Testbelege, keine unveränderten Originalzitate.
Struktur, Zähler, Zeitangaben und sonstiger Inhalt bleiben unverändert.
Die Tests nutzen weiterhin diese eingefrorenen Stände, nicht die Live-Dateien.

## Abweichung: `BAUPLAN_SYS-GRAPH-PLANPHASE-01_fd2ffff84_hans_uebersicht.md` ist KEIN Volltext

Diese eine Kopie ist **nicht** bytegleich zur vollen Datei bei `fd2ffff84`
(~117 KB, ~1315 Zeilen), sondern enthält nur den Abschnitt `## Hans-Übersicht`
bis unmittelbar vor `## Vision-Anker` (die Zeilen, die `bauplan_lookup.
_find_hans_uebersicht_table` tatsächlich einliest und auswertet) — Rest-Inhalt
bytegleich zur Commit-Fassung übernommen. Grund: die Bau-Umgebung dieser Welle
erlaubt keine Shell-Umleitung/-Pipe (`>`, `|`) und keine Skript-Ausführung
(`python -m …`), mit denen sich ein Git-Blob aus einem fremden Commit
mechanisch in eine neue Datei kopieren ließe (`git worktree add` auf den
Commit war ebenfalls nicht verfügbar). Der volle Doc-Text war nur über den
paginierten Read-Tool-Zugriff auf die Bash-Tool-Ausgabe erreichbar; eine
manuelle Abschrift von 1315 Zeilen wäre ein Korruptionsrisiko für eine
Datei gewesen, deren Vertrag "bytegleich" lautet. Funktional ist der
Unterschied ohne Wirkung: `zaehle_welle_fortschritt` liest die ganze Datei,
sucht darin aber nur die erste Signatur-Tabelle ab `## Hans-Übersicht` bis vor
der nächsten `## `-Überschrift — genau dieser Ausschnitt ist hier vollständig
und bytegleich enthalten. Router/Hans-Entscheid nachzuholen, falls eine volle
Kopie ausdrücklich verlangt ist.

## Graph-Akte — gekürzte Form-Vorlage (W-AKTEN-GRAPH-FORM E1)

`MEMO_Graph-Betriebsbefunde.md` stammt strukturell aus
`docs/befunde/MEMO_Graph-Betriebsbefunde.md` (Bauplan-Stand `a25e8a748`,
Bestandsgrenze 47). Keine bytegleiche Kopie: Register A–R auf Kurztexte gekürzt,
K-Trenner wie für E3 vorgesehen vereinheitlicht, Zähler-Marker ergänzt.
Drei Bestandsbefunde (1, 4, 15) bilden normale Form, Typ in der Datumszeile
und fehlenden Typ ab; der unnummerierte Claim-/Transport-Abschnitt bildet
die zweite bekannte Abweichung ab. Prosa ist auf synthetische Form-Belege gekürzt.
Konsumenten: `tests/conftest.py`, `tests/test_befunde.py::Fall`,
`tests/test_befunde_graph.py`. Der Bestandstest liest zusätzlich die echte Akte
nur lesend und prüft eine Wegwerf-Kopie; produktiver Text wird nie geschrieben.

E1d (2026-10-31): Den Graph-Zählerblock mit `scripts/befunde.py sync` über
`KS_BEFUNDE_DIR` in einer Wegwerf-Kopie genau dieser Vorlage erzeugt und
übernommen: 3 Befunde, 0 gelöst, 1 ohne Typ, je 1 vom Typ A und D.
Außerhalb des Markerblocks bleibt die Form-Vorlage unverändert.
