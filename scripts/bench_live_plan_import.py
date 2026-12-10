"""bench_live_plan_import.py — read-only Producer fuer Panel-Wettbewerbe (W-SBL-1).

Oeffnet KEINE Lager-Datei (Blocker 7). Liest die Panel-Artefakte read-only,
validiert ihren INHALT fail-closed (nicht nur Existenz), baut GENAU EIN
`competition_recorded`-Ereignis und uebergibt es dem einzigen Schreiber
`bench_live_record.append_event`.

Verbindliches Import-Manifest (Blocker 3+4+7): fehlt eine Pflichtquelle ->
fail-closed (FileNotFoundError). Ist eine Pflichtquelle inhaltlich unvollstaendig
(falsche Welle, nicht exakt P1-P3, unvollstaendige Judges/Borda, inkonsistente
Gewinner-ID) -> fail-closed (ValueError) — beides VOR append_event, nichts
geschrieben.

Kandidaten-Identitaet (welches LLM welchen Plan schrieb) wird NIE aus Fliesstext
geraten (Konzept-Reissleine + Codex-Blocker 3). Nur ein maschinenlesbares
Attributions-Artefakt (anon/_attribution_<welle>.json) zaehlt. Ein Kandidat wird
NUR dann `winner`, wenn er SELBST vollstaendige Attribution hat (Blocker 1);
Kandidaten ohne eigene Attribution bleiben `identity_unverified`, auch bei einem
partiellen Artefakt. Fehlt das Artefakt ganz (wie beim ersten Import dieses
historischen Brillen-Panels), sind alle Kandidaten `identity_unverified`, das
Ereignis ist `comparison_eligible=false`, `ausnahmegrund=
"historical_panel_no_attribution"`, und es gibt keinen Modell-Gewinner
(`gewinner="none"`).
"""

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import bench_live_record as record
import bench_live_schema as schema
import set_schalter  # noqa: E402 (EINE Kennung, seit W-ABBAU-11)
import wurzeln  # noqa: E402 (Papier-Basis, #3544)

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PANEL_ROOT = Path(wurzeln.papier_basis()) / wurzeln.ARCHIV_ORDNER / "plan" / "temp_reports" / "panel"

# Set-ID (Bugfix W-BENCH-SETHARDCODE-FIX): "set" trug frueher an drei
# Stellen ein fest verdrahtetes Kennungs-Literal. Jeder Aufrufer MUSS set_id
# explizit uebergeben (kein Raten, fail-closed). W-ABBAU-11: die frueher aus der
# Sperrtafel ermittelte Set-ID fuer historische Backfills entfaellt,
# `ticket-<nr>` ist die einzige Kennung.


def _validate_set_id(set_id, context):
    """Prueft set_id ueber die EINE Kennung (W-ABBAU-11): nur `ticket-<nr>`.

    Fail-closed (ValueError) fuer alles andere -- kein stiller Fallback."""
    if not set_schalter.ist_ticket_kennung(set_id):
        raise ValueError(
            "%s: set_id %r ist keine gueltige Kennung (nur ticket-<nr>) -- "
            "fail-closed, kein stiller Fallback."
            % (context, set_id)
        )
    return set_id


# Welle 1: exakt drei anonymisierte Plaene P1-P3 (Brillen-Panel-Konvention).
_EXPECTED_PLAN_IDS = ("P1", "P2", "P3")
_JUDGE_IDS = ("J1", "J2", "J3")


def _mandatory_sources(panel_root, welle_id):
    p = Path(panel_root)
    return {
        "panel_md": p / ("PANEL_%s.md" % welle_id),
        "mapping": p / "anon" / ("_mapping_%s.json" % welle_id),
        "anon_P1": p / "anon" / "P1.md",
        "anon_P2": p / "anon" / "P2.md",
        "anon_P3": p / "anon" / "P3.md",
        "judge_J1": p / "JUDGE_J1.json",
        "judge_J2": p / "JUDGE_J2.json",
        "judge_J3": p / "JUDGE_J3.json",
    }


def _parse_winner(md):
    m = re.search(r"WINNER:\s*(P\d+)", md)
    return m.group(1) if m else "none"


def _parse_borda(md):
    sec = re.search(r"##\s*Borda-Aus\w+.*?\n(.*?)(?:\n##|\Z)", md, re.S)
    borda = {}
    if sec:
        for pid, val in re.findall(r"\|\s*(P\d+)\s*\|\s*(\d+)\s*\|", sec.group(1)):
            borda[pid] = int(val)
    return borda


def _parse_winner_aggregate(md):
    """WINNER-Parser NUR fuer `import_panel_aggregate()` (Codex-Fix 1,
    W-SBL-Backfill-1 Fix-Runde). Eigene, private Variante -- `_parse_winner()`
    oben bleibt UNVERAENDERT (geteilter Helfer, auch von `import_panel()`
    genutzt).

    `_parse_winner()` matcht nur `WINNER:\\s*(P\\d+)` und uebersieht dadurch
    `STATUS: WINNER_KNAPP: P2 (...)` (das Suffix "_KNAPP" steht zwischen
    "WINNER" und ":") -- ein Panel mit knappem, aber echtem Sieger wird so
    faelschlich als "kein Sieger" erfasst. Diese Variante matcht zusaetzlich
    `WINNER_KNAPP:`.

    Fail-closed: fehlt in der Md UEBERHAUPT eine `STATUS:`-Zeile, ist das
    Format unbekannt/kaputt -> ValueError. Enthaelt sie eine `STATUS:`-Zeile,
    aber weder `WINNER:` noch `WINNER_KNAPP:`, ist das ein legitimer
    PATT_HANS/FELD_SCHLECHT/REPORTS_UNGENUEGEND-Fall (panel_tally.py Zeile
    519-531, dort steht bewusst kein "WINNER:"-Substring) -> "none" (korrektes
    Verhalten, kein Fehler).
    """
    m = re.search(r"WINNER(?:_KNAPP)?:\s*(P\d+)", md)
    if m:
        return m.group(1)
    if not re.search(r"STATUS:", md):
        raise ValueError("PANEL-Md ohne STATUS-Zeile — fail-closed")
    return "none"


def _parse_borda_aggregate(md):
    """Borda-Parser NUR fuer `import_panel_aggregate()` (Codex-Fix 2,
    W-SBL-Backfill-1 Fix-Runde). Eigene, private Variante -- `_parse_borda()`
    oben bleibt UNVERAENDERT (geteilter Helfer, auch von `import_panel()`
    genutzt).

    `_parse_borda()` sammelt Treffer in ein `dict`: eine zweite Tabellenzeile
    derselben Plan-ID ueberschreibt die erste kommentarlos, der Datenwiderspruch
    verschwindet spurlos. Diese Variante zaehlt beim Sammeln mit und wirft
    fail-closed, sobald eine Plan-ID doppelt in der Borda-Tabelle auftaucht.
    """
    sec = re.search(r"##\s*Borda-Aus\w+.*?\n(.*?)(?:\n##|\Z)", md, re.S)
    borda = {}
    if sec:
        for pid, val in re.findall(r"\|\s*(P\d+)\s*\|\s*(\d+)\s*\|", sec.group(1)):
            if pid in borda:
                raise ValueError(
                    "PANEL-Md %s: Borda-Plan-ID %r mehrfach in der Tabelle — fail-closed"
                    % (pid, pid)
                )
            borda[pid] = int(val)
    return borda


