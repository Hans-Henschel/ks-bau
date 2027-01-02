# Prüfer-Messung — `scripts/pruefer_messung.py`

- **Zweck:** Einen Modell-Zugang durch die vorhandenen Prüfstände führen und eine überprüfbare Tabelle erzeugen. Das Werkzeug ändert keine Modell-Karte und erteilt keine Freigabe. Quelle: `BAUPLAN_SYS-PRUEFER-01.md`, W-PRF-ABLAUF, Schwellen S1–S6.
- **Aufruf:** `python scripts/pruefer_messung.py vorbereiten|vorflug|messen|tabelle --help`.
- **Dry-run:** `vorflug --modell opencode:openai/gpt-6.1-terra` liest den Katalog und die Weg-Verträge, ohne CLI- oder Modellaufruf. Eine versionsabhängige Treue-Fähigkeit wird als ausstehende Startprobe angezeigt, nicht als gemessenes Können. Treue-Güte wird hier nicht gemessen.
- **Vorbereitung:** `python scripts/pruefer_messung.py vorbereiten` liest den eingefrorenen GO-Neigung-Satz aus dem Archiv `SNAPSHOT_TAR`, die vorhandenen Generation-4a-Texte aus dem Archiv `FALLTEXT_TAR` und rekonstruiert übrige saubere Texte mit dem bestehenden `stoff_aus_prompt`. Quellpfade: `--snapshot-tar`, `--falltext-tar`, alternativ `--snapshot-quelle` für einen bereits restaurierten Satz. Herkunft und Standardorte stehen als Konstanten im Skript. Ziel: `_runtime/gobias/faelle_20260924.json` und `_runtime/pruefreihe2/faelle_v4a/r1/`. `--snapshot-ziel`/`--falltexte-ziel` dienen isolierten Aufbauten. Vor irgendeiner Schreibung werden der Satz-Hash und alle 20 Text-Hashes geprüft. Bereits passende Dateien werden nicht beschrieben; Abweichung führt zu Exit 2. Die Kennlisten bleiben unverändert; deren historische Fall-Datei-Pfade werden nur im geladenen Lauf-Auftrag auf den restaurierten Ordner abgebildet.
- **Messung:** `python scripts/pruefer_messung.py messen --modell pi:openai/gpt-6.1-terra --max-usd 5 --effort medium`. `--max-usd` ist Pflicht, endlich und positiv. `--schritte review,gobias,fehlablehnen` wählt Schritte, nicht zusätzliche Messlogik. Eine Teilmessung erfüllt nicht sämtliche S1–S6. Der Standard fährt alle drei Schritte.
- **Kosten:** Zuerst drei GO-Neigung-Fälle als kostenpflichtige Probe; gemessene Sitzungs-Kosten werden auf 103 Aufrufe (3 Review, 80 unstrittige NO-GO, 20 saubere Fälle) hochgerechnet. Das ist eine Hochrechnung unterschiedlicher Aufgaben, kein garantierter Höchstpreis. Oberhalb des angegebenen Budgets startet kein Folgeschritt. Ohne lesbare Probe-Kosten stoppt der Ablauf ebenfalls laut, statt Geld als Null zu behandeln. Vorflug verwendet ausschließlich frühere Messungen gleicher Modell-Fassung, gleichen Zugangs und gleicher Denkstufe mit Quellenangabe; sonst „Messweg fehlt — Probe in messen“. Keine erfundene Token-Preistabelle.
- **Denkstufe:** medium; DeepSeek high; Sol low; wenn medium in der Harness-Leiter fehlt, high. Quelle: `feedback_denkstufen_pruefer_2026-10-28.md` und `eskalation.EFFORT_LEITER`. Explizites `--effort` wird gegen diese Leiter geprüft.
- **Ausführung:** Seriell, keine Stoppuhr (`timeout_s=0`, Lebenszeichen des Adapters). Review verwendet unverändert `score`, GO-Neigung die vorhandenen Filter und `laufe`, S6 den vorhandenen Prüfreihen-Läufer `pr2_laufe` mit Runde 1 und genau den 20 sauberen Fällen. Keine neue Prüfreihe. `pr2_abdichtung_stand` bleibt verbindlich: verweigerte und ohne ausdrückliche Zulassung nur teilweise belegte Wege werden nicht geöffnet. S6 zeigt dann den Grund wörtlich als „nicht messbar“, das Gesamturteil kann nicht „freigabereif“ sein. S1–S5 bleiben auswertbar.
- **Ergebnis:** Standard `docs/belege/pruefer_messung/<basismodell>_<weg>_<zeitpunkt>.json` plus gleichnamige `.md`, alternativ `--beleg-ordner`. Enthält Zahlen, gemessene Prüf-Arten, Fall-Satz-Hash, Quelle der Schwellen, Einzel-/Gesamturteil und Prüfziffer (erste 12 SHA-256-Zeichen des kanonischen JSON ohne Prüfziffer). Recall/Precision/F1 zeigen Mittel und beobachtete Spannweite der drei Läufe, ausdrücklich kein Konfidenzintervall; Fang/Fehl-Ablehnen zeigen Wilson-95 über `pr2_wilson`. Kosten fehlender Wege heißen „Messweg fehlt“. Konto-Ausfälle werden nur über den bestehenden herkunftsgesicherten `ist_anbieter_absage`-Nachweis aus S5-Zähler und -Nenner entfernt; unbelegte Ursachen bleiben Ausfälle. S6 zählt Kosten und Ausfälle aller Versuche, die Qualitätsquote aus den bestehenden endgültigen Urteilen.
- **S5-Ausfälle:** `lauf_fehler`, `unparsbar` und `betrieb` zählen je Aufruf als Ausfall, sofern `konto_ausfall` nicht durch den bestehenden Anbieter-Nachweis belegt ist. Belegte Konto-Ausfälle stehen getrennt und fehlen sowohl im Ausfallzähler als auch im Nenner; insbesondere bleibt `betrieb` ohne Konto-Beleg ein Ausfall. Review zählt unverändert nicht auswertbare Läufe ohne belegte Konto-Ursache als Ausfall. Urteil: „nicht freigabereif“ nur, wenn der Ausfallanteil und seine Wilson-95-Untergrenze über 0.10 liegen; über der Grenze ohne diesen Beleg „unklar“.
- **S1-Recall:** Unter 0.83 im Mittel heißt „unklar“; „nicht freigabereif“ nur, wenn alle 3 Läufe auswertbar sind und die Wilson-95-Obergrenze des besten Laufs (Treffer von `review.K` bekannten Fehlern) unter 0.83 liegt. **S2-Precision:** Unter 0.95 im Mittel heißt „unklar“; „nicht freigabereif“ nur, wenn alle 3 Läufe auswertbar sind und in jedem Lauf mit gemeldeten Zeilen (mindestens einem) die Wilson-95-Obergrenze (Treffer von gemeldeten Zeilen) unter 0.95 liegt.
- **S6-Mindestmenge:** `S6_MIN_BEWERTBAR = 20` · Quelle: Plan S6 und E3b, alle 20 sauberen Fälle der Generation 4a · Konsequenz: „erfüllt“ nur bei 20 bewertbaren Fällen und Punktwert ≤ 0.15. Weniger bewertbare Fälle ergeben höchstens „unklar (n=<k> von 20 bewertbar)“; liegt die Wilson-95-Untergrenze bereits über 0.15, bleibt „nicht freigabereif“ möglich. Verweigerte oder vorzeitig beendete Messwege bleiben „nicht messbar“. 19 belegte Konto-Ausfälle und ein GO erfüllen S6 nicht: S6 und das Gesamturteil bleiben „unklar“, sofern S1–S5 erfüllt sind. „freigabereif“ setzt weiterhin sämtliche erfüllten S1–S6 voraus.
- **Nachprüfung:** `python scripts/pruefer_messung.py tabelle --beleg <datei.json>` prüft zuerst die Prüfziffer, druckt dann die Tabelle; bei fehlender oder abweichender Prüfziffer Exit 2 mit Fehlermeldung. Rohantworten und Zwischenprotokolle liegen gitignoriert unter `_runtime/pruefer_messung/` bzw. den bestehenden GO-Neigung-Laufzeitorten.
- **Risiko:** `messen` verursacht echte Modellkosten, bereits die Probe. Fehlende Kosten verhindern den Hauptlauf. Eine Probe ist keine laufende Zahlungsobergrenze; unterschiedliche Aufgabengrößen und Prüfreihen-Wiederholungen können mehr kosten als hochgerechnet. Echte Läufe nur durch den beauftragenden Router. `vorbereiten`, `vorflug`, `tabelle` starten keine Modelle; Sicherungen werden nur gelesen.
- **Rollback:** Änderungen an den drei Werkzeugdateien über den Ticket-Weg zurücknehmen; erzeugte Belege bzw. Laufzeitordner bei Bedarf verschieben. Keine automatische Löschung, keine Kartenänderung zurückzunehmen.
- **Beispiel ohne Kosten:** `python scripts/pruefer_messung.py vorflug --modell opencode:openai/gpt-6.1-terra`.

