"""GL-7b: Wartezeit und Laufzeit je lokaler Einlass-Stelle getrennt auswerten.

Aufruf: python scripts/wartezeit_auswertung.py [--seit-tage N] [--json]
        [--prom-datei PFAD] [--log PFAD]
Quelle der Werte: BAUPLAN_SYS-PCLAST-01_GL-7.md, E1-E3 / Werte und Grenzen.
7 Tage Vorgabe (0 = ganzes Log), kontinuierliche Quantile 0.5/0.95;
Gruende sind Zyklen * startkoordination.ZYKLUS_SEKUNDEN (15 s), kein Messwert
mit feinerer Aufloesung. Sperr-Wartezeit wird ab GL-47 gesondert gemessen und
vom Rest abgezogen. Rest ausserhalb [0, 15] macht die Grund-Zerlegung
unplausibel, nicht die gemessene Gesamtwartezeit. Kein Schreiben ins Log.
DuckDB 1.5: docs/1.5/data/json/loading_json.html und clients/python/dbapi.html
auf duckdb.org (abgerufen 2026-11-26): feste Spalten, fehlende Keys = NULL.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import startkoordination

# Quelle Plan Werte und Grenzen: Wochenfenster; 0 schaltet nur den Filter ab.
STANDARD_TAGE = 7
# Quelle startkoordination.py:101, :115, :199-203, :520. Import vermeidet Drift.
ZYKLUS_SEKUNDEN = startkoordination.ZYKLUS_SEKUNDEN
STELLEN = startkoordination.STELLEN
METRIKEN = ("ks_wartezeit_sekunden", "ks_laufzeit_sekunden",
            "ks_wartezeit_grund_sekunden", "ks_wartezeit_laeufe",
            "ks_wartezeit_auswertung_zeitpunkt_seconds")

# Form 1/2 aus startkoordination._ereignis/freigeben. Keine Schema-Stichprobe.
LESEN_SQL = """
CREATE TABLE roh AS SELECT * FROM read_json(
    ?, format='newline_delimited', records=true, auto_detect=false,
    ignore_errors=true, columns={
        zeit: 'VARCHAR', ereignis: 'VARCHAR', form: 'INTEGER',
        stelle: 'VARCHAR', nr: 'BIGINT', modus: 'VARCHAR', grund: 'VARCHAR',
        wartezeit_sekunden: 'DOUBLE', laufzeit_sekunden: 'DOUBLE',
        sperre_wartezeit_sekunden: 'DOUBLE',
        warte_gruende: 'STRUCT(nicht_vorne BIGINT, grenze BIGINT,
                             ueber_schwelle BIGINT, einschwingen BIGINT)'
    })
