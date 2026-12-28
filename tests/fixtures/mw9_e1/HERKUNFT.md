# W-MW-9 E1/E3: Herkunft und RED-Bericht (#2657)

## Aktuell: Nachtrag Runde 4

Die folgenden Runde-1/2-Berichte sind historische Belege, keine aktuelle
Fehlergrund-Spezifikation. Vorrang hat `_runtime/2657/briefe/vertrag_e1e3.md`,
Nachtrag Runde 4. Aktueller Baubericht samt Testinventar, Baseline-Gegenproben
und Messungen: `_runtime/2657/r4_BAUBERICHT.md`.

Bereits erkannte Stromfehler behalten `*_unbekanntes_ereignis`, einschliesslich
Pi ohne `agent_settled` (Treue-Sonderfall unveraendert). Offene Werkzeuge und
Quittungen ohne Beginn sind allein kein Fehler; ohne Quittung kein Schreibbeleg.
Ein offenes Werkzeug verhindert weiterhin die Duldung eines Zusatzes; der
Adapter meldet dann den bisherigen Unknown-Grund. Kontra bleibt unveraendert.
`tests/test_cli_adapter_pi.py` und `tests/test_build.py` sind wortgleich zu
`3d7abff`; in den anderen vorhandenen Tests bleiben nur native Stromabschluesse
und das freigegebene E3-Beispiel `test_claude_erfundener_typ...` angepasst.
Abgenommene Beispiel-Pruefungen bleiben unangetastet; nur FV3 bekommt einen
OpenCode-Abschluss. Der Strom wird weiterhin einmal decodiert, keine neue Frist.

Rolle ks-maschine, Reminder, gilt-immer und Lage bei-skript-und-pruefer-bau
samt Testbau H1-H8/V1-V8 gelesen. CWD per git bestaetigt:
C:/ks/Bau_System.worktrees/2657; Basis bb21cf0. Modell: gpt-6.1-sol (PI_MODEL).
Nur Tests/Fixtures, kein Produktivbau, kein Commit.

## Herkunft
Native Quelle vom 2026-12-28: _runtime/2657/e1_mitschnitt/
{opencode_A2,opencode_B,pi_A,pi_B,claude_A,claude_B}/vorlage.jsonl;
Feldzuordnung und echter Git-Diff: BERICHT.md in derselben Mitschnittwurzel.
OpenCode/Pi: commandcode/deepseek/deepseek-v4.1-flash;
Claude: claude-sonnet-5-6 (Quelle: Mitschnittbericht). OpenCode_A kommt aus A2.
Bereinigung der Quelle unveraendert: HOME/CAPTURE/CONTROL, SESSION_01,
Fremdtexte >1600 Zeichen. Alle behaltenen Zeilen wortgleich, keine Feldkuerzung.
Nur Zeilenauswahl: OpenCode komplett; Pi Sitzung, Werkzeugstart/-ende,
Assistant-message_end, agent_settled; Claude system.init, assistant, user, result.
Mutationen nur im Test; wiedergabe.py ist Python-Transport, kein Mitschnitt.
Vertrag: _runtime/2657/briefe/vertrag_e1e3.md. Kein Widerspruch zum Strom.

## Verifikation
py_compile und pyflakes (Testdatei und Replay): Exit 0, jeweils keine Ausgabe.
pytest tests/test_mw9_e1_e3.py --durations=10 -q: 56 rot, 45 gruen, 37.59 s.
Gegenprobe pytest tests/test_cli_adapter.py -q -k "ereignis or huelle":
3 gruen, 291 abgewaehlt, 2.94 s. Keine Parallelisierung, kein Netz/Modellstart.
KS_PAPIER_ROOT auf den vom Auftrag benannten Papierordner gesetzt, da die
Voreinstellung ks-bau/_haupt.fremd fehlt. Keine offenen Aufbaufehler.
Fruehe eigene Aufbaufehler behoben: Rolle nach tmp_path kopiert, Replay-Daten
ueber KS_FAKE_CLI_ARGS (eigene ENV-Felder entfernt die Kind-Allowlist).
V5-Lastprobe bleibt vor Landung offen: absichtlich roter Testauftrag.