## Prüf-Freigabe lesen — `scripts/pruef_freigabe.py` (#3299)

`freigabe_gueltig(basismodell, pruef_art, *, karte_pfad=None, wurzel=None, bestand_pfad=None)`
liefert `(bool, grund)`, `waechter(...)` liefert Befunde mit `severity`/`text`. Nur lesend, keine
Modellaufrufe und keine automatische Kartenänderung. Pflichtfelder eines Mess-Belegs:
`modell`, `pruef_arten`, `urteil`, `pruefziffer`; `modell` darf die rohe Modell-ID oder
das vom Mess-Schreiber erzeugte `cli:modell` enthalten. Nach Abtrennung des CLI-Präfixes
muss die Modell-ID in Tabelle B derselben Karte eindeutig zum Basismodell der Freigabe
gehören; ein Modell-ID-Suffix wie `:free` bleibt erhalten. Der Weg dient nur der Anzeige
und schränkt die Freigabe des Basismodells nicht auf den Messzugang ein (#3299 R2).
Prüfziffer: erste 12 SHA-256-Hex des kanonischen JSON ohne Prüfziffer (wie oben).
Bestand: eingefrorener JSON-Block in `docs/belege/pruefer_messung/bestand_2026-12-02.md`,
einschließlich Stichtag durch dieselbe Prüfziffer geschützt; keine dynamische Bestandserweiterung.
Karte Tabelle A: `Freigabe-Verweis: plan,audit: Mess-Beleg <relativer Pfad> · treue: Bestand Hans <Datum>`.
Bestand unter Schwelle bleibt wählbar, ohne `Behalten Hans <Datum>` hinter dem Mess-Beleg
meldet der Wächter rot. Neuaufnahme braucht je eingetragener Art einen gültigen Mess-Beleg
mit Urteil `freigabereif` oder `Hans-Wort <JJJJ-MM-TT>` (Hans' Entscheid #3299,
2026-12-03/04). Bei Hans-Wort bleibt das Modell für die genannten Arten wählbar;
der Auswahlgrund und der Wächter nennen „Neuaufnahme per Hans-Wort, ohne Messung“.
Check 27 meldet dies gelb mit Basismodell und Prüf-Arten, nicht rot. Für Bestand
ist Hans-Wort ungültig (rot); dort gilt weiterhin `Bestand Hans <Datum>`.
Ein freigabereifer Mess-Beleg kann Hans-Wort jederzeit ersetzen. Dieselbe Art
in Hans-Wort und Mess-Beleg zugleich ist dagegen ein doppelter Verweis (rot).
Ausgelassene Arten sind nicht wählbar, aber kein Wächterfehler.
Defekte Dateien/Prüfziffern und doppelte Prüf-Arten werden laut abgewiesen.

Hygiene **Check 27**, auch im Standardlauf: `python scripts/hygiene_checks.py --checks 27 --main-root <Worktree>`.
Rückbau nur zusammen mit den Auswahlfiltern; niemals die sechs Übergangsvermerke alleine entfernen.
`gegencheck.FREIGABE_PRUEF_ART` bildet Plan-verwandte Arten auf Plan ab; Audit/Treue bleiben eigenständig,
Smoke prüft nur den Adapter, ohne Güte-Belegfilter. Ohne Aufrufer-Art gilt Audit (#3299 R3).
`go_nachpruefung.modell_waehlen()` reicht die bekannte Art einschließlich `go_sichtung`
an die Eskalation weiter: beide benötigen Plan-, nicht Audit-Belege.
Gesetzte Prüfer (Overrides) und die abschließende Paarprüfung verwenden denselben
Belegfilter wie die Kandidatenwahl; ein Override ersetzt keinen fehlenden Beleg.

Isolierte Aufrufer speisen die Karten- und Belegquelle gemeinsam ein:
`karte_fn` plus `freigabe_fn(basismodell, art) -> (bool, grund)` an
`kandidaten_pruefer`, `waehle_pairing` und `assert_pairing_fremd`;
`cmd_check`/Ersatzkette reichen `args._freigabe_fn` durch alle Schlösser weiter.
Eine eingespeiste Kategorien-Karte ohne Verweis-Zellen schaltet den Filter **nicht**
automatisch ab: nur eine ausdrückliche Beleg-Injektion ersetzt den produktiven Leser.
Ohne Injektion bleibt die Prüfung gegen Karte, Bestandsliste und Mess-Belege scharf.