def _parse_erstellt(md):
    e = re.search(r"Erstellt:\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})Z", md)
    if not e:
        raise ValueError("PANEL-Md ohne 'Erstellt: YYYY-MM-DD HH:MMZ' Zeitstempel — fail-closed")
    return "%sT%s:00Z" % (e.group(1), e.group(2))


def _load_attribution(panel_root, welle_id):
    cand = Path(panel_root) / "anon" / ("_attribution_%s.json" % welle_id)
    if cand.exists():
        return json.loads(cand.read_text(encoding="utf-8"))
    return None


def _validate_manifest(welle_id, mapping, judges, borda, winner_plan, plan_ids):
    """Fail-closed Inhaltspruefung des Panel-Manifests (Blocker 7) — raise bei Bruch.

    Prueft: erwartete Welle, exakt P1-P3, vollstaendige Judges (je Plan
    valid/scores/rank), vollstaendige Borda, konsistente Gewinner-ID. Alles VOR
    dem Bau des Ereignisses — es wird nichts geschrieben.
    """
    if not isinstance(mapping, dict):
        raise ValueError("mapping-Artefakt ist kein Objekt — fail-closed")
    if mapping.get("welle_id") != welle_id:
        raise ValueError(
            "mapping.welle_id %r != erwartete Welle %r — fail-closed"
            % (mapping.get("welle_id"), welle_id)
        )
    if tuple(plan_ids) != _EXPECTED_PLAN_IDS:
        raise ValueError(
            "Plan-IDs %r != exakt %r (Welle 1) — fail-closed"
            % (tuple(plan_ids), _EXPECTED_PLAN_IDS)
        )
    for jid in _JUDGE_IDS:
        jdoc = judges[jid]
        if not isinstance(jdoc, dict):
            raise ValueError("Judge %s ist kein Objekt — fail-closed" % jid)
        if jdoc.get("welle_id") != welle_id:
            raise ValueError(
                "Judge %s.welle_id %r != erwartete Welle %r — fail-closed"
                % (jid, jdoc.get("welle_id"), welle_id)
            )
        plans = jdoc.get("plans")
        if not isinstance(plans, list):
            raise ValueError("Judge %s.plans fehlt/ist keine Liste — fail-closed" % jid)
        seen = {}
        for pl in plans:
            if not isinstance(pl, dict):
                raise ValueError("Judge %s: Plan-Eintrag ist kein Objekt — fail-closed" % jid)
            pid = pl.get("plan_id")
            if not isinstance(pl.get("valid"), bool):
                raise ValueError("Judge %s Plan %r: valid muss bool sein — fail-closed" % (jid, pid))
            if not isinstance(pl.get("scores"), dict):
                raise ValueError("Judge %s Plan %r: scores muss dict sein — fail-closed" % (jid, pid))
            if not isinstance(pl.get("rank"), int) or isinstance(pl.get("rank"), bool):
                raise ValueError("Judge %s Plan %r: rank muss int sein — fail-closed" % (jid, pid))
            seen[pid] = True
        if set(seen) != set(_EXPECTED_PLAN_IDS):
            raise ValueError(
                "Judge %s deckt nicht exakt %r ab (hat %r) — fail-closed"
                % (jid, _EXPECTED_PLAN_IDS, sorted(seen))
            )
    if set(borda) != set(_EXPECTED_PLAN_IDS):
        raise ValueError(
            "Borda deckt nicht exakt %r ab (hat %r) — fail-closed"
            % (_EXPECTED_PLAN_IDS, sorted(borda))
        )
    for pid, val in borda.items():
        if not isinstance(val, int) or isinstance(val, bool):
            raise ValueError("Borda %r: Wert muss int sein — fail-closed" % pid)
    if winner_plan != "none" and winner_plan not in plan_ids:
        raise ValueError(
            "Gewinner-Plan %r ist keine vorhandene Plan-ID %r — fail-closed"
            % (winner_plan, tuple(plan_ids))
        )


# Rubrik-Kategorien des Judge-Report-Vertrags (regeln/vorlage_panel_judge_briefing.md
# Z.80-87). Lokal statt aus panel_tally.RUBRIK_KEYS importiert: panel_tally.py
# importiert bereits dieses Modul (record_from_tally-Aufrufer) -- ein Rueck-Import
# waere ein Zirkel-Import, und zirkulaere Imports sind ein harter Fehler. Beide Listen muessen inhaltlich identisch bleiben.
_EVIDENCE_KATEGORIEN = ("treue", "scope", "wurzel", "risiko", "aufwand", "anti_echo")


def _judge_data(judges, plan_id):
    """Liest Scores/Ranks/Belege je Judge fuer EINEN Plan.

    `evidence[jid]` traegt das rohe `score_evidence`-Dict eines Judges NUR wenn
    das Feld vorhanden UND ein dict ist -- fehlt es (Alt-Report vor dem
    Beleg-Vertrag), wird der Judge-Eintrag in `evidence` schlicht ausgelassen
    (kein Crash, kein Fake-Wert, W-SBL-4-Folge Auftrag 1).

    Geprueft (BLOCKER-Fix-Runde, weiterer Punkt 2): fuer den `record_from_tally`-
    Aufrufer ist ein Judge OHNE jedes `score_evidence`-Feld bei `valid:true`
    strukturell ausgeschlossen -- `panel_tally.lade_und_validiere()` (aufgerufen
    in `panel_tally.tally()` VOR `record_from_tally`, panel_tally.py Z.744-749)
    verlangt fuer jeden `valid:true`-Plan Pflichtfelder `scores`/`score_evidence`/
    `rank` (Z.219-222) UND exakt die 6 Rubrik-Keys in `score_evidence` (Z.223-229)
    -- ein Report ohne diese Felder scheitert dort bereits fail-loud, bevor
    `reports` ueberhaupt bei dieser Funktion ankommt. Fuer die HISTORISCHEN
    Importer `import_panel()`/`import_panel_aggregate()` (lesen rohe JSON-Dateien
    OHNE diese Laufzeit-Validierung) bleibt die Luecke bestehen -- das ist die oben
    dokumentierte, bewusst akzeptierte Alt-Report-Luecke (Reports vor dem
    Beleg-Vertrag koennen score_evidence ganz vermissen lassen)."""
    scores, ranks, evidence = {}, {}, {}
    for jid, jdoc in judges.items():
        for pl in jdoc.get("plans", []):
            if pl.get("plan_id") == plan_id:
                scores[jid] = pl.get("scores")
                ranks[jid] = pl.get("rank")
                ev = pl.get("score_evidence")
                if isinstance(ev, dict):
                    evidence[jid] = ev
    return scores, ranks, evidence