Testgrenzen: faengt Parserfakten, Huelle/Exit, E3-Einzelbedingungen, echte
build-Weitergabe (Adapter-Exit 0/1), Erhalt. Faengt nicht kuenftige Fremdformate,
Antigravity-Schreibfakten ohne Mitschnitt, gegencheck, E2/E4, eigenstaendige
Timeout-/OSError-Faktenhüllen. Replay schreibt 1/7/31/127-Byte-Stuecke
(Testparameter, kein Produktlimit); Pipe darf zusammenfassen. Kein Assert auf
zufaellige Paketierung, keine festen Wartezeiten, nur EOF-gesteuerte Kinder.

Nicht belegt: OpenCode/Claude max_tokens/length/refusal/content_filter weder in
vorhandenen Fixtures noch lokaler Programm-Doku gefunden, daher laut Auftrag
weggelassen, nicht erfunden. Pi hat length/deferred/toolUse, kein refusal.
Quelle: installierte Pi docs/message-types.md, AssistantMessage, voll gelesen;
Retry-Formen: docs/json.md:166-170. Pi-Fehlerurteil ist schon korrekt; seine
3 Kurzantworttests sind heute nur wegen fehlender Ende-Metadaten rot.

Write-Nachweis: JSONL/Replay atomic_write_text; Testdatei initial natives Write,
danach natives Edit + validate_code_write. Grosse Bash-Heredocs scheiterten vor
Write an Windows-Kommando-Laenge. Keine writes unter scripts.

## Testliste
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht
tests/test_mw9_e1_e3.py::test_beschaedigter_strom_bleibt_fehler
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile
tests/test_mw9_e1_e3.py::test_pi_neuversuch_mit_erholung
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter
tests/test_mw9_e1_e3.py::test_erhalt_leere_antwort_ist_fehler
tests/test_mw9_e1_e3.py::test_erhalt_teiltext_bleibt_raw_output
tests/test_mw9_e1_e3.py::test_ohne_abschluss_ist_kein_erfolg
tests/test_mw9_e1_e3.py::test_unbekannter_endegrund_ist_fehler
tests/test_mw9_e1_e3.py::test_erhalt_agy_ohne_unbelegte_fakten

## Naechstliegender vorhandener Test
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung | tests/test_cli_adapter.py::test_e3_claude_werkzeug_stream_endet_ok_kein_run_error | Fehler, den nur der neue faengt: Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides | tests/test_build.py::test_q2_run_adapter_liest_envelope_auch_bei_exit_1 | Fehler, den nur der neue faengt: Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg | tests/test_cli_adapter.py::test_t1267_rest_ohne_zeilenende_length_ist_fehler | Fehler, den nur der neue faengt: Pi-Urteil korrekt, Ende-Feld fehlt
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht | tests/test_cli_adapter.py::test_wkont_s2l_ueberlange_user_zeile_wird_geduldet | Fehler, den nur der neue faengt: Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_beschaedigter_strom_bleibt_fehler | tests/test_cli_adapter.py::test_wkont_s2l_gegenprobe_ohne_result | Fehler, den nur der neue faengt: Jede E3-Bedingung separat verletzt, drei Formate
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung | tests/test_build.py::test_adapter_file_evidence_comes_from_metadata_not_model_receipt | Fehler, den nur der neue faengt: Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts | tests/test_cli_adapter.py::test_e3_normallauf_assistant_in_raw_output_keine_doppel_antwort | Fehler, den nur der neue faengt: Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile | tests/test_cli_adapter.py::test_t1267_rest_ohne_zeilenende_stop_ok | Fehler, den nur der neue faengt: Letztes Ende fehlt trotz Erfolg und Replay-Stueckelung
tests/test_mw9_e1_e3.py::test_pi_neuversuch_mit_erholung | tests/test_cli_adapter.py::test_wfix12_retry_dann_text_wird_gelesen | Fehler, den nur der neue faengt: Pi statt OpenCode: Erholung korrekt, letztes Ende fehlt
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter | tests/test_build.py::test_q2_run_adapter_liest_envelope_auch_bei_exit_1 | Fehler, den nur der neue faengt: build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_erhalt_leere_antwort_ist_fehler | tests/test_pi_beispiele.py::test_pi_a6_pilotauftrag_ist_unterscheidbar_keine_nullausgabe_als_erfolg | Fehler, den nur der neue faengt: Leerer Replay bei drei Programmen, keine Fremd-CLI
tests/test_mw9_e1_e3.py::test_erhalt_teiltext_bleibt_raw_output | tests/test_cli_adapter.py::test_e2_gueltiger_text_dann_unknown_endet_run_error_nie_ok | Fehler, den nur der neue faengt: Drei native Schreibstroeme behalten Teiltext
tests/test_mw9_e1_e3.py::test_ohne_abschluss_ist_kein_erfolg | tests/test_cli_adapter.py::test_wkont_s2l_gegenprobe_ohne_result | Fehler, den nur der neue faengt: Fehlender Schluss allein ergibt faelschlich ok
tests/test_mw9_e1_e3.py::test_unbekannter_endegrund_ist_fehler | tests/test_cli_adapter.py::test_t1267_rest_ohne_zeilenende_length_ist_fehler | Fehler, den nur der neue faengt: Unbekannter nativer Grund ergibt faelschlich ok
tests/test_mw9_e1_e3.py::test_erhalt_agy_ohne_unbelegte_fakten | tests/test_cli_adapter.py::test_e3_agy_normallauf_agent_response_in_raw_output_keine_doppel_antwort | Fehler, den nur der neue faengt: Ohne Mitschnitt keine leeren E1-Fakten behaupten

