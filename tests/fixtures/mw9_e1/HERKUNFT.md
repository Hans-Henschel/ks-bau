# W-MW-9 E1/E3: Herkunft und RED-Bericht (#2657)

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
  wurde durch explizit gepruefte Redaktion ersetzt (keine Werkzeug-Inhalte).
  Jede Stelle mit alt/neu/Beleg steht im Baubericht `_runtime/2657/e1e3_BAUBERICHT.md`.

## Rot: je Instanz der Grund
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