def _judge_validity(judges):
    out = {}
    for jid, jdoc in judges.items():
        out[jid] = {pl.get("plan_id"): pl.get("valid") for pl in jdoc.get("plans", [])}
    return out


def _build_candidate(plan_id, judges, borda, attribution):
    scores, ranks, evidence_raw = _judge_data(judges, plan_id)
    # Belege pro Kategorie filtern (Auftrag 1): eine fehlende/leere Einzel-
    # Kategorie wirft NICHT den ganzen Judge-Eintrag weg -- nur die eine
    # Kategorie faellt raus, gezaehlt in evidence_incomplete_count. Ein Judge
    # ganz ohne evidence-Dict (Alt-Report) taucht ueberhaupt nicht in
    # evidence_raw auf (siehe _judge_data) und zaehlt darum NICHT als
    # "incomplete" -- das ist die dokumentierte Alt-Report-Luecke, kein
    # Mangel dieses konkreten Judge-Eintrags.
    evidence_je_judge = {}
    evidence_incomplete_count = 0
    for jid, ev in evidence_raw.items():
        gefiltert = {}
        for kategorie in _EVIDENCE_KATEGORIEN:
            beleg = ev.get(kategorie)
            if isinstance(beleg, str) and beleg.strip():
                gefiltert[kategorie] = beleg
            else:
                evidence_incomplete_count += 1
        if gefiltert:
            evidence_je_judge[jid] = gefiltert
    if attribution and plan_id in attribution:
        a = attribution[plan_id]
        evidence = a.get("evidence_ref", "none")
        if not isinstance(evidence, str) or evidence.strip() in ("", "none"):
            # Attribution ohne verifizierbaren Herkunfts-Beleg zaehlt NICHT als
            # gueltige Identitaet (Konzept-Reissleine "Provenienz muss
            # verifizierbar sein"): Kandidat identity_unverified, Identitaets-
            # Felder unknown — kann so nie Gewinner werden (W-SBL-1 Haertung).
            modell = provider = cli = "unknown"
            evidence = "none"
            status = "identity_unverified"
        else:
            modell = a.get("modell", "unknown")
            provider = a.get("provider", "unknown")
            cli = a.get("cli", "unknown")
            status = "not_selected"
    else:
        modell = provider = cli = "unknown"
        evidence = "none"
        status = "identity_unverified"
    score_urteil = {
        "panel_borda": borda.get(plan_id),
        "rank_je_judge": ranks,
        "rubrik_je_judge": scores,
    }
    if evidence_je_judge:  # nur gesetzt wenn nicht leer (Auftrag 1)
        score_urteil["evidence_je_judge"] = evidence_je_judge
    kandidat = {
        "kandidat_id": plan_id,
        "modell": modell,
        "provider": provider,
        "cli": cli,
        "cli_version": "unknown",
        "modell_version": "unknown",
        "reasoning_stufe": {"angefordert": "unknown", "bedient": "unknown"},
        "angefordert": {
            "modell": "unknown",
            "provider": "unknown",
            "cli": "unknown",
            "reasoning_stufe": "unknown",
        },
        "bedient": {
            "modell": modell,
            "provider": provider,
            "cli": cli,
            "reasoning_stufe": "unknown",
            "evidence_ref": evidence,
        },
        "candidate_status": status,
        "score_urteil": score_urteil,
        "kosten": {
            "brutto": None,
            "nacharbeit": None,
            "netto": None,
            "waehrung": None,
            "ermittlung": "unknown",
        },
        "latency_ms": None,
        "reissleine_flag": False,
    }
    if evidence_incomplete_count:  # nur gesetzt wenn > 0 (Auftrag 1)
        kandidat["evidence_incomplete_count"] = evidence_incomplete_count
    return kandidat


def _input_fingerprint(sources):
    """Kollisionssicherer Fingerprint (Blocker 12): pro Quelle Schluessel + Byte-
    Laenge mit Trenner vor den Inhalt, sonst waere 'a'+'bc' == 'ab'+'c'.
    """
    h = hashlib.sha256()
    for key in sorted(sources):
        data = sources[key].read_bytes()
        h.update(key.encode("utf-8"))
        h.update(b"\x00")
        h.update(str(len(data)).encode("utf-8"))
        h.update(b"\x00")
        h.update(data)
        h.update(b"\x00")
    return "sha256:" + h.hexdigest()[:16]


def _prompt_version(panel_root, welle_id):
    brief = Path(panel_root) / ("%s_brief.md" % welle_id)
    if brief.exists():
        return "sha256:" + hashlib.sha256(brief.read_bytes()).hexdigest()[:16]
    return "unknown"


def import_panel(welle_id, panel_root=None, live_dir=None, *, set_id):
    """Importiert ein historisches Panel als EIN competition_recorded-Ereignis.

    set_id: PFLICHT, explizite Kennung (nur ticket-<nr>); kein Raten.

    Returns das AppendResult von bench_live_record.append_event. Idempotent:
    zweiter identischer Import liefert status='noop' (deterministische ID +
    aus Quelldateien abgeleiteter Inhalt).
    """
    resolved_set_id = _validate_set_id(set_id, "import_panel(%r)" % welle_id)
    panel_root = Path(panel_root) if panel_root is not None else DEFAULT_PANEL_ROOT
    sources = _mandatory_sources(panel_root, welle_id)
    missing = [str(v) for v in sources.values() if not v.exists()]
    if missing:
        raise FileNotFoundError(
            "Fehlende Pflichtquelle(n) — fail-closed, nichts geschrieben: %s" % missing
        )

    mapping = json.loads(sources["mapping"].read_text(encoding="utf-8"))
    judges = {
        jid: json.loads(sources["judge_%s" % jid].read_text(encoding="utf-8"))
        for jid in _JUDGE_IDS
    }
    panel_md = sources["panel_md"].read_text(encoding="utf-8")

    winner_plan = _parse_winner(panel_md)
    borda = _parse_borda(panel_md)
    erstellt = _parse_erstellt(panel_md)
    attribution = _load_attribution(panel_root, welle_id)

    plan_ids = sorted(mapping.get("mapping", {}).keys()) if isinstance(mapping, dict) else []
    # Inhalt fail-closed pruefen VOR jedem Ereignisbau (Blocker 7).
    _validate_manifest(welle_id, mapping, judges, borda, winner_plan, plan_ids)

    kandidaten = [_build_candidate(pid, judges, borda, attribution) for pid in plan_ids]

    if attribution:
        # Blocker 1: ein Kandidat gewinnt NUR, wenn er selbst attribuiert ist.
        # Nicht-attribuierte Kandidaten bleiben identity_unverified (partielles
        # Artefakt), attribuierte Nicht-Gewinner bleiben not_selected.
        gewinner = "none"
        ausnahmegrund = None
        for c in kandidaten:
            if c["kandidat_id"] == winner_plan and c["candidate_status"] != "identity_unverified":
                c["candidate_status"] = "winner"
                gewinner = winner_plan
    else:
        gewinner = "none"  # identity_unverified -> kein Modell darf gewinnen (M3)
        ausnahmegrund = "historical_panel_no_attribution"

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "event_id": schema.derive_event_id("competition_recorded", welle_id),
        "datum": erstellt,
        "set": resolved_set_id,
        "art": "plan",
        "prompt_version": _prompt_version(panel_root, welle_id),
        "gate_version": "sys-panel-01",
        "quelle": "bench_live_plan_import:historical_panel",
        "modelle": kandidaten,
        "gewinner": gewinner,
        "ausnahmegrund": ausnahmegrund,
        "score_urteil": {
            "winner_plan": winner_plan,
            "borda": borda,
            "judge_validity": _judge_validity(judges),
        },
        "kosten": {
            "brutto": None,
            "nacharbeit": None,
            "netto": None,
            "waehrung": None,
            "ermittlung": "unknown",
        },
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": schema.PLAN_COMPARISON_ELIGIBLE,
        "eval_version": schema.PLAN_EVAL_VERSION,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "competition_basis": schema.PLAN_COMPETITION_BASIS,
        "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "input_fingerprint": _input_fingerprint(sources),
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    return record.append_event(event, live_dir=live_dir)