## Rueckverfolgung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung | BAUPLAN W-MW-9, Beispiel 5 | „nennt er das benutzte Werkzeug und die belegte Änderung“
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides | BAUPLAN W-MW-9, Beispiel 1 | „nennt er Fehler, Werkzeug und belegte Änderung“
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg | BAUPLAN W-MW-9, Beispiel 2 | „gilt er nicht als gelungen“
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht | BAUPLAN W-MW-9, Beispiel 2 | „ein unwichtiger Zusatz zu einer vollständigen Antwort stört dagegen nicht“
tests/test_mw9_e1_e3.py::test_beschaedigter_strom_bleibt_fehler | BAUPLAN W-MW-9, Beispiel 2 | „eine abgeschnittene Antwort oder eine beschädigte Meldung“
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung | BAUPLAN W-MW-9, Vertrag, Leser und Rückweg | „Absicht ist keine Änderung“
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts | BAUPLAN W-MW-9, Ergebnis und Zusätze richtig melden | „doppelte Quittung verdoppelt keine Antwort“
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile | BAUPLAN W-MW-9, Ergebnis und Zusätze richtig melden | „letzte statt erste Quittung“
tests/test_mw9_e1_e3.py::test_pi_neuversuch_mit_erholung | BAUPLAN W-MW-9, Ergebnis und Zusätze richtig melden | „Retry-Erholung erhalten“
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter | BAUPLAN W-MW-9, Vertrag, Leser und Rückweg | „neue E1-Fakten weiterreichen“
tests/test_mw9_e1_e3.py::test_erhalt_leere_antwort_ist_fehler | BAUPLAN W-MW-9, Vertrag, Leser und Rückweg | „run_status“
tests/test_mw9_e1_e3.py::test_erhalt_teiltext_bleibt_raw_output | BAUPLAN W-MW-9, Beispiel 2 | „eine abgeschnittene Antwort oder eine beschädigte Meldung“
tests/test_mw9_e1_e3.py::test_ohne_abschluss_ist_kein_erfolg | BAUPLAN W-MW-9, Beispiel 2 | „gilt er nicht als gelungen“
tests/test_mw9_e1_e3.py::test_unbekannter_endegrund_ist_fehler | BAUPLAN W-MW-9, Ergebnis und Zusätze richtig melden | „unbekannter Stopgrund“
tests/test_mw9_e1_e3.py::test_erhalt_agy_ohne_unbelegte_fakten | BAUPLAN W-MW-9, Vertrag, Leser und Rückweg | „Unbekannt bleibt unbekannt“

## E1/E3-Bau: ergaenzte Quellen und Vertragsberichtigungen

Die RED-Zahlen und damaligen Belegluecken oben bleiben als Herkunft erhalten.
Im Bau nachgeholt, ohne Modell-/Programmstarts:
- Anthropic, **Stop reasons**, abgerufen 2026-12-28:
  https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons.md
  (`end_turn`: natuerliches Ende; `stop_sequence`: Stoppfolge;
  `max_tokens`: Antwortlimit erreicht; `refusal`: Antwort verweigert).
  Die HTML-Adresse gab zuerst HTTP 403; die offizielle Markdown-Fassung war erreichbar.
