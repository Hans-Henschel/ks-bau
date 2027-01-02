# scripts/bench — SYS-BENCH-01 Kalibrier-Harnesses

> **Herkunft:** aus dem Session-Scratchpad ins Repo gerettet (2026-07-13), damit die Werkzeuge nicht mit dem Scratchpad verschwinden. **Status: Kalibrier-Prüfstand, NICHT in KS verdrahtet.**

## Was das ist (und was NICHT)

Diese Harnesses sind der **Labor-Prüfstand**: feste Aufgabe + versteckte Tests → misst Modelle objektiv gegeneinander (kein Richter-Modell). Damit sind die B- (Bau) und R- (Review) Spalten der Wertungsmatrix entstanden.

**NICHT** der Live-Rekorder für den echten KS-Betrieb — der (Sammler/Wertungs-Quelle, KONZEPT_SYS-BENCH-01 §6) ist noch zu bauen. Unterschied: der Prüfstand hat versteckte Tests als Schiedsrichter; der Live-Weg nutzt die echten KS-Gates (Panel-Urteil / Test+Audit / Review-Recall).

## Inhalt

- **`build/build_bench.py`** — Bau-Prüfstand. Modelle bauen eine Funktion aus Spec, `_judge.py` wertet gegen versteckte Tests (0–15).
  - `_judge.py` — versteckter Richter (Fixtures inline). `_ref1..6.py` — Referenz-Lösungen (verifizieren, dass die Tests fair sind: alle 15/15).
  - Aufgaben in `build_bench.py`: task1/2 (Dauer-Parser·Rechner) · task3/4 (glob·eval2, härter) · task5/6 (Persona-Schutz·Ledger-Schnitt, KS-nah).
- **`review/review_bench2.py`** — Review-Prüfstand v2. Modelle finden Bugs in `bench_v2/target_review_v2.py` (8 bekannte Bugs, Ground-Truth inline), Wertung Recall/Precision/F1. (`review_bench.py` + `target_review.py` = v1-Historie.)

**Rohdaten der Läufe** liegen durabel in der Beleg-Ablage (`papier_root`), Ordner `bench_data` (`bau_B/v3/v4_*`, `rev_R_*`). **Auswertung/Scores** → `docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md`. **Betriebs-Details der CLIs** → `..._CLI-Betrieb.md`.

## Vorbehalte (vor dem Laufen anpassen)

- **Hardcodierte Pfade** in `build_bench.py` (Zeilen ~22–25): CLI-Binärpfade (`claude.cmd`/`opencode.cmd`/`codex.cmd`/`agy.exe`) + Scratch-Ordner (`_cand`/`_clean`) sind Windows-/maschinenspezifisch — pro Umgebung anpassen.
- **Kostet echtes Geld/Kontingent** bei `full`-Läufen (echte CLI-Aufrufe). `pilot` = kleiner Test-Satz.
- CLI-Bedienung/Fehler-Katalog vor dem Fahren: siehe `docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Betrieb.md`.

## Aufruf

```
python build/build_bench.py pilot          # kleiner Bau-Probelauf
python build/build_bench.py v4 1           # KS-nahe Aufgaben, 1×
python review/review_bench2.py full 3      # Review-Voll-Lauf, 3× gemessen
python review/review_bench2.py --help      # nur Hilfe, kein Lauf, keine Ergebnisdatei
python review/review_bench2.py --modell pi:openai/gpt-6.1-terra --effort medium --wiederholungen 3
python build/_judge.py <kandidat.py> task5 # Richter einzeln
```

Review v2: `--modell cli:modell` ist wiederholbar; der Einzelweg nutzt den Adapter,
Programm-Pfade kommen aus dessen vorhandener PATH-Auflösung. `full|pilot|zai [N]`
bleibt als historische Vergleichsliste mit zwei Stufen erhalten. Standard sind
drei Wiederholungen; ein Einzelweg misst nur die angegebene Denkstufe. Der
zusammenhängende Prüf-Ablauf mit Kostenprobe, GO-Neigung, Fehl-Ablehnen und
prüfbarer Tabelle steht unter `scripts/pruefer_messung.py --help` (vom Repo aus).

Regel-Wirkung (Ticket #3073): `regelwirkung/` — fester Prüfsatz plus promptfoo-Konfiguration, misst je Regel-Gruppe, ob ein Modell sie noch braucht; Aufruf und Grenzen in `regelwirkung/README.md`.

Ein-Befehl-Messung eines Prüfers: `python scripts/pruefer_messung.py vorflug|messen|tabelle` (Doku `docs/tech/scripts/12d_pruefer_messung.md`).
