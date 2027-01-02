# config — langstack_ernte_urteil (SYS-LANGSTACK-01 / E2 · W-LANGFUSE-EXPERIMENTE-1)

> Werte-Beleg für den E2-Ernte-Haken (`W-LANGSTACK-E2-URTEIL`, Umzug
> auf Langfuse in W-LANGFUSE-EXPERIMENTE-1 E2). P0 „keine stillen
> Limits": jeder Zahlen-/Namenswert steht mit **Wert · Quelle · Konsequenz**.
> Code: `scripts/langstack_ernte_urteil.py` · Haken: `scripts/gegencheck.py`
> (Aufruf-Ende von `cmd_check`). Datensatz-Weg: `scripts/experiment_backend.py`
> (E1-Anbindung, W-LANGFUSE-EXPERIMENTE-1). 🧭 Bauplan:
> [BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01](../docs/vorhaben/bau-system/877-sys-telemetrie-langfuse-01/BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01.md)
> → Karte W-LANGFUSE-EXPERIMENTE-1, Zeile E2.

## Stichprobenrate

- **Wert:** **100 %** (`STICHPROBE_RATE = 1.0`).
- **Quelle:** Hans-Entscheid 2026-09-11 — das Aufkommen urteil-tragender
  Gegenchecks ist klein (nur echte Plan-/Audit-/Kontra-Läufe), und jedes einzelne
  Urteil ist ein wertvoller Testfall. Anders als beim zurückgezogenen
  Konto-Regel-Ansatz mit 10 % (archiviert unter
  `_archive/vorhaben/langstack_ernte_regel.md`) gibt es hier kein
  Massen-Aufkommen, gegen das gedrosselt werden müsste.
- **Konsequenz:** **jeder** urteil-tragende Gegencheck wird geerntet — kein
  Würfeln, keine stille Teil-Ernte. Ein kleinerer Wert würde eine ausdrückliche
  Auswahl-Logik verlangen; die existiert bewusst **nicht** (`_erntet_alle()` wirft
  `NotImplementedError`, wenn der Wert von 1.0 abweicht), damit keine stille
  Auslassung entstehen kann.

## Prüf-Arten (welche Läufe geerntet werden)

- **Wert:** `("plan", "audit", "kontra")` (`URTEIL_ARTEN`).
- **Quelle:** `cli_adapter.TRACE_PRUEF_ARTEN` (`scripts/cli_adapter.py:512` →
  `("plan","audit","kontra","smoke")`) **ohne** `smoke`.
- **Konsequenz:** `smoke` trägt kein GO/NO-GO-Urteil und wird nie geerntet. Ein
  fehlender Wert (`pruef_art is None`) fällt ebenso raus. Kein Filter auf **eine**
  Art — die drei urteil-tragenden gehen alle mit.

## Datensatz-Namen

- **Wert:** `ks-pruefurteil-<art>` (`DATENSATZ_PRAEFIX = "ks-pruefurteil-"`), also
  `ks-pruefurteil-plan` / `-audit` / `-kontra`; angelegt/gesichert über
  `experiment_backend.datensatz_sichern(name, beschreibung, client=…)`.
- **Quelle:** Auftrag E2 „je Prüf-Art ein Testdatensatz"; `create_dataset` ist auf
  dem Langfuse-Server ein **Upsert nach Name** (E1-Praxistest: zweimal = kein
  Fehler, ein Datensatz), `client=None` bedeutet
  `experiment_backend.hole_client()`.
- **Konsequenz:** die drei Stationen mischen sich nie; ein zweiter Lauf legt
  keinen zweiten Datensatz an, sondern findet den bestehenden.

## Beispiel-Form & Idempotenz

- **Form (Anbindung `experiment_backend`):** `input = {"prompt":
  <prompt_mit_format(roh)>}` · `expected = {"verdict": "GO"|"NO-GO"}`
  (+ `begruendung` / `begruendung_gekuerzt` nach `gegencheck._keep_raw`) ·
  `metadata = {pruefung_id, pruef_art, pruef_platz, pruef_versuch, cli, model,
  ticket, etappe}`.
- **Quelle:** `prompt_mit_format` (`scripts/gegencheck.py`) ist die kanonische
  Prüfer-Fassung — dieselbe, die ein `--run`-Lauf später wieder feuert. Verdikt-Werte
  aus `gegencheck.EXIT_VERDICT_LABEL`; Verdikt-Parser für `--run` ist der **eine**
  `gegencheck.extract_verdict` (kein zweiter).