- AI SDK, **generateText / Returns / finishReason**, abgerufen 2026-12-28:
  https://ai-sdk.dev/docs/reference/ai-sdk-core/generate-text
  nennt `stop | length | content-filter | tool-calls | error | interrupted | other`.
  OpenCode-Mapping: native `step_finish.part.reason`, wie in opencode_A.jsonl;
  die beiden negativen Werte sind gezielte Testmutationen, kein real beobachteter Lauf.
- Neue Tests: `test_grund_fehlt_ist_kein_eigener_fehler` (fehlender Claude-Grund
  bleibt null), `test_max_tokens_und_refusal_sind_kein_erfolg` (vier Mutationen,
  Claude max_tokens/refusal, OpenCode length/content-filter; Teiltext und Belege bleiben).
- Freigegebene Berichtigung im Pi-Test `test_abgeschnitten_oder_verweigert_ist_kein_erfolg`:
  `toolUse` alt Ende-Grund toolUse, neu null (Vertrag: Werkzeug-Zwischenschritt ist kein Ende).
  Dessen drei Textfaelle und `test_pi_neuversuch_mit_erholung`:
  alt `fertig`, neu `fertig.`; Beleg pi_A.jsonl, letzte assistant message_end.
- Weitere Vertragswidersprueche in test_cli_adapter.py, test_cli_adapter_pi.py und test_build.py wurden
  gemaess allgemeiner Router-Freigabe berichtigt: kaputter/unvollstaendiger Strom
  bekommt nicht mehr den von kontra geduldeten `*_unbekanntes_ereignis`-Grund;
  `length` ist `antwort_abgeschnitten`; ein harmloser Zusatz mit spaeterem Resultat
  ist Erfolg. Zwei Erfolgsattrappen bekamen den nativen finalen step_finish(stop),
  eine Werkzeugattrappe part.id statt erfundenem part.callID. Rohpraefix-Diagnose
  wurde in Runde 1 durch Redaktion ersetzt; **durch Nachtrag Runde 2 zurueckgenommen**:
  Art/Laenge/gekuerzter Rohanfang bleiben wie zuvor, das Inhaltsverbot betrifft
  die drei neuen Felder und die neue Duldungs-Zeile. Der Runde-1-Bericht ist
  historisch; aktueller Nachweis: `_runtime/2657/r2_BAUBERICHT.md`.

## Nachbesserung Runde 2 (vorrangiger Vertragsnachtrag)

Rolle/Reminder/Regeln gelesen, CWD C:/ks/Bau_System.worktrees/2657 bestaetigt.
Bau-Modell gpt-6.1-sol; keine echten Programm-/Modellstarts, kein Commit/Landen.
Gueltige unbekannte Objekte behalten `*_unbekanntes_ereignis`, einschliesslich
Restzeilen ohne LF; nicht lesbare Zeilen/fehlender Abschluss/offenes Werkzeug
bleiben eigene Fehler. Ein unabhaengig offenes Werkzeug geht der Ausnahme vor;
der echte Kontra-Leser weist diesen zusaetzlichen Gegenfall weiterhin ab. Teilantwort mit innerem Fehler-Exit und ganz leerer Lauf
behalten den bisherigen Adapter-Exit/Status. Die Diagnose-Pruefung mit
`[Inhalt ausgelassen]` wurde zurueckgenommen, nicht der etablierte Diagnose-Vertrag.
Bestehende Ueberlang-Duldungen bleiben: Claude/OpenCode koennen eine Quittung
verlieren; der Aufruf bleibt dann `offen`, ohne Schreibbeleg, bei sauberem Ende
kein neuer Fehler. Pi duldet nur `agent_end`, keine Werkzeugquittung; Gegenfall
bleibt `pi_antwort_zu_lang`. Kein neues Limit, keine neue Frist, ein Decode.

Testliste:
- tests/test_mw9_e1_e3.py::test_geduldete_ueberlange_quittung_bleibt_erfolg
- tests/test_mw9_e1_e3.py::test_unbekanntes_objekt_behaelt_heutigen_grund