# ---------------------------------------------------------------------------
# record_from_tally — Live-Erfassung des im Speicher liegenden Auszaehl-
# Ergebnisses (W-SBL-Rec-1). Additiv zu import_panel() (Hand-Importer oben,
# UNVERAENDERT) -- diese Funktion ersetzt ihn nicht, sondern deckt den
# fehlenden Betriebs-Aufrufer ab (Bauplan-Herkunft: "Rekorder existiert, hat
# aber keinen Aufrufer aus dem Betrieb").
# ---------------------------------------------------------------------------

def _now_minute():
    """Record-Zeit, Minutengranularitaet (wie schreibe_ergebnis's Anzeige-
    Zeitstempel) -- eigene Funktion, damit Tests sie monkeypatchen koennen."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:00Z")


# Prozess-Cache je (welle_id, rev) -- Codex-Fix 1 (Idempotenz ueber
# Minutengrenzen hinweg, siehe _stable_datum unten).
_DATUM_CACHE = {}

# Datei-Cache (W-SBL-3 Fix-Runde 2, Fund 7): der reine Prozess-Cache oben lebt
# nur im Arbeitsspeicher EINES Python-Prozesses -- ein zweiter realer
# `panel_tally.py tally`-CLI-Aufruf (neuer Prozess) nach einem Minutenwechsel
# bekaeme sonst ein ANDERES `datum` fuer denselben (welle_id, rev)-Schluessel,
# was `append_event` faelschlich als Inhalts-Konflikt statt `noop` werten
# wuerde (identische Luecke wie die bereits dokumentierte Rev-Kopplungs-Luecke
# oben in `record_from_tally`s Docstring). Ein schlankes, dateibasiertes
# JSON ist fuer diese Welle verhaeltnismaessig (Out-of-Scope fuer safe_file_ops
# -- `temp_reports/*`, siehe `agents/_subagent_briefing_reminder.md`
# Abschnitt 1). Best-Effort: schlaegt das Datei-I/O fehl (Lock/Permission),
# faellt die Funktion auf den reinen Prozess-Cache zurueck -- kein harter
# Fehler fuer eine Idempotenz-Komfort-Funktion.
#
# Pfad-Isolation (Codex-Selbstkorrektur waehrend des Baus dieser Fix-Runde):
# der Cache-Pfad haengt am `live_dir`-Parameter (Geschwister-Verzeichnis, NICHT
# INNERHALB des Lagers -- `_month_files` liest ohnehin nur `YYYY-MM.jsonl`,
# eine fremde Datei daneben waere harmlos, aber sauberer getrennt). Alle
# hermetischen Tests uebergeben bereits `live_dir=tmp_path/...` (Modul-
# Docstring "NIE ins echte Lager") -- OHNE diese Kopplung haette der Datei-
# Cache trotzdem in den ECHTEN Repo-Pfad geschrieben (bei jedem Testlauf, der
# `record_from_tally` mit `rev` aufruft), ein Hermetik-Bruch der Testsuite.
# Nur wenn `live_dir` weggelassen wird (echter Produktionslauf gegen das
# reale Lager), faellt der Cache auf denselben festen Default-Pfad zurueck.




def _datum_cache_path(live_dir):
    if live_dir is None:
        import wurzeln  # noqa: E402 (E5d-3 #1399: Wegwerf-Ort zentral, kein git beim Import)
        return wurzeln.runtime_pfad(_REPO_ROOT, "temp_reports", "panel", "_datum_cache.json")
    return Path(live_dir).parent / "_panel_datum_cache.json"


def _load_datum_cache_file(cache_path):
    """Fix-Runde 4 Fix 7 (Codex-Fund): eine syntaktisch GUELTIGE, aber falsch
    getypte Cache-Datei (`[]`/`null`/`"text"` statt eines Objekts) wird wie
    kaputtes JSON behandelt -- leerer Cache statt eines spaeteren TypeError
    bei `file_key in file_cache` (Zeile ~608) / `file_cache[file_key] = ...`
    (Zeile ~613)."""
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def _save_datum_cache_file(cache_path, cache):
    """Bewusst NICHT gefixt (dokumentierte Grenze, Fix-Runde 4 Fix 7 Rest,
    Codex-Fund; Bedrohungsmodell analog `backend_adapter.py:38-39`
    "kooperierendes Modell, ein Lauf, beobachtet, KS-eigener Code - kein
    Angreifer"): dieser Load-Modify-Save-Zyklus (`_load_datum_cache_file` ->
    Merge im Aufrufer -> hier speichern) ist NICHT gegen zwei GLEICHZEITIGE
    reale Prozesse abgesichert (kein File-Lock), und `cache_path.with_suffix(
    ".json.tmp")` ist ein geteilter Tempdatei-Name -- zwei parallele Laeufe
    koennten sich die Tempdatei gegenseitig ueberschreiben. Relevant nur bei
    echtem Parallelbetrieb zweier gleichzeitiger CLI-Prozesse gegen denselben
    Cache-Pfad, was im aktuellen Router-only/sequenziellen Workflow nicht
    vorkommt -- schlimmstenfalls verliert die Idempotenz-Komfortfunktion einen
    Cache-Eintrag (Best-Effort, siehe unten), kein Datenverlust im Lager
    selbst."""
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(cache_path))
    except OSError:
        pass  # Best-Effort -- Prozess-Cache bleibt der harte Fallback


def _stable_datum(welle_id, rev, live_dir=None):
    """Datum fuer denselben (welle_id, rev)-Schluessel ueber mehrere Aufrufe
    stabil halten (Codex-Fix 1, erweitert Fund 7). `_now_minute()` liest die
    Wanduhr -- bei einem Minutenwechsel zwischen zwei sonst IDENTISCHEN
    Aufrufen (gleiche welle_id, gleiches rev, gleicher Inhalt) wuerde `datum`
    abweichen; `append_event` vergleicht das kanonische Ereignis aber byte-genau
    inklusive `datum` und wirft dann faelschlich einen Inhalts-Konflikt
    (ValueError) statt des dokumentierten `noop`. Ein Prozess-Cache je
    (welle_id, rev) haelt `datum` fuer denselben logischen Aufruf innerhalb
    EINES Prozesses deterministisch; ein zusaetzlicher Datei-Cache (Fund 7)
    haelt denselben Wert auch ueber mehrere reale CLI-Prozess-Aufrufe hinweg
    stabil -- ohne Datei-Reread der Lager-Daten selbst. `live_dir` (identisch
    zum gleichnamigen `record_from_tally`-Parameter) bestimmt NUR den Cache-
    Pfad (Hermetik-Isolation, siehe Kommentar oben), NICHT das Lager selbst."""
    key = (welle_id, rev)
    if key in _DATUM_CACHE:
        return _DATUM_CACHE[key]
    cache_path = _datum_cache_path(live_dir)
    file_key = "%s|%s" % (welle_id, rev)
    file_cache = _load_datum_cache_file(cache_path)
    if file_key in file_cache and isinstance(file_cache[file_key], str):
        _DATUM_CACHE[key] = file_cache[file_key]
        return _DATUM_CACHE[key]
    datum = _now_minute()
    _DATUM_CACHE[key] = datum
    file_cache[file_key] = datum
    _save_datum_cache_file(cache_path, file_cache)
    return datum


def _input_fingerprint_mem(ergebnis, reports, rev):
    """Content-Fingerprint des IM SPEICHER liegenden Inputs (kein Datei-
    Reread -- Konzept-Vorgabe). Analog zu `_input_fingerprint` oben, aber
    ueber die Python-Objekte statt ueber Datei-Bytes."""
    payload = json.dumps(
        {"ergebnis": ergebnis, "reports": reports, "rev": rev},
        sort_keys=True, ensure_ascii=False, default=str,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()[:16]


def record_from_tally(ergebnis, reports, welle_id, rev, mode, set_id,
                      live_dir=None, panel_root=None):
    """Erfasst EIN frisch ausgezaehltes Panel-Ergebnis automatisch (W-SBL-Rec-1).

    panel_root (W-SBL-3, Router-Korrektur am Sieger-Plan): optionaler Pfad zum
    Panel-Wurzelverzeichnis (i.d.R. identisch mit panel_tally.py --out-dir).
    Ist er gesetzt, wird -- exakt wie in `import_panel()` oben -- via
    `_load_attribution(panel_root, welle_id)` nach
    `<panel_root>/anon/_attribution_<welle_id>.json` gesucht und das Ergebnis
    (statt hartcodiertem `None`) an `_build_candidate()` durchgereicht. Bleibt
    `panel_root` weg (Alt-Aufrufer ohne den Parameter) oder existiert die Datei
    nicht, bleibt das Verhalten IDENTISCH zu vorher (`None`,
    `identity_unverified`) -- keine Regression fuer bestehende Aufrufer.

    set_id ist PFLICHT (kein Default-Kennungs-Wert -- Bugfix W-BENCH-SETHARDCODE-FIX,
    belegt an einem Set-R-1- und einem Set-F-Ereignis mit faelschlich
    fest verdrahteter Kennung): der Aufrufer (panel_tally.tally()) kennt das
    ausfuehrende Set zur Laufzeit und muss es durchreichen. Validiert gegen
    set_schalter.ist_ticket_kennung, fail-closed (ValueError) bei ungueltigem
    Wert.

    Urteilsquelle ist ausschliesslich das im Speicher liegende Auszaehl-
    Ergebnis (`ergebnis` + `reports` aus `panel_tally.tally()`), KEIN Datei-
    Reread nach Namensmuster (Unterschied zu `import_panel` oben, der
    bewusst unveraendert bleibt).

    Returns (status, wert):
      - ("skipped", grund)              -- Guard griff, nichts geschrieben.
      - (append_result.status, event_id) -- "appended" oder "noop"
        (bench_live_record.AppendResult -- "noop" bei identischem
        Wiederholungs-Aufruf, siehe Idempotenz unten).

    Guard (Delta 2, PANEL_W-SBL-Rec-1.md Z.64): < 2 distinkte Plan-IDs im
    Ergebnis -> ("skipped", "<2 Plaene") VOR jedem Bauversuch -- deckt sich
    mit dem Schema-Zwang competition_recorded >= 2 Kandidaten
    (bench_live_schema.py::_validate_competition), aber wir pruefen es hier
    explizit statt die ValueError durchfallen zu lassen (fail-loud mit
    lesbarem Grund statt kryptischer Schema-Exception) -- geprueft auf DISTINKTE
    Plan-IDs (`len(set(plan_ids))`), nicht nur Listenlaenge (Codex-Fix 2):
    eine handgebaute `ergebnis["plan_ids"]` mit Duplikaten (z.B. ["P1", "P1"])
    haette sonst den Guard bestanden, obwohl nur 1 distinkter Plan vorliegt.

    Idempotenz-Fix (Codex-Fix 1): `datum` wurde vormals bei jedem Aufruf per
    Wanduhr (`_now_minute()`) neu gesetzt -- ein zweiter, inhaltlich
    identischer Aufruf ueber eine Minutengrenze hinweg hat `append_event`
    dadurch faelschlich in einen Inhalts-Konflikt (ValueError) statt in
    `noop` laufen lassen. `datum` kommt jetzt aus `_stable_datum(welle_id,
    rev)`, einem Prozess-Cache je (welle_id, rev) -- fuer denselben
    logischen Aufruf bleibt `datum` damit stabil.

    Rev-Kopplung (Delta 1) -- NICHT wie im Plan gebaut, siehe Eskalation:
    Der Bauplan sah `derive_event_id(..., extra=str(rev))` vor, damit ein
    Nachjury-Lauf (_rev2 etc.) einen eigenen event_id bekommt statt mit rev1
    zu kollidieren. bench_live_schema.py::_validate_competition_family
    (Zeile ~878) prueft den event_id von `competition_recorded` aber HART
    gegen `derive_event_id("competition_recorded", welle_id)` OHNE
    `extra`-Parameter -- ein mit `extra=str(rev)` gebildeter event_id
    besteht diese Pruefung NIE, unabhaengig vom rev-Wert (auch rev=1
    scheitert, da "1" != "" ist). Ein mit extra=rev gebautes Ereignis wuerde
    also bei JEDEM einzigen `tally`-Aufruf (nicht nur bei Nachjury-Laeufen)
    in `bench_live_record.append_event` -> `schema.validate_event` mit
    ValueError scheitern -- der fehler-isolierte Nachlauf in
    `panel_tally.tally()` wuerde das zwar sichtbar als Warnzeile fangen
    (kein stiller Fehler), aber Direction-Entscheidung 1 ("Erfassung
    automatisch am Ende der Auszaehlung") waere fuer JEDEN Lauf gebrochen,
    nicht nur fuer Nachjury-Faelle -- das kann diese Funktion nicht
    einfach so ausliefern. Ein Fix braucht einen Byte-Edit an
    `bench_live_schema.py::_validate_competition_family`, der laut Manifest-
    Harter-Regel fuer diese Welle NICHT autorisiert ist. Diese Funktion
    nutzt darum bewusst die UNVERAENDERTE Formel
    `derive_event_id("competition_recorded", welle_id)` (identisch zu
    `import_panel` oben) und traegt `rev` stattdessen informativ in
    `score_urteil` -- ein zweiter Panel-Lauf derselben Welle mit ANDEREM
    Ergebnis (anderer rev, anderer Sieger) kollidiert dadurch weiterhin auf
    demselben event_id; `append_event` wertet das als Inhalts-Konflikt und
    wirft ValueError, was der Nachlauf in `tally()` als sichtbare Warnzeile
    faengt (Anti-Pflaster: kein stilles Verschlucken) -- aber NICHT
    aufzeichnet. Diese Luecke ist Gegenstand der Eskalation im Bau-Bericht,
    keine stille Entscheidung.
    """
    resolved_set_id = _validate_set_id(set_id, "record_from_tally(%r)" % welle_id)

    plan_ids = list(ergebnis.get("plan_ids") or [])
    if len(set(plan_ids)) < 2:
        return ("skipped", "<2 Plaene")

    judges = {"J%d" % (i + 1): r for i, r in enumerate(reports)}
    borda = ergebnis.get("borda") or {}
    # W-SBL-3 Router-Korrektur: identisch zu import_panel() oben -- Attribution
    # NUR lesen, wenn panel_root explizit gesetzt ist (Alt-Aufrufer bleiben
    # bei None/identity_unverified, keine Regression).
    attribution = _load_attribution(panel_root, welle_id) if panel_root else None
    kandidaten = [_build_candidate(pid, judges, borda, attribution) for pid in plan_ids]

    winner_plan = ergebnis.get("sieger")
    if attribution:
        # Blocker 1 (identisch zu import_panel() oben): ein Kandidat gewinnt
        # NUR, wenn er selbst attribuiert ist. Nicht-attribuierte Kandidaten
        # bleiben identity_unverified, attribuierte Nicht-Gewinner bleiben
        # not_selected.
        gewinner = "none"
        ausnahmegrund = None
        for c in kandidaten:
            if c["kandidat_id"] == winner_plan and c["candidate_status"] != "identity_unverified":
                c["candidate_status"] = "winner"
                gewinner = winner_plan
    else:
        gewinner = "none"  # identity_unverified -> kein Modell darf gewinnen (M3)
        ausnahmegrund = "live_panel_no_model_attribution"

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "event_id": schema.derive_event_id("competition_recorded", welle_id),
        "datum": _stable_datum(welle_id, rev, live_dir=live_dir),
        "set": resolved_set_id,
        "art": "plan",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "bench_live_plan_import:record_from_tally",
        "modelle": kandidaten,
        "gewinner": gewinner,
        "ausnahmegrund": ausnahmegrund,
        "score_urteil": {
            "panel_status": ergebnis.get("status"),
            "winner_plan": winner_plan,
            "patt_kandidaten": ergebnis.get("patt_kandidaten"),
            "borda": borda,
            "rev": rev,
            "mode": mode,
        },
        "kosten": {
            "brutto": None,
            "nacharbeit": None,
            "netto": None,
            "waehrung": None,
            "ermittlung": "unknown",
        },
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": schema.PLAN_COMPARISON_ELIGIBLE,
        "eval_version": schema.PLAN_EVAL_VERSION,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "competition_basis": schema.PLAN_COMPETITION_BASIS,
        "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "input_fingerprint": _input_fingerprint_mem(ergebnis, reports, rev),
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    # W-SBL-Outbox-1 Aufgabe 4 (Panel-Sieger P2 "wellenspezifisch"): NUR der
    # Live-Rekorder-Nachlauf hier (der routinemaessige, opt-in Schreibpfad aus
    # panel_tally.py, "W-SBL-Rec-1, opt-in, fehler-isoliert") schreibt in Set-
    # Worktrees ueber die kollisionsfreie Outbox statt direkt in die geteilte
    # Monats-Lager-Datei -- exakt der Pfad, der die 4 empirisch belegten Git-
    # Zeilen-Merge-Konflikte (Kontext-Brief) verursacht hat. Der Hauptordner-
    # Pfad bleibt unveraendert (append_event direkt, dort ist chain_tip()
    # bereits korrekt, weil main die einzige Wahrheit ist). import_panel()/
    # import_panel_aggregate()/correct_competition_attribution() unten sind
    # historische Backfill-Importer (kein routinemaessiger Set-Worktree-
    # Schreibpfad) und bleiben bewusst unangetastet (Scope-Disziplin, Panel-
    # Sieger-Plan Aufgabe 4 nennt explizit nur den Live-Rekorder-Nachlauf).
    if record.is_hauptordner():
        result = record.append_event(event, live_dir=live_dir)
    else:
        result = record.append_to_outbox(event, live_dir=live_dir, set_id=resolved_set_id)
    return (result.status, result.event_id)


# ---------------------------------------------------------------------------
# correct_competition_attribution — Nachtrags-Korrektur (W-SBL-3 Fix-Runde 2,
# Codex-Blocker 1). Henne-Ei-Problem: `record_from_tally` wird IMMER aufgerufen
# BEVOR `panel_plan_dispatch.py attribution` laufen darf (Sieger-Plan §5 --
# Attribution darf nicht vor dem Tally-Ergebnis existieren, siehe
# `panel_plan_dispatch._tally_result_exists`-Guard). Das urspruengliche
# `competition_recorded`-Ereignis kennt darum bei seiner Entstehung NIE den
# attribuierten Gewinner -- `gewinner` bleibt strukturell immer "none". Diese
# Funktion traegt den Gewinner NACHTRAEGLICH nach, sobald die Attributions-
# Datei geschrieben ist -- via des dafuer VORGESEHENEN Schema-Mechanismus
# (correction_target_type="competition_recorded",
# bench_live_schema.py::_validate_correction + _validate_competition), KEIN
# neuer Mechanismus. Wird von `panel_plan_dispatch.run_attribution()` NACH dem
# Schreiben der Attributions-Datei aufgerufen -- additiv, `record_from_tally`
# bleibt UNVERAENDERT (Zero-Regression fuer alle Nicht-Live-Panels/Alt-Verhalten).
# ---------------------------------------------------------------------------

def _resolve_panel_md_path(panel_root, welle_id):
    """Findet die PANEL_<welle_id>[.md|_revN.md] mit der HOECHSTEN Revision --
    exaktes Namens-Muster (kein startswith-Praefix-Treffer, identische Haertung
    wie `panel_plan_dispatch._tally_result_exists`, Blocker 3 derselben
    Fix-Runde -- bewusst dupliziert statt Cross-Layer-Import, siehe dortige
    Docstring-Begruendung). Returns Path oder None."""
    p = Path(panel_root)
    if not p.is_dir():
        return None
    exact_re = re.compile(r"^PANEL_%s(?:_rev(\d+))?\.md$" % re.escape(welle_id))
    kandidaten = []
    for entry in p.iterdir():
        if not entry.is_file():
            continue
        m = exact_re.match(entry.name)
        if m:
            rev = int(m.group(1)) if m.group(1) else 1
            kandidaten.append((rev, entry))
    if not kandidaten:
        return None
    kandidaten.sort(key=lambda t: t[0])
    return kandidaten[-1][1]


def correct_competition_attribution(welle_id, panel_root, set_id, live_dir=None):
    """Traegt einen jetzt verfuegbaren, attribuierten Modell-Sieger als
    `correction`-Ereignis nach (`korrektur_index=1`), falls das urspruengliche
    `competition_recorded`-Ereignis noch `gewinner="none"` +
    `ausnahmegrund="live_panel_no_model_attribution"` traegt -- der exakte
    Zustand, den `record_from_tally` immer schreibt, solange die Attribution
    noch fehlt (siehe Modul-Kommentar oben).

    Judge-Rohdaten (Rang/Rubrik je Judge) liegen dieser Funktion NICHT vor
    (separater Prozess-Aufruf, kein Datei-Vertrag fuer JUDGE_J*.json unter
    panel_root -- `--judges`-Pfade sind Router-frei waehlbar). `score_urteil`
    traegt darum nur Borda/Sieger aus der PANEL-Md, identisch zur Aggregat-
    Tiefe von `import_panel_aggregate()` oben -- KEIN Raten von Judge-Detail.

    Returns (status, detail):
      - ("skipped", grund)              -- keine Korrektur noetig/moeglich.
      - (append_result.status, event_id) -- "appended" oder "noop".

    Wirft NICHTS fuer erwartbare "nichts zu tun"-Faelle (die geben "skipped"
    zurueck) -- nur ValueError bei ungueltiger set_id (Programmierfehler des
    Aufrufers, wie bei record_from_tally)."""
    resolved_set_id = _validate_set_id(set_id, "correct_competition_attribution(%r)" % welle_id)
    panel_root = Path(panel_root)

    original_id = schema.derive_event_id("competition_recorded", welle_id)
    original = record.find_event(original_id, live_dir=live_dir)
    if original is None:
        return ("skipped",
                "kein urspruengliches competition_recorded-Ereignis %s im Lager "
                "-- record_from_tally ist fuer diese Welle noch nicht gelaufen"
                % original_id)
    if original.get("gewinner") != "none" or \
            original.get("ausnahmegrund") != "live_panel_no_model_attribution":
        return ("skipped",
                "urspruengliches Ereignis traegt bereits einen Gewinner oder "
                "einen anderen ausnahmegrund (gewinner=%r, ausnahmegrund=%r) "
                "-- keine Korrektur noetig"
                % (original.get("gewinner"), original.get("ausnahmegrund")))

    panel_path = _resolve_panel_md_path(panel_root, welle_id)
    if panel_path is None:
        return ("skipped", "kein PANEL_%s*.md unter %s gefunden" % (welle_id, panel_root))
    md = panel_path.read_text(encoding="utf-8")
    winner_plan = _parse_winner_aggregate(md)
    borda = _parse_borda_aggregate(md)
    if winner_plan == "none":
        return ("skipped", "PANEL-Md traegt keinen WINNER (Patt/Feld-schlecht) "
                            "-- nichts zu korrigieren")

    attribution = _load_attribution(panel_root, welle_id)
    if not attribution:
        return ("skipped", "keine Attributions-Datei gefunden -- nichts zu korrigieren")

    plan_ids = sorted(borda.keys())
    kandidaten = [_build_candidate(pid, {}, borda, attribution) for pid in plan_ids]

    gewinner = "none"
    ausnahmegrund = "live_panel_no_model_attribution"
    for c in kandidaten:
        if c["kandidat_id"] == winner_plan and c["candidate_status"] != "identity_unverified":
            c["candidate_status"] = "winner"
            gewinner = winner_plan
            ausnahmegrund = None

    if gewinner == "none":
        return ("skipped",
                "Sieger-Plan %r ist auch nach der Attribution nicht "
                "identitaets-verifiziert -- keine Korrektur moeglich" % winner_plan)

    korrektur_index = 1
    attr_pfad = panel_root / "anon" / ("_attribution_%s.json" % welle_id)
    fingerprint_quellen = {"panel_md": panel_path}
    if attr_pfad.is_file():
        fingerprint_quellen["attribution"] = attr_pfad

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "correction",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "event_id": schema.derive_correction_id(original_id, korrektur_index),
        "supersedes_event_id": original_id,
        "korrektur_index": korrektur_index,
        "correction_target_type": "competition_recorded",
        # Fix-Runde 3 (Auditor-Fund): _now_minute() direkt gesetzt hiess, zwei
        # inhaltlich identische Aufrufe ueber eine Minutengrenze hinweg (z.B.
        # ein Retry von panel_plan_dispatch.py attribution nach einem Fehler)
        # bekamen ein ANDERES datum -> append_event wertet den kanonischen
        # Inhalt dann faelschlich als Konflikt (ValueError) statt noop --
        # exakt die Luecke, die _stable_datum() fuer record_from_tally() oben
        # bereits schliesst. correct_competition_attribution() hat aber kein
        # eigenes `rev`-Argument -- ein REV WIRD dennoch fuer den Cache-Key
        # gebraucht (_stable_datum() cached je (welle_id, rev)). Das originale
        # `rev` des competition_recorded-Ereignisses zu uebernehmen waere
        # falsch: dessen Cache-Slot ist von record_from_tally()s Aufruf schon
        # belegt -- ein zweiter Zugriff mit demselben Schluessel wuerde sofort
        # den ALTEN (viel frueheren) Datums-Wert des Original-Ereignisses
        # zurueckliefern, nicht den tatsaechlichen Korrektur-Zeitpunkt. `rev`
        # ist fuer Korrekturen semantisch etwas anderes als fuer die
        # urspruengliche Auszaehlung (kein Jury-Nachlauf, sondern ein
        # Nachtrags-Index) -- darum ein eigener, an `korrektur_index`
        # gekoppelter Cache-Schluessel ("correction-<index>"), der einen
        # eigenen, von record_from_tally() unabhaengigen Cache-Slot bekommt.
        "datum": _stable_datum(welle_id, "correction-%d" % korrektur_index,
                                live_dir=live_dir),
        "set": resolved_set_id,
        "art": "plan",
        "prompt_version": original.get("prompt_version") or "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "bench_live_plan_import:correct_competition_attribution",
        "modelle": kandidaten,
        "gewinner": gewinner,
        "ausnahmegrund": ausnahmegrund,
        "score_urteil": {"borda": borda, "winner_plan": winner_plan, "judge_validity": {}},
        "kosten": {
            "brutto": None,
            "nacharbeit": None,
            "netto": None,
            "waehrung": None,
            "ermittlung": "unknown",
        },
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": schema.PLAN_COMPARISON_ELIGIBLE,
        "eval_version": schema.PLAN_EVAL_VERSION,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "competition_basis": schema.PLAN_COMPETITION_BASIS,
        "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "input_fingerprint": _input_fingerprint(fingerprint_quellen),
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    result = record.append_event(event, live_dir=live_dir)
    return (result.status, result.event_id)


# ---------------------------------------------------------------------------
# import_panel_aggregate — Aggregat-Nachtrag fuer historische Panel-Wettbewerbe
# ohne archivierte Rohdaten (W-SBL-Backfill-1). Additiv zu import_panel() (Voll-
# Importer oben, UNVERAENDERT) -- diese Funktion deckt den Rueckstand ab, bei
# dem die Pflichtquellen von import_panel() (anon/_mapping_*.json, anon/P1-3.md,
# JUDGE_J1-3.json) laengst ueberschrieben/verloren sind, aber die PANEL_<welle>.md
# selbst noch das Aggregat (Sieger, Borda, Zeitstempel) traegt.
# ---------------------------------------------------------------------------

def import_panel_aggregate(welle_id, panel_root=None, live_dir=None, *, set_id):
    """Importiert NUR das Aggregat eines historischen Panels (kein Judge-Detail).

    set_id: PFLICHT, explizite Kennung (nur ticket-<nr>); ein
    ValueError aus der Pruefung faellt in bench_backfill_aggregate.run()s
    bestehenden except-ValueError-Zweig (🔴-Zeile pro Datei, kein Batch-Abbruch).

    Pflichtquelle ist AUSSCHLIESSLICH `panel_root/PANEL_<welle_id>.md` -- fehlt
    sie, FileNotFoundError, nichts geschrieben. Judge-Rohdaten werden NICHT
    verlangt (anders als `import_panel`): fuer 14 der 16 Alt-Panels existieren
    sie nicht mehr. Kandidaten-Identitaet bleibt darum immer `unknown`/
    `identity_unverified` -- es wird NICHTS aus Fliesstext geraten (Konzept-
    Reissleine, wie bei `import_panel`s Attributions-Pflicht oben).

    Returns das AppendResult von bench_live_record.append_event. Idempotent:
    zweiter identischer Import liefert status='noop' (deterministische
    event_id + aus der Quelldatei abgeleiteter Inhalt).
    """
    resolved_set_id = _validate_set_id(set_id, "import_panel_aggregate(%r)" % welle_id)
    panel_root = Path(panel_root) if panel_root is not None else DEFAULT_PANEL_ROOT
    panel_path = Path(panel_root) / ("PANEL_%s.md" % welle_id)
    if not panel_path.exists():
        raise FileNotFoundError(
            "Fehlende Pflichtquelle — fail-closed, nichts geschrieben: %s" % panel_path
        )

    raw = panel_path.read_bytes()
    md = raw.decode("utf-8")

    winner = _parse_winner_aggregate(md)
    borda = _parse_borda_aggregate(md)
    datum = _parse_erstellt(md)

    # Fail-closed-Validierung VOR dem Event-Bau (Blocker-Disziplin wie
    # `record_from_tally`'s Codex-Fix 2 -- >=2 DISTINKTE Plan-IDs, nicht nur
    # eine nicht-leere Borda-Tabelle).
    if not borda or len(set(borda)) < 2:
        raise ValueError(
            "PANEL-Md %s: Borda-Tabelle hat < 2 distinkte Plan-IDs (%r) — fail-closed"
            % (panel_path, sorted(borda))
        )
    if winner != "none" and winner not in borda:
        raise ValueError(
            "PANEL-Md %s: WINNER %r ist keine Borda-Plan-ID %r — fail-closed"
            % (panel_path, winner, sorted(borda))
        )

    plan_ids = sorted(borda.keys())
    kandidaten = [
        {
            "kandidat_id": pid,
            "modell": "unknown",
            "provider": "unknown",
            "cli": "unknown",
            "cli_version": "unknown",
            "modell_version": "unknown",
            "reasoning_stufe": {"angefordert": "unknown", "bedient": "unknown"},
            "angefordert": {
                "modell": "unknown",
                "provider": "unknown",
                "cli": "unknown",
                "reasoning_stufe": "unknown",
            },
            "bedient": {
                "modell": "unknown",
                "provider": "unknown",
                "cli": "unknown",
                "reasoning_stufe": "unknown",
                "evidence_ref": "none",
            },
            "candidate_status": "identity_unverified",
            "score_urteil": {
                "panel_borda": borda.get(pid),
                "rank_je_judge": {},
                "rubrik_je_judge": {},
            },
            "kosten": {
                "brutto": None,
                "nacharbeit": None,
                "netto": None,
                "waehrung": None,
                "ermittlung": "unknown",
            },
            "latency_ms": None,
            "reissleine_flag": False,
        }
        for pid in plan_ids
    ]

    input_fingerprint = "sha256:" + hashlib.sha256(raw).hexdigest()[:16]

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "event_id": schema.derive_event_id("competition_recorded", welle_id),
        "datum": datum,
        "set": resolved_set_id,
        "art": "plan",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        # Eigene Herkunfts-Kennung (nicht 1:1 "historical_panel" vom Voll-
        # Importer kopiert): dieser Pfad liest NUR das Aggregat, keine
        # Judge-Rohdaten -- eine identische `quelle` wuerde eine Herkunft
        # vortaeuschen, die dieser Import nicht hat (Ehrlichkeits-Prinzip
        # des Moduls, siehe Docstring oben "nie geraten").
        "quelle": "bench_live_plan_import:historical_panel_aggregate",
        "ausnahmegrund": "historical_panel_no_attribution",
        "modelle": kandidaten,
        "gewinner": "none",
        "score_urteil": {"borda": borda, "winner_plan": winner, "judge_validity": {}},
        "kosten": {
            "brutto": None,
            "nacharbeit": None,
            "netto": None,
            "waehrung": None,
            "ermittlung": "unknown",
        },
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": schema.PLAN_COMPARISON_ELIGIBLE,
        "eval_version": schema.PLAN_EVAL_VERSION,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "competition_basis": schema.PLAN_COMPETITION_BASIS,
        "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "input_fingerprint": input_fingerprint,
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    return record.append_event(event, live_dir=live_dir)
