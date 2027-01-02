-- graph_lauf_bau_laeufe.sql — W-LANGFUSE-GRAPH-1 Teil 2, Etappe E4
--
-- Zweck:    Zu EINER Welle (welle_id) Graph-Spur und Bau-Laeufe nebeneinander:
--           Abschnitt "Graph-Knoten" (Name, Start, Dauer, Ausgang) und Abschnitt
--           "Bau-Lauf" (Rolle, Modell, Token ein/aus, Kosten USD).
--           Antwort auf Ablese-Katalog K4 Stufe 2, Abnahme-Beispiel 3.
-- Eingabe:  die welle_id in der Zeile `AS welle` unten (Text ersetzen).
-- Einsetzen in Grafana: Explore -> Datenquelle `ks-clickhouse` -> Editor auf
--           "SQL Editor" -> diese Datei vollstaendig einfuegen -> welle_id
--           einsetzen -> Format "Table" -> Run query. Dieselbe Abfrage steckt als Feld id 12 im Dashboard (E7); diese Datei bleibt der Explore-Weg.
--
-- Quelle der Muster: Dashboard `dashboards/ks_langfuse_laeufe.json`
--   (events_core FINAL, is_deleted = 0, Merkmale ueber metadata_names/_values,
--   Huelle `cli_adapter.run`, Modell-Aufrufe type = 'GENERATION' ueber trace_id,
--   Rolle gesetzt/abgeleitet wie Panel "Kosten und Token je Rolle").
-- Verbindung Graph <-> Bau-Laeufe: allein die welle_id (Graph-Wurzel `LangGraph`
--   und Huelle `cli_adapter.run`); die Bau-Laeufe sind EIGENE Spuren (kein
--   Eltern-Kind-Baum, das waere der geparkte E6).
--
-- Stand der Messung (2026-10-23, Quelle plan/_runtime/W-LANGFUSE-GRAPH-1-TEIL2_e4_messung.md):
--   geprueft gegen ks-langfuse-clickhouse-1 (ClickHouse 25.12).
--   - Schluessel der Graph-Wurzel (`LangGraph`) ist `welle_id` ohne Praefix
--     (`AS graph_schluessel`, Name an genau einer Stelle).
--   - Spalte `end_time` ist vorhanden; die Syntax laeuft fehlerfrei.
--   - Probe-Laeufe: Graph-Teil `TEST-w-graph3-crash-c-d7c70fb4` (18 Zeilen),
--     Bau-Teil `W-PO-37-BAU` (64 Zeilen), beides zusammen
--     `TEST-…-RUECKMELDUNG-1`.
--   OFFEN: Verbindung Graph <-> Bau-Laeufe am echten Graph-Lauf (E5).
--
-- Abgrenzung Graph-Knoten: Wurzel `LangGraph`, alle Namen auf `_node` und die
--   Beobachtung `lauf_ende` (Spalte `Ausgang` zeigt dort das Kurzwort `ausgang`, E4b; Quelle Merkmal `ausgang`, sonst Feld `ausgang` in `output`). Interne LangGraph-Schritte
--   anderer Namen bleiben draussen.
-- Kein Zeitfilter: die welle_id grenzt ein. Eine welle_id, die mehrfach lief,
--   zeigt alle Laeufe (gleiche Spur-Kennung je welle_id, Bau-Stand Teil 1).
-- WITH-Konstanten gelten in den Unterabfragen (ClickHouse-Einstellung
--   enable_global_with_statement, Vorgabe an).

WITH
    'HIER-WELLE-ID-EINSETZEN' AS welle,
    'welle_id'                AS graph_schluessel  -- [V] siehe (1) oben
SELECT *
FROM
(
    -- Abschnitt 1: Graph-Knoten der Spur(en) dieser Welle
    SELECT
        'Graph-Knoten'                                             AS `Abschnitt`,
        e.name                                                     AS `Name / Rolle`,
        ''                                                         AS `Modell`,
        e.start_time                                               AS `Start`,
        round(dateDiff('millisecond', e.start_time, e.end_time) / 1000.0, 3) AS `Dauer s`,
        if(e.name = 'lauf_ende', coalesce(nullIf(e.metadata_values[indexOf(e.metadata_names, 'ausgang')], ''), nullIf(JSONExtractString(e.output, 'ausgang'), ''), ''), '') AS `Ausgang`,
        CAST(NULL AS Nullable(UInt64))                             AS `Token ein`,
        CAST(NULL AS Nullable(UInt64))                             AS `Token aus`,
        CAST(NULL AS Nullable(Float64))                            AS `Kosten USD`
    FROM events_core AS e FINAL
    WHERE e.is_deleted = 0
      AND (e.name = 'LangGraph' OR endsWith(e.name, '_node') OR e.name = 'lauf_ende')
      AND e.trace_id IN (
            SELECT trace_id FROM events_core FINAL
            WHERE name = 'LangGraph' AND is_deleted = 0
              AND metadata_values[indexOf(metadata_names, graph_schluessel)] = welle)

    UNION ALL

    -- Abschnitt 2: Bau-Laeufe (Huellen) dieser Welle mit ihren Modell-Aufrufen
    SELECT
        'Bau-Lauf'                                                 AS `Abschnitt`,
        if(h.r != '', h.r, multiIf(h.a = 'bau', 'Bau',
                                   h.a = 'pruefung' AND h.p = 'audit', 'Audit',
                                   h.a = 'pruefung' AND h.p = 'plan', 'Plan-Gegencheck',
                                   h.a = 'pruefung' AND h.p = 'kontra', 'Kontra',
                                   h.a = 'pruefung' AND h.p = 'treue', 'Treue',
                                   h.a = '', '(ohne Anlass)', h.a)) AS `Name / Rolle`,
        if(h.m != '', h.m, ifNull(g.modelle, ''))                  AS `Modell`,
        h.start_time                                               AS `Start`,
        round(dateDiff('millisecond', h.start_time, h.end_time) / 1000.0, 3) AS `Dauer s`,
        ''                                                         AS `Ausgang`,
        toNullable(ifNull(g.ti, 0))                                AS `Token ein`,
        toNullable(ifNull(g.tout, 0))                              AS `Token aus`,
        toNullable(round(ifNull(g.c, 0), 4))                       AS `Kosten USD`
    FROM
    (
        SELECT trace_id, start_time, end_time,
               metadata_values[indexOf(metadata_names, 'attributes.langsmith.metadata.rolle')] AS r,
               metadata_values[indexOf(metadata_names, 'anlass')]    AS a,
               metadata_values[indexOf(metadata_names, 'pruef_art')] AS p,
               metadata_values[indexOf(metadata_names, 'model')]     AS m
        FROM events_core FINAL
        WHERE name = 'cli_adapter.run' AND is_deleted = 0
          AND metadata_values[indexOf(metadata_names, 'welle_id')] = welle
    ) AS h
    LEFT JOIN
    (
        SELECT trace_id,
               sum(usage_details['input'])                       AS ti,
               sum(usage_details['output'])                      AS tout,
               sum(toFloat64(total_cost))                        AS c,
               arrayStringConcat(groupUniqArray(provided_model_name), ', ') AS modelle
        FROM events_core FINAL
        WHERE type = 'GENERATION' AND is_deleted = 0
          AND trace_id IN (
                SELECT trace_id FROM events_core FINAL
                WHERE name = 'cli_adapter.run' AND is_deleted = 0
                  AND metadata_values[indexOf(metadata_names, 'welle_id')] = welle)
        GROUP BY trace_id
    ) AS g ON g.trace_id = h.trace_id
)
ORDER BY `Abschnitt` DESC, `Start`