Verify RED auf Runde-1-HEAD: 8 rot/1 gruen, danach alle neun gruen.
W-MW-9 insgesamt 124/124 gruen (zuletzt 39,38 s, --durations=10). Alle 27 angeforderten
Dateien plus W-MW-9 in kleinen Teilen ausgefuehrt (ein Prozess zugleich, groesster
Teil 69,93 s). Zusammengesetzter Schlussstand: 1571 gruen, 13 vorbestehend rot,
2 unveraenderte Live-Konto-Skips. Die 13 Kontra-Papierfehler sind erneut mit
`git show 3d7abff:scripts/{cli_adapter,build,kontra}.py` nachgewiesen; keine
fachfremde Reparatur. Kein Alles-gruen behauptet. Alle geaenderten Python-Dateien
py_compile/pyflakes Exit 0. Vollstaendige Testaenderungsliste mit Alt/Neu/Grund:
`_runtime/2657/r2_testinventar.md`; Bericht: `_runtime/2657/r2_BAUBERICHT.md`.
Orts-Attrappe und zwei weitere Build-Erfolgsstroeme nur um nativen Abschluss
ergaenzt, Assertions unveraendert. build.py-Weitergabe bereits korrekt, hier
unveraendert; verbotene Skripte/Hooks/Einstellungen und Agy unveraendert.

Groesster Mitschnitt pi_B, 127004 Byte/74 Zeilen: gepaarte Parser-Mediane
1,17666/1,20485 ms (+2,40 %); vorherige Paarmessung -2,62 %, fruehe ungewaermte
Probe +43,6 % (alle Rohwerte erhalten). Kein belastbarer deutlicher Mehrverbrauch
abgeleitet. Huelle 2030/2031 Byte, ohne volatile Zeitwerte beide 2020 Byte;
Faktenblock beide 699 Byte. `_runtime/2657/r2_messung_final.json`.
Reale finale Gruende aus sieben Rohstroemen: Claude end_turn 2, OpenCode stop 3,
Pi stop 2; Werkzeug-Zwischenschritte tool-calls/toolUse sind keine Enden.
Timeout/Stille/OSError nach Start erreichen die gemeinsame Fakten-Huelle;
vor Start unveraendert. Ausnahme-Replays belegen Fakten-Erhalt, nicht beliebigen
realen Prozessabbruch. Bereit fuer Auditor: ja, mit ausgewiesener Baseline-Ausnahme.

Testgrenzen: faengt Faktenverlust in Parser/Huelle/build und Kontra-Verwerfen
einer vollstaendigen Antwort; faengt nicht Antigravity (kein Mitschnitt),
gegencheck-Weitergabe (wartet), kuenftige Formate und E4-Prozessbesitz.
Nicht belegt: unabhaengiges Audit, die genannten Grenzen; 13 alte Papier-Tests rot.

Naechstliegender vorhandener Test:
- tests/test_mw9_e1_e3.py::test_geduldete_ueberlange_quittung_bleibt_erfolg | tests/test_cli_adapter.py::test_wkont_s2l_ueberlange_user_zeile_wird_geduldet | Fehler, den nur der neue faengt: echte native Werkzeugbeginn-ID plus verworfene Quittung wird durch neue Faktenpruefung zum Fehler; keine erfundene Aenderung, auch OpenCode und Pi-Gegenfall.
- tests/test_mw9_e1_e3.py::test_unbekanntes_objekt_behaelt_heutigen_grund | tests/test_cli_adapter.py::test_e2_gueltiger_text_dann_unknown_endet_run_error_nie_ok | Fehler, den nur der neue faengt: gueltiges unbekanntes Objekt vor/nach Ende (auch ohne LF) bekommt falschen Grund, echter Kontra-Leser verwirft vollstaendige Befundantwort; drei Programme.

Rueckverfolgung:
- tests/test_mw9_e1_e3.py::test_unbekanntes_objekt_behaelt_heutigen_grund | BAUPLAN W-MW-9, Vertrag, Leser und Rueckweg | „Unbekannt bleibt unbekannt“
- tests/test_mw9_e1_e3.py::test_geduldete_ueberlange_quittung_bleibt_erfolg | BAUPLAN W-MW-9, Etappe E1/E3 | „bestehende Überlang-Duldungen“