- **Idempotenz-Schlüssel:** die **Item-ID** = `str(uuid5(ITEM_ID_NAMENSRAUM,
  json.dumps([pruefung_id, pruef_platz, pruef_versuch])))` über dem bisherigen
  Dedup-Tripel (`_dedup_schluessel` bleibt dessen eine Quelle). Das ersetzt die
  alte Vorab-Abfrage (`list_examples` + `metadata`-Filter): dasselbe Tripel →
  dieselbe UUID5-Item-ID → `create_dataset_item` überschreibt (Upsert nach ID,
  E1-Praxistest b) — kein zweiter Eintrag, ohne vorher zu lesen.
- **Namensraum-Konstante:** `ITEM_ID_NAMENSRAUM = uuid.UUID("044b434a-b71b-
  583d-b471-bccd674ca303")` (Wert · Quelle: Plan-Zeile E2 der Karte
  W-LANGFUSE-EXPERIMENTE-1 · Konsequenz: wer ihn ändert, erzeugt für alle schon
  abgelegten Urteile neue Item-IDs — dieselbe Prüfung wird erneut abgelegt, alte
  Einträge werden zu Duplikaten). Niemals ändern.
- **Konsequenz:** ein zweiter identischer Ernte-Lauf **schreibt wieder** (die
  Funktions-Rückgabe ist die Zahl der geschriebenen Upserts, nicht 0), die
  **Item-Zahl im Datensatz** bleibt gleich — Idempotenz wird über die Item-Zahl
  belegt, nicht über den Rückgabewert. Keine Retro-Ernte alter Läufe.

## Fail-open

- **Wert:** jeder Fehler des Ernte-Wegs wird nur auf `stderr` gemeldet.
- **Quelle:** eigener `try/except` am Aufruf im `gegencheck.cmd_check` (Muster der
  Feedback-Zeile); Tor identisch zu `gegencheck._urteil_anhaengen`
  (`KS_SPUREN_AN`, `scripts/gegencheck.py`).
- **SDK-Standard-Timeout:** **5 Sekunden** je API-Anfrage (übersetzbar über die
  Variable `LANGFUSE_TIMEOUT`) · Quelle: installiertes `langfuse`-SDK 5.0.2,
  Quelltext `langfuse/_client/client.py:346` (`timeout = timeout or
  int(os.environ.get(LANGFUSE_TIMEOUT, 5))`; Docstring `:198` „Defaults to
  5 seconds"), Variablen-Doku `langfuse/_client/environment_variables.py:165` —
  selbst eingeführt wurde kein Wert · Konsequenz: der frühere Anbieter-
  Doppelwert `timeout_ms=(5_000, 10_000)` (connect/read) entfällt; der SDK-Standard
  ist am Lese-Ende etwas straffer (5 s statt 10 s), ein langsamer Datensatz-Aufruf
  kann also eher abbrechen — fail-open fängt das beim Aufrufer ab, der Exit-Vertrag
  bleibt unberührt (im Bericht zur Rückfrage genannt).
- **Fehlende Variable:** `experiment_backend.hole_client()` wirft
  `VoraussetzungFehlt` mit der lauten Meldung (nur die **Namen** der drei
  `LANGFUSE_*`-Variablen, nie Werte); `cmd_run` fängt sie (und
  `langstack_probe.VoraussetzungFehlt`) auf stderr mit **Exit 2**.
- **Konsequenz:** der Verdikt-/Exit-Vertrag `WFB-AUDIT-02` (0=GO/1=Lauf-Fehler/
  2=NO-GO/3=Secret/4=unparsbar) bleibt unberührt — ein Ernte-Ausfall (Tracing aus,
  SDK-Fehler, Netz weg, fehlende Variable) kostet nie einen Prüflauf, kein
  Rückfall auf einen anderen Anbieter, kein stilles Ignorieren.

## Tor `KS_SPUREN_AN`

- **Wert:** `_tracing_an()` liest `KS_SPUREN_AN` (`scripts/langstack_ernte_urteil.py`,
  Funktion `_tracing_an`).
- **Quelle:** Router-Urteil UMSTIEG-1 E6a (PR #609); Hans setzt die Variable.
- **Konsequenz:** ein An/Aus für alles, was nach Langfuse geht; bei „aus“ genau
  eine stderr-Zeile („Urteils-Ernte aus: KS_SPUREN_AN nicht gesetzt“), Rückgabe 0,
  der Exit-Code des Gegenchecks bleibt unberührt. Kein neues Tor.