"""


def standard_log() -> Path:
    """Nur Pfad bestimmen; ordner() legt nichts an (startkoordination:199)."""
    return startkoordination.ordner() / "ereignisse.jsonl"


def auswerten(log: Path, seit_tage: float, jetzt: float) -> dict:
    """Ein Log-Snapshot in DuckDB; Freigaben nicht am Einlass-Fenster abschneiden."""
    import duckdb

    if not math.isfinite(seit_tage) or seit_tage < 0:
        raise ValueError("--seit-tage muss endlich und >= 0 sein")
    if not log.is_file():
        raise FileNotFoundError(f"Log fehlt: {log}")
    with duckdb.connect(":memory:") as db:
        db.execute(LESEN_SQL, [str(log)])
        # Fehlende Grund-Keys sind schema-optional: kein solcher Wartezyklus.
        # Quelle: startkoordination:827 inkrementiert nur den jeweiligen Grund.
        db.execute("""
            CREATE TABLE einlass AS
            SELECT *, CASE
                WHEN ts IS NULL OR stelle NOT IN (SELECT unnest(?))
                     OR stelle IS NULL OR grund IS NULL THEN 'unlesbar'
                WHEN grund = 'fehler' THEN 'Fehler'
                WHEN modus = 'scharf' OR
                     (modus IS NULL AND grund IN ('frei', 'vorrang')) THEN
                     CASE WHEN wartezeit_sekunden IS NULL
                           OR NOT isfinite(wartezeit_sekunden)
                           OR wartezeit_sekunden < 0 THEN 'unlesbar'
                          ELSE 'scharf' END
                WHEN grund = 'beobachtung' THEN 'Beobachtung'
                WHEN grund = 'messung_unbekannt' THEN 'messung_unbekannt'
                ELSE 'unlesbar' END AS klasse
            FROM (SELECT *, epoch(try_cast(zeit AS TIMESTAMPTZ)) AS ts
                  FROM roh WHERE ereignis IS DISTINCT FROM 'freigabe')
            WHERE ? = 0 OR ts >= ? OR ts IS NULL
        """, [list(STELLEN), seit_tage, jetzt - seit_tage * 86400])  # SI: 86400 s/Tag
        counts = dict(db.execute(
            "SELECT klasse, count(*) FROM einlass GROUP BY klasse"
        ).fetchall())
        ausgelassen = {k: counts.get(k, 0) for k in
                       ("Beobachtung", "messung_unbekannt", "Fehler", "unlesbar")}
        # Ein nr pro Einlass/Freigabe ist der Form-2-Vertrag; nicht still duplizieren.
        for table, where in (("einlass", "klasse='scharf'"),
                             ("roh", "ereignis='freigabe' AND form=2")):
            doppelt = db.execute(f"""
                SELECT nr FROM {table} WHERE {where} AND nr IS NOT NULL
                GROUP BY nr HAVING count(*) > 1
            """).fetchall()  # noqa: S608 - Tabelle und WHERE ausschliesslich aus den zwei festen Tupeln oben
            if doppelt:
                raise ValueError(f"Mehrdeutige nr in {table}: {doppelt}")
        db.execute("""
            CREATE TABLE laeufe AS
            WITH grundwerte AS (
                SELECT *,
                  coalesce(warte_gruende.nicht_vorne, 0) * $takt AS rangfolge,
                  (coalesce(warte_gruende.grenze, 0) +
                   coalesce(warte_gruende.ueber_schwelle, 0)) * $takt AS last,
                  coalesce(warte_gruende.einschwingen, 0) * $takt AS einschwingen,
                  coalesce(sperre_wartezeit_sekunden, 0) AS sperre
                FROM einlass WHERE klasse='scharf'
            ), reste AS (
                SELECT *, wartezeit_sekunden-rangfolge-last-einschwingen-sperre AS rest
                FROM grundwerte
            )
            SELECT e.* EXCLUDE (laufzeit_sekunden), f.laufzeit_sekunden,
                   rest >= 0 AND rest <= $takt
                   AND isfinite(sperre) AND sperre >= 0 AND sperre <= e.wartezeit_sekunden
                   AND rangfolge >= 0 AND last >= 0 AND einschwingen >= 0 AS plausibel
            FROM reste e LEFT JOIN roh f
                 ON e.nr=f.nr AND f.ereignis='freigabe' AND f.form=2
        """, {"takt": ZYKLUS_SEKUNDEN})
        invalid = db.execute("""
            SELECT count(*) FROM laeufe WHERE laufzeit_sekunden IS NOT NULL
            AND (NOT isfinite(laufzeit_sekunden) OR laufzeit_sekunden < 0)
        """).fetchone()[0]
        if invalid:
            raise ValueError(f"Ungueltige Laufzeiten: {invalid}")
        # Quelle Plan E1: quantile_cont 0.5/0.95, max; NULL-Laufzeiten fehlen bewusst.
        cursor = db.execute("""
            SELECT stelle, count(*) AS n,
                quantile_cont(wartezeit_sekunden, 0.5) AS wartezeit_median,
                quantile_cont(wartezeit_sekunden, 0.95) AS wartezeit_p95,
                max(wartezeit_sekunden) AS wartezeit_max,
                quantile_cont(laufzeit_sekunden, 0.5) AS laufzeit_median,
                quantile_cont(laufzeit_sekunden, 0.95) AS laufzeit_p95,
                max(laufzeit_sekunden) AS laufzeit_max,
                sum(CASE WHEN plausibel THEN rangfolge ELSE 0 END) AS s_rangfolge,
                sum(CASE WHEN plausibel THEN last ELSE 0 END) AS s_last,
                sum(CASE WHEN plausibel THEN einschwingen ELSE 0 END) AS s_einschwingen,
                sum(CASE WHEN plausibel THEN sperre ELSE 0 END) AS s_sperre,
                sum(CASE WHEN plausibel THEN rest ELSE 0 END) AS s_rest,
                sum(CASE WHEN NOT plausibel THEN rest ELSE 0 END) AS s_rest_unplausibel,
                count(*) FILTER (WHERE rangfolge > 0) AS n_mit_rangfolge_warten,
                count(*) FILTER (WHERE nr IS NOT NULL AND laufzeit_sekunden IS NULL)
                    AS n_ohne_laufzeit,
                count(*) FILTER (WHERE nr IS NULL) AS n_laufzeit_nicht_zuordenbar,
                count(*) FILTER (WHERE NOT plausibel) AS n_unplausibel
            FROM laeufe GROUP BY stelle ORDER BY stelle
        """)
        names = [c[0] for c in cursor.description]
        stellen = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    scharf = counts.get("scharf", 0)
    return {"seit_tage": seit_tage, "zeitpunkt_seconds": jetzt,
            "stellen": stellen, "bilanz": {
                "einlass_gesamt": sum(counts.values()), "scharf": scharf,
                "ausgelassen": ausgelassen}}


def text_ausgabe(ergebnis: dict) -> str:
    def zahl(wert):
        return "nicht zuordenbar/keine Daten" if wert is None else f"{wert:.3f}"

    zeilen = ["Wartezeit und Laufzeit je Stelle (Sekunden; median / p95 / max)"]
    if not ergebnis["stellen"]:
        zeilen.append("keine Laeufe")
    for s in ergebnis["stellen"]:
        zeilen.append(f"{s['stelle']} n={s['n']} | Wartezeit: " +
                      " / ".join(zahl(s[f"wartezeit_{k}"]) for k in ("median", "p95", "max")) +
                      " | Laufzeit: " +
                      " / ".join(zahl(s[f"laufzeit_{k}"]) for k in ("median", "p95", "max")))
        zeilen.append("  " + " ".join(f"{k}={zahl(v)}" for k, v in s.items()
                                      if k.startswith(("s_", "n_"))))
    b = ergebnis["bilanz"]
    zeilen.append(f"Bilanz: Einlass gesamt {b['einlass_gesamt']} = scharf {b['scharf']} + " +
                  " + ".join(f"ausgelassen ({k}) {v}" for k, v in b['ausgelassen'].items()))
    return "\n".join(zeilen)


def prom_text(ergebnis: dict) -> str:
    zeilen = []
    for name in METRIKEN:
        zeilen.extend((f"# HELP {name} GL-7b Auswertung lokaler Einlass-Stellen.",
                       f"# TYPE {name} gauge"))
    by_stelle = {s["stelle"]: s for s in ergebnis["stellen"]}
    for stelle in STELLEN:
        if stelle not in by_stelle:
            zeilen.append(f'ks_wartezeit_laeufe{{stelle="{stelle}",art="gesamt"}} 0')
            continue
        s = by_stelle[stelle]
        for art, key in (("gesamt", "n"), ("rangfolge", "n_mit_rangfolge_warten")):
            zeilen.append(f'ks_wartezeit_laeufe{{stelle="{stelle}",art="{art}"}} {s[key]}')
        for typ in ("wartezeit", "laufzeit"):
            for statistik in ("median", "p95", "max"):
                wert = s[f"{typ}_{statistik}"]
                if wert is not None:
                    zeilen.append(f'ks_{typ}_sekunden{{stelle="{stelle}",'
                                  f'statistik="{statistik}"}} {wert:.12g}')
        # Bei ausschliesslich unplausiblen Laeufen keine schein-gemessenen Nullwerte.
        if s["n_unplausibel"] < s["n"]:
            for grund in ("rangfolge", "last", "einschwingen", "sperre", "rest"):
                zeilen.append(f'ks_wartezeit_grund_sekunden{{stelle="{stelle}",'
                              f'grund="{grund}"}} {s[f"s_{grund}"]:.12g}')
    zeilen.append("ks_wartezeit_auswertung_zeitpunkt_seconds " +
                  str(ergebnis["zeitpunkt_seconds"]))
    return "\n".join(zeilen) + "\n"


def prom_schreiben(ziel: Path, text: str) -> None:
    """Tempdatei im Zielordner, geschlossen vor replace (auch unter Windows)."""
    # Zielordner muss bewusst eingerichtet sein; kein stilles mkdir/Fallback.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=ziel.parent, prefix=ziel.name + ".",
                                     suffix=".tmp", delete=False) as fh:
        temp = Path(fh.name)
        fh.write(text)
    try:
        os.replace(temp, ziel)
    finally:
        # Ausschliesslich die eigene, nie versionierte Wegwerf-Datei aufraeumen.
        temp.unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seit-tage", type=float, default=STANDARD_TAGE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--prom-datei", type=Path)
    parser.add_argument("--log", type=Path, default=standard_log())
    args = parser.parse_args(argv)
    try:
        import duckdb
    except ImportError as exc:
        print(f"DuckDB fehlt: {exc}; installieren: python -m pip install duckdb", file=sys.stderr)
        return 2
    try:
        ergebnis = auswerten(args.log, args.seit_tage, time.time())
        if args.prom_datei is not None:
            if args.prom_datei.resolve() == args.log.resolve():
                raise ValueError("Prom-Datei darf nicht die Log-Datei sein")
            prom_schreiben(args.prom_datei, prom_text(ergebnis))
    except (OSError, ValueError, duckdb.Error) as exc:
        print(f"Auswertung fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(ergebnis, ensure_ascii=False, allow_nan=False) if args.json
          else text_ausgabe(ergebnis))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