## Rot: je Instanz der Grund (historischer RED-Stand)
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[A-opencode] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[A-pi] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[A-claude] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[B-opencode] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[B-pi] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_erfolg_nennt_werkzeug_und_aenderung[B-claude] | Werkzeugspur/ID/Status/Pfad fehlt trotz nativer Editierung
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[True-opencode] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[True-pi] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[True-claude] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[False-opencode] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[False-pi] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_fehler_nach_aenderung_zeigt_beides[False-claude] | Fehler-Huelle verliert Werkzeuge/Schreibbeleg
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg[length] | Pi-Urteil korrekt, Ende-Feld fehlt
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg[deferred] | Pi-Urteil korrekt, Ende-Feld fehlt
tests/test_mw9_e1_e3.py::test_abgeschnitten_oder_verweigert_ist_kein_erfolg[toolUse] | Pi-Urteil korrekt, Ende-Feld fehlt
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[anfang-opencode] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[anfang-pi] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[anfang-claude] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[werkzeug-opencode] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[werkzeug-pi] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[werkzeug-claude] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[rand-opencode] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[rand-pi] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_harmloser_zusatz_stoert_nicht[rand-claude] | Kurzer harmloser Zusatz ergibt run_error
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[offen-opencode] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[offen-pi] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[offen-claude] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[fehler-opencode] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[fehler-pi] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[fehler-claude] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[lesen-opencode] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[lesen-pi] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[lesen-claude] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[shell-opencode] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[shell-pi] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_ohne_beleg_keine_aenderung[shell-claude] | Keine belegte Aenderungsliste statt Absicht/Read/Shell
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[quittung-opencode] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[quittung-pi] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[quittung-claude] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[gleicher_pfad-opencode] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[gleicher_pfad-pi] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_doppelte_belege_verdoppeln_nichts[gleicher_pfad-claude] | Tool-Fakten fehlen; Pfad-/Quittungs-Deduplikation neu
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile[opencode] | Letztes Ende fehlt trotz Erfolg und Replay-Stueckelung
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile[pi] | Letztes Ende fehlt trotz Erfolg und Replay-Stueckelung
tests/test_mw9_e1_e3.py::test_letzter_endegrund_und_restzeile[claude] | Letztes Ende fehlt trotz Erfolg und Replay-Stueckelung
tests/test_mw9_e1_e3.py::test_pi_neuversuch_mit_erholung | Pi statt OpenCode: Erholung korrekt, letztes Ende fehlt
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[0-opencode] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[0-pi] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[0-claude] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[9-opencode] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[9-pi] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_build_reicht_fakten_weiter[9-claude] | build verliert neue Fakten bei Adapter-Exit 0/1
tests/test_mw9_e1_e3.py::test_ohne_abschluss_ist_kein_erfolg[opencode] | Fehlender Schluss allein ergibt faelschlich ok
tests/test_mw9_e1_e3.py::test_ohne_abschluss_ist_kein_erfolg[claude] | Fehlender Schluss allein ergibt faelschlich ok
tests/test_mw9_e1_e3.py::test_unbekannter_endegrund_ist_fehler[opencode] | Unbekannter nativer Grund ergibt faelschlich ok
tests/test_mw9_e1_e3.py::test_unbekannter_endegrund_ist_fehler[claude] | Unbekannter nativer Grund ergibt faelschlich ok

## Gruen
36 Beschaedigungsgegenfaelle; 3 leere Antworten; 3 Teiltext-Erhalt; Agy ohne
Fakten; Pi ohne Abschluss; Pi mit unbekanntem Endegrund: 45.

## Write-Validierung
{'ok': True, 'null_bytes': 0, 'ast_parse': True, 'size': 17180, 'path': 'tests\\test_mw9_e1_e3.py', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 13054, 'path': 'tests\\fixtures\\mw9_e1\\claude_A.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 14847, 'path': 'tests\\fixtures\\mw9_e1\\claude_B.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 4220, 'path': 'tests\\fixtures\\mw9_e1\\opencode_A.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 4796, 'path': 'tests\\fixtures\\mw9_e1\\opencode_B.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 3853, 'path': 'tests\\fixtures\\mw9_e1\\pi_A.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': None, 'size': 4297, 'path': 'tests\\fixtures\\mw9_e1\\pi_B.jsonl', 'error': None}
{'ok': True, 'null_bytes': 0, 'ast_parse': True, 'size': 572, 'path': 'tests\\fixtures\\mw9_e1\\wiedergabe.py', 'error': None}
